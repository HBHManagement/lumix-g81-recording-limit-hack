# Lumix G81 — Analyse und Aufhebung des 29:59-Video-Limits

Eigenständige, unabhängige Reverse-Engineering-Analyse der Panasonic Lumix DMC-G81
(Firmware V1.60, Modellcode MC361) mit dem Ziel, das Video-Aufnahmelimit von
**29:59** auf **99:59** anzuheben. Alles in diesem Repo ist aus eigener Arbeit
entstanden und funktioniert ohne Zugriff auf private Referenz-Repositories.

**Wichtig:** Dieses Repo enthält keine Panasonic-Firmware, keine Dumps und
**keine kryptografischen Schlüsselwerte**. Die Werkzeuge erwarten, dass du
selbst ein Firmware-Image besorgst (von der Panasonic-Website) und eigene
Schlüssel selbst recherchierst (Methode s. unten).

## Der Weg (Kurzform der Story)

1. **RAM-Test:** Über den USB-Vendor-Service-Modus (VID 0x04DA / PID 0x2370)
   wurde das Live-RAM der Kamera ausgelesen (`tools/g81_service_read.py`) und
   systematisch nach Darstellungen von 30 Minuten / 1800 Sekunden durchsucht
   (`tools/limit_hunt.py`, `tools/const_scan.py`).
2. **Decode:** Das offizielle Firmware-Update (UPD-Format) wurde zerlegt
   (`tools/lumix_upd.py`). Die Programm-Module sind AES-128-CBC-verschlüsselt —
   allerdings mit **reduzierter Rundenzahl** (5 statt 10, bei `avchd_info` 4).
   Der Schlüssel lässt sich per Key-Schedule-Suche im Klartext-Schatten eines
   RAM-Dumps rekonstruieren (Methode dokumentiert in
   `docs/DOKUMENTATION-G81.md`; die konkreten Werte gehören zum eigenen Gerät
   und sind hier bewusst nicht enthalten).
3. **Patch:** In der dekodierten `program.bin` wurde die 29:59-Logik lokalisiert
   (Suchkampagne mit Xref-Analyse `tools/xref_region.py`, Disassembly und
   Zeitkonstanten-Suche `tools/zeitkonstanten.py`) und gepatcht —
   Ergebnis-Dokumentation: `docs/BERICHT-29-59-LIMIT.md`.
4. **Emulator-Verifikation:** Der gepatchte Bereich wurde vor jedem Flashen
   offline verifiziert (Disassembly/Spot-Checks), bevor irgendetwas ans Gerät ging.
5. **Safe-Flash:** Das Flashen folgt einem schriftlichen Protokoll mit
   NOR-Backup, externer Spannungsversorgung, Abbruch-Wächtern und
   Rollback-Pfad: `docs/SAFE-FLASH-PROTOKOLL.md`.

## Werkzeuge

| Werkzeug | Zweck |
|---|---|
| `tools/lumix_upd.py` | UPD-Container inspizieren, extrahieren, Module tabellarisch zeigen |
| `tools/g81_codec.py` | AES-128-CBC mit reduzierter Rundenzahl (4/5/10), reine Python-Implementierung; Key nur via `--key`/`G81_FW_KEY` |
| `tools/g81_decode.py` | Modul aus UPD-Container dekodieren (IV aus Modultabelle) |
| `tools/g81_reencode.py` | Gepatchtes Modul neu verschlüsseln, Hash-Feld (f32) neu rechnen, Container rebuilden |
| `tools/g81_usb_probe.py` | USB-Deskriptoren der Kamera prüfen (strikt lesend) |
| `tools/g81_service_read.py` | RAM über den Service-Transport lesen (Op 0x9B/0x5C, nur lesend) |
| `tools/g81_write_probe.py` | Umkehrbarer Ein-Halbwort-Schreibtest (Op 0x9C, mit harten Sicherheitsregeln) |
| `tools/limit_hunt.py` | Sucht 30-min-Konstanten in Dumps (alle plausiblen Encodings) |
| `tools/const_scan.py` | Konstanten-Scan in Addressbereichen |
| `tools/xref_region.py` / `xref_region2.py` | Xref-Analyse in einer Region |
| `tools/zeitkonstanten.py` | Suche nach Zeitkonstanten-Mustern in Dumps |

Alle Tools sind standalone (nur Python-Standardbibliothek; für die USB-Tools
zusätzlich `pyusb` + `libusb-package`) und nehmen Pfade/Keys als Argumente,
nicht als Konstanten.

## Dokumentation

- `docs/DOKUMENTATION-G81.md` — vollständige Chronik und Methodik des
  Reverse-Engineerings (RAM-Weg, Decode, Key-Recovery-Methode, Limit-Suche, Patch)
- `docs/BERICHT-29-59-LIMIT.md` — Bericht der Limit-Suchkampagne: wo das
  Limit sitzt und was gepatcht wurde
- `docs/SAFE-FLASH-PROTOKOLL.md` — Safe-Flash-Protokoll mit Rollback-Weg

## Sicherheit und Haftung

- **Alles auf eigene Verantwortung.** Ein Firmware-Eingriff kann die Kamera
  dauerhaft beschädigen und verletzt möglicherweise die Garantie.
- Dieses Repo liefert **keine fertige Custom-Firmware** und keine Binaries —
  nur Methodik, Analyse und Werkzeuge.
- Firmware-Images von Panasonic sind urheberrechtlich geschützt; dekodierte
  Inhalte nicht weitergeben.
- Die Schreibwerkzeuge erzwingen bewusst Sicherheitsregeln (zweites Gehäuse,
  Bestätigungs-Schalter, RAM-only) — umgehen ist zweckfrei, sie sind hart
  kodiert.
- Keine Garantie, keine Haftung der Autor:innen. MIT-Lizenz gilt für den Code
  dieses Repos, nicht für Panasonic-Firmware.

## Danksagung

Die Idee, das Aufnahmelimit über den USB-Service-Modus anzugehen, wurde von
der Community-getragenen Lumix-Firmware-Forschung inspiriert, die dasselbe
Verfahren an anderen Lumix-Modellen gezeigt hat (u. a. dem offenen,
MIT-lizenzierten s5-unlocker-Projekt). Dank an alle, die ihre Erkenntnisse
veröffentlicht haben — dieses Repo ist ein Versuch, in gleicher Offenheit
zurückzugeben.

## Lizenz

MIT — siehe `LICENSE`.
