#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""
lumix_upd.py - inspect Panasonic Lumix "UPD" firmware update packages.

Tested on the publicly distributed update files of DMC-FT5 / TS5 (V1.1, V1.4)
and DMC-TZ40 / TZ41 (V1.3).  This tool only PARSES and COMPARES packages.
It does not decrypt anything (the key is not known) and it cannot build or
re-sign packages.

Sub-commands
  info      FILE            header, CRC32 check, module table
  compare   A B             per-module comparison of two packages
  extract   FILE OUTDIR     dump every module exactly as stored (still encrypted)
  romtxt2bin FILE.TXT OUT   convert a service-mode ROM BACKUP text dump to binary

Only the Python standard library is needed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import zlib

MAGIC = b"UPD\x00"
HDR1_OFF = 0x000          # first header
HDR2_OFF = 0x2A0          # second header (contains data start/length/count)
TABLE_OFF = 0x2EC         # module table starts right after the second header
ENTRY_SIZE = 92
MODULE_HEAD = 0x200       # first 0x200 bytes of every module ("head")
CRC_START = 0x200         # CRC32 covers file[0x200:]
G81_MODEL = "MC361"
G81_VERSIONS = ("1.60", "1.61")
G81_STOCK_SIZE = 76_730_368
G81_MODULE_COUNT = 24
MODULE_NAME = re.compile(r"[A-Za-z0-9_.-]+")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def bcd_ok(b):
    return all((x >> 4) < 10 and (x & 15) < 10 for x in b)


def fmt_version(v):
    """0x0140 -> '1.40' (BCD, major in high byte)."""
    return "%x.%02x" % (v >> 8, v & 0xFF)


def fmt_build(b4):
    """4 bytes = minute, hour, day, month (BCD). Year is not stored."""
    if len(b4) == 4 and bcd_ok(b4):
        return "%02x-%02x %02x:%02x" % (b4[3], b4[2], b4[1], b4[0])
    return "raw:" + b4.hex()


def head_state(chunk):
    if chunk.count(0) == len(chunk):
        return "zero"
    if chunk.count(0xFF) == len(chunk):
        return "ff"
    return "data"


