#!/usr/bin/env python3
"""Exercise selected CPU ceiling and input boost, GPU idler and TCP pacing functions on the host."""
from pathlib import Path
import subprocess
import sys


def fragment(file, start, end):
    data = Path(file).read_text()
    pos = data.index(start)
    return data[pos:data.index(end, pos)]


vote = "drivers/cpufreq/sagit_thermal_vote.c"
idler = "drivers/devfreq/adreno_idler.c"
bbr = "net/ipv4/tcp_bbr.c"
for file, token in [
    (vote, ".priority = INT_MIN"),
    (vote, "module_param_cb(big_max_khz, &vote_ops, &big_max_khz, 0600)"),
    ("drivers/cpufreq/cpu-boost.c", "min(ib_min, policy->max)"),
    ("drivers/devfreq/governor_msm_adreno_tz.c", "adreno_idler_target(priv, &stats"),
    ("kernel/sched/cpufreq_schedutil.c", "if (likely(use_pelt()))"),
    ("net/sched/sch_fq_codel.c", "qdisc_set_default(fq_codel_qdisc_ops.id)"),
    ("net/ipv4/tcp_timer.c", "pacing_timer.function = tcp_pace_kick"),
    ("include/net/tcp.h", "hrtimer_cancel(&tcp_sk(sk)->pacing_timer)"),
    ("net/ipv4/tcp_output.c", "tcp_internal_pacing(sk, skb);"),
    ("net/ipv4/tcp_output.c", "tcp_rate_skb_sent(sk, skb);"),
    (bbr, "SK_PACING_NONE, SK_PACING_NEEDED"),
]:
    if token not in Path(file).read_text():
        raise SystemExit(f"Missing {token} in {file}")

tcp_output = "net/ipv4/tcp_output.c"
output_code = Path(tcp_output).read_text()
if (output_code.count("nval = (oval & ~TSQF_THROTTLED) | TSQF_QUEUED;") != 2 or
        output_code.count("(TCP_TSQ_DEFERRED, &sk->sk_tsq_flags)") != 1):
    raise SystemExit("TSQ producers must not race release_cb for deferred work")

