"""Schriftspuren: Beträge in fremder Schrift und dieselbe Schrift mehrfach eingebettet."""

import re
from collections import Counter

from ..models import Finding
from .text_layer import AMOUNT_RE
from .view import DocumentView

_FONT_SUFFIX = re.compile(r"(regular|book|normal|psmt|mt)$")


def font_family(font: str) -> str:
    """'ABCDEF+ArialMT' / 'Arial-BoldMT' → 'arial'."""
    name = font.split("+", 1)[-1]
    name = re.split(r"[-,]", name)[0]
    return re.sub(r"(PSMT|MT|PS)$", "", name).lower()


def font_key(basefont: str) -> str:
    """Schriftfamilie samt Schnitt: 'AAAAAA+ArialMT' und 'Arial Regular' → 'arial', 'Arial-BoldMT' → 'arialbold'."""
    name = re.sub(r"[\s,\-]", "", basefont.split("+", 1)[-1].lower())
    while (shorter := _FONT_SUFFIX.sub("", name)) != name:
        name = shorter
    return name


def amount_fonts(view: DocumentView) -> Finding:
    """Alle Beträge stehen in derselben Schriftfamilie; ein nachträglich gesetzter Wert oft nicht."""
    amounts = [
        (s.text, font_family(s.raw["font"])) for page in view.pages for s in page.spans if AMOUNT_RE.match(s.text)
    ]
    if len(amounts) < 3:
        return Finding(
            rule_id="PDF_SCHRIFT",
            severity="info",
            passed=True,
            message="Zu wenige Beträge als Text gefunden (Scan?), Schriftprüfung entfällt",
        )
    main, _ = Counter(font for _, font in amounts).most_common(1)[0]
    odd = [f"{text} ({font})" for text, font in amounts if font != main]
    return Finding(
        rule_id="PDF_SCHRIFT",
        severity="hard",
        passed=not odd,
        message="Alle Beträge sind in derselben Schriftart gesetzt",
        expected=main,
        actual=", ".join(odd) if odd else None,
    )


def duplicate_fonts(view: DocumentView) -> Finding:
    """Dieselbe Schrift im selben Schnitt mehrfach eingebettet — typisch, wenn ein Bearbeitungsprogramm
    für eingefügten Text die Schrift ein zweites Mal einbettet. Kommt auch bei manchen Exporten vor
    (Word), daher nur ein Hinweis."""
    dups: set[str] = set()
    for page in view.pages:
        seen: dict[str, set[int]] = {}
        for xref, *rest in page.page.get_fonts():
            seen.setdefault(font_key(rest[2]), set()).add(xref)
        dups |= {key for key, xrefs in seen.items() if len(xrefs) > 1}
    return Finding(
        rule_id="PDF_SCHRIFT_DOPPELT",
        severity="soft",
        passed=not dups,
        message="Jede Schrift ist nur einmal eingebettet",
        actual=f"mehrfach eingebettet: {', '.join(sorted(dups))}" if dups else None,
    )
