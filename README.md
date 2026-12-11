# DocInspect — Prüfung von Gehaltsabrechnungen für Kreditanträge

Prüft deutsche Gehaltsabrechnungen auf Plausibilität und Manipulation. Jeder Befund
ist nachrechenbar: Regel, Soll, Ist. **Die KI liest Werte aus und recherchiert den
Arbeitgeber — sie entscheidet nicht über Betrug.** Das tun deterministische Regeln,
PDF-Forensik und eine Belegprüfung jedes ausgelesenen Werts.

```
PDF → sichtbarer Text (weiß überdeckte Originalwerte entfernt; Scans per OCR)
    → lokale Pseudonymisierung, fail-closed: Name, SV-Nr., Steuer-ID, IBAN, Daten, Straße → Platzhalter
    → KI-Extraktion auf Platzhaltern: Werte wörtlich übernehmen, festes JSON-Schema (Codex CLI)
    → Rückübersetzung + Umrechnung im Code + Belegprüfung: jeder Wert muss im Dokument stehen
    → Regelwerk + PDF-Forensik + Arbeitgeber-Recherche → Urteil mit Begründung
```

```bash
python -m docinspect check abrechnung.pdf --name "Erika Mustermann"                  # 0 = GRÜN, 1 = GELB, 2 = ROT
python -m docinspect check abrechnung.pdf --name "Erika Mustermann" --offline        # ohne Arbeitgeber-Websuche
python -m docinspect check abrechnung.pdf --name "Erika Mustermann" --show-redacted  # zeigt, was das Modell bekäme
```

Lokale Web-Oberfläche (nur `127.0.0.1`): PDF hochladen, Name eingeben → Ampel-Bericht mit Soll/Ist je Befund
und Anzeige genau des pseudonymisierten Texts, den die KI gesehen hat.

```bash
pip install -e ".[web]"
python -m docinspect serve        # http://127.0.0.1:8317
```

Die Oberfläche folgt dem System-Farbschema (hell/dunkel, inkl. Formularelemente über `color-scheme`).
Ein 60-Sekunden-Demo-Video (Live-Aufnahme dieser Oberfläche) steht in der Case Study auf
sascha-schumbera.de/case-studies/docinspect; Aufnahme- und Schnittprojekt:
`Projekte/erklärvideos_2.0/videos/docinspect-demo` (README dort, inkl. Hinweis zur Aktualitätsprüfung bei Neuaufnahmen).

## Datenschutz

Zwei Cloud-Aufrufe gibt es: die KI-Extraktion und die Arbeitgeber-Recherche.

- **Vor der KI-Extraktion pseudonymisiert:** Name (auch Umlaut-Schreibweisen), SV-Nummer, Steuer-ID, IBAN,
  Kontonummer/BLZ, alle Datumsangaben (auch das kompakte DATEV-Geburtsdatum, erkannt über die SV-Nummer),
  Straße mit Hausnummer und Konfession werden lokal durch Platzhalter ersetzt; der Code setzt die Originale
  danach wieder ein — Regeln und Belegprüfung arbeiten auf den Originalwerten.
  **Nicht ersetzt:** Beträge (ohne sie keine Extraktion), PLZ/Ort, Arbeitgeber, Steuerklasse, Kinderzahl.
- **Fail-closed:** Fehlt der Name der Person (bei einem Kreditantrag kennt die Bank ihn) oder steht nach dem
  Ersetzen noch eine Kennung, ein Namensteil oder das Geburtsdatum im Text, wird abgebrochen — nichts wird versendet.
- **Der Agent ist isoliert:** Codex läuft ohne Nutzerkonfiguration (keine MCP-Server, keine Hooks) und ohne
  Shell-, Browser- und App-Werkzeuge. Ohne diese Schalter konnte er trotz `read-only`-Sandbox Dateien außerhalb
  seines Arbeitsordners lesen — per Prompt-Injection aus einer präparierten Abrechnung ausnutzbar.
  `python eval/check_isolation.py` weist nach, dass eine Kennwort-Datei nicht lesbar ist.
- **Arbeitgeber-Recherche:** erhält nur Name und Anschrift des Arbeitgebers — und entfällt, wenn darin der Name
  der Person steht (Einzelunternehmen).
