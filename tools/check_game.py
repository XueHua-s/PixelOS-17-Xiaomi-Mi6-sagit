"""Exercise the tuned game controller, its memory worker and the real device profiles."""
import json
import re
import tempfile
from pathlib import Path
import check_policy
from check_common import SAGIT, KERNEL, ROOT, require, run


def memory(tree):
    repo = tree / "system/memory/lmkd"
    native = (repo / "lmkd.cpp").read_text()
    start = native.index("static bool sagit_active(")
    end = native.index("/*\n * Find one process to kill", start)
    worker = native[start:end].replace("sysinfo(&si)", "info(&si)")
    require('if (game && (!procp->valid || !game->eligible(procp->uid))) break;' in native
            and "min_score_adj = 950;" in native and "wmark == WMARK_HIGH" in native
            and "source == PSI, critical_stall" in native, "game LMKD protection changed")
    require("sagit_anon:" in worker and "sagit_anon:" in
            (KERNEL / "fs/proc/task_mmu.c").read_text(), "incompatible reclaim API")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        (tmp / "game-worker.inc").write_text(worker)
        run("clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
            "-fsanitize=undefined", "-fno-sanitize-recover=all",
            "-I", repo, "-I", tree / "system/core/libcutils/include", "-I", tmp,
            ROOT / "tools/check_game_memory.cpp", "-o", tmp / "memory")
        run(tmp / "memory", timeout=10)
    print("LMKD expiry, user, allowlist, pressure threshold and bounded procfs requests passed.")


def policy(tree):
    # Include new private platform grants in each user/userdebug preflight.
    original = check_policy.POLICY
    try:
        check_policy.POLICY = tree / "system/sepolicy"
        contexts = (check_policy.POLICY / "private/property_contexts").read_text().splitlines()
        for key, typ in (("lease", "sagit_game_prop"), ("reclaim", "sagit_game_memory_prop"),
                         ("compact", "sagit_game_memory_prop")):
            entry, = [s.split() for s in contexts if s.startswith(f"sys.sagit.game.{key} ")]
            require(entry[1:] == [f"u:object_r:{typ}:s0", "exact", "string"], key)
        for variant in ("user", "userdebug"):
            for flag in ("false", "true"):
                base, device = check_policy.expand(variant, flag)
                grants = [rule for *_, rule in check_policy.rules(base, "allow")
                          if re.search(r"\bsagit_game(_memory)?_prop\b", rule)]
                require(any("lmkd sagit_game_memory_prop" in g for g in grants)
                        and any("hal_power_server sagit_game_prop" in g for g in grants)
                        and not any("hal_power_server sagit_game_memory_prop" in g for g in grants),
                        "lease access or UID isolation changed")
                local = device + "\n" + "".join(f"allow {g};\n" for g in grants)
                allowed, forbidden = check_policy.screen(base, local)
                print(f"SEPolicy game preflight {variant} flags={flag}: {allowed} / {forbidden}")
    finally:
        check_policy.POLICY = original


def check(tree):
    memory(tree)
    policy(tree)
    path = SAGIT / "configs/sagit-power"
    hints = json.loads((path / "powerhint.json").read_text())
    require(set(hints) == {"balanced", "battery", "performance"}, "game profiles")
    require(hints["battery"]["loadingMs"] < hints["balanced"]["loadingMs"]
            < hints["performance"]["loadingMs"] <= 5000, "unbounded loading time")
    require(not hints["battery"]["gameThermal"] and not hints["battery"]["disableIdler"],
            "battery mode should keep daily thermal and idler")
    run("sh", path / "test-game.sh", timeout=90)
    source = (tree / "frameworks/base/services/core/java/com/android/server/am/ActivityManagerService.java").read_text()
    block = source[source.index("public void updateSagitGame("):]
    block = block[:block.index("\n        }\n")]
    for text in ("com.tencent.mm", "com.tencent.mobileqq", "app.uid == game", "app.isFrozen()",
                 "app.isInterestingToUserLocked()", "app.getSetAdj() < 900", "app.getCurAdj() < 900",
                 "killed < 2", "queued < 2", "mLastGameReclaim >= 60000"):
        require(text in block, f"missing cache guard {text}")
    require("drop_caches" not in block and "forceStopPackage" not in block, "unsafe release")
    require("ro.sagit.game.enabled=true" in (SAGIT / "lineage_sagit.mk").read_text(), "controller disabled")
    print("Game profiles, UFS recovery, idler, renderer and memory guards verified.")
