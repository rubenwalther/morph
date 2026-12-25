"""Die Tafel, die schon dasteht: verschieben, grösser und kleiner machen, zur Seite gehen. Auf Zuruf ("Mach das grösser", "Schieb das in die Mitte", "Wieder wie vorher"), mit der Maus
und von selbst, wenn darunter etwas gezeigt wird oder Claude mehr Platz braucht.

Gerechnet wird in platz.py, bewegt auf der Bühne (buehne.js "verlege"): Was dasteht, gleitet mit seiner Tafel, wächst mit und bleibt scharf. Neu gezeichnet wird nichts. Was an einer
laufenden Erklärung noch kommt, ist schon geplant und zieht über _umzug mit.
"""
from __future__ import annotations

import time
from typing import TYPE_CHECKING

from .platz import (AM_RAND, GROESSEN, GUT, KNAPP, KOPF, MASS, ORTE, POLSTER, RAND, SCHRIFT, UNTEN, abbildung, andere_groesse, eingeteilt, feld_am_ort, feld_um, fuer_sich, grenzen_fuer, innen, kopf_mit, lege_tafel, nutzhoehe, riesig, stammplatz,
                    tafelmass, wunsch, zeigt_auf, zur_seite)
from .schirme import an_der_tafel
from .tafel import INHALT

if TYPE_CHECKING:  # ausgeschaltet ([buehne] tafel_ordnet) wird sie nie geladen
    from .einteilung import Einteilung

FORMATE = {"schmal": (0.42, 0.72), "hoch": (0.55, 0.92), "breit": (1.3, 0.56)}  # Breite und Höhe wie platz.GROESSEN: dieselbe Tafel in einer anderen Form
ZEIGT_AUF = ("kreis", "rahmen", "pfeil", "unterstrich")


def rahmen(formen: list) -> list[float]:
    return [min(min(f["x"], f["x2"]) for f in formen), min(min(f["y"], f["y2"]) for f in formen), max(max(f["x"], f["x2"]) for f in formen), max(max(f["y"], f["y2"]) for f in formen)]


