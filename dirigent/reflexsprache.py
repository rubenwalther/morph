"""Die Sprache der Reflexe: eine enge Auswahl von Python, hier selbst ausgerechnet. Claude schreibt darin, was zu schnell ist, um es jedes Mal zu überlegen.

Es läuft nie fremder Code. `ast` liest den Text nur; was erlaubt ist, wird Stück für Stück zu fertigen Funktionen dieser Datei zusammengesetzt, alles andere ist ein Fehler
mit Zeile, bevor irgendetwas läuft. Darum gibt es hier kein exec, kein eval, kein import, kein getattr auf Werte und keine Namen von Python. Was ein Programm tun kann, steht
ganz in drei Listen: BEFEHLE (rechnen), METHODEN (an Listen, Wörterbüchern und Text) und den Sinnen und Händen, die reflexe.py beim Start hineinreicht.

Werte sind Zahlen, Text, wahr oder falsch, None, Listen, Tupel, Wörterbücher und Bereiche (range), nie eine Funktion oder ein Objekt von Python. Grenzen je Bild (bis zum nächsten
warte): Schritte, Rechenzeit und neu belegter Platz; dazu, wie viel über die Bilder hinweg aufgehoben bleibt und wie viel Speicher Morph seit dem Start wirklich mehr braucht.

Damit "Stopp" wirkt, was es auch rechnet: Jede Zeile, jede Runde und jedes key= hat einen Preis nach dem, was darin steht (_preis), und was mit der Länge teurer wird, zahlt nach Länge. So sieht er
spätestens nach STUECK Schritten nach. Was Python an einem Stück rechnet, hält sogar den Faden an, der auf Stopp achtet: Darum ist es vorher begrenzt (riesige Zahlen, lange Folgen, lange Texte beim Ordnen).
Zu einem Sinn oder einer Hand geht nur eine geprüfte Kopie, und zurück auch (_kopie).
"""
from __future__ import annotations

import ast
import io
import math
import os
import re
import sys
import time
import tokenize
from itertools import islice

ZEICHEN, ZEILEN, WOERTER, TIEFE = 14000, 500, 2000, 14  # Quelltext: Zeichen, Zeilen, Wörter je Anweisung, Klammern ineinander
GROSS = 2 ** 53  # grösser wird keine Zahl
LANG, TEXT = 20000, 2000  # so viele Einträge hat eine Folge, so viele Zeichen ein Text
KURZ, ORDNET = 40, 16  # so lang ist ein Text in einem Tupel höchstens, das er sucht, ordnet oder als Schlüssel nimmt; so viele Einträge hat eines, das er der Grösse nach ordnet
TIEF = 40  # so oft ruft sich eine Funktion höchstens selbst
ANGABEN, LUFT = 12, 300  # so viele Angaben hat eine Funktion; so viele Aufrufe tief darf jeder Sinn und jede Hand noch gehen
STUECK = 1500  # nach so vielen Schritten sieht er nach: anhalten? Zeit um?
SCHRITTE, ZEIT_S, PLATZ, BLEIBT = 24_000_000, 1.5, 3_000_000, 300_000  # je Bild; bleibt: was am Ende eines Bildes noch aufgehoben ist
HAELT, JE_EINHEIT, MISST_S = 250_000_000, 128, 0.02  # so viel mehr Speicher als am Anfang; so viele Byte braucht eine Einheit PLATZ höchstens; so oft misst er


class Fehler(Exception):
    """Etwas im Programm stimmt nicht. Ein Satz für Claude, mit der Zeile."""

    def __init__(self, text: str, zeile: int = 0):
        super().__init__(text)
        self.text, self.zeile = text, zeile

    def __str__(self) -> str:
        return f"Zeile {self.zeile}: {self.text}" if self.zeile else self.text


class Grenze(Fehler):
    """Zu viel gerechnet, zu viel aufgehoben, zu tief: Das wird im nächsten Bild nicht besser."""


class Mehrere(Fehler):
    """Alles, was an einem Text nicht geht, auf einmal: Sonst kostete jeder Fehler eine Runde."""

    def __init__(self, fehler: list[Fehler]):
        self.alle = fehler
        super().__init__("; ".join(str(f) for f in fehler[:8]) + (f"; und {len(fehler) - 8} weitere" if len(fehler) > 8 else ""))


class _Leer:
    __slots__ = ()


LEER = _Leer()  # ein Name, dem noch nichts zugewiesen ist
ZAHL = frozenset({int, float, bool})
EINFACH = frozenset({int, float, bool, str, type(None)})
FOLGE = frozenset({list, tuple})
ABBRUCH, WEITER, ZURUECK = 1, 2, 3
_VON_PYTHON = (TypeError, ValueError, IndexError, KeyError, ZeroDivisionError, OverflowError, RecursionError, MemoryError, AttributeError)
_FORMAT = re.compile(r"\.\d{1,2}f|0?\d{1,2}d?")
_ART = {int: "eine Zahl", float: "eine Zahl", bool: "True/False", str: "Text", type(None): "None", list: "eine Liste", tuple: "ein Tupel", dict: "ein Wörterbuch", range: "ein Bereich"}


def _art(w) -> str:
    return _ART.get(type(w), "etwas ohne Wert")


# -- Grenzen und Werte -------------------------------------------------------------------------------------------------------------------------
def _speicher_leser():
    """Gibt f() -> Byte, die nur diesem Prozess gehören."""
    if sys.platform != "win32":
        seite = os.sysconf("SC_PAGE_SIZE")

        def lies():
            with open("/proc/self/statm", "rb") as f:
                teile = f.read().split()
            return (int(teile[1]) - int(teile[2])) * seite
        return lies
    import ctypes as C

    class STAND(C.Structure):  # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", C.c_uint32), ("PageFaultCount", C.c_uint32)] + [(n, C.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]
    k = C.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.argtypes, k.GetCurrentProcess.restype = [], C.c_void_p
    k.K32GetProcessMemoryInfo.argtypes, k.K32GetProcessMemoryInfo.restype = [C.c_void_p, C.POINTER(STAND), C.c_uint32], C.c_int
    ich = k.GetCurrentProcess()

    def lies():
        z = STAND()
        z.cb = C.sizeof(STAND)
        return int(z.PrivateUsage) if k.K32GetProcessMemoryInfo(ich, C.byref(z), z.cb) else None
    return lies


_leser = None


def speicher_jetzt() -> int | None:
    """Wie viel Speicher braucht Morph gerade? None: Das lässt sich hier nicht lesen, dann gelten nur PLATZ und BLEIBT."""
    global _leser
    try:
        _leser = _leser or _speicher_leser()
        return _leser() or None
    except (MemoryError, RecursionError):  # das war das Programm, nicht Windows
        raise
    except Exception:
        return None


class _Zaehler:
    """Was ein laufendes Programm noch darf. z[0]: Schritte bis zum nächsten Blick auf die Uhr."""

    def __init__(self):
        self.z, self.rahmen = [0], []  # rahmen: die Namen jeder Funktion, die gerade läuft
        self.halt, self.uhr = (lambda: None), time.perf_counter
        self.beginne()

    def beginne(self, halt=lambda: None, uhr=time.perf_counter) -> None:
        self.halt, self.uhr, self.z[0] = halt, uhr, STUECK
        self.rahmen.clear()
        self.bilder, self.gesamt, self.laengstes, self.draussen = 0, 0, 0.0, None
        self.platz, self.belegt_davor, self.gemessen_um, self.anfang = PLATZ, 0, time.perf_counter(), speicher_jetzt()
        self.neues_bild()

    def neues_bild(self) -> None:
        jetzt = self.uhr()
        if self.bilder:
            self.laengstes = max(self.laengstes, (jetzt if self.draussen is None else self.draussen) - self.seit)  # draussen: seit wann er wartet statt rechnet
        self.belegt_davor += PLATZ - self.platz
        self.bilder, self.schritte, self.platz, self.seit = self.bilder + 1, 0, PLATZ, jetzt

    def puls(self) -> None:
        """Alle STUECK Schritte und vor jedem Sinn und jeder Hand. Dazwischen liegt höchstens rund eine Tausendstelsekunde, beim Teuersten ein paar Hundertstel."""
        n = STUECK - self.z[0]
        self.schritte, self.gesamt, self.z[0] = self.schritte + n, self.gesamt + n, STUECK
        self.halt()  # wirft, wenn er anhalten soll
        self.miss()
        if self.schritte > SCHRITTE:
            raise Grenze(f"mehr als {SCHRITTE} Schritte ohne warte(): eine Schleife, die nicht endet, oder zu viel gerechnet")
        if self.uhr() - self.seit > ZEIT_S:
            raise Grenze(f"rechnet länger als {ZEIT_S} s ohne warte(): eine Schleife, die nicht endet, oder zu viel gerechnet")

    def miss(self) -> None:
        """Was braucht Morph wirklich mehr als am Anfang? PLATZ zählt nur Einträge, und was in einer Funktion oder mitten in einem Ausdruck liegt, sieht sonst niemand. Mehr, als das Programm je belegt haben
        kann, war es nicht (dann lud Morph selbst etwas), und gibt Morph etwas her, gilt der neue Stand."""
        jetzt = time.perf_counter()
        if self.anfang is None or jetzt - self.gemessen_um < MISST_S:
            return
        self.gemessen_um, m = jetzt, speicher_jetzt()
        if m is None:
            return
        self.anfang = min(m, max(self.anfang, m - (self.belegt_davor + PLATZ - self.platz) * JE_EINHEIT))
        if m - self.anfang > HAELT:
            raise Grenze(f"das Programm hält zu viel im Speicher (über {HAELT // 1_000_000} MB): alte Einträge wegwerfen, weniger kopieren")

    def kostet(self, n: int) -> None:
        self.z[0] -= n
        if self.z[0] < 0:
            self.puls()

    def belegt(self, n: int) -> None:
        self.platz -= n + 4
        if self.platz < 0:
            raise Grenze("zu viel Speicher in einem Bild: weniger kopieren")


def _zahl_ok(c):
    if -GROSS < c < GROSS:
        return c
    raise Fehler("die Zahl wird zu gross")


def _gross(t: str) -> int:
    """So viel Platz belegt ein Text: Ein Bild wie 😀 braucht vier Byte je Zeichen."""
    return len(t) >> 3 if t.isascii() else len(t) >> 1


def _neu(c, zaehler: _Zaehler):
    """Ein Ergebnis, das eben entstand: nur erlaubte Arten, nie zu lang."""
    art = type(c)
    if art is int or art is float:
        return _zahl_ok(c)
    if art is bool or c is None:
        return c
    if art is str:
        if len(c) > TEXT:
            raise Fehler(f"Text länger als {TEXT} Zeichen")
        zaehler.belegt(_gross(c))
        return c
    if art in FOLGE or art is dict:
        if len(c) > LANG:
            raise Fehler(f"mehr als {LANG} Einträge")
        zaehler.belegt(len(c))
        return c
    raise Fehler("das ergibt keinen Wert, mit dem man hier rechnen kann")


