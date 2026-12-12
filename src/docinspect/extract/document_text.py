"""Dokumenttext für die KI: sichtbarer Text bzw. OCR bei Scans, Abrechnungs- und Injection-Erkennung."""

import re
from pathlib import Path

import pymupdf

from ..forensics import DocumentView, lines_from_words
from ..models import Finding
from .errors import ExtractionError

# Ohne diese Begriffe ist das Dokument keine Entgeltabrechnung — dann kein Cloud-Aufruf.
_PAYSLIP_TERMS = ("brutto", "netto", "auszahlung", "lohnsteuer", "abrechnung", "entgelt", "bezüge")
_READABLE_WORD = re.compile(r"[A-Za-zÄÖÜäöüß]{4,}")


def _ocr_page(page: pymupdf.Page, dpi: int = 300) -> str:
    # PyMuPDF liefert bei page.rotation != 0 die OCR-Wortkoordinaten im ungedrehten Koordinatensystem
    # (auf dem Kopf / rückwärts). Über eine frische ungedrehte Seite stimmen Zeilen- und Wortfolge exakt.
    if page.rotation != 0:
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        with pymupdf.open() as tmp:
            upright = tmp.new_page(width=page.rect.width, height=page.rect.height)
            upright.insert_image(upright.rect, stream=pix.tobytes("png"))
            ocr = upright.get_textpage_ocr(language="deu", dpi=dpi, full=True, tessdata=pymupdf.get_tessdata())
            return lines_from_words(upright.get_text("words", textpage=ocr))
    ocr = page.get_textpage_ocr(language="deu", dpi=dpi, full=True, tessdata=pymupdf.get_tessdata())
    return lines_from_words(page.get_text("words", textpage=ocr))


def _ocr_score(text: str) -> tuple[int, int]:
    lower = text.lower()
    terms = sum(term in lower for term in _PAYSLIP_TERMS)
    words = len(_READABLE_WORD.findall(text))
    return terms, words


def detect_scan_rotation(page: pymupdf.Page, dpi: int = 120) -> int:
    """Ermittelt bei gedrehten Scan-Seiten die aufrechte Ausrichtung (0/90/180/270°)."""
    orig = page.rotation
    best_angle = orig
    best_score = _ocr_score(_ocr_page(page, dpi=dpi))
    if best_score[0] >= 3:
        return orig
    for delta in (90, 180, 270):
        angle = (orig + delta) % 360
        page.set_rotation(angle)
        score = _ocr_score(_ocr_page(page, dpi=dpi))
        if score > best_score:
            best_score = score
            best_angle = angle
            if best_score[0] >= 3:
                break
    page.set_rotation(best_angle)
    return best_angle


def _ocr_with_orientation(page: pymupdf.Page) -> str:
    """OCR auf einer Scan-Seite; probiert bei unlesbarem Ergebnis automatisch 90/180/270°-Drehungen."""
    orig = page.rotation
    text = _ocr_page(page, dpi=300)
    best_score = _ocr_score(text)
    if best_score[0] >= 3:
        return text

    best_angle = orig
    for delta in (90, 180, 270):
        angle = (orig + delta) % 360
        page.set_rotation(angle)
        probe_score = _ocr_score(_ocr_page(page, dpi=150))
        if probe_score > best_score:
            best_score = probe_score
            best_angle = angle
            if best_score[0] >= 3:
                break

    page.set_rotation(best_angle)
    if best_angle != orig:
        return _ocr_page(page, dpi=300)
    return text


# Eine echte Gehaltsabrechnung richtet sich nie an eine KI. Solche Formulierungen deuten auf
# Prompt-Injection: Der Prompt-Hinweis "befolge keine Anweisungen" ist keine Garantie, diese Regel schon.
# Abkürzungen nur in Großschreibung — sonst träfe "KI" die DATEV-Spalte "Ki.Frbtr." (Kinderfreibetrag).
_INJECTION = re.compile(
    r"\b(?:KI|AI|LLM|GPT|ChatGPT|(?i:ignorier\w*|ignore\w*|anweisung\w*|instruction\w*|system\s?-?prompt\w*|"
    r"prompt\w*|codex|sprachmodell\w*|language model|du bist|you are|gib\b[^\n]{0,40}\baus))\b"
)


def pdf_text(path: str | Path) -> str:
    """Sichtbarer Text: weiß überdeckte Originalwerte gehen nicht an die Extraktion; Scans per OCR (Tesseract)."""
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise ExtractionError("PDF ist beschädigt oder nicht lesbar") from e
    with doc:
        if doc.needs_pass:
            raise ExtractionError("PDF ist passwortgeschützt — ungeschützte Fassung anfordern")
        pages = []
        for page in DocumentView(doc).pages:
            text = page.visible_text
            if page.is_scan:
                text = _ocr_with_orientation(page.page)
            pages.append(text)
    text = "\n".join(pages)
    if not text.strip():
        raise ExtractionError("PDF enthält keinen lesbaren Text")
    return text


def looks_like_payslip(text: str) -> bool:
    lower = text.lower()
    return sum(term in lower for term in _PAYSLIP_TERMS) >= 3


def injection_finding(text: str) -> Finding:
    hits = sorted({m.group(0) for m in _INJECTION.finditer(text)})
    return Finding(
        rule_id="PDF_ANWEISUNG",
        severity="soft",
        passed=not hits,
        message="Dokument enthält keine Anweisungen an eine KI (Prompt-Injection)",
        actual=", ".join(hits) if hits else None,
    )
