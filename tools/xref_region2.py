#!/usr/bin/env python3
"""Zweiter Belegsatz: existiert die Regionstabelle mehrfach? Wie wird sie adressiert?

1) Absolute Woerter auf 0x80530000 / 0x80532C00 / 0x80532D16 zaehlen (0 = kein absoluter Pfad)
2) Alle Vorkommen des uint16-Musters 0,600,1200,1800,2400 im Dump
3) Plausibilitaet der Disassembly am Dump-Anfang (ist 0x80507000 Code?)
"""
import numpy as np

DUMP = None  # Pfad als Argument übergeben
BASE = 0x80507000
TARGETS = [0x80530000, 0x80532C00, 0x80532D16, 0x80534000, 0x80520000]

mm4 = np.memmap(DUMP, dtype="<u4", mode="r")
print("=== absolute Woerter ===")
for t in TARGETS:
    n = int((mm4 == t).sum())
    print(f"  {t:#010x}: {n}")

mm2 = np.memmap(DUMP, dtype="<u2", mode="r")
print("\n=== uint16-Musterfolge 0,600,1200,1800,2400 ===")
seq = [0, 600, 1200, 1800, 2400]
a, b = mm2[:-1], mm2[1:]
starts = np.nonzero((a == 600) & (b == 1200))[0] - 1
print(f"  Kandidaten (600,1200): {len(starts)}")
good = []
for s in starts[:200000]:
    if s < 1:
        continue
    if [int(x) for x in mm2[s - 1:s + 4]] == seq:
        good.append(int(s))
print(f"  vollstaendige Treffer: {len(good)}")
for s in good[:20]:
    ram = BASE + s * 2
    print(f"    Datei-Offset {s*2:#x}  RAM {ram:#010x}")
print("\n=== Disassembly-Stichprobe Dump-Anfang ===")
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
raw = np.memmap(DUMP, dtype="u1", mode="r")
for off in (0x0, 0x1000, 0x10000, 0x2BC00, 0x400000):
    buf = bytes(raw[off:off + 32])
    ins = list(md.disasm(buf, BASE + off))[:8]
    print(f"  Offset {off:#08x}: " + " | ".join(f"{i.mnemonic} {i.op_str}" for i in ins))
print("\n=== Hexdump um Datei-Offset 0x2BC00 ===")
buf = bytes(raw[0x2BBE0:0x2BC60])
for i in range(0, len(buf), 16):
    print(f"  {0x2BBE0+i:#08x}: " + " ".join(f"{b:02x}" for b in buf[i:i+16]))
print("FERTIG")
