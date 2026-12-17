# 小米 6 · PixelOS 17

**Xiaomi Mi 6 / sagit**　·　Android 17（SDK 37）　·　骁龙 835　·　Adreno 540

这是给小米 6 做的非官方移植。基于 PixelOS 的 `seventeen` 分支，保留原厂静态分区，内置 Google Play 服务、Play 商店和 Pixel Launcher。本次构建（`1797508722`）修复了 Android 17 原生应用 zygote 在 Linux 4.4 内核上的 capability 越界崩溃导致的浏览器网页黑屏与启动队列卡顿，并在一台 6 GB 小米 6 上直接刷入公开单包 ZIP 完成了保留数据升级、分区读回、Chrome 网页渲染与滚动、沙箱隔离及正常重启验证。欢迎有备用机和救援经验的机友参加测试。

**[下载完整 ZIP · 1797508722](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797508722/PixelOS_sagit-17.0-tuned.zip)**　｜　[发布说明](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797508722)　｜　[安装与回退](docs/INSTALL.md)　｜　[优化清单](CHANGELOG_OPTIMIZATIONS.md)　｜　[实机记录](DELIVERY_REPORT.md#优化版-1797508722)

> [!WARNING]
> 只支持产品代号 **`sagit`** 的小米 6。小米 6X、其他机型和已改分区设备请勿刷入。先备份到电脑并确认可以恢复。由 MIUI 或其他 ROM 迁入可能需要格式化 Data，内部存储会被清空。请保留原 Recovery 和可用的回退包。

## 下载前先看

| 发布信息 | 内容 |
| --- | --- |
| 版本 | `1797508722` · 2026-12-17 · 非官方公开测试版 |
| 完整刷机包 | `PixelOS_sagit-17.0-tuned.zip`，2,139,365,555 字节 |
| SHA-256 | `52b6ffcd27da3aab7ddef39ae66705953d78b2f9923ed74dfd8f1295545844ee` |
| 前置条件 | 已解锁的引导程序，MIUI 9.5.16 或更新固件，通过包内 TZ 校验 |
| 布局 | 非 A/B，system 5120 MiB，cust 832 MiB 承载 vendor，boot 与 recovery 各 64 MiB |
| 已验证升级路径 | 本项目同签名优化版 `1797490666` 与基线 R8（`1797460383`），F2FS 和文件加密 v1。其他来源请先读迁移说明 |

**只下载一个刷机 ZIP。** 核对 SHA-256 后，从包内提取 `recovery.img` 用于临时引导。向 Recovery 传入完整的原始 ZIP，保留常驻 Recovery。包内的 `boot.img` 可独立提取核对。请勿单刷 boot 或安装 GitHub 自动生成的 Source code。

为适配 GitHub 单文件下载，公开包只将 `vendor.new.dat.br` 无损重压为 Brotli 质量 10（窗口 22）并用原发布密钥重新整包签名。**本次真机验收直接刷入的就是这份公开单包 ZIP**，已完成整包 RSA 验签、三分区逐块读回和两次开机验证。已装旧版 `1797490666` 的用户建议保留数据升级至 `1797508722` 以修复浏览器网页黑屏问题。

## 日常使用

| 功能 | 这台小米 6 的实测与限制 |
| --- | --- |
| 应用冻结 | 原生 Cached Apps Freezer 已启用，防抖 5 秒。已观察到冻结进程，尚无整夜待机和推送延迟对比 |
| 内存扩展 | **设置 → 系统 → 内存扩展**。默认关闭，已有 3 GiB ZRAM 按需压缩。开启并重启后设计为预留 1 GiB 加密存储，ZRAM 上限变为 4 GiB。物理内存不变。写回和释放待实测 |
| 图形 | 系统实测 OpenGL ES 3.2 V490 和 Vulkan 1.1.128。32 位、64 位 GLES 渲染与 Vulkan 读回均通过。保留原厂 GPU 频率表 |
| 游戏模式 | **设置 → 系统 → 游戏模式**。可为 Android 识别的游戏选省电、均衡或性能。入口已验证，实玩帧率与切档恢复待测 |
| 调度与温控 | 两簇均为 schedutil。原厂与附加温控在运行，10 个目标温度通道可读。Android Thermal HAL 仍未就绪，未验证硬件断电阈值 |

## 已测到哪里

- 本机从 `1797490666` 直接刷入公开单包 `1797508722` 保留数据升级：整包 RSA 验签 `244.9s` 通过，boot/system/cust 写入数据块逐块读回一致，首次约 `49.8s` 开机完成，再次正常重启约 `23.7s` 亮屏。两次均正常解锁回到桌面，保留第三方应用及 F2FS 文件加密存储，连续运行均超过 9 分钟零崩溃。
- **浏览器与沙箱修复实测**：`0114` 补丁修复后，Chrome 实机打开真实网页正文渲染与滑动滚动正常，3 次连续冷启动（`285 / 227 / 228 ms`）及紧随其后的设置、哔哩哔哩、Play 商店冷启动无卡顿；Chrome 与 Edge 均确认通过 `zygote_next` 正常拉起 `native_app_zygote` 与 `isolated_app` 沙箱子进程，保持 SELinux Enforcing 与全套权限收回（Edge 仅验证至 `native_app_zygote` 与沙箱进程拉起，用户随后卸载了 Edge，未另做 Edge 网页滚动截图）。
- 通话与移动数据、指纹、相机全模式、支付与设备完整性、长期续航、真实游戏负载尚未完整验证。建议先用备用机。反馈时附版本、来源系统、复现步骤和脱敏日志。

## 源码和构建

上游为 [PixelOS-AOSP/android_manifest · seventeen](https://github.com/PixelOS-AOSP/android_manifest/tree/seventeen)，本次构建锁定 [f656916](https://github.com/PixelOS-AOSP/android_manifest/commit/f6569165434bab2e0e5b342d043aa873f66515c4)。小米 6 设备树、通用设备树和内核分别从 LineageOS 对应的 `lineage-22.2` 仓库移植。

本仓维护[源码锁定清单](releases/1797508722/manifest.xml)、[发布清单](releases/1797508722/release.json)、[文件摘要](releases/1797508722/SHA256SUMS)、兼容补丁和检查脚本（旧版 `1797490666` 记录仍保留在 `releases/1797490666/`）。`seventeen` 保留纯净基线，默认分支 `seventeen-tuned` 提供优化版。本次签名包采用 [Phase 4 检查点](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/tree/checkpoint-phase4-gamemode) 和 [69834f7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/69834f75988e4a5436ee70dd2d56dac448476254) 的 32 份 Phase 5 补丁。下载源码归档不会得到可刷镜像。

[小米 6 设备树](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned)　·　[MSM8998 通用设备树](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned)　·　[内核](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned)　·　[WSL2 构建指南](WINDOWS_BUILD_GUIDE.md)

感谢 [PixelOS](https://github.com/PixelOS-AOSP/android_manifest)、[LineageOS](https://github.com/LineageOS)、[TheMuppets](https://github.com/TheMuppets) 以及小米 6 社区的维护者。各项目保留原有版权和许可。本版本由社区独立维护。
