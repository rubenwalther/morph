"""Videomodus: Die Bühne (Figur, Zeichnungen, Stoppuhr) ist in Bildschirmaufnahmen wie OBS oder der Xbox Game Bar zu
sehen, aber nie auf den Bildschirmfotos für Claude.

Normal ist das Fenster der Bühne mit SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE = 0x11) von allen Aufnahmen
ausgenommen: Claude sieht sie nicht, OBS und Game Bar aber auch nicht. Im Videomodus steht es auf WDA_NONE (0). Vor jedem
eigenen Bildschirmfoto (Augen: Bild, Bild beim Sprechen, Vergleich, Zoom, Warten auf Ruhe) nimmt sich die Bühne wieder
aus (0x11, dann zwei fertig gezeichnete Frames abwarten, DwmFlush) und bestätigt das mit einer Antwortzeile; erst dann
entsteht das Foto, danach geht sie zurück auf 0. In der Aufnahme blinzelt die Figur dabei kurz (videomodus_blink_ms im
Protokoll). Ohne Bestätigung in FRIST_S: kein Foto, Fehler, Videomodus aus (sicher statt falsch).

Ausgeblendet wird über dieselbe Affinität wie im normalen Modus, nicht über die Deckkraft: Die Bühne ist ein durchsichtiges
Fenster mit eigener Alpha-Ebene, und SetLayeredWindowAttributes darauf kann den Hintergrund deckend machen. So ist das Foto im
Videomodus genau so entstanden wie jedes Foto im normalen Modus. UNGEPRÜFT UNTER WINDOWS (Affinität 0, DwmFlush, Dauer).
"""
from __future__ import annotations

import contextlib
import threading
import time

FRIST_S = 0.3  # so lange wartet ein Foto höchstens auf "unsichtbar"


class BuehneSichtbar(OSError):
    """Die Bühne hat das Ausblenden vor einem Foto nicht bestätigt: kein Foto (OSError: Claude bekommt einen Werkzeugfehler)."""


class Vorhang:
    """Hauptprogramm-Seite des Videomodus. buehne: frage(befehl, frist) -> Antwort oder None, sende(befehl), lebt().
    weg(grund): wird gerufen, wenn der Videomodus wegen eines Fehlers ausgeht (Hauptprogramm: merken, sagen)."""

    def __init__(self, buehne, protokoll=None, weg=lambda grund: None, uhr=time.monotonic, frist_s: float = FRIST_S):
        self.buehne, self.protokoll, self.weg, self.uhr, self.frist_s = buehne, protokoll, weg, uhr, frist_s
        self.an = False
        self.unsicher = False  # die Bühne kann gerade in Fotos sichtbar sein: Videomodus an oder sein Ende unbestätigt
        self._sperre = threading.RLock()  # ein Foto nach dem anderen; im selben Faden verschachtelt nur einmal ausblenden
        self._tiefe = 0

    def _schreibe(self, art: str, **felder) -> None:
        if self.protokoll is not None:
            self.protokoll.schreibe(art, **felder)

    @staticmethod
    def _ok(antwort) -> bool:
        return isinstance(antwort, dict) and antwort.get("ok") is True

    def _lebt(self) -> bool:
        lebt = getattr(self.buehne, "lebt", None)
        return bool(lebt()) if lebt is not None else True

    def _zurueck(self) -> bool:
        """Bühne wieder ausnehmen (0x11). Erst mit Bestätigung gilt sie als sicher; ohne Bühne gibt es nichts zu sehen."""
        if not self._lebt():
            self.unsicher = False
            return True
        ok = self._ok(self.buehne.frage({"art": "videomodus", "an": False}, self.frist_s))
        if ok:
            self.unsicher = False
        return ok

    def schalten(self, an: bool, frist_s: float | None = None) -> bool:
        """Videomodus an oder aus. True, wenn die Bühne es bestätigt hat. Ohne Bestätigung beim Einschalten bleibt er aus."""
        if an:
            if not self._lebt():
                self._schreibe("videomodus", an=False, grund="keine Bühne")
                return False
            self.unsicher, self.an = True, True  # schon vor der Antwort: ab jetzt jedes Foto nur mit Bestätigung
            antwort = self.buehne.frage({"art": "videomodus", "an": True}, self.frist_s if frist_s is None else frist_s)
            if not self._ok(antwort):
                self.an = False
                self._zurueck()
                self._schreibe("videomodus", an=False, grund="keine Antwort" if antwort is None else str(antwort.get("grund", "abgelehnt"))[:80])
                return False
            self._schreibe("videomodus", an=True)
            return True
        self.an = False
        ok = self._zurueck()
        self._schreibe("videomodus", an=False, bestaetigt=ok)
        return ok

    @contextlib.contextmanager
    def fuer_foto(self, wofuer: str = "bild"):
        """Um jedes eigene Bildschirmfoto: im Videomodus vorher ausblenden (mit Bestätigung), danach wieder einblenden."""
        with self._sperre:
            if self._tiefe or not self.unsicher or not self._lebt():
                self._tiefe += 1
                try:
                    yield
                finally:
                    self._tiefe -= 1
                return
            t0 = self.uhr()
            antwort = self.buehne.frage({"art": "verbergen"}, self.frist_s)
            warte_ms = round((self.uhr() - t0) * 1000)
            if not self._ok(antwort):
                grund = "keine Antwort" if antwort is None else str(antwort.get("grund", "abgelehnt"))[:80]
                self._schreibe("videomodus_fehler", grund=grund, wofuer=wofuer, warte_ms=warte_ms)
                self.an = False
                self._zurueck()
                try:
                    self.weg(grund)
                except Exception as e:  # das Melden darf den Fehler nie verdecken
                    self._schreibe("videomodus_fehler", grund=f"melden: {e!r}"[:120], wofuer=wofuer)
                raise BuehneSichtbar("Videomodus: Die Bühne hat das Ausblenden nicht bestätigt. Kein Bild gemacht, der "
                                     "Videomodus ist jetzt aus. Bitte nochmals versuchen.")
            if not self.an:
                self.unsicher = False  # bestätigt ausgenommen und kein "zeigen" danach: wieder sicher
            self._tiefe += 1
            try:
                yield
            finally:
                self._tiefe -= 1
                if self.an:
                    self.buehne.sende({"art": "zeigen"})
                self._schreibe("videomodus_blink", videomodus_blink_ms=round((self.uhr() - t0) * 1000), warte_ms=warte_ms,
                               wofuer=wofuer)
