"""Ziele, die sich bewegen: Wo sind sie, wenn der Klick ankommt, traf er, und welches ist noch dasselbe?

Bis hierher klickte ein Reflex dorthin, wo das Ziel im Bild stand, und das Bild ist beim Klick schon einige Hundertstel alt. Danach sah er es ein Stück weiter wieder und klickte gleich nochmals, obwohl die Seite den ersten
Klick nur noch nicht gezeigt hatte. Darum bekommt jeder Fleck eine Spur über die Bilder: Aus ihr kommen Vorhalten, "schon geklickt" und das Urteil, ob es ein Treffer war (die Spur hört auf) oder nicht (sie läuft weiter).
"""
from __future__ import annotations

import math

ZIEHT_AB = 25.0  # so viele Pixel je Sekunde: Darunter liegt es still, und der Ort im Bild stimmt
STUFEN = (0.02, 0.035, 0.005, 0.05)  # so weit hinkt der Bildschirm der Seite nach: Welche davon trifft, zeigt sich beim Klicken
FRIST_S, FRIST_MAX_S = 0.22, 0.6  # so lange nach einem Klick zeigt die Seite vielleicht noch das Ziel von davor: bevor er weiss, wie schnell sie antwortet


class Spur:
    def __init__(self, um: float, x: float, y: float, farbe, gross: float, v=None):
        self.x, self.y, self.farbe, self.gross, self.um, self.v = x, y, farbe, gross, um, v or (0.0, 0.0)
        self.war, self.bilder, self.klick = [(um, x, y)], 1, None  # klick: wann er darauf klickte und noch nicht weiss, ob er traf
        self.stetig = 0  # so oft hintereinander zog es gleich weiter wie davor: Ein neues Ziel gleich daneben sieht sonst aus wie eines, das umherzieht

    @property
    def regt_sich(self) -> bool:
        return self.bilder > 1 and math.hypot(*self.v) > ZIEHT_AB

    def dort(self, um: float) -> tuple[float, float]:
        return self.x + self.v[0] * (um - self.um), self.y + self.v[1] * (um - self.um)

    def sah(self, um: float, x: float, y: float, gross: float) -> None:
        dt = max(um - self.um, 1e-3)
        jetzt = (x - self.x) / dt, (y - self.y) / dt
        tempo = math.hypot(*jetzt)
        self.stetig = self.stetig + 1 if self.bilder > 1 and tempo > ZIEHT_AB and math.hypot(jetzt[0] - self.v[0], jetzt[1] - self.v[1]) * dt < 3 + 0.35 * tempo * dt else 0
        if self.bilder > 1 and math.hypot(jetzt[0] - self.v[0], jetzt[1] - self.v[1]) * dt > 5 + 0.35 * math.hypot(*self.v) * dt:  # abgeprallt
            self.war = self.war[-1:]
        self.war = [w for w in self.war if um - w[0] < 0.25][-5:] or [(self.um, self.x, self.y)]
        self.war.append((um, x, y))
        (t0, x0, y0), weit = self.war[0], max(um - self.war[0][0], 1e-3)
        self.v = (x - x0) / weit, (y - y0) / weit
        if len(self.war) >= 4:  # fliegt es im Bogen oder bremst es, gilt das Tempo von jetzt, nicht das mittlere
            m = self.war[len(self.war) // 2]
            erst, dann = max(m[0] - t0, 1e-3), max(um - m[0], 1e-3)
            for i in (0, 1):
                a, b = (m[1 + i] - (x0, y0)[i]) / erst, ((x, y)[i] - m[1 + i]) / dann
                if abs(b - a) * dann > 2.5:
                    self.v = tuple(b + (b - a) * dann / (erst + dann) if k == i else v for k, v in enumerate(self.v))
        if math.hypot(x - x0, y - y0) < 2.5:  # ein Pixel hin und her ist keine Bewegung
            self.v = 0.0, 0.0
        for i in range(1, len(self.war) - 2):  # ein Sprung, und seither liegt es still: Das ist ein neues Ziel gleich neben dem alten
            t1, x1, y1 = self.war[i]
            if (weg := math.hypot(x - x1, y - y1)) < 2.5 and math.hypot(*self.v) * (um - t1) > weg + 2.5:
                self.war, self.v, self.stetig = self.war[i:], (0.0, 0.0), 0
                break
        self.x, self.y, self.um, self.gross, self.bilder = x, y, um, gross, self.bilder + 1


class Verfolger:
    """Alle Flecken, nach denen das Programm sucht. aehnlich(a, b): dieselbe Farbe?"""

    def __init__(self, aehnlich):
        self.aehnlich, self.spuren, self.um = aehnlich, [], -1e9
        self.stufen = {s: [1.0 if i else 2.0, 1.0] for i, s in enumerate(STUFEN)}  # wie weit vorhalten -> [getroffen, daneben]
        self.offen: list[dict] = []  # Klicks auf ziehende Ziele, deren Wirkung noch nicht zu sehen ist
        self.getroffen = self.daneben = 0
        self.antworten: list[float] = []  # so lange dauerte es vom Klick, bis das Ziel weg war
        self.sah_ziehen = False
        self.tempi: list[float] = []  # wie schnell die letzten Ziele zogen

    def sieh(self, um: float, flecken: list, urteil=lambda k, traf, um: None) -> None:
        """flecken: (x, y, Farbe, Grösse) aus dem Bild von um."""
        if um <= self.um:
            return
        paare = []
        for i, z in enumerate(flecken):
            for k, s in enumerate(self.spuren):
                (x, y), dt = s.dort(um), um - s.um
                weit = math.hypot(z[0] - x, z[1] - y)
                if weit <= (10 + 0.35 * s.gross + 120 * dt if s.bilder > 1 else 12 + 0.5 * s.gross + 700 * dt) and self.aehnlich(z[2], s.farbe) and 0.5 < z[3] / max(s.gross, 1) < 2:
                    paare.append((weit, i, k))
        vergeben, genommen = {}, set()
        for weit, i, k in sorted(paare):
            if i not in vergeben and k not in genommen:
                vergeben[i] = self.spuren[k]
                genommen.add(k)
        prallt = sorted((math.hypot(z[0] - s.x, z[1] - s.y), i, k) for i, z in enumerate(flecken) if i not in vergeben for k, s in enumerate(self.spuren) if k not in genommen and s.regt_sich and self.aehnlich(z[2], s.farbe))
        for weit, i, k in prallt:  # nicht dort, wo es hinwollte, aber so weit, wie es kam: Es ist abgeprallt
            s = self.spuren[k]
            if i not in vergeben and k not in genommen and weit <= 6 + 1.3 * math.hypot(*s.v) * (um - s.um) and um - s.um < 0.15:
                vergeben[i] = s
                genommen.add(k)
        neu = []
        for i, z in enumerate(flecken):
            if (s := vergeben.get(i)) is None:
                s = Spur(um, *z)
            else:
                s.sah(um, z[0], z[1], z[3])
            if s.bilder == 3:
                self.tempi = [*self.tempi, math.hypot(*s.v)][-12:]
            self.sah_ziehen = self.sah_ziehen or s.stetig > (um - self.um > 0.07) and s.regt_sich  # kamen die Bilder langsam, muss es zweimal stimmen: Einmal liegen auch drei neue Ziele zufällig in einer Reihe
            neu.append(s)
        for k, s in enumerate(self.spuren):
            if k not in genommen and um - s.um < 0.12 and s.klick is None:  # kurz verdeckt
                neu.append(s)
        self.spuren, self.um = neu, um
        self._urteile(um, flecken, urteil)

    def _urteile(self, um: float, flecken: list, urteil) -> None:
        noch = []
        for k in self.offen:
            s = k["spur"]
            if um <= k["um"]:
                noch.append(k)
            elif s.um < um and any(math.hypot(z[0] - x, z[1] - y) < 1.3 * s.gross and self.aehnlich(z[2], s.farbe) for x, y in (s.dort(um),) for z in flecken):  # dort zieht ein anderes gerade darüber: Das sagt nichts
                continue
            elif s.um < um:  # die Spur hört auf: getroffen
                self._zaehle(k, True)
                self.antworten = [*self.antworten, um - k["um"]][-9:]
                urteil(k, True, um)
            elif um - k["um"] > self.frist():  # sie läuft weiter
                s.klick = None
                self._zaehle(k, False)
                urteil(k, False, um)
            else:
                noch.append(k)
        self.offen = noch

    def _zaehle(self, k: dict, traf: bool) -> None:
        self.stufen[k["stufe"]][0 if traf else 1] += 1
        self.getroffen, self.daneben = self.getroffen + traf, self.daneben + (not traf)

    def frist(self) -> float:
        a = sorted(self.antworten)
        return min(max(2.5 * a[len(a) // 2] + 0.03, 0.11), FRIST_MAX_S) if len(a) >= 3 else FRIST_S  # zu früh aufgegeben, klickt er nochmals dorthin, wo schon nichts mehr ist

    def finde(self, x: float, y: float) -> Spur | None:
        """Die Spur, die genau an diesem Ort endet: Er kommt aus demselben Bild."""
        return next((s for s in self.spuren if abs(s.x - x) < 1.0 and abs(s.y - y) < 1.0), None)

    def gemaechlich(self, s: Spur, dauert: float) -> bool:
        """Zieht hier alles so langsam, dass ein neues Ziel auch ohne Vorhalten noch unter dem Klick liegt? Dann braucht er nicht zuerst zu sehen, wohin es zieht."""
        return len(t := sorted(self.tempi)) >= 3 and t[round(0.8 * (len(t) - 1))] * dauert < 0.27 * s.gross

    def zieht(self, s: Spur) -> bool:
        return s.regt_sich and (s.stetig > 0 or self.sah_ziehen)

    def vergiss(self, x: float, y: float) -> None:
        """Hier klickte er auf etwas, das still liegt: Was danach in der Nähe auftaucht, ist ein anderes."""
        self.spuren = [s for s in self.spuren if s is not self.finde(x, y)]

    def schon(self, x: float, y: float) -> bool:
        return (s := self.finde(x, y)) is not None and s.klick is not None

    def stufe(self) -> float:
        return max(self.stufen, key=lambda s: self.stufen[s][0] / sum(self.stufen[s]))

    @staticmethod
    def ganz_da(s: Spur, rahmen) -> tuple[bool, bool]:
        """Ist es waagrecht und senkrecht ganz im Feld? Kommt es eben erst herein, ist nur ein Teil davon zu sehen: Dann ist dessen Mitte dem Rand näher als sein halber Durchmesser, ohne dass es dort umkehrt."""
        l, o, r, u = rahmen
        halb = 0.44 * s.gross - 1  # was am Rand abprallt, kommt ihm genau so nah; gemessen ist die Grösse nur auf ein paar Pixel
        return l + halb <= s.x <= r - halb, o + halb <= s.y <= u - halb

    def ziele(self, s: Spur, an: float, stufe: float, rahmen) -> tuple[float, float]:
        """Wo ist das Ziel, wenn der Klick um an ankommt? Am Rand des Felds (links, oben, rechts, unten) prallt es ab, sonst wäre es dort weg."""
        x, y = s.dort(an + stufe)
        l, o, r, u = rahmen
        halb = s.gross / 2
        waag, senk = self.ganz_da(s, rahmen)
        if waag:
            x = 2 * (l + halb) - x if x < l + halb else 2 * (r - halb) - x if x > r - halb else x
        if senk:
            y = 2 * (o + halb) - y if y < o + halb else 2 * (u - halb) - y if y > u - halb else y
        return min(max(x, l + 1), r - 2), min(max(y, o + 1), u - 2)

    def geklickt(self, s: Spur, um: float, stufe: float, **mehr) -> None:
        s.klick = um
        self.offen.append({"spur": s, "um": um, "stufe": stufe, **mehr})
