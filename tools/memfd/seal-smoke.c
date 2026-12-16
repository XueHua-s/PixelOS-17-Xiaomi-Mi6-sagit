/*
 * Standalone AArch64 Linux test for sagit (4 KiB pages), no libc, no dynamic loader.
 * clang --target=aarch64-linux-android -O2 -ffreestanding -fno-builtin \
 *   -fno-stack-protector -fno-pic -nostdlib -static -fuse-ld=lld \
 *   -Wl,-e,_start -Wl,--no-dynamic-linker -o seal-smoke seal-smoke.c
 */
#if !defined(__aarch64__) || !defined(__linux__)
#error Use AArch64 Linux or Android Clang
#endif

enum {
        NR_fcntl = 25, NR_ftruncate = 46, NR_fallocate = 47, NR_write = 64,
        NR_exit = 93, NR_mmap = 222, NR_mprotect = 226, NR_memfd_create = 279,
        PAGE = 4096, READ = 1, RW = 3, SHARED = 1, PRIVATE = 2,
        ADD = 1033, GET = 1034, ALLOW_SEALING = 2, FUTURE_WRITE = 16,
        KEEP_SIZE = 1, PUNCH_HOLE = 2, EPERM = 1, EACCES = 13
};

static inline long call(long n, long a, long b, long c, long d, long e, long f)
{
        register long x8 __asm__("x8") = n;
        register long x0 __asm__("x0") = a;
        register long x1 __asm__("x1") = b;
        register long x2 __asm__("x2") = c;
        register long x3 __asm__("x3") = d;
        register long x4 __asm__("x4") = e;
        register long x5 __asm__("x5") = f;
        __asm__ volatile("svc #0" : "+r"(x0)
                         : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                         : "memory", "cc");
        return x0;
}

#define SAY(msg) (void)call(NR_write, 1, (long)(msg), sizeof(msg)-1, 0, 0, 0)
#define REQUIRE(cond, code, msg) do { if (!(cond)) { SAY("FAIL " msg "\n"); quit(code); } } while (0)

static __attribute__((noreturn)) void quit(int status)
{
        call(NR_exit, status, 0, 0, 0, 0, 0);
        __builtin_unreachable();
}

static long map(long fd, long prot, long flags)
{
        return call(NR_mmap, 0, PAGE, prot, flags, fd, 0);
}

/* Nothing survives process exit. Only the anonymous test file is changed. */
void _start(void)
{
        long fd = call(NR_memfd_create, (long)"sagit-test", ALLOW_SEALING, 0, 0, 0, 0);
        REQUIRE(fd >= 0, 10, "memfd_create");
        REQUIRE(call(NR_ftruncate, fd, PAGE, 0, 0, 0, 0) == 0, 11, "size");
        long before = map(fd, RW, SHARED);
        REQUIRE(before > 0, 12, "original mapping");
        *(volatile char *)before = 1;
        REQUIRE(call(NR_fallocate, fd, PUNCH_HOLE | KEEP_SIZE, 0, PAGE, 0, 0) == 0,
                13, "control punch");
        REQUIRE(*(volatile char *)before == 0, 14, "control read");
        REQUIRE(call(NR_write, fd, (long)"x", 1, 0, 0, 0) == 1, 15, "control write");
        REQUIRE(call(NR_fcntl, fd, ADD, FUTURE_WRITE, 0, 0, 0) == 0, 16, "seal");
        REQUIRE(call(NR_fcntl, fd, GET, 0, 0, 0, 0) == FUTURE_WRITE, 17, "read seals");
        REQUIRE(call(NR_write, fd, (long)"y", 1, 0, 0, 0) == -EPERM, 18, "write allowed");
        REQUIRE(call(NR_fallocate, fd, PUNCH_HOLE | KEEP_SIZE, 0, PAGE, 0, 0) == -EPERM,
                19, "punch allowed");
        REQUIRE(map(fd, RW, SHARED) == -EPERM, 20, "writable mapping allowed");
        long ro = map(fd, READ, SHARED);
        REQUIRE(ro > 0, 21, "read-only mapping");
        REQUIRE(call(NR_mprotect, ro, PAGE, RW, 0, 0, 0) == -EACCES, 22, "mprotect allowed");
        *(volatile char *)before = 42;
        REQUIRE(*(volatile char *)ro == 42, 23, "old writer");
        long cow = map(fd, RW, PRIVATE);
        REQUIRE(cow > 0, 24, "private mapping");
        *(volatile char *)cow = 99;
        REQUIRE(*(volatile char *)cow == 99 && *(volatile char *)ro == 42, 25, "private data");
        SAY("PASS FUTURE_WRITE shared reader, old writer, COW, write, punch, mmap, mprotect\n");
        quit(0);
}
