#!/usr/bin/env python3
"""Collect a read-only Mi 6 snapshot. This cannot certify a hardware cutoff."""
import argparse
import json
import shutil
import subprocess

# No root request, writes, heating, emulated temperatures or test broadcasts.
PROBE = r"""
[ "$(getprop ro.product.device)" = sagit ] && [ "$(getprop ro.build.version.sdk)" = 37 ] || exit 4
for prop in init.svc.vendor.thermal-engine init.svc.lmkd ro.logd.debug_rate sys.boot_completed \
    ro.sagit.memory_expand.supported persist.sys.sagit.memory_expand sys.sagit.memory_expand \
    ro.sagit.game.enabled ro.hardware.egl ro.hardware.vulkan; do
    printf 'prop %s %s\n' "$prop" "$(getprop "$prop")"
done
printf 'kernel release %s\n' "$(uname -r)"
printf 'selinux mode %s\n' "$(getenforce)"
# Shell can read aggregate swap even when the product properties and sysfs
# are hidden. Never infer the backing device or an expansion choice from it.
awk '$1 ~ /^(MemTotal|SwapTotal|SwapFree):$/ && $2 ~ /^[0-9]+$/ && $3 == "kB" {
    sub(/:$/, "_kib", $1); print "metric", $1, $2
}' /proc/meminfo 2>/dev/null
# Filter on the device. No process or package names from activity dumps.
dumpsys -t 5 activity 2>/dev/null | awk '
    NF == 1 && $1 ~ /^use_freezer=(true|false)$/ {split($1,a,"="); print "metric",a[1],a[2]}
    NF == 1 && $1 ~ /^freeze_debounce_timeout=[0-9]+$/ {
        split($1,a,"="); print "metric","freeze_debounce_ms",a[2]
    }
    NF == 3 && $1 == "Apps" && $2 == "frozen:" && $3 ~ /^[0-9]+$/ {
        print "metric","apps_frozen",$3
    }'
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
    /sys/block/zram0/{comp_algorithm,disksize,backing_dev,bd_stat,io_stat} \
    /proc/sys/net/ipv4/tcp_congestion_control \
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
        if kind not in ("node", "zone", "kernel", "selinux", "prop", "service", "hal", "metric") or key in rows:
            raise ValueError(f"unexpected output at {key}")
        if kind == "metric":
            numeric = {"MemTotal_kib", "SwapTotal_kib", "SwapFree_kib", "freeze_debounce_ms", "apps_frozen"}
            valid = (value in {"true", "false"} if key == "use_freezer"
                     else key in numeric and value.isdecimal())
            if not valid:
                raise ValueError(f"invalid aggregate metric at {key}")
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
    zram = "/sys/block/zram0/"
    if rows.get("ro.sagit.memory_expand.supported") == "":
        warnings.append("Memory expansion support hidden or unavailable. Check Settings on the device.")
    if rows.get("sys.boot_completed") == "1" and rows.get("SwapTotal_kib") == "0":
        warnings.append("No active swap observed after boot. Recheck once initialization completes.")
    if rows.get("ro.sagit.memory_expand.supported") == "true":
        state = rows.get("sys.sagit.memory_expand", "")
        if state not in ("off", "active", "low_space", "error"):
            warnings.append("Memory expansion boot status unavailable")
        size = rows.get(zram + "disksize", "")
        if state in ("active", "off") and size.isdecimal() and \
                int(size) != (4 if state == "active" else 3) * 2**30:
            warnings.append("ZRAM capacity does not match memory expansion boot status")
        if state == "active":
            backing = rows.get(zram + "backing_dev")
            if backing in (None, "", "unreadable", "none"):
                warnings.append("Active memory expansion backing device not confirmed")
            stats = rows.get(zram + "bd_stat", "").split()
            if len(stats) != 3 or not all(v.isdecimal() for v in stats):
                warnings.append("ZRAM backing I/O counters unavailable")
            elif not all(int(v) for v in stats[1:]):
                warnings.append("Both ZRAM backing reads and writes have not yet been observed")
        stats = rows.get(zram + "io_stat", "").split()
        if len(stats) != 4 or not all(v.isdecimal() for v in stats):
            warnings.append("ZRAM error counters unavailable")
        elif any(int(v) for v in stats[:3]):
            warnings.append("ZRAM reports failed reads, failed writes or invalid I/O")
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
