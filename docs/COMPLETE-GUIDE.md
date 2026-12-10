# Complete Guide: Remove the 29:59 Recording Limit on Your Lumix G81

> [!IMPORTANT]
> This guide walks you through the **entire process** — from downloading the
> firmware to flashing your custom firmware. Follow each step in order.
> **Every step that writes to your camera is at your own risk** and can
> permanently damage the device. Read the safety notes.

---

## What You Will Achieve

Your Panasonic Lumix DMC-G81 (EU model, firmware V1.60) stops video recordings
at **29:59 minutes** due to an EU customs/tax classification. This guide shows
you how to **permanently remove** this limit by patching one function in the
camera's firmware and flashing it back — a process that has been **live-verified**
on a real EU G81 (including a battery-out persistence test).

After the patch, your camera will record indefinitely (limited only by SD card
space, the 4 GB file-split rule, and thermal shutdown).

---

## What This Guide Does NOT Cover

- It does **not** provide a ready-made firmware file — you build your own.
- It does **not** provide the AES key — you research it yourself (method below).
- It does **not** work on non-EU models (they don't have the limit).
- It does **not** remove the 4 GB file split, thermal limits, or battery limits.

---

## Prerequisites

| Requirement | Details |
|---|---|
| Camera | Panasonic Lumix DMC-G81, EU version, firmware V1.60 |
| USB cable | Direct data cable (not a charge-only cable) |
| Battery | Fully charged (Panasonic requires "fully-charged battery only" for firmware updates) |
| SD card | FAT32, ≤ 32 GB, formatted **in the camera** |
| Computer | macOS, Linux, or Windows with Python 3 |
| Python packages | `pip install pyusb libusb-package` (for USB tools); `pip install unicorn` (for the emulator safety check, recommended) |

---

## The 5 Steps at a Glance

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
| **3** | Build the patched firmware & verify it in the emulator | None (offline) | 30 min |
| **4** | Write one volatile RAM flag to disable the signature check | Low (volatile, reverts on power-off) | 5 min |
| **5** | Flash the patched firmware via the standard SD update route | **Medium** — writes to flash | 10 min |

---

## Step 1: Download the Firmware

1. Go to the Panasonic support website and download the firmware update
   for the **DMC-G81** (or DMC-G80 / DMC-G85 — the firmware is identical):
   - <https://av.jpn.support.panasonic.com/support/global/cs/dsc/download/ index.html>
   - Look for firmware version **1.60** (file: `G81__V16.zip` or similar).
2. Unzip the archive. You will get a file named `G81__V16.bin`
   (76,730,368 bytes).
3. Verify the file is correct:
   ```bash
   python3 tools/lumix_upd.py info G81__V16.bin
   ```
   You should see the module table with 24 entries, model code `MC361`,
   version `1.60`.

> [!NOTE]
> The firmware images for G80, G81, and G85 are **byte-identical**. You can
> use any of the three downloads — they all contain the same `.bin` file.

---

## Step 2: Research Your AES-128 Key

The firmware's program section is encrypted with **AES-128-CBC** using a
**reduced round count** (5 rounds instead of the standard 10). The key is
**not included in this repo** — you must research it yourself.

### Method: Key-Schedule Search in a RAM Dump

The key can be found by scanning a **RAM dump** of the camera for 16-byte
windows that, when used as an AES-128 key, correctly decrypt a known module
(such as `loader1`) and its SHA-256 matches the hash stored in the firmware's
own module table.

**Detailed procedure:**

1. **Get a RAM dump** of your camera (via the USB service mode, using
   `tools/g81_service_read.py` — read-only, or via the service-mode
   `ROM BACKUP` function). The dump should cover the RAM region around
   `0x81DA28D0` / `0x91DA28D0`.
2. **Build the oracle:** From `G81__V16.bin`, extract the module table
   (`tools/lumix_upd.py info`) to get the SHA-256 hash of `loader1`.
3. **Scan:** For every 16-byte window in the dump, try decrypting `loader1`
   with that key (using `tools/g81_codec.py` with 5 rounds) and check if the
   result's SHA-256 matches the oracle. A wrong key cannot match 20+ independent
   vendor checksums.
4. **Verify:** The found key should correctly decrypt **all 20+ modules**
   (loader1–3, program, postboot1–5, OSD, etc.) with SHA-256 matches against
   Panasonic's own directory.

> [!TIP]
> The key is a raw 16-byte value stored in RAM — it is not ASCII text.
> It appears at two mirror locations in the dump.
>
> The scan is computationally expensive (~29.5 million windows for a 472 MB
> dump) but feasible on a modern CPU in a few hours.

**Reference:** The full key-recovery method (oracle construction, exhaustive
scan, cross-check) is documented in
[docs/REVERSE-ENGINEERING-G81.md](REVERSE-ENGINEERING-G81.md).

---

## Step 3: Build & Verify the Custom Firmware

Now you will patch the firmware to disable the `is_eu_limit_active()` function
and build a ready-to-flash `.bin` file.

### 3a. Build the CFW

```bash
python3 tools/g81_build_cfw.py \
    --firmware G81__V16.bin \
    --key <YOUR_32_HEX_KEY> \
    --output G80__V17.bin \
    --verify
```

**What happens:**
1. The tool decrypts the `program` section using your key.
2. It patches **4 bytes** at offset `0x9f4a0`:
   - Original: `10 b5 ff f7` (function prologue)
   - Patched:  `00 20 70 47` (`movs r0, #0; bx lr` — always return 0 = "no EU limit")
3. The modified section is re-encrypted (AES-128-CBC, 5 rounds).
4. The version is bumped to V1.61 (so the camera accepts the update).
5. The outer CRC32 is recomputed.
6. The file is written as `G80__V17.bin`.

### 3b. The Emulator Safety Check (`--verify`)

With `--verify`, the tool runs the patched firmware through a **Unicorn-based
ARM emulator** that simulates the camera's entire firmware-update pipeline:

- **Stock gate test:** Without the RAM bypass, the unsigned firmware is correctly
  **rejected** with error `0x80000065` (unsigned). ✓
- **Bypassed gate test:** With the RAM bypass simulated (`ctx[0x68]=1`), all
  **24 firmware sections** decrypt correctly, and the decrypted program differs
  from stock by **exactly 4 bytes** at the patch location. ✓

> [!IMPORTANT]
> If the emulator check fails, **do not flash**. A failed check means
> something is wrong with your key, your firmware, or the patch. Debug before
> proceeding.

### 3c. Copy to the SD Card

1. Format the SD card **in the camera** (Setup → Format).
2. Copy `G80__V17.bin` to the **root** of the SD card.
3. Ensure it is the **only** `.bin` file on the card.

> [!NOTE]
> The EU G81 looks for `G80__V??.BIN` on the SD card (not `G81__`), because
> the G80/G81/G85 share the same firmware branch.

---

## Step 4: RAM Signature Bypass

The CFW you built is **unsigned** — the camera will reject it unless you
temporarily disable the ECDSA signature check by writing one volatile RAM flag.

> [!WARNING]
> This step writes to the camera's **RAM only** (not flash/EEPROM). It is 100%
> volatile: removing the battery for 10 seconds reverts everything. However,
> you must follow the steps exactly.

### 4a. Enter USB Service Mode

1. Turn the camera **off**.
2. Connect the USB cable to your computer.
3. The camera should enumerate as `VID 04DA, PID 2370` (USB service mode).
4. Verify:
   ```bash
   python3 tools/g81_usb_probe.py
   python3 tools/g81_service_read.py --check
   ```
   Expected: `0x80000000 -> 0x0012`.

### 4b. Read-Only Safety Check (Stage A)

Before writing anything, verify your camera's memory layout matches:

```bash
python3 tools/g81_service_read.py \
    --read 0x00040426 --read 0x00040428 \
    --read 0x01f74dac --read 0x01d9a6cc \
    --out g81-stageA.json
```

Expected on EU G81 V1.60:
- `0x00040426 = 0x0000`
- `0x00040428 = 0x0102` (EU region code — **never write here**)
- `0x01f74dac = 0x0000`
- `0x01d9a6cc = 0x0001`

> [!CAUTION]
> **STOP** if any value differs significantly. Your firmware or memory layout
> does not match, and writing could be dangerous.

### 4c. Disable the ECDSA Check

**Do NOT press the Playback (▶) button yet.** The update prompt only appears
on the first ▶ press per boot cycle, so the bypass must happen first.

```bash
# Safe ACK test first (writes the same value back, changes nothing):
python3 tools/g81_sigbypass.py --noop --yes-write

# Then the real bypass:
python3 tools/g81_sigbypass.py --yes-write
```

The tool will:
1. Read `0x01d9a6cc` (must be `0x0001`).
2. Write `0x0000` to disable the ECDSA check.
3. Read back to verify.
4. Log everything to `GUARD-sigbypass.jsonl`.

If successful, you will see `OK`. The signature check is now disabled.

---

## Step 5: Flash the Firmware via SD Update

> [!WARNING]
> This step writes to the camera's **flash memory**. Do not interrupt power,
> remove the battery, or unplug anything during the update. A power loss during
> flashing can **brick** the camera.

> [!IMPORTANT]
> Before starting Step 5, work through the **[Safe-Flash Protocol](SAFE-FLASH-PROTOCOL.md)**
> — a complete pre-flash safety checklist (Phases A–G) with tickable checkboxes
> that verifies every condition is met before the irreversible write.

### 5a. Disconnect USB (Without Powering Off)

1. **Unplug the USB cable.** Do NOT turn the camera off.
   The volatile RAM flag survives the USB disconnect.

### 5b. Insert the SD Card

1. Insert the SD card with `G80__V17.bin` into the camera.

### 5c. Start the Update

1. Press the **▶ (Playback)** button.
2. The camera should show a firmware update prompt.
3. Confirm "Yes" with `MENU/SET`.
4. A progress bar appears. **Do not touch anything.**
5. When finished, the camera powers off and back on automatically.

### 5d. Verify the Update

1. Check the firmware version in the menu: Setup → Firmware Version.
   It should show **V1.61** (or your custom version).
2. Start a test recording. The timer should show the SD card's remaining time
   (e.g. `3h 22min`) instead of `29:59`.
3. Let the recording run **past 30 minutes** to confirm the limit is gone.

### 5e. Persistence Test (Optional but Recommended)

1. Turn the camera off.
2. Remove the battery for **10 seconds**.
3. Reinsert the battery and turn the camera on.
4. Start a recording — the limit should still be gone (persistent CFW).

---

## Rollback: How to Revert to Stock Firmware

If something goes wrong, or you want to restore the original firmware:

1. Build a "restore" firmware: same as the CFW but with the original bytes
   (`10 b5 ff f7`) at offset `0x9f4a0`, and the version bumped to `0x0161`
   (so the camera accepts it as "newer"):
   ```bash
   python3 tools/g81_build_cfw.py \
       --firmware G81__V16.bin \
       --key <YOUR_KEY> \
       --output G80__V17-restore.bin
   # Then manually hex-patch 0x9f4a0 back to 10 b5 ff f7 in the decoded
   # program before re-encoding, OR use g81_reencode.py with the original
   # program.bin
   ```
2. Flash it using the same RAM-bypass + SD-update procedure.

> [!NOTE]
> The camera's "only accept newer versions" rule means you cannot simply
> re-flash the original `G81__V16.bin` (V1.60 < V1.61). The restore image
> must also advertise V1.61.

---

## Safety Summary

> [!CAUTION]
> - **Never** remove the battery, unplug USB, or power off during a flash.
> - **Never** write to `0x00040428` (the region code) — it can lock your camera.
> - **Always** run the emulator verification (`--verify`) before flashing.
> - **Always** do the Stage A read-only check before any write.
> - **If anything looks wrong: stop.** Power-cycle the camera (remove battery
>   for 10 s) to revert volatile RAM changes.
> - Everything is at **your own risk**. This is an unofficial hobby project,
>   not affiliated with Panasonic.

---

## Tool Reference

| Tool | Purpose | Step |
|---|---|---|
| `lumix_upd.py` | Inspect firmware containers, extract modules | 1 |
| `g81_codec.py` | AES-128-CBC codec (reduced rounds) | 2 |
| `g81_decode.py` | Decode a firmware module | 2 |
| `g81_build_cfw.py` | Build the patched CFW + emulator verify | 3 |
| `emu_g81_verify.py` | Unicorn emulator safety check | 3 |
| `g81_usb_probe.py` | Check USB connection | 4 |
| `g81_service_read.py` | Read RAM (read-only) | 4 |
| `g81_sigbypass.py` | RAM ECDSA signature bypass | 4 |
| `g81_vollsnap.py` | Pre-write snapshot (read-only) | 4 |
| `g81_ram_unlock.py` | Volatile RAM unlock (alternative to CFW) | — |
| `g81_write_probe.py` | Reversible write test | — |
