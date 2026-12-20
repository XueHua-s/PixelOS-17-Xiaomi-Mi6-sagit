#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stage A security and hygiene checks for LiveDisplay Binder identity fix (0139)."""

from __future__ import annotations

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_common import ROOT, require

FWB_BASE = "1d1b7f8bdd3b157764b41d3ae7f2dd3746ee4189"
PATCH_NAME = "0139-framework-livedisplay-clear-calling-identity.patch"
TARGET_FILE = "services/core/java/com/android/server/lineage/display/LiveDisplayService.java"
MANAGE_PERM = '"lineageos.permission.MANAGE_LIVEDISPLAY"'
DUMP_PERM = "android.Manifest.permission.DUMP"
PRIOR_FWB = (
    "patches/phase4-platform/0004-framework-game-management.patch",
    "patches/phase5-tuned/0108-preserve-active-game-on-profile-stop.patch",
    "patches/phase5-tuned/0128-framework-chinese-mainstream-games.patch",
    "patches/phase5-tuned/0135-framework-frozen-zram-reclaim.patch",
)
MUTATORS = (
    "setMode", "setColorAdjustment", "setAutoContrastEnabled", "setCABCEnabled",
    "setColorEnhancementEnabled", "setAutomaticOutdoorModeEnabled",
    "setDayColorTemperature", "setNightColorTemperature",
    "setPictureAdjustment", "setAntiFlickerEnabled",
)
READERS = (
    "getMode", "getColorAdjustment", "isAutoContrastEnabled", "isCABCEnabled",
    "isColorEnhancementEnabled", "isAutomaticOutdoorModeEnabled",
    "getDayColorTemperature", "getNightColorTemperature",
    "getPictureAdjustment", "getDefaultPictureAdjustment", "isAntiFlickerEnabled",
)


def _extract_post_source(text: str) -> tuple[str, dict[str, str]]:
    post, in_hunk = [], False
    for line in text.splitlines():
        if line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith(("diff --git ", "-- ", "base-commit: ")):
            in_hunk = False
        elif in_hunk and line.startswith("+"):
            require(not line.endswith((" ", "\t", "\r")), f"trailing whitespace: {line!r}")
            post.append(line[1:])
        elif in_hunk and line.startswith(" "):
            post.append(line[1:])
    src = "\n".join(post)
    require("import android.os.Binder;" in src, "missing import android.os.Binder;")
    starts = list(re.finditer(r"@Override\s+public\s+[\w\[\]<>]+\s+(\w+)\s*\(", src))
    methods = {m.group(1): src[m.start():(starts[i + 1].start() if i + 1 < len(starts) else len(src))]
               for i, m in enumerate(starts)}
    return src, methods


def _check_identity(name: str, body: str, perm: str | None) -> None:
    clear_pat = "final long ident = Binder.clearCallingIdentity();"
    restore_pat = "Binder.restoreCallingIdentity(ident);"
    require(body.count(clear_pat) == 1 and body.count(restore_pat) == 1,
            f"{name}: unbalanced Binder identity clear/restore")
    c_i = body.index(clear_pat)
    t_i = body.index("try {", c_i)
    f_i = body.index("finally {", t_i)
    r_i = body.index(restore_pat, f_i)
    require(c_i < t_i < f_i < r_i, f"{name}: restoreCallingIdentity must sit inside finally")
    if perm is not None:
        e_i, p_i = body.find("mContext.enforceCallingOrSelfPermission("), body.find(perm)
        require(0 <= e_i < p_i < c_i, f"{name}: must enforce {perm} BEFORE clearCallingIdentity()")


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    patch = (directory or (ROOT / "patches/phase5-tuned")).resolve() / PATCH_NAME
    require(patch.is_file() and not patch.is_symlink(), f"missing or symlinked patch: {patch}")
    raw = patch.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", raw), "bad format-patch header")
    require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "trailing blank line at EOF")
    require(re.findall(rb"^base-commit: ([0-9a-f]{40})$", raw, re.M) == [FWB_BASE.encode()],
            "base-commit mismatch")
    text = raw.decode("utf-8")
    require(re.findall(r"^diff --git a/(\S+) b/\S+$", text, re.M) == [TARGET_FILE],
            f"{PATCH_NAME}: must touch only {TARGET_FILE}")
    for rel in PRIOR_FWB:
        require(TARGET_FILE not in (ROOT / rel).read_text(encoding="utf-8"), f"overlaps {rel}")
    if entries is not None:
        require([r for r in entries if r[-1] == PATCH_NAME] == [["frameworks/base", FWB_BASE, PATCH_NAME]],
                f"wrong series entry for {PATCH_NAME}")
        names = [r[-1] for r in entries]
        require(names.index("0135-framework-frozen-zram-reclaim.patch") < names.index(PATCH_NAME),
                f"{PATCH_NAME} must follow 0135-framework-frozen-zram-reclaim.patch")

    src, methods = _extract_post_source(text)
    for name in MUTATORS:
        require(name in methods, f"missing mutator {name}")
        _check_identity(name, methods[name], MANAGE_PERM)
    require("dump" in methods, "missing dump()")
    _check_identity("dump", methods["dump"], DUMP_PERM)
    for name in READERS:
        require(name in methods, f"missing reader {name}")
        _check_identity(name, methods[name], None)
    require(src.count("Binder.clearCallingIdentity()") == src.count("Binder.restoreCallingIdentity(ident)") == 22,
            f"{PATCH_NAME}: expected 22 balanced clear/restore pairs in Java hunks")
    print("LiveDisplay Binder identity fix (0139): hygiene, permission-before-clear (10 mutators + dump), "
          "and 22 balanced try/finally identity guards passed.")


if __name__ == "__main__":
    check()
