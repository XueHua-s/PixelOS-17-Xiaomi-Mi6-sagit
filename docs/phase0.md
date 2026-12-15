# 小米 6（sagit）PixelOS 17 工作区核验

2026-12-15，Stage A · Phase 0。已完成 macOS 初始化核验，等待用户确认后启动 Phase 1。

## 起始版本

提交前用 `git status` 和 `git ls-remote` 核对，四仓本地 HEAD 与 GitHub 两端对应分支一致。主仓仅 `GOAL_PROMPT.md` 未跟踪，`repos/` 由本机 Git 排除。三个子仓工作区干净，只有内核仓为深度 1 的浅克隆。

| origin（XueHua-s） | upstream | 分支 | 起始提交 |
| --- | --- | --- | --- |
| pixelos-sagit | PixelOS-AOSP/android_manifest | seventeen | `f6569165` |
| android_device_xiaomi_sagit | LineageOS/android_device_xiaomi_sagit | lineage-22.2 | `519a09aa` |
| android_device_xiaomi_msm8998-common | LineageOS/android_device_xiaomi_msm8998-common | lineage-22.2 | `caf386da` |
| android_kernel_xiaomi_msm8998 | LineageOS/android_kernel_xiaomi_msm8998 | lineage-22.2 | `7231883a` |

`diskutil info` 确认 `/Volumes/sagit-kernel` 已挂载为可写、大小写敏感的 APFS 卷。内核路径 `repos/kernel/xiaomi/msm8998` 链接至该卷的 `android_kernel_xiaomi_msm8998`。参考仓就绪后，`df -k` 显示主机数据卷约剩 9.07 GiB，内核卷约剩 2.81 GiB。稀疏镜像占用主机磁盘，两者余量不可相加。

## 平台与依赖

- 主清单基于 `android-17.0.0_r1`。`repos/ref/` 下三个 PixelOS-AOSP 参考仓均取 `seventeen` 分支、深度 1，合计约 34 MiB。版本为 `android_system_bpf@16da9ba0`、`android_vendor_custom@b33a986e`、`android_vendor_lineage@3f73ef0b`。后两仓稀疏检出构建配置。
- 经 GitHub / GitLab API 核验闭源引用，未下载二进制。TheMuppets 的 `lineage-22.2` 分支分别为 `proprietary_vendor_xiaomi_sagit@f73f45fd` 和 `proprietary_vendor_xiaomi_msm8998-common@9f0ddab6`。PixelOS-AOSP 的 `proprietary_vendor_pixel_gms-17@7feb3322` 位于 `seventeen` 分支。
- `msm8998-common/lineage.dependencies` 声明了 `hardware/xiaomi`。`BoardConfigCommon.mk` 定义 system 为 5 GiB、vendor 为 832 MiB。Phase 1 需核对 QCOM CAF 兼容路径、分区方案与含 GMS 的镜像体积。驱动兼容性待验证，自定义 Adreno 包可选。

## 后续门控

1. 用户确认后，主仓沿用 `seventeen`，三个子仓从上表版本新建 `seventeen`。完成纯净基线静态校验后，各仓标记 `checkpoint-phase1-bringup`。
2. 从基线标签创建 `seventeen-tuned`，按 Phase 2 至 4 逐阶段校验和提交。核验时，本地与 origin 均无分支或检查点命名冲突。
3. macOS 仅做轻量开发和静态校验。全量同步与编译留给 Windows x64 的 WSL2 原生 ext4 环境。先验证基线真机开机、Wi-Fi、触控和声音，经用户确认后再编译优化版。
