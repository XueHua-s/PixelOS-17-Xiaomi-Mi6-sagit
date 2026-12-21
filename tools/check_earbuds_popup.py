#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline Stage A verifier and host Java 17 test suite for 0140 + 0144 earbuds popup stack."""

from __future__ import annotations

from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_common as base
from check_common import ROOT, SAGIT, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
SAGIT_BASE = "393b24467d6f59b09c8c68d30fc84176fb784ddd"
PATCH_140 = "0140-sagit-earbuds-popup.patch"
PATCH_144 = "0144-sagit-earbuds-airpods4-ble-fixes.patch"
PRIOR_SAGIT_PATCHES = (
    "0102-sagit-memory-property.patch", "0107-game-boost-expiry.patch",
    "0112-sagit-game-no-replay.patch", "0117-sagit-thermal-near-unthrottled.patch",
    "0121-sagit-game-plan-b-profiles.patch", "0125-sagit-enable-updater.patch",
    "0129-sagit-gamemode-query-service-games.patch", "0133-sagit-aperture-and-photos.patch",
)
POST_133_SAGIT_PATCHES = (
    "0134-sagit-charging-bypass-and-telemetry.patch", "0137-sagit-geek-suite-ui.patch",
)
POST_140_SAGIT_PATCHES = (
    "0141-sagit-enable-gesture-navigation-bar.patch",
    "0143-sagit-charging-actuator-readback-and-tests.patch",
    PATCH_144,
    "0146-sagit-release-version-17-0-6.patch",
)
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
MAX_BUSINESS_LINES = 500
PRIVILEGED_PERMS = {
    "android.permission.BLUETOOTH_PRIVILEGED",
    "android.permission.START_FOREGROUND_SERVICES_FROM_BACKGROUND",
}
DEFAULT_GRANT_PERMS = {
    "android.permission.BLUETOOTH_SCAN",
    "android.permission.BLUETOOTH_CONNECT",
    "android.permission.POST_NOTIFICATIONS",
}
ALL_MANIFEST_PERMS = PRIVILEGED_PERMS | DEFAULT_GRANT_PERMS | {
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
    "android.permission.RECEIVE_BOOT_COMPLETED",
    "android.permission.SYSTEM_ALERT_WINDOW",
    "android.permission.SYSTEM_APPLICATION_OVERLAY",
}

