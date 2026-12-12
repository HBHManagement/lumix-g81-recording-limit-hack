#!/usr/bin/env python3
"""Read-only 1024-byte block snapshot tool over Panasonic USB service mode.

Strictly read-only: uses only Transport.read_block (Op 0x5C, never Op 0x9C).
Saves a JSON snapshot with timestamp and hex-encoded 1 KiB blocks so you have
an exact baseline before any volatile RAM experiment.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g81_service_read import (  # noqa: E402
    BLOCK_BYTES, DEFAULT_PAUSE_MS, Transport, validate_dump_range,
)
from new_outputs import print_diagnostic, reserve_new_output  # noqa: E402

# Default 1 KiB-aligned blocks covering the EU recording-limit flags (G81 V1.60)
DEFAULT_BLOCKS = [
    0x00040400,  # covers 0x00040426, 0x00040428
    0x80040400,  # covers 0x80040426 (cached)
    # [REDACTED] — signature-policy RAM block omitted for legal reasons
    0x01D9C400,  # covers 0x01d9c51c, 0x01d9c520, 0x01d9c524
    0x01F74C00,  # covers 0x01f74dac
]


def load_plan(path: Path | None) -> list[int]:
    if path is None:
        return list(DEFAULT_BLOCKS)
    obj = json.loads(path.read_text(encoding="utf-8"))
    raw = obj.get("addresses", obj.get("adressen")) if isinstance(obj, dict) else obj
    if not isinstance(raw, list) or not raw:
        raise ValueError("Snapshot plan must contain a nonempty address list.")

    addresses = []
    for value in raw:
        if type(value) is int:
            address = value
        elif isinstance(value, str):
            address = int(value, 16)
        else:
            raise ValueError("Block addresses must be integers or hexadecimal strings.")
        validate_dump_range(address, 1, 0)
        addresses.append(address)
    if len(set(addresses)) != len(addresses):
        raise ValueError("Snapshot plan contains duplicate block addresses.")
    return addresses


def read_snapshot(transport, addresses, pause_ms, started):
    blocks = {}
    errors = {}
    active = None
    try:
        for index, address in enumerate(addresses, 1):
            key = f"{address:#010x}"
            try:
                active = key
                data = transport.read_block(address, pause_ms)
                if len(data) != BLOCK_BYTES:
                    raise RuntimeError("Incomplete block response.")
                blocks[key] = data.hex()
                active = None
            except (OSError, RuntimeError, ValueError, OverflowError) as exc:
                errors[key] = str(exc)
                active = None
                print_diagnostic(f"ERROR {key}: {exc}", file=sys.stderr)
                # The next response could belong to the failed request.
                break
            if index % 26 == 0:
                print_diagnostic(f"  {index}/{len(addresses)}  ({time.time() - started:.0f} s)")
    except KeyboardInterrupt:
        if active is not None and active not in blocks and active not in errors:
            errors[active] = "Read interrupted"
        return blocks, errors, True
    return blocks, errors, False


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Read-only 1 KiB RAM block snapshot via USB service mode (Op 0x5C)."
    )
    ap.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="Optional JSON file with block base addresses (default: 4 G81 V1.60 blocks; signature-gate block redacted).",
    )
    ap.add_argument("--out", type=Path, required=True, help="New JSON snapshot file.")
    ap.add_argument("--pause-ms", type=int, default=DEFAULT_PAUSE_MS, help="Delay before reading a block response in ms.")
    args = ap.parse_args()

    with ExitStack() as reservations:
        try:
            addrs = load_plan(args.plan)
            for address in addrs:
                validate_dump_range(address, 1, args.pause_ms)
            publish = reservations.enter_context(reserve_new_output(args.out))
        except (ValueError, OSError) as exc:
            ap.error(str(exc))
        return capture_snapshot(args, addrs, publish)


def capture_snapshot(args, addrs, publish) -> int:
    t0 = time.time()
    try:
        tr = Transport.open()
    except (RuntimeError, ValueError, OSError) as exc:
        print_diagnostic(f"USB connection failed: {exc}", file=sys.stderr)
        return 1
    blocks, errors, interrupted = read_snapshot(tr, addrs, args.pause_ms, t0)

    report = {
        "timestamp": time.time(),
        "timestamp_text": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_s": round(time.time() - t0, 1),
        "block_bytes": BLOCK_BYTES,
        "requested_addresses": [f"{address:#010x}" for address in addrs],
        "errors": len(errors),
        "error_details": errors,
        "interrupted": interrupted,
        "blocks": blocks,
    }
    try:
        publish((json.dumps(report, indent=2) + "\n").encode("utf-8"))
    except KeyboardInterrupt:
        print_diagnostic("Snapshot publication interrupted.", file=sys.stderr)
        return 130
    except (OSError, ValueError) as exc:
        print_diagnostic(f"Could not save snapshot: {exc}", file=sys.stderr)
        return 130 if interrupted else 1
    status = "Incomplete" if errors or interrupted else "Complete"
    print_diagnostic(
        f"{status}: {len(blocks)} blocks x {BLOCK_BYTES} B, {len(errors)} errors, "
        f"{time.time() - t0:.0f} s -> {args.out}"
    )
    return 130 if interrupted else int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
