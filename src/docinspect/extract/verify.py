"""Belegprüfung: Steht jeder ausgelesene Wert in einer üblichen Schreibweise wörtlich im Dokument?"""

import re

from ..models import Finding
from .parse import amount_token, de_date
from .schema import AMOUNT, AMOUNTS, DATE, FIELDS, POSTEN

def _normalized(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _notations(value: str, spec: dict) -> list[str]:
    """Schreibweisen, in denen ein Wert im Dokument stehen darf (z. B. DATEV: 67940, 011074)."""
    if spec is DATE:
        d = de_date(value)
        return [d.strftime(f) for f in ("%d.%m.%Y", "%d%m%y", "%d%m%Y", "%d.%m.%y")]
    v = _normalized(value)
    if spec is AMOUNT or spec is AMOUNTS:
        unsigned = amount_token(v).strip("-")
        return [
            unsigned,                                       # 4.515,00
            unsigned.replace(".", ""),                      # 4515,00   (ohne Tausenderpunkt)
            unsigned.replace(",", ""),                      # 4.51500   (DATEV, implizite Dezimalen)
            unsigned.replace(".", "").replace(",", ""),     # 451500
        ]
    return [v]


def unverified(raw: dict, text: str) -> dict[str, list[str]]:
    """Feld → ausgelesene Werte, die nicht wörtlich im Dokument stehen."""
    compact = _normalized(text)
    missing: dict[str, list[str]] = {}
    for key, value in raw.items():
        spec = FIELDS[key]
        if spec is AMOUNTS:
            values = value
        elif spec is POSTEN:
            values, spec = [p["betrag"] for p in value], AMOUNT
        elif value is not None and (spec is AMOUNT or spec is DATE or key in ("sv_nummer", "steuer_id", "betriebsnummer")):
            values = [value]
        else:
            continue  # Namen, Anschrift, Zahlenfelder: nicht wörtlich vergleichbar
        bad = [v for v in values if not any(n in compact for n in _notations(v, spec))]
        if bad:
            missing[key] = bad
    return missing


def verify(raw: dict, text: str) -> list[Finding]:
    """Ist jeder extrahierte Wert tatsächlich im Dokument belegt?"""
    missing = [f"{key}={v}" for key, values in unverified(raw, text).items() for v in values]
    return [Finding(
        rule_id="EXTRAKT_BELEGT", severity="soft", passed=not missing,
        message="Jeder ausgelesene Wert steht wörtlich im Dokument (Schutz vor Lese-/Halluzinationsfehlern)",
        actual=", ".join(missing) if missing else None,
    )]
