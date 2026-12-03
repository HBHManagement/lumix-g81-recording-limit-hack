#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_reencode.py — Reassembles a patchable UPD container.

Takes an original UPD container, a patched (decoded) module content
and produces a NEW container in which:

  1. the module is re-encrypted with AES-128-CBC (reduced rounds)
     (IV from the module table, key via --key/env G81_FW_KEY — NO
     key value in this repo),
  2. the 32-byte hash in the module table is recomputed and entered
     (see the hash recipe below),
  3. optionally the container title (version) is raised (--title).

Hash recipe f32 (32 bytes, 2 × MD5-like halves — implemented as described
in docs/REVERSE-ENGINEERING-G81.md; here as an original Python version):
    first16  = blake2b(plain[0:len(plain)//2], digest_size=16)
    second16 = blake2b(plain[len(plain)//2:], digest_size=16)
    f32 = first16 + second16
(The original algorithm was reverse-engineered from analysis; verify
checks against the existing entry of the original container.)

Beispiel:
    python3 tools/g81_reencode.py G81__V16.bin program program-patched.bin \
        --key <32 hex> --out G81__V16-patched.bin --title G81__V16p

Caution: the result is not signed. Whether and how unsigned firmware can be
installed is device-specific — see docs/SAFE-FLASH-PROTOCOL.md.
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
    p.add_argument('container', help='original UPD container')
    p.add_argument('module', help='module name (e.g. program)')
    p.add_argument('patched', help='patched, decoded module file (multiple of 16 bytes)')
    p.add_argument('--key', help='AES-128 key, 32 hex chars (alternatively env G81_FW_KEY)')
    p.add_argument('--out', required=True, help='output container')
    p.add_argument('--title', help='new container title (e.g. with raised version)')
    p.add_argument('--verify', action='store_true',
                   help='verify the f32 recipe on the original module (key required) before patching')
    a = p.parse_args(argv)

    blob = bytearray(pathlib.Path(a.container).read_bytes())
    mods = read_table(bytes(blob))
    m = next((x for x in mods if x['name'] == a.module), None)
    if m is None:
        sys.exit('Module %r not found.' % a.module)

    plain = pathlib.Path(a.patched).read_bytes()
    if len(plain) != m['size']:
        sys.exit('Size mismatch: patched=%d, table says size=%d' % (len(plain), m['size']))
    if len(plain) % 16:
        sys.exit('Module size must be a multiple of 16 bytes.')

    key = g81_codec.load_key(a.key)
    rounds = AVCHD_INFO_ROUNDS if m['name'] == 'avchd_info' else DEFAULT_ROUNDS

    if a.verify:
        orig_plain = g81_codec.cbc_decrypt(bytes(blob[m['rel']:m['rel'] + m['size']]),
                                           key, m['iv'], rounds)
        ok = calc_f32(orig_plain) == m['f32']
        print('verify f32 recipe on original: %s' % ('OK' if ok else 'FAILED'))
        if not ok:
            sys.exit('f32 recipe mismatch — rebuild aborted.')

    enc = g81_codec.cbc_encrypt(plain, key, m['iv'], rounds)
    blob[m['rel']:m['rel'] + m['size']] = enc

    off = MOD_TBL_OFF + m['i'] * MOD_ENTRY_SIZE
    blob[off + 28:off + 60] = calc_f32(plain)          # f32 field (offset 28 in the entry)
    if a.title:
        old = bytes(blob[0:12])
        new = a.title.encode()[:12]
        blob[0:len(new)] = new
        if len(new) < 12:
            blob[len(new):len(old)] = b'\0' * (12 - len(new))

    pathlib.Path(a.out).write_bytes(bytes(blob))
    print('written: %s (%d bytes, module %r, rounds=%d, title=%r)'
          % (a.out, len(blob), m['name'], rounds, a.title or '(unchanged)'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
