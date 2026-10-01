from pathlib import Path

from .extract import ExtractionError, extract_raw, pdf_text, to_payslip, verify
from .forensics import analyze_pdf
from .models import Finding, Payslip, Report
from .rules import check_fields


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
    findings = check_fields(payslip) + verify(raw, pdf_text(pdf_path)) + findings
    return payslip, Report(verdict=verdict(findings), findings=findings)


def inspect_pdf(pdf_path: str | Path) -> tuple[Payslip | None, Report]:
    """Gesamter Ablauf für ein PDF: KI-Extraktion → Belegprüfung → Regeln → Forensik."""
    try:
        raw = extract_raw(pdf_path)
    except ExtractionError as e:
        findings = analyze_pdf(pdf_path) + [Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                                                    message=f"Automatische Prüfung nicht möglich, manuell prüfen: {e}")]
        return None, Report(verdict=verdict(findings), findings=findings)
    return check_extracted(raw, pdf_path)
