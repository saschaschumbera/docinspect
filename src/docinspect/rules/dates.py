"""Datumsangaben: Eintritt und Erstellung passend zum Abrechnungsmonat, Aktualität des Nachweises."""

from datetime import date, timedelta

from ..models import Finding, Payslip
from .money import month_bounds

# Banken verlangen in der Regel die Abrechnungen der letzten Monate.
MAX_AGE_DAYS = 92


def dates(p: Payslip) -> list[Finding]:
    start, end = month_bounds(p.period_year, p.period_month)
    out = []
    if p.entry_date:
        out.append(
            Finding(
                rule_id="DATE_EINTRITT",
                severity="hard",
                passed=p.entry_date <= end,
                message="Eintrittsdatum liegt nicht nach dem Abrechnungszeitraum",
                expected=f"≤ {end:%d.%m.%Y}",
                actual=f"{p.entry_date:%d.%m.%Y}",
            )
        )
    if p.issue_date:
        out.append(
            Finding(
                rule_id="DATE_ERSTELLT",
                severity="hard",
                passed=p.issue_date >= start,
                message="Abrechnung wurde nicht vor Beginn des Abrechnungsmonats erstellt",
                expected=f"≥ {start:%d.%m.%Y}",
                actual=f"{p.issue_date:%d.%m.%Y}",
            )
        )
        out.append(
            Finding(
                rule_id="DATE_ERSTELLT_SPAET",
                severity="soft",
                passed=p.issue_date <= end + timedelta(days=90),
                message="Abrechnung wurde zeitnah erstellt (≤ 90 Tage nach Monatsende)",
                expected=f"≤ {end + timedelta(days=90):%d.%m.%Y}",
                actual=f"{p.issue_date:%d.%m.%Y}",
            )
        )
    return out


def freshness(p: Payslip, as_of: date) -> list[Finding]:
    start, end = month_bounds(p.period_year, p.period_month)
    period = f"{p.period_month:02d}/{p.period_year}"
    return [
        Finding(
            rule_id="DATE_ZUKUNFT",
            severity="soft",
            passed=start <= as_of,
            message="Abrechnungsmonat liegt nicht in der Zukunft",
            expected=f"≤ {as_of:%m/%Y}",
            actual=period,
        ),
        Finding(
            rule_id="DATE_AKTUELL",
            severity="soft",
            passed=(as_of - end).days <= MAX_AGE_DAYS,
            message="Nachweis ist aktuell (Abrechnungsmonat höchstens rund drei Monate zurück)",
            expected=f"ab {as_of - timedelta(days=MAX_AGE_DAYS):%m/%Y}",
            actual=period,
        ),
    ]
