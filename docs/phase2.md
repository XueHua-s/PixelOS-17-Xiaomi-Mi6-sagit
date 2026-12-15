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

- fstab 在原有 `swapon_all` 入口初始化 3 GiB ZRAM。关闭 mmd 对 ZRAM 的重复管理。LZ4 为默认，ZSTD 可在启动时、初始化交换设备之前选用。容量指逻辑上限，实际压缩率和驻留内存取决于工作负载。
- 启动脚本确认 zram0 已出现在 `/proc/swaps` 后才将 swappiness、page-cluster 和 vfs_cache_pressure 分别设为 100、0 和 50。缺少交换设备时保留原值。
- 关闭内核旧 LMK，启用 PSI 和用户态 lmkd 的新策略。部分和完全停顿阈值分别为 70、700 毫秒，实效受系统运行时配置影响。补入 lmkd 所需的全局页面扫描统计，并保留原分区计数。
- SystemUI、system_server、预装应用默认采用 `speed-profile`，对应的 [Lineage 补丁](../patches/phase2-platform/0002-lineage-respect-systemui-profiles.patch) 由设备变量控制。平台对系统服务加载组件的例外仍适用。没有有效配置文件的应用可能回退到 verify，再按使用情况编译。
- 本阶段不移植 MGLRU。4.4 的回收、反向映射和 memcg 使用旧接口，移植范围横跨多处核心内存路径。先保留可单独验证的 PSI、ZRAM 和原有 LRU 路径。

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
