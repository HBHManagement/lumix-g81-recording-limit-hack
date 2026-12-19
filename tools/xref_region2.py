#!/usr/bin/env python3
"""Second evidence set: does the region table exist more than once? How is it addressed?

1) Count absolute words equal to 0x80530000 / 0x80532C00 / 0x80532D16 (0 = no absolute path)
2) All occurrences of the uint16 pattern 0,600,1200,1800,2400 in the dump
3) Plausibility of the disassembly at the start of the dump (is 0x80507000 code?)
"""
import argparse
import mmap
import struct
from pathlib import Path


REGION_SEQUENCE = struct.pack('<5H', 0, 600, 1200, 1800, 2400)


def sequence_offsets(data):
    start = 0
    while (offset := data.find(REGION_SEQUENCE, start)) != -1:
        start = offset + 1
        if offset % 2 == 0:
            yield offset


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path, help="path to a local binary dump")
    args = parser.parse_args(argv)
    if not args.dump.is_file() or args.dump.stat().st_size < 4:
        parser.error("provide a nonempty dump file containing complete words")
    try:
        import numpy as np
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB
    except ImportError as exc:
        parser.error(f"missing research dependency: {exc}")

    BASE = 0x80507000
    TARGETS = [0x80530000, 0x80532C00, 0x80532D16, 0x80534000, 0x80520000]

    mm4 = np.memmap(args.dump, dtype="<u4", mode="r", shape=(args.dump.stat().st_size // 4,))
    print("=== absolute words ===")
    for t in TARGETS:
        n = int((mm4 == t).sum())
        print(f"  {t:#010x}: {n}")

    print("\n=== uint16 pattern 0,600,1200,1800,2400 ===")
    matches = 0
    with args.dump.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        for offset in sequence_offsets(raw):
            matches += 1
            if matches <= 20:
                print(f"    file offset {offset:#x}  RAM {BASE + offset:#010x}")
    print(f"  complete matches: {matches}")
    print("\n=== disassembly sample at start of dump ===")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    raw = np.memmap(args.dump, dtype="u1", mode="r")
    for off in (0x0, 0x1000, 0x10000, 0x2BC00, 0x400000):
        buf = bytes(raw[off:off + 32])
        if len(buf) < 2:
            print(f"  Offset {off:#08x}: unavailable in this dump")
            continue
        instructions = list(md.disasm(buf, BASE + off))[:8]
        detail = " | ".join(f"{i.mnemonic} {i.op_str}" for i in instructions)
        print(f"  Offset {off:#08x} ({len(buf)} bytes): {detail or 'no decoded instructions'}")
    print("\n=== hexdump around file offset 0x2BC00 ===")
    buf = bytes(raw[0x2BBE0:0x2BC60])
    if not buf:
        print("Hexdump window unavailable in this dump.")
    for i in range(0, len(buf), 16):
        print(f"  {0x2BBE0+i:#08x}: " + " ".join(f"{b:02x}" for b in buf[i:i+16]))
    print("DONE")


if __name__ == '__main__':
    raise SystemExit(main())
