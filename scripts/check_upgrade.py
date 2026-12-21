#!/usr/bin/env python3
"""Offline preflight for a data-preserving sagit upgrade between verified releases."""

import argparse
import hashlib
from pathlib import Path
import re
import sys
import time
from zipfile import BadZipFile, ZipFile

from check_partitions import LIMITS
from flash_sagit import BLOCKED_SIDELOAD, TAGS, ota_name, require, verified_release
from verify_sideload import BLOCK, new_ranges

MAX_FUTURE_SKEW_SECONDS = 300

# Match the complete reviewed Edify program. It invalidates only regenerable
# PackageManager cache entries on /data. Never accept extra Edify expressions.
EDIFY = '''(!less_than_int(@STAMP@, getprop("ro.build.date.utc"))) || abort("E3003: Can't install this package (@DATE@) over newer build (" + getprop("ro.build.date") + ").");
assert(getprop("ro.product.device") == "sagit" || getprop("ro.build.product") == "sagit" || abort("E3004: This package is for device: sagit; this device is " + getprop("ro.product.device") + "."););
assert(xiaomi.verify_trustzone("TZ.BF.4.0.6-00178") == "1" || abort("Error: This package requires MIUI firmware version 9.5.16 or newer. Please upgrade firmware and retry!"););
ui_print("Target: @TARGET@");
package_extract_dir("install", "/tmp/install");
set_metadata_recursive("/tmp/install", "uid", 0, "gid", 0, "dmode", 0755, "fmode", 0644);
set_metadata_recursive("/tmp/install/bin", "uid", 0, "gid", 0, "dmode", 0755, "fmode", 0755);
ui_print("Patching system image unconditionally...");
show_progress(0.800000, 0);
block_image_update("/dev/block/by-name/system", package_extract_file("system.transfer.list"), "system.new.dat.br", "system.patch.dat") ||
  abort("E1001: Failed to update system image.");
delete_recursive("/data/system/package_cache");
ui_print("Patching vendor image unconditionally...");
show_progress(0.100000, 0);
block_image_update("/dev/block/by-name/cust", package_extract_file("vendor.transfer.list"), "vendor.new.dat.br", "vendor.patch.dat") ||
  abort("E2001: Failed to update vendor image.");
delete_recursive("/data/system/package_cache");
package_extract_file("boot.img", "/dev/block/bootdevice/by-name/boot");
show_progress(0.100000, 10);
set_progress(1.000000);
'''
META = "META-INF/com/android/metadata"
SCRIPT = "META-INF/com/google/android/updater-script"
BINARY = "META-INF/com/google/android/update-binary"


def check_script(script, meta):
    stamp, target = meta["post-timestamp"], meta["post-build"]
    require(re.fullmatch(r"[0-9]{10}", stamp) and stamp == meta["post-build-incremental"],
            "时间戳或增量号不符")
    require(re.fullmatch(r"Xiaomi/sagit/sagit:[A-Za-z0-9_./:+-]+/release-keys", target),
            "未识别的目标版本")
    date = re.search(r"this package \(([a-zA-Z0-9 +:-]{20,50})\) over newer build", script)
    require(date and script == EDIFY.replace("@STAMP@", stamp).replace("@DATE@", date[1])
            .replace("@TARGET@", target), "更新脚本有未审查的操作，停止升级")


def inspect_ota(ota, info):
    names = ota.namelist()
    require(len(set(names)) == len(names), "ZIP 有重名条目")
    lines = ota.read(META).decode().splitlines()
    meta = dict(row.split("=", 1) for row in lines)
    require(len(lines) == len(meta) and meta == info["metadata"], "OTA 元数据重复或与清单不匹配")
    require(meta["pre-device"] == "sagit" and meta["ota-type"] == "BLOCK"
            and meta["post-sdk-level"] == "37" and "pre-build" not in meta
            and "pre-build-incremental" not in meta and not any(
                k.strip().lower() in ("ota-wipe", "ota-downgrade", "spl-downgrade") for k in meta),
            "仅支持无清除、无降级标记的 Android 17 完整包")
    check_script(ota.read(SCRIPT).decode(), meta)
    require(hashlib.sha256(ota.read("boot.img")).hexdigest() == info["files"]["boot.img"],
            "内置 boot 与独立 boot 不同")
    for part in ("system", "vendor"):
        new_ranges(ota.read(part + ".transfer.list").decode(), LIMITS[part] // BLOCK)
        require(ota.getinfo(part + ".new.dat.br").file_size > 0
                and not ota.getinfo(part + ".patch.dat").file_size, "非完整数据流")
    return hashlib.sha256(ota.read(BINARY)).hexdigest()


def compare(old, new, now=None):
    cert = "releasekey.x509.pem"
    require(old["files"][cert] == new["files"][cert], "升级前后 OTA 证书不同")
    before, after = old["metadata"], new["metadata"]
    ceiling = (int(time.time()) if now is None else int(now)) + MAX_FUTURE_SKEW_SECONDS
    require(int(after["post-timestamp"]) <= ceiling,
            f"目标包时间戳超前当前时间（可能 WSL2 时钟偏移）：{after['post-timestamp']} > {ceiling}")
    require(before["post-build"] == after["post-build"] and
            int(before["post-timestamp"]) < int(after["post-timestamp"])
            and before["post-security-patch-level"] <= after["post-security-patch-level"],
            "产品标识变化、时间戳未递增或安全补丁降级")


def upgrade(baseline, candidate, profile, current_id, target_id):
    previous, old = verified_release(baseline, "baseline")
    identity, new = verified_release(candidate, profile)
    require(previous == current_id and identity == target_id, "不匹配指定的两份清单哈希")
    require(identity not in BLOCKED_SIDELOAD, "目标已停用")
    compare(old, new)
    with ZipFile(baseline / ota_name("baseline")) as a, ZipFile(candidate / ota_name(profile)) as b:
        require(inspect_ota(a, old) == inspect_ota(b, new), "OTA 更新程序有变动，须重新审核")
    print("两份发布清单、证书、更新程序和完整包脚本相符。仅更新 boot、system、cust，"
          "允许清理 /data/system/package_cache。仍须核对实际分区和备份。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--profile", choices=TAGS, required=True)
    parser.add_argument("--current-id", required=True)
    parser.add_argument("--target-id", required=True)
    args = parser.parse_args()
    try:
        upgrade(args.current, args.target, args.profile, args.current_id, args.target_id)
    except (OSError, ValueError, KeyError, BadZipFile) as error:
        sys.exit(f"升级预检失败，未操作手机。{error}")


if __name__ == "__main__":
    main()
