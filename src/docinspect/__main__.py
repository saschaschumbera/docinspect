"""python -m docinspect check abrechnung.pdf"""

import argparse
import sys

from .engine import inspect_pdf

LABEL = {"GREEN": "GRÜN — unauffällig", "YELLOW": "GELB — manuell prüfen", "RED": "ROT — Manipulation/Fehler"}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="docinspect")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="Gehaltsabrechnung (PDF) prüfen")
    check.add_argument("pdf")
    check.add_argument("--offline", action="store_true", help="ohne Arbeitgeber-Websuche")
    args = parser.parse_args()

    _, report = inspect_pdf(args.pdf, web=not args.offline)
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
