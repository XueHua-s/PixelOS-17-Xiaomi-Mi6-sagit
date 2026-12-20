# 小米 6（sagit）· PixelOS 17 安装与回退

**[下载完整刷机包（1797776073）](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797776073/PixelOS_sagit-17.0-tuned.zip)**　｜　[发布说明](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797776073)　｜　[实机记录](../DELIVERY_REPORT.md#优化版-1797776073)

构建号 **1797776073**（新增设置内 GitHub 在线自动 OTA 更新、彻底修复游戏二次启动无声、新增充电上限与真旁路供电、下拉「极客面板」+ 单行内存性能浮窗、硬件屏幕色彩与夜间极暗护眼、多生态蓝牙耳机弹窗、Aperture 双摄相机 + Google 相册、游戏模式自定义应用与分辨率缩放、全机型 2 GB + 2 GB 内存扩展与冻结后台自动回收；完整继承热点修复、95°C 近无温控、Plan B 调度/I/O、`RssAnon` LMKD 修复、Adreno V490 与浏览器沙箱修复）。

手机已经运行此版本时无需重复安装；若仍运行旧版 `1797686751`、`1797579833`、`1797508722`、`1797490666` 或基线 R8（`1797460383`），可按本页步骤**保留数据升级**。升级到本版后，未来新版本即可直接在「设置 → 系统 → 系统更新」一键在线自动更新。

## 先判断能否安装

- 仅限引导程序已解锁的 **小米 6**，代号必须是 `sagit`。仅在 6 GB 版本实测。小米 6X、其他型号、未解锁或改过分区的设备请停止。
- 原厂静态非 A/B 分区。system 为 5120 MiB，vendor 使用 832 MiB 的 cust，boot 和 recovery 各 64 MiB。不要创建 super、改 GPT、刷基带或重新上锁。
- 需要 MIUI 9.5.16 或更新固件，并通过包内 `TZ.BF.4.0.6-00178` 检查。检查失败时先停止，勿跳过设备、固件、版本或签名校验。
- **先完成机外备份并验证能恢复。** 照片、应用、聊天记录、二次验证和密钥需单独确认。保留原系统完整包、适用固件和可用的常驻 Recovery。单独刷系统无法恢复私人数据。
- 准备足够电量、稳定的 USB 连接和 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)。确保电脑终端可运行 `adb` 和 `fastboot`。一次只连一台手机。

| 当前系统 | 数据处理 |
| --- | --- |
| 本项目同签名优化版 `1797686751` / `1797579833` / `1797508722` / `1797490666` 或 R8（`1797460383`），F2FS、文件加密 v1 | 已实测保留数据升级。备份后跳过格式化 |
| MIUI、其他 ROM、不同签名、其他文件系统或加密方案 | 没有保留数据保证。按可能清空内部存储准备，先核实兼容性和救援路径 |
| 型号不匹配、改分区、无法确认固件或加密状态 | 停止，先确认实际布局与恢复路径 |

## 方式 A：设置内在线自动更新（1797776073 及之后版本）

当你已经刷入 **`1797776073`** 且常驻 Recovery 为配套 PixelOS Recovery 时，后续发布新版本无需再连接电脑：

1. 打开 **设置 → 系统 → 系统更新**，点右上角「更新设置」，确认开启 **同步更新 Recovery**。
2. 点击 **检查更新**，等待从 GitHub 自动拉取更新日志与下载最新单包（同时支持右上角「本地安装更新包」导入已核验的同签名 ZIP）。
3. 下载并自动通过 SHA-256 与整包 RSA 验签后，点击 **立即安装**。
4. 手机将自动解密准备更新包（F2FS `uncrypt`）、重启进入常驻 PixelOS Recovery 完成验签与分区写入，随后自动重启回到桌面，保留全部应用与数据，并在首次开机自动把常驻 Recovery 同步到新版本。

> [!NOTE]
> 如果手机当前常驻的不是配套 PixelOS Recovery（例如仍是第三方旧 TWRP），首次请先使用下方方式 B 刷入本版，并可选将本版核对通过的 `recovery.img` 写入常驻 Recovery（`fastboot -s SERIAL flash recovery recovery.img`），之后即可全程免电脑在线 OTA。

