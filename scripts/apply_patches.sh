#!/usr/bin/env bash
# Keep the WSL2 entry point usable from anywhere, including a separate control checkout.
set -euo pipefail
scripts_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
exec python3 "$scripts_dir/apply_patches.py" "$@"
