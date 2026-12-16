#!/usr/bin/env python3
"""Read back a signed full sagit OTA in its temporary Recovery, before reboot."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import BadZipFile, ZipFile

from check_partitions import LIMITS
import flash_sagit as flash
from flash_sagit import require

BLOCK = 4096
DEVICES = {"boot": "boot", "system": "system", "vendor": "cust"}


def new_ranges(text, limit):
    """Accept only full v4 transfers. Preserve new.dat order, including gaps."""
    version, written, stashes, stash_size, *lines = text.splitlines()
    require((version, stashes, stash_size) == ("4", "0", "0"), "不支持的 OTA 转移表")
    regions, data, total = [], [], 0
    for line in lines:
        op, encoded = line.split()
        require(op in {"erase", "zero", "new"}, "仅支持完整 OTA")
        count, *values = map(int, encoded.split(","))
        require(count == len(values) and count > 0 and count % 2 == 0, "范围长度异常")
        for start, end in zip(values[::2], values[1::2]):
            require(0 <= start < end <= limit, "数据范围越界")
            regions.append((start, end))
            if op != "erase":
                total += end - start
            if op == "new":
                if data and data[-1][1] == start:
                    data[-1] = (data[-1][0], end)
                else:
                    data.append((start, end))
    cursor = 0
    for start, end in sorted(regions):
        require(start == cursor, "转移范围重叠或缺失")
        cursor = end
    require(data and cursor == limit and total == int(written), "分区或写入块数量不匹配")
    return data


def stream_hash(stream, size):
    digest = hashlib.sha256()
    while True:
        chunk = stream.read(1 << 20)
        if not chunk:
            break
        size -= len(chunk)
        require(size >= 0, "OTA 数据超出转移范围")
        digest.update(chunk)
    require(size == 0, "OTA 数据不完整")
    return digest.hexdigest()


def compressed_hash(src, size):
    # Pipe the ZIP entry through the host CLI without staging a 5 GiB image.
    with subprocess.Popen(["brotli", "-d", "-c"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc, ThreadPoolExecutor(1) as pool:
        def feed():
            with proc.stdin:
                shutil.copyfileobj(src, proc.stdin, 1 << 20)
        writer = pool.submit(feed)
        with proc.stdout:
            digest = stream_hash(proc.stdout, size)
        writer.result()
        require(proc.wait() == 0, "Brotli 解码失败")
        return digest


def expected_blocks(ota, part, boot_hash):
    if part == "boot":
        size = ota.getinfo("boot.img").file_size
        require(0 < size <= LIMITS[part] and size % BLOCK == 0, "启动镜像长度异常")
        with ota.open("boot.img") as src:
            require(stream_hash(src, size) == boot_hash, "独立启动镜像与 OTA 不符")
        return [(0, size // BLOCK)], boot_hash
    ranges = new_ranges(ota.read(part + ".transfer.list").decode("ascii"), LIMITS[part] // BLOCK)
    size = sum(end - start for start, end in ranges) * BLOCK
    with ota.open(part + ".new.dat.br") as src:
        return ranges, compressed_hash(src, size)


def check_install(log):
    _, marker, last = log.rpartition("sideload <filename>")
    require(marker and not re.search(r"installation aborted|wiping data|formatting /data|data wipe|"
                                     "install failed|error applying", last, re.I),
            "缺少当前 sideload 日志或记录了异常")
    results = re.findall(r"Install completed with status (\d+)\.", last)
    require(results == ["0"] and re.search(
        r"whole-file signature verified.*Update package verification took [^\n]*\(result 0\)"
        r".*Patching system image.*Patching vendor image.*Install completed with status 0\.",
        last, re.S), "本次签名校验和安装成功记录不完整")


def check_device(session, part, ranges, expected):
    src = "/dev/block/bootdevice/by-name/" + DEVICES[part]
    require(flash.read(*session.adb, "shell", "blockdev", "--getsize64", src) == str(LIMITS[part]),
            f"{part} 物理分区大小不匹配")
    commands = [f"dd if={src} bs={BLOCK} skip={start} count={end-start} 2>/dev/null || exit 5"
                for start, end in ranges]
    # Send the read-only script on stdin to avoid the ADB service name limit.
    script = "set -o pipefail || exit 5\n{\n" + "\n".join(commands) + "\n} | sha256sum\n"
    digest = subprocess.check_output([*session.adb, "shell", "-T", "sh", "-s"],
                                     input=script, text=True, timeout=240)
    require(digest.split() == [expected, "-"], f"{part} 读回校验失败")
    print(part, DEVICES[part], len(ranges), sum(b-a for a, b in ranges), expected, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--profile", choices=flash.TAGS, required=True)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--sha256", required=True, help="WSL release.json SHA-256")
    args = parser.parse_args()
    try:
        identity, info = flash.verified_release(args.release, args.profile)
        require(identity == args.sha256, "清单 SHA-256 不符")
        session = flash.recovery_session(args.serial)
        flash.check_recovery(session, args.release, info)
        mounts = flash.read(*session.adb, "shell", "cat", "/proc/mounts").splitlines()
        require(mounts and all(len(row.split()) >= 2 and row.split()[1] not in
                               {"/data", "/system", "/system_root", "/vendor", "/cust"}
                               for row in mounts), "无法确认分区已卸载")
        log = subprocess.check_output([*session.adb, "exec-out", "cat", "/tmp/recovery.log"],
                                      timeout=20)
        check_install(log.decode("utf-8", errors="replace"))
        print("已核对签名和安装日志。仅校验 boot 镜像长度和 new 数据块，不含 erase 和 zero。", flush=True)
        with ZipFile(args.release / flash.ota_name(args.profile)) as ota:
            for part in DEVICES:
                ranges, expected = expected_blocks(ota, part, info["files"]["boot.img"])
                flash.recovery_session(args.serial, session)
                check_device(session, part, ranges, expected)
        flash.recovery_session(args.serial, session)
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.SubprocessError) as exc:
        parser.exit(1, f"读回未通过。{exc}\n")


if __name__ == "__main__":
    main()
