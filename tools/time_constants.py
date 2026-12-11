#!/usr/bin/env python3
"""B7: count time constants across the whole dump and print locations of rare values."""
import argparse
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path, help="path to a local binary dump")
    args = parser.parse_args(argv)
    if not args.dump.is_file() or args.dump.stat().st_size < 2:
        parser.error("provide a nonempty dump file containing complete words")
    try:
        import numpy as np
    except ImportError as exc:
        parser.error(f"missing research dependency: {exc}")

    BASE = 0x80507000
    mm2 = np.memmap(args.dump, dtype="<u2", mode="r", shape=(args.dump.stat().st_size // 2,))

    CAND = {
        "1799 (29:59)": 1799, "1800 (30:00)": 1800, "1801": 1801,
        "1798 (29:58)": 1798, "1770": 1770, "3600 (1h)": 3600,
        "3599": 3599, "2400 (40min)": 2400, "1200 (20min)": 1200,
        "600 (10min)": 600, "7200 (2h)": 7200, "28*60=1680": 1680,
    }
    print(f"=== Frequency in the dump ({args.dump.stat().st_size} bytes) ===")
    for name, v in CAND.items():
        n = int((mm2 == v).sum())
        print(f"  {name:16s} = {v:6d}   {n:9d}")

    print("\n=== Locations of the rare ones ===")
    for name, v in CAND.items():
        idx = np.nonzero(mm2 == v)[0]
        if len(idx) > 200:
            continue
        print(f"  {name}: {len(idx)} locations")
        for i in idx[:12]:
            print(f"     file offset {int(i)*2:#x}  RAM {BASE + int(i)*2:#010x}")

    print("\n=== Matrix at 0x2BC00 (uint16 grid, 16 per row) ===")
    window_end = min(0x2BE40, len(mm2) * 2)
    if window_end <= 0x2BC00:
        print("Matrix unavailable in this dump.")
    else:
        print(f"Available bytes: 0x2bc00 through {window_end:#x} (exclusive)")
        for off in range(0x2BC00, window_end, 32):
            vals = mm2[off // 2:min((off + 32) // 2, window_end // 2)]
            print(f"  {off:#08x}: " + " ".join(f"{int(value):5d}" for value in vals))

    print("\n=== 0x0708 (1800) near the matrix? ===")
    lo, hi = 0x2B000 // 2, min(0x2E000 // 2, len(mm2))
    if hi <= lo:
        print("Search window unavailable in this dump.")
    else:
        print(f"Available bytes: {lo * 2:#x} through {hi * 2:#x} (exclusive)")
        found = np.nonzero(mm2[lo:hi] == 1800)[0]
        print(f"  Matches in the available window: {len(found)}")
        for index in found[:10]:
            print(f"     RAM {BASE + (lo + int(index)) * 2:#010x}")
    print("DONE")


if __name__ == '__main__':
    raise SystemExit(main())