# --------------------------------------------------------------------------
# parsing
# --------------------------------------------------------------------------
def parse(data, *, expected_count=None):
    if data[:4] != MAGIC:
        raise ValueError("not a UPD package (bad magic at 0x0)")
    if len(data) < TABLE_OFF:
        raise ValueError("UPD fixed headers run past end of file")
    if data[HDR2_OFF:HDR2_OFF + 4] != MAGIC:
        raise ValueError("second UPD header not found at 0x2A0")

    hdr = {}
    hdr["size_a"], hdr["size_b"] = struct.unpack_from("<II", data, 4)
    hdr["model"] = data[0x0C:0x1C].split(b"\0")[0].decode("latin1")
    va, vb = struct.unpack_from("<HH", data, 0x1C)
    hdr["version_a"], hdr["version_b"] = fmt_version(va), fmt_version(vb)
    (hdr["field_0x20"],) = struct.unpack_from("<I", data, 0x20)
    hdr["build_stamp"] = fmt_build(data[0x24:0x28])
    hdr["data_end"], hdr["crc32_stored"] = struct.unpack_from("<II", data, 0x3C)
    hdr["vendor_tag"] = data[0x200:0x220].split(b"\0")[0].decode("latin1")
    hdr["sig64"] = data[0x220:0x260].hex()  # 64 random-looking bytes, purpose unknown
    dstart, dlen, count = struct.unpack_from("<III", data, HDR2_OFF + 0x40)
    if expected_count is not None and count != expected_count:
        raise ValueError(f"Unexpected UPD module count {count}, expected {expected_count}.")
    hdr["data_start"], hdr["data_len"], hdr["count"] = dstart, dlen, count
    hdr["crc32_calc"] = zlib.crc32(data[CRC_START:]) & 0xFFFFFFFF
    hdr["crc32_ok"] = hdr["crc32_calc"] == hdr["crc32_stored"]
    hdr["file_size"] = len(data)
    table_end = TABLE_OFF + count * ENTRY_SIZE
    if table_end > len(data):
        raise ValueError("module table runs past end of file")
    relative = hdr["model"] == G81_MODEL
    if relative and hdr["version_a"] not in G81_VERSIONS:
        raise ValueError(f"Unsupported MC361 layout version {hdr['version_a']}.")
    offset_base = CRC_START if relative else 0
    hdr["offset_base"] = offset_base
    hdr["table_end"] = table_end

    mods, prev_end = [], None
    for i in range(count):
        o = TABLE_OFF + i * ENTRY_SIZE
        e = data[o:o + ENTRY_SIZE]
        name = e[:12].split(b"\0")[0].decode("latin1")
        stored_offset, size, addr, flags = struct.unpack_from("<4I", e, 12)
        empty = relative and stored_offset == size == 0
        off = stored_offset + (0 if empty else offset_base)
        sha, param, pad = e[28:60], e[60:76], e[76:92]
        m = dict(index=i, name=name, offset=off, size=size, load_addr=addr,
                 flags=flags, digest=sha.hex(), param=param.hex(),
                 pad_zero=(pad == bytes(16)),
                 contiguous=empty or prev_end == off or (
                     prev_end is None and dstart in (off, off - offset_base)
                 ))
        if empty:
            m["head"] = "-"
        elif off + size > len(data):
            m["head"] = "out-of-range"
        elif off < table_end:
            m["head"] = "overlapped-by-table"
        else:
            m["head"] = head_state(data[off:off + min(MODULE_HEAD, size)]) if size else "-"
        mods.append(m)
        if not empty:
            prev_end = off + size
    physical = sorted((module for module in mods if module["size"]),
                      key=lambda module: module["offset"])
    first = physical[0]["offset"] if physical else None
    last_end = max((module["offset"] + module["size"] for module in physical), default=None)
    normalized_start = normalize_boundary(dstart, first, offset_base)
    empty_legacy_sentinel = not relative and first is None and dstart == dlen == hdr["data_end"] == 0
    hdr["table_overlap_bytes"] = 0 if empty_legacy_sentinel else max(0, table_end - normalized_start)
    hdr["table_overlaps_data"] = hdr["table_overlap_bytes"] > 0
    hdr["modules_end"] = last_end
    hdr["table_order_contiguous"] = bool(physical) and all(m["contiguous"] for m in mods)
    try:
        validate_module_ranges(physical, table_end, legacy=not relative)
    except ValueError as exc:
        hdr["layout_error"] = str(exc)
    bounds = []
    if relative:
        try:
            validate_g81_bounds(hdr, first, last_end)
        except ValueError as exc:
            bounds.append(str(exc))
            hdr.setdefault("layout_error", str(exc))
    elif first is not None:
        hdr["legacy_data_end_matches"] = hdr["data_end"] == last_end
        for field, expected in (("data_start", first), ("data_len", last_end - first), ("data_end", last_end)):
            if hdr[field] != expected:
                bounds.append(f"Legacy header {field} {hdr[field]:#x} differs from module layout {expected:#x}.")
    elif not empty_legacy_sentinel:
        # With no payload an explicit interval must have equal, in-file endpoints.
        if dlen or dstart != hdr["data_end"] or not table_end <= dstart <= len(data):
            bounds.append("Legacy header data bounds are inconsistent with an empty module table.")
    hdr["declared_bounds_errors"] = bounds
    hdr["layout_ok"] = "layout_error" not in hdr and not bounds
    return hdr, mods


def normalize_boundary(value, absolute, offset_base):
    return absolute if absolute is not None and value == absolute - offset_base else value


def read_g81_image(path):
    return read_g81_input(path)[0]


def read_g81_input(path):
    if __package__:
        from .local_outputs import read_input
    else:
        from local_outputs import read_input

    return read_input(path, G81_STOCK_SIZE + 1)


def validate_g81_image(data, *, stock=False):
    """Check the documented G81 layout; this does not authenticate its origin."""
    if len(data) != G81_STOCK_SIZE:
        raise ValueError("Unexpected G81 firmware size.")
    hdr, mods = parse(data, expected_count=G81_MODULE_COUNT)
    versions = ("1.60",) if stock else G81_VERSIONS
    if hdr["model"] != G81_MODEL:
        raise ValueError("Expected the documented MC361 firmware model.")
    primary = data[0x1C:0x20]
    if (hdr["version_a"] not in versions or hdr["version_b"] != hdr["version_a"]
            or data[HDR2_OFF + 0x1C:HDR2_OFF + 0x20] != primary):
        raise ValueError("Unsupported or inconsistent G81 firmware version.")
    if not hdr["crc32_ok"]:
        raise ValueError("G81 container CRC32 mismatch.")

    if not hdr["layout_ok"]:
        raise ValueError(hdr["layout_error"])
    return mods


