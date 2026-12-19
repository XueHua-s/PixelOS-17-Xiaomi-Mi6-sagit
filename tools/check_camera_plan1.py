#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic Stage A checks for Plan 1 Camera, Photos & Wallpaper budget (0130-0133)."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_common as base
from check_common import COMMON, GMS, REF, ROOT, SAGIT, require, run
import check_package_upgrade as pkg_upgrade

CHECKPOINT = "checkpoint-phase4-gamemode"
THEMEPICKER_BASE = "28a194eb2eeddb8985723501a1688a9b71d3c356"
APERTURE_BASE = "4114d9387aae5509534bee29776edbc934c64c24"

SAFE_CAMERA_PROPS = (
    ("persist.vendor.camera.HAL3.enabled", "1"),
    ("persist.vendor.camera.cacmode.disable", "0"),
    ("persist.vendor.camera.cache.optimize", "1"),
    ("persist.vendor.camera.eis.enable", "1"),
    ("persist.vendor.camera.isp.analysis_en", "1"),
    ("persist.vendor.camera.ois.disable", "0"),
    ("persist.vendor.camera.ois.video", "1"),
    ("persist.vendor.camera.set.afd", "4"),
    ("persist.vendor.camera.tintless.enable", "1"),
)
FORBIDDEN_CAMERA_PROPS = (
    "persist.vendor.camera.feature.cac",
    "persist.vendor.camera.imglib.stillmore",
    "persist.vendor.camera.tintless=",
    "persist.vendor.camera.cpp.luma.dsdn",
    "persist.vendor.camera.tnr.preview",
    "persist.vendor.camera.tnr.video",
    "persist.vendor.camera.llnoise",
    "persist.vendor.camera.hal3.force.hdr",
)
PROTECTED_SF_PROPS = (
    ("debug.sf.use_phase_offsets_as_durations", "false"),
    ("ro.surface_flinger.vsync_event_phase_offset_ns", "2000000"),
    ("ro.surface_flinger.vsync_sf_event_phase_offset_ns", "6000000"),
    ("debug.sf.early_gl_phase_offset_ns", "3000000"),
    ("debug.sf.early_gl_app_phase_offset_ns", "2000000"),
)


def _patch_files(text: str) -> list[str]:
    return re.findall(r"^diff --git a/(\S+) b/\S+$", text, re.M)


def _check_patch_hygiene(path: Path, expected_base: str) -> str:
    require(path.is_file() and not path.is_symlink(), f"missing or symlinked patch: {path}")
    raw = path.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", raw),
            f"{path.name}: invalid format-patch header")
    require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"),
            f"{path.name}: trailing blank line at EOF")
    bases = re.findall(rb"^base-commit: ([0-9a-f]{40})$", raw, re.M)
    require(bases == [expected_base.encode()], f"{path.name}: base-commit mismatch ({bases})")
    return raw.decode("utf-8")


def _check_0130_themepicker(directory: Path) -> None:
    text = _check_patch_hygiene(
        directory / "0130-themepicker-defer-heavy-wallpapers.patch", THEMEPICKER_BASE
    )
    require(_patch_files(text) == ["common/common-vendor.mk", "products/themepicker.mk"],
            "0130 must touch only common/common-vendor.mk and products/themepicker.mk")
    removed = [ln[1:].strip() for ln in text.splitlines()
               if ln.startswith("-") and not ln.startswith("--- ")]
    for pkg in ("PixelWallpapers2025 \\", "PixelLiveWallpaperPrebuilt-26000013 \\",
                "MagicPortraitWallpapers \\", "MagicPortraitSymLink"):
        require(pkg in removed, f"0130 must remove {pkg}")
    for kept in ("WallpaperPickerGoogleRelease", "PixelThemesStub2025",
                 "WallpaperAIPrebuilt_10000372", "WallpaperEmojiPrebuilt-foldable-wallpaper",
                 "WallpaperEffect"):
        require(kept not in removed, f"0130 must not remove {kept}")
    require("+    libtensorflowlite_jni\n" in text, "0130 must preserve libtensorflowlite_jni")


