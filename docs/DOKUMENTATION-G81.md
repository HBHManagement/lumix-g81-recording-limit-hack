# Lumix G81 — Aufhebung des 30-Minuten-Aufnahmelimits
## Vollständige Projektdokumentation

**Stand:** 13. November 2026, 21:45 CET
**Projektordner:** (privat, nicht Teil des öffentlichen Repos)
**Gerät:** Panasonic Lumix DMC-G81 (EU), Firmware V1.60
**Bearbeiter:** Hermes Content-Sekretär (DeepSeek V4.1 Flash), Auftraggeber: Holme Bengt Heil

---

## 1. Kurzfassung für Eilige

Das 30-Minuten-Limit ist **nicht** durch Suchen und Ändern eines Bytes im
Konfigurationsspeicher der Kamera zu beseitigen. Das ist das Ergebnis von rund
neun Stunden Arbeit, zwölf Messreihen und drei unabhängigen Modellgutachten.

Was belegt ist:

- Der Speicherauszug der Kamera ist entschlüsselt und lesbar, aber er enthält
  die Zahl 1800 (Sekunden) in keiner Bytebreite und keiner Endianness.
- Das offizielle Firmware-Image V1.60 ist für G80, G81 und G85 **byte-identisch**.
  Ein US-Gerät mit demselben Image nimmt unbegrenzt auf — der Unterschied liegt
  also nicht in einer modellspezifischen Datei, sondern in körpergebundenen
  Daten oder in einer Laufzeitentscheidung des Codes.
- Der Programmcode (`03_program.bin`, 9,4 MB) hat 8,0 Bit Entropie pro Byte.
  Er ist damit statistisch nicht von Chiffrat oder komprimierten Daten zu
  unterscheiden. Ein Disassembly ist auf diesem Material nicht möglich.
- Die EEPROM-Module aus dem Firmwarepaket (11, 12, 13) haben exakt die Größe
  unserer Kameradumps, sind aber verschlüsselt: 0,4 % Byte-Übereinstimmung,
  das ist der Zufallswert. Sie taugen nicht als „virtueller Donor".

Was daraus folgt: Es gibt genau zwei Wege, die noch offen sind. Ein
**Donor-Dump** von einem limitfreien Gerät (US/AU/HK), oder ein **externer
HDMI-Recorder**. Alles andere ist laut Messlage Zeitverbrennung.

**Nachtrag 13.11., 23:20 (Messung am Gerät + Fremdbelege):** Der Abbruch liegt
bei **29:59**, also zeitbasiert — nicht bei 4 GiB. Damit ist die Zeitgrenze der
Suchgegenstand. Von außen bestätigt: die **US-Version der G85 hat keine
29:59-Grenze**, obwohl das Firmware-Image identisch ist; die **AU-G85** hat
sogar alle Bildraten und unbegrenzte Aufnahme (EOSHD 25492). Der Unterschied
liegt damit in **Regions-/NVRAM-Daten**, nicht im Image — ein Patch im Image
wäre der falsche Hebel. Der Regionsschalter im Service-Menü hilft nicht (EU
bleibt EU). Der tragfähige Weg ist ein **Donor-ROM** (AU/US-G85), den der
Spender über die kameraeigene Funktion `ROM BACKUP → DSC→SD` **ohne
Hardwareeingriff** ausgeben kann. Details in 11.2.

Die Kamera ist unversehrt. Es wurde zu keinem Zeitpunkt etwas in sie
geschrieben — nur gelesen.

---

## 2. Ziel, Randbedingungen, Nicht-Ziele

### 2.1 Ziel

Die G81 soll länger als 29:59 Minuten am Stück intern aufnehmen. Reversibel.
Ohne das Gerät zu beschädigen.

### 2.2 Warum es das Limit überhaupt gibt

Kameras, die länger als 30 Minuten am Stück aufnehmen können, gelten im
EU-Zollrecht als Videokameras und unterliegen einem höheren Einfuhrzoll als
Digitalkameras. Hersteller begrenzen deshalb vorsorglich die Aufnahmezeit, um
die günstigere Zollklasse zu halten. Betroffen sind praktisch alle
Fotoapparate mit Videofunktion, die vor 2019 in die EU eingeführt wurden.

Die Sperre ist damit **keine Hardwaregrenze und keine thermische Schutzfunktion**.
Dasselbe Modell nimmt in den USA, in Australien und in Asien unbegrenzt auf.
Ein thermisches Limit existiert zusätzlich und unabhängig davon; es ist nicht
Gegenstand dieses Projekts.

### 2.3 Randbedingungen

| Bedingung | Wert |
|---|---|
| Gerät im Eigentum des Auftraggebers | ja, gekauft, keine Miete |
| Eingriffe bisher | ausschließlich lesend |
| Budget Werkzeug/Modelle | ca. 100 EUR |
| Kauf eines zweiten Geräts | ausgeschlossen |
| Zeitdruck | keiner |
| Harte Vorgabe | lieber kein Ergebnis als eine kaputte Kamera |

### 2.4 Nicht-Ziele

- Kein Unlock über einen Hardwareeingriff (NAND-Auslöten, Testpoints, SPI-Flash).
  Kein Equipment, hohes Risiko, verstößt gegen die harte Vorgabe.
- Kein Experiment mit tiefen PTP-Service-Kommandos. Andrew (EOSHD) hat damit
  seine G9 II zum Absturz gebracht; ohne Ersatzkamera nicht vertretbar.
- Keine Veröffentlichung des Dumps. Er enthält die Seriennummer.

---

## 3. Chronologie — was tatsächlich passiert ist

| Zeit | Vorgang | Art |
|---|---|---|
| 13.11., vormittags | Recherche: EOSHD-Threads 25492 und 90652, GitHub-Archive, l-rumors-Übersicht gelesen und archiviert | lesend |
| 13.11., 12:40 | Firmware V1.60 von Panasonic geladen, entpackt, Container geparst | offline |
| 13.11., 12:43 | 23 Module aus dem UPD-Container geschnitten | offline |
| 13.11., 12:48 | `lumix_upd.py` um `romtxt2bin` erweitert | Werkzeug |
| 13.11., 13:13 | Dokumentationspaket und Linkliste angelegt | offline |
| 13.11., ~15:00 | Zweitmeinung Runde 1 (Claude Opus) auf Basis des Recherchestands | Modell |
| 13.11., 16:05 | Windows-Arbeitsplatz eingerichtet, Toolkit übertragen, Ende-zu-Ende getestet | offline |
| 13.11., 16:18 | Erster Kamera-Kontakt per USB: Windows erkennt `DMC-G81`, kein Treiber, kein Mount. Nur Diagnose | **lesend am Gerät** |
| 13.11., 16:39 | **ROM-Dump gezogen**: Service-Mode, `ROM BACKUP → DSC→SD`. Zwei Textdateien auf der SD-Karte | **lesend am Gerät** |
| 13.11., 16:40 | Konvertierung, Hash-Abgleich Windows ↔ Mac, Rückkonvertierung byte-identisch | offline |
| 13.11., 16:51–17:10 | Zweitmeinung Runde 2: Beweispack an Opus 4.8, Grok 4.7, Qwen 3.8, Gemini | Modelle |
| 13.11., 17:11 | Synthese der Runde 2 | offline |
| 13.11., 17:14 | Firmware-Pakete G80 und G85 zusätzlich geladen, Hashes verglichen | offline |
| 13.11., 19:40–19:53 | Vertiefte Dump-Forensik: Krypto-Orakel, KPA-Test, Slot-Decoder, Konstantenscan, Blockdiff | offline |
| 13.11., 21:30 | Drittes Gutachten (Sinn und Erfolgsaussicht) angesetzt; Zwischengutachten Gemini 3.1 Pro eingeholt | Modell |
| 13.11., 21:33 | Nutzer erhöht OpenRouter-Tageslimit 5 → 7 USD; Opus-4.8-Gutachten sofort manuell gefahren (rund 0,21 USD) statt auf 01:28 zu warten | Modell |
| 13.11., 23:10 | Windows-PC abgeschaltet. Vorher geprüft: kein laufender Dump, kein Analyse-Job, Kamera nicht angesteckt — kein Datenverlust | offline |
| 13.11., 23:15 | **Test 11.2 ausgeführt: Stopp bei 29:59, unabhängig von der Dateigröße → Zeitgrenze, keine Größengrenze.** Suchgegenstand damit definiert (1799 s) | **am Gerät, lesend** |
| 15.11., nachmittags | Vierte Gutachtenrunde: Nachtrag N1–N4 mit Primärzitaten in `ANALYSE-4-INPUT.md`, dann **GLM 5.3 als Prüfer** gefahren (`ANALYSE-4-GLM-5.3.md`, 0,0039 USD). Ergebnis: Donor-ROM-Weg trägt seine Prämisse nicht mehr (N2), Firmware-Patch endgültig Nebenweg, Umgehung über HDMI als einziger heute funktionierender Weg belegt | Modell |
| 13.11., 23:20 | Fremdbelege nachgesehen (US-Anleitung, EOSHD 25492, recordinglimits): Firmware-Image regionsgleich, Zeitgrenze nicht; AU-G85 = unbegrenzt; Regionsschalter hilft nicht; Drittprojekt Loomix sucht Donor-ROM über `ROM BACKUP → DSC→SD`. Firmware-Patch auf Nebenweg zurückgestuft, Donor-ROM wird Hauptweg | lesend, im Netz |

**Am Gerät wurde in der gesamten Zeit genau zweierlei getan:** USB anstecken und
im Gerätemanager schauen; und der Service-Mode-Dump. Beides lesend. Es wurde
nichts geschrieben, nichts geflasht, keine Region verstellt, kein ROM LOAD.

---

## 4. Das Gerät

