---
name: android-platform-bringup
description: >-
  Port, customize, and maintain AOSP and AOSP-based Android ROMs for physical devices:
  device/common/vendor/kernel tree alignment, VINTF FCM and HIDL/AIDL HAL compatibility,
  Soong/Make product and board configuration, init.rc boot sequencing, fstab/fscrypt,
  and cross-version Android platform changes. Use when bringing up or upgrading an
  Android OS build for a phone.
metadata:
  category: mobile-os
  adapted_from: >-
    skills.sh: kudanilll/android-platform-skills (aosp-device-bringup, aosp-build),
    lightrion/skills (aosp-platform-development)
---

# Android Platform Bring-up & Porting

Anchor every AOSP platform decision to the exact target Android release tag (e.g., `android-17.0.0_r1`) and the device's physical hardware contract. Do not rely on memory across Android major versions—verify directly in the local checkout or pinned reference repos.

## Tree & Contract Alignment

- **Match all four trees to one coherent baseline**: device (`device/<oem>/<codename>`), common (`device/<oem>/<soc>-common`), vendor blobs (`vendor/<oem>/*` matching the device's stock firmware/TZ version), and kernel (`kernel/<oem>/<soc>`).
- **Respect physical partition geometry**: static non-A/B vs dynamic `super` vs A/B / `vendor_boot` / `init_boot` is dictated by the device's bootloader and GPT. Verify actual expanded image sizes against physical partition bytes before flashing.
- **LineageOS / ROM conventions vs pure AOSP**: `TARGET_KERNEL_SOURCE`, `hardware/qcom-caf`, `device/qcom/sepolicy*`, and `vendor/lineage` macros only work when those projects and build tasks exist in the manifest; verify inclusions explicitly.

## VINTF, HAL & Binder Discipline

- Keep `PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS` and VINTF enforcement enabled; fix mismatched HAL versions or framework compatibility matrices (FCM) rather than disabling checks.
- Legacy vendor blobs often depend on frozen HIDL interfaces or versioned LLNDK symbols removed in newer Android releases. Trace exact callers and symbol tables (`readelf -Ws`, `nm -D`, local `rg` across `frameworks/`, `hardware/interfaces/`, `system/`) before restoring minimal frozen stubs or shims.
- Distinguish HIDL (`lshal`) from AIDL (`service list`) when verifying live HAL registration.
- When changing safety-critical framework paths (permissions, sandboxing, thermal, storage encryption, crash recovery), compare upstream version behavior and keep fault defaults **fail-closed**.

## Boot Sequencing, Storage & Build Hygiene

- Validate `init.*.rc` service names, command arity, and property trigger ordering against the target Android version's `system/core/init` parser (`builtins.cpp` / `service_parser.cpp`).
- Ensure first-stage mount (`fstab` + `androidboot.boot_devices`), F2FS/fscrypt policy, and boot/recovery ramdisk device nodes match what the kernel actually supports—never add destructive `formattable` fallbacks to `/data`.
- Treat build workarounds (`BUILD_BROKEN_*`, temporary debug overrides) as debt to eliminate, not permanent fixes.
- When modifying Android Settings or SystemUI layouts/preferences, verify both code/resources AND rendered screenshots on device/emulator before calling the UI change complete.

## Milestone Discipline

Prove bring-up incrementally—one logical change per flash, with a tested rollback path and pstore logging ready:
1. Clean static/build gate (`m`, partition sizes, VINTF, SELinux).
2. Bootloader -> kernel -> first-stage mount -> `adb` shell / Recovery.
3. Userspace `init` -> `zygote` -> `system_server` -> Launcher + Wi-Fi/touch/audio.
4. Core hardware & security (FBE unlock across reboot, camera, RIL/data, hotspot, GPU/Vulkan, thermal, LMKD/memory, zero new AVC denials).

Always report the highest milestone proven by fresh runtime evidence and explicitly list what remains untested.
