"""Die Tafel, die schon dasteht: verschieben, grösser und kleiner machen, zur Seite gehen. Auf Zuruf ("Mach das grösser", "Schieb das in die Mitte", "Wieder wie vorher"), mit der Maus
und von selbst, wenn darunter etwas gezeigt wird oder Claude mehr Platz braucht.

Gerechnet wird in platz.py, bewegt auf der Bühne (buehne.js "verlege"): Was dasteht, gleitet mit seiner Tafel, wächst mit und bleibt scharf. Neu gezeichnet wird nichts. Was an einer
laufenden Erklärung noch kommt, ist schon geplant und zieht über _umzug mit.
"""
from __future__ import annotations

import time

from .platz import (AM_RAND, GROESSEN, KNAPP, KOPF, MASS, ORTE, POLSTER, SCHRIFT, abbildung, andere_groesse, feld_am_ort, feld_um, fuer_sich, grenzen_fuer, innen, lege_tafel, nutzhoehe, riesig, stammplatz,
                    tafelmass, wunsch, zeigt_auf, zur_seite)
from .schirme import an_der_tafel
from .tafel import INHALT

ZEIGT_AUF = ("kreis", "rahmen", "pfeil", "unterstrich")


def rahmen(formen: list) -> list[float]:
    return [min(min(f["x"], f["x2"]) for f in formen), min(min(f["y"], f["y2"]) for f in formen), max(max(f["x"], f["x2"]) for f in formen), max(max(f["y"], f["y2"]) for f in formen)]


def verlege(f: dict, u: tuple[float, float, float]) -> dict:
    """Dieselbe Form an ihrem neuen Platz: neu = Faktor * alt + d."""
    s, dx, dy = u
    neu = f | {k: round(s * f[k] + d) for k, d in (("x", dx), ("y", dy), ("x2", dx), ("y2", dy)) if k in f}
    return neu | ({"punkte": [[round(s * p[0] + dx), round(s * p[1] + dy)] for p in f["punkte"]]} if f["form"] == "freihand" and f.get("punkte") else {})


def nacheinander(u, davor) -> tuple[float, float, float]:
    """Zuerst davor, dann u."""
    return u[0] * davor[0], u[0] * davor[1] + u[1], u[0] * davor[2] + u[2]


def zurueck(u) -> tuple[float, float, float]:
    return 1 / u[0], -u[1] / u[0], -u[2] / u[0]


