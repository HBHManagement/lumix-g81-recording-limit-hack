#!/usr/bin/env python3
"""Constant scan for large blobs (>1 MiB guard rail: script stays scannable).

Usage: python3 tools/const_scan.py <file> [<file> ...]
Read-only.
"""
import pathlib
import sys

FAMILY = {1800: '1800s', 1799: '1799', 1801: '1801', 1770: '1770', 3600: '3600',
          1798: '1798', 1800000: '1.8M', 30: '30s'}


def scan(path):
    p = pathlib.Path(path).read_bytes()
    print('=== %s (%d B) ===' % (path, len(p)))
    hits = {}
    for v, name in FAMILY.items():
        for width in (2, 3, 4):
            if v >= 1 << (8 * width):
                continue
            for order in ('big', 'little'):
                n = p.count(v.to_bytes(width, order))
                if n:
                    hits['%s/%dB/%s' % (name, width, order)] = n
    if hits:
        for k, v in sorted(hits.items(), key=lambda x: -x[1]):
            print('  %-18s %d' % (k, v))
    else:
        print('  kein Treffer')
    print('  Zufallserwartung: 2B %.1f | 3B %.2f | 4B %.3f'
          % (len(p) / 65536, len(p) / 16777216, len(p) / 4294967296))


if __name__ == '__main__':
    for f in sys.argv[1:]:
        scan(f)