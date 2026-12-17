#!/usr/bin/env python3
"""Exercise the two real Rust capability loops with deterministic libcap replies."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "patches/phase5-tuned"
PATCH = "0114-native-zygote-capability-bounds.patch"
BASE = "c24023080df0bdb5988c1e0c641d494574a97c40"


def main():
    entries = [line.split() for line in (DIRECTORY / "series").read_text().splitlines()]
    if [row for row in entries if PATCH in row] != [["system/zygote", BASE, PATCH]]:
        raise ValueError("wrong native zygote base")
    text = (DIRECTORY / PATCH).read_text()
    if text.count("\n@@ ") != 1 or f"base-commit: {BASE}\n" not in text:
        raise ValueError("unexpected zygote patch")
    hunk = text.split("\n@@ ", 1)[1].split("\n", 1)[1].split("\n\n", 1)[0]
    harness = (ROOT / "tools/zygote/limits.rs").read_text()
    for marker, symbol in (("OLD", "-"), ("NEW", "+")):
        body = "\n".join(line[1:] for line in hunk.splitlines() if line[0] in (" ", symbol))
        if not re.search(r"if let Some\(cap_bound\) = spawn_params\.cap_bound", body):
            raise ValueError("bounding loop missing from hunk")
        harness = harness.replace(f"/* {marker} */", body)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "bounds.rs"
        path.write_text(harness)
        binary = path.with_suffix("")
        subprocess.run(["rustc", "--edition=2021", "-Dwarnings", path, "-o", binary], check=True)
        subprocess.run([binary], check=True)


if __name__ == "__main__":
    main()
