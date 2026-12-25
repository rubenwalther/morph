"""Prüf dich ("Check yourself"): Morph prüft am echten PC selbst, was geht, und schreibt einen Bericht, den der Nutzer schicken kann.

Warum: Gebaut wird unter Linux, zum ersten Mal läuft das meiste auf dem PC des Nutzers. Bisher fand er die Fehler beim Benutzen. Jetzt sagt er einen
Satz, schaut rund eine Minute zu und hat eine Datei (pruefbericht.txt im Datenordner). Ohne Claude, ohne Kontingent.

Nichts vom Nutzer wird angefasst: Geklickt und getippt wird nur im eigenen Testfenster (testfenster.py) und nur, solange es vorn ist (Pruefstand.sicher),
gezeichnet auf einer zweiten, eigenen Bühne. Zwischenablage, Maus und Fenster sind danach wie vorher; was sich nicht sicher zurücklegen lässt, wird
nicht angefasst. In den Bericht kommen keine Titel fremder Fenster, keine gesprochenen Sätze, keine Schlüssel und keine Namen (Saeuberer).

Jede Prüfung läuft für sich in einem eigenen Faden mit Frist: Stürzt sie ab oder hängt sie, steht das mit der Stelle im Code im Bericht, und die nächste
kommt dran. Eine neue Prüfung braucht nur eine Funktion und ihren Namen in texte.py ("kon.s.n.kopieren"):

    @pruefung("kopieren", frist=8)            # hand=True, wenn sie Maus oder Tastatur braucht: Dann ist das Testfenster vorn und die Maus frei
    def _kopieren(u):
        u.soll(..., "Warum es nicht geht")    # sonst raise GehtNicht(...) oder Ausgelassen(...)
        return "120 ms"                       # was dazu im Bericht steht

Was sie braucht, gibt ihr der Prüfstand: u.fenster, u.buehne, u.vorhang, u.werkzeuge (mit eigener Bühne und Tafel), u.augen, u.klick, u.warte, u.danach.
UNTER WINDOWS NOCH NIE GELAUFEN.
"""
from __future__ import annotations

import base64
import contextlib
import datetime as dt
import difflib
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__, leitung
from . import konfig as konfigmodul
from .protokoll import Protokoll, art, stelle
from .testfenster import FELD, GRUND, KNOPF, PASSWORT, SYMBOL, TITEL, ZIEL, Testfenster, leer
from .texte import TEXTE, T, platzhalter, sprache

GEHT, GEHT_NICHT, AUSGELASSEN = "geht", "geht_nicht", "ausgelassen"
BERICHT, VORHER = "pruefbericht.txt", "pruefbericht-vorher.txt"
GESAMT_S = 110.0  # danach beginnt keine Prüfung mehr: Er schaut höchstens zwei Minuten zu
RUHE_S = 0.6  # so lange muss die Maus ruhen, bevor er sie nimmt (wie werkzeuge.MAUS_RUHE_S)
GEDULD_S = 8.0  # so lange wartet er darauf
ANSAGE_S = 4.0  # so lange bleibt der erste Satz mindestens in der Sprechblase stehen
STIMME_S, ZEICHNEN_S = 16.0, 8.0  # so lange dürfen der erste Ton und eine Tafel höchstens brauchen
ZURUECK_S = 1.0  # so lange nach dem Einfügen legt er hier den alten Inhalt zurück (sonst werkzeuge.ablage_zurueck_s)
GEMESSEN = {"ab", "b", "bilder", "code", "de", "en", "gb", "h", "ist", "ms", "n", "nr", "prozent", "px", "s", "schwelle", "soll", "ton", "x", "y"}  # Platzhalter, in denen eine Zahl von ihm steht
VIEL, WENIG = 300, 40  # so viele Pixel zeigen eine Zeichnung, so wenige sind keine
KLICK_PX = 6.0  # so weit darf ein Klick neben der Mitte des Ziels liegen (das Bild für Claude ist kleiner als der Bildschirm)
BEWEGT_PX = 40  # weiter wandert keine Maus von selbst: Da hat der Nutzer sie in der Hand
BILDER_JE_S = 20.0  # darunter ruckelt das Modell
SOFTWARE = re.compile(r"swiftshader|basic render|llvmpipe|software", re.I)  # dann rechnet der Prozessor die Bilder
TEXT = "Grüezi, Äpfel für 5 € à point: 100% [ok] {x} \\ @ # ~ é ç\nzweite Zeile\n\nvierte Zeile"
DAVOR = "Morph Selbsttest: Das lag vorher in der Zwischenablage. Äöü"
MODELL = {"form": "modell", "text": "Selbsttest", "teile": [
    {"art": "zylinder", "punkte": [[-3, 0, 0], [3, 0, 0]], "r": 1.6, "text": "Gehäuse", "glas": True},
    {"art": "zylinder", "punkte": [[-3.6, 0, 0], [3.6, 0, 0]], "r": 0.3, "text": "Welle", "farbe": "gelb"},
    {"art": "schaufeln", "punkte": [[-2.4, 0, 0], [-1.9, 0, 0]], "r": 0.3, "r2": 1.4, "anzahl": 18, "text": "Fan"},
    {"art": "zahnrad", "punkte": [[0.2, 0, 0], [0.8, 0, 0]], "r": 1.2, "anzahl": 22, "text": "Zahnrad"},
    {"art": "kugel", "punkte": [[2.2, 0, 0]], "r": 0.8, "text": "Kern"}]}
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200"><rect width="320" height="200" fill="#ff00aa"/><text x="20" y="40" font-size="24">Test</text></svg>'


# -- Was herauskommen kann ---------------------------------------------------------------------------------------------------
class GehtNicht(Exception):
    """Geprüft, und es geht nicht. Der Text ist der Grund für den Bericht."""


class Ausgelassen(Exception):
    """Lässt sich hier gerade nicht prüfen. Der Text sagt, warum."""


class Vorbei(Exception):
    """Notstopp, oder die Frist dieser Prüfung ist um: nichts mehr anfassen."""


class KeineKarte:
    """Statt der Freigabe: Im Test fragt niemand etwas. Käme doch eine Karte, ist genau das der Befund."""
    grund, wunsch, gewartet, countdown_s = "", "", False, 3.0

    def frage(self, *a, **kw) -> bool:
        raise GehtNicht(T("kon.s.f.karte"))
    countdown = frage


@dataclass
class Ergebnis:
    name: str
    stand: str
    sekunden: float = 0.0
    text: str = ""
    stelle: str = ""
    wort: str = ""  # woran es lag, fürs Protokoll (kennwort)


@dataclass(frozen=True)
class Pruefung:
    name: str
    tut: object  # (Pruefstand) -> str für den Bericht
    frist: float = 10.0
    hand: bool = False  # braucht Maus oder Tastatur: kommt am Schluss, und nur, solange der Nutzer sie nicht selbst braucht


PRUEFUNGEN: list[Pruefung] = []


def pruefung(name: str, frist: float = 10.0, hand: bool = False):
    def dazu(tut):
        PRUEFUNGEN.append(Pruefung(name, tut, frist, hand))
        return tut
    return dazu


# -- Woran es lag, in einem Wort --------------------------------------------------------------------------------------------------
def _vorlagen() -> list[tuple[int, str, re.Pattern]]:
    """(Länge ohne Platzhalter, Kennwort, Muster) für jeden Satz, mit dem eine Prüfung scheitert, so wie T ihn gerade sagt, in beiden Sprachen."""
    aus = []
    for k in filter(re.compile(r"kon\.(?:s\.f|ein)\.").match, TEXTE):
        for welche in ("de", "en"):
            teile = re.split(r"\x00(\w+)\x00", T(k, welche, **{p: f"\x00{p}\x00" for p in platzhalter(TEXTE[k][0])}))
            muster, da = "", set()
            for i, t in enumerate(teile):
                muster += re.escape(t) if i % 2 == 0 else f"(?P={t})" if t in da else f"(?P<{t}>.+?)" if any(teile[i + 1:]) else f"(?P<{t}>\\S+)"
                da |= {t} if i % 2 else set()
            aus.append((sum(map(len, teile[::2])), k.rsplit(".", 1)[-1], re.compile(muster, re.S)))
    return sorted(aus, key=lambda v: -v[0])


def kennwort(text: str) -> str:
    """Welcher Satz es war, nie, was darin steht: "klick nr=2 px=14". Nur der Name der Vorlage und Zahlen, die er selbst gemessen hat: Ein Mikrofon, ein Titel oder eine Zeile im Terminal gehen niemanden an."""
    for _, wort, muster in _vorlagen():
        if m := muster.match(text):
            return " ".join([wort, *(f"{k}={v}" for k, v in sorted(m.groupdict().items()) if k in GEMESSEN and re.fullmatch(r"-?\d{1,6}(?:[.,]\d{1,3})?", v or ""))])
    return m[1] if (m := re.match(r"([A-Z]\w*(?:Error|Exception|Warning|Expired|Exit)): ", text)) else "unbekannt"


# -- Wo im Code ---------------------------------------------------------------------------------------------------------------
def _kette(rahmen: list) -> str:
    """Die Prüfung und die letzten zwei eigenen Stellen, von aussen nach innen: "selbsttest.py:300 _klick > windows.py:650 bewege > windows.py:667 _bewege"."""
    eigen = [(Path(c.co_filename).name, zeile, c.co_name) for c, zeile in rahmen if Path(c.co_filename).parent.name == "dirigent"]
    eigen = [e for e in eigen if e[2] not in ("tue", "soll")] or eigen
    return " > ".join(f"{datei}:{zeile} {name}" for datei, zeile, name in (eigen if len(eigen) <= 3 else [eigen[0], *eigen[-2:]]))


def spur(e: BaseException) -> str:
    tb, rahmen = e.__traceback__, []
    while tb is not None:
        rahmen.append((tb.tb_frame.f_code, tb.tb_lineno))
        tb = tb.tb_next
    return _kette(rahmen) or stelle(e)


def spur_jetzt(faden: threading.Thread) -> str:
    """Wo ein hängender Faden gerade steht."""
    f, rahmen = sys._current_frames().get(faden.ident), []
    while f is not None:
        rahmen.append((f.f_code, f.f_lineno))
        f = f.f_back
    return _kette(rahmen[::-1])


# -- Bilder auswerten ----------------------------------------------------------------------------------------------------------
def fleck(feld, farbe, ab: tuple[int, int] = (0, 0)) -> tuple[float, float] | None:
    """Die Mitte aller Pixel in etwa dieser Farbe; None, wenn es zu wenige sind. feld: [Zeile, Spalte, RGB]; ab: wo es im ganzen Bild beginnt."""
    import numpy as np
    da = (np.abs(feld.astype(np.int16) - np.array(farbe, np.int16)) <= 70).all(axis=2)
    ys, xs = np.nonzero(da)
    return (float(xs.mean()) + ab[0], float(ys.mean()) + ab[1]) if len(xs) >= 16 else None


def anders(feld, grund) -> int:
    """Wie viele Pixel sich deutlich vom Grund abheben."""
    import numpy as np
    return int((np.abs(feld.astype(np.int16) - np.array(grund, np.int16)).max(axis=2) > 40).sum())


# -- Zwischenablage: genau zurücklegen oder gar nicht anfassen ----------------------------------------------------------------------
VON_WINDOWS = {2, 17}  # CF_BITMAP und CF_DIBV5 macht Windows aus CF_DIB von selbst wieder
BILD_MAX = 80_000_000


def _bild_sichern(ablage) -> dict | None:
    """Ein kopiertes Bild (Win+Umschalt+S) samt seinen benannten Formaten; None, wenn etwas dabei ist, das sich nicht kopieren lässt."""
    with ablage._offen() as (C, k32, u32):
        aus: dict = {"dazu": {}}
        for nr, name in ablage._formate(C, u32):
            if nr in VON_WINDOWS or name in ablage.SCHUTZ or name.startswith(ablage.EGAL):
                continue
            if nr != ablage.CF_DIB and not name:  # Dateien, Excel, Metadateien: lieber gar nicht anfassen
                return None
            griff = u32.GetClipboardData(nr)
            groesse = k32.GlobalSize(griff) if griff else 0
            ort = k32.GlobalLock(griff) if 0 < groesse <= BILD_MAX else None
            if not ort:
                return None
            try:
                roh = C.string_at(ort, groesse)
            finally:
                k32.GlobalUnlock(griff)
            if nr == ablage.CF_DIB:
                aus["dib"] = roh
            else:
                aus["dazu"][name] = roh
        return aus if "dib" in aus else None


def ablage_sichern(ablage) -> tuple[str, object]:
    """Was der Nutzer kopiert hat: ("leer", None), ("text", ...), ("reich", ...) wie ablage.lies, oder ("bild", ...). Ausgelassen, wenn es sich nicht
    sicher zurücklegen lässt."""
    art, inhalt = ablage.lies()
    if art == "anderes":
        art, inhalt = "bild", _bild_sichern(ablage)
        if inhalt is None:
            raise Ausgelassen(T("kon.s.a.ablage"))
    return art, inhalt


def _dasselbe(vorher, jetzt) -> bool:
    """Bytes dürfen am Ende länger sein: Windows rundet die Grösse beim Kopieren auf."""
    if isinstance(vorher, dict) and isinstance(jetzt, dict):
        return vorher.keys() == jetzt.keys() and all(_dasselbe(v, jetzt[k]) for k, v in vorher.items())
    return jetzt[:len(vorher)] == vorher if isinstance(vorher, bytes) and isinstance(jetzt, bytes) else vorher == jetzt


def ablage_zurueck(ablage, art: str, inhalt) -> None:
    if art == "leer":
        ablage.leere()
    elif art == "text":
        ablage.setze_text(inhalt)
    elif art == "reich":
        ablage.setze_reich(inhalt)
    else:
        ablage.setze(ablage.CF_DIB, inhalt["dib"], privat=True, dazu=inhalt["dazu"])
    if not _dasselbe({"art": art, "inhalt": inhalt}, dict(zip(("art", "inhalt"), ablage_sichern(ablage)))):
        raise OSError(T("kon.s.f.ablage_anders"))


