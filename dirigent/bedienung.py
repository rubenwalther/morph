"""Alles geht auch mit der Maus: Senden und Nein auf der Karte, das Kreuz an Tafel, Zettel, Satz und Marke, die Tafel verschieben und grösser ziehen, die drei Tropfen an der Figur
(Einstellungen oder Anhalten, Eintippen, Mikrofon), die Figur selbst wegziehen.

Die Bühne nimmt dafür keine Maus an, sie bleibt immer ganz durchklickbar (halte_durchklickbar). Stattdessen meldet die Seite, wo gerade Knöpfe stehen
(web/bedienung.js, "FLAECHEN:"), und nur solange die Maus in deren Nähe ist oder eine Karte wartet, hört der Fang über Windows die linke Maustaste mit (WH_MOUSE_LL, wie
beim Umkreisen). Trifft ein Klick einen Knopf, gehört er Morph; jeder andere geht durch. Weil kein Fenster angeklickt wird, behält das Programm davor den Fokus.

Bliebe eine Bühne, die die Maus annimmt, einmal stehen, käme niemand mehr an seinen PC. Hier kann das nicht geschehen:
  - Eine Fläche ist höchstens so gross wie ein Knopf, alle zusammen wie ein paar (HOECHSTENS, SUMME). Was grösser ist, gilt nicht.
  - Von einer Tafel gilt nur das Stück um die Maus, ebenso von Karte, Satz und Helfern ("nichts"): Ein Klick darauf soll nicht unbemerkt das Fenster darunter treffen. Gehen Satz oder Helfer unter der Maus auf, gehen die Klicks weiter hindurch, bis sie einmal weg war: Morph legt sich nicht über die Arbeit. Die Tafel schliesst sich am Kreuz auch, wenn das Hauptprogramm nicht mehr antwortet.
  - Sie gilt nur, solange die Seite sie immer wieder meldet (GILT_S). Hängt die Seite oder stürzt sie ab, geht jeder Klick sofort wieder durch.
  - Endet der Prozess, nimmt Windows den Fang weg. Hängt er, übergeht ihn Windows nach spätestens einer Sekunde.

Ein Ja (auch "Nicht mehr fragen", das danach die Einstellung ändert) kommt nur von der Hand des Nutzers: Windows sagt zu jedem Klick, ob er aus der Maus kam oder von einem Programm eingespielt wurde. Eingespielte, also auch jeder
Klick von Morph selbst, gehen durch, als stünde dort kein Knopf. Auf der Karte zählt er wie die Sprechtaste, für genau diese Karte (Buehne.bei_karte) und erst, wenn sie
einen Moment stand (REIF in bedienung.js): Sonst träfe ein Klick, der einem Fenster galt, die Karte, die eben darunter aufging.
Auf der Sammelkarte (sammelkarte.py, web/sammelkarte/bruecke.js) dazu: "posten", ein Eintrag geht heraus oder wieder hinein; "sammel", was die Seite allein macht (aufklappen, weiterblättern); "zurueck",
der Knopf "Rückgängig" danach.

Nachrichten: Seite an Bühne {"f": [{"tue": {"was": "ja", "karte": 3}, "k": [l, o, r, u], "in": ms}], "dpr": 1.25, "immer": true}; Bühne an Hauptprogramm
{"art": "klick", "was": "ja", "karte": 3}, {"art": "eingabe", "offen": true} (mit "verwehrt": Windows liess das Feld nicht nach vorn) und
{"art": "getippt", "text": "..."}. Hat er eine Tafel gezogen (die Seite bewegt sie selbst),
sagt sie am Schluss, wo sie steht: TAFEL:{"nr": "f3", "k": [l, o, r, u], "dpr": 1.25}, ans Hauptprogramm als Klick "gelegt" mit "id" und "kasten" in echten Pixeln.
Hat er die Figur gezogen, kommt PLATZ:[0.25, 0.67], ihr Ort als Anteil des Bildschirms, ans Hauptprogramm als Klick "platz" mit "wo".
Zieht er sie oder eine Tafel über die Kante auf den nächsten Bildschirm: HINUEBER:{"was": "figur", "bei": [x, y]}, die Maus in echten Pixeln, ans Hauptprogramm als Klick "hinueber". Es holt die Bühne
dorthin (schirme.Tafelort.hinueber), noch während er hält.
"""
from __future__ import annotations

import ctypes as C
import json
import math
import os
import queue
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import konfig as konfigmodul
from . import leitung
from .konfig import datenordner
from .texte import T, TEXTE, grundsprache

FLAECHEN, TAFEL, PLATZ = "FLAECHEN:", "TAFEL:", "PLATZ:"
HINUEBER = "HINUEBER:"
EINTEILUNG = "EINTEILUNG:"  # die Maus ist auf einer Tafel: wie sich ordnet, was darauf steht, falls er gleich an der Ecke zieht
EINTIPPEN = "EINTIPPEN:"  # er sagte, er wolle lieber tippen: wo das Feld hingehört, geschrieben wie FLAECHEN
WAS = frozenset({"ja", "nein", "nichtmehr", "figur", "halt", "mikro", "tippen", "tippen_ab", "tippen_zu", "einstellungen", "tafel", "zettel", "blase", "marke", "chips", "stoppuhr", "fertig", "zieh", "gelegt", "einteilen", "platz", "posten", "sammel", "zurueck", "schau_zu", "hervor", "figur_weg", "pille", "reflexzug", "hinueber", "nichts"})
NUR_SEITE = frozenset({"figur", "chips", "zieh", "sammel", "pille", "reflexzug", "nichts"})  # das macht die Seite allein; "nichts": Er traf eine Fläche, die deckt, aber keinen Knopf
ZUSTIMMEN = frozenset({"ja", "nichtmehr"})  # damit erlaubt er etwas: Hier zählt ein Klick nur, wenn er sicher aus seiner Hand kommt und dieser Karte galt
HOECHSTENS, SUMME, ANZAHL = (260, 100), 60_000, 24  # Seitenpixel: Breite und Höhe einer Fläche, alle zusammen (rund drei Prozent eines Bildschirms), und wie viele


@dataclass(frozen=True)
class Flaeche:
    tue: dict
    kasten: tuple[int, int, int, int]  # echte Pixel
    ab: float = 0.0  # vorher steht sie noch nicht lange genug da: Ein Klick geht noch durch
    rund: bool = False

    def trifft(self, x: int, y: int) -> bool:
        l, o, r, u = self.kasten
        if not (l <= x < r and o <= y < u):
            return False
        return not self.rund or ((x - (l + r) / 2) / ((r - l) / 2)) ** 2 + ((y - (o + u) / 2) / ((u - o) / 2)) ** 2 <= 1

    def weit(self, x: int, y: int) -> float:
        l, o, r, u = self.kasten
        return math.hypot(max(l - x, 0, x - r), max(o - y, 0, y - u))


def _zahl(w) -> bool:
    return isinstance(w, (int, float)) and not isinstance(w, bool) and math.isfinite(w) and abs(w) < 1e6


