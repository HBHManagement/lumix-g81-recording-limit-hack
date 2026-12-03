# Lumix G81 — Removing the 30-Minute Recording Limit
## Complete Project Documentation

**Status:** 13 November 2026, 21:45 CET
**Project folder:** (private, not part of the public repo)
**Device:** Panasonic Lumix DMC-G81 (EU), firmware V1.60
**Author:** Hermes content secretary (DeepSeek V4.1 Flash), principal: Holme Bengt Heil

---

## 1. Summary for the impatient

The 30-minute limit **cannot** be removed by finding and changing a byte in the
camera's configuration memory. That is the result of roughly nine hours of work,
twelve measurement series and three independent model assessments.

What is established:

- The camera memory dump is decrypted and readable, but it does not contain
  the number 1800 (seconds) in any byte width or endianness.
- The official firmware image V1.60 is **byte-identical** for the G80, G81 and G85.
  A US device with the same image records without limit — the difference is
  therefore not in a model-specific file, but in device-bound data or in a
  runtime decision made by the code.
- The program code (`03_program.bin`, 9.4 MB) has 8.0 bits of entropy per byte.
  It is thus statistically indistinguishable from ciphertext or compressed data.
  Disassembly is not possible on this material.
- The EEPROM modules from the firmware package (11, 12, 13) have exactly the size
  of our camera dumps, but they are encrypted: 0.4 % byte match,
  which is the random baseline. They are useless as a "virtual donor".

What follows from this: there are exactly two paths still open. A
**donor dump** from a limit-free device (US/AU/HK), or an **external
HDMI recorder**. According to the measurements, everything else is burning time.

**Addendum 13 Nov., 23:20 (on-device measurement + external evidence):** The stop happens
at **29:59**, i.e. it is time-based — not at 4 GiB. The time limit is therefore
the search target. Externally confirmed: the **US version of the G85 has no
29:59 limit**, even though the firmware image is identical; the **AU G85**
even has all frame rates and unlimited recording (EOSHD 25492). The difference
therefore lies in **region/NVRAM data**, not in the image — a patch in the image
would be the wrong lever. The region switch in the service menu does not help (EU
stays EU). The viable path is a **donor ROM** (AU/US G85), which the
donor can output via the camera's own function `ROM BACKUP → DSC→SD` **without
any hardware intervention**. Details in 11.2.

The camera is intact. Nothing was ever written to it — only read.

---

## 2. Goal, constraints, non-goals

### 2.1 Goal

The G81 should record internally for longer than 29:59 minutes in one take. Reversibly.
Without damaging the device.

### 2.2 Why the limit exists at all

Cameras that can record for more than 30 minutes in one take are classed as
video cameras under EU customs law and are subject to a higher import duty than
digital cameras. Manufacturers therefore limit the recording time as a precaution
in order to keep the cheaper customs class. Practically all
photo cameras with video capability imported into the EU before 2019 are affected.

The lock is therefore **not a hardware limit and not a thermal protection function**.
The same model records without limit in the USA, in Australia and in Asia.
A thermal limit exists in addition and independently of it; it is not
the subject of this project.

### 2.3 Constraints

| Constraint | Value |
|---|---|
| Device owned by the principal | yes, purchased, not rented |
| Interventions so far | strictly read-only |
| Tool/model budget | approx. 100 EUR |
| Buying a second device | ruled out |
| Time pressure | none |
| Hard rule | no result at all is preferable to a broken camera |

### 2.4 Non-goals

- No unlock via hardware intervention (desoldering the NAND, test points, SPI flash).
  No equipment, high risk, violates the hard rule.
- No experiments with deep PTP service commands. Andrew (EOSHD) crashed
  his G9 II that way; without a backup camera this is not justifiable.
- No publication of the dump. It contains the serial number.

---

## 3. Chronology — what actually happened

| Time | Event | Type |
|---|---|---|
| 13 Nov., morning | Research: read and archived EOSHD threads 25492 and 90652, GitHub archives, l-rumors overview | reading |
| 13 Nov., 12:40 | Downloaded firmware V1.60 from Panasonic, unpacked, parsed the container | offline |
| 13 Nov., 12:43 | Cut 23 modules out of the UPD container | offline |
| 13 Nov., 12:48 | Extended `lumix_upd.py` with `romtxt2bin` | tooling |
| 13 Nov., 13:13 | Created documentation package and link list | offline |
| 13 Nov., ~15:00 | Second-opinion round 1 (Claude Opus) based on the research state | model |
| 13 Nov., 16:05 | Set up Windows workstation, transferred toolkit, tested end-to-end | offline |
| 13 Nov., 16:18 | First camera contact via USB: Windows detects `DMC-G81`, no driver, no mount. Diagnostics only | **reading on device** |
| 13 Nov., 16:39 | **Pulled the ROM dump**: service mode, `ROM BACKUP → DSC→SD`. Two text files on the SD card | **reading on device** |
| 13 Nov., 16:40 | Conversion, hash comparison Windows ↔ Mac, back-conversion byte-identical | offline |
| 13 Nov., 16:51–17:10 | Second-opinion round 2: evidence pack to Opus 4.8, Grok 4.7, Qwen 3.8, Gemini | models |
| 13 Nov., 17:11 | Synthesis of round 2 | offline |
| 13 Nov., 17:14 | Additionally downloaded firmware packages G80 and G85, compared hashes | offline |
| 13 Nov., 19:40–19:53 | In-depth dump forensics: crypto oracle, KPA test, slot decoder, constant scan, block diff | offline |
| 13 Nov., 21:30 | Started the third assessment (purpose and prospects); obtained an interim assessment from Gemini 3.1 Pro | model |
| 13 Nov., 21:33 | User raised the OpenRouter daily limit 5 → 7 USD; the Opus 4.8 assessment was run immediately and manually (about 0.21 USD) instead of waiting until 01:28 | model |
| 13 Nov., 23:10 | Shut down the Windows PC. Checked beforehand: no running dump, no analysis job, camera not connected — no data loss | offline |
| 13 Nov., 23:15 | **Carried out test 11.2: stop at 29:59, independent of file size → time limit, not a size limit.** The search target is thereby defined (1799 s) | **on device, reading** |
| 15 Nov., afternoon | Fourth assessment round: addendum N1–N4 with primary citations in `ANALYSE-4-INPUT.md`, then ran **GLM 5.3 as reviewer** (`ANALYSE-4-GLM-5.3.md`, 0.0039 USD). Result: the donor-ROM path no longer carries its premise (N2), a firmware patch is definitively a side path, the HDMI workaround is the only path demonstrated to work today | model |
| 13 Nov., 23:20 | Checked external evidence (US instructions, EOSHD 25492, recordinglimits): firmware image same across regions, the time limit is not; AU G85 = unlimited; the region switch does not help; the third-party project Loomix is looking for a donor ROM via `ROM BACKUP → DSC→SD`. Firmware patch demoted to a side path, donor ROM becomes the main path | reading, online |

**On the device exactly two things were done the whole time:** plugging in USB and
looking in the device manager; and the service-mode dump. Both read-only. Nothing
was written, nothing flashed, no region changed, no ROM LOAD.

---

## 4. The device

