"""Offline unit tests for scripts/update_ota_feed.py (no Android tree or network)."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import update_ota_feed as feed_mod


def _make_synthetic_ota(
    dest: Path,
    *,
    timestamp: int = 1797800123,
    patch_level: str = "2026-12-01",
    sdk_level: int = 37,
    device: str = "sagit",
    ota_type: str = "BLOCK",
    extra_padding: bytes = b"payload-block-data",
    corrupt_offset: bool = False,
) -> tuple[Path, dict[str, str]]:
    """Create a real uncompressed-metadata ZIP with exact ota-property-files offsets."""
    pb_bytes = b"\x08\x01synthetic-metadata-pb"
    # First pass computes fixed-length placeholder so metadata size stays constant.
    def render_metadata(prop_value: str) -> bytes:
        lines = [
            f"ota-property-files={prop_value}",
            "ota-required-cache=0",
            f"ota-type={ota_type}",
            "post-build=Xiaomi/sagit/sagit:8.0.0/OPR1.170623.027/V9.2.3.0.OCAMIEK:user/release-keys",
            f"post-build-incremental={timestamp}",
            f"post-sdk-level={sdk_level}",
            f"post-security-patch-level={patch_level}",
            f"post-timestamp={timestamp}",
            f"pre-device={device}",
        ]
        return ("\n".join(lines) + "\n").encode("utf-8")

    width = 48
    placeholder = " " * width
    meta_len = len(render_metadata(placeholder))

    def write_zip(meta_bytes: bytes) -> None:
        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_STORED) as zf:
            zf.writestr("META-INF/com/android/metadata", meta_bytes)
            zf.writestr("META-INF/com/android/metadata.pb", pb_bytes)
            zf.writestr("system.transfer.list", extra_padding)

    write_zip(render_metadata(placeholder))
    raw = dest.read_bytes()
    meta_off = raw.index(b"ota-property-files=")
    pb_off = raw.index(pb_bytes)
    if corrupt_offset:
        pb_off += 1
    prop_value = f"metadata:{meta_off}:{meta_len},metadata.pb:{pb_off}:{len(pb_bytes)}".ljust(width)
    assert len(prop_value) == width
    final_meta = render_metadata(prop_value)
    assert len(final_meta) == meta_len
    write_zip(final_meta)
    meta_dict = {
        "ota-property-files": prop_value,
        "ota-required-cache": "0",
        "ota-type": ota_type,
        "post-build-incremental": str(timestamp),
        "post-sdk-level": str(sdk_level),
        "post-security-patch-level": patch_level,
        "post-timestamp": str(timestamp),
        "pre-device": device,
    }
    return dest, meta_dict


def _write_release_dir(rel_dir: Path, artifact: Path, meta: dict[str, str]) -> Path:
    rel_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    release_json = {
        "files": {artifact.name: digest},
        "metadata": meta,
    }
    (rel_dir / "release.json").write_text(json.dumps(release_json, indent=2), encoding="utf-8")
    (rel_dir / "SHA256SUMS").write_text(f"{digest}  {artifact.name}\n", encoding="utf-8")
    return rel_dir


class OtaFeedTests(unittest.TestCase):
    def test_generate_and_verify_synthetic_ota_roundtrip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, meta = _make_synthetic_ota(root / feed_mod.DEFAULT_FILENAME)
            rel_dir = _write_release_dir(root / "releases/1797800123", artifact, meta)
            changelog = root / "changelog.md"
            changelog.write_text("# 更新日志\n\n- 新增 GitHub 自动系统更新。\n", encoding="utf-8")
            out_json = root / "ota/sagit.json"

            rc = feed_mod.main([
                "generate",
                "--artifact", str(artifact),
                "--release-dir", str(rel_dir),
                "--output", str(out_json),
            ])
            self.assertEqual(rc, 0)
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded), 1)
            entry = loaded[0]
            self.assertEqual(entry["datetime"], 1797800123)
            self.assertEqual(entry["type"], "ci")
            self.assertEqual(entry["version"], feed_mod.DEFAULT_VERSION)
            file_entry = entry["files"][0]
            self.assertEqual(file_entry["filename"], feed_mod.DEFAULT_FILENAME)
            self.assertEqual(file_entry["os_sdk_level"], 37)
            self.assertEqual(file_entry["os_patch_level"], "2026-12-01")
            self.assertEqual(file_entry["size"], artifact.stat().st_size)
            self.assertEqual(file_entry["sha256"], feed_mod.sha256_file(artifact))
            self.assertEqual(
                file_entry["url"],
                "https://github.com/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/"
                "pixelos-17-sagit-1797800123/PixelOS_sagit-17.0-tuned.zip",
            )
            self.assertEqual(
                feed_mod.main([
                    "verify",
                    "--feed", str(out_json),
                    "--release-dir", str(rel_dir),
                    "--artifact", str(artifact),
                    "--changelog", str(changelog),
                ]),
                0,
            )

    def test_rejects_corrupted_property_file_offset_in_zip(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, meta = _make_synthetic_ota(
                root / feed_mod.DEFAULT_FILENAME, corrupt_offset=True
            )
            rel_dir = _write_release_dir(root / "releases/1797800123", artifact, meta)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=artifact, release_dir=rel_dir)

    def test_rejects_non_sagit_or_ab_package(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrong_dev, _ = _make_synthetic_ota(root / "dev.zip", device="dipper")
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=wrong_dev)
            ab_pkg, _ = _make_synthetic_ota(root / "ab.zip", ota_type="AB")
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=ab_pkg)

    def test_rejects_invalid_feed_mutations(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, meta = _make_synthetic_ota(root / feed_mod.DEFAULT_FILENAME)
            base_feed = feed_mod.generate_feed(artifact=artifact)
            feed_mod.validate_feed(base_feed)

            # Negative cases for every fail-closed invariant.
            mutations = [
                ("empty list", lambda f: f.clear()),
                ("non-positive datetime", lambda f: f[0].__setitem__("datetime", 0)),
                ("future clock-skew datetime", lambda f: f[0].__setitem__("datetime", 2500000000)),
                ("bool datetime", lambda f: f[0].__setitem__("datetime", True)),
                ("wrong type", lambda f: f[0].__setitem__("type", "tuned")),
                ("blank version", lambda f: f[0].__setitem__("version", "   ")),
                ("extra top key", lambda f: f[0].__setitem__("extra", 1)),
                ("two files", lambda f: f[0]["files"].append(copy.deepcopy(f[0]["files"][0]))),
                ("http url", lambda f: f[0]["files"][0].__setitem__(
                    "url", f[0]["files"][0]["url"].replace("https://", "http://"))),
                ("wrong host", lambda f: f[0]["files"][0].__setitem__(
                    "url", "https://evil.example/XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit/releases/download/tag/PixelOS_sagit-17.0-tuned.zip")),
                ("wrong repo", lambda f: f[0]["files"][0].__setitem__(
                    "url", "https://github.com/other/repo/releases/download/tag/PixelOS_sagit-17.0-tuned.zip")),
                ("url credentials", lambda f: f[0]["files"][0].__setitem__(
                    "url", f[0]["files"][0]["url"].replace("https://", "https://user:pass@"))),
                ("url query", lambda f: f[0]["files"][0].__setitem__(
                    "url", f[0]["files"][0]["url"] + "?x=1")),
                ("uppercase sha256", lambda f: f[0]["files"][0].__setitem__(
                    "sha256", f[0]["files"][0]["sha256"].upper())),
                ("short sha256", lambda f: f[0]["files"][0].__setitem__(
                    "sha256", "a" * 63)),
                ("size >= 2 GiB", lambda f: f[0]["files"][0].__setitem__(
                    "size", feed_mod.MAX_PACKAGE_BYTES)),
                ("size zero", lambda f: f[0]["files"][0].__setitem__("size", 0)),
                ("bad patch level", lambda f: f[0]["files"][0].__setitem__(
                    "os_patch_level", "2026-13-40")),
                ("non-positive sdk", lambda f: f[0]["files"][0].__setitem__("os_sdk_level", 0)),
                ("range past eof", lambda f: f[0]["files"][0].__setitem__(
                    "ota_property_files", f"metadata:0:{f[0]['files'][0]['size'] + 1}")),
                ("overlapping ranges", lambda f: f[0]["files"][0].__setitem__(
                    "ota_property_files", "metadata:10:20,metadata.pb:25:10")),
                ("duplicate range name", lambda f: f[0]["files"][0].__setitem__(
                    "ota_property_files", "metadata:0:10,metadata:20:10")),
                ("partial ab ranges", lambda f: f[0]["files"][0].__setitem__(
                    "ota_property_files", "payload.bin:0:10")),
            ]
            for label, mutate in mutations:
                mutated = copy.deepcopy(base_feed)
                mutate(mutated)
                with self.subTest(case=label):
                    with self.assertRaises(feed_mod.ValidationError):
                        feed_mod.validate_feed(mutated)

    def test_release_dir_sha256sums_mismatch_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, meta = _make_synthetic_ota(root / feed_mod.DEFAULT_FILENAME)
            rel_dir = _write_release_dir(root / "releases/1797800123", artifact, meta)
            feed = feed_mod.generate_feed(artifact=artifact, release_dir=rel_dir)
            (rel_dir / "SHA256SUMS").write_text(f"{'0' * 64}  {artifact.name}\n", encoding="utf-8")
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.validate_feed(feed, release_dir=rel_dir)

    def test_changelog_bounds(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            ok = root / "ok.md"
            ok.write_text("# Changelog\n- Item\n", encoding="utf-8")
            feed_mod.validate_changelog(ok)

            empty = root / "empty.md"
            empty.write_text("   \n\t\n", encoding="utf-8")
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.validate_changelog(empty)

            huge = root / "huge.md"
            huge.write_bytes(b"a" * (feed_mod.MAX_CHANGELOG_BYTES + 1))
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.validate_changelog(huge)

            bad_utf8 = root / "bad.md"
            bad_utf8.write_bytes(b"\xff\xfe\xfd")
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.validate_changelog(bad_utf8)

    def test_rejects_symlinks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, meta = _make_synthetic_ota(root / feed_mod.DEFAULT_FILENAME)
            link_zip = root / "link.zip"
            link_zip.symlink_to(artifact)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=link_zip)
            out = root / "out.json"
            out.write_text("[]", encoding="utf-8")
            link_out = root / "link.json"
            link_out.symlink_to(out)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.write_feed([], link_out)

    def test_clock_skew_boundary_and_future_artifact_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact, _ = _make_synthetic_ota(root / feed_mod.DEFAULT_FILENAME, timestamp=1797800123)
            # Exact ceiling passes; ceiling - 1 fails closed on both generate_feed and validate_feed.
            feed = feed_mod.generate_feed(artifact=artifact, max_timestamp=1797800123)
            feed_mod.validate_feed(feed, max_timestamp=1797800123)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.validate_feed(feed, max_timestamp=1797800122)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=artifact, max_timestamp=1797800122)

            future_zip, _ = _make_synthetic_ota(root / "future.zip", timestamp=2500000000)
            with self.assertRaises(feed_mod.ValidationError):
                feed_mod.generate_feed(artifact=future_zip)

    def test_repo_ota_feed_matches_latest_release(self):
        feed_path = REPO / "ota/sagit.json"
        changelog_path = REPO / "ota/changelog.md"
        data = feed_mod.load_json(feed_path)
        build_id = str(data[0]["datetime"])
        release_dir = REPO / "releases" / build_id
        feed_mod.validate_feed(data, release_dir=release_dir, changelog=changelog_path)


if __name__ == "__main__":
    unittest.main()
