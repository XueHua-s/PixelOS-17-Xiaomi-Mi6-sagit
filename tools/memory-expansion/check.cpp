// SPDX-License-Identifier: Apache-2.0
#include "mock.h"
#include "under_test.h"

using namespace mock;
namespace memory = android::init::sagit_memory;
using memory::SWAP_FLAG_PREFER;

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

void check_header(const std::array<uint8_t, 4096>& h, int64_t bytes) {
    uint32_t version = 0, last_page = 0, bad = 1;
    std::memcpy(&version, h.data() + 1024, 4);
    std::memcpy(&last_page, h.data() + 1028, 4);
    std::memcpy(&bad, h.data() + 1032, 4);
    CHECK(version == 1);
    CHECK(last_page == static_cast<uint32_t>(bytes / 4096 - 1));
    CHECK(bad == 0);
    CHECK((h[1036 + 6] & 0xf0) == 0x40);
    CHECK((h[1036 + 8] & 0xc0) == 0x80);
    CHECK(std::memcmp(h.data() + 4086, "SWAPSPACE2", 10) == 0);
}

void defaults_and_gates() {
    start("default unset props on 6 GB RAM -> 4G ZRAM + 2G flash");
    m.mem_total_kib = 5859308;
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    m.after = 4ULL * GiB / 4096;
    auto entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.zram_swapped && m.flash_swapped && m.swapons.size() == 2);
    CHECK(m.disk == std::to_string(4 * GiB) + "\n" && m.extra_free == "81920");
    CHECK(m.props.at(zram_status) == "4");
    CHECK(m.props.at(flash_status) == "active_2g");
    CHECK(m.props.at(legacy_status) == "active");
    CHECK(m.count("read-meminfo") == 1);

    start("default unset props on 8 GB RAM -> 4G ZRAM + 2G flash");
    m.mem_total_kib = 7864320;
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.props.at(zram_status) == "4" && m.props.at(flash_status) == "active_2g");

    for (uint64_t ram_kib : {UINT64_C(3824640), UINT64_C(4) * 1024 * 1024}) {
        start("default unset props on 4 GB RAM -> 2G ZRAM + 2G flash");
        m.mem_total_kib = ram_kib;
        m.expected_flash_bytes = 2 * GiB;
        m.before = 6ULL * GiB / 4096;
        entries = baseline();
        CHECK(invoke(entries));
        CHECK(m.zram_swapped && m.flash_swapped);
        CHECK(m.disk == std::to_string(2 * GiB) + "\n");
        CHECK(m.props.at(zram_status) == "2" && m.props.at(flash_status) == "active_2g");
    }

    start("unreadable /proc/meminfo falls back to 2G ZRAM + 2G flash", {"read-meminfo"});
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.props.at(zram_status) == "2" && m.props.at(flash_status) == "active_2g");

    start("default unset props with <6 GiB free keeps 4G ZRAM + flash low_space");
    m.mem_total_kib = 5859308;
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096 - 1;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.zram_swapped && !m.flash_swapped && m.swapons.size() == 1);
    CHECK(m.props.at(zram_status) == "4" && m.props.at(flash_status) == "low_space");

    start("explicit 0+0 disables both cleanly");
    m.props[zram_req] = "0";
    m.props[flash_req] = "0";
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.swapons.empty() && m.fallback_swaps.empty());
    CHECK(m.disk == "0\n" && m.extra_free == "81920");
    CHECK(m.props.at(zram_status) == "0");
    CHECK(m.props.at(flash_status) == "off");
    CHECK(m.props.at(legacy_status) == "off");
    CHECK(!m.count("open-dir") && !m.count("open-disksize") && !m.count("read-meminfo"));

    start("dirty upgrade ignores legacy memory_expand=1 and uses RAM-tiered defaults");
    m.props[legacy_req] = "1";
    m.mem_total_kib = 5859308;
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.props.at(zram_status) == "4" && m.props.at(flash_status) == "active_2g");

    for (const char* bad : {"0", "1", "3", "5", "8", "12", "-2", "2 ", "abc"}) {
        start(string("invalid or zero zram fails closed: ") + bad);
        m.props[zram_req] = bad;
        m.props[flash_req] = "0";
        entries = baseline();
        CHECK(invoke(entries));
        CHECK(m.swapons.empty() && m.props.at(zram_status) == "0");
    }
    for (const char* bad : {"0", "1", "3", "5", "7", "10", "-4", "4 ", "abc"}) {
        start(string("invalid or zero flash fails closed: ") + bad);
        m.props[zram_req] = "0";
        m.props[flash_req] = bad;
        entries = baseline();
        CHECK(invoke(entries));
        CHECK(m.swapons.empty() && m.props.at(flash_status) == "off");
    }

    for (const string gate : {"ro.sagit.memory_expand.supported", "ro.product.device",
                              "sys.boot_completed", "recovery", "no swap", "other size",
                              "other swap", "two swaps", "existing backing"}) {
        start("gate: " + gate);
        entries = baseline();
        if (gate == "no swap") entries.pop_back();
        else if (gate == "two swaps") entries.push_back(entries.back());
        else if (gate == "other size") entries.back().zram_size = 2 * GiB;
        else if (gate == "other swap") entries.back().blk_device = "/dev/block/zram1";
        else if (gate == "existing backing") entries.back().zram_backingdev_size = GiB;
        else if (gate == "recovery") m.faults.insert(gate);
        else m.props[gate] = "0";
        CHECK(invoke(entries));
        CHECK(m.fallback_swaps.size() == 1 && !m.props.count(zram_status));
    }
}