# -- Der Prüfstand: was eine Prüfung anfassen darf --------------------------------------------------------------------------------------
class Pruefstand:
    """d: das Hauptprogramm (__main__.Dirigent). Fenster, Bühne und Werkzeuge entstehen beim ersten Gebrauch und gehören nur dem Test."""

    def __init__(self, d):
        from . import ablage, uia
        self.d, self.k, self.w, self.uia, self.ablage = d, d.k, d.w, uia, ablage
        self.hand, self.haende, self.stopp = d.hand, d.haende, d.stopp
        self.daten = konfigmodul.datenordner()
        self.ansage_t = time.monotonic()
        self.ergriffen = self.maus_weg = False  # der Nutzer griff in dieser Prüfung zur Maus; er tat es zweimal, sie gehört ihm
        self.grund = GRUND[::-1]  # BGR; die Bühne misst nach, wie der Grund wirklich aussieht
        self.fakten: dict[str, str] = {}  # für die Angaben am Schluss des Berichts
        self.reste: list[str] = []  # was sich nicht zurücklegen liess
        self._teile, self._kaputt, self._raeume, self._abbau = {}, {}, [], []
        self._liegt: int | None = None
        self._probe: tuple | None = None
        self._maus = self._vorn = None
        self._einstellungen = self._einstellungen_jetzt()

    # -- anhalten, warten, aufräumen --
    def halt(self) -> None:
        if self.stopp.is_set() or getattr(threading.current_thread(), "vorbei", False):
            raise Vorbei

    def schlafe(self, sekunden: float) -> None:
        self.warte(lambda: False, sekunden)

    def warte(self, bedingung, sekunden: float = 2.0, takt: float = 0.03):
        """Bis die Bedingung etwas gibt (das kommt zurück) oder die Zeit um ist (dann False). Notstopp wirkt sofort."""
        ende = time.monotonic() + sekunden
        while True:
            self.halt()
            if da := bedingung():
                return da
            if time.monotonic() >= ende:
                return False
            time.sleep(takt)

    def soll(self, stimmt, grund: str) -> None:
        if not stimmt:
            raise GehtNicht(grund)

    def danach(self, tue) -> None:
        """Nach dieser Prüfung aufräumen, wie sie auch endet. Darf nicht auf u.halt oder u.warte bauen: Nach "Stopp" räumt er trotzdem auf."""
        self._raeume.append(tue)

    def am_schluss(self, tue) -> None:
        self._abbau.append(tue)

    def raeume_auf(self) -> None:
        self._abarbeiten(self._raeume)

    def _abarbeiten(self, liste: list) -> None:
        """Das Letzte zuerst, jeder Schritt für sich und mit Frist."""
        while liste:
            tue, fehler = liste.pop(), []

            def lauf(tue=tue, fehler=fehler):
                try:
                    tue()
                except Exception as e:  # noqa: BLE001  der nächste Schritt kommt trotzdem
                    fehler.append(f"{type(e).__name__}: {e} ({spur(e)})")
            faden = threading.Thread(target=lauf, daemon=True)
            faden.start()
            faden.join(5.0)
            if faden.is_alive():
                fehler.append(T("kon.s.f.haengt", s=5, wo=spur_jetzt(faden)))
            self.reste += fehler

    def _einmal(self, was: str, baue):
        """Einmal bauen. Ging es nicht, sagen es die nächsten Prüfungen gleich, statt nochmals zu warten."""
        if was in self._teile:
            return self._teile[was]
        if was in self._kaputt:
            raise Ausgelassen(self._kaputt[was])
        self._kaputt[was] = T(f"kon.s.a.ohne_{was}")
        self._teile[was] = baue()
        del self._kaputt[was]
        return self._teile[was]

    # -- das eigene Fenster --
    @property
    def fenster(self) -> Testfenster:
        return self._einmal("fenster", self._neues_fenster)

    def _neues_fenster(self) -> Testfenster:
        self._vorn, self._maus = self.haende.vorn_merken(), self.hand.cursor()
        self.am_schluss(self._zurueck_nach_vorn)
        f = Testfenster()
        self.am_schluss(f.ende)
        f.zeige(self._hinweis())
        self.lege(self.schirm_nr, f)
        self.d.schirm_melden()  # die Figur des Nutzers wieder obenauf: Dort steht, wie weit er ist
        return f

    def _hinweis(self, dazu: str = "") -> str:
        taste = self.k["tasten"]["stopp"]
        return T("kon.s.fenster", taste=T(f"taste.{taste}") if f"taste.{taste}" in TEXTE else taste.upper()) + (f"  {dazu}" if dazu else "")

    @property
    def schirm_nr(self) -> int:
        """Der Bildschirm, auf dem er sonst arbeitet: gewählt oder unter der Maus, für den ganzen Test derselbe."""
        if "schirm" not in self._teile:
            self._teile["schirm"] = self.d.augen.arbeits_schirm()
        return self._teile["schirm"]

    def lege(self, nr: int, fenster: Testfenster | None = None) -> None:
        """Das Testfenster über die ganze Arbeitsfläche eines Bildschirms: Dann liegt nichts vom Nutzer darunter, das ein Klick träfe."""
        f = fenster or self.fenster
        l, o, r, u = self.w.monitore()[nr]["arbeit"]
        self._liegt = nr
        for _ in range(3):  # auf einem Bildschirm mit anderer Skalierung stellt sich das Fenster nochmals selbst um
            self.w.setze_rechteck(f.hwnd, l, o, r - l, u - o)
            if self.warte(lambda: abs((s := f.stand())["breite"] * s["dpr"] - (r - l)) < 12, 1.0, 0.1):
                return
        raise GehtNicht(T("kon.s.f.fenster_gross", nr=nr + 1))

    def ueber_alles(self) -> list[tuple[int, int, int, int]]:
        """Für diese Prüfung das Testfenster über alle Bildschirme: Dann ist überall derselbe ruhige Grund. Gibt ihre Arbeitsflächen."""
        f, flaechen = self.fenster, [m["arbeit"] for m in self.w.monitore()]
        l, o, r, u = flaechen[self.schirm_nr]
        self.danach(lambda: self.w.setze_rechteck(f.hwnd, l, o, r - l, u - o))
        self._liegt = None  # danach rückt es "frei" wieder genau zurecht
        x, y, x2, y2 = (g(a[k] for a in flaechen) for k, g in enumerate((min, min, max, max)))
        self.w.setze_rechteck(f.hwnd, x, y, x2 - x, y2 - y)
        for nr, a in enumerate(flaechen, 1):
            self.soll(self.warte(lambda a=a: anders(self.roh(a)[::3, ::3], self.grund) < (a[2] - a[0]) * (a[3] - a[1]) / 9 * 0.4, 1.5, 0.05), T("kon.s.f.fenster_gross", nr=nr))
        return flaechen

    def rahmen(self) -> tuple[int, int, int, int]:
        r = self.w.rahmen(self.fenster.hwnd)
        return r.left, r.top, r.right, r.bottom

    def auf_schirm(self, x: float, y: float, stand: dict | None = None) -> tuple[int, int]:
        """Ein Punkt des Testfensters in echten Pixeln."""
        l, o, _, _ = self.rahmen()
        dpr = (stand or self.fenster.stand())["dpr"]
        return round(l + x * dpr), round(o + y * dpr)

    def mitte(self, was: str) -> tuple[int, int]:
        """Die Mitte von "feld", "passwort", "knopf" oder "ziel" in echten Pixeln."""
        s = self.fenster.stand()
        x, y, b, h = s[was]
        return self.auf_schirm(x + b / 2, y + h / 2, s)

    def gesperrte(self) -> list[tuple[int, int, int, int]]:
        """Wo gesperrte Fenster liegen, auch die unter dem Testfenster: Dort ist jedes Bild für Claude schwarz (augen.schwarze_flaechen). Sein eigenes Protokoll ist eines davon."""
        from .pfoertner import gesperrt
        return [(f.links - 8, f.oben - 8, f.rechts + 8, f.unten + 8) for f in self.d.augen.hole_fenster() if not f.klein and gesperrt(f.prozess, f.titel, self.k.regeln)]

    def frei_von_gesperrten(self, a: tuple[int, int, int, int], zu: list | None = None) -> bool:
        return not any(a[0] < z[2] and a[2] > z[0] and a[1] < z[3] and a[3] > z[1] for z in (self.gesperrte() if zu is None else zu))

    def heller_grund(self) -> tuple[int, int, int, int]:
        """Ein Stück des leeren Grunds, unter dem kein gesperrtes Fenster liegt; das grösste, das sich findet, zuerst um die Mitte."""
        (l, o, r, u), zu = self.freier_grund(), self.gesperrte()
        if self.frei_von_gesperrten((l, o, r, u), zu):
            return l, o, r, u
        for b, h in ((420, 260), (300, 190), (200, 130)):
            if b > r - l or h > u - o:
                continue
            orte = [(x, y, x + b, y + h) for x in {*range(l, r - b, 24), r - b} for y in {*range(o, u - h, 24), u - h}]
            if da := [a for a in orte if self.frei_von_gesperrten(a, zu)]:
                return min(da, key=lambda a: math.dist(((a[0] + a[2]) / 2, (a[1] + a[3]) / 2), ((l + r) / 2, (o + u) / 2)))
        raise Ausgelassen(T("kon.s.a.verdeckt"))

    def freier_grund(self) -> tuple[int, int, int, int]:
        s = self.fenster.stand()
        l, o, r, u = leer(s["breite"], s["hoehe"])
        return *self.auf_schirm(l, o, s), *self.auf_schirm(r, u, s)

    # -- Maus und Tastatur, nur im eigenen Fenster --
    def frei(self) -> None:
        """Vor jeder Prüfung mit Maus oder Tastatur: warten, bis die Sprechtaste oben ist und die Maus ruht, dann das Testfenster nach vorn."""
        h = self.hand
        h.loslassen()
        taste = getattr(self.d, "sprechtaste", lambda: False)
        if not self.warte(lambda: not taste() and h.bewegt_vor() >= RUHE_S, GEDULD_S):
            self.maus_weg = True
            raise Ausgelassen(T("kon.s.a.maus"))
        hwnd = self.fenster.hwnd
        if self._liegt != self.schirm_nr:
            self.lege(self.schirm_nr)
        self.soll(self.warte(lambda: self.w.nach_vorn(hwnd), 2.0, 0.2), T("kon.s.f.nicht_vorn"))
        h.maus_merken()

    def sicher(self, hwnd: int | None = None) -> None:
        """Vor jedem Klick und jeder Taste: nur, solange das Testfenster (oder das eigene Terminal, hwnd) vorn ist. Sonst träfe es ein Programm des Nutzers."""
        self.halt()
        if self.w.user32.GetForegroundWindow() != (hwnd or self.fenster.hwnd):
            raise GehtNicht(T("kon.s.f.fremd_vorn"))

    def klick(self, x: int, y: int) -> None:
        self.sicher()
        self.hand.klick(x, y, "left_click")

    def arten(self) -> list[str]:
        """Was im Testfenster ankam, der Reihe nach: "runter", "hoch", "esc"."""
        return [e["art"] for e in self.fenster.stand()["ereignisse"]]

    def maus_hoch(self) -> None:
        """Bleibt die Maustaste unten, zöge die nächste Bewegung etwas mit."""
        if self.w.user32.GetAsyncKeyState(1) & 0x8000:
            self.w._sende([self.w._maus(0x0004)])

    @contextlib.contextmanager
    def stopp_probe(self):
        """Solange ist ein Druck auf die Stopp-Taste nur eine Probe: Er kommt über denselben Weg an wie sonst, hält aber nichts an. Ein gesprochenes
        "Stopp" gilt weiter."""
        d, kam = self.d, threading.Event()
        echt, eigen = d.notstopp, "notstopp" in vars(d)

        def probe(**wie):
            if not kam.is_set() and sys._getframe(1).f_code.co_name in ("_tasten", "stopptaste"):  # von der Tastenschleife, nicht vom Ohr
                kam.set()
                return
            echt(**wie)
        d.notstopp = probe
        try:
            yield kam
        finally:
            if eigen:
                d.notstopp = echt
            else:
                del d.notstopp  # wieder die Methode der Klasse

    # -- die Zwischenablage --
    def leihe_ablage(self) -> None:
        """Für diese Prüfung; danach liegt darin wieder, was vorher darin war. Kopiert der Nutzer inzwischen selbst etwas, bleibt das."""
        vorher = ablage_sichern(self.ablage)
        self.meine_nummer: int | None = None  # nach dem letzten eigenen Hineinlegen

        def zurueck():
            art, inhalt = self.ablage.lies()
            if inhalt in (DAVOR, TEXT, TEXT.replace("\n", "\r\n")) or self.meine_nummer is not None and self.ablage.nummer() == self.meine_nummer:
                ablage_zurueck(self.ablage, *vorher)
        self.danach(zurueck)

    # -- Augen, Bühne, Werkzeuge: dieselben Klassen wie sonst, aber eigene --
    @property
    def augen(self):
        def neu():
            from .augen import Augen
            a = Augen(self._ohne_eigene_buehne, self.k.regeln, self.hand.cursor)
            a.bild_tokens, a.vorhang = self.d.augen.bild_tokens, self._ohne_buehnen
            return a
        return self._einmal("augen", neu)

    def _ohne_eigene_buehne(self) -> list:
        """Die offenen Fenster, wie das Hauptprogramm sie sieht: ohne die eigene Bühne. Die des Tests kennt es nicht. Stünde sie in der Liste, läge sie für darunter.py als fremdes Fenster über allem, und
        unter der Zeichnung bliebe es grau, sobald hinter dem Testfenster noch etwas offen ist: So schlug "ohneblinzeln" an, obwohl der Videomodus stimmte."""
        alle, b = self.d.augen.hole_fenster(), self._teile.get("buehne")
        return alle if b is None else [f for f in alle if self.uia._pid(f.hwnd) not in b.pid]

    @contextlib.contextmanager
    def _ohne_buehnen(self, wofuer: str = "selbsttest", blinzeln: bool = False):
        """Um jedes Foto: wie sonst, nur für beide Bühnen. Die des Nutzers blendet sich dafür aus; ob das Foto auch ohne Ausblenden geht, zeigt die eigene (Prüfung ohneblinzeln)."""
        eigen = self._teile.get("vorhang")
        with self.d.vorhang.fuer_foto(wofuer, blinzeln=True), eigen.fuer_foto(wofuer, blinzeln=blinzeln) if eigen else contextlib.nullcontext() as decke:
            yield decke

    def foto(self, nr: int | None = None):
        """(Bild als [Zeile, Spalte, RGB], Abbild) auf demselben Weg wie jedes Bild für Claude."""
        a = self.augen
        try:
            jpeg, abbild = a.bild(self.schirm_nr if nr is None else nr)
        finally:
            a.nummer = self.schirm_nr
        return self.pixel(jpeg), abbild

    @staticmethod
    def pixel(jpeg: bytes):
        import io
        import numpy as np
        from PIL import Image
        return np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB"))

    def im_foto(self, kasten: tuple[int, int, int, int]):
        """Das Stück eines frischen Fotos, das diesen Kasten (echte Pixel) zeigt."""
        feld, a = self.foto()
        (l, o), (r, u) = a.zum_bild(*kasten[:2]), a.zum_bild(*kasten[2:])
        return feld[max(o, 0):max(u, 1), max(l, 0):max(r, 1)]

    def roh(self, kasten: tuple[int, int, int, int]):
        """Was ein anderes Aufnahmeprogramm dort sieht ([Zeile, Spalte, BGR]). Die Bühne des Nutzers ist dabei ausgeblendet, die des Tests nicht."""
        import mss
        import numpy as np
        l, o, r, u = kasten
        with mss.mss() as s, self.d.vorhang.fuer_foto("selbsttest", blinzeln=True):
            bild = s.grab({"left": l, "top": o, "width": r - l, "height": u - o})
        return np.frombuffer(bild.bgra, np.uint8).reshape(bild.size[1], bild.size[0], 4)[:, :, :3]

    def zu_sehen(self, kasten: tuple[int, int, int, int]) -> int:
        """Wie viele Pixel ein anderes Aufnahmeprogramm in diesem Kasten sieht, die nicht zum leeren Grund gehören."""
        return anders(self.roh(kasten), self.grund)

    @property
    def buehne(self):
        return self._einmal("buehne", self._neue_buehne)

    def neue_buehne(self, dreid: str) -> None:
        """Die Bühne des Tests ist hinüber: eine neue, die 3D einfacher zeichnet."""
        alt = self._teile.pop("buehne", None)
        for name in ("werkzeuge", "vorhang"):
            self._teile.pop(name, None)
        if alt is not None and alt.lebt():
            alt.neu("Selbsttest")  # hueten ist aus: Sie endet nur
        self._dreid = dreid

    _dreid: str | None = None

    def _neue_buehne(self):
        """Eine zweite Bühne nur für den Test: Was der Nutzer an der Tafel hat, bleibt stehen."""
        import numpy as np
        from .buehne import Buehne
        from .speicher import GUT, messe
        from .videomodus import Vorhang
        if messe().ram != GUT:  # ein zweiter Browser: nicht, wenn es ohnehin eng ist
            raise Ausgelassen(T("kon.s.a.speicher"))
        kasten = self.freier_grund()  # zuerst das Testfenster: Es liegt darunter
        self.grund = tuple(int(v) for v in np.median(self.roh(kasten), axis=(0, 1)))
        dreid = self._dreid if self._dreid is not None else getattr(self.d.buehne, "dreid", "")
        proto = types.SimpleNamespace(schreibe=lambda art, **mehr: self.d.protokoll.schreibe(art, wer="Prüf dich", **mehr))  # stirbt sie, soll der Grund im Protokoll stehen
        t, b, vorher = time.monotonic(), Buehne(True, proto, hueten=False, dreid=dreid), set(self.uia.EIGENE_PIDS)
        self.am_schluss(b.ende)
        b.bei_pid = self.uia.EIGENE_PIDS.add
        self.uia.EIGENE_PIDS |= b.pid
        self.am_schluss(lambda: self.uia.EIGENE_PIDS.difference_update(b.pid - vorher))
        b.sende({"art": "tafel", "ton": konfigmodul.aussehen(self.k)})  # dasselbe Aussehen wie beim Nutzer
        self._buehne_hin(b)
        self.soll(self.warte(lambda: (b.frage({"art": "messen", "ms": 0}, 1.0) or {}).get("ok"), 20.0, 0.1), T("kon.s.f.buehne_laedt" if b.lebt() else "kon.s.f.buehne_tot"))
        self._teile["vorhang"] = Vorhang(b, Protokoll(None))
        self._teile["buehne_s"] = time.monotonic() - t
        return b

    def _buehne_hin(self, b) -> None:
        """Über den Bildschirm des Tests, zuoberst: Klickte jemand auf das Testfenster, läge es sonst darüber."""
        l, o, br, h = self.d.augen.schirm(self.schirm_nr)
        b.sende({"art": "schirm", "links": l, "oben": o, "breite": br, "hoehe": h})

    @property
    def vorhang(self):
        """Der Videomodus der eigenen Bühne (videomodus.Vorhang)."""
        self.buehne
        return self._teile["vorhang"]

    def im_video(self) -> None:
        """Für diese Prüfung den Videomodus der eigenen Bühne an: Dann lässt sich nachsehen, was sie zeichnet."""
        self._buehne_hin(self.buehne)
        self.video_an()

    def video_an(self) -> None:
        self.soll(self.vorhang.schalten(True), T("kon.s.f.video_an"))
        self.danach(lambda: self.vorhang.schalten(False))

    @property
    def werkzeuge(self):
        """Eigene Werkzeuge mit eigener Bühne und Tafel, ohne Stimme."""
        return self._einmal("werkzeuge", lambda: self._neue_werkzeuge(self.buehne))

    @property
    def schreibzeug(self):
        """Eigene Werkzeuge nur zum Schreiben: ohne Bühne."""
        return self._einmal("schreibzeug", lambda: self._neue_werkzeuge(types.SimpleNamespace(sende=lambda befehl: None)))

    def _neue_werkzeuge(self, buehne):
        from .werkzeuge import Werkzeuge
        stumm = types.SimpleNamespace(sage=lambda *a, **kw: None, vorbereiten=lambda *a: None, still=lambda: None, spricht=threading.Event(), toent=threading.Event())
        a = self.augen
        a.vorzeigen = getattr(self._teile.get("vorhang"), "mit_buehne", None)  # Fotos MIT Bühne, wo es sie gibt
        return Werkzeuge(self.haende, a, buehne, stumm, KeineKarte(), self.k.regeln, Protokoll(None), self.stopp)

    @contextlib.contextmanager
    def nur_in(self, w, hwnd: int):
        """Solange handeln diese Werkzeuge nur in einem Fenster: Vor jedem Klick und jeder Taste sehen sie nach, ob es noch vorn ist."""
        echt = w.halt

        def halt():
            self.sicher(hwnd)
            echt()
        w.halt = halt
        try:
            yield w
        finally:
            del w.halt  # wieder die Methode der Klasse

    def kasten_der_tafel(self) -> tuple[int, int, int, int]:
        """Wo die eigene Tafel gerade liegt, in echten Pixeln."""
        w = self.werkzeuge
        formen = [f for _, _, f in w.zeichnungen if "x2" in f]
        self.soll(formen, T("kon.s.f.nichts_gezeichnet"))
        a, (l, o, r, u) = w.abbild, self.rahmen()  # nur, was über dem Testfenster liegt: Darunter kennt er den Grund
        x, y = a.zum_schirm(min(f["x"] for f in formen), min(f["y"] for f in formen))
        x2, y2 = a.zum_schirm(max(f["x2"] for f in formen), max(f["y2"] for f in formen))
        return max(x, l), max(y, o), min(x2, r), min(y2, u)

    # -- Ohr und Stimme --
    def hoere(self, sekunden: float) -> tuple[list, int, str]:
        """Was das Mikrofon gerade liefert: (Blöcke, Rate, Name). Hört er schon zu, wird nur mitgelesen. Nichts davon wird aufgehoben oder erkannt."""
        o, bloecke = self.d.ohr, []
        if o is None:
            return self._eigenes_ohr(sekunden)
        schlange = o._ton
        weiter = schlange.put_nowait

        def mit(block):
            bloecke.append(block)
            weiter(block)
        schlange.put_nowait = mit
        try:
            self.schlafe(sekunden)
        finally:
            del schlange.put_nowait
        return bloecke, o.rate, o.geraet()

    def _eigenes_ohr(self, sekunden: float) -> tuple[list, int, str]:
        import sounddevice as sd
        from . import mikrofon
        name, bloecke = self.k["ohr"].get("mikrofon") or "", []
        with mikrofon.SPERRE:
            geraet = next((i for i, g in enumerate(sd.query_devices()) if name and g["max_input_channels"] > 0 and name.lower() in g["name"].lower()), None)
            info = sd.query_devices(geraet, "input")
            rate = int(info["default_samplerate"])
            strom = sd.InputStream(samplerate=rate, channels=1, dtype="float32", device=geraet, callback=lambda d, *_: bloecke.append(d[:, 0].copy()))
            strom.start()
        try:
            self.schlafe(sekunden)
        finally:
            with mikrofon.SPERRE:
                strom.stop()
                strom.close()
        return bloecke, rate, str(info["name"])

    def erkenner(self) -> tuple[object, bool]:
        """(Modell, auf dem Prozessor?). Ist keines geladen (Konsole), lädt er es, aber nie aus dem Netz."""
        from . import ohr
        if self.d.ohr is not None:
            return self.d.ohr.erkenner, bool(self.d.ohr.auf_cpu)
        o = self.k["ohr"]
        if not (ohr.modell_da(o["modell"]) and ohr.modell_da(o.get("modell_cpu", "small"))):
            raise Ausgelassen(T("kon.s.a.modell"))
        m, wie = ohr.lade_erkenner(o["modell"], lambda s: None, o.get("modell_cpu", "small"), sprache())
        return m, "Prozessor" in wie

    def sprich_als_daten(self, satz: str) -> tuple[object, int]:
        """Die eigene Stimme als Ton (int16, Rate), ohne Lautsprecher: So hört das Mikrofon nichts davon, und es gibt kein Echo."""
        m = self.d.mund
        try:
            if m.an and not m.stumm:  # in seiner Werkstatt, nie daneben: Piper verträgt keine zwei Sätze zugleich
                m.vorbereiten(satz)
                with m._sperre:
                    entsteht = m._toene.pop((m._sprache(), satz), None)
                ton = entsteht.result(timeout=20) if entsteht is not None else None
            else:
                ton = m._ton(satz)
            return ton or windows_ton(satz, sprache())
        except Exception as e:  # noqa: BLE001  ohne Ton gibt es hier nichts zu erkennen; ob die Stimme geht, prüft "stimme"
            raise Ausgelassen(T("kon.s.a.ton", grund=f"{type(e).__name__}: {e}")) from None

    def hoerprobe(self) -> tuple[object, bool, object, str]:
        """(Modell, auf dem Prozessor?, der Prüfsatz als Ton fürs Erkennen, Wörterliste), für beide Prüfungen des Ohrs nur einmal gemacht."""
        if self._probe is None:
            import numpy as np
            from . import ohr
            modell, cpu = self.erkenner()
            ton, rate = self.sprich_als_daten(T("kon.s.satz"))
            self._probe = modell, cpu, ohr.auf_16k(np.asarray(ton).astype(np.float32) / 32768, rate), self.d.ohr.woerter(sprache()) if self.d.ohr is not None else ""
        return self._probe

    # -- am Ende --
    def _einstellungen_jetzt(self) -> str:
        try:
            return hashlib.sha256((konfigmodul.WURZEL / "einstellungen.toml").read_bytes()).hexdigest()
        except OSError:
            return ""

    def _zurueck_nach_vorn(self) -> None:
        """Läuft als Letztes, das Testfenster ist schon zu. Hat der Nutzer inzwischen selbst etwas nach vorn geholt oder die Maus, bleibt es so."""
        self.hand.loslassen()
        if self.maus_weg or self.hand.bewegt_vor() < RUHE_S:
            return
        self.haende.vorn_zurueck(self._vorn)
        if self._maus is not None:
            self.hand.bewege(*self._maus)
            self.hand.loslassen()

    def abbau(self) -> Ergebnis:
        """Alles weg, was der Test aufgestellt hat. Das Ergebnis steht als letzte Prüfung im Bericht."""
        t = time.monotonic()
        self.raeume_auf()
        self._abarbeiten(self._abbau)
        if self._einstellungen_jetzt() != self._einstellungen:
            self.reste.append(T("kon.s.f.einstellungen"))
        for was in ("fenster", "buehne"):
            prozess = getattr(self._teile.get(was), "prozess", None)
            if prozess is not None and prozess.poll() is None:
                self.reste.append(T("kon.s.f.noch_offen", was=T(f"kon.s.{was}_name")))
        return Ergebnis("aufgeraeumt", GEHT_NICHT if self.reste else GEHT, time.monotonic() - t, "; ".join(self.reste) or T("kon.s.d.aufgeraeumt"))


