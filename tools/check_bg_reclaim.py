#!/usr/bin/env python3
"""Host UBSan + JVM regression suite for sagit background frozen ZRAM reclaim."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "repos/ref"
KERNEL = ROOT / "repos/kernel/xiaomi/msm8998"


def require(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def check_lmkd(tree: Path) -> None:
    lmkd = tree / "system/memory/lmkd"
    native = (lmkd / "lmkd.cpp").read_text()
    header = (lmkd / "sagit_bg_reclaim.h").read_text()
    require("ro.sagit.memory_expand.supported" not in native + header,
            "lmkd must not read sagit_expand_status_prop (SELinux denied for lmkd)")
    require('if (!strcmp(argv[1], "--sagit-compact")) return sagit_dispatch_compact();' in native,
            "lmkd main() missing sagit_dispatch_compact() dispatch")
    require("sagit_anon:" in native and "sagit_anon:" in (KERNEL / "fs/proc/task_mmu.c").read_text(),
            "incompatible kernel reclaim command")

    start = native.index("static ssize_t sagit_read_proc_file(")
    end = native.index("int main(int argc, char **argv)", start)
    worker = native[start:end].replace("sysinfo(&si)", "mock_sysinfo(&si)")
    libcutils = tree / "system/core/libcutils/include"

    with tempfile.TemporaryDirectory(prefix="sagit-bg-lmkd-") as td:
        tmp = Path(td)
        (tmp / "bg-worker.inc").write_text(worker)
        subprocess.run(
            ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=undefined", "-fno-sanitize-recover=all",
             "-I", str(lmkd), "-I", str(libcutils), "-I", str(tmp),
             str(ROOT / "tools/check_bg_reclaim.cpp"), "-o", str(tmp / "bg_reclaim")],
            check=True, timeout=30,
        )
        subprocess.run([str(tmp / "bg_reclaim")], check=True, timeout=15)

        # Verify existing Game Mode worker slice remains 100% compatible after 0136.
        g_start = native.index("static bool sagit_active(")
        g_end = native.index("/*\n * Find one process to kill", g_start)
        game_worker = native[g_start:g_end].replace("sysinfo(&si)", "info(&si)")
        (tmp / "game-worker.inc").write_text(game_worker)
        subprocess.run(
            ["clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
             "-fsanitize=undefined", "-fno-sanitize-recover=all",
             "-I", str(lmkd), "-I", str(libcutils), "-I", str(tmp),
             str(ROOT / "tools/check_game_memory.cpp"), "-o", str(tmp / "game_memory")],
            check=True, timeout=30,
        )
        subprocess.run([str(tmp / "game_memory")], check=True, timeout=15)


def check_framework(tree: Path) -> None:
    am_dir = tree / "frameworks/base/services/core/java/com/android/server/am"
    policy_src = (am_dir / "SagitBgReclaimPolicy.java").read_text()
    opt_src = (am_dir / "CachedAppOptimizer.java").read_text()
    require("ro.sagit.memory_expand.supported" not in policy_src,
            "system_server must not read sagit_expand_status_prop (SELinux denied)")
    require("mSagitBgReclaim.maybeReclaimFrozen(mAm, mProcLock);" in opt_src,
            "CachedAppOptimizer.onProcessFrozen missing sagit background reclaim hook")

    with tempfile.TemporaryDirectory(prefix="sagit-bg-java-") as td:
        root = Path(td)
        for rel, content in JAVA_STUBS.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content)
        srv = root / "com/android/server/am"
        srv.mkdir(parents=True, exist_ok=True)
        (srv / "SagitBgReclaimPolicy.java").write_text(policy_src)
        (srv / "SagitBgReclaimPolicyTest.java").write_text(JAVA_TEST)
        sources = [str(p) for p in root.rglob("*.java")]
        subprocess.run(["javac", "--release", "17", "-proc:none", *sources],
                       cwd=root, check=True, timeout=30)
        for enabled in ("false", "true"):
            subprocess.run(["java", "-cp", str(root), f"-Dsagit={enabled}",
                            "com.android.server.am.SagitBgReclaimPolicyTest"],
                           cwd=root, check=True, timeout=15)


def check(tree: Path) -> None:
    check_lmkd(tree)
    check_framework(tree)
    print("Background frozen ZRAM reclaim passed (C++ UBSan + Game Mode lmkd compat + Java policy).",
          flush=True)


JAVA_STUBS = {
    "android/app/ActivityManager.java": """package android.app;
