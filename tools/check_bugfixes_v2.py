#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Offline Stage A verifier for 0141 (gesture nav bar) and 0142 (PMI8998 reverse-boost detach)."""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_common as base
from check_common import KERNEL, ROOT, SAGIT, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
SAGIT_BASE = "393b24467d6f59b09c8c68d30fc84176fb784ddd"
KERNEL_BASE = "dc94467e3d73e8c1a2167da6846936dc5d1a6815"
PATCH_141 = "0141-sagit-enable-gesture-navigation-bar.patch"
PATCH_142 = "0142-smb2-break-reverse-boost-on-bypass-unplug.patch"

C_HARNESS = r"""
#undef NDEBUG
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#define BOOST_BACK_WA               (1U << 1)
#define USBIN_25MA                  25000
#define BOOST_BACK_UNVOTE_DELAY_MS  750UL
#define BOOST_BACK_COOLDOWN_MS      5000UL
#define BOOST_BACK_DISCHARGE_UA     50000
#define USBIN_SUSPEND_STS_BIT       (1U << 6)
#define USE_DCIN_BIT                (1U << 3)

struct mock_chg {
    uint32_t wa_flags;
    unsigned long now_ms;
    unsigned long last_bb_ms;
    bool usb_present;
    uint8_t power_path;
    int effective_icl;
    int settled_ua;
    int bms_curr_ua;
    bool chg_disabled_user;
    bool chg_disabled_other;
    bool boost_back_voted;
    bool weak_chg_voted;
    int bb_triggers;
    int aicl_reruns;
    int batt_psy_notifies;
};

static bool chg_disabled_eff(const struct mock_chg *c) {
    return c->chg_disabled_user || c->chg_disabled_other;
}

static bool trigger_bb(struct mock_chg *c, bool force) {
    if (!(c->wa_flags & BOOST_BACK_WA)) return false;
    if (c->boost_back_voted) return false;
    if (c->effective_icl >= 0 && c->effective_icl < USBIN_25MA) return false;
    if (!force && c->last_bb_ms && (c->now_ms - c->last_bb_ms) < BOOST_BACK_COOLDOWN_MS)
        return false;
    c->last_bb_ms = c->now_ms ? c->now_ms : 1UL;
    c->boost_back_voted = true;
    c->bb_triggers++;
    return true;
}

static void on_icl_change_work(struct mock_chg *c) {
    if ((c->wa_flags & BOOST_BACK_WA) && c->settled_ua <= USBIN_25MA) {
        bool discharging = c->bms_curr_ua > BOOST_BACK_DISCHARGE_UA;
        if ((chg_disabled_eff(c) || discharging) &&
            c->usb_present &&
            !(c->power_path & (USBIN_SUSPEND_STS_BIT | USE_DCIN_BIT))) {
            trigger_bb(c, false);
        }
    }
}

static void on_set_charging_enabled(struct mock_chg *c, bool enable) {
    bool was_disabled = c->chg_disabled_user;
    c->chg_disabled_user = !enable;
    if (was_disabled && enable) {
        if (c->wa_flags & BOOST_BACK_WA) c->weak_chg_voted = false;
        if (c->usb_present &&
            !(c->power_path & (USBIN_SUSPEND_STS_BIT | USE_DCIN_BIT))) {
            if ((c->wa_flags & BOOST_BACK_WA) && c->settled_ua <= USBIN_25MA)
                trigger_bb(c, true);
            else
                c->aicl_reruns++;
        }
    }
    if (was_disabled == enable) c->batt_psy_notifies++;
}

static void on_typec_removal(struct mock_chg *c) {
    c->weak_chg_voted = false;
    if (!c->usb_present) {
        c->boost_back_voted = false;
        c->last_bb_ms = 0;
        return;
    }
    if (chg_disabled_eff(c) &&
        !(c->power_path & (USBIN_SUSPEND_STS_BIT | USE_DCIN_BIT))) {
        trigger_bb(c, true);
    }
}

static void on_usb_detach(struct mock_chg *c) {
    c->usb_present = false;
    c->boost_back_voted = false;
    c->weak_chg_voted = false;
    c->last_bb_ms = 0;
    c->batt_psy_notifies++;
}

static void on_bb_removal_work(struct mock_chg *c) {
    c->boost_back_voted = false;
}

int main(void) {
    // 1. Unplug during game bypass collapses AICL to 25mA -> immediately breaks reverse-boost.
    struct mock_chg c = {
        .wa_flags = BOOST_BACK_WA, .now_ms = 10000, .usb_present = true,
        .effective_icl = 1600000, .settled_ua = 25000, .bms_curr_ua = 1800000,
        .chg_disabled_user = true,
    };
    on_icl_change_work(&c);
    assert(c.boost_back_voted && c.bb_triggers == 1);

    // Detach clears boost_back vote, cooldown, and notifies batt_psy.
    on_usb_detach(&c);
    assert(!c.boost_back_voted && c.last_bb_ms == 0 && c.batt_psy_notifies == 1);

    // 2. Weak real charger stays attached: 5s cooldown blocks oscillation after 750ms unvote.
    c.usb_present = true;
    c.now_ms = 20000;
    on_icl_change_work(&c);
    assert(c.bb_triggers == 2 && c.boost_back_voted);
    on_bb_removal_work(&c);
    c.now_ms = 22000; // within 5s cooldown
    on_icl_change_work(&c);
    assert(c.bb_triggers == 2 && !c.boost_back_voted);
    c.now_ms = 25001; // after 5s cooldown
    on_icl_change_work(&c);
    assert(c.bb_triggers == 3 && c.boost_back_voted);
    on_bb_removal_work(&c);

    // 3. Re-enabling charging (0->1) while latched at 25mA forces boost-back even within cooldown,
    //    clears stale weak_chg_voted, and notifies batt_psy.
    c.weak_chg_voted = true;
    c.now_ms = 26000; // within cooldown from 25001
    on_set_charging_enabled(&c, true);
    assert(!c.chg_disabled_user && !c.weak_chg_voted && c.bb_triggers == 4 && c.boost_back_voted);
    on_bb_removal_work(&c);

    // 4. Re-enabling charging (0->1) with real charger present (>25mA) re-runs AICL (no suspend),
    //    and redundant no-op writes must not fire batt_psy uevents.
    int before_notifies = c.batt_psy_notifies;
    on_set_charging_enabled(&c, true); // already enabled -> no-op
    assert(c.batt_psy_notifies == before_notifies);
    c.chg_disabled_user = true;
    c.settled_ua = 500000;
    on_set_charging_enabled(&c, true);
    assert(c.aicl_reruns == 1 && c.bb_triggers == 4 && c.batt_psy_notifies == before_notifies + 1);

    // 5. Type-C CC removal while VBUS is held high by reverse-boost triggers forced boost-back
    //    and does not cancel an active collapse pulse until USBIN actually detaches.
    c.chg_disabled_user = true;
    c.usb_present = true;
    c.now_ms = 26500; // within 5s cooldown
    on_typec_removal(&c);
    assert(c.boost_back_voted && c.bb_triggers == 5);
    on_typec_removal(&c); // second CC event while VBUS still up keeps pulse alive
    assert(c.boost_back_voted && c.bb_triggers == 5);
    on_usb_detach(&c);
    assert(!c.boost_back_voted && c.last_bb_ms == 0);

    // 6. Already suspended or DCIN active must never trigger boost-back.
    c.chg_disabled_user = true;
    c.usb_present = true;
    c.settled_ua = 25000;
    c.now_ms = 40000;
    c.power_path = USBIN_SUSPEND_STS_BIT;
    on_icl_change_work(&c);
    c.power_path = USE_DCIN_BIT;
    on_icl_change_work(&c);
    c.power_path = 0;
    c.effective_icl = 0;
    on_icl_change_work(&c);
    assert(c.bb_triggers == 5);

    puts("smb2-reverse-boost: detach, type-c removal, cooldown, bypass 0->1 recovery and guards passed");
    return 0;
}
"""


