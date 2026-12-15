"""Exercise the public entry point on small, disposable Git projects."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def git(path, *args):
    return subprocess.check_output(["git", *args], cwd=path)


class ApplyPatches(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.control = Path(workspace.name).resolve() / "control"
        self.source = self.control.parent / "Android source"
        self.script = self.control / "scripts" / "apply_patches.sh"
        self.script.parent.mkdir(parents=True)
        for file in ("apply_patches.sh", "apply_patches.py"):
            shutil.copy(ROOT / "scripts" / file, self.script.parent)
        self.series = self.control / "patches" / "phase1-bpf-4.4"
        self.series.mkdir(parents=True)
        (self.series / "series").write_text("# patch order\n\n")
        self.first = self.project("system/bpf", self.series, 2)

    def project(self, name, series, count=1):
        """Generate a real ordered series, including base-commit."""
        repo = self.source / name
        repo.mkdir(parents=True)
        git(repo, "init", "-q")
        for key, value in [("user.name", "Test"), ("user.email", "test@example.org"),
                           ("commit.gpgsign", "false"), ("core.hooksPath", "/dev/null")]:
            git(repo, "config", key, value)
        for n in range(count + 1):
            (repo / "source").write_text(f"line {n}\n")
            git(repo, "add", "source")
            git(repo, "commit", "-qm", f"{repo.name} {n}")
        base = f"HEAD~{count}"
        series.mkdir(exist_ok=True)
        files = git(repo, "format-patch", "--full-index", f"--base={base}",
                    "-o", str(series), base).decode().splitlines()
        with (series / "series").open("a") as listing:
            for file in files:
                listing.write(f"{name} {Path(file).name} # inline\n")
        git(repo, "checkout", "-q", "--detach", base)
        return repo

    def invoke(self, *args, success=True):
        result = subprocess.run([self.script, "--root", self.source, *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_check_repeat_and_reverse(self):
        second = self.project("system/core", self.series.parent / "phase1-platform")
        index = self.first / ".git" / "index"
        before = index.read_bytes()
        self.invoke("--check")
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(git(self.first, "status", "--porcelain"), b"")
        for args in [(), ("--check",), ()]:
            self.invoke(*args)
            self.assertEqual((self.first / "source").read_text(), "line 2\n")
            self.assertEqual((second / "source").read_text(), "line 1\n")
        self.invoke("--reverse")
        for repo in [self.first, second]:
            self.assertEqual(git(repo, "status", "--porcelain"), b"")

    def test_bad_later_project_cannot_modify_the_first(self):
        second = self.project("system/core", self.series)
        git(second, "commit", "-qm", "upstream moved", "--allow-empty")
        self.assertIn("base-commit", self.invoke(success=False).stderr)
        self.assertEqual(git(self.first, "status", "--porcelain"), b"")

    def test_ordered_phases_in_the_same_project(self):
        # Split a real series of dependent edits across disposable checkpoints.
        first = self.series.parent / "phase1-platform"
        repo = self.project("vendor/pixel/gms", first, 4)
        rows = (first / "series").read_text().splitlines(keepends=True)
        (first / "series").write_text(rows[0])
        for phase, row in enumerate(rows[1:], 2):
            directory = self.series.parent / f"phase{phase}-platform"
            directory.mkdir()
            (first / row.split()[1]).rename(directory / "change.patch")
            (directory / "series").write_text("vendor/pixel/gms change.patch\n")

        self.invoke("--check")
        self.assertEqual(git(repo, "status", "--porcelain"), b"")
        self.invoke()
        self.invoke()
        self.assertEqual(git(repo, "show", ":source"), b"line 4\n")
        self.invoke("--reverse")
        self.assertEqual(git(repo, "status", "--porcelain"), b"")

    def test_unlisted_tuned_patch_fails_before_baseline_changes(self):
        tuned = self.series.parent / "phase2-platform"
        tuned.mkdir()
        (tuned / "series").write_text("# missing entry\n")
        shutil.copy(next(self.series.glob("*.patch")), tuned / "unlisted.patch")
        self.assertIn("unlisted patches", self.invoke(success=False).stderr)
        self.assertEqual(git(self.first, "status", "--porcelain"), b"")

    def test_bad_context_and_path_escape(self):
        last = next(self.series.glob("0002-*.patch"))
        last.write_text(last.read_text().replace("-line 1", "-line X"))
        self.invoke(success=False)
        (self.series / "series").write_text("../control 0001.patch\n")
        self.assertIn("invalid path", self.invoke(success=False).stderr)
        self.assertEqual(git(self.first, "status", "--porcelain"), b"")

    def test_local_work_preserved(self):
        (self.first / "source").write_text("local work\n")
        self.invoke(success=False)
        git(self.first, "add", "source")
        self.invoke(success=False)
        self.assertEqual(git(self.first, "show", ":source"), b"local work\n")

    def test_mid_apply_failure_rolls_back(self):
        second = self.project("system/core", self.series)
        tools = self.control / "bin"
        tools.mkdir()
        shim = tools / "git"
        shim.write_text("#!/bin/sh\n"
                        'if [ "$PWD" = "$FAIL_REPO" ] && [ "$*" = "--no-optional-locks apply --index -" ]; then\n'
                        '    echo "simulated failure" >&2\n    exit 1\nfi\n'
                        'exec "$REAL_GIT" "$@"\n')
        shim.chmod(0o755)
        with patch.dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}",
                        REAL_GIT=shutil.which("git"), FAIL_REPO=str(second)):
            self.assertIn("simulated failure", self.invoke(success=False).stderr)
        for repo in [self.first, second]:
            self.assertEqual(git(repo, "status", "--porcelain"), b"")


if __name__ == "__main__":
    unittest.main()
