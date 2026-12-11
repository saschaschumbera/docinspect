"""Eval auf dem synthetischen Set.

    python eval/run_eval.py             # Regeln + Forensik auf Ground-Truth-Feldern (Obergrenze)
    python eval/run_eval.py --extract   # gesamter Ablauf mit KI-Extraktion (Codex), Ergebnisse gecacht

Schreibt eval/results.md bzw. eval/results_extraction.md.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docinspect.engine import check, check_extracted  # noqa: E402
from docinspect.extract import PROMPT, SCHEMA, ExtractionError, extract_from_redacted, pdf_text, redact_for_ai  # noqa: E402
from docinspect.models import Payslip  # noqa: E402

DATA = ROOT / "data" / "synthetic"
CACHE = ROOT / "data" / "extracted"


def _extract_cached(meta: dict) -> dict | None:
    # Cache an genau das gebunden, was die KI sieht (pseudonymisierter Text, Prompt, Schema) — nicht an die
    # PDF-Datei, deren Metadaten sich bei jedem Neuerzeugen ändern. Ändert sich Generator oder Prompt,
    # wird neu ausgelesen; sonst nicht.
    try:
        redacted = redact_for_ai(pdf_text(DATA / f"{meta['id']}.pdf"), [meta["visible"]["employee_name"]])
    except ExtractionError as e:
        print(f"  {meta['id']}: {e}", file=sys.stderr)
        return None
    key = json.dumps([redacted.text, PROMPT, SCHEMA], ensure_ascii=False, sort_keys=True)
    path = CACHE / f"{meta['id']}_{hashlib.sha256(key.encode()).hexdigest()[:12]}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    try:
        raw = extract_from_redacted(redacted)
    except ExtractionError as e:
        print(f"  {meta['id']}: {e}", file=sys.stderr)
        return None
    path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  extrahiert: {meta['id']}", file=sys.stderr)
    return raw


def _field_errors(extracted: Payslip | None, truth: Payslip) -> list[str]:
    if extracted is None:
        return ["(Extraktion fehlgeschlagen)"]
    errors = []
    for name in Payslip.model_fields:
        a, b = getattr(extracted, name), getattr(truth, name)
        if isinstance(a, str) and isinstance(b, str):
            a, b = a.replace(" ", ""), b.replace(" ", "")
        if a != b:
            errors.append(f"{name}: {a} ≠ {b}")
    return errors


def detection_table(rows: list[tuple[dict, object]]) -> list[str]:
    by_type = defaultdict(list)
    for meta, report in rows:
        by_type[meta["manipulation"] or "genuine"].append((meta, report))
    out = ["| Typ | n | ROT | GELB | GRÜN | erkannt | ausgelöste Regeln |", "|---|---|---|---|---|---|---|"]
    for kind in ["genuine"] + [k for k in by_type if k != "genuine"]:
        items = by_type[kind]
        verdicts = Counter(r.verdict for _, r in items)
        rules = Counter(f.rule_id for _, r in items for f in r.failed)
        flagged = verdicts["RED"] + verdicts["YELLOW"]
        cell = "–" if kind == "genuine" else f"{flagged}/{len(items)}"
        out.append(
            f"| {kind} | {len(items)} | {verdicts['RED']} | {verdicts['YELLOW']} | {verdicts['GREEN']} | {cell} | "
            + ", ".join(f"{k} ×{v}" for k, v in rules.most_common())
            + " |"
        )

    detectable = [r for m, r in rows if m["label"] == "manipulated" and m["manipulation"] != "skilled"]
    manipulated = [r for m, r in rows if m["label"] == "manipulated"]
    genuine = by_type["genuine"]
    fp = [(m, r) for m, r in genuine if r.verdict != "GREEN"]
    out += [
        "",
        "## Kennzahlen",
        "",
        f"- Erkennungsrate (ohne `skilled`): **{sum(r.verdict != 'GREEN' for r in detectable)}/{len(detectable)}**",
        f"- Erkennungsrate gesamt: {sum(r.verdict != 'GREEN' for r in manipulated)}/{len(manipulated)}",
        f"- Echte Abrechnungen mit Hinweis (Fehlalarm): **{len(fp)}/{len(genuine)}**"
        f" (davon ROT: {sum(r.verdict == 'RED' for _, r in fp)})",
        "",
    ]
    if fp:
        out += ["## Fehlalarme im Detail", ""]
        for m, r in fp:
            reasons = "; ".join(f"{f.rule_id}: {f.expected or ''} vs. {f.actual or ''}" for f in r.failed)
            out.append(f"- `{m['id']}` (Profil `{m['profile']}`): {reasons}")
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--extract", action="store_true", help="KI-Extraktion statt Ground Truth")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()

    metas = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DATA.glob("*.json"))]
    if not metas:
        sys.exit("Keine Daten — erst scripts/build_dataset.py ausführen.")

    if not args.extract:
        rows = [(m, check(Payslip(**m["visible"]), DATA / f"{m['id']}.pdf")) for m in metas]
        out = [
            "# Eval — Regeln + PDF-Forensik (perfekte Extraktion)",
            "",
            f"{len(rows)} synthetische Abrechnungen. *Erkannt* = Urteil GELB oder ROT.",
            "",
        ]
        out += detection_table(rows)
        target = ROOT / "eval" / "results.md"
    else:
        CACHE.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(args.workers) as pool:
            raws = list(pool.map(_extract_cached, metas))
        rows, field_errors, field_total = [], {}, 0
        for meta, raw in zip(metas, raws, strict=True):
            pdf = DATA / f"{meta['id']}.pdf"
            extracted, report = check_extracted(raw, pdf) if raw is not None else (None, None)
            if report is None:
                continue
            rows.append((meta, report))
            field_errors[meta["id"]] = _field_errors(extracted, Payslip(**meta["visible"]))
            field_total += len(Payslip.model_fields)
        wrong = sum(len(e) for e in field_errors.values())
        perfect = sum(not e for e in field_errors.values())
        out = [
            "# Eval — gesamter Ablauf mit KI-Extraktion (Codex CLI)",
            "",
            f"{len(rows)}/{len(metas)} Abrechnungen extrahiert. *Erkannt* = Urteil GELB oder ROT.",
            "",
            "## Extraktion",
            "",
            f"- Felder korrekt: **{field_total - wrong}/{field_total}** ({(field_total - wrong) / field_total:.1%})",
            f"- Dokumente vollständig korrekt: **{perfect}/{len(rows)}**",
            "",
        ]
        errs = [(i, e) for i, e in field_errors.items() if e]
        if errs:
            out += ["Abweichungen:", ""] + [f"- `{i}`: {'; '.join(e)}" for i, e in errs] + [""]
        out += ["## Erkennung", ""] + detection_table(rows)
        target = ROOT / "eval" / "results_extraction.md"

    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
