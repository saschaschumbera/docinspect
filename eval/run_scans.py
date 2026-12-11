"""Eval Pixel-Forensik: simulierte Scans echter und per Bildbearbeitung gefälschter Abrechnungen.

    python eval/run_scans.py      # ohne KI-Aufrufe, schreibt eval/results_scans.md

Scans: Papierton, Unschärfe, Rauschen, JPEG. Fälschungen bearbeiten das fertige Scan-Bild:
- paste:        Wert mit Weiß übermalt, neue Ziffern darübergeschrieben
- paste_paper:  dasselbe mit per Pipette aufgenommener Papierfarbe (geschickter)
- clone:        eine Ziffer durch dieselbe Ziffer von anderer Stelle kopiert
"""

import sys
import tempfile
from collections import Counter
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docinspect.forensics import analyze_pdf  # noqa: E402
from docinspect.synth.calc import build, make_spec  # noqa: E402
from docinspect.synth.render import LAYOUTS, de_amount, render  # noqa: E402
from docinspect.synth.scan import changed_value, make_scan  # noqa: E402

N = 10
KINDS = [None, "paste", "paste_paper", "clone"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    tmp = Path(tempfile.mkdtemp())
    layouts = list(LAYOUTS)
    hits, flagged = Counter(), Counter()
    for i in range(N):
        rng = Random(1000 + i)
        spec = make_spec(rng, "standard")
        p = build(spec)
        layout = layouts[i % len(layouts)]
        render(p, tmp / "src.pdf", layout, spec.lines)
        old, new = de_amount(p.brutto), changed_value(p.brutto, rng)
        for kind in KINDS:
            make_scan(tmp / "src.pdf", tmp / "scan.pdf", Random(2000 + i), edit=kind, layout=layout, old=old, new=new)
            failed = {f.rule_id for f in analyze_pdf(tmp / "scan.pdf") if not f.passed}
            if "SCAN_UEBERMALT" in failed:
                flagged[kind] += 1
            for r in failed:
                hits[(kind, r)] += 1

    real = ROOT / "data" / "samples" / "diepa_2025.pdf"
    real_flag = None
    if real.exists():
        real_flag = any(f.rule_id == "SCAN_UEBERMALT" and not f.passed for f in analyze_pdf(real))

    names = {
        None: "echt (Fehlalarm)",
        "paste": "mit Weiß übermalt",
        "paste_paper": "mit Papierfarbe übermalt",
        "clone": "Ziffer geklont",
    }
    out = [
        "# Eval — Pixel-Forensik auf Scans (simuliert)",
        "",
        f"{N} Abrechnungen je Typ, 3 Layouts.",
        "",
        "| Typ | als übermalt markiert |",
        "|---|---|",
    ]
    out += [f"| {names[k]} | {flagged[k]}/{N} |" for k in KINDS]
    if real_flag is not None:
        out += ["", f"Echter Scan (DATEV-Muster 2009): {'markiert (Fehlalarm)' if real_flag else 'nicht markiert'}"]
    out += [
        "",
        "Klon-Erkennung (Rauschmuster-Korrelation) und Kantenschärfe wurden gemessen, trennten nach",
        "JPEG-Kompression aber nicht zuverlässig — daher nicht eingebaut (siehe README).",
    ]
    (ROOT / "eval" / "results_scans.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
