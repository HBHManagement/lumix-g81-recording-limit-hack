#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_build_cfw.py — Build a custom firmware (CFW) image for the Lumix DMC-G81.

This tool takes the OFFICIAL firmware image (downloaded by you from Panasonic)
and your own AES-128 key, applies the 4-byte patch that disables the
29:59 recording limit, re-encrypts the modified section, updates all
checksums, and writes a ready-to-flash `G80__V17.bin`.

Optionally it also patches the OSD display strings (firmware name branding).

The output file is NOT signed — it requires the RAM ECDSA bypass (see
docs/04-RAM-SIGNATURE-BYPASS.md) to be flashed via the SD update route.

Requirements:
  - Your own copy of the official firmware `G81__V16.bin` (76,730,368 bytes)
  - Your own AES-128 key (16 bytes / 32 hex chars), researched per the method
    in docs/REVERSE-ENGINEERING-G81.md
  - Python 3 standard library (no pip packages needed)

Usage:
  # Minimal CFW (just the limit removal, no branding):
  python3 tools/g81_build_cfw.py \\
      --firmware G81__V16.bin \\
      --key <YOUR_32_HEX_KEY> \\
      --output G80__V17.bin

  # CFW with custom display name (optional):
  python3 tools/g81_build_cfw.py \\
      --firmware G81__V16.bin \\
      --key <YOUR_32_HEX_KEY> \\
      --brand "MyCFW" \\
      --output G80__V17.bin

  # Also run the Unicorn emulator safety check (requires `pip install unicorn`):
  python3 tools/g81_build_cfw.py \\
      --firmware G81__V16.bin \\
      --key <YOUR_32_HEX_KEY> \\
      --output G80__V17.bin \\
      --verify

Safety:
  - The key is NEVER logged, saved, or printed.
  - The tool verifies the original program SHA-256 before patching.
  - With --verify, the full 24-section Unicorn emulation must pass before
    the output file is trusted.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import g81_codec  # noqa: E402

MOD_TBL_OFF = 0x2EC
MOD_ENTRY_SIZE = 0x5C

# The patch: disable is_eu_limit_active() at VA 0x800bf4a0
# program.bin file offset = VA - PROG_BASE = 0x800bf4a0 - 0x80020000 = 0x9f4a0
PROG_PATCH_OFF = 0x9F4A0
PROG_ORIG_BYTES = b"\x10\xb5\xff\xf7"
PROG_PATCH_BYTES = b"\x00\x20\x70\x47"  # movs r0, #0 ; bx lr

# OSD branding (optional, exact byte-length replacements, UTF-16LE)
# These are the default EU strings; your firmware may differ.
OSD_REPLACE_DEFAULT = [
    (0x4ED03A, "Geh.-Firmware", "HolmeBengtCFW"),
    (0x4ED42E, "Monitor-Info-Anzg.", "cfw.holmebengt.com"),
]


def parse_table_entry(blob: bytes, idx: int):
    off = MOD_TBL_OFF + idx * MOD_ENTRY_SIZE
    name_b, rel, size, _dest, _flags, f32, f16, _pad = struct.unpack(
        "<12s4I32s16s16s", blob[off : off + MOD_ENTRY_SIZE]
    )
    name = name_b.rstrip(b"\x00").decode("ascii", errors="replace")
    return name, 0x200 + rel, size, f32, f16[:16]


