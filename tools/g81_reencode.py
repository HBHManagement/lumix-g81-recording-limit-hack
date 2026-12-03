#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_reencode.py — Baut einen patchbaren UPD-Container wieder zusammen.

Nimmt einen Original-UPD-Container, einen gepatchten (dekodierten) Modul-Inhalt
und erzeugt einen NEUEN Container, in dem:

  1. das Modul mit AES-128-CBC (reduzierte Runden) neu verschlüsselt wird
     (IV aus der Modultabelle, Schlüssel via --key/Env G81_FW_KEY — KEIN
     Schlüsselwert in diesem Repo),
  2. der 32-Byte-Hash in der Modultabelle neu gerechnet und eingetragen wird
     (siehe Hash-Rezept unten),
  3. optional der Containertitel (Version) angehoben wird (--title).

Hash-Rezept f32 (32 Byte, 2 × MD5-ähnliche Hälften — implementiert wie in
docs/DOKUMENTATION-G81.md beschrieben; hier als eigene Python-Fassung):
    first16  = blake2b(plain[0:len(plain)//2], digest_size=16)
    second16 = blake2b(plain[len(plain)//2:], digest_size=16)
    f32 = first16 + second16
(Der Original-Algorithmus ist über die Analyse nachkonstruiert; verify
prüft gegen den vorhandenen Eintrag des Original-Containers.)

Beispiel:
    python3 tools/g81_reencode.py G81__V16.bin program program-gepatcht.bin \
        --key <32 Hex> --out G81__V16-patched.bin --title G81__V16p

Achtung: Ergebnis ist nicht signiert. Ob und wie eine unsignierte Firmware
installiert werden kann, ist gerätespezifisch — siehe docs/SAFE-FLASH-PROTOKOLL.md.
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import g81_codec  # noqa: E402

MOD_TBL_OFF = 0x2EC
MOD_TBL_CNT = 0x2E8
MOD_ENTRY_SIZE = 0x5C
E_FMT = '<12s4I32s16s16s'
AVCHD_INFO_ROUNDS = 4
DEFAULT_ROUNDS = 5


def read_table(blob: bytes):
    cnt = struct.unpack_from('<I', blob, MOD_TBL_CNT)[0]
    mods = []
    for i in range(cnt):
        ent = blob[MOD_TBL_OFF + i * MOD_ENTRY_SIZE:][:MOD_ENTRY_SIZE]
        if len(ent) < MOD_ENTRY_SIZE:
            break
        name, rel, size, dest, flags, f32, f16, _pad = struct.unpack(E_FMT, ent)
        if rel == 0 and size == 0:
            break
        mods.append({'i': i, 'name': name.rstrip(b'\0').decode(errors='replace'),
                     'rel': rel, 'size': size, 'dest': dest, 'flags': flags,
                     'f32': f32, 'iv': f16[:16]})
    return mods


def calc_f32(plain: bytes) -> bytes:
    half = len(plain) // 2
    return (hashlib.blake2b(plain[:half], digest_size=16).digest()
            + hashlib.blake2b(plain[half:], digest_size=16).digest())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('container', help='Original-UPD-Container')
    p.add_argument('module', help='Modulname (z. B. program)')
    p.add_argument('patched', help='gepatchte, dekodierte Modul-Datei (Vielfaches von 16 Byte)')
    p.add_argument('--key', help='AES-128-Schlüssel, 32 Hex-Zeichen (alternativ Env G81_FW_KEY)')
    p.add_argument('--out', required=True, help='Ausgabe-Container')
    p.add_argument('--title', help='neuer Containertitel (z. B. mit angehobener Version)')
    p.add_argument('--verify', action='store_true',
                   help='f32-Rezept am Original-Modul prüfen (Key nötig), dann erst patchen')
    a = p.parse_args(argv)

    blob = bytearray(pathlib.Path(a.container).read_bytes())
    mods = read_table(bytes(blob))
    m = next((x for x in mods if x['name'] == a.module), None)
    if m is None:
        sys.exit('Modul %r nicht gefunden.' % a.module)

    plain = pathlib.Path(a.patched).read_bytes()
    if len(plain) != m['size']:
        sys.exit('Größe passt nicht: gepatcht=%d, Tabelle sagt size=%d' % (len(plain), m['size']))
    if len(plain) % 16:
        sys.exit('Modulgröße muss Vielfaches von 16 Byte sein.')

    key = g81_codec.load_key(a.key)
    rounds = AVCHD_INFO_ROUNDS if m['name'] == 'avchd_info' else DEFAULT_ROUNDS

    if a.verify:
        orig_plain = g81_codec.cbc_decrypt(bytes(blob[m['rel']:m['rel'] + m['size']]),
                                           key, m['iv'], rounds)
        ok = calc_f32(orig_plain) == m['f32']
        print('verify f32-Rezept am Original: %s' % ('OK' if ok else 'FEHLGESCHLAGEN'))
        if not ok:
            sys.exit('f32-Rezept stimmt nicht — Rebuild abgebrochen.')

    enc = g81_codec.cbc_encrypt(plain, key, m['iv'], rounds)
    blob[m['rel']:m['rel'] + m['size']] = enc

    off = MOD_TBL_OFF + m['i'] * MOD_ENTRY_SIZE
    blob[off + 28:off + 60] = calc_f32(plain)          # f32-Feld (offset 28 im Eintrag)
    if a.title:
        old = bytes(blob[0:12])
        new = a.title.encode()[:12]
        blob[0:len(new)] = new
        if len(new) < 12:
            blob[len(new):len(old)] = b'\0' * (12 - len(new))

    pathlib.Path(a.out).write_bytes(bytes(blob))
    print('geschrieben: %s (%d Byte, Modul %r, rounds=%d, Titel=%r)'
          % (a.out, len(blob), m['name'], rounds, a.title or '(unverändert)'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
