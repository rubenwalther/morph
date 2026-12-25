"""Tat ein Handgriff etwas? Für Reflexe (reflexe.Lauf), ohne zu wissen, worum es geht: kein Spiel, keine Seite, keine Farbe steht hier.

Anlass (24.12.2026): Ein Reflex klickte beim Üben 68 Sekunden lang ins Leere, dreimal so schnell wie der gute, und weil nur Handgriffe je Sekunde zählten, sah das besser aus. Darum gilt für jeden
Handgriff: Er wirkte, oder er zählt dagegen. Und weil manches nur Klicks annimmt und manches nur Tasten, zählt jede Bedienung für sich.

Verglichen wird das Bild vor dem Handgriff mit denen danach, grob, in kleinen Blöcken:
- Was sich von selbst ändert, auch wenn er gerade nichts tut (Uhr, Werbung, ein Film), zählt nicht. Das weiss er aus der Zeit, bevor es losging (vorher), sonst aus einer kurzen Gegenprobe: einmal je
  Bedienung hält er vier Zehntel still, und bewegt sich dort dasselbe gleich oft weiter, war es nicht seine Hand. (Ein Stein, der auch von selbst fällt, bewegt sich unter seiner Hand viel öfter.)
- Gilt ein Handgriff einer Stelle (eine Zelle, x und y), soll sich dort etwas tun. Ändert sich immer nur dieselbe kleine Ecke anderswo, ist das ein Zähler, vielleicht der für Fehlklicks: zählt nicht.
- Bewegt sich fast alles von selbst, weiss er es nicht. Dann behauptet er auch nichts.
Bilder macht dieses Modul nie selbst; es sieht, was der Lauf ohnehin fotografiert.
"""
from __future__ import annotations

PROBEN, BLOCK = 110, 6  # so viele Punkte je kürzere Seite sieht er an, in Blöcken zu 6 mal 6
ANDERS = 24  # so viel heller oder dunkler ist ein Punkt anders
ERSETZT = 0.12  # so viel vom Ganzen ist anders als im Spiel: Dann steht wohl etwas anderes da
UMBRUCH, UMBRUCH_MAL, UMBRUCH_AB = 0.1, 5.0, 12  # so viel vom Ganzen, und so viel mehr als sonst, ändert sich auf einmal: Dann ist etwas zu Ende. So viele Änderungen kennt er vorher
UNRUHE = 0.35  # bewegt sich mehr davon von selbst, lässt sich nichts sagen
ZAEHLER_AB, ECKE = 4, 0.1  # nach so vielen Handgriffen erkennt er, dass sich nur eine Ecke ändert; so viel vom Ganzen ist noch eine


