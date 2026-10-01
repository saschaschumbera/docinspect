"""Formale PDF-Prüfungen: Spuren nachträglicher Bearbeitung.

Erkennt den typischen Fälscher-Workflow "Wert mit weißem Kasten überdecken,
neuen Wert darüberschreiben" — ohne KI, direkt aus der PDF-Struktur.
Gilt nur für digital erzeugte PDFs; Scans haben keine Text-/Fontstruktur.
"""

import re
import statistics
from collections import Counter
from pathlib import Path

import fitz

from .models import Finding

_AMOUNT_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*,\d{2}$")
_HAS_AMOUNT = re.compile(r"\d,\d{2}\b|\d{4,}")
_WHITE = 0.95
_MIN_CONTRAST = 0.15  # Helligkeitsabstand Text ↔ Hintergrund, darunter für Menschen praktisch unsichtbar


def _family(font: str) -> str:
    """'ABCDEF+ArialMT' / 'Arial-BoldMT' → 'arial'."""
    name = font.split("+", 1)[-1]
    name = re.split(r"[-,]", name)[0]
    return re.sub(r"(PSMT|MT|PS)$", "", name).lower()


def _span_text(span: dict) -> str:
    return "".join(chr(c[0]) for c in span["chars"]).strip()


def _overlap_ratio(a: fitz.Rect, b: fitz.Rect) -> float:
    inter = a & b
    if inter.is_empty or a.is_empty:
        return 0.0
    return inter.get_area() / a.get_area()


