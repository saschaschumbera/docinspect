"""Fehler der Extraktion: Das Dokument lässt sich nicht (sicher) auslesen — nichts wird geraten."""


class ExtractionError(RuntimeError):
    pass
