"""No Android tree, signing keys or USB connection required."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_package_upgrade as packages


class SignedApps(unittest.TestCase):
    def test_signer_formats_and_key_rotation_ranges(self):
        digest = " certificate SHA-256 digest: " + "0" * 64
        for prefix in ("Signer #1", "V3.0 Signer:", "V2 Signer #1:"):
            self.assertEqual(packages.signers(prefix + digest), (prefix + digest,))
        lines = ["V3.1 Signer: (minSdkVersion=33, maxSdkVersion=2147483647)" + digest,
                 "V3.0 Signer: (minSdkVersion=24, maxSdkVersion=32)" + digest,
                 "Source Stamp Signer:" + digest]
        raw = "\n".join(lines)
        self.assertEqual(packages.signers(raw), tuple(sorted(lines[:2])))
        self.assertNotEqual(packages.signers(raw.replace("=33", "=34")), packages.signers(raw))
        for invalid in (lines[2], "", raw + "\nUnknown Signer:" + digest, "V3.0 Signer:" + digest[:-1]):
            with self.assertRaises(ValueError):
                packages.signers(invalid)

    def test_compare_root_attributes(self):
        manifest = """E: manifest (line=2)
    A: android:versionCode(0x0101021b)=37
    A: android:sharedUserId(0x0101000b)="android.uid.system"
    A: android:versionCodeMajor(0x01010576)=1
    E: application
      A: android:versionCode(0x0101021b)=9"""
        first = packages.manifest_ids(manifest)
        self.assertEqual(len(first), 3)
        for original in ("37", "uid.system", ")=1"):
            self.assertNotEqual(first, packages.manifest_ids(manifest.replace(original, "changed")))
        with self.assertRaises(ValueError):
            packages.manifest_ids("no manifest")

    def test_no_unreviewed_additions_or_removals(self):
        self.assertFalse(set(packages.TUNED_ADDED) & set(packages.TUNED_REMOVED))
        self.assertEqual(packages.TUNED_ADDED[packages.EARBUDS], "org.lineageos.sagit.earbuds")
        self.assertEqual(packages.TUNED_ADDED[packages.UPDATER_RRO],
                         "net.pixelos.ota.auto_generated_rro_product__")
        self.assertEqual(packages.TUNED_ADDED[packages.APERTURE], "org.lineageos.aperture")
        self.assertEqual(packages.TUNED_ADDED[packages.PHOTOS], "com.google.android.apps.photos")
        base_kept = {"/system/app/A.apk", "/system/apex/B.capex", "/vendor/app/C.apk"}
        old = base_kept | set(packages.TUNED_REMOVED)
        new = base_kept | set(packages.TUNED_ADDED)
        self.assertEqual(packages.inventory(old, new), sorted(new))
        # Missing any expected addition or retaining any removed APK must fail closed.
        for item in packages.TUNED_ADDED:
            with self.assertRaises(ValueError):
                packages.inventory(old, new - {item})
            with self.assertRaises(ValueError):
                packages.inventory(old | {item}, new)
        for item in packages.TUNED_REMOVED:
            with self.assertRaises(ValueError):
                packages.inventory(old, new | {item})
            with self.assertRaises(ValueError):
                packages.inventory(old - {item}, new)
        for changed in (
            old,
            new - {"/vendor/app/C.apk"},
            new | {"/system/app/D.apk"},
        ):
            with self.assertRaises(ValueError):
                packages.inventory(old, changed)

    def test_installed_files_are_data_only(self):
        with TemporaryDirectory() as d:
            product = Path(d)
            system = product / "installed-files.txt"
            system.write_text("123 /system/app/A.apk\n11 /system/lib/libA.so\n")
            vendor = product / "installed-files-vendor.txt"
            vendor.write_text("12 /vendor/app/T.apk\n")
            self.assertEqual(packages.packages(product), {"/system/app/A.apk", "/vendor/app/T.apk"})
            for invalid in ("/system/app/T.apk", "/vendor/../parent.apk", "/vendor/one !.apk"):
                vendor.write_text("42 " + invalid + "\n")
                with self.assertRaises(ValueError):
                    packages.packages(product)
