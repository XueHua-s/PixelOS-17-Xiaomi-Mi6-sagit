# AGENTS.md — PixelOS 17 for Xiaomi Mi 6 (`sagit`)

Control repository for **Xiaomi Mi 6 (`sagit` · MSM8998 · Adreno 540 · Android 17 / SDK 37 · Linux 4.4.302)** built on PixelOS `seventeen`. Manages `default.xml`, `local_manifests/sagit.xml`, layered Phase 1–5 patches, offline static/host verification, WSL2 build/signing orchestration, and immutable `releases/` manifests.

## Non-Negotiable Safety Limits

- **Static non-A/B layout only**: `system` 5120 MiB, `vendor` on `cust` 832 MiB, `boot` 64 MiB, `recovery` 64 MiB. Never introduce `super`, dynamic partitions, A/B, `vendor_boot`/`init_boot`, GPT edits, or bootloader re-locking.
- **No silent data loss**: `/data` is `f2fs` + `fileencryption=aes-256-xts:aes-256-cts:v1`; never add `formattable` to `fstab.qcom`. Ask the user before any device write (`fastboot flash`/`boot`, sideload, wipe, reboot, `setenforce`, `remount`).
- **SELinux Enforcing**: never ship `permissive <domain>;`, `SELINUX_IGNORE_NEVERALLOWS`, `BUILD_BROKEN_VENDOR_PROPERTY_NAMESPACE`, or unreviewed `audit2allow` dumps.
- **Hardware thermal & power floor**: preserve `qcom,therm-reset-temp = <115>`, TSENS critical interrupts, PMIC BCL, stock GPU tables (650/710 MHz, no overclock), and `sagit-thermal` battery/`xo_therm` charging limits. Keep `cutoff_verified: false` in `probe_sagit.py`.
- **Firmware & VINTF gates**: keep `pre-device=sagit`, `TZ.BF.4.0.6-00178`, `MIUI 9.5.16`, VINTF FCM 5, and Linux `4.4.302` kernel checks enforced.

## Codebase Gotchas (Not Obvious From Files Alone)

- **Two-host split**: macOS is Stage A only (lightweight edits, static checks, host C/C++/Rust/Python tests — never full AOSP sync/build), with `repos/kernel/xiaomi/msm8998` symlinked to the case-sensitive APFS mount `/Volumes/sagit-kernel`. Full sync, build, and signing run only on Windows x64 WSL2 Ubuntu 22.04/24.04 native ext4 (never `/mnt/*`, >= 450 GB budget).
- **Local nested checkouts**: `repos/` is excluded via `.git/info/exclude` (not `.gitignore`); `repos/ref/` holds pinned sparse references verified by `tools/prepare_refs.py`.
- **Immutable checkpoints & Phase 5 overlay**: never rewrite published tags (`checkpoint-phase1-bringup`, `checkpoint-phase4-gamemode`) or `releases/<id>/`. Phase 5 patches stage changes onto AOSP project indexes without moving Git `HEAD`.
- **Strict `series` enforcement**: `phase5_fixes.load()` fails closed if ANY `.patch` file under `patches/phase5-*/` is unlisted in its `series`. Also leave pre-existing unrelated untracked workspace files untouched and unstaged.
- **Patch formatting & header churn**: `.gitattributes` requires unified diff context lines to keep leading spaces; avoid adding new kernel headers in patches when an existing header works (prevents full Soong/kernel glob re-analysis, see `93be1e0`).
- **Sensitive artifacts**: never commit signing keys (`*.pk8`, `payload-*.pem`), `__pycache__/`, `repos/`, or local release drafts.

## Engineering Judgment Cues

- Match surrounding code style, fail-closed `require()` validation, and symlink-rejection habits across `scripts/` and `tools/`.
- Favor deep modules with clear seams over shallow pass-through wrappers, and keep new/refactored business/logic files within **500 lines** (split legacy >500-line files such as `scripts/wsl2.py` along real ownership seams when modifying them substantially).
- Verify claims, SHAs, sizes, and test status against live files and command outputs; never report Stage A static passes as WSL2 build or on-device proof.
- Before pushing or switching phases on long bring-up/debug tracks, run `git diff --cached --check`, summarize exact files/checks/open risks, and prefer a concise phase handoff over stretching one noisy session.

## Verification Commands

- Reference check: `python3 -B tools/prepare_refs.py`
- Full macOS Stage A gate: `python3 -B tools/verify_tuned.py`
- Unit tests (run from repo root): `python3 -B -m unittest discover -b -s tests`
- Partition gate: `python3 -B scripts/check_partitions.py --root <ANDROID_ROOT> [--product-out <DIR>]`
- Device read-only snapshot: `python3 -B tools/probe_sagit.py > sagit-snapshot.json`

## Skills (Load On Demand)

All skills live at `.agents/skills/<name>/SKILL.md`. Load only the smallest set matching the current task.

- `sagit-patch-and-checkpoint`: Four-repo checkpoints, Phase 1–5 patch stacks, `series` rules, dual kernel bases, and host regression gates.
- `sagit-subsystem-architecture`: Mi 6 (`sagit`) partitions, GMS, LMKD/memory expansion, 95°C thermal, Plan B scheduling/UFS, game mode, Adreno V490, and hotspot fixes.
- `sagit-build-release-verify`: Stage A checks, WSL2 ext4 build/signing, `compact_ota.py` lossless repack, safe flashing, and 3-partition block readback.
- `android-kernel-backport`: Linux kernel development & Android 17 -> Linux 4.4 backporting, ABI/concurrency/reclaim safety, Kconfig/DTS, and UBSan harnesses.
- `android-sepolicy-engineering`: Enforcing SELinux triage, labeling vs DAC vs property namespaces, Treble boundaries, and `neverallow` compliance.
- `android-platform-bringup`: AOSP/ROM bring-up, VINTF FCM, HIDL/AIDL HALs, Soong/Make, `init.rc`, fstab/fscrypt, and milestone porting.
- `android-os-debugging`: Evidence-first triage across bootloader, kernel/pstore, init, Binder/HAL, zygote, `system_server`, tombstones, and ANRs.
- `software-design-philosophy`: Managing complexity via deep modules, information hiding, downward complexity absorption, and high-signal design comments.
- `atomic-design-principles`: Bottom-up atomic modularity, unidirectional composition, and the <= 500-line single-file cap for business/logic code.
- `code-standards-review`: Multi-axis diff review covering spec/correctness, design philosophy, atomic 500-line gate, and OS security/reliability.
