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
CONTROLLER = "b" * 40
FCM = ('<compatibility-matrix type="framework" version="1.0" level="5">'
       '<kernel version="4.4.302"><config><key>CONFIG_ARM64</key>'
       '<value type="tristate">y</value></config></kernel></compatibility-matrix>')


def write_target(tf, **overrides):
    entries = {"OTA/android-info.txt": f"require version-trustzone={signing.TZ}\nrequire version-firmware=9.5.16\n",
               "META/misc_info.txt": "allow_non_ab=true\nvintf_enforce=true\n",
               "META/kernel_configs.txt": "# generated\nCONFIG_ARM64=y\n",
               "META/kernel_version.txt": "4.4.302-perf+\n", signing.FCM: FCM}
    for name, value in {**entries, **overrides}.items():
        if value is not None:
            tf.writestr(name, value)
    for image in signing.IMAGES:
        tf.writestr("IMAGES/" + image, b"")


class WslTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        current = patch.object(wsl2.fixes, "committed", return_value=(CONTROLLER, ()))
        self.fixes = current.start()
        self.addCleanup(current.stop)
        self.work = Path(tmp.name).resolve()
        self.release = self.work / "releases/baseline"
        self.release.mkdir(parents=True)
        record = dict(profile="baseline", tag=flash.TAGS["baseline"], commit=COMMIT,
                      controller_commit=CONTROLLER, files={},
                      phase5={"series_sha256": wsl2.fixes.fingerprint(()), "applied": []})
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
            with self.assertRaisesRegex(ValueError, "缺少基线真机验收"):
                wsl2.build("tuned", self.work, self.keys, 1, False, depth=1)
            with self.assertRaisesRegex(ValueError, "缺少基线真机验收"):
                wsl2.build("tuned", self.work, self.keys, 1, False, resume=True)
            with self.assertRaisesRegex(ValueError, "--resume"):
                wsl2.build("baseline", self.work, self.keys, 1, False, resume=True)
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
        self.fixes.return_value = (CONTROLLER, (wsl2.fixes.Fix("device/sagit", COMMIT, "new.patch", b"new"),))
        with self.assertRaisesRegex(ValueError, "兼容补丁已变更"):
            wsl2.build("tuned", self.work, self.keys, 1, False)
        self.fixes.return_value = (CONTROLLER, ())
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
                patch.object(wsl2, "check_projects"), patch.object(wsl2, "check_gms_lfs"):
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

    def test_shallow_retry_checks_revisions_and_lfs_before_patching(self):
        tree = self.work / "source"
        (tree / ".repo").mkdir(parents=True)
        manifest = self.work / "sagit.xml"
        manifest.write_text("<manifest/>")
        with patch.object(wsl2, "run") as run, patch.object(wsl2, "check_gpu") as gpu, \
                patch.object(wsl2, "check_projects") as revisions, \
                patch.object(wsl2, "check_gms_lfs") as lfs:
            run.side_effect = [None, subprocess.CalledProcessError(1, "network")]
            with self.assertRaises(subprocess.CalledProcessError):
                wsl2.sync(tree, manifest, self.work, 8, 1)
            revisions.assert_not_called()
            run.side_effect = None
            lfs.side_effect = ValueError("LFS pointer")
            with self.assertRaisesRegex(ValueError, "LFS pointer"):
                wsl2.sync(tree, manifest, self.work, 8, 1)
            revisions.assert_called_once_with(tree, manifest)
            gpu.assert_not_called()
            self.assertFalse((self.work / "synced").exists())
            lfs.side_effect = None
            wsl2.sync(tree, manifest, self.work, 8, 1)
            self.assertEqual(lfs.call_count, 2)
            self.assertEqual(revisions.call_count, 2)
            self.assertEqual(run.call_args_list[:6], [
                call(["repo", "init", "-u", wsl2.ORIGIN, "-b", "seventeen", "--git-lfs",
                      "--depth=1", "--no-clone-bundle"], tree),
                call(["repo", "sync", "--current-branch", "--fail-fast", "-j4", "--no-tags",
                      "--no-clone-bundle", "--optimized-fetch", "--retry-fetches=4"], tree),
            ] * 3)
            self.assertEqual(run.call_args_list[6].args[0][-1], "--check")

    def test_lfs_filters_and_materialized_files(self):
        for process, required in [("git-lfs filter-process --skip", "true"),
                                  ("git-lfs filter-process", "false"), ("", "true")]:
            with patch.object(wsl2, "output", side_effect=[process, required]), self.assertRaises(ValueError):
                wsl2.check_lfs_filters(self.work)
        with patch.object(wsl2, "output", side_effect=subprocess.CalledProcessError(1, "git")), \
                self.assertRaisesRegex(ValueError, "git lfs install"):
            wsl2.check_lfs_filters(self.work)
        with patch.object(wsl2, "output", side_effect=["/usr/bin/git-lfs filter-process", "true"]):
            wsl2.check_lfs_filters(self.work)
        gms = self.work / "vendor/pixel/gms"
        gms.mkdir(parents=True)
        apk = gms / "Play services.apk"
        apk.write_bytes(b"fake APK")
        oid = flash.digest(apk)
        materialized = f"{oid} * {apk.name}"
        with patch.object(wsl2, "output", return_value=materialized):
            wsl2.check_gms_lfs(self.work)
            apk.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                wsl2.check_gms_lfs(self.work)
        for listing in ["", f"{oid} - {apk.name}", f"{oid} * missing"]:
            with patch.object(wsl2, "output", return_value=listing), self.assertRaises(ValueError):
                wsl2.check_gms_lfs(self.work)

    def test_explicit_tags_and_older_pin_survive_shallow_git_fetch(self):
        # Local file transport only. Emulate repo's explicit tag and SHA refspecs.
        def git(path, *args):
            return subprocess.check_output([
                "git", "-c", "user.email=test@example.invalid", "-c", "user.name=Test",
                "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false",
                "-c", "core.hooksPath=/dev/null", "-C", path, *args], text=True).strip()

        remote = self.work / "upstream"
        remote.mkdir()
        git(remote, "init", "-q", "-b", "seventeen")
        for version in ("old", "pinned", "new"):
            (remote / "source").write_text(version)
            git(remote, "add", "source")
            git(remote, "commit", "-qm", version)
            if version == "pinned":
                pin = git(remote, "rev-parse", "HEAD")
                for tag in ("android-17.0.0_r1", flash.TAGS["baseline"]):
                    git(remote, "tag", "-a", tag, "-m", "immutable")
        manifest = self.work / "sagit.xml"
        entries = []
        for name, ref in [("device", "refs/tags/" + flash.TAGS["baseline"]),
                          ("aosp", "refs/tags/android-17.0.0_r1"), ("pinned", pin)]:
            path = self.work / name
            path.mkdir()
            git(path, "init", "-q")
            spec = [ref, "refs/heads/seventeen"] if ref == pin else [f"+{ref}:{ref}"]
            git(path, "fetch", "-q", "--depth=1", "--no-tags", remote.as_uri(), *spec)
            git(path, "checkout", "--quiet", "--detach", ref)
            self.assertEqual(git(path, "rev-list", "--count", "HEAD"), "1")
            self.assertEqual((path / "source").read_text(), "pinned")
            entries.append(f'<project path="{name}" revision="{ref}"/>')
        manifest.write_text("<manifest>" + "".join(entries) + "</manifest>")
        wsl2.check_projects(self.work, manifest)
        git(self.work / "pinned", "checkout", "--quiet", "--detach", git(remote, "rev-parse", "HEAD"))
        with self.assertRaisesRegex(ValueError, "提交不符"):
            wsl2.check_projects(self.work, manifest)

    def test_signing_plan_and_target_metadata(self):
        (self.work / "payload.avbpubkey").write_bytes((4096).to_bytes(4, "big"))
        with ZipFile(io.BytesIO(), "w") as tf:
            tf.writestr("META/apkcerts.txt", 'name="a.apk" certificate="private/a.x509.pem"\n'
                        'name="b.apk" certificate="PRESIGNED"\n')
            tf.writestr("META/apexkeys.txt", 'name="a.apex" public_key="payload.avbpubkey" '
                        'private_key="payload.pem" container_certificate="private/cart.x509.pem"\n'
                        'name="b.apex" container_certificate="PRESIGNED"\n')
            write_target(tf)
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

    def test_kernel_metadata_cannot_silently_skip_vintf(self):
        for version in ("4.4.302", "4.4.302+", "4.4.302-perf-gabcdef-dirty"):
            with ZipFile(io.BytesIO(), "w") as tf:
                write_target(tf, **{"META/kernel_version.txt": version})
                signing.check_target(tf)
        for name, value in [
            ("META/misc_info.txt", "allow_non_ab=true\n"),
            ("META/misc_info.txt", "allow_non_ab=true\nvintf_enforce=false\n"),
            ("META/kernel_configs.txt", None), ("META/kernel_configs.txt", "\n"),
            ("META/kernel_configs.txt", "# placeholder\n"),
            ("META/kernel_version.txt", None), ("META/kernel_version.txt", "  "),
            ("META/kernel_version.txt", "4.4.3021"), ("META/kernel_version.txt", "4.4.301-perf+"),
            (signing.FCM, None), (signing.FCM, FCM.replace("4.4.302", "4.4.0")),
            (signing.FCM, FCM.replace('level="5"', 'level="6"')),
            (signing.FCM, FCM.replace("<key>", "<k>").replace("</key>", "</k>")),
        ]:
            with self.subTest(name=name, value=value), ZipFile(io.BytesIO(), "w") as tf:
                write_target(tf, **{name: value})
                with self.assertRaises(ValueError):
                    signing.check_target(tf)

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

    @patch.object(signing, "verify_signature")
    @patch.object(signing, "key_plan", return_value=([], set(), {}))
    @patch.object(signing.subprocess, "run")
    def test_signed_target_is_rechecked_and_control_commit_is_recorded(self, run, _plan, _verify):
        product = self.work / "product"
        source = product / "obj/PACKAGING/target_files_intermediates/lineage_sagit-target_files.zip"
        source.parent.mkdir(parents=True)
        (product / "boot.img").touch()
        self.keys.chmod(0o700)
        with ZipFile(source, "w") as tf:
            write_target(tf)
        public = io.BytesIO()
        with ZipFile(public, "w") as certs:
            certs.writestr("releasekey.x509.pem", b"sample")
        report = {"series_sha256": wsl2.fixes.fingerprint(()), "applied": []}
        for valid in (False, True):
            result = self.work / str(valid) / "release"
            result.mkdir(parents=True)
            (result / "manifest.xml").touch()
            with ZipFile(result.parent / "signed-target_files.zip", "w") as tf:
                write_target(tf, **{"META/kernel_version.txt": "4.4.302-perf+" if valid else ""})
                tf.writestr("SYSTEM/build.prop", "ro.build.tags=release-keys")
                tf.writestr("SYSTEM/etc/security/otacerts.zip", public.getvalue())
            with ZipFile(result / flash.ota_name("baseline"), "w") as ota:
                ota.writestr("META-INF/com/android/metadata",
                             "ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental=123")
                ota.writestr("META-INF/com/google/android/updater-script", "xiaomi.verify_trustzone " + signing.TZ)
                ota.writestr("boot.img", b"")
            args = (self.work, product, self.keys, result, self.work, "baseline",
                    COMMIT, False, CONTROLLER, report)
            if not valid:
                with self.assertRaisesRegex(ValueError, "Linux"):
                    signing.sign_release(*args)
                self.assertFalse((result / "release.json").exists())
                self.assertFalse(any("ota_from_target_files" in str(c.args[0][0]) for c in run.call_args_list))
                continue
            signing.sign_release(*args)
            record = json.loads((result / "release.json").read_text())
            self.assertEqual(record["commit"], COMMIT)
            self.assertEqual(record["controller_commit"], CONTROLLER)
            self.assertEqual(record["phase5"], report)
            self.assertEqual(flash.check_release(result, "baseline", COMMIT),
                             flash.digest(result / "release.json"))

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
