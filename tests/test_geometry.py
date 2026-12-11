"""Feine Forensik auf Zeichenebene: Struktur- und Geometriespuren nachträglicher Bearbeitung."""

from random import Random

import pytest
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas

from docinspect.forensics import analyze_pdf
from docinspect.forensics.fonts import font_key
from docinspect.synth.calc import build, make_spec
from docinspect.synth.manipulate import careful_edit
from docinspect.synth.render import _font, render


def _failed(path):
    return {f.rule_id: f.actual for f in analyze_pdf(path) if not f.passed}


@pytest.mark.parametrize("layout", ["modern", "classic", "legacy"])
def test_careful_forgery_is_detected(tmp_path, layout):
    """Gleiche Schrift, gleiche Größe, exakt rechtsbündig, alter Text entfernt statt überdeckt,
    alle Werte stimmig: Regeln und klassische Forensik sehen nichts — die Struktur verrät es."""
    rng = Random(5)
    spec = make_spec(rng, "standard")
    p = build(spec)
    src, dst = tmp_path / "src.pdf", tmp_path / "edit.pdf"
    render(p, src, layout, spec.lines)
    careful_edit(src, dst, p, spec, layout, rng)
    failed = _failed(dst)
    assert {"PDF_ANGEHAENGT", "PDF_SCHRIFT_DOPPELT"} <= set(failed)
    assert not ({"PDF_VERDECKT", "PDF_SCHRIFT"} & set(failed))  # die klassischen Spuren fehlen tatsächlich
    assert _failed(src) == {}


@pytest.mark.parametrize(
    "basefont, key",
    [
        ("AAAAAA+ArialMT", "arial"),
        ("Arial Regular", "arial"),
        ("Arial-BoldMT", "arialbold"),
        ("Arial,Bold", "arialbold"),
        ("CourierNewPSMT", "couriernew"),
        ("Times New Roman Regular", "timesnewroman"),
        ("AAAAAB+TimesNewRomanPSMT", "timesnewroman"),
    ],
)
def test_font_key_keeps_style(basefont, key):
    assert font_key(basefont) == key


def _column_pdf(path, shift_x=0.0, shift_y=0.0, size_of_last=9.5, minus=False):
    """Spalte aus fünf rechtsbündigen Beträgen; der letzte optional versetzt — wie von Hand gesetzt."""
    font = _font("sans")
    c = Canvas(str(path))
    for i, (label, value) in enumerate(
        [("Gehalt", "4.000,00"), ("Lohnsteuer", "500,00"), ("KV", "340,00"), ("RV", "372,00"), ("Netto", "2.788,00")]
    ):
        y = 700 - 20 * i
        c.setFont(font, 9.5)
        c.drawString(50, y, label)
        last = i == 4
        c.setFont(font, size_of_last if last else 9.5)
        text = value + ("-" if minus and i == 1 else "")
        x = 500 + (pdfmetrics.stringWidth("-", font, 9.5) if minus and i == 1 else 0)
        c.drawRightString(x + (shift_x if last else 0), y + (shift_y if last else 0), text)
    c.save()


def test_geometry_clean_column(tmp_path):
    _column_pdf(tmp_path / "a.pdf", minus=True)  # DATEV-Minus hinter der Zahl darf nicht stören
    assert "PDF_GEOMETRIE" not in _failed(tmp_path / "a.pdf")


@pytest.mark.parametrize(
    "kwargs, hint",
    [
        ({"shift_x": 0.8}, "rechte Kante"),
        ({"shift_y": 1.2}, "Zeilengrundlinie"),
        ({"size_of_last": 9.0}, "Schriftgröße"),
    ],
)
def test_geometry_detects_hand_placed_value(tmp_path, kwargs, hint):
    _column_pdf(tmp_path / "a.pdf", **kwargs)
    failed = _failed(tmp_path / "a.pdf")
    assert "PDF_GEOMETRIE" in failed and hint in failed["PDF_GEOMETRIE"]
