"""Beträge und Zeiträume: Rundung, Toleranz, deutsche Formatierung, Monatsgrenzen."""

import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

TOL = Decimal("0.02")  # Rundungstoleranz in EUR


def cents(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def eur(x: Decimal) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x: Decimal) -> str:
    return f"{(x * 100).normalize():f}".replace(".", ",") + " %"


def close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= TOL


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Erster und letzter Tag des Abrechnungsmonats."""
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