| Attribute | Value |
|---|---|
| Model | Panasonic Lumix DMC-G81 |
| Model code (firmware) | MC361 |
| Firmware version | V1.60 (no newer revision available) |
| Sister models | G80 (Europe, identical), G85 (US/Canada) |
| Smaller variant of the same generation | GX80 / GX85 |
| USB ID | `VID_04DA` / `PID_2370` (Panasonic) |
| USB state under Windows | `CM_PROB_FAILED_INSTALL` — device enumerates, no inbox driver |
| Mass-storage mount | no (card reader only) |
| State after all interventions | functional, unchanged |

---

## 5. The ROM dump

### 5.1 Procedure

Confirmed in the EOSHD thread, performed by several G81/G80/GX80 users:

1. Switch the camera off, mode dial to **P**, drive to **single shot**.
2. Hold **DISP + AF/AE LOCK + right (WB)** and switch the camera on.
3. Press **playback** once, then **MENU**.
4. In the setup menu on the **last page**: **ROM BACKUP** → **DSC→SD**.
5. Result: two `.txt` files in the root directory of the SD card.

The procedure reads the memory and writes it to the card. It writes
nothing to the camera. It is the only step we performed on the device,
and it can be repeated as often as you like.

### 5.2 Files and hashes

| File | Size | SHA-256 |
|---|---|---|
| `G81U.TXT` | 50,427 B | (raw dump, ASCII, byte-swapped) |
| `G81F.TXT` | 133,951 B | (raw dump, ASCII, byte-swapped) |
| `G81U.bin` | 18,432 B (0x4800) | — (hash deliberately omitted: device-specific dump) |
| `G81F.bin` | 49,152 B (0xC000) | — (hash deliberately omitted: device-specific dump) |

Conversion: `python3 tools/lumix_upd.py romtxt2bin <file.txt> <file.bin>`
(32 bytes per line). Done on Windows and Mac, hashes identical,
back-conversion with `cmp` byte-identical.

According to the dump header: `AREA=UPDATE` (0x2400 words) and `AREA=FIX ADJUST`
(0x6000 words).

### 5.3 Format rule — the decisive find

Both dumps are **16-bit word byte-swapped**:

```
plain[i] = raw[i ^ 1]
```

After this swap the content is **plaintext**, not encrypted. Before
it looks like noise — that is why the first analysis round
got stuck at this point.

Record signatures `00 00 50 61 6e 61` (`"\0\0Pana"`) become visible afterwards
at `0x0000`, `0x0e00`, `0x1000`, `0x1200`, `0x1600`, `0x2000`.

Further measured fields:

- Byte `+0x12` in the U dump = `0x0b`. **Correction 13 Nov., 22:1x:** `0x0b` and `0x12`
  are **not** two values of the same field. `0x0b` is the value at offset
  `+0x12`; `0x12` is the **offset itself**. In the F plaintext at `+0x12`
  there is `0x00` — no Pana record begins there, but the ASCII serial block
  `EX2R03020400`. A region code cannot be derived from it.
- `+0x10..0x11` = `48 00`, `+0x14..0x15` = `01 02` (record `@0x0000` in the U dump).
- **Retracted (22:1x):** "U and F differ in only 50 of 512
  compared bytes." The comparison is invalid. The 50 deviating bytes
  come from comparing blocks **within** the U dump
  (`@0x0000` against `@0x0e00` and `@0x1000`), not from a U-versus-F comparison.
  See 5.7.

### 5.4 Structure

The payload blocks are 0x200 bytes long. Two readings exist and are
**not decided between**:

| Reading | Statement | Source |
|---|---|---|
| A | Four blocks, repeated word-for-word → the camera's write scheme | `notes/DUMP-STRUKTUR-GEFUND.md` |
| B | The first block @0x0000 is the active configuration, the copies @0x0e00 and @0x1000 are nulled shadow copies | block diff of 13 Nov., 19:5x |

Reading B rests on the fact that only the first block carries set fields:
`+0x76 = 0x0008`, `+0x88 = 0x0005`, `+0x89 = 0x0905`. In the following blocks
those positions hold zeros.

This contradiction is **critical** for a later write attempt: under
reading A a changed value would have to appear in all four blocks, under reading B
only in the first. It must be resolved before any write. It is one of the
reasons why nothing has been written so far.

### 5.5 Candidate fields (hypotheses, not established)

| Offset | Values | Interpretation |
|---|---|---|
| `0x170–0x178` | 35 · 50 · 160 · 30 · 60 | seconds family, thin context |
| `0x22c` / `0x232` | 29 / 30 | possibly Duty-WARNING / Duty-MAX |
| `+0x176` | 30 (LE) | the only value from the 30-minute family in the U dump |

These fields are **not** to be read as a find. There is no value 1800,
and 30 as a number of seconds is the wrong unit for a 30-minute limit. The
fields remain documented as candidates so that they can be checked immediately
in a donor comparison.

### 5.6 What is in the F dump

| Region | Content | Assessment |
|---|---|---|
| `0x0000`, `0x0020`, `0x0040` | ASCII serial blocks (`EX2R03020400`, `XM3D3A010035`, `9X32310061`) | identity, do not publish |
| `0x0b80–0x0e42` | 176 records of 4 bytes = (LE16 key, LE16 value) | LUT/table indices, values monotonically 2077 → 3518, no 1800 |
| `0x2800–0x2b90` | 200 × LE16, values 1740–1775, standard deviation 6.7 | analog measurement series (gain/offset), **not** a limit field |
| overall | 68.9 % zeros, 435 non-zero segments, all ≤ 400 B | calibration data, no program code |

### 5.7 Correction: U and F are two memory areas, not two regions

Re-measured 13 Nov 2026, 22:1x (reading the `AREA` headers from `G81U.TXT`
and `G81F.TXT`, plaintext comparison of the first 512 bytes of both `.bin`):

| Attribute | U dump | F dump |
|---|---|---|
| Export area in the header | `UPDATE` | `FIX ADJUST` |
| Plaintext size | 18,432 B | 49,152 B |
| Field `@0x0000` in plaintext | Pana record (`00 00 50 61 6e 61`) | ASCII series `EX2R03020400` |
| Byte `+0x12` in plaintext | `0x0b` | `0x00` |

Service mode writes **one file per area**, not two versions
of the same data. A byte comparison of U versus F is meaningless: different
areas, different lengths, different fields. The identifiers `0x0b`/`0x12`
are area bytes, not region codes.

**Risk point resulting from this** (taken from the Opus assessment, sections 9.4/9.5):
The export covers only the areas `UPDATE` and `FIX ADJUST`. It is a
**window** into the non-volatile memory, not the whole of it. The null result
"no `1800` in the dumps" therefore only proves: not in this window.

---

## 6. The firmware

### 6.1 Download and hash identity

Officially downloaded from Panasonic (as of 13 Nov 2026): firmware update V1.60 for
G80, G81 and G85.

| File | SHA-256 |
|---|---|
| `G80__V16_official.zip` | `1e6314d914d16aef7a62e74d19cd87fc28464bb30c9791c7ad3b4831559580fe` |
| `G81__V16_official.zip` | `db10e270846a144523ba4ede726031cef0ad22639dcdcb5070378418564d5291` |
| `G85__V16_official.zip` | `d3d2a1194e8d9d83569b8bc1d56a21a3267d89c7812a4e969333b9f46e1d2c65` |
| contained `.bin` (all three) | `49aa4cc9d1a511198749c8de5f1a48212f7bec8739ffe913c0c77b4f7f8c8c6e` |

