# 小米 6（sagit）· PixelOS 17 安装与回退

**[下载完整刷机包（v17.0.7 · 1797941963）](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797941963/PixelOS_sagit-17.0-tuned.zip)**　｜　[发布说明](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797941963)　｜　[更新日志](../ota/changelog.md)　｜　[实机记录](../DELIVERY_REPORT.md#优化版-v17071797941963)

当前最新版为 **`v17.0.7`**（构建号 **`1797941963`**），全面重构多品牌蓝牙耳机弹窗协议与生命周期，并针对小米 6 WCN3990 蓝牙芯片升级为 `PASSIVE`/`ACTIVE` 双路 5 槽硬件过滤扫描 + Apple AAP L2CAP 电量读取，彻底解决 AirPods 4 开盖不弹或电量未详细上报问题；完整继承全面屏侧滑返回、游戏真旁路供电、极客性能浮窗与内置在线 OTA 自动更新。

## 版本号对照表与查看方式

- **查看本机已装版本**：打开 **设置 → 系统 → 系统更新**（或 **设置 → 关于手机 → 版本号**），`v17.0.6` 起直接显示 `v17.0.7 (1797941963)` / `PixelOS_sagit-17.0.7-...`；旧版显示 10 位构建号，可按下表对应：

| 发布版本 | 10 位构建号（`ro.build.date.utc`） | 日期（CST） | 核心更新摘要 |
| --- | --- | --- | --- |
| **`v17.0.7`** | **`1797941963`** | 2026-12-22 | 多品牌耳机弹窗重构、WCN3990 `PASSIVE`/`ACTIVE` 双路 5 槽扫描根治 AirPods 4 开盖电量弹窗、Apple AAP L2CAP 电量读取 |
| `v17.0.6` | `1797878565` | 2026-12-22 | 修复全面屏侧滑返回、游戏旁路拔线/退游恢复、AirPods 4 弹窗与 WCN3990 BLE 过滤、直观版本号与本地时区 |
| `v17.0.5` | `1797776073` | 2026-12-20 | 内置在线自动 OTA、游戏无声修复、真旁路供电与极客面板、多生态耳机弹窗、Aperture 双摄、冻结后台回收 |
| `v17.0.4` | `1797686751` | 2026-12-19 | 彻底修复 Wi-Fi 个人热点（`close_range` + `qcacld` MAC 槽位泄漏）、默认内存扩展策略 |
| `v17.0.3` | `1797579833` | 2026-12-18 | 95°C 近无温控、Plan B 调度/UFS、LMKD `RssAnon` 修复、内存扩展底层加固 |
| `v17.0.2` | `1797508722` | 2026-12-18 | 修复 Adreno V490 图形链接与浏览器沙箱渲染 |
| `v17.0.1` | `1797490666` | 2026-12-17 | 首个基于基线 R8（`1797460383`）的优化版 |

手机已经运行 `v17.0.7 (1797941963)` 时无需重复安装；若运行旧版 `v17.0.1`–`v17.0.6` 或基线 R8（`1797460383`），均可**保留全部用户数据无损升级**。

## 先判断能否安装

- 仅限引导程序已解锁的 **小米 6**，代号必须是 `sagit`。仅在 6 GB 版本实测。小米 6X、其他型号、未解锁或改过分区的设备请停止。
- 原厂静态非 A/B 分区。system 为 5120 MiB，vendor 使用 832 MiB 的 cust，boot 和 recovery 各 64 MiB。不要创建 super、改 GPT、刷基带或重新上锁。
- 需要 MIUI 9.5.16 或更新固件，并通过包内 `TZ.BF.4.0.6-00178` 检查。检查失败时先停止，勿跳过设备、固件、版本或签名校验。
- **先完成机外备份并验证能恢复。** 照片、应用、聊天记录、二次验证和密钥需单独确认。保留原系统完整包、适用固件和可用的常驻 Recovery。单独刷系统无法恢复私人数据。
- 首次线刷或从旧版迁移时，准备足够电量、稳定的 USB 连接和 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)。确保电脑终端可运行 `adb` 和 `fastboot`。一次只连一台手机。

