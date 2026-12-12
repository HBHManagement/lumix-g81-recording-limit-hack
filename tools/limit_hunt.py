#!/usr/bin/env python3
"""Search the raw ROM dumps for any representation of the recording limit.

Tries the whole family of plausible encodings of 30 minutes / 1800 seconds:
seconds, minutes, frames at 25/30/50/60 fps, milliseconds, and the
"limit + 1" / "limit - 1" neighbours that usually mark a valid range.

Works on both the raw dump and the byte-swapped (plain[i] = raw[i^1]) form.

Usage: python3 tools/limit_hunt.py <file> [<file> ...]
Read-only.
"""
import pathlib
import struct
import sys

CANDIDATES = {
    '30 min (s)': [1800, 1799, 1801, 1802],
    '30 (raw)': [30, 29, 31, 32],
    '1800 s in ms': [1800000, 1799999, 1800001],
    '30 min in ms': [1800000],
    '45 min (GH series)': [2700],
    '29:56 (Panasonic default)': [1796, 1795],
    '25 fps frames': [1800 * 25, 45000],
    '30 fps frames': [1800 * 30, 54000],
    '60 fps frames': [1800 * 60, 108000],
    '0x0e10': [0x0E10],
    '0x0708 (1800 LE-ish)': [0x0708],
    '899 (AVCHD split)': [899, 900, 901],
    '999 (file split)': [999, 1000, 1001],
    '4GiB limit': [0xFFFFFFFF, 0xFFF00000],
    '0x6DDD00 (7.2MB/s*1800)': [0x6DDD00, 7200000, 7000000],
}

PATTERNS = [(fmt, w) for fmt, w in (('<H', 2), ('<I', 4), ('>H', 2), ('>I', 4))]


def find_all(buf, values, fmt, width):
    hits = []
    for v in values:
        try:
            pat = struct.pack(fmt, v)
        except struct.error:
            continue
        start = 0
        while True:
            i = buf.find(pat, start)
            if i < 0:
                break
            hits.append((v, i, fmt, width))
            start = i + 1
    return hits


def main():
    for path in sys.argv[1:]:
        raw = pathlib.Path(path).read_bytes()
        plain = bytes(raw[i ^ 1] if i % 2 == 0 and i + 1 < len(raw) else raw[i]
                      for i in range(len(raw)))
        # simpler: byte pairs swapped
        plain = bytearray(raw)
        for i in range(0, len(raw) - 1, 2):
            plain[i], plain[i + 1] = raw[i + 1], raw[i]
        plain = bytes(plain)
        print('=== %s (%d B) ===' % (path, len(raw)))
        for label, form, buf in (('raw', raw, None), ('swapped', plain, None)):
            pass
        for form, buf in (('raw', raw), ('swapped', plain)):
            total = 0
            for group, values in CANDIDATES.items():
                hits = []
                for fmt, width in PATTERNS:
                    hits += find_all(buf, values, fmt, width)
                if hits:
                    total += len(hits)
                    for v, off, fmt, width in sorted(hits, key=lambda h: h[1])[:6]:
                        exp = len(buf) / (256 ** width)
                        print('  [%s] %-26s %-4s %8d @0x%05x  (chance %.2f)'
                              % (form, group, fmt, v, off, exp))
            print('  -- %s: %d Treffer gesamt' % (form, total))


if __name__ == '__main__':
    main()