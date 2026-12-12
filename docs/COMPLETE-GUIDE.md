# Research Guide Overview: Lumix G81 29:59 Recording Limit (`[REDACTED]`)

> [!WARNING]
> **Status: `[REDACTED]` — Persistent CFW Workflow Does Not Work Out of the Box**
>
> Critical parts of this guide (Steps 3, 4, and 5 — specifically **custom
> firmware building**, **ECDSA signature-check circumvention**, and **flashing
> instructions**) have been **redacted for legal reasons**.
>
> Because those scripts and parameters are intentionally missing, **following
> this document will NOT produce a working persistent CFW flash out of the box**.
>
> - **Want a safe, non-destructive method with zero flash risk and no signature bypass?**
>   Use [`docs/VOLATILE-RAM-UNLOCK.md`](VOLATILE-RAM-UNLOCK.md) instead (reverts on power-off).
> - **Proof that the persistent unlock worked on my own EU G81:**
>   https://www.reddit.com/r/Lumix/s/kJX7B9DaPS

---

## Background

The Panasonic Lumix DMC-G81 (EU model, firmware V1.60) stops video recordings
at **29:59 minutes** due to an obsolete EU customs/tariff classification.
Non-EU models (such as the US G85) share the exact same hardware and firmware
branch without this timer.

---

## What This Repository Does NOT Provide

- **No circumvention scripts, signature-bypass tools, or bypass addresses** (`tools/g81_sigbypass.py` is `[REDACTED]`).
- **No automated CFW builder or module re-encoder** (`tools/g81_build_cfw.py`, `tools/g81_reencode.py` are `[REDACTED]`).
- **No ready-made firmware** or patched `.bin` files.
- **No AES encryption keys** or RAM key offsets (`[REDACTED]`).
- **No removal of hardware/filesystem limits** (4 GB file-split, thermal shutdown, battery capacity).

---

## Original 5-Step Research Pipeline (Transparency Overview)

```mermaid
flowchart LR
    A["1. Download & Inspect<br/>Official Firmware"] --> B["2. AES Key Research<br/>Concept Only"]
    B --> C["3. Build & Verify CFW<br/>[REDACTED]"]
    C --> D["4. RAM Signature Bypass<br/>[REDACTED]"]
    D --> E["5. Flash via SD Update<br/>[REDACTED]"]
```

| Step | What | Status in Public Repo |
|---|---|---|
| **1** | Download & inspect official Panasonic firmware (read-only) | ✅ Included |
| **2** | Research methodology for AES-128 key verification | ⚠️ Concept only (offsets `[REDACTED]`) |
| **3** | Build patched CFW & run emulator safety check | 🟥 **`[REDACTED]`** |
| **4** | Bypass ECDSA signature check in volatile RAM | 🟥 **`[REDACTED]`** |
| **5** | Flash unsigned CFW via SD update | 🟥 **`[REDACTED]`** |

---

## Step 1: Download & Inspect the Official Firmware (Read-Only)

1. Download the official firmware update for the **DMC-G81** (or DMC-G80 /
   DMC-G85 — the image is byte-identical) directly from Panasonic's support site:
   - <https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/index.html>
   - Look for firmware version **1.60** (`G81__V16.bin`, 76,730,368 bytes).
2. Inspect the container structure (strictly read-only):
   ```bash
   python3 tools/lumix_upd.py info G81__V16.bin
   ```
   Expected output: module table with 24 entries, model code `MC361`, version `1.60`.

---

## Step 2: AES-128 Key Research Methodology (Offsets `[REDACTED]`)

The firmware's modules are encrypted with **AES-128-CBC** using a **reduced
round count** (5 rounds for most modules, 4 for `avchd_info`). No keys are
shipped in this repository.

Conceptually, independent key verification works as an **oracle scan**:

1. Extract the module table's vendor SHA-256 hashes via `tools/lumix_upd.py info`.
2. Inspect a local RAM dump of your own camera (read-only via `tools/g81_service_read.py`).
3. Test candidate 16-byte windows using `tools/g81_codec.py` (5-round AES-128-CBC)
   against `loader1` and verify SHA-256 matches across 20+ modules.

- **Exact RAM & dump offsets:** **`[REDACTED — legal reasons]`**

