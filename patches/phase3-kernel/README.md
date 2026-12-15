# sagit Phase 3 内核核查与回退

本阶段基于内核 `checkpoint-phase2-power-mem`，提交 `c55cc476a6f95c8cafc98533572b3919ba8d82e9`。功能已放入 `seventeen-tuned` 内核源码。`optional/` 里的两份补丁单独选择，平台补丁脚本不自动应用。Phase 1 仍须在 WSL2 编译并先通过小米 6 真机点亮验证。

## 在主仓复跑

```sh
patches/phase3-kernel/check-kernel.sh
```

可传入内核目录作为首个参数。依赖 Git、Bash、Python 3、Clang、GNU make、bc 和宿主 C 开发环境。脚本复用前两阶段的实际 Kconfig 和生成头文件，临时工作放在内核 Git 目录，退出后清理。

- 覆盖前两阶段 125 个及本阶段 50 个互不重复的 arm64 C 编译单元。三份 `kernel-syntax.list` 覆盖本次全部 39 个修改或新增 C 文件，并检查关联的 UFS、CPUFreq、KGSL 和 TSENS 代码。目标未开 SYN cookies，两个可选源文件仅在语法测试中定义 `CONFIG_SYN_COOKIES`。另检查关闭 Idler 或默认 fq_codel 的分支。
- 通过宿主 Clang 构建树内 `dtc`，预处理三款设备树，编译并反编译 DTB，逐项断言 GPU、CPU 和 TSENS 数据。`protected.blobs` 记录基底四个 DTSI 与两个热控驱动的 Git 对象哈希，任何改写都需要重新审查。
- `check-model.py` 从实际源码提取限频、Input Boost 解析、低负载跟踪、BBR 发送速率、pacing 定时器及 TSQ 移交逻辑，在简化的宿主环境执行。另有 BBR 私有状态、skb 控制块大小断言。可选补丁在临时副本中验证单独和组合应用、逆向检查、撤销。
- macOS 实测仍有原代码 Kconfig 工具、CPU 掩码比较和宿主链接器不支持 `--fix-cortex-a53-843419` 的告警。三款原始设备树双向转换产生 168 条 `unit_address_vs_reg` 告警。需要在目标 LLVM 工具链复核链接器选项。这里没有链接内核、编译 ROM 或实机测试，不能从宿主模型推断续航、温度或吞吐提升。

## GPU 与热保护

`arch/arm/boot/dts/qcom/Makefile` 列出三个 sagit DTB。`msm8998-gpu.dtsi` 给出 v1 数据，`msm8998-v2.dtsi` 改写后由 v2.1 继承。三份最终树均无独立 `qcom,gpu-pwrlevel-bins`。最后一个 27 MHz 档为关断档，KGSL 不把它列入活动频点。

| 设备树 | Adreno 芯片 ID | 频点，单位 MHz | 初始档索引 | 大核 1804800 / 1497600 kHz 投票向下取整 |
| --- | --- | --- | --- | --- |
| sagit-msm8998-mtp | 0x05040000 | 650、504、403、332、251、171、27 | 4 | 1785600 / 1478400 |
| sagit-msm8998-v2-mtp | 0x05040001 | 710、670、596、515、414、342、257、27 | 6 | 1804800 / 1497600 |
| sagit-msm8998-v2.1-mtp | 0x05040001 | 710、670、596、515、414、342、257、27 | 6 | 1804800 / 1497600 |

沿用原有频率和电压，未修改 CPR。v1 保留 650 MHz，其他两款最高 710 MHz。没有足够的 CPR、电压、分档及实机证据支持 767 MHz，因此没有提供实验档。严禁 800 MHz。

