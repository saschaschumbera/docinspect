"""Jahreswerte: Jahresbrutto gegen Monatsbrutto und Jahresdurchschnitt."""

from decimal import Decimal

from ..models import Finding, Payslip
from .money import TOL, cents, close, eur


def _months_in_year(p: Payslip) -> int:
    """Beschäftigungsmonate im Abrechnungsjahr bis einschließlich Abrechnungsmonat."""
    first_month = p.entry_date.month if p.entry_date and p.entry_date.year == p.period_year else 1
    return p.period_month - first_month + 1


def year_to_date(p: Payslip) -> list[Finding]:
    if p.ytd_brutto is None:
        return [Finding(rule_id="YTD", severity="info", passed=True, message="Kein Jahresbrutto ausgewiesen")]
    months = _months_in_year(p)
    if months < 1:
        return []  # Eintritt nach Abrechnungsmonat, deckt DATE_EINTRITT ab

    # Jahreswerte weisen je nach Lohnprogramm Gesamt- oder nur SV-/Steuer-Brutto aus → beide Grundlagen zulassen.
    bases = [p.brutto] + ([p.sv_brutto] if p.sv_brutto is not None else [])
    low = min(bases)
    out = [
        Finding(
            rule_id="YTD_MIN",
            severity="hard",
            passed=p.ytd_brutto >= low - TOL,
            message="Jahresbrutto ist mindestens so hoch wie das Monatsbrutto",
            expected=f"≥ {eur(low)}",
            actual=eur(p.ytd_brutto),
        )
    ]
    if months == 1:
        out.append(
            Finding(
                rule_id="YTD_AVG",
                severity="soft",
                passed=any(close(p.ytd_brutto, b) for b in bases),
                message="Erster Monat im Jahr: Jahresbrutto = Monatsbrutto",
                expected=" / ".join(eur(b) for b in bases),
                actual=eur(p.ytd_brutto),
            )
        )
        return out

    avg = cents(p.ytd_brutto / months)
    # Ein hochgesetztes Monatsbrutto liegt deutlich über dem Jahresschnitt. Verglichen
    # wird das laufende Brutto (ohne ausgewiesene Einmalzahlungen). Legitimer Grund
    # bleibt z. B. eine Gehaltserhöhung → nur "soft".
    currents = [b - p.einmalzahlungen for b in bases]
    out.append(
        Finding(
            rule_id="YTD_AVG",
            severity="soft",
            passed=any(c <= avg * Decimal("1.10") and avg <= c * Decimal("1.60") for c in currents),
            message=f"Laufendes Monatsbrutto passt zum Jahresdurchschnitt ({months} Monate, Toleranz +10 % / −60 %)",
            expected=f"Ø {eur(avg)}",
            actual=" / ".join(eur(c) for c in currents),
        )
    )
    return out