def _luminance(color) -> float:
    """Helligkeit 0 (schwarz) … 1 (weiß) aus Grau, RGB oder CMYK."""
    if not color:
        return 0.0
    if len(color) == 1:
        return float(color[0])
    if len(color) == 4:  # CMYK → RGB (PyMuPDF liefert meist schon RGB)
        c, m, y, k = color
        color = ((1 - c) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    r, g, b = color[:3]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _is_white(color) -> bool:
    return bool(color) and _luminance(color) >= _WHITE


def is_scan(page: fitz.Page, text: str) -> bool:
    """Bild-PDF: kaum Beträge in der sichtbaren Textebene, aber ein Bild auf der Seite."""
    return len(_HAS_AMOUNT.findall(text)) < 5 and bool(page.get_images())


def _spans(page: fitz.Page) -> list[tuple[dict, bool, bool]]:
    """Alle Textspans der Seite mit zwei Markierungen:
    covered   — später von einer weißen Fläche überdeckt (Wert "überklebt")
    invisible — für Menschen unsichtbar: Darstellungsmodus 3, transparent, winzig oder kaum Kontrast
                zum Hintergrund (oberste Fläche darunter, sonst weißes Papier). Versteckter Text könnte
                Anweisungen an die KI oder erfundene Werte enthalten, die sonst die Belegprüfung bestünden."""
    fills = [d for d in page.get_drawings() if d.get("fill") and "f" in (d.get("type") or "")]
    white_fills = [d for d in fills if _is_white(d["fill"])]
    out = []
    for span in page.get_texttrace():
        if not _span_text(span):
            continue
        rect = fitz.Rect(span["bbox"])
        covered = any(d["seqno"] > span["seqno"] and _overlap_ratio(rect, d["rect"]) > 0.5 for d in white_fills)
        below = [d for d in fills if d["seqno"] < span["seqno"] and _overlap_ratio(rect, d["rect"]) > 0.5]
        background = _luminance(max(below, key=lambda d: d["seqno"])["fill"]) if below else 1.0
        invisible = (span["type"] == 3 or span.get("opacity", 1) < 0.05 or span["size"] < 1
                     or abs(_luminance(span["color"]) - background) < _MIN_CONTRAST)
        out.append((span, covered, invisible))
    return out


def lines_from_words(words: list[tuple]) -> str:
    """Wörter (x0, y0, x1, y1, text, …) nach Lage zu Zeilen ordnen statt nach Textblock:
    Ein nachträglich eingefügter Wert steht in einem eigenen Block, gehört optisch aber
    in die Zeile daneben."""
    items = sorted(((w[1] + w[3]) / 2, w[0], w[4]) for w in words)
    lines: list[list[tuple[float, float, str]]] = []
    for w in items:
        if lines and abs(w[0] - lines[-1][0][0]) <= 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return "\n".join(" ".join(t for _, _, t in sorted(line, key=lambda w: w[1])) for line in lines)


def page_visible_text(page: fitz.Page) -> str:
    """Text, wie ihn ein Mensch sieht.

    Nutzt MuPDFs Worterkennung (setzt Leerzeichen auch bei einzeln positionierten
    Wörtern, z. B. DATEV) und entfernt Wörter, die zu einem weiß überdeckten Span
    gehören. Der darübergeschriebene neue Wert bleibt erhalten, weil er nicht Teil
    des verdeckten Textes ist.
    """
    hidden = [(fitz.Rect(span["bbox"]), _span_text(span)) for span, covered, invisible in _spans(page)
              if covered or invisible]
    words = [w for w in page.get_text("words")
             if not any(w[4] in text and _overlap_ratio(fitz.Rect(w[:4]), r) > 0.5 for r, text in hidden)]
    return lines_from_words(words)


def visible_text(doc: fitz.Document) -> str:
    return "\n".join(page_visible_text(page) for page in doc)


def invisible_text(doc: fitz.Document) -> Finding:
    # Gescannte Seiten tragen oft eine unsichtbare OCR-Textebene über dem Bild — dort normal.
    # Ein Bild allein (Firmenlogo) macht eine Seite aber nicht zum Scan.
    hidden = [_span_text(span) for page in doc if not is_scan(page, page_visible_text(page))
              for span, _, invisible in _spans(page) if invisible]
    return Finding(
        rule_id="PDF_UNSICHTBAR", severity="soft", passed=not hidden,
        message="Kein für Menschen unsichtbarer Text im Dokument (wird nicht an die KI gegeben)",
        actual=", ".join(hidden)[:300] if hidden else None,
    )


def covered_text(doc: fitz.Document) -> Finding:
    hidden = [_span_text(span) for page in doc for span, covered, _ in _spans(page) if covered]
    return Finding(
        rule_id="PDF_VERDECKT", severity="hard", passed=not hidden,
        message="Kein Text wird von nachträglich gezeichneten weißen Flächen verdeckt",
        actual=", ".join(hidden) if hidden else None,
    )


def amount_fonts(doc: fitz.Document) -> Finding:
    spans = []
    for page in doc:
        for span in page.get_texttrace():
            text = _span_text(span)
            if _AMOUNT_RE.match(text):
                spans.append((text, _family(span["font"])))
    if len(spans) < 3:
        return Finding(rule_id="PDF_SCHRIFT", severity="info", passed=True,
                       message="Zu wenige Beträge als Text gefunden (Scan?), Schriftprüfung entfällt")
    main, _ = Counter(f for _, f in spans).most_common(1)[0]
    odd = [f"{text} ({font})" for text, font in spans if font != main]
    return Finding(
        rule_id="PDF_SCHRIFT", severity="hard", passed=not odd,
        message="Alle Beträge sind in derselben Schriftart gesetzt",
        expected=main, actual=", ".join(odd) if odd else None,
    )


def incremental_updates(raw: bytes) -> Finding:
    count = raw.count(b"%%EOF")
    return Finding(
        rule_id="PDF_NACHTRAG", severity="soft", passed=count <= 1,
        message="PDF wurde nicht nachträglich inkrementell gespeichert (legitim z. B. bei Signaturen)",
        expected="1 Speicherstand", actual=f"{count} Speicherstände",
    )


# --- Strukturspuren nachträglicher Bearbeitung -------------------------------------------------

def appended_content(doc: fitz.Document) -> Finding:
    """Werkzeuge, die Text nachträglich einfügen, hängen ihn meist als zusätzlichen Inhaltsblock an.
    Alle geprüften Lohnprogramme (DATEV, Lexware, Abacus, Power-Lohn) erzeugen genau einen je Seite."""
    pages = [str(i + 1) for i, page in enumerate(doc) if len(page.get_contents()) > 1]
    return Finding(
        rule_id="PDF_ANGEHAENGT", severity="soft", passed=not pages,
        message="Seiteninhalt besteht aus einem Block (keine nachträglich angehängten Inhalte)",
        actual=f"mehrere Inhaltsblöcke auf Seite {', '.join(pages)}" if pages else None,
    )


_FONT_SUFFIX = re.compile(r"(regular|book|normal|psmt|mt)$")


def _font_key(basefont: str) -> str:
    """Schriftfamilie samt Schnitt: 'AAAAAA+ArialMT' und 'Arial Regular' → 'arial', 'Arial-BoldMT' → 'arialbold'."""
    name = re.sub(r"[\s,\-]", "", basefont.split("+", 1)[-1].lower())
    while (shorter := _FONT_SUFFIX.sub("", name)) != name:
        name = shorter
    return name


def duplicate_fonts(doc: fitz.Document) -> Finding:
    """Dieselbe Schrift im selben Schnitt mehrfach eingebettet — typisch, wenn ein Bearbeitungsprogramm
    für eingefügten Text die Schrift ein zweites Mal einbettet. Kommt auch bei manchen Exporten vor
    (Word), daher nur ein Hinweis."""
    dups = set()
    for page in doc:
        seen: dict[str, set[int]] = {}
        for xref, *_rest in page.get_fonts():
            seen.setdefault(_font_key(_rest[2]), set()).add(xref)
        dups |= {k for k, xrefs in seen.items() if len(xrefs) > 1}
    return Finding(
        rule_id="PDF_SCHRIFT_DOPPELT", severity="soft", passed=not dups,
        message="Jede Schrift ist nur einmal eingebettet",
        actual=f"mehrfach eingebettet: {', '.join(sorted(dups))}" if dups else None,
    )


def _amount_geometry(page: fitz.Page) -> list[dict]:
    """Betrag mit Schriftgröße, Grundlinie und rechter Kante der letzten Ziffer (ein DATEV-Minus dahinter zählt nicht)."""
    out, others = [], []
    for span, covered, invisible in _spans(page):
        if covered or invisible:
            continue
        text = _span_text(span)
        digits = [c for c in span["chars"] if chr(c[0]).isdigit()]
        entry = {"text": text, "size": span["size"], "base": span["chars"][0][2][1],
                 "x0": span["bbox"][0], "right": digits[-1][3][2] if digits else span["bbox"][2]}
        (out if _AMOUNT_RE.match(text) else others).append(entry)
    for a in out:  # Grundlinie der Beschriftung links in derselben Zeile
        row = [o["base"] for o in others if o["x0"] < a["x0"] and abs(o["base"] - a["base"]) < 3]
        a["label_base"] = min(row, key=lambda b: abs(b - a["base"])) if row else None
    return out


def amount_geometry(doc: fitz.Document) -> Finding:
    """Computerschrift ist exakt: Beträge einer Spalte haben dieselbe Größe, enden auf derselben rechten
    Kante und sitzen auf der Grundlinie ihrer Zeile. Ein nachträglich gesetzter Wert weicht oft ab."""
    issues = []
    for page in doc:
        amounts = sorted(_amount_geometry(page), key=lambda a: a["right"])
        columns: list[list[dict]] = []
        for a in amounts:  # Spalten: rechte Kanten, die höchstens 2 pt auseinanderliegen
            if columns and a["right"] - columns[-1][-1]["right"] <= 2:
                columns[-1].append(a)
            else:
                columns.append([a])
        for col in (c for c in columns if len(c) >= 3):
            right = statistics.median(a["right"] for a in col)
            size = statistics.median(a["size"] for a in col)
            for a in col:
                if abs(a["size"] - size) > 0.2:
                    issues.append(f"{a['text']}: Schriftgröße {a['size']:.1f} statt {size:.1f}")
                elif abs(a["right"] - right) > 0.3:
                    issues.append(f"{a['text']}: rechte Kante {a['right'] - right:+.1f} pt neben der Spalte")
        for a in amounts:
            if a["label_base"] is not None and 0.5 < abs(a["base"] - a["label_base"]) < 3:
                issues.append(f"{a['text']}: {a['base'] - a['label_base']:+.1f} pt neben der Zeilengrundlinie")
    return Finding(
        rule_id="PDF_GEOMETRIE", severity="soft", passed=not issues,
        message="Beträge einer Spalte haben dieselbe Schriftgröße, rechte Kante und Zeilengrundlinie",
        actual="; ".join(issues[:6]) if issues else None,
    )


# --- Pixel-Forensik für Scans ----------------------------------------------------------------

_SCAN_DPI = 200


def _gray(page: fitz.Page):
    import numpy as np
    pix = page.get_pixmap(dpi=_SCAN_DPI, colorspace=fitz.csGRAY)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).astype(float)


