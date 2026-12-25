"""Mitlesen: ein Reflex, der nur zeigt. Er liest laufend aus dem Fenster (Brett, Zahlen, Text), rechnet und markiert auf dem Bildschirm den nächsten Schritt, bis "Stopp". Auf Wunsch macht er ihn selbst.

Anlass: Ein kleines Skript half dem Nutzer im Spiel gegen einen Kollegen, aber jeden Stand musste er dafür von Hand übertragen.

Gelesen und gerechnet wird mit dem Kern (reflexe.Lauf, reflexsprache.py), also lokal, ohne Claude und ohne ein Bild auf der Platte. Hände hat so ein Programm keine: Es sagt mit zug(von, nach), was dran wäre.
Was daraus wird, entscheidet dieser Teil: eine Marke auf dem Bildschirm (haften.py) oder, wenn der Nutzer es so will, der Klick, mit derselben Sperre wie bei jedem Reflex.
Solange er nur zeigt, gehört die Maus ganz dem Nutzer. Liegt ein anderes Fenster vorn, ruht er und ist wieder da, sobald dieses zurückkommt. Regeln eines Spiels prüft er keine; an einem Schummelschutz
vorbei hilft er nicht, und er versteckt sich nicht.

Er läuft in einem eigenen Faden, damit man daneben weiter mit Morph reden kann. "Stopp", Escape und die Stopp-Taste beenden ihn wie alles andere. Lädt nur, wenn es den Kern gibt.
"""
from __future__ import annotations

import re
import threading
from dataclasses import replace

from .haften import Marken
from .reflexe import FREMD_ANTEIL, KANN, Angehalten, Feld, Lauf, fenster_grund
from .texte import T
from .weiche import norm

HAENDE = frozenset({"taste", "halte", "druecke", "lass", "klick", "doppelklick", "ziehe", "wechsel", "warte_bis", "sitzt"})
KANN_MIT = {k: v for k, v in KANN.items() if k not in HAENDE} | {"zug": ("von?", "nach?", "text?", "ziehen?")}
STUNDEN = 6
RUHT_S, NOCHMALS_S, FEHLER_MAX = 0.2, 1.0, 3  # so oft sieht er nach, ob das Fenster zurück ist; so lange nach einem Fehler; so viele hintereinander, dann ist er gebrochen
VOR_DEM_ZUG_S, STEHT_S = 0.35, 4.0  # so lange sieht man die Marke, bevor er selbst klickt; so lange wartet er danach, bis sich am Brett etwas tut
PROBE_S = 4.0  # so lange wartet das Werkzeug auf den ersten Zug, damit Claude ihn mit dem Bild vergleichen kann
MARKE_S = 3600.0
_NR_AB = 700_000  # eigene Nummern: Die Marken von `zeige` und die Führung kommen ihnen nie in die Quere

# Was er dazwischen sagt. Nur Abkürzungen: Alles andere versteht Claude, und der stellt es mit `reflex`, tu: mitlesen um
_SELBST = re.compile(r"^(?:(?:ja|ok|okay|und|jetzt|bitte|komm|los|hey)\s+)*(?:(?:mach|spiel|zieh|klick)\w*\s+(?:du\b|(?:das|es|den\s+zug|die\s+züge|ihn)?\s*(?:selber|selbst)|(?:jetzt\s+|mal\s+)*(?:du|für\s+mich))|übernimm|you\s+play|play\s+(?:it\s+)?(?:yourself|for\s+me)|take\s+over|"
                     r"(?:you\s+)?(?:do|make)\s+(?:it|the\s+moves?)\s*(?:yourself)?)(?:\s+(?:mal|jetzt|weiter|bitte|selber|selbst|für|mich|now|please))*$")
_ZEIG_NUR = re.compile(r"^(?:(?:nein|ok|okay|und|jetzt|bitte|halt|lieber)\s+)*(?:(?:zeig\w*|zeige)\s+(?:es\s+|mir\s+|mir\s+es\s+)?(?:nur|bloss|wieder)|nur\s+zeigen|(?:ich|lass\s+mich)\s+(?:(?:spiel|mach|zieh|klick)\w*\s+)?(?:es\s+)?(?:wieder\s+)?(?:selber|selbst)(?:\s+(?:spielen|machen))?|"
                       r"just\s+show(?:\s+me)?|(?:i\s+ll|let\s+me)\s+play)(?:\s+(?:jetzt|bitte|weiter|mir|es|now|please))*$")