def _anteile(wo) -> list[float] | None:
    """Ein Ort als Anteil des Bildschirms, quer und hoch. So gibt es ihn auf jedem, auch auf einem kleineren und wenn einer fehlt."""
    return [round(float(v), 4) for v in wo] if isinstance(wo, list) and len(wo) == 2 and all(_zahl(v) and 0 <= v <= 1 for v in wo) else None


def lies_platz(text: str) -> list[float] | None:
    try:
        return _anteile(json.loads(text))
    except ValueError:
        return None


def _sauber(tue) -> dict | None:
    """Was ein Knopf tun soll, nur bekannte Felder. None: kein Knopf."""
    if not isinstance(tue, dict) or tue.get("was") not in WAS:
        return None
    aus = {"was": tue["was"]}
    if isinstance(tue.get("karte"), int) and not isinstance(tue["karte"], bool):
        aus["karte"] = tue["karte"]
    aus |= {k: tue[k][:80] for k in ("id", "name") if isinstance(tue.get(k), str)}
    if isinstance(tue.get("nrn"), list):
        aus["nrn"] = [n for n in tue["nrn"] if isinstance(n, str)][:300]
    if isinstance(k := tue.get("kasten"), list) and len(k) == 4 and all(map(_zahl, k)):
        aus["kasten"] = k
    if (wo := _anteile(tue.get("wo"))) is not None:
        aus["wo"] = wo
    if (plan := _plan(tue.get("plan"))) is not None:
        aus["plan"] = plan
    if isinstance(bei := tue.get("bei"), list) and len(bei) == 2 and all(map(_zahl, bei)):
        aus["bei"] = [round(v) for v in bei]
    return aus


def _plan(p) -> list | None:
    """Nach welchem Plan die Seite geordnet hat, was auf einer Tafel steht, und mit welchem Faktor (einteilung.py)."""
    return [int(p[0]), float(p[1])] if isinstance(p, list) and len(p) == 2 and all(map(_zahl, p)) and 0 <= p[0] < 100 and 0 < p[1] < 10 else None


def lies_flaechen(text: str, links: int, oben: int, jetzt: float) -> tuple[list[Flaeche], bool]:
    """Was die Seite meldet, in echten Pixeln, und ob eine Karte wartet. Stimmt etwas nicht, gilt nichts: Dann geht jeder Klick durch."""
    try:
        d = json.loads(text)
        dpr, aus, summe = d["dpr"], [], 0.0
        if not _zahl(dpr) or not 0.25 <= dpr <= 8 or len(d["f"]) > ANZAHL:
            return [], False
        for f in d["f"]:
            (l, o, r, u), tue, warte = f["k"], _sauber(f["tue"]), f.get("in", 0)
            if tue is None or not all(map(_zahl, (l, o, r, u, warte))) or not (0 < r - l <= HOECHSTENS[0] and 0 < u - o <= HOECHSTENS[1]):
                return [], False
            summe += (r - l) * (u - o)
            if "kasten" in tue:
                tue["kasten"] = [links + round(tue["kasten"][0] * dpr), oben + round(tue["kasten"][1] * dpr), links + round(tue["kasten"][2] * dpr), oben + round(tue["kasten"][3] * dpr)]
            aus.append(Flaeche(tue, (links + round(l * dpr), oben + round(o * dpr), links + round(r * dpr), oben + round(u * dpr)), jetzt + max(warte, 0) / 1000, f.get("rund") is True))
    except (ValueError, TypeError, KeyError, AttributeError):
        return [], False
    return (aus, bool(d.get("immer")) and bool(aus)) if summe <= SUMME else ([], False)


def lies_gelegt(text: str, links: int, oben: int) -> dict | None:
    """Wohin er eine Tafel gezogen hat, als Klick fürs Hauptprogramm. None: Unsinn."""
    try:
        d = json.loads(text)
        nr, k, dpr = d["nr"], d["k"], d["dpr"]
        if not isinstance(nr, str) or not isinstance(k, list) or len(k) != 4 or not all(map(_zahl, (*k, dpr))) or not 0.25 <= dpr <= 8 or not (k[2] - k[0] > 20 and k[3] - k[1] > 20):
            return None
    except (ValueError, TypeError, KeyError):
        return None
    plan = _plan(d.get("plan"))
    return {"was": "gelegt", "id": nr[:80], "kasten": [links + round(k[0] * dpr), oben + round(k[1] * dpr), links + round(k[2] * dpr), oben + round(k[3] * dpr)], **({"plan": plan} if plan else {}), **({"bei": [links, oben]} if d.get("drueben") is True else {})}


def lies_hinueber(text: str) -> dict | None:
    """Er zieht die Figur oder eine Tafel über die Kante: was, und wo die Maus ist (echte Pixel), als Klick fürs Hauptprogramm."""
    try:
        d = json.loads(text)
        was, bei = d["was"], d["bei"]
    except (ValueError, TypeError, KeyError):
        return None
    return {"was": "hinueber", "id": was, "bei": [round(v) for v in bei]} if was in ("figur", "tafel") and isinstance(bei, list) and len(bei) == 2 and all(map(_zahl, bei)) else None


def lies_einteilung(text: str) -> dict | None:
    try:
        nr = json.loads(text)["nr"]
    except (ValueError, TypeError, KeyError):
        return None
    return {"was": "einteilen", "id": nr[:80]} if isinstance(nr, str) else None


