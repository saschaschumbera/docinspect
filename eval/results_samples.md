# Realitätscheck — Muster-Abrechnungen echter Lohnprogramme

## abacuslohn — YELLOW

Extrahiert: 10/2017, Brutto 2.550,00, Netto 1.879,48

- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –
- **ID_SV** (soft): SV-Nummer fehlt — Soll: – · Ist: –

## datev_2026_lngn16_a — RED

Extrahiert: 12/2025, Brutto 4.600,00, Netto 2.967,11

- **ID_STEUER** (hard): Steuer-ID beginnt mit 0: Test-/Musternummer, in echten Abrechnungen ausgeschlossen — Soll: – · Ist: 03215684959

## datev_2026_lngn16_b — RED

Extrahiert: 12/2025, Brutto 5.973,80, Netto 4.212,90

- **ID_STEUER** (hard): Steuer-ID beginnt mit 0: Test-/Musternummer, in echten Abrechnungen ausgeschlossen — Soll: – · Ist: 06985432518

## diepa_2025 — YELLOW

Extrahiert: 12/2009, Brutto 1.968,00, Netto 1.299,17

- **ARITH_NETTO** (soft): Netto = Brutto − Steuern − SV-Beiträge — beruht auf nicht belegtem Wert, manuell prüfen — Soll: 1.288,57 € · Ist: 1.299,17 €
- **ARITH_AUSZAHLUNG** (soft): Auszahlung = Netto − sonstige Abzüge — Scan: OCR-Lesefehler möglich, gegen das Original prüfen — Soll: 1.259,17 € · Ist: 1.254,17 €
- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –
- **EXTRAKT_BELEGT** (soft): Jeder ausgelesene Wert steht wörtlich im Dokument (Schutz vor Lese-/Halluzinationsfehlern) — Soll: – · Ist: lohnsteuer=238,66, soli=13,17, kirchensteuer=19,09, kv_an=160,48, pv_an=24,15, rv_an=196,32, av_an=27,56
- **PDF_ERZEUGER** (soft): Dokument stammt nicht aus einer Textverarbeitung, einem Grafikprogramm oder PDF-Editor — Soll: – · Ist: erzeugt/bearbeitet mit: InDesign

## haufe_2017 — GREEN

Extrahiert: 3/2017, Brutto 4.000,00 EUR, Netto 2.861,36 EUR


## kanzlei_baunach — YELLOW

Extrahiert: 3/2005, Brutto 2.333,50, Netto 1.620,64

- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –

## logn15_einmalbezug — YELLOW

Extrahiert: 11/2024, Brutto 7.454,37, Netto 4.924,13

- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –
- **ID_SV** (soft): SV-Nummer fehlt — Soll: – · Ist: –

## powerlohn — YELLOW

Extrahiert: 1/2015, Brutto 3.236,00, Netto 2.059,81

- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –
- **ID_SV** (soft): SV-Nummer fehlt — Soll: – · Ist: –

## snk_logn10 — YELLOW

Extrahiert: 1/2011, Brutto 490,00, Netto 388,93

- **ID_STEUER** (soft): Steuer-ID fehlt — Soll: – · Ist: –

