// Exercise the patched property parser and the actual oneshot with mocked procfs.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <string>
#include <utility>
#include <vector>

#include "sagit_game.h"

namespace {
constexpr int PROPERTY_VALUE_MAX = 92;
int64_t now = 50000;
unsigned caller = AID_LMKD;
std::string lease = "80000:10001:10002:10003";
std::string request = "80000:42:11000:43:11001";
bool enabled = true;
unsigned freeMb = 512;
std::vector<std::string> reads, votes;
struct Info { uint64_t freeswap; unsigned mem_unit; };
int info(Info* si) { *si = {freeMb, 1024 * 1024}; return 0; }
bool property_get_bool(const char* name, bool fallback) {
    assert(!strcmp(name, "ro.sagit.game.enabled") && !fallback);
    return enabled;
}
int property_get(const char* name, char* value, const char*) {
    bool compact = !strcmp(name, "sys.sagit.game.compact");
    assert(compact || !strcmp(name, "sys.sagit.game.reclaim"));
    return snprintf(value, PROPERTY_VALUE_MAX, "%s", (compact ? request : lease).c_str());
}
int fdOpen(const char* name, int flags) {
    assert(flags == (O_WRONLY | O_CLOEXEC | O_NOFOLLOW));
    reads.emplace_back(name);
    return 7;
}
int fdWrite(int fd, const char* data, int size) {
    assert(fd == 7);
    votes.emplace_back(data, size);
    return size;
}
int64_t sagit_now_ms() { return now; }
}  // namespace
namespace android::base {
struct unique_fd {
    int fd;
    explicit unique_fd(int n) : fd(n) {}
    int get() const { return fd; }
};
}  // namespace android::base
#define ALOGV(...) ((void)0)
#define getuid() caller
#define sysinfo Info
#define open fdOpen
#define write fdWrite
#include "game-worker.inc"
#undef write
#undef open
#undef getuid
#undef sysinfo
#undef ALOGV

int main() {
    SagitGame parsed;
    assert(parsed.parse(lease.c_str(), now));
    for (unsigned uid : {0U, 1000U, 10001U, 10002U, 10003U, 99001U, 110004U}) {
        assert(!parsed.eligible(uid));
    }
    assert(parsed.eligible(10004));
    assert(!parsed.parse("80001:10001:0:0", now));
    assert(!parsed.parse("80000:10001:0:0", 80000));
    assert(!parsed.parse("80000:10001:110001:0", now));
    assert(!parsed.parse("80000:10001:0:0x", now));
    assert(!parsed.parse("80000:1000:0:0", now));
    assert(parsed.parse("80000:10001:0:0", now));
    for (int flags = 0; flags < 8; ++flags) {
        assert(SagitGame::shouldReclaim(flags & 1, flags & 2, flags & 4, 30000) == (flags == 5));
    }
    assert(!SagitGame::shouldReclaim(true, false, true, 29999));
    auto test = [](int count) {
        votes.clear();
        reads.clear();
        assert(!sagit_compact());
        assert((int)votes.size() == count && (int)reads.size() == count);
    };
    test(2);
    assert(votes[0] == "sagit_anon:11000" && reads[1] == "/proc/43/reclaim");
    caller = 0;
    test(0);
    caller = AID_LMKD;
    enabled = false;
    test(0);
    enabled = true;
    freeMb = 255;
    test(0);
    freeMb = 256;
    now = 80000;
    test(0);
    now = 50000;
    request = "79000:42:11000:43:11001";
    test(0);
    request = "80000:42:10002:43:10003";
    test(0);
    request = "80000:42:11000:42:11000";
    test(1);
    request = "80000:1:11000:43:10001";
    test(0);
    request = "80000:42:11000:0:0";
    test(1);
    lease = "";
    test(0);
}
