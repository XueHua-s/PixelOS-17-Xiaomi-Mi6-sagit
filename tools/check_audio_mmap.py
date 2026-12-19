#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Deterministic Stage A checks for the msm8998-common AAudio MMAP fix (0138)."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_common as base
from check_common import COMMON, ROOT, SAGIT, require, run

CHECKPOINT = "checkpoint-phase4-gamemode"
PATCH_NAME = "0138-msm8998-disable-broken-aaudio-mmap.patch"
AUDIO_XML = "configs/audio/audio_policy_configuration.xml"
BRINGUP_COMMON = ("0004-restore-xiaomidoze-settings.patch", "0005-match-sagit-fcm5-to-android17.patch")
TUNED_COMMON = (
    "0103-delay-zram-until-key-ready.patch",
    "0110-sagit-vulkan-adreno.patch",
    "0116-sagit-thermal-engine-isolation.patch",
    "0120-sagit-scheduling-io-and-render.patch",
    "0132-msm8998-camera-isp-quality.patch",
    PATCH_NAME,
)
STACK_FILES = (
    "doze/src/org/lineageos/settings/doze/DozeSettingsFragment.java",
    "vintf/README.md", "vintf/compatibility_matrix.5.xml",
    "rootdir/bin/init.qcom.post_boot.sh", "rootdir/etc/init.target.rc",
    "vendor.prop", AUDIO_XML,
)
REQUIRED_PROPS = (
    ("aaudio.mmap_policy", "1"),
    ("aaudio.mmap_exclusive_policy", "1"),
    ("af.fast_track_multiplier", "2"),
    ("debug.sf.use_phase_offsets_as_durations", "false"),
    ("ro.surface_flinger.vsync_event_phase_offset_ns", "2000000"),
    ("ro.surface_flinger.vsync_sf_event_phase_offset_ns", "6000000"),
    ("debug.sf.early_gl_phase_offset_ns", "3000000"),
    ("debug.sf.early_gl_app_phase_offset_ns", "2000000"),
)
REQUIRED_OUT_SINKS = (
    "Speaker", "Earpiece", "Wired Headset", "Wired Headphones",
    "USB Device Out", "USB Headset Out", "BT SCO",
)


def _check_patch_hygiene(patch: Path, common_head: str) -> None:
    require(patch.is_file() and not patch.is_symlink(), f"missing or symlinked patch: {patch}")
    raw = patch.read_bytes()
    require(re.match(rb"From [0-9a-f]{40} Mon Sep 17 00:00:00 2001\n", raw),
            f"{patch.name}: invalid format-patch header")
    require(raw.endswith(b"\n") and not raw.endswith(b"\n\n"),
            f"{patch.name}: trailing blank line at EOF")
    bases = re.findall(rb"^base-commit: ([0-9a-f]{40})$", raw, re.M)
    require(bases == [common_head.encode()], f"{patch.name}: base-commit mismatch ({bases})")
    touched = re.findall(r"^diff --git a/(\S+) b/\S+$", raw.decode("utf-8"), re.M)
    require(touched == [AUDIO_XML, "vendor.prop"], f"{patch.name}: unexpected files {touched}")


