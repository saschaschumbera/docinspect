"""KI-Extraktion der Abrechnungsfelder + Gegenprüfung jedes Werts gegen den Dokumenttext.

Die KI (Codex CLI) liest nur aus; die Gegenprüfung ist deterministisch: Ein extrahierter
Wert gilt nur als belegt, wenn er in der im Dokument üblichen Schreibweise im Text vorkommt.

  document_text  Text aus dem PDF (OCR bei Scans), Abrechnung und Injection erkennen
  client         Schranken vor dem Cloud-Aufruf, Codex, Rückübersetzung der Platzhalter
  schema         JSON-Schema und Prompt
  parse          deutsche Beträge/Datumsangaben → Payslip
  verify         Belegprüfung jedes Werts
"""

from .client import extract_from_redacted, extract_raw, redact_for_ai
from .document_text import detect_scan_rotation, injection_finding, looks_like_payslip, pdf_text
from .errors import ExtractionError
from .parse import de_amount_to_decimal, de_date, to_payslip
from .schema import FIELDS, PROMPT, SCHEMA
from .verify import unverified, verify

__all__ = [
    "FIELDS",
    "PROMPT",
    "SCHEMA",
    "ExtractionError",
    "de_amount_to_decimal",
    "de_date",
    "detect_scan_rotation",
    "extract_from_redacted",
    "extract_raw",
    "injection_finding",
    "looks_like_payslip",
    "pdf_text",
    "redact_for_ai",
    "to_payslip",
    "unverified",
    "verify",
]
