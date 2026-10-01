from datetime import date
from pathlib import Path

import fitz

from .employer import check_employer
from .extract import (ExtractionError, extract_from_redacted, injection_finding, pdf_text, redact_for_ai,
                      to_payslip, unverified, verify)
from .forensics import analyze_pdf, is_scan, page_visible_text
from .models import Finding, Payslip, Report
from .pseudonymize import mentions_name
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


def _report(findings: list[Finding], sent_to_ai: str | None = None) -> Report:
    return Report(verdict=verdict(findings), findings=findings, sent_to_ai=sent_to_ai)


def _manual(reason: str) -> Finding:
    return Finding(rule_id="EXTRAKTION", severity="soft", passed=False,
                   message=f"Automatische Prüfung nicht möglich, manuell prüfen: {reason}")


def check(payslip: Payslip, pdf_path: str | Path | None = None) -> Report:
    findings = check_fields(payslip)
    if pdf_path is not None:
        findings += analyze_pdf(pdf_path)
    return _report(findings)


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


def check_extracted(raw: dict, pdf_path: str | Path, text: str | None = None,
                    as_of: date | None = None) -> tuple[Payslip | None, Report]:
    """Regeln + Belegprüfung + Forensik auf bereits extrahierten Rohwerten.
    text: bereits gelesener Dokumenttext (spart erneutes Lesen bzw. OCR)."""
    text = pdf_text(pdf_path) if text is None else text
    scan = _scan_finding(pdf_path)
    findings = analyze_pdf(pdf_path) + scan + [injection_finding(text)]
    try:
        payslip = to_payslip(raw)
    except ExtractionError as e:
        return None, _report(findings + [_manual(str(e))])
    rule_findings = _downgrade(check_fields(payslip, as_of), set(unverified(raw, text)), scan=bool(scan))
    return payslip, _report(rule_findings + verify(raw, text) + findings)


def inspect_pdf(pdf_path: str | Path, names: list[str], web: bool = True,
                as_of: date | None = None) -> tuple[Payslip | None, Report]:
    """Gesamter Ablauf: Text lesen → Gates (Abrechnung? Anweisungen an eine KI?) → Pseudonymisierung →
    KI-Extraktion → Belegprüfung → Regeln → Forensik → Arbeitgeber (web).

    names: Name der Person laut Antrag — wird vor der KI-Extraktion aus dem Text entfernt.
    as_of: Prüfdatum für die Aktualität des Nachweises (CLI/Web: heute; None = nicht prüfen).
    Report.sent_to_ai enthält genau den Text, der an das Modell ging (None = nichts versendet).
    """
    forensics = analyze_pdf(pdf_path)
    try:
        text = pdf_text(pdf_path)
    except ExtractionError as e:
        return None, _report(forensics + [_manual(str(e))])

    try:
        redacted = redact_for_ai(text, names)
        raw = extract_from_redacted(redacted)
    except ExtractionError as e:
        return None, _report(forensics + _scan_finding(pdf_path) + [injection_finding(text), _manual(str(e))])

    payslip, report = check_extracted(raw, pdf_path, text, as_of)
    findings = report.findings
    if web and payslip is not None and payslip.employer_name:
        employer = f"{payslip.employer_name} {payslip.employer_address}"
        if mentions_name(employer, names):
            # Einzelunternehmen tragen oft den Namen der Person — der ginge sonst im Klartext an die Websuche.
            findings = findings + [Finding(
                rule_id="AG_EXISTENZ", severity="soft", passed=False,
                message="Arbeitgeber-Recherche ausgelassen: Firmenname oder -anschrift enthält den Namen "
                        "der Person (Einzelunternehmen?) — manuell prüfen")]
        else:
            findings = findings + check_employer(payslip.employer_name, payslip.employer_address)
    return payslip, _report(findings, sent_to_ai=redacted.text)
