# 小米 6 Phase 2 内核核查记录

内核仓 `XueHua-s/android_kernel_xiaomi_msm8998` 的 `seventeen-tuned` 从 `checkpoint-phase1-bringup`（`ae412bd1`）分出。优化检查点为 `checkpoint-phase2-power-mem`（`c55cc476a6f95c8cafc98533572b3919ba8d82e9`）。内核改动已入该提交，本目录只保留核查工具与来源说明，无须再向内核应用补丁。

## 可复现检查

在主仓运行以下命令。可传入其他位置的内核 Git 工作树作为第一个参数。

```sh
patches/phase2-kernel/check-kernel.sh
```

脚本复用相邻目录 `phase1-bpf-4.4/check-kernel.sh` 的 Kconfig、生成头文件、ABI 断言与 103 个 ARM64 C 单元。额外 22 个单元见 `kernel-syntax.list`，包括信号、旧版 freezer、唤醒、ZRAM、换页及 LZ4/ZSTD 的实际实现。新增检查还会关闭屏蔽器、LZ4 默认选项和 ZSTD，验证对应分支可以解析。需要 Bash、Git、GNU Make、Clang、bc、Python 3 及常用命令行工具。中间文件只写到该内核仓 Git 目录的临时子目录，退出时清理。

`check-model.py` 抽取内核源码中的 C 函数，在宿主以模拟的锁、任务、唤醒及计数接口测试父子冻结、迁移、解除冻结、内核线程例外、精确名称匹配、开关和三种内存区组合。另检查每轮信号重试均先判断线程组退出。宿主用例无法覆盖 SMP 竞争、真实信号投递、Binder、无线电或系统休眠时序。

本轮通过 125 个不同翻译单元、有效配置、回退配置及宿主用例。宿主 Kconfig 工具有历史格式字符串警告，macOS 链接器探测不支持 Cortex-A53 843419 选项，原调度器另有数组与空指针比较警告。未链接内核，未构建镜像，未做设备测试。须先在 WSL2 完成 Phase 1 编译和真机点亮，之后再编译本检查点。

## 冻结接口

