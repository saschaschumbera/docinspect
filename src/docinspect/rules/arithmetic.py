"""Arithmetik: Netto und Auszahlung nachrechnen."""

from ..models import Finding, Payslip
from .money import close, eur


def arithmetic(p: Payslip) -> list[Finding]:
    deductions = p.lohnsteuer + p.soli + p.kirchensteuer + p.kv_an + p.pv_an + p.rv_an + p.av_an
    netto = p.brutto - deductions
    auszahlung = p.netto - p.sonstige_abzuege
    return [
        Finding(
            rule_id="ARITH_NETTO",
            severity="hard",
            passed=close(netto, p.netto),
            message="Netto = Brutto − Steuern − SV-Beiträge",
            expected=eur(netto),
            actual=eur(p.netto),
        ),
        Finding(
            rule_id="ARITH_AUSZAHLUNG",
            severity="hard",
            passed=close(auszahlung, p.auszahlung),
            message="Auszahlung = Netto − sonstige Abzüge",
            expected=eur(auszahlung),
            actual=eur(p.auszahlung),
        ),
    ]
