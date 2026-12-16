#!/usr/bin/env python3
"""Audit vendor/ODM DT_NEEDED edges in an Android PRODUCT_OUT, without running binaries.

Use installed-files*.txt when present to exclude stale incremental outputs. Only
expanded, installed APEX modules are searchable. MISSING means no matching path
in this inventory. REVIEW means a file exists but its visibility is uncertain.
This does not simulate dlopen, symbol versions, or live linker namespace changes.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
import mmap
import os
from pathlib import Path
import posixpath as pp
import struct
import sys


@dataclass(frozen=True)
class Elf:
    bits: int
    machine: int
    shared: bool
    needed: tuple
    runpath: tuple


def read_elf(path):
    """Use program headers, including on stripped files with no section table."""
    with path.open("rb") as stream:
        head = stream.read(20)
        if not head.startswith(b"\x7fELF"):
            return None
        if len(head) < 20 or head[4] not in (1, 2) or head[5] != 1:
            raise ValueError("invalid or unsupported ELF header")
        kind, machine = struct.unpack_from("<HH", head, 16)
        # Android userspace only. Exclude kernel modules, DSP firmware and eBPF.
        if kind not in (2, 3) or machine not in (3, 40, 62, 183, 243):
            return None
        bits = head[4] * 32
        with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return parse_dynamic(data, bits, machine, kind)


def parse_dynamic(data, bits, machine, kind):
    word = "I" if bits == 32 else "Q"
    phoff, = struct.unpack_from("<" + word, data, 28 if bits == 32 else 32)
    stride, count = struct.unpack_from("<HH", data, 42 if bits == 32 else 54)
    phdr = struct.Struct("<8I" if bits == 32 else "<II6Q")
    if not count or stride < phdr.size or phoff + count * stride > len(data):
        raise ValueError("invalid program header table")
    loads, dynamic = [], None
    for i in range(count):
        hdr = phdr.unpack_from(data, phoff + i * stride)
        j = 1 if bits == 32 else 2
        offset, addr, _, size = hdr[j:j + 4]
        if offset + size > len(data):
            raise ValueError("truncated segment")
        if hdr[0] == 1:  # PT_LOAD
            loads.append((addr, offset, size))
        elif hdr[0] == 2:  # PT_DYNAMIC
            dynamic = (offset, size)
    if not dynamic:
        return Elf(bits, machine, False, (), ())
    offset, size = dynamic
    entry = struct.Struct("<" + word * 2)
    tags = defaultdict(list)
    for i in range(offset, offset + size - entry.size + 1, entry.size):
        tag, value = entry.unpack_from(data, i)
        if tag == 0:
            break
        if tag in (1, 5, 10, 29, 0x6FFFFFFB):  # NEEDED, STRTAB, STRSZ, RUNPATH, FLAGS_1
            tags[tag].append(value)
    else:
        raise ValueError("unterminated dynamic table")
    # Several legacy camera DSOs have PT_INTERP. Use DF_1_PIE to identify PIE.
    shared = kind == 3 and not any(flags & 0x08000000 for flags in tags[0x6FFFFFFB])
    if not tags[1]:
        return Elf(bits, machine, shared, (), ())
    if len(tags[5]) != 1 or len(tags[10]) != 1:
        raise ValueError("invalid dynamic string table")
    base, length = tags[5][0], tags[10][0]
    for addr, offset, size in loads:
        if addr <= base and base + length <= addr + size:
            start = offset + base - addr
            break
    else:
        raise ValueError("unmapped dynamic string table")

    def string(index):
        end = data.find(b"\0", start + index, start + length)
        if end < 0:
            raise ValueError("invalid dynamic string")
        return data[start + index:end].decode("utf-8")

    return Elf(bits, machine, shared, tuple(map(string, tags[1])),
               tuple(p for n in tags[29] for p in string(n).split(":") if p))


def canonical(path):
    """Map nested partition layouts to the corresponding Android mount paths."""
    path = pp.normpath(path)
    for nested, mount in (("/system/vendor/", "/vendor/"), ("/system/product/", "/product/"),
                          ("/system/system_ext/", "/system_ext/"), ("/vendor/odm/", "/odm/")):
        if path.startswith(nested):
            path = mount + path[len(nested):]
    return path


def inventory(root):
    files, packages, manifests = {}, set(), []
    for part in ("system", "vendor", "system_ext", "product", "odm"):
        folder = root / part
        if folder.is_symlink() or not folder.is_dir():
            continue
        manifest = root / ("installed-files.txt" if part == "system"
                           else f"installed-files-{part}.txt")
        listed = None
        if manifest.is_file():
            manifests.append(manifest.name)
            listed = set()
            for line in manifest.read_text().splitlines():
                if line.strip():
                    _, name = line.split(None, 1)
                    listed.add(name.strip())
        for directory, _, names in os.walk(folder):
            for name in names:
                file = Path(directory) / name
                path = "/" + file.relative_to(root).as_posix()
                if listed is not None and path not in listed:
                    continue
                files[canonical(path)] = file
                if pp.dirname(path).endswith("/apex") and name.endswith((".apex", ".capex")):
                    packages.add(file.stem)

    expanded = set()
    apex = root / "apex"
    if not apex.is_symlink() and apex.is_dir():
        for module in sorted(apex.iterdir()):
            if module.is_symlink() or not module.is_dir():
                continue
            if (packages or manifests) and module.name not in packages:
                continue  # PRODUCT_OUT/apex also contains test and unused variants.
            expanded.add(module.name)
            for directory, _, names in os.walk(module):
                for name in names:
                    file = Path(directory) / name
                    files["/" + file.relative_to(root).as_posix()] = file
    return files, sorted(packages - expanded), manifests


def audit(root):
    files, opaque, manifests = inventory(root)
    by_name = defaultdict(list)
    for path in sorted(files):
        by_name[pp.basename(path)].append(path)

    @lru_cache(None)
    def resolve(path):
        # Never follow Android absolute symlinks into the host filesystem.
        visited = set()
        while path in files and path not in visited:
            visited.add(path)
            file = files[path]
            if not file.is_symlink():
                return file if file.is_file() else None
            path = canonical(pp.join(pp.dirname(path), os.readlink(file)))
        return None

    @lru_cache(None)
    def elf(file):
        try:
            return read_elf(file)
        except (ValueError, struct.error) as exc:
            raise ValueError(f"{file}: {exc}") from exc

    llfile = resolve("/system/etc/llndk.libraries.txt")
    llndk = set()
    if llfile:
        for line in llfile.read_text().splitlines():
            words = line.partition("#")[0].split()
            if words:
                llndk.add(words[0])

    def classify(consumer, obj, name):
        # The loader opens a filename. A matching DT_SONAME elsewhere is not a path.
        candidates = [canonical(name)] if name.startswith("/") else by_name[pp.basename(name)]
        library = "lib64" if obj.bits == 64 else "lib"
        # Android 17 linkerconfig/contents/namespace/vendordefault.cc
        search = {f"/odm/{library}", f"/vendor/{library}", f"/vendor/{library}/hw",
                  f"/vendor/{library}/egl"}
        origin = pp.dirname(consumer)
        for raw in obj.runpath:
            expanded = raw.replace("${ORIGIN}", origin).replace("$ORIGIN", origin)
            if expanded.startswith("/"):
                search.add(canonical(expanded))
        invalid, wrong, review = [], [], []
        for path in candidates:
            if path not in files:
                continue
            file = resolve(path)
            target = elf(file) if file else None
            if not target or not target.shared:
                invalid.append(path)
                continue
            if (obj.bits, obj.machine) != (target.bits, target.machine):
                wrong.append(path)
                continue
            parent = pp.dirname(path)
            if path.startswith(("/vendor/", "/odm/")):
                if name.startswith("/") or ("/" not in name and parent in search):
                    return "vendor", []
            if name in llndk:
                if parent in (f"/system/{library}", f"/system_ext/{library}"):
                    return "llndk", []
                if parent == f"/apex/com.android.runtime/{library}/bionic":
                    return "apex", []
            review.append(path)
        if review:
            return "REVIEW", review
        if wrong:
            return "WRONG_ABI", wrong
        if invalid:
            return "INVALID", invalid
        return "MISSING", []

    counts, resolved, issues = Counter(), Counter(), defaultdict(list)
    for path, file in sorted(files.items()):
        if not path.startswith(("/vendor/", "/odm/")) or file.is_symlink():
            continue
        obj = elf(file)
        if not obj:
            continue
        counts[str(obj.bits)] += 1
        for name in obj.needed:
            status, candidates = classify(path, obj, name)
            if status in ("vendor", "llndk", "apex"):
                resolved[status] += 1
            else:
                issues[status, obj.bits, name, tuple(candidates)].append(path)
    if not counts:
        raise ValueError("no vendor/ODM Android ELF files found")
    return {
        "elfs": dict(counts), "resolved": dict(resolved), "manifests": manifests,
        "unexpanded_apex": opaque, "llndk_available": bool(llfile),
        "issues": [dict(status=status, bits=bits, needed=name, candidates=list(candidates),
                        consumers=consumers)
                   for (status, bits, name, candidates), consumers in sorted(issues.items())],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product_out", type=Path, help="e.g. out/target/product/sagit")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable report")
    parser.add_argument("--strict", action="store_true", help="fail on REVIEW too")
    args = parser.parse_args()
    try:
        report = audit(args.product_out)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("Vendor/ODM ELF by bitness", report["elfs"], "resolved edges", report["resolved"])
        print("Installed lists", ", ".join(report["manifests"]) or "using staged files")
        if not report["llndk_available"]:
            print("No LLNDK list. Cross-partition candidates require review.")
        if report["unexpanded_apex"]:
            print("APEX payloads outside inventory", ", ".join(report["unexpanded_apex"]))
        for issue in report["issues"]:
            print(f"{issue['status']} {issue['bits']}-bit {issue['needed']}")
            for path in issue["consumers"]:
                print("  needed by", path)
            for path in issue["candidates"]:
                print("  candidate", path)
    return int(any(args.strict or i["status"] != "REVIEW" for i in report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
