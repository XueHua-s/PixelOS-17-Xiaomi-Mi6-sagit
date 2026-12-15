#!/usr/bin/env python3
"""Offline Stage A checks. Never sync the platform or build images here."""
from collections import Counter
from pathlib import Path
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import check_platform
import check_policy
import prepare_refs

ROOT = Path(__file__).resolve().parents[1]
REPOS = ROOT / "repos"
REF = REPOS / "ref"
COMMON = REPOS / "device/xiaomi/msm8998-common"
SAGIT = COMMON.with_name("sagit")
KERNEL = REPOS / "kernel/xiaomi/msm8998"
GMS = "vendor/pixel/gms"
PROJECTS = {
    "external/freetype": "android_external_freetype",
    "frameworks/base": "android_frameworks_base",
    "system/memory/lmkd": "android_system_memory_lmkd",
    "system/sepolicy": "android_system_sepolicy",
    "system/logging": "android_system_logging",
    "system/vold": "android_system_vold",
    "vendor/lineage": "android_vendor_lineage",
    "system/bpf": "android_system_bpf",
    "system/core": "android_system_core",
    "packages/modules/Connectivity": "android_packages_modules_Connectivity",
    "vendor/qcom/opensource/power": "android_vendor_qcom_opensource_power",
    GMS: "proprietary_vendor_pixel_gms-17",
}


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def run(*args, cwd=ROOT, **kwargs):
    return subprocess.run(args, cwd=cwd, check=True, text=True, **kwargs)


def git(repo, *args):
    return run("git", *args, cwd=repo, stdout=subprocess.PIPE).stdout.strip()


