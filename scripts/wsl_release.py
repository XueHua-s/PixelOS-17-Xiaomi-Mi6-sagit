"""Build and verify a non-A/B sagit OTA in the controller's private scratch area."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from zipfile import ZipFile
import zlib

from check_partitions import LIMITS
from flash_sagit import TAGS, digest, ota_name, release_files, require

IMAGES = ("boot.img", "recovery.img", "vendor.img", "system.img")
TZ = "TZ.BF.4.0.6-00178"
KERNEL = "4.4.302"
FCM = "SYSTEM/etc/vintf/compatibility_matrix.5.xml"
MAX_FUTURE_SKEW_SECONDS = 300


def properties(data):
    return dict(line.split("=", 1) for line in data.decode().splitlines()
                if "=" in line and not line.startswith("#"))


def check_target(tf):
    info = properties(tf.read("META/misc_info.txt"))
    require(info.get("allow_non_ab") == "true" and info.get("ab_update") != "true"
            and info.get("use_dynamic_partitions") != "true", "不符合静态非 A/B 布局")
    names = set(tf.namelist())
    require({f"IMAGES/{name}" for name in IMAGES} <= names
            and "META/dynamic_partitions_info.txt" not in names
            and not any(f"IMAGES/{name}.img" in names for name in (
                "super", "super_empty", "product", "system_ext", "vendor_boot", "init_boot")),
            "target-files 镜像缺失或含非预期分区")
    require(tf.getinfo("IMAGES/boot.img").file_size <= LIMITS["boot"], "boot.img 超出分区")
    # check_target_files_vintf can report success without checking the
    # framework or the kernel if its flag or either input file is absent.
    require(info.get("vintf_enforce") == "true" and
            {FCM, "META/kernel_version.txt", "META/kernel_configs.txt"} <= names,
            "VINTF 未启用或缺少 FCM 5、内核元数据")
    version = tf.read("META/kernel_version.txt").decode().strip()
    require(re.fullmatch(re.escape(KERNEL) + r"(?:[-+][A-Za-z0-9_.+-]*)?", version)
            and re.search(rb"^CONFIG_\w+=[^\r\n]+", tf.read("META/kernel_configs.txt"), re.M),
            f"预期 Linux {KERNEL} 和非空内核配置，实际版本 {version!r}")
    matrix = ET.fromstring(tf.read(FCM))
    require(matrix.tag == "compatibility-matrix" and matrix.get("type") == "framework"
            and matrix.get("level") == "5"
            and any(kernel.get("version") == KERNEL and kernel.find("config/key") is not None
                    for kernel in matrix.findall("kernel")),
            f"FCM 5 缺少 Linux {KERNEL} 的配置约束")
    board = tf.read("OTA/android-info.txt").decode().splitlines()
    require("require version-trustzone=" + TZ in board and "require version-firmware=9.5.16" in board,
            "缺少 sagit 固件约束")
    return info


def entries(tf, name):
    for line in tf.read(f"META/{name}.txt").decode().splitlines():
        parts = shlex.split(line, comments=True)
        if parts:
            yield dict(part.split("=", 1) for part in parts)


def key_alias(value):
    return hashlib.sha256(value.encode()).hexdigest()[:20]


def key_plan(tf, info, tree, keys):
    default = info.get("default_system_dev_certificate", "build/make/target/product/security/testkey")
    standard = {"testkey": "releasekey", "devkey": "releasekey"}
    for name in ("media", "shared", "platform", "networkstack", "sdk_sandbox", "bluetooth"):
        standard[name] = name
    certs = {str(Path(default).parent / name): label for name, label in standard.items()}
    certs[default] = "releasekey"
    payloads = {}
    args = ["-o", "-d", str(keys)]

    def certificate(value):
        require(value.endswith(".x509.pem"), f"未知证书格式 {value}")
        src = value.removesuffix(".x509.pem")
        return certs.setdefault(src, "cert-" + key_alias(src))

    for item in entries(tf, "apkcerts"):
        if item["certificate"] not in {"PRESIGNED", "EXTERNAL"}:
            certificate(item["certificate"])
    for item in entries(tf, "apexkeys"):
        if item["container_certificate"] == "PRESIGNED":
            continue
        name = item["name"]
        cert = certificate(item["container_certificate"])
        args += ["-e", f"{name}={keys / cert}"]
        if item["private_key"] == "PRESIGNED":
            continue
        pub = tree / item["public_key"]
        with pub.open("rb") as stream:
            bits = int.from_bytes(stream.read(4), "big")
        require(bits in {2048, 4096, 8192}, f"无法识别 APEX RSA 公钥 {pub}")
        payload = keys / ("payload-" + key_alias(item["private_key"]) + ".pem")
        require(payloads.setdefault(payload, bits) == bits, "同一 APEX 密钥的位宽不一致")
        args += ["--extra_apex_payload_key", f"{name}={payload}"]
    for src, label in sorted(certs.items()):
        args += ["-k", f"{src}={keys / label}"]
    return args, set(certs.values()), payloads


def ensure_key(keys, prefix, bits, initialize, payload=False):
    targets = [prefix] if payload else [keys / (prefix + ext) for ext in (".pk8", ".x509.pem")]
    for target in targets:
        require(not target.is_symlink(), f"拒绝使用符号链接密钥 {target}")
    if all(target.is_file() and target.stat().st_size > 0 for target in targets):
        return
    require(initialize and not any(target.exists() for target in targets),
            f"缺少完整密钥 {prefix}。请恢复原密钥或首次基线构建使用 --init-keys")
    with tempfile.TemporaryDirectory(dir=keys) as temp:
        pem = Path(temp) / "key.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
                        f"rsa_keygen_bits:{bits}", "-out", pem], check=True)
        if payload:
            os.link(pem, targets[0])
            return
        pk8, cert = Path(temp) / "key.pk8", Path(temp) / "key.x509.pem"
        subprocess.run(["openssl", "pkcs8", "-topk8", "-nocrypt", "-outform", "DER",
                        "-in", pem, "-out", pk8], check=True)
        subprocess.run(["openssl", "req", "-new", "-x509", "-sha256", "-days", "10000",
                        "-subj", "/CN=Sagit " + prefix + "/", "-key", pem, "-out", cert], check=True)
        os.link(pk8, targets[0])
        os.link(cert, targets[1])


def check_cpio(data):
    """Walk mkbootfs newc records without extracting device nodes or files."""
    pos = 0
    while True:
        header = data[pos:pos + 110]
        require(re.fullmatch(rb"070701[0-9a-fA-F]{104}", header), "ramdisk cpio 头错误或截断")
        size, namesize = int(header[54:62], 16), int(header[94:102], 16)
        end = pos + 110 + namesize
        following = ((end + 3) & ~3) + ((size + 3) & ~3)
        require(namesize > 1 and following <= len(data) and data[end - 1] == 0,
                "ramdisk cpio 条目错误或截断")
        if data[pos + 110:end] == b"TRAILER!!!\0":
            require(pos and size == 0 and not any(data[following:]), "ramdisk cpio 结尾错误")
            return
        pos = following


def boot_payloads(image):
    """Read sagit's v0 Image.gz-dtb and single gzip-compressed ramdisk."""
    require(4096 <= len(image) <= LIMITS["boot"], "boot.img 大小错误")
    magic, kernel, _, ramdisk, _, second, _, _, page, version, _ = struct.unpack_from("<8s10I", image)
    require(magic == b"ANDROID!" and version == 0 and page == 4096 and not second
            and kernel and ramdisk, "预期 sagit boot.img v0、4096 字节页且无 second")
    kernel_end = page + kernel
    start = (kernel_end + page - 1) & -page
    end = start + ramdisk
    require(((end + page - 1) & -page) == len(image) and not any(image[1632:page])
            and not any(image[kernel_end:start]) and not any(image[end:]), "boot.img 截断或有多余数据")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        cpio = decoder.decompress(image[start:end], LIMITS["boot"] + 1)
    except zlib.error as exc:
        raise ValueError("ramdisk gzip 损坏") from exc
    require(decoder.eof and not decoder.unused_data and len(cpio) <= LIMITS["boot"],
            "ramdisk gzip 截断、超限或有多余数据")
    check_cpio(cpio)
    return image[page:kernel_end], cpio