class Brett:
    """Für Werkzeuge. Alle Felder in Bildpixeln des Bildschirms, auf dem die Tafel steht."""
    tafel_wo, tafel_um = "", 0  # "Tafel unten rechts", "Tafel kleiner": so auch die nächsten, bis zum Neustart oder "Tafel normal"
    _bekannt = frozenset()  # die Nummern dessen, was schon dastand, als Claude seine Erklärung begann
    _umzug: tuple[dict, tuple] | None = None  # seit dem Planen verändert: (wie die Tafel der laufenden Erklärung jetzt steht, u für ihren Inhalt)
    _seite: tuple[str, list[float]] | None = None  # ihre Nummer, und wie viel Platz alles darauf braucht, auch was noch kommt
    _davor: list[dict] = []  # fürs "Wieder wie vorher"; immer eine neue Liste
    _geaendert = -1e9

    def _tafeln(self) -> list[dict]:
        return [f for _, _, f in self._stehende() if f["form"] == "tafel"]

    def _darauf(self, t: dict) -> list[dict]:
        from .werkzeuge import umriss
        if t.get("nr") is None:
            return t["von"]
        return [f for _, _, f in self._stehende() if f["form"] != "tafel" and self._auf_tafel(umriss(f), [t])]

    def _gemeinte(self) -> dict | None:
        """Die Tafel, von der er redet: die unter der Maus, sonst die letzte, an der gezeichnet wurde. Liegen nur einzelne Formen da, sind sie zusammen eine."""
        if self.abbild is None:
            return None
        if not (tafeln := self._tafeln()):
            von = [f for _, _, f in self._stehende() if f["form"] in INHALT and "x2" in f]
            if not von:
                return None
            r = rahmen(von)
            return {"form": "tafel", "text": "", "nr": None, "von": von, **dict(zip(("x", "y", "x2", "y2"), (r[0] - POLSTER, r[1] - POLSTER, r[2] + POLSTER, r[3] + POLSTER)))}
        try:
            x, y = self.abbild.zum_bild(*self.haende.cursor())
        except (AttributeError, OSError, TypeError, ValueError):
            x = y = -1
        if unter := [t for t in tafeln if t["x"] <= x <= t["x2"] and t["y"] <= y <= t["y2"]]:
            return unter[-1]
        reihe = [f.get("nr") for _, _, f in self._stehende()]
        return max(tafeln, key=lambda t: max(reihe.index(f.get("nr")) for f in [t, *self._darauf(t)]))

    def _erklaert_an(self, t: dict) -> bool:
        """Läuft gerade eine Erklärung an dieser Tafel? Dann ist schon geplant, was noch darauf kommt."""
        return bool(self.erklaert and self._seite and (t.get("lektion") or t.get("nr") == self._seite[0]))

    def _platzbedarf(self, t: dict) -> list[float] | None:
        """Was auf ihr steht, an einer laufenden Erklärung auch, was noch kommt: Daran misst sich, wie weit der Inhalt wachsen kann."""
        if self._erklaert_an(t) and self._seite[1]:
            u = self._umzug[1] if self._umzug else (1.0, 0.0, 0.0)
            r = self._seite[1]
            return [u[0] * r[0] + u[1], u[0] * r[1] + u[2], u[0] * r[2] + u[1], u[0] * r[3] + u[2]]
        return rahmen(q) if (q := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]) else None

    def _setze_tafel(self, t: dict, feld: list, *, u=None, titel=None, eile: bool = False, merken: bool = True, senden: bool = True, neu: dict | None = None) -> dict:
        """Stellt sie in dieses Feld, samt allem, was darauf ist. u: genau so (die Maus zog daran, oder zurück wie vorher), sonst wächst der Inhalt, so weit er kann.
        eile: Was gerade gezeichnet wird, steht sofort fertig da. Unter _tafel_sperre."""
        a, mass = self.abbild, nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        gleich = abs((feld[2] - feld[0]) - (t["x2"] - t["x"])) < 2 and abs((feld[3] - feld[1]) - (t["y2"] - t["y"])) < 2
        if u is not None:
            s = u[0]
            titel = titel or (s, feld[0] - s * t["x"], feld[1] - s * t["y"])
            neu = neu or {**t, **dict(zip(("x", "y", "x2", "y2"), map(round, feld))), "kopf": t.get("kopf", KOPF) * s, "gross": t.get("gross", mass) * s}
        elif gleich:
            u = titel = (1.0, feld[0] - t["x"], feld[1] - t["y"])
            neu = {**t, **dict(zip(("x", "y", "x2", "y2"), feld))}
        else:
            neu, u, titel = abbildung({"gross": mass, **t}, feld, self._platzbedarf(t), riesig(feld[3] - feld[1], a.bild_hoehe, self._fuss()), self._fuss() if t.get("lektion") and feld[3] > a.bild_hoehe - self._fuss() - 60 else 0)
        wege = {f["nr"]: u for f in self._darauf(t) if f.get("nr")}
        if merken:
            self._davor = [*self._davor[-9:], {"nr": t.get("nr"), "alt": t, "u": zurueck(u), "wo": self.tafel_wo, "um": self.tafel_um}]
            self._geaendert = time.monotonic()
            neu["gestellt"] = True  # so wollte er sie: Von selbst ändert sie sich nicht mehr, und die nächste Seite steht genauso da
        nummern = set(wege) | {t.get("nr")}
        self.zeichnungen = [(seit, dauer, {**neu, "nr": f["nr"]} if f.get("nr") == t.get("nr") and f["form"] == "tafel" else verlege(f, wege[f["nr"]])) if f.get("nr") in nummern and "marke" not in f else (seit, dauer, f)
                            for seit, dauer, f in self.zeichnungen]
        if self._fluss is not None and all(self._fluss.tafel[k] == t[k] for k in ("x", "y", "x2", "y2")):
            self._fluss.zieh_um(neu, u)
        if self._erklaert_an(t):
            self._umzug = (neu, nacheinander(u, self._umzug[1] if self._umzug else (1.0, 0.0, 0.0)))
        if senden:
            fx, fy = a.breite / a.bild_breite, a.hoehe / a.bild_hoehe
            echt = lambda v: [round(v[0], 5), round(a.links * (1 - v[0]) + v[1] * fx, 2), round(a.oben * (1 - v[0]) + v[2] * fy, 2)]  # noqa: E731  dasselbe in echten Pixeln
            self.buehne.sende({"art": "verlege", "nr": t.get("nr"), "k": [*self._punkt(feld[:2]), *self._punkt(feld[2:])], "titel": echt(titel), "je": {n: echt(v) for n, v in wege.items()}, **({"eile": True} if eile else {})})
        return neu

    # -- auf Zuruf --
    @an_der_tafel
    def tafel_umziehen(self, wo: str | None = None, um: int = 0) -> bool:
        """Fester Befehl "Tafel unten rechts", "Tafel kleiner": Was steht, zieht um, und die nächsten Tafeln kommen auch dorthin. wo "": wieder jede an ihren Platz und in ihrer Grösse.
        Geht auch, während er erklärt. False, wenn gerade keine Tafel steht."""
        with self._tafel_sperre:
            t, davor = self._gemeinte(), (self.tafel_wo, self.tafel_um)
            if wo is not None:
                self.tafel_wo = wo
                self.tafel_um = self.tafel_um if wo else 0
            self.tafel_um = min(max(self.tafel_um + um, -2), 3)
            if t is None or wo == "":  # "normal" gilt ab der nächsten
                return t is not None
            if feld := self._feld_fuer(t, wo or ("groesser" if um > 0 else "kleiner")):
                self._setze_tafel(t, feld, eile=True)
                self._davor[-1] |= {"wo": davor[0], "um": davor[1]}
            self._halte(60)
            return True

    @an_der_tafel
    def tafel_wunsch(self, was: str) -> bool:
        """"Mach das grösser", "Nutz den ganzen Bildschirm", "Schieb das in die Mitte", "Wieder wie vorher": nur diese Tafel. was: "groesser", "kleiner", "ganz", "vorher" oder ein Ort (ORTE).
        False: Es ging nicht, sie steht schon so."""
        with self._tafel_sperre:
            if was == "vorher":
                return self._wie_vorher()
            t = self._gemeinte()
            if t is None or (feld := self._feld_fuer(t, was)) is None or all(abs(a - t[k]) < 3 for a, k in zip(feld, ("x", "y", "x2", "y2"))):
                return False
            self._setze_tafel(t, feld, eile=True)
            self._halte(60)  # er sieht sie sich eben an
            return True

    def _feld_fuer(self, t: dict, was: str) -> list | None:
        b, h, fuss = self.abbild.bild_breite, self.abbild.bild_hoehe, self._fuss()
        if was in ORTE:
            return feld_am_ort(t, was, b, h, fuss)
        if was == "ganz":
            return [round(v) for v in grenzen_fuer("ganz", b, h, fuss)]
        return andere_groesse({"gross": nutzhoehe(h, fuss) / MASS, **t}, self._platzbedarf(t), 1 if was == "groesser" else -1, b, h, fuss, self._kleinst(t))

    def _kleinst(self, t: dict) -> float:
        """So klein darf der Inhalt noch werden, und man kann ihn lesen."""
        mass = nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        return min(max([KNAPP * mass * wunsch(f)[1] / max(f["y2"] - f["y"], 1) for f in self._darauf(t) if f["form"] in INHALT and "x2" in f] or [0.4]), 1.0)

    def _wie_vorher(self) -> bool:
        while self._davor:
            d = self._davor.pop()
            t = next((q for q in self._tafeln() if q.get("nr") == d["nr"]), None) if d["nr"] else self._gemeinte()
            if t is None or t.get("nr") != d["nr"]:  # sie steht nicht mehr da
                continue
            self.tafel_wo, self.tafel_um, alt = d["wo"], d["um"], d["alt"]
            self._setze_tafel(t, [alt[k] for k in ("x", "y", "x2", "y2")], u=d["u"], neu={**t, **{k: alt[k] for k in ("x", "y", "x2", "y2", "kopf", "gross") if k in alt}, "gestellt": alt.get("gestellt", False)}, eile=True, merken=False)
            self._geaendert = time.monotonic()
            return True
        return False

    def tafel_geaendert(self) -> bool:
        """Hat er eben an einer Tafel etwas verstellt, die noch dasteht? Dann meint "Wieder wie vorher" sie."""
        return time.monotonic() - self._geaendert < 300 and any(d["nr"] is None or any(f.get("nr") == d["nr"] for f in self._stehen_da()) for d in self._davor)

    def meint_tafel_jetzt(self) -> bool:
        """"Mach das grösser": Steht eine Tafel da, von der eben die Rede war? Eine Notiz, die schon lange stehen bleibt, ist nur gemeint, wenn die Maus auf ihr liegt."""
        jetzt, ort = time.monotonic(), None
        try:
            ort = self.haende.cursor()
        except (AttributeError, OSError):
            pass
        for seit, dauer, f in list(self.zeichnungen):
            if "marke" in f or jetzt - seit >= dauer or f["form"] not in INHALT and f["form"] != "tafel":
                continue
            if not f.get("bleibt") or f.get("lektion") or jetzt - max(seit, self._geaendert) < 180:
                return True
            if ort and "x2" in f and (a := self._abbild_von(f.get("schirm"))) is not None:
                (l, o), (r, u) = a.zum_schirm(f["x"], f["y"]), a.zum_schirm(f["x2"], f["y2"])
                if l <= ort[0] <= r and o <= ort[1] <= u:
                    return True
        return False

    # -- mit der Maus --
    def tafel_gelegt(self, nr: str, kasten: list) -> bool:
        """Er hat sie mit der Maus verschoben oder an einer Ecke gezogen; auf der Bühne steht sie schon so. kasten in echten Pixeln."""
        with self._tafel_sperre:
            t = next((f for f in self._stehen_da() if f.get("nr") == nr), None)
            a = self._abbild_von(t.get("schirm")) if t is not None else None
            if a is None:
                return False
            with self._auf(a):
                if t["form"] != "tafel":
                    t = self._gemeinte()
                if t is None:
                    return False
                feld = [*a.zum_bild(*kasten[:2]), *a.zum_bild(*kasten[2:])]
                s = (feld[2] - feld[0]) / max(t["x2"] - t["x"], 1)
                if abs(s - 1) < 0.01:
                    s = 1.0
                self._setze_tafel(t, feld, u=(s, feld[0] - s * t["x"], feld[1] - s * t["y"]), senden=False)
                self._halte(60)
            return True

    # -- von selbst --
    def _mach_frei(self, formen: list[dict]) -> None:
        """Gleich zeigt er auf eine Stelle im Programm: Steht eine Tafel darauf, geht sie zur Seite, und wenn sie sonst keinen Platz hat, wird sie kleiner."""
        a = self.abbild
        felder = [r for f in formen if f["form"] in ZEIGT_AUF and (r := zeigt_auf(f, a.bild_breite, a.bild_hoehe))]
        with self._tafel_sperre:
            for t in self._tafeln() if felder else ():
                r = [t[k] for k in ("x", "y", "x2", "y2")]
                if not any(r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3] for q in felder):
                    continue
                andere = [[q["x"] - 16, q["y"] - 16, q["x2"] + 16, q["y2"] + 16] for q in self._tafeln() if q is not t]
                if feld := zur_seite(t, a.bild_breite, a.bild_hoehe, felder, andere):
                    self._setze_tafel(t, feld, eile=True, merken=False)

    def _mehr_platz(self, t: dict) -> bool:
        """Was dazukommt, hat keinen Platz mehr: Die Tafel gleitet auf die nächste Grösse. Die Schrift bleibt, wie sie ist, das Neue kommt daneben oder darunter. Ist sie schon gross, rückt
        zusammen, was darauf steht. False: Kleiner wäre es nicht mehr gut lesbar, er hat sie selbst so eingestellt, oder ihr Platz ist nicht frei."""
        if t.get("groesse") not in GROESSEN or t.get("nr") is None or t.get("gestellt") or fuer_sich(t) or self.tafel_um < 0:
            return False
        mass = nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        if t["groesse"] in ("gross", "ganz"):
            if (q := max(0.8 * mass / t.get("gross", mass), 0.7)) > 0.95 or not (r := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]):
                return False
            (l, o, *_), (x, y) = innen(t), rahmen(r)[:2]
            if self._fluss is not None and self._mitwachsende() is not None:
                x, y = l, o
            self._setze_tafel(t, [t[k] for k in ("x", "y", "x2", "y2")], u=(q, l - q * x, o - q * y), titel=(1.0, 0.0, 0.0), neu={**t, "gross": t.get("gross", mass) * q}, merken=False)
            return True
        a, neu = self.abbild, {"form": "tafel", "text": t.get("text", "")}
        andere = [[q["x"] - 16, q["y"] - 16, q["x2"] + 16, q["y2"] + 16] for q in self._tafeln() if q is not t]
        marken = [r for _, _, f in self._ohne_verblasste() if "marke" in f and f.get("schirm") == self._hier() and (r := zeigt_auf(f, a.bild_breite, a.bild_hoehe))]
        ziel = "mittel" if t["groesse"] in AM_RAND else "gross"
        lege_tafel(neu, [], a.bild_breite, a.bild_hoehe, self._fuss(), self.tafel_wo, 0, ziel, andere, marken)
        if neu["groesse"] != ziel or neu["y2"] - neu["y"] < 0.95 * tafelmass(ziel, a.bild_breite, a.bild_hoehe, self._fuss())[1]:
            return False
        (l, o, *_), (l2, o2, *_) = innen(t), innen(neu)
        if r := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]:  # was darauf steht, rückt nach oben links: Dort geht es weiter
            l, o = rahmen(r)[:2]
        if self._fluss is not None and self._mitwachsende() is not None:
            l, o = innen(t)[:2]
        self._setze_tafel(t, [neu[k] for k in ("x", "y", "x2", "y2")], u=(1.0, l2 - l, o2 - o), neu={**t, **neu, "gross": t.get("gross", neu["gross"])}, merken=False)
        return True

    def _ruecke_zurecht(self, t: dict) -> None:
        """Claude ist fertig, und jetzt weiss man, was alles darauf steht: Es gleitet in die Mitte der Tafel und wird so gross, wie es dort Platz hat."""
        if t.get("nr") is None or not t.get("gross") or not (q := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]):
            return
        r, i, mass = rahmen(q), innen(t), nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        s = min((i[2] - i[0]) / max(r[2] - r[0], 1), (i[3] - i[1]) / max(r[3] - r[1], 1), max(SCHRIFT[0] * mass / t["gross"], 1.0))
        dx, dy = (i[0] + i[2] - s * (r[0] + r[2])) / 2, (i[1] + i[3] - s * (r[1] + r[3])) / 2
        weit = max(abs(s * r[0] + dx - r[0]), abs(s * r[1] + dy - r[1]), abs(s * r[2] + dx - r[2]), abs(s * r[3] + dy - r[3]))
        if s >= 0.98 and weit > 0.03 * (i[2] - i[0]):
            self._setze_tafel(t, [t[k] for k in ("x", "y", "x2", "y2")], u=(s, dx, dy), titel=(1.0, 0.0, 0.0), neu={**t, "gross": t["gross"] * s}, merken=False)

    def _auf_neuem_schirm(self, alt, t: dict) -> list:
        """Ihr Feld auf dem Bildschirm, auf den sie eben kam: dieselbe Grösse und Stelle im Verhältnis, und wer an seinem Platz stand, steht dort wieder an seinem."""
        a, fuss = self.abbild, self._fuss()
        with self._auf(alt):
            fuss_alt = self._fuss()
        q = nutzhoehe(a.bild_hoehe, fuss) / nutzhoehe(alt.bild_hoehe, fuss_alt)
        g, (b, h) = t.get("groesse", ""), ((t["x2"] - t["x"]) * q, (t["y2"] - t["y"]) * q)
        x, y = (t["x"] + t["x2"]) / 2, (t["y"] + t["y2"]) / 2
        if g in GROESSEN:
            war = feld_um(stammplatz(g, alt.bild_breite, alt.bild_hoehe), *tafelmass(g, alt.bild_breite, alt.bild_hoehe, fuss_alt), grenzen_fuer(g, alt.bild_breite, alt.bild_hoehe, fuss_alt))
            if all(abs(v - t[k]) < 4 for v, k in zip(war, ("x", "y", "x2", "y2"))):
                return feld_um(stammplatz(g, a.bild_breite, a.bild_hoehe), *tafelmass(g, a.bild_breite, a.bild_hoehe, fuss), grenzen_fuer(g, a.bild_breite, a.bild_hoehe, fuss))
        return feld_um((x / alt.bild_breite * a.bild_breite, y / alt.bild_hoehe * a.bild_hoehe), min(b, a.bild_breite - 28), min(h, a.bild_hoehe - 74), grenzen_fuer("ganz", a.bild_breite, a.bild_hoehe, fuss))
