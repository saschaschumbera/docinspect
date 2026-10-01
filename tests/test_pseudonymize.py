import pytest

from docinspect.pseudonymize import PseudonymizationError, pseudonymize

DOC = """Rheinauen Software GmbH  Zollhof 2, 40221 Düsseldorf
Name  Elena Brandt  Geburtsdatum  19.07.1982
Versicherungsnummer  28190782B513  Steuer-ID  77273177842
Anschrift  Virnsberger Str. 63, 90431 Nürnberg
Konto DE03 7601 0085 0004 0XXX XX
Gesamtbrutto  8.925,00  Lohnsteuer  2.206,06
Brandt, Elena — Eintritt 01.01.2026"""


def test_personal_data_is_replaced_and_amounts_stay():
    p = pseudonymize(DOC, ["Elena Brandt"])
    for secret in ["Elena", "Brandt", "19.07.1982", "28190782B513", "77273177842", "Virnsberger Str. 63", "DE03 7601"]:
        assert secret not in p.text, secret
    assert "8.925,00" in p.text and "2.206,06" in p.text  # Beträge bleiben für die Extraktion lesbar
    assert "Gesamtbrutto" in p.text


def test_restore_is_exact_and_nested():
    p = pseudonymize(DOC, ["Elena Brandt"])
    sv_token = next(t for t, v in p.mapping.items() if v == "28190782B513")
    name_tokens = [t for t, v in p.mapping.items() if v in ("Elena", "Brandt")]
    raw = {"sv_nummer": sv_token, "employee_name": " ".join(name_tokens), "netto_posten": [{"betrag": "40,00"}]}
    restored = p.restore(raw)
    assert restored["sv_nummer"] == "28190782B513"
    assert set(restored["employee_name"].split()) == {"Elena", "Brandt"}
    assert restored["netto_posten"] == [{"betrag": "40,00"}]


def test_amounts_without_comma_survive():
    """DATEV druckt Beträge ohne Komma; sie dürfen nicht als Kennung oder Ort ersetzt werden."""
    text = "00001 011074 4 20 rk 30\nL 4.51500 67940 2000 699,40\n58000 KV-Beitrag 90400 RV-Beitrag"
    p = pseudonymize(text, ["Robert Wichtig"])
    for kept in ["00001 011074", "4.51500", "67940", "58000", "90400"]:
        assert kept in p.text, kept


def test_placeholder_label_only_when_checksum_proves_it():
    p = pseudonymize("Steuer-ID 86095742719  St.-Tg. 30 270 270 540  SV 10010490A443", ["Elena Brandt"])
    labels = {v: t.split("_")[0].strip("[") for t, v in p.mapping.items()}
    assert labels["86095742719"] == "STEUERID"
    assert labels["30 270 270 540"] == "ID"      # sieht aus wie eine Steuer-ID, Prüfziffer falsch
    assert labels["10010490A443"] == "SVNR"


def test_same_value_gets_same_token():
    p = pseudonymize(DOC, ["Elena Brandt"])
    assert p.text.count(next(t for t, v in p.mapping.items() if v == "Brandt")) == 2


def test_without_name_nothing_is_processed():
    with pytest.raises(PseudonymizationError):
        pseudonymize(DOC, [])


def test_fail_closed_on_leftovers(monkeypatch):
    from docinspect import pseudonymize as mod
    # Ersetzungsregel für Steuer-IDs "fällt aus" → Restprüfung muss den Versand verhindern
    monkeypatch.setattr(mod, "_PATTERNS", [k for k in mod._PATTERNS if k[0] != "STEUERID"])
    with pytest.raises(PseudonymizationError):
        mod.pseudonymize("Steuer-ID 77273177842", ["Elena Brandt"])
