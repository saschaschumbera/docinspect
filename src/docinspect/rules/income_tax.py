"""Lohnsteuer gegen den amtlichen Programmablaufplan des BMF."""

from decimal import Decimal

from ..lohnsteuer import official_tax
from ..models import Finding, Payslip
from .money import eur


def income_tax(p: Payslip) -> list[Finding]:
    """Lohnsteuer nach dem amtlichen Verfahren nachrechnen. Wer Zahlen von Hand "stimmig" macht,
    trifft die Lohnsteuer kaum auf den Cent. Nur ein Hinweis: Freibetrag, Faktorverfahren oder ein
    Lohnsteuer-Jahresausgleich (Dezember) erklären legitime Abweichungen."""
    result = official_tax(p)
    if isinstance(result, str):
        return [Finding(rule_id="STEUER_LST", severity="info", passed=True, message=f"Lohnsteuer: {result}")]
    # Ein ausgewiesener Jahresausgleich (meist Dezember) ist oft mit der Monatssteuer verrechnet —
    # das Vorzeichen ist je Lohnprogramm verschieden, daher beide Richtungen.
    ausgleich = abs(p.lst_jahresausgleich or Decimal(0))
    expected = sorted({result.lohnsteuer, result.lohnsteuer - ausgleich, result.lohnsteuer + ausgleich})
    return [
        Finding(
            rule_id="STEUER_LST",
            severity="soft",
            passed=any(abs(e - p.lohnsteuer) <= Decimal("1.00") for e in expected),
            message="Lohnsteuer entspricht dem amtlichen Programmablaufplan des BMF (Abweichung auch durch Freibetrag, "
            "Faktorverfahren oder einen nicht ausgewiesenen Lohnsteuer-Jahresausgleich möglich)",
            expected=" / ".join(eur(e) for e in expected),
            actual=eur(p.lohnsteuer),
        )
    ]
