"""Screen device allow rules against m4-expanded platform neverallows.

This is an early static check. The complete vendor attribute graph, xperms,
and compiled policy must still be checked by Android's WSL2 build.
"""
from collections import defaultdict
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "repos/ref"
POLICY = REF / "android_system_sepolicy"
DEVICES = ROOT / "repos/device/xiaomi"


def expand(variant, flag):
    dirs = [POLICY / name for name in ("public", "private", "vendor")]
    qcom = REF / "android_device_qcom_sepolicy"
    for family in ("generic", "qva"):
        dirs += [qcom / family / name for name in
                 ("public", "public/attribute", "private", "product/public", "product/private")]
    dirs += [qcom / "legacy/vendor" / name for name in ("common/sysmonapp", "ssg", "common", "msm8998")]
    if variant == "userdebug":
        dirs.append(qcom / "legacy/vendor/test")
    sources = [POLICY / "flagging/flagging_macros"]
    sources += [p for d in dirs for p in sorted(d.glob("*macros"))]
    sources.append(REF / "lineage_te_macros")
    sources += [p for d in dirs for p in (*d.glob("attributes"), *sorted(d.glob("*.te")))]
    platform = "\n".join(p.read_text() for p in sources)
    local = sorted(DEVICES.glob("*/sepolicy/**/attributes")) + sorted(DEVICES.glob("*/sepolicy/**/*.te"))
    device = "\n".join(p.read_text() for p in local)
    if re.search(r"(?m)^\s*permissive\s", device):
        raise ValueError("permissive domain in device policy")
    flags = sorted(set(re.findall(r"is_flag_(?:enabled|disabled)\(([A-Z][A-Z0-9_]*)", platform)))
    args = ["m4", "-Dtarget_full_treble=true", "-Dtarget_compatible_property=true",
            "-Dtarget_enforce_sysprop_owner=true", "-Dtarget_board_api_level=202604",
            f"-Dtarget_build_variant={variant}", *[f"-Dtarget_flag_{key}={flag}" for key in flags]]
    marker = "__SAGIT_DEVICE_POLICY__"
    output = subprocess.run(args, input=f"{platform}\n{marker}\n{device}\n", text=True,
                            check=True, stdout=subprocess.PIPE).stdout
    base, local = re.sub(r"#.*", "", output).split(marker)
    if re.search(r"\b\w+\s*\(", local):
        raise ValueError("unexpanded device policy macro")
    return base, local


def rules(text, keyword):
    """Read four SELinux sets, retaining exclusions and complements."""
    for found in re.finditer(r"(?m)^\s*" + keyword + r"\s+([^;]+);", text):
        line = " ".join(found[1].split())
        tokens = re.findall(r"[{}:~]|[^\s{}:~]+", line)[::-1]

        def group():
            invert = tokens[-1] == "~"
            if invert:
                tokens.pop()
            item = tokens.pop()
            values = set()
            if item == "{":
                depth = 1
                while depth:
                    item = tokens.pop()
                    if item == "{":
                        depth += 1
                    elif item == "}":
                        depth -= 1
                    else:
                        values.add(item)
            else:
                values.add(item)
            return values, invert

        try:
            src, dst = group(), group()
            if tokens.pop() != ":":
                raise ValueError
            cls, perms = group(), group()
            if tokens:
                raise ValueError
        except (IndexError, ValueError) as error:
            raise ValueError(f"unsupported {keyword} syntax: {line}") from error
        yield src, dst, cls, perms, line


def members(expr, attrs, universe):
    names, invert = expr
    allowed, excluded = set(), set()
    for name in names:
        key = name.lstrip("-")
        values = universe if key == "*" else attrs.get(key, {key})
        (excluded if name.startswith("-") else allowed).update(values)
    allowed -= excluded
    return universe - allowed if invert else allowed


def screen(base, device):
    policy = base + "\n" + device
    attrs = defaultdict(set)
    for typ, tags in re.findall(r"(?m)^\s*type(?:attribute)?\s+([\w-]+)([^;]*);", policy):
        for tag in re.findall(r"[\w-]+", tags):
            attrs[tag].add(typ)
    allows = list(rules(device, "allow"))
    forbidden = list(rules(policy, "neverallow"))
    if not allows or not forbidden:
        raise ValueError("empty device or platform policy")
    # Expand only types referenced by local grants. Resolve '*' and '~' in
    # neverallows relative to this finite set, including the SELinux self alias.
    grants = []
    all_src, all_dst, classes, permissions = set(), set(), set(), set()
    for src, dst, cls, perms, line in allows:
        if any(invert or "*" in values for values, invert in (src, dst, cls, perms)):
            raise ValueError(f"unbounded device allow: {line}")
        subjects, targets = members(src, attrs, set()), members(dst, attrs, set())
        for subject in subjects:
            for target in targets:
                obj = subject if target == "self" else target
                all_src.add(subject)
                all_dst.add(obj)
                classes.update(cls[0])
                permissions.update(perms[0])
                grants.append((subject, obj, cls[0], perms[0], line))
    for src, dst, cls, perms, rule in forbidden:
        subjects = members(src, attrs, all_src) & all_src
        if not subjects:
            continue
        targets = members(dst, attrs, all_dst)
        kinds = members(cls, {}, classes)
        blocked = members(perms, {}, permissions)
        for subject, obj, kind, access, line in grants:
            if subject not in subjects or not kind & kinds or not access & blocked:
                continue
            if obj in targets or ("self" in targets and subject == obj):
                raise ValueError(f"allow {line} conflicts with neverallow {rule} ({subject}, {obj})")
    return len(allows), len(forbidden)


def main():
    for variant in ("user", "userdebug"):
        for flag in ("false", "true"):
            base, device = expand(variant, flag)
            allowed, blocked = screen(base, device)
            print(f"SEPolicy preflight {variant} flags={flag}: {allowed} allows / {blocked} neverallows")


if __name__ == "__main__":
    main()