def verlege(f: dict, u: tuple[float, float, float]) -> dict:
    """Dieselbe Form an ihrem neuen Platz: neu = Faktor * alt + d."""
    s, dx, dy = u
    neu = f | {k: round(s * f[k] + d) for k, d in (("x", dx), ("y", dy), ("x2", dx), ("y2", dy)) if k in f} | ({"gr": s * f["gr"]} if "gr" in f else {})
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
    _eingeteilt: tuple | None = None  # (wofür, Einteilung): zuletzt gerechnet
    _kommt: list = []  # was die laufende Erklärung auf dieser Seite noch zeichnet, wie sie es geplant hat; None an der Stelle, was schon steht
    _umgelegt: dict[int, dict] = {}  # Nummer darin -> dieselbe Form, wo sie jetzt hinkommt: Er hat an der Tafel gezogen, bevor sie an der Reihe war
    _geschickt: tuple | None = None  # wofür die Bühne sie zuletzt bekam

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

    def _plane_seite(self, seite: dict) -> None:
        """Eine neue Seite der Erklärung beginnt: was auf ihr noch kommt. _kommt None: Es lässt sich nicht umordnen, weil etwas auf eine Stelle zeigt oder sich später an seiner Stelle ändert."""
        geplant = [f for _, (formen, _) in sorted(seite["je"].items()) for f in formen if f["form"] != "tafel"]
        namen = [str(f["name"]).lower() for f in [*geplant, *(q for q in seite.get("weiter", ()) if q["form"] != "tafel")] if f.get("name")]
        self._kommt = geplant if len(namen) == len(set(namen)) and all(f["form"] in INHALT and "x2" in f and "mass" in f for f in geplant) else None
        self._umgelegt = {}

    def _ordne_seite(self, t: dict, feld: list) -> bool:
        """Er hat die Tafel der letzten Seite anders gestellt: Die nächste steht genauso da, und was auf sie kommt, ordnet sich nach diesem Platz. False: Es geht nur als Ganzes."""
        if not self.teilt_ein or not self._kommt or feld[3] > self.abbild.bild_hoehe - self._fuss() - 60:  # füllt sie den Bildschirm, braucht der Satz unten Platz (abbildung)
            return False
        from .einteilung import Einteilung
        e = Einteilung([{**f, "nr": f"+{i}"} for i, f in enumerate(self._kommt)], t.get("text", ""))
        neu, formen = eingeteilt(t, feld, e, nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS)
        self._umzug, self._umgelegt = (neu, (1.0, 0.0, 0.0)), {int(f["nr"][1:]): {k: v for k, v in f.items() if k != "nr"} for f in formen}
        return True

    def _wohin_jetzt(self, f: dict, u) -> dict:
        """Eine geplante Form der laufenden Erklärung, bevor sie gezeichnet wird: dort, wo sie nach dem Ziehen hingehört."""
        i = next((i for i, q in enumerate(self._kommt or ()) if q is f), None)
        if i is None:
            return verlege(f, u) if u else f
        self._kommt = [None if k == i else q for k, q in enumerate(self._kommt)]
        return self._umgelegt.get(i) or (verlege(f, u) if u else f)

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
            neu = neu or {**t, **dict(zip(("x", "y", "x2", "y2"), map(round, feld))), "gross": t.get("gross", mass) * s, **kopf_mit(t, s)}
        elif gleich:
            u = titel = (1.0, feld[0] - t["x"], feld[1] - t["y"])
            neu = {**t, **dict(zip(("x", "y", "x2", "y2"), feld))}
        elif (e := self._einteilung(t)) is not None and not (self.erklaert and feld[3] > a.bild_hoehe - self._fuss() - 60):
            return self._ordne_neu(t, feld, e, merken=merken, eile=eile)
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
            self._umgelegt = {i: verlege(f, u) for i, f in self._umgelegt.items()}
        if senden:
            self.buehne.sende({"art": "verlege", "nr": t.get("nr"), "k": [*self._punkt(feld[:2]), *self._punkt(feld[2:])], "titel": self._echt(titel), "je": {n: self._echt(v) for n, v in wege.items()}, **({"eile": True} if eile else {})})
        return neu

    def _echt(self, v) -> list[float]:
        """Ein Weg in Bildpixeln, in echten Pixeln."""
        a = self.abbild
        return [round(v[0], 5), round(a.links * (1 - v[0]) + v[1] * a.breite / a.bild_breite, 2), round(a.oben * (1 - v[0]) + v[2] * a.hoehe / a.bild_hoehe, 2)]

    # -- Der Inhalt ordnet sich nach dem Platz (einteilung.py) --
    def _einteilung(self, t: dict) -> Einteilung | None:
        """Wie sich ordnen lässt, was auf ihr steht, und an einer laufenden Erklärung auch, was noch kommt ("+3": das vierte in _kommt). None: als Ganzes grösser oder kleiner wie früher, weil
        Claude noch daran schreibt oder etwas auf eine bestimmte Stelle zeigt."""
        if not self.teilt_ein or t.get("nr") is None or self._fluss is not None and self._mitwachsende() is not None:
            return None
        formen = self._darauf(t)
        if self.erklaert:
            if not self._erklaert_an(t) or self._kommt is None:
                return None
            formen += [{**f, "nr": f"+{i}"} for i, f in enumerate(self._kommt) if f is not None]
        if not formen or any(f["form"] not in INHALT or "mass" not in f or "x2" not in f for f in formen):
            return None
        wer = (t["nr"], t.get("text", ""), *((f.get("nr"), len(f.get("mehr") or ()), len(f.get("teile") or ())) for f in formen))
        if self._eingeteilt is None or self._eingeteilt[0] != wer:
            from .einteilung import Einteilung
            self._eingeteilt = (wer, Einteilung(formen, t.get("text", "")))
        self._eingeteilt[1].formen = formen  # die Pläne gelten weiter; wie und wo jede Form eben steht, hat sich vielleicht geändert
        return self._eingeteilt[1]

    def _ordne_neu(self, t: dict, feld: list, e: Einteilung, *, wahl=None, merken: bool = True, eile: bool = False, senden: bool = True, wenn_noetig: bool = False) -> dict:
        """Stellt sie in dieses Feld, und alles darauf ordnet sich nach dem Platz, den es dort hat. wahl: (Plan, Faktor), wenn die Seite das schon tat. Unter _tafel_sperre."""
        mass = nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        neu, formen = eingeteilt(t, feld, e, mass, e.nummer(t.get("plan")), wahl)
        if wenn_noetig and all((u := self._gleitet(a, b)) is not None and abs(u[0] - 1) < 0.02 and max(abs(a[k] - b[k]) for k in ("x", "y", "x2", "y2")) < 0.03 * (feld[2] - feld[0]) or a["form"] == "graph" and all(abs(a[k] - b[k]) < 4 for k in ("x", "y", "x2", "y2")) for a, b in zip(e.formen, formen)):
            return t  # es steht schon so
        return self._neu_geordnet(t, neu, formen, merken=merken, eile=eile, senden=senden)

    def _neu_geordnet(self, t: dict, neu: dict, formen: list[dict], *, merken: bool, eile: bool, senden: bool = True, geht: list[str] | None = None) -> dict:
        """Dieselbe Tafel als `neu`, jede Form an ihrem Platz. Auf der Bühne gleitet, was in seiner Fassung bleibt; was sich anders setzt, setzt sie neu. geht: Was gleich ersetzt wird, macht vorher Platz."""
        alt = {f["nr"]: f for f in self._darauf(t)}
        if merken:
            self._davor = [*self._davor[-9:], {"nr": t.get("nr"), "alt": t, "formen": list(alt.values()), "wo": self.tafel_wo, "um": self.tafel_um}]
            self._geaendert = time.monotonic()
            neu["gestellt"] = True
        nun = {f["nr"]: {**f, **{k: alt[f["nr"]][k] for k in ("bleibt", "lektion", "schirm") if k in alt[f["nr"]]}} for f in formen if f["nr"] in alt}
        self.zeichnungen = [(seit, dauer, {**neu, "nr": f["nr"]} if f.get("nr") == t.get("nr") and f["form"] == "tafel" else nun.get(f.get("nr"), f)) for seit, dauer, f in self.zeichnungen]
        if self._erklaert_an(t):  # auch die nächsten Schritte wissen, wohin
            self._umzug = (neu, (1.0, 0.0, 0.0))
            self._umgelegt = {int(f["nr"][1:]): {k: v for k, v in f.items() if k != "nr"} for f in formen if f["nr"][0] == "+"}
        if senden:
            je, anders = {}, {}
            for nr, f in nun.items():
                if (u := self._gleitet(alt[nr], f)) is not None:
                    je[nr] = self._echt(u)
                else:
                    anders[nr] = self._fuer_buehne([f])[0]
            if all(neu.get(k) == t.get(k) for k in ("titelzeilen",)) and "gr" in t and "gr" in neu:
                s = neu["gr"] / t["gr"]
                titel = {"titel": self._echt((s, neu["x"] + neu["titelfeld"][0] - s * (t["x"] + t["titelfeld"][0]), neu["y"] + neu["titelfeld"][1] - s * (t["y"] + t["titelfeld"][1])))}
            else:
                titel, anders[t["nr"]] = {}, self._fuer_buehne([{**neu, "nr": t["nr"]}])[0]
            self.buehne.sende({"art": "verlege", "nr": t.get("nr"), "k": [*self._punkt((neu["x"], neu["y"])), *self._punkt((neu["x2"], neu["y2"]))], **titel, "je": je, "neu": anders, **({"eile": True} if eile else {}), **({"geht": geht} if geht else {})})
        return neu

    @staticmethod
    def _gleitet(a: dict, b: dict) -> tuple[float, float, float] | None:
        """Wie a zu b wird, wenn es nur gleitet und wächst; None: Es setzt sich anders."""
        if a.get("fassung", 0) != b.get("fassung", 0) or a.get("mass") != b.get("mass") or a["form"] == "graph" or bool(a.get("links")) != bool(b.get("links")) and a["form"] in ("formel", "matrix"):
            return None
        (mb, mh, _), schrift = a["mass"], lambda f: f.get("gr") or min((f["x2"] - f["x"]) / f["mass"][0], (f["y2"] - f["y"]) / f["mass"][1])
        s, mitte = schrift(b) / max(schrift(a), 0.01), lambda f: ((f["x"] + f["x2"]) / 2, (f["y"] + f["y2"]) / 2)
        (ax, ay), (bx, by) = mitte(a), mitte(b)
        return s, bx - s * ax, by - s * ay

    def tafel_einteilung(self, nr: str) -> None:
        """Die Maus ist auf ihr: der Bühne sagen, wie sich in jeder Grösse ordnet, was darauf steht. Zieht er gleich an der Ecke, rechnet sie es selbst, für jedes Bild."""
        with self._tafel_sperre:
            t = next((f for f in self._stehen_da() if f.get("nr") == nr and f["form"] == "tafel"), None)
            if t is None or (a := self._abbild_von(t.get("schirm"))) is None:
                return
            with self._auf(a):
                if (e := self._einteilung(t)) is None:
                    self.buehne.sende({"art": "einteilung", "nr": nr})
                    return
                from .einteilung import TITEL_GR, in_fassung
                mass, formen = nutzhoehe(a.bild_hoehe, self._fuss()) / MASS, [{"text": t.get("text", ""), "gr": TITEL_GR, "f": e.neu[0], "jetzt": self._titelfassung(t, e)}]
                for i, f in enumerate(e.formen, 1):
                    fs = [self._fuer_buehne([{**in_fassung(f, n, {k: v for k, v in q.items() if k != "_"}), "x": 0, "y": 0, "x2": 9, "y2": 9}])[0] for n, q in enumerate(e.neu[i])]
                    if e.ab[i] == 1:  # sie setzt sich nie anders (ein 3D-Modell, eine Skizze): Was sie zeigt, weiss die Bühne schon
                        fs = [{k: g[k] for k in ("m", "notizen") if k in g} for g in fs]
                    formen.append({"nr": f["nr"], "form": f["form"], "ab": e.ab[i], "jetzt": f.get("fassung", 0), "f": [{k: v for k, v in g.items() if k not in ("x", "y", "x2", "y2", "gr", "nr")} for g in fs]})
                w, h = (t["x2"] - t["x"]) / mass, (t["y2"] - t["y"]) / mass
                self._geschickt = self._eingeteilt[0]
                self.buehne.sende({"art": "einteilung", "nr": nr, "mass": mass * a.hoehe / a.bild_hoehe, "gemischt": e.gemischt, "zuerst": t.get("zuerst") or w * h, "jetzt": e.nummer(t.get("plan")), "teile": e.teile, "plaene": e.plaene, "formen": formen})

    @staticmethod
    def _titelfassung(t: dict, e: Einteilung) -> int:
        return next((n for n, q in enumerate(e.neu[0]) if q["titelzeilen"] == t.get("titelzeilen")), -1)

    # -- auf Zuruf --
    @an_der_tafel
    def tafel_umziehen(self, wo: str | None = None, um: int = 0) -> bool:
        """Fester Befehl "Tafel unten rechts", "Tafel kleiner": Was steht, zieht um, und die nächsten Tafeln kommen auch dorthin. wo "": wieder jede an ihren Platz und in ihrer Grösse.
        Geht auch, während er erklärt. False, wenn gerade keine Tafel steht."""
        with self._tafel_sperre:
            t, davor = self._gemeinte(), (self.tafel_wo, self.tafel_um)
            if wo is not None:
                self.tafel_wo, self._immer_dort, self._stand = wo, None, None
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
        """"Mach das grösser", "Nutz den ganzen Bildschirm", "Schieb das in die Mitte", "Wieder wie vorher": nur diese Tafel. was: "groesser", "kleiner", "ganz", "vorher", "schmal", "hoch", "breit" oder ein Ort (ORTE).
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

    @an_der_tafel
    def ordnet_sich(self) -> bool:
        """Lässt sich umordnen, was auf der Tafel steht, von der er redet?"""
        with self._tafel_sperre:
            return (t := self._gemeinte()) is not None and self._einteilung(t) is not None

    def _feld_fuer(self, t: dict, was: str) -> list | None:
        b, h, fuss = self.abbild.bild_breite, self.abbild.bild_hoehe, self._fuss()
        if was in ORTE:
            return feld_am_ort(t, was, b, h, fuss)
        if was == "ganz":
            return [round(v) for v in grenzen_fuer("ganz", b, h, fuss)]
        if was in FORMATE:
            return self._format(t, was, b, h, fuss)
        if (e := self._einteilung(t)) is not None:
            mass, um = nutzhoehe(h, fuss) / MASS, 1 if was == "groesser" else -1
            zuerst = t.get("zuerst") or (t["x2"] - t["x"]) * (t["y2"] - t["y"]) / mass ** 2

            def lohnt(breit: float, hoch: float) -> bool:
                """Grösser: Dort wird wirklich etwas grösser, oder es kommen Einzelheiten dazu. Kleiner: Man kann es noch lesen."""
                nr, p = e.bester(breit / mass, hoch / mass, -1, zuerst)
                return p * mass >= 1.12 * t.get("gross", mass) or e.plaene[nr][5] > (t.get("plan") or (0,) * 5)[4] if um > 0 else e.lesbar(nr, p, breit / mass, hoch / mass, zuerst) >= 1
            return andere_groesse(t, None, um, b, h, fuss, 0, lohnt)
        return andere_groesse({"gross": nutzhoehe(h, fuss) / MASS, **t}, self._platzbedarf(t), 1 if was == "groesser" else -1, b, h, fuss, self._kleinst(t))

    def _format(self, t: dict, was: str, b: int, h: int, fuss: int) -> list | None:
        """Schmal, hoch oder breit, um dieselbe Mitte; so viel grösser, dass man noch alles lesen kann. None: Was darauf steht, lässt sich nicht ordnen."""
        if (e := self._einteilung(t)) is None:
            return None
        u, mass = nutzhoehe(h, fuss), nutzhoehe(h, fuss) / MASS
        for mal in (1.0, 1.15, 1.3, 1.5, 1.75, 2.0):
            breit, hoch = min(FORMATE[was][0] * u * mal, b - 2 * RAND), min(FORMATE[was][1] * u * (mal if was == "breit" else 1), h - RAND - UNTEN)
            nr, p = e.bester(breit / mass, hoch / mass, -1, t.get("zuerst", 0))
            if e.lesbar(nr, p, breit / mass, hoch / mass, t.get("zuerst", 0)) >= 1:
                break
        return feld_um(((t["x"] + t["x2"]) / 2, (t["y"] + t["y2"]) / 2), breit, hoch, grenzen_fuer("mittel", b, h, fuss))

    def _tafeln_da(self) -> bool:
        return self.abbild is not None and bool(self._tafeln())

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
            if "formen" in d:  # sie war anders geordnet
                da, vorher = {f["nr"] for f in self._darauf(t)}, {**alt, "gestellt": alt.get("gestellt", False)}
                if da <= {f["nr"] for f in d["formen"]} and not self.erklaert:
                    self._neu_geordnet(t, vorher, [f for f in d["formen"] if f["nr"] in da], merken=False, eile=True)
                else:  # seither kam etwas dazu: Sie steht wieder dort, und alles ordnet sich darauf
                    neu = self._setze_tafel(t, [alt[k] for k in ("x", "y", "x2", "y2")], eile=True, merken=False)
                    neu["gestellt"] = vorher["gestellt"]
                self._geaendert = time.monotonic()
                return True
            self._setze_tafel(t, [alt[k] for k in ("x", "y", "x2", "y2")], u=d["u"], neu={**t, **{k: alt[k] for k in ("x", "y", "x2", "y2", "kopf", "gross", "rand", "gr", "titelfeld") if k in alt}, "gestellt": alt.get("gestellt", False)}, eile=True, merken=False)
            self._geaendert = time.monotonic()
            return True
        return False

    def tafel_geaendert(self) -> bool:
        """Hat er eben an einer Tafel etwas verstellt, die noch dasteht? Dann meint "Wieder wie vorher" sie."""
        return time.monotonic() - self._geaendert < 300 and any(d["nr"] is None or any(f.get("nr") == d["nr"] for f in self._stehen_da()) for d in self._davor)

    def meint_tafel_jetzt(self) -> bool:
        """"Mach das grösser": Steht eine Tafel da, von der eben die Rede war? Eine Notiz, die schon lange stehen bleibt, ist nur gemeint, wenn die Maus auf ihr liegt. Ebenso jede Tafel, wenn er seither auf eine
        Stelle im Programm zeigte: Dann ist wohl die gemeint, und Claude ist dran."""
        jetzt, ort, zeigte = time.monotonic(), None, self.zeigte_nach_der_tafel()
        try:
            ort = self.haende.cursor()
        except (AttributeError, OSError):
            pass
        for seit, dauer, f in list(self.zeichnungen):
            if "marke" in f or jetzt - seit >= dauer or f["form"] not in INHALT and f["form"] != "tafel":
                continue
            if not zeigte and (not f.get("bleibt") or f.get("lektion") or jetzt - max(seit, self._geaendert) < 180):
                return True
            if ort and "x2" in f and (a := self._abbild_von(f.get("schirm"))) is not None:
                (l, o), (r, u) = a.zum_schirm(f["x"], f["y"]), a.zum_schirm(f["x2"], f["y2"])
                if l <= ort[0] <= r and o <= ort[1] <= u:
                    return True
        return False

    # -- mit der Maus --
    def tafel_gelegt(self, nr: str, kasten: list, plan: list | None = None) -> bool:
        """Er hat sie mit der Maus verschoben oder an einer Ecke gezogen; auf der Bühne steht sie schon so. kasten in echten Pixeln. plan: So hat die Bühne dabei geordnet, was darauf steht."""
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
                t = {**t, "verschoben": self._verschoben(t, feld) and (not t.get("gestellt") or bool(t.get("verschoben")))}  # nur verschoben: Dort bleibt sie, und dort darf sie noch wachsen
                if plan and (e := self._einteilung(t)) is not None and plan[0] < len(e.plaene):
                    gleich = self._geschickt == self._eingeteilt[0]  # sonst kam beim Ziehen etwas dazu: Dann sagt er der Bühne, wie es jetzt steht
                    self._ordne_neu(t, [round(v) for v in feld], e, wahl=tuple(plan) if gleich else None, senden=not gleich)
                    self._halte(60)
                    return True
                s = (feld[2] - feld[0]) / max(t["x2"] - t["x"], 1)
                if abs(s - (feld[3] - feld[1]) / max(t["y2"] - t["y"], 1)) > 0.03:  # in eine andere Form gezogen, und inzwischen kam etwas dazu: Er sagt der Bühne, wie es jetzt steht
                    self._setze_tafel(t, [round(v) for v in feld])
                    self._halte(60)
                    return True
                if abs(s - 1) < 0.01:
                    s = 1.0
                self._setze_tafel(t, feld, u=(s, feld[0] - s * t["x"], feld[1] - s * t["y"]), senden=False)
                self._halte(60)
            return True

    # -- von selbst --
    def _mach_frei(self, formen: list[dict], dazu: list = ()) -> None:
        """Gleich zeigt er auf eine Stelle im Programm: Steht eine Tafel darauf, geht sie zur Seite, und wenn sie sonst keinen Platz hat, wird sie kleiner. dazu: was ausserdem frei sein soll, wenn es geht (das
        vergrösserte Bild neben der Stelle)."""
        a = self.abbild
        felder = [r for f in formen if f["form"] in ZEIGT_AUF and (r := zeigt_auf(f, a.bild_breite, a.bild_hoehe))]
        with self._tafel_sperre:
            for t in self._tafeln() if felder else ():
                r = [t[k] for k in ("x", "y", "x2", "y2")]
                andere = [[q["x"] - 16, q["y"] - 16, q["x2"] + 16, q["y2"] + 16] for q in self._tafeln() if q is not t]
                for frei in ([*felder, *dazu], felder) if dazu else (felder,):
                    if any(r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3] for q in frei) and (feld := zur_seite(t, a.bild_breite, a.bild_hoehe, frei, andere)):
                        self._setze_tafel(t, feld, eile=True, merken=False)
                        break

    def _mehr_platz(self, t: dict) -> bool:
        """Was dazukommt, hat keinen Platz mehr: Die Tafel gleitet auf die nächste Grösse. Die Schrift bleibt, wie sie ist, das Neue kommt daneben oder darunter. Ist sie schon gross, rückt
        zusammen, was darauf steht. False: Kleiner wäre es nicht mehr gut lesbar, er hat sie selbst so eingestellt, oder ihr Platz ist nicht frei."""
        if t.get("groesse") not in GROESSEN or t.get("nr") is None or t.get("gestellt") and not t.get("verschoben") or fuer_sich(t) or self.tafel_um < 0:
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
        lege_tafel(neu, [], a.bild_breite, a.bild_hoehe, self._fuss(), self.tafel_wo, 0, ziel, andere, marken, wahl=(wahl := None if t.get("verschoben") else self._waechst(t)),
                   mitte=((t["x"] + t["x2"]) / 2, (t["y"] + t["y2"]) / 2) if t.get("verschoben") else None)
        if wahl is not None and not wahl.wie or neu["groesse"] != ziel or neu["y2"] - neu["y"] < 0.95 * tafelmass(ziel, a.bild_breite, a.bild_hoehe, self._fuss())[1]:
            return False
        (l, o, *_), (l2, o2, *_) = innen(t), innen(neu)
        if r := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]:  # was darauf steht, rückt nach oben links: Dort geht es weiter
            l, o = rahmen(r)[:2]
        if self._fluss is not None and self._mitwachsende() is not None:
            l, o = innen(t)[:2]
        self._setze_tafel(t, [neu[k] for k in ("x", "y", "x2", "y2")], u=(1.0, l2 - l, o2 - o), neu={**t, **neu, "gross": t.get("gross", neu["gross"])}, merken=False)
        return True

    def _ordne_dazu(self, t: dict, neue: list[dict], ab: float = GUT, statt: dict[int, dict] | None = None) -> list[dict] | None:
        """Es kommt etwas dazu, und so, wie alles steht, ist dafür kein Platz: Was darauf ist, rückt zusammen und ordnet sich neu. Gibt die neuen Formen mit ihrem Platz. None: Dafür würde
        es zu klein (ab), die Tafel muss wachsen. statt: Stelle in neue -> die Form, die sie ersetzt; sie kommt in der Reihe dorthin, wo jene stand."""
        if fuer_sich(t) or self._einteilung(t) is None or any(f["form"] not in INHALT or "x" in f for f in neue):
            return None
        from .einteilung import Einteilung
        fuer = {a["nr"]: n for n, a in (statt or {}).items()}
        reihe = [("neu", fuer[f["nr"]]) if f["nr"] in fuer else ("steht", f) for f in self._darauf(t)] + [("neu", n) for n in range(len(neue)) if n not in fuer.values()]
        mass = nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
        e, w, h = Einteilung([neue[q] if art == "neu" else q for art, q in reihe], t.get("text", "")), (t["x2"] - t["x"]) / mass, (t["y2"] - t["y"]) / mass
        nr, p = e.bester(w, h, -1, t.get("zuerst", 0))
        if e.lesbar(nr, p, w, h, t.get("zuerst", 0)) < 1 or p < ab:
            return None
        neu, formen = eingeteilt(t, [t[k] for k in ("x", "y", "x2", "y2")], e, mass, -1, (nr, p))
        self._neu_geordnet(t, neu, [f for (art, _), f in zip(reihe, formen) if art == "steht"], merken=False, eile=True, geht=list(fuer))
        gelegt = {q: f for (art, q), f in zip(reihe, formen) if art == "neu"}
        return [gelegt[n] for n in range(len(neue))]

    def _ordne_ersatz(self, neue: list[dict], alte: dict[int, dict]) -> list[dict] | None:
        """Statt einer Form kommt eine andere auf die Tafel. Ist sie von anderer Art oder braucht sie mehr, als dort frei ist, ordnet sich die ganze Tafel mit ihr neu, statt dass sie in Titel und
        Nachbarn hineinwächst. None: Sie passt genau dorthin, oder die Tafel ordnet sich nicht selbst."""
        t = self._tafel_unter(next(iter(alte.values())))
        if t is None or "x2" not in t or any(f["form"] not in INHALT or "x" in f for f in neue) or any(a["form"] not in INHALT or self._tafel_unter(a) is not t for a in alte.values()):
            return None
        andere = [f for f in self._darauf(t) if f not in alte.values()]
        if len(alte) == len(neue) and all(neue[i]["form"] == a["form"] and self._an_stelle(neue[i], a, andere) is not None for i, a in alte.items()):
            return None
        return self._ordne_dazu(t, neue, 0.75, alte)

    def _ruecke_zurecht(self, t: dict) -> None:
        """Claude ist fertig, und jetzt weiss man, was alles darauf steht: Es gleitet in die Mitte der Tafel und wird so gross, wie es dort Platz hat."""
        if t.get("nr") is None or not t.get("gross") or not (q := [f for f in self._darauf(t) if f["form"] in INHALT and "x2" in f]):
            return
        if (e := self._einteilung(t)) is not None:
            mass = nutzhoehe(self.abbild.bild_hoehe, self._fuss()) / MASS
            self._ordne_neu(t, [t[k] for k in ("x", "y", "x2", "y2")], e, wahl=e.treu((t["x2"] - t["x"]) / mass, (t["y2"] - t["y"]) / mass, t.get("zuerst", 0)), merken=False, wenn_noetig=True)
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
