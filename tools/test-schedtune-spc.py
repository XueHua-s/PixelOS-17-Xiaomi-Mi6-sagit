#!/usr/bin/env python3
"""Exercise the tuned sagit SPC fallback against actual scheduler C fragments."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'patches/phase5-tuned/0111-sagit-schedtune-spc.patch'
BASE = 'dc94467e3d73e8c1a2167da6846936dc5d1a6815'
REQUIRED = 'MACH_SAGIT SAGIT_GAME_VOTE CGROUP_SCHEDTUNE SCHED_TUNE SMP SCHED_HMP CPU_FREQ_GOV_SCHEDUTIL'.split()


def fn(text, name):
    start = text.index(name)
    return text[start:text.index('\n}', start) + 2] + '\n'


def exercise(kernel, tmp):
    def read(path):
        return subprocess.check_output(['git', '-C', kernel, 'show', f'{BASE}:{path}'], text=True)

    sched = tmp / 'kernel/sched'
    sched.mkdir(parents=True)
    for name in ('tune.c', 'sched.h'):
        (sched / name).write_text(read('kernel/sched/' + name))
    subprocess.run(['git', 'apply', '--whitespace=error', PATCH], cwd=tmp, check=True)
    header = (sched / 'sched.h').read_text()
    tune = (sched / 'tune.c').read_text()
    fair = read('kernel/sched/fair.c')
    gov = read('kernel/sched/cpufreq_schedutil.c')
    conf = read('arch/arm64/configs/sagit_defconfig')
    for option in REQUIRED:
        if option != 'SMP' and f'CONFIG_{option}=y' not in conf.splitlines():
            raise SystemExit('missing ' + option)
    if '# CONFIG_SCHED_WALT is not set' not in conf:
        raise SystemExit('unexpected WALT configuration')
    if 'cpufreq_update_util(rq, 0);' not in fn(read('kernel/sched/core.c'), 'void scheduler_tick(void)'):
        raise SystemExit('missing unflagged tick')
    for name in ('schedtune_exit_task', 'schedtune_enqueue_task', 'schedtune_dequeue_task',
                 'schedtune_task_boost', 'schedtune_prefer_idle', 'schedtune_can_attach'):
        if 'if (!unlikely(schedtune_initialized))' not in fn(tune, '\n' + ('void ' if name in (
                'schedtune_exit_task', 'schedtune_enqueue_task', 'schedtune_dequeue_task') else 'int ') + name + '('):
            raise SystemExit('unexpected task accounting path: ' + name)

    gate = header[header.index('#if defined(CONFIG_MACH_SAGIT) && defined(CONFIG_SAGIT_GAME_VOTE)'):]
    gate = gate[:gate.index('#endif') + 6] + '\n'
    defs = ['-DCONFIG_' + key for key in REQUIRED]
    cc = [os.environ.get('CC', 'cc'), '-std=gnu11', '-x', 'c']
    for omit in defs + [None]:
        switches = [flag for flag in defs if flag != omit]
        if not omit:
            switches.append('-DCONFIG_SCHED_WALT')
        subprocess.run(cc + switches + ['-E', '-', '-o', os.devnull], cwd=tmp, text=True,
                       input=gate + '#ifdef SAGIT_HMP_SPC\n#error unexpected activation\n#endif\n',
                       check=True)
    reciprocal = read('include/linux/reciprocal_div.h')
    program = STUBS + gate + fn(reciprocal, 'struct reciprocal_value {') + ';\n'
    program += fn(reciprocal, 'static inline u32 reciprocal_divide')
    program += fn(read('lib/reciprocal_div.c'), 'struct reciprocal_value reciprocal_value')
    program += MODEL
    program += fn(header, 'static inline void cpufreq_update_util(')
    program += fn(tune, 'static int sagit_local_boost(')
    program += fn(tune, 'int schedtune_cpu_boost(')
    program += fn(tune, 'static int\nschedtune_init(void)')
    program += fn(fair, 'static long\nschedtune_margin(')
    program += fn(fair, 'static inline int\nschedtune_cpu_margin(')
    program += fn(fair, 'unsigned long\nboosted_cpu_util(')
    program += fn(gov, 'static inline bool use_pelt(')
    program += fn(gov, 'static void sugov_get_util(')
    program += TEST
    exe = tmp / 'test-spc'
    subprocess.run(cc + defs + ['-O2', '-fsanitize=undefined', '-fno-sanitize-recover=all',
                                '-', '-o', exe], cwd=tmp, input=program, text=True, check=True)
    subprocess.run([exe], cwd=tmp, check=True)


STUBS = r"""
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
typedef uint64_t u64;
typedef int64_t s64;
typedef uint32_t u32;
typedef uint8_t u8;
#define min(x,y) ((x)<(y)?(x):(y))
#define max(x,y) ((x)>(y)?(x):(y))
#define unlikely(x) (x)
#define likely(x) (x)
#define fls(x) (32-__builtin_clz(x))
#define do_div(n,d) ((n)/=(d))
#define SCHED_CAPACITY_SHIFT 10
#define SCHED_CAPACITY_SCALE 1024UL
#define PF_KTHREAD 1
#define PF_EXITING 2
#define SCHED_CPUFREQ_WALT 16
#define SCHED_CPUFREQ_INTERCLUSTER_MIG 8
#define smp_load_acquire(p) __atomic_load_n((p),__ATOMIC_ACQUIRE)
#define smp_store_release(p,v) __atomic_store_n((p),(v),__ATOMIC_RELEASE)
#define READ_ONCE(v) (v)
"""

MODEL = r"""
struct reciprocal_value schedtune_spc_rdiv;
struct target_nrg { unsigned long min_power, max_power; struct reciprocal_value rdiv; };
struct target_nrg schedtune_target_nrg;
struct cgroup_subsys_state { int boost; };
struct { struct cgroup_subsys_state css; } root_schedtune;
struct cgroup_subsys_state group;
int fair_sched_class, depth, calls, energy_calls;
struct task_struct { int *sched_class; int flags, queued; struct cgroup_subsys_state *css; };
struct task_struct task = {&fair_sched_class,0,1,&group};
struct rq { struct task_struct *curr; unsigned nr_running; u64 load_reported_window, window_start, age_stamp, rt_avg; };
struct rq local = { &task,1 }, remote;
unsigned long cap, load;
bool sagit_spc_only, schedtune_initialized, sched_disable_window_stats;
struct boost_groups { int boost_max; u64 boost_ts; } cpu_boost_groups;
struct sched_group { struct sched_group *next; } sg0 = { &sg0 };
struct sched_domain { struct sched_group *groups; } sd0 = { &sg0 }, *sd_ea;
struct update_util_data { void (*func)(struct update_util_data *, u64, unsigned); };
static void count(struct update_util_data *d,u64 now,unsigned flags) { ++calls; }
struct update_util_data hook = {count}, *cpufreq_update_util_data = &hook;
#define current (&task)
#define this_rq() (&local)
#define cpu_rq(c) (&local)
#define cpu_of(r) ((r)!=&local)
#define smp_processor_id() 0
#define task_on_rq_queued(p) ((p)->queued)
#define capacity_orig_of(c) cap
#define cpu_util_freq(c) load
#define rcu_read_lock() (++depth)
#define rcu_read_unlock() assert(--depth>=0)
#define task_css(p,id) (assert(depth==1),(p)->css)
#define css_st(c) (c)
#define per_cpu(x,c) (x)
#define per_cpu_ptr(p,c) (&cpufreq_update_util_data)
#define rcu_dereference_sched(p) (p)
#define rcu_dereference(p) (p)
#define rq_clock(r) 0
#define sched_clock_cpu(c) 0
#define schedtune_boost_timeout(a,b) false
#define schedtune_cpu_update(c,n) assert(0)
#define energy_aware() false
#define pr_info(...)
#define pr_warn(...)
#define schedtune_add_cluster_nrg(d,g,t) ((t)->max_power=1000, ++energy_calls)
#define schedtune_test_nrg(n) assert(n==1000)
#define schedtune_init_cgroups() (schedtune_initialized=true)
#define trace_sched_boost_cpu(...)
#define arch_scale_cpu_capacity(a,c) cap
#define sched_avg_update(r)
#define sched_avg_period() 1024
#define div64_u64(x,y) ((x)/(y))
"""

TEST = r"""
int main(void) {
    unsigned long util, maximum;
    int n=0;
    assert(!sagit_spc_only && !schedtune_cpu_boost(0));
    cpufreq_update_util(&local,0);
    assert(!calls);
    sd_ea=&sd0;
    assert(!schedtune_init() && !depth && energy_calls==1 && !sagit_spc_only && schedtune_initialized);
    cpufreq_update_util(&local,0);
    assert(!calls);
    sd_ea=NULL;
    schedtune_initialized=false;
    energy_calls=0;
    schedtune_target_nrg=(struct target_nrg){0};
    schedtune_spc_rdiv=(struct reciprocal_value){0};
    assert(!schedtune_init() && !depth && !energy_calls && sagit_spc_only && !schedtune_initialized);
    assert(!schedtune_target_nrg.rdiv.m);
    for(unsigned flags=0;flags<32;flags++) {
        cpufreq_update_util(&local,flags);
        cpufreq_update_util(&remote,flags);
    }
    assert(calls==1);
    cpufreq_update_util_data=NULL;
    cpufreq_update_util(&local,0);
    assert(calls==1);
    cap=1024; load=512; group.boost=45;
    assert(schedtune_cpu_boost(0)==45 && !schedtune_cpu_boost(1));
    task.flags=PF_EXITING; assert(!schedtune_cpu_boost(0));
    task.flags=PF_KTHREAD; assert(!schedtune_cpu_boost(0));
    task.flags=0; task.queued=0; assert(!schedtune_cpu_boost(0));
    task.queued=1; task.sched_class=NULL; assert(!schedtune_cpu_boost(0));
    task.sched_class=&fair_sched_class; local.curr=NULL; assert(!schedtune_cpu_boost(0));
    local.curr=current; task.css=NULL; assert(!schedtune_cpu_boost(0));
    task.css=&root_schedtune.css; root_schedtune.css.boost=100; assert(!schedtune_cpu_boost(0));
    task.css=&group; group.boost=-55; local.nr_running=2; assert(!schedtune_cpu_boost(0));
    local.nr_running=1;
    for(cap=256;cap<=1024;cap+=128) for(load=0;load<=cap;load++)
        for(group.boost=-100;group.boost<=100;group.boost++) {
            sugov_get_util(&util,&maximum,0);
            long b=group.boost;
            if(!load || load>=cap) b=0;
            else if(b>0) b=b*(cap-load)/(1024-load);
            unsigned long expected=b>0 ? load+(1024-load)*b/100 : load-load*(-b)/100;
            assert(maximum==cap && util==expected && util<=cap && !depth);
            if(group.boost<100 && load<cap) assert(util<cap);
            n++;
        }
    cap=1024; load=512; group.boost=45;
    assert(boosted_cpu_util(0)==742);
    group.boost=0;
    assert(boosted_cpu_util(0)==512);
    printf("PASS sagit SPC: %d PELT samples, config guards, EM/no EM, exit, local updates and reset\n",n);
}
"""

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path, nargs='?', default=ROOT / 'repos/kernel/xiaomi/msm8998')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='sagit-spc-test-') as work:
        exercise(args.kernel, Path(work))