def painted_over(doc: fitz.Document) -> Finding:
    """Übermalte Stellen in Scans: Ein Scan hat nie reines Weiß, Papier ist leicht grau. Wer einen Wert
    in einem Bildprogramm mit Weiß übermalt, hinterlässt Flächen, die heller sind als das Papier.
    Nur bei sichtbarem Papierton (sonst kein Kontrast) und ohne Seitenränder (Scannerdeckel)."""
    import numpy as np
    tile, spots = 12, []
    for number, page in enumerate(doc, 1):
        if not is_scan(page, page_visible_text(page)):
            continue
        img = _gray(page)
        paper = float(np.median(img))
        if paper > 248:
            continue  # Papier bereits weiß — übermalte Flächen wären nicht unterscheidbar
        h, w = img.shape
        bright = []
        for y in range(int(h * 0.05), int(h * 0.95) - tile, tile):
            for x in range(int(w * 0.05), int(w * 0.95) - tile, tile):
                block = img[y:y + tile, x:x + tile]
                background = block[block > paper - 30]
                if background.size > 0.6 * block.size and np.median(background) > paper + 9:
                    bright.append((x, y))
        if len(bright) >= 3:
            xs, ys = [b[0] for b in bright], [b[1] for b in bright]
            k = 72 / _SCAN_DPI
            spots.append(f"Seite {number}: {len(bright)} zu helle Flächen um x={min(xs) * k:.0f}–{(max(xs) + tile) * k:.0f} pt, "
                         f"y={min(ys) * k:.0f}–{(max(ys) + tile) * k:.0f} pt")
    return Finding(
        rule_id="SCAN_UEBERMALT", severity="soft", passed=not spots,
        message="Keine Flächen im Scan, die heller sind als das Papier (übermalte Werte)",
        actual="; ".join(spots) if spots else None,
    )


