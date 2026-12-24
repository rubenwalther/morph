"""Was Claude schreibt, und was davon laut wird.

Laut ist nur, was dem Nutzer gilt: die Antwort, eine Frage, der Satz zu einer Zeichnung oder Erklärung und bei langen Aufträgen, was er vorhat oder wie weit er
ist. Was Claude zwischen zwei Handlungen nur für sich schreibt ("Das Fenster ging nicht auf. Ich versuche es über die Taskleiste."), sagt er nicht; es steht
höchstens still in der Zeile unter der Figur (gerade.gedanke). Bis v9 zählte nur, ob ein zweiter Satz begonnen hatte: Ein Gedanke aus zwei Sätzen war dann zu hören.

Was es ist, zeigt erst, was danach kommt: ein Werkzeug, das handelt, oder nichts mehr. Das kostet kaum Zeit. Claude Code liefert den Text einer Antwort in einem
Zug (mit Opus 5.6 nachgemessen am 23.12.: 0 bis 0.6 s für bis zu 384 Zeichen, und das Ergebnis 4 ms nach dem letzten), und den Ton macht die Stimme inzwischen schon
(vorbereite). Nur wer noch nichts getan hat und lange redet, erklärt sicher etwas: Dann beginnt er, während Claude noch schreibt.

Der Schlusssatz eines Auftrags geht durch rest(): Was davon schon zu hören war, sagt er nicht nochmals, auch nicht mit etwas anderen Worten.
"""
from __future__ import annotations

import difflib
import re
import threading
import time

from .mund import enden, saetze

# Manchmal schreibt das Modell sein Denken als Text ("<thinking_mode> ... </thinking_mode>", 22.12.): nie vorlesen, nie zeigen
_MARKE = r"(?:antml:)?(?:thinking|reflection|scratchpad)\w*"
DENKEN = re.compile(rf"<({_MARKE})\b[^>]*>.*?</\1\s*>\s*", re.S | re.I)
EINZELNE = re.compile(rf"</?{_MARKE}\b[^>]*>\s*", re.I)
ANFANG = re.compile(rf"<(?:{_MARKE}\b.*|/?[a-z:_]{{0,24}})$", re.S | re.I)  # noch nicht zu Ende gedacht, oder vielleicht beginnt hier so eine Marke


def ohne_denken(text: str) -> str:
    return EINZELNE.sub("", DENKEN.sub("", text)).strip()


DAZU = frozenset({"zeichne", "zeige", "erklaere", "fuehre", "gespraech"})  # der Text davor ist der Satz dazu
LANG = ((3, 200), (5, 400))  # so viele Sätze oder Zeichen am Stück: Er erklärt etwas, und niemand soll auf das Ende warten. Das Zweite, wenn er schon etwas getan hat
STAND_S = 30.0  # so lange war bei einem langen Auftrag nichts zu hören: Dann darf ein gemeldeter Stand laut sein
GLEICH = 0.85  # so ähnlich (Wort für Wort) ist es derselbe Satz nochmals
_ZAEHLT = re.compile(r"\d|^(?:nicht|nichts|kein\w*|nie|ohne|not|no|never|without)$")  # daran hängt der Sinn: anders heisst neu


def dasselbe(a: str, b: str) -> bool:
    """Sagt Satz b dasselbe wie a, nur mit einem Wörtchen mehr oder weniger? Andere Zahlen oder ein "nicht" machen ihn neu."""
    x, y = (re.findall(r"[\w.]*\w", t.lower()) for t in (a, b))
    return bool(x and y) and sorted(w for w in x if _ZAEHLT.search(w)) == sorted(w for w in y if _ZAEHLT.search(w)) and difflib.SequenceMatcher(None, x, y, False).ratio() >= GLEICH


