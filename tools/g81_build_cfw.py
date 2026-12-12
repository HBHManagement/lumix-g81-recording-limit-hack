#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""g81_build_cfw.py — [REDACTED FOR LEGAL REASONS]

Original role in private research:
  Automated end-to-end custom firmware (CFW) builder that took an official
  G81__V16.bin image and a user-supplied AES key, applied the 4-byte
  is_eu_limit_active() patch, re-encrypted the modified module, cleared the
  signature area, bumped the version header, and recomputed the outer CRC32.

Why this file is [REDACTED]:
  Executable circumvention scripts and tooling that build modified/unsigned
  firmware packages or bypass cryptographic firmware signature verification
  (ECDSA) have been intentionally removed from this public repository for
  legal reasons.

  Nothing was silently deleted — this stub remains here for transparency so
  readers can see where this component originally sat in the research pipeline.
  Because this and related components are omitted, the persistent CFW workflow
  in this repository is NOT functional out of the box.

For the live-verified proof on my own EU Lumix G81, see:
  https://www.reddit.com/r/Lumix/s/kJX7B9DaPS

For the non-destructive, zero-flash volatile RAM alternative (no signature
bypass, reverts on power-off), see:
  docs/VOLATILE-RAM-UNLOCK.md
"""
from __future__ import annotations

import sys


def main() -> int:
    print(
        "[g81_build_cfw.py] REDACTED FOR LEGAL REASONS.\n"
        "This circumvention/CFW tool has been intentionally removed from the public repository.\n"
        "As a result, the persistent CFW workflow is currently not functional out of the box.\n"
        "See README.md for details and docs/VOLATILE-RAM-UNLOCK.md for the non-destructive RAM path.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
