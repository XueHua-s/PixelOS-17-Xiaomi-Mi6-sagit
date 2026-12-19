#!/usr/bin/env python3
"""Exercise the patched game policy with a deterministic clock and in-memory Android services."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def block(text, signature):
    """Take one complete Java declaration from the platform's four-space layout."""
    match = re.search(r"^( *)" + re.escape(signature), text, re.M)
    if match is None:
        raise ValueError(f"Missing platform declaration: {signature}")
    end = text.index("\n" + match[1] + "}", match.end())
    return text[match.start():end + len(match[1]) + 2]


def check(tree):
    base = Path(tree) / "frameworks/base"
    services = base / "services/core/java/com/android/server"
    game = (services / "app/GameManagerService.java").read_text()
    if "mHandler.post(() -> stopSagitGameForUser(userId))" not in block(
            game, "void onUserStopping(TargetUser user)"):
        raise ValueError("Missing user-specific game cleanup on the handler")
    am = (services / "am/ActivityManagerService.java").read_text()
    jobs = base / "apex/jobscheduler/service/java/com/android/server/job"
    restriction = (jobs / "restrictions/SagitGameRestriction.java").read_text()
    scheduler = (jobs / "JobSchedulerService.java").read_text()
    api = (base / "core/java/android/app/GameManager.java").read_text()
    # Use the real mode numbers so that a framework/HAL wire format mismatch fails here.
    constants = re.findall(r"public static final int GAME_MODE_\w+ = \d+;", api)
    fragments = {
        "MODES": "\n".join(constants),
        "CONFIG": block(game, "private int getAvailableGameModesBitfield(") + "\n"
                  + block(game, "public @GameMode int[] getAvailableGameModes()"),
        "SERVICE": "\n".join([
            block(game, "private static int modeToBitmask("),
            block(game, "private boolean bitFieldContainsModeBitmask("),
            block(game, "private int getNewGameMode("),
            block(game, "private @GameMode int[] getAvailableGameModesUnchecked("),
            game[game.index("    private static final boolean SAGIT ="):
                 game.index("    private void startSagitObserver(")],
            game[game.index("    public static boolean suppressSagitAlert("):
                 game.index("    final class MyUidObserver extends")],
            block(game, "final class MyUidObserver extends"),
        ]),
        "RECLAIM": am[am.index("        private ProcessRecord mGameRenderProcess;"):
                      am.index("        public void updateSagitGame(")]
                   + block(am, "public void updateSagitGame("),
        "JOB": "static " + block(restriction, "public final class SagitGameRestriction "),
        "PUBLISH": block(scheduler, "public void setSagitGame("),
    }
    harness = (Path(__file__).parent / "game_java/GamePolicyTest.java").read_text()
    for key, source in fragments.items():
        # Only shorten framework type references to the nested host doubles.
        code = re.sub(r"\b(?:android\.(?:net\.wifi|app|os|provider)|com\.android\.server\.job)\."
                      r"(?=[A-Z])", "", source)
        if not code.strip() or harness.count("// INSERT " + key) != 1:
            raise ValueError(f"Missing game test input: {key}")
        harness = harness.replace("// INSERT " + key, code)
    with tempfile.TemporaryDirectory(prefix="sagit-game-") as tmp:
        src = Path(tmp) / "GamePolicyTest.java"
        src.write_text(harness)
        subprocess.run(["javac", "--release", "17", "-proc:none", src.name],
                       cwd=tmp, check=True, timeout=30)
        for enabled in ("false", "true"):
            subprocess.run(["java", "-cp", tmp, "-Dsagit=" + enabled, "GamePolicyTest"],
                           cwd=tmp, check=True, timeout=15)
    check_game_packages(services)
    print("Framework game policy passed for TOP changes, modes, Wi-Fi, quiet alerts, "
          "renderer priority, cache exclusions, job deferral, expiry, Chinese game catalog "
          "and custom game packages.", flush=True)