class Fang:
    """Hört die linke Maustaste mit, solange es einen Grund gibt. ereignis ist reine Logik; Windows steht nur in _schleife. melde(wie, flaeche): "unten", "klick" (auf
    demselben Knopf losgelassen), "los" (daneben), "blind" und "sieht". Kommt aus dem Faden des Fangs und muss sofort zurückkehren: So lange steht die Maus."""
    RUNTER, HOCH, BEWEGT = 0x0201, 0x0202, 0x0200
    GILT_S, HAELT_S = 1.2, 5.0  # so lange gilt eine Meldung der Seite (sie kommt alle 0.3 s neu); und so lange danach noch ein gedrückter Knopf
    NAH = 160  # echte Pixel: ab hier hört er mit
    DOPPEL_S, DOPPEL_PX = 0.4, 14  # der zweite Klick eines Doppelklicks: gehört noch zum ersten, tut aber nichts
    RUHT_S = 1.5  # ging das Ja unter der ruhenden Maus auf oder klickte er dort eben noch ins Fenster darunter: So lange gilt sein nächster Klick noch dem Fenster, ausser er bewegt sie
    FREMD_S = 0.7  # so lange nach einer eingespielten Mausbewegung ist ein Ja kein Ja: Dann hat ihm jemand die Maus auf den Knopf gestellt
    BLIND_NACH, WIEDER_S = 5, 3.0  # so viele Blicke, bei denen sich die Maus bewegt und der Fang nichts sieht (Fenster mit mehr Rechten); dann Pause

    def __init__(self, melde, w=None, uhr=time.monotonic, verdeckt=lambda x, y: False):
        """verdeckt(x, y): Liegt dort ein Menü oder ein Fenster über der Bühne? Dann sieht er das und meint das."""
        self.melde, self.w, self.uhr, self.verdeckt = melde, w, uhr, verdeckt
        self.flaechen: tuple[Flaeche, ...] = ()
        self._immer, self._um = False, -1e9
        self._unten: Flaeche | None = None
        self._zuletzt, self._fremd = (-1e9, 0, 0), -1e9  # der letzte Klick auf einen Knopf; die letzte eingespielte Bewegung
        self._ja, self._ruht = [], (0, 0, -1e9)  # welches Ja gerade dasteht; wo die Maus dabei ruht, und bis wann ein Klick dort nicht ihm gilt
        self._lauf: object | None = None  # solange er mithört; ein neuer Lauf löst den alten ab
        self._ort, self._gesehen, self._stumm, self.blind, self._wieder_ab = None, 0, 0, False, -1e9
        self._blick_bei = 0

    # -- von der Bühne (Faden von Qt) --
    def setze(self, flaechen, immer: bool = False) -> None:
        self.flaechen, self._immer, self._um = tuple(flaechen), immer, self.uhr()
        ja = [f for f in self.flaechen if f.tue["was"] in ZUSTIMMEN]
        if self._ort is not None and any(f.tue not in self._ja and f.trifft(*self._ort) for f in ja):
            self._ruht = (*self._ort, self._um + self.RUHT_S)
        self._ja = [f.tue for f in ja]

    def haelt(self) -> bool:
        """Hält er gerade einen Knopf, die Figur oder eine Tafel? Dann sieht die Bühne öfter nach der Maus."""
        return self._unten is not None

    def _soll(self) -> bool:
        if self._unten is not None:  # ein Klick gehört ihm bis zum Loslassen, sonst sähe das Fenster darunter nur das halbe
            return self.uhr() - self._um < self.HAELT_S
        if not self.flaechen or self.uhr() - self._um > self.GILT_S or self._ort is None:
            return False
        return self._immer or any(f.weit(*self._ort) <= self.NAH for f in self.flaechen)

    def blick(self, ort: tuple[int, int], zu_sehen: bool = True) -> None:
        """Alle paar Hundertstelsekunden: wo die Maus ist, und ob man ihren Zeiger sieht. In einem Spiel oder unter dem Finger ist sie da und doch nicht gemeint."""
        bewegt, self._ort = ort != self._ort, ort
        soll = (zu_sehen or self._unten is not None) and self._soll()
        if not soll:
            self.halt()
        elif self._lauf is None:
            if self.uhr() >= self._wieder_ab:
                self._stumm, self._blick_bei = 0, self._gesehen
                self._starte()
        else:
            self._stumm = self._stumm + 1 if bewegt and self._gesehen == self._blick_bei else 0 if self._gesehen != self._blick_bei else self._stumm
            self._blick_bei = self._gesehen
            if self._stumm >= self.BLIND_NACH:
                self._erblinde()

    def _erblinde(self) -> None:
        self._wieder_ab = self.uhr() + self.WIEDER_S
        self.halt()
        if not self.blind:
            self.blind = True
            self.melde("blind", None)

    def halt(self) -> None:
        self._lauf, f, self._unten = None, self._unten, None  # die Schleife sieht es nach dem nächsten Ereignis oder ihrer Uhr und nimmt den Fang weg
        if f is not None:  # sonst hinge die Figur weiter an der Maus
            self.melde("los", f)

    # -- aus dem Fang --
    def ereignis(self, nachricht: int, x: int, y: int, echt: bool) -> bool:
        """True: Der Klick gehört Morph und erreicht kein Fenster. echt: aus der Maus, nicht von einem Programm eingespielt."""
        jetzt = self.uhr()
        self._gesehen += 1
        if self.blind:
            self.blind = False
            self.melde("sieht", None)
        if not echt:  # Morphs eigene Hand oder ein anderes Programm: nie ein Knopfdruck
            self._fremd = jetzt
            return False
        if nachricht == self.HOCH:
            f, self._unten = self._unten, None
            if f is None:
                return False
            hier = next((g for g in self.flaechen if g.tue == f.tue), f)  # die Figur kann inzwischen mit der Maus mitgegangen sein
            if f.tue["was"]:  # nicht nach dem geschluckten zweiten Klick: Sonst käme beim zügigen Weiterklicken keiner mehr an
                self._zuletzt = (jetzt, x, y)
            self.melde("klick" if hier.trifft(x, y) and not (f.tue["was"] in ZUSTIMMEN and jetzt - self._fremd < self.FREMD_S) else "los", f)
            return True
        if nachricht != self.RUNTER:
            return False  # Bewegungen gehen immer durch, sonst stünde der Zeiger
        um, zx, zy = self._zuletzt
        if jetzt - um < self.DOPPEL_S and max(abs(x - zx), abs(y - zy)) <= self.DOPPEL_PX:
            self._unten = Flaeche({"was": ""}, (0, 0, 1, 1))
            return True
        if jetzt - self._um > self.GILT_S:
            return False
        f = next((f for f in self.flaechen if f.trifft(x, y)), None)
        if f is None or self.verdeckt(x, y):
            return False
        if jetzt < f.ab or f.tue["was"] in ZUSTIMMEN and self._ruht[:2] == (x, y) and jetzt < self._ruht[2]:
            self._ruht = (x, y, jetzt + self.RUHT_S)  # er klickt im Takt an derselben Stelle weiter
            return False
        self._unten = f
        self.melde("unten", f)
        return True

    # -- Windows --
    def _starte(self) -> None:
        lauf = self._lauf = object()
        threading.Thread(target=self._schleife, args=(lauf,), daemon=True).start()

    def _schleife(self, lauf) -> None:
        """Ein Fang braucht einen eigenen Faden mit Nachrichtenschleife. Alle 0.2 s sieht er selbst nach, ob es ihn noch braucht: auch wenn Qt gerade hängt."""
        w = self.w
        if w is None:
            return
        u = w.user32
        try:
            u.SetTimer.restype, u.SetTimer.argtypes = C.c_size_t, [C.c_void_p, C.c_size_t, C.c_uint, C.c_void_p]
            u.KillTimer.restype, u.KillTimer.argtypes = C.c_int, [C.c_void_p, C.c_size_t]

            def rueckruf(code, wparam, lparam):
                if code == 0 and self._lauf is lauf:
                    try:
                        i = C.cast(lparam, C.POINTER(w.MSLLHOOKSTRUCT)).contents
                        if self.ereignis(wparam, i.pt.x, i.pt.y, not i.flags & 3):  # LLMHF_INJECTED, LLMHF_LOWER_IL_INJECTED
                            return 1
                    except Exception:  # noqa: BLE001  im Zweifel geht der Klick durch
                        pass
                return u.CallNextHookEx(None, code, wparam, lparam)
            proc = w.HOOKPROC(rueckruf)  # Verweis halten, sonst räumt Python ihn weg
            griff = u.SetWindowsHookExW(14, proc, w.kernel32.GetModuleHandleW(None), 0)
        except (AttributeError, OSError):
            griff = None
        if not griff:  # Windows oder ein Schutzprogramm lässt es nicht zu: Dann gibt es keine Knöpfe, alles andere geht
            if self._lauf is lauf:
                self._erblinde()
            return
        uhr = u.SetTimer(None, 0, 200, None)
        try:
            msg = w.MSG()
            while self._lauf is lauf and self._soll() and u.GetMessageW(C.byref(msg), None, 0, 0) > 0:
                pass
        finally:
            u.UnhookWindowsHookEx(griff)
            u.KillTimer(None, uhr)
            if self._lauf is lauf:
                self._lauf = None


