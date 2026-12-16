#!/usr/bin/env python3
"""Statically check the tuned zram overlay and exercise its state model.

Usage:
  python3 check-zram-writeback.py KERNEL /path/to/overlay.patch
  python3 check-zram-writeback.py KERNEL   # already patched tree

Patch mode replays only the seven changed files in a temporary directory.
It reads all sources from the known tuned commit, never from the live index.
No build, checkout, network access, or block device access is performed.
"""
import argparse
import hashlib
from itertools import product
import os
from pathlib import Path
import subprocess
import tempfile
import zlib

BASE = "dc94467e3d73e8c1a2167da6846936dc5d1a6815"
FILES = {
    "arch/arm64/configs/sagit_defconfig",
    "drivers/block/loop.c", "drivers/block/loop.h",
    "drivers/block/zram/Kconfig", "drivers/block/zram/zram_drv.c",
    "drivers/block/zram/zram_drv.h", "fs/crypto/crypto.c"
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
    with tempfile.TemporaryDirectory(prefix="check-zram-") as tmp:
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
        return {f:(root / f).read_text() for f in FILES}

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

z = source("drivers/block/zram/zram_drv.c")
l = source("drivers/block/loop.c")
cfg = source("arch/arm64/configs/sagit_defconfig")
kc = source("drivers/block/zram/Kconfig")
for option in ("ZRAM", "ZRAM_DEF_COMP_LZ4", "ZRAM_WRITEBACK",
               "ZRAM_SAGIT_WRITEBACK", "BLK_DEV_LOOP", "F2FS_FS", "F2FS_FS_ENCRYPTION"):
    check("CONFIG_" + option + "=y" in cfg.splitlines(), option)
ordered(kc, "config ZRAM_WRITEBACK", "select CRC32", "config ZRAM_SAGIT_WRITEBACK",
        "ZRAM_WRITEBACK && ZRAM=y && BLK_DEV_LOOP=y",
        "ARM64_4K_PAGES && F2FS_FS=y && F2FS_FS_ENCRYPTION")
ordered(body(z, "static ssize_t backing_dev_store"), "init_done(zram) ||", "zram_wb_enabled(zram)",
        "!= LOOP_MAJOR", "blkdev_get(", "FMODE_EXCL", "bytes > SZ_1G",
        "!IS_ALIGNED(bytes, PAGE_SIZE)", "zram_wb_create(", "loop_set_zram_backing(bdev, true)",
        "i_size_read(inode) != bytes", "zram->wb = wb", "zram->backing_dev = backing_dev")
ordered(body(l, "static bool loop_zram_key_live"), "IS_ENCRYPTED", "i_crypt_info", "!fscrypt_legacy_revoked")
ordered(body(l, "int loop_set_zram_backing"), "!= &lo_fops", "bd_contains != bdev",
        "mutex_lock", "Lo_bound", "FMODE_READ", "FMODE_WRITE", "O_APPEND",
        "lo->transfer", "lo->lo_offset", "lo->lo_sizelimit", "LO_FLAGS_READ_ONLY",
        "!lo->use_dio", "LO_FLAGS_AUTOCLEAR", "bdev_logical_block_size(bdev) != PAGE_SIZE",
        "!S_ISREG", "!= F2FS_SUPER_MAGIC", "i_size_read(inode)", "!loop_zram_key_live",
        "blk_mq_freeze_queue", "lo->zram_backing = enable", "blk_mq_unfreeze_queue", "mutex_unlock")
ordered(body(l, "static int lo_ioctl("), "lo->zram_backing", "return -EBUSY", "case LOOP_SET_FD")
ordered(body(l, "static int lo_compat_ioctl("), "case LOOP_SET_STATUS", "lo->zram_backing",
        "return -EBUSY", "loop_set_status_compat", "lo_ioctl(")
ordered(body(l, "static void loop_handle_cmd("), "if (lo->zram_backing)",
        "loop_zram_io(", "blk_mq_complete_request(cmd->rq, ret)", "return;", "do_req_filebacked(")
ordered(body(l, "static int loop_zram_io("), "REQ_DISCARD", "rq->biotail", "!= PAGE_SIZE",
        "!loop_zram_key_live", "bv.bv_offset", "bv.bv_len != PAGE_SIZE", "init_sync_kiocb",
        "IOCB_DIRECT", "O_APPEND", "size != i_size_read", "!IS_ALIGNED", "iov_iter_bvec",
        "memalloc_noio_save", "write_iter(", "invalidate_inode_pages2_range",
        "read_iter(", "invalidate_mapping_pages", "memalloc_noio_restore",
        "return done == PAGE_SIZE ? 0 : -EIO;")
ordered(z, "DEVICE_ATTR_RW(backing_dev)", "DEVICE_ATTR_RO(bd_stat)",
        "&dev_attr_backing_dev.attr", "&dev_attr_bd_stat.attr")
ordered(body(z, "static void zram_queue_write("), "if (!wb || READ_ONCE(wb->stopped))",
        "if (next != wb->tail)", "queue_work")
ordered(body(z, "static void zram_wb_one("), ">= wb->nr_pages", "find_next_zero_bit",
        "zram_slot_lock(", "!zram_test_flag(zram, index, ZRAM_HUGE)", "memcpy(",
        "zram_set_flag(zram, index, ZRAM_WB_PENDING)", "zram_slot_unlock(", "set_bit(",
        "atomic_set(", "zram_wb_checksum(", "wb->scratch, WRITE)", "clear_highpage(",
        "wb->scratch, READ)", "zram_slot_lock(", "ZRAM_WB_PENDING", "memcmp(", "ret = -EIO",
        "WRITE_ONCE(wb->stopped, true)", "!ret && !READ_ONCE(wb->stopped)",
        "ZRAM_WB_PENDING", "zram_free_page(", "zram_set_element(", "zram_set_flag(zram, index, ZRAM_WB)",
        "atomic64_inc(&wb->written)", "put_entry_bdev(", "zram_slot_unlock(")
ordered(body(z, "static void zram_free_page(struct zram *zram, size_t index)\n{"),
        "zram_clear_flag(zram, index, ZRAM_WB_PENDING)", "zram_wb_clear(", "zs_free(")
ordered(body(z, "static int __zram_bvec_read("), "zram_slot_lock", "ZRAM_WB", "if (!bio)",
        "return -EAGAIN", "atomic_inc(", "zram_slot_unlock", "read_from_bdev(")
ordered(body(z, "static int read_from_bdev("), "zram_wb_io(", "zram_wb_checksum(",
        "ret = -EIO", "clear_highpage", "WRITE_ONCE(wb->stopped, true)", "put_entry_bdev", "return ret")
ordered(body(z, "static void put_entry_bdev("), "atomic_dec_and_test", "clear_bit(")
ordered(body(z, "static void zram_wb_stop("), "WRITE_ONCE", "cancel_work_sync", "flush_workqueue")
ordered(body(z, "static void zram_reset_device("), "zram_wb_stop", "zram_meta_free", "reset_bdev")
ordered(body(z, "static void reset_bdev("), "zram_wb_destroy", "loop_set_zram_backing(bdev, false)",
        "blkdev_put(", "filp_close(")
ordered(body(z, "static blk_qc_t zram_make_request("), "zram_wb_enabled(zram)", "bio_data_dir(bio) == READ",
        "zram_queue_read(", "return BLK_QC_T_NONE", "__zram_make_request(")
ordered(body(z, "static int zram_wb_io("), "bio_alloc(GFP_NOIO", "bio_add_page(", "submit_bio_wait(", "bio_put(")
ordered(body(z, "static struct zram_wb *zram_wb_create("), "mempool_create_kmalloc_pool", "WQ_MEM_RECLAIM")
check("write_to_bdev(" not in z, "remove optimistic write")
# Establish the actual legacy call path through the rest of this kernel.
ordered(source("fs/f2fs/f2fs.h"), "f2fs_post_read_required(struct inode", "return f2fs_encrypted_file(inode)",
        "f2fs_force_buffered_io(struct inode", "if (f2fs_post_read_required(inode))", "return true")
ordered(source("fs/f2fs/data.c"), "fscrypt_decrypt_bio(", "fscrypt_encrypt_page(",
        "if (f2fs_force_buffered_io(inode, iocb, iter))", "return 0;")
ordered(source("fs/f2fs/file.c"), "__generic_file_write_iter(iocb, from)", "generic_file_read_iter")
ordered(source("mm/filemap.c"), "ssize_t __generic_file_write_iter(", "IOCB_DIRECT",
        "generic_file_direct_write(", "generic_perform_write(", "filemap_write_and_wait_range(")
ordered(source("mm/page_io.c"), "int swap_readpage(", "bdev_read_page(", "get_swap_bio(", "submit_bio(READ, bio)")
ordered(source("block/blk-mq.c"), "blk_mq_end_request(rq, rq->errors)", "void blk_mq_complete_request(",
        "rq->errors = error", "__blk_mq_complete_request(rq)")
ordered(body(z, "static int zram_wb_io("), "bio->bi_rw |= REQ_NOMERGE;", "submit_bio_wait(")
ordered(l, "queue_flag_set_unlocked(QUEUE_FLAG_NOMERGES, lo->lo_queue)")
ordered(source("include/linux/bio.h"), "bool bio_mergeable(", "bio->bi_rw & REQ_NOMERGE_FLAGS", "return false")
ordered(source("include/linux/blk_types.h"), "#define REQ_NOMERGE_FLAGS", "(REQ_NOMERGE |")
ordered(source("block/blk-mq.c"), "!blk_queue_nomerges(hctx->queue)", "!bio_mergeable(bio)",
        "!blk_queue_nomerges(q)", "blk_attempt_plug_merge(")
ordered(source("block/blk-merge.c"), "bool blk_rq_merge_ok(", "!bio_mergeable(bio)", "return false")
ordered(source("block/blk-core.c"), "bool blk_attempt_plug_merge(", "!blk_rq_merge_ok(rq, bio)",
        "blk_qc_t submit_bio(int rw", "bio->bi_rw |= rw")
ordered(source("fs/crypto/crypto.c"), "static int __init fscrypt_init(",
        "wq_flags = WQ_UNBOUND | WQ_HIGHPRI", "IS_ENABLED(CONFIG_ZRAM_SAGIT_WRITEBACK)",
        "wq_flags |= WQ_MEM_RECLAIM", 'alloc_workqueue("fscrypt_read_queue"', "wq_flags, num_online_cpus()")
ordered(source("mm/page_alloc.c"), "memalloc_noio_flags(gfp_mask)")
ordered(source("include/linux/sched.h"), "PF_MEMALLOC_NOIO", "flags &= ~(__GFP_IO | __GFP_FS)")
ordered(body(z, "static void zram_write_worker("), "memalloc_noio_save", "READ_ONCE(wb->stopped)",
        "zram_wb_one(", "memalloc_noio_restore")
ordered(body(z, "static void zram_read_worker("), "memalloc_noio_save", "mempool_free(",
        "__zram_make_request(", "memalloc_noio_restore")
ordered(body(z, "static ssize_t reset_store("), "bdev->bd_openers || zram->claim",
        "WRITE_ONCE(zram->claim, true)", "fsync_bdev(", "zram_reset_device(",
        "WRITE_ONCE(zram->claim, false)", "mutex_unlock(&bdev->bd_mutex)", "bdput(bdev)")
ordered(body(z, "static int zram_remove("), "bdev->bd_openers || zram->claim",
        "WRITE_ONCE(zram->claim, true)", "fsync_bdev(", "zram_reset_device(", "del_gendisk(")
ordered(body(z, "static ssize_t backing_dev_store("), "down_write(", "READ_ONCE(zram->claim)")
ordered(body(z, "static ssize_t disksize_store("), "u64 disksize", "memparse(", "READ_ONCE(zram->claim)",
        "PAGE_ALIGN(disksize)", "set_capacity(zram->disk, zram->disksize >> SECTOR_SHIFT)")
ordered(body(z, "static inline bool valid_io_request("), "u64 end, bound", "end = start +",
        "bound = zram->disksize >> SECTOR_SHIFT", "start >= bound || end > bound || start > end")
ordered(source("drivers/block/zram/zram_drv.h"), "u64 disksize", "struct zram_wb *wb")
ordered(source("drivers/block/loop.h"), "bool\t\t\tzram_backing", "int loop_set_zram_backing(")
check("u32 candidate[ZRAM_WB_QUEUE_SIZE]" in z, "32-bit logical slot index")
for gib in (3, 4):
    sectors = (gib << 30) >> 9
    nslots = (gib << 30) >> 12
    def valid(start, size):
        end = start + (size >> 9)
        return not ((start & 7) or (size & 4095) or start >= sectors or end > sectors or start > end)
    check(valid(0, 4096), "first page")
    check(valid(sectors-8, 4096), "last page")
    check(not valid(sectors, 4096), "past disk")
    check(not valid(sectors-8, 8192), "overrun")
    check(not valid(sectors-9, 4096), "misaligned")
    check(not valid(sectors-8, 4095), "short")
    check(((sectors-8) >> 3) == nslots-1 and nslots < 2**32, "u32 logical slot bound")
    check((nslots << 12) == (gib << 30), "u64 disk size roundtrip")
print("PASS", checks, "source and boundary assertions")
checks = 0
# Independent state machine for one physical backing block (index 0).
class Model:
    def __init__(self, configured=True):
        self.configured = configured
        self.stopped = self.pending = self.committed = False
        self.ram = self.media = None
        self.refs = 0

    def put(self):
        self.refs -= 1
        check(self.refs >= 0, "reference underflow")

    def replace(self, value):
        if self.committed:
            self.put()
        self.pending = self.committed = False
        self.ram = value

    def reserve(self, full=False):
        if self.stopped or not self.configured or full or self.refs or self.ram is None:
            return None
        self.refs = 1
        self.pending = True
        self.crc = zlib.crc32(self.ram)
        return self.ram

    def finish(self, snapshot, count, back):
        self.media = back
        if count != 4096 or back is None or (self.pending and self.ram != back):
            self.stopped = True
        if self.pending and not self.stopped:
            check(self.ram == snapshot, "stale write published")
            self.committed = True
            self.ram = None
        else:
            self.put()
        self.pending = False

    def pin(self):
        check(self.committed, "attempted stale lookup")
        self.refs += 1

    def read(self):
        self.put()
        if self.media is None or len(self.media) != 4096 or zlib.crc32(self.media) != self.crc:
            self.stopped = True
            raise OSError("EIO")
        return self.media

a, b = bytes(range(256))*16, bytes(reversed(range(256)))*16
for configured, full in [(False, False), (True, True)]:
    m = Model(configured)
    m.replace(a)
    check(m.reserve(full) is None and m.ram == a and not m.refs, "disabled/full queue")
for count, back, event, stop in product((-5, 0, 1, 4095, 4096), (None, a, b, a[:-1]),
                                        ("keep", "discard", "reuse", "overwrite"), (False, True)):
    m = Model()
    m.replace(a)
    snapshot = m.reserve()
    check(m.ram == a and m.refs == 1, "snapshot must keep RAM")
    if event == "discard":
        m.replace(None)
    elif event == "reuse":
        m.replace(None)
        m.replace(a)
    elif event == "overwrite":
        m.replace(b)
    m.stopped = stop
    m.finish(snapshot, count, back)
    commit = event == "keep" and count == 4096 and back == a and not stop
    expected = {"discard":None, "reuse":a, "keep":a, "overwrite":b}[event]
    check(m.committed == commit and m.refs == int(commit), "unexpected publication")
    check(m.ram == (None if commit else expected), "lost or resurrected page")
for media in (None, b, a[:-1], a):
    m = Model()
    m.replace(a)
    m.finish(m.reserve(), 4096, a)
    m.pin()
    m.pin()
    m.replace(b)
    check(m.refs == 2 and m.reserve() is None, "reuse while reader pinned")
    m.media = media
    for left in (1, 0):
        try:
            check(m.read() == a and media == a, "returned stale or bad read")
        except OSError:
            check(media != a and m.stopped, "failed to reject bad read")
        check(m.refs == left, "reader reference leak")
    check((m.reserve() == b) == (media == a), "reserve after final put")
print("PASS", checks, "model assertions over 160 write interleavings and concurrent readers")
