"""Layer verified Phase 5 fixes over a checkpoint without moving any Git HEAD."""

from collections import defaultdict
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import NamedTuple

from apply_patches import DIFF, child, expected_diff, git, series
from flash_sagit import digest, require

DIRECTORY = Path("patches/phase5-bringup")
TUNED_DIRECTORY = Path("patches/phase5-tuned")
STATE = "phase5-index.json"


class Fix(NamedTuple):
    project: str
    base: str
    name: str
    data: bytes
    layer: str = DIRECTORY.name


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(directory, *, layer=DIRECTORY.name):
    require(not directory.is_symlink(), "拒绝链接的 Phase 5 补丁目录")
    if not directory.exists():
        return ()
    index = directory / "series"
    require(index.is_file() and not index.is_symlink(), f"缺少有效补丁清单 {index}")
    fixes, seen = [], set()
    for number, line in enumerate(index.read_text().splitlines(), 1):
        parts = line.partition("#")[0].split()
        if not parts:
            continue
        require(len(parts) == 3, f"Phase 5 series 第 {number} 行应为 工程 SHA 补丁")
        project, base, name = parts
        require(not Path(project).is_absolute() and ".." not in Path(project).parts
                and str(Path(project)) == project and project != "."
                and re.fullmatch("[0-9a-f]{40}", base)
                and name.endswith(".patch") and Path(name).name == name
                and not (directory / name).is_symlink() and tuple(parts) not in seen,
                f"Phase 5 series 第 {number} 行无效或重复")
        data = (directory / name).read_bytes()
        bases = re.findall(rb"^base-commit: ([0-9a-f]{40})$", data, re.M)
        require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", data)
                and (not bases or bases == [base.encode()]), f"{name} 格式或基底不匹配")
        fixes.append(Fix(project, base, name, data, layer))
        seen.add(tuple(parts))
    require(fixes and {p for p in directory.rglob("*.patch")} == {directory / f.name for f in fixes},
            "Phase 5 补丁为空或有未列出的文件")
    return tuple(fixes)


def committed(control, profile="baseline"):
    """Load the selected layers in order from one exact controller commit."""
    require(profile in ("baseline", "tuned"), "未知构建类型")
    layers = (DIRECTORY, TUNED_DIRECTORY) if profile == "tuned" else (DIRECTORY,)
    paths = tuple(map(str, layers))
    head = git(control, "rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    files = ["scripts/" + name for name in ("wsl2.py", "phase5_fixes.py", "apply_patches.py",
                                           "wsl_release.py", "flash_sagit.py", "build_wsl2.sh")]
    if profile == "tuned":
        files.extend(["scripts/sagit_graphics.py", "scripts/sagit_graphics.json",
                      "scripts/verify_sideload.py", "scripts/check_partitions.py"])
    require(not git(control, "status", "--porcelain", "--untracked-files=all", "--", *paths, *files),
            "控制脚本或 Phase 5 补丁含未提交改动")
    with TemporaryDirectory() as temp:
        for item in git(control, "ls-tree", "-rz", head, "--", *paths).split(b"\0"):
            if not item:
                continue
            meta, filename = item.split(b"\t", 1)
            path = Path(os.fsdecode(filename))
            if path in layers or path.name == "series" or path.suffix == ".patch":
                mode, kind, oid = meta.split()
                require(path.parent in layers and kind == b"blob" and mode in (b"100644", b"100755"),
                        f"非法补丁条目 {path}")
                target = Path(temp) / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(git(control, "cat-file", "blob", oid.decode()))
        fixes = ()
        for layer in layers:
            target, local = Path(temp) / layer, control / layer
            bundle = load(target, layer=layer.name)
            require(bundle == load(local, layer=layer.name) and
                    (not bundle or (target / "series").read_bytes() == (local / "series").read_bytes()),
                    f"{layer} 当前补丁与控制仓提交不匹配")
            fixes += bundle
    # Multiple checkpoint SHAs may legitimately reference the same patch.
    require(len({(f.project, f.base, f.name) for f in fixes}) == len(fixes)
            and len({(f.project, f.base, f.data) for f in fixes}) == len(fixes),
            "Phase 5 同一工程和基底的补丁名称或内容重复")
    return head, fixes


