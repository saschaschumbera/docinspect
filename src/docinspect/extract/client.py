"""Der Cloud-Aufruf: Schranken davor (Abrechnung? Injection? pseudonymisierbar?), Codex, Rückübersetzung."""

from pathlib import Path

from ..codex import CodexError, run_codex
from ..pseudonymize import Pseudonymized, PseudonymizationError, pseudonymize
from .document_text import injection_finding, looks_like_payslip, pdf_text
from .errors import ExtractionError
from .schema import PROMPT, SCHEMA


def redact_for_ai(text: str, names: list[str]) -> Pseudonymized:
    """Alle Schranken vor dem Cloud-Aufruf: Ist es eine Abrechnung? Richtet sich das Dokument an eine
    KI (Prompt-Injection)? Lässt es sich vollständig pseudonymisieren? Sonst: nichts versenden."""
    if not looks_like_payslip(text):
        raise ExtractionError("Dokument enthält keine erkennbare Gehaltsabrechnung — nichts versendet")
    if not injection_finding(text).passed:
        raise ExtractionError("Dokument enthält Anweisungen an eine KI — nicht an die KI gegeben")
    try:
        return pseudonymize(text, names)
    except PseudonymizationError as e:
        raise ExtractionError(f"Keine Cloud-Verarbeitung: {e}") from e


def extract_from_redacted(redacted: Pseudonymized, timeout: int = 240) -> dict:
    """KI-Extraktion auf dem pseudonymisierten Text; Platzhalter werden danach zurückübersetzt."""
    try:
        raw = run_codex(PROMPT, SCHEMA, stdin=redacted.text, timeout=timeout)
    except CodexError as e:
        raise ExtractionError(str(e)) from e
    return redacted.restore(raw)


def extract_raw(path: str | Path, names: list[str], timeout: int = 240) -> dict:
    return extract_from_redacted(redact_for_ai(pdf_text(path), names), timeout)