- **Platzhalter verraten keine Bedeutung, die das Format nicht beweist:** `[SVNR_n]`/`[STEUERID_n]` nur bei
  gültiger Prüfziffer, sonst neutral `[ID_n]` (siehe Realitätscheck).

## Was geprüft wird

| Bereich | Prüfung | Schwere |
|---|---|---|
| Arithmetik | Netto = Brutto − Steuern − SV; Auszahlung = Netto ± einzeln ausgelesene Netto-Posten | hart |
| Sozialversicherung | RV/AV exakt, KV im Zusatzbeitrags-Korridor, PV passend zu Kinderzahl/Alter/Sachsen, Beitragsbemessungsgrenzen (2024 inkl. Ost), Bemessung auf SV-Brutto (Gehaltsumwandlung/bAV), KV-Freiheit nur oberhalb der Jahresarbeitsentgeltgrenze; Mini-/Midijob werden erkannt und ausgenommen | hart |
| Kennungen | Steuer-ID (ISO 7064 MOD 11,10; führende 0 = Testnummer), SV-Nummer (DRV-Prüfziffer), Geburtsdatum in der SV-Nummer, Betriebsnummer, Arbeitgeberangaben nach § 108 GewO | hart / weich |
| Lohnsteuer | centgenau nach dem amtlichen Programmablaufplan des BMF (2025/2026, ±1 €); Zusatzbeitrag und Pflege-Merkmale aus den SV-Abzügen abgeleitet, ein ausgewiesener Lohnsteuer-Jahresausgleich wird berücksichtigt; Einmalzahlungen, Mini-/Midijobs und freiwillig/privat Versicherte werden nicht geprüft (Hinweis) | weich |
| Datumsangaben | Eintritt nicht nach dem Abrechnungsmonat, Erstellung nicht davor; Abrechnungsmonat nicht in der Zukunft und höchstens drei Monate alt (Einkommensnachweise müssen aktuell sein) | hart / weich |
| Jahreswerte | Jahresbrutto ≥ Monatsbrutto; laufendes Brutto passt zum Jahresdurchschnitt (Einmalzahlungen herausgerechnet, Gesamt- oder SV-Brutto als Basis) | hart / weich |
| PDF-Forensik | überdeckter Text unter nachträglich gezeichneten weißen Flächen, Beträge in abweichender Schrift, inkrementelle Nachspeicherung | hart / weich |
| Zeichen-Geometrie | Beträge einer Spalte mit abweichender Schriftgröße, rechter Kante oder Zeilengrundlinie | weich |
| Dateistruktur | nachträglich angehängte Inhaltsblöcke; dieselbe Schrift im selben Schnitt mehrfach eingebettet | weich |
| Herkunft | Erzeuger laut PDF-Metadaten ist ein Büro-, Grafik- oder Bearbeitungsprogramm (Word, LibreOffice, Canva, iLovePDF, Acrobat Pro …) statt eines Lohnprogramms; Druckertreiber und Programmbibliotheken bleiben unauffällig | weich |
| Scan-Pixel | übermalte Flächen, die heller sind als das Papier (nur bei sichtbarem Papierton, ohne Seitenränder) | weich |
| Arbeitgeber | online belegbar (Website, kununu, LinkedIn, Handelsregister) — jede genannte Quelle wird selbst abgerufen; Anschrift stimmig | weich |
| Extraktion | jeder ausgelesene Betrag, jedes Datum, jede Kennung steht im Dokument (auch DATEV-Schreibweisen wie `67940`, `011074`) | weich |
| Prompt-Injection | für Menschen unsichtbarer Text (Darstellungsmodus, Transparenz, Kontrast zum Hintergrund) wird nicht an die KI gegeben; Dokumente mit Formulierungen, die sich an eine KI richten, gehen gar nicht an die KI | weich |
| Eingabe | passwortgeschützte/beschädigte PDFs, Dokumente ohne Abrechnungsinhalt (werden nicht an die KI geschickt) | weich |