def describe(fixes):
    # Preserve the historical common-only JSON and its acceptance fingerprint.
    return [dict(project=f.project, base=f.base, patch=f.name, sha256=sha(f.data),
                 **({"layer": f.layer} if f.layer != DIRECTORY.name else {})) for f in fixes]


def fingerprint(fixes):
    return sha(json.dumps(describe(fixes), sort_keys=True).encode())


def persist(path, record):
    require(not path.is_symlink(), f"拒绝写入符号链接 {path}")
    with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(record, stream, sort_keys=True)
    Path(stream.name).replace(path)


def transition(project, current, original, fixes):
    # Diff two virtual indexes. The real index may already include checkpoint
    # patches in the same project or an earlier verified version of these fixes.
    objects = git(project, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    with TemporaryDirectory() as temp:
        env = dict(os.environ, GIT_INDEX_FILE=f"{temp}/index", GIT_OBJECT_DIRECTORY=temp,
                   GIT_ALTERNATE_OBJECT_DIRECTORIES=objects.decode().strip())
        git(project, "read-tree", "HEAD", env=env)
        if current:
            git(project, "apply", "--cached", "-", data=current, env=env)
        before = git(project, "write-tree", env=env).decode().strip()
        git(project, "read-tree", "HEAD", env=env)
        if original:
            git(project, "apply", "--cached", "-", data=original, env=env)
        for fix in fixes:
            print(f"Phase 5 {fix.project} / {fix.name}", flush=True)
            git(project, "apply", "--cached", "-", data=fix.data, env=env)
        desired = git(project, *DIFF, env=env)
        require(not fixes or desired != original, f"{project} 的 Phase 5 系列无变化")
        delta = git(project, *DIFF[:-2], before, "--", env=env)
        return desired, delta


def reconcile(tree, checkpoint_patches, fixes, *, reverse=False, check=False, verify=False):
    """Preflight all projects, then change only the verified compatibility layer."""
    marker = tree.parent / STATE
    require(not marker.is_symlink(), "Phase 5 索引不能是链接")
    previous = json.loads(marker.read_text()) if marker.exists() else {}
    base = series(tree, checkpoint_patches)
    groups = defaultdict(list)
    if not reverse:
        for fix in fixes:
            groups[child(tree, fix.project)].append(fix)
    pending, selected, updated = [], [], {}
    for project in sorted(set(base) | set(groups) | {child(tree, name) for name in previous}):
        name = str(project.relative_to(tree))
        require(git(project, "rev-parse", "--show-toplevel").decode().strip() == str(project),
                f"{name} 不是独立 Git 工程")
        head = git(project, "rev-parse", "HEAD").decode().strip()
        active = [f for f in groups[project] if f.base == head]
        for layer in {f.layer for f in groups[project]}:
            require(any(f.layer == layer for f in active), f"{layer} 的 {name} 不支持当前基底 {head}")
        selected.extend(active)
        git(project, "diff", "--quiet", "--")
        staged = git(project, *DIFF)
        original = expected_diff(project, base[project])[1] if project in base else b""
        old = previous.get(name)
        if old:
            require(old == dict(head=head, original=sha(original), staged=sha(staged)),
                    f"{name} 上次补丁或 HEAD 已变化")
        if not active and not old:
            require(staged == original, f"{name} 检查点补丁缺失或有额外改动")
            continue
        desired, delta = transition(project, staged, original, active)
        require(old or staged in (original, desired), f"{name} 存在未授权改动或部分补丁")
        if active:
            updated[name] = dict(head=head, original=sha(original), staged=sha(desired))
        if delta:
            git(project, "apply", "--index", "--check", "-", data=delta)
            pending.append((project, head, staged, delta))
    report = {"series_sha256": fingerprint(fixes), "applied": describe(selected)}
    if verify:
        require(not pending and previous == updated, "Phase 5 补丁尚未完整应用")
        return report
    if check:
        return report
    changed = []
    try:
        for project, head, staged, delta in pending:
            require(git(project, "rev-parse", "HEAD").decode().strip() == head
                    and git(project, *DIFF) == staged, f"{project} 预检后变化")
            git(project, "diff", "--quiet", "--")
            git(project, "apply", "--index", "-", data=delta)
            changed.append((project, delta))
        if updated:
            persist(marker, updated)
        elif previous:
            marker.unlink()
    except (ValueError, OSError, KeyboardInterrupt):
        for project, delta in reversed(changed):
            try:
                git(project, "apply", "--index", "--reverse", "-", data=delta)
            except (ValueError, OSError) as error:
                print(f"请核查 {project}，撤回失败 {error}", file=sys.stderr)
        raise
    return report


def generated_files(tree, projects, record=None):
    """Validate repo's relative links, wildcard directory expansion and ordinary copies."""
    generated = set()
    for name, project in projects.items():
        for item in project:
            if item.tag not in ("linkfile", "copyfile"):
                continue
            src, dest = item.get("src"), item.get("dest")
            require(all(p and not Path(p).is_absolute() and ".." not in Path(p).parts
                        for p in (src, dest)), f"{name} 文件映射路径非法")
            base = tree / name
            source, target = base / src, tree / dest
            wildcard = item.tag == "linkfile" and glob.has_magic(src)
            if wildcard:
                require(not target.is_symlink() and (not target.exists() or target.is_dir()),
                        f"通配符目标不是目录 {target}")
            sources = map(Path, glob.iglob(str(source))) if wildcard else (source,)
            for path in sources:
                output = target / path.name if wildcard else target
                require(output.parent.resolve(strict=True) == output.parent, f"{output} 目标目录异常")
                # This manifest still links extract-all.sh after upstream replaced
                # it with extract-all.py. Allow only that exact dangling link.
                if (record and record["manifest"] == "f6569165434bab2e0e5b342d043aa873f66515c4"
                        and name == "vendor/pixel/extract-utils"
                        and record["projects"][name] == "1d33f8006c517d40e1cc2266583806d557db4680"
                        and project.get("name") == "PixelOS-AOSP/android_vendor_pixel_extract-utils"
                        and project.get("remote") == "gitlab" and item.tag == "linkfile"
                        and src == "extract-all.sh" and dest == "vendor/pixel/extract-all.sh"):
                    require(base.is_dir() and base.resolve(strict=True) == base and not os.path.lexists(path),
                            f"{path} 必须是已核验的上游缺失项")
                else:
                    require(path.exists() and path.resolve(strict=True).is_relative_to(base),
                            f"{output} 来源缺失或路径异常")
                if item.tag == "copyfile":
                    require(path.is_file() and not path.is_symlink() and output.is_file()
                            and not output.is_symlink() and digest(output) == digest(path),
                            f"copyfile 与来源不符 {output}")
                else:
                    link = (os.path.join(os.path.relpath(path.parent, target), path.name)
                            if wildcard else os.path.relpath(path, output.parent))
                    require(output.is_symlink() and os.readlink(output) == link,
                            f"linkfile 指向错误 {output}")
                generated.add(str(output.relative_to(tree)))
    return generated


def check_build_status(path):
    # PixelOS build/soong/ui/terminal/simple_status.go writes this in the source root.
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 64,
            "build_status.txt 必须是独立的小型常规文件")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(os.path.samestat(info, opened) and opened.st_nlink == 1, "build_status.txt 已变化")
        match = re.fullmatch(rb"(0|[1-9]\d{0,18})/([1-9]\d{0,18}),(0|[1-9]\d{0,2})\n", stream.read(65))
    require(match, "build_status.txt 格式不符")
    done, total, percent = map(int, match.groups())
    require(done <= total < 2**63 and percent == 100 * done // total, "build_status.txt 进度不符")


def audit(tree, declared, locked, fixes, originals, jobs, resume, *, graphics=()):
    """Check every checkout against both the declared ref and repo manifest -r."""
    from concurrent.futures import ThreadPoolExecutor
    import xml.etree.ElementTree as ET

    expected = ET.parse(declared)
    remotes = {e.get("name"): e for e in expected.findall("remote")}
    default = expected.find("default")
    projects = {e.get("path", e.get("name")): e for e in expected.findall("project")}
    revisions = {e.get("path", e.get("name")): e.get("revision") for e in ET.parse(locked).findall("project")}
    synced = (tree / ".repo/project.list").read_text().splitlines()
    require(set(synced) == set(projects) == set(revisions) and projects,
            "repo 工程列表不符，无法安全重试")
    manifest = tree / ".repo/manifests"
    require(not git(manifest, "status", "--porcelain"), "上游清单仓有本地改动")
    record = {"manifest": git(manifest, "rev-parse", "HEAD").decode().strip(), "projects": revisions}
    saved = tree.parent / "source-state.json"
    require(not saved.is_symlink(), "拒绝链接的同步记录")
    if resume and saved.exists():
        require(json.loads(saved.read_text()) == record, "源码 HEAD 与上次同步记录不符")
    elif resume:
        # Older controllers only left the synced marker on a failed first build.
        tracking = git(manifest, "rev-parse", "--verify", "refs/remotes/origin/seventeen^{commit}")
        require(tracking.decode().strip() == record["manifest"], "上游清单并非已同步的 seventeen")
    generated = generated_files(tree, projects, record)
    # Only the pinned, digest-checked vendor library inputs are created outside Git.
    for name in graphics:
        require(re.fullmatch(r"vendor/xiaomi/msm8998-common/sagit-gpu/lib(?:64)?/"
                             r"(?:(?:hw|egl)/)?[a-zA-Z0-9_.-]+\.so", name),
                f"非法图形库输入 {name}")
        generated.add(name)
    allowed = set(series(tree, originals))
    for fix in fixes:
        require(fix.project in projects, f"补丁目标不在清单 {fix.project}")
        allowed.add(tree / fix.project)
    old = tree.parent / STATE
    require(not old.is_symlink(), "Phase 5 索引不能是链接")
    if old.exists():
        for name in json.loads(old.read_text()):
            require(name in projects, f"旧补丁目标不在清单 {name}")
            allowed.add(tree / name)

    def inspect(name):
        project = projects[name]
        remote = project.get("remote", default.get("remote"))
        revision = project.get("revision") or remotes[remote].get("revision") or default.get("revision")
        if not (revision.startswith("refs/tags/") or re.fullmatch("[0-9a-f]{40}", revision)):
            tracking = remotes[remote].get("alias", remote)
            revision = f"refs/remotes/{tracking}/" + revision.removeprefix("refs/heads/")
        path = child(tree, name)
        top, head, expected_head = git(path, "rev-parse", "--show-toplevel", "HEAD",
                                        revision + "^{commit}").decode().splitlines()
        require(str(path) == str(tree / name) == top and head == expected_head == revisions[name],
                f"{name} 的 HEAD 与清单不符")
        status = git(path, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
        for row in status.split(b"\0"):
            if row:
                file = name + "/" + os.fsdecode(row[3:]).rstrip("/")
                if row.startswith(b"?? "):
                    require(file in generated or file in projects, f"存在未跟踪文件 {file}")
                else:
                    require(path in allowed, f"工程有检查点外的修改 {file}")

    print(f"核对 {len(projects)} 个工程及本地改动", flush=True)
    with ThreadPoolExecutor(max_workers=min(jobs, 4)) as workers:
        list(workers.map(inspect, projects))
    # repo has no encompassing .git. Include stray build definitions between
    # project roots, but never walk the generated output or repo internals.
    for parent, dirs, files in os.walk(tree):
        for entry in dirs[:] + files:
            name = str((Path(parent) / entry).relative_to(tree))
            if name == "build_status.txt":
                check_build_status(tree / name)
            elif name in projects or name in generated or name in {".repo", "out"}:
                if entry in dirs:
                    dirs.remove(entry)
            else:
                require(entry in dirs and not (Path(parent) / entry).is_symlink(),
                        f"清单外文件 {name}")
    persist(saved, record)