def validate_module_ranges(physical, table_end, *, legacy):
    end = 0
    for index, module in enumerate(physical):
        start = module["offset"]
        # Older images can store part of the table in the first module's reserved head.
        head_overlap = (legacy and index == 0 and start >= CRC_START
                        and module["size"] >= MODULE_HEAD and table_end <= start + MODULE_HEAD)
        if start < end or module["head"] == "out-of-range":
            raise ValueError(f"Invalid UPD module range at index {module['index']}.")
        if start < table_end and not head_overlap:
            raise ValueError(f"UPD module {module['index']} overlaps the module table.")
        end = start + module["size"]


def validate_g81_bounds(header, first, end):
    if first is None:
        raise ValueError("G81 container has no nonempty modules.")
    base = header["offset_base"]
    declared_start = normalize_boundary(header["data_start"], first, base)
    declared_end = normalize_boundary(header["data_end"], end, base)
    if (declared_start, declared_end) != (first, end) or header["data_len"] != end - first:
        raise ValueError("G81 declared data bounds do not match the module table.")


def validate_encrypted_module(module):
    size = module["size"]
    if module["flags"] != 3 or size == 0 or size % 16:
        raise ValueError(f"{module['name']!r} is not a supported encrypted module.")


def select_named_module(modules, name):
    matches = [module for module in modules if module["size"] and module["name"] == name]
    if len(matches) != 1:
        raise ValueError(f"Expected one module named {name!r}, found {len(matches)}.")
    return matches[0]


def load(path):
    with open(path, "rb") as f:
        data = f.read()
    hdr, mods = parse(data)
    return data, hdr, mods


def digest_rule(data, m):
    """Return the result of checking the stored digest against the applicable rule.

    Known rule (verified on the modules that are stored in clear, flags=2):
        digest = SHA-256( blank_head || payload )
    where blank_head is 0x200 bytes of 0x00 or 0xFF (NOT the random-looking
    head stored in the file) and payload = module[0x200:] as plaintext.
    For encrypted modules the plaintext is unknown, except when it is a blank
    image (all 0xFF / 0x00): eep_net_a / eep_net_b are all 0xFF.
    """
    if m["head"] == "out-of-range":
        return ""
    n, target = m["size"], bytes.fromhex(m["digest"])
    if n == 0:
        return "empty module (sha256 of empty string)" if hashlib.sha256(b"").digest() == target else ""
    if n < MODULE_HEAD:
        return ""
    fills = (("00", b"\x00"), ("ff", b"\xff"))
    if m["flags"] == 2:
        offset = m["offset"]
        payload = data[offset + MODULE_HEAD:offset + n]
        for label, fill in fills:
            if hashlib.sha256(fill * MODULE_HEAD + payload).digest() == target:
                return "matches the derived SHA-256 pattern (%s*0x200 + stored payload)" % label
        return "SHA-256 mismatch for the stored payload"

    for hl, hb in fills:
        head = hb * MODULE_HEAD
        for fl, fb in fills:
            if hashlib.sha256(head + fb * (n - MODULE_HEAD)).digest() == target:
                return "matches a derived fill pattern (head %s, fill %s)" % (hl, fl)
    return ""


# --------------------------------------------------------------------------
# sub-commands
# --------------------------------------------------------------------------
def cmd_info(a):
    data, hdr, mods = load(a.file)
    if a.check_hash:
        for m in mods:
            m["digest_rule"] = "" if hdr["offset_base"] else digest_rule(data, m)
    if a.json:
        print(json.dumps({"header": hdr, "modules": mods}, indent=2))
        return 0

    print("File        : %s (%d bytes, %#x)" % (a.file, hdr["file_size"], hdr["file_size"]))
    print("Model       : %s" % hdr["model"])
    print("Version     : %s / %s (BCD, stored twice)" % (hdr["version_a"], hdr["version_b"]))
    print("Build stamp : %s (MM-DD hh:mm, BCD; year not stored - interpretation)" % hdr["build_stamp"])
    print("Vendor tag  : %r at 0x200" % hdr["vendor_tag"])
    print("CRC32       : stored %#010x, calculated over file[0x200:] %#010x -> %s" % (
        hdr["crc32_stored"], hdr["crc32_calc"], "OK" if hdr["crc32_ok"] else "MISMATCH"))
    print("Data        : start %#x, length %#x, end %#x, modules %d" % (
        hdr["data_start"], hdr["data_len"], hdr["data_end"], hdr["count"]))
    print("Layout      : %s" % ("OK" if hdr["layout_ok"] else "inconsistent"))
    for issue in layout_issues(hdr):
        print(issue)
    print("Table order : contiguous -> %s" % ("YES" if hdr["table_order_contiguous"] else "NO"))
    if hdr["table_overlaps_data"]:
        print(f"Note: module table overlaps the data area by {hdr['table_overlap_bytes']:#x} bytes.")
    print("64-byte block at 0x220: %s..." % hdr["sig64"][:32])
    print()
    cols = "%2s %-10s %10s %10s %10s %5s %-19s %-32s %s"
    print(cols % ("#", "name", "offset", "size", "load", "flags", "head", "param", "digest[:16]"))
    for m in mods:
        line = cols % (m["index"], m["name"], "%#x" % m["offset"], "%#x" % m["size"],
                       "%#x" % m["load_addr"], m["flags"], m["head"], m["param"], m["digest"][:16])
        if a.check_hash:
            line += "  digest-rule: " + (m["digest_rule"] or "not verified")
        print(line)
    return 0