## 方式 B：电脑线刷 / 首次安装与旧版升级

### 1. 下载并校验文件

在电脑上新建空目录，保存 `PixelOS_sagit-17.0-tuned.zip`。**不要安装 GitHub 自动生成的 Source code。** 从此目录打开终端。完整 ZIP 共 **2,035,804,556 字节**（`1.8960 GiB`，原生小于 2 GiB，未经二次重压）。

| 校验对象 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `PixelOS_sagit-17.0-tuned.zip` | 2,035,804,556 | `43019771e55a4d23ae99df250e81ea977f169613599cb4367cda45afa30b4a81` |
| `recovery.img`（也可从 ZIP 内提取） | 30,470,144 | `b0b298c159426be6e3419e2a11596a73f5a56e373ed2663aff80cebc308adc14` |
| `boot.img`（包内独立核对用） | 16,371,712 | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |

1. 先校验整个 ZIP。Windows PowerShell 运行 `Get-FileHash .\PixelOS_sagit-17.0-tuned.zip -Algorithm SHA256`，macOS 运行 `shasum -a 256 PixelOS_sagit-17.0-tuned.zip`，Linux 运行 `sha256sum PixelOS_sagit-17.0-tuned.zip`。
2. 整包摘要匹配后，可直接从 Release 下载配套 `recovery.img`，或从 ZIP 根目录**单独提取** `recovery.img` 到同一目录（macOS/Linux 可执行 `unzip -n PixelOS_sagit-17.0-tuned.zip recovery.img`），再核对镜像摘要。
3. 任一摘要不符就停止。保持刷机 ZIP 原样，勿重打包或单刷 boot。另有[完整文件摘要](../releases/1797776073/SHA256SUMS)供核验。

### 2. 引导 Recovery 与安装

