import shutil
from random import Random

import pymupdf
import pytest

from docinspect.engine import check_extracted
from docinspect.extract import pdf_text
from docinspect.synth.calc import build, make_spec
from docinspect.synth.manipulate import brutto_only
from docinspect.synth.render import de_amount, render


def _raw_from(p):
    """Rohwerte so, wie eine fehlerfreie Extraktion sie liefern würde."""
    amount = lambda x: de_amount(x)  # noqa: E731
    return {
        "employer_name": p.employer_name,
        "employer_address": p.employer_address,
        "betriebsnummer": p.betriebsnummer,
        "employee_name": p.employee_name,
        "birth_date": p.birth_date.strftime("%d.%m.%Y"),
        "sv_nummer": p.sv_nummer,
        "steuer_id": p.steuer_id,
        "steuerklasse": p.steuerklasse,
        "pv_kinder": p.pv_kinder,
        "bundesland": p.bundesland,
        "period_month": p.period_month,
        "period_year": p.period_year,
        "issue_date": p.issue_date.strftime("%d.%m.%Y"),
        "entry_date": p.entry_date.strftime("%d.%m.%Y"),
        "brutto": amount(p.brutto),
        "einmalzahlungen": [],
        "sv_brutto": None,
        "lohnsteuer": amount(p.lohnsteuer),
        "soli": amount(p.soli),
        "kirchensteuer": amount(p.kirchensteuer),
        "kv_an": amount(p.kv_an),
        "pv_an": amount(p.pv_an),
        "rv_an": amount(p.rv_an),
        "av_an": amount(p.av_an),
        "netto": amount(p.netto),
        "netto_posten": [{"bezeichnung": "VWL", "betrag": amount(p.sonstige_abzuege), "art": "abzug"}]
        if p.sonstige_abzuege
        else [],
        "auszahlung": amount(p.auszahlung),
        "ytd_brutto": amount(p.ytd_brutto),
    }


def test_correct_extraction_is_green(tmp_path):
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    _, report = check_extracted(_raw_from(p), pdf)
    assert report.verdict == "GREEN", [f for f in report.failed]


def test_misread_value_never_causes_red(tmp_path):
    """Ein Lesefehler der KI (Wert steht nicht im Dokument) darf nur GELB auslösen."""
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    raw = _raw_from(p) | {"kv_an": "999,99"}  # halluzinierter Wert
    _, report = check_extracted(raw, pdf)
    failed = {f.rule_id: f for f in report.failed}
    assert report.verdict == "YELLOW"
    assert failed["ARITH_NETTO"].severity == "soft" and "nicht belegtem Wert" in failed["ARITH_NETTO"].message
    assert "EXTRAKT_BELEGT" in failed


def _rasterize(src, dst):
    """Digitales PDF → reines Bild-PDF (wie ein Scan)."""
    with pymupdf.open(src) as doc:
        out = pymupdf.open()
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, pixmap=pix)
        out.save(dst)


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract nicht installiert")
def test_scan_is_read_by_ocr_and_never_red(tmp_path):
    spec = make_spec(Random(11), "standard")
    p = brutto_only(spec, Random(1))  # Arithmetik im Dokument selbst falsch
    digital, scan = tmp_path / "digital.pdf", tmp_path / "scan.pdf"
    render(p, digital, "modern")
    _rasterize(digital, scan)

    assert de_amount(p.brutto) in pdf_text(scan)  # OCR liest den Wert
    _, report = check_extracted(_raw_from(p), scan)
    failed = {f.rule_id: f for f in report.failed}
    assert report.verdict == "YELLOW"
    assert failed["ARITH_NETTO"].severity == "soft" and "OCR" in failed["ARITH_NETTO"].message
    assert any(f.rule_id == "PDF_SCAN" for f in report.findings)


def test_unknown_placeholder_from_model_never_causes_red(tmp_path):
    """Gibt das Modell einen Platzhalter zurück, den es nicht gibt, bleibt er wörtlich stehen —
    das darf höchstens GELB auslösen, nie ROT."""
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    _, report = check_extracted(_raw_from(p) | {"steuer_id": "[ID_9]"}, pdf)
    assert report.verdict == "YELLOW"
    assert {f.rule_id: f for f in report.failed}["ID_STEUER"].severity == "soft"


def test_employer_search_skipped_when_it_contains_the_persons_name(monkeypatch, tmp_path):
    from docinspect import engine

    spec = make_spec(Random(11), "standard")
    p = build(spec).model_copy(update={"employer_name": "Erika Mustermann Friseursalon e.K."})
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    monkeypatch.setattr(engine, "extract_from_redacted", lambda redacted: _raw_from(p))
    called = []
    monkeypatch.setattr(engine, "check_employer", lambda *a: called.append(a) or [])
    _, report = engine.inspect_pdf(pdf, ["Erika Mustermann"], web=True)
    assert called == []  # nichts an die Websuche
    assert any(f.rule_id == "AG_EXISTENZ" and "ausgelassen" in f.message for f in report.findings)


def test_codex_runs_isolated(monkeypatch):
    """Ohne diese Schalter erbt Codex MCP-Server/Hooks der Nutzerkonfiguration und kann Dateien lesen."""
    import subprocess

    from docinspect import codex

    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"] = cmd
        raise subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setattr(codex.shutil, "which", lambda name: "codex")
    monkeypatch.setattr(codex.subprocess, "run", fake_run)
    with pytest.raises(codex.CodexError):
        codex.run_codex("x", {"type": "object"})
    cmd = seen["cmd"]
    assert "--ignore-user-config" in cmd and "--ignore-rules" in cmd
    for feature in ("shell_tool", "unified_exec", "browser_use", "computer_use", "apps"):
        assert cmd[cmd.index(feature) - 1] == "--disable"
