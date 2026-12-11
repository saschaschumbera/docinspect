"""Dokumenttext für die KI: sichtbarer Text bzw. OCR bei Scans, Abrechnungs- und Injection-Erkennung."""

import re
from pathlib import Path

import pymupdf

from ..forensics import DocumentView, lines_from_words
from ..models import Finding
from .errors import ExtractionError

# Ohne diese Begriffe ist das Dokument keine Entgeltabrechnung — dann kein Cloud-Aufruf.
_PAYSLIP_TERMS = ("brutto", "netto", "auszahlung", "lohnsteuer", "abrechnung", "entgelt", "bezüge")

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
                ocr = page.page.get_textpage_ocr(language="deu", dpi=300, full=True, tessdata=pymupdf.get_tessdata())
                text = lines_from_words(page.page.get_text("words", textpage=ocr))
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
