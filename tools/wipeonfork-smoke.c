/*
 * Standalone AArch64 Linux test for sagit (4 KiB pages), no libc, no dynamic loader.
 * clang --target=aarch64-linux-android -O2 -ffreestanding -fno-builtin \
 *   -fno-stack-protector -fno-pic -nostdlib -static -fuse-ld=lld \
 *   -Wl,-e,_start -Wl,--no-dynamic-linker -o wipeonfork-smoke wipeonfork-smoke.c
 */
#if !defined(__aarch64__) || !defined(__linux__)
#error Use AArch64 Linux or Android Clang
#endif

enum {
        NR_write = 64, NR_exit = 93, NR_prctl = 167, NR_clone = 220,
        NR_mmap = 222, NR_madvise = 233, NR_wait4 = 260,
        PAGE = 4096, LEN = 1024, WIPE = 18, KEEP = 19,
        PR_SET_VMA = 0x53564d41, PR_SET_VMA_ANON_NAME = 0,
        SIGCHLD = 17, EINVAL = 22, EINTR = 4, RW = 3,
        SHARED = 1, PRIVATE = 2, ANON = 32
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

static long spawn(void)
{
        long pid = call(NR_clone, SIGCHLD, 0, 0, 0, 0, 0);
        REQUIRE(pid >= 0, 30, "clone");
        return pid;
}

static void join(long pid)
{
        int status = 0;
        long ret;
        do {
                ret = call(NR_wait4, pid, (long)&status, 0, 0, 0, 0);
        } while (ret == -EINTR);
        REQUIRE(ret == pid, 31, "wait4");
        REQUIRE(!(status & 0xff), 32, "child terminated by signal");
        if (status) quit((status >> 8) & 0xff);
}

static long advice(long p, long cmd)
{
        return call(NR_madvise, p, LEN, cmd, 0, 0, 0);
}

/* Verify the entire page including the portion beyond the 1024-byte request. */
static int matches(long middle, unsigned char expected)
{
        volatile unsigned char *p = (volatile unsigned char *)middle;
        for (int i = 0; i < PAGE; ++i)
                if (p[i - PAGE] != 0x5a || p[i] != expected || p[i + PAGE] != 0x5a)
                        return 0;
        return 1;
}

__attribute__((noreturn)) void _start(void)
{
        long base = call(NR_mmap, 0, 3 * PAGE, RW, ANON | PRIVATE, -1, 0);
        REQUIRE(base > 0, 10, "private mmap");
        long mid = base + PAGE;
        volatile unsigned char *p = (volatile unsigned char *)base;
        for (int i = 0; i < 3 * PAGE; ++i) p[i] = 0x5a;

        long ret = advice(mid, WIPE);
        REQUIRE(ret != -EINVAL, 11, "MADV_WIPEONFORK returned EINVAL");
        REQUIRE(ret == 0, 12, "MADV_WIPEONFORK");
        REQUIRE(call(NR_prctl, PR_SET_VMA, PR_SET_VMA_ANON_NAME, mid, LEN,
                     (long)"arc4random data", 0) == 0, 13, "PR_SET_VMA_ANON_NAME");
        REQUIRE(matches(mid, 0x5a), 14, "parent contents before fork");

        long child = spawn();
        if (!child) {
                REQUIRE(matches(mid, 0), 15, "child zero page or boundaries");
                for (int i = PAGE; i < 2 * PAGE; ++i) p[i] = 0xa5;
                long grandchild = spawn();
                if (!grandchild) {
                        REQUIRE(matches(mid, 0), 16, "grandchild zero page or boundaries");
                        quit(0);
                }
                join(grandchild);
                REQUIRE(matches(mid, 0xa5), 17, "child contents after grandchild");
                quit(0);
        }
        join(child);
        REQUIRE(matches(mid, 0x5a), 18, "parent contents after fork");
        REQUIRE(advice(mid, KEEP) == 0, 19, "MADV_KEEPONFORK");
        child = spawn();
        if (!child) {
                REQUIRE(matches(mid, 0x5a), 20, "ordinary inheritance after KEEP");
                p[PAGE] = 0xb6;
                quit(0);
        }
        join(child);
        REQUIRE(matches(mid, 0x5a), 21, "parent COW after KEEP");
        REQUIRE(advice(mid + 1, WIPE) == -EINVAL, 22, "unaligned address accepted");
        long shared = call(NR_mmap, 0, PAGE, RW, ANON | SHARED, -1, 0);
        REQUIRE(shared > 0, 23, "shared mmap");
        REQUIRE(advice(shared, WIPE) == -EINVAL, 24, "shared mapping accepted");
        SAY("PASS wipeonfork name rounding child grandchild boundaries parent keep cow invalid\n");
        quit(0);
}
