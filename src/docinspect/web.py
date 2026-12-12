"""Lokale Web-Oberfläche: PDF hochladen → forensischer Prüfbericht & 3D-Röntgenansicht.

    python -m docinspect serve      # http://127.0.0.1:8317

Läuft bewusst nur auf 127.0.0.1: Abrechnungen sind hochsensibel.
"""

from __future__ import annotations

import base64
import json
import queue
import re
import statistics
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import pymupdf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .engine import inspect_pdf
from .extract import ExtractionError, detect_scan_rotation, injection_finding, pdf_text, redact_for_ai
from .forensics import DocumentView, analyze_pdf
from .forensics.fonts import font_family
from .forensics.geometry import _amounts_with_geometry, _columns
from .forensics.text_layer import AMOUNT_RE, _is_white, overlap_ratio
from .models import Payslip, Report
from .rules import check_fields
from .verdict import make_report

app = FastAPI(title="DocInspect")
STATIC_DIR = Path(__file__).with_name("static")
INDEX = STATIC_DIR / "index.html"
MAX_BYTES = 10 * 1024 * 1024

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_SYNTH_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"
_CURATED_SAMPLES: list[dict[str, str]] = [
    {
        "id": "000_genuine",
        "title": "Unauffällige Abrechnung",
        "tag": "GRÜN",
        "summary": "Reguläre Gehaltsabrechnung — alle Rechen- und Forensikprüfungen bestanden.",
    },
    {
        "id": "030_overlay_edit",
        "title": "Überklebte Beträge",
        "tag": "ROT",
        "summary": "Brutto & Netto weiß überdeckt und in fremder Schrift überschrieben (3D-Röntgen).",
    },
    {
        "id": "065_careful_edit",
        "title": "Sorgfältig bearbeitet",
        "tag": "GELB",
        "summary": "Rechnerisch stimmig, gleiche Schrift — verrät sich über Dateistruktur & Doppelschrift.",
    },
    {
        "id": "075_office_fake",
        "title": "In Word nachgebaut",
        "tag": "GELB",
        "summary": "Komplett neu erstellt mit korrekten Werten — verrät sich über PDF-Herkunft.",
    },
]


def _norm_rect(rect: tuple[float, float, float, float], w: float, h: float) -> list[float]:
    if w <= 0 or h <= 0:
        return [0.0, 0.0, 0.0, 0.0]
    x0, y0, x1, y1 = rect
    return [
        round(max(0.0, min(1.0, x0 / w)), 5),
        round(max(0.0, min(1.0, y0 / h)), 5),
        round(max(0.0, min(1.0, x1 / w)), 5),
        round(max(0.0, min(1.0, y1 / h)), 5),
    ]