def _check_audio_policy_xml(xml_text: str) -> None:
    require("mmap_no_irq" not in xml_text and "MMAP_NOIRQ" not in xml_text,
            "audio_policy_configuration.xml still references MMAP_NOIRQ")
    root = ET.fromstring(xml_text)
    modules = {m.attrib.get("name"): m for m in root.findall("./modules/module")}
    primary = modules.get("primary")
    require(primary is not None, "missing primary audio HAL module")

    mix_ports = {p.attrib["name"]: p for p in primary.findall("./mixPorts/mixPort")}
    for name, req_flags in (
        ("primary output", {"AUDIO_OUTPUT_FLAG_PRIMARY", "AUDIO_OUTPUT_FLAG_FAST"}),
        ("raw", {"AUDIO_OUTPUT_FLAG_FAST"}),
        ("deep_buffer", {"AUDIO_OUTPUT_FLAG_DEEP_BUFFER"}),
    ):
        port = mix_ports.get(name)
        require(port is not None and port.attrib.get("role") == "source", f"missing mixPort {name}")
        flags = set(port.attrib.get("flags", "").split("|"))
        require(req_flags <= flags, f"mixPort {name} missing flags {req_flags - flags}")
    require("primary input" in mix_ports and mix_ports["primary input"].attrib.get("role") == "sink",
            "missing primary input mixPort")

    for mod_name, mod in modules.items():
        ports = {p.attrib["name"] for p in mod.findall("./mixPorts/mixPort")} | {
            d.attrib["tagName"] for d in mod.findall("./devicePorts/devicePort")
        }
        route_map: dict[str, list[str]] = {}
        for route in mod.findall("./routes/route"):
            sink = route.attrib.get("sink", "")
            require(sink in ports, f"{mod_name}: route references unknown sink {sink!r}")
            sources = route.attrib.get("sources", "").split(",")
            require(all(s and s == s.strip() and s in ports for s in sources)
                    and len(sources) == len(set(sources)),
                    f"{mod_name}: invalid route sources for {sink!r}: {sources}")
            route_map[sink] = sources
        if mod_name == "primary":
            for sink in REQUIRED_OUT_SINKS:
                require({"primary output", "raw", "deep_buffer"} <= set(route_map.get(sink, ())),
                        f"primary route {sink!r} missing required low-latency/deep_buffer sources")
            require("Built-In Mic" in route_map.get("primary input", ()),
                    "primary input route missing Built-In Mic")


def check(directory: Path | None = None, entries: list[list[str]] | None = None) -> None:
    directory = (directory or (ROOT / "patches/phase5-tuned")).resolve()
    bringup = (ROOT / "patches/phase5-bringup").resolve()
    common_head = base.git(COMMON, "rev-parse", CHECKPOINT + "^{commit}")
    if entries is not None:
        require([r for r in entries if r[-1] == PATCH_NAME] ==
                [["device/xiaomi/msm8998-common", common_head, PATCH_NAME]],
                f"wrong series entry for {PATCH_NAME}")
        names = [r[-1] for r in entries]
        require(names.index("0132-msm8998-camera-isp-quality.patch") < names.index(PATCH_NAME),
                f"{PATCH_NAME} must follow 0132-msm8998-camera-isp-quality.patch")

    _check_patch_hygiene(directory / PATCH_NAME, common_head)
    stack = [bringup / p for p in BRINGUP_COMMON] + [directory / p for p in TUNED_COMMON]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel in STACK_FILES:
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(subprocess.check_output(
                ["git", "-C", COMMON, "show", f"{common_head}:{rel}"]
            ))
        for patch in stack:
            run("git", "apply", "--whitespace=error-all", patch, cwd=root)
        lines = (root / "vendor.prop").read_text(encoding="utf-8").splitlines()
        for key, val in REQUIRED_PROPS:
            require([ln for ln in lines if ln.startswith(key + "=")] == [f"{key}={val}"],
                    f"vendor.prop mismatch for {key}={val}")
        _check_audio_policy_xml((root / AUDIO_XML).read_text(encoding="utf-8"))
        for patch in reversed(stack):
            run("git", "apply", "--reverse", "--whitespace=error-all", patch, cwd=root)

    mixer = (SAGIT / "configs/audio/mixer_paths_tasha.xml").read_text(encoding="utf-8")
    require('name="low-latency-playback speaker"' in mixer
            and 'QUAT_MI2S_RX Audio Mixer MultiMedia5' in mixer,
            "sagit FastMixer speaker fallback path missing from mixer_paths_tasha.xml")
    print("AAudio MMAP disable (0138), audio_policy_configuration.xml routes, and FastMixer fallback passed.")


if __name__ == "__main__":
    check()