def build_cfw(fw_path: Path, key: bytes, output: Path, brand: str | None, do_verify: bool) -> int:
    t0 = time.time()
    orig_bin = fw_path.read_bytes()
    print(f"Loaded firmware: {fw_path.name} ({len(orig_bin):,} bytes)")

    # --- Decode program section ---
    name3, prog_c_off, prog_size, f32_prog, iv_prog = parse_table_entry(orig_bin, 3)
    assert name3 == "program", f"Section 3 is '{name3}', expected 'program'"
    print(f"Program section: offset=0x{prog_c_off:x}, size={prog_size:,} bytes")

    prog_enc = orig_bin[prog_c_off : prog_c_off + prog_size]
    print("Decrypting program (AES-128-CBC, 5 rounds)...")
    prog = g81_codec.cbc_decrypt(prog_enc, key, iv_prog, 5)

    # Verify against stored SHA-256
    assert hashlib.sha256(prog).digest() == f32_prog, (
        "SHA-256 mismatch: your key does not correctly decrypt the program section.\n"
        "Check that your key is correct and that this is the right firmware version."
    )
    print("  SHA-256 verified ✓")

    # --- Apply the 4-byte limit-removal patch ---
    assert PROG_PATCH_OFF % 16 == 0, "Patch offset must be 16-byte aligned"
    assert prog[PROG_PATCH_OFF : PROG_PATCH_OFF + 4] == PROG_ORIG_BYTES, (
        f"Unexpected bytes at patch offset 0x{PROG_PATCH_OFF:x}: "
        f"{prog[PROG_PATCH_OFF:PROG_PATCH_OFF+4].hex()}\n"
        "This firmware version may differ. The patch expects 10 b5 ff f7."
    )
    patched_prog = bytearray(prog)
    patched_prog[PROG_PATCH_OFF : PROG_PATCH_OFF + 4] = PROG_PATCH_BYTES
    patched_prog_b = bytes(patched_prog)
    print(f"  Patched 4 bytes at 0x{PROG_PATCH_OFF:x}: {PROG_ORIG_BYTES.hex()} → {PROG_PATCH_BYTES.hex()}")
    print(f"  Effect: is_eu_limit_active() now always returns 0 (no EU limit)")

    # --- Re-encrypt the modified tail ---
    print("Re-encrypting modified program tail (AES-128-CBC, 5 rounds)...")
    prev_cipher_iv = prog_enc[PROG_PATCH_OFF - 16 : PROG_PATCH_OFF]
    tail_enc = g81_codec.cbc_encrypt(patched_prog_b[PROG_PATCH_OFF:], key, prev_cipher_iv, 5)
    new_prog_enc = prog_enc[:PROG_PATCH_OFF] + tail_enc
    assert len(new_prog_enc) == prog_size

    # Boundary verify
    check = g81_codec.cbc_decrypt(
        new_prog_enc[PROG_PATCH_OFF - 32 : PROG_PATCH_OFF + 64],
        key,
        prog_enc[PROG_PATCH_OFF - 48 : PROG_PATCH_OFF - 32],
        5,
    )
    assert check == patched_prog_b[PROG_PATCH_OFF - 32 : PROG_PATCH_OFF + 64]
    print("  Re-encryption boundary verified ✓")

    # --- Assemble CFW container ---
    cfw = bytearray(orig_bin)

    # Version bump: 0x1c..0x1f and mirror 0x2bc..0x2bf → V1.61
    cfw[0x1C:0x20] = b"\x61\x01\x61\x01"
    cfw[0x2BC:0x2C0] = b"\x61\x01\x61\x01"

    # Clear signature area (unsigned)
    cfw[0x200] = 0x00
    cfw[0x220:0x260] = b"\x00" * 0x40

    # Write re-encrypted program
    cfw[prog_c_off : prog_c_off + prog_size] = new_prog_enc

    # Update program section SHA-256 in module table
    new_prog_sha = hashlib.sha256(patched_prog_b).digest()
    ent3_off = MOD_TBL_OFF + 3 * MOD_ENTRY_SIZE
    cfw[ent3_off + 28 : ent3_off + 60] = new_prog_sha

    # Optional: OSD branding
    if brand:
        print(f"Applying OSD branding: '{brand}'...")
        osd_reps = [
            (off, old.encode("utf-16le"), brand.encode("utf-16le")[: len(old.encode("utf-16le"))])
            for off, old, _ in OSD_REPLACE_DEFAULT
        ]
        # Decode, patch, re-encrypt osdover
        name15, osd_c_off, osd_size, f32_osd, iv_osd = parse_table_entry(orig_bin, 15)
        assert name15 == "osdover"
        osd_enc = orig_bin[osd_c_off : osd_c_off + osd_size]
        print("  Decrypting osdover (8 MiB)...")
        osd = g81_codec.cbc_decrypt(osd_enc, key, iv_osd, 5)
        assert hashlib.sha256(osd).digest() == f32_osd, "osdover SHA-256 mismatch"

        patched_osd = bytearray(osd)
        for off, old_b, new_b in osd_reps:
            if len(new_b) > len(old_b):
                new_b = new_b[: len(old_b)]
            assert len(new_b) == len(old_b), f"Length mismatch at 0x{off:x}"
            assert patched_osd[off : off + len(old_b)] == old_b, f"Mismatch at 0x{off:x}"
            patched_osd[off : off + len(new_b)] = new_b
            print(f"  Patched OSD @ 0x{off:x}: '{old}' → '{brand}'")

        reenc_from = 0x4ED030
        new_osd_enc = osd_enc[:reenc_from] + g81_codec.cbc_encrypt(
            bytes(patched_osd)[reenc_from:], key, osd_enc[reenc_from - 16 : reenc_from], 5
        )
        cfw[osd_c_off : osd_c_off + osd_size] = new_osd_enc
        cfw[MOD_TBL_OFF + 15 * MOD_ENTRY_SIZE + 28 : MOD_TBL_OFF + 15 * MOD_ENTRY_SIZE + 60] = (
            hashlib.sha256(bytes(patched_osd)).digest()
        )

    # Recompute outer CRC32
    crc32 = zlib.crc32(cfw[0x200 : 0x200 + 0x492CE00]) & 0xFFFFFFFF
    struct.pack_into("<I", cfw, 0x40, crc32)

    cfw_bytes = bytes(cfw)
    out_sha = hashlib.sha256(cfw_bytes).hexdigest()
    output.write_bytes(cfw_bytes)
    print(f"\nWritten: {output} ({len(cfw_bytes):,} bytes)")
    print(f"  CRC32 @0x40: 0x{crc32:08x}")
    print(f"  SHA-256:     {out_sha}")
    print(f"  SD filename: G80__V17.bin")

    # --- Optional: Unicorn emulator verification ---
    if do_verify:
        print("\n=== Unicorn Emulator Safety Verification ===")
        try:
            from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB  # noqa: F401
        except ImportError:
            print("  WARNING: 'unicorn' package not installed. Skipping emulator verification.")
            print("  Install with: pip install unicorn")
            print("  The CFW file was still written. Verify manually before flashing.")
            return 0

        import emu_g81_verify as emu  # noqa: E402

        print("Running full 24-section native verification (~140 s)...")
        res_stock = emu.run_pipeline_scenario(prog, cfw_bytes, ctx68=0, ctx6a=1, label="stock-gate-closed")
        assert res_stock["r0"] == 0x80000065, f"Expected 0x80000065 (unsigned rejected), got 0x{res_stock['r0']:08x}"
        assert 0x80181F62 in res_stock["checkpoints"]
        print("  Stock gate (no bypass): correctly rejected with 0x80000065 ✓")

        res_unlocked = emu.run_pipeline_scenario(prog, cfw_bytes, ctx68=1, ctx6a=1, label="bypassed-ctx68=1")
        assert res_unlocked["r0"] == 0, f"Expected r0=0 (success), got 0x{res_unlocked['r0']:08x}"
        assert res_unlocked["sec_iters"] == 24
        assert res_unlocked["progress_tail"][-1] == (3, 100, 100)

        dec_prog = res_unlocked["dec_prog"]
        diffs = [i for i in range(len(prog)) if dec_prog[i] != prog[i]]
        assert diffs == [PROG_PATCH_OFF + i for i in range(4)], f"Unexpected diffs: {diffs}"
        print(f"  Bypassed gate: full 24-section decrypt SUCCESS ✓")
        print(f"  Decrypted program differs by exactly {len(diffs)} bytes at 0x{diffs[0]:x} ✓")

        print(f"\n  CFW VERIFICATION PASSED in {time.time() - t0:.1f}s")
    else:
        print(f"\nDone in {time.time() - t0:.1f}s (skip --verify to skip emulator check)")

    return 0


def main():
    ap = argparse.ArgumentParser(
        description="Build a custom firmware (CFW) image to remove the 29:59 recording limit.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    ap.add_argument("--firmware", required=True, type=Path,
                    help="Path to the official firmware .bin (e.g. G81__V16.bin)")
    ap.add_argument("--key", required=True,
                    help="AES-128 key as 32 hex chars (your own, researched per the method in docs/)")
    ap.add_argument("--output", required=True, type=Path,
                    help="Output path for the CFW .bin (name it G80__V17.bin for the SD card)")
    ap.add_argument("--brand", default=None,
                    help="Optional: custom firmware name shown in the camera display (max 13 chars)")
    ap.add_argument("--verify", action="store_true",
                    help="Run the Unicorn emulator safety check (requires 'pip install unicorn')")
    args = ap.parse_args()

    key = bytes.fromhex(args.key)
    if len(key) != 16:
        print(f"ERROR: Key must be 16 bytes (32 hex chars), got {len(key)} bytes", file=sys.stderr)
        return 1

    return build_cfw(args.firmware, key, args.output, args.brand, args.verify)


if __name__ == "__main__":
    raise SystemExit(main())
