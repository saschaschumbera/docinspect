"""Urteilslogik: Befunde auf unsicherer Datengrundlage herabstufen und zur Ampel zusammenfassen."""

from .models import Finding, Report, Verdict

# Welche ausgelesenen Felder ein harter Befund voraussetzt. Ist eines davon nicht im
# Dokument belegt, könnte der Befund ein Lesefehler der KI sein → nur GELB.
RULE_FIELDS = {
    "ARITH_NETTO": {"brutto", "lohnsteuer", "soli", "kirchensteuer", "kv_an", "pv_an", "rv_an", "av_an", "netto"},
    "ARITH_AUSZAHLUNG": {"netto", "netto_posten", "auszahlung"},
    "SV_RV": {"brutto", "sv_brutto", "rv_an"},
    "SV_AV": {"brutto", "sv_brutto", "av_an"},
    "SV_KV": {"brutto", "sv_brutto", "kv_an"},
    "SV_PV": {"brutto", "sv_brutto", "pv_an", "birth_date"},
    "YTD_MIN": {"brutto", "sv_brutto", "ytd_brutto"},
    "DATE_EINTRITT": {"entry_date"},
    "DATE_ERSTELLT": {"issue_date"},
    "ID_STEUER": {"steuer_id"},
    "ID_SV": {"sv_nummer"},
}


def downgrade(findings: list[Finding], missing: set[str], scan: bool) -> list[Finding]:
    """Harte Befunde auf unsicherer Datengrundlage → GELB: nicht belegte Werte (Lesefehler der KI)
    oder Scans (OCR-Fehler stehen auch im Belegtext und lassen sich dort nicht erkennen)."""
    out = []
    for f in findings:
        if f.severity == "hard" and not f.passed:
            if RULE_FIELDS.get(f.rule_id, set()) & missing:
                f = f.model_copy(
                    update={
                        "severity": "soft",
                        "message": f.message + " — beruht auf nicht belegtem Wert, manuell prüfen",
                    }
                )
            elif scan:
                f = f.model_copy(
                    update={
                        "severity": "soft",
                        "message": f.message + " — Scan: OCR-Lesefehler möglich, gegen das Original prüfen",
                    }
                )
        out.append(f)
    return out


def verdict(findings: list[Finding]) -> Verdict:
    """ROT bei mindestens einem harten Befund, GELB bei Auffälligkeiten, sonst GRÜN."""
    failed = [f for f in findings if not f.passed]
    if any(f.severity == "hard" for f in failed):
        return "RED"
    if any(f.severity == "soft" for f in failed):
        return "YELLOW"
    return "GREEN"


def make_report(findings: list[Finding], sent_to_ai: str | None = None) -> Report:
    return Report(verdict=verdict(findings), findings=findings, sent_to_ai=sent_to_ai)


def manual_check(reason: str) -> Finding:
    """Befund, wenn die automatische Prüfung nicht möglich ist — nie stillschweigend GRÜN."""
    return Finding(
        rule_id="EXTRAKTION",
        severity="soft",
        passed=False,
        message=f"Automatische Prüfung nicht möglich, manuell prüfen: {reason}",
    )
