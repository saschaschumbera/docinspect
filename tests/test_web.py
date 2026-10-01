from random import Random

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from docinspect import web  # noqa: E402
from docinspect.engine import check  # noqa: E402
from docinspect.synth.calc import build, make_spec  # noqa: E402
from docinspect.synth.render import render  # noqa: E402


@pytest.fixture
def pdf(tmp_path):
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    path = tmp_path / "a.pdf"
    render(p, path, "modern", spec.lines)
    return p, path


def test_report_and_redacted_text(monkeypatch, pdf):
    payslip, path = pdf
    monkeypatch.setattr(web, "inspect_pdf", lambda p, names, web: (payslip, check(payslip, p)))
    client = TestClient(web.app)
    res = client.post("/api/check", files={"file": ("a.pdf", path.read_bytes(), "application/pdf")},
                      data={"name": payslip.employee_name, "web": "false"})
    assert res.status_code == 200
    body = res.json()
    assert body["verdict"] == "GREEN"
    assert body["replaced"] > 0
    for part in payslip.employee_name.split():
        assert part not in body["redacted_text"]  # angezeigt wird genau das, was die KI sieht


def test_rejects_non_pdf():
    client = TestClient(web.app)
    res = client.post("/api/check", files={"file": ("a.txt", b"hallo", "text/plain")}, data={"name": "X Y"})
    assert res.status_code == 415
