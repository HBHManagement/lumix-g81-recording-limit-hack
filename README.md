# Lumix G81 — Analysis and Removal of the 29:59 Video Limit

An independent, self-contained reverse-engineering analysis of the Panasonic
Lumix DMC-G81 (firmware V1.60, model code MC361) with the goal of raising the
video recording limit from **29:59** to **99:59**. Everything in this repo is
the result of independent work and functions without access to any private
reference repositories.

**Project showcase:** https://cfw.holmebengt.com (no firmware binaries or keys hosted)

**Important:** This repo contains no Panasonic firmware, no dumps, and
**no cryptographic key values**. The tools expect you to obtain a firmware
image yourself (from the Panasonic website) and to research your own keys
(method described below).

## Live-Verified Volatile RAM Unlock (Zero Flash Risk)

Confirmed on a real EU-region Lumix DMC-G81 (firmware V1.60): setting a single
volatile 16-bit RAM flag (**`0x01f74dac`: `0x0000 -> 0x0001`**) over the USB
service interface removes the `29:59` recording limit in both the display and
actual video recording (tested past 30 minutes).

- **100 % volatile:** Nothing is written to flash or EEPROM; powering off and
  removing the battery for ~10 s restores stock behavior (`0x0000`).
- **Guide & safety checklist:** [`docs/VOLATILE-RAM-UNLOCK.md`](docs/VOLATILE-RAM-UNLOCK.md)
- **Tools:** `tools/g81_usb_probe.py` -> `tools/g81_service_read.py` ->
  `tools/g81_vollsnap.py` -> `tools/g81_ram_unlock.py`

*(Separate limits such as the 4 GB filesystem file split and thermal shutdown
still apply.)*

## Live-Verified Persistent CFW (4-Byte Patch + RAM Signature Bypass)

Confirmed across a full battery-out power-cycle on a real EU DMC-G81 (V1.60):
hardware straps force `0x01f74dac = 0` at every boot, so persistent removal
requires patching the firmware image once and bypassing the ECDSA gate in RAM
during the SD update:

1. **4-byte Thumb patch in `program` (`VA 0x800bf4a0`, offset `0x9f4a0`):**
   replace `10 b5 ff f7` with `00 20 70 47` (`movs r0, #0; bx lr`) so
   `is_eu_limit_active()` always returns `0`.
2. **Container rebuild (no keys or binaries included here):** re-encrypt the
   modified tail with 5-round AES-128-CBC, update the section's SHA-256 hash,
   bump version bytes at both `0x1c..0x1f` and the mirrored inner header
   `0x2bc..0x2bf` (e.g. `61 01 61 01`), and recompute the outer CRC32 at `0x40`.
   Name the update file `G80__V17.bin` on the SD card root (`G80__V??.BIN`).
3. **RAM ECDSA bypass + SD flash:** in USB service mode (`04DA:2370`, **without**
   pressing Playback `▶` first), set `0x01d9a6cc: 0x0001 -> 0x0000`, unplug USB
   without powering off, then press `▶` to launch the standard SD firmware update.

## The Approach (short version of the story)

1. **RAM test:** The camera's live RAM was read out via the USB vendor service
   mode (VID 0x04DA / PID 0x2370) (`tools/g81_service_read.py`) and
   systematically searched for representations of 30 minutes / 1800 seconds
   (`tools/limit_hunt.py`, `tools/const_scan.py`).
2. **Decode:** The official firmware update (UPD format) was dissected
   (`tools/lumix_upd.py`). The program modules are AES-128-CBC encrypted —
   however with a **reduced number of rounds** (5 instead of 10; 4 for
   `avchd_info`). The key can be reconstructed via a key-schedule search in
   the plaintext shadow of a RAM dump (method documented in
   `docs/REVERSE-ENGINEERING-G81.md`; the concrete values belong to your own
   device and are deliberately not included here).
3. **Patch:** In the decoded `program.bin`, the 29:59 logic was located
   (search campaign with xref analysis `tools/xref_region.py`, disassembly,
   and time-constant search `tools/time_constants.py`) and patched —
   result documentation: `docs/CLIP-LIMIT-29-59-REPORT.md`.
4. **Emulator verification:** The patched region was verified offline
   (disassembly/spot checks) before anything ever went near the device.
5. **Safe flash:** Flashing follows a written protocol with NOR backup,
   external power supply, abort guards, and a rollback path:
   `docs/SAFE-FLASH-PROTOCOL.md`.

## Tools

| Tool | Purpose |
|---|---|
| `tools/lumix_upd.py` | Inspect, extract UPD containers, show module tables |
| `tools/g81_codec.py` | AES-128-CBC with reduced round count (4/5/10), pure Python implementation; key only via `--key`/`G81_FW_KEY` |
| `tools/g81_decode.py` | Decode a module from a UPD container (IV from module table) |
| `tools/g81_reencode.py` | Re-encrypt a patched module, recompute the hash field (f32), rebuild the container |
| `tools/g81_usb_probe.py` | Check the camera's USB descriptors (strictly read-only) |
| `tools/g81_service_read.py` | Read RAM via the service transport (Op 0x9B/0x5C, read-only) |
| `tools/g81_vollsnap.py` | Read-only 1 KiB block snapshot before volatile RAM experiments (Op 0x5C) |
| `tools/g81_ram_unlock.py` | Whitelist-restricted volatile RAM unlock (`0x01f74dac: 0 -> 1`, Op 0x9C) |
| `tools/g81_write_probe.py` | Reversible one-halfword write test (Op 0x9C, with strict safety rules) |
| `tools/limit_hunt.py` | Search dumps for 30-minute constants (all plausible encodings) |
| `tools/const_scan.py` | Constant scan in address ranges |
| `tools/xref_region.py` / `xref_region2.py` | Xref analysis in a region |
| `tools/time_constants.py` | Search dumps for time-constant patterns |

All tools are standalone (Python standard library only; the USB tools
additionally need `pyusb` + `libusb-package`) and take paths/keys as
arguments, not as constants.

## Documentation

- `docs/VOLATILE-RAM-UNLOCK.md` — live-verified, zero-flash procedure to lift the
  29:59 recording limit via a single volatile RAM flag (`0x01f74dac`)
- `docs/REVERSE-ENGINEERING-G81.md` — full chronicle and methodology of the
  reverse engineering (RAM route, decode, key-recovery method, limit search, patch)
- `docs/CLIP-LIMIT-29-59-REPORT.md` — report of the limit search campaign: where
  the limit lives and what was patched
- `docs/SAFE-FLASH-PROTOCOL.md` — safe-flash protocol with rollback path

## Safety and Liability

- **Everything at your own risk.** Tampering with firmware can permanently
  damage the camera and may void the warranty.
- This repo provides **no ready-made custom firmware** and no binaries —
  only methodology, analysis, and tools.
- Panasonic firmware images are copyrighted; do not redistribute decoded
  contents.
- The write tools deliberately enforce safety rules (second enclosure,
  confirmation switches, RAM-only) — bypassing them is futile; they are
  hard-coded.
- No warranty, no liability of the authors. The MIT license applies to this
  repo's code, not to Panasonic firmware.

## Acknowledgements

The idea of tackling the recording limit via the USB service mode was
inspired by the community-driven Lumix firmware research that demonstrated
the same procedure on other Lumix models (including the open,
MIT-licensed s5-unlocker project). Thanks to everyone who has published their
findings — this repo is an attempt to give back with the same openness.

## License

MIT — see `LICENSE`.
