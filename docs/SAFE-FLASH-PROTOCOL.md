# Safe-Flash Protocol — Pre-Flash Safety Checklist for the Lumix G81

> [!IMPORTANT]
> This protocol must be completed **in full before every flash**. Each item
> has a checkbox that must be ticked. If **any** item fails, **do not flash** —
> debug the issue first. The protocol is designed so that by the time you
> press "Yes" on the camera's firmware update screen, the risk of bricking
> is as low as it can reasonably be.

---

## Why This Protocol Exists

Flashing custom firmware writes to the camera's **NAND flash memory**. If the
written data is corrupt, the wrong version, or the update is interrupted, the
camera may not boot ("brick"). There is **no known hardware recovery path**
for the G81 (no JTAG, no ROM loader, no second boot slot).

This protocol verifies — **before** the irreversible write — that:

1. Your firmware source file is authentic and uncorrupted.
2. Your AES key is correct (all module SHA-256 hashes match).
3. The CFW patch is exactly 4 bytes at the right location (nothing else changed).
4. The emulator confirms the CFW passes the full 24-section update pipeline.
5. The camera's RAM state matches the expected EU G81 V1.60 values.
6. The SD card is correctly prepared (right filesystem, right filename, only one `.bin`).
7. Power, battery, and environmental conditions are safe for a ~5-minute write.

---

## Phase A: File & Key Verification (Offline, Before Touching the Camera)

### A1. Firmware Source

> [!CHECK] **Firmware file is the official Panasonic download**
>
> ```bash
> python3 tools/lumix_upd.py info G81__V16.bin
> ```
>
> Verify in the output:
> - [ ] Magic: `UPD\0` at offset `0x000` and `0x2A0`
> - [ ] Model code: `MC361`
> - [ ] Version: `1.60`
> - [ ] Module count: `24` entries
> - [ ] File size: `76,730,368` bytes
> - [ ] Outer CRC32: **valid** (no "CRC mismatch" warning)

### A2. AES Key Correctness

> [!CHECK] **Key decrypts all modules with matching SHA-256**
>
> ```bash
> # Decode each module and check SHA-256 against the module table:
> python3 tools/g81_decode.py G81__V16.bin --key <YOUR_KEY> --module program --out program.bin
> python3 tools/g81_decode.py G81__V16.bin --key <YOUR_KEY> --module loader1 --out loader1.bin
> ```
>
> - [ ] `program.bin` SHA-256 matches the hash in the module table
> - [ ] `loader1.bin` SHA-256 matches
> - [ ] At least 5 more modules match (loader2, loader3, postboot1–3, etc.)
> - [ ] No "SHA-256 mismatch" error for any tested module

> [!WARNING]
> If **any** module fails the SHA-256 check, your key is wrong or your
> firmware is not V1.60 EU. **Do not proceed.** Re-research the key.

---

## Phase B: CFW Build & Emulator Verification (Offline)

### B1. Build the CFW

> [!CHECK] **CFW builds successfully with `--verify`**
>
> ```bash
> python3 tools/g81_build_cfw.py \
>     --firmware G81__V16.bin \
>     --key <YOUR_KEY> \
>     --output G80__V17.bin \
>     --verify
> ```
>
> Verify in the output:
> - [ ] "SHA-256 verified ✓" (program section matches)
> - [ ] "Patched 4 bytes at 0x9f4a0" — confirms the patch location
> - [ ] "Re-encryption boundary verified ✓"
> - [ ] Output file written: `G80__V17.bin` (76,730,368 bytes)

### B2. Emulator: Stock Gate Rejection

> [!CHECK] **Unsigned CFW is correctly rejected without the bypass**
>
> The emulator output should show:
> - [ ] `[stock-gate-closed] r0=0x80000065` — unsigned firmware rejected ✓
> - [ ] Checkpoint `0x80181f62(unsigned_hard_error)` present
> - [ ] `ecdsa_calls=0` (signature check never reached)

### B3. Emulator: Bypassed Gate Success

> [!CHECK] **With the RAM bypass simulated, all 24 sections decrypt correctly**
>
> The emulator output should show:
> - [ ] `[bypassed-ctx68=1] r0=0x00000000` — update accepted ✓
> - [ ] `sec_iters=24` — all 24 sections processed
> - [ ] `progress_tail` ends with `(3, 100, 100)` — section 3 (program) at 100%
> - [ ] "Decrypted program differs by exactly 4 bytes at 0x9f4a0" ✓
> - [ ] "CFW VERIFICATION PASSED" printed

> [!CAUTION]
> If the emulator check fails, **do not flash**. A failed check means
> something is wrong with your key, your firmware, or the patch. Re-check
> everything from Phase A.

### B4. File Integrity

