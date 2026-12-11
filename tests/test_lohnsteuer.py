"""Lohnsteuer nach dem amtlichen Programmablaufplan, Aktualität des Nachweises, Herkunft der Datei."""

from datetime import date
from decimal import Decimal as D
from random import Random

import pymupdf
import pytest

from docinspect.forensics import analyze_pdf
from docinspect.lohnsteuer import OfficialTax, official_tax
from docinspect.models import Payslip
from docinspect.pap.lst2025_1 import Lohnsteuer2025_1
from docinspect.rules import check_fields, freshness, income_tax
from docinspect.synth.calc import build, make_spec
from docinspect.synth.manipulate import hand_fake
from docinspect.synth.render import render


def _datev_a(**update) -> Payslip:
    """DATEV-Musterauswertung 12/2025 (LNGN16, öffentlich), Seite 2: StKl 4, 2 Kinder (PV 1,55 %), TK 17,05 %."""
    p = Payslip(
        employer_name="X",
        employer_address="Y",
        employee_name="Z",
        steuerklasse=4,
        period_month=12,
        period_year=2025,
        birth_date=date(1974, 10, 1),
        bundesland="Bayern",
        brutto=D("4600.00"),
        sv_brutto=D("4515.00"),
        steuer_brutto=D("4515.00"),
        lohnsteuer=D("679.40"),
        kirchensteuer=D("20.00"),
        kv_an=D("384.91"),
        pv_an=D("69.98"),
        rv_an=D("419.90"),
        av_an=D("58.70"),
        netto=D("2967.11"),
        auszahlung=D("2882.11"),
    )
    return p.model_copy(update=update)


def test_official_tax_matches_real_datev_payslip():
    """DATEV druckt 679,40 € — inkl. ausgewiesenem Lohnsteuer-Jahresausgleich von 0,26 €."""
    tax = official_tax(_datev_a(), kinderfreibetraege=2.0)
    assert isinstance(tax, OfficialTax)
    assert tax.lohnsteuer - D("0.26") == D("679.40")
    # Kirchensteuer: Bemessungsgrundlage × 8 % (Bayern) − ausgewiesener Ausgleich 14,43 € = 20,00 €
    assert (tax.kirchensteuer_basis * D("0.08")).quantize(D("0.01")) - D("14.43") == D("20.00")


def test_pap_matches_second_datev_payslip():
    """DATEV-Musterauswertung 12/2025 (öffentlich), Seite 3: freiwillig versichert, 1.058,58 € centgenau."""
    calc = Lohnsteuer2025_1()
    for setter, value in [
        ("setLzz", 2),
        ("setRe4", 582680),
        ("setStkl", 4),
        ("setF", 1.0),
        ("setKvz", 2.45),
        ("setPva", 0),
        ("setPvz", 0),
        ("setPvs", 0),
        ("setKrv", 0),
        ("setPkv", 0),
    ]:
        getattr(calc, setter)(value)
    calc.MAIN()
    assert calc.getLstlzz() == 105858


def test_rule_flags_hand_calculated_tax():
    rng = Random(3)
    spec = make_spec(rng, "standard")
    fake = hand_fake(spec, rng)
    assert income_tax(build(spec))[0].passed  # echte Abrechnung: amtlich korrekt
    finding = income_tax(fake)[0]
    assert finding.severity == "soft" and not finding.passed


@pytest.mark.parametrize(
    "update, reason",
    [
        ({"period_year": 2024}, "Programmablaufplan"),
        ({"einmalzahlungen": D("500")}, "Einmalzahlung"),
        ({"kv_an": D("0"), "pv_an": D("0")}, "versichert"),
        ({"brutto": D("1500"), "sv_brutto": D("1500")}, "Midijob"),
    ],
)
def test_not_computable_cases_are_info_only(update, reason):
    (finding,) = income_tax(_datev_a(**update))
    assert finding.severity == "info" and reason in finding.message


def test_freshness():
    p = _datev_a()  # Abrechnungsmonat 12/2025
    by_rule = lambda as_of: {f.rule_id: f.passed for f in freshness(p, as_of)}  # noqa: E731
    assert by_rule(date(2026, 1, 20)) == {"DATE_ZUKUNFT": True, "DATE_AKTUELL": True}
    assert by_rule(date(2026, 6, 1))["DATE_AKTUELL"] is False  # über drei Monate alt
    assert by_rule(date(2025, 11, 1))["DATE_ZUKUNFT"] is False  # Monat liegt in der Zukunft
    assert not any(f.rule_id.startswith("DATE_ZU") or f.rule_id == "DATE_AKTUELL" for f in check_fields(p))


@pytest.mark.parametrize(
    "creator, producer, flagged",
    [
        ("Microsoft® Word für Microsoft 365", "Microsoft® Word für Microsoft 365", True),
        ("Writer", "LibreOffice 25.2.3.2", True),
        ("Canva", "Canva", True),
        ("", "iLovePDF", True),
        ("", "Microsoft: Print To PDF", False),  # Druckertreiber — Lohnprogramme drucken so
        ("PDF24 Creator", "GPL Ghostscript 9.27", False),
        ("JasperReports Library", "iText 2.1.7", False),  # Programmbibliothek
        ("(unspecified)", "ReportLab PDF Library", False),
    ],
)
def test_authoring_tool(tmp_path, creator, producer, flagged):
    spec = make_spec(Random(11), "standard")
    path = tmp_path / "a.pdf"
    render(build(spec), path, "modern", spec.lines)
    doc = pymupdf.open(path)
    doc.set_metadata({**doc.metadata, "creator": creator, "producer": producer})
    doc.save(tmp_path / "b.pdf")
    finding = next(f for f in analyze_pdf(tmp_path / "b.pdf") if f.rule_id == "PDF_ERZEUGER")
    assert (not finding.passed) is flagged
