"""Eine Regel für den Zustand der Figur.

Der Zustand wird nirgends mehr gesetzt und vergessen. Er folgt aus dem, was gerade wirklich passiert:
  confirm    solange eine Entwurfskarte offen ist
  listening  solange die Sprechtaste gehalten ist, und ohne sie, sobald sein Name im laufenden Satz fiel, bis der Satz zu Ende ist
  error      0.8 Sekunden nach einem Fehler
  speaking   genau solange die Stimme tönt (nie ohne Ton)
  stopped    1.5 Sekunden nach einem Notstopp
  idle       im geführten Modus, solange er auf den Klick des Nutzers wartet, und bei leerem Kontingent
  thinking   solange ein Auftrag läuft, die Erkennung einen Satz an ihn schreibt oder die Stimme sich vorbereitet
  listening  8 Sekunden nach "Morph" allein (länger nur, wenn er da schon spricht)
  stopped    solange er schläft ("schlaf")
  idle       sonst
Das Hauptprogramm ruft `pruefe()` alle 20 ms (Tastenschleife); gesendet wird nur eine Änderung. Reine Logik, ohne Windows
testbar: Alle Eingaben sind Aufrufe, die Uhr lässt sich ersetzen.
"""
from __future__ import annotations

import threading
import time

FEHLER_S = 0.8
HALT_S = 1.5
WACH_S = 8.0


def _ja(frage) -> bool:
    try:
        return bool(frage())
    except Exception:  # eine kaputte Quelle darf die Figur nie festhalten
        return False


class Figur:
    def __init__(self, sende, taste=lambda: False, auftrag=lambda: False, toent=lambda: False, karte=lambda: False,
                 bereitet=lambda: False, uhr=time.monotonic):
        self.sende, self.taste, self.auftrag, self.toent, self.karte, self.bereitet, self.uhr = \
            sende, taste, auftrag, toent, karte, bereitet, uhr
        self.wach_bis = self.fehler_bis = self.halt_bis = 0.0
        self.schlaeft = False
        self.laedt = False
        self.gemeint = lambda: False  # vom Hauptprogramm: Spricht der Nutzer gerade ohne Taste mit ihm?
        self.wartet = lambda: False  # vom Hauptprogramm: Der Auftrag läuft, aber der Nutzer (oder die Uhr) ist dran
        self.still = lambda: False  # vom Hauptprogramm: Hört er nur auf seinen Namen, bis man ihn ruft (weggehen.Stille)? Dann zeigt er auch kein offenes Ohr
        self.zuletzt: str | None = None
        self._sperre = threading.Lock()

    # -- Ereignisse ------------------------------------------------------------------------------------------------------
    def wach(self, sekunden: float = WACH_S) -> None:
        """Nur "Morph" gesagt: Er hört den nächsten Satz, höchstens `sekunden` lang."""
        self.wach_bis = self.uhr() + sekunden
        self.pruefe()

    def nochmals(self) -> None:
        """Die Seite zeigt vielleicht etwas anderes als zuletzt gesendet (eine Karte stellt sie von selbst auf "confirm"): den Zustand nochmals senden."""
        self.zuletzt = None
        self.pruefe()

    def wach_aus(self) -> None:
        self.wach_bis = 0.0
        self.pruefe()

    def fehler(self) -> None:
        self.fehler_bis = self.uhr() + FEHLER_S
        self.pruefe()

    def halt(self) -> None:
        self.halt_bis = self.uhr() + HALT_S
        self.wach_bis = 0.0
        self.pruefe()

    def schlafen(self, an: bool) -> None:
        self.schlaeft = bool(an)
        self.pruefe()

    # -- Regel ---------------------------------------------------------------------------------------------------------
    def zustand(self) -> str:
        jetzt = self.uhr()
        if _ja(self.karte):
            return "confirm"
        if _ja(self.taste) or _ja(self.gemeint):
            return "listening"
        if jetzt < self.fehler_bis:
            return "error"
        if _ja(self.toent):
            return "speaking"
        if jetzt < self.halt_bis:
            return "stopped"
        if _ja(self.wartet):
            return "idle"
        if self.laedt or _ja(self.auftrag) or _ja(self.bereitet):
            return "thinking"
        if jetzt < self.wach_bis and not _ja(self.still):
            return "listening"
        if self.schlaeft:
            return "stopped"
        return "idle"

    def pruefe(self) -> str:
        """Schickt den Zustand an die Bühne, wenn er sich geändert hat. Gibt ihn zurück."""
        with self._sperre:
            z = self.zustand()
            if z != self.zuletzt:
                self.zuletzt = z
                try:
                    self.sende({"art": "zustand", "zustand": z})
                except Exception:
                    pass
            return z
