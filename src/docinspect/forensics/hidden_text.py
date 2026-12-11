"""Verdeckter und unsichtbarer Text: der überklebte Originalwert und versteckte Anweisungen."""

from ..models import Finding
from .view import DocumentView


def covered_text(view: DocumentView) -> Finding:
    """Text, über den später eine weiße Fläche gezeichnet wurde — der typische überklebte Wert."""
    hidden = [s.text for page in view.pages for s in page.spans if s.covered]
    return Finding(
        rule_id="PDF_VERDECKT",
        severity="hard",
        passed=not hidden,
        message="Kein Text wird von nachträglich gezeichneten weißen Flächen verdeckt",
        actual=", ".join(hidden) if hidden else None,
    )


def invisible_text(view: DocumentView) -> Finding:
    """Für Menschen unsichtbarer Text. Gescannte Seiten tragen oft eine unsichtbare OCR-Textebene über
    dem Bild — dort ist das normal. Ein Bild allein (Firmenlogo) macht eine Seite aber nicht zum Scan."""
    hidden = [s.text for page in view.pages if not page.is_scan for s in page.spans if s.invisible]
    return Finding(
        rule_id="PDF_UNSICHTBAR",
        severity="soft",
        passed=not hidden,
        message="Kein für Menschen unsichtbarer Text im Dokument (wird nicht an die KI gegeben)",
        actual=", ".join(hidden)[:300] if hidden else None,
    )
