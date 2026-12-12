"""Lokale Pseudonymisierung vor der KI-Extraktion — fail-closed.

Personenbezogene Werte werden durch Platzhalter ersetzt ([NAME_1], [SVNR_1], [ID_1] …);
das Modell sieht nur die Platzhalter und gibt sie zurück, der Code setzt die
Originale wieder ein. Großzügig ersetzt (auch Firmenanschriften, alle Daten):
Ein zu viel ersetzter Wert schadet nicht, weil die Rückübersetzung exakt ist —
solange kein Betrag getroffen wird. Deshalb kein Muster für "PLZ Ort" (träfe
DATEV-Beträge ohne Komma wie "58000 KV-Beitrag") und keine Adresse, auf deren
Zahl Nachkommastellen folgen ("Stellplatz 40,00" ist ein Netto-Abzug).

Ersetzt: Name (auch Umlaut-Varianten), SV-Nummer, Steuer-ID, IBAN, Kontonummer/BLZ,
Datumsangaben (auch das kompakte DATEV-Geburtsdatum), Straße mit Hausnummer,
Konfession. Nicht ersetzt: PLZ/Ort, Arbeitgeber, Beträge, Steuerklasse, Kinderzahl.

Den Namen der Person liefert der Aufrufer (bei einem Kreditantrag kennt die Bank
ihn) — Namen lassen sich ohne NER-Modell nicht zuverlässig erkennen. Nach dem
Ersetzen prüft ein zweiter Durchlauf, ob noch Kennungen oder Namensteile im Text
stehen; dann wird abgebrochen und nichts verlässt den Rechner.
"""

import re
from dataclasses import dataclass, field

from .checksums import steuer_id_check_digit, sv_nummer_valid

_NOT_AN_AMOUNT = r"(?![\d.]*,\d)"  # Zahl, auf die keine Nachkommastellen folgen

_PATTERNS = [
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[\dX]{4}){3,7}(?:\s?[\dX]{1,4})?\b")),
    ("SVNR", re.compile(r"\b\d{2}\s?\d{6}\s?[A-Z]\s?\d{3}\b")),
    ("STEUERID", re.compile(r"\b(?:\d{11}|\d{2} \d{3} \d{3} \d{3})\b")),  # nur amtliche Schreibweisen
    # OCR-veränderte SV-Nummern/Kennungen (z. B. Buchstabe als Ziffer gelesen → 12–16 Ziffern) & Personalschlüssel
    ("ID", re.compile(r"\b\d{12,16}\b" + _NOT_AN_AMOUNT)),
    ("ID", re.compile(r"\b[A-Z]?\d{4,}(?:/\d+){2,}\b")),
    ("DATUM", re.compile(r"\b\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2})\b")),
    # "Hafenweg 14", "Virnsberger Str. 63" — aber nicht "Stellplatz 40,00" oder DATEV "Stellplatz 4000"
    (
        "ADRESSE",
        re.compile(
            r"\b(?![\wäöüß]*(?:stellplatz|parkplatz|arbeitsplatz|arbeitsweg|heimweg)\b)"
            r"[A-ZÄÖÜ][\wäöüß.\-]*?\s?(?:straße|strasse|str\.|weg|allee|platz|gasse|ring|damm|ufer|chaussee)"
            r"\s*\d{1,4}[a-z]?(?:\s?-\s?\d{1,4})?\b" + _NOT_AN_AMOUNT,
            re.I,
        ),
    ),
    # Konfession (Kirchensteuermerkmal) — besondere Kategorie nach Art. 9 DSGVO
    (
        "KONF",
        re.compile(
            r"\b(?:rk|ev|ak|lt|rf|fa|fb|fg|fm|fr|fs|ib|ih|il|is|iw|jd|jh|römisch-katholisch|"
            r"katholisch|evangelisch|altkatholisch|freireligiös|israelitisch|jüdisch)\b",
            re.I,
        ),
    ),
]
# Kontonummer/BLZ und beschriftete Kennungen (auch bei OCR-Fehlern wie 13-stelliger SV-Nr.):
# nur den Wert hinter der Beschriftung ersetzen.
_KONTO = re.compile(
    r"\b(Konto(?:nummer|[\s.\-]*nr\.?)?|Kto(?:[\s.\-]*nr)?\.?|Bankleitzahl|BLZ)"
    r"([:\s.\-]*)(\d{5,10})\b" + _NOT_AN_AMOUNT,
    re.I,
)
_LABELLED_ID = re.compile(
    r"\b((?:Sozial)?[Vv]ersicherungs(?:nummer|[\s.\-]*nr\.?)|SV[\s.\-]*Nr\.?|RV[\s.\-]*Nr\.?|"
    r"Personal(?:nummer|[\s.\-]*nr\.?)|Akten(?:zeichen|[\s.\-]*nr\.?))"
    r"([:\s.\-]*)([A-Z0-9][A-Z0-9/.\-]{6,22}\d)\b" + _NOT_AN_AMOUNT,
    re.I,
)
# Namen von Sachbearbeiter:innen (z. B. "Personalschlüssel Beispiel, Anna" oder "Sachbearbeiter/-in: Max Mustermann")
_NON_PERSON = r"(?:Management|Abteilung|Personal|Team|Buchhaltung|Lohnbüro|Service|HR|GmbH|AG|KG)"
_CLERK_NAME = re.compile(
    r"\b(Sachbearbeiter(?:/-in|in)?|Bearbeiter(?:/-in|in)?|Ansprechpartner(?:/-in|in)?|Personalschlüssel)"
    r"([:\s\-]+)"
    rf"((?!{_NON_PERSON}\b)[A-ZÄÖÜ][a-zäöüß\-]{{2,}},\s*(?!{_NON_PERSON}\b)[A-ZÄÖÜ][a-zäöüß\-]{{2,}}"
    rf"|(?!{_NON_PERSON}\b)[A-ZÄÖÜ][a-zäöüß\-]{{2,}}\s+(?!{_NON_PERSON}\b)[A-ZÄÖÜ][a-zäöüß\-]{{2,}})\b"
)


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
_RESIDUAL = [p for kind, p in _PATTERNS if kind in ("IBAN", "SVNR", "STEUERID", "ID")] + [_KONTO, _LABELLED_ID]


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


