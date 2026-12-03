# Safe-Flash & Recovery Protocol — LUMIX G81 (G80/G85 share the same firmware branch)

Status: 2026-12-03 · State: **protocol, never executed yet.**
Every step below that writes anything to the camera has, so far, no physical proof.
This document is the attempt to have everything ready before the first flash
that one would need afterwards if something goes wrong.

---

## 0. Principles (at the very top so they cannot be overlooked)

- 🔴 **Do not flash until:** the re-encoder strict test passes byte-for-byte **and** the
  readback hashes are verified against the original hashes **and** the workflow has been
  run once against a throwaway simulation (emulator/virtual installation).
- 🔴 **Never three unknowns at once.** If on the same day the USB transport is rebuilt,
  a new op is tried out, and a patch is applied — stop. One change per session.
- ⚠️ **The camera is the calibration source.** Build every rebuilt file only on the unit
  whose own flash has been read — otherwise the calibration/settings banks of a foreign
  camera sneak in (GM5 precedent from `docs/gm5-policy-zero-package.md`).
- ⚠️ **Attached equipment:** original or phantom power supply, fully charged battery,
  no lens changes, no docking/USB parallel operation during writes.

---

## 1. Preparation

### 1.1 SD card (for the actual SD update route)

- One card, **FAT32** (≤ 32 GB, partition formatted accordingly), **formatted in the camera
  itself** — not on the Mac (the Panasonic procedure explicitly requires camera-side formatting).
- The firmware file sits **alone in the root**, named exactly as Panasonic expects:
  `G81__V16.bin` (from the official ZIP `G81__V16.zip` of the update catalog).
- **Only one** firmware file on the card, no other .bin/.lin files — otherwise the camera
  rejects the update or picks the wrong file.
- Before the first flash, run the card once with the **original** firmware in the root
  (an empty test-update attempt that the camera rejects because the version is identical —
  this only verifies that the camera recognizes the file) before the patched file goes on.

### 1.2 Backups (mandatory, before every write access)

- 🔴 **Untouched original firmware** as .bin (note the SHA-256) — it is the same file
  that will be flashed back after a failure.
- 🔴 **Complete program read of your own camera** — already available:
  `your own complete program read (Op 70)` (9,650 KiB, op `70`, SHA-256
  noted (omitted here)). Without this dump, the basis for rebuilds is
  unusable (calibration/settings banks are device-specific).
- ⚠️ Export/verify the calibration/settings banks separately as soon as the offsets are
  confirmed on the G81. The banks `0x20000–0xA0000` are **byte-for-byte zero** in the read —
  either they live elsewhere or op `70` does not deliver them. Until this is resolved:
  no flash that overwrites a settings bank.

### 1.3 Emergency image / "second slot" if one exists

- 🔴 **Not verified for the G81.** The research repo shows an AHX/S-record factory/recovery
  path **only for the GM1** (`A:\GM1.AHX` / `GM1E.AHX`, S3 records, NOR programming code at
  `0x7bd235f9`). Whether the G81 has the same path is **speculation**.
- To check **before** any flash: is there an `A:\G81*.AHX` pattern in the G81 program?
  (`strings`/search in `the decoded program.bin` and in the RAM dump.) Record the result
  here: `[open — search pending]`
- 🔴 **No hardware recovery path is known for the G81.** No JTAG/UART pad, no ROM loader,
  no second verified boot path. That is why preparation carries so much weight.

---

## 2. Flash sequence — SD update route (primary, the only proven direction)

This is the only route for which the repo owner has documented a **physically verified**
complete flash procedure (GM5 packages). For the G81 the mechanics are the same — **but
the firmware addresses and bank layout are model-specific and unconfirmed.**

1. Battery fully charged (Panasonic explicitly requires "fully-charged battery only"),
   camera off.
2. SD card (with exactly that one .bin in the root) into the camera.
3. Switch the camera on, into **playback mode**.
4. `MENU/SET` → `[Setup]` menu → `[Firmware Version]` → `[Firmware Update]`.
5. Confirm "Yes" with `MENU/SET`. The update starts (progress bar — **not proof of
   success**, only of "still running").
6. **Touch nothing:** no power-off, no battery disconnect, no USB, no lens change,
   do not remove the card. When finished, the camera powers off and back on.