class Wirkung:
    def __init__(self):
        self.arten: dict[str, list[int]] = {}  # Bedienung ("klick", "taste left") -> [wirkte, ohne Wirkung, davon zuletzt hintereinander]
        self.treffer = self.fehl = self.hintereinander = 0  # hintereinander: ohne Wirkung, über alle Bedienungen
        self.unklar = False  # es bewegt sich zu viel von selbst
        self.antwort, self.antworten = 0.0, []  # so lange dauerte es zuletzt, bis man etwas sah; und jedes Mal
        self._letztes = None  # (grobes Bild, wann)
        self._offen: list[dict] = []
        self._selbst = None  # diese Blöcke bewegen sich von selbst, das steht fest
        self._hand_um = -1e9
        self.geprueft: set[str] = set()  # bei diesen Bedienungen steht fest, dass die Wirkung von ihnen kam
        self._vorher = None  # diese Blöcke bewegten sich, bevor es losging, von selbst; None: Das weiss er nicht
        self._unruhe = [0, 0.0]  # wie oft er hinsah, ohne etwas zu tun, und wie viel davon sich dabei änderte
        self._belege: dict[str, list] = {}  # Bedienung -> welche Blöcke sich danach änderten, solange es nie dort war, wo sie hingriff
        self._zielt: set[str] = set()  # diese Bedienungen gelten einer Stelle
        self._still = None  # während der Gegenprobe: was sich seither bewegte
        self._still_seit = 0.0
        self.selbst_bewegt = False  # auch ohne ihn regt sich hier etwas
        self.dort = 0  # so oft wirkte es genau dort, wo er hingriff
        self.ohne: set[str] = set()  # diese zählt er nicht, weil niemand sagen kann, ob sie wirken
        self._dort_je: dict[str, int] = {}  # und je Bedienung: Wirkt sie sonst immer genau dort, ist eine Änderung anderswo nicht von ihr
        self._mass: list[float] = []  # wie viel sich sonst auf einmal ändert
        self.umbruch = None  # das grobe Bild, bevor sich plötzlich viel mehr änderte als je zuvor
        self._im_spiel = None  # so sah es beim letzten Handgriff aus, der wirkte
        self.von = self.bis = None  # der erste Handgriff und der letzte, der wirkte
        self._beleg_um: dict[str, list[float]] = {}  # und aus welchem Bild jeder Beleg stammt: Drei aus demselben sind nur einer
        self._regungen: list[float] = []  # wann sich zuletzt etwas änderte
        self._seit: dict[str, float] = {}  # Bedienung -> ihr erster Handgriff

    # -- was der Lauf meldet --
    def hand(self, art: str, um: float, stelle: tuple[float, float] | None = None) -> None:
        """Ein Handgriff ist getan. stelle: in Pixeln dieses Bildausschnitts, wenn dort etwas geschehen soll."""
        self._hand_um = um
        self._seit.setdefault(art, um)
        if stelle is not None and art not in self.arten:
            self._zielt.add(art)
        if self._letztes is not None:
            self._offen = [*self._offen, {"art": art, "um": um, "vor": self._letztes[0], "stelle": stelle}][-40:]

    def genau_dort(self, art: str) -> None:
        self.dort, self._dort_je[art] = self.dort + 1, self._dort_je.get(art, 0) + 1

    def zaehle(self, art: str, wirkte: bool, nach_s: float = 0.0) -> None:
        """Das Ergebnis eines Handgriffs, von hier oder von jemandem, der es genauer weiss (Lauf._wie_wirkte_es)."""
        a = self.arten.setdefault(art, [0, 0, 0])
        if wirkte:
            a[0], a[2], self.hintereinander, self.treffer = a[0] + 1, 0, 0, self.treffer + 1
            if self._letztes is not None:
                self._im_spiel, self.bis = self._letztes
            self.antwort = nach_s if not self.antwort else 0.7 * self.antwort + 0.3 * nach_s
            self.antworten = [*self.antworten[-99:], nach_s]
        else:
            a[1], a[2], self.hintereinander, self.fehl = a[1] + 1, a[2] + 1, self.hintereinander + 1, self.fehl + 1

    def vorher(self, davor, jetzt) -> None:
        """Zwei Bilder desselben Ausschnitts, zwischen denen niemand etwas tat und mindestens eine Sekunde lag: Was anders ist, bewegt sich von selbst. Ist fast alles anders, begann inzwischen etwas Neues."""
        if davor.shape == jetzt.shape:
            war = self._bloecke(*(self._klein(b) for b in (davor, jetzt)))
            self._vorher = war if war.mean() < 0.2 else None
            self.selbst_bewegt = self.selbst_bewegt or bool(war.any())

    def pruefe(self, art: str) -> bool:
        """Kam das wirklich von seiner Hand? True: entschieden, mit dem, was er vorher sah. False: Dafür braucht es die Gegenprobe (still)."""
        ihre = self._ihre(art)
        if self._vorher is None or ihre is None:
            return False
        draussen = (ihre & ~self._weiter(self._vorher, 1)).any()
        if draussen and not self._ecke(ihre | self._vorher):
            self.geprueft.add(art)
        elif not draussen and self._je_s(self._seit[art], self._letztes[1]) <= 3:
            self._zurueck(art, ihre | self._vorher)
            self.geprueft.add(art)
        else:
            return False
        return True

    def _ihre(self, art: str):
        import numpy as np
        belege = self._belege.get(art, [])
        return np.logical_or.reduce(belege) if belege else None

    def _je_s(self, ab: float, bis: float) -> float:
        """Wie oft sich in dieser Zeit etwas änderte, je Sekunde."""
        return sum(ab < t <= bis for t in self._regungen) / max(bis - ab, 0.05)

    def still(self, an: bool, art: str = "") -> None:
        """Die Gegenprobe: Er tut gerade nichts. Danach steht fest, ob die Wirkungen dieser Bedienung von selbst kamen; dann zählen sie nicht, und dagegen."""
        if an:
            self._still, self._still_seit = 0, self._letztes[1]
            return
        war, self._still, ihre = self._still, None, self._ihre(art)
        self.geprueft.add(art)
        if type(war) is not int and float(war.mean()) > UNRUHE:  # hier bewegt sich fast alles von selbst: Weder dafür noch dagegen
            self.selbst_bewegt = True
            self._unruhe = [2, 2 * float(war.mean())]
            self.unklar = True
            self.weiss_nicht(art)
            return
        self.selbst_bewegt = self.selbst_bewegt or type(war) is not int and bool(war.any())
        if type(war) is int or ihre is None or not war.any():
            return
        belege = self._belege[art]
        blinkt = len({um for um in self._beleg_um.get(art, [])[-len(belege):]}) >= 3 and 2 * sum((b & war).sum() >= 0.7 * war.sum() for b in belege) >= len(belege)  # es sind immer dieselben Blöcke; was umherzieht, war bei jedem Griff anderswo
        if blinkt and all((b & ~self._weiter(war, 1)).any() for b in belege):  # und nach jedem Griff änderte sich auch etwas daneben: Das war er, und auf das Blinken achtet er nicht mehr
            self._selbst = self._weiter(war, 1) if self._selbst is None else self._selbst | self._weiter(war, 1)
            return
        gleich_oft = self._je_s(self._seit[art], self._still_seit) <= 2 * self._je_s(self._still_seit, self._letztes[1])
        if gleich_oft and (self._ecke(ihre | war) or (ihre & self._weiter(war, 2)).sum() >= 0.7 * ihre.sum()):
            self._zurueck(art, ihre | war)

    @staticmethod
    def _ecke(wo) -> bool:
        """Liegt das alles in derselben kleinen Ecke: ein Balken, eine laufende Zahl?"""
        import numpy as np
        ys, xs = np.nonzero(wo)
        return bool(len(ys)) and (np.ptp(ys) + 1) * (np.ptp(xs) + 1) <= ECKE * wo.size

    def _zurueck(self, art: str, wo) -> None:
        """Das war nicht seine Hand: Was dafür zählte, zählt dagegen, und dort sieht er nicht mehr hin."""
        self._selbst = self._weiter(wo, 2) if self._selbst is None else self._selbst | self._weiter(wo, 2)
        self._belege.pop(art, None)
        ja, nein, _ = self.arten[art]
        self.arten[art], self.treffer, self.fehl, self.hintereinander = [0, ja + nein, ja + nein], self.treffer - ja, self.fehl + ja, self.hintereinander + ja

    def nur_ein_zaehler(self, art: str) -> bool:
        """Er zielt, aber geändert hat sich immer nur dieselbe Ecke anderswo."""
        if art not in self._zielt or len(self._belege.get(art, [])) < ZAEHLER_AB or not self._ecke(alle := self._ihre(art)):
            return False
        self._zurueck(art, alle)
        return True

    def weiss_nicht(self, art: str) -> None:
        """Was diese Bedienung bewirkt, ist nicht zu sehen: Was bis jetzt zählte, zählt weder dafür noch dagegen."""
        ja, nein, _ = self.arten.pop(art, (0, 0, 0))
        self.treffer, self.fehl, self.hintereinander = self.treffer - ja, self.fehl - nein, 0
        self._offen = [o for o in self._offen if o["art"] != art]
        self._belege.pop(art, None)

    def gilt(self, art: str) -> None:
        """Man sah ihre Wirkung anderswo im Fenster: Was bis jetzt dagegen zählte, zählt dafür."""
        ja, nein, _ = self.arten.get(art, (0, 0, 0))
        self.arten[art], self.treffer, self.fehl, self.hintereinander = [ja + nein, 0, 0], self.treffer + nein, self.fehl - nein, 0
        self._offen = [o for o in self._offen if o["art"] != art]
        self.geprueft.add(art)

    def anders_als_im_spiel(self) -> bool:
        """Sieht der Ausschnitt jetzt ganz anders aus als beim letzten Handgriff, der wirkte?"""
        if self._im_spiel is None or self._letztes is None or self._im_spiel.shape != self._letztes[0].shape:
            return False
        war = self._bloecke(self._im_spiel, self._letztes[0])
        return float((war if self._selbst is None else war & ~self._selbst).mean()) > ERSETZT

    def wieder_wie_vorher(self) -> bool:
        """Nach einem Umbruch: Sieht es wieder aus wie davor (es flackerte nur)? Dann geht es weiter."""
        if self.umbruch is None or self._letztes is None or self.umbruch.shape != self._letztes[0].shape:
            self.umbruch = None
            return True
        if float(self._bloecke(self.umbruch, self._letztes[0]).mean()) > UMBRUCH:
            return False
        self.umbruch = None
        return True

    def vergiss_offenes(self) -> None:
        """Alles sieht jetzt anders aus (das Feld lag woanders): neu anfangen zu vergleichen."""
        self._letztes, self._offen, self._selbst, self.hintereinander = None, [], None, 0
        for a in self.arten.values():
            a[2] = 0

    def anderer_ausschnitt(self) -> None:
        """Von jetzt an fotografiert der Lauf ein anderes Stück des Fensters: Was sich Block für Block merkte, passt nicht mehr."""
        self.vergiss_offenes()
        self._vorher = self.umbruch = None
        self._belege.clear()
        self._mass.clear()

    def offen(self, art: str = "") -> int:
        return sum(o["art"] == art or not art for o in self._offen)

    def stellen(self, art: str) -> list:
        """Wo Handgriffe dieser Art eben waren, deren Wirkung noch nicht zu sehen ist (None: keine Stelle)."""
        return [o["stelle"] for o in self._offen if o["art"] == art]

    def sehe(self, bild, um: float, geduld: float) -> None:
        """Ein neues Bild desselben Ausschnitts, aufgenommen um `um`."""
        s, klein = self._schritt(bild), self._klein(bild)
        if self._letztes is not None and self._letztes[0].shape != klein.shape:
            self.vergiss_offenes()
        if self._letztes is None:
            self._letztes = klein, um
            return
        davor, wann = self._letztes
        eben = self._bloecke(davor, klein)
        if eben.any():
            self._regungen, teil = [*self._regungen, um][-200:], float(eben.mean())
            if len(self._mass) >= UMBRUCH_AB and teil > UMBRUCH and teil > UMBRUCH_MAL * sorted(self._mass)[int(0.9 * len(self._mass))]:
                self.umbruch = self.umbruch if self.umbruch is not None else davor
            else:
                self._mass = [*self._mass, teil][-60:]
        if self._still is not None:
            if self._hand_um < wann - 2 * max(self.antwort, 0.04):
                self._still = self._still | eben
        elif self._hand_um < wann - geduld and um > wann:  # dazwischen tat er nichts
            self._unruhe[0] += 1
            self._unruhe[1] += float(eben.mean())
        self._letztes = klein, um
        if not self._offen:
            return
        ruhig = None if self._selbst is None else ~self._selbst
        self.unklar = self._unruhe[0] >= 2 and self._unruhe[1] / self._unruhe[0] > UNRUHE
        noch, je = [], {}
        for o in self._offen:
            if o["um"] >= um:  # das Bild ist älter als der Handgriff
                noch.append(o)
                continue
            if (war := je.get(id(o["vor"]))) is None:  # mehrere Handgriffe zwischen zwei Bildern haben dasselbe davor
                war = je[id(o["vor"])] = self._bloecke(o["vor"], klein)
            wo = war if ruhig is None else war & ruhig
            wirkte, dort = self._wirkte(o, wo, klein, s)
            if wirkte and not dort and o["stelle"] is not None and self._dort_je.get(o["art"], 0) >= 3:
                wirkte = False
                if um - o["um"] < geduld:
                    noch.append(o)
                    continue
            if dort:
                self.genau_dort(o["art"])
                self.geprueft.add(o["art"])
                self._belege[o["art"]] = []
                self._zielt.discard(o["art"])
            elif wirkte:
                self._belege[o["art"]] = [*self._belege.get(o["art"], []), wo][-8:]
                self._beleg_um[o["art"]] = [*self._beleg_um.get(o["art"], []), um][-8:]
            if not wirkte and um - o["um"] < geduld:
                noch.append(o)
                continue
            if (dort or not self.unklar) and o["art"] not in self.ohne:
                self.zaehle(o["art"], wirkte, um - o["um"])
        self._offen = noch

    # -- vergleichen --
    @staticmethod
    def _schritt(bild) -> int: return max(2, round(min(bild.shape[:2]) / PROBEN))

    def _klein(self, bild):
        s = self._schritt(bild)
        return bild[::s, ::s]

    @staticmethod
    def _weiter(wo, n: int):
        """Dieselben Blöcke und n rundherum."""
        aus = wo.copy()
        for _ in range(n):
            a = aus.copy()
            a[1:] |= aus[:-1]
            a[:-1] |= aus[1:]
            b = a.copy()
            b[:, 1:] |= a[:, :-1]
            b[:, :-1] |= a[:, 1:]
            aus = b
        return aus

    @staticmethod
    def _bloecke(a, b):
        """Welche Blöcke sich unterscheiden. Ein einzelner Punkt (ein blinkender Cursor) ist noch nichts."""
        import numpy as np
        weg = Wirkung._weg(a, b)
        h, w = -(-weg.shape[0] // BLOCK) * BLOCK, -(-weg.shape[1] // BLOCK) * BLOCK
        voll = np.zeros((h, w), bool)
        voll[:weg.shape[0], :weg.shape[1]] = weg
        return voll.reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK).sum(axis=(1, 3)) >= 2

    @staticmethod
    def _weg(a, b):
        """Punkt für Punkt: anders? In einer der drei Farben genügt."""
        import numpy as np
        aus = None
        for k in (0, 1, 2):
            p, q = a[:, :, k], b[:, :, k]
            w = np.maximum(p, q) - np.minimum(p, q) > ANDERS
            aus = w if aus is None else aus | w
        return aus

    def _wirkte(self, o: dict, wo, klein, s: int) -> tuple[bool, bool]:
        """(wirkte, und zwar genau dort, wo er hingriff)."""
        if o["stelle"] is None:
            return bool(wo.any()), False
        x, y = int(o["stelle"][0] / s), int(o["stelle"][1] / s)
        ecke = (slice(max(y - 1, 0), y + 2), slice(max(x - 1, 0), x + 2))
        teil = self._weg(o["vor"][ecke], klein[ecke])
        if teil.size and teil.mean() > 0.3:
            return True, True
        return bool(wo.any()), False

    # -- in Worten --
    def tote(self) -> list[str]:
        """Bedienungen, die noch nie etwas bewirkten."""
        return [n for n, (ja, nein, _) in self.arten.items() if not ja and nein]

    def bericht(self) -> str:
        return ", ".join(f"{n} {ja} von {ja + nein}" for n, (ja, nein, _) in self.arten.items())
