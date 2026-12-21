"""Offline controller, signing plan and device guards. Never execute Android tools."""

import gzip
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flash_sagit as flash
import phase5_fixes as fixes
import wsl2
import wsl_release as signing

COMMIT = "a" * 40
CONTROLLER = "b" * 40
ADB_RECOVERY = "123    recovery product:lineage_sagit model:MI_6 device:sagit transport_id:7"
ADB_SIDELOAD = "123    sideload product:lineage_sagit model:MI_6 device:sagit transport_id:8"
SESSION = [ADB_RECOVERY, "recovery", "sagit", "lineage_sagit"]
RUNTIME = ["Enforcing", "1", "running", "running", "true"]
PREFLIGHT = SESSION + ["unknown", "f2fs", "running", "1797390972"]
FCM = ('<compatibility-matrix type="framework" version="1.0" level="5">'
       '<kernel version="4.4.302"><config><key>CONFIG_ARM64</key>'
       '<value type="tristate">y</value></config></kernel></compatibility-matrix>')


def git(path, *args):
    return subprocess.check_output([
        "git", "-c", "user.email=test@example.invalid", "-c", "user.name=Test",
        "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false",
        "-c", "core.hooksPath=/dev/null", "-C", path, *args], text=True).strip()


def pad(data, alignment):
    return data + bytes(-len(data) % alignment)


def ramdisk(with_console=True):
    def entry(name, mode, data=b""):
        fields = (1, mode, 0, 0, 1, 0, len(data), 0, 0, 5, 1, len(name) + 1, 0)
        header = b"070701" + b"".join(b"%08x" % field for field in fields)
        return pad(header + name + b"\0", 4) + pad(data, 4)

    files = entry(b"init", 0o100755, b"test init" * 512)
    if with_console:
        files += entry(b"dev/console", 0o020600)
    return pad(files + entry(b"TRAILER!!!", 0), 256)


def boot_image(kernel=b"K" * 4095 + b"DTB", compressed=None):
    if compressed is None:
        compressed = gzip.compress(ramdisk(), compresslevel=1, mtime=0)
    header = struct.pack("<8s10I", b"ANDROID!", len(kernel), 0x8000, len(compressed),
                         0x1000000, 0, 0, 0x100, 4096, 0, 0)
    return pad(header, 4096) + pad(kernel, 4096) + pad(compressed, 4096)


def write_target(tf, boot=b"", **overrides):
    entries = {"OTA/android-info.txt": f"require version-trustzone={signing.TZ}\nrequire version-firmware=9.5.16\n",
               "META/misc_info.txt": "allow_non_ab=true\nvintf_enforce=true\n",
               "META/kernel_configs.txt": "# generated\nCONFIG_ARM64=y\n",
               "META/kernel_version.txt": "4.4.302-perf+\n", signing.FCM: FCM}
    for name, value in {**entries, **overrides}.items():
        if value is not None:
            tf.writestr(name, value)
    for image in signing.IMAGES:
        tf.writestr("IMAGES/" + image, boot if image == "boot.img" else b"")


def recovery_certs(cert=b"sample", duplicate=False):
    archive = io.BytesIO()
    with ZipFile(archive, "w") as ota:
        ota.writestr("vendor/lineage/build/target/product/security/lineage.x509.pem", b"other")
        if cert is not None:
            ota.writestr("home/sagit/.sagit-release-keys/releasekey.x509.pem", cert)
        if duplicate:
            ota.writestr("other/releasekey.x509.pem", b"sample")
    return archive.getvalue()