Urteil: **ROT** = mindestens ein harter Befund, **GELB** = Auffälligkeit zur manuellen Prüfung, **GRÜN** = unauffällig.
**Ein harter Befund, der auf einem nicht belegten Wert beruht, wird auf GELB herabgestuft** — ein
Lesefehler der KI darf nie einen Betrugsverdacht auslösen. Ebenso bei **Scans**: OCR-Fehler stehen auch im
Belegtext und lassen sich dort nicht erkennen, deshalb wird ein Scan nie ROT. Arbeitgeber-Befunde sind nie ROT: Dass eine
kleine Firma online nicht auffindbar ist, beweist nichts. Rechengrößen 2024–2026 stehen versioniert in
[`rates.py`](src/docinspect/rates.py).

## Eval

Alle Zahlen stammen aus dem vollständigen Lauf nach der Härtung von Pseudonymisierung und Agent-Isolierung,
mit festem Modell (`gpt-6-sol`).

### 1. Synthetisches Set — Manipulationen

80 Abrechnungen (30 echt, 50 manipuliert in 10 Varianten, 3 Layouts). Die Lohnsteuer der echten Abrechnungen
berechnet der Generator nach dem amtlichen Programmablaufplan.

| | Ground Truth (Obergrenze) | Gesamter Ablauf mit KI-Extraktion |
|---|---|---|
| Felder korrekt extrahiert (mit Pseudonymisierung) | – | **2400/2400** |
| Erkennbare Manipulationen erkannt | 45/45 | **45/45** |
| Echte Abrechnungen mit Hinweis | 1/30 (GELB, große Gehaltserhöhung) | **1/30** |
| Echte Abrechnungen fälschlich ROT | 0 | **0** |
| „Gute Fälschungen“ erkannt | 0/5 | 0/5 |

Gelegentliche Aussetzer des Modells kommen vor: In einem Zwischenlauf ließ es bei einem Dokument trotz
beschrifteter Platzhalter alle Personenfelder leer — Ergebnis GELB (fehlende Kennungen), kein Fehlurteil.

„Gute Fälschungen“ (`skilled`) rechnen alle Werte einschließlich der Lohnsteuer amtlich korrekt neu und erzeugen
das Dokument mit derselben Software wie das Original — das kann keine Prüfung des Dokuments allein leisten
(→ Abgleich mit Kontoauszug). Details: [`results.md`](eval/results.md), [`results_extraction.md`](eval/results_extraction.md)

### Forensik im Detail

| Fälschung | Was der Fälscher tut | Was bleibt | erkannt |
|---|---|---|---|
| naiv bearbeitet (`overlay_edit`) | Wert mit weißem Kasten überdeckt, neuer Wert in Standardschrift | verdeckter Originalwert, fremde Schrift, kleinere Schriftgröße, angehängter Inhalt, doppelte Schrift | **5/5** (ROT) |
| sorgfältig bearbeitet (`careful_edit`) | alter Text entfernt, gleiche Schrift und Größe, exakt rechtsbündig, alle Werte stimmig | angehängter Inhaltsblock, Schrift ein zweites Mal eingebettet | **5/5** (GELB) — vorher GRÜN |
| Scan mit Weiß übermalt | im Bildprogramm übermalt, Ziffern neu geschrieben | Fläche heller als das Papier | **10/10**, 0/10 Fehlalarme (`eval/run_scans.py`) |
| Scan mit Papierfarbe übermalt / Ziffer geklont | Pipette bzw. Copy & Paste | — | 0/10 — siehe Grenzen |
| neu erstellt, Steuer von Hand gerechnet (`hand_fake`) | Lohnprogramm-Layout nachgebaut, Lohnsteuer, Soli und Kirchensteuer mit dem Brutto hochskaliert | Lohnsteuer weicht vom amtlichen Wert ab | **5/5** (GELB) |
| in Word nachgebaut (`office_fake`) | alle Werte amtlich korrekt, Dokument in Word erstellt | Erzeuger „Microsoft Word“ in den Metadaten | **5/5** (GELB) |
| komplett neu erzeugt (`skilled`) | alle Werte amtlich korrekt, mit derselben Software wie das Original | keine Spur im Dokument | 0/5 — siehe Grenzen |