| 当前系统 | 数据处理 |
| --- | --- |
| 本项目同签名优化版 `v17.0.1`–`v17.0.6` 或 R8（`1797460383`），F2FS、文件加密 v1 | 已实测保留数据升级。备份后跳过格式化 |
| MIUI、其他 ROM、不同签名、其他文件系统或加密方案 | 没有保留数据保证。按可能清空内部存储准备，先核实兼容性和救援路径 |
| 型号不匹配、改分区、无法确认固件或加密状态 | 停止，先确认实际布局与恢复路径 |

## 为什么推荐配套 PixelOS Recovery？（关于 ADB 刷机与 `/data` 解密）

部分从 MIUI 或老版类原生切换过来的机友会疑惑：“为什么不能直接用老 TWRP 从内置存储选包卡刷？`/data` 解密会不会有问题？”

- **不是 ROM 的 Bug，而是老版第三方 TWRP 不支持 Android 17 文件级加密（FBE）解密**：Android 17 要求启用 F2FS + fscrypt v1 文件级加密（安全合规红线，**绝不能关闭加密**）。旧版第三方 TWRP 的解密密钥派生逻辑停留在老版本，因此进 TWRP 挂载 `/data` 会看到乱码或提示解密失败，无法直接读取 `/sdcard` 下的压缩包。
- **三种完全不需要 TWRP 解密 `/data` 的官方推荐升级方式**：
  1. **系统内置在线 / 本地 OTA 更新（最省心，免电脑）**：已装 `v17.0.5 (1797776073)` 及以上版本 + 配套常驻 Recovery 时，打开「设置 → 系统 → 系统更新」即可在线下载或右上角「安装本地更新包」；系统会在开机解密状态下自动运行 **F2FS `uncrypt`**，把安装包映射为物理块列表交给常驻 Recovery，重启后无需解密 `/data` 即可自动完成刷入并保留全部数据（实测 `uncrypt` 耗时约 22 秒）。
  2. **USB-OTG U 盘离线卡刷（免电脑）**：配套 PixelOS Recovery 原生启用了 `voldmanaged=usb:auto`，将核对好 SHA-256 的 ZIP 放入 FAT32/exFAT U 盘，通过 Type-C OTG 接入手机，在配套 Recovery 选择 **Apply update → Choose from USB** 即可直接刷入，全程不依赖 `/data` 解密。
  3. **电脑 `adb sideload` 线刷（首次装机最通用）**：通过电脑端传输完整包，同样不依赖 Recovery 解密 `/data`，一次装好并刷入配套常驻 Recovery 后，后续升级即可全走第 1 种免电脑在线 OTA。

## 方式 A：设置内在线 / 本地自动更新（`v17.0.5` 及之后版本）

当你已经刷入 **`v17.0.5 (1797776073)`** 或 **`v17.0.6 (1797878565)`** 且常驻 Recovery 为配套 PixelOS Recovery 时，升级 **`v17.0.7`** 及后续版本无需再连接电脑：

1. 打开 **设置 → 系统 → 系统更新**，点右上角「偏好设置」，确认开启 **更新 Recovery**。
2. 点击 **检查更新**，等待从 GitHub 自动拉取更新日志与下载最新单包（也可通过右上角「安装本地更新包」导入已下载到手机并核对过 SHA-256 的同签名 ZIP）。
3. 校验通过后点击 **安装 → 确定**。
4. 手机将自动运行 F2FS `uncrypt`、重启进入常驻 PixelOS Recovery 完成整包 RSA 验签与分区写入，随后自动重启回到桌面，保留全部应用与数据，并在首次开机自动把常驻 Recovery 同步到新版本。

> [!NOTE]
> 如果手机当前常驻的不是配套 PixelOS Recovery（例如仍是第三方旧 TWRP），首次请先使用下方方式 B 刷入本版，并执行 `fastboot -s SERIAL flash recovery recovery.img` 写入配套常驻 PixelOS Recovery，之后即可全程免电脑在线 OTA。

## 方式 B：电脑线刷（ADB Sideload）或 USB-OTG 首次安装与旧版升级

### 1. 下载并校验文件

在电脑上新建空目录，保存 `PixelOS_sagit-17.0-tuned.zip`。**不要安装 GitHub 自动生成的 Source code。** 从此目录打开终端。完整 ZIP 共 **2,035,682,334 字节**（`1.8959 GiB`，原生小于 2 GiB，未经二次重压）。

