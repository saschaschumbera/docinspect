"""Eval Meilenstein 1: Regelwerk + PDF-Forensik auf dem synthetischen Set.

Die Felder kommen aus der Ground Truth (= perfekte Extraktion). Das Ergebnis ist
damit die Obergrenze; Meilenstein 2 misst, wie viel die KI-Extraktion davon hält.

    python eval/run_eval.py      # schreibt eval/results.md
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docinspect.engine import check  # noqa: E402
from docinspect.models import Payslip  # noqa: E402

DATA = ROOT / "data" / "synthetic"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = []
    for meta_path in sorted(DATA.glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        report = check(Payslip(**meta["visible"]), meta_path.with_suffix(".pdf"))
        rows.append((meta, report))
    if not rows:
        sys.exit("Keine Daten — erst scripts/build_dataset.py ausführen.")

    by_type = defaultdict(list)
    for meta, report in rows:
        by_type[meta["manipulation"] or "genuine"].append((meta, report))

    out = ["# Eval Meilenstein 1 — Regeln + PDF-Forensik (perfekte Extraktion)", "",
           f"{len(rows)} synthetische Abrechnungen. *Erkannt* = Urteil GELB oder ROT.", "",
           "| Typ | n | ROT | GELB | GRÜN | erkannt | ausgelöste Regeln |", "|---|---|---|---|---|---|---|"]
    for kind in ["genuine"] + [k for k in by_type if k != "genuine"]:
        items = by_type[kind]
        verdicts = Counter(r.verdict for _, r in items)
        rules = Counter(f.rule_id for _, r in items for f in r.failed)
        flagged = verdicts["RED"] + verdicts["YELLOW"]
        cell = "–" if kind == "genuine" else f"{flagged}/{len(items)}"
        out.append(f"| {kind} | {len(items)} | {verdicts['RED']} | {verdicts['YELLOW']} | {verdicts['GREEN']} | {cell} | "
                   + ", ".join(f"{k} ×{v}" for k, v in rules.most_common()) + " |")

    manipulated = [r for (meta, r) in rows if meta["label"] == "manipulated"]
    detectable = [r for (meta, r) in rows if meta["label"] == "manipulated" and meta["manipulation"] != "skilled"]
    genuine = by_type["genuine"]
    fp = [(meta, r) for meta, r in genuine if r.verdict != "GREEN"]
    out += ["", "## Kennzahlen", "",
            f"- Erkennungsrate (ohne `skilled`): **{sum(r.verdict != 'GREEN' for r in detectable)}/{len(detectable)}**",
            f"- Erkennungsrate gesamt: {sum(r.verdict != 'GREEN' for r in manipulated)}/{len(manipulated)}",
            f"- Echte Abrechnungen mit Hinweis (Fehlalarm): **{len(fp)}/{len(genuine)}**"
            f" (davon ROT: {sum(r.verdict == 'RED' for _, r in fp)})", ""]
    if fp:
        out += ["## Fehlalarme im Detail", ""]
        for meta, r in fp:
            reasons = "; ".join(f"{f.rule_id}: {f.expected} vs. {f.actual}" for f in r.failed)
            out.append(f"- `{meta['id']}` (Profil `{meta['profile']}`): {reasons}")

    path = ROOT / "eval" / "results.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
