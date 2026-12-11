"""Kennungen: Steuer-ID, SV-Nummer, Arbeitgeberangaben und Betriebsnummer."""

from ..checksums import steuer_id_valid, sv_matches_birth_date, sv_nummer_valid
from ..models import Finding, Payslip


def _tax_id(p: Payslip) -> Finding:
    if not p.steuer_id:
        return Finding(rule_id="ID_STEUER", severity="soft", passed=False, message="Steuer-ID fehlt")
    test_id = p.steuer_id.replace(" ", "").startswith("0")
    message = (
        "Steuer-ID beginnt mit 0: Test-/Musternummer, in echten Abrechnungen ausgeschlossen"
        if test_id
        else "Steuer-ID: 11 Ziffern, Prüfziffer nach ISO 7064 MOD 11,10"
    )
    return Finding(
        rule_id="ID_STEUER", severity="hard", passed=steuer_id_valid(p.steuer_id), message=message, actual=p.steuer_id
    )


def _social_security_number(p: Payslip) -> list[Finding]:
    if not p.sv_nummer:
        return [Finding(rule_id="ID_SV", severity="soft", passed=False, message="SV-Nummer fehlt")]
    valid = sv_nummer_valid(p.sv_nummer)
    out = [
        Finding(
            rule_id="ID_SV",
            severity="hard",
            passed=valid,
            message="SV-Nummer: Aufbau und Prüfziffer (DRV-Verfahren)",
            actual=p.sv_nummer,
        )
    ]
    if valid and p.birth_date:
        out.append(
            Finding(
                rule_id="ID_SV_GEBURT",
                severity="soft",
                passed=sv_matches_birth_date(p.sv_nummer, p.birth_date),
                message="Geburtsdatum in der SV-Nummer stimmt mit dem angegebenen Geburtsdatum überein",
                expected=p.birth_date.strftime("%d%m%y"),
                actual=p.sv_nummer[2:8],
            )
        )
    return out


def identifiers(p: Payslip) -> list[Finding]:
    out = [_tax_id(p), *_social_security_number(p)]
    if not (p.employer_name.strip() and p.employer_address.strip()):
        out.append(
            Finding(
                rule_id="ID_ARBEITGEBER",
                severity="soft",
                passed=False,
                message="Name und Anschrift des Arbeitgebers fehlen (Pflichtangabe nach § 108 GewO)",
            )
        )
    if p.betriebsnummer is not None:
        out.append(
            Finding(
                rule_id="ID_BETRIEB",
                severity="soft",
                passed=p.betriebsnummer.isdigit() and len(p.betriebsnummer) == 8,
                message="Betriebsnummer: 8 Ziffern",
                actual=p.betriebsnummer,
            )
        )
    return out
