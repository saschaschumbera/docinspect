"""Befunde aus dem zweiten /code-review (high, Commit f5e3ae0) — je Befund ein Test, der ihn reproduziert.

Nummern entsprechen dem Review. Befund 1 (veralteter Extraktions-Cache) betrifft eval/run_eval.py
und ist dort behoben; 9 und 10 sind Aufräumhinweise ohne Fehlverhalten.
"""

from datetime import date
from decimal import Decimal as D
from random import Random

import pymupdf
import pytest
from test_lohnsteuer import _datev_a

from docinspect.forensics import DocumentView
from docinspect.forensics.provenance import authoring_tool
from docinspect.lohnsteuer import OfficialTax, official_tax
from docinspect.rules import freshness, income_tax
from docinspect.synth.calc import build, make_spec
from docinspect.synth.manipulate import hand_fake


def _flagged(creator: str, producer: str = "") -> bool:
    doc = pymupdf.open()
    doc.new_page()
    doc.set_metadata({"creator": creator, "producer": producer})
    return not authoring_tool(DocumentView(doc)).passed


# 2 — Regex trifft virtuelle Drucker und Wortanfänge
@pytest.mark.parametrize(
    "creator",
    [
        "CutePDF Writer",
        "Nitro PDF Creator",
        "Canvas Report Engine",
        "Calculation Service",
        "PDFCreator",
        "Pages Generator 2.1",
    ],
)
def test_02_print_drivers_and_word_prefixes_not_flagged(creator):
    assert not _flagged(creator)


@pytest.mark.parametrize(
    "creator, producer",
    [
        ("Writer", "LibreOffice 7.6"),
        ("Writer", ""),
        ("Calc", ""),
        ("Pages", "macOS Version 14.5 Quartz PDFContext"),
        ("Nitro Pro 13", ""),
        ("Nitro PDF Pro", ""),
        ("Canva", ""),
    ],
)
def test_02_office_tools_still_flagged(creator, producer):
    assert _flagged(creator, producer)


# 3 — ohne ausgewiesenes Steuer-Brutto wurde das volle Brutto versteuert (bAV-Entgeltumwandlung)
def test_03_tax_base_falls_back_to_sv_brutto():
    with_steuer_brutto = official_tax(_datev_a(), 2.0)
    without = official_tax(_datev_a(steuer_brutto=None), 2.0)
    assert isinstance(without, OfficialTax)
    assert without.lohnsteuer == with_steuer_brutto.lohnsteuer


# 4 — Altersentlastungsbetrag: am 1. Januar Geborene vollenden das 64. Lebensjahr am 31.12. des Vorjahres
#     und gehören damit zum selben Jahrgang (AJAHR) wie die im Vorjahr Geborenen
def test_04_born_jan_1_same_relief_as_previous_year():
    jan_1 = official_tax(_datev_a(birth_date=date(1961, 1, 1), period_month=6))
    dec_31 = official_tax(_datev_a(birth_date=date(1960, 12, 31), period_month=6))
    assert jan_1.lohnsteuer == dec_31.lohnsteuer


def test_04_born_jan_2_1961_not_yet_eligible_in_2025():
    young = _datev_a(birth_date=date(1961, 1, 2), period_month=6)
    old = _datev_a(birth_date=date(1961, 1, 1), period_month=6)
    assert official_tax(old).lohnsteuer < official_tax(young).lohnsteuer


# 5 — Dezember: ein ausgewiesener Lohnsteuer-Jahresausgleich erklärt die Abweichung (Entscheidung: auslesen
#     statt den Dezember pauschal auszunehmen — sonst rutschen handgerechnete Dezember-Fälschungen durch)
def test_05_printed_annual_adjustment_explains_deviation():
    assert income_tax(_datev_a(lst_jahresausgleich=D("150.00"), lohnsteuer=D("529.66")))[0].passed
    assert income_tax(_datev_a(lst_jahresausgleich=D("-150.00"), lohnsteuer=D("529.66")))[0].passed
    (finding,) = income_tax(_datev_a(lohnsteuer=D("529.66")))  # nicht ausgewiesen → GELB
    assert finding.severity == "soft" and not finding.passed


# 6 — Kinderfreibeträge im Generator: Steuerklasse I/II 0,5 je Kind
def test_06_generator_child_allowance_by_tax_class():
    rng = Random(0)
    spec = next(
        s
        for s in (make_spec(rng, "standard") for _ in range(500))
        if s.steuerklasse == 1 and s.kinder == 2 and s.kirche and not any(k != "Gehalt" for k, _ in s.lines)
    )
    p = build(spec)
    tax = official_tax(p, kinderfreibetraege=1.0)
    rate = D("0.08") if spec.bundesland in ("Bayern", "Baden-Württemberg") else D("0.09")
    assert p.kirchensteuer == (tax.kirchensteuer_basis * rate).quantize(D("0.01"))


# 7 — hand_fake: wer die Lohnsteuer hochskaliert, skaliert Soli und Kirchensteuer mit
def test_07_hand_fake_scales_all_taxes():
    rng = Random(0)
    spec = next(
        s
        for s in (make_spec(rng, "standard") for _ in range(500))
        if s.kirche and not any(k != "Gehalt" for k, _ in s.lines)
    )
    old = build(spec)
    fake = hand_fake(spec, Random(1))
    ratio = fake.brutto / old.brutto
    assert fake.kirchensteuer == (old.kirchensteuer * ratio).quantize(D("0.01"))


# 8 — Sollwert bei DATE_AKTUELL: „ab“ statt „nach“
def test_08_freshness_expected_text():
    (_, aktuell) = freshness(_datev_a(), date(2026, 3, 1))
    assert aktuell.expected.startswith("ab ")


# Beim Eval-Neulauf gefunden: Platzhalter-Nummern hingen vom Hash-Seed des Prozesses ab
# (gleich lange Namensteile in Mengen-Reihenfolge) — der Text an die KI war nicht reproduzierbar.
def test_placeholders_independent_of_hash_seed():
    import os
    import subprocess
    import sys

    code = (
        "from docinspect.pseudonymize import pseudonymize;"
        "print(pseudonymize('Name Anna Berg, Berg Anna', ['Anna Berg']).text)"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "PYTHONHASHSEED": str(seed), "PYTHONPATH": "src"},
        ).stdout
        for seed in range(1, 9)
    }
    assert len(outputs) == 1
