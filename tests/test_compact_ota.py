from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import compact_ota as ota


class CompactOta(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.old = self.root / "original.zip"
        self.new = self.root / "compact.zip"
        self.replacement = self.root / "compact.br"
        self.replacement.write_bytes(b"new")
        self.part = "system.new.dat.br"
        self.meta = "META-INF/com/android/metadata"
        self.write(self.old, payload=b"original")

    def write(self, path, *, payload=b"new", script=b"checks", method=ZIP_STORED, recovery=True):
        with ZipFile(path, "w") as z:
            z.writestr(self.meta, b"meta")
            z.writestr(self.part, payload, compress_type=method)
            z.writestr("updater-script", script, compress_type=ZIP_DEFLATED)
            if recovery:
                z.writestr("recovery.img", b"recovery")

    def compare(self):
        with ZipFile(self.old) as old, ZipFile(self.new) as new:
            ota.check_entries(old, new, self.part)

    def test_only_recompress_and_never_overwrite(self):
        with patch.object(ota, "expected_blocks", return_value=([], ota.BLOCK_HASHES["system"])):
            ota.prepare(self.old, self.new, "system", self.replacement)
        self.compare()
        with self.assertRaises(FileExistsError):
            ota.prepare(self.old, self.new, "system", self.replacement)

    def test_reject_changed_data_before_signing(self):
        with patch.object(ota, "expected_blocks", return_value=([], "bad")):
            with self.assertRaisesRegex(ValueError, "禁止签名"):
                ota.prepare(self.old, self.new, "system", self.replacement)
        self.assertFalse(self.new.exists())

    def test_protect_scripts_and_recovery(self):
        for change in (dict(script=b"cleardata"), dict(recovery=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.write(self.new, **change)
                self.compare()

    def test_reject_method_or_size_change(self):
        for change in (dict(method=ZIP_DEFLATED), dict(payload=b"way too large")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.write(self.new, **change)
                self.compare()
        self.new.unlink()
        with patch.object(ota, "LIMIT", 1), self.assertRaises(ValueError):
            ota.prepare(self.old, self.new, "system", self.replacement)
        self.assertFalse(self.new.exists())

    def test_metadata_direct_read(self):
        offset = 30 + len(self.meta)
        with ZipFile(self.old) as z:
            ota.metadata_offsets(z, {"ota-property-files": f"metadata:{offset}:4  "})
            for spec in (f"metadata:{offset + 1}:4", f"metadata:{offset}:5", "other:0:4"):
                with self.subTest(spec=spec), self.assertRaises(ValueError):
                    ota.metadata_offsets(z, {"ota-property-files": spec})

    def test_known_releases_cover_1797490666_to_1797686751(self):
        self.assertIn("18a0fbdee69fd1721fe93cae331aa5b81b958d826121e495d5adceaea880a8c5", ota.KNOWN)
        self.assertIn("4b0cc868bf2ac70c24a62de8b0e187394b99acd05188a2e1faa050d70a9680a3", ota.KNOWN)
        self.assertIn("ab108a8ebc133b81b72b0922fc6367eb6e93cc22a88e5246b13c7c90b28223ba", ota.KNOWN)
        self.assertIn("342ad91f0efc4b57b172d8ccdbcda94674915c4eec3225c3af6a889b7499f260", ota.KNOWN)
        self.assertEqual(ota.ORIGINAL, "342ad91f0efc4b57b172d8ccdbcda94674915c4eec3225c3af6a889b7499f260")
        self.assertEqual(ota.BLOCK_HASHES, ota.KNOWN[ota.ORIGINAL])
