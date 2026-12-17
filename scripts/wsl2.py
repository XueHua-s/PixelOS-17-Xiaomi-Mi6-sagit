"""PixelOS sagit controller. Android sources and outputs are isolated by checkpoint."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import BadZipFile

import phase5_fixes as fixes
import sagit_graphics
from flash_sagit import TAGS, check_release, digest, require
from wsl_release import sign_release

CONTROL = Path(__file__).resolve().parents[1]
ORIGIN = "https://github.com/PixelOS-AOSP/android_manifest.git"
GB = 10 ** 9
PACKAGES = """git git-lfs repo gnupg flex bison build-essential zip curl zlib1g-dev
libc6-dev-i386 x11proto-core-dev libx11-dev lib32z1-dev libgl1-mesa-dev libxml2-utils
xsltproc unzip fontconfig bc rsync lz4 libssl-dev libelf-dev libncurses-dev
device-tree-compiler python3 python3-protobuf openssl cpio xz-utils gcc-multilib g++-multilib
pngcrush schedtool imagemagick squashfs-tools openjdk-17-jdk-headless""".split()

# PixelOS breakfast prefixes the product with custom_. This device registers
# lineage_sagit. Adapt only this subprocess, without invoking roomservice.
COMPILE = r"""
export ANDROID_BUILD_TOP="$PWD"
source build/envsetup.sh || exit 1
lunch() {
    [[ -n "$aosp_target_release" && "$1" == "custom_sagit-$aosp_target_release-userdebug" ]] || return 1
    export CUSTOM_BUILD=sagit
    _lunch_meat lineage_sagit "$aosp_target_release" userdebug
}
breakfast sagit || exit 1
[[ "$TARGET_PRODUCT" == lineage_sagit && "$ANDROID_PRODUCT_OUT" == "$PWD/out/target/product/sagit" ]] || exit 1
m bootimage -j"$1" && m pixelos -j"$1" &&
    m target-files-package otatools check_target_files_vintf sign_target_files_apks ota_from_target_files -j"$1"
