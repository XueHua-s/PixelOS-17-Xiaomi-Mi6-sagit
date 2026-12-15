"""Check the two different non-A/B releasetools input conventions."""
import io
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from zipfile import ZipFile

COMMON = Path(__file__).resolve().parents[1] / "repos/device/xiaomi/msm8998-common"


@unittest.skipUnless(COMMON.is_dir(), "requires both device trees in the Stage A checkout")
class OTATest(unittest.TestCase):
    def check_assertion(self, function, field):
        release = runpy.run_path(str(COMMON / "releasetools.py"))
        lines = []
        with ZipFile(io.BytesIO(), "w") as source:
            source.write(COMMON / "board-info.txt", "OTA/android-info.txt")
            release[function](SimpleNamespace(script=SimpleNamespace(AppendExtra=lines.append),
                                              **{field: source}))
        line, = lines
        self.assertIn('xiaomi.verify_trustzone("TZ.BF.4.0.6-00178")', line)
        self.assertIn("MIUI firmware version 9.5.16", line)

    def test_full_ota(self):
        self.check_assertion("FullOTA_Assertions", "input_zip")

    def test_incremental_ota(self):
        self.check_assertion("IncrementalOTA_Assertions", "target_zip")