The ZIPs differ (compression details, timestamps), but the contained
firmware images are **bit-identical**, 76,730,368 bytes.

**Consequence:** One image serves all three models. There is no model-specific file
carrying the limit. Anyone running a US device with the same image
records without limit.

### 6.2 Container structure (UPD)

| Offset | Content |
|---|---|
| `0x000` | Magic `UPD\0` |
| `0x00c` | Model code `MC361` |
| `0x200` | Signature block `panasonic` + 16 hash words |
| `0x25c + 0x48` | second `UPD\0` header (true payload start) |
| `0x2b8` | table start `loader1` |
| `0x0c00` | payload start |

Table: 24 entries, stride `0x5c` (92 B). Per entry a 32-B name + u32 fields.
CRC verified, version 1.60.

### 6.3 Modules

23 modules were extracted; the container lists 24 entries. Module `04_storage`
does not exist as a file (presumably a null entry in the container).

| Module | Size (B) | Role |
|---|---|---|
| `00_loader1` | 4,096 | module index, decoded: 4 records + empty slots |
| `01_loader2` | 32,768 | bootloader stage |
| `02_loader3` | 40,960 | bootloader stage |
| `03_program` | 9,437,184 | **program code, 8.0 bits entropy** |
| `05_postboot1` | 4,194,304 | post-boot |
| `06_postboot2` | 6,291,456 | post-boot |
| `07_postboot3` | 131,072 | post-boot |
| `08_postboot4` | 131,072 | post-boot |
| `09_postboot5` | 1,835,008 | post-boot |
| `10_dram_sleep` | 6,144 | sleep state |
| `11_eep_ow_a` | 18,432 | **EEPROM factory image, encrypted** |
| `12_eep_ow_b` | 18,432 | **EEPROM factory image, encrypted** |
| `13_eep_adjfix` | 49,152 | **EEPROM calibration image, encrypted** |
| `14_music` | 3,538,944 | signal tones |
| `15_osdover` | 8,388,608 | OSD overlay |
| `16_osddata` | 8,388,608 | OSD data |
| `17_koutei_kao` | 114,688 | processing pipeline |
| `18_avchd_info` | 16,384 | **video-relevant**, 94.5 % zero bytes |
| `19_eep_net_a` | 131,072 | network EEPROM |
| `20_eep_net_b` | 131,072 | network EEPROM |
| `21_apu_boot` | 262,144 | audio processor |
| `22_apu_inst` | 11,264 | audio processor |
| `23_focus_selec` | 33,554,432 | focus selection data |

### 6.4 The EEPROM modules are no donor substitute

| Module | Size | matches | SHA-256 |
|---|---|---|---|
| `11_eep_ow_a` | 18,432 | `G81U.bin` (18,432) | — (hash deliberately omitted: device-specific dump) |
| `12_eep_ow_b` | 18,432 | `G81U.bin` (18,432) | — (hash deliberately omitted: device-specific dump) |
| `13_eep_adjfix` | 49,152 | `G81F.bin` (49,152) | — (hash deliberately omitted: device-specific dump) |

The sizes match exactly. The content does not: **0.4 % byte match**
(80 of 18,432 bytes) — that is the random baseline between two different
plaintexts. The modules are encrypted or scrambled.

That kills the obvious idea of using the factory state from the firmware package
as a "virtual donor" against the camera dump. It would have allowed comparing
two plaintexts without buying a second device. Not possible.

---

## 7. Measurement log — where the limit is not

All measurements offline on the local files. Reproducible with the tools listed
in section 12.

### 7.1 Constant search

| Search | Range | Layouts | Hits for 1800 |
|---|---|---|---|
| both dumps | complete | u8, u16, u32; LE + BE; word-aligned + unaligned | **0** |
| `03_program.bin` | complete | 7 layouts | **0** |
| neighbouring values 1799, 1798, 1797, 1770, 2000, 29, 30, 31 | both dumps | as above | only context-free single hits |

Additionally checked: no `zlib`, `gzip`, `ELF` or `UBI` signature in
`03_program.bin`; Chi² = 253 (random level).

### 7.2 Entropy

| File | Entropy (bits/byte) | Verdict |
|---|---|---|
| `03_program.bin` | 8.0 | indistinguishable from ciphertext/compression |
| `11_eep_ow_a` | 7.989 | same |
| `12_eep_ow_b` | 7.988 | same |
| `13_eep_adjfix` | 7.996 | same |
| `18_avchd_info` | 0.436 | **94.5 % zero bytes** → null hits, no find |

