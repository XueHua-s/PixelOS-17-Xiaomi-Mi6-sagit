import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.join_rom import ROM, assemble


def sha(data):
    return hashlib.sha256(data).hexdigest()


class JoinRom(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.output = self.folder / ROM
        self.data = (b"PK\0\x03", b"\x00tail")
        self.parts = []
        self.paths = []
        for n, data in enumerate(self.data, 1):
            suffix = f".{n:03}"
            self.parts.append((suffix, len(data), sha(data)))
            self.paths.append(self.folder / (ROM + suffix))
            self.paths[-1].write_bytes(data)
        self.full = b"".join(self.data)
        self.expected = sha(self.full)

    def run_join(self):
        return assemble(self.folder, self.parts, self.expected)

    def test_valid_and_repeat(self):
        self.assertEqual(self.run_join().read_bytes(), self.full)
        self.paths[0].unlink()
        self.assertEqual(self.run_join(), self.output)

    def test_missing_truncated_or_corrupt(self):
        self.paths[1].unlink()
        for value in (None, b"bad", b"error"):
            if value is not None:
                self.paths[1].write_bytes(value)
            with self.assertRaises(ValueError):
                self.run_join()
            self.assertFalse(self.output.exists())
            self.assertFalse(list(self.folder.glob(".sagit-*")))

    def test_wrong_combined_hash(self):
        self.parts.reverse()
        with self.assertRaises(ValueError):
            self.run_join()
        self.assertFalse(self.output.exists())

    def test_existing_file_is_preserved(self):
        self.output.write_bytes(b"unrelated")
        with self.assertRaises(ValueError):
            self.run_join()
        self.assertEqual(self.output.read_bytes(), b"unrelated")

    def test_no_follow(self):
        self.output.symlink_to(self.paths[1])
        with self.assertRaises(ValueError):
            self.run_join()
        self.assertEqual(self.paths[1].read_bytes(), self.data[1])
