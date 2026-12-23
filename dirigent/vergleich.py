"""Misst am PC, welches Modell für welche Art Auftrag taugt: "Vergleich deine Modelle" (mit Sprechtaste).

Wenige feste Aufträge je Art, jedes Modell auf der schnellsten Denkstufe, Opus bei Schwerem dazu auf Stufe 2: So sieht man auch, ob sich mehr Denken
lohnt. Es läuft über das Abo durch denselben Weg wie sonst (abo.AboHirn, vorgewärmt, mit Bild), nur die Hände sind Attrappen: Trocken führt nichts aus,
es prüft bloss, ob der Aufruf stimmt. Vom Bildschirm geht ein einziges Foto mit, dasselbe für alle. Die Tabelle ist klein, und ein Wert je Feld sagt
wenig; darum steht dabei, wie viele Aufträge dahinter sind.
"""
from __future__ import annotations

import re
import statistics
import time
from dataclasses import dataclass
from types import SimpleNamespace

from .konfig import Konfig
from .protokoll import Protokoll
from .tafel import TafelFehler, bereite
from .werkzeuge import EIGENE_NAMEN, OHNE_WIRKUNG, FalscheEingabe, Werkzeuge, pruefe_felder, pruefe_schema

DURCHGAENGE = 2
BEREIT_S = 4.0  # so lange lädt ein vorgewärmter Claude Code am PC höchstens
OPUS, SONNET, HAIKU = "claude-opus-5-6", "claude-sonnet-5-5", "claude-haiku-5-5"
REIHEN = ((HAIKU, "low"), (SONNET, "low"), (OPUS, "low"), (OPUS, "medium"))  # medium nur bei Schwerem
ARTEN = ("bedienen", "fragen", "erklaeren", "zeichnen")
SCHWER = ("erklaeren", "zeichnen")


@dataclass(frozen=True)
class Aufgabe:
    art: str
    de: str
    en: str
    gut: object  # (Werkzeuge der Reihe nach als [(name, eingabe)], Schlusssatz) -> bool


def _formen(rufe) -> list[dict]:
    return [f for name, e in rufe for f in (e.get("formen", []) if name == "zeichne" else [f for s in e.get("schritte", []) for f in s.get("formen", [])] if name == "erklaere" else [])]


AUFGABEN = (
    Aufgabe("bedienen", "Öffne den Editor", "Open Notepad", lambda r, t: bool(r) and r[0][0] == "oeffne"),
    Aufgabe("bedienen", "Geh auf die Wikipedia-Seite über Graz", "Go to the Wikipedia page about Graz", lambda r, t: bool(r) and r[0][0] == "webseite" and "wikipedia" in str(r[0][1]).lower()),
    Aufgabe("fragen", "Was ist die Hauptstadt von Australien?", "What is the capital of Australia?", lambda r, t: "canberra" in t.lower()),
    Aufgabe("fragen", "Wie viel sind 17 Prozent von 2340?", "What is 17 percent of 2340?", lambda r, t: bool(re.search(r"397[.,]8|397 (?:komma|point) (?:acht|eight)|dreihundertsiebenundneunzig", t.lower()))),
    Aufgabe("erklaeren", "Erklär mir die Kettenregel", "Explain the chain rule to me", lambda r, t: any(n == "erklaere" and len(e.get("schritte", [])) >= 3 for n, e in r)),
    Aufgabe("zeichnen", "Zeichne mir den Wasserkreislauf", "Draw me the water cycle", lambda r, t: len(_formen(r)) >= 1),
    Aufgabe("zeichnen", "Zeig mir in 3D, wie ein Triebwerk aufgebaut ist", "Show me in 3D how a jet engine is built", lambda r, t: any(f.get("form") == "modell" and len(f.get("teile", [])) >= 4 for f in _formen(r))),
)


@dataclass
class Wert:
    modell: str
    stufe: str
    art: str
    bis_s: float  # bis zur ersten Handlung, bei einer Antwort bis sie fertig ist (wie bis_aktion_s)
    ganz_s: float
    gegenwert: float
    gut: bool


class _Nichts:
    """Hände, Bühne, Mund und Karte, die es nicht gibt: Jeder Aufruf tut nichts."""

    def __getattr__(self, name):
        return lambda *a, **k: None