> [!CHECK] **Output file has the correct size and a recorded SHA-256**
>
> - [ ] `G80__V17.bin` is exactly `76,730,368` bytes
> - [ ] SHA-256 of the file is recorded (save it for post-flash verification)
> - [ ] CRC32 at offset `0x40` matches the recomputed value

---

## Phase C: Camera State Verification (Read-Only, Before Any Write)

### C1. USB Connection

> [!CHECK] **Camera is in USB service mode and responds**
>
> ```bash
> python3 tools/g81_usb_probe.py
> python3 tools/g81_service_read.py --check
> ```
>
> - [ ] USB device: `VID 04DA, PID 2370`
> - [ ] `--check` returns: `0x80000000 -> 0x0012`
> - [ ] Endpoints: `OUT 0x01`, `IN 0x82`

### C2. RAM State Matches Expected Values

> [!CHECK] **All 8 reference addresses match the expected EU G81 V1.60 values**
>
> ```bash
> python3 tools/g81_service_read.py \
>     --read 0x00040426 --read 0x80040426 \
>     --read 0x00040428 --read 0x01f74dac \
>     --read 0x01d9c51c --read 0x01d9c520 --read 0x01d9c524 \
>     --read 0x01d9a6cc \
>     --out g81-stageA-readonly.json
> ```
>
> Expected values:
>
> | Address | Expected | Check |
> |---|---|---|
> | `0x00040426` | `0x0000` | [ ] |
> | `0x80040426` | `0x0000` | [ ] |
> | `0x00040428` | `0x0102` (EU) | [ ] |
> | `0x01f74dac` | `0x0000` | [ ] |
> | `0x01d9c51c` | `0x0000` | [ ] |
> | `0x01d9c520` | `0x0001` | [ ] |
> | `0x01d9c524` | `0x0001` | [ ] |
> | `0x01d9a6cc` | `0x0001` | [ ] |

> [!CAUTION]
> **STOP if any value differs.** Your firmware version, region, or memory
> layout does not match. Writing to an unexpected memory layout can brick
> the camera. Do not proceed until you understand why the values differ.

### C3. Pre-Write Snapshot

> [!CHECK] **A 1 KiB block snapshot is saved (for diagnostics if needed)**
>
> ```bash
> python3 tools/g81_vollsnap.py --out g81-pre-flash-snapshot.json
> ```
>
> - [ ] Snapshot file created, 0 errors
> - [ ] Keep this file — it is your "before" state for comparison

---

## Phase D: RAM Signature Bypass (Volatile Write)

### D1. No-Op ACK Test

> [!CHECK] **The camera accepts a write operation (safe test, changes nothing)**
>
> ```bash
> python3 tools/g81_sigbypass.py --noop --yes-write
> ```
>
> - [ ] Output: `OK (noop — no change)`
> - [ ] `GUARD-sigbypass.jsonl` contains a `sigbypass-pre` and `sigbypass-post` entry
> - [ ] `before == after == 0x0001` (value unchanged)

### D2. Real Bypass

> [!CHECK] **ECDSA signature check is disabled**
>
> ```bash
> python3 tools/g81_sigbypass.py --yes-write
> ```
>
> - [ ] Output: `OK`
> - [ ] `before == 0x0001`, `after == 0x0000`
> - [ ] `GUARD-sigbypass.jsonl` logs the write
> - [ ] Read-back confirms `0x01d9a6cc == 0x0000`

> [!WARNING]
> **Do NOT press the ▶ (Playback) button yet.** The bypass must be active
> when the update prompt appears. The prompt only triggers on the first ▶
> press per boot cycle.

---

## Phase E: Physical & Environmental Readiness

> [!CHECK] **Conditions are safe for a 5-minute non-interruptible write**
>
> - [ ] Battery is **fully charged** (> 80%, or AC adapter connected)
> - [ ] No lens changes, no docking, no USB parallel operation
> - [ ] SD card is formatted **in the camera** (FAT32, ≤ 32 GB)
> - [ ] SD card root contains **exactly one** `.bin` file: `G80__V17.bin`
> - [ ] No other `.bin` / `.lin` files on the SD card
> - [ ] Camera is on a stable surface (will not be bumped)
> - [ ] No risk of power outage (not on a circuit prone to tripping)
> - [ ] USB cable is **unplugged** (the bypass is in RAM; USB is no longer needed)

---

## Phase F: Flash — The Irreversible Step

> [!CAUTION]
> From this point on, **do not touch the camera** — no power-off, no
> battery removal, no USB, no lens change, no SD removal — until the
> camera restarts on its own.

### F1. Insert SD Card

- [ ] SD card with `G80__V17.bin` inserted into the camera

### F2. Trigger the Update