def _check_0131_aperture(directory: Path) -> None:
    text = _check_patch_hygiene(
        directory / "0131-aperture-default-max-quality.patch", APERTURE_BASE
    )
    expected = [
        "app/src/main/java/org/lineageos/aperture/repositories/PreferencesRepository.kt",
        "app/src/main/res/xml/root_preferences.xml",
    ]
    require(_patch_files(text) == expected, f"0131 unexpected files: {_patch_files(text)}")
    for token in (
        "-        defaultValue = ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY,",
        "+        defaultValue = ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY,",
        ' ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY to "minimize_latency",',
        '-            app:defaultValue="minimize_latency"',
        '+            app:defaultValue="maximize_quality"',
    ):
        require(token in text, f"0131 missing expected hunk line: {token}")


def _check_0132_camera_isp(directory: Path, common_head: str) -> None:
    patch = directory / "0132-msm8998-camera-isp-quality.patch"
    text = _check_patch_hygiene(patch, common_head)
    require(_patch_files(text) == ["vendor.prop"], "0132 must touch only vendor.prop")

    prop_ctx = (COMMON / "sepolicy/vendor/property_contexts").read_text(encoding="utf-8")
    require(re.search(r"^persist\.vendor\.camera\.\s+u:object_r:camera_prop:s0$", prop_ctx, re.M),
            "camera_prop prefix missing from msm8998-common property_contexts")
    vinit = (COMMON / "sepolicy/vendor/vendor_init.te").read_text(encoding="utf-8")
    require("set_prop(vendor_init, camera_prop)" in vinit, "vendor_init lacks camera_prop set_prop")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "vendor.prop").write_bytes(
            subprocess.check_output(["git", "-C", COMMON, "show", f"{common_head}:vendor.prop"])
        )
        stack = [
            (directory / "0103-delay-zram-until-key-ready.patch", "vendor.prop"),
            (directory / "0110-sagit-vulkan-adreno.patch", "vendor.prop"),
            (directory / "0120-sagit-scheduling-io-and-render.patch", "vendor.prop"),
            (patch, "vendor.prop"),
        ]
        for p, inc in stack:
            run("git", "apply", "--whitespace=error-all", f"--include={inc}", p, cwd=root)
        lines = (root / "vendor.prop").read_text(encoding="utf-8").splitlines()
        for key, val in SAFE_CAMERA_PROPS:
            require([ln for ln in lines if ln.startswith(key + "=")] == [f"{key}={val}"],
                    f"0132 missing or duplicate {key}={val}")
            require(key.startswith("persist.vendor.camera."), f"unlabeled camera prop {key}")
        joined = "\n".join(lines)
        for bad in FORBIDDEN_CAMERA_PROPS:
            require(bad not in joined, f"0132 must not add unsafe/HAL1 prop: {bad}")
        for key, val in PROTECTED_SF_PROPS:
            require([ln for ln in lines if ln.startswith(key + "=")] == [f"{key}={val}"],
                    f"0132 altered protected SurfaceFlinger prop {key}")
        for p, inc in reversed(stack):
            run("git", "apply", "--reverse", f"--include={inc}", p, cwd=root)


