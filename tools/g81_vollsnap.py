#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_vollsnap.py — Read-only 1 KiB RAM block snapshot over Panasonic USB service mode.

Strictly read-only: uses only Transport.read_block (op 0x5C, never op 0x9C).
Saves a local JSON baseline snapshot before running the volatile RAM unlock.

Usage:
    python3 tools/g81_vollsnap.py --out pre-snapshot.json
    python3 tools/g81_vollsnap.py --plan reports/g81-vollsnap-plan-min.json --out pre-snapshot.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g81_service_read import BLOCK_BYTES, Transport  # noqa: E402

# Default 4 safe 1 KiB-aligned blocks covering Stage A & target flag (G81 V1.60)
DEFAULT_BLOCKS = [
    0x00040400,  # covers 0x00040426, 0x00040428 (read-only baseline)
    0x80040400,  # covers 0x80040426 (cached alias)
    0x01D9C400,  # covers 0x01d9c51c, 0x01d9c520, 0x01d9c524
    0x01F74C00,  # covers 0x01f74dac (target volatile flag)
]


def load_plan(path: Path | None) -> list[int]:
    if path is None:
        return list(DEFAULT_BLOCKS)
    obj = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(obj, dict):
        raw = obj.get("addresses") or obj.get("adressen")
        if raw is None:
            raise ValueError("Plan JSON must contain an 'addresses' list.")
    else:
        raw = obj
    return [int(a, 16) if isinstance(a, str) else int(a) for a in raw]


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Read-only 1 KiB RAM block snapshot via USB service mode (op 0x5C)."
    )
    ap.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="Optional JSON file with 1 KiB-aligned block addresses (default: 4 G81 V1.60 blocks).",
    )
    ap.add_argument("--out", type=Path, required=True, help="Output JSON snapshot file (keep local).")
    ap.add_argument("--pause-ms", type=int, default=100, help="Delay between block reads in ms (default: 100).")
    args = ap.parse_args()

    addrs = load_plan(args.plan)
    t0 = time.time()
    tr = Transport.open()
    blocks: dict[str, str] = {}
    errors = 0
    for i, addr in enumerate(addrs, 1):
        try:
            data = tr.read_block(addr, args.pause_ms)
            blocks[f"{addr:#010x}"] = data.hex()
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"ERROR {addr:#010x}: {exc}", file=sys.stderr)
        if i % 26 == 0:
            print(f"  {i}/{len(addrs)}  ({time.time() - t0:.0f} s)")

    args.out.write_text(
        json.dumps(
            {
                "timestamp": time.time(),
                "timestamp_text": time.strftime("%Y-%m-%d %H:%M:%S"),
                "duration_s": round(time.time() - t0, 1),
                "block_bytes": BLOCK_BYTES,
                "errors": errors,
                "blocks": blocks,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"OK {len(blocks)} blocks x {BLOCK_BYTES} B, {errors} errors, "
        f"{time.time() - t0:.1f} s -> {args.out}"
    )
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
