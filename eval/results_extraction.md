# Eval — gesamter Ablauf mit KI-Extraktion (Codex CLI)

80/80 Abrechnungen extrahiert. *Erkannt* = Urteil GELB oder ROT.

## Extraktion

- Felder korrekt: **2400/2400** (100.0%)
- Dokumente vollständig korrekt: **80/80**

## Erkennung

| Typ | n | ROT | GELB | GRÜN | erkannt | ausgelöste Regeln |
|---|---|---|---|---|---|---|
| genuine | 30 | 0 | 1 | 29 | – | YTD_AVG ×1 |
| overlay_edit | 5 | 5 | 0 | 0 | 5/5 | YTD_AVG ×5, STEUER_LST ×5, PDF_VERDECKT ×5, PDF_SCHRIFT ×5, PDF_SCHRIFT_DOPPELT ×5, PDF_ANGEHAENGT ×5, SV_RV ×4, SV_AV ×4, PDF_GEOMETRIE ×4, PDF_NACHTRAG ×4 |
| brutto_only | 5 | 5 | 0 | 0 | 5/5 | ARITH_NETTO ×5, YTD_AVG ×5, SV_RV ×5, SV_AV ×5, SV_KV ×3, SV_PV ×3, STEUER_LST ×2 |
| brutto_netto | 5 | 5 | 0 | 0 | 5/5 | YTD_AVG ×5, SV_RV ×5, SV_AV ×5, SV_PV ×3, SV_KV ×2, STEUER_LST ×2 |
| ytd_stale | 5 | 0 | 5 | 0 | 5/5 | YTD_AVG ×5 |
| bad_ids | 5 | 5 | 0 | 0 | 5/5 | ID_STEUER ×4, ID_SV ×1 |
| bad_dates | 5 | 5 | 0 | 0 | 5/5 | DATE_EINTRITT ×3, DATE_ERSTELLT ×2 |
| skilled | 5 | 0 | 0 | 5 | 0/5 |  |
| careful_edit | 5 | 0 | 5 | 0 | 5/5 | PDF_SCHRIFT_DOPPELT ×5, PDF_ANGEHAENGT ×5 |
| hand_fake | 5 | 0 | 5 | 0 | 5/5 | STEUER_LST ×5 |
| office_fake | 5 | 0 | 5 | 0 | 5/5 | PDF_ERZEUGER ×5 |

## Kennzahlen

- Erkennungsrate (ohne `skilled`): **45/45**
- Erkennungsrate gesamt: 45/50
- Echte Abrechnungen mit Hinweis (Fehlalarm): **1/30** (davon ROT: 0)

## Fehlalarme im Detail

- `024_genuine` (Profil `raise_large`): YTD_AVG: Ø 3.543,05 € vs. 3.900,00 €
