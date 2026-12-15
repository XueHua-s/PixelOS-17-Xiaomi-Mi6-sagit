// SPDX-License-Identifier: GPL-2.0-only
// Exercise the checked-out v1 ioctl code with single-threaded VFS stand-ins.
// No filesystem is mounted. This does not test cryptography or VFS locking.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

typedef uint32_t __u32, u32;
typedef uint8_t __u8, u8;
#include "key_api.h"
#ifndef ENOKEY
#define ENOKEY 126
#endif
#define __user
#define EXPORT_SYMBOL_GPL(x)
#define SHA256_DIGEST_SIZE 32
#define DEFINE_MUTEX(x) int x
#define mutex_lock(x) assert(++*(x) == 1)
#define mutex_unlock(x) assert(--*(x) == 0)
#define down_read(x) mutex_lock(x)
#define up_read(x) mutex_unlock(x)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define cmpxchg(p, old, new) __sync_val_compare_and_swap(p, old, new)
#define memzero_explicit(p, n) memset(p, 0, n)
#define crypto_memneq(a, b, n) memcmp(a, b, n)
#define kzalloc(n, flags) calloc(1, n)
#define kzfree free
#define copy_from_user(dst, src, n) (memcpy(dst, src, n), 0)
#define copy_to_user copy_from_user
#define put_user(v, p) (*(p) = (v), 0)
#define file_inode(f) ((f)->node)
#define capable(cap) privileged
static bool privileged;

static bool memchr_inv(const void *data, int c, size_t n) {
    const u8 *raw = data;
    for (size_t i = 0; i < n; i++) if (raw[i] != c) return true;
    return false;
}
// Test keys differ in the first byte. No actual key material is used.
static int fscrypt_sha256(const u8 *raw, size_t n, u8 *digest) {
    assert(n == FS_MAX_KEY_SIZE);
    memcpy(digest, raw, SHA256_DIGEST_SIZE);
    return 0;
}

struct list_head { struct list_head *next, *prev; };
#define LIST_HEAD(h) struct list_head h = {&h, &h}
#define INIT_LIST_HEAD(h) ((h)->next = (h)->prev = (h))
#define list_first_entry(h, type, node) ((type *)((char *)(h)->next - offsetof(type, node)))
static bool list_empty(struct list_head *h) { return h->next == h; }
static void list_add(struct list_head *p, struct list_head *h) {
    p->prev = h; p->next = h->next; h->next->prev = p; h->next = p;
}
static void list_del(struct list_head *p) { p->prev->next = p->next; p->next->prev = p->prev; }
static void list_move_tail(struct list_head *p, struct list_head *h) {
    list_del(p); list_add(p, h->prev);
}
static void list_splice(struct list_head *from, struct list_head *to) {
    while (!list_empty(from)) list_move_tail(from->next, to);
}

struct super_block {
    int s_umount;
    bool s_fscrypt_managed;
    struct fscrypt_legacy_key *s_fscrypt_legacy_keys;
};
struct inode {
    struct super_block *i_sb;
    struct fscrypt_info *i_crypt_info;
    int i_mode, i_state;
};
struct file { struct inode *node; };
struct fscrypt_info {
    struct inode *ci_inode;
    struct list_head ci_legacy_node;
    struct fscrypt_legacy_key *ci_legacy_key;
    u8 ci_master_key[FSCRYPT_KEY_DESCRIPTOR_SIZE];
};
#define I_NEW 1
#define igrab(i) (i)
#define d_find_any_alias(i) NULL
#define shrink_dcache_parent(d) ((void)0)
#define dput(d) ((void)0)
#define d_prune_aliases(i) ((void)0)
#define iput(i) ((void)0)
#define cond_resched() ((void)0)
#define sync_filesystem(sb) 0
#include "legacy_keyring.inc"

