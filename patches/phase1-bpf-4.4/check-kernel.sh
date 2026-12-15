#!/usr/bin/env bash
# Static checks for the sagit arm64 baseline. No kernel image or modules.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
cd "${1:-$here/../../repos/kernel/xiaomi/msm8998}"
git_dir=$(git rev-parse --absolute-git-dir)
[[ -f arch/arm64/configs/sagit_defconfig && -f "$here/kernel-syntax.list" ]] || exit 2
out=$(mktemp -d "$git_dir/phase1-static.XXXXXXXX")
trap 'rm -rf -- "$out"' EXIT
export LC_ALL=C
export TMPDIR="$out"
export KCONFIG_NOTIMESTAMP=1
gen="$out/include/generated"

run_make() {
    make O="$out" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- \
         CROSS_COMPILE_ARM32=arm-linux-gnueabi- LLVM=1 LLVM_IAS=1 HOSTCC=clang "$@"
}
# The Android loaders must see the real uname release.
if grep -E 'netbpfload|bpfloader|fake uname|4\.19\.236' kernel/sys.c; then
    echo "Unexpected per-loader uname override" >&2
    exit 1
fi
run_make sagit_defconfig
run_make silentoldconfig
run_make asm-generic
run_make include/generated/uapi/linux/version.h include/generated/utsrelease.h
for cfg in ARM64 CGROUPS CPUSETS CGROUP_SCHED CGROUP_SCHEDTUNE CGROUP_FREEZER \
           MEMCG MEMCG_SWAP BLK_CGROUP PSI MEMBARRIER \
           BPF_SYSCALL BPF_JIT BPF_JIT_ALWAYS_ON BPF_UNPRIV_DEFAULT_OFF CGROUP_BPF \
           NET_CLS_BPF NET_ACT_BPF NETFILTER_XT_MATCH_BPF STREAM_PARSER \
           ANDROID_BINDER_IPC ANDROID_BINDERFS FUSE_FS F2FS_FS_XATTR F2FS_FS_ENCRYPTION \
           FS_ENCRYPTION CRYPTO_CTS CRYPTO_XTS CRYPTO_AES CRYPTO_SHA256; do
    grep -qx "CONFIG_${cfg}=y" "$out/.config" || {
        echo "Missing CONFIG_${cfg}=y in effective sagit_defconfig" >&2
        exit 1
    }
done
if grep -E '^CONFIG_(LTO|THINLTO|LTO_CLANG|CC_OPTIMIZE_FOR_PERFORMANCE_O3)=y' "$out/.config"; then
    echo "Unexpected baseline compiler optimization" >&2
    exit 1
fi

flags=(--target=aarch64-linux-gnu -ffreestanding -fno-builtin -fno-common -mstrict-align
       -mgeneral-regs-only -fno-stack-protector -O2 -std=gnu89 -nostdinc
       -isystem "$(clang -print-resource-dir)/include" -Idrivers/android
       -Iarch/arm64/include -I"$out"/arch/arm64/include/generated -Iinclude -I"$out"/include
       -Iarch/arm64/include/uapi -I"$out"/arch/arm64/include/generated/uapi
       -Iinclude/uapi -I"$out"/include/generated/uapi -include include/linux/kconfig.h
       -D__KERNEL__ -DKBUILD_BASENAME='"phase1"' -DKBUILD_MODNAME='"phase1"' -DCC_HAVE_ASM_GOTO
       -Werror=implicit-function-declaration -Wno-gnu-variable-sized-type-not-at-end
       -Wno-address-of-packed-member -Wno-shift-negative-value -Wno-pointer-sign
       -Wno-unknown-warning-option -Wno-unused-value -Wno-gnu-folding-constant -Wno-asm-operand-widths)
