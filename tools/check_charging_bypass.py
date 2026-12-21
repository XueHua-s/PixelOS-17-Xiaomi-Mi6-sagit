#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Static Stage A checks for sagit charging bypass/telemetry (0134+0143), SEPolicy overlay, and series."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import check_common as base
from check_common import COMMON, ROOT, SAGIT, require, run
import check_policy

CHECKPOINT = "checkpoint-phase4-gamemode"
FWB_BASE = "1d1b7f8bdd3b157764b41d3ae7f2dd3746ee4189"
LMKD_BASE = "c3601e823bd07c9c190f67e2f9bc7486e4978328"


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    directory = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")

    if entries is not None:
        expected_rows = (
            ("device/xiaomi/sagit", sagit_head, "0134-sagit-charging-bypass-and-telemetry.patch"),
            ("frameworks/base", FWB_BASE, "0135-framework-frozen-zram-reclaim.patch"),
            ("system/memory/lmkd", LMKD_BASE, "0136-lmkd-frozen-zram-reclaim.patch"),
            ("device/xiaomi/sagit", sagit_head, "0137-sagit-geek-suite-ui.patch"),
            ("device/xiaomi/sagit", sagit_head, "0143-sagit-charging-actuator-readback-and-tests.patch"),
        )
        for project, sha, patch_name in expected_rows:
            require([r for r in entries if r[-1] == patch_name] == [[project, sha, patch_name]],
                    f"wrong series entry for {patch_name}")
        names = [r[-1] for r in entries]
        require(names.index("0121-sagit-game-plan-b-profiles.patch") <
                names.index("0134-sagit-charging-bypass-and-telemetry.patch"), "0134 must follow 0121")
        require(names.index("0134-sagit-charging-bypass-and-telemetry.patch") <
                names.index("0143-sagit-charging-actuator-readback-and-tests.patch"), "0143 must follow 0134")
        require(names.index("0128-framework-chinese-mainstream-games.patch") <
                names.index("0135-framework-frozen-zram-reclaim.patch"), "0135 must follow 0128")
        require(names.index("0129-sagit-gamemode-query-service-games.patch") <
                names.index("0137-sagit-geek-suite-ui.patch"), "0137 must follow 0129")

    # Replay 0117 + 0121 + 0134 on sagit thermal/sepolicy/BoardConfig, run UBSan tests + 4-matrix SEPolicy.
    with tempfile.TemporaryDirectory(prefix="sagit-charging-") as ptmp:
        pr = Path(ptmp)
        s_copy = pr / "sagit"
        s_copy.mkdir()
        tracked = subprocess.check_output(
            ["git", "-C", SAGIT, "ls-tree", "-r", sagit_head,
             "BoardConfig.mk", "configs/sagit-power", "sepolicy"],
            text=True,
        ).splitlines()
        for row in tracked:
            meta, rel = row.split("\t", 1)
            mode = meta.split()[0]
            dst = s_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(subprocess.check_output(
                ["git", "-C", SAGIT, "show", f"{sagit_head}:{rel}"]))
            if mode == "100755":
                dst.chmod(0o755)

        stack = (
            ("0107-game-boost-expiry.patch", ("configs/sagit-power/*",)),
            ("0112-sagit-game-no-replay.patch", ("configs/sagit-power/*",)),
            ("0117-sagit-thermal-near-unthrottled.patch", ("configs/sagit-power/*", "sepolicy/*")),
            ("0121-sagit-game-plan-b-profiles.patch", ("configs/sagit-power/*", "sepolicy/*")),
            ("0134-sagit-charging-bypass-and-telemetry.patch",
             ("BoardConfig.mk", "configs/sagit-power/*", "sepolicy/*")),
            ("0143-sagit-charging-actuator-readback-and-tests.patch",
             ("configs/sagit-power/*",)),
        )
        for p_name, includes in stack:
            inc_args = [f"--include={inc}" for inc in includes]
            run("git", "apply", "--whitespace=error-all", *inc_args, directory / p_name, cwd=s_copy)

        thermal_src = (s_copy / "configs/sagit-power/thermal.cpp").read_text(encoding="utf-8")
        charging_src = (s_copy / "configs/sagit-power/charging.cpp").read_text(encoding="utf-8")
        require("input_suspend" not in thermal_src and "input_suspend" not in charging_src,
                "charging bypass must never touch input_suspend")
        require("syncChargingEnabled" in thermal_src and "syncChargingEnabled" in charging_src,
                "charging_enabled actuator must verify sysfs readback")
        require("/sys/class/power_supply/battery/charging_enabled" in thermal_src
                and "/sys/class/power_supply/battery/system_temp_level" in thermal_src,
                "missing independent USER_VOTER or thermal charging guard actuator")
        rc = (s_copy / "configs/sagit-power/sagit-thermal.rc").read_text(encoding="utf-8")
        require("group root system" in rc and "CAP_DAC_OVERRIDE" not in rc,
                "sagit-thermal.rc must use group root system with zero extra capabilities")
        base.parse_files([s_copy / "BoardConfig.mk", s_copy / "configs/sagit-power/Android.bp"])

        env = dict(os.environ, CXX="clang++")
        run("sh", s_copy / "configs/sagit-power/test-thermal.sh", cwd=s_copy, env=env, timeout=60)

        dev_root = pr / "devices"
        shutil.copytree(COMMON / "sepolicy", dev_root / "msm8998-common/sepolicy")
        shutil.copytree(s_copy / "sepolicy", dev_root / "sagit/sepolicy")
        orig_devices = check_policy.DEVICES
        try:
            check_policy.DEVICES = dev_root
            for variant in ("user", "userdebug"):
                for flag in ("false", "true"):
                    b_pol, d_pol = check_policy.expand(variant, flag)
                    check_policy.screen(b_pol, d_pol)
        finally:
            check_policy.DEVICES = orig_devices

        for p_name, includes in reversed(stack):
            inc_args = [f"--include={inc}" for inc in includes]
            run("git", "apply", "--reverse", *inc_args, directory / p_name, cwd=s_copy)

    print("Charging bypass/telemetry (0134+0143) C++ UBSan, drift readback, safety invariants, and 4-matrix SEPolicy passed.")


if __name__ == "__main__":
    check()