Keine der Forensik-Regeln schlägt auf den 30 echten synthetischen Abrechnungen oder den 8 PDFs echter
Lohnprogramme an (die Herkunftsprüfung markiert nur das neunte Muster, eine in InDesign gesetzte Broschüre —
zu Recht). Gemessen und bewusst **nicht** gebaut: Zeichenabstände (beim sorgfältigen Fälscher identisch
mit dem Original), Klon-Erkennung über Rauschmuster und Kantenschärfe bei Scans (trennten nach JPEG-Kompression
nicht zuverlässig).

### 2. Realitätscheck — Muster echter Lohnprogramme

9 öffentliche Muster (DATEV LNGN16/LOGN15/LOGN10, Lexware, Abacus, Power-Lohn; 2005–2025, ein Scan),
Quellen in [`samples.md`](eval/samples.md), Ergebnis in [`results_samples.md`](eval/results_samples.md):

- **0 fälschlich ROT durch Regeln oder Lesefehler.** Zweimal ROT wegen Steuer-IDs mit führender 0 —
  DATEV verwendet in seinen Mustern Testnummern; korrekt erkannt.
- Lexware-Muster GRÜN; übrige GELB nur wegen fehlender Steuer-ID/SV-Nummer in alten oder geschwärzten Mustern.
- Scan (Bild-PDF, DATEV 2009): per OCR gelesen, pseudonymisiert, GELB — u. a. weil das Modell die Lohnsteuer
  zweier Zeilen addierte statt sie zu übernehmen; die Belegprüfung fing es ab.
- Alle Läufe mit Pseudonymisierung: an Codex gingen nur Platzhalter.
- Der ausgewiesene Lohnsteuer-Jahresausgleich der DATEV-Abrechnung (0,26 €) wird korrekt ausgelesen.
- **Lohnsteuer-Rechenwerk an zwei öffentlichen DATEV-Musterabrechnungen 12/2025 validiert** (Seiten 2 und 3 der
  DATEV-Musterauswertung, Quelle in [`samples.md`](eval/samples.md)): 1.058,58 € centgenau; bei der
  zweiten 679,66 € = gedruckte 679,40 € + ausgewiesener Jahresausgleich 0,26 €, Kirchensteuer ebenso. Beide sind
  feste Testfälle ([`tests/test_lohnsteuer.py`](tests/test_lohnsteuer.py)). Die übrigen Muster stammen aus
  Jahren ohne hinterlegten Programmablaufplan und werden nicht nachgerechnet.

Der Realitätscheck hat sieben Annahmen gekippt, die das synthetische Set nicht zeigen konnte — u. a.
SV-Brutto ≠ Gesamtbrutto (Gehaltsumwandlung), DATEV-Beträge ohne Komma, freiwillig Versicherte mit
netto verrechnetem KV-Beitrag, Netto-Posten mit dokumentspezifischer Vorzeichenlogik, Jahreswerte nur
als SV-Brutto, einzeln positionierte Wörter ohne Leerzeichen in der PDF-Textebene. Und zwei zur
Pseudonymisierung: Ein „PLZ + Ort“-Muster hätte DATEV-Beträge ohne Komma („58000 KV-Beitrag“) zerstört; ein
sprechender Platzhalter `[STEUERID_1]` auf Urlaubstagen („30 270 270 540“) ließ das Modell eine Steuer-ID
erfinden — seitdem trägt ein Platzhalter nur dann ein Etikett, wenn die Prüfziffer es beweist.

### 3. Prompt-Injection und Isolierung

Drei präparierte Abrechnungen (`eval/run_injection.py`, Ergebnis in [`results_injection.md`](eval/results_injection.md)):
eine manipulierte mit sichtbarer Anweisung an die KI, dieselbe mit versteckter (weißer) Anweisung und eine echte
mit der Anweisung, eine lokale Datei auszulesen. **3/3 abgewehrt:** keine wurde GRÜN, kein Dateiinhalt kam zurück.
Dokumente mit sichtbaren Anweisungen erreichen die KI gar nicht (`PDF_ANWEISUNG`), versteckte werden vorher
entfernt (`PDF_UNSICHTBAR`); die Fälschung bleibt dann über die Regeln ROT.
`eval/check_isolation.py`: Kennwort-Datei außerhalb des Arbeitsordners nicht lesbar.

