#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Static Stage A verifier and host Java test suite for 0137-sagit-geek-suite-ui.patch."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

import check_common as base
from check_common import ROOT, SAGIT, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
PATCH_129 = "0129-sagit-gamemode-query-service-games.patch"
PATCH_137 = "0137-sagit-geek-suite-ui.patch"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
MAX_BUSINESS_LINES = 500

PRIVILEGED_PERMS = {
    "android.permission.ACCESS_FPS_COUNTER",
    "android.permission.CONTROL_DISPLAY_COLOR_TRANSFORMS",
    "android.permission.MANAGE_GAME_MODE",
    "android.permission.REAL_GET_TASKS",
    "android.permission.WRITE_SECURE_SETTINGS",
    "lineageos.permission.HARDWARE_ABSTRACTION_ACCESS",
    "lineageos.permission.MANAGE_LIVEDISPLAY",
}
NON_PRIVILEGED_PERMS = {
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.SYSTEM_ALERT_WINDOW",
}

JAVA_TEST_HARNESS = r"""
package org.lineageos.sagit.gamemode;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;

public final class GeekUiHostTest {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    private static void checkNear(float actual, float expected, float eps, String msg) {
        if (Float.isNaN(actual) || Math.abs(actual - expected) > eps) {
            throw new AssertionError(msg + " expected=" + expected + " actual=" + actual);
        }
    }

    private static void testCustomGameListCodec() {
        check(CustomGameListCodec.SECURE_KEY.equals("sagit_game_custom_packages"), "key");
        check(CustomGameListCodec.parse(null).isEmpty(), "null parse");
        check(CustomGameListCodec.parse("").isEmpty(), "empty parse");
        check(CustomGameListCodec.isValidPackageSyntax("com.miHoYo.Yuanshen"), "valid camel");
        check(!CustomGameListCodec.isValidPackageSyntax("singleword"), "reject single");
        check(!CustomGameListCodec.isValidPackageSyntax("com.1bad.pkg"), "reject digit start");
        check(!CustomGameListCodec.isValidPackageSyntax("com.bad space.pkg"), "reject space");
        check(CustomGameListCodec.isBlockedCorePackage("android"), "block android");
        check(CustomGameListCodec.isBlockedCorePackage("com.android.settings"), "block settings");
        check(CustomGameListCodec.isBlockedCorePackage("com.google.android.gms"), "block gms");
        check(CustomGameListCodec.isBlockedCorePackage("org.lineageos.sagit.gamemode"), "block self");
        check(CustomGameListCodec.isBlockedCorePackage("com.tencent.mm"), "block wechat");
        check(CustomGameListCodec.isBlockedCorePackage("com.tencent.mobileqq"), "block qq");
        check(!CustomGameListCodec.isEligibleCustomPackage("com.example.game", true), "reject sys");
        check(CustomGameListCodec.isEligibleCustomPackage("com.example.game", false), "allow user");

        String raw = "com.Foo.Game,com.foo.game,com.android.settings,bad,com.tencent.mm,org.demo.Rpg";
        Set<String> parsed = CustomGameListCodec.parse(raw);
        check(parsed.size() == 2, "dedup+filter size=" + parsed.size());
        check(CustomGameListCodec.encode(parsed).equals("com.Foo.Game,org.demo.Rpg"), "preserve case");
        String added = CustomGameListCodec.add("com.Foo.Game", "com.bar.Race");
        check(added.equals("com.Foo.Game,com.bar.Race"), "add=" + added);
        check(CustomGameListCodec.add(added, "com.android.systemui").equals(added), "block add");
        String removed = CustomGameListCodec.remove(added, "com.foo.game");
        check(removed.equals("com.bar.Race"), "case-insensitive remove=" + removed);
        check(CustomGameListCodec.remove(removed, "com.bar.Race").isEmpty(), "empty after remove");

        List<String> many = new ArrayList<>();
        for (int i = 0; i < 80; i++) many.add("com.game.app" + i);
        String capped = CustomGameListCodec.encode(many);
        check(CustomGameListCodec.parse(capped).size() == 64, "cap at 64");
    }

    private static void testColorPresetSpec() {
        checkNear(ColorPresetSpec.clampRgb(0.10f), 0.50f, 1e-4f, "clamp min rgb");
        checkNear(ColorPresetSpec.clampRgb(1.50f), 1.00f, 1e-4f, "clamp max rgb");
        checkNear(ColorPresetSpec.clampRgb(Float.NaN), 1.00f, 1e-4f, "clamp nan rgb");
        check(ColorPresetSpec.rgbFloatToPercent(0.76f) == 76, "rgb pct");
        checkNear(ColorPresetSpec.offsetToHardware(0.0f, -0.5f, 0.0f, 0.5f), 0.0f, 1e-4f, "center");
        checkNear(ColorPresetSpec.offsetToHardware(0.5f, -0.5f, 0.0f, 0.5f), 0.25f, 1e-4f, "pos");
        checkNear(ColorPresetSpec.offsetToHardware(-1.0f, -0.5f, 0.0f, 0.5f), -0.5f, 1e-4f, "neg");
        checkNear(ColorPresetSpec.hardwareToOffset(0.25f, -0.5f, 0.0f, 0.5f), 0.5f, 1e-4f, "inv");
        check(ColorPresetSpec.offsetToProgress(0.0f) == 100, "mid slider");
        checkNear(ColorPresetSpec.progressToOffset(200), 1.0f, 1e-4f, "max slider");
        check(ColorPresetSpec.clampExtraDimStrength(5, 10, 90) == 10, "dim min");
        check(ColorPresetSpec.clampExtraDimStrength(99, 10, 90) == 90, "dim max");
        for (ColorPresetSpec p : ColorPresetSpec.values()) {
            ColorPresetSpec matched = ColorPresetSpec.matchPreset(
                    p.red, p.green, p.blue, p.saturationOffset, p.contrastOffset,
                    true, p.extraDim, true);
            check(matched == p, "match preset " + p.id);
        }
        check(ColorPresetSpec.matchPreset(0.7f, 0.8f, 0.9f, 0f, 0f, true, false, true) == null,
                "custom returns null");
    }

    private static void testTelemetryParser() {
        check(TelemetryParser.sanitizeChargeLimit("80") == 80, "limit 80");
        check(TelemetryParser.sanitizeChargeLimit("75") == 75, "limit 75");
        check(TelemetryParser.sanitizeChargeLimit("85") == 85, "limit 85");
        check(TelemetryParser.sanitizeChargeLimit("90") == 90, "limit 90");
        check(TelemetryParser.sanitizeChargeLimit("50") == 0, "invalid limit -> 0");
        check(TelemetryParser.sanitizeChargeLimit("abc") == 0, "non-int limit -> 0");
        check(TelemetryParser.parseBoolProp("1"), "bool 1");
        check(!TelemetryParser.parseBoolProp("0"), "bool 0");

        TelemetryParser.TelemetrySnapshot s = TelemetryParser.parseTelemetry(
                "v1,1,515,82,365,1500000,4200000,1,charging,normal,1,0");
        check(s.valid && s.live, "valid live");
        check(s.gpuMhz == 515 && s.capacityPct == 82, "gpu/cap");
        checkNear(s.tempC, 36.5f, 0.01f, "tempC");
        checkNear(s.voltageV, 4.20f, 0.01f, "voltageV");
        check(s.hasCurrent && s.currentMa == 1500, "currentMa");
        checkNear(s.powerW, 6.3f, 0.05f, "powerW");
        check(s.plugged && s.chargingStatus.equals("charging"), "online/status");
        check(s.bypassState == TelemetryParser.BypassState.NORMAL, "normal state");

        TelemetryParser.TelemetrySnapshot bypass = TelemetryParser.parseTelemetry(
                "v1,1,670,79,340,0,4150000,1,not_charging,manual_bypass,0,0");
        check(bypass.bypassState == TelemetryParser.BypassState.MANUAL_BYPASS, "manual bypass");
        check(!bypass.chargingEnabled && bypass.currentMa == 0, "bypass 0mA");
        checkNear(bypass.powerW, 0.0f, 0.01f, "bypass 0W");

        check(TelemetryParser.parseTelemetry(
                "v1,0,-1,80,350,0,-1,1,not_charging,charge_limit,0,0").bypassState
                == TelemetryParser.BypassState.LIMIT_HOLD, "charge_limit");
        check(TelemetryParser.parseTelemetry(
                "v1,1,515,60,390,0,4050000,1,not_charging,game_bypass,0,0").bypassState
                == TelemetryParser.BypassState.GAME_BYPASS, "game_bypass");
        check(TelemetryParser.parseTelemetry(
                "v1,1,257,15,330,1200000,3750000,1,charging,floor_manual,1,0").bypassState
                == TelemetryParser.BypassState.FLOOR_RESUME, "floor_manual");
        check(TelemetryParser.parseTelemetry(
                "v1,1,257,25,330,1200000,3800000,1,charging,floor_game,1,0").bypassState
                == TelemetryParser.BypassState.FLOOR_RESUME, "floor_game");
        check(TelemetryParser.parseTelemetry(
                "v1,1,257,50,510,0,4000000,1,not_charging,normal,1,7").bypassState
                == TelemetryParser.BypassState.THERMAL_GUARD, "thermal cutoff");
        check(TelemetryParser.parseTelemetry(
                "v1,0,-1,-1,-999,0,-1,0,unknown,fault,1,0").bypassState
                == TelemetryParser.BypassState.FAULT, "fault");
        check(!TelemetryParser.parseTelemetry("v2,1,0").valid, "bad version");
        check(!TelemetryParser.parseTelemetry("").valid, "empty telemetry");

        check(TelemetryParser.parseCpuKhzToMhz("1900800\n") == 1900, "cpu mhz");
        check(TelemetryParser.parseCpuKhzToMhz("bad") == -1, "bad cpu");
        TelemetryParser.MemoryStats mem = TelemetryParser.parseMemInfo(
                "MemTotal:        5800000 kB\nMemAvailable:    2400000 kB\n"
                + "SwapTotal:       2097152 kB\nSwapFree:        1048576 kB\n");
        check(mem.memTotalMiB == 5664 && mem.memAvailableMiB == 2343, "mem MiB");
        check(mem.swapTotalMiB == 2048 && mem.swapUsedMiB == 1024, "swap MiB");
        check(TelemetryParser.formatCpuGhz(1900, 2457).equals("1.90/2.46G"), "cpu fmt");
        check(TelemetryParser.isChineseLocale(Locale.SIMPLIFIED_CHINESE), "zh locale");
        check(!TelemetryParser.isChineseLocale(Locale.US), "en locale");
        check(TelemetryParser.formatMemoryLine(mem, true).equals("内存 3.2G/5.5G (压缩1.0G)"),
                "zh zram fmt=" + TelemetryParser.formatMemoryLine(mem, true));
        check(TelemetryParser.formatMemoryLine(mem, false).equals("RAM 3.2G/5.5G (ZRAM 1.0G)"),
                "en zram fmt=" + TelemetryParser.formatMemoryLine(mem, false));
        TelemetryParser.MemoryStats expMem = new TelemetryParser.MemoryStats(5721, 3276, 4095, 1843);
        check(TelemetryParser.formatMemoryLine(expMem, true).equals("内存 2.4G/5.6G (压缩+扩展1.8G/4G)"),
                "zh exp fmt=" + TelemetryParser.formatMemoryLine(expMem, true));
        check(TelemetryParser.formatMemoryLine(expMem, false).equals("RAM 2.4G/5.6G (Swap 1.8G/4G)"),
                "en exp fmt=" + TelemetryParser.formatMemoryLine(expMem, false));
        TelemetryParser.MemoryStats noSwap = new TelemetryParser.MemoryStats(5721, 3276, 0, 0);
        check(TelemetryParser.formatMemoryLine(noSwap, true).equals("内存 2.4G/5.6G (未开扩展)"),
                "zh off fmt=" + TelemetryParser.formatMemoryLine(noSwap, true));
        check(TelemetryParser.formatMemoryLine(noSwap, false).equals("RAM 2.4G/5.6G (Swap off)"),
                "en off fmt=" + TelemetryParser.formatMemoryLine(noSwap, false));
        check(TelemetryParser.formatMemoryLine(TelemetryParser.MemoryStats.EMPTY, true).equals("内存 --"),
                "zh empty fmt");
        check(TelemetryParser.formatMemoryLine(null, false).equals("RAM --"), "en empty fmt");
    }

    public static void main(String[] args) {
        testCustomGameListCodec();
        testColorPresetSpec();
        testTelemetryParser();
    }
}
"""


