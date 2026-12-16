// Host-only fixtures. check_game_java.py inserts the patched methods in a temporary copy.
import java.util.*;

class GamePolicyTest {
    static final String TAG = "test", LEASE = "sys.sagit.game.lease";
    static final String RECLAIM = "sys.sagit.game.reclaim", COMPACT = "sys.sagit.game.compact";
    static final int USER = 10, GAME = 1010007, CHAT = 1010008, QQ = 1010009;
    static final int CANCEL_GAME_LOADING_MODE = 5, SCHED_GROUP_TOP_APP = 3;
    static final String PROPERTY_DEBUG_GFX_GAME_DEFAULT_FRAME_RATE_DISABLED = "fps";
    static long now = 100000;
    static int mode = 2, dnd, state = 2;
    static boolean interactive = true, locked, shared;
    static final Map<String, String> props = new HashMap<>();
    static void check(boolean value, String reason) {
        if (!value) throw new AssertionError(reason);
    }

    @interface GameMode {}
    static class GameManager {
        // INSERT MODES
    }
    static class GamePackageConfiguration {
        final Object mModeConfigLock = new Object();
        final Map<Integer, Object> mModeConfigs = new HashMap<>();
        boolean mBatteryModeOverridden, mPerfModeOverridden;
        // INSERT CONFIG
    }
    static class SystemProperties {
        static boolean getBoolean(String key, boolean fallback) {
            return key.equals("ro.sagit.game.enabled") ? Boolean.getBoolean("sagit") : fallback;
        }
        static void set(String key, String value) { props.put(key, value); }
    }
    static class SystemClock { static long elapsedRealtime() { return now; } }
    static class UserHandle {
        static int getUserId(int uid) { return uid / 100000; }
        static boolean isApp(int uid) { return uid % 100000 >= 10000 && uid % 100000 < 20000; }
    }
    static class Slog {
        static void w(String tag, String msg, Throwable cause) { throw new AssertionError(msg, cause); }
        static void v(String tag, String msg) {}
        static void i(String tag, String msg) {}
    }
    static class ActivityManager {
        static final int PROCESS_STATE_TOP = 2, PROCESS_STATE_CACHED_ACTIVITY = 16;
        static final int PROCESS_STATE_CACHED_EMPTY = 19;
        static int getCurrentUser() { return USER; }
        static class MemoryInfo { long availMem, threshold; }
    }
    static class Looper { static Looper getMainLooper() { return new Looper(); } }
    static class Handler {
        Runnable delayed;
        long delay, loading;
        Handler(Looper looper) {}
        void post(Runnable r) { r.run(); }
        void postDelayed(Runnable r, long ms) { delayed = r; delay = ms; }
        void removeCallbacks(Runnable r) { if (r == delayed) delayed = null; }
        void removeMessages(int what) { loading = 0; }
        void sendEmptyMessageDelayed(int what, long ms) { loading = now + ms; }
    }

