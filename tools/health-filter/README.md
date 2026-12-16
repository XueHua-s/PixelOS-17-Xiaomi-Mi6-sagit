# sagit 供电事件过滤器回归测试

在 WSL2 的 Android 17 基线源码树内构建。`fixture.py` 核对 ELF 元数据、
强制加载标记及 `skfilter/power_supply` 的指令哈希，只接受已审核的两个版本。
原版有 50 个指令槽，修复版有 2,152 个。脚本拒绝该节存在重定位的文件，
并对修复版检查跳转方向、扫描偏移与辅助函数。修复版的指令共 17,216 字节，
给默认 20 KiB 的套接字选项限额留出 3,264 字节。测试前读取
`/proc/sys/net/core/optmem_max` 记录实机限额。生成的头文件和二进制只保留在临时目录。

对两次构建分别执行下面的命令。编译只链接 bionic libc。

```sh
set -eu
umask 077
cd "$HOME/pixelos-17/baseline/source"
src="$HOME/pixelos-sagit/tools/health-filter"
testdir=$(mktemp -d)
python3 -B "$src/fixture.py" out/target/product/sagit/vendor/etc/bpf/filterPowerSupplyEvents.o "$testdir/fixture.h"
c=prebuilts/clang/host/linux-x86/clang-r596125/bin/clang
crt=out/soong/.intermediates/bionic/libc
ndk=out/soong/ndk/sysroot
"$c" --target=aarch64-linux-android35 --sysroot="$ndk" \
  -O2 -fPIE -pie -Wall -Wextra -Werror -fuse-ld=lld -nostdlib \
  -Wl,-z,relro,-z,now -Wl,--no-undefined \
  "$crt/crtbegin_dynamic/android_arm64_armv8-a/crtbegin_dynamic.o" \
  -I"$testdir" "$src/health-filter.c" "$ndk/usr/lib/aarch64-linux-android/35/libc.so" \
  "$crt/crtend_android/android_arm64_armv8-a/crtend_android.o" \
  -o "$testdir/health-filter"
sha256sum "$testdir/fixture.h" "$testdir/health-filter"
```

在经授权的 sagit 测试环境中无参数运行 `health-filter`。程序只向私有
`AF_UNIX` 数据报套接字对发送合成事件，不读取设备事件或外部程序，不固定 BPF 对象，
不改安全设置。退出即释放全部描述符。

只有加载和行为两项均显示 `PASS` 且退出码为 0 才通过。测试覆盖原始扫描区间
`[32, 256)` 及相邻边界。区间内首个完整的 `\0SUBSYSTEM=` 决定结果，
只有值为含终止符的 `power_supply\0` 才保留。未找到完整标记时保留原报文，
留给用户态复查。每个保留的报文应逐字节相同。

退出码 1 表示内核拒绝加载，标准错误会输出校验信息。2 表示套接字、附加或收发失败。
3 表示行为验证失败，需核对过滤器和目标内核的 UNIX 数据报过滤支持。64 表示传入了参数。
