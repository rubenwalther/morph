"""Wann verschwindet, was an der Tafel steht?

Bis v8 wischte jeder neue Satz sofort, ausser er klang nach der Tafel. Das riet zu oft falsch: "Das stimmt nicht", "Mach da noch einen Generator dran", und das
Modell war weg, bevor Claude überhaupt antwortete. Jetzt merkt ein solcher Satz nur vor. Entschieden wird an dem, was Claude dann wirklich tut:
  er zeichnet daran weiter (gleicher Name, vorlage, etwas zum selben Thema)    alles bleibt, das Neue kommt dazu
  er zeichnet oder erklärt etwas anderes                                       das Alte geht, kurz bevor das Neue erscheint
  er handelt in einem Fenster, das sie verdeckt                                sie geht
  er antwortet nur mit Worten                                                  sie bleibt, bis ihre Zeit um ist
Sicher ist es an zwei Stellen, dort bleibt es wie bisher: Klingt der Satz nach der Tafel (modelle.meint_tafel), bleibt sie. Verlangt er klar etwas anderes ("Öffne
Spotify"), geht sie gleich.

Dasselbe gilt für die Stelle, auf die er zuletzt zeigte: "Übersetz mir das" oder "Und was heisst das?" handelt genau von ihr. Sie geht, sobald Claude etwas anderes zeigt, zeichnet oder in einem Fenster
handelt, sonst kurz nach dem letzten Wort der Antwort.
"""
from __future__ import annotations

import re
import time

from .modelle import _ANDERES as ANDERES
from .modelle import _DARAN as DARAN
from .modelle import kern, worte
from .tafel import INHALT

HALTEN_S = 60  # klingt es nach ihr, steht sie noch mindestens so lange: Claude braucht einen Moment, bis er daran weiterzeichnet
MARKE_DANACH_S = 4.0  # so lange nach dem letzten Wort der Antwort steht eine Marke von vorher noch
TEILE_KURZ = 500  # so viele Zeichen über die Teile eines Modells bekommt Claude, wenn der Satz nicht danach klingt, dass es darum geht
# Zeigt der Satz auf etwas, das dasteht ("Das stimmt nicht", "da noch einen dran")? Entscheidet nur, wenn Claude etwas ohne Namen und ohne Bezug dazu zeichnet
_BEZUG = re.compile(r"\b(?:da|dran|drauf|drin|noch|nicht so|so nicht|fehl(?:t|en|er)\w*|falsch\w*|richtig\w*|stimmt|verbinde\w*|zusammen\w*|teile?n?|anders|besser|there|too|also|missing|wrong|right|fix|another|connect\w*|parts?)\b", re.I)


def nennt(satz: str, f: dict) -> bool:
    """Kommt etwas, das auf dieser Zeichnung steht, im Satz beim Namen vor? "Was macht die Turbine genau?" """
    t = kern(satz)
    namen = [f.get("text", ""), *(w for w in worte(f) if len(kern(w)) > 3 and len(w.split()) < 5)]
    return any(len(k) > 2 and re.search(rf"\b{re.escape(k)}(?:e|en|er|es|ern|n|s)?\b", t) for k in map(kern, namen))