def _check_0133_sagit_packages(directory: Path, sagit_head: str) -> None:
    patch = directory / "0133-sagit-aperture-and-photos.patch"
    text = _check_patch_hygiene(patch, sagit_head)
    require(_patch_files(text) == ["lineage_sagit.mk"], "0133 must touch only lineage_sagit.mk")

    # Verify Photos is unconditionally defined in vendor/pixel/gms with Gallery2+Glimpse overrides.
    gms_ref = REF / base.PROJECTS[GMS]
    bp = (gms_ref / "common/Android.bp").read_text(encoding="utf-8")
    photos_block = bp.split('name: "Photos",', 1)[1].split("\n}", 1)[0]
    for token in ('"Gallery2"', '"Glimpse"', "presigned: true", "product_specific: true"):
        require(token in photos_block, f"Photos Android.bp missing {token}")
    gms_mk = (gms_ref / "common/common-vendor.mk").read_text(encoding="utf-8")
    require("vendor/pixel/gms/common" in gms_mk, "GMS Soong namespace missing")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "lineage_sagit.mk").write_bytes(
            subprocess.check_output(["git", "-C", SAGIT, "show", f"{sagit_head}:lineage_sagit.mk"])
        )
        stack = [
            (directory / "0102-sagit-memory-property.patch", "lineage_sagit.mk"),
            (directory / "0121-sagit-game-plan-b-profiles.patch", "lineage_sagit.mk"),
            (directory / "0125-sagit-enable-updater.patch", "lineage_sagit.mk"),
            (patch, "lineage_sagit.mk"),
        ]
        for p, inc in stack:
            run("git", "apply", "--whitespace=error-all", f"--include={inc}", p, cwd=root)
        mk = (root / "lineage_sagit.mk").read_text(encoding="utf-8")
        for token in ("SAGIT_MINIMAL_GMS := true", "Updater", "Aperture", "Photos",
                      "net.pixelos.build_type=tuned", "ro.logd.debug_rate=120"):
            require(token in mk, f"0133 lineage_sagit.mk missing {token}")
        go_env = dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local")
        go_env.pop("GOROOT", None)
        run("go", "run", "-mod=readonly", ".", root / "lineage_sagit.mk",
            cwd=ROOT / "tools/androidsyntax", env=go_env)
        for p, inc in reversed(stack):
            run("git", "apply", "--reverse", f"--include={inc}", p, cwd=root)


def _check_package_upgrade_contract() -> None:
    require(not (set(pkg_upgrade.TUNED_ADDED) & set(pkg_upgrade.TUNED_REMOVED)),
            "TUNED_ADDED and TUNED_REMOVED overlap")
    expected_added = {
        pkg_upgrade.APERTURE: "org.lineageos.aperture",
        pkg_upgrade.APERTURE_LENS: "com.google.android.apps.googlecamera.fishfood",
        pkg_upgrade.APERTURE_OVERLAY: "org.lineageos.aperture.frameworksbaseoverlay",
        pkg_upgrade.APERTURE_RRO: "org.lineageos.aperture.auto_generated_rro_vendor__",
        pkg_upgrade.PHOTOS: "com.google.android.apps.photos",
    }
    for path, pkg in expected_added.items():
        require(pkg_upgrade.TUNED_ADDED.get(path) == pkg, f"missing TUNED_ADDED {path}")
    for path in (pkg_upgrade.CAMERA2, pkg_upgrade.GALLERY2, pkg_upgrade.WALLPAPER_STATIC,
                 pkg_upgrade.WALLPAPER_LIVE, pkg_upgrade.WALLPAPER_MAGIC):
        require(path in pkg_upgrade.TUNED_REMOVED, f"missing TUNED_REMOVED {path}")


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    directory = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    common_head = base.git(COMMON, "rev-parse", CHECKPOINT + "^{commit}")
    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")
    if entries is not None:
        expected_rows = (
            ("vendor/pixel/themepicker", THEMEPICKER_BASE, "0130-themepicker-defer-heavy-wallpapers.patch"),
            ("packages/apps/Aperture", APERTURE_BASE, "0131-aperture-default-max-quality.patch"),
            ("device/xiaomi/msm8998-common", common_head, "0132-msm8998-camera-isp-quality.patch"),
            ("device/xiaomi/sagit", sagit_head, "0133-sagit-aperture-and-photos.patch"),
        )
        for project, sha, patch_name in expected_rows:
            require([r for r in entries if r[-1] == patch_name] == [[project, sha, patch_name]],
                    f"wrong series entry for {patch_name}")
        names = [r[-1] for r in entries]
        require(names.index("0120-sagit-scheduling-io-and-render.patch") <
                names.index("0132-msm8998-camera-isp-quality.patch"), "0132 must follow 0120")
        require(names.index("0125-sagit-enable-updater.patch") <
                names.index("0133-sagit-aperture-and-photos.patch"), "0133 must follow 0125")

    _check_0130_themepicker(directory)
    _check_0131_aperture(directory)
    _check_0132_camera_isp(directory, common_head)
    _check_0133_sagit_packages(directory, sagit_head)
    _check_package_upgrade_contract()
    print("Camera Plan 1 (0130-0133), HAL3 ISP SELinux safety, Photos override, and upgrade gate passed.")


if __name__ == "__main__":
    check()
