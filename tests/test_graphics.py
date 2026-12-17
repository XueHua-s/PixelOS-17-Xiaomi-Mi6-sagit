"""Synthetic ARM ELF headers only. Never contact the network."""

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sagit_graphics as gpu
import phase5_fixes as fixes
import wsl2


class GraphicsIntegration(unittest.TestCase):
    def test_real_vendor_module_names_and_pin_binding(self):
        series = fixes.load(wsl2.CONTROL / fixes.TUNED_DIRECTORY, layer=fixes.TUNED_DIRECTORY.name)
        self.assertTrue(wsl2.uses_walleye("tuned", series))
        self.assertFalse(wsl2.uses_walleye("baseline", fixes.load(wsl2.CONTROL / fixes.DIRECTORY)))
        with self.assertRaisesRegex(ValueError, "跨分支"):
            wsl2.uses_walleye("baseline", series)
        for prefix in ("0109-", "0110-", "0113-"):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, "缺失"):
                wsl2.uses_walleye("tuned", [p for p in series if not p.name.startswith(prefix)])
        stub = next(f for f in series if f.name.startswith("0113-"))
        self.assertEqual(stub.project, "frameworks/native")
        self.assertIn(b'-        unversioned: true,', stub.data)
        for patch_file in series:
            self.assertFalse(any(line.startswith(b"+") and
                                 (b'check_elf_files: false' in line or
                                  b'allow_undefined_symbols: true' in line)
                                 for line in patch_file.data.splitlines()))
        vendor = next(f for f in series if f.name.startswith("0109-"))
        self.assertEqual(vendor.project, gpu.VENDOR.as_posix())
        added = [line[1:].strip() for line in vendor.data.decode().splitlines()
                 if line.startswith("+")]
        declared = [line.split('"')[1][len("sagit-gpu/"):] for line in added
                    if line.startswith('"sagit-gpu/')]
        self.assertCountEqual(declared, list(gpu._manifest()))
        self.assertIn('name: "vulkan.adreno",', added)
        self.assertIn('compile_multilib: "both",', added)
        self.assertNotIn("check_elf_files: false,", added)
        with patch.object(wsl2, "digest", return_value="0" * 64):
            with self.assertRaisesRegex(ValueError, "清单与补丁"):
                wsl2.uses_walleye("tuned", series)

    def test_pre_sign_checks_require_both_adreno_properties(self):
        series = fixes.load(wsl2.CONTROL / fixes.TUNED_DIRECTORY, layer=fixes.TUNED_DIRECTORY.name)
        with TemporaryDirectory() as tmp, patch.object(fixes, "committed", return_value=("c", series)), \
                patch.object(fixes, "reconcile", return_value={}), patch.object(gpu, "stage") as stage, \
                patch.object(gpu, "verify_outputs") as outputs:
            tree = Path(tmp)
            product = tree / "out/target/product/sagit"
            props = product / "vendor/build.prop"
            props.parent.mkdir(parents=True)
            props.write_text("ro.hardware.egl=adreno\nro.hardware.vulkan=adreno\n")
            wsl2.verify_inputs(tree, tree, "c", {}, profile="tuned")
            stage.assert_called_once_with(tree, offline=True)
            outputs.assert_called_once_with(product)
            props.write_text(props.read_text() + "ro.hardware.vulkan=msm8998\n")
            with self.assertRaisesRegex(ValueError, "图形驱动属性"):
                wsl2.verify_inputs(tree, tree, "c", {}, profile="tuned")


