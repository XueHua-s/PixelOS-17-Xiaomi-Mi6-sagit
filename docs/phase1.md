# 小米 6 · PixelOS 17 点亮基线

2026-12-15，Stage A · Phase 1。主仓和两棵设备树、内核均使用 `seventeen` 分支与 `checkpoint-phase1-bringup` 标签。这个检查点用于在 WSL2 首次构建。尚无镜像、容量实测或真机结果。

## 代码和分区

- [本地清单](../local_manifests/sagit.xml) 将三棵源码树指向同名标签，引用 TheMuppets 的两个 `lineage-22.2` vendor 项目，补上 Xiaomi、ANT+ 和 msm8998 的 CAF 音频、显示、媒体项目。清单固定补丁基点和两套产品配置的 Git 提交。其余跟随分支的依赖仍可能更新，WSL2 同步后应另存带提交号的完整清单。
- 产品 `lineage_sagit` 继承 PixelOS 和 Lineage 的 mini phone 配置，保留 Pixel Launcher、Play 服务、Play 商店、初始化向导、电话以及基础相机和图库。关闭 AICore、面部解锁和 Quick Tap。Maps、Photos、Gmail 可从商店安装。保留 MapsDynamite。非精简产品的 GMS 包集合不变。
- 沿用非 A/B 固定分区，不改 GPT。system 上限 5120 MiB，vendor 使用 832 MiB 的 cust，boot、recovery 各 64 MiB。首阶段挂载从 ramdisk 的 fstab 和 UFS by-name 链接解析。启用压缩 APEX 与 ext4 payload。构建时须按实际展开尺寸验收，超限停止，不刷入。
- 保留相机、音频、RIL、指纹、Keymaster、ION 和旧版 gralloc。SurfaceFlinger 选择 threaded SkiaGL，应用保留厂商 Vulkan 入口。沿用现有 Adreno 驱动。QTI 电源服务单独解析 DisplayConfig AIDL，相机 shim 获得 FreeType 静态变体所需的包可见性。
- 厂商 manifest 目标仍为 FCM 5。设备树补入对应的原始框架矩阵、Linux 4.4 配置与最低版本要求，保留 OTA 内核检查。完整和增量 OTA 继续使用设备原有的 TrustZone 与 MIUI 9.5.16 固件断言。

## 内核及平台

- Linux 4.4.302 基于 `7231883a`，选择 Android Clang `r563880c` 和 arm64、ARM32 两套前缀，基线禁用 LTO，未引入 O3。补入 PSI、Binder 与 BinderFS、内存控制器统计、cpuset 热插拔语义和网络 BPF 接口。保留常规 FUSE。来源见 [内核移植记录](../patches/phase1-bpf-4.4/UPSTREAM.tsv)。
- [平台补丁](../patches/phase1-platform/series) 与 [BPF 补丁](../patches/phase1-bpf-4.4/series) 配套使用。网络加载器按 sagit 与真实内核版本选择已移植的接口，仍检查前缀匹配表、挂载点、程序和套接字钩子。保留 UID、防火墙、VPN 和本地网络访问检查。4.4 缺少 BPF ring buffer、FUSE BPF 和新式 socket storage，无法提供依赖它们的内存事件、局域网事件上报、跨用户资料回环隔离与部分新套接字功能。须在实机核验策略行为。
- `/data` 使用 F2FS、fscrypt v1 和 AES-256-XTS/CTS。内核支持 vold 的描述符密钥安装、撤销和状态查询，按文件系统隔离。vold 遇到缺少 `/metadata` 的 v1 设备时读取普通密钥选项。此实现不支持 v2 或硬件包装密钥。

**数据迁移会清空内部存储。** 旧 ext4/ICE 用户数据无法直接沿用。先在设备外备份并验证可恢复性，再在兼容的 recovery 中明确选择格式化为 F2FS。fstab 不允许自动格式化 userdata。首次测试使用空白测试机或已验证备份的设备，检查实际 mkfs 特性、配额和加密支持，不要假设新工具的全部默认选项都适合 4.4。