def check_ota(ota, result, now=None):
    metadata = properties(ota.read("META-INF/com/android/metadata"))
    require(metadata.get("pre-device") == "sagit" and metadata.get("ota-type") == "BLOCK"
            and metadata.get("post-build") and metadata.get("post-build-incremental")
            and metadata.get("ota-wipe") != "yes", "OTA 元数据不符合 sagit 完整包")
    stamp = metadata.get("post-timestamp", "")
    require(re.fullmatch(r"[0-9]{10}", stamp) and stamp == metadata["post-build-incremental"],
            "OTA 时间戳缺失、格式错误或与增量版本号不一致")
    ceiling = (int(time.time()) if now is None else int(now)) + MAX_FUTURE_SKEW_SECONDS
    require(int(stamp) <= ceiling,
            f"OTA 时间戳超前当前时间（可能 WSL2 时钟偏移）：{stamp} > {ceiling}")
    script = ota.read("META-INF/com/google/android/updater-script").decode()
    require("xiaomi.verify_trustzone" in script and TZ in script, "缺少固件检查")
    require(hashlib.sha256(ota.read("boot.img")).hexdigest() == digest(result / "boot.img"),
            "OTA 与独立 boot.img 不匹配")
    return metadata


def verify_signature(archive, certificate):
    # Android SignApk -w signs all bytes up to the ZIP comment length field.
    with archive.open("rb") as stream:
        stream.seek(-6, os.SEEK_END)
        offset, magic, length = struct.unpack("<HHH", stream.read(6))
        require(magic == 0xffff and 6 < offset <= length, "未检测到 OTA 整包签名")
        count = stream.tell() - length - 2
        require(count > 0, "OTA 签名长度错误")
        stream.seek(-offset, os.SEEK_END)
        der = archive.parent.parent / "signature.der"
        der.write_bytes(stream.read(offset - 6))
        stream.seek(0)
        with subprocess.Popen(["openssl", "cms", "-verify", "-binary", "-inform", "DER",
                               "-in", der, "-content", "/dev/stdin", "-nointern", "-certfile",
                               certificate, "-CAfile", certificate, "-purpose", "any",
                               "-out", os.devnull], stdin=subprocess.PIPE) as verify:
            while count > 0:
                chunk = stream.read(min(count, 1024 ** 2))
                require(chunk, "OTA 文件截断")
                verify.stdin.write(chunk)
                count -= len(chunk)
            verify.stdin.close()
            require(verify.wait() == 0, "OTA 整包签名校验失败")


