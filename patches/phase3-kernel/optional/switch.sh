#!/usr/bin/env bash
# Deliberately separate from the Android platform patch series.
set -euo pipefail
export LC_ALL=C
here=$(cd "$(dirname "$0")" && pwd -P)
usage() {
    echo "Usage: $0 {check|enable|disable|status} {mtune|thinlto} [kernel]" >&2
    exit 2
}
[[ $# -eq 2 || $# -eq 3 ]] || usage
case $1 in check|enable|disable|status) ;; *) usage ;; esac
case $2 in mtune|thinlto) ;; *) usage ;; esac
cd "${3:-$here/../../../repos/kernel/xiaomi/msm8998}"
patch=$here/$2.patch
[[ -f arch/arm64/configs/sagit_defconfig && -f net/ipv4/tcp_bbr.c ]] ||
    { echo "Select a tuned sagit kernel with BBR." >&2; exit 2; }
if git apply --check "$patch" 2>/dev/null; then
    state=disabled
elif git apply --reverse --check "$patch" 2>/dev/null; then
    state=enabled
else
    echo "Cannot determine $2 patch state. Inspect the kernel Makefiles." >&2
    exit 1
fi
case $1 in
    status) echo "$2 $state"; exit 0 ;;
    disable)
        if [[ $state == enabled ]]; then git apply --reverse "$patch"; fi
        echo "$2 disabled"
        exit 0
        ;;
esac

# Probe only small standalone inputs. Kbuild independently checks its tools.
cc=(clang --target=aarch64-linux-gnu -O2 -Werror -ffreestanding)
if [[ $2 == mtune ]]; then
    echo 'int probe(void) { return 1; }' |
        "${cc[@]}" -mtune=cortex-a73.cortex-a53 -x c -S -o /dev/null -
else
    for tool in clang ld.lld llvm-nm python3; do
        command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
    done
    tmp=$(mktemp -d "$(git rev-parse --absolute-git-dir)/sagit-probe.XXXXXXXX")
    trap 'rm -f -- "$tmp"/{a,b,both}.o; rmdir "$tmp"' EXIT
    echo 'int a(int x) { return x + 1; }' |
        "${cc[@]}" -flto=thin -c -x c -o "$tmp/a.o" -
    echo 'extern int a(int); int b(int x) { return a(x); }' |
        "${cc[@]}" -flto=thin -c -x c -o "$tmp/b.o" -
    llvm-nm --defined-only "$tmp/a.o" | grep -E '[[:space:]]a$' >/dev/null
    ld.lld -r --lto-O2 --thinlto-jobs=1 -o "$tmp/both.o" "$tmp/a.o" "$tmp/b.o"
    python3 - "$tmp/both.o" <<'PY'
from pathlib import Path
import sys
header = Path(sys.argv[1]).read_bytes()[:20]
if header[:6] != b'\x7fELF\x02\x01' or header[16:20] != b'\x01\x00\xb7\x00':
    sys.exit("ThinLTO did not emit a native arm64 relocatable object")
PY
fi
if [[ $1 == enable ]]; then
    if [[ $state == disabled ]]; then git apply "$patch"; fi
    echo "$2 enabled"
else
    echo "$2 probe passed ($state)"
fi
