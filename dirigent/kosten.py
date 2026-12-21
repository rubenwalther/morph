"""Kostenbuch mit harten Grenzen. Preise je Million Tokens in USD (Stand der Doku: 03.11.2026)."""
from __future__ import annotations

import datetime as dt
import json
import threading
from pathlib import Path

PREISE = {  # Eingabe, Ausgabe, Cache lesen, Cache schreiben (5 Minuten)
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),  # experimentell; Stand der Doku: 21.12.2026
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
    "claude-sonnet-5": (2.00, 10.00, 0.20, 2.50),
}
TEUERSTER = (10.00, 50.00, 1.00, 12.50)  # unbekanntes Modell: lieber zu hoch rechnen


class GrenzeErreicht(Exception):
    welche = ""  # "Auftrag", "Tag" oder "Monat", wenn eine Grenze des Kostenbuchs erreicht ist


def preis(modell: str, nutzung, schnell: bool = False) -> float:
    def n(name):
        return getattr(nutzung, name, None) or 0
    ein, aus, lesen, schreiben = PREISE.get(modell, TEUERSTER)
    neu, gelesen, geschrieben = n("input_tokens"), n("cache_read_input_tokens"), n("cache_creation_input_tokens")
    if modell == "claude-haiku-5-5" and neu + gelesen + geschrieben > 100_000:
        ein, aus, lesen, schreiben = (5 * x for x in (ein, aus, lesen, schreiben))
    summe = (neu * ein + n("output_tokens") * aus + gelesen * lesen + geschrieben * schreiben) / 1e6
    return summe * (2 if schnell else 1)


class Kostenbuch:
    def __init__(self, datei: Path, je_auftrag: float, je_tag: float, je_monat: float, heute=dt.date.today):
        self.datei, self.grenzen, self.heute = datei, (je_auftrag, je_tag, je_monat), heute
        self.auftrag = 0.0
        self._sperre = threading.Lock()
        self._tage: dict[str, float] = {}
        if datei.exists():  # kaputtes Kostenbuch: nicht still bei null anfangen
            try:
                self._tage = {str(k): float(v) for k, v in json.loads(datei.read_text(encoding="utf-8")).items()}
            except (ValueError, AttributeError, TypeError) as e:
                raise GrenzeErreicht(f"Kostenbuch unlesbar: {datei}") from e

    def tag(self) -> float:
        return self._tage.get(self.heute().isoformat(), 0.0)

    def monat(self) -> float:
        m = self.heute().isoformat()[:7]
        return sum(v for k, v in self._tage.items() if k.startswith(m))

    def neuer_auftrag(self) -> None:
        self.auftrag = 0.0

    def pruefen(self) -> None:
        for name, ist, soll in zip(("Auftrag", "Tag", "Monat"), (self.auftrag, self.tag(), self.monat()), self.grenzen):
            if ist >= soll:
                e = GrenzeErreicht(f"Kostengrenze je {name} erreicht ({ist:.2f} von {soll:.2f} USD)")
                e.welche = name
                raise e

    def frei(self) -> tuple[float, str]:
        """Was bis zur engsten Grenze noch bleibt, in USD, und welche das ist ("Auftrag", "Tag" oder "Monat")."""
        rest = [(soll - ist, name) for name, ist, soll in zip(("Auftrag", "Tag", "Monat"), (self.auftrag, self.tag(), self.monat()),
                                                                self.grenzen)]
        betrag, name = min(rest, key=lambda r: r[0])
        return max(0.0, betrag), name

    def buchen(self, usd: float) -> None:
        with self._sperre:
            tag = self.heute().isoformat()
            self.auftrag += usd
            self._tage[tag] = self._tage.get(tag, 0.0) + usd
            neu = self.datei.with_suffix(".neu")
            neu.write_text(json.dumps(self._tage, indent=1), encoding="utf-8")
            neu.replace(self.datei)