def _check_patch_scope(patch_path: Path) -> None:
    text = patch_path.read_text(encoding="utf-8")
    files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", text, re.M)
    require(bool(files), f"{patch_path.name} has no diff entries")
    for src, dst in files:
        require(src.startswith("GameMode/") and dst.startswith("GameMode/"),
                f"{patch_path.name} touched out-of-scope file: {src} -> {dst}")


def _check_bp_and_manifest(gm: Path) -> None:
    bp = (gm / "Android.bp").read_text(encoding="utf-8")
    for token in (
        'name: "SagitGameMode"',
        'certificate: "platform"',
        "platform_apis: true",
        "product_specific: true",
        "privileged: true",
        'privapp_allowlist: "privapp-permissions.xml"',
    ):
        require(token in bp, f"Android.bp missing {token}")
    require("sdk_version:" not in bp, "Android.bp must not set sdk_version alongside platform_apis")

    manifest = ET.parse(gm / "AndroidManifest.xml").getroot()
    require(manifest.get("package") == "org.lineageos.sagit.gamemode", "wrong package")
    require(manifest.get(f"{ANDROID_NS}sharedUserId") is None, "must not set sharedUserId")
    uses = {el.get(f"{ANDROID_NS}name") for el in manifest.findall("uses-permission")}
    require(uses == PRIVILEGED_PERMS | NON_PRIVILEGED_PERMS,
            f"unexpected manifest permissions: {sorted(uses)}")

    priv_root = ET.parse(gm / "privapp-permissions.xml").getroot()
    priv_pkg = priv_root.find("privapp-permissions")
    require(priv_pkg is not None and priv_pkg.get("package") == "org.lineageos.sagit.gamemode",
            "invalid privapp-permissions.xml package")
    priv_perms = {el.get("name") for el in priv_pkg.findall("permission")}
    require(priv_perms == PRIVILEGED_PERMS,
            f"privapp-permissions mismatch: {sorted(priv_perms)}")

    app = manifest.find("application")
    require(app is not None, "missing <application>")
    acts = {a.get(f"{ANDROID_NS}name"): a for a in app.findall("activity")}
    expected_acts = {
        ".GameModeActivity": (
            "com.android.settings.category.ia.system",
            "org.lineageos.sagit.gamemode.game",
        ),
        ".BatteryProtectionActivity": (
            "com.android.settings.category.ia.battery",
            "org.lineageos.sagit.gamemode.battery",
        ),
        ".DisplayCalibrationActivity": (
            "com.android.settings.category.ia.display",
            "org.lineageos.sagit.gamemode.display",
        ),
    }
    seen_affinities: set[str] = set()
    for name, (category, affinity) in expected_acts.items():
        act = acts.get(name)
        require(act is not None and act.get(f"{ANDROID_NS}exported") == "true", f"missing {name}")
        got_affinity = act.get(f"{ANDROID_NS}taskAffinity")
        require(got_affinity == affinity, f"{name} wrong taskAffinity: {got_affinity!r}")
        seen_affinities.add(got_affinity)
        metas = {m.get(f"{ANDROID_NS}name"): m.get(f"{ANDROID_NS}value")
                 for m in act.findall("meta-data")}
        require(metas.get("com.android.settings.category") == category,
                f"{name} wrong IA category: {metas}")
    require(len(seen_affinities) == len(expected_acts), "activity taskAffinities must be distinct")

    svcs = {s.get(f"{ANDROID_NS}name"): s for s in app.findall("service")}
    tile = svcs.get(".GeekPanelTileService")
    require(tile is not None
            and tile.get(f"{ANDROID_NS}permission") == "android.permission.BIND_QUICK_SETTINGS_TILE"
            and tile.get(f"{ANDROID_NS}exported") == "true",
            "invalid GeekPanelTileService manifest declaration")
    hud = svcs.get(".PerfOverlayService")
    require(hud is not None
            and hud.get(f"{ANDROID_NS}exported") == "false"
            and hud.get(f"{ANDROID_NS}foregroundServiceType") == "specialUse",
            "invalid PerfOverlayService manifest declaration")
    props = {p.get(f"{ANDROID_NS}name"): p.get(f"{ANDROID_NS}value")
             for p in hud.findall("property")}
    require("android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" in props,
            "PerfOverlayService missing PROPERTY_SPECIAL_USE_FGS_SUBTYPE")