void zram_modes() {
    for (int gb : {2, 4, 6}) {
        start("pure zram " + std::to_string(gb) + "G");
        m.props[zram_req] = std::to_string(gb);
        m.props[flash_req] = "0";
        auto entries = baseline();
        CHECK(invoke(entries));
        CHECK(m.zram_swapped && !m.flash_swapped);
        CHECK(m.swapons.size() == 1 && m.swapons[0].path == "/dev/block/zram0" &&
              m.swapons[0].flags == (SWAP_FLAG_PREFER | 100));
        CHECK(m.disk == std::to_string(static_cast<int64_t>(gb) * GiB) + "\n");
        check_header(m.zram_header, static_cast<int64_t>(gb) * GiB);
        CHECK(m.props.at(zram_status) == std::to_string(gb));
        CHECK(m.props.at(flash_status) == "off");
    }

    for (const string fault : {"read-size", "open-disksize", "write-disksize", "open-zram",
                               "pwrite-zram", "fsync-zram", "swapon-zram"}) {
        start("zram fault: " + fault, {fault});
        m.props[zram_req] = "4";
        m.props[flash_req] = "0";
        auto entries = baseline();
        CHECK(!invoke(entries));
        CHECK(!m.zram_swapped && m.props.at(zram_status) == "error");
        const bool needs_reset = fault != "read-size" && fault != "open-disksize" &&
                                 fault != "write-disksize";
        CHECK(m.count("write-reset") == (needs_reset ? 1 : 0));
        if (needs_reset) CHECK(m.disk == "0\n");
    }

    for (const string unsafe : {"", "1", "3221225472\n", "0 ", "00"}) {
        start("zram unsafe disksize: " + unsafe);
        m.props[zram_req] = "2";
        m.props[flash_req] = "0";
        m.disk = unsafe;
        auto entries = baseline();
        CHECK(!invoke(entries));
        CHECK(m.props.at(zram_status) == "error" && !m.count("write-disksize") &&
              !m.count("write-reset"));
    }
}

void flash_modes() {
    for (int gb : {2, 4, 6, 8}) {
        start("pure flash " + std::to_string(gb) + "G exact space");
        m.props[zram_req] = "0";
        m.props[flash_req] = std::to_string(gb);
        m.expected_flash_bytes = static_cast<int64_t>(gb) * GiB;
        m.before = static_cast<uint64_t>(gb + 4) * GiB / 4096;
        m.after = 4ULL * GiB / 4096;
        auto entries = baseline();
        CHECK(invoke(entries));
        CHECK(!m.zram_swapped && m.flash_swapped && m.bound && m.autoclear && m.allocated && !m.named);
        CHECK(m.swapons.size() == 1 && m.swapons[0].path == m.loop_dev_path() &&
              m.swapons[0].flags == (SWAP_FLAG_PREFER | 10));
        check_header(m.flash_header, m.expected_flash_bytes);
        CHECK(m.props.at(zram_status) == "0");
        CHECK(m.props.at(flash_status) == "active_" + std::to_string(gb) + "g");
        CHECK(m.props.at(legacy_status) == "active");

        start("flash " + std::to_string(gb) + "G 1 block short before alloc");
        m.props[zram_req] = "0";
        m.props[flash_req] = std::to_string(gb);
        m.expected_flash_bytes = static_cast<int64_t>(gb) * GiB;
        m.before = static_cast<uint64_t>(gb + 4) * GiB / 4096 - 1;
        entries = baseline();
        CHECK(invoke(entries));
        CHECK(!m.flash_swapped && !m.count("create") &&
              m.props.at(flash_status) == "low_space" &&
              m.props.at(legacy_status) == "low_space");
    }

    start("flash under 4 GiB after alloc");
    m.props[zram_req] = "0";
    m.props[flash_req] = "4";
    m.expected_flash_bytes = 4 * GiB;
    m.before = 8ULL * GiB / 4096;
    m.after = 4ULL * GiB / 4096 - 1;
    auto entries = baseline();
    CHECK(invoke(entries));
    CHECK(!m.flash_swapped && !m.allocated && !m.named && !m.count("open-control") &&
          m.props.at(flash_status) == "low_space");

    start("flash ENOSPC", {"enospc"});
    m.props[zram_req] = "0";
    m.props[flash_req] = "6";
    m.expected_flash_bytes = 6 * GiB;
    m.before = 10ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(!m.flash_swapped && !m.named && m.props.at(flash_status) == "low_space");

    start("flash 2G with sagit max_part=7 shifted minor (loop43 -> 7:344) + ueventd delay");
    m.props[zram_req] = "0";
    m.props[flash_req] = "2";
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    m.loop_id = 43;
    m.loop_shift = 3;
    m.loop_enoent_left = 2;
    auto shifted = baseline();
    CHECK(invoke(shifted));
    CHECK(m.flash_swapped && m.sleeps == 2 && m.swapons.size() == 1 &&
          m.swapons[0].path == "/dev/block/loop43" &&
          m.props.at(flash_status) == "active_2g");

    start("flash ueventd ENOENT timeout fails closed");
    m.props[zram_req] = "0";
    m.props[flash_req] = "2";
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    m.loop_id = 43;
    m.loop_shift = 3;
    m.loop_enoent_left = 100;
    auto timed_out = baseline();
    CHECK(!invoke(timed_out));
    CHECK(!m.flash_swapped && m.sleeps == 40 && m.props.at(flash_status) == "error");

    for (const string fault : {"open-dir", "stat-dir", "bad-mode", "bad-owner", "not-directory",
                               "filesystem", "other-fs", "policy", "v2", "content-mode",
                               "filename-mode", "read-key", "wrong-key", "short-key", "space-before",
                               "create", "unlink", "allocate", "stat-file", "not-regular", "linked",
                               "wrong-size", "sparse", "space-after", "pwrite-flash", "fsync-flash",
                               "open-control", "get-loop", "read-loop-dev", "open-loop",
                               "stat-loop", "not-block", "bad-major", "bad-minor", "bind",
                               "status", "block-size", "direct", "swapon-flash"}) {
        start("flash fault: " + fault, {fault});
        m.props[zram_req] = "0";
        m.props[flash_req] = "2";
        m.expected_flash_bytes = 2 * GiB;
        m.before = 6ULL * GiB / 4096;
        entries = baseline();
        CHECK(!invoke(entries));
        CHECK(!m.flash_swapped && m.props.at(flash_status) == "error" &&
              m.props.at(legacy_status) == "error");
        if (fault == "status") CHECK(m.count("clear") == 1 && m.count("detach") == 1);
        if (fault == "block-size" || fault == "direct" || fault == "swapon-flash") {
            CHECK(m.count("detach") == 1 && !m.bound && !m.allocated);
        }
    }
}

