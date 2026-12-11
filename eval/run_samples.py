"""Realitätscheck: gesamter Ablauf auf öffentlichen Muster-Abrechnungen echter Lohnprogramme.

Die PDFs liegen lokal in data/samples/ (nicht im Repo; Quellen in eval/samples.md).
Echte Muster sollten nie ROT werden — außer durch belegbare Eigenheiten (z. B. Test-Steuer-ID).

    python eval/run_samples.py      # schreibt eval/results_samples.md
"""

import hashlib
import json
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docinspect.engine import check_extracted  # noqa: E402
from docinspect.extract import PROMPT, SCHEMA, ExtractionError, extract_from_redacted, pdf_text, redact_for_ai  # noqa: E402

SAMPLES = ROOT / "data" / "samples"
CACHE = ROOT / "data" / "extracted_samples"
SKIP = {"datev_muster_2026.pdf"}  # Sammeldokument; Abrechnungsseiten liegen als datev_2026_lngn16_*.pdf vor
# Name der Person, wie ihn die Bank aus dem Antrag kennt (für die Pseudonymisierung).
NAMES = {
    "abacuslohn": "Marlene Meier",
    "datev_2026_lngn16_a": "Robert-Muster Wichtig",
    "datev_2026_lngn16_b": "Melanie-Muster Sommer",
    "haufe_2017": "Andreas Angestellter",
    "kanzlei_baunach": "Irene Mustermeister",
    "logn15_einmalbezug": "Max Mustermann",
    "powerlohn": "Max Mustermann",
    "snk_logn10": "Max Muster",
    "diepa_2025": "Erika Mustermann",
}


def first_page(path: Path) -> Path:
    with pymupdf.open(path) as doc:
        if len(doc) == 1:
            return path
        out = CACHE / f"{path.stem}.p1.pdf"
        single = pymupdf.open()
        single.insert_pdf(doc, from_page=0, to_page=0)
        single.set_metadata(doc.metadata)  # Herkunft (PDF_ERZEUGER) muss erhalten bleiben
        single.save(out)
        return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    CACHE.mkdir(parents=True, exist_ok=True)
    out = ["# Realitätscheck — Muster-Abrechnungen echter Lohnprogramme", ""]
    for pdf in sorted(SAMPLES.glob("*.pdf")):
        if pdf.name in SKIP:
            continue
        page = first_page(pdf)
        try:
            text = pdf_text(page)
            redacted = redact_for_ai(text, [NAMES.get(pdf.stem, "")])
            # Cache an das gebunden, was die KI sieht — ändern sich Pseudonymisierung oder Prompt, wird neu gelesen.
            key = json.dumps([redacted.text, PROMPT, SCHEMA], ensure_ascii=False, sort_keys=True)
            cache = CACHE / f"{pdf.stem}_{hashlib.sha256(key.encode()).hexdigest()[:12]}.json"
            if cache.exists():
                raw = json.loads(cache.read_text(encoding="utf-8"))
            else:
                raw = extract_from_redacted(redacted)
                cache.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        except ExtractionError as e:
            out += [f"## {pdf.stem} — keine automatische Prüfung", "", f"- {e}", ""]
            continue
        payslip, report = check_extracted(raw, page, text)
        head = (
            f"{raw.get('period_month')}/{raw.get('period_year')}, Brutto {raw.get('brutto')}, Netto {raw.get('netto')}"
        )
        out += [f"## {pdf.stem} — {report.verdict}", "", f"Extrahiert: {head}", ""]
        for f in report.failed:
            out.append(
                f"- **{f.rule_id}** ({f.severity}): {f.message} — Soll: {f.expected or '–'} · Ist: {f.actual or '–'}"
            )
        out.append("")
    target = ROOT / "eval" / "results_samples.md"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