- 本地实现 `drivers/devfreq/adreno_idler.c`，接入 `governor_msm_adreno_tz.c`。有效样本每次最长 50 ms，持续累计 100 ms 且忙碌占比不超过 5% 后请求最低活动频率。负载回升、无效样本和休眠会重置计数。最终目标仍由 KGSL 的电源与温控约束决定。写 `N` 至 `/sys/module/adreno_idler/parameters/adreno_idler_active` 可关闭，写 `Y` 恢复，权限 0600。
- `drivers/gpu/msm/adreno.c` 检查电源档索引重复、缺口、降序与初始档边界，并补齐设备树引用释放。`kgsl_pwrscale.c` 限制上下文跳档。TZ governor 初始化统计和频点数组，限制带符号增量，64 位 SCM 返回错误时保持原档。
- `msm8998.dtsi` 第 2298 至 2317 行的 TSENS0 为 `0x10aa000`，12 路传感器，普通 / critical SPI 为 458 / 445。TSENS1 为 `0x10ad000`，8 路，SPI 为 184 / 430。`drivers/thermal/msm-tsens.c` 中 `tsens_tm_critical_irq_thread`、`request_threaded_irq` 及 `enable_irq_wake` 路径保持原样，配置 `THERMAL_MONITOR`、`THERMAL_TSENS8974` 均开启。
- 同一 DTSI 第 2641 至 2645 行可见 `therm-reset-temp=115`、`hotplug-temp=105` 和 `core-limit-temp=70`。`drivers/thermal/msm_thermal.c` 的 `probe_therm_reset` 读取阈值，`therm_set_threshold` 注册保护。这些是内核可见配置。**静态源码无法证明固件或硬件在 95 至 100°C 断电**。需要厂商固件或硬件资料进一步核实。不得通过故意过热验证，不应把用户态温控切换当作硬件保护验证。

## 调度、限频及 UFS

`sagit_defconfig` 默认 `schedutil`，关闭 WALT。`kernel/sched/cpufreq_schedutil.c` 的 `use_pelt()` 选择 PELT，保留 HMP、cpuset 和 schedtune。`qcom,governor-per-policy` 使各策略的 `schedutil/up_rate_limit_us` 和 `down_rate_limit_us` 位于 `/sys/devices/system/cpu/cpufreq/policy*/` 下。该 4.4 树缺少 Uclamp 所需的任务、运行队列、组约束及 sched_setattr 接口，整套回移还会重叠现有 HMP、schedtune 和 freezer 路径。本阶段采用 cpuset + schedtune。

`drivers/cpufreq/sagit_thermal_vote.c` 提供 `/sys/module/sagit_thermal_vote/parameters/big_max_khz`，权限 0600，默认 0。它在 `CPUFREQ_ADJUST` 的末尾仅收紧 CPU4 至 CPU7 所在策略，取原上限和本次投票的较小值。按硬件表向下取整，低于最低档返回 `-ERANGE`，大核全离线时非零投票返回 `-ENODEV`。刷新失败恢复原投票。写 0 仅撤销本项，读回值只代表本项。`cpu-boost.c` 限制输入加速下限不得超过现有上限，并先校验整个 CPU 列表、可能的 CPU 掩码及数值范围。

`drivers/scsi/scsi.c` 和 `hosts.c` 根据 `scsi_use_blk_mq` 和主机能力选择队列。本机 `SCSI_MQ_DEFAULT=n`，默认单队列 UFS 采用 `DEFAULT_IOSCHED="bfq"`。4.4 这里没有 MQ-Deadline。若启动参数覆盖 `scsi_mod.use_blk_mq`，需复核 `/sys/block/sd*/queue/scheduler` 的可用项，勿向不支持 BFQ 的队列强写。设备侧另负责 `iostats` 和 `add_random`，真机需确认实际承载 /data 的物理 LUN。

## BBR 和队列管理

