// Host UBSan test for sagit_bg_reclaim.h and lmkd.cpp background frozen reclaim worker.
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "sagit_bg_reclaim.h"
#include "sagit_game.h"

namespace {
constexpr int PROPERTY_VALUE_MAX = 92;
constexpr const char* MEMINFO_PATH = "/proc/meminfo";

int64_t g_now = 50000;
unsigned g_caller = AID_LMKD;
bool g_enabled = true;
std::string g_lease;
std::string g_compact;
uint64_t g_total_swap_mb = 2048;
uint64_t g_free_swap_mb = 512;
uint32_t g_mem_unit = 1024 * 1024;
int g_game_compact_calls = 0;

struct MockFile {
    std::string data;
    size_t offset = 0;
    bool writable = false;
    std::string path;
};

std::map<std::string, std::string> g_proc_files;
std::map<int, MockFile> g_open_fds;
int g_next_fd = 10;
std::vector<std::string> g_reclaim_paths;
std::vector<std::string> g_reclaim_writes;

struct MockSysinfo {
    uint64_t totalswap;
    uint64_t freeswap;
    uint32_t mem_unit;
};

int mock_sysinfo(MockSysinfo* si) {
    *si = {g_total_swap_mb, g_free_swap_mb, g_mem_unit};
    return 0;
}

bool property_get_bool(const char* name, bool fallback) {
    assert(!strcmp(name, "ro.sagit.game.enabled") && !fallback);
    return g_enabled;
}

int property_get(const char* name, char* value, const char*) {
    bool is_compact = !strcmp(name, "sys.sagit.game.compact");
    bool is_reclaim = !strcmp(name, "sys.sagit.game.reclaim");
    assert(is_compact || is_reclaim);
    const std::string& src = is_compact ? g_compact : g_lease;
    return snprintf(value, PROPERTY_VALUE_MAX, "%s", src.c_str());
}

int mock_open(const char* path, int flags) {
    if (flags == (O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) {
        auto it = g_proc_files.find(path);
        if (it == g_proc_files.end()) {
            errno = ENOENT;
            return -1;
        }
        int fd = g_next_fd++;
        g_open_fds[fd] = {it->second, 0, false, path};
        return fd;
    }
    assert(flags == (O_WRONLY | O_CLOEXEC | O_NOFOLLOW));
    g_reclaim_paths.emplace_back(path);
    int fd = g_next_fd++;
    g_open_fds[fd] = {"", 0, true, path};
    return fd;
}

ssize_t mock_read(int fd, void* buf, size_t count) {
    auto it = g_open_fds.find(fd);
    assert(it != g_open_fds.end() && !it->second.writable);
    size_t rem = it->second.data.size() - it->second.offset;
    if (rem == 0) return 0;
    size_t n = rem < count ? rem : count;
    memcpy(buf, it->second.data.data() + it->second.offset, n);
    it->second.offset += n;
    return static_cast<ssize_t>(n);
}

ssize_t mock_write(int fd, const void* buf, size_t count) {
    auto it = g_open_fds.find(fd);
    assert(it != g_open_fds.end() && it->second.writable);
    g_reclaim_writes.emplace_back(static_cast<const char*>(buf), count);
    return static_cast<ssize_t>(count);
}

int64_t sagit_now_ms() { return g_now; }

bool sagit_active(SagitGame* state) {
    char value[PROPERTY_VALUE_MAX];
    return property_get_bool("ro.sagit.game.enabled", false) &&
           property_get("sys.sagit.game.reclaim", value, "") > 0 &&
           state->parse(value, sagit_now_ms());
}

int sagit_compact() {
    ++g_game_compact_calls;
    return 0;
}
}  // namespace

namespace android::base {
struct unique_fd {
    int fd;
    explicit unique_fd(int n) : fd(n) {}
    ~unique_fd() {
        if (fd >= 0) g_open_fds.erase(fd);
    }
    int get() const { return fd; }
};
}  // namespace android::base

#define ALOGV(...) ((void)0)
#define getuid() g_caller
#define sysinfo MockSysinfo
#define open mock_open
#define read mock_read
#define write mock_write
#include "bg-worker.inc"
#undef write
#undef read
#undef open
#undef sysinfo
#undef getuid
#undef ALOGV

static void test_parser_and_guards() {
    SagitBgReclaimRequest req;
    assert(req.parse("bg:60000:42:11000:43:11001", 50000));
    assert(req.until == 60000 && req.pids[0] == 42 && req.uids[0] == 11000);
    assert(req.pids[1] == 43 && req.uids[1] == 11001);
    assert(req.eligibleSlot(0) && req.eligibleSlot(1));

    // Single-candidate wire format.
    assert(req.parse("bg:55000:42:11000:0:0", 50000));
    assert(req.eligibleSlot(0) && !req.eligibleSlot(1));

    // Duplicate PID or UID rejected on slot 1.
    assert(req.parse("bg:55000:42:11000:42:11001", 50000));
    assert(req.eligibleSlot(0) && !req.eligibleSlot(1));
    assert(req.parse("bg:55000:42:11000:43:11000", 50000));
    assert(req.eligibleSlot(0) && !req.eligibleSlot(1));

    // Stale, expired, >10 s lease, game prefix, whitespace, signs, and garbage rejected.
    assert(!req.parse("60000:42:11000:43:11001", 50000));
    assert(!req.parse("bg:60001:42:11000:43:11001", 50000));
    assert(!req.parse("bg:50000:42:11000:43:11001", 50000));
    assert(!req.parse("bg:49999:42:11000:43:11001", 50000));
    assert(!req.parse("bg:55000:42:11000:43:11001", 0));
    assert(!req.parse("bg: 55000:42:11000:43:11001", 50000));
    assert(!req.parse("bg:+55000:42:11000:43:11001", 50000));
    assert(!req.parse("bg:55000:42:11000:43:11001x", 50000));
    assert(!req.parse("bg:55000:42:11000:43", 50000));
    assert(!req.parse("bg:99999999999999999999:42:11000:0:0", 50000));

    // UID bounds (only regular app UIDs 10000..19999 per user).
    for (unsigned uid : {0U, 1000U, 1001U, 2000U, 9999U, 20000U, 99000U, 100000U, 0x80000000U}) {
        assert(!SagitBgReclaimRequest::isAppUid(uid));
    }
    for (unsigned uid : {10000U, 10123U, 19999U, 110000U, 119999U}) {
        assert(SagitBgReclaimRequest::isAppUid(uid));
    }

    // Swap headroom guard.
    assert(!SagitBgReclaimRequest::swapReady(0, 512, 1024 * 1024));
    assert(!SagitBgReclaimRequest::swapReady(1024, 255, 1024 * 1024));
    assert(!SagitBgReclaimRequest::swapReady(512, 513, 1024 * 1024));
    assert(!SagitBgReclaimRequest::swapReady(1024, 512, 0));
    assert(SagitBgReclaimRequest::swapReady(1024, 256, 1024 * 1024));
    assert(SagitBgReclaimRequest::swapReady(524288, 65536, 4096));
    assert(!SagitBgReclaimRequest::swapReady(524288, 65535, 4096));

    // MemAvailable threshold (proportional clamped [512, 1800] MiB).
    assert(SagitBgReclaimRequest::memAvailThresholdKb(5832704) == 1800ULL * 1024);
    assert(SagitBgReclaimRequest::memAvailThresholdKb(3800000) == 3800000ULL / 3);
    assert(SagitBgReclaimRequest::memAvailThresholdKb(1000000) == 512ULL * 1024);
    uint64_t total_kb = 0, avail_kb = 0;
    assert(SagitBgReclaimRequest::parseMeminfoKb(
            "MemTotal:        5832704 kB\nMemFree:          120000 kB\n"
            "MemAvailable:    1500000 kB\n", &total_kb, &avail_kb));
    assert(total_kb == 5832704 && avail_kb == 1500000);
    assert(SagitBgReclaimRequest::memoryPressureReady(total_kb, avail_kb));
    assert(!SagitBgReclaimRequest::memoryPressureReady(5832704, 1800ULL * 1024));
    assert(!SagitBgReclaimRequest::parseMeminfoKb("MemTotal: 5832704 kB\n", &total_kb, &avail_kb));

    // oom_score_adj & cmdline exclusions.
    int adj = 0;
    assert(SagitBgReclaimRequest::parseOomScoreAdj("950\n", &adj) && adj == 950);
    assert(SagitBgReclaimRequest::isCachedAdj(900) && SagitBgReclaimRequest::isCachedAdj(999));
    assert(!SagitBgReclaimRequest::isCachedAdj(0) && !SagitBgReclaimRequest::isCachedAdj(899));
    assert(SagitBgReclaimRequest::parseOomScoreAdj("-1000\n", &adj) && adj == -1000);
    assert(!SagitBgReclaimRequest::parseOomScoreAdj("", &adj));
    assert(!SagitBgReclaimRequest::parseOomScoreAdj("950x", &adj));

    for (const char* blocked : {
            "", "com.tencent.mm", "com.tencent.mm:push", "com.tencent.mobileqq",
            "com.tencent.mobileqq:MSF", "system_server", "android", "android.process.acore",
            "com.android.systemui", "com.android.settings", "com.android.phone",
            "com.android.launcher3", "com.google.android.gms", "com.google.android.gms:persistent",
            "com.google.android.gsf", "com.google.android.apps.nexuslauncher",
            "org.lineageos.sagit.gamemode", "com.qualcomm.qti.ims", "com.qti.dpmserviceapp"}) {
        assert(SagitBgReclaimRequest::isExcludedCmdline(blocked, strlen(blocked)));
    }
    for (const char* allowed : {"com.example.shop", "com.zhihu.android", "com.tencent.mmhelper"}) {
        assert(!SagitBgReclaimRequest::isExcludedCmdline(allowed, strlen(allowed)));
    }
}

static void reset_env() {
    g_now = 50000;
    g_caller = AID_LMKD;
    g_enabled = true;
    g_lease = "";
    g_compact = "bg:59000:42:11000:43:11001";
    g_total_swap_mb = 2048;
    g_free_swap_mb = 512;
    g_mem_unit = 1024 * 1024;
    g_game_compact_calls = 0;
    g_proc_files.clear();
    g_proc_files[MEMINFO_PATH] =
            "MemTotal:        5832704 kB\nMemFree:          100000 kB\n"
            "MemAvailable:    1200000 kB\n";
    g_proc_files["/proc/42/oom_score_adj"] = "950\n";
    g_proc_files["/proc/42/cmdline"] = std::string("com.example.reader\0", 19);
    g_proc_files["/proc/43/oom_score_adj"] = "970\n";
    g_proc_files["/proc/43/cmdline"] = std::string("com.example.notes\0", 18);
}

static void run_dispatch(size_t expected_writes) {
    g_reclaim_paths.clear();
    g_reclaim_writes.clear();
    assert(sagit_dispatch_compact() == 0);
    assert(g_reclaim_paths.size() == expected_writes);
    assert(g_reclaim_writes.size() == expected_writes);
}

int main() {
    test_parser_and_guards();

    // Happy path: 2 eligible frozen cached user processes.
    reset_env();
    run_dispatch(2);
    assert(g_reclaim_paths[0] == "/proc/42/reclaim" && g_reclaim_writes[0] == "sagit_anon:11000");
    assert(g_reclaim_paths[1] == "/proc/43/reclaim" && g_reclaim_writes[1] == "sagit_anon:11001");
    assert(g_game_compact_calls == 0);

    // Game Mode lease active blocks background reclaim; expired game lease allows it.
    reset_env();
    g_lease = "70000:10001:10002:10003";
    run_dispatch(0);
    g_lease = "49999:10001:10002:10003";
    run_dispatch(2);

    // Caller UID and ro.sagit.game.enabled gate.
    reset_env();
    g_caller = 0;
    run_dispatch(0);
    reset_env();
    g_enabled = false;
    run_dispatch(0);

    // Swap inactive or < 256 MiB free blocks reclaim.
    reset_env();
    g_total_swap_mb = 0;
    g_free_swap_mb = 0;
    run_dispatch(0);
    reset_env();
    g_free_swap_mb = 255;
    run_dispatch(0);

    // High MemAvailable (>= 1800 MiB on 6 GB) skips reclaim.
    reset_env();
    g_proc_files[MEMINFO_PATH] = "MemTotal: 5832704 kB\nMemAvailable: 1900000 kB\n";
    run_dispatch(0);

    // Stale lease (> 10 s or expired) rejected.
    reset_env();
    g_compact = "bg:60001:42:11000:43:11001";
    run_dispatch(0);
    g_compact = "bg:50000:42:11000:43:11001";
    run_dispatch(0);

    // Foreground adj (0) and WeChat/QQ/system cmdlines skipped.
    reset_env();
    g_proc_files["/proc/42/oom_score_adj"] = "0\n";
    run_dispatch(1);
    assert(g_reclaim_paths[0] == "/proc/43/reclaim");

    reset_env();
    g_proc_files["/proc/42/cmdline"] = "com.tencent.mm:push";
    g_proc_files["/proc/43/cmdline"] = "com.tencent.mobileqq";
    run_dispatch(0);

    reset_env();
    g_proc_files["/proc/42/cmdline"] = "com.android.systemui";
    g_proc_files.erase("/proc/43/cmdline");
    run_dispatch(0);

    // Non-bg prefix routes strictly to Game Mode sagit_compact().
    reset_env();
    g_compact = "80000:42:11000:43:11001";
    run_dispatch(0);
    assert(g_game_compact_calls == 1);
    return 0;
}
