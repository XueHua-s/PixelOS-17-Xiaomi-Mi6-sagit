#!/usr/bin/env bash
# Run both gates with a single generated .config and temporary header tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
kernel=${1:-"$here/../../repos/kernel/xiaomi/msm8998"}
# The baseline resolves its source list relative to $0. Sourcing it in this
# shell keeps its EXIT cleanup active through the extra checks.
exec bash -c 'source "$0"; source "$2/check-extra.bash"' \
    "$here/../phase1-bpf-4.4/check-kernel.sh" "$kernel" "$here"
