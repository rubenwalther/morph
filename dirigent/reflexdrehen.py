"""Die Stellschrauben eines Reflexes: Zahlen, an denen Morph selbst dreht, ohne jedes Mal Claude zu fragen.

Im Programm steht `abstand = stell("abstand", 120, 40, 300)`: Name, Wert, von, bis. Nach einer Runde spielt Morph kurze Abschnitte, abwechselnd mit dem besten und mit einem neuen Wert, und vergleicht jeden neuen nur mit
seinen Nachbarn davor und danach: Wird das Spiel selbst schwerer oder leichter, trifft das beide gleich. Zufall gibt es in jedem Spiel, darum gilt ein Wert erst, wenn er zweimal gewann. Klar schlechter ist er nach einem Mal.
Hier steht nur das Suchen; spielen, messen und zeigen kann der Kern (reflexe.Reflexe.drehe).
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

SCHRAUBEN_MAX = 6
SCHRITT, KLEINSTER = 0.25, 0.05  # um so viel des Bereichs verstellt er zuerst; feiner als das sucht er nicht
KLAR = 0.12  # um so viel des besten muss ein neuer besser sein, damit es nicht Zufall ist, und um so viel schlechter, damit einmal genügt


@dataclass(frozen=True)
class Schraube:
    name: str
    wert: float
    von: float
    bis: float
    zeile: int  # wo der Wert im Programm steht: Zeile ab 1, in Byte von und bis
    ab: int
    ende: int

    @property
    def ganz(self) -> bool:
        return all(type(v) is int for v in (self.wert, self.von, self.bis))

    def passend(self, wert: float) -> float:
        wert = min(max(wert, self.von), self.bis)
        return round(wert) if self.ganz else float(f"{wert:.4g}")


def _zahl(k) -> float | None:
    if isinstance(k, ast.UnaryOp) and isinstance(k.op, ast.USub):
        return None if (z := _zahl(k.operand)) is None else -z
    return k.value if isinstance(k, ast.Constant) and type(k.value) in (int, float) else None


def schrauben(quelle: str) -> list[Schraube]:
    """Was sich in diesem Programm drehen lässt: jede mit festem Namen, festem Wert und Bereich. Steht ein Name zweimal da, gilt keine davon: Dann wüsste niemand, welche."""
    try:
        baum = ast.parse(quelle)
    except SyntaxError:
        return []
    aus: dict[str, Schraube | None] = {}
    for k in sorted((k for k in ast.walk(baum) if isinstance(k, ast.Call) and isinstance(k.func, ast.Name) and k.func.id == "stell"), key=lambda k: (k.lineno, k.col_offset)):
        if len(k.args) != 4 or not isinstance(k.args[0], ast.Constant) or type(k.args[0].value) is not str:
            continue
        name, wert, von, bis = k.args[0].value, *(_zahl(a) for a in k.args[1:])
        w = k.args[1]
        gut = None not in (wert, von, bis) and von < bis and von <= wert <= bis and w.lineno == w.end_lineno
        aus[name] = Schraube(name, wert, von, bis, w.lineno, w.col_offset, w.end_col_offset) if gut and name not in aus else None
    return [s for s in aus.values() if s is not None][:SCHRAUBEN_MAX]


def setze(quelle: str, werte: dict[str, float]) -> str:
    """Dasselbe Programm mit diesen Werten."""
    zeilen = quelle.split("\n")
    for s in sorted(schrauben(quelle), key=lambda s: (-s.zeile, -s.ab)):
        if s.name in werte:
            z = zeilen[s.zeile - 1].encode()
            zeilen[s.zeile - 1] = (z[:s.ab] + f"{werte[s.name]:g}".encode() + z[s.ende:]).decode()
    return "\n".join(zeilen)


class Suche:
    """Welcher Wert kommt als Nächstes dran, und was gilt? `naechster()` gibt die Werte für den nächsten Abschnitt, `gemessen(zuwachs)` nimmt, was er brachte. Kein Wissen darüber, was gemessen wird; mehr ist besser."""

    def __init__(self, alle: list[Schraube], schon: set | None = None):
        self.alle, self.werte = {s.name: s for s in alle}, {s.name: s.wert for s in alle}  # werte: die besten bisher
        self.schritt = dict.fromkeys(self.alle, SCHRITT)
        self.schon = schon if schon is not None else set()  # (Name, Wert, die übrigen Werte), die schon dran waren
        self.offen = [(n, r) for n in self.alle for r in (1, -1)]
        self.kandidat: tuple[str, float, int] | None = None
        self.basis: list[float] = []  # die letzten zwei Abschnitte mit dem besten
        self.neu: list[float] = []  # was der Kandidat bisher brachte, je mit dem Abschnitt des besten davor
        self.dran, self.ergebnisse = "basis", []  # ergebnisse: (Name, alter Wert, neuer Wert, gilt, Mittel alt, Mittel neu)
        self._paare: list[tuple[float, float]] = []

    def _nimm(self) -> bool:
        """Der nächste Kandidat. False: Es gibt keinen mehr, der sich lohnt."""
        while self.offen:
            name, richtung = self.offen.pop(0)
            s, jetzt = self.alle[name], self.werte[name]
            wert = s.passend(jetzt + richtung * self.schritt[name] * (s.bis - s.von))
            marke = name, wert, tuple(sorted((n, w) for n, w in self.werte.items() if n != name))
            if wert != jetzt and marke not in self.schon:
                self.schon.add(marke)
                self.kandidat, self._paare = (name, wert, richtung), []
                return True
        if feiner := [n for n in self.alle if self.schritt[n] / 2 >= KLEINSTER and (self.alle[n].bis - self.alle[n].von > 2 or not self.alle[n].ganz)]:
            for n in feiner:
                self.schritt[n] /= 2
            self.offen = [(n, r) for n in feiner for r in (1, -1)]
            return self._nimm()
        return False

    def naechster(self) -> dict[str, float] | None:
        """Die Werte für den nächsten Abschnitt; None: Es gibt nichts mehr zu versuchen."""
        if self.dran == "basis":
            return dict(self.werte)
        if self.kandidat is None and not self._nimm():
            return None
        return self.werte | {self.kandidat[0]: self.kandidat[1]}

    def gemessen(self, zuwachs: float) -> None:
        if self.dran == "basis":
            self.basis = [*self.basis, zuwachs][-2:]
            self.dran = "neu"
            if self.neu:  # der Kandidat lief zwischen zwei Abschnitten des besten: Damit vergleicht er ihn
                self._paare.append((sum(self.basis) / len(self.basis), self.neu.pop()))
                self._entscheide()
            return
        self.neu.append(zuwachs)
        self.dran = "basis"
        if zuwachs < self.basis[-1] - 2 * KLAR * max(abs(self.basis[-1]), 1e-9) - 1e-9 and not self._paare:  # klar schlechter: keinen Abschnitt mehr dafür
            self._paare.append((self.basis[-1], self.neu.pop()))
            self.dran = "neu"
            self._entscheide()

    def _entscheide(self) -> None:
        name, wert, richtung = self.kandidat
        siege = sum(n > b + KLAR * max(abs(b), 1e-9) for b, n in self._paare)
        alt, neu = (sum(p[i] for p in self._paare) / len(self._paare) for i in (0, 1))
        if siege >= 2:
            self.ergebnisse.append((name, self.werte[name], wert, True, alt, neu))
            self.werte[name] = wert
            self.offen.insert(0, (name, richtung))  # in dieselbe Richtung weiter, solange es besser wird
            self.basis = [neu]
            self.kandidat = None
        elif len(self._paare) - siege >= (1 if siege == 0 else 2):
            self.ergebnisse.append((name, self.werte[name], wert, False, alt, neu))
            self.kandidat = None
