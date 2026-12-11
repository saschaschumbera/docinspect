"""Lokale Web-Oberfläche: PDF hochladen → Bericht.

    python -m docinspect serve      # http://127.0.0.1:8317

Läuft bewusst nur auf 127.0.0.1: Abrechnungen sind hochsensibel.
"""

import re
import tempfile
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

from .engine import inspect_pdf

app = FastAPI(title="DocInspect")
INDEX = Path(__file__).with_name("static") / "index.html"
MAX_BYTES = 10 * 1024 * 1024


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX.read_text(encoding="utf-8")


@app.post("/api/check")
def check(
    file: Annotated[UploadFile, File()], name: Annotated[str, Form()], web: Annotated[bool, Form()] = True
) -> dict:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Datei größer als 10 MB")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "Keine PDF-Datei")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "abrechnung.pdf"
        path.write_bytes(data)
        payslip, report = inspect_pdf(path, [name], web=web, as_of=date.today())

    # Angezeigt wird genau der Text, der an das Modell ging — oder nichts, wenn nichts versendet wurde.
    sent = report.sent_to_ai
    return {
        "verdict": report.verdict,
        "findings": [f.model_dump() for f in report.findings],
        "payslip": payslip.model_dump(mode="json") if payslip else None,
        "redacted_text": sent,
        "replaced": len(set(re.findall(r"\[[A-Z]+_\d+\]", sent))) if sent else 0,
    }


def serve(port: int = 8317) -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=port)