网络回移取自 [YYQ97/kernel_for_sagit 的 4.4 BBR 聚合提交](https://github.com/YYQ97/kernel_for_sagit/commit/78746748c3112b72ac3bd4a60558a8c3a3a870ce)。原始作者、签署和评审记录按角色去重保存在 `UPSTREAM.tsv`。其中同一姓名对应两处邮箱的条目按上游原文保留。BBR 模块作者与双许可证仍在源码中。

- 本树适配包含 `tcp_rate`、`win_minmax`、ACK 送达与丢失采样、RACK、拥塞控制回调、TCP 诊断、时间戳及 pacing。保留前阶段 cgroup/BPF 接口和已有 tcp_inq 行为，未引入供体的额外 `SCM_TIMESTAMPING_OPT_STATS` 接口或无关的 CoDel 预取改动。
- 核对 `PixelOS-AOSP/android_system_bpf` 的 `seventeen` 分支 `include/vmlinux/5.10/arm64/vmlinux.h` 后，按 Android 通用 `TCP_INFO` 布局保留字节 7 的 `tcpi_delivery_rate_app_limited`。供体把该标记追加在旧厂商 `tcpi_count` 之后，导致后续统计字段整体错位。当前移除冲突的非标准文件引用计数，保持 `tcpi_rto`、`tcpi_rtt`、`tcpi_delivery_rate` 偏移分别为 8、68、160 字节。已检查代码中无单独读取该计数的调用方，依赖旧扩展的闭源组件仍有兼容风险，须实机验证。跟踪统计独立于 `sk_socket`，`INET_DIAG_MAX` 覆盖 BBRINFO 属性 16。
- `CONFIG_DEFAULT_TCP_CONG="bbr"`，并保留 CUBIC。`net/sched/sch_fq_codel.c` 在内建 qdisc 注册成功后调用 `qdisc_set_default`，失败保留旧默认值。`fq_codel` 不代替 pacing。BBR 请求 `SK_PACING_NEEDED`，在 `tcp_timer.c` 初始化每连接高精度定时器，`tcp_output.c` 执行软件限速，回调通过 TSQ tasklet 恢复发送。移除链表节点后先执行内存屏障，再允许其他 CPU 复用节点。tasklet 持 socket 锁检查归属，仅用户持锁时把待发送工作交给 release_cb。清理计时器时同步取消。若显式使用启用 pacing 的 `sch_fq` 则由该队列接管。
- 真机需核对 `net.ipv4.tcp_congestion_control`、`net.core.default_qdisc`、`tc qdisc show` 和实际连接拥塞算法。测试 Wi-Fi、移动网络、IPv4 / IPv6、丢包、切网、断连、挂起恢复与 CPU 唤醒成本。可将新连接和新队列的默认值回退为 `cubic` 和 `pfifo_fast`，已有连接和显式配置的接口需另行核查。整套源码回退使用配套 Phase 2 检查点。

## 可选编译试验

仅供基线点亮后的 WSL2 优化版。将该版本 Android LLVM 工具目录置于 `PATH` 首位，第三个参数指向 WSL2 原生 ext4 上的优化内核目录。`check` 只探测，`enable` 通过探测才应用，`disable` 不依赖编译器。操作只改变对应 Makefile，构建输出需要用一致的选项重新生成。

```sh
switch=patches/phase3-kernel/optional/switch.sh
kernel="$HOME/pixelos-17/kernel/xiaomi/msm8998"
"$switch" status thinlto "$kernel"
"$switch" check thinlto "$kernel" && "$switch" enable thinlto "$kernel"
"$switch" disable thinlto "$kernel"
"$switch" check mtune "$kernel" && "$switch" enable mtune "$kernel"
"$switch" disable mtune "$kernel"
```

- `mtune.patch` 单独测试 arm64 `-mtune=cortex-a73.cortex-a53`，Kbuild 还会用 `cc-option` 复查。当前 macOS 的 Apple Clang 拒绝此拼写，保持关闭。
- `thinlto.patch` 只处理内建、无导出符号的 `tcp_rate.o`、`tcp_recovery.o` 和 `tcp_bbr.o`。先用小型独立 C 输入检查 Clang、llvm-nm、ld.lld 能否生成并读取 bitcode，最后检查 `ld.lld -r --lto-O2 --thinlto-jobs=1` 的输出为 arm64 ELF。未启用全内核 LTO 或改变 `KERNEL_LTO := none`。
- 4.4 的 `CONFIG_THIN_ARCHIVES` 默认用 AR 合并对象，本补丁只对该组合改用 LLD。`CONFIG_MODVERSIONS` 下仅对该组三个 bitcode 用 llvm-nm 验证无 `__ksymtab`，一旦出现导出符号即停止，其余目标保留原有版本流程。该组合不支持 `FTRACE_MCOUNT_RECORD` 或 `TRIM_UNUSED_KSYMS`。本机没有 `ld.lld`，探测已拒绝。WSL2 仍需使用匹配版本的 LLVM，核验实际 Kbuild 命令、符号版本、镜像链接及启动。
