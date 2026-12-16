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
    print("Framework game policy passed for TOP changes, modes, Wi-Fi, quiet alerts, "
          "renderer priority, cache exclusions, job deferral and expiry.", flush=True)
