"""Eine Stelle im vorderen Fenster finden, hinscrollen und nachher alles wieder dorthin stellen, wo es war (zeigen.py). NOCH NIE UNTER WINDOWS GELAUFEN.

Ohne Maus und ohne Tasten: Windows sucht den Text (TextPattern, wie uia_text.py) und rollt ihn her (ScrollPattern, ScrollIntoView). Kennt das Programm nur einzelne Textstellen, rollt
ScrollItem sie her. Zu erwarten ist:
- Chrome, Edge, Brave, Firefox und Programme aus Webteilen: geht, auch in Bereichen, die für sich rollen. Ein PDF im Browser: sobald er dessen Text nennt.
- Word, Outlook, Editor: geht. Google Docs, Spiele und Bilder: nichts, dort ist der Text gemalt (dann bleibt das Rad, zeigen.py).

Er merkt sich von jedem Bereich, wie weit er gerollt war, und stellt nur zurück, was noch so steht, wie er es liess: Hat inzwischen jemand anders gerollt, bleibt es dabei.

Eine Ansicht gehört ganz ihrem Faden (zeigen.Faden): Was Windows hergibt, gilt nur dort. Hier wird nur gelesen und gerollt, nie geklickt, markiert oder getippt.
"""
from __future__ import annotations

import time

from . import uia, uia_text
from . import windows as w
from .uia_text import ANFANG, ENDE, MAX
from .zeigen import Fund, drin, finde_text, huelle, zeilen_aus, zusammen

ROLLEN, HOLEN = 10004, 10017  # UIA_ScrollPatternId, UIA_ScrollItemPatternId
OHNE = -1.0  # UIA_ScrollPatternNoScroll: diese Richtung bleibt
GLEITEN_S, GLEITEN_MAX_S, SCHRITT_S = 0.25, 1.5, 0.012  # so lange gleitet die Seite mindestens und höchstens, und so oft stellt er sie dabei weiter: Man soll sehen, ob es nach oben oder unten geht
ABSATZ, STUFEN = 4, 14  # TextUnit_Paragraph; wo es keinen Rollbalken gibt, geht es in so vielen Stufen
RUHIG_S = 0.6  # so lange darf es dauern, bis Windows die neue Lage nennt
GLEICH = 0.3  # Prozent: So weit darf ein Bereich abweichen und gilt noch als dort, wo er ihn liess


class Roller:
    """Ein Bereich, der sich hinauf und hinunter rollen lässt."""

    def __init__(self, control, muster):
        self.c, self.muster = control, muster
        self.anfang = self.soll = self.wo()

    def wo(self) -> float:
        return float(self.muster.CurrentVerticalScrollPercent)

    def kasten(self) -> tuple[int, int, int, int]:
        r = self.c.BoundingRectangle
        return r.left, r.top, r.right, r.bottom

    def _rest(self) -> tuple[float, float]:
        """(So hoch ist der sichtbare Teil, so viel ist weggerollt), in Pixeln."""
        sicht = float(self.muster.CurrentVerticalViewSize)
        _, o, _, u = self.kasten()
        return float(u - o), (u - o) * (100.0 / sicht - 1.0) if 0 < sicht < 100 else 0.0

    def weit(self, pixel: float) -> float:
        """So viele Prozent sind es, damit der Inhalt um so viele Pixel höher steht."""
        rest = self._rest()[1]
        return pixel / rest * 100.0 if rest > 0 else 0.0

    def etwa(self, anteil: float) -> float:
        """Wo ungefähr etwas steht, das nach so viel vom ganzen Text kommt (0 bis 1), in Prozent."""
        sicht, rest = self._rest()
        return (anteil * (sicht + rest) - 0.38 * sicht) / rest * 100.0 if rest > 0 else 0.0

    def nach(self, ziel: float, weiter=lambda: True) -> None:
        """Gleitet hin: je weiter, desto länger, sanft los und sanft an."""
        von, ziel = self.wo(), min(max(ziel, 0.0), 100.0)
        sicht, rest = self._rest()
        dauer = min(GLEITEN_S + 0.3 * (abs(ziel - von) / 100 * rest / max(sicht, 1.0)) ** 0.5, GLEITEN_MAX_S)
        start, t = time.monotonic(), 0.0
        while t < 1.0 and weiter():
            t = min((time.monotonic() - start) / dauer, 1.0) if dauer > 0 else 1.0
            self.muster.SetScrollPercent(OHNE, von + (ziel - von) * (4 * t ** 3 if t < 0.5 else 1 - (2 - 2 * t) ** 3 / 2))
            time.sleep(SCHRITT_S)
        self.soll = self.wo()

    def steht(self) -> bool:
        return abs(self.wo() - self.soll) <= GLEICH