class Trocken(Werkzeuge):
    """Dieselben Werkzeuge, aber keines wird ausgeführt."""

    def __init__(self, regeln, stopp, jpeg: bytes, abbild):
        augen = SimpleNamespace(nummer=0, bild=lambda nummer=None: (jpeg, abbild), ruhe=lambda: None, schirm=lambda: (0, 0, abbild.breite, abbild.hoehe))
        haende = _Nichts()
        haende.fenster, haende.uebernommen = lambda: [], lambda: False
        super().__init__(haende, augen, SimpleNamespace(sende=lambda d: None), _Nichts(), _Nichts(), regeln, Protokoll(None), stopp, bild_nach_aktion=False)
        self.rufe: list[tuple[str, dict]] = []

    def fuehre_aus(self, name: str, daten, vom_kasten: bool):
        daten = pruefe_felder(name, daten) if vom_kasten else daten
        if not vom_kasten:
            pruefe_schema(daten, EIGENE_NAMEN[name])
        try:
            for f in _formen([(name, daten)]):
                bereite(f)
        except TafelFehler as e:
            raise FalscheEingabe(str(e)) from None
        self.rufe.append((name, daten))
        return "OK, erledigt und im Bild geprüft.", name not in OHNE_WIRKUNG


def messen(k, daten, stopp, jpeg: bytes, abbild, bau, sprache: str = "de", melde=lambda nr, von: None, aufgaben=AUFGABEN, reihen=REIHEN, durchgaenge: int = DURCHGAENGE, bereit_s: float = BEREIT_S) -> list[Wert]:
    """bau(werkzeuge, konfig, protokoll, daten) -> AboHirn. Bricht mit stopp ab und gibt, was bis dahin gemessen ist. Die Reihen wechseln sich ab, damit
    eine langsame Minute bei Anthropic nicht ein Modell allein trifft."""
    werte: list[Wert] = []
    plan = [(r, a) for _ in range(durchgaenge) for r in reihen for a in aufgaben if r[1] == "low" or a.art in SCHWER]
    hirne: dict = {}
    try:
        for nr, ((modell, stufe), a) in enumerate(plan, 1):
            if stopp.is_set():
                break
            melde(nr, len(plan))
            if (modell, stufe) not in hirne:
                for alt in hirne.values():  # nur einer wartet auf Vorrat
                    alt.verwerfen()
                w = Trocken(k.regeln, stopp, jpeg, abbild)
                hirne[modell, stufe] = bau(w, Konfig({**k.werte, "gehirn": {**k["gehirn"], "modell": modell, "gruendlichkeit": stufe}}, k.regeln), Protokoll(None), daten)
            h = hirne[modell, stufe]
            h.verlauf, h.werkzeuge.rufe = [], []
            h.vorwaermen()
            if stopp.wait(bereit_s):
                break
            h.werkzeuge.satzende = h.werkzeuge.uhr()
            e = h.auftrag(a.en if sprache == "en" else a.de)
            if e.art == "gestoppt":
                break
            bis = (e.zeiten or {}).get("bis_aktion_s")
            werte.append(Wert(modell, stufe, a.art, e.sekunden if bis is None else bis, e.sekunden, e.gegenwert or 0.0, e.art == "fertig" and bool(a.gut(h.werkzeuge.rufe, e.text))))
            if e.art == "fehler" and not e.gegenwert:  # nicht angemeldet, Kontingent leer: alles Weitere scheiterte genauso
                raise RuntimeError(e.text)
    finally:
        for h in hirne.values():
            h.ende()
    return werte


def name_von(modell: str) -> str:
    return next((n for n in ("Opus", "Sonnet", "Haiku", "Fable") if n.lower() in modell), modell)


def tabelle(werte: list[Wert], kopf: list[str]) -> list[list[str]]:
    """Zeilen für Tafel und Konsole: Modell und Stufe, je Art der Median bis zur ersten Handlung, wie viel stimmte, Gegenwert je Auftrag."""
    zeilen = [kopf]
    for modell, stufe in dict.fromkeys((w.modell, w.stufe) for w in werte):
        hier = [w for w in werte if (w.modell, w.stufe) == (modell, stufe)]
        je = [[w.bis_s for w in hier if w.art == a] for a in ARTEN]
        zeilen.append([f"{name_von(modell)} {1 if stufe == 'low' else 2}", *(f"{statistics.median(x):.1f} s" if x else "" for x in je), f"{sum(w.gut for w in hier)}/{len(hier)}",
                       f"{100 * statistics.mean(w.gegenwert for w in hier):.1f} ct"])
    return zeilen


def bestes(werte: list[Wert], art: str) -> tuple[str, float] | None:
    """Das schnellste Modell für diese Art, unter denen, die alles richtig hatten."""
    kandidaten = {}
    for m in dict.fromkeys((w.modell, w.stufe) for w in werte):
        hier = [w for w in werte if (w.modell, w.stufe) == m and w.art == art]
        if hier and all(w.gut for w in hier):
            kandidaten[m] = statistics.median(w.bis_s for w in hier)
    if not kandidaten:
        return None
    m = min(kandidaten, key=kandidaten.get)
    return name_von(m[0]) + (" 2" if m[1] != "low" else ""), kandidaten[m]