def _extract_visual_forensics(data: bytes) -> dict[str, Any]:
    """Rendert Seite 1 als hochauflösendes PNG und liefert normierte Forensik-Koordinaten für die 3D-Ansicht."""
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        return {"error": "PDF nicht lesbar", "page_image": None}

    with doc:
        if doc.needs_pass or doc.page_count == 0:
            return {"error": "PDF geschützt oder leer", "page_image": None, "protected": doc.needs_pass}

        view = DocumentView(doc, data)
        pv = view.pages[0]
        page = pv.page
        if pv.is_scan and page.rotation != 0:
            detect_scan_rotation(page)
        w = float(page.rect.width)
        h = float(page.rect.height)

        pix = page.get_pixmap(dpi=180, alpha=False)
        img_b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")

        covered_spans = [s for s in pv.spans if s.covered]
        invisible_spans = [s for s in pv.spans if not pv.is_scan and s.invisible]

        fills = [d for d in page.get_drawings() if d.get("fill") and "f" in (d.get("type") or "")]
        white_fills = [d for d in fills if _is_white(d["fill"])]

        white_covers: list[dict[str, Any]] = []
        seen_rects: set[tuple[int, int, int, int]] = set()
        for d in white_fills:
            rect = d["rect"]
            if any(
                d["seqno"] > s.raw["seqno"] and overlap_ratio(pymupdf.Rect(s.raw["bbox"]), rect) > 0.5
                for s in covered_spans
            ):
                key = (round(rect.x0), round(rect.y0), round(rect.x1), round(rect.y1))
                if key not in seen_rects:
                    seen_rects.add(key)
                    white_covers.append({"bbox": _norm_rect((rect.x0, rect.y0, rect.x1, rect.y1), w, h)})

        amount_spans = [s for s in pv.spans if AMOUNT_RE.match(s.text) and not s.covered and not s.invisible]
        font_outliers: list[dict[str, Any]] = []
        main_font: str | None = None
        if len(amount_spans) >= 3:
            fonts = [(s, font_family(s.raw["font"])) for s in amount_spans]
            main_font, _ = Counter(f for _, f in fonts).most_common(1)[0]
            for s, fam in fonts:
                if fam != main_font:
                    font_outliers.append(
                        {
                            "text": s.text,
                            "font": fam,
                            "main_font": main_font,
                            "size": round(float(s.raw["size"]), 1),
                            "bbox": _norm_rect(tuple(s.raw["bbox"]), w, h),
                        }
                    )

        geometry_outliers: list[dict[str, Any]] = []
        geom_amounts = _amounts_with_geometry(pv)
        span_by_key = {
            (s.text, round(float(s.raw["bbox"][0]), 1), round(float(s.raw["size"]), 1)): s for s in amount_spans
        }
        for col in (c for c in _columns(geom_amounts) if len(c) >= 3):
            med_right = statistics.median(a["right"] for a in col)
            med_size = statistics.median(a["size"] for a in col)
            for a in col:
                issue: str | None = None
                if abs(a["size"] - med_size) > 0.2:
                    issue = f"Schriftgröße {a['size']:.1f} pt statt {med_size:.1f} pt"
                elif abs(a["right"] - med_right) > 0.3:
                    issue = f"Rechte Kante {a['right'] - med_right:+.1f} pt versetzt"
                if issue:
                    sp = span_by_key.get((a["text"], round(float(a["x0"]), 1), round(float(a["size"]), 1)))
                    if sp is not None:
                        geometry_outliers.append(
                            {
                                "text": a["text"],
                                "issue": issue,
                                "bbox": _norm_rect(tuple(sp.raw["bbox"]), w, h),
                            }
                        )

        meta = doc.metadata or {}
        producer = (meta.get("producer") or meta.get("creator") or "").strip()

        return {
            "page_image": f"data:image/png;base64,{img_b64}",
            "page_count": doc.page_count,
            "width_pt": round(w, 1),
            "height_pt": round(h, 1),
            "aspect": round(w / h, 4) if h else 0.707,
            "is_scan": pv.is_scan,
            "producer": producer or "Unbekannt",
            "content_streams": len(page.get_contents()),
            "main_font": main_font,
            "covered": [
                {
                    "text": s.text,
                    "font": font_family(s.raw["font"]),
                    "size": round(float(s.raw["size"]), 1),
                    "bbox": _norm_rect(tuple(s.raw["bbox"]), w, h),
                }
                for s in covered_spans
            ],
            "white_covers": white_covers,
            "invisible": [
                {
                    "text": s.text[:120],
                    "bbox": _norm_rect(tuple(s.raw["bbox"]), w, h),
                }
                for s in invisible_spans
            ],
            "font_outliers": font_outliers,
            "geometry_outliers": geometry_outliers,
            "amounts": [
                {
                    "text": s.text,
                    "bbox": _norm_rect(tuple(s.raw["bbox"]), w, h),
                }
                for s in amount_spans
            ],
        }


def _build_payload(
    payslip: Payslip | None,
    report: Report,
    visual: dict[str, Any] | None = None,
    *,
    mode: str = "live",
) -> dict[str, Any]:
    sent = report.sent_to_ai
    payload: dict[str, Any] = {
        "verdict": report.verdict,
        "findings": [f.model_dump() for f in report.findings],
        "payslip": payslip.model_dump(mode="json") if payslip else None,
        "redacted_text": sent,
        "replaced": len(set(re.findall(r"\[[A-Z]+_\d+\]", sent))) if sent else 0,
        "mode": mode,
    }
    if visual is not None:
        payload["visual"] = visual
    return payload


def _read_pdf_upload(file: UploadFile) -> bytes:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Datei größer als 10 MB")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "Keine PDF-Datei")
    return data


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sample_paths(sample_id: str) -> tuple[Path, Path]:
    allowed = {s["id"] for s in _CURATED_SAMPLES}
    if sample_id not in allowed:
        raise HTTPException(404, "Muster nicht gefunden")
    pdf_path = _SYNTH_DIR / f"{sample_id}.pdf"
    meta_path = _SYNTH_DIR / f"{sample_id}.json"
    if not pdf_path.exists() or not meta_path.exists():
        raise HTTPException(404, "Musterdaten sind lokal nicht vorhanden")
    return pdf_path, meta_path


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX.read_text(encoding="utf-8")