_SCHLUSS = re.compile(r"^(?:(?:ja|ok|okay|und|jetzt|bitte|so|gut|danke|das|nein)\s+)*(?:(?:hör|hoer)\s+(?:mal\s+)?auf|(?:das\s+)?reicht|genug|lass\s+(?:es|das|gut)(?:\s+(?:sein|jetzt|mal))*|sei\s+(?:mal\s+)?fertig|(?:mach|nimm)\s+(?:das|es|die\s+marke\w*)\s+(?:wieder\s+)?weg|"
                      r"nicht\s+mehr\s+(?:mitlesen|zeigen|helfen)|(?:mitlesen|lies)\s+(?:aus|nicht\s+mehr\s+mit)|that\s+s\s+enough|enough|stop\s+(?:reading|helping|showing)\b.*)(?:\s+(?:damit|jetzt|bitte|mit\s+\w+|now|please))*$")


class _Boden:
    """Derselbe Boden wie im Kern, nur gehört die Maus dem Nutzer, ausser in dem Augenblick, in dem er selbst klickt."""

    def __init__(self, boden):
        self._b, self.zieht = boden, False

    def __getattr__(self, name):
        return getattr(self._b, name)

    def maus_genommen(self) -> bool:
        return self.zieht and self._b.maus_genommen()

    def maus_frei(self) -> None:
        if self.zieht:
            self._b.maus_frei()


class _Mit:
    """Ein Programm des Kerns, das dazu `zug` kennt."""

    def __init__(self, programm, zug):
        self._p, self._zug = programm, zug

    def __getattr__(self, name):
        return getattr(self._p, name)

    def laufe(self, welt, halt, uhr, verzeih=None) -> None:
        self._p.laufe({**welt, "zug": self._zug}, halt, uhr, verzeih)