| 校验对象 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,035,682,334 | `7e6033f6bd364e5b8a0e61aae16f0231debf09446bff3b189dd7f3ed918efb88` |
| `recovery.img`（也可从 ZIP 内提取） | 30,474,240 | `cbb5fd543f3a280363c9d2f238d7e4c2e3442d9f44492e42655b241bad98a4b5` |
| `boot.img`（包内独立核对用） | 16,375,808 | `299328aac7df6eca0662c3b119063941e14d0b65665fd483aac294b3f9698b93` |

1. 先校验整个 ZIP。Windows PowerShell 运行 `Get-FileHash .\PixelOS_sagit-17.0-tuned.zip -Algorithm SHA256`，macOS 运行 `shasum -a 256 PixelOS_sagit-17.0-tuned.zip`，Linux 运行 `sha256sum PixelOS_sagit-17.0-tuned.zip`。
2. 整包摘要匹配后，可直接从 Release 下载配套 `recovery.img`，或从 ZIP 根目录**单独提取** `recovery.img` 到同一目录（macOS/Linux 可执行 `unzip -n PixelOS_sagit-17.0-tuned.zip recovery.img`），再核对镜像摘要。
3. 任一摘要不符就停止。保持刷机 ZIP 原样，勿重打包或单刷 boot。另有[完整文件摘要](../releases/1797941963/SHA256SUMS)供核验。

### 2. 引导 Recovery 与安装

