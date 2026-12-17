# 小米 6 的 Adreno 540 驱动验证

## 适用范围

纯净基线沿用 dumpling 图形库。R7 的 SurfaceFlinger 报告 GLES 3.2 V@415.0，64 位 Vulkan 为 1.1.87，驱动值为 `0x8019f000`。R8 签名包保留同一组 40 个文件。

优化版使用 [Pixel 2 walleye 的固定提交](https://github.com/TheMuppets/proprietary_vendor_google/tree/7bc30dbbb0f010a9d2c8b77285ad7f99089a716f/walleye/proprietary/vendor)。[社区版本表](https://telegra.ph/Adreno-Team-Graphics-Drivers-08-17)列出骁龙 835 所属的 Adreno 500 系列以及 V@0490.0 和 Vulkan 1.1.128。这是本项目查到并在小米 6 上跑通的较新组合。没有证据证明它包含所有后续厂商修复或能提升特定游戏的帧率。[Mesa 的 Turnip 支持说明](https://docs.mesa3d.org/drivers/freedreno.html#turnip)明确排除 A5xx。

- [0109](../../patches/phase5-tuned/0109-walleye-adreno-490.patch) 选择双架构 EGL、GLES、GSL、Adreno 工具库、着色器编译器和 Vulkan HAL。新增的 32 位 Vulkan 与 64 位 HAL 共用原生文件名 `vulkan.adreno.so`。保留原显示服务、OpenCL、C2D、固件、KGSL 保护和频率表。
- [0110](../../patches/phase5-tuned/0110-sagit-vulkan-adreno.patch) 将 `ro.hardware.vulkan` 设为 `adreno`。EGL 继续使用 `adreno`，主板仍为 MSM8998。没有安装第三方刷机模块。
- [固定清单](../../scripts/sagit_graphics.json)的 SHA-256 为 `b617c5b4a48147b22662758cc160b4702c55861409bdfad6cdb01db339d7d379`。16 个文件共 36,052,572 字节，逐项检查 ARM 架构、长度、SHA-256 和 Git 对象 ID。仓库只跟踪清单、校验代码和构建变更。

## 2026-12-17 隔离检查

在 WSL2 的 Android 17 环境用 `check_elf_file` 复核新增 16 个库和保留的 18 个直接相关组件。对照两个版本时，手机运行 R7 和临时引导的 R8 内核，SELinux 为 Enforcing。仅在独立 shell 进程中装入候选库。每次通过进程自己的内存映射检查实际路径，结束后撤除临时文件。系统没有切换驱动。

## 编译期接口版本

独立检查使用实际 libnativewindow.so。Soong 的 vendor 编译使用单独生成的 LLNDK 库。旧配置显式忽略版本表，两种架构均无法解析 `AHardwareBuffer_acquire`、`allocate`、`describe`、`getNativeHandle` 和 `release` 的 `LIBNATIVEWINDOW` 版本。优化补丁 [0113](../../patches/phase5-tuned/0113-nativewindow-version-vendor-stubs.patch) 保留原 LLNDK 导出范围，启用生成的 stub.map。

复核时在 WSL2 的 `out/soong/.intermediates/frameworks/native/libs/nativewindow/libnativewindow/` 下选择 `android_vendor_arm_armv8-a_shared` 和 `android_vendor_arm64_armv8-a_shared`。用 `readelf --dyn-syms -W` 分别检查其 libnativewindow.so、签名 system 镜像中的同架构运行库及 vendor 下的 hw/vulkan.adreno.so。5 个带版本的导入都须在对应两份库中定义，且两条 HAL 的 `check_elf_file` 构建任务都要通过。不要把临时链接产物写回编译目录。

## 独立进程结果

| 验证项目 | ARM32 | ARM64 |
| --- | --- | --- |
| GLES 渲染器 | Adreno 540，V@0490.0 | Adreno 540，V@0490.0 |
| 着色器与逐像素读回 | 32 帧，每帧 4,096 像素 | 32 帧，每帧 4,096 像素 |
| Vulkan 版本与驱动值 | 1.1.128，`0x801ea000` | 1.1.128，`0x801ea000` |
| Vulkan 队列与读回 | 16 次填充，65,536 字节 | 16 次填充，65,536 字节 |

包检查另做过正反例。含上述 16 个实际库的合成 ext4 测试通过，原始 R8 签名 ZIP 因保留 64 位旧 HAL 被优化版校验器正确拒绝。R8 自身按基线校验。这些检查未覆盖 Android 应用命名空间、桌面合成、长时间游戏负载或功耗。

## 整包验收

1. 在完成构建的 WSL2 原生 ext4 源码根目录运行 `~/pixelos-sagit/tools/gpu/build-smoke.sh`。它只在用户目录新建临时目录，输出 32 位和 64 位可执行文件、哈希和路径。读取输出后在 USB 主机核对哈希。
2. 刷入并正常启动已签名优化版后，先核对设备、增量号、桌面、`sys.boot_completed` 和 SELinux。用 `adb -s SERIAL shell dumpsys SurfaceFlinger` 与 `adb -s SERIAL shell cmd gpu vkjson` 检查系统实际选择的库。只在本地保留输出。任一检查失败时先采集日志。
3. 在手机上以普通 ADB shell 用户新建专用临时目录。将两份探针推送至该目录并设置为仅所有者可执行。下面的命令在该目录执行，仅为测试进程指定已安装的库。结束后只删除两份探针和空目录。

```sh
set -eu
for abi in arm arm64; do
    lib=/vendor/lib
    if [ "$abi" = arm64 ]; then lib=/vendor/lib64; fi
    LD_LIBRARY_PATH="$lib/egl:$lib" "./smoke-$abi" gl V@0490.0
    LD_LIBRARY_PATH="$lib/egl:$lib" "./smoke-$abi" vk "$lib/hw/vulkan.adreno.so"
done
```

4. 在不改动手机全局图形选项的情况下检查桌面、旋转、锁屏恢复、相机预览、视频、GLES 和 Vulkan 应用。相同画质、负载与环境下比较帧时间、温度、频率和耗电。记录是否有黑屏、花屏、GPU fault、进程退出和热限制。测试探针不会代替系统加载和应用回归。

## 失败处理

暂停发布。保留首条异常与启动记录，必要时用 Fastboot 临时引导配套 Recovery 并导出 pstore。不要清空数据、替换单个库或混刷 boot 和 vendor。优先在独立分支成对撤回 0109、0110 及其对应的构建校验改动，重新构建同密钥且允许升级的整包。若需恢复已知基线，先核对回退版本、证书、数据兼容性和可恢复的机外备份。详见[构建与安装指南](../../WINDOWS_BUILD_GUIDE.md)。
