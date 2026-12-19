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

Keep verification evidence strictly scoped to its stage: Stage A proves static/host behavior only; Stage B proves full Android compilation, VINTF/SELinux, and signing; on-device checks prove real hardware behavior. For exact command recipes and crash-capture steps, see [references/release-checklist.md](references/release-checklist.md).

## Stage A — macOS Offline Gate

1. Ensure `repos/kernel/xiaomi/msm8998` resolves to mounted `/Volumes/sagit-kernel` and no unlisted `.patch` exists under `patches/phase5-*/`.
2. Run `python3 -B tools/prepare_refs.py`, `python3 -B tools/verify_tuned.py`, and `python3 -B -m unittest discover -b -s tests`.
3. Redirect verbose harness output to `/tmp/` if diagnosing failures so context stays focused.

## Stage B — WSL2 Ubuntu Build & Signing

- Run as non-root on native ext4 (path characters `[A-Za-z0-9_.+/-]`, `>= 450 GB` free or valid offline resume state verified by `scripts/wsl2.py`).
- Check script flags via `--help` (`scripts/wsl2.py`, `scripts/check_partitions.py`, `scripts/check_upgrade.py`, `scripts/check_package_upgrade.py`).
- Manage signing keys exclusively through the isolated key volume (`scripts/wsl_key_volume.*`); never pass secrets on argv or env.
- Confirm `wsl_release.py` and `check_partitions.py --product-out` pass expanded image limits, `vintf_enforce=true`, FCM 5 with Linux `4.4.302` configs, `TZ.BF.4.0.6-00178`, and `MIUI 9.5.16`.

## Single-ZIP Public Release & Archival

- `scripts/compact_ota.py` fits tuned OTAs under GitHub's 2 GiB (`1 << 31`) single-file cap by losslessly recompressing `vendor.new.dat.br` (Brotli-11), re-signing with the release key, and verifying decoded `boot`/`system`/`vendor` block hashes match 100%.
- Archive immutable `manifest.xml`, `release.json`, and `SHA256SUMS` under `releases/<build_id>/` and compare upgrades with `check_upgrade.py` / `check_package_upgrade.py`.

## Safe Flashing & On-Device Acceptance

- Ask the user before any device write. Verify `product: sagit`, `Device unlocked: true`, exact physical partition byte sizes (`5368709120`, `872415232`, `67108864`, `67108864`), and SHA-256 of the ZIP and extracted `recovery.img`.
- Use temporary `fastboot -s SERIAL boot recovery.img` (keeps permanent recovery intact). Skip Format Data on same-key F2FS upgrades.
- Run `scripts/verify_sideload.py` **before rebooting out of Recovery** for 3-partition block readback.
- After boot, capture a read-only snapshot (`python3 -B tools/probe_sagit.py -s SERIAL > /tmp/sagit-snapshot.json`, where `cutoff_verified` stays `false`). When Android Settings UI changed (e.g., Memory Expansion or Game Mode), capture and visually inspect screenshots (`adb -s SERIAL exec-out screencap -p > /tmp/ui.png`).

## Session Handoffs Across Phases

Rather than letting one long thread degrade into lossy compaction across macOS Stage A -> WSL2 Stage B -> device testing, write a short handoff note (goal, controller commit SHA, `series_sha256`, exact file paths, verified checks, and open checks) when switching phases, or fork a separate track for parallel documentation/analysis work.
