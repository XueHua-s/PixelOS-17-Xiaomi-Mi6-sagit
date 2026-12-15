// Compile the actual listener budget and the patched filtering block on the host.
#include <cassert>
#include <chrono>
#include <cstdint>
#include <string>
#include <sys/types.h>
#include <private/android_filesystem_config.h>

#include "DebugLogBudget.h"

#include <android/log.h>

namespace android::base {
template <class T>
T GetUintProperty(const std::string& key, T fallback, T limit) {
    assert(key == "ro.logd.debug_rate" && fallback == 0 && limit >= 120);
    return 120;
}
}  // namespace android::base

struct Peer { uid_t uid; };
static bool delivered;
static void filter(int logId, Peer* cred, const char* msg, ssize_t n) {
    delivered = false;
#include "filter.inc"
    delivered = true;
}

int main() {
    using namespace std::chrono_literals;
    DebugLogBudget b(120), unlimited(0);
    DebugLogBudget::Clock::time_point t{};
    for (unsigned i = 0; i < 240; ++i) assert(b.Allow(10001, t));
    assert(!b.Allow(10001, t));
    assert(b.Allow(110001, t));
    assert(!b.Allow(10001, t + 8ms));
    assert(b.Allow(10001, t + 9ms));
    assert(!b.Allow(10001, t - 1s));
    for (unsigned i = 0; i < 119; ++i) assert(b.Allow(10001, t + 1s));
    assert(!b.Allow(10001, t + 1s));
    for (unsigned i = 0; i < 240; ++i) assert(b.Allow(10001, t + 48h));
    assert(!b.Allow(10001, t + 48h));
    for (unsigned i = 0; i < 1024; ++i) {
        assert(unlimited.Allow(10001, t));
        assert(b.Allow(12000 + i, t + 49h));
    }

    Peer user{AID_APP_START}, second{AID_APP_START + AID_USER_OFFSET}, system{AID_SYSTEM};
    char debug = ANDROID_LOG_DEBUG;
    for (unsigned i = 0; i < 240; ++i) {
        filter(LOG_ID_MAIN, &user, &debug, 1);
        assert(delivered);
    }
    char verbose = ANDROID_LOG_VERBOSE;
    filter(LOG_ID_MAIN, &user, &verbose, 1);
    assert(!delivered);
    filter(LOG_ID_MAIN, &second, &debug, 1);
    assert(delivered);
    filter(LOG_ID_MAIN, &system, &debug, 1);
    assert(delivered);
    for (int id : {LOG_ID_SYSTEM, LOG_ID_SECURITY, LOG_ID_CRASH}) {
        filter(id, &user, &debug, 1);
        assert(delivered);
    }
    for (char priority : {ANDROID_LOG_INFO, ANDROID_LOG_ERROR}) {
        filter(LOG_ID_MAIN, &user, &priority, 1);
        assert(delivered);
    }
    filter(LOG_ID_MAIN, &user, nullptr, 0);
    assert(delivered);
}