def _check_hygiene(patch_path: Path, expected_base: str, allowed_files: set[str]) -> None:
    require(patch_path.is_file() and not patch_path.is_symlink(), f"missing patch: {patch_path}")
    raw = patch_path.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", raw), f"bad header: {patch_path.name}")
    require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), f"trailing blank line: {patch_path.name}")
    require(re.findall(rb"^base-commit: ([0-9a-f]{40})$", raw, re.M) == [expected_base.encode()],
            f"base-commit mismatch in {patch_path.name}")
    files = re.findall(r"^diff --git a/(\S+) b/(\S+)$", raw.decode("utf-8"), re.M)
    require(bool(files), f"empty diff: {patch_path.name}")
    for src, dst in files:
        require(src == dst and src in allowed_files, f"unexpected file in {patch_path.name}: {src} -> {dst}")


def _check_0141(directory: Path, entries: list[list[str]] | None) -> None:
    p141 = directory / PATCH_141
    cfg_rel = "overlay/frameworks/base/core/res/res/values/config.xml"
    perf_rel = "GameMode/src/org/lineageos/sagit/gamemode/PerfOverlayService.java"
    _check_hygiene(p141, SAGIT_BASE, {cfg_rel, perf_rel})
    if entries is not None:
        require([r for r in entries if r[-1] == PATCH_141] ==
                [["device/xiaomi/sagit", SAGIT_BASE, PATCH_141]], "wrong series entry for 0141")
        names = [r[-1] for r in entries]
        require(names.index("0102-sagit-memory-property.patch") < names.index(PATCH_141),
                "0141 must follow 0102")
        require(names.index("0137-sagit-geek-suite-ui.patch") < names.index(PATCH_141),
                "0141 must follow 0137")

    sagit_head = base.git(SAGIT, "rev-parse", CHECKPOINT + "^{commit}")
    require(sagit_head == SAGIT_BASE, f"unexpected sagit checkpoint {sagit_head}")
    with tempfile.TemporaryDirectory(prefix="sagit-nav-") as tmp:
        root = Path(tmp)
        for rel in ("lineage_sagit.mk", cfg_rel):
            dst = root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(subprocess.check_output(["git", "-C", SAGIT, "show", f"{sagit_head}:{rel}"]))
        stack = (
            (directory / "0102-sagit-memory-property.patch", ()),
            (directory / "0137-sagit-geek-suite-ui.patch", (f"--include={perf_rel}",)),
            (p141, ()),
        )
        for p, inc in stack:
            run("git", "apply", "--whitespace=error-all", *inc, p, cwd=root)
        parsed = ET.parse(root / cfg_rel).getroot()
        bools = {el.get("name"): (el.text or "").strip() for el in parsed.findall("bool")}
        ints = {el.get("name"): (el.text or "").strip() for el in parsed.findall("integer")}
        require(bools.get("config_showNavigationBar") == "true", "0141 must set config_showNavigationBar=true")
        require(ints.get("config_extraFreeKbytesAbsolute") == "81920", "0141 must preserve 0102 extra_free_kbytes")
        perf_src = (root / perf_rel).read_text(encoding="utf-8")
        require("setSystemGestureExclusionRects" in perf_src,
                "0141 must register gesture exclusion rects on PerfOverlayService HUD")
        require(len(perf_src.splitlines()) <= 500, "PerfOverlayService exceeds 500 lines")
        run("java", ROOT / "tools/ParseJava.java", root / perf_rel, timeout=60)
        for p, inc in reversed(stack):
            run("git", "apply", "--reverse", *inc, p, cwd=root)


