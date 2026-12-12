# Safe-Flash Protocol — Historical Pre-Flash Safety Checklist (`[REDACTED]`)

> [!WARNING]
> **Status: `[REDACTED]` — Historical Documentation Only (Not Functional Out of the Box)**
>
> This checklist documents the 7-phase safety protocol that was used during
> private live testing on my own EU Lumix G81. Because the **CFW builder**,
> **emulator bypass verifier**, and **ECDSA signature-check circumvention
> script** have been **redacted for legal reasons**, Phases B, D, and F below
> are marked `[REDACTED]` and **this protocol cannot be executed end-to-end
> out of the box**.
>
> For the safe, non-destructive alternative that requires **zero flash writes**
> and **no signature bypass**, see [`docs/VOLATILE-RAM-UNLOCK.md`](VOLATILE-RAM-UNLOCK.md).

---

## Why This Protocol Existed

Writing to NAND flash memory carries inherent bricking risk on the Lumix G81,
as there is no known public hardware recovery path (no JTAG, no ROM recovery
loader, no A/B boot slot). Before any private hardware test was attempted,
seven verification phases were required:

1. Authentic, uncorrupted official firmware source verification.
2. Local key & module SHA-256 verification.
3. Offline patch & full-pipeline emulator verification (`[REDACTED]`).
4. Read-only camera RAM state verification.
5. Volatile RAM pre-condition verification (`[REDACTED]`).
6. Physical power & SD card readiness.
7. Post-test persistence & function verification.

---

## Phase A: Official Firmware & Local Inspection (Read-Only)

### A1. Firmware Source

```bash
python3 tools/lumix_upd.py info G81__V16.bin
```

Verify in the output:
- [ ] Magic: `UPD\0` at offset `0x000` and `0x2A0`
- [ ] Model code: `MC361`
- [ ] Version: `1.60`
- [ ] Module count: `24` entries
- [ ] File size: `76,730,368` bytes
- [ ] Outer CRC32: **valid**

### A2. Local Module Verification (Key-Free Tooling)

Using a user-researched key (never included in this repo):
- [ ] Decoded modules match the SHA-256 digests recorded in Panasonic's module table.

---

## Phase B: CFW Build & Emulator Verification (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> - `tools/g81_build_cfw.py` — **`[REDACTED]`**
> - `tools/emu_g81_verify.py` — **`[REDACTED]`**
> - Actionable CFW assembly commands, emulator bypass flags, and internal
>   updater checkpoints have been intentionally omitted.

*(In private testing, this phase verified offline in a Unicorn ARM emulator
that an unsigned image was rejected with the gate closed, and that all 24
sections decrypted cleanly with only the 4-byte limit-function diff when the
gate was simulated open.)*

---

## Phase C: Camera State Verification (Read-Only, Before Any Write)

### C1. USB Connection

```bash
python3 tools/g81_usb_probe.py --descriptors
python3 tools/g81_service_read.py --check
```

- [ ] USB device: `VID 04DA, PID 2370`
- [ ] `--check` returns: `0x80000000 -> 0x0012`
- [ ] Endpoints: `OUT 0x01`, `IN 0x82`

The descriptor check uses PyUSB. On macOS, the probe without arguments
also offers an inventory-based check of device IDs.

### C2. Read-Only RAM Reference Check

```bash
python3 tools/g81_service_read.py \
    --read 0x00040426 --read 0x80040426 \
    --read 0x00040428 --read 0x01f74dac \
    --read 0x01d9c51c --read 0x01d9c520 --read 0x01d9c524 \
    --out g81-stageA-readonly.json
```

Expected values on EU G81 V1.60:

| Address | Expected | Check |
|---|---|---|
| `0x00040426` | `0x0000` | [ ] |
| `0x80040426` | `0x0000` | [ ] |
| `0x00040428` | `0x0102` (EU — **never write**) | [ ] |
| `0x01f74dac` | `0x0000` | [ ] |
| `0x01d9c51c` | `0x0000` | [ ] |
| `0x01d9c520` | `0x0001` | [ ] |
| `0x01d9c524` | `0x0001` | [ ] |
| `[REDACTED]` *(signature-policy flag)* | `[REDACTED]` | — |

### C3. Pre-Write Read-Only Snapshot

```bash
python3 tools/g81_vollsnap.py --out g81-pre-experiment-snapshot.json
```

- [ ] The snapshot command returned `0`.
- [ ] JSON reports `errors: 0` and `interrupted: false`.
- [ ] The keys in `blocks` match every address in `requested_addresses`.

A partial snapshot keeps completed blocks and records the error or
interruption. Ctrl+C returns `130`. The output is published without replacing
an existing file.

---

## Phase D: RAM Signature Bypass (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> - `tools/g81_sigbypass.py` — **`[REDACTED]`**
> - Target RAM address, no-op test commands, and bypass invocation steps have
>   been removed from this public repository.

---

## Phase E: Physical & Environmental Readiness (General Best Practices)

Whenever performing any official Panasonic firmware update:
- [ ] Battery is **fully charged** (> 80 %, or official AC adapter connected)
- [ ] SD card is formatted **in the camera** (FAT32, ≤ 32 GB)
- [ ] Camera rests on a stable surface with no risk of interruption

---

## Phase F: Custom Firmware Flash (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> Actionable unsigned-firmware flashing and custom-firmware rollback commands
> are omitted because the prerequisite CFW-building and signature-bypass tools
> are redacted.

---

## Phase G: Post-Test Verification Criteria (Historical Record)

In the author's live-verified private test ([Proof on Reddit](https://www.reddit.com/r/Lumix/s/kJX7B9DaPS)),
verification confirmed:
- Recording timer displayed remaining SD card capacity instead of `29:59`.
- Continuous video recording ran past 30 minutes without stopping.
- Result persisted across a full power-off and 10-second battery removal.
- Standard photo, menu, and camera operations remained unaffected.
