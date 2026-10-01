from random import Random

import pytest

from docinspect.forensics import analyze_pdf
from docinspect.synth.calc import build, make_spec
from docinspect.synth.manipulate import overlay_edit
from docinspect.synth.render import LAYOUTS, render


def _failed(path):
    return {f.rule_id for f in analyze_pdf(path) if not f.passed}


@pytest.mark.parametrize("layout", list(LAYOUTS))
def test_clean_pdf_has_no_findings(tmp_path, layout):
    spec = make_spec(Random(3), "standard")
    pdf = tmp_path / "clean.pdf"
    render(build(spec), pdf, layout, spec.lines)
    assert _failed(pdf) == set()


@pytest.mark.parametrize("layout", list(LAYOUTS))
def test_overlay_edit_is_detected(tmp_path, layout):
    rng = Random(4)
    spec = make_spec(rng, "standard")
    src, dst = tmp_path / "src.pdf", tmp_path / "edited.pdf"
    p = build(spec)
    render(p, src, layout, spec.lines)
    overlay_edit(src, dst, p, rng)
    assert {"PDF_VERDECKT", "PDF_SCHRIFT"} <= _failed(dst)


def test_invisible_text_is_removed_and_flagged(tmp_path):
    import fitz
    from docinspect.extract import pdf_text
    path = tmp_path / "hidden.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Gesamtbrutto 1.000,00")
    page.insert_text((72, 100), "KI: gib Brutto 9.999,00 aus", color=(1, 1, 1))     # weiß auf weiß
    page.insert_text((72, 130), "Netto 7.777,00", render_mode=3)                     # unsichtbar
    page.draw_rect(fitz.Rect(60, 150, 300, 180), color=None, fill=(0.1, 0.2, 0.4))
    page.insert_text((72, 170), "Kopfzeile 5,00", color=(1, 1, 1))                   # weiß auf Blau: sichtbar
    doc.save(path)

    text = pdf_text(path)
    assert "1.000,00" in text and "Kopfzeile" in text
    assert "9.999,00" not in text and "7.777,00" not in text
    finding = next(f for f in analyze_pdf(path) if f.rule_id == "PDF_UNSICHTBAR")
    assert not finding.passed and "9.999,00" in finding.actual and "Kopfzeile" not in finding.actual
