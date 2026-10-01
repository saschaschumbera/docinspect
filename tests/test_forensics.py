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