| Merkmal | Wert |
|---|---|
| Modell | Panasonic Lumix DMC-G81 |
| Modellcode (Firmware) | MC361 |
| Firmware-Stand | V1.60 (keine neuere Revision verfügbar) |
| Schwestermodelle | G80 (Europa, identisch), G85 (US/Kanada) |
| Kleinere Variante derselben Generation | GX80 / GX85 |
| USB-Kennung | `VID_04DA` / `PID_2370` (Panasonic) |
| USB-Zustand unter Windows | `CM_PROB_FAILED_INSTALL` — Gerät enumeriert, kein Inbox-Treiber |
| Massenspeicher-Mount | nein (nur über Kartenleser) |
| Zustand nach allen Eingriffen | funktionsfähig, unverändert |

---

## 5. Der ROM-Dump

### 5.1 Prozedur

Im EOSHD-Thread bestätigt, von mehreren G81/G80/GX80-Nutzern durchgeführt:

1. Kamera ausschalten, Modus-Wahlrad auf **P**, Antrieb auf **Einzelbild**.
2. **DISP + AF/AE LOCK + Rechts (WB)** gedrückt halten und Kamera einschalten.
3. Einmal **Wiedergabe** drücken, dann **MENU**.
4. Im Setup-Menü auf der **letzten Seite**: **ROM BACKUP** → **DSC→SD**.
5. Ergebnis: zwei `.txt`-Dateien im Wurzelverzeichnis der SD-Karte.

Das Verfahren liest den Speicher aus und schreibt ihn auf die Karte. Es schreibt
nichts in die Kamera. Es ist der einzige Schritt, den wir am Gerät ausgeführt
haben, und er ist beliebig wiederholbar.

### 5.2 Dateien und Hashes

| Datei | Größe | SHA-256 |
|---|---|---|
| `G81U.TXT` | 50.427 B | (Rohdump, ASCII, byte-swapped) |
| `G81F.TXT` | 133.951 B | (Rohdump, ASCII, byte-swapped) |
| `G81U.bin` | 18.432 B (0x4800) | — (Hash bewusst weggelassen: gerätespezifischer Dump) |
| `G81F.bin` | 49.152 B (0xC000) | — (Hash bewusst weggelassen: gerätespezifischer Dump) |

Konvertierung: `python3 tools/lumix_upd.py romtxt2bin <datei.txt> <datei.bin>`
(32 Byte pro Zeile). Auf Windows und Mac durchgeführt, Hashes identisch,
Rückkonvertierung mit `cmp` byte-identisch.

Laut Dump-Header: `AREA=UPDATE` (0x2400 Wörter) und `AREA=FIX ADJUST`
(0x6000 Wörter).

### 5.3 Formatregel — der entscheidende Fund

Beide Dumps sind **16-Bit-Wort-byte-swapped**:

```
plain[i] = raw[i ^ 1]
```

Nach diesem Tausch ist der Inhalt **Klartext**, keine Verschlüsselung. Vorher
sieht er wie Rauschen aus — das ist der Grund, warum die erste Analyserunde
an diesem Punkt hängen blieb.

Sichtbar werden danach Record-Signaturen `00 00 50 61 6e 61` (`"\0\0Pana"`)
bei `0x0000`, `0x0e00`, `0x1000`, `0x1200`, `0x1600`, `0x2000`.

Weitere vermessene Felder:

- Byte `+0x12` im U-Dump = `0x0b`. **Korrektur 13.11., 22:1x:** `0x0b` und `0x12`
  sind **nicht** zwei Werte desselben Feldes. `0x0b` ist der Wert an Offset
  `+0x12`; `0x12` ist der **Offset selbst**. Im F-Klartext steht an `+0x12`
  `0x00` — dort beginnt kein Pana-Record, sondern der ASCII-Serienblock
  `EX2R03020400`. Ein Regionscode ist daraus nicht ableitbar.
- `+0x10..0x11` = `48 00`, `+0x14..0x15` = `01 02` (Record `@0x0000` im U-Dump).
- **Gestrichen (22:1x):** „U und F unterscheiden sich in nur 50 von 512
  verglichenen Bytes." Der Vergleich ist ungültig. Die 50 abweichenden Bytes
  stammen aus dem Vergleich von Blöcken **innerhalb** des U-Dumps
  (`@0x0000` gegen `@0x0e00` und `@0x1000`), nicht aus einem Vergleich U gegen F.
  Siehe 5.7.

### 5.4 Struktur

Die Payload-Blöcke sind 0x200 Byte lang. Zwei Lesarten liegen vor und sind
**nicht gegeneinander entschieden**:

| Lesart | Aussage | Quelle |
|---|---|---|
| A | Vier Blöcke, wortgleich wiederholt → Schreibverfahren der Kamera | `notes/DUMP-STRUKTUR-GEFUND.md` |
| B | Erster Block @0x0000 ist die aktive Konfiguration, die Kopien @0x0e00 und @0x1000 sind genullte Schatten | Blockdiff vom 13.11., 19:5x |

Lesart B stützt sich darauf, dass nur der erste Block gesetzte Felder trägt:
`+0x76 = 0x0008`, `+0x88 = 0x0005`, `+0x89 = 0x0905`. In den Folgeblöcken
stehen an diesen Stellen Nullen.

Dieser Widerspruch ist für einen späteren Schreibversuch **kritisch**: Bei
Lesart A müsste ein geänderter Wert in allen vier Blöcken stehen, bei Lesart B
nur im ersten. Vor jedem Schreiben muss er aufgelöst sein. Er ist einer der
Gründe, warum bisher nichts geschrieben wurde.

### 5.5 Kandidatenfelder (Hypothesen, nicht belegt)

| Offset | Werte | Deutung |
|---|---|---|
| `0x170–0x178` | 35 · 50 · 160 · 30 · 60 | Sekundenfamilie, Kontext dünn |
| `0x22c` / `0x232` | 29 / 30 | möglicherweise Duty-WARNING / Duty-MAX |
| `+0x176` | 30 (LE) | einziger Wert aus der 30-Minuten-Familie im U-Dump |

Diese Felder sind **nicht** als Fundstelle zu lesen. Es gibt keinen Wert 1800,
und 30 ist als Sekundenzahl für ein 30-Minuten-Limit die falsche Einheit. Die
Felder bleiben als Kandidaten dokumentiert, damit sie bei einem Donor-Vergleich
sofort geprüft werden können.

### 5.6 Was im F-Dump steht

| Bereich | Inhalt | Bewertung |
|---|---|---|
| `0x0000`, `0x0020`, `0x0040` | ASCII-Serienblöcke (`EX2R03020400`, `XM3D3A010035`, `9X32310061`) | Identität, nicht veröffentlichen |
| `0x0b80–0x0e42` | 176 Records à 4 Byte = (LE16 Schlüssel, LE16 Wert) | LUT-/Tabellenindizes, Werte monoton 2077 → 3518, kein 1800 |
| `0x2800–0x2b90` | 200 × LE16, Werte 1740–1775, Standardabweichung 6,7 | analoge Messreihe (Gain/Offset), **kein** Limitfeld |
| gesamt | 68,9 % Nullanteil, 435 Nicht-Null-Segmente, alle ≤ 400 B | Kalibrierdaten, kein Programmcode |

### 5.7 Korrektur: U und F sind zwei Speicherbereiche, keine zwei Regionen

Nachgemessen am 13.11.2026, 22:1x (Auslesen der `AREA`-Header aus `G81U.TXT`
und `G81F.TXT`, Klartextvergleich der ersten 512 Byte beider `.bin`):

| Merkmal | U-Dump | F-Dump |
|---|---|---|
| Export-Bereich im Header | `UPDATE` | `FIX ADJUST` |
| Klartextgröße | 18.432 B | 49.152 B |
| Feld `@0x0000` im Klartext | Pana-Record (`00 00 50 61 6e 61`) | ASCII-Serie `EX2R03020400` |
| Byte `+0x12` im Klartext | `0x0b` | `0x00` |

Der Service-Mode schreibt **je Bereich eine Datei**, nicht zwei Fassungen
derselben Daten. Ein Byte-Vergleich U gegen F ist gegenstandslos: verschiedene
Bereiche, verschiedene Längen, verschiedene Felder. Die Kennungen `0x0b`/`0x12`
sind Bereichs-, keine Regionscodes.

**Risikopunkt daraus** (übernommen aus dem Opus-Gutachten, Abschnitt 9.4/9.5):
Der Export umfasst nur die Bereiche `UPDATE` und `FIX ADJUST`. Er ist ein
**Fenster** in den nichtflüchtigen Speicher, nicht der ganze. Das Nullresultat
„kein `1800` in den Dumps" belegt deshalb nur: nicht in diesem Fenster.

---

## 6. Die Firmware

### 6.1 Bezug und Hash-Identität

Von Panasonic offiziell geladen (Stand 13.11.2026): Firmware-Update V1.60 für
G80, G81 und G85.

| Datei | SHA-256 |
|---|---|
| `G80__V16_official.zip` | `1e6314d914d16aef7a62e74d19cd87fc28464bb30c9791c7ad3b4831559580fe` |
| `G81__V16_official.zip` | `db10e270846a144523ba4ede726031cef0ad22639dcdcb5070378418564d5291` |
| `G85__V16_official.zip` | `d3d2a1194e8d9d83569b8bc1d56a21a3267d89c7812a4e969333b9f46e1d2c65` |
| enthaltene `.bin` (alle drei) | `49aa4cc9d1a511198749c8de5f1a48212f7bec8739ffe913c0c77b4f7f8c8c6e` |

Die ZIPs unterscheiden sich (Kompressionsdetails, Zeitstempel), die enthaltenen
Firmware-Images sind **bit-identisch**, 76.730.368 Bytes.

**Folge:** Ein Image bedient alle drei Modelle. Eine modellspezifische Datei,
die das Limit trägt, gibt es nicht. Wer ein US-Gerät mit demselben Image
betreibt, nimmt unbegrenzt auf.

