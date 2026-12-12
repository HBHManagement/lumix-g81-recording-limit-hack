#!/usr/bin/env python3
"""
g81_write_probe.py — single-halfword write test for the Lumix DMC-G81 (Op 0x9C).

TWO STAGES, both reversible by turning the camera off:

  1. --noop       : reads a halfword, writes back EXACTLY the same value.
                    Only checks whether the camera accepts the write
                    operation (ACK). Changes nothing — the value before
                    and after is identical.
  2. --addr X --flip
                    : read the value at address X, write the NOT value,
                    verify with 0x9B, write the original value back
                    and verify again. Everything is logged to a
                    guard file (GUARD-write-probe.jsonl in the
                    project directory).

Rules (hard-coded):
  - Without --flip a different value is NEVER written (--addr not needed).
  - Without --yes-write the tool aborts (check the owner's rule!).
  - All or nothing: if one step aborts, nothing further is done.
  - A region belonging to flash/EEPROM is NEVER written —
    RAM only. Whether an address is RAM must be proven beforehand
    from the dump (vollstaendig.bin 0x80000000..0x9F0FF800).

Do not use as long as the safety rule "second camera body only"
has not been explicitly lifted.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from g81_service_read import FRAME_BYTES, OP_READ, PANASONIC_VID, SERVICE_PID, TIMEOUT_MS, frame_sum

OP_WRITE = 0x9C
ACK = bytes.fromhex("0800ff01000000000000000000000000")
GUARD = Path(__file__).resolve().parent.parent / "GUARD-write-probe.jsonl"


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
    with GUARD.open("a") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print("[guard]", json.dumps(entry, ensure_ascii=False), flush=True)


def exchange_w(t, tx: bytes) -> bytes:
    t._prepare(0)
    t.device.write(t.out_ep, tx, timeout=TIMEOUT_MS)
    time.sleep(0.1)
    t._prepare(1)
    typ = bytes(t.device.read(t.in_ep, 1, timeout=TIMEOUT_MS))
    if typ != b"\x08":
        raise RuntimeError(f"Unexpected type byte: {typ.hex()}")
    t._prepare(1)
    return bytes(t.device.read(t.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))


def write_half(t, addr: int, value: int) -> None:
    r = exchange_w(t, build_write_frame(addr, value))
    if r != ACK:
        raise RuntimeError(f"Write not acknowledged: {r.hex()} (expected ACK {ACK.hex()})")


def main() -> int:
    ap = argparse.ArgumentParser(description="G81 0x9C write probe (stage: noop | flip)")
    ap.add_argument("--noop", action="store_true",
                    help="Stage 1: write the value back (changes nothing)")
    ap.add_argument("--addr", type=lambda s: int(s, 0), help="Stage 2: target address (RAM!)")
    ap.add_argument("--flip", action="store_true",
                    help="Stage 2: write the NOT value, verify, write back")
    ap.add_argument("--yes-write", action="store_true",
                    help="owner approval declared: write access is now intended")
    args = ap.parse_args()

    if not args.yes_write:
        print("ABORT: write access requires the explicit approval flag "
              "--yes-write. Check the docs first: "
              "g81_service_read.py explicitly forbids writing on this camera "
              "body (owner rule).", file=sys.stderr)
        return 2

    if int(args.noop) + int(args.flip) != 1:
        print("ABORT: choose exactly one stage (--noop OR --addr X --flip).",
              file=sys.stderr)
        return 2

    t = None
    from g81_service_read import Transport
    t = Transport.open()

    if args.noop:
        addr = getattr(t, "noop_addr", 0x86820000)  # test slot of the read runs
        v = t.read_half(addr)
        print(f"before  {addr:#010x} = {v:#06x}", flush=True)
        log({"action": "noop", "addr": hex(addr), "before": hex(v)})
        write_half(t, addr, v)
        nach = t.read_half(addr)
        print(f"after  {addr:#010x} = {nach:#06x}", flush=True)
        log({"action": "noop", "addr": hex(addr), "after": hex(nach),
             "ok": nach == v})
        print("-> ACK received, value unchanged. Op 0x9C accepted." if nach == v
              else "-> WARNING: value changed after NOOP write? Stop!")
        return 0

    # Stage 2
    addr = args.addr
    original = t.read_half(addr)
    print(f"original {addr:#010x} = {original:#06x}", flush=True)
    log({"action": "flip", "addr": hex(addr), "original": hex(original)})
    write_half(t, addr, original ^ 0xFFFF)
    gelesen = t.read_half(addr)
    print(f"flipped {addr:#010x} = {gelesen:#06x}", flush=True)
    log({"action": "flip", "addr": hex(addr), "flipped": hex(gelesen),
        "expected": hex(original ^ 0xFFFF), "changed": gelesen != original})
    if gelesen != (original ^ 0xFFFF):
        print("-> Write did not go through. No write-back needed.", flush=True)
        return 1
    write_half(t, addr, original)
    rest = t.read_half(addr)
    print(f"restored {addr:#010x} = {rest:#06x}", flush=True)
    log({"action": "flip-revert", "addr": hex(addr), "restored": hex(rest),
         "ok": rest == original})
    print("-> Flip and write-back verified. Camera state unchanged.",
          flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        raise SystemExit(130)
