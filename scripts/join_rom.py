#!/usr/bin/env python3
"""Offline reassembly of the signed Mi 6 OTA. No device or network access."""
import argparse
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory

ROM = "PixelOS_sagit-17.0-tuned.zip"
DIGEST = "ff0b943f50a00fe04167d7d19eace7ac23397b4c1e28081bc6692737aebb35dc"
PARTS = (
    (".001", 1100000000, "b5eeff4ef2a09c3fca40e3d2d60a8ed9ef08beb88520e4470ca772c568c88b12"),
    (".002", 1055123557, "626875e5d600a55a70bfe7b238ca51c6e1d1cdc4e91fccead1c4b62f699e956d"),
)


def verify(path, size, expected, target=None, aggregate=None):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"缺少常规文件 {path.name}")
    if path.stat().st_size != size:
        raise ValueError(f"{path.name} 大小不符，预期 {size} 字节")
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
            if target is not None:
                target.write(block)
                aggregate.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} 的 SHA-256 不匹配")


def assemble(folder, parts=PARTS, expected=DIGEST):
    output = folder / ROM
    total = sum(size for _, size, _ in parts)
    if output.exists() or output.is_symlink():
        verify(output, total, expected)
        return output
    digest = hashlib.sha256()
    with TemporaryDirectory(prefix=".sagit-", dir=folder) as tmp:
        path = Path(tmp) / ROM
        with path.open("xb") as stream:
            for suffix, size, checksum in parts:
                verify(folder / (ROM + suffix), size, checksum, stream, digest)
        if digest.hexdigest() != expected:
            raise ValueError("合并结果与已签名的 ZIP 不一致")
        verify(path, total, expected)
        # Reserve the destination exclusively, including on filesystems without hard links.
        with output.open("xb"):
            pass
        try:
            os.replace(path, output)
        except OSError:
            output.unlink()
            raise
    return output


def main():
    parser = argparse.ArgumentParser(description="离线合并小米 6 发布分卷并校验 SHA-256，不连接手机。")
    parser.add_argument("directory", nargs="?", type=Path, default=Path(__file__).resolve().parent,
                        help="分卷目录，默认使用此脚本所在目录")
    args = parser.parse_args()
    try:
        result = assemble(args.directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"校验失败。{error}。请检查文件、剩余空间和下载完整性，先不要刷入。\n")
    print(f"校验通过  {result}\nSHA-256  {DIGEST}")


if __name__ == "__main__":
    main()
