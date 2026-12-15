#!/usr/bin/env python3
"""Exercise isolated Phase 2 C functions. No kernel or device is started."""
from pathlib import Path
import subprocess
import sys


def block(file, first, last):
    source = Path(file).read_text()
    start = source.index(first)
    return source[start:source.index(last, start)]


def require(file, *tokens):
    source = Path(file).read_text()
    for token in tokens:
        if token not in source:
            raise SystemExit(f"{file} lacks {token!r}")


require("kernel/cgroup.c", '.name = "cgroup.freeze"', '"frozen %d\\n"',
        "child->jobctl |= JOBCTL_TRAP_FREEZE", "cgroup_freezer_migrate_task(task,")
require("kernel/signal.c", "do_freezer_trap();", "cgroup_leave_frozen(false);")
retry = block("kernel/signal.c", "int get_signal(struct ksignal *ksig)", "do_freezer_trap();")
if retry.index("for (;;)") > retry.index("if (signal_group_exit(signal))"):
    raise SystemExit("Group exit must be checked on each retry before the freezer trap")
require("kernel/sched/psi.c", 'proc_create("pressure/memory"', "psi_memory_write", "psi_trigger_poll")
require("drivers/base/power/wakeup.c", "!ws || boeffla_wl_blocked(ws->name)",
        "msec && boeffla_wl_blocked(ws->name)")
require("drivers/block/zram/zram_drv.c", 'IS_ENABLED(CONFIG_ZRAM_DEF_COMP_LZ4) ? "lz4" : "lzo"')
require("drivers/block/zram/zcomp.c", '"lz4"', '"zstd"')
require("mm/vmstat.c", "node_page_state(pgdat->node_id, i)", '"pgscan_direct %lu',
        '"pgscan_kswapd %lu', '"pgrefill %lu')

cg = "kernel/cgroup.c"
wl = "drivers/base/power/boeffla_wl_blocker.c"
parts = [r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "include/linux/vm_event_item.h"
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define BIT(n) (1UL << (n))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x) = (y))
#define WARN_ON_ONCE(x) assert(!(x))
#define spin_lock_irq(x) ((void)0)
#define spin_unlock_irq(x) ((void)0)
#define spin_lock(x) ((void)0)
#define spin_unlock(x) ((void)0)
#define lockdep_assert_held(x) ((void)0)
#define cgroup_parent(c) ((c)->parent)
#define cgroup_file_notify(n) (++*(n))
#define set_bit(n,p) (*(p) |= BIT(n))
#define clear_bit(n,p) (*(p) &= ~BIT(n))
#define test_bit(n,p) (!!(*(p) & BIT(n)))
#define CGRP_FREEZE 0
#define CGRP_FROZEN 1
#define PF_KTHREAD 1
#define JOBCTL_TRAP_FREEZE BIT(23)
#define task_dfl_cgroup(t) ((t)->group)
#define set_thread_flag(x) ((void)0)
#define lock_task_sighand(t,f) ((void)(f), true)
#define unlock_task_sighand(t,f) ((void)0)
#define signal_wake_up(t,b) ((t)->kicks++)
#define wake_up_process(t) ((t)->kicks++)
""", block("include/linux/cgroup-defs.h", "struct cgroup_freezer_state {", "struct cgroup {"),
r"""
struct task_struct {
    struct cgroup *group;
    bool frozen;
    unsigned long jobctl;
    int flags, kicks;
};
static struct task_struct *current;
struct cgroup_subsys_state { struct cgroup *owner; };
struct cgroup {
    struct cgroup *parent, *child;
    struct task_struct *task;
    unsigned long flags;
    struct cgroup_freezer_state freezer;
    struct cgroup_subsys_state self;
    int events_file;
};
struct css_task_iter { struct task_struct *task; };
#define css_task_iter_start(css, it) ((it)->task = (css)->owner->task)
#define css_task_iter_end(it) ((void)0)
static struct task_struct *css_task_iter_next(struct css_task_iter *it) {
    struct task_struct *t = it->task;
    it->task = NULL;
    return t;
}
/* The synthetic hierarchy is a single root -> parent -> leaf path. */
#define cgroup_for_each_live_descendant_pre(ds,css,root) \
    for ((void)sizeof(css), ds = root; ds; ds = ds->child)
