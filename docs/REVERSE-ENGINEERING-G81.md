# Reverse Engineering the Lumix G81 Firmware — Method & Findings (`[REDACTED]`)

> [!WARNING]
> **Notice (`[REDACTED]`):** This document is published for educational and
> interoperability research. Specific addresses, offsets, circumvention
> scripts, and actionable recipes related to **extracting Panasonic's encryption
> key**, **packaging unsigned custom firmware**, and **bypassing ECDSA signature
> verification** have been explicitly marked `[REDACTED]` for legal reasons.
> Because those components are omitted, the persistent CFW workflow is **not
> functional out of the box**.
>
> Live-verified proof on my own EU G81: https://www.reddit.com/r/Lumix/s/kJX7B9DaPS

---

## 1. The Problem

Panasonic Lumix DMC-G81 cameras sold in the EU stop video recordings at
**29:59** (one second before 30 minutes). This is a software limit imposed
for an obsolete EU customs/tax classification: cameras capable of recording
more than 30 minutes were historically taxed at a higher video-camera tariff
rate.

The **same firmware image** is used worldwide (G80/G81/G85 are byte-identical),
while US/AU models do not have the limit — the difference is a **runtime
decision** made by the firmware code, not a separate binary.

---

## 2. The Firmware Format (UPD Container)

The official firmware update file (`G81__V16.bin`, 76,730,368 bytes) is a
Panasonic "UPD" container:

| Offset | Content |
|---|---|
| `0x000` | Magic `UPD\0`, model code `MC361` |
| `0x040` | Outer CRC32 (covers `0x200` to end) |
| `0x1C` | Version (BCD: `0x0160` = V1.60) |
| `0x200` | Signature block (`panasonic` + 16 hash/signature words) |
| `0x2A0` | Second header (`UPD\0`) |
| `0x2EC` | Module table: 24 entries × 92 bytes each |
| `0x200 + rel` | Payload (encrypted modules) |

Each module table entry contains:
- Name (12 bytes, e.g. `program`, `loader1`, `osdover`)
- Offset, size, destination address
- **SHA-256** hash (32 bytes) — checksum stored in the container's module table
- **IV** (16 bytes) — initialization vector for AES-CBC

### Modules

24 entries, 23 actual modules (one is a null entry):

| # | Name | Size | Role |
|---|---|---|---|
| 0 | loader1 | 4 KB | Boot stage 1 |
| 1 | loader2 | 32 KB | Boot stage 2 |
| 2 | loader3 | 40 KB | Boot stage 3 |
| 3 | **program** | **9.4 MB** | Main firmware code (Thumb ARM) |
| 5–9 | postboot1–5 | 0.1–4 MB | Post-boot modules |
| 15 | osdover | 8 MB | OSD overlay strings (UTF-16LE) |
| 16 | osddata | 8 MB | OSD data |
| … | … | … | (additional modules) |

---

## 3. The Encryption: AES-128-CBC with Reduced Rounds

The firmware modules are encrypted with **AES-128-CBC**, using a **reduced
round count**:

| Module type | Rounds |
|---|---|
| Most modules | **5** (standard AES-128 uses 10) |
| `avchd_info` | **4** |

The IV is stored per-module in the module table (the `f16` field).
The key is a single 16-byte value used firmware-wide.

The tool `tools/g81_codec.py` implements this reduced-round AES-128-CBC
algorithm in pure Python (standard library only, **key-free**).

---

## 4. Key Recovery Methodology (Concept Only — Offsets `[REDACTED]`)

No encryption keys are included in this repository. Conceptually, during
independent research on self-owned hardware, the key was verified via an
**oracle scan** against a local RAM dump:

1. **Oracle:** Extract the vendor SHA-256 hashes from the official UPD module
   table (`tools/lumix_upd.py info`).
2. **Local RAM inspection:** Dump memory from your own camera via the
   read-only USB service interface (`tools/g81_service_read.py`, Op `0x9B` / `0x5C`).
3. **Verification principle:** Any candidate 16-byte key tested against the
   smallest module (`loader1`) via 5-round AES-128-CBC produces a valid
   plaintext only if its SHA-256 matches the container's own module-table hash,
   and cross-verifies across 20+ independent modules.

### Exact Locations in RAM

- RAM mirror addresses & dump offsets: **`[REDACTED]`** *(omitted for legal reasons)*

> [!WARNING]
> Never publish or commit proprietary keys or device RAM dumps.

---

## 5. Finding the Limit: `is_eu_limit_active()`

Once decrypted locally for analysis, the 29:59 limit was located through:

1. **Time-constant search** (`tools/time_constants.py`, `tools/limit_hunt.py`):
   searching for `1799` (29:59 in seconds) and `0x707`.
2. **Cross-reference analysis** (`tools/xref_region.py`):
   tracing callers and data flows around the time constants.
3. **Disassembly:** The function at **VA `0x800bf4a0`** (offset `0x9f4a0`
   in `program`) was identified as **`is_eu_limit_active()`**.

### The Function

