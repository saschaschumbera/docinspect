"""Zeichen-Geometrie: Größe, rechte Kante und Grundlinie der Beträge einer Spalte."""

import statistics

from ..models import Finding
from .text_layer import AMOUNT_RE
from .view import DocumentView, PageView


def _amounts_with_geometry(page: PageView) -> list[dict]:
    """Sichtbare Beträge mit Schriftgröße, Grundlinie und rechter Kante der letzten Ziffer (ein DATEV-Minus
    dahinter zählt nicht) sowie der Grundlinie der Beschriftung links in derselben Zeile."""
    amounts: list[dict] = []
    others: list[dict] = []
    for span in page.spans:
        if span.covered or span.invisible:
            continue
        raw = span.raw
        digits = [c for c in raw["chars"] if chr(c[0]).isdigit()]
        entry = {
            "text": span.text,
            "size": raw["size"],
            "base": raw["chars"][0][2][1],
            "x0": raw["bbox"][0],
            "right": digits[-1][3][2] if digits else raw["bbox"][2],
        }
        (amounts if AMOUNT_RE.match(span.text) else others).append(entry)
    for a in amounts:
        row = [o["base"] for o in others if o["x0"] < a["x0"] and abs(o["base"] - a["base"]) < 3]
        a["label_base"] = min(row, key=lambda b: abs(b - a["base"])) if row else None
    return amounts


def _columns(amounts: list[dict]) -> list[list[dict]]:
    """Beträge zu Spalten gruppieren: rechte Kanten, die höchstens 2 pt auseinanderliegen."""
    columns: list[list[dict]] = []
    for a in sorted(amounts, key=lambda a: a["right"]):
        if columns and a["right"] - columns[-1][-1]["right"] <= 2:
            columns[-1].append(a)
        else:
            columns.append([a])
    return columns


def _column_issues(column: list[dict]) -> list[str]:
    right = statistics.median(a["right"] for a in column)
    size = statistics.median(a["size"] for a in column)
    issues = []
    for a in column:
        if abs(a["size"] - size) > 0.2:
            issues.append(f"{a['text']}: Schriftgröße {a['size']:.1f} statt {size:.1f}")
        elif abs(a["right"] - right) > 0.3:
            issues.append(f"{a['text']}: rechte Kante {a['right'] - right:+.1f} pt neben der Spalte")
    return issues


def amount_geometry(view: DocumentView) -> Finding:
    """Computerschrift ist exakt: Beträge einer Spalte haben dieselbe Größe, enden auf derselben rechten
    Kante und sitzen auf der Grundlinie ihrer Zeile. Ein nachträglich gesetzter Wert weicht oft ab."""
    issues = []
    for page in view.pages:
        amounts = sorted(_amounts_with_geometry(page), key=lambda a: a["right"])
        for column in (c for c in _columns(amounts) if len(c) >= 3):
            issues += _column_issues(column)
        for a in amounts:
            if a["label_base"] is not None and 0.5 < abs(a["base"] - a["label_base"]) < 3:
                issues.append(f"{a['text']}: {a['base'] - a['label_base']:+.1f} pt neben der Zeilengrundlinie")
    return Finding(
        rule_id="PDF_GEOMETRIE",
        severity="soft",
        passed=not issues,
        message="Beträge einer Spalte haben dieselbe Schriftgröße, rechte Kante und Zeilengrundlinie",
        actual="; ".join(issues[:6]) if issues else None,
    )
