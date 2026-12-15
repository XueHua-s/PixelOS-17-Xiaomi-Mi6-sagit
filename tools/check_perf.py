"""Phase 3 host tests and fail-closed checks for Xiaomi Mi 6 thermal protections."""
from pathlib import Path
import re
import tempfile

from check_common import ROOT, COMMON, SAGIT, KERNEL, git, require, run


def logging(tree):
    logd = tree / "system/logging/logd"
    listener = (logd / "LogListener.cpp").read_text()
    start = listener.index("    // Trust kernel credentials")
    end = listener.index("    // NB: hdr.msg_flags", start)
    require(listener.index("n -= sizeof(android_log_header_t);") < start < end <
            listener.index("logbuf_->Log(") < listener.index("PmsgWrite("), "wrong logd hook")
    with tempfile.TemporaryDirectory() as tmp:
        test = Path(tmp)
        (test / "filter.inc").write_text(listener[start:end])
        run("clang++", "-std=c++17", "-Werror", "-Wall", "-Wextra", "-fsanitize=undefined",
            "-fno-sanitize-recover=all", "-I", logd, "-I", tree / "system/core/libcutils/include",
            "-I", tree / "system/logging/liblog/include", "-I", test,
            ROOT / "tools/check_logd.cpp", "-o", test / "listener")
        run(test / "listener", cwd=test, timeout=15)
    print("logd budget, refill, UID isolation, disable and priority filtering passed.")


def protected_digest():
    """Hash contents, including unstaged edits, without needing the previous tag."""
    import hashlib
    files = git(KERNEL, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                "drivers/thermal/", "drivers/clk/msm/clock-gpu-8998.c",
                "drivers/regulator/cpr*", "arch/arm/boot/dts/qcom/*8998*",
                "arch/arm/boot/dts/qcom/xiaomi/").strip("\0").split("\0")
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode() + b"\0" + hashlib.sha256((KERNEL / name).read_bytes()).digest())
    return h.hexdigest()


def hardware():
    require(protected_digest() == "979780416ecc41818ce27b9bb7abde1439de858b316a760b71ab954ff9e3003b",
            "review changed thermal, CPR, GPU clock or DTS sources before proceeding")
    dts = KERNEL / "arch/arm/boot/dts/qcom"
    board = (dts / "msm8998.dtsi").read_text()
    require(board.count('"tsens-critical"') == 2 and
            "qcom,therm-reset-temp = <115>;" in board and
            "qcom,hotplug-temp = <105>;" in board, "critical TSENS path or software limits changed")
    for rev, mhz in (("gpu", 650), ("v2", 710)):
        raw = (dts / f"msm8998-{rev}.dtsi").read_text()
        clocks = [int(k) for k in re.findall(r"qcom,gpu-freq\s*=\s*<(\d+)>;", raw)]
        require(max(clocks) == mhz * 1000000 and clocks == sorted(set(clocks), reverse=True),
                "unexpected GPU table")
    vote = (KERNEL / "drivers/cpufreq/sagit_thermal_vote.c").read_text()
    for part in ("min(policy->max, cap)", "CPUFREQ_ADJUST", "priority = INT_MIN",
                 "pos->frequency <= requested", "module_param_cb(big_max_khz, &vote_ops, &big_max_khz, 0600)"):
        require(part in vote, f"missing CPU ceiling guard {part}")
    print("Preserved TSENS, CPR and GPU tables verified. Physical shutdown point remains unknown.")


