#!/usr/bin/env python3
"""Inspect one sagit, temporarily boot an image or sideload a verified release."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from zipfile import BadZipFile, ZipFile
import zlib

TAGS = {"baseline": "checkpoint-phase1-bringup", "tuned": "checkpoint-phase4-gamemode"}
# SHA-256 of the original release.json bytes. Leave these builds available
# for inspection and temporary boot diagnostics, never for installation.
BLOCKED_SIDELOAD = {
    "a2382e4da0ea3eea3172b24970976e8ae07089725fc5b3819e12a94d570d4857",
    "1b01b1a91c79d3ae07de5bf204ea5250e40be1ac7e26558da3ad7d7b809b4a48",
    "718ff4a5dd6e31270b672d45395784eaf29f88d8ba2db776ee1068b4866dad40",
    "958214051208c84acde93f3647b69420d9909febb8dbdfc23fa2173a00d4f47e",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ota_name(profile):
    return f"PixelOS_sagit-17.0-{profile}.zip"


def release_files(profile):
    return ("boot.img", "recovery.img", "manifest.xml", "releasekey.x509.pem", ota_name(profile))


def verified_release(folder, profile, commit=None):
    record = folder / "release.json"
    raw = record.read_bytes()
    info = json.loads(raw)
    require(info["profile"] == profile and info["tag"] == TAGS[profile]
            and re.fullmatch("[a-f0-9]{40}", info["commit"])
            and (commit is None or info["commit"] == commit), "产物标签或提交不匹配")
    require(set(info["files"]) == set(release_files(profile)), "产物清单不完整")
    for name in release_files(profile):
        target = folder / name
        require(not target.is_symlink() and target.is_file()
                and digest(target) == info["files"][name], f"文件校验失败 {name}")
    return hashlib.sha256(raw).hexdigest(), info


def check_release(folder, profile, commit=None):
    return verified_release(folder, profile, commit)[0]


def read(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True, timeout=20).strip()


def check_recovery_runtime(device):
    require(read(*device, "shell", "getenforce") == "Enforcing", "recovery SELinux 未处于 Enforcing")
    require(read(*device, "shell", "cat", "/sys/fs/selinux/policy_capabilities/netlink_xperm") == "1",
            "recovery 未启用 netlink_xperm")
    for prop, expected in (("init.svc.servicemanager", "running"),
                           ("init.svc.vendor.health-recovery", "running"),
                           ("servicemanager.ready", "true")):
        require(read(*device, "shell", "getprop", prop) == expected,
                f"recovery 运行状态异常，预期 {prop}={expected}")


def check_recovery(device, folder, info):
    state = read(*device, "get-state")
    require(state in {"device", "recovery"}
            and read(*device, "shell", "getprop", "ro.product.device") == "sagit",
            "请先连接可执行 adb shell 的 sagit recovery，暂勿进入 sideload")
    mode = read(*device, "shell", "getprop", "ro.bootmode")
    require(mode == "recovery" or (mode == "unknown" and state == "recovery"),
            "设备未进入可验证的 recovery")
    filesystems = read(*device, "shell", "cat", "/proc/filesystems")
    require(any(line.strip() == "f2fs" for line in filesystems.splitlines()),
            "当前 recovery 内核未提供 F2FS")
    if mode == "recovery":
        return mode

    # A temporary boot may omit the recovery boot mode. Only accept the
    # project's running recovery with this build's incremental and OTA key.
    require(read(*device, "shell", "getprop", "init.svc.recovery") == "running",
            "recovery 服务未运行")
    metadata = info.get("metadata")
    expected = metadata.get("post-build-incremental") if isinstance(metadata, dict) else None
    require(isinstance(expected, str) and expected.strip() and expected != "unknown"
            and read(*device, "shell", "getprop", "ro.build.version.incremental") == expected,
            "recovery 增量版本与本次发布不匹配")
    cert = (folder / "releasekey.x509.pem").read_bytes()
    require(cert and hashlib.sha256(cert).hexdigest() == info["files"]["releasekey.x509.pem"],
            "本次发布的 OTA 证书已更改")
    archive = subprocess.check_output([*device, "exec-out", "cat", "/system/etc/security/otacerts.zip"],
                                      timeout=20)
    try:
        with ZipFile(io.BytesIO(archive)) as ota:
            # The signed image also carries a separate LineageOS certificate.
            keys = [entry for entry in ota.infolist()
                    if entry.filename.rsplit("/", 1)[-1] == "releasekey.x509.pem"]
            require(len(keys) == 1 and keys[0].file_size == len(cert) and ota.read(keys[0]) == cert,
                    "recovery OTA 证书与本次发布不匹配")
    except (BadZipFile, RuntimeError, zlib.error) as exc:
        raise ValueError("无法校验 recovery OTA 证书包") from exc
    # A working menu can mask a restart loop. Sample over at least six seconds.
    for sample in range(4):
        if sample:
            time.sleep(2)
        check_recovery_runtime(device)
    return mode


def operate(action, serial, folder, profile):
    require(re.fullmatch("[a-zA-Z0-9_.-]+", serial), "请指定 USB 序列号")
    if action in {"check", "boot", "recovery"}:
        device = ["fastboot", "-s", serial]
        reply = read(*device, "getvar", "product")
        products = re.findall(r"^(?:\(bootloader\)\s*)?product:\s*(\S+)\s*$", reply, re.M)
        require(products == ["sagit"], f"fastboot 产品校验失败 {reply}")
        if action == "check":
            print(f"已确认 {serial} 是 sagit，仅查询设备型号")
            return
    elif action == "sideload":
        device = ["adb", "-s", serial]
    else:
        raise ValueError("未知操作")
    require(folder and profile, "必须指定 --release 和 --profile")
    identity, info = verified_release(folder, profile)
    if action == "sideload":
        require(identity not in BLOCKED_SIDELOAD, f"已知故障基线，禁止安装 {identity}")
        mode = check_recovery(device, folder, info)
    require(sys.stdin.isatty(), "请在交互式终端确认")
    print(f"{serial} sagit {profile} {action}，产物清单 SHA-256 {identity}")
    if action == "sideload":
        require(input("已核实此 recovery 支持本机非 A/B 布局、F2FS 和此签名包？输入 yes ") == "yes"
                and input("已完成并核验机外备份、固件和回退方案？输入 yes ") == "yes",
                "未确认 recovery 兼容性和备份")
    require(input("请核对 WSL 构建输出，输入清单哈希前 12 位继续 ") == identity[:12], "未确认产物")
    if action == "sideload":
        if mode == "unknown":
            check_recovery_runtime(device)
        input("在 recovery 选择 Apply update from ADB，等候连接后按回车 ")
        require(read(*device, "get-state") == "sideload", "同一设备未进入 sideload")
        subprocess.run([*device, "sideload", folder / ota_name(profile)], check=True)
        print("请核对 recovery 最终安装结果，本工具不会重启设备")
    else:
        subprocess.run([*device, "boot", folder / f"{action}.img"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "boot", "recovery", "sideload"])
    parser.add_argument("--serial", required=True)
    parser.add_argument("--release", type=Path, help="folder copied from WSL releases")
    parser.add_argument("--profile", choices=TAGS)
    args = parser.parse_args()
    try:
        operate(args.action, args.serial, args.release, args.profile)
    except (OSError, EOFError, ValueError, KeyError, subprocess.SubprocessError) as error:
        parser.exit(1, f"设备操作已停止。{error}\n")


if __name__ == "__main__":
    main()
