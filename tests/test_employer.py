from docinspect import employer
from docinspect.employer import check_employer, name_tokens


def test_name_tokens_drop_legal_forms():
    assert name_tokens("Bank11 für Privatkunden und Handel GmbH")[0] == "bank11"
    assert name_tokens("bofrost* Dienstleistungs GmbH & Co. KG")[0] == "bofrost"
    assert name_tokens("DATEV eG") == ["datev"]


def _fake_search(result):
    return lambda *args, **kwargs: result


def test_found_with_verifiable_source(monkeypatch):
    monkeypatch.setattr(
        employer,
        "run_codex",
        _fake_search(
            {
                "exists": "yes",
                "address_issue": None,
                "notes": "",
                "evidence": [{"url": "https://example.org/a", "source": "company_website"}],
            }
        ),
    )
    monkeypatch.setattr(employer, "_page_mentions", lambda url, tokens: True)
    findings = check_employer("Bank11 GmbH", "Neuss")
    assert [f.passed for f in findings] == [True]


def test_invented_urls_do_not_count(monkeypatch):
    monkeypatch.setattr(
        employer,
        "run_codex",
        _fake_search(
            {
                "exists": "yes",
                "address_issue": None,
                "notes": "",
                "evidence": [{"url": "https://example.org/erfunden", "source": "kununu"}],
            }
        ),
    )
    monkeypatch.setattr(employer, "_page_mentions", lambda url, tokens: False)
    (finding,) = check_employer("Bank11 GmbH", "Neuss")
    assert not finding.passed and finding.severity == "soft"


def test_not_found_and_address_issue_are_soft(monkeypatch):
    monkeypatch.setattr(
        employer,
        "run_codex",
        _fake_search(
            {
                "exists": "no",
                "evidence": [],
                "notes": "nichts gefunden",
                "address_issue": "PLZ 01067 passt nicht zu Am Kirchberg (01157)",
            }
        ),
    )
    findings = check_employer("Talblick Pflegedienste gGmbH", "Am Kirchberg 7, 01067 Dresden")
    assert {f.rule_id for f in findings} == {"AG_EXISTENZ", "AG_ADRESSE"}
    assert all(not f.passed and f.severity == "soft" for f in findings)