```asm
; is_eu_limit_active() @ 0x800bf4a0
0x800bf4a0:  push {r4, lr}        ; 10 b5
0x800bf4a2:  bl 0x800bf490       ; ff f7  -> checks 0x01f74dac (hardware strap gate)
; ... if 0x01f74dac == 0: return 1 (EU limit active)
; ... checks 0x00040426 (EU region flag)
; ... returns 1 if EU, 0 if not
```

This function is called by:
- **`postboot2`** to set the recording time limit (`1799` s for EU,
  `43200` s or `-1` for non-EU).
- The **mode dispatcher** (`1799 × fps` across recording modes).

### The Double Gate

The function checks **two** RAM values:
1. `0x01f74dac` — a hardware-strap gate (reset to `0` at every boot by
   hardware MMIO reads).
2. `0x00040426` — the EU region flag.

- **Non-destructive path:** Setting `0x01f74dac` from `0` to `1` in RAM via
  USB service mode immediately lifts the 29:59 limit until the camera is
  powered off (see [`docs/VOLATILE-RAM-UNLOCK.md`](VOLATILE-RAM-UNLOCK.md)).
- **Why pure EEPROM edits do not persist:** Because the hardware strap forces
  `0x01f74dac = 0` at every boot, a persistent change requires altering the
  decision logic itself.

---

## 6. Conceptual Firmware Patch (Packaging Details `[REDACTED]`)

Conceptually, replacing the 4-byte Thumb prologue at `is_eu_limit_active()`
so that it immediately returns `0` (`movs r0, #0; bx lr`) disables the EU
recording cap permanently:

| Concept | Original | Patched | Effect |
|---|---|---|---|
| `is_eu_limit_active()` entry | Prologue (`push` + `bl`) | `movs r0, #0; bx lr` | Always returns `0` ("no EU limit") |

### Container Re-Encryption, Version Bump & Packaging

> **`[REDACTED — legal reasons]`**
>
> Automated CFW build tooling (`tools/g81_build_cfw.py`), container re-encoding
> (`tools/g81_reencode.py`), exact header/signature-field modifications, and
> step-by-step packaging instructions have been redacted from this repository.

---

## 7. Firmware Signature Verification & Runtime Policy Gate (`[REDACTED]`)

The camera's SD firmware updater enforces an **ECDSA-P-256 signature check**
before accepting an update container. Unsigned containers are rejected with a
hard error (`0x80000065`).

### Architectural Observation (Exact Addresses & Procedure `[REDACTED]`)

During reverse engineering of the updater dispatcher, it was observed that:
- The updater evaluates a **volatile runtime RAM flag** (initialized to enabled
  at boot) to decide whether the ECDSA signature gate is enforced or bypassed.
- Flipping this volatile flag in RAM before invoking the SD update route
  temporarily alters the updater's signature policy for that single boot cycle
  and reverts automatically on power-off.

> **`[REDACTED — legal reasons]`**
>
> - Target RAM flag address: **`[REDACTED]`**
> - Dispatcher & scatterload addresses: **`[REDACTED]`**
> - Updater context policy offset: **`[REDACTED]`**
> - Executable circumvention script (`tools/g81_sigbypass.py`): **`[REDACTED]`**

---

## 8. Offline Emulator Verification (`[REDACTED]`)

Before testing anything on physical hardware, a **Unicorn-based ARM emulator**
(`tools/emu_g81_verify.py` — now `[REDACTED]`) was used offline to execute the
updater's container-parsing and decryption pipeline with real crypto
(AES-128, SHA-256, CRC32, ECDSA-P-256) and verify:

- Stock signed containers pass completely across all 24 sections.
- Tampered CRC32, tampered ciphertext, or tampered ECDSA signatures are rejected.
- Unsigned containers are rejected when the signature gate is closed, and
  decrypt cleanly with only the expected 4-byte diff when the policy gate is
  simulated open.

> **`[REDACTED — legal reasons]`**
>
> The emulator harness (`tools/emu_g81_verify.py`) and its internal updater
> hook/bypass offsets have been redacted from this public repository.

---

## 9. What Was Tried and Abandoned

| Approach | Why it failed |
|---|---|
| Changing a byte in EEPROM/ROM dump | The dump contains settings, not the limit code |
| Crossflashing US/AU firmware | Same image byte-identical — no difference |
| Region switch in service menu | EU stays EU; only switches between EU sub-regions |
| Donor ROM from a limit-free device | Dump is settings data, not firmware |
| 4 GiB / FAT32 file-size limit theory | Stop is at 29:59 regardless of file size |
| Pure EEPROM persistence | Hardware straps force `0x01f74dac = 0` at every boot |
| Standalone SD update without signature gate change | Unsigned update rejected with hard error `0x80000065` |
| Single RAM flip on `0x00040426` only | Double gate: `0x01f74dac` also needs to be set |

---

## 10. Acknowledgements

The USB service mode protocol and reduced-round AES scheme were documented by
community-driven Lumix firmware research (including the MIT-licensed
`s5-unlocker` project). This repository builds on that foundation with original
analysis for the G81.
