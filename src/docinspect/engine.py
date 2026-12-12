"""Ablauf einer Prüfung: Text → Schranken → Pseudonymisierung → KI-Extraktion → Prüfungen → Urteil."""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pymupdf

from .employer import check_employer
from .extract import (
    ExtractionError,
    extract_from_redacted,
    injection_finding,
    pdf_text,
    redact_for_ai,
    to_payslip,
    unverified,
    verify,
)
from .forensics import DocumentView, analyze_pdf
from .models import Finding, Payslip, Report
from .pseudonymize import mentions_name
from .rules import check_fields
from .verdict import downgrade, make_report, manual_check


def check(payslip: Payslip, pdf_path: str | Path | None = None) -> Report:
    """Regeln (und optional Forensik) auf bereits bekannten Feldern — ohne KI."""
    findings = check_fields(payslip)
    if pdf_path is not None:
        findings += analyze_pdf(pdf_path)
    return make_report(findings)


def _scan_finding(pdf_path: str | Path) -> list[Finding]:
    try:
        doc = pymupdf.open(pdf_path)
    except Exception:
        return []
    with doc:
        if doc.needs_pass or not any(page.is_scan for page in DocumentView(doc).pages):
            return []
    return [
        Finding(
            rule_id="PDF_SCAN",
            severity="info",
            passed=True,
            message="Bild-PDF per OCR gelesen: PDF-Forensik greift nicht, Werte wurden gegen den OCR-Text belegt",
        )
    ]


def check_extracted(
    raw: dict, pdf_path: str | Path, text: str | None = None, as_of: date | None = None
) -> tuple[Payslip | None, Report]:
    """Regeln + Belegprüfung + Forensik auf bereits extrahierten Rohwerten.
    text: bereits gelesener Dokumenttext (spart erneutes Lesen bzw. OCR)."""
    text = pdf_text(pdf_path) if text is None else text
    scan = _scan_finding(pdf_path)
    findings = analyze_pdf(pdf_path) + scan + [injection_finding(text)]
    try:
        payslip = to_payslip(raw)
    except ExtractionError as e:
        return None, make_report(findings + [manual_check(str(e))])
    rule_findings = downgrade(check_fields(payslip, as_of), set(unverified(raw, text)), scan=bool(scan))
    return payslip, make_report(rule_findings + verify(raw, text) + findings)


def _employer_findings(payslip: Payslip, names: list[str]) -> list[Finding]:
    employer = f"{payslip.employer_name} {payslip.employer_address}"
    if mentions_name(employer, names):
        # Einzelunternehmen tragen oft den Namen der Person — der ginge sonst im Klartext an die Websuche.
        return [
            Finding(
                rule_id="AG_EXISTENZ",
                severity="soft",
                passed=False,
                message="Arbeitgeber-Recherche ausgelassen: Firmenname oder -anschrift enthält den Namen "
                "der Person (Einzelunternehmen?) — manuell prüfen",
            )
        ]
    return check_employer(payslip.employer_name, payslip.employer_address)


def inspect_pdf(
    pdf_path: str | Path,
    names: list[str],
    web: bool = True,
    as_of: date | None = None,
    on_stage: Callable[[str, dict[str, Any]], None] | None = None,
) -> tuple[Payslip | None, Report]:
    """Gesamter Ablauf: Text lesen → Gates (Abrechnung? Anweisungen an eine KI?) → Pseudonymisierung →
    KI-Extraktion → Belegprüfung → Regeln → Forensik → Arbeitgeber (web).

    names: Name der Person laut Antrag — wird vor der KI-Extraktion aus dem Text entfernt.
    as_of: Prüfdatum für die Aktualität des Nachweises (CLI/Web: heute; None = nicht prüfen).
    on_stage: optionaler Fortschritts-Callback (stage_id, payload) für die Web-Oberfläche.
    Report.sent_to_ai enthält genau den Text, der an das Modell ging (None = nichts versendet).
    """

    def emit(stage: str, **payload: Any) -> None:
        if on_stage is not None:
            on_stage(stage, payload)

    emit("read_pdf")
    try:
        text = pdf_text(pdf_path)
    except ExtractionError as e:
        return None, make_report(analyze_pdf(pdf_path) + [manual_check(str(e))])

    emit("pseudonymize")
    try:
        redacted = redact_for_ai(text, names)
        emit("extract", replaced=len(redacted.mapping))
        raw = extract_from_redacted(redacted)
    except ExtractionError as e:
        return None, make_report(
            analyze_pdf(pdf_path) + _scan_finding(pdf_path) + [injection_finding(text), manual_check(str(e))]
        )

    emit("rules")
    payslip, report = check_extracted(raw, pdf_path, text, as_of)
    findings = report.findings
    if web and payslip is not None and payslip.employer_name:
        emit("employer", employer=payslip.employer_name)
        findings = findings + _employer_findings(payslip, names)
    return payslip, make_report(findings, sent_to_ai=redacted.text)