# Generate just the constants used by kernel headers, without a target assembler/linker.
sed -n 's/^CONFIG_HZ=//p' "$out/.config" | bc -q kernel/time/timeconst.bc > "$gen/timeconst.h"
test -s "$gen/timeconst.h"
for src in kernel/bounds arch/arm64/kernel/asm-offsets; do
    name=${src##*/}
    clang "${flags[@]}" -S "$src.c" -o "$out/$name.s"
    sed -En 's/^.*"->([A-Za-z0-9_]+) [#$]?(-?[0-9]+) .*/#define \1 \2/p' \
        "$out/$name.s" > "$gen/$name.h"
    test -s "$gen/$name.h"
done
clang "${flags[@]}" -fsyntax-only -x c - <<'ABI'
#include <linux/bpf.h>
#include <linux/fs.h>
#include <uapi/linux/android/binder.h>
_Static_assert(sizeof(struct fscrypt_add_key_arg) == 80 &&
               sizeof(struct fscrypt_remove_key_arg) == 64 &&
               sizeof(struct fscrypt_get_key_status_arg) == 128, "fscrypt v1 ioctl ABI");
_Static_assert(_IOC_NR(FS_IOC_ADD_ENCRYPTION_KEY) == 23 &&
               _IOC_NR(FS_IOC_GET_ENCRYPTION_KEY_STATUS) == 26, "fscrypt key commands");
_Static_assert(offsetof(union bpf_attr, btf_fd) == 48 &&
               offsetof(union bpf_attr, btf_value_type_id) == 56, "map BTF compatibility");
_Static_assert(BPF_PROG_GET_NEXT_ID == 11 && BPF_MAP_GET_NEXT_ID == 12, "id enumeration");
_Static_assert(BPF_OBJ_GET_INFO_BY_FD == 15 && BPF_PROG_QUERY == 16, "fd introspection");
_Static_assert(BPF_MAP_TYPE_LPM_TRIE == 11 && BPF_BTF_LOAD == 18, "map / BTF commands");
_Static_assert(BPF_PROG_TYPE_CGROUP_SOCK_ADDR == 18 && BPF_CGROUP_INET4_BIND == 8, "bind");
_Static_assert(BPF_CGROUP_INET6_CONNECT == 11 && BPF_CGROUP_UDP4_SENDMSG == 14 &&
               BPF_CGROUP_UDP6_RECVMSG == 20, "socket hooks");
_Static_assert(BPF_FUNC_get_socket_cookie == 46 && BPF_FUNC_get_socket_uid == 47 &&
               BPF_FUNC_skb_load_bytes_relative == 68 && BPF_FUNC_ktime_get_boot_ns == 125,
               "network helper indices");
_Static_assert(_IOC_NR(BINDER_FREEZE) == 14 && _IOC_NR(BINDER_GET_FROZEN_INFO) == 15 &&
               _IOC_NR(BINDER_ENABLE_ONEWAY_SPAM_DETECTION) == 16, "binder ioctls");
ABI

count=0
while IFS= read -r file; do
    [[ -f "$file" && "$file" == *.c ]] || { echo "Missing source file $file" >&2; exit 1; }
    if [[ "$file" == kernel/bpf/core.c || "$file" == arch/arm64/kernel/traps.c ]]; then
        # Both dispatch tables use explicit overrides after a default range initializer.
        clang "${flags[@]}" -Wno-initializer-overrides -fsyntax-only "$file"
    else
        clang "${flags[@]}" -fsyntax-only "$file"
    fi
    count=$((count + 1))
done < "$here/kernel-syntax.list"
test "$count" -gt 0
# Exercise the conditional F2FS call sites without changing the target defconfig.
printf '%s\n' '#undef CONFIG_F2FS_FS_ENCRYPTION' > "$out/no-f2fs-crypt.h"
clang "${flags[@]}" -include "$out/no-f2fs-crypt.h" -fsyntax-only fs/f2fs/{file,inode,super}.c
printf '%s\n' '#undef CONFIG_FS_ENCRYPTION' >> "$out/no-f2fs-crypt.h"
clang "${flags[@]}" -include "$out/no-f2fs-crypt.h" -fsyntax-only fs/f2fs/{file,inode,super}.c
echo "sagit static checks passed (Kconfig, Binder/BPF UAPI, $count arm64 C translation units)."
