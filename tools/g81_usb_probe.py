#!/usr/bin/env python3
"""
g81_usb_probe.py — step 0 for the runtime path on the Lumix DMC-G81.

By default this script checks the macOS inventory. With --descriptors it
inspects the active USB configuration through PyUSB on supported platforms.
The probe leaves the configuration unchanged. The separate read transport
may activate a configuration before selecting the service interface.

Purpose: check whether the G81 shows the vendor service interface
while running (vendor ID 0x04DA, product ID 0x2370, interface class ff/a0/b0,
bulk OUT 0x01, bulk IN 0x82, interrupt IN 0x83). This is exactly the interface
used by the open reference project s5-unlocker (MIT) on the Lumix S5 with
the same operation codes (0x9B read / 0x9C write).

Usage:
    python3 g81_usb_probe.py              # ioreg/system_profiler only, no privileges needed
    python3 g81_usb_probe.py --descriptors # additionally pyusb descriptors (read-only)
"""
from __future__ import annotations

import argparse
import json
import plistlib
import subprocess
import sys

if __package__:
    from .g81_service_read import PANASONIC_VID, SERVICE_PID, find_service_device, service_interface
else:
    from g81_service_read import PANASONIC_VID, SERVICE_PID, find_service_device, service_interface
EXPECTED_PID = {0x2370: "vendor service interface (target ID)",
                0x2372: "PC mode",
                0x2374: "PictBridge/Print"}


def run(cmd: list[str]) -> str | None:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        print(f"Could not read the {cmd[0]} USB inventory: {exc}", file=sys.stderr)
        return None
    if result.returncode != 0:
        detail = result.stderr.strip()
        reason = f"exit status {result.returncode}"
        if detail:
            reason += f": {detail}"
        print(f"Could not read the {cmd[0]} USB inventory: {reason}", file=sys.stderr)
        return None
    return result.stdout


def via_ioreg() -> list[dict]:
    """List USB devices via ioreg — needs no privileges, no libusb."""
    raw = run(["ioreg", "-p", "IOUSB", "-l", "-w", "0"])
    if raw is None:
        return []
    devices: list[dict] = []
    cur: dict | None = None
    for line in raw.splitlines():
        stripped = line.strip()
        node = stripped.lstrip("| \t")
        if node.startswith("+-o "):
            if cur and cur.get("vid") is not None:
                devices.append(cur)
            cur = {"name": node[4:].split("<")[0].strip(), "vid": None, "pid": None,
                   "serial": None, "raw": []}
        elif cur is not None:
            cur["raw"].append(stripped)
            for key, field in (('"idVendor" = ', "vid"), ('"idProduct" = ', "pid")):
                if key in stripped:
                    try:
                        cur[field] = int(stripped.split(key)[1].split()[0])
                    except (IndexError, ValueError):
                        pass
            if '"USB Serial Number" = ' in stripped:
                cur["serial"] = stripped.split('= ')[1].strip('"')
    if cur and cur.get("vid") is not None:
        devices.append(cur)
    return devices


def via_system_profiler() -> list[dict]:
    raw = run(["system_profiler", "-json", "SPUSBDataType"])
    if raw is None:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        try:
            data = plistlib.loads(raw.encode())
        except Exception:  # noqa: BLE001
            data = None
    items = data.get("SPUSBDataType") if isinstance(data, dict) else None
    if not isinstance(items, list):
        print("Could not read the system_profiler USB inventory. Expected an SPUSBDataType list.",
              file=sys.stderr)
        return []
    found: list[dict] = []

    def walk(node: dict) -> None:
        if not isinstance(node, dict):
            return
        vid, pid = node.get("vendor_id"), node.get("product_id")
        if vid and pid:
            found.append({"name": node.get("_name"), "vid": vid, "pid": pid,
                          "serial": node.get("serial_num")})
        children = node.get("_items")
        if isinstance(children, list):
            for child in children:
                walk(child)

    for item in items:
        walk(item)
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



def panasonic_devices(entries: list[dict]) -> list[dict]:
    found = []
    for entry in entries:
        vid, pid = parse_vid_pid(entry)
        if vid == PANASONIC_VID and pid is not None:
            found.append({"name": entry.get("name"), "vid": vid, "pid": pid,
                          "serial": bool(entry.get("serial"))})
    return found


def check_active_descriptors() -> int:
    try:
        dev = find_service_device()
        interface = service_interface(dev.get_active_configuration())
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Descriptor check failed: {exc}", file=sys.stderr)
        return 1
    print(f"Service interface {interface.bInterfaceNumber} in the active configuration.")
    for endpoint in interface:
        print(f"  Endpoint {endpoint.bEndpointAddress:#04x} type={endpoint.bmAttributes & 3}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect Panasonic USB service availability.", allow_abbrev=False
    )
    parser.add_argument("--descriptors", action="store_true",
                        help="inspect the currently active interface with PyUSB without configuring it")
    args = parser.parse_args(argv)
    if args.descriptors:
        return check_active_descriptors()

    devices = panasonic_devices(via_ioreg())
    if not any(device["pid"] == SERVICE_PID for device in devices):
        fallback = panasonic_devices(via_system_profiler())
        if not devices or any(device["pid"] == SERVICE_PID for device in fallback):
            devices = fallback
    for device in devices:
        vid, pid = device["vid"], device["pid"]
        print(f"  - {device['name']}  VID={vid:#06x}  PID={pid:#06x}  -> "
              f"{EXPECTED_PID.get(pid, 'unknown ID')}")
        if device["serial"]:
            print("    (serial number present, not logged)")

    count = sum(device["pid"] == SERVICE_PID for device in devices)
    if count != 1:
        print(f"Expected one service-mode device in the macOS inventory, found {count}.",
              file=sys.stderr)
        return 1
    print("Service USB ID present in the macOS inventory. Use --descriptors for interface validation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