def _check_0142(directory: Path, entries: list[list[str]] | None) -> None:
    p142 = directory / PATCH_142
    files = {
        "drivers/power/supply/qcom/smb-lib.h",
        "drivers/power/supply/qcom/smb-lib.c",
        "drivers/power/supply/qcom/qpnp-smb2.c",
    }
    _check_hygiene(p142, KERNEL_BASE, files)
    if entries is not None:
        require([r for r in entries if r[-1] == PATCH_142] ==
                [["kernel/xiaomi/msm8998", KERNEL_BASE, PATCH_142]], "wrong series entry for 0142")

    protected = {
        line.split()[1]
        for line in (ROOT / "patches/phase3-kernel/protected.blobs").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    require(not (files & protected), f"0142 must not touch protected kernel blobs: {files & protected}")

    with tempfile.TemporaryDirectory(prefix="sagit-smb2-") as tmp:
        kr = Path(tmp)
        for rel in files:
            dst = kr / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(subprocess.check_output(["git", "-C", KERNEL, "show", f"{KERNEL_BASE}:{rel}"]))
        run("git", "apply", "--whitespace=error-all", p142, cwd=kr)
        smb_c = (kr / "drivers/power/supply/qcom/smb-lib.c").read_text(encoding="utf-8")
        smb_h = (kr / "drivers/power/supply/qcom/smb-lib.h").read_text(encoding="utf-8")
        qpnp = (kr / "drivers/power/supply/qcom/qpnp-smb2.c").read_text(encoding="utf-8")
        for token in (
            "smblib_cancel_boost_back_wa",
            "smblib_trigger_boost_back_wa",
            "smblib_set_prop_charging_enabled",
            "BOOST_BACK_COOLDOWN_MS",
            "BOOST_BACK_DISCHARGE_THRESH_UA",
            "mutex_init(&chg->bb_lock);",
            "mod_delayed_work(system_wq, &chg->bb_removal_work,",
            "cancel_delayed_work_sync(&chg->bb_removal_work);",
            "if (was_disabled == enable)",
            "bool usb_still_present =",
            "smblib_rerun_aicl(chg);",
        ):
            require(token in smb_c, f"missing {token} in patched smb-lib.c")
        require(smb_c.count("if (!vbus_rising)\n\t\tpower_supply_changed(chg->batt_psy);") == 2,
                "both smblib_usb_plugin_locked and smblib_usb_plugin_hard_reset_locked must notify batt_psy on detach")
        require("struct mutex\t\tbb_lock;" in smb_h, "missing bb_lock in smb-lib.h")
        require("unsigned long\t\tlast_bb_wa_jiffies;" in smb_h, "missing last_bb_wa_jiffies in smb-lib.h")
        require("rc = smblib_set_prop_charging_enabled(chg, val);" in qpnp,
                "qpnp-smb2.c must dispatch CHARGING_ENABLED via smblib_set_prop_charging_enabled")
        # Ensure we never added USER_VOTER input_suspend or modified thermal daemon voter.
        diff_added = "\n".join(
            l[1:] for l in p142.read_text(encoding="utf-8").splitlines()
            if l.startswith("+") and not l.startswith("+++")
        )
        require("THERMAL_DAEMON_VOTER" not in diff_added, "0142 must not touch THERMAL_DAEMON_VOTER")
        require("smblib_set_prop_input_suspend" not in diff_added, "0142 must not use input_suspend")
        run("git", "apply", "--reverse", p142, cwd=kr)

        harness = kr / "smb2_bb_test.c"
        binary = kr / "smb2_bb_test"
        harness.write_text(C_HARNESS, encoding="utf-8")
        cc = os.environ.get("CC", "clang")
        run(cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            harness, "-o", binary, cwd=kr, timeout=30)
        run(binary, cwd=kr, timeout=15)


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    patch_dir = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    _check_0141(patch_dir, entries)
    _check_0142(patch_dir, entries)
    print("Gesture nav bar (0141) and PMI8998 reverse-boost detach (0142) static + C UBSan checks passed.")


if __name__ == "__main__":
    check()