7. Immediately afterwards: check the firmware version — it must exactly match the
   installed version. A different display = failure → section 4 (rollback).

### What the SD route does NOT cover

- 🔴 The SD route is the **native update procedure** and needs intact updater code in the
  flash. It does not rescue the normally patched case if the **program itself** is wrecked.
- 🔴 **The USB service (op `9c`) is not a flash writer.** Op `9c` writes one halfword to
  **RAM** (tested only once, on the GM5). No demonstrated USB flash write exists for the
  G81 or any of the documented cameras. Everything written to the camera over USB is a
  RAM/settings patch — **not a flash replacement**. Concretely: only the SD update route
  flashes.

### Flashing via USB service op-9c — the real, tested sequence (RAM, not flash)

This is the documented way to set the unsigned-update policy value live, one time
(a prerequisite for the package), not to flash firmware.

1. Check the USB transport: PID `04da:2370`, vendor setup bytes OUT `4000000000000000`,
   IN `4000000001000000`, config 1, if/alt 0, bulk OUT `01`, bulk IN `82`, interrupt IN `83`.
2. **Always** maintain the transaction shape (porting doc, section "Establish a read-only
   transport"): OUT setup → send request → IN setup → read the 1-byte response type → IN
   again → full frame **including the type byte**. Check length, sequence/complement,
   status, checksum, terminator. **On error, stop** — do not blindly retry writes.
3. Before every write access, do a control read in **both directions** (read a small window
   forward and backward) and match it against the block read — only when identical may a
   write happen.
4. Op `9c` only with the **original value as guard**: read the value, verify it matches the
   expected original, then write. No blind writes.
5. **Readback is mandatory after every write:** the entire affected 1-KiB block must exactly
   match the intended target state after writing back — only the target bytes may differ,
   otherwise abort.
6. After the RAM write: test the effect live (update-acceptance behavior) **before** a
   package is built. If the test fails → stop, do not entrench the approach.

⚠️ If "USB service as flash writer" is claimed anywhere: for the G81 this is so far
**speculation**. The repo owner states explicitly in `the porting documentation of the
community research`: no demonstrated USB flash write function, no ROM USB boot mode.

---

## 3. Verification

After every flash result (good or bad), at minimum:

- **Firmware version** in the menu against the expected state — any deviation = not installed.
- **Program readback of the installed firmware** via the USB service (op `70`,
  program-relative read) and SHA-256 against the expected targeted installed file —
  complete, not a spot check. The progress bar is not proof; readback is proof.
- ⚠️ Concretely for the stop-limit experiment: patched `program-patched.bin`
  (`the limit-search directory: program-patched.bin`, frame pool @`0x2C6C18/C1C`,
  1799→5999) — after installation, read back the addresses `0x2C6C18` and `0x2C6C1C`
  via op `70` and compare against the patched content. Only these two words are the
  proven difference.
- **Behavior test:** switch the camera on, test-zoom the lens to 6,000 mm with simulated
  assembly (drive to one increment above the old limit) — that the value has changed must
  be visible in behavior, not just in the dump.
- **Sensitive camera functions** in a quick test (take a photo, start a video, menu
  navigation, retrieve Wi-Fi) — a patch that survives the boot cycle but breaks the
  APU/AVCHD paths does not look like a bootloop.

---

## 4. Rollback path in case of a bootloop

Order from cheap to expensive — **do not improvise freely**:

1. **Switch the camera off, do not remove the battery, wait 30 s, switch on again.** Some
   "bootloops" are just a botched first boot after a settings-bank step. Cheapest check,
   no side effects.
2. **Repeat the SD update route with the original firmware.** Format the card (in the
   camera, FAT32), original `G81__V16.bin` in the root, section 2. If the updater code in
   flash is intact, this rolls the program area back to the original state. ⚠️ The repo
   owner verified this on the GM5; for the G81 the return to original is so far **not**
   proven, but it is mechanically the same path as the forward direction.
   🔴 **If the bootloop comes from the updater code itself** (i.e. the code that is supposed
   to accept the .bin is broken), the SD route does **not** help — it requires a working
   program.
2a. **Restore container recipe for v3 (mandatory after a v3 flash):** after the v3 flash
   the camera sits at advertised version 0x0161 (bumped, header @0x1C/0x2BC, two halfwords
   each). The original `G81__V16.bin` advertises 0x0160 — an equal/older version is
   **rejected** (only-newer rule, GX80/NOVA docs lines 168 f.; GX9 native control: current
   version parameter 0x140 → 1.4 header rejected). So restore NOT with the unmodified
   original file, but rather: encode the original payload (the two words 0x2C6C18/0x2C6C1C
   back to 0x0001A5A4 / 0x00015F5E, otherwise byte-for-byte original body) into a container
   with **bumped advertised version 0x0161** — exactly the GM5 precedent pattern
   (same-version reflash via bumped advertised halfwords, physically verified on the GM5
   and the GX80 "Remove NOVA" for 1.2 and 1.3). Name in the repo: `own build directory:
   G81__V17-restore.bin` (not built yet, only when needed). Because of the camera's naming
   convention the file is still named `.bin` in the root.
2b. The flash file is now **v3**: `own build directory: G81__V17-packed.bin`
   (SHA-256 noted (omitted here)) — exact 99:59 constants 0x57E04/0x493AE @0x2C6C18/C1C,
   four header bytes bumped, otherwise byte-for-byte original. The previously referenced
   `program-patched.bin` from `the limit-search directory:` (values 0x5835C/0x4A93E ≈
   100:21/101:49) is **outdated** and is not used; the reference is corrected to
   `the limit-search directory: program-patched-v2.bin` (plaintext) plus the v3 container.
3. **Check via USB service read whether the camera responds at all.** PID `04da:2370`
   enumerated? Does op `38` (settings word read) return a plausible value? If yes: partial
   program readable, diagnosis possible. If no: the USB transport is dead, and with it every
   software route.
4. **The RAM policy route (op `9c`) does not help with a bootloop** — RAM is empty after
   power loss and replaces nothing in flash. Only useful for verification/diagnosis.
5. **AHX/S-record factory path** — the only documented route that on the GM1 programs
   *below* the updater. 🔴 For the G81 **speculation**, not demonstrated. Only the check
   from section 1.3 (`G81*.AHX` pattern in the program?) can open a door here. If the check
   comes up empty: there is no recovery route below the SD route. That must be known
   beforehand, not afterwards.
6. **Last resort (realistically):** a programming service, JTAG/SWD via test pads, or a
   replacement board — all **speculation** for the G81, expensive, with warranty loss and
   no guarantee of success.

⚠️ **Weigh honestly before step 2:** if the cause of the bootloop is unknown and the
updater works, the SD route is the normal way back. If the cause is the **updater**, the
SD route does not improve anything — and wastes time. Step 3 (USB service read) is always
cheap and should precede step 2 whenever deep damage is suspected.

---

## 5. Open uncertainties (honestly maintained)

| Item | Status |
|---|---|
| USB service op `9c` on the G81 (RAM write) | demonstrated only on the GM5, **untested** on the G81 |
| USB service as flash writer | **no proof, speculation** |
| Bank offsets `0x20000/0x40000/0x60000/0x80000` and policy @ `prog+0x9801a` on the G81 | **not proven** — banks zero in the read; disassembly pending |
| AHX/S-record recovery on the G81 | **only proven for the GM1**, G81 pattern check open |
| SD route on the G81 with a patched package | mechanics identical to the GM5 precedent, **but no G81 install proof** |
| Rollback via SD route in a bootloop | plausible, **not proven for the G81** |
| JTAG/test pads/ROM loader G81 | **completely unknown** |

## 6. Sources

- `the community firmware documentation` — service USB protocol,
  transaction shape, "no demonstrated flash writer"
- `the community firmware documentation` — AHX/S-record recovery only on the GM1
- `the community firmware documentation` — GM5 package precedent,
  persistence trap (policy in the RAM shadow **and** in `eep_fix`)
- `the community firmware documentation` — bank reload mechanics
- Panasonic update catalog G80/G81/G85 (G81__V16.bin, 76,474,677 bytes) and the Panasonic
  update procedure (format the SD card in the camera, playback mode, Setup → Firmware Update)
- Project findings: `the limit-search directory:` (stop limit, program-patched.bin),
  `your own complete program read (Op 70)` (reference dump), `docs/key-recovery.md` (AES key)