See [docs/REVERSE-ENGINEERING-G81.md](REVERSE-ENGINEERING-G81.md) for the full
architectural explanation.

---

## Step 3: Build & Verify Custom Firmware (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> The automated CFW builder (`tools/g81_build_cfw.py`), module re-encoder
> (`tools/g81_reencode.py`), and emulator bypass verifier (`tools/emu_g81_verify.py`)
> have been redacted. Executable commands and exact binary repackaging recipes
> are intentionally omitted.

**High-level concept only:**
- The recording cap is gated by `is_eu_limit_active()` (`VA 0x800bf4a0`),
  which checks both the hardware-strap flag (`0x01f74dac`) and EU region flag
  (`0x00040426`).
- Returning `0` unconditionally from that function disables the EU timer at
  the firmware level.
- Any modified firmware image is **unsigned** and will be rejected by the
  camera's stock updater (`0x80000065`).
- Exact patch assembly, signature-area handling, version bumping, and emulator
  verification scripts: **`[REDACTED]`**.

---

## Step 4: RAM Signature Bypass (`[REDACTED]`)

### 4a. Read-Only USB Service-Mode Verification (Included)

You can still inspect your camera safely in read-only mode (also used by the
non-destructive volatile RAM unlock in [`docs/VOLATILE-RAM-UNLOCK.md`](VOLATILE-RAM-UNLOCK.md)):

```bash
python3 tools/g81_usb_probe.py
python3 tools/g81_service_read.py --check
```

Expected: `VID 04DA, PID 2370`, `0x80000000 -> 0x0012`.

Read-only reference check (signature-gate address redacted):

```bash
python3 tools/g81_service_read.py \
    --read 0x00040426 --read 0x00040428 \
    --read 0x01f74dac \
    --out g81-stageA.json
```

Expected on EU G81 V1.60:
- `0x00040426 = 0x0000`
- `0x00040428 = 0x0102` (EU region code — **never write here**)
- `0x01f74dac = 0x0000` (volatile recording-limit gate)

### 4b. Disabling ECDSA Signature Verification (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> The ECDSA signature-check circumvention script (`tools/g81_sigbypass.py`),
> target RAM address, and execution steps have been removed from this public
> repository. Without this redacted component, unsigned firmware cannot be
> accepted by the camera's updater.

---

## Step 5: Flash via SD Update & Rollback (`[REDACTED]`)

> [!CAUTION]
> **`[REDACTED FOR LEGAL REASONS]`**
>
> Actionable SD-card flashing and custom-firmware rollback commands have been
> omitted because the required CFW build and signature-bypass scripts are
> redacted. Flashing unverified or corrupted firmware to NAND flash can
> permanently brick a Lumix G81 (no known hardware recovery path).

In the author's private live test on a self-owned EU G81, the standard SD
update route was used after offline verification and survived a full
battery-out persistence test as well as a > 30-minute recording
([Proof on Reddit](https://www.reddit.com/r/Lumix/s/kJX7B9DaPS)).

---

## Tool Reference

| Tool | Purpose | Status |
|---|---|---|
| `lumix_upd.py` | Inspect official UPD containers (read-only) | ✅ Included |
| `g81_codec.py` | Pure-Python reduced-round AES-128-CBC (key-free) | ✅ Included |
| `g81_decode.py` | Local module decoder (key-free, read-only) | ✅ Included |
| `g81_build_cfw.py` | Custom firmware builder | 🟥 **`[REDACTED]`** |
| `g81_reencode.py` | Container module re-encoder | 🟥 **`[REDACTED]`** |
| `emu_g81_verify.py` | Unicorn updater bypass verifier | 🟥 **`[REDACTED]`** |
| `g81_sigbypass.py` | RAM ECDSA signature-check circumvention script | 🟥 **`[REDACTED]`** |
| `g81_usb_probe.py` | Check USB connection (read-only) | ✅ Included |
| `g81_service_read.py` | Read RAM (read-only) | ✅ Included |
| `g81_vollsnap.py` | Pre-write 1 KiB snapshot (read-only) | ✅ Included |
| `g81_ram_unlock.py` | Non-destructive volatile RAM unlock (zero-flash) | ✅ Included |
| `g81_write_probe.py` | Reversible diagnostic write probe | ✅ Included |