- [ ] Press **▶ (Playback)** — the update prompt appears
- [ ] Confirm "Yes" with `MENU/SET`
- [ ] Progress bar is visible and moving

### F3. Wait

- [ ] Camera powers off and back on **automatically**
- [ ] No yellow "!" error on the display

> [!WARNING]
> A yellow "!" after the update means the flash **failed**. Do not power
> off immediately — try the rollback procedure (see below). If the camera
> boots to the menu, you can still attempt a re-flash.

---

## Phase G: Post-Flash Verification

### G1. Firmware Version

- [ ] Menu → Setup → Firmware Version shows **V1.61** (or your custom version)

### G2. Recording Test

- [ ] Start a video recording
- [ ] Timer shows SD card remaining time (e.g. `3h 22min`) — **not** `29:59`
- [ ] Recording runs **past 30 minutes** without stopping

### G3. Persistence Test (Critical — Confirms It's Permanent)

- [ ] Turn camera off
- [ ] Remove battery for **10 seconds**
- [ ] Reinsert battery, turn camera on
- [ ] Start a recording — limit is **still gone**

> [!NOTE]
> If the limit returns after the battery-out test, the CFW did not persist
> (the volatile RAM unlock was active instead). Re-check that your CFW file
> has the version bump (`0x0161` at `0x1C`) and the patch bytes (`00 20 70 47`
> at `0x9f4a0` in the decoded program).

### G4. Camera Functions Quick Test

- [ ] Take a photo — works
- [ ] Menu navigation — works
- [ ] Wi-Fi — works (if used)
- [ ] No bootloop, no crash, no anomaly

---

## Rollback Procedure (If Something Goes Wrong)

### If the camera shows a yellow "!" after flash:

1. **Do not panic.** The yellow "!" means the update was rejected or failed,
   but the camera may still boot.
2. Try: switch off, wait 30 s, switch on again. Some "failed" updates are just
   a botched first boot.
3. If the camera boots to the menu: build a **restore image** (same as the
   CFW but with the original bytes `10 b5 ff f7` at offset `0x9f4a0`, version
   still bumped to `0x0161`), and re-flash it using the same bypass + SD
   update procedure.

### If the camera does not boot (bootloop):

1. Remove the battery, wait 30 s, reinsert, try again.
2. If it still loops: check whether the USB service mode still responds:
   ```bash
   python3 tools/g81_usb_probe.py
   ```
3. If USB responds: read back the program area (op `0x70`) and compare
   against the expected CFW content. If the flash is corrupted, a re-flash
   with a known-good image is the only software recovery path.
4. If USB does **not** respond: the boot code itself may be damaged. There
   is no known hardware recovery path for the G81. A professional repair
   service or replacement board would be required.

> [!IMPORTANT]
> The "only accept newer versions" rule means you cannot simply re-flash the
> original `G81__V16.bin` (V1.60 < V1.61). Any restore image must advertise
> version `0x0161`.

---

## Summary Checklist (Print This)

```
PHASE A — File & Key:
  [ ] A1  Firmware is official, 76,730,368 B, MC361, V1.60, CRC valid
  [ ] A2  Key decrypts 6+ modules with matching SHA-256

PHASE B — CFW Build & Emulator:
  [ ] B1  CFW builds, SHA-256 verified, 4-byte patch confirmed
  [ ] B2  Emulator: stock gate rejects with 0x80000065
  [ ] B3  Emulator: bypassed gate, 24 sections, only 4 bytes differ
  [ ] B4  Output file is 76,730,368 B, SHA-256 recorded

PHASE C — Camera State:
  [ ] C1  USB service mode responds (04DA:2370, check OK)
  [ ] C2  All 8 RAM reference values match expected
  [ ] C3  Pre-write snapshot saved

PHASE D — RAM Bypass:
  [ ] D1  No-op ACK test: OK, value unchanged
  [ ] D2  Bypass: 0x01d9a6cc = 0x0001 → 0x0000, read-back confirmed

PHASE E — Environment:
  [ ] E   Battery > 80%, SD formatted in camera, one .bin, stable surface

PHASE F — Flash:
  [ ] F1  SD card inserted
  [ ] F2  ▶ pressed, "Yes" confirmed, progress visible
  [ ] F3  Camera restarted automatically, no yellow "!"

PHASE G — Post-Flash:
  [ ] G1  Firmware version shows V1.61
  [ ] G2  Recording > 30 min without stopping
  [ ] G3  Limit gone after battery-out (persistent)
  [ ] G4  All camera functions working
```

---

> **When all checkboxes are ticked, the flash is as safe as it can be.**
> The remaining risk is inherent to any firmware modification and cannot
> be eliminated — only minimized through this protocol.
