---
name: sagit-build-release-verify
description: >-
  Run PixelOS 17 Xiaomi Mi 6 (sagit) Stage A offline verification on macOS, Stage B
  WSL2 builds and signing, lossless single-ZIP OTA compaction, release archival,
  safe flashing, and post-sideload 3-partition block readback. Use when verifying
  changes, building, cutting a release, or testing on a connected Mi 6.
metadata:
  category: project-specific
---

# Sagit Build, Release & Verification Pipeline

Never conflate stages: Stage A proves static/host correctness only; Stage B proves full Android compilation, VINTF/SELinux, and signing; on-device testing proves real hardware behavior. For exact command recipes and recovery paths, see [references/release-checklist.md](references/release-checklist.md).

## Stage A — macOS Offline Verification

Prerequisites: `repos/kernel/xiaomi/msm8998` resolves to mounted case-sensitive APFS `/Volumes/sagit-kernel`; no unlisted `.patch` files under `patches/phase5-*/`.

1. Verify pinned sparse references (no network unless explicitly fetching missing refs):
   `python3 -B tools/prepare_refs.py`
2. Run full static + SELinux 4-matrix m4 + kernel syntax + host C/C++/Rust/Java/Python regression gate:
   `python3 -B tools/verify_tuned.py`
3. Run unit tests independently when iterating on `scripts/` or `tools/`:
   `python3 -B -m unittest discover -b -s tests`

## Stage B — Windows x64 WSL2 Build & Signing

- Must run as non-root on **WSL2 Ubuntu 22.04/24.04 native ext4** (never `/mnt/*`, path characters restricted to `[A-Za-z0-9_.+/-]`, >= 450 GB free or valid offline resume state).
- Controller commit and `patches/phase5-*` must be clean in Git before invoking `scripts/build_wsl2.sh` / `scripts/wsl2.py`.
- Signing keys live in an isolated volume managed via `scripts/wsl_key_volume.*`; never pass secrets on argv/env or commit keys into the repo.
- `wsl_release.py` and `check_partitions.py --product-out` enforce:
  - Non-A/B static images only (`boot`, `recovery`, `system`, `vendor` <= 64 / 64 / 5120 / 832 MiB after sparse expansion).
  - `vintf_enforce=true`, FCM 5 with Linux `4.4.302` kernel config, `TZ.BF.4.0.6-00178`, `MIUI 9.5.16`.

## Single-ZIP Public Release & Archival

- GitHub single-asset limit is 2 GiB (`1 << 31`). `scripts/compact_ota.py` losslessly recompresses only `vendor.new.dat.br` at Brotli quality 11, re-signs with the original release key, and verifies decoded `boot`/`system`/`vendor` block hashes match the verified build 100% before accepting.
- Archive immutable artifacts under `releases/<build_id>/` (`manifest.xml`, `release.json`, `SHA256SUMS`) and verify upgrade compatibility with `scripts/check_upgrade.py` and `scripts/check_package_upgrade.py`.

## Safe Flashing & On-Device Verification

- **Ask the user before any device write** (`fastboot boot`/`flash`, `adb sideload`, wipe, reboot).
- Always confirm `product: sagit`, `Device unlocked: true`, exact partition byte sizes (`5368709120`, `872415232`, `67108864`, `67108864`), and SHA-256 of the ZIP and extracted `recovery.img`.
- Use temporary `fastboot -s SERIAL boot recovery.img` (preserves permanent recovery). Skip Format Data on same-key F2FS upgrades (`1797460383` / `1797490666` / `1797508722` / `1797579833` -> latest).
- **Before rebooting out of Recovery**, run `scripts/verify_sideload.py` to read back `boot`, `system`, and `cust` blocks against the signed ZIP.
- After boot, collect a read-only snapshot (`python3 -B tools/probe_sagit.py > sagit-snapshot.json`) and, when Settings UI changed (e.g., Memory Expansion or Game Mode), capture and visually inspect a screenshot (`adb -s SERIAL exec-out screencap -p > ui.png`).

## Phase Handoffs

When transitioning between Stage A (macOS), Stage B (WSL2), and device acceptance, write a concise handoff summary (controller commit SHA, `series_sha256`, build ID, checks passed, and remaining checks) rather than carrying one noisy session across environments.
