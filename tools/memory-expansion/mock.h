// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace android::fs_mgr {
struct FstabEntry {
    std::string fs_type, blk_device;
    int64_t zram_size;
    uint64_t zram_backingdev_size;
};
using Fstab = std::vector<FstabEntry>;
}  // namespace android::fs_mgr

namespace mock {
using android::fs_mgr::Fstab;
using std::string;
constexpr int64_t GiB = INT64_C(1) << 30;
constexpr char zram_req[] = "persist.sys.sagit.zram_gb";
constexpr char zram_status[] = "sys.sagit.zram_gb";
constexpr char flash_req[] = "persist.sys.sagit.flash_swap_gb";
constexpr char flash_status[] = "sys.sagit.flash_swap_state";
constexpr char legacy_req[] = "persist.sys.sagit.memory_expand";
constexpr char legacy_status[] = "sys.sagit.memory_expand";
constexpr char key_ref[] = "/test/per_boot_ref";
constexpr char descriptor[] = {'a', 'b', 0, 'd', 'e', 'f', 'g', 'h'};
enum Fd { Directory = 100, File, Controller, Loop, ZramDev, Disksize, Reset, ExtraFree, Urandom };

struct SwapCall {
    string path;
    int flags;
};

struct Model {
    std::map<string, string> props{{"ro.product.device", "sagit"},
                                  {"ro.sagit.memory_expand.supported", "true"},
                                  {"sys.boot_completed", "1"}};
    std::set<string> faults;
    std::set<int> fds;
    std::vector<string> calls;
    std::vector<SwapCall> swapons;
    std::vector<int64_t> fallback_swaps;
    string disk = "0\n";
    string extra_free;
    uint64_t mem_total_kib = 5859308;
    string meminfo_override;
    int64_t expected_flash_bytes = 0;
    uint64_t fragment = 4096, before = 12 * GiB / 4096, after = 4 * GiB / 4096;
    bool named = false, allocated = false, bound = false, autoclear = false;
    bool flash_swapped = false, zram_swapped = false;
    std::array<uint8_t, 4096> zram_header{};
    std::array<uint8_t, 4096> flash_header{};
    bool zram_synced = false, flash_synced = false;
    int loop_id = 17;
    unsigned loop_shift = 0;
    int loop_enoent_left = 0;
    unsigned sleeps = 0;
    unsigned logs = 0;

    string loop_dev_path() const { return "/dev/block/loop" + std::to_string(loop_id); }
    string loop_sysfs_dev_path() const {
        return "/sys/block/loop" + std::to_string(loop_id) + "/dev";
    }

