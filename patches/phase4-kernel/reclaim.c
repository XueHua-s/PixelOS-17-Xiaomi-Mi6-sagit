#include "model.h"
#include <sys/types.h>
typedef int64_t loff_t;
typedef unsigned int kuid_t;
typedef uint64_t u64;
#define NSEC_PER_SEC 1000000000ULL
#define ktime_get_boot_ns() (90ULL * NSEC_PER_SEC)
#define CONFIG_MACH_SAGIT 1
#define __user
#define PAGE_SHIFT 12
#define PAGE_SIZE (1UL << PAGE_SHIFT)
#define SZ_256M (256UL << 20)
#define SWAP_CLUSTER_MAX 32
#define SWP_WRITEOK 1
#define S_ISBLK(mode) ((mode) == 1)
#define spin_lock(lock) ((void)0)
#define spin_unlock(lock) ((void)0)
#define plist_for_each_entry(si,head,list) for ((si) = *(head); si; (si) = (si)->next)
#define file_inode(f) ((f)->inode)
#define swp_type(entry) (entry)
#define swapcache_free(slot) (freed = (slot))
#define get_nr_swap_pages() (swap_pages)

struct disk { const char *disk_name; };
struct block { struct disk *bd_disk; };
struct inode { int i_mode; struct task_struct *task; };
struct file { struct inode *inode; };
struct swap_info_struct {
    struct swap_info_struct *next;
    int flags, type;
    struct file *swap_file;
    struct block *bdev;
};
static struct swap_info_struct *swap_active_head;
static int freed;
static long swap_pages = 65536 + 1;

struct cred { int *user_ns; unsigned int uid, euid, suid, fsuid; };
struct mm_struct { struct vm_area_struct *mmap; int mmap_sem; };
struct signal { bool exiting; int oom_score_adj, cred_guard_mutex; };
struct task_struct {
    bool alive, leader, pending, memdie;
    int flags, exit_state;
    u64 real_start_time;
    struct mm_struct *mm;
    struct signal *signal;
    struct cred cred;
};
static int init_user_ns;
static struct task_struct caller;
static struct task_struct *current = &caller;
static bool has_cap;
#define current_cred() (&caller.cred)
#define capable(cap) (has_cap)
#define uid_eq(x,y) ((x) == (y))
#define KUIDT_INIT(x) (x)
#define __task_cred(t) (&(t)->cred)
#define fatal_signal_pending(t) ((t)->pending)
#define task_lock(t) ((void)0)
#define task_unlock(t) ((void)0)
#define pid_alive(t) ((t)->alive)
#define thread_group_leader(t) ((t)->leader)
#define PF_KTHREAD 1
#define PF_EXITING 2
#define lock_task_sighand(t,flags) (*(flags) = 0, (t)->signal != NULL)
#define unlock_task_sighand(t,flags) ((void)(flags))
#define signal_group_exit(s) ((s)->exiting)
#define test_tsk_thread_flag(t,f) ((t)->memdie)
#define rcu_read_lock() ((void)0)
#define rcu_read_unlock() ((void)0)
#define get_task_mm(t) ((t)->mm)
#define get_proc_task(i) ((i)->task)
#define put_task_struct(t) ((void)0)
#define copy_from_user(d,s,n) (memcpy(d,s,n), 0)
#define mutex_trylock(lock) (!*(lock) && (++*(lock)))
#define mutex_unlock(lock) assert(--*(lock) == 0)
#define down_read_trylock(lock) mutex_trylock(lock)
#define up_read(lock) mutex_unlock(lock)
#define mmput(mm) ((void)0)
#define nonseekable_open(i,f) (0)
#define cond_resched() ((void)0)
#define flush_tlb_mm(mm) ((void)0)
#define VM_SPECIAL 1
#define VM_SHARED 2
#define VM_LOCKONFAULT 4
#define VM_DONTDUMP 8
#define VM_LOCKED 16
#define VM_HUGETLB 32
#define is_vm_hugetlb_page(v) ((v)->vm_flags & VM_HUGETLB)