JAVA_TEST_HARNESS = r"""
package org.lineageos.sagit.earbuds;

public final class EarbudsHostTest {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    private static byte[] hex(String s) {
        String c = s.replace(" ", "");
        check((c.length() & 1) == 0, "odd hex");
        byte[] out = new byte[c.length() / 2];
        for (int i = 0; i < out.length; i++) out[i] = (byte) Integer.parseInt(c.substring(i * 2, i * 2 + 2), 16);
        return out;
    }

    private static void testAppleParser() {
        // AirPods Pro 2 USB-C (0x2420), unflipped (bit5=1), R=80% chg, L=90%, Case=70% chg, lid open ctr=3
        EarbudsState s = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 24 20 75 89 67 03 00 00 11 22 33 44 55 66 77 88 99 AA BB CC DD EE FF 00"), -55);
        check(s != null && s.ecosystem == EarbudsState.Ecosystem.APPLE && s.modelName.equals("AirPods Pro 2 (USB-C)"), "pro2");
        check(s.leftBattery == 90 && s.rightBattery == 80 && s.caseBattery == 70, "pro2 bat");
        check(!s.leftCharging && s.rightCharging && s.caseCharging && s.lidOpen && s.lidCounter == 3, "pro2 flags");

        // AirPods 3 (0x1320), flipped (bit5=0): high=L(60%), low=R(100%), chg=0x01(R), lid closed (0x0A)
        EarbudsState f = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 13 20 15 6A 15 0A 00 00 11 22 33 44 55 66 77 88 99 AA BB CC DD EE FF 00"), -58);
        check(f != null && f.modelName.equals("AirPods (3rd Gen)"), "ap3");
        check(f.leftBattery == 60 && f.rightBattery == 100 && f.caseBattery == 50, "ap3 flipped bat");
        check(!f.leftCharging && f.rightCharging && !f.caseCharging && !f.lidOpen && f.lidCounter == 2, "ap3 flags");

        // AirPods Max (0x0A20), headphones single battery 70% charging
        EarbudsState m = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 0A 20 75 F7 1F 00 00 00 11 22 33 44 55 66 77 88 99 AA BB CC DD EE FF 00"), -60);
        check(m != null && m.formFactor == EarbudsState.FormFactor.HEADPHONES && m.singleBattery == 70 && m.singleCharging && m.lidOpen, "max");

        // Concatenated Apple Continuity TLV (0x10 Nearby Info + 0x07 Beats Fit Pro 0x1220)
        EarbudsState b = AppleAirPodsParser.parseAdvertisement(
                hex("10 05 01 02 03 04 05 07 19 01 12 20 75 55 0A 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -52);
        check(b != null && b.modelName.equals("Beats Fit Pro") && b.leftBattery == 50 && b.caseBattery == 100, "beats");

        check(AppleAirPodsParser.parseAdvertisement(hex("07 19 01 24 20"), -50) == null, "reject short");
        check(AppleAirPodsParser.parseAdvertisement(hex("10 19 01 24 20 75 89 67 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -50) == null, "reject non-07");
        check(AppleAirPodsParser.parseAdvertisement(hex("07 19 01 99 99 75 89 67 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -50) == null, "reject unknown model");
        // AirPods 4 (0x1920) real-device regressions (CAPod #225 / #603 / #609):
        // 1) Prefix 0x07 identity/connect frame must be rejected fail-closed.
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 07 19 20 35 DF DE 46 76 CE 66 5C F4 6E BA B6 AC 1B 69 4C A7 D8 09 BF 9A 04"), -60) == null, "reject ap4 prefix 07");
        // 2) Both pods out of case / in-ear (status=0x2B, case=0xF) must not trigger lid-open popup.
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 2B 33 8F 11 00 04 59 D4 57 20 0F 1C 13 38 B2 00 74 E9 DD 70 D7 A5"), -62) == null, "ignore ap4 in-ear");
        // 2b) Both pods in-ear with cached non-0xF case battery must NOT fire phantom lid-open popups.
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 2B 33 84 11 00 04 59 D4 57 20 0F 1C 13 38 B2 00 74 E9 DD 70 D7 A5"), -60) == null, "ignore ap4 in-ear cached case");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 0E 20 0B 98 94 52 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -58) == null, "ignore capod in-ear cached case");
        // 2c) Empty case with neither pod in-ear (status=0x00, case=50%) still reports lid-open.
        EarbudsState emptyCase = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 00 FF 05 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60);
        check(emptyCase != null && emptyCase.lidOpen && emptyCase.caseBattery == 50, "empty case open");
        // 3) Out-of-case pod broadcasting bit4-only (0x10) has stale lid byte -> must be ignored.
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 10 99 0F 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -62) == null, "ignore stale bit4");
        // 4) AirPods 4 lid-open in case (status=0x75, lid=0x31) & unknown-battery wake/pairing frame (FF 0F).
        EarbudsState ap4 = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 75 AA B9 31 00 04 67 9A 57 DF BE F6 90 52 B0 04 1F 8D 89 DA F4 9E"), -76);
        check(ap4 != null && ap4.modelName.equals("AirPods 4") && ap4.lidOpen && ap4.leftBattery == 100 && ap4.caseBattery == 90, "ap4 open");
        EarbudsState ap4Wake = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 75 FF 0F 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -75);
        check(ap4Wake != null && ap4Wake.modelName.equals("AirPods 4") && ap4Wake.lidOpen && !ap4Wake.hasDetailedBattery(), "ap4 pairing wake");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 19 20 75 FF 0F 0B 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -75) == null, "reject closed all unknown");
        // 5) Nibbles 11..14 clamp to 100% rather than dropping the packet.
        EarbudsState clamp = AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 24 20 75 C9 07 03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -50);
        check(clamp != null && clamp.rightBattery == 100 && clamp.leftBattery == 90, "clamp nibble C");
        // 6) Newer Apple & Beats models.
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 27 20 75 99 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60).modelName.equals("AirPods Pro 3"), "pro3");
        check(AppleAirPodsParser.parseAdvertisement(
                hex("07 19 01 36 20 75 99 08 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00"), -60).modelName.equals("AirPods 5"), "ap5");
        check(AppleAirPodsParser.parseConnected("AA:BB:CC:DD:EE:FF", "Beats Solo Buds", 80).formFactor == EarbudsState.FormFactor.TWS_BUDS, "solo buds tws");
    }

    private static void testSamsungParser() {
        EarbudsState s = SamsungBudsParser.parseAdvertisement(
                hex("42 09 81 02 14 15 03 21 01 17 28 0C 01 47 01 55 D0 3E"), null, -56);
        check(s != null && s.ecosystem == EarbudsState.Ecosystem.SAMSUNG && s.modelName.equals("Galaxy Buds2 Pro"), "buds2pro");
        check(s.leftBattery == 85 && s.rightBattery == 80 && s.rightCharging && s.caseBattery == 62, "samsung bat");

        EarbudsState s3 = SamsungBudsParser.parseAdvertisement(hex("42 04 01 01 09 64 5A 7F 00 00 00 00"), null, -60);
        check(s3 != null && s3.modelName.equals("Galaxy Buds3 Pro") && s3.leftBattery == 100 && s3.caseBattery == -1, "buds3");
        check(SamsungBudsParser.parseAdvertisement(hex("42 09 81 02 99 99 03 21 01 17 28 0C 01 47"), null, -50) == null, "reject non-buds");
        check(SamsungBudsParser.parseAdvertisement(hex("42 09 81 02 14 15 03 21 01 17 28 0C 01 47 01 69 50 40"), null, -50) == null, "reject bad bat");

        EarbudsState conn = SamsungBudsParser.parseConnected("AA:BB:CC:DD:EE:FF", "Galaxy Buds FE", 77, -1, -1, -1, false, false, false);
        check(conn != null && conn.singleBattery == 77 && !conn.hasDetailedBattery(), "samsung conn");
    }

    private static void testGoogleFastPairParser() {
        EarbudsState g = GoogleFastPairParser.parseAdvertisement(
                hex("00 40 11 22 33 44 11 AB 33 5E DC CE"), "Pixel Buds Pro 2", "11:22:33:44:55:66", -54, false);
        check(g != null && g.ecosystem == EarbudsState.Ecosystem.GOOGLE, "gfps bat");
        check(g.leftBattery == 94 && !g.leftCharging && g.rightBattery == 92 && g.rightCharging && g.caseBattery == 78 && g.caseCharging, "gfps vals");
        check(GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 34 5E DC CE"), "Pixel Buds Pro 2", null, -54, false) == null, "hide ui");

        byte[] model3 = hex("74 F4 92");
        check(GoogleFastPairParser.parseAdvertisement(model3, null, null, -50, false) == null, "skip discoverable");
        check(GoogleFastPairParser.parseAdvertisement(model3, null, null, -50, true).modelName.equals("Pixel Buds Pro 2"), "discoverable opt-in");
        check(GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22"), null, null, -50, false) == null, "reject truncated");
        check(GoogleFastPairParser.parseAdvertisement(hex("00 40 11 22 33 44 33 78 50 40"), null, null, -50, false) == null, "reject bad gfps bat");

        EarbudsState meta = GoogleFastPairParser.parseConnected("22:33:44:55:66:77", "Sony WF-1000XM5", 80, 91, 89, 64, false, false, true);
        check(meta != null && meta.leftBattery == 91 && meta.caseBattery == 64 && meta.caseCharging, "gfps meta");
    }

    private static void testDomesticParser() {
        EarbudsState mi = DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 00 0B 01 00 00 5A 55 BC 00 00 00"), null, -55);
        check(mi != null && mi.modelName.equals("Xiaomi Buds 4 Pro") && mi.leftBattery == 90 && mi.rightBattery == 85 && mi.caseBattery == 60 && mi.caseCharging, "xiaomi");
        check(DomesticEarbudsParser.parseXiaomiManufacturer(hex("01 08 0B 01 00 00 5A 55 BC 00 00 00"), null, -55) == null, "xiaomi enc");

        EarbudsState mb = DomesticEarbudsParser.parseMiBeacon(hex("40 00 0A 01 01 0A 10 01 4C"), null, -58);
        check(mb != null && mb.modelName.equals("Redmi Buds 4 Pro") && mb.singleBattery == 76, "mibeacon");
        check(DomesticEarbudsParser.parseMiBeacon(hex("48 00 0A 01 01 0A 10 01 4C"), null, -58) == null, "mibeacon enc");

        EarbudsState h = DomesticEarbudsParser.parseHuaweiManufacturer(hex("01 00 07 01 05 00 64 5F B2 00"), null, -57);
        check(h != null && h.modelName.equals("HUAWEI FreeBuds Pro 2") && h.leftBattery == 100 && h.caseBattery == 50 && h.caseCharging, "huawei");
        check(DomesticEarbudsParser.parseHuaweiManufacturer(hex("01 80 07 01 05 00 64 5F B2 00"), null, -57) == null, "huawei enc");
        check(DomesticEarbudsParser.parseHuaweiManufacturer(hex("01 00 02 01 05 00 64 5F B2 00"), null, -57) == null, "huawei non-audio");

        check(DomesticEarbudsParser.parseOppoManufacturer(hex("01 00 01 01 03 00 50 50 40 00"), null, -60).modelName.equals("OPPO Enco X2"), "oppo");
        check(DomesticEarbudsParser.parseVivoManufacturer(hex("01 00 01 01 04 00 6E 50 40 00"), null, -60) == null, "vivo bad bat");

        EarbudsState fb = DomesticEarbudsParser.parseConnected("33:44:55:66:77:88", "Redmi Buds 5 Pro", true, 82);
        check(fb != null && fb.singleBattery == 82 && !fb.hasDetailedBattery(), "domestic bt fallback");
    }

    private static void testDebounceTracker() {
        PopupDebounceTracker t = new PopupDebounceTracker();
        check(t.evaluate(EarbudsState.previewSamples()[0], 1000L, -70, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "preview");

        EarbudsState weak = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "apple:2420", "AirPods Pro 2", 90, 90, 70, -1, false, false, false, false, true, 1, -76);
        check(t.evaluate(weak, 2000L, -70, false, false) == PopupDebounceTracker.Decision.IGNORE, "rssi gate");

        EarbudsState strong = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "apple:2420", "AirPods Pro 2", 90, 90, 70, -1, false, false, false, false, true, 1, -55);
        check(t.evaluate(strong, 2000L, -70, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "first show");
        check(t.evaluate(strong, 5000L, -70, true, true) == PopupDebounceTracker.Decision.IGNORE, "cooldown");

        EarbudsState updated = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "apple:2420", "AirPods Pro 2", 80, 90, 70, -1, false, false, false, false, true, 1, -55);
        check(t.evaluate(updated, 6000L, -70, true, true) == PopupDebounceTracker.Decision.UPDATE_VISIBLE, "live update");

        EarbudsState btConn = AppleAirPodsParser.parseConnected("AA:BB:CC:DD:EE:FF", "AirPods Pro 2", 85);
        check(t.evaluate(btConn, 7000L, -70, false, true) == PopupDebounceTracker.Decision.UPDATE_VISIBLE, "cross-source update");
        check(t.evaluate(btConn, 7500L, -70, false, false) == PopupDebounceTracker.Decision.IGNORE, "cross-source suppress");

        EarbudsState closed = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "apple:2420", "AirPods Pro 2", 80, 90, 70, -1, false, false, false, false, false, 1, -55);
        check(t.evaluate(closed, 8000L, -70, true, true) == PopupDebounceTracker.Decision.DISMISS, "lid close dismiss");
        // Residual open frame with same lidCounter within 1.5s after close must not bounce-reopen.
        check(t.evaluate(strong, 8500L, -70, false, false) == PopupDebounceTracker.Decision.IGNORE, "lid close bounce");
        // Repeated closed-lid frames must NOT push back lastLidCloseMs and delay reopening.
        check(t.evaluate(closed, 8600L, -70, false, false) == PopupDebounceTracker.Decision.IGNORE, "closed repeat 1");
        check(t.evaluate(closed, 9400L, -70, false, false) == PopupDebounceTracker.Decision.IGNORE, "closed repeat 2");
        // After 1.5s from the FIRST open->closed edge (8000ms), reopen at 9600ms fires immediately.
        check(t.evaluate(strong, 9600L, -70, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "rearmed");

        EarbudsState bumped = new EarbudsState(EarbudsState.Ecosystem.APPLE, EarbudsState.Source.BLE_ADVERTISEMENT,
                EarbudsState.FormFactor.TWS_BUDS, "apple:2420", "AirPods Pro 2", 90, 90, 70, -1, false, false, false, false, true, 2, -55);
        check(t.evaluate(bumped, 9800L, -70, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "lid counter bump");

        t.onDisconnected("apple:2420");
        check(t.evaluate(strong, 10000L, -70, false, false) == PopupDebounceTracker.Decision.SHOW_NEW, "disconnect reset");
    }

    private static void testPrefsMigration() {
        check(EarbudsPrefs.sanitizeRssi(-62) == EarbudsPrefs.RSSI_NEAR, "legacy near");
        check(EarbudsPrefs.sanitizeRssi(-70) == EarbudsPrefs.RSSI_NORMAL, "legacy normal");
        check(EarbudsPrefs.sanitizeRssi(-78) == EarbudsPrefs.RSSI_FAR, "legacy far");
        check(EarbudsPrefs.sanitizeRssi(-66) == EarbudsPrefs.RSSI_NEAR, "new near");
        check(EarbudsPrefs.sanitizeRssi(-80) == EarbudsPrefs.RSSI_NORMAL, "new normal");
        check(EarbudsPrefs.sanitizeRssi(-88) == EarbudsPrefs.RSSI_FAR, "new far");
        check(EarbudsPrefs.sanitizeRssi(-99) == EarbudsPrefs.RSSI_NORMAL, "invalid fallback");
    }

    public static void main(String[] args) {
        testAppleParser();
        testSamsungParser();
        testGoogleFastPairParser();
        testDomesticParser();
        testDebounceTracker();
        testPrefsMigration();
    }
}
"""