# -- Der Lauf ----------------------------------------------------------------------------------------------------------------------
class Lauf:
    """Eine Prüfung nach der anderen, die mit Maus und Tastatur zuletzt. Keine hält die nächste auf."""

    def __init__(self, u: Pruefstand, pruefungen=None, zeige=lambda i, n, name: None, gesamt_s: float = GESAMT_S):
        self.u, self.zeige, self.gesamt_s, self.bis = u, zeige, gesamt_s, math.inf
        self.liste = sorted(PRUEFUNGEN if pruefungen is None else pruefungen, key=lambda p: p.hand)

    def los(self) -> list[Ergebnis]:
        aus, start = [], time.monotonic()
        self.bis = start + self.gesamt_s + 10
        for i, p in enumerate(self.liste, 1):
            if self.u.stopp.is_set():
                aus.append(Ergebnis(p.name, AUSGELASSEN, text=T("kon.s.a.gestoppt")))
            elif time.monotonic() - start > self.gesamt_s:
                aus.append(Ergebnis(p.name, AUSGELASSEN, text=T("kon.s.a.zeit")))
            elif p.hand and self.u.maus_weg:
                aus.append(Ergebnis(p.name, AUSGELASSEN, text=T("kon.s.a.maus")))
            else:
                try:
                    self.zeige(i, len(self.liste), p.name)
                except Exception:  # noqa: BLE001  nur zum Zeigen
                    pass
                aus.append(self._eine(p))
        return aus

    def _eine(self, p: Pruefung) -> Ergebnis:
        e = self._versuch(p)
        if not (p.hand and self.u.ergriffen) or self.u.stopp.is_set():
            return e
        e = self._versuch(p)  # der Nutzer kam an die Maus: Er wartet, bis sie ruht, und versucht es nochmals
        if self.u.ergriffen:  # schon wieder: Dann braucht er sie
            self.u.maus_weg = True
            return Ergebnis(p.name, AUSGELASSEN, e.sekunden, T("kon.s.a.maus"))
        return e

    def _versuch(self, p: Pruefung) -> Ergebnis:
        u, e = self.u, Ergebnis(p.name, GEHT)
        u.ergriffen = False

        def tue(e=e):  # e gehört diesem Versuch: Wacht ein hängender Faden spät auf, schreibt er nicht mehr in den Bericht
            try:
                if p.hand:
                    u.frei()
                e.text = str(p.tut(u) or "")
            except Ausgelassen as x:
                e.stand, e.text = AUSGELASSEN, str(x)
            except Vorbei:
                e.stand, e.text = AUSGELASSEN, T("kon.s.a.gestoppt")
            except Exception as x:  # noqa: BLE001  genau dafür ist der Test da
                from .werkzeuge import Gestoppt
                if isinstance(x, Gestoppt) and u.stopp.is_set():  # so halten die Werkzeuge an
                    e.stand, e.text = AUSGELASSEN, T("kon.s.a.gestoppt")
                    return
                e.stand, e.text, e.stelle, e.wort = GEHT_NICHT, str(x) if isinstance(x, GehtNicht) else f"{type(x).__name__}: {x}", spur(x), "" if isinstance(x, GehtNicht) else art(x)
                u.ergriffen = p.hand and not getattr(threading.current_thread(), "vorbei", False) and u.hand.uebernommen()
        faden = threading.Thread(target=tue, daemon=True, name=f"selbsttest-{p.name}")
        start = time.monotonic()
        faden.start()
        ende = min(start + p.frist, max(self.bis, start + 3))
        while faden.is_alive() and time.monotonic() < ende:
            faden.join(0.05)
            if u.stopp.is_set():
                ende = min(ende, time.monotonic() + 2.0)
        if faden.is_alive():
            faden.vorbei = True  # wacht er doch noch auf, fasst er nichts mehr an (Pruefstand.halt)
            e = Ergebnis(p.name, AUSGELASSEN, text=T("kon.s.a.gestoppt")) if u.stopp.is_set() else \
                Ergebnis(p.name, GEHT_NICHT, text=T("kon.s.f.haengt", s=round(time.monotonic() - start), wo=spur_jetzt(faden)), stelle=spur_jetzt(faden))
        e.sekunden = time.monotonic() - start
        u.raeume_auf()
        if p.hand:
            u.hand.loslassen()
        return e


# -- Die Prüfungen ------------------------------------------------------------------------------------------------------------------
def ms(seit: float) -> int:
    """seit: time.perf_counter(). Die gewöhnliche Uhr (time.monotonic) springt unter Windows mit Python 3.12 in Schritten von 15.6 ms: Kurzes hiesse 0 oder 16 ms."""
    return round((time.perf_counter() - seit) * 1000)


@pruefung("stimme", frist=STIMME_S + 2)
def _stimme(u: Pruefstand) -> str:
    """Gemessen am ersten Satz, den er ohnehin sagt."""
    m = u.d.mund
    if m.stumm or not m.an:
        raise Ausgelassen(T("kon.s.a.stimme"))
    u.soll(u.warte(m.toent.is_set, STIMME_S, 0.01), T("kon.s.f.stimme", name=m.welche(), s=f"{STIMME_S:.0f}"))
    return T("kon.s.d.stimme", name=m.welche(), s=f"{time.monotonic() - u.ansage_t:.2f}")


@pruefung("ton", frist=10)
def _ton(u: Pruefstand) -> str:
    """Sagt Windows, welche Programme gerade klingen (ton.py)? Davon lebt das Ja ohne Sprechtaste. Gleich nach "stimme": Da klingt meist noch die eigene.
    In den Bericht kommt nur, wie viele es sind, nie welche."""
    from .ton import LUECKE_S, TAKT_S, windows_sitzungen
    if not (konfigmodul.ja_ohne_taste(u.k) or konfigmodul.karten(u.k) == "wichtig"):
        raise Ausgelassen(T("kon.s.a.ton_aus"))
    klang, gehoert, dauer = u.d.mund.toent, set(), 0
    mit_stimme = klang.is_set()
    with windows_sitzungen() as lies:
        for _ in range(12):
            t = time.perf_counter()
            gehoert |= {pid for pid, _pegel in lies()}
            dauer = max(dauer, ms(t))
            if os.getpid() in gehoert or not klang.is_set():
                break
            u.schlafe(0.1)
    u.soll(os.getpid() in gehoert or not (mit_stimme and klang.is_set()), T("kon.s.f.ton_taub"))
    u.soll(dauer < (LUECKE_S - TAKT_S) * 1000, T("kon.s.f.ton_langsam", ms=dauer))
    return T("kon.s.d.ton", n=len(gehoert), ms=dauer)


@pruefung("leiser", frist=12)
def _leiser(u: Pruefstand) -> str:
    """Weiss er, ob ein Video läuft, hält er sich nicht selbst dafür, und lässt sich ein Programm leiser und wieder laut stellen (ton.Leiser)? Gleich nach "ton": Da klingt meist noch die eigene Stimme.
    In den Bericht kommt nur, wie viele Programme es sind, nie welche."""
    from .ton import LAEUFT_AB_S, windows_lautstaerken
    h = u.d.mund.horcher
    if h is None:
        raise Ausgelassen(T("kon.s.a.leiser_aus"))
    u.soll(u.warte(lambda: h._gehoert(h.uhr() - 0.5) is not None, LAEUFT_AB_S), T("kon.s.f.leiser_taub", fehler=h.fehler or "?"))
    u.soll(not {os.getpid()} & set(h._stand.dauer), T("kon.s.f.leiser_ich"))
    laeuft = h.laeuft()[0] == "laeuft"
    with windows_lautstaerken() as (lies, setze):
        alle, eigene = lies(), set(h.eigene())
        probe = next(((k, w) for k, (pid, w, spielt) in alle.items() if spielt and pid and pid not in eigene and w > 0.1), None)
        if probe is not None:  # ein Zehntel leiser und gleich zurück: kaum zu hören
            kennung, wert = probe
            try:
                setze({kennung: wert * 0.9})
                u.schlafe(0.1)
            finally:
                setze({kennung: wert})
            ist = lies().get(kennung, (0, wert, False))[1]
            u.soll(abs(ist - wert) < 0.02, T("kon.s.f.leiser_zurueck", war=round(ist * 100), soll=round(wert * 100)))
    return T("kon.s.d.leiser", was=T("kon.s.leiser.laeuft" if laeuft else "kon.s.leiser.still"), n=len(alle), probe=T("kon.s.leiser.probe") if probe else "")


@pruefung("headset", frist=10)
def _headset(u: Pruefstand) -> str:
    """Stecken Mikrofon und Ausgabe im selben Headset (ton.dasselbe_headset)? Beide Antworten sind in Ordnung: Hier steht nur, was er darüber weiss und was daraus folgt."""
    from .ton import windows_headset
    if u.d.ohr is None:
        raise Ausgelassen(T("mikrofon.keines"))
    name = u.d.ohr.geraet()
    dasselbe, mikro, ausgabe = windows_headset(name)
    namen = {"mikro": mikro.name if mikro else name, "ausgabe": ausgabe.name if ausgabe else "?"}
    if dasselbe:
        return T("kon.s.d.headset_ja", **namen)
    warum = T("kon.s.headset.kein_mikro" if mikro is None else "kon.s.headset.keine_kennung" if dasselbe is None else "kon.s.headset.anderes" if mikro.kennung.lower() != ausgabe.kennung.lower() else
              "kon.s.headset.kein_kopfhoerer")
    return T("kon.s.d.headset_unbekannt" if dasselbe is None else "kon.s.d.headset_nein", warum=warum, **namen)


@pruefung("ordner")
def _ordner(u: Pruefstand) -> str:
    datei, inhalt = u.daten / "selbsttest.tmp", "Äöü €\n" * 200
    u.danach(lambda: datei.unlink(missing_ok=True))
    datei.write_text(inhalt, encoding="utf-8")
    u.soll(datei.read_text(encoding="utf-8") == inhalt, T("kon.s.f.ordner"))
    frei = shutil.disk_usage(u.daten).free / 1024 ** 3
    u.soll(frei >= 1, T("kon.s.f.platte", gb=f"{frei:.1f}"))
    return T("kon.s.d.ordner", gb=f"{frei:.0f}")


@pruefung("dateien", frist=15)
def _dateien(u: Pruefstand) -> str:
    """Ordnet in einem eigenen Ordner in den Downloads und holt alles zurück (dateien.py). Angefasst wird nur dieser Ordner, und danach ist er weg."""
    from . import dateien
    d = dateien.Dateien(None, dateien.Platte(), dateien.Buch())
    fehlt = [ort for ort in dateien.ORTE if ort not in d._wurzeln()]
    u.soll(not {"desktop", "downloads"} & set(fehlt), T("kon.s.f.dateien_ort", orte=", ".join(T(f"dateien.ort.{o}") for o in fehlt)))
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    eigen = Path(d.wurzel("downloads")) / name
    u.danach(lambda: shutil.rmtree(eigen) if eigen.is_dir() else None)
    (eigen / "Texte").mkdir(parents=True)
    vorher = {"a.txt": "neu", "b.png": "bild", "offen.txt": "offen", "Texte/a.txt": "alt"}
    for n, text in vorher.items():
        (eigen / n).write_text(text, encoding="utf-8")
    if sys.platform == "win32":  # ein Tunnel aus dem Ordner hinaus: Den darf er nicht einmal sehen
        import _winapi
        _winapi.CreateJunction(str(u.daten), str(eigen / "Tunnel"))
        u.danach(lambda: os.rmdir(eigen / "Tunnel"))  # nimmt nur den Tunnel, vor dem Ordner

    def liegt() -> dict:
        return {str(p.relative_to(eigen)).replace("\\", "/"): p.read_text(encoding="utf-8") for o in (eigen, eigen / "Texte", eigen / "Bilder") if o.is_dir() for p in o.iterdir() if p.is_file()}
    u.soll("Tunnel" not in d.tu(f"Downloads/{name}"), T("kon.s.f.dateien_tunnel"))
    t = time.perf_counter()
    with open(eigen / "offen.txt", encoding="utf-8"):  # solange gibt Windows sie nicht her
        d.tu(f"Downloads/{name}", [{"ordner": "Texte", "was": ["a.txt", "offen.txt"]}, {"ordner": "Bilder", "was": ["*.png"]}])
    soll, ist = {"Texte/a.txt": "alt", "Texte/a (2).txt": "neu", "Bilder/b.png": "bild", "offen.txt": "offen"}, liegt()
    u.soll(ist == soll, T("kon.s.f.dateien_ordnen", ist=", ".join(sorted(ist))))
    d.tu(zurueck=True)
    ist = liegt()
    u.soll(ist == vorher and not (eigen / "Bilder").exists(), T("kon.s.f.dateien_zurueck", ist=", ".join(sorted(ist))))
    return T("kon.s.d.dateien", n=len(dateien.ORTE) - len(fehlt), von=len(dateien.ORTE), ms=ms(t)) + (" " + T("kon.s.d.dateien_wolke") if d._wolke(d.wurzel("desktop")) else "")


@pruefung("schreiben", frist=15)
def _schreiben(u: Pruefstand) -> str:
    """Schreibt eine Textdatei in einen eigenen Ordner in den Downloads, ersetzt sie nie über eine fremde, und räumt den Ordner wieder weg (dateien.schreibe). Geöffnet wird nichts."""
    from . import dateien
    d = dateien.Dateien(None, dateien.Platte(), dateien.Buch())
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    eigen, text = Path(d.wurzel("downloads")) / name, "Zürich\nGenève\n"
    u.danach(lambda: shutil.rmtree(eigen) if eigen.is_dir() else None)
    eigen.mkdir()
    (eigen / "Probe.txt").write_text("fremd", encoding="utf-8")
    t = time.perf_counter()
    d.tu(f"Downloads/{name}", schreiben={"name": "Probe", "text": text})
    dauer, ist = ms(t), sorted(p.name for p in eigen.iterdir())
    u.soll(ist == ["Probe (2).txt", "Probe.txt"] and (eigen / "Probe.txt").read_text(encoding="utf-8") == "fremd" and (eigen / "Probe (2).txt").read_bytes() == text.replace("\n", "\r\n").encode(), T("kon.s.f.schreiben", ist=", ".join(ist)))
    u.soll(d._meine(str(eigen / "Probe (2).txt")), T("kon.s.f.schreiben_kennt"))
    return T("kon.s.d.schreiben", ms=dauer)


@pruefung("papierkorb", frist=20)
def _papierkorb(u: Pruefstand) -> str:
    """Legt eine eigene Datei in den Papierkorb und holt sie wieder heraus (dateien.py, papierkorb.py). Der übrige Papierkorb bleibt, wie er ist."""
    from . import dateien
    d = dateien.Dateien(None, dateien.Platte(), dateien.Buch())
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    eigen, inhalt = Path(d.wurzel("downloads")) / name, f"Prüfung {name}"
    u.danach(lambda: shutil.rmtree(eigen) if eigen.is_dir() else None)
    eigen.mkdir()
    datei = eigen / "probe.txt"
    datei.write_text(inhalt, encoding="utf-8")
    u.danach(lambda: d.tu(zurueck=True) if d.buch.laeufe and d.buch.laeufe[-1].offen() else None)  # klappte etwas nicht, bleibt sie nicht im Papierkorb liegen
    t = time.perf_counter()
    d.tu(f"Downloads/{name}", weg=[{"gruppe": "Probe", "was": ["probe.txt"]}])
    hin = ms(t)
    u.soll(not datei.exists(), T("kon.s.f.papierkorb_hin", grund=d.schlusssatz()))
    ort = d.platte.im_korb(str(datei), d.buch.laeufe[-1].schritte[-1].nach)
    u.soll(bool(ort), T("kon.s.f.papierkorb_wo"))
    t = time.perf_counter()
    d.tu(zurueck=True)
    u.soll(datei.is_file() and datei.read_text(encoding="utf-8") == inhalt and not d.platte.gibt_es(ort), T("kon.s.f.papierkorb_zurueck", grund=d.schlusssatz()))
    return T("kon.s.d.papierkorb", hin=hin, zurueck=ms(t))


@pruefung("explorer", frist=15)
def _explorer(u: Pruefstand) -> str:
    """Arbeitet er in einem Ordner, geht der im Explorer auf (windows.explorer_zeigen): ein eigener, leerer, und danach ist beides wieder weg."""
    if sys.platform != "win32" or u.w.vollbild():
        raise Ausgelassen(T("kon.s.a.explorer"))
    from . import dateien
    eigen = Path(dateien.Platte().echt(dateien.Dateien().wurzel("downloads"))) / f"Morph Selbsttest {os.urandom(4).hex()}"
    u.danach(lambda: eigen.rmdir() if eigen.is_dir() else None)
    eigen.mkdir()
    vorn, t = u.w.user32.GetForegroundWindow(), time.perf_counter()
    hwnd = u.w.explorer_zeigen(str(eigen))
    dauer = ms(t)
    u.soll(hwnd, T("kon.s.f.explorer"))
    u.danach(lambda: (u.w.schliesse(hwnd), time.sleep(0.4), u.w.nach_vorn(vorn)))
    u.soll(u.w.user32.GetForegroundWindow() == hwnd, T("kon.s.f.explorer_hinten"))
    u.soll(u.w.explorer_zeigen(str(eigen), hwnd) == hwnd, T("kon.s.f.explorer_zwei"))
    return T("kon.s.d.explorer", ms=dauer)


@pruefung("wechsel", frist=12)
def _wechsel(u: Pruefstand) -> str:
    """Nach einer neuen Fassung startet er die neue App neben der alten (app.wechsle). Lässt Windows ein Programm so losgelöst starten, und merkt er, wann eines zu ist?"""
    from . import app
    t = time.perf_counter()
    try:
        p = app._starte_app([sys.executable, "-c", "import time; time.sleep(8)"])
    except OSError as e:
        raise GehtNicht(T("kon.s.f.wechsel_start", grund=type(e).__name__)) from None
    try:
        u.soll(app.lebt(p.pid), T("kon.s.f.wechsel_lebt"))
    finally:
        p.kill()
        p.wait(3)
    u.soll(not app.lebt(p.pid), T("kon.s.f.wechsel_lebt"))
    return T("kon.s.d.wechsel", ms=ms(t))


