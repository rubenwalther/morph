"""Auf welcher Seite steht, was er geschrieben hat?

Ein Browser ist ein Programm, aber viele Seiten. Bis zum 24.12.2026 zählte nur das Programm: Weil Morph in einem Tab etwas in einen Chat eingefügt hatte, kam in einem Spiel in einem anderen Tab bei jedem Klick
eine Karte "könnte senden". Darum merkt er sich zu jedem Text die Seite, und was sicher auf einer anderen steht, löst nichts mehr aus.

Sicher heisst: Der Titel ist ein anderer (ohne Zähler: "(1) Slack" ist "Slack"), und dazu ist es entweder für Windows ein anderes Dokument, oder, wenn Windows das nicht sagt, ein anderer Rechner in der
Adresszeile. Der Titel allein genügt nie: Den ändert eine Seite selbst. Weiss er es nicht, gilt es als dieselbe Seite, und es bleibt bei der Karte.

Gefragt wird Windows beim Klick nur, wenn sonst eine Karte käme; nach dem Tippen nebenher, damit niemand darauf wartet."""
from __future__ import annotations

import collections
import threading
from dataclasses import dataclass, field

from .pfoertner import Lage, titel_kern

ORTE_MAX = 200


@dataclass(eq=False)
class Ort:
    """Eine Seite, auf der er geschrieben hat, oder die, auf der er gleich klickt."""
    titel: str
    seite: tuple = ()  # Kennung des Dokuments von Windows, solange es das gibt; () heisst unbekannt
    host: str | None = None  # der Rechner in der Adresszeile; "" heisst: Das sagt Windows nicht, None: noch nicht gefragt


@dataclass(frozen=True)
class Spur:
    """Ein Feld, in das er getippt hat, zum Wiedererkennen. Nur Zahlen und Text, nie das Element selbst: Das gehört dem Faden, der es holte."""
    feld: tuple  # Kennung von Windows, solange es das Feld gibt; () heisst unbekannt
    seite: tuple  # dasselbe für die Webseite darum herum; () heisst unbekannt
    titel: str
    mitte: tuple[int, int]
    lesbar: bool  # stand der getippte Text danach wirklich darin? Nur dann heisst "leer" später auch leer
    ort: Ort | None = field(default=None, compare=False)


def anderswo(da: Ort | None, hier: Ort | None) -> bool:
    """Sind das sicher zwei verschiedene Seiten?"""
    if da is None or hier is None or not da.titel or not hier.titel or titel_kern(da.titel) == titel_kern(hier.titel):
        return False
    if da.seite and hier.seite:
        return da.seite != hier.seite
    return bool(da.host and hier.host) and da.host != hier.host


class Seiten:
    """Fragt Windows höchstens einmal je Handlung, welche Seite vorn ist (neu), und merkt sich, wo er geschrieben hat (merke)."""
    def __init__(self, w):
        self.w, self._orte, self._zuletzt = w, {}, {}  # je Programm: die Seiten, die Windows kennt; die letzte, auf der er schrieb
        self._hier, self._punkt = None, None
        self._offen, self.faden = collections.deque(), None  # was nebenher noch nachzulesen ist

    def neu(self, punkt=None) -> None:
        """Vor jeder Handlung: Seit der letzten kann ein anderer Tab vorn sein. punkt: wo er klicken will; ohne zählt, wo der Cursor steht."""
        self._hier, self._punkt = None, punkt

    def anderswo(self, ort: Ort | None, lage: Lage) -> bool:
        """Steht, was an diesem Ort geschrieben wurde, sicher nicht auf der Seite dieser Handlung?"""
        if ort is None or not lage.titel or titel_kern(ort.titel) == titel_kern(lage.titel):
            return False
        if self._hier is None or self._hier[0] != (lage.prozess, lage.titel):
            self._hier = (lage.prozess, lage.titel), Ort(lage.titel, self._frage("seite_bei", *self._punkt) if self._punkt else self._frage("seite_vorn"))
        hier = self._hier[1]
        if not (ort.seite and hier.seite) and ort.host and hier.host is None:
            hier.host = self._adresse(lage)
        return anderswo(ort, hier)

    def wo(self, lage: Lage) -> Ort:
        """Der Ort, an dem er gerade schreibt, ohne Windows zu fragen: der von eben, wenn der Titel stimmt."""
        eben = self._zuletzt.get(lage.prozess.lower())
        return eben if eben is not None and titel_kern(eben.titel) == titel_kern(lage.titel) else Ort(lage.titel)

    def merke(self, lage: Lage, seite: tuple = ()) -> Ort:
        """Hier hat er eben geschrieben. Was noch fehlt, liest er nebenher nach."""
        p = lage.prozess.lower()
        orte = self._orte.setdefault(p, [])
        ort = next((o for o in orte if seite and o.seite == seite), None)  # gleich heissen können auch zwei Tabs
        if ort is None:
            ort = Ort(lage.titel, seite)
            orte[:] = [*orte[-ORTE_MAX:], ort] if seite else orte
        ort.titel = lage.titel  # dieselbe Seite heisst inzwischen vielleicht anders
        self._zuletzt[p] = ort
        if ort.host is None and p in self.w.regeln.browser and hasattr(self.w.haende, "adresse_vorn"):
            self._offen.append((ort, lage))
            if self.faden is None or not self.faden.is_alive():
                self.faden = threading.Thread(target=self._nachlesen, daemon=True, name="welche Seite")
                self.faden.start()
        return ort

    def _nachlesen(self) -> None:
        while self._offen:
            ort, lage = self._offen.popleft()
            try:
                if ort.host is None and self._noch_da(lage):
                    seite, host = ort.seite or self._frage("seite_vorn"), self.w.haende.adresse_vorn() or ""
                    if self._noch_da(lage):  # davor und danach war derselbe Tab vorn
                        ort.seite, ort.host = ort.seite or seite, host
            except Exception as fehler:  # dann bleibt es unbekannt
                self.w.protokoll.schreibe("fehler", name="welche_seite", grund=repr(fehler)[:200])

    def _noch_da(self, lage: Lage) -> bool:
        vorn = self.w.haende.lage_vorn()
        return vorn.prozess == lage.prozess and titel_kern(vorn.titel) == titel_kern(lage.titel)

    def _adresse(self, lage: Lage) -> str:
        if lage.prozess.lower() not in self.w.regeln.browser:
            return ""
        try:
            if not hasattr(self.w.haende, "adresse_vorn") or not self._noch_da(lage):  # die Adresse gehört zum Fenster vorn, geklickt wird vielleicht in einem anderen daneben
                return ""
            return self.w.haende.adresse_vorn() or ""
        except Exception as fehler:
            self.w.protokoll.schreibe("fehler", name="adresse_vorn", grund=repr(fehler)[:200])
            return ""

    def _frage(self, was: str, *punkt) -> tuple:
        frage = getattr(self.w.haende, was, None)
        try:
            return tuple(frage(*punkt) or ()) if frage is not None else ()
        except Exception as fehler:
            self.w.protokoll.schreibe("fehler", name=was, grund=repr(fehler)[:200])
            return ()
