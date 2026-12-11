"""Eval Arbeitgeber-Prüfung: echte vs. erfundene Arbeitgeber.

    python eval/run_employer.py      # schreibt eval/results_employer.md (Ergebnisse gecacht)

Die erfundenen Firmen sind die des Synthetik-Generators plus weitere plausible
Namen. Ein Treffer dort ist nicht automatisch ein Fehler — der Name könnte real
existieren; die Belege stehen deshalb im Bericht.
"""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docinspect.employer import check_employer  # noqa: E402
from docinspect.synth.identities import FIRMS  # noqa: E402

CACHE = ROOT / "data" / "employer"

REAL = [
    ("Bank11 für Privatkunden und Handel GmbH", "Hammer Landstraße 91, 41460 Neuss"),
    ("DATEV eG", "Paumgartnerstraße 6-14, 90429 Nürnberg"),
    ("Haufe-Lexware GmbH & Co. KG", "Munzinger Straße 9, 79111 Freiburg"),
    ("Vorwerk SE & Co. KG", "Mühlenweg 17-37, 42275 Wuppertal"),
    ("Teekanne GmbH & Co. KG", "Kevelaerer Straße 21-23, 40549 Düsseldorf"),
    ("bofrost* Dienstleistungs GmbH & Co. KG", "An der Oelmühle 6, 47638 Straelen"),
    ("Personio SE & Co. KG", "Seidlstraße 3, 80335 München"),
    ("Stadtwerke Neuss Energie und Wasser GmbH", "Moselstraße 25-27, 41464 Neuss"),
]
FAKE = list(FIRMS) + [
    ("Rheintal Logistik Service GmbH", "Gewerbestraße 4, 41352 Korschenbroich"),
    ("Mertens & Kaya Gebäudetechnik GmbH", "Lindenallee 19, 50667 Köln"),
    ("Nordlicht Personaldienste GmbH", "Hafenstraße 2, 24103 Kiel"),
]


def _run(item: tuple[str, str, str]) -> dict:
    label, name, address = item
    path = CACHE / f"{label}_{hashlib.md5(name.encode()).hexdigest()[:10]}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    findings = check_employer(name, address)
    row = {
        "label": label,
        "name": name,
        "address": address,
        "findings": [json.loads(f.model_dump_json()) for f in findings],
    }
    path.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  geprüft: {name}", file=sys.stderr)
    return row


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    CACHE.mkdir(parents=True, exist_ok=True)
    items = [("real", n, a) for n, a in REAL] + [("fake", n, a) for n, a in FAKE]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(_run, items))

    def flagged(row):
        return any(not f["passed"] for f in row["findings"])

    real = [r for r in rows if r["label"] == "real"]
    fake = [r for r in rows if r["label"] == "fake"]
    out = [
        "# Eval — Arbeitgeber-Prüfung (Websuche + Belegabruf)",
        "",
        f"- Echte Arbeitgeber ohne Hinweis: **{sum(not flagged(r) for r in real)}/{len(real)}**",
        f"- Erfundene Arbeitgeber mit Hinweis (GELB): **{sum(flagged(r) for r in fake)}/{len(fake)}**",
        "",
        "| Typ | Arbeitgeber | Ergebnis | Detail |",
        "|---|---|---|---|",
    ]
    for r in rows:
        for f in r["findings"]:
            detail = (f.get("actual") or "").replace("|", "/")[:220]
            out.append(f"| {r['label']} | {r['name']} | {f['rule_id']} {'✓' if f['passed'] else '!'} | {detail} |")
    target = ROOT / "eval" / "results_employer.md"
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
