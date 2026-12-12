#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_usb_reset.py — Soft USB device reset if a service-mode session stalls.

Sends a standard USB bus reset (equivalent to unplugging and re-plugging the
cable) and verifies recovery with a single read-only liveness check (0x80000000).
Writes nothing to the camera.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from g81_service_read import PANASONIC_VID, SERVICE_PID, Transport  # noqa: E402


def find_dev(retries: int = 10, delay: float = 1.0):
    try:
        import libusb_package  # noqa: PLC0415
        import usb.core  # noqa: PLC0415
    except ImportError as exc:
        raise SystemExit(
            f"Missing dependency: {exc}. Install with:\n"
            "  python3 -m pip install --user pyusb libusb-package"
        ) from exc

    backend = libusb_package.get_libusb1_backend()
    for _ in range(retries):
        dev = usb.core.find(idVendor=PANASONIC_VID, idProduct=SERVICE_PID, backend=backend)
        if dev is not None:
            return dev
        time.sleep(delay)
    return None


def main() -> int:
    dev = find_dev(retries=3)
    if dev is None:
        print("[X] No camera with 04DA:2370 found.", file=sys.stderr)
        return 2
    print(f"[i] Device: bus {dev.bus} addr {dev.address}")

    print("[i] Sending USB reset...")
    try:
        dev.reset()
        print("[OK] USB reset sent without error")
    except Exception as exc:  # noqa: BLE001
        print(f"[!] reset() reported: {type(exc).__name__}: {exc}")
    time.sleep(4)

    dev = find_dev(retries=12, delay=1.0)
    if dev is None:
        print("[X] Device did not re-enumerate after reset. Unplug USB and power-cycle.", file=sys.stderr)
        return 3
    print(f"[OK] Re-enumerated: bus {dev.bus} addr {dev.address}")

    print("[i] Running read-only liveness check @ 0x80000000...")
    try:
        tr = Transport.open()
        val = tr.read_half(0x80000000)
        print(f"[OK] 0x80000000 -> {val:#06x} (camera responds normally)")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"[X] Liveness check failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