"""


def output(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def check_host():
    require(platform.system() == "Linux" and platform.machine() == "x86_64"
            and "microsoft" in platform.release().lower() and "wsl2" in platform.release().lower(),
            "仅允许 Windows x64 的 WSL2")
    version = platform.freedesktop_os_release()
    require(version["ID"] == "ubuntu" and version["VERSION_ID"] in {"22.04", "24.04"},
            "需要 Ubuntu 22.04 或 24.04")
    require(os.geteuid() != 0, "请以普通用户运行")


def ext4(path):
    path = path.expanduser().absolute()
    resolved = path.resolve()
    for p in (path, resolved):
        require(not p.is_relative_to("/mnt") and re.fullmatch(r"/[A-Za-z0-9_.+/-]+", str(p)),
                f"不能在 /mnt 或有特殊字符的路径工作 {p}")
    existing = resolved
    while not existing.exists():
        existing = existing.parent
    require(existing.is_dir() and output("findmnt", "-no", "FSTYPE", "-T", existing) == "ext4",
            f"需要原生 ext4 目录 {existing}")
    return resolved


def disk_budget(work, profile, resume):
    """Count blocks already allocated to this build only for offline retries."""
    free = shutil.disk_usage(work).free
    if not resume or free >= 450 * GB:
        return free
    require(profile in TAGS, "未知续建目标")
    stage = work / profile
    out = stage / "source/out"
    require(out.is_dir() and ext4(out) == out and out.stat().st_dev == work.stat().st_dev,
            "续建输出须位于相同 ext4 工作区")
    for key in ("synced", "checkpoint", "source-state.json", fixes.STATE):
        path = stage / key
        require(path.is_file() and not path.is_symlink(), f"续建缺少有效记录 {key}")
    require((stage / "checkpoint").read_text() == checkpoint(profile), "续建检查点不同")
    # GNU du uses allocated space, counts hardlinks once and skips other mounts.
    # Cap credit below the measured R8 output, retaining >= 300 GB free even
    # when an incremental build has to regenerate its build graph and images.
    used = int(output("du", "-s", "-x", "-B1", "--", str(out)).split()[0])
    free = min(free, shutil.disk_usage(work).free)
    credit = min(used, 150 * GB)
    print(f"离线续建 {profile}，剩余 {free} 字节，本轮已有输出计入 {credit} 字节", flush=True)
    return free + credit


def resource_jobs(available_disk, meminfo, cpus):
    require(available_disk >= 450 * GB, "同步前可用磁盘不足 450 GB")
    memory = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", meminfo, re.M)}
    require(memory["MemTotal"] + memory["SwapTotal"] >= 48 * GB,
            "RAM + Swap 不足 48 GB")
    # Swap is for short peaks. Do not count it as free RAM for Ninja workers.
    return max(1, min(cpus - 1, 8, (memory["MemAvailable"] - 2 * GB) // (3 * GB)))


def run(args, cwd, **kwargs):
    print("+", *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def checkpoint(profile):
    return output("git", "rev-parse", "--verify", f"refs/tags/{TAGS[profile]}^{{commit}}", cwd=CONTROL)


def snapshot(profile, commit, destination):
    # Only take build inputs from the chosen tag. Never switch the controller.
    contents = subprocess.check_output([
        "git", "archive", "--format=tar", commit, "--", "local_manifests/sagit.xml",
        "scripts/apply_patches.sh", "scripts/apply_patches.py", "scripts/check_partitions.py",
        "patches"], cwd=CONTROL)
    subprocess.run(["tar", "-xf", "-"], input=contents, cwd=destination, check=True)
    manifest = destination / "local_manifests/sagit.xml"
    selected = {p.get("path"): p.get("revision") for p in ET.parse(manifest).findall("project")
                if p.get("name").startswith("XueHua-s/")}
    require(set(selected) == {"device/xiaomi/sagit", "device/xiaomi/msm8998-common",
                              "kernel/xiaomi/msm8998"}
            and set(selected.values()) == {"refs/tags/" + TAGS[profile]},
            "设备或内核清单混用标签")
    return manifest


def check_projects(tree, manifest):
    for item in ET.parse(manifest).getroot():
        revision = item.get("revision", "")
        if revision.startswith("refs/tags/") or re.fullmatch("[0-9a-f]{40}", revision):
            path = tree / item.get("path")
            expected = output("git", "rev-parse", "--verify", revision + "^{commit}", cwd=path)
            require(output("git", "rev-parse", "HEAD", cwd=path) == expected, f"提交不符 {path}")
            require(not output("git", "status", "--porcelain", "--untracked-files=no", cwd=path),
                    f"存在本地修改 {path}")


def check_gpu(tree):
    listing = tree / "device/xiaomi/msm8998-common/proprietary-files.txt"
    files = listing.read_text().split("# Graphics - from dumpling", 1)
    require(len(files) == 2 and "# Graphics firmware" in files[1], "缺少图形库清单")
    hashes = {}
    for line in files[1].split("# Graphics firmware")[0].splitlines():
        if "|" in line:
            name, expected = line.split("|")
            name = name.split(";")[0]
            require(name.startswith("vendor/") and ".." not in Path(name).parts
                    and re.fullmatch(r"[0-9a-f]{40}", expected), f"无效图形库条目 {name}")
            hashes[name] = expected
    require(len(hashes) == 40, "需要 40 项独立的图形库哈希")
    for name, expected in hashes.items():
        path = tree / "vendor/xiaomi/msm8998-common/proprietary" / name
        require(digest(path, "sha1") == expected, f"图形库不匹配 {name}，检查 Git LFS 与 vendor 版本")


def check_lfs_filters(work):
    # repo init --git-lfs permits Git's filters but does not install them.
    try:
        process = output("git", "config", "--get", "filter.lfs.process", cwd=work)
        required = output("git", "config", "--bool", "--get", "filter.lfs.required", cwd=work)
    except subprocess.CalledProcessError as error:
        raise ValueError("缺少 Git LFS 过滤器，请在 WSL2 运行 git lfs install --skip-repo") from error
    command = shlex.split(process)
    if command:
        command[0] = Path(command[0]).name
    require(command in (["git-lfs", "filter-process"], ["git", "lfs", "filter-process"])
            and required == "true",
            "请检查 Git LFS 过滤器，须启用 filter-process 和 required，不能跳过 smudge")


def check_gms_lfs(tree):
    # A complete Git revision can still contain unmaterialized LFS pointers.
    gms = tree / "vendor/pixel/gms"
    listing = output("git", "lfs", "ls-files", "--long", cwd=gms)
    require(listing, "未找到 GMS 的 Git LFS 文件")
    for line in listing.splitlines():
        oid, _, name = line.partition(" * ")
        path = gms / name
        require(re.fullmatch(r"[0-9a-f]{64}", oid) and path.is_file()
                and path.resolve().is_relative_to(gms) and digest(path) == oid,
                f"GMS 的 LFS 文件缺失或不匹配 {line}。请在 vendor/pixel/gms 运行 git lfs pull 后重试")


TUNED_HEADS = {
    "device/xiaomi/sagit": "393b24467d6f59b09c8c68d30fc84176fb784ddd",
    "device/xiaomi/msm8998-common": "bb6c98e2f1348c45efe3234f1d0caf1fd469d80e",
    "kernel/xiaomi/msm8998": "dc94467e3d73e8c1a2167da6846936dc5d1a6815",
}


def release_projects(path):
    nodes = ET.parse(path).findall("project")
    projects = {node.get("path", node.get("name")): (node.get("name"), node.get("revision"))
                for node in nodes}
    require(len(nodes) == len(projects) and projects.keys() >= TUNED_HEADS.keys()
            and all(name and re.fullmatch("[0-9a-f]{40}", rev or "")
                    for name, rev in projects.values()), "基线清单有缺失、重复或未锁定的工程")
    return projects


def check_seed_manifest(baseline, tuned):
    expected = release_projects(baseline)
    for path, commit in TUNED_HEADS.items():
        expected[path] = (expected[path][0], commit)
    require(release_projects(tuned) == expected, "优化版与已验收清单存在三仓以外的差异或标签变动")
    print(f"已验证 {len(expected)} 个独立检出的工程，仅更新三仓检查点", flush=True)


def copy_repo_cache(source, dest):
    """Copy repo metadata without borrowing objects, worktrees, patched indexes or out."""
    names = ("repo", "manifest.xml", "manifests", "manifests.git", "projects", "project-objects")
    require(all(not (source / n).is_symlink() and (source / n).exists() for n in names),
            "基线 Git 缓存不完整")
    dest.mkdir()
    run(["cp", "-a", "--reflink=auto", "--", *(source / n for n in names), dest], dest.parent)
    for parent, dirs, files in os.walk(dest):
        root = Path(parent)
        for name in dirs + files:
            p = root / name
            if p.is_symlink():
                require(not os.path.isabs(os.readlink(p)) and p.resolve().is_relative_to(dest),
                        f"Git 缓存链接指向外部 {p}")
        require(not ({"alternates", "commondir"} & set(files)), f"拒绝共享对象库 {root}")
        if "config" in files and (root.name.endswith(".git") or root.name == ".git"):
            config = (root / "config").read_text()
            require(not re.search(r"(?im)^\s*(worktree|hookspath|storage)\s*=", config),
                    f"拒绝重定向 Git 工作树、钩子或 LFS {root}")
        if root.is_relative_to(dest / "projects") and root.name.endswith(".git") and "index" in files:
            # Discard only the new copy of the baseline's staged index before checkout.
            (root / "index").unlink()


def seed_checkout(tree, manifest, jobs, accepted):
    work = tree.parent.parent
    require(tree == work / "tuned/source" and not any(tree.iterdir())
            and not (tree.parent / "synced").exists(), "复用缓存仅限首次创建的空优化工作树")
    source = work / "baseline/source/.repo"
    require(ext4(source) == source and output("git", "config", "--get", "repo.depth",
                                             cwd=source / "manifests") == "1",
            "仅支持同工作区已验收的浅克隆基线")
    locked = work / "releases/baseline/manifest.xml"
    baseline = release_projects(locked)
    record = json.loads((source.parent.parent / "source-state.json").read_text())
    require(record["manifest"] == output("git", "rev-parse", "HEAD", cwd=source / "manifests")
            and record["projects"] == {p: rev for p, (_, rev) in baseline.items()},
            "基线缓存与验收版本不符")
    with tempfile.TemporaryDirectory(dir=tree.parent) as scratch:
        repo = Path(scratch) / ".repo"
        copy_repo_cache(source, repo)
        require(check_confirmation(work) == accepted, "复制缓存期间基线已变化")
        (repo / "local_manifests").mkdir()
        shutil.copyfile(manifest, repo / "local_manifests/sagit.xml")
        repo.rename(tree / ".repo")
    args = ["repo", "sync", "--no-manifest-update", "--fail-fast", f"-j{min(jobs, 4)}"]
    run([*args, "--network-only", "--current-branch", "--no-tags", "--no-clone-bundle",
         "--retry-fetches=4", *TUNED_HEADS], tree)
    run([*args, "--local-only"], tree)


def sync(tree, manifest, scripts, jobs, depth=None, seed_id=None):
    if seed_id is not None:
        require(not any(tree.iterdir()), "复用缓存不能覆盖已有工作树")
    patches = [scripts / "apply_patches.sh", "--root", tree]
    local = tree / ".repo/local_manifests/sagit.xml"
    require(not local.is_symlink(), "拒绝覆盖清单符号链接")
    if local.exists():
        require(local.read_bytes() == manifest.read_bytes(), "已同步的清单与检查点不同")
        if (tree.parent / "synced").exists():
            if (tree.parent / fixes.STATE).exists():
                fixes.reconcile(tree, scripts.parent / "patches", (), reverse=True)
            run([*patches, "--reverse"], tree)
            (tree.parent / "synced").unlink()
    init_args = ["repo", "init", "-u", ORIGIN, "-b", "seventeen", "--git-lfs"]
    sync_args = ["repo", "sync", "--current-branch", "--fail-fast", f"-j{min(jobs, 4)}"]
    if depth == 1:
        # Explicit revisions are still fetched. Avoid unrelated tags and
        # clone bundles, and let repo reuse verified SHA pins on retries.
        init_args += ["--depth=1", "--no-clone-bundle"]
        sync_args += ["--no-tags", "--no-clone-bundle", "--optimized-fetch", "--retry-fetches=4"]
    if seed_id is not None:
        seed_checkout(tree, manifest, jobs, seed_id)
    else:
        run(init_args, tree)
    local.parent.mkdir(exist_ok=True)
    require(not any(p != local for p in local.parent.glob("*.xml")),
            "存在其他 local_manifests，拒绝合并")
    if not local.exists():
        shutil.copyfile(manifest, local)
    if seed_id is None:
        run(sync_args, tree)
    else:
        locked = manifest.parent / "seed.xml"
        run(["repo", "manifest", "-r", "-o", locked], tree)
        check_seed_manifest(tree.parent.parent / "releases/baseline/manifest.xml", locked)
    check_projects(tree, manifest)
    check_gms_lfs(tree)
    check_gpu(tree)
    run([*patches, "--check"], tree)
    (tree.parent / "synced").touch()
    run(patches, tree)
    run([sys.executable, scripts / "check_partitions.py", "--root", tree], tree)


def uses_walleye(profile, patches):
    graphics = [f for f in patches if f.name.startswith(("0109-", "0110-", "0113-"))]
    if not graphics:
        return False
    require(profile == "tuned" and [f.name for f in graphics] ==
            ["0109-walleye-adreno-490.patch", "0110-sagit-vulkan-adreno.patch",
             "0113-nativewindow-version-vendor-stubs.patch"]
            and all(f.layer == fixes.TUNED_DIRECTORY.name for f in graphics),
            "walleye 图形补丁缺失或跨分支")
    require(digest(sagit_graphics.MANIFEST).encode() in graphics[0].data,
            "图形库清单与补丁记录不符")
    return True


def prepare(tree, manifest, scripts, result, jobs, depth, resume, profile="baseline", seed_id=None):
    controller, current = fixes.committed(CONTROL, profile)
    if resume:
        local = tree / ".repo/local_manifests/sagit.xml"
        require((tree.parent / "synced").is_file() and not (tree.parent / "synced").is_symlink()
                and not local.is_symlink() and not (tree / ".repo/local_manifest.xml").exists()
                and list(local.parent.glob("*.xml")) == [local]
                and local.read_bytes() == manifest.read_bytes(), "缺少完整同步记录或本地清单不匹配")
        main = tree / ".repo/manifest.xml"
        if main.is_symlink():
            require(main.resolve() == tree / ".repo/manifests/default.xml", "不是默认上游清单")
        else:
            nodes = list(ET.parse(main).getroot())
            require(len(nodes) == 1 and nodes[0].tag == "include"
                    and nodes[0].get("name") == "default.xml", "上游清单入口不符")
        check_gms_lfs(tree)
        check_gpu(tree)
    else:
        sync(tree, manifest, scripts, jobs, depth, seed_id)
    declared = result.parent / "declared.xml"
    locked = result / "manifest.xml"
    run(["repo", "manifest", "-o", declared], tree)
    run(["repo", "manifest", "-r", "-o", locked], tree)
    originals = scripts.parent / "patches"
    graphics = set()
    if uses_walleye(profile, current):
        graphics = sagit_graphics.stage(tree, offline=resume)
        print(f"已校验 {len(graphics)} 份独立 walleye 图形库输入", flush=True)
    fixes.audit(tree, declared, locked, current, originals, jobs, resume, graphics=graphics)
    report = fixes.reconcile(tree, originals, current)
    run([sys.executable, scripts / "check_partitions.py", "--root", tree], tree)
    return controller, report


def verify_inputs(tree, scripts, controller, report, profile="baseline"):
    current, patches = fixes.committed(CONTROL, profile)
    require(current == controller, "构建期间控制仓提交发生变化")
    applied = fixes.reconcile(tree, scripts.parent / "patches", patches, verify=True)
    require(applied == report, "签名前兼容补丁与本次构建不符")
    if uses_walleye(profile, patches):
        sagit_graphics.stage(tree, offline=True)
        product = tree / "out/target/product/sagit"
        sagit_graphics.verify_outputs(product)
        sagit_graphics.verify_properties((product / "vendor/build.prop").read_text().splitlines())


def baseline_identity(work):
    release = work / "releases/baseline"
    identity = check_release(release, "baseline", checkpoint("baseline"))
    info = json.loads((release / "release.json").read_text())
    _, current = fixes.committed(CONTROL)
    if current or "phase5" in info:
        require(info.get("phase5", {}).get("series_sha256") == fixes.fingerprint(current),
                "兼容补丁已变更，请重新编译并实机验收基线")
    return identity


def confirm(work):
    identity = baseline_identity(work)
    require(sys.stdin.isatty(), "真机验收需要用户在交互式终端确认")
    print("仅在刷入这份基线完整系统并通过真机验证后确认。仅临时启动 boot.img 不算通过。")
    print(f"基线清单 SHA-256 {identity}")
    for item in ("开机进入桌面", "Wi-Fi 连接及联网", "触控", "声音播放"):
        require(input(f"已亲自确认 {item} 正常？输入 yes 继续 ").strip() == "yes", "未通过基线验收")
    require(input("输入上述哈希的前 12 位绑定此基线 ").strip() == identity[:12], "基线指纹不符")
    approval = dict(sha256=identity, boot=True, wifi=True, touch=True, audio=True,
                    time=dt.datetime.now(dt.timezone.utc).isoformat())
    temporary = work / ".confirmation.tmp"
    with temporary.open("x") as stream:
        json.dump(approval, stream)
    temporary.replace(work / "baseline-confirmed.json")
    print("已记录本次真机确认。重建基线后须重新确认。")


def check_confirmation(work):
    marker = work / "baseline-confirmed.json"
    require(marker.is_file() and not marker.is_symlink(), "缺少基线真机验收，请先运行 build_wsl2.sh confirm")
    approval = json.loads(marker.read_text())
    identity = baseline_identity(work)
    require(approval.get("sha256") == identity and
            all(approval.get(k) is True for k in ("boot", "wifi", "touch", "audio")),
            "缺少与当前基线匹配的真机确认")
    return identity


def build(profile, work, keys, jobs, initialize, depth=None, resume=False, seed=False):
    require(not seed or (profile == "tuned" and depth == 1 and not resume),
            "--seed-baseline 仅用于首次 tuned --depth=1 构建")
    if profile == "tuned":
        accepted = check_confirmation(work)
        require(not initialize, "调优版必须沿用基线密钥")
        require(digest(keys / "releasekey.x509.pem") ==
                digest(work / "releases/baseline/releasekey.x509.pem"), "与基线 OTA 签名证书不符")
    commit = checkpoint(profile)
    stage = work / profile
    require(ext4(stage) == stage, f"工作路径不应重定向 {stage}")
    if resume:
        require((stage / "checkpoint").is_file() and (stage / "synced").is_file(),
                "--resume 需要已经完整同步的同一工作区")
    stage.mkdir(exist_ok=True)
    marker = stage / "checkpoint"
    require(not marker.is_symlink(), "检查点不能是符号链接")
    if not marker.exists():
        require(not any(stage.iterdir()), f"拒绝接管非空目录 {stage}")
        marker.write_text(commit)
    require(marker.read_text() == commit, "标签提交已改变，请使用新的工作区")
    tree = stage / "source"
    for path in (tree, tree / ".repo", tree / ".repo/local_manifests", tree / "out",
                 work / "releases"):
        require(ext4(path) == path, f"工作路径不应重定向 {path}")
    tree.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=stage) as temp:
        scratch = Path(temp)
        manifest = snapshot(profile, commit, scratch)
        scripts = scratch / "scripts"
        result = scratch / "result"
        result.mkdir()
        controller, report = prepare(tree, manifest, scripts, result, jobs, depth, resume,
                                     profile=profile, seed_id=accepted if seed else None)
        if profile == "baseline":
            (work / "baseline-confirmed.json").unlink(missing_ok=True)
        log = stage / f"build-{dt.datetime.now():%Y%m%d-%H%M%S}.log"
        print(f"构建日志 {log}", flush=True)
        with log.open("x") as stream:
            run(["bash", "-c", COMPILE, "sagit-build", str(jobs)], tree,
                stdout=stream, stderr=subprocess.STDOUT)
        product = tree / "out/target/product/sagit"
        run([sys.executable, scripts / "check_partitions.py", "--root", tree,
             "--product-out", product], tree)
        if profile == "tuned":
            require(check_confirmation(work) == accepted, "构建期间基线验收发生变化")
        verify_inputs(tree, scripts, controller, report, profile=profile)
        sign_release(tree, product, keys, result, scripts, profile, commit, initialize, controller, report)
        destination = work / "releases" / profile
        destination.parent.mkdir(exist_ok=True)
        if destination.exists():
            destination.rename(destination.with_name(f"{profile}-{dt.datetime.now():%Y%m%d-%H%M%S-%f}"))
        result.rename(destination)
        print(f"验证完成，产物目录 {destination}")
        print("产物清单 SHA-256", digest(destination / "release.json"))
        if profile == "baseline":
            print("已停在基线门控。请先完成真机验证，再单独运行 build_wsl2.sh confirm。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["setup", "baseline", "confirm", "tuned", *TAGS.values()])
    parser.add_argument("--work", type=Path, default=Path.home() / "pixelos-17")
    parser.add_argument("--keys", type=Path, default=Path.home() / ".sagit-release-keys")
    parser.add_argument("--install", action="store_true", help="install Ubuntu packages during setup")
    parser.add_argument("--init-keys", action="store_true", help="create missing release keys for baseline")
    parser.add_argument("--depth", type=int, choices=[1],
                        help="request shallow Git history for every project, with complete source files")
    parser.add_argument("--resume", action="store_true", help="verify the synchronized tree and rebuild offline")
    parser.add_argument("--seed-baseline", action="store_true",
                        help="copy local Git caches from the approved shallow baseline for initial tuned sync")
    args = parser.parse_args()
    action = {v: k for k, v in TAGS.items()}.get(args.action, args.action)
    require(not args.install or action == "setup", "--install 仅用于 setup")
    require(not args.init_keys or action == "baseline", "--init-keys 仅用于基线")
    require(args.depth is None or action in TAGS, "--depth=1 仅用于 baseline 或 tuned 构建")
    require(not args.resume or action in TAGS, "--resume 仅用于 baseline 或 tuned 构建")
    require(not args.seed_baseline or action == "tuned", "--seed-baseline 仅用于 tuned 构建")
    check_host()
    import fcntl
    # WSL appends Windows tools and directories containing spaces by default.
    os.environ["PATH"] = os.pathsep.join(
        path for path in os.environ["PATH"].split(os.pathsep)
        if path.startswith("/") and not path.startswith("/mnt/") and " " not in path)
    os.umask(0o077)
    for root in (Path.home(), CONTROL):
        ext4(root)
    work, keys = ext4(args.work), ext4(args.keys)
    for path in (CONTROL, keys):
        require(not (path.is_relative_to(work) or work.is_relative_to(path)),
                "工作区、密钥和控制库需分别存放")
    require(not (keys.is_relative_to(CONTROL) or CONTROL.is_relative_to(keys)), "密钥不能存入控制库")
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".sagit.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "confirm":
            confirm(work)
            return
        jobs = resource_jobs(disk_budget(work, action, args.resume), Path("/proc/meminfo").read_text(),
                             len(os.sched_getaffinity(0)))
        print(f"WSL2 环境检查通过，构建并发 {jobs}", flush=True)
        if args.install:
            run(["sudo", "apt-get", "update"], work)
            run(["sudo", "apt-get", "install", "-y", *PACKAGES], work)
        for cmd in ("git", "git-lfs", "repo", "openssl", "make", "zip", "unzip"):
            require(shutil.which(cmd), f"缺少 {cmd}，请先运行 setup_wsl2.sh --install")
        for name in list(os.environ):
            if name.startswith(("OUT_DIR", "ANDROID_", "TARGET_", "SOONG_", "NINJA_", "GIT_",
                                "KERNEL_", "CUSTOM_", "BUILD_", "LINEAGE_")) or name in (
                    "DIST_DIR", "MAKEFLAGS", "USE_LEFTOVERS", "BASH_ENV", "TOP", "JAVA_HOME"):
                os.environ.pop(name)
        os.environ.update(TMPDIR=str(work), LANG="C.UTF-8", LC_ALL="C.UTF-8",
                          GIT_TERMINAL_PROMPT="0")
        if args.resume:
            os.environ.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file")
        for key in ("user.name", "user.email"):
            require(output("git", "config", "--get", key, cwd=work), f"缺少 git {key}")
        check_lfs_filters(work)
        if action != "setup":
            build(action, work, keys, jobs, args.init_keys, args.depth, args.resume, args.seed_baseline)


if __name__ == "__main__":
    try:
        main()
    except (OSError, EOFError, BadZipFile, ET.ParseError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        sys.exit(f"WSL2 操作已停止，保留现场。{error}")