public class ActivityManager {
    public static final int PROCESS_STATE_CACHED_ACTIVITY = 16;
    public static final int PROCESS_STATE_CACHED_EMPTY = 19;
}
""",
    "android/content/pm/ApplicationInfo.java": """package android.content.pm;
public class ApplicationInfo {
    public String packageName;
    public boolean systemApp;
    public boolean updatedSystemApp;
    public boolean isSystemApp() { return systemApp; }
    public boolean isUpdatedSystemApp() { return updatedSystemApp; }
}
""",
    "android/os/Debug.java": """package android.os;
public class Debug {
    public static final int MEMINFO_TOTAL = 0;
    public static final int MEMINFO_SWAP_TOTAL = 8;
    public static final int MEMINFO_SWAP_FREE = 9;
    public static final int MEMINFO_AVAILABLE = 19;
    public static final int MEMINFO_COUNT = 29;
}
""",
    "android/os/SystemClock.java": """package android.os;
public class SystemClock {
    public static long now = 100_000L;
    public static long elapsedRealtime() { return now; }
}
""",
    "android/os/SystemProperties.java": """package android.os;
import java.util.HashMap;
import java.util.Map;
public class SystemProperties {
    public static final Map<String, String> PROPS = new HashMap<>();
    public static boolean getBoolean(String key, boolean def) {
        if ("ro.sagit.game.enabled".equals(key)) return Boolean.getBoolean("sagit");
        return def;
    }
    public static String get(String key, String def) {
        return PROPS.getOrDefault(key, def);
    }
    public static void set(String key, String val) {
        PROPS.put(key, val);
    }
}
""",
    "android/os/UserHandle.java": """package android.os;
public class UserHandle {
    public static boolean isApp(int uid) {
        int appId = uid % 100000;
        return appId >= 10000 && appId <= 19999;
    }
}
""",
    "android/util/Slog.java": """package android.util;
public class Slog {
    public static void w(String tag, String msg, Throwable t) { throw new AssertionError(msg, t); }
}
""",
    "com/android/internal/util/MemInfoReader.java": """package com.android.internal.util;
import android.os.Debug;
public final class MemInfoReader {
    public static long totalKb = 5_832_704L;
    public static long availKb = 1_200_000L;
    public static long swapTotalKb = 2_097_152L;
    public static long swapFreeKb = 524_288L;
    private final long[] mInfo = new long[Debug.MEMINFO_COUNT];
    public void readMemInfo() {
        mInfo[Debug.MEMINFO_TOTAL] = totalKb;
        mInfo[Debug.MEMINFO_AVAILABLE] = availKb;
        mInfo[Debug.MEMINFO_SWAP_TOTAL] = swapTotalKb;
        mInfo[Debug.MEMINFO_SWAP_FREE] = swapFreeKb;
    }
    public long[] getRawInfo() { return mInfo; }
}
""",
    "com/android/server/am/PackageList.java": """package com.android.server.am;
import java.util.Set;
class PackageList {
    private final Set<String> mPkgs;
    PackageList(Set<String> pkgs) { mPkgs = pkgs; }
    boolean containsKey(Object key) { return mPkgs.contains(key); }
}
""",
    "com/android/server/am/ProcessRecord.java": """package com.android.server.am;
