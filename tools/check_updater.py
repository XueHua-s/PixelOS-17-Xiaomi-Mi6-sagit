#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Static Stage A gates for sagit GitHub OTA Updater (0125-0127), GameMode (0129), and ota/."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import check_common as base
from check_common import ROOT, SAGIT, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
UPDATER_BASE = "3a80f17bc041de166895ffd2b8738c2f451fba93"
CUSTOM_SEPOLICY_BASE = "b382bc468e5f44392c181913fa6e29ff9b3727b9"
CUSTOM_BASE = "b33a986edb013073b58e7612bf82f21a9f164fdf"
FWB_BASE = "1d1b7f8bdd3b157764b41d3ae7f2dd3746ee4189"


def check(directory: Path, entries: list[list[str]]) -> None:
    directory = directory.resolve()
    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")
    expected_rows = (
        ("device/xiaomi/sagit", sagit_head, "0125-sagit-enable-updater.patch"),
        ("packages/apps/Updater", UPDATER_BASE, "0126-updater-github-ota-and-non-ab-fixes.patch"),
        ("device/custom/sepolicy", CUSTOM_SEPOLICY_BASE, "0127-custom-sepolicy-label-build-type.patch"),
        ("frameworks/base", FWB_BASE, "0128-framework-chinese-mainstream-games.patch"),
        ("device/xiaomi/sagit", sagit_head, "0129-sagit-gamemode-query-service-games.patch"),
        ("vendor/custom", CUSTOM_BASE, "0145-custom-allow-device-platform-version.patch"),
        ("device/xiaomi/sagit", sagit_head, "0146-sagit-release-version-17-0-6.patch"),
        ("packages/apps/Updater", UPDATER_BASE, "0147-updater-local-timezone-and-version-display.patch"),
        ("device/xiaomi/sagit", sagit_head, "0149-sagit-release-version-17-0-7.patch"),
    )
    for project, sha, patch_name in expected_rows:
        require([r for r in entries if r[-1] == patch_name] == [[project, sha, patch_name]],
                f"wrong series entry for {patch_name}")
    names = [r[-1] for r in entries]
    require(names.index("0126-updater-github-ota-and-non-ab-fixes.patch") <
            names.index("0147-updater-local-timezone-and-version-display.patch"),
            "0147 must follow 0126")
    require(names.index("0140-sagit-earbuds-popup.patch") <
            names.index("0146-sagit-release-version-17-0-6.patch") <
            names.index("0149-sagit-release-version-17-0-7.patch"),
            "0146 and 0149 must follow 0140 in order")

    # Verify 0125 + 0129 stack cleanly on top of device/xiaomi/sagit checkpoint files.
    with tempfile.TemporaryDirectory() as stmp:
        sr = Path(stmp)
        for rel in ("lineage_sagit.mk", "GameMode/src/org/lineageos/sagit/gamemode/GameModeActivity.java"):
            (sr / rel).parent.mkdir(parents=True, exist_ok=True)
            (sr / rel).write_bytes(
                subprocess.check_output(["git", "-C", SAGIT, "show", f"{sagit_head}:{rel}"])
            )
        sagit_mk_stack = (
            ("0102-sagit-memory-property.patch", "lineage_sagit.mk"),
            ("0121-sagit-game-plan-b-profiles.patch", "lineage_sagit.mk"),
            ("0125-sagit-enable-updater.patch", "lineage_sagit.mk"),
            ("0129-sagit-gamemode-query-service-games.patch", "GameMode/*"),
            ("0133-sagit-aperture-and-photos.patch", "lineage_sagit.mk"),
            ("0140-sagit-earbuds-popup.patch", "lineage_sagit.mk"),
            ("0146-sagit-release-version-17-0-6.patch", "lineage_sagit.mk"),
            ("0149-sagit-release-version-17-0-7.patch", "lineage_sagit.mk"),
        )
        for pname, inc in sagit_mk_stack:
            run("git", "apply", "--whitespace=error-all", f"--include={inc}",
                directory / pname, cwd=sr)
        mk = (sr / "lineage_sagit.mk").read_text()
        require("Updater" in mk and "net.pixelos.build_type=tuned" in mk,
                "0125 must enable Updater and net.pixelos.build_type=tuned")
        require("CUSTOM_PLATFORM_VERSION := 17.0.7" in mk
                and "CUSTOM_PLATFORM_VERSION := 17.0.6" not in mk
                and mk.index("CUSTOM_PLATFORM_VERSION := 17.0.7") <
                mk.index("vendor/custom/config/common_mini_phone.mk"),
                "0149 must bump CUSTOM_PLATFORM_VERSION to 17.0.7 before inheriting vendor/custom")
        act = (sr / "GameMode/src/org/lineageos/sagit/gamemode/GameModeActivity.java").read_text()
        require("games.getGameModeInfo(app.packageName)" in act
                and "FLAG_UPDATED_SYSTEM_APP" in act
                and "app.isSystemApp()" not in act,
                "0129 must delegate game discovery via public SDK flags")
        for pname, inc in reversed(sagit_mk_stack):
            run("git", "apply", "--reverse", f"--include={inc}", directory / pname, cwd=sr)

    # Verify 0145 cleanly applies/reverses on pinned vendor/custom/config/version.mk.
    with tempfile.TemporaryDirectory() as vtmp:
        vr = Path(vtmp)
        (vr / "config").mkdir()
        (vr / "config/version.mk").write_bytes(
            (ROOT / "repos/ref/android_vendor_custom/config/version.mk").read_bytes()
        )
        p145 = directory / "0145-custom-allow-device-platform-version.patch"
        run("git", "apply", "--whitespace=error-all", p145, cwd=vr)
        vmk = (vr / "config/version.mk").read_text()
        require("CUSTOM_PLATFORM_VERSION ?= 17.0" in vmk and "net.pixelos.version=$(CUSTOM_VERSION_PROP)" in vmk,
                "0145 must allow device override without changing net.pixelos.version")
        run("git", "apply", "--reverse", p145, cwd=vr)

    # Verify 0147 hygiene, added-lines-only tokens, and RELEASE_VERSION_REGEX behavior.
    p147_path = directory / "0147-updater-local-timezone-and-version-display.patch"
    p147_raw = p147_path.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", p147_raw), "0147 invalid header")
    require(p147_raw.endswith(b"\n") and not p147_raw.endswith(b"\n\n"), "0147 trailing blank line")
    require(re.findall(rb"^base-commit: ([0-9a-f]{40})$", p147_raw, re.M) == [UPDATER_BASE.encode()],
            "0147 base-commit mismatch")
    p147 = p147_raw.decode("utf-8")
    p147_files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", p147, re.M)
    allowed_147 = {
        "app/src/main/java/net/pixelos/ota/deviceinfo/DeviceInfoUtils.kt",
        "app/src/main/java/net/pixelos/ota/ui/SystemUpdateScreen.kt",
        "app/src/main/java/net/pixelos/ota/util/StringUtil.kt",
    }
    require({a for a, b in p147_files if a == b} == allowed_147 and len(p147_files) == 3,
            f"0147 unexpected diff files: {p147_files}")
    added_147 = "\n".join(line[1:] for line in p147.splitlines()
                          if line.startswith("+") and not line.startswith("+++ "))
    removed_147 = "\n".join(line[1:] for line in p147.splitlines()
                            if line.startswith("-") and not line.startswith("--- "))
    for token in (
        "ZoneId.systemDefault()",
        "TimeZone.getDefault()",
        "fun formatBuildNumber(",
        "val displayBuildNumber: String",
        "DeviceInfoUtils.displayBuildNumber",
    ):
        require(token in added_147, f"0147 added lines missing required token: {token}")
    require("formatSecurityPatch" not in removed_147, "0147 must keep security patch dates in UTC")
    rx_match = re.search(r'RELEASE_VERSION_REGEX = Regex\("""([^"]+)"""\)', added_147)
    require(rx_match is not None, "0147 missing RELEASE_VERSION_REGEX")
    rx = re.compile(rx_match.group(1))
    require(rx.search("PixelOS_sagit-17.0.7-20261222-1200").group(1) == "17.0.7", "regex 17.0.7 failed")
    require(rx.search("PixelOS_sagit-17.0.7").group(1) == "17.0.7", "regex 17.0.7 end-of-string failed")
    require(rx.search("PixelOS_sagit-17.0.6-20261221-1500").group(1) == "17.0.6", "regex 17.0.6 failed")
    require(rx.search("PixelOS_sagit-17.0.6").group(1) == "17.0.6", "regex end-of-string failed")
    require(rx.search("PixelOS_sagit-17.0-20261220") is None, "regex must fall back on 2-part 17.0")

    # Verify key safety and hardening invariants inside 0126 and 0127.
    p126 = (directory / "0126-updater-github-ota-and-non-ab-fixes.patch").read_text()
    added_126 = "\n".join(line[1:] for line in p126.splitlines()
                          if line.startswith("+") and not line.startswith("+++ "))
    for token in (
        "https://raw.githubusercontent.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/{branch}-{type}/ota/{device}.json",
        "https://raw.githubusercontent.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/{branch}-{type}/ota/changelog.md",
        "https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/issues",
        "/vendor/etc/init/vendor_flash_recovery.rc",
        "/vendor/etc/recovery.img",
        "source.request(MAX_RESPONSE_BYTES + 1)",
        "notifyNewUpdates: Boolean = false",
        "HTTPS protocol downgrade is not allowed",
        "Truncated download:",
        "computeSha256(",
        "RecoverySystem.verifyPackage(",
        "copyFileWithProgress(",
        "output.getFD().sync()",
        "app/src/main/res/values-zh-rCN/strings.xml",
    ):
        require(token in p126, f"0126 missing required hardening token: {token}")
    require("download.pixelos.net" not in added_126
            and "PixelOS-AOSP/official_devices" not in added_126,
            "0126 must not add official PixelOS feed URLs")

    p127 = (directory / "0127-custom-sepolicy-label-build-type.patch").read_text()
    require("net.pixelos.build_type" in p127 and "custom_version_prop" in p127,
            "0127 must label net.pixelos.build_type as custom_version_prop")

    # Verify repo static OTA feed and changelog.
    feed_path = ROOT / "ota/sagit.json"
    changelog_path = ROOT / "ota/changelog.md"
    feed_data = json.loads(feed_path.read_text(encoding="utf-8"))
    build_id = str(feed_data[0]["datetime"])
    run(sys.executable, "-B", ROOT / "scripts/update_ota_feed.py", "verify",
        "--feed", feed_path,
        "--release-dir", ROOT / "releases" / build_id,
        "--changelog", changelog_path)
    print("Updater patches (0125-0127, 0145-0147, 0149), GameMode UI (0129), and static OTA feed gate passed.")


if __name__ == "__main__":
    _dir = ROOT / "patches/phase5-tuned"
    _entries = [
        line.split() for line in (_dir / "series").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    check(_dir, _entries)
