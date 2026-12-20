#!/usr/bin/env python3
"""Compare packages in signed sagit OTAs on the WSL build host without mounting images."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from check_partitions import LIMITS
from check_upgrade import upgrade
from flash_sagit import ota_name, require
from sagit_graphics import _restore
from verify_sideload import BLOCK, new_ranges
from wsl2 import ext4
from wsl_release import verify_signature

GAME = "/system/product/priv-app/SagitGameMode/SagitGameMode.apk"
EARBUDS = "/system/product/priv-app/SagitEarbudsPopup/SagitEarbudsPopup.apk"
UPDATER = "/system/system_ext/priv-app/Updater/Updater.apk"
UPDATER_RRO = "/system/product/overlay/Updater__lineage_sagit__auto_generated_rro_product.apk"
APERTURE = "/system/product/app/Aperture/Aperture.apk"
APERTURE_LENS = "/system/product/app/ApertureLensLauncher/ApertureLensLauncher.apk"
APERTURE_OVERLAY = "/system/product/overlay/ApertureFrameworksBaseOverlay.apk"
APERTURE_RRO = "/vendor/overlay/Aperture__lineage_sagit__auto_generated_rro_vendor.apk"
PHOTOS = "/system/product/app/Photos/Photos.apk"
TUNED_ADDED = {
    GAME: "org.lineageos.sagit.gamemode",
    EARBUDS: "org.lineageos.sagit.earbuds",
    UPDATER: "net.pixelos.ota",
    UPDATER_RRO: "net.pixelos.ota.auto_generated_rro_product__",
    APERTURE: "org.lineageos.aperture",
    APERTURE_LENS: "com.google.android.apps.googlecamera.fishfood",
    APERTURE_OVERLAY: "org.lineageos.aperture.frameworksbaseoverlay",
    APERTURE_RRO: "org.lineageos.aperture.auto_generated_rro_vendor__",
    PHOTOS: "com.google.android.apps.photos",
}
CAMERA2 = "/system/product/app/Camera2/Camera2.apk"
GALLERY2 = "/system/product/app/Gallery2/Gallery2.apk"
WALLPAPER_STATIC = "/system/product/app/PixelWallpapers2025/PixelWallpapers2025.apk"
WALLPAPER_LIVE = "/system/product/priv-app/PixelLiveWallpaperPrebuilt-26000013/PixelLiveWallpaperPrebuilt-26000013.apk"
WALLPAPER_MAGIC = "/system/system_ext/priv-app/MagicPortraitWallpapers/MagicPortraitWallpapers.apk"
TUNED_REMOVED = frozenset({
    CAMERA2,
    GALLERY2,
    WALLPAPER_STATIC,
    WALLPAPER_LIVE,
    WALLPAPER_MAGIC,
})
SIGNER = re.compile(
    r"(?:V[123](?:\.\d+)? )?Signer(?: #\d+)?:?(?: \(minSdkVersion=\d+, maxSdkVersion=\d+\))?"
    r" certificate SHA-256 digest: [0-9a-f]{64}"
)


def signers(text):
    # Preserve version ranges for v3.1 key rotation. A source stamp is not an APK signer.
    lines = [s.strip() for s in text.splitlines()
             if "certificate SHA-256 digest:" in s and not s.startswith("Source Stamp Signer")]
    require(lines and all(SIGNER.fullmatch(s) for s in lines), "无法确定应用签名及其适用版本")
    return tuple(sorted(lines))


def manifest_ids(text):
    _, found, content = text.partition("E: manifest")
    require(found, "无法读取应用清单")
    root = content.partition("E: ")[0]
    fields = r":(versionCode|versionCodeMajor|sharedUserId|sharedUserMaxSdkVersion)\("
    return tuple(sorted(s.strip().partition(" (Raw:")[0] for s in root.splitlines()
                        if re.search(fields, s)))


def packages(product):
    result = set()
    for part, suffix in (("system", ""), ("vendor", "-vendor")):
        listing = product / f"installed-files{suffix}.txt"
        names = set()
        for line in listing.read_text().splitlines():
            if not line.rstrip().endswith((".apk", ".apex", ".capex")):
                continue
            name = line.strip().split(None, 1)[1]
            require(re.fullmatch(rf"/{part}/[a-zA-Z0-9_./+@-]+", name)
                    and ".." not in name and name not in names, f"安装路径异常 {name}")
            names.add(name)
        require(names, f"未找到预装包 {listing}")
        result.update(names)
    return result


def inventory(previous, current):
    added = set(TUNED_ADDED)
    removed = set(TUNED_REMOVED)
    require(not (added & removed), "新增与移除清单存在交集")
    require(not (added & previous), f"原有包已包含优化版新增项 {sorted(added & previous)}")
    require(removed <= previous, f"基线镜像缺少预期移除包 {sorted(removed - previous)}")
    expected = (previous - removed) | added
    require(current == expected,
            f"升级包清单变化待审查 {sorted(expected ^ current)}")
    return sorted(current)


def images(release, profile, cert, host, dest):
    dest.mkdir()
    # verify_signature places its DER scratch file two levels above the OTA.
    archive = dest / ota_name(profile)
    archive.symlink_to(release / archive.name)
    verify_signature(archive, cert)
    with ZipFile(archive) as ota:
        for part in ("system", "vendor"):
            ranges = new_ranges(ota.read(part + ".transfer.list").decode("ascii"), LIMITS[part] // BLOCK)
            compressed = dest / (part + ".new.dat.br")
            with ota.open(compressed.name) as src, compressed.open("xb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            with subprocess.Popen([host / "brotli", "-d", "-c", compressed],
                                  stdout=subprocess.PIPE) as decoder:
                with decoder.stdout:
                    _restore(decoder.stdout, ranges, dest / (part + ".img"), LIMITS[part])
                require(decoder.wait() == 0, f"Brotli 解码失败 {part}")
            compressed.unlink()


def identity(host, root, name, dest):
    def read(tool, *args):
        return subprocess.check_output([host / tool, *args], text=True, timeout=120).strip()

    def signed(path):
        result = read("apksigner", "verify", "--print-certs", "--min-sdk-version", "37",
                      "--max-sdk-version", "37", path)
        package = read("aapt2", "dump", "packagename", path)
        require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", package), "无法确定包名")
        xml = read("aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", path)
        return package, signers(result), manifest_ids(xml)

    _, part, rel = name.split("/", 2)
    dest.mkdir()
    local = dest / Path(name).name
    src = name if part == "system" else "/" + rel
    subprocess.run([host / "debugfs_static", "-R", f"dump {src} {local}", root / (part + ".img")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True, timeout=120)
    require(local.is_file() and local.stat().st_size, f"镜像缺少 {name}")
    result = [signed(local)]
    if local.suffix == ".capex":
        with ZipFile(local) as z, z.open("original_apex") as src:
            local = dest / "original.apex"
            with local.open("xb") as f:
                shutil.copyfileobj(src, f, 1 << 20)
        result.append(signed(local))
    if local.suffix == ".apex":
        with ZipFile(local) as z:
            key = z.read("apex_pubkey")
            require(len(key) > 128, "APEX 公钥异常")
            result.append(hashlib.sha256(key).hexdigest())
    return result


def compare(work, old_id, new_id):
    before, after = (work / "releases" / p for p in ("baseline", "tuned"))
    upgrade(before, after, "tuned", old_id, new_id)
    outputs = [work / p / "source/out" for p in ("baseline", "tuned")]
    names = inventory(*(packages(out / "target/product/sagit") for out in outputs))
    host = outputs[1] / "host/linux-x86/bin"
    cert = before / "releasekey.x509.pem"
    with TemporaryDirectory(dir=work) as scratch:
        tmp = Path(scratch)
        for release in (before, after):
            images(release, release.name, cert, host, tmp / release.name)

        def check(name):
            with TemporaryDirectory(dir=tmp) as folder:
                here = Path(folder)
                new = identity(host, tmp / "tuned", name, here / "new")
                if name in TUNED_ADDED:
                    require(new[0][0] == TUNED_ADDED[name], f"新增系统应用包名异常 {name}: {new[0][0]}")
                else:
                    old = identity(host, tmp / "baseline", name, here / "old")
                    require(new == old, f"包名、版本、共享 UID 或签名变化 {name}")

        with ThreadPoolExecutor(max_workers=4) as pool:
            for _ in pool.map(check, names):
                pass
    print(f"已比对清单内 {len(names) - len(TUNED_ADDED)} 个原有包、"
          f"{len(TUNED_ADDED)} 个优化版新增应用及 {len(TUNED_REMOVED)} 个优化版移除包，"
          "SDK 37 容器签名与 APEX 公钥检查通过")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=Path.home() / "pixelos-17")
    parser.add_argument("--current-id", required=True)
    parser.add_argument("--target-id", required=True)
    args = parser.parse_args()
    try:
        compare(ext4(args.work), args.current_id, args.target_id)
    except (OSError, ValueError, BadZipFile, subprocess.SubprocessError, KeyError, IndexError) as exc:
        raise SystemExit(f"升级预装包检查失败，未操作手机。{exc}") from exc
