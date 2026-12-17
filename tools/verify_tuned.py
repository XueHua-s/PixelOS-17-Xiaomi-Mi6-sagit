#!/usr/bin/env python3
"""Check the tuned sources, including every applicable bring-up test."""
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import check_perf
import check_game
import check_game_java
import prepare_refs
import check_common as base
from check_common import ROOT, COMMON, SAGIT, KERNEL, REF, GMS, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
FRAMEWORK = prepare_refs.source("android_frameworks_base")


def values(path):
    root = ET.parse(path).getroot()
    return {(n.tag, n.get("name")): n.text.strip() for n in root if n.text}


def power():
    target = SAGIT / "overlay/frameworks/base/core/res/res/values/config_device_idle.xml"
    raw = values(target)
    require(len(raw) == len(ET.parse(target).getroot()), "duplicate or empty idle resource")
    original = {}
    for filename in ("config.xml", "config_device_idle.xml"):
        original.update(values(FRAMEWORK / "core/res/res/values" / filename))
    require(not raw.keys() - original.keys(), "unknown Android 17 resource or wrong type")
    source = (FRAMEWORK / "apex/jobscheduler/service/java/com/android/server/DeviceIdleController.java").read_text()
    optimizer = (FRAMEWORK / "services/core/java/com/android/server/am/CachedAppOptimizer.java").read_text()
    for kind, name in raw:
        require(f"R.{kind}.{name}" in source + optimizer, f"unread resource {name}")
    require(raw["bool", "config_enableAutoPowerModes"] == "true", "disabled Doze")
    require(0 < int(raw["integer", "config_defaultFreezerDebounceTimeout"]) <= 10000 and
            "DEFAULT_USE_FREEZER = true" in optimizer and "mFreezer.isFreezerSupported()" in optimizer,
            "freezer switch or probe changed")
    original.update(raw)

    def ms(name):
        return int(original["integer", "device_idle_" + name + "_ms"])

    start = ms("inactive_to") + ms("idle_after_inactive_to")
    maximum = start + 2 * ms("flex_time_short") + ms("sensing_to") + ms("locating_to")
    require(180000 <= start <= maximum <= 300000, "deep idle timing outside requested window")
    profiles = json.loads((REF / "android_system_core/libprocessgroup/profiles/task_profiles.json").read_text())
    state, = [p for p in profiles["Attributes"] if p["Name"] == "FreezerState"]
    require(state["Controller"] == "freezer" and state["File"] == "cgroup.freeze", state)
    jni = (FRAMEWORK / "services/core/jni/com_android_server_am_Freezer.cpp").read_text()
    for name, value in (("Frozen", "1"), ("Unfrozen", "0")):
        profile, = [p for p in profiles["Profiles"] if p["Name"] == name]
        require(profile["Actions"] == [{"Name": "SetAttribute",
                 "Params": {"Name": "FreezerState", "Value": value}}] and f'"{name}"' in jni, name)
    require("getProcessFreezeInfo" in jni and 'CgroupGetAttributePathForTask("FreezerState"' in jni,
            "freezer interface changed")
    print(f"Idle delay budget {start//1000}–{maximum//1000} s. Freezer and unfreezer profile checks passed.")


def post_boot():
    rootdir = COMMON / "rootdir"
    script = (rootdir / "bin/init.qcom.post_boot.sh").read_text()
    start = script.index("while read -r swap_device")
    end = script.index("done < /proc/swaps", start) + len("done < /proc/swaps")
    block = script[start:end]
    # Run only the VM loop with a disposable directory for both its input and output.
    vm = {"swappiness": "100", "page-cluster": "0", "vfs_cache_pressure": "50"}
    require(set(re.findall(r">\s*(\S+)", block)) == {"/proc/sys/vm/" + key for key in vm},
            "unexpected VM output path")
    require(not re.search(r"drop_caches|\b(?:su|eval|exec)\b", script), "unsafe post-boot command")
    simulation = block.replace("/proc/sys/vm/", "./").replace("/proc/swaps", "./swaps")
    for name in ("", "/dev/block/zram0", "/dev/zram0", "/dev/block/zram1", "/swapfile"):
        with tempfile.TemporaryDirectory() as tmp:
            test = Path(tmp)
            (test / "swaps").write_text("Filename Type Size Used Priority\n" +
                                       (f"{name} partition 3145728 0 -2\n" if name else ""))
            run("sh", "-eu", "-c", simulation, cwd=test)
            out = {f.name: f.read_text().strip() for f in test.iterdir() if f.name != "swaps"}
            require(out == (vm if name.endswith("/zram0") else {}), f"bad VM profile for {name}")
    lines = "\n".join(p.read_text() for p in (rootdir / "etc").glob("init*.rc"))
    require(len(re.findall(r"(?m)^\s*swapon_all\s+/vendor/etc/fstab.qcom\s*$", lines)) == 1,
            "expected one zram initialization")
    require("service vendor.qcom-post-boot /vendor/bin/init.qcom.post_boot.sh" in lines and
            "start vendor.qcom-post-boot" in lines, "missing post-boot trigger")
    print("VM defaults preserved without active zram0. Both zram0 names tested.")


