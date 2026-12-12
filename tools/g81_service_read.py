#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_service_read.py — Strictly READ-ONLY USB service transport for Lumix DMC-G81.

Implements only read operations (op 0x9B halfword read, op 0x5C 1 KiB block read).
Write operations (op 0x9C) are intentionally omitted so read-only sessions cannot
modify camera RAM by accident.

Usage:
    python3 tools/g81_service_read.py --check
    python3 tools/g81_service_read.py --read 0x01f74dac
    python3 tools/g81_service_read.py --read 0x00040426 --read 0x01f74dac --out stageA.json
    python3 tools/g81_service_read.py --block-check 0x01f74c00
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PANASONIC_VID = 0x04DA
SERVICE_PID = 0x2370
FRAME_BYTES = 16
OP_READ = 0x9B
OP_BLOCK = 0x5C
BLOCK_BYTES = 1024
BLOCK_FRAME_BYTES = 1030
TIMEOUT_MS = 4000
DEFAULT_PAUSE_MS = 100  # conservative default: fast reads have frozen cameras


def frame_sum(buf: bytes) -> int:
    """8-bit sum of bytes 1..len-3."""
    total = 0
    for i in range(1, len(buf) - 2):
        total = (total + buf[i]) & 0xFF
    return total


def build_read_frame(addr: int) -> bytes:
    tx = bytearray(FRAME_BYTES)
    tx[0] = 8
    tx[2] = 0xFF
    tx[3] = OP_READ
    tx[4:8] = addr.to_bytes(4, "little")
    tx[14] = frame_sum(bytes(tx))
    return bytes(tx)


def build_block_frame(start: int) -> bytes:
    """1 KiB block read frame (op 0x5C) with exclusive end address."""
    tx = bytearray(BLOCK_FRAME_BYTES)
    tx[0] = 1
    tx[2] = 0xFF
    tx[3] = OP_BLOCK
    tx[4:8] = start.to_bytes(4, "little")
    tx[8:12] = (start + BLOCK_BYTES).to_bytes(4, "little")
    tx[BLOCK_FRAME_BYTES - 2] = frame_sum(bytes(tx))
    return bytes(tx)


class Transport:
    """Thin pyusb wrapper supporting read-only service operations."""

    def __init__(self, device, out_ep: int, in_ep: int):
        self.device = device
        self.out_ep = out_ep
        self.in_ep = in_ep

    @classmethod
    def open(cls) -> "Transport":
        try:
            import libusb_package  # noqa: PLC0415
            import usb.core  # noqa: PLC0415
        except ImportError as exc:
            raise SystemExit(
                f"Missing dependency: {exc}. Install with:\n"
                "  python3 -m pip install --user pyusb libusb-package"
            ) from exc

        backend = libusb_package.get_libusb1_backend()
        dev = usb.core.find(idVendor=PANASONIC_VID, idProduct=SERVICE_PID, backend=backend)
        if dev is None:
            raise SystemExit(
                "No Lumix camera in USB service mode (04DA:2370) found.\n"
                "  - Use a direct USB data cable (not charge-only)\n"
                "  - Boot the camera into USB service mode (not PC mode 04DA:2372)\n"
                "  - Verify with: python3 tools/g81_usb_probe.py"
            )
        try:
            dev.set_configuration()
        except Exception:  # noqa: BLE001
            pass

        out_ep = in_ep = None
        for cfg in dev:
            for intf in cfg:
                for ep in intf:
                    is_in = bool(ep.bEndpointAddress & 0x80)
                    is_bulk = (ep.bmAttributes & 0x03) == 2
                    if is_bulk and not is_in and out_ep is None:
                        out_ep = ep.bEndpointAddress
                    if is_bulk and is_in and in_ep is None:
                        in_ep = ep.bEndpointAddress
        if out_ep is None or in_ep is None:
            raise SystemExit("Bulk endpoints not found — aborting.")
        print(f"[i] Endpoints: OUT {out_ep:#04x}  IN {in_ep:#04x}", file=sys.stderr)
        return cls(dev, out_ep, in_ep)

    def _prepare(self, index: int) -> None:
        """Vendor control transfer before every bulk transfer (wIndex 0=OUT, 1=IN)."""
        self.device.ctrl_transfer(0x40, 0, 0, index, None, timeout=TIMEOUT_MS)

    def read_half(self, addr: int) -> int:
        tx = build_read_frame(addr)
        self._prepare(0)
        self.device.write(self.out_ep, tx, timeout=TIMEOUT_MS)

        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 8:
            raise RuntimeError(f"Unexpected type byte: {bytes(typ).hex()} (expected 08)")

        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != FRAME_BYTES:
            raise RuntimeError(f"Unexpected response length {len(rx)} (expected {FRAME_BYTES})")
        if rx[3] != 0x36:
            raise RuntimeError(f"Unexpected reply op: {rx[3]:#04x} (expected 0x36)")
        if rx[14] != frame_sum(rx) or rx[15] != 0:
            raise RuntimeError(
                f"Invalid checksum/terminator (rx14={rx[14]:#04x} "
                f"computed={frame_sum(rx):#04x} rx15={rx[15]:#04x}) — aborting"
            )
        return rx[4] | (rx[5] << 8)

    def read_block(self, start: int, pause_ms: int = DEFAULT_PAUSE_MS) -> bytes:
        """Read 1024 bytes starting at a 1024-byte aligned address (op 0x5C)."""
        if start % BLOCK_BYTES:
            raise ValueError("Start address must be 1024-byte aligned")
        tx = build_block_frame(start)
        self._prepare(0)
        self.device.write(self.out_ep, tx, timeout=TIMEOUT_MS)
        if pause_ms:
            time.sleep(pause_ms / 1000.0)
        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 1:
            raise RuntimeError(f"Unexpected type byte: {bytes(typ).hex()} (expected 01)")
        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, BLOCK_FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != BLOCK_FRAME_BYTES:
            raise RuntimeError(f"Unexpected response length {len(rx)} (expected {BLOCK_FRAME_BYTES})")
        if rx[0] != 1 or rx[1] != 0 or rx[2] != 0xFF or rx[3] != 0x05:
            raise RuntimeError(
                f"Unexpected block header: {rx[0]:#04x} {rx[1]:#04x} {rx[2]:#04x} {rx[3]:#04x}"
            )
        if rx[-2] != frame_sum(rx) or rx[-1] != 0:
            raise RuntimeError(
                f"Invalid checksum/terminator (rx-2={rx[-2]:#04x} "
                f"computed={frame_sum(rx):#04x} rx-1={rx[-1]:#04x}) — aborting"
            )
        return rx[4 : 4 + BLOCK_BYTES]

    def read_many(self, addrs: list[int], pause: float = 0.02) -> dict[str, int]:
        out: dict[str, int] = {}
        for addr in addrs:
            out[f"{addr:#010x}"] = self.read_half(addr)
            time.sleep(pause)
        return out

    def range_addrs(self, base: int, count: int, step: int = 2) -> list[int]:
        return [base + i * step for i in range(count)]


