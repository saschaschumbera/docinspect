"""Arbeitgeber-Prüfung per Websuche (Firmenwebsite, kununu, LinkedIn, Register).

Die KI sucht und nennt Belege; der Code ruft jede genannte URL selbst ab und prüft,
ob der Firmenname dort steht — eine erfundene URL zählt nicht. Ergebnis ist höchstens
GELB: Dass eine kleine Firma online nicht auffindbar ist, beweist keinen Betrug.
An die Suche gehen nur Name und Anschrift des Arbeitgebers, keine Daten der Person.
"""

import re
import urllib.request
from urllib.error import URLError

from .codex import CodexError, run_codex
from .models import Finding

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["exists", "evidence", "address_issue", "notes"],
    "properties": {
        "exists": {"type": "string", "enum": ["yes", "no", "unclear"]},
        "evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["url", "source"],
                "properties": {
                    "url": {"type": "string"},
                    "source": {
                        "type": "string",
                        "enum": ["company_website", "kununu", "linkedin", "register", "news", "other"],
                    },
                },
            },
        },
        "address_issue": {"type": ["string", "null"]},
        "notes": {"type": "string"},
    },
}

PROMPT = """Prüfe per Websuche, ob dieser Arbeitgeber existiert: {name}, {address}.
Suche die Firmenwebsite, ein kununu-Profil, eine LinkedIn-Unternehmensseite und Registereinträge.
- evidence: nur URLs, die du tatsächlich gefunden hast und die genau diese Firma betreffen.
- address_issue: Widerspruch zur angegebenen Anschrift (z. B. falsche PLZ, andere Stadt), sonst null.
- exists: "yes" nur mit Belegen; "no", wenn trotz Suche nichts zu dieser Firma auffindbar ist; sonst "unclear"."""

_LEGAL = re.compile(
    r"\b(gmbh|ag|kg|se|co|ohg|ug|e\.?\s?k|ggmbh|eg|mbh|haftungsbeschränkt|und|für|der|die|das)\b|[&.,()+*]", re.I
)


def name_tokens(name: str) -> list[str]:
    """Kennzeichnende Wörter des Firmennamens (ohne Rechtsform), z. B. 'Bank11 für … GmbH' → ['bank11', …]."""
    words = _LEGAL.sub(" ", name.lower()).split()
    return [w for w in words if len(w) >= 4] or words


def _page_mentions(url: str, tokens: list[str], timeout: int = 15) -> bool:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DocInspect employer check)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = resp.read(2_000_000).decode("utf-8", errors="ignore").lower()
    except (URLError, TimeoutError, ValueError, OSError):
        return False
    return tokens[0] in body


def check_employer(name: str, address: str, timeout: int = 240) -> list[Finding]:
    try:
        result = run_codex(PROMPT.format(name=name, address=address), SCHEMA, search=True, timeout=timeout)
    except CodexError as e:
        return [
            Finding(
                rule_id="AG_EXISTENZ",
                severity="soft",
                passed=False,
                message=f"Arbeitgeber-Prüfung nicht durchführbar: {e}",
            )
        ]

    tokens = name_tokens(name)
    verified = [e for e in result["evidence"] if _page_mentions(e["url"], tokens)]
    sources = ", ".join(f"{e['source']}: {e['url']}" for e in verified)
    exists = result["exists"] == "yes" and bool(verified)
    if exists:
        detail = f"belegt durch {sources}"
    elif result["exists"] == "yes":
        detail = "laut Suche vorhanden, aber keine Quelle abrufbar/überprüfbar — " + result["notes"]
    else:
        detail = result["notes"]
    findings = [
        Finding(
            rule_id="AG_EXISTENZ",
            severity="soft",
            passed=exists,
            message="Arbeitgeber ist online belegbar (Website, kununu, LinkedIn, Register)",
            actual=detail,
        )
    ]
    if result["address_issue"]:
        findings.append(
            Finding(
                rule_id="AG_ADRESSE",
                severity="soft",
                passed=False,
                message="Anschrift des Arbeitgebers ist stimmig",
                actual=result["address_issue"],
            )
        )
    return findings