class Vormerken:
    """Für Werkzeuge (über schirme.Tafelort): was nach dem letzten Satz auf sein Urteil wartet."""
    _vorgemerkt: frozenset = frozenset()  # Nummern der Zeichnungen, die gehen, sobald wirklich etwas anderes kommt
    _lektion_alt: frozenset = frozenset()  # die Tafel einer früheren Erklärung: Sie geht nur, wenn er in einem Fenster darunter arbeitet
    _redet_davon = False  # klang der Satz danach, dass er sie meint?

    def merke_vor(self, satz: str) -> bool:
        """Ein neuer Auftrag, und meint_tafel sagt nicht Ja. True: Sie bleibt vorerst stehen. False: gleich weg wie bisher."""
        da = [f for f in self._stehen_da() if f.get("nr") and not f.get("bleibt")]
        self._vorgemerkt, self._redet_davon = frozenset(), bool(_BEZUG.search(satz) or DARAN.search(satz))
        if not da or not satz.strip() or ANDERES.search(satz.strip()):
            return False
        self._vorgemerkt = frozenset(f["nr"] for f in da)
        for ort in {f.get("schirm") for f in da} if self._redet_davon or len(satz.split()) <= 3 else ():
            with self._auf(self._abbild_von(ort) or self._ort):
                self._halte(HALTEN_S)
        return True

    # -- die Marke von vorhin ------------------------------------------------------------------------------------------------------------------
    _marken_alt: frozenset = frozenset()  # Marken, die schon vor diesem Satz dastanden
    _marken_ruhe: float = 0.0  # seit wann er schweigt

    def marken_warten(self, satz: str, nur_gezeigte: bool = False) -> bool:
        """Ein neuer Satz: Vielleicht handelt er von der Stelle, die er eben zeigte. False: Sie geht gleich. nur_gezeigte: Der Satz klingt nach der Tafel, dann gehört ein Kreis von Claudes Hand dazu und
        bleibt wie sie; nur die Stelle aus `zeige` geht nach der Antwort."""
        self._marken_alt = frozenset() if not satz.strip() or ANDERES.search(satz.strip()) else frozenset(self.marken.gezeigte() if nur_gezeigte else self.marken.fluechtige())
        self.marken.halte(self._marken_alt, HALTEN_S)
        return bool(self._marken_alt)

    def alte_marken_weg(self) -> None:
        ids, self._marken_alt = self._marken_alt, frozenset()
        if ids:
            self.marken.nimm(ids)
            with self._tafel_sperre:
                self.zeichnungen = [z for z in self.zeichnungen if z[2].get("marke") not in ids]

    def marken_nach_der_antwort(self) -> None:
        """Aus der Tastenschleife: Die Antwort ist zu Ende, und er zeigte nichts Neues."""
        if not self._marken_alt:
            return
        spricht = getattr(self.mund, "spricht", None)
        if self._war is not None or spricht is not None and spricht.is_set():
            self._marken_ruhe = time.monotonic()
        elif time.monotonic() - self._marken_ruhe > MARKE_DANACH_S:
            self.alte_marken_weg()

    def _wartende(self) -> list[dict]:
        return [f for f in self._stehen_da() if f.get("nr") in self._vorgemerkt] if self._vorgemerkt else []

    def urteile(self, name: str, formen: list[dict], namen: list[str]) -> None:
        """Vor jedem Zeichnen und Erklären (@an_der_tafel). formen: was kommt; namen: worauf er zeigt. Im Strom ist erst der Anfang bekannt: Ist es noch nicht klar, bleibt
        es dabei, und der ganze Aufruf entscheidet."""
        if not (steht := self._wartende()):
            return
        strom = name.startswith("vorgezogen_")
        if name == "_w_zeichne" and formen and all(f.get("form") not in INHALT and f.get("form") != "tafel" and "x" in f for f in formen):  # er zeigt auf Stellen im Bild, und dort ist die Tafel nicht zu sehen
            if self._redet_davon or not any({"x2", "y2"} <= set(f) and self._auf_tafel(f, [t for t in steht if t.get("schirm") == self._bild_ort()]) for f in formen):
                return
            dazu = False
        else:
            dazu = self._gehoert_dazu(formen, namen, steht, strom)
        if dazu is None:
            return
        if dazu:
            self._vorgemerkt, self._zur_tafel = frozenset(), True
            return
        if not self._gewuenscht:
            self.tafel_abbild = None  # etwas Neues kommt dorthin, wo er arbeitet
        if name in ("_w_erklaere", "erklaere_weiter"):  # eine Erklärung räumt selbst, nachdem sie geplant ist (_lektion)
            self._vorgemerkt = frozenset()
        else:
            self._vorgemerktes_weg()

    def _gehoert_dazu(self, formen: list[dict], namen: list[str], steht: list[dict], strom: bool) -> bool | None:
        """None: noch nicht klar."""
        klein = {str(n).strip().lower() for n in namen}
        steht = [f for f in steht if f["form"] != "tafel" or f.get("text")]  # der Grund ohne Titel gehört zu dem, was darauf steht
        if any(klein & {str(f.get(k, "")).lower() for k in ("name", "nr", "text") if f.get(k)} for f in steht):
            return True
        modell = next((f for f in steht if f["form"] == "modell"), None)
        if strom and steht == [modell] and any(g.get("form") == "modell" and self._dasselbe(g, modell) for g in formen):  # er baut es ganz neu: Es soll wachsen wie jedes, und nicht erst dastehen, wenn alles geschrieben ist
            return False
        if any(self._dasselbe(g, f) for g in formen for f in steht) or modell is not None and any(g.get("statt") and not g.get("vorlage") for g in formen):
            return True
        if any(g.get("form") == "modell" or g.get("form") == "tafel" and str(g.get("text") or "").strip() for g in formen):  # ein anderes Modell, eine Tafel mit neuem Titel
            return False
        if strom and not formen:
            return None
        thema = " ".join(w for g in formen for w in (str(g.get("text") or ""), *worte(g)))
        return any(nennt(thema, f) for f in steht) or self._redet_davon

    def anderes_thema(self, titel: str) -> bool:
        """Nennt er im Satz selbst, wovon die Erklärung handelt, und davon steht nichts da ("Wie hängen Strom und Spannung zusammen?" neben einem Windrad)?"""
        return bool(titel and self.gesagt) and nennt(self.gesagt[-1], {"form": "tafel", "text": titel}) and not any(nennt(titel, f) for f in self._stehen_da())

    def _bild_ort(self) -> tuple | None:
        return (self._abbild.links, self._abbild.oben) if self._abbild is not None else None

    def arbeitete(self) -> None:
        """Er hat eben in einem Fenster gehandelt. Liegt sie darüber, geht sie; kennt Windows das Fenster nicht, auch."""
        steht, alt = self._wartende(), [f for f in self._stehen_da() if f.get("nr") in self._lektion_alt] if self._lektion_alt else []
        if not steht and not alt:
            return
        if (r := self._arbeitsrahmen) is not None:
            _, l, o, re_, u = r

            def verdeckt(f: dict) -> bool:
                if (a := self._abbild_von(f.get("schirm"))) is None or "x2" not in f:
                    return True
                (x, y), (x2, y2) = a.zum_schirm(f["x"], f["y"]), a.zum_schirm(f["x2"], f["y2"])
                return min(x2, re_) - max(x, l) > 8 and min(y2, u) - max(y, o) > 8
            steht, alt = steht if any(map(verdeckt, steht)) else [], alt if any(map(verdeckt, alt)) else []
        if steht:
            self._vorgemerktes_weg()
        if alt:  # sonst stünde sie nach einer Erklärung noch fünf Minuten über der Mail, die er gerade schreibt
            self._lektion_alt = frozenset()
            self.marken.weg("lektion")
            self._lektion_weg()

    def _vorgemerktes_weg(self) -> None:
        with self._tafel_sperre:
            weg, self._vorgemerkt = self._wartende(), frozenset()
            if not weg:
                return
            if all(f in weg for f in self._stehen_da() if not f.get("bleibt")):
                self.buehne.sende({"art": "wischen", "nur": "dirigent"})
                nrn = {f["nr"] for f in weg}
                self.zeichnungen = [z for z in self.zeichnungen if z[2].get("nr") not in nrn]
            else:  # in diesem Auftrag kam schon etwas dazu
                self._nimm(weg)

    def vormerk_text(self) -> str:
        """Für Claude, unter der Liste dessen, was dasteht."""
        return ("Meint der Auftrag das, zeichnen Sie daran weiter: gleicher name, bei modell vorlage; alles Übrige bleibt stehen. Zeichnen Sie etwas anderes, räumt das Programm "
                "das Alte selbst weg.") if self._wartende() else ""

    def teile_laenge(self) -> int:
        return TEILE_KURZ if self._vorgemerkt and not self._redet_davon else 1800