## 在 macOS 复核

四仓需处于同一检查点，两个设备仓放在 `repos/device/xiaomi/` 下，`repos/kernel/xiaomi/msm8998` 链接至已挂载的大小写敏感 `sagit-kernel` 卷。需要 Git、Python 3.9+、Go 1.23+、Clang/Clang++ 与 UBSan、JDK 17+、rustfmt、make、bc、m4 和 xmllint。下列命令从主仓运行。

```sh
python3 -B tools/prepare_refs.py
python3 -B tools/verify_phase1.py
```

第一条命令只补齐 [锁定的轻量参考文件](../tools/refs.json)，GMS 仅检出三份构建元数据。若已有参考仓的提交不符，检查会停止，保留本地内容。第二条命令禁用 Git 网络拉取，检查四仓差异、清单布局、Blueprint 与 Make 语法、XML/XSD、JSON、脚本、Java 和 Rust 语法。额外运行以下检查。

- 使用实际 defconfig 和设备编译参数对照 FCM 与所需内核选项。生成必要的头文件和偏移常量，运行 arm64 Clang 语法及 Binder、BPF、FBE 接口断言，另查禁用加密时的条件编译分支。
- 用宿主测试模拟属性、挂载表和单线程 VFS 操作，检查 BPF 设备选择、vold 有无 metadata、密钥重复安装、权限、忙文件撤销、重新安装与释放。密钥状态测试启用 UBSan 和边界检查。测试未运行实际加密和内核并发。
- 对 user、userdebug 各运行两组 m4 展开的 SELinux neverallow 预查，只覆盖本地直接授权及可解析的属性。完整类型图、扩展权限和最终策略交给 Android 构建验证。
- 在临时副本中先逐补丁执行 `git apply --check`，然后应用两次并撤销，比较原始工作树。检查精简前后的包集合，运行分区、补丁回滚、OTA 与策略测试。

主机 Kconfig 工具含原有的格式字符串警告，旧调度器有数组判空告警。macOS 链接器探测还会警告不支持 Cortex-A53 843419 选项。WSL2 必须检查实际 LLVM 链接参数与构建日志。此处未链接内核或 Android 目标。

## 转至 Windows 后的验收

只在 Windows x64 的 WSL2 Ubuntu 22.04 或 24.04 原生 ext4 工作目录执行后续全量同步与构建。确保至少 450 GB 空间、48 GB 内存加交换空间，按可用资源限制并发。使用 PixelOS-AOSP 的 `seventeen` 主清单和本标签的本地清单。以下命令仅供 WSL2 源码同步后使用，`CONTROL` 指向本标签的主控仓，当前目录为 Android 源码根。

```sh
"$CONTROL/scripts/apply_patches.sh" --root "$PWD" --check
"$CONTROL/scripts/apply_patches.sh" --root "$PWD"
python3 "$CONTROL/scripts/check_partitions.py" --root "$PWD"
```

脚本将改动放入项目索引，保留各项目 HEAD。再次同步前可用 `--reverse` 撤销精确匹配的补丁集。其他本地改动会阻止覆盖。完成基线构建后运行下列检查，并对实际待刷的 IMAGES 目录再查一次。

```sh
python3 "$CONTROL/scripts/check_partitions.py" --root "$PWD" --product-out "$ANDROID_PRODUCT_OUT"
```

检查完整 VINTF 和 SELinux 编译、FCM 5 安装、启动镜像、recovery、分区容量与 F2FS 特性。实机先查开机、Wi-Fi、触控、声音，再查锁屏重启解密、密钥撤销后忙文件回收、相机、通话、移动数据、指纹、渲染和联网权限。仅临时启动 boot.img 不能证明配套 system 和 vendor 已经可用。**未经用户确认基线点亮，禁止在 Windows 编译或打包优化版。**