class Satzstrom:
    vorbereite = staticmethod(lambda satz: None)  # vom Hauptprogramm: den Ton schon machen, bevor feststeht, ob er gebraucht wird
    gedanke = staticmethod(lambda text: None)  # vom Hauptprogramm: was Claude nur für sich schrieb, still zeigen

    def __init__(self, sage, uhr=time.monotonic):
        self.sage, self.uhr = sage, uhr  # sage: ein fertiger Satz für Stimme und Blase
        self._sperre = threading.Lock()
        self.an = False
        self._neu()

    def _neu(self) -> None:
        self._roh, self._bis, self._bereit, self._gesagt, self._aktion, self._frei = "", 0, 0, "", False, False

    def beginne(self, an: bool = True) -> None:
        """Ein neuer Auftrag. an False: erst am Schluss reden, wie früher (Stimme aus, lange Aufträge)."""
        with self._sperre:
            self.an, self.verstummt = an, False
            self._davor: list[str] = []  # was in früheren Antworten dieses Auftrags schon zu hören war
            self._gehandelt, self._laut_um = False, self.uhr()
            self._neu()

    nr = 0  # die wievielte Antwort von Claude: Ein Aufruf aus derselben Antwort kennt das Ergebnis des vorigen noch nicht (werkzeuge)
    verstummt = _gehandelt = False  # _gehandelt: In diesem Auftrag hat er schon etwas getan, was er schreibt, kann also ein Gedanke dazwischen sein
    _davor: list[str] = []
    _laut_um = 0.0
    hoert_zu = staticmethod(lambda: False)  # redet der Nutzer gerade?

    def nachricht(self) -> None:
        """Claude beginnt eine neue Antwort (nach einer Aktion)."""
        with self._sperre:
            self.nr += 1
            if self._gesagt:
                self._davor.append(self._gesagt)
            self._neu()
            self.verstummt = self.verstummt and bool(self.hoert_zu())  # er redete hinein, der Auftrag ging trotzdem weiter: Das Ergebnis will er hören

    def aktion(self, name: str = "") -> None:
        """In dieser Antwort folgt ein Werkzeug. Das erste entscheidet, ob der Text davor dem Nutzer gilt. Was er angefangen hat, sagt er zu Ende."""
        with self._sperre:
            erstes, self._aktion = not self._aktion, True
            dazu = name in DAZU
            self._gehandelt = self._gehandelt or not dazu
            text = self._klar().strip()
            if erstes and dazu:  # auch was in derselben Antwort noch dahinter steht
                self._frei = True
            if not (erstes and text):
                return
            if self._frei or name == "stand" and self._davor and self.uhr() - self._laut_um > STAND_S:
                self._alles()
            elif name != "stand":  # beim ersten Plan holt sich `stand` den Satz selbst (vorweg)
                self.gedanke(text)

    def zu(self) -> None:
        """Claude hat diese Antwort zu Ende geschrieben. Ohne Werkzeug ist sie der Schlusssatz, und der kommt gleich über rest()."""
        with self._sperre:
            if self._aktion and self._frei:
                self._alles()

    def vorweg(self) -> str:
        """Was Claude in dieser Antwort vor einer Aktion schrieb und noch niemand hörte (was er vorhat, zu seinem ersten Plan); danach gilt es als gesagt."""
        with self._sperre:
            if not self.an or self.verstummt:
                return ""
            klar = self._klar()
            rest, self._bis, self._gesagt, self._laut_um = klar[self._bis:].strip(), len(klar), klar, self.uhr()
            return rest

    def _klar(self) -> str:
        klar = DENKEN.sub("", self._roh)
        return EINZELNE.sub("", ANFANG.sub("", klar)) if "<" in klar else klar

    def halt(self) -> None:
        """Der Nutzer redet hinein oder drückt Stopp: von dieser Antwort nichts mehr sagen."""
        with self._sperre:
            self.verstummt = True

    @property
    def redet_nur(self) -> bool:
        """Von dieser Antwort war schon etwas zu hören, und es kam noch keine Aktion."""
        return self.an and bool(self._gesagt) and not self._aktion

    def stueck(self, text: str) -> None:
        with self._sperre:
            if not self.an or self.verstummt or not text:
                return
            self._roh += text
            if self._aktion and not self._frei:  # Text hinter einer Handlung derselben Antwort: auch nur für sich
                return
            klar = self._klar()
            ab, fertig = self._bis, []
            for ende in enden(klar[ab:]):
                if klar[ab + ende:].strip():  # der nächste Satz hat begonnen
                    fertig.append(ab + ende)
            if not fertig:
                return
            viele, lang = LANG[self._gehandelt]
            self._frei = self._frei or len(fertig) >= viele or fertig[-1] >= lang
            if self._frei:
                self._sag_bis(klar, fertig)
                return
            for a, b in zip([ab, *fertig], fertig):
                if b > self._bereit:
                    self.vorbereite(klar[a:b].strip())
            self._bereit = max(self._bereit, fertig[-1])

    def _alles(self) -> None:
        """Alles, was von dieser Antwort dasteht, ist für ihn. Unter der Sperre: Nach halt() kommt nichts mehr."""
        if not self.an or self.verstummt:
            return
        self._frei, klar = True, self._klar()
        rest = klar[self._bis:]
        self._sag_bis(klar, [self._bis + e for e in enden(rest)] + ([len(klar)] if rest.strip() else []))

    def _sag_bis(self, klar: str, grenzen: list[int]) -> None:
        for ende in dict.fromkeys(grenzen):
            satz, self._bis = klar[self._bis:ende].strip(), ende
            if satz.strip(" .!").lower() not in ("ok", "okay") and (satz := self._neues(satz)):  # "OK" heisst: Man sieht es ohnehin (hirn.SYSTEM)
                self.sage(satz)
                self._laut_um = self.uhr()
        self._gesagt = klar[:self._bis]

    def _neues(self, satz: str) -> str:
        """Ohne das, was er in einer früheren Antwort dieses Auftrags schon sagte: Nach der letzten Kontrolle wiederholt Claude gern sein Ergebnis."""
        teile, gesagt = satz.split("; "), [alt for g in self._davor for alt in saetze(g)]
        neu = [t for t in teile if not any(dasselbe(alt, t) for alt in gesagt)]
        return satz if len(neu) == len(teile) else (r := "; ".join(neu))[:1].upper() + r[1:]

    def rest(self, text: str) -> str:
        """Was vom Schlusssatz noch zu sagen ist; "" heisst: Er hat es schon gesagt, oder der Nutzer wollte nichts mehr davon hören. War davon noch
        gar nichts zu hören, unterbrach der Nutzer etwas anderes."""
        with self._sperre:
            text = " ".join(text.split())
            if self.verstummt and self._gesagt:
                return ""
            for gesagt in (" ".join(g.split()) for g in (self._gesagt, *reversed(self._davor))):
                if gesagt and text.startswith(gesagt):
                    text = text[len(gesagt):].strip()
                    break
            return " ".join(filter(None, map(self._neues, saetze(text)))) if self._davor else text

    @property
    def spricht_davon(self) -> bool:
        """War von dieser Antwort schon etwas zu hören?"""
        return bool(self._gesagt)

    @property
    def schon(self) -> bool:
        """War in diesem Auftrag schon etwas davon zu hören?"""
        return bool(self._gesagt or self._davor)