def _check_patch_hygiene(patch_path: Path) -> None:
    require(patch_path.is_file() and not patch_path.is_symlink(), f"missing patch: {patch_path}")
    raw = patch_path.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", raw), "invalid patch header")
    require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "trailing blank line at EOF")
    require(re.findall(rb"^base-commit: ([0-9a-f]{40})$", raw, re.M) == [SAGIT_BASE.encode()], "base-commit mismatch")
    files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", raw.decode("utf-8"), re.M)
    require(bool(files), "patch has no diff entries")
    for src, dst in files:
        allowed = (src == dst == "lineage_sagit.mk") or (src.startswith("EarbudsPopup/") and dst.startswith("EarbudsPopup/"))
        require(allowed, f"out-of-scope file: {src} -> {dst}")


def _check_bp_and_manifests(app: Path, mk_path: Path) -> None:
    bp = (app / "Android.bp").read_text(encoding="utf-8")
    for token in (
        'name: "SagitEarbudsPopup"', 'certificate: "platform"', "platform_apis: true",
        "product_specific: true", "privileged: true", 'privapp_allowlist: "privapp-permissions.xml"',
        'name: "default-permissions-sagit-earbuds"', 'sub_dir: "default-permissions"',
        'src: "default-permissions-sagit-earbuds.xml"',
    ):
        require(token in bp, f"Android.bp missing {token}")
    require("sdk_version:" not in bp, "Android.bp must not set sdk_version alongside platform_apis")
    require("SagitEarbudsPopup" in mk_path.read_text(encoding="utf-8"), "lineage_sagit.mk missing SagitEarbudsPopup")

    env = dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local")
    env.pop("GOROOT", None)
    run("go", "run", "-mod=readonly", ".", app / "Android.bp", mk_path, cwd=ROOT / "tools/androidsyntax", env=env)

    manifest = ET.parse(app / "AndroidManifest.xml").getroot()
    require(manifest.get("package") == "org.lineageos.sagit.earbuds", "wrong package")
    require(manifest.get(f"{ANDROID_NS}sharedUserId") is None, "must not set sharedUserId")
    uses_els = manifest.findall("uses-permission")
    require({el.get(f"{ANDROID_NS}name") for el in uses_els} == ALL_MANIFEST_PERMS, "unexpected manifest permissions")
    scan_el = next(el for el in uses_els if el.get(f"{ANDROID_NS}name") == "android.permission.BLUETOOTH_SCAN")
    require(scan_el.get(f"{ANDROID_NS}usesPermissionFlags") == "neverForLocation", "BLUETOOTH_SCAN missing neverForLocation")

    priv_pkg = ET.parse(app / "privapp-permissions.xml").getroot().find("privapp-permissions")
    require(priv_pkg is not None and priv_pkg.get("package") == "org.lineageos.sagit.earbuds", "invalid privapp-permissions")
    require({el.get("name") for el in priv_pkg.findall("permission")} == PRIVILEGED_PERMS, "privapp mismatch")

    def_exc = ET.parse(app / "default-permissions-sagit-earbuds.xml").getroot().find("exception")
    require(def_exc is not None and def_exc.get("package") == "org.lineageos.sagit.earbuds", "invalid default-permissions")
    def_perms = {el.get("name"): el.get("fixed") for el in def_exc.findall("permission")}
    require(set(def_perms) == DEFAULT_GRANT_PERMS and all(v == "false" for v in def_perms.values()), "default-perms mismatch")

    app_el = manifest.find("application")
    require(app_el is not None, "missing <application>")
    act = app_el.find("activity")
    require(act is not None and act.get(f"{ANDROID_NS}name") == ".EarbudsSettingsActivity"
            and act.get(f"{ANDROID_NS}exported") == "true"
            and act.get(f"{ANDROID_NS}taskAffinity") == "org.lineageos.sagit.earbuds.settings", "invalid activity")
    metas = {m.get(f"{ANDROID_NS}name"): m.get(f"{ANDROID_NS}value") for m in act.findall("meta-data")}
    require(metas.get("com.android.settings.category") == "com.android.settings.category.ia.connect", "wrong IA category")

    svc = app_el.find("service")
    require(svc is not None and svc.get(f"{ANDROID_NS}name") == ".EarbudsMonitorService"
            and svc.get(f"{ANDROID_NS}exported") == "false"
            and svc.get(f"{ANDROID_NS}foregroundServiceType") == "specialUse", "invalid service")
    require("android.app.PROPERTY_SPECIAL_USE_FGS_SUBTYPE" in {p.get(f"{ANDROID_NS}name") for p in svc.findall("property")},
            "service missing PROPERTY_SPECIAL_USE_FGS_SUBTYPE")


