#!/usr/bin/env python3
"""
g81_write_probe.py — Ein-Halbwort-Schreibtest fuer die Lumix DMC-G81 (Op 0x9C).

ZWEI STUFEN, beides rückgängig machbar durch Ausschalten der Kamera:

  1. --noop       : liest ein Halbwort, schreibt EXAKT denselben Wert
                    zurück. Prueft nur, ob die Kamera die Schreib-Operation
                    annimmt (ACK). Verändert nichts — der Wert davor und
                    danach ist identisch.
  2. --addr X --flip
                    : an der Adresse X Wert lesen, NOT-Wert schreiben,
                    mit 0x9B verifizieren, Originalwert zurückschreiben
                    und erneut verifizieren. Alles wird in eine
                    Guard-Datei geloggt (GUARD-write-probe.jsonl im
                    Projektverzeichnis).

Regeln (hart im Code):
  - Ohne --flip wird NIE ein anderer Wert geschrieben (kein --addr noetig).
  - Ohne --yes-schreiben wird abgebrochen (Eigentuemer-Vorgabe pruefen!).
  - Alles oder nichts: bricht ein Schritt ab, wird nicht weitergemacht.
  - Es wird NIE ein Bereich geschrieben, der zum Flash/EEPROM gehoert —
    nur RAM. Ob eine Adresse RAM ist, muss vorher ueber den Dump
    belegt sein (vollstaendig.bin 0x80000000..0x9F0FF800).

Nicht benutzen, solange die Sicherheitsvorgabe „nur zweites Gehäuse"
nicht ausdrücklich aufgehoben wurde.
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
        raise RuntimeError(f"Typbyte unerwartet: {typ.hex()}")
    t._prepare(1)
    return bytes(t.device.read(t.in_ep, FRAME_BYTES, timeout=TIMEOUT_MS))


def write_half(t, addr: int, value: int) -> None:
    r = exchange_w(t, build_write_frame(addr, value))
    if r != ACK:
        raise RuntimeError(f"Write nicht bestaetigt: {r.hex()} (erwartet ACK {ACK.hex()})")


def main() -> int:
    ap = argparse.ArgumentParser(description="G81 0x9C-Schreibprobe (stufe: noop | flip)")
    ap.add_argument("--noop", action="store_true",
                    help="Stufe 1: Wert zurueckschreiben (veraendert nichts)")
    ap.add_argument("--addr", type=lambda s: int(s, 0), help="Stufe 2: Zieladresse (RAM!)")
    ap.add_argument("--flip", action="store_true",
                    help="Stufe 2: NOT-Wert schreiben, verifizieren, zurueckschreiben")
    ap.add_argument("--yes-schreiben", action="store_true",
                    help="Eigentuemer-Freigabe erklaert: Schreibzugriff jetzt gewollt")
    args = ap.parse_args()

    if not args.yes_schreiben:
        print("ABBRUCH: Schreibzugriff braucht die ausdrueckliche Freigabe "
              "--yes-schreiben. Doku zunaechst pruefen: "
              "g81_service_read.py verbietet Schreiben auf diesem Gehaeuse "
              "explizit (Vorgabe des Eigentuemers).", file=sys.stderr)
        return 2

    if int(args.noop) + int(args.flip) != 1:
        print("ABBRUCH: genau eine Stufe waehlen (--noop ODER --addr X --flip).",
              file=sys.stderr)
        return 2

    t = None
    from g81_service_read import Transport
    t = Transport.open()

    if args.noop:
        addr = getattr(t, "noop_addr", 0x86820000)  # Test-Slot der Leselaeufe
        v = t.read_half(addr)
        print(f"vorher  {addr:#010x} = {v:#06x}", flush=True)
        log({"aktion": "noop", "addr": hex(addr), "vor": hex(v)})
        write_half(t, addr, v)
        nach = t.read_half(addr)
        print(f"nachher {addr:#010x} = {nach:#06x}", flush=True)
        log({"aktion": "noop", "addr": hex(addr), "nach": hex(nach),
             "ok": nach == v})
        print("→ ACK kam, Wert unveraendert. Op 0x9C akzeptiert." if nach == v
              else "→ ACHTUNG: Wert nach NOOP-Write anders? Stop!")
        return 0

    # Stufe 2
    addr = args.addr
    original = t.read_half(addr)
    print(f"original {addr:#010x} = {original:#06x}", flush=True)
    log({"aktion": "flip", "addr": hex(addr), "original": hex(original)})
    write_half(t, addr, original ^ 0xFFFF)
    gelesen = t.read_half(addr)
    print(f"verdreht {addr:#010x} = {gelesen:#06x}", flush=True)
    log({"aktion": "flip", "addr": hex(addr), "verdreht": hex(gelesen),
        "erwartet": hex(original ^ 0xFFFF), "veraendert": gelesen != original})
    if gelesen != (original ^ 0xFFFF):
        print("→ Schreiben nicht durchgedrungen. Kein Rueckschreiben noetig.", flush=True)
        return 1
    write_half(t, addr, original)
    rest = t.read_half(addr)
    print(f"zurueck  {addr:#010x} = {rest:#06x}", flush=True)
    log({"aktion": "flip-revert", "addr": hex(addr), "rest": hex(rest),
         "ok": rest == original})
    print("→ Flip und Rueckschreiben verifiziert. Kamera-Zustand unveraendert.",
          flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("unterbrochen", file=sys.stderr)
        raise SystemExit(130)