- `CONFIG_CGROUP_FREEZER=y` 保留 v1 控制器。v2 的非根组在 `kernel/cgroup.c` 直接提供 `cgroup.freeze`，写入 0 或 1，读取本组请求。父组冻结时子组仍受约束。实际完成状态从 `cgroup.events` 的 `frozen` 字段读取，保留原 `populated`。状态变化通过 kernfs 发出通知。
- 本树的 `cgroup_task_count()` 包含非任务的临时引用。新实现以 `css_set_lock` 维护实际任务、直接子组与冻结计数。子组继承有效冻结请求。只有本组任务与所有子组都已冻结，父组才报告完成。内核线程不进入冻结陷阱，含此类线程的组不会误报完成。
- `kernel/signal.c` 使用独立的 `JOBCTL_TRAP_FREEZE` 位和可中断等待。每轮重试先处理线程组退出，再处理 STOP、ptrace 和冻结。迁移、创建、退出及 `kernel/fork.c` 的 vfork 等待更新计数。保留 4.4 的系统休眠接口和基线 Binder 冻结 ioctl。
- 源码取自 Roman Gushchin 的 [Linux 76f969e8948d](https://github.com/torvalds/linux/commit/76f969e8948d82e78e1bc4beb6b9465908e74873) 经 [MSM8998 的 4.4 回移 fd97bdd0ca38](https://github.com/xiaomi-msm8998-devs/android_kernel_xiaomi_msm8998/commit/fd97bdd0ca38c62b013b831dafc7ddf4298372ed) 适配。交叉核查了 [Linux v6.6 的信号循环](https://github.com/torvalds/linux/blob/v6.6/kernel/signal.c)、[继承冻结状态](https://github.com/torvalds/linux/blob/v6.6/kernel/cgroup/cgroup.c)、Roman Gushchin 的 [阻止错误解冻](https://github.com/torvalds/linux/commit/cb2c4cd87874a7975b7b8615866b3a87bae10aab) 和 [退出处理](https://github.com/torvalds/linux/commit/96b9c592def5d7203bdad1337d9c92a2183de5cb)，以及 Honglei Wang 的 [减少无关迁移唤醒](https://github.com/torvalds/linux/commit/742e8cd3e1ba6f19cad6d912f8d469df5557d0fd)。保留 4.4 的单文件 cgroup 核心，未导入其他控制器重构。
- 真机需检查系统 Cached Apps Freezer 状态、待测应用 UID/PID 组的请求与完成值、切回前台、冻结时终止、嵌套组及 Binder 同步和异步调用。避免对系统服务所在组手工写入冻结值。

## 网络唤醒回退

`CONFIG_BOEFFLA_WL_BLOCKER=y` 启用本树专用的 Boeffla 风格过滤器。实现位于 `drivers/base/power/boeffla_wl_blocker.c` 和 `wakeup.c`，使用固定精确名称和模块参数。过滤新的持续持有和正时长持有，保留零时长事件、已有定时器、释放路径及硬件 IRQ。没有任意字符串屏蔽接口。

下列文件位于 `/sys/module/boeffla_wl_blocker/parameters/`，读写受 root 权限及 SELinux 限制。出现 WLAN、移动数据、通话、热点或 FCM 通知异常时，先把 `enabled` 写为 `0` 对比，写回 `1` 恢复。无法访问 sysfs 时可用启动参数 `boeffla_wl_blocker.enabled=0` 关闭。无需放宽 SELinux。修改开关只影响后续请求。

| 文件 | 用途 |
| --- | --- |
| `enabled` | 默认开启，读回 Y 或 N |
| `mask` | 默认 31。位 0 至 4 依次对应 `qcom_rx_wakelock`、`wlan_rx_wake`、`wlan_ctrl_wake`、`IPA_WS`、`netmgr_wl`，置位即过滤。写 23 可单独放行 IPA_WS |
| `blocked_sources` | 只读，逐行显示位号、名称及跳过的持有请求累计数 |

本树在 `drivers/staging/qcacld-3.0/core/hdd/src/wlan_hdd_main.c` 找到 `qcom_rx_wakelock`，在 `drivers/platform/msm/ipa/ipa_v{2,3}/ipa.c` 找到 `IPA_WS`。另三个名称是否由运行中的服务或其他驱动注册，需以真机计数核实。命中次数不能直接换算成省电量。

## 内存与 LMKD

- `CONFIG_SWAP`、`CONFIG_ZRAM`、`CONFIG_ZSMALLOC`、`CONFIG_ZRAM_DEF_COMP_LZ4`、`CONFIG_CRYPTO_LZ4`、`CONFIG_CRYPTO_ZSTD` 均为内建。使用已有同步 crypto 实现，清除对不存在的 `CRYPTO_ACOMP2` 的选择，ZSTD 沿用正常优化级别。新 ZRAM 设备默认 LZ4。要选 ZSTD，需在初始化磁盘容量前通过 `comp_algorithm` 选择 `zstd`。勿在线重置使用中的交换设备。容量由设备 fstab 配置。
- 禁用 `CONFIG_ANDROID_LOW_MEMORY_KILLER`，保留默认启用的 PSI。核对 `kernel/sched/core.c` 的初始化、`mm/page_alloc.c` 与 `mm/vmscan.c` 的 stall 记账、`kernel/sched/psi.c` 的 `/proc/pressure/memory`、触发器写入与 POLLPRI。Android 17 的 [lmkd.cpp](https://android.googlesource.com/platform/system/memory/lmkd/+/refs/tags/android-17.0.0_r1/lmkd.cpp) 在缺少内存事件时会参照 `pgscan_direct`、`pgscan_kswapd`、`pgrefill` 与 refault 变化。
- `mm/vmstat.c` 从同一快照累加各区计数并在 `/proc/vmstat` 末尾追加上述三个全局量，保留旧分区字段。修复 `/proc/zoneinfo` 的首个有效内存区判定、节点编号及统计名偏移，让 LMKD 可以读取 `nr_inactive_file`、`nr_active_file` 和各区水位。
- 真机核查 `/proc/swaps`、`/sys/block/zram0/comp_algorithm` 中的 `[lz4]`、`/proc/pressure/memory` 的 some/full、`/proc/vmstat` 与 `/proc/zoneinfo`，并查看 lmkd 注册触发器和内存压力日志。宿主静态检查无法证明触发器、回收比例和通知延迟的实际表现。
- **MGLRU 暂缓。** `include/linux/mmzone.h` 的 `lruvec` 仍以 zone 为单位，匿名页和文件页各有活跃与非活跃链表。`mm/vmscan.c` 的扫描和 `mm/workingset.c`、`mm/memcontrol.c` 的 refault 与 memcg 记账依赖这些结构。本树缺少 LRU_GEN、folio 及分代扫描状态。移植将跨越页表遍历、页标志、内存组及回收核心，单靠当前静态门控难以验明正确性。本轮保留原回收策略。
