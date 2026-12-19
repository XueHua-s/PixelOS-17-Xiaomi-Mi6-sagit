---
name: sagit-subsystem-architecture
description: >-
  Understand Xiaomi Mi 6 (sagit, MSM8998, Adreno 540, Linux 4.4.302, Android 17)
  subsystem boundaries and cross-layer invariants across partitions, GMS, LMKD and
  memory expansion, 95C thermal and charging guard, Plan B scheduling/UFS, game mode,
  Adreno V490 graphics, and Wi-Fi hotspot. Use before modifying any sagit device,
  kernel, SEPolicy, framework, or Settings behavior.
metadata:
  category: project-specific
---

# Sagit Subsystem Architecture

Use this skill to avoid breaking cross-layer invariants between kernel (`4.4.302`), init/rootdir, `vendor.prop`, SEPolicy, framework/Settings, and offline verifiers. For exact patch IDs, sysprops, sysfs nodes, and thresholds, read [references/subsystems.md](references/subsystems.md).

## Core Cross-Layer Invariants

### 1. Partitions, F2FS & Minimal GMS
- Non-A/B fixed layout: `system` 5120 MiB, `cust` as `/vendor` 832 MiB, `boot`/`recovery` 64 MiB. First-stage mount resolves via `androidboot.boot_devices=soc/1da4000.ufshc`.
- `/data` uses F2FS + fscrypt v1 (`aes-256-xts:aes-256-cts:v1`) with project quota (`0011`) and no `formattable` flag.
- `SAGIT_MINIMAL_GMS := true` drops optional apps (Maps, Photos, Gmail) and extracts the presigned Play Services APK from the GMS APEX (`0017`) because Linux 4.4 lacks EROFS. Keep non-sagit product package sets untouched.

### 2. Memory, LMKD & RAM-Tiered Memory Expansion
- Android 17 `lmkd` requires `/proc/<pid>/status` `RssAnon`/`RssFile`/`RssShmem` (`0122`); without it, `lmkd` reads `rss=0` and wakes repeatedly without killing.
- `mmd.zram.enabled=false`; init (`0103`/`0104`) defers swap setup to `sys.boot_completed=1` so `/data/per_boot` fscrypt v1 key is ready.
- Two independent reboot-applied switches in **设置 → 系统 → 内存扩展** (`0102`–`0106`): ZRAM (`prio=100`, lazy RAM-tiered default: 4 GB RAM -> 2 GB, 6/8 GB -> 4 GB) and encrypted flash swap (`prio=10`, default 2 GB, requires `selected + 4 GiB` free, unlinked `/data/per_boot` file over hardened `loop` with `max_part=7` minor shift & `ueventd` wait). Explicit user `"0"` must never be overwritten on upgrade or read `/proc/meminfo`.
- `init.qcom.post_boot.sh` couples VM sysctls to active swap (`0+0`: swappiness `0`, ZRAM-only: `60`, flash swap: `35`); `sagit-game-compact` skips compaction when ZRAM is off or flash swap is active.

### 3. 95°C Near-Unthrottled Thermal & Charging Guard
- OEM encrypted `vendor.thermal-engine` is `disabled` during Android boot (`0116`) and preserved exclusively for `on charger`.
- `msm_thermal` hotplug/core-limit raised to 105°C (`0115`), while 115°C `qcom,therm-reset-temp`, TSENS critical interrupts, and PMIC BCL remain untouched.
- Open-source `vendor.sagit-thermal` (`0117`) enforces `min(thermal, game)` via `sagit_thermal_vote` (`big_max_khz`/`little_max_khz`): full 2.4576 GHz / 710 MHz below 95°C, stepped protection at 95/100/105°C with 5°C hysteresis and fail-closed sensor fallback, plus battery/`xo_therm` stepped charging limits (`system_temp_level` 0..6).

### 4. Plan B Scheduling, UFS & Native Game Mode
- Boot ordering matters: bring CPU 4–7 online **before** writing `cpu4/core_ctl/enable 0` (`0120`). QTI `perf-hal-1-0` release overrides (`0119`) stay stripped so nobody overwrites core_ctl or HMP thresholds.
- Kernel defaults to `deadline` I/O scheduler and `adreno_idler_active=false` (`0118`); `schedtune.prefer_idle` hooks into HMP placement (`0111`).
- Native Game Mode (**设置 → 系统 → 游戏模式**, `0107`/`0108`/`0112`/`0121`) uses lease-based renewal (10s renew, <= 30s TTL), switches `daily`/`balanced`/`performance`, rolls back on exit or user switch (not background profile stop), and protects active game, WeChat (`com.tencent.mm`), and QQ (`com.tencent.mobileqq`) in AMS/LMKD cache rules.

### 5. Graphics, Native Zygote Sandbox & Wi-Fi Hotspot
- Tuned uses Walleye Adreno 540 V490 (`0109`/`0110`) with 32/64-bit Vulkan 1.1.128 and preserved LLNDK stub version symbols (`0113`).
- `system/zygote` (`0114`) queries `cap_max_bits()` and ignores `EINVAL` only for capabilities beyond Linux 4.4's `0..37` bound, keeping Seccomp and `isolated_app` fail-closed.
- Hotspot stability depends on both `close_range(2)` syscall 436 (`0123`, arm64 + compat arm32 for Bionic `posix_spawn` -> `dnsmasq`) and `qcacld-3.0` `macAddressAllocated` cleanup (`0124`, fixing derived MAC slot exhaustion under randomized MACs).

## Changing a Subsystem Safely

1. Read [references/subsystems.md](references/subsystems.md) for the exact files, properties, and verifiers tied to the area you are editing.
2. Check every coupled verifier in `tools/` (`verify_tuned.py`, `check_perf.py`, `check_game.py`, `check_policy.py`, `tools/memory-expansion/`, `tools/test-*.py`) before editing — many assertions encode deliberate safety invariants.
3. Update host simulations/tests alongside the patch so macOS Stage A catches regressions immediately.
