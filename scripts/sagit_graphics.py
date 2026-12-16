"""Stage pinned walleye GPU libraries in the tuned WSL2 tree only."""

import ctypes
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import re
import stat
from tempfile import NamedTemporaryFile
import time

from flash_sagit import require

COMMIT = "7bc30dbbb0f010a9d2c8b77285ad7f99089a716f"
MANIFEST = Path(__file__).with_suffix(".json")
VENDOR = Path("vendor/xiaomi/msm8998-common")
ABIS = {"lib": (1, 40), "lib64": (2, 183)}
REQUIRED = ("egl/libEGL_adreno.so", "egl/libGLESv2_adreno.so", "libgsl.so", "hw/vulkan.adreno.so")


def _manifest():
    _regular(MANIFEST)
    doc = json.loads(MANIFEST.read_text())
    require(doc["commit"] == COMMIT, "图形库来源提交不匹配")
    files = doc["files"]
    for abi in ABIS:
        for name in REQUIRED:
            require(f"{abi}/{name}" in files, f"缺少必需图形库 {abi}/{name}")
    for rel, meta in files.items():
        require(re.fullmatch(r"lib(?:64)?/(?:[\w-]+/)*[\w.-]+\.so", rel, re.ASCII)
                and not rel.endswith("/hw/vulkan.msm8998.so")
                and type(meta["size"]) is int and 52 <= meta["size"] <= 128 << 20
                and re.fullmatch("[a-f0-9]{64}", meta["sha256"])
                and re.fullmatch("[a-f0-9]{40}", meta["blob"]), f"非法图形库记录 {rel}")
    return files


def _regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"拒绝非普通文件或链接 {path}")
    return info


def _directory(path):
    require(path.is_absolute() and ".." not in path.parts, f"非法路径 {path}")
    for parent in (*reversed(path.parents), path):
        require(stat.S_ISDIR(parent.lstat().st_mode), f"拒绝非目录或链接 {parent}")


def _check(data, rel, meta):
    cls, machine = ABIS[rel.split("/")[0]]
    require(len(data) == meta["size"] and data[:6] == b"\x7fELF" + bytes([cls, 1])
            and int.from_bytes(data[18:20], "little") == machine
            and hashlib.sha256(data).hexdigest() == meta["sha256"]
            and hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == meta["blob"],
            f"图形库内容或 ABI 不匹配 {rel}")
    return data


def _read(path, rel, meta):
    require(_regular(path).st_size == meta["size"], f"图形库大小不匹配 {path}")
    return _check(path.read_bytes(), rel, meta)


def _inventory(root, files):
    """The parent has already been checked. Reject even empty unexpected directories."""
    found = set()

    def walk(path):
        require(stat.S_ISDIR(path.lstat().st_mode), f"拒绝非目录或链接 {path}")
        for item in path.iterdir():
            rel = item.relative_to(root).as_posix()
            if rel in files:
                _read(item, rel, files[rel])
                found.add(rel)
            else:
                require(any(name.startswith(rel + "/") for name in files), f"意外文件 {item}")
                walk(item)

    if os.path.lexists(root):
        walk(root)
    return found


def _download(rel, meta):
    path = f"/TheMuppets/proprietary_vendor_google/{COMMIT}/walleye/proprietary/vendor/{rel}"
    for attempt in range(3):
        conn = HTTPSConnection("raw.githubusercontent.com", timeout=45)
        try:
            conn.request("GET", path)
            with conn.getresponse() as response:
                if response.status in (408, 429) or response.status >= 500:
                    raise OSError(f"HTTP {response.status} {rel}")
                require(response.status == 200, f"下载失败 HTTP {response.status} {rel}")
                data = response.read(meta["size"] + 1)
                if len(data) < meta["size"]:
                    raise OSError(f"图形库下载不完整 {rel}")
                return _check(data, rel, meta)
        except (OSError, HTTPException):
            if attempt == 2:
                raise
        finally:
            conn.close()
        time.sleep(2 ** attempt)


def _rename_new(src, dst):
    # Linux renameat2(AT_FDCWD, ..., RENAME_NOREPLACE) preserves a concurrent writer.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    if rename(-100, os.fsencode(src), -100, os.fsencode(dst), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), dst)


def _install(path, data):
    # Check each ancestor before creating the next one.
    for parent in reversed(path.parents):
        if not os.path.lexists(parent):
            parent.mkdir()
        require(stat.S_ISDIR(parent.lstat().st_mode), f"拒绝非目录或链接 {parent}")
    tmp = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        _rename_new(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def stage(tree, *, offline=False):
    release = platform.release().lower()
    require(platform.system() == "Linux" and platform.machine() == "x86_64"
            and "microsoft" in release and "wsl2" in release and os.geteuid() != 0,
            "图形库仅允许在 WSL2 x64 普通用户下处理")
    tree = Path(tree)
    require(tree.parts[-2:] == ("tuned", "source"), "图形库仅限 tuned/source")
    _directory(tree / VENDOR)
    target = tree / VENDOR / "sagit-gpu"
    cache = tree.parent / "gpu-cache" / COMMIT
    if os.path.lexists(cache.parent):
        _directory(cache.parent)
    files = _manifest()
    installed = _inventory(target, files)
    cached = _inventory(cache, files)
    missing = files.keys() - installed
    require(not offline or not missing, f"缺少图形库 {sorted(missing)}")
    for rel in sorted(missing):
        if rel in cached:
            data = _read(cache / rel, rel, files[rel])
        else:
            data = _download(rel, files[rel])
            _install(cache / rel, data)
        _install(target / rel, data)
    return {(target / rel).relative_to(tree).as_posix() for rel in files}


def verify_outputs(product):
    vendor = Path(product) / "vendor"
    _directory(vendor)
    for abi in ABIS:
        _directory(vendor / abi / "hw")
        old = vendor / abi / "hw/vulkan.msm8998.so"
        require(not os.path.lexists(old), f"仍有旧 Vulkan 驱动 {old}")
    for rel, meta in _manifest().items():
        path = vendor / rel
        _directory(path.parent)
        _read(path, rel, meta)
