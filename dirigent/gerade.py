"""Was er gerade macht: eine einzige Stelle. Wer etwas tut, meldet seinen Schritt hier, und wer es wissen will, fragt hier.

Unter der Figur steht immer nur eines, klein und blass, höchstens 40 Zeichen (Nachricht "stand" an die Bühne):
- plan(): die Schritte eines längeren Auftrags ("2 von 5: Preise vergleichen"). Sie gehen vor.
- tut(): sonst, was er eben tut ("öffnet Spotify"). Was er tippt, steht nie da.
- gedanke(): was Claude neben einen Handgriff schrieb ("Der Ordner ist verdeckt"), so viel davon, wie Platz hat. Laut wird das nie (satzstrom.py).
- denkt(): zwischen zwei Handgriffen, und nur, wenn er gründlicher nachdenkt als sonst: Dann rätselt niemand, warum es dauert.
satz() ist die sofortige Antwort auf "Was machst du gerade?", ohne Claude und ohne die Arbeit zu unterbrechen. Was er getan hat, merkt sich taten.py, nicht dieses Modul.
handgriff() ist der Schritt einer Folge (folge.py), für diese Antwort.
Dazu die Nachricht "denkt": Ist Claude am Überlegen, oder tut, zeigt und erklärt er gerade etwas? Nur beim Überlegen schlägt die Figur ab und zu einen Purzelbaum.
- angekuendigt: Er hat in diesem Auftrag schon gesagt, dass es dauert. Dann schweigt jeder andere Hinweis darauf.
"""
from __future__ import annotations

import re
import threading
import time

from .texte import T

WAS_MAX, ZEILE_MAX, AUFTRAG_MAX = 60, 40, 80  # gesprochen; unter der Figur; so viel vom Auftrag nennt er
# Werkzeug -> Schlüssel "gerade.tut.<...>"; was hier fehlt, ändert die Zeile nicht
_TUT = {**{n: n for n in ("oeffne", "fenster", "ordne", "type", "scroll", "zeichne", "erklaere", "merkzettel", "befehl", "schwarm", "gespraech", "dateien", "anruf", "nachlesen", "papier", "reflex")}, "webseite": "oeffne", "key": "type", "hold_key": "type", "text_aendern": "type",
        **dict.fromkeys(("left_click", "right_click", "middle_click", "double_click", "triple_click", "klick_element"), "klick"), "left_click_drag": "zieht", "bild_einfuegen": "bild", "ausschnitt": "bild",
        **dict.fromkeys(("screenshot", "zoom", "elemente", "bildschirm", "markierung"), "sieht"), **dict.fromkeys(("ordner", "anleitung"), "liest"), **dict.fromkeys(("wait", "warte_bis"), "wartet")}


def dauer_text(sekunden: float) -> str:
    s = max(round(sekunden), 1)
    return T("abo.sekunden", n=s) if s < 90 else T("abo.minuten", n=round(s / 60))