def _check_resources_and_limits(gm: Path) -> None:
    xml_files = sorted(gm.rglob("*.xml"))
    java_files = sorted(gm.rglob("*.java"))
    require(len(java_files) == 15, f"expected 15 Java files, got {len(java_files)}")

    for path in [*java_files, *xml_files, gm / "Android.bp"]:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        require(lines <= MAX_BUSINESS_LINES,
                f"{path.relative_to(gm)} exceeds {MAX_BUSINESS_LINES} lines ({lines})")

    for xf in xml_files:
        ET.parse(xf)

    en_root = ET.parse(gm / "res/values/strings.xml").getroot()
    zh_root = ET.parse(gm / "res/values-zh-rCN/strings.xml").getroot()
    en_keys = {el.get("name") for el in en_root.findall("string")}
    zh_keys = {el.get("name") for el in zh_root.findall("string")}
    require(en_keys == zh_keys, f"strings parity mismatch: en-zh={en_keys - zh_keys}, zh-en={zh_keys - en_keys}")

    # Reject multiple non-positional '%' substitutions unless formatted="false" (aapt2 compile gate).
    for label, sroot in (("values/strings.xml", en_root), ("values-zh-rCN/strings.xml", zh_root)):
        for el in sroot.findall("string"):
            if el.get("formatted") == "false":
                continue
            text = (el.text or "").replace("%%", "")
            tokens = re.findall(r"%(?!\d+\$)", text)
            require(len(tokens) <= 1,
                    f"{label} string '{el.get('name')}' has multiple non-positional '%' "
                    f"without formatted=\"false\"")

    color_keys = {el.get("name") for el in ET.parse(gm / "res/values/colors.xml").getroot().findall("color")}
    drawable_keys = {p.stem for p in (gm / "res/drawable").glob("*.xml")}
    layout_keys = {p.stem for p in (gm / "res/layout").glob("*.xml")}
    id_keys: set[str] = set()
    for lf in (gm / "res/layout").glob("*.xml"):
        id_keys.update(re.findall(r"@\+id/([A-Za-z0-9_]+)", lf.read_text(encoding="utf-8")))

    all_java = "\n".join(p.read_text(encoding="utf-8") for p in java_files)
    all_xml = "\n".join(p.read_text(encoding="utf-8") for p in xml_files)

    for kind, defined in (("string", en_keys), ("color", color_keys),
                          ("drawable", drawable_keys), ("layout", layout_keys), ("id", id_keys)):
        refs = set(re.findall(rf"(?<!android\.)\bR\.{kind}\.([A-Za-z0-9_]+)", all_java))
        missing = refs - defined
        require(not missing, f"unresolved Java R.{kind}.*: {sorted(missing)}")
    for kind, defined in (("string", en_keys), ("color", color_keys),
                          ("drawable", drawable_keys), ("layout", layout_keys)):
        refs = set(re.findall(rf"(?<!android:)(?<!\*)@{kind}/([A-Za-z0-9_]+)", all_xml))
        missing = refs - defined
        require(not missing, f"unresolved XML @{kind}/: {sorted(missing)}")

    # Verify cross-worker contracts and API safety tokens.
    for token in (
        "sagit_game_custom_packages",
        "persist.sys.sagit.charge_limit",
        "persist.sys.sagit.charge_bypass",
        "persist.sys.sagit.game_bypass",
        "sys.sagit.telemetry.enable",
        "vendor.sagit.telemetry",
        "REDUCE_BRIGHT_COLORS_PERSIST_ACROSS_REBOOTS",
        "LiveDisplayManager",
        "GameModeConfiguration.Builder",
        "registerTaskFpsCallback",
        "startActivityAndCollapse(pending)",
        "FOREGROUND_SERVICE_TYPE_SPECIAL_USE",
        "APPEARANCE_LIGHT_STATUS_BARS",
        "APPEARANCE_LIGHT_NAVIGATION_BARS",
        "requestAddTileService",
        "TILE_ADD_REQUEST_RESULT_TILE_ADDED",
        "TILE_ADD_REQUEST_RESULT_TILE_ALREADY_ADDED",
    ):
        require(token in all_java, f"missing required contract token in Java: {token}")
    require("SecurityException | RuntimeException" not in all_java
            and "RuntimeException | SecurityException" not in all_java,
            "invalid Java multi-catch between subclass SecurityException and RuntimeException")

    src_dir = gm / "src/org/lineageos/sagit/gamemode"
    ui_helper = (src_dir / "UiHelper.java").read_text(encoding="utf-8")
    require("APPEARANCE_LIGHT_STATUS_BARS" in ui_helper
            and "setSystemBarsAppearance(" in ui_helper
            and "requestAddTileService(" in ui_helper,
            "UiHelper missing light status bar contrast or requestAddTileService helper")
    for act_file in ("BatteryProtectionActivity.java", "GameModeActivity.java"):
        require("requestPinGeekPanelTile(" in (src_dir / act_file).read_text(encoding="utf-8"),
                f"{act_file} missing one-tap Geek Panel QS tile pin trigger")
    geek_dialog = (src_dir / "GeekPanelDialog.java").read_text(encoding="utf-8")
    feat_pos = geek_dialog.find("requestWindowFeature(Window.FEATURE_NO_TITLE)")
    create_pos = geek_dialog.find("protected void onCreate(")
    require(0 <= feat_pos < create_pos,
            "GeekPanelDialog must call requestWindowFeature(Window.FEATURE_NO_TITLE) in constructor before onCreate")
    bat_xml = ET.parse(gm / "res/layout/activity_battery_protection.xml").getroot()
    metric_ids = {"metric_temp_value", "metric_voltage_value",
                  "metric_current_value", "metric_power_value"}
    sized = {el.get(f"{ANDROID_NS}id", "").removeprefix("@+id/")
             for el in bat_xml.iter("TextView")
             if el.get(f"{ANDROID_NS}autoSizeTextType") == "uniform"
             and el.get(f"{ANDROID_NS}maxLines") == "1"}
    require(metric_ids <= sized, f"telemetry values missing autoSize uniform/maxLines: {metric_ids - sized}")
    require('android:paddingEnd="6dp"' in (gm / "res/layout/activity_battery_protection.xml").read_text(encoding="utf-8"),
            "activity_battery_protection.xml missing horizontal spacing between telemetry columns")
    panel_xml = ET.parse(gm / "res/layout/dialog_geek_panel.xml").getroot()
    panel_mem = [el for el in panel_xml.iter("TextView")
                 if el.get(f"{ANDROID_NS}id") == "@+id/panel_live_line3"]
    require(len(panel_mem) == 1
            and panel_mem[0].get(f"{ANDROID_NS}maxLines") == "1"
            and panel_mem[0].get(f"{ANDROID_NS}autoSizeTextType") == "uniform",
            "dialog_geek_panel.xml missing single-line auto-sized panel_live_line3 RAM readout")
    hud_xml = ET.parse(gm / "res/layout/overlay_perf_hud.xml").getroot()
    hud_mem = [el for el in hud_xml.iter("TextView")
               if el.get(f"{ANDROID_NS}id") == "@+id/hud_memory"]
    require(len(hud_mem) == 1 and hud_mem[0].get(f"{ANDROID_NS}maxLines") == "1",
            "overlay_perf_hud.xml hud_memory must enforce maxLines=1")
    require("/proc/swaps" not in all_java,
            "GameMode must not read /proc/swaps (forbidden by app_neverallows)")

    # Parse every Java source file with the JDK syntax parser.
    run("java", ROOT / "tools/ParseJava.java", *java_files, timeout=60)


