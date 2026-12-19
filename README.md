# 小米 6 · PixelOS 17

**Xiaomi Mi 6 / sagit**　·　Android 17（SDK 37）　·　骁龙 835　·　Adreno 540

这是给小米 6 做的非官方移植。基于 PixelOS 的 `seventeen` 分支，保留原厂静态分区，内置 Google Play 服务、Play 商店和 Pixel Launcher。最新优化版（`1797686751`）在 `1797579833` 四大模块改造（95°C 近无温控 + 电池充电保护、Plan B 四大核常驻调度与 UFS 2.1 `deadline` 优化、`RssAnon` LMKD 卡死根治、Adreno V490 与浏览器沙箱修复）的基础上，彻底修复**个人热点一开即关**（内核补齐 `close_range(2)` 系统调用 + 修复 `qcacld-3.0` 随机 MAC 槽位泄漏），并将内存扩展默认值升级为按内存规格分档（**内存压缩：4 GB RAM 默认 2 GB，6/8 GB RAM 默认 4 GB；闪存扩展默认 2 GB**，仍可在设置中独立调档或关闭）。已在 6 GB 小米 6 真机完成保留数据升级、三分区逐块读回一致、连续 6 次热点开关压测与真机默认态验证。欢迎有备用机和救援经验的机友参加测试。