int main(void) {
    struct super_block sb = {0}, other = {0};
    struct inode node = {.i_sb = &sb}, second = {.i_sb = &other};
    struct file file = {&node}, different = {&second};
    struct fscrypt_info ci = {0}, pending = {0};
    struct fscrypt_add_key_arg *arg = calloc(1, sizeof(*arg) + FS_MAX_KEY_SIZE);
    assert(arg);
    arg->raw_size = FS_MAX_KEY_SIZE;
    memset(arg->raw, 42, FS_MAX_KEY_SIZE);
    arg->key_spec.type = FSCRYPT_KEY_SPEC_TYPE_DESCRIPTOR;
    struct fscrypt_remove_key_arg remove = {.key_spec = arg->key_spec};
    struct fscrypt_get_key_status_arg status = {.key_spec = arg->key_spec};
    u8 raw[FS_MAX_KEY_SIZE];

    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == -EACCES);
    assert(fscrypt_legacy_ioctl_remove_key(&file, &remove) == -EACCES);
    privileged = true;
    arg->flags = FSCRYPT_ADD_KEY_FLAG_HW_WRAPPED;
    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == -EOPNOTSUPP);
    arg->flags = 0;
    arg->raw_size--;
    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == -EINVAL);
    arg->raw_size++;
    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == 0);
    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == 0);
    assert(sb.s_fscrypt_managed && !other.s_fscrypt_managed);
    assert(!fscrypt_legacy_ioctl_get_key_status(&different, &status));
    assert(status.status == FSCRYPT_KEY_STATUS_ABSENT);
    assert(!fscrypt_legacy_ioctl_get_key_status(&file, &status));
    assert(status.status == FSCRYPT_KEY_STATUS_PRESENT);
    assert(!fscrypt_legacy_get_key(&node, &ci, raw));
    assert(!memcmp(raw, arg->raw, sizeof(raw)));
    assert(fscrypt_legacy_publish(&node, &ci));
    assert(!fscrypt_legacy_get_key(&node, &pending, raw));
    assert(!fscrypt_legacy_ioctl_remove_key(&file, &remove));
    assert(remove.removal_status_flags == FSCRYPT_KEY_REMOVAL_STATUS_FLAG_FILES_BUSY);
    assert(!memchr_inv(ci.ci_legacy_key->raw, 0, sizeof(raw)));
    assert(fscrypt_legacy_revoked(&node));
    assert(!fscrypt_legacy_ioctl_get_key_status(&file, &status));
    assert(status.status == FSCRYPT_KEY_STATUS_INCOMPLETELY_REMOVED);
    assert(fscrypt_legacy_get_key(&node, &pending, raw) == -ENOKEY);
    fscrypt_legacy_put_key(&pending);
    arg->raw[0]++;
    assert(fscrypt_legacy_ioctl_add_key(&file, arg) == -EEXIST);
    arg->raw[0]--;
    assert(!fscrypt_legacy_ioctl_add_key(&file, arg));
    assert(!fscrypt_legacy_revoked(&node));
    node.i_crypt_info = NULL;
    fscrypt_legacy_put_key(&ci);
    assert(!fscrypt_legacy_ioctl_remove_key(&file, &remove));
    assert(!remove.removal_status_flags);
    assert(!fscrypt_legacy_ioctl_get_key_status(&file, &status));
    assert(status.status == FSCRYPT_KEY_STATUS_ABSENT);
    assert(!fscrypt_legacy_ioctl_add_key(&file, arg));
    assert(!fscrypt_legacy_get_key(&node, &ci, raw));
    // Simulate cancellation during derivation followed by the last close.
    assert(!fscrypt_legacy_ioctl_remove_key(&file, &remove));
    assert(remove.removal_status_flags == FSCRYPT_KEY_REMOVAL_STATUS_FLAG_FILES_BUSY);
    assert(!fscrypt_legacy_publish(&node, &ci));
    fscrypt_legacy_put_key(&ci);
    assert(!fscrypt_legacy_ioctl_get_key_status(&file, &status));
    assert(status.status == FSCRYPT_KEY_STATUS_ABSENT && !sb.s_fscrypt_legacy_keys);
    assert(!fscrypt_legacy_ioctl_add_key(&file, arg));
    assert(!fscrypt_legacy_get_key(&node, &ci, raw));
    fscrypt_legacy_destroy_keys(&sb);
    assert(!fscrypt_legacy_publish(&node, &ci));
    fscrypt_legacy_put_key(&ci);
    assert(!sb.s_fscrypt_legacy_keys && !sb.s_umount && !change_lock && !keys_lock);
    free(arg);
}
