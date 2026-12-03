# LUMIX G81 — 29:59 Recording Limit: Findings Report

Session limits-search-LM-A, 2026-12-03. Pure static analysis of `decoded modules` (no flashing, no firmware file modified).

**Result: core hypothesis VERIFIED.** 0x1A5A4 (1799×60) and 0x15F5E (1799×50) in program.bin @0x2C6C18/0x2C6C1C are the 29:59 field limits (NTSC/PAL). Reader, comparison, and counter are identified; a patchable candidate is named.

## 1) VA-map question resolved (the premise was wrong)

- The 0x01F8xxxx pool words are **runtime RAM pointers to global structures (BSS)**, not file VAs. There is therefore no static file↔VA delta for them — searching for one was doomed to fail.
- program.bin is a flat raw Thumb image: **code file offset = VA within the image** (load base ≈ 0). Literal pools are referenced purely PC-relative (LDR Rt,[pc,#imm]); that is why the absolute F8DF backref scan found nothing.
- Proof: LDR r0,[pc,#0x28] @0x2C6BEA → exactly pool 0x2C6C14.

## 2) The limit chain (all offsets = file offsets in program.bin)

**Getter 0x2C692C** — `get_mode_limit(mode)` (Thumb, PUSH {r4,lr}, TBB dispatcher @0x2C693E, 26 cases):
```
0x2C692C  push {r4,lr}; cmp r0,#0x19; bhs default
0x2C693E  tbb [pc,r0]                    ; table @0x2C6942, base 0x2C6942
  case 0x00 -> 0x2C695C: ldr r0,[pc,#0x2B8]  ; pool 0x2C6C18 -> 0x0001A5A4 = 1799*60 (NTSC)
  case 0x09 -> 0x2C6984: ldr r0,[pc,#0x294]  ; pool 0x2C6C1C -> 0x00015F5E = 1799*50 (PAL)
  (further cases: movw constants 0x6969, 0x4646, 0x34B4, 0x2A2A, 0x1515, 0xD2D2, 0xAFAF,
   0x57D7, 0x3A8F, 0x2BEB, 0x707 — shorter limits/IDs of other recording modes)
```
1799 s = 29:59; ×60/×50 = field/frame limit. **Both values occur exactly once each in the ENTIRE decoded firmware (all 23 .bin files)** — no second patch location, no movw/movt pair.

**Comparison function 0x2BB0C0** — `rec_mode_ok(mode)`: returns 1 = continue recording allowed, 0 = limit reached/mode invalid:
```
0x2BB0C6  bl 0x9F3F6            ; system state
0x2BB0D6  bl 0x2BB0B0            ; mode availability check
0x2BB12E  bl 0x2C692C            ; r0 = limit(mode)
0x2BB13A  ldr r1,[pc,#0x4C]      ; -> 0x1F811D8 (RAM global)
0x2BB13C  ldr r1,[r1,#0x4C]      ; r1 = current recording field counter
0x2BB13E  cmp r0,r1              ; limit vs. counter
0x2BB140  bhs 0x2BB144           ; limit >= counter -> OK (r4 stays 1)
0x2BB142  movs r4,#0             ; counter > limit -> return 0
```

**Setter 0x2C6700** — `set_rec_state(mode, count)`:
```
0x2C6702  ldr r4,[pc,#0xEC]      ; -> 0x1F811D8
0x2C6704  adds r4,#0x48
0x2C6706  strb r0,[r4]           ; mode byte  @ 0x1F811D8+0x48
0x2C6708  str  r1,[r4,#4]        ; counter    @ 0x1F811D8+0x4C  <- the compared value
0x2C670A  bl 0x2BB2E2 / 0x2BB1BA / 0x2BB2AA   ; re-evaluate flags
```
0x2C672C = the reset counterpart (only clears the mode byte).

**Consumer 0x2BB1BA** — calls 0x2BB0C0; result 0 → mode table walk (fallback/switching, 0x2BB1BA+0xE8 ff.), result 1 → returns unchanged. Callers of 0x2BB1BA: 0x2C0402, 0x2C0418, 0x2C353A, 0x2C6716, 0x2C6742 — all state propagation in the recorder/mode management (e.g. 0x2C0402: `ldr r0,[pool]; ldrb r0,[r0,#0x48]; bl 0x2BB1ba; strb` into the status struct). The stop call itself goes through the mode flags resulting from 0 = "limit reached" to the rec state machine (0x2BB0C0 → 0x2BB1ba result is distributed as a byte into status words via bfi/strb, 0x2C03D8–0x2C0424).

## 3) Patch candidate (THE LIMIT LEVER)

File: `the decoded program.bin`

| Offset | current | old bytes | new bytes (proposal) | effect |
|---|---|---|---|---|
| 0x2C6C18 | 0x0001A5A4 (1799×60) | A4 A5 01 00 | 04 7E 05 00 (0x57E04 = 5999×60) | NTSC: 99:59 |
| 0x2C6C1C | 0x00015F5E (1799×50) | 5E 5F 01 00 | AE 93 04 00 (0x493AE = 5999×50) | PAL: 99:59 |

Alternatively "quasi unlimited": set both words to 0x7FFFFFFF (FF FF FF 7F) — the comparison is `bhs` (unsigned 32-bit), the counter is u32. Either change affects ONLY this one comparison; all other limits (4-GB FAT split in postboot2, SplitRecTime 0x1B7740, thermal) remain untouched.

**Risks/notes:**
- 1799 s may also be decoded elsewhere as a seconds value (29:59) in the OSD/timer path — the display countdown could render inaccurately above 29:59 even though the stop no longer triggers. However, there are NO further occurrences of 0x1A5A4/0x15F5E in program.bin and no movw/movt encoding; a separate 1799-second limit would be encoded as the decimal constant 0x707 (1799) — 0x707 shows up as a getter case return (movw r0,#0x707 @0x2C6938/case 0x18)! That is a second suspect for a seconds comparison, but it could not be tied to a direct rec stop (it is used via the 0x2BB0C0 quality query). When patching, first change ONLY the two pool values and test live.
- The 29:59 stop triggers via the field counter [0x1F811D8]+0x4C; postboot2's 1,800,000-ms values are muxer/split logic, not the stop.

## 4) Verification in this session

- Capstone 5.0.7 linear sweep (skipdata) over 0x900000 → complete BL/BLX xref map (`bl-xrefs-capstone.json`, 3,946 targets). The earlier hand-rolled BL scanner had an encoding bug (missing J bit) — its "no caller" results are obsolete.
- Getter callers: 0x2C692C ← bl @0x2BB12E (the only one). Comparison 0x2BB0C0 ← 4 callers around 0x2BB1E4 ff. Setter 0x2C6700 reads/writes exactly the compared structure.
- Uniqueness of the constants: scan of all 23 .bin files for both words (2-aligned LE32) → only the two pool addresses.

## Session files

- `the limit-search directory: CLIP-LIMIT-29-59-REPORT.md` (this report)
- `the limit-search directory: bl-xrefs-capstone.json` — full BL/BLX xref map
- `the limit-search directory: bl-xrefs.json` — (obsolete hand scan, kept for documentation)
- `the limit-search directory: disasm-2C6900-2C6D60.txt` — getter disassembly
- `the limit-search directory: consumer-2bb0c0.txt` — comparison function + surrounding context
- `the limit-search directory: stop-flow.txt` — setter/caller/mode-flow disassembly
