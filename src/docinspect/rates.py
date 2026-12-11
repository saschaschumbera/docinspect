"""Rechengrößen der Sozialversicherung (Arbeitnehmer-Anteile).

Quellen: lohn-info.de/sozialversicherungsbeitraege{2024,2025,2026}.html,
bundesregierung.de (BBG 2026), inter.de/krankenkassen.de (Versicherungspflichtgrenzen).
Neue Jahre als weiteren Eintrag in RATES ergänzen, nicht bestehende Werte ändern.
"""

from dataclasses import dataclass
from decimal import Decimal as D


@dataclass(frozen=True)
class SvRates:
    year: int
    minijob_max: D  # bis hier Minijob, keine regulären AN-Beiträge
    midijob_max: D  # Übergangsbereich, abweichende Beitragsformel
    bbg_rv: D  # Beitragsbemessungsgrenze RV/AV (monatlich, West bzw. einheitlich)
    bbg_kv: D  # Beitragsbemessungsgrenze KV/PV (monatlich)
    vpg_kv: D  # Versicherungspflichtgrenze KV (monatlich)
    rv_an: D
    av_an: D
    kv_an_base: D  # AN-Anteil allgemeiner Beitragssatz
    kv_zusatz_range: tuple[D, D]  # plausible Zusatzbeiträge (gesamt, AN trägt die Hälfte)
    pv_an_rates: tuple[D, ...]  # zulässige AN-Sätze: kinderlos, 1 Kind, 2 … 5+ Kinder
    pv_sachsen_extra: D
    bbg_rv_ost: D | None = None  # bis 2024 abweichende BBG RV/AV Ost


def _pv(base: str) -> tuple[D, ...]:
    """AN-Sätze ab 07/2023: Basis, +0,6 kinderlos, −0,25 je Kind ab dem 2. (max. 4)."""
    b = D(base)
    return (b + D("0.006"), b) + tuple(b - D("0.0025") * k for k in range(1, 5))


RATES = {
    2024: SvRates(
        year=2024,
        minijob_max=D("538.00"),
        midijob_max=D("2000.00"),
        bbg_rv=D("7550.00"),
        bbg_rv_ost=D("7450.00"),
        bbg_kv=D("5175.00"),
        vpg_kv=D("5775.00"),
        rv_an=D("0.093"),
        av_an=D("0.013"),
        kv_an_base=D("0.073"),
        kv_zusatz_range=(D("0.000"), D("0.050")),
        pv_an_rates=_pv("0.017"),
        pv_sachsen_extra=D("0.005"),
    ),
    2025: SvRates(
        year=2025,
        minijob_max=D("556.00"),
        midijob_max=D("2000.00"),
        bbg_rv=D("8050.00"),
        bbg_kv=D("5512.50"),
        vpg_kv=D("6150.00"),
        rv_an=D("0.093"),
        av_an=D("0.013"),
        kv_an_base=D("0.073"),
        kv_zusatz_range=(D("0.000"), D("0.050")),
        pv_an_rates=_pv("0.018"),
        pv_sachsen_extra=D("0.005"),
    ),
    2026: SvRates(
        year=2026,
        minijob_max=D("603.00"),
        midijob_max=D("2000.00"),
        bbg_rv=D("8450.00"),
        bbg_kv=D("5812.50"),
        vpg_kv=D("6450.00"),
        rv_an=D("0.093"),
        av_an=D("0.013"),
        kv_an_base=D("0.073"),
        kv_zusatz_range=(D("0.000"), D("0.050")),
        pv_an_rates=_pv("0.018"),
        pv_sachsen_extra=D("0.005"),
    ),
}