### 6.2 Container-Struktur (UPD)

| Offset | Inhalt |
|---|---|
| `0x000` | Magic `UPD\0` |
| `0x00c` | Modellcode `MC361` |
| `0x200` | Signaturblock `panasonic` + 16 Hash-Wörter |
| `0x25c + 0x48` | zweiter `UPD\0`-Kopf (echter Nutzlastbeginn) |
| `0x2b8` | Tabellenbeginn `loader1` |
| `0x0c00` | Nutzlastbeginn |

Tabelle: 24 Einträge, Stride `0x5c` (92 B). Je Eintrag 32-B-Name + u32-Felder.
CRC verifiziert, Version 1.60.

### 6.3 Module

23 Module wurden extrahiert; der Container listet 24 Einträge. Modul `04_storage`
liegt nicht als Datei vor (vermutlich Nulleintrag im Container).

| Modul | Größe (B) | Rolle |
|---|---|---|
| `00_loader1` | 4.096 | Modulindex, dekodiert: 4 Records + leere Slots |
| `01_loader2` | 32.768 | Bootloader-Stufe |
| `02_loader3` | 40.960 | Bootloader-Stufe |
| `03_program` | 9.437.184 | **Programmcode, 8,0 Bit Entropie** |
| `05_postboot1` | 4.194.304 | Post-Boot |
| `06_postboot2` | 6.291.456 | Post-Boot |
| `07_postboot3` | 131.072 | Post-Boot |
| `08_postboot4` | 131.072 | Post-Boot |
| `09_postboot5` | 1.835.008 | Post-Boot |
| `10_dram_sleep` | 6.144 | Sleep-Zustand |
| `11_eep_ow_a` | 18.432 | **EEPROM-Werksabbild, verschlüsselt** |
| `12_eep_ow_b` | 18.432 | **EEPROM-Werksabbild, verschlüsselt** |
| `13_eep_adjfix` | 49.152 | **EEPROM-Kalibrierabbild, verschlüsselt** |
| `14_music` | 3.538.944 | Signaltöne |
| `15_osdover` | 8.388.608 | OSD-Overlay |
| `16_osddata` | 8.388.608 | OSD-Daten |
| `17_koutei_kao` | 114.688 | Verarbeitungs-Pipeline |
| `18_avchd_info` | 16.384 | **video-relevant**, 94,5 % Nullbytes |
| `19_eep_net_a` | 131.072 | Netzwerk-EEPROM |
| `20_eep_net_b` | 131.072 | Netzwerk-EEPROM |
| `21_apu_boot` | 262.144 | Audio-Prozessor |
| `22_apu_inst` | 11.264 | Audio-Prozessor |
| `23_focus_selec` | 33.554.432 | Fokus-Auswahldaten |

### 6.4 Die EEPROM-Module sind kein Donor-Ersatz

| Modul | Größe | passt zu | SHA-256 |
|---|---|---|---|
| `11_eep_ow_a` | 18.432 | `G81U.bin` (18.432) | — (Hash bewusst weggelassen: gerätespezifischer Dump) |
| `12_eep_ow_b` | 18.432 | `G81U.bin` (18.432) | — (Hash bewusst weggelassen: gerätespezifischer Dump) |
| `13_eep_adjfix` | 49.152 | `G81F.bin` (49.152) | — (Hash bewusst weggelassen: gerätespezifischer Dump) |

Die Größen passen exakt. Der Inhalt passt nicht: **0,4 % Byte-Übereinstimmung**
(80 von 18.432 Bytes) — das ist der Zufallswert zwischen zwei verschiedenen
Klartexten. Die Module sind verschlüsselt oder verwürfelt.

Damit ist die naheliegende Idee tot, den Werkszustand aus dem Firmwarepaket als
„virtuellen Donor" gegen den Kameradump zu stellen. Man hätte damit zwei
Klartexte vergleichen können, ohne ein zweites Gerät zu kaufen. Es geht nicht.

---

## 7. Messprotokoll — wo das Limit nicht ist

Alle Messungen offline auf den lokalen Dateien. Reproduzierbar mit den unter
Abschnitt 12 genannten Werkzeugen.

### 7.1 Konstantensuche

| Suche | Bereich | Layouts | Treffer auf 1800 |
|---|---|---|---|
| beide Dumps | vollständig | u8, u16, u32; LE + BE; word-aligned + unaligned | **0** |
| `03_program.bin` | vollständig | 7 Layouts | **0** |
| Nachbarwerte 1799, 1798, 1797, 1770, 2000, 29, 30, 31 | beide Dumps | wie oben | nur kontextarme Einzeltreffer |

Ergänzend geprüft: keine `zlib`-, `gzip`-, `ELF`- oder `UBI`-Signatur in
`03_program.bin`; Chi² = 253 (Zufallsniveau).

### 7.2 Entropie

| Datei | Entropie (Bit/Byte) | Urteil |
|---|---|---|
| `03_program.bin` | 8,0 | von Chiffrat/Komprimat nicht unterscheidbar |
| `11_eep_ow_a` | 7,989 | dito |
| `12_eep_ow_b` | 7,988 | dito |
| `13_eep_adjfix` | 7,996 | dito |
| `18_avchd_info` | 0,436 | **94,5 % Nullbytes** → Null-Treffer, kein Fund |