**[下载完整 ZIP · 1797686751](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797686751/PixelOS_sagit-17.0-tuned.zip)**　｜　[发布说明](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797686751)　｜　[安装与回退](docs/INSTALL.md)　｜　[优化清单](CHANGELOG_OPTIMIZATIONS.md)　｜　[实机记录](DELIVERY_REPORT.md#优化版-1797686751)

> [!WARNING]
> 只支持产品代号 **`sagit`** 的小米 6。小米 6X、其他机型和已改分区设备请勿刷入。先备份到电脑并确认可以恢复。由 MIUI 或其他 ROM 迁入可能需要格式化 Data，内部存储会被清空。请保留原 Recovery 和可用的回退包。

## 下载前先看

| 发布信息 | 内容 |
| --- | --- |
| 版本 | `1797686751` · 2026-12-20 · 非官方公开测试版 |
| 完整刷机包 | `PixelOS_sagit-17.0-tuned.zip`，2,135,430,459 字节 |
| SHA-256 | `74e9a2f44082b7ab5ade91436344653481de64a4540cff8b586d343c53a83340` |
| 前置条件 | 已解锁的引导程序，MIUI 9.5.16 或更新固件，通过包内 TZ 校验 |
| 布局 | 非 A/B，system 5120 MiB，cust 832 MiB 承载 vendor，boot 与 recovery 各 64 MiB |
| 已验证升级路径 | 本项目同签名优化版 `1797579833` / `1797508722` / `1797490666` 与基线 R8（`1797460383`），F2FS 和文件加密 v1。其他来源请先读迁移说明 |

**只下载一个刷机 ZIP。** 核对 SHA-256 后，从包内提取 `recovery.img` 用于临时引导。向 Recovery 传入完整的原始 ZIP，保留常驻 Recovery。包内的 `boot.img` 可独立提取核对。请勿单刷 boot 或安装 GitHub 自动生成的 Source code。

为适配 GitHub 单文件下载，公开包只将 `vendor.new.dat.br` 无损重压为 Brotli 质量 11 并用原发布密钥重新整包签名，经 WSL2 与 macOS 双端 CMS/块哈希核验，且实机写入后的 `boot`/`system`/`cust` 与公开单包 ZIP 3/3 逐块读回完全一致。已装旧版 `1797579833` / `1797508722` / `1797490666` 的用户可直接保留数据升级至 `1797686751`（跳过格式化 Data）。

## 日常使用

| 功能 | 这台小米 6 的实测与限制 |
| --- | --- |
| 内存与 LMKD | 内核补齐 `RssAnon/RssFile/RssShmem`（`0122`）并抬高空闲水位至 ~114.5 MiB，彻底根治 A17 LMKD“只唤醒不杀后台”导致的 UFS 抖动与 ANR。默认随 RAM 分档启用高速 ZRAM（`prio=100`）与加密闪存扩展（`prio=10`，`swappiness=35`）；也可在设置中将两项均关闭回到纯物理内存（`SwapTotal = 0 kB`） |
| 内存扩展设置 | **设置 → 系统 → 内存扩展**。两项独立开关、重启生效：**内存压缩（ZRAM）**可选 `关闭 / 2 GB / 4 GB / 6 GB`（纯内存 LZ4，`prio=100`，**4 GB 机型默认 2 GB，6/8 GB 机型默认 4 GB**）；**闪存扩展**可选 `关闭 / 2 GB / 4 GB / 6 GB / 8 GB`（每启动独立 fscrypt AES-256-XTS 加密文件，`prio=10`，**默认 2 GB**，要求剩余“所选容量 + 4 GiB”，空间不足安全回退，关闭重启自动彻底回收空间）。升级用户若先前显式选过“关闭”，将继续保留你的选择 |
| Wi-Fi 个人热点 | 内核补齐 Linux 5.9 `close_range(2)` 系统调用（`0123`，修复 A17 Bionic `posix_spawn` 启动 `dnsmasq` 失败）并修复 `qcacld-3.0` 随机 MAC 槽位泄漏（`0124`）。实机连续 6 次热点开关全部正常，零 `EREMOTEIO` / `-ENOSPC` / AVC 拒绝 |
| 调度与 I/O | 四颗大核（CPU 4–7）全程常驻在线并关闭 `core_ctl` 热插拔，屏蔽 QTI `perf-hal-1-0` 回写覆盖；HMP `65/45`、`schedutil` `20ms/30ms` 缓降频 + `iowait_boost` + 双簇 `120ms` 触摸加速 + `schedtune.prefer_idle=1`；全 6 个 UFS LUN（`sd[a-f]`）切换 `deadline` + `128 KiB` 预读；关闭实时窗口模糊，采用 `skiagl` 渲染与 ART `8/6/4` 线程加速 |
| 近无温控 | 隔离小米加密 `thermal-engine`（仅保留给关机充电），内核 `msm_thermal` 拔核阈值提至 105°C，由开源 `sagit-thermal` 接管：95°C 以下满血 2.4576 GHz / 710 MHz 不降频不拔核；95/100/105°C 阶梯防烧（5°C 滞回 + 异常 fail-closed）；保留 115°C 硬件复位、PMIC BCL 及电池/主板阶梯充电限流保护 |
| 图形与游戏模式 | 保持 Pixel 2 Adreno 540 **V490**（OpenGL ES 3.2 + 双架构 Vulkan 1.1.128）与 Chrome/Edge `0114` 沙箱修复零回归。**设置 → 系统 → 游戏模式**升级为 Plan B 三档动态调度（`daily` / `balanced` / `performance`），退出自动回滚日常档 |
| 应用冻结 | 原生 Cached Apps Freezer 已启用，防抖 5 秒。已观察到冻结进程，尚无整夜待机和推送延迟对比 |

## 已测到哪里

- **`1797686751` 真机全项验收**：从 `1797579833` 保留数据升级至 `1797686751`，写入 `boot`/`system`/`cust` 后逐块读回 3/3 与公开单包 ZIP 完全一致，SELinux 保持 Enforcing，Adreno V490、`sagit-thermal`、`sagit-game`、`lmkd` 与 Plan B 调度全项零回归，0 新增 AVC denial。
- **个人热点 6 次连续开关压测**：开启随机 MAC（`MacRandomizationSetting=2`）连续执行 6 轮热点开关，6/6 稳定拉起 `wlan2` + `hostapd` + `/system/bin/dnsmasq` 并正常监听 `:53`，关闭时干净退出，全程 0 `EREMOTEIO`、0 `Broken pipe`、0 `-ENOSPC` / `No free derived Addresses`、0 AVC denial。
- **全新默认内存扩展态与设置页实测**：清空两项持久化属性重启模拟首次开机，6 GB 小米 6 自动生效 **4 GB ZRAM（`prio=100`）+ 2 GB 加密闪存扩展（`prio=10`）**，`/proc/meminfo` `SwapTotal = 6,291,448 kB`、`swappiness = 35`、`extra_free_kbytes = 81920`；**设置 → 系统 → 内存扩展**正常绘制无异常。
- **既有四模块验证（`1797579833` 同代码链）**：已完成 0+0 态连续冷启动 8 个重载应用 LMKD 实杀、双开关切回 0+0 自动彻底回收 ~2.01 GiB 空间、原神 `performance` 档 79.4°C 满血不降频与 `xo_therm` 43°C 充电限流滞回验证。
- **已知提示**：32 位老版应用（如旧 32 位番茄小说）在 Android 17 + Linux 4.4 无 `userfaultfd` 下虚拟地址空间受限，建议优先安装应用商店 64 位版本（`arm64-v8a`）。通话与移动数据、指纹、相机全模式、支付与设备完整性、长期续航尚未完整验证，建议先用备用机。

## 源码和构建

上游为 [PixelOS-AOSP/android_manifest · seventeen](https://github.com/PixelOS-AOSP/android_manifest/tree/seventeen)，本次构建锁定 [f656916](https://github.com/PixelOS-AOSP/android_manifest/commit/f6569165434bab2e0e5b342d043aa873f66515c4)。小米 6 设备树、通用设备树和内核分别从 LineageOS 对应的 `lineage-22.2` 仓库移植。

本仓维护[源码锁定清单](releases/1797686751/manifest.xml)、[发布清单](releases/1797686751/release.json)、[文件摘要](releases/1797686751/SHA256SUMS)、兼容补丁和检查脚本（历史版本记录仍保留在 `releases/1797579833/`、`releases/1797508722/` 与 `releases/1797490666/`）。`seventeen` 保留纯净基线，默认分支 `seventeen-tuned` 提供优化版。本次签名包采用 [Phase 4 检查点](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/tree/checkpoint-phase4-gamemode) 和 [93be1e0](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/93be1e001d10aa2dc4f621f5eced98b9d8d85a46) 的 42 份 Phase 5 补丁（18 份公共 + 24 份优化）。下载源码归档不会得到可刷镜像。

[小米 6 设备树](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned)　·　[MSM8998 通用设备树](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned)　·　[内核](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned)　·　[WSL2 构建指南](WINDOWS_BUILD_GUIDE.md)

感谢 [PixelOS](https://github.com/PixelOS-AOSP/android_manifest)、[LineageOS](https://github.com/LineageOS)、[TheMuppets](https://github.com/TheMuppets) 以及小米 6 社区的维护者。各项目保留原有版权和许可。本版本由社区独立维护。
