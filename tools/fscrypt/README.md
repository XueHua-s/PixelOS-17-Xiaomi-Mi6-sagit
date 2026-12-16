# 临时 Recovery 中的 F2FS 回归测试

先在 Windows 的 WSL2 原生 ext4 上构建 sagit 基线。下列命令只编译一个 ARM64 测试程序，使用同次构建的 bionic 头文件、启动对象和 libc 链接桩。此处的路径与本次 Android 17 树对应。

```sh
set -eu
cd "$HOME/pixelos-17/baseline/source"
src=$HOME/pixelos-sagit/tools/fscrypt
testdir=$(mktemp -d "$HOME/sagit-f2fs.XXXXXXXX")
c=prebuilts/clang/host/linux-x86/clang-r596125/bin/clang
crt=out/soong/.intermediates/bionic/libc
ndk=out/soong/ndk/sysroot
"$c" --target=aarch64-linux-android35 --sysroot="$ndk" \
  -O2 -fPIE -pie -Wall -Wextra -Werror -fuse-ld=lld -nostdlib \
  -Wl,-z,relro,-z,now -Wl,--no-undefined \
  "$crt/crtbegin_dynamic/android_arm64_armv8-a/crtbegin_dynamic.o" \
  "$src/f2fs-quota-smoke.c" "$ndk/usr/lib/aarch64-linux-android/35/libc.so" \
  "$crt/crtend_android/android_arm64_armv8-a/crtend_android.o" \
  -o "$testdir/f2fs-quota-smoke"
cp "$src/test-in-ram.sh" "$testdir/"
cd "$testdir"
pwd
sha256sum f2fs-quota-smoke test-in-ram.sh
```

将这两个文件复制到 USB 主机的独立目录，复核 SHA-256。只在经授权的 sagit 临时 Recovery 中运行。先启用 ADB，再从放置这两个文件的目录运行下面的 Bash 命令。将 `SERIAL` 换成已核实的序列号。

```bash
set -eu
a=(adb -s SERIAL)
test "$("${a[@]}" get-state)" = recovery
test "$("${a[@]}" shell getprop ro.product.device)" = sagit
test "$("${a[@]}" shell getprop init.svc.recovery)" = running
"${a[@]}" shell "grep -q '^tmpfs /tmp tmpfs ' /proc/mounts"
tmp=$("${a[@]}" shell mktemp -d /tmp/sgtest.XXXXXX)
[[ "$tmp" =~ ^/tmp/sgtest\.[a-zA-Z0-9]{6}$ ]] || exit 1
cleanup() {
  "${a[@]}" shell "rm -f '$tmp/f2fs-quota-smoke' '$tmp/test-in-ram.sh' && rmdir '$tmp'"
}
trap cleanup EXIT
for name in f2fs-quota-smoke test-in-ram.sh; do
  "${a[@]}" push "$name" "$tmp/$name"
  want=$(shasum -a 256 "$name" | cut -d' ' -f1)
  got=$("${a[@]}" shell sha256sum "$tmp/$name" | cut -d' ' -f1)
  test "$got" = "$want"
done
"${a[@]}" shell chmod 700 "$tmp/f2fs-quota-smoke"
"${a[@]}" shell sh "$tmp/test-in-ram.sh" "$tmp/f2fs-quota-smoke"
"${a[@]}" shell losetup -a
```

每次测试都在 `/tmp` 的 tmpfs 新建一个 512 MiB 普通文件。格式化仅接受这个新文件。脚本和程序分别核对 loop 的后端路径和设备号，测试期间不挂载手机的 data、system、vendor 分区。只使用公开的测试密钥和生成的 8 KiB 数据。请勿将测试密钥用于其他用途。

通过时应看到两次配额统计通过，以及最终的 `PASS tmpfs-backed F2FS encryption and quotas across remount`。检查用户、组和项目 0 的计数变化，测试密钥撤销、重挂载后未安装密钥时按明文文件名查找失败，以及重加密钥后的逐字节读取与删除。检查新产生的内核日志，确认没有配额报错，且 `losetup -a` 为空。失败后若有残留，先核实实际挂载和后端，勿盲目分离设备。此测试不涵盖用户锁屏凭据、真实数据迁移、分配非零项目 ID 或多用户隔离。