class TunedLayer(unittest.TestCase):
    """Exercise the real controller commit and per-project Git indexes offline."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.control, self.tree = root / "control", root / "stage/source"
        self.app = self.tree / "Settings"
        for path in (self.control, self.app):
            path.mkdir(parents=True)
            git(path, "init", "-q", "-b", "seventeen")
        self.common = self.control / fixes.DIRECTORY
        self.tuned = self.control / fixes.TUNED_DIRECTORY
        self.originals = root / "snapshot/patches"
        self.scripts = root / "snapshot/scripts"
        original = self.originals / "phase1-bpf-4.4"
        original.mkdir(parents=True)
        self.common.mkdir(parents=True)
        for version in ("upstream", "checkpoint", "common", "tuned"):
            (self.app / "feature").write_text(version + "\n")
            git(self.app, "add", "feature")
            git(self.app, "commit", "-qm", version)
        self.head = git(self.app, "rev-parse", "HEAD~3")
        for directory, name, ref in ((original, "base", "HEAD~2"), (self.common, "common", "HEAD~1")):
            patch_file = name + ".patch"
            base = "" if directory == original else self.head + " "
            (directory / "series").write_text(f"Settings {base}{patch_file}\n")
            args = ["--base=" + self.head] if directory == original else []
            (directory / patch_file).write_text(git(self.app, "format-patch", "--stdout", "-1", *args, ref) + "\n")
        self.patch = git(self.app, "format-patch", "--stdout", "-1") + "\n"
        git(self.app, "checkout", "-q", "--detach", self.head)
        git(self.app, "apply", "--index", original / "base.patch")
        self.commit()

    def commit(self):
        git(self.control, "add", "patches")
        git(self.control, "commit", "-qm", "patches")

    def write_tuned(self, name="extra.patch", base=None, content=None):
        self.tuned.mkdir(exist_ok=True)
        (self.tuned / "series").write_text(f"Settings {base or self.head} {name}\n")
        (self.tuned / name).write_text(content or self.patch)

    def test_committed_overlay_and_baseline_fingerprint(self):
        old, common = fixes.committed(self.control)
        self.assertEqual(fixes.committed(self.control, "tuned"), (old, common))
        legacy = [dict(project="Settings", base=self.head, patch="common.patch", sha256=fixes.sha(common[0].data))]
        expected = fixes.sha(json.dumps(legacy, sort_keys=True).encode())
        self.write_tuned()
        for staged in (False, True):
            if staged:
                git(self.control, "add", "patches")
            with self.assertRaisesRegex(ValueError, "未提交"):
                fixes.committed(self.control, "tuned")
            self.assertEqual(fixes.committed(self.control), (old, common))
        self.commit()
        controller, combined = fixes.committed(self.control, "tuned")
        self.assertNotEqual(old, controller)
        self.assertEqual(fixes.committed(self.control), (controller, common))
        self.assertEqual(fixes.fingerprint(common), expected)
        self.assertEqual(combined[:-1], common)
        self.assertNotEqual(fixes.fingerprint(combined), expected)
        with patch.object(wsl2, "CONTROL", self.control):
            preview = fixes.reconcile(self.tree, self.originals, combined, check=True)
            with self.assertRaisesRegex(ValueError, "尚未完整应用"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, preview, profile="tuned")
            for _ in range(2):
                report = fixes.reconcile(self.tree, self.originals, combined)
                self.assertEqual(report, preview)
                self.assertEqual(git(self.app, "show", ":feature"), "tuned")
            self.assertEqual(report["applied"][-1]["layer"], "phase5-tuned")
            wsl2.verify_inputs(self.tree, self.scripts, controller, report, profile="tuned")
            with self.assertRaises(ValueError):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report)
            (self.tuned / "extra.patch").write_text(self.patch + "\n")
            with self.assertRaisesRegex(ValueError, "未提交"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report, profile="tuned")
            self.assertEqual(fixes.fingerprint(fixes.committed(self.control)[1]), expected)
            self.commit()
            with self.assertRaisesRegex(ValueError, "控制仓提交"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report, profile="tuned")
        fixes.reconcile(self.tree, self.originals, (), reverse=True)
        self.assertEqual(git(self.app, "show", ":feature"), "checkpoint")

    def test_each_layer_requires_its_own_matching_base_and_distinct_patch(self):
        self.write_tuned(base="0" * 40)
        self.commit()
        with self.assertRaisesRegex(ValueError, "phase5-tuned.*不支持当前基底"):
            fixes.reconcile(self.tree, self.originals, fixes.committed(self.control, "tuned")[1])
        self.assertEqual(git(self.app, "show", ":feature"), "checkpoint")
        self.write_tuned(content=(self.common / "common.patch").read_text())
        self.commit()
        with self.assertRaisesRegex(ValueError, "重复"):
            fixes.committed(self.control, "tuned")
        (self.tuned / "extra.patch").unlink()
        self.write_tuned(name="common.patch")
        self.commit()
        with self.assertRaisesRegex(ValueError, "重复"):
            fixes.committed(self.control, "tuned")
        self.assertEqual(len(fixes.committed(self.control)[1]), 1)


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
                      metadata={"post-build-incremental": "1797390972"},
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

    def test_resume_budget_is_bounded_and_checkpoint_specific(self):
        stage = self.work / "tuned"
        out = stage / "source/out"
        out.mkdir(parents=True)
        for key in ("synced", "source-state.json", wsl2.fixes.STATE):
            (stage / key).touch()
        (stage / "checkpoint").write_text(COMMIT)
        gb = wsl2.GB
        with patch.object(wsl2.shutil, "disk_usage") as space, \
                patch.object(wsl2, "ext4", side_effect=Path.resolve), \
                patch.object(wsl2, "checkpoint", return_value=COMMIT), \
                patch.object(wsl2, "output", return_value=f"{142 * gb}\tout") as du:
            space.return_value.free = 352 * gb
            self.assertEqual(wsl2.disk_budget(self.work, "tuned", False), 352 * gb)
            du.assert_not_called()
            self.assertEqual(wsl2.disk_budget(self.work, "tuned", True), 494 * gb)
            du.assert_called_once_with("du", "-s", "-x", "-B1", "--", str(out))
            du.return_value = f"{230 * gb}\tout"
            space.return_value.free = 299 * gb
            self.assertLess(wsl2.disk_budget(self.work, "tuned", True), 450 * gb)
            with self.assertRaises(ValueError):
                wsl2.disk_budget(self.work, "baseline", True)
            (stage / "checkpoint").write_text("other")
            with self.assertRaisesRegex(ValueError, "检查点"):
                wsl2.disk_budget(self.work, "tuned", True)
            (stage / "checkpoint").write_text(COMMIT)
            out.rmdir()
            out.symlink_to(self.work)
            with self.assertRaisesRegex(ValueError, "输出"):
                wsl2.disk_budget(self.work, "tuned", True)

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

    @patch.object(wsl2, "checkpoint", return_value=COMMIT)
    def test_tuned_build_rechecks_common_approval_and_combined_series_before_signing(self, _):
        extra = (fixes.Fix("Settings", COMMIT, "extra.patch", b"tuned", fixes.TUNED_DIRECTORY.name),)
        self.fixes.side_effect = lambda control, profile="baseline": (CONTROLLER, extra if profile == "tuned" else ())
        report = {"series_sha256": fixes.fingerprint(extra), "applied": fixes.describe(extra)}
        approval = self.work / "baseline-confirmed.json"

        def confirm():
            with patch.object(sys.stdin, "isatty", return_value=True), \
                    patch("builtins.input", side_effect=["yes"] * 4 + [self.hash[:12]]):
                wsl2.confirm(self.work)

        def invalidate(args, *unused, **kwargs):
            if args[0] == "bash":
                approval.unlink()

        def publish(*args):
            (args[3] / "release.json").write_text("{}")

        with patch.object(wsl2, "ext4", side_effect=lambda path: path), patch.object(wsl2, "snapshot"), \
                patch.object(wsl2, "sync") as sync, patch.object(wsl2, "run", side_effect=invalidate) as run, \
                patch.object(fixes, "audit") as audit, patch.object(fixes, "reconcile", return_value=report) as apply, \
                patch.object(wsl2, "sign_release", side_effect=publish) as sign:
            with self.assertRaisesRegex(ValueError, "缺少基线真机验收"):
                wsl2.build("tuned", self.work, self.keys, 1, False)
            sync.assert_not_called()
            confirm()
            with self.assertRaisesRegex(ValueError, "缺少基线真机验收"):
                wsl2.build("tuned", self.work, self.keys, 1, False)
            sign.assert_not_called()
            # Both mock builds can finish in the same timestamp second.
            next((self.work / "tuned").glob("build-*.log")).rename(self.work / "rejected.log")
            confirm()
            run.side_effect = None
            wsl2.build("tuned", self.work, self.keys, 1, False)
            self.assertEqual(audit.call_args.args[3], extra)
            self.assertEqual([step.args[2] for step in apply.call_args_list], [extra] * 3)
            self.assertEqual(apply.call_args.kwargs, {"verify": True})
            self.assertEqual(sign.call_args.args[-2:], (CONTROLLER, report))
            self.assertEqual(wsl2.check_confirmation(self.work), self.hash)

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

    def test_boot_v0_rejects_wrong_layout_and_truncation(self):
        image = boot_image()
        self.assertEqual(signing.boot_payloads(image), (b"K" * 4095 + b"DTB", ramdisk()))
        for offset, value in ((0, 0), (8, 0), (8, 0xffffffff), (16, 0), (16, 0xffffffff),
                              (24, 1), (36, 2048), (40, 1), (40, 4)):
            changed = bytearray(image)
            struct.pack_into("<I", changed, offset, value)
            with self.subTest(offset=offset, value=value), self.assertRaises(ValueError):
                signing.boot_payloads(changed)
        for invalid in (image[:42], image[:-1], image[:-4096], image + bytes(4096),
                        image[:4095] + b"!" + image[4096:],
                        image[:-1] + b"!", image[:8195] + b"!" + image[8196:]):
            with self.subTest(size=len(invalid)), self.assertRaises(ValueError):
                signing.boot_payloads(invalid)
        with ZipFile(io.BytesIO(), "w") as tf, patch.dict(signing.LIMITS, boot=len(image) - 1):
            write_target(tf, image)
            with self.assertRaisesRegex(ValueError, "超出分区"):
                signing.check_target(tf)

    def test_boot_v0_rejects_corrupt_gzip_and_incomplete_cpio(self):
        raw = ramdisk()
        compressed = gzip.compress(raw)
        for invalid in (raw, compressed[:-1], compressed + compressed,
                        compressed[:-8] + b"bad!" + compressed[-4:],
                        gzip.compress(b"bad" + raw[3:]), gzip.compress(raw[:512]),
                        gzip.compress(raw[:raw.index(b"TRAILER!!!")])):
            with self.subTest(size=len(invalid)), self.assertRaisesRegex(ValueError, "ramdisk"):
                signing.boot_payloads(boot_image(compressed=invalid))
        with patch.dict(signing.LIMITS, boot=16384), self.assertRaisesRegex(ValueError, "超限"):
            signing.boot_payloads(boot_image(compressed=gzip.compress(raw + bytes(16384))))

    def test_ota_matches_boot_and_requires_firmware(self):
        original = boot_image()
        (self.release / "boot.img").write_bytes(original)
        for boot in (original, boot_image(compressed=gzip.compress(ramdisk())), b"wrong"):
            with ZipFile(io.BytesIO(), "w") as ota:
                ota.writestr("META-INF/com/android/metadata",
                             "ota-type=BLOCK\npre-device=sagit\npost-build=x\n"
                             "post-build-incremental=1797776073\npost-timestamp=1797776073")
                ota.writestr("META-INF/com/google/android/updater-script",
                             "xiaomi.verify_trustzone " + signing.TZ)
                ota.writestr("boot.img", boot)
                if boot == original:
                    signing.check_ota(ota, self.release, now=1797776073)
                else:
                    with self.assertRaises(ValueError):
                        signing.check_ota(ota, self.release, now=1797776073)

    def test_check_ota_enforces_timestamp_format_match_and_future_skew(self):
        original = boot_image()
        (self.release / "boot.img").write_bytes(original)
        base_now = 1797776073

        def make_ota(meta_text):
            buf = io.BytesIO()
            with ZipFile(buf, "w") as ota:
                ota.writestr("META-INF/com/android/metadata", meta_text)
                ota.writestr("META-INF/com/google/android/updater-script",
                             "xiaomi.verify_trustzone " + signing.TZ)
                ota.writestr("boot.img", original)
            buf.seek(0)
            return ZipFile(buf)

        # Boundary: now + 300 passes, now + 301 fails closed.
        ok_ts = base_now + signing.MAX_FUTURE_SKEW_SECONDS
        with make_ota(f"ota-type=BLOCK\npre-device=sagit\npost-build=x\n"
                      f"post-build-incremental={ok_ts}\npost-timestamp={ok_ts}") as ota:
            signing.check_ota(ota, self.release, now=base_now)

        bad_ts = ok_ts + 1
        for label, meta_text, err in (
            ("missing", "ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental=1797776073", "时间戳"),
            ("malformed", "ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental=123\npost-timestamp=123", "时间戳"),
            ("mismatch", "ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental=1797776073\npost-timestamp=1797776074", "时间戳"),
            ("future_skew", f"ota-type=BLOCK\npre-device=sagit\npost-build=x\npost-build-incremental={bad_ts}\npost-timestamp={bad_ts}", "超前"),
        ):
            with self.subTest(case=label), make_ota(meta_text) as ota:
                with self.assertRaisesRegex(ValueError, err):
                    signing.check_ota(ota, self.release, now=base_now)

    @patch.object(signing, "verify_signature")
    @patch.object(signing, "key_plan", return_value=([], set(), {}))
    @patch.object(signing.subprocess, "run")
    def test_signed_target_is_rechecked_and_control_commit_is_recorded(self, run, _plan, _verify):
        product = self.work / "product"
        source = product / "obj/PACKAGING/target_files_intermediates/lineage_sagit-target_files.zip"
        source.parent.mkdir(parents=True)
        original = boot_image()
        repacked = boot_image(compressed=gzip.compress(ramdisk(), compresslevel=9, mtime=0))
        self.assertNotEqual(original, repacked)
        self.keys.chmod(0o700)
        with ZipFile(source, "w") as tf:
            write_target(tf, original)
        public = io.BytesIO()
        with ZipFile(public, "w") as certs:
            certs.writestr("releasekey.x509.pem", b"sample")
        report = {"series_sha256": wsl2.fixes.fingerprint(()), "applied": []}
        for case, boot, error in (
            ("unsigned", repacked, "target-files 中的 boot.img"),
            ("metadata", repacked, "Linux"),
            ("dtb", boot_image(kernel=b"K" * 4095 + b"DTC"), "Image.gz-dtb"),
            ("node", boot_image(compressed=gzip.compress(ramdisk(False))), "ramdisk cpio"),
            ("truncated", repacked[:-1], "截断"),
            ("recompressed", repacked, None),
        ):
            result = self.work / case / "release"
            result.mkdir(parents=True)
            (result / "manifest.xml").touch()
            (product / "boot.img").write_bytes(repacked if case == "unsigned" else original)
            with ZipFile(result.parent / "signed-target_files.zip", "w") as tf:
                write_target(tf, boot, **{"META/kernel_version.txt": "" if case == "metadata" else "4.4.302-perf+"})
                tf.writestr("SYSTEM/build.prop", "ro.build.tags=release-keys")
                tf.writestr("SYSTEM/etc/security/otacerts.zip", public.getvalue())
            with ZipFile(result / flash.ota_name("baseline"), "w") as ota:
                ota.writestr("META-INF/com/android/metadata",
                             "ota-type=BLOCK\npre-device=sagit\npost-build=x\n"
                             "post-build-incremental=1797776073\npost-timestamp=1797776073")
                ota.writestr("META-INF/com/google/android/updater-script", "xiaomi.verify_trustzone " + signing.TZ)
                ota.writestr("boot.img", boot)
            args = (self.work, product, self.keys, result, self.work, "baseline",
                    COMMIT, False, CONTROLLER, report)
            if error:
                with self.subTest(case=case), self.assertRaisesRegex(ValueError, error):
                    signing.sign_release(*args)
                self.assertFalse((result / "release.json").exists())
                self.assertFalse((result / "boot.img").exists())
                self.assertFalse(any("ota_from_target_files" in str(c.args[0][0]) for c in run.call_args_list))
                continue
            signing.sign_release(*args)
            self.assertEqual((result / "boot.img").read_bytes(), repacked)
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

    @patch.object(flash.time, "sleep")
    @patch.object(flash.subprocess, "check_output", return_value=recovery_certs())
    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_sideload_requires_recovery_backup_and_same_device(self, _, run, cert, sleep):
        listing = ADB_RECOVERY.replace("recovery", "device").replace(" product:", " usb:1-3 product:")
        target = ADB_SIDELOAD.replace(" product:", " usb:1-3 product:")
        checks = [listing, "device", "sagit", "lineage_sagit", "recovery", "f2fs", "running", "1797390972"]
        initial = checks + RUNTIME * 4 + checks + RUNTIME
        for answers, state in [(["no"], "sideload"), (["yes", "no"], "sideload"),
                               (["yes", "yes", self.hash[:12]], "device")]:
            replies = initial + [target, state]
            with patch.object(flash, "read", side_effect=replies), \
                    patch("builtins.input", side_effect=answers), self.assertRaises(ValueError):
                flash.operate("sideload", "123", self.release, "baseline")
            run.assert_not_called()
        sleep.reset_mock()
        cert.reset_mock()
        replies = initial + [listing, "List of devices attached", "123 offline transport_id:8",
                             target, "sideload", target]
        with patch.object(flash, "read", side_effect=replies) as read, \
                patch("builtins.input", side_effect=["yes", "yes", self.hash[:12]]):
            flash.operate("sideload", "123", self.release, "baseline")
            self.assertEqual(read.call_args_list[-2], call("adb", "-t", "8", "get-state"))
        self.assertEqual(cert.call_count, 2)
        self.assertEqual(sleep.call_args_list, [call(2)] * 3 + [call(1)] * 3)
        run.assert_called_once_with(["adb", "-t", "8", "sideload",
                                     self.release / flash.ota_name("baseline")], check=True)

    @patch.object(flash.subprocess, "run")
    @patch.object(flash, "read")
    @patch("builtins.input")
    def test_faulty_releases_blocked_before_any_sideload_path(self, confirm, read, run):
        for identity in ("a2382e4da0ea3eea3172b24970976e8ae07089725fc5b3819e12a94d570d4857",
                         "1b01b1a91c79d3ae07de5bf204ea5250e40be1ac7e26558da3ad7d7b809b4a48",
                         "718ff4a5dd6e31270b672d45395784eaf29f88d8ba2db776ee1068b4866dad40",
                         "958214051208c84acde93f3647b69420d9909febb8dbdfc23fa2173a00d4f47e",
                         "6009bfbc1be3c04de79010a43884661b25f21abdf4198e88ba70b2a60461a626",
                         "e877805f17f1c24bc6c594492831e9a14709ded5cbaca72a15ba47d733fca5f3"):
            with patch.object(flash, "verified_release", return_value=(identity, {})), \
                    self.assertRaisesRegex(ValueError, "禁止安装 " + identity):
                flash.operate("sideload", "123", self.release, "baseline")
        # Test raw-byte hashing with an actual fixture, including its whitespace.
        self.record.write_bytes(self.record.read_bytes() + b"\n")
        identity = flash.digest(self.record)
        with patch.object(flash, "BLOCKED_SIDELOAD", {identity}):
            self.assertEqual(flash.check_release(self.release, "baseline"), identity)
            with self.assertRaisesRegex(ValueError, "禁止安装 " + identity):
                flash.operate("sideload", "123", self.release, "baseline")
            read.assert_not_called()
            read.return_value = "product: sagit"
            flash.operate("check", "123", None, None)
        confirm.assert_not_called()
        run.assert_not_called()

    @patch.object(flash.subprocess, "run")
    @patch.object(flash, "read", return_value="product: sagit")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_retired_release_remains_available_for_confirmed_temporary_boot(self, _, _read, run):
        with patch.object(flash, "BLOCKED_SIDELOAD", {self.hash}):
            for action in ("boot", "recovery"):
                run.reset_mock()
                with patch("builtins.input", return_value="no"), self.assertRaisesRegex(ValueError, "未确认产物"):
                    flash.operate(action, "123", self.release, "baseline")
                run.assert_not_called()
                with patch("builtins.input", return_value=self.hash[:12]):
                    flash.operate(action, "123", self.release, "baseline")
                run.assert_called_once_with(["fastboot", "-s", "123", "boot", self.release / f"{action}.img"],
                                            check=True)

    @patch.object(flash.time, "sleep")
    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_unknown_bootmode_requires_running_matching_recovery(self, _, run, sleep):
        device = ["adb", "-t", "7"]
        checks = SESSION + ["unknown", "nodev\tproc\n\text4\n\tf2fs", "running", "1797390972"]
        replies = checks + RUNTIME * 4 + checks + RUNTIME
        for answers in (["no"], ["yes", "no"], ["yes", "yes", "wrong"]):
            with patch.object(flash, "read", side_effect=replies), \
                    patch.object(flash.subprocess, "check_output", return_value=recovery_certs()), \
                    patch("builtins.input", side_effect=answers), self.assertRaises(ValueError):
                flash.operate("sideload", "123", self.release, "baseline")
            run.assert_not_called()
        sleep.reset_mock()
        replies += [ADB_SIDELOAD, "sideload", ADB_SIDELOAD]
        with patch.object(flash, "read", side_effect=replies) as read, \
                patch.object(flash.subprocess, "check_output", return_value=recovery_certs()) as get_cert, \
                patch("builtins.input", side_effect=["yes", "yes", self.hash[:12]]) as confirm:
            flash.operate("sideload", "123", self.release, "baseline")
            self.assertEqual(confirm.call_count, 3)
            self.assertEqual(sleep.call_args_list, [call(2)] * 3)
            session_checks = [
                call("adb", "devices", "-l"),
                call(*device, "get-state"),
                call(*device, "shell", "getprop", "ro.product.device"),
                call(*device, "shell", "getprop", "ro.product.name"),
                call(*device, "shell", "getprop", "ro.bootmode"),
                call(*device, "shell", "cat", "/proc/filesystems"),
                call(*device, "shell", "getprop", "init.svc.recovery"),
                call(*device, "shell", "getprop", "ro.build.version.incremental"),
            ]
            runtime = [
                call(*device, "shell", "getenforce"),
                call(*device, "shell", "cat", "/sys/fs/selinux/policy_capabilities/netlink_xperm"),
                call(*device, "shell", "getprop", "init.svc.servicemanager"),
                call(*device, "shell", "getprop", "init.svc.vendor.health-recovery"),
                call(*device, "shell", "getprop", "servicemanager.ready"),
            ]
            self.assertEqual(read.call_args_list, session_checks + runtime * 4 + session_checks + runtime + [
                call("adb", "devices", "-l"),
                call("adb", "-t", "8", "get-state"),
                call("adb", "devices", "-l"),
            ])
            self.assertEqual(get_cert.call_args_list, [
                call([*device, "exec-out", "cat", "/system/etc/security/otacerts.zip"], timeout=20)
            ] * 2)
        run.assert_called_once_with(["adb", "-t", "8", "sideload",
                                     self.release / flash.ota_name("baseline")], check=True)

    @patch.object(flash.time, "sleep")
    @patch.object(flash.subprocess, "check_output", return_value=recovery_certs())
    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_changed_recovery_or_ambiguous_adb_transport_blocks_install(self, _, run, _cert, _sleep):
        initial = PREFLIGHT + RUNTIME * 4
        repeated = PREFLIGHT + RUNTIME
        other = ADB_SIDELOAD.replace("lineage_sagit", "sagit")
        for invalid in (
            [ADB_RECOVERY.replace("7", "9")],  # Reconnected during operator confirmations.
            SESSION[:3] + ["sagit"],
            PREFLIGHT[:-1] + ["other-build"],
            repeated + [other],
            repeated + [ADB_RECOVERY.replace("7", "9")],
            repeated + [ADB_SIDELOAD.replace(" device:sagit", "")],
            repeated + [ADB_SIDELOAD.replace("lineage_sagit", "")],
            repeated + [ADB_SIDELOAD.replace("MI_6", "other")],
            repeated + [ADB_SIDELOAD.replace("device:sagit", "device:other")],
            repeated + [ADB_SIDELOAD + " product:sagit"],
            repeated + [ADB_SIDELOAD + " transport_id:9"],
            repeated + [ADB_SIDELOAD.replace(" transport_id:8", "")],
            repeated + [ADB_SIDELOAD.replace(":8", ":0")],
            repeated + [ADB_SIDELOAD + "\n" + ADB_RECOVERY],
            repeated + [ADB_SIDELOAD + "\n999 device transport_id:8"],
            repeated + [ADB_SIDELOAD + " usb:other"],
            repeated + [ADB_SIDELOAD, "sideload", ADB_SIDELOAD.replace(":8", ":9")],
            repeated + [ADB_SIDELOAD, "sideload", other],
        ):
            with self.subTest(last=invalid[-1]), patch.object(flash, "read", side_effect=initial + invalid), \
                    patch("builtins.input", side_effect=["yes", "yes", self.hash[:12]]), \
                    self.assertRaisesRegex(ValueError, "退出 sideload 并重新预检"):
                flash.operate("sideload", "123", self.release, "baseline")
            run.assert_not_called()

    @patch.object(flash.time, "sleep")
    @patch.object(flash.subprocess, "check_output", return_value=recovery_certs())
    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_sideload_timeout_includes_sleep_and_last_transport_check(self, _, run, _cert, _sleep):
        initial = PREFLIGHT + RUNTIME * 4 + PREFLIGHT + RUNTIME
        for clock, polls, elapsed in (
            ("monotonic", [ADB_RECOVERY], 600),
            ("time", ["List of devices attached"], 2160),
            ("time", [ADB_SIDELOAD, "sideload", ADB_SIDELOAD], 601),
            ("monotonic", [ADB_SIDELOAD, "sideload", ADB_SIDELOAD], 600),
        ):
            with self.subTest(clock=clock, elapsed=elapsed), \
                    patch.object(flash, "read", side_effect=initial + polls), \
                    patch.object(flash.time, clock, side_effect=[0, 0, elapsed]), \
                    patch("builtins.input", side_effect=["yes", "yes", self.hash[:12]]), \
                    self.assertRaisesRegex(ValueError, "预检已过期"):
                flash.operate("sideload", "123", self.release, "baseline")
            run.assert_not_called()

    @patch.object(flash.time, "sleep")
    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    def test_unknown_bootmode_rejects_unstable_services_and_policy(self, _, run, sleep):
        for attempt in (0, 2, 3, 4):
            for index, invalid in enumerate(("Permissive", "0", "restarting", "restarting", "false")):
                replies = PREFLIGHT + RUNTIME * attempt + (PREFLIGHT if attempt == 4 else [])
                replies += RUNTIME[:index] + [invalid]
                sleep.reset_mock()
                with self.subTest(attempt=attempt, index=index), \
                        patch.object(flash, "read", side_effect=replies), \
                        patch.object(flash.subprocess, "check_output", return_value=recovery_certs()), \
                        patch("builtins.input", side_effect=["yes", "yes", self.hash[:12]]) as confirm, \
                        self.assertRaises(ValueError):
                    flash.operate("sideload", "123", self.release, "baseline")
                self.assertEqual(confirm.call_count, 3 if attempt == 4 else 0)
                self.assertEqual(sleep.call_count, min(attempt, 3))
                run.assert_not_called()

    @patch.object(flash.subprocess, "run")
    @patch.object(sys.stdin, "isatty", return_value=True)
    @patch("builtins.input")
    def test_unverified_recovery_rejected_before_confirmation(self, confirm, _, run):
        valid = PREFLIGHT
        for index, invalid in ((1, "device"), (1, "sideload"), (2, "other"), (3, "sagit"), (3, ""),
                               (4, "normal"), (4, ""), (5, "ext4\nnodev\tf2fs"), (5, "not-f2fs"),
                               (6, "stopped"), (6, ""), (7, "1797390973"), (7, "")):
            replies = valid.copy()
            replies[index] = invalid
            with self.subTest(index=index, invalid=invalid), patch.object(flash, "read", side_effect=replies), \
                    patch.object(flash.subprocess, "check_output", return_value=recovery_certs()), \
                    self.assertRaises(ValueError):
                flash.operate("sideload", "123", self.release, "baseline")
        for archive in (b"bad", recovery_certs(None), recovery_certs(b"wrong!"), recovery_certs(duplicate=True)):
            with patch.object(flash, "read", side_effect=valid), \
                    patch.object(flash.subprocess, "check_output", return_value=archive), \
                    self.assertRaisesRegex(ValueError, "证书"):
                flash.operate("sideload", "123", self.release, "baseline")
        explicit = SESSION + ["recovery", "f2fs", "running", "1797390972"]
        normal = [ADB_RECOVERY.replace("recovery", "device"), "device", "sagit", "lineage_sagit", "unknown"]
        with patch.object(flash, "read", side_effect=normal), self.assertRaisesRegex(ValueError, "未进入"):
            flash.operate("sideload", "123", self.release, "baseline")
        with patch.object(flash, "read", side_effect=explicit[:-1] + ["other-build"]), \
                self.assertRaisesRegex(ValueError, "增量版本"):
            flash.operate("sideload", "123", self.release, "baseline")
        with patch.object(flash, "read", side_effect=explicit), \
                patch.object(flash.subprocess, "check_output", return_value=recovery_certs(b"wrong!")), \
                self.assertRaisesRegex(ValueError, "证书"):
            flash.operate("sideload", "123", self.release, "baseline")
        with patch.object(flash, "read", side_effect=explicit + ["Permissive"]), \
                patch.object(flash.subprocess, "check_output", return_value=recovery_certs()), \
                self.assertRaisesRegex(ValueError, "Enforcing"):
            flash.operate("sideload", "123", self.release, "baseline")
        with patch.object(flash, "read", side_effect=SESSION + ["recovery", "ext4"]), \
                self.assertRaisesRegex(ValueError, "F2FS"):
            flash.operate("sideload", "123", self.release, "baseline")
        with patch.object(flash, "read", side_effect=valid), \
                patch.object(flash.subprocess, "check_output", side_effect=subprocess.TimeoutExpired("read", 20)), \
                self.assertRaisesRegex(ValueError, "重新预检"):
            flash.operate("sideload", "123", self.release, "baseline")
        record = json.loads(self.record.read_text())
        del record["metadata"]
        self.record.write_text(json.dumps(record))
        with patch.object(flash, "read", side_effect=valid), self.assertRaisesRegex(ValueError, "增量版本"):
            flash.operate("sideload", "123", self.release, "baseline")
        confirm.assert_not_called()
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
