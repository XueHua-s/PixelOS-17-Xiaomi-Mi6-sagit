# sagit Phase 4 内核接口与静态验证

基于 [checkpoint-phase3-perf-thermal](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/commit/f60b1e76eb5bde2dba90a8679c1ad84255837ee7)。本阶段直接修改优化分支的 4.4 内核，未引入额外内核补丁包。平台侧由 `patches/phase4-platform/` 与设备端 `sagit-game` 配合。先在 WSL2 编译并真机验证 Phase 1，确认基线点亮后再验证优化版。

## LMKD 匿名页回收

`CONFIG_PROCESS_RECLAIM=y` 开启现有进程回收路径。sagit 在 `mm/Makefile` 排除旧的 `mm/process_reclaim.c` 自动 vmpressure 工作者，预处理后也没有旧的 `file`、`all`、`anon` 或地址范围命令。其他机型保留旧命令和工作者的编译选择。

- `fs/proc/base.c` 沿用仅属主可写的 `/proc/<pid>/reclaim`。`fs/proc/task_mmu.c` 在打开和写入时都检查初始用户命名空间、真实 / 有效 / 保存 / 文件系统 UID 均为 1069，且调用者持有 `CAP_DAC_OVERRIDE`。SELinux 与 procfs 的访问检查照常生效。仅接受 `sagit_anon:<十进制 UID>`，不接收空格、额外字符、换行、内嵌 NUL 或数值溢出。
- UID 的用户内编号必须在 10000 至 19999 之间，用户偏移为 100000。依据 [PixelOS seventeen 的 Android UID 定义](https://github.com/PixelOS-AOSP/android_system_core/blob/a2eb9b585295d0186a1df81f83feed6ab4b43b67/libcutils/include/private/android_filesystem_config.h)。当前用户、游戏 UID、微信和 QQ 等白名单由 framework 与独立 LMKD 进程筛选，内核只识别凭据和进程状态。
- `get_proc_task(file_inode(file))` 使用 inode 持有的 `struct pid`。打开后即使数字 PID 重新分配，文件也不会指向新进程。打开前的短窗再以 `task->real_start_time` 过滤，要求进程至少已存活 30 秒，与用户态最长 30 秒的有效期配套。该字段由 `kernel/fork.c` 的 `ktime_get_boot_ns()` 初始化。新近进入缓存的进程可能被保守跳过。
- 使用 `cred_guard_mutex` 和 `mmap_sem` 的非阻塞加锁，固定任务与地址空间引用。在首次扫描、每批隔离前及隔离后复核目标 UID、进程组主线程、地址空间、退出及致命信号状态，并要求 `oom_score_adj >= 900`。若目标此时已转前台，则归还本批隔离页，停止后续回收。处理中的一批最多 32 页，状态检查不与整段换出 I/O 互锁。
- 复用 `reclaim_task_anon`、`reclaim_pages_from_list` 和 `shrink_page_list`。单次请求最多访问 8192 个 PTE，包含未命中和跳过的页。在本机 4 KiB 页配置下最多对应 32 MiB，实际释放量可能为零。另有 4096 个 VMA 上限，每个 VMA 最多查看前 32 MiB。批量大小受剩余预算及 `SWAP_CLUSTER_MAX` 共同限制，末项后推进地址，避免重复隔离和无限扫描。
- 跳过文件映射、共享或特殊区域、锁页、禁止转储区域、巨页、KSM、复合页、已在交换缓存或多重映射的页。在 `mm/vmscan.c` 的页锁内复查匿名、可交换和单映射状态。没有清文件页、移除全局缓存或直接终止任务的内核命令。
- `mm/swapfile.c` 检查系统只有一个可写的 `zram0` 块交换区，并为其他用途保留 256 MiB 交换空间。`mm/swap_state.c` 在分配槽位后再次核实实际设备类型和余量，检查失败立即归还槽，不交给目标页。普通内核回收继续使用原有交换策略。`FRONTSWAP` 和 `ZRAM_WRITEBACK` 保持关闭。并发的常规系统换出仍可能改变余量。
- `EPERM` 表示权限或 UID 不符，`EINVAL` 表示命令无效，`ESRCH` 表示进程不存在或正在退出，`EAGAIN` 表示状态、年龄或锁暂不符合，`ENOSPC` 表示回收所需的 ZRAM 条件不满足。成功返回命令长度仅表示请求处理完毕。中途停止时已完成的批次可能已经换出。

## GAME_LOADING 与调度组

`drivers/cpufreq/sagit_game_vote.c` 增加 `CONFIG_SAGIT_GAME_VOTE=y` 和权限 0600 的 `/sys/module/sagit_game_vote/parameters/loading_ms`。只有设备侧获准的服务需要写入。

| 操作 | 行为 |
| --- | --- |
| 写入 1 至 5000 | 从当前时刻起按毫秒设置一次加载投票。尚有有效票时返回 `EBUSY`，不会自动延长 |
| 写入 0 | 立即撤回本票，重新计算各在线策略 |
| 读取 | 返回向上取整的剩余毫秒数，到期或未激活时返回 0 |

小核请求 1248000 kHz，大核请求 1804800 kHz。按策略表选择不超过请求与现有上限的最高有效频点。v1 大核对应 1785600 kHz，v2 和 v2.1 对应 1804800 kHz。投票不降低已有更高下限，不抬高上限，不强制 CPU 上线。`CPUFREQ_ADJUST` 优先级为 `INT_MIN + 1`，第 3 阶段的附加温控上限仍以 `INT_MIN` 最后收紧。

绝对 `CLOCK_BOOTTIME` 截止时间包含休眠。到期后 notifier 不再贡献额外下限。高精度定时器通知高优先级工作队列重新计算 CPUFreq，过期工作会核对新票，避免取消新请求。激活失败立即撤票，撤回刷新失败以 100 毫秒间隔重试最多三次。实际硬件变化仍受调度延迟、休眠与驱动状态影响。未修改 GPU 频点、TSENS、供电或 CPU 热保护。

[Android 17 的 init.rc](https://github.com/PixelOS-AOSP/android_system_core/blob/a2eb9b585295d0186a1df81f83feed6ab4b43b67/rootdir/init.rc) 创建 foreground、background、top-app、rt、camera-daemon、nnapi-hal 六个 schedtune 子组。`kernel/sched/tune.c` 的数组包含根组，故仅 sagit 将 `BOOSTGROUPS_COUNT` 从 6 调到 7。多个活跃组共享 CPU 时仍取最大 boost，后台负 boost 不提供逐任务的硬频率上限。

## 验证与回退

从主仓执行 `patches/phase4-kernel/check-kernel.sh`。可指定内核目录作为第一个参数。依赖同 [Phase 3 静态门控](../phase3-kernel/README.md)。脚本复用前三阶段生成头、DTB 与宿主测试，额外校验 Kconfig、实际 Kbuild 对象选择、proc 命令隔离、schedtune 槽位和 6 个新 arm64 C 单元。合计 181 个目标检查单元。另以临时头检查关闭本功能以及非 sagit 的共享调用路径，后者单独包含 `mm/process_reclaim.c`。

`check-model.py` 提取实际 C 逻辑，`reclaim.c` 与 `loading.c` 用模拟的页表、交换设备、任务、CPU 策略和时钟测试授权、解析、目标切换、年龄边界、无回收进展、跨 VMA 页数上限、设备切换、限频、到期、撤回和更新失败。原树 `mm/rmap.c` 的指针转枚举告警及前几阶段已记录的宿主告警仍存在。

这些检查没有编译 Android 整包或链接设备内核。真机还需验证 SELinux 实际授权、PID 复用与并发退出、切前台、ZRAM 读回与交换活动、内存压力时的延迟、休眠唤醒和服务异常退出后 CPUFreq 的实际恢复。无需通过加热设备触发保护。停用时先停止用户态请求并撤回本票，整套回退使用四仓配套的 `checkpoint-phase3-perf-thermal`。