    static class Notification {
        static final String CATEGORY_CALL = "call", CATEGORY_ALARM = "alarm", CATEGORY_SYSTEM = "sys";
        String category;
        Object fullScreenIntent;
        boolean foreground;
        boolean isForegroundService() { return foreground; }
    }
    static class Settings {
        static class Secure {
            static int getIntForUser(Object resolver, String key, int fallback, int user) {
                check(key.equals("sagit_game_dnd") && user == USER && fallback == 0, "DND scope");
                return dnd;
            }
        }
    }
    record WorkSource(int uid) {}
    static class WifiManager {
        static final int WIFI_MODE_FULL_LOW_LATENCY = 4;
        static int owner = -1;
        boolean isWifiEnabled() { return true; }
        WifiLock createWifiLock(int type, String tag) {
            check(type == WIFI_MODE_FULL_LOW_LATENCY, "Wi-Fi lock type");
            return new WifiLock();
        }
        static class WifiLock {
            WorkSource source;
            void setReferenceCounted(boolean enabled) { check(!enabled, "non-counted lock"); }
            void setWorkSource(WorkSource value) { source = value; }
            void acquire() { check(owner == -1, "double acquire"); owner = source.uid(); }
            boolean isHeld() { return owner != -1; }
            void release() { owner = -1; }
        }
    }
    static class PowerManager { boolean isInteractive() { return interactive; } }
    static class KeyguardManager { boolean isDeviceLocked() { return locked; } }
    static class Context {
        Object getContentResolver() { return this; }
        <T> T getSystemService(Class<T> type) {
            return type.cast(type == WifiManager.class ? new WifiManager()
                    : type == PowerManager.class ? new PowerManager() : new KeyguardManager());
        }
    }
    enum Mode { GAME, GAME_LOADING }
    static class Power {
        final Set<Mode> on = EnumSet.noneOf(Mode.class);
        void setPowerMode(Mode which, boolean enabled) {
            if (enabled) on.add(which); else on.remove(which);
        }
    }
    static class NameNotFoundException extends Exception {}
    static class Packages {
        String[] getPackagesForUid(int uid) {
            if (shared) return new String[]{"game", "other"};
            return new String[]{uid == GAME ? "game" : "other"};
        }
        int getPackageUidAsUser(String pkg, int user) throws NameNotFoundException {
            check(user == USER, "package user");
            if (pkg.equals("com.tencent.mm")) return CHAT;
            if (pkg.equals("com.tencent.mobileqq")) return QQ;
            throw new NameNotFoundException();
        }
    }
    abstract class UidObserver {
        public abstract void onUidGone(int uid, boolean disabled);
        public abstract void onUidStateChanged(int uid, int state, long seq, int capability);
    }
    final Object mUidObserverLock = new Object();
    final Set<Integer> mGameForegroundUids = new HashSet<>(), mNonGameForegroundUids = new HashSet<>();
    final Packages mPackageManager = new Packages();
    final Handler mHandler = new Handler(null);
    final Power mPowerManagerInternal = new Power();
    final Context mContext = new Context();
    final SystemProperties mSysProps = new SystemProperties();
    float getGameDefaultFrameRate(boolean enabled) { return 60; }
    void setGameDefaultFrameRateOverride(int uid, float fps) {}
    boolean isPackageGame(String pkg, int user) { return pkg.equals("game"); }
    int getGameModeFromSettingsUnchecked(String pkg, int user) { return mode; }
    GamePackageConfiguration getConfig(String pkg, int user) { return null; }
    // INSERT SERVICE

    static class JobInfo { static final int BIAS_FOREGROUND_SERVICE = 30; }
    static class JobParameters {
        static final int STOP_REASON_DEVICE_STATE = 1, INTERNAL_STOP_REASON_CONSTRAINTS_NOT_SATISFIED = 2;
    }
    static class JobScheduler { static final int PENDING_JOB_REASON_DEVICE_STATE = 3; }
    static class IndentingPrintWriter { void println(String text) {} }
    record JobStatus(String getSourcePackageName, String getClassName, int getSourceUserId,
                     boolean isRequestedExpeditedJob, boolean isUserInitiated) {
        JobStatus getJob() { return this; }
        JobStatus getServiceComponent() { return this; }
    }
    static class JobSchedulerService {
        boolean active;
        void onRestrictionStateChanged(JobRestriction r, boolean active) { this.active = active; }
    }
    abstract static class JobRestriction {
        final JobSchedulerService mService;
        JobRestriction(JobSchedulerService service, int stop, int pending, int reason) { mService = service; }
        public abstract boolean isJobRestricted(JobStatus job, int bias);
        public abstract void dumpConstants(IndentingPrintWriter out);
    }
    // INSERT JOB
    static class JobSchedulerInternal {
        final SagitGameRestriction mSagitGameRestriction = new SagitGameRestriction(new JobSchedulerService());
        // INSERT PUBLISH
    }

