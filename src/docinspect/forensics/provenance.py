"""Herkunft: Erzeugerprogramm laut PDF-Metadaten (Büro-, Grafik- oder Bearbeitungsprogramm statt Lohnprogramm)."""

import re

from ..models import Finding
from .view import DocumentView

# Programme, in denen Lohnprogramme keine Abrechnungen erzeugen. Druckertreiber (Print to PDF,
# Ghostscript, PDF24 Creator), Scanner und Programmbibliotheken sind bewusst nicht gelistet —
# über sie geben echte Lohnprogramme und Portale ihre PDFs aus.
_AUTHORING_TOOLS = re.compile(
    r"\b(?:Microsoft[®\s]*(?:Office\s*)?(?:Word|Excel|PowerPoint)|LibreOffice|OpenOffice|Google Docs|"
    r"Canva|InDesign|Photoshop|Illustrator|GIMP|Affinity|"
    r"iLovePDF|Smallpdf|Sejda|PDFescape|PDF-XChange Editor|Foxit (?:PhantomPDF|PDF Editor)|Nitro (?:PDF )?Pro|"
    r"Acrobat (?:Pro|Standard))\b",
    re.I,
)
# Gängige Wörter, die nur als vollständiger Creator ein Büroprogramm sind (LibreOffice/Apple schreiben
# "Writer", "Calc", "Pages") — als Wortteil träfen sie virtuelle Drucker wie "CutePDF Writer".
_AUTHORING_EXACT = re.compile(r"Writer|Calc|Pages", re.I)


def authoring_tool(view: DocumentView) -> Finding:
    meta = view.doc.metadata or {}
    values = [(meta.get(key) or "").strip() for key in ("creator", "producer")]
    found = sorted(
        {m.group(0) for v in values for m in _AUTHORING_TOOLS.finditer(v)}
        | {v for v in values if _AUTHORING_EXACT.fullmatch(v)}
    )
    return Finding(
        rule_id="PDF_ERZEUGER",
        severity="soft",
        passed=not found,
        message="Dokument stammt nicht aus einer Textverarbeitung, einem Grafikprogramm oder PDF-Editor",
        actual=f"erzeugt/bearbeitet mit: {', '.join(found)}" if found else None,
    )
