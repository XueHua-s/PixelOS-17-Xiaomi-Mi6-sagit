// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <algorithm>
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
constexpr char status[] = "sys.sagit.memory_expand";
constexpr char setting[] = "persist.sys.sagit.memory_expand";
constexpr char key_ref[] = "/test/per_boot_ref";
constexpr char loop_path[] = "/dev/block/loop17";
constexpr char descriptor[] = {'a', 'b', 0, 'd', 'e', 'f', 'g', 'h'};
enum Fd { Directory = 100, File, Controller, Loop, Backing, Reset };

struct Model {
    std::map<string, string> props{{setting, "1"}, {"ro.product.device", "sagit"},
                                  {"ro.sagit.memory_expand.supported", "true"},
                                  {"sys.boot_completed", "1"}};
    std::set<string> faults;
    std::set<int> fds;
    std::vector<string> calls;
    std::vector<int64_t> swaps;
    string disk = "0\n";
    uint64_t fragment = 4096, before = 5 * GiB / 4096, after = 4 * GiB / 4096;
    bool named = false, allocated = false, bound = false, autoclear = false;
    bool backing = false, active = false;
    unsigned logs = 0;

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
    if (m.fails(stage)) return -1;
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
        if (fd == mock::Loop && m.autoclear && !m.backing) m.detach();
        if (fd == mock::File && !m.bound && !m.named) m.allocated = false;
    }
};

inline string GetProperty(const string& key, const string& fallback) {
    const auto it = m.props.find(key);
    return it == m.props.end() || it->second.empty() ? fallback : it->second;
}
inline bool SetProperty(const string& key, const string& value) {
    CHECK(key == mock::status && m.fds.empty());
    if (m.fails("publish")) return false;
    m.props[key] = value;
    return true;
}
inline bool ReadFileToString(const string& path, string* result) {
    if (path == "/sys/block/zram0/disksize") {
        *result = m.disk;
        return !m.fails("read-size");
    }
    CHECK(path == string("/data") + mock::key_ref);
    result->assign(mock::descriptor, sizeof(mock::descriptor));
    if (m.faults.count("wrong-key")) result->back() = 'z';
    if (m.faults.count("short-key")) result->pop_back();
    return !m.fails("read-key");
}
inline bool WriteStringToFd(const string& value, int fd) {
    CHECK(m.fds.count(fd));
    if (fd == mock::Backing) {
        CHECK(value == mock::loop_path && m.bound && m.autoclear && !m.backing);
        CHECK(m.count("direct") == 1);
        if (m.fails("write-backing")) return false;
        m.backing = true;
    } else {
        CHECK(fd == mock::Reset && value == "1" && m.backing && !m.active);
        CHECK(m.swaps.size() == 1 && m.swaps[0] == 4 * mock::GiB);
        if (m.fails("write-reset")) return false;
        m.backing = false;
        m.disk = "0\n";
        m.detach();
    }
    return true;
}
}  // namespace android::base

// All calls made by the original header resolve inside its own namespace.
namespace android::init::sagit_memory {
using namespace mock;
constexpr int O_RDONLY = 0, O_RDWR = 2, O_WRONLY = 1, O_EXCL = 4, O_CLOEXEC = 8,
              O_NOFOLLOW = 16, O_CREAT = 32, O_DIRECTORY = 64, F_OK = 0;
constexpr int AID_SYSTEM = 1000, LOOP_MAJOR = 7, LO_FLAGS_AUTOCLEAR = 4;
constexpr unsigned F2FS_SUPER_MAGIC = 0xf2f52010;
constexpr unsigned FSCRYPT_POLICY_V1 = 0, FSCRYPT_MODE_AES_256_XTS = 1,
                   FSCRYPT_MODE_AES_256_CTS = 4;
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
inline unsigned major(unsigned device) { return device >> 8; }
inline unsigned minor(unsigned device) { return device & 255; }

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
    if (path == "/dev/loop-control" || path == loop_path) {
        CHECK(flags == (O_RDWR | safe) && m.allocated && !m.named);
        if (path == loop_path) return acquire(Loop, "open-loop");
        return acquire(Controller, "open-control");
    }
    CHECK(flags == (O_WRONLY | safe));
    if (path == "/sys/block/zram0/backing_dev") return acquire(Backing, "open-backing");
    CHECK(path == "/sys/block/zram0/reset");
    return acquire(Reset, "open-reset");
}
inline int openat(int dir, const string& name, int flags, int mode) {
    CHECK(dir == Directory && m.fds.count(dir) && name == "sagit_zram");
    CHECK(flags == (O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW) && mode == 0600);
    if (m.named) return -1;
    const int fd = acquire(File, "create");
    m.named = fd >= 0;
    return fd;
}
inline int unlinkat(int dir, const string& name, int flags) {
    CHECK(dir == Directory && name == "sagit_zram" && !flags && m.named && m.fds.count(File));
    if (m.fails("unlink")) return -1;
    m.named = false;
    return 0;
}
inline int fallocate(int fd, int mode, int64_t offset, int64_t size) {
    CHECK(fd == File && !m.named && !mode && !offset && size == GiB);
    if (m.fails("allocate") || m.faults.count("enospc")) {
        errno = m.faults.count("enospc") ? ENOSPC : EIO;
        return -1;
    }
    m.allocated = true;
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
        st->st_size = GiB - m.faults.count("wrong-size");
        st->st_blocks = GiB / 512 - m.faults.count("sparse");
        return m.fails("stat-file") ? -1 : 0;
    }
    CHECK(fd == Loop);
    st->st_mode = m.faults.count("not-block") ? 0100600 : 0060600;
    st->st_rdev = ((LOOP_MAJOR + m.faults.count("bad-major")) << 8) |
                  (17 + m.faults.count("bad-minor"));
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
        return m.fails("get-loop") ? -1 : 17;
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
        CHECK(!value && !m.autoclear && !m.backing);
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
inline bool fs_mgr_swapon_all(const Fstab& entries) {
    CHECK(m.fds.empty() && !m.active);
    int64_t size = 0;
    for (const auto& entry : entries) {
        if (entry.fs_type == "swap") size = entry.zram_size;
    }
    m.swaps.push_back(size);
    m.disk = std::to_string(size) + "\n";
    m.active = !m.fails(m.swaps.size() == 1 ? "first-swap" : "retry");
    return m.active;
}
}  // namespace android::init::sagit_memory