class Fangprobe:
    """Für "Prüf dich": ein Knopf auf Probe, unsichtbar und nur für ein paar Sekunden. Morph klickt selbst darauf: Der Fang muss es sehen, der Klick muss trotzdem durchgehen
    und darf nichts auslösen. Ein echter Klick lässt sich nicht nachmachen, das ist ja der Sinn."""
    DAUER_S = 3.0

    def __init__(self, w, x: int, y: int):
        self.gemeldet: list[str] = []
        self.fang = Fang(lambda wie, f: self.gemeldet.append(wie), w)
        self.fang.GILT_S = self.DAUER_S
        self.fang.setze([Flaeche({"was": "ja", "karte": 0}, (x - 20, y - 20, x + 20, y + 20))], immer=True)
        self.fang.blick((x, y))

    def stand(self) -> dict:
        return {"hoert": self.fang._lauf is not None and "blind" not in self.gemeldet, "sah": self.fang._gesehen, "gemeldet": [g for g in self.gemeldet if g not in ("blind", "sieht")]}


def halte_durchklickbar(user32, hwnd: int) -> str:
    """Die Bühne liegt über dem ganzen Bildschirm: Nähme sie einmal die Maus an, wäre der PC nicht mehr zu bedienen. Fehlt ihr die Eigenschaft (Qt baute das Fenster neu,
    ein fremdes Programm stellte es um), bekommt sie sie wieder. Gibt "", "wieder" oder "nein" (Windows nimmt es nicht an: Dann muss sie weg)."""
    lesen, schreiben, setze_pos = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW, user32.SetWindowPos
    lesen.restype, lesen.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int]
    schreiben.restype, schreiben.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int, C.c_ssize_t]
    GWL_EXSTYLE, DURCH = -20, 0x20 | 0x80000  # WS_EX_TRANSPARENT, WS_EX_LAYERED: Nur mit beiden geht der Klick durch
    stil = lesen(hwnd, GWL_EXSTYLE)
    if not stil or stil & DURCH == DURCH:  # 0: Das Fenster gibt es noch nicht
        return ""
    schreiben(hwnd, GWL_EXSTYLE, stil | DURCH | 0x08000000)  # WS_EX_NOACTIVATE
    setze_pos(hwnd, None, 0, 0, 0, 0, 0x0037)  # NOSIZE, NOMOVE, NOZORDER, NOACTIVATE, FRAMECHANGED: gilt sofort
    return "wieder" if lesen(hwnd, GWL_EXSTYLE) & DURCH == DURCH else "nein"


def liegt_darueber(w, hwnd: int, x: int, y: int) -> bool:
    """Gehörte der Klick einem Fenster, das über der Bühne liegt (Menü, Startmenü, Taskmanager "immer im Vordergrund")? Dann verdeckt es den Knopf. Gesucht wird unter der
    Bühne: Was dort nicht zu finden ist, liegt darüber."""
    u = w.user32
    u.GetWindow.restype, u.GetWindow.argtypes = C.c_void_p, [C.c_void_p, C.c_uint]
    ziel = w.wurzel(u.WindowFromPoint(w.POINT(x, y)))
    if not ziel:
        return False
    unter = hwnd
    for _ in range(2000):
        unter = u.GetWindow(unter, 2)  # GW_HWNDNEXT
        if not unter:
            return True
        if unter == ziel:
            return False
    return True


def zeiger_zu_sehen(user32) -> bool:
    """Sieht man den Mauszeiger? Nicht in einem Spiel, das ihn versteckt, und nicht unter Finger oder Stift. Sagt Windows nichts, gilt: nein."""
    from .zeiger import _Zeiger
    try:
        z = _Zeiger(cbSize=C.sizeof(_Zeiger))
        return bool(user32.GetCursorInfo(C.byref(z))) and z.flags == 1
    except (OSError, AttributeError):
        return False


# -- Eintippen ------------------------------------------------------------------------------------------------------------------------------------------------------
def farben(ton: str) -> dict[str, str]:
    """Grund, Schrift und blasse Schrift des Eingabefelds, deckend: aus buehne.css, damit das Aussehen an einer Stelle steht."""
    css = re.sub(r"/\*.*?\*/", "", (Path(__file__).parent / "web" / "buehne.css").read_text(encoding="utf-8"), flags=re.S)

    def block(kopf: str) -> dict[str, str]:
        rest = css[css.index(kopf) + len(kopf):]
        return dict(re.findall(r"--([\w-]+):([^;]+);", rest[:rest.index("\n}")]))
    werte = block(":root{") | (block(':root[data-tafel="hell"]{') if ton == "hell" else {})

    def rgb(w: str) -> tuple[list[float], float]:
        if w.startswith("#"):
            w = w[1:] if len(w) == 7 else "".join(c * 2 for c in w[1:])
            return [int(w[i:i + 2], 16) for i in (0, 2, 4)], 1.0
        z = [float(x) for x in re.search(r"\(([^)]+)\)", w)[1].split(",")]
        return z[:3], z[3]
    grund = rgb(werte["grund-hoch"])[0]

    def deckend(name: str) -> str:
        c, a = rgb(werte[name])
        return "#" + "".join(f"{round(x * a + g * (1 - a)):02x}" for x, g in zip(c, grund))
    return {"grund": deckend("grund-hoch"), "tinte": deckend("tinte"), "matt": deckend("matt"), "mint": deckend("mint")}


class _Quelle(C.Structure):  # INPUT_MESSAGE_SOURCE
    _fields_ = [("geraet", C.c_uint32), ("von", C.c_uint32)]


def eingespielt(user32) -> bool:
    """Kam die Taste, die dieses Fenster gerade bekommt, von einem Programm (IMO_INJECTED) statt von der Tastatur?"""
    try:
        q = _Quelle()
        return bool(user32.GetCurrentInputMessageSource(C.byref(q))) and q.von == 2
    except (AttributeError, OSError):
        return False