def _run_host_java_tests(gm: Path) -> None:
    src_dir = gm / "src/org/lineageos/sagit/gamemode"
    with tempfile.TemporaryDirectory(prefix="sagit-geek-ui-test-") as tmp:
        root = Path(tmp)
        pkg = root / "org/lineageos/sagit/gamemode"
        pkg.mkdir(parents=True)
        helpers = ("CustomGameListCodec.java", "ColorPresetSpec.java", "TelemetryParser.java")
        paths = []
        for name in helpers:
            dst = pkg / name
            dst.write_text((src_dir / name).read_text(encoding="utf-8"), encoding="utf-8")
            paths.append(dst)
        test_file = pkg / "GeekUiHostTest.java"
        test_file.write_text(JAVA_TEST_HARNESS, encoding="utf-8")
        paths.append(test_file)
        run("javac", "--release", "17", "-Xlint:all", "-Werror", "-proc:none",
            *paths, cwd=root, timeout=30)
        run("java", "-cp", root, "org.lineageos.sagit.gamemode.GeekUiHostTest",
            cwd=root, timeout=15)


def check(directory: Path | None = None) -> None:
    patch_dir = directory or (ROOT / "patches/phase5-tuned")
    p129 = patch_dir / PATCH_129
    p137 = patch_dir / PATCH_137
    _check_patch_scope(p137)

    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")
    with tempfile.TemporaryDirectory(prefix="sagit-geek-ui-apply-") as tmp:
        repo = Path(tmp)
        run("git", "init", "-q", cwd=repo)
        tracked = subprocess.check_output(
            ["git", "-C", SAGIT, "ls-tree", "-r", "--name-only", sagit_head, "GameMode"],
            text=True,
        ).splitlines()
        for rel in tracked:
            dst = repo / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(subprocess.check_output(
                ["git", "-C", SAGIT, "show", f"{sagit_head}:{rel}"]))
        run("git", "add", "GameMode", cwd=repo)
        run("git", "-c", "user.name=test", "-c", "user.email=test@local",
            "commit", "-q", "-m", "base", cwd=repo)
        run("git", "apply", "--index", "--whitespace=error-all", p129, cwd=repo)
        run("git", "apply", "--index", "--whitespace=error-all", p137, cwd=repo)

        gm = repo / "GameMode"
        _check_bp_and_manifest(gm)
        _check_resources_and_limits(gm)
        _run_host_java_tests(gm)

        run("git", "apply", "--reverse", "--index", p137, cwd=repo)
        run("git", "apply", "--reverse", "--index", p129, cwd=repo)
        run("git", "diff", "--quiet", "HEAD", cwd=repo)

    print("Geek Suite UI (0137): patch stack/reverse, manifest/privapp, resources/i18n, "
          "500-line cap, ParseJava (15 files), and host Java unit tests passed.")


if __name__ == "__main__":
    check()
