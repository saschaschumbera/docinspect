"""Manipulationen, wie sie bei gefälschten Einkommensnachweisen vorkommen.

Jede Funktion liefert die *sichtbaren* Werte nach der Manipulation — das ist,
was ein Sachbearbeiter (bzw. später die Extraktion) aus dem Dokument liest.
"""

import shutil
from decimal import Decimal
from pathlib import Path
from random import Random

import pymupdf

from ..models import Payslip
from .calc import Spec, build, cents, with_history
from .render import _FONT_CANDIDATES, LAYOUTS, de_amount

MANIPULATIONS = ["overlay_edit", "brutto_only", "brutto_netto", "ytd_stale", "bad_ids", "bad_dates", "skilled"]
# Später ergänzt, mit eigenem Zufallsgenerator ans Ende des Sets gehängt — Specs und Reihenfolge der
# ursprünglichen 65 Dokumente bleiben dadurch erhalten. (Die PDFs selbst ändern sich, wenn sich die
# Berechnung in calc.py ändert; der Extraktions-Cache in run_eval.py ist deshalb an den PDF-Inhalt gebunden.)
LATER_MANIPULATIONS = ["careful_edit", "hand_fake", "office_fake"]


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
    return build(with_history(spec, [cents(m * factor) for m in spec.history]))


def bad_ids(spec: Spec, rng: Random) -> Payslip:
    p = build(spec)
    assert p.sv_nummer and p.steuer_id  # der Generator setzt beide immer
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
    replacements = {
        de_amount(p.brutto): de_amount(new.brutto),
        de_amount(p.netto): de_amount(new.netto),
        de_amount(p.auszahlung): de_amount(new.auszahlung),
    }

    incremental = rng.random() < 0.5
    if incremental:
        shutil.copy(src_pdf, dst_pdf)
        doc = pymupdf.open(dst_pdf)
    else:
        doc = pymupdf.open(src_pdf)
    page = doc[0]
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        if word not in replacements:
            continue
        rect = pymupdf.Rect(x0, y0, x1, y1)
        page.draw_rect(rect + (-1, -1, 1, 1), color=None, fill=(1, 1, 1))
        size = round(rect.height / 1.15, 1)
        text = replacements[word]
        width = pymupdf.get_text_length(text, fontname="helv", fontsize=size)
        page.insert_text((rect.x1 - width, rect.y1 - rect.height * 0.22), text, fontname="helv", fontsize=size)
    if incremental:
        doc.saveIncr()
    else:
        doc.save(dst_pdf, garbage=3, deflate=True)
    doc.close()
    return new


def _font_file(layout: str) -> str:
    return next(p for p in _FONT_CANDIDATES[LAYOUTS[layout]] if Path(p).exists())


_ZERO_LABELS = {"soli": "Solidaritätszuschlag", "kirchensteuer": "Kirchensteuer"}


def careful_edit(src_pdf: Path, dst_pdf: Path, p: Payslip, spec: Spec, layout: str, rng: Random) -> Payslip:
    """Sorgfältiger Fälscher: Alle Werte stimmig hochgerechnet (wie skilled), dann im echten PDF
    ersetzt — alter Text entfernt statt weiß überdeckt, neuer Text in derselben Schrift und Größe,
    exakt rechtsbündig auf der alten Grundlinie, vollständig neu gespeichert. Regeln und die
    bisherige Forensik (verdeckter Text, fremde Schrift, Nachspeicherung) greifen hier nicht."""
    new = skilled(spec, rng)
    changes, zero_rows = {}, {}
    for field in (
        "brutto",
        "lohnsteuer",
        "soli",
        "kirchensteuer",
        "kv_an",
        "pv_an",
        "rv_an",
        "av_an",
        "netto",
        "auszahlung",
        "ytd_brutto",
    ):
        old_v, new_v = getattr(p, field), getattr(new, field)
        if old_v != new_v and old_v:
            changes[de_amount(old_v)] = de_amount(new_v)
        elif old_v != new_v:
            # "0,00" steht mehrfach im Dokument — Nullwerte über die Beschriftung ihrer Zeile finden
            # (durch die Erhöhung können Soli und Kirchensteuer von 0 auf einen Betrag steigen).
            zero_rows[_ZERO_LABELS[field]] = de_amount(new_v)

    font_file = _font_file(layout)
    font = pymupdf.Font(fontfile=font_file)
    doc = pymupdf.open(src_pdf)
    page = doc[0]
    spans = [("".join(chr(c[0]) for c in span["chars"]).strip(), span) for span in page.get_texttrace()]
    row_values = {round(span["chars"][0][2][1]): zero_rows[text] for text, span in spans if text in zero_rows}
    targets = []
    for text, span in spans:
        origin_y = span["chars"][0][2][1]
        new_text = changes.get(text) or (row_values.get(round(origin_y)) if text == "0,00" else None)
        if new_text:
            targets.append((pymupdf.Rect(span["bbox"]), span["size"], origin_y, new_text))
    for rect, *_ in targets:
        page.add_redact_annot(rect, fill=None, cross_out=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
    for rect, size, origin_y, text in targets:
        width = font.text_length(text, fontsize=size)
        page.insert_text((rect.x1 - width, origin_y), text, fontsize=size, fontname="Fk", fontfile=font_file)
    doc.save(dst_pdf, garbage=3, deflate=True)
    doc.close()
    return new


def hand_fake(spec: Spec, rng: Random) -> Payslip:
    """Fälscher ohne Lohnprogramm: Brutto, SV-Beiträge und Jahreswerte stimmig hochgerechnet,
    Lohnsteuer, Soli und Kirchensteuer aber nur mit demselben Faktor skaliert — so wirken sie
    plausibel, stimmen aber nicht mit dem amtlichen Verfahren überein (der Tarif ist progressiv)."""
    old, new = build(spec), skilled(spec, rng)
    ratio = new.brutto / old.brutto
    lst, soli, kist = (cents(t * ratio) for t in (old.lohnsteuer, old.soli, old.kirchensteuer))
    netto = new.brutto - (lst + soli + kist + new.kv_an + new.pv_an + new.rv_an + new.av_an)
    return new.model_copy(
        update={
            "lohnsteuer": lst,
            "soli": soli,
            "kirchensteuer": kist,
            "netto": netto,
            "auszahlung": netto - new.sonstige_abzuege,
        }
    )


def office_fake(spec: Spec, rng: Random) -> Payslip:
    """Nachbau in einer Textverarbeitung: alle Werte korrekt (auch die Lohnsteuer) — erkennbar nur
    an der Herkunft der Datei. Die Metadaten setzt build_dataset beim Rendern."""
    return skilled(spec, rng)


OFFICE_METADATA = {"creator": "Microsoft® Word für Microsoft 365", "producer": "Microsoft® Word für Microsoft 365"}
