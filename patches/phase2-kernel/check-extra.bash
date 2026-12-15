# Sourced by check-kernel.sh in the kernel root after the Phase 1 checks.
set -euo pipefail
for cfg in PROC_FS SYSFS VM_EVENT_COUNTERS PSI CGROUPS CGROUP_FREEZER PM_SLEEP \
           BOEFFLA_WL_BLOCKER SWAP ZSMALLOC ZRAM ZRAM_DEF_COMP_LZ4 CRYPTO_LZ4 \
           LZ4_COMPRESS LZ4_DECOMPRESS CRYPTO_ZSTD ZSTD_COMPRESS ZSTD_DECOMPRESS XXHASH; do
    grep -qx "CONFIG_${cfg}=y" "$out/.config" || {
        echo "Missing CONFIG_${cfg}=y" >&2
        exit 1
    }
done
for cfg in ANDROID_LOW_MEMORY_KILLER PSI_DEFAULT_DISABLED; do
    grep -qx "# CONFIG_${cfg} is not set" "$out/.config" || {
        echo "Unexpected CONFIG_${cfg}" >&2
        exit 1
    }
done

extra=0
while IFS= read -r file; do
    [[ -f "$file" && "$file" == *.c ]] || { echo "Missing source file $file" >&2; exit 1; }
    clang "${flags[@]}" -fsyntax-only "$file"
    extra=$((extra + 1))
done < "$2/kernel-syntax.list"
test "$extra" -gt 0

# Exercise the inactive blocker's inline stub and the stock zram default.
printf '%s\n' '#undef CONFIG_BOEFFLA_WL_BLOCKER' '#undef CONFIG_ZRAM_DEF_COMP_LZ4' \
    '#undef CONFIG_CRYPTO_ZSTD' > "$out/no-tuning.h"
clang "${flags[@]}" -include "$out/no-tuning.h" -fsyntax-only \
    drivers/base/power/wakeup.c drivers/block/zram/{zram_drv,zcomp}.c
python3 "$2/check-model.py" "$out"
echo "sagit Phase 2 checks passed ($extra additional arm64 C units, fallback configuration and host tests)."
