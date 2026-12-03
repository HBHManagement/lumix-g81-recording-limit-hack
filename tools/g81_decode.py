#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_decode.py — Dekodiert verschlüsselte Module aus einem Lumix-UPD-Container.

Liest die Modultabelle eines UPD/Firmware-Containers (Layout: siehe
tools/lumix_upd.py), findet das gewünschte Modul und dekodiert seine
AES-128-CBC-verschlüsselte Sektion mit dem in der Tabelle abgelegten
IV („f16"-Feld). Der Schlüssel wird NICHT mitgeliefert:

    python3 tools/g81_decode.py G81__V16.bin --key <32 Hex> --module program --out program.bin
    python3 tools/g81_decode.py G81__V16.bin --key <32 Hex> --list

Rundenzahl: Standard 5 (avchd_info: 4). Siehe tools/g81_codec.py.

Achtung: Der Container ist urheberrechtlich Panasonic. Dekodierte
Firmware nur lokal analysieren, nicht weitergeben.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import g81_codec  # noqa: E402

MOD_TBL_OFF = 0x2EC
MOD_TBL_CNT = 0x2E8
MOD_ENTRY_SIZE = 0x5C
E_FMT = '<12s4I32s16s16s'  # name, rel, size, dest, flags, f32(SHA32), f16(IV), pad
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
        mods.append({
            'name': name.rstrip(b'\0').decode(errors='replace'),
            'rel': rel, 'size': size, 'dest': dest, 'flags': flags,
            'sha32': f32.hex(), 'iv': f16[:16].hex(),
        })
    return mods


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('container', help='UPD-Container-Datei (z. B. G81__V16.bin)')
    p.add_argument('--key', help='AES-128-Schlüssel, 32 Hex-Zeichen (alternativ Env G81_FW_KEY)')
    p.add_argument('--module', help='Modulname (z. B. program); ohne --module wird nur gelistet')
    p.add_argument('--list', action='store_true', help='nur Modultabelle zeigen')
    p.add_argument('--out', help='Ausgabedatei für das dekodierte Modul')
    p.add_argument('--meta', help='JSON-Ausgabe der Modul-Metadaten')
    a = p.parse_args(argv)

    blob = pathlib.Path(a.container).read_bytes()
    mods = read_table(blob)
    if a.list or not a.module:
        for m in mods:
            print('%-12s rel=0x%08x size=%9d dest=0x%08x iv=%s' %
                  (m['name'], m['rel'], m['size'], m['dest'], m['iv']))
        print('%d Module' % len(mods))
        return 0

    m = next((x for x in mods if x['name'] == a.module), None)
    if m is None:
        sys.exit('Modul %r nicht in der Tabelle gefunden.' % a.module)

    raw = blob[m['rel']:m['rel'] + m['size']]
    rounds = AVCHD_INFO_ROUNDS if m['name'] == 'avchd_info' else DEFAULT_ROUNDS
    key = g81_codec.load_key(a.key)
    plain = g81_codec.cbc_decrypt(raw, key, bytes.fromhex(m['iv']), rounds)

    if a.meta:
        pathlib.Path(a.meta).write_text(json.dumps(m, indent=2))
    if a.out:
        pathlib.Path(a.out).write_bytes(plain)
        print('%s: %d Byte dekodiert (rounds=%d) -> %s' % (m['name'], len(plain), rounds, a.out))
    else:
        sys.stdout.buffer.write(plain)
    return 0


if __name__ == '__main__':
    sys.exit(main())
