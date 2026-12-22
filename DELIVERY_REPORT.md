# 小米 6 PixelOS 17 交付报告

2026-12-22 · Phase 5，最新优化版 **`v17.0.7`（`1797941963`）** 在 `v17.0.6 (1797878565)` 的基础上，彻底根治多品牌蓝牙耳机弹窗协议/生命周期缺陷与小米 6 WCN3990 BLE 主动扫描丢弃 AirPods 4 不可连接广播的问题：**多生态弹窗协议与生命周期全量修复（`0148`）**、**版本号升级 `v17.0.7`（`0149`）**、**WCN3990 `PASSIVE`/`ACTIVE` 双路 5 槽硬件过滤扫描 + Apple AAP L2CAP PSM `0x1001` 精确电量读取（`0150`）** 以及 **Android 17 Mainline `framework-bluetooth` 桩反射调用适配（`0151`）**；原生签名完整包为 `2,035,682,334` 字节（`1.8959 GiB`，低于 GitHub 2 GiB 上限 `106.62 MiB`）。已在 6 GB 小米 6 真机通过内置「系统更新」全自动保留数据升级（F2FS `uncrypt` `21.61s` → 常驻 Recovery 验签刷入 → `vendor_flash_recovery` 自动同步 `2.24s`）并完成 AirPods 4 纯 BLE 开盖实时弹窗与双路 `PASSIVE` 171/171 (100.0%) 广播直通实机验收（系统与调优服务 0 崩溃、0 新增 AVC 拒绝）。

R7 的位图传输故障经 0018 修复。R8 通过签名、安装、分区读回、两次启动、桌面、联网、触控、声音及内存回收检查。优化版 `v17.0.1 (1797490666)` → `v17.0.2 (1797508722)` → `v17.0.3 (1797579833)` → `v17.0.4 (1797686751)` → `v17.0.5 (1797776073)` → `v17.0.6 (1797878565)` → `v17.0.7 (1797941963)` 在同签名链上依次完成保留数据升级与真机验收。

## 优化版 v17.0.7（1797941963）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797941963) · [安装与回退](docs/INSTALL.md) · [更新日志](ota/changelog.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**彻底根治 AirPods 4 开盖不弹/电量缺失问题：真机实测 `PASSIVE` 扫描 171/171 (100.0%) 直通交付、零 BR/EDR 连接下纯 BLE 57 ms 弹出实时电量卡片并 10s 平滑自动关闭，免电脑内置更新器升级与 Recovery 自动同步全绿，系统与调优服务 0 崩溃、0 新增 SELinux AVC 拒绝。**

### 公开单包与校验文件（v17.0.7 / 1797941963）

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797941963/PixelOS_sagit-17.0-tuned.zip) · [OTA Feed](ota/sagit.json) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797941963/SHA256SUMS) · [发布清单](releases/1797941963/release.json) · [锁定源码](releases/1797941963/manifest.xml)

原生签名完整包即为 `2,035,682,334` 字节（`1.8959 GiB`，低于 GitHub 单附件 2 GiB 上限 `106.62 MiB`），**无需 Brotli 二次重压与重签**。`ota_property_files` 为 `metadata:69:327,metadata.pb:464:207`。

| 发布文件（6/6 `SHA256SUMS` 校验通过） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,035,682,334 | `7e6033f6bd364e5b8a0e61aae16f0231debf09446bff3b189dd7f3ed918efb88` |
| `boot.img` | 16,375,808 | `299328aac7df6eca0662c3b119063941e14d0b65665fd483aac294b3f9698b93` |
| `recovery.img` | 30,474,240 | `cbb5fd543f3a280363c9d2f238d7e4c2e3442d9f44492e42655b241bad98a4b5` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 21,194 | `64406990e2f1c91539083304ebb7a3d27e36345ae0a73a0963a63d213ba7fa92` |

### 改造范围、静态门控与编译签名（v17.0.7 / 1797941963）

- **补丁栈与指纹**：源码检查点维持 `010b395`（`checkpoint-phase4-gamemode`），控制仓提交 [f78b713](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f78b7138ca45f786246d5a79ac100c26af00f5f3)，应用 **69 份 Phase 5 补丁**（18 份公共 + 51 份优化，`series_sha256` 为 `2ac91b014ed145d8af77cc1c0e6860eaf598a8590eee59d89079768c397da354`）。相对 `v17.0.6 (1797878565)` 新增 `0148`–`0151` 共 4 份优化补丁。
- **Stage A 离线门控与独立代码审查**：`0148`–`0151` 全部经独立代码审查与漏洞审查清零至 **0 P0 / 0 P1**；`tools/check_earbuds_popup.py`（`javac --release 17 -Xlint:all -Werror` + 全套双路扫描/AAP 反射/协议解析/防抖/生命周期宿主单测）、`tools/check_updater.py`、`tools/verify_tuned.py` 与 `unittest`（127/127）全绿，全部修改 Java/Python 文件严格 `<= 500` 行。
- **Stage B WSL2 编译、单次 `try/finally` 签名与门控**：WSL2 Ubuntu 24.04 原生 ext4 `-j5` 增量构建（`18m44s`，退出码 `0`）并经单次 PowerShell `-EncodedCommand` `try/finally` 解锁签名后自动关闭密钥卷（复核 `KEY_VOLUME_FINAL_STATE=closed`）；通过 `check_partitions`（`boot` 16,375,808/67,108,864、`recovery` 30,474,240/67,108,864、`system` 5,368,709,120 / `e2fsck -fn` `955,959/1,310,720` 块 `72.93%`、`vendor` 872,415,232 / `e2fsck -fn` `115,989/212,992` 块 `54.46%`）、`check_vendor_deps --strict`（64 位 `525` + 32 位 `539` ELF）、`check_target_files_vintf`（FCM 5 + Linux `4.4.302-perf+` + `TZ.BF.4.0.6-00178` + `MIUI 9.5.16`）、WSL2/macOS 双端 CMS 整包验签与 ZIP CRC `testzip()`、`apksigner` SDK 37 平台发布密钥校验（`SagitEarbudsPopup`/`SagitGameMode`/`Updater`，证书摘要 `a8d96deedf…`）、`sagit_graphics.verify_ota`、`check_package_upgrade`（268 原包 + 9 增 + 5 删）、以及相对基线、`1797878565` 与 `1797930408` 的三路径 `check_upgrade` 与 `update_ota_feed.py` 校验。

### v17.0.7（1797941963）真机验收矩阵

| # | 验收项目 | 实机观测证据 | 结论 |
| ---: | --- | --- | --- |
| 1 | **免电脑本地 OTA + F2FS `uncrypt` + Recovery 同步** | 内置更新器验证并导入 `2,035,682,334` 字节签名包 → F2FS `uncrypt`（`496,993` 块，`21.61s`，退出码 `0`，0 AVC）→ 常驻 Recovery 自动验签刷入并在 `202s` 自动开机进入 `1797941963`（`ro.custom.version=PixelOS_sagit-17.0.7-20261222-1219`、`release-keys`、`Enforcing`、`4.4.302-perf+ #5`）；首次开机 `vendor_flash_recovery` `2.239s` 退出 `0`（0 AVC），用户应用、蓝牙配对与 `/data` 完整保留 | **PASS** |
| 2 | **WCN3990 `PASSIVE`/`ACTIVE` 双路 5 槽硬件过滤扫描** | `dumpsys bluetooth_manager` 实证 2 路并发回调（`PHY=1M`、`LEGACY=false`、总计 **5 槽 APCF**、非 `ALL_PASS`、`ScreenOff=0`、0 `onScanFailed`）：Callback A（`SCAN_TYPE=PASSIVE`，4 槽：`76:[7]`/`0xfe2c`/`0xfd2d`/`911`）实现 `171/171 (100.0%)` 广播直通（295 帧累计交付，且 8 分钟刷新周期 `22:15:14 -> 22:15:15` 平滑重建）；Callback B（`SCAN_TYPE=ACTIVE`，1 槽：`117:[]`）无错误并发运行 | **PASS** |
| 3 | **AirPods 4 纯 BLE 开盖弹窗与电量展示（Path 1）** | 零经典蓝牙连接（`Snow的AirPods [ACL BR/EDR:N LE:N]`、`ConnectionState: STATE_DISCONNECTED`）下开盖即触发 `SagitEarbudsPopup` 渲染（`22:15:26.568 -> 22:15:26.625` 首帧绘制 `57 ms`），完整显示实时电量并持续 `10.57s` 后平滑自动关闭；用户实测确认正常；常驻通知保持单一干净 `id=4201` | **PASS** |
| 4 | **经典蓝牙 Apple AAP L2CAP `0x1001` 通道（Path 2）** | Stage A 宿主全套协议/反射/超时/重连/模拟 Socket 单元测试全绿，并由 AOSP 17 源码与真机 `dumpsys package` 实证 `org.lineageos.sagit.earbuds` 具备 `hiddenApiEnforcementPolicy=0` 与 `usesNonSdkApi=true`；本次真机发布前用户选择直接发版（跳过出盒经典蓝牙连接单独采集） | **HOST+RUNTIME VERIFIED**（实机出盒连接留待日常使用反馈） |
| 5 | **SELinux Enforcing、稳定性与核心基线回归** | `getenforce=Enforcing`；`org.lineageos.sagit.earbuds`、`com.android.bluetooth`、`sagit-thermal`（`pid 1461`）、`sagit-game`（`pid 3676`）、`Updater`、`uncrypt`、`vendor_flash_recovery` 与 `system_server` **0 崩溃、0 新增 SELinux AVC 拒绝**；`EdgeBackGestureHandler`（`mIsEnabled=true / mIsAttached=true`，左右 `54px`）零回归，临时刷机包已清理 | **PASS** |

## 优化版 v17.0.6（1797878565，历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797878565) · [安装与回退](docs/INSTALL.md) · [更新日志](ota/changelog.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**编前独立代码审查清零 1 项 P0 + 7 项 P1，免电脑全自动保留数据升级闭环跑通，全部专项 Bug 修复与核心功能真机实测通过，全程 0 崩溃、0 新增 SELinux AVC 拒绝。** 在 6 GB 小米 6 上直接从 `1797776073` 通过内置「系统更新」（`net.pixelos.ota`）本地导入 `2,036,155,850` 字节签名 ZIP，实测 F2FS `uncrypt`（`22.4s`，退出码 `0`，0 AVC）→ 自动重启常驻 Recovery 整包 RSA 验签与块刷入 → `3m14s` 自动开机进入 `v17.0.6 (1797878565)` → 首次开机自动触发 `vendor_flash_recovery` 同步常驻 Recovery（`2.36s`，退出码 `0`，0 AVC），全部用户应用与 `/data` 完整保留。

### 公开单包与校验文件（v17.0.6 / 1797878565）

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797878565/PixelOS_sagit-17.0-tuned.zip) · [OTA Feed](ota/sagit.json) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797878565/SHA256SUMS) · [发布清单](releases/1797878565/release.json) · [锁定源码](releases/1797878565/manifest.xml)

原生签名完整包即为 `2,036,155,850` 字节（`1.8963 GiB`，低于 GitHub 单附件 2 GiB 上限 `106.17 MiB`），**无需 Brotli 二次重压与重签**。`ota_property_files` 为 `metadata:69:327,metadata.pb:464:207`。

| 发布文件（6/6 `SHA256SUMS` 校验通过） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,036,155,850 | `7e22dde0d7799c8d25ad6cfde565c5eed0be4ba9286f419c1c1c06548c804733` |
| `boot.img` | 16,375,808 | `299328aac7df6eca0662c3b119063941e14d0b65665fd483aac294b3f9698b93` |
| `recovery.img` | 30,474,240 | `a9ff363d9b9e063ae96940bd2a43e3eeff6eb270bd8d3db8593272346939eb87` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 19,997 | `516d9fc719449b6096180a1fcd29f5403557f94c992962e368f4c668def1fd6e` |

### 改造范围、静态门控与编译签名（v17.0.6 / 1797878565）

- **补丁栈与指纹**：源码检查点维持 `010b395`（`checkpoint-phase4-gamemode`），控制仓提交 [91f0395](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/91f039509d87e730d963286b3cd4836c643feede)，应用 **65 份 Phase 5 补丁**（18 份公共 + 47 份优化，`series_sha256` 为 `1eaa65d7673b1c7267b4275a90da07b3ca9f4d43c8052311a16bcf3884cd962b`）。相对 `1797776073` 新增 `0141`–`0147` 共 7 份优化补丁。
- **Stage A 离线门控与独立代码审查**：编前由独立多角色代码审查组检出并彻底修复 1 项 P0（WCN3990 不支持 Coded PHY 致 `PHY_LE_ALL_SUPPORTED` 静默拒收）+ 7 项 P1（Type-C 拔线 `bb_lock` / 正常 `usb_plugin` `batt_psy` 通知 / 温控 7 级 1 Hz 写风暴 / AirPods 入耳缓存盒电量误弹 / 合盖重刷延迟 / WCN3990 APCF 9 槽溢出 / `wsl_release` 时间戳 fail-open）；`tools/prepare_refs.py`、`tools/verify_tuned.py`（4 矩阵 SEPolicy、C++ UBSan、Java 17 宿主单测、全部内核回归）与 `unittest`（127/127）全绿，全部修改业务文件 `<= 500` 行。
- **Stage B WSL2 编译、单次 `try/finally` 签名与门控**：WSL2 Ubuntu 24.04 原生 ext4 增量构建并经单次 PowerShell `try/finally` 解锁签名后自动关闭密钥卷（复核 `KEY_VOLUME_FINAL_STATE=closed`）；通过 `check_partitions`（`boot` 16.4/67.1 MB、`recovery` 30.5/67.1 MB、`system` 5,368,709,120、`vendor` 872,415,232）、`check_vendor_deps --strict`、`check_target_files_vintf`、CMS 整包验签、`apksigner verify`（`Updater`/`SagitGameMode`/`SagitEarbudsPopup`）、`sagit_graphics.verify_ota`、`check_package_upgrade`（268 原包 + 9 增 + 5 删 + SDK 37 签名与 APEX 公钥）、相对基线及 `1797776073` 的双端 `check_upgrade` 与 `update_ota_feed.py` 校验。

### v17.0.6（1797878565）真机全项实测矩阵

| # | 验收项目 | 实机观测证据 | 结论 |
| ---: | --- | --- | --- |
| 1 | **免电脑本地 OTA + F2FS `uncrypt` + Recovery 同步** | `1797776073` 内置更新器校验 2.04 GB ZIP 耗时 `31s`；`uncrypt` 22.4s 退出 `0`（0 AVC）→ 常驻 Recovery 自动刷入并在 `3m14s` 自动开机进入 `1797878565`（`ro.custom.version=PixelOS_sagit-17.0.6-20261221-1842`、`release-keys`、`Enforcing`、`4.4.302-perf+ #5`）；首次开机 `vendor_flash_recovery` `2.36s` 退出 `0`（0 AVC），用户数据完整保留 | **PASS** |
| 2 | **`0145`–`0147` 双层版本号与本地时区展示** | 内置「系统更新」界面实测截屏显示 `版本号：v17.0.6 (1797878565)`、本地东八区日期与底部全面屏手势提示条排版清爽 | **PASS** |
| 3 | **Bug 1（`0141`）全面屏侧滑返回与电容键** | `EdgeBackGestureHandler` 实证 `mIsAttached=true / mIsEnabled=true`（`mEdgeWidthLeft=54 / mEdgeWidthRight=54`），`[Gesture Monitor] edge-swipe` 活跃；ADB 左/右侧滑返回（Updater / Settings → Launcher）与用户亲手全场景（桌面/设置/第三方 App/横屏游戏）实测均稳定生效，硬件电容键布局（`synaptics_dsx.kl` / `uinput-goodix.kl`）完好，性能浮窗已注册手势排除区 | **PASS** |
| 4 | **Bug 2（`0142` + `0143`）游戏模式旁路供电拔线与 3 轮恢复** | 连续 3 轮《QQ 飞车》（`com.tencent.tmgp.speedmobile`）进游戏自动切换旁路（`status=4 NOT_CHARGING`）→ 退回桌面 5 秒内自动恢复充电（`status=2 CHARGING`、AICL 自动爬坡、电量计数器回升）；用户真机亲测插线进游戏触发旁路后直接物理拔线，充电状态立即清除不卡死，复插及退游无需碰任何开关自动恢复充电 | **PASS** |
| 5 | **Bug 3（`0144`）AirPods 4 开盖弹窗与 WCN3990 BLE 适配** | `dumpsys bluetooth_manager` 实测确认 `org.lineageos.sagit.earbuds` 运行于 `SCAN_MODE=BALANCED`、`PHY=1M`、**5 条硬件 APCF `ScanFilter`**（匹配 WCN3990 7 个空闲槽位，0 噪声唤醒）；用户真机亲测 AirPods 4 靠近亮屏小米 6 开盖稳定弹出电量卡片 | **PASS** |
| 6 | **核心功能回归与 SELinux Enforcing 审计** | `Aperture` 相机、`DisplayCalibrationActivity` 色彩校准、`BatteryProtectionActivity` 实时遥测（`82% / 37.0°C / 3.85V / -835 mA / 3.2W`）、`GameModeActivity`、内存扩展均零回归；全周期 **0 崩溃、0 ANR、0 新增 SELinux AVC 拒绝**，临时刷机包与测试文件已清理 | **PASS** |

## 优化版 v17.0.5（1797776073，历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797776073) · [新版安装与 OTA 指南](docs/INSTALL.md) · [更新日志](ota/changelog.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**免电脑全自动保留数据升级闭环跑通，10/10 全项真机实测通过，全程 0 崩溃、0 新增 SELinux AVC 拒绝。** 在 6 GB 小米 6 上直接通过内置「系统更新」（`net.pixelos.ota`）导入 `2,035,804,556` 字节签名 ZIP，实测 F2FS `uncrypt`（`21.06s`，`497,023` 块，0 AVC）→ 自动重启常驻 Recovery 整包 RSA 验签与分区块刷入 → 自动开机进入 `1797776073`（总计 `242.3s`）→ 首次开机自动触发 `vendor_flash_recovery` 将 `/vendor/etc/recovery.img` 同步至常驻 Recovery（`2.35s`，0 AVC），全部用户应用与 `/data` 完整保留。