def _flach(w) -> bool:
    """Zahl, Text oder ein kurzes Tupel davon, mit kurzen Texten: Damit ist jeder Vergleich sofort fertig, womit auch immer. Mit langen wäre er es nicht, und beim Ordnen kommen 300000 davon an einem Stück."""
    return type(w) in EINFACH or type(w) in FOLGE and len(w) <= 64 and all(type(x) in EINFACH and (type(x) is not str or len(x) <= KURZ) for x in w)


def _schlicht(w) -> bool:
    """Eine Folge nur aus Zahlen und Text, wie lang auch immer: Zweimal davon vergleicht Python in einem Zug."""
    return type(w) in FOLGE and EINFACH.issuperset(map(type, w))


def _gleich(a, b, zaehler: _Zaehler, tief: int = 0) -> bool:
    if type(a) in EINFACH or type(b) in EINFACH or type(a) is range:
        return a == b
    if type(a) is not type(b) or len(a) != len(b):
        return False
    zaehler.kostet(1 + (len(a) >> 3))
    if _schlicht(a) or _schlicht(b):
        return a == b
    if tief > 6:
        raise Fehler("zu tief verschachtelt zum Vergleichen")
    if type(a) is dict:
        return all(_da(k, b, zaehler) and _gleich(v, b[k], zaehler, tief + 1) for k, v in a.items())
    return all(_gleich(x, y, zaehler, tief + 1) for x, y in zip(a, b))


def _reihe(w):
    """Zum Ordnen und Vergleichen mit < und >: nur Zahlen, kurzer Text oder kurze flache Folgen davon."""
    art = type(w)
    if art in ZAHL or art is str and len(w) <= 200 or art in FOLGE and len(w) <= ORDNET and _flach(w):
        return w
    if art is str or art in FOLGE and _schlicht(w):
        raise Fehler(f"der Grösse nach ordnen geht nur mit kurzem Text (bis 200 Zeichen) und kurzen Folgen (bis {ORDNET} Einträge, Text darin bis {KURZ} Zeichen)")
    raise Fehler(f"{_art(w)} lässt sich nicht der Grösse nach ordnen")


def _alle_reihe(dinge, zaehler: _Zaehler):
    """Dasselbe für eine ganze Folge. Nur Zahlen: sofort."""
    if type(dinge) is range or ZAHL.issuperset(map(type, dinge)):
        return dinge
    aus = []
    for x in dinge:
        zaehler.kostet(3)
        aus.append(_reihe(x))
    return aus


def _schluessel(w):
    if type(w) in EINFACH or type(w) is tuple and _flach(w):
        return w
    raise Fehler(f"{_art(w)} geht nicht als Schlüssel eines Wörterbuchs" + (f" (höchstens 64 Einträge, Text darin bis {KURZ} Zeichen)" if type(w) is tuple and _schlicht(w) else ""))


def _such(w, buch: dict, zaehler: _Zaehler):
    """Der Schlüssel, und was das Suchen kosten kann: Tupel lassen sich so wählen, dass alle auf demselben Platz landen (-1 und -2 sind für Python dort dasselbe). Dann sucht er jedes Mal alles ab."""
    if type(w) is tuple:
        zaehler.kostet(1 + (len(buch) >> 7))
    return _schluessel(w)


def _da(k, buch: dict, zaehler: _Zaehler) -> bool:
    return _such(k, buch, zaehler) in buch


def _dinge(w, zaehler: _Zaehler, lang: int = LANG):
    """Alles, worüber man laufen kann, höchstens lang Einträge, und schon gezählt."""
    art = type(w)
    if art in FOLGE or art is range or art is str or art is dict:
        if len(w) > lang:
            raise Fehler(f"mehr als {lang} Einträge")
        zaehler.kostet(len(w) >> 3)
        return list(w) if art is dict else w
    raise Fehler(f"{_art(w)} hat keine Einträge")


def _enthaelt(a, b, zaehler: _Zaehler) -> bool:
    art = type(b)
    if art is dict:
        return _da(a, b, zaehler)
    if art is range:
        return type(a) in (int, bool) and a in b
    if art is str:
        if type(a) is not str:
            raise Fehler("in einem Text steht nur Text")
        zaehler.kostet(len(a) * len(b) >> 9)
        return a in b
    if art not in FOLGE:
        raise Fehler(f"{_art(b)} hat keine Einträge")
    if not _flach(a):
        raise Fehler("in sucht nur Zahlen, Text oder kurze Tupel davon")
    zaehler.kostet(len(b) >> 2)
    return a in b


def _an_stelle(a, i, zaehler: _Zaehler):
    art = type(a)
    if art is list or art is tuple or art is str:
        if type(i) is int:
            return a[i]
        raise Fehler(f"eine Stelle ist eine ganze Zahl, nicht {_art(i)}")
    if art is dict:
        i = _such(i, a, zaehler)
        if i not in a:
            raise Fehler(f"das Wörterbuch hat den Schlüssel {_kurz(i)} nicht")
        return a[i]
    raise Fehler(f"{_art(a)} hat keine Stellen")


def _setze_stelle(a, i, w, zaehler: _Zaehler) -> None:
    if type(a) is list:
        if type(i) is not int:
            raise Fehler(f"eine Stelle ist eine ganze Zahl, nicht {_art(i)}")
        a[i] = w
    elif type(a) is dict:
        if len(a) >= LANG:
            raise Fehler(f"mehr als {LANG} Einträge")
        zaehler.belegt(4)
        a[_such(i, a, zaehler)] = w
    else:
        raise Fehler(f"{_art(a)} lässt sich nicht ändern")


def _kurz(w, rest: int = 160, tief: int = 0) -> str:
    """Ein Wert als kurzer Text für notiz() und Fehler, nie mit repr."""
    art = type(w)
    if art is float:
        return f"{w:.4g}"
    if art is str:
        return "'" + w[:60].replace("\n", " ") + "'"
    if art in EINFACH:
        return str(w)
    if art is range:
        return f"range({w.start}, {w.stop})"
    if art in FOLGE or art is dict:
        aus = []
        for x in islice(w.items(), 40) if art is dict else w[:40]:
            if rest <= 0 or tief > 3:
                aus.append("...")
                break
            aus.append(_kurz(x[0], rest, tief + 1) + ": " + _kurz(x[1], rest, tief + 1) if art is dict else _kurz(x, rest, tief + 1))
            rest -= len(aus[-1]) + 2
        return ("{%s}" if art is dict else "(%s)" if art is tuple else "[%s]") % ", ".join(aus)
    return "?"


kurz = _kurz


def _kopie(w, zaehler: _Zaehler, wo: str, tief: int = 0):
    """Was zu einem Sinn oder einer Hand geht oder von dort kommt: nur erlaubte Arten bis ins Innerste, keine zu grosse Zahl, und nie dieselbe Liste. Sonst änderte das Programm nachträglich, was eine Hand schon
    geprüft hat, oder einen Sinn von innen."""
    art = type(w)
    if art in EINFACH or art is range:
        return _neu(w, zaehler) if art is not range else w
    if art not in FOLGE and art is not dict:
        raise Fehler(f"{wo}: das ergibt keinen Wert, mit dem man hier rechnen kann")
    if tief > 6 or len(w) > LANG:
        raise Fehler(f"{wo}: " + ("zu tief verschachtelt" if tief > 6 else f"mehr als {LANG} Einträge"))
    zaehler.kostet(1 + (len(w) >> 3))
    if art is dict:
        zaehler.belegt(8 * len(w))
        return {_schluessel(_kopie(k, zaehler, wo, tief + 1)): _kopie(x, zaehler, wo, tief + 1) for k, x in w.items()}
    if w and set(map(type, w)) == {int} and -GROSS < min(w) and max(w) < GROSS:  # eine Reihe eines Rasters: in einem Zug
        zaehler.belegt(len(w))
        return w if art is tuple else w[:]
    zaehler.belegt(len(w))
    aus = [_kopie(x, zaehler, wo, tief + 1) for x in w]
    return tuple(aus) if art is tuple else aus


def gemessen(werte, hoechstens: int = BLEIBT, kostet=lambda n: None) -> int:
    """Wie viel Platz belegen diese Werte zusammen? Jede Folge zählt einmal, auch wenn sie an vielen Stellen steckt. Hört auf, sobald es zu viel ist. kostet: Auch dabei wirkt Stopp."""
    gesehen, offen, n = set(), [werte], 0
    while offen:
        w = offen.pop()
        art = type(w)
        if art is str:
            n += _gross(w)
        if art not in FOLGE and art is not dict or id(w) in gesehen:
            continue
        gesehen.add(id(w))
        n += len(w) + 4
        if n > hoechstens:
            return n
        kostet(3 + (len(w) >> 2))
        for teil in (w, w.values()) if art is dict else (w,):
            if not ZAHL.issuperset(map(type, teil)):  # nur Zahlen: nichts weiter darin
                offen.extend(x for x in teil if type(x) not in ZAHL)
    return n


# -- Rechnen: die Befehle, die es immer gibt -----------------------------------------------------------------------------------------------------
def _runde(zaehler, x, n=None):
    if type(x) not in ZAHL or n is not None and (type(n) is not int or not 0 <= n <= 9):
        raise Fehler("round braucht eine Zahl und höchstens neun Stellen")
    return round(x) if n is None else round(x, n)


def _int(zaehler, x=0):
    if type(x) is str and len(x) <= 20:
        try:
            return _zahl_ok(int(x.strip()))
        except ValueError:
            raise Fehler("dieser Text ist keine ganze Zahl") from None
    if type(x) not in ZAHL:
        raise Fehler(f"int braucht eine Zahl, nicht {_art(x)}")
    return int(x)


def _float(zaehler, x=0.0):
    if type(x) not in ZAHL and not (type(x) is str and len(x) <= 30):
        raise Fehler(f"float braucht eine Zahl, nicht {_art(x)}")
    try:
        return _zahl_ok(float(x))
    except ValueError:
        raise Fehler("dieser Text ist keine Zahl") from None


def _str(zaehler, x=""):
    return str(x) if type(x) in EINFACH else kurz(x, 600)


def _range(zaehler, a, b=None, schritt=1):
    if any(type(x) not in (int, bool) for x in (a, schritt)) or b is not None and type(b) not in (int, bool):
        raise Fehler("range braucht ganze Zahlen")
    return range(a) if b is None else range(a, b, schritt)


def _aus(werte, zaehler):
    if len(werte) == 1:
        return _dinge(werte[0], zaehler)
    return werte


def _groesster(zaehler, *werte):
    dinge = _aus(werte, zaehler)
    return max(_alle_reihe(dinge, zaehler))


def _kleinster(zaehler, *werte):
    dinge = _aus(werte, zaehler)
    return min(_alle_reihe(dinge, zaehler))


def _summe(zaehler, w, start=0):
    if type(start) not in ZAHL:
        raise Fehler("sum zählt nur Zahlen zusammen")
    for x in _dinge(w, zaehler):
        if type(x) not in ZAHL:
            raise Fehler(f"sum zählt nur Zahlen zusammen, darin ist {_art(x)}")
        start += x
    return start


