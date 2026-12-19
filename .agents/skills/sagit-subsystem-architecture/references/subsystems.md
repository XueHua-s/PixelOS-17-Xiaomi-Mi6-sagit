# Sagit Subsystem Reference Map

Load this reference when you need exact patch IDs, property keys, kernel hooks, or verifier entry points.

## Key Patch Inventory (42 Active Phase 5 Patches in `1797686751`)

### Shared Bring-up (`patches/phase5-bringup/`, 18 patches)
- `0001`–`0002`: Restore frozen `android.frameworks.displayservice@1.0` HIDL client for Mi 6 camera HAL.
- `0003`, `0007`: Host Soong graph memory bound + deterministic sorted env order (host-only).
- `0004`–`0005`: XiaomiDoze A17 resources; FCM 5 AIDL v1 updates keeping Linux `4.4.302` check.
- `0006`: Legacy boot/OTA ramdisk device nodes (`dev/console`, `dev/kmsg`, `dev/null`, `dev/urandom`).
- `0008`–`0011`: Linux 4.4 backports: `MADV_WIPEONFORK`, netlink xperm, binderfs labeling, F2FS project quota.
- `0012`–`0013`: Loop-unrolled health BPF filter (4.4 verifier safe); fixed 60 Hz panel rate in Power HAL.
- `0014`–`0015`, `0018`: Kernel fixes for workingset shadow tags, PSI 10s window overflow/truncation, and `memfd` `F_SEAL_FUTURE_WRITE` (required for >12 KiB Android 17 bitmaps).
- `0016`–`0017`: Non-exported ANT receiver fix; presigned Play Services APK extraction from GMS APEX.

### Tuned-Only (`patches/phase5-tuned/`, 24 patches)
- **Memory & LMKD**: `0101` (hardened encrypted loop/zram writeback: `WQ_MEM_RECLAIM`, `memalloc_noio_save`, 8 GiB cap, key liveness), `0102` (sagit props), `0103` (`sys.boot_completed=1` swap ordering), `0104` (init dual swap + RAM-tiered ZRAM defaults + shifted loop minor / `ueventd` race fix), `0105` (SEPolicy), `0106` (Settings UI **设置 → 系统 → 内存扩展**), `0122` (`/proc/<pid>/status` `RssAnon`/`RssFile`/`RssShmem`).
- **Thermal**: `0115` (`msm_thermal` 105°C hotplug/core-limit, 115°C hardware reset preserved, `little_max_khz` vote), `0116` (`vendor.thermal-engine` isolated to `on charger`), `0117` (`sagit-thermal` 95/100/105°C + battery/`xo_therm` `system_temp_level` charging limits + minimal SEPolicy).
- **Scheduling, I/O & Game Mode**: `0107` (game boost expiry), `0108` (preserve game on background profile stop), `0111` (`schedtune` SPC + `prefer_idle` in HMP), `0112` (no stale loading replay), `0118` (`CONFIG_DEFAULT_DEADLINE=y`, `adreno_idler_active=false`), `0119` (strip QTI `perf-hal-1-0` overrides), `0120` (CPU 4–7 online -> `core_ctl=0`, HMP `65/45` `85/65`, `schedutil` `20ms/30ms`, touch boost `0:1401600 4:1574400` 120ms, UFS `sd[a-f]` `deadline`/128 KiB, `skiagl`, no live blur, ART 8/6/4), `0121` (Plan B `daily`/`balanced`/`performance` game profiles).
- **Graphics & Sandbox**: `0109`–`0110` (Walleye Adreno 540 V490, GLES 3.2 + 32/64-bit Vulkan 1.1.128), `0113` (LLNDK `libnativewindow` versioned vendor stubs), `0114` (`system/zygote` `cap_max_bits()` bound guard for Chrome/Edge).
- **Wi-Fi Hotspot**: `0123` (`close_range(2)` syscall 436 for arm64 + compat arm32 in existing `include/linux/fdtable.h`), `0124` (`qcacld-3.0` `macAddressAllocated` tracking & idempotent release across 8 paths).

## Key Properties & Ownership

| Property | Writer | Purpose |
| --- | --- | --- |
| `persist.sys.sagit.zram_gb` | Settings (`0/2/4/6`, empty = auto) | ZRAM selection (empty: 4 GB RAM -> 2 GB, 6/8 GB -> 4 GB) |
| `persist.sys.sagit.flash_swap_gb` | Settings (`0/2/4/6/8`, empty = auto) | Encrypted flash swap selection (empty: 2 GB) |
| `sys.sagit.zram_gb` / `sys.sagit.flash_swap_state` / `sys.sagit.memory_expand` | `init` only | Actual boot-time swap state (`off`/`active*`/`low_space`/`error`) |
| `sys.sagit.game.lease` | `system_server` -> `hal_power_server` | Active game profile lease & monotonic expiry |
| `sys.sagit.game.{reclaim,compact}` | `system_server` -> `lmkd` (isolated from Power HAL) | Bounded cached-app reclaim/compaction signals |
| `ro.hardware.vulkan` / `debug.hwui.renderer` | `vendor.prop` / device props | `adreno` / `skiagl` |

## Primary Host Verifiers

- Overall Stage A gate: `tools/verify_tuned.py` (orchestrates `check_common.py`, `check_policy.py`, `check_perf.py`, `check_game.py`, `check_game_java.py`, `check_platform.py`).
- Memory expansion & loop/zram writeback: `tools/memory-expansion/{check.py,check_memory_settings.py,check-zram-writeback.py}`.
- Kernel regressions: `tools/test-workingset-shadow.py`, `tools/test-psi-window.py`, `tools/memfd/test-seals.py`, `tools/test-schedtune-spc.py`, `tools/fscrypt/test.c`, `tools/test-native-zygote.py`, `tools/test-game-boost.py`.
- Protected kernel baseline digest (thermal/CPR/GPU/DTS): `tools/check_perf.py::protected_digest()` & `patches/phase3-kernel/protected.blobs`.
