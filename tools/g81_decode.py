#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_decode.py — Decodes encrypted modules from a Lumix UPD container.

Reads the module table of a UPD firmware container (layout: see
tools/lumix_upd.py), finds the requested module and decodes its
AES-128-CBC-encrypted section using the IV stored in the table
(the "f16" field). The key is NOT provided:

    python3 tools/g81_decode.py G81__V16.bin --key <32 Hex> --module program --out program.bin
    python3 tools/g81_decode.py G81__V16.bin --key <32 Hex> --list

Round count: default 5 (avchd_info: 4). See tools/g81_codec.py.

The decoder verifies the plaintext SHA-256 against the selected table entry
before publishing output. This checks consistency within the input image.

Use --out together with --meta for paired file output. Without --out,
the decoded bytes go to stdout as a stream. File publication coordinates
through advisory locks taken by cooperating tools. Use separate paths for
other writers. Recovery uses same-filesystem hard links to existing outputs.
Exit status 3 means the files were written, but a requested path could not
be confirmed after publication. Check both paths before using the output.

Caution: the container is copyrighted by Panasonic. Analyze decoded
firmware locally only; do not redistribute.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import g81_codec  # noqa: E402
from local_outputs import PublicationUnverifiedError, publish_outputs, validate_destinations  # noqa: E402
from new_outputs import print_diagnostic, write_binary_stdout  # noqa: E402
from lumix_upd import (  # noqa: E402
    CRC_START, read_g81_input, select_named_module, validate_encrypted_module, validate_g81_image,
)

AVCHD_INFO_ROUNDS = 4
DEFAULT_ROUNDS = 5


def decode_module(blob, module, key):
    start, size = module["offset"], module["size"]
    validate_encrypted_module(module)

    rounds = AVCHD_INFO_ROUNDS if module["name"] == "avchd_info" else DEFAULT_ROUNDS
    plain = g81_codec.cbc_decrypt(
        blob[start:start + size], key, bytes.fromhex(module["param"]), rounds
    )
    if len(plain) != size or hashlib.sha256(plain).hexdigest() != module["digest"]:
        raise ValueError(f"SHA-256 mismatch for {module['name']!r}. Check the key and input.")
    return plain, rounds


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('container', help='UPD container file (e.g. G81__V16.bin)')
    p.add_argument('--key', help='AES-128 key, 32 hex chars (alternatively env G81_FW_KEY)')
    p.add_argument('--module', help='module name (e.g. program); without --module only lists the table')
    p.add_argument('--list', action='store_true', help='only show the module table')
    p.add_argument('--out', help='output file for the decoded module')
    p.add_argument('--meta', help='JSON output of the module metadata (requires --out)')
    a = p.parse_args(argv)
    if a.meta is not None and not a.out:
        p.error("--meta requires --out. Omit --meta to stream decoded bytes to stdout.")

    try:
        return run(a)
    except KeyboardInterrupt:
        print("Decoding interrupted.", file=sys.stderr)
        return 130
    except PublicationUnverifiedError as exc:
        print_diagnostic(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_status
    except (ValueError, OSError) as exc:
        print_diagnostic(f"ERROR: {exc}", file=sys.stderr)
        return 1


def run(args):
    source = pathlib.Path(args.container)
    listing = args.list or not args.module
    out = pathlib.Path(args.out) if not listing and args.out else None
    meta = pathlib.Path(args.meta) if out is not None and args.meta else None
    expected_parents = validate_destinations(source, *(path for path in (out, meta) if path is not None))
    blob, source_identity = read_g81_input(source)
    modules = [module for module in validate_g81_image(blob) if module["size"]]
    if listing:
        for module in modules:
            print("%-12s rel=0x%08x size=%9d dest=0x%08x iv=%s" % (
                module["name"], module["offset"] - CRC_START, module["size"],
                module["load_addr"], module["param"],
            ))
        print(f"{len(modules)} modules")
        return 0

    module = select_named_module(modules, args.module)
    plain, rounds = decode_module(blob, module, g81_codec.load_key(args.key))

    outputs = {}
    if out is not None:
        outputs[out] = plain
    else:
        write_binary_stdout(plain, discard_on_error=__name__ == "__main__")
    if meta is not None:
        info = {
            "name": module["name"], "rel": module["offset"] - CRC_START,
            "size": module["size"], "dest": module["load_addr"], "flags": module["flags"],
            "sha32": module["digest"], "iv": module["param"],
        }
        outputs[meta] = json.dumps(info, indent=2).encode("utf-8")
    if outputs:
        publish_outputs(outputs, source_identity=source_identity, expected_parents=expected_parents)
    if out is not None:
        print_diagnostic(f"{module['name']}: {len(plain)} verified bytes (rounds={rounds}) -> {out}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
