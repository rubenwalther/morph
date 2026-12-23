"""Claude schreibt noch, und der erste Satz ist schon zu hören.

Früher wartete die Stimme, bis die ganze Antwort da war. Jetzt geht jeder Satz an sie, sobald der nächste begonnen hat. Nur dann: Steht vor einer
Aktion ein einzelner Satz ("Ich öffne Spotify."), bleibt er wie bisher in der Sprechblase, sonst redete er bei jedem Klick.

Der Schlusssatz eines Auftrags geht durch rest(): Was davon schon zu hören war, sagt er nicht nochmals.
"""
from __future__ import annotations

import re
import threading

from .mund import enden

# Manchmal schreibt das Modell sein Denken als Text ("<thinking_mode> ... </thinking_mode>", 22.12.): nie vorlesen, nie zeigen
_MARKE = r"(?:antml:)?(?:thinking|reflection|scratchpad)\w*"
DENKEN = re.compile(rf"<({_MARKE})\b[^>]*>.*?</\1\s*>\s*", re.S | re.I)
EINZELNE = re.compile(rf"</?{_MARKE}\b[^>]*>\s*", re.I)
ANFANG = re.compile(rf"<(?:{_MARKE}\b.*|/?[a-z:_]{{0,24}})$", re.S | re.I)  # noch nicht zu Ende gedacht, oder vielleicht beginnt hier so eine Marke


def ohne_denken(text: str) -> str:
    return EINZELNE.sub("", DENKEN.sub("", text)).strip()


class Satzstrom:
    def __init__(self, sage):
        self.sage = sage  # ein fertiger Satz für Stimme und Blase
        self._sperre = threading.Lock()
        self.an = False
        self._neu()

    def _neu(self) -> None:
        self._roh, self._bis, self._gesagt, self._aktion = "", 0, "", False

    def beginne(self, an: bool = True) -> None:
        """Ein neuer Auftrag. an False: erst am Schluss reden, wie früher (Stimme aus, lange Aufträge)."""
        with self._sperre:
            self.an, self.verstummt = an, False
            self._davor: list[str] = []  # was in früheren Antworten dieses Auftrags schon zu hören war
            self._neu()

    nr = 0  # die wievielte Antwort von Claude: Ein Aufruf aus derselben Antwort kennt das Ergebnis des vorigen noch nicht (werkzeuge)
    verstummt = False
    _davor: list[str] = []
    hoert_zu = staticmethod(lambda: False)  # redet der Nutzer gerade?

    def nachricht(self) -> None:
        """Claude beginnt eine neue Antwort (nach einer Aktion)."""
        with self._sperre:
            self.nr += 1
            if self._gesagt:
                self._davor.append(self._gesagt)
            self._neu()
            self.verstummt = self.verstummt and bool(self.hoert_zu())  # er redete hinein, der Auftrag ging trotzdem weiter: Das Ergebnis will er hören

    def aktion(self) -> None:
        """In dieser Antwort folgt ein Werkzeug: Er redet nicht nur. Was er angefangen hat, sagt er noch zu Ende."""
        with self._sperre:
            self._aktion = True
            if self.an and not self.verstummt and self._gesagt and (rest := (klar := self._klar())[self._bis:].strip()):
                self._bis, self._gesagt = len(klar), klar
                self.sage(rest)

    def vorweg(self) -> str:
        """Was Claude in dieser Antwort vor einer Aktion schrieb und noch niemand hörte (sonst bleibt so ein Satz in der Sprechblase); danach gilt es als gesagt."""
        with self._sperre:
            if not self.an or self.verstummt:
                return ""
            klar = self._klar()
            rest, self._bis, self._gesagt = klar[self._bis:].strip(), len(klar), klar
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
            klar = self._klar()
            ab, saetze = self._bis, []
            for ende in enden(klar[ab:]):
                if klar[ab + ende:].strip():  # der nächste Satz hat begonnen
                    saetze.append(klar[self._bis:ab + ende].strip())
                    self._bis = ab + ende
            if saetze:
                self._gesagt = klar[:self._bis]
            for satz in saetze:  # unter der Sperre: Nach halt() kommt keiner mehr
                self.sage(satz)

    def rest(self, text: str) -> str:
        """Was vom Schlusssatz noch zu sagen ist; "" heisst: Er hat es schon gesagt, oder der Nutzer wollte nichts mehr davon hören. War davon noch
        gar nichts zu hören, unterbrach der Nutzer etwas anderes."""
        with self._sperre:
            text = " ".join(text.split())
            if self.verstummt and self._gesagt:
                return ""
            for gesagt in (" ".join(g.split()) for g in (self._gesagt, *reversed(self._davor))):
                if gesagt and text.startswith(gesagt):
                    return text[len(gesagt):].strip()
            return text

    @property
    def spricht_davon(self) -> bool:
        """War von dieser Antwort schon etwas zu hören?"""
        return bool(self._gesagt)

    @property
    def schon(self) -> bool:
        """War in diesem Auftrag schon etwas davon zu hören?"""
        return bool(self._gesagt or self._davor)