struct vm_area_struct {
    struct mm_struct *vm_mm;
    struct vm_area_struct *vm_next;
    unsigned long vm_start, vm_end, vm_flags;
    bool anon_vma, vm_file;
};
struct reclaim_param {
    struct vm_area_struct *vma;
    int nr_scanned, nr_to_reclaim, nr_reclaimed;
    struct task_struct *target;
    unsigned int expected_uid;
};
struct list_head { struct list_head *next; };
struct page {
    struct list_head lru;
    bool file, nobacking, ksm, compound, swapcache, unevictable, mlocked;
    int mapcount;
};
#define PageAnon(p) (!(p)->file)
#define PageSwapBacked(p) (!(p)->nobacking)
#define PageKsm(p) ((p)->ksm)
#define PageCompound(p) ((p)->compound)
#define PageSwapCache(p) ((p)->swapcache)
#define PageUnevictable(p) ((p)->unevictable)
#define PageMlocked(p) ((p)->mlocked)
#define page_mapcount(p) ((p)->mapcount)
#define LIST_HEAD(name) struct list_head name = {0}
#define list_add(node,h) ((node)->next = (h)->next, (h)->next = (node))
#define list_del(node) ((node)->next = NULL)
#define list_for_each_entry_safe(pos,n,h,field) \
    for ((pos) = (void *)(h)->next; (pos) && ((n) = (void *)(pos)->field.next, true); (pos) = (n))
#define inc_zone_page_state(p,c) (++isolated_pages)
#define dec_zone_page_state(p,c) (--isolated_pages)
#define putback_lru_page(p) (++returned_pages)

typedef int spinlock_t;
typedef struct page *pte_t;
typedef pte_t *pmd_t;
struct mm_walk {
    struct mm_struct *mm;
    int (*pmd_entry)(pmd_t *, unsigned long, unsigned long, struct mm_walk *);
    void *private;
};
static unsigned int scanned, isolated_pages, returned_pages, attempted;
static bool promote, no_progress;
static struct page pages[16384];
static pte_t ptes[16384];
static struct signal signal_state = {false, 900, 0};
#define pmd_trans_huge(pmd) false
#define pmd_trans_unstable(pmd) false
#define pte_offset_map_lock(mm,pmd,addr,ptl) (*(ptl) = NULL, *(pmd) + ((addr) >> PAGE_SHIFT))
#define pte_unmap_unlock(start,ptl) ((void)(ptl))
#define pte_present(p) (++scanned, (p) != NULL)
#define vm_normal_page(v,a,p) (p)
static int isolate_lru_page(struct page *page)
{
    if (promote)
        signal_state.oom_score_adj = 200;
    return 0;
}
static int reclaim_pages_from_list(struct list_head *h, struct vm_area_struct *vma)
{
    int batch = 0;
    assert(!vma->vm_file && !vma->vm_flags);
    while (h->next) {
        h->next = h->next->next;
        assert(isolated_pages > 0);
        --isolated_pages;
        ++batch;
    }
    assert(batch <= SWAP_CLUSTER_MAX);
    attempted += batch;
    return no_progress ? 0 : batch;
}
static int walk_page_range(unsigned long start, unsigned long end, struct mm_walk *walk)
{
    pmd_t pmd = ptes;
    while (start < end) {
        unsigned long next = min(end, start + 512 * PAGE_SIZE);
        int ret = walk->pmd_entry(&pmd, start, next, walk);
        if (ret)
            return ret;
        start = next;
    }
    return 0;
}
#include "reclaim.inc"

