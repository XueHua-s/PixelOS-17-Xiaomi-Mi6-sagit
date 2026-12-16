#!/bin/bash
# Build from a populated sagit Android tree in WSL2. Keep outputs outside the tree.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
S=$(pwd -P)
[[ $(uname -s) == Linux && $(uname -m) == x86_64 && $(uname -r) == *WSL2* ]]
[[ $EUID != 0 && $S != /mnt/* && $(findmnt -no FSTYPE -T "$S") == ext4 ]]
[[ $(findmnt -no FSTYPE -T "$HOME") == ext4 ]]
x=$(mktemp -d "$HOME/sagit-graphics.XXXXXXXX")
cp "$here/sagit-graphics.c" "$x/"
v=$S/out/soong/ndk/sysroot
b=$S/out/soong/.intermediates/bionic/libc
cc=$S/prebuilts/clang/host/linux-x86/clang-r584948b/bin/clang
for a in arm64 arm; do
 if test "$a" = arm64; then target=aarch64-linux-android; sys=aarch64-linux-android;else target=armv7a-linux-androideabi;sys=arm-linux-androideabi;fi
 "$cc" -std=gnu11 -Wall -Wextra -Werror --target=${target}35 -O2 -fPIE -pie -fuse-ld=lld --sysroot="$v" -isystem "$v/usr/include/$sys" -Iframeworks/native/vulkan/include -Ihardware/libhardware/include -Isystem/core/libcutils/include -Isystem/core/libsystem/include -nostdlib "$b/crtbegin_dynamic/android_${a}_armv8-a/crtbegin_dynamic.o" "$x/sagit-graphics.c" -L"$v/usr/lib/$sys/35" -lc -ldl "$b/crtend_android/android_${a}_armv8-a/crtend_android.o" -o "$x/smoke-$a"
 file "$x/smoke-$a"
done
cd "$x"
sha256sum smoke-arm smoke-arm64
pwd
