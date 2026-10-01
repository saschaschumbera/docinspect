# DocInspect — Prüfung von Gehaltsabrechnungen für Kreditanträge

Prüft deutsche Gehaltsabrechnungen auf Plausibilität und Manipulation. Jeder Befund
ist nachrechenbar: Regel, Soll, Ist. **Die KI liest Werte aus und recherchiert den
Arbeitgeber — sie entscheidet nicht über Betrug.** Das tun deterministische Regeln,
PDF-Forensik und eine Belegprüfung jedes ausgelesenen Werts.

```
PDF → sichtbarer Text (weiß überdeckte Originalwerte entfernt)
    → KI-Extraktion: Werte wörtlich übernehmen, festes JSON-Schema (Codex CLI)
    → Umrechnung im Code + Belegprüfung: jeder Wert muss im Dokument stehen
    → Regelwerk + PDF-Forensik + Arbeitgeber-Recherche → Urteil mit Begründung
```

```bash
python -m docinspect check abrechnung.pdf             # Exit-Code 0 = GRÜN, 1 = GELB, 2 = ROT
python -m docinspect check abrechnung.pdf --offline   # ohne Arbeitgeber-Websuche
```

## Was geprüft wird

| Bereich | Prüfung | Schwere |
|---|---|---|
| Arithmetik | Netto = Brutto − Steuern − SV; Auszahlung = Netto ± einzeln ausgelesene Netto-Posten | hart |
| Sozialversicherung | RV/AV exakt, KV im Zusatzbeitrags-Korridor, PV passend zu Kinderzahl/Alter/Sachsen, Beitragsbemessungsgrenzen (2024 inkl. Ost), Bemessung auf SV-Brutto (Gehaltsumwandlung/bAV), KV-Freiheit nur oberhalb der Jahresarbeitsentgeltgrenze; Mini-/Midijob werden erkannt und ausgenommen | hart |
| Kennungen | Steuer-ID (ISO 7064 MOD 11,10; führende 0 = Testnummer), SV-Nummer (DRV-Prüfziffer), Geburtsdatum in der SV-Nummer, Betriebsnummer, Arbeitgeberangaben nach § 108 GewO | hart / weich |
| Datumsangaben | Eintritt nicht nach dem Abrechnungsmonat, Erstellung nicht davor | hart |
| Jahreswerte | Jahresbrutto ≥ Monatsbrutto; laufendes Brutto passt zum Jahresdurchschnitt (Einmalzahlungen herausgerechnet, Gesamt- oder SV-Brutto als Basis) | hart / weich |
| PDF-Forensik | überdeckter Text unter nachträglich gezeichneten weißen Flächen, Beträge in abweichender Schrift, inkrementelle Nachspeicherung | hart / weich |
| Arbeitgeber | online belegbar (Website, kununu, LinkedIn, Handelsregister) — jede genannte Quelle wird selbst abgerufen; Anschrift stimmig | weich |
| Extraktion | jeder ausgelesene Betrag, jedes Datum, jede Kennung steht im Dokument (auch DATEV-Schreibweisen wie `67940`, `011074`) | weich |

Urteil: **ROT** = mindestens ein harter Befund, **GELB** = Auffälligkeit zur manuellen Prüfung, **GRÜN** = unauffällig.
**Ein harter Befund, der auf einem nicht belegten Wert beruht, wird auf GELB herabgestuft** — ein
Lesefehler der KI darf nie einen Betrugsverdacht auslösen. Arbeitgeber-Befunde sind nie ROT: Dass eine
kleine Firma online nicht auffindbar ist, beweist nichts. Rechengrößen 2024–2026 stehen versioniert in
[`rates.py`](src/docinspect/rates.py).

## Eval

### 1. Synthetisches Set — Manipulationen

65 Abrechnungen (30 echt, 35 manipuliert in 7 Varianten, 3 Layouts):

| | Ground Truth (Obergrenze) | Gesamter Ablauf mit KI-Extraktion |
|---|---|---|
| Felder korrekt extrahiert | – | **1820/1820** |
| Erkennbare Manipulationen erkannt | 30/30 | **30/30** |
| Echte Abrechnungen mit Hinweis | 1/30 (GELB) | **1/30** (GELB, große Gehaltserhöhung) |
| Echte Abrechnungen fälschlich ROT | 0 | **0** |
| „Gute Fälschungen“ erkannt | 0/5 | 0/5 |