void combined_and_idempotency() {
    start("combined 2G ZRAM + 4G flash");
    m.props[zram_req] = "2";
    m.props[flash_req] = "4";
    m.expected_flash_bytes = 4 * GiB;
    m.before = 8ULL * GiB / 4096;
    auto entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.zram_swapped && m.flash_swapped && m.swapons.size() == 2);
    CHECK(m.swapons[0].path == "/dev/block/zram0" && m.swapons[0].flags == (SWAP_FLAG_PREFER | 100));
    CHECK(m.swapons[1].path == m.loop_dev_path() && m.swapons[1].flags == (SWAP_FLAG_PREFER | 10));
    CHECK(m.props.at(zram_status) == "2" && m.props.at(flash_status) == "active_4g");

    start("combined 6G ZRAM + flash low_space keeps ZRAM active");
    m.props[zram_req] = "6";
    m.props[flash_req] = "8";
    m.expected_flash_bytes = 8 * GiB;
    m.before = 11ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries));
    CHECK(m.zram_swapped && !m.flash_swapped);
    CHECK(m.props.at(zram_status) == "6" && m.props.at(flash_status) == "low_space");

    start("same boot setting change after publish is no-op");
    m.props[zram_req] = "2";
    m.props[flash_req] = "0";
    entries = baseline();
    CHECK(invoke(entries));
    auto prev_calls = m.calls;
    m.props[zram_req] = "6";
    m.props[flash_req] = "4";
    CHECK(invoke(entries));
    CHECK(m.calls == prev_calls && m.props.at(zram_status) == "2" &&
          m.props.at(flash_status) == "off");

    start("lost property write retries publish only", {"publish"});
    m.props[zram_req] = "4";
    m.props[flash_req] = "2";
    m.expected_flash_bytes = 2 * GiB;
    m.before = 6ULL * GiB / 4096;
    entries = baseline();
    CHECK(invoke(entries) && m.logs == 1 && !m.props.count(zram_status));
    CHECK(m.zram_swapped && m.flash_swapped && m.swapons.size() == 2);
    m.props[zram_req] = "0";
    m.props[flash_req] = "0";
    CHECK(invoke(entries) && m.logs == 2 && m.swapons.size() == 2);
    m.faults.clear();
    CHECK(invoke(entries) && m.swapons.size() == 2);
    CHECK(m.props.at(zram_status) == "4" && m.props.at(flash_status) == "active_2g" &&
          m.props.at(legacy_status) == "active");
}
}  // namespace

int main() {
    try {
        defaults_and_gates();
        zram_modes();
        flash_modes();
        combined_and_idempotency();
    } catch (const std::exception& error) {
        std::cerr << "FAIL " << current << " (" << error.what() << ")\nCalls:";
        for (const auto& stage : m.calls) std::cerr << ' ' << stage;
        std::cerr << '\n';
        return 1;
    }
    std::cout << "PASS " << total << " sagit ZRAM + encrypted flash swap scenarios, simulated I/O only\n";
}
