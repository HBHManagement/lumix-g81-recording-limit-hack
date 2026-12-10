# Reverse Engineering the Lumix G81 Firmware — Method & Findings

> [!NOTE]
> This document describes the **method** behind the hack — how the 29:59
> limit was found, how the firmware encryption was reversed, and how the
> patch was developed and verified. It is provided so you can understand
> and reproduce the work on your own device.

---

## 1. The Problem

Panasonic Lumix DMC-G81 cameras sold in the EU stop video recordings at
**29:59** (one second before 30 minutes). This is a software limit imposed
for EU customs/tax classification: cameras that can record more than 30
minutes are classed as "video cameras" and carry a higher import duty.

The **same firmware image** is used worldwide (G80/G81/G85 are byte-identical),
but US/AU models don't have the limit — the difference is in a **runtime
decision** made by the code, not in a model-specific file.

---

## 2. The Firmware Format (UPD Container)

The firmware update file (`G81__V16.bin`, 76,730,368 bytes) is a Panasonic
"UPD" container:

| Offset | Content |
|---|---|
| `0x000` | Magic `UPD\0`, model code `MC361` |
| `0x040` | Outer CRC32 (covers `0x200` to end) |
| `0x1C` | Version (BCD: `0x0160` = V1.60) |
| `0x200` | Signature block (`panasonic` + 16 hash words) |
| `0x2A0` | Second header (`UPD\0`) |
| `0x2EC` | Module table: 24 entries × 92 bytes each |
| `0x200 + rel` | Payload (encrypted modules) |

Each module table entry contains:
- Name (12 bytes, e.g. `program`, `loader1`, `osdover`)
- Offset, size, destination address
- **SHA-256** hash (32 bytes) — the oracle for key verification
- **IV** (16 bytes) — the initialization vector for AES-CBC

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
| … | … | … | (21 more modules) |

---

## 3. The Encryption: AES-128-CBC with Reduced Rounds

The firmware modules are encrypted with **AES-128-CBC**, but with a **reduced
number of rounds**:

| Module type | Rounds |
|---|---|
| Most modules | **5** (standard AES-128 uses 10) |
| `avchd_info` | **4** |

The IV is stored per-module in the module table (the `f16` field).
The key is a single 16-byte value used firmware-wide.

The tool `g81_codec.py` implements this reduced-round AES-128-CBC in pure
Python (standard library only).

---

## 4. Key Recovery: The Oracle Scan

The AES key is **not stored in the firmware file** — it must be recovered
from a **RAM dump** of the camera.

### Method

1. **Build the oracle:** From the firmware's module table, extract the SHA-256
   hashes of each module (these are Panasonic's own checksums, stored in the
   container).
2. **Dump the camera's RAM** via the USB service mode (read-only, op `0x9B`).
3. **Exhaustive scan:** For every 16-byte window in the RAM dump:
   - Use it as an AES-128 key to decrypt `loader1` (the smallest module).
   - Compute the SHA-256 of the decrypted result.
   - Compare against the oracle hash from the module table.
4. **Match = key found.** A wrong key cannot match a vendor SHA-256.
5. **Cross-verify:** The found key should decrypt **20+ modules** with matching
   SHA-256 hashes. In our test: 20 of 24 modules matched (the 4 exceptions
   use a different round/IV scheme, but the key is the same).

### Result

The key was found at **two mirror locations** in the 472 MB RAM dump:
- RAM `0x81DA28D0` (file offset `0x12F11D0`)
- RAM `0x91DA28D0` (file offset `0xFE61DD0`)

Both are byte-identical 16-byte values, stored as raw bytes (not ASCII).

> [!WARNING]
> The key is **device-bound** research material. Never share it, never commit
> it to a repository, never publish it. It belongs to your own device.

---

## 5. Finding the Limit: `is_eu_limit_active()`

Once the firmware was decrypted, the 29:59 limit was located through:

1. **Time-constant search** (`tools/time_constants.py`, `tools/limit_hunt.py`):
   searched for `1799` (29:59 in seconds) and `0x707` across all modules.
2. **Cross-reference analysis** (`tools/xref_region.py`):
   traced callers and data flows around the time constants.
3. **Disassembly:** The function at **VA `0x800bf4a0`** (file offset `0x9f4a0`
   in `program.bin`) was identified as **`is_eu_limit_active()`**.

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
- **`postboot2.bin`** to set the recording time limit (`1799` s for EU,
  `43200` s or `-1` for non-EU).
- The **mode dispatcher** at `0x802e692c` (25+1 modes, `1799 × fps`).

### The Double Gate

The function checks **two** RAM values:
1. `0x01f74dac` — a hardware-strap gate (forced to `0` at every boot by
   hardware MMIO reads at `0x80021d54` and `0x80178b74`).