static struct cred ids(unsigned int uid)
{
    return (struct cred){&init_user_ns, uid, uid, uid, uid};
}
static ssize_t issue(struct file *f, const char *s)
{
    scanned = isolated_pages = returned_pages = attempted = 0;
    ssize_t result = reclaim_write(f, s, strlen(s), NULL);
    assert(!isolated_pages);
    return result;
}
int main(void)
{
    struct disk disk = {"zram0"};
    struct block block = {&disk};
    struct inode swap_inode = {1, NULL};
    struct file swap = {&swap_inode};
    struct swap_info_struct area = {NULL, SWP_WRITEOK, 3, &swap, &block};
    struct vm_area_struct vma = {.anon_vma = true, .vm_end = sizeof(pages)/sizeof(*pages)*PAGE_SIZE};
    struct mm_struct mm = {&vma, 0};
    struct task_struct task = {.alive = true, .leader = true, .mm = &mm, .signal = &signal_state};
    struct inode inode = {0, &task};
    struct file f = {&inode};
    const char *cmd = "sagit_anon:110000";
    unsigned int uid;
    vma.vm_mm = &mm;
    task.cred = ids(110000);
    current->cred = ids(1069);
    assert(sagit_reclaim_open(&inode, &f) == -EPERM);
    has_cap = true;
    assert(!sagit_reclaim_open(&inode, &f));
    current->cred = ids(0);
    assert(issue(&f, cmd) == -EPERM);
    current->cred = ids(1069);
    assert(issue(&f, "file") == -EINVAL && issue(&f, "all") == -EINVAL);
    assert(issue(&f, "anon") == -EINVAL && issue(&f, "0 64k") == -EINVAL);
    assert(issue(&f, "sagit_anon:9999") == -EPERM && issue(&f, "sagit_anon:20000") == -EPERM);
    assert(issue(&f, "sagit_anon:4294967296") == -EINVAL);
    assert(issue(&f, "sagit_anon:+110000") == -EINVAL && issue(&f, "sagit_anon:110000\n") == -EINVAL);
    assert(sagit_parse_reclaim("sagit_anon:10000\0x", 18, &uid) == -EINVAL);
    assert(!sagit_parse_reclaim("sagit_anon:19999", 16, &uid) && uid == 19999);
    assert(issue(&f, cmd) == -ENOSPC);
    swap_active_head = &area;
    swap_pages = 65536;
    assert(issue(&f, cmd) == -ENOSPC);
    assert(use_slot(3, true) && !use_slot(4, true) && freed == 4);
    swap_pages++;
    area.next = &area;
    assert(issue(&f, cmd) == -ENOSPC);
    area.next = NULL;
    disk.disk_name = "sda";
    assert(issue(&f, cmd) == -ENOSPC && !use_slot(3, true) && freed == 3);
    assert(use_slot(3, false));
    disk.disk_name = "zram0";
    assert(issue(&f, "sagit_anon:10000") == -EPERM);
    task.cred.euid++;
    assert(issue(&f, cmd) == -EPERM);
    task.cred = ids(110000);
    inode.task = NULL;
    assert(issue(&f, cmd) == -ESRCH);
    inode.task = &task;
    task.flags = PF_EXITING;
    assert(issue(&f, cmd) == -ESRCH);
    task.flags = 0;
    task.real_start_time = 60 * NSEC_PER_SEC + 1;
    assert(issue(&f, cmd) == -EAGAIN);
    task.real_start_time = 91 * NSEC_PER_SEC;
    assert(issue(&f, cmd) == -EAGAIN);
    task.real_start_time = 60 * NSEC_PER_SEC;
    task.pending = true;
    assert(issue(&f, cmd) == -ESRCH);
    task.pending = false;
    task.leader = false;
    assert(issue(&f, cmd) == -ESRCH);
    task.leader = true;
    signal_state.exiting = true;
    assert(issue(&f, cmd) == -ESRCH);
    signal_state.exiting = false;
    signal_state.cred_guard_mutex = 1;
    assert(issue(&f, cmd) == -EAGAIN);
    signal_state.cred_guard_mutex = 0;
    signal_state.oom_score_adj = 899;
    assert(issue(&f, cmd) == -EAGAIN);
    signal_state.oom_score_adj = 900;
    mm.mmap_sem = 1;
    assert(issue(&f, cmd) == -EAGAIN);
    mm.mmap_sem = 0;
    for (int i = 0; i < 16384; ++i) {
        pages[i].mapcount = 1;
        ptes[i] = &pages[i];
    }
    vma.vm_file = true;
    assert(issue(&f, cmd) > 0 && !scanned);
    vma.vm_file = false;
    vma.vm_flags = VM_SHARED | VM_LOCKED;
    assert(issue(&f, cmd) > 0 && !scanned);
    vma.vm_flags = 0;
    promote = true;
    assert(issue(&f, cmd) == -EAGAIN && returned_pages == 32 && !attempted);
    promote = false;
    signal_state.oom_score_adj = 900;
    assert(issue(&f, cmd) == strlen(cmd) && attempted == 8192 && scanned == 8192);
    struct vm_area_struct second = vma;
    vma.vm_end = second.vm_start = 3333 * PAGE_SIZE;
    vma.vm_next = &second;
    assert(issue(&f, cmd) > 0 && attempted == 8192 && scanned == 8192);
    vma.vm_next = NULL;
    vma.vm_end = second.vm_end;
    no_progress = true;
    assert(issue(&f, cmd) > 0 && attempted == 8192 && scanned == 8192);
    no_progress = false;
    struct reclaim_param rp = {.nr_to_reclaim = 37, .expected_uid = 110000};
    assert(!reclaim_task_anon(&task, &rp) && rp.nr_reclaimed == 37 && rp.nr_scanned == 37);
    pages[0].file = true;
    pages[1].ksm = true;
    pages[2].compound = true;
    pages[3].swapcache = true;
    pages[4].unevictable = true;
    pages[5].mlocked = true;
    pages[6].mapcount = 2;
    pages[7].nobacking = true;
    ptes[8] = NULL;
    assert(issue(&f, cmd) > 0 && attempted == 8192 - 9 && scanned == 8192);
    assert(!mm.mmap_sem && !signal_state.cred_guard_mutex);
    puts("LMKD authorization, PID and UID checks, ZRAM, page filters, batches and stop conditions passed.");
    return 0;
}