### 公开单包与校验文件（1797776073）

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/PixelOS_sagit-17.0-tuned.zip) · [OTA Feed](ota/sagit.json) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797776073/SHA256SUMS) · [发布清单](releases/1797776073/release.json) · [锁定源码](releases/1797776073/manifest.xml)

本版通过 `0130` 精简重型预装动态壁纸，原生签名完整包即为 `2,035,804,556` 字节（`1.8960 GiB`，低于 GitHub 单附件 2 GiB 上限 `106.51 MiB`），**无需 Brotli 二次重压与重签**，直接发布原生签名产物。`ota_property_files` 为 `metadata:69:327,metadata.pb:464:207`。

| 发布文件（6/6 `SHA256SUMS` 校验通过） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,035,804,556 | `43019771e55a4d23ae99df250e81ea977f169613599cb4367cda45afa30b4a81` |
| `boot.img` | 16,371,712 | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |
| `recovery.img` | 30,470,144 | `b0b298c159426be6e3419e2a11596a73f5a56e373ed2663aff80cebc308adc14` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 17,860 | `bbb7baa6a39a7be809cdfa874ba1163299ae712855189bf5b48be5d9eb575d57` |

### 改造范围、静态门控与编译签名（1797776073）

- **补丁栈与指纹**：源码检查点维持 `010b395`（`checkpoint-phase4-gamemode`），控制仓提交 [4d66153](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4d661535530404e2aabd6ec2a9abd83c9bfa0fdd)，应用 **58 份 Phase 5 补丁**（18 份公共 + 40 份优化，`series_sha256` 为 `c68e2128337999662a9bdeb9cd94e58a475a6788584cdb69860890efe808b6d0`）。相对 `1797686751` 新增 `0125`–`0140` 并更新 `0103`/`0104`/`0106`。
- **离线门控与 OTA Feed 校验**：macOS Stage A 静态/宿主回归与 `unittest`（124 项）全数通过；`scripts/update_ota_feed.py generate` 与 `verify` 交叉校验 `ota/sagit.json`、`ota/changelog.md`、`releases/1797776073/` 及完整 ZIP 字节偏移（`metadata:69:327,metadata.pb:464:207`）全部通过。

### 1797776073 真机 10/10 全项实测矩阵

| # | 验收项目 | 实机观测证据 | 结论 |
| ---: | --- | --- | --- |
| 1 | **免电脑 OTA + F2FS `uncrypt` + Recovery 自动同步** | `UpdateImporter` 导入并验签 2.04 GB ZIP 耗时 `30s`；开启「同步更新 Recovery」（`persist.vendor.recovery_update=true`，0 `updater_app` AVC）；`uncrypt` 写出 `/cache/recovery/block.map`（`497,023` 块）并在 `21.06s` 退出 `0`（0 AVC）；自动重启常驻 Recovery 验签刷入并进系统（`242.3s`）；首次开机 `vendor_flash_recovery` 将 `1797776073` `recovery.img` 写入常驻 Recovery 并在 `2.35s` 退出 `0`（0 AVC）；`ro.build.date.utc=1797776073`、`release-keys`、`Enforcing`、`net.pixelos.build_type=tuned`，全部用户应用与 `/data`（`112G`，已用 `41G`）完好保留 | **PASS** |
| 2 | **`0139` 硬件 LiveDisplay 调色与 HSIC** | **0 `SecurityException`**；`dumpsys lineagelivedisplay` 实时寄存器验证：基线 `hw=[255,255,255]` `HSIC={0,0}`；`鲜艳通透` `HSIC={sat=0.45, contrast=0.25}`；`护眼暖色` `hw=[255,229,193]` `HSIC={sat=-0.10, contrast=-0.05}`；`夜间极暗` `hw=[244,219,183]` `HSIC={sat=-0.15, contrast=-0.10}` + `extra_dim=1/65`；`恢复默认` 干净回滚 | **PASS** |
| 3 | **`0137` 独立 `taskAffinity` 与浅色状态栏打磨** | `GameModeActivity`（`t206`）→ 回桌面 → `BatteryProtectionActivity`（`t207`）独立任务栈互不串页；色彩/充电保护/耳机弹窗页浅色模式下深色状态栏图标清晰 | **PASS** |
| 4 | **`0137` 充电保护 4 列遥测 + 磁贴按钮 + 真旁路** | 4 列遥测（`41.0°C / 4.03V / -101 mA / 0.4W`）间距清晰，底部展示一键「添加『极客面板』快捷磁贴」；真旁路 ON（`status: 4 NOT_CHARGING`）→ OFF（`status: 2 CHARGING`）切换及恢复正常 | **PASS** |
| 5 | **`0137` 无标题栏极客面板 + 单行内存 HUD** | `GeekPanelDialog` 消除空白标题栏并单行显示 `内存 3.9G/5.6G (压缩0.1G)`；`PerfOverlayService` 浮窗单行紧凑渲染 `FPS 11 \| 41.0°C \| 0.2W \| CPU 1.48/2.27G · GPU 257M \| 内存 3.9G/5.6G (压缩0.1G)` 零换行，关闭后干净退出 | **PASS** |
| 6 | **`0140` 多生态蓝牙耳机弹窗 (`SagitEarbudsPopup`)** | 「设置 → 已连接的设备」正常注入「蓝牙耳机弹窗」入口；`/system/product/etc/default-permissions/default-permissions-sagit-earbuds.xml` 预授 `BLUETOOTH_SCAN` / `BLUETOOTH_CONNECT` / `POST_NOTIFICATIONS`（`GRANTED_BY_DEFAULT`）；`EarbudsMonitorService` 开机自启（`isForeground=true`，0 崩溃）；「预览弹窗效果」循环正常绘制 Apple AirPods Pro 2、Samsung Galaxy Buds2 Pro、Fast Pair Pixel Buds Pro 2 与 Xiaomi Buds 4 Pro 四张圆角卡片 | **PASS** |
| 7 | **`0138` 游戏音频无声修复回归** | `aaudio.mmap_policy=1`、`aaudio.mmap_exclusive_policy=1`、`aaudio.hw_burst_min_usec=2000`，`/vendor/etc/audio_policy_configuration.xml` 中 `mmap_no_irq` 为 `0` | **PASS** |
| 8 | **Aperture 双摄与 Google 相册回归** | `Aperture` 正常打开 `Device 0`（0 崩溃），`Photos` 正常打开（0 崩溃） | **PASS** |
| 9 | **内存配置继承与冻结后台 ZRAM 回收** | `MemTotal=5,859,308 kB`、`SwapTotal=2,097,148 kB`（升级保留本机先前配置）、`MemAvailable=1,691,904 kB`；`use_freezer=true`（`freeze_debounce=5000`，`Apps frozen: 57`），`sagit-game-compact` 实机自动触发并在 `35–76 ms` 内以 `0` 退出（0 AVC） | **PASS** |
| 10 | **SELinux AVC、崩溃与现场恢复审计** | `logcat -b crash` **0 崩溃**；全部涉及与新增子系统（`updater_app`、`uncrypt`、`vendor_flash_recovery`、`sagit_thermal`、`platform_app`、`lmkd`、`hal_audio`、`audioserver`、`system_server`）**0 新增 AVC denial**；所有测试临时项恢复干净 | **PASS** |

## 优化版 1797686751（历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797686751) · [新版安装指南](docs/INSTALL.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**同签名优化版从 `1797579833` 保留数据升级至 `1797686751`，写入 `boot`/`recovery`/`cust`/`system` 后，三分区写入数据块 3/3 与公开单包 ZIP 逐块读回完全一致，用户数据完整保留。** 说明：验收现场因外接 USB Hub 约 57 秒周期断连触发 `adb sideload` 中断，现场将公开单包 `PixelOS_sagit-17.0-tuned.zip` 离线解码为纯 `RAW`/`DONT_CARE` 稀疏镜像（`system` 拆分为 9 段可续传稀疏段）经 Fastboot 写入 `boot`/`recovery`/`cust`/`system`（保持 `userdata` 未触碰），随后立即在设备块设备上逐块读回并与公开单包 ZIP 的 `expected_blocks` 核验 3/3 逐位一致；普通用户使用直连稳定数据线按[安装指南](docs/INSTALL.md)执行标准 `adb sideload` 即可，跳过格式化 Data。

### 公开单包与原始签名文件（1797686751）

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797686751/PixelOS_sagit-17.0-tuned.zip) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797686751/SHA256SUMS) · [发布清单](releases/1797686751/release.json) · [锁定源码](releases/1797686751/manifest.xml)

| 公开单包文件（实机写入源包） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,135,430,459 | `74e9a2f44082b7ab5ade91436344653481de64a4540cff8b586d343c53a83340` |
| `boot.img` | 16,371,712 | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |
| `recovery.img` | 30,470,144 | `e80552d36c28c30e710e3cba2d8946124ef4225c1083ba25e795c7c106495d8b` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 13,066 | `f65d1b5661a3a9c0853f947a743bb75fe324af6317ad3b0d99c117fa61f5d388` |

| 本地未重压原件（WSL2 `~/pixelos-17/releases/tuned/`） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,157,346,454 | `b1c3bd1104ae09fb55067c4c01e6bc1a5982487633f9da9e1015842c1575dc53` |
| `release.json` | 13,066 | `342ad91f0efc4b57b172d8ccdbcda94674915c4eec3225c3af6a889b7499f260` |

### 改造范围、静态门控与编译签名（1797686751）

- **补丁与门控**：源码检查点维持 `010b395`（1,243 个工程锁定清单不变），控制仓为 [93be1e0](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/93be1e001d10aa2dc4f621f5eced98b9d8d85a46)，应用 18 份公共补丁 + 24 份优化补丁（共 42 份，`series_sha256` 为 `a66ce3ff91a728eb204418566968824a179cf093e665d12d137b7c6016af1c90`）。新增 `0123-kernel-close-range.patch`（arm64 + compat arm32 `close_range(2)` 系统调用 `436`，标志常量置于既有 `include/linux/fdtable.h`）、`0124-qcacld-release-allocated-mac.patch`（8 处释放/错误路径经幂等 `wlan_hdd_release_adapter_intf_addr()` 归还初始分配 MAC），并更新 `0104`/`0106` 支持 RAM 分档惰性默认策略。构建前 macOS 全量门控 100% 通过：`tools/memory-expansion/check.py` 105/105 场景、`tools/memory-expansion/check_memory_settings.py` 四语言与惰性 IPC 校验、`unittest` 116/116、`tools/verify_tuned.py` 全部检查。
- **构建、官方签名与无损单包重签**：在 WSL2 Ubuntu 24.04 原生 ext4 工作区增量构建（`SOONG_INCREMENTAL_ANALYSIS=false`）并通过 `VERIFY_INPUTS_PASSED 93be1e0` 与官方发布密钥签名。随后将 `vendor.new.dat.br` 以 `brotli -q 11` 无损重压至 `160,128,807` 字节（完整 ZIP 净省 `21,915,995` 字节，小于 2 GiB）并用原发布密钥重签，签名卷经 `try/finally` 立即关闭并复核 `KEY_VOLUME_FINAL_STATE=closed`。WSL2 与 macOS 双端均通过 `compact_ota.verify`、`openssl cms` 整包验签与 `SHA256SUMS` 6/6 校验。

### 升级写入范围与真机块读回（1797686751）

实机保留 `userdata` 写入后，直接从 `/dev/block/bootdevice/by-name/{boot,system,cust}` 逐块读回并与公开单包 `PixelOS_sagit-17.0-tuned.zip` 解码期望比对，3/3 完全一致：

| 物理分区 | 区段 | 块数 | 实机读回 SHA-256（与公开单包一致） |
| --- | ---: | ---: | --- |
| boot | 1 | 3,997 | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |
| system | 32 | 941,880 | `28632c2c5f1ed1ebd247b0db9bc2ee75d7321098dc2d24d1969d5b3cc4f3a59f` |
| cust | 7 | 112,758 | `1c3f750118d57876df591a008e78f2ba65417d7c8e9af8b3ae30bfbdc5682b37` |

### 1797686751 真机全项实测结果

- **系统基线与零回归核验**：确认 `ro.build.version.incremental=1797686751`、`release-keys`、`SELinux Enforcing`、内核 `4.4.302-perf+ #4 SMP PREEMPT Sat Dec 19 22:21:25 +08 2026 aarch64`、`RssAnon` 生效、`cpu_online=0-7`、`core_ctl=0`、HMP `65/45`、`policy4 down_rate_limit_us=30000`、`adreno_idler=N`、`policy4_max=2457600`、`gpu_max=710000000`、原厂 `vendor.thermal-engine` 未启动、`sagit-thermal` / `sagit-game` / `lmkd` 均正常运行、`GLES: Qualcomm, Adreno (TM) 540, OpenGL ES 3.2 V@0490.0`（Ganesh SkiaGL），0 新增 AVC denial。
- **个人热点 6 次连续开关与实况验收**：启用随机 MAC（`MacRandomizationSetting=2`）连续执行 5 轮 `start-softap` / `stop-softap` + 第 6 轮驻留详检，**6/6 全部成功**。第 6 轮实测确认 `wlan2` UP（`f2:46:34:44:ea:d7`、`10.28.236.27/24`）、`hostapd` 与 `/system/bin/dnsmasq`（`dns_tether`）稳定存活并监听 `[10.28.236.27]:53` / `[fe80::...]:53` / `[127.0.0.1]:53` / `[::1]:53`，事件日志输出 `Tethering started successfully`，关闭热点时 `dnsmasq` 响应 `SIGTERM` 干净退出；全程 **0 `EREMOTEIO 121`、0 `Broken pipe`、0 `-ENOSPC` / `No free derived Addresses` / `Releasing non existing MAC`、0 AVC denial**。
- **真机全新默认内存扩展态与设置页验收**：清空 `persist.sys.sagit.zram_gb` 与 `persist.sys.sagit.flash_swap_gb` 后完整重启模拟全新 6 GB 机型开机，验证未设属性时自动生效：`sys.sagit.zram_gb=4`、`sys.sagit.flash_swap_state=active_2g`；`/proc/swaps` 挂载 `/dev/block/zram0`（`4,194,300 kB`, `prio=100`）与 `/dev/block/loop43`（`2,097,148 kB`, `prio=10`），`MemTotal = 5,859,308 kB`、`SwapTotal = 6,291,448 kB`（`6 GiB`），VM 参数自动就位 `extra_free_kbytes=81920`、`min_free_kbytes=16384`、`swappiness=35`、`vfs_cache_pressure=50`；启动 `SagitMemoryExpansionSettings` 确认 `All preferences added, reporting fully drawn`，0 异常、0 AVC denial。

## 优化版 1797579833（历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797579833) · [新版安装指南](docs/INSTALL.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**同签名优化版直接刷入公开单包 `1797579833` 保留数据升级，整包 RSA 验签 `247.0 s` 通过，安装返回 0，三分区写入数据块 3/3 逐块读回一致。** 本次实机验收直接使用了公开下载的单包 ZIP（非仅验证未重压原件）。升级时请使用完整 ZIP，保留常驻 Recovery，跳过格式化 Data。

### 公开单包与原始签名文件（1797579833）

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797579833/PixelOS_sagit-17.0-tuned.zip) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797579833/SHA256SUMS) · [发布清单](releases/1797579833/release.json) · [锁定源码](releases/1797579833/manifest.xml)

| 公开单包文件（实机直接刷入） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,134,152,538 | `2d64a333cb6ce2a6cb277ca1f001cb1336684e1076574f1ca150310fbe193010` |
| `boot.img` | 16,371,712 | `6839a5e1438b95377b6cf0e0bcc702cdef59b5552864ac2cc6449838d5afa874` |
| `recovery.img` | 30,466,048 | `88684b809547f0848faa7b98015b7a96fced2b59e1ad297f6fe4c6ac0d552494` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 12,478 | `452b82e8a6e5724085a005907f01b76c26517fb888f4e46ee788f92cd721bd78` |

| 本地未重压原件（WSL2 `~/pixelos-17/releases/tuned/`） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,156,042,346 | `023c1071b26c1ab94f4f99704d0b154ea09e3652007a254bc038610855542c43` |
| `release.json` | 12,478 | `ab108a8ebc133b81b72b0922fc6367eb6e93cc22a88e5246b13c7c90b28223ba` |

### 改造范围、静态门控与限流构建（1797579833）

- **补丁与门控**：源码检查点维持 `010b395`（1,243 个工程锁定清单不变），控制仓为 [ee5554a](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/ee5554ae53543419a6147ce9f1948b4b28b3e4aa)，应用 18 份公共补丁 + 22 份优化补丁（共 40 份，`series_sha256` 为 `daa24b44f55233237902984b40e5b5f4f3e8c295b4a49cd8e9c7694afa9cfb65`）。构建前 macOS 全量门控 100% 通过：`tools/memory-expansion/check.py` 101/101 场景（含偏移 `loop43` 次设备号 `7:344` 与 `ueventd` 竞态重试）、`unittest` 116/116、`tools/verify_tuned.py` 全部检查。
- **游戏宿主机严格限流构建与无损单包重签**：在 WSL2 Ubuntu 24.04 原生 ext4 工作区使用 `systemd-run --wait` 严格限流（`MemoryHigh=4500M`、`MemoryMax=6G`、`MemorySwapMax=35G`、`Nice=16`、`CPUQuota=240%`、`IOSchedulingClass=idle`、`taskset -c 2,3,4`、`-j2`），单命令增量编译并完成官方发布密钥签名。随后将 `vendor.new.dat.br` 以 `brotli -q 11` 无损从 `182,039,978` 压至 `160,150,170` 字节（净省 `21,889,808` 字节）并用原发布密钥重签，签名卷经 `try/finally` 立即关闭并复核 `KEY_VOLUME_FINAL_STATE=closed`。双端（WSL2 与 macOS）均通过 `compact_ota.verify`、CMS 验签、`check_partitions.py`、`check_vendor_deps.py --strict`、`sagit_graphics` 校验、VINTF 校验与 `check_upgrade.compare`（覆盖 `1797508722 → 1797579833`）。

### 升级写入范围与真机读回（1797579833）

