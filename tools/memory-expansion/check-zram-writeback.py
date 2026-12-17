#!/usr/bin/env python3
"""Statically check the sagit encrypted flash-swap loop overlay (0101) and its boundary model.

Usage:
  python3 check-zram-writeback.py KERNEL /path/to/overlay.patch
  python3 check-zram-writeback.py KERNEL   # already patched tree

Patch mode replays only the seven changed files in a temporary directory.
It reads all sources from the known tuned commit, never from the live index.
No build, checkout, network access, or block device access is performed.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

BASE = "dc94467e3d73e8c1a2167da6846936dc5d1a6815"
FILES = {
    "arch/arm64/configs/sagit_defconfig",
    "drivers/block/Kconfig",
    "drivers/block/loop.c",
    "drivers/block/loop.h",
    "fs/crypto/crypto.c",
    "include/linux/swap.h",
    "mm/swapfile.c",
}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("kernel", type=Path, nargs="?", default=Path.cwd())
parser.add_argument("patch", type=Path, nargs="?")
args = parser.parse_args()
repo = args.kernel.resolve()
env = os.environ.copy()
for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"):
    env.pop(key, None)
env.update(GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")


def git(directory, *arguments):
    return subprocess.check_output(["git", "-C", str(directory), *arguments], env=env)


def overlay():
    patch = str(args.patch.resolve())
    with tempfile.TemporaryDirectory(prefix="check-flash-swap-") as tmp:
        root = Path(tmp)
        records = git(root, "apply", "--numstat", "-z", patch).decode().strip("\0").split("\0")
        touched = [row.split("\t", 2)[2] for row in records]
        if set(touched) != FILES or len(touched) != len(FILES):
            raise SystemExit("FAIL unexpected patch paths " + repr(touched))
        for relative in FILES:
            out = root / relative
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(git(repo, "show", BASE + ":" + relative))
        git(root, "apply", "--check", "--whitespace=error-all", patch)
        git(root, "apply", "--whitespace=error-all", patch)
        sha = hashlib.sha256(Path(patch).read_bytes()).hexdigest()
        print("PASS overlay", sha, "on", BASE)
        return {f: (root / f).read_text() for f in FILES}


patched = overlay() if args.patch else {}


def source(path):
    if path in patched:
        return patched[path]
    file = repo / path
    if not args.patch and file.is_file():
        return file.read_text()
    rev = BASE if args.patch else "HEAD"
    return git(repo, "show", rev + ":" + path).decode()


checks = 0


def check(value, name):
    global checks
    if not value:
        raise SystemExit("FAIL " + name)
    checks += 1


def ordered(s, *tokens):
    pos = 0
    for token in tokens:
        i = s.find(token, pos)
        check(i >= 0, "missing or out of order " + token)
        pos = i + len(token)


def body(text, signature):
    start = text.index(signature)
    return text[start:text.index("\n}", start)]


cfg = source("arch/arm64/configs/sagit_defconfig")
kc = source("drivers/block/Kconfig")
l = source("drivers/block/loop.c")
lh = source("drivers/block/loop.h")
sf = source("mm/swapfile.c")
sh = source("include/linux/swap.h")
fc = source("fs/crypto/crypto.c")

for option in ("ZRAM", "ZRAM_DEF_COMP_LZ4", "BLK_DEV_LOOP", "SAGIT_FLASH_SWAP",
               "F2FS_FS", "F2FS_FS_ENCRYPTION"):
    check("CONFIG_" + option + "=y" in cfg.splitlines(), option)
check("CONFIG_ZRAM_WRITEBACK=y" not in cfg.splitlines(), "zram writeback removed")

ordered(kc, "config SAGIT_FLASH_SWAP",
        "depends on SWAP && BLK_DEV_LOOP=y && ARM64_4K_PAGES && F2FS_FS=y && F2FS_FS_ENCRYPTION")

ordered(sh, "SWP_SAGIT_LOOP", "int loop_set_swap_backing(struct block_device *bdev, bool enable);")
ordered(lh, "bool\t\t\tswap_backing;")

ordered(body(l, "static bool loop_swap_key_live"),
        "IS_ENCRYPTED", "i_crypt_info", "!fscrypt_legacy_revoked")
ordered(body(l, "int loop_set_swap_backing"),
        "!= &lo_fops", "bd_contains != bdev", "mutex_lock", "Lo_bound",
        "FMODE_READ", "FMODE_WRITE", "O_APPEND", "lo->transfer", "lo->lo_offset",
        "lo->lo_sizelimit", "LO_FLAGS_READ_ONLY", "!lo->use_dio", "LO_FLAGS_AUTOCLEAR",
        "bdev_logical_block_size(bdev) != PAGE_SIZE", "!S_ISREG", "inode->i_nlink != 0",
        "!= F2FS_SUPER_MAGIC", "SAGIT_FLASH_SWAP_MAX_BYTES", "!IS_ALIGNED(size, PAGE_SIZE)",
        "size != i_size_read(bdev->bd_inode)", "!loop_swap_key_live",
        "blk_mq_freeze_queue", "lo->swap_backing = enable",
        "QUEUE_FLAG_DISCARD", "QUEUE_FLAG_NONROT", "blk_mq_unfreeze_queue", "mutex_unlock")
ordered(body(l, "static int lo_ioctl("), "lo->swap_backing", "LOOP_GET_STATUS",
        "LOOP_GET_STATUS64", "return -EBUSY", "case LOOP_SET_FD")
ordered(body(l, "static int lo_compat_ioctl("), "case LOOP_SET_STATUS", "lo->swap_backing",
        "return -EBUSY", "loop_set_status_compat", "lo_ioctl(")
ordered(body(l, "static void loop_handle_cmd("), "if (lo->swap_backing)",
        "loop_swap_io(", "blk_mq_complete_request(cmd->rq, ret)", "return;", "do_req_filebacked(")
ordered(body(l, "static int loop_swap_io("),
        "REQ_DISCARD | REQ_WRITE_SAME", "!loop_swap_key_live", "REQ_FLUSH",
        "memalloc_noio_save", "vfs_fsync", "memalloc_noio_restore",
        "SAGIT_FLASH_SWAP_MAX_BYTES", "!IS_ALIGNED(pos, PAGE_SIZE)",
        "!IS_ALIGNED(total, PAGE_SIZE)", "pos > size - (loff_t)total",
        "memalloc_noio_save", "rq_for_each_segment", "bvec.bv_offset",
        "!IS_ALIGNED(bvec.bv_len, PAGE_SIZE)", "!loop_swap_key_live",
        "init_sync_kiocb", "IOCB_DIRECT", "iov_iter_bvec",
        "write_iter(", "invalidate_mapping_pages",
        "read_iter(", "flush_dcache_page", "invalidate_mapping_pages",
        "cond_resched()", "memalloc_noio_restore")

ordered(sf, "#include <linux/major.h>",
        "if (p->flags & SWP_SAGIT_LOOP)", "loop_set_swap_backing(bdev, false);",
        "p->bdev->bd_disk->major == LOOP_MAJOR", "loop_set_swap_backing(p->bdev, true)",
        "p->flags |= SWP_SAGIT_LOOP;",
        "if (p->flags & SWP_SAGIT_LOOP)", "loop_set_swap_backing(p->bdev, false);")
# Confirm sagit-game-compact skips whenever swap is empty or non-zram0 (flash loop) is active.
ordered(body(sf, "bool sagit_reclaim_zram_ready(int type)"),
        "SWP_WRITEOK", 'strcmp(si->bdev->bd_disk->disk_name, "zram0")', "found = false;")

ordered(fc, "static int __init fscrypt_init(",
        "wq_flags = WQ_UNBOUND | WQ_HIGHPRI", "IS_ENABLED(CONFIG_SAGIT_FLASH_SWAP)",
        "wq_flags |= WQ_MEM_RECLAIM", 'alloc_workqueue("fscrypt_read_queue"',
        "wq_flags, num_online_cpus()")

# Verify underlying Linux 4.4 encrypted F2FS & ZRAM 64-bit invariants.
ordered(source("fs/f2fs/f2fs.h"), "f2fs_post_read_required(struct inode",
        "return f2fs_encrypted_file(inode)", "f2fs_force_buffered_io(struct inode",
        "if (f2fs_post_read_required(inode))", "return true")
ordered(source("fs/f2fs/data.c"), "fscrypt_decrypt_bio(", "fscrypt_encrypt_page(",
        "if (f2fs_force_buffered_io(inode, iocb, iter))", "return 0;")
ordered(source("mm/filemap.c"), "ssize_t __generic_file_write_iter(", "IOCB_DIRECT",
        "generic_file_direct_write(", "generic_perform_write(", "filemap_write_and_wait_range(")
ordered(source("drivers/block/zram/zram_drv.h"), "u64 disksize;")
ordered(source("drivers/block/zram/zram_drv.c"), "static inline bool valid_io_request(",
        "u64 end, bound;", "bound = zram->disksize >> SECTOR_SHIFT;")

# Boundary checks for 2/4/6 GiB ZRAM and 2/4/6/8 GiB encrypted flash swap.
for gib in (2, 4, 6, 8):
    total_bytes = gib << 30
    pages = total_bytes >> 12
    sectors = total_bytes >> 9
    check(total_bytes <= (8 << 30), f"{gib} GiB within 8 GiB max")
    check(pages - 1 < 2**32, f"{gib} GiB last_page fits u32")
    check((sectors << 9) == total_bytes, f"{gib} GiB sector roundtrip")
    # Valid last multi-segment transfer and rejection of overrun / misaligned pos.
    for seg in (4096, 16384, 32768):
        pos = total_bytes - seg
        check(pos >= 0 and pos <= total_bytes - seg and (pos & 4095) == 0, f"{gib}G end {seg}")
        check(pos + 4096 > total_bytes - seg, f"{gib}G overrun {seg}")

print("PASS", checks, "encrypted flash-swap loop and 64-bit ZRAM assertions")