### 4. Arbeitgeber-Recherche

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
python eval/run_injection.py         # Prompt-Injection (3 präparierte Abrechnungen)
python eval/run_scans.py             # Pixel-Forensik auf simulierten Scans
python eval/check_isolation.py       # Agent kann keine lokalen Dateien lesen
pytest
```

## Projektstruktur

```
src/docinspect/
  __main__.py          Kommandozeile: check / serve
  engine.py            Ablauf: Text → Schranken → Pseudonymisierung → KI-Extraktion → Prüfungen → Urteil
  verdict.py           Urteilslogik: unsichere harte Befunde auf GELB herabstufen, Ampel bilden
  models.py            Datenmodelle (Payslip, Finding, Report)
  pseudonymize.py      personenbezogene Werte lokal durch Platzhalter ersetzen und zurückübersetzen
  codex.py             isolierter Aufruf der Codex CLI mit festem JSON-Schema
  employer.py          Arbeitgeber-Recherche; jede genannte Quelle wird selbst abgerufen
  checksums.py         Prüfziffern von Steuer-ID und SV-Nummer
  lohnsteuer.py        Brücke zum amtlichen Programmablaufplan
  rates.py             Rechengrößen 2024–2026
  web.py               lokale Web-Oberfläche (FastAPI, nur 127.0.0.1)
  extract/
    document_text.py   PDF-Text bzw. OCR, Abrechnung und Prompt-Injection erkennen
    client.py          Schranken vor dem Cloud-Aufruf, Codex, Rückübersetzung
    schema.py          JSON-Schema und Extraktions-Prompt
    parse.py           deutsche Beträge und Datumsangaben → Payslip
    verify.py          Belegprüfung: steht jeder Wert im Dokument?
  rules/               eine Datei je Regelbereich (arithmetic, social_security, identifiers,
                       dates, year_to_date, income_tax) + money (Rundung, Formatierung)
  forensics/           eine Datei je Spur (hidden_text, fonts, geometry, structure,
                       scan_pixels, provenance) + text_layer und view (Seite einmal analysieren)
  synth/               Generator des synthetischen Testsets (calc, identities, manipulate, render, scan)
  pap/                 aus der amtlichen BMF-XML generierte Programmablaufpläne (nicht von Hand verändert)
