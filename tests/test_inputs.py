"""Randfälle bei der Eingabe: nie ein Absturz, immer eine verständliche Meldung — und kein
Cloud-Aufruf für Dokumente, die gar keine Gehaltsabrechnung sind."""

from random import Random

import pymupdf
import pytest

from docinspect import engine
from docinspect.extract import ExtractionError, extract_raw, looks_like_payslip, pdf_text
from docinspect.synth.calc import build, make_spec
from docinspect.synth.render import render


@pytest.fixture
def payslip_pdf(tmp_path):
    spec = make_spec(Random(11), "standard")
    path = tmp_path / "a.pdf"
    render(build(spec), path, "modern", spec.lines)
    return path


@pytest.fixture
def no_cloud(monkeypatch):
    """Jeder Codex-Aufruf in diesen Tests wäre ein Fehler."""

    def fail(*args, **kwargs):
        raise AssertionError("Codex darf hier nicht aufgerufen werden")

    monkeypatch.setattr("docinspect.extract.client.run_codex", fail)
    monkeypatch.setattr("docinspect.employer.run_codex", fail)


def test_encrypted_pdf_gives_clear_message(tmp_path, payslip_pdf, no_cloud):
    enc = tmp_path / "enc.pdf"
    pymupdf.open(payslip_pdf).save(enc, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    with pytest.raises(ExtractionError, match="passwortgeschützt"):
        pdf_text(enc)
    _, report = engine.inspect_pdf(enc, ["Erika Mustermann"], web=False)
    assert report.verdict == "YELLOW"
    assert any(f.rule_id == "PDF_ZUGRIFF" for f in report.failed)


def test_broken_pdf_gives_clear_message(tmp_path, payslip_pdf, no_cloud):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(payslip_pdf.read_bytes()[:3000])
    _, report = engine.inspect_pdf(broken, ["Erika Mustermann"], web=False)
    assert report.verdict == "YELLOW"


def test_non_payslip_is_not_sent_to_the_cloud(tmp_path, no_cloud):
    letter = tmp_path / "letter.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Sehr geehrte Damen und Herren, anbei meine Unterlagen.")
    doc.save(letter)
    with pytest.raises(ExtractionError, match="keine erkennbare Gehaltsabrechnung"):
        extract_raw(letter, ["Erika Mustermann"])


def test_multi_page_payslip_text_includes_all_pages(tmp_path, payslip_pdf):
    two = tmp_path / "two.pdf"
    doc = pymupdf.open(payslip_pdf)
    doc.new_page().insert_text((72, 72), "Anlage: Erläuterungen zur Abrechnung")
    doc.save(two)
    text = pdf_text(two)
    assert "Gesamtbrutto" in text and "Anlage" in text


def test_rotated_scan_auto_orients_for_ocr(tmp_path, payslip_pdf):
    """Gedrehte Bild-PDFs (z. B. 90°-Export aus HR-Portalen) werden vor OCR automatisch aufrecht gedreht."""
    src = pymupdf.open(payslip_pdf)
    pix = src[0].get_pixmap(dpi=200, alpha=False)
    scan_path = tmp_path / "rotated_scan.pdf"
    out = pymupdf.open()
    page = out.new_page(width=src[0].rect.width, height=src[0].rect.height)
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    page.set_rotation(90)
    out.save(scan_path)

    text = pdf_text(scan_path)
    assert looks_like_payslip(text)
    # Wortreihenfolge muss links→rechts und oben→unten sein (nicht rückwärts durch page.rotation)
    assert "Gesamtbrutto" in text
    assert text.index("Entgeltabrechnung") < text.index("Auszahlungsbetrag")
