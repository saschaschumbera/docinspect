"""Erfundene Arbeitgeber, Namen und Bundesländer sowie gültige Steuer-IDs und SV-Nummern für das Testset."""

from datetime import date
from random import Random

from ..checksums import steuer_id_check_digit, sv_check_digit

FIRMS = [
    ("Nordwerk Logistik GmbH", "Hafenweg 14, 47119 Duisburg"),
    ("Brennecke Maschinenbau AG", "Industriestraße 3, 33602 Bielefeld"),
    ("Talblick Pflegedienste gGmbH", "Am Kirchberg 7, 01067 Dresden"),
    ("Kessler & Voss Steuerberatung", "Königsallee 88, 40212 Düsseldorf"),
    ("Rheinauen Software GmbH", "Zollhof 2, 40221 Düsseldorf"),
    ("Albrecht Bau GmbH & Co. KG", "Gewerbepark 21, 80939 München"),
    ("Lindner Einzelhandel GmbH", "Marktplatz 5, 70173 Stuttgart"),
]
FIRST = ["Anna", "Jonas", "Leonie", "Murat", "Sophie", "Lukas", "Elena", "Felix", "Katrin", "Daniel"]
LAST = ["Becker", "Hoffmann", "Yilmaz", "Schulz", "Wagner", "Krause", "Nowak", "Richter", "Brandt", "Vogel"]
STATES = ["Nordrhein-Westfalen", "Bayern", "Baden-Württemberg", "Niedersachsen", "Hessen", "Sachsen"]


def make_steuer_id(rng: Random) -> str:
    first10 = str(rng.randint(1, 9)) + "".join(str(rng.randint(0, 9)) for _ in range(9))
    return first10 + str(steuer_id_check_digit(first10))


def make_sv_nummer(rng: Random, birth: date, surname: str) -> str:
    first11 = (
        f"{rng.choice([12, 13, 15, 25, 28, 53, 65]):02d}{birth:%d%m%y}{surname[0].upper()}{rng.randint(0, 99):02d}"
    )
    return first11 + str(sv_check_digit(first11))
