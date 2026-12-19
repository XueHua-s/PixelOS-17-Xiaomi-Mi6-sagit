#!/usr/bin/env python3
"""Lossless packaging and independent comparison of verified sagit tuned OTAs."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import tempfile
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from flash_sagit import digest, ota_name, require, verified_release
from verify_sideload import expected_blocks
from wsl_release import check_ota, verify_signature

ROM = ota_name("tuned")
KNOWN = {
    # 1797490666 (b50b955)
    "18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5": {
        "boot": "85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38",
        "system": "4dc3e204f10b5a6fd20d3bb8e9519eb9a4832d0f36b2815583ebef579a61a1d8",
        "vendor": "1efe5d567fb3ee12fa00a66bc07054409050022e65fbf2915fcf7d8c52cc0041",
    },
    # 1797508722 (69834f7)
    "4b0cc868bf2ac70c24a62de8b0e187394b99acd05188a2e1faa050d70a9680a3": {
        "boot": "85f501eb7cd7796a56cf05ad96095561a997dbef12cd9cb21dbd3f70737b4e38",
        "system": "9d8c8e0bf69f75712932d593061373e5c6edd2228da24e6c600d0683ed1d4ae4",
        "vendor": "5c2c7f9444ea80f5f2292963f2661b599c2043de853784b69c696634d6415026",
    },
    # 1797579833 (ee5554a)
    "ab108a8ebc133b81b72b0922fc6367eb6e93cc22a88e5246b13c7c90b28223ba": {
        "boot": "6839a5e1438b95377b6cf0e0bcc702cdef59b5552864ac2cc6449838d5afa874",
        "system": "e1e9073cb9e2bd377788c54448eb6809362eb997eceb10b731bec999653523c7",
        "vendor": "4c0cd32bc3831a3ee38d260cc474b85dbd31b9a2e01b236343a45e8105d7234e",
    },
    # 1797686751 (93be1e0)
    "342ad91f0efc4b57b172d8ccdbcda94674915c4eec3225c3af6a889b7499f260": {
        "boot": "b4da763002241b99a4c37a73f7610db0df847f92033649d3619925f994c5f328",
        "system": "28632c2c5f1ed1ebd247b0db9bc2ee75d7321098dc2d24d1969d5b3cc4f3a59f",
        "vendor": "1c3f750118d57876df591a008e78f2ba65417d7c8e9af8b3ae30bfbdc5682b37",
    },
}
ORIGINAL = "342ad91f0efc4b57b172d8ccdbcda94674915c4eec3225c3af6a889b7499f260"
LIMIT = 1 << 31
BLOCK_HASHES = KNOWN[ORIGINAL]


def metadata_offsets(ota, fields):
    for spec in fields["ota-property-files"].strip().split(","):
        name, offset, length = spec.split(":")
        require(name in ("metadata", "metadata.pb"), "未知的 OTA 偏移字段")
        entry = ota.getinfo("META-INF/com/android/" + name)
        with open(ota.filename, "rb") as raw:
            raw.seek(entry.header_offset)
            local = raw.read(30)
            offset0 = raw.tell() + sum(struct.unpack("<HH", local[26:30]))
            require(local[:4] == b"PK\x03\x04" and entry.compress_type == ZIP_STORED
                    and int(offset) == offset0 and int(length) == entry.file_size,
                    f"{name} 的实际偏移或长度不符")


def check_entries(old, new, changed):
    require(old.namelist() == new.namelist() and len(new.namelist()) == len(set(new.namelist())),
            "条目、顺序或唯一性改变")
    for item in old.infolist():
        name = item.filename
        current = new.getinfo(name)
        require(current.compress_type == item.compress_type, f"{name} 的 ZIP 压缩方法改变")
        if name == changed:
            require(current.compress_type == ZIP_STORED and current.file_size < item.file_size,
                    "需要更小且直接存储的 Brotli 数据")
            continue
        with old.open(item) as src, new.open(current) as dst:
            while True:
                block = src.read(1 << 20)
                require(block == dst.read(1 << 20), f"{name} 内容改变")
                if not block:
                    break


def prepare(source, output, part, packed, hashes=None):
    expected = BLOCK_HASHES if hashes is None else hashes
    name = part + ".new.dat.br"
    require(packed.is_file() and not packed.is_symlink(), "需要已压缩的常规文件")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        tmp = Path(work) / "unsigned.zip"
        with ZipFile(source) as old:
            size = source.stat().st_size - old.getinfo(name).file_size + packed.stat().st_size
            require(size < LIMIT, f"预计大小 {size} 仍超过单附件上限")
            with ZipFile(tmp, "x", allowZip64=False, compresslevel=9) as new:
                for entry in old.infolist():
                    src = packed.open("rb") if entry.filename == name else old.open(entry)
                    item = ZipInfo(entry.filename, entry.date_time)
                    item.compress_type = entry.compress_type
                    with src, new.open(item, "w") as dst:
                        shutil.copyfileobj(src, dst, 1 << 20)
        with ZipFile(tmp) as unsigned:
            require(expected_blocks(unsigned, part, expected["boot"])[1] == expected[part],
                    f"{part} 数据与实机不符，禁止签名")
        os.link(tmp, output)


def verify(source, candidate, part, release, hashes=None):
    expected_map = BLOCK_HASHES if hashes is None else hashes
    require(candidate.is_file() and not candidate.is_symlink() and candidate.stat().st_size < LIMIT,
            "签名包缺失、为符号链接或超过上限")
    with tempfile.TemporaryDirectory(dir=candidate.parent) as t:
        # Existing signature checker writes signature.der one level above the ZIP directory.
        path = Path(t) / "check" / ROM
        path.parent.mkdir()
        os.link(candidate, path)
        verify_signature(path, release / "releasekey.x509.pem")
    with ZipFile(source) as old, ZipFile(candidate) as new:
        check_entries(old, new, part + ".new.dat.br")
        metadata = check_ota(new, release)
        metadata_offsets(new, metadata)
        require(new.read("META-INF/com/android/otacert") == (release / "releasekey.x509.pem").read_bytes(),
                "OTA 证书发生变化")
        for name, expected in expected_map.items():
            ranges, actual = expected_blocks(new, name, expected_map["boot"])
            require(actual == expected, f"{name} 与实机读回结果不符")
            print(name, len(ranges), sum(b - a for a, b in ranges), actual, flush=True)
    print("SHA-256", digest(candidate), "bytes", candidate.stat().st_size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "verify"))
    parser.add_argument("original", type=Path, help="Original private tuned release directory")
    parser.add_argument("part", choices=("system", "vendor"))
    parser.add_argument("zip", type=Path, help="Unsigned output for prepare, signed input for verify")
    parser.add_argument("--packed", type=Path, help="Replacement .new.dat.br (prepare only)")
    args = parser.parse_args()
    os.umask(0o077)
    identity = verified_release(args.original, "tuned")[0]
    require(identity in KNOWN, "仅接受本次实机验收的签名包")
    hashes = KNOWN[identity]
    source = args.original / ROM
    if args.mode == "prepare":
        require(args.packed is not None, "缺少重新压缩的数据")
        prepare(source, args.zip, args.part, args.packed, hashes)
    else:
        require(args.packed is None, "验证只读取签名 ZIP 本身")
        verify(source, args.zip, args.part, args.original, hashes)


if __name__ == "__main__":
    main()
