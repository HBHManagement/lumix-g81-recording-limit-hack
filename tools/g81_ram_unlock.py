#!/usr/bin/env python3
"""Disabled legacy entry point for USB memory writes."""

import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addr", type=lambda value: int(value, 0), help=argparse.SUPPRESS)
    parser.add_argument("--noop", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--yes-write", action="store_true", help=argparse.SUPPRESS)
    parser.parse_args()
    print("USB writes disabled. The read-only protocol cannot reliably identify a supported body and firmware.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