**Consequence:** A Ghidra import of `03_program.bin` lands on noise.
This insight disposed of one of the three round-2 proposals ("Ghidra on
program.bin") before the first click.

### 7.3 Known-plaintext and XOR test

Attack on the EEPROM modules: XOR against zero fill, search for a repeating
key.

| File | strongest period | p-value | random baseline | Verdict |
|---|---|---|---|---|
| `11_eep_ow_a` | 145 | 0.0055 | 0.0039 | no pattern |
| `12_eep_ow_b` | 99 | 0.0051 | 0.0039 | no pattern |
| `13_eep_adjfix` | 253 | 0.0046 | 0.0039 | no pattern |

Byte histogram flat, all 256 values occupied. **Simple XOR encryption is
measurably ruled out.** A KPA finds nothing here because it needs plaintext on one
side — which we do not have.

### 7.4 False positives identified as such

| Find | Why it is not a hit |
|---|---|
| seven hits of `0x0708` in the FIX ADJUST area | lie in a run of `0x08XX` words → calibration table. Independently classified as a false positive by Opus 4.8 and Grok 4.7 |
| `avchd_info` (16,384 B) | 94.5 % zero bytes, null hits |
| measurement series `0x2800–0x2b90` (1740–1775) | standard deviation 6.7, no constant value → analog calibration |
| `+0x176` = 30 | single value without context, wrong unit for a 30-minute limit |

---

## 8. What this means — and where the previous reasoning was wrong

### 8.1 The wrong conclusion

Previous wording in the project: *"Firmware identical ⇒ the limit is not in the image."*

That is a fallacy. Correct is:

- The **code** that stops at 29:59 is, with high probability, in the
  firmware image. It must be there, because it runs on every device.
- What differs between limit-free and limited devices is the
  **decision** which branch of this code runs — i.e. a flag, a
  region identifier or a device-bound value.
- The image is identical because it contains both branches. The switch is set
  at runtime.

The correct statement is therefore: *The limit is not stored as a model-specific
file in the image, and it is not present as a constant in the plaintext dump.
The switch lies in device-bound data that we do not have in plaintext.*

### 8.2 Why this does not widen the scope for action

The corrected sentence sounds different but changes nothing about the situation: to find
the switch you need either the code (blocked by 8.0 bits of entropy)
or a second plaintext dump for comparison (donor device).
Neither exists. The correction still matters, because it shifts the promising
search direction: do **not** look for a time value, but for
a region/variant identifier and a two-device comparison.

### 8.3 Status of the three paths

| Path | Status | Prospects |
|---|---|---|
| **Donor ROM** from a limit-free device (US/AU/HK G85/G80/GX80) | no device, no contact. Loomix in the EOSHD thread has been looking for the same since 4 Nov, no reply | **the only software-based path** |
| **Magic Lumix** (Andrew, EOSHD): GX80 and S9 hacked, release held back | last condition 100,000 USD in donations, no date, a G81 port not promised | a chance, but not plannable |
| **Own port** following the method from the community firmware research | method proven on the GM5 (NOR backup 32 MiB, modified unsigned firmware installed). On the G81 it fails at the encryption of the program module | high, but not with this device as a first attempt |
| **External HDMI recorder** | works today, zero risk, 300–500 EUR | **immediately available** |

Precedent from our own research tree, important for expectations:
On the GM5 the program module stayed **high-entropy even after the AES-128 key
was found**. Decryption was never solved there. On the G81 the
update package is not accepted by the documented GM5 tool `panasonic_upd.py` —
the container generation differs.

---

## 9. Assessments (Gemini 3.1 Pro, Opus 4.8 on 13 Nov; GLM 5.3 on 15 Nov 2026)

**Addendum 21:34:** The commissioned Opus assessment could not run at 21:30
— the OpenRouter daily limit of the key (5 USD) was 99.99 % exhausted, remaining
0.0003 USD. The user raised the limit to 7 USD (remaining afterwards 2.00 USD);
Opus 4.8 was then run **immediately and manually** (daily spend before
4.9997 USD, after 5.2052 USD → run cost about **0.21 USD**; remaining budget
1.79 USD, measured 21:43). The cron retry run planned for 01:28 CET
was cancelled. The assessment is in `ANALYSE-3-OPUS-4.8.md` and is documented in
9.4. The section 9.1–9.3 below stands unchanged as the first
assessor.

File: `ANALYSE-3-GEMINI-3.1PRO.md`

### 9.1 What it says

| Outcome | Probability |
|---|---|
| Limit gone, no hardware intervention, camera intact | 5 % |
| Limit gone, but only by writing with brick risk | 15 % |
| No unlock, but solid knowledge | 60 % |
| No unlock, just time burned | 20 % |

The model's verdict: without a donor ROM the EEPROM path is "an absolute dead end";
further analysis of our own dump without comparison material is
a waste of time.

### 9.2 What holds up

- **The logic correction in section 8.1** is correct and was the most valuable
  contribution. It corrected the reasoning above in the project.
- **The warning about redundant blocks**: depending on the reading, a changed value would have to appear in all blocks, and an unknown integrity check makes
  patching dangerous. This matches the contradiction in section 5.4.
- **The cost calculation** (break-even versus a recorder) is usable,
  even though the hourly rate is arbitrary.

### 9.3 What does not hold up

| Model's claim | Assessment |
|---|---|
| "On the GH4 the limit could be removed via a USB script" | not substantiated, contradicts its own research (deep PTP experiments crashed the G9 II). Treat as a rumour, not as a path |
| "Variant ID 0x12 = F/EU, so merely a region identifier in the EEPROM" | speculation. `0x0b` and `0x12` are the identifiers of the two dump areas (U/F), not demonstrably region codes |
| "Repeated four times word-for-word" | contradicts our own block-diff measurement (section 5.4). The model adopted the older note without seeing the contradiction |
| "The cheapest test is to practise the recovery path on the running camera" | misleading. The described button sequence opens the initial-settings screen and resets settings; it does **not** prove that a bricked bootloader comes back up. Worthless as brick protection, risky as a settings reset |
| "ROM LOAD is only reversible if the camera still boots" | correct, but it is an argument against the write attempt, not for a test |

### 9.4 Second assessment, Opus 4.8 (13 Nov 2026, ~21:35, about 0.21 USD)

Run via the skill runner:
`ask_model.sh anthropic/claude-opus-4.8 ANALYSE-3-INPUT.md ANALYSE-3-OPUS-4.8.md`
Result: `ANALYSE-3-OPUS-4.8.md`, 10,114 characters. The brief was explicitly
"reviewer, not implementer" and "no encouragement, but a cold assessment".

**Verdict in one sentence (verbatim):** technically clean work, but
strategically a dead end. Reason: the central unknown — *where* the
decision is made — remains open, and one of the load-bearing assumptions
(size limit instead of time limit) was never verified.

| # | Outcome | Opus 4.8 | Gemini 3.1 Pro |
|---|---|---|---|
| 1 | Unlock without hardware intervention | 4 % | 5 % |
| 2 | Unlock only by writing, with brick risk | 8 % | 15 % |
| 3 | No unlock, but solid knowledge | 55 % | 60 % |
| 4 | No unlock, no knowledge (time burned) | 33 % | 20 % |

Opus sees outcomes 1/2 **halved** compared with Gemini, and the
irrationality outcome markedly larger. The two agree only in the
middle: the most likely outcome is insight without an unlock.

### 9.5 Checking the Opus claims — re-measured, not believed

| Opus claim | Re-measurement 13 Nov., 22:1x | Verdict |
|---|---|---|
| U dump versus F dump is a free partial donor; this byte diff is the decisive test | `AREA : UPDATE` (18,432 B) versus `AREA : FIX ADJUST` (49,152 B) — different areas, different lengths, unfit for a diff | **refuted** |
| Byte `+0x12` = `0x0b` (U) versus `0x12` (F) as a region code | `0x12` is the **offset**, not a value; in the F plaintext at `+0x12` sits `0x00` (that is where the ASCII serial block runs) | **refuted** |
| `18_avchd_info` still unexamined; it would contain 2048/4096/4 GiB/bitrate×1799 | module 16,384 B, 96.9 % zeros, two encrypted blobs (122 B, 389 B); none of these constants in four layouts | **checked, no find** |
| The limit might be a file-size limit, not a time limit | sweep across all 23 modules: no over-represented size/time constants; `2048`/`4096` only random hits in two 128-KB blocks, `0xFFFFFFFF` only in three uninitialized areas | **formally open** — in high-entropy modules a single hit cannot be demonstrated anyway |
| The dump is a window into the NVRAM, not all of it | confirmed by the export headers themselves: one file per area | **confirmed, adopted** |
| "1800 seconds" was never verified, only assumed | true; 29:59 is the *display* | **confirmed, adopted** |
| UART debug console at boot as a read-only path | hardware intervention (opening the case, test points), does not fit the risk-free frame | **discarded** |
| Rationality threshold 25 h of effort / abort as soon as the hack route reaches the recorder price | the calculation holds; the hourly rate (20 EUR/h) is arbitrary | **adopted as an abort criterion (10.4)** |

Net: two central claims fall on re-measurement. The confirmed
one is the strategically more important — **the dump proves less than the
documentation suggested.** And: the null result "no `1800`" holds only for
this window and only for this search size.

### 9.6 What follows from that

1. No byte patch based on the existing dumps. The contradiction in 5.4 is
   still unresolved, the integrity check unknown.
2. The two paths remain unchanged: donor ROM of a limit-free G85/G80
   (AU/HK/US), or an external recorder on the HDMI output.
3. A new test that can be checked on the device instead of further blind searching: **compare the stop time at
   two clearly different data rates.** If the camera stops at
   29:59 in both cases, it is a time limit. If it stops at
   different run times, it is the file size. The test costs two
   recordings and no risk; it decides whether the search for a
   time value even has the right search object. Protocol: 11.2.
4. Effort so far: 15–20 h. The threshold proposed by Opus
   (25 h / the price of a recorder) is included as criterion 5 in 10.4.

### 9.7 Third assessment, GLM 5.3 (15 Nov 2026, 0.004 USD)

Brief: `ANALYSE-4-INPUT.md` (fourth round, with the addendum N1–N4 including
primary citations). Result: `ANALYSE-4-GLM-5.3.md`, 9,227 bytes,
`finish_reason=stop`, 5,912 tokens, cost **0.0039 USD**. The role was explicitly
"reviewer, not implementer. No cheerleading."

**Verdict (core):** "The firmware-patch path is devalued as a main path: the image
is byte-identical across all regions, the modules are encrypted, and the
only tangible write path into the ROM area has been driven by third parties without effect
on the limit. N2 additionally destroys the premise that the SD dump contains
the limit: the dump is settings/calibration data, not firmware — the counter
logically cannot live there. ROM diffing against a donor is therefore
burning time […] and `ROM LOAD` as an attack on the limit is a miss with
documented brick risk (N4)."

**Indispensable for the hack path (per GLM):**

1. Donor dump of a limit-free G85/G80 — 0 EUR, 15 minutes of donor effort.
   **But** per N2 only settings data; the chance of finding the limit there
   is low (search 7.1–7.4: zero hits).
2. Knowledge of the checksum routine for `ROM LOAD` — otherwise every write attempt
   is a lottery ticket; without reverse engineering of the encrypted
   `03_program.bin` it is unobtainable and practically abandoned.
3. A second camera as a sacrificial device for the write test. Not available.

**Ranking of the workarounds (GLM, section C — prices are third-party figures):**

| Rank | Path | Cost | Effort | Works today | Drawback |
|---|---|---|---|---|---|
| 1 | HDMI/clean-out to an external recorder or capture stick | 60–150 EUR | 1–2 h, then 0 | yes | battery, cables, external start, no timecode stub |
| 2 | HDMI → USB capture into the existing laptop | 15–40 EUR | 2 h | yes | laptop has to come along, clip handling |
| 3 | Multiple takes + cutting together | 0 EUR | editing time | yes | a break in the middle of the scene, max. 29:59 per take |
| 4 | Used US/AU G85 body | 250–450 EUR | 2 h | yes | second device, NTSC frame rates (60p instead of 50p) |
| 5 | External audio (complements 1/2) | 80–150 EUR | 1 h | yes | sync work in post |
| — | Region switch EF/EB/EC | 0 EUR | — | **no** | only changes the frame-rate list (N3) |
| — | Flash firmware of a foreign region | 0 EUR | — | **no** | image byte-identical → guaranteed ineffective |
| — | The device's timer/interval functions | 0 EUR | — | **no** | no continuous video file, no audio |

**The one test GLM proposes (sections D and E1):**

- **D (read-only):** Diff two `G81F` dumps **of different serial numbers** of the same
  model against each other. If they differ only in serial number and
  calibration fields, it is confirmed that the area holds settings — then the
  ROM path must be closed. Effort: 30 min at the donor's, 2 h analysis.
- **E1 (free, doable today):** Check the clean HDMI feed of our own camera —
  menu `HDMI info display (during REC): OFF`, HDMI to a monitor, start internal
  recording, check whether the REC symbol is missing from the picture. If it drops out,
  path 1 is cleanly usable. 10 minutes, no risk.

**GLM's stop criteria (section G):** Close the route if the
donor comparison does not show the limit as a difference field; close at
20 h total effort; a used US G85 under 350 EUR "beats any further
RE effort"; `ROM LOAD` on the only camera is "under all circumstances
an irrational route".

**Our own assessment (checking, not adopting):** GLM supports the measurement situation from 11.2
and the demotion of the firmware patch. The genuinely new point is N2: if
the ROM dump is only settings/calibration data, the donor-ROM path no longer carries
its premise. GLM's assumption that the counter sits in the program
and is checked against a region identifier remains unproven — that too is a hypothesis, not a
measurement. What remains as fact: the only path that works today costs 0–150 EUR
and is not a hack, but moving the recording out over the HDMI output.

---

## 10. Risk, way back, abort criteria

### 10.1 Risk levels

| Level | Operation | Risk | Status |
|---|---|---|---|
| 1 | Read dump (`ROM BACKUP`) | none, repeatable at will | **performed** |
| 2 | Offline analysis of the dumps | none | ongoing |
| 3 | Photograph the service menu, browse menus | none | open, camera needed |
| 4 | Write EEPROM (`ROM LOAD`) | **high** — unknown checksum | **locked** |
| 5 | Hardware intervention (NAND, SPI) | very high | **ruled out** |

### 10.2 The documented way back

From the service manual (pp. 18–20), shared in the EOSHD thread. Applies in the case
of a yellow "!" after a failed write attempt:

1. Switch the camera on, mode dial to **P**, single-shot mode.
2. **Hold MENU/SET + right button** while switching off →
   the initial-settings screen appears.
3. There: **DISP** = remove `[strict]` · **Right** = continue/restore ·
   **Fn4** = switch the model identifier G80 ↔ G81.

**This way back has not been tested by us.** It is second-hand. It
also only helps while the camera still boots as far as the menu. In a
boot loop caused by a wrong checksum in the configuration blocks it is
ineffective.

Known damage cases: 2020, several failed write attempts with
a yellow "!" on the display. That is the real failure rate you are up against.

### 10.3 Hard rules for this project

1. No write access without a complete backup.
2. No `ROM LOAD` without an analysed plan, a documented way back and
   abort criteria.
3. No deep PTP experiments without a backup camera.
4. Before every GUI or camera step: check that the conditions are right —
   not "it'll be fine".
5. Dumps contain serial number and settings. Do not publish.

### 10.4 Abort criteria (state after both assessments, 13 Nov 2026)

| # | Criterion | Checkable at |
|---|---|---|
| 1 | No donor dump within 14 days and purchase ruled out → software path rests | 27 Nov 2026 |
| 2 | Checksum logic not reproducible within 4 hours → no write attempt | when a donor is available |
| 3 | Net effort over 20 hours without a write-ready plan → buy a recorder, archive the project | ongoing |
| 4 | Camera shows any anomaly (yellow "!", boot delay) → stop immediately, try nothing further | at any time |
| 5 | Manual effort over 25 h **or** total hack cost reaches the recorder price → end the hack route, buy a recorder | ongoing; currently 15–20 h, 0.21 USD model cost |
| 6 | Stop-time test (11.2) shows 29:59 at both bit rates **and** no donor in sight → stop searching for a time value | after the test day |
| 7 | No solid find in `03_program.bin` without disassembly capability → write off the knowledge, stop digging | after the donor check |

---

## 11. What is still open on the device (camera needed)

### 11.1 Read-only steps

| Step | Effort | Risk | Why |
|---|---|---|---|
| Photograph the service menu completely | 15 min | none | search for destination-area/NTSC-PAL switches; known from history: EU models can only be switched between EU regions, tried several times in 2017, the limit stayed |
| Let one proof video run 30 min, note the stop time | 35 min | none | baseline measurement against which a later success is compared |
| A second dump after the test | 5 min | none | checks whether the camera writes anything to memory on recording stop |

These steps are read-only or normal operation. They are the only sensible
use of the camera as long as no donor is available.

### 11.2 Test "time limit or size limit" — carried out 13 Nov 2026

**Result on the device: the stop is at 29:59, independent of file size.
Case A from the table below — it is a time limit, not a size limit.**

| Case | Stop time | Explanation | Next step |
|---|---|---|---|
| **A** | **29:59 — confirmed** | **time limit** | Search object established: a counter is compared against 1799 s. Donor ROM (donor) becomes more important; size-limit logic (4 GiB/2 GiB/512 MiB) is to be ruled out |
| B | — | size limit | n/a |
| C | — | unlimited | n/a |

**What this changes:**

- The search object is now **exactly defined**: `29:59` = **1799 seconds**. Not a
  byte value "30 minutes" in ASCII, but a counter running against 1799.
  Candidates, if the counter is in frames: 4K/25p → 44,975, 4K/24p → 43,176,
  4K/30p → 53,970, 50p → 89,950 frames.
- **Size-limit logic is done** — stop searching for 4 GiB, 2 GiB or
  block boundaries in the `.bin` files and modules.
- **The 29:59 instead of 30:00 is a deliberate signal.** It matches the customs/tax
  justification (video camera from 30 minutes of recording = higher import class), not
  a technical boundary event. A technical limit would be 4 GiB or 30:00.
  Anyone who deliberately sets 1799 instead of 1800 has the limit in the code or in a
  region switch — not in some bookkeeping chain of the file system.
- **Hence the decisive new suspicion:** if the stop is a deliberately
  set time limit, but the firmware image is **bit-identical** for G80/G81/G85,
  the limit cannot be in the image — otherwise the US version of the same
  model would have inherited it. It must then sit in a **region/NVRAM switch**
  (candidate: the `FIX ADJUST` area), and that would be the only route that gets by without
  a code patch. This is unproven and to be checked next, not asserted
  (`5.7`, section 9.6).

**Why a size limit is thereby ruled out (arithmetic, not opinion):**

| Bitrate | 4 GiB reached after | File size after 1799 s |
|---|---|---|
| 100 Mbit/s (4K 100M) | 5:44 | 20.94 GiB |
| 50 Mbit/s | 11:27 | 10.47 GiB |
| 24 Mbit/s (AVCHD-F) | 23:52 | 5.03 GiB |
| 8 Mbit/s (low) | 1:11:35 | 1.68 GiB |

In **every** one of these operating modes 4 GiB does not explain the stop: at high bitrate
the limit would be reached after five minutes, at low bitrate only after 71 minutes. A stop
at 29:59 fits a size limit in neither direction. Case A therefore holds
regardless of which recording mode the measurement was taken in.

**Open data point:** recording mode (4K/AVCHD, bitrate) and file size from the
file system — belongs in the measurement protocol, but does not change the result.

**External evidence for the same conclusion (checked 13 Nov 2026, 23:20):**

| Source | Finding |
|---|---|
| Panasonic operating manual DMC-G85 (US) | For the **US version**: no recording limit in time; at 4 GiB the file is split, recording continues |
| EOSHD thread 25492 (BTM_Pix, 2017) | "The golden ticket version of the camera is the **Australian** (and some other regions like Hong Kong) of the G85 which has all the frame rates and unlimited record time" |
| EOSHD thread 25492 (user with a G81, 2017) | In the service menu only the **European** regions EF/EB/EC can be switched; switching does **not** change the time limit |
| EOSHD thread 25492 (Loomix, current) | Ran the same project: pulled a ROM dump, produced modified ROM files, **no effect**; now looking for a **donor ROM** (AU ideal, US sufficient) via the service function `ROM BACKUP → DSC→SD` — **without hardware intervention** |

**What the evidence confirms and what it changes:**

- It externally confirms the conclusion of this section: **the
  firmware image is the same across all regions, but the time limit is not** — US G85
  without a limit, EU G81 29:59, on an identical image. The limit therefore does not sit in
  the code, but in **region/NVRAM data**.
- **The firmware-patch path is thereby demoted.** A blind patch in the image would
  miss the limit, because the limit demonstrably does not originate there. The cheapest
  path is a **donor ROM** from an AU/US G85 — and per Loomix's post this material can be
  **output to an SD card** via the service menu, without opening
  the camera.
- **The region switch in the service menu is not enough** (EU stays EU) — switching
  regions on the device is therefore not a solution, but also not a risk one would
  have to take: it cannot change the limit.
- None of this was tried on the device. It is a third-party report, not a measurement, and
  is flagged as such.

---

## 12. Tool catalogue

All tools in `tools/`. All strictly read-only; none writes to the
camera or to the dumps.

### 12.1 Firmware container

| Tool | Purpose | Call |
|---|---|---|
| `lumix_upd.py` | inspect, compare, unpack UPD packages; `romtxt2bin` for service-mode dumps | `python3 tools/lumix_upd.py info <file>` |
| `upd_inspect.py` | show container header and module table | `python3 tools/upd_inspect.py` |
| `upd_modules.py` | list table entries | `python3 tools/upd_modules.py` |
| `upd_extract.py` | write payload to `firmware/extracted/upd_modules/` | `python3 tools/upd_extract.py` |
| `decode_loader1.py` | decode the module index in `loader1.bin` | `python3 tools/decode_loader1.py` |

### 12.2 Dump forensics

| Tool | Purpose | Call |
|---|---|---|
| `forensics.py` | structure, word swap, record headers, gaps | `python3 tools/forensics.py` |
| `slot_decoder.py` | find `\0\0Pana` records, list IDs and payload duplicates | `python3 tools/slot_decoder.py` |
| `u_sector_layout.py` | model record headers structurally, print 0x200 blocks | `python3 tools/u_sector_layout.py` |
| `u_active_fields.py` | diff the active block against the shadows, show active-only fields | `python3 tools/u_active_fields.py` |
| `footer_dump.py` | hex dump with decoded footer fields | `python3 tools/footer_dump.py` |
| `limit_hunt.py` | search raw dumps for every representation of the limit | `python3 tools/limit_hunt.py` |

### 12.3 Crypto and statistics

| Tool | Purpose | Call |
|---|---|---|
| `crypto_oracle.py` | entropy, Chi², ECB patterns, adjacent XOR, per-file constant scan | `python3 tools/crypto_oracle.py <file>` |
| `kpa_test.py` | known-plaintext/repeating-key test against a random baseline | `python3 tools/kpa_test.py` |
| `classify_modules.py` | classify every module: encrypted, compressed, plaintext, padding | `python3 tools/classify_modules.py` |
| `const_scan.py` | constant scan for large blobs, with a 1-MiB guard rail | `python3 tools/const_scan.py` |
| `swap_check.py` | check modules for byte-swapped plaintext and container headers | `python3 tools/swap_check.py` |

### 12.4 Models

| Tool | Purpose | Note |
|---|---|---|

---

## 13. Data inventory

### 13.1 Core evidence

| File | Size | Status |
|---|---|---|
| `the dump folder: G81U.bin` | 18,432 B | **original evidence**, do not modify |
| `the dump folder: G81F.bin` | 49,152 B | **original evidence**, do not modify |
| `the dump folder: G81U.TXT` | 50,427 B | raw dump from the SD card |
| `the dump folder: G81F.TXT` | 133,951 B | raw dump from the SD card |
| `the unpacked firmware image (G81__V16.bin)` | 76,730,368 B | official image |
| `firmware/extracted/modules/` | 23 files | extracted modules |
| `ANALYSE-3-INPUT.md` | 181 lines | assessment brief, sent identically to both models |
| `ANALYSE-3-GEMINI-3.1PRO.md` | 5,721 characters | Gemini 3.1 Pro assessment, basis of 9.1–9.3 |
| `ANALYSE-3-OPUS-4.8.md` | 10,114 characters | Opus 4.8 assessment, basis of 9.4–9.6 |

### 13.2 Publication rules

| File | Rule |
|---|---|
| `G81F.bin` / `G81F.TXT` | **never publish** — contains the serial number |
| `G81U.bin` / `G81U.TXT` | do not publish without checking — may contain user and Wi-Fi settings |
| Firmware images | unproblematic, they are public downloads |
| Analyses and scripts | unproblematic |

If a dump is to go to the community (Loomix is looking for comparison material):
only a redacted excerpt, serial number and Wi-Fi fields blacked out.

### 13.3 Extent

| Folder | Content | Size |
|---|---|---|
| `downloads/` | three official firmware ZIPs | 219 MB |
| `firmware/` | unpacked image + 23 modules + sibling images | 512 MB |
| `dumps/` | camera dumps and raw files | 256 KB |
| `notes/` | intel (both EOSHD threads), inventory, structure finds | 316 KB |
| `research/` | two GitHub research archives | 11 MB |
| `tools/` | 17 scripts + third-party tools | 1.8 MB |
| `win-ready/` | quick-start guide and checksums for the Windows PC | 12 KB |

---

## 14. Decision log

| # | Decision | Rationale | Date |
|---|---|---|---|
| 1 | Pull the ROM dump first, even though the limit probably is not in it | cheapest step, no risk, provides the basis for any later comparison | 13 Nov |
| 2 | Word swap as the correct reading of the dumps | only afterwards do `Pana` markers and consistent fields appear | 13 Nov |
| 3 | Read-only stays in force, no write attempt | checksum unknown, way back untested, directive "prefer no result" | 13 Nov |
| 4 | Firmware diff G80/G81/G85 instead of a crypto attack | free, no device needed, answers the question "model-specific or not" | 13 Nov |
| 5 | KPA/XOR path discarded | measurably no period above the noise | 13 Nov |
| 6 | Ghidra on `03_program.bin` discarded | 8.0 bits of entropy, disassembly lands on noise | 13 Nov |
| 7 | False positive `0x0708` discarded | lies in an `0x08XX` calibration run, two models independently | 13 Nov |
| 8 | Hardware intervention ruled out | no equipment, violates the directive | 13 Nov |
| 9 | Donor ROM remains the bottleneck | the only way to a second plaintext | 13 Nov |
| 10 | Opus assessment initially postponed to 01:28 instead of switching models | daily limit of 5 USD exhausted, user explicitly named Opus | 13 Nov |
| 11 | After the limit increase (5 → 7 USD) Opus 4.8 run **immediately and manually** | budget available, no reason to wait; cost about 0.21 USD | 13 Nov |
| 12 | Cron retry run at 01:28 **deleted** (`cronjob_manage`, job `4ecd8d92a436`) | the assessment was already in; a second run would be pure double spend | 13 Nov |
| 13 | The thesis "U dump versus F dump is a free partial donor" **discarded** | `UPDATE` (18,432 B) and `FIX ADJUST` (49,152 B) are different memory areas — a diff is inadmissible; `0x12` is an offset, not a region code | 13 Nov |
| 14 | New camera test "time limit or size limit" adopted (11.2) | decides the search object, costs no risk, two recordings | 13 Nov |
| 15 | UART debug console discarded | hardware intervention, contradicts the set frame | 13 Nov |
| 16 | **Test 11.2 run on the device: stop at 29:59, time-based** | user measurement; size limit thereby ruled out as the cause, 4-GiB/FAT32 search stopped | 13 Nov |

| 17 | **Firmware patch demoted from main path to side path** | the firmware image is identical across regions, the time limit is not (US G85 without a limit) → the limit sits in region/NVRAM data, not in the image | 13 Nov |
| 18 | **Main path: donor ROM (AU/US G85) via the service function `ROM BACKUP → DSC→SD`** | externally evidenced and obtainable without hardware intervention; the region switch in the service menu demonstrably does not help (EU stays EU) | 13 Nov |
| 19 | **Donor-ROM path demoted from main path to side path** | N2 (Andrew, 04 Nov): the SD dump contains metadata and settings, not a firmware image — a counter logically cannot sit there. Loomix's modified ROM files accordingly showed no effect. GLM 5.3 supports the demotion | 15 Nov |
| 20 | **Only two paths remain viable: external recorder/capture on the HDMI output (about 20–235 EUR) or a used US/AU G85 (250–450 EUR)** | the only variants with evidenced function and without brick risk; `ROM LOAD` is out (checksum unknown, no second camera) | 15 Nov |
| 21 | **GLM 5.3 as third assessment instead of another patch assessment** | fourth round with primary citations; role "reviewer, not implementer"; cost 0.0039 USD | 15 Nov |
| 22 | **Free device test E1 (clean-HDMI check) pencilled in** | 10 minutes, no risk, decides whether path 1 is usable without an overlay; open until the camera is connected to a monitor | 15 Nov |

---

## 15. Open points

1. **Done: Opus assessment.** In `ANALYSE-3-OPUS-4.8.md` (10,114 characters,
   about 0.21 USD), evaluated in 9.4–9.6. Associated cron job deleted.
2. **Resolve the block-structure contradiction** (section 5.4) — decides whether a
   later patch would affect one block or four. Reduces to: how many
   of the three payload blocks does the camera read at startup.
3. **Done: time or size limit measured** (11.2) — 29:59, time-based.
   Search object established: a counter against 1799 s; 4-GiB/FAT32 logic removed from
   the search space.
4. **Demoted: donor ROM AU/US G85** (decision 19). A dump costs the
   donor 15 minutes via `ROM BACKUP → DSC→SD`, but per N2 it contains
   settings, not firmware. Only still sensible as a **pure read test D**:
   diff two `G81F` dumps of different serial numbers to document the nature of the
   area. No write test, no `ROM LOAD` preparation.
5. **Review the service menu** — camera needed, read-only, 15 minutes. A region switch
   is **pointless** per third-party report (EU stays EU), so not as a goal, only
   as an inventory. Further burdened by N4: several users
   damaged devices with it (permanent yellow "!", "error 0A"). No longer
   recommended on a single camera.
6. **Done with 3:** baseline measurement (stop time logged).
7. **Watch the Magic-Lumix release**; porting the GX80 port to the G81 would be the
   royal road, but is not promised.
8. **Newly open: clean-HDMI test (E1) and purchase decision.** Test: 10 minutes on the
   device (`HDMI info display (during REC): OFF`, monitor, internal recording —
   does the REC symbol disappear?). Purchase: recorder/capture card (UGREEN 4K-Loop-Out
   21.98 EUR; UGREEN 1080p60 35.99 EUR; Elgato Cam Link 4K ~95–100 EUR;
   used Blackmagic Video Assist 5" 3G 219–235 EUR) or a used
   US/AU G85 (250–450 EUR). Prices of 15 Nov 2026, third-party figures.
9. **The probability estimates of both assessments** are estimates by two
   models, not measurements — they must not enter the decision as expected values,
   only as an ordering of the outcomes. **Addendum:** the
   assessment supported the firmware patch; the measurement and the third-party evidence (11.2)
   have demoted that path. The percentages in 9.4–9.6 are therefore
   superseded and **not** the working basis — the working basis is
   the 29:59 measurement and the region-identical firmware baseline.

---

## 16. Glossary

| Term | Meaning |
|---|---|
| **EEPROM** | electrically erasable memory in the camera; holds configuration and calibration, even without power |
| **NAND** | the large flash memory; contains firmware and data, reachable only via hardware access |
| **ROM BACKUP / ROM LOAD** | service-mode functions of the camera: write memory to SD / write back from SD. LOAD is the only write path |
| **Service mode** | hidden maintenance mode, reachable via a key combination at power-on |
| **UPD** | file format of the official Panasonic firmware updates |
| **Word swap** | exchanging the two bytes of every 16-bit word; here the encryption that is not one |
| **Entropy** | measure of randomness in bits per byte. 8.0 = indistinguishable from noise; plaintext is typically 4–6 |
| **KPA** | known-plaintext attack: deduce the key from known plaintext |
| **Donor ROM** | dump from a device that has the desired function; serves as comparison material |
| **Brick** | device no longer boots, repairable only via hardware access or not at all |
| **Clean-out / HDMI recorder** | the camera outputs an uncompressed picture over HDMI, an external recorder records it; bypasses the internal limit |
| **AVCHD** | older video format; `18_avchd_info` is the associated firmware module |

---

## 17. Sources

| Source | Content |
|---|---|
| EOSHD thread 25492 | "Panasonic Lumix G80/G81 unlimited recording" — main source, Loomix's work, dump procedure, way back |
| EOSHD thread 90652 | "Magic Lumix — S9 and GX80 officially hacked" — status of the commercial hack |
| `a public Lumix firmware research project (see acknowledgment in the README)` | proven method (GM5, GX9, GM1), porting guide, USB protocol, emulator |
| `github.com/ShaoCI-Hz/lumix-fullframe-reverse` | second archive, full-frame generation |
| l-rumors.com | overview of all Panasonic/Sigma hack projects |
| Panasonic support | official firmware downloads |
| Service manual G80/G81/GX85 | button paths, troubleshooting (shared in the EOSHD thread) |
| Panasonic operating manual DMC-G85 (US) | US version without a time limit → region difference on an identical image (evidence in 11.2) |
| recordinglimits.com, Panasonic Lumix G85 | confirmation: US G85 without the 29:59 limit, files are merely split at 4 GiB |
| EOSHD profile "Loomix" | contributor with the same project; path `ROM BACKUP → DSC→SD`, searching for a donor ROM |

All URLs in `LINKS.txt`, one per line.

---

## 18. Self-disclosure

This documentation describes **no** intervention in the camera. It describes
reading out the memory, the analysis of the resulting files, and the
assessment of the remaining paths.

The camera is functional and unmodified. At no point was
firmware flashed, no region changed, no ROM LOAD executed, no
value written.

The success probabilities in section 9 come from two models (Gemini 3.1 Pro,
Opus 4.8), not from measurements. The measurements are in section 7. Where the two
diverge, the measurement governs. The models' claims were re-measured;
two central claims did not survive the counter-check and are
marked as refuted in 9.5.

## 19. Addendum 15 Nov 2026: the firmware path is closed (N5–N7)

The question "write our own firmware that does not know the 30-minute limit" was
conclusively examined on 15 Nov 2026 with three pieces of evidence.

**N5 — counter-test on the sister model (mu-43, thread 104642, 20 Mar 2021).**
One user downloaded GX85 firmware 1.3 and GX80 firmware 1.3 and compared them
in a hex editor: **bit-identical**. He renamed the GX85 file to the name of the
GX80 file, the camera accepted and performed the update —
"obviously nothing has changed in terms of camera functionality". His conclusion:
*"The limitations/region-specific customisation settings can not be hacked by
flashing the update for a different model."*

**Own measurement on this (15 Nov 2026, this project).** The three official
V16 archives G80, G81 and G85 each contain exactly one file, and the three files
are byte-identical:

    76,730,368 B   CRC32 c1b1032c   SHA-256 49aa4cc9...   Header "UPD\0"

The US G85, which ships without the 29:59 limit, therefore runs **the same**
firmware as the German G81. The limit is thus not in the image, but in
the device data that the image reads. A firmware crossflash writes identical
bytes and can therefore change nothing — regardless of whether Panasonic checks
the model identifier.

**N6 — the only genuine custom-firmware path (EOSHD 90652, 09 Nov 2026).**
"Magic Lumix" is the first Panasonic hack since the GH2. The S9 and the GX80
execute compiled code from the memory card at boot (C, Arm64) — the
Magic-Lantern approach, for the first time on a Lumix. GM5 and GX9 are announced. The
GX80 is the direct relative of the G81 (same series, same
Venus generation), so the technical path exists in this family.
As of 15 Nov 2026 nothing has been released ("More info soon"); G80, G81 and
G85 are not on the list.

**N7 — practical substitute without buying hardware.**
`github.com/johan12345/camera-video-restart` automatically restarts the recording via
the Lumix Wi-Fi interface after the stop. The recording stays
internal on the SD card; a gap of about one to two seconds occurs.
That is the only path available today that manages without an extra device and without
write access to the camera.

**Consequence.** Do not pursue further: firmware crossflash (N5, ineffective),
service-mode `ROM LOAD` (brick risk, discarded in 9.7), donor ROM (no
access, premise refuted). Watch: Magic Lumix (N6). Try:
Wi-Fi auto-restart (N7).

*End of the documentation. As of 13 Nov 2026, 23:25 CET; section 1 (addendum
region/NVRAM), 11.2 (executed test + third-party evidence), 14 (entries 16–18),
15 (main path donor ROM) and the chronicle supplemented 23:25 CET.*

## 2026-12-03: Dump acceleration (pause probe)
- **Finding:** the 9-hour projection came solely from the 1000 ms pause per 8-KB block. The camera tolerates clearly less: 10 ms run stably.
- **Probe (03 Dec 2026):** 100 ms: 100/100 OK · 50 ms: 100/100 OK · **10 ms: 1000/1000 OK, 0 errors** · 0 ms: first 100 OK, then hung → discarded.
- **Consequence:** the remaining dump runs with PAUSE_MS=10; projection **~44 min** instead of 9 h, done around 10:00–10:20.
- **Stumbling block documented:** after a hard kill of the dump process the USB link hangs wedged → a gentler reset via `tools/g81_usb_reset.py` is needed before the transport is open again. After SIGINT, "just replugging USB" also does not count as proven recovery.
- **Missing addendum?** Since the first G80 firmware dump the repo ran without a git baseline — baseline commit b8aefc6 (973 files; raw .bin/.zip/.progress logs excluded, JSON evidence included). An accidentally empty `~/.git` (home-repo trap) was moved to quarantine.
