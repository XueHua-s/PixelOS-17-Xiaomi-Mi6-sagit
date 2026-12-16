// SPDX-License-Identifier: Apache-2.0
// Check the sagit health HAL's built-in power-supply filter on a private socket pair.
#define _GNU_SOURCE
#include <errno.h>
#include <linux/bpf.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>

// Generated at build time from the reviewed skfilter/power_supply section only.
#include "fixture.h"

#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
_Static_assert(sizeof(struct bpf_insn) == 8, "unexpected BPF instruction width");
_Static_assert(COUNT(health_program) > 0 && COUNT(health_program) <= 4096,
               "invalid health filter size for the sagit kernel");

enum { MAX_EVENT = 384, LOAD_FAILED = 1, SOCKET_FAILED = 2, BEHAVIOR_FAILED = 3 };
static char verifier_log[0xfffff];

static int load_health_filter(void) {
    static const char license[] = "Apache 2.0";
    union bpf_attr req = {0};
    req.prog_type = BPF_PROG_TYPE_SOCKET_FILTER;
    req.insn_cnt = COUNT(health_program);
    req.insns = (uintptr_t)health_program;
    req.license = (uintptr_t)license;
    // Match the Android loader's KVER encoding, including the full sublevel.
    req.kern_version = (4U << 24) | (4U << 16) | 302U;
    req.log_level = 1;
    req.log_buf = (uintptr_t)verifier_log;
    req.log_size = sizeof(verifier_log);
    strlcpy(req.prog_name, "skfilter_power_supply", sizeof(req.prog_name));

    int fd = (int)syscall(SYS_bpf, BPF_PROG_LOAD, &req, sizeof(req));
    if (fd < 0) {
        int err = errno;
        fprintf(stderr, "FAIL BPF_PROG_LOAD errno=%d (%s)\n", err, strerror(err));
        fwrite(verifier_log, 1, strnlen(verifier_log, sizeof(verifier_log)), stderr);
    } else {
        printf("PASS BPF_PROG_LOAD name=%s insns=%u\n", req.prog_name, req.insn_cnt);
        fflush(stdout);
    }
    return fd;
}

// AF_UNIX datagram sends enqueue synchronously. A pass must preserve every byte.
static int check_event(const int pair[2], const char *label, size_t offset,
                       const char *tail, size_t tail_size, bool keep) {
    unsigned char sent[MAX_EVENT], received[MAX_EVENT];
    if (offset > sizeof(sent) || tail_size > sizeof(sent) - offset) return BEHAVIOR_FAILED;
    memset(sent, 'x', offset);
    memcpy(sent + offset, tail, tail_size);
    size_t size = offset + tail_size;
    ssize_t n;
    do {
        n = send(pair[0], sent, size, MSG_NOSIGNAL);
    } while (n < 0 && errno == EINTR);
    if (n != (ssize_t)size) {
        fprintf(stderr, "FAIL send %s offset=%zu (%s)\n", label, offset,
                n < 0 ? strerror(errno) : "short send");
        return SOCKET_FAILED;
    }
    do {
        n = recv(pair[1], received, sizeof(received), MSG_DONTWAIT | MSG_TRUNC);
    } while (n < 0 && errno == EINTR);
    if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {
        perror("recv");
        return SOCKET_FAILED;
    }
    if (keep ? (n == (ssize_t)size && !memcmp(received, sent, size)) : n < 0) return 0;
    fprintf(stderr, "FAIL %s offset=%zu size=%zu expected=%s received=%zd\n",
            label, offset, size, keep ? "intact" : "drop", n);
    return BEHAVIOR_FAILED;
}

// Lengths exclude C's implicit terminator. Only explicit NULs go on the wire.
#define EVENT(label, offset, tail, keep) \
    { label, offset, tail, sizeof(tail) - 1, keep }
#define POWER "\0SUBSYSTEM=power_supply\0"
#define OTHER "\0SUBSYSTEM=block\0ACTION=change\0"
#define UEVENT "change@/devices/platform/battery\0ACTION=change\0DEVPATH=/devices/platform/battery"

static int check_behavior(const int pair[2]) {
    static const struct {
        const char *label;
        size_t offset;
        const char *tail;
        size_t size;
        bool keep;
    } cases[] = {
        EVENT("positive control", 0, UEVENT POWER "POWER_SUPPLY_ONLINE=1\0", true),
        EVENT("negative control", 0, UEVENT "\0SUBSYSTEM=block\0SEQNUM=2\0", false),
        EVENT("short packet", 0, "a", true),
        EVENT("short marker", 32, "\0SUBSYSTEM", true),
        EVENT("missing value", 32, "\0SUBSYSTEM=", false),
        EVENT("unterminated value", 32, "\0SUBSYSTEM=power_supply", false),
        EVENT("wrong terminator", 32, "\0SUBSYSTEM=power_supplyX\0", false),
        EVENT("wrong case", 32, "\0SUBSYSTEM=Power_supply\0", false),
        EVENT("missing separator", 32, "SUBSYSTEM=block\0ACTION=change\0", true),
        EVENT("first marker wins", 33, OTHER POWER, false),
        EVENT("later marker ignored", 33, POWER OTHER, true),
        EVENT("short last marker", 255, "\0SUBSYSTEM", true),
        EVENT("short last value", 255, "\0SUBSYSTEM=usb\0", false),
        EVENT("no marker", 280, "ACTION=change\0", true),
    };
    for (size_t i = 0; i < COUNT(cases); ++i) {
        int rc = check_event(pair, cases[i].label, cases[i].offset, cases[i].tail,
                             cases[i].size, cases[i].keep);
        if (rc) {
            if (i == 1 && rc == BEHAVIOR_FAILED)
                fputs("Negative control reached AF_UNIX. Check filter semantics and whether "
                      "this kernel filters UNIX datagrams. Behavior unverified.\n", stderr);
            return rc;
        }
    }
    // The original scan tests the NUL before SUBSYSTEM= at offsets [32, 256).
    for (size_t i = 31; i <= 256; ++i) {
        int rc = check_event(pair, "power_supply", i, POWER, sizeof(POWER) - 1, true);
        if (rc) return rc;
        rc = check_event(pair, "block", i, OTHER, sizeof(OTHER) - 1, i < 32 || i >= 256);
        if (rc) return rc;
    }
    printf("PASS health filter behavior, %zu private AF_UNIX datagrams\n",
           COUNT(cases) + 2 * (256 - 31 + 1));
    return 0;
}

int main(int argc, char **argv) {
    (void)argv;
    if (argc != 1) {
        fputs("No arguments accepted.\n", stderr);
        return 64;
    }
    int fd = load_health_filter();
    if (fd < 0) return LOAD_FAILED;
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0, pair)) {
        perror("socketpair");
        close(fd);
        return SOCKET_FAILED;
    }
    int rc = SOCKET_FAILED;
    if (setsockopt(pair[1], SOL_SOCKET, SO_ATTACH_BPF, &fd, sizeof(fd))) {
        perror("SO_ATTACH_BPF");
    } else {
        rc = check_behavior(pair);
    }
    close(pair[0]);
    close(pair[1]);
    close(fd);
    return rc;
}
