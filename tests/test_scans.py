"""Pixel-Forensik auf Scans: übermalte Werte sind heller als das Papier."""

from random import Random

import pytest

from docinspect.forensics import analyze_pdf
from docinspect.synth.calc import build, make_spec
from docinspect.synth.render import de_amount, render
from docinspect.synth.scan import changed_value, make_scan


@pytest.fixture
def source(tmp_path):
    rng = Random(1000)
    spec = make_spec(rng, "standard")
    p = build(spec)
    render(p, tmp_path / "src.pdf", "modern", spec.lines)
    return tmp_path, de_amount(p.brutto), changed_value(p.brutto, rng)


def _painted(path) -> bool:
    return not next(f for f in analyze_pdf(path) if f.rule_id == "SCAN_UEBERMALT").passed


def test_genuine_scan_is_not_flagged(source):
    tmp, old, new = source
    make_scan(tmp / "src.pdf", tmp / "scan.pdf", Random(1))
    assert not _painted(tmp / "scan.pdf")


def test_value_painted_white_is_flagged(source):
    tmp, old, new = source
    make_scan(tmp / "src.pdf", tmp / "scan.pdf", Random(1), edit="paste", old=old, new=new)
    assert _painted(tmp / "scan.pdf")


def test_digital_pdf_is_not_analysed_as_scan(source):
    tmp, *_ = source
    assert not _painted(tmp / "src.pdf")
