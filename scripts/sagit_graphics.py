"""Stage pinned walleye GPU libraries in the tuned WSL2 tree only."""

import ctypes
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
import time

from check_partitions import LIMITS
from flash_sagit import require
from verify_sideload import BLOCK, new_ranges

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


def verify_properties(lines):
    for key in ("egl", "vulkan"):
        prefix = f"ro.hardware.{key}="
        require([s for s in lines if s.startswith(prefix)] == [prefix + "adreno"],
                f"图形驱动属性错误 {key}")


def verify_image(hostbin, image):
    """Check the actual ext4 payload without a privileged mount or an on-device write."""
    def debugfs(command):
        return subprocess.run([hostbin / "debugfs_static", "-R", command, image],
                              env=dict(os.environ, LC_ALL="C"), capture_output=True, check=True)

    for abi in ABIS:
        old = f"/{abi}/hw/vulkan.msm8998.so"
        result = debugfs("stat " + old)
        # debugfs may return zero even on lookup or I/O failure.
        require(not result.stdout and (old + ": File not found by ext2_lookup").encode()
                in result.stderr, f"无法排除旧 Vulkan 驱动 {old}")
    verify_properties(debugfs("cat /build.prop").stdout.decode().splitlines())
    for rel, meta in _manifest().items():
        _check(debugfs("cat /" + rel).stdout, rel, meta)


def _restore(stream, ranges, image, size):
    # A new sparse file reads as zero in the transfer list's zero/erase regions.
    with image.open("xb") as dest:
        dest.truncate(size)
        for start, stop in ranges:
            dest.seek(start * BLOCK)
            remaining = (stop - start) * BLOCK
            while remaining:
                chunk = stream.read(min(1 << 20, remaining))
                require(chunk, "vendor.new.dat 数据截断")
                dest.write(chunk)
                remaining -= len(chunk)
        require(not stream.read(1), "vendor.new.dat 含多余数据")


def verify_ota(ota, hostbin, scratch):
    """Independently reconstruct the full, signed vendor block transfer."""
    transfer = "vendor.transfer.list"
    payload = "vendor.new.dat.br"
    for name in (transfer, payload):
        require(ota.namelist().count(name) == 1, f"缺少或重复的 {name}")
    size = LIMITS["vendor"]
    ranges = new_ranges(ota.read(transfer).decode("ascii"), size // BLOCK)
    with TemporaryDirectory(dir=scratch) as tmp:
        compressed = Path(tmp) / payload
        image = Path(tmp) / "vendor.img"
        with ota.open(payload) as src, compressed.open("xb") as out:
            shutil.copyfileobj(src, out, 1 << 20)
        with subprocess.Popen([hostbin / "brotli", "-d", "-c", compressed],
                              stdout=subprocess.PIPE) as proc:
            with proc.stdout:
                _restore(proc.stdout, ranges, image, size)
            require(proc.wait() == 0, "vendor Brotli 解码失败")
        verify_image(hostbin, image)