def baue_eingabe(w, melde):
    """Das Feld zum Eintippen: das einzige Fenster von Morph, das den Fokus nimmt, und es gibt ihn dem Programm davor zurück. Die runde Zeile darum zeichnet die Bühne
    (bedienung.css, #platte). melde(art, **felder) schreibt ans Hauptprogramm. w: das Modul windows, None anderswo."""
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QLineEdit

    def hole(hwnd: int) -> bool:
        """Dieses Fenster nach vorn. Steht vorn eines mit mehr Rechten, lehnt Windows ab, manchmal mit einem Fehler (windows._sende)."""
        try:
            return w.nach_vorn(hwnd)
        except OSError:
            return False

    class Eingabe(QLineEdit):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Dirigent Eingabe")
            self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
            self.setMaxLength(4000)
            self.offen, self.davor, self.fremd, self.schluss, self.kasten, self.satz = False, 0, False, 0.0, None, None
            self.returnPressed.connect(self.ab)

        def auf(self, kasten, ton: str, hinweis: str, schrift: float = 1.0) -> None:
            f = farben(ton)
            self.setStyleSheet(f"QLineEdit{{background:{f['grund']};color:{f['tinte']};border:none;padding:0;font-family:'Segoe UI Variable Text','Segoe UI';font-size:{round(15 * schrift)}px;"
                               f"selection-background-color:{f['mint']};selection-color:{f['grund']}}}")
            self.setPlaceholderText(hinweis)
            if w is not None:
                hwnd, davor = int(self.winId()), w.user32.GetForegroundWindow()
                self.davor = davor if davor != hwnd else self.davor
            self.show()
            self.kasten = None
            self.lege(kasten)
            vorn = w is None or hole(hwnd)
            self.activateWindow()
            self.setFocus()
            if not vorn and w.user32.GetForegroundWindow() != hwnd:  # sonst ginge jeder Buchstabe samt Enter ins Programm davor. Mit einem halben Satz darin bleibt es stehen
                if not self.offen:
                    self.hide()
                melde("eingabe", offen=False, verwehrt=True)
                return
            if not self.offen:
                self.offen = True
                melde("eingabe", offen=True)

        def lege(self, kasten) -> None:
            """In echten Pixeln, genau in seine Fläche auf der Bühne, zuoberst."""
            if kasten == self.kasten:
                return
            self.kasten, (l, o, r, u) = kasten, kasten
            if w is None:
                self.setGeometry(l, o, r - l, u - o)
                return
            for _ in range(2):  # zweimal: Kommt es auf einen Bildschirm mit anderer Skalierung, rechnet Qt die Grösse beim ersten Mal um
                w.user32.SetWindowPos(int(self.winId()), w.H(-1), l, o, r - l, u - o, 0x0050)  # NOACTIVATE, SHOWWINDOW

        def ab(self) -> None:
            if self.offen:
                self.satz = {"text": self.text().strip(), "eingespielt": self.fremd}
                self.zu()

        def zu(self) -> None:
            """Erst wenn Enter oder Escape wieder oben ist: Sonst bekäme das Programm davor die gehaltene Taste und schickte vielleicht seinen eigenen Entwurf ab."""
            if not self.offen:
                return
            self.offen, self.fremd = False, False
            self.clear()
            self.schluss = time.monotonic() + 1.5
            self._los()

        def _los(self) -> None:
            if self.offen:  # inzwischen wieder geöffnet
                return
            if w is not None and time.monotonic() < self.schluss and any(w.user32.GetAsyncKeyState(vk) & 0x8000 for vk in (13, 27)):
                QTimer.singleShot(15, self._los)
                return
            if w is not None and self.davor and w.user32.GetForegroundWindow() == int(self.winId()):  # klickte er inzwischen woanders hin, bleibt er dort
                hole(self.davor)
            self.hide()
            melde("eingabe", offen=False)
            satz, self.satz = self.satz, None
            if satz and satz["text"]:  # erst jetzt: Morph sieht als Erstes nach, welches Programm vorn ist
                melde("getippt", **satz)

        def keyPressEvent(self, e):  # noqa: N802 (Qt-Name)
            if e.key() == Qt.Key_Escape:
                self.zu()
            else:
                super().keyPressEvent(e)

        def closeEvent(self, e):  # noqa: N802  (Alt+F4)
            e.ignore()
            self.zu()

        def focusOutEvent(self, e):  # noqa: N802
            super().focusOutEvent(e)
            if e.reason() == Qt.PopupFocusReason:  # sein eigenes Menü geht auf (Rechtsklick, Einfügen): Er ist noch hier
                return
            if self.offen and not self.text():  # leer und weggeklickt: weg damit. Mit Text bleibt es stehen
                self.zu()
            elif self.offen:
                melde("eingabe", offen=False)  # er arbeitet woanders weiter: Morph muss nicht warten

        def focusInEvent(self, e):  # noqa: N802
            super().focusInEvent(e)
            if self.offen:
                melde("eingabe", offen=True)

        def nativeEvent(self, art, nachricht):  # noqa: N802
            if w is not None:
                try:
                    if w.MSG.from_address(int(nachricht)).message in (0x0100, 0x0102) and eingespielt(w.user32):  # WM_KEYDOWN, WM_CHAR
                        self.fremd = True
                except (TypeError, ValueError, AttributeError):
                    pass
            return False, 0
    return Eingabe()


# -- Im Hauptprogramm ----------------------------------------------------------------------------------------------------------------------------------------------
def lies_zeile(zeile: str) -> dict | None:
    """Ein Klick, ein getippter Satz oder ob das Eingabefeld offen ist; None für jede andere Zeile der Bühne."""
    try:
        d = json.loads(zeile)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict):
        return None
    if d.get("art") == "klick":
        sauber = _sauber(d)
        return sauber and {"art": "klick", **sauber}
    if d.get("art") == "eingabe" and isinstance(d.get("offen"), bool):
        return {"art": "eingabe", "offen": d["offen"], **({"verwehrt": True} if d.get("verwehrt") is True else {})}
    if d.get("art") == "getippt" and isinstance(d.get("text"), str) and d["text"].strip():
        return {"art": "getippt", "text": d["text"].strip()[:4000], "eingespielt": d.get("eingespielt") is True}
    return None


def knoepfe(karte: dict) -> dict[str, str]:
    """Was auf den Knöpfen einer Karte steht. Wartet sie auf ein Ja, heisst es, was es tut: "Senden", "Löschen". Läuft sie von selbst ab, gibt es nur das Nein. Ist sie unwichtig (wichtig.py), kommt
    "Nicht mehr fragen" dazu: Ja, und solche Karten gibt es danach keine mehr."""
    dazu = {"nichtmehr": T("bedien.nichtmehr")} if karte.get("unwichtig") else {}
    if karte.get("sekunden") or karte.get("hinweis") == T("karte.hoert_zu"):
        return {"nein": T("bedien.abbrechen"), **dazu}
    art = next((k.removeprefix("karte.frage.") for k in TEXTE if k.startswith("karte.frage.") and re.fullmatch(re.escape(T(k)).replace(re.escape("{name}"), ".+"), str(karte.get("aktion")), re.S)), "")
    return {"ja": T(f"bedien.ja.{art}") if f"bedien.ja.{art}" in TEXTE else T("bedien.ja"), "nein": T("bedien.nein"), **dazu}