def check_gms_core(repo):
    # This is the disposable staged checkout used for platform patch tests.
    # Keep the checkpoint itself unchanged for the subsequent reverse test.
    directory = ROOT / "patches/phase5-bringup"
    rows = [line.partition("#")[0].split() for line in (directory / "series").read_text().splitlines()]
    name = "0017-sagit-gms-core-apk.patch"
    require([r for r in rows if r[-1:] == [name]] ==
            [[GMS, base.git(repo, "rev-parse", "HEAD"), name]], "unexpected GMS base")
    original = base.gms_packages(repo, "false")
    minimal = base.gms_packages(repo, "true")
    patch = directory / name
    run("git", "apply", "--index", "--whitespace=error-all", patch, cwd=repo)
    try:
        bp = repo / "common/Android.bp"
        base.parse_files([bp, repo / "common/common-vendor.mk"])
        require(base.gms_packages(repo, "false") == original, "changed non-sagit product")
        apex = "com.google.android.gmssystem.prodvic"
        require(apex in minimal and "PrebuiltGmsCore" not in minimal and
                base.gms_packages(repo, "true") == (minimal - {apex}) | {"PrebuiltGmsCore"},
                "sagit must replace only the GMS APEX")
        block = bp.read_text().split('name: "PrebuiltGmsCore",', 1)[-1].split("\n}", 1)[0]
        require(all(field in block for field in ('apk: ":sagit_gms_core_apk"',
                "preprocessed: true", "presigned: true", "product_specific: true",
                "privileged: true")), "missing original Play services APK or changed signing mode")
    finally:
        run("git", "apply", "--index", "--reverse", patch, cwd=repo)
    print("GMS APK selection, signing mode and rollback passed.")


def platform(tree):
    check_gms_core(tree / GMS)
    check_perf.logging(tree)
    check_game.check(tree)
    repo = tree / "frameworks/base"
    patch = ROOT / "patches/phase5-tuned/0108-preserve-active-game-on-profile-stop.patch"
    run("git", "apply", "--index", "--whitespace=error", patch, cwd=repo)
    try:
        check_game_java.check(tree)
    finally:
        run("git", "apply", "--reverse", "--index", patch, cwd=repo)
    google = "common/proprietary/product/etc/sysconfig/google.xml"
    orig = ET.parse(REF / base.PROJECTS[GMS] / google).getroot()
    actual = ET.parse(tree / GMS / google).getroot()
    pkg = "com.google.android.gms"
    location, = orig.findall(f"allow-unthrottled-location[@package='{pkg}']")
    orig.remove(location)
    def normalized(element):
        return ET.canonicalize(ET.tostring(element), strip_text=True)
    require(normalized(orig) == normalized(actual), "unexpected GMS policy changes")
    for tag in ("allow-in-power-save", "allow-in-data-usage-save", "allow-ignore-location-settings"):
        require(actual.find(f"{tag}[@package='{pkg}']") is not None, f"missing GMS {tag}")
    controller = (FRAMEWORK / "apex/jobscheduler/service/java/com/android/server/DeviceIdleController.java").read_text()
    require('"sys-whitelist".equals(cmd)' in controller and "restoreSystemPowerWhitelistAppInternal(pkg)" in controller,
            "unsupported GMS switch")
    lineage = (tree / "vendor/lineage/config/common.mk").read_text()
    # Evaluate the real conditional rather than just checking its spelling.
    start = lineage.index("ifneq ($(SAGIT_PROFILE_GUIDED_DEXPREOPT),true)")
    snippet = lineage[start:lineage.index("endif", start) + 5] + "\nshow:\n\t@echo $(PRODUCT_DEXPREOPT_SPEED_APPS) $(PRODUCT_PRODUCT_PROPERTIES)\n"
    for value, expected in (("true", ""), ("false", "CarSystemUI SystemUI dalvik.vm.systemuicompilerfilter=speed")):
        actual = run("make", "-rsf", "-", f"SAGIT_PROFILE_GUIDED_DEXPREOPT={value}", "show",
                     input=snippet, stdout=subprocess.PIPE).stdout.strip()
        require(actual == expected, "incorrect SystemUI filter selection")
    print("GMS policy diff and SystemUI build-time selection passed.")


