#!/usr/bin/env python3
"""
g81_service_read.py — READ-ONLY service transport module for the Lumix DMC-G81.

This module can ONLY read. A write command (Op 0x9C) is deliberately not
implemented — not by accident, but because write attempts are only to be
carried out on a second camera body (deliberate safety rule: write tests
only on a second enclosure).

Protocol (confirmed by three models):
  - Lumix S5  : github.com/rileydeacon/s5-unlocker (MIT), op 0x9B/0x9C
  - Lumix GX9 : eigene RAM-Write-Messung, Frame 08 00 ff 9c 20 00 37 85 a5 5a … 76
  - Lumix GM5 : firmware read over the same transport
  Frame: 16 bytes, tx[0]=8, tx[2]=0xFF, tx[3]=Op, tx[4:8]=address (LE),
  tx[14]=sum of bytes 1..13, tx[15]=0. Before every bulk transfer a
  control request (bmRequestType 0x40, bRequest 0, wIndex 0 = OUT, 1 = IN).
  Response: 1 type byte (8 for reads), then a 16-byte frame with rx[3]=0x36,
  rx[14]=checksum, rx[15]=0; value = rx[4] | rx[5]<<8.

Aufruf:
    python3 g81_service_read.py --check
    python3 g81_service_read.py --read 0x80000000
    python3 g81_service_read.py --read-list addr.txt --out values.json
    python3 g81_service_read.py --section 0x86820000 --count 32

Halfword capture stops after the first read error. A delayed USB response can
still be pending when a fresh process starts. Recovery between runs remains
unverified on the camera. With --out, the reader reserves the directory before
opening USB and saves completed reads on Ctrl+C with exit status 130.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, nullcontext
import json
import os
import sys
import time
from itertools import chain
from pathlib import Path
from threading import TIMEOUT_MAX

if __package__:
    from .new_outputs import (cleanup_output, locked_outputs, matches_open_output, open_output_file,
                              print_diagnostic, probe_new_destination, publish_open_output, reserve_new_output,
                              reserve_output_directory, temporary_sibling, verify_new_destination,
                              verify_published_output, write_new_output)
    from .output_workspace import private_output_workspace
else:
    from new_outputs import (cleanup_output, locked_outputs, matches_open_output, open_output_file,
                             print_diagnostic, probe_new_destination, publish_open_output, reserve_new_output,
                             reserve_output_directory, temporary_sibling, verify_new_destination,
                             verify_published_output, write_new_output)
    from output_workspace import private_output_workspace

PANASONIC_VID = 0x04DA
SERVICE_PID = 0x2370
SERVICE_BULK_OUT = 0x01
SERVICE_BULK_IN = 0x82
FRAME_BYTES = 16
OP_READ = 0x9B
OP_BLOCK = 0x5C
BLOCK_BYTES = 1024
BLOCK_FRAME_BYTES = 1030
TIMEOUT_MS = 4000
MAX_PAUSE_MS = int(TIMEOUT_MAX) * 1000
DEFAULT_PAUSE_MS = 100  # proven community-research default: fast reads have frozen cameras

def frame_sum(buf) -> int:
    """Sum of bytes 1..len-3 — identical to g_sum() in the S5 reference tool."""
    total = 0
    for i in range(1, len(buf) - 2):
        total = (total + buf[i]) & 0xFF
    return total


def validate_halfword_address(address: int) -> None:
    if not 0 <= address <= 0xFFFFFFFE or address % 2:
        raise ValueError(f"Expected an aligned 32-bit halfword address, got {address:#x}.")


def validate_block_read(address: int, pause_ms: int) -> None:
    if address < 0 or address % BLOCK_BYTES or address + BLOCK_BYTES > 0xFFFFFFFF:
        raise ValueError("Block address must be aligned with a 32-bit exclusive end.")
    if not 0 <= pause_ms <= MAX_PAUSE_MS:
        raise ValueError(f"Read delay must be between 0 and {MAX_PAUSE_MS} ms.")


def build_read_frame(addr: int) -> bytes:
    tx = bytearray(FRAME_BYTES)
    tx[0] = 8
    tx[2] = 0xFF
    tx[3] = OP_READ
    tx[4:8] = addr.to_bytes(4, "little")
    tx[14] = frame_sum(bytes(tx))
    return bytes(tx)


def build_block_frame(start: int) -> bytes:
    """1-KiB block read, Op 0x5C — class-one frame with exclusive end address."""
    tx = bytearray(BLOCK_FRAME_BYTES)
    tx[0] = 1
    tx[2] = 0xFF
    tx[3] = OP_BLOCK
    tx[4:8] = start.to_bytes(4, "little")
    tx[8:12] = (start + BLOCK_BYTES).to_bytes(4, "little")
    tx[BLOCK_FRAME_BYTES - 2] = frame_sum(bytes(tx))
    return bytes(tx)



def find_service_device():
    try:
        import libusb_package
        import usb.core
    except ImportError as exc:
        raise RuntimeError("Install pyusb and libusb-package for USB diagnostics.") from exc

    backend = libusb_package.get_libusb1_backend()
    devices = list(usb.core.find(
        find_all=True, idVendor=PANASONIC_VID, idProduct=SERVICE_PID, backend=backend
    ))
    if len(devices) != 1:
        raise RuntimeError(f"Expected one service-mode camera; found {len(devices)}.")
    return devices[0]


def service_interface(configuration):
    matches = [
        interface for interface in configuration
        if (interface.bInterfaceClass, interface.bInterfaceSubClass,
            interface.bInterfaceProtocol, interface.bAlternateSetting) == (0xFF, 0xA0, 0xB0, 0)
    ]
    if len(matches) != 1:
        raise RuntimeError("The active configuration has no unambiguous service interface.")
    interface = matches[0]
    bulk = {ep.bEndpointAddress for ep in interface if ep.bmAttributes & 3 == 2}
    if not {SERVICE_BULK_OUT, SERVICE_BULK_IN}.issubset(bulk):
        raise RuntimeError("Expected service bulk endpoints are unavailable.")
    return interface


def validate_dump_range(start: int, count: int, pause_ms: int) -> None:
    if count < 1:
        raise ValueError("Block count must be positive.")
    validate_block_read(start, pause_ms)
    if start + count * BLOCK_BYTES > 0xFFFFFFFF:
        raise ValueError("Block range must be aligned and fit in the 32-bit address space.")


def dump_blocks(transport, start: int, count: int, pause_ms: int, path: Path, *, reservation=None) -> int:
    written = 0
    expected = None
    saved_path = None
    recovery_path = None
    try:
        # Keep each dump's address range separate, including after a partial read.
        validate_dump_range(start, count, pause_ms)
        lock = locked_outputs(path) if reservation is None else nullcontext(reservation)
        with lock as directories, ExitStack() as capture:
            dir_fd = directories[path.parent]
            verify_new_destination(path, dir_fd)
            staged = None
            source_fd = None
            if dir_fd is not None:
                workspace, source_fd, _ = capture.enter_context(
                    private_output_workspace(path, dir_fd, purpose="capture")
                )
                staged = temporary_sibling(workspace / path.name, "dump")
            with open_output_file(staged or path, source_fd, permissions=0o600, buffering=0) as handle:
                try:
                    if staged is None:
                        expected = path.lstat()
                        saved_path = path
                    else:
                        expected = os.fstat(handle.fileno())
                        verify_new_destination(path, dir_fd)
                    for index in range(count):
                        address = start + index * BLOCK_BYTES
                        data = transport.read_block(address, pause_ms)
                        if len(data) != BLOCK_BYTES:
                            raise RuntimeError(f"Incomplete block at {address:#010x}.")
                        try:
                            if handle.write(data) != BLOCK_BYTES:
                                raise OSError(f"Incomplete local write at block {index}.")
                            written += 1
                        except KeyboardInterrupt:
                            interrupted_path = saved_path or staged or path
                            confirmed = recover_interrupted_block(handle, index, interrupted_path)
                            if confirmed is None:
                                saved_path = interrupted_path
                            else:
                                written = confirmed
                            raise
                        except OSError:
                            truncate_dump(handle, index * BLOCK_BYTES, saved_path or staged or path)
                            raise
                        if written == 1 and staged is not None:
                            # The first block survives even if publishing raises after the syscall.
                            saved_path = staged
                            try:
                                moved = publish_open_output(staged, path, dir_fd=dir_fd, src_dir_fd=source_fd,
                                                            expected=expected)
                                saved_path = path
                            except (OSError, KeyboardInterrupt):
                                published, staged_matches = inspect_failed_dump_publication(
                                    path, staged, expected, dir_fd, source_fd
                                )
                                if published or staged_matches:
                                    saved_path = path if published else staged
                                    if not staged_matches:
                                        staged = None
                                else:
                                    recovery_path = temporary_sibling(staged, "dump-recovery")
                                    staged = None
                                    written = 0
                                    saved_path = None
                                    created, expected, interrupted = recover_first_block(recovery_path, source_fd, data)
                                    if created:
                                        saved_path = recovery_path
                                    if expected is not None and expected.st_size == len(data):
                                        written = 1
                                    if interrupted:
                                        raise KeyboardInterrupt
                                raise
                            else:
                                if moved:
                                    staged = None
                            if staged is not None and cleanup_output(staged, f"Dump output for {path}", dir_fd=source_fd):
                                staged = None
                        if written % 32 == 1 or written == count:
                            print_diagnostic(f"  {written}/{count} blocks @ {address:#010x}")
                finally:
                    # Preserve a complete staged block if Ctrl+C arrived just before publication.
                    if written and saved_path is None:
                        saved_path = staged
                    if staged is not None and saved_path != staged:
                        cleanup_dump_stage(staged, expected, source_fd, path)
            path_error = dump_path_error(path, expected)
            if path_error:
                print_diagnostic(f"Dump wrote {written}/{count} blocks. {path_error}", file=sys.stderr)
                return 1
            print_diagnostic(f"Written: {path} ({written} blocks, {written * BLOCK_BYTES} bytes)")
    except (OSError, RuntimeError, ValueError, KeyboardInterrupt) as exc:
        reason = "interrupted" if isinstance(exc, KeyboardInterrupt) else str(exc)
        if isinstance(exc, FileExistsError) and saved_path is None and recovery_path is None:
            print_diagnostic(f"Dump destination already exists: {path}", file=sys.stderr)
        elif saved_path is None:
            print_diagnostic(f"Dump incomplete ({written}/{count} blocks): {reason}", file=sys.stderr)
        else:
            if expected is None:
                location = f"The recovery file at {saved_path} could not be verified. Its size is unknown."
            else:
                location = dump_path_error(saved_path, expected) or f"Partial file: {saved_path}"
                if saved_path == recovery_path and expected.st_size != BLOCK_BYTES:
                    location += f" ({expected.st_size}/{BLOCK_BYTES} bytes of the first block)"
            print_diagnostic(f"Dump incomplete ({written}/{count} blocks): {reason}. {location}",
                             file=sys.stderr)
        return 130 if isinstance(exc, KeyboardInterrupt) else 1
    return 0


def dump_path_error(path: Path, expected) -> str | None:
    try:
        verify_published_output(path, expected)
    except OSError as exc:
        return str(exc)
    return None


def inspect_failed_dump_publication(path: Path, staged: Path, expected: os.stat_result,
                                    dir_fd: int, source_fd: int) -> tuple[bool, bool]:
    def check(location: Path, descriptor: int) -> bool:
        try:
            return matches_open_output(location, expected, descriptor)
        except OSError as exc:
            print_diagnostic(f"Could not check {location} after attempting to publish {path}: {exc}",
                             file=sys.stderr)
            return dump_path_error(location, expected) is None

    return check(path, dir_fd), check(staged, source_fd)


def recover_first_block(recovery: Path, dir_fd: int, data: bytes) -> tuple[bool, os.stat_result | None, bool]:
    created = False
    identity = None
    interrupted = False
    try:
        with open_output_file(recovery, dir_fd, permissions=0o600, buffering=0) as handle:
            created = True
            try:
                if handle.write(data) != len(data):
                    raise OSError("Short recovery write")
            except (OSError, KeyboardInterrupt) as exc:
                interrupted = isinstance(exc, KeyboardInterrupt)
                reason = "interrupted" if interrupted else str(exc)
                print_diagnostic(f"Could not write the complete first block to {recovery}: {reason}", file=sys.stderr)
            identity = os.fstat(handle.fileno())
    except (OSError, KeyboardInterrupt) as exc:
        interrupted |= isinstance(exc, KeyboardInterrupt)
        reason = "interrupted" if isinstance(exc, KeyboardInterrupt) else str(exc)
        print_diagnostic(f"Could not complete recovery at {recovery}: {reason}", file=sys.stderr)
    return created, identity, interrupted


def cleanup_dump_stage(staged: Path, expected: os.stat_result | None, dir_fd: int, path: Path) -> None:
    try:
        if expected is None or matches_open_output(staged, expected, dir_fd):
            cleanup_output(staged, f"Dump output for {path}", dir_fd=dir_fd)
    except OSError as exc:
        print_diagnostic(f"Could not verify the temporary dump at {staged}: {exc}", file=sys.stderr)


def recover_interrupted_block(handle, index: int, path: Path) -> int | None:
    start = index * BLOCK_BYTES
    end = start + BLOCK_BYTES
    try:
        size = os.fstat(handle.fileno()).st_size
    except (OSError, KeyboardInterrupt) as exc:
        print_diagnostic(f"Could not verify the last block at {path}: {exc}. The file was preserved.",
                         file=sys.stderr)
        return None
    if size == end:
        return index + 1
    if start <= size < end:
        if size > start:
            truncate_dump(handle, start, path)
        return index
    print_diagnostic(f"Unexpected dump length of {size} bytes at {path}. The file was preserved.",
                     file=sys.stderr)
    return None


def truncate_dump(handle, boundary: int, path: Path) -> None:
    try:
        handle.truncate(boundary)
    except (OSError, KeyboardInterrupt) as exc:
        print_diagnostic(f"Could not truncate {path} to {boundary} bytes: {exc}. "
                         "The dump may contain a partial block.", file=sys.stderr)


class Transport:
    """Thin wrapper around pyusb. Read-only operations."""

    def __init__(self, device, out_ep: int, in_ep: int):
        self.device = device
        self.out_ep = out_ep
        self.in_ep = in_ep

    # -- Setup ---------------------------------------------------------
    @classmethod
    def open(cls) -> "Transport":
        dev = find_service_device()
        from usb.core import USBError

        try:
            config = dev.get_active_configuration()
        except USBError as exc:
            # PyUSB reports a missing active configuration as an unnumbered error.
            if (exc.errno is not None or getattr(exc, "backend_error_code", None) is not None
                    or exc.strerror != "Configuration not set"):
                raise
            dev.set_configuration()
            config = dev.get_active_configuration()
        service_interface(config)
        print_diagnostic(f"[i] Service endpoints: OUT {SERVICE_BULK_OUT:#04x}, IN {SERVICE_BULK_IN:#04x}",
                         file=sys.stderr)
        return cls(dev, SERVICE_BULK_OUT, SERVICE_BULK_IN)

    # -- Protocol steps ---------------------------------------------
    def _prepare(self, index: int) -> None:
        """Panasonic control request before every transfer (wIndex 0 = OUT, 1 = IN)."""
        self.device.ctrl_transfer(0x40, 0, 0, index, None, timeout=TIMEOUT_MS)

    def _send_request(self, frame: bytes) -> None:
        self._prepare(0)
        if self.device.write(self.out_ep, frame, timeout=TIMEOUT_MS) != len(frame):
            raise RuntimeError("Incomplete USB request transfer.")

    def read_half(self, addr: int) -> int:
        validate_halfword_address(addr)
        self._send_request(build_read_frame(addr))

        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 8:
            raise RuntimeError(f"Unexpected type byte: {bytes(typ).hex()} (expected 08)")

        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != FRAME_BYTES:
            raise RuntimeError(f"Response length {len(rx)} instead of {FRAME_BYTES}")
        if rx[3] != 0x36:
            raise RuntimeError(f"Unexpected response op: {rx[3]:#04x} (expected 0x36)")
        if rx[14] != frame_sum(rx) or rx[15] != 0:
            raise RuntimeError(
                f"Invalid checksum/terminator (rx14={rx[14]:#04x} "
                f"computed={frame_sum(rx):#04x} rx15={rx[15]:#04x}) — aborting"
            )
        return rx[4] | (rx[5] << 8)

    def read_block(self, start: int, pause_ms: int = DEFAULT_PAUSE_MS) -> bytes:
        """1024 bytes from start (must be 1024-byte aligned), Op 0x5C."""
        validate_block_read(start, pause_ms)
        self._send_request(build_block_frame(start))
        if pause_ms:
            time.sleep(pause_ms / 1000.0)   # pause per community guidance
        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 1:
            raise RuntimeError(f"Unexpected type byte: {bytes(typ).hex()} (expected 01)")
        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, BLOCK_FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != BLOCK_FRAME_BYTES:
            raise RuntimeError(f"Response length {len(rx)} instead of {BLOCK_FRAME_BYTES}")
        if rx[0] != 1 or rx[1] != 0 or rx[2] != 0xFF or rx[3] != 0x05:
            raise RuntimeError(
                f"Unexpected response header: {rx[0]:#04x} {rx[1]:#04x} {rx[2]:#04x} {rx[3]:#04x}"
            )
        if rx[-2] != frame_sum(rx) or rx[-1] != 0:
            raise RuntimeError(
                f"Invalid checksum/terminator (rx-2={rx[-2]:#04x} "
                f"computed={frame_sum(rx):#04x} rx-1={rx[-1]:#04x}) — aborting"
            )
        return rx[4:4 + BLOCK_BYTES]

    # -- Read convenience helpers -------------------------------------
    def read_many(self, addrs: list[int], pause: float = 0.02) -> dict[str, int]:
        out: dict[str, int] = {}
        for addr in addrs:
            out[f"{addr:#010x}"] = self.read_half(addr)
            time.sleep(pause)
        return out

    def range_addrs(self, base: int, count: int, step: int = 2) -> list[int]:
        return [base + i * step for i in range(count)]


def check_block(transport, address: int, pause_ms: int) -> int:
    data = transport.read_block(address, pause_ms)
    if len(data) != BLOCK_BYTES:
        raise RuntimeError("Incomplete block response.")
    print(f"Block {address:#010x}: {len(data)} bytes read")
    matches = True
    for offset in range(0, 16, 2):
        halfword = transport.read_half(address + offset)
        expected = int.from_bytes(data[offset:offset + 2], "little")
        if halfword != expected:
            matches = False
            print(f"  MISMATCH @+{offset:#04x}: halfword={halfword:#06x} block={expected:#06x}")
    print("First 16 bytes, halfword-to-block cross-check:",
          "IDENTICAL" if matches else "MISMATCH")
    return 0 if matches else 1


def requested_halfwords(args):
    addresses = list(args.read or [])
    if args.read_list:
        with args.read_list.open(encoding="utf-8") as lines:
            entries = [line.partition("#")[0].strip() for line in lines]
        listed = [int(entry, 0) for entry in entries if entry]
        if not listed:
            raise ValueError("The address list is empty.")
        addresses.extend(listed)
    for address in addresses:
        validate_halfword_address(address)

    if args.section is None:
        if args.count is not None or args.step is not None:
            raise ValueError("--count and --step require --section.")
        return addresses, range(0)
    step = 2 if args.step is None else args.step
    if args.count is None or args.count < 1 or step < 2 or step % 2:
        raise ValueError("--section requires a positive count and positive even step.")
    validate_halfword_address(args.section)
    end = args.section + (args.count - 1) * step
    validate_halfword_address(end)
    return addresses, range(args.section, end + 1, step)



def validate_new_destination(path: Path, label: str, *, staged: bool = True) -> None:
    try:
        probe_new_destination(path, staged=staged)
    except (OSError, ValueError) as exc:
        raise ValueError(f"{label} destination is unavailable: {exc}") from exc


def write_read_report(path: Path, values: dict, errors: dict, *, interrupted=False, publish=None) -> None:
    report = json.dumps({"values": values, "errors": errors, "interrupted": interrupted}, indent=2) + "\n"
    data = report.encode("utf-8")
    if publish is None:
        write_new_output(path, data)
    else:
        publish(data)
    print_diagnostic(f"Written: {path} ({len(values)} values, {len(errors)} errors)")


def collect_halfwords(transport, addresses, show):
    values, errors = {}, {}
    active = None
    interrupted = False
    try:
        for attempt, address in enumerate(addresses):
            key = f"{address:#010x}"
            try:
                active = (attempt, key)
                value = transport.read_half(address)
            except (OSError, RuntimeError, ValueError, OverflowError) as exc:
                errors[key] = str(exc)
                active = None
                show(f"{key} = ERROR: {exc}")
                show("Stopping after a read error. A delayed response may still be pending.")
                break
            values[key] = (attempt, value)
            active = None
            show(f"{key} = {value:#06x}")
    except KeyboardInterrupt:
        if active is not None:
            attempt, key = active
            recorded = values.get(key)
            if (recorded is None or recorded[0] != attempt) and key not in errors:
                errors[key] = "Read interrupted"
        interrupted = True
        print_diagnostic("Halfword capture interrupted.", file=sys.stderr)
    return {key: value for key, (_, value) in values.items()}, errors, interrupted



def main() -> int:
    ap = argparse.ArgumentParser(description="G81 service transport, read-only")
    ap.add_argument("--check", action="store_true",
                    help="connection, endpoints and one test value (0x80000000)")
    ap.add_argument("--read", type=lambda s: int(s, 0), action="append",
                    help="read one address (repeatable)")
    ap.add_argument("--read-list", type=Path, help="file with addresses, one per line")
    ap.add_argument("--section", type=lambda s: int(s, 0),
                    help="base address for a range")
    ap.add_argument("--count", type=int, help="number of halfwords in the range")
    ap.add_argument("--step", type=int, help="step size in the range (default 2)")
    ap.add_argument("--out", type=Path, help="save halfword results to a new JSON file")
    ap.add_argument("--tolerant", action="store_true",
                    help="compatibility flag. Halfword reads stop after the first USB error")
    ap.add_argument("--block-check", type=lambda s: int(s, 0),
                    help="read one 1-KiB block (Op 0x5C) and verify against halfword reads")
    ap.add_argument("--dump", type=lambda s: int(s, 0),
                    help="block dump from this address (1024-byte aligned)")
    ap.add_argument("--blocks", type=int, help="number of 1-KiB blocks in the dump")
    ap.add_argument("--pause-ms", type=int,
                    help=f"pause after each block in ms (default {DEFAULT_PAUSE_MS})")
    ap.add_argument("--outfile", type=Path, help="new output file for the dump")
    args = ap.parse_args()

    with ExitStack() as reservations:
        return run(args, ap, reservations)


def run(args, ap, reservations: ExitStack) -> int:
    pause_ms = DEFAULT_PAUSE_MS if args.pause_ms is None else args.pause_ms
    publish_report = None
    show = print_diagnostic if args.out or args.dump is not None else print
    dump_path = None
    dump_reservation = None
    dump_count = 1 if args.blocks is None else args.blocks
    try:
        addrs, section = requested_halfwords(args)
        has_halfwords = bool(addrs or section)
        if args.tolerant and not has_halfwords:
            raise ValueError("--tolerant requires requested halfword reads.")
        modes = (has_halfwords, args.block_check is not None, args.dump is not None)
        if sum(modes) > 1:
            raise ValueError("Choose one halfword, block-check or dump operation.")
        if args.dump is None and (args.blocks is not None or args.outfile is not None):
            raise ValueError("--blocks and --outfile require --dump.")
        if args.pause_ms is not None and args.dump is None and args.block_check is None:
            raise ValueError("--pause-ms requires --block-check or --dump.")
        if args.block_check is not None:
            validate_block_read(args.block_check, pause_ms)
        if args.dump is not None:
            validate_dump_range(args.dump, dump_count, pause_ms)
            dump_path = args.outfile or Path(f"dump-{args.dump:#010x}-{dump_count}blk.bin")
            dump_reservation = reservations.enter_context(
                reserve_output_directory(dump_path, staged=False, streamed=True)
            )
        if args.out:
            if not has_halfwords:
                raise ValueError("--out requires requested halfword reads.")
            publish_report = reservations.enter_context(reserve_new_output(args.out))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))
    except KeyboardInterrupt:
        print_diagnostic("Output preflight interrupted.", file=sys.stderr)
        return 130

    try:
        tr = Transport.open()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"USB connection failed: {exc}", file=sys.stderr)
        return 1

    if args.check or not any(modes):
        probe = 0x80000000
        try:
            val = tr.read_half(probe)
        except (OSError, RuntimeError, ValueError) as exc:
            print_diagnostic(f"Read test failed: {exc}", file=sys.stderr)
            return 1
        show(f"Read test {probe:#010x} -> {val:#06x}")
        if val != 0x0012:
            print("Read test returned an unexpected value for the reference G81.", file=sys.stderr)
            return 1
        if not any(modes):
            print("Read probe completed. USB identity and firmware compatibility are separate checks.")
            return 0

    if args.block_check is not None:
        try:
            return check_block(tr, args.block_check, pause_ms)
        except (OSError, RuntimeError, ValueError, OverflowError) as exc:
            print(f"Block check failed: {exc}", file=sys.stderr)
            return 1

    if dump_path is not None:
        return dump_blocks(tr, args.dump, dump_count, pause_ms, dump_path, reservation=dump_reservation)

    try:
        values, errors, interrupted = collect_halfwords(tr, chain(addrs, section), show)
    except (OSError, ValueError) as exc:
        print_diagnostic(f"Could not display halfword results: {exc}", file=sys.stderr)
        return 1

    if args.out:
        try:
            write_read_report(args.out, values, errors, interrupted=interrupted, publish=publish_report)
        except KeyboardInterrupt:
            print_diagnostic("Read report publication interrupted.", file=sys.stderr)
            return 130
        except (OSError, ValueError) as exc:
            print_diagnostic(f"Could not save read report: {exc}", file=sys.stderr)
            return 130 if interrupted else 1
    return 130 if interrupted else int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
