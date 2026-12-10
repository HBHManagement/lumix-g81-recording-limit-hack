#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_sigbypass.py — Volatile RAM ECDSA signature-bypass for the Lumix DMC-G81.

This tool writes a single volatile 16-bit RAM flag that disables the
ECDSA firmware-signature check during the SD firmware update process.
Without this bypass, an unsigned custom firmware (CFW) image is rejected
with error 0x80000065.

**What it does:**
  Sets 0x01d9a6cc: 0x0001 → 0x0000 (disables ECDSA verification in the
  dispatcher at 0x8017c998).

**Safety:**
  - Hard whitelist: ONLY 0x01d9a6cc is accepted (no other address).
  - Pre-read verifies the current value is 0x0001 before writing.
  - --noop mode writes the same value back (safe ACK test, changes nothing).
  - Immediate read-back verifies the written value.
  - Every pre/post state is logged to GUARD-sigbypass.jsonl.
  - 100 % volatile: power off + battery removal (10 s) reverts everything.
  - The tool does NOT flash firmware — it only prepares the RAM for the
    SD update route (press ▶ on the camera to start the actual flash).

Requirements:
  - pyusb + libusb-package: pip install pyusb libusb-package
  - Camera in USB service mode (VID 04DA, PID 2370)
  - Do NOT press the Playback (▶) button before running this tool

Usage:
  # Test the ACK (safe, changes nothing):
  python3 tools/g81_sigbypass.py --noop --yes-write

  # Perform the bypass:
  python3 tools/g81_sigbypass.py --yes-write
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

WHITELIST = {0x01D9A6CC: (0x0001, 0x0000)}
GUARD_LOG = Path(__file__).resolve().parent.parent / "GUARD-sigbypass.jsonl"


def log_guard(entry: dict) -> None:
    entry["utc"] = datetime.now(timezone.utc).isoformat()
    with GUARD_LOG.open("a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("[guard]", json.dumps(entry, ensure_ascii=False), flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Volatile RAM ECDSA signature bypass for Lumix G81 firmware update.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--addr", type=lambda s: int(s, 0), default=0x01D9A6CC,
                    help="Target address (default and only allowed: 0x01d9a6cc)")
    ap.add_argument("--noop", action="store_true",
                    help="Read current value and write the same value back (safe ACK test)")
    ap.add_argument("--yes-write", action="store_true",
                    help="Confirm you accept all risk and intentionally allow a volatile Op 0x9C write")
    args = ap.parse_args()

    if not args.yes_write:
        print("ABORT: Pass --yes-write to acknowledge volatile Op 0x9C RAM write.", file=sys.stderr)
        return 2

    if args.addr not in WHITELIST:
        print(f"ABORT: Address {args.addr:#010x} is not on the whitelist.", file=sys.stderr)
        return 2

    expected_before, target_value = WHITELIST[args.addr]
    tr = Transport.open()
    before = tr.read_half(args.addr)
    log_guard({"action": "sigbypass-pre", "addr": hex(args.addr), "before": hex(before), "noop": args.noop})

    if before != expected_before:
        print(f"STOP: Current value {before:#06x} != expected {expected_before:#06x}", file=sys.stderr)
        print("Your firmware may differ, or the bypass was already applied.", file=sys.stderr)
        return 1

    write_value = before if args.noop else target_value
    write_half(tr, args.addr, write_value)
    after = tr.read_half(args.addr)
    ok = after == write_value
    log_guard({"action": "sigbypass-post", "addr": hex(args.addr), "after": hex(after),
               "expected": hex(write_value), "ok": ok})

    if ok:
        print("OK" if not args.noop else "OK (noop — no change)")
        if not args.noop:
            print("\nECDSA signature check is now DISABLED (volatile, RAM only).")
            print("Next steps:")
            print("  1. Unplug USB cable (do NOT power off the camera)")
            print("  2. Insert SD card with G80__V17.bin in the root")
            print("  3. Press ▶ (Playback) to trigger the firmware update")
            print("  4. Confirm the update on the camera screen")
            print("  5. Wait for the camera to restart automatically")
    else:
        print("DEVIATION — STOP, power-cycle the camera (remove battery 10 s)!", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
