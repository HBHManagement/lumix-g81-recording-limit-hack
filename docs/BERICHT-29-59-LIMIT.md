# LUMIX G81 — 29:59-Aufnahmelimit: Fundbericht
Session limitsuche-LM-A, 03.12.2026. Reine Statikanalyse von `dekodierte Module` (kein Flash, keine Firmware-Datei geändert).

**Ergebnis: Kern-Hypothese VERIFIZIERT.** 0x1A5A4 (1799×60) und 0x15F5E (1799×50) in program.bin @0x2C6C18/0x2C6C1C sind die 29:59-Feld-Limits (NTSC/PAL). Leser, Vergleich und Zähler sind identifiziert; patchbarer Kandidat benannt.

## 1) VA-Map-Frage geklärt (Prämisse war falsch)
- Die 0x01F8xxxx-Pool-Wörter sind **Laufzeit-RAM-Zeiger auf globale Strukturen (BSS)**, keine File-VAs. Es gibt daher kein statisches File↔VA-Delta für sie — die Suche danach war zum Scheitern verurteilt.
- program.bin ist ein flaches RAW-Thumb-Image: **Code-File-Offset = VA innerhalb des Images** (Load base ≈ 0). Literal-Pools werden rein PC-relativ (LDR Rt,[pc,#imm]) referenziert; deshalb fand der absolute F8DF-Backref-Scan nichts.
- Beweis: LDR r0,[pc,#0x28] @0x2C6BEA → exakt Pool 0x2C6C14.

## 2) Die Limit-Kette (alle Offsets = File-Offsets in program.bin)

**Getter 0x2C692C** — `get_mode_limit(mode)` (Thumb, PUSH {r4,lr}, TBB-Dispatcher @0x2C693E, 26 Cases):
```
0x2C692C  push {r4,lr}; cmp r0,#0x19; bhs default
0x2C693E  tbb [pc,r0]                    ; Tabelle @0x2C6942, Base 0x2C6942
  case 0x00 -> 0x2C695C: ldr r0,[pc,#0x2B8]  ; Pool 0x2C6C18 -> 0x0001A5A4 = 1799*60 (NTSC)
  case 0x09 -> 0x2C6984: ldr r0,[pc,#0x294]  ; Pool 0x2C6C1C -> 0x00015F5E = 1799*50 (PAL)
  (weitere Cases: movw-Konstanten 0x6969, 0x4646, 0x34B4, 0x2A2A, 0x1515, 0xD2D2, 0xAFAF,
   0x57D7, 0x3A8F, 0x2BEB, 0x707 — kürzere Limits/IDs anderer Aufnahmemodi)
```
1799 s = 29:59; ×60/×50 = Feld-/Frame-Limit. **Beide Werte kommen in der GESAMTEN dekodierten Firmware (alle 23 .bin) exakt je einmal vor** — kein zweiter Patch-Ort, kein movw/movt-Paar.

**Vergleichsfunktion 0x2BB0C0** — `rec_mode_ok(mode)`: rückgibt 1 = weiter drehen erlaubt, 0 = Limit erreicht/Modus ungültig:
```
0x2BB0C6  bl 0x9F3F6            ; System-State
0x2BB0D6  bl 0x2BB0B0            ; Modus-Verfügbarkeitscheck
0x2BB12E  bl 0x2C692C            ; r0 = Limit(mode)
0x2BB13A  ldr r1,[pc,#0x4C]      ; -> 0x1F811D8 (RAM-Global)
0x2BB13C  ldr r1,[r1,#0x4C]      ; r1 = aktueller Aufnahme-Feldzähler
0x2BB13E  cmp r0,r1              ; Limit vs. Zähler
0x2BB140  bhs 0x2BB144           ; Limit >= Zähler -> OK (r4 bleibt 1)
0x2BB142  movs r4,#0             ; Zähler > Limit -> Rückgabe 0
```

**Setter 0x2C6700** — `set_rec_state(mode, count)`:
```
0x2C6702  ldr r4,[pc,#0xEC]      ; -> 0x1F811D8
0x2C6704  adds r4,#0x48
0x2C6706  strb r0,[r4]           ; Modus-Byte  @ 0x1F811D8+0x48
0x2C6708  str  r1,[r4,#4]        ; Zähler      @ 0x1F811D8+0x4C  <- der verglichene Wert
0x2C670A  bl 0x2BB2E2 / 0x2BB1BA / 0x2BB2AA   ; Flags neu bewerten
```
0x2C672C = Reset-Gegenstück (löscht nur das Modus-Byte).

**Verbraucher 0x2BB1BA** — ruft 0x2BB0C0; Ergebnis 0 → Modus-Tabellen-Walk (Fallback/Umschalten, 0x2BB1BA+0xE8 ff.), Ergebnis 1 → unverändert zurück. Caller von 0x2BB1BA: 0x2C0402, 0x2C0418, 0x2C353A, 0x2C6716, 0x2C6742 — alles Zustands-Propagierung im Rekorder-/Mode-Management (Bsp. 0x2C0402: `ldr r0,[pool]; ldrb r0,[r0,#0x48]; bl 0x2BB1ba; strb` ins Status-Struct). Der Stop-Call selbst geht über die aus 0 = „Limit erreicht" resultierenden Mode-Flags an die Rec-State-Machine (0x2BB0C0 → 0x2BB1ba-Ergebnis wird als Byte in Statuswörtern via bfi/strb verteilt, 0x2C03D8–0x2C0424).

## 3) Patch-Kandidat (HEBEL DES LIMITS)

File: `die dekodierte program.bin`

| Offset | aktuell | Bytes alt | Bytes neu (Vorschlag) | Wirkung |
|---|---|---|---|---|
| 0x2C6C18 | 0x0001A5A4 (1799×60) | A4 A5 01 00 | 04 7E 05 00 (0x57E04 = 5999×60) | NTSC: 99:59 |
| 0x2C6C1C | 0x00015F5E (1799×50) | 5E 5F 01 00 | AE 93 04 00 (0x493AE = 5999×50) | PAL: 99:59 |

Alternativ „quasi unbegrenzt": beide Worte auf 0x7FFFFFFF (FF FF FF 7F) — Vergleich ist `bhs` (unsigned 32-bit), Zähler ist u32. Beides wirkt NUR auf diesen einen Vergleich; alle anderen Limits (4-GB-FAT-Split in postboot2, SplitRecTime 0x1B7740, Thermik) bleiben unberührt.

**Risiken/Hinweise:**
- 1799 s ist möglicherweise auch als Sekundenwert (29:59) woanders im OSD/Timer-Pfad dekodiert — Display-Countdown könnte bei >29:59 unsauber zeigen, auch wenn der Stopp nicht mehr greift. In program.bin gibt es aber KEINE weiteren 0x1A5A4/0x15F5E-Vorkommen und keine movw/movt-Encodierung; ein separates 1799-Sekunden-Limit wäre als Dezimal-Konstante 0x707 (1799) codiert — 0x707 taucht als Getter-Case-Rückgabe auf (movw r0,#0x707 @0x2C6938/Case 0x18)! Das ist ein Zweitverdächtiger für einen Sekunden-Vergleich, konnte aber keinem direkten Rec-Stop zugeordnet werden (wird über 0x2BB0C0-Qualitätsabfrage verwendet). Beim Patchen zuerst NUR die beiden Pool-Werte ändern und live testen.
- Der 29:59-Stopp greift übers Feldzähler [0x1F811D8]+0x4C; postboot2s 1.800.000-ms-Werte sind Muxer/Split-Logik, nicht der Stopp.

## 4) Verifizierung dieser Session
- Capstone-5.0.7-Linear-Sweep (skipdata) über 0x900000 → vollständige BL/BLX-Xref-Map (`bl-xrefs-capstone.json`, 3.946 Ziele). Der frühere handgerollte BL-Scanner hatte einen Encodierungsfehler (fehlendes J-Bit) — seine „kein Caller"-Ergebnisse sind obsolet.
- Getter-Caller: 0x2C692C ← bl @0x2BB12E (einziger). Vergleich 0x2BB0C0 ← 4 Caller um 0x2BB1E4 ff. Setter 0x2C6700 liest/schreibt exakt die verglichene Struktur.
- Eindeutigkeit der Konstanten: Scan aller 23 .bin auf beide Wörter (2-aligned LE32) → nur die zwei Pool-Adressen.

## Dateien dieser Session
- `das Limit-Such-Verzeichnis: BERICHT-29-59-Limit.md` (dieser Bericht)
- `das Limit-Such-Verzeichnis: bl-xrefs-capstone.json` — BL/BLX-Xref-Map gesamt
- `das Limit-Such-Verzeichnis: bl-xrefs.json` — (obsoletter Handscan, zur Dokumentation)
- `das Limit-Such-Verzeichnis: disasm-2C6900-2C6D60.txt` — Getter-Disassembly
- `das Limit-Such-Verzeichnis: consumer-2bb0c0.txt` — Vergleichsfunktion + Umfeld
- `das Limit-Such-Verzeichnis: stop-flow.txt` — Setter/Caller/Mode-Flow-Disassembly
