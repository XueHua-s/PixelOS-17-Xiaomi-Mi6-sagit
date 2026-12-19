---
name: sagit-patch-and-checkpoint
description: >-
  Manage PixelOS 17 Xiaomi Mi 6 (sagit) four-repo checkpoints, Phase 1-4 platform
  patch series, and Phase 5 bringup/tuned overlay patches. Use when adding, editing,
  reordering, or debugging patches under patches/, updating local_manifests/sagit.xml,
  or working with scripts/apply_patches.py and scripts/phase5_fixes.py.
metadata:
  category: project-specific
---

# Sagit Patch & Checkpoint Workflow

`pixelos-sagit` keeps published checkpoint tags immutable (`checkpoint-phase1-bringup` on `seventeen`, `checkpoint-phase4-gamemode` on `seventeen-tuned`) and layers incremental fixes via `patches/phase5-bringup/` and `patches/phase5-tuned/` without moving any AOSP project `HEAD`.

## Choosing the Right Layer

| Layer | Applies To | Index Format | Loader |
| --- | --- | --- | --- |
| `patches/phase{1..4}-platform/` + `phase1-bpf-4.4/` | Historical checkpoint bases pinned in `local_manifests/sagit.xml` | 2 cols: `<project> <patch>` | `scripts/apply_patches.py` |
| `patches/phase5-bringup/` | Both `baseline` and `tuned` builds (shared fixes) | 3 cols: `<project> <40-hex-SHA> <patch>` | `scripts/phase5_fixes.py` |
| `patches/phase5-tuned/` | `tuned` builds only (layered after `phase5-bringup`) | 3 cols: `<project> <40-hex-SHA> <patch>` | `scripts/phase5_fixes.py` |

- Keep `seventeen` / `checkpoint-phase1-bringup` clean; never fold tuned-only behavior into `phase5-bringup`.
- When a `phase5-bringup` patch targets `kernel/xiaomi/msm8998` or `device/xiaomi/msm8998-common`, register both checkpoint commit SHAs in `patches/phase5-bringup/series` (`ae412bd1...` + `dc94467e...` for kernel; `229d701b...` + `bb6c98e2...` for common) so baseline and tuned replay identically.

## Non-Obvious Patch Contracts

- **Header format**: Phase 5 patches must begin with `From <40-hex> Mon Sep 17 00:00:00 2001\n`. If `base-commit: <40-hex>` is present, it must match the `series` SHA (and for Phase 1–4, the first patch per project requires `base-commit:`).
- **Zero unlisted patches**: both loaders fail closed if any `.patch` file under a series directory is absent from `series`. Never leave scratch/WIP `.patch` files inside `patches/phase5-*/` when running tests or builds.
- **Whitespace & `.gitattributes`**: unified diff blank context lines require a leading space. Apply checks run with `--whitespace=error-all`; verify the applied source tree has no trailing spaces or broken tabs.
- **Avoid kernel header glob churn**: when backporting kernel symbols/flags, prefer adding them to existing included headers (e.g., `include/linux/fdtable.h` as in `93be1e0`) rather than introducing new header files that trigger full Soong/kernel glob re-analysis.
- **No symlinked dirs or files**: `phase5_fixes.py` rejects symlinked patch directories, `series` files, patch blobs, and `phase5-index.json`.
- **Clean controller commit before WSL2 build**: `phase5_fixes.committed()` hashes `patches/phase5-*` and core `scripts/*.py` directly from `HEAD` and rejects uncommitted or untracked changes in those paths.

## Authoring & Verification Flow

1. Confirm the exact pinned base SHA in `local_manifests/sagit.xml` or the existing `series` file.
2. Generate the patch cleanly (`git format-patch`) against that exact base so it applies in a disposable Git index without fuzz.
3. Update `series` in dependency order (numbered `00xx` for bringup, `01xx` for tuned).
4. Add or update targeted static/host verification in `tools/verify_tuned.py` (or a dedicated `tools/` harness + `tests/` unittest) covering both the normal path and fail-closed edge cases.
5. Verify locally on macOS (Stage A):
   - Replay forward, idempotency/double-apply, and `--reverse` cleanly in disposable indexes (`tools/verify_tuned.py` exercises this across pinned refs and both kernel bases).
   - Run `python3 -B -m unittest discover -b -s tests`.
   - Run `git diff --cached --check` before committing.

## Related Skills

- Subsystem invariants and patch numbers: `.agents/skills/sagit-subsystem-architecture/SKILL.md`
- WSL2 builds, release manifests, and flashing gates: `.agents/skills/sagit-build-release-verify/SKILL.md`
