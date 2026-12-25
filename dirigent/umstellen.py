"""Sich selbst umstellen: Was der Nutzer an ihm anders haben will, in welchen Worten auch immer, findet eine Einstellung, eine Gewohnheit oder kommt auf die Wunschliste (Experiment).

Den grössten Teil gab es schon: feste Sätze (weiche.py), das Werkzeug `einstellung`, Gewohnheiten. Hier kommt dazu, was fehlte:
- jede Einstellung ohne festen Satz (Ruhe vor dem Klick, Sekunden auf den Karten, Untertitel, Grenzen für Geld ...), auch "etwas mehr" und "weniger": was = wert
- zurück: Er merkt sich zu jeder Änderung den Stand davor, gleich ob sie aus einem Satz, von Claude, aus dem Menü oder aus dem Fenster kam (pruefe). "Zurück" holt die letzte Änderung zurück
- Wünsche: Gibt es für etwas noch nichts, sagt er das und schreibt es auf. Die Liste steht im Fenster unter Experimente (wuensche.json, nur auf diesem PC)

Seinen eigenen Programmcode ändert er nie: Es gibt dafür kein Werkzeug, und umgestellt wird nur, was in einstellungen.EINSTELLUNGEN steht. Was ihm mehr erlaubt oder mehr kostet, fragt das
Programm zuerst, auch wenn es nur ein "Zurück" ist. Umgestellt wird wie bisher nach dem Auftrag, durch das Programm, und es sagt, was jetzt anders ist.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from pathlib import Path

from . import einstellungen
from .einstellungen import NACH_ID, Einstellung, FalscherWert, gilt_jetzt
from .konfig import _schreibe_ganz
from .texte import T
from .texte import sprache as jetzt_sprache

TAKT_S, MERKT = 1.0, 20  # so oft sieht er nach, ob sich etwas geändert hat; so viele Änderungen weit geht es zurück
GEMEINT_S = 180.0  # so lange nach einer Änderung meint ein blosses "Zurück" sie, wenn er seither nichts anderes getan hat
WUENSCHE_MAX, WUNSCH_LANG = 60, 160
# Das rührt Claude nie an: technische Namen, bei denen ein falsches Wort ihn stumm oder taub macht, und die Stopp-Taste
NIE = frozenset({"tasten.stopp", "mund.stimme", "mund.piper", "mund.stimme_de", "mund.stimme_en", "ohr.modell", "ohr.mikrofon", "ohr.weckwoerter", "gehirn.lokal_modell", "schwarm.gemini_modell", "schwarm.je_helfer", "ordner.wurzeln",
                 "ohr.name", "nutzer.name", "verbinden.an", "gehirn.weg", "gehirn.konto", "schwarm.weg", "ohr.frei_handeln"})  # die letzten sieben haben ihren eigenen Weg
ZURUECK = re.compile(r"^(?:(?:nein|nee|ne|no|ach|ok|okay|oh|und|jetzt|bitte|please|doch|lieber|dann|das\s+war\s+besser)\s+)*(?:"
                     r"(?:wieder\s+)?zurück(?:\s+(?:damit|bitte))?|(?:mach|stell|nimm|dreh|änder)e?\s+(?:das|es|die\s+änderung|die\s+umstellung)\s+(?:(?:bitte|doch|lieber|mal|sofort|gleich|wieder)\s+)*(?:rückgängig|zurück|wie\s+(?:vorher|vorhin|davor|es\s+war))|"
                     r"(?:(?:mach|stell)e?\s+(?:(?:das|es|ihn)\s+)?)?(?:bitte\s+|wieder\s+|lieber\s+|so\s+)*wie\s+(?:vorher|vorhin|davor|es\s+(?:vorher\s+)?war)|vorher\s+war\s+(?:es\s+)?besser|"
                     r"undo(?:\s+(?:that|it))?|(?:change|put|set|turn|switch)\s+(?:it|that)\s+back|back\s+to\s+(?:how|what)\s+it\s+was|(?:like|as\s+it\s+was)\s+before)(?:\s+(?:bitte|please|wieder))*$")
_MEHR, _WENIGER = re.compile(r"^\W*(?:etwas |viel |a bit |much )?(?:mehr|höher|länger|grösser|schneller|more|higher|longer|\+)\W*$", re.I), re.compile(r"^\W*(?:etwas |viel |a bit |much )?(?:weniger|tiefer|kürzer|kleiner|langsamer|less|lower|shorter|-)\W*$", re.I)
_AN, _AUS = re.compile(r"^(?:an|ein|ja|true|on|yes|1)$", re.I), re.compile(r"^(?:aus|ab|nein|false|off|no|0)$", re.I)
RUND = (0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 5, 8, 10, 15, 20, 30, 40, 60, 80, 100, 120, 150, 200, 300, 400, 600, 800, 1000, 1600, 2400, 3600, 5000, 10000, 20000, 50000, 100000, 200000, 400000, 1000000)  # Stufen für "etwas mehr"


def kann(e: Einstellung) -> bool:
    """Darf Claude diese Einstellung über ihre Kennung setzen?"""
    return e.id not in NIE and e.art != "liste"


def nur_hier() -> list[Einstellung]:
    """Die ohne festen Satz: Nur sie nennt die Beschreibung des Werkzeugs, für alles andere gibt es schon einen."""
    return [e for e in einstellungen.EINSTELLUNGEN if kann(e) and not e.werkzeug and not any(w.satz[0] for w in e.werte)]


def _was_geht(e: Einstellung) -> str:
    if e.art == "zahl":
        return f"{e.grenzen[0]} bis {e.grenzen[1]}"
    if e.art == "schalter":
        return "an, aus"
    if e.id == "ohr.woerter":
        return "ein Wort dazu"
    if e.art == "taste":
        return "f1 bis f24, rshift, rctrl ..."
    return ", ".join(str(w.wert) for w in e.werte)


def beschreibung() -> str:
    """Was in der Beschreibung des Werkzeugs `einstellung` dazukommt."""
    return (" Was keinen Satz in wert hat, stellen Sie mit was = wert um: die Kennung in name, in neu der Wert oder nur mehr oder weniger. Es gibt: "
            + "; ".join(f"{e.id} ({e.name[0]}{'' if e.art == 'schalter' else ', ' + _was_geht(e)})" for e in nur_hier()) +
            " (ohne Angabe: an oder aus). was = zurueck nimmt die letzte Umstellung zurück. was = liste nennt alles samt jetzigem Wert und seine Wünsche. Will er etwas an Ihnen anders und es gibt dafür weder Satz noch Wert noch Gewohnheit (wie Sie "
            "arbeiten, antworten oder ablegen, ist immer eine), dann was = wunsch, sein Wunsch als kurzer Satz in name: Er kommt auf seine Wunschliste, und Sie sagen ehrlich, dass es noch "
            "nicht geht. «Lass das mit dem Licht», «Sei langsamer beim Klicken»: Suchen Sie, was er meint, statt nachzufragen.")


# -- Werte --------------------------------------------------------------------------------------------------------------------------------------
def heisst(e: Einstellung, wert) -> str:
    """Wie dieser Wert für den Nutzer heisst."""
    en = jetzt_sprache() == "en"
    if name := next((w.name[en] for w in e.werte if w.wert == wert and isinstance(w.wert, bool) == isinstance(wert, bool)), ""):
        return name
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)
    return str(wert) if str(wert).strip() else T("umstellen.leer")


def deute(e: Einstellung, neu: str, jetzt):
    """Der gemeinte Wert: "0,8 Sekunden", "aus", "Gross", "mehr". FalscherWert, wenn nichts passt oder es schon am Anschlag ist."""
    t = " ".join(str(neu if neu is not None else "").split())
    richtung = 1 if _MEHR.match(t) else -1 if _WENIGER.match(t) else 0
    if e.art == "zahl":
        if richtung:
            von, bis = e.grenzen
            stufen = [x for x in RUND if von <= x <= bis] + [bis]
            wert = float(str(jetzt).replace(",", "."))
            if e.id == "mund.tempo":
                ziel = round(wert + 0.15 * richtung, 2)
                ziel = min(max(ziel, von), bis)
            else:
                ziel = next((x for x in stufen if x > wert + 1e-9), bis) if richtung > 0 else next((x for x in reversed(stufen) if x < wert - 1e-9), von)
            if abs(ziel - wert) < 1e-9:
                raise FalscherWert(T("umstellen.anschlag", name=e.name[jetzt_sprache() == "en"], wert=heisst(e, jetzt)))
            return einstellungen.geprueft(e, ziel)
        m = re.search(r"-?\d+(?:[.,]\d+)?", t.replace("'", "").replace("’", ""))
        return einstellungen.geprueft(e, m[0] if m else t)
    if e.art == "schalter":
        an = _AN.match(t) or richtung > 0
        if not an and not (_AUS.match(t) or richtung < 0):
            raise FalscherWert(T("kon.app.nein.wert"))
        return bool(an)
    if e.art == "wahl":
        if richtung:
            stelle = next((i for i, w in enumerate(e.werte) if w.wert == jetzt), 0) + richtung
            if not 0 <= stelle < len(e.werte):
                raise FalscherWert(T("umstellen.anschlag", name=e.name[jetzt_sprache() == "en"], wert=heisst(e, jetzt)))
            return e.werte[stelle].wert
        for w in e.werte:
            if t.lower() in (str(w.wert).lower(), w.name[0].lower(), w.name[1].lower()):
                return w.wert
        return einstellungen.geprueft(e, t)
    if e.id == "ohr.woerter":  # Namen, die er richtig schreiben soll: Einer kommt dazu, die anderen bleiben
        da = [x.strip() for x in str(jetzt or "").split(",") if x.strip()]
        return einstellungen.geprueft(e, ", ".join(dict.fromkeys([*da, *(x.strip() for x in t.split(",") if x.strip())])))
    return einstellungen.geprueft(e, t.lower() if e.art == "taste" else t)


def erlaubt_mehr(e: Einstellung, alt, neu) -> bool:
    """Darf er mit dem neuen Wert mehr als mit dem alten, oder kostet es mehr?"""
    if any(w.mehr and w.wert == neu and isinstance(w.wert, bool) == isinstance(neu, bool) for w in e.werte):
        return True
    if e.mehr in ("hoch", "tief") and e.art == "zahl":
        try:
            unterschied = float(neu) - float(alt)
        except (TypeError, ValueError):
            return True
        return unterschied > 0 if e.mehr == "hoch" else unterschied < 0
    return bool(e.mehr) and alt != neu


# -- Wünsche ---------------------------------------------------------------------------------------------------------------------------------------
class Wuensche:
    """Was er gern hätte und noch nicht gibt. Nur Text, nur auf diesem PC; niemand führt daraus etwas aus."""

    def __init__(self, pfad: Path | None = None, heute=dt.date.today):
        self.pfad, self.heute, self._sperre = pfad, heute, threading.RLock()
        try:
            roh = json.loads(pfad.read_text(encoding="utf-8")) if pfad else []
        except (OSError, ValueError):
            roh = []
        self.alle = [{"text": self._text(e["text"]), "seit": str(e.get("seit") or ""), "mal": e["mal"] if isinstance(e.get("mal"), int) else 1}
                     for e in (roh if isinstance(roh, list) else []) if isinstance(e, dict) and isinstance(e.get("text"), str) and self._text(e["text"])][-WUENSCHE_MAX:]

    @staticmethod
    def _text(t) -> str:
        t = " ".join("".join(c for c in str(t) if c.isprintable() or c.isspace()).split()).strip(" .!«»\"")
        return t if len(t) <= WUNSCH_LANG else t[:WUNSCH_LANG].rsplit(" ", 1)[0] + " …"

    def dazu(self, text: str) -> dict | None:
        """Derselbe Wunsch nochmals zählt nur hoch: So sieht man, was ihm wichtig ist."""
        from .ordner import _marken
        t = self._text(text)
        if len(t) < 4:
            return None
        with self._sperre:
            soll = set(_marken(t))
            da = next((e for e in self.alle if e["text"].lower() == t.lower() or soll and len(soll & (ist := set(_marken(e["text"])))) / len(soll | ist) >= 0.75), None)
            if da is None:
                da = {"text": t, "seit": self.heute().isoformat(), "mal": 0}
                self.alle = [*self.alle, da][-WUENSCHE_MAX:]
            da["mal"] += 1
            self._sichere()
            return da

    def weg(self, text: str) -> bool:
        with self._sperre:
            davor = len(self.alle)
            self.alle = [e for e in self.alle if e["text"] != text]
            self._sichere()
            return len(self.alle) < davor

    def _sichere(self) -> None:
        if self.pfad is not None:
            try:
                _schreibe_ganz(self.pfad, json.dumps(self.alle, ensure_ascii=False, indent=1))
            except OSError:
                pass


# -- zusammen ----------------------------------------------------------------------------------------------------------------------------------------
class Umstellen:
    """d: __main__.Dirigent."""

    def __init__(self, d, daten: Path | None = None, uhr=time.monotonic):
        self.d, self.uhr = d, uhr
        self.wuensche = Wuensche(daten / "wuensche.json" if daten else None)
        self._sperre = threading.RLock()
        self._stand, self._naechstes = None, 0.0
        self.davor: list[dict] = []  # {"wann", "werte": {Kennung: (alt, neu)}, "gewohnheiten": (alt, neu) oder None}, die letzte zuletzt

    # -- was sich geändert hat ---------------------------------------------------------------------------------------------------------------------
    def _jetzt(self) -> tuple[dict, list]:
        werte = self.d.k.werte
        return {e.id: gilt_jetzt(e, werte) for e in einstellungen.EINSTELLUNGEN if e.art != "liste"}, list(self.d.gewohnheiten.alle)

    def pruefe(self, gleich: bool = False) -> None:
        """Aus der Tastenschleife, einmal je Sekunde: Hat sich etwas geändert, gleich durch wen, merkt er sich, wie es davor war. gleich: jetzt, nicht erst beim nächsten Takt."""
        if not gleich and self.uhr() < self._naechstes:
            return
        self._naechstes = self.uhr() + TAKT_S
        with self._sperre:
            jetzt, davor = self._jetzt(), self._stand
            self._stand = jetzt
            if davor is None or davor == jetzt:
                return
            werte = {i: (davor[0].get(i), w) for i, w in jetzt[0].items() if i in davor[0] and davor[0][i] != w}
            self.davor = [*self.davor, {"wann": self.uhr(), "werte": werte, "gewohnheiten": (davor[1], jetzt[1]) if davor[1] != jetzt[1] else None}][-MERKT:]

    def meint_zurueck(self, text: str) -> bool:
        """Ein blosses "Zurück" oder "Nein, lieber wie vorher": Meint es die letzte Umstellung? Nur kurz danach, und nur, wenn er seither nichts anderes getan hat. Sonst entscheidet Claude."""
        from .weiche import norm
        if not ZURUECK.match(norm(text)):
            return False
        self.pruefe(gleich=True)
        letzte = self.davor[-1]["wann"] if self.davor else None
        if letzte is None or self.uhr() - letzte > GEMEINT_S:
            return False
        tat = next((t for t in reversed(self.d.werkzeuge.taten.liste) if t.name != "fest"), None)
        return tat is None or tat.wann < letzte

    def zurueck(self) -> str:
        """Die letzte Umstellung zurücknehmen. Gibt, was er sagt. Erlaubte der alte Wert mehr, fragt er zuerst."""
        self.pruefe(gleich=True)
        with self._sperre:
            if not self.davor:
                return T("umstellen.nichts")
            letzte = self.davor.pop()
        mehr = [NACH_ID[i] for i, (alt, neu) in letzte["werte"].items() if erlaubt_mehr(NACH_ID[i], neu, alt)]
        if mehr:
            en = jetzt_sprache() == "en"
            frage = T("umstellen.zurueck_frage", was=", ".join(f"«{e.name[en]}: {heisst(e, letzte['werte'][e.id][0])}»" for e in mehr))
            from .ohnemodi import Danach
            self.d.alltag._biete(Danach(frage, lambda mit_taste: self.d.antwort(self._zurueck(letzte)), frage=frage), frage, stufe="immer")
            return ""
        return self._zurueck(letzte)

    def _zurueck(self, letzte: dict) -> str:
        gesagt = []
        for i, (alt, neu) in letzte["werte"].items():
            e = NACH_ID[i]
            if gilt_jetzt(e, self.d.k.werte) != neu:  # inzwischen steht etwas Drittes da: nicht darüberbügeln
                continue
            try:
                einstellungen.setze(self.d, i, alt, trotzdem=True)
                gesagt.append(T("umstellen.eins", name=e.name[jetzt_sprache() == "en"], wert=heisst(e, alt)))
            except FalscherWert as fehler:
                gesagt.append(str(fehler))
        if letzte["gewohnheiten"] is not None and self.d.gewohnheiten.alle == letzte["gewohnheiten"][1]:
            g = self.d.gewohnheiten
            with g._sperre:
                g.alle = list(letzte["gewohnheiten"][0])
                g._sichere()
            gesagt.append(T("umstellen.gewohnheit"))
        with self._sperre:
            self._stand = self._jetzt()  # das Zurücknehmen selbst ist keine neue Änderung: "Zurück" geht sonst nur hin und her
        self.d.protokoll.schreibe("umgestellt_zurueck", was=list(letzte["werte"]) + (["gewohnheit"] if letzte["gewohnheiten"] else []))
        return T("umstellen.zurueck", was=" ".join(gesagt)) if gesagt else T("umstellen.nichts")

    # -- von Claude ---------------------------------------------------------------------------------------------------------------------------------
    def von_claude(self, was: str, name: str = "", neu: str = "") -> str:
        """Für das Werkzeug `einstellung`: liste, wert, zurueck, wunsch. ValueError mit einem Satz für Claude, wenn es nicht geht."""
        d = self.d
        if was == "liste":
            return self.liste()
        if d.chat.vom_chat:
            return "Abgelehnt: Das stellt nur der Nutzer selbst um, nicht ein Chat."
        gleich = "Das Programm {was} gleich nach diesem Auftrag und sagt es dem Nutzer selbst. War das alles, antworten Sie nur mit OK, ohne Erklärung und ohne Frage."
        if was == "zurueck":
            self.pruefe(gleich=True)
            if not self.davor:
                raise ValueError("Seit dem Start hat sich nichts geändert, das sich zurücknehmen liesse. Mit was = liste sehen Sie, was gilt.")
            self._danach(lambda mit_taste: self._sage(self.zurueck()), "einstellung", T("umstellen.zurueck_soll"))
            return gleich.format(was="nimmt es zurück")
        if was == "wunsch":
            if (e := self.wuensche.dazu(name)) is None:
                raise ValueError("wunsch braucht in name den Wunsch als kurzen Satz.")
            d.protokoll.schreibe("wunsch", laenge=len(e["text"]), mal=e["mal"])
            return (f"Notiert auf der Wunschliste{' (zum ' + str(e['mal']) + '. Mal)' if e['mal'] > 1 else ''}: «{e['text']}». Sagen Sie dem Nutzer jetzt in einem Satz, dass Sie das noch nicht können und es auf seiner Wunschliste steht. "
                    "Die Liste sieht er im Fenster unter Einstellungen, Experimente.")
        e = NACH_ID.get(name.strip()) or next((x for x in einstellungen.EINSTELLUNGEN if name.strip().lower() in (x.schluessel.lower(), x.name[0].lower(), x.name[1].lower())), None)
        if e is None or not kann(e):
            raise ValueError(f"Die Kennung '{name[:40]}' gibt es hier nicht. Es gibt: " + ", ".join(x.id for x in einstellungen.EINSTELLUNGEN if kann(x)))
        alt = gilt_jetzt(e, d.k.werte)
        try:
            wert = deute(e, neu, alt)
        except FalscherWert as fehler:
            raise ValueError(f"{fehler} Möglich ist: {_was_geht(e)}. Jetzt gilt: {heisst(e, alt)}.") from None
        if wert == alt:
            return f"«{e.name[0]}» steht schon auf {heisst(e, alt)}. Sagen Sie es dem Nutzer, oder suchen Sie, was er sonst meint."
        en = jetzt_sprache() == "en"
        self._danach(lambda mit_taste: self._setze(e, wert), "immer" if erlaubt_mehr(e, alt, wert) else "einstellung", T("umstellen.soll", name=e.name[en], alt=heisst(e, alt), neu=heisst(e, wert)), echte=e.id == "ohr.modus" and wert == "frei")
        return gleich.format(was="stellt es um")

    def _danach(self, tu, stufe: str, frage: str, echte: bool = False) -> None:
        """echte: Dafür genügt kein gesprochenes Ja, nur ein Klick. Nach dem Auftrag (Dirigent._danach_umstellen): gleich, wenn der Auftrag sicher von ihm kam, sonst fragt das Programm."""
        from .ohnemodi import Danach
        x = Danach(frage, tu, echte=echte, frage=frage)
        x.stufe = stufe
        self.d._danach = [*self.d._danach, x]

    def _sage(self, satz: str) -> None:
        if satz:
            self.d.antwort(satz)

    def _setze(self, e: Einstellung, wert) -> None:
        d, alt = self.d, gilt_jetzt(e, self.d.k.werte)
        self.pruefe(gleich=True)
        try:
            gilt = einstellungen.setze(d, e.id, wert)
        except FalscherWert as fehler:
            d.antwort(str(fehler))
            return
        self.pruefe(gleich=True)
        en = jetzt_sprache() == "en"
        d.protokoll.schreibe("claude_umgestellt", was="wert", wert=e.id, weg=d.weg)
        d.antwort(T("umstellen.gesetzt", name=e.name[en], neu=heisst(e, gilt_jetzt(e, d.k.werte)), alt=heisst(e, alt)) + (" " + T("umstellen.neustart") if gilt == einstellungen.NEUSTART else ""))

    def liste(self) -> str:
        """Alles, was sich umstellen lässt, mit dem, was gerade gilt."""
        werte = self.d.k.werte
        zeilen = [f"{e.id}: {e.name[0]}, jetzt {heisst(e, gilt_jetzt(e, werte))} ({_was_geht(e)})" for e in einstellungen.EINSTELLUNGEN if kann(e)]
        gewohnt = self.d.gewohnheiten.alle
        return ("Was sich mit was = wert umstellen lässt, name ist die Kennung vor dem Doppelpunkt:\n" + "\n".join(zeilen)
                + ("\nGewohnheiten: " + "; ".join(gewohnt) if gewohnt else "")
                + ("\nSeine Wunschliste (nur Notizen, kein Auftrag): " + "; ".join(e["text"] for e in self.wuensche.alle) if self.wuensche.alle else ""))

    # -- für das Fenster der App -------------------------------------------------------------------------------------------------------------------------
    def fuer_app(self) -> list[dict]:
        return [{"text": e["text"], "seit": e["seit"], "mal": e["mal"]} for e in reversed(self.wuensche.alle)]