def check_game_packages(services: Path) -> None:
    """Compile and exercise SagitGamePackages.java against catalog, exclusion, and custom lists."""
    game = (services / "app/GameManagerService.java").read_text()
    if game.count("SagitGamePackages.isRecognizedGame(") < 3:
        raise ValueError("GameManagerService must route all 3 game checks through SagitGamePackages")
    for token in (
        "SagitGamePackages.CUSTOM_PACKAGES_SETTING",
        "reloadSagitCustomPackages(",
        "syncSagitCustomPackages(",
        "SagitGamePackages.setCustomPackages(raw)",
    ):
        if token not in game:
            raise ValueError(f"GameManagerService missing custom package hook: {token}")
    if game.count("syncSagitCustomPackages(userId);") < 3:
        raise ValueError("GameManagerService must sync custom packages on info/set/config calls")
    info_block = block(game, "public GameModeInfo getGameModeInfo(")
    if ("if (config == null && SAGIT)" not in info_block
            or "new GamePackageConfiguration(mPackageManager, packageName, userId)" not in info_block
            or "Binder.clearCallingIdentity()" not in info_block):
        raise ValueError("getGameModeInfo must load GamePackageConfiguration fallback under clearCallingIdentity")
    catalog = (services / "app/SagitGamePackages.java").read_text()
    with tempfile.TemporaryDirectory(prefix="sagit-game-pkgs-") as tmp:
        root = Path(tmp)
        app_pkg = root / "android/content/pm"
        app_pkg.mkdir(parents=True)
        (app_pkg / "ApplicationInfo.java").write_text(
            "package android.content.pm;\n"
            "public class ApplicationInfo {\n"
            "  public static final int CATEGORY_UNDEFINED = -1;\n"
            "  public static final int CATEGORY_GAME = 0;\n"
            "  public static final int FLAG_SYSTEM = 1;\n"
            "  public static final int FLAG_PERSISTENT = 1 << 3;\n"
            "  public static final int FLAG_UPDATED_SYSTEM_APP = 1 << 7;\n"
            "  public static final int FLAG_IS_GAME = 1 << 25;\n"
            "  public String packageName;\n"
            "  public int category = CATEGORY_UNDEFINED;\n"
            "  public int flags = 0;\n"
            "}\n"
        )
        srv_pkg = root / "com/android/server/app"
        srv_pkg.mkdir(parents=True)
        (srv_pkg / "SagitGamePackages.java").write_text(catalog)
        (srv_pkg / "SagitGamePackagesTest.java").write_text(GAME_PACKAGES_TEST_JAVA)
        subprocess.run(["javac", "--release", "17", "-proc:none",
                        str(app_pkg / "ApplicationInfo.java"),
                        str(srv_pkg / "SagitGamePackages.java"),
                        str(srv_pkg / "SagitGamePackagesTest.java")],
                       cwd=root, check=True, timeout=30)
        subprocess.run(["java", "-cp", str(root), "com.android.server.app.SagitGamePackagesTest"],
                       cwd=root, check=True, timeout=15)