@pruefung("speicher")
def _speicher(u: Pruefstand) -> str:
    from .speicher import GUT, eigener_verbrauch, messe
    m, ich = messe(), eigener_verbrauch()
    if m.ram_frei is None:
        raise Ausgelassen(T("speicher.unbekannt"))
    text = T("kon.s.d.speicher", frei=f"{m.ram_frei:.1f}", ganz=f"{m.ram_ganz:.0f}", ich="?" if ich is None else f"{ich:.1f}")
    if m.vram_frei is not None:
        text += " " + T("speicher.vram", frei=f"{m.vram_frei:.1f}", ganz=f"{m.vram_ganz:.0f}")
    u.soll(m.ram == GUT, T("kon.s.f.speicher", text=text))
    return text


@pruefung("verbraucher")
def _verbraucher(u: Pruefstand) -> str:
    """Findet er heraus, wer wie viel Speicher braucht (speicher.verbraucher)? Danach bietet er an, etwas zu schliessen. In den Bericht kommen nur Zahlen, nie, was der Nutzer offen hat."""
    from .speicher import ICH, PROGRAMM, verbraucher
    t = time.perf_counter()
    liste = verbraucher()
    dauer, ich, andere = ms(t), sum(v.gb for v in liste if v.art == ICH), [v.gb for v in liste if v.art == PROGRAMM and v.gb > 0]
    u.soll(ich > 0.01, T("kon.s.f.verbraucher_ich"))
    u.soll(andere, T("kon.s.f.verbraucher_keine"))
    return T("kon.s.d.verbraucher", n=len(andere), gb=f"{max(andere):.1f}", ich=f"{ich:.1f}", ms=dauer)


@pruefung("schirmnamen")
def _schirmnamen(u: Pruefstand) -> str:
    """Heisst jeder Bildschirm anders, und findet er ihn unter seinem Namen wieder (ordnen.py)? Ob "links" wirklich links steht, sieht der Nutzer im Bericht."""
    from .ordnen import nach_namen, schirm_namen
    from .schirme import liste
    m = u.w.monitore()
    if len(m) < 2:
        raise Ausgelassen(T("kon.s.a.ein_schirm"))
    namen = schirm_namen(m)
    for i, name in enumerate(namen):  # "2. von links" sagt niemand, der heisst in den Einstellungen nach seiner Nummer
        u.soll(namen.count(name) == 1 and (" von " in name or nach_namen(m, name, tuple(m[i]["bereich"][:2])) == i), T("kon.s.f.schirmnamen", namen=liste(namen)))
    return T("kon.s.d.schirmnamen", namen=liste(namen))


@pruefung("claude", frist=35)
def _claude(u: Pruefstand) -> str:
    """Gefunden, Fassung, und auf dem Abo: Steht der nächste schon bereit? Er bekommt nichts zu tun, also kostet es nichts."""
    from .abo import finde_claude
    weg = u.d.weg
    if weg == "lokal":
        from .einrichten import ollama_stand
        modell = str(u.k["gehirn"].get("lokal_modell") or "qwen2.5vl:3b")
        stand = ollama_stand(modell)
        u.soll(not stand, T(f"kon.ein.ollama_{stand}", modell=modell))
        return T("kon.s.d.ollama", modell=modell)
    claude = finde_claude()
    if not claude:
        if weg != "abo":
            raise Ausgelassen(T("kon.s.a.claude"))
        raise GehtNicht(T("kon.s.f.claude"))
    r = subprocess.run([*claude, "--version"], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                       creationflags=0x08000000 if sys.platform == "win32" else 0)
    u.soll(r.returncode == 0, T("kon.s.f.claude_version", code=r.returncode))
    m = re.search(r"\d+(?:\.\d+)+", r.stdout)
    u.fakten["claude"] = fassung = m[0] if m else "?"
    hirn = u.d.wege.get("abo")
    if weg != "abo" or hirn is None:
        return T("kon.s.d.claude", fassung=fassung)
    if hirn.ohne_strom or not u.k["gehirn"].get("vorwaermen", True):
        return T("kon.s.d.claude_kalt", fassung=fassung)
    t = time.perf_counter()
    u.soll(hirn.vorwaermen(), T("kon.s.f.vorwaermen", fassung=fassung, grund="-"))
    dauer = ms(t)
    u.schlafe(3.0)  # eine Fassung, die eine Option nicht kennt, beendet sich gleich wieder
    if not hirn.vorgewaermt:
        warm = hirn._warm
        raise GehtNicht(T("kon.s.f.vorwaermen", fassung=fassung, grund=(warm.fehlertext(1.0).strip()[-200:] if warm is not None else "") or "-"))
    return T("kon.s.d.claude_warm", fassung=fassung, ms=dauer)


@pruefung("nachlesen", frist=40)
def _nachlesen(u: Pruefstand) -> str:
    """Nimmt dieses Claude Code die Optionen zum Nachlesen (nachlesen.py) an, und hat der Leser dann wirklich nur Suche und Seiten? Es fragt einen eigenen kleinen Dienst auf diesem PC statt Anthropic,
    kostet also nichts, und die Frage ist erfunden."""
    import json
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from . import abo, nachlesen
    if not konfigmodul.lernen_an(u.k, "nachlesen"):
        raise Ausgelassen(T("kon.s.a.aus"))
    if not (claude := abo.finde_claude()):
        raise Ausgelassen(T("kon.s.a.claude"))
    gesehen: list[dict] = []

    class Dienst(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):  # noqa: N802
            roh = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            try:
                gesehen.append(json.loads(roh))
            except ValueError:
                pass
            aus = b'{"type":"error","error":{"type":"invalid_request_error","message":"Selbsttest"}}'
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(aus)))
            self.end_headers()
            self.wfile.write(aus)
    dienst = HTTPServer(("127.0.0.1", 0), Dienst)
    threading.Thread(target=dienst.serve_forever, daemon=True).start()
    u.danach(dienst.server_close)
    u.danach(dienst.shutdown)
    ort = u.daten / "nachlesen"
    ort.mkdir(parents=True, exist_ok=True)
    anweisung = u.daten / "selbsttest-nachlesen.txt"
    u.danach(lambda: anweisung.unlink(missing_ok=True))
    anweisung.write_text("Selbsttest", encoding="utf-8")
    t = time.perf_counter()
    r = subprocess.run(nachlesen.befehl(claude, "claude-haiku-5-5", anweisung), input="Selbsttest", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, cwd=ort,
                       env=abo.umgebung() | {"ANTHROPIC_BASE_URL": f"http://127.0.0.1:{dienst.server_address[1]}", "ANTHROPIC_API_KEY": "selbsttest"}, creationflags=0x08000000 if sys.platform == "win32" else 0)
    hat = {str(w.get("name")) for d in gesehen for w in d.get("tools") or [] if isinstance(w, dict)}
    u.soll(gesehen, T("kon.s.f.nachlesen", grund=(r.stderr.strip() or r.stdout.strip())[-160:] or "-"))
    u.soll({"WebSearch", "WebFetch"} <= hat and not {n for n in hat if n not in ("WebSearch", "WebFetch") and "Placeholder" not in n}, T("kon.s.f.nachlesen_mehr", was=", ".join(sorted(hat)) or "-"))
    return T("kon.s.d.nachlesen", ms=ms(t))


def probe_pdf() -> bytes:
    """Eine Seite wie aus einem Paper: Lauftext, ein blaues Feld als Abbildung, die Beschriftung darunter, wieder Lauftext."""
    text = "The quick brown fox jumps over the lazy dog while the patient reader counts every line"
    zeilen = [f"BT /F 11 Tf 72 {y} Td ({text}) Tj ET" for y in (*range(720, 640, -14), *range(330, 200, -14))]
    inhalt = "\n".join([*zeilen, "0.1 0.4 0.7 rg 150 400 300 180 re f 0 g", "BT /F 10 Tf 150 370 Td (Figure 1: A blue field for the self-test.) Tj ET"]).encode()
    teile = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F 5 0 R>>>>/Contents 4 0 R>>",
             b"<</Length %d>>stream\n%s\nendstream" % (len(inhalt), inhalt), b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    aus, wo = b"%PDF-1.4\n", []
    for nr, t in enumerate(teile, 1):
        wo.append(len(aus))
        aus += b"%d 0 obj\n%s\nendobj\n" % (nr, t)
    ab = len(aus)
    return aus + b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % x for x in wo) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % ab


@pruefung("papier", frist=30)
def _papier(u: Pruefstand) -> str:
    """Liest Qt den Text eines PDFs mit der Lage der Zeilen, und schneidet er die Abbildung richtig aus (papier.py)? An einem eigenen kleinen PDF."""
    from . import papier
    if not konfigmodul.lernen_an(u.k, "papier"):
        raise Ausgelassen(T("kon.s.a.aus"))
    pdf = u.daten / "selbsttest-paper.pdf"
    u.danach(lambda: pdf.unlink(missing_ok=True))
    pdf.write_bytes(probe_pdf())
    t = time.perf_counter()
    leser = papier.Leser(pdf)
    u.danach(leser.ende)
    u.soll(leser.warte(lambda: leser.texte is not None, 20.0, u.halt), T("kon.s.f.papier", grund=leser.grund or f"{leser.proc.poll()}"))
    u.soll("Figure 1" in "".join(leser.texte), T("kon.s.f.papier_text"))
    text_ms = ms(t)
    leser.warte(lambda: bool(leser.bilder), 15.0, u.halt)
    b = leser.bilder.get(("Abbildung", "1")) or {}
    u.soll(b.get("daten"), T("kon.s.f.papier_bild", grund=str(b.get("grund") or "-")))
    v = b["b"] / max(b["h"], 1)  # das Feld ist 300 mal 180, dazu ein schmaler Rand
    u.soll(not b.get("ganze_seite") and 1.4 < v < 1.8, T("kon.s.f.papier_schnitt", v=f"{v:.2f}"))
    return T("kon.s.d.papier", ms=text_ms, bild=ms(t))


@pruefung("app", frist=32)
def _app(u: Pruefstand) -> str:
    """Geht das Fenster der App auf (appfenster.py), kommt es nach vorn, und liegt es auf einem Bildschirm? Ist es zu, zeigt sie es dafür kurz, und sie fragt die Seite etwas."""
    if not leitung.app_da():
        raise Ausgelassen(T("kon.s.a.app"))
    a = u.d.fuer_app.probe(28.0)
    u.soll(a, T("kon.s.f.app_still"))
    u.soll(a.get("ok") is True, T("kon.s.f.app", grund=str(a.get("grund") or "-")))
    u.soll(a.get("liegt") is not False, T("kon.s.f.app_weg"))
    u.soll(a.get("vorn") is not False, T("kon.s.f.app_hinten"))
    return T("kon.s.d.app_da" if a.get("schon_da") else "kon.s.d.app", ms=int(a.get("ms") or 0))


@pruefung("mikrofon", frist=12)
def _mikrofon(u: Pruefstand) -> str:
    import numpy as np
    from . import mikrofon
    stand = mikrofon.da()
    u.soll(stand is None or stand[0], T("kon.s.f.mikro_keines"))
    standard = geraet((stand or ((), ""))[1] or "?")
    bloecke, rate, name = u.hoere(1.2)
    name = geraet(name)
    u.fakten["mikrofon"], u.fakten["mikrofon_standard"] = name, standard
    u.soll(bloecke, T("kon.s.f.mikro_leer", name=name))
    ton = np.concatenate(bloecke)
    u.soll(float(np.abs(ton).max()) > 0, T("kon.s.f.mikro_null", name=name))
    return T("kon.s.d.mikrofon", name=name, standard=standard, laut=f"{float(np.sqrt((ton ** 2).mean())):.4f}", s=f"{len(ton) / rate:.1f}")


@pruefung("erkennung", frist=60)
def _erkennung(u: Pruefstand) -> str:
    from . import ohr
    from .weiche import norm
    modell, cpu, ton, woerter = u.hoerprobe()
    u.halt()
    t = time.perf_counter()
    text = ohr.verschriftlichen(modell, ton, sprache(), woerter)
    s, gleich = time.perf_counter() - t, difflib.SequenceMatcher(None, norm(T("kon.s.satz")), norm(text)).ratio()
    werte = {"s": f"{s:.2f}", "ton": f"{len(ton) / ohr.RATE:.1f}", "prozent": round(gleich * 100), "wo": T("kon.s.prozessor" if cpu else "kon.s.karte")}
    u.fakten["erkennung"] = werte["wo"]
    u.soll(gleich >= 0.7, T("kon.s.f.erkennung", **werte))
    return T("kon.s.d.erkennung", **werte)


@pruefung("zweisprachig", frist=60)
def _zweisprachig(u: Pruefstand) -> str:
    """Die Frage "Deutsch oder Englisch?" mitten im Erkennen (hoersprache.py). Geht sie nicht, schaltet sie sich still ab, und niemand merkte es."""
    import copy
    import numpy as np
    from .hoersprache import AB_S, Hoersprache
    from .ohr import RATE
    modell, cpu, ton, woerter = u.hoerprobe()
    if cpu or not u.k["ohr"].get("zweisprachig", True):
        raise Ausgelassen(T("kon.s.a.zweisprachig"))
    ton = np.concatenate([ton, np.zeros(max(round(AB_S * RATE) - len(ton), 0), np.float32)])  # kürzere Sätze fragt sie nie
    gruende: list[str] = []
    h = Hoersprache(lambda art, **werte: gruende.append(str(werte.get("grund"))) if art == "hoersprache_aus" else None)
    u.halt()
    h.verschriftlichen(copy.copy(modell), ton, sprache(), woerter)  # eine Kopie, denn sie tauscht darin etwas aus, und das Ohr hört derweil mit dem Modell weiter
    u.soll(h.an and h.zuletzt, T("kon.s.f.zweisprachig", grund=gruende[0] if gruende else "-"))
    u.soll(h.zuletzt["wahl"] == sprache(), T("kon.s.f.zweisprachig_falsch", de=round(h.zuletzt["de"] * 100), en=round(h.zuletzt["en"] * 100)))
    return T("kon.s.d.zweisprachig", prozent=round(h.zuletzt[sprache()] * 100), ms=round(h.zuletzt["s"] * 1000))


@pruefung("bild", frist=20)
def _bild(u: Pruefstand) -> str:
    from .augen import schwarze_flaechen
    a, aus, gross = u.augen, [], [tuple(m["bereich"]) for m in u.w.monitore()]
    for nr in range(a.anzahl()):
        t = time.perf_counter()
        feld, abb = u.foto(nr)
        dauer = ms(t)
        soll, ist = (abb.bild_breite, abb.bild_hoehe), (feld.shape[1], feld.shape[0])
        u.soll(ist == soll, T("kon.s.f.bild_gross", nr=nr + 1, soll="x".join(map(str, soll)), ist="x".join(map(str, ist))))
        u.soll((abb.links, abb.oben, abb.links + abb.breite, abb.oben + abb.hoehe) in gross, T("kon.s.f.bild_schirm", nr=nr + 1, b=abb.breite, h=abb.hoehe))
        if schwarz(feld) and not schwarze_flaechen(a.hole_fenster(), abb, u.k.regeln):  # ein grosses gesperrtes Fenster ist zu Recht schwarz
            raise GehtNicht(T("kon.s.f.bild_schwarz", nr=nr + 1))
        aus.append(T("kon.s.d.bild", nr=nr + 1, b=soll[0], h=soll[1], ms=dauer))
        u.halt()
    return ", ".join(aus)


def schwarz(feld) -> bool:
    return int(feld.max()) < 12


@pruefung("sperre", frist=25)
def _sperre(u: Pruefstand) -> str:
    """Dasselbe Fenster, einmal mit gewöhnlichem Titel und einmal mit einem gesperrten."""
    from .pfoertner import gesperrt
    f, wort = u.fenster, u.k.regeln.gesperrte_titel[0]
    kasten = u.heller_grund()
    u.soll(int(u.im_foto(kasten).max()) > 90, T("kon.s.f.sperre_unsichtbar"))
    titel = f"{wort} Selbsttest"
    u.danach(lambda: f.titel(TITEL))
    f.titel(titel)
    u.soll(u.warte(lambda: u.w.titel_von(f.hwnd) == titel, 2.0), T("kon.s.f.sperre_titel"))
    u.soll(gesperrt("", titel, u.k.regeln), T("kon.s.f.sperre_liste"))
    t = time.perf_counter()
    u.soll(int(u.im_foto(kasten).max()) < 40, T("kon.s.f.sperre"))
    return T("kon.s.d.sperre", ms=ms(t))


def kreis(u: Pruefstand) -> tuple[int, int, int, int]:
    """Ein Kreis auf dem leeren Grund, von der eigenen Bühne, wenn es geht in der Mitte. Gibt den Kasten um ihn."""
    l, o, r, un = u.heller_grund()
    b, h = min(r - l, 420) // 2, min(un - o, 260) // 2
    mx, my = (l + r) // 2, (o + un) // 2
    u.buehne.sende({"art": "zeichne", "formen": [{"form": "kreis", "x": mx - b + 20, "y": my - h + 20, "x2": mx + b - 20, "y2": my + h - 20}], "dauer_ms": 60000,
                    "bleibt": True, "sofort": True})
    u.danach(lambda: u.buehne.sende({"art": "wischen"}))
    u.schlafe(0.6)
    return mx - b, my - h, mx + b, my + h


@pruefung("buehne", frist=30)
def _buehne(u: Pruefstand) -> str:
    """Startet sie, und fehlt sie auf Fotos und in fremden Aufnahmen? (Dass sie wirklich etwas zeichnet, sieht man bei "video".)"""
    kasten = kreis(u)
    u.soll(u.zu_sehen(kasten) < WENIG, T("kon.s.f.buehne_in_aufnahme"))
    u.soll(anders(u.im_foto(kasten), u.grund[::-1]) < WENIG, T("kon.s.f.buehne_im_foto"))
    # seine eigene Bühne stünde sonst in der Liste, aus der Claude Fenster wählt (die des Tests kennt das Hauptprogramm nicht, sie zählt nur, wenn sie ihre Nummer nicht meldet)
    fremd = [f for f in u.haende.fenster() if f.titel == "Morph Bühne" and u.uia._pid(f.hwnd) not in u.buehne.pid]
    u.soll(not fremd, T("kon.s.f.buehne_fremd"))
    return T("kon.s.d.buehne", s=f"{u._teile['buehne_s']:.1f}")


@pruefung("video", frist=25)
def _video(u: Pruefstand) -> str:
    """Videomodus: sofort in fremden Aufnahmen zu sehen, auf dem Bild für Claude nie, und danach wieder weg."""
    kasten = kreis(u)
    t = time.perf_counter()
    u.im_video()
    u.soll(u.warte(lambda: u.zu_sehen(kasten) > VIEL, 3.0, 0.02), T("kon.s.f.video_leer"))
    an = ms(t)
    u.soll(anders(u.im_foto(kasten), u.grund[::-1]) < WENIG, T("kon.s.f.video_im_foto"))
    u.soll(u.vorhang.an, T("kon.s.f.video_foto_aus"))
    u.soll(u.vorhang.rand, T("kon.s.f.video_rand"))
    u.soll(u.warte(lambda: u.zu_sehen(kasten) > VIEL, 1.0, 0.02), T("kon.s.f.video_danach"))
    t = time.perf_counter()
    u.soll(u.vorhang.schalten(False) and u.zu_sehen(kasten) < WENIG, T("kon.s.f.video_aus"))
    return T("kon.s.d.video", an=an, aus=ms(t))


class Mitschnitt:
    """Nimmt ein Stück Bildschirm ständig auf, wie OBS oder Discord es täten, und zählt, wie oft die Zeichnung darin fehlte."""

    def __init__(self, kasten, grund):
        self.kasten, self.grund, self.blicke, self.leer, self._ende = kasten, grund, 0, 0, threading.Event()
        self._faden = threading.Thread(target=self._lauf, daemon=True)

    def _lauf(self) -> None:
        import mss
        import numpy as np
        l, o, r, u = self.kasten
        with mss.mss() as s:
            while not self._ende.is_set():
                b = s.grab({"left": l, "top": o, "width": r - l, "height": u - o})
                da = anders(np.frombuffer(b.bgra, np.uint8).reshape(b.size[1], b.size[0], 4)[:, :, :3], self.grund) > VIEL
                self.blicke, self.leer = self.blicke + 1, self.leer + (not da)
                time.sleep(0.002)

    def __enter__(self):
        self._faden.start()
        return self

    def __exit__(self, *a):
        self._ende.set()
        self._faden.join(1.0)