def device():
    root = COMMON / "rootdir"
    rc = (root / "etc/init.target.rc").read_text()
    boot = (root / "bin/init.qcom.post_boot.sh").read_text()
    actions = "\n".join(line.partition("#")[0].strip() for line in (rc + "\n" + boot).splitlines())
    require("service vendor.thermal-engine /vendor/bin/thermal-engine -T" in actions
            and "start vendor.thermal-engine" in actions, "OEM thermal engine missing")
    require(not re.search(r"/msm_thermal/|/cpu\d+/online|/trip_point_|/emul_temp|/bcl.*/mode|"
                          r"stop vendor.thermal-engine|/max_gpuclk|/scaling_max_freq", actions),
            "unexpected override of thermal or CPU controls")
    for disk in ("sda", "sde"):
        for setting in ("scheduler bfq", "iostats 0", "add_random 0"):
            require(f"write /sys/block/{disk}/queue/{setting}" in actions, f"{disk}/{setting}")
    require("schedutil" in boot and '60 > "$boost/input_boost_ms"' in boot and
            '0:1248000' in boot and "/dev/cpuset/background/cpus 0-1" in rc and
            "/dev/stune/top-app/schedtune.boost 5" in rc, "scheduler or input boost")
    require("PRODUCT_SYSTEM_PROPERTIES += ro.logd.debug_rate=120" in
            (SAGIT / "lineage_sagit.mk").read_text().splitlines(), "logd budget disabled")
    props = (COMMON / "vendor.prop").read_text().splitlines()
    for key, value in (("debug.sf.use_phase_offsets_as_durations", "false"),
                       ("ro.surface_flinger.vsync_event_phase_offset_ns", "2000000"),
                       ("ro.surface_flinger.vsync_sf_event_phase_offset_ns", "6000000"),
                       ("debug.sf.early_gl_phase_offset_ns", "3000000"),
                       ("debug.sf.early_gl_app_phase_offset_ns", "2000000")):
        require([p for p in props if p.startswith(key + "=")] == [key + "=" + value], key)
    for tree, required in ((SAGIT, ("thermal-engine-8998-high.conf", "thermal-engine-8998.conf")),
                           (COMMON, ("thermal-engine.conf",))):
        blobs = (tree / "proprietary-files.txt").read_text().splitlines()
        require(all("vendor/etc/" + name in blobs for name in required), "thermal config removed")
    thermal = SAGIT / "configs/sagit-power"
    for profile, warm, hot in (("daily", 750, 800), ("game", 800, 850)):
        data = (thermal / profile / "thermal-engine.conf").read_text().splitlines()
        require(data == [f"warm_deci_c={warm}", f"hot_deci_c={hot}"], profile)
    run("sh", thermal / "test-thermal.sh")
    print("OEM policy, supplemental profiles, UFS, boost and VSync properties verified.")


def init_commands():
    """Check the edited rc sections against Android 17's own command maps."""
    import shlex
    from check_common import REF
    keywords = {}
    header = (REF / "android_system_core/init/service.h").read_text()
    group_limit = int(re.search(r"#define NR_SVC_SUPP_GIDS (\d+)", header)[1]) + 1
    for section, source in (("service", "service_parser.cpp"), ("on", "builtins.cpp")):
        raw = (REF / "android_system_core/init" / source).read_text()
        raw = raw.replace("NR_SVC_SUPP_GIDS + 1", str(group_limit))
        keywords[section] = {
            name: (int(lo), 2**31 if hi == "kMax" else int(hi))
            for name, lo, hi in re.findall(r'\{"(\w+)",\s*\{(\d+),\s*(\d+|kMax),', raw)
        }
    services = set()
    for rc in (COMMON / "rootdir/etc/init.target.rc", *sorted((SAGIT / "configs/sagit-power").glob("*.rc"))):
        section = None
        for ln, line in enumerate(rc.read_text().splitlines(), 1):
            command = shlex.split(line, comments=True)
            if not command:
                continue
            name, *args = command
            if name == "service":
                require(len(args) >= 2 and args[1].startswith("/") and args[0] not in services, line)
                services.add(args[0])
                section = name
            elif name == "on":
                require(len(args) % 2 == 1 and all(op == "&&" for op in args[1::2]), line)
                section = name
            else:
                lo, hi = keywords.get(section, {}).get(name, (1, 0))
                require(lo <= len(args) <= hi, f"{rc}:{ln} invalid {section} command {line}")
    require({"vendor.thermal-engine", "vendor.sagit-thermal"} <= services, services)
    print(f"Android 17 init action and option arity verified for {len(services)} services.")


def scheduling():
    boot = (COMMON / "rootdir/bin/init.qcom.post_boot.sh").read_text()
    section = boot[boot.index("for policy in "):boot.index("while read -r swap_device")]
    require(set(re.findall(r'>\s*"([^"]+)"', section)) ==
            {"$boost/input_boost_ms", "$boost/input_boost_freq", "$policy/scaling_governor"},
            "unexpected scheduler write")
    section = section.replace("/sys/devices/system/cpu/cpufreq/", "./").replace(
        "/sys/module/cpu_boost/parameters", "./boost")
    require("/sys/" not in section and "/proc/" not in section, "unsafe simulation path")
    for charger in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            for name in ("policy0", "policy4", "boost"):
                (work / name).mkdir()
            for name, available in (("policy0", "powersave schedutil"), ("policy4", "powersave")):
                (work / name / "scaling_governor").write_text("powersave\n")
                (work / name / "scaling_available_governors").write_text(available + "\n")
            for attr in ("input_boost_ms", "input_boost_freq"):
                (work / "boost" / attr).write_text("0\n")
            mode = "charger" if charger else "normal"
            run("sh", "-eu", "-c", "getprop() { echo " + mode + "; }\n" + section, cwd=work)
            for target, expected in (("policy0/scaling_governor", "schedutil"),
                                     ("policy4/scaling_governor", "powersave"),
                                     ("boost/input_boost_ms", "0" if charger else "60"),
                                     ("boost/input_boost_freq", "0" if charger else "0:1248000")):
                require((work / target).read_text().strip() == expected, f"{mode}: {target}")
    print("Normal boot, unavailable schedutil and charger boot simulations passed.")