def _abs(zaehler, x):
    if type(x) not in ZAHL:
        raise Fehler(f"abs braucht eine Zahl, nicht {_art(x)}")
    return abs(x)


def _len(zaehler, w):
    if type(w) in EINFACH and type(w) is not str:
        raise Fehler(f"{_art(w)} hat keine Länge")
    return len(w)


def _wurzel(zaehler, x):
    if type(x) not in ZAHL or x < 0:
        raise Fehler("sqrt braucht eine Zahl ab 0")
    return x ** 0.5


def _rechnung(tut, stellen: int):
    """Eine Rechnung aus math: nur mit gewöhnlichen Zahlen, und was sie nicht kann, ist ein Fehler im Programm."""
    def rechne(zaehler, *x):
        if any(type(v) not in ZAHL for v in x):
            raise Fehler("das rechnet nur mit Zahlen")
        aus = tut(*x)
        if type(aus) is int and abs(aus) > GROSS:
            raise Fehler("die Zahl wird zu gross")
        return aus
    return rechne, stellen, stellen


def _nummern(zaehler, w, start=0):
    dinge, start = _dinge(w, zaehler), _int(zaehler, start)
    _zahl_ok(start + len(dinge))
    zaehler.belegt(12 * len(dinge))  # je Eintrag ein Paar und eine Zahl
    return list(enumerate(dinge, start))


def _reissverschluss(zaehler, *w):
    folgen = [_dinge(x, zaehler) for x in w]
    zaehler.belegt((len(w) * 5 + 6) * min(map(len, folgen)))
    return list(zip(*folgen))


def _paare(zaehler, d):
    zaehler.belegt(8 * len(d))
    return list(d.items())


# Name -> (Funktion mit dem Zähler vorn, wie viele Angaben mindestens und höchstens)
BEFEHLE = {
    "len": (_len, 1, 1), "abs": (_abs, 1, 1), "min": (_kleinster, 1, 9), "max": (_groesster, 1, 9), "sum": (_summe, 1, 2), "round": (_runde, 1, 2), "int": (_int, 0, 1), "float": (_float, 0, 1), "str": (_str, 0, 1),
    "bool": (lambda zaehler, x=False: bool(x), 0, 1), "range": (_range, 1, 3), "sqrt": (_wurzel, 1, 1),
    "list": (lambda zaehler, w=(): list(_dinge(w, zaehler)), 0, 1), "tuple": (lambda zaehler, w=(): tuple(_dinge(w, zaehler)), 0, 1),
    "dict": (lambda zaehler: {}, 0, 0),
    "floor": _rechnung(math.floor, 1), "ceil": _rechnung(math.ceil, 1), "hypot": _rechnung(math.hypot, 2), "atan2": _rechnung(math.atan2, 2), "sin": _rechnung(math.sin, 1), "cos": _rechnung(math.cos, 1),
    "sorted": (lambda zaehler, w, verkehrt=False: sorted(_alle_reihe(_dinge(w, zaehler), zaehler), reverse=verkehrt is True), 1, 1),
    "reversed": (lambda zaehler, w: list(_dinge(w, zaehler))[::-1], 1, 1),
    "enumerate": (_nummern, 1, 2),
    "zip": (_reissverschluss, 1, 4),
    "any": (lambda zaehler, w: any(_dinge(w, zaehler)), 1, 1), "all": (lambda zaehler, w: all(_dinge(w, zaehler)), 1, 1),
}


def _dazu(zaehler, liste, w):
    if len(liste) >= LANG:
        raise Fehler(f"mehr als {LANG} Einträge")
    zaehler.belegt(-3)  # genau einer
    liste.append(w)


def _verlaengere(zaehler, liste, w):
    dinge = list(_dinge(w, zaehler))
    if len(liste) + len(dinge) > LANG:
        raise Fehler(f"mehr als {LANG} Einträge")
    zaehler.belegt(len(dinge))
    liste.extend(dinge)


def _dazwischen(zaehler, liste, i, w):
    if type(i) is not int or len(liste) >= LANG:
        raise Fehler("insert braucht eine Stelle, und es passen höchstens 20000 Einträge hinein")
    zaehler.kostet(len(liste) >> 5)
    zaehler.belegt(-3)
    liste.insert(i, w)


def _heraus(zaehler, liste, i=-1):
    if type(i) is not int or not liste:
        raise Fehler("pop braucht eine Stelle in einer Liste, die nicht leer ist")
    zaehler.kostet(len(liste) >> 5)
    return liste.pop(i)


def _wo(zaehler, folge, w):
    if not _enthaelt(w, folge, zaehler):
        raise Fehler("index: Das steht nicht darin")
    return folge.index(w)


def _wie_oft(zaehler, folge, w):
    if type(folge) is str and type(w) is not str or not _flach(w):
        raise Fehler("count zählt nur Zahlen, Text oder kurze Tupel davon")
    zaehler.kostet(len(folge) * len(w) >> 9 if type(folge) is str else len(folge) >> 2)
    return folge.count(w)


def _teile(zaehler, t, an=None):
    if an is not None and (type(an) is not str or not an):
        raise Fehler("split braucht einen Text")
    zaehler.kostet(len(t) * len(an or "") >> 9)
    aus = t.split(an)
    zaehler.belegt(7 * len(aus))
    return aus


def _verbunden(zaehler, dazwischen, w):
    dinge = [x if type(x) is str else str(x) for x in _dinge(w, zaehler) if type(x) in EINFACH]
    lang = sum(map(len, dinge)) + len(dazwischen) * len(dinge)
    if lang > TEXT:
        raise Fehler(f"join: Der Text wäre länger als {TEXT} Zeichen")
    zaehler.belegt(lang >> 3)
    return dazwischen.join(dinge)


def _textprobe(zaehler, t, w):
    if type(w) is not str:
        raise Fehler("hier braucht es Text")
    return w


# (Art, Name) -> (Funktion, mindestens, höchstens). Mehr "Attribute" gibt es nicht; sie gehen nur als Aufruf und nur an genau dieser Art
METHODEN = {
    (list, "append"): (_dazu, 1, 1), (list, "extend"): (_verlaengere, 1, 1), (list, "insert"): (_dazwischen, 2, 2), (list, "pop"): (_heraus, 0, 1), (list, "copy"): (lambda zaehler, w: w[:], 0, 0),
    (list, "index"): (_wo, 1, 1), (tuple, "index"): (_wo, 1, 1), (list, "count"): (_wie_oft, 1, 1), (tuple, "count"): (_wie_oft, 1, 1), (str, "count"): (_wie_oft, 1, 1),
    (dict, "get"): (lambda zaehler, d, k, sonst=None: d.get(_such(k, d, zaehler), sonst), 1, 2), (dict, "items"): (_paare, 0, 0),
    (dict, "keys"): (lambda zaehler, d: list(d), 0, 0), (dict, "values"): (lambda zaehler, d: list(d.values()), 0, 0),
    (str, "lower"): (lambda zaehler, t: t.lower(), 0, 0), (str, "join"): (_verbunden, 1, 1), (str, "strip"): (lambda zaehler, t: t.strip(), 0, 0), (str, "split"): (_teile, 0, 1), (str, "isdigit"): (lambda zaehler, t: t.isdigit(), 0, 0),
    (str, "startswith"): (lambda zaehler, t, w: t.startswith(_textprobe(zaehler, t, w)), 1, 1), (str, "endswith"): (lambda zaehler, t, w: t.endswith(_textprobe(zaehler, t, w)), 1, 1),
}
METHODEN_NAMEN = frozenset(n for _, n in METHODEN)


# -- vom Text zu fertigen Funktionen ----------------------------------------------------------------------------------------------------------------
def _vorher(quelle: str) -> None:
    """Vor `ast`: nichts, woran sich das Lesen selbst verschluckt (tausend Klammern, ein Ausdruck ohne Ende)."""
    if not isinstance(quelle, str) or not quelle.strip():
        raise Fehler("das Programm ist leer")
    if len(quelle) > ZEICHEN or quelle.count("\n") > ZEILEN:
        raise Fehler(f"das Programm ist zu lang (höchstens {ZEICHEN} Zeichen und {ZEILEN} Zeilen)")
    if "\0" in quelle or "\f" in quelle or "\\\n" in quelle:
        raise Fehler("Zeichen, die hier nicht vorkommen dürfen")
    tief = worte = schwer = reihe = sonst = ein = 0
    try:
        for t in tokenize.generate_tokens(io.StringIO(quelle).readline):
            if t.type == tokenize.NEWLINE:
                worte = schwer = reihe = 0
                continue
            if t.type in (tokenize.INDENT, tokenize.DEDENT):
                ein += 1 if t.type == tokenize.INDENT else -1
                if ein > TIEFE:
                    raise Fehler("zu tief eingerückt: in Funktionen aufteilen", t.start[0])
                continue
            if t.type in (tokenize.NL, tokenize.COMMENT):
                continue
            worte += 1
            wort = t.string if t.type in (tokenize.OP, tokenize.NAME) else ""  # nicht, was in einem f"..." steht: Dort ist eine Klammer nur ein Zeichen
            tief += (wort in ("(", "[", "{")) - (wort in (")", "]", "}"))
            schwer += wort in ("**", "not", "lambda", "else", "~", ":=")
            reihe = reihe + 1 if wort in ("-", "+", "~") else 0
            sonst += wort == "elif"
            if tief > TIEFE or worte > WOERTER or schwer > 40 or reihe > 3 or sonst > 80:
                raise Fehler("zu verschachtelt oder zu lang für eine Anweisung: aufteilen", t.start[0])
    except (tokenize.TokenError, SyntaxError, ValueError, MemoryError) as e:
        zeile = getattr(e, "lineno", None) or (e.args[1][0] if len(e.args) > 1 and isinstance(e.args[1], tuple) and e.args[1] else 0)
        raise Fehler("so ist es kein Python (Klammer, Einrückung oder Anführungszeichen?)", zeile if isinstance(zeile, int) else 0) from None


_GIBT_ES_NICHT = {
    ast.Import: "import (zeit, warte, sqrt, hypot, sin, cos, atan2 sind schon da; Zufall nicht)", ast.ImportFrom: "import (zeit, warte, sqrt, hypot, sin, cos, atan2 sind schon da; Zufall nicht)", ast.ClassDef: "class", ast.Try: "try (vorher fragen: if f: ...)", ast.With: "with", ast.Raise: "raise", ast.Assert: "assert", ast.Delete: "del", ast.Lambda: "lambda (ausser als key= in min, max, sorted)",
    ast.Await: "await", ast.Yield: "yield", ast.YieldFrom: "yield", ast.Nonlocal: "nonlocal", ast.Set: "Mengen (eine Liste oder ein Wörterbuch nehmen)", ast.SetComp: "Mengen (eine Liste oder ein Wörterbuch nehmen)",
    ast.DictComp: "Wörterbücher in einer Zeile (mit einer Schleife füllen)", ast.Starred: "der Stern vor einem Namen", ast.NamedExpr: ":=", ast.AsyncFunctionDef: "async", ast.AsyncFor: "async", ast.AsyncWith: "async", ast.Match: "match",
    ast.AnnAssign: "Typen an Namen", ast.TryStar: "try"}


