---
name: android-kernel-backport
description: >-
  Develop, backport, review, and debug Linux kernel code for Android devices—including
  legacy 4.x/non-GKI kernels serving modern Android (A14-A17) userspace as well as GKI
  trees. Use for syscall/uapi/ioctl backports, locking and memory-reclaim hazards,
  Kconfig/defconfig/DTS edits, Clang cross-compilation, boot image/module matching,
  and host-side C/UBSan kernel logic verification.
metadata:
  category: mobile-os
  adapted_from: >-
    skills.sh: utsavbalar1231/kernel-development-skills,
    kudanilll/android-platform-skills (aosp-kernel),
    mohitmishra786/low-level-dev-skills
---

# Android Linux Kernel & Backport Engineering

Modern Android userspace (Bionic, `lmkd`, `init`, `vold`, `bpfloader`, `system_server`, `zygote`) frequently relies on kernel interfaces added years after legacy vendor kernels (such as 4.4 / 4.9 / 4.14 / 4.19). Ground every decision in the target kernel tree rather than assuming mainline APIs exist.

## Tree-First Discipline

- Confirm the exact kernel version, branch, and compiler toolchain in the target tree (`Makefile`, `BoardConfig*.mk`, or build wrapper) before writing code.
- Always `git grep` symbols, structs, and macros in the target tree—stable/vendor trees backport selectively and differ in lock helpers, `fdtable`/`mm`/`cgroup`/`fscrypt` signatures, and `uapi` headers.
- Never guess hardware facts (thermal trip points, voltage/CPR tables, clock OPPs, GPIOs, bus addresses, pinmux). Derive them from the target DTS/driver or ask the user.
- Respect ABI permanence: `uapi` headers, syscall numbers (both `arm64` and `compat arm32`), `ioctl` struct layouts, `/proc` and `/sys` formats, and netlink messages are userspace ABI.

## High-Risk Backport Hazards

- **Syscall & compat parity**: when backporting a syscall (e.g., `close_range`), wire both `include/uapi/asm-generic/unistd.h` (`__NR_syscalls`) and `arch/arm64/include/asm/unistd32.h` / `unistd.h` (`__NR_compat_syscalls`). Reuse existing included headers when feasible to avoid triggering full Android build-graph header-glob churn.
- **Reclaim & block-layer deadlock**: code reachable from swap/writeback/zram/loop I/O paths must avoid recursive filesystem memory allocation (`memalloc_noio_save()` / `WQ_MEM_RECLAIM` / `GFP_NOIO`) and never sleep under spinlocks or RCU read-side critical sections.
- **Error-path resource cleanup**: track original allocated state separately from mutable runtime state (e.g., MAC address slots mutated by randomization) and unify cleanup across normal teardown and error-unwind paths.
- **32-bit truncation & 64-bit overflow**: audit time/window math (PSI, sched/PELT, byte-to-page shifts) for `u32` truncation and `u64` multiplication overflow; verify edge boundaries with host-side unit tests.
- **Legacy vs GKI packaging**: match vendor HAL expectations to the kernel tree; keep kernel image, DTB/DTBO, and any `.ko` modules from a single build (`vermagic` / `CONFIG_MODVERSIONS` CRCs); never inflate `BOARD_BOOTIMAGE_PARTITION_SIZE` past the physical partition.

## Verification Strategy

- **Host-side first**: extract pure algorithms, state machines, or ioctl lifecycle logic into small C/Python harnesses compiled with `-Wall -Wextra -Werror -fsanitize=undefined,bounds -fno-sanitize-recover=all` when full device flashing is slow or risky.
- **Config & DTS**: resolve Kconfig through the real defconfig (`make olddefconfig` / host Kconfig check), verify required Android FCM options remain enabled, and check DTS compilation/diff rather than eyeballing `.dtsi` edits.
- **Runtime proof**: after flashing or `fastboot boot` (always ask before device writes), confirm `/proc/version` matches the new build, check `dmesg` and `/sys/fs/pstore` for warnings/oopses/module load failures, and test both active and teardown/rollback paths.