def files(repo):
    paths = git(repo, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    return [repo / p for p in paths.split("\0") if p and (repo / p).is_file()]


def parse_files(paths):
    counts = Counter()
    makefiles, java = [], []
    for path in paths:
        ext = path.suffix
        if ext == ".xml":
            ET.parse(path)
        elif ext in (".json", ".dependencies"):
            json.loads(path.read_text())
        elif ext in (".yaml", ".yml"):
            import yaml
            list(yaml.safe_load_all(path.read_text()))
        elif ext in (".bp", ".mk") or path.name == "Makefile":
            makefiles.append(path)
        elif ext in (".sh", ".bash"):
            run("bash", "-n", path)
        elif ext == ".rs":
            run("rustfmt", "--edition", "2021", "--emit", "stdout", path, stdout=subprocess.DEVNULL)
        elif ext == ".java":
            java.append(path)
        elif ext == ".py":
            ast.parse(path.read_text(), filename=str(path))
        else:
            continue
        counts[ext] += 1
    if java:
        run("java", ROOT / "tools/ParseJava.java", *java)
    if makefiles:
        env = dict(os.environ, GOPROXY="off", GOWORK="off", GOTOOLCHAIN="local")
        env.pop("GOROOT", None)
        run("go", "run", "-mod=readonly", ".", *makefiles,
            cwd=ROOT / "tools/androidsyntax", env=env)
    print("Syntax:", dict(counts), flush=True)


def manifest(checkpoint):
    default = ET.parse(ROOT / "default.xml").getroot()
    require(default.find("default").get("revision") == "refs/tags/android-17.0.0_r1",
            "unexpected PixelOS release")
    projects = {}
    documents = [default, *(ET.parse(ROOT / node.get("name")).getroot()
                             for node in default.findall("include")),
                 ET.parse(ROOT / "local_manifests/sagit.xml").getroot()]
    for doc in documents:
        for node in doc:
            name = node.get("name")
            path = node.get("path", name)
            if node.tag == "remove-project":
                projects = {p: n for p, n in projects.items() if n.get("name") != name}
            elif node.tag == "project":
                require(path not in projects, f"duplicate manifest path {path}")
                projects[path] = node
            elif node.tag == "extend-project":
                require(path in projects and projects[path].get("name") == name,
                        f"missing extend-project target {name} at {path}")
                projects[path].attrib.update(node.attrib)
    for path in ("device/xiaomi/sagit", "device/xiaomi/msm8998-common", "kernel/xiaomi/msm8998"):
        node = projects[path]
        require(node.get("name") == "XueHua-s/android_" + path.replace("/", "_")
                and node.get("revision") == "refs/tags/" + checkpoint, path)
    for name in ("sagit", "msm8998-common"):
        node = projects["vendor/xiaomi/" + name]
        require(node.get("name") == "TheMuppets/proprietary_vendor_xiaomi_" + name
                and node.get("revision") == "lineage-22.2", name)
    for path in ("hardware/xiaomi", "hardware/qcom-caf/msm8998/audio",
                 "hardware/qcom-caf/msm8998/media", "hardware/qcom-caf/msm8998/display"):
        require(path in projects, f"missing {path}")
    inputs = {**PROJECTS, "vendor/custom": "android_vendor_custom"}
    for path in ("frameworks/base", "system/fs/fs_mgr"):
        name = "android_" + path.replace("/", "_")
        require(projects[path].get("revision") == prepare_refs.INPUTS[name]["sha"],
                f"unexpected API version for {path}")
    for path, ref in inputs.items():
        revision = git(REF / ref, "rev-parse", "HEAD")
        require(projects[path].get("revision") == revision, f"base not pinned for {path}")
    print(f"Manifest: {len(projects)} unique paths, patch inputs pinned", flush=True)


def kconfig(path):
    entries = re.findall(r"^(?:# )?(CONFIG_\w+)(?:=(.+)| is not set)$", path.read_text(), re.M)
    require(entries, f"empty Kconfig {path}")
    return {key: value or "n" for key, value in entries}


def kernel():
    if sys.platform == "darwin":
        mount = Path("/Volumes/sagit-kernel")
        require(KERNEL.resolve() == mount / "android_kernel_xiaomi_msm8998" and mount.is_mount(),
                "kernel must reside on the sagit-kernel volume")
        require(not (KERNEL / "aRch").exists(), "case-insensitive kernel checkout")
    board = re.sub(r"\\\n", " ", (COMMON / "BoardConfigCommon.mk").read_text())
    flags, = re.findall(r"^TARGET_KERNEL_ADDITIONAL_FLAGS\s*\+=([^#\n]+)", board, re.M)
    require(flags.split() == ["CROSS_COMPILE=aarch64-linux-gnu-", "CROSS_COMPILE_ARM32=arm-linux-gnueabi-"],
            "unexpected kernel compiler triples")
    with tempfile.TemporaryDirectory(dir=KERNEL / ".git", prefix="audit-") as output:
        # Only the host Kconfig parser runs. No boot or kernel image is built.
        run("make", "-s", f"O={output}", "ARCH=arm64", *flags.split(), "LLVM=1", "LLVM_IAS=1", "HOSTCC=clang",
            "sagit_defconfig", cwd=KERNEL)
        actual = kconfig(Path(output) / ".config")
    base = COMMON / "vintf/p/android-4.4"
    expected = kconfig(base / "android-base.config")
    expected.update(kconfig(base / "android-base-arm64.config"))
    required = """CGROUPS CGROUP_BPF CPUSETS PSI MEMCG MEMCG_SWAP MEMBARRIER BLK_CGROUP
        ANDROID_BINDER_IPC FUSE_FS F2FS_FS F2FS_FS_XATTR F2FS_FS_SECURITY F2FS_FS_ENCRYPTION
        FS_ENCRYPTION CRYPTO_AES CRYPTO_XTS CRYPTO_CTS BPF BPF_SYSCALL BPF_JIT BPF_JIT_ALWAYS_ON BPF_UNPRIV_DEFAULT_OFF BPF_EVENTS ANDROID_BINDERFS
        NETFILTER_XT_MATCH_BPF NET_CLS_BPF NET_ACT_BPF SECURITY_SELINUX
        CGROUP_FREEZER SWAP ZRAM ZRAM_DEF_COMP_LZ4 CRYPTO_LZ4 CRYPTO_ZSTD ZSTD_COMPRESS
        ZSTD_DECOMPRESS BOEFFLA_WL_BLOCKER VM_EVENT_COUNTERS
        THERMAL_MONITOR THERMAL_TSENS8974 CPU_THERMAL QCOM_THERMAL_LIMITS_DCVS
        CPU_FREQ_DEFAULT_GOV_SCHEDUTIL CPU_FREQ_GOV_SCHEDUTIL SCHED_TUNE CPU_BOOST
        IOSCHED_BFQ DEFAULT_BFQ SCHED_HMP QCOM_KGSL SAGIT_THERMAL_VOTE SAGIT_GAME_VOTE PROCESS_RECLAIM ADRENO_IDLER TCP_CONG_CUBIC
        TCP_CONG_BBR DEFAULT_BBR NET_SCH_FQ NET_SCH_FQ_CODEL NET_SCH_DEFAULT_FQ_CODEL"""
    expected.update({"CONFIG_" + option: "y" for option in required.split()})
    expected.update({"CONFIG_" + opt: "n" for opt in
                     ("SCSI_MQ_DEFAULT", "PSI_DEFAULT_DISABLED", "LTO_CLANG", "LTO", "CC_OPTIMIZE_FOR_PERFORMANCE_O3",
                      "SCHED_WALT", "ANDROID_LOW_MEMORY_KILLER")})
    expected.update({"CONFIG_DEFAULT_IOSCHED": '"bfq"', "CONFIG_DEFAULT_TCP_CONG": '"bbr"'})
    mismatches = [f"{k} expected {v}, got {actual.get(k, 'n')}" for k, v in expected.items()
                  if actual.get(k, "n") != v]
    require(not mismatches, "\n".join(mismatches))
    for flag in ("binder", "hwbinder", "vndbinder"):
        require(flag in actual["CONFIG_ANDROID_BINDER_DEVICES"].strip('"').split(","), flag)
    for name in ("BINDER_FREEZE", "BINDER_GET_FROZEN_INFO", "BINDER_ENABLE_ONEWAY_SPAM_DETECTION"):
        require(name in (KERNEL / "drivers/android/binder.c").read_text(), f"missing binder {name}")
    require("register_filesystem(&cgroup2_fs_type)" in (KERNEL / "kernel/cgroup.c").read_text(),
            "missing cgroup2 registration")
    for path, name in (("kernel/cgroup.c", '"cpuset_v2_mode"'),
                       ("kernel/cpuset.c", "CGRP_ROOT_CPUSET_V2_MODE"),
                       ("mm/memcontrol.c", "memory_stat_show")):
        require(name in (KERNEL / path).read_text(), f"missing {name} in {path}")
    f2fs = (KERNEL / "fs/f2fs/file.c").read_text()
    vold = (REF / "android_system_vold/KeyUtil.cpp").read_text()
    for name in ("FS_IOC_ADD_ENCRYPTION_KEY", "FS_IOC_GET_ENCRYPTION_KEY_STATUS",
                 "FS_IOC_REMOVE_ENCRYPTION_KEY"):
        require(name in vold and f"case {name}:" in f2fs, f"missing F2FS ioctl {name}")
    lpm = (KERNEL / "kernel/bpf/lpm_trie.c").read_text()
    require(".map_get_next_key" in lpm and "trie_get_next_key" in lpm and
            "-ENOTSUPP" not in lpm, "incomplete prefix map support")
    version = re.findall(r"^(?:VERSION|PATCHLEVEL|SUBLEVEL)\s*=\s*(\d+)$",
                         (KERNEL / "Makefile").read_text(), re.M)
    require(".".join(version) == ET.parse(base / "android-base-conditional.xml").getroot().get("minlts"),
            "check 4.4 minlts against the kernel version")
    print(f"Kconfig: {len(expected)} effective FCM, kernel and device settings checked", flush=True)


def key_lifecycle():
    # Include the actual v1 ioctl structs and code, substituting VFS operations.
    # Keep even these short-lived test objects on the case-sensitive volume.
    uapi = (KERNEL / "include/uapi/linux/fs.h").read_text()
    start = uapi.index("#define FS_MAX_KEY_SIZE")
    end = uapi.index("#define FS_IOC_ADD_ENCRYPTION_KEY", start)
    descriptor, = re.findall(r"^#define FS_KEY_DESCRIPTOR_SIZE.*$", uapi, re.M)
    src = (KERNEL / "fs/crypto/legacy_keyring.c").read_text()
    with tempfile.TemporaryDirectory(dir=KERNEL / ".git", prefix="keytest-") as tmp:
        host = Path(tmp)
        (host / "key_api.h").write_text(descriptor + "\n" + uapi[start:end])
        (host / "legacy_keyring.inc").write_text(re.sub(r"^#include .*", "", src, flags=re.M))
        run("clang", "-std=gnu11", "-Wall", "-Werror", "-I", host,
            "-fsanitize=undefined,bounds", "-fno-sanitize-recover=all",
            ROOT / "tools/fscrypt/test.c", "-o", host / "test",
            cwd=host, env=dict(os.environ, TMPDIR=tmp))
        run(host / "test", cwd=host, timeout=15)
    print("FBE v1 key lifecycle passed under UBSan with simulated VFS operations", flush=True)


def device():
    run(sys.executable, ROOT / "scripts/check_partitions.py", "--root", REPOS)
    mini = (REF / "android_vendor_custom/config/common_mini_phone.mk").read_text()
    require("vendor/lineage/config/common_mini_phone.mk" in mini and
            "vendor/custom/config/common.mk" in mini, "broken product inheritance")
    require("include vendor/custom/config/pixel.mk" in
            (REF / "android_vendor_custom/config/common.mk").read_text(), "missing Pixel config")
    pixel = (REF / "android_vendor_custom/config/pixel.mk").read_text()
    for name in ("gms", "launcher"):
        require(f"vendor/pixel/{name}/products/{name}.mk" in pixel, f"missing Pixel {name}")
    require("vendor/pixel/gms/common/common-vendor.mk" in
            (REF / PROJECTS[GMS] / "products/gms.mk").read_text(), "missing GMS product")
    common = (COMMON / "msm8998.mk").read_text()
    board = (COMMON / "BoardConfigCommon.mk").read_text()
    for text in ("PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := true",
                 "framework_compatibility_matrix.5.xml", "fstab.qcom.ramdisk"):
        require(text in common, text)
    for text in ("TARGET_USERIMAGES_USE_F2FS := true", "TARGET_KERNEL_CLANG_VERSION := r563880c",
                 "KERNEL_LTO := none"):
        require(text in board, text)
    require("-O3" not in board and "SELINUX_IGNORE_NEVERALLOWS" not in board,
            "unsupported baseline override")
    xsd = REF / "libvintf/xsd"
    for schema, path in (("halManifest/hal_manifest.xsd", "manifest.xml"),
                         ("compatibilityMatrix/compatibility_matrix.xsd", "vintf/compatibility_matrix.5.xml")):
        run("xmllint", "--nonet", "--noout", "--schema", xsd / schema, COMMON / path)
    level = ET.parse(COMMON / "manifest.xml").getroot().get("target-level")
    matrix = ET.parse(COMMON / "vintf/compatibility_matrix.5.xml").getroot()
    require(level == matrix.get("level") == "5" and matrix.findall("hal"), "missing FCM 5")
    fstab = (COMMON / "rootdir/etc/fstab.qcom").read_text()
    rows = [line.split("#")[0].split() for line in fstab.splitlines() if line.split("#")[0].strip()]
    require(all(len(row) == 5 for row in rows), "malformed Android fstab")
    data, = [row for row in rows if row[1] == "/data"]
    require(data[2] == "f2fs" and "fileencryption=aes-256-xts:aes-256-cts:v1" in data[4].split(",")
            and "formattable" not in data[4],
            "unexpected userdata or destructive fallback")
    for repo in (SAGIT, COMMON):
        for deps in json.loads((repo / "lineage.dependencies").read_text()):
            require(deps["target_path"] in (ROOT / "local_manifests/sagit.xml").read_text(),
                    f"missing {deps['target_path']}")
        for source in repo.rglob("*.mk"):
            for rel in re.findall(r"\$\(LOCAL_PATH\)/([^:\s]+):", source.read_text()):
                require((repo / rel).is_file(), f"{source}: missing copy source {rel}")


def gms_packages(project, minimal):
    # Evaluate the actual GMS package list up to the separate RRO include.
    content = (project / "common/common-vendor.mk").read_text()
    marker = "include vendor/pixel/gms/common/overlays.mk"
    require(content.count(marker) == 1, "review new upstream GMS layout")
    mk = content.split(marker)[0] + "\nshow:\n\t@echo $(PRODUCT_PACKAGES)\n"
    result = run("make", "-rsf", "-", f"SAGIT_MINIMAL_GMS={minimal}", "show",
                 cwd=project, input=mk, stdout=subprocess.PIPE)
    return set(result.stdout.split())


def patches(extra_check=None):
    # Copy only the local sparse checkouts. Never materialize omitted blobs,
    # mutate reference indexes or let Git contact a promisor remote.
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp)
        env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file",
                   PYTHONDONTWRITEBYTECODE="1")
        for path, ref in PROJECTS.items():
            shutil.copytree(REF / ref, tree / path, symlinks=True)
        original = gms_packages(tree / GMS, "false")
        script = ROOT / "scripts/apply_patches.sh"
        for arg in (["--check"], [], []):
            run(script, "--root", tree, *arg, env=env, stdout=subprocess.PIPE)
        changed = []
        for path in PROJECTS:
            repo = tree / path
            names = git(repo, "diff", "--cached", "--name-only").splitlines()
            require(names, f"missing patch for {path}")
            run("git", "diff", "--cached", "--check", cwd=repo, env=env)
            changed.extend(repo / f for f in names if (repo / f).is_file())
        parse_files(changed)
        check_platform.check(tree)
        if extra_check:
            extra_check(tree)
        minimal = gms_packages(tree / GMS, "true")
        require(original == gms_packages(tree / GMS, "false"), "changed non-sagit GMS")
        require(minimal == original - {"Maps", "Photos", "PrebuiltGmail"}
                and {"Phonesky", "GoogleServicesFramework", "PrebuiltGmsCoreVic_MapsDynamite",
                     "GoogleDialer", "SetupWizardPrebuilt_versioned"} <= minimal, "GMS regression")
        run(script, "--root", tree, "--reverse", env=env, stdout=subprocess.PIPE)
        for path in PROJECTS:
            run("git", "diff", "--quiet", "HEAD", cwd=tree / path, env=env)
        print(f"Patches: check, apply twice and reverse passed for {len(changed)} files", flush=True)


def run_checks(checkpoint, extra_check, kernel_check):
    os.environ.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="file", PYTHONDONTWRITEBYTECODE="1")
    prepare_refs.verify()
    for repo in (ROOT, SAGIT, COMMON, KERNEL):
        run("git", "diff", "--check", "HEAD", cwd=repo)
        leftovers = git(repo, "ls-files", "--cached", "--others", "--exclude-standard", "*.rej", "*.orig")
        require(not leftovers, f"unresolved rejects in {repo}: {leftovers}")
    parse_files(files(ROOT) + files(SAGIT) + files(COMMON))
    manifest(checkpoint)
    device()
    kernel()
    run("bash", ROOT / kernel_check, KERNEL)
    key_lifecycle()
    check_policy.main()
    run(sys.executable, "-B", "-m", "unittest", "discover", "-b", "-s", "tests")
    patches(extra_check)
