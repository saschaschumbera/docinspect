"""Rendert eine Abrechnung als PDF in einem von drei Layouts (eingebettete TTF-Schriften)."""

from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from ..models import Payslip

MONTHS = [
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
]

_FONT_CANDIDATES = {
    "sans": ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "serif": ["C:/Windows/Fonts/times.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"],
    "mono": ["C:/Windows/Fonts/cour.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
}
LAYOUTS = {"modern": "sans", "classic": "serif", "legacy": "mono"}


def _font(kind: str) -> str:
    name = f"di-{kind}"
    if name not in pdfmetrics.getRegisteredFontNames():
        path = next((p for p in _FONT_CANDIDATES[kind] if Path(p).exists()), None)
        if path is None:
            raise FileNotFoundError(f"Keine Schrift für '{kind}' gefunden: {_FONT_CANDIDATES[kind]}")
        pdfmetrics.registerFont(TTFont(name, path))
    return name


def de_amount(x: Decimal) -> str:
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def render(
    p: Payslip, path: str | Path, layout: str = "modern", lines: list[tuple[str, Decimal]] | None = None
) -> None:
    font = _font(LAYOUTS[layout])
    c = Canvas(str(path), pagesize=A4)
    c.setTitle(f"Entgeltabrechnung {MONTHS[p.period_month - 1]} {p.period_year}")
    w, h = A4
    left, right = 50, w - 50
    small, normal, big = (8, 9, 13) if layout == "legacy" else (8, 9.5, 15)

    def text(x, y, s, size=normal, gray=0.0):
        c.setFillGray(gray)
        c.setFont(font, size)
        c.drawString(x, y, s)

    def amount(y, value, x=right):
        c.setFillGray(0)
        c.setFont(font, normal)
        c.drawRightString(x, y, de_amount(value))

    # Kopf: Arbeitgeber und Titel (Position je Layout verschieden)
    y = h - 60
    if layout == "modern":
        c.setFillGray(0.92)
        c.rect(left - 10, y - 38, right - left + 20, 52, stroke=0, fill=1)
    text(left, y, p.employer_name, big)
    text(left, y - 16, p.employer_address, small)
    if p.betriebsnummer:
        text(left, y - 28, f"Betriebsnummer {p.betriebsnummer}", small)
    title = f"Entgeltabrechnung {MONTHS[p.period_month - 1]} {p.period_year}"
    if layout == "classic":
        text(left, y - 60, title, big)
        y -= 90
    else:
        c.setFont(font, normal)
        c.drawRightString(right, y, title)
        y -= 70

    # Stammdaten
    kinder = "–" if p.pv_kinder is None else str(p.pv_kinder)
    master = [
        ("Name", p.employee_name),
        ("Geburtsdatum", p.birth_date.strftime("%d.%m.%Y") if p.birth_date else ""),
        ("Versicherungsnummer", p.sv_nummer or ""),
        ("Steuer-ID", p.steuer_id or ""),
        ("Steuerklasse / Kinder (PV)", f"{p.steuerklasse} / {kinder}"),
        ("Bundesland", p.bundesland),
        ("Eintritt", p.entry_date.strftime("%d.%m.%Y") if p.entry_date else ""),
    ]
    col = 2 if layout == "modern" else 1
    for i, (label, value) in enumerate(master):
        x = left + (i % col) * 260
        row_y = y - (i // col) * 14
        text(x, row_y, label, small, 0.35)
        text(x + (145 if layout == "legacy" else 120), row_y, value)
    y -= (len(master) + col - 1) // col * 14 + 24

    def section(title_s, rows, y):
        text(left, y, title_s, normal + 1)
        y -= 6
        c.setStrokeGray(0.6)
        c.line(left, y, right, y)
        y -= 14
        for i, (label, value) in enumerate(rows):
            if layout == "modern" and i % 2 == 1:
                c.setFillGray(0.92)
                c.rect(left - 4, y - 4, right - left + 8, 14, stroke=0, fill=1)
            text(left, y, label)
            amount(y, value)
            y -= 15
        return y - 12

    y = section("Bezüge", (lines or [("Gehalt", p.brutto)]) + [("Gesamtbrutto", p.brutto)], y)
    deductions = [
        ("Lohnsteuer", p.lohnsteuer),
        ("Solidaritätszuschlag", p.soli),
        ("Kirchensteuer", p.kirchensteuer),
        ("Krankenversicherung AN", p.kv_an),
        ("Pflegeversicherung AN", p.pv_an),
        ("Rentenversicherung AN", p.rv_an),
        ("Arbeitslosenversicherung AN", p.av_an),
    ]
    y = section("Gesetzliche Abzüge", deductions, y)
    rows = [("Nettoverdienst", p.netto)]
    if p.sonstige_abzuege:
        rows.append(("Vermögenswirksame Leistung / sonstige Abzüge", p.sonstige_abzuege))
    rows.append(("Auszahlungsbetrag", p.auszahlung))
    y = section("Netto", rows, y)
    if p.ytd_brutto is not None:
        y = section("Jahreswerte", [("Gesamtbrutto lfd. Jahr", p.ytd_brutto)], y)

    if p.issue_date:
        text(left, 70, f"Erstellt am {p.issue_date:%d.%m.%Y}", small, 0.35)
    text(left, 50, "MUSTER – synthetisches Testdokument (DocInspect), keine echte Abrechnung", small, 0.55)
    c.save()