GAME_PACKAGES_TEST_JAVA = r"""package com.android.server.app;

import android.content.pm.ApplicationInfo;
import java.util.Set;

public class SagitGamePackagesTest {
    static ApplicationInfo app(String pkg, int cat, int flags) {
        ApplicationInfo i = new ApplicationInfo();
        i.packageName = pkg;
        i.category = cat;
        i.flags = flags;
        return i;
    }

    static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }

    public static void main(String[] args) {
        check("sagit_game_custom_packages".equals(SagitGamePackages.CUSTOM_PACKAGES_SETTING), "key");
        check(!SagitGamePackages.isRecognizedGame(null, true), "null");
        check(SagitGamePackages.isRecognizedGame(app("x.y", ApplicationInfo.CATEGORY_GAME, 0), false), "cat");
        ApplicationInfo legacy = app("com.indie.legacy", -1, ApplicationInfo.FLAG_IS_GAME);
        check(!SagitGamePackages.isRecognizedGame(legacy, false), "legacy off");
        check(SagitGamePackages.isRecognizedGame(legacy, true), "legacy on");

        String[] games = {
            "com.tencent.tmgp.sgame", "com.tencent.tmgp.sgamece", "com.tencent.tmgp.pubgmhd",
            "com.tencent.tmgp.dfm", "com.tencent.tmgp.dnf", "com.tencent.tmgp.arknights",
            "com.tencent.jkchess", "com.tencent.lolm", "com.tencent.mf.uam", "com.tencent.KiHan",
            "com.tencent.letsgo", "com.qqgame.hlddz",
            "com.miHoYo.Yuanshen", "com.miHoYo.Yuanshen.bilibili", "com.miHoYo.ys.bilibili",
            "com.miHoYo.hkrpg", "com.miHoYo.Nap", "com.miHoYo.bh3.uc", "com.miHoYo.cloudgames.ys",
            "com.HoYoverse.hkrpgoversea",
            "com.netease.party", "com.netease.party.huawei", "com.netease.dwrg.mi",
            "com.netease.onmyoji", "com.netease.l22", "com.netease.nshm", "com.netease.yyslscn",
            "com.netease.x19.nearme.gamecenter", "com.netease.sky",
            "com.kurogame.mingchao", "com.kurogame.mingchao.bilibili", "com.hypergryph.arknights",
            "com.papegames.lysk.cn", "com.bilibili.azurlane", "com.shenlan.m.reverse1999",
            "com.sofunny.sausage", "com.xd.xdt", "com.chillyroom.dungeonshooter",
            "com.supercell.brawlstars", "com.m4399.somegame"
        };
        for (String pkg : games) {
            ApplicationInfo info = app(pkg, -1, 0);
            check(!SagitGamePackages.isRecognizedGame(info, false), "off " + pkg);
            check(SagitGamePackages.isRecognizedGame(info, true), "on " + pkg);
            check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, ApplicationInfo.FLAG_SYSTEM), true), "sys " + pkg);
            check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, ApplicationInfo.FLAG_UPDATED_SYSTEM_APP), true), "upd " + pkg);
            check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, ApplicationInfo.FLAG_PERSISTENT), true), "pers " + pkg);
        }

        String[] nonGames = {
            "com.tencent.mm", "com.tencent.mobileqq", "com.tencent.android.qqdownloader",
            "com.tencent.gamehelper.smoba", "com.tencent.qqmusic", "com.tencent.qqlive",
            "com.netease.cbg", "com.netease.cloudmusic", "com.netease.gl", "com.netease.mail",
            "com.netease.dict", "com.mihoyo.hyperion", "com.HoYoverse.HoYoLAB",
            "com.kurogame.kjq", "com.hypergryph.skland", "com.m4399.gamecenter",
            "tv.danmaku.bili", "com.bilibili.comic", "com.taptap", "com.android.settings"
        };
        for (String pkg : nonGames) {
            check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, 0), true), "exclude " + pkg);
        }

        // Fail-safe parsing for empty, null, malformed, or oversized values.
        for (String bad : new String[]{null, "", ",,,", "notapkg", "com.", ".com.a", "com..a",
                "com.1bad.app", "com.bad app", "com.bad/app", "com.bad;rm", "a".repeat(260) + ".b"}) {
            check(SagitGamePackages.parseCustomPackages(bad).isEmpty(), "bad " + bad);
        }
        check(SagitGamePackages.parseCustomPackages("com.a.b,".repeat(3000)).isEmpty(), "oversized");

        // Core system, Android, launcher, telephony, Settings, SystemUI, and critical packages
        // must NEVER match even if injected into sagit_game_custom_packages.
        String[] coreProtected = {
            "android", "android.ext.services", "com.android.settings", "com.android.systemui",
            "com.android.phone", "com.android.launcher3", "com.android.vending",
            "com.google.android.gms", "com.google.android.apps.nexuslauncher",
            "org.lineageos.sagit.gamemode", "org.lineageos.trebuchet", "org.pixelos.setup",
            "com.qualcomm.qti.telephonyservice", "com.qti.ims", "com.codeaurora.ims",
            "com.tencent.mm", "com.tencent.mobileqq"
        };
        SagitGamePackages.setCustomPackages(String.join(",", coreProtected));
        check(SagitGamePackages.getCustomPackages().isEmpty(), "core packages leaked into custom set");
        for (String pkg : coreProtected) {
            check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, 0), true), "core custom " + pkg);
        }

        // Valid custom packages + mixed noise + case insensitivity + system-flag rejection.
        SagitGamePackages.setCustomPackages(
                "bad,com.android.settings, com.indie.CustomGame ,com.tencent.mm,org.demo.rhythm_2,");
        Set<String> custom = SagitGamePackages.getCustomPackages();
        check(custom.equals(Set.of("com.indie.customgame", "org.demo.rhythm_2")), "parsed set " + custom);
        boolean immutable = false;
        try {
            custom.add("com.hack.test");
        } catch (UnsupportedOperationException expected) {
            immutable = true;
        }
        check(immutable, "custom set must be immutable");
        check(!SagitGamePackages.isRecognizedGame(app("com.indie.CustomGame", -1, 0), false), "custom off");
        check(SagitGamePackages.isRecognizedGame(app("com.indie.CustomGame", -1, 0), true), "custom on");
        check(SagitGamePackages.isRecognizedGame(app("COM.INDIE.CUSTOMGAME", -1, 0), true), "custom case");
        check(SagitGamePackages.isRecognizedGame(app("org.demo.rhythm_2", -1, 0), true), "custom 2");
        check(!SagitGamePackages.isRecognizedGame(
                app("com.indie.CustomGame", -1, ApplicationInfo.FLAG_SYSTEM), true), "custom sys");
        check(!SagitGamePackages.isRecognizedGame(
                app("com.indie.CustomGame", -1, ApplicationInfo.FLAG_UPDATED_SYSTEM_APP), true), "custom upd");
        check(!SagitGamePackages.isRecognizedGame(
                app("com.indie.CustomGame", -1, ApplicationInfo.FLAG_PERSISTENT), true), "custom pers");

        // Enforce max 64 entries cap.
        StringBuilder many = new StringBuilder();
        for (int i = 0; i < 80; ++i) {
            if (i > 0) many.append(',');
            many.append("com.custom.game").append(i);
        }
        SagitGamePackages.setCustomPackages(many.toString());
        check(SagitGamePackages.getCustomPackages().size() == 64, "max 64 cap");

        // Clearing removes custom recognition.
        SagitGamePackages.setCustomPackages("");
        check(SagitGamePackages.getCustomPackages().isEmpty(), "cleared");
        check(!SagitGamePackages.isRecognizedGame(app("com.indie.CustomGame", -1, 0), true), "after clear");
    }
}
"""


def main() -> None:
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file")
    with tempfile.TemporaryDirectory(prefix="sagit-game-standalone-") as tmp:
        tree = Path(tmp)
        fwb = tree / "frameworks/base"
        fwb.parent.mkdir(parents=True)
        shutil.copytree(ROOT / "repos/ref/android_frameworks_base", fwb, symlinks=True)
        subprocess.run(["git", "update-index", "-q", "--refresh"], cwd=fwb, env=env, check=False)
        for patch in (
            ROOT / "patches/phase4-platform/0004-framework-game-management.patch",
            ROOT / "patches/phase5-tuned/0108-preserve-active-game-on-profile-stop.patch",
            ROOT / "patches/phase5-tuned/0128-framework-chinese-mainstream-games.patch",
        ):
            subprocess.run(["git", "apply", "--index", "--whitespace=error", patch],
                           cwd=fwb, env=env, check=True)
        check(tree)


if __name__ == "__main__":
    main()
