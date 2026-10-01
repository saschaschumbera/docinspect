"""Formale PDF-Prüfungen: Spuren nachträglicher Bearbeitung.

Erkennt den typischen Fälscher-Workflow "Wert mit weißem Kasten überdecken,
neuen Wert darüberschreiben" — ohne KI, direkt aus der PDF-Struktur.
Gilt nur für digital erzeugte PDFs; Scans haben keine Text-/Fontstruktur.
"""

import re
from collections import Counter
from pathlib import Path

import fitz

from .models import Finding

_AMOUNT_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*,\d{2}$")
_WHITE = 0.95


def _family(font: str) -> str:
    """'ABCDEF+ArialMT' / 'Arial-BoldMT' → 'arial'."""
    name = font.split("+", 1)[-1]
    name = re.split(r"[-,]", name)[0]
    return re.sub(r"(PSMT|MT|PS)$", "", name).lower()


def _span_text(span: dict) -> str:
    return "".join(chr(c[0]) for c in span["chars"]).strip()


def _overlap_ratio(a: fitz.Rect, b: fitz.Rect) -> float:
    inter = a & b
    if inter.is_empty or a.is_empty:
        return 0.0
    return inter.get_area() / a.get_area()


def covered_text(doc: fitz.Document) -> Finding:
    hidden = []
    for page in doc:
        fills = [
            d for d in page.get_drawings()
            if d.get("fill") and all(c >= _WHITE for c in d["fill"][:3]) and "f" in (d.get("type") or "")
        ]
        if not fills:
            continue
        for span in page.get_texttrace():
            text = _span_text(span)
            if not text:
                continue
            rect = fitz.Rect(span["bbox"])
            for d in fills:
                if d["seqno"] > span["seqno"] and _overlap_ratio(rect, d["rect"]) > 0.5:
                    hidden.append(text)
                    break
    return Finding(
        rule_id="PDF_VERDECKT", severity="hard", passed=not hidden,
        message="Kein Text wird von nachträglich gezeichneten weißen Flächen verdeckt",
        actual=", ".join(hidden) if hidden else None,
    )


def amount_fonts(doc: fitz.Document) -> Finding:
    spans = []
    for page in doc:
        for span in page.get_texttrace():
            text = _span_text(span)
            if _AMOUNT_RE.match(text):
                spans.append((text, _family(span["font"])))
    if len(spans) < 3:
        return Finding(rule_id="PDF_SCHRIFT", severity="info", passed=True,
                       message="Zu wenige Beträge als Text gefunden (Scan?), Schriftprüfung entfällt")
    main, _ = Counter(f for _, f in spans).most_common(1)[0]
    odd = [f"{text} ({font})" for text, font in spans if font != main]
    return Finding(
        rule_id="PDF_SCHRIFT", severity="hard", passed=not odd,
        message="Alle Beträge sind in derselben Schriftart gesetzt",
        expected=main, actual=", ".join(odd) if odd else None,
    )


def incremental_updates(raw: bytes) -> Finding:
    count = raw.count(b"%%EOF")
    return Finding(
        rule_id="PDF_NACHTRAG", severity="soft", passed=count <= 1,
        message="PDF wurde nicht nachträglich inkrementell gespeichert (legitim z. B. bei Signaturen)",
        expected="1 Speicherstand", actual=f"{count} Speicherstände",
    )


def analyze_pdf(path: str | Path) -> list[Finding]:
    raw = Path(path).read_bytes()
    with fitz.open(stream=raw, filetype="pdf") as doc:
        return [covered_text(doc), amount_fonts(doc), incremental_updates(raw)]