@pruefung("ohneblinzeln", frist=30)
def _ohneblinzeln(u: Pruefstand) -> str:
    """Der Videomodus ohne Blinzeln (darunter.py), nur Windows zeigt das: Bleibt die Zeichnung in einer fremden Aufnahme stehen, während er Bilder für Claude macht? Fehlt sie auf diesen Bildern trotzdem? Und
    zeigen sie, was wirklich darunter liegt, also dasselbe wie das Bild mit Ausblenden?"""
    from . import darunter as modul
    if (d := modul.fuer_windows(u.buehne)) is None:
        raise Ausgelassen(T("kon.s.a.ohneblinzeln"))
    kasten = kreis(u)
    u.im_video()
    u.soll(u.warte(lambda: u.zu_sehen(kasten) > VIEL, 3.0, 0.02), T("kon.s.f.video_leer"))
    u.vorhang.darunter = d
    u.danach(lambda: setattr(u.vorhang, "darunter", None))
    zeiten = []
    with Mitschnitt(kasten, u.grund) as film:
        u.schlafe(0.2)
        for _ in range(3):
            t = time.perf_counter()
            feld, a = u.foto()
            zeiten.append(ms(t))
    z = d.zuletzt
    (l, o), (r, un) = a.zum_bild(*kasten[:2]), a.zum_bild(*kasten[2:])
    stueck = feld[max(o, 0):un, max(l, 0):r]
    u.soll(z is not None and film.blicke >= 5, T("kon.s.f.ohneblinzeln_nichts"))
    u.soll(not film.leer, T("kon.s.f.ohneblinzeln_blinzelt", n=film.leer, von=film.blicke, warum=", ".join(sorted(set(z.warum))) or "?"))  # auch, wenn er auf den alten Weg auswich
    u.soll(z.anteil_grau == 0, T("kon.s.f.ohneblinzeln_grau", warum=", ".join(sorted(set(z.warum)))))
    u.soll(anders(stueck, u.grund[::-1]) < WENIG, T("kon.s.f.ohneblinzeln_im_foto"))
    u.vorhang.darunter = None
    t = time.perf_counter()
    alt, _ = u.foto()
    alt_ms = ms(t)
    (l, o), (r, un) = a.zum_bild(*u.rahmen()[:2]), a.zum_bild(*u.rahmen()[2:])  # nur im eigenen Fenster: Darum herum bewegt sich vielleicht etwas
    weg = anders(feld[max(o, 0):un, max(l, 0):r].astype(int), alt[max(o, 0):un, max(l, 0):r].astype(int))
    u.soll(weg < 5 * WENIG, T("kon.s.f.ohneblinzeln_anders", n=weg))
    andere = [f for f in u.haende.fenster() if not f.klein and f.hwnd != u.fenster.hwnd and u.frei_von_gesperrten((f.links, f.oben, f.rechts, f.unten), [])][:8]
    geben = sum(d.bilder(f) is not None for f in andere)  # nur wie viele: Was der Nutzer offen hat, steht nie im Bericht
    return T("kon.s.d.ohneblinzeln", ms=max(zeiten), alt=alt_ms, blicke=film.blicke, n=geben, von=len(andere))


@pruefung("zuschauen", frist=20)
def _zuschauen(u: Pruefstand) -> str:
    """Was das Zuschauen von Windows braucht (zuschauen.Welt): Text und Bild eines Fensters, auch wenn es nicht vorn ist, ob etwas es verdeckt und welcher Tab offen ist, wer Ton macht, und einen Download
    in den Downloads, der fertig wird."""
    from .zuschauen import Datei, Welt
    w = Welt(u.d)
    f = next((f for f in w.fenster() if f.hwnd == u.fenster.hwnd), None)
    u.soll(f is not None and w.gibt_es(f.hwnd) and not w.gibt_es(1), T("kon.s.f.zuschauen_fenster"))
    t = time.perf_counter()
    gelesen = w.lies(f.hwnd)
    lesen = ms(t)
    u.soll(gelesen is not None and any(KNOPF in x for x in gelesen.texte), T("kon.s.f.zuschauen_text"))
    t = time.perf_counter()
    feld = w.bild(f, None)
    bild = ms(t)
    u.soll(feld is not None and anders(feld, GRUND) < feld.shape[0] * feld.shape[1] * 0.6, T("kon.s.f.zuschauen_bild"))
    u.soll(w.sicht(f.hwnd) == "", T("kon.s.f.zuschauen_sicht", was=w.sicht(f.hwnd)))  # das Testfenster liegt obenauf
    browser = [x for x in w.fenster() if x.prozess.lower() in u.k.regeln.browser and not x.klein][:4]
    tabs = sum(bool((g := w.lies(x.hwnd)) is not None and g.tab) for x in browser)  # nur wie viele: Was der Nutzer offen hat, steht nie im Bericht
    try:
        ton = w.toent("gibt es nicht.exe")
    finally:
        w.zu()  # in diesem Faden: Die Zeiger auf die Tonausgabe gelten nur hier
    ordner = Path(w.ordner("", ""))
    u.soll(ordner.is_dir(), T("kon.s.f.zuschauen_ordner"))
    name = f"Morph Selbsttest {os.getpid()}.txt"
    halb, ganz = ordner / (name + ".crdownload"), ordner / name  # wie Chrome und Edge es tun: unter einem anderen Namen laden, zuletzt umbenennen
    u.danach(lambda: [x.unlink(missing_ok=True) for x in (halb, ganz)])
    halb.write_text("Test", encoding="utf-8")
    z = Datei(w, str(ordner), name)
    u.soll(not z.sieh(w, 1.0) and not z.sieh(w, 2.0), T("kon.s.f.zuschauen_frueh"))
    halb.rename(ganz)
    z.sieh(w, 3.0)
    u.soll(z.sieh(w, 4.0) == "ja", T("kon.s.f.zuschauen_datei"))
    return T("kon.s.d.zuschauen", lesen=lesen, bild=bild, tabs=tabs, von=len(browser), ton=T("kon.s.ja" if ton is not None else "kon.s.nein"))