def sign_release(tree, product, keys, result, scripts, profile, commit, initialize, controller, report):
    host = tree / "out/host/linux-x86"
    env = dict(os.environ, PATH=str(host / "bin") + os.pathsep + os.environ["PATH"])
    env["ANDROID_HOST_OUT"] = str(host)
    env["ANDROID_PRODUCT_OUT"] = str(product)
    env["ANDROID_BUILD_TOP"] = str(tree)
    scratch = result.parent
    source = product / "obj/PACKAGING/target_files_intermediates/lineage_sagit-target_files.zip"
    signed = scratch / "signed-target_files.zip"
    archive = result / ota_name(profile)
    with ZipFile(source) as tf:
        info = check_target(tf)
        original = tf.read("IMAGES/boot.img")
        require(hashlib.sha256(original).hexdigest() == digest(product / "boot.img"),
                "target-files 中的 boot.img 与本次构建不符")
        kernel, cpio = boot_payloads(original)
        del original
        args, certs, payloads = key_plan(tf, info, tree, keys)
    if initialize:
        keys.mkdir(parents=True, mode=0o700, exist_ok=True)
    require(keys.is_dir() and keys.stat().st_mode & 0o077 == 0, "请使用权限为 0700 的私有密钥目录")
    for name in sorted(certs):
        ensure_key(keys, name, 2048, initialize)
    for path, bits in payloads.items():
        ensure_key(keys, path, bits, initialize, payload=True)
    certificate = result / "releasekey.x509.pem"
    shutil.copyfile(keys / certificate.name, certificate)

    def tool(name, *options):
        print(f"执行 {name}", flush=True)
        subprocess.run([host / "bin" / name, "-p", host, *options], check=True, cwd=tree, env=env)

    tool("sign_target_files_apks", *args, source, signed)
    tool("check_target_files_vintf", signed)
    images = scratch / "IMAGES"
    images.mkdir()
    with ZipFile(signed) as tf:
        check_target(tf)
        require(properties(tf.read("SYSTEM/build.prop")).get("ro.build.tags") == "release-keys",
                "系统未切换 release-keys")
        with ZipFile(io.BytesIO(tf.read("SYSTEM/etc/security/otacerts.zip"))) as public:
            require(any(public.read(name).strip() == certificate.read_bytes().strip()
                        for name in public.namelist()), "系统未包含本地 OTA 证书")
        for name in IMAGES:
            with tf.open("IMAGES/" + name) as src, (images / name).open("xb") as dest:
                shutil.copyfileobj(src, dest, 1024 ** 2)
    subprocess.run([sys.executable, scripts / "check_partitions.py", "--root", tree,
                    "--product-out", images], check=True)
    # Host gzip and toybox can emit different streams for the same cpio.
    signed_kernel, signed_cpio = boot_payloads((images / "boot.img").read_bytes())
    require(signed_kernel == kernel, "签名后的 Image.gz-dtb 与本次构建不符")
    require(signed_cpio == cpio, "签名后的 ramdisk cpio 与本次构建不符")
    for name in ("boot.img", "recovery.img"):
        (images / name).rename(result / name)
    tool("ota_from_target_files", "-k", keys / "releasekey", signed, archive)
    verify_signature(archive, certificate)
    with ZipFile(archive) as ota:
        metadata = check_ota(ota, result)
        if profile == "tuned":
            import sagit_graphics
            sagit_graphics.verify_ota(ota, host / "bin", scratch)
            print("签名 OTA 的双架构图形库和驱动属性已核对", flush=True)
    record = {"profile": profile, "tag": TAGS[profile], "commit": commit, "metadata": metadata,
              "controller_commit": controller, "phase5": report,
              "files": {name: digest(result / name) for name in release_files(profile)}}
    (result / "release.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
