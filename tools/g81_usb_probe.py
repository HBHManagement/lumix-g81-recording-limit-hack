#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_usb_probe.py — Read-only USB presence & descriptor check for Lumix DMC-G81.

STRICTLY READ-ONLY. Never sends any service command or modifies the camera.

Checks whether a Panasonic camera is attached in USB service mode:
  VID 0x04DA, PID 0x2370 (vendor interface ff/a0/b0, Bulk OUT 0x01, Bulk IN 0x82).

Works on macOS (via ioreg/system_profiler or pyusb) and on Linux/Windows (via pyusb).

Usage:
    python3 tools/g81_usb_probe.py
    python3 tools/g81_usb_probe.py --descriptors
"""
from __future__ import annotations

import json
import platform
import plistlib
import subprocess
import sys

PANASONIC_VID = 0x04DA
EXPECTED_PID = {
    0x2370: "vendor service interface (target ID)",
    0x2372: "PC / mass-storage mode (not service mode)",
    0x2374: "PictBridge / Print mode",
}


def run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return ""


def via_ioreg() -> list[dict]:
    """List USB devices on macOS via ioreg (needs no privileges or libusb)."""
    raw = run(["ioreg", "-p", "IOUSB", "-l", "-w", "0"])
    devices: list[dict] = []
    cur: dict | None = None
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("+-o "):
            if cur and cur.get("vid") is not None:
                devices.append(cur)
            cur = {"name": stripped[4:].split("<")[0].strip(), "vid": None, "pid": None, "serial": None}
        elif cur is not None:
            for key, field in (('"idVendor" = ', "vid"), ('"idProduct" = ', "pid")):
                if key in stripped:
                    try:
                        cur[field] = int(stripped.split(key)[1].split()[0])
                    except (IndexError, ValueError):
                        pass
            if '"USB Serial Number" = ' in stripped:
                cur["serial"] = True
    if cur and cur.get("vid") is not None:
        devices.append(cur)
    return devices


def via_system_profiler() -> list[dict]:
    raw = run(["system_profiler", "-json", "SPUSBDataType"])
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        try:
            data = plistlib.loads(raw.encode())
        except Exception:  # noqa: BLE001
            return []
    found: list[dict] = []

    def walk(node: dict) -> None:
        if not isinstance(node, dict):
            return
        vid, pid = node.get("vendor_id"), node.get("product_id")
        if vid and pid:
            found.append({
                "name": node.get("_name"),
                "vid": vid,
                "pid": pid,
                "serial": bool(node.get("serial_num")),
            })
        for child in node.get("_items", []) or []:
            walk(child)

    for item in data.get("SPUSBDataType", []):
        walk(item)
    return found


def via_pyusb() -> list[dict]:
    """Cross-platform USB enumeration via pyusb + libusb-package."""
    try:
        import libusb_package  # noqa: PLC0415
        import usb.core  # noqa: PLC0415
        backend = libusb_package.get_libusb1_backend()
    except ImportError:
        try:
            import usb.core  # noqa: PLC0415
            backend = None
        except ImportError:
            return []

    found: list[dict] = []
    try:
        devs = usb.core.find(find_all=True, idVendor=PANASONIC_VID, backend=backend) or []
    except Exception:  # noqa: BLE001
        return []
    for dev in devs:
        found.append({
            "name": f"Panasonic USB ({dev.idVendor:#06x}:{dev.idProduct:#06x})",
            "vid": int(dev.idVendor),
            "pid": int(dev.idProduct),
            "serial": bool(getattr(dev, "iSerialNumber", 0)),
        })
    return found


def parse_vid_pid(entry: dict) -> tuple[int | None, int | None]:
    def num(value):
        if value is None:
            return None
        if isinstance(value, int):
            return value
        text = str(value).strip().lower()
        try:
            return int(text, 16) if text.startswith("0x") else int(text)
        except ValueError:
            return None
    return num(entry.get("vid")), num(entry.get("pid"))


def main() -> int:
    print("=" * 70)
    print("G81 USB CHECK — strictly read-only, no commands sent to the camera")
    print("=" * 70)

    entries: list[dict] = []
    if platform.system() == "Darwin":
        entries = via_ioreg() or via_system_profiler()
    if not entries:
        entries = via_pyusb()

    panasonic = []
    for entry in entries:
        vid, pid = parse_vid_pid(entry)
        if vid == PANASONIC_VID:
            panasonic.append({
                "name": entry.get("name"),
                "vid": vid,
                "pid": pid,
                "serial": entry.get("serial"),
            })

    if not panasonic:
        print("\nRESULT: no Panasonic camera found on USB.")
        print("-> Connect a direct USB data cable (not charge-only) and ensure the camera is powered on.")
        if platform.system() != "Darwin":
            print("-> Make sure pyusb + libusb-package are installed: python3 -m pip install --user pyusb libusb-package")
        return 1

    print(f"\nFound: {len(panasonic)} Panasonic device(s)")
    for dev in panasonic:
        pid = dev["pid"]
        label = EXPECTED_PID.get(pid, "unknown ID")
        print(f"  - {dev['name']}  VID={dev['vid']:#06x}  PID={pid:#06x}  -> {label}")
        if dev.get("serial"):
            print("    (serial number present, not logged)")

    target = [d for d in panasonic if d["pid"] == 0x2370]
    print("\n" + "-" * 70)
    if target:
        print("RESULT: target service-mode ID 04DA:2370 is present.")
    else:
        print("RESULT: target service-mode ID 04DA:2370 NOT present.")
        print("Hint: switch the camera into USB service mode (not PC mode 0x2372) and run again.")

    if "--descriptors" in sys.argv:
        print("\n" + "=" * 70)
        print("DESCRIPTORS (pyusb, read-only)")
        print("=" * 70)
        try:
            import libusb_package  # noqa: PLC0415
            import usb.core  # noqa: PLC0415
            backend = libusb_package.get_libusb1_backend()
        except ImportError:
            print("pyusb / libusb-package missing. Install: python3 -m pip install --user pyusb libusb-package")
            return 2
        for dev in panasonic:
            if dev["pid"] != 0x2370:
                continue
            handle = usb.core.find(idVendor=dev["vid"], idProduct=dev["pid"], backend=backend)
            if handle is None:
                print("Device found, but no access (check USB permissions / driver).")
                continue
            for cfg in handle:
                print(f"\nConfiguration {cfg.bConfigurationValue}: {cfg.bNumInterfaces} Interface(s)")
                for intf in cfg:
                    print(
                        f"  Interface {intf.bInterfaceNumber} Alternate {intf.bAlternateSetting}: "
                        f"class={intf.bInterfaceClass:#04x} sub={intf.bInterfaceSubClass:#04x} "
                        f"proto={intf.bInterfaceProtocol:#04x} ({intf.bNumEndpoints} Endpoints)"
                    )
                    for ep in intf:
                        direction = "IN" if ep.bEndpointAddress & 0x80 else "OUT"
                        print(
                            f"    Endpoint {ep.bEndpointAddress:#04x} {direction} "
                            f"type={ep.bmAttributes & 0x03} maxpacket={ep.wMaxPacketSize}"
                        )
        print("\nExpected for service transport: interface ff/a0/b0, Bulk OUT 0x01, Bulk IN 0x82.")

    print("\nNothing written, nothing sent. Camera unchanged.")
    return 0 if target else 1


if __name__ == "__main__":
    raise SystemExit(main())