def comparison_modules(modules):
    indexed = {}
    for module in modules:
        name = module["name"]
        if not name and not module["size"]:
            continue
        if module["head"] == "out-of-range":
            raise ValueError(f"Module {name!r} extends past the input file.")
        if name in indexed:
            raise ValueError(f"Duplicate module name {name!r} makes comparison ambiguous.")
        indexed[name] = module
    return indexed


def comparison_bytes(data, header, module):
    """Split legacy modules into a head and payload; MC361 stores the whole module."""
    start = module["offset"]
    raw = data[start:start + module["size"]]
    header_size = 0 if header["offset_base"] else MODULE_HEAD
    return raw[:header_size], raw[header_size:]


def describe_payload(left, right, sample):
    if left == right:
        return "identical"
    count = min(len(left), len(right), sample)
    if count == 0:
        return "differs"
    equal = sum(a == b for a, b in zip(left[:count], right[:count]))
    return f"differs (equal-byte ratio {equal / count:.4f} on first {count} bytes)"



def describe_attributes(left, right):
    fields = (("flags", "flags"), ("offset", "offset"), ("load_addr", "load address"))
    changed = [
        f"{label} {left[field]:#x} -> {right[field]:#x}"
        for field, label in fields if left[field] != right[field]
    ]
    return ", ".join(changed) if changed else "same flags, offset and load address"


def layout_issues(header):
    issues = header["declared_bounds_errors"]
    if "layout_error" in header:
        issues = [header["layout_error"], *issues]
    return list(dict.fromkeys(issues))


def load_comparison_input(label, path):
    try:
        data, header, modules = load(path)
    except (ValueError, OSError) as exc:
        print(f"{label}: {path}: {exc}", file=sys.stderr)
        return None
    print("%s: %s  model=%s version=%s build=%s crc_ok=%s" % (
        label, path, header["model"], header["version_a"], header["build_stamp"], header["crc32_ok"]))
    if not header["layout_ok"]:
        for issue in layout_issues(header):
            print(f"{label}: {path}: {issue}", file=sys.stderr)
        return None
    return data, header, modules


def cmd_compare(a):
    if a.sample < 1:
        raise ValueError("Comparison sample size must be positive.")
    left_input = load_comparison_input("A", a.a)
    right_input = load_comparison_input("B", a.b)
    if left_input is None or right_input is None:
        return 1
    da, ha, ma = left_input
    db, hb, mb = right_input
    left, right = comparison_modules(ma), comparison_modules(mb)
    print("64-byte block at 0x220 identical: %s" % (ha["sig64"] == hb["sig64"]))
    print()
    cols = "%-10s %-6s %-6s %-6s %-6s %s | %s"
    print(cols % ("module", "size=", "digest=", "param=", "head=", "payload", "attributes"))
    for name in dict.fromkeys((*left, *right)):
        if name not in left or name not in right:
            print(f"{name:<10} only in {'A' if name in left else 'B'}")
            continue
        m, n = left[name], right[name]
        h1, p1 = comparison_bytes(da, ha, m)
        h2, p2 = comparison_bytes(db, hb, n)
        same_size = m["size"] == n["size"]
        payload = describe_payload(p1, p2, a.sample) if same_size else "size differs"
        if p1 != p2 and m["digest"] == n["digest"] and m["flags"] == 3:
            payload += " (stored digests match)"
        print(cols % (name, same_size, m["digest"] == n["digest"],
                      m["param"] == n["param"], h1 == h2, payload, describe_attributes(m, n)))
    return 0



