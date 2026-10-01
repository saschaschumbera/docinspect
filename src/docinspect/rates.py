"""Rechengrößen der Sozialversicherung (Arbeitnehmer-Anteile).

Quelle 2026: lohn-info.de/sozialversicherungsbeitraege2026.html,
bundesregierung.de (Beitragsbemessungsgrenzen 2026). Neue Jahre als
weiteren Eintrag in RATES ergänzen, nicht bestehende Werte ändern.
"""

from dataclasses import dataclass
from decimal import Decimal as D


@dataclass(frozen=True)
class SvRates:
    year: int
    minijob_max: D          # bis hier Minijob, keine regulären AN-Beiträge
    midijob_max: D          # Übergangsbereich, abweichende Beitragsformel
    bbg_rv: D               # Beitragsbemessungsgrenze RV/AV (monatlich)
    bbg_kv: D               # Beitragsbemessungsgrenze KV/PV (monatlich)
    vpg_kv: D               # Versicherungspflichtgrenze KV (monatlich)
    rv_an: D
    av_an: D
    kv_an_base: D           # AN-Anteil allgemeiner Beitragssatz
    kv_zusatz_range: tuple[D, D]  # plausible Zusatzbeiträge (gesamt, AN trägt die Hälfte)
    pv_an_rates: tuple[D, ...]    # zulässige AN-Sätze je Kinderzahl
    pv_sachsen_extra: D


RATES = {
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
        # kinderlos (1,8 + 0,6), 1 Kind, 2..5+ Kinder (je −0,25)
        pv_an_rates=(D("0.024"), D("0.018"), D("0.0155"), D("0.013"), D("0.0105"), D("0.008")),
        pv_sachsen_extra=D("0.005"),
    ),
}
