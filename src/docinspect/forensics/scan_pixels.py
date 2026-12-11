"""Pixel-Forensik für Scans: Flächen, die heller sind als das Papier (mit Weiß übermalte Werte)."""

import numpy as np
import pymupdf

from ..models import Finding
from .view import DocumentView, PageView

_SCAN_DPI = 200
_TILE = 12


def _gray(page: pymupdf.Page) -> np.ndarray:
    pix = page.get_pixmap(dpi=_SCAN_DPI, colorspace=pymupdf.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).astype(float)


def _bright_tiles(img: np.ndarray, paper: float) -> list[tuple[int, int]]:
    """Kacheln, deren Untergrund deutlich heller ist als der Papierton (ohne 5 % Seitenrand: Scannerdeckel)."""
    h, w = img.shape
    bright = []
    for y in range(int(h * 0.05), int(h * 0.95) - _TILE, _TILE):
        for x in range(int(w * 0.05), int(w * 0.95) - _TILE, _TILE):
            block = img[y : y + _TILE, x : x + _TILE]
            background = block[block > paper - 30]
            if background.size > 0.6 * block.size and np.median(background) > paper + 9:
                bright.append((x, y))
    return bright


def _page_spot(page: PageView) -> str | None:
    img = _gray(page.page)
    paper = float(np.median(img))
    if paper > 248:
        return None  # Papier bereits weiß — übermalte Flächen wären nicht unterscheidbar
    bright = _bright_tiles(img, paper)
    if len(bright) < 3:
        return None
    xs, ys = [b[0] for b in bright], [b[1] for b in bright]
    k = 72 / _SCAN_DPI
    return (
        f"Seite {page.number}: {len(bright)} zu helle Flächen um x={min(xs) * k:.0f}–{(max(xs) + _TILE) * k:.0f} pt, "
        f"y={min(ys) * k:.0f}–{(max(ys) + _TILE) * k:.0f} pt"
    )


def painted_over(view: DocumentView) -> Finding:
    """Ein Scan hat nie reines Weiß, Papier ist leicht grau. Wer einen Wert in einem Bildprogramm mit
    Weiß übermalt, hinterlässt Flächen, die heller sind als das Papier."""
    spots = [spot for page in view.pages if page.is_scan and (spot := _page_spot(page))]
    return Finding(
        rule_id="SCAN_UEBERMALT",
        severity="soft",
        passed=not spots,
        message="Keine Flächen im Scan, die heller sind als das Papier (übermalte Werte)",
        actual="; ".join(spots) if spots else None,
    )
