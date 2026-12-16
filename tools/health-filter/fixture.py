#!/usr/bin/env python3
"""Validate the two audited sagit health filters and emit a fixed test fixture."""
import hashlib
from pathlib import Path
import struct
import sys

# Only the before and after programs built by the sagit clang-r596125 toolchain.
KNOWN = {
    "f158aa746254d9521ad8662cbebf6361464f5607569898307e5e0a07d9c34fa5": ("original", 50),
    "15eef5afccafc20fdafebd86bd8c6450a2309516c8246debec4bfa8bc19f2aa9": ("unrolled", 2152),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_program(obj):
    data = obj.read_bytes()
    require(data[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", data, 16) == (1, 247),
            "expected little-endian BPF ELF")
    off, = struct.unpack_from("<Q", data, 40)
    width, count, names = struct.unpack_from("<HHH", data, 58)
    require(width == 64 and 0 < names < count and off + width * count <= len(data), "bad headers")
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, off + i * width) for i in range(count)]

    def body(row):
        start, length = row[4:6]
        require(start + length <= len(data), "section truncated")
        return data[start:start + length]

    strings = body(sections[names])
    named = {}
    for index, row in enumerate(sections):
        name = strings[row[0]:strings.index(b"\0", row[0])].decode("ascii")
        if name in ("critical", "progs", "skfilter/power_supply", "license"):
            require(name not in named, "ambiguous health filter")
            named[name] = (index, body(row))
    idx, prog = named["skfilter/power_supply"]
    require(not any(r[1] in (4, 9) and r[7] == idx and r[5] for r in sections),
            "unexpected filter relocations")
    require(named["critical"][1].rstrip(b"\0") == b"healthd", "missing healthd marker")
    require(named["license"][1].rstrip(b"\0") == b"Apache 2.0", "wrong license")
    metadata = named["progs"][1]
    require(len(metadata) == 92 and struct.unpack_from("<IIIIB", metadata) ==
            (0, 1000, 0, 0xffffffff, 0), "unexpected ownership, version limits or optional flag")
    return prog


def main():
    program = read_program(Path(sys.argv[1]))
    key = hashlib.sha256(program).hexdigest()
    require(key in KNOWN, "only reviewed healthd filters are supported")
    name, size = KNOWN[key]
    require(len(program) == size * 8 and size <= 4096, "wrong instruction count")
    code = list(struct.iter_unpack("<BBhi", program))
    # Clang emits only forward branch displacements in this fixed unrolled program.
    if name == "unrolled":
        require(len(program) < 20 * 1024 - 1024, "insufficient socket accounting headroom")
        offsets = [imm for op, _, _, imm in code if op == 0x20]
        require(offsets == [i + pos for i in range(32, 256) for pos in (0, 4, 7)],
                "unexpected marker scan range")
        for pc, (op, _, offset, imm) in enumerate(code):
            if op == 0x85:
                require(imm == 26, "unexpected helper")
            elif op & 7 == 5 and op != 0x95:
                require(0 <= offset < size - pc - 1, "non-forward jump or target outside program")
    with Path(sys.argv[2]).open("x", encoding="ascii") as f:
        f.write("static const struct bpf_insn health_program[] = {\n")
        for op, regs, offset, imm in code:
            f.write(f"    {{{op}, {regs & 15}, {regs >> 4}, {offset}, {imm}}},\n")
        f.write("};\n")
    print(name, size, key)


if __name__ == "__main__":
    main()