„Gute Fälschungen“ rechnen alle Werte konsistent neu — das kann keine Plausibilitätsprüfung leisten
(→ Abgleich mit Kontoauszug). Details: [`results.md`](eval/results.md), [`results_extraction.md`](eval/results_extraction.md)

### 2. Realitätscheck — Muster echter Lohnprogramme

9 öffentliche Muster (DATEV LNGN16/LOGN15/LOGN10, Lexware, Abacus, Power-Lohn; 2005–2025, ein Scan),
Quellen in [`samples.md`](eval/samples.md), Ergebnis in [`results_samples.md`](eval/results_samples.md):

- **0 fälschlich ROT durch Regeln oder Lesefehler.** Zweimal ROT wegen Steuer-IDs mit führender 0 —
  DATEV verwendet in seinen Mustern Testnummern; korrekt erkannt.
- Lexware-Muster GRÜN; übrige GELB nur wegen fehlender Steuer-ID/SV-Nummer in alten oder geschwärzten Mustern.
- Scan (Bild-PDF): korrekt als „manuell prüfen“ ausgesteuert (OCR folgt).

Der Realitätscheck hat sieben Annahmen gekippt, die das synthetische Set nicht zeigen konnte — u. a.
SV-Brutto ≠ Gesamtbrutto (Gehaltsumwandlung), DATEV-Beträge ohne Komma, freiwillig Versicherte mit
netto verrechnetem KV-Beitrag, Netto-Posten mit dokumentspezifischer Vorzeichenlogik, Jahreswerte nur
als SV-Brutto, einzeln positionierte Wörter ohne Leerzeichen in der PDF-Textebene.

### 3. Arbeitgeber-Recherche

8 reale und 10 erfundene Arbeitgeber, Ergebnis in [`results_employer.md`](eval/results_employer.md):

- **8/8 reale Arbeitgeber gefunden** und über abrufbare Quellen belegt (Impressum, Handelsregister).
  Ein Adresshinweis (Vorwerk) war korrekt — die im Testset hinterlegte Anschrift war veraltet.
- **10/10 erfundene Arbeitgeber markiert**, meist mit präzisem Grund („Lindenallee 19 liegt in 50968, nicht 50667“).
  Ein zufällig realer Name (gleichnamige Firma in Hamburg) fiel über die nicht passende Anschrift auf —
  das typische Muster „echter Firmenname, falsche Adresse“.

**Durch die Evals gefunden und behoben:** numerisches Ausgabeformat führte zu Lesefehlern (`6.225,00` → `6.15`);
bei überklebten PDFs las das Modell den verdeckten Originalwert; ein abstrakter „Netto-Saldo“ wurde als
Auszahlungsbetrag missverstanden (→ einzelne Posten mit Art statt Saldo); ein Codex-Aufruf ohne stdin wartete unbegrenzt.

```bash
pip install -e ".[dev]"
python scripts/build_dataset.py      # synthetisches Set → data/synthetic/
python eval/run_eval.py [--extract]  # Synthetik (Ground Truth / mit KI-Extraktion)
python eval/run_samples.py           # Realitätscheck (PDFs lokal in data/samples/)
python eval/run_employer.py          # Arbeitgeber-Recherche
pytest
```

## Grenzen (bewusst)

- Lohnsteuer wird nicht nachgerechnet (geplant: BMF-Programmablaufplan); der Generator nähert sie nur an.
- PDF-Forensik greift nur bei digital erzeugten PDFs; Scans brauchen OCR (noch nicht angebunden).
- Codex CLI: ~10 s pro Extraktion, ~20–40 s pro Arbeitgeber-Recherche — Prototyp; im Betrieb direkter API-Aufruf.
- Noch ohne Pseudonymisierung: Der Dokumenttext geht vollständig an das Modell (Testdaten sind synthetisch
  bzw. öffentliche Muster). An die Arbeitgeber-Recherche gehen nur Name und Anschrift des Arbeitgebers.
- Alle Testdaten sind synthetisch und als MUSTER gekennzeichnet; echte Abrechnungen gehören nicht ins Repo.

## Roadmap

1. ✅ Regelwerk, PDF-Forensik, synthetisches Eval-Set
2. ✅ KI-Extraktion + Belegprüfung; Realitätscheck auf Mustern echter Lohnprogramme
3. ✅ Arbeitgeber-Recherche · offen: Pseudonymisierung fail-closed, OCR für Scans
4. Oberfläche, Case Study
