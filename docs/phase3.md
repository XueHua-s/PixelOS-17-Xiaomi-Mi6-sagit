# 小米 6 · 显示、调度与温控

调优分支 `seventeen-tuned` 的第三个检查点为 `checkpoint-phase3-perf-thermal`。本阶段验证源代码、补丁和模拟输入。尚未在 WSL2 构建系统，也没有小米 6 的启动、温度、功耗和帧时间数据。

## 硬件边界

**95–100°C 硬件断电点尚未证实。** 内核原有两个 TSENS 控制器均声明了 `tsens-critical` 中断。设备树的 `qcom,hotplug-temp` 为 105，`qcom,therm-reset-temp` 为 115。后者由 `msm_thermal.c` 读取并在软件复位逻辑中使用。这些参数不能证明实际芯片与固件的独立断电阈值。保留 TSENS、原有中断、热保护、BCL、电池和厂商热管理。复查脚本比对受保护目录和文件的内容摘要。不得通过人为升温、改写 trip、屏蔽传感器或关闭热服务来测试关机点。

[Android 热缓解接口](https://source.android.com/docs/core/power/thermal-mitigation)要求向框架报告限频状态。当前设备树中可确认的是厂商热管理服务，尚未确认整包存在能上报新增限频的 Thermal HAL。真机须核对 VINTF、`dumpsys thermalservice`、传感器名称和读数比例。即使有系统温控报告，仍需厂商或板级资料确认具体硬件保护值。在确认前不应放宽厂商限制或作高负载稳定性结论。

### 双档用户态策略

- 保留 OEM 的 `/vendor/etc/thermal-engine.conf`、两份不透明的 `thermal-engine-8998*.conf` 与 `vendor.thermal-engine -T` 启动路径。为避免覆盖原厂文件，附加服务 `vendor.sagit-thermal` 独立读取 `/vendor/etc/sagit/{daily,game}/thermal-engine.conf`。这两份文本由附加服务解析，不能替换原厂二进制配置。
- 取 8 个 CPU 和 2 个 GPU TSENS 读数的最高值，按此型号驱动的十分之一摄氏度单位比较。日常在 75 和 80°C、游戏在 80 和 85°C 分别请求大核最高 1,804,800 和 1,497,600 kHz。解除限频有 5°C 滞回。只限制大核，不改 GPU 电压、充电电流或系统复位值。原有更低上限仍然有效。
- 内核将请求向下取到受支持的频点，用 `min` 与当前上限合并。写零仅撤销本服务的附加限制。读数缺失、传感器身份变化或明显越界时请求较低上限并重试。配置异常时禁用游戏档。游戏授权使用随启动计时的截止时间，最长 30 秒，过期自动回到日常。没有唤醒锁或唤醒闹钟。
- 去掉切换调速器时暂时停用 core_control 的写入、强制上线所有核心的操作以及关机充电的静态锁核锁频。移除关机充电时手工从轮询切到中断的命令，原命令并未关闭硬件 TSENS。继续由厂商和内核处理热插拔与电池保护。保留原有低功耗状态选择。

## GPU 与显示

Phase 3 标签与纯净基线沿用设备清单指定的 dumpling QKQ1.191014.012 图形栈。R8 签名包中 40 项原始文件哈希均匹配。Phase 5 优化版另加 0109 和 0110，选择同为 MSM8998 的 Pixel 2 双架构 Adreno V490 与 Vulkan 1.1.128。见[来源、测试与撤回步骤](../tools/gpu/README.md)。真机离屏检查通过，系统合成与游戏表现待整包实测。

- 保留原始 v1 的 650 MHz、v2 和 v2.1 的 710 MHz 上限。时钟驱动和 CPR 表缺少安全的 767 MHz 工作点，未提供超频入口。
- Adreno Idler 在持续低忙碌度时请求最低活动档。延续 KGSL 的电源和热限制，检查安全世界的返回状态并约束调频步数。需在实机比较低负载功耗、滑动和游戏帧时间。
- 两种 60 Hz 面板采用相位偏移。正常应用与 SurfaceFlinger 分别为 2 和 6 ms，early 为 1.5 和 1.5 ms，early GL 为 2 和 3 ms。保持 SkiaGL 和应用侧 Vulkan 路径。参考 [PhaseOffsets 实现](https://github.com/PixelOS-AOSP/android_frameworks_native/blob/3e11c2b9ced2443c1a3cfd9d839a6449318e85e6/services/surfaceflinger/Scheduler/VsyncConfiguration.cpp)。

## 调度、网络和日志

| 项目 | 默认配置与复核重点 |
| --- | --- |
| CPU | schedutil、PELT、HMP，关闭 WALT。4.4 的任务结构、调度类和 cgroup 接口缺少完整 Uclamp 支持。cpuset 限制后台使用小核。无能耗模型时，优化版追加 [0111](../DELIVERY_REPORT.md#调度生效检查)，对本地运行的 top-app 任务提供有限的利用率补偿。正常开机触摸加速 60 ms，目标小核 1,248,000 kHz。 |
| UFS | `/data` 沿用 F2FS。保留单队列 SCSI，内核默认 BFQ，启动脚本对 sda 和 sde 设置 BFQ、关闭 iostats 和 add_random。须确认实际数据盘及运行中的队列。 |
| TCP | 默认 BBR，保留 CUBIC。使用发送节奏控制、交付速率采样和 fq_codel。真机须核查具体接口队列及 Wi-Fi 和移动网络的吞吐、时延、重传与休眠表现。 |
| 日志 | [logd 补丁](../patches/phase3-platform/0001-logd-limit-debug-per-app.patch)限制普通应用 UID 的 MAIN 缓冲区 VERBOSE 和 DEBUG 消息。每秒 120 条，最多积累两秒额度，按用户区分，最多记录 512 个 UID。超出预算的低等级消息将丢失。移除 `ro.logd.debug_rate` 或在构建时设为零可关闭。 |
| 可选编译参数 | 见[内核记录](../patches/phase3-kernel/README.md)。默认不启用 ThinLTO 或组合架构调优。本机 Clang 不接受 `-mtune=cortex-a73.cortex-a53`，必须保留编译器探测。 |

## 验证方式

在主仓执行 `python3 -B tools/prepare_refs.py` 及 `python3 -B tools/verify_tuned.py`。后者会在临时目录回放调度器和交换设备脚本，运行温控、日志与基线测试。此处没有连接手机。

仅在 Windows 完成基线实机确认和后续调优版安装后，使用已授权的 ADB 采集以下只读信息。脚本支持 `-s SERIAL`，不要求 root。缺失值或读取被拒应保留为未核实，不要关闭 SELinux。结果中的 `cutoff_verified` 始终为 false。

```sh
python3 tools/probe_sagit.py > sagit-snapshot.json
adb shell dumpsys thermalservice
adb shell dumpsys SurfaceFlinger
adb shell cat /proc/pressure/memory
adb shell getprop init.svc.vendor.sagit-thermal
adb shell logcat -d -s SagitThermal
```

静态复核覆盖 252 项实际 Kconfig 设置、175 个 ARM64 C 翻译单元、三套最终设备树和 28 项 Python 测试。四组 SELinux 预查各涉及 108 条本地授权。11 份平台补丁在 9 个项目的临时副本中完成预检、重复应用和撤销。内核可选项已检查单独和组合应用、回退。检查发现并修复了输入参数越界、TSQ 发送移交竞态及 TCP_INFO 布局偏移。采用标准 TCP_INFO 布局后不再返回旧厂商私有的 tcpi_count，依赖它的闭源客户端需要真机回归。原有 Kconfig、宿主链接器、CPU 掩码和设备树地址警告见内核记录。
