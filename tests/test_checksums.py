from datetime import date

import pytest

from docinspect.checksums import steuer_id_valid, sv_matches_birth_date, sv_nummer_valid


# Beispiel-IdNr aus öffentlichen Beschreibungen des Verfahrens (Wikipedia / BZSt)
@pytest.mark.parametrize("value", ["86095742719", "47036892816", "86 095 742 719"])
def test_valid_steuer_ids(value):
    assert steuer_id_valid(value)


@pytest.mark.parametrize(
    "value",
    [
        "86095742718",  # falsche Prüfziffer
        "68095742719",  # Zahlendreher
        "02476291358",  # Test-IdNr (führende 0) — kommt real nicht vor
        "8609574271",  # zu kurz
        "8609574271X",
    ],
)
def test_invalid_steuer_ids(value):
    assert not steuer_id_valid(value)


def test_sv_nummer_worked_example():
    # Rechenbeispiel aus der DRV-Beschreibung: 10 010490 A 44 → Prüfziffer 3
    assert sv_nummer_valid("10010490A443")
    assert sv_nummer_valid("10 010490 A 44 3")
    assert not sv_nummer_valid("10010490A442")


def test_sv_nummer_format():
    assert not sv_nummer_valid("100104901443")  # Buchstabe fehlt
    assert not sv_nummer_valid("10010490A44")  # zu kurz


def test_sv_birth_date():
    assert sv_matches_birth_date("10010490A443", date(1990, 4, 1))
    assert not sv_matches_birth_date("10010490A443", date(1990, 4, 2))
