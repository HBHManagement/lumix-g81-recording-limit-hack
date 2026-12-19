#!/usr/bin/env python3
"""xref scan: who in the dump points to the region table at 0x80532C00?

Finds all 4-byte words whose value lies in [BASE_LO, BASE_HI], grouped by value,
and disassembles the preceding context (ARM + Thumb) for the top values on PC-relative LDR.
ARM candidates are decoded at each word boundary and Thumb candidates at
each halfword boundary. The matches are possible references in mixed data.
"""
import argparse
from pathlib import Path
from collections import Counter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path, help="path to a local binary dump")
    args = parser.parse_args(argv)
    if not args.dump.is_file() or args.dump.stat().st_size < 4:
        parser.error("provide a nonempty dump file containing complete words")
    try:
        import numpy as np
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, CS_MODE_ARM
        from capstone.arm_const import ARM_INS_LDR, ARM_OP_MEM, ARM_REG_PC
    except ImportError as exc:
        parser.error(f"missing research dependency: {exc}")

    FLASH_BASE = 0x80507000          # file offset 0 == this RAM address
    BASE_LO, BASE_HI = 0x80532000, 0x80534000
    LIMIT_PER_VALUE = 40

    mm = np.memmap(args.dump, dtype="<u4", mode="r", shape=(args.dump.stat().st_size // 4,))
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


    md_arm = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md_thumb = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_arm.detail = md_thumb.detail = True

    raw = np.memmap(args.dump, dtype="u1", mode="r")


    def window_literal_refs(fileoff):
        """Finds instructions before fileoff whose PC-relative LDR points to the literal address."""
        lit_addr = FLASH_BASE + fileoff * 4
        start = max(0, fileoff * 4 - 320)
        buf = bytes(raw[start:fileoff * 4])
        start_addr = FLASH_BASE + start
        def aligned_instructions(disassembler, alignment):
            for offset in range(0, len(buf), alignment):
                # Both ARM and Thumb instructions use at most four bytes.
                yield from disassembler.disasm(buf[offset:offset + 4], start_addr + offset, count=1)

        found = []
        for tag, disassembler, alignment in (("ARM", md_arm, 4), ("THUMB", md_thumb, 2)):
            for ins in aligned_instructions(disassembler, alignment):
                if ins.id != ARM_INS_LDR or ins.writeback:
                    continue
                operands = ins.operands
                if len(operands) != 2 or operands[1].type != ARM_OP_MEM:
                    continue
                memory = operands[1].mem
                if memory.base != ARM_REG_PC or memory.index:
                    continue
                if tag == "ARM":
                    target = ins.address + 8 + memory.disp
                else:
                    target = ((ins.address + 4) & ~3) + memory.disp
                if target == lit_addr:
                    found.append(f"{tag} {ins.address:#010x}: {ins.mnemonic} {ins.op_str}  -> {target:#010x}")
        return found


    print("\n=== Context of the top literals ===")
    for value in TOP:
        print(f"\n--- Literal {value:#010x} ---")
        for k, off in enumerate(hits[value][:6]):
            lit_addr = FLASH_BASE + int(off) * 4
            refs = window_literal_refs(int(off))
            print(f"  [{k}] file offset {int(off)*4:#x} -> literal address {lit_addr:#010x}"
                  f"  | Refs: {len(refs)}")
            for r in refs[:3]:
                print("       " + r)
    print("\nDONE")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
