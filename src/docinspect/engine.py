from pathlib import Path

from .employer import check_employer
from .extract import ExtractionError, extract_raw, pdf_text, to_payslip, unverified, verify
from .forensics import analyze_pdf
from .models import Finding, Payslip, Report
from .rules import check_fields


# Welche ausgelesenen Felder ein harter Befund voraussetzt. Ist eines davon nicht im
# Dokument belegt, könnte der Befund ein Lesefehler der KI sein → nur GELB.
RULE_FIELDS = {
    "ARITH_NETTO": {"brutto", "lohnsteuer", "soli", "kirchensteuer", "kv_an", "pv_an", "rv_an", "av_an", "netto"},
    "ARITH_AUSZAHLUNG": {"netto", "netto_posten", "auszahlung"},
    "SV_RV": {"brutto", "sv_brutto", "rv_an"}, "SV_AV": {"brutto", "sv_brutto", "av_an"},
    "SV_KV": {"brutto", "sv_brutto", "kv_an"}, "SV_PV": {"brutto", "sv_brutto", "pv_an", "birth_date"},
    "YTD_MIN": {"brutto", "sv_brutto", "ytd_brutto"},
    "DATE_EINTRITT": {"entry_date"}, "DATE_ERSTELLT": {"issue_date"},
    "ID_STEUER": {"steuer_id"}, "ID_SV": {"sv_nummer"},
}


def _downgrade_unverified(findings: list[Finding], missing: set[str]) -> list[Finding]:
    out = []
    for f in findings:
        if f.severity == "hard" and not f.passed and RULE_FIELDS.get(f.rule_id, set()) & missing:
            f = f.model_copy(update={"severity": "soft",
                                     "message": f.message + " — beruht auf nicht belegtem Wert, manuell prüfen"})
        out.append(f)
    return out


def verdict(findings: list[Finding]) -> str:
    failed = [f for f in findings if not f.passed]
    if any(f.severity == "hard" for f in failed):
        return "RED"
    if any(f.severity == "soft" for f in failed):
        return "YELLOW"
    return "GREEN"


def check(payslip: Payslip, pdf_path: str | Path | None = None) -> Report:
    findings = check_fields(payslip)
    if pdf_path is not None:
        findings += analyze_pdf(pdf_path)
    return Report(verdict=verdict(findings), findings=findings)


def check_extracted(raw: dict, pdf_path: str | Path) -> tuple[Payslip | None, Report]:
    """Regeln + Belegprüfung + Forensik auf bereits extrahierten Rohwerten."""
    findings = analyze_pdf(pdf_path)
    try:
        payslip = to_payslip(raw)
    except ExtractionError as e:
        findings.append(Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                                message=f"Automatische Prüfung nicht möglich, manuell prüfen: {e}"))
        return None, Report(verdict=verdict(findings), findings=findings)
    text = pdf_text(pdf_path)
    rule_findings = _downgrade_unverified(check_fields(payslip), set(unverified(raw, text)))
    findings = rule_findings + verify(raw, text) + findings
    return payslip, Report(verdict=verdict(findings), findings=findings)


def inspect_pdf(pdf_path: str | Path, web: bool = True) -> tuple[Payslip | None, Report]:
    """Gesamter Ablauf für ein PDF: KI-Extraktion → Belegprüfung → Regeln → Forensik → Arbeitgeber (web)."""
    try:
        raw = extract_raw(pdf_path)
    except ExtractionError as e:
        findings = analyze_pdf(pdf_path) + [Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                                                    message=f"Automatische Prüfung nicht möglich, manuell prüfen: {e}")]
        return None, Report(verdict=verdict(findings), findings=findings)
    payslip, report = check_extracted(raw, pdf_path)
    if web and payslip is not None and payslip.employer_name:
        findings = report.findings + check_employer(payslip.employer_name, payslip.employer_address)
        report = Report(verdict=verdict(findings), findings=findings)
    return payslip, report
