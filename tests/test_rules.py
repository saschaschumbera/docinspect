from datetime import date
from decimal import Decimal as D
from random import Random

import pytest

from docinspect.engine import check
from docinspect.rules import check_fields
from docinspect.synth.calc import build, make_spec


def _failed(p):
    return {f.rule_id for f in check_fields(p) if not f.passed}


@pytest.fixture
def slip():
    rng = Random(1)
    p = build(make_spec(rng, "standard"))
    return p.model_copy(update={"bundesland": "Hessen"})


def test_generated_payslips_pass_all_rules():
    rng = Random(7)
    for profile in [
        "standard",
        "entry_this_year",
        "bonus_earlier",
        "bonus_this_month",
        "pkv",
        "sachsen",
        "raise_small",
    ]:
        for _ in range(10):
            p = build(make_spec(rng, profile))
            assert check(p).verdict == "GREEN", (profile, _failed(p))


def test_netto_mismatch_is_hard(slip):
    p = slip.model_copy(update={"netto": slip.netto + D("100")})
    assert "ARITH_NETTO" in _failed(p)
    assert check(p).verdict == "RED"


def test_raised_brutto_breaks_social_security(slip):
    d = D("1000")
    p = slip.model_copy(update={"brutto": slip.brutto + d, "netto": slip.netto + d, "auszahlung": slip.auszahlung + d})
    failed = _failed(p)
    assert "ARITH_NETTO" not in failed
    if slip.brutto < D("8450"):
        assert {"SV_RV", "SV_AV"} <= failed


def test_midijob_skips_social_security(slip):
    p = slip.model_copy(
        update={"brutto": D("1500.00"), "rv_an": D("0"), "av_an": D("0"), "kv_an": D("1"), "pv_an": D("1")}
    )
    findings = [f for f in check_fields(p) if f.rule_id.startswith("SV_")]
    assert [f.rule_id for f in findings] == ["SV_SKIP"]


def test_contributions_capped_at_bbg(slip):
    p = slip.model_copy(update={"brutto": D("12000.00"), "rv_an": D("785.85"), "av_an": D("109.85")})
    failed = _failed(p)
    assert "SV_RV" not in failed and "SV_AV" not in failed


def test_pv_childless_surcharge_requires_age_23(slip):
    base = min(slip.brutto, D("5812.50"))
    young = slip.model_copy(
        update={"pv_kinder": 0, "birth_date": date(2005, 1, 1), "pv_an": (base * D("0.018")).quantize(D("0.01"))}
    )
    assert "SV_PV" not in _failed(young)
    old = young.model_copy(update={"birth_date": date(1980, 1, 1)})
    assert "SV_PV" in _failed(old)


def test_pkv_only_above_compulsory_limit(slip):
    low = slip.model_copy(update={"brutto": D("4000"), "kv_an": D("0"), "pv_an": D("0"), "ytd_brutto": None})
    assert "SV_KV_PRIVAT" in _failed(low)
    high = slip.model_copy(update={"brutto": D("7000"), "kv_an": D("0"), "pv_an": D("0")})
    assert "SV_KV_PRIVAT" not in _failed(high)
    # Jahresentgelt mit Sonderzahlungen über der Grenze, Monat darunter → freiwillig versichert plausibel
    freiwillig = low.model_copy(update={"brutto": D("5800"), "period_month": 12, "ytd_brutto": D("80000")})
    assert "SV_KV_PRIVAT" not in _failed(freiwillig)


def test_entry_after_period(slip):
    p = slip.model_copy(update={"period_month": 3, "entry_date": date(2026, 4, 1)})
    assert "DATE_EINTRITT" in _failed(p)


def test_ytd_below_monthly_brutto_is_hard(slip):
    p = slip.model_copy(update={"ytd_brutto": slip.brutto - D("1")})
    assert "YTD_MIN" in _failed(p)


def test_one_off_payment_does_not_trigger_ytd(slip):
    bonus = D("2000")
    p = slip.model_copy(
        update={"brutto": slip.brutto + bonus, "einmalzahlungen": bonus, "ytd_brutto": slip.ytd_brutto + bonus}
    )
    assert "YTD_AVG" not in _failed(p)
    assert "YTD_AVG" in _failed(p.model_copy(update={"einmalzahlungen": D("0")}))
