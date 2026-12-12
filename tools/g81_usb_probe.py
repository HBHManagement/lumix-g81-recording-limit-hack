#!/usr/bin/env python3
"""
g81_usb_probe.py — step 0 for the runtime path on the Lumix DMC-G81.

STRICTLY READ-ONLY. This script opens the camera only to read the USB
descriptors. It sends NO service command, writes nothing, changes
nothing on the camera. Without the --descriptors flag nothing happens at all.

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

import json
import plistlib
import subprocess
import sys

PANASONIC_VID = 0x04DA
EXPECTED_PID = {0x2370: "vendor service interface (target ID)",
                0x2372: "PC mode",
                0x2374: "PictBridge/Print"}


def run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except Exception as exc:  # noqa: BLE001
        return f"<Error: {exc}>"


def via_ioreg() -> list[dict]:
    """List USB devices via ioreg — needs no privileges, no libusb."""
    raw = run(["ioreg", "-p", "IOUSB", "-l", "-w", "0"])
    devices: list[dict] = []
    cur: dict | None = None
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.startswith("+-o "):
            if cur and cur.get("vid") is not None:
                devices.append(cur)
            cur = {"name": stripped[4:].split("<")[0].strip(), "vid": None, "pid": None,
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
            found.append({"name": node.get("_name"), "vid": vid, "pid": pid,
                          "serial": node.get("serial_num")})
        for child in node.get("_items", []) or []:
            walk(child)

    for item in data.get("SPUSBDataType", []):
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


def main() -> int:
    print("=" * 70)
    print("G81 USB CHECK — read-only, no commands sent to the camera")
    print("=" * 70)

    entries = via_ioreg()
    if not entries:
        entries = via_system_profiler()
    panasonic = []
    for entry in entries:
        vid, pid = parse_vid_pid(entry)
        if vid == PANASONIC_VID:
            panasonic.append({"name": entry.get("name"), "vid": vid, "pid": pid,
                              "serial": entry.get("serial")})

    if not panasonic:
        print("\nRESULT: no Panasonic camera found on USB.")
        print("-> Plug in the cable (data cable, not charge-only) and try again.")
        return 1

    print(f"\nFound: {len(panasonic)} Panasonic device(s)")
    for dev in panasonic:
        pid = dev["pid"]
        label = EXPECTED_PID.get(pid, "unknown ID")
        print(f"  - {dev['name']}  VID={dev['vid']:#06x}  PID={pid:#06x}  -> {label}")
        if dev.get("serial"):
            print(f"    (serial number present, not logged)")

    target = [d for d in panasonic if d["pid"] == 0x2370]
    print("\n" + "-" * 70)
    if target:
        print("RESULT: target ID 0x2370 is present.")
    else:
        print("RESULT: target ID 0x2370 NOT present.")
        print("Hint: enter service mode (key combo: see your own service-mode")
        print("         quick guide) and check again.")

    if "--descriptors" in sys.argv:
        print("\n" + "=" * 70)
        print("DESCRIPTORS (pyusb, read-only)")
        print("=" * 70)
        try:
            import usb.core  # noqa: PLC0415
        except ImportError:
            print("pyusb is missing. Install: python3 -m pip install --user pyusb")
            return 2
        for dev in panasonic:
            if dev["pid"] != 0x2370:
                continue
            handle = usb.core.find(idVendor=dev["vid"], idProduct=dev["pid"])
            if handle is None:
                print("Device found, but no access (permissions/driver).")
                continue
            for cfg in handle:
                print(f"\nConfiguration {cfg.bConfigurationValue}: "
                      f"{cfg.bNumInterfaces} Interface(s)")
                for intf in cfg:
                    print(f"  Interface {intf.bInterfaceNumber} "
                          f"Alternate {intf.bAlternateSetting}: "
                          f"class={intf.bInterfaceClass:#04x} "
                          f"sub={intf.bInterfaceSubClass:#04x} "
                          f"proto={intf.bInterfaceProtocol:#04x} "
                          f"({intf.bNumEndpoints} Endpoints)")
                    for ep in intf:
                        direction = "IN" if ep.bEndpointAddress & 0x80 else "OUT"
                        print(f"    Endpoint {ep.bEndpointAddress:#04x} "
                              f"{direction} type={ep.bmAttributes & 0x03} "
                              f"maxpacket={ep.wMaxPacketSize}")
        print("\nExpected for the service transport: interface ff/a0/b0,")
        print("Bulk OUT 0x01, Bulk IN 0x82, Interrupt IN 0x83.")
    print("\nNothing written, nothing sent. Camera unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
