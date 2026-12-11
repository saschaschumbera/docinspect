"""Deterministische Plausibilitätsregeln auf den Feldern einer Abrechnung.

Jede Regel liefert Findings mit Soll/Ist, damit jedes Urteil nachrechenbar ist.
"hard" = rechnerisch/formal unmöglich, "soft" = auffällig, manuell prüfen.
Feldregeln haben die Schnittstelle FieldRule = (Payslip) -> list[Finding]; Regeln mit
weiterem Kontext (Stichtag, Rechengrößen des Jahres) bekommt check_fields dazu.
"""

from collections.abc import Callable
from datetime import date

from ..models import Finding, Payslip
from ..rates import RATES
from .arithmetic import arithmetic
from .dates import dates, freshness
from .identifiers import identifiers
from .income_tax import income_tax
from .social_security import social_security
from .year_to_date import year_to_date

FieldRule = Callable[[Payslip], list[Finding]]

FIELD_RULES: list[FieldRule] = [arithmetic, identifiers, dates, year_to_date, income_tax]

__all__ = ["FIELD_RULES", "FieldRule", "check_fields", "freshness", "income_tax", "social_security"]


def check_fields(p: Payslip, as_of: date | None = None) -> list[Finding]:
    """Alle Regeln auf einer Abrechnung; ohne Stichtag entfällt die Aktualitätsprüfung."""
    findings = [finding for rule in FIELD_RULES for finding in rule(p)]
    if as_of is not None:
        findings += freshness(p, as_of)
    rates = RATES.get(p.period_year)
    if rates is None:
        findings.append(
            Finding(
                rule_id="SV_SKIP",
                severity="info",
                passed=True,
                message=f"Keine Rechengrößen für {p.period_year} hinterlegt, SV-Prüfung entfällt",
            )
        )
    else:
        findings += social_security(p, rates)
    return findings