class Ansicht:
    """Das vordere Fenster, solange er darin zeigt."""

    def __init__(self):
        self.hwnd = w.user32.GetForegroundWindow()
        self.auto = uia._auto()
        self.wurzel = None if self.hwnd in uia.EIGENE_HWNDS or uia._pid(self.hwnd) in uia.APP_PIDS | uia.EIGENE_PIDS else self.auto.ControlFromHandle(self.hwnd)
        self.roller: dict[tuple, Roller] = {}
        dpi = getattr(w.user32, "GetDpiForWindow", None)
        self.skala = ((dpi(self.hwnd) if dpi is not None else 0) or 96) / 96  # wie gross Windows dort alles zeichnet
        self.grund = ""  # fürs Protokoll: woran es lag, dass er nichts zeigen konnte
        self._texte: list[tuple] | None = None  # (Control, Muster, ganzer Bereich, Text), das grösste Dokument zuerst
        self._anker: tuple | None = None  # ohne Rollbalken: (Muster, was zuoberst stand, was zuoberst steht, seit er rollte, wie viele Absätze dazwischen liegen)

    def adresse(self) -> str:
        """Was in der Adresszeile steht: Auf einer gesperrten Seite zeigt er nichts."""
        return "" if self.wurzel is None else uia_text._adresse(self.auto, self.wurzel, time.monotonic() + 1.5)

    # -- finden ---------------------------------------------------------------------------------------------------------------
    def zeige(self, wortlaut: str, davor=lambda: None, weiter=lambda: True) -> Fund | None:
        """Die Stelle, wenn es sie gibt und sie danach zu sehen ist, in echten Pixeln. davor: gleich rollt es. weiter: False heisst sofort aufhören."""
        if self.wurzel is None:
            self.grund = "eigenes Fenster"
            return None
        self.grund = "nicht im Text" if any(text.strip() for *_, text in self._dokumente()) else "Windows nennt keinen Text"
        for c, muster, ganz, text in self._dokumente():
            if not (stellen := finde_text(text, wortlaut)):
                continue
            a, e = self._naechste(muster, ganz, stellen)
            if (stueck := self._bereich(ganz, text[:a], text[a:e])) is None:
                self.grund = "gefunden, aber Windows gibt die Stelle nicht her"
                continue
            if (fund := self._hin(muster, stueck, davor, weiter, ganz, text, a)) is not None:
                return fund
            self.grund = "gefunden, aber nicht zu sehen"
        return self._einzeln(wortlaut, davor, weiter)

    def _dokumente(self) -> list[tuple]:
        if self._texte is None:
            self._texte = []
            for c in uia_text._kandidaten(self.auto, self.wurzel):
                try:
                    if muster := c.GetPattern(uia_text.TEXTMUSTER):
                        muster = getattr(muster, "pattern", muster)
                        ganz = muster.DocumentRange
                        self._texte.append((c, muster, ganz, uia_text._umbruch(ganz.GetText(MAX) or "")))
                except Exception:  # COM: Dieses Element antwortet nicht
                    continue
        return self._texte

    @staticmethod
    def _naechste(muster, ganz, stellen: list[tuple[int, int]]) -> tuple[int, int]:
        """Steht der Wortlaut mehrmals da: die Stelle, die dem am nächsten ist, was der Nutzer gerade sieht."""
        if len(stellen) < 2:
            return stellen[0]
        try:
            sicht = muster.GetVisibleRanges()
            von, bis = uia_text._bis(ganz, sicht.GetElement(0), ANFANG), uia_text._bis(ganz, sicht.GetElement(sicht.Length - 1), ENDE)
        except Exception:  # nur, welche zuerst
            return stellen[0]
        return min(stellen, key=lambda s: max(von - s[0], s[1] - bis, 0))

    @staticmethod
    def _bereich(ganz, davor: str, alt: str):
        """Dieses Stück Text bei Windows. Lässt es sich nicht als Ganzes fassen, seine erste Zeile."""
        for finde in (uia_text._gesucht, uia_text._abgezaehlt):
            try:
                stueck = finde(ganz, davor, alt)
                if stueck is not None and uia_text._eng(stueck.GetText(MAX) or "") == uia_text._eng(alt):
                    return stueck
            except Exception:  # dieses Programm kann es nicht: der andere Weg
                continue
        erste = next(z for z in alt.split("\n") if z.strip())
        try:
            return uia_text._fund(ganz, erste, (davor + alt).count(erste, 0, len(davor) + alt.index(erste)))
        except Exception:
            return None

    @staticmethod
    def _kaesten(stueck) -> list[tuple]:
        """Wo dieses Stück Text gerade steht, in echten Pixeln."""
        q = [round(v) for v in (stueck.GetBoundingRectangles() or ())]
        return [(l, o, l + b, o + h) for l, o, b, h in zip(*[iter(q)] * 4) if b > 0 and h > 0]

    # -- für den Lesestab (lesestab.py): Hier rollt nichts --------------------------------------------------------------------
    def texte(self) -> list[str]:
        """Was Windows im vorderen Fenster an Text nennt, das grösste Dokument zuerst. Im eigenen Fenster nichts."""
        return [] if self.wurzel is None else [text for *_, text in self._dokumente()]

    def naechste(self, nr: int, stellen: list[tuple[int, int]]) -> tuple[int, int]:
        """Von mehreren Stellen im Text nr die, die dem am nächsten ist, was der Nutzer gerade sieht."""
        _, muster, ganz, _ = self._dokumente()[nr]
        return self._naechste(muster, ganz, stellen)

    def zu_sehen(self, nr: int, a: int, e: int) -> Fund | None:
        """Was von diesem Stück des Texts nr ist gerade zu sehen?"""
        _, _, ganz, text = self._dokumente()[nr]
        if (stueck := self._bereich(ganz, text[:a], text[a:e])) is None or not (da := self._kaesten(stueck)):
            return None
        sicht = self._sicht(self._rollbare(self.auto.Control.CreateControlFromElement(stueck.GetEnclosingElement())))
        zeilen = zeilen_aus(zusammen(q, sicht) for q in da if drin(q, sicht))
        return Fund(huelle(zeilen), min(q[3] - q[1] for q in da), sicht, False, zeilen, self.skala) if zeilen else None

    # -- hin --------------------------------------------------------------------------------------------------------------------
    def _rollbare(self, control) -> list[Roller]:
        """Was darum herum rollt, das Innerste zuerst. Jeden Bereich merkt er sich beim ersten Mal, bevor er etwas daran ändert."""
        aus, c = [], control
        for _ in range(80):
            if c is None:
                break
            try:
                if (muster := c.GetPattern(ROLLEN)) and (muster := getattr(muster, "pattern", muster)).CurrentVerticallyScrollable:
                    kennung = tuple(c.GetRuntimeId())
                    aus.append(self.roller.get(kennung) or self.roller.setdefault(kennung, Roller(c, muster)))
            except Exception:  # hier rollt nichts, was er kennt
                pass
            if uia._typ(c) == "window":
                break
            c = c.GetParentControl()
        return aus

    def _sicht(self, rollbare: list[Roller]) -> tuple[int, int, int, int]:
        """Wo Inhalt zu sehen ist: das Fenster, und darin jeder Bereich, in dem die Stelle liegt."""
        r = w.rahmen(self.hwnd)
        aus = (r.left, r.top, r.right, r.bottom)
        for q in rollbare:
            aus = zusammen(aus, q.kasten()) or aus
        return aus

    def _ruhig(self, miss) -> list[tuple]:
        ende, da = time.monotonic() + RUHIG_S, miss()
        while time.monotonic() < ende:
            time.sleep(0.05)
            if (neu := miss()) == da and da:
                break
            da = neu
        return da

    def _hin(self, muster, stueck, davor, weiter, ganz, text: str, ab: int) -> Fund | None:
        element = self.auto.Control.CreateControlFromElement(stueck.GetEnclosingElement())
        rollbare = self._rollbare(element)

        def miss() -> list[tuple]:
            return self._kaesten(stueck)
        if not rollbare and self._anker is None:
            try:
                self._anker = (muster, muster.GetVisibleRanges().GetElement(0).Clone(), None, 0)
            except Exception:  # dann kommt es nachher nicht zurück, und darum rollt er hier gar nicht erst
                pass

        def her() -> None:
            if self._anker is not None:
                hier = muster.GetVisibleRanges().GetElement(0).Clone()
                weg = text.count("\n", 0, ab) - text.count("\n", 0, uia_text._bis(ganz, hier, ANFANG))
                self._blaettere(hier, weg, weiter)
                if not weiter():
                    return
            stueck.ScrollIntoView(True)
            if self._anker is not None:
                self._anker = (muster, self._anker[1], muster.GetVisibleRanges().GetElement(0).Clone(), self._anker[3] + weg)
        r = element.BoundingRectangle
        return self._holen(miss, (r.left, r.top, r.right, r.bottom), her if rollbare or self._anker is not None else None, rollbare, davor, weiter, ab / max(len(text), 1))

    @staticmethod
    def _blaettere(von, absaetze: int, weiter=lambda: True) -> None:
        """Ohne Rollbalken, den er kennt (Word): in Stufen von Absatz zu Absatz, damit man sieht, wohin es geht. Kann das Programm das nicht, springt es eben."""
        stufen = min(abs(absaetze), STUFEN)
        try:
            for i in range(1, stufen):
                if not weiter():
                    return
                q = von.Clone()
                q.Move(ABSATZ, round(absaetze * i / stufen))
                q.ScrollIntoView(True)
                time.sleep(4 * SCHRITT_S)
        except Exception:
            return

    def _holen(self, miss, ungefaehr: tuple, her, rollbare: list[Roller], davor, weiter, anteil: float | None = None) -> Fund | None:
        """Ist die erste Zeile zu sehen, bleibt alles, wie es ist. Sonst gleitet der innerste Bereich hin, und wo das nicht reicht, holt Windows sie selbst."""
        sicht, gerollt = self._sicht(rollbare), False
        da = miss()
        if not (da and drin(da[0], sicht)):
            davor()
            gerollt = True
            wo = da[0] if da else ungefaehr if ungefaehr[3] - ungefaehr[1] < sicht[3] - sicht[1] else None  # der Absatz, in dem sie steht; das ganze Dokument sagt nicht, wohin
            if rollbare and wo is not None and weiter():
                self._mitte(rollbare[0], wo, sicht, weiter)
                da = self._ruhig(miss)
            elif rollbare and anteil is not None and weiter():  # nur, wie weit hinten im Text: zuerst dorthin, dann genau
                rollbare[0].nach(rollbare[0].etwa(anteil), weiter)
                if da := self._ruhig(miss):
                    self._mitte(rollbare[0], da[0], sicht, weiter)
                    da = self._ruhig(miss)
            if weiter() and her is not None and not (da and drin(da[0], sicht)):
                her()
                da = self._ruhig(miss)
                for q in rollbare:
                    q.soll = q.wo()
                if rollbare and da:  # zuoberst läge es vielleicht unter einer Kopfzeile, die stehen bleibt
                    self._mitte(rollbare[0], da[0], sicht, weiter)
                    da = self._ruhig(miss)
        zeilen = zeilen_aus(k for q in da if (k := zusammen(q, sicht)))
        if not zeilen or not drin(da[0], sicht):
            return None
        return Fund(huelle(zeilen), min(q[3] - q[1] for q in da), sicht, gerollt, zeilen, self.skala)

    @staticmethod
    def _mitte(roller: Roller, zeile: tuple, sicht: tuple, weiter) -> None:
        """Etwas über die Mitte: Darunter steht meist, was dazugehört."""
        weg = zeile[1] - (sicht[1] + 0.38 * (sicht[3] - sicht[1]))
        if abs(weg) > 4 and (prozent := roller.weit(weg)):
            roller.nach(roller.wo() + prozent, weiter)

    def _einzeln(self, wortlaut: str, davor, weiter) -> Fund | None:
        """Ohne Textmuster: das Element, dessen Name den Wortlaut enthält."""
        try:
            stellen = uia_text._alle(self.wurzel.Element, uia_text.STELLE)
        except uia_text.Unsicher:  # zu viele
            return None
        e = next((e for e in stellen if finde_text(e.CurrentName or "", wortlaut)), None)
        if e is None:
            return None
        c = self.auto.Control.CreateControlFromElement(e)

        def miss() -> list[tuple]:
            r = c.BoundingRectangle
            return [(r.left, r.top, r.right, r.bottom)] if r.right > r.left and r.bottom > r.top and not c.IsOffscreen else []
        rollbare, holen = self._rollbare(c), c.GetPattern(HOLEN)
        r = c.BoundingRectangle
        return self._holen(miss, (r.left, r.top, r.right, r.bottom), getattr(holen, "pattern", holen).ScrollIntoView if holen and rollbare else None, rollbare, davor, weiter)

    # -- zurück ------------------------------------------------------------------------------------------------------------------
    def steht(self) -> bool:
        """Steht alles noch so, wie er es liess? Ein Rollbalken, ein Finger und die Seite selbst zählen mit: Gefragt wird, wo es ist, nicht wer es war."""
        if not all(q.steht() for q in self.roller.values()):
            return False
        if self._anker is None or self._anker[2] is None:
            return True
        muster, _, liess, _ = self._anker
        return muster.GetVisibleRanges().GetElement(0).CompareEndpoints(ANFANG, liess, ANFANG) == 0

    def zurueck(self) -> bool:
        """Alles wieder dorthin, wo es war. False: Jemand rollte inzwischen selbst, dann bleibt es, wie es ist."""
        if not self.steht():
            return False
        bewegt = [q for q in self.roller.values() if abs(q.soll - q.anfang) > 0.01]
        for q in reversed(bewegt):  # das Äussere zuerst, und auch zurück gleitet es
            q.nach(q.anfang)
        if self._anker is not None and self._anker[2] is not None:
            muster, zuerst, _, weg = self._anker
            self._blaettere(muster.GetVisibleRanges().GetElement(0).Clone(), -weg)
            zuerst.ScrollIntoView(True)
            self._anker = (muster, zuerst, None, 0)
        return True
