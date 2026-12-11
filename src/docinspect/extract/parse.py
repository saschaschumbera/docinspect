"""Werte aus der Extraktion in Python-Typen umwandeln: deutsche Beträge, Datumsangaben, Payslip."""

import re
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from ..models import Payslip
from .errors import ExtractionError
from .schema import AMOUNT, AMOUNTS, DATE, FIELDS, POSTEN

_AMOUNT_TOKEN = re.compile(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}-?")


def amount_token(s: str) -> str:
    """Den Betrag aus einer Angabe holen, auch wenn das Modell ein Label mitliefert ("Bonus: 700,00")."""
    tokens = _AMOUNT_TOKEN.findall(re.sub(r"\s|€|EUR", "", s))
    if not tokens:
        raise ExtractionError(f"Betrag nicht lesbar: {s!r}")
    return tokens[-1]


def de_amount_to_decimal(s: str) -> Decimal:
    clean = amount_token(s)
    if clean.endswith("-"):  # DATEV-Schreibweise "85,00-"
        clean = "-" + clean[:-1]
    return Decimal(clean.replace(".", "").replace(",", "."))


def de_date(s: str) -> date:
    """TT.MM.JJJJ wie im Dokument; ISO wird toleriert (das Modell formatiert gelegentlich um),
    ebenso DATEV-Kurzformen TTMMJJ/TTMMJJJJ (kommen über Platzhalter unverändert zurück)."""
    s = s.strip()
    try:
        if m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s):
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if m := re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{2})", s):  # TT.MM.JJ (kommt über Platzhalter zurück)
            yy = int(m.group(3))
            return date(yy + (2000 if yy <= date.today().year % 100 else 1900), int(m.group(2)), int(m.group(1)))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return date.fromisoformat(s)
        if re.fullmatch(r"\d{8}", s):
            return date(int(s[4:]), int(s[2:4]), int(s[:2]))
        if re.fullmatch(r"\d{6}", s):
            yy = int(s[4:])
            return date(yy + (2000 if yy <= date.today().year % 100 else 1900), int(s[2:4]), int(s[:2]))
    except ValueError:
        pass
    raise ExtractionError(f"Datum nicht lesbar: {s!r}")


def to_payslip(raw: dict) -> Payslip:
    data = {}
    for key, value in raw.items():
        if value is None:
            continue
        if FIELDS[key] is AMOUNT:
            value = de_amount_to_decimal(value)
        elif FIELDS[key] is AMOUNTS:
            value = sum((de_amount_to_decimal(v) for v in value), Decimal(0))
        elif FIELDS[key] is DATE:
            value = de_date(value)
        elif FIELDS[key] is POSTEN:
            # Vorzeichen kommt aus "art", nicht aus der Darstellung im Dokument ("85,00-", "-532,17").
            key, value = (
                "sonstige_abzuege",
                sum(
                    (abs(de_amount_to_decimal(p["betrag"])) * (1 if p["art"] == "abzug" else -1) for p in value),
                    Decimal(0),
                ),
            )
        data[key] = value
    try:
        return Payslip(**data)
    except ValidationError as e:  # Pflichtfeld fehlt o. Ä.
        fields = ", ".join(str(err["loc"][0]) for err in e.errors())
        raise ExtractionError(f"Pflichtangaben nicht gefunden: {fields}") from e
