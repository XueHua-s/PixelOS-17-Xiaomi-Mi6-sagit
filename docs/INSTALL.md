# 小米 6（sagit）· PixelOS 17 安装与回退

适用版本为 **1797490666**。[下载本次发布](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/tag/pixelos-17-sagit-1797490666) · [实机验证](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/blob/seventeen-tuned/DELIVERY_REPORT.md#优化版-1797490666)

## 先判断能否安装

- **只支持小米 6，Fastboot 产品必须是 `sagit`。** 仅在 6 GB 机型实测。小米 6X、其他设备、未解锁或改过分区的设备请停止。
- 保留原厂静态非 A/B 布局。system 5120 MiB，vendor 使用 832 MiB 的 cust，boot 与 recovery 各 64 MiB。不要创建 super、改 GPT、改动基带或重新上锁。
- 需要 MIUI 9.5.16 或更新固件，并通过包内 `TZ.BF.4.0.6-00178` 检查。固件检查失败时先停止。请勿跳过设备、固件、版本和签名校验。
- 准备可靠 USB 连接、充足电量和[Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)。确保电脑能运行 `adb`、`fastboot`、Python 3 和 Brotli 命令行工具 `brotli`。分区读回需要 Brotli。建议电脑留出至少 6 GB 空间。
- **先做机外备份并验证能恢复。** 备份照片、应用数据、聊天记录、二次验证与密钥。保留本机可用的原系统完整包、固件和 Recovery 救援方案。单独的系统镜像无法恢复私人数据。

| 手机现状 | 数据处理 |
| --- | --- |
| 本项目 R8，增量号 `1797460383`，签名相同、F2FS、文件加密 v1 | 本机实测保留数据。备份后跳过清除数据步骤 |
| MIUI、其他 ROM、不同签名或加密方案 | 没有保留数据保证。按可能清空全部内部存储准备。在未确认兼容性、备份和回退方案前不要继续 |
| 改分区、型号不符、无法确认加密状态或固件 | 停止，先弄清现有布局和恢复路径 |

## 下载和合并

在电脑上新建空目录，下载同一版本的全部附件，保留原文件名。以下两卷为原始 ZIP 的连续字节，无需解压。请勿下载页面底部的 Source code 代替刷机包。

| 文件 | 用途 |
| --- | --- |
| [PixelOS_sagit-17.0-tuned.zip.001](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/PixelOS_sagit-17.0-tuned.zip.001) | 1,100,000,000 字节 |
| [PixelOS_sagit-17.0-tuned.zip.002](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/PixelOS_sagit-17.0-tuned.zip.002) | 1,055,123,557 字节 |
| [join_rom.py](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/join_rom.py) | 离线合并两卷，逐卷及整包验证 |
| [sagit-tools-1797490666.zip](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/sagit-tools-1797490666.zip) | 电脑端检查、临时引导、传包及读回脚本，解压到当前目录 |
| [recovery.img](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/recovery.img) · [boot.img](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/boot.img) | 临时引导 Recovery 及核对 boot，请勿单刷 |
| [release.json](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/release.json) · [releasekey.x509.pem](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/releasekey.x509.pem) · [manifest.xml](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/manifest.xml) | 发布清单、公开证书和源码版本清单，保留在同一目录 |
| [SHA256SUMS.assets](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/SHA256SUMS.assets) · [SHA256SUMS](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797490666/SHA256SUMS) | 下载附件校验表和合并后六个文件的校验表 |

先对照发布页核对校验表的哈希，再核对下载文件。macOS 在该目录用 `shasum -a 256 -c SHA256SUMS.assets`，Linux 用 `sha256sum -c SHA256SUMS.assets`。Windows PowerShell 在该目录运行以下命令。若有任何一项不符，请停下并重新下载相应文件。

```powershell
Get-Content .\SHA256SUMS.assets | ForEach-Object {
    if ($_ -notmatch '^([a-f0-9]{64})  ([a-zA-Z0-9_.-]+)$') { throw "校验表格式错误" }
    $expected = $Matches[1]
    $file = $Matches[2]
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) {
        throw "哈希不符 $file"
    }
}
```

在同一目录运行 `python3 join_rom.py`，Windows 使用 `py -3 join_rom.py`。成功后得到原始签名包。**保留这个 ZIP，不要解压、修改、重新压缩或重签。** 已有同名文件时脚本只校验，不覆盖。合并后将前述命令中的 `SHA256SUMS.assets` 换为 `SHA256SUMS`，再次校验。

| 检查项 | 预期值 |
| --- | --- |
| 完整 ZIP | `PixelOS_sagit-17.0-tuned.zip`，2,155,123,557 字节 |
| ZIP SHA-256 | `ff0b943f50a00fe04167d7d19eace7ac23397b4c1e28081bc6692737aebb35dc` |
| release.json SHA-256 | `18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5` |
| 脚本要求输入的清单前 12 位 | `18a0fbdee69f` |

## 临时引导和安装

以下步骤在刚才的目录执行。解压工具包后，确认 `flash_sagit.py`、`verify_sideload.py` 和 `check_partitions.py` 与 ZIP 同级。Windows 将命令中的 `python3` 换成 `py -3`。一次只接一台设备，`SERIAL` 替换为对应模式显示的真实序列号。不要在帖子或截图里公开序列号。

1. 从关机状态按住电源和音量下进入 Fastboot。查询机型与解锁状态。仅在 `product: sagit` 且 `Device unlocked: true` 的情况下继续。

```sh
fastboot devices
fastboot -s SERIAL getvar product
fastboot -s SERIAL oem device-info
python3 flash_sagit.py check --serial SERIAL
```

2. 临时引导这次发布的 Recovery，按提示输入已核对的清单前 12 位。此步骤不会替换常驻 Recovery。

```sh
python3 flash_sagit.py recovery --serial SERIAL --profile tuned --release .
```

3. 手机进入 **Advanced → Enable ADB**，若已显示 Disable ADB，保持原样。停在普通 Recovery 菜单。用 `adb devices` 检查连接，核实分区大小。下面的命令按顺序应返回 `5368709120`、`872415232`、`67108864`、`67108864`。不同或读取失败时请停止。

```sh
adb devices
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/system
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/cust
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/boot
adb -s SERIAL shell blockdev --getsize64 /dev/block/bootdevice/by-name/recovery
```

4. **同签名 R8 保留数据升级跳过格式化。** 旧 ext4 或不兼容加密方案迁移到本版 F2FS 和文件加密 v1，可能需要在配套 Recovery 手动执行 Factory reset → Format data/factory reset → Format data。**这会清空用户数据和内部存储。** 只在确认确需迁移、备份可恢复且接受数据丢失后执行。不要选 Format system partition。不确定时先停止。

5. 在普通 Recovery 菜单运行传包脚本。请根据实情回答备份和兼容性提示并输入清单前 12 位。**等电脑提示后**才在手机点 **Apply update → Apply from ADB**。电脑将自动发送完整 ZIP。

```sh
python3 flash_sagit.py sideload --serial SERIAL --profile tuned --release .
```

6. 保持 USB 连接，直到手机最终报告安装成功。本次实测电脑端曾停留在约 47%，整包验签约 240 秒。百分比和 `Total xfer` 都不能替代手机端的安装结果。遇到错误或要求跳过验签时请停止，保存日志。

7. **先别重启。** 回到普通 Recovery 菜单。必要时重新启用 ADB。运行只读验证，检查最后一次安装日志、boot 镜像范围和 system、cust 的新增数据块。等待三项均通过，不含擦除和置零范围。若系统已重启，不要为获取丢失的日志重复安装。

```sh
python3 verify_sideload.py --serial SERIAL --profile tuned --release . --sha256 18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5
```

8. 核验通过后点 **Reboot system now**。首次启动会处理应用优化，请耐心等待。进入桌面后检查网络、声音、触控、解锁和原有数据，再正常重启一次。遇到反复重启请先保留首个错误。

## 遇到问题与回退

- 如果只临时启动过 Recovery，确认没有写入或清除数据，退出即可回到原系统。
- 写入已开始或状态不明时，先留在 Recovery 并在本地保存 `adb -s SERIAL pull /tmp/recovery.log`。启动循环时可回到 Fastboot，临时引导已验证的配套 Recovery，保存 `adb -s SERIAL pull /sys/fs/pstore`。先核实时间与版本，旧崩溃记录可能留存。
- 需要恢复系统时，先核对原系统完整包、固件、签名、版本时间戳、数据和加密兼容性。R8 的时间戳更早，直接降级可能被拒绝或损坏数据。优先采用兼容当前数据、重新验签的完整修复包。不要盲刷旧包、混刷 boot 和 vendor、反复格式化或锁回引导程序。
- 实测只有本项目 R8 的升级路径。请保留机外备份。反馈只提供设备代号、构建号、来源系统、复现步骤和去掉个人信息后的错误摘录。