_UMLAUTS = [("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")]


def _name_parts(names: list[str]) -> list[str]:
    """Namensteile ab 2 Zeichen (auch "Li", "Bo"), jeweils mit und ohne Umlaut-Umschreibung."""
    parts = set()
    for n in names:
        for p in re.split(r"[\s,\-]+", n):
            if len(p) < 2:
                continue  # Initialen
            variants = {p}
            for a, b in _UMLAUTS:
                variants |= {v.replace(a, b).replace(a.upper(), b.capitalize()) for v in variants}
                variants |= {v.replace(b, a).replace(b.capitalize(), a.upper()) for v in variants}
            parts |= variants
    return sorted(parts, key=lambda s: (-len(s), s))  # feste Reihenfolge → reproduzierbare Platzhalter


def _name_regex(part: str) -> re.Pattern:
    # Zweibuchstabige Teile ("An", "Li") nur in genau dieser Schreibweise — sonst träfen sie
    # Fachkürzel wie "KV-AN" oder "AN-Anteil" und das Modell verlöre die AN/AG-Unterscheidung.
    return re.compile(rf"(?<!\w){re.escape(part)}(?!\w)", 0 if len(part) <= 2 else re.I)


def mentions_name(text: str, names: list[str]) -> bool:
    return any(_name_regex(p).search(text) for p in _name_parts(names))


def _sv_birth_dates(text: str) -> set[str]:
    """Das Geburtsdatum steckt in jeder SV-Nummer (Stellen 3–8). Steht dieselbe Ziffernfolge
    sonst im Dokument (DATEV: "011074"), ist es das Geburtsdatum in Kurzform."""
    return {re.sub(r"\s", "", m.group(0))[2:8] for m in _PATTERNS[1][1].finditer(text)}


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

    birth_dates = _sv_birth_dates(text)
    out = text
    for part in _name_parts(names):
        out = _name_regex(part).sub(lambda m: token("NAME", m.group(0)), out)
    for kind, pattern in _PATTERNS:

        def labelled(m: re.Match[str], kind: str = kind) -> str:
            return token(_label(kind, m.group(0)), m.group(0))

        out = pattern.sub(labelled, out)
    out = _KONTO.sub(lambda m: m.group(1) + m.group(2) + token("ID", m.group(3)), out)
    out = _LABELLED_ID.sub(lambda m: m.group(1) + m.group(2) + token("ID", m.group(3)), out)
    out = _CLERK_NAME.sub(lambda m: m.group(1) + m.group(2) + token("NAME", m.group(3)), out)
    for compact in birth_dates:
        out = re.sub(rf"(?<!\d){compact}(?!\d)", lambda m: token("DATUM", m.group(0)), out)
    result.text = out

    leftovers = [m.group(0) for p in _RESIDUAL for m in p.finditer(out)]
    leftovers += [p for p in _name_parts(names) if _name_regex(p).search(out)]
    leftovers += [d for d in birth_dates if re.search(rf"(?<!\d){d}(?!\d)", out)]
    if leftovers:
        raise PseudonymizationError(
            f"{len(leftovers)} personenbezogene Werte nicht ersetzbar — Abbruch, nichts versendet"
        )
    return result
