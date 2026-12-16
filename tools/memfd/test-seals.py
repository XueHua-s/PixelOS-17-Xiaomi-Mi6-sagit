#!/usr/bin/env python3
"""Exercise the actual mmap policy and write guards in both staged 4.4 trees."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FIXES = ROOT / 'patches/phase5-bringup'
NAME = '0018-memfd-future-write.patch'
PROJECT = 'kernel/xiaomi/msm8998'


def check(kernel, ref, tmp):
    patches = [FIXES / row[2] for row in (line.partition('#')[0].split()
               for line in (FIXES / 'series').read_text().splitlines())
               if row[:2] == [PROJECT, ref]]
    if not patches or patches[-1].name != NAME:
        raise ValueError(f"missing seal patch for {ref}")
    paths = sorted({row.split('\t', 2)[2] for patch in patches for row in
                    subprocess.check_output(['git', 'apply', '--numstat', patch],
                                            text=True, cwd=kernel).splitlines()})
    archive = subprocess.check_output(['git', 'archive', ref, '--', *paths], cwd=kernel)
    subprocess.run(['tar', '-xf', '-'], cwd=tmp, input=archive, check=True)

    def contents():
        return {p: p.read_bytes() for p in tmp.rglob('*') if p.is_file()}

    original = contents()
    for patch in patches:
        subprocess.run(['git', 'apply', '--whitespace=error-all', patch], cwd=tmp, check=True)
    shmem = (tmp / 'mm/shmem.c').read_text()
    mm = (tmp / 'mm/mmap.c').read_text().split('unsigned long mmap_region(', 1)[1]
    header = (tmp / 'include/uapi/linux/fcntl.h').read_text()
    macros = '\n'.join(re.findall(r'^#define F_SEAL_.*$', header, re.M))
    all_seals = shmem[shmem.index('#define F_ALL_SEALS'):shmem.index('int shmem_add_seals(')]
    guard = mm[:mm.index('vma = vma_merge(')].split('#ifdef CONFIG_TMPFS', 1)[1].split('#endif', 1)[0]
    write = shmem.split('shmem_write_begin(', 1)[1].split('if (unlikely(info->seals)) {', 1)[1]
    write = write.split('if ((info->seals & F_SEAL_GROW)', 1)[0]
    punch = shmem.split('if (mode & FALLOC_FL_PUNCH_HOLE) {', 1)[1]
    punch = punch[punch.index('if (info->seals'):punch.index('shmem_falloc.waitq')]
    if 'seals & ~(unsigned int)F_ALL_SEALS' not in shmem or 'mapping_deny_writable' not in shmem:
        raise ValueError('lost the unknown-bit or F_SEAL_WRITE guard')
    for patch in reversed(patches):
        subprocess.run(['git', 'apply', '--reverse', patch], cwd=tmp, check=True)
    if contents() != original:
        raise ValueError('kernel patch reversal mismatch')
    source = """
#include <assert.h>
#include <errno.h>
#include <stddef.h>
""" + macros + '\n' + all_seals + """
enum { VM_WRITE = 2, VM_SHARED = 8, VM_MAYWRITE = 32 };
struct file { int seals; };
static int shmem_get_seals(struct file *f) { return f->seals; }
static int mapped(struct file *file, int vm_flags) {
""" + guard + """
    return vm_flags;
}
static int may_write(struct file *info) {
""" + write + """
    return 0;
}
static int may_punch(struct file *info) {
    int error = 0;
""" + punch + """
out:
    return error;
}
int main(void) {
    assert(F_SEAL_FUTURE_WRITE == 0x10 && F_ALL_SEALS == 0x1f);
    for (int mask = 0; mask <= F_ALL_SEALS; ++mask) {
        struct file f = {mask}, other = {-EINVAL};
        int expected = mask & (8 | 16) ? -EPERM : 0;
        assert(may_write(&f) == expected && may_punch(&f) == expected);
        for (int i = 0; i < 8; ++i) {
            int flags = (i & 1 ? VM_SHARED : 0) | (i & 2 ? VM_WRITE : 0)
                      | (i & 4 ? VM_MAYWRITE : 0);
            int want = flags;
            if ((mask & 16) && (flags & VM_SHARED))
                want = flags & VM_WRITE ? -EPERM : flags & ~VM_MAYWRITE;
            assert(mapped(&f, flags) == want);
            assert(mapped(&other, flags) == flags && mapped(NULL, flags) == flags);
        }
    }
    return 0;
}
"""
    subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-x', 'c', '-', '-o', 'seals'], input=source, text=True, cwd=tmp, check=True)
    subprocess.run([tmp / 'seals'], cwd=tmp, check=True)
    print(f'{ref[:8]}: {len(patches)} patches reversed, 32 seal sets x 8 mapping cases and write/punch guards passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path)
    parser.add_argument('--ref', required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        check(args.kernel.resolve(strict=True), args.ref, Path(directory))
