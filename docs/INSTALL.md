# 小米 6（sagit）· PixelOS 17 安装与回退

**[下载完整刷机包](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797686751/PixelOS_sagit-17.0-tuned.zip)**　｜　[发布说明](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797686751)　｜　[实机记录](../DELIVERY_REPORT.md#优化版-1797686751)

构建号 **1797686751**（修复 Wi-Fi 个人热点一开即关 + 按 RAM 分档默认内存扩展：4 GB 默认 2 GB ZRAM、6/8 GB 默认 4 GB ZRAM，闪存扩展默认 2 GB；包含 `1797579833` 的 95°C 近无温控、Plan B 调度/I/O、`RssAnon` LMKD 修复、Adreno V490 与浏览器沙箱修复）。手机已经运行此版本时无需重复安装；若仍运行旧版 `1797579833`、`1797508722`、`1797490666` 或基线 R8（`1797460383`），建议按本页步骤保留数据升级。实机验收记录见[优化版 1797686751](../DELIVERY_REPORT.md#优化版-1797686751)。

## 先判断能否安装

- 仅限引导程序已解锁的 **小米 6**，代号必须是 `sagit`。仅在 6 GB 版本实测。小米 6X、其他型号、未解锁或改过分区的设备请停止。
- 原厂静态非 A/B 分区。system 为 5120 MiB，vendor 使用 832 MiB 的 cust，boot 和 recovery 各 64 MiB。不要创建 super、改 GPT、刷基带或重新上锁。
- 需要 MIUI 9.5.16 或更新固件，并通过包内 `TZ.BF.4.0.6-00178` 检查。检查失败时先停止，勿跳过设备、固件、版本或签名校验。
- **先完成机外备份并验证能恢复。** 照片、应用、聊天记录、二次验证和密钥需单独确认。保留原系统完整包、适用固件和可用的常驻 Recovery。单独刷系统无法恢复私人数据。
- 准备足够电量、稳定的 USB 连接和 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)。确保电脑终端可运行 `adb` 和 `fastboot`。一次只连一台手机。

| 当前系统 | 数据处理 |
| --- | --- |
| 本项目同签名优化版 `1797579833` / `1797508722` / `1797490666` 或 R8（`1797460383`），F2FS、文件加密 v1 | 已实测保留数据升级。备份后跳过格式化 |
| MIUI、其他 ROM、不同签名、其他文件系统或加密方案 | 没有保留数据保证。按可能清空内部存储准备，先核实兼容性和救援路径 |
| 型号不匹配、改分区、无法确认固件或加密状态 | 停止，先确认实际布局与恢复路径 |

## 下载一个 ZIP

在电脑上新建空目录，保存 `PixelOS_sagit-17.0-tuned.zip`。**不要安装 GitHub 自动生成的 Source code。** 从此目录打开终端。完整 ZIP 共 **2,135,430,459 字节**。

| 校验对象 | SHA-256 |
| --- | --- |
| 完整 ZIP | `74e9a2f44082b7ab5ade91436344653481de64a4540cff8b586d343c53a83340` |
| 临时引导用的 recovery.img | `e80552d36c28c30e710e3cba2d8946124ef4225c1083ba25e795c7c106495d8b` |
| 包内独立 boot.img | `b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328` |

1. 先校验整个 ZIP。Windows PowerShell 运行 `Get-FileHash .\PixelOS_sagit-17.0-tuned.zip -Algorithm SHA256`，macOS 运行 `shasum -a 256 PixelOS_sagit-17.0-tuned.zip`，Linux 运行 `sha256sum PixelOS_sagit-17.0-tuned.zip`。
2. 整包摘要匹配后，从 ZIP 根目录**单独提取** `recovery.img` 到同一目录。可用解压软件，也可在 macOS 和 Linux 执行 `unzip -n PixelOS_sagit-17.0-tuned.zip recovery.img`。用上一步的命令改成该文件名核对镜像摘要。如需单独保存 `boot.img`，用相同方法提取并核对。
3. 任一摘要不符就停止。保持刷机 ZIP 原样，勿重打包或单刷 boot。另有[完整文件摘要](../releases/1797686751/SHA256SUMS)供核验。

## 临时引导与安装

以下命令中的 `SERIAL` 需替换为当前模式下设备的真实序列号。截图时请遮住序列号。若需要自动预检或安装后分区读回，先看下方的[可选工具](#可选工具)。

1. 关机后按住电源和音量下进入 Fastboot。只在 `product: sagit` 和 `Device unlocked: true` 均得到确认时继续。

```sh
fastboot devices
fastboot -s SERIAL getvar product
fastboot -s SERIAL oem device-info
```

2. 临时引导刚刚核对过的 Recovery。该命令不写入常驻 Recovery。

```sh
fastboot -s SERIAL boot recovery.img
```

3. 在手机的普通 Recovery 菜单选择 **Advanced → Enable ADB**。若显示 Disable ADB，则已开启。保持在普通菜单，运行下列检查。产品应为 `sagit`，构建号应为 `1797686751`。四个分区的字节数按顺序应为 `5368709120`、`872415232`、`67108864`、`67108864`。任何一项不同或无法确认，停止安装。

```sh
adb devices
adb -s SERIAL shell getprop ro.product.device
adb -s SERIAL shell getprop ro.build.version.incremental
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/system
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/cust
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/boot
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/recovery
```

4. **同签名 `1797579833` / `1797508722` / `1797490666` 或 R8 保留数据升级请跳过格式化。** 由旧 ext4 或不兼容的加密方案迁入 F2FS 和文件加密 v1 时，可能需要在配套 Recovery 执行 Factory reset → Format data/factory reset → Format data。**这会清空用户数据和内部存储。** 只有确认确需迁移、备份可恢复且接受数据丢失后才能执行。不要选 Format system partition。不确定时请停止。
5. 手动安装时，在手机上选择 **Apply update → Apply from ADB**。电脑执行 `adb devices` 确认该机显示 sideload，然后运行下面的传包命令。若选用下文的自动预检脚本，改为按脚本提示操作，不要重复传包。

```sh
adb -s SERIAL sideload PixelOS_sagit-17.0-tuned.zip
```

6. 保持连接，等手机最终报告安装成功。实机传输曾在 47% 附近停留，验签约 247 秒。百分比和 `Total xfer` 不能替代手机端的安装结果。遇到错误或要求跳过验签时停止，保留首个错误。
7. 回到普通 Recovery 菜单。建议在重启前按下文进行只读分区验证。确认安装成功且无异常后选 **Reboot system now**。首次开机需处理应用优化。进入桌面后检查联网、声音、触控、解锁、浏览器网页渲染、个人热点、原有数据及“设置 → 系统 → 内存扩展”（新装默认：4 GB 机型 2 GB ZRAM + 2 GB 闪存扩展，6/8 GB 机型 4 GB ZRAM + 2 GB 闪存扩展；旧版保留数据升级保留原手选值），再做一次正常重启。

## 可选工具

只需一个刷机 ZIP。若要使用项目的自动预检和分区读回脚本，电脑还需要 Git、Python 3 和 Brotli 命令行工具 `brotli`。在 ZIP 所在目录执行下面的命令以取得本次发布的脚本和源码清单。Windows 把 `python3` 换成 `py -3`。请保留原件，使用新目录。

```sh
git -c core.autocrlf=false clone --depth 1 --branch pixelos-17-sagit-1797686751 https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit.git sagit-source
python3 -c "import pathlib,shutil,zipfile; p=pathlib.Path('sagit-source/releases/1797686751'); z=zipfile.ZipFile('PixelOS_sagit-17.0-tuned.zip'); (p/'releasekey.x509.pem').write_bytes(z.read('META-INF/com/android/otacert')); z.extract('boot.img',p); z.extract('recovery.img',p); z.close(); shutil.copyfile('PixelOS_sagit-17.0-tuned.zip',p/'PixelOS_sagit-17.0-tuned.zip')"
```

先核对[发布清单](../releases/1797686751/release.json)的 SHA-256 为 `f65d1b5661a3a9c0853f947a743bb75fe324af6317ad3b0d99c117fa61f5d388`。工具会校验其余文件。自动预检是手动传包第 5 步的替代方式。手机停留在普通 Recovery 菜单，启用 ADB，执行以下命令。按实际情况回答兼容性与备份提示，核对清单后输入前 12 位 `f65d1b5661a3`，等脚本提示后再选 Apply from ADB。

```sh
python3 sagit-source/scripts/flash_sagit.py sideload --serial SERIAL --profile tuned --release sagit-source/releases/1797686751
```

无论用哪种方式传包，均可在第 7 步重启前执行下列只读校验。先回到普通 Recovery 菜单，必要时重新启用 ADB。保持分区卸载，等待安装日志、boot 镜像范围、system 和 cust 的新增数据块全部通过，不含置零和擦除范围。如果已经重启，请勿为了找回日志重复安装。

```sh
python3 sagit-source/scripts/verify_sideload.py --serial SERIAL --profile tuned --release sagit-source/releases/1797686751 --sha256 f65d1b5661a3a9c0853f947a743bb75fe324af6317ad3b0d99c117fa61f5d388
```

## 遇到问题与回退

- 仅临时引导过 Recovery、未写入或清除任何数据时，退出即可回到原系统。
- 已开始写入或状态不明确时，先停在 Recovery，本地保存 `adb -s SERIAL pull /tmp/recovery.log`。循环启动时回到 Fastboot，临时引导已核验的 Recovery，及时保存 `adb -s SERIAL pull /sys/fs/pstore`。核实版本和时间，旧崩溃记录可能留存。
- 需要恢复系统时，先核对原系统完整包、固件、版本时间戳、签名、文件系统和加密兼容性。旧版 R8、`1797490666`、`1797508722` 和 `1797579833` 时间戳更早，直接降级可能被拒绝或损坏数据。优先采用兼容当前数据且重新验签的完整修复包。不要盲刷旧包、混刷 boot 和 vendor、反复格式化或重新上锁。
- 已在同签名 R8 → `1797490666` → `1797508722` → `1797579833` → `1797686751` 路径实测保留数据升级。反馈请附设备代号、版本号、来源系统、复现步骤和脱敏错误摘录。
