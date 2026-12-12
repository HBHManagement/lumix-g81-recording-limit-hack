#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_ram_unlock.py — Whitelist-restricted volatile RAM unlock for Lumix G81 V1.60 (EU).

Writes ONLY the single verified volatile RAM halfword:
  0x01f74dac : 0x0000 -> 0x0001

Safety guards enforced in code:
  - Hard whitelist: only 0x01f74dac is accepted.
  - Explicit --yes-write flag is required.
  - Pre-read verifies the current value is 0x0000 before writing.
  - --noop mode writes the current value (0x0000) back to test op 0x9C ACK safely.
  - Immediate read-back verifies the written value.
  - Every pre/post state is logged to GUARD-ram-unlock.jsonl.
  - Volatile only: power off + battery removal (10 s) reverts everything.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g81_service_read import Transport  # noqa: E402
from g81_write_probe import write_half  # noqa: E402

WHITELIST = {
    0x01F74DAC: (0x0000, 0x0001),
}
GUARD_LOG = Path(__file__).resolve().parent.parent / "GUARD-ram-unlock.jsonl"


def log_guard(entry: dict) -> None:
    entry["utc"] = datetime.now(timezone.utc).isoformat()
    with GUARD_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("[guard]", json.dumps(entry, ensure_ascii=False), flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Whitelist-restricted volatile RAM unlock for Lumix G81 (0x01f74dac: 0 -> 1)."
    )
    ap.add_argument(
        "--addr",
        type=lambda s: int(s, 0),
        default=0x01F74DAC,
        help="Target RAM address (default and only allowed: 0x01f74dac).",
    )
    ap.add_argument(
        "--noop",
        action="store_true",
        help="Read current value and write the same value back (safe ACK check).",
    )
    ap.add_argument(
        "--yes-write",
        action="store_true",
        help="Confirm you accept all risk and intentionally allow a volatile op 0x9C write.",
    )
    args = ap.parse_args()

    if not args.yes_write:
        print("ABORT: Pass --yes-write to acknowledge volatile op 0x9C RAM write.", file=sys.stderr)
        return 2

    if args.addr not in WHITELIST:
        print(f"ABORT: Address {args.addr:#010x} is not on the whitelist.", file=sys.stderr)
        return 2

    expected_before, target_value = WHITELIST[args.addr]
    tr = Transport.open()
    before = tr.read_half(args.addr)
    log_guard(
        {
            "action": "ram-unlock-pre",
            "addr": hex(args.addr),
            "before": hex(before),
            "noop": args.noop,
        }
    )

    if before != expected_before:
        print(
            f"STOP: Current value {before:#06x} != expected {expected_before:#06x}. "
            "Do not write; power-cycle and inspect.",
            file=sys.stderr,
        )
        return 1

    write_val = before if args.noop else target_value
    write_half(tr, args.addr, write_val)
    after = tr.read_half(args.addr)
    ok = after == write_val
    log_guard(
        {
            "action": "ram-unlock-post",
            "addr": hex(args.addr),
            "after": hex(after),
            "expected": hex(write_val),
            "ok": ok,
        }
    )
    if not ok:
        print("MISMATCH on read-back -> STOP and power-cycle!", file=sys.stderr)
        return 1

    print("OK" if args.noop else "OK — unplug USB without powering off and verify display timer.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
