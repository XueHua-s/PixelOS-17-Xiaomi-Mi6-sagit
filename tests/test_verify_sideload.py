"""Offline tests for read-only full OTA verification."""

import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import verify_sideload as verify


TRANSFER = """4
7
0
0
erase 2,7,9
new 4,3,5,5,7
zero 2,2,3
new 2,0,2
"""
SUCCESS = """adb sideload <filename>
I:whole-file signature verified against RSA key 0
Update package verification took 160.3 s (result 0).
Patching system image unconditionally...
Patching vendor image unconditionally...
Install completed with status 0.
"""


class SideloadChecks(unittest.TestCase):
    def test_ranges_in_payload_order(self):
        self.assertEqual(verify.new_ranges(TRANSFER, 9), [(3, 7), (0, 2)])

    def test_malformed_transfer(self):
        for old, new in [("4\n7", "3\n7"), ("\n7\n", "\n6\n"), ("new", "move"),
                         ("7,9", "7,10"), ("7,9", "7,8"), ("7,9", "6,9"),
                         ("2,0,2", "2,-1,2"), ("2,0,2", "3,0,2"),
                         ("3,5,5,7", "3,4,5,7"), ("2,2,3", "2,3,3")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                verify.new_ranges(TRANSFER.replace(old, new), 9)

    def test_only_latest_success(self):
        verify.check_install("adb sideload <filename>\nInstallation aborted\n" + SUCCESS)
        for text in ["adb sideload <filename>", SUCCESS.replace("result 0", "result 1"),
                     SUCCESS.replace("status 0", "status 3"), SUCCESS.replace("vendor", "system"),
                     SUCCESS + "Wiping data", SUCCESS + "Install completed with status 3."]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                verify.check_install(SUCCESS + text)

    def test_boot_matches_full_image(self):
        data = b"a" * verify.BLOCK
        with ZipFile(io.BytesIO(), "w") as ota:
            ota.writestr("boot.img", data)
            expected = hashlib.sha256(data).hexdigest()
            self.assertEqual(verify.expected_blocks(ota, "boot", expected), ([(0, 1)], expected))
            with self.assertRaises(ValueError):
                verify.expected_blocks(ota, "boot", "0" * 64)

    @unittest.skipUnless(shutil.which("brotli"), "requires host Brotli CLI")
    def test_brotli_stream_and_size(self):
        data = bytes(range(256)) * 12000
        raw = subprocess.check_output(["brotli", "-c"], input=data)
        self.assertEqual(verify.compressed_hash(io.BytesIO(raw), len(data)),
                         hashlib.sha256(data).hexdigest())
        for extra in (-1, 1):
            with self.assertRaises(ValueError):
                verify.compressed_hash(io.BytesIO(raw), len(data) + extra)

    def test_readback_uses_cust_and_stops_on_mismatch(self):
        session = verify.flash.Transport("recovery", "7", "usb")
        with patch.object(verify.flash, "read", return_value=str(verify.LIMITS["vendor"])), \
                patch.object(subprocess, "check_output", return_value="deadbeef  -\n") as run:
            with self.assertRaises(ValueError):
                verify.check_device(session, "vendor", [(4, 6)], "cafe")
            self.assertEqual(run.call_args.args[0], ["adb", "-t", "7", "shell", "-T", "sh", "-s"])
            script = run.call_args.kwargs["input"]
            self.assertIn("dd if=/dev/block/bootdevice/by-name/cust bs=4096 skip=4 count=2", script)
            self.assertNotRegex(script, r"of=|userdata|reboot|mount|flash")