# Programme, in denen Lohnprogramme keine Abrechnungen erzeugen. Druckertreiber (Print to PDF,
# Ghostscript, PDF24 Creator), Scanner und Programmbibliotheken sind bewusst nicht gelistet —
# über sie geben echte Lohnprogramme und Portale ihre PDFs aus.
_AUTHORING_TOOLS = re.compile(
    r"\b(?:Microsoft[®\s]*(?:Office\s*)?(?:Word|Excel|PowerPoint)|LibreOffice|OpenOffice|Google Docs|"
    r"Canva|InDesign|Photoshop|Illustrator|GIMP|Affinity|"
    r"iLovePDF|Smallpdf|Sejda|PDFescape|PDF-XChange Editor|Foxit (?:PhantomPDF|PDF Editor)|Nitro (?:PDF )?Pro|"
    r"Acrobat (?:Pro|Standard))\b", re.I)
# Gängige Wörter, die nur als vollständiger Creator ein Büroprogramm sind (LibreOffice/Apple schreiben
# "Writer", "Calc", "Pages") — als Wortteil träfen sie virtuelle Drucker wie "CutePDF Writer".
_AUTHORING_EXACT = re.compile(r"Writer|Calc|Pages", re.I)


def authoring_tool(doc: fitz.Document) -> Finding:
    meta = doc.metadata or {}
    values = [(meta.get(key) or "").strip() for key in ("creator", "producer")]
    found = sorted({m.group(0) for v in values for m in _AUTHORING_TOOLS.finditer(v)}
                   | {v for v in values if _AUTHORING_EXACT.fullmatch(v)})
    return Finding(
        rule_id="PDF_ERZEUGER", severity="soft", passed=not found,
        message="Dokument stammt nicht aus einer Textverarbeitung, einem Grafikprogramm oder PDF-Editor",
        actual=f"erzeugt/bearbeitet mit: {', '.join(found)}" if found else None,
    )


def analyze_pdf(path: str | Path) -> list[Finding]:
    raw = Path(path).read_bytes()
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
    except Exception:
        return [Finding(rule_id="PDF_ZUGRIFF", severity="soft", passed=False,
                        message="PDF ist beschädigt oder nicht lesbar — automatische Prüfung nicht möglich")]
    with doc:
        if doc.needs_pass:
            return [Finding(rule_id="PDF_ZUGRIFF", severity="soft", passed=False,
                            message="PDF ist passwortgeschützt — ungeschützte Fassung anfordern")]
        return [covered_text(doc), invisible_text(doc), amount_fonts(doc), amount_geometry(doc),
                duplicate_fonts(doc), appended_content(doc), painted_over(doc), authoring_tool(doc),
                incremental_updates(raw)]