import android.app.ActivityManager;
import android.content.pm.ApplicationInfo;
import java.util.Set;
class ProcessRecord {
    public final int uid;
    volatile ApplicationInfo info;
    int pid;
    boolean killed, killedByAm, frozen = true, persistent, interesting;
    int setAdj = 950, curAdj = 950;
    int setProcState = ActivityManager.PROCESS_STATE_CACHED_EMPTY;
    PackageList pkgs;
    ProcessRecord(int pid, int uid, String pkg) {
        this.pid = pid;
        this.uid = uid;
        this.info = new ApplicationInfo();
        this.info.packageName = pkg;
        this.pkgs = new PackageList(Set.of(pkg));
    }
    public int getPid() { return pid; }
    public boolean isKilled() { return killed; }
    public boolean isKilledByAm() { return killedByAm; }
    public boolean isFrozen() { return frozen; }
    boolean isPersistent() { return persistent; }
    PackageList getPkgList() { return pkgs; }
    public int getSetAdj() { return setAdj; }
    public int getCurAdj() { return curAdj; }
    public int getSetProcState() { return setProcState; }
    public boolean isInterestingToUserLocked() { return interesting; }
}
""",
    "com/android/server/am/ProcessList.java": """package com.android.server.am;
import java.util.ArrayList;
class ProcessList {
    final ArrayList<ProcessRecord> lru = new ArrayList<>();
    ArrayList<ProcessRecord> getLruProcessesLSP() { return lru; }
}
""",
    "com/android/server/am/ActivityManagerService.java": """package com.android.server.am;
class ActivityManagerService {
    final Object mGlobalLock = new Object();
    final Object mProcLock = new Object();
    final ProcessList mProcessList = new ProcessList();
}
""",
}

JAVA_TEST = r"""package com.android.server.am;

import android.os.SystemClock;
import android.os.SystemProperties;
import com.android.internal.util.MemInfoReader;

public class SagitBgReclaimPolicyTest {
    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    static ProcessRecord proc(int pid, int uid, String pkg) {
        return new ProcessRecord(pid, uid, pkg);
    }

    public static void main(String[] args) {
        boolean enabled = Boolean.getBoolean("sagit");
        SagitBgReclaimPolicy policy = new SagitBgReclaimPolicy();
        ActivityManagerService am = new ActivityManagerService();

        // Populate ineligible processes first (must all be skipped).
        ProcessRecord pWechat = proc(100, 10010, "com.tencent.mm");
        ProcessRecord pQq = proc(101, 10011, "com.tencent.mobileqq");
        ProcessRecord pSys = proc(102, 10012, "com.sys.app");
        pSys.info.systemApp = true;
        ProcessRecord pUpdSys = proc(103, 10013, "com.sys.upd");
        pUpdSys.info.updatedSystemApp = true;
        ProcessRecord pPersist = proc(104, 10014, "com.pers.app");
        pPersist.persistent = true;
        ProcessRecord pUnfrozen = proc(105, 10015, "com.unfrozen.app");
        pUnfrozen.frozen = false;
        ProcessRecord pFg = proc(106, 10016, "com.fg.app");
        pFg.curAdj = 0;
        ProcessRecord pInteresting = proc(107, 10017, "com.vis.app");
        pInteresting.interesting = true;
        ProcessRecord pNonAppUid = proc(108, 1000, "com.system.uid");
        ProcessRecord pState = proc(109, 10019, "com.svc.app");
        pState.setProcState = 10;

        // Eligible oldest frozen cached user apps.
        ProcessRecord e0 = proc(200, 10100, "com.user.app0");
        ProcessRecord e0b = proc(201, 10100, "com.user.app0"); // same UID as e0 -> deduped
        ProcessRecord e1 = proc(202, 10101, "com.user.app1");
        ProcessRecord e2 = proc(203, 10102, "com.user.app2");
        ProcessRecord e3 = proc(204, 10103, "com.user.app3");

        for (ProcessRecord r : new ProcessRecord[]{
                pWechat, pQq, pSys, pUpdSys, pPersist, pUnfrozen, pFg, pInteresting,
                pNonAppUid, pState, e0, e0b, e1, e2, e3}) {
            am.mProcessList.lru.add(r);
        }

        if (!enabled) {
            policy.maybeReclaimFrozen(am, am.mProcLock);
            check(SystemProperties.PROPS.isEmpty(), "must be no-op when ro.sagit.game.enabled=false");
            return;
        }

        // Game Mode active lease skips background reclaim.
        SystemClock.now = 100_000L;
        SystemProperties.PROPS.put(SagitBgReclaimPolicy.GAME_RECLAIM_PROP, "120000:10200:10010:10011");
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "game active");

