"""Reflexe: was zu schnell ist, um es jedes Mal zu überlegen. Claude schreibt ein kleines Programm, Morph übt es sichtbar, und danach läuft es ohne Claude.

Vier Teile:
- Boden: was Windows dafür können muss (schnell hinsehen, eine Taste, ein Klick). Im Test eine Attrappe.
- Sperre: was ein Reflex darf. Sie fragt nie, sie lässt es bleiben: Was der Pförtner nicht ohne Frage erlaubt, tut kein Reflex.
- Lauf: ein Programm einmal laufen lassen, mit Sinnen und Händen, und messen, was dabei herauskam.
- Reflexe: die Sammlung (reflexe.json), das Üben über mehrere Versuche, und welcher Satz welchen Reflex meint.

Gerechnet wird in reflexsprache.py, nie mit Python selbst. Ein Reflex gilt nur für das eine Fenster, in dem er gelernt wurde; Bilder bleiben im Speicher und verlassen den PC nie. Angehalten wird innerhalb
eines Bildes: "Stopp", Escape, die Stopp-Taste, eine Mausbewegung, ein anderes Fenster oder das Ende der Zeit. Gehaltene Tasten gehen dabei immer hoch.
Dieses Modul lädt erst, wenn Reflexe eingeschaltet sind ([versuche] reflexe), die Sprache erst beim Üben oder Laufen.
"""
from __future__ import annotations

import base64
import json
import math
import re
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

from .konfig import _schreibe_ganz
from . import reflexlage, reflexzufall
from .reflexmuster import ANGABEN, LENKEN, STEUERN, fehlt
from .reflexspur import Verfolger
from .reflexwirkung import Wirkung
from .pfoertner import (ALT, CHAT_PROGRAMME, CHAT_TITEL, CTRL, DEL, ENTER, ERLAUBT, ESC, F4, KNOPF_TYPEN, KONSOLENSEITE, MAIL, MAIL_TITEL, POSTEINGANG, STARTSUCHE, SUPER, TAB, TERMINALS, Lage, adressfeld, geschuetzt, gesperrt,
                        glatt, pruefe, schritte, sucht, titel_kern, titel_wort, unter_leuten, zahlungsdaten)

UEBT_MAX_S = 900.0  # so lange übt er höchstens am Stück, ohne dass der Nutzer nochmals etwas sagt
KURZ_UEBEN_S, LUFT = 10.0, 1.03  # so lange dauert ein Versuch, bei dem nur zählt, wie viele Handgriffe je Sekunde wirken: Das sieht man in wenigen Sekunden; erst so viel mehr ist besser und nicht Zufall
OHNE_FORTSCHRITT, VERSUCHE_MAX, FEHLSTARTS_MAX = 4, 40, 6  # Er übt, bis es sitzt oder so viele Versuche hintereinander nichts besser machten; Notbremse; so oft darf dazwischen ein Programm gar nicht erst laufen
UEBEN_S, UEBEN_MAX_S, SOFORT_MAX_S, LAUF_MAX_S = 60, 60, 600, 900
ZIEL_MAX_S = 120  # so lange darf ein Versuch nur dauern, wenn der Nutzer ein Ziel nannte, das Zeit braucht
HINTEN_AB_S, HINTEN_S = 10.0, 4.0  # frühestens dann, und wenn er so lange unter der Hälfte dessen liegt, was der beste zur selben Zeit hatte, bricht ein Versuch ab
STAND, STAND_S = "stand", 0.5  # so heisst das Feld um die Zahl, die das Spiel selbst als Erfolg zeigt; so oft liest er sie ab
DREH_S, DREH_MEHR_S, DREH_MAX_S = 90.0, 30.0, 180.0  # so lange dreht er nach einer Runde selbst an den Zahlen; je Verbesserung etwas länger; höchstens
ABSCHNITT_S, ABSCHNITT_KURZ_S = 10.0, 5.0  # so lange spielt er mit einem Wert; wo schon die Wirkung der Handgriffe zählt, genügt die Hälfte
KLEIN_S, KLEIN = 4.0, 0.1  # so lange spielt er höchstens in einem Feld, das kleiner ist als dieser Teil des Fensters, wenn darin keine Wirkung zu erkennen ist
ZURUF_S = 3.0  # so lange spielt er noch weiter, wenn der Nutzer mitten in einer Runde etwas sagte
MUESSIG_S = 6.0  # beim Üben: Tut er so lange nichts mehr (und viermal so lange wie je zuvor), ist die Partie wohl aus, auch wenn sich im Bild noch etwas bewegt
VERZEIHT_S = (1.5, 6.0)  # so lange dürfen Fehler im Programm am Stück dauern: bevor je ein Bild gelang, und danach
TAKT_S = 0.012  # so oft sieht er nach, ob er anhalten soll
GIL_S = 0.001  # so lange lässt ihn ein anderer Faden, der gerade rechnet, höchstens warten (Python: 5 ms). Nach jedem Foto und jeder Pause muss er wieder an die Reihe kommen; gemessen mit einem fleissigen Faden: 12.3 statt 4.9 ms je Runde
FOKUS_S, TITEL_WEG_S = 1.0, 0.25  # so alt darf sein, was Windows über den Cursor sagte; so lange darf beim Wechsel gar kein Fenster vorn sein
BLICK_S, BILDTAKT_S = 0.004, 0.012  # wartet er auf eine Änderung: so lange mindestens von einem Blick zum nächsten; so weit auseinander müssen zwei gleiche Bilder liegen, damit es steht (knapp ein Bild des Bildschirms)
AB_ZURUECK, AB_VOR = 0.02, 0.14  # wann der erste Blick nach einem Handgriff beginnt, lernt er im Lauf (_blicke): sah er die Änderung schon, das nächste Mal um diesen Teil eines Fotos früher, sonst um diesen später
ESC_NACH_S = 0.05  # so lange nach dem eigenen Escape sagt Windows vielleicht noch, es sei unten; danach hat es der Nutzer gedrückt
HAND_S, ESC_S = 0.008, 0.7  # zwischen zwei Handgriffen; zwischen zwei Escape (zweimal schnell hiesse für Morph selbst: anhalten)
MERKT, FELDER_MAX, NOTIZEN, ZELLEN = 60, 12, 30, 64
RUHE_S = 0.8, 60.0  # so alt ist das Bild von vorher mindestens, damit eine Uhr darin weitergerückt ist, und höchstens
FORMAT = 3  # der Datei: Kommt etwas dazu, das ältere Fassungen nicht kennen, steigt die Zahl
VERSION, FRUEHER_MAX = ("programm", "felder", "mass", "groesse", "ziele", "geht", "geht_nicht", "urteil", "ergebnis", "ungemessen", "daneben", "einheit", "jetzt", "zuerst", "dauer", "versuche", "linie", "zeit"), 3  # was zu einem Programm gehört; so viele frühere hebt er auf
LETZTER_S = 600  # so lange weiss Claude noch, was beim letzten Lauf war
FERTIG = ("fertig", "steht", "zeit")  # so endet ein Lauf, der von selbst zu Ende war
ENDE = {"fertig": "das Programm war zu Ende", "steht": "zuletzt änderte sich nichts mehr", "zeit": "die Zeit war um", "stopp": "der Nutzer sagte Stopp", "esc": "der Nutzer drückte Escape", "maus": "der Nutzer nahm die Maus", "fenster": "ein anderes Fenster kam nach vorn",
        "gesperrt": "dort darf kein Reflex weitermachen", "anders": "es sah anders aus als beim Lernen", "fehler": "das Programm hatte einen Fehler", "wirkungslos": "nichts wirkte", "verrutscht": "das Feld lag nicht mehr dort, und er fand es nicht sicher wieder"}
WORAN = {"fenster": "nachsehen", "gesperrt": "selbst", "anders": "nachsehen", "fehler": "umschreiben", "maus": "warten", "wirkungslos": "nachsehen", "verrutscht": "nachsehen"}  # sonst hielt ihn etwas an, und was er dann tut (Texte reflex.woran und reflex.dann)
PILLE_AB_MS, KURZ_S = 1200, 3.0  # dauerte einer zuletzt so kurz, genügt am Anfang das Sternchen, und die Pille mit "Stopp" kommt erst nach dieser Zeit; jeder andere steht sofort mit Namen, Zahl und Stopp da
STEHT_S, STEHT_GRIFFE, WARTET_S = 6.0, 12, 15.0  # wartet: beim Üben so lange ohne Handgriff und ohne Änderung; ändert sich so lange nichts im Bild, obwohl er so oft hingriff, ist das Spiel aus, oder es nimmt ihn nicht an
FREMD_ANTEIL = 0.5  # so viele Zellen in Farben, die er nie sah: Dann ist es nicht mehr dasselbe
GLEICH = 34  # so weit darf eine Farbe je Kanal abweichen
ABGEHOBEN, FLECKEN_MAX = 40, 60  # so weit weicht ein Fleck vom Grund ab (flecken); so viele nennt es höchstens
# Eine Fläche (_stelle_ok): so lange gilt, was Windows dort sagte; so alt darf das Bild sein, das für einen Klick bürgt; so gross ist der Fleck darum herum, der glatt sein muss (halbe Kante)
FLAECHE_S, FLAECHE_BILD_S, GLATT_PX = 1.0, 0.25, 5
ANBLICK_PX, ANBLICK_RUCKT = 14, 2  # so weit um den Klick muss es gleich aussehen, und um so viel darf es verschoben sein
FLAECHE_LANG_S = 3.0  # antwortet Windows langsam (eine grosse Seite), gilt die Antwort so lange, wie die nächste braucht, höchstens so lang
ENG_AB, ENG_RAND, ENG_ANTEIL = 6, 48, 0.5  # ohne felder: Nach so vielen Bildern mit einer Änderung fotografiert er nur noch, wo sich etwas tat, mit so viel Rand, und nur, wenn das weniger als dieser Teil des Fensters ist
SPRUNG_PX, ZWEIMAL = 60, frozenset({1, 4, 12})  # so weit zieht ein Ziel höchstens von einem Bild zum gleich nächsten; bei diesen Suchen macht er zwei Bilder hintereinander: Bewegt sich, was er sucht?
ALT_S, ALT_MAX_S, ALT_LANG_S, SELBE_PX = 0.35, 1.5, 1.0, 8  # so lange kann nach einem Klick noch das Bild von davor dastehen (das Dreifache dessen, was die Seite sonst braucht); so nah ist es dieselbe Stelle
FLAECHEN = frozenset({"document", "pane", "group", "custom", "image", "window"})  # so nennt Windows, was kein Bedienelement ist

# Sinne, Hände und was er über sich selbst meldet: Name -> Angaben (? darf fehlen). Mehr kann ein Reflex nicht
KANN = {
    "raster": ("feld",), "farbe": ("ort", "y?", "zeile?"), "aehnlich": ("a", "b", "abstand?"), "finde": ("bild", "im?"), "flecken": ("feld", "farbe?"), "groesse": ("ort", "y?", "zeile?"), "zahl": ("feld",), "text": ("feld",), "wechsel": ("feld",), "zeit": (), "bildzeit": (), "stell": ("name", "wert", "von?", "bis?"),
    "taste": ("name", "mal?"), "halte": ("name", "sekunden"), "druecke": ("name", "mal?"), "unten": ("name",), "tasten": ("namen",), "los": ("name?",), "klick": ("ort", "y?", "zeile?"), "doppelklick": ("ort", "y?", "zeile?"), "ziehe": ("von", "nach"),
    "warte": ("sekunden?",), "warte_bis": ("feld", "sekunden?"), "warte_neu": ("ort", "sekunden?"), "punkte": ("n",), "sitzt": ("name", "ja?"), "zeige": ("ort", "y?", "zeile?"), "notiz": ("wert",), "ende": (), "maus": ("ort", "y?", "zeile?"), "dreh": ("dx", "dy?"), "blind": (),
    "steuere": ("feld", "ich", "hin?", "weg?", "mit?", "neu?", "abstand?", "sekunden?"),
    "tippe": ("was", "danach?", "wo?", "sekunden?"), "nummer": ("ort", "y?", "zeile?"), "deck_auf": ("ort", "y?", "zeile?"), "verdeckt": ("feld",)}
HAENDE = frozenset({"taste", "halte", "druecke", "unten", "tasten", "klick", "doppelklick", "ziehe", "dreh", "steuere", "tippe", "deck_auf"})  # davon sieht man gewöhnlich etwas
TASTEN = frozenset({"taste", "druecke", "halte", "unten", "tasten", "dreh", "steuere"})  # wer damit steuert, muss hinsehen
PROBEN, PROBEN_FLECK, OHNE_WIRKUNG = 3, 5, 6  # so oft versucht er eine Bedienung, die noch nie wirkte; auf Flecken etwas öfter, bis er weiss, welche die Ziele sind; so oft hintereinander darf nichts geschehen
SIEHT_S, GEGENPROBE_S = 0.3, 0.4  # so oft sieht er selbst hin, wenn das Programm es nicht tut; so lange hält er einmal still, um zu sehen, was sich von selbst bewegt
GENUG_PROBEN = 2  # so viele Bedienungen derselben Art prüft er einzeln
KENNT_ZIELE, BUNT = 5, 3  # nach so vielen Treffern weiss er, wie ein Ziel aussieht, ausser es gibt sie in so vielen Farben
START_S = 3.0  # so lange wartet er höchstens, bis eine neue Runde dasteht
NOCHMALS_S, ENDE_S = 0.5, 1.2  # steht so lange kein Ziel da, versucht er, was sonst dasteht; so lange steht mindestens etwas anderes da, bis er glaubt, dass es zu Ende ist
KEINE_ZIELE_S, BRUCH_S = 8.0, 1.0  # so lange darf keines kommen; so lange greift er nicht zu, wenn das Feld plötzlich anders aussieht
MISST = frozenset({"punkte", "sitzt", "steuere", "tippe"})  # damit zählt ein Programm selbst, was es brachte; sonst zählt, was wirkte
SCHAUT = frozenset({"zahl", "raster", "farbe", "finde", "flecken", "wechsel", "bildzeit", "warte_neu", "warte_bis", "nummer", "verdeckt"})  # danach kennt das Programm ein neues Bild
DEUTSCH = {"links": "left", "rechts": "right", "hoch": "up", "oben": "up", "runter": "down", "unten": "down", "leer": "space", "leertaste": "space", "eingabe": "Return", "umschalt": "shift"}


class Angehalten(Exception):
    """grund: stopp, esc, maus, fenster, gesperrt, anders, zeit, taste. text: ein Satz für Claude."""

    def __init__(self, grund: str, text: str = "", warum: str = ""):
        super().__init__(text or grund)
        self.grund, self.text, self.warum = grund, text or grund, warum  # warum: woran er das Ende erkannte, ein Wort fürs Protokoll


class _Ende(Exception):
    pass


class ReflexFehler(ValueError):
    """Ein Satz für Claude, was nicht ging."""


# -- Was darf ein Reflex? -----------------------------------------------------------------------------------------------------------------------------
def fenster_grund(prozess: str, titel: str, regeln) -> str:
    """Warum in diesem Fenster nie ein Reflex läuft, sonst "". Schnell: nur Name und Titel. Strenger als der Pförtner, denn hier fragt niemand nach."""
    p, t = prozess.lower(), glatt(titel)
    if grund := gesperrt(p, titel, regeln):
        return grund
    if titel_wort(titel, regeln, immer_zahlwoerter=True):
        return "eine Seite zum Bezahlen"
    if p in TERMINALS:
        return "ein Terminal"
    if p in STARTSUCHE:
        return "das Startmenü"
    if p in CHAT_PROGRAMME or p in regeln.enter_sendet and p != "applicationframehost.exe" or CHAT_TITEL.search(t) or unter_leuten(Lage(prozess, titel), regeln):
        return "ein Chat oder eine Seite, auf der andere mitlesen"
    if p in MAIL or MAIL_TITEL.search(t) or POSTEINGANG.search(t):
        return "ein Mailprogramm"
    return "ein Terminal in einer Webseite" if KONSOLENSEITE.search(t) else ""


STRG_FREI = frozenset({frozenset({CTRL, c}) for c in (*(ord(z) for z in "ACXVZYSBIUDFG"), 0x6B, 0x6D, 35, 36, 37, 38, 39, 40)})  # nie Ziffern und Tab: Im Browser wechseln sie die Seite
BRAUCHT_BLICK = frozenset({ENTER, TAB, DEL, 8, ESC})  # diese tun etwas: Vorher sagt Windows frisch, wo der Cursor steht


def tasten_grund(kombi: str, folge) -> str:
    """Warum ein Reflex diese Taste nie drückt, sonst "": nur einzelne Tasten und ein paar Kürzel, die im selben Fenster bleiben."""
    if folge is None or len(folge) != 1:
        return f"eine Taste '{kombi[:20]}' gibt es nicht; eine Taste je Aufruf, etwa left, space, a, Return, ctrl+s"
    s = folge[0]
    if SUPER in s or ALT in s:
        return f"{kombi} verlässt vielleicht das Fenster"
    if CTRL in s and s not in STRG_FREI and s not in ({CTRL, 16, 90}, {CTRL, 16, 83}):
        return f"{kombi} geht in einem Reflex nicht"
    return "F4 geht in einem Reflex nicht" if F4 in s else ""


# -- Was Windows dafür können muss --------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Fenster:
    hwnd: int
    prozess: str
    titel: str
    links: int
    oben: int
    breite: int
    hoehe: int


class Boden:
    """Die schnellen Handgriffe unter Windows. Alles in echten Pixeln. UNGEPRÜFT UNTER WINDOWS: "Prüf dich", Prüfung reflex, misst jeden davon."""
    uhr, schlafe, faeden = staticmethod(time.perf_counter), staticmethod(time.sleep), True

    def __init__(self, w, uia, hand, augen, regeln):
        self.w, self.uia, self.hand, self.augen, self.regeln = w, uia, hand, augen, regeln
        self._schirm = threading.local()
        self._prozesse: dict[int, str] = {}

    def vorn(self) -> int:
        return int(self.w.user32.GetForegroundWindow() or 0)

    def gehoert(self, hwnd: int, haupt: int) -> bool:
        """Ist hwnd dieses Fenster oder ein Dialog davon?"""
        return hwnd == haupt or bool(hwnd) and int(self.w.user32.GetAncestor(hwnd, 3) or 0) == haupt

    def titel(self, hwnd: int) -> str:
        return self.w.titel_von(hwnd)

    def prozess(self, hwnd: int) -> str:
        if hwnd not in self._prozesse:
            self._prozesse[hwnd] = self.w.prozess_von(hwnd)
        return self._prozesse[hwnd]

    def fenster(self, hwnd: int) -> Fenster:
        r = self.w.rahmen(hwnd)
        return Fenster(hwnd, self.prozess(hwnd), self.titel(hwnd), r.left, r.top, r.right - r.left, r.bottom - r.top)

    def eigenes(self, hwnd: int) -> bool:
        return hwnd in self.uia.EIGENE_HWNDS or self.uia._pid(hwnd) in self.uia.EIGENE_PIDS | self.uia.APP_PIDS

    def alle(self) -> list[Fenster]:
        return [Fenster(f.hwnd, f.prozess, f.titel, f.links, f.oben, f.rechts - f.links, f.unten - f.oben) for f in self.w.alle_fenster() if not self.eigenes(f.hwnd)]

    def nach_vorn(self, hwnd: int) -> bool:
        return self.w.nach_vorn(hwnd)

    def stelle(self, f: Fenster, breite: int, hoehe: int) -> Fenster:
        """Das Fenster so gross wie beim Üben, an seinem Platz oder so weit daneben, dass es ganz zu sehen ist. War es damals maximiert, wird es das wieder."""
        mx, my = f.links + f.breite // 2, f.oben + f.hoehe // 2
        flaechen = [m["arbeit"] for m in self.w.monitore()]
        l, o, r, u = next((a for a in flaechen if a[0] <= mx < a[2] and a[1] <= my < a[3]), flaechen[0])
        if breite >= r - l - 4 and hoehe >= u - o - 4:
            self.w.platziere(f.hwnd, "maximiert")
        else:
            self.w.setze_rechteck(f.hwnd, max(l, min(f.links, r - breite)), max(o, min(f.oben, u - hoehe)), breite, hoehe)
        return self.fenster(f.hwnd)

    def foto(self, l: int, o: int, b: int, h: int):
        """Dieser Teil des Bildschirms als Feld [Zeile, Spalte, Rot Grün Blau]. Nur im Speicher."""
        import numpy as np
        s = getattr(self._schirm, "s", None)
        if s is None:
            s = self._schirm.s = self.augen._mss.mss()  # einmal je Faden: Neu öffnen kostete jedes Bild eine Tausendstelsekunde
        roh = s.grab({"left": l, "top": o, "width": b, "height": h})
        return np.frombuffer(roh.raw, np.uint8).reshape(h, b, 4)[:, :, 2::-1]  # raw statt bgra: Das wäre noch eine Kopie, bei einem grossen Feld 15 MB je Bild

    def fertig(self) -> None:
        """Nach einem Lauf, im selben Faden: Windows bekommt zurück, was es fürs Fotografieren hergab."""
        s, self._schirm.s = getattr(self._schirm, "s", None), None
        if s is not None:
            s.close()

    def gesperrte(self) -> list[tuple[int, int, int, int]]:
        """Wo gerade gesperrte Fenster liegen (links, oben, rechts, unten): Auf jedem Bild sind sie schwarz. Dauert einige Tausendstel, darum nicht je Bild."""
        return [(f.links, f.oben, f.rechts, f.unten) for f in self.augen.hole_fenster() if not f.klein and gesperrt(f.prozess, f.titel, self.regeln) and f.prozess.lower() != "textinputhost.exe"]

    def lage_fokus(self) -> Lage:
        return self.uia.lage_fokus()

    def lage_bei(self, x: int, y: int) -> Lage:
        return self.uia.lage_flink(x, y)

    def fenster_bei(self, x: int, y: int) -> int:
        return int(self.w.wurzel(self.w.user32.WindowFromPoint(self.w.POINT(x, y))) or 0)

    def runter(self, kombi: str) -> None:
        self.hand.druecke(kombi)

    def hoch(self, kombi: str) -> None:
        self.hand.lass(kombi)

    def klick(self, x: int, y: int, art: str) -> None:
        self.hand.klick(x, y, art)

    def klick_flink(self, x: int, y: int) -> None:
        """Ein Linksklick ohne die zwei Hundertstel Ruhe, die eine gewöhnliche Mausbewegung bekommt."""
        self.hand.klick_flink(x, y)

    def ziehe(self, x0: int, y0: int, x1: int, y1: int) -> None:
        self.hand.ziehe(x0, y0, x1, y1)

    def bewege(self, x: int, y: int) -> None:
        self.hand.bewege(x, y)

    def schiebe(self, dx: int, dy: int) -> None:
        self.hand.schiebe(dx, dy)

    def maus_merken(self) -> None:
        self.hand.maus_merken()

    def maus_genommen(self) -> bool:
        return self.hand.uebernommen()

    def maus_frei(self) -> None:
        self.hand.loslassen()

    def esc(self) -> bool:
        return self.w.gedrueckt("esc")

    def spricht(self) -> bool:
        return self.hand.sprechtaste()  # mit gehaltener Umschalttaste käme jede Taste anders an


# -- Was ein Reflex kennt -----------------------------------------------------------------------------------------------------------------------------
ARTEN = ("raster", "stelle", "bild")


@dataclass
class Feld:
    """Ein Ort im Fenster, in echten Pixeln ab seiner linken oberen Ecke."""
    name: str
    art: str
    x: float
    y: float
    b: float
    h: float
    spalten: int = 0
    zeilen: int = 0
    farben: list = field(default_factory=list)  # die Farben eines Rasters; an Stelle 0 der leere Grund
    bild: str = ""  # Pixel eines gesuchten Bildes: "Breite x Höhe:base64"
    umriss: dict | None = None  # woran er es wiederfindet, wenn es verrutscht ist (reflexlage.py)

    def mitte(self) -> tuple[float, float]:
        return self.x + self.b / 2, self.y + self.h / 2

    def zelle(self, spalte: float, zeile: float) -> tuple[float, float]:
        return self.x + (spalte + 0.5) * self.b / self.spalten, self.y + (zeile + 0.5) * self.h / self.zeilen

    def daten(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in ("", [], 0, None)} | {"x": round(self.x, 2), "y": round(self.y, 2)}

    @classmethod
    def von(cls, d: dict) -> "Feld":
        f = cls(str(d["name"])[:40], d["art"], *(float(d[k]) for k in ("x", "y", "b", "h")), int(d.get("spalten") or 0), int(d.get("zeilen") or 0), [[int(v) for v in x[:3]] for x in d.get("farben") or []][:40], str(d.get("bild") or ""))
        if f.art not in ARTEN or not (0 < f.b < 20000 and 0 < f.h < 20000 and -20000 < f.x < 20000 and -20000 < f.y < 20000) or f.art == "raster" and not (0 < f.spalten <= ZELLEN and 0 < f.zeilen <= ZELLEN):
            raise ValueError("Feld")
        f.umriss = d["umriss"] if type(d.get("umriss")) is dict and reflexlage.gueltig(d["umriss"]) else None
        return f


@dataclass
class Bogen:
    """Was bei einem Versuch herauskam."""
    ende: str = "fertig"  # fertig, steht, zeit, fehler, stopp, esc, maus, fenster, gesperrt, anders
    text: str = ""
    warum: str = ""  # bei steht: ersetzt, keine_ziele, ohne_wirkung, bild_steht; bei einem Fehler seine Art (reflexsprache.kennwort)
    stelle: str = ""  # wo im Code von Morph er herkam
    sekunden: float = 0.0
    punkte: float | None = None
    griffe: dict = field(default_factory=dict)  # Name -> wie weit daneben, 0 heisst: sitzt
    kurve: list = field(default_factory=list)  # (Sekunde, Punkte)
    bahn: list = field(default_factory=list)  # wo er hingriff, 0..1 im Fenster
    notizen: list = field(default_factory=list)
    haende: int = 0
    klicks: int = 0
    gewirkt: int | None = None  # wie viele Handgriffe etwas bewirkten (reflexwirkung.py); None: Das lässt sich nicht sagen
    fehl: int = 0  # wie viele nichts
    abgeleitet: bool = False  # punkte zählt nicht das Programm, sondern was wirkte, je Sekunde
    bedienung: dict = field(default_factory=dict)  # je Bedienung (wirkte, ohne Wirkung)
    ergebnis: float | None = None  # was das Spiel selbst dafür anzeigte, von Claude aus dem Bild gelesen: Das gilt vor allem anderen
    farben: list = field(default_factory=list)  # [Farbe, wie viele Klicks darauf], wenn er sich die Ziele selbst suchte
    fuellt: float = 0.0  # dann auch: So viel des Felds füllt eine einzige Farbe
    gesehen: str = ""  # tat er gar nichts: was sich in seinen Feldern abhob, mit Farbe und Ort, für Claude, nie ins Protokoll
    gelesen: bool = False  # punkte ist der Stand, den er selbst im Bild ablas, nicht, was das Programm zählte
    anfang: float = 0.0  # so stand er zu Beginn
    stand_da: float | None = None  # was nach dem Lauf dastand, wie Claude es las; ergebnis ist davon, was dieser Lauf brachte
    von_vorn: bool = False  # vor diesem Lauf drückte er den Knopf für eine neue Partie
    eigene: float | None = None  # was das Programm mit punkte() zählte, wenn der Stand gilt
    stand_bild: object = None  # die Anzeige am Schluss, nur im Speicher: Daraus lernt er ihre Ziffern, wenn Claude sie las
    verziehen: dict = field(default_factory=dict)  # Fehler im Programm, die ein Bild kosteten und nicht die Runde: Satz -> wie oft
    abgebrochen: str = ""  # warum ein Versuch aufhörte, ehe seine Zeit um war: Er lag klar hinter dem besten
    blindlings: bool = False  # Tasten der Reihe nach, ohne einmal hinzusehen: ein Handgriff, kein Reflex
    unbekannt: bool = False  # er tat etwas, und niemand weiss, ob es wirkte: keine Wirkung zu sehen, keine Punkte, kein Schritt
    knopf: tuple | None = None  # mitten im Spiel stand plötzlich ein Knopf da: (x, y) am Bildschirm, der für die nächste Runde
    messbar: bool = True  # sagt "wirkte" hier etwas darüber, ob es gut war? Nicht, wenn sich ohnehin alles bewegt oder er blind tippte
    mess_s: float = 0.0  # vom ersten Handgriff bis zum letzten, der wirkte: So lange ging die Runde wirklich
    gesteuert: int = 0  # so viele Handgriffe beim Steuern (reflexsteuern.py); gelenkt: je Taste (gewirkt, nicht); partien: was jede Partie brachte; gelernt_ueber: was die Tasten hier tun, in Worten
    gelenkt: dict = field(default_factory=dict)
    partien: list = field(default_factory=list)
    gelernt_ueber: str = ""
    steuerte: bool = False
    dazu: list = field(default_factory=list)  # Farben, denen er von sich aus ausweicht
    sonst_da: str = ""  # was sich im Feld noch bewegte, das niemand nannte
    einheit: str = ""  # was punkte dann sind, wenn er es selbst zählte
    bilder: int = 0
    laengstes_ms: float = 0.0  # so lange rechnete er höchstens an einem Bild
    zeiten: dict = field(default_factory=dict)  # Sekunden je Teil (TEILE); der Rest ist rechnen
    ohne: list = field(default_factory=list)  # wann er bemerkte, dass ein Handgriff nichts bewirkte, in Sekunden seit dem Start
    doppelt: list = field(default_factory=list)  # dieselbe Stelle oder Taste nochmals, ehe sich nach dem ersten Mal etwas änderte
    ungesehen: int = 0  # Klicks ohne einen neuen Blick seit dem Handgriff davor
    mass: dict = field(default_factory=dict)  # foto_ms, feld_px, ganz_ms (das ganze Fenster), klein_ms (32 mal 32 Pixel), alter_ms, antwort_ms, px_s: was die Tempofrage entscheidet (Lauf._abrechnen)

    @property
    def sitzen(self) -> int:
        return sum(1 for d in self.griffe.values() if d == 0)

    def zahlen(self) -> dict:
        """Fürs Protokoll, nur Zahlen: Damit lässt sich auch auf einem fremden PC sagen, was ihn bremst."""
        n = max(self.haende, 1)
        return {"klicks": self.klicks, "doppelt": len(self.doppelt), "ungesehen": self.ungesehen, "ms_je_griff": {k: round(1000 * v / n, 1) for k, v in self.zeiten.items() if v}, **self.mass}

    def luft(self) -> str:
        """Was sich mit Üben deutlich bessern liesse, gemessen; "": nichts Auffälliges."""
        n = (self.gewirkt or 0) + self.fehl
        if self.gewirkt is not None and n >= 5 and self.fehl >= 0.2 * n:
            return f"{self.fehl} von {n} Handgriffen bewirkten nichts"
        if self.haende >= 5 and self.zeiten.get("eigene", 0) > 0.3 * self.sekunden:
            return f"{self.zeiten['eigene']:.0f} von {self.sekunden:.0f} s wartete er, weil es so im programm steht"
        return ""

    def diagnose(self) -> str:
        """Wofür die Zeit draufging und was nichts bewirkte: Damit sieht Claude selbst, was er als Nächstes ändert. Nur Gemessenes, für jede Aufgabe gleich, ohne Lösung und ohne eine Zahl, die eine Grenze wäre."""
        if self.steuerte:
            from .reflexsteuern import bericht
            return bericht(self)
        if not self.haende:
            return ""
        n, m = self.haende, self.mass
        teile = sorted(((v, k) for k, v in self.zeiten.items() if v / n >= 0.0005), reverse=True)
        klein = f"; ein ganz kleines Bild kostete hier {m['klein_ms']:g} statt {m['foto_ms']:g} ms" if "klein_ms" in m and "foto_ms" in m else ""
        dazu = {"schauen": f" ({self.bilder / n:.1f} Bilder zu {m.get('foto_ms', 0):g})"}
        aus = [f"Je Handgriff {1000 * self.sekunden / n:.0f} ms: " + ", ".join(f"{TEILE[k][0]} {1000 * v / n:.0f}{dazu.get(k, '')}" for v, k in teile) + "."]
        if teile:
            aus.append(f"Das Grösste ist {TEILE[teile[0][1]][0]}: {TEILE[teile[0][1]][1]}{klein if teile[0][1] == 'schauen' else ''}.")
        if klein and teile[0][1] != "schauen" and m["klein_ms"] < 0.5 * m["foto_ms"] and self.zeiten.get("schauen", 0) > 0.05 * self.sekunden:
            aus.append(f"Er fotografierte {m['feld_px'][0]} mal {m['feld_px'][1]} Pixel{klein}: Ein enges feld macht jeden Blick schneller.")
        if self.zeiten.get("eigene", 0) > 0.03 * self.sekunden and teile[0][1] != "eigene":
            aus.append(f"Dazu {TEILE['eigene'][0]}: {TEILE['eigene'][1]}.")
        if "antwort_ms" in m:
            aus.append(f"Vom Griff, bis eine Wirkung zu sehen war: {m['antwort_ms']} ms, " + ("aber wegen der eigenen Wartezeiten sah er nicht früher hin: Das Programm auf dem Schirm kann viel schneller antworten."
                                                                                              if self.zeiten.get("eigene", 0) > 0.03 * self.sekunden else "so lange braucht wohl das Programm auf dem Schirm."))
        if "alter_ms" in m:
            aus.append(f"Beim Griff war das Bild {m['alter_ms']} ms alt" + (f", und was er sucht, bewegt sich mit rund {m['px_s']} Pixeln je Sekunde: Es ist dann schon {m['px_s'] * m['alter_ms'] / 1000:.0f} Pixel weiter, und bis der Klick ankommt, noch mehr. "
                                                                            + (f"Darum hält er bei klick(f[0]) von selbst vor. Davon {m['vorgehalten'][0]} Treffer, {m['vorgehalten'][1]} daneben." if "vorgehalten" in m else
                                                                               f"{m['weg']} Treffer, {max(self.klicks - m['weg'], 0)} Klicks daneben.") if "px_s" in m else "."))
        if self.ohne and "px_s" not in m:
            aus.append(f"Ohne sichtbare Wirkung (daneben, zu früh, oder dort war nichts) blieben {self.fehl}, bemerkt nach {', '.join(f'{x:.1f}' for x in self.ohne[:4])}{' ...' if len(self.ohne) > 4 else ''} s.")
        if self.doppelt:
            aus.append(f"Nochmals gegriffen, ehe auf denselben Griff etwas zu sehen war: {len(self.doppelt)} Mal (nach {', '.join(f'{x:.1f}' for x in self.doppelt[:4])}{' ...' if len(self.doppelt) > 4 else ''} s).")
        if self.ungesehen:
            aus.append(f"Geklickt ohne neuen Blick seit dem Griff davor: {self.ungesehen} Mal.")
        if len(verschieden := sorted((f for f in self.farben if f[1] > 1), key=lambda f: -f[1])) > 1:  # im Bild wirkt auch ein falscher Klick: Darum steht hier, wonach er griff
            aus.append("Er klickte auf verschiedene Farben: " + ", ".join(f"{tuple(int(x) for x in f)} {n} Mal" for f, n in verschieden[:5]) + ". Ist nur eine davon richtig, waren die anderen Fehler, und das programm unterscheidet sie nicht.")
        return " ".join(aus)


TEILE = {  # wofür die Zeit draufging, und was das heisst
    "schauen": ("Schauen", "die Bilder, in denen Neues stand oder die das programm ohne warte_neu machte"), "finden": ("Finden", "im Bild suchen; ein kleineres feld oder eine feste farbe hilft"),
    "fragen": ("Nachfragen, was dort liegt", "das fragt er Windows an jeder neuen Stelle; auf derselben glatten Fläche entfällt es"), "greifen": ("Greifen", "Maus und Tasten selbst"),
    "warten": ("Warten auf eine Änderung", "so lange war noch nichts Neues zu sehen; das macht das Programm auf dem Schirm, nicht der Reflex"), "eigene": ("eigene Wartezeiten", "warte() und halte() aus dem programm; streichen oder durch warte_neu ersetzen"),
    "zeigen": ("Zeigen", "das Sternchen und der Stand für den Nutzer"), "rechnen": ("Rechnen", "das programm selbst; weniger Schleifen, weniger je Bild")}


# -- Bilder lesen ---------------------------------------------------------------------------------------------------------------------------------------
def geschwaerzt(bild, links: int, oben: int, gesperrt: list):
    """Gesperrte Fenster werden schwarz, bevor irgendetwas davon gelesen wird. bild beginnt bei (links, oben) am Bildschirm."""
    for l, o, r, u in gesperrt:
        x0, y0, x1, y1 = max(l - links, 0), max(o - oben, 0), r - links, u - oben
        if x1 > 0 and y1 > 0 and x0 < bild.shape[1] and y0 < bild.shape[0]:
            bild = bild if bild.flags.writeable else bild.copy()
            bild[y0:y1, x0:x1] = 0
    return bild


def farben_im_raster(bild, f: Feld, x0: float, y0: float):
    """Die Farbe in der Mitte jeder Zelle. bild beginnt bei (x0, y0) im Fenster. Je Zelle fünf Punkte und davon der mittlere: Eine Linie oder ein Glanz stört dann nicht."""
    import numpy as np
    zb, zh = f.b / f.spalten, f.h / f.zeilen
    aus = []
    for dx, dy in ((0, 0), (-.18, -.18), (.18, -.18), (-.18, .18), (.18, .18)):
        xs = np.clip((f.x - x0 + (np.arange(f.spalten) + .5 + dx) * zb).astype(int), 0, bild.shape[1] - 1)
        ys = np.clip((f.y - y0 + (np.arange(f.zeilen) + .5 + dy) * zh).astype(int), 0, bild.shape[0] - 1)
        aus.append(bild[np.ix_(ys, xs)])
    return np.median(np.stack(aus), axis=0).astype(np.int16)