def main() -> int:
    ap = argparse.ArgumentParser(description="Lumix G81 USB service transport (strictly read-only).")
    ap.add_argument("--check", action="store_true", help="Verify connection and read liveness word (0x80000000).")
    ap.add_argument("--read", type=lambda s: int(s, 0), action="append", help="Read a 16-bit halfword (repeatable).")
    ap.add_argument("--read-list", type=Path, help="Text file with one hex address per line.")
    ap.add_argument("--section", type=lambda s: int(s, 0), help="Base address for a halfword range read.")
    ap.add_argument("--count", type=int, default=0, help="Number of halfwords to read in --section.")
    ap.add_argument("--step", type=int, default=2, help="Step size for --section (default: 2).")
    ap.add_argument("--out", type=Path, help="Save read values as JSON.")
    ap.add_argument("--tolerant", action="store_true", help="Continue on errors (abort after 3 consecutive errors).")
    ap.add_argument("--block-check", type=lambda s: int(s, 0), help="Read one 1 KiB block (op 0x5C) and cross-check.")
    ap.add_argument("--pause-ms", type=int, default=DEFAULT_PAUSE_MS, help=f"Pause after block reads in ms (default {DEFAULT_PAUSE_MS}).")
    args = ap.parse_args()

    addrs: list[int] = list(args.read or [])
    if args.read_list:
        for line in args.read_list.read_text().splitlines():
            line = line.split("#")[0].strip()
            if line:
                addrs.append(int(line, 0))

    tr = Transport.open()

    if args.section is not None and args.count:
        addrs.extend(tr.range_addrs(args.section, args.count, args.step))

    if args.check or not (addrs or args.block_check is not None):
        probe = 0x80000000
        try:
            val = tr.read_half(probe)
            print(f"OK  read test {probe:#010x} -> {val:#06x}")
        except Exception as exc:  # noqa: BLE001
            print(f"Read test failed: {exc}", file=sys.stderr)
            return 1
        if not (addrs or args.block_check is not None):
            print("Note: read-only liveness check complete (only op 0x9B sent).")
            return 0

    if args.block_check is not None:
        data = tr.read_block(args.block_check, args.pause_ms)
        print(f"Block {args.block_check:#010x}: {len(data)} bytes read")
        print("first 32 bytes:", data[:32].hex(" "))
        ok = True
        for i in range(8):
            w = tr.read_half(args.block_check + i * 2)
            b = int.from_bytes(data[i * 2 : i * 2 + 2], "little")
            if w != b:
                ok = False
                print(f"  MISMATCH @+{i * 2:#04x}: halfword={w:#06x} block={b:#06x}")
        print("Cross-check halfword <-> block:", "IDENTICAL (block mode verified)" if ok else "MISMATCH")
        return 0 if ok else 1

    values: dict[str, int] = {}
    errors: dict[str, str] = {}
    streak = 0
    for addr in addrs:
        try:
            val = tr.read_half(addr)
            values[f"{addr:#010x}"] = val
            streak = 0
            print(f"{addr:#010x} = {val:#06x}")
        except Exception as exc:  # noqa: BLE001
            errors[f"{addr:#010x}"] = str(exc)
            streak += 1
            print(f"{addr:#010x} = ERROR: {exc}", file=sys.stderr)
            if not args.tolerant or streak >= 3:
                print("Aborting after validation error.", file=sys.stderr)
                break

    if args.out:
        args.out.write_text(json.dumps({"values": values, "errors": errors}, indent=2) + "\n")
        print(f"\nWritten: {args.out} ({len(values)} values, {len(errors)} errors)")
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
