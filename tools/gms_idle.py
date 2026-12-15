#!/usr/bin/env python3
"""Inspect or change only Play services' system Doze exemption on a sagit test device."""
import argparse
import re
import subprocess
import sys

PACKAGE = "com.google.android.gms"


def configure(mode, shell):
    if shell("getprop", "ro.product.device") != "sagit" or shell("getprop", "ro.build.version.sdk") != "37":
        raise ValueError("Expected a Xiaomi Mi 6 running Android 17")
    cmd = ("cmd", "deviceidle", "sys-whitelist")

    def exempt():
        rows = shell(*cmd).splitlines()
        if not rows or any(not re.fullmatch(r"[A-Za-z0-9_.]+,\d+", row) for row in rows):
            raise ValueError("Cannot read the system Doze allowlist")
        return any(row.partition(",")[0] == PACKAGE for row in rows)

    current = exempt()
    if mode == "status":
        return current
    if mode not in ("balanced", "extreme"):
        raise ValueError("Invalid profile")
    wanted = mode == "balanced"
    if current != wanted:
        if not wanted:
            print("Removing the GMS Doze exemption can delay push notifications.", file=sys.stderr)
        shell(*cmd, ("+" if wanted else "-") + PACKAGE)
        if exempt() != wanted:
            raise ValueError("System allowlist did not change. Check DEVICE_POWER and the original sysconfig.")
    return wanted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("status", "balanced", "extreme"),
                        help="extreme can delay high-priority FCM notifications")
    parser.add_argument("-s", "--serial", help="adb serial when using multiple devices")
    args = parser.parse_args()
    adb = ["adb"] + (["-s", args.serial] if args.serial else [])

    def shell(*cmd):
        return subprocess.check_output([*adb, "shell", *cmd], text=True, timeout=20).strip()

    try:
        print("GMS system Doze exemption:", "present" if configure(args.mode, shell) else "absent")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