def kuerzel(karte: dict) -> dict:
    """Was klein auf den Knöpfen steht ("zweimal ⇧", "Esc"), und der eine Satz, der darunter genügt: Wie man zustimmt und verwirft, sagen schon die Knöpfe. Was der Hinweis
    sonst noch sagt (warum ein Ja nicht zählte), bleibt stehen, und ein anderer Hinweis ganz."""
    kurz, hinweis = {"nein": T("bedien.kurz.esc")}, str(karte.get("hinweis") or "")
    for name in (n for t in karte.get("tasten") or [] for n in (str(t), f"the {t}")):
        for k in ("karte.hinweis", "karte.hinweis_leicht", "karte.hinweis_stimme"):
            if (satz := (s := T(k, taste=name))[:1].upper() + s[1:]) not in hinweis:
                continue
            zeichen = next((T(f"bedien.taste.{t}") for t in ("rshift", "rctrl", "ralt", "insert", "scrolllock", "pause") if T(f"taste.{t}") in name), name.removeprefix("the "))
            statt = T("bedien.sagen") if k == "karte.hinweis_stimme" else T("bedien.aendern", taste=name if name.startswith("the ") else name[:1].upper() + name[1:])
            return {"kurz": kurz | {"ja": T("bedien.kurz.zweimal", taste=zeichen)}, "hinweis_kurz": hinweis.replace(satz, statt)}
    return {"kurz": kurz}


def groesse(werte: dict) -> dict[str, float | bool]:
    """[buehne] figur und schrift: wie gross die Figur ist und die Schrift auf Karte, Satz, Zettel und Hinweisen. Steht Unsinn in der Datei, gilt die gewöhnliche. klein: Hat er nichts zu tun, macht er sich
    klein am Rand. stamm: Sie hat einen festen Platz unten in der Mitte und kehrt immer dorthin zurück. Aurora hat ihn immer."""
    teil = werte.get("buehne")
    an = {n: True for k, n in (("klein", "klein"), ("stammplatz", "stamm")) if isinstance(teil, dict) and teil.get(k) is True}
    return {k: konfigmodul.groesse(werte, k) for k in ("figur", "schrift")} | an | ({"stamm": True} if konfigmodul.skin(werte)["wer"] == "aurora" else {})