def memory():
    mgr = prepare_refs.source("android_system_fs_fs_mgr")
    require("off64_t zram_size" in (mgr / "libfstab/include/fstab/fstab.h").read_text() and
            "ParseInt(arg, &entry->zram_size)" in (mgr / "libfstab/fstab.cpp").read_text(),
            "3 GiB requires a 64-bit fstab field")
    fs_mgr = (mgr / "fs_mgr.cpp").read_text()
    require('GetBoolProperty("mmd.zram.enabled", false)' in fs_mgr and
            'PRId64' in fs_mgr and 'swapon(entry.blk_device.c_str(), flags)' in fs_mgr,
            "fs_mgr swap handling changed")
    fstab = (COMMON / "rootdir/etc/fstab.qcom").read_text()
    rows = [line.partition("#")[0].split() for line in fstab.splitlines()]
    swap, = [row for row in rows if row[2:3] == ["swap"]]
    require(swap == ["/dev/block/zram0", "none", "swap", "defaults", "wait,zramsize=3221225472"],
            "incorrect 3 GiB zram entry")
    properties = (COMMON / "vendor.prop").read_text().splitlines()
    for key, value in (("mmd.zram.enabled", "false"), ("ro.lmk.use_minfree_levels", "false"),
                       ("ro.lmk.use_new_strategy", "true"), ("ro.lmk.psi_partial_stall_ms", "70"),
                       ("ro.lmk.psi_complete_stall_ms", "700")):
        require([s for s in properties if s.startswith(key + "=")] == [f"{key}={value}"], key)
    product = (SAGIT / "lineage_sagit.mk").read_text()
    for flag in ("SAGIT_PROFILE_GUIDED_DEXPREOPT := true",
                 "PRODUCT_DEX_PREOPT_DEFAULT_COMPILER_FILTER := speed-profile",
                 "PRODUCT_SYSTEM_SERVER_COMPILER_FILTER := speed-profile",
                 "dalvik.vm.systemuicompilerfilter=speed-profile",
                 "dalvik.vm.systemservercompilerfilter=speed-profile",
                 "pm.dexopt.first-boot=speed-profile", "pm.dexopt.boot-after-ota=speed-profile",
                 "pm.dexopt.boot-after-mainline-update=speed-profile"):
        require(flag in product.split("$(call inherit-product", 1)[0], flag)
    qti = (COMMON / "sepolicy/vendor/qti_init_shell.te").read_text()
    for rule in ("proc_swaps:file { open read }", "proc_page_cluster:file { open write }"):
        require(f"allow qti_init_shell {rule};" in qti, rule)
    print("3 GiB zram, PSI, VM permissions and ART profile settings verified.")


def kernel_power():
    core = (KERNEL / "kernel/cgroup.c").read_text()
    for name in ('"cgroup.freeze"', '"frozen %d', 'cgroup_freeze_write',
                 'cgroup_freezer_migrate_task', 'cgroup_update_frozen'):
        require(name in core, name)
    signals = (KERNEL / "kernel/signal.c").read_text()
    for symbol in ("JOBCTL_TRAP_FREEZE", "cgroup_enter_frozen", "cgroup_leave_frozen"):
        require(symbol in signals, f"missing freezer task hook {symbol}")
    zram = (KERNEL / "drivers/block/zram/zram_drv.c").read_text()
    require('IS_ENABLED(CONFIG_ZRAM_DEF_COMP_LZ4) ? "lz4"' in zram, "wrong zram default")
    vmstat = (KERNEL / "mm/vmstat.c").read_text()
    for counter in ("pgscan_direct", "pgscan_kswapd", "pgrefill"):
        require(f'"{counter} %lu' in vmstat, f"missing global {counter} for lmkd")
    names = ["qcom_rx_wakelock", "wlan_rx_wake", "wlan_ctrl_wake", "IPA_WS", "netmgr_wl"]
    blocker = (KERNEL / "drivers/base/power/boeffla_wl_blocker.c").read_text()
    sources = blocker.split("source_names[] = {", 1)[1].split("};", 1)[0]
    require(re.findall(r'"([^"]+)"', sources) == names, "unexpected wakeup sources or mask order")
    require("module_param_cb(enabled," in blocker and "module_param_cb(mask," in blocker and
            "static bool enabled = true;" in blocker and "!strcmp(name, source_names[i])" in blocker,
            "network wakelock control must support exact matching and rollback")
    require((KERNEL / "drivers/base/power/wakeup.c").read_text().count("boeffla_wl_blocked(ws->name)") == 2,
            "missing persistent or timed wakeup filter")
    print("Freezer hooks, LMKD counters, zram compressor and wakeup filter checked.")