program = [r"""
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <limits.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define min(x,y) ((x) < (y) ? (x) : (y))
#define max(x,y) ((x) > (y) ? (x) : (y))
#define min_t(type,x,y) min((type)(x), (type)(y))
#define READ_ONCE(x) (x)
#define cpumask_first(mask) (mask)
#define CPUFREQ_ADJUST 1
#define NOTIFY_DONE 0
#define cpufreq_for_each_valid_entry(p,t) for ((p) = (t); (p)->frequency; ++(p))
struct cpufreq_frequency_table { unsigned int frequency; };
struct cpufreq_policy {
    unsigned int min, max, related_cpus;
    struct { unsigned int min_freq, max_freq; } cpuinfo;
    struct cpufreq_frequency_table *freq_table;
};
struct notifier_block;
""", fragment("include/linux/cpufreq.h", "static inline void cpufreq_verify_within_limits(", "\n}") + "\n}",
fragment(vote, "#define FIRST_BIG_CPU", "static bool vote_ready;"),
fragment(vote, "static bool sagit_big_policy(", "static struct notifier_block sagit_limit_notifier"),
fragment(vote, "static unsigned int sagit_floor_khz(", "/* Parameter writes"),
r"""
static void test_vote(void) {
    struct cpufreq_frequency_table freqs[] = {{300000}, {1478400}, {1785600}, {2016000}, {0}};
    struct cpufreq_policy p = { 1800000, 2016000, 4, {300000,2016000}, freqs };
    assert(sagit_floor_khz(&p, 1) == 0 && sagit_floor_khz(&p, 1804800) == 1785600);
    big_max_khz = sagit_floor_khz(&p, 1497600);
    assert(big_max_khz == 1478400);
    sagit_limit(0, CPUFREQ_ADJUST, &p);
    assert(p.min == 1478400 && p.max == 1478400);
    p.min = 300000;
    p.max = 1056000;
    sagit_limit(0, CPUFREQ_ADJUST, &p);
    assert(p.max == 1056000);
    p.related_cpus = 0;
    p.max = 2016000;
    sagit_limit(0, CPUFREQ_ADJUST, &p);
    assert(p.max == 2016000);
    p.related_cpus = 4;
    big_max_khz = 0;
    sagit_limit(0, CPUFREQ_ADJUST, &p);
    assert(p.max == 2016000);
}
#include <string.h>
#include <errno.h>
#include <stdlib.h>
#include <ctype.h>
#define nr_cpu_ids 8
#define cpu_possible(c) ((c) < nr_cpu_ids && (c) != 5)
#define for_each_possible_cpu(c) for ((c) = 0; (c) < nr_cpu_ids; ++(c)) if (cpu_possible(c))
#define per_cpu(var,c) ((var)[c])
#define WRITE_ONCE(target,v) ((target) = (v))
struct kernel_param;
static struct { unsigned int input_boost_freq; } sync_info[nr_cpu_ids];
static bool input_boost_enabled;
static const char *skip_spaces(const char *p) {
    while (isspace((unsigned char)*p)) ++p;
    return p;
}
static int kstrtouint(const char *p, unsigned int base, unsigned int *v) {
    char *end;
    unsigned long val = strtoul(p, &end, base);
    if (end == p || val > UINT_MAX || (*end && strcmp(end, "\n"))) return -EINVAL;
    *v = val;
    return 0;
}
""", fragment("drivers/cpufreq/cpu-boost.c", "static int parse_input_boost_freq(",
              "static int get_input_boost_freq("),
r"""
static void test_boost(void) {
    assert(!set_input_boost_freq("0:1248000\n", 0));
    assert(input_boost_enabled && sync_info[0].input_boost_freq == 1248000);
    assert(!set_input_boost_freq("0:1200000 4:1497600\n", 0));
    assert(sync_info[4].input_boost_freq == 1497600);
    assert(set_input_boost_freq("0:0 8:100", 0) == -EINVAL);
    assert(set_input_boost_freq("0:0 5:100", 0) == -EINVAL);
    assert(set_input_boost_freq("0:0 3:4294967296", 0) == -EINVAL);
    assert(set_input_boost_freq("0:100 2:", 0) == -EINVAL);
    assert(set_input_boost_freq("", 0) == -EINVAL);
    assert(sync_info[0].input_boost_freq == 1200000);
    assert(!set_input_boost_freq("0\n", 0));
    assert(!input_boost_enabled && !sync_info[4].input_boost_freq);
}
struct devfreq_msm_adreno_tz_data { u32 idler_low_us; };
struct devfreq_dev_status { unsigned long total_time, busy_time, current_frequency; };
struct devfreq_dev_profile { unsigned int max_state; unsigned long *freq_table; };
""", fragment(idler, "#define ADRENO_IDLE_WINDOW_US", "module_param("),
fragment(idler, "bool adreno_idler_target(", "\n}") + "\n}",
r"""
static void test_idler(void) {
    struct devfreq_msm_adreno_tz_data priv = {0};
    struct devfreq_dev_status sample = {10000, 100, 515000000};
    unsigned long table[] = {710000000, 515000000, 257000000};
    struct devfreq_dev_profile profile = {3, table};
    unsigned long target = sample.current_frequency;
    for (int i = 0; i < 9; ++i)
        assert(!adreno_idler_target(&priv, &sample, &profile, &target));
    assert(adreno_idler_target(&priv, &sample, &profile, &target));
    assert(target == 257000000);
    sample.busy_time = 501;
    assert(!adreno_idler_target(&priv, &sample, &profile, &target) && !priv.idler_low_us);
    sample.busy_time = 0;
    adreno_idler_active = false;
    for (int i = 0; i < 15; ++i)
        assert(!adreno_idler_target(&priv, &sample, &profile, &target));
    adreno_idler_active = true;
    sample.total_time = 1000000;
    assert(!adreno_idler_target(&priv, &sample, &profile, &target) && !priv.idler_low_us);
}
#define TSQ_QUEUED 0
#define TCP_TSQ_DEFERRED 1
#define TCPF_TSQ_DEFERRED (1UL << TCP_TSQ_DEFERRED)
#define TCP_DEFERRED_ALL TCPF_TSQ_DEFERRED
#define set_bit(b,addr) (*(addr) |= (1UL << (b)))
#define clear_bit(b,addr) do { assert(barrier); *(addr) &= ~(1UL << (b)); } while (0)
#define list_del(p) (*(p) = 0)
#define smp_mb__before_atomic() do { assert(!tp->tsq_node); barrier = true; } while (0)
#define cmpxchg(ptr,old,val) ((void)(*(ptr) = (val)), (old))
#define bh_lock_sock(sk) ((sk)->locked = true)
#define bh_unlock_sock(sk) ((sk)->locked = false)
#define sock_owned_by_user(sk) (assert((sk)->locked), (sk)->owned)
#define tcp_tsq_handler(sk) do { assert((sk)->locked); ++(sk)->sent; } while (0)
struct tsq_test {
    bool owned, locked;
    unsigned int sent;
    unsigned long sk_tsq_flags;
};
struct tsq_entry { struct tsq_test socket; unsigned int tsq_node; };
#define sock tsq_test
static void drain(struct tsq_entry *tp) {
    bool barrier = false;
    struct sock *sk;
""", fragment(tcp_output, "list_del(&tp->tsq_node);", "sk_free(sk);"),
r"""
}
""", fragment(tcp_output, "void tcp_release_cb(struct sock *sk)", "/* Here begins the tricky part"),
r"""
}
static void release(struct sock *sk) {
    bh_lock_sock(sk);
    tcp_release_cb(sk);
    sk->owned = false;
    bh_unlock_sock(sk);
}
static void test_tsq(void) {
    struct tsq_entry entry = {{true, false, 0, 1}, 1};
    struct sock *sk = &entry.socket;
    drain(&entry);
    assert(!sk->sent && sk->sk_tsq_flags == TCPF_TSQ_DEFERRED);
    release(sk);
    assert(sk->sent == 1 && !sk->sk_tsq_flags);
    /* Previous deferred work can run before the queued timer's tasklet. */
    sk->owned = true;
    entry.tsq_node = 1;
    sk->sk_tsq_flags = TCPF_TSQ_DEFERRED | (1UL << TSQ_QUEUED);
    release(sk);
    assert(sk->sent == 2 && sk->sk_tsq_flags == (1UL << TSQ_QUEUED));
    drain(&entry);
    assert(sk->sent == 3 && !sk->sk_tsq_flags);
}
#undef sock
#define sk_pacing_status status
#define smp_load_acquire(p) (*(p))
#define tcp_sk(sk) (sk)
#define tcp_mss_to_mtu(sk,mss) ((mss) + 40)
#define USEC_PER_SEC 1000000ULL
#define NSEC_PER_SEC 1000000000ULL
#define do_div(n,d) ((n) /= (d))
#define ktime_get() 0
#define ktime_add_ns(now,delta) ((now) + (delta))
#define hrtimer_start(timer,when,mode) (*(timer) = (when))
struct sock { u32 status, mss_cache, sk_max_pacing_rate, sk_pacing_rate; u64 pacing_timer; };
struct sk_buff { u32 len; };
""", fragment("include/net/sock.h", "enum sk_pacing {", "\n};") + "\n};",
fragment(bbr, "#define BW_SCALE", "/* BBR has the following modes"),
fragment(bbr, "static u64 bbr_rate_bytes_per_sec(", "/* Initialize pacing rate"),
fragment("net/ipv4/tcp_output.c", "static bool tcp_needs_internal_pacing(", "/* This routine actually transmits"),
r"""
int main(void) {
    struct sock sk = {SK_PACING_NEEDED, 1460, UINT_MAX, 0, 0};
    struct sk_buff packet = {1500};
    test_vote();
    test_boost();
    test_tsq();
    test_idler();
    assert(bbr_bw_to_pacing_rate(&sk, BW_UNIT, BBR_UNIT) == 1500000000);
    sk.sk_max_pacing_rate = 1500000;
    sk.sk_pacing_rate = bbr_bw_to_pacing_rate(&sk, BW_UNIT, BBR_UNIT);
    tcp_internal_pacing(&sk, &packet);
    assert(sk.pacing_timer == 1000000);
    sk.status = SK_PACING_FQ;
    sk.pacing_timer = 0;
    tcp_internal_pacing(&sk, &packet);
    assert(!sk.pacing_timer);
    return 0;
}
"""]
out = Path(sys.argv[1]) / "phase3-model"
subprocess.run(["clang", "-std=c11", "-Wall", "-Werror", "-x", "c", "-", "-o", str(out)],
               input="\n".join(program), text=True, check=True)
subprocess.run([str(out)], check=True)
print("CPU ceiling and input boost, GPU idle tracking, TSQ and BBR pacing host tests passed.")
