<div align="center">

<img src="./docs/assets/icon.svg" width="112" height="112" alt="小米 6 PixelOS 17 图标">

# 小米 6 · PixelOS 17

<p><strong>专为小米 6（<code>sagit</code>）维护的 Android 17 非官方优化版 —— 现已支持设置内 GitHub 在线自动 OTA 更新、边充边玩真旁路供电、极客性能浮窗与多生态蓝牙耳机弹窗。</strong></p>

<p>基于 PixelOS <code>seventeen</code> 分支，保留原厂静态分区与 Google Play 生态，单包不到 2 GB，支持保留数据无损升级，让经典老旗舰在 Android 17 上依然顺滑好用。</p>

<p><strong><a href="https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/PixelOS_sagit-17.0-tuned.zip">下载最新刷机包（1797776073）</a></strong> · <a href="https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797776073">发布说明</a> · <a href="./docs/INSTALL.md">安装与回退</a> · <a href="./ota/changelog.md">更新日志</a> · <a href="./CHANGELOG_OPTIMIZATIONS.md">优化清单</a> · <a href="./DELIVERY_REPORT.md#优化版-1797776073">实机记录</a></p>

[![Latest Release](https://img.shields.io/github/v/release/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit?style=flat-square&label=Latest%20Release&color=2563eb)](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/latest)
[![Android 17](https://img.shields.io/badge/Android-17%20(SDK%2037)-3DDC84?style=flat-square&logo=android&logoColor=white)](https://github.com/PixelOS-AOSP/android_manifest/tree/seventeen)
[![Device](https://img.shields.io/badge/Device-Xiaomi%20Mi%206%20(sagit)-FF6900?style=flat-square&logo=xiaomi&logoColor=white)](#下载与安装--在线升级)
[![GitHub OTA](https://img.shields.io/badge/OTA-GitHub%20在线自动更新-7c3aed?style=flat-square&logo=github&logoColor=white)](./ota/sagit.json)
[![SELinux](https://img.shields.io/badge/SELinux-Enforcing-16a34a?style=flat-square)](#真机实测与注意事项)

</div>

---

> [!WARNING]
> **仅限代号 `sagit`、已解锁 Bootloader、原厂静态分区的小米 6**（需 MIUI 9.5.16 或更新底包）。小米 6X、其他机型或已改分区设备请勿刷入。刷机前请务必把重要资料备份到电脑，由 MIUI 或其他 ROM 迁入时通常需要格式化 Data（会清空内部存储）。

## 这版有什么好用功能？

不需要懂底层参数，刷入 **`1797776073`** 后，日常开机就能直接用到这些体验：

| 功能亮点 | 普通用户能直接感受到的变化 | 手机里的入口 |
| --- | --- | --- |
| **在线自动 OTA 更新** | 刷入本版后，以后出新版直接在手机里点「检查更新」自动下载、自动重启刷入并同步更新 Recovery，保留全部数据，告别次次连电脑线刷 | 设置 → 系统 → 系统更新 |
| **修好游戏二次启动没声音** | 彻底解决《QQ 飞车》等游戏第二次打开没声音的问题，游戏全程有声流畅 | 开机自动生效 |
| **充电上限与「真旁路供电」** | 可设 75% / 80% / 85% / 90% 停充保护；支持手动或玩游戏时自动切换真旁路供电——插电玩游戏直接给主板供电，电池几乎零充放，不发烫不伤老电池 | 设置 → 电池 → 充电保护与旁路供电 |
| **下拉「极客面板」与性能浮窗** | 下拉快捷栏新增「极客面板」（可在充电保护页一键添加磁贴），随时开关免 Root 实时浮窗，一行清爽显示帧率、温度、功耗、CPU/GPU 频率与内存状态 | 下拉快捷设置 → 极客面板 |
| **多生态蓝牙耳机弹窗** | 靠近开盖或连接耳机时弹出卡片看电量，支持苹果 AirPods/Beats、三星 Galaxy Buds、谷歌 Pixel Buds，并尝试兼容部分国产老款/公开广播耳机；息屏自动停止扫描，不耗待机电量 | 设置 → 已连接的设备 → 蓝牙耳机弹窗 |
| **高清双摄相机 + 谷歌相册** | 换掉老旧相机和图库，自带支持 1x/2x 光学变焦与画质优化的 Aperture 相机以及 Google 相册，拍照和看图更省心 | 桌面「相机」/「相册」 |
| **屏幕色彩校准与夜间极暗** | 一键切换原厂标准、鲜艳通透、护眼暖色、夜间极暗预设，也支持手动微调屏幕三原色、饱和度、对比度与夜间极暗护眼 | 设置 → 显示 → 屏幕色彩与护眼 |
| **游戏模式全面升级** | 内置常见国产游戏识别，支持右上角**手动添加任意已安装应用**，可按应用单独设省电/均衡/性能档位、分辨率缩放（0.7x–1.0x）与游戏免打扰 | 设置 → 系统 → 游戏模式 |
| **2G + 2G 内存扩展与后台回收** | 默认开启 2 GB 内存压缩 + 2 GB 加密闪存扩展，并可在后台冻结应用时自动把闲置内存压入压缩空间释放可用内存；不喜欢也能在设置里自由调档或一键全关 | 设置 → 系统 → 内存扩展 |
| **单包不到 2 GB · 日常稳用** | 精简冗余重型动态壁纸，整包约 `1.90 GiB`；同时完整继承 Wi-Fi 个人热点稳定开关、95°C 近无温控 + 电池防鼓包保护、四大核满血调度与浏览器正常渲染 | 开机自动生效 |

| 你想做什么 | 直接看这里 |
| --- | --- |
| 第一次给小米 6 刷入，或从旧版线刷升级 | [安装与回退指南（docs/INSTALL.md）](./docs/INSTALL.md) |
| 查看每一版的新增功能和修复记录 | [简洁更新日志（ota/changelog.md）](./ota/changelog.md) · [详细优化清单（CHANGELOG_OPTIMIZATIONS.md）](./CHANGELOG_OPTIMIZATIONS.md) |
| 核对本版在真机上测过哪些项目与完整哈希 | [实机交付报告（DELIVERY_REPORT.md）](./DELIVERY_REPORT.md#优化版-1797776073) |
| 在 Windows WSL2 自己动手从源码编译 | [WSL2 编译与验收指南（WINDOWS_BUILD_GUIDE.md）](./WINDOWS_BUILD_GUIDE.md) |
| 反馈 Bug 或一起提交补丁完善小米 6 | [GitHub Issues](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/issues) · [参与贡献与 PR 规范](#参与贡献与-pr-规范) |

## 下载与安装 / 在线升级

### 本版文件与校验值（`1797776073` · 2026-12-20）

| 文件 | 大小 | SHA-256 |
| --- | ---: | --- |
| [`PixelOS_sagit-17.0-tuned.zip`](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/PixelOS_sagit-17.0-tuned.zip) | 2,035,804,556 字节（1.8960 GiB） | `43019771e55a4d23ae99df250e81ea977f169613599cb4367cda45afa30b4a81` |
| [`recovery.img`](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/recovery.img) | 30,470,144 字节 | `b0b298c159426be6e3419e2a11596a73f5a56e373ed2663aff80cebc308adc14` |
| [`boot.img`](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/boot.img) | 16,371,712 字节 | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |

> [!TIP]
> **只需下载一个完整的 `PixelOS_sagit-17.0-tuned.zip`**（内含配套 `recovery.img` 与 `boot.img`，Release 页面也提供了独立镜像和完整 `SHA256SUMS` 便于直接核对或刷入常驻 Recovery）。**请勿安装 GitHub 自动生成的 Source code 压缩包。**

### 两种升级方式

1. **首次刷入，或从旧版（`1797686751` 及更早版本）升级**：
   - 下载 `PixelOS_sagit-17.0-tuned.zip` 并核对 SHA-256，按 [安装与回退指南](./docs/INSTALL.md) 使用配套 Recovery 刷入。
   - 已运行本项目同签名旧版（`1797686751` / `1797579833` / `1797508722` / `1797490666` / R8）的用户可**直接保留数据升级**（跳过格式化 Data）。
   - 如果希望以后直接在系统里一键自动更新，建议同步刷入本版常驻 `recovery.img`，并在系统更新里打开「更新设置 → 同步更新 Recovery」。
2. **升到 `1797776073` 之后的后续新版本（一键在线 OTA）**：
   - 打开 **设置 → 系统 → 系统更新**，点「检查更新」即可在线下载新版。
   - 校验通过后点击「立即安装」，手机会自动解密准备安装包、重启进入配套 PixelOS Recovery 验签刷入并自动重启回桌面，全程保留用户应用与数据，首次开机自动同步最新版 Recovery。

## 真机实测与注意事项

本版（`1797776073`）已在 6 GB 小米 6（`sagit`）完成 **10/10 全项真机闭环验收**：

- **无人工干预 OTA 升级与 Recovery 自动同步**：通过内置「系统更新」导入本地 2.04 GB 完整包 → F2FS `uncrypt`（`21.06s`，0 AVC）→ 常驻 Recovery 整包 RSA 验签与块刷入（`242.3s`）→ 开机自动执行 `vendor_flash_recovery` 同步常驻 Recovery（`2.35s`，0 AVC），原有应用与 `/data` 完整保留。
- **全部新功能实机验证通过**：硬件屏幕调色与 HSIC 预设（`鲜艳通透` / `护眼暖色` / `夜间极暗` 实测驱动寄存器生效、零 `SecurityException`）、充电保护 4 列功耗遥测与真旁路开关、无空白标题栏的「极客面板」与单行紧凑内存浮窗、多生态蓝牙耳机弹窗（默认权限预授、前台服务稳定运行、4 大生态卡片实时预览）、游戏音频修复（禁用异常 AAudio MMAP 通路）、Aperture 双摄与 Google 相册、2G+2G 内存扩展与冻结后台自动压缩回收。
- **稳定性与安全基线**：保持 `release-keys` 与 **SELinux Enforcing**，全程 **0 崩溃、0 新增 AVC 拒绝**。
- **已知提示**：
  - 32 位老版大型应用（如旧 32 位番茄小说）在 Android 17 + Linux 4.4 无 `userfaultfd` 下易触及虚拟地址空间上限，建议优先安装应用商店 64 位版本（`arm64-v8a`）。
  - 实体通话、移动数据、指纹全场景、支付与设备完整性、整夜超长待机仍欢迎持有备用机的机友反馈实测情况。

## 技术架构、源码与本地构建

- **上游与分支**：上游基于 [PixelOS-AOSP/android_manifest · seventeen](https://github.com/PixelOS-AOSP/android_manifest/tree/seventeen)（锁定提交 [f656916](https://github.com/PixelOS-AOSP/android_manifest/commit/f6569165434bab2e0e5b342d043aa873f66515c4)），设备树与内核从 LineageOS `lineage-22.2` 移植。本仓 `seventeen` 保留纯净基线，默认分支 `seventeen-tuned` 维护优化版。
- **分区与内核约束**：保留原厂静态非 A/B 分区（`system` 5120 MiB、`cust` 承载 `/vendor` 832 MiB、`boot`/`recovery` 各 64 MiB）、`MIUI 9.5.16` / `TZ.BF.4.0.6-00178` 固件断言、VINTF FCM 5、F2FS + fscrypt v1 与 Linux 4.4.302 反向移植补丁链。
- **本版构建指纹**：基于 [checkpoint-phase4-gamemode](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/tree/checkpoint-phase4-gamemode) 与控制仓提交 [4d66153](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4d661535530404e2aabd6ec2a9abd83c9bfa0fdd)，叠加 **58 份 Phase 5 补丁**（18 份公共 + 40 份优化，`series_sha256`：`c68e2128337999662a9bdeb9cd94e58a475a6788584cdb69860890efe808b6d0`）。原生签名包天然小于 2 GiB，无需二次重压。
- **可复现元数据与 OTA 源**：[源码锁定清单](releases/1797776073/manifest.xml) · [发布清单](releases/1797776073/release.json) · [文件摘要](releases/1797776073/SHA256SUMS) · [OTA Feed](ota/sagit.json)（历史版本保留在 `releases/1797686751/`、`releases/1797579833/`、`releases/1797508722/`、`releases/1797490666/`）。
- **关联仓库与编译**：[小米 6 设备树](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned) · [MSM8998 通用设备树](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned) · [内核](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned) · [WSL2 编译指南](./WINDOWS_BUILD_GUIDE.md)。

## 参与贡献与 PR 规范

欢迎提交 Bug 报告、功能建议与 Pull Request，请遵循以下仓库约定以保证构建与真机安全：

1. **目标分支**：所有功能与优化请基于并提交到 **`seventeen-tuned`**（`seventeen` 分支保持纯净基线）。
2. **补丁化工作流**：源码改动请以独立补丁形式放入 `patches/phase5-tuned/`，并按应用顺序登记到 `patches/phase5-tuned/series`；请勿直接修改或提交 `repos/*`、签名私钥（`*.pk8` / `*.pem`）及 `.zip` / `.img` 大文件，也不要改写已发布的 `releases/<id>/` 记录或标签。
3. **提交信息规范**：使用简洁的 Conventional Commits 风格，例如 `sagit: ...`、`fix: ...`、`scripts: ...`、`docs: ...`。
4. **提交前必跑本地门控**：
   ```sh
   python3 -B tools/prepare_refs.py                 # 修改补丁或引用时先校验稀疏参考仓
   python3 -B tools/verify_tuned.py                 # 静态检查、SEPolicy 与宿主回归门控
   python3 -B -m unittest discover -b -s tests      # 全部 Python 单元测试
   git diff --check                                 # 检查空白与补丁格式
   ```
5. **安全底线与真机证据**：保持 SELinux 严格 **Enforcing**（禁止 `permissive`、`SELINUX_IGNORE_NEVERALLOWS` 或未经审查的 `audit2allow`）；保留静态非 A/B 分区、115°C 硬件热复位、PMIC BCL、原厂 GPU 频表与电池充电保护；禁止给 `/data` 添加 `formattable`。涉及系统服务、内核、权限或界面的改动，请在 PR 中附上真实设备验证结果（日志或截图），并按 [PR 模板](./.github/PULL_REQUEST_TEMPLATE.md) 勾选核对项。

## 致谢与维护说明

感谢 [PixelOS](https://github.com/PixelOS-AOSP/android_manifest)、[LineageOS](https://github.com/LineageOS)、[TheMuppets](https://github.com/TheMuppets) 以及小米 6 社区的维护者。各项目保留原有版权和许可。本版本由个人维护，欢迎感兴趣的朋友提交 Issue 与 PR 一起完善。
