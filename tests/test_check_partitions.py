"""Test sagit's image gate without allocating full-sized partitions."""

from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_partitions as gate


def sparse(count, chunks):
    image = struct.pack("<I4H4I", 0xED26FF3A, 1, 0, 28, 12, 4096, count, len(chunks), 0)
    for kind, blocks, data in chunks:
        image += struct.pack("<2H2I", kind, 0, blocks, 12 + len(data)) + data
    return image


class Partitions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.system = self.out / "system.img"
        self.system.write_bytes(sparse(1310720, [(0xCAC3, 1310720, b"")]))
        for name in ("boot", "recovery"):
            (self.out / f"{name}.img").write_bytes(b"ANDROID!" + bytes(4088))
        vendor = bytearray(4096)
        struct.pack_into("<I", vendor, 1024 + 4, 4)
        struct.pack_into("<H", vendor, 1024 + 56, 0xEF53)
        (self.out / "vendor.img").write_bytes(vendor)

    def test_sparse_types(self):
        image = sparse(4, [(0xCAC1, 1, bytes(4096)), (0xCAC2, 2, b"abcd"),
                           (0xCAC3, 1, b""), (0xCAC4, 0, bytes(4))])
        self.system.write_bytes(image)
        self.assertEqual(gate.expanded_size(self.system), 4 * 4096)
        for bad in (image[:-1], image + b"x", sparse(2, [(0xCAC3, 1, b"")]),
                    sparse(1, [(0xCAC1, 1, b"")]), sparse(1, [(0xCAFF, 1, b"")])):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                self.system.write_bytes(bad)
                gate.expanded_size(self.system)

    def test_sparse_physical_limit(self):
        gate.check_images(self.out)
        self.system.write_bytes(sparse(1310721, [(0xCAC3, 1310721, b"")]))
        with self.assertRaisesRegex(ValueError, "exceeds partition by 4096"):
            gate.check_images(self.out)

    def test_raw_limit(self):
        with (self.out / "vendor.img").open("r+b") as vendor:
            vendor.truncate(832 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "vendor.img:.*exceeds partition by 1 "):
            gate.check_images(self.out)

    def test_truncated_raw_image(self):
        with (self.out / "vendor.img").open("r+b") as vendor:
            vendor.truncate(2048)
        with self.assertRaisesRegex(ValueError, "truncated ext4"):
            gate.check_images(self.out)

    def test_missing_or_extra_partition(self):
        (self.out / "recovery.img").unlink()
        with self.assertRaises(FileNotFoundError):
            gate.check_images(self.out)
        (self.out / "super.img").touch()
        with self.assertRaisesRegex(ValueError, "unexpected super.img"):
            gate.check_images(self.out)

    def test_layout_settings_cannot_be_overridden(self):
        gate.setting("BOARD_SIZE := 64 # existing", "BOARD_SIZE", 64)
        for text in ("", "BOARD_SIZE := 128", "BOARD_SIZE := 64\nBOARD_SIZE := 128"):
            with self.assertRaises(ValueError):
                gate.setting(text, "BOARD_SIZE", 64)

    def test_static_layout_needs_first_stage_ufs_paths(self):
        device = self.out / "device/xiaomi/sagit"
        common = device.parent / "msm8998-common"
        device.mkdir(parents=True)
        (device / "lineage_sagit.mk").write_text(
            "SAGIT_MINIMAL_GMS := true\n"
            "$(call inherit-product, vendor/custom/config/common_mini_phone.mk)\n")
        (device / "BoardConfig.mk").touch()
        (common / "rootdir/etc").mkdir(parents=True)
        board = common / "BoardConfigCommon.mk"
        board.write_text("TARGET_COPY_OUT_VENDOR := vendor\n"
                         "BOARD_KERNEL_CMDLINE += androidboot.boot_devices=soc/1da4000.ufshc\n" +
                         "".join(f"BOARD_{n.upper()}IMAGE_PARTITION_SIZE := {s}\n"
                                 for n, s in gate.LIMITS.items()))
        fstab = common / "rootdir/etc/fstab.qcom"
        mounts = ("/dev/block/by-name/system /system ext4 ro wait,first_stage_mount\n"
                  "/dev/block/by-name/cust /vendor ext4 ro wait,first_stage_mount\n")
        fstab.write_text(mounts)
        gate.check_layout(self.out)
        for bad in (mounts.replace("cust", "vendor"), mounts.replace("first_stage_mount", "recoveryonly"),
                    mounts.replace("block/by-name", "block/bootdevice/by-name")):
            fstab.write_text(bad)
            with self.assertRaisesRegex(ValueError, "first-stage mount"):
                gate.check_layout(self.out)
        fstab.write_text(mounts)
        board.write_text(board.read_text().replace("boot_devices", "boot_device"))
        with self.assertRaisesRegex(ValueError, "UFS boot device"):
            gate.check_layout(self.out)


if __name__ == "__main__":
    unittest.main()