        // Expired game lease allows reclaim, but swap/memory guards must still pass.
        SystemProperties.PROPS.put(SagitBgReclaimPolicy.GAME_RECLAIM_PROP, "99999:10200:10010:10011");
        MemInfoReader.swapTotalKb = 0;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "swap off");

        MemInfoReader.swapTotalKb = 2_097_152L;
        MemInfoReader.swapFreeKb = 255L * 1024L;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "low swap");

        MemInfoReader.swapFreeKb = 256L * 1024L;
        MemInfoReader.availKb = 1800L * 1024L;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "high avail");

        // Trigger reclaim #1: picks e0 (200:10100) and e1 (202:10101), skipping e0b duplicate UID.
        MemInfoReader.availKb = 1799L * 1024L;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check("bg:110000:200:10100:202:10101".equals(
                SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP)),
                "unexpected batch 1: " + SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP));

        // Global cooldown (< 20s) blocks immediate re-trigger.
        SystemClock.now = 119_999L;
        SystemProperties.PROPS.remove(SagitBgReclaimPolicy.COMPACT_PROP);
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "global cooldown");

        // At +20s, e0/e0b/e1 are still in 120s per-PID/per-UID cooldown -> picks e2 and e3.
        SystemClock.now = 120_000L;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check("bg:130000:203:10102:204:10103".equals(
                SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP)),
                "unexpected batch 2: " + SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP));

        // At +119.999s after batch 1, e0/e1 (and PID reuse 200 with new UID 10199) still cool down.
        am.mProcessList.lru.clear();
        am.mProcessList.lru.add(proc(200, 10199, "com.pid.reuse"));
        am.mProcessList.lru.add(proc(299, 10100, "com.uid.reuse"));
        SystemClock.now = 219_999L;
        SystemProperties.PROPS.remove(SagitBgReclaimPolicy.COMPACT_PROP);
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check(!SystemProperties.PROPS.containsKey(SagitBgReclaimPolicy.COMPACT_PROP), "target cooldown");

        // At +120s (t=220000), cooldown expires; single candidate formats with :0:0.
        am.mProcessList.lru.clear();
        am.mProcessList.lru.add(e0);
        SystemClock.now = 220_000L;
        policy.maybeReclaimFrozen(am, am.mProcLock);
        check("bg:230000:200:10100:0:0".equals(
                SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP)),
                "unexpected single batch: " + SystemProperties.PROPS.get(SagitBgReclaimPolicy.COMPACT_PROP));
    }
}
"""


def main() -> None:
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file")
    with tempfile.TemporaryDirectory(prefix="sagit-bg-standalone-") as td:
        tree = Path(td)
        for rel, ref in (
            ("frameworks/base", "android_frameworks_base"),
            ("system/memory/lmkd", "android_system_memory_lmkd"),
            ("system/core", "android_system_core"),
        ):
            dst = tree / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(REF / ref, dst, symlinks=True)
            subprocess.run(["git", "update-index", "-q", "--refresh"], cwd=dst, env=env, check=False)

        for patch in (
            ROOT / "patches/phase4-platform/0004-framework-game-management.patch",
            ROOT / "patches/phase5-tuned/0108-preserve-active-game-on-profile-stop.patch",
            ROOT / "patches/phase5-tuned/0128-framework-chinese-mainstream-games.patch",
            ROOT / "patches/phase5-tuned/0135-framework-frozen-zram-reclaim.patch",
        ):
            subprocess.run(["git", "apply", "--index", "--whitespace=error-all", patch],
                           cwd=tree / "frameworks/base", env=env, check=True)
        for patch in (
            ROOT / "patches/phase4-platform/0003-lmkd-game-cache.patch",
            ROOT / "patches/phase5-tuned/0136-lmkd-frozen-zram-reclaim.patch",
        ):
            subprocess.run(["git", "apply", "--index", "--whitespace=error-all", patch],
                           cwd=tree / "system/memory/lmkd", env=env, check=True)
        check(tree)


if __name__ == "__main__":
    main()
