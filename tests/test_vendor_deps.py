"""Sectionless synthetic ELF fixtures, with no dependency on a cross compiler."""
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import check_vendor_deps as check


def image(bits=64, needed=(), soname=None, runpath=None, interp=False, pie=False, machine=None):
    """Two mapped segments. Keep the load address distinct from the file offset."""
    word = "Q" if bits == 64 else "I"
    hdr = struct.Struct("<16sHHI" + 3 * word + "I6H")
    ph = struct.Struct("<II6Q" if bits == 64 else "<8I")
    entry = struct.Struct("<" + word * 2)
    interp_string = b"/system/bin/linker\0" if interp else b""
    count = 2 + int(interp)
    interp_off = hdr.size + count * ph.size
    dynamic_off = interp_off + len(interp_string)
    strings = bytearray(b"\0")
    tags = []
    for tag, name in [(1, n) for n in needed] + [(14, soname), (29, runpath)]:
        if name is not None:
            tags.append((tag, len(strings)))
            strings.extend(name.encode() + b"\0")
    if pie:
        tags.append((0x6FFFFFFB, 0x08000000))
    base = 0x10000
    str_off = dynamic_off + (len(tags) + 3) * entry.size
    tags.extend([(5, base + str_off), (10, len(strings)), (0, 0)])
    dynamic = b"".join(entry.pack(*t) for t in tags)
    ident = b"\x7fELF" + bytes([bits // 32, 1, 1])
    cpu = machine or (183 if bits == 64 else 40)
    header = hdr.pack(ident, 3, cpu, 1, 0, hdr.size, 0, 0, hdr.size, ph.size, count, 0, 0, 0)

    def segment(kind, offset, size):
        fields = offset, base + offset, 0, size, size
        return ph.pack(kind, 4, *fields, 1) if bits == 64 else ph.pack(kind, *fields, 4, 1)

    table = segment(1, 0, str_off + len(strings)) + segment(2, dynamic_off, len(dynamic))
    if interp:
        table += segment(3, interp_off, len(interp_string))
    return header + table + interp_string + dynamic + strings


class VendorDependencies(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def path(self, name):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        return file

    def put(self, name, **options):
        self.path(name).write_bytes(image(**options))

    def issues(self):
        return {i["needed"]: i["status"] for i in check.audit(self.root)["issues"]}

    def test_service_needs_real_file_not_soname_or_other_abi(self):
        dep = "vendor.qti.hardware.display.config-V12-ndk.so"
        self.put("vendor/bin/hw/power", needed=[dep], interp=True, pie=True)
        self.put("vendor/lib64/other.so", soname=dep)
        self.assertEqual(self.issues(), {dep: "MISSING"})
        self.put("vendor/lib/" + dep, bits=32)
        self.put("vendor/lib64/" + dep, machine=62)
        self.assertEqual(self.issues(), {dep: "WRONG_ABI"})
        self.put("vendor/lib64/" + dep)
        self.assertEqual(self.issues(), {})

    def test_scan_libraries_too_and_keep_legacy_dsos_with_interp(self):
        self.put("vendor/bin/camera", bits=32, needed=["libcamera.so"])
        self.put("vendor/lib/hw/libcamera.so", bits=32, needed=["libeffect.so"], interp=True)
        self.put("vendor/lib/rfsa/adsp/libdsp.so", bits=32, machine=164, needed=["ignored.so"])
        report = check.audit(self.root)
        self.assertEqual(report["elfs"], {"32": 2})
        self.assertEqual(self.issues(), {"libeffect.so": "MISSING"})
        self.assertEqual(report["issues"][0]["consumers"], ["/vendor/lib/hw/libcamera.so"])

    def test_aliases_and_runpath(self):
        self.put("vendor/bin/service", needed=["liba.so", "libb.so", "libc.so", "libd.so"],
                 runpath="${ORIGIN}/../lib64/private")
        self.put("vendor/lib64/egl/real.so")
        self.path("vendor/lib64/liba.so").symlink_to("egl/real.so")
        self.put("vendor/odm/lib64/libb.so")
        self.put("vendor/lib64/private/libc.so")
        self.path("vendor/lib64/libd.so").symlink_to("/vendor/lib64/missing.so")
        self.assertEqual(self.issues(), {"libd.so": "INVALID"})
        self.path("vendor/lib64/missing.so").symlink_to("libd.so")
        self.assertEqual(self.issues(), {"libd.so": "INVALID"})

    def test_llndk_needs_a_provider_and_private_paths_require_review(self):
        self.put("vendor/bin/test", needed=["libc.so", "libx.so", "libprivate.so", "libgone.so"])
        self.path("system/etc/llndk.libraries.txt").write_text("libc.so\nlibx.so\nlibgone.so\n")
        self.put("system/system_ext/lib64/libx.so")
        self.put("system/product/lib64/libprivate.so")
        self.path("system/lib64/libc.so").symlink_to("/apex/com.android.runtime/lib64/bionic/libc.so")
        self.path("system/apex/com.android.runtime.apex").touch()
        self.put("apex/com.android.runtime/lib64/bionic/libc.so")
        self.assertEqual(self.issues(), {"libprivate.so": "REVIEW", "libgone.so": "MISSING"})
        self.assertEqual(check.audit(self.root)["resolved"], {"apex": 1, "llndk": 1})

    def test_ignore_stale_files_and_test_apex(self):
        self.put("vendor/bin/test", needed=["libmissing.so"])
        self.put("vendor/lib64/libmissing.so")
        self.path("installed-files-vendor.txt").write_text("  256  /vendor/bin/test\n")
        self.path("system/apex/active.capex").touch()
        self.put("apex/debug/lib64/libmissing.so")
        self.assertEqual(self.issues(), {"libmissing.so": "MISSING"})
        self.assertEqual(check.audit(self.root)["unexpanded_apex"], ["active"])

    def test_empty_and_truncated_inputs_are_not_a_clean_scan(self):
        with self.assertRaises(ValueError):
            check.audit(self.root)
        self.path("vendor/bin/bad").write_bytes(image(needed=["libx.so"])[:-8])
        with self.assertRaisesRegex(ValueError, "truncated"):
            check.audit(self.root)


if __name__ == "__main__":
    unittest.main()
