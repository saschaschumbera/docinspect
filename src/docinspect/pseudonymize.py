"""Lokale Pseudonymisierung vor jeder Cloud-Verarbeitung — fail-closed.

Personenbezogene Werte werden durch Platzhalter ersetzt ([NAME_1], [SVNR_1], [ID_1] …);
das Modell sieht nur die Platzhalter und gibt sie zurück, der Code setzt die
Originale wieder ein. Großzügig ersetzt (auch Firmenanschriften, alle Daten):
Ein zu viel ersetzter Wert schadet nicht, weil die Rückübersetzung exakt ist —
solange kein Betrag getroffen wird. Deshalb kein Muster für "PLZ Ort": Es trifft
DATEV-Beträge ohne Komma ("58000 KV-Beitrag"); PLZ und Ort allein identifizieren
niemanden, die Straße mit Hausnummer wird ersetzt.

Den Namen der Person liefert der Aufrufer (bei einem Kreditantrag kennt die Bank
ihn) — Namen lassen sich ohne NER-Modell nicht zuverlässig erkennen. Nach dem
Ersetzen prüft ein zweiter Durchlauf, ob noch Kennungen oder Namensteile im Text
stehen; dann wird abgebrochen und nichts verlässt den Rechner.
"""

import re
from dataclasses import dataclass, field

from .identifiers import steuer_id_check_digit, sv_nummer_valid

_PATTERNS = [
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[\dX]{4}){3,7}(?:\s?[\dX]{1,4})?\b")),
    ("SVNR", re.compile(r"\b\d{2}\s?\d{6}\s?[A-Z]\s?\d{3}\b")),
    ("STEUERID", re.compile(r"\b(?:\d{11}|\d{2} \d{3} \d{3} \d{3})\b")),  # nur amtliche Schreibweisen
    ("DATUM", re.compile(r"\b\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2})\b")),
    # "Hafenweg 14", "Virnsberger Str. 63", "Obere Kanalstr. 2"
    ("ADRESSE", re.compile(r"\b[A-ZÄÖÜ][\wäöüß.\-]*?\s?(?:straße|strasse|str\.|weg|allee|platz|gasse|ring|damm|ufer|chaussee)"
                           r"\s*\d+[a-z]?(?:\s?-\s?\d+)?", re.I)),
]


def _label(kind: str, value: str) -> str:
    """Ein Platzhalter trägt eine Bedeutung nur, wenn das Format sie beweist (gültige Prüfziffer).

    Sonst neutral [ID_n]: Am DATEV-Muster sahen Urlaubstage ("30 270 270 540") wie eine Steuer-ID
    aus, und das Modell übernahm die Beschriftung eines sprechenden Platzhalters. Umgekehrt stehen
    bei DATEV Beschriftung und Wert in verschiedenen Tabellenzeilen — dort hilft das Etikett.
    """
    digits = re.sub(r"\s", "", value)
    if kind == "STEUERID":
        return "STEUERID" if steuer_id_check_digit(digits[:10]) == int(digits[10]) else "ID"
    if kind == "SVNR":
        return "SVNR" if sv_nummer_valid(digits) else "ID"
    return kind
# Was nach dem Ersetzen auf keinen Fall mehr im Text stehen darf.
_RESIDUAL = [p for kind, p in _PATTERNS if kind in ("IBAN", "SVNR", "STEUERID")]


class PseudonymizationError(RuntimeError):
    pass


@dataclass
class Pseudonymized:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)  # Platzhalter → Original

    def restore(self, value):
        """Platzhalter in einem Wert (auch verschachtelt in Listen/Dicts) zurückübersetzen."""
        if isinstance(value, str):
            return re.sub(r"\[[A-Z]+_\d+\]", lambda m: self.mapping.get(m.group(0), m.group(0)), value)
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        return value


def _name_parts(names: list[str]) -> list[str]:
    parts = {p for n in names for p in re.split(r"[\s,\-]+", n) if len(p) >= 3}
    return sorted(parts, key=len, reverse=True)


def pseudonymize(text: str, names: list[str]) -> Pseudonymized:
    if not any(n.strip() for n in names):
        raise PseudonymizationError("Name der Person fehlt — ohne ihn ist keine sichere Pseudonymisierung möglich")
    result = Pseudonymized(text)
    reverse: dict[str, str] = {}

    def token(kind: str, original: str) -> str:
        if original not in reverse:
            reverse[original] = f"[{kind}_{sum(k.startswith(f'[{kind}_') for k in result.mapping) + 1}]"
            result.mapping[reverse[original]] = original
        return reverse[original]

    out = text
    for part in _name_parts(names):
        out = re.sub(rf"(?<!\w){re.escape(part)}(?!\w)", lambda m: token("NAME", m.group(0)), out, flags=re.I)
    for kind, pattern in _PATTERNS:
        out = pattern.sub(lambda m, kind=kind: token(_label(kind, m.group(0)), m.group(0)), out)
    result.text = out

    leftovers = [m.group(0) for p in _RESIDUAL for m in p.finditer(out)]
    leftovers += [p for p in _name_parts(names) if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", out, re.I)]
    if leftovers:
        raise PseudonymizationError(f"{len(leftovers)} personenbezogene Werte nicht ersetzbar — Abbruch, nichts versendet")
    return result