class Graphics(unittest.TestCase):
    def mock(self, obj, name, value):
        p = patch.object(obj, name, value)
        self.addCleanup(p.stop)
        return p.start()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.tree = root / "tuned/source"
        self.target = self.tree / gpu.VENDOR / "sagit-gpu"
        self.target.parent.mkdir(parents=True)
        self.cache = self.tree.parent / "gpu-cache" / gpu.COMMIT
        self.manifest = self.mock(gpu, "MANIFEST", root / "graphics.json")
        self.mock(gpu.platform, "system", lambda: "Linux")
        self.mock(gpu.platform, "machine", lambda: "x86_64")
        self.mock(gpu.platform, "release", lambda: "5.15-microsoft-standard-WSL2")
        self.mock(os, "geteuid", lambda: 1000)
        if sys.platform != "linux":
            self.mock(gpu, "_rename_new", os.rename)
        self.http = self.mock(gpu, "HTTPSConnection", Mock())
        self.mock(gpu.time, "sleep", Mock())
        self.data = {}
        for abi, (cls, machine) in gpu.ABIS.items():
            header = b"\x7fELF" + bytes([cls, 1]) + bytes(12) + bytes([machine, 0]) + bytes(44)
            for name in gpu.REQUIRED + ("libextra.so",):
                self.data[abi + "/" + name] = header + name.encode()
        self.rel = "lib64/egl/libEGL_adreno.so"
        self.write_manifest()

    def write_manifest(self):
        self.files = {k: dict(size=len(v), sha256=hashlib.sha256(v).hexdigest(),
                              blob=hashlib.sha1(b"blob %d\0" % len(v) + v).hexdigest())
                      for k, v in self.data.items()}
        self.save()

    def save(self):
        self.manifest.write_text(json.dumps(dict(commit=gpu.COMMIT, files=self.files)))

    def fill(self, root):
        for rel, data in self.data.items():
            path = root / rel
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(data)

    def test_cache_and_offline(self):
        self.fill(self.cache)
        with self.assertRaises(ValueError):
            gpu.stage(self.tree, offline=True)
        self.assertFalse(self.target.exists())
        paths = gpu.stage(self.tree)
        self.assertEqual(paths, {(self.target / k).relative_to(self.tree).as_posix() for k in self.data})
        self.assertFalse((self.target / self.rel).samefile(self.cache / self.rel))
        shutil.rmtree(self.cache.parent)
        with patch.object(gpu, "_install", side_effect=AssertionError):
            self.assertEqual(gpu.stage(self.tree, offline=True), paths)
            self.assertEqual(gpu.stage(self.tree), paths)
        self.assertFalse(self.cache.parent.exists())
        self.http.assert_not_called()

    def test_retry_and_pinned_url(self):
        self.fill(self.target)
        (self.target / self.rel).unlink()
        response = io.BytesIO(self.data[self.rel])
        response.status = 200
        conn = self.http.return_value
        conn.getresponse.side_effect = [TimeoutError(), response]
        gpu.stage(self.tree)
        self.http.assert_called_with("raw.githubusercontent.com", timeout=45)
        conn.request.assert_called_with("GET", "/TheMuppets/proprietary_vendor_google/"
                                        + gpu.COMMIT + "/walleye/proprietary/vendor/" + self.rel)
        self.assertEqual(conn.close.call_count, 2)
        self.assertEqual((self.cache / self.rel).read_bytes(), self.data[self.rel])

    def test_bad_download_never_installed(self):
        for status in (302, 200):
            response = io.BytesIO(bytes(1024))
            response.status = status
            self.http.return_value.getresponse.return_value = response
            with self.assertRaises(ValueError):
                gpu.stage(self.tree)
            self.assertFalse(self.cache.exists() or self.target.exists())

    def test_manifest_and_abi(self):
        self.fill(self.target)
        for field, value in (("size", 123), ("sha256", "1" * 64), ("blob", "1" * 40)):
            self.write_manifest()
            self.files[self.rel][field] = value
            self.save()
            with self.assertRaises(ValueError):
                gpu.stage(self.tree)
        for index in (4, 18):
            data = bytearray(self.data[self.rel])
            data[index] ^= 1
            (self.target / self.rel).write_bytes(data)
            self.data[self.rel] = data
            self.write_manifest()
            with self.assertRaises(ValueError):
                gpu.stage(self.tree)
            data[index] ^= 1
        (self.target / self.rel).unlink()
        del self.files[self.rel]
        self.save()
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        self.write_manifest()
        self.files["lib/../escape.so"] = self.files["lib/libextra.so"]
        self.save()
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        self.http.assert_not_called()

    def test_unknown_and_links(self):
        self.fill(self.cache)
        path = self.cache / self.rel
        path.write_bytes(b"not a driver")
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        self.assertEqual(path.read_bytes(), b"not a driver")
        path.write_bytes(self.data[self.rel])
        self.target.mkdir()
        extra = self.target / "unexpected"
        extra.touch()
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        extra.unlink()
        link = self.target / "lib64"
        link.symlink_to(self.cache / "lib64")
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        link.unlink()
        os.link(path, self.tree / "alias")
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        self.assertEqual(list(self.target.iterdir()), [])
        self.http.assert_not_called()

    def test_scope_and_parent(self):
        for root in (self.tree.parent / "other", self.tree.parent.parent / "baseline/source"):
            with self.assertRaises(ValueError):
                gpu.stage(root)
        with patch.object(os, "geteuid", return_value=0):
            with self.assertRaises(ValueError):
                gpu.stage(self.tree)
        with patch.object(gpu.platform, "release", return_value="Linux"):
            with self.assertRaises(ValueError):
                gpu.stage(self.tree)
        (self.tree / "vendor").rename(self.tree / "real")
        (self.tree / "vendor").symlink_to(self.tree / "real")
        with self.assertRaises(ValueError):
            gpu.stage(self.tree)
        self.http.assert_not_called()

    def test_concurrent_writer(self):
        self.fill(self.cache)
        def race(src, dest):
            dest.write_bytes(b"other writer")
            raise FileExistsError(dest)
        with patch.object(gpu, "_rename_new", side_effect=race):
            with self.assertRaises(FileExistsError):
                gpu.stage(self.tree)
        dest = self.target / min(self.data)
        self.assertEqual(dest.read_bytes(), b"other writer")
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_outputs(self):
        vendor = self.tree / "vendor"
        self.fill(vendor)
        gpu.verify_outputs(self.tree)
        old = vendor / "lib/hw/vulkan.msm8998.so"
        old.symlink_to("missing")
        with self.assertRaises(ValueError):
            gpu.verify_outputs(self.tree)
        old.unlink()
        (vendor / self.rel).write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            gpu.verify_outputs(self.tree)

    def test_vendor_reconstruction_keeps_transfer_order(self):
        a, b = b"A" * gpu.BLOCK, b"B" * gpu.BLOCK
        ranges = [(2, 3), (0, 1)]
        dest = self.tree / "test.img"
        gpu._restore(io.BytesIO(b + a), ranges, dest, 4 * gpu.BLOCK)
        self.assertEqual(dest.read_bytes(), a + bytes(gpu.BLOCK) + b + bytes(gpu.BLOCK))
        for i, bad in enumerate((a, a + b[:-1], a + b + b"x")):
            with self.assertRaises(ValueError):
                gpu._restore(io.BytesIO(bad), ranges, self.tree / str(i), 4 * gpu.BLOCK)

    def test_invalid_ota_stops_before_decompression(self):
        with ZipFile(io.BytesIO(), "w") as ota, patch.object(gpu.subprocess, "Popen") as proc:
            ota.writestr("vendor.transfer.list", b"4\n1\n0\n0\nnew 2,0,1\n")
            with self.assertRaisesRegex(ValueError, "缺少"):
                gpu.verify_ota(ota, self.tree, self.tree)
            ota.writestr("vendor.new.dat.br", b"")
            with self.assertRaisesRegex(ValueError, "分区"):
                gpu.verify_ota(ota, self.tree, self.tree)
            proc.assert_not_called()

    def test_image_legacy_and_debugfs_errors(self):
        def read(argv, **kwargs):
            op, name = argv[2].split()
            if op == "stat":
                return Mock(stdout=b"", stderr=name.encode() + b": File not found by ext2_lookup\n")
            if name == "/build.prop":
                return Mock(stdout=b"ro.hardware.egl=adreno\nro.hardware.vulkan=adreno\n")
            return Mock(stdout=self.data[name[1:]])
        with patch.object(gpu.subprocess, "run", side_effect=read):
            gpu.verify_image(self.tree, self.tree / "vendor.img")
            self.data[self.rel] = self.data[self.rel][::-1]
            with self.assertRaisesRegex(ValueError, "内容或 ABI"):
                gpu.verify_image(self.tree, self.tree / "vendor.img")
        for out, err in ((b"Inode: 99", b""), (b"", b"I/O error")):
            with patch.object(gpu.subprocess, "run", return_value=Mock(stdout=out, stderr=err)):
                with self.assertRaisesRegex(ValueError, "旧 Vulkan"):
                    gpu.verify_image(self.tree, self.tree / "vendor.img")
