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
from typing import NamedTuple
from zipfile import BadZipFile, ZipFile
import zlib

TAGS = {"baseline": "checkpoint-phase1-bringup", "tuned": "checkpoint-phase4-gamemode"}
PRODUCT = "lineage_sagit"
SIDELOAD_SECONDS = 600
# SHA-256 of the original release.json bytes. Leave these builds available
# for inspection and temporary boot diagnostics, never for installation.
BLOCKED_SIDELOAD = {
    "a2382e4da0ea3eea3172b24970976e8ae07089725fc5b3819e12a94d570d4857",
    "1b01b1a91c79d3ae07de5bf204ea5250e40be1ac7e26558da3ad7d7b809b4a48",
    "718ff4a5dd6e31270b672d45395784eaf29f88d8ba2db776ee1068b4866dad40",
    "958214051208c84acde93f3647b69420d9909febb8dbdfc23fa2173a00d4f47e",
    "6009bfbc1be3c04de79010a43884661b25f21abdf4198e88ba70b2a60461a626",
    "e877805f17f1c24bc6c594492831e9a14709ded5cbaca72a15ba47d733fca5f3",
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


class Transport(NamedTuple):
    state: str
    number: str
    usb: str

    @property
    def adb(self):
        return ["adb", "-t", self.number]


def transport(serial):
    # minadbd changes the state to sideload but still advertises ro.product.*
    # through the ADB banner. Some host backends omit the USB bus address.
    rows = [line.split() for line in read("adb", "devices", "-l").splitlines()]
    selected = [row for row in rows if row and row[0] == serial]
    if not selected:
        require(["List", "of", "devices", "attached"] in rows, "ADB 设备列表缺失")
        return None
    require(len(selected) == 1 and len(selected[0]) >= 2, "ADB 序列号重复或状态缺失")
    _, state, *items = selected[0]
    fields = {}
    for item in items:
        key, sep, value = item.partition(":")
        if key in {"product", "device", "model", "transport_id", "usb"}:
            require(sep and value and key not in fields, f"ADB {key} 缺失或重复")
            fields[key] = value
    for key, expected in (("product", PRODUCT), ("device", "sagit"), ("model", "MI_6")):
        if state != "offline" or key in fields:
            require(fields.get(key) == expected, f"ADB {key} 应为 {expected}")
    if state == "offline":
        return None
    number = fields.get("transport_id", "")
    require(re.fullmatch(r"[1-9][0-9]{0,19}", number) and int(number) < 2 ** 64
            and sum(row.count("transport_id:" + number) for row in rows) == 1,
            "ADB transport_id 缺失、无效或冲突")
    return Transport(state, number, fields.get("usb", ""))


def recovery_session(serial, previous=None):
    current = transport(serial)
    require(current and current.state in {"device", "recovery"}
            and (previous is None or previous == current), "未连接原预检的 recovery")
    device = current.adb
    require(read(*device, "get-state") == current.state
            and read(*device, "shell", "getprop", "ro.product.device") == "sagit"
            and read(*device, "shell", "getprop", "ro.product.name") == PRODUCT,
            "recovery 状态或产品不匹配")
    return current


def wait_sideload(serial, recovery):
    print(f"请在手机选择 Apply update from ADB，{SIDELOAD_SECONDS} 秒内通过检查后将自动传输", flush=True)
    # Include host sleep even on platforms whose monotonic clock pauses.
    start, wall = time.monotonic(), time.time()

    def fresh():
        return (0 <= time.monotonic() - start < SIDELOAD_SECONDS
                and 0 <= time.time() - wall < SIDELOAD_SECONDS)

    while fresh():
        current = transport(serial)
        if current is None or current == recovery:
            # adbd disconnects briefly before minadbd takes over.
            time.sleep(1)
            continue
        require(current.state == "sideload" and current.usb == recovery.usb,
                "预检后更换了 recovery、USB 端口或连接状态")
        require(read(*current.adb, "get-state") == "sideload" and transport(serial) == current,
                "sideload 传输连接已变化")
        if fresh():
            return current.adb
        break
    raise ValueError("recovery 预检已过期")


def check_recovery_runtime(device):
    require(read(*device, "shell", "getenforce") == "Enforcing", "recovery SELinux 未处于 Enforcing")
    require(read(*device, "shell", "cat", "/sys/fs/selinux/policy_capabilities/netlink_xperm") == "1",
            "recovery 未启用 netlink_xperm")
    for prop, expected in (("init.svc.servicemanager", "running"),
                           ("init.svc.vendor.health-recovery", "running"),
                           ("servicemanager.ready", "true")):
        require(read(*device, "shell", "getprop", prop) == expected,
                f"recovery 运行状态异常，预期 {prop}={expected}")


def check_recovery(session, folder, info, *, recheck=False):
    device = session.adb
    mode = read(*device, "shell", "getprop", "ro.bootmode")
    require(mode == "recovery" or (mode == "unknown" and session.state == "recovery"),
            "设备未进入可验证的 recovery")
    filesystems = read(*device, "shell", "cat", "/proc/filesystems")
    require(any(line.strip() == "f2fs" for line in filesystems.splitlines()),
            "当前 recovery 内核未提供 F2FS")
    # Both explicit and temporary recovery boots must belong to this release.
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
    # Sample over six seconds, then recheck once after operator confirmation.
    for sample in range(1 if recheck else 4):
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
    elif action != "sideload":
        raise ValueError("未知操作")
    require(folder and profile, "必须指定 --release 和 --profile")
    identity, info = verified_release(folder, profile)
    if action == "sideload":
        require(identity not in BLOCKED_SIDELOAD, f"已知故障基线，禁止安装 {identity}")
        try:
            recovery = recovery_session(serial)
            mode = check_recovery(recovery, folder, info)
        except (ValueError, subprocess.SubprocessError) as exc:
            raise ValueError(f"{exc}。请退出 sideload 并重新预检") from exc
    require(sys.stdin.isatty(), "请在交互式终端确认")
    print(f"{serial} sagit {profile} {action}，产物清单 SHA-256 {identity}")
    if action == "sideload":
        print("输入清单哈希后将再次预检。请等手机操作提示再进入 sideload，核验通过将自动传输。")
        require(input("已核实此 recovery 支持本机非 A/B 布局、F2FS 和此签名包？输入 yes ") == "yes"
                and input("已完成并核验机外备份、固件和回退方案？输入 yes ") == "yes",
                "未确认 recovery 兼容性和备份")
    require(input("请核对 WSL 构建输出，输入清单哈希前 12 位继续 ") == identity[:12], "未确认产物")
    if action == "sideload":
        try:
            recovery_session(serial, recovery)
            require(check_recovery(recovery, folder, info, recheck=True) == mode, "recovery 模式已变化")
            device = wait_sideload(serial, recovery)
        except (ValueError, subprocess.SubprocessError) as exc:
            raise ValueError(f"{exc}。请退出 sideload 并重新预检") from exc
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
