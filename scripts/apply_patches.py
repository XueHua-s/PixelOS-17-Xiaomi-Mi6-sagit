"""Validate all sagit patches against pinned Git bases, then stage them atomically per project."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


PATCHES = Path(__file__).resolve().parents[1] / "patches"
DIFF = ("diff", "--cached", "--binary", "--full-index", "--no-color", "--no-renames",
        "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/", "HEAD", "--")


def git(path, *args, data=None, env=None):
    command = ["git", "--no-optional-locks", *args]
    result = subprocess.run(command, cwd=path, input=data, env=env, stdout=subprocess.PIPE)
    if result.returncode:
        raise ValueError(f"{path}: git {' '.join(args)} failed ({result.returncode})")
    return result.stdout


def child(root, name):
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or path == Path("."):
        raise ValueError(f"invalid path: {name}")
    resolved = (root / path).resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError(f"path outside {root}: {name}")
    return resolved


def series(root, patch_root=PATCHES):
    """Each row is a repo project path and a patch relative to that series."""
    projects = {}
    listed = set()
    # A checkpoint includes only its own and earlier platform series.
    for name in ("phase1-bpf-4.4", "phase1-platform", "phase2-platform",
                 "phase3-platform", "phase4-platform"):
        directory = patch_root / name
        if name.endswith("-platform") and not directory.exists():
            continue
        index = directory / "series"
        for number, line in enumerate(index.read_text(encoding="utf-8").splitlines(), 1):
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            if len(fields) != 2:
                raise ValueError(f"{index}:{number}: expected <project> <patch>")
            project = child(root, fields[0])
            patch = child(directory, fields[1])
            if patch.suffix != ".patch" or patch in listed:
                raise ValueError(f"{index}:{number}: invalid or repeated patch {patch}")
            listed.add(patch)
            projects.setdefault(project, []).append(patch)
        missing = set(directory.rglob("*.patch")) - listed
        if missing:
            raise ValueError(f"{index}: unlisted patches: {sorted(missing)}")
    if not projects:
        raise ValueError("empty patch series")
    return projects


def expected_diff(project, patches):
    # Replay a project's entire series in a disposable index. Redirect object
    # writes too, so --check creates no Git objects in the source checkout.
    if Path(git(project, "rev-parse", "--show-toplevel").decode().strip()) != project:
        raise ValueError(f"{project}: expected a Git project root")
    head = git(project, "rev-parse", "HEAD").strip()
    objects = git(project, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    with tempfile.TemporaryDirectory() as temp:
        env = dict(os.environ, GIT_INDEX_FILE=f"{temp}/index", GIT_OBJECT_DIRECTORY=temp,
                   GIT_ALTERNATE_OBJECT_DIRECTORIES=objects.decode().strip())
        git(project, "read-tree", "HEAD", env=env)
        for number, patch in enumerate(patches):
            content = patch.read_bytes()
            bases = re.findall(rb"^base-commit: ([0-9a-f]{40})$", content, re.MULTILINE)
            if (number == 0 or bases) and bases != [head]:
                raise ValueError(f"{patch}: missing or mismatched base-commit, HEAD={head.decode()}")
            print(f"Checking {project.name} / {patch.name}", flush=True)
            git(project, "apply", "--cached", "--check", "-", data=content, env=env)
            git(project, "apply", "--cached", "-", data=content, env=env)
        diff = git(project, *DIFF, env=env)
        if not diff:
            raise ValueError(f"{project}: empty patch result")
        return head, diff


def needs_change(project, head, diff, reverse):
    if git(project, "rev-parse", "HEAD").strip() != head:
        raise ValueError(f"{project}: HEAD changed during validation")
    git(project, "diff", "--quiet", "--")
    staged = git(project, *DIFF)
    if staged not in (b"", diff):
        raise ValueError(f"{project}: unrelated staged changes or partial patch series")
    return (staged == diff) == reverse


def apply(root, check, reverse):
    flags = ("--reverse",) if reverse else ()
    pending = []
    for project, patches in series(root).items():
        head, diff = expected_diff(project, patches)
        if needs_change(project, head, diff, reverse):
            git(project, "apply", "--index", "--check", *flags, "-", data=diff)
            pending.append((project, head, diff))
        else:
            print(f"{project}: already in requested state")

    if check:
        print(f"Preflight passed. {len(pending)} project(s) would change.")
        return
    changed = []
    try:
        for project, head, diff in pending:
            if not needs_change(project, head, diff, reverse):
                raise ValueError(f"{project}: index changed during validation")
            git(project, "apply", "--index", *flags, "-", data=diff)
            changed.append((project, diff))
    except (ValueError, OSError, KeyboardInterrupt):
        # Undo only complete changes made by this run. Never reset an Android tree.
        for project, diff in reversed(changed):
            try:
                undo = () if reverse else ("--reverse",)
                git(project, "apply", "--index", *undo, "-", data=diff)
            except (ValueError, OSError) as error:
                print(f"Rollback failed, inspect {project}: {error}", file=sys.stderr)
        raise
    print(f"Updated {len(changed)} project(s). HEADs unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Android source root (default: cwd)")
    parser.add_argument("--check", action="store_true", help="validate only, leaving source trees unchanged")
    parser.add_argument("--reverse", action="store_true", help="undo an exact staged series before repo sync")
    args = parser.parse_args()
    # An inherited Git context (e.g. from a Git hook) must not redirect edits.
    for name in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        os.environ.pop(name, None)
    try:
        apply(args.root.resolve(strict=True), args.check, args.reverse)
    except (ValueError, OSError) as error:
        parser.exit(1, f"apply_patches: {error}\n")


if __name__ == "__main__":
    main()
