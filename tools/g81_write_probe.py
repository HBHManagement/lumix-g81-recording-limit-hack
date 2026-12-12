#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_write_probe.py — Low-level 16-bit volatile RAM write primitive (op 0x9C).

Imported by tools/g81_ram_unlock.py. Can also be run standalone for a safe
no-op ACK check (--noop --yes-write) on a scratch RAM slot.

Hard safety guard enforced inside write_half():
  - Refuses ANY address inside the EEPROM shadow windows
    (0x00040000..0x00048FFF and 0x80040000..0x80048FFF), including the
    region/model code at 0x00040428.

For unlocking the 29:59 recording limit, ALWAYS use tools/g81_ram_unlock.py
(strictly whitelisted to 0x01f74dac).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g81_service_read import FRAME_BYTES, TIMEOUT_MS, Transport, frame_sum  # noqa: E402

OP_WRITE = 0x9C
ACK = bytes.fromhex("0800ff01000000000000000000000000")
GUARD = Path(__file__).resolve().parent.parent / "GUARD-write-probe.jsonl"

# Hard-blocked EEPROM shadow ranges (uncached + cached alias)
FORBIDDEN_RANGES = (
    (0x00040000, 0x00048FFF),
    (0x80040000, 0x80048FFF),
)


def assert_not_eeprom_shadow(addr: int) -> None:
    for lo, hi in FORBIDDEN_RANGES:
        if lo <= addr <= hi:
            raise ValueError(
                f"SAFETY BLOCK: {addr:#010x} is inside the EEPROM shadow window "
                f"({lo:#010x}..{hi:#010x}) — write refused."
            )


def build_write_frame(addr: int, value: int) -> bytes:
    tx = bytearray(FRAME_BYTES)
    tx[0] = 8
    tx[2] = 0xFF
    tx[3] = OP_WRITE
    tx[4:8] = addr.to_bytes(4, "little")
    tx[8:10] = (value & 0xFFFF).to_bytes(2, "little")
    tx[14] = frame_sum(bytes(tx))
    return bytes(tx)


def log(entry: dict) -> None:
    entry["utc"] = datetime.now(timezone.utc).isoformat()
    with GUARD.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("[guard]", json.dumps(entry, ensure_ascii=False), flush=True)


def exchange_w(t: Transport, tx: bytes) -> bytes:
    t._prepare(0)
    t.device.write(t.out_ep, tx, timeout=TIMEOUT_MS)
    time.sleep(0.1)
    t._prepare(1)
    typ = bytes(t.device.read(t.in_ep, 1, timeout=TIMEOUT_MS))
    if typ != b"\x08":
        raise RuntimeError(f"Unexpected type byte: {typ.hex()} (expected 08)")
    t._prepare(1)
    return bytes(t.device.read(t.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))


def write_half(t: Transport, addr: int, value: int) -> None:
    assert_not_eeprom_shadow(addr)
    r = exchange_w(t, build_write_frame(addr, value))
    if r != ACK:
        raise RuntimeError(f"Write not acknowledged: {r.hex()} (expected ACK {ACK.hex()})")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Lumix G81 op 0x9C write probe (use tools/g81_ram_unlock.py for the 29:59 unlock)."
    )
    ap.add_argument("--noop", action="store_true", help="Read 0x86820000 and write the same value back (safe ACK test).")
    ap.add_argument("--yes-write", action="store_true", help="Confirm you intentionally allow an op 0x9C volatile RAM write.")
    args = ap.parse_args()

    if not args.yes_write:
        print("ABORT: Pass --yes-write to acknowledge volatile op 0x9C RAM write.", file=sys.stderr)
        return 2
    if not args.noop:
        print("ABORT: Standalone mode only supports --noop. Use tools/g81_ram_unlock.py for 0x01f74dac.", file=sys.stderr)
        return 2

    t = Transport.open()
    addr = 0x86820000
    v = t.read_half(addr)
    print(f"before  {addr:#010x} = {v:#06x}", flush=True)
    log({"action": "noop", "addr": hex(addr), "before": hex(v)})
    write_half(t, addr, v)
    after = t.read_half(addr)
    print(f"after   {addr:#010x} = {after:#06x}", flush=True)
    log({"action": "noop", "addr": hex(addr), "after": hex(after), "ok": after == v})
    if after == v:
        print("OK — ACK received, value unchanged. Op 0x9C accepted.")
        return 0
    print("WARNING: value changed after no-op write — stop and power-cycle!", file=sys.stderr)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        raise SystemExit(130)