def _check_resources_and_java(app: Path) -> None:
    xml_files, java_files = sorted(app.rglob("*.xml")), sorted(app.rglob("*.java"))
    require(len(java_files) == 14, f"expected 14 Java files, got {len(java_files)}")
    for path in [*java_files, *xml_files, app / "Android.bp"]:
        lines = len(path.read_text(encoding="utf-8").splitlines())
        require(lines <= MAX_BUSINESS_LINES, f"{path.relative_to(app)} exceeds {MAX_BUSINESS_LINES} lines ({lines})")
    for xf in xml_files:
        ET.parse(xf)

    en_root = ET.parse(app / "res/values/strings.xml").getroot()
    zh_root = ET.parse(app / "res/values-zh-rCN/strings.xml").getroot()
    en_keys = {el.get("name") for el in en_root.findall("string")}
    zh_keys = {el.get("name") for el in zh_root.findall("string")}
    require(en_keys == zh_keys, f"strings parity mismatch: {en_keys ^ zh_keys}")
    for label, root in (("values/strings.xml", en_root), ("values-zh-rCN/strings.xml", zh_root)):
        for el in root.findall("string"):
            if el.get("formatted") != "false":
                require(len(re.findall(r"%(?!\d+\$)", (el.text or "").replace("%%", ""))) <= 1,
                        f"{label} '{el.get('name')}' needs positional '%' or formatted=false")

    colors = {el.get("name") for el in ET.parse(app / "res/values/colors.xml").getroot().findall("color")}
    night_colors = {el.get("name") for el in ET.parse(app / "res/values-night/colors.xml").getroot().findall("color")}
    require(colors == night_colors, f"night colors mismatch: {colors ^ night_colors}")
    drawables = {p.stem for p in (app / "res/drawable").glob("*.xml")}
    layouts = {p.stem for p in (app / "res/layout").glob("*.xml")}
    ids = {m for lf in (app / "res/layout").glob("*.xml") for m in re.findall(r"@\+id/([A-Za-z0-9_]+)", lf.read_text(encoding="utf-8"))}

    all_java = "\n".join(p.read_text(encoding="utf-8") for p in java_files)
    all_xml = "\n".join(p.read_text(encoding="utf-8") for p in xml_files)
    for kind, defined in (("string", en_keys), ("color", colors), ("drawable", drawables), ("layout", layouts), ("id", ids)):
        missing = set(re.findall(rf"(?<!android\.)\bR\.{kind}\.([A-Za-z0-9_]+)", all_java)) - defined
        require(not missing, f"unresolved Java R.{kind}.*: {sorted(missing)}")
    for kind, defined in (("string", en_keys), ("color", colors), ("drawable", drawables), ("layout", layouts)):
        missing = set(re.findall(rf"(?<!android:)(?<!\*)@{kind}/([A-Za-z0-9_]+)", all_xml)) - defined
        require(not missing, f"unresolved XML @{kind}/: {sorted(missing)}")

    for token in ("APPEARANCE_LIGHT_STATUS_BARS", "APPEARANCE_LIGHT_NAVIGATION_BARS", "ACTION_SCREEN_OFF",
                  "SCAN_MODE_BALANCED", "BluetoothDevice.PHY_LE_1M", "SCAN_REFRESH_INTERVAL_MS",
                  "stopInternal(false)", "STATUS_IN_EAR_MASK", "status_proximity_no_battery",
                  "PROXIMITY_PLAINTEXT_PREFIX", "RSSI_NORMAL = -80", "LEGACY_RSSI_NORMAL = -70",
                  "TYPE_APPLICATION_OVERLAY", "FOREGROUND_SERVICE_TYPE_SPECIAL_USE",
                  "RECEIVER_EXPORTED", "METADATA_UNTETHERED_LEFT_BATTERY"):
        require(token in all_java, f"missing required contract token: {token}")
    require("PHY_LE_ALL_SUPPORTED" not in all_java,
            "WCN3990 lacks LE Coded PHY: must pin PHY_LE_1M instead of PHY_LE_ALL_SUPPORTED")
    scanner_java = (app / "src/org/lineageos/sagit/earbuds/EarbudsBleScanner.java").read_text(encoding="utf-8")
    require(scanner_java.count("filters.add(") <= 5,
            "EarbudsBleScanner must install <= 5 hardware APCF filters to fit WCN3990 max_filter=16")
    require("SecurityException | RuntimeException" not in all_java
            and "RuntimeException | SecurityException" not in all_java, "invalid multi-catch")
    run("java", ROOT / "tools/ParseJava.java", *java_files, timeout=60)


