"""Erzeugt korrekt berechnete, synthetische Abrechnungen (Ground Truth fürs Eval).

SV-Beiträge und Lohnsteuer sind exakt (Lohnsteuer nach dem amtlichen Programmablaufplan);
nur bei Einmalzahlung im Monat oder privater Krankenversicherung wird die Lohnsteuer
angenähert — diese Fälle prüft die Lohnsteuer-Regel ohnehin nicht.
"""

from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from random import Random

from ..identifiers import steuer_id_check_digit, sv_check_digit
from ..lohnsteuer import OfficialTax, official_tax
from ..models import Payslip
from ..rates import RATES

D = Decimal
YEAR = 2026

FIRMS = [
    ("Nordwerk Logistik GmbH", "Hafenweg 14, 47119 Duisburg"),
    ("Brennecke Maschinenbau AG", "Industriestraße 3, 33602 Bielefeld"),
    ("Talblick Pflegedienste gGmbH", "Am Kirchberg 7, 01067 Dresden"),
    ("Kessler & Voss Steuerberatung", "Königsallee 88, 40212 Düsseldorf"),
    ("Rheinauen Software GmbH", "Zollhof 2, 40221 Düsseldorf"),
    ("Albrecht Bau GmbH & Co. KG", "Gewerbepark 21, 80939 München"),
    ("Lindner Einzelhandel GmbH", "Marktplatz 5, 70173 Stuttgart"),
]
FIRST = ["Anna", "Jonas", "Leonie", "Murat", "Sophie", "Lukas", "Elena", "Felix", "Katrin", "Daniel"]
LAST = ["Becker", "Hoffmann", "Yilmaz", "Schulz", "Wagner", "Krause", "Nowak", "Richter", "Brandt", "Vogel"]
STATES = ["Nordrhein-Westfalen", "Bayern", "Baden-Württemberg", "Niedersachsen", "Hessen", "Sachsen"]

PROFILES = ["standard", "standard", "entry_this_year", "raise_small", "raise_large",
            "bonus_earlier", "bonus_this_month", "pkv", "sachsen", "standard"]


@dataclass
class Spec:
    firm: tuple[str, str]
    name: str
    birth: date
    steuerklasse: int
    kinder: int
    kirche: bool
    bundesland: str
    zusatz: Decimal
    pkv: bool
    month: int
    entry: date
    history: list[Decimal]          # Monatsbrutto vom ersten Monat im Jahr bis zum Abrechnungsmonat
    sonstige: Decimal
    issue: date
    steuer_id: str
    sv_nummer: str
    betriebsnummer: str
    profile: str
    lines: list[tuple[str, Decimal]] = field(default_factory=list)


def _cents(x: Decimal) -> Decimal:
    return x.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def _income_tax_year(zve: Decimal) -> Decimal:
    # Näherung: Grundfreibetrag, linear-progressive Zone bis 42 %.
    g, top = D("12348"), D("68480")
    if zve <= g:
        return D(0)
    x = min(zve, top) - g
    tax = D("0.14") * x + D("0.14") * x * x / (top - g)
    if zve > top:
        tax += D("0.42") * (zve - top)
    return tax


def approx_lohnsteuer(brutto: Decimal, steuerklasse: int) -> Decimal:
    annual = brutto * 12
    zve = annual - D("1230") - annual * D("0.11")
    if steuerklasse == 2:
        zve -= D("4260")
    if steuerklasse == 3:
        tax = 2 * _income_tax_year(zve / 2)
    elif steuerklasse == 5:
        tax = _income_tax_year(zve) * D("1.45")
    else:
        tax = _income_tax_year(zve)
    return _cents(max(tax, D(0)) / 12)


