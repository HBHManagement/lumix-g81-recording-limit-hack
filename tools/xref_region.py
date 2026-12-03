#!/usr/bin/env python3
"""xref scan: who in the dump points to the region table at 0x80532C00?

Finds all 4-byte words whose value lies in [BASE_LO, BASE_HI], grouped by value,
and disassembles the preceding context (ARM + Thumb) for the top values on PC-relative LDR.
"""
import struct
import sys
from collections import Counter

import numpy as np

DUMP = None  # path passed as argument
FLASH_BASE = 0x80507000          # file offset 0 == this RAM address
BASE_LO, BASE_HI = 0x80532000, 0x80534000
LIMIT_PER_VALUE = 40

mm = np.memmap(DUMP, dtype="<u4", mode="r")
mask = (mm >= BASE_LO) & (mm <= BASE_HI)
idx = np.nonzero(mask)[0]
vals = mm[idx]
print(f"Words in range {BASE_LO:#x}-{BASE_HI:#x}: {len(idx)}")
cnt = Counter(vals.tolist())
for value, n in cnt.most_common(25):
    print(f"  {value:#010x}  n={n}")

# top values: disassemble context
TOP = [v for v, _ in cnt.most_common(8)]
hits = {v: idx[vals == v][:LIMIT_PER_VALUE] for v in TOP}

try:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
except ImportError:
    sys.exit("capstone is missing")

md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)

raw = np.memmap(DUMP, dtype="u1", mode="r")


def window_literal_refs(fileoff, value, back=320):
    """Finds instructions before fileoff whose PC-relative LDR points to the literal address."""
    lit_addr = FLASH_BASE + fileoff * 4
    start = max(0, fileoff * 4 - back)
    buf = bytes(raw[start:fileoff * 4 + 4])
    start_addr = FLASH_BASE + start
    found = []
    for md, tag in ((md_arm, "ARM"), (md_thumb, "THUMB")):
        for ins in md.disasm(buf, start_addr):
            if ins.mnemonic != "ldr" or not ins.op_str.startswith(("r",)):
                continue
            if "pc" not in ins.op_str:
                continue
            try:
                imm = int(ins.op_str.split("#")[-1].rstrip("]"), 0)
            except ValueError:
                continue
            if tag == "ARM":
                target = ins.address + 8 + imm
            else:
                target = (ins.address + 4 & ~3) + (imm & ~3)
            if target == lit_addr:
                found.append(f"{tag} {ins.address:#010x}: {ins.mnemonic} {ins.op_str}  -> {target:#010x}")
    return found


print("\n=== Context of the top literals ===")
for value in TOP:
    print(f"\n--- Literal {value:#010x} ---")
    for k, off in enumerate(hits[value][:6]):
        lit_addr = FLASH_BASE + int(off) * 4
        refs = window_literal_refs(int(off), value)
        print(f"  [{k}] file offset {int(off)*4:#x} -> literal address {lit_addr:#010x}"
              f"  | Refs: {len(refs)}")
        for r in refs[:3]:
            print("       " + r)
print("\nDONE")
