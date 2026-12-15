#!/usr/bin/env python3
"""Gate sagit's static layout and optionally measure all final flash images."""

import argparse
from pathlib import Path
import re
import struct

MiB = 1 << 20
# Physical limits are independent of the values reported by the build.
LIMITS = {"boot": 64 * MiB, "recovery": 64 * MiB, "system": 5120 * MiB, "vendor": 832 * MiB}
SPARSE = struct.Struct("<I4H4I")
CHUNK = struct.Struct("<2H2I")
MAGIC = 0xED26FF3A
RAW, FILL, SKIP, CRC32 = range(0xCAC1, 0xCAC5)


def setting(text, key, expected):
    matches = re.findall(rf"^\s*{key}\s*[:+?]?=\s*([^#\n]*)", text, re.MULTILINE)
    if [x.strip() for x in matches] != [str(expected)]:
        raise ValueError(f"expected one {key} = {expected}, found {matches}")


def check_layout(root):
    common = root / "device/xiaomi/msm8998-common"
    device = root / "device/xiaomi/sagit"
    board = (common / "BoardConfigCommon.mk").read_text() + "\n" + (device / "BoardConfig.mk").read_text()
    for image, size in LIMITS.items():
        setting(board, f"BOARD_{image.upper()}IMAGE_PARTITION_SIZE", size)
    setting(board, "TARGET_COPY_OUT_VENDOR", "vendor")
    if not re.search(r"^BOARD_KERNEL_CMDLINE\s*[:+]?=[^#\n]*\bandroidboot\.boot_devices="
                     r"soc/1da4000\.ufshc(?:\s|$)", board, re.MULTILINE):
        raise ValueError("missing UFS boot device for first-stage by-name links")
    product = (device / "lineage_sagit.mk").read_text()
    setting(product, "SAGIT_MINIMAL_GMS", "true")
    if not re.search(r"^\s*\$\(call inherit-product,\s*vendor/custom/config/common_mini_phone\.mk\)",
                     product, re.MULTILINE):
        raise ValueError("sagit must inherit the GMS-enabled PixelOS mini phone product")
    fstab = (common / "rootdir/etc/fstab.qcom").read_text()
    rows = [line.partition("#")[0].split() for line in fstab.splitlines()]
    for name, physical in (("system", "system"), ("vendor", "cust")):
        entries = [r for r in rows if len(r) >= 2 and r[1] == f"/{name}"]
        if (len(entries) != 1 or len(entries[0]) != 5
                or entries[0][0] != f"/dev/block/by-name/{physical}" or entries[0][2] != "ext4"
                or "first_stage_mount" not in entries[0][4].split(",")):
            raise ValueError(f"/{name} must map directly to {physical} at first-stage mount")
    print("Static partition layout verified. Image sizes require --product-out.")


def expanded_size(path):
    """Read the Android sparse header and every chunk, without unpacking the image."""
    size = path.stat().st_size
    if not path.is_file() or size < SPARSE.size:
        raise ValueError(f"{path}: missing or truncated image")
    with path.open("rb") as stream:
        header = stream.read(SPARSE.size)
        if path.stem in ("boot", "recovery"):
            if not header.startswith(b"ANDROID!"):
                raise ValueError(f"{path}: invalid Android boot image header")
            return size
        magic, major, _, hdr, chunk_hdr, block, count, chunks, _ = SPARSE.unpack(header)
        if magic != MAGIC:
            # A raw ext4 image must cover at least the filesystem it declares.
            stream.seek(1024)
            sb = stream.read(1024)
            if len(sb) < 1024 or sb[56:58] != b"\x53\xef":
                raise ValueError(f"{path}: expected Android sparse or raw ext4 image")
            blocks = struct.unpack_from("<I", sb, 4)[0]
            if struct.unpack_from("<I", sb, 96)[0] & 0x80:  # EXT4_FEATURE_INCOMPAT_64BIT
                blocks += struct.unpack_from("<I", sb, 336)[0] << 32
            log_block = struct.unpack_from("<I", sb, 24)[0]
            if not blocks or log_block > 6 or blocks * (1024 << log_block) > size:
                raise ValueError(f"{path}: invalid or truncated ext4 image")
            return size
        if (major != 1 or hdr < SPARSE.size or chunk_hdr < CHUNK.size or not block
                or block % 4 or not count or not chunks or hdr + chunks * chunk_hdr > size):
            raise ValueError(f"{path}: malformed sparse header")
        offset = hdr
        blocks = 0
        for number in range(chunks):
            if offset + chunk_hdr > size:
                raise ValueError(f"{path}: truncated sparse chunk {number}")
            stream.seek(offset)
            kind, _, n, length = CHUNK.unpack(stream.read(CHUNK.size))
            payload = {RAW: n * block, FILL: 4, SKIP: 0, CRC32: 4}.get(kind)
            if (payload is None or length != chunk_hdr + payload
                    or (kind == CRC32 and n != 0) or offset + length > size):
                raise ValueError(f"{path}: malformed sparse chunk {number}")
            blocks += n
            offset += length
        if offset != size or blocks != count:
            raise ValueError(f"{path}: sparse block count or file length mismatch")
        return blocks * block


def check_images(output):
    for name in ("product", "system_ext", "vendor_boot", "init_boot", "super", "super_empty"):
        if (output / f"{name}.img").exists():
            raise ValueError(f"unexpected {name}.img outside the static sagit layout")
    for name, limit in LIMITS.items():
        path = output / f"{name}.img"
        used = expanded_size(path)
        if used > limit:
            raise ValueError(f"{path}: {used} bytes exceeds partition by {used - limit} bytes")
        print(f"{name}.img: {used}/{limit} bytes after expansion")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Android source root")
    parser.add_argument("--product-out", type=Path, help="check PRODUCT_OUT or target-files IMAGES directory")
    args = parser.parse_args()
    try:
        check_layout(args.root)
        if args.product_out:
            check_images(args.product_out)
    except (ValueError, OSError, struct.error) as error:
        parser.exit(1, f"partition gate: {error}\n")


if __name__ == "__main__":
    main()
