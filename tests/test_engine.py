from random import Random

from docinspect.engine import check_extracted
from docinspect.synth.calc import build, make_spec
from docinspect.synth.render import de_amount, render


def _raw_from(p):
    """Rohwerte so, wie eine fehlerfreie Extraktion sie liefern würde."""
    amount = lambda x: de_amount(x)  # noqa: E731
    return {
        "employer_name": p.employer_name, "employer_address": p.employer_address, "betriebsnummer": p.betriebsnummer,
        "employee_name": p.employee_name, "birth_date": p.birth_date.strftime("%d.%m.%Y"),
        "sv_nummer": p.sv_nummer, "steuer_id": p.steuer_id, "steuerklasse": p.steuerklasse,
        "pv_kinder": p.pv_kinder, "bundesland": p.bundesland, "period_month": p.period_month,
        "period_year": p.period_year, "issue_date": p.issue_date.strftime("%d.%m.%Y"),
        "entry_date": p.entry_date.strftime("%d.%m.%Y"), "brutto": amount(p.brutto), "einmalzahlungen": [],
        "sv_brutto": None, "lohnsteuer": amount(p.lohnsteuer), "soli": amount(p.soli),
        "kirchensteuer": amount(p.kirchensteuer), "kv_an": amount(p.kv_an), "pv_an": amount(p.pv_an),
        "rv_an": amount(p.rv_an), "av_an": amount(p.av_an), "netto": amount(p.netto),
        "netto_posten": [{"bezeichnung": "VWL", "betrag": amount(p.sonstige_abzuege), "art": "abzug"}]
        if p.sonstige_abzuege else [],
        "auszahlung": amount(p.auszahlung), "ytd_brutto": amount(p.ytd_brutto),
    }


def test_correct_extraction_is_green(tmp_path):
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    _, report = check_extracted(_raw_from(p), pdf)
    assert report.verdict == "GREEN", [f for f in report.failed]


def test_misread_value_never_causes_red(tmp_path):
    """Ein Lesefehler der KI (Wert steht nicht im Dokument) darf nur GELB auslösen."""
    spec = make_spec(Random(11), "standard")
    p = build(spec)
    pdf = tmp_path / "a.pdf"
    render(p, pdf, "modern", spec.lines)
    raw = _raw_from(p) | {"kv_an": "999,99"}  # halluzinierter Wert
    _, report = check_extracted(raw, pdf)
    failed = {f.rule_id: f for f in report.failed}
    assert report.verdict == "YELLOW"
    assert failed["ARITH_NETTO"].severity == "soft" and "nicht belegtem Wert" in failed["ARITH_NETTO"].message
    assert "EXTRAKT_BELEGT" in failed
