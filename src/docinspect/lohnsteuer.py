"""Exakte Lohnsteuer nach dem amtlichen Programmablaufplan (PAP) des BMF.

Die Rechenkerne in pap/ sind mit LstGen (github.com/jenner/LstGen) aus der offiziellen
XML-Fassung des BMF generiert und nicht von Hand verändert. Validiert an zwei echten
DATEV-Abrechnungen 12/2025: Lohnsteuer und Kirchensteuer centgenau (nach Abzug des
ausgewiesenen Lohnsteuer-Jahresausgleichs).

Aus der Abrechnung abgeleitet: Zusatzbeitrag (aus dem KV-Abzug), Pflege-Merkmale (aus dem
PV-Abzug), Renten-/Arbeitslosen-Pflicht, Altersentlastung. Nicht ablesbar und daher als 0
angenommen: Freibetrag, Hinzurechnungsbetrag, Faktorverfahren — weicht das Ergebnis ab,
kann einer davon der Grund sein.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .models import Payslip
from .pap.lst2025_1 import Lohnsteuer2025_1
from .pap.lst2026_1 import Lohnsteuer2026_1
from .rates import RATES

# Generierte Klassen (LstGen) ohne Typangaben: Setter/Getter sind nur zur Laufzeit bekannt.
PAP: dict[int, type[Any]] = {2025: Lohnsteuer2025_1, 2026: Lohnsteuer2026_1}


@dataclass
class OfficialTax:
    lohnsteuer: Decimal
    soli: Decimal
    kirchensteuer_basis: Decimal


def _cents(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def official_tax(p: Payslip, kinderfreibetraege: float = 0.0) -> OfficialTax | str:
    """Amtliche Lohnsteuer des Monats — oder eine Begründung, warum sie hier nicht berechenbar ist.
    kinderfreibetraege wirkt nur auf Soli und Kirchensteuer-Basis, nicht auf die Lohnsteuer."""
    if p.period_year not in PAP:
        return f"kein amtlicher Programmablaufplan für {p.period_year} hinterlegt"
    if not 1 <= p.steuerklasse <= 6:
        return "Steuerklasse nicht lesbar"
    if p.einmalzahlungen:
        return "Einmalzahlung im Monat (sonstiger Bezug) — Berechnung über das Jahr, nicht geprüft"
    r = RATES[p.period_year]
    sv_brutto = p.sv_brutto if p.sv_brutto is not None else p.brutto
    if sv_brutto <= r.midijob_max:
        return "Mini-/Midijob — abweichende Bemessung, nicht geprüft"
    if p.kv_an == 0 or p.pv_an == 0:
        return "privat bzw. freiwillig krankenversichert — Beiträge nicht auf der Abrechnung, nicht geprüft"

    base_kv = min(sv_brutto, r.bbg_kv)
    zusatz = _cents((p.kv_an / base_kv - r.kv_an_base) * 2 * 100)
    extra = r.pv_sachsen_extra if p.bundesland.strip().lower() == "sachsen" else Decimal(0)
    pv_index = next(
        (
            i
            for i, rate in enumerate(r.pv_an_rates)
            if abs(_cents(base_kv * (rate + extra)) - p.pv_an) <= Decimal("0.02")
        ),
        None,
    )
    if pv_index is None:
        return "Pflegeversicherungs-Satz nicht eindeutig — nicht geprüft"

    calc = PAP[p.period_year]()
    calc.setLzz(2)  # monatlich
    # Ohne ausgewiesenes Steuer-Brutto ist das SV-Brutto die bessere Näherung als das Gesamtbrutto:
    # Entgeltumwandlung (bAV) ist steuer- und beitragsfrei.
    calc.setRe4(int((p.steuer_brutto if p.steuer_brutto is not None else sv_brutto) * 100))
    calc.setStkl(p.steuerklasse)
    calc.setF(1.0)
    calc.setR(1)  # sonst liefert der PAP keine Kirchensteuer-Basis (BK = 0)
    calc.setZkf(kinderfreibetraege)
    calc.setKvz(zusatz)
    calc.setPkv(0)
    calc.setPvz(1 if pv_index == 0 else 0)  # Index 0 = kinderlos mit Zuschlag
    calc.setPva(max(pv_index - 1, 0))  # Abschläge ab dem 2. Kind
    calc.setPvs(1 if extra else 0)
    calc.setKrv(0 if p.rv_an > 0 else 1)
    if hasattr(calc, "setAlv"):
        calc.setAlv(0 if p.av_an > 0 else 1)
    if p.birth_date:
        # § 24a EStG: das 64. Lebensjahr ist am Tag vor dem 64. Geburtstag vollendet;
        # maßgeblich ist das Kalenderjahr danach (am 1. Januar Geborene: schon das Geburtsjahr + 64).
        b = p.birth_date
        completed = date(b.year + 64, b.month, 28 if (b.month, b.day) == (2, 29) else b.day) - timedelta(days=1)
        if completed.year + 1 <= p.period_year:
            calc.setAlter1(1)
            calc.setAjahr(completed.year + 1)
    calc.MAIN()
    return OfficialTax(Decimal(calc.getLstlzz()) / 100, Decimal(calc.getSolzlzz()) / 100, Decimal(calc.getBk()) / 100)