class MitLauf(Lauf):
    """Ein Lauf des Kerns ohne Ende und ohne Hände."""

    def __init__(self, mit: "Mitleser", boden, fenster, felder, programm, regeln, stopp, mass):
        self.mit, self._gezogen, self._offen = mit, None, None  # _offen: der Zug, der gerade dran ist, solange er ihn nicht selbst gemacht hat
        super().__init__(boden, fenster, felder, _Mit(programm, self._zug), regeln, stopp, STUNDEN * 3600, mass=mass)

    def _hinsehen(self, ganz: bool = False):
        """Schob er das Fenster, liest er am neuen Ort weiter. Ist es anders gross, liegt darin alles woanders."""
        if self._bild is None:
            jetzt = self.boden.fenster(self.fenster.hwnd)
            breite, hoehe = self.mit.r["kern"]["groesse"]
            if max(abs(jetzt.breite - breite), abs(jetzt.hoehe - hoehe)) > 12:
                raise Angehalten("anders", "Das Fenster ist jetzt anders gross")
            if (jetzt.links, jetzt.oben) != (self.fenster.links, self.fenster.oben):
                self.fenster = replace(self.fenster, links=jetzt.links, oben=jetzt.oben)
                self.mit._brett_bei(self.fenster)
                self.mit.vergiss_marke()
        return super()._hinsehen(ganz)

    def _raster(self, name):
        """Neue Farben lernt er unterwegs, denn am Anfang ist ein Brett oft leer. Sieht aber plötzlich fast alles anders aus, ist es nicht mehr dieses Brett."""
        f = self._feld(name, ("raster",))
        war = [list(x) for x in f.farben]
        nummern = super()._raster(name)
        if len(war) > 1 and sum(1 for z in nummern for n in z if n >= len(war)) > FREMD_ANTEIL * f.spalten * f.zeilen:
            f.farben[:] = war
            raise Angehalten("anders", f"Das Feld {f.name} sieht ganz anders aus")
        return nummern

    def _kasten(self, ort) -> tuple[int, int, int, int]:
        """Was markiert wird, am Bildschirm: das Feld, die Zelle, oder ein kleines Quadrat um den Punkt."""
        from .reflexsprache import Fehler
        fl, fo = self.fenster.links, self.fenster.oben
        name = ort if type(ort) is str else ort[0] if type(ort) in (tuple, list) and ort and type(ort[0]) is str else None
        if name is not None:
            f = self._feld(name)
            if type(ort) is str:
                return round(fl + f.x), round(fo + f.y), round(fl + f.x + f.b), round(fo + f.y + f.h)
            if len(ort) != 3 or f.art != "raster":
                raise Fehler(f"eine Zelle ist (\"{name[:20]}\", spalte, zeile)")
            x, y = self._ort(ort)
            b, h = f.b / f.spalten / 2, f.h / f.zeilen / 2
        else:
            (x, y), b, h = self._ort(ort), 18, 18
        self._am_schirm(x, y)
        return round(fl + x - b), round(fo + y - h), round(fl + x + b), round(fo + y + h)

    def _zug(self, von=None, nach=None, text=None, ziehen=None) -> bool:
        """zug(ort), zug(von, nach): Das ist der nächste Schritt. zug(): gerade keiner. True, wenn er ihn selbst gemacht hat."""
        if von is None:
            self._offen = None
            self.mit.zeige((), "")
            return False
        orte = (self._kasten(von), *([self._kasten(nach)] if nach is not None else []))
        self.mit.zeige(orte, str(text or "")[:40])
        self._offen = (von, nach, orte, ziehen is True)
        return self._mach_ihn()

    def _warte(self, sekunden=0.02):
        """Sagt er erst jetzt "Mach du", steht der Zug schon da, und das Programm ruft ihn nicht nochmals."""
        self._mach_ihn()
        super()._warte(sekunden)

    def _brett(self) -> tuple:
        """Wie es jetzt aussieht, grob: Daran sieht er, ob sich seit seinem Klick etwas getan hat."""
        self._bild = None
        felder = [f for f in self.felder.values() if f.art == "raster"]
        return tuple(int(v) for teil in ([self._stueck(f) for f in felder] or [self._hinsehen()[0]]) for v in teil[::16, ::16].reshape(-1))

    def _mach_ihn(self) -> bool:
        """Den Zug selbst machen, einmal. Tut sich danach am Brett nichts, versucht er es nach einer Weile noch einmal, nie öfter: Sonst klickte er doppelt, solange die Seite nachkommt."""
        if self._offen is None or not self.mit.zieht_selbst():
            return False
        von, nach, orte, ziehen = self._offen
        brett, jetzt = self._brett(), self.boden.uhr()
        if (g := self._gezogen) is not None and g[0] == orte and g[1] == brett and (jetzt - g[2] < STEHT_S or g[3] > 1):
            return True
        mal = g[3] + 1 if g is not None and g[0] == orte and g[1] == brett else 1
        self._schlafe(VOR_DEM_ZUG_S if mal == 1 else 0.0)
        if not self.mit.zieht_selbst():
            return False
        from .werkzeuge import Gestoppt
        try:
            self.mit.w._maus_frei(nachsehen=False, geduld=8.0)  # das Brett liest er gleich selbst nochmals; er nimmt sie dem Nutzer nie aus der Hand
        except Gestoppt as e:
            raise Angehalten("maus", str(e)) from None
        self._gezogen = (orte, brett, self.boden.uhr(), mal)
        self.boden.zieht = True
        self.boden.maus_merken()
        try:
            if nach is not None and ziehen:
                self._ziehe(von, nach)
            else:
                for ort in (von, nach) if nach is not None else (von,):
                    self._klick(ort)
            self.sieh_nach()  # griff der Nutzer währenddessen selbst zur Maus?
            self.halt()
        finally:
            self.boden.maus_frei()
            self.boden.zieht = False
        self.mit.gezogen += 1
        if self._brett() != brett:  # er ist gemacht; was jetzt dran ist, sagt das Programm
            self._offen = None
        return True


