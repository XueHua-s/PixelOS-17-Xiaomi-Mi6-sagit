# 小米 6 PixelOS 17 交付报告

2026-12-16 · WSL2 基线启动镜像通过编译，整包待验证

**已完成 Stage A 的源码和静态检查，Phase 5 的基线内核与启动镜像已编译成功。** 首份 `boot.img` 是构建中间产物。尚无通过发布校验的卡刷包及配套镜像。未刷机。真机启动、分区余量和实际性能仍待验证。

## Phase 5 首次运行记录

- Windows x64 已启用虚拟机平台和 Linux 子系统。WSL 3.0.5 与 Ubuntu 24.04.5 LTS 的安装介质均通过 SHA-256 校验，WSL 安装包另通过 Microsoft 签名校验。重启后核实 Ubuntu 运行于 WSL2，内核为 `6.18.58.1-microsoft-standard-WSL2`。
- 普通用户主目录、控制仓和基线工作区均在原生 ext4。同步前 Linux 可用空间约 954 GiB，承载虚拟盘的 Windows 分区实际可用约 782 GiB。RAM 与 Swap 合计 55.3 GB，12 个逻辑处理器，预检给出的编译并发为 7，同步并发为 4。
- 以控制仓 `8bee2e8` 运行 `./scripts/build_wsl2.sh baseline --init-keys --depth=1`。基线输入来自 `975ae8d70c67c67e9103bc25c3d5a046fb4ff1fc`。上游 PixelOS 清单为 `f6569165434bab2e0e5b342d043aa873f66515c4`，本地清单与基线标签逐字节相同。1,243 个项目同步完成，原始 8 份补丁成功应用到 7 个工程。设备和内核提交、固定项目、8 个 GMS LFS 文件和 40 个图形文件通过校验。40 个项目使用[中科大 AOSP 镜像](https://mirrors.ustc.edu.cn/help/aosp.html)预取，缓存与检出结果均复核了 Google 上游的标签和提交，已撤销临时 Git 路径映射。
- Mac 上的 Fastboot 只读查询确认设备为 `sagit`、引导程序已解锁，system 实际容量为 5 GiB。该引导程序未返回 boot、recovery、cust 容量及固件、TrustZone 版本。安装前仍须单独核对，不能把设备树里的预算当作测量结果。
- 签名目录使用独立的 LUKS2 加密 ext4 卷。已用空卷实测初始化、关闭、同账户跨会话解锁与挂载来源检查。挂载后普通编译账户有独占读写权限，关闭后该账户无法写入底层目录。此步骤仅验证存储，尚未生成 ROM 密钥或完成签名。恢复与备份要求见[构建指南](WINDOWS_BUILD_GUIDE.md#保护签名目录)。

## 基线编译问题及处理

1. `breakfast sagit` 已选中 `lineage_sagit`、`userdebug`、arm64 和 32 位 arm。首次 `m bootimage` 在 Soong 图生成阶段报告相机缺少 `android.frameworks.displayservice@1.0`。32 位 `camera.msm8998.so` 确有该动态依赖。以 LineageOS 现有接口恢复历史包名，四个 `hidl-gen -Lhash` 结果与 Android 17 的 `current.txt` 一致。保留原始 HAL，未增加服务实例。Soong 对历史接口登记的二次报错已一并处理，实机相机仍待验证。
2. 首次重试期间 Windows 可用内存不足。专用 WSL2 改用 14 GB 内存、38 GB 交换空间和 8 个逻辑处理器。后续 `m bootimage` 调试并发设为 4。仅为 `lineage_sagit` 的宿主构建图生成器设置 `GOMEMLIMIT=11GiB` 与 `GOGC=35`，已在运行进程中核验。Go 的软限制仍允许进程超出目标，出现换页时需继续监控。
3. [兼容修复清单](patches/phase5-bringup/series)与原始基线标签分开记录。每份补丁绑定项目的原始 HEAD，按文件顺序叠加。优化版必须重新使用同一批兼容修复并通过真机门控。

## 首次成功构建启动镜像

- 12 月 16 日 01:31（UTC+8），`m bootimage -j4` 成功，用时 1 小时 23 分 28 秒。其中 Soong 生成构建文件耗时约 67 分钟。为减少磁盘换页，构建期间仅在 WSL2 内临时添加两个 6 GiB 的 zram 交换设备。未改变手机的内存配置。
- 内核来自基线源码，版本 `4.4.302-perf+`。实际内核配置启用了 PSI、cgroup freezer、BPF、Binder、FUSE、F2FS 与 SELinux。首份启动镜像为 16,265,216 字节，低于设备树的 64 MiB 预算。解析 Android 启动头后逐字节核对了内嵌内核与 `Image.gz-dtb`、内嵌 ramdisk 与 `ramdisk.img`。这项检查不验证设备端兼容性。
- 接着从主控提交 `217ec37` 执行 `./scripts/build_wsl2.sh baseline --init-keys --resume --depth=1`，核对全部 1,243 个工程和三份兼容补丁后，以并发 3 开始正式构建。只使用通过全部检查后发布到 `releases/baseline` 的配套文件。

## 取用方式

| 仓库 | 目标路径 |
| --- | --- |
| [pixelos-sagit](https://github.com/XueHua-s/pixelos-sagit/tree/seventeen-tuned) | 清单、补丁与控制脚本 |
| [android_device_xiaomi_sagit](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned) | device/xiaomi/sagit |
| [android_device_xiaomi_msm8998-common](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned) | device/xiaomi/msm8998-common |
| [android_kernel_xiaomi_msm8998](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned) | kernel/xiaomi/msm8998 |

四仓均使用同名检查点。基线分支 `seventeen` 保留在 `checkpoint-phase1-bringup`。优化分支按 `checkpoint-phase2-power-mem`、`checkpoint-phase3-perf-thermal`、`checkpoint-phase4-gamemode` 递进。未改动的项目可沿用上个检查点的提交。构建入口从优化分支运行，自动取对应主仓标签中的清单和补丁。不要将最新优化补丁应用到基线工作树。

- [优化明细与回退依据](CHANGELOG_OPTIMIZATIONS.md)
- [WSL2 环境、签名、Mac 或 Windows USB 操作及排错](WINDOWS_BUILD_GUIDE.md)
- [基线兼容边界](docs/phase1.md) · [休眠与内存](docs/phase2.md) · [温控及硬件限制](docs/phase3.md)
- [基线内核](patches/phase1-bpf-4.4/README.md) · [冻结与唤醒](patches/phase2-kernel/README.md) · [调度与网络](patches/phase3-kernel/README.md) · [游戏限时投票与回收](patches/phase4-kernel/README.md)

## 逐项验收

“静态通过”指所列源代码或模拟路径通过检查。右栏均为后续实机或构建验收条件。

| 项目 | Stage A 已检查 | Stage B 尚需证据 |
| --- | --- | --- |
| 主清单与依赖 | 设备标签、平台 SHA、vendor 引用、HAL 路径、补丁可逆 | 首次同步已通过清单、LFS 和 40 个 GPU 文件校验，待对应签名发布记录 |
| 分区与 GMS | 固定分区预算、安装集合、签名脚本的拒绝条件 | 实际展开尺寸、预装集合、首次设置与商店 |
| 内核与 BPF | Kconfig、ARM64 语法、Binder、旧内核 BPF 分支 | 链接、JIT、加载器、网络策略、VPN、跨用户回环限制 |
| F2FS 与加密 | fstab、fs_mgr、vold、密钥生命周期模型 | 格式化工具兼容、解锁、重启与凭据数据 |
| HAL 与 SELinux | XML、FCM 5、VINTF 结构、用户和调试策略预查 | 目标策略和完整 VINTF、avc 日志、相机、RIL、指纹、音频 |
| Freezer 与 Doze | v1/v2、冻结与迁移、资源读取、静止路径预算 | 冻结行为、休眠驻留、通知到达率、解锁恢复 |
| 五类网络唤醒 | 精确名称、掩码、撤销和两种持锁路径 | 厂商实际名称、过滤计数、弱网重连 |
| 6 GB 内存 | LZ4、ZSTD、3 GiB ZRAM、PSI、ART 参数 | 压缩比、压力曲线、LMKD 误杀和启动速度 |
| GPU 与显示 | 三份最终 DTB、Adreno Idler、KGSL、VSync 偏移 | 图形驱动、SkiaGL、Vulkan、帧时间分布 |
| 温控与充电 | TSENS 源码和中断未改，附加双档仅收紧限频 | 传感器单位、Thermal HAL 上报、原厂策略和硬件保护资料 |
| CPU、I/O、网络 | schedutil、PELT、cpuset、schedtune、BFQ、触控、BBR、fq_codel、logd | 真实队列、触控延迟、吞吐、断流与待机成本 |
| 可选编译参数 | 两份补丁独立、组合与撤销检查，默认未启用 | 对应 LLVM 工具链探测及目标链接 |
| 游戏与免打扰 | 原生 GameManager、三档、加载期限、Wi-Fi、渲染、通知例外及退出模拟 | 设置入口、档位持久化、驱动响应、来电及异常退出 |
| 游戏内存与维护 | AMS 白名单、LMKD 额外高水位判断、匿名页限制、JobScheduler 延期 | 微信/QQ、多用户、真实更新组件、dexopt 续跑、后台恢复 |
| WSL2 与刷机 | 环境门槛、检查点隔离、签名和刷机负例测试 | 首次完整构建、签名链、临时启动、卡刷及产物 SHA-256 |

## 本机验证

按[基线依赖说明](docs/phase1.md)准备工具，另需 pkg-config、json-c 和支持 C++17 的宿主编译器。在四仓 Phase 4 检查点运行以下两条命令。第一条仅补齐锁定的浅层参考文件，第二条为离线静态门控。主控仓更新至 `217ec37` 后在 Mac 再次通过完整检查，Python 测试由 Phase 4 时的 37 项增至 51 项。

```sh
python3 -B tools/prepare_refs.py
python3 -B tools/verify_tuned.py
```

检查覆盖 254 项有效内核设置、181 个 ARM64 C 翻译单元、3 个设备树变体、37 项 Python 测试及 Java/C/C++ 宿主模拟。15 份补丁覆盖 12 个 Android 项目，先做预检，再在临时副本重复应用并撤销，涉及 37 个文件。四组附加策略检查各覆盖 139 条本地和新增授权。选择集和模拟环境不能替代完整 Soong 编译、链接或目标策略编译。原有内核工具、CPU 掩码、链接器与设备树告警详见 Phase 3。本次还出现了 mm/rmap.c 的旧指针转枚举告警，以及 json-c 库与宿主部署目标版本不同的提示。

## 必须保留的实机门控

1. 在 Windows x64 的 WSL2 Ubuntu 22.04 或 24.04 原生 ext4 准备至少 450 GB 可用空间和 48 GB RAM 加交换空间。还要检查承载虚拟磁盘的 Windows 卷。源码、输出及密钥不得位于 Windows 挂载目录。
2. 按指南只构建基线，检查固件断言、VINTF、签名、分区和哈希。核对型号为 sagit、引导程序解锁状态和机外备份。未经批准不解锁、不格式化、不安装。静态布局不需要改 GPT 或创建 super。旧 ext4/ICE 迁移到 F2FS 会清空内部存储。
3. 经允许后使用匹配的恢复环境安装基线。单独临时启动 boot.img 只能测试内核与当前系统的组合。**必须暂停，等待用户确认基线实际进入桌面，Wi-Fi、触控与声音均正常。** 记录验收时绑定该次基线产物哈希。任一失败先抓日志、修复并重新验证。
4. 仅在确认后构建调优版并复核签名、包内容及同一套密钥。依次检查休眠推送、内存、温控、游戏模式。使用 `tools/probe_sagit.py` 只读采样，不能以软件读数证明 95–100°C 硬件断电点，也不得主动过热测试。

## 尚未关闭的问题

硬件保护阈值、历史闭源组件兼容性、按分区的真实可用空间和启动结果仍待验证。未加入 767 MHz 或更高的 GPU 档。缺少硬件证据时维持原有 GPU 表和厂商热保护。MGLRU、Uclamp 与全内核 LTO 未启用。GMS 更新按已知作业类别识别，不能保证覆盖所有厂商调度路径。Wi-Fi 低延迟和共享小核上的后台降频均需要实测。没有可分发的成品或运行成绩。
