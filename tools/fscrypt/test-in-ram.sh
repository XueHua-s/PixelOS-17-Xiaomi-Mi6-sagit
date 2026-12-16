#!/system/bin/sh
# Run only in the checked sagit recovery. The sole argument names the helper in tmpfs.
set -eu
[ "$#" -eq 1 ]
tool=$1
case "$tool" in /tmp/sgtest.??????/f2fs-quota-smoke) ;; *) exit 20;; esac
[ -x "$tool" ] && [ -f "$tool" ] && [ ! -L "$tool" ]
[ "$(readlink -f "$tool")" = "$tool" ]
[ "$(stat -c %d "$tool")" = "$(stat -c %d /tmp)" ]
[ "$(id -u)" = 0 ]
[ "$(getprop ro.product.device)" = sagit ]
[ "$(getprop init.svc.recovery)" = running ]
[ "$(uname -r)" = "4.4.302-perf+" ]
[ "$(getenforce)" = Enforcing ]
grep -q '^tmpfs /tmp tmpfs ' /proc/mounts
set -- $(df -k /tmp | tail -n1); [ "$1" = tmpfs ] && [ "$4" -gt 1300000 ] || exit 1
set -- $(grep '^MemAvailable:' /proc/meminfo); [ "$2" -gt 2500000 ] || exit 2
[ -z "$(losetup -a)" ]
[ -z "$(grep -E ' /(data|system|vendor) ' /proc/mounts || true)" ]
umask 077
td=$(mktemp -d /tmp/sagitfs.XXXXXX)
case "$td" in /tmp/sagitfs.??????) ;; *) exit 11;; esac
[ -d "$td" ] && [ ! -L "$td" ]
[ "$(readlink -f "$td")" = "$td" ]
f=$td/empty.img
m=$td/rw
loop=
cleanup() {
 if grep -q " $m " /proc/mounts; then umount "$m" || return; fi
 if [ -n "$loop" ] && [ "$(cat /sys/class/block/${loop##*/}/loop/backing_file 2>/dev/null)" = "$f" ];then losetup -d "$loop" || return;fi
 [ ! -e "$m" ] || rmdir "$m"
 [ ! -e "$f" ] || rm -f "$f"
 [ ! -e "$td/log" ] || rm -f "$td/log"
 rmdir "$td"
}
trap cleanup EXIT
mkdir "$m"
[ ! -e "$f" ] && [ ! -L "$f" ]
truncate -s 536870912 "$f"
[ -f "$f" ] && [ ! -L "$f" ] && [ "$(stat -c %s "$f")" = 536870912 ] || exit 9
[ "$(readlink -f "$f")" = "$f" ] || exit 8
[ "$(stat -c %d "$f")" = "$(stat -c %d /tmp)" ] || exit 6
if ! /system/bin/make_f2fs -g android -O project_quota,extra_attr -b 4096 "$f" > "$td/log" 2>&1; then tail -15 "$td/log"; exit 10; fi
grep -Ei 'feature|quota|successful|format|sector|Error|fail' "$td/log" |head -3
for phase in write read; do
 loop=$(losetup -f -s "$f")
 case "$loop" in /dev/block/loop[0-9]*|/dev/loop[0-9]*) ;; *) echo 'loop missing';exit 14;; esac
 [ "$(cat /sys/class/block/${loop##*/}/loop/backing_file)" = "$f" ]
 [ "$(stat -c %d "$f")" = "$(stat -c %d /tmp)" ]
 [ "$(blockdev --getsize64 "$loop")" = 536870912 ]
 [ "$(blockdev --getro "$loop")" = 0 ]
 mount -t f2fs -o rw,nosuid,nodev,noexec,noatime "$loop" "$m"
 grep -q " $m f2fs rw," /proc/mounts
 (cd "$m" && "$tool" "$phase" "$loop")
 umount "$m"
 if [ "$(cat /sys/class/block/${loop##*/}/loop/backing_file 2>/dev/null)" = "$f" ];then losetup -d "$loop";fi
 loop=
done
cleanup
trap - EXIT
[ ! -e "$td" ] && [ -z "$(losetup -a)" ] || exit 15
echo 'PASS tmpfs-backed F2FS encryption and quotas across remount'
