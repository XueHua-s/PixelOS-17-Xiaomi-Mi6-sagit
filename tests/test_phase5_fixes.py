"""Real local indexes with a mock repo manifest export. No network or builds."""

from pathlib import Path
import shutil
import subprocess
import os
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import phase5_fixes as fixes
import wsl2


def git(path, *args):
    return subprocess.check_output(["git", "-C", path, *args])


class SoongStatus(unittest.TestCase):
    def test_regular_single_link_and_integer_progress_only(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "build_status.txt"
            for text in (b"1/1,100\n", b"1/3,33\n", b"0/7,0\n", b"37216/65535,56\n"):
                path.write_bytes(text)
                fixes.check_build_status(path)
            for text in (b"", b"0/0,0\n", b"1/3,34\n", b"2/1,200\n", b"01/1,100\n",
                         b"1/1,100", b"1/1,100\r\n", b"1/1,100\nextra", b"x" * 65):
                path.write_bytes(text)
                with self.assertRaises(ValueError):
                    fixes.check_build_status(path)
            path.unlink()
            other = Path(tmp) / "other"
            other.write_bytes(b"1/1,100\n")
            for create in (lambda: path.symlink_to(other), lambda: os.link(other, path), lambda: os.mkfifo(path)):
                create()
                with self.assertRaises(ValueError):
                    fixes.check_build_status(path)
                path.unlink()
            path.mkdir()
            with self.assertRaises(ValueError):
                fixes.check_build_status(path)


class Phase5(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.tree = self.root / "stage/source"
        self.snapshot = self.root / "snapshot"
        self.scripts = self.snapshot / "scripts"
        self.scripts.mkdir(parents=True)
        self.originals = self.snapshot / "patches"
        self.changes = self.root / "phase5-bringup"
        self.changes.mkdir()
        original = self.originals / "phase1-bpf-4.4"
        original.mkdir(parents=True)
        self.system, self.sys_head = self.project("system/lib", 2)
        self.device, self.dev_head = self.project("device/sagit", 2)
        self.other, self.other_head = self.project("other", 0)
        (original / "base.patch").write_bytes(self.patch(self.system, 1, base=True))
        (original / "series").write_text("system/lib base.patch\n")
        git(self.system, "apply", "--index", original / "base.patch")
        (self.changes / "lib.patch").write_bytes(self.patch(self.system, 2))
        (self.changes / "device.patch").write_bytes(self.patch(self.device, 1))
        self.rows = (f"system/lib {self.sys_head} lib.patch\n"
                     f"device/sagit {self.dev_head} device.patch\n")
        (self.changes / "series").write_text("# sample\n\n" + self.rows)
        self.bundle = fixes.load(self.changes)

    def project(self, name, count):
        path = self.tree / name
        path.mkdir(parents=True)
        git(path, "init", "-q", "-b", "seventeen")
        for key, value in (("user.name", "Test"), ("user.email", "test@example.org"),
                           ("core.hooksPath", "/dev/null"), ("commit.gpgsign", "false")):
            git(path, "config", key, value)
        for n in range(count + 1):
            (path / "file").write_text(f"revision {n}\n")
            git(path, "add", "file")
            git(path, "commit", "-qm", str(n))
        head = git(path, "rev-parse", f"HEAD~{count}").decode().strip()
        git(path, "checkout", "--detach", "-q", head)
        git(path, "update-ref", "refs/remotes/github/seventeen", head)
        return path, head

    def patch(self, project, n, base=False):
        return git(project, "format-patch", "--stdout", "--full-index",
                   *(["--base=HEAD"] if base else []), "-1", f"seventeen~{2-n}")

    def test_order_idempotence_updated_fixes_and_reverse(self):
        first = git(self.system, "diff", "--cached")
        report = fixes.reconcile(self.tree, self.originals, self.bundle, check=True)
        self.assertEqual(git(self.system, "diff", "--cached"), first)
        self.assertEqual(len(report["applied"]), 2)
        for _ in range(2):
            self.assertEqual(fixes.reconcile(self.tree, self.originals, self.bundle), report)
        self.assertEqual(git(self.system, "show", ":file"), b"revision 2\n")
        addition = fixes.Fix("device/sagit", self.dev_head, "next.patch", self.patch(self.device, 2))
        new = fixes.reconcile(self.tree, self.originals, self.bundle + (addition,))
        self.assertNotEqual(report["series_sha256"], new["series_sha256"])
        self.assertEqual(git(self.device, "show", ":file"), b"revision 2\n")
        for _ in range(2):
            fixes.reconcile(self.tree, self.originals, (), reverse=True)
        self.assertEqual(git(self.system, "diff", "--cached"), first)
        self.assertFalse(git(self.device, "status", "--porcelain"))

    def test_reject_wrong_sha_missing_original_and_local_changes(self):
        bad = self.bundle[0]._replace(base="0" * 40)
        with self.assertRaises(ValueError):
            fixes.reconcile(self.tree, self.originals, (bad, self.bundle[1]))
        self.assertFalse(git(self.device, "status", "--porcelain"))
        git(self.system, "restore", "--staged", "--worktree", "file")
        with self.assertRaises(ValueError):
            fixes.reconcile(self.tree, self.originals, self.bundle)
        self.assertFalse(git(self.device, "status", "--porcelain"))
        git(self.system, "apply", "--index", self.originals / "phase1-bpf-4.4/base.patch")
        fixes.reconcile(self.tree, self.originals, self.bundle)
        (self.system / "file").write_text("user edit\n")
        git(self.system, "add", "file")
        with self.assertRaises(ValueError):
            fixes.reconcile(self.tree, self.originals, (), reverse=True)
        self.assertEqual(git(self.system, "show", ":file"), b"user edit\n")
        self.assertEqual(git(self.device, "show", ":file"), b"revision 1\n")

    def test_invalid_lists_and_unsupported_patch_bases(self):
        for row in ["device/sagit bad device.patch\n",
                    f"../sagit {self.dev_head} device.patch\n",
                    f"device/sagit {self.dev_head} ../device.patch\n",
                    self.rows + self.rows]:
            (self.changes / "series").write_text(row)
            with self.assertRaises(ValueError):
                fixes.load(self.changes)

    def test_links_and_copies_are_verified_not_just_allowlisted(self):
        generated = self.tree / "links"
        generated.mkdir()
        project = ET.fromstring("""
            <project name="system/lib">
              <linkfile src="." dest="lib"/>
              <linkfile src="dir" dest="lib-dir"/>
              <linkfile src="dir/*.mk" dest="links"/>
              <linkfile src="dir/*.unused" dest="nowhere"/>
              <copyfile src="file" dest="copy"/>
            </project>""")
        (self.system / "dir").mkdir()
        (self.tree / "lib").symlink_to("system/lib")
        (self.tree / "lib-dir").symlink_to("system/lib/dir")
        for file in ("a.mk", "b.mk"):
            (self.system / "dir" / file).write_text("make")
            (generated / file).symlink_to("../system/lib/dir/" + file)
        target = self.tree / "copy"
        shutil.copyfile(self.system / "file", target)

        def verify():
            return fixes.generated_files(self.tree, {"system/lib": project})

        self.assertEqual(verify(), {"lib", "lib-dir", "links/a.mk", "links/b.mk", "copy"})
        target.write_text("revision 5\n")
        with self.assertRaisesRegex(ValueError, "copyfile"):
            verify()
        target.unlink()
        target.symlink_to("system/lib/file")
        with self.assertRaisesRegex(ValueError, "copyfile"):
            verify()
        target.unlink()
        shutil.copyfile(self.system / "file", target)
        (generated / "a.mk").unlink()
        (generated / "a.mk").symlink_to("../system/lib/dir/b.mk")
        with self.assertRaisesRegex(ValueError, "linkfile"):
            verify()

    def test_controller_commit_and_pending_fixes_before_signing(self):
        control, _ = self.project("controller", 0)
        files = control / fixes.DIRECTORY
        shutil.copytree(self.changes, files)
        with self.assertRaises(ValueError):
            fixes.committed(control)
        git(control, "add", "patches")
        with self.assertRaises(ValueError):
            fixes.committed(control)
        git(control, "commit", "-qm", "controller")
        controller, active = fixes.committed(control)
        self.assertEqual(controller, git(control, "rev-parse", "HEAD").decode().strip())
        self.assertEqual(active, self.bundle)
        with patch.object(wsl2, "CONTROL", control):
            report = fixes.reconcile(self.tree, self.originals, active, check=True)
            with self.assertRaisesRegex(ValueError, "尚未完整应用"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report)
            fixes.reconcile(self.tree, self.originals, active)
            wsl2.verify_inputs(self.tree, self.scripts, controller, report)
            (files / "device.patch").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "未提交"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report)
            git(control, "restore", "patches")
            git(control, "commit", "--allow-empty", "-qm", "updated")
            with self.assertRaisesRegex(ValueError, "控制仓提交"):
                wsl2.verify_inputs(self.tree, self.scripts, controller, report)

    def test_only_pinned_extract_utils_link_may_dangle(self):
        name = "vendor/pixel/extract-utils"
        record = {"manifest": "f6569165434bab2e0e5b342d043aa873f66515c4",
                  "projects": {name: "1d33f8006c517d40e1cc2266583806d557db4680"}}
        project = ET.fromstring("""
            <project name="PixelOS-AOSP/android_vendor_pixel_extract-utils" remote="gitlab">
              <linkfile src="extract-all.sh" dest="vendor/pixel/extract-all.sh"/>
            </project>""")
        base = self.tree / name
        base.mkdir(parents=True)
        (base / "extract-all.py").touch()
        source, output = base / "extract-all.sh", base.parent / "extract-all.sh"
        link = "extract-utils/extract-all.sh"
        output.symlink_to(link)

        def verify(state=record):
            return fixes.generated_files(self.tree, {name: project}, state)

        self.assertEqual(verify(), {"vendor/pixel/extract-all.sh"})
        for state in (None, dict(record, manifest="0" * 40), dict(record, projects={name: "0" * 40})):
            with self.assertRaises(ValueError):
                verify(state)
        source.touch()
        with self.assertRaises(ValueError):
            verify()
        source.unlink()
        source.symlink_to("missing")
        with self.assertRaises(ValueError):
            verify()
        source.unlink()
        output.unlink()
        output.touch()
        with self.assertRaises(ValueError):
            verify()
        for wrong in ("extract-utils/extract-all.py", "./" + link):
            output.unlink()
            output.symlink_to(wrong)
            with self.assertRaises(ValueError):
                verify()
        output.unlink()
        output.symlink_to(link)
        extra = ET.SubElement(project, "linkfile", src="other", dest="vendor/pixel/other")
        (base.parent / "other").symlink_to("extract-utils/other")
        with self.assertRaises(ValueError):
            verify()
        project.remove(extra)
        base.rename(base.with_name("renamed"))
        base.symlink_to("renamed")
        with self.assertRaises(ValueError):
            verify()
        base.unlink()
        base.with_name("renamed").rename(base)
        base.parent.rename(base.parent.with_name("other-parent"))
        base.parent.symlink_to("other-parent")
        with self.assertRaises(ValueError):
            verify()

    def test_multiple_device_checkpoints_and_failed_second_project_roll_back(self):
        (self.changes / "series").write_text(self.rows + f"device/sagit {'a' * 40} device.patch\n")
        bundle = fixes.load(self.changes)
        original = git(self.system, "diff", "--cached")
        real = fixes.git

        def fail(project, *args, **kwargs):
            if project == self.system and args == ("apply", "--index", "-"):
                raise ValueError("mock index failure")
            return real(project, *args, **kwargs)

        with patch.object(fixes, "git", side_effect=fail), self.assertRaisesRegex(ValueError, "mock"):
            fixes.reconcile(self.tree, self.originals, bundle)
        self.assertFalse(git(self.device, "status", "--porcelain"))
        self.assertEqual(git(self.system, "diff", "--cached"), original)
        self.assertFalse((self.tree.parent / fixes.STATE).exists())
        git(self.device, "apply", "--index", self.changes / "device.patch")
        report = fixes.reconcile(self.tree, self.originals, bundle)
        self.assertEqual(len(report["applied"]), 2)
        self.assertEqual(report["applied"][0]["base"], self.dev_head)

    def manifest(self):
        repo = self.tree / ".repo"
        manifest_repo, head = self.project(".repo/manifests", 0)
        git(manifest_repo, "update-ref", "refs/remotes/origin/seventeen", head)
        (repo / "project.list").write_text("system/lib\ndevice/sagit\nother\n")
        (repo / "manifest.xml").write_text('<manifest><include name="default.xml" /></manifest>')
        local = repo / "local_manifests/sagit.xml"
        local.parent.mkdir()
        local.write_text("<manifest/>")
        manifest = self.snapshot / "sagit.xml"
        shutil.copy(local, manifest)
        (self.tree.parent / "synced").touch()
        prefix = '<manifest><remote name="github" revision="seventeen"/><default remote="github"/>'
        projects = {"system/lib": self.sys_head, "device/sagit": self.dev_head, "other": self.other_head}
        self.declared = prefix + "".join(f'<project name="{p}"/>' for p in projects) + "</manifest>"
        self.locked = prefix + "".join(f'<project name="{p}" revision="{h}"/>'
                                       for p, h in projects.items()) + "</manifest>"
        return manifest

    def test_resume_uses_local_manifest_and_rejects_strays_and_changed_heads(self):
        manifest = self.manifest()
        result = self.snapshot / "result"
        result.mkdir()

        def export(args, cwd):
            if args[0] == "repo":
                self.assertEqual(args[1], "manifest")
                args[-1].write_text(self.locked if "-r" in args else self.declared)
            else:
                self.assertEqual(Path(args[1]).name, "check_partitions.py")

        def prepare():
            return wsl2.prepare(self.tree, manifest, self.scripts, result, 2, 1, True)

        with patch.object(wsl2, "run", side_effect=export), \
                patch.object(fixes, "committed", return_value=("a" * 40, self.bundle)), \
                patch.object(wsl2, "check_gpu") as gpu, patch.object(wsl2, "check_gms_lfs") as lfs:
            report = prepare()
            (self.tree / "build_status.txt").write_bytes(b"1/1,100\n")
            self.assertEqual(prepare(), report)
            self.assertEqual(gpu.call_count, 2)
            self.assertEqual(lfs.call_count, 2)
            for stray in [self.other / "unknown", self.tree / "extra/Android.bp", self.tree / "extra/build_status.txt"]:
                stray.parent.mkdir(exist_ok=True)
                stray.write_text("1/1,100\n" if stray.name == "build_status.txt" else "unexpected")
                with self.assertRaises(ValueError):
                    prepare()
                stray.unlink()
            git(self.other, "commit", "--allow-empty", "-qm", "wrong branch")
            with self.assertRaises(ValueError):
                prepare()
            manifest.write_text("<other/>")
            with self.assertRaisesRegex(ValueError, "清单"):
                prepare()


if __name__ == "__main__":
    unittest.main()