@pruefung("addon", frist=30)
def _addon(u: Pruefstand) -> str:
    """Add-ons (addons.py): Startet der eigene Prozess, liegt sein Fenster auf dem Bildschirm, ist es auf keinem Bild, gehen Klicks hindurch, und ist es nach "Stopp" sofort weg?"""
    a = getattr(u.d, "addons", None)
    if a is None or (fokus := a.finde("fokus")) is None:
        raise Ausgelassen(T("kon.s.a.addon"))
    w, t, kasten = u.w, time.perf_counter(), u.heller_grund()  # nur der leere Grund des Testfensters: Das Fenster der App ist auf jedem Bild schwarz und geht beim Ansehen in die Taskleiste, das ganze Bild würde heller
    l, o, breite, hoehe = u.d.augen.schirm(u.schirm_nr)
    u.danach(lambda: a.halt("selbsttest"))
    u.soll(anders(u.im_foto(kasten), u.grund[::-1]) < WENIG, T("kon.s.f.addon_grund"))
    a.ansehen(fokus, auf=[l, o, breite, hoehe])  # hier, nicht dort, wo die Figur eben sitzt: Sonst sähe er auf dem falschen Bildschirm nach
    lauf = a.laeufe["fokus"]
    u.warte(lambda: lauf.zustand != "startet", 24.0)
    u.soll(lauf.zustand == "laeuft", T("kon.s.f.addon_start", grund=lauf.grund or T("kon.s.f.addon_leer")))
    s = time.perf_counter() - t
    seine = [f for f in w.alle_fenster() if f.titel == "Dirigent Add-on" and u.uia._pid(f.hwnd) in lauf.nummern]
    u.soll(seine and seine[0].rechts - seine[0].links > 600, T("kon.s.f.addon_leer"))
    u.schlafe(1.5)  # jetzt ist es dunkel, ausser auf Claudes Bild
    u.soll(anders(u.im_foto(kasten), u.grund[::-1]) < WENIG, T("kon.s.f.addon_foto"))
    f = seine[0]
    u.soll(w.wurzel(w.user32.WindowFromPoint(w.POINT((f.links + f.rechts) // 2, (f.oben + f.unten) // 2))) != f.hwnd, T("kon.s.f.addon_klick"))
    t = time.perf_counter()
    a.halt("selbsttest")
    u.soll(u.warte(lambda: not w.user32.IsWindowVisible(f.hwnd), 1.5, 0.01), T("kon.s.f.addon_bleibt"))
    return T("kon.s.d.addon", s=f"{s:.1f}", ms=ms(t))


@pruefung("tafel", frist=35)
def _tafel(u: Pruefstand) -> str:
    w = u.werkzeuge
    w.neues_bild(u.schirm_nr)
    (l, o, _, _), davor = u.rahmen(), u.roh(u.rahmen())
    u.im_video()
    u.danach(w.wische_alles)
    t = time.perf_counter()
    w._w_zeichne([{"form": "tafel", "text": "Selbsttest"}, {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]}])
    kasten = u.kasten_der_tafel()
    davor = davor[kasten[1] - o:kasten[3] - o, kasten[0] - l:kasten[2] - l]

    def neu() -> int:
        """So viele Pixel sind anders als vor dem Zeichnen: Unter der Tafel kann auch das Ziel des Testfensters liegen."""
        return anders(u.roh(kasten), davor)
    u.soll(u.warte(lambda: neu() > VIEL, ZEICHNEN_S, 0.05), T("kon.s.f.tafel", s=f"{ZEICHNEN_S:.0f}"))
    da = ms(t)
    u.schlafe(1.5)  # er schreibt noch
    t, gross = time.perf_counter(), (kasten[2] - kasten[0]) * (kasten[3] - kasten[1])
    w.wische_alles()
    u.soll(u.warte(lambda: neu() < gross * 0.12, ZEICHNEN_S, 0.03), T("kon.s.f.wischen", s=f"{ZEICHNEN_S:.0f}"))
    weg = ms(t)
    u.soll(u.warte(lambda: neu() < 5 * WENIG, ZEICHNEN_S, 0.05), T("kon.s.f.wischen", s=f"{ZEICHNEN_S:.0f}"))  # bis auch die Figur nach Hause geflogen ist
    return T("kon.s.d.tafel", da=da, weg=weg)


@pruefung("platz", frist=30)
def _platz(u: Pruefstand) -> str:
    """Zieht man an der Ecke, ordnet sich der Inhalt nach dem Platz (einteilung.py): Kommen die Pläne auf der Bühne an, und wie flüssig geht es mit dieser Grafikkarte?"""
    w = u.werkzeuge
    w.neues_bild(u.schirm_nr)
    u.danach(w.wische_alles)
    w._w_zeichne([{"form": "tafel", "text": "Selbsttest"}, {"form": "netz", "knoten": [{"id": "a", "text": "Meer"}, {"id": "b", "text": "Wolken"}, {"id": "c", "text": "Regen"}], "kanten": [{"von": "a", "nach": "b", "text": "verdunstet"}, {"von": "b", "nach": "c"}]},
                  {"form": "liste", "art": "punkte", "eintraege": ["Äpfel aus dem Garten und vom Markt", "Öl", "Übung macht den Meister"]}, {"form": "graph", "kurven": [{"ausdruck": "x^2", "von": 0, "bis": 4}]}])
    u.schlafe(2.5)  # er schreibt noch
    w.tafel_einteilung(next(f["nr"] for f in w._stehen_da() if f["form"] == "tafel"))
    u.buehne.sende({"art": "ziehprobe", "ms": 2600})
    m = (u.buehne.frage({"art": "messen", "ms": 2200}, 10.0) or {}).get("messung") or {}
    bilder = float(m.get("bilder") or 0) * 1000 / max(float(m.get("ms") or 0), 1)
    u.soll(m, T("kon.s.f.modell_messen", grund="-"))
    u.soll(bilder >= BILDER_JE_S, T("kon.s.f.platz_langsam", bilder=f"{bilder:.0f}", laengstes=m.get("laengstes_ms", "?")))
    return T("kon.s.d.platz", bilder=f"{bilder:.0f}", laengstes=m.get("laengstes_ms", "?"))


def gute_kopie(u: Pruefstand, jpeg: bytes, schwarz_da: bool) -> None:
    """Die Tafel auf deckendem Grund, und es steht etwas darauf. Liegt darunter ein gesperrtes Fenster, ist sie dort zu Recht schwarz."""
    import numpy as np
    feld = u.pixel(jpeg)
    if schwarz_da and u.gesperrte():
        schwarz_da, schwarz = False, feld.max(axis=2) < 6
        if schwarz.mean() > 0.4:
            raise Ausgelassen(T("kon.s.a.verdeckt"))
        feld = np.where(schwarz[:, :, None], np.median(feld[~schwarz], axis=0), feld)
    grund = np.median(feld, axis=(0, 1))
    deckt = grund.min() > 200 if konfigmodul.aussehen(u.k) == "hell" else grund.max() < 90
    u.soll(deckt and not schwarz_da, T("kon.s.f.kopie_grund", farbe=",".join(str(int(v)) for v in grund)))
    u.soll(anders(feld, grund) > VIEL, T("kon.s.f.kopie_leer"))


@pruefung("zeigen", frist=30)
def _zeigen(u: Pruefstand) -> str:
    """Eine Stelle zeigen (zeigen.py): Entsteht das vergrösserte Bild wirklich, liegt es neben der Stelle statt darauf, und geht es wieder, während die Marke noch steht?"""
    import numpy as np
    from .zeigen import Fund, lupe
    dpr = u.fenster.stand()["dpr"]
    (x, y), r = u.mitte("ziel"), round(10 * dpr)
    if not u.frei_von_gesperrten((x - r, y - r, x + r, y + r)):
        raise Ausgelassen(T("kon.s.a.verdeckt"))
    _, a = u.foto()
    t = time.perf_counter()
    bild = u.augen.vergroessert(a, (x - r, y - r, x + r, y + r), 2.5)  # das bunte Ziel, dort weiss er, welche Farbe es haben muss
    dauer = ms(t)
    feld = u.pixel(base64.b64decode(bild.partition(",")[2]))
    ist = "x".join(str(v) for v in feld.shape[1::-1])
    u.soll(max(abs(v - 5 * r) for v in feld.shape[:2]) <= 1, T("kon.s.f.zeigen_gross", soll=f"{5 * r}x{5 * r}", ist=ist))
    u.soll(int(np.abs(np.median(feld, axis=(0, 1)) - np.array(ZIEL)).max()) < 60, T("kon.s.f.zeigen_bild"))
    l, o, re, un = u.heller_grund()
    mitte, oben = (l + re) // 2, o + round(16 * dpr)
    stelle = mitte - round(50 * dpr), oben, mitte + round(50 * dpr), oben + round(11 * dpr)
    q = lupe(Fund(stelle, 11 * dpr, (l, o, re, un), skala=dpr), (l, o, re - l, un - o))
    if q is None:
        raise Ausgelassen(T("kon.s.a.zeigen_platz"))
    u.im_video()
    m = u.werkzeuge.marken
    u.danach(m.weg)
    ids = m.setze([{"form": "unterstrich", "x": stelle[0], "y": stelle[3], "x2": stelle[2], "y2": stelle[3],
                    "lupe": {"bild": bild, **dict(zip(("x", "y", "x2", "y2"), q.ausschnitt)), "mal": q.mal, "ort": list(q.ort), "striche": []}, "hin": list(stelle)}], 60)
    m.zeigt(ids)
    gross, strich = (q.ort[2] - q.ort[0]) * (q.ort[3] - q.ort[1]), (stelle[0], stelle[3], stelle[2], stelle[3] + round(9 * dpr))
    u.soll(u.warte(lambda: u.zu_sehen(q.ort) > gross * 0.6, 5.0, 0.05), T("kon.s.f.zeigen_leer"))
    u.soll(u.zu_sehen((stelle[0], stelle[1], stelle[2], stelle[3] - 2)) < WENIG, T("kon.s.f.zeigen_verdeckt"))
    m.lass(ids, 0.0, 30.0)
    u.soll(u.warte(lambda: u.zu_sehen(q.ort) < WENIG, 4.0, 0.05), T("kon.s.f.zeigen_bleibt"))
    u.soll(u.zu_sehen(strich) >= WENIG, T("kon.s.f.zeigen_marke"))
    return T("kon.s.d.zeigen", ms=dauer)


@pruefung("stelle", frist=20, hand=True)
def _stelle(u: Pruefstand) -> str:
    """Findet Windows eine Stelle im Text, und sagt es, wo sie steht (uia_zeigen.py)? Gerollt wird hier nicht: Das Testfeld hat keinen Rollbalken, den Windows kennt."""
    from .uia_zeigen import Ansicht
    from .zeigen import Faden
    text = "Das Abo Standard. Der Preis beträgt 48 Franken im Monat."
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    u.hand.tippe(text, u.sicher)
    steht(u, text)
    s = u.fenster.stand()
    x, y, b, h = s["feld"]
    (l, o), (r, un) = u.auf_schirm(x, y, s), u.auf_schirm(x + b, y + h, s)
    u.sicher()
    faden, halter, t = Faden(), [], time.perf_counter()
    try:
        halter.append(faden.rufe(Ansicht, 5.0, u.halt))
        fund = faden.rufe(lambda: halter[0].zeige("48 Franken im Monat"), 8.0, u.halt)
        grund = halter[0].grund
    except (OSError, ImportError, AttributeError) as e:
        fund, grund = None, type(e).__name__
    finally:
        faden.zu(halter.clear)  # was Windows hergab, vergeht in seinem Faden
    if fund is None:
        raise Ausgelassen(T("kon.s.a.stelle", grund=grund))
    k = fund.kasten
    u.soll(l - 4 <= k[0] < k[2] <= r + 4 and o - 4 <= k[1] < k[3] <= un + 4, T("kon.s.f.stelle", x=k[0] - l, y=k[1] - o))
    return T("kon.s.d.stelle", ms=ms(t), h=round(fund.zeile / fund.skala), skala=round(fund.skala * 100))


@pruefung("kopie", frist=35)
def _kopie(u: Pruefstand) -> str:
    """"Kopier die Tafel" (videomodus.mit_buehne): Für genau ein Foto ist die Bühne zu sehen, auf deckendem Grund, und danach wieder nirgends."""
    w = u.werkzeuge
    w.neues_bild(u.schirm_nr)
    (l, o, _, _), davor = u.rahmen(), u.roh(u.rahmen())
    u.danach(w.wische_alles)
    w._w_zeichne([{"form": "tafel", "text": "Selbsttest"}, {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]}])
    kasten = u.kasten_der_tafel()
    t = time.perf_counter()
    jpeg, (b, h), schwarz_da = w._mit_buehne(w._welche("tafel"), None, True)
    dauer = ms(t)
    gute_kopie(u, jpeg, schwarz_da)
    davor = davor[kasten[1] - o:kasten[3] - o, kasten[0] - l:kasten[2] - l]
    u.soll(not u.vorhang.unsicher and anders(u.roh(kasten), davor) < 5 * WENIG, T("kon.s.f.kopie_bleibt"))
    return T("kon.s.d.kopie", b=b, h=h, ms=dauer)


@pruefung("schirme", frist=35)
def _schirme_zwei(u: Pruefstand) -> str:
    """"Tafel auf den anderen Bildschirm" (schirme.py): Sie steht nie auf beiden zugleich, am alten Ort bleibt nichts, und kopieren lässt sie sich auf beiden."""
    if len(u.w.monitore()) < 2:
        raise Ausgelassen(T("kon.s.a.ein_schirm"))
    w = u.werkzeuge
    w.neues_bild(u.schirm_nr)
    flaechen = u.ueber_alles()
    ecken = [tuple(m["bereich"][:2]) for m in u.w.monitore()]
    davor = [u.roh(f)[::3, ::3].copy() for f in flaechen]  # jedes dritte Pixel genügt, dafür sieht er öfter hin

    def heim():
        w.wische_alles()
        w.tafel_abbild, w._gewuenscht, w._umzug = None, False, None
        w.buehne_auf(w._abbild)
    u.danach(heim)
    w.buehne_auf(w._abbild)
    u.video_an()

    def zeigt(nr: int) -> int:
        return anders(u.roh(flaechen[nr])[::3, ::3], davor[nr]) * 9

    def kopiere():
        (text, bild), _ = w._w_ausschnitt("tafel", "ansehen")
        gute_kopie(u, base64.b64decode(bild["source"]["data"]), "schwarz" in text["text"])
    w._w_zeichne([{"form": "tafel", "text": "Selbsttest"}, {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]}])
    alt = ecken.index(w._liegt[:2])
    u.soll(u.warte(lambda: zeigt(alt) > VIEL, ZEICHNEN_S, 0.05), T("kon.s.f.tafel", s=f"{ZEICHNEN_S:.0f}"))
    kopiere()
    t = time.perf_counter()
    u.soll(w.tafel_auf_schirm("anderen") == "tafel.umgezogen", T("kon.s.f.schirme_nicht"))
    neu, stand = ecken.index(w._liegt[:2]), [0, 0]

    def umgezogen() -> bool:
        stand[0] = zeigt(neu)  # zuerst der neue Ort: Steht sie danach auch noch am alten, ist sie wirklich doppelt
        stand[1] = zeigt(alt)
        u.soll(not (stand[0] > VIEL and stand[1] > VIEL), T("kon.s.f.schirme_beide", ms=ms(t)))
        return stand[0] > VIEL and stand[1] < 5 * WENIG
    u.soll(u.warte(umgezogen, ZEICHNEN_S, 0.01), T("kon.s.f.schirme_rest" if stand[0] > VIEL else "kon.s.f.schirme_nicht"))
    dauer = ms(t)
    kopiere()
    u.soll(u.warte(umgezogen, 1.0, 0.01), T("kon.s.f.schirme_rest" if stand[0] > VIEL else "kon.s.f.schirme_nicht"))
    return T("kon.s.d.schirme", ms=dauer)


def _modell_messen(u: Pruefstand) -> tuple[dict, str]:
    """Zeichnet das Modell, dreht es und misst. (Messung, warum nicht)."""
    from .buehne import krank
    w = u.werkzeuge
    w.neues_bild(u.schirm_nr)
    w._w_zeichne([MODELL])
    u.schlafe(2.5)  # es baut sich auf
    w.modell_aendern("drehe")
    antwort = u.buehne.frage({"art": "messen", "ms": 2500}, 12.0) or {}
    if antwort.get("ok") and antwort.get("messung"):
        w.wische_alles()
        return antwort["messung"], ""
    if not u.buehne.lebt():
        u.warte(lambda: u.buehne.grund, 3.0)
        return {}, u.buehne.grund or T("kon.s.f.buehne_tot")
    return {}, str(antwort.get("grund") or krank(u.buehne.frage({"art": "puls"}, 3.0), 0.0) or "-")[:120]


FASSUNG = {"": ("kon.s.dreid.voll", ""), "schlicht": ("kon.s.dreid.schlicht", "kon.s.f.modell_schlicht"), "aus": ("kon.s.dreid.aus", "kon.s.f.modell_aus")}  # wie sie heisst, und was er sagt, wenn erst sie ging


@pruefung("modell", frist=100)
def _modell(u: Pruefstand) -> str:
    """Ein Modell mit fünf Teilen dreht sich: Welche Grafikkarte zeichnet es, und wie flüssig? Bringt es die Bühne um, versucht er es Fassung um Fassung einfacher (buehne.DREID),
    und immer von vorn: Zeichnete die Bühne des Nutzers nach einem Absturz einfacher und geht es wieder ganz, dann tut sie es ab jetzt auch."""
    from .buehne import DREID
    seine, gruende = getattr(u.d.buehne, "dreid", None), []
    for dreid in DREID:
        if gruende or seine and dreid != seine:
            u.neue_buehne(dreid)
        m, grund = _modell_messen(u)
        u.d.protokoll.schreibe("selbsttest_3d", fassung=dreid or "voll", geht=bool(m), grund=grund, laengstes_ms=m.get("laengstes_ms"))
        if m or seine is None:
            break
        gruende.append(f"{T(FASSUNG[dreid][0])}: {grund}")
    u.soll(m or seine is not None, T("kon.s.f.modell_messen", grund=grund))
    u.soll(m, T("kon.s.f.modell_absturz", grund="; ".join(gruende)))
    if seine is not None and dreid != seine:
        u.d.buehne.einfacher(dreid)
    if gruende:
        raise GehtNicht(T(FASSUNG[dreid][1], grund="; ".join(gruende)))
    karte, bilder = str(m.get("karte") or "?")[:120], float(m.get("bilder") or 0) * 1000 / max(float(m.get("ms") or 0), 1)
    u.fakten["zeichnet"] = karte
    u.soll(m.get("modell"), T("kon.s.f.modell_weg"))
    u.soll(m.get("karte") and not SOFTWARE.search(karte), T("kon.s.f.modell_karte", karte=karte))
    u.soll(m.get("dreht") or m.get("ruhig"), T("kon.s.f.modell_steht", karte=karte))
    u.soll(bilder >= BILDER_JE_S, T("kon.s.f.modell_langsam", bilder=f"{bilder:.0f}", karte=karte))
    return T("kon.s.d.modell", bilder=f"{bilder:.0f}", karte=karte, fassung=T(FASSUNG[dreid][0])) + (" " + T("kon.s.d.ohne_bewegung") if m.get("ruhig") else "")


@pruefung("bildablage", frist=30)
def _bildablage(u: Pruefstand) -> str:
    """Ein Bild rechnen, in die Zwischenablage legen, und ein anderes Programm (das Testfenster) liest es wieder heraus."""
    t = time.perf_counter()
    dib, (b, h) = u.haende.bild_rendern(SVG, 320, 200)
    dauer = ms(t)
    u.fenster  # zuerst: Bis Qt geladen ist, bliebe die Zwischenablage sonst geliehen
    u.leihe_ablage()
    u.meine_nummer = u.haende.bild_ablegen(dib)
    s = u.fenster.frage("ablage")
    u.soll(s.get("bild") == [b, h], T("kon.s.f.bildablage", soll=f"{b}x{h}", ist="x".join(map(str, s.get("bild") or ())) or "-"))
    u.soll(max(abs(x - y) for x, y in zip(s["farbe"], ZIEL)) < 40, T("kon.s.f.bildfarbe"))
    return T("kon.s.d.bildablage", ms=dauer)


@pruefung("zittern", frist=14)  # ohne hand: Dort gälte eine Maus, die von selbst wandert, als "in Gebrauch", und gerade das soll auffallen
def _zittern(u: Pruefstand) -> str:
    orte = []
    for _ in range(75):
        orte.append(u.hand.cursor())
        u.schlafe(0.02)
    weit = max(max(abs(x - orte[0][0]), abs(y - orte[0][1])) for x, y in orte)
    if weit > BEWEGT_PX:
        raise Ausgelassen(T("kon.s.a.maus"))
    u.soll(weit <= u.hand.ZITTERN, T("kon.s.f.zittern", px=weit, schwelle=u.hand.ZITTERN))
    return T("kon.s.d.zittern", px=weit, schwelle=u.hand.ZITTERN)


@pruefung("klick", frist=30, hand=True)
def _klick(u: Pruefstand) -> str:
    """Wie Claude klickt: das Ziel im Bild suchen, umrechnen, klicken. Auf jedem Bildschirm, wegen der Skalierung."""
    aus = []
    for nr in range(u.augen.anzahl()):
        if u._liegt != nr:
            u.lege(nr)
            u.schlafe(0.2)
        s = u.fenster.stand()
        x, y, b, h = s["ziel"]
        if not u.frei_von_gesperrten((*u.auf_schirm(x, y, s), *u.auf_schirm(x + b, y + h, s))):
            raise Ausgelassen(T("kon.s.a.verdeckt"))
        feld, abb = u.foto(nr)
        rand = u.rahmen()
        (l, o), (r, un) = abb.zum_bild(*rand[:2]), abb.zum_bild(*rand[2:])  # nur im eigenen Fenster suchen: Dieselbe Farbe gibt es vielleicht auch in der Taskleiste
        ort = fleck(feld[max(o, 0):un, max(l, 0):r], ZIEL, (max(l, 0), max(o, 0)))
        u.soll(ort, T("kon.s.f.klick_ziel", nr=nr + 1))
        x, y = abb.zum_schirm(*ort)
        u.fenster.leere()
        u.klick(x, y)
        e = u.warte(lambda: next((e for e in u.fenster.stand()["ereignisse"] if e["art"] == "runter"), None), 1.5)
        u.soll(e, T("kon.s.f.klick_weg", nr=nr + 1))
        s = u.fenster.stand()
        zx, zy, b, h = s["ziel"]
        weit = math.hypot(e["x"] - zx - b / 2, e["y"] - zy - h / 2) * s["dpr"]
        werte = {"nr": nr + 1, "prozent": round(s["dpr"] * 100), "px": f"{weit:.1f}"}
        u.soll(weit <= KLICK_PX, T("kon.s.f.klick", **werte))
        aus.append(T("kon.s.d.klick", **werte))
    return ", ".join(aus)


@pruefung("knoepfe", frist=15, hand=True)
def _knoepfe(u: Pruefstand) -> str:
    """Die Knöpfe auf der Karte und an der Figur (bedienung.py): Hört der Fang mit, und geht ein Klick von Morph selbst trotzdem durch, ohne als Ja zu gelten?"""
    x, y = u.mitte("ziel")
    u._buehne_hin(u.buehne)
    a = u.buehne.frage({"art": "fangprobe", "x": x, "y": y}, 4.0)
    u.soll(a and a.get("ok") and a.get("hoert"), T("kon.s.f.knoepfe_taub"))
    u.soll(not a.get("verdeckt"), T("kon.s.f.knoepfe_verdeckt"))
    u.fenster.leere()
    u.klick(x, y)
    da = u.warte(lambda: "hoch" in u.arten(), 1.5)
    a = u.buehne.frage({"art": "fangprobe"}, 4.0) or {}
    u.soll(da, T("kon.s.f.knoepfe_weg"))
    u.soll(a.get("sah"), T("kon.s.f.knoepfe_taub"))
    u.soll(not a.get("gemeldet"), T("kon.s.f.knoepfe_ja"))
    u.soll(not a.get("repariert"), T("kon.s.f.knoepfe_buehne"))
    return T("kon.s.d.knoepfe", n=a["sah"])


@pruefung("eingabefeld", frist=15, hand=True)
def _eingabefeld(u: Pruefstand) -> str:
    """Eintippen an der Figur (bedienung.baue_eingabe): Nimmt das Feld die Tastatur, liegt es genau an seinem Platz, und hat sie danach wieder das Programm davor? Getippt wird nichts."""
    x, y = u.mitte("feld")
    u.danach(lambda: u.buehne.frage({"art": "feldprobe"}, 3.0))
    a = u.buehne.frage({"art": "feldprobe", "kasten": [x - 120, y - 14, x + 120, y + 14]}, 5.0) or {}
    u.soll(a.get("offen") and a.get("vorn"), T("kon.s.f.eingabefeld"))
    weit = max(abs(i - j) for i, j in zip(a["kasten"], a["soll"]))
    u.soll(weit <= 2, T("kon.s.f.eingabefeld_ort", px=weit))
    a = u.buehne.frage({"art": "feldprobe"}, 5.0) or {}
    u.soll(a.get("offen") is False and u.warte(lambda: u.w.user32.GetForegroundWindow() == u.fenster.hwnd, 1.5), T("kon.s.f.eingabefeld_zurueck"))
    return T("kon.s.d.eingabefeld", px=weit)


@pruefung("felder", frist=20, hand=True)
def _felder(u: Pruefstand) -> str:
    """Sagt Windows, welches Feld den Fokus hat und wie Knöpfe heissen? Davon lebt der Pförtner. Fremde Namen kommen nie in den Bericht."""
    u.klick(*u.mitte("feld"))
    u.warte(lambda: u.haende.lage_fokus().element == FELD, 2.0, 0.1)  # beim ersten Mal baut das Programm seinen Baum für Windows erst auf
    t = time.perf_counter()
    lage = u.haende.lage_fokus()
    dauer = ms(t)
    u.sicher()
    u.soll(lage.lesbar and lage.element == FELD and lage.typ in ("edit", "document"), T("kon.s.f.fokus", typ=lage.typ or "-", name=T("kon.s.ja" if lage.element else "kon.s.nein")))
    knopf = u.haende.lage_bei(*u.mitte("knopf"))
    u.soll(knopf.typ == "button" and knopf.element == KNOPF, T("kon.s.f.knopf", typ=knopf.typ or "-"))
    u.soll(u.haende.lage_bei(*u.mitte("passwort")).passwort, T("kon.s.f.passwort"))
    t = time.perf_counter()
    liste = u.haende.elemente()
    dauer_liste = ms(t)
    u.soll(any(e.name == KNOPF for e in liste), T("kon.s.f.elemente", n=len(liste)))
    return T("kon.s.d.felder", ms=dauer, n=len(liste), liste=dauer_liste) + ". " + _symbol(u)


def _symbol(u: Pruefstand) -> str:
    """Ein Knopf ohne Namen (knoepfe.py): Gibt Windows alle Knöpfe auf einmal her, und was sagt es über diesen? Fehlt davon etwas, ist das kein Fehler, aber es steht im Bericht."""
    t = time.perf_counter()
    alle = u.haende.umschau()
    dauer, ort = ms(t), u.mitte("symbol")
    u.soll(alle is not None and any(e.name == KNOPF for e in alle), T("kon.s.f.umschau"))
    e = next((e for e in alle if e.typ in ("button", "checkbox") and math.dist((e.x, e.y), ort) <= KLICK_PX), None)  # einen Umschalter nennt Qt Kontrollkästchen
    u.soll(e is not None, T("kon.s.f.symbol", n=len(alle)))
    ja = lambda x: T("kon.s.ja" if x else "kon.s.nein")  # noqa: E731
    return T("kon.s.d.symbol", ms=dauer, typ=e.typ, tooltip=ja(SYMBOL in (e.hilfe, e.name)), kennung=ja("Symbol" in e.kennung), schalter=ja(e.schalter))


def steht(u: Pruefstand, soll: str) -> None:
    """Steht genau das im Feld? Der Bericht nennt nur die Stelle, nie den Inhalt: Vielleicht hat der Nutzer dazwischen getippt."""
    u.warte(lambda: u.fenster.stand()["text"] == soll, 2.0, 0.05)
    ist = u.fenster.stand()["text"]
    if ist != soll:
        ab = next((i for i, (a, b) in enumerate(zip(soll, ist)) if a != b), min(len(soll), len(ist)))
        raise GehtNicht(T("kon.s.f.text", ab=ab + 1, soll=len(soll), ist=len(ist), zeichen=repr(soll[ab:ab + 1])))


@pruefung("tippen", frist=15, hand=True)
def _tippen(u: Pruefstand) -> str:
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    t = time.perf_counter()
    u.hand.tippe(TEXT, u.sicher)
    dauer = ms(t)
    steht(u, TEXT)
    return T("kon.s.d.tippen", n=len(TEXT), ms=dauer)


@pruefung("einfuegen", frist=20, hand=True)
def _einfuegen(u: Pruefstand) -> str:
    """Mehrere Zeilen am Stück über die Zwischenablage, auf demselben Weg wie ein Auftrag (Werkzeuge._schreibe), samt Zurücklegen."""
    from .pfoertner import pruefe
    u.leihe_ablage()
    u.ablage.setze_text(DAVOR)
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    w, lage = u.schreibzeug, u.haende.lage_fokus()
    w.ablage_zurueck_s = ZURUECK_S

    def zwischendurch():
        u.sicher()
        return u.haende.lage_fokus()
    entscheid = pruefe("type", {"text": TEXT, "am_stueck": True}, lage, u.k.regeln).art
    t = time.perf_counter()
    w._schreibe(TEXT, lage, zwischendurch, entscheid, ganz=True)
    dauer = ms(t)
    steht(u, TEXT)
    u.soll(u.warte(lambda: u.ablage.lies() == ("text", DAVOR), 4.0, 0.1), T("kon.s.f.zurueckgelegt"))
    return T("kon.s.d.einfuegen", n=len(TEXT), ms=dauer)


@pruefung("entwurf", frist=15, hand=True)
def _entwurf(u: Pruefstand) -> str:
    """Merkt er, ob das Getippte noch im Feld steht (uia.feld_spur, uia.entwuerfe)? Sonst kommt nach dem Tippen bei jedem unbenannten Klick eine Karte."""
    text = "Morph Selbsttest"
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    u.hand.tippe(text, u.sicher)
    steht(u, text)
    ort, t = u.mitte("feld"), time.perf_counter()
    spur = u.haende.feld_spur(text)
    dauer = ms(t)
    u.sicher()
    u.soll(spur is not None and spur.lesbar, T("kon.s.f.entwurf_spur", was=T("kon.s.nein" if spur is None else "kon.s.ja")))
    u.soll(u.haende.entwuerfe([spur], *ort)[0], T("kon.s.f.entwurf_weg"))
    u.fenster.leere()
    u.soll(u.warte(lambda: u.haende.entwuerfe([spur], *ort)[1], 1.5, 0.1), T("kon.s.f.entwurf_da"))
    return T("kon.s.d.entwurf", ms=dauer)


@pruefung("tabs", frist=10)
def _tabs(u: Pruefstand) -> str:
    """Sagt Windows, welche Seite in einem Browser vorn ist (seiten.py)? Daran hängt, ob ein Text in einem anderen Tab hier noch Karten auslöst. Nur lesend, an einem Fenster, das schon offen ist; welche Seite es ist,
    steht nie im Bericht."""
    from types import SimpleNamespace
    from .pfoertner import gesperrt
    from .ton import windows_seite
    for f in u.w.alle_fenster():
        x, y = (f.links + f.rechts) // 2, (f.oben + f.unten) // 2
        if f.klein or f.prozess.lower() not in u.k.regeln.browser or gesperrt(f.prozess, f.titel, u.k.regeln) or u.w.wurzel(u.w.user32.WindowFromPoint(u.w.POINT(x, y))) != f.hwnd:
            continue
        t = time.perf_counter()
        seite, t_seite = u.uia.seite_bei(x, y), ms(t)
        t = time.perf_counter()
        rechner, t_rechner = windows_seite(SimpleNamespace(hwnd=f.hwnd)).adresse, ms(t)
        u.soll(seite or rechner, T("kon.s.f.tabs"))
        return T("kon.s.d.tabs", seite=T("kon.s.ja" if seite else "kon.s.nein"), ms=t_seite, rechner=T("kon.s.ja" if rechner else "kon.s.nein"), ms2=t_rechner)
    raise Ausgelassen(T("kon.s.a.tabs"))


@pruefung("genau", frist=15, hand=True)
def _genau(u: Pruefstand) -> str:
    """"Schreib steh hier statt steh": Markiert Windows im Feld genau das gemeinte Wort und sonst nichts (uia_text.feld_waehlen)?"""
    from . import uia_text
    text = "steh auf, ich steh hier, steh"
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    u.hand.tippe(text, u.sicher)
    steht(u, text)
    da = uia_text.feld_lesen()
    u.soll(da is not None and da[0].rstrip() == text, T("kon.s.f.genau_lesen"))
    t = time.perf_counter()
    m = uia_text.feld_waehlen("steh auf, ich ", "steh")
    dauer = ms(t)
    u.sicher()
    u.soll(m == ("steh auf, ich ", "steh"), T("kon.s.f.genau", ist=T("kon.s.f.genau_nichts") if m is None else T("kon.s.f.genau_statt", ab=len(m[0]) + 1, n=len(m[1]))))
    u.hand.tippe("stehe", u.sicher)
    steht(u, "steh auf, ich stehe hier, steh")
    return T("kon.s.d.genau", ms=dauer)


@pruefung("zurueck", frist=15, hand=True)
def _zurueck(u: Pruefstand) -> str:
    """Nimmt er seinen letzten Schritt wirklich zurück (austausch.py)? Strg+Z im eigenen Feld, und das eigene Fenster wieder an seinen Platz."""
    from . import konfig as konfigmodul
    if not konfigmodul.versuch(u.k, "austausch"):
        raise Ausgelassen(T("kon.s.a.versuch_aus"))
    from .austausch import Schritte
    text, w = "Morph nimmt das hier zurück", u.schreibzeug
    s, hier = Schritte(w), u.fenster.hwnd
    u.fenster.leere()
    u.klick(*u.mitte("feld"))
    u.hand.tippe(text, u.sicher)
    steht(u, text)
    s._tippte([text], 1)
    t = time.perf_counter()
    with u.nur_in(w, hier):
        s.nimm()
    steht(u, "")
    dauer = ms(t)
    alt = [f for f in u.haende.fenster() if f.hwnd == hier]
    if not alt:  # Windows führt es nicht unter den Fenstern: Dann bleibt es beim Text
        return T("kon.s.d.zurueck_text", ms=dauer)
    f = alt[0]
    u.w.setze_rechteck(hier, f.links + 60, f.oben + 40, f.rechts - f.links - 60, f.unten - f.oben - 40)
    s._fenster_zurueck(alt, hier)
    nun = next((x for x in u.haende.fenster() if x.hwnd == hier), None)
    u.soll(nun is not None and max(abs(a - b) for a, b in zip((nun.links, nun.oben, nun.rechts, nun.unten), (f.links, f.oben, f.rechts, f.unten))) <= 8, T("kon.s.f.zurueck_fenster"))
    return T("kon.s.d.zurueck", ms=dauer)


def folge_ging(u: Pruefstand, antwort: str) -> None:
    """Die erste Zeile sagt, bei welchem Schritt sie hielt und warum; darunter stünde, was auf dem Bildschirm steht."""
    u.soll(antwort.startswith("OK"), T("kon.s.f.folge_haelt", grund=antwort.split("\n", 1)[0][:200]))


@pruefung("folge", frist=25, hand=True)
def _folge(u: Pruefstand) -> str:
    """Mehrere Handgriffe beim Namen (folge.py): Findet Windows das Ziel selbst (uia.suche), und nennt es, was danach im Feld steht (uia.feld_text)?"""
    text, w = "Morph Folge", u.schreibzeug
    u.fenster.leere()
    ort, t = u.mitte("knopf"), time.perf_counter()
    funde = u.haende.suche(KNOPF)
    dauer = ms(t)
    u.soll(funde is not None, T("kon.s.f.folge_suche"))
    u.soll(any(f.typ == "button" and f.name == KNOPF and math.dist((f.x, f.y), ort) <= KLICK_PX for f in funde), T("kon.s.f.folge_fund", n=len(funde)))
    t = time.perf_counter()
    with u.nur_in(w, u.fenster.hwnd):
        antwort, _ = w._w_folge([{"tu": "klick", "was": KNOPF}, {"tu": "tippe", "was": text, "feld": FELD}, {"tu": "warte", "dann": {"da": PASSWORT}}])
    ganz = ms(t)
    folge_ging(u, antwort)
    steht(u, text)
    s = u.fenster.stand()
    x, y, b, h = s["knopf"]
    u.soll(any(e["art"] == "runter" and x <= e["x"] <= x + b and y <= e["y"] <= y + h for e in s["ereignisse"]), T("kon.s.f.folge_klick"))
    u.soll(u.haende.feld_text() == text, T("kon.s.f.folge_feld"))
    return T("kon.s.d.folge", ms=ganz, suche=dauer)


@pruefung("reflexalltag", frist=25, hand=True)
def _reflexalltag(u: Pruefstand) -> str:
    """Reflexe im Alltag (reflexalltag.py): Findet er den Treffer, der zum Inhalt passt, obwohl er anders heisst, und wie lange braucht Windows, um alles zu nennen, was dafür in Frage käme?"""
    if getattr(u.d, "reflexalltag", None) is None:
        raise Ausgelassen(T("kon.s.a.reflexalltag"))
    from .reflexalltag import Griffe, fuelle
    text, w = "Morph Reflex", u.schreibzeug
    u.fenster.leere()
    t = time.perf_counter()
    alle = u.haende.elemente()
    nennen = ms(t)
    plan = fuelle([{"tu": "klick", "was": "{was}", "passt": True, "art": "knopf"}, {"tu": "tippe", "was": "{text}", "feld": FELD}], {"was": KNOPF.split()[0], "text": text})
    t = time.perf_counter()
    with u.nur_in(w, u.fenster.hwnd):
        antwort, _ = Griffe(w).laufe(plan)
    ganz = ms(t)
    folge_ging(u, antwort)
    steht(u, text)
    s = u.fenster.stand()
    x, y, b, h = s["knopf"]
    u.soll(any(e["art"] == "runter" and x <= e["x"] <= x + b and y <= e["y"] <= y + h for e in s["ereignisse"]), T("kon.s.f.folge_klick"))
    return T("kon.s.d.reflexalltag", ms=ganz, nennen=nennen, n=len(alle))


KLASSISCH, WINDOWS_ENTSCHEIDET = "{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}", "{00000000-0000-0000-0000-000000000000}"  # die Wahl unter "Standardterminal" in Windows


def windows_terminal() -> str:
    """Der Pfad von wt.exe, wenn Windows auf diesem PC eine PowerShell im Windows Terminal öffnet; "" heisst in der klassischen Konsole. So kommt auch Morph zu seinem Terminal."""
    if sys.platform != "win32":
        return ""
    import winreg
    pfad = shutil.which("wt") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps" / "wt.exe")
    if not os.path.lexists(pfad):  # ein Verweis auf eine App: exists() scheitert daran
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Console\%%Startup") as k:
            wahl = str(winreg.QueryValueEx(k, "DelegationTerminal")[0]).upper()
    except OSError:  # nie gewählt
        wahl = WINDOWS_ENTSCHEIDET
    return "" if wahl == KLASSISCH or wahl == WINDOWS_ENTSCHEIDET and sys.getwindowsversion().build < 22621 else pfad  # seit Windows 11 22H2 nimmt Windows von sich aus das neue


def eigenes_terminal(titel: str, wt: str = "") -> subprocess.Popen:
    """Eine PowerShell in einem eigenen Fenster, nie als Tab in einem, das schon offen ist: im Windows Terminal (wt) mit "-w new", sonst in der klassischen Konsole. conhost.exe davor
    übergeht das Terminal, das in Windows eingestellt ist."""
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    shell = [str(system / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoLogo", "-NoProfile"]
    if wt:
        return subprocess.Popen([wt, "-w", "new", "new-tab", "--title", titel, "--suppressApplicationTitle", *shell], cwd=system)
    return subprocess.Popen([str(system / "conhost.exe"), *shell, "-NoExit", "-Command", f"$Host.UI.RawUI.WindowTitle = '{titel}'"], cwd=system)


def _was_kommt_an(u: Pruefstand, hwnd: int) -> str:
    """Der Befehl kam nicht an. Kommt überhaupt etwas an, und auf welchem Weg? Nur im eigenen Fenster, nie mit Enter. Ein Zeichen: ohne Taste, wie er in alle anderen Fenster tippt."""
    w = u.w

    def kommt(tue) -> bool:
        u.sicher(hwnd)
        vorher = u.haende.terminal()
        tue()
        return bool(u.warte(lambda: u.haende.terminal() != vorher, 1.5, 0.05))
    menue = w.menue_zu()  # stand ein Menü offen, ist es jetzt zu
    zeichen = kommt(lambda: w._sende([w._zeichen(97), w._zeichen(97, True)]))
    taste = kommt(lambda: w._sende([w._taste(66), w._taste(66, True)]))
    nachricht = kommt(lambda: w.sende_zeichen(hwnd, "c")) if w.klassische_konsole(hwnd) else False
    return T("kon.s.f.terminal_wege", **{n: T("kon.s.ja" if v else "kon.s.nein") for n, v in (("menue", menue), ("zeichen", zeichen), ("taste", taste), ("nachricht", nachricht))})


@pruefung("terminal", frist=45, hand=True)
def _terminal(u: Pruefstand) -> str:
    """Das Terminal, das dieser PC wirklich benutzt. Auf dem PC des Nutzers ist es das Windows Terminal; geprüft war lange nur die klassische Konsole, und die stand rot da, obwohl dort nie jemand tippt."""
    return _zwei_befehle(u, windows_terminal())


@pruefung("konsole", frist=45, hand=True)
def _konsole(u: Pruefstand) -> str:
    """Die klassische Konsole. Benutzt dieser PC sie nicht, ist es kein Fehler, wenn sie nicht geht: Der Grund steht trotzdem da."""
    if not windows_terminal():
        return T("kon.s.d.konsole_gleich")
    try:
        return _zwei_befehle(u, "")
    except (GehtNicht, OSError) as e:
        raise Ausgelassen(T("kon.s.a.konsole", grund=e)) from None


def _zwei_befehle(u: Pruefstand, wt: str) -> str:
    """Zwei Befehle, die nur etwas anzeigen, im eigenen Fenster: Kommt an, was er tippt, liest er die Eingabezeile, wartet er auf das Ende, und kommt dabei keine Karte?"""
    from .befehle import zeile
    titel, hwnd = f"{TITEL} Terminal", 0
    fremde = {f.hwnd for f in u.w.alle_fenster()}
    prozess = eigenes_terminal(titel, wt)

    def da() -> int:
        return next((f.hwnd for f in u.w.alle_fenster() if f.titel.endswith(titel) and f.hwnd not in fremde), 0)

    def zu():
        if wt:  # wt.exe ist da längst zu Ende, und das Terminal hält vielleicht auch die Fenster des Nutzers: nur dieses Fenster schliessen, nie das Programm
            if hwnd or da():
                u.w.schliesse(hwnd or da())
            for _ in range(80):  # vier Sekunden
                if not da():
                    return
                time.sleep(0.05)
            raise OSError(T("kon.s.f.terminal_offen"))
        if hwnd and prozess.poll() is None:
            u.w.schliesse(hwnd)
        try:
            prozess.wait(3)
        except subprocess.TimeoutExpired:
            prozess.terminate()
            prozess.wait(1)
    u.danach(zu)
    t = time.perf_counter()
    hwnd = u.warte(da, 8.0, 0.1)
    if wt and not hwnd:  # das sagt nichts darüber, ob er darin tippen kann
        raise Ausgelassen(T("kon.s.a.terminal_auf"))
    u.soll(hwnd, T("kon.s.f.terminal_auf"))
    u.soll(u.warte(lambda: u.w.nach_vorn(hwnd), 2.0, 0.2), T("kon.s.f.terminal_vorn"))
    u.soll(u.warte(lambda: (da := u.haende.terminal()) is not None and (leer := zeile(da[1])) is not None and leer.shell == "powershell", 6.0, 0.1),
           T("kon.s.f.terminal_lesen", da=T("kon.s.nein" if u.haende.terminal() is None else "kon.s.ja")))
    auf, w = ms(t), u.schreibzeug
    befehle = ["Get-Date", "git --version" if shutil.which("git") else "Get-Location"]
    w.fremde, w.mit_taste, w.echo_s = lambda: False, lambda: True, 0.0  # wie ein Auftrag mit gehaltener Taste
    t = time.perf_counter()
    try:
        with u.nur_in(w, hwnd):
            antwort, _ = w._w_folge([{"tu": "befehl", "was": b, "bis_s": 8} for b in befehle])
    finally:
        w.fremde, w.mit_taste = None, lambda: False
    dauer = ms(t)
    if not antwort.startswith("OK"):  # was dort danach steht, sagt, woran es lag: nur im eigenen Fenster, darin ist nichts vom Nutzer
        u.schlafe(3.0)
        u.sicher(hwnd)
        da, typ = u.haende.terminal(), u.haende.lage_fokus().typ
        letzte = next((z.strip() for z in reversed((da[1] if da else "").splitlines()) if z.strip()), "-")
        raise GehtNicht(T("kon.s.f.terminal_halt", grund=antwort.split("\n", 1)[0][:260], zeile=letzte[-80:], typ=typ or "-") + " " + _was_kommt_an(u, hwnd))
    return T("kon.s.d.terminal", n=len(befehle), ms=dauer, auf=auf, echo=f"{w.echo_s:.1f}", wo=T("kon.s.wt" if wt else "kon.s.conhost"))


@pruefung("ziehen", frist=20, hand=True)
def _ziehen(u: Pruefstand) -> str:
    """Ziehen und loslassen; und greift dabei jemand zur Maus, kommt Escape, bevor die Taste hochgeht: Sonst fiele die Datei irgendwohin."""
    l, o, _, _ = u.freier_grund()
    x, y = l + 60, o + 60
    u.danach(u.maus_hoch)
    u.fenster.leere()
    u.sicher()
    u.hand.ziehe(x, y, x + 240, y + 60)
    u.soll(u.warte(lambda: u.arten()[-1:] == ["hoch"], 1.5), T("kon.s.f.ziehen"))
    s = u.fenster.stand()
    weit = math.dist(*[(e["x"] * s["dpr"], e["y"] * s["dpr"]) for e in (s["ereignisse"][0], s["ereignisse"][-1])])
    u.soll(abs(weit - math.hypot(240, 60)) <= 10, T("kon.s.f.ziehen_weit", soll=round(math.hypot(240, 60)), ist=round(weit)))
    u.fenster.leere()
    u.sicher()
    fertig = threading.Event()

    def fremde_hand():
        fertig.wait(0.08)
        for _ in range(60):
            if fertig.wait(0.008):
                return
            cx, cy = u.hand.cursor()
            u.w.user32.SetCursorPos(cx + 9, cy + 7)
    stoerer = threading.Thread(target=fremde_hand, daemon=True)
    stoerer.start()
    try:
        u.hand.ziehe(x, y, x + 240, y + 60)
        gemerkt = False
    except OSError:
        gemerkt = True
    finally:
        fertig.set()
        stoerer.join(1.0)
        u.hand.loslassen()  # das war nicht der Nutzer
    u.soll(gemerkt, T("kon.s.f.ziehen_weiter"))
    arten = u.warte(lambda: "hoch" in (a := u.arten()) and a, 1.5)
    u.soll(arten and not u.w.user32.GetAsyncKeyState(1) & 0x8000, T("kon.s.f.maustaste"))
    u.soll("esc" in arten and arten.index("esc") < arten.index("hoch"), T("kon.s.f.ziehen_esc", folge=", ".join(arten)))
    return T("kon.s.d.ziehen")


@pruefung("maushand", frist=12, hand=True)
def _maushand(u: Pruefstand) -> str:
    """Setzt ein Programm den Zeiger, ist es keine Hand: Windows sah dabei keine Eingabe. Sonst hielte jeder Dialog, der ihn zum Knopf holt, den Auftrag an (24.12.2026)."""
    from . import windows
    h, davor = u.hand, u.hand.cursor()
    u.soll(windows.letzte_eingabe() is not None, T("kon.s.f.maushand_stumm"))
    gemeldet, alt = [], h.melde
    h.melde = lambda **was: gemeldet.append(was)
    u.danach(lambda: (setattr(h, "melde", alt), h.loslassen()))
    h.loslassen()
    h.maus_merken()
    u.w.user32.SetCursorPos(davor[0] + (200 if davor[0] < 600 else -200), davor[1])
    u.warte(lambda: h.blick() or gemeldet, 1.0, 0.02)
    griff = h.uebernommen()
    u.w.user32.SetCursorPos(*davor)
    h.loslassen()  # das war nicht der Nutzer
    if griff and gemeldet and gemeldet[-1].get("eingabe") and gemeldet[-1]["weit"] != 200:
        raise Ausgelassen(T("kon.s.a.maus"))
    u.soll(not griff and gemeldet and gemeldet[0]["art"] == "programm", T("kon.s.f.maushand", was=(gemeldet or [{}])[0].get("art", "-")))
    return T("kon.s.d.maushand")


@pruefung("stopp", frist=20, hand=True)
def _stopp(u: Pruefstand) -> str:
    """Escape kommt an, und die Stopp-Taste greift auch mitten im Ziehen. Gedrückt wird sie vom Programm, gelesen von derselben Schleife wie sonst."""
    taste, w = u.k["tasten"]["stopp"], u.w
    u.fenster.leere()
    u.schlafe(0.8)  # zweimal Escape kurz nacheinander wäre ein echter Notstopp, und beim Ziehen kam eben eines
    u.sicher()
    gesehen: list[bool] = []
    u.hand.halte("escape", 0.15, lambda: gesehen.append(w.gedrueckt("esc")))
    u.soll(any(gesehen) and u.warte(lambda: "esc" in u.arten(), 1.0), T("kon.s.f.esc"))
    if taste in ("scrolllock", "capslock"):  # sie schaltet etwas um: nicht für den Nutzer drücken
        raise Ausgelassen(T("kon.s.a.stopptaste"))
    u.schlafe(0.8)
    l, o, _, _ = u.freier_grund()
    u.danach(u.maus_hoch)
    fehler: list[str] = []

    def ziehe():
        try:
            u.hand.ziehe(l + 60, o + 60, l + 300, o + 120)
        except OSError as e:
            fehler.append(str(e))
    with u.stopp_probe() as kam:
        u.sicher()
        faden = threading.Thread(target=ziehe, daemon=True)
        faden.start()
        u.schlafe(0.08)
        t = time.perf_counter()
        w._sende([w._taste(w.ABFRAGE[taste])])
        try:
            u.soll(u.warte(kam.is_set, 1.5, 0.002), T("kon.s.f.stopptaste", taste=taste))
        finally:
            w._sende([w._taste(w.ABFRAGE[taste], True)])
        dauer = ms(t)
        faden.join(2.0)
    u.soll(not faden.is_alive() and not w.user32.GetAsyncKeyState(1) & 0x8000, T("kon.s.f.maustaste"))
    u.soll(not fehler, fehler[0] if fehler else "")
    return T("kon.s.d.stopp", ms=dauer)


@pruefung("reflex", frist=20, hand=True)
def _reflex(u: Pruefstand) -> str:
    """Reflexe (reflexe.py): Wie schnell sieht er hin, wie schnell sagt Windows, was dort liegt, und wie schnell ist nach "Stopp" eine gehaltene Taste oben? Und ins Passwortfeld klickt keiner."""
    if getattr(u.d, "reflexe", None) is None:
        raise Ausgelassen(T("kon.s.a.reflex"))
    from .reflexe import KANN, Feld, Lauf as Reflexlauf
    from .reflexsprache import Programm
    b, felder = u.d.reflexe.boden(), {}
    f = b.fenster(u.fenster.hwnd)
    for was in ("ziel", "knopf", "passwort"):
        x, y = u.mitte(was)
        felder[was] = Feld(was, "stelle", x - f.links - 10, y - f.oben - 10, 20, 20)

    def lauf(quelle: str, stopp=lambda: False):
        u.sicher()
        b.maus_merken()
        return Reflexlauf(b, f, felder, Programm(quelle, KANN), u.k.regeln, stopp, 6.0).laufe()

    def mittel(tut) -> float:
        zeiten = []
        for _ in range(9):
            t = b.uhr()
            tut()
            zeiten.append((b.uhr() - t) * 1000)
        return round(sorted(zeiten)[4], 1)
    bild = mittel(lambda: b.foto(f.links, f.oben, min(f.breite, 520), min(f.hoehe, 900)))  # so gross ist ein Spielfeld
    knopf, flaeche = (mittel(lambda was=was: b.lage_bei(*u.mitte(was))) for was in ("knopf", "ziel"))
    u.soll(b.lage_bei(*u.mitte("knopf")).element == KNOPF, T("kon.s.f.reflex_knopf"))
    v = lauf('punkte(1 if aehnlich(farbe("ziel"), (%d, %d, %d), 70) else 0)' % ZIEL)
    u.soll(v.ende == "fertig" and v.punkte == 1, T("kon.s.f.reflex_farbe", grund=v.text or v.ende))
    v = lauf('klick("passwort")')
    u.soll(v.ende == "gesperrt", T("kon.s.f.passwort"))
    v = lauf('blind()\nfor i in range(20):\n    klick("ziel")')  # viele in dieselbe Fläche; das Prüffenster tut darauf nichts
    u.soll(v.ende == "fertig" and v.klicks == 20, T("kon.s.f.reflex_klicks", grund=v.text or v.ende))
    je = round(1000 * v.sekunden / 20, 1)
    um = []
    uhr = threading.Timer(0.25, lambda: um.append(b.uhr()))
    uhr.start()
    v = lauf('blind()\nunten("right")\nwhile True:\n    warte(0.05)', lambda: bool(um))
    los = round((b.uhr() - um[0]) * 1000) if um else 9999
    u.soll(v.ende == "stopp" and not u.w.user32.GetAsyncKeyState(39) & 0x8000 and los < 150, T("kon.s.f.reflex_taste", ms=los))
    return T("kon.s.d.reflex", bild=bild, knopf=knopf, flaeche=flaeche, je=je, los=los)


# -- Angaben zum PC -----------------------------------------------------------------------------------------------------------------
def code_kennung(ordner: Path | None = None) -> str:
    """Acht Zeichen, an denen man sieht, ob zwei PCs denselben Code haben: die Versionsnummer allein sagt es nicht."""
    summe, ordner = hashlib.sha256(), ordner or Path(__file__).parent
    for p in sorted([*ordner.glob("*.py"), *(ordner / "web").glob("*.*s*")], key=lambda p: p.name):
        summe.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return summe.hexdigest()[:8]


def windows_ton(satz: str, wie: str) -> tuple[object, int]:
    """Die Windows-Stimme als Daten statt über die Lautsprecher: (int16, Rate)."""
    import comtypes
    import comtypes.client
    import numpy as np
    from .mund import Mund
    comtypes.CoInitialize()
    stimme = Mund._sapi_laden(types.SimpleNamespace(_sprache=lambda: wie))  # eine eigene: Die des Munds gehört seinem Faden
    strom = comtypes.client.CreateObject("SAPI.SpMemoryStream")
    strom.Format.Type = 18  # SAFT16kHz16BitMono
    stimme.AudioOutputStream = strom
    stimme.Speak(satz, 0)
    return np.frombuffer(bytes(strom.GetData()), dtype="<i2"), 16000


def grafikkarten() -> str:
    """Die Namen der Grafikkarten, wie Windows sie nennt."""
    import ctypes as C

    class DISPLAY_DEVICEW(C.Structure):
        _fields_ = [("cb", C.c_uint32), ("DeviceName", C.c_wchar * 32), ("DeviceString", C.c_wchar * 128), ("StateFlags", C.c_uint32),
                    ("DeviceID", C.c_wchar * 128), ("DeviceKey", C.c_wchar * 128)]
    frage = C.WinDLL("user32").EnumDisplayDevicesW
    frage.restype, frage.argtypes = C.c_int, [C.c_wchar_p, C.c_uint32, C.POINTER(DISPLAY_DEVICEW), C.c_uint32]
    namen: list[str] = []
    for i in range(16):
        d = DISPLAY_DEVICEW(cb=C.sizeof(DISPLAY_DEVICEW))
        if not frage(None, i, C.byref(d), 0):
            break
        if d.DeviceString and d.DeviceString not in namen:
            namen.append(d.DeviceString)
    return ", ".join(namen) or "?"


def skalierung(links: int, oben: int) -> str:
    """In Prozent, für den Bildschirm mit dieser Ecke."""
    import ctypes as C
    from .windows import POINT
    griff = C.WinDLL("user32").MonitorFromPoint
    griff.restype, griff.argtypes = C.c_void_p, [POINT, C.c_uint32]
    dpi = C.WinDLL("shcore").GetDpiForMonitor
    dpi.restype, dpi.argtypes = C.c_long, [C.c_void_p, C.c_int, C.POINTER(C.c_uint), C.POINTER(C.c_uint)]
    x, y = C.c_uint(0), C.c_uint(0)
    if dpi(griff(POINT(links, oben), 2), 0, C.byref(x), C.byref(y)):
        return "?"
    return str(round(x.value * 100 / 96))


def _schirme(w) -> str:
    return "; ".join(T("kon.s.schirm", nr=i, b=r - l, h=u - o, l=l, o=o, prozent=skalierung(l, o)) for i, (l, o, r, u) in enumerate((m["bereich"] for m in w.monitore()), 1))


def _windows_fassung() -> str:
    import platform
    if sys.platform != "win32":
        return platform.system()
    return f"Windows {platform.release()} (Build {sys.getwindowsversion().build})"


_GERAETE = r"(?:AirPods|EarPods|iPhone|iPad|MacBook|Galaxy|Pixel|Buds|Beats)"
_BESITZER = ((re.compile(r"\b(?:von|of|de)\s+[^()\[\],;]+", re.I), "von [Name]"), (re.compile(r"(?<!\w)[^\W\d_][\w-]*(?:['\u2019]s|s['\u2019])\s+(?=\S)"), "[Name] "), (re.compile(rf"(?<!\w)(?!Wireless|Cordless)[A-ZÄÖÜ][a-zäöü-]+s\s+(?={_GERAETE}\b)"), "[Name] "))


def geraet(name: str) -> str:
    """Wie ein Mikrofon heisst, ohne wem es gehört: Kopfhörer heissen oft "AirPods von Lea", und der Name am PC (Saeuberer) ist manchmal ein anderer."""
    for muster, dafuer in _BESITZER:
        name = muster.sub(dafuer, str(name))
    return name


def angaben(k, d=None, fakten: dict | None = None) -> list[tuple[str, str]]:
    """Worauf der Bericht lief: (Überschrift, Wert). Jede Angabe für sich: Weiss Windows eine nicht, steht der Fehler da."""
    from .mikrofon import da
    from .speicher import messe
    from .windows import monitore
    f, g, o = fakten or {}, k["gehirn"], k["ohr"]
    w = types.SimpleNamespace(monitore=monitore) if d is None else d.w

    def speicher() -> str:
        m = messe()
        return T("kon.s.ram", ram="?" if m.ram_ganz is None else f"{m.ram_ganz:.0f}", vram="?" if m.vram_ganz is None else f"{m.vram_ganz:.0f}")

    def mikrofon() -> str:
        name = f.get("mikrofon") or (d.ohr.geraet() if d is not None and d.ohr is not None else o.get("mikrofon") or "-")
        return T("kon.s.mikrofon", name=geraet(name), standard=geraet(f.get("mikrofon_standard") or (da() or ((), "?"))[1] or "?"), fest=geraet(o.get("mikrofon") or "-"))

    def stimme() -> str:
        return T("kon.s.stimme", name="?" if d is None else d.mund.welche(), an=T("kon.s.ja" if k["mund"]["an"] and not getattr(getattr(d, "mund", None), "stumm", False) else "kon.s.nein"))
    fragen = [("fassung", lambda: f"{__version__}, Code {code_kennung()}"), ("windows", lambda: f"{_windows_fassung()}, Python {sys.version.split()[0]}"),
              ("grafik", lambda: grafikkarten() + (f" ({T('kon.s.zeichnet')} {f['zeichnet']})" if f.get("zeichnet") else "")), ("ram", speicher), ("schirme", lambda: _schirme(w)),
              ("mikrofon", mikrofon), ("stimme", stimme), ("erkennung", lambda: f"{o['modell']} / {o.get('modell_cpu', 'small')}" + (f" ({f['erkennung']})" if f.get("erkennung") else "")),
              ("denkt", lambda: f"{g.get('weg', 'api') if d is None else d.weg}, {g.get('lokal_modell') if g.get('weg') == 'lokal' else g['modell']}, {g['gruendlichkeit']}"
                                + (f", Claude Code {f['claude']}" if f.get("claude") else "")),
              ("einstellungen", lambda: T("kon.s.einstellungen", sprache=konfigmodul.sprache(k), modus=T({"immer": "kon.s.immer", "frei": "kon.s.frei"}.get(o.get("modus", "morph"), "kon.s.weckwort")),
                                          video=T("kon.s.ja" if (k.werte.get("buehne") or {}).get("videomodus") is True else "kon.s.nein"),
                                          persistent=T("kon.s.ja" if konfigmodul.persistent(k) else "kon.s.nein"), schirm=konfigmodul.arbeitsschirm(k), taste=k["tasten"]["sprechen"], stopp=k["tasten"]["stopp"]))]
    aus = []
    for name, frage in fragen:
        try:
            wert = frage()
        except Exception as e:  # noqa: BLE001  eine fehlende Angabe hält den Bericht nicht auf
            wert = f"? ({type(e).__name__}: {str(e)[:80]})"
        aus.append((T(f"kon.s.w.{name}"), wert))
    return aus


# -- Der Bericht: nichts Privates ---------------------------------------------------------------------------------------------------------
class Saeuberer:
    """Nimmt aus einem Text, was niemanden etwas angeht: den Namen des Nutzers und des PCs, Pfade unter seinem Ordner, Adressen, Schlüssel, die Titel
    offener Fenster und seine letzten Sätze. Fehlermeldungen von Windows und fremden Programmen tragen so etwas manchmal mit."""
    # Ordner heissen oft "Vorname Nachname": alles bis zum nächsten Schrägstrich, nicht nur das erste Wort
    MUSTER = ((re.compile(r"(?i)\b[a-z]:(?:\\+|/)users(?:\\+|/)(?:[^\\/\"'\n]{1,40}(?=[\\/])|[^\\/\s\"']+)"), "~"), (re.compile(r"/(?:home|Users)/(?:[^/\"'\n]{1,40}(?=/)|[^/\s\"']+)"), "~"),
              (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[Adresse]"), (re.compile(r"(?i)\b(?:sk|pk|rk)-[\w-]{6,}|\bAIza[\w-]{10,}|\bBearer\s+\S+"), "[Schlüssel]"),
              (re.compile(r"(?i)\bhttps?://\S+"), "[Link]"), (re.compile(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{28,}\b"), "[...]"))

    def __init__(self, geheim=(), umgebung=None):
        env = os.environ if umgebung is None else umgebung
        namen = {env.get(n, "") for n in ("USERNAME", "USER", "COMPUTERNAME", "USERDOMAIN", "HOSTNAME")} | ({Path.home().name} if umgebung is None else set())
        self.namen = [re.compile(rf"(?i)(?<!\w){re.escape(n)}(?:['’]?s)?(?!\w)") for n in sorted(namen, key=len, reverse=True) if len(n) >= 3 and n.lower() not in ("dirigent", "morph", "root", "user", "windows")]
        # ganze Titel und Sätze; kurze ("Word", "Rechner") verrieten nichts und träfen gewöhnliche Wörter des Berichts
        self.geheim = sorted({g.strip() for g in geheim if isinstance(g, str) and len(g.strip()) >= 8 and not g.startswith((TITEL, "Dirigent"))}, key=len, reverse=True)

    def __call__(self, text: str) -> str:
        t = str(text)
        for g in self.geheim:
            t = re.sub(re.escape(g), "[...]", t, flags=re.I)
        for muster, dafuer in self.MUSTER:
            t = muster.sub(dafuer, t)
        for n in self.namen:
            t = n.sub("[Name]", t)
        return " ".join(t.split())[:600]


def bericht(ergebnisse: list[Ergebnis], werte: list[tuple[str, str]], sauber, wann: dt.datetime, sekunden: float, gestoppt: bool = False) -> str:
    """Eine Seite Text: zuerst, was nicht geht."""
    zahl = {s: sum(e.stand == s for e in ergebnisse) for s in (GEHT, GEHT_NICHT, AUSGELASSEN)}
    zeilen = [T("kon.s.titel"), f"{wann:%d.%m.%Y %H:%M}, {sekunden:.0f} s" + (f", {T('kon.s.abgebrochen')}" if gestoppt else ""),
              T("kon.s.zahl", geht=zahl[GEHT], nicht=zahl[GEHT_NICHT], aus=zahl[AUSGELASSEN])]
    for stand in (GEHT_NICHT, GEHT, AUSGELASSEN):
        if not zahl[stand]:
            continue
        zeilen += ["", T(f"kon.s.kopf.{stand}")]
        for e in (e for e in ergebnisse if e.stand == stand):
            zeilen.append(f"- {T(f'kon.s.n.{e.name}')} [{e.name}], {e.sekunden:.1f} s: {sauber(e.text) or '-'}")
            if e.stelle:
                zeilen.append(f"    {T('kon.s.stelle')}: {sauber(e.stelle)}")
    zeilen += ["", T("kon.s.kopf.angaben"), *(f"- {name}: {sauber(wert)}" for name, wert in werte), "", T("kon.s.privat")]
    return "\n".join(zeilen) + "\n"


def schreibe(text: str, ordner: Path) -> Path:
    """Der neue Bericht; der letzte bleibt daneben liegen, damit man vergleichen kann. Lässt sich der Datenordner nicht beschreiben, kommt er in den
    Ordner für Zwischendateien: Gerade dann braucht man ihn."""
    import tempfile
    for wo in (ordner, Path(tempfile.gettempdir())):
        ziel = wo / BERICHT
        try:
            if ziel.exists():
                ziel.replace(wo / VORHER)
            ziel.write_text(text, encoding="utf-8")
            return ziel
        except OSError:
            continue
    raise OSError(T("kon.s.f.bericht"))


def schlusssatz(ergebnisse: list[Ergebnis], ziel: Path) -> str:
    schlecht = [T(f"kon.s.n.{e.name}") for e in ergebnisse if e.stand == GEHT_NICHT]
    aus = sum(e.stand == AUSGELASSEN for e in ergebnisse)
    if not schlecht:
        satz = T("kon.s.alles_gut") if not aus else T("kon.s.alles_gut_bis", n=aus) if aus > 1 else T("kon.s.alles_gut_bis_einer")
    elif len(schlecht) == 1:
        satz = T("kon.s.eines", was=schlecht[0])
    else:
        satz = T("kon.s.einige", n=len(schlecht), was=", ".join(schlecht[:4]) + (f" {T('kon.s.und_mehr')}" if len(schlecht) > 4 else ""))
    return f"{satz} {T('kon.s.liegt', datei=ziel.name) if ziel.parent.name == 'Dirigent' else T('kon.s.liegt_in', pfad=ziel)}"


# -- Vom Hauptprogramm ------------------------------------------------------------------------------------------------------------------
def pruef_dich(d, was: str = "los", sag=print) -> bool:
    """Fester Befehl "Prüf dich" (im Faden des Auftrags; "konsole": ohne Rückfrage am Schluss) und "Zeig den Prüfbericht". Wirft nie und gibt immer
    True: Claude hat damit nichts zu tun."""
    try:
        if was == "zeigen":
            _zeige_datei(d)
        else:
            _pruefe(d, sag, was != "konsole")
    except Exception as e:  # noqa: BLE001
        d.protokoll.schreibe("fehler", name="selbsttest", grund=repr(e)[:200], stelle=stelle(e))
        d.antwort(T("kon.s.kaputt", name=type(e).__name__))
    return True


def _pruefe(d, sag, fragen: bool) -> None:
    if d.w.vollbild_spiel():
        d.antwort(T("kon.s.spiel"))
        return
    u, start = Pruefstand(d), time.monotonic()
    geheim = _titel(d)
    d.protokoll.schreibe("selbsttest", art="anfang")
    u.ansage_t = time.monotonic()
    d.antwort(T("kon.s.anfang"))

    def zeige(i: int, n: int, name: str) -> None:
        satz = T("kon.s.schritt", i=i, n=n, name=T(f"kon.s.n.{name}"))
        if "fenster" in u._teile:
            u.fenster.hinweis(u._hinweis(satz))
        if time.monotonic() - u.ansage_t > ANSAGE_S:  # der erste Satz soll lesbar bleiben
            d.blase(satz)
    ergebnisse: list[Ergebnis] = []
    try:
        ergebnisse = Lauf(u, zeige=zeige).los()
    finally:
        ergebnisse.append(u.abbau())
    gestoppt = d.stopp.is_set()
    geheim |= _titel(d) | {str(s) for s in getattr(d.werkzeuge, "gesagt", ())}
    text = bericht(ergebnisse, angaben(d.k, d, u.fakten), Saeuberer(geheim), dt.datetime.now(), time.monotonic() - start, gestoppt)
    d.selbsttest, ziel = ergebnisse, schreibe(text, u.daten)
    schlecht = [e for e in ergebnisse if e.stand == GEHT_NICHT]
    d.protokoll.schreibe("selbsttest", art="ende", schlecht=[e.name for e in schlecht], **({"warum": {e.name: e.wort or kennwort(e.text) for e in schlecht}, "wo": {e.name: e.stelle for e in schlecht if e.stelle}} if schlecht else {}), gestoppt=gestoppt, sekunden=round(time.monotonic() - start, 1))
    for zeile in text.splitlines():  # auch in der App unter Protokoll zu lesen; was nicht geht, dort rot
        sag(("  ! " if any(zeile.startswith(f"- {T(f'kon.s.n.{e.name}')} [{e.name}]") for e in schlecht) else "  ") + zeile)
    sag(f"  {ziel}")
    if gestoppt:  # er wollte Ruhe: nur zeigen
        d.blase(T("kon.s.gestoppt", datei=ziel.name))
        return
    satz = schlusssatz(ergebnisse, ziel)
    if fragen:  # "ja" genügt, dann geht der Ordner auf
        d.alltag._biete(T("kon.s.befehl_zeigen"), f"{satz} {T('kon.s.oeffnen')}")
    else:
        d.antwort(satz)


def _titel(d) -> set[str]:
    try:
        return {f.titel for f in d.haende.fenster() if f.titel}
    except Exception:  # noqa: BLE001
        return set()


def _zeige_datei(d) -> None:
    """Den Ordner mit dem Bericht öffnen, die Datei darin ist gewählt."""
    ziel = konfigmodul.datenordner() / BERICHT
    if not ziel.is_file():
        d.alltag._biete("Prüf dich", T("kon.s.keiner"))
        return
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{ziel}"')  # explorer zerlegt seine Zeile selbst, eine Liste mit Anführungszeichen versteht er nicht
    d._zeig_nur(T("kon.s.offen", datei=ziel.name))


def an_der_konsole(d, sag=print) -> int:
    """`dirigent pruefen selbst` (englisch `check self`): dasselbe, ohne dass Morph schon läuft."""
    d.schirm_melden()
    threading.Thread(target=d.tasten, daemon=True).start()
    d.auftrag("", types.SimpleNamespace(art="pruefdich", teile=("konsole",)))
    while d.beschaeftigt() or d.mund.spricht.is_set():
        time.sleep(0.1)
    for weg in d.wege.values():  # auch der vorgewärmte Claude Code
        with contextlib.suppress(Exception):
            getattr(weg, "ende", lambda: None)()
    d.buehne.ende()
    return 1 if any(e.stand == GEHT_NICHT for e in getattr(d, "selbsttest", ())) else 0
