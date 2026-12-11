"""Einmalige Analyse eines PDFs: Jede Seite wird nur einmal zerlegt, alle Prüfungen lesen das Ergebnis."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

import pymupdf

from ..models import Finding
from .text_layer import Span, is_scan, page_spans, page_visible_text


@dataclass
class PageView:
    """Eine Seite samt Textstücken, sichtbarem Text und Scan-Erkennung — jeweils erst bei Bedarf berechnet."""

    page: pymupdf.Page
    number: int  # ab 1

    @cached_property
    def spans(self) -> list[Span]:
        return page_spans(self.page)

    @cached_property
    def visible_text(self) -> str:
        return page_visible_text(self.page, self.spans)

    @cached_property
    def is_scan(self) -> bool:
        return is_scan(self.page, self.visible_text)


class DocumentView:
    """Das geöffnete Dokument mit den Rohbytes (für Strukturprüfungen) und einer PageView je Seite."""

    def __init__(self, doc: pymupdf.Document, raw: bytes = b"") -> None:
        self.doc = doc
        self.raw = raw
        self.pages = [PageView(doc.load_page(i), i + 1) for i in range(doc.page_count)]


Check = Callable[[DocumentView], Finding]
"""Schnittstelle jeder Forensik-Prüfung: bekommt das analysierte Dokument, liefert genau einen Befund."""
