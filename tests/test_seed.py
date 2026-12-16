import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wsl2


class SeedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.src = self.work / "baseline/source/.repo"
        self.tree = self.work / "tuned/source"
        self.tree.mkdir(parents=True)
        self.dst = self.tree / ".repo"
        self.locked = self.work / "releases/baseline/manifest.xml"
        self.locked.parent.mkdir(parents=True)
        self.projects = {name: "1" * 40 for name in (*wsl2.TUNED_HEADS, "system/core")}
        self.write_manifest(self.locked, self.projects)
        self.target = self.work / "target.xml"
        self.write_manifest(self.target, {**self.projects, **wsl2.TUNED_HEADS})

    def write_manifest(self, path, entries):
        entries = "".join(f'<project path="{p}" name="test/{p}" revision="{r}"/>'
                          for p, r in entries.items())
        path.write_text(f"<manifest>{entries}</manifest>")

    def populate(self):
        for name in ("repo", "manifests", "manifests.git", "projects/a.git",
                     "project-objects/a.git/objects", "local_manifests"):
            (self.src / name).mkdir(parents=True)
        (self.src / "manifest.xml").write_text("<manifest/>")
        (self.src / "projects/a.git/index").write_text("staged")
        (self.src / "projects/a.git/objects").symlink_to("../../project-objects/a.git/objects")
        (self.src / "project-objects/a.git/objects/oid").write_text("blob")
        (self.src / "local_manifests/sagit.xml").write_text("baseline")
        (self.src.parent.parent / "source-state.json").write_text(json.dumps(
            dict(manifest="a" * 40, projects=self.projects)))

    def test_gate_and_empty_tree_before_seed(self):
        for profile, resume, depth in [("baseline", False, 1), ("tuned", True, 1), ("tuned", False, None)]:
            with self.assertRaisesRegex(ValueError, "--seed-baseline"):
                wsl2.build(profile, self.work, self.work / "keys", 1, False, depth, resume, seed=True)
        with self.assertRaisesRegex(ValueError, "基线真机验收"):
            wsl2.build("tuned", self.work, self.work / "keys", 1, False, 1, seed=True)
        (self.tree / "keep").touch()
        with self.assertRaisesRegex(ValueError, "不能覆盖"):
            wsl2.sync(self.tree, self.target, self.work, 1, 1, "id")

    def test_only_three_pinned_changes(self):
        wsl2.check_seed_manifest(self.locked, self.target)
        for extra in ({"system/core": "2" * 40}, {"unexpected": "2" * 40},
                      {"device/xiaomi/sagit": "3" * 40}):
            self.write_manifest(self.target, {**self.projects, **wsl2.TUNED_HEADS, **extra})
            with self.assertRaisesRegex(ValueError, "三仓"):
                wsl2.check_seed_manifest(self.locked, self.target)

    @patch.object(wsl2, "run")
    @patch.object(wsl2, "check_confirmation", return_value="verified")
    @patch.object(wsl2, "output", side_effect=["1", "a" * 40])
    @patch.object(wsl2, "ext4", side_effect=lambda path: path)
    def test_network_only_for_three_repositories(self, _ext, _out, confirm, run):
        self.populate()
        with patch.object(wsl2, "copy_repo_cache", side_effect=lambda src, dst: dst.mkdir()):
            wsl2.seed_checkout(self.tree, self.target, 6, "verified")
        confirm.assert_called_once_with(self.work)
        self.assertEqual(len(run.call_args_list), 2)
        network, local = (c.args[0] for c in run.call_args_list)
        self.assertIn("--network-only", network)
        self.assertEqual(network[-3:], list(wsl2.TUNED_HEADS))
        self.assertIn("--local-only", local)
        for command in (network, local):
            self.assertIn("--no-manifest-update", command)
        self.assertEqual((self.dst / "local_manifests/sagit.xml").read_bytes(), self.target.read_bytes())

    @patch.object(wsl2, "run")
    def test_copies_are_isolated_and_reject_external_links(self, run):
        self.populate()
        def copy(args, cwd):
            self.assertEqual(args[:4], ["cp", "-a", "--reflink=auto", "--"])
            for path in args[4:-1]:
                dst = args[-1] / path.name
                if path.is_dir():
                    shutil.copytree(path, dst, symlinks=True)
                else:
                    shutil.copyfile(path, dst)
        run.side_effect = copy
        wsl2.copy_repo_cache(self.src, self.dst)
        self.assertFalse((self.dst / "projects/a.git/index").exists())
        self.assertFalse((self.dst / "local_manifests").exists())
        self.assertEqual((self.src / "projects/a.git/index").read_text(), "staged")
        (self.dst / "projects/a.git/objects/oid").write_text("new")
        self.assertEqual((self.src / "projects/a.git/objects/oid").read_text(), "blob")
        (self.src / "projects/a.git/outside").symlink_to(self.work)
        with self.assertRaisesRegex(ValueError, "外部"):
            wsl2.copy_repo_cache(self.src, self.tree / "bad")
