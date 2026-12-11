"""Simulierte Scans echter und per Bildbearbeitung gefälschter Abrechnungen (Testmaterial Pixel-Forensik).

Scan: Papierton, leichte Unschärfe, Sensorrauschen, JPEG. Fälschungen bearbeiten das fertige
Scan-Bild, wie es ein Fälscher in Paint/Photoshop tut, und speichern es erneut als JPEG:
- paste: Wert weiß übermalt, neue Ziffern sauber (rauschfrei) darübergeschrieben
- paste_paper: wie paste, aber mit der per Pipette aufgenommenen Papierfarbe übermalt
- clone: eine Ziffer durch dieselbe Ziffer von anderer Stelle des Scans ersetzt (Copy & Paste)
"""

import io
from pathlib import Path
from random import Random

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from .render import _FONT_CANDIDATES, LAYOUTS, de_amount

DPI = 200
SCALE = DPI / 72


def _render_gray(pdf: Path) -> np.ndarray:
    with pymupdf.open(pdf) as doc:
        pix = doc[0].get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).astype(float)


def _scanner(img: np.ndarray, rng: Random) -> np.ndarray:
    paper = rng.uniform(232, 246)
    img = img * (paper / 255)  # Papierton statt reinem Weiß
    img = gaussian_filter(img, rng.uniform(0.5, 0.8))  # Optik
    noise = np.random.default_rng(rng.randint(0, 2**31)).normal(0, rng.uniform(3.5, 6.0), img.shape)
    return np.clip(img + noise, 0, 255)


def _jpeg(img: np.ndarray, quality: int) -> np.ndarray:
    buf = io.BytesIO()
    Image.fromarray(img.astype(np.uint8)).save(buf, "JPEG", quality=quality)
    return np.asarray(Image.open(io.BytesIO(buf.getvalue())), dtype=float)


def _to_pdf(img: np.ndarray, size: pymupdf.Rect, out: Path, quality: int) -> None:
    buf = io.BytesIO()
    Image.fromarray(img.astype(np.uint8)).save(buf, "JPEG", quality=quality)
    doc = pymupdf.open()
    page = doc.new_page(width=size.width, height=size.height)
    page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(out)


def _chars(pdf: Path) -> list[tuple[str, pymupdf.Rect, str]]:
    """(Zeichen, Pixel-Rechteck, Text des Spans) aller Zeichen der ersten Seite."""
    out = []
    with pymupdf.open(pdf) as doc:
        for span in doc[0].get_texttrace():
            text = "".join(chr(c[0]) for c in span["chars"]).strip()
            for c in span["chars"]:
                out.append((chr(c[0]), pymupdf.Rect(c[3]) * SCALE, text))
    return out


def make_scan(
    src_pdf: Path,
    dst_pdf: Path,
    rng: Random,
    edit: str | None = None,
    layout: str = "modern",
    old: str | None = None,
    new: str | None = None,
) -> None:
    with pymupdf.open(src_pdf) as doc:
        size = doc[0].rect
    img = _jpeg(_scanner(_render_gray(src_pdf), rng), quality=rng.randint(78, 88))

    if edit in ("paste", "paste_paper"):
        assert old is not None and new is not None
        font_path = next(p for p in _FONT_CANDIDATES[LAYOUTS[layout]] if Path(p).exists())
        with pymupdf.open(src_pdf) as doc:
            spans = [s for s in doc[0].get_texttrace() if "".join(chr(c[0]) for c in s["chars"]).strip() == old]
        pil = Image.fromarray(img.astype(np.uint8))
        draw = ImageDraw.Draw(pil)
        for s in spans:
            r = pymupdf.Rect(s["bbox"]) * SCALE
            font = ImageFont.truetype(font_path, round(s["size"] * SCALE))
            # paste: mit Weiß übermalt; paste_paper: Papierfarbe per Pipette aufgenommen (geschickter)
            fill = 255 if edit == "paste" else int(np.median(img))
            draw.rectangle([r.x0 - 3, r.y0 - 2, r.x1 + 2, r.y1 + 2], fill=fill)
            width = draw.textlength(new, font=font)
            baseline = s["chars"][0][2][1] * SCALE
            draw.text((r.x1 - width, baseline), new, font=font, fill=0, anchor="ls")  # sauber neu
        img = np.asarray(pil, dtype=float)

    elif edit == "clone":
        assert old is not None and new is not None
        chars = _chars(src_pdf)
        target_span = [(ch, r) for ch, r, text in chars if text == old]
        digit_pos = next(i for i, (ch, _) in enumerate(target_span) if ch.isdigit())
        ch_old, r_dst = target_span[digit_pos]
        wanted = new[digit_pos]
        r_src = next(r for ch, r, text in chars if ch == wanted and text != old)
        src = img[int(r_src.y0) : int(r_src.y1), int(r_src.x0) : int(r_src.x1)]
        y0, x0 = int(r_dst.y1) - src.shape[0], int(r_dst.x1) - src.shape[1]
        img = img.copy()
        img[y0 : y0 + src.shape[0], x0 : x0 + src.shape[1]] = src  # Copy & Paste

    _to_pdf(img, size, dst_pdf, quality=rng.randint(80, 90))


def changed_value(value, rng: Random) -> str:
    """Neuer, plausibel höherer Wert mit gleicher Stellenzahl (für clone: erste Ziffer erhöht)."""
    text = de_amount(value)
    first = next(i for i, ch in enumerate(text) if ch.isdigit())
    bumped = str(min(9, int(text[first]) + rng.randint(1, 3)))
    return text[:first] + bumped + text[first + 1 :]