2. `0x00040426` — the EU region flag.

Both must be "correct" for the limit to be active. The hardware strap means
a pure EEPROM/RAM change cannot persist — the patch must be in the
firmware code itself.

---

## 6. The Patch

### 4-Byte Thumb Patch

| Offset in `program.bin` | Original | Patched | Effect |
|---|---|---|---|
| `0x9f4a0` | `10 b5 ff f7` | `00 20 70 47` | `is_eu_limit_active()` always returns 0 |

**Patched code:**
```asm
movs r0, #0    ; 00 20  — set return value to 0 (no EU limit)
bx   lr        ; 70 47  — return immediately
```

This is a **4-byte, block-aligned** patch (offset `0x9f4a0` is 16-byte aligned),
which means only one AES-CBC block needs re-encryption.

### Container Rebuild

After patching, the container is rebuilt:
1. **Re-encrypt** the modified program tail (AES-128-CBC, 5 rounds, using the
   preceding ciphertext block as the IV).
2. **Update the SHA-256** of the program section in the module table.
3. **Bump the version** to `0x0161` (V1.61) at both `0x1C..0x1F` and the
   inner mirror `0x2BC..0x2BF` (so the camera accepts it as "newer").
4. **Clear the signature** (the CFW is unsigned; the ECDSA bypass handles this).
5. **Recompute the outer CRC32** at offset `0x40`.

### Optional: OSD Branding

The OSD strings (module `osdover`) are **variable-length, null-terminated
UTF-16LE** strings. Two display strings can be patched (exact byte-length
replacements):
- `0x4ED03A`: "Geh.-Firmware" → your custom name (e.g. "HolmeBengtCFW")
- `0x4ED42E`: "Monitor-Info-Anzg." → your URL (e.g. "cfw.holmebengt.com")

---

## 7. The Signature Problem & RAM Bypass

The firmware update process checks an **ECDSA-P-256 signature** before
accepting any update. The check is controlled by the byte at RAM address
**`0x01d9a6cc`**:

- `0x01` (default, set by `__scatterload` from `program.bin` at `0x7eeab8`):
  signature check **ON** → unsigned firmware rejected with `0x80000065`.
- `0x00` (flipped via USB service op `0x9C`): signature check **OFF** →
  unsigned firmware accepted.

The dispatcher at `0x8017c906` reads `0x01d9a6cc` and sets `[ctx+0x68]`:
- `0x01d9a6cc == 0` → `[ctx+0x68] = 1` (allow unsigned)
- `0x01d9a6cc == 1` → `[ctx+0x68] = 0` (require signature)

The bypass is **volatile** (RAM only) and reverts on power-off. It must be
applied in the **same boot cycle** as the firmware update, **before** pressing
the Playback (▶) button (which triggers the update prompt).

---

## 8. Emulator Verification (Unicorn)

Before any firmware goes near the camera, it is verified in a **Unicorn-based
ARM emulator** that simulates the entire update pipeline:

1. The updater context is initialized (real firmware calls at `0x80181870` …
   `0x8018218E`).
2. The firmware container is loaded into emulated memory.
3. The pipeline runs from `0x8018215A` to `0x80181CDA`.
4. The emulator uses **real crypto** (AES-128, SHA-256, CRC32, ECDSA-P-256)
   — no crypto is stubbed. Only libc functions (memcpy, memcmp) and RTOS
   semaphores are stubbed.

**Test scenarios:**
- Stock firmware with signature: full pass, all 24 sections decrypt. ✓
- Stock firmware with tampered ECDSA signature: rejected with `0x80000066`. ✓
- Unsigned CFW with gate closed: rejected with `0x80000065`. ✓
- Unsigned CFW with gate open (bypass): full pass, 24 sections decrypt,
  decrypted program differs by exactly 4 patch bytes. ✓
- Tampered outer CRC32: rejected with `0x80000064`. ✓
- Tampered section ciphertext: rejected with `0x80000066`. ✓

All 8 scenarios pass natively in ~140 seconds.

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
| Standalone SD update without RAM flip | Unsigned update rejected with hard error `0x80000065` |
| Single RAM flip on `0x00040426` only | Double gate: `0x01f74dac` also needs to be set |
| CSS-3D photo rig for the showcase | Replaced by real video turntable |
| 3D mesh (`fal-ai/hyper3d/rodin`) | Flash reflections, soft textures — deleted |

---

## 10. Acknowledgements

The USB service mode protocol and the reduced-round AES scheme were
documented by the community-driven Lumix firmware research (including
the MIT-licensed `s5-unlocker` project). This repo builds on that
foundation with original analysis and tools for the G81 specifically.
