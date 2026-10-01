# DocInspect — Prüfung von Gehaltsabrechnungen für Kreditanträge

Prüft deutsche Gehaltsabrechnungen auf Plausibilität und Manipulation. Jeder Befund
ist nachrechenbar: Regel, Soll, Ist. **Die KI liest Werte aus — sie entscheidet nicht
über Betrug.** Das tun deterministische Regeln und PDF-Forensik.

```
PDF → sichtbarer Text (weiß überdeckte Originalwerte entfernt)
    → KI-Extraktion: Werte wörtlich übernehmen, festes JSON-Schema (Codex CLI)
    → Umrechnung im Code + Belegprüfung: jeder Wert muss wörtlich im Dokument stehen
    → Regelwerk + PDF-Forensik → Urteil mit Begründung
```

```bash
python -m docinspect check abrechnung.pdf     # Exit-Code 0 = GRÜN, 1 = GELB, 2 = ROT
```

## Was geprüft wird

| Bereich | Prüfung | Schwere |
|---|---|---|
| Arithmetik | Netto = Brutto − Steuern − SV; Auszahlung = Netto − sonstige Abzüge | hart |
| Sozialversicherung | RV/AV exakt, KV im Zusatzbeitrags-Korridor, PV passend zu Kinderzahl/Alter/Sachsen, Beitragsbemessungsgrenzen, PKV nur oberhalb der Versicherungspflichtgrenze; Mini-/Midijob werden erkannt und ausgenommen | hart |
| Kennungen | Steuer-ID (ISO 7064 MOD 11,10), SV-Nummer (DRV-Prüfziffer), Geburtsdatum in der SV-Nummer, Betriebsnummer | hart / weich |
| Datumsangaben | Eintritt nicht nach dem Abrechnungsmonat, Erstellung nicht davor | hart |
| Jahreswerte | Jahresbrutto ≥ Monatsbrutto; laufendes Brutto passt zum Jahresdurchschnitt (Einmalzahlungen herausgerechnet) | hart / weich |
| PDF-Forensik | überdeckter Text unter nachträglich gezeichneten weißen Flächen, Beträge in abweichender Schrift, inkrementelle Nachspeicherung | hart / weich |
| Extraktion | jeder ausgelesene Betrag, jedes Datum und jede Kennung steht wörtlich im Dokument | weich |

Urteil: **ROT** = mindestens ein harter Befund, **GELB** = Auffälligkeit zur manuellen Prüfung, **GRÜN** = unauffällig.
Rechengrößen stehen versioniert in [`rates.py`](src/docinspect/rates.py) (Stand 2026).

## Eval

65 synthetische Abrechnungen (30 echt, 35 manipuliert in 7 Varianten, 3 Layouts).

| | Ground Truth (Obergrenze) | Gesamter Ablauf mit KI-Extraktion |
|---|---|---|
| Felder korrekt extrahiert | – | **1755/1755** |
| Erkennbare Manipulationen erkannt | 30/30 | **30/30** |
| Echte Abrechnungen mit Hinweis | 1/30 (GELB) | **1/30** (GELB, große Gehaltserhöhung) |
| Echte Abrechnungen fälschlich ROT | 0 | **0** |
| „Gute Fälschungen“ erkannt | 0/5 | 0/5 |

„Gute Fälschungen“ rechnen alle Werte konsistent neu — das kann keine Plausibilitäts-
prüfung leisten (→ Abgleich mit Kontoauszug / Arbeitgeber).
Details: [`eval/results.md`](eval/results.md), [`eval/results_extraction.md`](eval/results_extraction.md)

**Gefunden durch das Eval:** Mit numerischem Ausgabeformat las das Modell „6.225,00“
als `6.15` — die Belegprüfung fing es ab. Seitdem übernimmt das Modell Werte nur wörtlich,
umgerechnet wird im Code. Bei überklebten PDFs las es den verdeckten Originalwert; seitdem
geht nur der sichtbare Text an die Extraktion.

**Einordnung:** Drei saubere synthetische Layouts sind für die Extraktion leicht. Echte
Abrechnungen (DATEV, SAP, Lexware, Scans) werden schwerer — dafür ist die Belegprüfung da.

```bash
pip install -e ".[dev]"
python scripts/build_dataset.py   # synthetisches Set → data/synthetic/
python eval/run_eval.py           # → eval/results.md
pytest
```

## Grenzen (bewusst)

- Lohnsteuer wird nicht nachgerechnet (Phase 2: BMF-Programmablaufplan); der Generator nähert sie nur an.
- PDF-Forensik greift nur bei digital erzeugten PDFs; Scans brauchen OCR (noch nicht angebunden).
- Die Extraktion über die Codex CLI dauert ~10 s pro Dokument (Agent-Overhead) — für den
  Prototyp gedacht, im Betrieb wäre ein direkter API-Aufruf oder ein lokales Modell schneller.
- Ohne Pseudonymisierung: Der Dokumenttext geht derzeit vollständig an das Modell (Testdaten sind synthetisch).
- „Arbeitgeber existiert nicht“ braucht einen Registerabgleich (geplant).
- Alle Testdaten sind synthetisch und als MUSTER gekennzeichnet; echte Abrechnungen gehören nicht ins Repo.

## Roadmap

1. ✅ Regelwerk, PDF-Forensik, synthetisches Eval-Set
2. ✅ KI-Extraktion (Codex CLI, strukturiertes Schema) + Belegprüfung jedes Werts gegen den Dokumenttext
3. Pipeline end-to-end, Pseudonymisierung fail-closed, Registerabgleich Arbeitgeber
4. Oberfläche, Case Study
