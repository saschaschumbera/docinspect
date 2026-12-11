from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class Payslip(BaseModel):
    """Die sichtbaren Werte einer Gehaltsabrechnung (das, was ein Prüfer liest)."""

    employer_name: str = ""  # Pflichtangabe nach § 108 GewO; Fehlen meldet ID_ARBEITGEBER
    employer_address: str = ""
    betriebsnummer: str | None = None

    employee_name: str = ""
    birth_date: date | None = None
    sv_nummer: str | None = None
    steuer_id: str | None = None
    steuerklasse: int
    pv_kinder: int | None = None
    bundesland: str = ""

    period_month: int
    period_year: int
    issue_date: date | None = None
    entry_date: date | None = None

    brutto: Decimal
    einmalzahlungen: Decimal = Decimal("0")  # im Brutto enthalten (Bonus, Weihnachtsgeld …)
    sv_brutto: Decimal | None = None  # Bemessungsgrundlage RV/AV, falls abweichend ausgewiesen
    steuer_brutto: Decimal | None = None  # laufendes steuerpflichtiges Brutto, falls abweichend ausgewiesen
    lst_jahresausgleich: Decimal | None = (
        None  # ausgewiesener Lohnsteuer-Jahresausgleich (meist Dezember), Betrag ohne Vorzeichen
    )
    # Fehlende Abzugszeilen gelten als 0; ARITH_NETTO deckt Extraktionslücken trotzdem auf.
    lohnsteuer: Decimal = Decimal("0")
    soli: Decimal = Decimal("0")
    kirchensteuer: Decimal = Decimal("0")
    kv_an: Decimal = Decimal("0")
    pv_an: Decimal = Decimal("0")
    rv_an: Decimal = Decimal("0")
    av_an: Decimal = Decimal("0")
    netto: Decimal
    sonstige_abzuege: Decimal = Decimal("0")
    auszahlung: Decimal
    ytd_brutto: Decimal | None = None


Severity = Literal["hard", "soft", "info"]
Verdict = Literal["GREEN", "YELLOW", "RED"]


class Finding(BaseModel):
    rule_id: str
    severity: Severity
    passed: bool
    message: str
    expected: str | None = None
    actual: str | None = None


class Report(BaseModel):
    verdict: Verdict
    findings: list[Finding]
    sent_to_ai: str | None = None  # genau der Text, der an das Modell ging; None = nichts versendet

    @property
    def failed(self) -> list[Finding]:
        return [f for f in self.findings if not f.passed]
