# Lumix G81 — Remove the 29:59 Recording Limit

An independent, self-contained reverse-engineering project that **permanently
removes** the 29:59 video recording limit on the **Panasonic Lumix DMC-G81**
(EU model, firmware V1.60). Everything in this repo is the result of
independent work and functions without access to any private reference
repositories.

**Live-verified** on a real EU G81 — including a battery-out persistence test
and a > 30-minute test recording.

**Project showcase:** https://cfw.holmebengt.com

---

## Quick Start

If you want to remove the limit on your own camera, follow the
**[Complete Guide](docs/COMPLETE-GUIDE.md)** — it walks you through all 5 steps:

```mermaid
flowchart LR
    A[1. Download\nFirmware] --> B[2. Research\nAES Key]
    B --> C[3. Build & Verify\nCustom Firmware]
    C --> D[4. RAM Signature\nBypass]
    D --> E[5. Flash via\nSD Update]
```

| Step | What | Risk | Time |
|---|---|---|---|
| **1** | Download the official firmware from Panasonic | None | 10 min |
| **2** | Research your AES-128 key from a RAM dump | None (read-only) | 2–4 h |
| **3** | Build the patched firmware & verify in emulator | None (offline) | 30 min |
| **4** | Write one volatile RAM flag (signature bypass) | Low (volatile) | 5 min |
| **5** | Flash via the standard SD update route | Medium | 10 min |

---

## What This Repo Contains

- **Method & analysis** — full reverse engineering of the firmware format,
  encryption, key recovery, limit location, and patch development.
- **Tools** — standalone Python scripts (standard library only; USB tools
  add `pyusb`) to inspect firmware, decode/encode modules, build the CFW,
  verify it in an emulator, and communicate with the camera over USB.
- **Documentation** — a complete customer-facing guide plus a detailed
  technical writeup.

## What This Repo Does NOT Contain

> [!IMPORTANT]
> - **No ready-made firmware** — you build your own from the official download.
> - **No AES keys** — you research your own (method documented).
> - **No Panasonic firmware binaries** — download them yourself.
> - **No RAM dumps** — these are device-specific and contain serial numbers.

---

## The Hack in 30 Seconds

1. **The limit** is enforced by a function `is_eu_limit_active()` at
   `VA 0x800bf4a0` in the firmware's `program` section.
2. **The patch** replaces 4 bytes (`10 b5 ff f7` → `00 20 70 47`) so the
   function always returns 0 ("no EU limit").
3. **The firmware** is AES-128-CBC encrypted (with a reduced round count of 5
   instead of 10). You research the key from a RAM dump.
4. **The CFW** is re-encrypted, version-bumped, and CRC-recomputed.
5. **The signature check** is bypassed by writing one volatile RAM flag
   (`0x01d9a6cc: 1 → 0`) over USB service mode.
6. **The flash** happens via the camera's own standard SD firmware update
   procedure.

---

## Two Paths: Volatile (RAM) or Persistent (CFW)

| Path | What | Persistent? | Flash risk? |
|---|---|---|---|
| **Volatile RAM unlock** | Set `0x01f74dac: 0 → 1` via USB | No (reverts on power-off) | **None** |
| **Persistent CFW** | Patch firmware + flash via SD update | **Yes** (survives battery-out) | Medium |

The volatile path is documented in
[`docs/VOLATILE-RAM-UNLOCK.md`](docs/VOLATILE-RAM-UNLOCK.md) and is a good
first step to verify the approach works on your camera before committing to
the persistent CFW flash.

---

## Documentation

| Document | What it covers |
|---|---|
| **[docs/COMPLETE-GUIDE.md](docs/COMPLETE-GUIDE.md)** | **Start here.** Step-by-step guide from download to flash. |
| [docs/REVERSE-ENGINEERING-G81.md](docs/REVERSE-ENGINEERING-G81.md) | Full technical writeup: firmware format, key recovery, limit location, patch, emulator. |
| [docs/SAFE-FLASH-PROTOCOL.md](docs/SAFE-FLASH-PROTOCOL.md) | **Pre-flash safety checklist** — 7 phases with tickable checkboxes. Must be completed before flashing. |
| [docs/VOLATILE-RAM-UNLOCK.md](docs/VOLATILE-RAM-UNLOCK.md) | The zero-flash-risk volatile unlock (set one RAM flag, test, revert). |

---

## Tools

| Tool | Purpose | Step |
|---|---|---|
| `lumix_upd.py` | Inspect firmware containers, extract modules | 1 |
| `g81_codec.py` | AES-128-CBC codec (reduced rounds, pure Python) | 2 |
| `g81_decode.py` | Decode a firmware module | 2 |
| **`g81_build_cfw.py`** | **Build the patched CFW + emulator verify** | **3** |
| **`emu_g81_verify.py`** | **Unicorn emulator safety check** | **3** |
| `g81_usb_probe.py` | Check USB connection (read-only) | 4 |
| `g81_service_read.py` | Read RAM via USB service mode (read-only) | 4 |
| **`g81_sigbypass.py`** | **RAM ECDSA signature bypass** | **4** |
| `g81_vollsnap.py` | Pre-write 1 KiB RAM snapshot (read-only) | 4 |
| `g81_ram_unlock.py` | Volatile RAM unlock (zero-flash alternative) | — |
| `g81_write_probe.py` | Reversible single-halfword write test | — |
| `g81_reencode.py` | Re-encode a patched module into a container | — |
| `limit_hunt.py` | Search dumps for time-limit constants | — |
| `const_scan.py` | Constant scan in address ranges | — |
| `time_constants.py` | Search for time-constant patterns | — |
| `xref_region.py` / `xref_region2.py` | Cross-reference analysis | — |

All tools are standalone (Python standard library only; USB tools
additionally need `pyusb` + `libusb-package`; the emulator needs `unicorn`).

---

## Safety & Liability

> [!CAUTION]
> - **Everything at your own risk.** Tampering with firmware can permanently
>   damage the camera and may void the warranty.
> - This repo provides **no ready-made custom firmware** and no binaries —
>   only methodology, analysis, and tools.
> - Panasonic firmware images are copyrighted; do not redistribute decoded
>   contents.
> - The write tools enforce safety rules (whitelist, confirmation flags,
>   pre-read verification) — they are there for your protection.
> - No warranty, no liability. The MIT license applies to this repo's code,
>   not to Panasonic firmware.

---

## Acknowledgements

The USB service mode protocol and transaction shape were documented by the
community-driven Lumix firmware research (including the open, MIT-licensed
`s5-unlocker` project). Thanks to everyone who has published their findings.

## License

MIT — see [LICENSE](LICENSE).
