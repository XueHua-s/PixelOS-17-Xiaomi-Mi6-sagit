# Run after check-kernel.sh has sourced the two preceding gates.
set -euo pipefail
phase3=$3
for cfg in MACH_SAGIT QCOM_KGSL DEVFREQ_GOV_QCOM_ADRENO_TZ ADRENO_IDLER THERMAL_MONITOR \
           THERMAL_TSENS8974 CPU_FREQ_MSM CPU_FREQ_DEFAULT_GOV_SCHEDUTIL CPU_FREQ_GOV_SCHEDUTIL \
           CPU_BOOST SAGIT_THERMAL_VOTE SCHED_HMP CPUSETS CGROUP_SCHEDTUNE SCHED_TUNE \
           SCSI_UFSHCD SCSI_UFS_QCOM IOSCHED_BFQ DEFAULT_BFQ TCP_CONG_ADVANCED TCP_CONG_BBR \
           TCP_CONG_CUBIC DEFAULT_BBR HIGH_RES_TIMERS NET_SCH_FQ NET_SCH_FQ_CODEL NET_SCH_DEFAULT_FQ_CODEL; do
    grep -qx "CONFIG_${cfg}=y" "$out/.config" || { echo "Missing CONFIG_${cfg}=y" >&2; exit 1; }
done
for cfg in SCHED_WALT SCSI_MQ_DEFAULT; do
    grep -qx "# CONFIG_${cfg} is not set" "$out/.config" || { echo "Unexpected CONFIG_${cfg}" >&2; exit 1; }
done
grep -qx 'CONFIG_DEFAULT_IOSCHED="bfq"' "$out/.config"
grep -qx 'CONFIG_DEFAULT_TCP_CONG="bbr"' "$out/.config"
while read -r hash file; do
    [[ $(git hash-object "$file") == "$hash" ]] || { echo "Re-audit protected source $file" >&2; exit 1; }
done < "$phase3/protected.blobs"

flags+=(-Idrivers/scsi -Idrivers/scsi/ufs -Idrivers/thermal -Idrivers/gpu/msm)
additional=0
while IFS= read -r file; do
    [[ -f "$file" && "$file" == *.c ]] || { echo "Missing source file $file" >&2; exit 1; }
    opts=()
    # This optional helper is absent from the stock defconfig.
    if [[ "$file" == net/ipv[46]/syncookies.c ]]; then opts+=(-DCONFIG_SYN_COOKIES); fi
    clang "${flags[@]}" ${opts[@]+"${opts[@]}"} -fsyntax-only "$file"
    additional=$((additional + 1))
done < "$phase3/kernel-syntax.list"
test "$additional" -gt 0
clang "${flags[@]}" -I. -fsyntax-only -x c - <<'ABI'
#include "net/ipv4/tcp_bbr.c"
#include <linux/pkt_sched.h>
_Static_assert(offsetof(struct tcp_info, tcpi_rto) == 8 &&
               offsetof(struct tcp_info, tcpi_rtt) == 68 &&
               offsetof(struct tcp_info, tcpi_pacing_rate) == 104 &&
               offsetof(struct tcp_info, tcpi_segs_in) == 140 &&
               offsetof(struct tcp_info, tcpi_delivery_rate) == 160 &&
               offsetof(struct tcp_info, tcpi_sndbuf_limited) == 184, "TCP_INFO layout");
_Static_assert(INET_DIAG_BBRINFO == 16 && INET_DIAG_MAX >= INET_DIAG_BBRINFO &&
               TCA_FQ_LOW_RATE_THRESHOLD == 11, "BBR and FQ diagnostic attributes");
_Static_assert(sizeof(struct bbr) <= ICSK_CA_PRIV_SIZE, "BBR private state");
_Static_assert(sizeof(struct tcp_skb_cb) <= sizeof(((struct sk_buff *)0)->cb), "TCP skb state");
_Static_assert(SK_PACING_NONE != SK_PACING_NEEDED && SK_PACING_NEEDED != SK_PACING_FQ,
               "Software and qdisc pacing must be distinct");
ABI
printf '%s\n' '#undef CONFIG_ADRENO_IDLER' '#undef CONFIG_NET_SCH_DEFAULT_FQ_CODEL' > "$out/no-idler.h"
clang "${flags[@]}" -include "$out/no-idler.h" -fsyntax-only \
    drivers/devfreq/governor_msm_adreno_tz.c net/sched/sch_fq_codel.c

# Build only the host dtc utility from the tree, with its shipped lexer/parser.
d="$out/dtc-check"
mkdir "$d"
for file in scripts/dtc/*.c_shipped scripts/dtc/*.h_shipped; do
    name=${file##*/}
    cp "$file" "$d/${name%_shipped}"
done
clang -fcommon -Iscripts/dtc -Iscripts/dtc/libfdt -I"$d" \
    scripts/dtc/{dtc,flattree,fstree,data,livetree,treesource,srcpos,checks,util}.c \
    "$d"/{dtc-lexer.lex,dtc-parser.tab}.c -o "$d/dtc"
for file in arch/arm/boot/dts/qcom/sagit-msm8998*.dts; do
    name=${file##*/}
    clang --target=aarch64-linux-gnu -E -nostdinc -undef -D__DTS__ -x assembler-with-cpp \
        -Iinclude -Iarch/arm64/boot/dts -Iarch/arm64/boot/dts/include -Iarch/arm/boot/dts \
        "$file" > "$d/$name.pp"
    "$d/dtc" -I dts -O dtb -o "$d/$name.dtb" "$d/$name.pp"
    "$d/dtc" -I dtb -O dts -o "$d/$name.resolved" "$d/$name.dtb"
done
python3 "$phase3/check-dts.py" "$d"
python3 "$phase3/check-model.py" "$out"
# Validate both optional switches on a disposable copy of the Makefiles.
# A probe failure is expected on hosts without Android's LLVM toolchain.
opt=$phase3/optional
bash -n "$opt/switch.sh"
probe=$out/optional-check
mkdir -p "$probe/arch/arm64/configs" "$probe/net/ipv4"
git -C "$probe" init -q
cp arch/arm64/Makefile "$probe/arch/arm64/"
cp arch/arm64/configs/sagit_defconfig "$probe/arch/arm64/configs/"
cp net/ipv4/{Makefile,tcp_bbr.c} "$probe/net/ipv4/"
for option in thinlto mtune; do
    "$opt/switch.sh" disable "$option" "$probe"
    git -C "$probe" apply --check "$opt/$option.patch"
done
git -C "$probe" apply --check "$opt/mtune.patch" "$opt/thinlto.patch"
git -C "$probe" apply "$opt/mtune.patch" "$opt/thinlto.patch"
git -C "$probe" apply --reverse --check "$opt/mtune.patch" "$opt/thinlto.patch"
for option in thinlto mtune; do
    [[ $("$opt/switch.sh" status "$option" "$probe") == "$option enabled" ]]
    "$opt/switch.sh" disable "$option" "$probe"
    [[ $("$opt/switch.sh" status "$option" "$probe") == "$option disabled" ]]
done
echo "sagit Phase 3 checks passed ($additional more arm64 C units, 3 DTS variants, host tests and 2 reversible patches)."
