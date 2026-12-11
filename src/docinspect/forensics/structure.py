"""Strukturspuren in der Datei: angehängte Inhaltsblöcke und inkrementelle Nachspeicherung."""

from ..models import Finding
from .view import DocumentView


def appended_content(view: DocumentView) -> Finding:
    """Werkzeuge, die Text nachträglich einfügen, hängen ihn meist als zusätzlichen Inhaltsblock an.
    Alle geprüften Lohnprogramme (DATEV, Lexware, Abacus, Power-Lohn) erzeugen genau einen je Seite."""
    pages = [str(p.number) for p in view.pages if len(p.page.get_contents()) > 1]
    return Finding(
        rule_id="PDF_ANGEHAENGT",
        severity="soft",
        passed=not pages,
        message="Seiteninhalt besteht aus einem Block (keine nachträglich angehängten Inhalte)",
        actual=f"mehrere Inhaltsblöcke auf Seite {', '.join(pages)}" if pages else None,
    )


def incremental_updates(view: DocumentView) -> Finding:
    """Jede inkrementelle Speicherung hängt ein weiteres %%EOF an die Datei."""
    count = view.raw.count(b"%%EOF")
    return Finding(
        rule_id="PDF_NACHTRAG",
        severity="soft",
        passed=count <= 1,
        message="PDF wurde nicht nachträglich inkrementell gespeichert (legitim z. B. bei Signaturen)",
        expected="1 Speicherstand",
        actual=f"{count} Speicherstände",
    )
