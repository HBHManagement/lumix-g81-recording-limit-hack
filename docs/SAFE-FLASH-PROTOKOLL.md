# Safe-Flash- & Recovery-Protokoll — LUMIX G81 (G80/G85 gleiches Firmware-Zweig)

Stand: 2026-12-03 · Status: **Protokoll, noch nie ausgeführt.**
Jeder Schritt unten, der an der Kamera etwas schreibt, ist bislang ohne physischen Beweis.
Dieses Dokument ist der Versuch, vor dem ersten Flash alles zu haben, was man hinterher
braucht, wenn etwas schiefgeht.

---

## 0. Grundsätze (ganz oben, damit sie nicht überlesen werden)

- 🔴 **Nicht flashen, solange nicht:** Re-Encoder-Strengtest byteweise grün **und** Readback-Hashes
  gegen die Original-Hashes verifiziert **und** der Workflow einmal an einer Wegwerf-Simulation
  (Emulator/Virtual-Installation) durchlaufen ist.
- 🔴 **Keine drei unknowns gleichzeitig.** Wenn am selben Tag der USB-Transport neu aufgebaut,
  ein neues Op ausprobiert und gepatcht wird — stoppen. Eine Änderung pro Session.
- ⚠️ **Die Kamera ist die Kalibrierquelle.** Jede Rebuild-Datei nur auf der Main bauen, die das
  eigene Gehäuse gelesen hat — sonst wandern Kalibrier-/Settings-Banken einer fremden Kamera rein
  (GM5-Präzedenz aus `docs/gm5-policy-zero-package.md`).
- ⚠️ **Angeschlossene Ausrüstung:** Original- oder Phantom-Netzteil, voll geladener Akku,
  kein Objektivwechsel, kein Docking/USB-Parallelbetrieb während des Schreibens.

---

## 1. Vorbereitung

### 1.1 SD-Karte (für die eigentliche SD-Update-Route)

- Eine Karte, **FAT32** (≤ 32 GB, Partition entsprechend formatiert), **in der Kamera selbst formatiert**
  — nicht am Mac (Panasonic-Verfahren verlangt explizit die Kameraverarbeitung).
- Die Firmware-Datei liegt **allein im Root**, Name exakt wie von Panasonic erwartet:
  `G81__V16.bin` (aus dem offiziellen ZIP `G81__V16.zip` des Update-Katalogs).
- **Nur eine** Firmware-Datei auf der Karte, keine anderen .bin/.lin-Dateien — sonst lehnt die
  Kamera das Update ab oder nimmt die falsche Datei.
- Karte vor dem ersten Flash einmal mit der **Original**-Firmware im Root durchspielen (leerer
  Test-Update-Vorgang, der von der Kamera abgelehnt wird, weil Version gleich — das prüft nur,
  dass die Kamera die Datei erkennt), bevor die gepatchte Datei drauf kommt.

### 1.2 Backups (Pflicht, vor jedem Schreibzugriff)

- 🔴 **Unveränderte Original-Firmware** als .bin (SHA-256 notieren) — es ist die gleiche Datei,
  mit der nach einem Fehlschlag zurückgeflashen wird.
- 🔴 **Vollständiger Programm-Read der eigenen Kamera** — liegt bereits:
  `der eigene vollständige Programm-Read (Op 70)` (9 650 KiB, Op `70`, SHA-256
  SHA-256 notiert (hier weggelassen)). Ohne diesen Dump ist die Basis
  für Rebuilds unbrauchbar (Kalibrier-/Settings-Banken sind gerätespezifisch).
- ⚠️ Kalibrier-/Settings-Banken separat exportieren/verifizieren, sobald die Offsets auf der G81
  bestätigt sind. Die Bänke `0x20000–0xA0000` sind im Read **byteweise null** — entweder liegt
  sie woanders oder liefert Op `70` sie nicht. Bis das geklärt ist: kein Flash, der eine
  Settings-Bank überschreibt.

### 1.3 Notfall-Image / „zweiter Slot" falls vorhanden

- 🔴 **Für die G81 nicht verifiziert.** Das Forschungs-Repo zeigt einen AHX/S-Record-Factory-/Recovery-Pfad
  **nur für die GM1** (`A:\GM1.AHX` / `GM1E.AHX`, S3-Records, NOR-Programmiercode bei
  `0x7bd235f9`). Es ist **Spekulation**, ob die G81 denselben Pfad hat.
