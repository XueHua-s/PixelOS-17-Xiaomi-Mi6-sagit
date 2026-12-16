# Shares the earlier gates' generated arm64 kernel headers and clang flags.
set -euo pipefail
phase4=$4
for cfg in MACH_SAGIT MMU SWAP ZRAM PROCESS_RECLAIM SAGIT_GAME_VOTE SAGIT_THERMAL_VOTE \
           ARM64_4K_PAGES HIGH_RES_TIMERS CGROUP_SCHEDTUNE; do
    grep -qx "CONFIG_${cfg}=y" "$out/.config" || { echo "Missing CONFIG_${cfg}=y" >&2; exit 1; }
done
grep -qx '# CONFIG_ZRAM_WRITEBACK is not set' "$out/.config"
grep -qx '# CONFIG_FRONTSWAP is not set' "$out/.config"
make -s -f - CONFIG_PATH="$out/.config" check <<'KBUILD'
include $(CONFIG_PATH)
include mm/Makefile
check:
	@test -z "$(filter process_reclaim.o,$(obj-y) $(obj-m))"
	@test -n "$(filter swapfile.o,$(obj-y))"
KBUILD
extra=0
while IFS= read -r file; do
    [[ -f "$file" && "$file" == *.c ]] || { echo "Missing source file $file" >&2; exit 1; }
    if [[ "$file" == fs/proc/task_mmu.c ]]; then
        # The stock proc VmFlags table initializes a range and then names specific bits.
        clang "${flags[@]}" -Wno-initializer-overrides -fsyntax-only "$file"
    else
        clang "${flags[@]}" -fsyntax-only "$file"
    fi
    extra=$((extra + 1))
done < "$phase4/kernel-syntax.list"
test "$extra" -eq 6
clang "${flags[@]}" -E -P fs/proc/task_mmu.c > "$out/proc-mmu.i"
grep -q 'sagit_reclaim_open' "$out/proc-mmu.i"
if grep -Eq 'RECLAIM_(FILE|ALL|RANGE)' "$out/proc-mmu.i"; then
    echo 'Legacy proc reclaim commands are reachable on sagit' >&2
    exit 1
fi
clang "${flags[@]}" -E -dM kernel/sched/tune.c > "$out/tune.defs"
grep -qx '#define BOOSTGROUPS_COUNT 7' "$out/tune.defs"

# Parse the real Phase 5 fallback with the generated arm64 headers. Keep the
# checkpoint untouched. Clang reads the two patched files via a virtual overlay.
spc="$out/spc"
mkdir -p "$spc/kernel/sched"
cp kernel/sched/{sched.h,tune.c} "$spc/kernel/sched/"
(
    cd "$spc"
    git apply --whitespace=error-all "$phase4/../phase5-tuned/0111-sagit-schedtune-spc.patch"
)
python3 -B - "$spc" <<'PY'
import json
from pathlib import Path
import sys
patched = Path(sys.argv[1])
files = ["kernel/sched/sched.h", "kernel/sched/tune.c"]
overlay = {"version": 0, "use-external-names": False, "roots": [
    {"type": "file", "name": str(Path.cwd() / f), "external-contents": str(patched / f)}
    for f in files]}
(patched / "overlay.json").write_text(json.dumps(overlay))
PY
(
    # Match Path.cwd() when the kernel lives on a symlinked volume.
    cd -P .
    clang "${flags[@]}" -ivfsoverlay "$spc/overlay.json" -E -dM kernel/sched/tune.c > "$spc/defs"
    grep -q '^#define SAGIT_HMP_SPC' "$spc/defs" || {
        echo 'SPC fallback missing from the effective sagit configuration or overlay' >&2
        exit 1
    }
    clang "${flags[@]}" -ivfsoverlay "$spc/overlay.json" -fsyntax-only \
        kernel/sched/{core,hmp,tune,fair,cpufreq_schedutil}.c
)
echo 'sagit: five ARM64 scheduler sources passed with the SPC overlay'

# Check the shared call sites with the feature off and the legacy worker on
# a non-sagit build. Neither alternative is enabled in the product.
printf '%s\n' '#undef CONFIG_MACH_SAGIT' > "$out/other-board.h"
clang "${flags[@]}" -Wno-initializer-overrides -include "$out/other-board.h" \
    -fsyntax-only fs/proc/task_mmu.c mm/{process_reclaim,swap_state,vmscan,swapfile}.c
printf '%s\n' '#undef CONFIG_PROCESS_RECLAIM' > "$out/no-reclaim.h"
clang "${flags[@]}" -Wno-initializer-overrides -include "$out/no-reclaim.h" \
    -fsyntax-only fs/proc/{base,task_mmu}.c mm/{swap_state,vmscan,swapfile}.c
python3 "$phase4/check-model.py" "$out"
echo 'sagit Phase 4 checks passed (6 additional arm64 units, excluded legacy worker and host tests).'
