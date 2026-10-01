"""Deterministische Plausibilitätsregeln auf den Feldern einer Abrechnung.

Jede Regel liefert ein Finding mit Soll/Ist, damit jedes Urteil nachrechenbar
ist. "hard" = rechnerisch/formal unmöglich, "soft" = auffällig, manuell prüfen.
"""

import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .identifiers import steuer_id_valid, sv_matches_birth_date, sv_nummer_valid
from .lohnsteuer import official_tax
from .models import Finding, Payslip
from .rates import RATES, SvRates

TOL = Decimal("0.02")  # Rundungstoleranz in EUR


def _cents(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _eur(x: Decimal) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(x: Decimal) -> str:
    return f"{(x * 100).normalize():f}".replace(".", ",") + " %"


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= TOL


def arithmetic(p: Payslip) -> list[Finding]:
    deductions = p.lohnsteuer + p.soli + p.kirchensteuer + p.kv_an + p.pv_an + p.rv_an + p.av_an
    netto = p.brutto - deductions
    auszahlung = p.netto - p.sonstige_abzuege
    return [
        Finding(
            rule_id="ARITH_NETTO", severity="hard", passed=_close(netto, p.netto),
            message="Netto = Brutto − Steuern − SV-Beiträge",
            expected=_eur(netto), actual=_eur(p.netto),
        ),
        Finding(
            rule_id="ARITH_AUSZAHLUNG", severity="hard", passed=_close(auszahlung, p.auszahlung),
            message="Auszahlung = Netto − sonstige Abzüge",
            expected=_eur(auszahlung), actual=_eur(p.auszahlung),
        ),
    ]


def _age(birth: date, at: date) -> int:
    return at.year - birth.year - ((at.month, at.day) < (birth.month, birth.day))


def social_security(p: Payslip, r: SvRates) -> list[Finding]:
    # Beiträge bemessen sich am SV-Brutto (z. B. ohne Gehaltsumwandlung/bAV), falls ausgewiesen.
    sv_brutto = p.sv_brutto if p.sv_brutto is not None else p.brutto
    if sv_brutto <= r.minijob_max:
        return [Finding(rule_id="SV_SKIP", severity="info", passed=True,
                        message="Minijob: keine regulären AN-Beiträge, SV-Prüfung entfällt")]
    if sv_brutto <= r.midijob_max:
        return [Finding(rule_id="SV_SKIP", severity="info", passed=True,
                        message="Übergangsbereich (Midijob): abweichende Beitragsformel, SV-Prüfung entfällt")]

    # Bis 2024 eigene BBG Ost; das Bundesland ist auf Abrechnungen oft nicht ausgewiesen → beide zulassen.
    bases = sorted({min(sv_brutto, bbg) for bbg in (r.bbg_rv, r.bbg_rv_ost) if bbg is not None})
    rv = [_cents(b * r.rv_an) for b in bases]
    av = [_cents(b * r.av_an) for b in bases]
    base_txt = " / ".join(_eur(b) for b in bases)
    out = [
        Finding(rule_id="SV_RV", severity="hard", passed=any(_close(x, p.rv_an) for x in rv),
                message=f"RV-Beitrag = {_pct(r.rv_an)} von {base_txt}",
                expected=" / ".join(_eur(x) for x in rv), actual=_eur(p.rv_an)),
        Finding(rule_id="SV_AV", severity="hard", passed=any(_close(x, p.av_an) for x in av),
                message=f"AV-Beitrag = {_pct(r.av_an)} von {base_txt}",
                expected=" / ".join(_eur(x) for x in av), actual=_eur(p.av_an)),
    ]

    if p.kv_an == 0 and p.pv_an == 0:
        # Versicherungsfreiheit hängt am Jahresentgelt (inkl. Sonderzahlungen), nicht am Monat.
        annual = sv_brutto * 12
        if p.ytd_brutto is not None:
            annual = max(annual, p.ytd_brutto * 12 / p.period_month)
        out.append(Finding(
            rule_id="SV_KV_PRIVAT", severity="soft", passed=annual > r.vpg_kv * 12,
            message="Keine KV/PV-Abzüge: plausibel nur oberhalb der Jahresarbeitsentgeltgrenze (privat/freiwillig versichert)",
            expected=f"Jahresentgelt > {_eur(r.vpg_kv * 12)}", actual=f"≈ {_eur(_cents(annual))}",
        ))
        return out

    base_kv = min(sv_brutto, r.bbg_kv)
    zmin, zmax = r.kv_zusatz_range
    lo, hi = _cents(base_kv * (r.kv_an_base + zmin / 2)), _cents(base_kv * (r.kv_an_base + zmax / 2))
    out.append(Finding(
        rule_id="SV_KV", severity="hard", passed=lo - TOL <= p.kv_an <= hi + TOL,
        message=f"KV-Beitrag = {_pct(r.kv_an_base)} + halber Zusatzbeitrag ({_pct(zmin)} – {_pct(zmax)}) von {_eur(base_kv)}",
        expected=f"{_eur(lo)} – {_eur(hi)}", actual=_eur(p.kv_an),
    ))

    sachsen = p.bundesland.strip().lower() == "sachsen"
    extra = r.pv_sachsen_extra if sachsen else Decimal("0")
    rates = [rate + extra for rate in r.pv_an_rates]
    if p.pv_kinder is not None and p.birth_date is not None:
        period_start = date(p.period_year, p.period_month, 1)
        if p.pv_kinder == 0 and _age(p.birth_date, period_start) < 23:
            rates = [r.pv_an_rates[1] + extra]  # kein Kinderlosenzuschlag unter 23
        else:
            rates = [rates[min(p.pv_kinder, 5)]]
    candidates = [_cents(base_kv * rate) for rate in rates]
    out.append(Finding(
        rule_id="SV_PV", severity="hard", passed=any(_close(c, p.pv_an) for c in candidates),
        message="PV-Beitrag passt zu einem zulässigen AN-Satz (Kinderzahl" + (", Sachsen" if sachsen else "") + ")",
        expected=" / ".join(_eur(c) for c in candidates), actual=_eur(p.pv_an),
    ))
    return out


def identifiers(p: Payslip) -> list[Finding]:
    out = []
    if p.steuer_id:
        test_id = p.steuer_id.replace(" ", "").startswith("0")
        message = ("Steuer-ID beginnt mit 0: Test-/Musternummer, in echten Abrechnungen ausgeschlossen" if test_id
                   else "Steuer-ID: 11 Ziffern, Prüfziffer nach ISO 7064 MOD 11,10")
        out.append(Finding(rule_id="ID_STEUER", severity="hard", passed=steuer_id_valid(p.steuer_id),
                           message=message, actual=p.steuer_id))
    else:
        out.append(Finding(rule_id="ID_STEUER", severity="soft", passed=False, message="Steuer-ID fehlt"))

    if p.sv_nummer:
        valid = sv_nummer_valid(p.sv_nummer)
        out.append(Finding(rule_id="ID_SV", severity="hard", passed=valid,
                           message="SV-Nummer: Aufbau und Prüfziffer (DRV-Verfahren)", actual=p.sv_nummer))
        if valid and p.birth_date:
            out.append(Finding(rule_id="ID_SV_GEBURT", severity="soft",
                               passed=sv_matches_birth_date(p.sv_nummer, p.birth_date),
                               message="Geburtsdatum in der SV-Nummer stimmt mit dem angegebenen Geburtsdatum überein",
                               expected=p.birth_date.strftime("%d%m%y"), actual=p.sv_nummer[2:8]))
    else:
        out.append(Finding(rule_id="ID_SV", severity="soft", passed=False, message="SV-Nummer fehlt"))

    if not (p.employer_name.strip() and p.employer_address.strip()):
        out.append(Finding(rule_id="ID_ARBEITGEBER", severity="soft", passed=False,
                           message="Name und Anschrift des Arbeitgebers fehlen (Pflichtangabe nach § 108 GewO)"))

    if p.betriebsnummer is not None:
        out.append(Finding(rule_id="ID_BETRIEB", severity="soft",
                           passed=p.betriebsnummer.isdigit() and len(p.betriebsnummer) == 8,
                           message="Betriebsnummer: 8 Ziffern", actual=p.betriebsnummer))
    return out


def dates(p: Payslip) -> list[Finding]:
    start = date(p.period_year, p.period_month, 1)
    end = date(p.period_year, p.period_month, calendar.monthrange(p.period_year, p.period_month)[1])
    out = []
    if p.entry_date:
        out.append(Finding(rule_id="DATE_EINTRITT", severity="hard", passed=p.entry_date <= end,
                           message="Eintrittsdatum liegt nicht nach dem Abrechnungszeitraum",
                           expected=f"≤ {end:%d.%m.%Y}", actual=f"{p.entry_date:%d.%m.%Y}"))
    if p.issue_date:
        out.append(Finding(rule_id="DATE_ERSTELLT", severity="hard", passed=p.issue_date >= start,
                           message="Abrechnung wurde nicht vor Beginn des Abrechnungsmonats erstellt",
                           expected=f"≥ {start:%d.%m.%Y}", actual=f"{p.issue_date:%d.%m.%Y}"))
        out.append(Finding(rule_id="DATE_ERSTELLT_SPAET", severity="soft",
                           passed=p.issue_date <= end + timedelta(days=90),
                           message="Abrechnung wurde zeitnah erstellt (≤ 90 Tage nach Monatsende)",
                           expected=f"≤ {end + timedelta(days=90):%d.%m.%Y}", actual=f"{p.issue_date:%d.%m.%Y}"))
    return out


def year_to_date(p: Payslip) -> list[Finding]:
    if p.ytd_brutto is None:
        return [Finding(rule_id="YTD", severity="info", passed=True, message="Kein Jahresbrutto ausgewiesen")]
    first_month = 1
    if p.entry_date and p.entry_date.year == p.period_year:
        first_month = p.entry_date.month
    months = p.period_month - first_month + 1
    if months < 1:
        return []  # Eintritt nach Abrechnungsmonat, deckt DATE_EINTRITT ab

    # Jahreswerte weisen je nach Lohnprogramm Gesamt- oder nur SV-/Steuer-Brutto aus → beide Grundlagen zulassen.
    bases = [p.brutto] + ([p.sv_brutto] if p.sv_brutto is not None else [])
    low = min(bases)
    out = [Finding(rule_id="YTD_MIN", severity="hard", passed=p.ytd_brutto >= low - TOL,
                   message="Jahresbrutto ist mindestens so hoch wie das Monatsbrutto",
                   expected=f"≥ {_eur(low)}", actual=_eur(p.ytd_brutto))]
    if months == 1:
        out.append(Finding(rule_id="YTD_AVG", severity="soft", passed=any(_close(p.ytd_brutto, b) for b in bases),
                           message="Erster Monat im Jahr: Jahresbrutto = Monatsbrutto",
                           expected=" / ".join(_eur(b) for b in bases), actual=_eur(p.ytd_brutto)))
        return out

    avg = _cents(p.ytd_brutto / months)
    # Ein hochgesetztes Monatsbrutto liegt deutlich über dem Jahresschnitt. Verglichen
    # wird das laufende Brutto (ohne ausgewiesene Einmalzahlungen). Legitimer Grund
    # bleibt z. B. eine Gehaltserhöhung → nur "soft".
    currents = [b - p.einmalzahlungen for b in bases]
    out.append(Finding(rule_id="YTD_AVG", severity="soft",
                       passed=any(c <= avg * Decimal("1.10") and avg <= c * Decimal("1.60") for c in currents),
                       message=f"Laufendes Monatsbrutto passt zum Jahresdurchschnitt ({months} Monate, Toleranz +10 % / −60 %)",
                       expected=f"Ø {_eur(avg)}", actual=" / ".join(_eur(c) for c in currents)))
    return out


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
    return [Finding(
        rule_id="STEUER_LST", severity="soft",
        passed=any(abs(e - p.lohnsteuer) <= Decimal("1.00") for e in expected),
        message="Lohnsteuer entspricht dem amtlichen Programmablaufplan des BMF (Abweichung auch durch Freibetrag, "
                "Faktorverfahren oder einen nicht ausgewiesenen Lohnsteuer-Jahresausgleich möglich)",
        expected=" / ".join(_eur(e) for e in expected), actual=_eur(p.lohnsteuer),
    )]


# Banken verlangen in der Regel die Abrechnungen der letzten Monate.
MAX_AGE_DAYS = 92


def freshness(p: Payslip, as_of: date) -> list[Finding]:
    start = date(p.period_year, p.period_month, 1)
    end = date(p.period_year, p.period_month, calendar.monthrange(p.period_year, p.period_month)[1])
    return [
        Finding(rule_id="DATE_ZUKUNFT", severity="soft", passed=start <= as_of,
                message="Abrechnungsmonat liegt nicht in der Zukunft",
                expected=f"≤ {as_of:%m/%Y}", actual=f"{p.period_month:02d}/{p.period_year}"),
        Finding(rule_id="DATE_AKTUELL", severity="soft", passed=(as_of - end).days <= MAX_AGE_DAYS,
                message="Nachweis ist aktuell (Abrechnungsmonat höchstens rund drei Monate zurück)",
                expected=f"ab {as_of - timedelta(days=MAX_AGE_DAYS):%m/%Y}", actual=f"{p.period_month:02d}/{p.period_year}"),
    ]


def check_fields(p: Payslip, as_of: date | None = None) -> list[Finding]:
    findings = arithmetic(p) + identifiers(p) + dates(p) + year_to_date(p) + income_tax(p)
    if as_of is not None:
        findings += freshness(p, as_of)
    rates = RATES.get(p.period_year)
    if rates is None:
        findings.append(Finding(rule_id="SV_SKIP", severity="info", passed=True,
                                message=f"Keine Rechengrößen für {p.period_year} hinterlegt, SV-Prüfung entfällt"))
    else:
        findings += social_security(p, rates)
    return findings
