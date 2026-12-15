#!/usr/bin/env python3
"""Build isolated tests of the actual proc reclaim and CPU vote control paths."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()


def fragment(source, start, stop):
    code = Path(source).read_text()
    i = code.index(start)
    return code[i:code.index(stop, i)]


def check(name, *parts):
    (out / (name + ".inc")).write_text("\n".join(parts))
    binary = out / name
    subprocess.run(["clang", "-std=c11", "-Wall", "-Werror", "-I", str(out),
                    str(here / (name + ".c")), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)


proc = "fs/proc/task_mmu.c"
game = "drivers/cpufreq/sagit_game_vote.c"
for file, required in {
    proc: ["get_proc_task(file_inode(file))", "reclaim_task_anon(task, &rp)",
           "mutex_trylock(&task->signal->cred_guard_mutex)", "sagit_putback_batch"],
    "fs/proc/base.c": ['REG("reclaim", S_IWUSR, proc_reclaim_operations)'],
    "mm/vmscan.c": ["if (!add_to_swap(page, page_list, !!sc->target_vma))",
                    "if (sc->target_vma && (!PageAnon(page)", ".target_vma = vma"],
    game: ["hrtimer_init(&loading_timer, CLOCK_BOOTTIME, HRTIMER_MODE_ABS)",
           "loading_timer.function = sagit_loading_timeout",
           "module_param_cb(loading_ms, &loading_ops, NULL, 0600)",
           ".priority = INT_MIN + 1", "for_each_online_cpu(cpu)"],
}.items():
    for token in required:
        if token not in Path(file).read_text():
            raise SystemExit(f"{file}: missing {token}")

check("reclaim",
      fragment("mm/swapfile.c", "bool sagit_reclaim_zram_ready(", "\n#endif"),
      "static int use_slot(int entry, bool targeted) {",
      fragment("mm/swap_state.c", "if (targeted && !sagit_reclaim_zram_ready(", "\n#endif"),
      "return 1;\n}",
      fragment(proc, "#define SAGIT_LMKD_UID", "\n#endif\n\nstatic int reclaim_pte_range"),
      fragment(proc, "static int reclaim_pte_range(", "\n#else\nenum reclaim_type"),
      "#endif")
check("loading",
      fragment("include/linux/cpufreq.h", "static inline void cpufreq_verify_within_limits(", "\n}") + "\n}",
      fragment(game, "#define SAGIT_LOADING_MAX_MS", "static struct notifier_block sagit_game_notifier"),
      fragment(game, "static int sagit_clear_loading(", "static int sagit_get_loading("))
