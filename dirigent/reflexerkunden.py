"""Vor dem Üben probiert er aus, was hier überhaupt etwas bewirkt: Leertaste, Pfeile, ein paar Buchstaben, Klick, Mausort, je einmal, und was wirkte, noch einmal.

Ein Spiel verrät seine Fähigkeiten selten im Bild. Was der Nutzer oder die Seite darüber sagt, weiss Claude schon; der Rest steht hier, gemessen an dem, was sich ohne ihn bewegt: ob danach mehr geschieht, ob mehr oder
andere Flecken da sind, ob einer die Richtung wechselt. In Worten für Claude, denn wann eine Fähigkeit dem Ziel hilft, ist eine Frage an Claude und an die Stellschrauben (reflexdrehen).

Nur im Spielfeld, nur einzelne harmlose Tasten, nie in ein Textfeld, höchstens ERKUNDE_S lang. Jeder Handgriff geht durch dieselben Prüfungen wie sonst (Lauf._taste_ok, Lauf._klicke).
"""
from __future__ import annotations

import math

from .reflexe import Angehalten, flecke

EINGABEN = ("space", "left", "right", "up", "down", "w", "a", "s", "d", "e", "q", "f", "x")  # nie Enter, Tab, Escape, F-Tasten oder etwas mit Strg, Alt, Windows: Das verlässt das Spiel oder schickt etwas ab
LENKT = (("a", "d"), ("left", "right"), ("w", "s"), ("up", "down"))  # was gewöhnlich lenkt, je mit seinem Gegenteil: damit er nicht am Rand ansteht
TEXTFELD = frozenset({"edit", "combobox"})
ERKUNDE_S, HAELT_S, SCHAUT_S, RUHIG = 12.0, 0.24, 0.26, 3  # im Ganzen; so lange ist eine Taste unten, und so lange schaut er danach; so oft sieht er zuerst gleich lange nur zu
MEHR, WEIT_PX = 1.8, 14  # so viel mehr Regung als sonst fällt auf; um so viel anders als sonst muss ein Fleck ziehen


def gleich(a, b) -> bool:
    return max(abs(int(p) - int(q)) for p, q in zip(a, b)) <= 32


class Blick:
    """Was in einem kurzen Stück Zeit im Feld geschah. je: Farbe -> (wie viele Flecken mehr, wie viel grösser der grösste, wie weit er zog: nach rechts, nach unten; seine Grösse davor)."""

    def __init__(self, regung: float, davor: list, danach: list):
        self.regung, self.je = regung, {}
        for x, y, c, g in davor:  # die auffälligsten zuerst
            c = tuple(int(v) for v in c)
            if any(gleich(c, k) for k in self.je) or len(self.je) >= 8:
                continue
            vor, nach = [z for z in davor if gleich(z[2], c)], [z for z in danach if gleich(z[2], c)]
            if not nach:
                self.je[c] = (-len(vor), 0.0, 0.0, 0.0, max(z[3] for z in vor))
                continue
            a = max(vor, key=lambda z: z[3])
            b = min(nach, key=lambda z: math.hypot(z[0] - a[0], z[1] - a[1]) + 2 * abs(z[3] - a[3]))
            self.je[c] = (len(nach) - len(vor), max(z[3] for z in nach) / max(a[3], 1.0), b[0] - a[0], b[1] - a[1], a[3])


def wohin(dx: float, dy: float) -> str:
    waag, senk = "nach rechts" if dx > 0 else "nach links", "nach unten" if dy > 0 else "nach oben"
    return waag if abs(dx) > 2.2 * abs(dy) else senk if abs(dy) > 2.2 * abs(dx) else f"{waag} und {senk.removeprefix('nach ')}"


def auffaellig(ruhig: list[Blick], b: Blick) -> dict[tuple, str]:
    """Was lag ausserhalb dessen, was hier ohne ihn geschieht? (Art, Farbe, wohin) -> in Worten. Nur was beim zweiten Mal dasselbe ist, war kein Zufall."""
    aus, regung = {}, max(x.regung for x in ruhig)
    if b.regung > MEHR * regung + 0.004:
        aus["regung", None, ""] = f"es bewegt sich {b.regung / regung:.1f} Mal so viel wie sonst" if regung > 0.002 else "etwas bewegt sich, sonst stand alles still"
    for c, (mehr, mal, dx, dy, g) in b.je.items():
        sonst = [w for x in ruhig for k, w in x.je.items() if gleich(k, c)]
        if len(sonst) < len(ruhig) or any(w[0] or abs(w[1] - 1) > 0.1 for w in sonst):  # nicht immer zu sehen, oder es wird auch von selbst mehr, grösser oder kleiner: Darüber lässt sich nichts sagen
            continue
        (m0, m1), (g0, g1), (x0, x1), (y0, y1) = ((min(w[i] for w in sonst), max(w[i] for w in sonst)) for i in range(4))
        if mehr > m1 + 1 or mehr < m0 - 1 or mehr != 0 and m0 == m1 == 0 and g > 20:
            aus["zahl", c, mehr > 0] = f"{abs(mehr)} {'mehr' if mehr > 0 else 'weniger'} von der Farbe {c}"
        if mal and g > 12 and (mal < 0.85 * g0 or mal > 1.18 * g1):
            aus["groesse", c, mal > 1] = f"das Grösste in der Farbe {c} wird {'kleiner' if mal < 1 else 'grösser'} ({g:.0f} → {g * mal:.0f} Pixel)"
        ax, ay = dx - min(max(dx, x0), x1), dy - min(max(dy, y0), y1)  # so weit ausserhalb dessen, was er auch von selbst zieht
        streut, eigen = max(x1 - x0, y1 - y0), max(abs(x0), abs(x1), abs(y0), abs(y1))  # zieht es auch ohne ihn, muss es ein deutlicher Sprung sein
        if mal and math.hypot(ax, ay) > WEIT_PX + 1.5 * streut + 0.4 * eigen:
            aus["zieht", c, wohin(ax, ay)] = f"das in der Farbe {c} ({g:.0f} Pixel) zieht {wohin(ax, ay)}"
    return aus


