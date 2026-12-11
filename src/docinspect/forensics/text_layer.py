"""Textebene einer PDF-Seite: Textstücke mit Sichtbarkeit, sichtbarer Text und Scan-Erkennung."""

import re
from dataclasses import dataclass

import pymupdf

AMOUNT_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*,\d{2}$")
_HAS_AMOUNT = re.compile(r"\d,\d{2}\b|\d{4,}")
_WHITE = 0.95
_MIN_CONTRAST = 0.15  # Helligkeitsabstand Text ↔ Hintergrund, darunter für Menschen praktisch unsichtbar


@dataclass(frozen=True)
class Span:
    """Ein Textstück der Seite (PyMuPDF-Texttrace) mit zwei Markierungen:
    covered   — später von einer weißen Fläche überdeckt (Wert "überklebt")
    invisible — für Menschen unsichtbar: Darstellungsmodus 3, transparent, winzig oder kaum Kontrast
                zum Hintergrund (oberste Fläche darunter, sonst weißes Papier). Versteckter Text könnte
                Anweisungen an die KI oder erfundene Werte enthalten, die sonst die Belegprüfung bestünden."""

    raw: dict
    covered: bool
    invisible: bool

    @property
    def text(self) -> str:
        return span_text(self.raw)


def span_text(span: dict) -> str:
    return "".join(chr(c[0]) for c in span["chars"]).strip()


def overlap_ratio(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    inter = a & b
    if inter.is_empty or a.is_empty:
        return 0.0
    return inter.get_area() / a.get_area()


def luminance(color) -> float:
    """Helligkeit 0 (schwarz) … 1 (weiß) aus Grau, RGB oder CMYK."""
    if not color:
        return 0.0
    if len(color) == 1:
        return float(color[0])
    if len(color) == 4:  # CMYK → RGB (PyMuPDF liefert meist schon RGB)
        c, m, y, k = color
        color = ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    r, g, b = color[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _is_white(color) -> bool:
    return bool(color) and luminance(color) >= _WHITE


def is_scan(page: pymupdf.Page, text: str) -> bool:
    """Bild-PDF: kaum Beträge in der sichtbaren Textebene, aber ein Bild auf der Seite."""
    return len(_HAS_AMOUNT.findall(text)) < 5 and bool(page.get_images())


def page_spans(page: pymupdf.Page) -> list[Span]:
    """Alle nicht leeren Textstücke der Seite, markiert als überdeckt und/oder unsichtbar."""
    fills = [d for d in page.get_drawings() if d.get("fill") and "f" in (d.get("type") or "")]
    white_fills = [d for d in fills if _is_white(d["fill"])]
    out = []
    for span in page.get_texttrace():
        if not span_text(span):
            continue
        rect = pymupdf.Rect(span["bbox"])
        covered = any(d["seqno"] > span["seqno"] and overlap_ratio(rect, d["rect"]) > 0.5 for d in white_fills)
        below = [d for d in fills if d["seqno"] < span["seqno"] and overlap_ratio(rect, d["rect"]) > 0.5]
        background = luminance(max(below, key=lambda d: d["seqno"])["fill"]) if below else 1.0
        invisible = (
            span["type"] == 3
            or span.get("opacity", 1) < 0.05
            or span["size"] < 1
            or abs(luminance(span["color"]) - background) < _MIN_CONTRAST
        )
        out.append(Span(span, covered, invisible))
    return out


def lines_from_words(words: list[tuple]) -> str:
    """Wörter (x0, y0, x1, y1, text, …) nach Lage zu Zeilen ordnen statt nach Textblock:
    Ein nachträglich eingefügter Wert steht in einem eigenen Block, gehört optisch aber
    in die Zeile daneben."""
    items = sorted(((w[1] + w[3]) / 2, w[0], w[4]) for w in words)
    lines: list[list[tuple[float, float, str]]] = []
    for w in items:
        if lines and abs(w[0] - lines[-1][0][0]) <= 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return "\n".join(" ".join(t for _, _, t in sorted(line, key=lambda w: w[1])) for line in lines)


def page_visible_text(page: pymupdf.Page, spans: list[Span] | None = None) -> str:
    """Text, wie ihn ein Mensch sieht.

    Nutzt MuPDFs Worterkennung (setzt Leerzeichen auch bei einzeln positionierten
    Wörtern, z. B. DATEV) und entfernt Wörter, die zu einem weiß überdeckten oder
    unsichtbaren Span gehören. Der darübergeschriebene neue Wert bleibt erhalten,
    weil er nicht Teil des verdeckten Textes ist.
    """
    spans = page_spans(page) if spans is None else spans
    hidden = [(pymupdf.Rect(s.raw["bbox"]), s.text) for s in spans if s.covered or s.invisible]
    words = [
        w
        for w in page.get_text("words")
        if not any(w[4] in text and overlap_ratio(pymupdf.Rect(w[:4]), r) > 0.5 for r, text in hidden)
    ]
    return lines_from_words(words)