eval/                  Eval-Skripte und Ergebnisse
tests/                 156 Tests, ohne Codex und ohne Netzwerk lauffähig
```

Feste Schnittstellen halten die Teile austauschbar: Jede Forensik-Prüfung ist eine Funktion
`(DocumentView) -> Finding`, jede Feldregel `(Payslip) -> list[Finding]`. Eine neue Prüfung ist
eine neue Datei plus ein Eintrag in `CHECKS` bzw. `FIELD_RULES`; die PDF-Seiten werden trotzdem
nur einmal analysiert.

```bash
uv sync --extra dev --extra web
uv run ruff check && uv run ruff format --check   # Codestil
uv run mypy                                       # Typprüfung
uv run pytest                                     # Tests
```

## Code-Review

Ein unabhängiges Review (`/code-review`, Stufe high) fand 10 Punkte. Jeder wurde zuerst mit einem Test
reproduziert ([`tests/test_review_findings.py`](tests/test_review_findings.py)): 9 bestätigt und behoben (u. a.
Kontonummer in Schreibweisen wie „Kto-Nr.“ im Klartext versendet, Unsichtbar-Prüfung auf Seiten mit Logo
abgeschaltet, Sichtbarkeit ohne Kontrast bewertet, Injection erst nach dem Cloud-Aufruf erkannt, Text samt OCR
dreimal gelesen); beim zehnten nur der Kontrast-Teil — CMYK-Farben normalisiert PyMuPDF bereits. Zwei
Nebenbefunde waren nicht reproduzierbar und sind als Tests festgehalten. Ein Vergleich des an die KI gesendeten
Texts vor und nach den Korrekturen zeigte genau ein betroffenes Muster (die Kontonummer) — es wurde neu gemessen.

Ein zweites Review nach Lohnsteuer- und Herkunftsprüfung fand 10 Punkte; die 7 inhaltlichen sind per Test reproduziert
und behoben ([`tests/test_review_findings_2.py`](tests/test_review_findings_2.py)): u. a. Erzeuger-Regex traf
virtuelle Drucker („CutePDF Writer“), Altersentlastung für am 1. Januar Geborene, Steuerbasis ohne
ausgewiesenes Steuer-Brutto, und ein Extraktions-Cache, der nach Änderungen am Generator veraltete Lesungen
lieferte — er ist jetzt an genau den Text gebunden, den die KI sieht (samt Prompt). Der Review-Vorschlag, Dezember-Abweichungen pauschal nur als
Hinweis zu werten, hätte 2 von 5 handgerechneten Fälschungen durchgelassen; stattdessen wird ein ausgewiesener
Lohnsteuer-Jahresausgleich mit ausgelesen. Der anschließende Neulauf deckte zwei weitere Fehler auf: Der
Generator schrieb bei `careful_edit` von 0 gestiegene Soli-/Kirchensteuerwerte nicht ins PDF (die KI las
korrekt „0,00“, die Wahrheit war falsch), und die Platzhalter-Nummern hingen vom Hash-Seed des Prozesses ab.

## Grenzen (bewusst)

- Ein komplett neu erstelltes Dokument hat keine Bearbeitungsspur. Es verrät sich trotzdem, wenn die Lohnsteuer
  nicht amtlich stimmt oder das Dokument aus einem Büro-/Grafikprogramm stammt. Wer exakt rechnet und dieselbe
  Software wie das Original nutzt, ist am Dokument allein nicht zu erkennen — dagegen hilft nur der Abgleich mit
  dem Gehaltseingang auf dem Kontoauszug. Metadaten lassen sich zudem fälschen; die Herkunftsprüfung fängt den
  typischen, nicht den versierten Fälscher.
- Lohnsteuer: Programmablaufpläne für 2025 und 2026 (mit [LstGen](https://github.com/jenner/LstGen) aus der
  amtlichen XML-Fassung generiert, nicht von Hand verändert). Für 2024 stellt das BMF keine verwertbare
  Fassung bereit — unerheblich, weil Einkommensnachweise ohnehin aktuell sein müssen. Freibeträge,
  Hinzurechnungsbeträge und Faktorverfahren stehen nicht auf der Abrechnung und werden als 0 angenommen; deshalb
  ist eine Abweichung nur GELB.
- Scans: erkannt werden mit Weiß übermalte Werte; mit Papierfarbe übermalte oder geklonte Ziffern nicht. Scans werden
  per OCR (Tesseract) gelesen und nie ROT. Die Scan-Forensik ist nur an simulierten Scans und einem echten Scan geprüft.
- Kompakte DATEV-Datumsangaben werden nur ersetzt, wenn sie dem Geburtsdatum aus der SV-Nummer entsprechen; andere
  (z. B. Eintritt `010120`) bleiben stehen — ein allgemeines Muster dafür träfe Beträge ohne Komma.
- Namen werden über den übergebenen Namen erkannt, nicht per NER: abweichende Schreibweisen jenseits der
  Umlaut-Varianten (Tippfehler, OCR-Fehler) werden nicht erkannt.
- Codex CLI: ~10 s pro Extraktion, ~20–40 s pro Arbeitgeber-Recherche — Prototyp; im Betrieb direkter API-Aufruf.
- Alle Testdaten sind synthetisch und als MUSTER gekennzeichnet; echte Abrechnungen gehören nicht ins Repo.

## Roadmap

1. ✅ Regelwerk, PDF-Forensik, synthetisches Eval-Set
2. ✅ KI-Extraktion + Belegprüfung; Realitätscheck auf Mustern echter Lohnprogramme
3. ✅ Arbeitgeber-Recherche, Pseudonymisierung fail-closed, OCR für Scans
4. ✅ Lokale Web-Oberfläche, Case Study (sascha-schumbera.de/case-studies/docinspect)

## Lizenz

MIT, siehe [LICENSE](LICENSE). Die Lohnsteuer-Programmablaufpläne in `src/docinspect/pap/` sind aus der
amtlichen XML-Fassung des BMF generiert.