以下命令中的 `SERIAL` 需替换为当前模式下设备的真实序列号。截图时请遮住序列号。若需要自动预检或安装后分区读回，先看下方的[可选工具](#可选工具)。

1. 关机后按住电源和音量下进入 Fastboot。只在 `product: sagit` 和 `Device unlocked: true` 均得到确认时继续。

```sh
fastboot devices
fastboot -s SERIAL getvar product
fastboot -s SERIAL oem device-info
```

2. 临时引导刚刚核对过的 Recovery（不改动常驻 Recovery）；若希望后续直接在「系统更新」里免电脑自动 OTA，建议先执行 `fastboot -s SERIAL flash recovery recovery.img` 写入常驻 PixelOS Recovery 再引导：

```sh
fastboot -s SERIAL boot recovery.img
```

3. 在手机的普通 Recovery 菜单选择 **Advanced → Enable ADB**。若显示 Disable ADB，则已开启。保持在普通菜单，运行下列检查。产品应为 `sagit`，构建号应为 `1797941963`。四个分区的字节数按顺序应为 `5368709120`、`872415232`、`67108864`、`67108864`。任何一项不同或无法确认，停止安装。

```sh
adb devices
adb -s SERIAL shell getprop ro.product.device
adb -s SERIAL shell getprop ro.build.version.incremental
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/system
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/cust
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/boot
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/recovery
```

4. **同签名 `v17.0.1`–`v17.0.6` 或 R8 保留数据升级请跳过格式化。** 由 MIUI、旧 ext4 或不兼容的加密方案迁入 F2FS 和文件加密 v1 时，需要在配套 Recovery 执行 Factory reset → Format data/factory reset → Format data。**这会清空用户数据和内部存储。** 只有确认确需迁移、备份可恢复且接受数据丢失后才能执行。不要选 Format system partition。不确定时请停止。
5. 选择传包方式：
   - **电脑 ADB Sideload**：在手机上选择 **Apply update → Apply from ADB**，电脑执行 `adb devices` 确认显示 `sideload`，然后运行：
     ```sh
     adb -s SERIAL sideload PixelOS_sagit-17.0-tuned.zip
     ```
   - **免电脑 USB-OTG**：接入拷有 `PixelOS_sagit-17.0-tuned.zip` 的 U 盘，选择 **Apply update → Choose from USB** 选中刷机包安装。
   - 若选用下文的自动预检脚本，改为按脚本提示操作，不要重复传包。
6. 保持连接，等手机最终报告安装成功。实机传输在 47% 附近停留属正常现象，整包验签与写入约需 3～4 分钟。百分比和 `Total xfer` 不能替代手机端的安装结果。遇到错误或要求跳过验签时停止，保留首个错误。
7. 回到普通 Recovery 菜单。确认安装成功且无异常后选 **Reboot system now**。首次开机需处理应用优化。进入桌面后建议依次确认：
   - **设置 → 系统 → 系统更新**（确认显示 `版本号：v17.0.7 (1797941963)`，并在右上角开启「更新 Recovery」）
   - **设置 → 系统 → 导航模式**（切换为「手势导航」体验左右侧滑返回）
   - **设置 → 电池 → 充电保护与旁路供电**（可一键添加下拉「极客面板」快捷磁贴）
   - **设置 → 已连接的设备 → 蓝牙耳机弹窗**（支持 AirPods 4 靠近开盖弹窗）
   - **设置 → 显示 → 屏幕色彩与护眼** / **设置 → 系统 → 游戏模式** / **内存扩展**

## 可选工具

只需一个刷机 ZIP。若要使用项目的自动预检和分区读回脚本，电脑还需要 Git、Python 3 和 Brotli 命令行工具 `brotli`。在 ZIP 所在目录执行下面的命令以取得本次发布的脚本和源码清单。Windows 把 `python3` 换成 `py -3`。请保留原件，使用新目录。

```sh
git -c core.autocrlf=false clone --depth 1 --branch pixelos-17-sagit-1797941963 https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit.git sagit-source
python3 -c "import pathlib,shutil,zipfile; p=pathlib.Path('sagit-source/releases/1797941963'); z=zipfile.ZipFile('PixelOS_sagit-17.0-tuned.zip'); (p/'releasekey.x509.pem').write_bytes(z.read('META-INF/com/android/otacert')); z.extract('boot.img',p); z.extract('recovery.img',p); z.close(); shutil.copyfile('PixelOS_sagit-17.0-tuned.zip',p/'PixelOS_sagit-17.0-tuned.zip')"
```

先核对[发布清单](../releases/1797941963/release.json)的 SHA-256 为 `64406990e2f1c91539083304ebb7a3d27e36345ae0a73a0963a63d213ba7fa92`。工具会校验其余文件。自动预检是手动传包第 5 步的替代方式。手机停留在普通 Recovery 菜单，启用 ADB，执行以下命令。按实际情况回答兼容性与备份提示，核对清单后输入前 12 位 `64406990e2f1`，等脚本提示后再选 Apply from ADB。

```sh
python3 sagit-source/scripts/flash_sagit.py sideload --serial SERIAL --profile tuned --release sagit-source/releases/1797941963
```

无论用哪种方式传包，均可在第 7 步重启前执行下列只读校验。先回到普通 Recovery 菜单，必要时重新启用 ADB。保持分区卸载，等待安装日志、boot 镜像范围、system 和 cust 的新增数据块全部通过，不含置零和擦除范围。如果已经重启，请勿为了找回日志重复安装。

```sh
python3 sagit-source/scripts/verify_sideload.py --serial SERIAL --profile tuned --release sagit-source/releases/1797941963 --sha256 64406990e2f1c91539083304ebb7a3d27e36345ae0a73a0963a63d213ba7fa92
```

## 遇到问题与回退

- 仅临时引导过 Recovery、未写入或清除任何数据时，退出即可回到原系统。
- 已开始写入或状态不明确时，先停在 Recovery，本地保存 `adb -s SERIAL pull /tmp/recovery.log`。循环启动时回到 Fastboot，临时引导已核验的 Recovery，及时保存 `adb -s SERIAL pull /sys/fs/pstore`。核实版本和时间，旧崩溃记录可能留存。
- 需要恢复系统时，先核对原系统完整包、固件、版本时间戳、签名、文件系统和加密兼容性。旧版 R8 及 `v17.0.1`–`v17.0.6` 时间戳更早，直接降级可能被拒绝或损坏数据。优先采用兼容当前数据且重新验签的完整修复包。不要盲刷旧包、混刷 boot 和 vendor、反复格式化或重新上锁。
- 已在同签名 R8 → `v17.0.1 (1797490666)` → `v17.0.2 (1797508722)` → `v17.0.3 (1797579833)` → `v17.0.4 (1797686751)` → `v17.0.5 (1797776073)` → `v17.0.6 (1797878565)` → `v17.0.7 (1797941963)`（含免电脑内置更新器 F2FS `uncrypt` + 常驻 Recovery 自动刷入与同步）路径实测保留数据升级。反馈请附设备代号、版本号、来源系统、复现步骤和脱敏错误摘录。