    static class ApplicationExitInfo { static final int REASON_OTHER = 1, SUBREASON_TRIM_EMPTY = 2; }
    static class ProcessRecord {
        final int uid;
        final String pkg;
        final ProcessRecord info = this;
        boolean killed;
        ProcessRecord(int uid, String pkg) { this.uid = uid; this.pkg = pkg; }
        int getPid() { return uid + 100; }
        boolean isKilled() { return killed; }
        boolean isKilledByAm() { return killed; }
        boolean isFrozen() { return true; }
        boolean isSystemApp() { return pkg.equals("system"); }
        boolean isPersistent() { return false; }
        boolean useFifoUiScheduling() { return false; }
        boolean isInterestingToUserLocked() { return pkg.equals("visible"); }
        int getSetAdj() { return 970; }
        int getCurAdj() { return pkg.equals("promoted") ? 100 : 970; }
        int getSetProcState() { return 19; }
        int getRenderThreadTid() { return 123; }
        int getCurrentSchedulingGroup() { return SCHED_GROUP_TOP_APP; }
        Map<String, String> getPkgList() { return Map.of(pkg, pkg); }
        void killLocked(String why, int reason, int subreason, boolean report) { killed = true; }
    }
    static final ArrayList<ProcessRecord> lru = new ArrayList<>();
    static class Processes {
        ArrayList<ProcessRecord> getLruProcessesLSP() { return lru; }
        void getMemoryInfo(ActivityManager.MemoryInfo out) { out.availMem = 128L << 20; }
    }
    static final int THREAD_PRIORITY_TOP_APP_BOOST = -10;
    static class Process {
        static final int SCHED_OTHER = 0;
        static int priority = -4;
        static int getThreadPriority(int tid) { return priority; }
        static int getThreadScheduler(int tid) { return SCHED_OTHER; }
    }
    static boolean isThreadInProcess(int pid, int tid) { return pid == GAME + 100 && tid == 123; }
    static void setThreadPriority(int tid, int priority) {
        check(tid == 123, "wrong render thread");
        Process.priority = priority;
    }
    interface CachePolicy { void updateSagitGame(int uid, int mode, int chat, int qq, long until, boolean entering); }
    static class ActivityManagerInternal implements CachePolicy {
        final Object mGlobalLock = new Object(), mProcLock = new Object();
        final Processes mProcessList = new Processes();
        int getUidProcessState(int uid) { return state; }
        // INSERT RECLAIM
    }
    static final ActivityManagerInternal am = new ActivityManagerInternal();
    static final JobSchedulerInternal scheduler = new JobSchedulerInternal();
    static class LocalServices {
        static <T> T getService(Class<T> type) {
            return type.cast(type == ActivityManagerInternal.class ? am : scheduler);
        }
    }

    private static void testJobs(SagitGameRestriction jobs) {
        String gms = "com.google.android.gms";
        JobStatus update = new JobStatus(gms, "gms.ModuleUpdateService", USER, false, false);
        check(jobs.isJobRestricted(update, 0), "GMS update");
        check(jobs.isJobRestricted(new JobStatus("com.android.vending", "play.AutoUpdate",
                USER, false, false), 0), "Play update");
        check(jobs.isJobRestricted(new JobStatus("android", "art.BackgroundDexoptJobService",
                0, false, false), 0), "background dexopt");
        check(!jobs.isJobRestricted(update, JobInfo.BIAS_FOREGROUND_SERVICE), "foreground job");
        for (JobStatus allowed : List.of(
                new JobStatus(gms, "gms.FcmDelivery", USER, false, false),
                new JobStatus(gms, "gms.ModuleUpdateService", USER, false, true),
                new JobStatus(gms, "gms.ModuleUpdateService", USER, true, false),
                new JobStatus(gms, "gms.ModuleUpdateService", 0, false, false),
                new JobStatus("other", "play.AutoUpdate", USER, false, false))) {
            check(!jobs.isJobRestricted(allowed, 0), "wrong deferred job " + allowed);
        }
    }

    private void checkStopped() {
        check("0:0".equals(props.get(LEASE)) && "".equals(props.get(RECLAIM)), "stale properties");
        check(mSagitUid == -1 && mHandler.delayed == null && mHandler.loading == 0, "timer leak");
        check(WifiManager.owner == -1 && mPowerManagerInternal.on.isEmpty(), "lock or power leak");
        check(!suppressSagitAlert(new Notification(), CHAT), "quiet after exit");
        check(!scheduler.mSagitGameRestriction.mService.active && am.mGameRenderProcess == null,
                "AMS/Job leak");
    }

