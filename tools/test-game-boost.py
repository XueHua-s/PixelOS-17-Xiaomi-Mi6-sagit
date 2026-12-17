#!/usr/bin/env python3
"""Replay all tuned sagit device patches and run thermal + game policy tests off-device."""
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
            "git", "-C", args.device, "archive", BASE,
            "configs/sagit-power", "lineage_sagit.mk",
            "overlay/frameworks/base/core/res/res/values/config.xml", "sepolicy",
        ])
        subprocess.run(["tar", "xf", "-"], input=source, cwd=work, check=True)
        for name in ("0102-sagit-memory-property.patch", "0107-game-boost-expiry.patch",
                     "0112-sagit-game-no-replay.patch", "0117-sagit-thermal-near-unthrottled.patch",
                     "0121-sagit-game-plan-b-profiles.patch"):
            subprocess.run(["git", "apply", "--whitespace=error-all", PATCHES / name],
                           cwd=work, check=True)
        subprocess.run(["sh", "configs/sagit-power/test-thermal.sh"], cwd=work, check=True)
        subprocess.run(["sh", "configs/sagit-power/test-game.sh"], cwd=work, check=True)
    print("PASS: tuned thermal (95/100/105 C + charging), Plan B game profiles, restart & expiry")


if __name__ == "__main__":
    main()