经临时引导 `1797579833` Recovery 推送公开单包 `PixelOS_sagit-17.0-tuned.zip`（`Total xfer: 1.00x`），整包 RSA 验签耗时 `247.0 s`（`whole-file signature verified against RSA key 0`），system 写入 `958,326` 块、vendor 写入 `117,110` 块，`Install completed with status 0.`。重启前 `scripts/verify_sideload.py` 逐块读回 3/3 与主机解码期望完全一致：

| 物理分区 | 区段 | 块数 | 实机读回 SHA-256 |
| --- | ---: | ---: | --- |
| boot | 1 | 3,997 | `6839a5e1438b95377b6cf0e0bcc702cdef59b5552864ac2cc6449838d5afa874` |
| system | 32 | 941,878 | `e1e9073cb9e2bd377788c54448eb6809362eb997eceb10b731bec999653523c7` |
| cust | 7 | 112,758 | `4c0cd32bc3831a3ee38d260cc474b85dbd31b9a2e01b236343a45e8105d7234e` |

### 1797579833 真机全项实测结果

- **Boot 1 默认 `0+0` 态与四模块基线**：确认 `ro.build.version.incremental=1797579833`、`release-keys`、`SELinux Enforcing`、内核 `4.4.302-perf+ #3`；第三方应用列表哈希（`9e50eb639f9cd844…`）与升级前 100% 一致；`/proc/self/status` 实测输出 `RssAnon:` / `RssFile:` / `RssShmem:`（`0122` 生效）；默认 `sys.sagit.zram_gb=0`、`sys.sagit.flash_swap_state=off`、`SwapTotal=0 kB`、`/proc/swaps` 为空、`swappiness=0`、`vfs_cache_pressure=100`、`min_free_kbytes=16384`、`extra_free_kbytes=81920`（`/proc/zoneinfo` 水位总计 `29,321` 页 ≈ `114.5 MiB`）；原厂 `thermal-engine` 未启动，`sagit-thermal` 与 `sagit-game` 运行中，`cpu_online=0-7`、`core_ctl=4/4/en=0`、`policy4_max=2457600`、`gpu_max=710000000`、`adreno_idler=N`、HMP `65/45`（group `85/65`、`init_load=30`）、`schedutil` `500/20000/io=1` 与 `500/30000/io=1`、`cpuset` `foreground/top-app=0-7` `background=0-1`、`stune top-app=10/prefer_idle=1`、窗口模糊关闭、`skiagl` 生效、全 6 个 UFS LUN（`sd[a-f]`）均为 `[deadline]`；所有新增模块 0 AVC denial。
- **Test 2 · LMKD 实杀后台验收（默认 `0+0` 模式）**：连续冷启动 Chrome、64 位番茄小说、抖音、哔哩哔哩、支付宝、Spotify、X、原神 8 个重载应用，日志确认 `lowmemorykiller` 实时击杀高 `oom_score_adj`（985–995）缓存后台（如 `com.google.android.apps.weather` `74084kB rss / 55484kB anon rss, reason: low watermark is breached and thrashing (113%)`、`com.google.pixel.livewallpaper`、`com.follow.clash`、`webview:sandboxed_process0` 等），`dumpsys activity exit-info` 记录真实 `reason=3 (LOW_MEMORY)` 退出；`MemAvailable` 从 `155 MB` 干净回弹至 `442 MB`，全程 **0 内核 OOM-killer、0 ANR、0 KGSL 错误**，四大核持续满血 `0-7 / 2457600 / 710000000`。
- **Test 3 · 独立双开关实测（`2 GB ZRAM + 2 GB 加密闪存扩展` 激活与回退空间回收）**：
  - 开启 `persist.sys.sagit.zram_gb=2` + `persist.sys.sagit.flash_swap_gb=2` 并重启：`sys.sagit.zram_gb=2`、`sys.sagit.flash_swap_state=active_2g`；`/proc/swaps` 同时挂载 `/dev/block/zram0`（`2,097,148 kB`, `prio=100`）与 `/dev/block/loop43`（`2,097,148 kB`, `prio=10`），合并 `SwapTotal = 4,194,296 kB`（`4.0 GiB`）；实际运行时优先使用 `zram0`（已压缩 `43,956 kB`），`loop43` 保持 `0` 写入；VM 自动切换为 `swappiness=35 / vfs=50 / page-cluster=0`；`/data/per_boot` 加密文件已 `unlink` 不可见，`/data` 已用增长 `2,092,888 KiB`（`19,275,608 → 21,368,496`）；`swapon_all` 耗时 `309ms` 且 0 init/loop/swap AVC denial。
  - 随后在设置中切回默认 `0+0` 并正常重启（`44 s` 启动完成）：`SwapTotal = 0 kB`、`/proc/swaps` 为空、`swappiness=0 / vfs=100`，`/data` 已用从 `21,378,788 KiB` 回落至 `19,273,952 KiB`（约 `2.01 GiB` 空间自动彻底回收），`avc_count=0`，`crash` 日志 0 行，`perf-hal-1-0` 防回退复核通过（`hmp=65/45`、`cpu_online=0-7`、`policy4_max=2457600`、`gpu_max=710000000`）。
- **游戏调度与充电温控实测（同模块 1/2/4 代码链实机实测）**：原神自动切入 `performance` 档（HMP `45/30`、`down_rate_limit_us=50000`、`boost=20`、`gpu_min=414 MHz`、`bus_split=0`），`UnityMain`/`UnityGfxDeviceW` 稳跑 CPU 5/6/7 `2.34–2.4576 GHz`，TSENS 79.4°C 仍满血不降频（`memPSI=0.00%`、`ioPSI=0.01%`），退出后自动恢复 `daily` 档；主板 `xo_therm` 43.0°C 实测触发电池 `system_temp_level=2` 并在 41.0°C 滞回恢复 `0`。
- **32 位应用提示**：Android 17 + Linux 4.4 无 `userfaultfd` 下，旧 32 位 `armeabi-v7a` 大型应用（如旧 32 位番茄小说）易触及 32 位进程虚拟地址空间上限触发 KGSL `_get_svm_area -12`；换装 64 位 `arm64-v8a` 版本后 0 KGSL 报错。

## 优化版 1797508722（历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797508722) · [新版安装指南](docs/INSTALL.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**优化版 `1797490666` 直接刷入公开单包 `1797508722` 保留数据升级，整包验签 `244.9s` 通过，安装返回 0，三分区写入数据块逐块读回一致。** 本次实机验证直接使用了公开下载的单包 ZIP（非仅验证未重压原件）。升级时请使用完整 ZIP，保留常驻 Recovery，跳过格式化 Data。

### 公开单包与原始签名文件

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797508722/PixelOS_sagit-17.0-tuned.zip) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797508722/SHA256SUMS) · [发布清单](releases/1797508722/release.json) · [锁定源码](releases/1797508722/manifest.xml)

| 公开单包文件（实机直接刷入） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,139,365,555 | `52b6ffcd27da3aab7ddef39ae66705953d78b2f9923ed74dfd8f1295545844ee` |
| `boot.img` | 16,375,808 | `85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38` |
| `recovery.img` | 30,466,048 | `bd53160e771605cb44d656c651dd6684d62d3862b8e22785a8014e47bcd73432` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 10,243 | `35bf6a7ead6e51beed66af2aa72983afaa5fb8df1b7211b7fd1a2b7e1fc25df4` |

| 本地未重压原件（WSL2 `~/pixelos-17/releases/tuned/`） | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,155,064,959 | `c6a0666663e92c11161370c8a7acf74f3f8803f507765eb1a2c2a4eb700857ac` |
| `release.json` | 10,076 | `4b0cc868bf2ac70c24a62de8b0e187394b99acd05188a2e1faa050d70a9680a3` |