def build(spec: Spec) -> Payslip:
    r = RATES[YEAR]
    brutto = spec.history[-1]
    base_rv, base_kv = min(brutto, r.bbg_rv), min(brutto, r.bbg_kv)
    rv, av = _cents(base_rv * r.rv_an), _cents(base_rv * r.av_an)
    if spec.pkv:
        kv = pv = D(0)
    else:
        kv = _cents(base_kv * (r.kv_an_base + spec.zusatz / 2))
        extra = r.pv_sachsen_extra if spec.bundesland == "Sachsen" else D(0)
        pv = _cents(base_kv * (r.pv_an_rates[min(spec.kinder, 5)] + extra))
    kist_rate = D("0.08") if spec.bundesland in ("Bayern", "Baden-Württemberg") else D("0.09")
    einmal = sum((v for k, v in spec.lines if k != "Gehalt"), D(0))
    draft = Payslip(
        employer_name="", employer_address="", employee_name="", steuerklasse=spec.steuerklasse,
        period_month=spec.month, period_year=YEAR, birth_date=spec.birth, bundesland=spec.bundesland,
        brutto=brutto, einmalzahlungen=einmal, kv_an=kv, pv_an=pv, rv_an=rv, av_an=av, netto=D(0), auszahlung=D(0))
    # Kinderfreibetrags-Zähler: 0,5 je Kind in Steuerklasse I/II, 1,0 bei Ehepaaren (III/IV), keiner in V/VI
    zkf = {1: 0.5, 2: 0.5, 3: 1.0, 4: 1.0}.get(spec.steuerklasse, 0.0) * spec.kinder
    tax = official_tax(draft, kinderfreibetraege=zkf)
    if isinstance(tax, OfficialTax):  # amtlicher Programmablaufplan
        lst, soli, kist = tax.lohnsteuer, tax.soli, _cents(tax.kirchensteuer_basis * kist_rate) if spec.kirche else D(0)
    else:  # Einmalzahlung im Monat / privat versichert: Näherung (die Regel prüft diese Fälle nicht)
        lst = approx_lohnsteuer(brutto, spec.steuerklasse)
        soli = _cents(lst * D("0.055")) if lst * 12 > D("20350") else D(0)
        kist = _cents(lst * kist_rate) if spec.kirche else D(0)
    netto = brutto - (lst + soli + kist + kv + pv + rv + av)
    return Payslip(
        employer_name=spec.firm[0], employer_address=spec.firm[1], betriebsnummer=spec.betriebsnummer,
        employee_name=spec.name, birth_date=spec.birth, sv_nummer=spec.sv_nummer, steuer_id=spec.steuer_id,
        steuerklasse=spec.steuerklasse, pv_kinder=spec.kinder, bundesland=spec.bundesland,
        period_month=spec.month, period_year=YEAR, issue_date=spec.issue, entry_date=spec.entry,
        brutto=brutto, einmalzahlungen=einmal, lohnsteuer=lst, soli=soli, kirchensteuer=kist, kv_an=kv, pv_an=pv, rv_an=rv, av_an=av,
        netto=netto, sonstige_abzuege=spec.sonstige, auszahlung=netto - spec.sonstige,
        ytd_brutto=sum(spec.history, D(0)),
    )


def make_steuer_id(rng: Random) -> str:
    first10 = str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(9))
    return first10 + str(steuer_id_check_digit(first10))


def make_sv_nummer(rng: Random, birth: date, surname: str) -> str:
    first11 = f"{rng.choice([12, 13, 15, 25, 28, 53, 65]):02d}{birth:%d%m%y}{surname[0].upper()}{rng.randint(0, 99):02d}"
    return first11 + str(sv_check_digit(first11))


def make_spec(rng: Random, profile: str) -> Spec:
    month = rng.randint(2, 12)
    first, last = rng.choice(FIRST), rng.choice(LAST)
    birth = date(rng.randint(1966, 2001), rng.randint(1, 12), rng.randint(1, 28))
    kinder = rng.choice([0, 0, 1, 2, 3])
    state = "Sachsen" if profile == "sachsen" else rng.choice(STATES[:-1])

    # Bonus im Monat: Gesamtbrutto unter der BBG halten (sonst anteilige JBBG-Berechnung für Einmalzahlungen).
    low, high = {"pkv": (6700, 9500), "bonus_this_month": (2300, 3200)}.get(profile, (2300, 9400))
    salary = D(rng.randrange(low, high, 25))
    first_month = 1
    if profile == "entry_this_year":
        first_month = rng.randint(1, month)
        entry = date(YEAR, first_month, 1)
    else:
        entry = date(rng.randint(2008, 2024), rng.randint(1, 12), 1)

    history = [salary] * (month - first_month + 1)
    lines = [("Gehalt", salary)]
    if profile in ("raise_small", "raise_large") and len(history) > 1:
        factor = D("1.03") if profile == "raise_small" else D("1.18")
        old = _cents(salary / factor)
        cut = rng.randint(1, len(history) - 1)
        history = [old] * cut + [salary] * (len(history) - cut)
    if profile == "bonus_earlier" and len(history) > 1:
        history[0] += _cents(salary * D("0.5"))
    if profile == "bonus_this_month":
        bonus = _cents(salary * D("0.8"))
        history[-1] += bonus
        lines.append(("Einmalzahlung", bonus))

    return Spec(
        firm=rng.choice(FIRMS), name=f"{first} {last}", birth=birth,
        steuerklasse=rng.choice([1, 1, 1, 3, 4] + ([2] if kinder else [])), kinder=kinder,
        kirche=rng.random() < 0.45, bundesland=state, zusatz=rng.choice([D("0.0218"), D("0.029"), D("0.031"), D("0.034")]),
        pkv=profile == "pkv", month=month, entry=entry, history=history,
        sonstige=rng.choice([D(0), D(0), D("40.00"), D("26.59")]),
        issue=date(YEAR, month, rng.randint(22, 28)),
        steuer_id=make_steuer_id(rng), sv_nummer=make_sv_nummer(rng, birth, last),
        betriebsnummer=f"{rng.randint(10_000_000, 99_999_999)}", profile=profile, lines=lines,
    )


def with_history(spec: Spec, history: list[Decimal]) -> Spec:
    lines = [("Gehalt", history[-1])] if len(spec.lines) == 1 else spec.lines
    return replace(spec, history=history, lines=lines)
