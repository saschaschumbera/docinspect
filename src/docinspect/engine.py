from pathlib import Path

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
