# Android 17 位图传输复测

宿主执行 `python3 -B tools/verify_tuned.py`，会在两条内核补丁链上运行 `test-seals.py`。下面的步骤在真机验证内核和平台实际交互。仅用匿名文件和合成像素，不采集用户图片，不安装 APK。

在已编译的 WSL2 源码树运行，测试文件与产物放在独立目录。

```bash
set -eu
cd ~/pixelos-17/baseline/source
umask 077
x=$(mktemp -d "$HOME/sagit-logs/memfd.XXXXXXXX")
t=$HOME/pixelos-sagit/tools/memfd
export JAVA_HOME=$PWD/prebuilts/jdk/jdk21/linux-x86
export PATH="$JAVA_HOME/bin:$PATH"
p=prebuilts/sdk/current/public/android.jar
javac --release 11 -cp "$p" -d "$x" "$t/SagitBitmapTest.java"
out/host/linux-x86/bin/d8 --min-api 36 --lib "$p" --output "$x/probe.jar" "$x/SagitBitmapTest.class"
prebuilts/clang/host/linux-x86/clang-r584948b/bin/clang --target=aarch64-linux-android \
  -Wall -Werror -O2 -ffreestanding -fno-builtin -fno-stack-protector -fno-pic \
  -nostdlib -static -fuse-ld=lld -Wl,-e,_start -Wl,--no-dynamic-linker \
  -o "$x/seal-smoke" "$t/seal-smoke.c"
cd "$x"
pwd
sha256sum probe.jar seal-smoke
```

将这两个文件复制到 USB 主机的私有目录并复核哈希。用已授权的 ADB 串号设置 `ANDROID_SERIAL`，在该目录运行下列 Bash 命令。

```bash
set -eu
: "${ANDROID_SERIAL:?set ANDROID_SERIAL}"
test "$(adb get-serialno)" = "$ANDROID_SERIAL"
test "$(adb shell getprop ro.product.device)" = sagit
test "$(adb shell getprop ro.build.version.sdk)" = 37
test "$(adb shell getprop sys.boot_completed)" = 1
d=$(adb shell 'mktemp -d /data/local/tmp/sagit-bitmap.XXXXXXXX')
[[ "$d" =~ ^/data/local/tmp/sagit-bitmap[.][a-zA-Z0-9]{8}$ ]]
trap 'adb shell "rm -f $d/probe.jar $d/seal-smoke && rmdir $d"' EXIT
adb push probe.jar seal-smoke "$d/"
adb shell "cd $d && chmod 400 probe.jar && chmod 500 seal-smoke && sha256sum probe.jar seal-smoke"
adb shell "CLASSPATH=$d/probe.jar app_process /system/bin SagitBitmapTest"
adb shell "$d/seal-smoke"
```

- 组合 22 必须能读取共享映射并拒绝写入和新的共享可写映射。组合 14 是旧接口对照，4.4 上只读共享映射返回 EPERM。
- 在 12 KiB 边界及两侧、64 和 256 KiB 分别测试可变和不可变位图。要求像素相同，超过 12 KiB 时走文件描述符路径，全部 10 项通过。
- ARM64 程序对新旧映射、共享只读转写、私有写时复制和打洞做正反检查。要求输出 PASS 且退出码为 0。
- 另查应用实际场景的 crash 缓冲区、桌面切换、媒体通知和播放。临时启动测试不能替代完整签名系统的两次开机验证。