@app.get("/api/samples")
def list_samples() -> list[dict[str, Any]]:
    """Liefert kuratierte synthetische Musterfälle, falls data/synthetic lokal vorhanden ist."""
    out: list[dict[str, Any]] = []
    for item in _CURATED_SAMPLES:
        pdf_path = _SYNTH_DIR / f"{item['id']}.pdf"
        meta_path = _SYNTH_DIR / f"{item['id']}.json"
        if pdf_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            visible = meta.get("visible", {})
            out.append(
                {
                    **item,
                    "filename": pdf_path.name,
                    "employee_name": visible.get("employee_name", ""),
                    "employer_name": visible.get("employer_name", ""),
                }
            )
    return out


@app.get("/api/samples/{sample_id}/pdf")
def get_sample_pdf(sample_id: str) -> FileResponse:
    pdf_path, _ = _sample_paths(sample_id)
    return FileResponse(pdf_path, media_type="application/pdf", filename=pdf_path.name)


@app.post("/api/preview")
def preview(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    data = _read_pdf_upload(file)
    return _extract_visual_forensics(data)


@app.post("/api/check")
def check(
    file: Annotated[UploadFile, File()], name: Annotated[str, Form()], web: Annotated[bool, Form()] = True
) -> dict[str, Any]:
    data = _read_pdf_upload(file)
    visual = _extract_visual_forensics(data)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "abrechnung.pdf"
        path.write_bytes(data)
        payslip, report = inspect_pdf(path, [name], web=web, as_of=date.today())

    return _build_payload(payslip, report, visual=visual, mode="live")


@app.post("/api/check-stream")
def check_stream(
    file: Annotated[UploadFile, File()], name: Annotated[str, Form()], web: Annotated[bool, Form()] = True
) -> StreamingResponse:
    data = _read_pdf_upload(file)

    def stream() -> Iterator[str]:
        events: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()

        def worker() -> None:
            try:
                visual = _extract_visual_forensics(data)
                events.put(("visual", visual))

                def on_stage(stage: str, payload: dict[str, Any]) -> None:
                    events.put(("stage", {"stage": stage, **payload}))

                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / "abrechnung.pdf"
                    path.write_bytes(data)
                    payslip, report = inspect_pdf(
                        path,
                        [name],
                        web=web,
                        as_of=date.today(),
                        on_stage=on_stage,
                    )
                events.put(("result", _build_payload(payslip, report, visual=visual, mode="live")))
            except Exception as exc:  # pragma: no cover - Schutz für Streaming-Antwort
                events.put(("error", {"detail": str(exc)}))
            finally:
                events.put(None)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        while True:
            item = events.get()
            if item is None:
                break
            ev, payload = item
            yield _sse(ev, payload)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/demo-stream/{sample_id}")
def demo_stream(sample_id: str) -> StreamingResponse:
    """Führt echte Pseudonymisierung, echte PDF-Forensik und echtes Regelwerk auf einem synthetischen
    Musterfall aus — ohne externe KI-Wartezeit (für lokale Demos & Videoaufnahmen)."""
    pdf_path, meta_path = _sample_paths(sample_id)
    data = pdf_path.read_bytes()
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    payslip = Payslip.model_validate(meta["visible"])
    as_of = payslip.issue_date or date(payslip.period_year, payslip.period_month, 28)

    def stream() -> Iterator[str]:
        visual = _extract_visual_forensics(data)
        yield _sse("visual", visual)
        yield _sse("stage", {"stage": "read_pdf"})
        time.sleep(0.45)

        text = pdf_text(pdf_path)
        yield _sse("stage", {"stage": "pseudonymize"})
        time.sleep(0.45)

        sent_text: str | None = None
        replaced = 0
        try:
            redacted = redact_for_ai(text, [payslip.employee_name])
            sent_text = redacted.text
            replaced = len(redacted.mapping)
        except ExtractionError:
            pass

        yield _sse("stage", {"stage": "extract", "replaced": replaced, "demo": True})
        time.sleep(0.65)

        yield _sse("stage", {"stage": "rules"})
        findings = check_fields(payslip, as_of=as_of) + analyze_pdf(pdf_path) + [injection_finding(text)]
        report = make_report(findings, sent_to_ai=sent_text)
        time.sleep(0.45)

        yield _sse("result", _build_payload(payslip, report, visual=visual, mode="demo"))

    return StreamingResponse(stream(), media_type="text/event-stream")


def serve(port: int = 8317) -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=port)
