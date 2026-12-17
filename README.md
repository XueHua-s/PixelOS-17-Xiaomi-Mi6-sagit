# 小米 6 · PixelOS 17

**Xiaomi Mi 6 / sagit**　·　Android 17（SDK 37）　·　骁龙 835　·　Adreno 540

这是给小米 6 做的非官方移植。基于 PixelOS 的 `seventeen` 分支，保留原厂静态分区，内置 Google Play 服务、Play 商店和 Pixel Launcher。当前公开版在一台 6 GB 小米 6 上完成了安装、分区读回、解锁和正常重启。欢迎有备用机和救援经验的机友参加测试。

**[下载 1797490666](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797490666)**　｜　[安装与回退](docs/INSTALL.md)　｜　[优化清单](CHANGELOG_OPTIMIZATIONS.md)　｜　[实机记录](DELIVERY_REPORT.md#优化版-1797490666)

> [!WARNING]
> 只支持产品代号 **`sagit`** 的小米 6。小米 6X、其他机型和已改分区设备请勿刷入。先备份到电脑并确认可以恢复。由 MIUI 或其他 ROM 迁入可能需要格式化 Data，内部存储会被清空。请保留原 Recovery 和可用的回退包。

## 下载前先看

| 发布信息 | 内容 |
| --- | --- |
| 版本 | `1797490666` · 2026-12-17 · 非官方公开测试版 |
| 完整刷机包 | `PixelOS_sagit-17.0-tuned.zip`，2,155,123,557 字节 |
| SHA-256 | `ff0b943f50a00fe04167d7d19eace7ac23397b4c1e28081bc6692737aebb35dc` |
| 前置条件 | 已解锁的引导程序，MIUI 9.5.16 或更新固件，通过包内 TZ 校验 |
| 布局 | 非 A/B，system 5120 MiB，cust 832 MiB 承载 vendor，boot 与 recovery 各 64 MiB |
| 已验证升级路径 | 本项目同签名 R8（`1797460383`），F2FS 和文件加密 v1。其他来源请先读迁移说明 |

[GitHub 单个附件上限为 2 GiB](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases#storage-and-bandwidth-quotas)。下载 [分卷 001](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/PixelOS_sagit-17.0-tuned.zip.001)、[分卷 002](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/PixelOS_sagit-17.0-tuned.zip.002) 和 [合并工具](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/join_rom.py)，放在同一目录。Windows 运行 `py -3 join_rom.py`，macOS 或 Linux 运行 `python3 join_rom.py`。脚本仅在电脑上合并并核对哈希。

**刷机还需要同一版本的配套文件。** 请按[安装指南](docs/INSTALL.md)下载签名清单、镜像和工具。只向配套 Recovery 传完整 ZIP。不要刷分卷、工具压缩包或 GitHub 自动生成的 Source code。独立 boot.img 用于核对和排障。

## 日常使用

| 功能 | 这台小米 6 的实测与限制 |
| --- | --- |
| 应用冻结 | 原生 Cached Apps Freezer 已启用，防抖 5 秒。已观察到冻结进程，尚无整夜待机和推送延迟对比 |
| 内存扩展 | **设置 → 系统 → 内存扩展**。默认关闭，已有 3 GiB ZRAM 按需压缩。开启并重启后设计为预留 1 GiB 加密存储，ZRAM 上限变为 4 GiB。物理内存不变。写回和释放待实测 |
| 图形 | 系统实测 OpenGL ES 3.2 V490 和 Vulkan 1.1.128。32 位、64 位 GLES 渲染与 Vulkan 读回均通过。保留原厂 GPU 频率表 |
| 游戏模式 | **设置 → 系统 → 游戏模式**。可为 Android 识别的游戏选省电、均衡或性能。入口已验证，实玩帧率与切档恢复待测 |
| 调度与温控 | 两簇均为 schedutil。原厂与附加温控在运行，10 个目标温度通道可读。Android Thermal HAL 仍未就绪，未验证硬件断电阈值 |

## 已测到哪里

- 本机从 R8 升级后首次约 190 秒报告开机完成，再次正常启动约 34 秒。两次均回到桌面，Wi-Fi 联网正常，设置完成状态和用户加密存储可用。原有应用清单、UID 和测试文件摘要一致。
- 两次采样覆盖内存回收与换页，未再出现早期循环重启。位图往返两次均为 10/10。单机结果不能保证其他机器保留数据。
- 通话与移动数据、指纹、相机全模式、支付与设备完整性、长期续航、真实游戏负载尚未完整验证。建议先用备用机。反馈时附版本、来源系统、复现步骤和脱敏日志。

## 源码和构建

本仓维护锁定清单、兼容补丁、检查脚本与发布记录。`seventeen` 保留纯净基线，默认分支 `seventeen-tuned` 提供优化版。签名包采用 [Phase 4 检查点](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/tree/checkpoint-phase4-gamemode) 和 [b50b955](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/b50b9555aeb222dae7638edd43bfd41dd0ca2263) 的 31 份 Phase 5 补丁。下载源码归档不会得到可刷镜像。

[小米 6 设备树](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned)　·　[MSM8998 通用设备树](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned)　·　[内核](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned)　·　[WSL2 构建指南](WINDOWS_BUILD_GUIDE.md)

感谢 [PixelOS](https://github.com/PixelOS-AOSP/android_manifest)、[LineageOS](https://github.com/LineageOS)、[TheMuppets](https://github.com/TheMuppets) 以及小米 6 社区的维护者。各项目保留原有版权和许可。本版本由社区独立维护。
