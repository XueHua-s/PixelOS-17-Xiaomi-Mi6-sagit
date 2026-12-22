# 小米 6 PixelOS 17 编译与验收指南

全量源码、编译和签名均在 Windows x64 的 WSL2 内进行。Windows 或 macOS 可通过 USB 验机、临时启动和卡刷。实际构建记录见[交付报告](DELIVERY_REPORT.md)。只使用发布检查全部通过的配套文件，不能直接安装编译目录里的测试包。

**顺序不可跳过。** 在 WSL2 构建基线，把基线装到小米 6，亲自确认桌面、Wi-Fi、触控与声音正常，再回到同一 WSL2 工作区确认，最后构建调优版。构建不会自动操作手机。

下载公开优化版 `v17.0.7`（`1797941963`）后，请先阅读[单包安装与回退](docs/INSTALL.md)。构建者可查阅[原始验收步骤](#从-r8-升级与故障回退)。

主控仓的 `origin` 指向 [XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit)，默认分支为 `seventeen-tuned`，本地基线和优化分支跟踪各自的 origin 分支。`upstream` 指向 [PixelOS-AOSP/android_manifest](https://github.com/PixelOS-AOSP/android_manifest)，本次基于 `seventeen` 的 `f6569165434bab2e0e5b342d043aa873f66515c4`。WSL2 下两套 `.repo/manifests` 是 repo 工具管理的独立检出，其 origin 指向 PixelOS。请保留设备树和内核各自的 LineageOS 来源。

## 1. 准备 Windows 和 WSL2

管理员 PowerShell 先查环境。已有合格发行版就直接使用。

```powershell
wsl --status
wsl -l -v
```

若尚未安装，请先保存工作并确认允许启用虚拟化组件和重启，然后按 [Microsoft 的 WSL 安装说明](https://learn.microsoft.com/windows/wsl/install) 执行 `wsl --install -d Ubuntu-24.04`，按提示重启并创建 Linux 普通用户。也可选 Ubuntu 22.04。确认 `wsl -l -v` 的 VERSION 为 2，Linux 内 `uname -m` 为 `x86_64`。

- WSL2 可见 RAM 与 Swap 合计至少 48 GB。例如物理内存 32 GB 时可在用户目录的 `.wslconfig` 合并下面的设置，给 Windows 留出内存。保存所有 WSL 会话中的工作后才可执行 `wsl --shutdown` 使设置生效。详情见 [WSL 资源配置](https://learn.microsoft.com/windows/wsl/wsl-config)。
- 每次启动同步前，工作目录所在 ext4 文件系统必须有至少 450 GB **空闲空间**。还要检查 Windows 上承载 VHDX 的实际分区，虚拟盘内的空闲量可能高于宿主盘可用量。两套源码和输出分开保存，保留基线树时调优版仍须有足够空间。若空间不足，先备份再迁移已验收的 `baseline/source` 至另一原生 ext4 卷，保留 `releases/baseline`、验收记录和密钥。不要把源码目录链接至 NTFS。
- 已完整同步的同一检查点用 `--resume` 离线续建时，预算仍为 450 GB。脚本仅计入该配置 `source/out` 在同一 ext4 上已分配的空间，最多 150 GB，至少要有 300 GB 实际空闲。它校验检查点、同步和源码记录，拒绝重定向的输出目录。其他分支的中间文件不计入。
- 用户主目录、主控仓、源码、临时文件、输出和密钥均须位于原生 ext4。不要使用 `/mnt/*`、网络盘、特殊字符路径或 root 用户。构建不执行系统清理、强制同步或 Git 重置。

```ini
[wsl2]
memory=14GB
swap=38GB
processors=8
```

此次实测主机为 32 GB 内存，先采用上述配置。Windows 空闲内存增长后，把 `memory` 上调至 `18GB`，保留 38 GB 交换空间和 8 个处理器，脚本据当时的可用内存将并发从 3 提高到 5。实际可用内存取决于其他程序的负载，编译中不要关停 WSL。若重启后使用独立签名卷，先解锁再重试。

在 Ubuntu 普通用户终端准备主控仓。Git 身份用自己的实际设置，已有设置可省略。

```bash
cd ~
sudo apt-get update
sudo apt-get install -y git python3
git config --global user.name "Your Name"
git config --global user.email "your-email@example.com"
git clone -b seventeen-tuned https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit.git ~/pixelos-sagit
cd ~/pixelos-sagit
git fetch origin --tags
findmnt -T "$HOME" -no FSTYPE
df -h "$HOME"
free -h
./scripts/setup_wsl2.sh --install
```

`--install` 使用 sudo 安装编译依赖。已有完整环境时运行 `./scripts/setup_wsl2.sh` 只做预检，尚不拉取源码。Ubuntu 软件源需启用 main、universe 和 multiverse。[`repo` 位于 multiverse](https://packages.ubuntu.com/repo)，可用 `apt-cache policy repo` 确认有候选版本。Repo 安装与校验参见 [AOSP 主机构建要求](https://source.android.com/docs/setup/start/requirements)。预先确认 GitHub、GitLab、Android Git、Git LFS 可访问，必要的私有仓访问权限须在 WSL2 内配置好。不要把令牌写入 URL、清单或日志。

预检和构建都会检查 Git LFS 的 `filter.lfs.process`、`filter.lfs.required`。若新用户尚未配置过滤器，请在 WSL2 普通用户终端运行 `git lfs install --skip-repo`，再运行 `./scripts/setup_wsl2.sh`。已有自定义配置时先用 `git config --show-origin --get-regexp '^filter\.lfs\.'` 检查，禁用跳过下载的设置。构建前会清除传入的 `GIT_*` 环境变量，Git 凭证与下载配置需在 WSL2 中有效。

### 保护签名目录

若主机已提供受保护的加密存储，沿用原方案。对于全新且尚无密钥的 WSL2 环境，本仓库提供独立加密卷。它只在 Linux ext4 内新建一个 96 MiB 的普通文件，使用 LUKS2 加密，内部文件系统也是 ext4。辅助程序拒绝接管已有密钥目录。不要为已有签名身份重复初始化。

首次部署时先核对可信的两个脚本。Ubuntu 需要 `cryptsetup-bin`、`e2fsprogs`、`util-linux` 和 Python 3。示例使用专用账户 `sagit`，在 Windows PowerShell 中执行。其余环境按实际发行版和普通用户名修改变量。

```powershell
$distro = 'Ubuntu-24.04'
$builder = 'sagit'
$scripts = "/home/$builder/pixelos-sagit/scripts"
$tools = Join-Path $HOME 'sagit-wsl-setup\keys'
New-Item -ItemType Directory -Force -Path $tools | Out-Null
$dest = wsl.exe -d $distro -u $builder --exec /usr/bin/wslpath -u $tools
if ($LASTEXITCODE -ne 0 -or !$dest) { throw 'Cannot locate the Windows tools folder.' }
wsl.exe -d $distro -u $builder --exec /bin/cp "$scripts/wsl_key_volume.ps1" "$scripts/wsl_key_volume.sh" $dest
if ($LASTEXITCODE -ne 0) { throw 'Cannot copy public helper scripts.' }
wsl.exe -d $distro -u root --exec /usr/bin/install -o root -g root -m 0700 "$scripts/wsl_key_volume.sh" /usr/local/sbin/sagit-key-volume
if ($LASTEXITCODE -ne 0) { throw 'Cannot install the trusted helper.' }
Set-Location $tools
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\wsl_key_volume.ps1 -Distro $distro -BuildUser $builder -Action status
```

只在状态为 `absent` 且确实需要全新卷时运行一次 `-Action init`。空卷初始化后，在首次签名前用 `-Action close` 关闭，再从同一 Windows 用户的新会话调用 `-Action open`。每次重启 WSL 后先打开该卷，检查状态为 `open`，再启动构建。运行中不要卸载。构建和备份完成后可以关闭。若状态为 `mapped`，先排查挂载失败原因，确认无人使用后关闭映射并重新打开。遇到初始化中断或身份不符时保留原文件，切勿重复格式化。

```powershell
Set-Location (Join-Path $HOME 'sagit-wsl-setup\keys')
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\wsl_key_volume.ps1 -Distro Ubuntu-24.04 -BuildUser sagit -Action open
wsl.exe -d Ubuntu-24.04 -u sagit --exec findmnt -M /home/sagit/.sagit-release-keys -no SOURCE,FSTYPE,OPTIONS
```

上述实例的挂载来源应为 `/dev/mapper/sagit-signing-sagit`，文件系统应为 ext4，目录应归编译用户所有且权限为 `0700`。卷关闭时，底层目录为 root 私有。Windows 只处理卷的随机解锁值，通过 [DPAPI CurrentUser](https://learn.microsoft.com/dotnet/api/system.security.cryptography.dataprotectionscope) 保护。Linux 端将密文封装和卷文件保存在 `/var/lib/sagit-signing/<用户>/`。签名私钥留在 WSL2，挂载期间构建用户与 root 能够读取它们。**重装 Windows 或丢失用户配置后可能无法解锁。** 首次签名完成后另做可独立恢复的离线加密备份，包含签名目录内所有密钥和证书，排除文件系统的 `lost+found` 目录，并核对恢复后的证书指纹。

若关闭后状态为 `mapped`，说明卷尚未锁定。先确认构建已经结束，再核对映射的打开计数和各挂载命名空间。实测 WSL 后台服务曾保留该卷的独立挂载。只处理已经核实的签名卷，勿强制卸载或重新初始化。解除占用后重新执行 `-Action close`，确认 `-Action status` 返回 `closed`。

## 2. 一键构建基线

**首次创建本地签名身份**才使用 `--init-keys`。若已有本项目的完整密钥目录，先安全恢复，再去掉该参数。所有命令从 `~/pixelos-sagit` 执行。

```bash
./scripts/build_wsl2.sh baseline --init-keys
```

`baseline` 等同于 `checkpoint-phase1-bringup`。主控仓保持在 `seventeen-tuned`，脚本通过 Git 归档从指定标签提取清单、补丁、应用器和分区检查器。调优补丁不会进入基线。默认工作根目录为 `~/pixelos-17`，默认密钥目录为 `~/.sagit-release-keys`。可用 `--work` 和 `--keys` 指定相互独立的目录，后续命令保持相同参数。

**网络较慢时可选浅克隆。** 首次构建可改用 `./scripts/build_wsl2.sh baseline --init-keys --depth=1`。这个选项让 `repo init` 请求一层历史并关闭 clone bundle。源码文件、预编译件和 LFS 内容仍须完整下载。同步会跳过无关标签，显式请求清单中的 Android 17 和设备标签。固定提交按 SHA 和 upstream 获取，不会替换成分支最新提交。Repo 允许清单单独指定深度，已下载的完整历史会保留。若服务器拒绝按 SHA 提供对象，Repo 可能为该项目补拉历史。参见 [Repo 的抓取实现](https://gerrit.googlesource.com/git-repo/+/refs/heads/stable/project.py)。

浅克隆模式增加 `--optimized-fetch --retry-fetches=4`，使 Repo 在重试时复用本地已有的固定提交，并对暂时性网络错误进行有限重试。每次同步完成仍会复核标签、提交、GMS 的 LFS 文件 SHA-256 和图形库。网络中断后在原工作区重跑相同命令并保留 `--depth=1`，Repo 会记住之前的深度。新的工作区省略该参数时沿用默认同步方式。调优版在完成真机验收后也可单独选用 `./scripts/build_wsl2.sh tuned --depth=1`。

1. 校验环境及内存，在 `~/pixelos-17/baseline/source` 运行 `repo init -u https://github.com/PixelOS-AOSP/android_manifest.git -b seventeen --git-lfs`，安装对应的 `.repo/local_manifests/sagit.xml`，执行 `repo sync --current-branch --fail-fast`。同步并发最多 4。核对三个开发仓标签和固定提交，核对 40 项 Adreno 图形库 SHA-1，检查并应用补丁，保存 `repo manifest -r`。分支依赖可能移动，复现时需同时保留产物中的清单和主仓标签。
2. 执行 `source build/envsetup.sh`、`breakfast sagit`、`m bootimage`、`m pixelos`、`m target-files-package otatools`。PixelOS 的 breakfast 默认拼出 `custom_sagit`，脚本仅在该 Bash 子进程中把产品转交给已注册的 `lineage_sagit`，保留平台发布代号与 userdebug。编译并发按可用内存预留 2 GB 后每 3 GB 一个任务，最多 8 个，并留出一个 CPU，最低 1 个任务。Swap 只用于缓冲峰值。仍需监控系统 OOM。
3. 检查原始镜像、target-files、FCM 5 与非 A/B 约束。按 [AOSP 发布签名流程](https://source.android.com/docs/core/ota/sign_builds) 用 `sign_target_files_apks` 重新签署系统 APK、APEX 容器及载荷，保留预签名组件。检查已签 target-files 的 VINTF、系统发布标签、OTA 证书和镜像展开尺寸。用 `ota_from_target_files` 生成卡刷包，复核 OTA 设备、固件断言、整包签名、内含 boot 与独立镜像的一致性。签名中间包在专用临时目录中，最终文件仅在全部检查通过后发布。
4. 本地密钥由 OpenSSL 生成并以无口令的私钥文件存放，以便无人值守签名。只在受保护的加密磁盘使用，密钥目录权限为 `0700`。**立即做离线加密备份，私钥不得上传、提交、复制给刷机主机或写入报告。** 同一设备升级必须沿用整套密钥。已存在的文件不会被覆盖。若缺失部分密钥，先从备份恢复，不要随意重新生成。

### 从已同步的基线重试

完整同步和基线补丁已成功后，可用 `./scripts/build_wsl2.sh baseline --resume --init-keys` 重试首次签名之前的失败。已有完整密钥时省略 `--init-keys`。先检查密钥卷与剩余空间，保留 `baseline/source` 和 `baseline/synced`。更新主控仓只使用经过核验的提交。不要删除状态记录、移动原始标签或在源码树中手工混入新补丁。

`--resume` 使用本地清单和已下载的引用。控制器核对全部工程 HEAD、链接、复制文件、未跟踪文件、原始补丁、GMS 和 GPU，再按 [Phase 5 清单](patches/phase5-bringup/series) 叠加兼容修复。保留 `source-state.json` 和 `phase5-index.json`。已知上游清单 `f6569165` 仍链接 `vendor/pixel/extract-utils/extract-all.sh`，对应提交 `1d33f800` 只有 Python 版本。仅该精确组合允许保留上游的原始悬空链接。

发布记录包含控制仓提交及各兼容补丁哈希。原始标签仅标识初始输入，复现还需对应控制仓提交和随包保存的完整清单。兼容修复变更后，须重新构建并验证基线。对签名前后两份 target-files 都检查 VINTF 执行标记、内核版本和配置、FCM 5 的内核约束。

若提示 `target-files 中的 boot.img 与本次构建不符`，先核查 `META/boot_ramdisk_node_list` 和 `META/boot_filesystem_config.txt`，检查重打包时是否保留四个设备节点及其文件模式。勿手工替换 ZIP 内文件。签名工具与构建工具使用的 gzip 实现可能不同。签名后另核对整个 `Image.gz-dtb` 和解压后的 cpio 字节，并核对最终 OTA 中的 `boot.img` 与独立签名产物的 SHA-256。

构建日志在 `~/pixelos-17/baseline/build-*.log`，可用 `tail -f` 查看。签名与同步错误显示于终端。只使用 `~/pixelos-17/releases/baseline/` 下的产物，保留构建终端打印的完整清单 SHA-256。

| 文件 | 用途 |
| --- | --- |
| `PixelOS_sagit-17.0-baseline.zip` | 完整非 A/B 卡刷包 |
| `boot.img`、`recovery.img` | 来自签名后的 target-files，可按需临时启动 |
| `release.json` | 产物 SHA-256、主控提交、检查点和 OTA 元数据 |
| `releasekey.x509.pem`、`manifest.xml` | OTA 公钥证书、源码版本记录 |

## 3. USB 验机和安装

R8 验机候选的增量号为 `1797460383`，清单见[R8 签名与校验](DELIVERY_REPORT.md#r8-签名与校验)。Windows 导出目录为 `%USERPROFILE%\sagit-export\baseline-e616f14-fb754e8c2023\`。旧目录 `sagit-export\baseline\` 仍为 R6，禁止刷入。下文示例中的发布路径均须替换成已核验的当前目录。读回工具使用 WSL2 输出的完整清单哈希，R8 为 `fb754e8c202360dd83deb9821e53ad3f7d2a2dcb7ac9fa2f86b0c0514b8ec678`。

**以下六套旧包均已停用。** 以 `release.json` 的 SHA-256 前 12 位识别。

| 清单哈希前缀 | 停用原因 |
| --- | --- |
| `a2382e4da0ea` | bionic 初始化失败，内核崩溃 |
| `1b01b1a91c79` | Binder 节点标签错误，服务反复重启 |
| `718ff4a5dd6e` | 缺少 F2FS 项目配额回调，用户与组的配额也会停用 |
| `958214051208` | 安装后停在 MI 标志，强制加载的供电事件过滤器含 4.4 不支持的循环 |
| `6009bfbc1be3` | 电源服务缺少显示客户端库，启动看门狗反复终止系统进程 |
| `e877805f17f1` | 通过签名和分区读回校验，进入初始设置后反复返回开机画面 |

详见[第六套的启动记录](DELIVERY_REPORT.md#第六套进入设置后的重启)、[真机排错记录](DELIVERY_REPORT.md#真机启动排错)和[过滤器复核](DELIVERY_REPORT.md#首次启动与供电事件过滤器)。仅包含 0008 至 0013 修复的基线仍有启动故障。使用包含 `27d00a9` 的刷机脚本，确认脚本哈希与交付报告一致。临时启动的 TWRP 3.7.0_9-0 实测没有 F2FS 支持，只用于读取崩溃记录。

构建后，在 WSL2 主控仓运行以下检查。对照[电源服务故障记录](DELIVERY_REPORT.md#开机动画与电源服务)，发现缺失、位宽错误或可见性待核实时先停止安装。直接依赖通过后仍需真机启动验证。

```bash
python3 -B tools/check_vendor_deps.py ~/pixelos-17/baseline/source/out/target/product/sagit --strict
```

### 检查 ANT 和 Google Play 服务

R8 及之后的两条构建链必须包含 0014 至 0018。R7 在传递大图时会导致应用崩溃，仅保留历史记录。按[位图和匿名内存测试](tools/memfd/README.md)复核 10 组图像与映射权限。仅更换 boot 无法修复 system 内的 ANT 和 GMS。用 WSL2 的宿主工具先检查编译产物，签名后还要检查从 OTA 还原的 system 镜像中相同路径的文件。

```bash
cd ~/pixelos-sagit
S=~/pixelos-17/baseline/source
H="$S/out/host/linux-x86/bin"
P="$S/out/target/product/sagit/system"
G="$P/product/priv-app/PrebuiltGmsCore/PrebuiltGmsCore.apk"
python3 -B tools/check_ant_receiver.py --dexdump "$H/dexdump" "$P/system_ext/app/AntHalService-Soong/AntHalService-Soong.apk"
echo "c497bb73e10f6b94d7d59be2befe04dfae2728721deaeb921bec41d8747519b5  $G" | sha256sum -c -
"$H/apksigner" verify --print-certs "$G"
"$H/aapt2" dump badging "$G" | grep '^package:'
test ! -e "$P/product/apex/com.google.android.gmssystem.prodvic.apex"
```

原 Google 证书 SHA-256 为 `5f2391277b1dbd489000467e4c2fa6af802430080457dce2f618992e9dfb5402`。包名必须为 `com.google.android.gms`。设置完成并授权 USB 调试后，检查 `adb shell pm path com.google.android.gms` 和 `adb shell pm path com.android.vending`。还需单独验证服务运行、联网和更新。原签名不会自动带来设备认证。

### 安装前确认

如果手机已经用第四套 Recovery 格式化为对应的 F2FS，更新同一签名、同一布局的修复版时，先核实文件系统和备份，**跳过恢复出厂设置**。若 `adb devices` 显示 `unauthorized`，在 PixelOS Recovery 里选 Advanced → Enable ADB，等状态变为 `recovery` 再执行预检。若首次启动停在 MI 标志，优先保留 `/sys/fs/pstore/` 中的记录，避免重复重启。供电事件的[回归测试](tools/health-filter/README.md)分别验证加载和实际过滤行为，正常开机后还应核对 `bpf.progs_loaded`、`sys.boot_completed` 与电池状态更新。

**先核实备份、设备与恢复能力。** 仅适用已解锁的小米 6 `sagit`，先准备可恢复的旧系统、经过验证的机外个人数据备份、充足电量和可靠 USB 连接。固件要求 MIUI 9.5.16 或更新，并须通过包内的 `TZ.BF.4.0.6-00178` 检查。遇到不匹配或签名错误时停止，不移除断言或关闭验签。

本机保留物理非 A/B 分区，system 为 5120 MiB，vendor 使用 832 MiB 的 cust，boot 和 recovery 各 64 MiB。没有 super、动态分区转换或 GPT 改写步骤。若设备已被改分区，先停止并核实实际布局。本次实测的 ext4、fscrypt v2 数据分区迁移到本版 F2FS 和 fscrypt v1 需要在兼容 recovery 中**单独确认并手动格式化数据**，这会清空内部存储。使用真实分区尺寸、4 KiB、project quota，保持 casefold、压缩和 packed SSA 关闭。已有兼容数据布局且签名一致时不要例行格式化。脚本不会格式化、解锁、改分区、直接写入镜像或自动重启。

USB 主机安装 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools) 和 Python 3.9 或更新版本，确认能直接运行 `adb` 和 `fastboot`。选择下面一套主机流程。执行脚本时只用可信主控仓的 `scripts/flash_sagit.py`。

### Windows 主机

用资源管理器从 `\\wsl.localhost\Ubuntu-24.04\home\你的用户名\pixelos-17\releases\baseline` 复制整个产物目录至 Windows，例如 `C:\sagit\baseline`，再单独复制主控仓的 `scripts\flash_sagit.py` 至 `C:\sagit`。使用 22.04 时按实际发行版名调整。PowerShell 核对哈希与 WSL 构建终端输出完全一致。手机手动进入 fastboot，按实际序列号替换 SERIAL。

```powershell
cd C:\sagit
Get-FileHash .\baseline\release.json -Algorithm SHA256
fastboot devices
py -3 .\flash_sagit.py check --serial SERIAL
```

核对型号和哈希后，如确需临时启动，手动选择其中一个命令。单独临时启动 boot 需要相容的已装系统，不能证明这份完整 ROM 已通过验收。

```powershell
py -3 .\flash_sagit.py boot --serial SERIAL --profile baseline --release .\baseline
py -3 .\flash_sagit.py recovery --serial SERIAL --profile baseline --release .\baseline
```

手机进入兼容且支持 ADB shell 的 recovery 后，先在 Advanced 中选择 Enable ADB，回到主菜单。每次重新临时启动后都要复核连接。使用此时 `adb devices` 列出的序列号。

```powershell
adb devices
py -3 .\flash_sagit.py sideload --serial SERIAL --profile baseline --release .\baseline
```

### Mac 主机

Mac 可用 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 中的 adb 和 fastboot。手机关机后同时按住音量下和电源键进入 fastboot，见[小米说明](https://www.mi.com/global/support/faq/details/KA-550626/)。用支持数据传输的 USB 线直连。若设备列表为空，先检查数据线、接口和当前启动模式。fastboot 和 adb 分属不同模式。初次核验可以只执行 `fastboot devices` 与 `fastboot -s SERIAL getvar product`，必须得到 sagit。若引导程序未解锁，停止，不要尝试绕过或自动解锁。

只传输已完成的产物。可从 WSL2 将整份 `releases/baseline` 经已核实主机密钥的 SSH/SCP 复制到 Mac 上的专用空目录，或使用受信任的加密移动存储。若 Mac 已可 SSH 连接 Windows，也可先复制到 Windows 用户目录的专用导出文件夹，再在 Mac 拉取。不要为传输开放公网服务。**不传源码树、密钥或工作区。**

例如在 WSL2 将输出复制到 Windows 的新导出目录。先替换用户名和导出目录名。这里只向 NTFS 复制已签成品。

```bash
EXPORT=/mnt/c/Users/WINDOWS_USER/sagit-export
mkdir "$EXPORT" && cp -R ~/pixelos-17/releases/baseline "$EXPORT/"
```

在 Mac 上替换 Windows SSH 端点，首次连接须核对服务器密钥指纹。先核实 Mac 有足够空间保存完整目录，空间不足时保留 Windows 端导出副本。单独的 recovery 和 boot 不能代替完整目录执行卡刷。核对清单哈希与 WSL 记录完全一致后，手动进入 fastboot。

```bash
cd "$HOME/Desktop/Project/pixelos-sagit"
DEST="$(mktemp -d "$HOME/sagit-release.XXXXXXXX")"
scp -r WINDOWS_USER@WINDOWS_HOST:sagit-export/baseline "$DEST/"
shasum -a 256 "$DEST/baseline/release.json"
fastboot devices
python3 -B scripts/flash_sagit.py check --serial SERIAL
```

按需选择一个临时启动命令。手机进入 recovery 主菜单后，再执行最后两行进行安装。

```bash
python3 -B scripts/flash_sagit.py boot --serial SERIAL --profile baseline --release "$DEST/baseline"
python3 -B scripts/flash_sagit.py recovery --serial SERIAL --profile baseline --release "$DEST/baseline"
adb devices
python3 -B scripts/flash_sagit.py sideload --serial SERIAL --profile baseline --release "$DEST/baseline"
```

**开始安装前先验证数据与回退准备。** 备份并核实能够恢复照片、应用和聊天记录。启动镜像、恢复镜像及系统分区的副本都不含这些内容。先核实固件、设备布局、回退路径、配套 Recovery 和签名。可用[内存测试](tools/fscrypt/README.md)检查配额及加密读写。确需迁移时，须在获得单独的清除授权后才能手动选择 Factory reset → Format data/factory reset → Format data。此操作会清空内部存储和缓存。不要选择 Format system partition。检查提示和新的 F2FS 超级块后，再继续安装。签名或版本检查失败时停止并保存日志。

### 同一设备上的保留数据升级

已使用本项目签名基线且 userdata 为 F2FS、文件加密为 v1 的手机，不执行上面的迁移步骤。先确认已备份需要保留的个人数据，且保留已验证的原系统、boot 和 Recovery。以下离线检查在进入 Recovery 前执行。两份清单的 SHA-256 应取自对应的 WSL2 构建记录，`CURRENT` 和 `NEXT` 是两个独立的发布目录。基线升级到新基线时改用 `--profile baseline`。

```bash
python3 -B scripts/check_upgrade.py --current "$CURRENT" --target "$NEXT" \
  --current-id "$CURRENT_SHA256" --target-id "$NEXT_SHA256" --profile tuned
```

工具逐项核对文件、证书、版本、完整包转移表、内置 boot 与更新程序。逐字匹配已经审查的更新脚本，仅允许日期、时间戳和产品标识在限定格式内变化。固定写入目标为 system、cust 和 boot。允许删除可重建的 `/data/system/package_cache`。新版本脚本、更新程序或签名变化均需重新审核。此检查不执行 ADB 操作，也不能替代 WSL2 和 Recovery 的整包验签。另须比对实际 fstab、当前系统增量号、两处 F2FS 标识和启动控制块。发现要求清除数据或无法解密时，留在 Recovery 保存日志，禁止选择恢复出厂或格式化。

### 配套 Recovery 与传包

1. 两种主机都先通过只读命令核实 `sagit`。临时启动只调用 `fastboot boot`。在同次发布的 PixelOS Recovery 内启用 ADB，停在菜单。不要选择 Reboot to recovery，临时引导的环境会在重启时消失。
2. 运行上面的 sideload 脚本。用 `adb devices -l` 核对序列号、`product:lineage_sagit`、`model:MI_6` 和 `device:sagit`。这台手机原有的 LineageOS Recovery 显示 `product:sagit`，使用另一组 OTA 证书。若环境变更，返回 Fastboot，重新临时启动本次发布的 Recovery。不要跳过签名检查。
3. 主菜单必须提供 ADB shell，内核必须支持 F2FS。部分临时引导的设备在 `ro.bootmode` 中显示 `unknown`，此时 ADB 状态必须为 `recovery`。核对 recovery 服务、增量版本与 `/system/etc/security/otacerts.zip` 内的发布证书。脚本间隔两秒连续四次检查强制访问控制、netlink 扩展权限、服务管理器与电池健康服务。
4. 在终端确认 Recovery 兼容和机外备份，输入清单哈希前 12 位。脚本重新核对原连接。**等电脑提示后，在 10 分钟内选择 Apply update → Apply from ADB。** 脚本会自动等候正常的 USB 切换，核对设备、产品名、USB 端口和 sideload 状态，使用匹配的 ADB 连接编号传包。无需再按回车。预检超时或设备不匹配时停止，退出 sideload 后重新检查。
5. 传输期间保持连接。电脑显示 `Total xfer` 只说明发送情况。检查 Recovery 的验签记录和最终安装状态，确认成功后再重启。发生错误时保留日志，不要反复格式化或重试。

安装成功后仍停留在同一次临时 Recovery，确认 ADB shell 已恢复。USB 主机需有 `brotli` 命令。在主控仓运行下列只读检查，`--sha256` 参数使用 WSL2 记录的完整 `release.json` 哈希。调优版同时改用调优版路径、清单和 `--profile tuned`。

```bash
python3 -B scripts/verify_sideload.py --serial SERIAL --profile baseline \
  --release "$DEST/baseline" --sha256 "$RELEASE_SHA256"
```

脚本检查最后一次 sideload 的验签、安装日志和未挂载状态。校验范围为 boot 镜像长度和转移表中按顺序写入的全部 `new` 数据块。system 对应 system，vendor 对应 cust。手机端只读取这些块并返回摘要。主机从 OTA 流式解压计算期望值，不保存整分区镜像。输出依次为镜像名、物理分区、连续区间数、4 KiB 块数和 SHA-256。结果不覆盖 `erase`、`zero`、userdata 或 Recovery 本体。失败时保留当前环境和日志，先核对原因。

### R6 循环重启的取证与临时验证

R6 整包和原 boot 已停用。保留配套 Recovery 供临时回退。重启前在 Recovery ADB 下保存证据，逐个按文件名核对两端哈希，任何缺失或不一致都先停止重启。以下命令在 Mac 主仓执行，要求只有一台已核实的 sagit。

```bash
umask 077
D="$(mktemp -d "$HOME/sagit-evidence.XXXXXXXX")"
adb shell 'sha256sum /sys/fs/pstore/*' > "$D/device.sha256"
adb pull /sys/fs/pstore "$D/"
(cd "$D" && sed 's|/sys/fs/||g' device.sha256 | shasum -a 256 -c -)
python3 tools/read-pmsg.py "$D/pstore/pmsg-ramoops-0"
```

若 Recovery 显示为 `unauthorized`，在设备上选择 **Advanced → Enable ADB**，等 `adb devices -l` 显示 `recovery` 后再执行采集。Android 初始设置期间即使 ADB 显示 `device` 也可能处于受限模式，若 shell 返回 `closed`，不能据此判定系统是否完成启动。

仅在本地加 `--text` 查看消息。若检测到 RescueParty 升级，先评估清除数据风险。诊断镜像只能临时启动，须有人在场，若再次循环立即用音量下和电源键进入 Fastboot，再临时启动配套 Recovery，重新采集到新目录。不得选择清除数据。诊断镜像的启动结果不能用于 confirm。

正式基线须移除诊断改动。记录两次启动的 boot ID、`sys.boot_completed`、uptime、设置向导到桌面、连续运行时长和内存回收前后的 /proc/vmstat、/proc/pressure/memory。复查 pstore、崩溃缓冲区和 zygote PID 是否变化。

## 4. 真机验收与调优版

等待完整基线启动到桌面。比对 `adb shell getprop ro.build.version.incremental` 与 `release.json` 的 `metadata.post-build-incremental`，核对实际安装包哈希。手动检查 Wi-Fi 联网、全屏触摸与多点触控、媒体扬声器和听筒。建议一并核实加密、重启解锁、相机、移动网络、通话、指纹和渲染后端。任何一项关键验证失败都先停在基线。

在 WSL2 的同一工作区单独执行验收命令。

```bash
cd ~/pixelos-sagit
./scripts/build_wsl2.sh confirm
```

交互终端须逐项输入 `yes` 并输入当前清单哈希前 12 位。确认记录绑定当前发布清单、文件内容和基线标签。重建基线会清除旧确认，替换产物或更换 OTA 证书会阻止调优版同步。确认记录来自实际操作者，不代表脚本能自动诊断硬件。

仅在验收通过后构建调优版。在本机已验收浅克隆基线，且 `tuned/source` 还未创建或为空时，可用以下命令减少下载。

```bash
./scripts/build_wsl2.sh tuned --depth=1 --seed-baseline
```

这个选项会在 WSL2 ext4 复制独立的 Git 缓存，排除已有检出目录、暂存索引、基线补丁和编译输出。复制前后复核基线确认。只为设备、通用设备和内核三个工程联网同步标签，其余工程从本地对象全新检出。调优版除这三仓外，所有工程都须与签名基线锁定清单逐一一致。仍会检查 LFS、补丁、工程状态、分区和签名。2026-12-17 已在 R8 验收后用此选项完成首次独立同步和 1,243 个工程的锁定检查。已完成同步的同一优化树可用 `tuned --resume --depth=1` 校验并续建。本次在切换主控前已核对原任务退出及工作区锁释放，续建时复用生成的 Soong 文件。首次解析期间 WSL 查询曾超时，随后恢复，勿仅凭 SSH 或 WSL 超时判断编译中止。先检查现有终端、构建日志、进程和工作区锁。首次构建若无需复用缓存，也可直接联网构建。

```bash
./scripts/build_wsl2.sh tuned
```

`tuned` 以 `checkpoint-phase4-gamemode` 为源码起点，在公共兼容修复后叠加[优化版专用补丁](patches/phase5-tuned/series)。签名前再次检查基线验收记录及两组补丁。源码在 `~/pixelos-17/tuned/source`，发布目录为 `~/pixelos-17/releases/tuned/`，卡刷包为 `PixelOS_sagit-17.0-tuned.zip`。沿用全套基线密钥。使用同样的传输、哈希、设备和 recovery 检查，将路径及 `--profile` 改为 `tuned`。保留基线副本及日志供回退分析。跨版本回退可能无法保留新数据，先核对兼容性并备份。

核对优化版 `release.json` 中含有 `0101` 至 `0151` 共 51 份 `phase5-tuned` 补丁（合计 **69 份** Phase 5 补丁：18 份公共 + 51 份优化，涵盖 WCN3990 `PASSIVE`/`ACTIVE` 双路扫描与 Apple AAP L2CAP 电量读取、多品牌蓝牙耳机弹窗重构、双层 `v17.0.7` 版本显示与本地时区、侧滑返回手势、PMI8998 旁路供电防反充锁存、在线自动 OTA、游戏无声修复、极客套件、热点修复、全机型默认 2G+2G 内存扩展与冻结后台回收、95°C 近无温控、Plan B 调度/IO/渲染、LMKD `RssAnon` 与 Adreno V490 / 浏览器修复）。这一层不进入基线，也不会改变公共补丁的基线验收指纹。当前优化版（`v17.0.7` / `1797941963`，控制仓 `f78b713`）完整补丁清单指纹为 `2ac91b014ed145d8af77cc1c0e6860eaf598a8590eee59d89079768c397da354`（历史版本：`1797878565` 为 `1eaa65d7673b1c7267b4275a90da07b3ca9f4d43c8052311a16bcf3884cd962b`，`1797776073` 为 `c68e2128337999662a9bdeb9cd94e58a475a6788584cdb69860890efe808b6d0`，`1797686751` 为 `a66ce3ff91a728eb204418566968824a179cf093e665d12d137b7c6016af1c90`，`1797579833` 为 `daa24b44f55233237902984b40e5b5f4f3e8c295b4a49cd8e9c7694afa9cfb65`，`1797508722` 为 `0a4d80d1dfeff5b7d7d936becbf5dcaad20bd047f6b4bd9bfa8a98bc7998db50`，`1797490666` 为 `47ca8e3bd9bd2146bcafd5f4f81e857e67b705c7fa1e427f990d11eb14373cf1`）。设置 → 系统 → 内存扩展中全机型默认 2 GB ZRAM + 2 GB 加密闪存扩展，均支持手动调档或关闭。按[内存验收流程](docs/phase2.md#验收内存扩展)确认状态、开关持久化和重启后的空间释放。优化版第一次试用前另做机外备份。分别检查游戏切档与退出恢复。

如果日志报告 Vulkan 缺少 `AHardwareBuffer_*@LIBNATIVEWINDOW`，先确认 0113 已应用。按[接口检查说明](tools/gpu/README.md#编译期接口版本)比对 ARM32、ARM64 的生成库和实际运行库。保持 ELF 与未解析符号检查开启。

R8 中 `schedtune: disabled!` 已出现两次。优化版还要检查启动日志中的 `schedtune: sagit local PELT SPC only, no energy model`，并核对两簇实际调速器、负载下的 `sched_boost_cpu` 和频率变化。只有 cgroup 写入成功时仍记为待验证。如果权限阻止跟踪，保留限制记录，维持 SELinux Enforcing。 本次优化版已在早期 `adb logcat -b kernel -d` 中看到初始化消息，并在两个 policy 读到 `schedutil`。请在每次升级后重新核实。

### Adreno 540 图形验证

首次构建还需从 WSL2 访问 `raw.githubusercontent.com`。脚本在基线通过后按[固定清单](scripts/sagit_graphics.json)下载 16 个 Pixel 2 用户态库。下载缓存位于 `~/pixelos-17/tuned/gpu-cache/`，输入位于优化源码树的 `vendor/xiaomi/msm8998-common/sagit-gpu/`。`--resume` 要求已有完整输入。缺失或摘要异常时停止，排查网络和来源。保留基线 vendor 仓内 40 份原文件，勿复制其他机型的整包、固件或内核。

签名前会核对输出文件和 EGL、Vulkan 属性。验证 OTA 签名后，脚本还会按传输表重建 vendor，使用构建机的 `debugfs_static` 独立核对双架构文件、驱动属性和旧 HAL 残留。安装后按[图形回归步骤](tools/gpu/README.md)检查真实加载版本、桌面、图形应用和温控。遇到黑屏或重复崩溃先保留日志，按完整发布包回退流程评估，禁止单刷图形库、盲目降级或清除数据。

### 单文件公开版 v17.0.7（1797941963，及历史 1797878565 / 1797776073 / 1797686751 / 1797579833 / 1797508722 / 1797490666）

最新 GitHub Release 提供原生小于 2 GiB 的[可直接安装完整 ZIP](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/pixelos-17-sagit-1797941963/PixelOS_sagit-17.0-tuned.zip)（`2,035,682,334` 字节 / `1.8959 GiB`，SHA-256 `7e6033f6bd364e5b8a0e61aae16f0231debf09446bff3b189dd7f3ed918efb88`，无需二次 Brotli 重压），公开清单和安装脚本参数见[安装与回退](docs/INSTALL.md)。`v17.0.5`（`1797776073`）起引入 `0130` 精简重型动态壁纸后原生签名包即自然小于 2 GiB；历史超过 2 GiB 的旧版（`1797490666`–`1797686751`）才需执行下方的无损重压流程。

`scripts/compact_ota.py` 同时支持核验 `1797490666`、`1797508722`、`1797579833` 与 `1797686751` 四版实机原件。下面是在已有原件、同一发布密钥和已编译工具时只重新压缩 vendor 并重签的步骤，只在 WSL2 的原生 ext4 上执行。已有公开包的维护者可跳过制包和签名，直接用最后的 verify 复核。

```bash
set -euo pipefail
umask 077
cd "$HOME/pixelos-sagit"
T="$HOME/pixelos-17/tuned/source"
H="$T/out/host/linux-x86"
R="$HOME/pixelos-17/releases/tuned"
K="$HOME/.sagit-release-keys"
W=$(mktemp -d "$HOME/pixelos-17/compact.XXXXXXXX")
export PATH="$H/bin:$PATH"
Z=PixelOS_sagit-17.0-tuned.zip
unzip -p "$R/$Z" vendor.new.dat.br | brotli -dc > "$W/vendor.dat"
nice -n 18 ionice -c3 brotli --quality=10 --lgwin=22 -c "$W/vendor.dat" > "$W/vendor.q10"
brotli -dc "$W/vendor.q10" | cmp - "$W/vendor.dat"
python3 -B scripts/compact_ota.py prepare "$R" vendor "$W/unsigned.zip" --packed "$W/vendor.q10"
```

使用上文的签名卷流程，在签名前打开原有加密卷。检查目录、证书和可用内存。下列命令沿用本次的堆上限、单处理器和低优先级设置。签名完成后关闭签名卷，再验证成品。游戏运行期间避免同时启动全量构建。

```bash
test "$(findmnt -M "$K" -no SOURCE)" = /dev/mapper/sagit-signing-sagit
test "$(stat -c %a "$K")" = 700
test ! -e "$W/$Z"
cmp "$K/releasekey.x509.pem" "$R/releasekey.x509.pem"
nice -n 18 ionice -c3 "$T/prebuilts/jdk/jdk21/linux-x86/bin/java" \
  -Xms16m -Xmx384m -XX:ActiveProcessorCount=1 -XX:+UseSerialGC -XX:MaxDirectMemorySize=96m \
  -Djava.library.path="$H/lib64" -jar "$H/framework/signapk.jar" -w \
  "$K/releasekey.x509.pem" "$K/releasekey.pk8" "$W/unsigned.zip" "$W/$Z"
```

```bash
python3 -B scripts/compact_ota.py verify "$R" vendor "$W/$Z"
```

verify 检查 CMS 整包签名、元数据偏移、条目顺序、压缩方式和板端实际读回的写入数据摘要。独立验证公开下载件时，最后一个参数改成下载文件的实际路径，并额外核对[最新公开版 SHA-256](releases/1797941963/SHA256SUMS)（历史版见 [1797878565](releases/1797878565/SHA256SUMS)、[1797776073](releases/1797776073/SHA256SUMS)、[1797686751](releases/1797686751/SHA256SUMS)、[1797579833](releases/1797579833/SHA256SUMS)、[1797508722](releases/1797508722/SHA256SUMS)、[1797490666](releases/1797490666/SHA256SUMS)）。自行重新签名生成的文件不能沿用其他封装的校验记录。

### 从 R8 升级与故障回退

公开版安装请先看[小米 6 下载与安装](docs/INSTALL.md)。本节的原始签名 ZIP 和清单摘要仅适用于实机验收原件。以下路径供有 R8 与优化版两套原始发布件的构建者复核。公开仓库已改名，示例沿用本地克隆目录 `~/pixelos-sagit`。

适用于已验收的 sagit R8，增量号 `1797460383`，升级目标 `1797490666`。本机为静态非 A/B 分区，vendor 位于 cust。**使用配套临时 Recovery 传完整 ZIP**。不修改分区表，不刷 super，不覆盖常驻 Recovery，不单刷 boot，不解锁或重新上锁。文件大小和完整哈希见[交付报告](DELIVERY_REPORT.md#优化版-1797490666)。

**先离线复核。** 在负责 USB 连接的 Mac 上执行。不要直接从编译目录取镜像。

```bash
cd "$HOME/Desktop/Project/pixelos-sagit"
CURRENT="$HOME/sagit-phase1-e616f14.iVUhd5Dp"
NEXT="$HOME/sagit-tuned-b50b955.qaS9MyPu"
CURRENT_SHA256=fb754e8c202360dd83deb9821e53ad3f7d2a2dcb7ac9fa2f86b0c0514b8ec678
NEXT_SHA256=18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5
(cd "$NEXT" && shasum -a 256 -c SHA256SUMS)
python3 -B scripts/check_upgrade.py --current "$CURRENT" --target "$NEXT" \
  --current-id "$CURRENT_SHA256" --target-id "$NEXT_SHA256" --profile tuned
```

Windows 导出目录为 `%USERPROFILE%\sagit-export\tuned-b50b955-18a0fbdee69f\`。如需重做预装包比对，在 WSL2 主控仓保留两版输出和发布目录，使用包含 [f01f1d7](https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/commit/f01f1d7409448aa719d86b939e6f153d1a368ce7) 的检查脚本。此脚本仅用公开证书和已编出的工具，在 ext4 临时目录重建两套签名镜像，不操作手机。2026-12-17 已在 1,243 个工程的对应构建上复跑通过。

```bash
python3 -B scripts/check_package_upgrade.py \
  --current-id fb754e8c202360dd83deb9821e53ad3f7d2a2dcb7ac9fa2f86b0c0514b8ec678 \
  --target-id 18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5
```

**到场后分步安装。** 确认手机在手边，新数据已经备份或没有新增待备份数据。逐步核对，任一步不符就停止写入。用本机实际 USB 序列号替换 `SERIAL`。下列命令沿用前面 Mac 终端的变量。

1. 保持 USB 调试已授权，核实当前版和用户数据已解锁，确认 F2FS、固件、启动控制块和实际分区与 R8 验收记录一致。先保存第一轮状态与数据保留标记。按第 3 节核验，不清空用户数据。
2. 操作者在场时进入 Fastboot，核对产品和解锁状态。只临时引导本次配套的 Recovery。若无法进入，保留 Fastboot 输出，不进行其他写入。

```bash
python3 -B scripts/flash_sagit.py check --serial SERIAL
python3 -B scripts/flash_sagit.py recovery --serial SERIAL --profile tuned --release "$NEXT"
```

3. 在 Recovery 打开 **Advanced → Enable ADB** 或对应的 ADB 开关，回主菜单。按[配套 Recovery 与传包](#配套-recovery-与传包)核验。等终端提示后再点 **Apply update → Apply from ADB**。清单确认值取自 `release.json`，前 12 位为 `18a0fbdee69f`。

   如果 `adb devices` 显示 `unauthorized`，请在 Recovery 的 Advanced 菜单启用 ADB。若已显示 `Disable ADB`，保持原样。预检需要普通 Recovery 的 shell。如果提前进了 `sideload`，仅当电脑尚未发包时才能点 Cancel 返回菜单并重新核验。传包开始后不要取消、拔线或提前重启。

```bash
python3 -B scripts/flash_sagit.py sideload --serial SERIAL --profile tuned --release "$NEXT"
```

4. 保持连接，确认 Recovery 显示成功和安装返回码为 0。先留在同一次临时 Recovery，恢复 ADB shell 后按分区读回。预期为 boot 3,998 块、system 941,866 块、cust 112,752 块，完整摘要见[升级写入范围](DELIVERY_REPORT.md#升级写入范围)。

```bash
python3 -B scripts/verify_sideload.py --serial SERIAL --profile tuned \
  --release "$NEXT" --sha256 "$NEXT_SHA256"
```

5. 读回一致后重启至系统。记录启动 ID、完成标志、桌面、SELinux、应用与合成标记，核实用户数据和 Wi-Fi、触控、声音。连续观察内存回收与系统进程，复测再次启动。然后验证两种架构的 EGL/Vulkan、游戏档位和恢复、温控、待机与推送。内存扩展先确认默认关闭及 3 GiB ZRAM，经操作者同意后再按[扩展验收流程](docs/phase2.md#验收内存扩展)做启用、重启、关闭、释放复测。

**首次启动检查。** 本机这次传包在约 47% 停留一段时间，最终 `Total xfer: 1.00x`，整包验签耗时 240.3 秒，安装返回 0。不要仅凭电脑的进度或退出码断定成功或失败。查看最后一次传包对应的 Recovery 日志，确认读回后再重启。首次开机可见多批 `dex2oat64`，本次约 190 秒启动完成。正常重启约 34 秒采到开机完成标志。两个时间均从内核运行开始计算。这些耗时只供参考。解锁后由 `am get-started-user-state 0` 核实 `RUNNING_UNLOCKED`。

```sh
adb -s SERIAL shell getprop ro.build.version.incremental
adb -s SERIAL shell getprop sys.boot_completed
adb -s SERIAL shell am get-started-user-state 0
adb -s SERIAL shell dumpsys meminfo --oom | grep 'ZRAM:'
python3 -B tools/probe_sagit.py -s SERIAL
```

普通 shell 在此版本上可能读不到扩展状态、PSI、KGSL、部分 ZRAM 节点。探针只采集交换与冻结汇总值，不能由总交换量推断写回成功。用 **设置 → 系统 → 内存扩展** 区分选择与启动结果。默认关闭时实测 `SwapTotal` 为 3,145,724 KiB，压缩空间按需使用。不要为读取隐藏节点停用 SELinux。游戏模式入口同在 **设置 → 系统**，只列出用户可启动且类别为游戏的应用。 若没有合适的游戏，可按[无权限测试应用说明](tools/game-probe/README.md)准备独立 APK。它不会自动安装或加入 ROM，只能复核档位和前后台切换。

**失败时保留现场。** 传包尚未写入且可确认系统完整时，可退出临时 Recovery 返回 R8。安装已经开始或是否写入不明时，留在 Recovery，保存安装日志和分区读回结果。发生循环启动时用电源和音量下进入 Fastboot，临时引导已核验的配套 Recovery 采集 pstore、pmsg 和首个异常。需要 R8 救援环境时只临时启动 `$CURRENT/recovery.img`，可用上面的 recovery 命令配合 `--profile baseline --release "$CURRENT"`。临时启动本身不会回退系统。禁止重刷 R6、盲刷独立 boot 或格式化。R8 时间戳更早，直接降级可能被拒绝或不兼容新数据。先做机外备份，保留所有日志在本地，优先采用兼容当前数据且重新签名验证的完整修复包。任何需要清除数据的方案都须另行确认。

## 5. 排查与重试

- 同步中断时先查剩余空间、网络和 LFS。补丁不匹配时核对对应提交和标签。重复运行同一命令时仅反向撤销精确匹配的补丁集，拒绝接管未知非空目录或覆盖额外的暂存改动。保留第一条实际错误及前后文，避免盲目清理工作区。
- GMS 检查失败时，在相应 Android 源码根目录运行 `git -C vendor/pixel/gms lfs ls-files --long`。[Git LFS 文件列表](https://github.com/git-lfs/git-lfs/blob/main/docs/man/git-lfs-ls-files.adoc)中的 `-` 表示仍是指针，`*` 表示工作区已有文件。检查 GitLab 连通性及访问权限，再用 `git -C vendor/pixel/gms lfs pull` 补齐当前版本并重试构建。不要跳过哈希检查。
- 分区超限时按报错的展开尺寸检查 GMS 预装内容和镜像组成，禁止删 HAL、扩大物理上限、改 GPT 或直接刷入。VINTF 失败时核查 FCM 5、设备清单与 4.4 内核实际配置。签名失败时核查密钥备份、证书和 target-files，禁止改刷未签名输出。
- 在已授权的 ADB 主机收集下列信息。将 SERIAL 替换成当前设备序列号。部分日志需具备相应读取权限的调试系统或 recovery，文件不存在或权限不足时记录现象即可。分享前清除账号、网络名、序列号等敏感信息。

```bash
adb -s SERIAL logcat -b all -d > sagit-logcat.txt
adb -s SERIAL shell dmesg > sagit-dmesg.txt
adb -s SERIAL shell cat /sys/fs/pstore/console-ramoops-0 > sagit-ramoops.txt
adb -s SERIAL shell getenforce
adb -s SERIAL shell getprop ro.crypto.type
adb -s SERIAL shell cat /proc/mounts
adb -s SERIAL shell dumpsys SurfaceFlinger > sagit-surfaceflinger.txt
adb -s SERIAL shell dumpsys thermalservice > sagit-thermal.txt
adb -s SERIAL shell lshal > sagit-hal.txt
```