def _run_host_java_tests(app: Path) -> None:
    src_dir = app / "src/org/lineageos/sagit/earbuds"
    pure = ("EarbudsState.java", "AppleAirPodsParser.java", "SamsungBudsParser.java",
            "GoogleFastPairParser.java", "DomesticEarbudsParser.java",
            "PopupDebounceTracker.java", "EarbudsPrefs.java")
    with tempfile.TemporaryDirectory(prefix="sagit-earbuds-host-test-") as tmp:
        root = Path(tmp)
        pkg = root / "org/lineageos/sagit/earbuds"
        pkg.mkdir(parents=True)
        stub_dir = root / "android/content"
        stub_dir.mkdir(parents=True)
        (stub_dir / "Context.java").write_text(
            "package android.content;\npublic interface Context { int MODE_PRIVATE = 0; "
            "Context getApplicationContext(); SharedPreferences getSharedPreferences(String n, int m); }\n",
            encoding="utf-8",
        )
        (stub_dir / "SharedPreferences.java").write_text(
            "package android.content;\npublic interface SharedPreferences { "
            "boolean getBoolean(String k, boolean d); int getInt(String k, int d); Editor edit(); "
            "interface Editor { Editor putBoolean(String k, boolean v); Editor putInt(String k, int v); void apply(); } }\n",
            encoding="utf-8",
        )
        paths = [stub_dir / "Context.java", stub_dir / "SharedPreferences.java"]
        for name in pure:
            dst = pkg / name
            dst.write_text((src_dir / name).read_text(encoding="utf-8"), encoding="utf-8")
            paths.append(dst)
        test_file = pkg / "EarbudsHostTest.java"
        test_file.write_text(JAVA_TEST_HARNESS, encoding="utf-8")
        paths.append(test_file)
        run("javac", "--release", "17", "-Xlint:all", "-Werror", "-proc:none", *paths, cwd=root, timeout=30)
        run("java", "-cp", root, "org.lineageos.sagit.earbuds.EarbudsHostTest", cwd=root, timeout=15)


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    patch_dir = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    p140 = patch_dir / PATCH_140
    p144 = patch_dir / PATCH_144
    _check_patch_hygiene(p140)
    _check_patch_hygiene(p144)
    if entries is not None:
        for pname in (PATCH_140, PATCH_144):
            require([r for r in entries if r[-1] == pname] == [["device/xiaomi/sagit", SAGIT_BASE, pname]],
                    f"wrong series entry for {pname}")
        names = [r[-1] for r in entries]
        require(names.index(PATCH_140) < names.index(PATCH_144), "0144 must follow 0140")
    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")
    require(sagit_head == SAGIT_BASE, f"unexpected sagit checkpoint {sagit_head}")
    with tempfile.TemporaryDirectory(prefix="sagit-earbuds-apply-") as tmp:
        repo = Path(tmp)
        run("git", "init", "-q", cwd=repo)
        archive = subprocess.check_output(["git", "-C", SAGIT, "archive", sagit_head])
        subprocess.run(["tar", "-x"], input=archive, cwd=repo, check=True)
        run("git", "add", "-A", cwd=repo)
        run("git", "-c", "user.name=test", "-c", "user.email=test@local", "commit", "-q", "-m", "base", cwd=repo)
        for name in PRIOR_SAGIT_PATCHES:
            run("git", "apply", "--index", "--whitespace=error-all", patch_dir / name, cwd=repo)
        run("git", "apply", "--index", "--whitespace=error-all", p140, cwd=repo)
        run("git", "apply", "--reverse", "--index", p140, cwd=repo)
        for name in POST_133_SAGIT_PATCHES:
            run("git", "apply", "--index", "--whitespace=error-all", patch_dir / name, cwd=repo)
        run("git", "apply", "--index", "--whitespace=error-all", p140, cwd=repo)
        for name in POST_140_SAGIT_PATCHES:
            run("git", "apply", "--index", "--whitespace=error-all", patch_dir / name, cwd=repo)
        _check_bp_and_manifests(repo / "EarbudsPopup", repo / "lineage_sagit.mk")
        _check_resources_and_java(repo / "EarbudsPopup")
        _run_host_java_tests(repo / "EarbudsPopup")
        for name in reversed((*PRIOR_SAGIT_PATCHES, *POST_133_SAGIT_PATCHES, PATCH_140, *POST_140_SAGIT_PATCHES)):
            run("git", "apply", "--reverse", "--index", patch_dir / name, cwd=repo)
        run("git", "diff", "--quiet", "HEAD", cwd=repo)
    print("Earbuds Popup (0140+0144): full sagit stack/reverse (0102..0146), Soong/Make syntax, "
          "manifest/privapp/default-permissions, i18n/resources, 500-line cap, ParseJava (14 files), "
          "and host Java 17 AirPods 4/debounce/prefs unit tests passed.")


if __name__ == "__main__":
    check()