class Mitleser:
    """Ein laufendes Mitlesen. alltag: reflexalltag.ReflexAlltag, r: sein Eintrag in der Sammlung mit art "zeigt" und kern {prozess, fenster, groesse, mass, felder, programm}."""

    def __init__(self, alltag, r: dict, selbst: bool = False):
        self.alltag, self.d, self.w, self.r, self.selbst = alltag, alltag.d, alltag.w, r, selbst
        self.kern = alltag.kern.r
        self.boden = _Boden(self.kern.boden())
        self.felder = {x["name"]: Feld.von(x) for x in r["kern"]["felder"]}
        from .reflexsprache import Programm
        self.programm = Programm(r["kern"]["programm"], KANN_MIT)  # wirft Fehler, mit Zeile
        self.marken = Marken(self.d.buehne.sende, self.w.marken.welt, self.d.protokoll)
        self.marken._nr = _NR_AB
        self.zuege, self.gezogen, self.letzter = 0, 0, ((), "")
        self.fertig, self.erster, self.grund, self.text = threading.Event(), threading.Event(), "", ""
        self.lauf: MitLauf | None = None
        self.brett: list[int] | None = None
        self._stopps = getattr(self.d, "_stopps", 0)
        self._faden: threading.Thread | None = None

    # -- an und aus -----------------------------------------------------------------------------------------------------------------------------------------------
    def beginne(self) -> None:
        """ReflexFehler, wenn das Fenster dafür fehlt."""
        self._brett_bei(self.kern._fenster_dafuer(self.r["kern"]))
        self._schild()
        self._faden = threading.Thread(target=self._laufe, daemon=True, name="mitlesen")
        self._faden.start()

    def laeuft(self) -> bool:
        return self._faden is not None and self._faden.is_alive() and not self.fertig.is_set()

    def halt(self, warte_s: float = 0.5) -> None:
        self.grund = self.grund or "aus"
        self.fertig.set()
        if self._faden is not None and self._faden is not threading.current_thread():
            self._faden.join(warte_s)

    def angehalten(self) -> bool:
        """Ein Notstopp seither, oder jemand schaltete ihn aus."""
        return self.fertig.is_set() or getattr(self.d, "_stopps", 0) != self._stopps

    def zieht_selbst(self) -> bool:
        """Arbeitet Morph gerade an etwas anderem, gehört die Maus dorthin."""
        return self.selbst and not self.d.beschaeftigt()

    # -- was man sieht -----------------------------------------------------------------------------------------------------------------------------------------------
    def _schild(self) -> None:
        """Neben der Figur, solange er mitliest: was, und dass "Stopp" es beendet. Dieselbe Pille wie bei einem laufenden Reflex."""
        worte = {"laeuft": T("mitlesen.selbst" if self.selbst else "mitlesen.zeigt"), "stopp": T("mitlesen.stopp"), "punkte": "{n}", "einheit": ""}
        self.d.zeige_reflex({"art": "reflex", "was": "laeuft", "titel": self.r["titel"], "worte": worte, "meidet": self.brett})

    def _brett_bei(self, f) -> None:
        """Wo gelesen wird, am Bildschirm: Figur und Schild stehen daneben, nie darauf."""
        self.brett = self.kern._meidet(f, self.felder)

    def zeige(self, orte: tuple, text: str) -> None:
        """Genau dieser Schritt ist markiert. Steht er schon da, geschieht nichts; ein neuer gleitet hinüber."""
        if (orte, text) == self.letzter:
            return
        self.letzter = (orte, text)
        if not orte:
            return self.marken.weg()
        kasten = [{"form": "rahmen", "x": l, "y": o, "x2": r, "y2": u, "farbe": "tuerkis"} for l, o, r, u in orte[-1:]]
        if len(orte) == 2:
            (l, o, r, u), (l2, o2, r2, u2) = orte
            kasten.append({"form": "pfeil", "x": (l + r) // 2, "y": (o + u) // 2, "x2": (l2 + r2) // 2, "y2": (o2 + u2) // 2, "farbe": "tuerkis"})
        if text:
            kasten[0]["text"] = text
        for k in kasten:
            k["neben"] = self.brett
        self.marken.setze(kasten, MARKE_S)
        self.zuege += 1
        self.erster.set()

    def vergiss_marke(self) -> None:
        self.letzter = ((), "")

    # -- der Faden ----------------------------------------------------------------------------------------------------------------------------------------------------
    def _vorn(self):
        """Das Fenster, wenn es vorn liegt und noch dasselbe ist, sonst None: Dann ruht er."""
        b, r = self.boden, self.r["kern"]
        try:
            f = b.fenster(b.vorn())
        except Exception:  # Windows wechselt gerade
            return None
        return f if self.kern._passt(r, f.prozess, f.titel) and not fenster_grund(f.prozess, f.titel, b.regeln) else None

    def _laufe(self) -> None:
        fehler, b = 0, self.boden
        try:
            while not self.angehalten():
                if (f := self._vorn()) is None:
                    self.zeige((), "")
                    b.schlafe(RUHT_S)
                    continue
                vorher = self.zuege
                self._brett_bei(f)
                self.lauf = MitLauf(self, b, f, self.felder, self.programm, b.regeln, self.angehalten, tuple(self.r["kern"]["mass"]))
                bogen = self.lauf.laufe()
                if self.angehalten() or bogen.ende in ("stopp", "esc"):
                    break
                if bogen.ende == "maus":  # mitten in seinem Klick griff der Nutzer selbst zur Maus
                    self.stelle(False)
                    self.d._zeig_nur(T("mitlesen.maus"))
                elif bogen.ende == "gesperrt":  # der Pförtner lässt ihn hier nicht klicken: Zeigen geht trotzdem
                    if self.selbst:
                        self.stelle(False)
                        self.d._zeig_nur(T("mitlesen.gesperrt"))
                    b.schlafe(RUHT_S)
                elif bogen.ende in ("fertig", "zeit"):
                    self.grund = "fertig"
                    break
                elif bogen.ende in ("anders", "fehler"):
                    fehler = 1 if self.zuege > vorher else fehler + 1
                    self.text = bogen.text
                    self.zeige((), "")
                    if fehler >= FEHLER_MAX or bogen.ende == "fehler" and not self.zuege:
                        self.grund = "gebrochen"
                        break
                    b.schlafe(NOCHMALS_S)  # ein Fenster darüber, eine Einblendung am Ende der Partie: gleich ist es vielleicht wieder da
        except Exception as e:  # nie still sterben
            self.grund, self.text = "gebrochen", f"{type(e).__name__}"
            self.d.protokoll.schreibe("fehler_selbst", wo="mitlesen", grund=repr(e)[:200])
        finally:
            self.fertig.set()
            self.erster.set()
            self.marken.weg()
            self.d.zeige_reflex({"art": "reflex", "was": "weg"})
            self.d.protokoll.schreibe("mitlesen", zuege=self.zuege, selbst=self.gezogen, ende=self.grund or "stopp", laengstes_ms=self.lauf.bogen.laengstes_ms if self.lauf is not None else 0)
            self.alltag.mitlesen_vorbei(self)

    # -- was er dazwischen will -----------------------------------------------------------------------------------------------------------------------------------------
    def stelle(self, selbst: bool) -> None:
        if selbst != self.selbst:
            self.selbst = selbst
            self._schild()

    def hoert(self, text: str) -> str:
        """Der Satz dazu, "" heisst: Das meinte etwas anderes."""
        t = norm(text)
        if _SCHLUSS.match(t):
            self.halt()
            return T("mitlesen.aus")
        if _ZEIG_NUR.match(t):
            self.stelle(False)
            return T("mitlesen.zeige_nur")
        if _SELBST.match(t):
            self.stelle(True)
            return T("mitlesen.mache_selbst")
        return ""

    def bericht(self) -> str:
        """Für Claude nach dem Start: was er liest und was er als Erstes zeigt."""
        b = self.lauf.bogen if self.lauf is not None else None
        zeilen = []
        if self.letzter[0]:
            a = self.w.abbild
            zeilen.append("Er zeigt jetzt auf " + " und ".join(str(tuple(round(v) for v in (*a.zum_bild(l, o), *a.zum_bild(r, u)))) if a is not None else str((l, o, r, u)) for l, o, r, u in self.letzter[0]) + (f", «{self.letzter[1]}»" if self.letzter[1] else "") + ".")
        if b is not None and b.notizen:
            zeilen.append("notiz: " + " | ".join(b.notizen)[:1500])
        return "\n".join(zeilen)


def gelesen(mit: Mitleser) -> list[str]:
    """Wie die Raster aussehen, in Nummern: Daran sieht Claude, ob die Felder stimmen."""
    return mit.kern.gesehen({"felder": mit.felder, "fenster": mit.lauf.fenster}) if mit.lauf is not None else []
