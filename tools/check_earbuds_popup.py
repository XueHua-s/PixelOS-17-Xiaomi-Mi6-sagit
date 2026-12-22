#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline Stage A verifier and host Java 17 test suite for SagitEarbudsPopup (0140..0151)."""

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
import earbuds_host_tests

CHECKPOINT = "checkpoint-phase4-gamemode"
SAGIT_BASE = "393b24467d6f59b09c8c68d30fc84176fb784ddd"
PATCH_140 = "0140-sagit-earbuds-popup.patch"
PATCH_144 = "0144-sagit-earbuds-airpods4-ble-fixes.patch"
PATCH_148 = "0148-sagit-earbuds-popup-v2-fixes.patch"
PATCH_149 = "0149-sagit-release-version-17-0-7.patch"
PATCH_150 = "0150-sagit-earbuds-passive-scan-and-aap.patch"
PATCH_151 = "0151-sagit-earbuds-aap-l2cap-reflect.patch"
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
    PATCH_148,
    PATCH_149,
    PATCH_150,
    PATCH_151,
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
    mk_text = mk_path.read_text(encoding="utf-8")
    require("SagitEarbudsPopup" in mk_text, "lineage_sagit.mk missing SagitEarbudsPopup")
    require("CUSTOM_PLATFORM_VERSION := 17.0.7" in mk_text, "lineage_sagit.mk missing 17.0.7 version")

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

    queries = manifest.find("queries")
    require(queries is not None, "missing <queries>")
    queried_pkgs = {el.get(f"{ANDROID_NS}name") for el in queries.findall("package")}
    require({"com.android.settings", "com.google.android.gms"} <= queried_pkgs,
            f"missing required <queries> packages: {queried_pkgs}")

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

    rcv = app_el.find("receiver")
    require(rcv is not None and rcv.get(f"{ANDROID_NS}name") == ".EarbudsBootReceiver", "invalid boot receiver")
    rcv_actions = {a.get(f"{ANDROID_NS}name") for a in rcv.findall("intent-filter/action")}
    require({"android.intent.action.BOOT_COMPLETED", "android.intent.action.USER_UNLOCKED",
             "android.intent.action.MY_PACKAGE_REPLACED"} <= rcv_actions,
            f"boot receiver missing required actions: {rcv_actions}")