    private void exercise() {
        var observer = new MyUidObserver();
        var config = new GamePackageConfiguration();
        check(SAGIT == Boolean.getBoolean("sagit"), "device flag");
        for (int choice : new int[]{2, 3}) {
            check(getNewGameMode(choice, null) == (SAGIT ? choice : 1), "saved mode reset");
            for (int[] options : List.of(config.getAvailableGameModes(),
                    getAvailableGameModesUnchecked("game", USER))) {
                check(Arrays.stream(options).anyMatch(x -> x == choice) == SAGIT, "mode visibility");
            }
        }
        if (!SAGIT) {
            observer.onUidStateChanged(GAME, state, 1, 0);
            check(props.isEmpty() && mHandler.delayed == null && WifiManager.owner == -1, "disabled");
            return;
        }

        // Put protected processes first. Either killing or queuing one changes the expected PIDs.
        for (int uid : new int[]{GAME, CHAT, QQ, 10001}) lru.add(new ProcessRecord(uid, "other"));
        for (String pkg : List.of("com.tencent.mm", "com.tencent.mobileqq", "visible",
                "promoted", "system")) lru.add(new ProcessRecord(GAME + lru.size(), pkg));
        int first = lru.size();
        for (int i = 0; i < 5; i++) lru.add(new ProcessRecord(GAME + 20 + i, "idle"));
        observer.onUidStateChanged(GAME, state, 1, 0);
        check("2:130000".equals(props.get(LEASE)), "performance lease");
        check(("130000:" + GAME + ":" + CHAT + ":" + QQ).equals(props.get(RECLAIM)), "protected UIDs");
        check(Process.priority == -5 && WifiManager.owner == GAME, "renderer and Wi-Fi");
        check(mPowerManagerInternal.on.size() == 2 && mHandler.loading == now + 4000, "loading pulse");
        check(mHandler.delay == 10000 && mHandler.delayed != null, "refresh interval");
        for (int i = 0; i < lru.size(); i++) {
            check(lru.get(i).killed == (i == first || i == first + 1), "bad cached kill " + i);
        }
        ProcessRecord a = lru.get(first + 2), b = lru.get(first + 3);
        check(("130000:" + a.getPid() + ":" + a.uid + ":" + b.getPid() + ":" + b.uid)
                .equals(props.get(COMPACT)), "wrong compaction candidates");
        var jobs = scheduler.mSagitGameRestriction;
        testJobs(jobs);
        Notification note = new Notification();
        check(!suppressSagitAlert(note, CHAT), "DND default");
        now += 10000;
        mode = 3;
        dnd = 1;
        mHandler.delayed.run();
        check("3:140000".equals(props.get(LEASE)) && WifiManager.owner == -1, "battery renewal");
        check(mHandler.loading == 104000 && Process.priority == -4, "renewal restarted boost");
        check(suppressSagitAlert(note, CHAT), "DND opted in");
        check(!suppressSagitAlert(note, 10001) && !suppressSagitAlert(note, 1000), "DND user");
        for (String exempt : List.of("call", "alarm", "sys", "emergency")) {
            note.category = exempt;
            check(!suppressSagitAlert(note, CHAT), "muted " + exempt);
        }
        note.category = null;
        note.foreground = true;
        check(!suppressSagitAlert(note, CHAT), "muted foreground service");
        note.foreground = false;
        note.fullScreenIntent = new Object();
        check(!suppressSagitAlert(note, CHAT), "muted full-screen intent");
        now = 140000;
        check(!suppressSagitAlert(new Notification(), CHAT), "quiet expiry");
        jobs.mHandler.delayed.run();
        check(!jobs.mService.active, "job expiry");
        jobs.publish(USER, now + 30001);
        check(!jobs.mService.active, "excessive job lease");
        mode = 4;
        scheduleSagitGame();
        check("1:170000".equals(props.get(LEASE)) && WifiManager.owner == GAME, "balanced fallback");
        observer.onUidStateChanged(CHAT, 2, 2, 0);
        checkStopped();
        observer.onUidGone(CHAT, false);
        check(mSagitUid == GAME && !lru.get(first + 2).killed, "reentry cooldown");
        observer.onUidGone(GAME, false);
        checkStopped();
        mode = 1;
        observer.onUidStateChanged(GAME, 2, 3, 0);
        check(mSagitUid == GAME, "balanced entry");
        Runnable pending = mHandler.delayed;
        stopSagitGameForUser(USER + 1);
        check(mSagitUid == GAME && mHandler.delayed == pending && pending != null,
                "background profile stop interrupted game");
        stopSagitGameForUser(USER);
        checkStopped();
        scheduleSagitGame();
        check(mSagitUid == GAME, "owner reentry");
        for (int gate = 0; gate < 4; gate++) {
            interactive = gate != 0;
            locked = gate == 1;
            shared = gate == 2;
            state = gate == 3 ? 12 : 2;
            scheduleSagitGame();
            checkStopped();
            interactive = true;
            locked = shared = false;
            state = 2;
            scheduleSagitGame();
            check(mSagitUid == GAME, "gate failed to reopen " + gate);
        }
        observer.onUidStateChanged(GAME, 12, 4, 0);
        checkStopped();
        mode = 2;
        observer.onUidStateChanged(GAME, 2, 5, 0);
        check(Process.priority == -5, "renderer not boosted on reentry");
        Process.priority = -7; // An independent owner took over while the game was running.
        observer.onUidGone(GAME, false);
        check(Process.priority == -7, "restored over a newer render priority");
        checkStopped();
    }

    public static void main(String[] args) { new GamePolicyTest().exercise(); }
}
