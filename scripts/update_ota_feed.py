#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministically generate and validate the sagit GitHub OTA feed (ota/sagit.json).

Enforces PixelOS Updater (NetworkUpdate.kt / pixelos_feed.py) invariants plus
sagit release pinning: HTTPS URLs scoped to XueHua-s/PixelOS-17-Xiaomi-Mi6-sagit,
< 2 GiB single-asset cap, SHA256SUMS + release.json cross-checks, exact ZIP
byte-offset checks for ota_property_files, symlink rejection, and changelog bounds.
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import time
from typing import Any
from urllib.parse import urlparse
import zipfile

REPO_OWNER = "XueHua-s"
REPO_NAME = "PixelOS-17-Xiaomi-Mi6-sagit"
ALLOWED_REPO = f"{REPO_OWNER}/{REPO_NAME}"
DEFAULT_TAG_PREFIX = "pixelos-17-sagit-"
DEFAULT_FILENAME = "PixelOS_sagit-17.0-tuned.zip"
DEFAULT_VERSION = "17.0.6 Tuned"
DEFAULT_DEVICE = "sagit"

OTA_METADATA_PATH = "META-INF/com/android/metadata"
OTA_METADATA_PREFIX = "META-INF/com/android/"
REQUIRED_AB_FILES = {"payload_metadata.bin", "payload.bin", "payload_properties.txt"}
OTA_KEYS = {"datetime", "files", "type", "version"}
OTA_OPTIONAL_KEYS = {"additional_images", "incremental"}
OTA_FILE_REQUIRED_KEYS = {"filename", "os_patch_level", "os_sdk_level", "sha256", "size", "url"}
OTA_FILE_OPTIONAL_KEYS = {"ota_property_files"}

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
PATCH_LEVEL_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
FILENAME_RE = re.compile(r"[A-Za-z0-9._-]+\Z")

MAX_PACKAGE_BYTES = 2 * 1024 * 1024 * 1024  # GitHub Release single-asset 2 GiB cap
MAX_JSON_BYTES = 1024 * 1024
MAX_METADATA_BYTES = 1024 * 1024
MAX_CHANGELOG_BYTES = 256 * 1024  # Matches ChangelogRepository.MAX_RESPONSE_BYTES
MAX_FUTURE_SKEW_SECONDS = 300  # Reject future WSL2 clock skew that would wedge OTA/Recovery


