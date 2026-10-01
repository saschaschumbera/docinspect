# DocInspect — Prüfung von Gehaltsabrechnungen für Kreditanträge

Prüft deutsche Gehaltsabrechnungen auf Plausibilität und Manipulation. Jeder Befund
ist nachrechenbar: Regel, Soll, Ist. **Die KI liest Werte aus — sie entscheidet nicht
über Betrug.** Das tun deterministische Regeln und PDF-Forensik.

## Was geprüft wird

| Bereich | Prüfung | Schwere |
|---|---|---|
| Arithmetik | Netto = Brutto − Steuern − SV; Auszahlung = Netto − sonstige Abzüge | hart |
| Sozialversicherung | RV/AV exakt, KV im Zusatzbeitrags-Korridor, PV passend zu Kinderzahl/Alter/Sachsen, Beitragsbemessungsgrenzen, PKV nur oberhalb der Versicherungspflichtgrenze; Mini-/Midijob werden erkannt und ausgenommen | hart |
| Kennungen | Steuer-ID (ISO 7064 MOD 11,10), SV-Nummer (DRV-Prüfziffer), Geburtsdatum in der SV-Nummer, Betriebsnummer | hart / weich |
| Datumsangaben | Eintritt nicht nach dem Abrechnungsmonat, Erstellung nicht davor | hart |
| Jahreswerte | Jahresbrutto ≥ Monatsbrutto; laufendes Brutto passt zum Jahresdurchschnitt (Einmalzahlungen herausgerechnet) | hart / weich |
| PDF-Forensik | überdeckter Text unter nachträglich gezeichneten weißen Flächen, Beträge in abweichender Schrift, inkrementelle Nachspeicherung | hart / weich |

Urteil: **ROT** = mindestens ein harter Befund, **GELB** = Auffälligkeit zur manuellen Prüfung, **GRÜN** = unauffällig.
Rechengrößen stehen versioniert in [`rates.py`](src/docinspect/rates.py) (Stand 2026).

## Eval (Meilenstein 1)

65 synthetische Abrechnungen (30 echt, 35 manipuliert, 3 Layouts), Felder aus der
Ground Truth (= perfekte Extraktion), PDF-Forensik auf den echten Dateien:

- **30/30** erkennbare Manipulationen erkannt
- **1/30** echte Abrechnungen mit Hinweis (GELB, große Gehaltserhöhung), **0** fälschlich ROT
- **0/5** „gute Fälschungen“ erkannt — alle Werte konsistent neu berechnet; das kann
  keine Plausibilitätsprüfung leisten (→ Abgleich mit Kontoauszug / Arbeitgeber)

Details: [`eval/results.md`](eval/results.md)

```bash
pip install -e ".[dev]"
python scripts/build_dataset.py   # synthetisches Set → data/synthetic/
python eval/run_eval.py           # → eval/results.md
pytest
```

## Grenzen (bewusst)

- Lohnsteuer wird nicht nachgerechnet (Phase 2: BMF-Programmablaufplan); der Generator nähert sie nur an.
- PDF-Forensik greift nur bei digital erzeugten PDFs, nicht bei Scans.
- „Arbeitgeber existiert nicht“ braucht einen Registerabgleich (geplant).
- Alle Testdaten sind synthetisch und als MUSTER gekennzeichnet; echte Abrechnungen gehören nicht ins Repo.

## Roadmap

1. ✅ Regelwerk, PDF-Forensik, synthetisches Eval-Set
2. KI-Extraktion (Codex CLI, strukturiertes Schema) + Gegenprüfung jedes Werts gegen den Dokumenttext
3. Pipeline end-to-end, Pseudonymisierung fail-closed, Registerabgleich Arbeitgeber
4. Oberfläche, Case Study