def _check_resources_and_java(app: Path) -> None:
    xml_files, java_files = sorted(app.rglob("*.xml")), sorted(app.rglob("*.java"))
    require(len(java_files) == 19, f"expected 19 Java files, got {len(java_files)}")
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

    src = app / "src/org/lineageos/sagit/earbuds"
    scanner_java = (src / "EarbudsBleScanner.java").read_text(encoding="utf-8")
    overlay_java = (src / "EarbudsPopupOverlay.java").read_text(encoding="utf-8")
    service_java = (src / "EarbudsMonitorService.java").read_text(encoding="utf-8")
    resolver_java = (src / "EarbudsBondResolver.java").read_text(encoding="utf-8")

    aap_java = (src / "AppleAapBatteryClient.java").read_text(encoding="utf-8")

    for token in (
        "APPEARANCE_LIGHT_STATUS_BARS", "APPEARANCE_LIGHT_NAVIGATION_BARS", "ACTION_SCREEN_OFF",
        "SCAN_MODE_BALANCED", "BluetoothDevice.PHY_LE_1M", "setLegacy(false)",
        "SCAN_TYPE_PASSIVE", "SCAN_TYPE_ACTIVE", "setScanType(",
        "MIN_RESTART_INTERVAL_MS = 16_000L", "SCAN_REFRESH_INTERVAL_MS",
        "planDualHardwareFilters", "lookupBondedNameByAddress",
        "AAP_L2CAP_PSM = 0x1001", '"createL2capSocket"', '"createInsecureL2capSocket"',
        "invokeCreateL2capSocket", "BluetoothDevice.class.getMethod(",
        "parseBatteryPacket", "sameBatteryDisplay", "AAP_PRE_SHOW_GRACE_MS = 450L",
        "isKeyguardLocked()", "BleAdRecordWalker", "BluetoothStatusCodes.SUCCESS",
        "setSystemApplicationOverlay(true)", "createWindowContext(", "WindowInsets.Type.ime()",
        "FOREGROUND_SERVICE_TYPE_SPECIAL_USE", "RECEIVER_EXPORTED", "METADATA_UNTETHERED_LEFT_BATTERY",
        "ACTION_USER_UNLOCKED", "GENERIC_AUDIO", "ABSENCE_REARM_MS",
        "74ec2172-0bad-4d01-8f77-997b2be0722a", "getAlias()", "BONDED_CACHE_TTL_MS",
        "SCAN_FAILED_ALREADY_STARTED", "LID_CLOSE_BOUNCE_MS = 750L",
        "connectingAddress", "bleScanner.destroy()",
    ):
        require(token in all_java, f"missing required v2 contract token: {token}")

    for forbidden, scope_name, text in (
        ("PHY_LE_ALL_SUPPORTED", "all Java", all_java),
        ("isLeExtendedAdvertisingSupported", "EarbudsBleScanner", scanner_java),
        ("ACTION_ACL_CONNECTED", "EarbudsMonitorService", service_java),
        ("FLAG_WATCH_OUTSIDE_TOUCH", "EarbudsPopupOverlay", overlay_java),
        ("ACTION_OUTSIDE", "EarbudsPopupOverlay", overlay_java),
        ("BluetoothHeadset.connect", "all Java", all_java),
        (".createL2capSocket(", "AppleAapBatteryClient", aap_java),
        (".createInsecureL2capSocket(", "AppleAapBatteryClient", aap_java),
        ("createL2capChannel", "all Java", all_java),
        ("createInsecureL2capChannel", "all Java", all_java),
        ("0x4D, 0x00", "all Java", all_java),
        ("4D 00 FF", "all Java", all_java),
        ("0x0666", "all Java", all_java),
        ("SecurityException | RuntimeException", "all Java", all_java),
        ("RuntimeException | SecurityException", "all Java", all_java),
    ):
        require(forbidden not in text, f"forbidden regression token '{forbidden}' in {scope_name}")

    require("dev.connect() == BluetoothStatusCodes.SUCCESS" in resolver_java,
            "EarbudsBondResolver must use BluetoothDevice.connect() == BluetoothStatusCodes.SUCCESS")
    require("lp.setTitle(WINDOW_TITLE)" in overlay_java and '"SagitEarbudsPopup"' in overlay_java,
            "EarbudsPopupOverlay must set window title SagitEarbudsPopup")
    require("serviceDestroyed" in service_java and "nm.cancel(NOTIFICATION_ID)" in service_java,
            "EarbudsMonitorService must prevent zombie notification 4201")
    run("java", ROOT / "tools/ParseJava.java", *java_files, timeout=60)


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    patch_dir = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    for pname in (PATCH_140, PATCH_144, PATCH_148, PATCH_149, PATCH_150, PATCH_151):
        _check_patch_hygiene(patch_dir / pname)
    if entries is not None:
        for pname in (PATCH_140, PATCH_144, PATCH_148, PATCH_149, PATCH_150, PATCH_151):
            require([r for r in entries if r[-1] == pname] == [["device/xiaomi/sagit", SAGIT_BASE, pname]],
                    f"wrong series entry for {pname}")
        names = [r[-1] for r in entries]
        require(
            names.index(PATCH_140) < names.index(PATCH_144) < names.index(PATCH_148)
            < names.index(PATCH_149) < names.index(PATCH_150) < names.index(PATCH_151),
            "patch ordering must be 0140 < 0144 < 0148 < 0149 < 0150 < 0151")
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
        run("git", "apply", "--index", "--whitespace=error-all", patch_dir / PATCH_140, cwd=repo)
        run("git", "apply", "--reverse", "--index", patch_dir / PATCH_140, cwd=repo)
        for name in POST_133_SAGIT_PATCHES:
            run("git", "apply", "--index", "--whitespace=error-all", patch_dir / name, cwd=repo)
        run("git", "apply", "--index", "--whitespace=error-all", patch_dir / PATCH_140, cwd=repo)
        for name in POST_140_SAGIT_PATCHES:
            run("git", "apply", "--index", "--whitespace=error-all", patch_dir / name, cwd=repo)
        _check_bp_and_manifests(repo / "EarbudsPopup", repo / "lineage_sagit.mk")
        _check_resources_and_java(repo / "EarbudsPopup")
        earbuds_host_tests.run_host_java_tests(repo / "EarbudsPopup")
        for name in reversed((*PRIOR_SAGIT_PATCHES, *POST_133_SAGIT_PATCHES, PATCH_140, *POST_140_SAGIT_PATCHES)):
            run("git", "apply", "--reverse", "--index", patch_dir / name, cwd=repo)
        run("git", "diff", "--quiet", "HEAD", cwd=repo)
    print("Earbuds Popup (0140..0151): full sagit stack/reverse (0102..0151), Soong/Make syntax, "
          "manifest/privapp/default-permissions/queries, i18n/resources, 500-line cap, ParseJava (19 files), "
          "and host Java 17 dual-scan/AAP-reflect/walker/brand/bond/CTA/debounce tests passed.")


if __name__ == "__main__":
    check()
