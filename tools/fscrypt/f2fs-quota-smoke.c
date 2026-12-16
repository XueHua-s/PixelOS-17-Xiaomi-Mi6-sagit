/*
 * Test Android's v1 fscrypt ABI with a public fixture on a disposable F2FS
 * loop mount. Run only via the associated recovery tmpfs test harness.
 * No data, key or path is taken from the installed system.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fscrypt.h>
#include <linux/magic.h>
#include <linux/major.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/quota.h>
#include <sys/syscall.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <unistd.h>

static void fail(int line, const char *test)
{
    int saved = errno;
    fprintf(stderr, "FAIL line %d: %s (errno %d: %s)\n", line, test, saved, strerror(saved));
    exit(EXIT_FAILURE);
}
#define CHECK(test) do { if (!(test)) fail(__LINE__, #test); } while (0)

/* Require a kernel-reported loop device backed by our /tmp/sagitfs.XXXXXX/empty.img. */
static int fixture(const char *loop)
{
    struct statfs fs;
    struct stat st;
    char cwd[128], source[128], expected[128], sys[128];
    CHECK(getcwd(cwd, sizeof(cwd)) != NULL);
    const char prefix[] = "/tmp/sagitfs.";
    CHECK(!strncmp(cwd, prefix, sizeof(prefix)-1));
    char *p = cwd + sizeof(prefix)-1;
    CHECK(strspn(p, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") == 6);
    CHECK(!strcmp(p + 6, "/rw"));
    p[6] = '\0';
    CHECK(statfs(cwd, &fs) == 0 && fs.f_type == TMPFS_MAGIC);
    CHECK(snprintf(expected, sizeof(expected), "%s/empty.img", cwd) < (int)sizeof(expected));
    CHECK(lstat(expected, &st) == 0 && S_ISREG(st.st_mode) && st.st_size == 536870912);
    int dir = open(".", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    CHECK(dir >= 0 && fstat(dir, &st) == 0 && major(st.st_dev) == LOOP_MAJOR);
    dev_t dev = st.st_dev;
    CHECK(lstat(loop, &st) == 0 && S_ISBLK(st.st_mode) && st.st_rdev == dev);
    CHECK(fstatfs(dir, &fs) == 0 && (unsigned int)fs.f_type == F2FS_SUPER_MAGIC);
    CHECK(snprintf(sys, sizeof(sys), "/sys/dev/block/%u:%u/loop/backing_file",
                   (unsigned int)major(dev), (unsigned int)minor(dev)) < (int)sizeof(sys));
    int f = open(sys, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    CHECK(f >= 0);
    ssize_t n = read(f, source, sizeof(source)-1);
    CHECK(n > 1 && source[n-1] == '\n' && close(f) == 0);
    source[n-1] = '\0';
    CHECK(!strcmp(source, expected));
    return dir;
}

static const unsigned char desc[FSCRYPT_KEY_DESCRIPTOR_SIZE] = {'s','a','g','i','t','T','m','p'};
static void spec(struct fscrypt_key_specifier *s)
{
    s->type = FSCRYPT_KEY_SPEC_TYPE_DESCRIPTOR;
    memcpy(s->u.descriptor, desc, sizeof(desc));
}

static unsigned int status(int dir)
{
    struct fscrypt_get_key_status_arg arg = {0};
    spec(&arg.key_spec);
    CHECK(ioctl(dir, FS_IOC_GET_ENCRYPTION_KEY_STATUS, &arg) == 0);
    return arg.status;
}

static void add(int dir)
{
    struct fscrypt_add_key_arg *a = calloc(1, sizeof(*a) + FSCRYPT_MAX_KEY_SIZE);
    CHECK(a);
    spec(&a->key_spec);
    a->raw_size = FSCRYPT_MAX_KEY_SIZE;
    for (int i = 0; i < FSCRYPT_MAX_KEY_SIZE; i++) a->raw[i] = (unsigned char)(i + 1);
    CHECK(ioctl(dir, FS_IOC_ADD_ENCRYPTION_KEY, a) == 0);
    free(a);
    CHECK(status(dir) == FSCRYPT_KEY_STATUS_PRESENT);
}

static void drop(int dir)
{
    struct fscrypt_remove_key_arg a = {0};
    spec(&a.key_spec);
    CHECK(ioctl(dir, FS_IOC_REMOVE_ENCRYPTION_KEY, &a) == 0);
    unsigned int s = status(dir);
    CHECK(s == FSCRYPT_KEY_STATUS_ABSENT || (s == FSCRYPT_KEY_STATUS_INCOMPLETELY_REMOVED &&
           (a.removal_status_flags & FSCRYPT_KEY_REMOVAL_STATUS_FLAG_FILES_BUSY)));
    printf("REMOVE flags=%u status=%u\n", a.removal_status_flags, s);
}

/* Inspect only the loop device matched against ".", never enable or change quotas. */
static void sample(int dir, const char *loop, struct dqblk results[MAXQUOTAS])
{
    CHECK(syscall(__NR_syncfs, dir) == 0);
    for (int kind = USRQUOTA; kind <= PRJQUOTA; kind++) {
        unsigned int fmt = 0;
        int fmt_cmd = (int)QCMD((unsigned int)Q_GETFMT, kind);
        int get_cmd = (int)QCMD((unsigned int)Q_GETQUOTA, kind);
        int r = quotactl(fmt_cmd, loop, 0, (char *)&fmt);
        if (r != 0) {
            int err = errno;
            fprintf(stderr, "quota type %d, Q_GETFMT returned %d\n", kind, r);
            errno = err;
            fail(__LINE__, "Q_GETFMT");
        }
        CHECK(fmt == QFMT_VFS_V1);
        CHECK(quotactl(get_cmd, loop, 0, (char *)&results[kind]) == 0);
        CHECK((results[kind].dqb_valid & QIF_USAGE) == QIF_USAGE);
        printf("quota type %d format %u bytes %llu inodes %llu\n",
               kind, fmt, (unsigned long long)results[kind].dqb_curspace,
               (unsigned long long)results[kind].dqb_curinodes);
    }
}

int main(int argc, char **argv)
{
    CHECK(argc == 3 && (!strcmp(argv[1], "write") || !strcmp(argv[1], "read")));
    const int create = !strcmp(argv[1], "write");
    const int dir = fixture(argv[2]);
    CHECK(!getuid() && !getgid());
    CHECK(status(dir) == FSCRYPT_KEY_STATUS_ABSENT);
    if (create) CHECK(mkdirat(dir, "fixture", 0700) == 0);
    int d = openat(dir, "fixture", O_DIRECTORY|O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    CHECK(d >= 0);
    const char *file = "sagit-encrypted-sample";
    struct fscrypt_policy_v1 policy = {
        .version = FSCRYPT_POLICY_V1,
        .contents_encryption_mode = FSCRYPT_MODE_AES_256_XTS,
        .filenames_encryption_mode = FSCRYPT_MODE_AES_256_CTS,
        .flags = FSCRYPT_POLICY_FLAGS_PAD_4
    }, got = {0};
    memcpy(policy.master_key_descriptor, desc, sizeof(desc));
    if (!create) {
        int n = openat(d, file, O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        int err = errno;
        if (n >= 0 || (err != ENOKEY && err != ENOENT && err != EACCES))
            fail(__LINE__, "plaintext lookup before provisioning");
        printf("lookup errno=%d\n", err);
        puts("PASS plaintext lookup denied before test key was added");
    }
    add(dir);
    if (create) CHECK(ioctl(d, FS_IOC_SET_ENCRYPTION_POLICY, &policy) == 0);
    CHECK(ioctl(d, FS_IOC_GET_ENCRYPTION_POLICY, &got) == 0);
    CHECK(!memcmp(&policy, &got, sizeof(policy)));
    unsigned char payload[8192], actual[8192];
    for (int i = 0; i < (int)sizeof(payload); i++) payload[i] = (unsigned char)(i*37 + i/17);
    struct dqblk before[MAXQUOTAS] = {0}, after[MAXQUOTAS] = {0};
    sample(dir, argv[2], before);
    if (create) {
        int fd = openat(d, file, O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW, 0600);
        CHECK(fd >= 0);
        CHECK(write(fd, payload, sizeof(payload)) == (ssize_t)sizeof(payload));
        CHECK(fsync(fd) == 0 && close(fd) == 0);
        CHECK(fsync(d) == 0);
    }
    int fd = openat(d, file, O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    CHECK(fd >= 0);
    CHECK(read(fd, actual, sizeof(actual)) == (ssize_t)sizeof(actual));
    CHECK(!memcmp(payload, actual, sizeof(actual)));
    CHECK(close(fd) == 0);
    if (!create) CHECK(unlinkat(d, file, 0) == 0);
    CHECK(close(d) == 0);
    sample(dir, argv[2], after);
    for (int kind = USRQUOTA; kind <= PRJQUOTA; kind++) {
        struct dqblk *small = create ? &before[kind] : &after[kind];
        struct dqblk *large = create ? &after[kind] : &before[kind];
        CHECK(large->dqb_curspace >= small->dqb_curspace + sizeof(payload));
        CHECK(large->dqb_curinodes == small->dqb_curinodes + 1);
    }
    puts("PASS user, group, project quota accounting");
    drop(dir);
    CHECK(close(dir) == 0);
    printf("PASS fscrypt v1 XTS/CTS %s 8192 bytes\n", argv[1]);
    return EXIT_SUCCESS;
}
