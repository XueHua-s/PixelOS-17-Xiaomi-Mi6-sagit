#!/usr/bin/env python3
"""Collect a read-only Mi 6 snapshot. This cannot certify a hardware cutoff."""
import argparse
import json
import shutil
import subprocess

# No root request, writes, heating, emulated temperatures or test broadcasts.
PROBE = r"""
[ "$(getprop ro.product.device)" = sagit ] && [ "$(getprop ro.build.version.sdk)" = 37 ] || exit 4
for prop in init.svc.vendor.thermal-engine init.svc.lmkd ro.logd.debug_rate sys.boot_completed; do
    printf 'prop %s %s\n' "$prop" "$(getprop "$prop")"
done
printf 'kernel release %s\n' "$(uname -r)"
printf 'selinux mode %s\n' "$(getenforce)"
# Production property access can hide vendor service states from ADB shell.
# Include only the relevant children of init, never the full process list.
ps -A -o PID,PPID,S,NAME 2>/dev/null | awk '
    $2 == 1 && ($3 == "R" || $3 == "S" || $3 == "D") &&
    ($4 == "thermal-engine" || $4 == "sagit-thermal" || $4 == "sagit-game" ||
     $4 == "android.hardware.power-service-qti") {print "service", $4, $1}'
dumpsys thermalservice 2>/dev/null | awk '
    $1 == "HAL" && $2 == "Ready:" && ($3 == "true" || $3 == "false") {
        print "hal thermal_hal_ready", $3
    }'
read_value() {
    [ -f "$1" ] || return 0
    value=$(cat "$1" 2>/dev/null) || value=unreadable
    printf 'node %s %s\n' "$1" "$value"
}
for node in /sys/module/msm_thermal/{core_control,parameters}/enabled \
    /sys/module/sagit_thermal_vote/parameters/big_max_khz \
    /sys/class/kgsl/kgsl-3d0/{gpu_available_frequencies,gpu_model,max_gpuclk} \
    /sys/devices/system/cpu/cpufreq/policy*/scaling_{governor,min_freq,max_freq} \
    /sys/block/sd*/queue/{scheduler,iostats,add_random} \
    /sys/block/zram0/{comp_algorithm,disksize} /proc/sys/net/ipv4/tcp_congestion_control \
    /proc/sys/net/core/default_qdisc /proc/sys/vm/{swappiness,page-cluster,vfs_cache_pressure}; do
    read_value "$node"
done
for z in /sys/class/thermal/thermal_zone*; do
    name=$(cat "$z/type" 2>/dev/null) || continue
    case "$name" in
        tsens_tz_sensor*)
            printf 'zone %s %s\n' "$z" "$name"
            read_value "$z/temp"
            for trip in "$z"/trip_point_*_type; do
                read_value "$trip"
                read_value "${trip%type}temp"
            done
            ;;
    esac
done
exit 0
"""


def report(output):
    data = {"cutoff_verified": False, "warnings": [], "readings": {}}
    rows, warnings = data["readings"], data["warnings"]
    for line in output.splitlines():
        kind, key, value = line.split(" ", 2)
        if kind not in ("node", "zone", "kernel", "selinux", "prop", "service", "hal") or key in rows:
            raise ValueError(f"unexpected output at {key}")
        if kind == "service" and (not value.isdecimal() or int(value) < 2):
            raise ValueError(f"invalid service PID at {key}")
        rows[key] = value.strip()
    if rows.get("mode") != "Enforcing":
        warnings.append("SELinux enforcing status not confirmed")
    state = rows.get("init.svc.vendor.thermal-engine")
    if state != "running" and (state or not rows.get("thermal-engine", "").isdecimal()):
        warnings.append("OEM thermal engine not confirmed running")
    if rows.get("thermal_hal_ready") != "true":
        warnings.append("Android Thermal HAL not ready" if rows.get("thermal_hal_ready") == "false"
                        else "Android Thermal HAL status unavailable")
    sensors = {name for path, name in rows.items() if name.startswith("tsens_tz_sensor")
               and rows.get(path + "/temp", "").lstrip("-").isdigit()}
    missing = [i for i in (1, 2, 3, 4, 7, 8, 9, 10, 12, 13) if f"tsens_tz_sensor{i}" not in sensors]
    if missing:
        warnings.append(f"missing or inaccessible TSENS readings {missing}")
    gpu = "/sys/class/kgsl/kgsl-3d0/"
    for name in ("max_gpuclk", "gpu_available_frequencies"):
        values = rows.get(gpu + name, "").split()
        if not values or values == ["unreadable"]:
            warnings.append(f"GPU frequency unavailable at {name}")
        elif not all(v.isdecimal() and 0 < int(v) <= 710000000 for v in values):
            warnings.append(f"GPU frequency invalid or outside allowed range at {name}")
    warnings.append("Raw sysfs trips and Thermal HAL readings cannot verify hardware shutdown.")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-s", "--serial")
    args = parser.parse_args()
    adb = shutil.which("adb") or shutil.which("adb.exe")
    if not adb:
        parser.error("adb or adb.exe required")
    cmd = [adb] + (["-s", args.serial] if args.serial else [])
    try:
        result = subprocess.run([*cmd, "shell", "-T", "sh", "-s"], input=PROBE,
                                stdout=subprocess.PIPE, text=True, timeout=45)
        if result.returncode == 4:
            parser.error("Expected a sagit device running Android 17")
        result.check_returncode()
        print(json.dumps(report(result.stdout), indent=2, sort_keys=True))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