| 导出副本位置 | 目录 |
| --- | --- |
| WSL2 公开单包 | `~/pixelos-17/public-1797508722/` |
| Windows 导出 | `%USERPROFILE%\sagit-export\tuned-69834f7-35bf6a7ead6e\` |
| Mac 刷机目录 | `~/sagit-tuned-69834f7-35bf6a7ead6e/` |

原版 `1797490666` 发布目录已自动保留于 WSL2 `~/pixelos-17/releases/tuned-20261217-204041-055075/`，Mac 仍保留 `~/sagit-tuned-b50b955.qaS9MyPu/` 与 R8 `~/sagit-phase1-e616f14.iVUhd5Dp/` 作为回退与比对依据。

### 故障诊断、修复与限速构建

- **问题根因与修复**：`1797490666` 上反馈 Chrome 无法预览网页、Edge 打开黑屏。真机只读探针确认小米 6 的 Linux 4.4.302 内核仅支持 capability `0..37`（`libcap` `cap_max_bits() == 38`），Android 17 原生应用 zygote（`system/zygote/zygote/src/child_process.rs`）枚举用户空间 capability `0..40` 时，对 `38..40` 调用 `cap_get_bound` 返回 `-1 / EINVAL` 并触发 panic，导致 `zygote-child` `SIGABRT`、浏览器沙箱进程无法建立、GPU 通道超时，并拖慢其他应用启动。控制仓 [69834f7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/69834f75988e4a5436ee70dd2d56dac448476254) 加入 [0114-native-zygote-capability-bounds.patch](patches/phase5-tuned/0114-native-zygote-capability-bounds.patch)，仅在 `cap >= kernel_bits`（且 `kernel_bits > 0`）并收到 `EINVAL` 时忽略，其余所有 capability 权限检查/收回、Seccomp 与 `isolated_app` SELinux 隔离均 fail-closed 保留。
- **宿主机限速增量构建**：在 WSL2 Ubuntu 24.04 原生 ext4 工作区以 `systemd-run` 瞬态服务 `sagit-build-0114-r2.service`（`User=sagit`，`MemoryHigh=4500M`、`MemoryMax=6G`、`MemorySwapMax=30G` 并在 `m pixelos` 90% 阶段将 Swap 上限临时放宽至 `35G`、`Nice=16`、`CPUQuota=240%`、`IOSchedulingClass=idle`，`taskset -c 2,3,4` 并发 `jobs=2`）运行 `./scripts/build_wsl2.sh tuned --resume --depth=1`。全程物理内存峰值 `4.3G`、Swap 峰值 `29.0G`、0 次 OOM，Windows 宿主机物理空闲内存保持在 `6.3–10.0 GB` 区间。服务耗时 `1h 40min 53s` 以退出码 `0` 完成，日志位于 `~/sagit-logs/tuned-20261217-185338-0114r2/` 与 `~/pixelos-17/tuned/build-20261217-185701.log`。
- **补丁与单包重签**：源码检查点维持 `010b395`（1,243 个工程锁定清单不变），控制仓为 [69834f7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/69834f75988e4a5436ee70dd2d56dac448476254)，实际应用 18 份公共补丁 + 14 份优化补丁（共 32 份，`series_sha256` 为 `0a4d80d1dfeff5b7d7d936becbf5dcaad20bd047f6b4bd9bfa8a98bc7998db50`）。为控制单附件小于 2 GiB，在 WSL2 以低优先级无损将 `vendor.new.dat.br` 经 `brotli --quality=10 --lgwin=22` 重压至 `166,342,615` 字节（解码后仍为 `461,832,192` 字节，逐字节 `cmp` 一致），使用低堆上限 Java 参数（`-Xms16m -Xmx384m -XX:ActiveProcessorCount=1 -XX:+UseSerialGC -XX:MaxDirectMemorySize=96m`）和原发布密钥整包重签，结束后立即关闭签名卷并复核状态为 `closed`、无残留构建进程。
- **双端离线校验**：WSL2 与 Mac 均通过 `compact_ota.py verify`、CMS 整包签名、ZIP CRC、元数据偏移、`e2fsck -fn`（system `961,917/1,310,720` 块，vendor `115,976/212,992` 块）、525 个 64 位 + 539 个 32 位 vendor/ODM ELF 依赖检查、ANT 接收器与原签名 GMS APK 校验、`check_package_upgrade.py`（比对 R8 原有 273 个预装包及新增游戏应用的 SDK 37 签名与 APEX 公钥全部匹配）、以及 `check_upgrade.py` 对 R8 → `1797508722` 和 `1797490666` → `1797508722` 的双路径离线检查（`update-binary` 仍为 `7494fb4a…`）。另从已签名 `system.img` 抽出 `/system/lib64/libzygote.dylib.so`（`fc33f00303bb6cca822cee79444f0223ca20d0178ce7be1e98d97e1928a06008`）确认动态导入 `cap_max_bits`。

### 升级写入范围与真机读回（1797508722）

21:00 经 Fastboot 核验 `product: sagit`、`Device unlocked: true` 后临时引导 `1797508722` Recovery，核对增量号、OTA 证书、4 次 `Enforcing`/`netlink_xperm=1`/`servicemanager`/`vendor.health-recovery`、四分区尺寸、两处 `userdata` F2FS 标识（`10 20 f5 f2`）、空 `misc` 与常驻 Recovery 摘要（`486664c0ee2031b118b9b6a1b9a5d6fe9719978f55678389d19866f5c8dcaf5e`）并归档 `pstore`。21:06 推送公开单包 `PixelOS_sagit-17.0-tuned.zip`（`Total xfer: 1.00x`），Recovery 整包 RSA 验签耗时 `244.9 s`（`result 0`），system 写入 `958,314` 块、vendor 写入 `117,104` 块，`Install completed with status 0.`。重启前由 `scripts/verify_sideload.py` 逐块读回如下，与主机解码期望值全部一致，常驻 Recovery 摘要与 `userdata` F2FS 标识未变：

| 物理分区 | 区段 | 块数 | 实机读回 SHA-256 |
| --- | ---: | ---: | --- |
| boot | 1 | 3,998 | `85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38` |
| system | 32 | 941,866 | `9d8c8e0bf69f75712932d593061373e5c6edd2228da24e6c600d0683ed1d4ae4` |
| cust | 7 | 112,752 | `5c2c7f9444ea80f5f2292963f2661b599c2043de853784b69c696634d6415026` |

### 1797508722 浏览器修复与两次开机实测

| 验收项目 | 第 1 次开机（升级后） | 第 2 次开机（正常重启） |
| --- | --- | --- |
| 启动 ID | `e591a47f-ef19-42a1-8bef-47dd4bba330f` | `d4bf5fa0-f72f-46b9-b538-246ccc87a90d` |
| `boot_progress_enable_screen` | `48.001 s` | `23.737 s` |
| `sys.boot_completed=1` | `49.77 s` | 已完成（稳定运行至 `600.95 s`） |
| 观察连续运行时长 | `567.70 s`（约 9.5 分钟） | `600.95 s`（约 10.0 分钟） |
| SELinux / 内核 / ZRAM | `Enforcing` / `4.4.302-perf+` / `3,145,724 KiB` | `Enforcing` / `4.4.302-perf+` / `3,145,724 KiB` |
| `crash` 缓冲区与关键进程 | 0 崩溃；`zygote64`/`zygote`/`zygote_next`/`system_server`/`surfaceflinger` PID 全程稳定 | 0 崩溃；5 项关键进程 PID 全程稳定，采到 55 个冻结应用 |

- **数据保留**：第 1 次开机解锁后，9 个第三方应用清单及 UID 摘要（`276dffa390d4bd6366060e2f35ee24e93f4f3a7563c3b1b490bc05fa49ad1792`）与升级前逐字节一致，`/data` 继续使用 F2FS 与文件加密，Wi-Fi 联网正常。
- **Chrome 网页渲染、滚动与沙箱隔离**：两次开机均实测冷启动 Chrome（第 1 次 `552 ms`，第 2 次 `478 ms`），打开真实网页（包括 GitHub 仓库主页与必应搜索页）并执行滑动滚动，截屏人工目视确认正文、图片及滚动后新内容渲染清晰，无黑屏。进程核查确认 `zygote_next` 正常派生 `com.android.chrome_zygote_native`（`u:r:native_app_zygote:s0:c512,c768`）及 `NativeOnlySandboxedProcessService0`（`u:r:isolated_app:s0:c512,c768`）沙箱渲染进程与 `privileged_process0` GPU 进程，原有 `zygote-child` `SIGABRT`、`Failed to check capability bound` 与 GPU 通道超时彻底消失。
- **Edge 沙箱拉起记录与说明**：第 1 次开机实测冷启动 Edge（`com.microsoft.emmx`，`TotalTime: 2,793 ms`），已进入首次运行向导界面并验证 `zygote_next` 正常派生 `com.microsoft.emmx_zygote_native`（`u:r:native_app_zygote:s0:c512,c768`）以及两个 `isolated_app` 沙箱子进程（`NativeOnlySandboxedProcessService0:edge1` / `edge2`），无崩溃。用户于 21:21 在本机手动卸载了 Edge 并确认无需补装复测，因此 Edge 的网页正文滚动截图未再采集（其与 Chrome 共享同一 `zygote_next` / `NativeOnlySandboxedProcessService0` 路径）。
- **连续冷启动与启动队列**：第 1 次开机连续 3 次强停并冷启动 Chrome（`WaitTime: 285 / 227 / 228 ms`），每次均正常派生新的 `isolated_app` 沙箱进程；紧随其后冷启动设置（`674 ms`）、哔哩哔哩（`3,048 ms`）与 Play 商店（`1,715 ms`）均迅速打开，无启动队列阻塞。
- **其余优化项复核**：两次开机 `tools/probe_sagit.py` 均确认双簇 `schedutil`、内核 `schedtune: sagit local PELT SPC only, no energy model`、`Adreno540v2`、`bbr`、`fq_codel`、`use_freezer=true`（5,000 ms 防抖）、`thermal-engine`、`sagit-thermal`、`sagit-game`、`lmkd` 和 `android.hardware.power-service-qti` 运行正常。Android Thermal HAL 仍为 `Ready: false`。

## 优化版 1797490666（历史版本）

[GitHub Releases](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797490666) · [新版安装指南](docs/INSTALL.md) · [优化记录](CHANGELOG_OPTIMIZATIONS.md)

**R8（`1797460383`）升级到优化版（`1797490666`），安装返回 0，读回与签名包一致。** 升级时请使用完整 ZIP，按保留数据流程操作，保留原 Recovery。公开版请看[安装和回退](docs/INSTALL.md)。构建者可查看[原始验收流程](WINDOWS_BUILD_GUIDE.md#从-r8-升级与故障回退)。

| 位置 | 目录 |
| --- | --- |
| Mac | `~/sagit-tuned-b50b955.qaS9MyPu/` |
| Windows | `%USERPROFILE%\sagit-export\tuned-b50b955-18a0fbdee69f\` |
| WSL2 | `~/pixelos-17/releases/tuned/` |

三个目录的六个发布文件摘要一致。Mac 和 Windows 另有 `SHA256SUMS`。证书是公钥证书，签名私钥仅在本地加密卷中。签名卷已核实关闭，两个临时构建交换设备已撤销。

### 公开下载与校验

[单个完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/PixelOS_sagit-17.0-tuned.zip) · [安装与回退](docs/INSTALL.md) · [校验表](releases/1797490666/SHA256SUMS) · [发布清单](releases/1797490666/release.json) · [锁定源码](releases/1797490666/manifest.xml)

| 公开文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,139,371,852 | `fbb9b81b9be8f6fd8e9c64ac6c163297334127945a8a3ed68f4a5a8ca2e49349` |
| `release.json` | 9,949 | `8d483f116f88933b2f81f50d3a19a68b3981509ad50aed79398806f324e065d3` |

原始签名 ZIP 超过 GitHub 的单附件上限。公开版本在 Windows WSL2 原生 ext4 上仅将 `vendor.new.dat.br` 从 Brotli 质量 6 改为 10，窗口为 22 位，压缩文件从 182,094,867 降至 166,343,162 字节，解码后仍为 461,832,192 字节。采用原密钥和 SignApk 整包签名，构建号、系统和预装签名保持一致。两份 ZIP 的摘要不同，校验表须对应版本。不要混用两份发布清单。

- Windows WSL2 和 Mac 分别执行[单包核验](scripts/compact_ota.py)。CMS 整包验签、元数据偏移、条目和 ZIP 压缩方法通过。15 个条目中除 vendor 数据外，其余 14 个解出后逐字节相同，包含固件检查、安装脚本、更新程序、boot、Recovery 和所有传输表。Mac 另完成全包 CRC 检查。
- 解码后按传输表计算 boot 的 3,998 块、system 的 941,866 块、cust 的 112,752 块，SHA-256 与下方实机读回结果全部匹配。实机安装与两次启动记录对应原始签名包。未再次刷入重新封装的公开 ZIP。
- Mac 端完整静态入口通过，包含 115 项 Python 测试。单包测试覆盖篡改镜像、安装脚本改变、Recovery 缺失、元数据错位、压缩方法错误、容量上限及已有文件保护。
- [主仓](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit)的 GitHub 父仓为 [PixelOS-AOSP/android_manifest](https://github.com/PixelOS-AOSP/android_manifest)。`seventeen` 和 `seventeen-tuned` 均包含上游 `f656916`。设备、通用设备和内核沿用各自的 LineageOS 上游。

### 实机验收使用的原始签名文件

下面是本地原件的摘要。公开版请核对上方的下载校验表。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,155,123,557 | `ff0b943f50a00fe04167d7d19eace7ac23397b4c1e28081bc6692737aebb35dc` |
| `boot.img` | 16,375,808 | `85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38` |
| `manifest.xml` | 295,789 | `408f46a793c04731f7023c5d0bb48c4ee557c7ed438ed1f921a1c064d1f44d7c` |
| `recovery.img` | 30,466,048 | `481b0ed915e96c16a7063fc058ffcea2252f19281e6ce46e9564d307b39f349f` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `release.json` | 9,782 | `18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5` |

### 编译与验签

源码检查点为 [010b395](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/010b395da720b32a61ed34187a5a3d0de5646a59)，发布控制仓为 [b50b955](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/b50b9555aeb222dae7638edd43bfd41dd0ca2263)。设备、通用设备和内核分别为 [393b244](https://github.com/XueHua-s/android_device_xiaomi_sagit/commit/393b24467d6f59b09c8c68d30fc84176fb784ddd)、[bb6c98e](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/commit/bb6c98e2f1348c45efe3234f1d0caf1fd469d80e) 和 [dc94467e](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/commit/dc94467e3d73e8c1a2167da6846936dc5d1a6815)。1,243 个工程中其余版本与 R8 锁定清单一致。发布记录包含实际选择的 18 份公共补丁和 13 份优化补丁。清单指纹为 `47ca8e3bd9bd2146bcafd5f4f81e857e67b705c7fa1e427f990d11eb14373cf1`。

- 最终一轮日志为 `~/pixelos-17/tuned/build-20261217-142116.log`。复用先前的编译输出，boot、系统、目标文件与打包工具三段耗时分别为 28:48、07:39、04:49。15:10:09（UTC+8）签名完成，15:10:57 独立检查完成，两者均返回 0。系统为 SDK 37、`userdebug`、`release-keys`，安全补丁标识为 2026-12-01。
- 系统与 Recovery 证书匹配 R8。Windows WSL2 与 Mac 分别复验 CMS 整包签名、ZIP 完整性、升级脚本和内置 boot。独立 boot 与 ZIP 内的 boot 逐字节相同。boot、Recovery 的内核和编译输出 Image.gz-dtb 一致。
- 依据传输表重建 system 与 vendor，完成文件系统检查。检查覆盖 525 个 64 位和 539 个 32 位 vendor/ODM ELF、BPF 过滤器、电源服务、ANT、GMS、VINTF 和策略文件。vendor 依赖清点不覆盖 `com.android.apex.cts.shim`、`com.android.resolv`、`com.google.android.extservices` 的内部载荷。
- 确认 16 个 V490 库、双架构 Vulkan 版本符号、3 GiB ZRAM、内存扩展控制器、游戏权限、两档温控、LMKD、logd、ART 与 VSync 参数。原厂 thermal-engine 程序及配置、两种架构的 hwcomposer 与 R8 一致。系统加载和双架构图形回归见下方实机记录。
- 对照两套安装清单从签名镜像逐项读取。R8 原有 234 个 APK、12 个 APEX 和 27 个 CAPEX 的包名、声明版本、共享 UID、适用 SDK 的签名均匹配。APEX 公钥及压缩包内层签名相符。[独立复核工具](scripts/check_package_upgrade.py) 从两份签名 ZIP 重建镜像后于 15:21:30 再次验证通过。唯一新增应用为 `org.lineageos.sagit.gamemode`。结果只覆盖系统预装清单，无法据此判断用户私有数据或另行更新的应用状态。

### 升级写入范围

更新程序 SHA-256 与 R8 相同，为 `7494fb4ab8fd4ed16e560d00e747e39204210d5fa808f301efd8a0c3ebe1c7d0`。全量包只更新 boot、system 和 cust，另删除可重建的 `/data/system/package_cache`。两版 `/data` 挂载行完全相同，继续使用 F2FS 和文件加密。无清除或降级标志。已核验原 Recovery、固件和分区状态。用户确认没有新增待备份数据。

16:40:57 从手机读回下列范围，与 Mac 独立解码的签名包 SHA-256 全部一致。每块 4,096 字节，覆盖 boot 镜像长度及 system 和 cust 的 `new` 区段，未覆盖 boot 尾部、`zero` 与 `erase` 区间。

| 物理分区 | 区段 | 块数 | 预期 SHA-256 |
| --- | ---: | ---: | --- |
| boot | 1 | 3,998 | `85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38` |
| system | 32 | 941,866 | `4dc3e204f10b5a6fd20d3bb8e9519eb9a4832d0f36b2815583ebef579a61a1d8` |
| cust | 7 | 112,752 | `1efe5d567fb3ee12fa00a66bc07054409050022e65fbf2915fcf7d8c52cc0041` |

### 优化版升级现场记录

12 月 17 日 16:09，R8 第二次启动已连续运行超过 8 小时 47 分钟。启动标识与关键进程保持不变，崩溃缓冲区为空，用户存储已解锁。16:11 经 Fastboot 临时引导增量号 `1797490666` 的 Recovery。16:18 核实常驻 Recovery 的摘要未变、当前 boot 匹配 R8、固件为 `TZ.BF.4.0.6-00178`，SELinux 为 Enforcing。电量 100%，电池 28°C。核对了四个分区大小、userdata 两份 F2FS 标识及空启动控制块。已在本地校验保存 console、pmsg 与两份 dmesg，dmesg 与原 R6 记录的 SHA-256 分别相同。首次提前进入的 sideload 页面已退出，未传输安装包。

16:33:28 再次进入 sideload 并开始本次唯一传包。整包验签耗时 240.3 秒，结果为 0。Recovery 记录 system 写入 958,314 块、vendor 写入 117,104 块，均符合预期，含置零区段。16:40:21 传输以 `Total xfer: 1.00x` 结束。最后一次安装记录为 `Install completed with status 0`。先前状态 3 对应发包前手动退出的页面。读回后复核原 Recovery 摘要、两份 F2FS 标识、system 与 cust 的 ext4 标识和空启动控制块。16:41:15 发起正常重启。

### 优化版首次启动

- 首次升级后有多批 `dex2oat64` 任务。16:44:28，开机约 190 秒时测得 `sys.boot_completed=1`，启动动画已停止。随后主用户进入 `RUNNING_UNLOCKED`。系统设置完成标志均为 1，观察到桌面恢复与联网验证通过。保留 R8 已完成的设置向导。7 个第三方应用的清单与 UID 摘要、预置测试文件的 SHA-256 均匹配，数据继续使用 F2FS 和文件加密。没有遍历个人文件。
- 第 47.89 至 1,065.64 秒的 145 个样本中，启动 ID 和四个关键进程的 PID 稳定。检查覆盖 system_server、主 zygote64、zygote 与 SurfaceFlinger。kswapd 回收 2,404,958 页，refault 增加 1,083,260，换入和换出分别增加 1,768 和 21,497 页。期间未见致命异常、ANR 或看门狗重启。位图往返 10/10，ARM64 封印与映射保护测试通过。第 1,274 秒重启前最后一次检查中，原启动标识和 system_server 均未变化，崩溃缓冲区为空。
- 内核为 `4.4.302-perf+`，SELinux 保持 Enforcing。编译清单选择 userdebug。真机报告 `ro.build.type=user`、`ro.debuggable=0`、`release-keys`。实际检查以普通 ADB shell 可读范围为限。
- 开机完成后内核记录 zram0 容量从零变为 3,221,225,472 字节，可用交换为 3,145,724 KiB。第 467 秒，38,972 KiB 的交换内容占用 11,660 KiB 物理内存。扩展默认关闭。没有用容量推断开关值或写回故障情况。扩展属性和部分 sysfs 读数受权限限制，开启后的 4 GiB 容量、1 GiB 加密预留、实际回写及关闭后释放另行验收。
- `use_freezer=true`，防抖 5,000 ms，锁屏时采到 11 个已冻结应用。休眠等待与空闲等待为 90 和 105 秒。系统 lmkd 运行，部分与完全停顿阈值属性为 70 和 700 ms。实际休眠、通知延迟、可用压缩算法和低内存误杀仍待专项检查。
- Android 电源服务、原厂 thermal-engine、sagit-thermal 与 sagit-game 均运行。内核温控及核心控制为 `Y` 和 `1`。两次采样中 10 个目标 TSENS 均可读，范围分别为 37.1–41.9°C 和 33.6–57.6°C。Android Thermal HAL 仍为 `Ready: false`。不根据软件读数推断断电点。
- 游戏设置组件和两项权限可用。确认 `GameModeActivity` 实际进入前台，用户确认页面正常。启动日志显示日常 UFS 预读请求为 128 KiB。7 个第三方包均未声明游戏类别，没有使用真实游戏验证三档切换及退出恢复。 另在 WSL2 构建了[离线游戏模式探针](tools/game-probe/README.md)，验证类别、签名和空权限清单，独立于交付 ZIP。
- [2651d94](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/2651d9468c9d24196d9573fc2bce3072f2a06602) 为只读探针增加受限 shell 下的交换和冻结统计。16:49 完整校验通过，包含 110 项 Python 测试。两条内核链各通过 3,600 次影子条目往返、7,200 次 refault 和 14,210 个 PSI 用例。测试工具改动不改变已签名 ROM。

### 优化版正常重启

17:02 经操作者确认执行正常重启。没有重新安装、重置数据或改动扩展开关。两次启动 ID 不同，增量号均为 `1797490666`。以下时间为每次启动的系统运行秒数，不含引导程序耗时。

| 事件 | 从 R8 升级后 | 正常重启 |
| --- | ---: | ---: |
| 首个 ADB 样本 | 47.89 | 19.63 |
| `boot_progress_enable_screen` | 186.499 | 30.419 |
| 首次采到 `sys.boot_completed=1` | 190.42 | 34.00 |
| ZRAM 可用交换空间 | 3,145,724 KiB | 3,145,724 KiB |

重启后再次确认 Wi-Fi 联网、内核调度补丁、SELinux 强制模式、V490 系统合成和 BBR、fq_codel。原厂与附加温控、游戏、lmkd、音频服务均已启动。10 个目标温区均有读数，框架 Thermal HAL 仍未就绪。内核温控开启。位图测试 10/10，ARM64 共享映射保护测试通过。日常配置下未改动游戏模式、扩展和免打扰设置。

开机后第 19.63 至 209.16 秒共 52 次采样，覆盖原 R6 两个故障时段。两套主 zygote、system_server 与 SurfaceFlinger 的 PID 持续稳定，未观察到致命异常、ANR 或看门狗重启。该段为解锁前的观察，未产生新的 kswapd 回收。触摸屏在系统中已注册，音频服务正在运行，操作者试用后未反馈异常。未单独测量触控延迟、音质或扬声器功率。

第二次启动解锁后已确认 `RUNNING_UNLOCKED`、桌面焦点、Wi-Fi 联网、F2FS 和文件加密，7 个应用与 UID 摘要及合成文件均与 R8 一致。核对后已删除测试文件。观察延长至 972.65 秒，共 145 个样本。启动 ID 和四个关键进程未变化，kswapd 回收 906,902 页，refault 增加 239,471，换入 1,789 页、换出 14,216 页。未观察到致命异常、ANR 或系统重新拉起。

### 构建修复记录

07:23:59 在 WSL2 首次启动调优版，控制仓 [7025332](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/7025332)，源码基于 `checkpoint-phase4-gamemode`。使用独立目录 `~/pixelos-17/tuned/source/`，构建并发 5，日志位于 `~/sagit-logs/tuned-20261217-072359-i1nV/`。已核对 1,243 个工程，仅三个设备相关工程切换到优化标签。首次同步时的补丁早于下述三项修复，此轮不能用于刷机。

08:06:10 确认构建图已生成，主动停止初版 bootimage 任务。原构建返回 1，检查脚本因无签名成品退出 13。核实进程退出、工作区锁释放后，08:06:37 以 [352ccec](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/352ccec) 在同一优化目录续建。日志在 `~/sagit-logs/tuned-20261217-080637-ACUc/` 和 `~/pixelos-17/tuned/build-20261217-080741.log`。本轮再核对 1,243 个工程和 16 个图形库，实际选中 30 份补丁。 本轮内核和 boot.img 编译耗时 08:55。产物内核与 Image.gz-dtb 的 SHA-256 均为 `c6c57d5308ad90f4a13fa38e89d1420791dcb0bfdbe5ccf4a438c7f38457f6a7`。14:13:45 在系统编译 97% 时因 Vulkan 接口版本检查失败而结束，构建返回 1，独立检查退出 13，无发布成品。

14:19:30 使用 [b50b955](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/b50b955) 离线续建，日志位于 `~/sagit-logs/tuned-20261217-141930-jRI6/`。WSL2 记录 352,472,838,144 字节可用空间和本次优化版已分配的 142,384,005,120 字节输出。签名卷重新挂载后已比对 R8 证书。14:53:24 和 14:54:13，64 位和 32 位 Vulkan 分别通过 Soong 的 ELF 检查。

[刷机脚本 27d00a9](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/27d00a9920b723e3716a2f5ad8b8833bf4007fd1) 的 SHA-256 为 `a1aab4a9d52bed1711a0c31e57b106ca3e5533e04094c2a3fc7c1e0b3cfefbc4`。已用第六套真实签名包验证，脚本会在连接手机前拒绝再次安装。已通过 69 项离线测试，保留只读检查和确认后的临时引导。

## R8 基线候选

主控 [e616f14](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/e616f14) 继续用 Phase 1 标签，选用 18 份公共补丁。清单 SHA-256 为 `931f6774a130dfbdac4d7cc749178c80d8b157df308d25b67cec61564e3e2df8`。WSL2 于 06:19:53 在原 ext4 工作区增量构建，日志位于 `~/sagit-logs/baseline-20261217-061953-FpLp/`。已核查 1,243 个工程，重新编译 mm/shmem.o 与 mm/mmap.o。独立 boot 编译用时 04:41。

### 位图故障与临时引导

- 06:13:41.024 先在 system_server 的 JavaBinder 日志看到桌面请求触发 `Could not copy bitmap to parcel blob`。这条记录本身没有终止系统。06:13:47.240、06:14:36.049 Google 应用主线程因同一异常退出，06:25:56.960 YouTube 传递 MediaMetadata 时也退出。未把三次应用崩溃计为 Android 或内核重启。
- Android 17 的 `frameworks/base/libs/hwui/jni/Bitmap.cpp` 在允许传 FD 且像素大于 12 KiB 时使用 memfd。R7 的 4.4 内核拒绝 0x16 封印组合并返回 EINVAL。相同匿名文件用旧组合 0x0e 做对照，新的共享只读映射返回 EPERM。可变与不可变位图各测 12,032、12,288、12,544、65,536、262,144 字节。在 R7 上前两档成功，其余 6 例均复现相同异常。
- [0018](patches/phase5-bringup/0018-memfd-future-write.patch) 对应[内核 86e6ad56](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/commit/86e6ad56836b15524b0127a81dbde6cd68e040f6)。在基线和优化版上分别对 7 份内核补丁正向应用、逆向撤销，验证 256 组映射行为及写入、打洞限制。完整静态检查含 79 项 Python 测试。
- 06:28:06 只用 `fastboot boot` 临时加载 16,265,216 字节的镜像，SHA-256 为 `164414faa6ccc0b3d5b02948e3d20b85a27f791e7b59f516be2b0f79b424ec33`。v0 头和内部摘要通过，解压后的 ramdisk 与 R7 一致。内核载荷与新编译 Image.gz-dtb 相同，SHA-256 为 `d3abc40edf6f347c9fc420983b770d7d057c0f20e5f6cb2dfb039c080b13fd38`。启动后确认内核从 #6 变为 #7，系统仍是 R7，SELinux Enforcing，Wi-Fi 已连接并通过联网验证。
- [真机复测](tools/memfd/README.md)使用同一份合成像素探针，修复后 10/10 通过。新增共享只读映射成功，新共享写映射、直接写入、打洞、只读映射提权均被拒绝。ARM64 验证原有映射仍可写，私有改动不污染共享数据。测试程序已从设备移除。此结果不绑定 R8 完整包验收。

第 41.00 至 1,155.93 秒共 131 个样本，system_server、两套 zygote 和 SurfaceFlinger 的 PID 稳定，kswapd 回收增加 252,015 页，refault 增加 23,437。观察到桌面与 YouTube 恢复事件。Google 应用、YouTube 的进程持续存在，未发现新的位图异常、致命崩溃或 ANR。主观音质、完整系统和重启复测另行记录。

### R8 签名与校验

06:44:40（UTC+8）签名构建退出 0，06:45:15 独立检查退出 0。boot、系统、目标文件三次构建分别用时 04:41、07:20、05:01。最终系统和 Recovery 增量号 `1797460383`，SDK 37。WSL2 发布目录为 `~/pixelos-17/releases/baseline/`，R7 已独立保存在 `baseline-20261217-064440-192200/`。Windows 为 `%USERPROFILE%\sagit-export\baseline-e616f14-fb754e8c2023\`。Mac 为 `~/sagit-phase1-e616f14.iVUhd5Dp/`，已生成 `SHA256SUMS`。三处的六份文件摘要一致。密钥卷已确认关闭，构建机临时添加的两个 zram 设备已撤销。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `release.json` | 5,972 | `fb754e8c202360dd83deb9821e53ad3f7d2a2dcb7ac9fa2f86b0c0514b8ec678` |
| `PixelOS_sagit-17.0-baseline.zip` | 2,188,598,043 | `cddccbee0a076079137852af1aff378bdf1c712620b5d4e90fc8d8f9b4af8da3` |
| `boot.img` | 16,265,216 | `133ca5e138da8c3dd7e73d24ea5154dcfe5beb2b2aeb23d0dc57fe12b85e090e` |
| `manifest.xml` | 295,965 | `1fe0ddcb0c18e0c0f57bd9e4469e5bf61c72ea5e2d6f7fd771ac3ac1b9d16f37` |
| `recovery.img` | 30,351,360 | `62a9ebb0006c6a861eba060993b2196f0038f9a615e3a49055f965f4a9742f0e` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |

- 已核对 VINTF、OTA 的整包 CMS、ZIP CRC、版本和固件断言。boot 与临时镜像的内核、解压后的 ramdisk 均逐字节相同。Recovery 使用同一内核，证书与系统一致。boot 字符设备、ANT 的 DEX 和平台签名、Google 原签名与权限覆盖、厂商电源服务、BPF 过滤器、策略、1,061 份 ELF 的 9,313 项依赖均通过检查。
- 从签名包重建镜像，`e2fsck -fn` 通过。system 占用 986,625 / 1,310,720 块，vendor 占用 114,373 / 212,992 块。vendor fstab 的 userdata 为 F2FS、fscrypt v1，未设置 formattable。R7 到 R8 的[保留数据检查](scripts/check_upgrade.py)已通过。更新脚本允许清理 `/data/system/package_cache`，不含格式化、清空 userdata 或写 Recovery 的指令。系统分区副本无法恢复用户文件或应用私有数据。
- Mac 已从签名 OTA 单独解码下表的预期值。07:19:13 真机逐项读回一致。表中只列 `new` 块和 boot 镜像范围，未覆盖 `zero`、`erase` 或 boot 分区尾部。

| 镜像 | 物理分区 | 区间数 | 4 KiB 块数 | 预期 SHA-256 |
| --- | --- | ---: | ---: | --- |
| boot | boot | 1 | 3,971 | `133ca5e138da8c3dd7e73d24ea5154dcfe5beb2b2aeb23d0dc57fe12b85e090e` |
| system | system | 32 | 966,574 | `f6d09d15d340e8e84fa53905ee56404f58476d4f5f0f4b89b122d10ca72d0b6c` |
| vendor | cust | 7 | 111,148 | `3bd8a2f6fcf52ef589e0faf4586182288ab53adca0dbeeb8d46f88d40ab26c4a` |

### R8 保留数据安装

- 临时内核运行至 2,604 秒。延长观察至 2,596.90 秒时已回收 4,743,322 页，原 system_server、两个主 zygote 和 SurfaceFlinger 都持续存活。06:58:07 曾短时采到第二个 zygote64 PID，事件日志将该 PID 绑定为新启动的商店后台进程。原 zygote64 未退出。
- 06:58:01 记录一次第三方应用服务超时，已等待 20,003 毫秒，早于首轮驱动探针启动。06:58:11 该应用主线程在 `wait_on_page_bit_killable`，当时 CPU、内存、I/O 的 PSI some 十秒均值为 66.13%、18.24%、21.85%。06:58:28 该进程因 ANR 退出。没有内核或 Android 重启证据，没有足够证据归因于显卡、PSI 计算或单一应用路径。原始日志仅在本地保存。
- 用户确认没有需另备份的新数据。07:11:34 转入 Fastboot，临时引导 R8 Recovery。核对增量号、签名、电量、分区尺寸、空闲启动控制块与两份 F2FS 标识。在本地保存并逐项比对四份 pstore。两份 dmesg 与上次留存文件完全相同，未计为新故障。
- 约 07:14:33 开始 sideload。整包 RSA 验签用时 170.0 秒，结果为 0。Recovery 记录 `Install completed with status 0`，主机退出 0。读回完成后再次比对 pstore 并确认无排队的启动指令。未格式化、未单刷 Recovery、未变更分区布局。

### R8 两次正常启动

1. 07:19:35 从临时 Recovery 重启。25.819 秒记录开屏，28.84 秒已完成启动。用户确认原有数据仍在、功能正常。74.38 秒时已回收 645,251 页，refault 增加 124,610。原 R6 的 65.51 秒故障没有复现。07:21:08 经用户确认主动发起第二次启动。
2. 第二次启动在 21.041 秒开屏，23.69 秒已完成启动。设备增量号均为 `1797460383`，启动 ID 不同。两次均记录桌面恢复、设置完成、用户加密存储已解锁及 Wi-Fi 联网验证。第三方应用清单摘要、加密状态和合成测试文件与升级前匹配。这些检查无法逐项验证应用私有内容。
3. 两次运行同一位图测试均为 10/10 通过，ARM64 映射和写保护检查通过。两次均已启动电源 HAL、lmkd 与 thermal-engine，SELinux 为 Enforcing。普通 shell 无法直接读取所有 PSI 和交换状态，未调整权限。
4. 第二次启动后第 15.49 至 2,680.36 秒的 350 个样本中，两套 zygote、system_server、SurfaceFlinger 和启动 ID 均稳定。kswapd 扫描 2,306,585 页，回收 1,682,804 页，refault 增加 704,959。两次均超过原内核故障时间，第二次也超过 126 秒的 Android 重启时段。采样结束时 crash 缓冲区为空，保留的事件未出现 am_crash 或 am_anr。未见重复启动或位图传输故障。保留数据升级沿用已完成的设置向导，未重置向导。

### R8 温控基准

第二次启动约 7 至 9 分钟时两次[只读采样](tools/probe_sagit.py)。机型为 Adreno540v2，内核热保护开关为 `Y`，核心控制为 `1`。厂商 thermal-engine 由 init 启动且进程存活，普通 shell 无法直接读取其 init 状态属性。优化策略依赖的 10 个 TSENS 传感器均有数值。首次采样的原始值为 480 至 675，按驱动单位换算约 48.0 至 67.5°C。

Android 框架报告 `HAL Ready: false`，无缓存温度。温区 30 和 31 是 `limits_sensor-00` 与 `limits_sensor-01`，读取温度仍返回 EINVAL。两者不在上述 10 个 TSENS 中。普通 shell 无权读取 KGSL 的最高频率与可用频率表。未降低 SELinux 强制级别，未用软件读数推断硬件断电点，未做过热试验。优化版需要分别复核厂商进程、附加温控进程、传感器和框架接口。

## R7 基线候选

03:43:50 启动的主控 903f2bd 已编出修复内核与 ANT APK。新增检查在 R6 的编译 APK 上检出缺少标志，修复后通过。复查发现 GMS 的文件系统兼容问题，03:53:27 在签名前主动停止此轮，没有安装。核实构建退出及工作区锁释放后，于 03:54:12 在原 WSL2 ext4 工作区增量重试。主控 [407c940](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/407c9405199fe2972c8d80a8e41bbf1fc5c2e5a2)，基线仍为 `checkpoint-phase1-bringup`，选中 17 份补丁。完整兼容清单 SHA-256 为 `9707f8d8c354eccfd0925676ce5d4f577877b82f928a3c96c8a4c35e2c482f68`。已重新核验原机 boot、recovery、system、cust 机外备份，不含用户数据。

### R7 签名与校验

05:02:50（UTC+8）签名完成，05:03:29 通过独立检查。日志在 WSL2 的 `~/sagit-logs/baseline-20261217-035412-sCT6/`，构建和校验分别返回 0。三个编译步骤用时 36:32、15:51、05:50。系统、OTA 和 Recovery 的最终增量号均为 `1797454076`，Android 17、SDK 37、`userdebug`、`release-keys`。不使用编译中途的时间戳。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `release.json` | 5,716 | `b6f1994a63510b9066c396af25f2829552f9b7708b8c1408bf247d12f290901b` |
| `PixelOS_sagit-17.0-baseline.zip` | 2,188,593,986 | `81b5df78f0fe79ded40c55c72b36b956924f2725ef06ef602d7c4862a96cf032` |
| `boot.img` | 16,265,216 | `c48ecc75d2ac2aeef68833461dfbaeb3a0b87e1b64f0cf55a0bae8860acce3b5` |
| `manifest.xml` | 295,965 | `1fe0ddcb0c18e0c0f57bd9e4469e5bf61c72ea5e2d6f7fd771ac3ac1b9d16f37` |
| `recovery.img` | 30,351,360 | `f98086a77089a865e0947267017367e8f8354ead3bfaf460aa2971925b96222a` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |

- WSL2 成品目录为 `~/pixelos-17/releases/baseline/`。Windows 独立导出目录为 `%USERPROFILE%\sagit-export\baseline-407c940-b6f1994a6351\`，原来的 Windows `baseline\` 仍是停用的 R6。Mac 上为 `~/sagit-phase1-407c940.UQvQQGcb/`。三处文件哈希一致，密钥卷已关闭，临时构建用的两个 zram 设备已撤销。
- VINTF、OTA CMS、ZIP CRC、设备与固件断言通过。重建两份镜像后运行 `e2fsck -fn`，system 已用 986,625 / 1,310,720 块，vendor 已用 114,373 / 212,992 块，每块 4 KiB。1,061 个 vendor/ODM 文件的 9,313 项直接依赖检查通过。电源服务、供电过滤器和预编译策略与本次构建一致。
- boot 与 Recovery 的内核载荷 SHA-256 同为 `bf1c85ccfca2ad44fb78aafb688fad376fd4f1f0ed5081f00f788bb84a58e183`。已确认 workingset 和 PSI 目标文件重新编译，未发现 D1 诊断标记。检查了 boot 的四个字符设备节点和签名前后解压的 ramdisk。
- 从签名包还原的 ANT 使用平台证书。DEX 哈希由 `51af52e3…` 变为 `3222eacc…`，已核对两个广播注册点。Play 服务 APK 保持 Google 签名、内容哈希及版本码。已验证 product 权限和用户类型覆盖，旧 EROFS 容器和对应的独立更新配置均未装入。
- 05:18:45 通过 Fastboot 临时引导 R7 Recovery，传输与启动均返回 OKAY。切换前已再次比对四份 D1 pstore 与本地备份，确认两处 F2FS 标识、物理分区尺寸和空闲的启动控制块。

主控 [ea4cc34](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/ea4cc34) 增加了[只读安装核验](scripts/verify_sideload.py)。完整静态校验含 79 项 Python 测试，均通过。该工具未改变本次签名产物。

### R7 真机安装

05:22:10 观察到 R7 Recovery 已启用 ADB。预检通过，增量号与发布证书匹配，SELinux 为 Enforcing，电量 100%。05:31:21 在原 USB 端口检测到新的 sideload 连接。Recovery 记录整包 RSA 验签耗时 197.7 秒，结果为 0，随后更新 system 和 vendor，最终记录 `Install completed with status 0.`。电脑端返回 0，显示 `Total xfer: 1.00x`。此次更新脚本只写 boot、system 和 cust，不含格式化或写入 userdata 的指令。

05:37:06 用同一次临时 Recovery 完成读回。boot 在独立镜像长度内逐字节参与哈希，其他两项按转移表 `new` 顺序计算 SHA-256，不含 `erase` 和 `zero`。三项均与 Mac 从签名包独立计算的摘要相同。复核时没有待执行的恢复或清数据命令，两处 F2FS 标识仍在。另存四份 pstore 并逐份核对设备端哈希。

| 镜像 | 物理分区 | 区间数 | 4 KiB 块数 | 读回 SHA-256 |
| --- | --- | ---: | ---: | --- |
| boot | boot | 1 | 3,971 | `c48ecc75d2ac2aeef68833461dfbaeb3a0b87e1b64f0cf55a0bae8860acce3b5` |
| system | system | 32 | 966,574 | `2eaf2068cd9d29a8e63336972a74aac5150eaa7abcf55f16c7726198b6cb38e1` |
| vendor | cust | 7 | 111,148 | `01101f7bed23911103c0906f9c40715a49a2375d6100083c6316cf77e2151714` |

05:38:28 同内核的临时 Recovery 已运行 1,179.79 秒。读取 `/proc/vmstat`，kswapd 共扫描 1,005,695 页、回收 687,486 页，`workingset_refault=1793`。内存 PSI 可读，some 和 full 的累计值分别为 228,152 与 57,195 微秒。当前 dmesg 中未发现原断言、Oops 或内核 panic。此环境的 SwapTotal 为 0，仍需在正常 Android 系统复测回收和稳定性。

### R7 两次正常启动与回收

1. 05:54:42 从临时 Recovery 进入系统。用户经过设置向导，开启 USB 调试并确认功能正常。桌面恢复事件、`device_provisioned=1`、`user_setup_complete=1` 与 `sys.boot_completed=1` 均已记录。开机第 828.23 至 1,024.18 秒共 24 个样本，system_server PID 持续为 1939。kswapd 回收增加 165,997 页，refault 增加 55,918。未观察到致命异常。Wi-Fi 经 wlan0 访问测试获得 HTTP 200 和 204，另一路 Google 探测曾断开。
2. 06:12:10 主动发起第二次启动，20.285 秒记录开屏，30.78 秒已完成启动。Wi-Fi 连接后通过系统联网验证。开机 13.26 至 878.16 秒的 102 个样本中，启动 ID 不变，system_server、zygote64、SurfaceFlinger 启动后 PID 稳定。kswapd 回收 1,453,302 页，refault 增加 563,464。第 929 秒为测试 R8 主动重启。两次均未发现原内核断言或 ANT 服务循环。应用崩溃见上方 R8 故障记录。
3. 运行时属性显示 user、release-keys、文件加密及 Enforcing。普通 shell 无法直接读取内存 PSI，使用 vmstat 计数。已确认 LMKD、厂商电源服务与 thermal-engine 在运行，10 路目标 TSENS 可读，抽样范围 36.8 至 41.3 °C。框架报告 Thermal HAL 未就绪，两个 limits_sensor 节点读温度返回 EINVAL。该限制仍需追踪，未关闭任何硬件保护。触控、声音以用户反馈为依据，未逐个量测音频通路。

## 已停用的第六套签名基线

Windows x64 上的 WSL2 于 00:06:31 开始增量构建，01:19:59 完成签名，01:20:31 完成成品检查。时间均为 UTC+8。以 `checkpoint-phase1-bringup` 为基础，由主控 [677771b](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/677771b203662f90cfd35ed4156787aebd98bfcf) 应用 13 份兼容补丁。补丁集 SHA-256 为 `741a9848de5d39b005d45f0182cd03861f14b27c6433879268f578cd27a5b71a`。系统、OTA 与 Recovery 的增量号均为 `1797440888`。系统为 Android 17、SDK 37、`userdebug`、`release-keys`。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 2,213,253,653 | `798376608e2146efef6b9ab35de7e2500c4768c2072dfc8c6a3c6ba3fc33260c` |
| `boot.img` | 16,265,216 | `0e81d8dcbaf4fd3698afb340fce4c2b7ad379c0cbc7161307603b2d2d6467275` |
| `recovery.img` | 30,351,360 | `9c85179db78e280f6604530cdd1d6d2a89317814ea105740bc5fc689dd8bbf1a` |
| `release.json` | 4,680 | `e877805f17f1c24bc6c594492831e9a14709ded5cbaca72a15ba47d733fca5f3` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `manifest.xml` | 295,965 | `1fe0ddcb0c18e0c0f57bd9e4469e5bf61c72ea5e2d6f7fd771ac3ac1b9d16f37` |

- **签名和交付**　已核对 WSL2 的 `~/pixelos-17/releases/baseline/`、Windows 的 `%USERPROFILE%\sagit-export\baseline\` 和 Mac 上的刷机文件。整包 CMS、ZIP CRC、VINTF 与设备、固件断言检查通过。签名密钥卷已关闭。
- **镜像**　按签名包的转移表重建 system 和 vendor，均通过 `e2fsck -fn`。按 4 KiB 块计，system 已用 969,652 / 1,310,720，vendor 已用 114,373 / 212,992。第五套与第六套的 boot 完全相同。第六套 Recovery 和 boot 包含的内核及设备树 SHA-256 均为 `89a4aa28bee30d9abe42b2854b8611e840d2bb9f3862631a9112f9de14f6520f`。包内供电事件过滤器、预编译策略和电源服务分别与本次构建产物逐字节一致。
- **电源服务**　新版 `android.hardware.power-service-qti` 的 SHA-256 为 `8106ee807f539cfbc294561a62453dfc46f42bde58b1844fb702943ecb5d99c9`。已核对 13 项直接依赖和 129 个强导入符号。相同的真机临时环境中，旧程序报告缺少显示库，新程序的 `linker64 --list` 返回 0。对 1,061 个 vendor 和 ODM 文件的复查中，9,313 项直接依赖全部找到。仍需在正常系统检查服务注册和运行状态。
- **安装准备**　已再次核对原机 boot、recovery、system 和 cust 四份机外备份的 SHA-256。这些备份不含个人数据。刷机包沿用原有分区布局，更新脚本不含清除 userdata 或单独刷写固件的指令。01:49:43 通过 Fastboot 临时引导第六套 Recovery，传输和启动均返回 OKAY，约 9 秒后 USB 出现 ADB 接口。

### 第六套真机安装

01:55 启用 ADB 后，核对了临时 Recovery 的产品名、版本、证书和分区。SELinux 为 Enforcing，四个 Binder 节点的标签符合预期。两处 userdata 超级块都带有 F2FS 标识，未见待执行的恢复或清除命令。电池电量为 100%。

02:01 第一次切换到 ADB 更新。Mac 的 USB 日志记录了设备重新枚举，以及 ADB 打开接口时遇到占用。Recovery 在等待 minadbd 约 300 秒后超时，电脑端在预检过期后退出。此前两次未传包的菜单操作均记录为 `status 3`，没有进入包验证和写入。02:08 重新连接并在同一次临时启动中复查版本、证书、服务与分区。02:11:02 检测到相同产品和 USB 端口上的新 sideload 连接。

手机端完成整包 RSA 验签，用时 160.3 秒，结果为 0。随后依次更新 system、vendor，最终记录 `Install completed with status 0.`。电脑端显示 `Total xfer: 1.00x`。使用同一套 Recovery 读回 boot 镜像长度内的全部内容，并按 OTA 转移表中的 `new` 指令顺序读回 system 的 32 段和 cust 的 7 段数据。三项结果与签名包一致。读回范围不含 `erase` 和 `zero` 指令对应的块。

| 镜像 | 物理分区 | 4 KiB 数据块数 | 读回 SHA-256 |
| --- | --- | ---: | --- |
| boot | boot | 3,971 | `0e81d8dcbaf4fd3698afb340fce4c2b7ad379c0cbc7161307603b2d2d6467275` |
| system | system | 949,601 | `d365df7af62e6a699b05ecc800256cb2a81129826041f59a51d0a5830addd0e4` |
| vendor | cust | 111,148 | `125a0e885b53073d08ef6944bea8220bafca56425a93bbb5bc658db4d1ad02b4` |

02:15:08 完成比对。核实 userdata 保持 F2FS，system 与 cust 为 ext4，未见待执行的恢复或清除指令。02:15:16 正常重启进入系统启动流程。本轮没有清除数据、单独写入 Recovery、变动固件或修改分区表。安装成功和内容一致只证明写入结果。还需验证系统完成启动及四项基线功能。

### 第六套进入设置后的重启

02:17:11 和 02:18:03 先后检测到同一台手机以 Android 设备模式连接，连接编号发生变化。系统拒绝 ADB shell，无法从这两次连接读取启动时长和 `sys.boot_completed`。仅凭 USB 断开和开机动画无法区分整机重启与 Android 框架重启。02:19:59 用户切入 Fastboot 后，临时引导了与第六套匹配的 Recovery。

#### R6 的两组故障证据（2026-12-17）

在临时 Recovery 中导出 console、两份 dmesg 和 pmsg，四份 SHA-256 均与设备一致。旧临时目录三份副本也与本次导出一致。原件只保存在本地。只读、禁用日志回放挂载 userdata 后，tombstones 目录为空，ANR 和系统目录的文件名仍加密，已卸载。

- 两份 dmesg 在 65.512720 秒记录同一处 radix-tree.h:259 断言，PID 140 的 kswapd0 在 __delete_from_page_cache 出错。不能按两次崩溃计数。0014 修正影子条目的低位标志，旧代码在两个基底均可复现 tag=3。尚待真机回收压力复测。
- 另一次启动的 console 保留了七轮重拉起。首个可见事件是 81.473 秒 init 开始启动 bootanim，81.478 秒可见 SurfaceFlinger 的启动请求，81.485 秒 wpa_supplicant 正常退出，81.552 秒主 zygote 收到 SIGKILL，81.801 秒副 zygote 收到 SIGKILL。主 zygote 随后在 96.673、114.241、131.506、146.625、165.443、187.584 秒再次收到 SIGKILL。七轮均先有 SurfaceFlinger 请求。源码中窗口管理器 Binder 死亡会触发重播动画，system_server 终止会触发 zygote 自发 SIGKILL。还缺少首次退出码和异常栈。
- pmsg 解析到 4,296 条完整记录，首尾相隔约 4.71 秒，末轮 bootanim PID 22410 与 console 一致。没有 crash 缓冲区记录。RescueParty 正在尝试 ALL_DEVICE_CONFIG_RESET，未证明是首次异常，也没有证据表明发生了恢复出厂设置。PSI 截断另行修复，未发现它导致上述任一次故障的证据。

WSL2 复核了主控 a67a1eb 和基线 ae412bd1。上次隔离构建的源码与 R6 内核仅 mm/workingset.c 不同，0014 可反向检查，配置与原件一致。compile.log 结束于 Image.gz-dtb，SHA-256 为 `c96faa72f8ad6cba1037458feea993fa984bcc9bfadee18b3508ac652fe68a3f`。此文件是内核载荷，不能直接刷入。仅诊断时保留 0014，避免同时引入 PSI 变更。

#### D1 临时诊断已复现循环，基线未通过

WSL2 的独立目录 `~/sagit-logs/r6check.q0Kvmdei` 保存本轮源码、配置、diag.log 和打包脚本。诊断内核沿用 0014 与原配置，记录 system_server 和 zygote 主线程退出码，并在首次 system_server 主线程退出后停止覆盖 pmsg。该取证行为会丢失后续消息，不进入发布补丁链。临时 ramdisk 在解锁设备上请求 `ro.config.crashrecovery.disable_factory_reset=true`，仅针对 RescueParty 的清除数据路径，实际加载尚待验证。未改变 ADB 认证或 SELinux。

| 仅供临时引导的文件 | SHA-256 |
| --- | --- |
| `diag-0014.img`（带退出记录） | `282c212d9ba68e91d0b42391d0b2c4c65a7ff6a24bba06322be6795c5bb39b70` |
| `guard-0014.img`（无退出记录） | `05322a17a754912d51edda1c6890be90ed6a067ecdee88a793b5d32de8d434ed` |

已核对镜像解包后的内核、ramdisk、启动参数和 Mac 副本哈希。再次只读核对 boot 前 16,265,216 字节，仍为 R6。

2026-12-17 03:26:08（UTC+8）通过 Fastboot 临时引导 `diag-0014.img`，传输和启动均返回 OKAY。操作者观察到进入桌面后又回到开机画面并循环。03:26:31 到 03:31:29 的 USB 采样中未观察到设备重新枚举，直至操作者按键进入 Fastboot。Android 侧普通 ADB shell 和文件同步均返回 `closed`，仅受限的 tradeinmode 命令有响应。未取得 boot ID、uptime 或 `sys.boot_completed`，不能用 USB 现象判定退出原因。

03:31:34 再次核实机型与解锁状态，临时引导已核验的配套 Recovery。未重新安装 R6。已启用 ADB，四份日志已在本地逐项核对 SHA-256。尚未通过持续运行、再次启动、内存回收、Wi-Fi、触控和声音验收。未触发优化版构建。

#### D1 取证结论与修复

- 两份 dmesg 哈希与先前 R6 记录分别一致，属于留存的同一次崩溃。D1 的新证据来自 pmsg 和 console。首次系统进程退出前，pmsg 保留了 3,159 条完整记录，其中 crash 缓冲区有一条。PID 1946 的主线程创建 `com.dsi.ant.server.AntService` 时抛出 `SecurityException`。在 `AntService.java:753` 注册的接收器包含非系统广播，缺少导出标志。服务清单指定 `android.uid.system` 和 `android:process="system"`，异常发生在系统进程内。
- console 的首段已被覆盖。后段保留七轮 `system_server` 主线程 `exit=9 group=9`。以其中第一轮为例，206.345 秒系统进程退出，206.675 秒记录 SurfaceFlinger 请求启动动画，206.737 秒主 zygote 收到 SIGKILL，207.019 秒副 zygote 收到 SIGKILL。这个顺序与 RuntimeInit 的致命异常退出路径和 zygote 的子进程退出处理相符。后七轮没有逐轮 Java 栈，不能用它们替代首次异常记录。
- [0016](patches/phase5-bringup/0016-ant-private-receiver.patch) 只将同 UID 的 ANT 启停请求接收器设为 `RECEIVER_NOT_EXPORTED`，保留独立的受保护蓝牙状态广播、原服务及 HAL。未修改系统广播权限检查。未发现 PSI 引发这次崩溃的证据。
- R6 包管理器记录缺少 `com.google.android.gms`，D1 也报告找不到该包。已核实 Google 主包位于 `com.google.android.gmssystem.prodvic.apex` 的 EROFS 载荷内，当前内核无 EROFS 支持。仅检查外层插件目录不能确认 Play 服务可用。[0017](patches/phase5-bringup/0017-sagit-gms-core-apk.patch) 从锁定的 PixelOS APEX 提取原签名 APK，版本码 261136035。宿主上已核实 Google 签名、对齐与压缩方式，product 已覆盖 APEX 的 136 项权限和三类用户配置。此方案不使用该模块的 APEX 更新通道。Play 服务更新、Play 商店登录和认证需分开验证。

## 优化版内存扩展

[183a40f](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/183a40f961414aea593fd203334bfa78811879ea) 增加[内存扩展](docs/phase2.md#设置里的内存扩展)。仅优化版有此开关，默认关闭，启用且后端就绪时预留 1 GiB 加密空间。开关操作均在重启后生效。优化版会等到系统报告启动完成后才配置 ZRAM，包含关闭扩展的情况。

最初六份补丁曾按固定基底叠加、撤销并比对 Git 树。四组策略静态检查通过，三个内核文件在三种开关组合下通过 ARM64 语法检查。后续 [75fb711](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/75fb711) 修正状态写入失败后误报，增加游戏投票过期与用户隔离补丁。[352ccec](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/352ccec) 更新 0106 并加入 0111 和 0112。加入 0113 后完整清单指纹为 `47ca8e3bd9bd2146bcafd5f4f81e857e67b705c7fa1e427f990d11eb14373cf1`，其中 18 份公共补丁和 0101 至 0113 共 13 份优化补丁适用于本机。

完整静态入口已通过 108 项 Python 单元测试、91 个初始化模拟场景、四种语言的设置页、259 项内核源码与边界断言和 690 项读写模型断言。已复核启动完成时先执行 swapon_all 再启动调参脚本。0106 的状态属性缺失时显示无法确认。游戏测试覆盖服务重启、投票缩时、取消和重投失败、后台用户退出和当前用户清理。主机 json-c 的构建目标版本高于本机链接目标，测试正常退出。签名镜像已核对，尚待[真机验收](docs/phase2.md#验收内存扩展)，未测量耗电、温升或帧率。

## 调度生效检查

R8 两次启动均记录 `schedtune: disabled!`。内核未发现可用的调度能耗模型，HMP 又筛除了本地无标志的 PELT 更新。优化版原先增加的分组数量无法单独解决这两处条件。[0111](patches/phase5-tuned/0111-sagit-schedtune-spc.patch) 在此机型和配置下为本地正在运行的普通任务提供利用率补偿。保留原调频与限频约束，未启用 EAS 或 `prefer_idle`。

实际 arm64 配置下 5 个调度源文件通过 Clang 检查。主机回放覆盖 901,887 组采样，核对容量边界、多任务、退出和初始化条件。优化版开机日志确认 `schedtune: sagit local PELT SPC only, no energy model`，两簇均使用 `schedutil`。应用优化期间采到小核 1,555,200 kHz、大核 2,457,600 kHz。此单次采样不能证明特定任务的补偿量或游戏提升，仍需分组、调频和温控的关联轨迹。

## 优化版图形驱动

2026-12-17 以 [3db6152](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/3db6152) 固定同平台 Pixel 2 的 16 个图形库，双架构文件共 36,052,572 字节。WSL2 重新下载的所有文件与测试所用文件相同，Android 17 的 ELF 校验覆盖这 16 个文件及 18 个相关组件。基线 40 个图形文件仍按原清单校验。GPU 继续使用原厂频率表和温控。

在 R7 加临时 R8 内核上，系统使用 V415 和 Vulkan 1.1.87，只有 64 位 Vulkan。07:02:44 至 07:02:46 的[独立进程测试](tools/gpu/README.md)分别在 32 位和 64 位加载 V490 和 Vulkan 1.1.128。两边均通过 32 帧着色器逐像素检查和 65,536 字节 Vulkan 写入读回。手机临时文件已移除。

优化版安装后，SurfaceFlinger 实际加载 Adreno 540 OpenGL ES 3.2 `V@0490.0`，`cmd gpu vkjson` 返回 Vulkan 1.1.128，驱动号 `0x801ea000`。32 位、64 位探针均从已安装的 vendor 路径加载对应库，分别通过 32 帧、每帧 4,096 像素的 GLES 比对和 65,536 字节 Vulkan 写入读回，随后删除探针。保持原厂频率表。当前 shell 无法读取 KGSL 最高频率。不据此声称该驱动为所有来源中的最新版，也没有游戏帧率和长时稳定性结论。

[7025332](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/7025332) 加入签名 OTA 的 vendor 重建与逐项校验。在 WSL2 通过 13 项图形测试。包含 V490 的合成 ext4 通过，原始 R8 ZIP 被优化版检查识别出旧 HAL。未改变 R8 的验收指纹。

### Vulkan 链接复核

系统编译使用的 LLNDK 接口库原先省略了版本号。独立检查使用实际系统库，两者输入不同。V490 的两套 Vulkan HAL 都引用 5 个带 `LIBNATIVEWINDOW` 版本的 AHardwareBuffer 符号。分别用两个架构的编译期接口库重放，原检查器均返回 2。实际系统库则均返回 0。

[0113](patches/phase5-tuned/0113-nativewindow-version-vendor-stubs.patch) 仅在优化树恢复 `libnativewindow` 的 LLNDK 版本脚本。用同一份 stub.o 和生成的 stub.map 重链接后，两个架构均保留原 55 个导出名称，两次检查均返回 0。未关闭 ELF 检查、改写驱动或增加系统 API。此修改影响优化树内依赖 libnativewindow 的 vendor 链接，已通过完整构建和签名镜像复核。两个架构各 5 个带版本的导入均与编译接口库及签名系统库匹配。

## 开机动画与电源服务

第五套在 23:42 正常重启，约 15 分钟后仍显示动画。随后经 Fastboot 临时引导同版 Recovery，核对产品、增量号及发布证书，保存了内核与 Android 两段崩溃记录。原始记录仅保留在本机。

- Android 留存的 4,565 条记录中有 30 条相同的致命链接错误。`android.hardware.power-service-qti` 缺少 `vendor.qti.hardware.display.config-V12-ndk.so`。内核日志中 `vendor.power` 有 38 次以状态 1 退出的记录。系统主线程停在 `PowerManagerService.nativeInit`，看门狗记录了 67 秒阻塞并终止系统进程。
- [检查程序](tools/check_vendor_deps.py)从实际打包清单筛选出 538 个 32 位、523 个 64 位的 vendor 和 ODM 程序及库，9,314 条直接依赖与 `readelf -dW` 逐项一致。唯一缺失的是上述 64 位库。扫描不覆盖 4 个未展开的 APEX、动态加载和符号版本。
- [0013](patches/phase5-bringup/0013-power-use-sagit-panel-rate.patch) 针对 msm8998 的 HIDL 显示栈，用小米 6 两款面板共有的 60 Hz 初始化刷新率列表，移除该分支对未随包安装的 AIDL 显示客户端的依赖。保留 IPower、性能提示会话、游戏接口和其他平台的动态查询。主控 [677771b](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/677771b203662f90cfd35ed4156787aebd98bfcf) 已核验补丁可应用于基线与优化版。
- 在第五套 Recovery 的 tmpfs 中，用 18 个库和旧版电源程序运行 `linker64 --list`，重现同名库缺失。检查未启动第二个 HAL 进程，未写入系统分区。该检查只涉及所给库集的链接，仍需在正常系统核对 IPower 注册、系统服务稳定性和硬件功能。
- 音频已加载 primary 接口，存在其他音频配置告警。网络日志出现 CONNMARK 警告，实机内核启用了对应目标和匹配模块。仍需确认双栈规则、Wi-Fi 关联、地址获取、DNS 和实际播放效果。

[刷机脚本 f00e1fb](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f00e1fb39f985ca21905431df0fc613d6b981e86) 的 SHA-256 为 `1e636d45cbb7096ba84629bded2d519520779711537fc912006ed47daca36528`。它拒绝前五套卡刷包，保留只读检查和确认后的临时引导。

## 已停用的第五套签名基线

Windows x64 上的 WSL2 于 2026-12-16 22:15:29（UTC+8）完成增量构建。使用 `checkpoint-phase1-bringup`、主控 [4e2487e](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4e2487e4ec62e744af1410cdaa395858a7168e59) 和 12 份兼容补丁。WSL2 的 `~/pixelos-17/releases/baseline/` 与 Windows 的 `%USERPROFILE%\sagit-export\baseline\` 已分别核验。第四套转入归档。使用 [b379a7c](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/b379a7c7154e4300e286be8cca640e3f2c30b81a) 更新后的 `flash_sagit.py`，脚本 SHA-256 为 `9c0271887a18f03bf09e674965bcb5e1f9e8437f1db6a53752bd31df1f0f7f5b`。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 2,213,236,188 | `5cb3a9839c8e83955290469a50cff0ac2a55b61954283460f9084253cab4f369` |
| `boot.img` | 16,265,216 | `0e81d8dcbaf4fd3698afb340fce4c2b7ad379c0cbc7161307603b2d2d6467275` |
| `recovery.img` | 30,351,360 | `bfee5a1ae4cc5cb6398a7d6b80562b1ba3239732fd513b9b9b182d2cc728becf` |
| `release.json` | 4,409 | `6009bfbc1be3c04de79010a43884661b25f21abdf4198e88ba70b2a60461a626` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `manifest.xml` | 295,965 | `1fe0ddcb0c18e0c0f57bd9e4469e5bf61c72ea5e2d6f7fd771ac3ac1b9d16f37` |

- **签名与版本**　签名后 VINTF、整包 CMS、ZIP CRC、设备及固件断言均通过检查。系统与 Recovery 都包含同一发布证书。OTA、系统、Recovery 增量号均为 `1797429808`，Android 17、SDK 37、`userdebug`、`release-keys`。签名密钥卷已关闭。
- **镜像**　从签名包按转移表和 Brotli 数据重建 system、vendor，两份镜像均通过 `e2fsck -fn`。system 使用 969,652 / 1,310,720 个 4 KiB 块，vendor 使用 114,374 / 212,992 个块。vendor 中的预编译策略及供电事件过滤器与构建产物逐字节相同，过滤器指令段 SHA-256 为 `15eef5afccafc20fdafebd86bd8c6450a2309516c8246debec4bfa8bc19f2aa9`。
- **内核**　内嵌 boot 与独立文件一致。boot、Recovery 和 `Image.gz-dtb` 的内核及附加设备树与第四套相同，SHA-256 为 `89a4aa28bee30d9abe42b2854b8611e840d2bb9f3862631a9112f9de14f6520f`。再次核对 F2FS 项目 ID 回调、Recovery 策略和 F2FS 挂载配置。Mac 离线静态检查及 57 项 Python 测试通过。
- **安装前状态**　已重新核对原机 boot、recovery、system、cust 四份机外备份的完整 SHA-256。备份不包含个人数据。已将同一套 6 个文件传到 Mac，重新核对清单、文件哈希、ZIP CRC 与更新脚本，确认不含 userdata 擦除指令。沿用第四套已格式化的 F2FS。

临时引导第五套 Recovery 时，Fastboot 的镜像传输和启动均返回 OKAY，约 10 秒后 USB 出现 ADB 接口。用户在菜单中再次启用 ADB 后，设备型号、增量号、OTA 证书和物理分区大小与预期一致。SELinux 为 Enforcing，Binder 设备标签正确，服务管理器和健康服务的进程号在连续采样中保持稳定。两处 F2FS 超级块标识、system、cust 与 cache 的 ext4 标识均符合预期。未发现待执行的清除或更新指令。

第五套 Recovery 中再次复现原版过滤器的回跳错误，修复版成功加载并通过 466 个用例。在独立的 512 MiB 内存镜像上验证了用户、组和项目配额记账，以及重挂载前后的 fscrypt v1 加密读写。测试结束后已释放 loop 设备并清理临时文件。测试脚本只挂载内存镜像。Recovery 自身的启动日志显示它会对 userdata 执行文件系统检查并挂载，预检和读回时均未挂载。本轮未重新格式化数据。

### 第五套安装和读回结果

23:35（UTC+8）重新核对第五套 Recovery 版本、签名证书和服务状态。23:37 切入 sideload 后产品名仍为 `lineage_sagit`，脚本绑定新连接传包。Recovery 记录整包 RSA 验签用时 167.4 秒，返回 0，依次写入 system 与 vendor，最终显示 `Install completed with status 0.`。安装期间未重新清除数据。

第四、第五套的 `boot.img` 哈希相同。除核对 boot 起始的 3,971 个 4 KiB 块与镜像相同外，还按 OTA 转移表中 `new` 指令的顺序读回了 system 和 cust 的对应数据块。两项 SHA-256 均与本次签名包中解压出的数据一致。下表未包含 `erase` 和 `zero` 指令对应的范围。

| 镜像 | 物理分区 | 4 KiB 数据块数 | 读回 SHA-256 |
| --- | --- | ---: | --- |
| system | system | 949,601 | `6bd4743bec2955ce3c31f4ccb29e52c9936fd0edc03bb272ee5856b2b9072c0c` |
| vendor | cust | 111,149 | `8e23b6cf3db451cf6bb9d4efb022a1c68abf5d43c8dc3fcbb901d4cd6c3820bb` |

23:41:50 完成比对。核实 userdata 仍为 F2FS，system 和 cust 仍为 ext4，未发现排队的 Recovery 指令。23:42:09 发出一次正常重启指令。未单独刷写 Recovery、固件或分区表。

用户随后报告看到了 PixelOS 开机动画。Mac 此时未发现系统 ADB 连接，尚无 `sys.boot_completed` 或 `bpf.progs_loaded` 的实机读数。仅凭动画无法判断系统服务和桌面是否已经就绪。

### 第五套首次传包与会话变更

22:42 左右通过 PixelOS Recovery 预检。等待选择更新期间，手机重新启动。23:18 传包前，电脑复核了设备序列号、sideload 状态和安装包哈希，漏检了新连接上显示的产品名变化。传输端返回 `Total xfer: 1.00x`。随后查到运行中的环境为原机 LineageOS Recovery，增量号 `1794707894`，内核 `4.19.325`。按当时的开机时长推算，重启发生在本次传输之前。无法读取这套 Recovery 的安装日志，两张受信任证书的公钥均与第五套发布公钥不匹配。

在原机 Recovery 的本次启动中，多次读取 `/proc/diskstats`，确认 boot、cust、system 所在磁盘及三个分区的写入和丢弃计数均为零。没有正在执行的安装进程。本次传包未改写目标分区，未跳过验签，未清除数据。23:23 再次通过 Fastboot 临时引导第五套 Recovery。

重试前已更新刷机脚本。终端确认前后均检查配套 Recovery 的版本、证书和服务状态。收到手机操作提示后，脚本最多等候 600 秒。切入 sideload 时核对 `product:lineage_sagit`、`model:MI_6`、`device:sagit` 和 USB 端口，复查传输连接编号并绑定该编号传包。用这次原机 Recovery 的设备信息离线回放，脚本在传包前拒绝了 `product:sagit`。更新后 Mac 完整静态检查通过，含 59 项 Python 测试。签名包没有改变。

## 首次启动与供电事件过滤器

第四套基线重启后，用户报告 MI 标志持续超过 22 分钟。回到 Fastboot 后临时引导 TWRP，取回 `pmsg-ramoops-0`，没有找到本次启动的控制台记录。部分字符损坏，仍可辨识出加载器进入旧版 BPF 加载流程，以及有线程等待 `bpf.progs_loaded`。记录中未见该属性置位，也没有直接记录具体哪个对象导致启动停滞。原始日志仅存放在本机。

检查第四套成品的 `/vendor/etc/bpf/filterPowerSupplyEvents.o`，确认它标记为 `critical=healthd`，程序必须加载，版本范围覆盖 4.4.302。原版 50 个指令槽中包含回跳形成的循环。该内核的校验器拒绝有环控制流。关键对象加载失败会使 `vendorBpfLoader` 返回进程退出码 121。启动脚本在 `load-bpf-programs` 中等待 `bpf.progs_loaded=1`，之后才执行 `zygote-start`。仍需实机确认后续启动阶段。

[0012](patches/phase5-bringup/0012-unroll-health-filter.patch) 绑定 `hardware/interfaces` 提交 `557052f4f3c8bbf3175e4dc74d428a13f298ccc1`。修复版先检查报文长度，再用三个有重叠的 32 位读取匹配首个完整标记，最后核对供电事件类型。保留原有 224 个起始偏移、短报文回退、强制加载标记、属主与版本范围。未改内核限制、访问控制或启动条件。

| 测试 | 结果 |
| --- | --- |
| Clang r596125，BPF v1 | 第一版展开后有 3,606 个指令槽，超过套接字默认的 20 KiB 限额，签名前停止构建。最终候选为 2,152 个指令槽，共 17,216 字节，所有跳转向前。 |
| WSL2 用户态对照 | 用内存中的合成报文模拟辅助函数，在 UBSan 下对照原版与修复版 C 函数。466 个固定用例中 235 个保留、231 个丢弃。加上截断、偏移 0 至 280 和逐字节替换，共 1,733,955 个样本与预期一致。 |
| [目标内核回归测试](tools/health-filter/README.md) | 在小米 6 的第四套临时 Recovery 下实测。内核为 `4.4.302-perf+`，SELinux 为 Enforcing，`optmem_max` 为 20,480 字节。原版加载失败，返回 `EINVAL` 和 `back-edge from insn 7 to 8`。第五套过滤器加载和套接字附加均成功，466 条私有数据报全部通过。退出后删除了 tmpfs 中的测试文件。 |

## 已停用的第四套签名基线

Windows x64 的 WSL2 于 2026-12-16 19:01:09（UTC+8）完成第四套基线构建。使用 `checkpoint-phase1-bringup`、主控 [a447213](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/a447213f6532162c7156fcf384723b8ddf7f1b55) 和 11 份兼容补丁。WSL2 与 Windows 导出目录当时均已核对全部文件。[5e04b46](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/5e04b462727d6a5b69f03a7aa8b226964f7d8abc) 起脚本禁止再次安装此包。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 2,213,203,880 | `f9c06fc256df6ff78469909e9e27ae8b36d14325f21dff27200f9d444cc4b3f8` |
| `boot.img` | 16,265,216 | `0e81d8dcbaf4fd3698afb340fce4c2b7ad379c0cbc7161307603b2d2d6467275` |
| `recovery.img` | 30,351,360 | `bfe20b956e9c8b50ffbddfc6b5101d7af4f360c00f0fb07deb9eb6265a89af2b` |
| `release.json` | 4,153 | `958214051208c84acde93f3647b69420d9909febb8dbdfc23fa2173a00d4f47e` |
| `releasekey.x509.pem` | 1,135 | `3fd82c055b4863953bc76cde7fb0ee486696bd0f2567f16abd8ff7138edbb231` |
| `manifest.xml` | 295,965 | `1fe0ddcb0c18e0c0f57bd9e4469e5bf61c72ea5e2d6f7fd771ac3ac1b9d16f37` |

- **内容与签名**。签名后 VINTF 检查、整包 CMS 签名、ZIP CRC、型号和 TrustZone 断言、OTA 内嵌 boot 和系统与 Recovery 证书均通过复核。正式版本为 Android 17、SDK 37、`userdebug`、`release-keys`。签名产物中 OTA、系统和 Recovery 的增量号均为 `1797418043`。打包前的中间版本号不用于验机。签名密钥卷已关闭。
- **分区**。按转移表和 Brotli 数据重建 system、vendor，检查覆盖范围、重叠和越界。两份 ext4 镜像均通过 `e2fsck -fn`。system 占用 969,652 / 1,310,720 个 4 KiB 块，vendor 占用 114,358 / 212,992 个块。vendor 的预编译策略与本次构建一致。
- **内核**。已确认新编译的 `fs/f2fs/super.o` 含项目 ID 回调。boot、Recovery 和 `Image.gz-dtb` 中的内核及附加设备树完全相同，SHA-256 为 `89a4aa28bee30d9abe42b2854b8611e840d2bb9f3862631a9112f9de14f6520f`。SELinux 策略内容未变。

## 第四套基线的安装记录

1. 安装前分别保存原机 boot、recovery、system 和 cust 分区。网络中断后，system 备份校验断点并续传。四个分区的完整大小与 SHA-256 均与手机端读数一致。备份不含 userdata 和个人文件。
2. 用户在 Recovery 中手动格式化数据。日志显示 `Data wipe complete`。userdata 的两个 F2FS 超级块标识均为 `10 20 f5 f2`，cache 的 ext4 标识为 `53 ef`。系统启动后的实际加密与解锁流程尚待验证。
3. 为避免网络中断影响刷写，将 WSL2 生成的签名包复制到 USB 主机 Mac，校验整套文件和 Recovery 证书后执行 `adb sideload`。日志中较早一次流程返回状态 3 并中止。本次完整传包后，Recovery 验证整包 RSA 签名成功，随后写入 system 和 cust 上的 vendor，最终显示 `Install completed with status 0`。传输端显示 `Total xfer: 1.00x`。
4. 读回 boot 起始的 3,971 个 4 KiB 块，SHA-256 等于上表中的 boot.img。核对 system、cust、userdata 的文件系统标识，确认没有排队的 Recovery 指令。20:49:13（UTC+8）执行了一次正常重启。没有单独刷写 recovery、固件或分区表。

安装期间读取 `thermal_zone30` 和 `thermal_zone31` 温度时返回 `Invalid argument`。进入系统后须复查传感器与 Thermal HAL，不以其他温区的读数推定这两处正常。

## 第四套基线的安装前复测

从 Mac 运行 `fastboot boot recovery.img`，传输和启动命令均返回 OKAY，约 9 秒后 USB 出现 ADB 接口。在 Recovery 启用 ADB 后，Mac 和 Windows 均通过了脚本的只读预检。临时启动时 `ro.bootmode` 显示 `unknown`，ADB 报告 `recovery`。机型、版本号、证书和运行状态均符合本次发布。此时原机 boot 与 recovery 的全分区哈希仍与备份一致，userdata 仍为 ext4。

| 检查项目 | 实测结果 |
| --- | --- |
| Binder 与健康服务 | binder、hwbinder、vndbinder 各取对应的设备标签，binder-control 保留 binderfs 标签。服务管理器就绪，健康服务持续每分钟上报电池状态。两项服务的进程号从启动日志到运行超过 8 分钟时均未改变。 |
| SELinux 与内存 | 全局 Enforcing，`netlink_xperm=1`。未重现此前 Binder 节点的访问拒绝。[MADV_WIPEONFORK 测试](tools/wipeonfork-smoke.c)覆盖子进程、孙进程、父进程、页边界及恢复写时复制，返回 0。 |
| 文件加密 | 在 tmpfs 上创建全新 512 MiB F2FS 镜像，用公开测试密钥写入 8 KiB 数据。撤销密钥并重挂载后，按明文文件名查找失败。重加密钥后逐字节读回成功。 |
| 配额 | 用户、组和项目 0 三类计数均从 4,096 字节、2 个 inode 增至 12,288 字节、3 个 inode。重挂载后保持，删除测试文件后恢复初始值。两次挂载均未见原配额报错。 |

[测试脚本](tools/fscrypt/README.md)只在内存中创建文件系统，结束后已卸载并清理 loop 设备。没有挂载实际 data、system 或 vendor 分区。真实存储加密、锁屏解锁和重启仍待验证。Recovery 的审计日志中仍可见服务管理器的 `wake_alarm` 访问拒绝及恢复进程的背光、pstore 等访问记录。未修改授权策略，后续需在实际系统中检查唤醒和显示行为。

## 真机启动排错

2026-12-16，第一套签名基线执行 `fastboot boot recovery.img` 后出现两次 OKAY，随后手机回到原系统。第二次测试在重启时按住音量下键，直接返回 Fastboot，再临时启动 [TeamWin 为 sagit 发布的 TWRP](https://dl.twrp.me/sagit/twrp-3.7.0_9-0-sagit.img.html) 读取 pstore，避免原系统覆盖崩溃记录。TWRP 的 SHA-256 和 OpenPGP 签名通过核验，用户选择保持只读。这台设备上该 TWRP 运行 4.4.78，`/proc/filesystems` 未列出 F2FS，仅用于诊断。

- **实机证据**。基线内核 4.4.302 解开了 initramfs，约 2.60 秒时 PID 1 退出，记录为 `Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00`。在 TWRP 的内存文件系统中解开同一份 ramdisk，独立调用 `linker64 --list /system/bin/init` 和 `sh` 均出现 `arc4random data MADV_WIPEONFORK failed: Invalid argument`。单独运行[无 libc 依赖的 ARM64 测试](tools/wipeonfork-smoke.c)在 TWRP 内核返回 EINVAL，退出码 11。原基线内核的 `mm/madvise.c` 也缺少该分支。
- **修复**。Android 17 bionic 使用这项功能防止子进程继承父进程的随机数状态。主控提交 [58411c2](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/58411c28938436d7a3c19faaef39cd28d19e9799) 增加 [0008 内核补丁](patches/phase5-bringup/0008-backport-wipeonfork.patch)，移植了 [Linux 的实现](https://github.com/torvalds/linux/commit/d2cd9ede6e193dd7d88b6d27399e96229a551b19)及[匿名页反向映射修复](https://github.com/torvalds/linux/commit/93949bb21b52aae924fd26f9775c8655dd9e885e)。保留 bionic 的失败检查。测试覆盖子、孙进程清零，父进程内容及邻页不变，取消标记后恢复正常写时复制等行为。
- **第二个故障**。单独替换内核的 58411c2 临时镜像进入了 `init first stage`，确认首个故障已解除。加载 `/sepolicy` 时，内核误判为 Android M 兼容格式，输出 `avtab: invalid type or class` 并重启到 Fastboot。检查了实际 recovery 策略的 88,974 条记录和 vendor 策略的 86,332 条记录。旧解析器遇到 NLMSG 子类型 3 会少读一个字节，导致后一条记录错位。
- **SELinux 修复**。主控提交 [4cfbf60](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4cfbf600856e040c7339f65875c8c6ee2f1b5ddb) 的 [0009](patches/phase5-bringup/0009-enforce-netlink-xperm.patch) 采用 v30 标准读取格式，回移 16 位 netlink 消息权限检查及 ioctl 缓存隔离。保留平台策略与强制访问控制，并停止自动猜测旧 Android M 的非标准格式。宿主回放验证 recovery 主访问表逐字节往返一致，覆盖 103 条 NLMSG 和 1,426 条 ioctl 扩展权限，还检查了畸形记录拒绝、缓存和旧能力分支。两次修复均按原始检查点 SHA 绑定，不改变标签。
- **Binder 服务反复重启**。第二套内核搭配第一套 recovery ramdisk 已能显示菜单，两个版本的 649 个条目仅 `prop.default` 的版本和时间属性不同。启用 ADB 后，`servicemanager` 和 `vendor.health-recovery` 反复重启。内核把 `/dev/binderfs` 下三个设备与 `binder-control` 全部标成 `binderfs`，策略拒绝服务管理器打开 Binder 设备。主控 [f82bf3c](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f82bf3c8fb3a9953fa13938819b6b91ec63d6902) 的 [0010](patches/phase5-bringup/0010-label-binderfs-devices.patch) 恢复按路径分配设备标签，在路径分量末尾判断匹配，保留控制节点的原标签。没有放宽策略或设备权限。
- **配额未启用**。用 Recovery 实际参数在 tmpfs 中格式化 512 MiB 测试镜像。只读挂载成功。改用读写挂载后，项目配额返回 `-EINVAL`，VFS 撤销了用户和组的配额，重挂载时内核报告跳过配额文件。测试密钥下的 fscrypt v1 加密读写仍能成功。主控 [a447213](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/a447213f6532162c7156fcf384723b8ddf7f1b55) 的 [0011](patches/phase5-bringup/0011-enable-f2fs-project-quota.patch) 恢复 F2FS 已有的 `.get_projid` 回调，保留异常回滚和修复标记。复测须使用新建的内存镜像，见[加密与配额测试](tools/fscrypt/README.md)。这项修复不提供非零项目 ID 分配接口。此设备启用 sdcardfs，当前平台的 installd 在缺少分配接口时有回退逻辑。
- **安装前检查**。正常解锁的 sagit，system 5,120 MiB、cust 832 MiB、boot 和 recovery 各 64 MiB。TrustZone 字符串与包中断言 `TZ.BF.4.0.6-00178` 匹配。原 recovery 的 fstab 使用 fscrypt v2，userdata 实测 ext4。迁移到本版 F2FS、fscrypt v1 会清空内部存储。原机 boot 与 recovery 已分别做全分区副本，并与设备计算的 SHA-256 一致。system 与 cust 的备份及校验结果见上方安装记录。恢复个人文件需要另行保存的数据备份。

## 已停用的第三套签名基线

Windows x64 的 WSL2 于 2026-12-16 18:32:33（UTC+8）完成构建。主控 [f82bf3c](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f82bf3c8fb3a9953fa13938819b6b91ec63d6902)，10 份兼容补丁，增量号 `1797416337`，清单 SHA-256 为 `718ff4a5dd6e31270b672d45395784eaf29f88d8ba2db776ee1068b4866dad40`。CMS 签名、OTA 内容、证书、VINTF 和重建的两个文件系统检查通过。该版本缺少 0011，未在手机上运行或安装。仅在 WSL2 保留排错副本。

## 已停用的第二套签名基线

Windows x64 的 WSL2 于 2026-12-16 17:47:55（UTC+8）完成修复版构建和签名。以 `checkpoint-phase1-bringup` 为基线，使用主控 [4cfbf60](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/4cfbf600856e040c7339f65875c8c6ee2f1b5ddb) 和 9 份兼容补丁。这套产物已停用。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 2,213,183,323 | `4462cf80bc02eb046b4c90b408294f856c6bf0575dfed47b201c72075e82d907` |
| `boot.img` | 16,265,216 | `8d12fe45ce1122af56c5c2bb75742e83eb0668b85438783e62e633c9b53e6297` |
| `recovery.img` | 30,351,360 | `8ca9077e1d376b23b1b9404509c11d336df086b9e16e2f263a4db81e1bfe035f` |
| `release.json` | 3,630 | `1b01b1a91c79d3ae07de5bf204ea5250e40be1ac7e26558da3ad7d7b809b4a48` |

- **签名和内容**。沿用首套签名密钥。整包 CMS 签名、ZIP CRC、系统与 recovery 内的 OTA 证书、OTA 内的 boot 镜像、TrustZone 与设备型号断言均通过复核。签名后 VINTF 检查通过。系统版本 Android 17、SDK 37、增量号 `1797413816`、`release-keys`。
- **分区**。从 OTA 转移表和 Brotli 数据按块重建 system 和 vendor，复核各块边界、无重复及完整覆盖。两份 ext4 镜像均通过 `e2fsck -fn`。系统占用 969,652 / 1,310,720 个 4 KiB 块，vendor 占用 114,358 / 212,992 个块。vendor 预编译策略与本次构建一致。

## 已停用的首次签名基线

2026-12-16 11:27:59（UTC+8）完成。下列哈希仅供识别故障版本。基线标签为 `checkpoint-phase1-bringup`，控制仓提交为 [3a9ec8c](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/3a9ec8c4b1538a9d5149f3e986216f5f3936e16e)。实际应用 7 份兼容补丁，逐项哈希见 `release.json`。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 2,213,226,251 | `133c0a5e2080991ac6f07ef3377355d9afd789343c261f4281691db4d76a1623` |
| `boot.img` | 16,265,216 | `b09431acdd506a57b49397aa3777e8d4264147d94511204299ad3dd15979c0d1` |
| `recovery.img` | 30,351,360 | `b8cc3644d4ddfd8fd8956789f0310b9188dc1178140e408d44caedeb8c366115` |
| `release.json` | 3,114 | `a2382e4da0ea3eea3172b24970976e8ae07089725fc5b3819e12a94d570d4857` |

- **签名与完整性**。OpenSSL 验证了整包 CMS 签名。ZIP 条目 CRC 和 OTA 内置启动镜像哈希验证通过。系统和 recovery 中的 OTA 证书均匹配发布证书。Windows 导出副本通过全文件校验，私钥保留在加密卷。
- **内核与兼容性**。已执行系统、厂商、联合 VINTF 和签名后 target-files 检查。联合检查包含 `4.4.302-perf+` 的版本与实际配置，结果为 `COMPATIBLE`。核对了签名前后的内核、附加 DTB 及解压的启动 ramdisk。普通用户无法在临时目录创建字符设备，工具读取启动属性时曾发出 cpio 警告。直接解析镜像内的 cpio 目录确认 4 个字符设备及其模式、设备号齐全。
- **镜像与分区**。从最终卡刷包的两份块操作清单及 Brotli 数据重建完整 ext4 镜像，检查了块范围和覆盖情况。两份镜像均通过 `e2fsck -fn`。system 展开为 5,120 MiB，使用 969,652 / 1,310,720 个 4 KiB 块。cust 上的 vendor 展开为 832 MiB，使用 114,358 / 212,992 个块。文件系统内分别剩约 1,332 MiB 和 385 MiB，刷写要求仍按完整展开尺寸计算。两份启动镜像均低于设备树中各自 64 MiB 的上限。
- **系统与应用**。还原镜像中 `/system/build.prop` 给出 Android 17、SDK 37、增量号 `1797390972`、`release-keys`。OTA 的 `post-build` 沿用设备树中小米原厂 Android 8.0.0 的指纹，核对版本请同时检查 SDK 和增量号。解包预签名的 `com.google.android.gmssystem.prodvic.apex` 并用 aapt2 确认 `com.google.android.gms`。同样核对了 Google 服务框架、Play 商店、Setup Wizard、Pixel Launcher 和 XiaomiDoze。确认相机、FPC 与 Goodix 指纹库、红外和内存统计服务文件存在。实际运行仍待上机。

## Phase 5 首次运行记录

- Windows x64 已启用虚拟机平台和 Linux 子系统。WSL 3.0.5 与 Ubuntu 24.04.5 LTS 的安装介质均通过 SHA-256 校验，WSL 安装包另通过 Microsoft 签名校验。重启后核实 Ubuntu 运行于 WSL2，内核为 `6.18.58.1-microsoft-standard-WSL2`。
- 普通用户主目录、控制仓和基线工作区均在原生 ext4。同步前 Linux 可用空间约 954 GiB，承载虚拟盘的 Windows 分区实际可用约 782 GiB。RAM 与 Swap 合计 55.3 GB，12 个逻辑处理器，预检给出的编译并发为 7，同步并发为 4。
- 以控制仓 `8bee2e8` 运行 `./scripts/build_wsl2.sh baseline --init-keys --depth=1`。基线输入来自 `975ae8d70c67c67e9103bc25c3d5a046fb4ff1fc`。上游 PixelOS 清单为 `f6569165434bab2e0e5b342d043aa873f66515c4`，本地清单与基线标签逐字节相同。1,243 个项目同步完成，原始 8 份补丁成功应用到 7 个工程。设备和内核提交、固定项目、8 个 GMS LFS 文件和 40 个图形文件通过校验。40 个项目使用[中科大 AOSP 镜像](https://mirrors.ustc.edu.cn/help/aosp.html)预取，缓存与检出结果均复核了 Google 上游的标签和提交，已撤销临时 Git 路径映射。
- Mac 上的 Fastboot 只读查询确认设备为 `sagit`、引导程序已解锁，system 实际容量为 5 GiB。该引导程序未返回 boot、recovery、cust 容量及固件、TrustZone 版本。安装前仍须单独核对，不能把设备树里的预算当作测量结果。
- 签名目录使用独立的 LUKS2 加密 ext4 卷。已实测初始化、关闭、同账户跨会话解锁与挂载来源检查。挂载后普通编译账户有独占读写权限，关闭后该账户无法写入底层目录。首套密钥已用于本次基线签名。下次构建必须沿用同一套密钥，恢复与离线备份要求见[构建指南](WINDOWS_BUILD_GUIDE.md#保护签名目录)。

## 基线编译问题及处理

1. `breakfast sagit` 已选中 `lineage_sagit`、`userdebug`、arm64 和 32 位 arm。首次 `m bootimage` 在 Soong 图生成阶段报告相机缺少 `android.frameworks.displayservice@1.0`。32 位 `camera.msm8998.so` 确有该动态依赖。以 LineageOS 现有接口恢复历史包名，四个 `hidl-gen -Lhash` 结果与 Android 17 的 `current.txt` 一致。保留原始 HAL，未增加服务实例。Soong 对历史接口登记的二次报错已一并处理，实机相机仍待验证。
2. 首次重试期间 Windows 可用内存不足。专用 WSL2 改用 14 GB 内存、38 GB 交换空间和 8 个逻辑处理器。后续 `m bootimage` 调试并发设为 4。仅为 `lineage_sagit` 的宿主构建图生成器设置 `GOMEMLIMIT=11GiB` 与 `GOGC=35`，已在运行进程中核验。Go 的软限制仍允许进程超出目标，出现换页时需继续监控。
3. [兼容修复清单](patches/phase5-bringup/series)与原始基线标签分开记录。每份补丁绑定项目的原始 HEAD，按文件顺序叠加。优化版必须重新使用同一批兼容修复并通过真机门控。
4. 首轮整包在 XiaomiDoze 的帮助文字处中断。改用现有本地化资源并连接主开关，按下开关时仅刷新一次。随后宿主余量允许将 WSL2 内存调到 18 GB，保留 38 GB 交换空间和 8 个处理器，并发提升至 5。重试复用已完成模块。
5. Android 17 缺少旧 FCM 5 中的 9 个 HIDL 接口版本。逐一比对实际 vendor 清单后移除 6 组无实例的定义，红外与内存统计切换到匹配的 AIDL v1 条目。保留其他 59 组 HAL、内核配置与安全检查。
6. 首次打包遗漏了未使用独立 init_boot 的小米 6 所需的 4 个启动设备节点，签名前的完整哈希检查阻止了该包发布。将节点清单及其 fs_config 模式加入打包输入后，独立构建与未签名 target-files 中的启动镜像逐字节一致。另固定 Soong 环境变量顺序。最终连续三次构建调用中，后两次复用了构建图。

## 首次成功构建启动镜像

- 12 月 16 日 01:31（UTC+8），`m bootimage -j4` 成功，用时 1 小时 23 分 28 秒。其中 Soong 生成构建文件耗时约 67 分钟。为减少磁盘换页，构建期间仅在 WSL2 内临时添加两个 6 GiB 的 zram 交换设备。未改变手机的内存配置。
- 内核来自基线源码，版本 `4.4.302-perf+`。实际内核配置启用了 PSI、cgroup freezer、BPF、Binder、FUSE、F2FS 与 SELinux。首份启动镜像为 16,265,216 字节，低于设备树的 64 MiB 预算。解析 Android 启动头后逐字节核对了内嵌内核与 `Image.gz-dtb`、内嵌 ramdisk 与 `ramdisk.img`。这项检查不验证设备端兼容性。
- 接着从主控提交 `217ec37` 执行 `./scripts/build_wsl2.sh baseline --init-keys --resume --depth=1`，核对全部 1,243 个工程和三份兼容补丁后，以并发 3 开始正式构建。只使用通过全部检查后发布到 `releases/baseline` 的配套文件。

## 取用方式

| 仓库 | 目标路径 |
| --- | --- |
| [pixelos-sagit](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/tree/seventeen-tuned) | 清单、补丁与控制脚本 |
| [android_device_xiaomi_sagit](https://github.com/XueHua-s/android_device_xiaomi_sagit/tree/seventeen-tuned) | device/xiaomi/sagit |
| [android_device_xiaomi_msm8998-common](https://github.com/XueHua-s/android_device_xiaomi_msm8998-common/tree/seventeen-tuned) | device/xiaomi/msm8998-common |
| [android_kernel_xiaomi_msm8998](https://github.com/XueHua-s/android_kernel_xiaomi_msm8998/tree/seventeen-tuned) | kernel/xiaomi/msm8998 |

四仓均使用同名检查点。基线分支 `seventeen` 保留在 `checkpoint-phase1-bringup`。优化分支按 `checkpoint-phase2-power-mem`、`checkpoint-phase3-perf-thermal`、`checkpoint-phase4-gamemode` 递进。未改动的项目可沿用上个检查点的提交。构建入口从优化分支运行，自动取对应主仓标签中的清单和补丁。不要将最新优化补丁应用到基线工作树。

- [优化明细与回退依据](CHANGELOG_OPTIMIZATIONS.md)
- [WSL2 环境、签名、Mac 或 Windows USB 操作及排错](WINDOWS_BUILD_GUIDE.md)
- [基线兼容边界](docs/phase1.md) · [休眠与内存](docs/phase2.md) · [温控及硬件限制](docs/phase3.md)
- [基线内核](patches/phase1-bpf-4.4/README.md) · [冻结与唤醒](patches/phase2-kernel/README.md) · [调度与网络](patches/phase3-kernel/README.md) · [游戏限时投票与回收](patches/phase4-kernel/README.md)

## 逐项验收

中栏为开发与离线检查，右栏区分真机结果与待测项。优化版的验收状态以本报告开头的签名版本记录为准。

| 项目 | Stage A 已检查 | Stage B 结果和待验事项 |
| --- | --- | --- |
| 主清单与依赖 | 设备标签、平台 SHA、vendor 引用、HAL 路径、补丁可逆 | 已核对 1,243 个工程、LFS、基线 40 个及优化版 16 个图形文件，并保存发布记录 |
| 分区与 GMS | 固定分区预算、安装集合、签名脚本的拒绝条件 | 两版安装读回范围均匹配，已确认设置完成、GMS 和商店包存在。商店下载流程待专项测试 |
| 内核与 BPF | Kconfig、ARM64 语法、Binder、旧内核 BPF 分支 | 已链接，待检查 JIT、加载器、网络策略、VPN、跨用户回环限制 |
| F2FS 与加密 | fstab、fs_mgr、vold、密钥生命周期模型 | R8 和优化版验证已有 F2FS、两次解锁、凭据加密存储可用和文件延续。未遍历应用私有数据 |
| HAL 与 SELinux | XML、FCM 5、VINTF 结构、用户和调试策略预查 | R8 VINTF、Enforcing、系统电源服务和用户音频反馈通过。框架温度接口未就绪。相机、RIL、指纹待专项测试 |
| Freezer 与 Doze | v1/v2、冻结与迁移、资源读取、静止路径预算 | 已确认冻结开启、5 秒防抖与实际冻结，待测自然休眠和消息延迟 |
| 五类网络唤醒 | 精确名称、掩码、撤销和两种持锁路径 | 厂商实际名称、过滤计数、弱网重连 |
| 6 GB 内存 | LZ4、ZSTD、3 GiB ZRAM、PSI、ART 参数 | 已实测启动后建立 3 GiB、压缩和交换。待测压力曲线和 LMKD 误杀 |
| 可选磁盘扩展 | 设置、加密目录、预留空间、失败回退、并发模型 | 默认配置下 3 GiB 可用。开启后容量、后端换入换出、重启释放、UFS 写入成本待测 |
| GPU 与显示 | 三份最终 DTB、Adreno Idler、KGSL、VSync 偏移 | 系统 V490 和 Vulkan 1.1.128 实测通过，两种 ABI 渲染和读回通过。待测游戏帧时间 |
| 温控与充电 | TSENS 源码和中断未改，附加双档仅收紧限频 | 两版均读到 10 个目标温度值，优化版两个温控服务运行。框架 HAL 未就绪，硬件阈值待核实 |
| CPU、I/O、网络 | schedutil、PELT、cpuset、schedtune、BFQ、触控、BBR、fq_codel、logd | 实测双簇 schedutil、BBR、fq_codel、logd 120。待测队列、触控延迟和网络吞吐 |
| 可选编译参数 | 两份补丁独立、组合与撤销检查，默认未启用 | 对应 LLVM 工具链探测及目标链接 |
| 游戏与免打扰 | 原生 GameManager、三档、加载期限、Wi-Fi、渲染、通知例外及退出模拟 | 用户确认入口正常。待测档位持久化、驱动响应、来电及异常退出 |
| 游戏内存与维护 | AMS 白名单、LMKD 额外高水位判断、匿名页限制、JobScheduler 延期 | 微信/QQ、多用户、真实更新组件、dexopt 续跑、后台恢复 |
| WSL2 与刷机 | 环境门槛、检查点隔离、签名和刷机负例测试 | R8 正式验收已记录。优化版已签名、安装和读回，已验证正常重启和解锁 |

## 本机验证

按[基线依赖说明](docs/phase1.md)准备工具，另需 pkg-config、json-c 和支持 C++17 的宿主编译器。在四仓 Phase 4 检查点运行以下两条命令。第一条仅补齐锁定的浅层参考文件，第二条为离线静态门控。主控仓更新至 `3a9ec8c` 后在 Mac 再次通过完整检查，Python 测试由 Phase 4 时的 37 项增至 53 项。主控仓更新到 `33296bc` 后重新跑完静态检查，包含 57 项 Python 测试。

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

硬件保护阈值、Android 框架温度上报和部分历史闭源组件仍需验证。未加入 767 MHz 或更高的 GPU 档。维持原有 GPU 表和厂商热保护。MGLRU、Uclamp 与全内核 LTO 未启用。GMS 更新按已知作业类别识别，不能保证覆盖所有厂商调度路径。Wi-Fi 低延迟和共享小核上的后台降频均需要实测。已完成 R8 基线验收，优化版尚无整机性能和续航成绩。可选扩展的开关及写回、游戏负载、通话、相机、指纹和长期待机仍待专项验证。