class Erkunder:
    """Läuft anstelle eines Programms in einem Lauf (reflexe.Lauf). ergebnis: Eingabe -> in Worten, was danach anders war; "" für nichts Auffälliges."""
    benutzt, texte = frozenset(), {}

    def __init__(self, lauf, schon: set[str]):
        self.lauf, self.schon, self.ergebnis, self.abbruch, self.aus = lauf, schon, {}, "", False
        self.zaehler, self.durchgaenge = lauf.programm.zaehler, 0

    def neues_bild(self) -> None: pass

    # -- hinsehen --
    def _feld(self):
        feld = max((f for f in self.lauf.felder.values() if f.art != "bild"), key=lambda f: f.b * f.h, default=None)
        return self.lauf._hinsehen()[0] if feld is None else self.lauf._stueck(feld)

    def _blick(self, sekunden: float, tue=None) -> Blick:
        import numpy as np
        L, b = self.lauf, self.lauf.boden
        L._bild = None
        erst = self._feld()
        davor, ab, klein, regung = flecke(erst), b.uhr(), None, []
        schritt = max(2, round(min(erst.shape[:2]) / 90))
        klein = erst[::schritt, ::schritt].astype(np.int16)
        if tue is not None:
            tue()
        while b.uhr() - ab < sekunden:
            L._schlafe(0.05)
            L._bild = None
            bild = self._feld()
            jetzt = bild[::schritt, ::schritt].astype(np.int16)
            if jetzt.shape == klein.shape:
                regung.append(float((np.abs(jetzt - klein).max(axis=2) > 24).mean()))
            klein = jetzt
        danach = flecke(bild)
        self._letzte_regung = max(regung, default=0.0)
        return Blick(sum(regung) / max(len(regung), 1), davor, danach)

    def _aussen(self):
        """Was neben dem Feld steht: Ändert sich das, rollte die ganze Seite."""
        import numpy as np
        L = self.lauf
        bild = L._hinsehen(ganz=True)[0]
        L._bild = None
        maske = np.ones(bild.shape[:2], bool)
        for f in L.felder.values():
            maske[max(int(f.y) - 4, 0):int(f.y + f.h) + 4, max(int(f.x) - 4, 0):int(f.x + f.b) + 4] = False
        return np.where(maske[::6, ::6, None], bild[::6, ::6], 0).astype(np.int16)

    # -- tun --
    def _druecke(self, name: str):
        L = self.lauf

        def tue():
            kombi, _ = L._taste_ok(name)
            L._drueck(kombi)
            try:
                L._schlafe(HAELT_S)
            finally:
                L._hoch(kombi)
        return tue

    def _eingaben(self):
        L, feld = self.lauf, max((f for f in self.lauf.felder.values() if f.art != "bild"), key=lambda f: f.b * f.h, default=None)
        if L.fokus(frisch=True).typ in TEXTFELD:
            self.abbruch = "Der Cursor steht in einem Textfeld, darum drückte er keine Taste"
        else:
            lenken = {n for paar in LENKT for n in paar}
            eigene = [n for n in EINGABEN if n in lenken & self.schon][:2]
            for name in eigene:  # womit das Programm lenken will: Stimmt das überhaupt?
                yield name, self._druecke(name)
            lenkt = any(" zieht " in self.ergebnis.get(n, "") for n in eigene)
            for name in EINGABEN:
                if name not in self.schon and not (lenkt and name in lenken):  # lenkt er schon mit den einen, tun die anderen meist dasselbe
                    yield name, self._druecke(name)
        if feld is not None:
            x, y = feld.mitte()
            punkt = lambda px, py: (px / L.fx + L.ux, py / L.fy + L.uy)  # noqa: E731  so, wie ein Programm rechnet
            if not {"klick", "maus"} & self.schon:
                yield "maus links im Feld", lambda: L._maus(*punkt(feld.x + 0.15 * feld.b, y))
                yield "maus rechts im Feld", lambda: L._maus(*punkt(feld.x + 0.85 * feld.b, y))
            if "klick" not in self.schon:
                yield "klick in die Mitte", lambda: L._klicke(*punkt(x, y), None, "left_click", "klick")

    def laufe(self, welt=None, halt=None, uhr=None, verzeih=None) -> None:
        """Wird statt eines Programms gerufen; anhalten wirft wie immer."""
        import numpy as np
        L, b = self.lauf, self.lauf.boden
        ab, je, wirkte, still = b.uhr(), HAELT_S + SCHAUT_S, [], 0
        ruhig, aussen = [self._blick(je) for _ in range(RUHIG)], self._aussen()
        lebt = min(x.regung for x in ruhig) > 0.0005
        try:
            for name, tue in self._eingaben():
                if b.uhr() - ab > ERKUNDE_S - (len(wirkte) + 2) * je:
                    break
                was = auffaellig(ruhig, self._blick(je, tue))
                jetzt = self._aussen()
                if jetzt.shape == aussen.shape and float((np.abs(jetzt - aussen).max(axis=2) > 24).mean()) > 0.15:
                    self.ergebnis[name] = "rollt oder ändert die ganze Seite, nicht das Spiel: nicht brauchen"
                    self.abbruch = "Danach lag vielleicht alles anders, darum hörte er auf"
                    return
                self.ergebnis[name] = ""
                still = still + 1 if self._letzte_regung == 0 and lebt else 0
                if still >= 2:  # hier bewegte sich alles, und jetzt nichts mehr: Er ist dabei gestorben
                    self.aus = True
                    break
                if was:
                    self.ergebnis[name] = "nur einmal gesehen, " + self._worte(was, was)  # reicht die Zeit nicht für ein zweites Mal, steht es so da
                    wirkte.append((name, tue, was))
                L._schlafe(0.05)
            for name, tue, was in () if self.aus else sorted(reversed(wirkte), key=lambda w: not {a for a, _, _ in w[2]} & {"zahl", "groesse"}):  # noch einmal, andersherum: Zufall wiederholt sich selten, und was nur die Folge der Taste davor war, hat jetzt eine andere vor sich. Was mehr tut als lenken, zuerst: Danach ist vielleicht die Zeit um
                if b.uhr() - ab > ERKUNDE_S:
                    break
                nochmals = auffaellig(ruhig, self._blick(je, tue))
                self.ergebnis[name] = self._worte(was, nochmals)
                L._schlafe(0.1)
            self._im_lauf(je, ab, ruhig)
        except Angehalten as e:
            if e.grund not in ("gesperrt", "steht"):
                raise
            self.abbruch = f"Er hörte auf: {e.text}"
        if lebt and not self.aus:
            self.aus = self._blick(0.4).regung == 0  # vorher bewegte sich hier etwas, jetzt nichts mehr: Die Partie ist wohl vorbei

    def _im_lauf(self, je: float, ab: float, stehend: list[Blick]) -> None:
        """Manche Fähigkeit zeigt sich nur, während sich die Figur bewegt (ein Sprint, ein Sprung). Weiss er schon, womit man lenkt, probiert er den Rest dabei nochmals."""
        L, b = self.lauf, self.lauf.boden
        paar = next((p for p in LENKT if any(" zieht " in self.ergebnis.get(n, "") for n in p)), None)
        rest = [n for n, was in self.ergebnis.items() if not was and n in EINGABEN]
        if paar is None or not rest or self.aus or L.fokus(frisch=True).typ in TEXTFELD:
            return

        def dabei(lenkt: str, name: str = ""):
            def tue():
                kombi, _ = L._taste_ok(lenkt)
                L._drueck(kombi)
                if name:
                    L._schlafe(0.05)
                    self._druecke(name)()
            return tue

        def blick(i: int, name: str = "") -> Blick:
            try:
                return self._blick(je, dabei(paar[i % 2], name))
            finally:
                L.lass_alles()
        ruhig = [[blick(i + 2 * k) for k in range(2)] for i in range(2)]
        wechselt = [k for x in stehend for k, w in x.je.items() if w[0] or abs(w[1] - 1) > 0.1]  # diese Farben werden auch ohne ihn mehr, weniger, grösser oder kleiner
        for name in rest:
            if b.uhr() - ab > ERKUNDE_S + 3:
                return
            erst = auffaellig(ruhig[0], blick(0, name))
            nochmals = auffaellig(ruhig[1], blick(1, name)) if erst else {}
            arten = {(k[0], k[1]) for k in erst if k[0] == "regung" or not any(gleich(k[1], c) for c in wechselt)} & {(k[0], k[1]) for k in nochmals}  # die Richtung ist beim zweiten Mal die andere
            if arten:
                self.ergebnis[name] = f"während er {paar[0]} oder {paar[1]} hält, " + ", ".join(dict.fromkeys(v for k, v in nochmals.items() if (k[0], k[1]) in arten))

    @staticmethod
    def _worte(was: dict, nochmals: dict) -> str:
        return ", ".join(nochmals[k] for a in ("zahl", "groesse", "zieht", "regung") for k in was if k[0] == a and k in nochmals)

    def worte(self) -> list[str]:
        """Für Claude und für den Reflex: was wirkte, je ein Satz."""
        return [f"{name}: {was}" for name, was in self.ergebnis.items() if was]