以下命令中的 `SERIAL` 需替换为当前模式下设备的真实序列号。截图时请遮住序列号。若需要自动预检或安装后分区读回，先看下方的[可选工具](#可选工具)。

1. 关机后按住电源和音量下进入 Fastboot。只在 `product: sagit` 和 `Device unlocked: true` 均得到确认时继续。

```sh
fastboot devices
fastboot -s SERIAL getvar product
fastboot -s SERIAL oem device-info
```

2. 临时引导刚刚核对过的 Recovery（不改动常驻 Recovery）；若希望后续直接在「系统更新」里免电脑自动 OTA，也可先执行 `fastboot -s SERIAL flash recovery recovery.img` 写入常驻 PixelOS Recovery 再引导：

```sh
fastboot -s SERIAL boot recovery.img
```

3. 在手机的普通 Recovery 菜单选择 **Advanced → Enable ADB**。若显示 Disable ADB，则已开启。保持在普通菜单，运行下列检查。产品应为 `sagit`，构建号应为 `1797776073`。四个分区的字节数按顺序应为 `5368709120`、`872415232`、`67108864`、`67108864`。任何一项不同或无法确认，停止安装。

```sh
adb devices
adb -s SERIAL shell getprop ro.product.device
adb -s SERIAL shell getprop ro.build.version.incremental
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/system
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/cust
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/boot
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/recovery
```

4. **同签名 `1797686751` / `1797579833` / `1797508722` / `1797490666` 或 R8 保留数据升级请跳过格式化。** 由 MIUI、旧 ext4 或不兼容的加密方案迁入 F2FS 和文件加密 v1 时，需要在配套 Recovery 执行 Factory reset → Format data/factory reset → Format data。**这会清空用户数据和内部存储。** 只有确认确需迁移、备份可恢复且接受数据丢失后才能执行。不要选 Format system partition。不确定时请停止。
5. 手动安装时，在手机上选择 **Apply update → Apply from ADB**。电脑执行 `adb devices` 确认该机显示 sideload，然后运行下面的传包命令。若选用下文的自动预检脚本，改为按脚本提示操作，不要重复传包。

```sh
adb -s SERIAL sideload PixelOS_sagit-17.0-tuned.zip
```

6. 保持连接，等手机最终报告安装成功。实机传输在 47% 附近停留属正常现象，整包验签与写入约需 4 分钟。百分比和 `Total xfer` 不能替代手机端的安装结果。遇到错误或要求跳过验签时停止，保留首个错误。
7. 回到普通 Recovery 菜单。确认安装成功且无异常后选 **Reboot system now**。首次开机需处理应用优化。进入桌面后建议依次确认联网、声音、触控、解锁、个人热点以及新功能入口：
   - **设置 → 系统 → 系统更新**（建议在右上角开启「同步更新 Recovery」）
   - **设置 → 电池 → 充电保护与旁路供电**（可一键添加下拉「极客面板」快捷磁贴）
   - **设置 → 显示 → 屏幕色彩与护眼**
   - **设置 → 已连接的设备 → 蓝牙耳机弹窗**
   - **设置 → 系统 → 游戏模式** / **内存扩展**（新装全机型默认 2 GB ZRAM + 2 GB 加密闪存扩展；旧版保留数据升级保留原手选值）

## 可选工具

只需一个刷机 ZIP。若要使用项目的自动预检和分区读回脚本，电脑还需要 Git、Python 3 和 Brotli 命令行工具 `brotli`。在 ZIP 所在目录执行下面的命令以取得本次发布的脚本和源码清单。Windows 把 `python3` 换成 `py -3`。请保留原件，使用新目录。

```sh
git -c core.autocrlf=false clone --depth 1 --branch pixelos-17-sagit-1797776073 https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit.git sagit-source
python3 -c "import pathlib,shutil,zipfile; p=pathlib.Path('sagit-source/releases/1797776073'); z=zipfile.ZipFile('PixelOS_sagit-17.0-tuned.zip'); (p/'releasekey.x509.pem').write_bytes(z.read('META-INF/com/android/otacert')); z.extract('boot.img',p); z.extract('recovery.img',p); z.close(); shutil.copyfile('PixelOS_sagit-17.0-tuned.zip',p/'PixelOS_sagit-17.0-tuned.zip')"
```

先核对[发布清单](../releases/1797776073/release.json)的 SHA-256 为 `bbb7baa6a39a7be809cdfa874ba1163299ae712855189bf5b48be5d9eb575d57`。工具会校验其余文件。自动预检是手动传包第 5 步的替代方式。手机停留在普通 Recovery 菜单，启用 ADB，执行以下命令。按实际情况回答兼容性与备份提示，核对清单后输入前 12 位 `bbb7baa6a39a`，等脚本提示后再选 Apply from ADB。

```sh
python3 sagit-source/scripts/flash_sagit.py sideload --serial SERIAL --profile tuned --release sagit-source/releases/1797776073
```

无论用哪种方式传包，均可在第 7 步重启前执行下列只读校验。先回到普通 Recovery 菜单，必要时重新启用 ADB。保持分区卸载，等待安装日志、boot 镜像范围、system 和 cust 的新增数据块全部通过，不含置零和擦除范围。如果已经重启，请勿为了找回日志重复安装。

```sh
python3 sagit-source/scripts/verify_sideload.py --serial SERIAL --profile tuned --release sagit-source/releases/1797776073 --sha256 bbb7baa6a39a7be809cdfa874ba1163299ae712855189bf5b48be5d9eb575d57
```

## 遇到问题与回退

- 仅临时引导过 Recovery、未写入或清除任何数据时，退出即可回到原系统。
- 已开始写入或状态不明确时，先停在 Recovery，本地保存 `adb -s SERIAL pull /tmp/recovery.log`。循环启动时回到 Fastboot，临时引导已核验的 Recovery，及时保存 `adb -s SERIAL pull /sys/fs/pstore`。核实版本和时间，旧崩溃记录可能留存。
- 需要恢复系统时，先核对原系统完整包、固件、版本时间戳、签名、文件系统和加密兼容性。旧版 R8、`1797490666`、`1797508722`、`1797579833` 和 `1797686751` 时间戳更早，直接降级可能被拒绝或损坏数据。优先采用兼容当前数据且重新验签的完整修复包。不要盲刷旧包、混刷 boot 和 vendor、反复格式化或重新上锁。
- 已在同签名 R8 → `1797490666` → `1797508722` → `1797579833` → `1797686751` → `1797776073`（含免电脑内置更新器 F2FS `uncrypt` + 常驻 Recovery 自动刷入与同步）路径实测保留数据升级。反馈请附设备代号、版本号、来源系统、复现步骤和脱敏错误摘录。
