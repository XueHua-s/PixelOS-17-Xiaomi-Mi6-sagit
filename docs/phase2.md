# 小米 6 · 休眠与内存调优

本阶段从 `checkpoint-phase1-bringup` 建立 `seventeen-tuned`，检查点为 `checkpoint-phase2-power-mem`。仅供开发和复查。基线分支 `seventeen` 保持不变。

## 休眠与推送

- 保留 v1 freezer，增加 cgroup v2 的 `cgroup.freeze` 与 `cgroup.events` 冻结状态。原生 Cached Apps Freezer 默认开启，保留 Android 17 对 Binder、冻结节点和任务配置的支持探测。防抖为 5 秒，系统设置和 DeviceConfig 可以覆盖。
- 设备资源启用自动低功耗模式。正常静止、未充电的路径先等待 90 秒，再等待 105 秒。考虑两段 15 秒闹钟弹性及传感器、定位各 15 秒，默认预算为 195 至 255 秒。移动、闹钟、通话以及系统配置可以改变实际时间。更短的测试参数见设备树 `overlay/frameworks/base/core/res/res/values/config_device_idle.xml` 注释。
- 调优版的 [GMS 配置补丁](../patches/phase2-platform/0001-gms-limit-background-location.patch) 只移除 Play 服务的普通后台定位不限频豁免。保留紧急定位、FCM、数据节省模式和电源白名单。定位更新频率、地理围栏和高优先级推送需实测。仅在专用的调优版 Android 工作区应用整套补丁。
- 内核只精确匹配 `qcom_rx_wakelock`、`wlan_rx_wake`、`wlan_ctrl_wake`、`IPA_WS`、`netmgr_wl` 五个来源。掩码位按此顺序从 0 到 4，初始值为 31。过滤新申请的持锁，不释放现有锁。源码可确认 qcom_rx_wakelock 与 IPA_WS 的注册，另三项的实际命中要查设备计数。若出现断流、推送延迟或异常唤醒，先对照关闭过滤后的结果。可在测试内核命令行添加 `boeffla_wl_blocker.enabled=0`，或在已有权限的测试环境中查看 `/sys/module/boeffla_wl_blocker/parameters/` 下的 enabled、mask 和 blocked_sources。保留 SELinux 强制模式。

### 可选的 GMS 极限省电

只在调优版真机测试时使用。此选项移出 GMS 的系统 Doze 白名单，可能延迟通知与数据同步。命令只对小米 6 的 Android 17 设备生效，需要已授权的 ADB 和系统电源管理权限。可用 `-s SERIAL` 指定设备。用户单独添加的豁免会保留。先记下现有状态，只有需要测试时才切换。

```sh
python3 tools/gms_idle.py status
python3 tools/gms_idle.py extreme
python3 tools/gms_idle.py balanced
```

`balanced` 仅恢复原系统白名单中存在的 Play 服务。脚本会核验最终状态，不会重置其他应用的白名单。macOS 通过了模拟测试，未连接或更改手机。

## 6 GB 内存

- Phase 2 检查点在 `swapon_all` 入口初始化 3 GiB ZRAM。当前优化版的启动时机见下文。关闭 mmd 对 ZRAM 的重复管理。LZ4 为默认，ZSTD 可在启动时、初始化交换设备之前选用。容量指逻辑上限，实际压缩率和驻留内存取决于工作负载。
- 启动脚本确认 zram0 已出现在 `/proc/swaps` 后才将 swappiness、page-cluster 和 vfs_cache_pressure 分别设为 100、0 和 50。缺少交换设备时保留原值。
- 关闭内核旧 LMK，启用 PSI 和用户态 lmkd 的新策略。部分和完全停顿阈值分别为 70、700 毫秒，实效受系统运行时配置影响。补入 lmkd 所需的全局页面扫描统计，并保留原分区计数。
- SystemUI、system_server、预装应用默认采用 `speed-profile`，对应的 [Lineage 补丁](../patches/phase2-platform/0002-lineage-respect-systemui-profiles.patch) 由设备变量控制。平台对系统服务加载组件的例外仍适用。没有有效配置文件的应用可能回退到 verify，再按使用情况编译。
- 本阶段不移植 MGLRU。4.4 的回收、反向映射和 memcg 使用旧接口，移植范围横跨多处核心内存路径。先保留可单独验证的 PSI、ZRAM 和原有 LRU 路径。

## 设置里的内存扩展

从主控提交 [183a40f](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/183a40f961414aea593fd203334bfa78811879ea) 起，优化版通过[补丁 0101 至 0106](../patches/phase5-tuned/series)实现内存扩展。基线不含此开关。优化版的前台主用户可以在 **设置 → 系统 → 内存扩展** 修改选择，默认关闭，手动重启后生效。未授权的应用无法通过此开关访问交换文件。设置页分别显示保存的选择和实际启用状态。

| 重启时的条件 | 存储空间 | ZRAM 逻辑容量 |
| --- | ---: | ---: |
| 关闭或首次启动 | 不预留 | 3 GiB |
| 已开启且后端准备完成 | 预留 1 GiB | 4 GiB |
| 可用空间不足、加密验证或绑定失败 | 不启用写回 | 尝试保留 3 GiB |

