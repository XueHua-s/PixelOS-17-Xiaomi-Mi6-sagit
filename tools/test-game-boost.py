#!/usr/bin/env python3
"""Replay the tuned device patches and run their game policy tests off-device."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "patches/phase5-tuned"
BASE = "393b24467d6f59b09c8c68d30fc84176fb784ddd"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", type=Path, nargs="?", default=ROOT / "repos/device/xiaomi/sagit")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sagit-boost-") as work:
        source = subprocess.check_output([
            "git", "-C", args.device, "archive", BASE, "configs/sagit-power", "lineage_sagit.mk"
        ])
        subprocess.run(["tar", "xf", "-"], input=source, cwd=work, check=True)
        for name in ("0102-sagit-memory-property.patch", "0107-game-boost-expiry.patch",
                     "0112-sagit-game-no-replay.patch"):
            subprocess.run(["git", "apply", "--whitespace=error", PATCHES / name],
                           cwd=work, check=True)
        subprocess.run(["sh", "configs/sagit-power/test-game.sh"], cwd=work, check=True)
    print("PASS: loading vote shortening, profile changes, service restart, new edges and expiry")


if __name__ == "__main__":
    main()