_STATTDESSEN = {"set": "eine Liste oder ein Wörterbuch", "tan": "sin und cos", "input": "text(feld)", "open": "notiz(...)", "map": "[... for x in ...]", "filter": "[x for x in ... if ...]", "divmod": "// und %", "pow": "**", "exit": "ende()", "quit": "ende()", "time": "zeit()"}


class _Gewohnheiten(ast.NodeTransformer):
    """Was Claude aus Gewohnheit schreibt und hier dasselbe nur anders heisst (24.12.2026: Jedes dritte Programm scheiterte daran). Es ändert nur den gelesenen Text; ausgeführt wird weiterhin nur, was es hier gibt."""
    MODULE = frozenset({"time", "math"})
    ZEITEN = frozenset({"time", "perf_counter", "monotonic"})

    def __init__(self, selbst=frozenset()):
        self.selbst = selbst  # so nennt das Programm selbst etwas: Das bleibt, wie es dasteht

    @staticmethod
    def _ruf(alt, name: str, args: list):
        return ast.copy_location(ast.Call(ast.copy_location(ast.Name(name, ast.Load()), alt), args, []), alt)

    def visit_Import(self, k):
        return ast.copy_location(ast.Pass(), k) if all(a.name in self.MODULE and a.asname is None for a in k.names) else k

    def visit_ImportFrom(self, k):
        return ast.copy_location(ast.Pass(), k) if k.module in self.MODULE and all(a.asname is None for a in k.names) else k

    def visit_Attribute(self, k):
        if isinstance(k.value, ast.Name) and k.value.id == "math" and k.attr in ("pi", "inf"):
            return ast.copy_location(ast.Constant(math.pi if k.attr == "pi" else 1e12), k)
        return self.generic_visit(k)

    def visit_Set(self, k):
        self.generic_visit(k)
        return ast.copy_location(ast.List(k.elts, ast.Load()), k)

    def visit_If(self, k):
        """if x := finde(...): zuerst zuweisen, dann fragen."""
        self.generic_visit(k)
        if isinstance(k.test, ast.NamedExpr):
            name, wert = k.test.target, k.test.value
            k.test = ast.copy_location(ast.Name(name.id, ast.Load()), name)
            return [ast.copy_location(ast.Assign([ast.copy_location(ast.Name(name.id, ast.Store()), name)], wert), k), k]
        return k

    def visit_Call(self, k):
        self.generic_visit(k)
        f = k.func
        if isinstance(f, ast.Name) and f.id in self.selbst or isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.selbst:
            return k
        modul, name = (f.value.id, f.attr) if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.MODULE else ("", f.id if isinstance(f, ast.Name) else "")
        if name == "print":
            return self._ruf(k, "notiz", [k.args[0] if len(k.args) == 1 else ast.copy_location(ast.Tuple(list(k.args), ast.Load()), k)] if k.args else [ast.copy_location(ast.Constant(""), k)])
        if name == "sleep" and len(k.args) == 1:
            return self._ruf(k, "warte", k.args)
        if modul == "time" and name in self.ZEITEN and not k.args:
            return self._ruf(k, "zeit", [])
        if modul == "math":
            return self._ruf(k, name, k.args)
        return k


def _preis(*knoten) -> int:
    """Was es kostet, das einmal auszurechnen: ein Schritt, und einer mehr je vier Teile. Steht beim Lesen fest, darum kostet das Zählen beim Laufen nichts."""
    return 1 + sum(1 for k in knoten for _ in ast.walk(k)) // 4


def _eigenes(k) -> tuple:
    """Was eine Anweisung selbst rechnet. Ihr Rumpf zahlt für sich, bei jedem Durchgang."""
    return (k.test,) if isinstance(k, (ast.If, ast.While)) else (k.iter,) if isinstance(k, ast.For) else (k,)


class _Rahmen:
    """Die Namen einer Funktion (oder des Hauptteils), jeder mit seinem Platz."""

    def __init__(self, haupt: bool):
        self.haupt, self.platz, self.n, self.innen = haupt, {}, 1, []  # Platz 0 ist der Rückgabewert; innen: Namen einer Aufzählung, gelten nur darin
        self.schleife = 0

    def neu(self, name: str) -> int:
        self.platz.setdefault(name, self.n)
        self.n = max(self.n, self.platz[name] + 1)
        return self.platz[name]

    def geheim(self) -> int:
        self.n += 1
        return self.n - 1


