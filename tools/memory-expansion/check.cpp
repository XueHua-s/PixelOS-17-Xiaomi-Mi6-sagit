// SPDX-License-Identifier: Apache-2.0
#include "mock.h"
#include "under_test.h"

using namespace mock;
namespace memory = android::init::sagit_memory;

namespace {
unsigned total;
string current;

Fstab baseline() {
    return {{"f2fs", "/dev/block/userdata", 0, 0}, {"swap", "/dev/block/zram0", 3 * GiB, 0}};
}

void start(const string& name, std::set<string> faults = {}) {
    ++total;
    current = name;
    m = Model{};
    m.faults = std::move(faults);
}

bool invoke(Fstab& entries) {
    auto before = entries;
    const bool ok = memory::Swapon(entries, key_ref);
    CHECK(m.fds.empty() && before.size() == entries.size());
    for (size_t i = 0; i < before.size(); ++i) {
        CHECK(before[i].zram_size == entries[i].zram_size);
        CHECK(before[i].zram_backingdev_size == entries[i].zram_backingdev_size);
    }
    return ok;
}

void expect(const string& state, std::vector<int64_t> sizes = {3 * GiB}, bool ok = true) {
    auto entries = baseline();
    CHECK(invoke(entries) == ok);
    CHECK(m.swaps == sizes && m.props.at(status) == state);
    CHECK(m.count("publish") == 1 && m.calls.back() == "publish");
    CHECK(m.active == ok);
    if (ok) CHECK(m.disk == std::to_string(sizes.back()) + "\n");
    if (state == "active") {
        CHECK(m.backing && m.autoclear && m.bound && m.allocated && !m.named);
        CHECK(m.count("write-backing") == 1 && m.count("write-reset") == 0);
    } else if (!m.faults.count("clear") && !m.faults.count("open-reset") &&
               !m.faults.count("write-reset")) {
        CHECK(!m.backing && !m.bound && !m.allocated);
    }
}

void switches() {
    const char* disabled[] = {nullptr, "", "0", "false", "true", "on", "01", "2", "-1", "1 "};
    for (const char* value : disabled) {
        start(value ? string("off: ") + value : "unset");
        if (value) m.props[setting] = value;
        else m.props.erase(setting);
        expect("off");
        CHECK(!m.count("open-dir") && !m.count("bind"));
    }
    start("enabled with exact space thresholds");
    expect("active", {4 * GiB});
    CHECK(m.count("space-before") == 1 && m.count("space-after") == 1);
    CHECK(m.count("unlink") == 1 && m.count("allocate") == 1);
    start("disksize without newline");
    m.disk = "0";
    expect("active", {4 * GiB});

    for (const string gate : {"ro.sagit.memory_expand.supported", "ro.product.device",
                              "sys.boot_completed", "recovery", "no swap", "other size",
                              "other swap", "two swaps", "existing backing"}) {
        start(gate);
        auto entries = baseline();
        if (gate == "no swap") entries.pop_back();
        else if (gate == "two swaps") entries.push_back(entries.back());
        else if (gate == "other size") entries.back().zram_size = 2 * GiB;
        else if (gate == "other swap") entries.back().blk_device = "/dev/block/zram1";
        else if (gate == "existing backing") entries.back().zram_backingdev_size = GiB;
        else if (gate == "recovery") m.faults.insert(gate);
        else m.props[gate] = "0";
        CHECK(invoke(entries));
        CHECK(m.calls == std::vector<string>{"first-swap"} && !m.props.count(status));
    }
}

void storage() {
    start("under 5 GiB before allocation");
    --m.before;
    expect("low_space");
    CHECK(!m.count("create"));
    start("under 4 GiB after allocation");
    --m.after;
    expect("low_space");
    CHECK(!m.count("open-control") && !m.named && m.count("allocate") == 1);
    start("invalid fragment size");
    m.fragment = 0;
    expect("low_space");
    CHECK(!m.count("create"));
    start("ceil to a non-divisor fragment");
    m.fragment = 3072;
    m.before = (5 * GiB + 3071) / 3072;
    m.after = (4 * GiB + 3071) / 3072;
    expect("active", {4 * GiB});
    start("non-divisor below threshold");
    m.fragment = 3072;
    m.before = 5 * GiB / 3072;
    expect("low_space");
    start("large space count");
    m.before = m.after = UINT64_MAX;
    expect("active", {4 * GiB});
    start("allocation ENOSPC", {"enospc"});
    expect("low_space");
    CHECK(!m.named);

    for (const string fault : {"open-dir", "stat-dir", "bad-mode", "bad-owner", "not-directory",
                               "filesystem", "other-fs", "policy", "v2", "content-mode",
                               "filename-mode", "read-key", "wrong-key", "short-key", "space-before"}) {
        start(fault, {fault});
        expect("error");
        CHECK(!m.count("create") && !m.count("unlink"));
    }
    start("existing name");
    m.named = true;
    expect("error");
    CHECK(m.named && !m.count("unlink") && !m.count("allocate"));
    for (const string fault : {"create", "unlink", "allocate", "stat-file", "not-regular", "linked",
                               "wrong-size", "sparse", "space-after"}) {
        start(fault, {fault});
        expect("error");
        CHECK(!m.count("open-control"));
        CHECK(m.named == (fault == "unlink"));
        if (fault == "unlink") CHECK(!m.count("allocate"));
    }
}

void loops() {
    for (const string fault : {"open-control", "get-loop", "open-loop", "stat-loop", "not-block",
                               "bad-major", "bad-minor", "bind"}) {
        start(fault, {fault});
        expect("error");
        CHECK(!m.count("clear") && !m.count("detach") && !m.count("status"));
    }
    start("failure before autoclear", {"status"});
    expect("error");
    CHECK(m.count("clear") == 1 && m.count("detach") == 1);
    start("kernel refuses explicit cleanup", {"status", "clear"});
    expect("error");
    CHECK(m.logs == 1 && m.bound && !m.autoclear && !m.backing && !m.count("detach"));
    for (const string fault : {"block-size", "direct", "open-backing", "write-backing"}) {
        start(fault, {fault});
        expect("error");
        CHECK(m.count("detach") == 1 && !m.count("clear") && !m.count("open-reset"));
    }
}

void swap_and_repeat() {
    start("retry 3 GiB", {"first-swap"});
    expect("error", {4 * GiB, 3 * GiB});
    CHECK(m.count("write-reset") == 1 && m.count("detach") == 1);
    start("retry also fails", {"first-swap", "retry"});
    expect("error", {4 * GiB, 3 * GiB}, false);
    for (const string fault : {"open-reset", "write-reset"}) {
        start(fault, {"first-swap", fault});
        expect("error", {4 * GiB}, false);
        CHECK(m.backing && m.bound && !m.count("detach") && !m.count("retry"));
    }
    start("default swap failure", {"first-swap"});
    m.props[setting] = "0";
    expect("error", {3 * GiB}, false);
    CHECK(!m.count("open-reset"));
    start("low space and default swap failure", {"first-swap"});
    m.before = 0;
    expect("error", {3 * GiB}, false);
    CHECK(!m.count("open-reset"));

    for (const string size : {"", "1", "3221225472\n", "0 ", "00", "unreadable"}) {
        start("unsafe disksize " + size);
        m.disk = size;
        if (size == "unreadable") m.faults.insert("read-size");
        expect("error", {}, false);
        CHECK(!m.count("open-dir") && !m.count("open-reset"));
    }
    for (const string state : {"active", "off", "low_space", "error", "unknown"}) {
        start("already published " + state);
        m.props[status] = state;
        auto entries = baseline();
        CHECK(invoke(entries) && m.calls.empty());
    }
    for (const bool enabled : {false, true}) {
        start("same boot, setting changed");
        auto same = baseline(), fresh = baseline();
        m.props[setting] = enabled ? "1" : "0";
        CHECK(invoke(same));
        auto previous = m.calls;
        m.props[setting] = enabled ? "0" : "1";
        CHECK(invoke(same) && invoke(fresh));
        CHECK(m.calls == previous && m.backing == enabled);
        CHECK(m.props.at(status) == (enabled ? "active" : "off"));
    }
    for (const string scenario : {"active", "off", "low_space", "fallback", "failed"}) {
        start("lost property write: " + scenario, {"publish"});
        if (scenario == "off") m.props[setting] = "0";
        if (scenario == "low_space") m.before = 0;
        if (scenario == "fallback" || scenario == "failed") m.faults.insert("first-swap");
        if (scenario == "failed") m.faults.insert("retry");
        const bool ok = scenario != "failed";
        const string state = scenario == "fallback" || !ok ? "error" : scenario;
        auto entries = baseline();
        CHECK(invoke(entries) == ok && m.logs == 1 && !m.props.count(status));
        CHECK(m.active == ok && m.backing == (scenario == "active"));
        CHECK(m.swaps.size() == (scenario == "fallback" || !ok ? 2u : 1u));
        auto previous = m.calls;
        m.props[setting] = scenario == "off" ? "1" : "0";
        auto fresh = baseline();
        CHECK(invoke(fresh) == ok && m.logs == 2 && !m.props.count(status));
        m.faults.clear();
        CHECK(invoke(fresh) == ok && m.props.at(status) == state);
        CHECK(invoke(fresh));  // The published state gates every later invocation.
        previous.insert(previous.end(), {"publish", "publish"});
        CHECK(m.calls == previous);
    }
}
}  // namespace

int main() {
    try {
        switches();
        storage();
        loops();
        swap_and_repeat();
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << current << " (" << error.what() << ")\nCalls:";
        for (const auto& stage : m.calls) std::cerr << ' ' << stage;
        std::cerr << '\n';
        return 1;
    }
    std::cout << "PASS " << total << " sagit memory expansion scenarios, simulated I/O only\n";
}
