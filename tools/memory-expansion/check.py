#!/usr/bin/env python3
"""Run the sagit init memory expansion logic against in-memory host doubles."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PATCH = HERE.parents[1] / "patches/phase5-tuned/0104-init-memory-expansion.patch"


def extract(patch):
    """Read exactly one complete, newly added header, with no patch application."""
    matches = []
    for section in patch.split("\ndiff --git "):
        if not re.search(r"^\+\+\+ b/(?:system/core/)?init/sagit_memory\.h$", section, re.M):
            continue
        hunk = re.search(r"^--- /dev/null\n\+\+\+ [^\n]+\n@@ -0,0 \+1,(\d+) @@[^\n]*\n",
                         section, re.M)
        if not hunk:
            raise ValueError("expected a complete new sagit_memory.h")
        lines = section[hunk.end():].splitlines()
        count = int(hunk[1])
        if len(lines) < count or not all(line.startswith("+") for line in lines[:count]):
            raise ValueError("truncated sagit_memory.h hunk")
        matches.append("".join(line[1:] + "\n" for line in lines[:count]))
    if len(matches) != 1:
        raise ValueError(f"expected one new sagit_memory.h, got {len(matches)}")
    return matches[0]


def check_imports(binary):
    # Check the linked executable itself before running it. An accidentally
    # unmocked host device, filesystem mutation, or swap call must fail closed.
    symbols = subprocess.check_output(["nm", "-u", str(binary)], text=True)
    forbidden = re.compile(
        r"(?:open(?:at)?|creat|fopen|close|access|fstat(?:fs|vfs)?|unlink(?:at)?|remove|"
        r"rename(?:at)?|rmdir|ioctl|fallocate|f?truncate|p?write|mount|umount|"
        r"swapon|swapoff|syscall|system|popen|exec\w*|posix_spawn\w*)(?:64)?")
    for line in symbols.splitlines():
        if not line.strip():
            continue
        name = re.split(r"[@$]", line.split()[-1])[0].lstrip("_")
        if forbidden.fullmatch(name):
            raise RuntimeError(f"unmocked host call: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=PATCH,
                        help="local sagit_memory.h or full patch (default: %(default)s)")
    args = parser.parse_args()
    source = args.source.read_text()
    if args.source.suffix != ".h":
        source = extract(source)
    # Only replace platform includes. The entire production implementation,
    # including its namespace, helpers and branch conditions, stays unchanged.
    def include(match):
        name = match[1]
        if name in ("cerrno", "cstdint", "cstring", "string"):
            return match[0]
        if name in ("fcntl.h", "fs_mgr.h", "unistd.h", "private/android_filesystem_config.h") \
                or name.startswith(("android-base/", "linux/", "sys/")):
            return ""
        raise ValueError(f"unmodelled include: {name}")

    hosted = re.sub(r"^#include <([^>]+)>$", include, source, flags=re.M)
    print("sagit_memory.h sha256", hashlib.sha256(source.encode()).hexdigest(), flush=True)
    with tempfile.TemporaryDirectory(prefix=".host-", dir=HERE) as work:
        build = Path(work)
        (build / "under_test.h").write_text(hosted)
        binary = build / "check"
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-Wall", "-Wextra",
                        "-Werror", "-I", work, str(HERE / "check.cpp"), "-o", str(binary)],
                       check=True, env={**os.environ, "TMPDIR": work})
        check_imports(binary)
        subprocess.run([str(binary)], cwd=work, check=True, timeout=15)


if __name__ == "__main__":
    main()