class Bedienung:
    """Was ein Klick bewirkt, was die Figur über das Zuhören zeigt, wie gross sie ist und wo sie wohnt. d: das Hauptprogramm."""
    PLATZ = "figur_platz.json"  # im Ordner der Daten: wohin er sie zuletzt gezogen hat
    HEIM = "figur_heim.json"  # dazu: "auf", der Bildschirm (Ecke), auf dem das war; "heim", der, auf dem sie wohnt; "stamm", ob es der Stammplatz ist; "davor", wo sie wohnte, bevor es den gab
    TIPPT_HOECHSTENS_S = 180.0  # länger wartet Morph nicht auf ein offenes Eingabefeld

    def __init__(self, d):
        self.d, self._post, self._faden = d, queue.Queue(), None
        self._tippt_seit: float | None = None
        self._stumm = False  # hat er das Mikrofon mit der Maus ausgeschaltet?
        self._gezeigt: tuple | None = None
        self._gross: dict | None = None
        self._daheim: dict | None = None  # was in HEIM steht

    # -- Wie gross, und wo --
    def zeige_groesse(self) -> None:
        """Beim Start und bei jedem Blick: Wer in den Einstellungen etwas anklickt, sieht es sofort. Gesendet wird nur eine Änderung."""
        jetzt = groesse(getattr(getattr(self.d, "k", None), "werte", None) or {})
        if self._gross is None:
            self._gross = {"figur": 1.0, "schrift": 1.0}
            self._stamm_gewechselt(jetzt, True)
            if (wo := self._gemerkt()) is not None:
                self.d.buehne.sende(self._ort(wo))
        if jetzt != self._gross:
            stamm, self._gross = jetzt.get("stamm") != self._gross.get("stamm"), jetzt
            if stamm:
                self._stamm_gewechselt(jetzt)
            self.d.buehne.sende({"art": "bedienung", **jetzt})

    def _stamm_gewechselt(self, jetzt: dict, start: bool = False) -> None:
        """Eben eingeschaltet, beginnt der Stammplatz unten in der Mitte, auch wenn sie davor anderswo lag. Zieht er sie danach weg, ist dort der neue. Schaltet er ihn aus, wohnt sie wieder, wo sie davor wohnte."""
        an = jetzt.get("stamm", False)
        if an == self._heimat().get("stamm", False):
            return
        war, auf, davor = self._gemerkt(), self._heimat().get("auf"), self._heimat().get("davor")
        wo, dort = (None, None) if an else davor or (war, auf)
        self._merke_heimat(stamm=an, auf=dort, davor=(war, auf) if an and war else None)
        if wo != war:
            (datenordner() / self.PLATZ).write_text(json.dumps(wo), encoding="utf-8")
            if not start:
                self.d.buehne.sende(self._ort(wo))
        if hasattr(w := getattr(self.d, "werkzeuge", None), "buehne_nochmal"):
            w.buehne_nochmal()  # sie erfährt, wie hoch die Taskleiste ist

    def _heimat(self) -> dict:
        if self._daheim is None:
            try:
                d = json.loads((datenordner() / self.HEIM).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                d = None
            d = d if isinstance(d, dict) else {}
            ecke = lambda v: tuple(v) if isinstance(v, list) and len(v) == 2 and all(isinstance(z, int) and not isinstance(z, bool) for z in v) else None  # noqa: E731
            self._daheim = {k: v for k in ("auf", "heim") if (v := ecke(d.get(k)))} | {"stamm": d.get("stamm") is True}
            if isinstance(v := d.get("davor"), list) and len(v) == 2 and (wo := _anteile(v[0])):
                self._daheim["davor"] = (wo, ecke(v[1]))
        return self._daheim

    def _merke_heimat(self, **neu) -> None:
        self._daheim = {k: v for k, v in (self._heimat() | neu).items() if v is not None}
        (datenordner() / self.HEIM).write_text(json.dumps(self._daheim), encoding="utf-8")

    def heim(self) -> tuple | None:
        """Der Bildschirm, auf dem sie wohnt (seine Ecke), weil er sie dorthin zog."""
        return self._heimat().get("heim")

    def wohnt(self, ecke: tuple | None) -> None:
        self._merke_heimat(heim=ecke)

    def selbst_gewaehlt(self, ecke: tuple) -> bool:
        """Steht sie auf diesem Bildschirm dort, wo er sie haben will? Dann sucht sie sich nichts anderes, was auch immer darunter liegt. Auf einem anderen gilt der Platz nur, solange er nichts verdeckt."""
        h = self._heimat()
        return h["auf"] == ecke if "auf" in h else h.get("stamm", False) or self._gemerkt() is not None

    def _ort(self, wo: list[float]) -> dict:
        return {"art": "platz", "wo": wo, **({"auf": list(auf)} if (auf := self._heimat().get("auf")) else {})}

    def _gemerkt(self) -> list[float] | None:
        try:
            return _anteile(json.loads((datenordner() / self.PLATZ).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None

    def _figur_weg(self, k: dict) -> None:
        """Das Kreuz an ihm: "Geh weg", nur geklickt. Es ist kein Stopp, aber ab jetzt ist er still, bis man ihn ruft (weggehen.Stille)."""
        self.d.geh("weg", klick=True)

    def _hervor(self, k: dict) -> None:
        """Ein Klick auf die Kuppe, das Stück, das an der Kante von ihm herausschaut: Er ist zurückgerufen. Zieht er ihn daran heraus, kommt stattdessen "platz"."""
        if self.d.werkzeuge.weggeschickt():
            self.d.geh("her")

    def _platz(self, k: dict) -> None:
        """Er hat sie weggezogen: Dort wohnt sie jetzt, auch nach einem Neustart, und muss sie auf einen anderen Bildschirm, dort an derselben Stelle. Holt er sie aus der Ecke, in die er sie schickte, ist sie zurück."""
        if (wo := _anteile(k.get("wo"))) is not None:
            if (stille := getattr(self.d, "stille", None)) is not None:
                stille.ende()
            if k.get("auf"):  # auf der zweiten Bühne, die nur steht, solange er übt (reflexkarte.py): Seine eigene bleibt, wo sie ist
                self._merke_heimat(auf=tuple(k["auf"]))
            elif hasattr(w := getattr(self.d, "werkzeuge", None), "figur_gelegt"):
                w.figur_gelegt()
                self._merke_heimat(auf=tuple(w._liegt[:2]) if w._liegt is not None and len(w._alle()) > 1 else None)  # gibt es nur einen, gilt der Platz überall
            if konfigmodul.skin(getattr(getattr(self.d, "k", None), "werte", None))["wer"] == "aurora":  # sie wohnt immer unten in der Mitte, neu ist höchstens der Bildschirm
                return
            self.d.buehne.sende(self._ort(wo))  # merkt es sich für den Fall, dass sie neu starten muss
            (datenordner() / self.PLATZ).write_text(json.dumps(wo), encoding="utf-8")

    def _hinueber(self, k: dict) -> None:
        if k.get("bei"):
            self.d.werkzeuge.hinueber(*k["bei"], k.get("id") == "tafel")

    # -- Klicks --
    def nimm(self, k: dict) -> None:
        """Aus dem Leser der Bühne: Karte und Halt sofort, alles andere der Reihe nach in einem eigenen Faden."""
        d, was = self.d, k.get("was", k["art"])
        if k["art"] == "eingabe":
            self._tippt_seit = time.monotonic() if k["offen"] else None
            if k.get("verwehrt"):
                d.protokoll.schreibe("eingabe_verwehrt")
                d.blase(T("bedien.kein_fokus"), rot=True)
            return
        gilt = None
        if was in ("ja", "nein"):
            def entscheidet():
                if (tut := getattr(d.buehne, "karte_tut", None)) is not None:  # eine blosse Frage, keine Freigabe
                    threading.Thread(target=tut, args=(was,), daemon=True).start()
                else:
                    d.freigabe_post.put(("abschicken" if was == "ja" else "nein", True, 0.0))  # wie mit gehaltener Taste gesagt
            gilt = d.buehne.bei_karte(k.get("karte"), entscheidet)
        elif was == "nichtmehr":  # zuerst sein Ja zu genau dieser Karte; stand sie nicht mehr da, bleibt auch die Einstellung, wie sie war
            def nicht_mehr():
                d.freigabe.gleich = True
                d.freigabe_post.put(("abschicken", True, 0.0))
            if gilt := d.buehne.bei_karte(k.get("karte"), nicht_mehr):
                d.nicht_mehr_fragen()
        elif was == "posten":  # ein Eintrag auf der Sammelkarte: heraus, oder wieder hinein. In derselben Post wie sein Ja, so bleibt die Reihenfolge, in der er klickte
            from .sammelkarte import KLICK
            gilt = d.buehne.bei_karte(k.get("karte"), lambda: d.freigabe_post.put((KLICK + str(k.get("id") or ""), True, 0.0)))
        elif was == "halt":
            threading.Thread(target=d.stopptaste, daemon=True).start()
        else:
            self._post.put(k)
            if self._faden is None or not self._faden.is_alive():
                self._faden = threading.Thread(target=self._reihe, daemon=True)
                self._faden.start()
        if was != "einteilen":  # das fragt die Bühne von selbst, sobald die Maus auf einer Tafel ist
            d.protokoll.schreibe("klick", was=was, **({"gilt": gilt} if gilt is not None else {}))

    def _reihe(self) -> None:
        while True:
            k = self._post.get()
            try:
                getattr(self, "_" + k.get("was", k["art"]), lambda k: None)(k)
            except Exception as e:  # noqa: BLE001
                self.d.protokoll.schreibe("fehler_klick", was=k.get("was", k["art"]), grund=repr(e)[:200])

    def tippt(self) -> bool:
        """Schreibt der Nutzer gerade ins Eingabefeld? Dann fasst Morph weder Maus noch Tastatur an."""
        return self._tippt_seit is not None and time.monotonic() - self._tippt_seit < self.TIPPT_HOECHSTENS_S

    def buehne_neu(self) -> None:
        self._tippt_seit = self._gezeigt = None

    def _getippt(self, k: dict) -> None:
        d = self.d
        if k["eingespielt"] and d.beschaeftigt():  # nicht seine Tastatur, und Morph arbeitet: Vielleicht tippte er selbst hinein
            d.blase(T("bedien.eingespielt"), rot=True)
            return
        d.satz(k["text"], True)

    def _mikro(self, k: dict) -> None:
        """Ein Klick schaltet aus, der nächste wieder ein, wie im Fenster: auf das, was unter "Worauf er hört" steht, nie darüber hinaus."""
        d = self.d
        if d.ohr is None:
            d.blase(T("mikrofon.keines"))
        elif self._hoert() != "aus":
            self.mikro_aus()
            d.blase(T("bedien.mikro.aus", taste=d.freigabe.tastenname))
        else:
            d.figur.schlafen(False)
            if not self._nur_taste():
                d.ohr.zuhoeren.set()
            d.blase(T("bedien.mikro.taste", taste=d.freigabe.tastenname) if self._nur_taste() else T("bedien.mikro.immer") if d.immer() or getattr(d, "frei", lambda: False)() else T("bedien.mikro.an", weck=d.weckname()))

    def mikro_aus(self) -> None:
        """Mit der Maus ausgeschaltet, an der Figur oder in der App."""
        if getattr(self.d, "ohr", None) is not None:
            self.d.ohr.zuhoeren.clear()
        self.d.figur.schlafen(True)
        self._stumm = True  # sonst weckte ihn schon ein getippter Satz

    def stumm(self) -> bool:
        """Mit der Maus ausgeschaltet bleibt aus, auch wenn er danach etwas tippt oder die Sprechtaste hält. Nach "Schlaf" weckt ihn die Taste wie bisher."""
        self._stumm = self._stumm and bool(self.d.figur.schlaeft)  # "Wach auf" oder "Hör immer zu" hebt es auf
        return self._stumm

    def _einstellungen(self, k: dict) -> None:
        if leitung.app_da():
            leitung.sende("einstellungen")  # das Menü geht gleich bei der Maus auf (app._zeile)
        else:  # nach "Neue Fassung holen" läuft in der Taskleiste noch die alte App: Sie hielte den Ruf für einen Fehler
            self.d.antwort(T("app.alt" if os.environ.get("DIRIGENT_APP_PID", "").isdigit() else "eigene.ohne_app"))

    def _tafel(self, k: dict) -> None:
        w, nrn = self.d.werkzeuge, k.get("nrn") or []
        if w.erklaert and any(f.get("lektion") for _, _, f in w.zeichnungen if f.get("nr") in nrn):
            self.d.verstummen()  # wer die Tafel schliesst, will auch die Erklärung nicht mehr hören
        w._nimm([f for _, _, f in list(w.zeichnungen) if f.get("nr") in nrn])
        self.d.buehne.sende({"art": "wischen", "nrn": nrn})  # auch was nur noch die Bühne kennt

    def _gelegt(self, k: dict) -> None:
        if k.get("id") and k.get("kasten") and k.get("bei"):  # auf einem anderen Bildschirm losgelassen (seine Ecke)
            self.d.werkzeuge.tafel_drueben(k["id"], k["kasten"], tuple(k["bei"]))
        elif k.get("id") and k.get("kasten"):
            self.d.werkzeuge.tafel_gelegt(k["id"], k["kasten"], *([k["plan"]] if k.get("plan") else []))

    def _einteilen(self, k: dict) -> None:
        if k.get("id"):
            self.d.werkzeuge.tafel_einteilung(k["id"])

    def _marke(self, k: dict) -> None:
        w = self.d.werkzeuge
        if w.fuehrung.an and w.fuehrung.marke == k.get("id"):
            w.fuehrung.hoert("Schluss", True)  # er macht den Schritt nicht mehr mit
        w.marken.nimm([k.get("id")])

    def _zettel(self, k: dict) -> None:
        self.d.zettel.weg(k.get("name", ""))
        self.d.blase(T("zettel.weg"))

    def _blase(self, k: dict) -> None:
        if self.d.mund.spricht.is_set():
            self.d.verstummen()
        self.d.blase("")

    def _zurueck(self, k: dict) -> None:
        """"Rückgängig" neben dem, was die Sammelkarte eben tat: wie gesagt."""
        self.d.satz(T("sammel.zurueck"), True)

    def _schau_zu(self, k: dict) -> None:
        """"Beenden" an der Pille: Er schaut nicht mehr zu. Woran er sonst gerade arbeitet, läuft weiter."""
        if (z := getattr(self.d, "zuschauer", None)) is not None:
            z.ende("klick")

    def _stoppuhr(self, k: dict) -> None:
        self.d.stoppuhr(False)

    def _fertig(self, k: dict) -> None:
        with self.d._satz_sperre:
            self.d._aufnahme_ende()

    # -- Hört er zu? --
    def _nur_taste(self) -> bool:
        """So eingestellt: Dann ist es nichts Besonderes, dass das Mikrofon sonst zu ist."""
        k = getattr(self.d, "k", None)
        return k is not None and not (k["ohr"]["immer_zuhoeren"] or self.d.immer() or getattr(self.d, "frei", lambda: False)())

    def _hoert(self) -> str:
        """name, frei, frei_name (frei, aber gerade in einem Anruf), immer, taste oder aus. Bei "Nur auf die Taste" ist das Mikrofon ohne Taste immer zu: Ob er es ausgeschaltet hat, weiss dann nur die Figur, und dort sieht auch das Fenster nach."""
        if self.d.ohr.zuhoeren.is_set():
            if (g := getattr(self.d, "_gemeint", None)) is not None:
                return "frei_name" if g.nur_name() else "frei"
            return "immer" if getattr(self.d, "hoert_alles", self.d.immer)() else "name"
        return "taste" if self._nur_taste() and not self.d.figur.schlaeft else "aus"

    PLOPP_S = 2.0  # so oft sieht er nach, ob es klingen darf
    _plopp_um, _plopp_an = -1e9, False

    def _plopp(self) -> None:
        """Darf es leise klingen, wenn Aurora heimkommt? Die Bühne weiss es im Voraus: Bis zur Landung wäre keine Zeit zu fragen."""
        if (jetzt := time.monotonic()) - self._plopp_um < self.PLOPP_S:
            return
        self._plopp_um = jetzt
        if (an := self._plopp_darf()) != self._plopp_an:
            self._plopp_an = an
            self.d.buehne.sende({"art": "plopp", "an": an})

    def _plopp_darf(self) -> bool:
        """Nie, wenn er still ist, in einem Anruf, während der Nutzer etwas aufnimmt oder hört. Im Zweifel nein."""
        d, h = self.d, getattr(self.d, "_horcher", None)
        try:
            if not konfigmodul.plopp(d.k) or not d.mund.zeigt_mit or getattr(d, "aufnahme", None) is not None or (d.k.werte.get("buehne") or {}).get("videomodus") is True or d.redet_er():
                return False
            jetzt = time.monotonic()
            return not (d.in_besprechung() or h is not None and (h.anruf() or h.mikrofon_andere(jetzt - 1.0, jetzt) or h.laeuft()[0]))
        except Exception:  # noqa: BLE001
            return False

    def pruefe(self) -> None:
        """Aus der Tastenschleife: was wirklich ist, nie was zuletzt eingestellt wurde. Gesendet wird nur eine Änderung."""
        d, sprache = self.d, grundsprache()
        o = getattr(d, "ohr", None)
        self.zeige_groesse()
        self._plopp()
        wie = "weg" if o is None else "taub" if getattr(o, "taub", lambda: False)() else self._hoert()
        jetzt = (wie, sprache, d.weckname() if wie in ("name", "frei_name") else "", self.stumm())
        if jetzt == self._gezeigt:
            return
        self._gezeigt = jetzt
        d.buehne.sende({"art": "lauscht", "wie": wie, "stumm": jetzt[3], "satz": T(f"bedien.hoert.{wie}", sprache, weck=jetzt[2]),
                        "worte": {k: T(f"bedien.{k}", sprache) for k in ("halt", "tippen", "einstellungen", "fertig", "platzhalter", "zu_tafel", "zu_zettel", "zu_tippen_zu", "zu_figur_weg", "zu_sonst")}
                        | {"klick": T(f"bedien.klick.{wie}", sprache, weck=jetzt[2]) if f"bedien.klick.{wie}" in TEXTE else ""}})
