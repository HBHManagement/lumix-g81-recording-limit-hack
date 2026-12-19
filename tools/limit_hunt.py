#!/usr/bin/env python3
"""Search the raw ROM dumps for any representation of the recording limit.

Searches candidate encodings of 30 minutes / 1800 seconds:
seconds, minutes, frames at 25/30/60 fps, milliseconds, and the
"limit + 1" / "limit - 1" neighbours that usually mark a valid range.

Works on both the raw dump and the byte-swapped (plain[i] = raw[i^1]) form.

Usage: python3 tools/limit_hunt.py <file> [<file> ...]
Read-only.
"""
import argparse
from heapq import nsmallest
from operator import itemgetter
from pathlib import Path
import struct

CANDIDATES = {
    '30 min (s)': [1800, 1799, 1801, 1802],
    '30 (raw)': [30, 29, 31, 32],
    '1800 s in ms': [1800000, 1799999, 1800001],
    '45 min (GH series)': [2700],
    '29:56 (Panasonic default)': [1796, 1795],
    '25 fps frames': [1800 * 25],
    '30 fps frames': [1800 * 30],
    '60 fps frames': [1800 * 60],
    '0x0e10': [0x0E10],
    '899 (AVCHD split)': [899, 900, 901],
    '999 (file split)': [999, 1000, 1001],
    '4GiB limit': [0xFFFFFFFF, 0xFFF00000],
    '0x6DDD00 (7.2MB/s*1800)': [0x6DDD00, 7000000],
}

PATTERNS = [(fmt, w) for fmt, w in (('<H', 2), ('<I', 4), ('>H', 2), ('>I', 4))]


def find_all(buf, values, fmt, width):
    for v in dict.fromkeys(values):
        try:
            pat = struct.pack(fmt, v)
        except struct.error:
            continue
        start = 0
        while True:
            i = buf.find(pat, start)
            if i < 0:
                break
            yield v, i, fmt, width
            start = i + 1


def summarize_hits(buf, values):
    total = 0

    def counted_matches():
        nonlocal total
        for fmt, width in PATTERNS:
            for hit in find_all(buf, values, fmt, width):
                total += 1
                yield hit

    first = nsmallest(6, counted_matches(), key=itemgetter(1))
    return total, first


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    for path in parser.parse_args(argv).files:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            parser.error(str(exc))
        plain = bytearray(raw)
        for i in range(0, len(raw) - 1, 2):
            plain[i], plain[i + 1] = raw[i + 1], raw[i]
        print('=== %s (%d B) ===' % (path, len(raw)))
        for form, buf in (('raw', raw), ('swapped', plain)):
            total = 0
            for group, values in CANDIDATES.items():
                count, first = summarize_hits(buf, values)
                total += count
                for v, off, fmt, width in first:
                    exp = len(buf) / (256 ** width)
                    print('  [%s] %-26s %-4s %8d @0x%05x  (chance %.2f)'
                          % (form, group, fmt, v, off, exp))
            print('  -- %s: %d Treffer gesamt' % (form, total))


if __name__ == '__main__':
    main()