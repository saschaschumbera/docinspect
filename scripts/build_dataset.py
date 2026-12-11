"""Erzeugt das synthetische Eval-Set: echte + manipulierte Abrechnungen mit Labels.

python scripts/build_dataset.py            # → data/synthetic/
"""

import json
import sys
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pymupdf  # noqa: E402

from docinspect.synth import manipulate as m  # noqa: E402
from docinspect.synth.calc import PROFILES, build, make_spec  # noqa: E402
from docinspect.synth.render import LAYOUTS, render  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "synthetic"
GENUINE, PER_TYPE, SEED = 30, 5, 2026


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink()
    rng = Random(SEED)
    layouts = list(LAYOUTS)
    items = [("genuine", None)] * GENUINE + [("manipulated", t) for t in m.MANIPULATIONS for _ in range(PER_TYPE)]
    later = [("manipulated", t) for t in m.LATER_MANIPULATIONS for _ in range(PER_TYPE)]
    later_rng = Random(SEED + 1)

    for i, (label, kind) in enumerate(items + later):
        if i == len(items):
            rng = later_rng
        doc_id = f"{i:03d}_{kind or 'genuine'}"
        layout = layouts[i % len(layouts)]
        profile = PROFILES[i % len(PROFILES)] if label == "genuine" else "standard"
        spec = make_spec(rng, profile)
        pdf = OUT / f"{doc_id}.pdf"

        if kind == "overlay_edit":
            base = OUT / f"{doc_id}.base.pdf"
            render(build(spec), base, layout, spec.lines)
            visible = m.overlay_edit(base, pdf, build(spec), rng)
            base.unlink()
        elif kind == "careful_edit":
            base = OUT / f"{doc_id}.base.pdf"
            render(build(spec), base, layout, spec.lines)
            visible = m.careful_edit(base, pdf, build(spec), spec, layout, rng)
            base.unlink()
        else:
            visible = build(spec) if kind is None else getattr(m, kind)(spec, rng)
            lines = spec.lines if kind in (None, "bad_ids", "bad_dates") else None
            render(visible, pdf, layout, lines)
            if kind == "office_fake":
                # komplett neu speichern — ein echter Word-Export hat keine nachträglichen Speicherstände
                doc = pymupdf.open(pdf)
                doc.set_metadata({**doc.metadata, **m.OFFICE_METADATA})
                doc.save(pdf.with_suffix(".tmp"), garbage=3)
                doc.close()
                pdf.with_suffix(".tmp").replace(pdf)

        meta = {
            "id": doc_id,
            "label": label,
            "manipulation": kind,
            "layout": layout,
            "profile": profile,
            "visible": json.loads(visible.model_dump_json()),
        }
        (OUT / f"{doc_id}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(items) + len(later)} Dokumente in {OUT}")


if __name__ == "__main__":
    main()
