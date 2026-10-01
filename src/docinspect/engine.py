from pathlib import Path

from .employer import check_employer
from .pseudonymize import mentions_name
import fitz

from .extract import (ExtractionError, extract_raw, injection_finding, is_scan, pdf_text, to_payslip,
                      unverified, verify)
from .forensics import page_visible_text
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


def _downgrade(findings: list[Finding], missing: set[str], scan: bool) -> list[Finding]:
    """Harte Befunde auf unsicherer Datengrundlage → GELB: nicht belegte Werte (Lesefehler der KI)
    oder Scans (OCR-Fehler stehen auch im Belegtext und lassen sich dort nicht erkennen)."""
    out = []
    for f in findings:
        if f.severity == "hard" and not f.passed:
            if RULE_FIELDS.get(f.rule_id, set()) & missing:
                f = f.model_copy(update={"severity": "soft",
                                         "message": f.message + " — beruht auf nicht belegtem Wert, manuell prüfen"})
            elif scan:
                f = f.model_copy(update={"severity": "soft",
                                         "message": f.message + " — Scan: OCR-Lesefehler möglich, gegen das Original prüfen"})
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


def _scan_finding(pdf_path: str | Path) -> list[Finding]:
    try:
        doc = fitz.open(pdf_path)
    except Exception:
        return []
    with doc:
        if doc.needs_pass or not any(is_scan(page, page_visible_text(page)) for page in doc):
            return []
    return [Finding(rule_id="PDF_SCAN", severity="info", passed=True,
                    message="Bild-PDF per OCR gelesen: PDF-Forensik greift nicht, Werte wurden gegen den OCR-Text belegt")]


def check_extracted(raw: dict, pdf_path: str | Path) -> tuple[Payslip | None, Report]:
    """Regeln + Belegprüfung + Forensik auf bereits extrahierten Rohwerten."""
    scan = _scan_finding(pdf_path)
    findings = analyze_pdf(pdf_path) + scan
    try:
        payslip = to_payslip(raw)
    except ExtractionError as e:
        findings.append(Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                                message=f"Automatische Prüfung nicht möglich, manuell prüfen: {e}"))
        return None, Report(verdict=verdict(findings), findings=findings)
    text = pdf_text(pdf_path)
    rule_findings = _downgrade(check_fields(payslip), set(unverified(raw, text)), scan=bool(scan))
    findings = rule_findings + verify(raw, text) + [injection_finding(text)] + findings
    return payslip, Report(verdict=verdict(findings), findings=findings)


def inspect_pdf(pdf_path: str | Path, names: list[str], web: bool = True) -> tuple[Payslip | None, Report]:
    """Gesamter Ablauf: Pseudonymisierung → KI-Extraktion → Belegprüfung → Regeln → Forensik → Arbeitgeber (web).

    names: Name der Person laut Antrag — wird vor jeder Cloud-Verarbeitung aus dem Text entfernt.
    """
    try:
        raw = extract_raw(pdf_path, names)
    except ExtractionError as e:
        findings = analyze_pdf(pdf_path) + [Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                                                    message=f"Automatische Prüfung nicht möglich, manuell prüfen: {e}")]
        return None, Report(verdict=verdict(findings), findings=findings)
    payslip, report = check_extracted(raw, pdf_path)
    if web and payslip is not None and payslip.employer_name:
        employer = f"{payslip.employer_name} {payslip.employer_address}"
        if mentions_name(employer, names):
            # Einzelunternehmen tragen oft den Namen der Person — der ginge sonst im Klartext an die Websuche.
            extra = [Finding(rule_id="AG_EXISTENZ", severity="soft", passed=False,
                             message="Arbeitgeber-Recherche ausgelassen: Firmenname oder -anschrift enthält den Namen "
                                     "der Person (Einzelunternehmen?) — manuell prüfen")]
        else:
            extra = check_employer(payslip.employer_name, payslip.employer_address)
        findings = report.findings + extra
        report = Report(verdict=verdict(findings), findings=findings)
    return payslip, report