**Konsequenz:** Ein Ghidra-Import von `03_program.bin` landet auf Rauschen.
Diese Erkenntnis hat einen der drei Vorschläge aus Runde 2 („Ghidra auf
program.bin") bereits vor dem ersten Klick erledigt.

### 7.3 Known-Plaintext- und XOR-Test

Angriff auf die EEPROM-Module: XOR gegen Nullfüllung, Suche nach sich
wiederholendem Schlüssel.

| Datei | stärkste Periode | p-Wert | Zufallsbasislinie | Urteil |
|---|---|---|---|---|
| `11_eep_ow_a` | 145 | 0,0055 | 0,0039 | kein Muster |
| `12_eep_ow_b` | 99 | 0,0051 | 0,0039 | kein Muster |
| `13_eep_adjfix` | 253 | 0,0046 | 0,0039 | kein Muster |

Byte-Histogramm flach, alle 256 Werte belegt. **Einfache XOR-Verschlüsselung ist
messbar ausgeschlossen.** Ein KPA findet hier nichts, weil er Klartext auf einer
Seite braucht — den haben wir nicht.

### 7.4 Fehlalarme, die als solche identifiziert wurden

| Fund | Warum kein Treffer |
|---|---|
| sieben Treffer `0x0708` im FIX-ADJUST-Bereich | liegen in einem Lauf von `0x08XX`-Wörtern → Kalibriertabelle. Von Opus 4.8 und Grok 4.7 unabhängig als Fehlalarm eingestuft |
| `avchd_info` (16.384 B) | 94,5 % Nullbytes, Null-Treffer |
| Messreihe `0x2800–0x2b90` (1740–1775) | Standardabweichung 6,7, kein konstanter Wert → analoge Kalibrierung |
| `+0x176` = 30 | Einzelwert ohne Kontext, falsche Einheit für ein 30-Minuten-Limit |

---

## 8. Was das bedeutet — und wo die bisherige Argumentation falsch war

### 8.1 Die falsche Schlussfolgerung

Bisherige Formulierung im Projekt: *„Firmware identisch ⇒ Limit nicht im Image."*

Das ist ein Fehlschluss. Richtig ist:

- Der **Code**, der bei 29:59 abbricht, liegt mit hoher Wahrscheinlichkeit im
  Firmware-Image. Er muss dort liegen, denn er wird auf jedem Gerät ausgeführt.
- Was sich zwischen limitfreien und limitierten Geräten unterscheidet, ist die
  **Entscheidung**, welcher Zweig dieses Codes läuft — also ein Flag, eine
  Regionskennung oder ein körpergebundener Wert.
- Das Image ist identisch, weil es beide Zweige enthält. Die Weiche wird zur
  Laufzeit gestellt.

Die korrekte Aussage lautet deshalb: *Das Limit ist nicht als modellspezifische
Datei im Image abgelegt, und es steht nicht als Konstante im Klartext-Dump.
Der Schalter liegt in körpergebundenen Daten, die wir nicht im Klartext haben.*

### 8.2 Warum das den Handlungsspielraum nicht vergrößert

Der korrigierte Satz klingt anders, ändert aber nichts an der Lage: Um den
Schalter zu finden, braucht man entweder den Code (durch 8,0 Bit Entropie
versperrt) oder einen zweiten Klartext-Dump zum Vergleich (Donor-Gerät).
Beides fehlt. Die Korrektur ist trotzdem wichtig, weil sie die erfolgversprechende
Suchrichtung verschiebt: **nicht** nach einem Zeitwert suchen, sondern nach
einer Regions-/Variantenkennung und dem Vergleich zweier Geräte.

### 8.3 Der Stand der drei Wege

| Weg | Stand | Aussicht |
|---|---|---|
| **Donor-ROM** von limitfreiem Gerät (US/AU/HK G85/G80/GX80) | kein Gerät, kein Kontakt. Loomix im EOSHD-Thread sucht seit 4.11. dasselbe, keine Antwort | **einziger softwarebasierter Weg** |
| **Magic Lumix** (Andrew, EOSHD): GX80 und S9 gehackt, Release zurückgehalten | Bedingung zuletzt 100.000 USD Spenden, kein Termin, G81-Port nicht zugesagt | Chance, aber nicht planbar |
| **Eigener Port** nach der Methode aus die Community-Firmware-Forschung | Methode beim GM5 bewiesen (NOR-Backup 32 MiB, modifizierte unsignierte Firmware installiert). Beim G81 scheitert sie an der Verschlüsselung des Programm-Moduls | hoch, aber nicht mit diesem Gerät als Erstversuch |
| **Externer HDMI-Recorder** | funktioniert heute, null Risiko, 300–500 EUR | **sofort verfügbar** |

Präzedenzfall aus dem eigenen Forschungsbaum, wichtig für die Erwartungshaltung:
Beim GM5 blieb das Programm-Modul **auch nach gefundenem AES-128-Key**
hoch-entropisch. Entschlüsselung ist dort nicht gelöst. Beim G81 wird das
Update-Paket vom dokumentierten GM5-Tool `panasonic_upd.py` nicht akzeptiert —
die Containergeneration unterscheidet sich.

---

## 9. Gutachten (Gemini 3.1 Pro, Opus 4.8 am 13.11.; GLM 5.3 am 15.11.2026)

**Nachtrag 21:34:** Das beauftragte Opus-Gutachten konnte um 21:30 nicht laufen
— das OpenRouter-Tageslimit des Keys (5 USD) war zu 99,99 % ausgeschöpft, Rest
0,0003 USD. Der Nutzer hat das Limit auf 7 USD erhöht (Rest danach 2,00 USD);
Opus 4.8 wurde daraufhin **sofort manuell** gefahren (Tagesverbrauch vorher
4,9997 USD, nachher 5,2052 USD → Laufkosten rund **0,21 USD**; Restbudget
1,79 USD, gemessen 21:43). Der für 01:28 CET geplante Cron-Wiederholungslauf
wurde storniert. Das Gutachten liegt in `ANALYSE-3-OPUS-4.8.md` und ist in
9.4 dokumentiert. Der nachstehende Abschnitt 9.1–9.3 bleibt als erster
Gutachter unverändert stehen.

Datei: `ANALYSE-3-GEMINI-3.1PRO.md`

### 9.1 Was es sagt

| Ausgang | Wahrscheinlichkeit |
|---|---|
| Limit weg, kein Hardwareeingriff, Kamera heil | 5 % |
| Limit weg, aber nur durch Schreiben mit Brick-Risiko | 15 % |
| Kein Unlock, aber belastbares Wissen | 60 % |
| Kein Unlock, nur Zeitverbrennung | 20 % |

Verdikt des Modells: der EEPROM-Weg sei ohne Donor-ROM „eine absolute Sackgasse",
weiteres Analysieren des eigenen Dumps ohne Vergleichsmaterial
Zeitverschwendung.

### 9.2 Was daran trägt

- **Die Logikkorrektur in Abschnitt 8.1** ist richtig und war der wertvollste
  Beitrag. Sie hat die obige Argumentation im Projekt korrigiert.
- **Die Warnung zu redundanten Blöcken**: ein geänderter Wert müsste je nach
  Lesart in allen Blöcken stehen, und eine unbekannte Integritätsprüfung macht
  das Patchen gefährlich. Das deckt sich mit dem Widerspruch in Abschnitt 5.4.
- **Die Kostenrechnung** (Break-Even gegenüber einem Recorder) ist brauchbar,
  auch wenn der Stundensatz willkürlich ist.

### 9.3 Was daran nicht trägt

| Behauptung des Modells | Bewertung |
|---|---|
| „Bei der GH4 ließ sich das Limit per USB-Skript aufheben" | nicht belegt, widerspricht der eigenen Recherche (PTP-Tiefenexperimente haben beim G9 II zum Absturz geführt). Als Gerücht behandeln, nicht als Weg |
| „Varianten-ID 0x12 = F/EU, also nur Regionskennung im EEPROM" | Spekulation. `0x0b` und `0x12` sind die Kennungen der beiden Dump-Bereiche (U/F), nicht nachweislich Regionscodes |
| „Vierfach wortgleich wiederholt" | steht im Widerspruch zur eigenen Blockdiff-Messung (Abschnitt 5.4). Das Modell hat die ältere Notiz übernommen, ohne den Widerspruch zu sehen |
| „Der billigste Test ist, den Recovery-Pfad an der laufenden Kamera zu üben" | irreführend. Der beschriebene Tastenweg öffnet den Initial-Settings-Screen und setzt Einstellungen zurück; er beweist **nicht**, dass ein gebrickter Bootloader wieder anspringt. Als Brick-Absicherung wertlos, als Einstellungs-Reset riskant |
| „ROM LOAD ist nur reversibel, wenn die Kamera noch bootet" | richtig, aber es ist ein Argument gegen den Schreibversuch, nicht für einen Test |

### 9.4 Zweitgutachten Opus 4.8 (13.11.2026, ~21:35, rund 0,21 USD)

Lauf über den Skill-Runner:
`ask_model.sh anthropic/claude-opus-4.8 ANALYSE-3-INPUT.md ANALYSE-3-OPUS-4.8.md`
Ergebnis: `ANALYSE-3-OPUS-4.8.md`, 10.114 Zeichen. Auftrag war ausdrücklich
„Prüfer, nicht Umsetzer" und „keine Ermutigung, sondern eine kalte Einschätzung".

**Verdikt in einem Satz (wörtlich):** technisch sauber gearbeitet, aber
strategisch eine Sackgasse. Begründung: die zentrale Unbekannte, *wo* die
Entscheidung fällt, sei unverändert offen, und eine der tragenden Annahmen
(Größen- statt Zeitlimit) sei nie verifiziert worden.

| # | Ausgang | Opus 4.8 | Gemini 3.1 Pro |
|---|---|---|---|
| 1 | Unlock ohne Hardwareeingriff | 4 % | 5 % |
| 2 | Unlock nur per Schreiben mit Brick-Risiko | 8 % | 15 % |
| 3 | Kein Unlock, aber belastbares Wissen | 55 % | 60 % |
| 4 | Kein Unlock, kein Wissen (Zeitverbrennung) | 33 % | 20 % |

Opus sieht den Ausgang 1/2 damit **halbiert** gegenüber Gemini und den
Irrationalitätsausgang deutlich größer. Einig sind sich beide nur in der
Mitte: der wahrscheinlichste Ausgang ist Erkenntnis ohne Unlock.

### 9.5 Prüfung der Opus-Behauptungen — nachgemessen, nicht geglaubt

| Opus-Behauptung | Nachmessung 13.11., 22:1x | Urteil |
|---|---|---|
| U-Dump gegen F-Dump ist ein kostenloser Teil-Donor; dieser Byte-Diff sei der entscheidende Test | `AREA : UPDATE` (18.432 B) gegen `AREA : FIX ADJUST` (49.152 B) — verschiedene Bereiche, verschiedene Längen, diff-untauglich | **widerlegt** |
| Byte `+0x12` = `0x0b` (U) gegen `0x12` (F) als Regionscode | `0x12` ist der **Offset**, nicht ein Wert; im F-Klartext steht an `+0x12` `0x00` (dort läuft der ASCII-Serienblock) | **widerlegt** |
| `18_avchd_info` sei noch unausgewertet; darin stünden 2048/4096/4 GiB/Bitrate×1799 | Modul 16.384 B, 96,9 % Nullen, zwei verschlüsselte Blobs (122 B, 389 B); in vier Layouts keine dieser Konstanten | **geprüft, kein Fund** |
| Grenze könnte eine Dateigrößen-, keine Zeitgrenze sein | Sweep über alle 23 Module: keine überrepräsentierten Größen-/Zeitkonstanten; `2048`/`4096` nur als Zufallstreffer in zwei 128-KB-Blöcken, `0xFFFFFFFF` nur in drei uninitialisierten Bereichen | **formal offen** — in hoch-entropischen Modulen ist ein Einzeltreffer ohnehin nicht nachweisbar |
| Der Dump ist ein Fenster in den NVRAM, nicht der ganze | bestätigt durch die Export-Header selbst: eine Datei je Bereich | **bestätigt, übernommen** |
| „1800 Sekunden" ist nie verifiziert, nur angenommen | trifft zu; 29:59 ist die *Anzeige* | **bestätigt, übernommen** |
| UART-Debug-Konsole beim Boot als lesender Weg | Hardwareeingriff (Gehäuse öffnen, Testpoints), passt nicht in den risikofreien Rahmen | **verworfen** |
| Rationalitätsschwelle 25 h Aufwand / Abbruch, sobald die Hack-Route den Recorderpreis erreicht | Rechnung trägt; Stundensatz (20 EUR/h) ist willkürlich | **als Abbruchkriterium übernommen (10.4)** |

Netto: zwei zentrale Behauptungen fallen bei der Nachmessung. Die bestätigte
ist die strategisch wichtigere — **der Dump belegt weniger, als die
Dokumentation nahelegte.** Und: das Nullresultat „kein `1800`" gilt nur für
dieses Fenster und nur für diese Suchgröße.

### 9.6 Was daraus folgt

1. Kein Byte-Patch auf Basis der vorhandenen Dumps. Der Widerspruch in 5.4 ist
   unverändert ungelöst, die Integritätsprüfung unbekannt.
2. Die beiden Wege bleiben unverändert: Donor-ROM einer limitfreien G85/G80
   (AU/HK/US) oder externer Recorder am HDMI-Ausgang.
3. Neuer, am Gerät prüfbarer Test statt weiterer Blindsuche: **Abbruchzeit bei
   zwei klar verschiedenen Datenraten vergleichen.** Stoppt die Kamera in
   beiden Fällen bei 29:59, ist es eine Zeitgrenze. Stoppt sie bei
   unterschiedlichen Laufzeiten, ist es die Dateigröße. Der Test kostet zwei
   Aufnahmen und kein Risiko; er entscheidet, ob die Suche nach einem
   Zeitwert überhaupt den richtigen Suchgegenstand hat. Protokoll: 11.2.
4. Aufwand bis hierher: 15–20 h. Die von Opus vorgeschlagene Schwelle
   (25 h / Gegenwert des Recorders) ist als Kriterium 5 in 10.4 aufgenommen.

### 9.7 Drittgutachten GLM 5.3 (15.11.2026, 0,004 USD)

Auftrag: `ANALYSE-4-INPUT.md` (vierte Runde, mit dem Nachtrag N1–N4 inklusive
Primärzitaten). Ergebnis: `ANALYSE-4-GLM-5.3.md`, 9.227 Byte,
`finish_reason=stop`, 5.912 Token, Kosten **0,0039 USD**. Rolle war ausdrücklich
„Prüfer, nicht Umsetzer. Kein Mutmachen."

**Verdikt (Kern):** „Der Firmware-Patch-Weg ist als Hauptweg entwertet: Das Image
ist über alle Regionen byte-identisch, die Module sind verschlüsselt, und der
einzige greifbare Schreibpfad in den ROM-Bereich wurde von Dritten ohne Wirkung
auf das Limit befahren. N2 zerstört zusätzlich die Prämisse, der SD-Dump enthalte
das Limit: Der Dump ist Einstellungs-/Kalibrierdaten, nicht Firmware — dort kann
der Zähler logisch gar nicht stehen. Damit ist ROM-Diffen gegen einen Donor
Zeitverbrennung […] und `ROM LOAD` als Angriff auf das Limit ein Fehlschuss mit
dokumentiertem Bricky-Risiko (N4)."

**Unverzichtbar für den Hack-Weg (nach GLM):**

1. Donor-Dump einer grenzenfreien G85/G80 — 0 EUR, 15 Minuten Spenderaufwand.
   **Aber** nach N2 nur Einstellungsdaten; die Chance, das Limit dort zu finden,
   ist gering (Suche 7.1–7.4: null Treffer).
2. Kenntnis der Checksummenroutine für `ROM LOAD` — sonst ist jeder Schreibversuch
   ein Lotterielos; ohne Reverse Engineering des verschlüsselten
   `03_program.bin` nicht beschaffbar und praktisch aufgegeben.
3. Eine zweite Kamera als Opfer für den Schreibtest. Ist nicht vorhanden.

**Rankliste der Umgehungen (GLM, Abschnitt C — Preise sind Fremdangaben):**

| Rang | Weg | Kosten | Aufwand | Läuft heute | Nachteil |
|---|---|---|---|---|---|
| 1 | HDMI/Clean-Out auf externen Recorder oder Capture-Stick | 60–150 EUR | 1–2 h, dann 0 | ja | Akku, Kabel, externer Start, kein Timecode-Stub |
| 2 | HDMI → USB-Capture in den vorhandenen Laptop | 15–40 EUR | 2 h | ja | Laptop muss mit, Clip-Handling |
| 3 | Mehrere Takes + Zusammenschnitt | 0 EUR | Schnittzeit | ja | Bruch mitten in der Szene, max. 29:59 am Stück |
| 4 | Gebrauchtes US-/AU-G85-Gehäuse | 250–450 EUR | 2 h | ja | Zweitgerät, NTSC-Bildraten (60p statt 50p) |
| 5 | Ton extern (ergänzt 1/2) | 80–150 EUR | 1 h | ja | Sync-Arbeit in der Post |
| — | Regionsschalter EF/EB/EC | 0 EUR | — | **nein** | ändert nur die Bildratenliste (N3) |
| — | Firmware fremder Region einspielen | 0 EUR | — | **nein** | Image byte-identisch → garantiert wirkungslos |
| — | Timer/Zeitraffer des Geräts | 0 EUR | — | **nein** | keine durchgehende Videodatei, kein Ton |

**Der eine Test, den GLM vorschlägt (Abschnitt D und E1):**

- **D (lesend):** Zwei `G81F`-Dumps **verschiedener Seriennummern** desselben
  Modells gegeneinander diffen. Unterscheiden sie sich nur in Seriennummer und
  Kalibrierfeldern, ist bestätigt, dass der Bereich Einstellungen sind — dann ist
  der ROM-Weg zu schließen. Aufwand: 30 min beim Spender, 2 h Analyse.
- **E1 (kostenlos, heute machbar):** Reinen HDMI-Feed der eigenen Kamera prüfen —
  Menü `HDMI-Info-Anzeige (während REC): AUS`, HDMI an einen Monitor, interne
  Aufnahme starten, kontrollieren, ob das REC-Symbol im Bild fehlt. Fällt es weg,
  ist Weg 1 sauber nutzbar. 10 Minuten, kein Risiko.

**Stop-Kriterien von GLM (Abschnitt G):** Route schließen, wenn der
Donor-Vergleich das Limit nicht als Differenzfeld zeigt; bei 20 h Gesamtaufwand
schließen; ein gebrauchtes US-G85 unter 350 EUR „schlägt jeden weiteren
RE-Aufwand"; `ROM LOAD` auf der einzigen Kamera sei „unter allen Umständen
irrationale Route".

**Eigene Bewertung (Prüfung, nicht Übernahme):** GLM stützt die Messlage aus 11.2
und die Zurückstufung des Firmware-Patches. Der wirklich neue Punkt ist N2: Ist
der ROM-Dump nur Einstellungs-/Kalibrierdaten, trägt der Donor-ROM-Weg seine
Prämisse nicht mehr. Unbelegt bleibt GLMs Annahme, der Zähler sitze im Programm
und werde gegen eine Regionskennung geprüft — auch das ist eine Hypothese, keine
Messung. Faktisch bleibt: Der einzige heute funktionierende Weg kostet 0–150 EUR
und ist kein Hack, sondern die Auslagerung der Aufnahme über den HDMI-Ausgang.

---

## 10. Risiko, Rückweg, Abbruchkriterien

### 10.1 Risikostufen

| Stufe | Vorgang | Risiko | Status |
|---|---|---|---|
| 1 | Dump lesen (`ROM BACKUP`) | keins, beliebig wiederholbar | **durchgeführt** |
| 2 | Offline-Analyse der Dumps | keins | laufend |
| 3 | Service-Menü fotografieren, Menüs sichten | keins | offen, Kamera nötig |
| 4 | EEPROM schreiben (`ROM LOAD`) | **hoch** — unbekannte Checksumme | **gesperrt** |
| 5 | Hardware-Eingriff (NAND, SPI) | sehr hoch | **ausgeschlossen** |

### 10.2 Der dokumentierte Rückweg

Aus dem Service-Manual (S. 18–20), im EOSHD-Thread geteilt. Gilt für den Fall
eines gelben „!" nach einem fehlgeschlagenen Schreibversuch:

1. Kamera einschalten, Modus-Wahlrad auf **P**, Einzelbild-Modus.
2. **MENU/SET + Rechts-Taste gedrückt halten** beim Ausschalten →
   Initial-Settings-Screen erscheint.
3. Dort: **DISP** = `[strict]` entfernen · **Rechts** = fortsetzen/Restore ·
   **Fn4** = Modellkennung G80 ↔ G81 umstellen.

**Dieser Rückweg ist nicht von uns getestet.** Er stammt aus zweiter Hand. Er
greift außerdem nur, solange die Kamera noch bis zum Menü bootet. Bei einem
Boot-Loop durch falsche Checksumme in den Konfigurationsblöcken ist er
wirkungslos.

Bekannte Schadensfälle: 2020 mehrfach fehlgeschlagene Schreibversuche mit
gelbem „!" im Display. Das ist die reale Fehlerquote, gegen die man antritt.

### 10.3 Harte Regeln für dieses Projekt

1. Kein Schreibzugriff ohne vollständiges Backup.
2. Kein `ROM LOAD` ohne analysierten Plan, dokumentierten Rückweg und
   Abbruchkriterien.
3. Keine PTP-Tiefenexperimente ohne Ersatzkamera.
4. Vor jedem GUI- oder Kamera-Schritt: prüfen, ob die Bedingungen stimmen —
   nicht „wird schon".
5. Dumps enthalten Seriennummer und Einstellungen. Nicht veröffentlichen.

### 10.4 Abbruchkriterien (Stand nach beiden Gutachten, 13.11.2026)

| # | Kriterium | Prüfbar am |
|---|---|---|
| 1 | Kein Donor-Dump innerhalb von 14 Tagen und Kauf ausgeschlossen → Softwareweg ruht | 27.11.2026 |
| 2 | Checksummenlogik nicht innerhalb von 4 Stunden reproduzierbar → kein Schreibversuch | beim Vorliegen eines Donors |
| 3 | Netto-Aufwand über 20 Stunden ohne schreibfertigen Plan → Recorder kaufen, Projekt archivieren | laufend |
| 4 | Kamera zeigt irgendeine Auffälligkeit (gelbes „!", Boot-Verzögerung) → sofort stop, nichts weiter versuchen | jederzeit |
| 5 | Handaufwand über 25 h **oder** Hack-Gesamtkosten erreichen den Recorderpreis → Hack-Route beenden, Recorder kaufen | laufend; Stand heute 15–20 h, 0,21 USD Modellkosten |
| 6 | Abbruchzeit-Test (11.2) zeigt 29:59 bei beiden Bitraten **und** kein Donor in Sicht → Suche nach einem Zeitwert einstellen | nach dem Testtag |
| 7 | Keine belastbare Fundstelle in `03_program.bin` ohne Disassembly-Möglichkeit → Wissen abschreiben, nicht weiter graben | nach Donor-Prüfung |

---

## 11. Was am Gerät noch offen ist (Kamera nötig)

### 11.1 Lesende Schritte

| Schritt | Aufwand | Risiko | Warum |
|---|---|---|---|
| Service-Menü vollständig fotografieren | 15 Min | keins | Suche nach Zielgebiets-/NTSC-PAL-Schalter; aus der Vorgeschichte bekannt: EU-Modelle lassen sich nur zwischen EU-Regionen umstellen, 2017 mehrfach versucht, Limit blieb |
| Ein Beweisvideo 30 Min laufen lassen, Abbruchzeit notieren | 35 Min | keins | Basismessung, gegen die ein späterer Erfolg verglichen wird |
| Zweiter Dump nach dem Test | 5 Min | keins | Prüft, ob die Kamera beim Aufnahmestopp etwas in den Speicher schreibt |

Diese Schritte sind lesend bzw. normaler Betrieb. Sie sind der einzige sinnvolle
Kamera-Einsatz, solange kein Donor vorliegt.

### 11.2 Test „Zeitgrenze oder Größengrenze" — ausgeführt am 13.11.2026

**Ergebnis am Gerät: Der Stopp liegt bei 29:59, unabhängig von der Dateigröße.
Fall A aus der Tabelle unten — es ist eine Zeitgrenze, keine Größengrenze.**

| Fall | Abbruchzeit | Erklärung | Nächster Schritt |
|---|---|---|---|
| **A** | **29:59 — bestätigt** | **Zeitgrenze** | Suchgegenstand steht: ein Zähler wird gegen 1799 s verglichen. Donor-ROM (Spender) wird wichtiger, Größengrenzen-Logik (4 GiB/2 GiB/512 MiB) ist auszuschließen |
| B | — | Größengrenze | entfällt |
| C | — | unbegrenzt | entfällt |

**Was das ändert:**

- Der Suchgegenstand ist jetzt **exakt definiert**: `29:59` = **1799 Sekunden**. Kein
  Byte-Wert „30 Minuten" in Ascii, sondern ein Zähler, der gegen 1799 läuft.
  Kandidaten, falls der Zähler in Bildern steht: 4K/25p → 44.975, 4K/24p → 43.176,
  4K/30p → 53.970, 50p → 89.950 Bilder.
- **Größengrenzen-Logik ist erledigt** — nicht weiter nach 4 GiB, 2 GiB oder
  Blockgrenzen in `.bin` und Modulen suchen.
- **Die 29:59 statt 30:00 sind ein Absichtssignal.** Sie treffen auf die Zoll-/Steuer-
  begründung zu (Videokamera ab 30 Minuten Aufnahme = höhere Einfuhrklasse), nicht
  auf ein technisches Randereignis. Ein technisches Limit wäre 4 GiB oder 30:00.
  Wer bewusst 1799 statt 1800 setzt, hat die Grenze im Code oder in einem
  Regionsschalter — nicht in einer Bürokette des Dateisystems.
- **Daraus folgt der entscheidende neue Verdacht:** Wenn der Stopp eine bewusst
  gesetzte Zeitgrenze ist, das Firmware-Image aber für G80/G81/G85 **bit-identisch**
  ist, kann die Grenze nicht im Image stehen — sonst hätte die US-Version desselben
  Modells sie mit übernommen. Dann steht sie in einem **Regions-/NVRAM-Schalter**
  (Kandidat: der `FIX ADJUST`-Bereich), und das wäre die einzige Route, die ohne
  Code-Patch auskommt. Das ist unbewiesen und als Nächstes zu prüfen, nicht zu
  behaupten (`5.7`, Abschnitt 9.6).

**Warum eine Größengrenze damit ausgeschlossen ist (Rechnung, nicht Meinung):**

| Bitrate | 4 GiB erreicht nach | Dateigröße nach 1799 s |
|---|---|---|
| 100 Mbit/s (4K 100M) | 5:44 | 20,94 GiB |
| 50 Mbit/s | 11:27 | 10,47 GiB |
| 24 Mbit/s (AVCHD-F) | 23:52 | 5,03 GiB |
| 8 Mbit/s (niedrig) | 1:11:35 | 1,68 GiB |

In **jeder** dieser Betriebsarten erklärt 4 GiB den Stopp nicht: bei hoher Bitrate wäre
die Grenze nach fünf Minuten erreicht, bei niedriger erst nach 71 Minuten. Ein Stopp
bei 29:59 passt in keine der beiden Richtungen auf eine Größengrenze. Damit gilt
Fall A unabhängig davon, in welcher Aufnahmeart gemessen wurde.

**Offener Datenpunkt:** Aufnahmeart (4K/AVCHD, Bitrate) und Dateigröße aus dem
Dateisystem — gehört zur Messung ins Protokoll, ändert das Ergebnis aber nicht.

**Externe Belege zum selben Schluss (nachgesehen am 13.11.2026, 23:20):**

| Quelle | Befund |
|---|---|
| Panasonic-Bedienungsanleitung DMC-G85 (US) | Für die **US-Version** gilt: keine Aufnahmegrenze der Zeit nach; bei 4 GiB wird die Datei geteilt, die Aufnahme läuft weiter |
| EOSHD-Thread 25492 (BTM_Pix, 2017) | „The golden ticket version of the camera is the **Australian** (and some other regions like Hong Kong) of the G85 which has all the frame rates and unlimited record time" |
| EOSHD-Thread 25492 (Nutzer mit G81, 2017) | Im Service-Menü lassen sich nur die **europäischen** Regionen EF/EB/EC umschalten; Umschalten ändert die Zeitgrenze **nicht** |
| EOSHD-Thread 25492 (Loomix, aktuell) | Hat dasselbe Projekt gefahren: ROM-Dump gezogen, geänderte ROM-Dateien erzeugt, **keine Wirkung**; sucht jetzt einen **Donor-ROM** (AU ideal, US genügt) über die Service-Funktion `ROM BACKUP → DSC→SD` — **ohne Hardwareeingriff** |

**Was die Belege bestätigen und was sie ändern:**

- Sie bestätigen die Schlussfolgerung aus diesem Abschnitt von außen: **das
  Firmware-Image ist für alle Regionen gleich, die Zeitgrenze aber nicht** — US-G85
  ohne Grenze, EU-G81 29:59, bei identischem Image. Das Limit steht damit nicht im
  Code, sondern in **Regions-/NVRAM-Daten**.
- **Der Firmware-Patch-Weg ist damit nachrangig.** Ein Blindpatch im Image träfe
  die Grenze nicht, weil die Grenze dort nachweislich nicht herkommt. Der Billigste
  Weg ist ein **Donor-ROM** von einer AU-/US-G85 — und dieses Material ist laut
  Loomix' Beitrag per Service-Menü **auf eine SD-Karte ausgebbar**, ohne Kamera zu
  öffnen.
- **Der Regionsschalter im Service-Menü reicht nicht** (EU bleibt EU) — ein
  Regionswechsel am Gerät ist damit keine Lösung, aber auch kein Risiko, das man
  eingehen müsste: er kann die Grenze nicht ändern.
- Nichts davon ist am Gerät ausprobiert. Es ist Fremdbericht, nicht Messung, und
  als solcher gekennzeichnet.

---

## 12. Werkzeugkatalog

Alle Werkzeuge in `tools/`. Alle lesen ausschließlich; keines schreibt in die
Kamera oder in die Dumps.

### 12.1 Firmware-Container

| Werkzeug | Zweck | Aufruf |
|---|---|---|
| `lumix_upd.py` | UPD-Pakete prüfen, vergleichen, entpacken; `romtxt2bin` für Service-Mode-Dumps | `python3 tools/lumix_upd.py info <datei>` |
| `upd_inspect.py` | Container-Header und Modultabelle anzeigen | `python3 tools/upd_inspect.py` |
| `upd_modules.py` | Tabelleneinträge auflisten | `python3 tools/upd_modules.py` |
| `upd_extract.py` | Nutzlast nach `firmware/extracted/upd_modules/` schreiben | `python3 tools/upd_extract.py` |
| `decode_loader1.py` | Modulindex in `loader1.bin` dekodieren | `python3 tools/decode_loader1.py` |

### 12.2 Dump-Forensik

| Werkzeug | Zweck | Aufruf |
|---|---|---|
| `forensics.py` | Struktur, Word-Swap, Record-Header, Lücken | `python3 tools/forensics.py` |
| `slot_decoder.py` | `\0\0Pana`-Records finden, IDs und Payload-Duplikate listen | `python3 tools/slot_decoder.py` |
| `u_sector_layout.py` | Record-Header strukturell modellieren, 0x200-Blöcke drucken | `python3 tools/u_sector_layout.py` |
| `u_active_fields.py` | aktiven Block gegen Shadow diffen, Nur-Aktiv-Felder zeigen | `python3 tools/u_active_fields.py` |
| `footer_dump.py` | Hex-Dump mit dekodierten Footer-Feldern | `python3 tools/footer_dump.py` |
| `limit_hunt.py` | rohe Dumps nach jeder Darstellung des Limits durchsuchen | `python3 tools/limit_hunt.py` |

### 12.3 Krypto und Statistik

| Werkzeug | Zweck | Aufruf |
|---|---|---|
| `crypto_oracle.py` | Entropie, Chi², ECB-Muster, Adj-XOR, Konstantenscan je Datei | `python3 tools/crypto_oracle.py <datei>` |
| `kpa_test.py` | Known-Plaintext-/Repeating-Key-Test gegen Zufallsbasislinie | `python3 tools/kpa_test.py` |
| `classify_modules.py` | jedes Modul einordnen: verschlüsselt, komprimiert, Klartext, Padding | `python3 tools/classify_modules.py` |
| `const_scan.py` | Konstantenscan für große Blobs, mit 1-MiB-Schutzgeländer | `python3 tools/const_scan.py` |
| `swap_check.py` | Module auf byte-getauschten Klartext und Container-Header prüfen | `python3 tools/swap_check.py` |

### 12.4 Modelle

| Werkzeug | Zweck | Anmerkung |
|---|---|---|

---

## 13. Dateninventar

### 13.1 Kernbelege

| Datei | Größe | Status |
|---|---|---|
| `der Dump-Ordner: G81U.bin` | 18.432 B | **Original-Beleg**, nicht verändern |
| `der Dump-Ordner: G81F.bin` | 49.152 B | **Original-Beleg**, nicht verändern |
| `der Dump-Ordner: G81U.TXT` | 50.427 B | Rohdump von der SD-Karte |
| `der Dump-Ordner: G81F.TXT` | 133.951 B | Rohdump von der SD-Karte |
| `das entpackte Firmware-Image (G81__V16.bin)` | 76.730.368 B | offizielles Image |
| `firmware/extracted/modules/` | 23 Dateien | extrahierte Module |
| `ANALYSE-3-INPUT.md` | 181 Zeilen | Gutachtenauftrag, an beide Modelle identisch gesendet |
| `ANALYSE-3-GEMINI-3.1PRO.md` | 5.721 Zeichen | Gutachten Gemini 3.1 Pro, Grundlage 9.1–9.3 |
| `ANALYSE-3-OPUS-4.8.md` | 10.114 Zeichen | Gutachten Opus 4.8, Grundlage 9.4–9.6 |

### 13.2 Veröffentlichungsregeln

| Datei | Regel |
|---|---|
| `G81F.bin` / `G81F.TXT` | **niemals veröffentlichen** — enthält die Seriennummer |
| `G81U.bin` / `G81U.TXT` | nicht veröffentlichen ohne Prüfung — kann Nutzer- und WLAN-Einstellungen enthalten |
| Firmware-Images | unbedenklich, sind öffentliche Downloads |
| Analysen und Skripte | unbedenklich |

Wenn ein Dump an die Community gehen soll (Loomix sucht Vergleichsmaterial):
nur ein redigierter Ausschnitt, Seriennummer und WLAN-Felder geschwärzt.

### 13.3 Umfang

| Ordner | Inhalt | Größe |
|---|---|---|
| `downloads/` | drei offizielle Firmware-ZIPs | 219 MB |
| `firmware/` | entpacktes Image + 23 Module + Geschwister-Images | 512 MB |
| `dumps/` | Kameradumps und Rohdateien | 256 KB |
| `notes/` | Intel (beide EOSHD-Threads), Inventar, Strukturfunde | 316 KB |
| `research/` | zwei GitHub-Forschungsarchive | 11 MB |
| `tools/` | 17 Skripte + Fremdwerkzeuge | 1,8 MB |
| `win-ready/` | Startanleitung und Prüfsummen für den Windows-PC | 12 KB |

---

## 14. Entscheidungsprotokoll

| # | Entscheidung | Begründung | Datum |
|---|---|---|---|
| 1 | Zuerst den ROM-Dump ziehen, obwohl das Limit dort vermutlich nicht steht | billigster Schritt, kein Risiko, liefert die Basis für jeden späteren Vergleich | 13.11. |
| 2 | Word-Swap als korrekte Lesart der Dumps | erst danach erscheinen `Pana`-Marker und konsistente Felder | 13.11. |
| 3 | Read-only bleibt bestehen, kein Schreibversuch | Checksumme unbekannt, Rückweg ungetestet, Vorgabe „lieber kein Ergebnis" | 13.11. |
| 4 | Firmware-Diff G80/G81/G85 statt Krypto-Angriff | kostenlos, kein Gerät nötig, beantwortet die Frage „modellspezifisch oder nicht" | 13.11. |
| 5 | KPA/XOR-Weg verworfen | messbar keine Periode über dem Rauschen | 13.11. |
| 6 | Ghidra auf `03_program.bin` verworfen | 8,0 Bit Entropie, Disassembly landet auf Rauschen | 13.11. |
| 7 | Fehlalarm `0x0708` verworfen | liegt in `0x08XX`-Kalibrierlauf, zwei Modelle unabhängig | 13.11. |
| 8 | Hardwareeingriff ausgeschlossen | kein Equipment, verstößt gegen die Vorgabe | 13.11. |
| 9 | Donor-ROM bleibt der Engpass | einziger Weg zu einem zweiten Klartext | 13.11. |
| 10 | Opus-Gutachten zunächst auf 01:28 vertagt statt Modell zu wechseln | Tageslimit 5 USD erschöpft, Nutzer hat Opus ausdrücklich benannt | 13.11. |
| 11 | Nach Limiterhöhung (5 → 7 USD) Opus 4.8 **sofort manuell** gefahren | freies Budget, kein Grund zu warten; Kosten rund 0,21 USD | 13.11. |
| 12 | Cron-Wiederholungslauf 01:28 **gelöscht** (`cronjob_manage`, Job `4ecd8d92a436`) | Gutachten lag bereits vor, ein zweiter Lauf wäre reiner Doppelverbrauch | 13.11. |
| 13 | Die These „U-Dump gegen F-Dump ist ein kostenloser Teil-Donor" **verworfen** | `UPDATE` (18.432 B) und `FIX ADJUST` (49.152 B) sind verschiedene Speicherbereiche — Diff unzulässig; `0x12` ist Offset, nicht Regionscode | 13.11. |
| 14 | Neuen Kamera-Test „Zeitgrenze oder Größengrenze" angenommen (11.2) | entscheidet den Suchgegenstand, kostet kein Risiko, zwei Aufnahmen | 13.11. |
| 15 | UART-Debug-Konsole verworfen | Hardwareeingriff, widerspricht dem gesetzten Rahmen | 13.11. |
| 16 | **Test 11.2 am Gerät gefahren: Stopp bei 29:59, zeitbasiert** | Nutzermessung; Größengrenze damit als Ursache ausgeschlossen, 4‑GiB-/FAT32-Suche eingestellt | 13.11. |
| 17 | **Firmware-Patch von Haupt- auf Nebenweg zurückgestuft** | Firmware-Image ist regionsgleich, die Zeitgrenze ist es nicht (US-G85 ohne Grenze) → Grenze liegt in Regions-/NVRAM-Daten, nicht im Image | 13.11. |
| 18 | **Hauptweg: Donor-ROM (AU/US-G85) über Service-Funktion `ROM BACKUP → DSC→SD`** | von außen belegt und ohne Hardwareeingriff zu beschaffen; Regionsschalter im Service-Menü hilft nachweislich nicht (EU bleibt EU) | 13.11. |
| 19 | **Donor-ROM-Weg von Haupt- auf Nebenweg zurückgestuft** | N2 (Andrew, 04.11.): der SD-Dump enthält Metadaten und Einstellungen, kein Firmware-Image — ein Zähler kann dort logisch nicht stehen. Loomix' geänderte ROM-Dateien zeigten entsprechend keine Wirkung. GLM 5.3 stützt die Zurückstufung | 15.11. |
| 20 | **Nur zwei Wege bleiben gangbar: externer Recorder/Capture am HDMI-Ausgang (ca. 20–235 EUR) oder gebrauchte US-/AU-G85 (250–450 EUR)** | einzige Varianten mit belegter Funktion und ohne Brickrisiko; `ROM LOAD` scheidet aus (Checksumme unbekannt, keine zweite Kamera) | 15.11. |
| 21 | **GLM 5.3 als Drittgutachten statt eines weiteren Patch-Gutachtens** | vierte Runde mit Primärbelegen; Rolle „Prüfer, nicht Umsetzer"; Kosten 0,0039 USD | 15.11. |
| 22 | **Kostenloser Gerätetest E1 (Clean-HDMI-Prüfung) vorgemerkt** | 10 Minuten, kein Risiko, entscheidet ob Weg 1 ohne Overlay nutzbar ist; offen bis Kamera am Monitor hängt | 15.11. |

---

## 15. Offene Punkte

1. **Erledigt: Opus-Gutachten.** Liegt in `ANALYSE-3-OPUS-4.8.md` (10.114 Zeichen,
   rund 0,21 USD), ausgewertet in 9.4–9.6. Zugehöriger Cron-Job gelöscht.
2. **Widerspruch Blockstruktur** (Abschnitt 5.4) auflösen — entscheidet, ob ein
   späterer Patch einen oder vier Blöcke betrifft. Reduziert sich auf: wie viele
   der drei Payload-Blöcke liest die Kamera beim Start.
3. **Erledigt: Zeit- oder Größengrenze gemessen** (11.2) — 29:59, zeitbasiert.
   Suchgegenstand steht: Zähler gegen 1799 s; 4‑GiB-/FAT32-Logik ist aus dem
   Suchraum entfernt.
4. **Zurückgestuft: Donor-ROM AU/US-G85** (Entscheidung 19). Ein Dump kostet den
   Spender 15 Minuten über `ROM BACKUP → DSC→SD`, aber nach N2 enthält er
   Einstellungen, nicht Firmware. Nur noch sinnvoll als **reiner Lesetest D**:
   zwei `G81F`-Dumps verschiedener Seriennummern diffen, um die Natur des
   Bereichs zu belegen. Kein Schreibtest, keine `ROM LOAD`-Vorbereitung.
5. **Service-Menü sichten** — Kamera nötig, lesend, 15 Minuten. Ein Regionswechsel
   ist nach Fremdbericht **sinnlos** (EU bleibt EU), also nicht als Ziel, sondern
   nur als Bestandsaufnahme. Nach N4 zusätzlich belastet: mehrere Nutzer
   beschädigten damit Geräte (dauerhaftes gelbes „!", „error 0A"). Auf einer
   einzigen Kamera nicht mehr empfohlen.
6. **Erledigt mit 3:** Basismessung (Abbruchzeit protokolliert).
7. **Magic-Lumix-Release** beobachten, GX80-Port auf G81 übertragen wäre der
   Königsweg, ist aber nicht zugesagt.
8. **Neu offen: Clean-HDMI-Test (E1) und Kaufentscheidung.** Test: 10 Minuten am
   Gerät (`HDMI-Info-Anzeige (während REC): AUS`, Monitor, interne Aufnahme —
   fehlt das REC-Symbol?). Kauf: Recorder/Capture-Karte (UGREEN 4K-Loop-Out
   21,98 EUR; UGREEN 1080p60 35,99 EUR; Elgato Cam Link 4K ~95–100 EUR;
   gebrauchter Blackmagic Video Assist 5" 3G 219–235 EUR) oder gebrauchte
   US-/AU-G85 (250–450 EUR). Preise vom 15.11.2026, Fremdangaben.
9. **Wahrscheinlichkeitsangaben beider Gutachten** sind Schätzungen zweier
   Modelle, keine Messungen — sie dürfen nicht als Erwartungswert in die
   Entscheidung eingehen, nur als Ordnung der Ausgänge. **Nachtrag:** Das
   Gutachten stützte den Firmware-Patch; die Messung und die Fremdbelege (11.2)
   haben diesen Weg nachrangig gemacht. Die Prozente aus 9.4–9.6 sind damit
   überholt und **nicht** mehr die Arbeitsgrundlage — die Arbeitsgrundlage sind
   die 29:59-Messung und der regionsgleiche Firmware-Stand.

---

## 16. Glossar

| Begriff | Bedeutung |
|---|---|
| **EEPROM** | elektrisch löschbarer Speicher in der Kamera; hält Konfiguration und Kalibrierung, auch ohne Strom |
| **NAND** | der große Flash-Speicher; enthält Firmware und Daten, nur per Hardwarezugriff erreichbar |
| **ROM BACKUP / ROM LOAD** | Service-Mode-Funktionen der Kamera: Speicher auf SD schreiben / von SD zurückschreiben. LOAD ist der einzige Schreibpfad |
| **Service-Mode** | versteckter Wartungsmodus, per Tastenkombination beim Einschalten erreichbar |
| **UPD** | Dateiformat der offiziellen Panasonic-Firmware-Updates |
| **Word-Swap** | Vertauschung der beiden Bytes jedes 16-Bit-Worts; hier die Verschlüsselung, die keine ist |
| **Entropie** | Maß für Zufälligkeit in Bit pro Byte. 8,0 = nicht von Rauschen zu unterscheiden; Klartext liegt typisch bei 4–6 |
| **KPA** | Known-Plaintext-Angriff: aus bekanntem Klartext auf den Schlüssel schließen |
| **Donor-ROM** | Dump von einem Gerät, das die gewünschte Funktion hat; dient als Vergleichsmaterial |
| **Brick** | Gerät startet nicht mehr, nur noch per Hardwarezugriff oder gar nicht reparierbar |
| **Clean-Out / HDMI-Recorder** | Kamera gibt unkomprimiertes Bild per HDMI aus, externer Rekorder zeichnet auf; umgeht das interne Limit |
| **AVCHD** | älteres Videoformat; `18_avchd_info` ist das zugehörige Firmwaremodul |

---

## 17. Quellen

| Quelle | Inhalt |
|---|---|
| EOSHD-Thread 25492 | „Panasonic Lumix G80/G81 unlimited recording" — Hauptquelle, Loomix' Arbeit, Dump-Prozedur, Rückweg |
| EOSHD-Thread 90652 | „Magic Lumix — S9 und GX80 officially hacked" — Stand des kommerziellen Hacks |
| `ein öffentliches Lumix-Firmware-Forschungsprojekt (siehe Acknowledgment in der README)` | bewiesene Methode (GM5, GX9, GM1), Porting-Anleitung, USB-Protokoll, Emulator |
| `github.com/ShaoCI-Hz/lumix-fullframe-reverse` | zweites Archiv, Vollformat-Generation |
| l-rumors.com | Übersicht aller Panasonic-/Sigma-Hackprojekte |
| Panasonic Support | offizielle Firmware-Downloads |
| Service Manual G80/G81/GX85 | Tastenwege, Fehlerbehebung (im EOSHD-Thread geteilt) |
| Panasonic-Bedienungsanleitung DMC-G85 (US) | US-Version ohne Zeitgrenze → Regionsunterschied bei gleichem Image (Beleg in 11.2) |
| recordinglimits.com, Panasonic Lumix G85 | Bestätigung: US-G85 ohne 29:59-Grenze, Dateien werden bei 4 GiB nur geteilt |
| EOSHD-Profil „Loomix" | Beitragender mit demselben Projekt; Weg `ROM BACKUP → DSC→SD`, Suche nach Donor-ROM |

Alle URLs in `LINKS.txt`, eine pro Zeile.

---

## 18. Selbstauskunft

Diese Dokumentation beschreibt **keinen** Kameraeingriff. Sie beschreibt das
Auslesen des Speichers, die Analyse der dabei entstandenen Dateien und die
Bewertung der verbleibenden Wege.

Die Kamera ist funktionsfähig und unverändert. Es wurde zu keinem Zeitpunkt
Firmware aufgespielt, keine Region verstellt, kein ROM LOAD ausgeführt, kein
Wert geschrieben.

Die Erfolgsaussichten in Abschnitt 9 stammen von zwei Modellen (Gemini 3.1 Pro,
Opus 4.8), nicht von Messungen. Die Messungen stehen in Abschnitt 7. Wo beides
auseinandergeht, gilt die Messung. Die Angaben der Modelle wurden nachgemessen;
zwei zentrale Behauptungen haben die Gegenprüfung nicht überlebt und sind in
9.5 als widerlegt gekennzeichnet.

## 19. Nachtrag 15.11.2026: Der Firmware-Weg ist geschlossen (N5-N7)

Die Frage "eigene Firmware schreiben, die das 30-Minuten-Limit nicht kennt" ist
am 15.11.2026 mit drei Belegen abschliessend geprueft worden.

**N5 - Gegenprobe am Schwestmodell (mu-43, Thread 104642, 20.03.2021).**
Ein Nutzer hat GX85-Firmware 1.3 und GX80-Firmware 1.3 heruntergeladen und im
Hex-Editor verglichen: **bit-identisch**. Er hat die GX85-Datei auf den Namen der
GX80-Datei umbenannt, die Kamera hat das Update angenommen und durchgefuehrt -
"obviously nothing has changed in terms of camera functionality". Sein Fazit:
*"The limitations/region-specific customisation settings can not be hacked by
flashing the update for a different model."*

**Eigene Messung dazu (15.11.2026, dieses Projekt).** Die drei offiziellen
V16-Archive G80, G81 und G85 enthalten je genau eine Datei, und die drei Dateien
sind byte-identisch:

    76.730.368 B   CRC32 c1b1032c   SHA-256 49aa4cc9...   Header "UPD\0"

Die US-G85, die ohne 29:59-Grenze ausgeliefert wird, fuehrt also **dieselbe**
Firmware wie die deutsche G81. Die Grenze steht damit nicht im Image, sondern in
den Geraetedaten, die das Image liest. Ein Firmware-Crossflash schreibt identische
Bytes und kann deshalb nichts aendern - unabhaengig davon, ob Panasonic das
Modellkennzeichen prueft.

**N6 - Der einzige echte Custom-Firmware-Weg (EOSHD 90652, 09.11.2026).**
"Magic Lumix" ist der erste Panasonic-Hack seit der GH2. Die S9 und die GX80
fuehren beim Boot kompilierten Code von der Speicherkarte aus (C, Arm64) - der
Magic-Lantern-Ansatz, erstmals auf Lumix. GM5 und GX9 sind angekuendigt. Die
GX80 ist die direkte Verwandtschaft der G81 (gleiche Baureihe, gleicher
Venus-Generation), der technische Weg existiert in dieser Familie also.
Stand 15.11.2026 ist nichts veroeffentlicht ("More info soon"); G80, G81 und
G85 stehen nicht auf der Liste.

**N7 - Praktikabler Ersatz ohne Hardwarekauf.**
`github.com/johan12345/camera-video-restart` startet die Aufnahme ueber die
Lumix-WLAN-Schnittstelle nach dem Stopp automatisch neu. Die Aufnahme bleibt
intern auf der SD-Karte; es entsteht eine Luecke von rund ein bis zwei Sekunden.
Das ist der einzige heute verfuegbare Weg, der ohne Zusatzgeraet und ohne
Schreibzugriff auf die Kamera auskommt.

**Konsequenz.** Nicht weiterverfolgen: Firmware-Crossflash (N5, wirkungslos),
Service-Mode `ROM LOAD` (Bricky-Risiko, in 9.7 verworfen), Donor-ROM (kein
Zugriff, Praemisse widerlegt). Beobachten: Magic Lumix (N6). Ausprobieren:
WLAN-Auto-Restart (N7).

*Ende der Dokumentation. Stand 13.11.2026, 23:25 CET; Abschnitt 1 (Nachtrag
Region/NVRAM), 11.2 (ausgeführter Test + Fremdbelege), 14 (Einträge 16–18),
15 (Hauptweg Donor-ROM) und die Chronik ergänzt 23:25 CET.*

## 2026-12-03: Dump-Beschleunigung (Pause-Probe)
- **Erkenntnis:** Die 9-h-Projektion kam allein aus der 1000-ms-Pause pro 8-KB-Block. Kamera hält deutlich weniger aus: 10 ms laufen stabil.
- **Probe (03.12.2026):** 100 ms: 100/100 OK · 50 ms: 100/100 OK · **10 ms: 1000/1000 OK, 0 Fehler** · 0 ms: erste 100 OK, danach gehängt → verworfen.
- **Folge:** Rest-Dump läuft mit PAUSE_MS=10; Projektion **~44 min** statt 9 h, fertig ca. 10:00–10:20.
- **Stolperstein dokumentiert:** Nach hartem Kill des Dump-Prozesses hängt die USB-Anbindung wedged → milder Reset über `tools/g81_usb_reset.py` nötig, erst dann wieder Transport offen. Nach SIGINT zählt auch „nur USB neu einstecken" nicht als bewiesene Erholung.
- **Nachtrag gefehlt?** Seit dem ersten G80-Firmware-Dump lief das Repo ohne Git-Grundstock — Grundstock Commit b8aefc6 (973 Dateien; rohe .bin/.zip/.progress-logs ausgeschlossen, JSON-Evidence drin). Leeres versehentliches `~/.git` (Home-Repo-Falle) nach `eine Quarantäne` verschoben.