手机仍有 6 GB 物理内存。容量表示交换区上限。扩展开启时，压缩效果差的页面可写到闪存，会增加读写，可能拖慢应用切换。开关和启动逻辑分别检查可用空间，要求预分配前至少有 5 GiB，预分配后保留至少 4 GiB。关闭后重启才会释放预留空间。开关不会触发重启、在线卸载交换区或改写分区表。

Android 17 提供 [mmd 管理方案](https://source.android.com/docs/core/perf/mmd)。本机继续由单一的 `swapon_all` 管理，`mmd.zram.enabled=false`。**开关关闭时也等到 `sys.boot_completed=1` 才创建 ZRAM**，以便读取已保存的选择并等待系统创建本次启动专用的加密目录。启动期间的内存压力需在优化版另测。重复收到开机完成事件时不会再次初始化已启用的交换设备。

- Settings 只可写入 `persist.sys.sagit.memory_expand` 的 0 或 1。仅 init 发布实际状态 `sys.sagit.memory_expand`，取值为 `off`、`active`、`low_space` 或 `error`。关闭时不创建文件或绑定 loop。
- 开启时验证 `/data/per_boot` 的类型、权限、F2FS、fscrypt v1 策略和当次启动密钥引用。独占新建文件后立即解除目录项，预分配后只使用空闲的自动解绑 loop。加密 F2FS 可能使用缓冲 I/O。遇到设置失败时保留默认配置，已绑定后启用交换失败时仅在内核允许重置的情况下回退一次。
- 内核把不可压缩页保留在 RAM，写回后重新读取比对，确认页面没有被替换才释放 RAM 副本。后续换入发生 I/O 或 CRC 错误时返回错误并停止新写回，无法恢复此前已释放的页面。状态 `active` 只说明开机时成功启用，不能保证后续 I/O 始终正常。首次试用前备份数据。

### 验收内存扩展

先做[宿主回归](../tools/memory-expansion/README.md)。基线实际进入桌面并通过 Wi-Fi、触控与声音验收后，才可构建优化版。在测试机按“默认关闭 → 开启并重启 → 关闭并重启”的顺序核对状态、逻辑容量和存储占用。另测低空间、重复启动、解锁、后台应用切换、温度和内存压力。权限受限的节点标为不可读，保留 SELinux 强制模式。

```sh
adb shell getprop sys.boot_completed
adb shell getprop ro.sagit.memory_expand.supported
adb shell getprop persist.sys.sagit.memory_expand
adb shell getprop sys.sagit.memory_expand
adb shell cat /proc/swaps
adb shell cat /sys/block/zram0/disksize /sys/block/zram0/backing_dev
adb shell cat /sys/block/zram0/bd_stat /sys/block/zram0/io_stat
adb shell df -k /data
```

在允许读取这些节点的诊断环境中，初次缺少持久属性等同于关闭。`bd_stat` 以 4 KiB 页计数，依次表示后端占用、读入和写出。仅看到预留空间无法证明发生过写回。检查换入换出的计数变化和 I/O 错误，并对照关闭时的同一组应用。

## 复查

从主仓执行 `python3 -B tools/prepare_refs.py` 和 `python3 -B tools/verify_tuned.py`。调优检查复用基线检查，并增加 [Android 17 接口与资源校验](../tools/framework-inputs.json)、补丁前后 GMS 权限差异、SystemUI 条件分支、ZRAM 与初始化顺序、冻结配置及唤醒源匹配。参考版本包括 [fs_mgr 解析](https://github.com/PixelOS-AOSP/android_system_fs_fs_mgr/blob/1f448cc962ac62b0a180b42bea38f030062b13f1/libfstab/fstab.cpp) 和 [Android 17 lmkd](https://android.googlesource.com/platform/system/memory/lmkd/+/c3601e823bd07c9c190f67e2f9bc7486e4978328/lmkd.cpp)。

本机核对 228 项实际内核设置，检查 125 个 ARM64 C 翻译单元并运行 24 项 Python 测试。四组 SELinux 预查各覆盖 99 条本地允许规则。10 份平台补丁已在 8 个项目的临时副本中完成预检、重复应用和撤销。冻结、唤醒过滤和内存统计还通过了隔离的宿主测试。

Windows 端先编译并验证基线。获得用户点亮确认后才能构建优化版。以下只读命令供后续调优版真机验收。补充检查长待机、解锁、杀进程、弱网重连、国内消息应用与 FCM 到达率。不能用强制进入 idle 的结果代替自然休眠测试。

```sh
adb shell cat /proc/swaps
adb shell cat /sys/block/zram0/comp_algorithm
adb shell cat /sys/block/zram0/mm_stat
adb shell cat /proc/sys/vm/swappiness /proc/sys/vm/page-cluster /proc/sys/vm/vfs_cache_pressure
adb shell cat /proc/pressure/memory
adb shell getprop init.svc.lmkd
adb shell dumpsys activity settings
adb shell dumpsys deviceidle
adb shell dumpsys batterystats
```
