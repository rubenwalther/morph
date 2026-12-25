"""Fiel sein Name, und nichts folgte: Dann nennt das Protokoll, weshalb ("ruf_ohne_folge"), in einem Kennwort und nie mit einem Wort daraus.

Gründe: nur_der_name (danach kam kein Satz), verhoert (mit mehr Ton war es doch nicht sein Name), kein_satz (aus der Aufnahme wurde nichts), ohne_zeichen (der Satz kam an, und
niemand sah oder hörte etwas davon), sonst der Grund, mit dem das Hauptprogramm ihn überging. Ob etwas folgte, sagt das Hauptprogramm selbst (folgt): Er zeigt oder sagt etwas, ein
Auftrag beginnt, ein Befehl gilt, er hält an. Im Zweifel steht nichts da: Die Zeile soll eine Lücke zeigen, nicht eine behaupten."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager

uhr = time.monotonic
WACH_S = 9.0  # nach dem blossen Namen hört er acht Sekunden zu
VERSCHOLLEN_S = 15.0  # so lange nach dem Namen und ohne laufende Aufnahme kommt kein Satz mehr
HOERT = frozenset({"satz", "ignoriert", "name_gehoert", "verhoert_name", "ueberhoert", "hoersprache", "hoersprache_aus", "erkennung_spaet", "erkennung_langsam", "wie_taste", "vorab_bild",
                   "vorab_bild_aus", "vorgewaermt", "vorwaermen_weg", "hingehoert", "frueh_gilt", "frueh_nicht"})  # was er hörte und vorbereitete: noch keine Folge
SCHON = frozenset({"notstopp", "notstopp_frueh", "frueh"})  # das tut er schon mitten im Satz


def von(d) -> "Rufwache":
    return d.__dict__.get("_rufwache") or d.__dict__.setdefault("_rufwache", Rufwache(d))


def zeige(d, text: str) -> None:
    """Eine kurze Blase als Antwort auf seinen Satz, nur zu sehen: Auch sie ist eine Folge."""
    von(d).folgt()
    d.buehne.sende({"art": "sage", "text": text})


class Rufwache:
    def __init__(self, d):
        self.d, self._sperre = d, threading.RLock()
        self._offen: tuple | None = None  # (Aufnahme, wann, letzte Zeile davor): Sein Name fiel, der Satz ist noch nicht da
        self._wach: float | None = None  # so lange wartet er nach dem blossen Namen auf den Satz
        self._faden, self._gefolgt = None, False

    def _seit(self, zeile) -> list[dict]:
        """Was seit dieser Zeile im Protokoll dazukam."""
        neu = []
        for z in reversed(self.d.protokoll.zeilen):
            if z is zeile:
                break
            neu.append(z)
        return neu[::-1]

    def _letzte(self): return next(iter(self.d.protokoll.zeilen[-1:]), None)

    def _melde(self, grund: str) -> None:
        self.d.protokoll.schreibe("ruf_ohne_folge", grund=grund)

    def name(self, nr) -> None:
        """Mitten im Satz gehört (Dirigent.gerufen)."""
        with self._sperre:
            if self._offen is None or self._offen[0] != nr:
                self._offen = nr, uhr(), self._letzte()

    def folgt(self) -> None:
        """Er tut oder zeigt etwas. Es zählt nur, was dieser Satz auslöst, nicht, was daneben läuft."""
        if self._faden == threading.get_ident():
            self._gefolgt = True

    @contextmanager
    def satz(self, text: str, nr):
        """Um das Verteilen eines Satzes herum."""
        from .weiche import ohne_weckwort
        rest = ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"])
        with self._sperre:
            offen, wach, self._offen, self._wach = self._offen, self._wach, None, None
        mitten = offen is not None and nr is not None and offen[0] == nr
        gemeint = rest is not None or mitten or wach is not None and uhr() <= wach
        woanders = getattr(getattr(self.d, "freigabe", None), "offen", False) or getattr(getattr(getattr(self.d, "werkzeuge", None), "gespraech", None), "an", False)  # eine Karte oder ein Gespräch nimmt ihn
        davor, vorher = self._letzte(), (self._faden, self._gefolgt)
        self._faden, self._gefolgt = threading.get_ident(), False
        try:
            yield
        finally:
            gefolgt = self._gefolgt
            self._faden, self._gefolgt = vorher
            if gemeint and not gefolgt:
                neu = self._seit(davor)
                seit_dem_namen = {z["ereignis"] for z in (self._seit(offen[2]) if mitten else neu)}  # dass er verhört war, merkt das Ohr meist schon, während der Satz noch läuft
                if not any(z["ereignis"] not in HOERT for z in neu) and not (mitten and seit_dem_namen & SCHON):
                    self._warum(rest, neu, "verhoert_name" in seit_dem_namen, woanders)

    def _warum(self, rest, neu: list[dict], verhoert: bool, woanders: bool) -> None:
        if grund := next((z.get("grund") for z in reversed(neu) if z["ereignis"] == "ignoriert"), None):
            self._melde(grund)
        elif verhoert and rest is None:
            self._melde("verhoert")
        elif rest == "":
            self._wach = uhr() + WACH_S
        elif not woanders:
            self._melde("ohne_zeichen")

    def kein_satz(self, nr) -> None:
        """Vom Ohr: Aus dieser Aufnahme wird nichts."""
        with self._sperre:
            da, self._offen = self._offen, None if self._offen is not None and self._offen[0] == nr else self._offen
        if da is not None and da[0] == nr and not any(z["ereignis"] in SCHON for z in self._seit(da[2])):
            self._melde("kein_satz")

    def takt(self) -> None:
        """Aus der Tastenschleife: Kam nach dem Namen nichts mehr?"""
        if self._wach is None and self._offen is None:
            return
        o, jetzt = self.d.ohr, uhr()
        if self._wach is not None and jetzt > self._wach and not (o is not None and o.redet()):
            with self._sperre:
                war, self._wach = self._wach, None
            if war is not None:
                self._melde("nur_der_name")
        if (offen := self._offen) is not None and jetzt - offen[1] > VERSCHOLLEN_S and not (o is not None and o.nimmt_auf(offen[0])):
            self.kein_satz(offen[0])
