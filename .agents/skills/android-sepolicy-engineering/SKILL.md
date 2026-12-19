---
name: android-sepolicy-engineering
description: >-
  Diagnose and write Android SELinux policy in Enforcing mode. Use when resolving
  avc: denied logs, init domain transition failures, property access denials,
  labeling files/sysfs/proc/properties/services, maintaining Treble public/private/vendor
  policy boundaries, or fixing neverallow and sepolicy build errors.
metadata:
  category: mobile-os
  adapted_from: >-
    skills.sh: kudanilll/android-platform-skills (aosp-sepolicy),
    redxking/android-aosp-ai-kit (aosp-selinux),
    d1zzy4/android-development-skills (selinux-repair)
---

# Android SELinux Policy Engineering

An `avc: denied` line reports what was blocked, not what should be allowed. Fix the underlying ownership, label, or architecture before adding any `allow` rule, and keep shipping builds strictly Enforcing.

## Non-Negotiable Policy Guardrails

- Never ship `permissive <domain>;`, `androidboot.selinux=permissive`, `SELINUX_IGNORE_NEVERALLOWS`, `BUILD_BROKEN_VENDOR_PROPERTY_NAMESPACE`, or blindly pasted `audit2allow` rules.
- Never allow broad access to default catch-all types (`sysfs`, `proc`, `device`, `vendor_file`, `system_data_file`, `default_prop`, `vendor_default_prop`, `unlabeled`).
- Never widen `untrusted_app*` or `isolated_app*` to work around a service/framework bug.
- On a live device, read freely (`ls -Z`, `ps -AZ`, `getprop -Z`, `logcat`, `dmesg`), but ask the user before `setenforce`, `chcon`, `restorecon`, `remount`, or flashing policy.

## Triage Decision Matrix

Group denials by `(scontext, tcontext, tclass)` first (use `adb logcat -b all -d | grep 'avc: *denied'`, or `dmesg` / `pstore` for early boot), inspect the actual object (`ls -Z`, `ps -AZ`, `getprop -Z`, or `find /sys -xdev -inum <ino>` for current-boot sysfs), and rule out root modules before authoring ROM policy.

| Denial Pattern | Root Fix |
| --- | --- |
| Target is default type (`sysfs`, `proc`, `device`, `vendor_file`, `system_data_file`) | Label the object with an existing AOSP type if applicable, otherwise define a dedicated device type in `file_contexts` or `genfs_contexts`. |
| `capability { dac_override }` or `dac_read_search` | Fix Unix owner/group/mode in `init.*.rc` (`chown`/`chmod` or service `user`/`group`), not SELinux. |
| `property_service { set }` or read on `default_prop` / `vendor_default_prop` | Assign a dedicated property type in `property_contexts` and grant via `set_prop()` / `get_prop()`. |
| `init`: incorrect label or no domain transition | Label the binary with a `*_exec` type in `file_contexts` and declare `init_daemon_domain()` on its domain. |
| `genfscon` on dynamic numbered sysfs paths (`wakeupN`, `inputN`) | Label the stable parent prefix and verify labels remain consistent across reboots. |
| Legitimate cross-domain access after proper labeling | Write the narrowest `allow` rule using standard macros (`r_dir_file`, `rw_file_perms`, `binder_call`) and verify against `neverallow`s. |

## Treble Partition & Namespace Placement

- **Vendor policy** (`BOARD_VENDOR_SEPOLICY_DIRS`) can reference only public platform types (`system/sepolicy/public` and exported `system_ext`/`product` public types)—referencing a `private` platform type fails with `unknown type`.
- **Property namespaces**: vendor properties use `vendor.` / `persist.vendor.` / `ro.vendor.` with `vendor_*_prop` types; ROM/system properties belong in `system_ext` or `product` private policy (`system_*_prop`), never `vendor.`.
- **Single home per context**: duplicate paths across device/common `file_contexts` or `property_contexts` cause `Multiple same specifications` build errors; grep before adding.

## Verification

- Run static m4 / neverallow preflight when available in the repo (covering both `user` and `userdebug` variants and feature flags).
- Build full policy in AOSP via `m selinux_policy` to verify complete attribute graphs, xperms, contexts uniqueness, and `neverallow` rules.
- On device, verify `getenforce` is `Enforcing`, inspect `ls -Z` / `ps -AZ` / `getprop -Z`, and confirm the targeted denial group is zero across a full reboot cycle.
