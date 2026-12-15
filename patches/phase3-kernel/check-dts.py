#!/usr/bin/env python3
"""Inspect final dtc output, including all overrides inherited by sagit."""
from pathlib import Path
import re
import sys


def require(condition, detail):
    if not condition:
        raise SystemExit(f"{variant}: {detail}")


def cells(text, key):
    rows = re.findall(r"^\s*" + re.escape(key) + r"\s*=\s*<([^>]+)>;", text, re.M)
    require(len(rows) == 1, key)
    return [int(value, 0) for value in rows[0].split()]


def node(text, name):
    match = re.search(r"^([ \t]*)" + re.escape(name) + r" \{\n(.*?)^\1\};", text, re.M | re.S)
    require(match, name)
    return match[2]


variants = {"sagit-msm8998-mtp": 1, "sagit-msm8998-v2-mtp": 2, "sagit-msm8998-v2.1-mtp": 2}
source = Path("arch/arm/boot/dts/qcom/Makefile").read_text()
trees = {p.name.split(".dts.")[0]: p for p in Path(sys.argv[1]).glob("*.dts.resolved")}
if set(variants) != set(trees) or set(re.findall(r"(sagit-msm8998[\w.-]*)\.dtb", source)) != set(variants):
    raise SystemExit("Unexpected sagit DTB list")

for variant, revision in variants.items():
    text = trees[variant].read_text()
    gpu = node(text, "qcom,kgsl-3d0@5000000")
    levels = node(gpu, "qcom,gpu-pwrlevels")
    require("qcom,gpu-pwrlevel-bins" not in gpu, "re-audit GPU speed bins")
    require(cells(gpu, "qcom,chipid") == [0x05040000 + revision - 1], "Adreno chip")
    expected = [650, 504, 403, 332, 251, 171, 27] if revision == 1 else [710, 670, 596, 515, 414, 342, 257, 27]
    require(gpu.count("qcom,gpu-freq =") == len(expected), "GPU table size")
    require(cells(gpu, "qcom,initial-pwrlevel") == [4 if revision == 1 else 6], "initial GPU level")
    for i, mhz in enumerate(expected):
        level = node(levels, f"qcom,gpu-pwrlevel@{i}")
        require(cells(level, "reg") == [i] and cells(level, "qcom,gpu-freq") == [mhz * 1000000],
                f"GPU level {i}")
    for address, irq, sensors in (("10aa000", 445, 12), ("10ad000", 430, 8)):
        tsens = node(text, f"tsens@{address}")
        require(cells(tsens, "qcom,sensors") == [sensors], "sensor count")
        require('interrupt-names = "tsens-upper-lower", "tsens-critical";' in tsens, "critical IRQ")
        require(cells(tsens, "interrupts")[3:] == [0, irq, 0], "critical IRQ routing")
    require(cells(text, "qcom,therm-reset-temp") == [115], "vendor reset threshold")
    require(cells(text, "qcom,hotplug-temp") == [105], "vendor hotplug threshold")
    big = cells(text, "qcom,cpufreq-table-4")
    votes = [max(khz for khz in big if khz <= requested) for requested in (1804800, 1497600)]
    require(votes == ([1785600, 1478400] if revision == 1 else [1804800, 1497600]), "big CPU caps")
    print(f"{variant} passed, GPU maximum {expected[0]} MHz, two TSENS IRQs, big CPU caps {votes} kHz")
