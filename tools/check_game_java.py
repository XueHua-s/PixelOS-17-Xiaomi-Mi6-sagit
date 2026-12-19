"""Exercise the patched game policy with a deterministic clock and in-memory Android services."""
from pathlib import Path
import re
import subprocess
import tempfile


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
          "renderer priority, cache exclusions, job deferral, expiry and Chinese game catalog.",
          flush=True)


def check_game_packages(services: Path) -> None:
    """Compile and exercise SagitGamePackages.java directly against positive & exclusion matrices."""
    game = (services / "app/GameManagerService.java").read_text()
    if game.count("SagitGamePackages.isRecognizedGame(") < 3:
        raise ValueError("GameManagerService must route all 3 game checks through SagitGamePackages")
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
        (srv_pkg / "SagitGamePackagesTest.java").write_text(
            "package com.android.server.app;\n"
            "import android.content.pm.ApplicationInfo;\n"
            "public class SagitGamePackagesTest {\n"
            "  static ApplicationInfo app(String pkg, int cat, int flags) {\n"
            "    ApplicationInfo i = new ApplicationInfo();\n"
            "    i.packageName = pkg; i.category = cat; i.flags = flags; return i;\n"
            "  }\n"
            "  static void check(boolean cond, String msg) { if (!cond) throw new AssertionError(msg); }\n"
            "  public static void main(String[] args) {\n"
            "    check(!SagitGamePackages.isRecognizedGame(null, true), \"null\");\n"
            "    check(SagitGamePackages.isRecognizedGame(app(\"x.y\", ApplicationInfo.CATEGORY_GAME, 0), false), \"cat\");\n"
            "    ApplicationInfo legacy = app(\"com.indie.legacy\", -1, ApplicationInfo.FLAG_IS_GAME);\n"
            "    check(!SagitGamePackages.isRecognizedGame(legacy, false), \"legacy off\");\n"
            "    check(SagitGamePackages.isRecognizedGame(legacy, true), \"legacy on\");\n"
            "    String[] games = {\n"
            "      \"com.tencent.tmgp.sgame\", \"com.tencent.tmgp.sgamece\", \"com.tencent.tmgp.pubgmhd\",\n"
            "      \"com.tencent.tmgp.dfm\", \"com.tencent.tmgp.dnf\", \"com.tencent.tmgp.arknights\",\n"
            "      \"com.tencent.jkchess\", \"com.tencent.lolm\", \"com.tencent.mf.uam\", \"com.tencent.KiHan\",\n"
            "      \"com.tencent.letsgo\", \"com.qqgame.hlddz\",\n"
            "      \"com.miHoYo.Yuanshen\", \"com.miHoYo.Yuanshen.bilibili\", \"com.miHoYo.ys.bilibili\",\n"
            "      \"com.miHoYo.hkrpg\", \"com.miHoYo.Nap\", \"com.miHoYo.bh3.uc\", \"com.miHoYo.cloudgames.ys\",\n"
            "      \"com.HoYoverse.hkrpgoversea\",\n"
            "      \"com.netease.party\", \"com.netease.party.huawei\", \"com.netease.dwrg.mi\",\n"
            "      \"com.netease.onmyoji\", \"com.netease.l22\", \"com.netease.nshm\", \"com.netease.yyslscn\",\n"
            "      \"com.netease.x19.nearme.gamecenter\", \"com.netease.sky\",\n"
            "      \"com.kurogame.mingchao\", \"com.kurogame.mingchao.bilibili\", \"com.hypergryph.arknights\",\n"
            "      \"com.papegames.lysk.cn\", \"com.bilibili.azurlane\", \"com.shenlan.m.reverse1999\",\n"
            "      \"com.sofunny.sausage\", \"com.xd.xdt\", \"com.chillyroom.dungeonshooter\",\n"
            "      \"com.supercell.brawlstars\", \"com.m4399.somegame\"\n"
            "    };\n"
            "    for (String pkg : games) {\n"
            "      ApplicationInfo info = app(pkg, -1, 0);\n"
            "      check(!SagitGamePackages.isRecognizedGame(info, false), \"off \" + pkg);\n"
            "      check(SagitGamePackages.isRecognizedGame(info, true), \"on \" + pkg);\n"
            "      ApplicationInfo sys = app(pkg, -1, ApplicationInfo.FLAG_SYSTEM);\n"
            "      check(!SagitGamePackages.isRecognizedGame(sys, true), \"sys \" + pkg);\n"
            "    }\n"
            "    String[] nonGames = {\n"
            "      \"com.tencent.mm\", \"com.tencent.mobileqq\", \"com.tencent.android.qqdownloader\",\n"
            "      \"com.tencent.gamehelper.smoba\", \"com.tencent.qqmusic\", \"com.tencent.qqlive\",\n"
            "      \"com.netease.cloudmusic\", \"com.netease.gl\", \"com.netease.mail\", \"com.netease.dict\",\n"
            "      \"com.mihoyo.hyperion\", \"com.HoYoverse.HoYoLAB\", \"com.kurogame.kjq\",\n"
            "      \"com.hypergryph.skland\", \"com.m4399.gamecenter\", \"tv.danmaku.bili\",\n"
            "      \"com.bilibili.comic\", \"com.taptap\", \"com.android.settings\"\n"
            "    };\n"
            "    for (String pkg : nonGames) {\n"
            "      check(!SagitGamePackages.isRecognizedGame(app(pkg, -1, 0), true), \"exclude \" + pkg);\n"
            "    }\n"
            "  }\n"
            "}\n"
        )
        subprocess.run(["javac", "--release", "17", "-proc:none",
                        str(app_pkg / "ApplicationInfo.java"),
                        str(srv_pkg / "SagitGamePackages.java"),
                        str(srv_pkg / "SagitGamePackagesTest.java")],
                       cwd=root, check=True, timeout=30)
        subprocess.run(["java", "-cp", str(root), "com.android.server.app.SagitGamePackagesTest"],
                       cwd=root, check=True, timeout=15)