def memory_expansion(kernel, env):
    directory = ROOT / "patches/phase5-tuned"
    checks = ROOT / "tools/memory-expansion"
    entries = [line.split() for line in (directory / "series").read_text().splitlines()
               if line.strip() and not line.startswith("#")]
    common_head = base.git(COMMON, "rev-parse", CHECKPOINT + "^{commit}")
    name = "0103-delay-zram-until-key-ready.patch"
    require([r for r in entries if r[-1] == name] ==
            [["device/xiaomi/msm8998-common", common_head, name]], "wrong ZRAM init base")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        rc = "rootdir/etc/init.target.rc"
        for path in (rc, "vendor.prop"):
            (root / path).parent.mkdir(exist_ok=True, parents=True)
            (root / path).write_bytes(subprocess.check_output(
                ["git", "-C", COMMON, "show", common_head + ":" + path]))
        run("git", "apply", "--whitespace=error-all", directory / name, cwd=root)
        vulkan = directory / "0110-sagit-vulkan-adreno.patch"
        run("git", "apply", "--whitespace=error-all", vulkan, cwd=root)
        props = (root / "vendor.prop").read_text().splitlines()
        require([s for s in props if s.startswith("ro.hardware.vulkan=")] ==
                ["ro.hardware.vulkan=adreno"], "wrong Vulkan loader property")
        lines = (root / rc).read_text().splitlines()
        order, trigger = [], ""
        for line in lines:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                trigger = line.strip()
                continue
            cmd = line.strip()
            if cmd.startswith("swapon_all") or (cmd == "start vendor.qcom-post-boot"
                                                 and trigger != "on charger"):
                order.append((trigger, cmd))
        completed = "on property:sys.boot_completed=1"
        require(order == [(completed, "swapon_all /vendor/etc/fstab.qcom"),
                          (completed, "start vendor.qcom-post-boot")], "wrong ZRAM init order")
        run("git", "apply", "--reverse", vulkan, cwd=root)
        run("git", "apply", "--reverse", "--check", directory / name, cwd=root)
    run(sys.executable, "-B", checks / "check.py")
    run(sys.executable, "-B", checks / "check_memory_settings.py")
    run(sys.executable, "-B", checks / "check-zram-writeback.py", kernel,
        directory / "0101-zram-encrypted-writeback.patch", env=env)


def kernel_regressions():
    directory = ROOT / "patches/phase5-bringup"
    patch = directory / "0014-fix-workingset-shadow-tags.patch"
    revisions = []
    for line in (directory / "series").read_text().splitlines():
        fields = line.partition("#")[0].split()
        if fields[-1:] != [patch.name]:
            continue
        require(len(fields) == 3 and fields[0] == "kernel/xiaomi/msm8998" and
                re.fullmatch("[0-9a-f]{40}", fields[1]), f"invalid workingset entry: {line}")
        revisions.append(fields[1])
    require(len(revisions) == len(set(revisions)) == 2, "expected two distinct workingset bases")
    psi = "0015-fix-psi-window.patch"
    entries = [line.partition("#")[0].split() for line in (directory / "series").read_text().splitlines()]
    require([row for row in entries if row[-1:] == [psi]] ==
            [["kernel/xiaomi/msm8998", rev, psi] for rev in revisions], "PSI bases mismatch")
    seal = "0018-memfd-future-write.patch"
    require([row for row in entries if row[-1:] == [seal]] ==
            [["kernel/xiaomi/msm8998", rev, seal] for rev in revisions], "memfd bases mismatch")
    kernel = KERNEL.resolve(strict=True)
    env = os.environ.copy()
    if sys.platform == "darwin":
        volume = Path("/Volumes/sagit-kernel")
        require(kernel.parent == volume and volume.is_mount(), "expected sagit-kernel volume")
        # The harness creates its own disposable tree outside the kernel checkout.
        env["TMPDIR"] = str(volume)
    for revision in revisions:
        print(f"Testing workingset shadow tags at {revision}", flush=True)
        run(sys.executable, "-B", ROOT / "tools/test-workingset-shadow.py",
            kernel, patch, "--base", revision, env=env)
        run(sys.executable, "-B", ROOT / "tools/test-psi-window.py",
            kernel, "--ref", revision, env=env)
        run(sys.executable, "-B", ROOT / "tools/memfd/test-seals.py",
            kernel, "--ref", revision, env=env)
    memory_expansion(kernel, env)
    run(sys.executable, "-B", ROOT / "tools/test-schedtune-spc.py", kernel, env=env)


def main():
    base.run_checks(CHECKPOINT, platform, "patches/phase4-kernel/check-kernel.sh")
    kernel_regressions()
    run(sys.executable, "-B", ROOT / "tools/test-native-zygote.py")
    run(sys.executable, "-B", ROOT / "tools/test-game-boost.py")
    power()
    post_boot()
    memory()
    kernel_power()
    check_perf.hardware()
    check_perf.device()
    check_perf.init_commands()
    check_perf.scheduling()
    print(f"Static gate passed for {CHECKPOINT}. WSL2 and device tests pending.")


if __name__ == "__main__":
    main()
