#!/usr/bin/env python3
"""Exercise actual PSI trigger interpolation against exact integer arithmetic."""
import argparse
import ctypes
import os
from pathlib import Path
import random
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'patches/phase5-bringup/0015-fix-psi-window.patch'
SOURCE = Path('kernel/sched/psi.c')


def build(kernel, ref, tmp):
    def read(path):
        if ref:
            return subprocess.check_output(
                ['git', 'show', f'{ref}:{path}'], cwd=kernel, text=True)
        return (kernel / path).read_text()

    types = read('include/linux/psi_types.h')
    struct = types[types.index('struct psi_window {'):].split('};', 1)[0] + '};'
    target = tmp / SOURCE
    target.parent.mkdir(parents=True)
    target.write_text(read(SOURCE))
    if subprocess.run(['git', 'apply', '--reverse', '--check', PATCH],
                      cwd=tmp, stderr=subprocess.DEVNULL).returncode:
        subprocess.run(['git', 'apply', PATCH], cwd=tmp, check=True)
    src = target.read_text()
    body = src[src.index('static void window_reset('):]
    body = body[:body.index('\n}', body.index('static u64 window_update(')) + 2]
    code = """
#include <stdint.h>
typedef uint64_t u64;
typedef uint32_t u32;
static inline u64 div64_u64(u64 x, u64 y) { return x / y; }
static inline u64 div64_u64_rem(u64 x, u64 y, u64 *r) {
    *r = x % y;
    return x / y;
}
""" + struct + '\n' + body + """
u64 probe(u64 size, u64 prev, u64 elapsed, u64 delta) {
    struct psi_window win = { .size = size };
    window_reset(&win, 100, 300, prev);
    u64 result = window_update(&win, 100 + elapsed, 300 + delta);
    if (elapsed > size && (win.start_time != 100 + elapsed ||
        win.start_value != 300 + delta || win.prev_growth != delta))
        return UINT64_MAX;
    return result;
}
"""
    lib = tmp / 'psi.so'
    subprocess.run([os.environ.get('CC', 'cc'), '-std=c99', '-shared', '-fPIC',
                    '-O2', '-x', 'c', '-', '-o', lib], input=code, text=True, check=True)
    probe = ctypes.CDLL(str(lib)).probe
    probe.argtypes = [ctypes.c_uint64] * 4
    probe.restype = ctypes.c_uint64
    return probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path, nargs='?', default=ROOT / 'repos/kernel/xiaomi/msm8998')
    parser.add_argument('--ref', help='read unpatched or patched files from this kernel revision')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        probe = build(args.kernel, args.ref, Path(directory))
        rng = random.Random(17)
        count = 0
        for size in (500000000, 4294967000, 4294968000, 10000000000):
            for prev in (0, 1, size // 3, size - 1, size, size + 1, 3 * size):
                times = [0, 1, size // 10, size - 1, size, size + 1]
                times.extend(size - (1 << 32) + i for i in (-1, 0, 1) if size > 1 << 32)
                times.extend(rng.randrange(size) for _ in range(500))
                for elapsed in times:
                    delta = elapsed // 2
                    expected = delta + prev * max(size - elapsed, 0) // size
                    actual = probe(size, prev, elapsed, delta)
                    if actual != expected:
                        raise SystemExit(f'{size=} {prev=} {elapsed=} {actual=} {expected=}')
                    count += 1
        print(f'PSI trigger interpolation passed {count} cases ({args.ref or "working tree"})')


if __name__ == '__main__':
    main()
