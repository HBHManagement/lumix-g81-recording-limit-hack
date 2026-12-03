#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_codec.py — AES-128-CBC-Codec mit reduzierter Rundenzahl für Lumix-UPD-Module.

Eigene, vollständig in Python implementierte Variante des von Panasonic in
UPD-Firmware-Modulen verwendeten Verschlüsselungsverfahrens:

  - AES-128 (128-Bit-Key), aber mit REDUZIERTER Rundenzahl:
      rounds = 5  für die meisten Module (Standard),
      rounds = 4  für avchd_info,
      rounds = 10 wäre klassisches AES-128.
  - Modus: CBC, 16-Byte-Blöcke. Der IV (hier „f16" genannt) ist pro Modul
    in der Modultabelle des UPD-Containers gespeichert (Feld bei Eintrag+44,
    die ersten 16 Byte).
  - Der Schlüssel ist EINUNDVIERZIG Bytes lang und wird NICHT mitgeliefert.
    Er muss als hexadezimaler String übergeben werden:
      --key <32 Hex-Zeichen>   oder   Umgebungsvariable G81_FW_KEY

Dieses Repo enthält bewusst KEINE konkreten Schlüsselwerte. Wie ein Key
selbst recherchiert/rekonstruiert werden kann (Key-Schedule-Suche im
Klartext-Schatten eines RAM-Dumps), ist in docs/DOKUMENTATION-G81.md
beschrieben — die Methode ist öffentlich, der eigene Schlüssel gehört
zum eigenen Gerät bzw. zur eigenen Recherche.

Nur Standardbibliothek. Ohne --key/--iv erfolgt keine Kryptografie.
"""
from __future__ import annotations

import argparse
import os
import sys

SBOX = [
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
]
INV_SBOX = [0] * 256
for _i, _v in enumerate(SBOX):
    INV_SBOX[_v] = _i
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36]


def expand_key(key: bytes, rounds: int) -> list[list[int]]:
    """Standard-AES-128-Key-Schedule; bei reduzierten Runden werden nur die
    ersten `rounds` Rundenschlüssel verwendet (exakt das Panasonic-Verhalten)."""
    assert len(key) == 16 and rounds in (4, 5, 10)
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 4 * (rounds + 1)):
        t = list(words[i - 1])
        if i % 4 == 0:
            t = t[1:] + t[:1]                      # RotWord
            t = [SBOX[b] for b in t]               # SubWord
            t[0] ^= RCON[i // 4 - 1]
        words.append([a ^ b for a, b in zip(words[i - 4], t)])
    return [sum(words[4 * r:4 * r + 4], []) for r in range(rounds + 1)]


def _mix_single(b: list[int]) -> list[int]:
    """MixColumns auf alle 4 Spalten (s spaltenweise: s[c*4+r])."""
    def x2(x): return ((x << 1) ^ 0x1b) & 0xFF if x & 0x80 else x << 1
    out = [0] * 16
    for c in range(4):
        b0, b1, b2, b3 = b[c * 4:c * 4 + 4]
        out[c * 4 + 0] = x2(b0) ^ (x2(b1) ^ b1) ^ b2 ^ b3
        out[c * 4 + 1] = b0 ^ x2(b1) ^ (x2(b2) ^ b2) ^ b3
        out[c * 4 + 2] = b0 ^ b1 ^ x2(b2) ^ (x2(b3) ^ b3)
        out[c * 4 + 3] = (x2(b0) ^ b0) ^ b1 ^ b2 ^ x2(b3)
    return out


def _shift_rows(s: list[int]) -> list[int]:
    # s ist spaltenweise: s[c*4+r]
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[c * 4 + r] = s[((c + r) % 4) * 4 + r]
    return out


def _inv_shift_rows(s: list[int]) -> list[int]:
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[((c + r) % 4) * 4 + r] = s[c * 4 + r]
    return out


def _add_round_key(s, rk):
    return [a ^ b for a, b in zip(s, rk)]


def encrypt_block(block: bytes, schedule, rounds: int) -> bytes:
    s = _add_round_key(list(block), schedule[0])
    for r in range(1, rounds):
        s = [SBOX[b] for b in s]
        s = _shift_rows(s)
        s = _mix_single(s)
        s = _add_round_key(s, schedule[r])
    s = [SBOX[b] for b in s]          # letzte Runde ohne MixColumns
    s = _shift_rows(s)
    s = _add_round_key(s, schedule[rounds])
    return bytes(s)


def _inv_mix_columns(s: list[int]) -> list[int]:
    def x2(x): return ((x << 1) ^ 0x1b) & 0xFF if x & 0x80 else x << 1
    def x4(x): return x2(x2(x))
    def x8(x): return x2(x4(x))
    def x9(x): return x8(x) ^ x
    def xb(x): return x8(x) ^ x2(x) ^ x
    def xd(x): return x8(x) ^ x4(x) ^ x
    def xe(x): return x8(x) ^ x4(x) ^ x2(x)
    out = [0] * 16
    for c in range(4):
        b0, b1, b2, b3 = s[c * 4:c * 4 + 4]
        out[c * 4 + 0] = xe(b0) ^ xb(b1) ^ xd(b2) ^ x9(b3)
        out[c * 4 + 1] = x9(b0) ^ xe(b1) ^ xb(b2) ^ xd(b3)
        out[c * 4 + 2] = xd(b0) ^ x9(b1) ^ xe(b2) ^ xb(b3)
        out[c * 4 + 3] = xb(b0) ^ xd(b1) ^ x9(b2) ^ xe(b3)
    return out


def decrypt_block(block: bytes, schedule, rounds: int) -> bytes:
    s = _add_round_key(list(block), schedule[rounds])
    for r in range(rounds - 1, 0, -1):
        s = _inv_shift_rows(s)
        s = [INV_SBOX[b] for b in s]
        s = _add_round_key(s, schedule[r])
        s = _inv_mix_columns(s)
    s = _inv_shift_rows(s)
    s = [INV_SBOX[b] for b in s]
    s = _add_round_key(s, schedule[0])
    return bytes(s)


def cbc_encrypt(data: bytes, key: bytes, iv: bytes, rounds: int) -> bytes:
    assert len(data) % 16 == 0 and len(iv) == 16
    schedule = expand_key(key, rounds)
    prev, out = iv, bytearray()
    for off in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[off:off + 16], prev))
        prev = encrypt_block(blk, schedule, rounds)
        out += prev
    return bytes(out)


def cbc_decrypt(data: bytes, key: bytes, iv: bytes, rounds: int) -> bytes:
    assert len(data) % 16 == 0 and len(iv) == 16
    schedule = expand_key(key, rounds)
    prev, out = iv, bytearray()
    for off in range(0, len(data), 16):
        blk = data[off:off + 16]
        out += bytes(a ^ b for a, b in zip(decrypt_block(blk, schedule, rounds), prev))
        prev = blk
    return bytes(out)


def load_key(cli_key: str | None) -> bytes:
    """Key aus --key oder Umgebungsvariable G81_FW_KEY. Kein Default-Wert!"""
    hexstr = cli_key or os.environ.get('G81_FW_KEY')
    if not hexstr:
        raise SystemExit('Kein Schlüssel: --key <32 Hex-Zeichen> oder Umgebungsvariable G81_FW_KEY.\n'
                         'Dieses Repo liefert bewusst KEINE Schlüsselwerte mit.')
    hexstr = hexstr.strip().lower()
    if len(hexstr) != 32 or any(c not in '0123456789abcdef' for c in hexstr):
        raise SystemExit('Schlüssel muss genau 32 Hex-Zeichen (16 Byte) sein.')
    return bytes.fromhex(hexstr)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mode', choices=['e', 'd'], help='e = encrypt, d = decrypt')
    p.add_argument('iv', help='IV als 32 Hex-Zeichen (z. B. f16-Feld aus der Modultabelle)')
    p.add_argument('rounds', type=int, choices=[4, 5, 10])
    p.add_argument('--key', help='AES-128-Schlüssel (32 Hex-Zeichen); alternativ Env G81_FW_KEY')
    p.add_argument('infile', nargs='?')
    p.add_argument('outfile', nargs='?')
    a = p.parse_args(argv)
    key = load_key(a.key)
    iv = bytes.fromhex(a.iv.strip().lower())
    if len(iv) != 16:
        raise SystemExit('IV muss 32 Hex-Zeichen sein.')
    raw = open(a.infile, 'rb').read() if a.infile else sys.stdin.buffer.read()
    if len(raw) % 16:
        raise SystemExit('Eingabe muss ein Vielfaches von 16 Byte sein.')
    out = cbc_encrypt(raw, key, iv, a.rounds) if a.mode == 'e' else cbc_decrypt(raw, key, iv, a.rounds)
    if a.outfile:
        open(a.outfile, 'wb').write(out)
    else:
        sys.stdout.buffer.write(out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
