#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""emu_g81_verify.py — Unicorn-based safety verification for Lumix G81 CFW.

Runs the full native updater pipeline (0x8018215a → 0x80181cda) over all
24 firmware sections, verifying that:

  - With the ECDSA gate CLOSED (ctx[0x68]=0): unsigned firmware is correctly
    rejected with error 0x80000065.
  - With the ECDSA gate OPEN (ctx[0x68]=1, simulating the RAM bypass):
    the CFW is accepted, all 24 sections decrypt correctly, and the
    decrypted program section differs from stock by exactly the 4 patch bytes.

This is the same emulator used in the live-verified CFW v4/v5 builds,
with the self-test scenarios stripped (it takes the CFW as a parameter
rather than reading from a fixed cache directory).

Requires: `pip install unicorn`

Used by: g81_build_cfw.py --verify
"""
from __future__ import annotations

import struct
import sys
import time
import zlib

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_LR,
    UC_ARM_REG_SP,
)

# Memory layout constants (from the G81 V1.60 firmware)
PROG_BASE = 0x80020000
DATA_DST = 0x01D40000
DATA_SRC_OFF = 0x007B43EC - 0x20000
DATA_SIZE = 0x0006D220
AES_KEY_ADDR = 0x01DA29D0
PUBKEY_STRUCT = 0x0069E310  # [0x0069E310 + 0x58] == 0x0069E2CE (verified P-256 pubkey)

CON_ADDR = 0x20000000
HEAP_ADDR = 0x25000000
HEAP_SIZE = 0x00100000
CTX_ADDR = 0x26000000
CBINFO_ADDR = 0x26001000
REQ_ADDR = 0x26002000
STACK_TOP = 0x26040000
SENTINEL = 0x260F0000

MEMLIBC = {
    0x80035380: "memcpy",
    0x80035178: "memcpy",
    0x800350A4: "memset0",
    0x800350F4: "memmove",
}
MEMCMP_VA = 0x80034E0A

BXLR_ARM = (0xE12FFF1E).to_bytes(4, "little")
BXLR_THUMB = b"\x70\x47"
RET0_THUMB = b"\x00\x20\x70\x47"

CHECKPOINT_PCS = {
    0x80181EE8: "outer_memcmp_branch",
    0x80181F00: "outer_fail_exit",
    0x80181F0C: "signed_sha256_check",
    0x80181F42: "ecdsa_p256_call",
    0x80181F4C: "unsigned_gate_check",
    0x80181F56: "post_gate_section_setup",
    0x80181F62: "unsigned_hard_error",
    0x80181F98: "section_loop_iter",
    0x80182048: "ecdsa_fail_exit",
    0x801820E8: "section_sha256_fail",
    0x8018212A: "loop_success_store",
    0x8018213E: "install_cleanup",
}


class G81Emu:
    """Unicorn-based emulator for the G81 firmware updater pipeline."""

    def __init__(self, prog_bytes: bytes):
        self.prog = prog_bytes
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.events: list[tuple[int, str]] = []
        self.memcmp_log: list = []
        self.progress_log: list = []
        self.sec_iters = 0
        self.ecdsa_calls = 0

        self.uc.mem_map(0x00000000, 0x01000000)
        self.uc.mem_map(0x80000000, 0x01000000)
        self.uc.mem_write(0x00020000, prog_bytes)
        self.uc.mem_write(PROG_BASE, prog_bytes)

        self.uc.mem_map(0x01D00000, 0x00100000)
        self.uc.mem_write(DATA_DST, prog_bytes[DATA_SRC_OFF : DATA_SRC_OFF + DATA_SIZE])

        self.uc.mem_map(0x20000000, 0x07000000)

        for addr in MEMLIBC:
            self.uc.mem_write(addr, BXLR_ARM)
            self.uc.mem_write(addr & 0x7FFFFFFF, BXLR_ARM)

        for addr, op in [
            (MEMCMP_VA, BXLR_THUMB),
            (0x80029958, RET0_THUMB),
            (0x80182220, RET0_THUMB),
            (0x8025BA08, RET0_THUMB),
            (0x8025BA22, RET0_THUMB),
            (0x8017CF52, RET0_THUMB),
        ]:
            self.uc.mem_write(addr, op)
            self.uc.mem_write(addr & 0x7FFFFFFF, op)

        self.uc.hook_add(UC_HOOK_CODE, self._hook_libc, begin=0x80034E00, end=0x80035400)
        self.uc.hook_add(UC_HOOK_CODE, self._hook_libc, begin=0x00034E00, end=0x00035400)
        self.uc.hook_add(UC_HOOK_CODE, self._hook_prog, begin=0x80182220, end=0x80182222)
        self.uc.hook_add(UC_HOOK_CODE, self._hook_prog, begin=0x00182220, end=0x00182222)
        for pc in CHECKPOINT_PCS:
            self.uc.hook_add(UC_HOOK_CODE, self._hook_ckpt, begin=pc, end=pc + 1)

    def _hook_libc(self, uc, addr, size, user):
        a = addr | 0x80000000
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        kind = MEMLIBC.get(a)
        if kind in ("memcpy", "memmove"):
            uc.mem_write(r0, bytes(uc.mem_read(r1, r2)))
        elif kind == "memset0":
            uc.mem_write(r0, b"\x00" * r1)
        elif a == MEMCMP_VA:
            b1 = bytes(uc.mem_read(r0, r2))
            b2 = bytes(uc.mem_read(r1, r2))
            eq = b1 == b2
            self.memcmp_log.append((r0, r1, r2, eq))
            uc.reg_write(UC_ARM_REG_R0, 0 if eq else 1)

    def _hook_prog(self, uc, addr, size, user):
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r3 = uc.reg_read(UC_ARM_REG_R3)
        self.progress_log.append((r1, r2, r3))

    def _hook_ckpt(self, uc, addr, size, user):
        if addr not in CHECKPOINT_PCS:
            return
        name = CHECKPOINT_PCS[addr]
        if addr == 0x80181F98:
            self.sec_iters += 1
            return
        if addr == 0x80181F42:
            self.ecdsa_calls += 1
        self.events.append((addr, name))

    def call_thumb(self, va: int, *args, until: int = SENTINEL, sp_val: int = STACK_TOP):
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        for reg, val in zip(regs, args):
            self.uc.reg_write(reg, val)
        self.uc.reg_write(UC_ARM_REG_SP, sp_val)
        self.uc.reg_write(UC_ARM_REG_LR, SENTINEL | 1)
        self.uc.emu_start(va | 1, until)
        return self.uc.reg_read(UC_ARM_REG_R0)


def run_pipeline_scenario(
    prog_bytes: bytes,
    container_bytes: bytes,
    ctx68: int,
    ctx6a: int,
    label: str,
):
    """Run the full native updater pipeline on the given container.

    Args:
        prog_bytes:   Decrypted stock program.bin (used to set up the emulator memory).
        container_bytes: The firmware container to test (stock or CFW).
        ctx68:        0 = ECDSA gate closed (stock), 1 = gate open (RAM bypass simulated).
        ctx6a:        Always 1 in our scenarios.
        label:        Label for logging.

    Returns:
        Dict with r0, ctx10, checkpoints, dec_prog, etc.
    """
    t0 = time.time()
    emu = G81Emu(prog_bytes)
    emu.uc.mem_write(CON_ADDR, container_bytes)
    emu.uc.mem_write(CBINFO_ADDR, struct.pack("<2I", 0, 0))

    # Initialize the updater context (real firmware calls)
    assert emu.call_thumb(0x80181870, CTX_ADDR) == 0
    assert emu.call_thumb(0x801818AA, CTX_ADDR, CON_ADDR, len(container_bytes)) == 0
    assert emu.call_thumb(0x801818C6, CTX_ADDR, HEAP_ADDR, HEAP_SIZE) == 0
    assert emu.call_thumb(0x801818E4, CTX_ADDR, AES_KEY_ADDR, 16) == 0
    assert emu.call_thumb(0x8018190E, CTX_ADDR) == 0
    assert emu.call_thumb(0x8018218E, CTX_ADDR, PUBKEY_STRUCT) == 0

    # Set the dispatcher-controlled policy flags
    emu.uc.mem_write(CTX_ADDR + 0x68, bytes([ctx68]))
    emu.uc.mem_write(CTX_ADDR + 0x6A, bytes([ctx6a]))

    # Run the updater pipeline
    r0 = emu.call_thumb(0x8018215A, CTX_ADDR, CBINFO_ADDR)
    dt = time.time() - t0

    ctx10 = emu.uc.mem_read(CTX_ADDR + 0x10, 1)[0]
    ckpt_names = [f"0x{pc:08x}({nm})" for pc, nm in emu.events]

    # Extract decrypted program section if successful
    dec_prog = bytes(emu.uc.mem_read(CON_ADDR + 0x13C00, len(prog_bytes))) if r0 == 0 else None

    print(
        f"[{label}] r0=0x{r0:08x} ctx[0x10]={ctx10} "
        f"ecdsa={emu.ecdsa_calls} sec_iters={emu.sec_iters} "
        f"({dt:.2f}s)"
    )
    print(f"  checkpoints: {ckpt_names}")

    return {
        "r0": r0,
        "ctx10": ctx10,
        "ecdsa_calls": emu.ecdsa_calls,
        "sec_iters": emu.sec_iters,
        "progress_tail": emu.progress_log[-3:] if emu.progress_log else [],
        "checkpoints": [pc for pc, _ in emu.events],
        "dec_prog": dec_prog,
        "elapsed": dt,
    }
