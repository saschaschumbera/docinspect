"""Formale PDF-Prüfungen: Spuren nachträglicher Bearbeitung — ohne KI, direkt aus Struktur und Pixeln.

Jede Prüfung ist eine Funktion `Check = (DocumentView) -> Finding`. Eine neue Prüfung ist ein
neues Modul plus ein Eintrag in CHECKS; die Seiten werden trotzdem nur einmal analysiert.
"""

from pathlib import Path

import pymupdf

from ..models import Finding
from .fonts import amount_fonts, duplicate_fonts
from .geometry import amount_geometry
from .hidden_text import covered_text, invisible_text
from .provenance import authoring_tool
from .scan_pixels import painted_over
from .structure import appended_content, incremental_updates
from .text_layer import is_scan, lines_from_words, page_visible_text
from .view import Check, DocumentView

CHECKS: list[Check] = [
    covered_text,
    invisible_text,
    amount_fonts,
    amount_geometry,
    duplicate_fonts,
    appended_content,
    painted_over,
    authoring_tool,
    incremental_updates,
]

__all__ = ["CHECKS", "Check", "DocumentView", "analyze_pdf", "is_scan", "lines_from_words", "page_visible_text"]


def _access_problem(message: str) -> list[Finding]:
    return [Finding(rule_id="PDF_ZUGRIFF", severity="soft", passed=False, message=message)]


def analyze_pdf(path: str | Path) -> list[Finding]:
    """Alle Forensik-Prüfungen auf einem PDF; beschädigte oder geschützte Dateien ergeben einen Zugriffsbefund."""
    raw = Path(path).read_bytes()
    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception:
        return _access_problem("PDF ist beschädigt oder nicht lesbar — automatische Prüfung nicht möglich")
    with doc:
        if doc.needs_pass:
            return _access_problem("PDF ist passwortgeschützt — ungeschützte Fassung anfordern")
        view = DocumentView(doc, raw)
        return [check(view) for check in CHECKS]
