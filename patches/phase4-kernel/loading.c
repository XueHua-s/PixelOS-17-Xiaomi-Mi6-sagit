#include "model.h"

typedef uint64_t u64;
struct notifier_block;
struct work_struct;
struct kernel_param;
struct hrtimer { u64 until; };
struct cpufreq_frequency_table { unsigned int frequency; };
struct cpufreq_policy {
    unsigned int min, max, related_cpus;
    struct { unsigned int min_freq, max_freq; } cpuinfo;
    struct cpufreq_frequency_table *freq_table;
};

static u64 now_ns;
static unsigned int updates, retries_queued;
static int refresh_error;
static int sagit_game_refresh(void)
{
    updates++;
    int ret = refresh_error;
    refresh_error = 0;
    return ret;
}
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x) = (v))
#define NSEC_PER_MSEC 1000000ULL
#define DIV_ROUND_UP_ULL(x,d) (((x) + (d) - 1) / (d))
#define DEFINE_MUTEX(name) int name
#define mutex_lock(m) assert(!(*(m))++)
#define mutex_unlock(m) assert((*(m))-- == 1)
#define CPUFREQ_ADJUST 1
#define NOTIFY_DONE 0
#define cpufreq_for_each_valid_entry(p,t) for ((p) = (t); (p)->frequency; ++(p))
#define cpumask_first(mask) (mask)
#define ktime_get_boot_ns() now_ns
#define ns_to_ktime(t) (t)
#define hrtimer_cancel(t) ((t)->until = 0)
#define hrtimer_start(t,ts,mode) ((t)->until = (ts))
#define mod_delayed_work(q,w,ms) (++retries_queued)
#include "loading.inc"

int main(void)
{
    struct cpufreq_frequency_table table[] = {
        {300000}, {1248000}, {1478400}, {1785600}, {2016000}, {0}
    };
    struct cpufreq_policy p = {300000, 2016000, 4, {300000, 2016000}, table};
    now_ns = 17 * NSEC_PER_MSEC;
    assert(sagit_set_loading("1", NULL) == -ENODEV);
    vote_ready = true;
    assert(sagit_set_loading("5001", NULL) == -ERANGE);
    assert(sagit_set_loading("bad", NULL) == -EINVAL);
    assert(!sagit_set_loading("5000", NULL));
    u64 end = now_ns + 5000 * NSEC_PER_MSEC;
    assert(loading_timer.until == end && loading_until_ns == end && updates == 1);
    assert(sagit_set_loading("10", NULL) == -EBUSY && loading_until_ns == end);
    assert(sagit_remaining_ms(end, end - 1) == 1 && !sagit_remaining_ms(end, end));
    sagit_game_adjust(NULL, CPUFREQ_ADJUST, &p);
    assert(p.min == 1785600 && p.max == 2016000);
    p.related_cpus = 0;
    p.min = 300000;
    sagit_game_adjust(NULL, CPUFREQ_ADJUST, &p);
    assert(p.min == 1248000);
    p.related_cpus = 4;
    p.max = 1410000;
    p.min = 300000;
    sagit_game_adjust(NULL, CPUFREQ_ADJUST, &p);
    assert(p.min == 1248000 && p.max == 1410000);
    p.min = 1350000;
    sagit_game_adjust(NULL, CPUFREQ_ADJUST, &p);
    assert(p.min == 1350000 && p.max == 1410000);
    now_ns = end;
    p.min = 300000;
    sagit_game_adjust(NULL, CPUFREQ_ADJUST, &p);
    assert(p.min == 300000);
    sagit_expire_loading(NULL);
    assert(!loading_until_ns && updates == 2);
    assert(!sagit_set_loading("1", NULL));
    sagit_expire_loading(NULL);
    assert(loading_until_ns > now_ns && updates == 3);
    assert(!sagit_set_loading("0", NULL) && !loading_until_ns && !loading_timer.until);
    refresh_error = -EIO;
    assert(sagit_set_loading("50", NULL) == -EIO && !loading_until_ns && !loading_timer.until);
    assert(!sagit_set_loading("250", NULL));
    now_ns += 60000 * NSEC_PER_MSEC;
    refresh_error = -EIO;
    sagit_expire_loading(NULL);
    assert(!loading_until_ns && retries_queued == 1);
    puts("GAME_LOADING limits, timeout, cancellation and refresh failure passed.");
    return 0;
}
