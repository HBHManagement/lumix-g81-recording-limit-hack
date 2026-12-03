#!/usr/bin/env python3
"""
g81_service_read.py — LESENDES Service-Transport-Modul fuer die Lumix DMC-G81.

Dieses Modul kann NUR lesen. Ein Schreibbefehl (Op 0x9C) ist bewusst nicht
implementiert — nicht aus Versehen, sondern weil Schreibversuche erst an einem
zweiten Gehaeuse stattfinden (bewusste Sicherheitsvorgabe: Schreibtests nur an einem zweiten Gehäuse).

Protokoll (bestaetigt durch drei Modelle):
  - Lumix S5  : github.com/rileydeacon/s5-unlocker (MIT), op 0x9B/0x9C
  - Lumix GX9 : eigene RAM-Write-Messung, Frame 08 00 ff 9c 20 00 37 85 a5 5a … 76
  - Lumix GM5 : Firmware ueber denselben Transport gelesen
  Rahmen: 16 Byte, tx[0]=8, tx[2]=0xFF, tx[3]=Op, tx[4:8]=Adresse (LE),
  tx[14]=Summe der Bytes 1..13, tx[15]=0. Vor jedem Bulk-Transfer ein
  Control-Request (bmRequestType 0x40, bRequest 0, wIndex 0 = OUT, 1 = IN).
  Antwort: 1 Typ-Byte (8 bei Lesen), dann 16-Byte-Frame mit rx[3]=0x36,
  rx[14]=Checksumme, rx[15]=0; Wert = rx[4] | rx[5]<<8.

Aufruf:
    python3 g81_service_read.py --check
    python3 g81_service_read.py --read 0x80000000
    python3 g81_service_read.py --read-list addr.txt --out werte.json
    python3 g81_service_read.py --section 0x86820000 --count 32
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
DEFAULT_PAUSE_MS = 100  # bewährte Vorgabe aus der Community-Forschung: schnelles Lesen hat Kameras eingefroren

def frame_sum(buf) -> int:
    """Summe der Bytes 1..len-3 — identisch zu g_sum() im S5-Referenztool."""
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
    """1-KiB-Block-Lesung, Op 0x5C — class-one-Frame mit exklusiver Endadresse."""
    tx = bytearray(BLOCK_FRAME_BYTES)
    tx[0] = 1
    tx[2] = 0xFF
    tx[3] = OP_BLOCK
    tx[4:8] = start.to_bytes(4, "little")
    tx[8:12] = (start + BLOCK_BYTES).to_bytes(4, "little")
    tx[BLOCK_FRAME_BYTES - 2] = frame_sum(bytes(tx))
    return bytes(tx)


class Transport:
    """Duenne Huelle um pyusb. Nur lesende Operationen."""

    def __init__(self, device, out_ep: int, in_ep: int):
        self.device = device
        self.out_ep = out_ep
        self.in_ep = in_ep

    # -- Aufbau ---------------------------------------------------------
    @classmethod
    def open(cls) -> "Transport":
        try:
            import libusb_package  # noqa: PLC0415
            import usb.core  # noqa: PLC0415
        except ImportError as exc:
            raise SystemExit(
                f"Fehlt: {exc}. Installieren mit:\n"
                "  python3 -m pip install --user pyusb libusb-package"
            ) from exc

        backend = libusb_package.get_libusb1_backend()
        dev = usb.core.find(idVendor=PANASONIC_VID, idProduct=SERVICE_PID,
                            backend=backend)
        if dev is None:
            raise SystemExit(
                "Keine Kamera mit Kennung 04DA:2370 gefunden.\n"
                "  - Datenkabel (kein Ladekabel) am der lokale Rechner verwenden\n"
                "  - Kamera einschalten; ggf. erst in den Service-Modus bringen\n"
                "    (Tastenkombination: die eigene Service-Mode-Kurzanleitung)\n"
                "  - Kennung pruefen: python3 g81_usb_probe.py"
            )
        try:
            dev.set_configuration()
        except Exception:  # noqa: BLE001  (schon konfiguriert ist kein Fehler)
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
            raise SystemExit("Bulk-Endpunkte nicht gefunden — Abbruch.")
        print(f"[i] Endpunkte: OUT {out_ep:#04x}  IN {in_ep:#04x}", file=sys.stderr)
        return cls(dev, out_ep, in_ep)

    # -- Protokollschritte ---------------------------------------------
    def _prepare(self, index: int) -> None:
        """Panasonics Control-Request vor jedem Transfer (wIndex 0 = OUT, 1 = IN)."""
        self.device.ctrl_transfer(0x40, 0, 0, index, None, timeout=TIMEOUT_MS)

    def read_half(self, addr: int) -> int:
        tx = build_read_frame(addr)
        self._prepare(0)
        self.device.write(self.out_ep, tx, timeout=TIMEOUT_MS)

        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 8:
            raise RuntimeError(f"Typbyte unerwartet: {bytes(typ).hex()} (erwartet 08)")

        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != FRAME_BYTES:
            raise RuntimeError(f"Antwortlaenge {len(rx)} statt {FRAME_BYTES}")
        if rx[3] != 0x36:
            raise RuntimeError(f"Antwort-Op unerwartet: {rx[3]:#04x} (erwartet 0x36)")
        if rx[14] != frame_sum(rx) or rx[15] != 0:
            raise RuntimeError(
                f"Checksumme/Terminator ungueltig (rx14={rx[14]:#04x} "
                f"berechnet={frame_sum(rx):#04x} rx15={rx[15]:#04x}) — Abbruch"
            )
        return rx[4] | (rx[5] << 8)

    def read_block(self, start: int, pause_ms: int = DEFAULT_PAUSE_MS) -> bytes:
        """1024 Byte ab start (muss 1024-byte-ausgerichtet sein), Op 0x5C."""
        if start % BLOCK_BYTES:
            raise ValueError("Startadresse nicht 1024-byte-ausgerichtet")
        tx = build_block_frame(start)
        self._prepare(0)
        self.device.write(self.out_ep, tx, timeout=TIMEOUT_MS)
        if pause_ms:
            time.sleep(pause_ms / 1000.0)   # Pause nach Community-Vorgabe
        self._prepare(1)
        typ = self.device.read(self.in_ep, 1, timeout=TIMEOUT_MS)
        if len(typ) != 1 or typ[0] != 1:
            raise RuntimeError(f"Typbyte unerwartet: {bytes(typ).hex()} (erwartet 01)")
        self._prepare(1)
        rx = bytes(self.device.read(self.in_ep, BLOCK_FRAME_BYTES, timeout=TIMEOUT_MS))
        if len(rx) != BLOCK_FRAME_BYTES:
            raise RuntimeError(f"Antwortlaenge {len(rx)} statt {BLOCK_FRAME_BYTES}")
        if rx[0] != 1 or rx[1] != 0 or rx[2] != 0xFF or rx[3] != 0x05:
            raise RuntimeError(
                f"Antwortkopf unerwartet: {rx[0]:#04x} {rx[1]:#04x} {rx[2]:#04x} {rx[3]:#04x}"
            )
        if rx[-2] != frame_sum(rx) or rx[-1] != 0:
            raise RuntimeError(
                f"Checksumme/Terminator ungueltig (rx-2={rx[-2]:#04x} "
                f"berechnet={frame_sum(rx):#04x} rx-1={rx[-1]:#04x}) — Abbruch"
            )
        return rx[4:4 + BLOCK_BYTES]

    # -- Lesende Komfortfunktionen -------------------------------------
    def read_many(self, addrs: list[int], pause: float = 0.02) -> dict[str, int]:
        out: dict[str, int] = {}
        for addr in addrs:
            out[f"{addr:#010x}"] = self.read_half(addr)
            time.sleep(pause)
        return out

    def range_addrs(self, base: int, count: int, step: int = 2) -> list[int]:
        return [base + i * step for i in range(count)]


def main() -> int:
    ap = argparse.ArgumentParser(description="G81 Service-Transport, nur lesend")
    ap.add_argument("--check", action="store_true",
                    help="Verbindung, Endpunkte und ein Testwert (0x80000000)")
    ap.add_argument("--read", type=lambda s: int(s, 0), action="append",
                    help="eine Adresse lesen (mehrfach moeglich)")
    ap.add_argument("--read-list", type=Path, help="Datei mit Adressen, eine pro Zeile")
    ap.add_argument("--section", type=lambda s: int(s, 0),
                    help="Basisadresse fuer einen Bereich")
    ap.add_argument("--count", type=int, default=0, help="Anzahl Halbworte im Bereich")
    ap.add_argument("--step", type=int, default=2, help="Schrittweite im Bereich (default 2)")
    ap.add_argument("--out", type=Path, help="Ergebnis als JSON schreiben")
    ap.add_argument("--tolerant", action="store_true",
                    help="beim Kartieren: Fehler protokollieren und weitermachen "
                         "(Abbruch erst nach 3 Fehlern in Folge)")
    ap.add_argument("--block-check", type=lambda s: int(s, 0),
                    help="einen 1-KiB-Block (Op 0x5C) lesen und gegen Halbwort-Lesung pruefen")
    ap.add_argument("--dump", type=lambda s: int(s, 0),
                    help="Blockdump ab dieser Adresse (1024-byte-ausgerichtet)")
    ap.add_argument("--blocks", type=int, default=0, help="Anzahl 1-KiB-Bloecke beim Dump")
    ap.add_argument("--pause-ms", type=int, default=DEFAULT_PAUSE_MS,
                    help=f"Pause nach jedem Block in ms (Vorgabe {DEFAULT_PAUSE_MS})")
    ap.add_argument("--outfile", type=Path, help="Zieldatei des Dumps (wird angehaengt)")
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

    if args.check or not (addrs or args.block_check is not None or args.dump is not None):
        probe = 0x80000000
        try:
            val = tr.read_half(probe)
            print(f"OK  Lesetest {probe:#010x} -> {val:#06x}")
        except Exception as exc:  # noqa: BLE001
            print(f"Lesetest fehlgeschlagen: {exc}")
            return 1
        if not (addrs or args.block_check is not None or args.dump is not None):
            print("Hinweis: nur der Lesetest wurde gefahren (nur lesend, nichts gesendet "
                  "ausser op 0x9B).")
            return 0

    if args.block_check is not None:
        data = tr.read_block(args.block_check, args.pause_ms)
        print(f"Block {args.block_check:#010x}: {len(data)} Byte gelesen")
        print("erste 32 Byte:", data[:32].hex(" "))
        ok = True
        for i in range(8):
            w = tr.read_half(args.block_check + i * 2)
            b = int.from_bytes(data[i * 2:i * 2 + 2], "little")
            if w != b:
                ok = False
                print(f"  ABWEICHUNG @+{i * 2:#04x}: halbwort={w:#06x} block={b:#06x}")
        print("Gegenprobe Halbwort <-> Block:", "IDENTISCH (Blockmodus verifiziert)" if ok else "ABWEICHUNG")
        return 0 if ok else 1

    if args.dump is not None:
        n = args.blocks or 1
        outfile = args.outfile or Path(f"dump-{args.dump:#010x}-{n}blk.bin")
        written = 0
        with open(outfile, "ab") as fh:
            for i in range(n):
                addr = args.dump + i * BLOCK_BYTES
                try:
                    data = tr.read_block(addr, args.pause_ms)
                except Exception as exc:  # noqa: BLE001
                    print(f"Block {i} @ {addr:#010x} FEHLER: {exc}")
                    print("Abbruch — Dump bleibt erhalten, Fortsetzung mit "
                          f"--dump {addr:#010x}")
                    break
                fh.write(data)
                written += 1
                if i % 32 == 0 or i == n - 1:
                    print(f"  {i + 1}/{n} ({100 * (i + 1) / n:.1f}%) @ {addr:#010x}")
        print(f"Geschrieben: {outfile} ({written} Bloecke, {written * BLOCK_BYTES} Byte)")
        return 0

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
            print(f"{addr:#010x} = FEHLER: {exc}")
            if not args.tolerant or streak >= 3:
                print("Abbruch — bei fehlgeschlagener Validierung wird nicht weitergelesen.")
                break

    if args.out:
        args.out.write_text(json.dumps(
            {"werte": values, "fehler": errors}, indent=2))
        print(f"\nGeschrieben: {args.out} ({len(values)} Werte, {len(errors)} Fehler)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