class Gerade:
    def __init__(self, sende=lambda befehl: None, uhr=time.monotonic):
        self.sende, self.uhr = sende, uhr
        self._sperre = threading.Lock()  # gemeldet wird aus dem Auftrag, dem Werkzeug-Dienst und den Helfern
        self._gezeigt, self._ueberlegt = "", False
        self.gruendlich = lambda: False  # vom Hauptprogramm: Denkt er für diesen Auftrag gründlicher als sonst?
        self.letzte_tat = lambda: ""  # von den Werkzeugen: was er in diesem Auftrag zuletzt getan hat, in Worten
        self._leer()

    def _leer(self) -> None:
        self._auftrag, self._tut, self._gedanke = "", "", ""
        self._plan, self._handgriff, self.angekuendigt, self.seit = ("", 0, 0), ("", 0, 0), False, self.uhr()

    def beginne(self, auftrag: str = "") -> None:
        """Ein neuer Auftrag, mit seinen Worten."""
        with self._sperre:
            self._leer()
            self._auftrag = " ".join(auftrag.split()).strip(" .!?«»\"")
            self._zeige()
        self._kopf(bool(self._auftrag))

    def ende(self) -> None:
        self.beginne()

    def tut(self, werkzeug: str, ding: str = "") -> None:
        """Bei jedem Handgriff, bevor er geschieht. ding: womit, wie Claude es nennt; nie, was er tippt."""
        self._kopf(False)
        if werkzeug not in _TUT:
            return
        with self._sperre:
            self._tut = self.beschreibe(werkzeug, ding)
            self._zeige()

    def ort(self, text: str) -> None:
        """In welchem Ordner er gerade ist ("Downloads, 48 Dateien"). Bleibt stehen, bis er etwas anderes tut."""
        with self._sperre:
            self._tut = " ".join(text.split())
            self._zeige()

    def gedanke(self, text: str) -> None:
        """Der erste Satz oder Halbsatz, der ganz in die Zeile passt; passt keiner, bleibt da, was er tut. Gilt, bis Claude wieder dran ist."""
        satz = " ".join(re.split(r"(?<=[.!?:])\s", text.strip())[0].split()).rstrip(" .:")
        teile = satz.split(", ")
        kurz = next((t for n in range(len(teile), 0, -1) if len(t := ", ".join(teile[:n])) <= ZEILE_MAX), "")
        with self._sperre:
            self._gedanke = kurz if len(kurz.split()) > 1 else ""
            self._zeige()

    @staticmethod
    def beschreibe(werkzeug: str, ding: str = "") -> str:
        art, ding = _TUT.get(werkzeug, ""), " ".join(str(ding).split())
        if werkzeug == "webseite":  # nur die Seite, nie die ganze Adresse
            ding = re.sub(r"^https?://(?:www\.)?|[/?#].*$", "", ding)
        if not art or not ding and art in ("oeffne", "fenster"):
            return ""
        return T(f"gerade.tut.{art}.ohne" if art in ("klick", "nachlesen", "papier") and not ding else f"gerade.tut.{art}", ding=ding)

    def denkt(self) -> None:
        """Claude ist wieder dran."""
        self._kopf(True)
        with self._sperre:
            davor, self._gedanke = self._gedanke, ""
            if self.gruendlich():
                self._tut = T("gerade.tut.gruendlich")
            elif not davor:
                return
            self._zeige()

    def plan(self, offen, erledigt=(), wartet=()) -> None:
        """Die Schritte eines längeren Auftrags; der erste offene ist der, an dem er arbeitet. Was auf den Nutzer wartet, zählt mit, sonst schrumpfte die Zahl."""
        with self._sperre:
            offen, fertig = list(offen), len(erledigt) + len(wartet)
            self._plan = (" ".join(str(offen[0]).split()).rstrip(".")[:WAS_MAX], fertig + 1, fertig + len(offen)) if offen else ("", 0, 0)
            self._zeige()

    def handgriff(self, was: str = "", nr: int = 0, von: int = 0) -> None:
        self._handgriff = (" ".join(was.split())[:WAS_MAX], nr, von)

    def zeile(self) -> str:
        was, nr, von = self._plan
        zeile = T("gerade.zeile", nr=nr, von=von, was=was) if was and von > 1 else was or self._gedanke or self._tut
        return zeile if len(zeile) <= ZEILE_MAX else zeile[:ZEILE_MAX - 1].rstrip() + "…"

    def satz(self) -> str:
        """"" heisst: Es gibt nichts Genaueres zu sagen als "Ich arbeite noch daran"."""
        (was, nr, von), zeit = self._plan, dauer_text(self.uhr() - self.seit)
        if was:
            return T("gerade.schritt" if von > 1 else "gerade.eins", nr=nr, von=von, was=was, zeit=zeit)
        was, nr, von = self._handgriff
        if was:
            return T("gerade.handgriff", nr=nr, von=von, was=was, zeit=zeit)
        if not self._auftrag:
            return ""
        kurz = self._auftrag if len(self._auftrag) <= AUFTRAG_MAX else self._auftrag[:AUFTRAG_MAX].rsplit(" ", 1)[0] + " …"
        tat = str(self.letzte_tat() or "").rstrip(".")
        return T("gerade.auftrag", auftrag=kurz, zeit=zeit) + (" " + T("gerade.zuletzt", tat=tat) if tat else "")

    def _kopf(self, an: bool) -> None:
        if an != self._ueberlegt:
            self._ueberlegt = an
            self.sende({"art": "denkt", "an": an})

    def _zeige(self) -> None:
        if (text := self.zeile()) != self._gezeigt:
            self._gezeigt = text
            self.sende({"art": "stand", "text": text})