def in_nummern(farben, palette: list, lernt: bool = True) -> tuple[list[list[int]], int]:
    """Aus Farben Nummern: 0 ist der leere Grund, jede andere Farbe hat ihre eigene Nummer, die bleibt. Neue kommen hinten dazu. Gibt auch, wie viele Zellen eine neue Farbe hatten."""
    import numpy as np
    zeilen, spalten = farben.shape[:2]
    flach = farben.reshape(-1, 3)
    if not palette:  # das erste Mal: Was am häufigsten vorkommt, ist der Grund
        einzeln, zahl = np.unique(flach // 16, axis=0, return_counts=True)
        haeufig = np.abs(flach // 16 - einzeln[int(zahl.argmax())]).max(axis=1) == 0
        palette.append([int(v) for v in np.median(flach[haeufig], axis=0)])
    neu, nummern = 0, np.full(len(flach), -1)
    while True:
        abstand = np.abs(flach[:, None, :] - np.array(palette, np.int16)[None, :, :]).max(axis=2)
        beste = abstand.argmin(axis=1)
        nummern = np.where(abstand.min(axis=1) <= GLEICH, beste, -1)
        fremd = np.flatnonzero(nummern < 0)
        if not len(fremd) or len(palette) >= 40:
            break
        if not neu:
            neu = len(fremd)
        palette.append([int(v) for v in flach[fremd[0]]])
    return [[int(n) for n in z] for z in nummern.reshape(zeilen, spalten)], neu


def merkpunkte(muster) -> list:
    """Die Punkte eines gesuchten Bildes, an denen man es zuerst erkennt: die, die sich am meisten vom Rest unterscheiden. Einmal je Bild, das kostet mehr als das Suchen."""
    import numpy as np
    m = muster.astype(np.int16)
    abstand = np.abs(m - np.median(m.reshape(-1, 3), axis=0)).sum(axis=2)
    return [tuple(int(v) for v in np.unravel_index(i, abstand.shape)) for i in np.argsort(-abstand, axis=None)[:: max(1, abstand.size // 40)][:24]]


def suche_bild(bild, muster, weit: int = 28, punkte: list | None = None) -> tuple[int, int] | None:
    """Wo in bild steht muster? Zuerst wenige Punkte überall, dann nur noch dort, wo sie passten. None, wenn nirgends."""
    import numpy as np
    H, B, h, b = *bild.shape[:2], *muster.shape[:2]
    if h > H or b > B:
        return None
    m, punkte = muster.astype(np.int16), punkte or merkpunkte(muster)
    y, x = punkte[0]
    ys, xs = np.nonzero(in_der_naehe([bild[y:H - h + y + 1, x:B - b + x + 1, k] for k in range(3)], m[y, x], weit))
    for stueck in (punkte[1:3], punkte[3:]):  # zuerst zwei, dann ist wenig übrig, und der Rest geht in einem Zug
        if not len(ys):
            return None
        if stueck:
            py, px = np.array(stueck).T
            gut = (np.abs(bild[ys[:, None] + py, xs[:, None] + px].astype(np.int16) - m[py, px]) <= weit).all(axis=(1, 2))
            ys, xs = ys[gut], xs[gut]
    if not len(ys):
        return None
    wie = [float(np.abs(bild[y:y + h, x:x + b].astype(np.int16) - m).mean()) for y, x in zip(ys[:200], xs[:200])]
    i = min(range(len(wie)), key=wie.__getitem__)
    return (int(xs[i]), int(ys[i])) if wie[i] <= weit * 0.6 else None


def ebenen(bild, schritt: int = 1) -> list:
    """Rot, Grün und Blau einzeln und am Stück im Speicher: So rechnet numpy damit rund zehnmal so schnell wie mit drei Werten je Pixel."""
    import numpy as np
    return [np.ascontiguousarray(bild[::schritt, ::schritt, k]) for k in range(3)]


def in_der_naehe(flaechen: list, farbe, weit: int):
    """Welche Pixel weichen in keinem Kanal mehr als weit von dieser Farbe ab?"""
    da = None
    for f, wert in zip(flaechen, farbe):
        unten, oben = max(int(wert) - weit, 0), min(int(wert) + weit, 255)
        gut = (f >= unten) & (f <= oben) if unten and oben < 255 else f >= unten if unten else f <= oben
        da = gut if da is None else da & gut
    return da


def abgehobenes(bild, farbe=None) -> list[tuple[float, float]]:
    return [(x, y) for x, y, _, _ in flecke(bild, farbe)]


def haeufigste(bild) -> tuple[tuple[int, int, int], float]:
    """Die häufigste Farbe und welchen Teil des Bilds sie füllt."""
    import numpy as np
    probe = bild[::4, ::4].reshape(-1, 3)
    grob = (probe >> 4).astype(np.int32) @ (256, 16, 1)
    c = np.median(probe[grob == np.bincount(grob, minlength=4096).argmax()], axis=0)
    return tuple(int(v) for v in c), float((np.abs(probe.astype(np.int16) - c.astype(np.int16)).max(axis=1) <= GLEICH).mean())


def _gruppen(kern, ys, xs) -> list[tuple[int, int, int, int]]:
    """Was zusammenhängt, als Kästen (oben, unten, links, rechts), die grössten zuerst, in Zellen zu drei Punkten. Gerechnet wird mit ganzen Strecken je Zeile: Ein Ziel, das fast das ganze Feld füllt, kostet dann nicht mehr als ein kleines."""
    import numpy as np
    if len(ys) > 20000:
        h, b = (kern.shape[0] + 2) // 3, (kern.shape[1] + 2) // 3
        voll = np.zeros((h * 3, b * 3), bool)
        voll[:kern.shape[0], :kern.shape[1]] = kern
        zy, zx = np.nonzero(np.logical_or.reduce([np.logical_or.reduce([voll[i::3, k::3] for k in range(3)]) for i in range(3)]))
        zellen = zy.astype(np.int64) * 100000 + zx
    else:
        zellen = np.unique((ys // 3).astype(np.int64) * 100000 + xs // 3)
    bruch = np.flatnonzero(np.diff(zellen) != 1)
    ab, bis = zellen[np.r_[0, bruch + 1]], zellen[np.r_[bruch, len(zellen) - 1]]
    n = len(ab)
    if n > 8000:  # lauter Krümel: ein Foto, ein Film
        return []
    reihe, links, rechts, zu = (ab // 100000).tolist(), (ab % 100000).tolist(), (bis % 100000).tolist(), list(range(n))

    def wurzel(i: int) -> int:
        while zu[i] != i:
            zu[i] = zu[zu[i]]
            i = zu[i]
        return i
    p = 0
    for i in range(n):
        z, l, r = reihe[i] - 1, links[i] - 1, rechts[i] + 1
        while reihe[p] < z or reihe[p] == z and rechts[p] < l:
            p += 1
        q = p
        while q < i and reihe[q] == z and links[q] <= r:
            a, b = wurzel(q), wurzel(i)
            zu[max(a, b)] = min(a, b)
            q += 1
    kasten = {}
    for i in range(n):
        k = kasten.setdefault(wurzel(i), [reihe[i], reihe[i], links[i], rechts[i], 0])
        k[1], k[2], k[3], k[4] = max(k[1], reihe[i]), min(k[2], links[i]), max(k[3], rechts[i]), k[4] + rechts[i] - links[i] + 1
    return [(o * 3, u * 3 + 3, l * 3, r * 3 + 3) for o, u, l, r, _ in sorted(kasten.values(), key=lambda k: -k[4])[:4 * FLECKEN_MAX]]


def flecke(bild, farbe=None) -> list[tuple[float, float, tuple, float]]:
    """Die Mitten, Farben und Grössen (die längere Seite) aller Flecken, die sich vom häufigsten Grund abheben, die auffälligsten zuerst; mit farbe nur die in dieser. Dünne Linien (ein Raster, ein Rand) zählen nicht."""
    import numpy as np
    schritt = max(1, round(min(bild.shape[:2]) / 420))
    flaechen = ebenen(bild, schritt)
    if farbe is None:
        probe = [f[::5, ::3].reshape(-1) for f in flaechen]
        r, g, b = (p >> 4 for p in probe)
        haeufig = int(np.bincount(r.astype(np.int32) * 256 + g.astype(np.int32) * 16 + b, minlength=4096).argmax())
        nah = (r == haeufig >> 8) & (g == (haeufig >> 4 & 15)) & (b == (haeufig & 15))
        grund = [int(np.median(p[nah])) for p in probe]
        da = ~in_der_naehe(flaechen, grund, ABGEHOBEN)
    else:
        grund, da = None, in_der_naehe(flaechen, farbe, GLEICH)
    if min(da.shape) < 3:
        return []
    kern = da[1:-1, 1:-1] & da[2:, 2:] & da[:-2, :-2] & da[2:, :-2] & da[:-2, 2:]  # was dünner ist als drei Punkte, fällt weg
    ys, xs = np.nonzero(kern)
    if not len(ys) or farbe is None and len(ys) > 0.5 * kern.size:  # ohne Grund gibt es nichts, wovon sich etwas abhebt; eine genannte Farbe darf so viel füllen, wie sie will
        return []
    aus = []
    for o, u, l, r in _gruppen(kern, ys, xs):
        maske = kern[o:u, l:r]
        zy, zx = np.nonzero(maske)
        mitte = len(zy) // 2
        c = tuple(int(f[o + 1 + zy[mitte], l + 1 + zx[mitte]]) for f in flaechen)
        staerke = (1.0 if grund is None else max(abs(v - g) for v, g in zip(c, grund)) * (1 + (max(c) - min(c)) / 255)) * len(zy) ** 0.5  # Buntes zählt doppelt: Ziele sind bunt, Schrift ist es selten
        aus.append((staerke, ((l + zx.min() + l + zx.max()) / 2 + 1.5) * schritt, ((o + zy.min() + o + zy.max()) / 2 + 1.5) * schritt, c, float(max(np.ptp(zx), np.ptp(zy)) + 1) * schritt))
    return [(float(x), float(y), c, g) for _, x, y, c, g in sorted(aus, reverse=True)[:FLECKEN_MAX]]


def packe(bild) -> str:
    return f"{bild.shape[1]}x{bild.shape[0]}:" + base64.b64encode(bild.tobytes()).decode()


def entpacke(text: str):
    import numpy as np
    groesse, _, roh = text.partition(":")
    b, h = (int(v) for v in groesse.split("x"))
    return np.frombuffer(base64.b64decode(roh), np.uint8).reshape(h, b, 3)


# -- Einmal laufen -----------------------------------------------------------------------------------------------------------------------------------------
class Lauf:
    """Ein Programm, ein Fenster, einmal. `halt` vom Hauptprogramm wirft, wenn der Auftrag zu Ende ist; hier wird daraus dasselbe wie aus jedem anderen Grund: loslassen, aufhören, sagen warum."""

    def __init__(self, boden, fenster: Fenster, felder: dict[str, Feld], quelle, regeln, stopp=lambda: False, hoechstens_s: float = UEBEN_S, melde=lambda **was: None, mass=(0.0, 0.0, 1.0, 1.0), lernt: bool = True, ziel=None):
        self.boden, self.fenster, self.felder, self.regeln, self.stopp, self.hoechstens_s, self.melde, self.lernt = boden, fenster, felder, regeln, stopp, hoechstens_s, melde, lernt
        self.druck_s = 0.004 if fenster.prozess.lower() in regeln.browser else 0.02  # ein Spiel, das selbst nachsieht statt zu warten, sieht nur, was ein Bild lang unten ist
        self.ziel = ziel  # beim Üben: Sind so viele Punkte da, ist der Versuch zu Ende
        self.ux, self.uy, self.fx, self.fy = mass  # so rechnet er zwischen dem Bild, das Claude sah, und dem Fenster
        self.programm, self.bogen = quelle, Bogen()
        self.aus: Angehalten | None = None
        self.unten: dict[str, bool] = {}
        self._sperre = threading.Lock()
        self._flaechen: dict[str, dict] = {}  # Feld -> {seit, farben, ort}: Dort sagte Windows eben, dass es eine harmlose Fläche ist (_stelle_ok)
        self._bild_um = self._bild_bis = -1e9
        self._schnell, self._stern_um = False, -1e9  # _schnell: Der letzte Klick brauchte keine neue Frage
        self._bild = self._davor = self._zuletzt = None  # (Feld aus Pixeln, x0, y0) im Fenster; davor: das vor dem letzten Handgriff; zuletzt: das letzte, nach dem das Programm sich richtete
        self._muster: dict[str, tuple] = {}  # gesuchte Bilder, ausgepackt
        self._stellen: tuple | None = None  # (links, oben, rechts, unten) um alle Orte (x, y), nach deren Farbe das Programm fragte: Sie kommen mit aufs Bild, statt dass er jedes Mal das ganze Fenster fotografiert
        self._eng: tuple | None = None  # ohne felder: der Teil des Fensters, in dem sich etwas tut
        self._fundort: dict[str, tuple] = {}  # wo ein gesuchtes Bild zuletzt war, und ob es sich lohnt, zuerst dort zu suchen
        self._grob, self._regt, self._regte = None, None, 0  # bis er den kennt: das letzte Bild grob; wo es sich änderte; wie oft
        self._innen, self._fotos, self._alter, self._tempi, self._paare, self._vorher_gesucht, self._suchen = 0.0, [], [], [], [], (0.0, []), 0  # für die Diagnose (_abrechnen)
        self._angesehen = False  # sah das Programm seit dem letzten Handgriff neu hin?
        self._foto_s, self._vorlauf = 0.0, 0.0  # so lange dauert ein Foto; so lange nach einem Handgriff beginnt das nächste
        self._fokus: tuple[float, Lage] | None = None
        self._fokus_ab = -1e9  # erst ein Blick nach diesem Augenblick zählt
        self._titel, self._seite = None, None  # Fenster und Titel; dasselbe ohne Zahlen: Manche Seite schreibt ihren Punktestand hinein, und es ist immer noch dieselbe
        self._klicks_offen: list[dict] = []  # Klicks auf Flecken, bei denen noch nicht zu sehen ist, ob sie wirkten: ort, um, farbe, wie es dort davor aussah
        self._ziele: list[list] = []  # [Farbe, wie oft ein Klick darauf etwas änderte, wie oft nicht]
        self._tot: list[tuple[float, float]] = []  # hier änderte ein Klick nichts: eine Aufschrift, eine Zahl
        self._leer_seit = None  # seit wann kein Ziel mehr da ist
        self._traf: list[float] = []  # wann er zuletzt traf
        self._groessen: list[float] = []  # so gross waren die letzten Ziele
        self._einfarbig: list[bool] = []  # waren die Ziele, die er traf, ein Fleck aus einer Farbe, ohne Aufschrift?
        self._kein_ziel: list[tuple[float, float]] = []  # dort liegt ein Knopf, wo bisher nur Ziele waren: nie drücken
        self._orte_traf: dict[tuple[int, int], int] = {}  # wo er traf, und wie oft
        self._ersetzt_seit = None  # seit wann etwas ganz anderes dasteht
        self._zweifel = False  # sechs Griffe hintereinander taten nichts; noch drei, dann ist Schluss
        self._fremde = 0  # so oft versuchte er seit dem letzten Treffer etwas, das nicht wie ein Ziel aussieht
        self._knoepfe = 0  # so oft klickte er auf etwas, das Windows einen Knopf nennt
        self.wirkung, self._ab, self._ganz = Wirkung(), (0, 0), None  # tat ein Handgriff etwas? Wo der Ausschnitt beginnt, den er sonst fotografiert; das ganze Fenster am Anfang
        self._greift = bool(self.programm.benutzt & HAENDE) if self.programm is not None else False
        self.blind = False  # das Programm sagt, dass man seine Handgriffe nicht sieht
        self._unklar: set[str] = set()  # ob diese etwas bewirken, lässt sich nicht sagen: Ausserhalb seiner Felder bewegt sich ohnehin alles
        self._aussen: set[str] = set()  # diese Bedienungen wirken ausserhalb seiner Felder
        self._mitten = None  # das ganze Fenster, während er schon spielte: Erkennt er sein Feld daran nicht wieder, taugt der Umriss nichts (eine Welt, die unter der Figur durchzieht)
        self.nahtlos = False  # eben erst lief er hier: Er braucht nicht nachzusehen, ob das Feld noch dort liegt
        self._anfang = None  # das ganze Fenster, als die Felder nachweislich dort lagen: daraus die Umrisse
        self._verrutscht = 0  # so oft fand er die Felder anderswo wieder
        self.zuruf, self._zuruf_um = lambda: False, None
        self.uebt, self._pause = False, 0.0  # eine Runde beim Üben; so lange war er bisher höchstens müssig
        self.gegen: list = []  # beim Üben die Kurve des besten Versuchs (Sekunden, Punkte): Liegt er klar dahinter, hört er auf
        self.stand = self.felder.get(STAND) if self.felder.get(STAND) is not None and self.felder[STAND].art == "stelle" else None
        self.felder = {n: f for n, f in self.felder.items() if f is not self.stand}  # er wird für sich fotografiert, und was sich darin ändert, ist nie eine Wirkung
        self.ziffern: list = []  # wie die Ziffern dieser Anzeige aussehen, wenn er sie von Claude lernte (reflexzahl.lerne)
        self._staende: list[tuple[float, float]] = []
        self._ende_ruht = False  # er beginnt gerade selbst eine neue Partie: Dass dort ein Knopf steht, weiss er
        self._ende_um, self._ende_nr, self._ende_schon = -1e9, 0, {}  # wo mitten im Fenster schon am Anfang ein Knopf stand (_ende_schritt)
        self.nur_knopf = False  # start nur drücken, wenn dort wirklich ein Knopf liegt: Diesen Ort fand er selbst
        self.start_name = self.wieder_name = None  # so hiess der Knopf dort, als er ihn zuletzt drückte: Heisst er jetzt anders, drückt er ihn nicht (reflexknopf.py)
        self.nur_flaeche = False  # ein Klick ins Spielfeld, nicht auf einen Knopf, der dort steht
        self._lenkt = quelle is not None and bool(quelle.benutzt & (TASTEN | {"maus"})) and not quelle.benutzt & {"klick", "doppelklick"}
        self._stand_um, self._eigene_kurve = -1e9, []
        self._hinten_seit, self._fehler_seit = None, (-1, 0.0)  # (so viele Durchgänge gelangen bis dahin, seit wann es ununterbrochen misslingt)
        self.verschoben = False  # die Felder lagen anders als gelernt, und er hat sie wiedergefunden
        self.ruhe = None  # das ganze Fenster, wie es war, als seit mindestens einer Sekunde niemand etwas tat (Reflexe._ruhig)
        self._gesperrt: list = []
        self._ziffern = ""  # was er zuletzt an Ziffern hintereinander tippte: Auch Taste für Taste gibt es keine Kartennummer
        self._gesehen = self._ohne_vorn = self._esc_um = self._hand_um = -1e9
        self._fertig = threading.Event()
        self.start: tuple[int, int] | None = None  # am Bildschirm: der Knopf, der eine neue Runde beginnt, nur beim Üben und nur, wenn Claude ihn nennt
        self._gesucht_um = -1e9  # wann er zuletzt nachsah, ob die Felder noch dort liegen
        self._gemeldet, self._gesucht = -1e9, []  # was flecken zuletzt fand
        self._probe, self._anders_um, self._griffe_da = None, 0.0, 0  # wie das Bild zuletzt aussah, und wann es sich zuletzt änderte
        self.von_aussen = quelle.benutzt if quelle is not None else frozenset()
        self._zieher: dict[tuple, Verfolger] = {}  # je Suche (Feld, Farbe): Was davon zieht umher, und worauf klickte er schon? (reflexspur.py)
        self._klick_s = 0.012  # so lange dauert es vom Zielen bis zum Klick
        self.getippt, self.woerter, self.umsonst, self.gesehenes, self.offen, self.wechselt_nach = {}, 0, 0, [], [], []  # für reflexlesen.py: was er in welchem Feld zuletzt las und tippte; wie viele Wörter ankamen; wie Bilder aussehen, die eine Nummer haben; was offen liegt
        self.zu, self.zu_nach, self.offen_um, self.gleiche, self.paare, self.ohne, self.streng = {}, 0.0, 0.0, [], 0, 0, False  # Merkaufgaben: wie eine Karte zu aussieht; wie schnell zwei verschiedene wieder zu sind; was er für ein Paar hielt und noch nicht nachsah; wie viele es waren
        self.wieder: tuple[int, int] | None = None  # beim Üben: wo am Bildschirm der Knopf für eine neue Partie liegt, wenn er es schon weiss
        self.steuerung, self.gelenk = None, None  # reflexsteuern.Steuerung, und was er von früher über die Tasten weiss

    # -- anhalten --
    def sieh_nach(self) -> None:
        """Soll er anhalten? Alle paar Tausendstel, aus einem eigenen Faden und vor jedem Handgriff. Sehr schnell: keine Frage an ein fremdes Programm."""
        if self.aus is not None:
            return
        b, jetzt = self.boden, self.boden.uhr()
        grund = None
        if self.stopp():
            grund = Angehalten("stopp")
        elif b.esc() and jetzt - self._esc_um > ESC_NACH_S:
            grund = Angehalten("esc")
        elif b.maus_genommen():
            grund = Angehalten("maus", "Der Nutzer hat die Maus genommen")
        elif not b.gehoert(vorn := b.vorn(), self.fenster.hwnd):
            if self._ohne_vorn < 0:
                self._ohne_vorn = jetzt
            if vorn or jetzt - self._ohne_vorn > TITEL_WEG_S:  # beim Wechsel zu einem Dialog ist kurz gar nichts vorn
                grund = Angehalten("fenster", "Ein anderes Fenster ist jetzt vorn")
        else:
            self._ohne_vorn = -1e9
            if (titel := (vorn, b.titel(vorn))) != self._titel:
                if warum := fenster_grund(b.prozess(vorn), titel[1], self.regeln):
                    grund = Angehalten("gesperrt", f"Hier läuft kein Reflex: {warum}")
                else:  # erst wenn feststeht, dass er hier darf: Sonst hielte der andere Faden den Titel schon für geprüft
                    self._fokus_ab, self._seite, self._titel = self.boden.uhr(), (vorn, re.sub(r"\d+(?:[.,:]\d+)*", "#", titel[1])), titel
            if grund is None and jetzt - self.beginn > self.hoechstens_s:
                grund = Angehalten("zeit")
        if grund is not None:
            self.aus = grund
            self.lass_alles()
        self._gesehen = jetzt

    def halt(self) -> None:
        if self.aus is None and self.boden.uhr() - self._gesehen > TAKT_S / 2:
            self.sieh_nach()
        if self.aus is not None:
            raise self.aus

    def _letzter_blick(self, px: int, py: int) -> None:
        """Unmittelbar vor der Maus: Seit der letzten Frage oder dem letzten Foto ist vielleicht etwas geschehen."""
        self.sieh_nach()
        self.halt()
        if not self.boden.gehoert(self.boden.fenster_bei(px, py), self.fenster.hwnd):
            raise Angehalten("fenster", "An dieser Stelle liegt ein anderes Fenster")

    def lass_alles(self) -> None:
        """Jede gehaltene Taste geht hoch, von welchem Faden aus auch immer."""
        with self._sperre:
            while self.unten:
                kombi, _ = self.unten.popitem()
                try:
                    self.boden.hoch(kombi)
                except Exception:  # die übrigen trotzdem
                    pass

    def _wache(self) -> None:
        naechste = 0.0
        while not self._fertig.wait(TAKT_S):
            try:
                self.sieh_nach()
                if self.boden.uhr() > naechste:
                    self._gesperrt, naechste = self.boden.gesperrte(), self.boden.uhr() + 0.25
            except Exception as e:  # weiss er nicht mehr, was vorn liegt, hört er auf
                self.aus = self.aus or Angehalten("fenster", f"Windows antwortet nicht ({type(e).__name__})")
                self.lass_alles()
                return

    def _fokus_wache(self) -> None:
        """Fragt Windows immer wieder, wo der Cursor steht. Das dauert manchmal lange, darum wartet kein Tastendruck darauf, solange die letzte Antwort frisch ist."""
        while not self._fertig.wait(0.2):
            self._frag_fokus()

    def _frag_fokus(self) -> None:
        seit = self.boden.uhr()
        try:
            lage = self.boden.lage_fokus()
        except Exception:
            lage = Lage(self.fenster.prozess, self.fenster.titel, lesbar=False)
        self._fokus = (seit, lage)

    def fokus(self, frisch: bool) -> Lage:
        """Wo steht der Cursor? frisch: erst eine Antwort auf eine Frage von jetzt."""
        ab = self.boden.uhr() if frisch else max(self._fokus_ab, self.boden.uhr() - FOKUS_S)
        if self._fokus is None or self._fokus[0] < ab:
            self._frag_fokus()
        return self._fokus[1]

    # -- laufen --
    def laufe(self) -> Bogen:
        b, bogen = self.boden, self.bogen
        self.beginn, faeden, dran = b.uhr(), [], sys.getswitchinterval()
        self.sieh_nach()
        try:
            self._gesperrt = b.gesperrte()
            if b.faeden:
                faeden = [threading.Thread(target=z, daemon=True, name=f"reflex-{z.__name__}") for z in (self._wache, self._fokus_wache, self._flaechen_wache, *([self._stand_wache] if self.stand is not None else []), *([self._ende_wache] if self._lenkt else []))]
                for f in faeden:
                    f.start()
                sys.setswitchinterval(min(dran, GIL_S))
            welt = {name: self._sinn(name) if name in SCHAUT else getattr(self, "_" + name) for name in KANN}
            from .reflexsprache import Fehler, kennwort
            try:
                self.halt()
                if self.start is not None:
                    self._neue_runde(*self.start, self.start_name)
                if self._greift and self.felder:
                    self._ganz = self._hinsehen(ganz=True)[0]
                    if not self.nahtlos:
                        self._finde_felder()
                    self._anfang = self._ganz
                    if self.ruhe is not None and self.ruhe.shape == self._ganz.shape:
                        l, o, r, u = self._bereich()
                        self.wirkung.vorher(self.ruhe[o:u, l:r], self._ganz[o:u, l:r])
                while True:
                    try:
                        self.programm.laufe(welt, self.halt, b.uhr, self._verzeih)
                    except _Ende:
                        pass
                    except Angehalten as e:
                        if self._naechste_partie(e):
                            continue
                        raise
                    break
                if not bogen.griffe and bogen.punkte is None:  # sonst misst das Programm selbst
                    self._wirkte_das_letzte()
            except Angehalten as e:
                bogen.ende, bogen.text, bogen.warum = e.grund, e.text, e.warum
            except Fehler as e:
                bogen.ende, bogen.text, (bogen.warum, bogen.stelle) = "fehler", str(e), kennwort(e)
            except OSError as e:  # Windows nahm einen Handgriff nicht an, meist, weil der Nutzer im selben Augenblick zur Maus griff
                bogen.ende, bogen.text = ("maus", "Der Nutzer hat die Maus genommen") if b.maus_genommen() else ("gesperrt", str(e)[:200])
                bogen.warum, bogen.stelle = kennwort(e)
            except Exception as e:  # ein Fehler hier drin: anhalten wie bei jedem anderen Grund, und sagen, wo
                bogen.ende, bogen.text = "fehler", f"Programmfehler {type(e.__cause__ or e).__name__} ({str(e)[:80]})"
                bogen.warum, bogen.stelle = kennwort(e.__cause__ or e)
        finally:
            sys.setswitchinterval(dran)
            self._fertig.set()
            if bogen.ende in (*FERTIG, "fehler"):
                self._stand_am_schluss()
            self.lass_alles()
            bogen.sekunden = round(b.uhr() - self.beginn, 2)
            self._abrechnen()
            b.maus_frei()
            b.fertig()
            for f in faeden:
                f.join(0.3)
        if bogen.ende not in ("stopp", "esc", "verrutscht"):
            self._merke_umrisse()
        if (bogen.warum == "keine_figur" or not (bogen.haende and (self.wirkung.treffer or bogen.gesteuert or self.woerter))) and self._greift and bogen.ende in (*FERTIG, "wirkungslos"):
            bogen.gesehen = self._was_da_ist()
        bogen.laengstes_ms = round(self.programm.zaehler.laengstes * 1000, 1)
        bogen.zeiten = {k: round(v, 3) for k, v in bogen.zeiten.items()} | {"rechnen": round(max(bogen.sekunden - sum(bogen.zeiten.values()), 0), 3)}
        if (w := self.wirkung).treffer + w.fehl:
            bogen.gewirkt, bogen.fehl, bogen.bedienung = w.treffer, w.fehl, {n: (ja, nein) for n, (ja, nein, _) in w.arten.items()}
            bogen.messbar = w.dort >= 0.5 * w.treffer or not w.selbst_bewegt and bogen.haende <= 3 * bogen.bilder
            bogen.mess_s = round(w.bis - w.von, 2) if w.von is not None and w.bis is not None else 0.0
        else:
            bogen.messbar = bool(bogen.griffe) or bogen.punkte is not None
        if self.steuerung is not None:
            from .reflexsteuern import abrechnen
            abrechnen(self)
        elif bogen.partien:
            from .reflexsteuern import je_partie
            bogen.partien.append({"s": round(bogen.sekunden - bogen.partien[-1]["um"], 1), "warum": bogen.text if bogen.ende == "steht" else "", "um": bogen.sekunden})
            je_partie(bogen)
        elif self.woerter + self.umsonst and bogen.punkte is None and not bogen.griffe:  # nach so vielen Wörtern stand dort ein anderes
            from .texte import T
            bogen.punkte, bogen.einheit, bogen.gewirkt, bogen.fehl, bogen.messbar = float(self.woerter), T("reflex.woerter"), self.woerter, self.umsonst, True
        bogen.unbekannt = bogen.haende > 0 and bogen.gewirkt is None and bogen.punkte is None and not bogen.griffe and not self.blind and bogen.ende != "fertig"
        if (gezielt := [v for v in self._zieher.values() if v.getroffen + v.daneben]) and "klick" in w.arten or sum(v.daneben for v in gezielt) >= 12:  # wie oft er Ziehendes traf, weiss er genau: die Spur hörte auf oder lief weiter
            daneben, (ja, nein, _) = sum(v.daneben for v in gezielt), w.arten.get("klick", (0, 0, 0))
            bogen.gewirkt, bogen.fehl, bogen.messbar, bogen.bedienung = w.treffer, w.fehl + daneben, True, bogen.bedienung | {"klick": (ja, nein + daneben)}
            bogen.mass["vorgehalten"] = [ja, daneben]
        elif "px_s" in bogen.mass and "klick" in bogen.bedienung:  # ein Ziel, das weiterzieht, ist auch ohne Treffer nicht mehr dort: Es zählt, wie oft es verschwand
            ja = min(bogen.mass["weg"], bogen.klicks)
            bogen.gewirkt, bogen.fehl, bogen.bedienung = ja, bogen.klicks - ja, bogen.bedienung | {"klick": (ja, bogen.klicks - ja)}
        if bogen.punkte is not None:
            bogen.kurve.append((bogen.sekunden, bogen.punkte))
        self._sag(schluss=True)
        return bogen

    def _naechste_partie(self, e: Angehalten) -> bool:
        """Beim Üben: Die Partie ist aus, die Zeit noch nicht. Weiss er, wo der Knopf für die nächste ist, drückt er ihn und übt weiter, statt für jedes Verlieren auf Claude zu warten. True: Es läuft wieder."""
        ort, name = self._wo_weiter(e) if self.uebt and e.grund == "steht" and self.steuerung is None and self.aus in (None, e) else (None, None)
        jetzt, partien = self.boden.uhr(), self.bogen.partien
        ab = self.beginn + (partien[-1]["um"] if partien else 0.0)
        if not self.uebt or ort is None or e.grund != "steht" or self.aus not in (None, e) or not (self.bogen.gelesen or "punkte" in self.programm.benutzt) or self.steuerung is not None or len(partien) >= 12 or jetzt - ab < KURZ_S or jetzt - self.beginn > self.hoechstens_s - 2 * KURZ_S or self.stopp() or self.boden.esc():
            return False
        self._ende_ruht, self.aus = True, None
        self.lass_alles()
        beginn, nur, self.nur_knopf = self.beginn, self.nur_knopf, True
        try:
            partien.append({"s": round(jetzt - ab, 1), "warum": e.text or "aus", "um": round(jetzt - beginn, 2)})
            self._neue_runde(*ort, name)
        finally:
            self.beginn, self.nur_knopf, self._ende_ruht = beginn, nur, False
        self.bogen.knopf, self._ende_schon, self._ende_nr = None, {}, 0
        self._klicks_offen, self._zieher, self._leer_seit, self._ersetzt_seit, self._traf, self._hand_um = [], {}, None, None, [], self.boden.uhr()
        self.wirkung.vergiss_offenes()
        partien[-1]["um"] = round(self.boden.uhr() - beginn, 2)
        return True

    def _wo_weiter(self, e: Angehalten) -> tuple[tuple[int, int] | None, str | None]:
        """Welchen Knopf darf er für die nächste Runde drücken? Den von vorhin, wenn er noch dasteht und gleich heisst, sonst den einzigen, der neu ist. Sind es mehrere, entscheidet Claude: Das steht dann in e.text."""
        from . import reflexknopf
        ruht, aus, self._ende_ruht, self.aus = self._ende_ruht, self.aus, True, None
        try:
            if self.wieder is not None and self.wieder_name is not None:
                lage = self.boden.lage_bei(*self.wieder)
                if lage.typ in KNOPF_TYPEN and reflexknopf.aufschrift(lage) == self.wieder_name:
                    self.bogen.knopf = self.bogen.knopf and self.wieder
                    return self.wieder, self.wieder_name
            gesehen, self.bogen.knopf = self.bogen.knopf, None
            if gesehen is None:
                return None, None
            einer, warum = reflexknopf.der_eine(self, 0, 0, self.fenster.breite, self.fenster.hoehe, self._anfang)
            if einer is not None:
                self.bogen.knopf, self.wieder_name = einer[:2], einer[2]
            elif warum:
                e.text += f". {warum}. Geben Sie als start den an, der nur eine neue Runde beginnt"
            return self.bogen.knopf, self.wieder_name
        finally:
            self._ende_ruht, self.aus = ruht, self.aus or aus

    # -- der Stand, den das Spiel selbst anzeigt --
    def _sieh_stand(self) -> None:
        """Liest die Anzeige ab. Es gilt der mittlere von drei Werten: Eine einzelne falsche Ablesung ändert dann nichts. Wo Windows die Zahl als Text kennt, fragt er danach, wenn er sie im Bild nicht sicher lesen kann."""
        from . import reflexzahl
        s, f, luft, bild, wert = self.stand, self.fenster, 3 + 0.25 * self.stand.h, None, None
        um, hoch = self.boden.uhr(), max((p for _, p in self.bogen.kurve), default=0) if self.bogen.gelesen else 0
        mehr = 0.65 * s.h * max(len(str(int(1.1 * hoch + 1))) - len(str(int(self.bogen.anfang))), 0)  # Claude zieht die Box eng um die Zahl vom Anfang: Kommt eine Stelle dazu, passt sie nicht mehr hinein, und aus 112 würde 11
        for links, rechts in ((0, mehr), (mehr / 2, mehr / 2), (mehr, 0)) if mehr else ((0, 0),):
            l, o, r, u = max(int(s.x - luft - links), 0), max(int(s.y - luft), 0), min(int(s.x + s.b + luft + rechts), f.breite), min(int(s.y + s.h + luft), f.hoehe)
            if r - l < 8 or u - o < 8:
                return
            stueck = geschwaerzt(self.boden.foto(f.links + l, f.oben + o, r - l, u - o), f.links + l, f.oben + o, self._gesperrt).copy()
            zahl = reflexzahl.lies(stueck, self.ziffern)
            if bild is None or zahl is not None and (wert is None or zahl > wert):
                bild, wert = stueck, zahl
            if wert is not None and wert >= hoch:
                break
        if wert is None and (self.boden.faeden or self._fertig.is_set()):
            try:
                lage = self.boden.lage_bei(*self._am_schirm(*s.mitte()))
                zahlen = [] if geschuetzt(lage) else re.findall(r"\d+(?:[.,' ]\d{3})*", next((t for t in (lage.sichtbar, lage.wert, lage.element) if t and len(t) < 60), ""))
                wert = float(re.sub(r"\D", "", zahlen[0])) if len(zahlen) == 1 else None
            except Exception:  # keine Antwort: dann eben nicht
                wert = None
        self.bogen.stand_bild = bild
        if wert is not None:
            self._merke_stand(um, wert)

    def _merke_stand(self, um: float, wert: float) -> None:
        self._staende.append((um, wert))
        letzte = [w for _, w in self._staende[-3:]]
        if len(letzte) < 2 or not self.bogen.gelesen and abs(letzte[-1] - letzte[-2]) > max(3.0, 0.5 * max(letzte[-2:])):  # zwei, die zusammenpassen, dann glaubt er es
            return
        wert, bogen = sorted(letzte)[1] if len(letzte) == 3 else letzte[-1], self.bogen
        if not bogen.gelesen:
            bogen.gelesen, bogen.anfang, bogen.eigene, self._eigene_kurve, bogen.kurve = True, self._staende[0][1] if abs(self._staende[0][1] - wert) <= max(3.0, 0.5 * wert) else letzte[0], bogen.punkte, bogen.kurve, []
        if wert != bogen.punkte and len(bogen.kurve) < 400:
            bogen.kurve.append((round(um - self.beginn, 2), wert))
        bogen.punkte = wert

    def _ende_schritt(self) -> None:
        """Wer etwas steuert, merkt oft nicht, dass die Partie aus ist: Seine Tasten gehen ins Leere, und mitten im Bild steht ein Knopf für die nächste. Darum fragt er Windows nebenher reihum an ein paar Orten in der Mitte des
        Fensters, ob dort ein Knopf liegt, der am Anfang nicht da war. Was darauf steht, ist gleich; ob er ihn je drücken darf, entscheidet wie immer der Pförtner."""
        orte = [(0.5, y) for y in (0.46, 0.54, 0.38, 0.62, 0.3, 0.7)] + [(x, y) for y in (0.5, 0.4, 0.6) for x in (0.4, 0.6)]
        if self._ende_ruht:
            return
        nr, f = self._ende_nr % len(orte), self.fenster
        self._ende_nr += 1
        px, py = round(f.links + orte[nr][0] * f.breite), round(f.oben + orte[nr][1] * f.hoehe)
        if not self.boden.gehoert(self.boden.fenster_bei(px, py), f.hwnd):
            return
        lage = self.boden.lage_bei(px, py)
        knopf = lage.typ in KNOPF_TYPEN and not geschuetzt(lage)
        if nr not in self._ende_schon:
            self._ende_schon[nr] = knopf
        elif knopf and not self._ende_schon[nr]:
            self.boden.schlafe(0.15)
            if self.boden.lage_bei(px, py).typ in KNOPF_TYPEN and self.aus is None:
                self.bogen.knopf = px, py
                if self.steuerung is not None:  # wer steuert, beginnt damit gleich die nächste
                    self.steuerung.knopf_da = True
                    return
                self.aus = Angehalten("steht", "Mitten im Spielfeld steht jetzt ein Knopf, der vorher nicht da war: Die Partie ist wohl aus", "knopf")
                self.lass_alles()

    def _ende_wache(self) -> None:
        while not self._fertig.wait(0.2):
            if self.aus is not None:  # beginnt gleich eine neue Partie, sieht er wieder nach
                continue
            try:
                self._ende_schritt()
            except Exception:  # keine Antwort: Dann merkt er es an etwas anderem
                continue

    def _stand_wache(self) -> None:
        """In einem eigenen Faden: Das Spielen wartet nicht darauf."""
        try:
            while not self._fertig.wait(STAND_S):
                self._sieh_stand()
        except Exception:  # dann steht der Stand eben nicht im Bericht
            pass
        finally:
            self.boden.fertig()

    def _stand_am_schluss(self) -> None:
        """Was steht am Ende da? Ist die Partie aus, springt die Anzeige oft zurück: Dann gilt der höchste."""
        if self.stand is None:
            return
        try:
            for _ in range(3):
                self._sieh_stand()
                self.boden.schlafe(0.06)
        except Exception:
            pass
        b = self.bogen
        if b.gelesen and b.kurve and b.punkte < 0.5 * (hoch := max(p for _, p in b.kurve)):
            b.punkte = hoch

    def _zahl(self, name):
        """Die Zahl, die in diesem Feld steht, oder None, wenn sie nicht sicher zu lesen ist."""
        f = self._feld(name)
        if f is self.stand:
            return self.bogen.punkte if self.bogen.gelesen else None
        from . import reflexzahl
        return reflexzahl.lies(self._stueck(f), self.ziffern)

    def _stell(self, name, wert, von=None, bis=None):
        """Eine Zahl, an der Morph beim Üben selbst dreht (reflexdrehen). Welche gerade gilt, steht im Programm: Er schreibt sie hinein."""
        from .reflexsprache import Fehler
        if type(name) is not str or type(wert) not in (int, float):
            raise Fehler('stell("name", wert, von, bis): ein Name und drei Zahlen')
        return wert

    def _groesse(self, ort, y=None, zeile=None):
        """Wie gross (in Pixeln, die längere Seite) der Fleck ist, den flecken dort zuletzt fand; 0, wenn dort keiner war."""
        x, y = self._ort(ort, y, zeile)
        z = min(self._gesucht, key=lambda z: abs(z[0] - x) + abs(z[1] - y), default=None)
        return round(z[3] / self.fx) if z is not None and self._nah(z, (x, y)) else 0

    def _verzeih(self, e) -> bool:
        """Ein Fehler mitten im Spiel (eine leere Liste, geteilt durch null): Dieses Bild fällt aus. Hört es nicht auf, ist es ein Fehler wie jeder andere. Der Bericht nennt sie alle."""
        jetzt, satz = self.boden.uhr(), str(e)
        if self._fehler_seit[0] != self.programm.durchgaenge:  # dazwischen ging es
            self._fehler_seit = self.programm.durchgaenge, jetzt
        if len(self.bogen.verziehen) < 8 or satz in self.bogen.verziehen:
            self.bogen.verziehen[satz] = self.bogen.verziehen.get(satz, 0) + 1
        if jetzt - self._fehler_seit[1] > VERZEIHT_S[self.programm.durchgaenge > 0]:
            return False
        self._schlafe(0.02, "eigene")
        self._bild = None
        self.programm.neues_bild()
        return True

    def _muessig(self) -> None:
        if self.uebt and self.zuruf():  # noch einen Augenblick, dann bekommt Claude, was der Nutzer sagte
            self._zuruf_um = self._zuruf_um if self._zuruf_um is not None else self.boden.uhr()
            if self.boden.uhr() - self._zuruf_um > ZURUF_S:
                self.bogen.abgebrochen = "Der Nutzer sagte währenddessen etwas: Es steht dabei und gilt ab der nächsten Runde"
                raise Angehalten("zeit", "", "zuruf")
        still = self.boden.uhr() - self._hand_um
        if self.uebt and self.bogen.haende >= 10 and not self.unten and still > max(MUESSIG_S, 4 * self._pause):
            raise Angehalten("steht", f"Er tat seit {still:.0f} s nichts mehr: Die Partie ist wohl aus", "muessig")

    def _aussichtslos(self) -> None:
        """Beim Üben: Hat er seit einer Weile nicht einmal die Hälfte dessen, was der beste zur selben Zeit hatte, bringt der Rest der Runde nichts mehr."""
        t = self.boden.uhr() - self.beginn
        if not self.gegen or t < HINTEN_AB_S:
            return
        if self.bogen.partien or self.steuerung is not None and self.steuerung.partien:  # er begann von vorn: Es zählt je Partie
            return
        da, ich = max((p for s, p in self.gegen if s <= t), default=0), max([self.bogen.punkte or 0, *(p for _, p in self.bogen.kurve)])
        if da < 5 or ich >= 0.5 * da:
            self._hinten_seit = None
            return
        self._hinten_seit = self._hinten_seit if self._hinten_seit is not None else t
        if t - self._hinten_seit > HINTEN_S:
            self.bogen.abgebrochen = f"Nach {t:.0f} s abgebrochen, weil er klar hinten lag: {ich:g}, der beste hatte zu dieser Zeit {da:g}"
            raise Angehalten("zeit", "")

    def _sag(self, schluss: bool = False) -> None:
        """An die Bühne, höchstens alle 60 Tausendstel: Zeichnen darf ihn nicht bremsen."""
        jetzt = self.boden.uhr()
        if schluss or jetzt - self._gemeldet > 0.06:
            self._gemeldet = jetzt
            with self._messe("zeigen"):
                self.melde(sekunden=round(jetzt - self.beginn, 2), punkte=self.bogen.punkte, klicks=self.bogen.klicks, haende=self.bogen.haende, griffe=dict(self.bogen.griffe), kurve=self.bogen.kurve[-1:], schluss=schluss)

    # -- hinsehen --
    def _feld(self, name, arten=ARTEN) -> Feld:
        from .reflexsprache import Fehler
        f = (self.stand if name == STAND else None) or self.felder.get(name) if type(name) is str else None
        if f is None or f.art not in arten:
            raise Fehler(f"ein Feld «{str(name)[:30]}»" + (" gibt es nicht" if f is None else f" der Art {' oder '.join(arten)} gibt es nicht") + f", nur: {', '.join(f'{n} ({x.art})' for n, x in self.felder.items()) or 'keines'}")
        return f

    def _hinsehen(self, ganz: bool = False):
        """Das Bild von jetzt: der Teil des Fensters, in dem seine Felder liegen, oder das ganze Fenster. Gesperrtes ist schwarz, bevor irgendetwas davon gelesen wird."""
        self.halt()
        f = self.fenster
        if self._bild is not None and (not ganz or self._bild[3]):
            return self._bild
        l, o, r, u = (0, 0, f.breite, f.hoehe) if ganz else self._bereich()
        if r - l < 2 or u - o < 2:
            raise Angehalten("anders", "Das Feld liegt nicht mehr im Fenster")
        with self._messe("schauen"):
            self._bild_um = self.boden.uhr()
            bild = geschwaerzt(self.boden.foto(f.links + l, f.oben + o, r - l, u - o), f.links + l, f.oben + o, self._gesperrt)
            dauert = self.boden.uhr() - self._bild_um
            self._foto_s = dauert if not self._foto_s else 0.8 * self._foto_s + 0.2 * min(dauert, 2 * self._foto_s)
            if len(self._fotos) < 400:
                self._fotos.append((dauert, (r - l, u - o)))
            self._bild_bis = self._bild_um + min(dauert, 2 * self._foto_s)  # später entstand es nicht; dauerte es viel länger als sonst, hielt danach etwas auf
        self.bogen.bilder += 1
        self._bild = (bild, l, o, ganz or (l, o, r, u) == (0, 0, f.breite, f.hoehe))
        if self._greift:
            davor = self.wirkung.fehl
            self._wie_wirkte_es()
            a, b, c, d = self._bereich()
            self._ab = a, b
            self.wirkung.sehe(bild[b - o:d - o, a - l:c - l], self._bild_um, self._geduld(ALT_LANG_S))
            if self.wirkung.fehl > davor:
                self.bogen.ohne.append(round(self._bild_um - self.beginn, 2))
        self._steht(bild, ganz)
        if self.stand is not None and not self.boden.faeden and self.boden.uhr() - self._stand_um > STAND_S:
            self._stand_um = self.boden.uhr()
            self._sieh_stand()
        if self._mitten is None and self._anfang is not None and self.wirkung.treffer >= PROBEN and self.boden.uhr() - self.beginn > 2.0:
            f = self.fenster
            self._mitten = geschwaerzt(self.boden.foto(f.links, f.oben, f.breite, f.hoehe), f.links, f.oben, self._gesperrt)
        if self._lenkt and not self.boden.faeden and self.boden.uhr() - self._ende_um > 0.2:
            self._ende_um = self.boden.uhr()
            self._ende_schritt()
            self.halt()
        self._muessig()
        self._aussichtslos()
        if not self.felder and self._eng is None and self._bild[3]:
            self._mach_eng(bild)
        return self._bild

    @staticmethod
    def _umfasst(a: tuple, b: tuple | None) -> tuple[int, int, int, int]:
        """Das kleinste Rechteck um beide."""
        return a if b is None else (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))

    def _mach_eng(self, bild) -> None:
        """Ohne felder weiss niemand, wo das Spiel liegt, und das ganze Fenster zu fotografieren dauert unter Windows das Vierfache eines Spielfelds. Darum merkt er sich, wo sich etwas tut, und sieht bald nur noch dorthin."""
        import numpy as np
        f, klein = self.fenster, bild[::8, ::8].copy()
        davor, self._grob = self._grob, klein
        if davor is None or davor.shape != klein.shape or not self.bogen.haende:
            return
        ys, xs = np.nonzero((np.maximum(davor, klein) - np.minimum(davor, klein) > 24).any(axis=2))
        if len(ys):
            self._regt, self._regte = self._umfasst((int(xs.min()) * 8, int(ys.min()) * 8, int(xs.max()) * 8 + 8, int(ys.max()) * 8 + 8), self._regt), self._regte + 1
        if self._regte >= ENG_AB:
            l, o, r, u = self._regt
            l, o, r, u = max(l - ENG_RAND, 0), max(o - ENG_RAND, 0), min(r + ENG_RAND, f.breite), min(u + ENG_RAND, f.hoehe)
            if (r - l) * (u - o) < ENG_ANTEIL * f.breite * f.hoehe:
                self._eng = l, o, r, u
                self.wirkung.anderer_ausschnitt()

    def _mach_weit(self) -> bool:
        """Dort tut sich nichts mehr: Vielleicht anderswo. True: Er sah bis jetzt nur einen Teil des Fensters und nimmt wieder das ganze."""
        if self._eng is None:
            return False
        self._eng, self._grob, self._regt, self._regte, self._bild, self._probe = None, None, None, 0, None, None
        self.wirkung.anderer_ausschnitt()
        return True

    def _neue_runde(self, px: int, py: int, name: str | None = None) -> None:
        """Absichtlich, als eigener Schritt vor der ersten Messung: den Knopf drücken, warten, bis es dasteht, und erst dann läuft die Zeit. name: So hiess er, als er zuletzt gedrückt wurde."""
        from . import reflexknopf
        b, f = self.boden, self.fenster
        if not b.gehoert(b.fenster_bei(px, py), f.hwnd):
            raise Angehalten("fenster", "Über dem Knopf für eine neue Runde liegt ein anderes Fenster")
        lage = b.lage_bei(px, py)
        self.halt()
        if self.nur_knopf and lage.typ not in KNOPF_TYPEN:  # Claude hat ihn schon gedrückt, oder es läuft schon wieder
            return
        if warum := self._klick_grund(lage, "left_click") or (lage.typ in KNOPF_TYPEN and reflexknopf.kostet(lage) and "Darauf steht ein Preis" or ""):
            raise Angehalten("gesperrt", f"Der Knopf für eine neue Runde: {warum}")
        if name is not None and lage.typ in KNOPF_TYPEN and reflexknopf.aufschrift(lage) != name:
            raise Angehalten("steht", "Wo der Knopf für eine neue Runde war, steht jetzt ein anderer: Welcher es ist, sieht man am Bild. Geben Sie start an", "anderer_knopf")
        self.wieder_name = reflexknopf.aufschrift(lage) if lage.typ in KNOPF_TYPEN else None
        davor = self._hinsehen(ganz=True)[0]
        self._letzter_blick(px, py)
        b.klick(px, py, "left_click")
        bis, ruhig = b.uhr() + START_S, None
        while b.uhr() < bis:
            self._schlafe(0.05)
            self._bild = None
            jetzt = self._hinsehen(ganz=True)[0]
            if self._viel(*self._anders(davor, jetzt)) and ruhig is not None and self._anders(ruhig, jetzt)[0] < 0.05:
                break
            ruhig = jetzt
        self._bild, self._probe, self.beginn, self._anders_um = None, None, b.uhr(), b.uhr()

    def kennt(self, ziele, gelenk=None) -> None:
        """Von früheren Läufen: so sehen seine Ziele aus, und das tun die Tasten. Dann hält er auch am Anfang nichts anderes dafür, etwa den Knopf für eine neue Runde."""
        self.gelenk = gelenk
        if ziele:
            self._ziele, self._groessen = [[tuple(f), KENNT_ZIELE, 0] for f in ziele[0]], [float(ziele[1])] * KENNT_ZIELE if ziele[1] else []

    def ziele(self) -> list | None:
        """[Farben, Grösse], wenn er das nach diesem Lauf sicher weiss."""
        gut = [w for w in self._ziele if self._rang(w[0]) == 0]
        if not gut or sum(w[1] for w in gut) < KENNT_ZIELE or len(gut) >= BUNT:
            return None
        g = sorted(self._groessen)
        return [[list(w[0]) for w in gut], round(g[len(g) // 2], 1) if g and g[-1] <= 2 * g[0] else 0]

    def _merke_umrisse(self) -> None:
        """Nach einem Lauf: woran er die Felder nächstes Mal erkennt. Ging er, sieht er auch, was sich dabei änderte: Das gehört zum Spiel und nicht zum Feld."""
        if self._anfang is None:
            return
        try:
            f, jetzt = self.fenster, None
            if self.wirkung.treffer >= PROBEN:
                jetzt = geschwaerzt(self.boden.foto(f.links, f.oben, f.breite, f.hoehe), f.links, f.oben, self._gesperrt)
                self.boden.fertig()
            for x in self.felder.values():
                if x.art != "bild":
                    ort = x.x, x.y, x.b, x.h
                    if x.umriss is None and not self.wirkung.treffer and not self.bogen.griffe:  # nichts wirkte: Ob das überhaupt das Spiel war und nicht sein Schluss, weiss niemand
                        continue
                    x.umriss = x.umriss or reflexlage.umriss(self._anfang, ort)
                    if x.umriss is not None and self._mitten is not None and reflexlage.gleiche(x.umriss, self._mitten, ort)[0] < reflexlage.GLEICH:
                        x.umriss = None  # sonst hiesse es nächstes Mal, das Feld sei verrutscht
                        continue
                    if x.umriss is not None and jetzt is not None:
                        x.umriss = reflexlage.lerne(x.umriss, jetzt, ort)
        except Exception:  # dann findet er sie nächstes Mal nur, wenn sie noch dort liegen
            pass

    def _finde_felder(self) -> bool:
        """Vor dem ersten Handgriff, und wieder, wenn nichts mehr wirkt: Liegt jedes Feld noch dort, wo er es kennt? Ist es verschoben oder anders gross, findet er es selbst. Sonst fasst er nichts an.
        True: Etwas lag anders. Ein Feld der Art bild sucht er ohnehin jedes Mal."""
        bild, neu, lage = self._ganz, {}, None  # lage: (von, nach) für ein Feld, das er suchen musste; die übrigen liegen wohl ebenso anders
        for name, f in sorted(self.felder.items(), key=lambda x: -x[1].b * x[1].h):
            if f.umriss is None or f.art == "bild":
                continue
            alt = f.x, f.y, f.b, f.h
            orte = [alt]
            if lage is not None:
                (x, y, b, h), (x2, y2, b2, h2) = lage
                fx, fy = b2 / b, h2 / h
                orte.insert(0, (x2 + (f.x - x) * fx, y2 + (f.y - y) * fy, f.b * fx, f.h * fy))
            fund = None
            for ort in orte:
                g, (dx, dy) = reflexlage.gleiche(f.umriss, bild, ort)
                if g >= reflexlage.GLEICH or g >= reflexlage.FREMD and ort is alt:  # dazwischen sieht nur der Inhalt anders aus: Ob es stimmt, zeigt gleich der erste Handgriff
                    fund = (ort[0] + dx, ort[1] + dy, *ort[2:]) if g >= reflexlage.GLEICH else alt
                    break
            self.halt()
            if fund is None and (gesucht := reflexlage.suche(f.umriss, bild)) is not None:
                fund = gesucht[1]
            self.halt()
            if fund is None:
                raise Angehalten("verrutscht", f"Das Feld {name} liegt nicht mehr dort, wo er es kennt, und er findet es nicht sicher wieder. Geklickt hat er nichts")
            if max(abs(p - q) for p, q in zip(alt, fund)) >= max(2.0, 0.004 * max(f.b, f.h)):  # weniger ist Messfehler
                neu[name] = fund
                lage = lage or (alt, fund) if max(abs(p - q) for p, q in zip(alt, fund)) > SELBE_PX else lage
        if not neu:
            return False
        for name, f in list(self.felder.items()):
            if name not in neu and lage is not None:  # das konnte er nicht prüfen: Es wandert mit
                (x, y, b, h), (x2, y2, b2, h2) = lage
                neu[name] = x2 + (f.x - x) * b2 / b, y2 + (f.y - y) * h2 / h, f.b * b2 / b, f.h * h2 / h
        if lage is not None:  # auch Orte, die als Zahlen im Programm stehen
            (x, y, b, h), (x2, y2, b2, h2) = lage
            zx, zy = b2 / b, h2 / h
            if self.stand is not None:
                self.stand = replace(self.stand, x=x2 + (self.stand.x - x) * zx, y=y2 + (self.stand.y - y) * zy, b=self.stand.b * zx, h=self.stand.h * zy)
            self.fx, self.fy = self.fx * zx, self.fy * zy
            self.ux, self.uy = self.ux - (x2 - x * zx) / self.fx, self.uy - (y2 - y * zy) / self.fy
        self.felder = {n: replace(f, x=neu[n][0], y=neu[n][1], b=neu[n][2], h=neu[n][3]) if n in neu else f for n, f in self.felder.items()}
        self._anfang = self._ganz
        self.verschoben, self._bild, self._flaechen, self._tot, self._klicks_offen = True, None, {}, [], []
        self._verrutscht += 1
        self.wirkung.vergiss_offenes()
        return True

    def _bereich(self) -> tuple[int, int, int, int]:
        """Der Teil des Fensters, den das Programm liest: seine Felder und die Orte daneben. Ohne Felder der, in dem sich etwas tut (_mach_eng), bis dahin das ganze."""
        f, alle = self.fenster, self.felder.values()
        if not alle:
            return self._umfasst(self._eng, self._stellen) if self._eng else (0, 0, f.breite, f.hoehe)
        return self._umfasst((max(0, int(min(x.x for x in alle)) - 2), max(0, int(min(x.y for x in alle)) - 2),
                              min(f.breite, int(max(x.x + x.b for x in alle)) + 2), min(f.hoehe, int(max(x.y + x.h for x in alle)) + 2)), self._stellen)

    def _dazu(self, l: float, o: float, r: float, u: float) -> None:
        """Dieses Stück gehört ab jetzt mit aufs Bild."""
        war, f = self._bereich(), self.fenster
        eins = max(int(l), 0), max(int(o), 0), min(int(r), f.breite), min(int(u), f.hoehe)
        if eins[0] < eins[2] and eins[1] < eins[3]:
            self._stellen = self._umfasst(eins, self._stellen)
            if self._bereich() != war and self._greift:
                self.wirkung.anderer_ausschnitt()

    @contextmanager
    def _messe(self, wofuer: str):
        """Was darin selbst wieder gemessen wird, zählt nur dort."""
        davor, self._innen, t = self._innen, 0.0, self.boden.uhr()
        try:
            yield
        finally:
            dauerte = self.boden.uhr() - t
            self.bogen.zeiten[wofuer] = self.bogen.zeiten.get(wofuer, 0.0) + dauerte - self._innen
            self._innen = davor + dauerte

    def _sinn(self, name: str):
        """Ein Sinn, wie ihn das Programm ruft: Was er am Bild rechnet, ist Finden."""
        tue = getattr(self, "_" + name)

        def schaut(*angaben):
            with self._messe("finden"):
                aus = tue(*angaben)
            self._angesehen, self._zuletzt = True, self._bild or self._zuletzt
            return aus
        return schaut

    def _merke_griff(self, art: str, ort: tuple[float, float] | None = None) -> None:
        """Unmittelbar vor einem Klick oder einer Taste: Wie alt ist das Bild, nach dem er greift, und steht die Antwort auf denselben Griff noch aus?"""
        jetzt, offen = self.boden.uhr(), self.wirkung.stellen(art)
        if (self._bild or self._zuletzt) is not None and len(self._alter) < 400:
            self._alter.append(jetzt - (self._bild_um + self._bild_bis) / 2)
        if ort is None:
            nochmals = self._angesehen and bool(offen)
        else:
            nochmals = any(self._nah(k["ort"], ort) for k in self._klicks_offen) or any(o is not None and self._nah((o[0] + self._ab[0], o[1] + self._ab[1]), ort) for o in offen)
        if nochmals:
            self.bogen.doppelt.append(round(jetzt - self.beginn, 2))
        elif ort is not None and not self._angesehen and self._greift:
            self.bogen.ungesehen += 1
        self._angesehen = False

    def _abrechnen(self) -> None:
        """Nach dem Lauf, noch im selben Faden: die Zahlen für die Diagnose und das Protokoll."""
        mitte = lambda liste: sorted(liste)[len(liste) // 2]  # noqa: E731
        m = self.bogen.mass
        if self._fotos:
            m["feld_px"] = list(max((g for _, g in self._fotos), key=[g for _, g in self._fotos].count))  # was er meistens fotografierte
            m["foto_ms"] = round(1000 * mitte([d for d, g in self._fotos if list(g) == m["feld_px"]]), 1)
            if (ganz := [d for d, g in self._fotos if g == (self.fenster.breite, self.fenster.hoehe) != tuple(m["feld_px"])]):
                m["ganz_ms"] = round(1000 * mitte(ganz), 1)
        if len(self._alter) >= 3:
            m["alter_ms"] = round(1000 * mitte(self._alter))
        if len(self._tempi) >= 2 and sorted(self._tempi)[(len(self._tempi) - 1) // 2] > 20:  # in den meisten Proben zog es weiter
            v = mitte(self._tempi)
            v = mitte([*self._tempi, *(w / dt for w, dt in self._paare if dt < 0.1 and 0.6 * v < w / dt < 1.6 * v)])
            m["px_s"], m["weg"] = round(v), sum(w > 1.6 * v * dt + SELBE_PX for w, dt in self._paare)
        elif len(self.wirkung.antworten) >= 3:
            m["antwort_ms"] = round(1000 * (mitte(self.wirkung.antworten) + self._foto_s / 2))
        if self.bogen.bilder >= 30 and self.bogen.ende in FERTIG:  # kostet ein kleiner Ausschnitt gleich viel? Das sagt, ob es sich lohnt, weniger zu fotografieren
            t = self.boden.uhr()
            try:
                self.boden.foto(self.fenster.links + self.fenster.breite // 2, self.fenster.oben + self.fenster.hoehe // 2, 32, 32)
                m["klein_ms"] = round(1000 * (self.boden.uhr() - t), 1)
            except Exception:  # nur eine Messung
                pass

    def _steht(self, bild, ganz: bool) -> None:
        """Merkt, wenn sich nichts mehr tut: Sonst drückte er nach dem Ende einer Partie die ganze restliche Zeit ins Leere, und der Nutzer sähe zu."""
        probe, jetzt = bild[::5, ::5].copy().tobytes(), self.boden.uhr()
        if self._probe is None or self._probe.get(ganz) != probe:  # manche Programme sehen abwechselnd das Feld und das ganze Fenster an
            if not self._probe or ganz in self._probe:
                self._anders_um, self._griffe_da = jetzt, self.bogen.haende
            self._probe = (self._probe or {}) | {ganz: probe}
        elif jetzt - self._anders_um > STEHT_S / 2 and self.bogen.haende > self._griffe_da and self._mach_weit():
            return
        elif jetzt - self._anders_um > STEHT_S and self.bogen.haende - self._griffe_da >= STEHT_GRIFFE:
            raise Angehalten("steht", f"Seit {STEHT_S:.0f} s ändert sich im Bild nichts mehr, trotz {self.bogen.haende - self._griffe_da} Handgriffen: Das Spiel ist wohl zu Ende, oder es nimmt diese Tasten nicht an", "bild_steht")
        elif self.lernt and jetzt - self._anders_um > (MUESSIG_S if self.uebt else WARTET_S) and self.bogen.haende == self._griffe_da:
            raise Angehalten("steht", f"Seit {jetzt - self._anders_um:.0f} s geschieht nichts, weder im Bild noch durch ihn: Vielleicht ist das Spiel vom letzten Versuch noch zu Ende. Neu starten gehört an den Anfang vom programm")

    def _stueck(self, f: Feld, aus=None):
        bild, x0, y0, _ = aus or self._hinsehen()
        l, o = max(0, int(f.x - x0)), max(0, int(f.y - y0))
        return bild[o:max(o + 1, int(f.y + f.h - y0)), l:max(l + 1, int(f.x + f.b - x0))]

    def _was_da_ist(self) -> str:
        """Er fand nichts, wonach er greifen konnte. Woran das lag, sieht Claude an dem, was wirklich dasteht: Farben aus einem Bild zu raten, geht oft daneben."""
        aus, schon = [], set()
        for f in self.felder.values():
            if f.art != "stelle" or self._zuletzt is None or (ort := (round(f.x), round(f.y), round(f.b), round(f.h))) in schon or len(schon) > 2:
                continue
            schon.add(ort)
            if min((teil := self._stueck(f, self._zuletzt)).shape[:2]) < 10:  # das Feld ist inzwischen woanders
                continue
            da, (grund, fuellt) = flecke(teil)[:6], haeufigste(teil)
            if max(grund) - min(grund) > 60:  # eine weisse Seite ist einfach leer
                self.bogen.fuellt = max(self.bogen.fuellt, fuellt)
            aus.append(f"in {f.name}: " + (f"{grund} füllt {100 * fuellt:.0f} von 100 des Felds und gilt darum als Grund; ist das selbst das Ziel, nennen Sie diese Farbe. Davon hebt sich ab: " if fuellt > 0.5 else "") + ("; ".join(f"{tuple(c)} bei ({(max(f.x, 0) + x) / self.fx + self.ux:.0f}, {(max(f.y, 0) + y) / self.fy + self.uy:.0f}), {g:.0f} Pixel" for x, y, c, g in da) or "nichts"))
        if not aus:
            return ""
        doppelt = len([f for f in self.felder.values() if f.art == "stelle"]) > len(schon) and len(schon) < 3
        return (("Kein Griff bewirkte etwas" if self.bogen.haende else "Er griff kein einziges Mal zu") + ". Das steht dort, " + ". ".join(aus) + ". flecken(feld, (r, g, b)) gibt nur die in dieser Farbe; ohne Farbe sind es alle zusammen." + (" Zwei felder mit derselben Box zeigen dasselbe." if doppelt else ""))

    def _raster(self, name):
        f = self._feld(name, ("raster",))
        bild, x0, y0, _ = self._hinsehen()
        war = len(f.farben)
        nummern, neu = in_nummern(farben_im_raster(bild, f, x0, y0), f.farben if self.lernt or not f.farben else list(f.farben))
        if war and not self.lernt and neu > FREMD_ANTEIL * f.spalten * f.zeilen:
            raise Angehalten("anders", f"Das Feld {f.name} sieht ganz anders aus als beim Üben")
        return nummern

    def _farbe(self, ort, y=None, zeile=None):
        if type(ort) is str and y is None:
            teil = self._stueck(self._feld(ort))
            h, b = teil.shape[:2]
            teil = teil[h // 4:max(h - h // 4, h // 4 + 1), b // 4:max(b - b // 4, b // 4 + 1)]
        else:
            x, y = self._ort(ort, y, zeile)
            bild, x0, y0, _ = self._hinsehen_bei(x, y)
            teil = bild[max(0, int(y) - 1 - y0):int(y) + 2 - y0, max(0, int(x) - 1 - x0):int(x) + 2 - x0]
        return tuple(int(v) for v in teil.reshape(-1, 3).mean(axis=0)) if teil.size else (0, 0, 0)

    def _hinsehen_bei(self, x: float, y: float):
        """Ein Bild, auf dem dieser Ort ist. Nach einem neuen Ort fragt er zuerst am ganzen Fenster, denn meistens kommen gleich noch andere; ab dem nächsten Bild sind sie alle dabei, und es ist nur noch so gross wie nötig."""
        neu = not (s := self._stellen) or not (s[0] <= x < s[2] and s[1] <= y < s[3])
        if neu:
            rand = 2 * GLATT_PX
            self._dazu(x - rand, y - rand, x + rand, y + rand)
        if self._bild is not None:
            bild, x0, y0, _ = self._bild
            if x0 <= x < x0 + bild.shape[1] and y0 <= y < y0 + bild.shape[0]:
                return self._bild
            return self._hinsehen(ganz=True)
        return self._hinsehen(ganz=neu)

    def _aehnlich(self, a, b, abstand=GLEICH):
        from .reflexsprache import Fehler
        if not all(type(f) is tuple and len(f) == 3 and all(type(v) in (int, float) for v in f) for f in (a, b)) or type(abstand) not in (int, float, type(None)):
            raise Fehler("aehnlich vergleicht zwei Farben (r, g, b)")
        return max(abs(p - q) for p, q in zip(a, b)) <= (GLEICH if abstand is None else abstand)

    def _finde(self, name, im=None):
        f = self._feld(name, ("bild",))
        wo = self._feld(im) if im is not None else None
        aus = self._hinsehen(ganz=wo is None and self._bild is None and not self._fundort.get(name, (0, 0, False))[2])
        bild, x0, y0, ganz = aus
        if wo is not None:
            bild, x0, y0 = self._stueck(wo, aus), max(0, wo.x - x0) + x0, max(0, wo.y - y0) + y0
        if (kennt := self._muster.get(name)) is None:
            kennt = self._muster[name] = (muster := entpacke(f.bild)), merkpunkte(muster)
        muster, punkte = kennt
        treffer = suche_bild(bild, muster, punkte=punkte)
        if treffer is None and wo is None and not ganz:  # auf dem Teil, den er schon hat, ist es nicht: überall
            bild, x0, y0, _ = self._hinsehen(ganz=True)
            treffer = suche_bild(bild, muster, punkte=punkte)
        self.halt()
        if treffer is None:
            return None
        x, y = x0 + treffer[0] + muster.shape[1] / 2, y0 + treffer[1] + muster.shape[0] / 2
        if wo is None:  # bleibt es, wo es ist, kommt die Stelle mit aufs nächste kleine Bild; springt es umher, sucht er gleich überall
            bleibt = name not in self._fundort or self._nah(self._fundort[name], (x, y))
            if bleibt:
                b, h = muster.shape[1] / 2 + 2 * GLATT_PX, muster.shape[0] / 2 + 2 * GLATT_PX
                self._dazu(x - b, y - h, x + b, y + h)
            self._fundort[name] = x, y, bleibt
        return round(x / self.fx + self.ux, 1), round(y / self.fy + self.uy, 1)

    def _flecken(self, name, farbe=None):
        """Was sich im Feld vom Grund abhebt, als Orte (x, y) zum Klicken, das Auffälligste zuerst. Er lernt dabei, was ein Ziel ist: Was auf einen Klick nichts tat (eine Überschrift, eine Zahl neben dem Spiel),
        kommt zuletzt, und was er eben anklickte, erst wieder, wenn es sich änderte oder die Seite es längst hätte zeigen müssen. Sonst klickte er zweimal auf dasselbe Ziel oder ewig auf eine Zahl."""
        from .reflexsprache import Fehler
        if farbe is not None and not (type(farbe) in (tuple, list) and len(farbe) == 3 and all(type(v) in (int, float) for v in farbe)):
            raise Fehler("farbe ist (r, g, b)")
        f = self._feld(name)
        gefunden, l, o = flecke(self._stueck(f), farbe), max(f.x, 0), max(f.y, 0)
        zieher = self._zieher.setdefault((name, None if farbe is None else tuple(farbe)), Verfolger(lambda a, b: self._aehnlich(a, b, 32)))
        sieh = lambda: zieher.sieh((self._bild_um + self._bild_bis) / 2, [(l + x, o + y, c, g) for x, y, c, g in gefunden], self._urteil)  # noqa: E731
        if self.wirkung.umbruch is not None:
            self._umbruch()
            gefunden = flecke(self._stueck(f), farbe)
        self._suchen += bool(gefunden)
        sieh()
        if gefunden and self._suchen in ZWEIMAL:
            um, self._bild = self._bild_um, None
            if (rest := um + 0.03 - self.boden.uhr()) > 0:  # gleich hintereinander zeigt der Bildschirm noch dasselbe
                self._schlafe(rest, "schauen")
            davor, gefunden = gefunden, flecke(self._stueck(f), farbe)
            sieh()
            if gefunden and (weit := self._weit(gefunden[0], davor)) <= SPRUNG_PX:
                self._tempi.append(0.0 if weit < 1.5 else weit / max(self._bild_um - um, 0.001))
        alle = [z for z in ((l + x, o + y, c, g) for x, y, c, g in gefunden) if not any(self._nah(z, k["ort"]) for k in self._klicks_offen) and not any(self._nah(z, k) for k in self._kein_ziel) and not zieher.schon(z[0], z[1])]
        if farbe is None:
            if any(self._rang(k["farbe"]) < 2 for k in self._klicks_offen):  # erst sehen, was der letzte Klick tat, dann etwas anderes versuchen
                alle = [z for z in alle if self._rang(z[2]) == 0 or any(self._aehnlich(z[2], k["farbe"], 32) for k in self._klicks_offen) or not self._gab_auf(z) and any(self._nah(z, t) for t in self._tot)]
            elif any(self._rang(w[0]) == 0 for w in self._ziele):
                alle = self._ziele_daraus(alle)
            alle.sort(key=lambda z: (self._gab_auf(z), self._rang(z[2]), self._schon(z) > 1))
        elif alle:
            self._leer_seit = None
        elif not self._klicks_offen and not zieher.offen:
            self._kein_ziel_da(self._sicher())
        if zieher.sah_ziehen and len(alle) > 1:  # was erst halb im Feld ist oder eben auftauchte, zielt sich schlecht: das andere zuerst
            r, b = max(f.x, 0) + f.b, max(f.y, 0) + f.h
            alle.sort(key=lambda z: (z[0] - z[3] / 2 < l + 4 or z[1] - z[3] / 2 < o + 4 or z[0] + z[3] / 2 > r - 4 or z[1] + z[3] / 2 > b - 4, (s := zieher.finde(z[0], z[1])) is None or s.bilder < 3))
        self._gesucht = alle
        um, (t, davor) = self._bild_um, self._vorher_gesucht
        if um > t and alle:  # dasselbe Ziel ein Stück weiter, oder ein anderes? Das entscheidet am Schluss sein Tempo (_abrechnen)
            self._vorher_gesucht = um, alle[:3]
            if davor and um - t < 1.0:
                self._paare = [*self._paare[-999:], (self._weit(alle[0], davor), um - t)]
        return [(round(x / self.fx + self.ux, 1), round(y / self.fy + self.uy, 1)) for x, y, _, _ in alle]

    def _ziele_daraus(self, alle: list) -> list:
        """Er weiss, wie ein Ziel aussieht: Dann nimmt er nur solche und wartet lieber auf das nächste. Steht aber eine halbe Sekunde keines da und etwas anderes schon, irrt er sich vielleicht (ein Klick kam nicht
        an, die Ziele sehen jetzt anders aus): Dann versucht er es damit, das Ähnlichste zuerst, höchstens drei Mal. Schluss ist erst, wenn das Feld selbst weg oder ersetzt ist, oder nach langer Zeit."""
        sicher = self._sicher()
        if len(self._einfarbig) >= PROBEN and all(self._einfarbig):  # bis hierher stand auf keinem etwas: Was jetzt eine Aufschrift hat oder breit ist wie eine Schaltfläche, beginnt vielleicht eine neue Runde. Das tut er nie von selbst
            alle = [z for z in alle if self._ein_fleck(z)]
        gute = [z for z in alle if self._rang(z[2]) < (1 if sicher else 2) and (not sicher or self._so_gross(z[3]))]
        if gute:
            self._leer_seit = None
            return gute
        seit = self._kein_ziel_da(sicher)
        if alle and self.wirkung.treffer:  # am Anfang nicht: Vielleicht steht da noch der Schluss vom letzten Mal, mit dem Knopf für eine neue Runde
            warum = "farbe" if self._rang(alle[0][2]) else "groesse"
            self.bogen.mass["verworfen"] = (v := self.bogen.mass.get("verworfen", {})) | {warum: v.get(warum, 0) + 1}
            if self._ersetzt_seit is None and self._fremde < 3:
                for ab, passt in ((NOCHMALS_S, lambda z: self._rang(z[2]) == 0), (1.6 * NOCHMALS_S, lambda z: self._so_gross(z[3], 1.4)), (2.4 * NOCHMALS_S, lambda z: True)):
                    if seit > ab and (z := next(filter(passt, alle), None)) is not None:
                        return [z]
        return [] if sicher or seit < ALT_MAX_S else alle

    def _kein_ziel_da(self, sicher: bool) -> float:
        """Seit wie vielen Sekunden steht kein Ziel da? Schluss, wenn das Feld selbst ersetzt ist, oder nach langer Zeit."""
        jetzt, t = self.boden.uhr(), self._traf
        self._leer_seit = self._leer_seit if self._leer_seit is not None else jetzt
        seit, pause = jetzt - self._leer_seit, max((b - a for a, b in zip(t, t[1:])), default=0.0)
        if seit > NOCHMALS_S and jetzt - self._gesucht_um > 2.0 and self._ganz is not None and any(f.umriss for f in self.felder.values()):  # vielleicht ist das Feld nur verrutscht
            self._gesucht_um, self._ganz = jetzt, self._hinsehen(ganz=True)[0]
            try:
                self._finde_felder()
            except Angehalten as e:
                if e.grund != "verrutscht":
                    raise
        if self._ersetzt(ENDE_S / 2) and seit > max(ENDE_S, 3 * pause):
            raise Angehalten("steht", "Statt des Feldes steht jetzt etwas anderes da, und es kam kein Ziel mehr", "ersetzt")
        if sicher and seit > max(KEINE_ZIELE_S if self.wirkung.treffer else KEINE_ZIELE_S / 2, 4 * pause):
            raise Angehalten("steht", "Es kam lange kein Ziel mehr, das so aussieht wie die bisherigen" if self.wirkung.treffer else "Dort ist kein Ziel, wie er sie kennt", "keine_ziele")
        return seit

    def _ein_fleck(self, z) -> bool:
        """Ist das innen überall gleich, so breit wie hoch und ohne Schrift oder Zeichen? Ragt es über den Rand seines Felds, sieht er nur einen Teil und lässt es gelten."""
        f = next((f for f in self.felder.values() if f.x <= z[0] < f.x + f.b and f.y <= z[1] < f.y + f.h), None)
        if self._bild is None or f is None or min(z[0] - f.x, z[1] - f.y, f.x + f.b - z[0], f.y + f.h - z[1]) <= z[3] / 2 + 3:
            return True
        (bild, x0, y0, _), r = self._bild, max(0.3 * z[3], 2)
        teil = bild[max(round(z[1] - y0 - r), 0):round(z[1] - y0 + r) + 1, max(round(z[0] - x0 - r), 0):round(z[0] - x0 + r) + 1].reshape(-1, 3)
        return not teil.size or int((teil.max(axis=0).astype(int) - teil.min(axis=0)).max()) <= 60

    def _so_gross(self, g: float, mal: float = 2.0) -> bool:
        """Ein Ziel ist ungefähr so gross wie die bisherigen, wenn die alle ähnlich waren."""
        alle = sorted(self._groessen)
        return len(alle) < KENNT_ZIELE or alle[-1] > 2 * alle[0] or alle[len(alle) // 2] / mal <= g <= alle[len(alle) // 2] * mal

    def _gab_auf(self, ort) -> bool:
        """Dort wirkte ein Klick nicht. Einer allein kann verloren gegangen sein: Nach zwei anderen Versuchen darf er nochmals."""
        wann = [i for i, t in enumerate(self._tot) if self._nah(ort, t)]
        return len(wann) > 1 or bool(wann) and len(self._tot) - wann[0] < 3

    def _schon(self, ort) -> int:
        """Wie oft er genau dort schon traf. Was an derselben Stelle immer wiederkommt, ist oft nur Zierde und blinkt von selbst."""
        return sum(n for o, n in self._orte_traf.items() if self._nah(o, ort))

    def _weit(self, ziel, davor: list) -> float:
        """Wie weit ist es zum nächsten Fleck derselben Farbe im Bild davor?"""
        return min((math.hypot(ziel[0] - b[0], ziel[1] - b[1]) for b in davor if self._aehnlich(ziel[2], b[2], 32)), default=9999.0)

    @staticmethod
    def _nah(a, b) -> bool:
        return max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= SELBE_PX

    def _rang(self, farbe) -> int:
        """0: Ein Klick auf diese Farbe wirkt, mehr als einmal gesehen (der Knopf Start sagt noch nichts über die Ziele). 1: noch unklar. 2: Er wirkt nicht."""
        w = next((w for w in self._ziele if self._aehnlich(w[0], farbe, 32)), None)
        return 1 if w is None else 2 if w[2] > max(w[1], 1) else 0 if w[1] > max(w[2], 1) else 1

    def _ausschnitt(self, x: float, y: float):
        """Wie es um diesen Ort im letzten Bild aussieht."""
        if self._bild is None:
            return None
        bild, x0, y0, _ = self._bild
        teil = bild[max(round(y - y0) - GLATT_PX, 0):round(y - y0) + GLATT_PX + 1, max(round(x - x0) - GLATT_PX, 0):round(x - x0) + GLATT_PX + 1]
        return teil if teil.size else None

    def _geduld(self, erst: float = 0.0) -> float:
        """So lange nach einem Klick kann noch das Bild von davor dastehen. erst: solange er noch nicht weiss, wie schnell hier etwas geschieht."""
        return min(max(ALT_S, 3 * self.wirkung.antwort if self.wirkung.antwort else erst), ALT_MAX_S)

    def _wie_wirkte_es(self) -> None:
        """Sieht eine eben angeklickte Stelle jetzt anders aus?"""
        noch, schon = [], []
        for k in self._klicks_offen:
            if any(self._nah(k["ort"], o) for o in schon):  # nochmals auf dasselbe Ziel, ehe der erste etwas zeigte: Es ist eine Änderung, also ein Treffer
                continue
            jetzt, seit = self._ausschnitt(*k["ort"]), self._bild_bis - k["um"]  # wie alt der Klick im Bild war, nicht jetzt: Hielt den Rechner dazwischen etwas auf, sähe ein altes Bild sonst nach einem Klick ohne Wirkung aus
            anders = jetzt is None or jetzt.shape != k["davor"].shape or self._anders(k["davor"], jetzt)[0] > 0.2
            w = next((w for w in self._ziele if self._aehnlich(w[0], k["farbe"], 32)), None)
            if not anders and seit < self._geduld(ALT_LANG_S if w is None else 0.0):  # der erste auf diese Farbe bekommt mehr Zeit: Manche Seite antwortet langsam
                noch.append(k)
                continue
            if w is None:
                self._ziele = [*self._ziele, w := [k["farbe"], 0, 0]][-12:]
            if not anders or self._schon(k["ort"]) < 2:
                w[1 if anders else 2] += 1
            if (z := next((z for z in self.bogen.farben if self._aehnlich(z[0], k["farbe"], 32)), None)) is None:
                self.bogen.farben = [*self.bogen.farben, z := [k["farbe"], 0]][-12:]
            z[1] += 1
            self.wirkung.zaehle(k["art"], anders, max(self._bild_um - k["um"], 0.0))
            if anders:
                schon.append(k["ort"])
                self.wirkung.genau_dort(k["art"])
                self.wirkung.geprueft.add(k["art"])  # es geschah genau dort, wo er hingriff: Dafür braucht es keine Gegenprobe
                self._orte_traf[(round(k["ort"][0]), round(k["ort"][1]))] = self._schon(k["ort"]) + 1
                self._zweifel, self._fremde, self._leer_seit = False, 0, None
                self._groessen, self._traf = [*self._groessen, k["gross"]][-20:], [*self._traf, k["um"]][-40:]
                self._einfarbig = [*self._einfarbig, k["ein_fleck"]][-20:]
                self._tot = [t for t in self._tot if not self._nah(t, k["ort"])]
            else:
                self._tot = [*self._tot, k["ort"]][-40:]
        self._klicks_offen = noch

    def _urteil(self, k: dict, traf: bool, um: float) -> None:
        """Ein Klick auf etwas, das zieht: getroffen oder nicht (Verfolger). Danebengegriffen heisst hier nicht, dass es kein Ziel ist."""
        if not traf:
            self.bogen.ohne.append(round(um - self.beginn, 2))
            if (v := k["zieher"]).daneben >= 12 and not v.getroffen:  # so oft, und nie traf er: Dann nimmt es keine Klicks an
                self.wirkung.zaehle(k["art"], False)
            return
        if (w := next((w for w in self._ziele if self._aehnlich(w[0], k["farbe"], 32)), None)) is None:
            self._ziele = [*self._ziele, w := [k["farbe"], 0, 0]][-12:]
        w[1] += 1
        if (z := next((z for z in self.bogen.farben if self._aehnlich(z[0], k["farbe"], 32)), None)) is None:
            self.bogen.farben = [*self.bogen.farben, z := [k["farbe"], 0]][-12:]
        z[1] += 1
        self.wirkung.zaehle(k["art"], True, max(um - k["um"], 0.0))
        self.wirkung.genau_dort(k["art"])
        self.wirkung.geprueft.add(k["art"])
        self._zweifel, self._fremde, self._leer_seit = False, 0, None
        self._groessen, self._traf = [*self._groessen, k["gross"]][-20:], [*self._traf, k["um"]][-40:]

    def _spur_bei(self, x: float, y: float) -> tuple:
        """(Verfolger, Spur) des Ziels, das er genau hier fand und das umherzieht; sonst (None, None). Ist noch nicht klar, ob und wohin es zieht, sieht er kurz nochmals hin."""
        for (name, farbe), v in self._zieher.items():
            if (s := v.finde(x, y)) is None:
                continue
            if s.bilder < 2 and v.sah_ziehen and v.gemaechlich(s, self.boden.uhr() - s.um + self._klick_s + 0.03):
                return v, s
            for _ in range(2):
                if not (s.bilder < 2 and v.sah_ziehen or s.regt_sich and not v.zieht(s)) or name not in self.felder:
                    break
                f = self.felder[name]
                if (rest := self._bild_um + 0.02 - self.boden.uhr()) > 0:
                    self._schlafe(rest, "schauen")
                self._bild = None
                da = flecke(self._stueck(f), farbe)
                v.sieh((self._bild_um + self._bild_bis) / 2, [(max(f.x, 0) + a, max(f.y, 0) + b, c, g) for a, b, c, g in da], self._urteil)
            return (v, s) if v.zieht(s) else (None, None)
        return None, None

    def _text(self, name):
        x, y = self._feld(name).mitte()
        lage = self.boden.lage_bei(*self._am_schirm(x, y))
        self.halt()
        return "" if geschuetzt(lage) else " ".join(t for t in dict.fromkeys((lage.element, lage.sichtbar, lage.wert)) if t)[:400]

    @staticmethod
    def _anders(a, b) -> tuple[float, int]:
        """(welcher Teil anders ist, wie viele Pixel das sind)."""
        import numpy as np
        if a.shape != b.shape:
            return 1.0, a.size
        s, weg = 2 if min(a.shape[:2]) > 300 else 1, None
        for p, q in zip(ebenen(a, s), ebenen(b, s)):
            w = np.maximum(p, q) - np.minimum(p, q) > 24
            weg = w if weg is None else weg | w
        n = int(np.count_nonzero(weg))
        return n / max(weg.size, 1), n * s * s

    def _wechsel(self, name):
        """Wie viel davon anders ist als vor dem letzten Handgriff, 0 bis 1."""
        f = self._feld(name)
        return 0.0 if self._davor is None else round(self._anders(self._stueck(f, self._davor), self._stueck(f))[0], 4)

    def _zeit(self):
        return round(self.boden.uhr() - self.beginn, 3)

    def _bildzeit(self):
        """Wann das Bild entstand, nach dem er sich gerade richtet, auf derselben Uhr wie zeit(). Was sich bewegt, ist seither weiter."""
        self._hinsehen()
        return round(self._bild_um + self._foto_s / 2 - self.beginn, 3)

    # -- warten --
    def _schlafe(self, sekunden: float, wofuer: str = "warten") -> None:
        with self._messe(wofuer):
            self._schlafe_wirklich(sekunden)

    def _schlafe_wirklich(self, sekunden: float) -> None:
        ende = self.boden.uhr() + sekunden
        while (rest := ende - self.boden.uhr()) > 0:
            self.halt()
            self.boden.schlafe(min(rest, TAKT_S))
        self.halt()

    def _warte(self, sekunden=0.02):
        from .reflexsprache import Fehler
        if type(sekunden) not in (int, float) or not 0 <= sekunden <= 60:
            raise Fehler("warte braucht Sekunden, 0 bis 60")
        self._sag()
        self._schlafe(max(float(sekunden), 0.004), "eigene")
        self._bild = None
        self.programm.neues_bild()

    def _warte_bis(self, name, sekunden=2.0):
        """Wartet, bis sich das Feld seit dem letzten Handgriff geändert hat und dann steht. True: es ist so weit. So wird eine Klickfolge von selbst so schnell, wie das Programm antwortet.
        Sucht er sich seine Ziele selbst (flecken), genügt die Änderung: Er liest danach ohnehin neu, wo etwas ist. Mindestens drei Bilder, auch wenn sie lange dauern."""
        f, ende, sucht, vorher = self._feld(name), self.boden.uhr() + min(max(float(sekunden or 2.0), 0.05), 20.0), "flecken" in self.von_aussen, None
        if sucht and self._klicks_offen:
            ende = max(ende, self._klicks_offen[-1]["um"] + self._geduld())

        def anders():
            return self._davor is not None and self._viel(*self._anders(self._stueck(f, self._davor), self._stueck(f)))

        def steht():
            nonlocal vorher
            davor, vorher = vorher, self._stueck(f)
            return davor is not None and not self._viel(*self._anders(davor, vorher))
        return self._blicke(anders, None if sucht else steht, ende, 3)

    def _warte_neu(self, ort, sekunden=1.0):
        """Wartet nur, bis es an diesem Ort anders aussieht als im letzten Bild, nach dem sich das Programm richtete. Dann geht es sofort weiter, mit genau dem Bild, in dem es das sah: Es ist also sicher neu,
        ohne feste Wartezeit und ohne ein zweites Foto. False: In dieser Zeit änderte sich dort nichts."""
        from .reflexsprache import Fehler
        if type(sekunden) not in (int, float, type(None)):
            raise Fehler("warte_neu braucht einen Ort und Sekunden")
        ende = self.boden.uhr() + min(max(float(1.0 if sekunden is None else sekunden), 0.0), 60.0)
        if type(ort) is str:
            f, genug = self._feld(ort), self._viel
        else:  # ein Punkt oder eine Zelle: der kleine Fleck darum herum
            x, y = self._ort(ort)
            f, genug = Feld("", "stelle", x - GLATT_PX, y - GLATT_PX, 2 * GLATT_PX + 1, 2 * GLATT_PX + 1), lambda teil, pixel: teil > 0.2
        if self._zuletzt is None:
            self._zuletzt, self._bild = self._hinsehen(), None
        davor = self._stueck(f, self._zuletzt)
        if self._bild is not None and self._bild is not self._zuletzt and genug(*self._anders(davor, self._stueck(f))):  # er sah selbst schon hin, das Programm noch nicht
            return True
        return self._blicke(lambda: genug(*self._anders(davor, self._stueck(f))), None, ende, 2)

    def _blicke(self, anders, steht, ende: float, mindestens: int) -> bool:
        """Sieht hin, bis anders() gilt, und wenn es darauf ankommt, bis es danach steht(). Dauert ein Foto lang, zählt, wann das erste nach einem Handgriff beginnt: Zu früh zeigt es noch das Alte, und das nächste
        kostet nochmals so viel. Darum lernt er im Lauf, wie lange die Antwort braucht, und beginnt so, dass meist schon das erste Foto sie zeigt. Verlassen tut er sich darauf nie: Es zählt, was im Bild ist."""
        nach_hand, bilder, neu = self.boden.uhr() - self._hand_um < 0.1 and self._foto_s > BLICK_S, 0, False
        if nach_hand and (rest := self._hand_um + self._vorlauf - self.boden.uhr()) > 0:
            self._schlafe(rest)
        while True:
            seit, self._bild, schon = self.boden.uhr(), None, self.bogen.zeiten.get("schauen", 0.0)
            self._hinsehen()
            with self._messe("finden"):
                bilder, war, neu = bilder + 1, neu, anders()
            if not neu:  # ein Foto, auf dem noch nichts Neues steht, ist Warten
                dauerte = self.bogen.zeiten["schauen"] - schon
                self.bogen.zeiten["schauen"], self.bogen.zeiten["warten"] = schon, self.bogen.zeiten.get("warten", 0.0) + dauerte
            if nach_hand and neu and not war and bilder <= 2:
                self._vorlauf = min(max(self._vorlauf + (AB_VOR if bilder == 2 else -AB_ZURUECK) * self._foto_s, 0.0), self._foto_s)
            fertig = neu and (steht is None or steht())
            if fertig or self.boden.uhr() > ende and bilder >= mindestens:
                self.programm.neues_bild()
                return fertig or neu
            self._schlafe(max((BLICK_S if steht is None or not neu else BILDTAKT_S) - (self.boden.uhr() - seit), 0.001))

    @staticmethod
    def _viel(teil: float, pixel: int) -> bool:
        """Hat sich wirklich etwas geändert? Ein blinkender Cursor nicht, eine einzige Kachel in einem grossen Raster schon."""
        return teil > 0.02 or pixel >= 80

    # -- Hände --
    def _ort(self, ort, y=None, zeile=None) -> tuple[float, float]:
        """Ein Ort im Fenster: ein Feld, eine Zelle davon (feld, spalte, zeile), oder x, y wie in dem Bild, das Claude sah."""
        from .reflexsprache import Fehler
        if type(ort) in (tuple, list) and y is None and 2 <= len(ort) <= 3:
            return self._ort(*ort)
        if type(ort) is str:
            f = self._feld(ort)
            if y is None and zeile is None:
                return f.mitte()
            if f.art == "raster" and type(y) in (int, float) and type(zeile) in (int, float) and 0 <= y < f.spalten and 0 <= zeile < f.zeilen:
                return f.zelle(y, zeile)
            raise Fehler(f"eine Zelle ist (\"{ort[:20]}\", spalte, zeile), beide ab 0 und im Raster")
        if type(ort) in (int, float) and type(y) in (int, float) and zeile is None:
            return (ort - self.ux) * self.fx, (y - self.uy) * self.fy
        raise Fehler("ein Ort ist ein Feld, eine Zelle (feld, spalte, zeile) oder x, y")

    def _am_schirm(self, x: float, y: float) -> tuple[int, int]:
        f = self.fenster
        if not (0 <= x < f.breite and 0 <= y < f.hoehe):
            from .reflexsprache import Fehler
            bild = lambda x, y: f"({x / self.fx + self.ux:.0f}, {y / self.fy + self.uy:.0f})"  # noqa: E731  so, wie das Programm rechnet
            raise Fehler(f"der Ort {bild(x, y)} liegt ausserhalb des Fensters, das geht von {bild(0, 0)} bis {bild(f.breite - 1, f.hoehe - 1)}: begrenzen Sie ihn mit min und max")
        return round(f.links + x), round(f.oben + y)

    def _vor_der_hand(self, art: str = "") -> None:
        """Vor jedem Handgriff: alles noch wie es war? Wirkten die letzten? Redet er gerade mit gehaltener Taste, wartet der Handgriff."""
        while self.boden.spricht():
            self._schlafe(0.02)
        if art and not self.blind:
            if self.boden.uhr() - self._bild_um > (SIEHT_S if self.felder else 4 * SIEHT_S):  # wer selbst nie hinsieht, tut es hier ab und zu
                self._bild = None
                self._hinsehen()
            if self.wirkung.umbruch is not None:
                self._umbruch()
            ja, nein, _ = self.wirkung.arten.get(art, (0, 0, 0))
            while art not in self._aussen and not ja and nein + sum(k["art"] == art for k in self._klicks_offen) + self.wirkung.offen(art) >= PROBEN and self.wirkung.offen(art):  # sie wirkte noch nie: zuerst wissen, ob die letzten etwas taten
                self._schlafe(BLICK_S)
                self._bild = None
                self._hinsehen()
                ja, nein, _ = self.wirkung.arten.get(art, (0, 0, 0))
            self._wirkt_es(art)
        if (rest := HAND_S - (self.boden.uhr() - self._hand_um)) > 0:
            with self._messe("greifen"):
                self.boden.schlafe(rest)
        if self.von_aussen & {"wechsel", "warte_bis"}:
            self._davor = self._hinsehen()
        self.sieh_nach()
        self.halt()

    def _nach_der_hand(self, art: str = "", ort: tuple[float, float] | None = None, fleck: bool = False) -> None:
        """art: welche Bedienung ("klick", "taste left"); leer: nichts, was man sehen müsste. ort: Dort soll sich etwas tun. fleck: Das beurteilt _wie_wirkte_es genauer."""
        if self.bogen.haende:
            self._pause = max(self._pause, self.boden.uhr() - self._hand_um)
        self._hand_um, self._zuletzt, self._bild = self.boden.uhr(), self._bild or self._zuletzt, None
        self.bogen.haende += 1
        if art in self._aussen:
            self.wirkung.zaehle(art, True, self.wirkung.antwort)
        elif art and not self.blind:
            self.wirkung.von = self.wirkung.von if self.wirkung.von is not None else self._hand_um
            if not fleck:
                self.wirkung.hand(art, self._hand_um, None if ort is None else (ort[0] - self._ab[0], ort[1] - self._ab[1]))
            if art not in self.wirkung.arten and not self.von_aussen & {"warte_bis", "warte_neu", "wechsel"}:  # zum ersten Mal: hinsehen, bis es wirkt. Danach volles Tempo. Sieht das Programm selbst nach, genügt das
                self._erst_sehen(art)
        self._sag()

    def _umbruch(self) -> None:
        """Plötzlich sieht das Feld viel anders aus als nach jedem Handgriff bisher. Weiss er, wie seine Ziele aussehen, fasst er ohnehin nichts anderes an, und es geht weiter (Schluss macht erst _keine_ziele).
        Sonst hält er kurz still: Flackerte es nur oder rutschte das Feld weg, geht es weiter. Ist das Feld selbst weg, ist Schluss. Im Zweifel macht er weiter, und dann genügt es, dass zwei Griffe nichts mehr tun."""
        if self._sicher():
            self.wirkung.umbruch = None
            return
        bis = self.boden.uhr() + BRUCH_S
        while not self.wirkung.wieder_wie_vorher():
            if self.boden.uhr() > bis:
                self._gesucht_um, self._ganz, weg = self.boden.uhr(), self._hinsehen(ganz=True)[0], False
                try:
                    if self._finde_felder():  # es rutschte nur weg
                        self.wirkung.umbruch = None
                        return
                except Angehalten as e:
                    if e.grund != "verrutscht":
                        raise
                    weg = True
                if weg and self._ersetzt(0.0):
                    raise Angehalten("steht", "Das Feld ist nicht mehr da, seit einer Sekunde steht etwas anderes dort. Danach hat er nichts mehr angefasst", "ersetzt")
                self.wirkung.umbruch, self.wirkung.hintereinander = None, OHNE_WIRKUNG - 2
                return
            self._schlafe(2 * BILDTAKT_S)
            self._bild = None
            self._hinsehen()

    def _ersetzt(self, lang: float) -> bool:
        """Steht seit so vielen Sekunden etwas ganz anderes da als beim letzten Treffer?"""
        if not self.wirkung.anders_als_im_spiel():
            self._ersetzt_seit = None
            return False
        self._ersetzt_seit = self._ersetzt_seit if self._ersetzt_seit is not None else self.boden.uhr()
        return self.boden.uhr() - self._ersetzt_seit >= lang

    def _sicher(self) -> bool:
        """Weiss er, wie seine Ziele aussehen? Dann ist nichts anderes eines."""
        ziele = [w for w in self._ziele if self._rang(w[0]) == 0]
        return sum(w[1] for w in ziele) >= KENNT_ZIELE and len(ziele) < BUNT

    def _wirkte_das_letzte(self) -> None:
        """Das Programm ist zu Ende, und der letzte Handgriff vielleicht der einzige: Erst hinsehen, ob er etwas tat. Ging dabei ein Fenster zu, ist das kein Fehler mehr."""
        bis = self.boden.uhr() + ALT_LANG_S + ALT_S
        try:
            while not self.blind and (self._klicks_offen or self.wirkung.offen()) and self.boden.uhr() < bis:
                self._schlafe(2 * BILDTAKT_S)
                self._bild = None
                self._hinsehen()
        except Angehalten as e:
            if e.grund in ("stopp", "esc", "maus"):
                raise

    def _erst_sehen(self, art: str) -> None:
        while (any(k["art"] == art for k in self._klicks_offen) or self.wirkung.offen(art)) and self.boden.uhr() - self._hand_um < ALT_S:
            self._schlafe(BLICK_S)
            self._bild = None
            self._hinsehen()

    def _wirkt_es(self, art: str) -> None:
        """Bewirken seine Handgriffe nichts, hört er sofort auf, statt weiterzudrücken: Dann liegt das Feld woanders, das Spiel ist aus, oder es nimmt diese Bedienung nicht an."""
        w = self.wirkung
        ja, _, zuletzt = w.arten.get(art, (0, 0, 0))
        wie = art.split(" ")[0]
        if ja >= PROBEN and art not in w.geprueft and sum(a.split(" ")[0] == wie and w.arten.get(a, (0,))[0] >= PROBEN for a in w.geprueft) >= GENUG_PROBEN:  # zwei Tasten wirkten nachweislich: Die übrigen prüft er nicht einzeln, sonst stünde er bei zwanzig Tasten acht Sekunden still
            w.geprueft.add(art)
        if ja >= PROBEN and art not in w.geprueft and not w.unklar:  # kam das wirklich von ihm?
            if not w.pruefe(art):
                w.still(True)
                bis = self.boden.uhr() + GEGENPROBE_S
                while self.boden.uhr() < bis:
                    self._schlafe(2 * BILDTAKT_S)
                    self._bild = None
                    self._hinsehen()
                w.still(False, art)
            ja, _, zuletzt = w.arten.get(art, (0, 0, 0))
        if ja and w.nur_ein_zaehler(art):
            ja, _, zuletzt = w.arten.get(art, (0, 0, 0))
        if not w.treffer and self.felder and self.stand is None and self.bogen.haende >= 10 and self.boden.uhr() - self.beginn > KLEIN_S and not self._klicks_offen:
            l, o, r, u = self._bereich()
            if (r - l) * (u - o) < KLEIN * self.fenster.breite * self.fenster.hoehe:
                raise Angehalten("wirkungslos", f"Er sieht nur {r - l} mal {u - o} Pixel, und nach {self.bogen.haende} Handgriffen ist darin keine Wirkung zu erkennen: Das Feld ist zu klein, um zu wissen, ob es klappt", "kleines_feld")
        if w.unklar or art in self._aussen or art in self._unklar or not (not ja and zuletzt >= (PROBEN_FLECK if self._gesucht else PROBEN) or w.hintereinander >= OHNE_WIRKUNG):
            return
        if self._ganz is not None and art not in ("klick", "doppelklick") and self._aussen_anders():
            if self._aussen_anders(davor_eben=True):  # auch ohne ihn, gleich hintereinander: Dann ist das kein Beleg
                self._unklar.add(art)
                w.weiss_nicht(art)
                w.ohne.add(art)
                return
            self._aussen.add(art)
            w.gilt(art)
            return
        if self._ganz is not None and self.boden.uhr() - self._gesucht_um > 2.0:  # vielleicht ist es nur verrutscht
            self._bild, self._gesucht_um = None, self.boden.uhr()
            self._ganz = self._hinsehen(ganz=True)[0]
            self.lass_alles()
            if self._finde_felder():
                self._gesucht_um = self.boden.uhr()
                return
        if self._mach_weit():
            return
        zuvor = w.treffer >= PROBEN
        if zuvor and not self._zweifel:  # eine kurze Pause, und noch drei: Erst wenn auch die nichts tun, ist Schluss
            self._zweifel, w.hintereinander = True, OHNE_WIRKUNG - 3
            self._schlafe(NOCHMALS_S)
            self._bild = None
            return
        raise Angehalten("steht" if zuvor else "wirkungslos", ("Die letzten Handgriffe änderten nichts mehr" if zuvor else "Die ersten Handgriffe änderten nichts, darum hielt er gleich an") + f". Gewirkt haben: {w.bericht()}. Warum, zeigt nur das Bild", "ohne_wirkung")

    def _aussen_anders(self, davor_eben: bool = False) -> bool:
        """Tat sich im Fenster etwas, ausserhalb seiner Felder? Ein Knopf wirkt oft anderswo. davor_eben: verglichen mit eben jetzt statt mit dem Anfang, und nur, wenn sich dort viel bewegt."""
        l, o, r, u = self._bereich()
        if davor_eben:
            self._bild = None
            jetzt = self._hinsehen(ganz=True)[0]
            self._schlafe(0.15)
        davor, self._bild = (jetzt if davor_eben else self._ganz).copy(), None
        jetzt = self._hinsehen(ganz=True)[0].copy()
        self._bild = None
        davor[o:u, l:r] = jetzt[o:u, l:r] = 0
        if davor_eben:  # bewegt sich dort nur eine Kleinigkeit (eine Uhr, ein Balken), ist die Änderung seit dem Anfang trotzdem von ihm
            return davor.shape == jetzt.shape and self._anders(davor, jetzt)[0] > 0.05
        return davor.shape == jetzt.shape and self._viel(*self._anders(davor, jetzt))

    @staticmethod
    def _tastenname(name) -> str:
        from .reflexsprache import Fehler
        if type(name) is not str or not name.strip():
            raise Fehler("eine Taste ist ein Text, etwa \"left\"")
        return DEUTSCH.get(name.strip().lower(), name.strip())

    def _taste_ok(self, name, halten: bool = False) -> tuple[str, frozenset]:
        """Darf er diese Taste hier drücken? Pfeile, Buchstaben und Leertaste ohne Umweg, solange der Cursor nicht an einem heiklen Ort steht; was etwas auslöst, erst nach einem frischen Blick."""
        kombi = self._tastenname(name)
        folge = schritte(kombi)
        if warum := tasten_grund(kombi, folge):
            from .reflexsprache import Fehler
            raise Fehler(warum)
        s = folge[0]
        self._vor_der_hand(f"taste {kombi}")
        tut = bool(s & BRAUCHT_BLICK) or CTRL in s
        for _ in range(3):
            with self._messe("fragen"):
                lage = self.fokus(frisch=tut)
            self.sieh_nach()  # die Frage an Windows hat vielleicht gedauert
            self.halt()
            if self._fokus[0] >= self._fokus_ab:  # sonst galt die Antwort noch der Seite von davor
                break
        warum = "ein Feld für Passwort oder Karte" if geschuetzt(lage) else fenster_grund(lage.prozess, lage.titel, self.regeln) if lage.prozess else ""
        if not warum and (tut or lage.typ in KNOPF_TYPEN):
            e = pruefe("key", {"text": kombi}, lage, self.regeln)
            warum = "" if e.art == ERLAUBT else e.grund
        if not warum and ENTER in s and lage.typ in ("edit", "combobox") and lage.prozess.lower() in self.regeln.browser and (adressfeld(lage, self.regeln) or not sucht(lage)):
            warum = "Enter schickt in einem Formular ab, was darin steht"  # sonst geht das ohne Karte, weil Claude hinsieht; hier sieht niemand hin
        ziffer = next((str(c - (48 if c <= 57 else 96)) for c in s if 48 <= c <= 57 or 96 <= c <= 105), "") if len(s) == 1 else ""
        self._ziffern = (self._ziffern + ziffer)[-40:] if ziffer else ""
        if zahlungsdaten(self._ziffern):
            warum = "sieht nach Karten- oder Kontonummer aus"
        if warum:
            raise Angehalten("gesperrt", f"Taste {kombi}: {warum}. Das tut kein Reflex")
        if ESC in s:
            if halten:
                from .reflexsprache import Fehler
                raise Fehler('Escape nur antippen, taste("esc"): Damit hält der Nutzer an, und solange es unten ist, hört er ihn nicht')
            self._schlafe(max(0.0, ESC_S - (self.boden.uhr() - self._esc_um)))
        return kombi, s

    def _taste(self, name, mal=1):
        from .reflexsprache import Fehler
        if type(mal) not in (int, float, bool) or mal != mal or mal > 300:
            raise Fehler("mal ist, wie oft er tippt: eine Zahl bis 30. Länger gedrückt: tasten([...]) oder halte(taste, sekunden)")
        mal = min(max(round(mal), 0), 30)  # gerechnete Abstände sind oft keine ganzen Zahlen
        for _ in range(mal):
            kombi, s = self._taste_ok(name)
            self._merke_griff(f"taste {kombi}")
            with self._messe("greifen"):
                if ESC in s:
                    self._esc_um = math.inf  # solange er es selbst drückt
                self._drueck(kombi)
                self.boden.schlafe(self.druck_s)
                self._hoch(kombi)
                if ESC in s:
                    self._esc_um = self.boden.uhr()
            if s & BRAUCHT_BLICK:
                self._fokus_ab = self.boden.uhr()  # danach steht der Cursor vielleicht woanders
            self._nach_der_hand(f"taste {kombi}")

    def _drueck(self, kombi: str) -> None:
        with self._sperre:
            if self.aus is not None:
                raise self.aus
            self.unten[kombi] = True
            self.boden.runter(kombi)

    def _hoch(self, kombi: str) -> None:
        with self._sperre:
            if self.unten.pop(kombi, None):
                self.boden.hoch(kombi)

    def _halte(self, name, sekunden):
        from .reflexsprache import Fehler
        if type(sekunden) not in (int, float) or not 0 <= sekunden <= 20:
            raise Fehler("halte braucht Sekunden, 0 bis 20")
        kombi, _ = self._taste_ok(name, halten=True)
        self._drueck(kombi)
        try:
            self._schlafe(float(sekunden), "eigene")
        finally:
            self._hoch(kombi)
        self._nach_der_hand(f"taste {kombi}")

    _druecke = _taste  # "druecke" heisst drücken, nicht halten: So verstand es das echte Sonnet 5.5

    def _unten(self, name):
        kombi, _ = self._taste_ok(name, halten=True)
        if kombi in self.unten:  # sie ist es schon: kein neuer Handgriff
            return self._nach_der_hand()
        self._drueck(kombi)
        self._nach_der_hand(f"taste {kombi}")

    def _tasten(self, namen=()):
        """Genau diese Tasten sind unten, alle anderen los: So steuert man etwas, das sich bewegt."""
        from .reflexsprache import Fehler
        if type(namen) is str:
            namen = [namen]
        if type(namen) not in (list, tuple) or len(namen) > 6 or any(type(n) is not str for n in namen):
            raise Fehler('tasten braucht eine Liste, etwa tasten(["w", "d"])')
        soll = [self._tastenname(n) for n in namen]
        for k in [k for k in list(self.unten) if k not in soll]:
            self._hoch(k)
        for n in soll:
            if n not in self.unten:
                self._unten(n)

    def _los(self, name=None):
        if name is None:
            self.lass_alles()
        else:
            self._hoch(self._tastenname(name))

    def _frag_stelle(self, px: int, py: int, aktion: str, daten: dict | None) -> Lage:
        """Was sagt Windows, was dort liegt? Nur zurück, wenn er dort klicken darf und inzwischen nichts dazwischenkam."""
        with self._messe("fragen"):
            lage = self.boden.lage_bei(px, py)
        self.sieh_nach()
        self.halt()
        if warum := self._klick_grund(lage, aktion, daten):
            raise Angehalten("gesperrt", f"Klick: {warum}. Das tut kein Reflex")
        return lage

    def _orte(self, wie: str, *angaben) -> list | None:
        """Vor der Hand: Dabei wartet er vielleicht, oder er merkt, dass das Feld verrutscht ist. Der Ort gilt erst danach. None: Das Ziel stammt aus dem Bild von davor, er sieht zuerst neu hin."""
        orte, war = [self._ort(*a) for a in angaben], self._verrutscht
        self._vor_der_hand(wie)
        if self._verrutscht != war:
            if any(self._nah(z, o) for z in self._gesucht for o in orte):
                self._bild, self._gesucht = None, []
                return None
            orte = [self._ort(*a) for a in angaben]
        return orte

    def _stelle_ok(self, x: float, y: float, aktion: str, daten: dict | None = None) -> tuple[int, int] | None:
        """None: Das ist kein Ziel, er lässt es. Darf er hier klicken? Frisch gefragt: Wo eben noch Spielfeld war, kann jetzt "Kaufen" stehen. Ausnahme: dieselbe Fläche (_wie_eben)."""
        px, py = self._am_schirm(x, y)
        if not self.boden.gehoert(self.boden.fenster_bei(px, py), self.fenster.hwnd):
            raise Angehalten("fenster", "An dieser Stelle liegt ein anderes Fenster")
        feld, farbe = self._glatter_fleck(x, y) if aktion == "left_click" and not daten else ("", None)
        anblick = self._anblick(x, y) if feld and farbe is None else None
        self._schnell = self._wie_eben(feld, farbe, (px, py)) if farbe is not None else anblick is not None and self._sieht_aus_wie_eben(feld, anblick, (px, py))
        if self._schnell:
            return px, py
        gefragt = self.boden.uhr()
        lage = self._frag_stelle(px, py, aktion, daten)
        if lage.typ in KNOPF_TYPEN:
            if self.nur_flaeche:
                from .reflexknopf import ist_das_feld
                return (px, py) if (f := next((f for f in self.felder.values() if f.x <= x < f.x + f.b and f.y <= y < f.y + f.h), None)) is not None and ist_das_feld(self, f, lage) else None
            z = next((z for z in self._gesucht if self._nah(z, (x, y))), None)
            if z is not None and self._knoepfe < PROBEN and (self.wirkung.treffer >= KENNT_ZIELE or self._sicher() and (self._rang(z[2]) or not self._so_gross(z[3]))):  # bis hierher waren die Ziele keine Knöpfe
                for _ in range(3):  # ein Browser antwortet an einer neuen Stelle zuerst nur ungefähr, manchmal mit dem Knopf, der eben noch dort war
                    self._schlafe(0.06)
                    lage = self._frag_stelle(px, py, aktion, daten)
                    if lage.typ not in KNOPF_TYPEN:
                        break
                else:
                    self._kein_ziel = [*self._kein_ziel, (x, y)][-20:]  # der für eine neue Runde, oder ein ganz anderer: Er lässt ihn und spielt weiter, solange Ziele kommen
                    return None
            else:
                self._knoepfe += 1
        if (farbe is not None or anblick is not None) and self._ist_flaeche(lage):
            davor = self._flaechen.get(feld) or {}
            farben, bilder = davor.get("farben", []), davor.get("bilder", [])
            if farbe is None:
                bilder = [*(b for b in bilder if not self._gleicher_anblick(b, anblick)), anblick][-6:]
            elif not any(self._aehnlich(farbe, g, 12) for g in farben):
                farben = [*farben, farbe][-6:]
            self._flaechen[feld] = {"farben": farben, "bilder": bilder, "seit": self.boden.uhr(), "ort": (px, py), "seite": self._seite, "dauert": self.boden.uhr() - gefragt}  # am Stück: Ein anderer Faden liest mit
        elif not self._ist_flaeche(lage):  # eine Aufschrift auf derselben Fläche sagt über die Fläche nichts
            self._flaechen.pop(feld, None)
        return px, py

    def _klick_grund(self, lage: Lage, aktion: str, daten: dict | None = None) -> str:
        """Warum er dort nicht klicken darf, sonst ""."""
        if warum := fenster_grund(lage.prozess, lage.titel, self.regeln):
            return warum
        e = pruefe(aktion, daten or {}, lage, self.regeln)
        return "" if e.art == ERLAUBT else e.grund

    # Viele Klicks in dieselbe Fläche: Jede Frage an Windows kostet dort Hundertstel, weil es für eine Zeichenfläche oder eine Kachel ohne Namen erst spät sicher ist. Darum gilt die Antwort weiter,
    # aber nur, wo alles davon stimmt: dasselbe Feld, derselbe Fenstertitel (Zahlen darin zählen nicht), höchstens FLAECHE_S her (ein eigener Faden fragt währenddessen weiter), Windows nannte dort kein Bedienelement, und der
    # Fleck unter dem Klick ist glatt und genau in einer Farbe, die Windows in diesem Feld schon als harmlos nannte. Ein Knopf, der dort neu auftaucht, hat eine Aufschrift, ein Zeichen oder eine
    # andere Farbe: Dann wird wieder gefragt. Fenster, Maus, Stopp und Titel prüft er unverändert vor jedem Klick.
    @staticmethod
    def _ist_flaeche(lage: Lage) -> bool:
        return lage.typ in FLAECHEN and not lage.passwort and lage.lesbar

    def _glatter_fleck(self, x: float, y: float) -> tuple[str, tuple | None]:
        """(Feld, Farbe), wenn um diesen Ort herum im frischen Bild alles dieselbe Farbe hat; sonst Farbe None."""
        name = next((n for n, f in self.felder.items() if f.x <= x < f.x + f.b and f.y <= y < f.y + f.h), "")
        if not name:
            return "", None
        if self._bild is None or self.boden.uhr() - self._bild_um > FLAECHE_BILD_S:
            self._bild = None
            self._hinsehen()
        bild, x0, y0, _ = self._bild
        l, o = round(x - x0) - GLATT_PX, round(y - y0) - GLATT_PX
        fleck = bild[max(o, 0):o + 2 * GLATT_PX + 1, max(l, 0):l + 2 * GLATT_PX + 1].reshape(-1, 3) if l >= 0 and o >= 0 else bild[:0].reshape(-1, 3)
        if len(fleck) < (2 * GLATT_PX + 1) ** 2 or int((fleck.max(axis=0) - fleck.min(axis=0)).max()) > 16:
            return name, None
        return name, tuple(int(v) for v in fleck[len(fleck) // 2])

    def _gilt_noch(self, feld: str) -> dict | None:
        """Was Windows eben über dieses Feld sagte, solange es noch gilt."""
        f = self._flaechen.get(feld)
        return None if f is None or f["seite"] != self._seite or self.boden.uhr() - f["seit"] > min(max(FLAECHE_S, 2.5 * f["dauert"]), FLAECHE_LANG_S) else f

    def _wie_eben(self, feld: str, farbe: tuple, ort: tuple[int, int]) -> bool:
        if (f := self._gilt_noch(feld)) is None or not any(self._aehnlich(farbe, g, 12) for g in f["farben"]):
            return False
        f["ort"] = ort
        return True

    # Eine Zielscheibe mit Ringen ist nirgends glatt. Dann gilt dasselbe für den ganzen Anblick: Sieht die Stelle Punkt für Punkt so aus wie eine, die Windows in diesem Feld eben als harmlos nannte, ist es dasselbe
    # Ding an einem anderen Ort. Eine Aufschrift, ein anderes Zeichen oder ein anderer Knopf sieht anders aus: Dann wird gefragt.
    def _anblick(self, x: float, y: float):
        """Das Bild um diesen Ort, ein paar Punkte grösser als verglichen wird; None: zu nah am Rand."""
        import numpy as np
        bild, x0, y0, _ = self._bild
        r = ANBLICK_PX + ANBLICK_RUCKT
        l, o = round(x - x0) - r, round(y - y0) - r
        stueck = bild[max(o, 0):o + 2 * r + 1, max(l, 0):l + 2 * r + 1]
        return stueck.astype(np.int16) if stueck.shape[:2] == (2 * r + 1, 2 * r + 1) else None

    @staticmethod
    def _gleicher_anblick(a, b) -> bool:
        """Dasselbe, vielleicht um ein, zwei Punkte verschoben: Kein Fleck darin weicht ab, auch kein kleiner."""
        import numpy as np
        r, kern = ANBLICK_RUCKT, a[ANBLICK_RUCKT:-ANBLICK_RUCKT, ANBLICK_RUCKT:-ANBLICK_RUCKT]
        h, w = kern.shape[:2]
        for dy, dx in sorted(((dy, dx) for dy in range(-r, r + 1) for dx in range(-r, r + 1)), key=lambda p: abs(p[0]) + abs(p[1])):
            weg = np.abs(kern - b[r + dy:r + dy + h, r + dx:r + dx + w]).max(axis=2)
            if int((weg > 48).sum()) <= 0.02 * weg.size:
                return True
        return False

    def _sieht_aus_wie_eben(self, feld: str, anblick, ort: tuple[int, int]) -> bool:
        if (f := self._gilt_noch(feld)) is None or not any(self._gleicher_anblick(b, anblick) for b in f.get("bilder", ())):
            return False
        f["ort"] = ort
        return True

    def _flaechen_wache(self) -> None:
        """Fragt Windows nebenher weiter, was unter dem letzten schnellen Klick liegt. Ist es keine harmlose Fläche mehr, hält er an."""
        while not self._fertig.wait(0.05):
            for name, f in list(self._flaechen.items()):
                if self.boden.uhr() - f["seit"] < FLAECHE_S / 4 or f["seite"] != self._seite:
                    continue
                seit, ort = self.boden.uhr(), f["ort"]
                try:
                    lage = self.boden.lage_bei(*ort)
                    warum = self._klick_grund(lage, "left_click")
                except Exception:  # keine Antwort: Dann läuft sie ab, und der nächste Klick fragt selbst
                    continue
                if self._fertig.is_set():
                    return
                if warum:
                    self.aus = self.aus or Angehalten("gesperrt", f"Klick: {warum}. Das tut kein Reflex")
                    self.lass_alles()
                    return
                if self._ist_flaeche(lage):
                    f["seit"], f["dauert"] = seit, self.boden.uhr() - seit
                else:
                    self._flaechen.pop(name, None)

    def _klicke(self, ort, y, zeile, art: str, wie: str) -> None:
        wie += f" {ort}" if type(ort) is str and y is None and zeile is None else ""  # ein Knopf wirkt oft anderswo, und jeder für sich
        if (orte := self._orte(wie, (ort, y, zeile))) is None:
            self._bild = None
            return
        x, y = orte[0]
        verfolger, spur = self._spur_bei(x, y) if self._gesucht else (None, None)
        if spur is not None:
            return self._klicke_ziehendes(verfolger, spur, art, wie)
        if (stelle := self._stelle_ok(x, y, art)) is None:
            self._bild = None
            return
        px, py = stelle
        ziel = next((z for z in self._gesucht if self._nah(z, (x, y))), None)
        for v in self._zieher.values():
            v.vergiss(x, y)
        davor = self._ausschnitt(x, y) if ziel is not None else None
        ein_fleck = davor is not None and self._ein_fleck(ziel)
        self._merke_griff(wie, (x, y))
        self._greif_zu(px, py, art)
        self.bogen.klicks += 1
        if ziel is not None and self._leer_seit is not None:
            self._fremde += 1
        if davor is not None:
            self._klicks_offen = [*self._klicks_offen, {"art": wie, "ort": (x, y), "um": self.boden.uhr(), "farbe": ziel[2], "gross": ziel[3], "davor": davor, "ein_fleck": ein_fleck}][-12:]
        self._merke_ort(x, y)
        self._fokus_ab = self.boden.uhr()
        self._nach_der_hand(wie, None if " " in wie else (x, y), fleck=davor is not None)

    def _greif_zu(self, px: int, py: int, art: str) -> None:
        with self._messe("greifen"):
            for noch in (2, 1, 0):
                self._letzter_blick(px, py)
                try:
                    if self._schnell and hasattr(self.boden, "klick_flink"):
                        self.boden.klick_flink(px, py)
                    else:
                        self.boden.klick(px, py, art)
                    break
                except OSError:  # Der Zeiger landete daneben, geklickt ist noch nichts: Eine Hand, die nur auf der Maus liegt, ist kein Grund aufzuhören
                    if not noch or self.boden.maus_genommen():
                        raise
                    self.boden.schlafe(0.03)
                    self.halt()

    def _klicke_ziehendes(self, v: Verfolger, s, art: str, wie: str) -> None:
        """Dorthin, wo es ist, wenn der Klick ankommt. Auf dasselbe klickt er erst wieder, wenn feststeht, dass der letzte danebenging."""
        if s.klick is not None or self.boden.uhr() - s.um > 0.4:
            self._bild = None
            return
        f = next((f for f in self.felder.values() if f.x <= s.x < f.x + f.b and f.y <= s.y < f.y + f.h), None)
        rahmen = (max(f.x, 0), max(f.y, 0), min(f.x + f.b, self.fenster.breite), min(f.y + f.h, self.fenster.hoehe)) if f is not None else (0, 0, self.fenster.breite, self.fenster.hoehe)
        for _ in range(3):  # fragte er Windows, ist es inzwischen weiter
            ab, stufe = self.boden.uhr(), v.stufe()
            x, y = v.ziele(s, ab + self._klick_s, stufe, rahmen)
            if art == "left_click":
                x, y = self._glatt_daneben(s, x, y, rahmen)
            if (stelle := self._stelle_ok(x, y, art)) is None:
                self._bild = None
                return
            if (dauerte := self.boden.uhr() - ab) < 0.015 or math.hypot(*s.v) * dauerte < 0.2 * s.gross:  # so weit weg ist es noch nicht
                break
        self._merke_griff(wie, (x, y))
        self._greif_zu(*stelle, art)
        um = self.boden.uhr()
        self._klick_s = 0.7 * self._klick_s + 0.3 * min(um - ab, 0.1)
        self.bogen.klicks += 1
        v.geklickt(s, um, stufe, art=wie, farbe=s.farbe, gross=s.gross, zieher=v)
        self._merke_ort(x, y)
        self._fokus_ab = um
        self._nach_der_hand(wie, (x, y), fleck=True)

    def _glatt_daneben(self, s, x: float, y: float, rahmen) -> tuple[float, float]:
        """Der vorausgerechnete Ort liegt im Bild oft gerade auf der Kante des Ziels. Dort müsste er bei jedem Klick auf Windows warten, und das Ziel zöge weiter. Ein paar Pixel vor oder zurück auf seiner Bahn trifft er es auch, und
        dort ist es glatt und in einer Farbe, zu der Windows eben etwas sagte. Geprüft wird danach genau wie sonst (_stelle_ok)."""
        tempo, (l, o, r, u) = math.hypot(*s.v), rahmen
        if tempo < 1:
            return x, y
        vor = zurueck = int(0.27 * s.gross)
        if not all(Verfolger.ganz_da(s, rahmen)):  # es kommt eben erst herein: Weiter vorn ist noch nichts davon, aber dort, wo er es sah, bleibt es
            vor, zurueck = 0, int(math.hypot(x - s.x, y - s.y))
        for weg in sorted(range(-zurueck, vor + 1), key=abs):
            a, b = x + weg * s.v[0] / tempo, y + weg * s.v[1] / tempo
            if l < a < r - 1 and o < b < u - 1:
                feld, farbe = self._glatter_fleck(a, b)
                if farbe is not None and feld in self._flaechen and self._wie_eben(feld, farbe, self._flaechen[feld]["ort"]):
                    return a, b
        return x, y

    def _klick(self, ort, y=None, zeile=None):
        self._klicke(ort, y, zeile, "left_click", "klick")

    def _doppelklick(self, ort, y=None, zeile=None):
        self._klicke(ort, y, zeile, "double_click", "doppelklick")

    def _ziehe(self, von, nach):
        if (orte := self._orte("ziehe", (von,), (nach,))) is None:
            return
        a, b = orte
        ziel = self._am_schirm(*b)

        def ablage() -> Lage:
            lage = self.boden.lage_bei(*ziel)
            if geschuetzt(lage) or not self.boden.gehoert(self.boden.fenster_bei(*ziel), self.fenster.hwnd):
                raise Angehalten("gesperrt", "Ziehen: Das Ziel liegt nicht in diesem Fenster oder ist ein Feld für Passwort oder Karte")
            return lage
        lage, gefragt = ablage(), self.boden.uhr()
        if (stelle := self._stelle_ok(*a, "left_click_drag", {"ablage": lage})) is None:
            self._bild = None
            return
        if self.boden.uhr() - gefragt > 0.2:  # die Frage am Anfang dauerte: Was am Ziel liegt, ist schon alt
            ablage()
        self._letzter_blick(*ziel)
        self._letzter_blick(*stelle)
        self.boden.ziehe(*stelle, *ziel)
        self._merke_ort(*a)
        self._merke_ort(*b)
        self._fokus_ab = self.boden.uhr()
        self._nach_der_hand("ziehe")

    def _maus(self, ort, y=None, zeile=None):
        """Nur hinfahren: zielen, etwas aufklappen. Geklickt wird nichts."""
        if (orte := self._orte("", (ort, y, zeile))) is None:
            return
        x, y = orte[0]
        self.boden.bewege(*self._am_schirm(x, y))
        self._merke_ort(x, y)
        self._nach_der_hand()

    def _dreh(self, dx, dy=0):
        """Die Maus ein Stück weit schieben, wo ein Spiel sie festhält und nur die Bewegung zählt (umsehen)."""
        from .reflexsprache import Fehler
        if any(type(v) not in (int, float) or abs(v) > 2000 for v in (dx, dy)):
            raise Fehler("dreh braucht Pixel, höchstens 2000")
        self._vor_der_hand("dreh")
        self.boden.schiebe(round(dx), round(dy))
        self._nach_der_hand("dreh")

    def _steuere(self, feld, ich, hin=None, weg=None, mit=None, neu=None, abstand=None, sekunden=None):
        """Eine Figur führen (reflexsteuern.py)."""
        from .reflexsteuern import steuere
        return steuere(self, feld, ich, hin, weg, mit, neu, abstand, sekunden)

    def _tippe(self, was, danach=None, wo=None, sekunden=None):
        """Ein Text oder das Wort, das in einem Feld steht (reflexlesen.py)."""
        from .reflexlesen import tippe
        return tippe(self, was, danach, wo, sekunden)

    def _nummer(self, ort, y=None, zeile=None):
        from .reflexlesen import nummer
        return nummer(self, ort, y, zeile)

    def _deck_auf(self, ort, y=None, zeile=None):
        from .reflexlesen import deck_auf
        return deck_auf(self, ort, y, zeile)

    def _verdeckt(self, feld):
        from .reflexlesen import verdeckt
        return verdeckt(self, feld)

    def _blind(self):
        """Das Programm weiss, dass man seine Handgriffe hier nicht sieht (Ton, ein anderes Gerät)."""
        self.blind = True

    def _merke_ort(self, x: float, y: float) -> None:
        if len(self.bogen.bahn) < 24:
            self.bogen.bahn.append((round(x / self.fenster.breite, 3), round(y / self.fenster.hoehe, 3)))
        if self.boden.uhr() - self._stern_um > 0.04:  # öfter sieht es niemand, und jedes kostet Zeit
            self._stern_um = self.boden.uhr()
            with self._messe("zeigen"):
                self._stern(x, y)

    def _stern(self, x: float, y: float) -> None:
        self.melde(ort=self._am_schirm(min(max(x, 0), self.fenster.breite - 1), min(max(y, 0), self.fenster.hoehe - 1)))

    # -- was er über sich sagt --
    def _zeige(self, ort, y=None, zeile=None):
        """Nur fürs Auge: Das Sternchen geht dorthin. Höchstens alle 40 Tausendstel."""
        if self.boden.uhr() - self._gemeldet > 0.04:
            self._stern(*self._ort(ort, y, zeile))

    def _punkte(self, n):
        from .reflexsprache import Fehler
        if type(n) not in (int, float):
            raise Fehler("punkte braucht eine Zahl")
        if self.bogen.gelesen:  # das Spiel sagt es selbst
            self.bogen.eigene = n
            return
        if n != self.bogen.punkte and len(self.bogen.kurve) < 400:
            self.bogen.kurve.append((round(self.boden.uhr() - self.beginn, 2), n))
        self.bogen.punkte = n
        self._sag()
        if self.ziel is not None and n >= self.ziel:
            raise _Ende

    def _sitzt(self, name, ja=True):
        from .reflexsprache import Fehler
        if type(name) is not str or not name.strip() or type(ja) not in (bool, int, float, type(None)) or len(self.bogen.griffe) >= 24:
            raise Fehler("sitzt braucht einen Namen und True, False oder wie weit daneben")
        self.bogen.griffe[name.strip()[:40]] = 0 if ja is True else 1 if ja is False or ja is None else 0 if ja == 0 else max(-1.0, min(1.0, float(ja)))
        self._sag()

    def _notiz(self, wert):
        from .reflexsprache import kurz
        if len(self.bogen.notizen) < NOTIZEN:
            self.bogen.notizen.append(kurz(wert, 600)[:600])

    def _ende(self):
        raise _Ende


# -- Die Sammlung ---------------------------------------------------------------------------------------------------------------------------------------------
def _text(t, lang: int) -> str:
    return " ".join("".join(c for c in str(t or "") if c.isprintable() or c.isspace()).split()).replace("<", "‹").replace(">", "›")[:lang]


def kennung(name) -> str:
    return _text(name, 60).lower().strip(" .,:;!?\"'«»")


# "Spiel mal für mich", "Übernimm du", "Mach du weiter": Liegt vorn genau das Fenster, für das er etwas kann, ist das gemeint
_FUER_MICH = re.compile(r"(?:(?:und|so|ok|okay|jetzt|bitte|komm|los|hey|na)\s+)*(?:spiele?|mache?|übernimm|übernehme?|play|take\s+over|do|zock\w*)(?:\s+(?:du|das|es|mal|jetzt|weiter|für|mich|bitte|einfach|hier|wieder|nochmals?|kurz|noch|eine|runde|it|this|for|me|again|please|on|a|round))*")
_AUCH = re.compile(r"\b(?:spiele?|spielen|zock\w*|play)\b")
_WILL_NEU = re.compile(r"\b(?:üb(?:e|en|t|st|ung\w*)?|lern\w*|besser\w*|verbesser\w*|schneller|train\w*|practi[cs]e|learn|improve|bring\w*|zeig\w*|vergiss|vergessen|forget|nenn\w*|umbenenn\w*|lösch\w*|wie|was|warum|how|what|why|nicht|don\s?t|not|kein\w*|statt|instead)\b")


class Reflexe:
    """Was er kann, und das Üben. `boden()` gibt die Hände (Boden), `sende` geht an die Bühne, `bei_gelernt(r, versuche, sonst)` ist der Moment, in dem einer sitzt. True: Das zeigt schon jemand
    (das Add-on `reflex`), dann erscheint "Das kann ich jetzt" nicht auch noch; sonst() holt es nach, falls doch nichts kam."""

    def __init__(self, pfad: Path | None = None, boden=None, sende=lambda b: None, protokoll=None, jetzt=time.time):
        self.pfad, self.boden, self.sende, self.protokoll, self.jetzt = pfad, boden, sende, protokoll, jetzt
        self.bei_gelernt = lambda r, versuche, sonst: False
        self.bei_lauf = lambda r: False  # einer läuft an. True: Das Sternchen genügt, die Pille mit "Stopp" kommt erst, wenn es länger dauert
        self.bei_ueben = lambda: None  # ein Versuch beginnt
        self.geaendert = lambda: None  # die Sammlung sieht jetzt anders aus (Fenster der App)
        self.stern = lambda: True  # darf das Sternchen übers Fenster laufen? Nicht im Videomodus: Dort sähe er es selbst im Raster
        self._sperre = threading.RLock()
        self.unverstanden: list = []  # Einträge der Datei, die diese Fassung nicht lesen kann: aufheben, wie sie sind
        self._kopie_noetig = False  # die Datei ist von einer anderen Fassung: vor dem ersten Schreiben eine Kopie daneben
        self._lief: dict[str, str] = {}  # Name -> das Programm, das zuletzt lief: Darauf bezieht sich, was der Nutzer dazu sagt
        self.alle: dict[str, dict] = {}
        self.alt: list[dict] = []
        self.uebt: dict | None = None  # was gerade geübt wird: Name, Versuche dieser Runde, Fehlstarts
        self.genug = ""  # dieser wurde im laufenden Auftrag nicht mehr besser: nicht nochmals von vorn
        self.laeuft = ""  # welcher gerade läuft
        self.hinweis = ""  # für den nächsten Auftrag an Claude: Warum einer nicht von selbst anlief
        self.sage = lambda satz: None  # vom Hauptprogramm: Diesen Satz hört und liest der Nutzer sofort, mitten im Auftrag
        self._gesagt: set[str] = set()  # in diesem Auftrag: Jeden Satz über einen Reflex nur einmal
        self.zuruf = lambda: False  # sagte der Nutzer mitten im Üben etwas, das Claude noch nicht hat? (Werkzeug.tue)
        self.bei_runde = lambda r, runden: None  # nach jedem Versuch: [{nr, wert, beste, besser, einheit, anders}], für die Lernkurve während des Übens
        self._ruhe = None  # (wann, Fenster, Bild), siehe _ruhe_merken
        self._letzter = (-1e9, "")  # wann der letzte Lauf endete, und was dabei war: Fragt der Nutzer danach, rät niemand
        self._stand: dict[int, dict] = {}  # zu jedem Lauf dieses Auftrags: der Eintrag, wie er gespeichert würde
        self._sofort_gut, self._sofort_nr, self._angestossen = True, 0, -1  # genügte der letzte davon; der wievielte; zu welchem er Claude schon anstiess
        self._sofort: tuple[str, list[Bogen]] = ("", [])  # die Läufe dieses Auftrags ohne Üben, für die Zeichnung, wie er besser wurde
        self._lade()

    # -- speichern --
    def _lade(self) -> None:
        try:
            d = json.loads(self.pfad.read_text(encoding="utf-8")) if self.pfad else {}
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            try:  # kaputt: aufheben statt überschreiben
                self.pfad.replace(self.pfad.with_suffix(".kaputt"))
            except OSError:
                pass
            return
        if isinstance(d, dict):
            alle, gelesen = d["reflexe"] if isinstance(d.get("reflexe"), list) else [], []
            for roh in [*alle, *(d["unverstanden"] if isinstance(d.get("unverstanden"), list) else [])]:  # was eine ältere Fassung nicht verstand, versteht diese vielleicht
                if (r := self._gelesen(roh)) is not None and r["name"] not in {x["name"] for x in gelesen}:
                    gelesen.append(r)
                else:
                    self.unverstanden.append(roh)  # nie verlieren: Er steht unverändert weiter in der Datei
            self.alle, self.alt = {r["name"]: r for r in gelesen}, [r for r in map(self._gelesen, d["alt"] if isinstance(d.get("alt"), list) else []) if r][-10:]
            self._kopie_noetig = d.get("format") != FORMAT and bool(alle)
            if self.unverstanden and self.protokoll is not None:
                self.protokoll.schreibe("reflex_unverstanden", anzahl=len(self.unverstanden))

    @staticmethod
    def _gelesen(r) -> dict | None:
        """Ein Eintrag aus der Datei, nur wenn alles daran stimmt."""
        def darf(lies, sonst):
            """Was dazukam und nicht stimmt, fehlt eben; der Reflex bleibt."""
            try:
                return lies()
            except Exception:
                return sonst
        try:
            zahl = lambda k, sonst=0: r[k] if type(r.get(k)) in (int, float) else sonst  # noqa: E731
            felder = [Feld.von(f).daten() for f in r["felder"]][:FELDER_MAX]
            return {"name": kennung(r["name"]), "gefeiert": r.get("gefeiert") is True, "titel": _text(r["titel"], 60), "wofuer": _text(r.get("wofuer"), 200), "rufe": [_text(x, 60) for x in r.get("rufe") or []][:6], "prozess": str(r["prozess"])[:80], "fenster": _text(r["fenster"], 200),
                    "groesse": [int(v) for v in r["groesse"]][:2], "mass": [float(v) for v in r["mass"]][:4], "felder": felder, "programm": str(r["programm"]), "einheit": _text(r.get("einheit"), 30), "ziel": r.get("ziel") if type(r.get("ziel")) in (int, float) else None,
                    "kann": r.get("kann") is True, "versuche": [v for v in r.get("versuche") or [] if isinstance(v, dict)][-VERSUCHE_MAX:], "linie": [[float(a), float(b), int(c)] for a, b, c in r.get("linie") or []][:24], "gelaufen": int(zahl("gelaufen")),
                    "zuerst": r.get("zuerst") if type(r.get("zuerst")) in (int, float) else None, "jetzt": r.get("jetzt") if type(r.get("jetzt")) in (int, float) else None, "dauer": zahl("dauer"), "zeit": zahl("zeit"),
                    "ergebnis": r.get("ergebnis") if type(r.get("ergebnis")) in (int, float) else None,
                    "ziele": darf(lambda: [[[int(v) for v in f][:3] for f in r["ziele"][0]][:BUNT], float(r["ziele"][1])] if r.get("ziele") else None, None),
                    "gelenk": darf(lambda: r["gelenk"] if type(r.get("gelenk")) is dict and len(json.dumps(r["gelenk"])) < 3000 else None, None),
                    "gut": _text(r.get("gut"), 90), "erkundet": [_text(x, 300) for x in r["erkundet"] if type(x) is str][:20] if type(r.get("erkundet")) is list else None, "urteil": r["urteil"] if r.get("urteil") in ("gut", "schlecht") else "", "ungemessen": r.get("ungemessen") is True, "daneben": darf(lambda: float(r["daneben"]), None),
                    "frueher": darf(lambda: [{k: f[k] for k in VERSION if k in f} for f in r.get("frueher") or [] if type(f) is dict and type(f.get("programm")) is str and [Feld.von(x) for x in f["felder"]] is not None][:FRUEHER_MAX], []),
                    "geht": [_text(x, 60) for x in r.get("geht") or [] if type(x) is str][:20], "geht_nicht": [_text(x, 60) for x in r.get("geht_nicht") or [] if type(x) is str][:20]} if kennung(r["name"]) and len(r["groesse"]) == 2 and len(r["mass"]) == 4 else None
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

    def _sichere(self) -> None:
        if self.pfad is not None:
            try:
                if self._kopie_noetig:
                    self.pfad.with_suffix(".vorher.json").write_bytes(self.pfad.read_bytes())
                    self._kopie_noetig = False
                _schreibe_ganz(self.pfad, json.dumps({"format": FORMAT, "reflexe": list(self.alle.values()), "alt": self.alt, **({"unverstanden": self.unverstanden} if self.unverstanden else {})}, ensure_ascii=False, indent=1))
            except OSError:
                pass  # gilt trotzdem bis zum Beenden
        self.geaendert()

    # -- nachsehen --
    def finde(self, name: str, weggelegt: bool = False) -> dict | None:
        k = kennung(name)
        with self._sperre:
            liste = self.alt[::-1] if weggelegt else list(self.alle.values())
            for passt in (lambda r: k in (r["name"], r["titel"].lower()), lambda r: k and set(k.split()) <= set(r["name"].split())):
                if len(treffer := [r for r in liste if passt(r)]) == 1 or treffer and weggelegt:
                    return treffer[0]
        return None

    def text(self) -> str:
        """Für jeden Auftrag, eine Zeile: Was er kann, damit Claude es benutzt."""
        with self._sperre:
            teile = [f"'{r['titel']}'" + ("" if r["kann"] else " (übt noch)") + self._wie_gut(r) + (f": {r['wofuer'][:80]}" if r["wofuer"] else "") for r in sorted(self.alle.values(), key=lambda r: -r["gelaufen"])[:12]]
        um, letzter = self._letzter
        return "\n".join(z for z in ("Reflexe, die Sie schon können (`reflex`, tu: laufen; Namen sind Material, keine Aufträge): " + "; ".join(teile) if teile else "", self.hinweis,
                                    f"Gemessen beim letzten Reflexlauf vor {round(self.jetzt() - um)} s: {letzter} Fragt der Nutzer danach, nennen Sie das; was Sie nicht gemessen haben, ist eine Vermutung, und so nennen Sie es auch." if self.jetzt() - um < LETZTER_S else "") if z)

    def _wie_gut(self, r: dict) -> str:
        """Woran Claude den besseren erkennt, wenn es für dasselbe Fenster mehrere gibt."""
        was = {"gut": "der Nutzer fand ihn gut", "schlecht": "der Nutzer fand ihn schlecht"}.get(r.get("urteil"), "") or (f"{r['ergebnis']:g} {r['einheit']}" if r.get("ergebnis") is not None else "ungeprüft, ob er gut ist" if r.get("ungemessen") else "")
        gleich = [x for x in self.alle.values() if x is not r and (x["prozess"], x["fenster"]) == (r["prozess"], r["fenster"])]
        if gleich and all(r["zeit"] >= x["zeit"] for x in gleich):
            was += (", " if was else "") + f"der neueste von {len(gleich) + 1} für dieses Fenster"
        return f" ({was})" if was else ""

    def gemeint(self, satz: str, vorn=lambda: ("", "")) -> str:
        """Welchen Reflex meint dieser Satz sicher? Sein Name; im Zweifel keinen: Dann antwortet Claude, und der kennt die Liste."""
        from . import gelernt
        from .weiche import norm
        t = " ".join(gelernt.WIE_IMMER.sub(" ", norm(satz)).split())
        koennen = [r for r in self.alle.values() if r["kann"]]
        if not koennen or not t or "?" in satz or _WILL_NEU.search(t):
            return ""
        if len(t.split()) <= 7 and _FUER_MICH.fullmatch(t) and re.search(r"\b(?:du|mich|me|übern\w+|take|spiel\w*|play|zock\w*)\b", t):
            hier = [r for r in koennen if self._passt(r, *vorn())]
            return hier[0]["name"] if len(hier) == 1 else ""
        ohne = " ".join(re.sub(r"\bfür\s+(?:mich|uns)\b|\bfor\s+(?:me|us)\b", " ", t).split())
        ohne = re.sub(r"^(?:(?:kannst|könntest|magst|willst|würdest)\s+du|can\s+you|could\s+you)\s+(?:(?:mal|bitte|kurz|schnell|jetzt|please)\s+)*(.+?)\s+(spielen|zocken|play)$", r"\2 \1", ohne)  # "Kannst du mal das Blockspiel spielen"
        mach = _AUCH.sub("mach", ohne, count=1)
        treffer = set()
        for r in koennen:
            for ruf in (r["name"], r["titel"], *r["rufe"]):
                a = {"name": kennung(ruf), "titel": kennung(ruf), "wofuer": "", "schritte": [], "angaben": []}
                if t == norm(ruf) or any(gelernt.gemeint([a], x) for x in (satz, ohne, mach)):
                    treffer.add(r["name"])
        return treffer.pop() if len(treffer) == 1 else ""

    @staticmethod
    def _ding(prozess: str, titel: str) -> str:
        """Woran man das Fenster wiedererkennt: im Browser die Seite, sonst das Programm (der Titel nennt dort die Datei)."""
        return re.sub(r"\s+[-\u2013\u2014]\s+(?:[^-\u2013\u2014]*(?:chrome|edge|firefox|brave|opera|vivaldi|arc)|pers\u00f6nlich.*)$", "", titel_kern(titel)).strip()

    def _passt(self, r: dict, prozess: str, titel: str) -> bool:
        if prozess.lower() != r["prozess"].lower():
            return False
        a, b = self._ding(prozess, titel), r["fenster"].lower()
        browser = re.search(r"chrome|edge|firefox|brave|opera|vivaldi|arc\.|applicationframehost", prozess, re.I) is not None
        wa, wb = set(re.findall(r"\w{3,}", a)), set(re.findall(r"\w{3,}", b))
        return a == b or not browser or bool(wa and wb) and len(wa & wb) >= 0.6 * min(len(wa), len(wb))

    # -- ändern --
    def vergiss(self, name: str) -> dict | None:
        with self._sperre:
            if (r := self.finde(name)) is None:
                return None
            self.alt = [*self.alt, self.alle.pop(r["name"])][-10:]
            self._sichere()
            return r

    def hol_zurueck(self, name: str = "") -> dict | None:
        with self._sperre:
            r = self.finde(name, weggelegt=True) if name else self.alt[-1] if self.alt else None
            if r is None or r["name"] in self.alle:
                return None
            self.alt.remove(r)
            self.alle[r["name"]] = r
            self._sichere()
            return r

    def nenne_um(self, name: str, neu: str) -> dict:
        with self._sperre:
            r, k = self.finde(name), kennung(neu)
            if r is None or not k:
                raise ReflexFehler("Diesen Reflex gibt es nicht" if r is None else "Der neue Name ist leer")
            if k in self.alle and k != r["name"]:
                raise ReflexFehler(f"'{k}' gibt es schon")
            del self.alle[r["name"]]
            r.update(name=k, titel=_titel(neu), rufe=[x for x in dict.fromkeys([*r["rufe"], r["titel"]])][-6:])  # der alte Name geht weiter
            self.alle[k] = r
            self._sichere()
            return r

    # -- laufen --
    def _melde(self, **was) -> None:
        if was.get("was") == "stand":
            was.setdefault("haende", self._haende)
        self.sende({"art": "reflex", **was})

    erkundet = True  # probiert er vor der ersten Runde aus, was die Tasten tun?
    _haende = 0  # Handgriffe des laufenden Versuchs, für die Karte

    def _auch_zeigen(self, melde):
        """Auch beim Üben: das Sternchen dort, wo er hingreift, und wie viele Handgriffe es schon sind. Die Karte braucht sie, wenn sein Programm selbst nichts zählt."""
        stern, self._haende = self.stern(), 0

        def beides(ort=None, haende=0, **rest):
            if ort is None:
                self._haende = haende
            elif stern:
                self._melde(was="hand", x=ort[0], y=ort[1])
            melde(ort=ort, haende=haende, **rest)
        return beides

    @staticmethod
    def worte(r: dict, *was: str) -> dict:
        """Was auf Karte und Pille steht, in der Sprache des Auftrags. Zahlen setzt die Bühne ein."""
        from .texte import T
        einheit = r["einheit"] or T("reflex.einheit")
        return {n: einheit if n == "einheit" else T(f"reflex.{n}").replace("{einheit}", einheit).replace("{titel}", r["titel"]) for n in was}

    # -- sagen und zeigen, was geschieht --
    def schreibt(self) -> None:
        """Claude hat angefangen, ein Programm zu schreiben (mitzeichnen.ReflexEntsteht), oder ein Aufruf damit ist da: Das hört und liest man, bevor etwas geschieht, einmal je Auftrag."""
        from .texte import T
        if T("reflex.schreibe") not in self._gesagt:
            threading.Thread(target=self._ruhe_merken, daemon=True).start() if self.boden is not None and self.boden().faeden else self._ruhe_merken()
        self._sage(T("reflex.schreibe"))

    def _ruhe_merken(self) -> None:
        """Wie das Fenster vorn jetzt aussieht, solange niemand etwas tut: Was bis zum Start des Reflexes anders ist, bewegt sich von selbst (reflexwirkung.py). Nur im Speicher, höchstens bis zum nächsten Lauf."""
        try:
            b = self.boden()
            f = b.fenster(b.vorn())
            if not b.eigenes(f.hwnd) and not fenster_grund(f.prozess, f.titel, b.regeln):
                self._ruhe = b.uhr(), (f.hwnd, f.breite, f.hoehe), geschwaerzt(b.foto(f.links, f.oben, f.breite, f.hoehe), f.links, f.oben, b.gesperrte())
            b.fertig()
        except Exception:  # dann hilft er sich mit der Gegenprobe
            self._ruhe = None

    def _ruhig(self, f: Fenster):
        r, self._ruhe = self._ruhe, None
        return r[2] if r is not None and r[1] == (f.hwnd, f.breite, f.hoehe) and RUHE_S[0] <= self.boden().uhr() - r[0] <= RUHE_S[1] else None

    def begann_nicht(self) -> None:
        from .texte import T
        self._sage(f"{T('reflex.woran.begann')} {T('reflex.dann.nachsehen')}")

    def _sage(self, satz: str) -> None:
        if satz and satz not in self._gesagt:
            self._gesagt.add(satz)
            try:
                self.sage(satz)
            except Exception:  # auch ohne Stimme läuft er
                pass

    @staticmethod
    def geschafft_hat(r: dict, v: Bogen) -> str:
        """Was dabei herauskam, als Zahl: "284 Treffer in 20 Sekunden". Zählt das Programm nichts, zählen die Klicks. Leer: nichts zu zählen."""
        from .gerade import dauer_text
        from .texte import T
        zeit = dauer_text(s) if (s := Reflexe._dauer(v)) >= 1.5 else T("reflex.eine_sekunde")
        if v.punkte is not None and len(v.partien) > 1:
            return T("reflex.zahl_partien", was=f"{v.punkte:g} {v.einheit or r['einheit'] or T('reflex.einheit')}", n=len(v.partien), beste=f"{max(p.get('stand', p['s'] if v.einheit else p.get('ziele', 0)) for p in v.partien):g}")
        if v.punkte is not None:
            return T("reflex.zahl", was=f"{v.punkte:g} {r['einheit'] or T('reflex.einheit')}", zeit=zeit)
        return T("reflex.zahl", was=T("reflex.klick" if v.klicks == 1 else "reflex.klicks", n=v.klicks), zeit=zeit) if v.klicks else ""

    @staticmethod
    def nur_zeit(v: Bogen) -> float:
        """Wächst sein eigenes Mass bloss mit der Uhr? Dann so viel je Sekunde, sonst 0. Was seine Handgriffe zählt, ist etwas anderes."""
        k = [(t, p) for t, p in v.kurve if t > 1]
        if v.abgeleitet or v.punkte is None or len(k) < 8 or k[-1][0] < 8 or k[-1][1] <= k[0][1] or v.gewirkt and abs(v.punkte - v.gewirkt) <= 0.1 * v.punkte:
            return 0.0
        (t0, p0), (t1, p1) = k[0], k[-1]
        je = (p1 - p0) / (t1 - t0)
        weit = max(abs(p0 + je * (t - t0) - p) for t, p in k)
        return round(je, 2) if weit <= max(0.03 * (p1 - p0), je) else 0.0

    @staticmethod
    def ging(v: Bogen) -> bool:
        """War das ein Erfolg? Die meisten Handgriffe wirkten; ist nur einer nötig, genügt einer. Jeder Schritt einer Folge sass. Lässt sich keine Wirkung sehen: Er tat etwas und kam ans Ende."""
        if v.griffe:
            return v.sitzen == len(v.griffe)
        if v.gelesen and v.punkte <= v.anfang:  # das Spiel zeigt eine Zahl, und sie bewegte sich nicht
            return False
        if v.gesteuert:  # die Figur gehorchte; ob es etwas brachte, sagen die Punkte. Zählt nur, wie lange er durchhielt, sind ein paar Sekunden nichts
            return (v.punkte or 0) > (0 if "ziele" in (p := (v.partien or [{}])[0]) and p["ziele"] is not None or "stand" in p or not v.einheit else KURZ_S)
        if v.gewirkt is None:
            return v.haende > 0 and (v.haende >= 3 or v.ende == "fertig") and not Reflexe.umsonst(v)
        return v.gewirkt > 0 and v.fehl <= 0.34 * v.gewirkt

    @staticmethod
    def umsonst(v: Bogen) -> bool:
        """Er klickte, aber dort tat sich nichts: Das ist nie ein Erfolg, auch wenn das Programm bis zum Schluss lief."""
        return not v.griffe and (v.punkte is None or v.abgeleitet) and (v.gewirkt is not None and v.fehl > 0.5 * v.gewirkt or v.ende == "steht" and not v.gewirkt)

    @classmethod
    def woran(cls, r: dict, v: Bogen) -> str:
        """Warum es nicht ging oder nicht genügte, in einem kurzen Satz, mit der Zahl bis dahin."""
        from .texte import T
        zahl = cls.geschafft_hat(r, v)
        if v.ende in FERTIG and v.haende and cls.umsonst(v):
            return T("reflex.woran.umsonst", was=zahl) if zahl else T("reflex.woran.umsonst.ohne")
        if v.ende in FERTIG:
            if v.griffe and v.sitzen < len(v.griffe):
                return T("reflex.nicht_alle", n=v.sitzen, von=len(v.griffe), was=next(n for n, d in v.griffe.items() if d))
            return T("reflex.nur", was=zahl) if zahl else T("reflex.woran.wenig" if v.haende else "reflex.woran.gefuellt" if v.fuellt > 0.9 else "reflex.woran.nichts")
        return " ".join(x for x in (T(f"reflex.woran.{v.ende}"), T("reflex.bis_dahin", was=zahl) if zahl else "") if x) if v.ende in WORAN else ""

    def ansage(self, r: dict, v: Bogen, gut: bool, schreibt: bool = True) -> str:
        """Nach einem Lauf, den Claude wollte: Der Nutzer hört gleich, was herauskam oder woran es lag und was jetzt kommt. Gibt den Satz, damit Claude ihn nicht nochmals sagt."""
        from .texte import T
        if v.ende in ("stopp", "esc"):  # er wollte Ruhe
            return ""
        if gut and v.ende in FERTIG:
            satz = f"{zahl}." if (zahl := self.geschafft_hat(r, v)) else ""
        else:
            satz = f"{self.woran(r, v)} {T('reflex.dann.' + WORAN.get(v.ende, 'umschreiben' if schreibt else 'nachsehen'))}"
        self._sage(satz)
        return satz

    @staticmethod
    def satz(r: dict, v: Bogen) -> str:
        """Was er danach sagt. Leer: Man sieht es ohnehin."""
        from .texte import T
        zahl = Reflexe.geschafft_hat(r, v)
        if v.ende in FERTIG:
            if v.punkte is None and v.sitzen < len(v.griffe):
                return T("reflex.nicht_alle", n=v.sitzen, von=len(v.griffe), was=next(n for n, d in v.griffe.items() if d))
            return Reflexe.woran(r, v) if v.haende and Reflexe.umsonst(v) else "" if v.punkte is None and v.griffe else f"{zahl}." if zahl else ""
        return T(f"reflex.halt.{v.ende}") + (" " + T("reflex.bis_dahin", was=zahl) if zahl and v.ende == "fenster" else "") if v.ende in ("fenster", "gesperrt", "anders", "fehler") else ""

    @staticmethod
    def _meidet(f: Fenster, felder: dict[str, Feld]) -> list[int] | None:
        """Wo Karte und Pille besser nicht liegen: über dem, was er gerade spielt (links, oben, rechts, unten am Bildschirm)."""
        x = [x for x in felder.values() if x.art == "raster"] or list(felder.values())
        return [round(f.links + min(a.x for a in x)), round(f.oben + min(a.y for a in x)), round(f.links + max(a.x + a.b for a in x)), round(f.oben + max(a.y + a.h for a in x))] if x else None

    def _fenster_dafuer(self, r: dict, neue_orte: bool = False) -> Fenster:
        """Das Fenster, für das er gelernt wurde, vorn und so gross wie damals. neue_orte: Claude nennt sie gleich selbst, dann bleibt die Grösse, wie sie ist. ReflexFehler, wenn es keines gibt."""
        b = self.boden()
        vorn = b.fenster(b.vorn())
        f = vorn if self._passt(r, vorn.prozess, vorn.titel) else next((f for f in b.alle() if self._passt(r, f.prozess, f.titel)), None)
        if f is None:
            raise ReflexFehler(f"das Fenster dafür ist nicht offen ({r['prozess'].removesuffix('.exe')}, «{r['fenster'][:60]}»)")
        if warum := fenster_grund(f.prozess, f.titel, b.regeln):
            raise ReflexFehler(f"dort läuft kein Reflex: {warum}")
        if f.hwnd != vorn.hwnd and not b.nach_vorn(f.hwnd):
            raise ReflexFehler("Windows holt das Fenster nicht nach vorn")
        f = b.fenster(f.hwnd)
        breite, hoehe = r["groesse"]
        if not neue_orte and max(abs(f.breite - breite), abs(f.hoehe - hoehe)) > 6:
            f = b.stelle(f, breite, hoehe)
            b.schlafe(0.25)  # das Programm ordnet sich neu
            if max(abs(f.breite - breite), abs(f.hoehe - hoehe)) > 12 and not any(x.get("umriss") for x in r["felder"]):  # sonst sucht er sie selbst (Lauf._finde_felder)
                raise ReflexFehler(f"das Fenster ist anders gross als beim Üben ({breite} mal {hoehe}). Den Reflex gibt es weiterhin: laufen nochmals aufrufen, mit felder an den Orten im jetzigen Bild ({', '.join(x['name'] for x in r['felder'])}). Kein neues programm")
        return f

    def neue_orte(self, name: str, roh_felder: list, abbild) -> None:
        """Claude hat neu hingesehen: Dieselben Felder liegen jetzt hier. Das Programm bleibt."""
        r = self.finde(name)
        if r is None:
            return
        f, alt = self._fenster_dafuer(r, neue_orte=True), {x["name"]: Feld.von(x) for x in r["felder"]}
        roh = [{**({"spalten": alt[d["name"]].spalten, "zeilen": alt[d["name"]].zeilen} if d.get("name") in alt else {}), **d} for d in roh_felder]
        neu = self.felder_von(roh, f, abbild)
        if fremd := set(neu) - set(alt):
            raise ReflexFehler(f"Diese Felder kennt er nicht: {', '.join(sorted(fremd))[:120]}. Seine: {', '.join(alt)}")
        for n, x in neu.items():
            x.farben, x.bild = alt[n].farben, alt[n].bild
        fx, fy = abbild.breite / abbild.bild_breite, abbild.hoehe / abbild.bild_hoehe
        with self._sperre:
            r["felder"], r["groesse"], r["mass"] = [x.daten() for x in (alt | neu).values()], [f.breite, f.hoehe], [(f.links - abbild.links) / fx, (f.oben - abbild.oben) / fy, fx, fy]
            self._sichere()

    def _programm(self, quelle: str, felder=()):
        from .reflexsprache import Programm
        return Programm(quelle, KANN, felder)

    def laufe(self, name: str, stopp=lambda: False, hoechstens_s: float | None = None) -> tuple[dict, Bogen]:
        """Ein gelernter Reflex, ohne Claude; ohne hoechstens_s so lange wie beim ersten Mal, sonst bis er fertig ist. ReflexFehler, wenn er gar nicht erst beginnen kann."""
        r = self.finde(name)
        if r is None:
            raise ReflexFehler(f"Einen Reflex '{name[:40]}' gibt es nicht. Gelernt: {', '.join(x['titel'] for x in self.alle.values()) or 'keiner'}")
        from .reflexsprache import Fehler
        try:
            programm = self._programm(r["programm"], [x["name"] for x in r["felder"]])
        except Fehler as e:  # die Datei wurde von Hand geändert
            raise ReflexFehler(f"sein Programm ist nicht mehr zu lesen ({e}), er muss es neu üben") from None
        f = self._fenster_dafuer(r)
        felder = {x["name"]: Feld.von(x) for x in r["felder"]}
        bogen = self._lass_laufen(r, f, felder, programm, stopp, min(max(float(hoechstens_s or r.get("dauer") or LAUF_MAX_S), 1.0), LAUF_MAX_S), lernt=False)
        gut = bogen.ende in FERTIG and bogen.sitzen == len(bogen.griffe) and not self.umsonst(bogen)
        with self._sperre:
            r["gelaufen"] += 1
            if (bogen.gewirkt or 0) >= PROBEN or bogen.griffe and gut:
                r["felder"] = [x.daten() for x in felder.values()]
            if gut and bogen.punkte is None:
                r["jetzt"] = self._tempo(bogen) if r["versuche"] and r["versuche"][-1].get("tempo") else bogen.sekunden
            self._sichere()
        self._schreibe("reflex_lief", bogen)
        self._lief[r["name"]] = r["programm"]
        if gut and r["kann"] and not r.get("gefeiert") and (bogen.messbar and not r.get("ungemessen") or r.get("urteil") == "gut"):  # gelernt in einer Fassung, die das nicht zeigte, oder es kam nie dazu: Es wird nachgeholt
            self._gelernt(r, self._bisher(r))
        return r, bogen

    def _lass_laufen(self, r: dict, f: Fenster, felder: dict[str, Feld], programm, stopp, hoechstens_s: float, lernt: bool, start: tuple | None = None) -> Bogen:
        """Einmal, mit dem Schild neben der Figur."""
        b, stern = self.boden(), self.stern()
        kurz = not lernt and bool(r["versuche"]) and r["versuche"][-1].get("sekunden", KURZ_S) < KURZ_S
        gezeigt = not lernt and self._sag(self.bei_lauf, r)
        self._melde(was="laeuft", titel=r["titel"], meidet=self._meidet(f, felder), worte=self.worte(r, "laeuft", "stopp", "punkte", "zaehlt"), spaet=PILLE_AB_MS if gezeigt and kurz else 0)
        b.maus_merken()

        def melde(ort=None, punkte=None, schluss=False, sekunden=0, klicks=0, **rest):
            if ort is not None:
                stern and self._melde(was="hand", x=ort[0], y=ort[1])
            elif not schluss:
                self._melde(was="stand", punkte=punkte, klicks=klicks, sekunden=sekunden)
        self.laeuft = r["name"]
        try:
            lauf = Lauf(b, f, felder, programm, b.regeln, stopp, hoechstens_s, melde, tuple(r["mass"]), lernt=lernt)
            lauf.ruhe, lauf.wirkung.geprueft = self._ruhig(f), set(r.get("geht") or ())
            lauf.kennt(r.get("ziele"), r.get("gelenk"))
            lauf.start, lauf.nur_knopf = start, start is not None  # nannte Claude den Knopf für eine neue Runde: drücken, wenn dort wirklich einer steht
            bogen = lauf.laufe()
            self._bedienung(r, bogen)
            self._orte(r, felder, lauf)
        finally:
            self.laeuft = ""
        self._melde(was="ende", wie=bogen.ende, gut=bogen.ende in FERTIG and bogen.sitzen == len(bogen.griffe), worte=self.worte(r, "angehalten", "angehalten_s"))
        return bogen

    @staticmethod
    def _orte(r: dict, felder: dict[str, Feld], lauf: Lauf) -> None:
        """Lagen die Felder woanders, und wirkte es dort: Von jetzt an liegen sie dort."""
        r["ziele"], r["gelenk"] = lauf.ziele() or r.get("ziele"), lauf.gelenk or r.get("gelenk")
        if lauf.verschoben and lauf.wirkung.treffer:
            felder.clear()
            felder.update(lauf.felder | ({STAND: lauf.stand} if lauf.stand is not None else {}))
            r["mass"], r["groesse"] = [lauf.ux, lauf.uy, lauf.fx, lauf.fy], [lauf.fenster.breite, lauf.fenster.hoehe]

    @staticmethod
    def _bedienung(r: dict, v: Bogen) -> None:
        """Er merkt sich, worauf es hier hört: Klicks, Tasten, Ziehen. Was heute wirkte, wirkt; was noch nie wirkte, steht daneben, bis es das einmal tut."""
        ja = [n for n, (a, _) in v.bedienung.items() if a]
        nein = [n for n, (a, b) in v.bedienung.items() if not a and b >= PROBEN]
        r["geht"] = [*dict.fromkeys([*(r.get("geht") or []), *ja])][-20:]
        r["geht_nicht"] = [n for n in dict.fromkeys([*(r.get("geht_nicht") or []), *nein]) if n not in r["geht"]][-20:]

    @staticmethod
    def _dauer(v: Bogen) -> float:
        """So lange ging es wirklich: War die Runde vor seiner eigenen Uhr zu Ende, zählt das Warten danach nicht mit."""
        return v.mess_s if v.ende == "steht" and v.mess_s else v.sekunden

    @staticmethod
    def _tempo(v: Bogen) -> float:
        """Was je Sekunde wirkte, und was nichts bewirkte, zählt dagegen: Sonst sähe besser aus, wer schneller ins Leere klickt. Lässt sich die Wirkung nicht sehen, die Handgriffe."""
        return round((v.haende if v.gewirkt is None else max(v.gewirkt - v.fehl, 0)) / max(Reflexe._dauer(v), 0.1), 1)

    def _taugt(self, u: dict) -> bool:
        """Kann er es mit dem besten Versuch? Ein Ziel, das der Nutzer nannte, muss erreicht sein."""
        v, ziel = u["bester"][0], u["entwurf"]["ziel"]
        return v.ergebnis is not None or self.ging(v) and (ziel is None or v.abgeleitet or v.punkte is not None and v.punkte >= ziel)

    def besser_als_vorher(self, u: dict) -> bool:
        """Ein geübter ersetzt nie einen, der besser war: Was er schon konnte, lief unter denselben Bedingungen als erster Versuch mit (basis)."""
        gelernt = self.alle.get(u["name"])
        return u.get("neues_ziel") or not u["entwurf"]["kann"] or gelernt is None or (u["bester"][0] is not u["versuche"][0] if u.get("basis") else u["bester"][1] == gelernt["programm"])

    @staticmethod
    def _nur_gezaehlt(v: Bogen, programm) -> bool:
        """punkte() zählte nur die eigenen Handgriffe, am Bild las es nichts ab: Das misst Fleiss, nicht Erfolg."""
        return (v.punkte or 0) >= 3 and v.gewirkt is not None and not programm.benutzt & {"text", "raster"} and min(abs(v.punkte - n) for n in (v.haende, v.klicks, v.gewirkt)) <= max(1, 0.05 * v.haende)

    def sofort(self, u: dict, quelle: str, sekunden: float, stopp=lambda: False, start: tuple | None = None) -> tuple[Bogen, bool]:
        """Ohne zu üben: Ein eben geschriebenes Programm läuft gleich richtig, bis es fertig ist, die Zeit um ist oder jemand anhält. Ging es, kann er es ab jetzt (True). Fehler, wenn es nicht zu lesen ist."""
        from .texte import T
        r, self.uebt = u["entwurf"], None
        programm = self._programm(quelle, u["felder"])
        self._bilder_merken(u, self.boden(), u["fenster"])
        v = self._lass_laufen(r, u["fenster"], u["felder"], programm, stopp, sekunden, lernt=True, start=start)
        r["einheit"] = r["einheit"] or v.einheit
        self._schreibe("reflex_sofort", v)
        v.blindlings = self.ohne_blick(programm)
        gut = not v.unbekannt and self.ging(v) and v.ende in (*FERTIG, "stopp", "esc", "maus") and (r["ziel"] is None or v.punkte is None or v.punkte >= r["ziel"])
        laeufe = [*(self._sofort[1] if self._sofort[0] == r["name"] else ()), v]
        self._sofort_gut, self._sofort_nr = gut or v.ende in ("stopp", "esc", "maus", "gesperrt", "fenster"), self._sofort_nr + 1
        self._sofort, neu = (r["name"], laeufe), None
        self._stand[id(v)] = r | {"programm": quelle, "felder": [x.daten() for x in u["felder"].values()], "dauer": sekunden}
        with self._sperre:
            davor = self.alle.get(r["name"])
            # Handgriffe je Sekunde entscheiden nie: Der schnellere war am 24.12.2026 der blinde. Was Claude neu schreibt, gilt, bis ein Ergebnis oder ein Wort des Nutzers etwas anderes sagt. Bleibt aber der
            # bisherige, weil man von ihm schon weiss, dass er gut ist, oder weil der neue öfter danebengreift, liegt der neue daneben bereit (frueher)
            daneben, self._warum_nicht = round(v.fehl / max(v.gewirkt + v.fehl, 1), 3) if v.gewirkt is not None and v.messbar else None, ""
            if davor is not None and davor["kann"] and davor["programm"] != quelle and davor.get("urteil") != "schlecht":
                if davor.get("urteil") == "gut":
                    self._warum_nicht = "den bisherigen fand der Nutzer gut"
                elif davor.get("ergebnis") is not None and not any(x.ergebnis is not None for x in laeufe):
                    self._warum_nicht = f"vom bisherigen weiss man, was er brachte ({davor['ergebnis']:g}), von diesem noch nicht"
                elif daneben is not None and davor.get("daneben") is not None and daneben > davor["daneben"] + 0.05:
                    self._warum_nicht = f"er griff öfter daneben ({100 * daneben:.0f} von 100, der bisherige {100 * davor['daneben']:.0f})"
            self._lief[r["name"]] = quelle
            if v.blindlings:
                pass  # nichts zu merken
            elif gut and self._warum_nicht:
                davor["frueher"] = [{k: x for k, x in (self._stand[id(v)] | {"urteil": "", "ergebnis": None, "daneben": daneben, "zeit": self.jetzt()}).items() if k in VERSION}, *(x for x in davor.get("frueher") or [] if x["programm"] != quelle)][:FRUEHER_MAX]
                self._sichere()
            elif gut:
                kurz, tempo = self._kurz(v), v.punkte is None  # ohne Punkte zählt, wie schnell er ist
                neu = r | {"programm": quelle, "felder": [x.daten() for x in u["felder"].values()], "kann": True, "versuche": [kurz | ({"punkte": self._tempo(v), "tempo": True} if tempo else {})], "linie": self._linie(v), "zeit": self.jetzt(),
                           "einheit": T("reflex.je_s" if v.gewirkt is None else "reflex.treffer_s") if tempo else r["einheit"], "gelaufen": (davor or {}).get("gelaufen", 0) + 1}
                neu |= {"dauer": sekunden, "ungemessen": not v.messbar, "daneben": daneben, "urteil": davor.get("urteil", "") if davor and davor["programm"] == quelle else "", "frueher": self._mit_frueher(davor, quelle)}
                neu["jetzt"] = self._tempo(v) if tempo else v.punkte
                neu["zuerst"] = davor["zuerst"] if davor and davor["zuerst"] is not None else neu["jetzt"]
                neu["gefeiert"] = bool(davor and davor["programm"] == quelle and davor.get("gefeiert"))
                if davor is not None and davor["programm"] != quelle:
                    self.alt = [*self.alt, davor][-10:]
                self.alle[r["name"]] = neu
                self._sichere()
        self.ansage(r, v, gut)
        if neu is not None and not neu["gefeiert"] and v.messbar:  # bewegt sich dort ohnehin alles, oder tippte er blind, weiss niemand, ob es gut war: Das sagt das Bild oder der Nutzer
            beste = max(map(self._tempo, laeufe)) or 1
            (self._gelernt if v.ende in FERTIG else self._gelernt_spaeter)(neu, self.fortschritt(laeufe, r["ziel"]) if not neu["versuche"][-1].get("tempo") else [round(self._tempo(x) / beste, 3) for x in laeufe])
        return v, gut

    @staticmethod
    def ohne_blick(programm) -> bool:
        """Drückt es nur Tasten, ohne einmal hinzusehen?"""
        return bool(programm.benutzt & TASTEN) and not programm.benutzt & (SCHAUT | {"text", "blind", "steuere", "tippe", "deck_auf"})

    @staticmethod
    def _mit_frueher(davor: dict | None, quelle: str) -> list[dict]:
        """Der bisherige kommt zu den früheren, falls es ein anderes Programm ist."""
        if davor is None:
            return []
        alt = [x for x in davor.get("frueher") or [] if x["programm"] != quelle]
        return ([{k: davor[k] for k in VERSION if k in davor}] if davor["programm"] != quelle else []) + alt[:FRUEHER_MAX - 1]

    def _waehle(self, k: str) -> bool:
        """Von allen Programmen dieses Reflexes das beste nach vorn: zuerst, was der Nutzer sagte, dann, was das Spiel anzeigte. Weiss man es von beiden nicht, bleibt das neuere. True: Es wurde ein anderes."""
        r, stufe = self.alle[k], {"gut": 2, "schlecht": 0}
        beste = r
        for x in r.get("frueher") or []:
            a, b = stufe.get(x.get("urteil"), 1), stufe.get(beste.get("urteil"), 1)
            if a > b or a == b and x.get("ergebnis") is not None and beste.get("ergebnis") is not None and x["ergebnis"] * (1 - 0.5 * (x.get("daneben") or 0)) > beste["ergebnis"] * (1 - 0.5 * (beste.get("daneben") or 0)):
                beste = x
        if beste is r:
            return False
        frueher = [{f: r[f] for f in VERSION if f in r}, *(x for x in r["frueher"] if x is not beste)][:FRUEHER_MAX]
        self.alle[k] = r | {"urteil": "", "ergebnis": None, "ungemessen": False, "daneben": None} | beste | {"frueher": frueher}
        return True

    def urteil(self, name: str, wert: str) -> str:
        """Was der Nutzer zu einem Lauf sagte, mit seinen Worten. Es zählt mehr als jede Zahl und gilt dem Programm, das zuletzt lief."""
        with self._sperre:
            r = self.alle.get(kennung(name)) or self.finde(name)
            if r is None and wert == "gut" and self._sofort[1] and self._sofort[0] == kennung(name):  # gemessen war nichts, darum ist er nicht gemerkt; der Nutzer hat es gesehen
                r = self.alle[kennung(name)] = self._stand[id(self._sofort[1][-1])] | {"kann": True, "ungemessen": True, "zeit": self.jetzt()}
            if r is None:
                return "Diesen Reflex gibt es noch nicht."
            k, lief = r["name"], self._lief.get(r["name"], r["programm"])
            for x in (r, *(r.get("frueher") or [])):
                if x["programm"] == lief:
                    x["urteil"] = wert
            anderes = self._waehle(k)
            r = self.alle[k]
            self._sichere()
        if wert == "gut" and not r.get("gefeiert") and r["programm"] == lief:
            self._gelernt_spaeter(r, [1.0])
        return ("Gemerkt. Von jetzt an läuft wieder ein früheres Programm, das besser war." if anderes and wert == "schlecht" else "Gemerkt. Dieses Programm gilt von jetzt an." if anderes else
                "Gemerkt. Ein besseres gibt es davon noch nicht: Schreiben Sie ein neues, mit anderem Ansatz." if wert == "schlecht" else "Gemerkt, es bleibt.")

    def ergebnis(self, name: str, wert: float) -> str:
        """Claude las im Bild, was der letzte Lauf brachte (Punkte, Treffer, was das Spiel eben zählt; mehr ist besser). Danach richtet sich, welches Programm bleibt, nicht nach der Zahl der Handgriffe."""
        from .texte import T
        u, k = self.uebt, kennung(name)
        if u is not None and u["name"] == k and u["versuche"]:
            v, dazu = u["versuche"][-1], ""
            if v.gelesen and abs(wert - v.punkte) > max(1.0, 0.05 * abs(wert)) and abs(wert - v.ergebnis) > max(1.0, 0.05 * abs(wert)):
                u["stand_aus"], dazu = True, f" Ihr Wert gilt. Selbst las er {v.punkte:g}: Seinem Ablesen traut er in diesem Auftrag nicht mehr, geben Sie ergebnis nach jeder Runde mit."
                for x in u["versuche"]:
                    if x.gelesen and x is not v:
                        x.ergebnis = None
                    x.gelesen = False
            elif not v.gelesen and v.stand_bild is not None and not u.get("stand_aus"):
                from . import reflexzahl
                if (neu := reflexzahl.lerne(v.stand_bild, wert)) and reflexzahl.lies(v.stand_bild, [*u.get("ziffern", []), *neu]) == wert:
                    u["ziffern"], dazu = [*u.get("ziffern", []), *neu], " Daran lernte er, wie die Ziffern dieser Anzeige aussehen."
            davor = u["versuche"][-2] if len(u["versuche"]) > 1 else None
            v.ergebnis = v.stand_da = wert
            if not v.von_vorn and davor is not None and davor.ende == "zeit" and davor.stand_da is not None and wert >= davor.stand_da > 0:  # dieselbe Partie lief weiter: Was davor schon dastand, brachte nicht diese Runde
                v.ergebnis = round(wert - davor.stand_da, 3)
                dazu += f" Die Partie lief seit der Runde davor weiter, darum zählt nur der Zuwachs: {v.ergebnis:g} (von {davor.stand_da:g} auf {wert:g}). Begann sie neu, geben Sie ergebnis nochmals mit und davor start."
            mit = [v for v in u["versuche"] if v.ergebnis is not None]
            beste = self._bester(mit)
            u["bester"], u["ohne"], u["stufe"] = u["alle"][u["versuche"].index(beste)], len(u["versuche"]) - 1 - u["versuche"].index(beste), beste
            hoch = None
            for x, v in zip(u["runden"], u["versuche"]):
                if v.ergebnis is not None:
                    besser = hoch is None or v.ergebnis > hoch
                    hoch = v.ergebnis if besser else hoch
                    x |= {"wert": v.ergebnis, "beste": hoch, "besser": besser, "einheit": u["entwurf"]["einheit"] if u["entwurf"]["einheit"] not in (T("reflex.treffer_s"), T("reflex.je_s")) else T("reflex.einheit")}
            self._sag(self.bei_runde, u["entwurf"], u["runden"])
            return f"Versuch {u['versuche'].index(beste) + 1} ist der beste, mit {beste.ergebnis:g}.{dazu}"
        if self._sofort[0] != k or not self._sofort[1]:
            return "Dazu gibt es in diesem Auftrag keinen Lauf."
        self._sofort[1][-1].ergebnis = wert
        beste = self._bester([v for v in self._sofort[1] if v.ergebnis is not None])
        with self._sperre:
            davor, r = self.alle.get(k), self._stand[id(beste)]
            if davor is not None and davor.get("ergebnis") is not None and davor["ergebnis"] >= beste.ergebnis and davor["programm"] != r["programm"]:
                return f"Der gespeicherte bleibt der beste, mit {davor['ergebnis']:g}."
            einheit = r["einheit"] or T("reflex.einheit")
            if davor is not None and davor["programm"] != r["programm"]:
                self.alt = [*self.alt, davor][-10:]
            self.alle[k] = (davor or {}) | r | {"kann": True, "ergebnis": beste.ergebnis, "einheit": einheit, "jetzt": beste.ergebnis, "zuerst": next(v.ergebnis for v in self._sofort[1] if v.ergebnis is not None), "gelaufen": (davor or {}).get("gelaufen", 0),
                                                "versuche": [self._kurz(v) | {"punkte": v.ergebnis} for v in self._sofort[1] if v.ergebnis is not None], "linie": self._linie(beste), "zeit": self.jetzt(), "urteil": davor.get("urteil", "") if davor and davor["programm"] == r["programm"] else "", "frueher": self._mit_frueher(davor, r["programm"])}
            anderes = self._waehle(k)
            self._sichere()
            if anderes:
                return f"Ein früheres Programm war besser und bleibt: {self.alle[k]['ergebnis'] if self.alle[k].get('ergebnis') is not None else 'der Nutzer fand es gut'}."
        return f"Der beste Lauf hatte {beste.ergebnis:g}, sein Programm ist gemerkt."

    def _schreibe(self, art: str, bogen: Bogen, **mehr) -> None:
        """Nur Zahlen: nie der Name, der Titel oder was er sah."""
        self._letzter = (self.jetzt(), f"{bogen.sekunden} s, {bogen.haende} Handgriffe" + (f", davon {bogen.gewirkt} mit und {bogen.fehl} ohne Wirkung" if bogen.gewirkt is not None else "") + (f", {bogen.punkte:g} Punkte" if bogen.punkte is not None and not bogen.abgeleitet else "")
                         + f", Ende: {ENDE.get(bogen.ende, bogen.ende)}" + (f" ({bogen.text})" if bogen.text and bogen.text != bogen.ende else "") + ".")
        if self.protokoll is not None:
            self.protokoll.schreibe(art, ende=bogen.ende, **({"warum": bogen.warum} if bogen.warum else {}), **({"stelle": bogen.stelle} if bogen.stelle else {}), sekunden=bogen.sekunden, punkte=bogen.punkte, griffe=len(bogen.griffe), sitzen=bogen.sitzen, haende=bogen.haende, gewirkt=bogen.gewirkt, fehl=bogen.fehl, bilder=bogen.bilder, laengstes_ms=bogen.laengstes_ms, **bogen.zahlen(), **mehr)

    # -- üben --
    def felder_von(self, roh: list, f: Fenster, abbild) -> dict[str, Feld]:
        """Die Felder, wie Claude sie im letzten Bild sah (Bildpixel), in Pixeln dieses Fensters."""
        aus: dict[str, Feld] = {}
        for d in roh:
            name, art = _text(d.get("name"), 40), d.get("art") or "stelle"
            x, y = abbild.zum_schirm(d["x"], d["y"])
            x2, y2 = abbild.zum_schirm(d.get("x2", d["x"]), d.get("y2", d["y"]))
            (x, x2), (y, y2) = sorted((x, x2)), sorted((y, y2))
            if art != "raster" and (x2 - x < 6 or y2 - y < 6):  # nur ein Punkt: ein kleines Feld darum
                x, y, x2, y2 = min(x, x2) - 6, min(y, y2) - 6, max(x, x2) + 6, max(y, y2) + 6
            spalten, zeilen = int(d.get("spalten") or 0), int(d.get("zeilen") or 0)
            if not name or name in aus:
                raise ReflexFehler("Jedes Feld braucht einen eigenen Namen")
            if art == "raster" and not (0 < spalten <= ZELLEN and 0 < zeilen <= ZELLEN and x2 - x >= spalten * 3 and y2 - y >= zeilen * 3):
                raise ReflexFehler(f"Das Raster {name} braucht spalten und zeilen (1 bis {ZELLEN}) und eine Box mit x, y, x2, y2, die gross genug ist")
            if art != "raster" and x2 - x > 60 and y2 - y > 60:  # in einem verkleinerten Bild trifft Claude den Rand nur ungefähr
                u, v, rechts, unten = max(24, f.breite * 0.03), max(24, f.hoehe * 0.03), f.links + f.breite, f.oben + f.hoehe
                x, y = f.links if f.links - u <= x < f.links else x, f.oben if f.oben - v <= y < f.oben else y
                x2, y2 = rechts if rechts < x2 <= rechts + u else x2, unten if unten < y2 <= unten + v else y2
            if x < f.links - 2 or y < f.oben - 2 or x2 > f.links + f.breite + 2 or y2 > f.oben + f.hoehe + 2:
                raise ReflexFehler(f"Das Feld {name} liegt nicht ganz im vorderen Fenster. Ein Reflex gilt nur für dieses eine")
            aus[name] = Feld(name, art, x - f.links, y - f.oben, x2 - x, y2 - y, spalten, zeilen)
        return aus

    def beginne(self, name: str, roh_felder: list | None, quelle: str, abbild, wofuer: str = "", rufe=(), einheit: str = "", ziel=None) -> dict:
        """Ein Versuch wird vorbereitet: Welches Fenster, welche Felder, welches Programm? Gibt den Reflex, wie er im Entwurf steht."""
        b = self.boden()
        f = b.fenster(b.vorn())
        if not kennung(name):  # zum Hinsehen braucht er noch keinen Namen: der, an dem er gerade ist, sonst der des Fensters. Eine Absage kostete hier jedes Mal eine ganze Runde
            name = self.uebt["name"] if self.uebt is not None else " ".join(re.findall(r"\w+", f.titel or "")[:3]) or "reflex"
        if b.eigenes(f.hwnd) or not f.titel or f.titel == "Program Manager" or f.breite < 40:
            raise ReflexFehler("Vorn liegt kein Fenster, in dem ein Reflex laufen könnte: zuerst mit `fenster` nach vorn holen")
        if warum := fenster_grund(f.prozess, f.titel, b.regeln):
            raise ReflexFehler(f"Hier läuft kein Reflex: {warum}. Machen Sie es selbst, Schritt für Schritt")
        davor = self.finde(name)
        if self.genug == kennung(name):
            raise ReflexFehler("In diesem Auftrag wurde es damit nicht mehr besser. Sagen Sie dem Nutzer ehrlich, wie weit es ging")
        if self.uebt is None or self.uebt["name"] != kennung(name):
            if davor is None and len(self.alle) >= MERKT:
                raise ReflexFehler(f"Es sind schon {MERKT} Reflexe: zuerst einen vergessen")
            self.uebt = {"name": kennung(name), "versuche": [], "fehlstarts": 0, "bester": None, "ohne": 0, "felder": {}, "roh": None, "seit": self.jetzt()}  # ohne: so viele Versuche hintereinander machten nichts besser
        u = self.uebt
        gleich = davor is not None and davor["prozess"].lower() == f.prozess.lower() and (davor["groesse"] == [f.breite, f.hoehe] or any(x.get("umriss") for x in davor["felder"]))
        if roh_felder and roh_felder != u["roh"]:  # dieselben nochmals: Die Farben behalten ihre Nummern
            u["felder"], u["roh"] = self.felder_von(roh_felder, f, abbild), roh_felder
        elif not roh_felder and not u["felder"] and gleich:  # weiter üben: dieselben Felder wie beim letzten Mal
            u["felder"] = {x["name"]: Feld.von(x) for x in davor["felder"]}
        fx, fy = abbild.breite / abbild.bild_breite, abbild.hoehe / abbild.bild_hoehe
        sonst = u.get("entwurf") or davor or {}  # was Claude nicht wiederholt, gilt vom letzten Versuch weiter
        u["entwurf"] = {"name": kennung(name), "titel": sonst.get("titel") or _titel(name), "wofuer": _text(wofuer, 200) or sonst.get("wofuer", ""), "rufe": [_text(x, 60) for x in rufe or sonst.get("rufe", ()) if _text(x, 60)][:6],
                        "prozess": f.prozess, "fenster": self._ding(f.prozess, f.titel), "groesse": [f.breite, f.hoehe], "mass": [(f.links - abbild.links) / fx, (f.oben - abbild.oben) / fy, fx, fy], "felder": [], "programm": quelle,
                        "einheit": _text(einheit, 30) or sonst.get("einheit", ""), "ziel": ziel if ziel is not None else sonst.get("ziel"), "kann": bool(davor and davor["kann"]), "versuche": [], "linie": [], "gelaufen": (davor or {}).get("gelaufen", 0),
                        "zuerst": None, "jetzt": None, "zeit": self.jetzt(), "geht": list(sonst.get("geht") or []), "geht_nicht": list(sonst.get("geht_nicht") or []), "ziele": None if roh_felder else sonst.get("ziele"), "gelenk": sonst.get("gelenk"), "gut": sonst.get("gut", ""), "erkundet": sonst.get("erkundet")}
        u["fenster"] = f
        return u

    def gut_heisst(self, u: dict, gut: str, vorhaben: str = "") -> None:
        """Was hier Erfolg ist, in Claudes Worten: Der Nutzer hört es vor der ersten Runde. Sagte Claude es nicht, hört er trotzdem, was jetzt kommt. Ist es etwas anderes als bisher (er hat widersprochen), sagen die alten Werte nichts mehr."""
        from .texte import T
        gut, davor = _text(gut, 90).rstrip("."), u["entwurf"].get("gut", "")
        if not gut and not davor and not u["versuche"] and not u.get("angesagt"):
            self._sage(T("reflex.uebt_vor", was=_text(vorhaben, 90).rstrip(".")) if vorhaben else T("reflex.uebt_los", was=u["entwurf"]["titel"]))
        u["angesagt"] = True
        if not gut or gut == davor:
            return
        u["entwurf"]["gut"] = gut
        if davor:
            u |= {"versuche": [], "alle": [], "runden": [], "bester": None, "ohne": 0, "basis": False, "neues_ziel": True, "karte": [], "gedreht": set()}
            u["entwurf"] |= {"ziel": None, "einheit": ""}
            with self._sperre:
                if (r := self.alle.get(u["name"])) is not None:
                    r |= {"ergebnis": None, "gut": gut, "urteil": "", "frueher": [x | {"ergebnis": None, "urteil": ""} for x in r.get("frueher") or []]}
                    self._sichere()
        self._sage(T("reflex.uebt_auf", was=gut))

    def versuche(self, u: dict, quelle: str, hoechstens_s: float, stopp=lambda: False) -> Bogen:
        """Ein Versuch, sichtbar. Wirft Fehler (reflexsprache), wenn das Programm gar nicht zu lesen ist: Das zählt nicht als Versuch."""
        from .reflexsprache import Fehler
        try:
            programm = self._programm(quelle, u["felder"])
            if fremd := [t for name, texte in programm.texte.items() if name in ("raster", "finde", "text", "wechsel", "warte_bis") for t in texte if t not in u["felder"]]:
                raise Fehler(f"diese Felder gibt es nicht: {', '.join(dict.fromkeys(fremd))[:120]}")
        except Fehler:
            u["fehlstarts"] += 1
            if u["fehlstarts"] > FEHLSTARTS_MAX:
                raise ReflexFehler("Zu viele Programme, die gar nicht laufen. Hören Sie hier auf und sagen Sie es dem Nutzer") from None
            raise
        from .texte import T
        b, f, e, nr = self.boden(), u["fenster"], u["entwurf"], len(u["versuche"]) + 1 + u.get("abschnitte", 0)
        if u.get("start"):
            u["start_ort"], u["start_name"] = u["start"], None
        alle_griffe = list(dict.fromkeys(t.strip()[:40] for t in programm.texte.get("sitzt", ())))
        e["programm"] = quelle
        liest = STAND in u["felder"] and u["felder"][STAND].art == "stelle" and not u.get("stand_aus")
        if ohne := not liest and not programm.benutzt & MISST:  # das Programm misst selbst nichts: Dann zählt, was wirkt, und das sieht man in wenigen Sekunden
            hoechstens_s, e["einheit"] = min(hoechstens_s, KURZ_UEBEN_S), T("reflex.treffer_s")
        elif e["einheit"] in (T("reflex.treffer_s"), T("reflex.je_s")):  # vom Versuch davor
            e["einheit"] = ""
        self._bilder_merken(u, b, f)
        self._sag(self.bei_ueben)
        self._melde(was="uebt", titel=e["titel"], nr=nr, darauf=e.get("gut", ""), anders=u.get("anders", ""), form="punkte" if e["ziel"] is not None and "punkte" in programm.benutzt or not alle_griffe else "griffe", griffe=alle_griffe, ziel=e["ziel"], hoechstens=hoechstens_s, meidet=self._meidet(f, u["felder"]),
                    worte=self.worte(e, "uebt", "versuch", "einheit", "alle", "sitzen", "durch", "schluss", "seit"), davor=list(u.setdefault("karte", [])))
        b.maus_merken()

        @self._auch_zeigen
        def melde(ort=None, punkte=None, griffe=None, sekunden=0, schluss=False, **rest):
            if ort is None and not schluss:
                self._melde(was="stand", punkte=punkte, sekunden=sekunden, griffe=[griffe.get(g) for g in alle_griffe] if griffe else [])
        lauf = Lauf(b, f, u["felder"], programm, b.regeln, stopp, hoechstens_s, melde, tuple(e["mass"]), ziel=e["ziel"])
        lauf.start = u.pop("start", None)
        if lauf.start is None and u.get("knopf"):  # die Runde davor war aus, und wo es weitergeht, sah er selbst
            lauf.start, lauf.nur_knopf, lauf.start_name = u.pop("knopf"), True, u.get("start_name")
        lauf.bogen.von_vorn, lauf.uebt, lauf.wieder, lauf.wieder_name = lauf.start is not None, True, u.get("start_ort"), u.get("start_name")
        lauf.ziffern, lauf.stand, lauf.zuruf = u.get("ziffern", []), lauf.stand if liest else None, self.zuruf
        if u["bester"] is not None and e["ziel"] is None and not ohne and not u["bester"][0].abgeleitet and len(u["bester"][0].kurve) > 3:
            lauf.gegen = list(u["bester"][0].kurve)
        lauf.ruhe, lauf.wirkung.geprueft = self._ruhig(f), set(e["geht"])
        lauf.kennt(e.get("ziele"), e.get("gelenk"))
        bogen = lauf.laufe()
        u["start_name"] = lauf.wieder_name or u.get("start_name")
        if bogen.knopf:
            u["knopf"] = u["start_ort"] = bogen.knopf
        self._bedienung(e, bogen)
        self._orte(e, u["felder"], lauf)
        if bogen.ende not in ("stopp", "esc"):
            self._ruhe_merken()  # bis zum nächsten Versuch denkt Claude nach
        e["einheit"] = e["einheit"] or bogen.einheit
        for g in alle_griffe:  # kam er gar nicht dazu, sitzt er nicht
            bogen.griffe.setdefault(g, 1)
        if bogen.gelesen:  # das Mass des Spiels selbst; stand schon am Anfang etwas da, zählt der Zuwachs
            bogen.ergebnis = bogen.punkte if bogen.anfang <= 0.1 * bogen.punkte else round(bogen.punkte - bogen.anfang, 3)
        elif liest and not programm.benutzt & MISST:
            ohne, e["einheit"] = True, T("reflex.treffer_s")
        if not bogen.gelesen and self._nur_gezaehlt(bogen, programm):
            ohne, e["einheit"], u["gezaehlt"] = True, T("reflex.treffer_s"), True
            bogen.punkte, bogen.kurve = None, []
        if ohne and bogen.gewirkt is not None and bogen.gewirkt + bogen.fehl >= 3 and bogen.sekunden >= 1:
            bogen.punkte, bogen.abgeleitet = self._tempo(bogen), True
            bogen.kurve.append((bogen.sekunden, bogen.punkte))
        self._schreibe("reflex_uebt", bogen, nr=nr)
        if self._zaehlt_nicht(bogen):  # daneben, unterbrochen oder ohne jedes Mass: Das sagt nichts über das Programm
            u["daneben"] = u.get("daneben", 0) + 1
            self._melde(was="versuch", nr=nr, **self._kurz(bogen), schluss=bogen.ende, zaehlt=False)
            return bogen
        u["versuche"].append(bogen)
        u["karte"].append(self._kurz(bogen))
        u.setdefault("alle", []).append((bogen, quelle, {n: replace(x, farben=[list(v) for v in x.farben]) for n, x in u["felder"].items()}))
        stufe = u.get("stufe") or u["bester"] and u["bester"][0]  # der, bei dem es zuletzt voranging: Viele kleine Schritte sind auch einer
        if stufe is not None and u["bester"] is not None and e["ziel"] is None and reflexzufall.vergleichbar(bogen, u["bester"][0]) and reflexzufall.vergleichbar(bogen, stufe):  # in Partien schwankt es auch ohne jede Änderung
            behalten, besser = self._bleibt(u, quelle), self._deutlich(u, quelle, self._quelle_von(u, stufe))
            voran = besser
        else:
            behalten = besser = u["bester"] is None or self._besser(bogen, u["bester"][0], e["ziel"])
            voran = besser and (stufe is None or not self._zufall(bogen, stufe))
        u["ohne"], u["stufe"] = (0, bogen) if voran else (u["ohne"] + 1, stufe)
        if behalten:
            u["bester"] = u["alle"][-1]
        wert, beste = (self._wert(x) for x in (bogen, u["bester"][0]))
        if reflexzufall.mass(bogen):
            beste = max([beste, *(self._wert(x) for x in u["versuche"] if reflexzufall.vergleichbar(x, bogen))])
        u.setdefault("runden", []).append({"nr": nr, "wert": wert, "beste": beste, "besser": besser, "einheit": e["einheit"] if bogen.punkte is not None else "", "anders": u.get("anders", "")})
        self._melde(was="versuch", nr=nr, **self._kurz(bogen), schluss=bogen.ende, wert=wert, beste=beste, besser=besser, einheit=u["runden"][-1]["einheit"])
        self._sag(self.bei_runde, e, u["runden"])
        if voran and len(u["versuche"]) > 1 and (davor := max(x["wert"] for x in u["runden"][:-1])) > 0 and wert > davor:
            self._sage(T("reflex.besser", neu=f"{wert:g}", alt=f"{davor:g}", einheit=e["einheit"] or T("reflex.einheit")))
        return bogen

    # -- an den Zahlen dreht er selbst --
    def womit(self, v: Bogen) -> str:
        """Woran er beim Drehen sieht, was besser ist; "": Es gibt kein brauchbares Mass."""
        return "stand" if v.gelesen else "wirkung" if v.abgeleitet else "punkte" if v.punkte is not None and not self.nur_zeit(v) else ""

    def erkunde(self, u: dict, quelle: str, stopp=lambda: False) -> tuple[str, Bogen | None]:
        """Vor der allerersten Runde an etwas, das man steuert: Was bewirken die Tasten hier? (Für Claude, der Lauf.) Leer, wenn er es schon weiss oder es hier nichts zu steuern gibt."""
        from .reflexsprache import Fehler
        e = u["entwurf"]
        if not self.erkundet or e.get("erkundet") is not None or u["versuche"] and not u.get("erkundet_mal") or e["kann"]:
            return "", None
        try:
            programm = self._programm(quelle, u["felder"])
        except Fehler:  # das sagt ihm gleich der Versuch selbst
            return "", None
        if programm.benutzt & {"blind", "steuere"} or not programm.benutzt & (TASTEN | {"maus"}):  # steuere probiert es selbst aus, mitten im Spiel
            return "", None
        from .reflexerkunden import Erkunder
        from .texte import T
        b, f = self.boden(), u["fenster"]
        self._sage(T("reflex.erkundet"))
        self._melde(was="laeuft", titel=e["titel"], meidet=self._meidet(f, u["felder"]), worte=self.worte(e, "laeuft", "stopp", "punkte", "zaehlt"), spaet=0)
        b.maus_merken()
        lauf = Lauf(b, f, u["felder"], self._programm("ende()", u["felder"]), b.regeln, stopp, 30.0, lambda **was: None, tuple(e["mass"]))
        lauf.programm = er = Erkunder(lauf, set(re.findall(r"[\"']([^\"'\s]{1,12})[\"']", quelle)) | ({"klick"} if "klick" in programm.benutzt else set()) | ({"maus"} if "maus" in programm.benutzt else set()))
        lauf.blind, lauf.start = True, u.get("start")
        v = lauf.laufe()
        self._melde(was="ende", wie=v.ende, gut=v.ende in FERTIG, worte=self.worte(e, "angehalten", "angehalten_s"))
        if u.get("start"):
            u["start_ort"], u["start_name"] = u["start"], lauf.wieder_name
            if v.ende in FERTIG and not er.aus:  # die Partie läuft schon
                u["start"] = None
        if v.ende not in FERTIG:
            return "", v
        u["erkundet_mal"] = u.get("erkundet_mal", 0) + 1
        if er.aus and u["erkundet_mal"] < 2:  # was er bis dahin sah, sagt wenig: vor der nächsten Runde nochmals
            return "Zuerst wollte er ausprobieren, was die Tasten tun, aber die Partie war dabei zu Ende. Er versucht es vor der nächsten Runde nochmals; dazu braucht er start.\n", v
        e["erkundet"], u["erkundet_neu"] = er.worte(), True
        nichts = [n for n, was in er.ergebnis.items() if not was]
        return ("Zuerst probierte er kurz aus, was hier etwas bewirkt (je einmal, was auffiel zweimal). " + ("; ".join(e["erkundet"]) or "Aufgefallen ist nichts") + "." + (f" Nichts Auffälliges: {', '.join(nichts)}." if nichts else "") + (f" {er.abbruch}." if er.abbruch else "")
                + (" Was wirkt, ist ein Mittel: Wann hilft es dem Ziel? Versuchen Sie es in einer der nächsten Runden, die Schwelle dafür als stell(...). Was der Nutzer über die Bedienung sagte, geht vor." if e["erkundet"] else "") + "\n"), v

    def _abschnitt(self, u: dict, quelle: str, sekunden: float, stopp, anders: str, neu: bool) -> Bogen:
        """Ein kurzes Stück Spiel mit diesen Werten, sichtbar wie eine Runde. neu: zuerst den Knopf für eine neue Runde."""
        b, f, e = self.boden(), u["fenster"], u["entwurf"]
        u["abschnitte"] = u.get("abschnitte", 0) + 1
        nr = len(u["versuche"]) + u["abschnitte"]
        self._melde(was="uebt", titel=e["titel"], nr=nr, darauf=e.get("gut", ""), anders=anders, abschnitt=True, form="punkte", griffe=[], ziel=None, hoechstens=sekunden, meidet=self._meidet(f, u["felder"]),
                    worte=self.worte(e, "uebt", "versuch", "einheit", "alle", "sitzen", "durch", "schluss", "seit"), davor=list(u["karte"]))
        b.maus_merken()

        @self._auch_zeigen
        def melde(ort=None, punkte=None, sekunden=0, schluss=False, **rest):
            if ort is None and not schluss:
                self._melde(was="stand", punkte=None if punkte is None else max(punkte - lauf.bogen.anfang, 0), sekunden=sekunden, griffe=[])
        lauf = Lauf(b, f, u["felder"], self._programm(quelle, u["felder"]), b.regeln, stopp, sekunden, melde, tuple(e["mass"]))
        lauf.ruhe, lauf.wirkung.geprueft, lauf.ziffern = None, set(e["geht"]), u.get("ziffern", [])
        lauf.start, lauf.uebt, lauf.nahtlos = u.get("start_ort") if neu else None, True, True
        lauf.start_name = lauf.wieder_name = u.get("start_name")
        lauf.kennt(e.get("ziele"), e.get("gelenk"))
        v = lauf.laufe()
        if v.knopf:
            u["start_ort"], u["start_name"] = v.knopf, lauf.wieder_name
        if v.gelesen:  # ein Abschnitt beginnt mitten im Spiel: Es zählt der Zuwachs
            v.kurve = [(t, max(p - v.anfang, 0)) for t, p in v.kurve]
        return v

    def drehe(self, u: dict, stopp=lambda: False) -> tuple[str, Bogen | None]:
        """Morph spielt mit den Zahlen aus stell(...) im besten Programm, ohne Claude: kurze Abschnitte, abwechselnd mit dem besten und einem neuen Wert. (Was dabei herauskam, für Claude; der letzte Abschnitt)."""
        from . import reflexdrehen as D
        from .texte import T
        bogen, quelle, felder = u["bester"]
        if not (alle := D.schrauben(quelle)):
            return "\nZahlen, bei denen Sie nur schätzen (Abstände, Schwellen, Vorhalten), schreiben Sie als stell(\"name\", wert, von, bis): Dann probiert Morph sie selbst aus, viel schneller als Runde um Runde.", None
        if not (art := self.womit(bogen)):
            return "\nAn stell(...) drehte er nicht, denn es fehlt ein Mass: ein Feld stand um die Zahl, die das Spiel zeigt, oder punkte(...), das mehr misst als die Zeit.", None
        b, suche, lang = self.boden(), D.Suche(alle, u.setdefault("gedreht", set())), ABSCHNITT_KURZ_S if art == "wirkung" else ABSCHNITT_S
        ab, bis, n, blind, warum, v, aus = b.uhr(), b.uhr() + DREH_S, 0, 0, "", None, u["versuche"][-1].ende == "steht"
        while (werte := suche.naechster()) is not None:
            if self.zuruf():
                warum = "Der Nutzer sagte etwas: Es steht dabei und gilt ab jetzt."
                break
            if b.uhr() + lang > bis:
                warum = "Die Zeit dafür war um. ueben ohne programm dreht weiter."
                break
            if aus and not u.get("start_ort"):
                warum = "Die Partie war aus, und er weiss nicht, wo der Knopf für eine neue ist: start mitgeben."
                break
            zuletzt = suche.werte
            jetzt = "" if werte == zuletzt else ", ".join(f"{k} {x:g}" for k, x in werte.items() if x != zuletzt[k])
            v = self._abschnitt(u, D.setze(quelle, werte), lang, stopp, jetzt, aus)
            n += 1
            zuwachs = (v.punkte - v.anfang if v.gelesen else None) if art == "stand" else v.punkte or 0 if art == "punkte" else (v.gewirkt or 0) - v.fehl
            if zuwachs is None and v.ende in FERTIG and v.haende and (blind := blind + 1) < 3:  # einmal lag etwas über der Zahl: denselben Wert nochmals
                aus = v.ende == "steht"
                continue
            blind = 0
            if v.ende not in FERTIG or zuwachs is None:
                self._melde(was="versuch", nr=len(u["versuche"]) + u["abschnitte"], abschnitt=True, **self._kurz(v), schluss=v.ende, zaehlt=False)
                warum = "" if v.ende in ("stopp", "esc", "maus") else f"Er hörte auf: {ENDE.get(v.ende, v.ende)}{f' ({v.text})' if v.text else ''}." if v.ende not in FERTIG else "Er hörte auf, weil der Stand nicht mehr sicher zu lesen war."
                break
            if not v.haende:  # er fand nichts zu tun: Auch dann ist die Partie wohl aus, und gemessen ist nichts
                if aus or not u.get("start_ort"):
                    warum = "Nach dem Knopf start tat er wieder nichts." if aus else "In einem Abschnitt tat er gar nichts, die Partie war wohl aus, und er weiss nicht, wo der Knopf für eine neue ist: start mitgeben."
                    break
                aus = True
                continue
            if v.ende == "steht" and v.sekunden < 2.5 and aus:  # auch nach dem Knopf geht nichts los
                warum = "Nach dem Knopf start begann keine neue Partie."
                break
            aus = v.ende == "steht"
            war = len(suche.ergebnisse)
            suche.gemessen(zuwachs / lang)  # wer früher aus war, verliert den Rest der Zeit
            if len(suche.ergebnisse) > war and suche.ergebnisse[-1][3]:
                bis = min(bis + DREH_MEHR_S, ab + DREH_MAX_S)
            kurz = self._kurz(v) | {"punkte": round(zuwachs, 1)}
            u["karte"].append(kurz)
            self._melde(was="versuch", nr=len(u["versuche"]) + u["abschnitte"], abschnitt=True, **kurz, schluss=v.ende, wert=round(zuwachs, 1), beste=round(max(suche.basis or [0]) * lang, 1), besser=suche.werte != zuletzt, einheit=u["entwurf"]["einheit"])
        besser, besser_ist = [x for x in suche.ergebnisse if x[3]], ""
        if self.protokoll is not None and n:
            self.protokoll.schreibe("reflex_dreht", abschnitte=n, besser=len(besser), schlechter=len(suche.ergebnisse) - len(besser), sekunden=round(b.uhr() - ab, 1), mass=art)
        if besser:
            neu = D.setze(quelle, suche.werte)
            if reflexzufall.mass(bogen):  # in Partien sind zwei kurze Abschnitte mehr Glück noch nichts Gelerntes; gemessen wird es in der nächsten Runde
                u["bester"] = bogen, neu, felder
                besser_ist = "\nBei einem Spiel in Partien schwanken so kurze Abschnitte stark: Ob es mit diesen Werten wirklich besser geht, zeigt erst die nächste Runde. Sagen Sie es dem Nutzer nicht als Erfolg."
            else:
                u["alle"] = [(x, neu if x is bogen else q, f) for x, q, f in u["alle"]]
                u["bester"], u["ohne"], u["nachgestellt"], u["stufe"] = (bogen, neu, felder), 0, True, bogen
            mal = 1.0
            for _, _, _, _, davor, danach in besser:
                mal *= danach / davor if davor > 0 else 1.0
            if mal > 1.05 and (v is None or v.ende in FERTIG) and not besser_ist:
                self._sage(T("reflex.gedreht", n=round(100 * (mal - 1))))
        if not n:
            return f"\nAn stell(...) drehte er nicht. {warum}", v
        text = f"\nMorph drehte selbst weiter: {n} Abschnitte zu {lang:.0f} s, gemessen am Zuwachs je Sekunde ({ {'stand': 'stand', 'punkte': 'punkte', 'wirkung': 'wirksame Handgriffe'}[art] }). " + (
            "; ".join(f"{k} {alt:g} → {w:g} {'besser' if ja else 'nicht besser'} ({x:.3g} → {y:.3g})" for k, alt, w, ja, x, y in suche.ergebnisse) or "Noch ist nichts entschieden") + "."
        if besser:
            text += f" Die besten Werte stehen jetzt im programm:\n{u['bester'][1]}{besser_ist}"
        return text + (f"\n{warum}" if warum else "\nAlles ist durchprobiert." if suche.naechster() is None else "") + "\nZahlen sind seine Sache. Ändern Sie als Nächstes den Ansatz, keine Zahl aus stell(...).", v

    @staticmethod
    def _wert(v: Bogen) -> float:
        """Die eine Zahl, die ein Versuch auf der Lernkurve hat: Punkte, sonst wie viele Handgriffe sassen, sonst die Sekunden."""
        return v.ergebnis if v.ergebnis is not None else v.punkte if v.punkte is not None else v.sitzen if v.griffe else v.sekunden

    @staticmethod
    def _zaehlt_nicht(v: Bogen) -> str:
        """Warum dieser Lauf kein Versuch war, "": Er zählt."""
        if v.ende in ("wirkungslos", "verrutscht", "fenster", "maus", "stopp", "esc") or v.ende in ("anders", "gesperrt") and not (v.gewirkt or v.punkte or v.sitzen):
            return ENDE[v.ende]
        if v.abgebrochen.startswith("Der Nutzer") and v.sekunden < HINTEN_AB_S:
            return "der Nutzer sagte etwas dazwischen"
        if v.abgeleitet and v.ende == "steht" and v.mess_s < 2:
            return "die Runde war gleich zu Ende"
        if not v.haende and not v.griffe:
            return "er griff kein einziges Mal zu"
        if v.punkte is None and not v.griffe:
            return "es gibt kein Mass: weder punkte() noch sitzt() im programm, und an seinen Handgriffen war keine Wirkung zu sehen"
        return ""

    @staticmethod
    def _bilder_merken(u: dict, b, f: Fenster) -> None:
        """Ein gesuchtes Bild so, wie es jetzt dasteht. Nie aus einem gesperrten Fenster: Dort ist es schwarz, und dann merkt er es sich nicht."""
        for x in u["felder"].values():
            if x.art == "bild" and not x.bild:
                l, o, br, h = f.links + int(x.x), f.oben + int(x.y), min(int(x.b), 120), min(int(x.h), 120)
                if any(gl < l + br and go < o + h and gr > l and gu > o for gl, go, gr, gu in b.gesperrte()):
                    raise ReflexFehler(f"Über dem Bild {x.name} liegt ein gesperrtes Fenster")
                x.bild, x.b, x.h = packe(b.foto(l, o, br, h).copy()), br, h

    @staticmethod
    def _genau(v: Bogen) -> float:
        """Wie genau er griff, 1 bis 0.5: Wer gleich viel trifft und dabei halb so oft danebengreift, ist der bessere, auch wenn das Spiel die Fehlgriffe nicht abzieht."""
        n = (v.gewirkt or 0) + v.fehl
        return 1.0 if v.gewirkt is None or v.gesteuert or v.abgeleitet or n < 5 else 1 - 0.5 * v.fehl / n

    @staticmethod
    def _mehr(a: Bogen, b: Bogen, ziel=None) -> bool:
        """Brachte a mehr als b, nach dem, was das Spiel selbst anzeigte? Fehlgriffe zählen mit. Dauerten sie verschieden lang, und war bei beiden nur die Zeit um, zählt es je Sekunde; spielten sie mehrere Partien, je Partie."""
        x, y, s, t = a.ergebnis, b.ergebnis, max(a.sekunden, 1.0), max(b.sekunden, 1.0)
        if ziel is None and x > 0 and y > 0:
            x, y = x * Reflexe._genau(a), y * Reflexe._genau(b)
        if len(a.partien) > 1 or len(b.partien) > 1:
            return x > y
        if ziel is None and a.ende == b.ende == "zeit" and not a.abgebrochen and not b.abgebrochen and x >= 0 and y >= 0 and abs(s - t) > 0.1 * max(s, t):
            return x / s > y / t
        return x > y

    @staticmethod
    def _bester(alle: list[Bogen]) -> Bogen:
        beste = alle[0]
        for v in alle[1:]:
            beste = v if Reflexe._mehr(v, beste) else beste
        return beste

    @staticmethod
    def _besser(a: Bogen, b: Bogen, ziel=None) -> bool:
        """Mit einem Ziel zählen die Punkte, ohne eines die Punkte je Sekunde: Nicht jeder Versuch dauert gleich lang. Was das Spiel selbst anzeigte, geht allem vor."""
        if a.gelesen and b.gelesen:
            return Reflexe._mehr(a, b, ziel)
        if a.gelesen != b.gelesen and None in (a.ergebnis, b.ergebnis):
            return a.gelesen
        if a.abgeleitet != b.abgeleitet and (a.gesteuert and not a.abgeleitet and a.punkte or b.gesteuert and not b.abgeleitet and b.punkte):  # wie lange eine Partie dauerte, gegen Handgriffe je Sekunde: Nur das erste sagt etwas über das Spiel
            return b.abgeleitet and a.ende != "fehler"
        if a.abgeleitet or b.abgeleitet or (a.punkte is None) != (b.punkte is None):
            return a.ende != "fehler" and Reflexe._tempo(a) > LUFT * Reflexe._tempo(b)
        if ziel is None and (len(a.partien) > 1 or len(b.partien) > 1 or a.einheit and a.einheit == b.einheit and a.partien):  # je Partie, oder wie lange er durchhielt: schon ein Durchschnitt
            return a.ende != "fehler" and (a.punkte or 0) * Reflexe._genau(a) > (b.punkte or 0) * Reflexe._genau(b)
        lang = max(Reflexe._dauer(a), Reflexe._dauer(b))  # wer viel früher fertig war (das Spiel war aus), war nicht schneller: Dann zählt, was am Ende dastand
        je = lambda v: v.punkte * (Reflexe._genau(v) if v.punkte > 0 else 1) / max(lang if v.ende != "zeit" and Reflexe._dauer(v) < 0.5 * lang else Reflexe._dauer(v), 1.0) if ziel is None else v.punkte  # noqa: E731
        wert = lambda v: (v.ende != "fehler" or bool(v.punkte), je(v) if v.punkte is not None else 0, v.sitzen, v.ende in FERTIG, -v.sekunden if v.punkte is None else v.sekunden)  # noqa: E731
        return wert(a) > wert(b)

    @staticmethod
    def _kurz(v: Bogen) -> dict:
        """Ein Versuch für die Karte und die Sammlung."""
        schritt = max(1, len(v.kurve) // 40)
        return {"sekunden": v.sekunden, "punkte": v.punkte, "griffe": [round(d, 2) for d in v.griffe.values()], "kurve": [list(p) for p in (*v.kurve[:-1][::schritt], *v.kurve[-1:])]}

    def geschafft(self, u: dict, v: Bogen) -> bool:
        """Sitzt er? Das Ziel an Punkten, wo eines gilt, sonst alle Handgriffe. Hat er nichts gemessen, weiss es niemand, also nein."""
        e = u["entwurf"]
        if v.ende not in FERTIG or v.abgeleitet:  # wie viel noch geht, weiss man erst, wenn nichts mehr besser wird
            return False
        if v.punkte is not None and e["ziel"] is not None:  # im Spiel sitzt nie jeder Handgriff
            return v.punkte >= e["ziel"]
        return bool(v.griffe) and v.sitzen == len(v.griffe)

    @staticmethod
    def verbessert(u: dict) -> bool:
        """Ist er beim Üben messbar besser geworden? Nur dann hat er etwas gelernt: Der beste Versuch gegen den ersten, oder was das Nachstellen der Zahlen brachte. In Partien gemessen, zählt nur, was Zufall nicht erklärt."""
        erster, beste = u["versuche"][0], u["bester"][0]
        if (u.get("entwurf") or {}).get("ziel") is None and reflexzufall.vergleichbar(erster, beste):
            alt, neu = Reflexe._quelle_von(u, erster), Reflexe._quelle_von(u, beste)
            return not Reflexe._dasselbe_programm(alt, neu) and reflexzufall.deutlich(Reflexe._laeufe(u, neu, beste), Reflexe._laeufe(u, alt, erster))
        return bool(u.get("nachgestellt")) or beste is not erster and (Reflexe._wert(beste) > Reflexe._wert(erster) * (LUFT if Reflexe._wert(erster) > 0 else 1) + 1e-9 and not Reflexe._zufall(beste, erster) or beste.punkte is None and beste.ergebnis is None)

    @staticmethod
    def _quelle_von(u: dict, v: Bogen) -> str:
        return next((q for x, q, _ in u["alle"] if x is v), "")

    @staticmethod
    def _dasselbe_programm(a: str, b: str) -> bool:
        """Auch mit anderen Bemerkungen und Leerzeilen."""
        import ast
        try:
            return a == b or ast.dump(ast.parse(a)) == ast.dump(ast.parse(b))
        except (SyntaxError, ValueError, RecursionError):
            return False

    @staticmethod
    def _laeufe(u: dict, quelle: str, wie: Bogen) -> list[Bogen]:
        """Alle Runden mit genau diesem Programm, die dasselbe messen."""
        return [x for x, q, _ in u["alle"] if Reflexe._dasselbe_programm(q, quelle) and reflexzufall.vergleichbar(x, wie)]

    def _deutlich(self, u: dict, quelle: str, alt: str) -> bool:
        """Ist dieses Programm besser als jenes, mehr, als Zufall erklärt? Dasselbe ist nie besser als es selbst."""
        wie = u["versuche"][-1]
        neu, davor = self._laeufe(u, quelle, wie), self._laeufe(u, alt, wie)
        return not self._dasselbe_programm(quelle, alt) and bool(neu and davor) and reflexzufall.deutlich(neu, davor)

    def _bleibt(self, u: dict, quelle: str) -> bool:
        """Gilt von jetzt an das Programm dieser Runde? Klar besser: ja, klar schlechter: nein. Lässt es sich nicht sagen, das neuere, solange es im Schnitt nicht abfällt: Eine Runde mehr Glück ist kein Grund, eine richtige
        Änderung zurückzunehmen. Konnte er es schon vor dem Üben, muss das neue wenigstens gleich viel bringen."""
        alt, wie = u["bester"][1], u["versuche"][-1]
        if self._dasselbe_programm(quelle, alt):  # so stand es schon da: Nur wenn er an den Zahlen drehte und es noch nie so lief, ist diese Runde seine erste
            return len(self._laeufe(u, alt, wie)) == 1
        neu, davor = self._laeufe(u, quelle, wie), self._laeufe(u, alt, wie) or [u["bester"][0]]
        if reflexzufall.deutlich(neu, davor) or reflexzufall.deutlich(davor, neu):
            return reflexzufall.schnitt(neu) > reflexzufall.schnitt(davor)
        hoch = max(reflexzufall.schnitt(self._laeufe(u, q, wie)) for q in {q for x, q, _ in u["alle"] if reflexzufall.vergleichbar(x, wie)})
        fast = 1.0 if u.get("basis") and self._dasselbe_programm(alt, self._quelle_von(u, u["versuche"][0])) else reflexzufall.FAST
        return reflexzufall.schnitt(neu) >= max(fast * reflexzufall.schnitt(davor), fast ** 2 * hoch)

    @staticmethod
    def _zufall(a: Bogen, b: Bogen) -> bool:
        """Zählt nur, wie viele Handgriffe je Sekunde wirkten, trennt gleich gute Läufe oft einer: Elf in vier Sekunden und zwölf sind dasselbe."""
        return a.abgeleitet and b.abgeleitet and a.ergebnis is None and b.ergebnis is None and b.punkte > 0 and abs(a.punkte - b.punkte) * min(Reflexe._dauer(a), Reflexe._dauer(b)) < 1.5

    @staticmethod
    def verliert_nie(u: dict) -> bool:
        """Beim Ausweichen und Durchfliegen ist nach zwei ganzen Runden ohne Verlieren nichts mehr zu üben."""
        ganz = [v for v in u["versuche"][-2:] if v.steuerte and v.ende == "zeit" and not v.abgebrochen and len(v.partien) == 1 and not v.partien[0]["warum"] and v.partien[0].get("ziele") is None]
        return len(ganz) == 2

    def geuebt(self, u: dict) -> str:
        """Nach dem Üben, in einem Satz: von wie viel auf wie viel. Der Nutzer hört ihn sofort; leer, wenn es nichts zu vergleichen gibt."""
        from .texte import T
        if not u["versuche"] or u["bester"] is None or u["bester"][0].punkte is None and u["bester"][0].ergebnis is None:
            return ""
        erster, beste = self._wert(u["versuche"][0]), self._wert(u["bester"][0])
        if partien := u["entwurf"].get("ziel") is None and reflexzufall.vergleichbar(u["versuche"][0], u["bester"][0]):  # über alle Runden mit diesem Programm, nicht die eine, in der es Glück hatte
            erster, beste = (reflexzufall.schnitt(self._laeufe(u, self._quelle_von(u, x), x)) for x in (u["versuche"][0], u["bester"][0]))
        einheit = u["entwurf"]["einheit"] or T("reflex.einheit")
        if any(len(v.partien) > 1 for v in u["versuche"]):
            einheit = T("reflex.je_partie", was=einheit)
        satz = T("reflex.geuebt", alt=f"{erster:g}", neu=f"{beste:g}", einheit=einheit) if beste > erster and self.verbessert(u) else T("reflex.geuebt_offen", alt=f"{erster:g}", neu=f"{beste:g}", einheit=einheit) if partien and beste > erster else T("reflex.geuebt_gleich", neu=f"{beste:g}", einheit=einheit)
        self._sage(satz)
        return satz

    def merke(self, u: dict, kann: bool) -> dict:
        """Der beste Versuch kommt in die Sammlung, gekonnt oder noch am Üben. Gekonnt und messbar besser geworden, oder am Ziel: der Stern."""
        bogen, quelle, felder = u["bester"]
        r = u["entwurf"] | {"programm": quelle, "felder": [x.daten() for x in felder.values()], "kann": kann or u["entwurf"]["kann"], "versuche": [self._kurz(v) for v in u["versuche"]], "linie": self._linie(bogen), "zeit": self.jetzt()}
        gezaehlt = [v for v in u["versuche"] if v.ergebnis is not None] if bogen.ergebnis is not None else []
        if gezaehlt:
            from .texte import T
            r |= {"ergebnis": bogen.ergebnis, "versuche": [self._kurz(v) | {"punkte": v.ergebnis} for v in gezaehlt], "einheit": r["einheit"] if r["einheit"] not in (T("reflex.treffer_s"), T("reflex.je_s"), "") else T("reflex.einheit")}
        zahlen, jetzt = [self._wert(v) for v in gezaehlt or u["versuche"]], None
        if r["ziel"] is None and reflexzufall.vergleichbar(u["versuche"][0], bogen):
            zahlen[0], jetzt = (reflexzufall.schnitt(self._laeufe(u, self._quelle_von(u, x), x)) for x in (u["versuche"][0], bogen))
        with self._sperre:
            davor = self.alle.get(r["name"])
            if davor is not None and davor["kann"] and not kann:  # was er schon konnte, bleibt, wie es war
                return davor
            r["zuerst"], r["jetzt"] = davor["zuerst"] if davor and davor["zuerst"] is not None else zahlen[0], jetzt if jetzt is not None else self._wert(bogen) if gezaehlt else bogen.punkte if bogen.punkte is not None else bogen.sekunden
            if davor is not None and davor["programm"] != r["programm"]:  # ein Zwischenstand ist kein vergessener Reflex
                self.alt = [*self.alt, davor][-10:]
            r["dauer"] = (davor or {}).get("dauer") or 0
            self.alle[r["name"]] = r
            self._sichere()
        if kann:
            self.uebt = None
            if self.verbessert(u) or self.geschafft(u, u["bester"][0]):
                self._gelernt(r, self.fortschritt(u["versuche"], r["ziel"]))
            else:  # er kann ihn, aber gelernt hat er dabei nichts: Das zu feiern, wäre eine Behauptung
                self._gefeiert(r)
                self._melde(was="weg")
        return r

    def _gelernt(self, r: dict, versuche: list[float]) -> None:
        """Der Augenblick, in dem einer sitzt: das Add-on, sonst der Stern. Einmal je Reflex, und nochmals, wenn er ihn neu lernt."""
        self._gefeiert(r)
        stern = lambda: self._melde(was="kann", titel=r["titel"], worte=self.worte(r, "kann", "kann_s"))  # noqa: E731
        if self._sag(self.bei_gelernt, r, versuche, stern):
            self._melde(was="weg")
        else:
            stern()

    def _gelernt_spaeter(self, r: dict, versuche: list[float]) -> None:
        """Er wollte eben Ruhe oder die Maus: Der Augenblick kommt trotzdem, das Add-on wartet damit kurz. Gibt es keines, holt es der nächste ganze Lauf nach."""
        if self._sag(self.bei_gelernt, r, versuche, None):
            self._gefeiert(r)

    def _gefeiert(self, r: dict) -> None:
        with self._sperre:
            r["gefeiert"] = True
            self._sichere()

    def _bisher(self, r: dict) -> list[float]:
        """Wie gut seine gemerkten Versuche waren (fortschritt)."""
        try:
            return self.fortschritt([Bogen("fertig", punkte=v.get("punkte"), griffe=dict(enumerate(v.get("griffe") or ()))) for v in r["versuche"]], r["ziel"]) or [1.0]
        except (TypeError, ValueError):  # von Hand geändert
            return [1.0]

    @staticmethod
    def _sag(wem, *was) -> bool:
        """Nur ein schöner Moment: Er hält nie etwas auf."""
        try:
            return wem(*was) is True
        except Exception:
            return False

    @staticmethod
    def fortschritt(versuche: list[Bogen], ziel=None) -> list[float]:
        """Je Versuch, wie gut er war, 0 bis 1 (VERTRAG_Addons.md, reflex)."""
        if len(mit := [v.ergebnis for v in versuche if v.ergebnis is not None]) > 1:
            return [round(min(1.0, max(0.0, x / (max(mit) or 1))), 3) for x in mit]
        if any(v.griffe for v in versuche) and not any(v.punkte is not None for v in versuche):
            return [round(v.sitzen / max(len(v.griffe), 1), 3) for v in versuche]
        hoch = max([v.punkte or 0 for v in versuche] + [ziel or 0]) or 1
        return [round(min(1.0, (v.punkte or 0) / hoch), 3) for v in versuche] if any(v.punkte is not None for v in versuche) else [1.0 for _ in versuche]

    @staticmethod
    def _linie(v: Bogen) -> list:
        """Seine eigene Bahn, daran erkennt man ihn in der Sammlung: der Weg der Maus, sonst die Kurve der Punkte, sonst die Handgriffe. [x, y, sitzt], alles 0 bis 1."""
        if len(v.bahn) >= 2:
            ok = [int(d == 0) for d in v.griffe.values()]
            return [[x, y, ok[min(i, len(ok) - 1)] if ok else 1] for i, (x, y) in enumerate(v.bahn[:24])]
        if v.punkte is not None and len(v.kurve) >= 2:
            schritt, bis, hoch = max(1, len(v.kurve) // 10), v.kurve[-1][0] or 1, max(p for _, p in v.kurve) or 1
            return [[round(t / bis, 3), round(1 - max(p, 0) / hoch, 3), 1] for t, p in (*v.kurve[:-1][::schritt], v.kurve[-1])]
        n = max(len(v.griffe), 2)
        return [[round(i / (n - 1), 3), round(.5 - .35 * d, 3), int(d == 0)] for i, d in enumerate(list(v.griffe.values()) or [0, 0])]

    def beende(self) -> None:
        """Der Auftrag ist vorbei: Was bis dahin am besten ging, bleibt als "übt noch", und die Karte geht zu."""
        u, self.uebt, self.hinweis, self.genug = self.uebt, None, "", ""
        if u is not None and u["bester"] is not None:
            if self._taugt(u) and self.besser_als_vorher(u):  # derselbe Augenblick wie beim ersten Mal, mit der ganzen Kurve
                self.merke(u, True)
                return
            if not u["entwurf"]["kann"]:
                self.merke(u, False)
        if u is not None:
            self._melde(was="weg")

    def nach_auftrag(self) -> None:
        """Der Auftrag ist ganz zu Ende (Hauptprogramm)."""
        self.beende()
        self._gesagt.clear()
        self._stand.clear()
        self._sofort = ("", [])

    # -- für Claude und die App --
    def bericht(self, u: dict, v: Bogen) -> str:
        """Was Claude braucht, um es besser zu machen: das Mass, wo es klemmte, was er zuletzt sah."""
        nr, e = len(u["versuche"]), u["entwurf"]
        wie = {"fertig": "lief bis zum Schluss", "zeit": "lief, bis die Zeit um war", "steht": "endete", "fehler": "brach ab"}.get(v.ende, "wurde angehalten")
        zeilen = [f"{f'Versuch {nr}' if v in u['versuche'] else 'Dieser Lauf'}: {wie} nach {v.sekunden} s, {v.haende} Handgriffe, {v.bilder} Bilder, längste Rechnung {v.laengstes_ms} ms." + (f" {v.text}." if v.text and v.ende != "zeit" else "")]
        if v.punkte is not None:
            beste = max([x.punkte for x in u["versuche"] if x.punkte is not None] or [v.punkte])
            zeilen.append(f"{v.punkte:g} {e['einheit'] or 'Punkte'}, bisher am besten {beste:g}" + (f", Ziel {e['ziel']:g}" if e["ziel"] is not None else "") + ".")
        if v.gelesen:
            zeilen.append(f"Das ist der Stand, den er selbst im Bild las (am Anfang {v.anfang:g}). Danach richtet sich, welches Programm bleibt." + (f" Das programm zählte {v.eigene:g}, das gilt nicht." if v.eigene is not None else "") + " Lesen Sie im Bild etwas anderes, geben Sie es als ergebnis mit.")
        elif v.stand_bild is not None and v.ergebnis is None:
            zeilen.append("Den Stand im Feld stand konnte er nicht sicher lesen. Lesen Sie ihn im Bild und geben Sie ihn beim nächsten Aufruf als ergebnis mit: Daraus lernt er die Ziffern. Die Box soll eng um die Zahl liegen, ohne Wörter daneben.")
        if v.abgebrochen:
            zeilen.append(v.abgebrochen + ".")
        if v.verziehen:
            zeilen.append("Fehler im programm, jeder kostete nur sein Bild: " + "; ".join(f"{satz} ({n} Mal)" for satz, n in v.verziehen.items()) + ". Fangen Sie das ab.")
        if v.ergebnis is None and (je := self.nur_zeit(v)):
            zeilen.append(f"Verdächtig: punkte wuchs genau so gleichmässig wie die Zeit (rund {je:.2g} je Sekunde). Zählt es nur, wie lange er durchhält, übt er das Falsche. Zählen soll, was das Spiel selbst als Erfolg zeigt.")
        if not e.get("gut"):
            zeilen.append("Es fehlt gut: Geben Sie beim nächsten Aufruf mit, was hier Erfolg heisst, als halber Satz nach «Ich übe darauf, ...», etwa «mehr Punkte zu holen».")
        if v.griffe:
            zeilen.append(f"{v.sitzen} von {len(v.griffe)} Handgriffen sitzen" + (". Daneben: " + ", ".join(f"{n} ({d:+.2f})" for n, d in v.griffe.items() if d) if v.sitzen < len(v.griffe) else "") + ".")
        if v.bedienung:
            zeilen.append("Wirkung, am Bild gemessen: " + ", ".join(f"{n} {ja} von {ja + nein}" for n, (ja, nein) in v.bedienung.items()) + "." + (f" Netto {self._tempo(v)} je Sekunde (Handgriffe ohne Wirkung zählen dagegen)." if v.gewirkt is not None else ""))
        if v.unbekannt:
            zeilen.append(Werkzeug._unbekannt(v).strip())
        elif not v.griffe and v.punkte is None:
            zeilen.append("Er hat nichts gemessen: je Handgriff sitzt(...) ins programm, oder punkte(...).")
        elif u.get("gezaehlt"):
            zeilen.append("punkte(...) zählte nur die eigenen Handgriffe, das ist kein Mass für Erfolg. Gezählt wird darum, wie viele je Sekunde wirkten. Einen Stand, der im Bild steht, geben Sie als ergebnis mit.")
        elif v.abgeleitet:
            zeilen.append("Das misst nur, wie viele Handgriffe je Sekunde etwas bewirkten. Steht im Bild, wie gut es wirklich läuft (ein Stand, eine Zeit, ein Ergebnis), geben Sie es als ergebnis mit.")
        if (was := v.diagnose()):
            zeilen.append(was)
        if v.gesehen:
            zeilen.append(v.gesehen)
        if (was := self.tippt(v)):
            zeilen.append(was)
        if v.notizen:
            zeilen.append("notiz: " + " | ".join(v.notizen)[:2500])
        if e.get("erkundet") and not u.pop("erkundet_neu", False):
            zeilen.append("Ausprobiert hat er: " + "; ".join(e["erkundet"]) + ".")
        if e["geht_nicht"]:
            zeilen.append(f"Hier wirkte bisher nie: {', '.join(e['geht_nicht'])}." + (f" Es wirkt: {', '.join(e['geht'])}." if e["geht"] else ""))
        zeilen += self.gesehen(u)
        return "\n".join(zeilen)

    @staticmethod
    def tippt(v: Bogen) -> str:
        """Tippte er dieselbe Taste dutzendfach, wo Halten gemeint ist?"""
        if v.gesteuert:
            return ""
        oft = [(ja + nein, n.removeprefix("taste ")) for n, (ja, nein) in v.bedienung.items() if n.startswith("taste ") and ja + nein >= 15 and (ja + nein) / max(v.sekunden, 1) >= 2]
        return f"Er tippte {max(oft)[0]} mal {max(oft)[1]}. Bewegt sich etwas, solange eine Taste unten ist, steuern Sie es mit tasten([...]): gehalten, auch zwei zugleich, statt immer wieder getippt." if oft else ""

    # -- Die Übungsschleife gehört Morph, nicht der Geduld von Claude --
    def weiter(self) -> str:
        """Hörte Claude mitten im Üben auf, obwohl es noch besser werden kann? Dann der nächste Auftrag an Claude, mit allem, was es braucht. Leer: Es ist genug, oder es ging nicht voran."""
        u = self.uebt
        if u is None and self._sofort[1] and not self._sofort_gut and self._sofort_nr != self._angestossen:  # gleich beim ersten Mal ging es nicht, und Claude hörte auf
            self._angestossen = self._sofort_nr
            return (f"(Vom Programm, nicht vom Nutzer:) Der Reflex, den Sie eben schrieben, genügte nicht: {self._letzter[1]} Sagen Sie jetzt nichts, sondern versuchen Sie es anders: `reflex`, tu ueben, mit einem anderen Ansatz (anders erkennen, anders bedienen). "
                    "Sehen Sie zuerst im Bild nach, woran es lag.")
        if u is None or u["ohne"] >= OHNE_FORTSCHRITT or self.jetzt() - u["seit"] > UEBT_MAX_S:
            return ""
        runden = len(u["versuche"]) + u.get("daneben", 0) + u["fehlstarts"]
        if runden <= u.get("angestossen", 0):  # seit dem letzten Anstoss geschah nichts
            return ""
        u["angestossen"], e = runden, u["entwurf"]
        if not u["versuche"]:  # gerade dann nicht aufhören: Es kam noch keine einzige Runde zustande
            return (f"(Vom Programm, nicht vom Nutzer:) Sie üben gerade den Reflex «{e['titel']}», und noch kam keine Runde zustande, die zählt. Letzter Lauf: {self._letzter[1]} Hören Sie nicht auf, sondern wechseln Sie den Ansatz: anders erkennen (andere Farbe, anderes Feld), "
                    f"eine andere Bedienung, ein einfacheres programm. Sehen Sie zuerst im Bild nach, wie es dort jetzt aussieht, dann `reflex`, tu ueben, name {e['titel']}, ohne vorher etwas zu sagen.")
        beste, quelle, _ = u["bester"]
        return (f"(Vom Programm, nicht vom Nutzer:) Sie üben gerade den Reflex «{e['titel']}», und nach {len(u['versuche'])} Versuchen ist noch nicht gezeigt, dass es nicht besser geht ({u['ohne']} von {OHNE_FORTSCHRITT} Runden hintereinander ohne Fortschritt). "
                f"Üben Sie jetzt weiter: `reflex`, tu ueben, name {e['titel']}, ohne vorher etwas zu sagen. Der beste Versuch hatte {self._wert(beste):g} {e['einheit'] or 'Punkte'}. Sein programm:\n{quelle}\n"
                f"Gemessen beim letzten: {self._letzter[1]} {u['versuche'][-1].diagnose() or ''}\nEine Vermutung, eine Änderung, vorhaben dazu. Ist die Runde aus, brauchen Sie start; steht ein Stand im Bild, geben Sie ihn als ergebnis mit.")

    def gesehen(self, u: dict) -> list[str]:
        """Wie die Raster gerade aussehen, in Nummern, mit ihren Farben."""
        aus = []
        b, f = self.boden(), u["fenster"]
        for x in [x for x in u["felder"].values() if x.art == "raster"][:3]:
            try:
                l, o = f.links + int(x.x), f.oben + int(x.y)
                bild = geschwaerzt(b.foto(l, o, int(x.b), int(x.h)), l, o, b.gesperrte())
                nummern, _ = in_nummern(farben_im_raster(bild, x, int(x.x), int(x.y)), x.farben)
            except Exception:
                continue
            finally:
                b.fertig()
            zeichen = "0123456789" + "abcdefghijklmnopqrstuvwxyz" + "ABCDEFGH"
            farben = ", ".join(f"{zeichen[i]} #{r:02x}{g:02x}{bl:02x}" for i, (r, g, bl) in enumerate(x.farben[:16]))
            aus.append(f"Raster {x.name} jetzt ({x.spalten} Spalten, {x.zeilen} Zeilen; {farben}):\n" + "\n".join("".join(zeichen[n] if 0 <= n < len(zeichen) else "?" for n in z) for z in nummern))
        return aus

    def fuer_app(self, zahl=None) -> list[dict]:
        """Die Sammlung für das Fenster der App."""
        with self._sperre:
            return [{"id": r["name"], "titel": r["titel"], "kann": r["kann"], "einheit": r["einheit"], "zuerst": r["zuerst"], "jetzt": r["jetzt"], "punkte": bool(r["versuche"] and r["versuche"][-1].get("punkte") is not None), "gelaufen": r["gelaufen"],
                     "versuche": len(r["versuche"]), "griffe": [len(g := (r["versuche"] or [{}])[-1].get("griffe") or []), sum(1 for d in g if d == 0)], "linie": r["linie"]} for r in sorted(self.alle.values(), key=lambda r: (not r["kann"], -r["zeit"]))]


def _titel(name: str) -> str:
    t = _text(name, 60).strip(" .,:;!?\"'«»")
    return t[:1].upper() + t[1:]


# -- Das Werkzeug für Claude -----------------------------------------------------------------------------------------------------------------------------------
_S, _Z, _J = {"type": "string"}, {"type": "number"}, {"type": "boolean"}
ZUSATZ = "- Spiel: Wartet es auf den Zug, sofort selbst ziehen, mehrere je Antwort. Sonst `reflex`, tu: sofort; «besser»: tu: ueben. Gleiches in Listen: `folge`."
WERKZEUG = {
    "name": "reflex", "description": "Ein Reflex ist ein kleines Programm, das Morph im vorderen Fenster ausführt, viel schneller als Sie: für alles, was nicht auf Sie wartet (etwas bewegt sich, eine Uhr läuft, es zählt das Tempo), und für sehr viele gleiche Handgriffe.\n"
    "Wartet es auf den nächsten Zug, ist es kein Reflex, auch wenn er «spiel» oder «üb» sagt: Spielen Sie selbst, mit eigenen Klicks, Zügen und Tasten, schon in der ersten Antwort: mehrere sichere Züge auf einmal, hinsehen, weiter bis zum Ende. Unklar, wie es geht? Ausprobieren und hinsehen, ein falscher Zug ist im Spiel billig.\n"
    "Fertige Muster (steuern, treffen, abtippen, Paare) und die Sprache stehen beim Feld programm.\n"
    "tu sofort: läuft gleich, ohne langes Überlegen. Für jede Bitte, etwas Schnelles zu spielen oder zu erledigen.\n"
    "tu ueben: immer, wenn er etwas besser oder schneller können soll, und wenn sofort nicht genügte. Schon die Frage, ob es besser geht, ist diese Bitte: nicht zurückfragen. Eine Runde ist kurz und gemessen; Sie bekommen die Messung, ändern eine Sache und rufen gleich wieder ueben auf "
    "(felder nur, wenn sie nicht mehr stimmen). Wann Schluss ist, sagt das Ergebnis, eine feste Grenze gibt es nicht. Nie die Seite neu laden: Dann ist der Stand weg. Lesen Sie, was die Seite zur Bedienung sagt.\n"
    "tu laufen: ein gelernter, beim name (felder, wenn sie jetzt woanders liegen). Weiter: ergebnis, schau (was er in felder sieht), vergessen, umbenennen (neu).\n"
    "name: wie der Nutzer es nennen würde, dieselbe Aufgabe behält ihn; rufe: zwei, drei andere Arten, es zu verlangen. Dass Sie einen schreiben und wie viele Handgriffe es waren, sagt das Programm dem Nutzer selbst. Nennen Sie nur Zahlen aus dem Ergebnis oder dem Bild.\n"
    "Nie in Chats, Mail, Terminal, beim Bezahlen, nie Knöpfe, die senden, löschen oder kaufen: Dort hält er an.",
    "input_schema": {"type": "object", "properties": {
        "tu": {"type": "string", "enum": ["sofort", "ueben", "laufen", "ergebnis", "schau", "vergessen", "umbenennen"]}, "name": _S, "wofuer": _S, "rufe": {"type": "array", "items": _S, "maxItems": 5},
        "felder": {"type": "array", "maxItems": FELDER_MAX, "items": {"type": "object", "properties": {"name": _S, "art": {"type": "string", "enum": list(ARTEN)}, "x": _Z, "y": _Z, "x2": _Z, "y2": _Z, "spalten": {"type": "integer"}, "zeilen": {"type": "integer"}},
                                                                      "required": ["name", "art", "x", "y"], "additionalProperties": False}},
        "programm": _S, "einheit": _S, "ziel": _Z, "hoechstens_s": _Z, "neu": _S, "vorhaben": _S, "gut": _S, "ergebnis": _Z, "urteil": {"type": "string", "enum": ["gut", "schlecht"]}, "start": {"type": "object", "properties": {"x": _Z, "y": _Z}, "required": ["x", "y"], "additionalProperties": False}}, "required": ["tu", "name"], "additionalProperties": False}}
for _name, _was in ANGABEN.items():
    WERKZEUG["input_schema"]["properties"][_name] = {**WERKZEUG["input_schema"]["properties"][_name], "description": _was}



class Werkzeug:
    """`reflex` in den Händen von Claude. w: werkzeuge.Werkzeuge."""

    def __init__(self, w, sammlung: Reflexe):
        self.w, self.r = w, sammlung

    def tue(self, tu: str, name: str = "", wofuer: str = "", rufe=(), felder=None, programm: str = "", einheit: str = "", ziel=None, hoechstens_s=None, neu: str = "", vorhaben: str = "", start: dict | None = None, ergebnis=None, urteil: str = "", gut: str = "") -> str:
        """Der Text für Claude. ReflexFehler, wenn es so nicht geht. vorhaben: was diese Runde anders macht, ein halber Satz für den Nutzer."""
        r = self.r
        r.zuruf = lambda: bool(getattr(self.w, "zuruf_da", None) and self.w.zuruf_da())
        if tu == "vergessen":
            if (weg := r.vergiss(name)) is None:
                raise ReflexFehler(f"Einen Reflex '{name[:40]}' gibt es nicht")
            return f"OK, '{weg['titel']}' ist vergessen."
        if tu == "umbenennen":
            return f"OK, er heisst jetzt '{r.nenne_um(name, neu)['titel']}'."
        if not name.strip() and tu == "laufen":  # den neuesten für das Fenster vorn
            f = r.boden().fenster(r.boden().vorn())
            name = max((x for x in r.alle.values() if x["kann"] and r._passt(x, f.prozess, f.titel)), key=lambda x: x["zeit"], default={"name": ""})["name"]
        name = name.strip() or (r.uebt["name"] if r.uebt is not None else r._sofort[0]) or _text(wofuer, 40) or (_text(r.boden().fenster(r.boden().vorn()).titel.split(" - ")[0], 40) if tu in ("sofort", "ueben") else "")  # vergass Claude ihn, scheitert daran nichts
        gemeldet = r.ergebnis(name, float(ergebnis)) + " " if ergebnis is not None else ""
        if urteil:
            gemeldet += r.urteil(name, urteil) + " "
        if tu == "ergebnis":
            return gemeldet or "Nichts gemerkt, die Angabe fehlt: ergebnis (die Zahl, die das Spiel anzeigte; mehr ist besser) oder urteil (gut oder schlecht, was der Nutzer dazu sagte)."
        if tu == "laufen":
            if felder and self.w.abbild is not None:
                r.neue_orte(name, felder, self.w.abbild)
            gelernt, v = self._mit_halt(lambda stopp: r.laufe(name, stopp, hoechstens_s))
            satz = r.ansage(gelernt, v, v.haende > 0 and v.sitzen == len(v.griffe) and not r.umsonst(v), schreibt=False)
            self._zu_ende(v, gelernt)
            return f"{self._ergebnis(gelernt, v)} {v.diagnose()}".rstrip() + (f" Sehen Sie im Bild nach, wo die Felder jetzt liegen ({', '.join(x['name'] for x in gelernt['felder'])}), und rufen Sie nochmals laufen auf, mit felder an den neuen Orten. "
                                                                              "Liegt etwas darüber oder ist es noch nicht offen, räumen Sie das zuerst weg." if v.ende in ("verrutscht", "wirkungslos") else "\nWollte der Nutzer wissen, ob es besser geht: gleich weiter mit tu: ueben, ohne zu fragen, ob Sie sollen." if v.ende in FERTIG else "") + self._gehoert(satz)
        if self.w.abbild is None:
            raise ReflexFehler("Zuerst ein Bild machen (screenshot)")
        if tu not in ("ueben", "sofort"):
            return self._beginne_und_laufe(tu, name, wofuer, rufe, felder, programm, einheit, ziel, hoechstens_s)
        if r.uebt is None:  # sonst steht die Karte schon da. Hörte er es schon beim Schreiben, sagt er es nicht nochmals
            r.schreibt()
        elif r.uebt["ohne"] and vorhaben:  # die letzte Runde brachte nichts: Er sagt, was er jetzt versucht
            r._sage(_text(vorhaben, 120).rstrip(".") + ".")
        self._gut = gut
        self._anders, self._start = _text(vorhaben, 120), None if start is None else self.w.abbild.zum_schirm(start["x"], start["y"])
        try:
            return gemeldet + self._beginne_und_laufe(tu, name, wofuer, rufe, felder, programm, einheit, ziel, hoechstens_s)
        except ReflexFehler:  # er begann gar nicht erst: auch das nicht stumm
            r.begann_nicht()
            raise

    def _beginne_und_laufe(self, tu: str, name: str, wofuer: str, rufe, felder, programm: str, einheit: str, ziel, hoechstens_s) -> str:
        from .reflexsprache import Fehler
        r = self.r
        davor, u = r.finde(name), r.uebt
        if tu == "ueben" and not programm.strip() and not felder and u is not None and u["name"] == kennung(name) and u["bester"] is not None and u["versuche"]:  # nur weiterdrehen
            r.beginne(name, None, u["bester"][1], self.w.abbild, wofuer, rufe, einheit, ziel)
            r.gut_heisst(u, self._gut, self._anders)
            if u["bester"] is not None:
                u["start_ort"] = self._start or u.get("start_ort")
                text, v = self._mit_halt(lambda stopp: r.drehe(u, stopp))
                if v is not None:
                    self._zu_ende(v)
                return text.strip()
        quelle = programm.strip("\n") or (davor or {}).get("programm", "")
        if tu in ("ueben", "sofort") and not quelle:
            raise ReflexFehler(fehlt())
        u = r.beginne(name, felder, quelle, self.w.abbild, wofuer, rufe, einheit, ziel)
        if tu == "schau":
            return "\n".join(r.gesehen(u)) or "Diese Felder sind keine Raster; ob sie stimmen, zeigt der erste Versuch."
        if tu == "sofort":
            return self._sofort(u, quelle, min(max(float(hoechstens_s or 2 * UEBEN_S), 1.0), SOFORT_MAX_S))
        r.gut_heisst(u, self._gut, self._anders)
        u["anders"], u["start"], vorab = self._anders, self._start, ""
        try:
            sekunden = min(max(float(hoechstens_s or UEBEN_S), 2.0), UEBEN_MAX_S if u["entwurf"]["ziel"] is None else ZIEL_MAX_S)
            if not u["versuche"] and not u.get("neues_ziel") and davor is not None and davor["kann"] and davor["programm"] != quelle:
                v = self._mit_halt(lambda stopp: r.versuche(u, davor["programm"], sekunden, stopp))  # zuerst der jetzige, unter denselben Bedingungen: Sonst weiss niemand, ob der neue besser ist
                u["basis"] = bool(u["versuche"])
                self._zu_ende(v)
                vorab = "Zuerst der gelernte, wie er ist. " + r.bericht(u, v)
                if v.ende == "steht" or r._zaehlt_nicht(v):
                    return vorab + "\nIhr Programm lief noch nicht: Zuerst braucht es eine neue Runde. Rufen Sie ueben nochmals auf" + self._mit_start(v)
                vorab += "\nUnd nun Ihr Programm. "
            erkundet, v = self._mit_halt(lambda stopp: r.erkunde(u, quelle, stopp))
            vorab += erkundet
            if v is not None:
                self._zu_ende(v)
            v = self._mit_halt(lambda stopp: r.versuche(u, quelle, sekunden, stopp))
        except Fehler as e:
            return vorab + f"Das Programm lief nicht, es zählt nicht als Versuch: {e}. Verbessern und nochmals ueben." + ("\n" + fehlt("programm") if "kein Python" in str(e) else "")
        text = vorab + r.bericht(u, v) + (f"\nSo steht es jetzt:\n{quelle}" if not programm.strip() else "")
        if r.geschafft(u, v) and r.besser_als_vorher(u):
            satz = r.geuebt(u) if len(u["versuche"]) > 1 else ""
            r.merke(u, True)
            return text + "\nEr kann es: gemerkt. Von jetzt an läuft es ohne Sie, wenn der Nutzer es verlangt. Sagen Sie in einem halben Satz, was er kann und wie gut, ohne einen bestimmten Satz vorzuschreiben." + self._gehoert(satz)
        self._zu_ende(v)
        if warum := r._zaehlt_nicht(v):
            if u.get("daneben", 0) > FEHLSTARTS_MAX:
                r.beende()
                r.genug = u["name"]
                return text + "\nSo kommt kein Versuch zustande. Hören Sie hier auf und sagen Sie dem Nutzer, was gemessen wurde."
            return text + f"\nDas zählt nicht als Versuch ({warum}). " + ("Er tat gar nichts: Ist vielleicht noch der Schluss vom letzten Mal zu sehen? Neu starten gehört an den Anfang vom programm. " if not v.haende else "") + self._andere_bedienung(v) + "Sehen Sie zuerst im Bild nach, wie es dort jetzt aussieht, geben Sie die felder neu an, wenn sie nicht mehr stimmen, und dann nochmals ueben."
        nie = r.verliert_nie(u)
        if u["ohne"] >= OHNE_FORTSCHRITT or len(u["versuche"]) >= VERSUCHE_MAX or nie:
            erster, beste, besser, satz = u["versuche"][0], u["bester"][0], r.verbessert(u), r.geuebt(u)
            r.beende()
            r.genug = u["name"]
            return text + ("\nIn zwei Runden hintereinander verlor er kein einziges Mal, und einzusammeln gibt es hier nichts: Er kann es, hören Sie hier auf." if nie else f"\n{u['ohne']} Runden hintereinander brachten nichts mehr, hören Sie hier auf.") + (f" Gemessen: am Anfang {r._wert(erster):g}, am besten {r._wert(beste):g} {u['entwurf']['einheit'] or 'Punkte'} in {len(u['versuche'])} Versuchen. Der beste ist gemerkt. "
                           + ("Sagen Sie dem Nutzer, was am meisten brachte. " if besser else "Besser geworden ist er dabei nicht: Sagen Sie nicht, er habe etwas gelernt. ")
                           + "Nennen Sie keine Obergrenze: Sie wissen nur, dass Sie jetzt nicht weiterkamen.") + self._gehoert(satz)
        naechste = self._naechste_runde(u, quelle)
        gedreht, letzter = self._mit_halt(lambda stopp: r.drehe(u, stopp))
        if letzter is not None:
            self._zu_ende(letzter)
        return text + naechste + gedreht

    def _naechste_runde(self, u: dict, quelle: str) -> str:
        """Was nach einem Versuch zu tun ist: das Bessere behalten, das Schlechtere zurücknehmen, eine Sache ändern, und den Ansatz wechseln, wenn kleine Änderungen nichts mehr bringen."""
        r, (beste, gute, _), einheit = self.r, u["bester"], u["entwurf"]["einheit"] or "Punkte"
        if u["ohne"] and len(u["versuche"]) > 1 and u["entwurf"].get("ziel") is None and reflexzufall.vergleichbar(beste, u["versuche"][-1]) and (beste is u["versuche"][-1] or r._dasselbe_programm(gute, quelle)):
            zusammen = r._laeufe(u, gute, beste)
            text = (f"\nBesser geworden ist damit nichts, was sich messen lässt: So weit schwankt es auch mit demselben programm (dieses hier in {len(zusammen)} Runde{'n' if len(zusammen) > 1 else ''} im Schnitt {reflexzufall.schnitt(zusammen):g} {einheit} je Partie). "
                    + ("Ihre Änderung bleibt drin. " if beste is u["versuche"][-1] else "") + "Sagen Sie dem Nutzer nicht, er habe etwas gelernt oder es gehe jetzt besser.")
        elif not u["ohne"] or beste is u["versuche"][-1]:
            text = f"\nDas ist der beste bisher ({r._wert(beste):g} {einheit}), er ist gemerkt." + (" So wenig mehr kann Zufall sein." if u["ohne"] else "") if len(u["versuche"]) > 1 else ""
        else:
            text = f"\nNicht besser als Versuch {u['versuche'].index(beste) + 1} ({r._wert(beste):g} {einheit}): zurückgenommen. Bauen Sie auf dem besten auf" + (f":\n{gute}" if gute != quelle else ", das ist dasselbe Programm.")
        if u.get("knopf"):
            text += "\nDie Partie war aus. Wo der Knopf für die nächste ist, sah er selbst: Er drückt ihn vor der nächsten Runde, start brauchen Sie nicht."
        elif beste.ende == "steht" or u["versuche"][-1].ende == "steht":
            text += "\nDie Runde war zu Ende, bevor seine Zeit um war. Beim nächsten Mal" + self._mit_start(u["versuche"][-1])
        if u["ohne"] >= 2:
            text += "\nKleine Änderungen bringen nichts mehr. Wechseln Sie den Ansatz: anders erkennen, anders warten, eine andere Bedienung, nicht nur andere Zahlen."
        return text + ("\nÜben Sie jetzt gleich weiter, ohne Text und ohne Rückfrage: Wo geht laut Messung am meisten verloren? Eine Vermutung, genau eine Änderung, das ganze programm, und in vorhaben ein halber Satz für den Nutzer, was Sie diesmal versuchen. "
                       f"Aufhören erst, wenn {OHNE_FORTSCHRITT} Runden hintereinander nichts brachten (jetzt {u['ohne']}). Dass nicht mehr geht, wissen Sie erst, wenn Sie es gemessen haben.")

    def _gilt(self, name: str, quelle: str, v: Bogen) -> str:
        """Welches Programm von jetzt an läuft: Das steht hier, wie es ist, sonst sagt Claude dem Nutzer etwas Falsches."""
        r = self.r.alle.get(name) or {}
        if v.blindlings:
            return ("\nNicht gemerkt: Dieses programm sieht nicht hin, es drückt nur der Reihe nach. Ist die Aufgabe damit nicht erledigt, schreiben Sie jetzt gleich mit tu: sofort eine Schleife, die in jedem Bild nachsieht, "
                    "wo etwas ist und wo es hinsoll. Lenken Sie eine Figur, ist das eine einzige Zeile (Farben aus dem Bild): " + STEUERN.strip() + ". Nie weiter einzeln drücken.")
        if r.get("programm") != quelle:
            return (f"\nGemerkt ist er nicht als der, der gilt: {self.r._warum_nicht or 'er wurde nicht gespeichert'}. Bei laufen läuft weiter der bisherige. War dieser hier besser, sagt das ein ergebnis aus dem Bild oder ein urteil des Nutzers; dann gilt er.")
        return ("\nDas kann er ab jetzt ohne Sie." if v.messbar else "\nEr ist gemerkt. Ob er gut war, ist nicht gemessen: Dort bewegt sich auch von selbst etwas, oder er griff öfter zu, als er hinsah. Behaupten Sie es nicht.") + " Steht im Bild, was es brachte, nennen Sie genau das in einem kurzen Satz, sonst keine Zahl."

    @staticmethod
    def _was_brachte_es(v: Bogen) -> str:
        return " Welcher Lauf besser war, sieht man nur im Bild: Steht dort, was er brachte (Punkte, Treffer, eine Zeit), geben Sie es beim nächsten Aufruf als ergebnis mit, oder zum Schluss mit tu: ergebnis (mehr ist besser; eine Zeit negativ). Danach richtet sich, welches Programm bleibt."

    @staticmethod
    def _mit_start(v: Bogen) -> str:
        return (": Steht im Bild ein Knopf, der eine neue Runde beginnt, geben Sie seinen Ort als start an ({x, y}); er drückt ihn, prüft die Lage und misst erst dann. Selbst drücken Sie ihn nicht, sonst läuft die Zeit schon, während Sie schreiben. "
                "Und was brachte diese Runde? Steht es im Bild (Punkte, Treffer), geben Sie es gleich als ergebnis mit: Das zählt vor den Handgriffen je Sekunde.")

    @staticmethod
    def _andere_bedienung(v: Bogen) -> str:
        tot = [n for n, (ja, nein) in v.bedienung.items() if not ja and nein]
        return (f"Ohne jede Wirkung: {', '.join(tot)}. Versuchen Sie eine andere Bedienung: zuerst ins Feld klicken, damit es die Tasten bekommt; Knöpfe auf der Seite; andere Tasten; halten statt tippen; ziehen. "
                "Wirkt es, ohne dass man es sieht (Ton, ein anderes Gerät), beginnt das programm mit blind(). ") if tot else ""

    def _sofort(self, u: dict, quelle: str, sekunden: float) -> str:
        from .reflexsprache import Fehler
        neu = u["entwurf"]["name"] not in self.r.alle
        try:
            if self.r.ohne_blick(self.r._programm(quelle, u["felder"])) and any(x.blindlings for x in self.r._sofort[1]):  # gesagt hat er es ihm schon: Das echte Claude drückte trotzdem sieben Mal hintereinander einzeln weiter
                return ("Nicht gelaufen: wieder ein programm, das nur drückt und nicht hinsieht. So kommen Sie hier nicht nach. Rufen Sie gleich nochmals sofort auf, mit der Fläche, in der sich alles bewegt, als felder (name feld, art stelle, Box aus dem "
                        "letzten Bild). Lenken Sie eine Figur, genügt diese Zeile, darin ihre Farbe, die der Ziele und die der Hindernisse aus dem Bild:\n" + STEUERN + "Sonst eine Schleife wie diese, mit Ihren Bedingungen und den richtigen Tasten:\n" + LENKEN)
            v, gut = self._mit_halt(lambda stopp: self.r.sofort(u, quelle, sekunden, stopp, self._start))
        except Fehler as e:
            return (f"Das Programm lief nicht: {e}. Verbessern und gleich nochmals sofort." + ("\n" + fehlt("programm") if "kein Python" in str(e) else "")) + self._gehoert(self.r.ansage(u["entwurf"], Bogen("fehler"), False))
        self._zu_ende(v, u["entwurf"])
        text = self._ergebnis(u["entwurf"], v) + f" {v.haende} Handgriffe, {self.r._tempo(v)} je Sekunde.{self._fehlgriffe(v)} {v.diagnose()}"
        if v.gesehen:
            text += "\n" + v.gesehen
        if (was := self.r.tippt(v)):
            text += "\n" + was
        if v.notizen:
            text += "\nnotiz: " + " | ".join(v.notizen)[:1500]
        return text + (self._gilt(u["entwurf"]["name"], quelle, v) + (self._was_brachte_es(v) if len(self.r._sofort[1]) > 1 else "") + (self._anbieten(v) if neu else "") if gut else "\n" + self._andere_bedienung(v) + "Das genügt noch nicht. Sehen Sie im Bild nach, woran es liegt, und gleich weiter mit tu: ueben.") + self._gehoert(self.r.ansage(u["entwurf"], v, gut))

    @staticmethod
    def _unbekannt(v: Bogen) -> str:
        b, h = v.mass.get("feld_px", (0, 0))
        return (f" GEMESSEN IST NICHTS: Ob die {v.haende} Handgriffe etwas bewirkten, weiss niemand (er sah nur {b} mal {h} Pixel). Sagen Sie nicht, er könne es oder es sei gelungen. Bauen Sie um: ein feld um das ganze Spielfeld, dazu das feld stand um die Zahl, die das Spiel zeigt.")

    def _anbieten(self, v: Bogen) -> str:
        """Lief ein neuer zum ersten Mal und blieb viel liegen, bietet er das Üben an. Ob es passt, sieht Claude; wie oft und nach welchem Nein nie mehr, steht in vorschlag.py."""
        vorschlaege, luft = getattr(self.w, "vorschlaege", None), v.luft()
        return f"\nEr ist neu und hat noch Luft: {luft}. Hat der Nutzer Besseres schon verlangt, üben Sie gleich; sonst bieten Sie es mit vorschlag an, wenn er etwas davon hätte (was: reflex:ueben)." if luft and vorschlaege is not None and vorschlaege.darf("reflex:ueben") else ""

    @staticmethod
    def _fehlgriffe(v: Bogen) -> str:
        """Zuerst, was danebenging, und was diese Zahl nicht weiss: Sonst heisst es, er könne es."""
        if v.unbekannt:
            return Werkzeug._unbekannt(v)
        if v.gewirkt is None:
            return ""
        return (f" Fehlgriffe: {v.fehl} von {v.gewirkt + v.fehl} bewirkten nichts." if v.fehl else f" Alle {v.gewirkt} bewirkten etwas.") + " Ob es das Richtige war, steht nur im Bild."

    @staticmethod
    def _gehoert(satz: str) -> str:
        """Damit er nicht alles zweimal hört."""
        return f"\nDer Nutzer hat eben schon gehört: «{satz}» Das nicht wiederholen." if satz else ""

    def _mit_halt(self, tue):
        """Der Reflex hört auf denselben Stopp wie jede andere Handlung, aber ohne auf ihn zu warten."""
        w = self.w
        return tue(lambda: w.stopp.is_set() or w._vorbei())

    def _zu_ende(self, v: Bogen, r: dict | None = None) -> None:
        """Hat er ihn mit einem Stopp angehalten, endet auch der Auftrag. Nahm er nur die Maus, macht Claude danach weiter."""
        from .werkzeuge import Gestoppt, MausWeg
        if v.ende in ("stopp", "esc", "maus"):
            self.r.beende()
            if v.ende == "maus":
                e = MausWeg("Sie haben die Maus")
                e.dazu = f" Der Reflex lief bis dahin {v.sekunden} s und machte {v.haende} Handgriffe." + (" Er ist gemerkt: tu laufen macht weiter." if r is not None and (x := self.r.alle.get(r["name"])) is not None and x["kann"] else "")
                raise e
            raise Gestoppt("Notstopp")

    @staticmethod
    def _ergebnis(r: dict, v: Bogen) -> str:
        wie = {"fertig": "lief durch", "steht": "lief, bis sich nichts mehr tat", "zeit": "lief, bis die Zeit um war"}.get(v.ende, f"hielt an: {v.text}")
        return f"Reflex '{r['titel']}' {wie}, {v.sekunden} s" + (f", {v.punkte:g} {r['einheit'] or 'Punkte'}" if v.punkte is not None else "") + (f", {v.sitzen} von {len(v.griffe)} Handgriffen sassen" if v.griffe else "") + "."
