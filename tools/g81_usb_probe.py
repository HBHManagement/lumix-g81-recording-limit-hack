#!/usr/bin/env python3
"""
g81_usb_probe.py — Schritt 0 fuer den Laufzeit-Weg an der Lumix DMC-G81.

STRIKT LESEND. Dieses Skript oeffnet die Kamera nur zum Auslesen der
USB-Deskriptoren. Es sendet KEIN Service-Kommando, schreibt nichts, aendert
nichts an der Kamera. Ohne den Schalter --descriptors passiert gar nichts.

Zweck: Pruefen, ob die G81 im laufenden Betrieb das Vendor-Service-Interface
zeigt (Video-ID 0x04DA, Produkt-ID 0x2370, Interface-Klasse ff/a0/b0,
Bulk OUT 0x01, Bulk IN 0x82, Interrupt IN 0x83). Genau dieses Interface
benutzt das offene Referenzprojekt s5-unlocker (MIT) an der Lumix S5 mit
denselben Operationscodes (0x9B lesen / 0x9C schreiben).

Aufruf:
    python3 g81_usb_probe.py              # nur ioreg/system_profiler, keine Rechte noetig
    python3 g81_usb_probe.py --descriptors # zusaetzlich pyusb-Deskriptoren (nur lesend)
"""
from __future__ import annotations

import json
import plistlib
import subprocess
import sys

PANASONIC_VID = 0x04DA
EXPECTED_PID = {0x2370: "Vendor-Service-Interface (Ziel-Kennung)",
                0x2372: "PC-Modus",
                0x2374: "PictBridge/Print"}


def run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except Exception as exc:  # noqa: BLE001
        return f"<Fehler: {exc}>"


def via_ioreg() -> list[dict]:
    """USB-Geraete ueber ioreg auflisten — braucht keine Rechte, kein libusb."""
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
    print("G81 USB-PRUEFUNG — nur lesend, keine Kommandos an die Kamera")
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
        print("\nERGEBNIS: keine Panasonic-Kamera am USB gefunden.")
        print("-> Kabel anstecken (Datenkabel, nicht nur Ladekabel) und erneut starten.")
        return 1

    print(f"\nGefunden: {len(panasonic)} Panasonic-Geraet(e)")
    for dev in panasonic:
        pid = dev["pid"]
        label = EXPECTED_PID.get(pid, "unbekannte Kennung")
        print(f"  - {dev['name']}  VID={dev['vid']:#06x}  PID={pid:#06x}  -> {label}")
        if dev.get("serial"):
            print(f"    (Seriennummer vorhanden, wird nicht protokolliert)")

    target = [d for d in panasonic if d["pid"] == 0x2370]
    print("\n" + "-" * 70)
    if target:
        print("ERGEBNIS: Ziel-Kennung 0x2370 ist vorhanden.")
    else:
        print("ERGEBNIS: Ziel-Kennung 0x2370 NICHT vorhanden.")
        print("Hinweis: In den Service-Modus bringen (Tastenkombination siehe")
        print("         die eigene Service-Mode-Kurzanleitung) und erneut pruefen.")

    if "--descriptors" in sys.argv:
        print("\n" + "=" * 70)
        print("DESKRIPTOREN (pyusb, nur lesend)")
        print("=" * 70)
        try:
            import usb.core  # noqa: PLC0415
        except ImportError:
            print("pyusb fehlt. Installieren: python3 -m pip install --user pyusb")
            return 2
        for dev in panasonic:
            if dev["pid"] != 0x2370:
                continue
            handle = usb.core.find(idVendor=dev["vid"], idProduct=dev["pid"])
            if handle is None:
                print("Geraet gefunden, aber kein Zugriff (Rechte/Treiber).")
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
        print("\nErwartet fuer den Service-Transport: Interface ff/a0/b0,")
        print("Bulk OUT 0x01, Bulk IN 0x82, Interrupt IN 0x83.")
    print("\nNichts geschrieben, nichts gesendet. Kamera unveraendert.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
