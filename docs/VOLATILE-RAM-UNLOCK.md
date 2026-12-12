# Lifting the 29:59 Recording Limit on a Lumix G81 (Volatile RAM Flag)

> [!WARNING]
> **Disclaimer / No Liability:** This is an unofficial hobby experiment, not affiliated with Panasonic. It writes to the camera's volatile RAM over a vendor USB service interface (`04DA:2370`). The authors take **no liability** for any damage, data loss, voided warranty, or bricked hardware. Run everything strictly at your own risk, only on hardware you own. Tested on one EU-region DMC-G81 (`0x00040428 = 0x0102`), firmware **V1.60**. Other firmware versions or regions may use different addresses — **stop immediately if any read-only check differs**.

## 1. What It Does (and Does Not)

- Sets **one 16-bit volatile RAM flag**: `0x01f74dac` from `0x0000` to `0x0001`.
- **Observed result on the test camera:**
  - After unplugging USB (without powering off), the display shows the SD card's remaining time (e.g., `3h 22min`) instead of `29:59`.
  - A real video recording continued **past 30 minutes** without stopping.
- **100 % volatile:** Nothing is written to flash memory, EEPROM, or the SD card. Powering off and removing the battery for ~10 seconds reverts `0x01f74dac` to `0x0000` (and `29:59` returns). You must repeat the unlock after each power cycle.
- **Untouched limits:** 4 GB filesystem file splitting, thermal shutdown, battery capacity, and SD card space remain unchanged.

## 2. Requirements

- Lumix DMC-G81 (EU model, firmware **V1.60**; enumerates over USB as `DMC-G80`)
- Battery ≥ 50 % or AC adapter, plus a formatted SD card
- Direct USB **data** cable (not charge-only; avoid unstable hubs)
- Python 3 with `pyusb` and `libusb-package` (works on macOS, Linux, and Windows):
  ```bash
  python3 -m pip install --user pyusb libusb-package
  ```
- Camera booted into **USB service mode** (`VID 04DA`, `PID 2370`):
  - Normal PC / Mass-Storage mode enumerates as `04DA:2372` and will **not** work.
  - Check with `python3 tools/g81_usb_probe.py` before running any read/write tool.

## 3. USB Service Protocol (Summary)

Vendor bulk interface (`04DA:2370`, typically `OUT 0x01` / `IN 0x82`) using 16-byte frames (`op 0x9B` read, `0x9C` write) and 1030-byte block frames (`op 0x5C` 1 KiB block read). Before every bulk transfer, a vendor control request (`bmRequestType 0x40`, `bRequest 0`, `wValue 0`, `wIndex 0` for OUT / `1` for IN) is sent. See `tools/g81_service_read.py` and `tools/g81_write_probe.py` for the implementation.

## 4. Step-by-Step Procedure (Do Not Skip Steps)

### Stage A — Read-Only Verification (`0x9B`, 0 % Write Risk)

1. Connect the camera in USB service mode (`04DA:2370`) and verify:
   ```bash
   python3 tools/g81_usb_probe.py
   python3 tools/g81_service_read.py --check
   ```
   Expected `--check` output: `OK  read test 0x80000000 -> 0x0012`.

2. Read the 7 reference addresses (strictly read-only):
   ```bash
   python3 tools/g81_service_read.py \
     --read 0x00040426 --read 0x80040426 \
     --read 0x00040428 --read 0x01f74dac \
     --read 0x01d9c51c --read 0x01d9c520 --read 0x01d9c524 \
     --out g81-stageA-readonly.json
   ```
   Expected on EU G81 V1.60:
   - `0x00040426 = 0x0000`, `0x80040426 = 0x0000`
   - `0x00040428 = 0x0102` (EU model/region code — **never write here**)
   - `0x01f74dac = 0x0000` (target volatile recording-limit flag)
   - `0x01d9c51c = 0x0000`, `0x01d9c520 = 0x0001`, `0x01d9c524 = 0x0001`

   **STOP immediately if `0x01f74dac` is not `0x0000` or the values differ significantly** — your firmware version or memory layout does not match.

3. Unplug USB, power-cycle the camera cleanly, and verify normal boot.

### Stage B — Snapshot & Single Volatile RAM Write (`0x9C`)

4. Reconnect in USB service mode and take a read-only 4-block (4 KiB) baseline snapshot:
   ```bash
   python3 tools/g81_vollsnap.py --out g81-pre-unlock-snapshot.json
   ```
   Expected: `OK 4 blocks x 1024 B, 0 errors`.

5. Run a **no-op ACK test** (reads `0x01f74dac` and writes the exact same `0x0000` back — changes nothing):
   ```bash
   python3 tools/g81_ram_unlock.py --noop --yes-write
   ```
   Must log `ok: true` and print `OK`.

6. Set the single volatile flag (`0x01f74dac`: `0x0000 -> 0x0001`):
   ```bash
   python3 tools/g81_ram_unlock.py --yes-write
   ```
   The tool verifies `before == 0x0000`, writes `0x0001`, immediately reads back `0x0001`, and appends both steps to `GUARD-ram-unlock.jsonl`.

7. **Unplug the USB cable without powering off.** Check the camera screen: the recording timer should show the SD card's remaining time (e.g. `3h 22min`) instead of `29:59`.

8. **Verify with a > 30-minute test recording** (tripod, static scene, AC power or full battery).

9. **Revert:** Power off the camera, remove the battery for ~10 seconds, reinsert, and boot normally. Optionally re-read `0x01f74dac` via `0x9B` to confirm it returned to `0x0000`.

### Recovery If USB Stalls

- If a service-mode USB session becomes unresponsive, run `python3 tools/g81_usb_reset.py` or unplug USB and remove the battery for ~10 seconds.

## 5. Hard Safety Rules

- Write **only** to `0x01f74dac` (enforced by whitelist in `tools/g81_ram_unlock.py`).
- **Never** write to `0x00040428` (model/region code) or any EEPROM-shadow range (`0x00040000`–`0x00048FFF` / `0x80040000`–`0x80048FFF`, hard-blocked in `tools/g81_write_probe.py`).
- Always read the old value first, read back immediately after writing, and log every write.
- Stop and power-cycle on any unexpected value, checksum error, timeout, or display anomaly.

## 6. Guidance for AI Agents

- A human must place the camera in service mode, verify battery ≥ 50 %, unplug USB, and perform the power-cycle.
- The agent must run Stage A read-only checks and `tools/g81_vollsnap.py` first, show the output to the user, and wait for **explicit approval** before running `--noop` or `--yes-write`.
- The agent must halt immediately on any unexpected address value instead of guessing alternate addresses.