    bool fails(const string& stage) {
        calls.push_back(stage);
        return faults.count(stage);
    }
    int count(const string& stage) const {
        return static_cast<int>(std::count(calls.begin(), calls.end(), stage));
    }
    void detach() {
        calls.push_back("detach");
        bound = false;
        autoclear = false;
        if (!fds.count(File)) allocated = false;
    }
};
inline Model m;

#define CHECK(expr) do { if (!(expr)) throw std::runtime_error( \
    std::string(#expr) + " at " + __FILE__ + ":" + std::to_string(__LINE__)); } while (false)

inline int acquire(int fd, const char* stage) {
    if (m.fails(stage)) {
        errno = EIO;
        return -1;
    }
    CHECK(m.fds.insert(fd).second);
    return fd;
}

struct Logger {
    void operator<<(const char*) const { ++m.logs; }
};
#define LOG(level) mock::Logger{}
#define PLOG(level) mock::Logger{}
}  // namespace mock

namespace android::base {
using mock::m;
using std::string;
class unique_fd {
    int fd;
  public:
    explicit unique_fd(int value) : fd(value) {}
    unique_fd(const unique_fd&) = delete;
    int get() const { return fd; }
    bool ok() const { return fd >= 0; }
    ~unique_fd() {
        if (!ok()) return;
        if (!m.fds.erase(fd)) std::terminate();
        if (fd == mock::Loop && m.autoclear && !m.flash_swapped) m.detach();
        if (fd == mock::File && !m.bound && !m.named) m.allocated = false;
    }
};

inline string GetProperty(const string& key, const string& fallback) {
    const auto it = m.props.find(key);
    return it == m.props.end() || it->second.empty() ? fallback : it->second;
}
inline bool SetProperty(const string& key, const string& value) {
    CHECK((key == mock::zram_status || key == mock::flash_status || key == mock::legacy_status) &&
          m.fds.empty());
    if (m.fails("publish-" + key) || m.fails("publish")) return false;
    m.props[key] = value;
    return true;
}
inline bool ReadFileToString(const string& path, string* result) {
    if (path == "/proc/meminfo") {
        *result = m.meminfo_override.empty()
                      ? ("MemTotal:       " + std::to_string(m.mem_total_kib) +
                         " kB\nMemFree:        262144 kB\n")
                      : m.meminfo_override;
        return !m.fails("read-meminfo");
    }
    if (path == "/sys/block/zram0/disksize") {
        *result = m.disk;
        return !m.fails("read-size");
    }
    if (path == m.loop_sysfs_dev_path()) {
        *result = std::to_string(7) + ":" +
                  std::to_string(static_cast<unsigned>(m.loop_id) << m.loop_shift) + "\n";
        return !m.fails("read-loop-dev");
    }
    CHECK(path == string("/data") + mock::key_ref);
    result->assign(mock::descriptor, sizeof(mock::descriptor));
    if (m.faults.count("wrong-key")) result->back() = 'z';
    if (m.faults.count("short-key")) result->pop_back();
    return !m.fails("read-key");
}
inline bool WriteStringToFd(const string& value, int fd) {
    CHECK(m.fds.count(fd));
    if (fd == mock::ExtraFree) {
        if (m.fails("write-extra-free")) return false;
        m.extra_free = value;
        return true;
    }
    if (fd == mock::Disksize) {
        if (m.fails("write-disksize")) return false;
        m.disk = value + "\n";
        return true;
    }
    CHECK(fd == mock::Reset && value == "1" && !m.zram_swapped);
    if (m.fails("write-reset")) return false;
    m.disk = "0\n";
    return true;
}
}  // namespace android::base

namespace android::init::sagit_memory {
using namespace mock;
constexpr int O_RDONLY = 0, O_RDWR = 2, O_WRONLY = 1, O_EXCL = 4, O_CLOEXEC = 8,
              O_NOFOLLOW = 16, O_CREAT = 32, O_DIRECTORY = 64, F_OK = 0;
constexpr int AID_SYSTEM = 1000, LOOP_MAJOR = 7, LO_FLAGS_AUTOCLEAR = 4;
constexpr unsigned F2FS_SUPER_MAGIC = 0xf2f52010;
constexpr unsigned FSCRYPT_POLICY_V1 = 0, FSCRYPT_MODE_AES_256_XTS = 1,
                   FSCRYPT_MODE_AES_256_CTS = 4;
constexpr int SWAP_FLAG_PREFER = 0x8000, SWAP_FLAG_PRIO_MASK = 0x7fff,
              SWAP_FLAG_DISCARD = 0x10000;
enum Request { FS_IOC_GET_ENCRYPTION_POLICY, LOOP_CTL_GET_FREE, LOOP_SET_FD, LOOP_SET_STATUS64,
               LOOP_CLR_FD, LOOP_SET_BLOCK_SIZE, LOOP_SET_DIRECT_IO };
struct stat {
    unsigned st_uid, st_mode, st_nlink, st_rdev;
    int64_t st_size, st_blocks;
};
struct statvfs { uint64_t f_frsize, f_bavail; };
struct statfs { int64_t f_type; };
struct fscrypt_policy_v1 {
    uint8_t version, contents_encryption_mode, filenames_encryption_mode, flags;
    uint8_t master_key_descriptor[8];
};
struct loop_info64 { unsigned lo_flags; };
inline bool S_ISDIR(unsigned mode) { return (mode & 0170000) == 0040000; }
inline bool S_ISREG(unsigned mode) { return (mode & 0170000) == 0100000; }
inline bool S_ISBLK(unsigned mode) { return (mode & 0170000) == 0060000; }
inline unsigned major(unsigned device) { return device >> 20; }
inline unsigned minor(unsigned device) { return device & 0xfffffU; }
inline int usleep(unsigned) {
    ++m.sleeps;
    return 0;
}
using off_t = int64_t;
using ssize_t = int64_t;

inline int access(const string& path, int mode) {
    CHECK(path == "/system/bin/recovery" && mode == F_OK);
    return m.faults.count("recovery") ? 0 : -1;
}
inline int open(const string& path, int flags) {
    const int safe = O_CLOEXEC | O_NOFOLLOW;
    if (path == "/data/per_boot") {
        CHECK(flags == (O_DIRECTORY | O_RDONLY | safe));
        return acquire(Directory, "open-dir");
    }
    if (path == "/dev/urandom") {
        CHECK(flags == (O_RDONLY | safe));
        return acquire(Urandom, "open-urandom");
    }
    if (path == "/dev/block/zram0") {
        CHECK(flags == (O_RDWR | safe));
        return acquire(ZramDev, "open-zram");
    }
    if (path == "/dev/loop-control" || path == m.loop_dev_path()) {
        CHECK(flags == (O_RDWR | safe) && m.allocated && !m.named && m.flash_synced);
        if (path == m.loop_dev_path()) {
            if (m.loop_enoent_left > 0) {
                --m.loop_enoent_left;
                errno = ENOENT;
                return -1;
            }
            return acquire(Loop, "open-loop");
        }
        return acquire(Controller, "open-control");
    }
    CHECK(flags == (O_WRONLY | safe));
    if (path == "/proc/sys/vm/extra_free_kbytes") return acquire(ExtraFree, "open-extra-free");
    if (path == "/sys/block/zram0/disksize") return acquire(Disksize, "open-disksize");
    CHECK(path == "/sys/block/zram0/reset");
    return acquire(Reset, "open-reset");
}
inline int openat(int dir, const string& name, int flags, int mode) {
    CHECK(dir == Directory && m.fds.count(dir) && name == "sagit_flash_swap");
    CHECK(flags == (O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW) && mode == 0600);
    if (m.named) return -1;
    const int fd = acquire(File, "create");
    m.named = fd >= 0;
    return fd;
}
inline int unlinkat(int dir, const string& name, int flags) {
    CHECK(dir == Directory && name == "sagit_flash_swap" && !flags && m.named && m.fds.count(File));
    if (m.fails("unlink")) return -1;
    m.named = false;
    return 0;
}
inline int fallocate(int fd, int mode, int64_t offset, int64_t size) {
    CHECK(fd == File && !m.named && !mode && !offset && size == m.expected_flash_bytes);
    if (m.fails("allocate") || m.faults.count("enospc")) {
        errno = m.faults.count("enospc") ? ENOSPC : EIO;
        return -1;
    }
    m.allocated = true;
    return 0;
}
inline ssize_t read(int fd, void* buf, size_t count) {
    CHECK(fd == Urandom && m.fds.count(fd));
    if (m.fails("read-urandom")) return -1;
    auto* p = static_cast<uint8_t*>(buf);
    for (size_t i = 0; i < count; ++i) p[i] = static_cast<uint8_t>(0xA0 + i);
    return static_cast<ssize_t>(count);
}
inline ssize_t pwrite(int fd, const void* buf, size_t count, off_t offset) {
    CHECK(m.fds.count(fd) && offset >= 0 && offset + static_cast<off_t>(count) <= 4096);
    if (fd == ZramDev) {
        if (m.fails("pwrite-zram")) return -1;
        std::memcpy(m.zram_header.data() + offset, buf, count);
        return static_cast<ssize_t>(count);
    }
    CHECK(fd == File && m.allocated && !m.named);
    if (m.fails("pwrite-flash")) return -1;
    std::memcpy(m.flash_header.data() + offset, buf, count);
    return static_cast<ssize_t>(count);
}
inline int fsync(int fd) {
    CHECK(m.fds.count(fd));
    if (fd == ZramDev) {
        if (m.fails("fsync-zram")) return -1;
        m.zram_synced = true;
        return 0;
    }
    CHECK(fd == File);
    if (m.fails("fsync-flash")) return -1;
    m.flash_synced = true;
    return 0;
}
inline int fstat(int fd, stat* st) {
    CHECK(m.fds.count(fd));
    *st = {};
    if (fd == Directory) {
        st->st_mode = m.faults.count("bad-mode") ? 0040777 : 0040710;
        if (m.faults.count("not-directory")) st->st_mode = 0100710;
        st->st_uid = m.faults.count("bad-owner") ? 0 : AID_SYSTEM;
        return m.fails("stat-dir") ? -1 : 0;
    }
    if (fd == File) {
        st->st_mode = m.faults.count("not-regular") ? 0060600 : 0100600;
        st->st_nlink = m.named || m.faults.count("linked");
        st->st_size = m.expected_flash_bytes - m.faults.count("wrong-size");
        st->st_blocks = m.expected_flash_bytes / 512 - m.faults.count("sparse");
        return m.fails("stat-file") ? -1 : 0;
    }
    CHECK(fd == Loop);
    st->st_mode = m.faults.count("not-block") ? 0100600 : 0060600;
    st->st_rdev = ((LOOP_MAJOR + m.faults.count("bad-major")) << 20) |
                  ((static_cast<unsigned>(m.loop_id) << m.loop_shift) + m.faults.count("bad-minor"));
    return m.fails("stat-loop") ? -1 : 0;
}
inline int fstatfs(int fd, statfs* fs) {
    CHECK(fd == Directory);
    fs->f_type = m.faults.count("other-fs") ? 0 : F2FS_SUPER_MAGIC;
    return m.fails("filesystem") ? -1 : 0;
}
inline int fstatvfs(int fd, statvfs* space) {
    CHECK(fd == Directory);
    *space = {m.fragment, m.allocated ? m.after : m.before};
    return m.fails(m.allocated ? "space-after" : "space-before") ? -1 : 0;
}
inline int ioctl(int fd, Request request, fscrypt_policy_v1* policy) {
    CHECK(fd == Directory && request == FS_IOC_GET_ENCRYPTION_POLICY);
    policy->version = m.faults.count("v2") ? 2 : FSCRYPT_POLICY_V1;
    policy->contents_encryption_mode = m.faults.count("content-mode") ? 0 : FSCRYPT_MODE_AES_256_XTS;
    policy->filenames_encryption_mode = m.faults.count("filename-mode") ? 0 : FSCRYPT_MODE_AES_256_CTS;
    std::memcpy(policy->master_key_descriptor, descriptor, sizeof(descriptor));
    return m.fails("policy") ? -1 : 0;
}
inline int ioctl(int fd, Request request, loop_info64* info) {
    CHECK(fd == Loop && request == LOOP_SET_STATUS64 && m.bound);
    CHECK(info->lo_flags == LO_FLAGS_AUTOCLEAR);
    if (m.fails("status")) return -1;
    m.autoclear = true;
    return 0;
}
inline int ioctl(int fd, Request request, unsigned long value) {
    CHECK(m.fds.count(fd));
    if (request == LOOP_CTL_GET_FREE) {
        CHECK(fd == Controller && !value);
        return m.fails("get-loop") ? -1 : m.loop_id;
    }
    CHECK(fd == Loop);
    if (request == LOOP_SET_FD) {
        CHECK(value == File && m.fds.count(File) && !m.bound);
        if (m.fails("bind")) return -1;
        m.bound = true;
        return 0;
    }
    CHECK(m.bound);
    if (request == LOOP_CLR_FD) {
        CHECK(!value && !m.autoclear && !m.flash_swapped);
        if (m.fails("clear")) return -1;
        m.detach();
        return 0;
    }
    CHECK(m.autoclear);
    if (request == LOOP_SET_BLOCK_SIZE) {
        CHECK(value == 4096);
        return m.fails("block-size") ? -1 : 0;
    }
    CHECK(request == LOOP_SET_DIRECT_IO && value == 1 && m.count("block-size") == 1);
    return m.fails("direct") ? -1 : 0;
}
inline int ioctl(int fd, Request request, int value) {
    return ioctl(fd, request, static_cast<unsigned long>(value));
}
inline int swapon(const char* path, int flags) {
    m.swapons.push_back({path, flags});
    CHECK((flags & SWAP_FLAG_DISCARD) == 0);
    if (string(path) == "/dev/block/zram0") {
        CHECK(!m.fds.count(ZramDev) && m.zram_synced);
        CHECK(flags == (SWAP_FLAG_PREFER | 100));
        if (m.fails("swapon-zram")) return -1;
        m.zram_swapped = true;
        return 0;
    }
    CHECK(string(path) == m.loop_dev_path() && m.fds.count(Loop) && m.bound && m.autoclear &&
          m.flash_synced);
    CHECK(flags == (SWAP_FLAG_PREFER | 10));
    if (m.fails("swapon-flash")) return -1;
    m.flash_swapped = true;
    return 0;
}
inline bool fs_mgr_swapon_all(const Fstab& entries) {
    CHECK(m.fds.empty());
    int64_t size = 0;
    for (const auto& entry : entries) {
        if (entry.fs_type == "swap") size = entry.zram_size;
    }
    m.fallback_swaps.push_back(size);
    return !m.fails("fallback-swap");
}
}  // namespace android::init::sagit_memory
