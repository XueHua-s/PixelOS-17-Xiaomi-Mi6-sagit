# Sagit Release & Verification Command Reference

## Stage A (macOS)

```sh
python3 -B tools/prepare_refs.py
python3 -B tools/verify_tuned.py
python3 -B -m unittest discover -b -s tests
git diff --cached --check
```

## Stage B (WSL2 Ubuntu 22.04/24.04 Native ext4)

```sh
# Preflight / apply / reverse platform patches at Android source root
"$CONTROL/scripts/apply_patches.sh" --root "$PWD" --check
"$CONTROL/scripts/apply_patches.sh" --root "$PWD"
python3 -B "$CONTROL/scripts/check_partitions.py" --root "$PWD"

# Post-build expanded image size gate
python3 -B "$CONTROL/scripts/check_partitions.py" --root "$PWD" --product-out "$ANDROID_PRODUCT_OUT"

# Compare signed OTAs before upgrade (WSL host)
python3 -B "$CONTROL/scripts/check_upgrade.py" --help
python3 -B "$CONTROL/scripts/check_package_upgrade.py" --help
```

## Safe Sideload & Pre-Reboot 3-Partition Readback

Always specify `-s SERIAL` when talking to ADB/Fastboot, and confirm with the user before any write.

```sh
# Fastboot read-only identity check
fastboot -s SERIAL getvar product
fastboot -s SERIAL oem device-info

# Temporary Recovery boot (does not flash recovery partition)
fastboot -s SERIAL boot recovery.img

# Guided preflight + sideload (from repo root)
python3 -B scripts/flash_sagit.py sideload --serial SERIAL --profile tuned --release releases/<BUILD_ID>

# Read-only 3-partition block verification BEFORE rebooting out of Recovery
python3 -B scripts/verify_sideload.py --serial SERIAL --profile tuned \
  --release releases/<BUILD_ID> --sha256 <RELEASE_JSON_SHA256>
```

## Post-Boot Read-Only Telemetry & Crash Evidence

```sh
# Read-only Mi 6 snapshot (no root, no mutations, cutoff_verified=false)
python3 -B tools/probe_sagit.py -s SERIAL > sagit-snapshot.json

# Visual verification for Android Settings UI changes
adb -s SERIAL exec-out screencap -p > /tmp/sagit-ui.png

# Crash / bootloop forensics (from temporary Recovery)
adb -s SERIAL pull /tmp/recovery.log
adb -s SERIAL pull /sys/fs/pstore
python3 -B tools/read-pmsg.py <pmsg-ramoops-file>
```

## Lossless Single-ZIP Repack (`compact_ota.py`)

When adding a new public build to `scripts/compact_ota.py`:
- Record the original build's `boot`, `system`, and `vendor` block hashes in `KNOWN`.
- Verify both CMS signature and exact decoded block hash equality on WSL2 and macOS before publishing.
- Never overwrite or mutate previously published `releases/<old_build_id>/` directories.
