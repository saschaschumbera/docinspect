# Eval — gesamter Ablauf mit KI-Extraktion (Codex CLI)

65/65 Abrechnungen extrahiert. *Erkannt* = Urteil GELB oder ROT.

## Extraktion

- Felder korrekt: **1815/1820** (99.7%)
- Dokumente vollständig korrekt: **64/65**

Abweichungen:

- `032_overlay_edit`: birth_date: None ≠ 1981-04-02; sv_nummer: None ≠ 53020481B839; steuer_id: None ≠ 91780578036; issue_date: None ≠ 2026-08-27; entry_date: None ≠ 2016-06-01

## Erkennung

| Typ | n | ROT | GELB | GRÜN | erkannt | ausgelöste Regeln |
|---|---|---|---|---|---|---|
| genuine | 30 | 0 | 1 | 29 | – | YTD_AVG ×1 |
| overlay_edit | 5 | 5 | 0 | 0 | 5/5 | YTD_AVG ×5, PDF_VERDECKT ×5, PDF_SCHRIFT ×5, SV_RV ×4, SV_AV ×4, PDF_NACHTRAG ×4, ID_STEUER ×1, ID_SV ×1 |
| brutto_only | 5 | 5 | 0 | 0 | 5/5 | ARITH_NETTO ×5, YTD_AVG ×5, SV_RV ×5, SV_AV ×5, SV_KV ×3, SV_PV ×3 |
| brutto_netto | 5 | 5 | 0 | 0 | 5/5 | YTD_AVG ×5, SV_RV ×5, SV_AV ×5, SV_PV ×3, SV_KV ×2 |
| ytd_stale | 5 | 0 | 5 | 0 | 5/5 | YTD_AVG ×5 |
| bad_ids | 5 | 5 | 0 | 0 | 5/5 | ID_STEUER ×4, ID_SV ×1 |
| bad_dates | 5 | 5 | 0 | 0 | 5/5 | DATE_EINTRITT ×3, DATE_ERSTELLT ×2 |
| skilled | 5 | 0 | 0 | 5 | 0/5 |  |

## Kennzahlen

- Erkennungsrate (ohne `skilled`): **30/30**
- Erkennungsrate gesamt: 30/35
- Echte Abrechnungen mit Hinweis (Fehlalarm): **1/30** (davon ROT: 0)

## Fehlalarme im Detail

- `024_genuine` (Profil `raise_large`): YTD_AVG: Ø 3.543,05 € vs. 3.900,00 €