class Programm:
    """Ein gelesenes Programm. `eigene`: Name -> Angaben der Sinne und Hände, etwa {"klick": ("x", "y?")}; ? heisst: darf fehlen."""

    def __init__(self, quelle: str, eigene: dict[str, tuple[str, ...]] | None = None, worte=()):
        """worte: Namen, die auch ohne Anführungszeichen gelten und dann für sich selbst stehen, etwa die Felder: klick(datei) meint klick("datei"). So schreibt es Claude gern."""
        self.quelle, self.eigene, self.worte = quelle, dict(eigene or {}), frozenset(worte)
        self.zaehler, self.welt, self.global_ = _Zaehler(), {}, []
        self.durchgaenge = 0  # so oft lief die äusserste while-Schleife ohne Fehler durch
        self.verzeih, self._in_schleife = None, False  # verzeih(Fehler) -> True: Dieses Bild fällt aus, das Programm geht weiter; nur in der äussersten while-Schleife
        self.fehler: list[Fehler] = []
        self.funktionen: dict[str, dict] = {}
        self.benutzt: set[str] = set()  # diese Sinne und Hände kommen darin vor
        self.texte: dict[str, list[str]] = {}  # welche festen Texte bekommt ein Sinn oder eine Hand als erste Angabe? (sitzt("Speichern"), raster("feld"))
        _vorher(quelle)
        try:
            baum = ast.parse(quelle)
            baum = _Gewohnheiten({k.name for k in ast.walk(baum) if isinstance(k, ast.FunctionDef)} | {k.id for k in ast.walk(baum) if isinstance(k, ast.Name) and isinstance(k.ctx, ast.Store)}).visit(baum)
            self._lies(baum)
        except Fehler:
            raise
        except SyntaxError as e:
            raise Fehler("so ist es kein Python: " + str(e.msg)[:80], e.lineno or 0) from None
        except (RecursionError, MemoryError, ValueError):
            raise Fehler("zu verschachtelt: aufteilen") from None
        if self.fehler:
            raise Mehrere(self.fehler) if len(self.fehler) > 1 else self.fehler[0]

    # -- laufen ----------------------------------------------------------------------------------------------------------------------------------
    def laufe(self, welt: dict | None = None, halt=lambda: None, uhr=time.perf_counter, verzeih=None) -> None:
        """Einmal von oben nach unten. welt: Name -> Funktion für jeden Sinn und jede Hand. halt wirft, wenn er anhalten soll. verzeih: siehe __init__."""
        self.verzeih, self._in_schleife, self.durchgaenge = verzeih, False, 0
        self.welt.clear()
        self.welt.update(welt or {})
        self.global_[:] = [None] + [LEER] * (self.rahmen.n - 1)
        self.zaehler.beginne(halt, uhr)
        try:
            self.haupt(self.global_)
        except RecursionError:
            raise Fehler("zu verschachtelt") from None
        finally:
            self.zaehler.laengstes = max(self.zaehler.laengstes, (uhr() if self.zaehler.draussen is None else self.zaehler.draussen) - self.zaehler.seit)
            for namen in (self.global_, *self.zaehler.rahmen):  # nichts bleibt liegen: kein Wert, keine Hand
                namen.clear()
            self.zaehler.rahmen.clear()
            self.welt.clear()

    def neues_bild(self) -> None:
        """Ein neues Bild: Die Grenzen gelten wieder ganz. Was aufgehoben bleibt, darf nicht immer mehr werden."""
        if gemessen([self.global_, *self.zaehler.rahmen], BLEIBT, self.zaehler.kostet) > BLEIBT:
            raise Grenze("das Programm hebt immer mehr auf: alte Einträge wegwerfen")
        self.zaehler.neues_bild()

    # -- lesen -----------------------------------------------------------------------------------------------------------------------------------
    def _nein(self, knoten, text: str) -> None:
        self.fehler.append(Fehler(text, getattr(knoten, "lineno", 0)))

    def _lies(self, baum: ast.Module) -> None:
        self.rahmen = r = _Rahmen(True)
        haupt = []
        for k in baum.body:
            if isinstance(k, ast.FunctionDef):
                self._kopf(k)
            else:
                haupt.append(k)
        self._sammle(haupt, r)
        for f in self.funktionen.values():
            for k in ast.walk(f["knoten"]):
                if isinstance(k, ast.Global):
                    for name in k.names:
                        self._name_ok(name, k) and r.neu(name)
        self.feste = self._feste_werte(haupt)
        for f in self.funktionen.values():
            self._rumpf(f)
        self.haupt = self._block(haupt, r) if haupt else (lambda r: None)

    def _feste_werte(self, haupt: list) -> dict:
        """B, H = 10, 20 ganz aussen und danach nie wieder: Das ist überall eine Zahl, kein Nachsehen."""
        gesetzt: dict[str, int] = {}
        for k in haupt:
            for n in ast.walk(k):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    gesetzt[n.id] = gesetzt.get(n.id, 0) + 1
        fremd = {n for f in self.funktionen.values() for x in ast.walk(f["knoten"]) if isinstance(x, ast.Global) for n in x.names}
        aus = {}
        for k in haupt:
            if isinstance(k, ast.Assign) and len(k.targets) == 1:
                z, w = k.targets[0], k.value
                for name, wert in zip(z.elts, w.elts) if isinstance(z, ast.Tuple) and isinstance(w, ast.Tuple) and len(z.elts) == len(w.elts) else [(z, w)]:
                    if isinstance(name, ast.Name) and isinstance(wert, ast.Constant) and type(wert.value) is int and abs(wert.value) < GROSS and gesetzt.get(name.id) == 1 and name.id not in fremd:
                        aus[name.id] = wert.value
        return aus

    def _fest(self, k, r) -> int | None:
        """Die ganze Zahl, wenn das hier immer dieselbe ist."""
        if isinstance(k, ast.Constant) and type(k.value) is int and abs(k.value) < GROSS:
            return k.value
        if isinstance(k, ast.UnaryOp) and isinstance(k.op, ast.USub) and isinstance(k.operand, ast.Constant) and type(k.operand.value) is int and abs(k.operand.value) < GROSS:
            return -k.operand.value
        if isinstance(k, ast.Name) and self._hier(k, r) is None and not r.haupt:  # im Hauptteil selbst könnte er noch keinen Wert haben
            return self.feste.get(k.id)
        return None

    def _name_ok(self, name: str, knoten) -> bool:
        if name.startswith("_") and name != "_" or not name.isidentifier():
            self._nein(knoten, f"der Name {name[:30]} geht hier nicht")
            return False
        return True

    def _kopf(self, k: ast.FunctionDef) -> None:
        a = k.args
        if not self._name_ok(k.name, k):
            return
        if k.name in self.funktionen:
            self._nein(k, f"{k.name} gibt es schon, anders nennen")
            return
        self.eigene.pop(k.name, None)  # was das Programm selbst so nennt, verdeckt das Eingebaute: Sonst machte jedes neue Wort hier alte Reflexe unbrauchbar
        if k.decorator_list or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or getattr(k, "type_params", None):
            self._nein(k, "eine Funktion hat hier nur einfache Angaben: def name(a, b=1)")
            return
        if len(a.args) > ANGABEN:  # jeder Aufruf legt für jede etwas an: 500 Angaben mal 3000 Aufrufe wären schon beim Lesen 300 MB
            self._nein(k, f"eine Funktion hat höchstens {ANGABEN} Angaben: eine Liste übergeben")
            return
        vorgaben = []
        for v in a.defaults:
            try:
                wert = ast.literal_eval(v)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                wert = LEER
            if type(wert) not in EINFACH or type(wert) in ZAHL and not -GROSS < wert < GROSS:
                self._nein(v, "eine Vorgabe ist hier eine Zahl, ein Text, True, False oder None")
                wert = None
            vorgaben.append(wert)
        r = _Rahmen(False)
        for x in a.args:
            if self._name_ok(x.arg, x):
                r.neu(x.arg)
        self.funktionen[k.name] = {"knoten": k, "rahmen": r, "angaben": [x.arg for x in a.args], "vorgaben": vorgaben, "tue": [None], "muster": []}

    def _rumpf(self, f: dict) -> None:
        r, k = f["rahmen"], f["knoten"]
        r.fremd = {n for x in ast.walk(k) if isinstance(x, ast.Global) for n in x.names}
        if doppelt := r.fremd & set(f["angaben"]):
            self._nein(k, f"{sorted(doppelt)[0]} ist Angabe und global zugleich")
        self._sammle(k.body, r)
        f["tue"][0] = self._block(k.body, r)
        f["muster"][:] = [None] + [LEER] * (r.n - 1)

    def _sammle(self, knoten: list, r: _Rahmen) -> None:
        """Welche Namen bekommen hier einen Wert? Wie in Python gehören sie dann der Funktion, ausser sie sind global."""
        fremd = getattr(r, "fremd", set())
        ebenen = list(knoten)
        while ebenen:
            k = ebenen.pop(0)
            ziele = k.targets if isinstance(k, ast.Assign) else [k.target] if isinstance(k, (ast.AugAssign, ast.For)) else []
            for z in ziele:
                for n in ast.walk(z):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store) and n.id not in fremd and self._name_ok(n.id, n):
                        r.neu(n.id)
            for feld in ("body", "orelse"):
                ebenen += [x for x in getattr(k, feld, []) if isinstance(x, ast.stmt)] if isinstance(k, (ast.If, ast.For, ast.While)) else []

    # -- Anweisungen ------------------------------------------------------------------------------------------------------------------------------
    def _block(self, knoten: list, r: _Rahmen, jedes_mal: tuple = ()):
        """jedes_mal: was eine Schleife vor jedem Durchgang noch rechnet."""
        teile = [(f, k.lineno) for k in knoten if (f := self._anweisung(k, r)) is not None]
        z, puls, n, zeilen = self.zaehler.z, self.zaehler.puls, sum(_preis(*_eigenes(k)) for k in knoten) + sum(map(_preis, jedes_mal)), {id(f): zeile for f, zeile in teile}
        tun = tuple(f for f, _ in teile)
        eins = tun[0] if len(tun) == 1 else None

        def block(r):
            z[0] -= n
            if z[0] < 0:
                puls()
            f = eins
            try:
                for f in tun:
                    if (was := f(r)) is not None:
                        return was
            except Fehler as e:
                e.zeile = e.zeile or zeilen.get(id(f), 0)
                raise
            except _VON_PYTHON as e:
                raise (Grenze if isinstance(e, (RecursionError, MemoryError)) else Fehler)(_uebersetzt(e), zeilen.get(id(f), 0)) from None
        return block

    def _anweisung(self, k, r: _Rahmen):
        art = type(k)
        if art is ast.Expr:
            if isinstance(k.value, ast.Constant):  # ein Text als Erklärung
                return None
            if not isinstance(k.value, ast.Call):
                self._nein(k, "diese Zeile tut nichts")
                return None
            w = self._wert(k.value, r)

            def rufe(r):
                w(r)
            return rufe
        if art is ast.Assign:
            return self._zuweisung(k, r)
        if art is ast.AugAssign:
            return self._dazugerechnet(k, r)
        if art is ast.If:
            wenn, dann, sonst = self._wert(k.test, r), self._block(k.body, r), self._block(k.orelse, r) if k.orelse else None
            if sonst is None:
                return lambda r: dann(r) if wenn(r) else None
            return lambda r: dann(r) if wenn(r) else sonst(r)
        if art is ast.For:
            return self._schleife(k, r)
        if art is ast.While:
            if k.orelse:
                self._nein(k, "else an einer Schleife gibt es hier nicht")
            r.schleife += 1
            wenn, tue = self._wert(k.test, r), self._block(k.body, r, (k.test,))
            r.schleife -= 1

            def solange(r):
                if self.verzeih is not None and not self._in_schleife:
                    return aussen(r)
                while wenn(r):
                    if (was := tue(r)) is not None and was != WEITER:
                        return None if was == ABBRUCH else was

            def aussen(r):
                """Die Schleife, die das Spiel trägt: Eine leere Liste in einem Bild kostet dieses Bild, nicht die Runde."""
                self._in_schleife = True
                try:
                    while True:
                        try:
                            if not wenn(r):
                                return None
                            if (was := tue(r)) is not None and was != WEITER:
                                return None if was == ABBRUCH else was
                            self.durchgaenge += 1
                        except Grenze:
                            raise
                        except Fehler as e:
                            e.zeile = e.zeile or k.lineno
                            if not self.verzeih(e):
                                raise
                        except _VON_PYTHON as e:  # in der Bedingung selbst
                            if not self.verzeih(Fehler(_uebersetzt(e), k.lineno)):
                                raise
                finally:
                    self._in_schleife = False
            return solange
        if art in (ast.Break, ast.Continue):
            if not r.schleife:
                self._nein(k, "break und continue gehören in eine Schleife")
            was = ABBRUCH if art is ast.Break else WEITER
            return lambda r: was
        if art is ast.Return:
            if r.haupt and k.value is not None:
                self._nein(k, "return mit einem Wert gehört in eine Funktion; aufhören: ende()")
            w = self._wert(k.value, r) if k.value is not None else None

            def zurueck(r):
                r[0] = w(r) if w is not None else None
                return ZURUECK
            return zurueck
        if art in (ast.Pass, ast.Global):
            return None
        self._nein(k, "eine Funktion in einer Funktion oder Schleife gibt es hier nicht" if art is ast.FunctionDef else f"{_GIBT_ES_NICHT.get(art, art.__name__)} gibt es hier nicht")
        return None

    def _ziel(self, z, r: _Rahmen):
        """Gibt f(r, wert), das den Wert dorthin legt."""
        if isinstance(z, ast.Name):
            wo = self._platz(z, r)
            if wo is None:
                return lambda r, w: None
            i, eigen = wo
            if eigen:
                def lege(r, w):
                    r[i] = w
                return lege
            G = self.global_

            def lege_aussen(r, w):
                G[i] = w
            return lege_aussen
        if isinstance(z, ast.Subscript) and not isinstance(z.slice, ast.Slice):
            a, i, zaehler = self._wert(z.value, r), self._wert(z.slice, r), self.zaehler

            def lege_hinein(r, w):
                liste, stelle = a(r), i(r)
                if type(liste) is list and type(stelle) is int:
                    liste[stelle] = w
                else:
                    _setze_stelle(liste, stelle, w, zaehler)
            return lege_hinein
        if isinstance(z, (ast.Tuple, ast.List)):
            ziele, n = [self._ziel(x, r) for x in z.elts], len(z.elts)

            def verteile(r, w):
                if type(w) not in FOLGE or len(w) != n:
                    raise Fehler(f"links stehen {n} Namen, rechts {_art(w)}" + (f" mit {len(w)}" if type(w) in FOLGE else ""))
                for lege, x in zip(ziele, w):
                    lege(r, x)
            return verteile
        self._nein(z, "dorthin lässt sich nichts schreiben" if not isinstance(z, ast.Starred) else "der Stern vor einem Namen gibt es hier nicht")
        return lambda r, w: None

    def _zuweisung(self, k: ast.Assign, r: _Rahmen):
        w, ziele = self._wert(k.value, r), [self._ziel(z, r) for z in k.targets]
        if len(ziele) == 1:
            z = k.targets[0]
            if isinstance(z, ast.Name) and (wo := self._platz(z, r)) and wo[1]:
                i = wo[0]

                def lege(r):
                    r[i] = w(r)
                return lege
            ziel = ziele[0]

            def setze(r):
                ziel(r, w(r))
            return setze

        def setze_alle(r):
            wert = w(r)
            for ziel in ziele:
                ziel(r, wert)
        return setze_alle

    def _dazugerechnet(self, k: ast.AugAssign, r: _Rahmen):
        rechne, w, zaehler = self._rechnung(k.op, k), self._wert(k.value, r), self.zaehler
        if isinstance(k.target, ast.Name):
            lies, lege, plus = self._name(k.target, r), self._ziel(k.target, r), isinstance(k.op, ast.Add)
            hier, fest = self._hier(k.target, r), k.value.value if isinstance(k.value, ast.Constant) else None
            if plus and hier is not None and type(fest) is int:  # n += 1

                def eins_mehr(r):
                    a = r[hier]
                    r[hier] = a + fest if type(a) is int and -GROSS + fest < a < GROSS - fest else rechne(lies(r), fest)
                return eins_mehr

            def dazu(r):
                a, b = lies(r), w(r)
                if plus and type(a) is list:  # wie in Python: dieselbe Liste wird länger
                    _verlaengere(zaehler, a, b)
                else:
                    lege(r, rechne(a, b))
            return dazu
        if isinstance(k.target, ast.Subscript) and not isinstance(k.target.slice, ast.Slice):
            wo, stelle = self._wert(k.target.value, r), self._wert(k.target.slice, r)

            def dazu_darin(r):
                a, i = wo(r), stelle(r)
                _setze_stelle(a, i, rechne(_an_stelle(a, i, zaehler), w(r)), zaehler)
            return dazu_darin
        self._nein(k, "dorthin lässt sich nichts schreiben")
        return None

    def _schleife(self, k: ast.For, r: _Rahmen):
        if k.orelse:
            self._nein(k, "else an einer Schleife gibt es hier nicht")
        ueber = self._wert(k.iter, r)
        r.schleife += 1
        ziel, tue = self._ziel(k.target, r), self._block(k.body, r, (k.target,))
        r.schleife -= 1
        wo, zaehler = self._platz(k.target, r) if isinstance(k.target, ast.Name) else None, self.zaehler
        if wo and wo[1]:
            i = wo[0]

            def fuer(r):
                w = ueber(r)
                for r[i] in w if type(w) is range or type(w) is list else _dinge(w, zaehler):
                    if (was := tue(r)) is not None and was != WEITER:
                        return None if was == ABBRUCH else was
            return fuer

        paar = [self._platz(x, r) for x in k.target.elts] if isinstance(k.target, ast.Tuple) and len(k.target.elts) == 2 and all(isinstance(x, ast.Name) for x in k.target.elts) else None
        if paar and all(p and p[1] for p in paar):
            i, j = paar[0][0], paar[1][0]

            def fuer_paare(r):
                w = ueber(r)
                for x in w if type(w) is list else _dinge(w, zaehler):
                    if type(x) is tuple and len(x) == 2:
                        r[i], r[j] = x
                    else:
                        ziel(r, x)
                    if (was := tue(r)) is not None and was != WEITER:
                        return None if was == ABBRUCH else was
            return fuer_paare

        def fuer_jedes(r):
            w = ueber(r)
            for x in w if type(w) is range or type(w) is list else _dinge(w, zaehler):
                ziel(r, x)
                if (was := tue(r)) is not None and was != WEITER:
                    return None if was == ABBRUCH else was
        return fuer_jedes

    # -- Werte ------------------------------------------------------------------------------------------------------------------------------------
    def _platz(self, k: ast.Name, r: _Rahmen) -> tuple[int, bool] | None:
        """(Platz, gehört er hierher?) für diesen Namen, sonst None samt Fehler."""
        for innen in reversed(r.innen):
            if k.id in innen:
                return innen[k.id], True
        if k.id in r.platz and k.id not in getattr(r, "fremd", ()):
            return r.platz[k.id], True
        if k.id in self.rahmen.platz:
            return self.rahmen.platz[k.id], r.haupt
        if k.id in BEFEHLE or k.id in self.eigene or k.id in self.funktionen:
            self._nein(k, f"{k.id} ist ein Befehl und braucht Klammern")
        else:
            self._nein(k, f"den Namen {k.id[:40]} gibt es hier nicht")
        return None

    def _name(self, k: ast.Name, r: _Rahmen):
        if k.id in self.worte and k.id not in self.rahmen.platz and self._hier(k, r) is None:
            wort = k.id
            return lambda r: wort
        wo = self._platz(k, r)
        if wo is None:
            return lambda r: None
        (i, eigen), name, G = wo, k.id, self.global_
        if eigen:
            def lies(r):
                w = r[i]
                if w is LEER:
                    raise Fehler(f"{name} hat noch keinen Wert")
                return w
            return lies

        def lies_aussen(r):
            w = G[i]
            if w is LEER:
                raise Fehler(f"{name} hat noch keinen Wert")
            return w
        return lies_aussen

    def _hier(self, k, r: _Rahmen) -> int | None:
        """Der Platz, wenn das ein Name dieser Funktion ist. Dort nachsehen geht ohne Umweg; was noch keinen Wert hat, ist nie eine Zahl oder Liste und fällt darum auf."""
        if not isinstance(k, ast.Name):
            return None
        for innen in reversed(r.innen):
            if k.id in innen:
                return innen[k.id]
        return r.platz.get(k.id) if k.id not in getattr(r, "fremd", ()) else None

    def _wert(self, k, r: _Rahmen):
        art = type(k)
        if art is ast.Constant:
            w = k.value
            if type(w) not in EINFACH or type(w) in (int, float) and not -GROSS < w < GROSS or type(w) is str and len(w) > TEXT:
                self._nein(k, "so ein Wert geht hier nicht")
                w = None
            return lambda r: w
        if art is ast.Name:
            return self._name(k, r)
        if art is ast.BinOp:
            return self._rechnen(k, r)
        if art is ast.UnaryOp:
            w = self._wert(k.operand, r)
            if isinstance(k.op, ast.Not):
                return lambda r: not w(r)
            if isinstance(k.op, ast.USub):
                if isinstance(k.operand, ast.Constant) and type(k.operand.value) in (int, float):
                    fest = -k.operand.value
                    return lambda r: fest
                return lambda r: -_nur_zahl(w(r))
            if isinstance(k.op, ast.UAdd):
                return lambda r: _nur_zahl(w(r))
            self._nein(k, "~ gibt es hier nicht")
            return w
        if art is ast.BoolOp:
            return self._und_oder([self._wert(v, r) for v in k.values], isinstance(k.op, ast.And))
        if art is ast.Compare:
            return self._vergleich(k, r)
        if art is ast.IfExp:
            wenn, dann, sonst = self._wert(k.test, r), self._wert(k.body, r), self._wert(k.orelse, r)
            return lambda r: dann(r) if wenn(r) else sonst(r)
        if art in (ast.List, ast.Tuple):
            return self._folge(k, r)
        if art is ast.Dict:
            return self._woerterbuch(k, r)
        if art is ast.Subscript:
            return self._stelle(k, r)
        if art is ast.Call:
            return self._aufruf(k, r)
        if art in (ast.ListComp, ast.GeneratorExp):
            return self._aufzaehlung(k, r)
        if art is ast.JoinedStr:
            return self._text(k, r)
        if art is ast.Attribute:
            self._nein(k, f".{k.attr[:30]} gibt es hier nicht")
        else:
            self._nein(k, f"{_GIBT_ES_NICHT.get(art, art.__name__)} gibt es hier nicht")
        return lambda r: None

    @staticmethod
    def _und_oder(werte: list, und: bool):
        if len(werte) == 2:
            a, b = werte
            return (lambda r: a(r) and b(r)) if und else (lambda r: a(r) or b(r))

        def verbunden(r):
            for w in werte:
                x = w(r)
                if bool(x) is not und:
                    return x
            return x
        return verbunden

    def _rechnung(self, op, k):
        """f(a, b) für eine Rechenart, mit allen Grenzen davor."""
        zaehler, art = self.zaehler, type(op)
        if art is ast.Add:
            def plus(a, b):
                c = a + b  # zwei erlaubte Folgen sind zusammen höchstens doppelt so lang: Das prüft _neu
                if type(c) is int or type(c) is float:
                    if -GROSS < c < GROSS:
                        return c
                return _neu(c, zaehler)
            return plus
        if art is ast.Sub:
            return lambda a, b: _zahl_ok(a - b)
        if art is ast.Mult:
            def mal(a, b):
                if type(a) in ZAHL and type(b) in ZAHL:
                    return _zahl_ok(a * b)
                folge, n = (a, b) if type(b) in ZAHL else (b, a)
                if type(n) not in (int, bool) or type(folge) not in FOLGE and type(folge) is not str:
                    raise Fehler(f"{_art(a)} mal {_art(b)} geht nicht")
                if n > 0 and len(folge) * n > (TEXT if type(folge) is str else LANG):
                    raise Fehler("die Folge wird zu lang")
                return _neu(folge * n, zaehler)
            return mal
        if art in (ast.Div, ast.FloorDiv, ast.Mod):
            def teilen(a, b):
                if type(a) not in ZAHL or type(b) not in ZAHL:  # auch "%d" % x: Damit liesse sich ein riesiger Text bauen
                    raise Fehler(f"{_art(a)} geteilt durch {_art(b)} geht nicht")
                return _zahl_ok(a / b if art is ast.Div else a // b if art is ast.FloorDiv else a % b)
            return teilen
        if art is ast.Pow:
            def hoch(a, b):
                if type(a) not in ZAHL or type(b) not in ZAHL or not -8 <= b <= 8 or a < 0 and type(b) is float and b != int(b):
                    raise Fehler("hoch geht nur mit Zahlen, und der Exponent liegt zwischen -8 und 8")
                return _zahl_ok(a ** b)
            return hoch
        self._nein(k, "diese Rechenart gibt es hier nicht (es gibt + - * / // % **)")
        return lambda a, b: None

    def _rechnen(self, k: ast.BinOp, r: _Rahmen):
        rechne, a, b = self._rechnung(k.op, k), self._wert(k.left, r), self._wert(k.right, r)
        art = type(k.op)
        if art is ast.Add:  # die häufigsten zwei ohne Umweg
            zaehler = self.zaehler

            i, j, fest = self._hier(k.left, r), self._hier(k.right, r), self._fest(k.right, r)
            if i is not None and fest is not None:  # x + 1

                def plus_fest(r):
                    x = r[i]
                    return x + fest if type(x) is int and -GROSS + fest < x < GROSS - fest else _neu(a(r) + fest, zaehler)
                return plus_fest

            if j is not None:  # ... + dy

                def plus_name(r):
                    x, y = a(r), r[j]
                    if type(x) is int and type(y) is int and -GROSS < (c := x + y) < GROSS:
                        return c
                    return _neu(x + b(r), zaehler)
                return plus_name

            def plus(r):
                c = a(r) + b(r)
                if type(c) is int and -GROSS < c < GROSS:
                    return c
                return _neu(c, zaehler)
            return plus
        if art is ast.Sub:
            def minus(r):
                c = a(r) - b(r)
                if -GROSS < c < GROSS:
                    return c
                raise Fehler("die Zahl wird zu gross")
            return minus
        return lambda r: rechne(a(r), b(r))

    def _vergleich(self, k: ast.Compare, r: _Rahmen):
        zaehler, paare, links = self.zaehler, [], self._wert(k.left, r)
        for op, rechts in zip(k.ops, k.comparators):
            art = type(op)
            if art in (ast.Is, ast.IsNot):
                if not (isinstance(rechts, ast.Constant) and rechts.value is None):
                    self._nein(k, "is gibt es nur mit None, sonst ==")
                paare.append((lambda a, b: a is None) if art is ast.Is else (lambda a, b: a is not None))
            elif art in (ast.In, ast.NotIn):
                paare.append((lambda a, b: _enthaelt(a, b, zaehler)) if art is ast.In else (lambda a, b: not _enthaelt(a, b, zaehler)))
            elif art in (ast.Eq, ast.NotEq):
                paare.append((lambda a, b: a == b if type(a) in EINFACH or type(b) in EINFACH else _gleich(a, b, zaehler)) if art is ast.Eq else
                             (lambda a, b: a != b if type(a) in EINFACH or type(b) in EINFACH else not _gleich(a, b, zaehler)))
            else:
                paare.append(_ORDNUNG[art])
        werte = [self._wert(x, r) for x in k.comparators]
        if len(paare) == 1:
            b, art, fest = werte[0], type(k.ops[0]), self._fest(k.comparators[0], r)
            if fest is not None and art in (ast.Eq, ast.NotEq):  # feld[y][x] == 0
                return (lambda r: links(r) == fest) if art is ast.Eq else (lambda r: links(r) != fest)
            i, j = self._hier(k.left, r), self._hier(k.comparators[0], r)
            if fest is not None and art is ast.Lt:  # y < H
                ordne = _ORDNUNG[ast.Lt]
                if i is not None:

                    def name_kleiner_als(r):
                        x = r[i]
                        return x < fest if type(x) is int else ordne(links(r), fest)
                    return name_kleiner_als

                def kleiner_als(r):
                    x = links(r)
                    return x < fest if type(x) is int else ordne(x, fest)
                return kleiner_als
            if art is ast.Lt and i is not None and j is not None:

                def kleiner_als_name(r):
                    x, y = r[i], r[j]
                    return x < y if type(x) is int and type(y) is int else _ORDNUNG[ast.Lt](links(r), b(r))
                return kleiner_als_name
            if art is ast.Lt:
                def kleiner(r):
                    x, y = links(r), b(r)
                    return x < y if type(x) in ZAHL and type(y) in ZAHL else _ORDNUNG[ast.Lt](x, y)
                return kleiner
            passt = paare[0]
            return lambda r: passt(links(r), b(r))

        def kette(r):
            a = links(r)
            for passt, w in zip(paare, werte):
                b = w(r)
                if not passt(a, b):
                    return False
                a = b
            return True
        return kette

    def _folge(self, k, r: _Rahmen):
        werte, belegt, n = tuple(self._wert(x, r) for x in k.elts), self.zaehler.belegt, len(k.elts)
        if isinstance(k, ast.List):
            def liste(r):
                belegt(n)
                return [w(r) for w in werte]
            return liste
        if all(isinstance(x, ast.Constant) or isinstance(x, ast.UnaryOp) and isinstance(x.operand, ast.Constant) for x in k.elts):  # (0, 1): immer dasselbe Tupel
            fest = tuple(w([]) for w in werte)
            return lambda r: fest

        def tupel(r):
            belegt(n)
            return tuple([w(r) for w in werte])
        return tupel

    def _woerterbuch(self, k: ast.Dict, r: _Rahmen):
        if any(x is None for x in k.keys):
            self._nein(k, "** in einem Wörterbuch gibt es hier nicht")
            return lambda r: None
        paare, belegt = [(self._wert(a, r), self._wert(b, r)) for a, b in zip(k.keys, k.values)], self.zaehler.belegt

        def buch(r):
            belegt(2 * len(paare))
            return {_schluessel(a(r)): b(r) for a, b in paare}
        return buch

    def _stelle(self, k: ast.Subscript, r: _Rahmen):
        a, zaehler = self._wert(k.value, r), self.zaehler
        if isinstance(k.slice, ast.Slice):
            von, bis, schritt = (self._wert(x, r) if x is not None else (lambda r: None) for x in (k.slice.lower, k.slice.upper, k.slice.step))

            def stueck(r):
                w, grenzen = a(r), (von(r), bis(r), schritt(r))
                if type(w) not in FOLGE and type(w) is not str or any(g is not None and type(g) is not int for g in grenzen):
                    raise Fehler(f"aus {_art(w)} lässt sich so kein Stück nehmen")
                return _neu(w[grenzen[0]:grenzen[1]:grenzen[2]], zaehler)
            return stueck
        i, ai, ii = self._wert(k.slice, r), self._hier(k.value, r), self._hier(k.slice, r)
        if ai is not None and ii is not None:  # feld[y], beides Namen dieser Funktion: der häufigste Zugriff überhaupt

            def stelle_von_namen(r):
                w, x = r[ai], r[ii]
                if type(w) is list and type(x) is int:
                    return w[x]
                return _an_stelle(a(r), i(r), zaehler)
            return stelle_von_namen
        if ii is not None:

            def stelle_mit_namen(r):
                w, x = a(r), r[ii]
                if type(w) is list and type(x) is int:
                    return w[x]
                return _an_stelle(w, i(r), zaehler)
            return stelle_mit_namen

        def stelle(r):
            w, x = a(r), i(r)
            if type(x) is int and (type(w) is list or type(w) is tuple):
                return w[x]
            return _an_stelle(w, x, zaehler)
        return stelle

    def _text(self, k: ast.JoinedStr, r: _Rahmen):
        teile, zaehler = [], self.zaehler
        for x in k.values:
            if isinstance(x, ast.Constant):
                teile.append((None, str(x.value)))
                continue
            wie = ""
            if x.format_spec is not None:
                wie = "".join(str(s.value) if isinstance(s, ast.Constant) else "\0" for s in x.format_spec.values)
                if not _FORMAT.fullmatch(wie):  # {x:1000000000d} wäre ein riesiger Text
                    self._nein(x, "in f\"...\" geht als Form nur etwa :.2f oder :3d")
                    wie = ""
            if x.conversion not in (-1, None):
                self._nein(x, "!r und !s gibt es hier nicht")
            teile.append((self._wert(x.value, r), wie))

        def text(r):
            aus = []
            for w, wie in teile:
                if w is None:
                    aus.append(wie)
                    continue
                x = w(r)
                if type(x) in FOLGE or type(x) is dict:
                    zaehler.kostet(40)
                if wie and type(x) not in ZAHL:
                    raise Fehler(f":{wie} braucht eine Zahl")
                aus.append(format(x, wie) if wie else x[:TEXT] if type(x) is str else _kurz(x))
            return _neu("".join(aus), zaehler)
        return text

    # -- Aufzählungen -------------------------------------------------------------------------------------------------------------------------------
    def _aufzaehlung(self, k, r: _Rahmen, wie: str = "liste", schluessel=None):
        """[ausdruck for x in ... if ...], auch in sum(), any() und all(): Dort hört sie auf, sobald das Ergebnis feststeht."""
        ringe = []
        for g in k.generators:
            if g.is_async:
                self._nein(k, "async gibt es hier nicht")
            ueber = self._wert(g.iter, r)
            innen = {}
            for n in ast.walk(g.target):
                if isinstance(n, ast.Name) and self._name_ok(n.id, n):
                    innen[n.id] = r.geheim()
            r.innen.append(innen)
            platz = innen.get(g.target.id) if isinstance(g.target, ast.Name) else None
            paar = [innen.get(x.id) for x in g.target.elts] if isinstance(g.target, ast.Tuple) and len(g.target.elts) == 2 and all(isinstance(x, ast.Name) for x in g.target.elts) else None
            ringe.append((ueber, platz, None if platz is not None else self._ziel(g.target, r), [self._wert(b, r) for b in g.ifs]))
        was, preis = self._wert(k.elt, r), _preis(k.elt, *(b for g in k.generators for b in (g.target, *g.ifs)), *(g.iter for g in k.generators[1:]))
        del r.innen[len(r.innen) - len(k.generators):]
        zaehler, z, puls = self.zaehler, self.zaehler.z, self.zaehler.puls

        def folge(w):
            return w if (type(w) is range or type(w) is list) and len(w) <= LANG else _dinge(w, zaehler)

        if len(ringe) == 1 and ringe[0][1] is not None and len(ringe[0][3]) <= 1:  # der gewöhnliche Fall, ohne Umwege
            ueber, i, _, wenn = ringe[0]
            wenn = wenn[0] if wenn else None
            if wie in ("any", "all"):
                sucht = wie == "any"

                def pruefe(r):
                    for r[i] in folge(ueber(r)):
                        z[0] -= preis
                        if z[0] < 0:
                            puls()
                        if (wenn is None or wenn(r)) and bool(was(r)) is sucht:
                            return sucht
                    return not sucht
                return pruefe

            def liste(r):
                aus = []
                for r[i] in folge(ueber(r)):
                    z[0] -= preis
                    if z[0] < 0:
                        puls()
                    if wenn is None or wenn(r):
                        aus.append(was(r))
                zaehler.belegt(len(aus))
                return aus
            return liste

        if len(ringe) == 1 and paar and None not in paar and wie in ("any", "all") and not ringe[0][3]:  # all(... for dx, dy in stein): so prüft jedes Spiel, ob etwas passt
            (ueber, _, ziel, _), (i, j), sucht = ringe[0], paar, wie == "any"

            def pruefe_paare(r):
                for x in folge(ueber(r)):
                    z[0] -= preis
                    if z[0] < 0:
                        puls()
                    if type(x) is tuple and len(x) == 2:
                        r[i], r[j] = x
                    else:
                        ziel(r, x)
                    if bool(was(r)) is sucht:
                        return sucht
                return not sucht
            return pruefe_paare

        def lauf(r, nr: int, nimm) -> bool:
            ueber, i, ziel, wenn = ringe[nr]
            for x in folge(ueber(r)):
                z[0] -= preis
                if z[0] < 0:
                    puls()
                if ziel is None:
                    r[i] = x
                else:
                    ziel(r, x)
                if all(w(r) for w in wenn) and (nimm(was(r)) if nr == len(ringe) - 1 else lauf(r, nr + 1, nimm)):
                    return True
            return False
        if wie in ("any", "all"):
            sucht = wie == "any"
            return lambda r: lauf(r, 0, lambda x: bool(x) is sucht) is sucht

        def alles(r):
            aus = []

            def nimm(x) -> bool:
                aus.append(x)
                if len(aus) > LANG:
                    raise Fehler(f"mehr als {LANG} Einträge")
                return False
            lauf(r, 0, nimm)
            zaehler.belegt(len(aus))
            return aus
        return alles

    # -- Aufrufe -----------------------------------------------------------------------------------------------------------------------------------------
    def _aufruf(self, k: ast.Call, r: _Rahmen):
        if any(isinstance(a, ast.Starred) for a in k.args) or any(w.arg is None for w in k.keywords):
            self._nein(k, "* und ** in einem Aufruf gibt es hier nicht")
            return lambda r: None
        if isinstance(k.func, ast.Attribute):
            return self._methode(k, r)
        if not isinstance(k.func, ast.Name):
            self._nein(k, "aufrufen lässt sich nur ein Name")
            return lambda r: None
        name = k.func.id
        if name in self.funktionen:
            return self._eigene_funktion(k, name, r)
        if name in self.eigene:
            return self._sinn_oder_hand(k, name, r)
        if name in BEFEHLE:
            return self._befehl(k, name, r)
        self._nein(k, f"den Befehl {name[:40]} gibt es hier nicht" + (f", dafür {_STATTDESSEN[name]}" if name in _STATTDESSEN else ""))
        return lambda r: None

    def _der_reihe_nach(self, k: ast.Call, namen: list[str], r: _Rahmen, noetig: int):
        """Die Angaben in der Reihenfolge der Namen, None für jede, die fehlt; None statt der Liste, wenn es so nicht geht."""
        aus: list = [None] * len(namen)
        gut = len(k.args) <= len(namen)
        for i, a in enumerate(k.args[:len(namen)]):
            aus[i] = self._wert(a, r)
        for w in k.keywords:
            if w.arg not in namen or aus[namen.index(w.arg)] is not None:
                gut = False
            else:
                aus[namen.index(w.arg)] = self._wert(w.value, r)
        if not gut or any(a is None for a in aus[:noetig]):
            self._nein(k, f"{k.func.id} braucht so viel: {k.func.id}({', '.join(n + ('' if i < noetig else '?') for i, n in enumerate(namen))})")
            return None
        return aus

    def _eigene_funktion(self, k: ast.Call, name: str, r: _Rahmen):
        f = self.funktionen[name]
        namen, vorgaben = f["angaben"], f["vorgaben"]
        noetig = len(namen) - len(vorgaben)
        werte = self._der_reihe_nach(k, namen, r, noetig)
        if werte is None:
            return lambda r: None
        for i, w in enumerate(werte):
            if w is None:
                fest = vorgaben[i - noetig]
                werte[i] = lambda r, fest=fest: fest
        werte, tue, muster, rahmen = tuple(werte), f["tue"], f["muster"], self.zaehler.rahmen
        n = len(werte)

        def rufe(r):
            innen = muster[:]
            innen[1:n + 1] = [w(r) for w in werte]
            rahmen.append(innen)
            if len(rahmen) > TIEF:
                raise Fehler(f"{name} ruft sich zu oft selbst (höchstens {TIEF} Mal)")
            tue[0](innen)
            rahmen.pop()
            return innen[0]
        return rufe

    def _sinn_oder_hand(self, k: ast.Call, name: str, r: _Rahmen):
        angaben = self.eigene[name]
        namen = [a.rstrip("?") for a in angaben]
        self.benutzt.add(name)
        if k.args and isinstance(k.args[0], ast.Constant) and isinstance(k.args[0].value, str):
            self.texte.setdefault(name, []).append(k.args[0].value)
        elif k.args and isinstance(k.args[0], ast.Name) and k.args[0].id in self.worte:
            self.texte.setdefault(name, []).append(k.args[0].id)
        werte = self._der_reihe_nach(k, namen, r, sum(not a.endswith("?") for a in angaben))
        if werte is None:
            return lambda r: None
        while werte and werte[-1] is None:
            werte.pop()
        werte, welt, zaehler = [w or (lambda r: None) for w in werte], self.welt, self.zaehler

        def tue(r):
            angaben = [_kopie(w(r), zaehler, name) for w in werte]
            zaehler.puls()  # vor jedem Griff: soll er anhalten?
            _genug_luft(name)
            bild = zaehler.bilder
            seit = zaehler.draussen = zaehler.uhr()
            try:
                aus = welt[name](*angaben)
            except _VON_PYTHON as e:  # ein Fehler in reflexe.py, nicht im Programm
                raise RuntimeError(f"{name}: {type(e).__name__}") from e
            if zaehler.bilder == bild:  # Hinsehen und Drücken zählt nicht als Rechnen
                zaehler.seit += zaehler.uhr() - seit
            zaehler.draussen = None
            return _kopie(aus, zaehler, name)
        return tue

    def _befehl(self, k: ast.Call, name: str, r: _Rahmen):
        tue, mindestens, hoechstens = BEFEHLE[name]
        zaehler = self.zaehler
        if len(k.args) == 1 and isinstance(k.args[0], ast.GeneratorExp) and name in ("any", "all") and not k.keywords:
            return self._aufzaehlung(k.args[0], r, name)
        if k.keywords:
            return self._mit_schluessel(k, name, r)
        if not mindestens <= len(k.args) <= hoechstens:
            self._nein(k, f"{name} braucht {mindestens} bis {hoechstens} Angaben" if mindestens != hoechstens else f"{name} braucht {mindestens} Angabe{'n' if mindestens != 1 else ''}")
            return lambda r: None
        werte = [self._wert(a, r) for a in k.args]
        if name == "len":
            w = werte[0]

            def laenge(r):
                x = w(r)
                return len(x) if type(x) is list else _len(zaehler, x)
            return laenge
        if name in ("min", "max") and len(werte) == 2:
            (a, b), klein = werte, name == "min"

            def von_zweien(r):
                x, y = a(r), b(r)
                if type(x) in ZAHL and type(y) in ZAHL:
                    return (y if y < x else x) if klein else (y if y > x else x)
                return tue(zaehler, x, y)
            return von_zweien
        if name == "range" and len(werte) == 1:
            w = werte[0]

            def bereich(r):
                x = w(r)
                return range(x) if type(x) is int else _range(zaehler, x)
            return bereich
        if name == "range":  # braucht keinen Platz, wie lang er auch ist
            return lambda r: tue(zaehler, *[w(r) for w in werte])
        if len(werte) == 1:
            w = werte[0]
            return lambda r: _neu(tue(zaehler, w(r)), zaehler)
        return lambda r: _neu(tue(zaehler, *[w(r) for w in werte]), zaehler)

    def _mit_schluessel(self, k: ast.Call, name: str, r: _Rahmen):
        """min, max und sorted mit key=lambda x: ..., dazu default= und reverse=."""
        zaehler, worte = self.zaehler, {w.arg: w.value for w in k.keywords}
        erlaubt = {"min": {"key", "default"}, "max": {"key", "default"}, "sorted": {"key", "reverse"}}.get(name, set())
        if set(worte) - erlaubt or len(k.args) != 1:
            self._nein(k, f"{name} kennt diese Angabe nicht" if set(worte) - erlaubt else f"{name} mit key braucht genau eine Folge")
            return lambda r: None
        dinge, nach = self._wert(k.args[0], r), None
        if "key" in worte:
            l = worte["key"]
            if isinstance(l, ast.Lambda) and len(l.args.args) == 1 and not (l.args.defaults or l.args.vararg or l.args.kwarg or l.args.kwonlyargs or l.args.posonlyargs) and self._name_ok(l.args.args[0].arg, l):
                i = r.geheim()
                r.innen.append({l.args.args[0].arg: i})
                w, preis = self._wert(l.body, r), _preis(l.body)
                r.innen.pop()

                def nach(r, x):
                    zaehler.kostet(preis)
                    r[i] = x
                    return w(r)
            elif isinstance(l, ast.Name) and l.id in self.funktionen and len(self.funktionen[l.id]["angaben"]) == 1:
                i = r.geheim()
                r.innen.append({"key": i})
                w = self._eigene_funktion(ast.copy_location(ast.Call(l, [ast.copy_location(ast.Name("key", ast.Load()), l)], []), l), l.id, r)
                r.innen.pop()

                def nach(r, x):
                    r[i] = x
                    return w(r)
            else:
                self._nein(k, "key ist hier lambda x: ... oder eine eigene Funktion mit einer Angabe")
        sonst = self._wert(worte["default"], r) if "default" in worte else None
        verkehrt = self._wert(worte["reverse"], r) if "reverse" in worte else (lambda r: False)

        def ordne(r):
            alle = list(_dinge(dinge(r), zaehler))
            if not alle:
                if name == "sorted":
                    return []
                if sonst is None:
                    raise Fehler(f"{name} von nichts")
                return sonst(r)
            werte = [_reihe(nach(r, x)) for x in alle] if nach is not None else _alle_reihe(alle, zaehler)
            nummern = range(len(alle))
            if name == "sorted":
                return _neu([alle[n] for n in sorted(nummern, key=werte.__getitem__, reverse=bool(verkehrt(r)))], zaehler)
            return alle[(min if name == "min" else max)(nummern, key=werte.__getitem__)]
        return ordne

    def _methode(self, k: ast.Call, r: _Rahmen):
        name, zaehler = k.func.attr, self.zaehler
        if name not in METHODEN_NAMEN or k.keywords:
            self._nein(k, f".{name[:30]} gibt es hier nicht")
            return lambda r: None
        was, werte = self._wert(k.func.value, r), [self._wert(a, r) for a in k.args]
        if name == "append" and len(werte) == 1:
            w = werte[0]

            def dazu(r):
                liste = was(r)
                if type(liste) is not list:
                    raise Fehler(f"{_art(liste)} hat kein append")
                _dazu(zaehler, liste, w(r))
            return dazu

        def tue(r):
            ding = was(r)
            if type(ding) is str:
                zaehler.kostet(len(ding) >> 6)
            kann = METHODEN.get((type(ding), name))
            if kann is None:
                raise Fehler(f"{_art(ding)} hat kein {name}")
            f, mindestens, hoechstens = kann
            if not mindestens <= len(werte) <= hoechstens:
                raise Fehler(f"{name} braucht {mindestens} bis {hoechstens} Angaben")
            return _neu(f(zaehler, ding, *[w(r) for w in werte]), zaehler) if name not in ("pop", "get") else f(zaehler, ding, *[w(r) for w in werte])
        return tue


def _genug_luft(name: str) -> None:
    """Ein Programm kann sich so tief verschachteln, dass eine Hand nur noch wenige Aufrufe weit kommt. Dann scheiterte darin zuerst, was tief reicht: vielleicht gerade das Nachsehen, ob dort «Kaufen» steht."""
    try:
        sys._getframe(sys.getrecursionlimit() - LUFT)
    except ValueError:  # so tief ist er noch nicht
        return
    raise Fehler(f"{name}: zu verschachtelt, zuerst ausrechnen und dann {name} rufen")


def _nur_zahl(w):
    if type(w) in ZAHL:
        return w
    raise Fehler(f"das braucht eine Zahl, nicht {_art(w)}")


_ORDNUNG = {ast.Lt: lambda a, b: _reihe(a) < _reihe(b), ast.LtE: lambda a, b: _reihe(a) <= _reihe(b), ast.Gt: lambda a, b: _reihe(a) > _reihe(b), ast.GtE: lambda a, b: _reihe(a) >= _reihe(b)}


def kennwort(e: BaseException) -> tuple[str, str]:
    """(Wort, Stelle) fürs Protokoll: der Name des Fehlers, bei einem Satz von hier die Funktion, die ihn sagte ("ort", "taste"), dazu Datei und Zeile in diesem Code. Nie der Satz selbst: Darin steht, was im
    Programm oder am Bildschirm war."""
    from .protokoll import art
    wort, stelle, echt = "", "", e.__cause__ or (e.__context__ if isinstance(e.__context__, _VON_PYTHON) else None) if isinstance(e, Fehler) else e
    tb = e.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        wort, stelle = code.co_name.strip("_") if code.co_name.isidentifier() else wort, f"{os.path.basename(code.co_filename)}:{tb.tb_lineno}"
        tb = tb.tb_next
    if echt is not None:
        wort = art(echt)
    return wort, stelle


def _uebersetzt(e: Exception) -> str:
    """Ein Fehler von Python in Worten, ohne Werte aus dem Programm nachzusagen."""
    if isinstance(e, IndexError):
        return "diese Stelle gibt es nicht (Liste zu kurz?)"
    if isinstance(e, KeyError):
        return "diesen Schlüssel gibt es nicht"
    if isinstance(e, ZeroDivisionError):
        return "geteilt durch null"
    if isinstance(e, RecursionError):
        return "zu verschachtelt"
    if isinstance(e, MemoryError):
        return "zu viel Speicher"
    if isinstance(e, OverflowError):
        return "die Zahl wird zu gross"
    return "das passt nicht zusammen: " + " ".join(str(e).split())[:100]
