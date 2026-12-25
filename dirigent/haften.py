"""Marken, die auf etwas zeigen, gehören zu dem, worauf sie zeigen: zum Fenster und, wo Windows es verrät, zum Bedienelement darunter.

Eine Marke (Kreis, Rahmen, Pfeil, Unterstrich) darf nie auf etwas Falsches zeigen. Lieber ist sie weg:
  das Fenster wandert              sie wandert mit
  verdeckt                         sie verschwindet und kommt wieder, sobald die Stelle frei ist
  minimiert oder anders gross      mit Element ebenso, ohne Element ist sie weg
  geschlossen, anderer Titel       weg (ein anderer Tab, eine andere Seite)
  gerollt oder geblättert          mit Element: wartet, bis es ruht, und geht mit; ohne Element: weg
Dazu schaut ein eigener Faden höchstens zehnmal je Sekunde nach, und nur, solange eine Marke zu sehen ist. Keine Hooks: Ein Hook in
Python bremst die Maus im ganzen System. Dass das Mausrad gedreht wurde, folgt daraus, dass Windows eine Eingabe meldet, obwohl der
Zeiger steht und keine Taste gedrückt ist. Gezählt wird dabei nur, DASS etwas geschah, nie welche Taste, und nichts wird aufgehoben.

Die Bühne (web/marken.js) zeigt nur, was hier entschieden wird. Marken und die Regeln sind reine Logik, Fensterwelt ist Windows.
NOCH NIE UNTER WINDOWS GELAUFEN.
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field

ZEIGEFORMEN = ("kreis", "rahmen", "pfeil", "unterstrich")  # zeigen auf eine Stelle; Linien und Freihand sind Zeichnungen
TAKT_S = 0.1  # so oft schaut er höchstens nach
TAKT_RUHIG_S = 0.25  # wenn sich eine Minute lang nichts bewegt hat (Zeichnungen dürfen Stunden stehen)
ELEMENT_S = 0.4  # so oft fragt er ein ruhendes Element nach seiner Lage: Das kostet mehr als eine Frage nach dem Fenster
RUHE_S = 0.25  # so lange muss ein Element nach dem Rollen stillstehen, bis die Marke wiederkommt
FORT_S = 30.0  # so lange wartet eine verdeckte Marke, dann ist sie weg
SPUREN_MAX = 5  # so viele frühere Stellen bleiben höchstens als schwache Spur stehen
NACH_MAUS_S = 1.5  # so lange bleibt eine gezeigte Stelle noch, nachdem die Maus sie verliess
AEHNLICH = 0.35  # so weit müssen sich Marke und Element decken, damit die Marke das Element meint


def kasten(f: dict) -> tuple[int, int, int, int]:
    return min(f["x"], f["x2"]), min(f["y"], f["y2"]), max(f["x"], f["x2"]), max(f["y"], f["y2"])


def zielpunkte(f: dict) -> list[tuple[int, int]]:
    """Wo das liegt, was die Marke meint: beim Pfeil die Spitze, beim Unterstrich die Zeile darüber, sonst die Mitte und vier Punkte um sie."""
    l, o, r, u = kasten(f)
    mx, my = (l + r) // 2, (o + u) // 2
    if f["form"] == "pfeil":
        return [(f["x2"], f["y2"])]
    if f["form"] == "unterstrich":
        return [(mx, my - 8), (l + (r - l) // 5, my - 8), (r - (r - l) // 5, my - 8)]
    b, h = (r - l) // 4, (u - o) // 4
    return [(mx, my), (mx - b, my - h), (mx + b, my - h), (mx - b, my + h), (mx + b, my + h)]


def mitgenommen(f: dict, alt: tuple, neu: tuple) -> dict:
    """Die Form nach einem Umzug von Rechteck alt nach neu: Jede Kante bleibt bei der Kante, an der sie lag."""
    def zu(v, a0, a1, n0, n1):
        return round(n0 + v - a0 if abs(v - a0) <= abs(v - a1) else n1 + v - a1)
    return {**f, "x": zu(f["x"], alt[0], alt[2], neu[0], neu[2]), "x2": zu(f["x2"], alt[0], alt[2], neu[0], neu[2]),
            "y": zu(f["y"], alt[1], alt[3], neu[1], neu[3]), "y2": zu(f["y2"], alt[1], alt[3], neu[1], neu[3])}


def deckung(a: tuple, b: tuple) -> float:
    """Wie sehr sich zwei Rechtecke decken: Schnitt durch Vereinigung."""
    s = max(min(a[2], b[2]) - max(a[0], b[0]), 0) * max(min(a[3], b[3]) - max(a[1], b[1]), 0)
    alle = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - s
    return s / alle if alle > 0 else 0.0


def titelkern(titel: str) -> str:
    """Der Titel ohne das, was sich darin von selbst ändert: "(3) Gmail" wird "(4) Gmail", "*notiz.txt" heisst ungespeichert."""
    return re.sub(r"^[\s*●•]*(?:\(\d+\+?\)\s*)?|[\s*●•]+$", "", titel or "").casefold()


@dataclass(frozen=True)
class Stand:
    """Ein Fenster in diesem Augenblick (echte Pixel). klein: minimiert oder auf einem anderen virtuellen Desktop."""
    rahmen: tuple[int, int, int, int]
    titel: str = ""
    klein: bool = False


@dataclass(frozen=True)
class Element:
    """Ein Bedienelement. sicher: Es ist selbst das Ziel (deckt sich mit der Marke, oder ein Knopf oder Feld). Sonst trägt es die Stelle
    nur, etwa ein Absatz, in dem ein Wort unterstrichen ist."""
    griff: object
    lage: tuple[int, int, int, int]
    name: str = ""
    sicher: bool = True


@dataclass
class Marke:
    id: str
    form: dict
    bis: float
    bleibt: bool = False
    lektion: bool = False
    fuehrt: bool = False  # im geführten Modus: Klicks und Tasten des Nutzers sind dort erwünscht
    leise: bool = False
    fenster: int | None = None
    rahmen: tuple | None = None
    titel: str = ""
    element: Element | None = None
    neu: bool = True  # noch nie nachgesehen: Das Element sucht der eigene Faden (COM-Zeiger gelten nur in ihrem Faden)
    fort: str = ""  # warum sie gerade nicht zu sehen ist
    fort_seit: float = 0.0
    verdeckt: int = 0
    frage_ab: float = 0.0
    ruhe_ab: float = 0.0
    bewegt: float = -1e9
    gerollt: float = 0.0
    pruefen: bool = False
    # Zeigt er damit eine Stelle, von der er redet (zeigen.py)? Dann nimmt sie jeder Klick des Nutzers weg, und solange seine Maus darauf ist, bleibt sie
    zeigt: bool = False
    lupe: tuple | None = None  # wo das vergrösserte Bild dazu liegt, von x und y der Form aus gemessen
    lupe_bis: float = float("inf")
    nah: bool = False  # stehen Bild und Figur noch daneben?
    maus: tuple | None = None  # wo die Maus stand, als sie erschien: Erst wenn sie sich bewegt hat, meint er etwas damit


@dataclass
class Zaehler:
    """Was der Nutzer seit dem Start getan hat, nur als Zahl. Die Orte sind die letzten, sonst wird nichts aufgehoben."""
    klicks: int = 0
    klick_ort: tuple[int, int] = (0, 0)
    tasten: int = 0  # irgendeine Taste ausser Umschalt, Strg, Alt
    abschluss: int = 0  # Enter oder Tab: Die Eingabe ist wohl fertig
    blaettern: int = 0  # Bild auf und ab, Pfeile, Leertaste, Enter ...: Der Inhalt kann sich verschoben haben
    rad: int = 0
    rad_ort: tuple[int, int] = (0, 0)


class Marken:
    """Alle Marken: setzen, gleiten lassen, dem Fenster nach, wegnehmen. welt None (Linux, Tests): Sie haften nicht."""

    def __init__(self, sende, welt=None, protokoll=None, uhr=time.monotonic, faden: bool = True):
        self.sende, self.welt, self.protokoll, self.uhr = sende, welt, protokoll, uhr
        self.bei_umzug = lambda x, y: None  # schirme.py: Hier liegt jetzt die Mitte einer Marke, deren Fenster gewandert ist, vielleicht auf den anderen Bildschirm
        self._marken: dict[str, Marke] = {}
        self._nr = 0
        self._sperre = threading.RLock()
        self._da = threading.Event()
        self._mit_faden, self._faden = faden and welt is not None, None
        self._gezaehlt = Zaehler()
        self._bewegt = 0.0  # wann sich zuletzt etwas tat: danach genügt ein ruhigerer Takt

    # -- setzen ----------------------------------------------------------------------------------------------------------------------------
    def setze(self, formen: list[dict], dauer_s: float, bleibt: bool = False, lektion: bool = False, spur: bool = False, fuehrt: bool = False) -> list[str]:
        """Zeigt genau diese Stellen (echte Pixel). Was schon steht und nicht bleiben soll, gleitet dorthin; was übrig ist, verblasst.
        spur: Die bisherigen Stellen bleiben schwach stehen. Gibt die Nummern in der Reihenfolge der Formen."""
        jetzt = self.uhr()
        with self._sperre:
            self._abgelaufen(jetzt)
            alte = [] if bleibt else [m for m in self._marken.values() if not m.bleibt and not m.leise]
            quellen = alte[-len(formen):] if formen else []
            neue = []
            for i, f in enumerate(formen):
                self._nr += 1
                m = Marke(f"m{self._nr}", dict(f), jetzt + dauer_s, bleibt, lektion, fuehrt)
                neue.append((m, quellen[i].id if i < len(quellen) else ""))
            leise = [m.id for m in alte] if spur else []
            weg = [] if spur else [m.id for m in alte if m not in quellen]
            for m in alte:
                if spur:
                    m.leise = True
                else:
                    del self._marken[m.id]
            spuren = [m.id for m in self._marken.values() if m.leise]
            zuviel = [m for m in spuren[:-SPUREN_MAX] if m not in {q for _, q in neue}]
            for m in zuviel:
                del self._marken[m]
            for m, _ in neue:
                self._anheften(m)
                self._marken[m.id] = m
            self.sende({"art": "marken", "setze": [{**m.form, "id": m.id, **({"aus": aus} if aus else {})} for m, aus in neue], "leise": leise,
                        "weg": weg + zuviel, "dauer_ms": int(dauer_s * 1000)})
        self._wecken()
        return [m.id for m, _ in neue]

    def _anheften(self, m: Marke) -> None:
        """Welches Fenster liegt darunter? Das meiste der Marke entscheidet."""
        if self.welt is None:
            return
        try:
            treffer = [h for h in (self.welt.fenster_bei(*p) for p in zielpunkte(m.form)) if h]
            m.fenster = max(set(treffer), key=treffer.count) if treffer else None
            stand = self.welt.stand(m.fenster) if m.fenster else None
        except Exception as e:  # nur zum Haften: Eine Marke ohne Halt ist besser als keine
            self._melde("marke_anheften", e)
            stand = None
        if stand is None:
            m.fenster = None
        else:
            m.rahmen, m.titel = stand.rahmen, titelkern(stand.titel)

    # -- eine Stelle zeigen (zeigen.py) ---------------------------------------------------------------------------------------------------------
    def zeigt(self, ids) -> None:
        with self._sperre:
            for m in (self._marken[i] for i in ids if i in self._marken):
                m.zeigt, m.nah, m.maus = True, True, self._zeiger()
                if (q := m.form.get("lupe")) is not None:
                    m.lupe = tuple(v - m.form["xy"[i % 2]] for i, v in enumerate(q["ort"]))

    def gezeigte(self) -> list[str]:
        """Was von einer Stelle noch dasteht, von der er vorhin redete."""
        with self._sperre:
            return [m.id for m in self._marken.values() if m.zeigt]

    def lass(self, ids, lupe_s: float, marke_s: float) -> None:
        """Er hat zu Ende geredet: Das vergrösserte Bild bleibt noch so lange, die Marke auf der Seite länger."""
        with self._sperre:
            for m in (self._marken[i] for i in ids if i in self._marken):
                m.lupe_bis, m.bis = self.uhr() + lupe_s, self.uhr() + marke_s

    def fluechtige(self) -> list[str]:
        """Was von den letzten Stellen noch dasteht und weder zu einer Erklärung gehört noch stehen bleiben soll."""
        with self._sperre:
            return [m.id for m in self._marken.values() if not m.bleibt and not m.lektion]

    def halte(self, ids, s: float) -> None:
        """Eine Stelle, von der er redete, bleibt mindestens noch so lange (für die übrigen hat die Bühne ihre eigene Uhr). Ein vergrössertes Bild dazu geht wie vorgesehen."""
        with self._sperre:
            for m in (self._marken[i] for i in ids if i in self._marken and self._marken[i].zeigt):
                m.bis = max(m.bis, self.uhr() + s)

    def unter_maus(self, ids) -> bool:
        """Ist der Nutzer mit der Maus auf eine dieser Stellen oder ihr Bild gefahren?"""
        with self._sperre:
            return any(self._drauf(self._marken[i]) for i in ids if i in self._marken)

    def _zeiger(self) -> tuple | None:
        frage = getattr(self.welt, "zeiger", None)
        return tuple(frage()) if frage is not None else None

    def _drauf(self, m: Marke) -> bool:
        if m.fort or (z := self._zeiger()) is None or z == m.maus:
            return False
        m.maus = None
        l, o, r, u = kasten(m.form)
        felder = [(l - 12, o - 28, r + 12, u + 12)] + ([tuple(v + m.form["xy"[i % 2]] for i, v in enumerate(m.lupe))] if m.lupe else [])  # beim Unterstrich steht der Text darüber
        return any(a <= z[0] <= c and b <= z[1] <= d for a, b, c, d in felder)

    def _verweilt(self, jetzt: float) -> None:
        for m in self._marken.values():
            if not m.zeigt or m.lupe_bis == float("inf"):  # solange er davon redet, bleibt sie ohnehin
                continue
            if self._drauf(m):
                m.bis, m.lupe_bis = max(m.bis, jetzt + NACH_MAUS_S), max(m.lupe_bis, jetzt + NACH_MAUS_S)
            elif jetzt >= m.lupe_bis:
                self._lupe_weg(m)

    def _lupe_weg(self, m: Marke) -> None:
        if m.nah:  # auch ohne Bild: Dann geht die Figur wieder heim
            m.nah, m.lupe = False, None
            m.form.pop("lupe", None)
            self.sende({"art": "lupe_weg", "id": m.id})

    # -- wegnehmen und nachsehen -------------------------------------------------------------------------------------------------------------
    def weg(self, nur: str = "") -> None:
        """nur "fluechtig": was nicht bleiben soll; "lektion": was zur Erklärung gehört; leer: alle."""
        passt = {"": lambda m: True, "fluechtig": lambda m: not m.bleibt and not m.lektion, "lektion": lambda m: m.lektion}[nur]
        with self._sperre:
            ids = [m.id for m in self._marken.values() if passt(m)]
            for i in ids:
                del self._marken[i]
            if ids:
                self.sende({"art": "marken_weg", "ids": ids})

    def notstopp(self) -> None:
        """Alles auf einmal weg, auch Wellen und Spuren. Schickt immer, auch ohne Marke: Die Bühne soll sicher leer sein."""
        with self._sperre:
            self._marken.clear()
            self.sende({"art": "marken_weg", "sofort": True})

    def nimm(self, ids) -> None:
        with self._sperre:
            if any((m := self._marken.get(i)) is not None and m.zeigt for i in ids):  # eine Stelle über zwei Zeilen hat zwei Striche: Sie geht als Ganzes
                ids = [*ids, *(i for i, m in self._marken.items() if m.zeigt)]
            da = [i for i in ids if self._marken.pop(i, None)]
            if da:
                self.sende({"art": "marken_weg", "ids": da})

    def vergiss_fluechtige(self) -> None:
        """Die Bühne räumt sie selbst ab (Haken am Ende einer Führung): nur nicht mehr verfolgen."""
        with self._sperre:
            self._marken = {i: m for i, m in self._marken.items() if m.bleibt or m.lektion}

    def _abgelaufen(self, jetzt: float) -> None:
        self._verweilt(jetzt)
        for m in [m for m in self._marken.values() if jetzt >= m.bis]:
            del self._marken[m.id]  # die Bühne hat ihre eigene Uhr dafür
            if m.zeigt:  # nur hier nicht: Wie lange sie bleibt, hängt an seiner Maus
                self.sende({"art": "marken_weg", "ids": [m.id]})

    def form(self, nummer: str) -> dict | None:
        """Wo die Marke jetzt steht (echte Pixel); None, wenn es sie nicht mehr gibt."""
        with self._sperre:
            m = self._marken.get(nummer)
            return dict(m.form) if m is not None and self.uhr() < m.bis else None

    def sichtbar(self, nummer: str) -> bool:
        with self._sperre:
            m = self._marken.get(nummer)
            return m is not None and not m.fort

    # -- der eigene Faden --------------------------------------------------------------------------------------------------------------------
    def _wecken(self) -> None:
        if not self._mit_faden:
            return
        if not self._da.is_set():  # was der Nutzer vorher tat, zählt nicht für diese Marke
            self._gezaehlt = self.welt.eingaben()
        if self._faden is None:
            self._faden = threading.Thread(target=self._lauf, daemon=True, name="marken")
            self._faden.start()
        self._bewegt = self.uhr()
        self._da.set()

    def _lauf(self) -> None:
        while True:
            self._da.wait()  # ohne Marke schläft er ganz
            try:
                self.blick()
            except Exception as e:
                self._melde("marken_blick", e)
                time.sleep(1.0)
            with self._sperre:
                if not self._marken:
                    self._da.clear()
            time.sleep(TAKT_S if self.uhr() - self._bewegt < 60 else TAKT_RUHIG_S)

    def _melde(self, wo: str, e: Exception) -> None:
        if self.protokoll is not None:
            self.protokoll.schreibe("fehler", name=wo, grund=repr(e)[:200])

    def blick(self) -> None:
        """Einmal nachsehen. Windows wird ohne Sperre gefragt, damit ein träges Programm nie den Auftrag aufhält."""
        jetzt = self.uhr()
        with self._sperre:
            self._abgelaufen(jetzt)
            offen = [m for m in self._marken.values() if m.fenster]
        if not offen or self.welt is None:
            return
        z, alt = self.welt.eingaben(), self._gezaehlt
        self._gezaehlt = z
        gerollt = {self.welt.fenster_bei(*z.rad_ort)} if z.rad != alt.rad else set()
        geblaettert = {self.welt.vorn()} if z.blaettern != alt.blaettern else set()
        geklickt = {self.welt.fenster_bei(*z.klick_ort)} if z.klicks != alt.klicks else set()
        staende = {h: self.welt.stand(h) for h in {m.fenster for m in offen}}
        for m in offen:
            tat = "rad" if m.fenster in gerollt else "" if m.fuehrt else "tasten" if m.fenster in geblaettert else "klick" if m.fenster in geklickt else ""
            if m.zeigt and tat:  # er klickt oder rollt selbst: Das gilt sofort
                with self._sperre:
                    self._lupe_weg(m)
            vorher = dict(m.form)
            try:
                urteil = "weg" if m.zeigt and tat == "klick" else self._urteil(m, staende[m.fenster], tat, jetzt)
            except Exception as e:  # ein Programm antwortet nicht: Im Zweifel ist die Marke weg
                self._melde("marke_pruefen", e)
                urteil = "weg"
            self._anwenden(m, urteil, vorher, jetzt)

    def _urteil(self, m: Marke, s: Stand | None, tat: str, jetzt: float) -> str:
        """"da", "weg" oder ein Grund, warum sie gerade nicht zu sehen sein darf. Schreibt die neue Lage in m.form."""
        if s is None:
            return "weg"
        if m.neu:
            m.neu, m.element = False, self.welt.element_bei(m.fenster, m.form)
            m.frage_ab = jetzt + ELEMENT_S
        if s.klein:
            return "minimiert" if m.element else "weg"
        if m.fort == "minimiert":  # wieder da: Das Element kann inzwischen anderswo stehen
            m.rahmen, m.pruefen, m.frage_ab = s.rahmen, True, 0.0
        gleich_gross = all(abs((s.rahmen[i + 2] - s.rahmen[i]) - (m.rahmen[i + 2] - m.rahmen[i])) <= 2 for i in (0, 1))
        gewandert = max(abs(a - b) for a, b in zip(s.rahmen, m.rahmen)) > 0
        anderer = titelkern(s.titel) != m.titel
        alt, m.rahmen, m.titel = m.rahmen, s.rahmen, titelkern(s.titel)
        if m.element is None:
            if tat or anderer or not gleich_gross:
                return "weg"
            if gewandert:
                m.form = mitgenommen(m.form, alt, s.rahmen)
        else:
            urteil = self._mit_element(m, alt, s.rahmen, gleich_gross, gewandert, anderer or bool(tat), tat == "rad", jetzt)
            if urteil != "da":
                return urteil
        return self._verdeckt(m)

    def _mit_element(self, m: Marke, alt, neu, gleich_gross: bool, gewandert: bool, unsicher: bool, rad: bool, jetzt: float) -> str:
        if gewandert and gleich_gross:  # das ganze Fenster wandert: sofort mit, Windows meldet das Element etwas später nach
            e = m.element
            lage = tuple(v + d for v, d in zip(e.lage, (neu[0] - alt[0], neu[1] - alt[1]) * 2))
            m.form, m.element, m.bewegt, m.frage_ab = mitgenommen(m.form, e.lage, lage), Element(e.griff, lage, e.name, e.sicher), jetzt, 0.0
            return "da"
        m.pruefen = m.pruefen or unsicher or not gleich_gross
        m.gerollt = m.gerollt or (jetzt if rad else 0.0)
        if unsicher or not gleich_gross or m.gerollt or jetzt >= m.frage_ab or jetzt < m.ruhe_ab + RUHE_S:
            m.frage_ab = jetzt + ELEMENT_S
            lage = self.welt.element_lage(m.element)
            if lage is None:
                return "weg"
            if lage == ():
                m.pruefen = True
                return "ausser Sicht"
            if max(abs(a - b) for a, b in zip(lage, m.element.lage)) > 1 and jetzt - m.bewegt > 0.3:
                e, breite = m.element, lambda q: (q[2] - q[0], q[3] - q[1])
                if not e.sicher and max(abs(a - b) for a, b in zip(breite(lage), breite(e.lage))) > 2:
                    return "weg"  # der Absatz ist neu umbrochen: Wo das Wort jetzt steht, weiss niemand
                m.form, m.element, m.ruhe_ab, m.pruefen = mitgenommen(m.form, e.lage, lage), Element(e.griff, lage, e.name, e.sicher), jetzt + RUHE_S, True
                m.gerollt = 0.0
            elif m.gerollt and jetzt - m.gerollt > 0.3:  # so lange darf Windows brauchen, bis es die neue Lage meldet
                if not m.element.sicher:
                    return "weg"  # gerollt, aber das Element steht: Dann hat sich sein Inhalt verschoben
                m.gerollt = 0.0
        if m.gerollt and not m.element.sicher:
            return "rollt"
        if jetzt < m.ruhe_ab:
            return "rollt"
        if m.pruefen:
            if not self.welt.element_trifft(m.element, *zielpunkte(m.form)[0]):
                return "nicht zu sehen"  # etwa unter eine feste Kopfzeile gerollt
            m.pruefen = False
        return "da"

    def _verdeckt(self, m: Marke) -> str:
        punkte = zielpunkte(m.form)
        fremd = sum(self.welt.fenster_bei(*p) != m.fenster for p in punkte)
        m.verdeckt = m.verdeckt + 1 if 2 * fremd > len(punkte) else 0
        return "verdeckt" if m.verdeckt >= 2 or (m.verdeckt and m.fort) else "da"  # erst beim zweiten Blick: Ein Hinweistext huscht oft nur vorbei

    def _anwenden(self, m: Marke, urteil: str, vorher: dict, jetzt: float) -> None:
        with self._sperre:
            if self._marken.get(m.id) is not m:
                return  # inzwischen weggeglitten oder gewischt
            if urteil not in ("da", "weg"):
                m.fort_seit = m.fort_seit if m.fort else jetzt
                if jetzt - m.fort_seit > FORT_S:
                    urteil = "weg"
            if urteil == "weg":
                del self._marken[m.id]
                self.sende({"art": "marken_weg", "ids": [m.id]})
                return
            if m.form != vorher:
                self._bewegt = jetzt
                if not m.leise:
                    l, o, r, u = kasten(m.form)
                    self.bei_umzug((l + r) / 2, (o + u) / 2)
                self.sende({"art": "marke_lage", "id": m.id, **{k: m.form[k] for k in ("x", "y", "x2", "y2")}, **({"fluechtig": True} if m.leise else {})})
            if bool(m.fort) != (urteil != "da"):
                self.sende({"art": "marke_sicht", "id": m.id, "an": urteil == "da"})
            m.fort = "" if urteil == "da" else urteil


# -- Windows -------------------------------------------------------------------------------------------------------------------------------------
BLAETTERN = (0x21, 0x22, 0x23, 0x24, 0x26, 0x28, 0x20, 0x0D)  # Bild auf, Bild ab, Ende, Pos1, Pfeil auf und ab, Leertaste, Enter
ABSCHLUSS = (0x0D, 0x09)
OHNE_EIGENE_WIRKUNG = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0x90, 0x91, *range(0xA0, 0xA6)}  # Umschalt, Strg, Alt, Feststell, Windows, Num, Rollen
TRAEGT_NICHT = {"document", "window", "pane", "list", "tree", "table", "datagrid", "tab", "scrollbar", "menubar", "toolbar"}  # ihr Inhalt rollt, sie selbst nicht


@dataclass
class _Eingabeblick:
    tick: int = -1
    ort: tuple[int, int] = (0, 0)
    unten: frozenset = frozenset()  # was beim letzten Blick gedrückt war: Auch das Loslassen meldet Windows als Eingabe
    zaehler: Zaehler = field(default_factory=Zaehler)


class Fensterwelt:
    """Was Marken und der geführte Modus von Windows wissen müssen. w: dirigent.windows, uia: dirigent.uia. stopptaste: deren Code, sie wird
    nie abgefragt, weil das der Notstopp-Schleife den Tastendruck wegnähme (GetAsyncKeyState meldet "seither gedrückt" nur einmal)."""

    def __init__(self, w, uia, stopptaste: int = 19):
        self.w, self.uia = w, uia
        self._blick, self._sperre = _Eingabeblick(), threading.Lock()
        self._programm = (0, "")  # das vordere Fenster und sein Programm: fünfundzwanzigmal je Sekunde fragt man das nicht neu
        self._tasten = [v for v in range(5, 255) if v != stopptaste]

    # -- Fenster --
    def fenster_bei(self, x: int, y: int) -> int | None:
        h = self.w.user32.WindowFromPoint(self.w.POINT(int(x), int(y)))
        h = self.w.wurzel(h) if h else None
        return int(h) if h and self.uia._pid(h) not in self.uia.EIGENE_PIDS else None

    def vorn(self) -> int:
        return int(self.w.user32.GetForegroundWindow() or 0)

    def zeiger(self) -> tuple[int, int]:
        p = self.w.POINT()
        self.w.user32.GetCursorPos(self.w.C.byref(p))
        return p.x, p.y

    def vorn_kennung(self) -> tuple[int, str, str]:
        """(Fenster, Titel, Programm) für "Hat sich etwas getan?"."""
        h = self.vorn()
        if h != self._programm[0]:
            self._programm = (h, self.w.prozess_von(h) if h else "")
        return h, self.w.titel_von(h) if h else "", self._programm[1]

    def stand(self, hwnd: int) -> Stand | None:
        w, u = self.w, self.w.user32
        if not u.IsWindowVisible(hwnd):  # auch bei einem geschlossenen Fenster 0
            return None
        verborgen = w.C.c_int(0)
        w.dwmapi.DwmGetWindowAttribute(hwnd, 14, w.C.byref(verborgen), 4)
        r = w.rahmen(hwnd)
        return Stand((r.left, r.top, r.right, r.bottom), w.titel_von(hwnd), bool(u.IsIconic(hwnd) or verborgen.value))

    # -- Elemente (UI Automation), nur im Faden der Marken --
    def element_bei(self, hwnd: int, form: dict) -> Element | None:
        auto, c = self.uia._auto(), None
        try:
            c = auto.ControlFromPoint(*zielpunkte(form)[0])
            if c is None or c.ProcessId in self.uia.EIGENE_PIDS:
                return None
            s, box, best, erstes = self.stand(hwnd), kasten(form), (0.0, None), None
            for _ in range(8):  # vom kleinsten nach aussen: das, was sich mit der Marke am besten deckt
                r = c.BoundingRectangle
                lage, typ = (r.left, r.top, r.right, r.bottom), self.uia._typ(c)
                e = Element(c, lage, c.Name or "", True)
                gleich = deckung(box, lage)
                best = max(best, (gleich, e), key=lambda t: t[0])
                if erstes is None and s and typ not in TRAEGT_NICHT and 4 * (r.right - r.left) * (r.bottom - r.top) <= (s.rahmen[2] - s.rahmen[0]) * (s.rahmen[3] - s.rahmen[1]):
                    erstes = Element(c, lage, e.name, f"{typ.capitalize()}Control".casefold() in {t.casefold() for t in self.uia.INTERESSANT})
                eltern = c.GetParentControl()
                if eltern is None or typ == "window":
                    break
                c = eltern
            return best[1] if best[0] >= AEHNLICH and form["form"] in ("kreis", "rahmen") else erstes
        except Exception:  # COM-Fehler: Dann haftet sie nur am Fenster
            return None

    def element_lage(self, e: Element) -> tuple | None:
        """Rechteck, () wenn ausser Sicht gerollt, None wenn es das Element nicht mehr gibt oder es jetzt anders heisst."""
        try:
            if (e.griff.Name or "") != e.name:
                return None
            r = e.griff.BoundingRectangle
            if e.griff.IsOffscreen or r.right <= r.left or r.bottom <= r.top:
                return ()
            return r.left, r.top, r.right, r.bottom
        except Exception:
            return None

    def element_trifft(self, e: Element, x: int, y: int) -> bool:
        """Liegt an dieser Stelle wirklich das Element oder ein Teil davon?"""
        auto = self.uia._auto()
        try:
            c = auto.ControlFromPoint(int(x), int(y))
            for _ in range(8):
                if c is None:
                    return False
                if auto.ControlsAreSame(c, e.griff):
                    return True
                c = c.GetParentControl()
        except Exception:
            pass
        return False

    # -- Eingaben, nur gezählt --
    def _letzte_eingabe(self) -> int:
        C, DWORD = self.w.C, self.w.DWORD

        class LASTINPUTINFO(C.Structure):
            _fields_ = [("cbSize", DWORD), ("dwTime", DWORD)]
        info = LASTINPUTINFO(C.sizeof(LASTINPUTINFO), 0)
        self.w.user32.GetLastInputInfo(C.byref(info))
        return info.dwTime

    def eingaben(self) -> Zaehler:
        """Für die Marken und den geführten Modus zusammen, aus zwei Fäden: Windows meldet jeden Druck nur dem Ersten, der fragt."""
        frage = self.w.user32.GetAsyncKeyState
        with self._sperre:
            b, alt = self._blick, self._blick.zaehler
            tick = self._letzte_eingabe()
            if tick == b.tick:
                return alt
            p = self.w.POINT()
            self.w.user32.GetCursorPos(self.w.C.byref(p))
            ort, z = (p.x, p.y), Zaehler(**vars(alt))
            stand = {v: s for v in (1, 2, 4, *self._tasten) if (s := frage(v)) & 0x8001}
            neu = {v for v, s in stand.items() if s & 1 or v not in b.unten}
            erstes_mal, war_unten = b.tick == -1, b.unten
            b.tick, b.unten = tick, frozenset(v for v, s in stand.items() if s & 0x8000)
            if not erstes_mal:
                if neu & {1, 2, 4}:
                    z.klicks, z.klick_ort = z.klicks + 1, ort
                neu -= OHNE_EIGENE_WIRKUNG | {1, 2, 4}
                z.tasten += bool(neu)
                z.blaettern += bool(neu & set(BLAETTERN))
                z.abschluss += bool(neu & set(ABSCHLUSS))
                if ort == b.ort and not stand and not war_unten:
                    z.rad, z.rad_ort = z.rad + 1, ort  # Eingabe ohne Zeigerweg und ohne Taste: das Rad (oder zwei Finger auf dem Touchpad)
            b.ort, b.zaehler = ort, z
            return z
