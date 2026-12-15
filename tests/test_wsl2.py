"""Offline controller, signing plan and device guards. Never execute Android tools."""

import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flash_sagit as flash
import wsl2
import wsl_release as signing

COMMIT = "a" * 40


class WslTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name).resolve()
        self.release = self.work / "releases/baseline"
        self.release.mkdir(parents=True)
        record = dict(profile="baseline", tag=flash.TAGS["baseline"], commit=COMMIT, files={})
        for name in flash.release_files("baseline"):
            target = self.release / name
            target.write_bytes(b"sample")
            record["files"][name] = flash.digest(target)
        self.record = self.release / "release.json"
        self.record.write_text(json.dumps(record))
        self.hash = flash.digest(self.record)
        self.keys = self.work / "keys"
        self.keys.mkdir()
        (self.keys / "releasekey.x509.pem").write_bytes(b"sample")

    def test_resource_gate(self):
        def jobs(available, swap=24000000, disk=450, cpus=16):
            data = f"MemTotal: 24000000 kB\nSwapTotal: {swap} kB\nMemAvailable: {available} kB\n"
            return wsl2.resource_jobs(disk * 10**9, data, cpus)
        self.assertEqual(jobs(1000000), 1)
        self.assertEqual(jobs(10000000), 2)
        self.assertEqual(jobs(128000000), 8)
        self.assertEqual(jobs(128000000, cpus=4), 3)
        with self.assertRaises(ValueError):
            jobs(12000000, swap=0)
        with self.assertRaises(ValueError):
            jobs(12000000, disk=449)

    def test_host_and_path_guard(self):
        with patch.object(wsl2.platform, "system", return_value="Darwin"):
            with self.assertRaises(ValueError):
                wsl2.check_host()
        fake = {"ID": "ubuntu", "VERSION_ID": "22.04"}
        with patch.object(wsl2.platform, "system", return_value="Linux"), \
                patch.object(wsl2.platform, "machine", return_value="x86_64"), \
                patch.object(wsl2.platform, "release", return_value="6.6-microsoft-standard-WSL2"), \
                patch.object(wsl2.platform, "freedesktop_os_release", return_value=fake, create=True), \
                patch.object(wsl2.os, "geteuid", return_value=1000):
            wsl2.check_host()
            fake["VERSION_ID"] = "24.04"
            wsl2.check_host()
            fake["VERSION_ID"] = "20.04"
            with self.assertRaises(ValueError):
                wsl2.check_host()
        with patch.object(wsl2, "output", return_value="9p"):
            with self.assertRaises(ValueError):
                wsl2.ext4(self.work)
        with patch.object(wsl2, "output", return_value="ext4"):
            self.assertEqual(wsl2.ext4(self.work), self.work)
            with self.assertRaises(ValueError):
                wsl2.ext4(Path("/mnt/c/Android"))
            (self.work / "baseline").symlink_to(self.release)
            with patch.object(wsl2, "checkpoint", return_value=COMMIT), self.assertRaises(ValueError):
                wsl2.build("baseline", self.work, self.keys, 1, False)

    def test_no_adoption_and_no_tuned_sync(self):
        stage = self.work / "baseline"
        stage.mkdir()
        existing = stage / "other"
        existing.write_bytes(b"keep")
        with patch.object(wsl2, "output", return_value="ext4"), \
                patch.object(wsl2, "checkpoint", return_value=COMMIT), \
                patch.object(wsl2, "sync") as sync:
            with self.assertRaises(ValueError):
                wsl2.build("baseline", self.work, self.keys, 1, False)
            with self.assertRaisesRegex(ValueError, "缺少基线真机验收"):
                wsl2.build("tuned", self.work, self.keys, 1, False)
            sync.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"keep")
            self.assertFalse((self.work / "tuned").exists())

    @patch.object(wsl2, "checkpoint", return_value=COMMIT)
    def test_real_device_gate_and_file_binding(self, _):
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(ValueError):
            wsl2.confirm(self.work)
        marker = self.work / "baseline-confirmed.json"
        with patch.object(sys.stdin, "isatty", return_value=True):
            for answers in (["yes", "no"], ["yes"] * 4 + ["bad"]):
                with patch("builtins.input", side_effect=answers), self.assertRaises(ValueError):
                    wsl2.confirm(self.work)
                self.assertFalse(marker.exists())
            with patch("builtins.input", side_effect=["yes"] * 4 + [self.hash[:12]]):
                wsl2.confirm(self.work)
        wsl2.check_confirmation(self.work)
        (self.keys / "releasekey.x509.pem").write_bytes(b"different")
        with self.assertRaises(ValueError):
            wsl2.build("tuned", self.work, self.keys, 1, False)
        (self.release / "boot.img").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            wsl2.check_confirmation(self.work)

    def test_patch_sync_order_without_external_commands(self):
        tree = self.work / "source"
        (tree / ".repo").mkdir(parents=True)
        manifest = self.work / "sagit.xml"
        manifest.write_text("<manifest/>")
        with patch.object(wsl2, "run") as run, patch.object(wsl2, "check_gpu"), \
                patch.object(wsl2, "check_projects"):
            wsl2.sync(tree, manifest, self.work, 8)
            wsl2.sync(tree, manifest, self.work, 1)
            commands = [c.args[0] for c in run.call_args_list]
            self.assertEqual(commands[0], ["repo", "init", "-u", wsl2.ORIGIN, "-b", "seventeen", "--git-lfs"])
            self.assertEqual(commands[1], ["repo", "sync", "--current-branch", "--fail-fast", "-j4"])
            self.assertEqual(commands[2][-1], "--check")
            self.assertNotIn("--check", commands[3])
            self.assertEqual(commands[5][-1], "--reverse")
            self.assertEqual(commands[7][-1], "-j1")
        subprocess.run(["bash", "-n", "-c", wsl2.COMPILE], check=True)
        sequence = ["source build/envsetup.sh", "breakfast sagit", "m bootimage", "m pixelos",
                    "m target-files-package otatools"]
        positions = [wsl2.COMPILE.index(step) for step in sequence]
        self.assertEqual(positions, sorted(positions))

    def test_signing_plan_and_target_metadata(self):
        (self.work / "payload.avbpubkey").write_bytes((4096).to_bytes(4, "big"))
        with ZipFile(io.BytesIO(), "w") as tf:
            tf.writestr("META/apkcerts.txt", 'name="a.apk" certificate="private/a.x509.pem"\n'
                        'name="b.apk" certificate="PRESIGNED"\n')
            tf.writestr("META/apexkeys.txt", 'name="a.apex" public_key="payload.avbpubkey" '
                        'private_key="payload.pem" container_certificate="private/cart.x509.pem"\n'
                        'name="b.apex" container_certificate="PRESIGNED"\n')
            tf.writestr("OTA/android-info.txt", "require version-trustzone=" + signing.TZ +
                        "\nrequire version-firmware=9.5.16\n")
            tf.writestr("META/misc_info.txt", "allow_non_ab=true\n")
            tf.writestr("SYSTEM/etc/vintf/compatibility_matrix.5.xml", "fc")
            for image in signing.IMAGES:
                tf.writestr("IMAGES/" + image, b"")
            info = signing.check_target(tf)
            args, certs, payloads = signing.key_plan(tf, info, self.work, self.keys)
            self.assertEqual(list(payloads.values()), [4096])
            self.assertIn("releasekey", certs)
            self.assertIn("--extra_apex_payload_key", args)
            self.assertIn("-e", args)
            self.assertTrue(any(arg.startswith("private/a=") for arg in args))
            self.assertFalse(any("PRESIGNED" in arg or "b.apex" in arg for arg in args))
            tf.writestr("IMAGES/super.img", b"")
            with self.assertRaises(ValueError):
                signing.check_target(tf)
        with patch.object(signing.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                signing.ensure_key(self.keys, "releasekey", 2048, True)
            run.assert_not_called()

    def test_ota_matches_boot_and_requires_firmware(self):
        for boot in (b"sample", b"wrong"):
            with ZipFile(io.BytesIO(), "w") as ota:
                ota.writestr("META-INF/com/android/metadata",
                             "ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental=123")
                ota.writestr("META-INF/com/google/android/updater-script",
                             "xiaomi.verify_trustzone " + signing.TZ)
                ota.writestr("boot.img", boot)
                if boot == b"sample":
                    signing.check_ota(ota, self.release)
                else:
                    with self.assertRaises(ValueError):
                        signing.check_ota(ota, self.release)

    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_fastboot_is_read_only_until_confirmed(self, _, run):
        with patch.object(flash, "read", return_value="product: other"), self.assertRaises(ValueError):
            flash.operate("boot", "123", self.release, "baseline")
        with patch.object(flash, "read", return_value="product: sagit\nFinished. Total time: 0.001s"):
            flash.operate("check", "123", None, None)
            with patch("builtins.input", return_value="no"), self.assertRaises(ValueError):
                flash.operate("boot", "123", self.release, "baseline")
            run.assert_not_called()
            with patch("builtins.input", return_value=self.hash[:12]):
                flash.operate("boot", "123", self.release, "baseline")
        run.assert_called_once_with(["fastboot", "-s", "123", "boot", self.release / "boot.img"], check=True)

    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_sideload_requires_recovery_backup_and_same_device(self, _, run):
        for answers, state in [(["no"], "sideload"), (["yes", "no"], "sideload"),
                               (["yes", "yes", self.hash[:12], ""], "device")]:
            with patch.object(flash, "read", side_effect=["recovery", "sagit", "recovery", state]), \
                    patch("builtins.input", side_effect=answers), self.assertRaises(ValueError):
                flash.operate("sideload", "123", self.release, "baseline")
            run.assert_not_called()
        with patch.object(flash, "read", side_effect=["recovery", "sagit", "recovery", "sideload"]) as read, \
                patch("builtins.input", side_effect=["yes", "yes", self.hash[:12], ""]):
            flash.operate("sideload", "123", self.release, "baseline")
            self.assertEqual(read.call_args, call("adb", "-s", "123", "get-state"))
        run.assert_called_once_with(["adb", "-s", "123", "sideload",
                                     self.release / flash.ota_name("baseline")], check=True)


if __name__ == "__main__":
    unittest.main()
