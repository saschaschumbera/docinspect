"""Manipulationen, wie sie bei gefälschten Einkommensnachweisen vorkommen.

Jede Funktion liefert die *sichtbaren* Werte nach der Manipulation — das ist,
was ein Sachbearbeiter (bzw. später die Extraktion) aus dem Dokument liest.
"""

import shutil
from decimal import Decimal
from pathlib import Path
from random import Random

import fitz

from ..models import Payslip
from .calc import Spec, _cents, build, with_history
from .render import de_amount

MANIPULATIONS = ["overlay_edit", "brutto_only", "brutto_netto", "ytd_stale", "bad_ids", "bad_dates", "skilled"]


def _delta(rng: Random, brutto: Decimal) -> Decimal:
    return Decimal(round(float(brutto) * rng.uniform(0.25, 0.6) / 50) * 50)


def brutto_only(spec: Spec, rng: Random) -> Payslip:
    """Brutto erhöht, alles andere unverändert (neu gerendert)."""
    p = build(spec)
    return p.model_copy(update={"brutto": p.brutto + _delta(rng, p.brutto)})


def brutto_netto(spec: Spec, rng: Random) -> Payslip:
    """Brutto und Netto um denselben Betrag erhöht: Arithmetik stimmt, Abgaben nicht."""
    p = build(spec)
    d = _delta(rng, p.brutto)
    return p.model_copy(update={"brutto": p.brutto + d, "netto": p.netto + d, "auszahlung": p.auszahlung + d})


def ytd_stale(spec: Spec, rng: Random) -> Payslip:
    """Monat sauber neu berechnet, aber Jahresbrutto nicht angepasst."""
    old = build(spec)
    d = _delta(rng, spec.history[-1])
    p = build(with_history(spec, spec.history[:-1] + [spec.history[-1] + d]))
    return p.model_copy(update={"ytd_brutto": old.ytd_brutto})


def skilled(spec: Spec, rng: Random) -> Payslip:
    """Alle Monate konsistent hochgerechnet — mit Plausibilitätsregeln nicht erkennbar."""
    factor = Decimal(str(round(rng.uniform(1.25, 1.6), 2)))
    return build(with_history(spec, [_cents(m * factor) for m in spec.history]))


def bad_ids(spec: Spec, rng: Random) -> Payslip:
    p = build(spec)
    if rng.random() < 0.5:
        sv = p.sv_nummer
        return p.model_copy(update={"sv_nummer": sv[:-1] + str((int(sv[-1]) + rng.randint(1, 9)) % 10)})
    sid = p.steuer_id
    return p.model_copy(update={"steuer_id": sid[:-1] + str((int(sid[-1]) + rng.randint(1, 9)) % 10)})


def bad_dates(spec: Spec, rng: Random) -> Payslip:
    from datetime import date, timedelta
    p = build(spec)
    start = date(p.period_year, p.period_month, 1)
    if rng.random() < 0.5:
        return p.model_copy(update={"entry_date": start + timedelta(days=rng.randint(35, 90))})
    return p.model_copy(update={"issue_date": start - timedelta(days=rng.randint(10, 40))})


def overlay_edit(src_pdf: Path, dst_pdf: Path, p: Payslip, rng: Random) -> Payslip:
    """Naive PDF-Bearbeitung: alten Wert weiß überdecken, neuen Wert in Standardschrift darüber."""
    d = _delta(rng, p.brutto)
    new = p.model_copy(update={"brutto": p.brutto + d, "netto": p.netto + d, "auszahlung": p.auszahlung + d})
    replacements = {de_amount(p.brutto): de_amount(new.brutto), de_amount(p.netto): de_amount(new.netto),
                    de_amount(p.auszahlung): de_amount(new.auszahlung)}

    incremental = rng.random() < 0.5
    if incremental:
        shutil.copy(src_pdf, dst_pdf)
        doc = fitz.open(dst_pdf)
    else:
        doc = fitz.open(src_pdf)
    page = doc[0]
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        if word not in replacements:
            continue
        rect = fitz.Rect(x0, y0, x1, y1)
        page.draw_rect(rect + (-1, -1, 1, 1), color=None, fill=(1, 1, 1))
        size = round(rect.height / 1.15, 1)
        text = replacements[word]
        width = fitz.get_text_length(text, fontname="helv", fontsize=size)
        page.insert_text((rect.x1 - width, rect.y1 - rect.height * 0.22), text, fontname="helv", fontsize=size)
    if incremental:
        doc.saveIncr()
    else:
        doc.save(dst_pdf, garbage=3, deflate=True)
    doc.close()
    return new
