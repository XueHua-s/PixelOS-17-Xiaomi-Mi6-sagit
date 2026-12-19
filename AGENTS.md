# AGENTS.md — PixelOS 17 for Xiaomi Mi 6 (`sagit`)

Control repository for **Xiaomi Mi 6 (`sagit` · MSM8998 · Adreno 540 · Android 17 / SDK 37 · Linux 4.4.302)** on PixelOS `seventeen`. Manages manifests, layered Phase 1–5 patches, offline static/host verifiers, WSL2 build/signing orchestration, and immutable `releases/` records.

## Hard Safety Limits

- **Hardware & partitions**: static non-A/B only (`system` 5120 MiB, `cust` as `/vendor` 832 MiB, `boot`/`recovery` 64 MiB). Preserve `qcom,therm-reset-temp = <115>`, TSENS critical interrupts, PMIC BCL, stock GPU tables (650/710 MHz), and `sagit-thermal` battery/`xo_therm` charging guard.
- **No silent data loss or unapproved device writes**: never add `formattable` to `/data` in `fstab.qcom`; ask the user before any device write (`fastboot flash`/`boot`, sideload, wipe, reboot, `setenforce`, `remount`).
- **Security & release integrity**: keep SELinux strictly Enforcing (no `permissive`, `SELINUX_IGNORE_NEVERALLOWS`, or raw `audit2allow`), keep VINTF FCM 5 / `TZ.BF.4.0.6-00178` / `MIUI 9.5.16` / `pre-device=sagit` checks, and never rewrite published checkpoint tags or `releases/<id>/`.
- **Secrets & workspace hygiene**: never commit signing keys (`*.pk8`, `payload-*.pem`), `__pycache__/`, `repos/`, or unrelated pre-existing untracked files.

## Non-Obvious Codebase Gotchas

- **Two-host workflow**: macOS is Stage A only (edits, static checks, host tests — `repos/kernel/xiaomi/msm8998` must point to mounted case-sensitive APFS `/Volumes/sagit-kernel`). Full AOSP sync, build, and signing run only on Windows x64 WSL2 Ubuntu 22.04/24.04 native ext4 (never `/mnt/*`).
- **Hidden local checkouts**: `repos/` is excluded in `.git/info/exclude`, not `.gitignore`; pinned sparse refs in `repos/ref/` are checked by `tools/prepare_refs.py`.
- **Fail-closed Phase 5 loader**: `phase5_fixes.load()` rejects any `.patch` file under `patches/phase5-*/` not listed in its `series`, and `wsl2.py` rejects dirty tracked/untracked edits in core scripts or `patches/phase5-*`.
- **Self-documenting CLIs**: `scripts/*.py` and `tools/*.py` carry explicit `--help` flags and fail-closed `require()` errors—check `--help` instead of guessing flags, and redirect verbose build/logcat outputs to a temp file before slicing with `rg`/`tail`.

## Judgment Cues

- Match surrounding code style, fail-closed validation, and symlink-rejection patterns.
- Combine deep modules with atomic composition, keeping new/refactored business/logic files `<= 500` lines (shrink legacy >500-line files like `scripts/wsl2.py` along real seams when modifying them substantially).
- Ground every claim, SHA, size, and status in live files or fresh command output; never present macOS Stage A static checks as WSL2 build or on-device proof.
- Run `git diff --cached --check` before committing.

## Core Commands

- `python3 -B tools/prepare_refs.py` — verify pinned sparse reference checkouts
- `python3 -B tools/verify_tuned.py` — full macOS Stage A static + SEPolicy + host regression gate
- `python3 -B -m unittest discover -b -s tests` — Python unit tests (from repo root)
- `python3 -B tools/probe_sagit.py > /tmp/sagit-snapshot.json` — read-only Mi 6 snapshot

## Skills (Load On Demand)

Canonical skills live at `.agents/skills/<name>/SKILL.md`. Load only the smallest set needed.

- `sagit-patch-and-checkpoint`: Four-repo checkpoints, Phase 1–5 patch stacks, `series` rules, dual kernel bases, and patch hygiene.
- `sagit-subsystem-architecture`: Mi 6 (`sagit`) partitions, GMS, LMKD/memory expansion, 95°C thermal, Plan B scheduling/UFS, game mode, Adreno V490, and hotspot invariants.
- `sagit-build-release-verify`: Stage A checks, WSL2 ext4 build/signing, `compact_ota.py` lossless repack, safe flashing, 3-partition readback, and phase handoffs.
- `android-kernel-backport`: Linux kernel development & Android 17 -> Linux 4.4 backporting, ABI/concurrency/reclaim safety, Kconfig/DTS, and UBSan harnesses.
- `android-sepolicy-engineering`: Enforcing SELinux triage, labeling vs DAC vs property namespaces, Treble boundaries, and `neverallow` compliance.
- `android-platform-bringup`: AOSP/ROM bring-up, VINTF FCM, HIDL/AIDL HALs, Soong/Make, `init.rc`, fstab/fscrypt, and milestone porting.
- `android-os-debugging`: Evidence-first triage across bootloader, kernel/pstore, init, Binder/HAL, zygote, `system_server`, tombstones, and ANRs.
- `software-design-philosophy`: Deep modules, information hiding, downward complexity absorption, and high-signal design comments.
- `atomic-design-principles`: Bottom-up atomic modularity, unidirectional composition, and the `<= 500`-line single-file cap for business/logic code.
- `code-standards-review`: Two-axis diff review covering spec/correctness, design philosophy, atomic 500-line gate, and OS safety.