- Zu prüfen, **bevor** ein Flash stattfindet: gibt es ein `A:\G81*.AHX`-Muster im G81-Programm?
  (`strings`/Suche in `die dekodierte program.bin` und im RAM-Dump.) Ergebnis hier eintragen:
  `[offen — Suchlauf steht aus]`
- 🔴 **Kein Hardware-Recovery-Weg für die G81 bekannt.** Kein JTAG/UART-Pad, kein ROM-Loader,
  kein zweiter geprüfter Bootpfad. Das ist der Grund, warum Vorbereitung so schwer gewichtet wird.

---

## 2. Flash-Reihenfolge — SD-Update-Route (primär, einzige bewiesene Richtung)

Das ist die einzige Strecke, für die der Repo-Eigner einen **physisch verifizierten** vollständigen
Flashvorgang dokumentiert hat (GM5-Pakete). Für die G81 ist die Mechanik gleich — **aber die
Firmware-Adressen und das Bank-Layout sind modellspezifisch und nicht bestätigt.**

1. Akku voll (Panasonic verlangt explizit „fully-charged battery only"), Kamera aus.
2. SD-Karte (mit genau der einen .bin im Root) in die Kamera.
3. Kamera einschalten, in den **Playback-Modus**.
4. `MENU/SET` → `[Setup]`-Menü → `[Firmware Version]` → `[Firmware Update]`.
5. Bestätigung „Yes" mit `MENU/SET`. Update startet (Fortschrittsbalken — **kein Beweis für
   Erfolg**, nur für „läuft noch").
6. **Nichts berühren:** kein Ausschalten, kein Akku abklemmen, kein USB, kein Objektivwechsel,
   Karte nicht entfernen. Nach Abschluss schaltet die Kamera aus und wieder ein.
7. Sofort danach: Firmware-Version prüfen — sie muss exakt der installierten Version entsprechen.
   Unterschiedliche Anzeige = schiefgegangen → Abschnitt 4 (Rollback).

### Was die SD-Route NICHT abdeckt

- 🔴 Die SD-Route ist der **natives Updateverfahren** und braucht einen intakten Updater-Code im
  Flash. Sie rettet den normal gepatchten Fall nicht, wenn das **Programm selbst** zerschossen ist.
- 🔴 **Der USB-Service (op `9c`) ist kein Flash-Writer.** Op `9c` schreibt ein Halfword in den
  **RAM** (nur einmalig getestet auf GM5). Kein demonstrierter USB-Flash-Write existiert für die
  G81 oder irgendeine der dokumentierten Kameras. Alles, was über USB an die Kamera geschrieben
  wird, ist ein RAM-/Settings-Patch — **kein Flash-Ersatz**. Das heißt konkret: Flashen tut nur
  die SD-Update-Route.

### Flashen über USB-Service op-9c — die echte, getestete Reihenfolge (RAM, nicht Flash)

Das ist der dokumentierte Weg, um einmalig den Unsigned-Update-Policy-Wert live zu setzen
(Voraussetzung fürs Paket), nicht um Firmware zu flashen.

1. USB-Transport prüfen: PID `04da:2370`, Vendor-Setup-Bytes OUT `4000000000000000`,
   IN `4000000001000000`, Config 1, If/Alt 0, Bulk OUT `01`, Bulk IN `82`, Interrupt IN `83`.
2. Transaktionsform **immer** einhalten (Porting-Doc, Abschnitt „Establish a read-only transport"):
   OUT-Setup → Request senden → IN-Setup → 1-Byte-Antworttyp lesen → IN nochmals → volles Frame
   **inklusive Typ-Byte**. Länge, Sequenz/Komplement, Status, Checksumme, Terminator prüfen.
   **Bei Fehler stoppen** — nicht automatisch wiederholt schreiben.
3. Vor jedem Schreibzugriff Kontrolllese in **beide Richtungen** (kleines Fenster vorwärts und
   rückwärts lesen) und mit Block-Read abgleichen — erst wenn identisch, darf geschrieben werden.
4. Op `9c` nur mit **Originalwert als Guard**: Wert lesen, prüfen, dass er dem erwarteten
   Original entspricht, dann schreiben. Kein „Blind-Write".
5. **Readback-Pflicht nach jedem Write:** der komplette betreffende 1-KiB-Block muss nach dem
   Rückschreiben exakt dem Zielzustand entsprechen — nur die Ziel-Bytes dürfen sich unterscheiden,
   sonst abbrechen.
6. Nach dem RAM-Write: Wirkung live testen (Update-Annahme-Verhalten), **bevor** ein Paket gebaut
   wird. Test schlägt fehl → Stopp, keine Verfestigung des Ansatzes.

⚠️ Falls „USB-Service als Flash-Writer" irgendwo behauptet wird: Für die G81 ist das bislang
**Spekulation**. Der Repo-Eigner schreibt in `die Porting-Dokumentation der Community-Forschung` explizit: keine
demonstrierte USB-Flash-Schreibfunktion, kein ROM-USB-Bootmodus.

---

## 3. Verifikation

Nach jedem Flash-Ergebnis (gut oder schlecht) mindestens:

- **Firmware-Version** im Menü gegen den erwarteten Stand prüfen — Abweichung = nicht installiert.
- **Programm-Readback der installierten Firmware** über den USB-Service (Op `70`, program-relative
  read) und SHA-256 gegen die erwartete gezielte installierte Datei — vollständig, nicht als
  Stichprobe. Fortschrittsbalken ist kein Beweis, Readback ist Beweis.
- ⚠️ Konkret für das Stopp-Limit-Experiment: gepatchtes `program-gepatcht.bin`
  (`das Limit-Such-Verzeichnis: program-gepatcht.bin`, Frame-Pool @`0x2C6C18/C1C`, 1799→5999) —
  nach Install über Op `70` die Adressen `0x2C6C18` und `0x2C6C1C` zurücklesen und mit dem
  gepatchten Inhalt vergleichen. Nur diese zwei Wörter sind der bewiesene Unterschied.
- **Verhaltenstest:** Kamera einschalten, Objektiv testweise auf 6 000 mm bei simuliertem
  Zusammensetzen zoomen (eine Zahl über der alten Grenze ansteuern) — dass der Wert sich geändert
  hat, muss man im Verhalten sehen können, nicht nur im Dump.
- **Empfindliche Kamerafunktionen** im Kurztest (Foto machen, Video starten, Menü-Navigation,
  WLAN abrufen) — ein Patch, der den Bootzyklus überlebt, aber die APU/AVCHD-Pfade kaputt macht,
  sieht nicht wie ein Bootloop aus.

---

## 4. Rollback-Weg wenn Bootloop

Reihenfolge von billig nach teuer — **nicht frei improvisieren**:

1. **Kamera ausschalten, Akku nicht entfernen, 30 s warten, wieder einschalten.** Manche
   „Bootloops" sind nur ein verunglückter erster Start nach einem Settings-Bank-Schritt. Billigste
   Prüfung, keine Nebenwirkung.
2. **SD-Update-Route mit der Original-FW wiederholen.** Karte formatieren (in der Kamera,
   FAT32), Original-`G81__V16.bin` ins Root, Abschnitt 2. Wenn der Updater-Code im Flash
   intakt ist, rollt das den Programmbereich auf den Originalstand. ⚠️ Das hat der
   Repo-Eigner bei GM5 verifiziert; für die G81 ist die Rückkehr auf Original bislang
   **nicht** belegt, aber mechanisch derselbe Pfad wie der Vorwärtsweg.
   🔴 **Wenn der Bootloop vom Updater-Code selbst kommt** (also der Code, der die .bin annehmen
   soll, ist defekt), hilft die SD-Route **nicht** — sie setzt ein funktionierendes Programm voraus.
2a. **Restore-Container-Rezeptur für v3 (pflicht nach v3-Flash):** nach dem v3-Flash steht die
   Kamera auf advertised Version 0x0161 (gebumpt, Header @0x1C/0x2BC, je zwei Halfwords).
   Die Original-`G81__V16.bin` advertisiert 0x0160 — gleiche/ältere Version wird **abgelehnt**
   (nur-neuer-Regel, GX80/NOVA-Doku Z. 168 f.; GX9-Nativkontrolle: aktueller Versionsparameter
   0x140 → 1.4-Header abgelehnt). Restore daher NICHT mit der unveränderten Original-Datei,
   sondern: Original-Payload (die zwei Wörter 0x2C6C18/0x2C6C1C zurück auf 0x0001A5A4 /
   0x00015F5E, sonst byteweise Original-Body) in einen Container mit **gebumpter advertised
   Version 0x0161** kodieren — exakt das GM5-Präzedenzmuster (Same-Version-Reflash über
   gebumpte advertised Halfwords, physisch verifiziert auf GM5 und GX80 „Remove NOVA" für
   1.2 und 1.3). Name im Repo: `eigener Build-Ordner: G81__V17-restore.bin` (noch nicht gebaut,
   erst bei Bedarf). Datei heißt wegen Namenskonvention der Kamera weiterhin `.bin` im Root.
2b. Flash-Datei ist ab jetzt **v3**: `eigener Build-Ordner: G81__V17-gepackt.bin`
   (SHA-256 notiert (hier weggelassen)) — exakte
   99:59-Konstanten 0x57E04/0x493AE @0x2C6C18/C1C, vier Header-Bytes gebumpt, sonst
   byteweise Original. Die früher referenzierte `program-gepatcht.bin` aus
   `das Limit-Such-Verzeichnis: ` (Werte 0x5835C/0x4A93E ≈ 100:21/101:49) ist **veraltet** und wird
   nicht verwendet; Verweis korrigiert auf `das Limit-Such-Verzeichnis: program-gepatcht-v2.bin`
   (Klartext) + den v3-Container.
3. **USB-Service-Read prüfen, ob die Kamera überhaupt noch antwortet.** PID `04da:2370` enumeriert?
   Op `38` (Settings-Word-Read) liefert einen plausiblen Wert? Wenn ja: Teilprogramm lesbar,
   Diagnose möglich. Wenn nein: USB-Transport ist tot, alle Software-Routen sind es damit auch.
4. **RAM-Policy-Weg (Op `9c`) hilft bei Bootloop nicht** — RAM ist nach Stromausfall leer und
   ersetzt nichts im Flash. Nur für Verifikations-/Diagnose-Zwecke ansehen.
5. **AHX/S-Record-Factory-Path** — das ist der einzige dokumentierte Weg, der bei GM1
   *unterhalb* des Updaters programmiert. 🔴 Für die G81 **Spekulation**, nicht demonstriert.
   Erst der Check aus Abschnitt 1.3 (`G81*.AHX`-Muster im Programm?) kann hier eine Tür zeigen.
   Wenn der Check leer ausfällt: Es gibt keinen Recovery-Weg unterhalb der SD-Route. Das muss
   man vorher wissen, nicht hinterher.
6. **Letzte Stufe (realistisch):** Programmier-Service, JTAG/SWD über Testpads oder ein
   Ersatzteil-Board — alles **Spekulation** für die G81, teuer, mit Garantieverlust und
   ohne Garantie auf Erfolg.

⚠️ **Vor Schritt 2 ehrlich abwägen:** Wenn die Ursache des Bootloops unbekannt ist und der
Updater greift, ist die SD-Route der normale Weg zurück. Wenn die Ursache der **Updater** ist,
macht die SD-Route es nicht besser — und verschwendet Zeit. Schritt 3 (USB-Service-Read) ist
immer billig und sollte vor Schritt 2 stehen, wenn der Verdacht auf tiefgreifenden Schaden besteht.

---

## 5. Offene Unsicherheiten (ehrlich geführt)

| Punkt | Status |
|---|---|
| USB-Service op `9c` auf der G81 (RAM-Write) | nur auf GM5 demonstriert, auf G81 **ungetestet** |
| USB-Service als Flash-Writer | **kein Beweis, Spekulation** |
| Bank-Offsets `0x20000/0x40000/0x60000/0x80000` und Policy @ `prog+0x9801a` auf G81 | **nicht belegt** — Bänke im Read null; Disassembly steht aus |
| AHX-/S-Record-Recovery auf G81 | **nur GM1 belegt**, G81-Pattern-Check offen |
| SD-Route auf G81 mit gepatchtem Paket | Mechanik identisch zu GM5-Präzedenz, **aber kein G81-Install-Beweis** |
| Rollback über SD-Route bei Bootloop | plausibel, **nicht für G81 belegt** |
| JTAG/Testpads/ROM-Loader G81 | **völlig unbekannt** |

## 6. Quellen

- `die Community-Firmware-Dokumentation` — Service-USB-Protokoll,
  Transaktionsform, „kein demonstrierter Flash-Writer"
- `die Community-Firmware-Dokumentation` — AHX/S-Record-Recovery nur GM1
- `die Community-Firmware-Dokumentation` — GM5-Paket-Präzedenz,
  Persistenz-Falle (Policy im RAM-Schatten **und** in `eep_fix`)
- `die Community-Firmware-Dokumentation` — Bank-Reload-Mechanik
- Panasonic Update-Katalog G80/G81/G85 (G81__V16.bin, 76 474 677 Bytes) und Panasonic-Update-
  Verfahren (SD-Karte in der Kamera formatieren, Playback-Modus, Setup → Firmware Update)
- Projektbefunde: `das Limit-Such-Verzeichnis: ` (Stopp-Limit, program-gepatcht.bin),
  `der eigene vollständige Programm-Read (Op 70)` (Referenz-Dump), `docs/key-recovery.md` (AES-Key)