def cmd_extract(a):
    if __package__:
        from .extract_outputs import capture_extract_anchor, prepare_extract_directory, select_extract_directory
        from .local_outputs import PublicationUnverifiedError, publish_outputs
        from .new_outputs import print_diagnostic
    else:
        from extract_outputs import capture_extract_anchor, prepare_extract_directory, select_extract_directory
        from local_outputs import PublicationUnverifiedError, publish_outputs
        from new_outputs import print_diagnostic

    requested = Path(a.outdir)
    outdir = select_extract_directory(requested)
    anchor, identity = capture_extract_anchor(outdir)
    data, hdr, mods = load(a.file)
    if "layout_error" in hdr:
        raise ValueError(hdr["layout_error"])
    view = memoryview(data)
    outputs = {}
    for module in mods:
        if module["size"] == 0:
            continue
        if not MODULE_NAME.fullmatch(module["name"]):
            raise ValueError(f"module {module['index']} has an unsafe filename")
        name = f"{module['index']:02d}_{module['name']}.bin"
        outputs[outdir / name] = view[module["offset"]:module["offset"] + module["size"]]

    module_count = len(outputs)
    manifest = json.dumps({"header": hdr, "modules": mods}, indent=2).encode("utf-8")
    outputs[outdir / "manifest.json"] = manifest
    current_outdir = select_extract_directory(requested)
    current_anchor, current_identity = capture_extract_anchor(current_outdir)
    if (not os.path.samestat(current_identity, identity)
            or current_outdir.relative_to(current_anchor) != outdir.relative_to(anchor)):
        raise OSError(f"Requested extraction path changed before directory creation: {requested}")
    directory_identity = prepare_extract_directory(outdir, anchor, identity)

    def verify_request():
        try:
            current = select_extract_directory(requested).stat()
        except OSError as exc:
            raise OSError(f"Could not verify the requested extraction path {requested}. "
                          f"The selected directory is {outdir}. {exc}") from exc
        if not os.path.samestat(current, directory_identity):
            raise OSError(f"Requested extraction path {requested} no longer refers to {outdir}.")

    try:
        publish_outputs(outputs, replace_existing=False, expected_parents={outdir: directory_identity},
                        verify_request=verify_request)
    except PublicationUnverifiedError as exc:
        print_diagnostic(f"error: {exc}", file=sys.stderr)
        return exc.exit_status
    print_diagnostic(f"wrote {module_count} module files + manifest.json to {outdir}")
    print_diagnostic("Modules with flags=3 are still ENCRYPTED. Keep these copyrighted files private.")
    return 0


def rom_txt_to_bin(path):
    """Service-mode 'ROM BACKUP' text dump: lines 'Hxxx b0,b1,...' (hex bytes)."""
    out = bytearray()
    with open(path, errors="replace") as f:
        for line in f:
            m = re.match(r"H([0-9A-Fa-f]{3}) (.*)", line)
            if m:
                for w in m.group(2).strip().split(","):
                    w = w.strip()
                    if w:
                        out += bytes.fromhex(w)
    return bytes(out)


def cmd_rom(a):
    b = rom_txt_to_bin(a.file)
    with open(a.out, "wb") as f:
        f.write(b)
    print("%s -> %s (%d bytes)" % (a.file, a.out, len(b)))
    print("WARNING: <Model>F dumps contain the camera serial number; <Model>U dumps may contain user/Wi-Fi settings. Do not publish them.")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("info", description="Read and display container information. Exit status 0 means the "
                                        "report was produced successfully. With --check-hash, digest mismatches "
                                        "appear in the text output or in modules[].digest_rule with --json.")
    s.add_argument("file")
    s.add_argument("--json", action="store_true")
    s.add_argument("--check-hash", action="store_true", help="report the stored digest check where the rule is known")
    s.set_defaults(fn=cmd_info)
    s = sp.add_parser("compare"); s.add_argument("a"); s.add_argument("b")
    s.add_argument("--sample", type=int, default=1 << 20, help="bytes per module for the equal-byte ratio")
    s.set_defaults(fn=cmd_compare)
    s = sp.add_parser("extract", description="Extract modules and a manifest. POSIX files use mode 0600 "
                                           "with a typical umask. On macOS, inherited ACLs can grant additional "
                                           "access even with mode 0600. Windows files inherit destination permissions. "
                                           "Creating new directories requires exclusive rename support. "
                                           "An inherited ACL may prevent renaming a new directory. "
                                           "POSIX systems without search-only directory handles also require "
                                           "read access to the existing parent. "
                                           "Exit status 3 means publication completed with an unverified path.")
    s.add_argument("file"); s.add_argument("outdir"); s.set_defaults(fn=cmd_extract)
    s = sp.add_parser("romtxt2bin"); s.add_argument("file"); s.add_argument("out"); s.set_defaults(fn=cmd_rom)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
