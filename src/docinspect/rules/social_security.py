"""Sozialversicherung: Renten-, Arbeitslosen-, Kranken- und Pflegeversicherung des Arbeitnehmers."""

from datetime import date
from decimal import Decimal

from ..models import Finding, Payslip
from ..rates import SvRates
from .money import TOL, cents, close, eur, pct


def _age(birth: date, at: date) -> int:
    return at.year - birth.year - ((at.month, at.day) < (birth.month, birth.day))


def _skip(message: str) -> list[Finding]:
    return [Finding(rule_id="SV_SKIP", severity="info", passed=True, message=message)]


def _pension_and_unemployment(p: Payslip, r: SvRates, sv_brutto: Decimal) -> list[Finding]:
    # Bis 2024 eigene BBG Ost; das Bundesland ist auf Abrechnungen oft nicht ausgewiesen → beide zulassen.
    bases = sorted({min(sv_brutto, bbg) for bbg in (r.bbg_rv, r.bbg_rv_ost) if bbg is not None})
    rv = [cents(b * r.rv_an) for b in bases]
    av = [cents(b * r.av_an) for b in bases]
    base_txt = " / ".join(eur(b) for b in bases)
    return [
        Finding(
            rule_id="SV_RV",
            severity="hard",
            passed=any(close(x, p.rv_an) for x in rv),
            message=f"RV-Beitrag = {pct(r.rv_an)} von {base_txt}",
            expected=" / ".join(eur(x) for x in rv),
            actual=eur(p.rv_an),
        ),
        Finding(
            rule_id="SV_AV",
            severity="hard",
            passed=any(close(x, p.av_an) for x in av),
            message=f"AV-Beitrag = {pct(r.av_an)} von {base_txt}",
            expected=" / ".join(eur(x) for x in av),
            actual=eur(p.av_an),
        ),
    ]


def _private_insurance(p: Payslip, r: SvRates, sv_brutto: Decimal) -> Finding:
    # Versicherungsfreiheit hängt am Jahresentgelt (inkl. Sonderzahlungen), nicht am Monat.
    annual = sv_brutto * 12
    if p.ytd_brutto is not None:
        annual = max(annual, p.ytd_brutto * 12 / p.period_month)
    return Finding(
        rule_id="SV_KV_PRIVAT",
        severity="soft",
        passed=annual > r.vpg_kv * 12,
        message="Keine KV/PV-Abzüge: plausibel nur oberhalb der Jahresarbeitsentgeltgrenze "
        "(privat/freiwillig versichert)",
        expected=f"Jahresentgelt > {eur(r.vpg_kv * 12)}",
        actual=f"≈ {eur(cents(annual))}",
    )


def _health(p: Payslip, r: SvRates, base_kv: Decimal) -> Finding:
    zmin, zmax = r.kv_zusatz_range
    lo, hi = cents(base_kv * (r.kv_an_base + zmin / 2)), cents(base_kv * (r.kv_an_base + zmax / 2))
    return Finding(
        rule_id="SV_KV",
        severity="hard",
        passed=lo - TOL <= p.kv_an <= hi + TOL,
        message=f"KV-Beitrag = {pct(r.kv_an_base)} + halber Zusatzbeitrag ({pct(zmin)} – {pct(zmax)}) "
        f"von {eur(base_kv)}",
        expected=f"{eur(lo)} – {eur(hi)}",
        actual=eur(p.kv_an),
    )


def _care(p: Payslip, r: SvRates, base_kv: Decimal) -> Finding:
    sachsen = p.bundesland.strip().lower() == "sachsen"
    extra = r.pv_sachsen_extra if sachsen else Decimal("0")
    rates = [rate + extra for rate in r.pv_an_rates]
    if p.pv_kinder is not None and p.birth_date is not None:
        period_start = date(p.period_year, p.period_month, 1)
        if p.pv_kinder == 0 and _age(p.birth_date, period_start) < 23:
            rates = [r.pv_an_rates[1] + extra]  # kein Kinderlosenzuschlag unter 23
        else:
            rates = [rates[min(p.pv_kinder, 5)]]
    candidates = [cents(base_kv * rate) for rate in rates]
    return Finding(
        rule_id="SV_PV",
        severity="hard",
        passed=any(close(c, p.pv_an) for c in candidates),
        message="PV-Beitrag passt zu einem zulässigen AN-Satz (Kinderzahl" + (", Sachsen" if sachsen else "") + ")",
        expected=" / ".join(eur(c) for c in candidates),
        actual=eur(p.pv_an),
    )


def social_security(p: Payslip, r: SvRates) -> list[Finding]:
    # Beiträge bemessen sich am SV-Brutto (z. B. ohne Gehaltsumwandlung/bAV), falls ausgewiesen.
    sv_brutto = p.sv_brutto if p.sv_brutto is not None else p.brutto
    if sv_brutto <= r.minijob_max:
        return _skip("Minijob: keine regulären AN-Beiträge, SV-Prüfung entfällt")
    if sv_brutto <= r.midijob_max:
        return _skip("Übergangsbereich (Midijob): abweichende Beitragsformel, SV-Prüfung entfällt")
    out = _pension_and_unemployment(p, r, sv_brutto)
    if p.kv_an == 0 and p.pv_an == 0:
        return out + [_private_insurance(p, r, sv_brutto)]
    base_kv = min(sv_brutto, r.bbg_kv)
    return out + [_health(p, r, base_kv), _care(p, r, base_kv)]
