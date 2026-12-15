#!/usr/bin/env bash
# One generated Kconfig/header tree shared by all four static gates.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
kernel=${1:-"$here/../../repos/kernel/xiaomi/msm8998"}
exec bash -c 'source "$0"; source "$2/check-extra.bash"; source "$3/check-extra.bash"; source "$4/check-extra.bash"' \
    "$here/../phase1-bpf-4.4/check-kernel.sh" "$kernel" "$here/../phase2-kernel" "$here/../phase3-kernel" "$here"
