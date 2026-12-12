from random import Random

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from docinspect import web  # noqa: E402
from docinspect.synth.calc import build, make_spec  # noqa: E402
from docinspect.synth.render import render  # noqa: E402


@pytest.fixture
def pdf(tmp_path):
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    path = tmp_path / "a.pdf"
    render(p, path, "modern", spec.lines)
    return p, path


def test_shows_exactly_what_was_sent(monkeypatch, pdf):
    payslip, path = pdf
    sent = []
    monkeypatch.setattr("docinspect.engine.extract_from_redacted", lambda redacted: sent.append(redacted.text) or {})
    client = TestClient(web.app)
    res = client.post(
        "/api/check",
        files={"file": ("a.pdf", path.read_bytes(), "application/pdf")},
        data={"name": payslip.employee_name, "web": "false"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["redacted_text"] == sent[0]  # angezeigt wird genau das, was die KI bekam
    assert body["replaced"] > 0
    for part in payslip.employee_name.split():
        assert part not in body["redacted_text"]


def test_shows_nothing_when_nothing_was_sent(monkeypatch, tmp_path):
    import pymupdf

    letter = tmp_path / "letter.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Sehr geehrte Damen und Herren")
    doc.save(letter)
    res = TestClient(web.app).post(
        "/api/check",
        files={"file": ("l.pdf", letter.read_bytes(), "application/pdf")},
        data={"name": "Erika Mustermann", "web": "false"},
    )
    assert res.json()["redacted_text"] is None


def test_rejects_non_pdf():
    client = TestClient(web.app)
    res = client.post("/api/check", files={"file": ("a.txt", b"hallo", "text/plain")}, data={"name": "X Y"})
    assert res.status_code == 415


def test_preview_returns_image_and_dimensions(pdf):
    _, path = pdf
    client = TestClient(web.app)
    res = client.post("/api/preview", files={"file": ("a.pdf", path.read_bytes(), "application/pdf")})
    assert res.status_code == 200
    body = res.json()
    assert body["page_image"].startswith("data:image/png;base64,")
    assert body["page_count"] == 1
    assert body["width_pt"] > 0
    assert body["height_pt"] > 0


def test_check_stream_emits_stages_and_result(monkeypatch, pdf):
    payslip, path = pdf
    monkeypatch.setattr("docinspect.engine.extract_from_redacted", lambda redacted: {})
    client = TestClient(web.app)
    res = client.post(
        "/api/check-stream",
        files={"file": ("a.pdf", path.read_bytes(), "application/pdf")},
        data={"name": payslip.employee_name, "web": "false"},
    )
    assert res.status_code == 200
    assert "event: visual" in res.text
    assert "event: stage" in res.text
    assert "event: result" in res.text


def test_static_assets_served():
    client = TestClient(web.app)
    assert client.get("/").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/webgl-stage.js").status_code == 200
    assert client.get("/static/app.js").status_code == 200
