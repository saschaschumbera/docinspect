"""python -m docinspect check abrechnung.pdf"""

import argparse
import io
import sys
from datetime import date

from .engine import inspect_pdf
from .extract import ExtractionError, pdf_text, redact_for_ai

LABEL = {"GREEN": "GRÜN — unauffällig", "YELLOW": "GELB — manuell prüfen", "RED": "ROT — Manipulation/Fehler"}


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="docinspect")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="Gehaltsabrechnung (PDF) prüfen")
    check.add_argument("pdf")
    check.add_argument(
        "--name",
        action="append",
        required=True,
        help="Name der Person laut Antrag (wird vor der Cloud-Verarbeitung entfernt; mehrfach möglich)",
    )
    check.add_argument("--offline", action="store_true", help="ohne Arbeitgeber-Websuche")
    check.add_argument(
        "--show-redacted", action="store_true", help="nur anzeigen, was an das Modell ginge (kein Cloud-Aufruf)"
    )
    serve = sub.add_parser("serve", help="lokale Web-Oberfläche starten (http://127.0.0.1:8317)")
    serve.add_argument("--port", type=int, default=8317)
    args = parser.parse_args()

    if args.cmd == "serve":
        from .web import serve as run_server

        run_server(args.port)
        return 0

    if args.show_redacted:
        try:
            redacted = redact_for_ai(pdf_text(args.pdf), args.name)
        except ExtractionError as e:
            print(f"Nichts würde versendet: {e}")
            return 1
        print(redacted.text)
        print(f"\n— {len(redacted.mapping)} Werte lokal ersetzt, Zuordnung verlässt den Rechner nicht.")
        return 0

    _, report = inspect_pdf(args.pdf, args.name, web=not args.offline, as_of=date.today())
    print(f"Urteil: {LABEL[report.verdict]}\n")
    for f in sorted(report.findings, key=lambda f: (f.passed, f.severity != "hard")):
        if f.severity == "info" and f.passed:
            continue
        mark = "✓" if f.passed else ("✗" if f.severity == "hard" else "!")
        line = f"{mark} {f.rule_id:<18} {f.message}"
        if not f.passed and (f.expected or f.actual):
            line += f"\n  {'':<18} Soll: {f.expected or '–'} · Ist: {f.actual or '–'}"
        print(line)
    return {"GREEN": 0, "YELLOW": 1, "RED": 2}[report.verdict]


if __name__ == "__main__":
    raise SystemExit(main())
