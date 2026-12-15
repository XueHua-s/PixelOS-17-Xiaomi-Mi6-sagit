#!/usr/bin/env python3
"""Fetch only the pinned, shallow inputs needed by the macOS static gate."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

REF = Path(__file__).resolve().parents[1] / "repos/ref"
PROJECTS = json.loads(Path(__file__).with_name("refs.json").read_text())
TEXT = {
    "lineage_te_macros": (
        "LineageOS/android_device_lineage_sepolicy/d6071a6cf321eb14fbab96b9c2910ea5eccb5baa/common/public/te_macros",
        "234dd8e1884a6680502d10df36e0d9ff71afb8de36c2f114d23b926140d36a6f"),
}


INPUTS = json.loads(Path(__file__).with_name("framework-inputs.json").read_text())


def source(project):
    return REF / "api/PixelOS-AOSP" / project / INPUTS[project]["sha"]


for project, spec in INPUTS.items():
    for path, checksum in spec["files"].items():
        local = (source(project) / path).relative_to(REF).as_posix()
        TEXT[local] = (local.removeprefix("api/"), checksum)


def git(repo, *args):
    return subprocess.check_output(["git", "-c", "http.version=HTTP/1.1", *args],
                                   cwd=repo, text=True).strip()


def verify():
    for name, spec in PROJECTS.items():
        repo = REF / name
        if git(repo, "rev-parse", "HEAD") != spec["sha"] or git(repo, "diff", "--name-only", "HEAD"):
            raise ValueError(f"expected clean, pinned reference: {repo}")
        if git(repo, "rev-parse", "--is-shallow-repository") != "true":
            raise ValueError(f"expected depth-one reference: {repo}")
    for name, (_, sha) in TEXT.items():
        if hashlib.sha256((REF / name).read_bytes()).hexdigest() != sha:
            raise ValueError(f"unexpected reference contents: {name}")


def fetch(name, spec):
    url, sha = spec["url"], spec["sha"]
    sparse = spec.get("sparse")
    if name.startswith("proprietary_"):
        # Never accept a full checkout or a server without partial clone support.
        if set(sparse or []) != {
            "/common/common-vendor.mk", "/products/gms.mk", "/common/Android.bp",
            "/common/proprietary/product/etc/sysconfig/google.xml",
        }:
            raise ValueError("unexpected GMS metadata selection")
    if name.startswith("proprietary_") or name == "android_frameworks_base":
        if not sparse or any(not f.startswith("/") or "*" in f or f.endswith("/") for f in sparse):
            raise ValueError("exact paths required for large references")
        result = subprocess.run(["git", "-c", "http.version=HTTP/1.1", "-c", "protocol.version=2",
                                 "ls-remote", url, "refs/heads/seventeen"], capture_output=True,
                                text=True, env=dict(os.environ, GIT_TRACE_PACKET="1"), check=True)
        if not any("fetch=" in line and "filter" in line.split() for line in result.stderr.splitlines()):
            raise ValueError("Git server does not advertise filtering, refusing large download")
    with tempfile.TemporaryDirectory(dir=REF) as tmp:
        repo = Path(tmp) / name
        git(tmp, "init", "-q", name)
        git(repo, "remote", "add", "origin", url)
        filters = []
        if sparse:
            git(repo, "config", "remote.origin.promisor", "true")
            git(repo, "config", "remote.origin.partialclonefilter", "blob:none")
            filters.append("--filter=blob:none")
        git(repo, "fetch", "--depth=1", "--no-tags", *filters, "origin", sha)
        if sparse:
            git(repo, "sparse-checkout", "set", "--no-cone", *sparse)
        git(repo, "checkout", "-q", "--detach", sha)
        repo.rename(REF / name)


def main():
    REF.mkdir(parents=True, exist_ok=True)
    os.environ.update(GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0")
    for name, spec in PROJECTS.items():
        if not (REF / name).exists():
            fetch(name, spec)
    for name, (url, sha) in TEXT.items():
        target = REF / name
        if target.exists():
            continue
        raw = subprocess.check_output(["curl", "-fsSL", "--retry", "2",
                                       "https://raw.githubusercontent.com/" + url])
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"unexpected content from {url}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as out:
            out.write(raw)
    verify()
    print("Static references ready")


if __name__ == "__main__":
    main()
