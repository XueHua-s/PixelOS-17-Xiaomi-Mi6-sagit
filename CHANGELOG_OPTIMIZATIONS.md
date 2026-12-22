# PixelOS 17 · 小米 6 优化记录

设备为 sagit，MSM8998、Adreno 540、6 GB RAM。macOS 检查覆盖源代码与宿主模拟。2026-12-17 至 2026-12-22 在 WSL2 陆续完成 R8 验收、优化版 `v17.0.1 (1797490666)`、`v17.0.2 (1797508722)`、`v17.0.3 (1797579833)`、`v17.0.4 (1797686751)`、`v17.0.5 (1797776073)`、`v17.0.6 (1797878565)` 以及最新蓝牙耳机弹窗双路扫描与协议升级版 [`v17.0.7 (1797941963)`](DELIVERY_REPORT.md#优化版-v17071797941963) 构建签名。`v17.0.7` 已在小米 6 真机通过免电脑内置「系统更新」全自动保留数据升级（含 F2FS `uncrypt`、常驻 Recovery 验签刷入与首次开机自动同步 Recovery）并完成 AirPods 4 纯 BLE 开盖实时弹窗验收。不同阶段应整套取用同名标签，并使用同一批 Phase 5 兼容修复。

| 检查点 | 分支 | 新增内容 |
| --- | --- | --- |
| [初始化](docs/phase0.md) | seventeen | 确认四仓、远端、浅克隆、大小写敏感卷和磁盘上限 |
| [checkpoint-phase1-bringup](docs/phase1.md) | seventeen | PixelOS 17 产品、静态分区与 GMS 精简、4.4 和平台兼容 |
| [checkpoint-phase2-power-mem](docs/phase2.md) | seventeen-tuned | Freezer、Doze、唤醒源、ZRAM、LMKD、ART |
| [checkpoint-phase3-perf-thermal](docs/phase3.md) | seventeen-tuned | GPU、分档温控、调度、UFS、网络与图形 |
| checkpoint-phase4-gamemode | seventeen-tuned | 原生游戏模式、限时加载、内存回收、自动恢复、WSL2 工具 |

## 点亮基线

- 对接 PixelOS 的 `seventeen`、Android `android-17.0.0_r1`、`vendor/custom`、`vendor/lineage` 和 `vendor/pixel/gms`。两套设备树对接小米、ANT+、旧版 Qualcomm 显示、音频与媒体工程。保留相机、通话、指纹、Keymaster、ION、gralloc、厂商 EGL 与 Vulkan HAL。合成路径采用 threaded SkiaGL。
- 非 A/B 固定分区沿用 5 GiB system、832 MiB cust 作为 vendor、64 MiB boot 和 recovery。启用压缩 APEX，去掉预装的 Maps、Photos、Gmail，不启用 AICore、人脸解锁和 Quick Tap，保留 Play、SetupWizard 和 Pixel Launcher。构建脚本检查真实展开尺寸，任一超限停止。
- 内核 4.4.302 补齐 PSI、Binder/BinderFS、cgroup、BPF、F2FS 等接口。平台加载器保留内核版本识别和能力边界。FCM 5、OTA 内核与固件检查继续生效。缺失的 BPF 能力及影响见基线说明。保留 SELinux enforcing。
- userdata 改为 F2FS、fscrypt v1 软件 AES-256-XTS/CTS。旧 ext4/ICE 数据需要先备份、验证，再由用户在 recovery 明确格式化。不会自动转换、重分区或清空数据。

### WSL2 编译发现的兼容问题

兼容修复由[独立补丁清单](patches/phase5-bringup/series)按工程提交匹配。原始 Phase 1 与 Phase 4 标签保持不变。

- 相机依赖历史 `android.frameworks.displayservice@1.0`。恢复哈希匹配的 HIDL 客户端定义和登记，保留相机 HAL。
- 息屏显示设置改用 Android 17 现有本地化资源，总开关与系统设置同步。写入失败时保持原状态。
- 设备自有的 FCM 5 清单将红外和内存统计改为实际的 AIDL v1 实例，移除系统已无定义且设备未声明的 6 组 HIDL 条目。保留 4.4.302 内核检查。
- 旧式启动镜像与 OTA 需要相同的设备节点和权限。打包时按原始列表补入 `dev/console`、`dev/kmsg`、`dev/null` 和 `dev/urandom`。签名前核对完整启动镜像，签名后核对内核、设备树、解压的 ramdisk 和卡刷包内的启动镜像。
- 宿主编译使用 Go 内存软限制，按名称排序构建环境变量，避免参数顺序反复变化导致重复分析。两项改动都只影响编译主机。
- 供电事件过滤器改用 4.4 可验证的无环指令，保留强制加载要求。电源服务按 sagit 两款 60 Hz 面板读取固定刷新率，移除只在其他显示栈中提供的 AIDL 客户端依赖。

### R6 之后的共同修复

主控 fce2ea9 在两条补丁链启用 0014 和 0015。两条内核链均已验证可应用并逆序撤销。运行 `python3 -B tools/verify_tuned.py` 会同时检查 ae412bd1 和 dc94467e。

- 0014 修复 workingset 影子条目标志。每版通过 3,600 次往返和 7,200 次 refault。
- 0015 对应内核 11ffcb95。十秒窗口中，前窗增长一秒、本窗经过一秒且无新增压力时，旧代码算出 41,006,540 ns，正确值为 900,000,000 ns。分段计算同时避免 32 位截断和 64 位乘积溢出。每版通过 14,210 个主机用例。D1 仅包含 0014 和临时诊断，仍观察到 Android 循环。R7 Recovery 中已读取内存 PSI，尚未在真机用受控时间序列测量窗口精度。
- 0016 限定 ANT 启停接收器的导出范围，避免在开机广播后创建服务时触发系统进程异常。R6 与修复版 APK 的调用参数已做正反对照。
- 0017 在构建时从 PixelOS 自带的 GMS APEX 提取未改签的 Play 服务，适配不支持 EROFS 的 4.4 内核。原版 APK 与容器均锁定哈希。保留已有动态模块和 Google 权限配置。该模块不走 APEX 更新通道，尚待验证应用更新。

- 0018 补齐 memfd 的 F_SEAL_FUTURE_WRITE。Android 17 传递超过 12 KiB 的位图时需要该标志。保留原有共享映射和私有写时复制，拒绝后续写入、打洞、共享写映射和只读映射提权。两条内核补丁链均已回放。

2026-12-17 [R7 签名基线](DELIVERY_REPORT.md#r7-签名与校验) 已包含 0014 至 0017。两次进入 Android 且触发大量回收，未再看到 R6 内核断言与 ANT 故障。Google 应用和 YouTube 出现同一位图异常。加上 0018 后[临时启动 R8 内核](DELIVERY_REPORT.md#位图故障与临时引导)，同机位图往返从 4/10 提升至 10/10，ARM64 映射测试通过。正式安装 R8 后两次复测结果相同。

## 睡眠、内存与图形

- 2026-12-17 增加[设置 → 系统 → 内存扩展](docs/phase2.md#设置里的内存扩展)，仅优化版，默认关闭，重启生效。预留 1 GiB 当次启动加密的存储空间，ZRAM 逻辑上限由 3 调整到 4 GiB。要求至少 5 GiB 空闲，关闭后重启释放。两种设置都在开机完成后初始化 ZRAM。读写速度、耗电、闪存写入量与压力稳定性待测。
- 保留 v1 freezer，加入 v2 冻结、状态和迁移支持。Cached Apps Freezer 默认启用，防抖 5 秒。静止未充电的深度休眠预算为 195–255 秒，保留运动、定位、通话等例外。极限档见资源注释。 优化版锁屏状态实测 `use_freezer=true`，防抖为 5,000 ms，采到 11 个冻结应用。
- 精确过滤五类网络唤醒源。保留 GMS 推送与数据白名单，恢复普通后台定位限速。可用 `tools/gms_idle.py` 在获授权的设备测试移除和恢复 Doze 豁免。极限设置可能延迟推送。实际命中数和消息到达率须实测。
- 3 GiB 逻辑 ZRAM，默认 LZ4，可选 ZSTD。交换激活后设置 swappiness=100、page-cluster=0、vfs_cache_pressure=50。用户态 lmkd 使用 PSI，禁用旧 LMK。ART 默认 speed-profile。因内核回收和 memcg 差异，暂不引入 MGLRU。
- 基线 40 项图形文件在 WSL2 按原清单校验。优化版的 [0109 和 0110](tools/gpu/README.md) 选用 Pixel 2 的 Adreno V490，将 Vulkan 从 1.1.87 升至 1.1.128，并补齐 32 位 Vulkan。保留显示合成、OpenCL、C2D 和固件。优化版系统已实测加载，32 位与 64 位 vendor 库均完成 GLES 着色及 Vulkan 读回测试，尚无整机帧率或功耗数据。
- [0113](patches/phase5-tuned/0113-nativewindow-version-vendor-stubs.patch) 让优化版 LLNDK 接口库保留原有版本表，满足两个架构的 5 个 AHardwareBuffer 版本依赖。导出名称集合保持不变。见[Vulkan 链接复核](DELIVERY_REPORT.md#vulkan-链接复核)。
- GPU 采用原厂 v1 650 MHz、v2/v2.1 710 MHz 上限，Adreno Idler 处理持续低负载。KGSL 检查电源档位、索引和节流分支。没有额外超频档。
- 保留硬件、厂商温控和 BCL。附加用户态限制日常 75/80°C，游戏 80/85°C，降温滞回 5°C。只在原有大核上限内收紧，移除关机充电静态锁核。硬件断电阈值待厂商资料核实。
- schedutil + PELT、cpuset、schedtune。4.4 的 HMP 调度核心与现代 Uclamp 差异较大，沿用组策略。小核输入加速 60 ms。UFS 单队列 BFQ，关闭 iostats 与 add_random。网络默认 BBR 与 fq_codel，支持发送节奏控制。60 Hz 早期 GL 应用/SF 相位为 2/3 ms。logd 限制应用 MAIN 详细和调试消息。两项独立编译试验默认关闭，见[选项和回退](patches/phase3-kernel/README.md)。

## 原生游戏模式

在“设置 → 系统 → 游戏模式”为当前用户可启动且标为游戏的包选择模式。入口使用 Android GameManager 系统 API。选项通过原生用户设置保存。框架只在屏幕交互、设备已解锁且单一前台游戏身份明确时发出授权。每 10 秒续期，最长 30 秒。共享 UID 归属不明、分屏出现其他前台应用、切换用户或离开游戏时停止附加策略。游戏 UI 不需要联网或共享系统 UID。

| 能力 | 省电 | 均衡 | 性能 |
| --- | ---: | ---: | ---: |
| top-app 调度提升 | 6% | 12% | 22% |
| 后台调度调整 | −40% | −35% | −55% |
| 加载提升 | 15% | 30% | 45% |
| 加载窗口 | 1 s | 2.5 s | 4 s |
| UFS 预读 | 256 KiB | 256 KiB | 512 KiB |
| 温控 | 日常 | 游戏 | 游戏 |
| Adreno Idler | 保留 | 暂停 | 暂停 |
| Wi-Fi 低延迟请求 | 关闭 | 开启 | 开启 |
| 渲染线程 | 原值 | 原值 | 合格的常规渲染线程 nice 值降低 1 |

- 通过 [Power HAL 补丁](patches/phase4-platform/0001-power-advertise-device-game-modes.patch)、设备静态扩展与 `/vendor/etc/powerhint.json` 处理 GAME 和 GAME_LOADING。新加载请求之间至少间隔 15 秒。两簇已在线 CPU 的最小频率请求服从更严格的限频，无强制上线。独立内核超时可撤销投票。预读回到 128 KiB。
- top-app 可用 0–7，后台组、system-background 和 restricted 与小核掩码取交集。GMS 在这些组内时随组限制，前台、导航和通话等不强迁。共享小核时钟无法给单一后台任务硬锁低频。用户态保留原始值和过渡状态，退出时尊重其他控制者的后续更改。
- 可选免打扰默认关闭。开启后抑制普通应用提示音、振动与悬浮横幅，保留来电、闹钟、系统、紧急、全屏与前台服务类通知。保持用户原有全局勿扰设置。Wi-Fi 低延迟由系统请求并归因给游戏 UID，实际效果受驱动与系统策略影响。
- 识别后台 dexopt、Play 服务和商店的部分更新维护 Job。保留前台服务及更高偏好、用户发起和加急任务。组件名混淆或由其他调度器启动的更新可能不受此规则影响。退出后由原调度器重新评估，不停用 Play 服务或推送通道。

### 优化版 v17.0.7（1797941963）：多品牌蓝牙耳机弹窗架构修复、WCN3990 PASSIVE/ACTIVE 双路扫描与 Apple AAP L2CAP 电量读取

控制仓 [f78b713](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f78b7138ca45f786246d5a79ac100c26af00f5f3) 在 `v17.0.6 (1797878565)` 基础上新增 4 份优化补丁（`0148`–`0151`，合计 **69 份 Phase 5 补丁**：18 份公共 + 51 份优化，`series_sha256` 为 `2ac91b014ed145d8af77cc1c0e6860eaf598a8590eee59d89079768c397da354`）：

1. **多品牌蓝牙耳机弹窗协议、防抖与生命周期重构（`0148`）**：
   - 新增标准 `BleAdRecordWalker` 解析全量 AD 字段（修正多品牌厂商段与服务数据段截取边界），拆分 `EarbudsBondResolver` 与 `EarbudsConnectionMatcher` 精确关联已配对设备名与 A2DP/HFP 连接态。
   - 修复弹窗按钮 CTA 状态、防抖状态机（`PopupDebounceTracker`）、可见窗口原位刷新与生命周期清理，覆盖 Apple / Samsung / Google Fast Pair / Xiaomi / 常见国产品牌协议，配套 Java 17 宿主协议与生命周期单元测试集（`tools/earbuds_host_tests.py` / `tools/earbuds_lifecycle_tests.py`）。
2. **版本标识推进至 `v17.0.7`（`0149`）**：
   - 将 `lineage_sagit.mk` 中 `CUSTOM_PLATFORM_VERSION` 递增至 `17.0.7`（保持 `ro.build.date.utc` 单调递增作为机器 OTA 比较基准），关于手机与系统更新界面统一展示 `v17.0.7 (1797941963)`。
3. **WCN3990 `PASSIVE`/`ACTIVE` 双路 5 槽扫描与 Apple AAP L2CAP 精确电量读取（`0150` + `0151`）**：
   - 针对小米 6 WCN3990 芯片在 `SCAN_TYPE_ACTIVE` 下对 AirPods 4 不可连接 Continuity `0x07` 广播产生高丢包的实机根因，在 `EarbudsBleScanner` 拆分为 **Callback A（`SCAN_TYPE_PASSIVE`，4 条硬件 APCF 过滤：Apple `0x004C/[0x07]`、Fast Pair `0xFE2C`、Mi Pair `0xFD2D`、Xiaomi `0x038F`）** 与 **Callback B（`SCAN_TYPE_ACTIVE`，1 条硬件 APCF 过滤：Samsung `0x0075`）** 并发运行，总计严守 5 槽硬件过滤预算（`PHY_LE_1M`、`LEGACY=false`、非 `ALL_PASS`、`ScreenOff=0`），真机实测 `PASSIVE` 扫描达到 `171/171 (100.0%)` 广播直通，AirPods 4 开盖 57 ms 即刻弹出电量卡片。
   - 新增 `AppleAapBatteryClient` + `AppleAapPacketParser` 在经典蓝牙连接 Apple 耳机后异步查询 AAP L2CAP（PSM `0x1001`）1% 精度 L/R/Case 电量与充电状态（带 `450 ms` 预展示宽限窗、连接前硬件 watchdog 超时与 `finally` 确定性关口）；`0151` 通过反射调用 `BluetoothDevice.createL2capSocket` / `createInsecureL2capSocket` 适配 Android 17 `com.android.bt` Mainline 模块编译桩（利用平台签名特权应用 `hiddenApiEnforcementPolicy=0` 与 `usesNonSdkApi=true`，无需改动 APEX 或 SEPolicy）。

### 优化版 v17.0.6（1797878565）：侧滑返回手势、PMI8998 游戏旁路反充根治、AirPods 4 BLE 弹窗与双层版本号

控制仓 [91f0395](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/91f039509d87e730d963286b3cd4836c643feede) 在 `v17.0.5 (1797776073)` 基础上新增 7 份专项优化补丁（`0141`–`0147`，合计 **65 份 Phase 5 补丁**：18 份公共 + 47 份优化，`series_sha256` 为 `1eaa65d7673b1c7267b4275a90da07b3ca9f4d43c8052311a16bcf3884cd962b`）：

1. **全面屏侧滑返回手势修复与性能浮窗防冲突（`0141`）**：
   - 在 `device/xiaomi/sagit` 覆盖层开启 `config_showNavigationBar=true`，令 Android 17 `DisplayPolicy` 与 `NavigationBarControllerImpl` 正常挂接 `EdgeBackGestureHandler` 与 `[Gesture Monitor] edge-swipe`，同时完整保留硬件电容键布局（`synaptics_dsx.kl` / `uinput-goodix.kl`）。
   - 为 `PerfOverlayService` 性能浮窗注册 `setSystemGestureExclusionRects`，拖动默认左上角浮窗时不与 30 dp 边缘返回手势冲突。
2. **游戏模式旁路供电拔线卡充电状态与退游自动恢复彻底根治（`0142` / `0143`）**：
   - **内核层（`0142` `qpnp-smb2` / `smb-lib`）**：引入独立 `chg->bb_lock`（无环锁序 `chg->lock -> bb_lock -> votable_lock`）串行化 Qualcomm 750 ms 瞬态 `BOOST_BACK_VOTER`（`mod_delayed_work` + 5 s 抗抖冷却）；在 AICL 跌至 `<= 25 mA` 且充电禁用/电池放电、Type-C CC 断开但 VBUS 仍高且 `chg_disable_votable > 0`、`SWITCH_POWER_OK` 风暴或 `USER_VOTER 0->1` 恢复时主动打断 PMI8998 反向升压锁存或重跑 AICL；补齐正常 `smblib_usb_plugin_locked()` 与 `hard_reset` 两条拔线路径的 `batt_psy` 通知，并仅在 `USER_VOTER` 实际变化时发 uevent；绝不使用 `input_suspend`、完整保留 `THERMAL_DAEMON_VOTER`。
   - **守护进程层（`0143` `sagit-thermal`）**：以 `sagit::charging::syncChargingEnabled()` 替代纯内存缓存，常态读回 `/sys/class/power_supply/battery/charging_enabled` 及时自愈外部状态漂移；温控 7 级断充时按 `USER_VOTER` 状态跳变写入避免 1 Hz 重试风暴，降至 6 级以下自动恢复读回校验；配套完整 C++ UBSan 宿主回归测试。
3. **AirPods 4 开盖弹窗与 WCN3990 BLE 扫描深度适配（`0144`）**：
   - `AppleAirPodsParser` 要求明文前缀 `0x01`（拦截 AirPods 4 非明文 `0x07` 帧）、将电量 `11..14` 钳位至 100%、按 `0x40`/`0x04`/入耳掩码 `0x0A` 精确门控开盖态（根除双耳佩戴携带缓存盒电量的误弹）、放行可信唤醒帧并区分提示文案、新增 AirPods Pro 3 / AirPods 5 / Beats Solo 4 / Powerbeats Pro 2 / Beats Solo Buds 机型表。
   - 针对小米 6 WCN3990（实测 `le_local_supported_features=0x05ff` 不支持 LE Coded PHY、`max_filter=16` 扣除预留与 GMS 后仅余 7 槽）：切至 `SCAN_MODE_BALANCED`（25% 占空比）、显式固定 `BluetoothDevice.PHY_LE_1M`、将默认硬件 APCF 过滤收紧至 **5 条**（稳居硬件卸载区，经典蓝牙连接卡继续覆盖全部国产品牌）、8 分钟静默刷新规避 Android 17 10 分钟扫描降级、灵敏度校准为 `-66 / -80 / -88 dBm`（自动迁移旧配置）、开盖→合盖首次边沿锁存 1.5 s 防抖。
4. **双层版本管理、本地时区与发布时钟偏移门控（`0145` / `0146` / `0147` + 宿主脚本）**：
   - `0145` + `0146` 允许设备树将 `CUSTOM_PLATFORM_VERSION` 设为 `17.0.6`（保持 `net.pixelos.version=seventeen` 与 10 位 `ro.build.date.utc` 底层兼容不变）；`0147` 在系统更新页统一展示 `v17.0.6 (1797878565)` 并改用本机时区格式化构建日期（保留安全补丁日历日期为 UTC）。
   - `scripts/wsl_release.py`、`scripts/check_upgrade.py` 与 `scripts/update_ota_feed.py` 强制校验 `post-timestamp` 10 位格式、与 `post-build-incremental` 一致及 `<= now + 300s` 防未来时钟偏移门控，并补全 127 项 Python 单元测试。

### 优化版 v17.0.5（1797776073）：GitHub 在线自动 OTA、游戏音频修复、极客套件、多生态耳机弹窗、双摄相机与冻结后台回收

控制仓 [4d66153](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4d661535530404e2aabd6ec2a9abd83c9bfa0fdd) 在 `1797686751` 基础上新增 16 份优化补丁并完善内存默认策略（合计 **58 份 Phase 5 补丁**：18 份公共 + 40 份优化，`series_sha256` 为 `c68e2128337999662a9bdeb9cd94e58a475a6788584cdb69860890efe808b6d0`）：

1. **GitHub 在线自动 OTA 更新与常驻 Recovery 同步（`0125` / `0126` / `0127`）**：
   - `0125` 启用 `Updater`（`net.pixelos.ota`）及 `sagit` 产品级 RRO，指向本仓 `ota/sagit.json` 与 `ota/changelog.md`。
   - `0126` 补全简体中文界面、修复 Full-Treble 下 `vendor_configs_file` 同步 Recovery 开关、修复 `ChangelogRepository` Okio EOF、强化双校验（SHA-256 + 整包 RSA）与多跳 HTTPS-only 重定向/截断保护，并补齐 F2FS `fsync` + 进度/取消可控的 `.uncrypt` 拷贝；`0127` 为 `net.pixelos.build_type` 增加 `custom_version_prop` SELinux 标签。
   - 配套确定性脚本 `scripts/update_ota_feed.py`、`tests/test_ota_feed.py` 与 `tools/check_updater.py`。
2. **彻底修复游戏二次启动无声（`0138`）**：
   - 禁用 MSM8998 4.4 内核上异常的 AAudio MMAP 通路（`aaudio.mmap_policy=1`、`aaudio.mmap_exclusive_policy=1`、`aaudio.hw_burst_min_usec=2000`），移除 `audio_policy_configuration.xml` 中 `mmap_no_irq_out` / `mmap_no_irq_in` mixPorts 与路由，令游戏音频稳定回落至 FastMixer AudioTrack（MultiMedia5），彻底修复《QQ 飞车》等游戏二次启动静默问题。
3. **充电保护、真旁路供电与硬件遥测（`0134`）**：
   - 在 `sagit-thermal` 扩展电池充电上限（`75% / 80% / 85% / 90%` 带 5% 迟滞防微充）、手动真旁路供电（≤15% 自动恢复防关机）与游戏自动旁路供电（≤25% 自动恢复），保留底层电池/`xo_therm` 温控与 PMIC 安全底线，并暴露只读电压/电流/温度/功率与频率遥测接口。
4. **硬件屏幕色彩与夜间极暗护眼（`0137` / `0139`）**：
   - `0139` 修复 `LiveDisplayService` 在检查 `MANAGE_LIVEDISPLAY` 权限后未调用 `Binder.clearCallingIdentity()` 导致跨进程调用报 `SecurityException`（`Package android does not belong to ...`）的缺陷。
   - 在「设置 → 显示 → 屏幕色彩与护眼」提供一键预设（`原厂标准` / `鲜艳通透` / `护眼暖色` / `夜间极暗`）、硬件 RGB 三原色（50%–100%）、HSIC 饱和度/对比度及重启保留的 Extra-Dim 夜间极暗护眼。
5. **极客面板磁贴、单行内存悬浮窗与 UI 打磨（`0137`）**：
   - 在 `SagitGameMode` 集成「极客面板」快捷设置磁贴（支持设置页通过 `StatusBarManager.requestAddTileService()` 一键添加）、无空白标题栏的快捷控制面板（一键开关悬浮窗、真旁路供电、色彩预设与四大入口直达）与免 Root `PerfOverlayService` 性能浮窗（单行紧凑显示 `FPS | 温度 | 功耗 | CPU/GPU 频率 | 内存 X.XG/5.6G (压缩Y.YG)`，零换行）。
   - 为游戏模式、充电保护与屏幕色彩配置独立 `taskAffinity`，统一浅色模式深色状态栏图标与 4 列自动缩放遥测排版。
6. **多生态蓝牙耳机弹窗（`0140`）**：
   - 新增特权应用 `SagitEarbudsPopup`（入口「设置 → 已连接的设备 → 蓝牙耳机弹窗」），预授 `BLUETOOTH_SCAN` / `BLUETOOTH_CONNECT` / `POST_NOTIFICATIONS` 及悬浮窗权限；支持苹果 AirPods/Beats、三星 Galaxy Buds、谷歌 Fast Pair / Pixel Buds 及国产老款/公开广播耳机尝试解析，内置四生态弹窗实时预览；息屏立即停止 BLE 扫描，零待机耗电。
7. **游戏模式全面增强（`0128` / `0129` / `0137`）**：
   - 识别旧版 `android:isGame` 与主流国产/渠道游戏（腾讯 `tmgp`、网易、米哈游、库洛、鹰角等，排除伴侣/商店/社交应用）；支持手动添加最多 64 个自定义已安装应用及按应用设置渲染分辨率缩放（`1.0x / 0.9x / 0.8x / 0.7x`）。
8. **高清双摄相机、谷歌相册与单包原生瘦身（`0130` / `0131` / `0132` / `0133`）**：
   - 替换老旧 `Camera2` / `Gallery2`，预装 LineageOS **Aperture**（默认最高画质与 1x/2x 双摄优化）及 **Google 相册（Photos）**，并补强 MSM8998 Camera ISP 画质参数（`0132`）；精简预装重型动态壁纸（`0130`），令原生签名 ZIP 自然降至 `2,035,804,556` 字节（`1.8960 GiB`，低于 GitHub 2 GiB 上限 `106.51 MiB`，无需再做 Brotli 二次重压）。
9. **统一 2G+2G 默认内存扩展与冻结后台主动压缩（`0103` / `0104` / `0106` / `0135` / `0136`）**：
   - 将全内存规格默认值统一为 **2 GB ZRAM + 2 GB 加密闪存扩展**，并将纯 ZRAM `swappiness` 下调至 `35`（用户仍可自由调档或全关）；新增 `0135`/`0136`，在 Cached Apps Freezer 冻结后台应用时由框架协同 `lmkd` 主动将闲置匿名页压入 ZRAM，释放更多前台可用 RAM。
10. **实机验收**：在 6 GB 小米 6 完成免电脑内置更新器升级 + Recovery 自动同步与 **10/10 全项真机闭环验收**，全程 0 崩溃、0 新增 AVC denial，详见[交付报告 · 优化版 1797776073](DELIVERY_REPORT.md#优化版-1797776073)。

### 优化版 1797686751：修复个人热点一开即关 + 按 RAM 分档默认内存扩展

控制仓 [93be1e0](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/93be1e001d10aa2dc4f621f5eced98b9d8d85a46) 在 `1797579833` 四大模块基础上新增两份内核补丁并更新内存扩展默认策略（合计 42 份 Phase 5 补丁：18 份公共 + 24 份优化，`series_sha256` 为 `a66ce3ff91a728eb204418566968824a179cf093e665d12d137b7c6016af1c90`）：

1. **彻底修复 Wi-Fi 个人热点一开即关（`0123` + `0124`）**：
   - **根因 1（`dnsmasq` 启动即死）**：Android 17 `Tethering` 调用 Bionic `posix_spawn(..., POSIX_SPAWN_CLOEXEC_DEFAULT)` 启动 `/system/bin/dnsmasq` 时依赖 Linux 5.9 的 `close_range(2)`（系统调用号 `436`）。Linux 4.4.302 缺失该调用返回 `-ENOSYS`，导致子进程在 `execve` 前以 `127` 退出、父进程管道 `Broken pipe`、热点瞬时关闭。
   - **修复 1（[0123-kernel-close-range.patch](patches/phase5-tuned/0123-kernel-close-range.patch)）**：为 arm64（`__NR_syscalls 437`）与 compat arm32（`__NR_compat_syscalls 437`）完整反向移植 `close_range(2)`，支持标志 `0`、`CLOSE_RANGE_UNSHARE` 与 `CLOSE_RANGE_CLOEXEC`（沿用既有 `include/linux/fdtable.h` 避免新增内核头引起全量重析）。
   - **根因 2（随机 MAC 槽位泄漏）**：`qcacld-3.0` 为 AP/STA 分配派生 MAC 后，用户态随机 MAC 覆盖 `adapter->macAddressCurrent`，适配器销毁时用随机后的 MAC 释放派生槽位失败（`Releasing non existing MAC`），连续开关两次热点即永久耗尽槽位返回 `-ENOSPC`。
   - **修复 2（[0124-qcacld-release-allocated-mac.patch](patches/phase5-tuned/0124-qcacld-release-allocated-mac.patch)）**：在 `struct hdd_adapter_s` 记录初始分配的 `macAddressAllocated`，并通过幂等封装 `wlan_hdd_release_adapter_intf_addr()` 统一回收全部 8 处释放与错误回退路径。
2. **按 RAM 规格分档默认内存扩展（更新 `0104` / `0106`）**：
   - 当用户未显式配置属性（`persist.sys.sagit.zram_gb` / `persist.sys.sagit.flash_swap_gb` 为空）时：
     - **内存压缩（ZRAM）**：惰性读取 `/proc/meminfo` `MemTotal`，**4 GB RAM 默认 2 GB，6/8 GB RAM 默认 4 GB**（纯内存 LZ4，`prio=100`）；
     - **闪存扩展**：**默认 2 GB**（每启动独立 fscrypt AES-256-XTS 加密文件，`prio=10`，要求 `/data/per_boot` 至少保留 `所选容量 + 4 GiB`，不足则安全回退 `low_space`）。
   - 保留完整可调与显式关闭能力：用户手动选择“关闭”（写入 `"0"`）时不读取 `/proc/meminfo`、不创建交换设备；保留数据升级用户若此前手动设过 `"0"`，升级后不会强行覆盖。Settings UI 惰性查询 `ActivityManager.MemoryInfo` 并同步更新四套语言说明文案。
3. **实机验证**：公开单包 `PixelOS_sagit-17.0-tuned.zip`（`2,135,430,459` 字节，42 份补丁）在小米 6 完成三分区逐块读回一致、连续 6 次随机 MAC 热点开关压测与真机默认态（`4G ZRAM + 2G Flash`，`SwapTotal = 6,291,448 kB`）及设置页验证，详见[交付报告 · 优化版 1797686751](DELIVERY_REPORT.md#优化版-1797686751)。

### 优化版 1797579833：95°C 近无温控、Plan B 调度/IO、LMKD `RssAnon` 修复与 0 ZRAM / 独立双扩展

控制仓 [4741300](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/47413000f563fd94834dcd6347ba1549c003c425) 与 [ee5554a](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/ee5554ae53543419a6147ce9f1948b4b28b3e4aa) 落齐 22 份优化补丁（合计 40 份 Phase 5 补丁，`series_sha256` 为 `daa24b44f55233237902984b40e5b5f4f3e8c295b4a49cd8e9c7694afa9cfb65`），完整改造四大模块并保留 Adreno V490（`0109`/`0110`/`0113`）、浏览器沙箱修复（`0114`）与 SELinux Enforcing 零回归：

1. **模块 1 · 近无温控 + 电池充电保护（`0115` / `0116` / `0117`）**：
   - `0116` 在 `init.target.rc` 中给小米闭源加密 `vendor.thermal-engine` 增加 `disabled`（保留二进制与加密配置仅供 `on charger` 关机充电使用），根治原厂温控在主板 `xo_therm` 42–45°C 时拔掉 CPU6/7 并把 GPU 腰斩至 414 MHz 的问题。
   - `0115` 将内核 `msm_thermal` 隐性拔核与高温限频阈值从 70°C 提至 105°C，同时绝对保留 115°C TSENS 硬件复位与 PMIC BCL。
   - `0117` 升级开源 C++ 守护进程 `sagit-thermal`（与 `sagit_thermal_vote` 遵循 `min(thermal, game)` 温控优先仲裁）：95°C 以下不对 CPU/GPU 做任何限频（2.4576 GHz / 710 MHz）且彻底不拔核；95 / 100 / 105°C 阶梯防烧（5°C 降温滞回 + 传感器异常 fail-closed）；同步持续监控电池温度与主板 `xo_therm`，写入 `/sys/class/power_supply/battery/system_temp_level`（0..6 档滞回限流）保护老电池防鼓包，并补齐最小必要 `vendor_sagit_thermal.te` 权限。
2. **模块 2 · Plan B 源码级调度、UFS 2.1 I/O 与渲染/ART 优化（`0111` / `0118` / `0119` / `0120` / `0121`）**：
   - `0118` 开启内核 `CONFIG_DEFAULT_DEADLINE=y` 并默认关闭 `adreno_idler`（`adreno_idler_active=false`）。
   - `0111` 在 PELT SPC 升频基础上，于 HMP 选核路径接通 `schedtune.prefer_idle`，优先将前台线程派往空闲核或大核簇。
   - `0119` 清理 QTI `perf-hal-1-0` 对 `CORE_CTL_MIN_CPU`、`SCHED_UPMIGRATE` 等节点的释放回写，杜绝多方抢权覆盖。
   - `0120` 落地开机基准参数：先上线 CPU4–7 再设 `core_ctl` `4/4/enable=0`；HMP `65/45`、`85/65`、`sched_init_task_load=30`；双簇 `schedutil` `up=500`、`down=20000/30000`、`iowait_boost_enable=1`；双簇触摸加速 `0:1401600 4:1574400` 持续 `120ms`；`top-app` `schedtune.boost=10` + `prefer_idle=1`；`cpuset` `foreground`/`top-app`/`camera-daemon=0-7`，后台严格锁小核 `0-1`/`0-3`；全 6 个 UFS LUN（`sd[a-f]`）切换 `deadline` + `read_ahead_kb=128` + `nr_requests=64` + `rq_affinity=2`，`dm-*` 预读收窄至 `128`；关闭窗口级实时高斯模糊，采用 `debug.hwui.renderer=skiagl` 与 ART `8/6/4` 线程加速。
   - `0121` 将 `sagit-game` 与 `powerhint.json` 升级为 Plan B 三档动态策略（`daily` / `balanced` / `performance`），退出游戏自动完整恢复 `daily` 基准。
3. **模块 3 · LMKD 零击杀根治 + 默认 0 ZRAM + 独立内存压缩/加密闪存扩展（`0101`–`0106` / `0122`）**：
   - **LMKD 根治**：`0122` 将 Linux 4.5+ 的 `/proc/<pid>/status` `RssAnon:` / `RssFile:` / `RssShmem:` 反向移植到 4.4.302，修复 Android 17 `lmkd` 在读取不到 `RssAnon:` 时对所有进程判定 `rss=0` 导致“唤醒数千次却 0 击杀”的根本原因；同步在开机无条件设置 `vm.min_free_kbytes=16384`、`vm.extra_free_kbytes=81920`（`/proc/zoneinfo` 高水位由 ~50 MB 抬升至 ~114.5 MiB）并收紧 PSI LMKD 阈值（`psi_partial_stall_ms=70`、`psi_complete_stall_ms=250`、`thrashing_limit=50`、`kill_heaviest_task=true`）。
   - **默认 0 ZRAM + 独立双开关**：默认 `SwapTotal = 0 kB`、`vm.swappiness = 0`。`0101`–`0106` 重构为两项独立重启生效设置：
     - **内存压缩（ZRAM）**（`persist.sys.sagit.zram_gb`：`0 / 2 / 4 / 6`）：纯内存 LZ4 压缩，`prio=100`，不写闪存；
     - **闪存扩展**（`persist.sys.sagit.flash_swap_gb`：`0 / 2 / 4 / 6 / 8`）：要求 `/data/per_boot` 至少保留“所选容量 + 4 GiB”空间，创建并立即 `unlink` 每启动独立 fscrypt AES-256-XTS 加密文件，通过加固 `loop` 路径（`0101`：`WQ_MEM_RECLAIM` + `memalloc_noio_save` + 8 GiB 上限 + 密钥存活校验）以 `prio=10` 挂载（无 discard），`0104` 适配 `max_part=7` 的偏移次设备号与 `ueventd` 等待。两者可独立或叠加生效，关闭重启后自动彻底回收空间。
   - 动态 VM 参数自动联动：无交换 `swappiness=0 / vfs=100`；仅 ZRAM `swappiness=60 / vfs=50`；含闪存扩展 `swappiness=35 / vfs=50`；`sagit-game-compact` 在 0 ZRAM 或启用闪存扩展时安全跳过，避免强刷匿名页到 UFS。
4. **实机验证**：直接刷入公开单包 `PixelOS_sagit-17.0-tuned.zip`（`2,134,152,538` 字节，40 份补丁），详见[交付报告 · 优化版 1797579833](DELIVERY_REPORT.md#优化版-1797579833)。

### 优化版 1797508722：修复原生应用 zygote 浏览器黑屏

- **根因**：Android 17 原生应用 zygote（`system/zygote`，Rust 实现的 `zygote_next`）在为 Chrome / Edge 等浏览器派生沙箱子进程时，会枚举用户空间 capability `0..40`。小米 6 的 Linux 4.4.302 内核仅支持 `0..37`（`libcap` 运行时 `cap_max_bits() == 38`），对 `38..40` 调用 `cap_get_bound` 返回 `-1 / EINVAL`。原代码将该错误视为致命 panic，导致 `zygote-child` `SIGABRT` 退出、浏览器网页渲染进程无法启动（表现为 Chrome 无法预览网页、Edge 黑屏），连接重试并拖慢其他应用启动。
- **修复**：控制仓 [69834f7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/69834f75988e4a5436ee70dd2d56dac448476254) 新增 [0114-native-zygote-capability-bounds.patch](patches/phase5-tuned/0114-native-zygote-capability-bounds.patch)（目标工程 `system/zygote`，源码 `zygote/src/child_process.rs`）。补丁查询运行时 `cap::cap_max_bits()`，**仅当** capability 编号超出内核支持范围（`cap >= kernel_bits` 且 `kernel_bits > 0`）且 `PR_CAPBSET_READ` 返回 `EINVAL` 时忽略；内核实际支持的 `0..37` 权限继续逐项检查与收回，其他错误（包括支持范围内的 `EINVAL`）继续 fail-closed 终止，完整保留 Seccomp、UID/GID 切换和 `isolated_app` SELinux 沙箱隔离。
- **实机验证**：以公开单包 `PixelOS_sagit-17.0-tuned.zip`（`2,139,365,555` 字节，32 份 Phase 5 补丁，指纹 `0a4d80d1…`）从 `1797490666` 保留数据升级，整包验签与三分区块读回全部通过。实机确认 Chrome 正常加载并滚动真实网页、连续 3 次冷启动（`285 / 227 / 228 ms`）及随后拉起设置、哔哩哔哩、Play 商店均无卡顿；Chrome 与 Edge 均拉起 `native_app_zygote` 及 `isolated_app` 沙箱子进程，全过程零崩溃，正常重启复测通过。详见[交付报告 · 优化版 1797508722](DELIVERY_REPORT.md#优化版-1797508722)。

### R8 与优化版 1797490666 历史交付状态

[单文件公开版 1797490666](DELIVERY_REPORT.md#公开下载与校验) 沿用实机验收构建。仅提高 vendor 数据流的 Brotli 压缩率，使用相同密钥重新签名，完整 ZIP 减少 15,751,705 字节。解码后所有待写数据与实机读回一致，安装逻辑和系统配置未变。两次开机记录来自原封装。无需为此重刷。

已完成 [R8 基线签名和独立验证](DELIVERY_REPORT.md#r8-签名与校验)。R7 到 R8 的升级程序和证书一致，只写 boot、system、cust 并清理可重建的包缓存。用户确认数据保留，应用列表摘要、文件加密和测试文件均匹配。已通过[两次启动](DELIVERY_REPORT.md#r8-两次正常启动)、联网、触控、声音、回收及位图回归，完成基线验收。优化版 `1797490666` 已编译、签名并通过离线校验，已完成[保留数据升级](WINDOWS_BUILD_GUIDE.md#从-r8-升级与故障回退)。签名验证和安装均返回 0。boot、system、cust 的写入数据读回均匹配。实机解锁后核对了第三方应用和 UID 摘要、测试文件、文件加密、联网与桌面。 正常重启时启动 ID 已变化，版本未变，34 秒采到启动完成。两次启动位图探针均为 10/10。 正常重启后再次解锁、进入桌面，复查加密、应用和测试标记通过。见[发布附件与合并方法](docs/INSTALL.md)。

- 发布控制仓 [b50b955](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/b50b955) 选中 18 份公共修复和 13 份优化补丁。签名包确认内存扩展开关、3 GiB ZRAM、游戏应用、温控、LMKD 和图形库均已包含。默认扩展关闭。内核日志和内存统计证实 3 GiB ZRAM 已启用。默认状态按需压缩 RAM，开启扩展后才会预留 1 GiB 存储，物理内存仍为 6 GB。
- [f01f1d7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f01f1d7409448aa719d86b939e6f153d1a368ce7) 新增离线复核工具，不改变已签名产物。对比两套镜像，原 273 个预装包的签名与身份匹配，唯一新增应用是游戏模式。两版 `/data` 挂载行一致。详见[校验值与限制](DELIVERY_REPORT.md#升级写入范围)。

### 游戏与内存扩展复核

- 0104 在首次发布扩展状态失败时保留真实的交换结果。下次收到启动完成事件只重试属性写入，防止误报或重复启用交换。该状态反映开机配置，运行中还须独立核对回写及读回计数。
- 0106 在当前启动的状态属性缺失时显示无法确认，仍保留用户选择。只读探针可区分回写设备、写入统计、读回和 I/O 错误。
- 0107 从性能切到短时加载档位时，先撤销旧 CPU 频率请求，再提交剩余时长。投票失败时沿用日常温控，不额外放宽。未更改 GPU 频率表、硬件热保护及电压。
- 0108 只在停止游戏所属用户时清理当前游戏状态，保留真正切换用户时的清理。后台资料停止不会打断当前用户的游戏。
- 0111 处理小米 6 在 HMP、PELT 和缺少能耗模型时的调度更新。限制正向补偿不超过本核剩余容量，运行队列有多个任务时跳过负向补偿。详见[调度生效检查](DELIVERY_REPORT.md#调度生效检查)。
- 0112 在游戏服务重启时尝试撤销旧的短时频率请求，拒绝重放早于本进程或同一毫秒的加载事件。仍在有效期内的常规游戏档位可恢复。
- `tools/verify_tuned.py` 已包含扩展控制器、init、内核回写、游戏切档及用户隔离测试。12 月 17 日完整检查通过 110 项 Python 测试。安装后的游戏模式页面已获用户确认，两套温控和游戏服务均在运行。框架温度接口未就绪，手动扩展、真实游戏联动和退出恢复待测。

### 安全内存释放

1. 进入游戏时由 AMS 确认当前用户、前台 UID、缓存调整值、冻结和可见状态。排除游戏、微信、QQ、持久和前台服务进程。额外扫描间隔至少 60 秒。内存偏低时最多回收两个高调整值的空或冻结缓存进程，保留包状态。
2. 另选最多两个缓存进程，通过独立 lmkd 一次性任务请求回收匿名页。仅在交换余量至少 256 MiB 时尝试，内核复查 UID、进程身份、至少 30 秒的存活时间、缓存分数、交换后端与扫描上限。每个请求最多扫描 8192 个 4 KiB 页。实际进入 ZRAM 的数量随可回收页变化。
3. [LMKD 策略](patches/phase4-platform/0003-lmkd-game-cache.patch)仅在有效游戏租期、PSI 压力达到高水位且原策略还没有决定回收时，增加 oom_score_adj ≥950 的缓存选择。额外选择距上次回收至少 30 秒。保护当前用户的游戏、微信和 QQ，保留系统原生紧急内存处理，白名单不保证应用永久驻留。
4. 租期截止或退出时恢复默认选择。未使用全局清缓存、强停整包、关闭热服务或修改用户的长期通知策略。系统与厂商之间只传递档位和截止时间，进程标识留在系统侧。

完整构建、点亮确认与实机验收见 [Windows 指南](WINDOWS_BUILD_GUIDE.md) 和 [交付报告](DELIVERY_REPORT.md)。