class ValidationError(ValueError):
    """Raised when OTA feed data, release metadata, or artifact verification fails."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_regular_file(path: Path, label: str) -> None:
    _require(not path.is_symlink() and path.is_file(), f"{label} must be a regular file: {path}")


def _require_exact_keys(
    obj: dict[str, Any],
    required: set[str],
    optional: set[str] | None = None,
    *,
    label: str,
) -> None:
    actual = set(obj)
    missing = required - actual
    unknown = actual - required - (optional or set())
    _require(not missing, f"{label} missing keys: {', '.join(sorted(missing))}")
    _require(not unknown, f"{label} has unknown keys: {', '.join(sorted(unknown))}")


def _require_release_url(
    url: Any,
    filename: str,
    *,
    label: str,
    allowed_repo: str | None = ALLOWED_REPO,
) -> str:
    _require(isinstance(url, str) and bool(url), f"{label} must be a non-empty string")
    parsed = urlparse(url)
    _require(parsed.scheme.lower() == "https" and bool(parsed.hostname),
             f"{label} must be an absolute HTTPS URL")
    _require(parsed.username is None and parsed.password is None,
             f"{label} must not contain credentials")
    _require(not parsed.query and not parsed.fragment, f"{label} must not contain query/fragment")
    if allowed_repo is not None:
        _require(parsed.hostname.lower() == "github.com",
                 f"{label} host must be github.com, got {parsed.hostname}")
        prefix = f"/{allowed_repo}/releases/download/"
        _require(parsed.path.startswith(prefix), f"{label} path must start with {prefix}")
        parts = parsed.path[len(prefix):].split("/")
        _require(len(parts) == 2 and bool(parts[0]) and parts[1] == filename,
                 f"{label} must point to <tag>/{filename}, got {parsed.path}")
    return url


def sha256_file(path: Path) -> str:
    _require_regular_file(path, "Input file")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_ota_metadata(artifact: Path) -> dict[str, str]:
    _require_regular_file(artifact, "OTA artifact")
    try:
        with zipfile.ZipFile(artifact) as archive:
            info = archive.getinfo(OTA_METADATA_PATH)
            _require(info.file_size <= MAX_METADATA_BYTES, "OTA metadata exceeds size limit")
            raw = archive.read(info)
    except (KeyError, zipfile.BadZipFile) as exc:
        raise ValidationError(f"Unable to read {OTA_METADATA_PATH}: {exc}") from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("OTA metadata is not valid UTF-8") from exc

    metadata: dict[str, str] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        _require("=" in raw_line, f"Malformed OTA metadata line {line_no}")
        key, value = raw_line.split("=", 1)
        key = key.strip()
        _require(bool(key) and key not in metadata, f"Invalid/duplicate OTA metadata key on line {line_no}")
        metadata[key] = value
    return metadata


def parse_sha256sums(path: Path) -> dict[str, str]:
    _require_regular_file(path, "SHA256SUMS")
    entries: dict[str, str] = {}
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        _require(len(parts) == 2, f"Malformed SHA256SUMS line {line_no}")
        digest, name = parts[0], parts[1].lstrip("*").strip()
        _require(bool(SHA256_RE.fullmatch(digest)), f"Invalid SHA-256 on line {line_no}")
        _require(bool(name) and name not in entries, f"Invalid/duplicate name on line {line_no}")
        entries[name] = digest
    _require(bool(entries), "SHA256SUMS is empty")
    return entries


def parse_ota_property_files(value: Any, package_size: int) -> dict[str, tuple[int, int]]:
    _require(isinstance(value, str) and bool(value.strip()), "ota_property_files must be non-empty")
    ranges: dict[str, tuple[int, int]] = {}
    occupied: list[tuple[int, int, str]] = []
    for token in value.split(","):
        parts = [part.strip() for part in token.split(":", 2)]
        _require(len(parts) == 3, f"Malformed ota_property_files entry: {token}")
        name, offset_text, size_text = parts
        _require(bool(name) and name not in ranges, f"Empty/duplicate ota_property_files name: {name!r}")
        try:
            offset, size = int(offset_text), int(size_text)
        except ValueError as exc:
            raise ValidationError(f"Invalid range for {name}") from exc
        _require(offset >= 0 and size > 0 and offset + size <= package_size,
                 f"Out-of-bounds range for {name}")
        for prev_off, prev_end, prev_name in occupied:
            _require(offset + size <= prev_off or offset >= prev_end,
                     f"Overlapping ota_property_files ranges: {prev_name} and {name}")
        occupied.append((offset, offset + size, name))
        ranges[name] = (offset, size)
    if "payload.bin" in ranges:
        missing = REQUIRED_AB_FILES - set(ranges)
        _require(not missing, "ota_property_files missing A/B entries: " + ", ".join(sorted(missing)))
    return ranges


def verify_artifact_property_offsets(artifact: Path, prop_files: str) -> None:
    ranges = parse_ota_property_files(prop_files, artifact.stat().st_size)
    with zipfile.ZipFile(artifact) as archive, artifact.open("rb") as raw_file:
        for name, (offset, size) in ranges.items():
            member = OTA_METADATA_PREFIX + name if name in ("metadata", "metadata.pb") else name
            try:
                expected = archive.read(member)
            except KeyError as exc:
                raise ValidationError(f"ota_property_files entry {name} missing from ZIP") from exc
            raw_file.seek(offset)
            actual = raw_file.read(size)
            _require(len(actual) == size and actual == expected,
                     f"ota_property_files byte range mismatch for {name} ({offset}:{size})")


def _meta_str(metadata: dict[str, str], key: str) -> str:
    _require(key in metadata and bool(metadata[key].strip()), f"OTA metadata missing/blank {key}")
    return metadata[key].strip()


def _meta_int(metadata: dict[str, str], key: str) -> int:
    try:
        parsed = int(_meta_str(metadata, key))
    except ValueError as exc:
        raise ValidationError(f"OTA metadata value is not an integer: {key}") from exc
    _require(parsed > 0, f"OTA metadata value must be positive: {key}")
    return parsed


def _validate_patch_level(value: Any, label: str) -> str:
    _require(isinstance(value, str) and bool(PATCH_LEVEL_RE.fullmatch(value)),
             f"{label} must be YYYY-MM-DD, got {value!r}")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"{label} is not a valid calendar date: {value!r}") from exc
    return value


def _check_metadata_match(
    update: dict[str, Any],
    meta: dict[str, str],
    *,
    source: str,
    expected_device: str,
) -> None:
    file_obj = update["files"][0]
    _require(_meta_str(meta, "pre-device") == expected_device,
             f"{source} pre-device mismatch (expected {expected_device})")
    _require(_meta_str(meta, "ota-type") == "BLOCK",
             f"{source} ota-type must be BLOCK, got {meta.get('ota-type')!r}")
    _require(_meta_int(meta, "post-timestamp") == update["datetime"],
             f"Feed datetime does not match {source} post-timestamp")
    _require(_meta_str(meta, "post-security-patch-level") == file_obj["os_patch_level"],
             f"Feed os_patch_level does not match {source}")
    _require(_meta_int(meta, "post-sdk-level") == file_obj["os_sdk_level"],
             f"Feed os_sdk_level does not match {source}")
    _require(file_obj.get("ota_property_files") == meta.get("ota-property-files"),
             f"Feed ota_property_files does not match {source}")


def release_download_url(
    build_id: str,
    *,
    filename: str = DEFAULT_FILENAME,
    tag: str | None = None,
    repo: str = ALLOWED_REPO,
) -> str:
    release_tag = tag or f"{DEFAULT_TAG_PREFIX}{build_id}"
    return f"https://github.com/{repo}/releases/download/{release_tag}/{filename}"


def validate_changelog(path: Path) -> str:
    _require_regular_file(path, "Changelog")
    raw = path.read_bytes()
    _require(len(raw) <= MAX_CHANGELOG_BYTES,
             f"Changelog exceeds {MAX_CHANGELOG_BYTES} bytes ({len(raw)} bytes)")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("Changelog is not valid UTF-8") from exc
    _require(bool(text.strip()), "Changelog is empty")
    return text


def validate_file_entry(
    file_obj: Any,
    *,
    label: str,
    allowed_repo: str | None = ALLOWED_REPO,
) -> None:
    _require(isinstance(file_obj, dict), f"{label} must be an object")
    _require_exact_keys(file_obj, OTA_FILE_REQUIRED_KEYS, OTA_FILE_OPTIONAL_KEYS, label=label)
    filename = file_obj["filename"]
    _require(isinstance(filename, str) and bool(FILENAME_RE.fullmatch(filename)) and ".." not in filename,
             f"{label}.filename is invalid: {filename!r}")
    _validate_patch_level(file_obj["os_patch_level"], f"{label}.os_patch_level")
    _require(_is_int(file_obj["os_sdk_level"]) and file_obj["os_sdk_level"] > 0,
             f"{label}.os_sdk_level must be positive integer")
    _require(isinstance(file_obj["sha256"], str) and bool(SHA256_RE.fullmatch(file_obj["sha256"])),
             f"{label}.sha256 must be 64-char lowercase hex")
    size = file_obj["size"]
    _require(_is_int(size) and 0 < size < MAX_PACKAGE_BYTES,
             f"{label}.size must be between 1 and {MAX_PACKAGE_BYTES - 1} bytes, got {size!r}")
    _require_release_url(file_obj["url"], filename, label=f"{label}.url", allowed_repo=allowed_repo)
    if "ota_property_files" in file_obj:
        parse_ota_property_files(file_obj["ota_property_files"], size)


def validate_feed(
    data: Any,
    *,
    artifact: Path | None = None,
    release_dir: Path | None = None,
    changelog: Path | None = None,
    allowed_repo: str | None = ALLOWED_REPO,
    expected_device: str = DEFAULT_DEVICE,
    max_timestamp: int | None = None,
) -> None:
    _require(isinstance(data, list) and bool(data), "OTA feed must be a non-empty JSON array")
    ceiling = int(time.time()) + MAX_FUTURE_SKEW_SECONDS if max_timestamp is None else max_timestamp
    for idx, update in enumerate(data):
        label = f"update[{idx}]"
        _require(isinstance(update, dict), f"{label} must be an object")
        _require_exact_keys(update, OTA_KEYS, OTA_OPTIONAL_KEYS, label=label)
        _require(_is_int(update["datetime"]) and update["datetime"] > 0,
                 f"{label}.datetime must be a positive integer")
        _require(update["datetime"] <= ceiling,
                 f"{label}.datetime is in the future ({update['datetime']} > {ceiling}); check build clock")
        _require(update["type"] == "ci", f"{label}.type must be 'ci'")
        _require(isinstance(update["version"], str) and bool(update["version"].strip()),
                 f"{label}.version must not be blank")
        files = update["files"]
        _require(isinstance(files, list) and len(files) == 1,
                 f"{label}.files must contain exactly one file")
        validate_file_entry(files[0], label=f"{label}.files[0]", allowed_repo=allowed_repo)
        if update.get("incremental") is not None:
            inc = update["incremental"]
            _require(isinstance(inc, list) and len(inc) == 1,
                     f"{label}.incremental must contain exactly one file")
            validate_file_entry(inc[0], label=f"{label}.incremental[0]", allowed_repo=allowed_repo)

    if release_dir is not None:
        _require(not release_dir.is_symlink() and release_dir.is_dir(),
                 f"release_dir must be a directory: {release_dir}")
        _require(len(data) == 1, "Release cross-check requires exactly one feed entry")
        update, file_obj = data[0], data[0]["files"][0]
        filename = file_obj["filename"]
        release = load_json(release_dir / "release.json")
        _require(isinstance(release, dict) and isinstance(release.get("files"), dict)
                 and isinstance(release.get("metadata"), dict), "Invalid release.json structure")
        _require(release["files"].get(filename) == file_obj["sha256"],
                 "Feed SHA-256 does not match release.json")
        _check_metadata_match(update, release["metadata"], source="release.json",
                              expected_device=expected_device)
        _require(parse_sha256sums(release_dir / "SHA256SUMS").get(filename) == file_obj["sha256"],
                 "Feed SHA-256 does not match SHA256SUMS")

    if artifact is not None:
        _require(len(data) == 1, "Artifact comparison requires exactly one feed entry")
        update, file_obj = data[0], data[0]["files"][0]
        _require_regular_file(artifact, "OTA artifact")
        _require(file_obj["filename"] == artifact.name, "Feed filename does not match artifact")
        _require(file_obj["size"] == artifact.stat().st_size, "Feed size does not match artifact")
        _require(file_obj["sha256"] == sha256_file(artifact), "Feed SHA-256 does not match artifact")
        _check_metadata_match(update, read_ota_metadata(artifact), source="artifact metadata",
                              expected_device=expected_device)
        if "ota_property_files" in file_obj:
            verify_artifact_property_offsets(artifact, file_obj["ota_property_files"])

    if changelog is not None:
        validate_changelog(changelog)


def generate_feed(
    *,
    artifact: Path,
    release_dir: Path | None = None,
    url: str | None = None,
    tag: str | None = None,
    version: str = DEFAULT_VERSION,
    repo: str = ALLOWED_REPO,
    expected_device: str = DEFAULT_DEVICE,
    max_timestamp: int | None = None,
) -> list[dict[str, Any]]:
    _require(bool(version.strip()), "version must not be blank")
    meta = read_ota_metadata(artifact)
    _require(_meta_str(meta, "pre-device") == expected_device,
             f"Unexpected pre-device: {meta.get('pre-device')!r}")
    _require(_meta_str(meta, "ota-type") == "BLOCK", f"Unexpected ota-type: {meta.get('ota-type')!r}")
    build_timestamp = _meta_int(meta, "post-timestamp")
    build_id = _meta_str(meta, "post-build-incremental")
    _require(build_id == str(build_timestamp),
             f"post-build-incremental ({build_id}) != post-timestamp ({build_timestamp})")
    package_size = artifact.stat().st_size
    _require(0 < package_size < MAX_PACKAGE_BYTES,
             f"OTA artifact size out of range (must be < 2 GiB): {package_size}")
    file_entry: dict[str, Any] = {
        "filename": artifact.name,
        "os_patch_level": _validate_patch_level(
            _meta_str(meta, "post-security-patch-level"), "post-security-patch-level"
        ),
        "os_sdk_level": _meta_int(meta, "post-sdk-level"),
        "sha256": sha256_file(artifact),
        "size": package_size,
        "url": url or release_download_url(build_id, filename=artifact.name, tag=tag, repo=repo),
    }
    if "ota-property-files" in meta:
        file_entry["ota_property_files"] = meta["ota-property-files"]
    feed = [{"datetime": build_timestamp, "files": [file_entry], "type": "ci", "version": version.strip()}]
    validate_feed(feed, artifact=artifact, release_dir=release_dir,
                  allowed_repo=repo, expected_device=expected_device,
                  max_timestamp=max_timestamp)
    return feed


def load_json(path: Path, max_bytes: int = MAX_JSON_BYTES) -> Any:
    _require_regular_file(path, "JSON file")
    _require(path.stat().st_size <= max_bytes, "JSON file exceeds size limit")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid JSON in {path}: {exc}") from exc


def write_feed(feed: list[dict[str, Any]], output: Path | None) -> None:
    rendered = json.dumps(feed, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output is None:
        sys.stdout.write(rendered)
        return
    _require(not output.is_symlink(), f"Refusing to write symlink: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as tmp:
        tmp.write(rendered)
    Path(tmp.name).replace(output)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="Generate and verify ota/sagit.json from a signed OTA ZIP")
    gen.add_argument("--artifact", type=Path, required=True, help="Signed OTA ZIP path")
    gen.add_argument("--release-dir", type=Path, help="Matching releases/<ver> directory")
    gen.add_argument("--url", help="Explicit HTTPS download URL (defaults to GitHub Release URL)")
    gen.add_argument("--tag", help="Explicit GitHub Release tag (defaults to pixelos-17-sagit-<ver>)")
    gen.add_argument("--version", default=DEFAULT_VERSION, help="Display version string")
    gen.add_argument("--repo", default=ALLOWED_REPO, help="GitHub owner/repo")
    gen.add_argument("--output", type=Path, help="Output JSON path (default: stdout)")

    ver = sub.add_parser("verify", help="Verify an existing ota/sagit.json feed")
    ver.add_argument("--feed", type=Path, default=Path("ota/sagit.json"))
    ver.add_argument("--release-dir", type=Path, help="Cross-check against releases/<ver>")
    ver.add_argument("--artifact", type=Path, help="Cross-check against signed OTA ZIP")
    ver.add_argument("--changelog", type=Path, help="Verify ota/changelog.md UTF-8 and size limit")
    ver.add_argument("--repo", default=ALLOWED_REPO, help="Allowed GitHub owner/repo")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "generate":
            feed = generate_feed(artifact=args.artifact, release_dir=args.release_dir,
                                 url=args.url, tag=args.tag, version=args.version, repo=args.repo)
            write_feed(feed, args.output)
        else:
            validate_feed(load_json(args.feed), artifact=args.artifact,
                          release_dir=args.release_dir, changelog=args.changelog,
                          allowed_repo=args.repo)
    except (OSError, ValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