""", block(cg, "static void cgroup_update_frozen(", "static void cgroup_release_agent("),
r"""
static void test_freezer(void) {
    struct cgroup root = { .self = { &root }, .freezer.nr_children = 1 };
    struct cgroup p = { .self = { &p }, .parent = &root, .freezer.nr_children = 1 };
    struct cgroup leaf = { .self = { &leaf }, .parent = &p, .freezer.nr_tasks = 1 };
    struct task_struct task = { .group = &leaf };
    p.child = &leaf;
    current = leaf.task = &task;
    cgroup_freeze(&p, true);
    assert(task.jobctl && !test_bit(CGRP_FROZEN, &p.flags));
    cgroup_enter_frozen();
    cgroup_enter_frozen();
    assert(leaf.freezer.nr_frozen_tasks == 1 && p.freezer.nr_frozen_children == 1);
    assert(test_bit(CGRP_FROZEN, &p.flags) && !test_bit(CGRP_FROZEN, &root.flags));
    cgroup_freeze(&leaf, true);
    cgroup_freeze(&p, false);
    assert(!test_bit(CGRP_FROZEN, &p.flags) && test_bit(CGRP_FROZEN, &leaf.flags));
    cgroup_leave_frozen(false);
    assert(task.frozen && task.jobctl);
    cgroup_freezer_migrate_task(&task, &leaf, &root);
    current->group = &root;
    cgroup_leave_frozen(false);
    assert(!task.frozen && !task.jobctl && root.freezer.nr_frozen_tasks == 0);
    cgroup_freezer_migrate_task(&task, &root, &leaf);
    current->group = &leaf;
    assert(task.jobctl && !test_bit(CGRP_FROZEN, &leaf.flags));
    cgroup_enter_frozen();
    cgroup_leave_frozen(true);
    assert(!task.frozen && !test_bit(CGRP_FROZEN, &leaf.flags));
    cgroup_freeze(&leaf, false);
    assert(!task.jobctl && p.events_file >= 2 && leaf.events_file >= 4);
    task.flags = PF_KTHREAD;
    cgroup_freeze(&p, true);
    assert(!task.jobctl && !test_bit(CGRP_FROZEN, &p.flags));
}
typedef long long atomic64_t;
#define atomic64_inc(p) (++*(p))
struct kernel_param;
static int kstrtobool(const char *s, bool *out) {
    if (strcmp(s, "0") && strcmp(s, "1")) return -EINVAL;
    *out = (*s == '1');
    return 0;
}
static int kstrtouint(const char *s, int base, unsigned int *out) {
    char *end;
    *out = strtoul(s, &end, base);
    return *end ? -EINVAL : 0;
}
""", block(wl, "static const char * const source_names[]", "static int get_blocked("),
Path(wl).read_text().split("/* Called from both process and IRQ context. No allocation or sleeping. */")[1],
r"""
static void test_wakelocks(void) {
    const char *names[] = { "qcom_rx_wakelock", "wlan_rx_wake", "wlan_ctrl_wake",
                            "IPA_WS", "netmgr_wl" };
    assert(mask == 31 && enabled && ARRAY_SIZE(source_names) == ARRAY_SIZE(names));
    for (size_t i = 0; i < ARRAY_SIZE(names); ++i) {
        assert(boeffla_wl_blocked(names[i]) && blocked[i] == 1);
    }
    assert(!boeffla_wl_blocked(NULL) && !boeffla_wl_blocked("IPA_WS_extra"));
    assert(!boeffla_wl_blocked("TSENS") && !boeffla_wl_blocked("wlan_rx"));
    assert(set_mask("32", NULL) == -ERANGE && mask == 31);
    assert(set_mask("8", NULL) == 0);
    assert(!boeffla_wl_blocked(names[0]) && boeffla_wl_blocked(names[3]));
    assert(set_enabled("0", NULL) == 0 && !boeffla_wl_blocked(names[3]));
    assert(set_enabled("1", NULL) == 0 && boeffla_wl_blocked(names[3]));
}
""", block("include/linux/mmzone.h", "enum zone_type {", "#ifndef __GENERATING_BOUNDS_H"),
block("mm/vmstat.c", "static unsigned long vmstat_zone_total(", "#endif"),
r"""
int main(void) {
    unsigned long events[NR_VM_EVENT_ITEMS] = {0};
    unsigned long total = 0;
    test_freezer();
    test_wakelocks();
    for (int i = 0; i <= ZONE_MOVABLE; i++) {
        events[PGSCAN_KSWAPD_NORMAL - ZONE_NORMAL + i] = i + 1;
        total += i + 1;
    }
    events[PGREFILL_NORMAL] = 7;
    events[PGSCAN_DIRECT_MOVABLE] = 5;
    events[PGSCAN_DIRECT_THROTTLE] = 99;
    assert(vmstat_zone_total(events, PGSCAN_KSWAPD_MOVABLE) == total);
    assert(vmstat_zone_total(events, PGREFILL_MOVABLE) == 7);
    assert(vmstat_zone_total(events, PGSCAN_DIRECT_MOVABLE) == 5);
    return 0;
}
"""]

test = Path(sys.argv[1]) / "phase2-model"
for config in (["-DCONFIG_ZONE_DMA"], [], ["-DCONFIG_ZONE_DMA32", "-DCONFIG_HIGHMEM"]):
    subprocess.run(["clang", "-std=c11", "-Wall", "-Werror", "-I.", *config,
                    "-x", "c", "-", "-o", str(test)], input="\n".join(parts), text=True, check=True)
    subprocess.run([str(test)], check=True)
print("Freezer, exact wakeup names and VM counters passed isolated host tests.")
