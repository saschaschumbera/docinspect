"""Prüfziffern deutscher Personenkennungen.

Steuer-ID: ISO/IEC 7064 MOD 11,10 (BZSt/ELSTER-Spezifikation).
SV-Nummer: Gewichte 2,1,2,5,7,1,2,1,2,1,2,1, Quersummen, mod 10 (DRV).
"""

import re
from datetime import date

_SV_RE = re.compile(r"^(\d{2})(\d{2})(\d{2})(\d{2})([A-Z])(\d{2})(\d)$")
_SV_WEIGHTS = (2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1)


def _digits(s: str) -> str:
    return re.sub(r"\s", "", s)


def steuer_id_check_digit(first10: str) -> int:
    product = 10
    for ch in first10:
        total = (int(ch) + product) % 10 or 10
        product = (total * 2) % 11
    check = 11 - product
    return 0 if check == 10 else check


def steuer_id_valid(value: str) -> bool:
    s = _digits(value)
    if not re.fullmatch(r"\d{11}", s) or s[0] == "0":
        return False
    return steuer_id_check_digit(s[:10]) == int(s[10])


def sv_check_digit(first11: str) -> int:
    """first11: Bereich(2) + Geburtsdatum(6) + Buchstabe + Seriennummer(2)."""
    letter_pos = ord(first11[8]) - ord("A") + 1
    digits = first11[:8] + f"{letter_pos:02d}" + first11[9:11]
    total = sum(sum(divmod(int(d) * w, 10)) for d, w in zip(digits, _SV_WEIGHTS, strict=True))
    return total % 10


def sv_nummer_valid(value: str) -> bool:
    s = _digits(value).upper()
    if not _SV_RE.match(s):
        return False
    return sv_check_digit(s[:11]) == int(s[11])


def sv_birth_date(value: str) -> tuple[int, int, int] | None:
    """(Tag, Monat, zweistelliges Jahr) aus der SV-Nummer."""
    m = _SV_RE.match(_digits(value).upper())
    if not m:
        return None
    return int(m.group(2)), int(m.group(3)), int(m.group(4))


def sv_matches_birth_date(value: str, birth: date) -> bool:
    parts = sv_birth_date(value)
    return parts == (birth.day, birth.month, birth.year % 100)
