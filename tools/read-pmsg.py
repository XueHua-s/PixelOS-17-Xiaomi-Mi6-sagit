#!/usr/bin/env python3
"""Read local Android pmsg text records. Default output omits message contents."""
import argparse
from collections import Counter
from pathlib import Path
import struct

# system/logging/liblog/include/private/android_logger.h, packed little endian.
HEADER = struct.Struct("<BHHHBHII")


def records(data):
    offset = 0
    while offset + HEADER.size < len(data):
        magic, length, uid, pid, buffer, tid, sec, ns = HEADER.unpack_from(data, offset)
        end = offset + length
        if (magic != ord("l") or not HEADER.size < length <= 4096 + HEADER.size
                or end > len(data) or buffer > 7 or ns >= 10**9):
            # A circular buffer can start in the middle of a message.
            offset += 1
            continue
        yield sec, ns, pid, buffer, data[offset + HEADER.size:end]
        offset = end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--text", action="store_true", help="print private text locally")
    args = parser.parse_args()
    rows = list(records(args.path.read_bytes()))
    if not rows:
        parser.error("no complete pmsg records")
    print("buffers", dict(Counter(row[3] for row in rows)))
    for label, row in (("first", rows[0]), ("last", rows[-1])):
        print(label, f"{row[0]}.{row[1]:09d}")
    if args.text:
        for sec, ns, pid, buffer, payload in rows:
            if buffer in (0, 1, 3, 4):
                print(f"{sec}.{ns:09d}", pid, buffer, payload[0], repr(
                    payload[1:].rstrip(b"\0").decode("utf-8", "replace")))


if __name__ == "__main__":
    main()
