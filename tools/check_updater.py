#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Static Stage A gates for sagit GitHub OTA Updater (0125-0127), GameMode (0129), and ota/."""

from __future__ import annotations

import json
from pathlib import Path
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
    )
    for project, sha, patch_name in expected_rows:
        require([r for r in entries if r[-1] == patch_name] == [[project, sha, patch_name]],
                f"wrong series entry for {patch_name}")
    names = [r[-1] for r in entries]
    require(names.index("0126-updater-github-ota-and-non-ab-fixes.patch") <
            names.index("0147-updater-local-timezone-and-version-display.patch"),
            "0147 must follow 0126")
    require(names.index("0140-sagit-earbuds-popup.patch") <
            names.index("0146-sagit-release-version-17-0-6.patch"),
            "0146 must follow 0140")

    # Verify 0125 + 0129 stack cleanly on top of device/xiaomi/sagit checkpoint files.
    with tempfile.TemporaryDirectory() as stmp:
        sr = Path(stmp)
        for rel in ("lineage_sagit.mk", "GameMode/src/org/lineageos/sagit/gamemode/GameModeActivity.java"):
            (sr / rel).parent.mkdir(parents=True, exist_ok=True)
            (sr / rel).write_bytes(
                subprocess.check_output(["git", "-C", SAGIT, "show", f"{sagit_head}:{rel}"])
            )
        for pname, inc in (
            ("0102-sagit-memory-property.patch", "lineage_sagit.mk"),
            ("0125-sagit-enable-updater.patch", "lineage_sagit.mk"),
            ("0129-sagit-gamemode-query-service-games.patch", "GameMode/*"),
            ("0133-sagit-aperture-and-photos.patch", "lineage_sagit.mk"),
            ("0140-sagit-earbuds-popup.patch", "lineage_sagit.mk"),
            ("0146-sagit-release-version-17-0-6.patch", "lineage_sagit.mk"),
        ):
            run("git", "apply", "--whitespace=error-all", f"--include={inc}",
                directory / pname, cwd=sr)
        mk = (sr / "lineage_sagit.mk").read_text()
        require("Updater" in mk and "net.pixelos.build_type=tuned" in mk,
                "0125 must enable Updater and net.pixelos.build_type=tuned")
        require("CUSTOM_PLATFORM_VERSION := 17.0.6" in mk
                and mk.index("CUSTOM_PLATFORM_VERSION := 17.0.6") <
                mk.index("vendor/custom/config/common_mini_phone.mk"),
                "0146 must set CUSTOM_PLATFORM_VERSION before inheriting vendor/custom")
        act = (sr / "GameMode/src/org/lineageos/sagit/gamemode/GameModeActivity.java").read_text()
        require("games.getGameModeInfo(app.packageName)" in act
                and "FLAG_UPDATED_SYSTEM_APP" in act
                and "app.isSystemApp()" not in act,
                "0129 must delegate game discovery via public SDK flags")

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

    # Verify 0147 local timezone and human build summary patch tokens.
    p147 = (directory / "0147-updater-local-timezone-and-version-display.patch").read_text()
    for token in (
        "ZoneId.systemDefault()",
        "TimeZone.getDefault()",
        "fun formatBuildNumber(",
        "val displayBuildNumber: String",
        "DeviceInfoUtils.displayBuildNumber",
    ):
        require(token in p147, f"0147 missing required token: {token}")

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
    print("Updater patches (0125-0127, 0145-0147), GameMode UI (0129), and static OTA feed gate passed.")
