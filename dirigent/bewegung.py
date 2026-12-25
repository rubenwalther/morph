"""Was sich an einem 3D-Modell bewegt, wenn es laufen soll ("Lass es laufen", "Lass die Turbine drehen"), und wie alles zusammenspielt.

Schaufeln, Zahnräder, Wellen, Räder, Kolben und Rohre erkennt das Programm selbst: an der Form, am Namen und daran, was woran sitzt (zusammen.py).
Claude sagt nur, was man so nicht wissen kann (je Teil lauf und tempo). Heraus kommt ein Plan, je Teil ein Eintrag, und den spielt die Bühne ohne
Claude ab (modell.js, bewege): eine Drehung um eine Achse (ganz herum, oder ein Stück und zurück wie eine Unruh), ein Hin und Her oder Marken, die im
Rohr wandern, und wem das Teil dabei folgt.

Reine Rechnung, und nur, wenn etwas laufen soll: Das gewöhnliche Zeichnen kostet sie nichts. Im Zweifel steht ein Teil still.
"""
from __future__ import annotations

import math
import re
import time

from .tafel import teil
from .zusammen import _Bau, _eins, _kreuz, _luecke, _mal, _plus, _quer

ARTEN = ("dreht", "pendelt", "fliesst", "steht")
LAUF_S = 60  # so lange läuft es, dann läuft es aus (modell.js LAUF_MS)
TEMPO = {"schneller": 1.6, "langsamer": 1 / 1.6, "viel schneller": 2.5, "viel langsamer": 1 / 2.5}


# -- Am Namen erkannt. Im Deutschen wie im Englischen entscheidet das letzte Wort: Ein Turbinengehäuse ist ein Gehäuse, eine Gehäusewelle eine Welle --
def _endet(woerter: str) -> re.Pattern:
    return re.compile(rf"(?:{woerter})(?:e|n|en|er|s|es)?\b")


_ZUSATZ = re.compile(r"\s(?:der|des|die|den|dem|im|in|mit|von|vom|für|am|an|auf|und|zum|zur|of|with|for|and|the|on|to)\b|[,(:/]")
LEIT = _endet(r"stator|leit(?:schaufel|rad|räder|apparat|kranz|gitter)|guide\s?(?:vane|wheel)|stator\s?vane")  # sieht aus wie ein Laufrad und steht
STEHT = _endet(r"stator|leit(?:schaufel|rad|räder|apparat|kranz|gitter)|gehäuse|mantel|hülle|verkleidung|ständer|düse|lager|lagerung|au(?:ss|ß)enring|fundament|boden|sockel|rahmen|gestell|halter|halterung|"
               r"(?<!planeten)träger|deckel|kammer|motor|generator|getriebe|pumpe|turm|mast|gondel|tank|becken|behälter|bremse|sattel|block|zylinder|kopf|gabel|(?:fahr|motor|lenk|steuer)rad|(?:rund|glas|steh|mess|erlenmeyer)kolben|"
               r"guide\s?vane|stator\s?vane|housing|casing|case|cover|shell|cowl|cowling|nozzle|bearing|outer\s?(?:ring|race)|base|frame|mount|stand|combustor|chamber|tower|nacelle|caliper|brake|engine|pump|gearbox|cylinder|head|steering\s?wheel|flask")
DREHT = _endet(r"welle|achse|rad|räder|rotor|läufer|anker|fan|propeller|(?:schiffs|luft)schraube|schnecke|spindel|walze|rolle|trommel|nabe|spinner|(?:nasen)?konus|nasenkegel|scheibe|turbine|verdicht|kompressor|rührer|rührwerk|ventilator|"
               r"schaufel|(?:rotor|propeller|lüfter|turbinen|rühr)(?:bl(?:att|ätter)|flügel)|innenring|reifen|felge|karussell|kreisel|ritzel|zahnkranz|kupplung|shaft|axle|spindle|wheel|gear|pinion|sprocket|drum|roller|disk|disc|hub|nose\s?cone|blade|compressor|stirrer|mixer|agitator|"
               r"impeller|inner\s?(?:ring|race)|tire|tyre|rim|flywheel|pulley|worm|crankshaft|camshaft")
RAD = _endet(r"rad|räder|reifen|felge|rolle|walze|wheel|tire|tyre|roller|pulley")  # mehrere davon drehen sich je um ihre eigene Achse
KURBEL = _endet(r"kurbel(?:zapfen|wange|arm|kröpfung|scheibe)?|wange|kröpfung|hubzapfen|exzenter|nocke|gegengewicht|pedal|crank(?:\s?(?:pin|web|arm|throw))?|cam|counterweight|eccentric")
PLEUEL = _endet(r"pleuel(?:stange)?|schubstange|con(?:necting)?[\s-]?rod")
KOLBEN = _endet(r"kolben|stössel|piston|plunger")
KURBELWELLE, WELLE = _endet(r"kurbelwelle|crank\s?shaft"), _endet(r"welle|shaft")
KOLBEN_DABEI = re.compile(r"\b(?:kolben|piston)")  # Kolbenstange, Kolbenring, Kolbenbolzen
TRAEGER = _endet(r"planetenträger|steg|carrier")
KAEFIG = _endet(r"käfig|cage")
KUGELN = _endet(r"kugel|wälzkörper|rolle|nadel|ball|roller|needle")
FLUSS = _endet(r"rohr|röhre|leitung|kanal|kanäle|schlauch|schläuche|ader|arterie|vene|aorta|kapillare|gefäss|gefäß|fluss|bach|zulauf|ablauf|umlauf|vorlauf|rücklauf|(?:zu|ab)fluss|kreislauf|strom|strömung|wasser|dampf|luft|gas|blut|öl|abgas|"
               r"auspuff|anschluss|verbindung|schlamm|pipe|pipeline|duct|tube|hose|line|artery|arteries|vein|vessel|capillary|canal|river|flow|stream|inlet|outlet|intake|exhaust|water|steam|air|fuel|blood|sewer|drain")
KEIN_FLUSS = _endet(r"geländer|griff|henkel|bügel|stange|strebe|kabel|draht|seil|bein|fühler|tentakel|geissel|schwanz|rahmen|gabel|lenker|bindung|strang|stränge|rückgrat|antenne|wurzel|zweig|stiel|nerv|axon|faser|handle|rail|rope|cable|wire|leg|frame|"
                    r"strand|backbone|flagellum|flagella|bond|fibre|fiber|nerve|root|stem|dampfer")
SONNE, MOND = _endet(r"sonne|sun|stern|star"), _endet(r"mond|moon")
PLANET = _endet(r"merkur|venus|erde|mars|jupiter|saturn|uranus|neptun|pluto|planet|komet|mercury|earth|neptune|comet")
ZEIGER = _endet(r"zeiger|hand")
UHRZEIT = ((re.compile(r"sekunde|second"), 1.0), (re.compile(r"minute|(?:gro(?:ss|ß)|lang)er?\s|long\s|big\s"), 1 / 60), (re.compile(r"stunde|hour|(?:klein|kurz)er?\s|short\s|little\s"), 1 / 720))  # so schnell gegen den Sekundenzeiger
NUR_ZEIT = re.compile(r"(?:(?:der|die|the)\s+)?(?:stunden?|hours?|minuten?|minutes?|sekunden?|seconds?)")  # so nennt Claude die Zeiger auch
ZIFFERBLATT = re.compile(r"zifferblatt|\bdial\b|(?:clock|watch)\s?face")
UNRUH = _endet(r"unruh(?:reif|ring|rad|feder|spirale|welle|schenkel|speiche|schraube)?|spiralfeder|balance\s?(?:wheel|spring|staff)|hairspring")
HEMMUNG = re.compile(r"unruh|hemmung|escapement|balance\s?wheel")
ANKER = _endet(r"anker(?:gabel)?|ankerpaletten?|pallet(?:\s?fork)?|(?:pallet|escapement)\s?(?:lever|anchor)")  # nur in einer Uhr: Der Anker eines Elektromotors dreht sich
PENDEL = _endet(r"pendel(?:stange|stab|scheibe|linse|gewicht|kugel|arm)?|pendulum(?:\s?(?:rod|bob|arm|weight))?")
SCHWUNG = {"unruh": (1.9, 2.6), "anker": (0.16, 2.6), "pendel": (0.3, 2.0), "": (0.5, 2.0)}  # was hin und her schwingt: (so weit nach jeder Seite, so oft gegen eine Runde des Schnellsten)


def _heisst(muster: re.Pattern, text: str) -> int:
    """Wo im Hauptwort das Muster zuletzt passt (Ende), 0: gar nicht. "Rotor der Pumpe" ist ein Rotor, "pump impeller" ein Laufrad."""
    kern = _ZUSATZ.split(text.lower(), maxsplit=1)[0]
    return max((m.end() for m in muster.finditer(kern)), default=0)


# -- Der Plan ---------------------------------------------------------------------------------------------------------------------
class _Plan:
    def __init__(self, teile: list[dict], dazu: dict[int, str]):
        self.teile, self.dazu = teile, dazu
        self.bau = _Bau(teile, lambda name, t: [])
        self.dinge, self.gross, self.genau = self.bau.dinge, self.bau.gross, self.bau.genau
        self.achsen: dict[int, tuple] = {}
        self.zeiger: dict[int, float] = {}  # Zeiger einer Uhr und wie schnell sie gegen den Sekundenzeiger sind
        self.uhr, self.vorn = None, 1  # ihre gemeinsame Achse, und auf welcher Seite man die Uhr abliest
        self._finde_zeiger()
        self.hemmung = bool(self.zeiger) or any(HEMMUNG.search(self.text(i).lower()) for i in self.dinge)
        self.art = [self._art(i) if i in self.dinge else "" for i in range(len(teile))]
        self.plan: list[dict | None] = [None] * len(teile)
        self._vater = list(range(len(teile)))  # was zusammen läuft
        self.kurbeln: list[tuple] = []  # (Kolben, Pleuel, was ihn mitnimmt, Achse, Enden des Pleuels, Richtung des Kolbens, Arm)

    # -- Fragen an ein Teil --
    def text(self, i: int) -> str:
        return self.teile[i].get("text", "")

    def ist(self, muster: re.Pattern, i: int) -> bool:
        return bool(_heisst(muster, self.text(i)))

    def _art(self, i: int) -> str:
        t = self.teile[i]
        if i in self.zeiger:
            return "dreht"
        if self._schwingt(i, self.dazu.get(i) or t.get("lauf") or ""):
            return "schwingt"
        if self.ist(PENDEL, i) and t.get("lauf") != "dreht":  # die Scheibe unten am Pendel ist kein Rad
            return ""
        if gesagt := self.dazu.get(i) or t.get("lauf"):
            return gesagt if gesagt not in ("dreht", "pendelt") or not (self.ist(PLEUEL, i) or gesagt == "dreht" and self.ist(KURBEL, i)) else ""  # die gehen mit dem, woran sie sitzen
        if t["art"] in ("linie", "pfeil"):
            return ""
        if t["art"] in ("schaufeln", "zahnrad"):
            return "steht" if self.ist(LEIT, i) else "dreht"
        steht, dreht = _heisst(STEHT, self.text(i)), _heisst(DREHT, self.text(i))
        if _heisst(KOLBEN, self.text(i)) > steht and t["art"] in ("zylinder", "quader", "drehkoerper"):
            return "pendelt"
        if steht > dreht or steht and steht == dreht:
            return "steht"
        if dreht and not self.ist(KURBEL, i) and (t.get("mal", 1) > 1 and "um" in t or t["art"] in ("zylinder", "drehkoerper", "ring", "kugel", "feder") or t["art"] == "rohr" and len(t["punkte"]) > 2):
            return "dreht"
        lang = t["art"] == "rohr" or t["art"] == "zylinder" and math.dist(*t["punkte"]) > 2 * t["r"]
        if lang and not self.ist(KEIN_FLUSS, i) and not self.ist(PLEUEL, i) and (self.ist(FLUSS, i) or t["art"] == "rohr" and t.get("von") and t.get("nach")):
            return "fliesst"
        return ""

    # -- Uhren und was hin und her schwingt --
    def _finde_zeiger(self) -> None:
        """Am Namen, oder daran, dass lange Teile sich verschieden schnell um dieselbe Achse drehen. Alle drehen sich danach um eine gemeinsame Achse."""
        lang = [i for i in self.dinge if self.teile[i].get("mal", 1) == 1 and self.teile[i].get("lauf") != "steht" and self.teile[i]["art"] in ("platte", "quader", "linie", "pfeil", "zylinder", "drehkoerper")]
        uhr = any(self.ist(ZEIGER, i) or ZIFFERBLATT.search(self.text(i).lower()) or self.ist(UNRUH, i) for i in self.dinge)
        self.zeiger = {i: v for i in lang if (self.ist(ZEIGER, i) or (uhr or "um" in self.teile[i]) and NUR_ZEIT.fullmatch(self.text(i).strip().lower())) and (v := next((v for m, v in UHRZEIT if m.search(self.text(i).lower())), None))}
        if not self.zeiger:
            namenlos = [i for i in lang if (t := self.teile[i]).get("lauf") == "dreht" and t.get("tempo") and "um" in t and not self.text(i) and self.abstand(self.dinge[i].mitte, self.achse(i)) > 0.15 * self.dick(i, self.achse(i))]
            namenlos = [i for i in namenlos if self.gleiche_achse(self.achse(namenlos[0]), self.achse(i))]
            tempo = sorted({abs(self.teile[i]["tempo"]) for i in namenlos}, reverse=True)
            stufen = (1.0, 1 / 60, 1 / 720) if len(tempo) == 3 and tempo[0] > 5 * tempo[2] else (1 / 60, 1 / 720) if len(tempo) == 2 and 8 < tempo[0] / tempo[1] < 27 else (1.0, 1 / 60) if len(tempo) == 2 and 27 <= tempo[0] / tempo[1] < 100 else ()
            self.zeiger = {i: stufen[tempo.index(abs(self.teile[i]["tempo"]))] for i in namenlos if stufen}
        if not self.zeiger:
            return
        schnell = max(self.zeiger.values())
        self.zeiger = {i: v / schnell for i, v in self.zeiger.items()}
        rund = sorted((i for i in self.dinge if i not in self.zeiger and self.teile[i]["art"] in ("ring", "zylinder", "drehkoerper", "zahnrad") and self.teile[i].get("mal", 1) == 1), key=lambda i: -self.dinge[i].raum)
        eigen = [self.achse(i) for i in self.zeiger if "um" in self.teile[i]]
        u = eigen[0][1] if eigen else self.achse(rund[0])[1] if rund else [0.0, 0.0, 1.0]
        orte = [a[0] for a in eigen] + [self.achse(i)[0] for i in rund if abs(_mal(self.achse(i)[1], u)) > 0.99] + [e for i in self.zeiger for e in self.enden(i)]
        daran = lambda p: sum(self.dinge[i].naechster(_plus(p, u, _mal(_plus(self.dinge[i].mitte, p, -1), u)))[0] <= 0.04 * self.gross for i in self.zeiger)  # noqa: E731  wie viele Zeiger an diese Achse reichen
        self.uhr = max(orte, key=daran), u  # bei gleich vielen der erste: was Claude selbst als Achse nannte
        for i in self.zeiger:
            self.achsen[i] = self.uhr
        blatt = next((i for i in self.dinge if ZIFFERBLATT.search(self.text(i).lower())), None)
        if blatt is not None and _mal(_plus(self.dinge[blatt].mitte, self.dinge[min(self.zeiger)].mitte, -1), u) > self.genau:  # die Zeiger liegen hinter dem Blatt: Man liest sie von der anderen Seite ab
            self.vorn = -1

    def _schwingt(self, i: int, gesagt: str) -> bool:
        """Eine Unruh, ein Pendel, ein Hebel: Es dreht sich ein Stück und wieder zurück, statt zu kreisen oder zu gleiten."""
        t = self.teile[i]
        if gesagt in ("steht", "fliesst") or t.get("mal", 1) > 1:
            return False
        if self.ist(UNRUH, i) or self.hemmung and self.ist(ANKER, i):
            if self.ist(ANKER, i) and "um" not in t and t["art"] == "quader":  # sonst drehte er sich um seine Senkrechte
                self.achsen[i] = self.dinge[i].mitte, self.uhr[1] if self.uhr else [0.0, 0.0, 1.0]
            return t["art"] not in ("linie", "pfeil", "rohr", "kugel") and not (t["art"] == "feder" and not gesagt)
        if self.ist(PENDEL, i):
            a, b = sorted(self.enden(i), key=lambda p: p[1])
            if "um" in t:
                return True
            if b[1] - a[1] < 0.6 * math.dist(a, b) or b[1] - a[1] < 1.5 * max(self.dinge[i].mass[0], self.dinge[i].mass[2]):  # die Scheibe unten geht mit der Stange mit
                return False
            self.achsen[i] = b, [0.0, 0.0, 1.0]
            return True
        if gesagt != "pendelt" or self.ist(KOLBEN, i) or self.ist(PLEUEL, i) or KOLBEN_DABEI.search(self.text(i).lower()):
            return False
        if t["art"] in ("ring", "zahnrad", "schaufeln") or any(self.ist(UNRUH, j) and j != i and self.gleiche_achse(self.achse(i), self.achse(j)) for j in self.dinge if self.hemmung):  # auch die Welle der Unruh
            return True
        return "um" in t and not (t["art"] in ("zylinder", "drehkoerper", "feder", "quader") and abs(_mal(self.richtung(i), self.achse(i)[1])) > 0.99 and self.abstand(self.dinge[i].mitte, self.achse(i)) < 0.02 * self.gross)  # längs seiner Achse: Es gleitet

    def _schwinge(self, i: int) -> dict:
        wie = "unruh" if self.ist(UNRUH, i) else "pendel" if self.ist(PENDEL, i) else "anker" if self.hemmung and self.ist(ANKER, i) else ""
        weit, w = SCHWUNG[wie]
        if not wie and (tempo := abs(self.teile[i].get("tempo", 1.0))):
            w *= min(max(tempo, 0.25), 2.0)
        a = self.achse(i)
        return {"um": a, "schwingt": weit, "w": w, "z": 1, **({"folgt": True} if self.abstand(self.dinge[i].mitte, a) > 0.2 * self.dick(i, a) else {})}

    def achse(self, i: int) -> tuple[list, list]:
        """Worum es sich dreht: (Punkt, Richtung). Alle schauen gleich herum, egal, von welcher Seite Claude ihre Achse angab."""
        if i not in self.achsen:
            t = self.teile[i]
            art, p, um = t["art"], t["punkte"], t.get("um")
            if um and not (t.get("mal", 1) > 1 and (art in ("zahnrad", "schaufeln") or self.ist(RAD, i))):
                a, b = um
            elif art == "kugel":
                a, b = p[0], p[1] if len(p) > 1 and math.dist(*p) > 1e-9 else _plus(p[0], [0, 1, 0])
            elif art == "ring":
                a, b = p[0], p[1] if len(p) > 1 and math.dist(*p) > 1e-9 else _plus(p[0], [0, 0, 1])
            elif art == "quader":
                a = [(v + w) / 2 for v, w in zip(*p)]
                b = _plus(a, [0, 1, 0])
            elif art == "platte":
                a = [sum(q[k] for q in p) / len(p) for k in range(3)]
                b = _plus(a, _eins([sum(c[k] for c in (_kreuz(_plus(v, p[0], -1), _plus(w, p[0], -1)) for v, w in zip(p, p[1:]))) for k in range(3)]))
            else:
                a, b = p[0], p[-1] if math.dist(p[0], p[-1]) > 1e-9 else p[1]
            u = _eins(_plus(b, a, -1))
            self.achsen[i] = (a, u if max(u, key=abs) > 0 else [-v for v in u])
        return self.achsen[i]

    def abstand(self, p, achse) -> float:
        """Wie weit ein Punkt neben einer Achse liegt."""
        w = _plus(p, achse[0], -1)
        return math.hypot(*_plus(w, achse[1], -_mal(w, achse[1])))

    def gleiche_achse(self, a, b) -> bool:
        return _mal(a[1], b[1]) > 0.995 and self.abstand(b[0], a) < 0.02 * self.gross

    def nah(self, i: int, j: int, wie: float = 1.0) -> bool:
        return _luecke(self.dinge[i], self.dinge[j], grenze=self.genau * wie)[0] <= self.genau * wie

    def dick(self, i: int, achse) -> float:
        """So weit reicht es von dieser Achse weg."""
        t = self.teile[i]
        if self.gleiche_achse(achse, self.achse(i)) and t["art"] not in ("quader", "platte", "rohr", "kugel"):
            return max(t["r"], t.get("r2", 0.0) if t["art"] != "ring" else t["r"] + t.get("r2", 0.0), *(r for _, r in t.get("profil", ())), 0.0)
        l, h = self.dinge[i].kasten
        return max(self.abstand([(l, h)[a][0], (l, h)[b][1], (l, h)[c][2]], achse) for a in (0, 1) for b in (0, 1) for c in (0, 1))

    # -- Zusammen läuft --
    def zug(self, i: int) -> int:
        while self._vater[i] != i:
            i = self._vater[i]
        return i

    def binde(self, i: int, j: int) -> None:
        a, b = sorted((self.zug(i), self.zug(j)))
        self._vater[b] = a

    # -- Drehen --
    def drehe(self) -> None:
        for i, t in enumerate(self.teile):  # eine Nabe als Kugel sagt nicht, worum sie sich dreht: Sie geht mit dem, woran sie sitzt
            if self.art[i] == "dreht" and t["art"] == "kugel" and len(t["punkte"]) < 2 and "um" not in t and not t.get("lauf") and i not in self.dazu:
                self.art[i] = ""
        raeder = [i for i, a in enumerate(self.art) if a == "dreht"]
        satz = {i: i for i in raeder}  # was auf derselben Achse aneinander sitzt, dreht sich gleich

        def kopf(i: int) -> int:
            while satz[i] != i:
                i = satz[i]
            return i
        wellen = [i for i in self.dinge if i not in raeder and not self.art[i] and self.teile[i]["art"] == "zylinder" and "mal" not in self.teile[i]]  # auch ohne Namen
        for n, i in enumerate(raeder):
            for j in raeder[n + 1:]:
                if kopf(i) != kopf(j) and not self.je(i) and not self.je(j) and self.gleiche_achse(self.achse(i), self.achse(j)) and not self._anders(i, j) and (self.steckt(i, j) or self._eine_welle(i, j, wellen)):
                    satz[max(kopf(i), kopf(j))] = min(kopf(i), kopf(j))
        gesagt: dict[int, float] = {}
        for i in raeder:
            if self.teile[i].get("tempo"):
                gesagt.setdefault(kopf(i), self.teile[i]["tempo"])
        w, bahn = self._greifen(raeder, kopf, gesagt)
        raeder = [i for i in raeder if self.art[i] == "dreht"]
        for i in raeder:
            t, je = self.teile[i], self.je(i)
            rund = t["art"] in ("zylinder", "drehkoerper", "ring", "kugel") and not t.get("um")
            self.plan[i] = {"um": self.achse(i), "w": w[kopf(i)], **({"je": True} if je else {}), **({"bahn": bahn[i][0], "wb": bahn[i][1], "folgt": True} if i in bahn else {}), **({"strich": self.achse(i)} if rund else {}),
                            "z": t["anzahl"] if t["art"] in ("schaufeln", "zahnrad") else t.get("mal", 1) if t.get("um") else 1}
            if i in self.zeiger or t.get("um") and t.get("mal", 1) == 1:
                self.plan[i]["folgt"] = True
            self.binde(i, kopf(i))
        schwingen = [i for i, a in enumerate(self.art) if a == "schwingt"]
        for i in sorted(schwingen, key=lambda i: not (self.ist(UNRUH, i) or self.ist(PENDEL, i))):  # der Steg der Unruh hat oft keinen Namen: Er schwingt mit ihr
            mit = next((j for j in schwingen if self.plan[j] and (self.ist(UNRUH, j) or self.ist(PENDEL, j)) and self.gleiche_achse(self.achse(j), self.achse(i))), None)
            self.plan[i] = self._schwinge(i) | ({k: self.plan[mit][k] for k in ("schwingt", "w")} if mit is not None else {})
        self._nimm_mit(schwingen + raeder)

    def je(self, i: int) -> bool:
        """Mehrere davon, und jedes dreht sich um seine eigene Achse: Räder eines Wagens, Planetenräder."""
        t = self.teile[i]
        if t.get("mal", 1) < 2:
            return False
        a = self.achse(i)
        if "um" in t:
            return not (self.abstand(t["um"][0], a) < 0.02 * self.gross and self.abstand(t["um"][1], a) < 0.02 * self.gross)
        return self.abstand(_plus(a[0], t["schritt"]), a) > 0.02 * self.gross

    def steckt(self, i: int, j: int) -> bool:
        """Auf derselben Achse: Sitzt das eine auf dem anderen? Zwischen Welle und Schaufeln lässt Claude oft eine Lücke. Ein Hohlrad läuft um das Rad darin herum."""
        a, b = self.teile[i], self.teile[j]
        if self.nah(i, j):
            return True
        if any(t["art"] == "zahnrad" and t.get("r2", 0) > t["r"] for t in (a, b)) or a["art"] == b["art"] == "zahnrad":
            return False
        u = self.achse(i)[1]
        (l, h), (m, n) = (sorted(sum(e[k] * u[k] for k in range(3)) for e in self.dinge[x].kasten) for x in (i, j))
        return min(h, n) > max(l, m) - (0.05 * self.gross if self.ist(WELLE, i) or self.ist(WELLE, j) else 0)

    def _eine_welle(self, i: int, j: int, wellen: list[int]) -> bool:
        """Zwei Räder hintereinander, die sich nicht berühren: Claude gab beiden dasselbe Tempo, oder eine Welle geht durch beide. Auf der Achse der Zeiger liegen mehrere Wellen ineinander."""
        if self.teile[i].get("tempo") and self.teile[i].get("tempo") == self.teile[j].get("tempo"):
            return True
        rotor = [k for k in (i, j) if self.teile[k]["art"] == "schaufeln" or self.teile[k].get("mal", 1) > 1 and "um" in self.teile[k]]
        if len(rotor) == 1 and self.teile[i + j - rotor[0]]["art"] == "zahnrad":  # das Zahnrad hinter dem Rotor eines Windrads: Die Welle dazwischen steckt in der Gondel
            return True
        return not (self.uhr and self.gleiche_achse(self.achse(i), self.uhr)) and any(self.teile[k]["r"] < min(self.dick(i, self.achse(i)), self.dick(j, self.achse(j))) and self.gleiche_achse(self.achse(k), self.achse(i)) and self.nah(k, i) and self.nah(k, j) for k in wellen)

    def _anders(self, i: int, j: int) -> bool:
        """Claude gab beiden ein eigenes Tempo: zwei Wellen ineinander. Und ein Zeiger geht nur mit seinesgleichen, nie mit dem Rad dahinter."""
        if i in self.zeiger or j in self.zeiger:
            return self.zeiger.get(i) != self.zeiger.get(j)
        a, b = self.teile[i].get("tempo"), self.teile[j].get("tempo")
        return bool(a and b and a != b)

    def eingriff(self, i: int, j: int, tiefer: float = 0.0) -> tuple[float, list] | None:
        """Greifen zwei Zahnräder ineinander? (so viel schneller dreht sich j, Richtung von i zum Eingriff). tiefer: So viel zu nahe gilt auch noch."""
        a, b, (p, u), (q, v) = self.teile[i], self.teile[j], self.achse(i), self.achse(j)
        if "zahnrad" != a["art"] or a["art"] != b["art"]:
            return None
        weg = _plus(q, p, -1)
        if abs(_mal(u, v)) > 0.99:
            quer = _plus(weg, u, -_mal(weg, u))
            d, enden = math.hypot(*quer), [sorted(_mal(_plus(e, p, -1), u) for e in t["punkte"]) for t in (a, b)]
            if min(enden[0][1], enden[1][1]) - max(enden[0][0], enden[1][0]) < -0.01 * self.gross or d < 1e-9:
                return None
            hohl = [t.get("r2", 0) > t["r"] for t in (a, b)]
            soll = abs(a["r"] - b["r"]) if any(hohl) else a["r"] + b["r"]
            zahn = 2 * max(a["r"] / a["anzahl"], b["r"] / b["anzahl"])  # der Modul: So hoch steht ein Zahn über den Teilkreis hinaus
            if all(hohl) or any(hohl) and hohl[0] != (a["r"] > b["r"]) or not -max(2 * zahn, 0.06 * soll, tiefer * soll) <= d - soll <= max(2 * zahn, 0.06 * soll):
                return None
            hin = _eins(quer)
            if hohl[1]:  # vom kleinen Rad aus liegt der Eingriff auf der Seite, wo die Mitte des Hohlrads nicht ist
                hin = [-x for x in hin]
            return (1 if any(hohl) else -1) * math.copysign(1, _mal(u, v)) * a["anzahl"] / b["anzahl"], hin
        if abs(_mal(u, v)) > 0.8 or not self.nah(i, j, 3):
            return None
        rand = lambda m, n, r, ziel: _plus(m, _eins(_plus(_plus(ziel, m, -1), n, -_mal(_plus(ziel, m, -1), n))), r)  # noqa: E731  Kegelräder: Am Eingriff laufen beide gleich schnell in dieselbe Richtung
        ort = [(x + y) / 2 for x, y in zip(rand(p, u, a["r"], q), rand(q, v, b["r"], p))]
        gleich = _mal(_kreuz(u, _plus(ort, p, -1)), _kreuz(v, _plus(ort, q, -1)))
        return (math.copysign(a["anzahl"] / b["anzahl"], gleich), _eins(_plus(ort, p, -1))) if abs(gleich) > 1e-9 else None

    def _greifen(self, raeder: list[int], kopf, gesagt: dict) -> tuple[dict, dict]:
        """Wie schnell sich jeder Satz dreht, und welche Räder dabei um ein anderes herum wandern (Planetengetriebe mit stehendem Hohlrad)."""
        zahn = [i for i, t in enumerate(self.teile) if t["art"] == "zahnrad" and i in self.dinge]
        kanten = [(i, j, e[0]) for n, i in enumerate(zahn) for j in zahn[n + 1:] if (e := self.eingriff(i, j))]
        w, bahn, traeger = {}, {}, [i for i in raeder if self.ist(TRAEGER, i)] + [i for i in self.dinge if self.ist(TRAEGER, i) and i not in raeder and self.art[i] != "steht"]
        for hohl in [i for i in zahn if self.teile[i].get("r2", 0) > self.teile[i]["r"]]:
            planeten = [j if i == hohl else i for i, j, _ in kanten if hohl in (i, j)]
            sonne = next((s for s in zahn if s != hohl and s not in planeten and self.gleiche_achse(self.achse(hohl), self.achse(s)) and any({s, p} == {i, j} for p in planeten for i, j, _ in kanten)), None)
            if sonne is None or self.art[sonne] != "dreht" or not (self.art[hohl] == "steht" or traeger) or any(self.art[p] != "dreht" for p in planeten):
                continue
            zs, zh, ws = self.teile[sonne]["anzahl"], self.teile[hohl]["anzahl"], gesagt.get(kopf(sonne), 1.0)
            wt = ws * zs / (zs + zh)
            w[kopf(sonne)] = ws
            self.art[hohl] = "steht"
            for p in planeten:
                w[kopf(p)] = -(ws - wt) * zs / self.teile[p]["anzahl"]
                bahn[p] = (self.achse(sonne), wt)
                self.binde(p, sonne)
            for t in traeger:
                self.art[t] = "dreht"
                self.plan[t] = {"um": self.achse(sonne), "w": wt, "z": 1}
                self.binde(t, sonne)
        kanten = [(i, j, f) for i, j, f in kanten if self.art[i] == self.art[j] == "dreht" and i not in bahn and j not in bahn]
        for i, j, _ in kanten:
            self.binde(i, j)
        for start in dict.fromkeys([*(k for k in gesagt if k not in w), *(kopf(i) for i in raeder)]):
            if start in w:
                continue
            v, lauf = {start: 1.0}, [start]  # erst nur das Verhältnis: Zwei Räder, die ineinandergreifen, drehen sich immer gegenläufig und nach ihren Zähnen, was Claude auch dazu sagt
            for k in lauf:
                for i, j, f in kanten:
                    for a, b, g in ((i, j, f), (j, i, 1 / f)):
                        if kopf(a) == k and kopf(b) not in v and kopf(b) not in w:
                            v[kopf(b)] = v[k] * g
                            lauf.append(kopf(b))
            mal = self._tempo(v, gesagt, {k: [i for i in raeder if kopf(i) == k] for k in v})
            w |= {k: x * mal for k, x in v.items()}
        for i in raeder:
            if i not in w and i in traeger and self.plan[i]:
                w[kopf(i)] = self.plan[i]["w"]
        return w, bahn

    def _tempo(self, v: dict, gesagt: dict, raeder: dict) -> float:
        """Womit das Verhältnis v zum Tempo wird: was Claude zuerst sagte, sonst ist das schnellste Rad das Mass. In einer Uhr geben die Zeiger es vor."""
        mal = next((gesagt[k] / v[k] for k in gesagt if k in v), None)
        if self.uhr is None:
            return mal if mal else 1 / max(map(abs, v.values()))
        alle = [(k, i) for k, l in raeder.items() for i in l]
        zeiger = next((self.zeiger[i] / v[k] for k, i in alle if i in self.zeiger), None)
        sekunde = next((1 / v[k] for k, i in alle if self.ist(RAD, i) and UHRZEIT[0][0].search(self.text(i).lower()) and any(UHRZEIT[0][0].search(self.text(j).lower()) for j in self.zeiger)), None)
        if mal and not zeiger and (j := next((j for j, z in self.zeiger.items() if z == 1 and self.teile[j].get("tempo")), None)) is not None:  # sein Mass ist sein eigener schnellster Zeiger
            mal /= abs(self.teile[j]["tempo"])
        for k, i in alle:  # ein Rad, dem Claude dasselbe Tempo gab wie einem Zeiger
            for j in sorted(self.zeiger, key=lambda j: -self.zeiger[j]):
                if not zeiger and not sekunde and self.teile[i].get("tempo") and abs(self.teile[i]["tempo"]) == abs(self.teile[j].get("tempo", 0)):
                    sekunde = self.zeiger[j] / v[k]
        mal = abs(zeiger or sekunde or mal or 1 / max(map(abs, v.values())))
        mitte = next((k for k, i in alle if self.gleiche_achse(self.achse(i), self.uhr)), next(iter(v)))  # was auf der Achse der Zeiger sitzt, dreht sich wie sie im Uhrzeigersinn
        return math.copysign(mal, -self.vorn * v[mitte])

    def _nimm_mit(self, raeder: list[int]) -> None:
        """Was an etwas sitzt, das sich dreht, dreht sich mit: Haube, Speichen, Schrauben, Kurbelzapfen."""
        offen = [i for i in raeder if self.plan[i] and "bahn" not in self.plan[i] and not self.plan[i].get("je")]
        frei = [i for i in self.dinge if not self.art[i] and self.plan[i] is None and self.teile[i]["art"] not in ("linie", "pfeil")]
        from .modelle import nummern
        while offen:
            k = offen.pop(0)
            achse, w = self.plan[k]["um"], self.plan[k]["w"]
            for i in list(frei):
                if not (warum := self._sitzt(i, k, achse, nummern)):
                    continue
                t = self.teile[i]
                self.plan[i] = {"um": achse, "w": w * (0.4 if warum == "waelzt" else 1), "z": t.get("mal", 1) if t.get("um") else 1, **({"schwingt": self.plan[k]["schwingt"]} if "schwingt" in self.plan[k] else {})}
                if t["art"] in ("zylinder", "drehkoerper", "ring", "kugel") and "um" not in t and self.gleiche_achse(achse, self.achse(i)):
                    self.plan[i]["strich"] = achse
                elif t.get("mal", 1) == 1 and (weg := self.abstand(self.dinge[i].mitte, achse)) > self.dick(i, achse) - weg:  # es liegt ganz neben der Achse
                    self.plan[i]["folgt"] = True
                self.binde(i, k)
                frei.remove(i)
                if warum != "waelzt":
                    offen.append(i)

    def _sitzt(self, i: int, k: int, achse, nummern) -> str:
        t = self.teile[i]
        rund = t["art"] in ("zylinder", "drehkoerper", "ring") and "um" not in t and self.gleiche_achse(achse, self.achse(i))
        kranz = t.get("mal", 1) > 2 and "um" in t and all(self.abstand(p, achse) < 0.02 * self.gross for p in t["um"])
        if self.ist(PLEUEL, i) or self.ist(FLUSS, i) and t["art"] == "rohr":
            return ""
        if self.ist(UNRUH, i) and self.ist(UNRUH, k) or self.ist(PENDEL, i) and self.ist(PENDEL, k):
            return "sitzt" if self.nah(i, k, 5) or rund else ""
        if self.plan[k].get("folgt") and not t.get("an"):
            return ""
        if self.uhr and (k in self.zeiger or kranz and self.dick(i, achse) > 1.05 * self.dick(k, achse)):  # die Stundenstriche gehen nicht mit dem Rad dahinter mit
            return ""
        if kranz and self.ist(KUGELN, i) or self.ist(KAEFIG, i) and (rund or kranz):  # Kugellager: Sie wälzen sich zwischen dem Ring, der sich dreht, und dem, der steht
            return "waelzt" if self.nah(i, k, 3) or self.ist(KAEFIG, i) else ""
        if t.get("an") and k in nummern(t["an"], [{} if j == i else x for j, x in enumerate(self.teile)]):
            return "an"
        if self.ist(KURBEL, i) and "um" not in t and not self.plan[k].get("folgt"):  # zwischen Welle und Zapfen klafft oft eine Lücke, weil die Wangen fehlen
            (a, b), (c, d) = (sorted(_mal(e, achse[1]) for e in ([(l, h)[v > 0][x] for x, v in enumerate(achse[1])], [(h, l)[v > 0][x] for x, v in enumerate(achse[1])])) for l, h in (self.dinge[i].kasten, self.dinge[k].kasten))
            if min(b, d) > max(a, c) and abs(_mal(self.achse(i)[1], achse[1])) > 0.99 and self.abstand(self.dinge[i].mitte, achse) < 4 * self.dick(k, achse):
                return "sitzt"
        if self.plan[k].get("folgt") or not self.nah(i, k):  # die gezeichnete Bahn geht nicht mit dem Planeten mit
            return ""
        if self.ist(KURBEL, i) or kranz or self.ist(DREHT, i):
            return "sitzt"
        nabe = self.teile[k]["r"] if self.teile[k]["art"] == "schaufeln" else self.dick(k, achse)
        return "nabe" if rund and self.dick(i, achse) <= 1.2 * nabe or not self.text(i) and self.dick(i, achse) <= 1.05 * self.dick(k, achse) else ""

    # -- Hin und her --
    def enden(self, i: int) -> list[list]:
        t = self.teile[i]
        if t["art"] in ("quader", "platte"):
            (l, h), m = self.dinge[i].kasten, self.dinge[i].mitte
            k = max(range(3), key=lambda a: h[a] - l[a])
            return [[v if a != k else e[k] for a, v in enumerate(m)] for e in (l, h)]
        return [t["punkte"][0], t["punkte"][-1]]

    def pendle(self) -> None:
        staebe = [i for i in self.dinge if self.ist(PLEUEL, i) and not self.art[i] and self.teile[i]["art"] != "pfeil"]
        gelenkig = [i for i, p in enumerate(self.plan) if p and "w" in p and not p.get("je") and "bahn" not in p]
        for i in [i for i, a in enumerate(self.art) if a == "pendelt"]:
            t = self.teile[i]
            stab = min((s for s in staebe if self.plan[s] is None and self.nah(s, i, 10)), key=lambda s: _luecke(self.dinge[s], self.dinge[i])[0], default=None)
            dreher = min((k for k in gelenkig if stab is not None and self.nah(stab, k, 10)), key=lambda k: (not self.ist(KURBEL, k), _luecke(self.dinge[stab], self.dinge[k])[0]), default=None)
            if dreher is None or not self._kurbel(i, stab, dreher):
                self._frei_hin_und_her(i, t)
                if stab is not None:
                    self.plan[stab] = {"mit": i, "folgt": True}
                    self.binde(stab, i)
            for j in self.dinge:  # Kolbenstange, Kolbenring, Kolbenbolzen
                if self.plan[j] is None and not self.art[j] and j != stab and KOLBEN_DABEI.search(self.text(j).lower()) and self.nah(i, j, 3):
                    self.plan[j] = {"mit": i, "folgt": True}
                    self.binde(j, i)

    def _kurbel(self, i: int, stab: int, dreher: int) -> bool:
        """Kolben, Pleuel, Kurbel: Der Kolben fährt genau so weit, wie der Kurbelzapfen ihn schiebt."""
        achse, a, b = self.plan[dreher]["um"], *self.enden(stab)
        if self.dinge[dreher].naechster(a)[0] > self.dinge[dreher].naechster(b)[0]:
            a, b = b, a
        d = self.richtung(i)
        if abs(_mal(d, achse[1])) > 0.2:
            return False
        lang, w = math.dist(a, b), _plus(a, achse[0], -1)
        arm = math.hypot(*_plus(w, achse[1], -_mal(w, achse[1])))
        x, y = _eins(_plus(w, achse[1], -_mal(w, achse[1]))), _kreuz(achse[1], _eins(_plus(w, achse[1], -_mal(w, achse[1]))))
        for n in range(24):  # reicht der Pleuel auf der ganzen Runde? Sonst klemmte es
            z = _plus(_plus(_plus(b, a, -1), x, arm * (1 - math.cos(n * math.pi / 12))), y, -arm * math.sin(n * math.pi / 12))
            if math.hypot(*_plus(z, d, -_mal(z, d))) > 0.98 * lang:
                return False
        if arm < 0.015 * self.gross:
            return False
        self.plan[i] = {"schub": [d, dreher, a, b], "folgt": True}
        self.plan[stab] = {"stab": [dreher, a, i, b], "folgt": True}
        self.binde(i, dreher)
        self.binde(stab, dreher)
        self.kurbeln.append((i, stab, dreher, achse, a, b, d, arm))
        return True

    def richtung(self, i: int) -> list:
        t = self.teile[i]
        if t["art"] in ("quader", "platte"):
            a, b = self.enden(i)
            return _eins(_plus(b, a, -1))
        return self.achse(i)[1]

    def _frei_hin_und_her(self, i: int, t: dict) -> None:
        """Ohne Kurbel: so weit, wie im Zylinder Platz ist, sonst rund ein Drittel seiner Länge."""
        d, ding = self.richtung(i), self.dinge[i]
        spanne = lambda k: sorted(sum(e[a] * d[a] for a in range(3)) for e in k.kasten)  # noqa: E731
        (l, h), weit = spanne(ding), 0.35 * max(ding.mass)
        mitte = 0.0
        for j, z in self.dinge.items():
            if j != i and self.art[j] not in ("dreht", "pendelt", "fliesst") and all(z.kasten[0][a] <= ding.mitte[a] <= z.kasten[1][a] for a in range(3)) and self.abstand(z.mitte, (ding.mitte, d)) < 0.1 * max(z.mass):
                zl, zh = spanne(z)
                if (luft := (zh - zl) - (h - l)) > 0.2 * (h - l):
                    mitte, weit = (zl + zh - l - h) / 2, 0.42 * luft
                    break
        ab = math.asin(min(max(-mitte / weit, -1.0), 1.0))  # er beginnt dort, wo er steht
        self.plan[i] = {"hin": [v * weit for v in d], "w": t.get("tempo") or 1.0, "ab": ab, "folgt": True}

    # -- Planeten --
    def kreise(self) -> None:
        kugeln = [i for i in self.dinge if self.teile[i]["art"] == "kugel" and not self.art[i] and self.plan[i] is None]
        ringe = [i for i in self.dinge if self.teile[i]["art"] == "ring" and not self.art[i] and self.teile[i].get("r2", 1e9) <= 0.06 * self.teile[i]["r"]]
        bahnen: dict[int, tuple] = {}
        mitte = lambda i: self.teile[i]["punkte"][0]  # noqa: E731
        for i in kugeln:
            t = self.teile[i]
            for r in ringe:  # Umlaufbahnen, auch die Schalen eines Atoms
                a, w = self.achse(r), _plus(mitte(i), mitte(r), -1)
                hoch = _mal(w, a[1])
                if math.hypot(math.hypot(*_plus(w, a[1], -hoch)) - self.teile[r]["r"], hoch) <= max(0.6 * t["r"], 0.04 * self.teile[r]["r"]):
                    bahnen[i] = (a, self.teile[r]["r"])
                    break
        sonne = next((i for i in kugeln if self.ist(SONNE, i)), None)
        for i in kugeln:  # ohne gezeichnete Bahn genügt der Name
            if sonne not in (None, i) and i not in bahnen and self.ist(PLANET, i) and math.dist(mitte(i), mitte(sonne)) > self.teile[sonne]["r"]:
                bahnen[i] = ((mitte(sonne), [0.0, 1.0, 0.0]), math.dist(mitte(i), mitte(sonne)))
        for i in kugeln:
            if self.ist(MOND, i) and i not in bahnen and (erde := min((k for k in bahnen if math.dist(mitte(i), mitte(k)) < 6 * self.teile[k]["r"]), key=lambda k: math.dist(mitte(i), mitte(k)), default=None)) is not None:
                self.plan[i] = {"um": (mitte(erde), [0.0, 1.0, 0.0]), "w": 1.0, "mit": erde, "folgt": True, "z": 1}
                self.binde(i, erde)
        von_claude = [i for i, p in enumerate(self.plan) if p and p.get("folgt") and "um" in p and self.teile[i]["art"] == "kugel" and i not in bahnen and "mit" not in p]
        if not bahnen and not von_claude:
            return
        innen, erste = min((r for _, r in bahnen.values()), default=1.0), min(bahnen, default=0)
        for i, (a, r) in bahnen.items():  # aussen geht es langsamer (Kepler)
            self.plan[i] = {"um": a, "w": self.teile[i].get("tempo") or max((innen / r) ** 1.5, 0.05), "z": self.teile[i].get("mal", 1), "folgt": True}
            self.binde(i, erste)
        for j in self.dinge:  # die Ringe des Saturns, die Kontinente der Erde
            if self.plan[j] is None and not self.art[j] and self.teile[j]["art"] not in ("linie", "pfeil") and j not in ringe or j in ringe and any(math.dist(mitte(j), mitte(i)) < self.teile[i]["r"] for i in (*bahnen, *von_claude)):
                if (k := next((i for i in (*bahnen, *von_claude) if i != j and math.dist(self.dinge[j].mitte, mitte(i)) < 1.3 * self.teile[i]["r"]), None)) is not None:
                    self.plan[j] = {"mit": k, "folgt": True}
                    self.binde(j, k)

    # -- alles --
    def baue(self) -> list[dict | None]:
        if any(a in ("dreht", "schwingt") for a in self.art):
            self.drehe()
        self.pendle()
        self.kreise()
        for i, a in enumerate(self.art):
            if a == "fliesst":
                self.plan[i] = {"fliesst": self.teile[i].get("tempo") or 1.0}
        for i, p in enumerate(self.plan):  # an einem Rad bleibt der Punkt seines Schilds stehen; auf einem Arm, einem Träger oder drei Flügeln läge dort bald etwas anderes: Er geht mit
            if p and "um" in p and not p.get("folgt") and "schwingt" not in p and (self.teile[i]["art"] in ("quader", "platte", "rohr") or 1 < self.teile[i].get("mal", 1) <= 6 and "um" in self.teile[i]):
                p["zeigt"] = True
        if self.zeiger:  # eine Uhr läuft als Ganzes: Hielte ein Teil allein mit, stimmte das Verhältnis nicht mehr
            for i, p in enumerate(self.plan):
                if p and "um" in p:
                    self.binde(i, min(self.zeiger))
        schnell = max((abs(p.get(k, 0)) for p in self.plan if p and "schwingt" not in p for k in ("w", "wb")), default=0) / (2.5 if self.zeiger else 1)  # in einer Uhr sind die Zeiger das Mass, das Hemmungsrad darf ihnen vorauseilen
        for p in self.plan:  # tempo ist ein Verhältnis: Das Schnellste braucht ein paar Sekunden je Runde, der Rest entsprechend länger
            for k in ("w", "wb"):
                if p and k in p and schnell > 1 and "schwingt" not in p:
                    p[k] /= schnell
        fluss = max((abs(p["fliesst"]) for p in self.plan if p and "fliesst" in p), default=0)
        for p in self.plan:
            if p and "fliesst" in p and fluss > 1:
                p["fliesst"] /= fluss
        stellen = self.bau.stellen + 2
        rund = lambda v: [rund(x) for x in v] if isinstance(v, (list, tuple)) else round(v, stellen) if isinstance(v, float) else v  # noqa: E731
        fest = ("w", "wb", "ab", "fliesst", "schwingt")  # keine Masse des Modells: genau
        return [None if p is None else {k: round(v, 9) if k in fest else [p[k][0] and rund(p[k][0]), [round(x, 6) for x in p[k][1]]] if k in ("um", "bahn", "strich") else [[round(x, 6) for x in v[0]], v[1], rund(v[2]), rund(v[3])] if k == "schub" else rund(v)
                                        for k, v in p.items()} | {"zug": self.zug(i)} for i, p in enumerate(self.plan)]


def plane(teile: list[dict], dazu: dict[int, str] | None = None) -> list[dict | None]:
    """Je Teil (geprüft, aus tafel.py), wie es sich bewegt, oder None. dazu: was der Nutzer selbst von einem Teil verlangt ({Nummer: "dreht"}).
    zug: Was dieselbe Zahl hat, hängt zusammen und läuft nur gemeinsam."""
    try:
        return _Plan(teile, dazu or {}).baue()
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):  # lieber steht es still, als dass der Auftrag daran scheitert
        return [None] * len(teile)


# -- Damit beim Laufen nichts durcheinander hindurchfährt: ein paar Prozent an den Massen, schon im ruhenden Modell ---------------------------------
def passend(teile: list[dict]) -> bool:
    """An Ort und Stelle, vor dem Zeichnen. Kostet nur, wo es Zahnräder, einen Pleuel oder Schaufeln in einem Gehäuse gibt. True: Ein Gehäuse umschliesst jetzt, was vorher herausragte, dann sieht man es nur
    noch aufgeschnitten."""
    zu = False
    try:
        gedreht = [t for t in teile if t["art"] == "zahnrad" and "winkel" not in t]
        for genau in (False, True) if any(t["art"] == "zahnrad" for t in teile) else ():
            _raeume(teile, genau)
            einrasten(teile)
            if genau or not any(w.stoesst() for w in _werke(_Plan(teile, {}))):  # oft ist es damit gut; sonst nochmals, und diesmal rückt auch, was nur wenig danebenliegt
                break
            for t in gedreht:
                t.pop("winkel", None)
        _wellen(teile)
        if any("zeiger" in (n := t.get("text", "").lower()) or "hand" in n or t.get("lauf") == "dreht" and "um" in t for t in teile):
            _staffle(teile)
        if any("pleuel" in (n := t.get("text", "").lower()) or "schubstange" in n or "rod" in n for t in teile):
            _kroepfe(teile)
            _kurbeltrieb(teile)
        zu = _raum_fuer_schaufeln(teile)
        _schaufeln(teile)
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):  # dann so, wie Claude es angab
        pass
    return zu


# -- Was doppelt dasteht ---------------------------------------------------------------------------------------------------------------
# Claude schickt ein Teil manchmal nochmals unter einem anderen Namen ("Stunden", später "Stundenzeiger"), und das Programm hängte es an: Auf des Nutzers Uhr vom 23.12. hatte jeder Zeiger
# einen Zwilling. Dasselbe Teil ist, was denselben Zweck hat und am selben Platz sitzt; bei den Zeigern einer Uhr genügt, dass sie sich um dasselbe drehen. Zwei Räder stehen nebeneinander und bleiben zwei
def _zeit(name: str) -> int:
    """1 Sekunden-, 2 Minuten-, 3 Stundenzeiger; 0: kein Zeiger. Strenger als ZEIGER: "Sekundenzeiger-Welle" und "Stundenzeiger 2" sind etwas anderes."""
    n = name.strip().lower()
    if not NUR_ZEIT.fullmatch(n) and not re.search(r"(?:zeiger|hand)$", n) and not re.match(r"(?:zeiger|hand)\W", n) or re.search(r"\d", n):
        return 0
    return next((k for k, (m, _) in enumerate(UHRZEIT, 1) if m.search(n)), 0)


def _ein_zweck(a: str, b: str) -> bool:
    """Heissen sie nach derselben Sache? "Gehäuse" und "Motorgehäuse", "Hours" und "Stundenzeiger", aber nicht "Kolben" und "Kolbenring"."""
    a, b = sorted((a.strip().lower(), b.strip().lower()), key=len)
    if _zeit(a) or _zeit(b):
        return _zeit(a) == _zeit(b)
    return a == b or len(a) > 3 and b.endswith(a)


def _ein_platz(p: _Plan, i: int, j: int) -> bool:
    if i not in p.dinge or j not in p.dinge:
        return False
    a, b, s, t = p.dinge[i], p.dinge[j], p.teile[i], p.teile[j]
    if i in p.zeiger and j in p.zeiger:
        def nabe(k: int, d) -> tuple[list, float]:  # worum dieser Zeiger sich dreht, und wie lang er von dort aus ist
            um = p.teile[k].get("um")
            mitte = um[0] if um else d.naechster(_plus(p.uhr[0], p.uhr[1], _mal(_plus(d.mitte, p.uhr[0], -1), p.uhr[1])))[1]
            return mitte, p.dick(k, (mitte, p.uhr[1]))
        (m, lang), (n, kurz) = sorted((nabe(i, a), nabe(j, b)), key=lambda x: -x[1])  # ersetzte Zeiger sitzen oft etwas daneben und sind kleiner
        return p.abstand(n, (m, p.uhr[1])) <= 0.5 * lang and kurz > 0.4 * lang
    if s["art"] != t["art"] or s.get("mal", 1) != t.get("mal", 1) or any(abs(s.get(k, 0) - t.get(k, 0)) > 0.12 * max(s.get(k, 0), t.get(k, 0), s["r"], t["r"]) for k in ("r", "r2", "innen")):
        return False
    spiel = 0.003 * p.gross
    if any(abs(m - n) > 0.3 * max(x, y) + spiel or abs(x - y) > 0.12 * max(x, y) + spiel for m, n, x, y in zip(a.mitte, b.mitte, a.mass, b.mass)):
        return False
    fern = lambda q, r: max(min(math.dist(v, w) for w in r) for v in q)  # noqa: E731  zwei gekreuzte Streben haben denselben Kasten
    return s["art"] == "quader" or max(fern(s["punkte"], t["punkte"]), fern(t["punkte"], s["punkte"])) <= 0.12 * max(*a.mass, *b.mass) + spiel


def ohne_doppelte(teile: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """(jedes Teil nur einmal, alter Name in Kleinbuchstaben → der, der jetzt gilt). Das spätere gilt; was es nicht sagt (Farbe, Lauf, Achse), hat es vom früheren. Beim Namen gewinnt der ganze:
    "Stundenzeiger" vor "Stunden". Kostet nur, wo zwei nach derselben Sache heissen."""
    namen = [str(t.get("text") or "") for t in teile]
    paare = [(i, j) for j in range(len(teile)) for i in range(j) if namen[i] and namen[j] and _ein_zweck(namen[i], namen[j])]
    if not paare:
        return teile, {}
    try:
        p = _Plan([teil(t) for t in teile], {})
        weg = {}
        for i, j in reversed(paare):
            if i not in weg and j not in weg and _ein_platz(p, i, j):
                weg[i] = j
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError, AttributeError):  # was daran falsch ist, sagt danach tafel.py
        return teile, {}
    neu = {}
    for i, j in weg.items():
        t = teile[j]
        t |= {k: teile[i][k] for k in ("farbe", "lauf", "tempo", "um") if k in teile[i] and k not in t and (k != "um" or i in p.zeiger)}
        if NUR_ZEIT.fullmatch(t["text"].strip().lower()) and not NUR_ZEIT.fullmatch(namen[i].strip().lower()):
            t["text"] = namen[i]
        neu |= {n.lower(): j for n in (namen[i], namen[j])}
    neu = {n: teile[j]["text"] for n, j in neu.items() if n != teile[j]["text"].lower()}
    aus = [t for i, t in enumerate(teile) if i not in weg]
    for t in aus:
        t |= {k: neu[t[k].strip().lower()] for k in ("an", "von", "nach") if isinstance(t.get(k), str) and t[k].strip().lower() in neu}
    return aus, neu


_hohl = lambda t: t.get("r2", 0) > t["r"]  # noqa: E731  ein Hohlrad: Die Zähne stehen nach innen
_modul = lambda t: 2 * t["r"] / t["anzahl"]  # noqa: E731  so hoch steht ein Zahn über den Teilkreis hinaus


class _Werk:
    """Alle einfachen Zahnräder auf gleich gerichteten Achsen, von vorn gesehen: je Achse ein Punkt, an dem ihre Räder sitzen. Und worin sie stecken."""
    def __init__(self, p: _Plan, raeder: list[int]):
        self.p, self.teile, self.u = p, p.teile, p.achse(raeder[0])[1]
        self.x, self.y = _quer(self.u)
        self.raeder, self.rest = raeder, 150_000  # so viel darf loese rechnen, rund eine Zehntelsekunde
        self.hoch = {i: self.spanne(i) for i in p.dinge}
        self.ort = {i: self.flach(p.achse(i)[0]) for i in raeder}
        self.achse: dict[int, int] = {i: i for i in raeder}  # welche Räder auf derselben Achse sitzen: dieselbe Zahl
        for n, i in enumerate(raeder):
            for j in raeder[n + 1:]:
                nah, gross = math.dist(self.ort[i], self.ort[j]), max(self.teile[i]["r"], self.teile[j]["r"])
                lose = nah < 0.4 * gross and not (p.text(i) and p.text(j)) and -0.02 * p.gross < self.gemeinsam(i, j) <= 0.02 * p.gross  # ein Ritzel ohne eigenen Namen, das auf einem Rad sitzt, nur daneben
                if nah < 0.02 * p.gross or lose:
                    self.achse |= {k: self.achse[i] for k, a in self.achse.items() if a == self.achse[j]}
        self.gruppen = {a: [i for i in raeder if self.achse[i] == a] for a in dict.fromkeys(self.achse.values())}
        self.huellen = [h for h in map(self._huelle, p.dinge) if h]
        self.nabe = self.flach(p.uhr[0]) if p.uhr and abs(_mal(self.u, p.uhr[1])) > 0.99 else next((h[1] for h in self.huellen if h[0] == "rund"), None) if any(MITTE.search(p.text(i).lower()) for i in raeder) else None  # solange Claude noch zeichnet, fehlen die Zeiger oft: Dann ist es die Mitte des Gehäuses
        uhr = {a for a, l in self.gruppen.items() if self.nabe and any(self.dort(i, 0.02 * p.gross) or MITTE.search(p.text(i).lower()) and self.dort(i, 0.6 * self.teile[i]["r"]) for i in l)}  # das Minutenrad sitzt auf der Achse der Zeiger
        rotor = [p.achse(i) for i in p.dinge if self.teile[i]["art"] == "schaufeln" or "um" in self.teile[i] and self.teile[i].get("mal", 1) > 1 and not p.uhr]
        self.fest = uhr | {a for a, l in self.gruppen.items() if any(p.gleiche_achse(p.achse(i), r) for i in l for r in rotor)}  # auf der Achse der Rotorblätter bleibt es auch
        self.mitte = {a: self.nabe if a in uhr else self.ort[max(l, key=lambda i: self.teile[i]["r"])] for a, l in self.gruppen.items()}
        paare = []
        for n, i in enumerate(raeder):
            for j in raeder[n + 1:]:
                if self.achse[i] != self.achse[j] and (hoch := self.gemeinsam(i, j)) > 0.01 * p.gross:
                    paare.append((abs(math.dist(self.ort[i], self.ort[j]) / self.soll(i, j) - 1) + 0.5 - 0.5 * hoch / min(self.hoch[k][1] - self.hoch[k][0] for k in (i, j)), i, j))
        self.paare = [(i, j) for _, i, j in sorted(paare)]
        self.greift: dict[tuple, float] = {}  # was ineinandergreifen soll, und wie weit es auseinanderliegt (1: genau richtig)
        self.kante: dict[frozenset, tuple] = {}  # je zwei Achsen ein Paar, das greift; ein zweites geht nur mit demselben Achsabstand
        zuege, dreht = {i: a if a not in self.fest else i for i, a in self.achse.items()}, dict.fromkeys(raeder, 1.0)  # Räder auf einer Welle drehen sich gleich, nur auf der Achse der Zeiger jedes für sich
        for i, j in self.paare:  # was am ehesten greift, zuerst; ein Kreis aus drei Rädern klemmte: Dort greift das letzte Paar nicht
            q, g, achsen = math.dist(self.ort[i], self.ort[j]) / self.soll(i, j), self.teile[i]["anzahl"] / self.teile[j]["anzahl"], frozenset((self.achse[i], self.achse[j]))
            klein, gross = sorted(self.teile[k]["r"] for k in (i, j))
            if (schon := self.kante.get(achsen)) and abs(self.soll(i, j) / self.soll(*schon) - 1) > 0.1 or q < (0.3 if klein < 0.5 * gross else 0.45) or not p.eingriff(i, j, 0.7):
                continue
            if zuege[i] == zuege[j]:
                if abs(-dreht[i] * g / dreht[j] - 1) > 0.02:
                    continue
            else:
                f, weg = -dreht[i] * g / dreht[j], zuege[j]
                for k in raeder:
                    if zuege[k] == weg:
                        zuege[k], dreht[k] = zuege[i], dreht[k] * f
            self.greift[i, j] = q
            self.kante.setdefault(achsen, (i, j))
        self.reifen = [i for i in p.dinge if p.ist(UNRUH, i) and self.teile[i]["art"] in ("ring", "zylinder", "drehkoerper") and abs(_mal(p.achse(i)[1], self.u)) > 0.99]

    def flach(self, q) -> tuple[float, float]:
        return _mal(q, self.x), _mal(q, self.y)

    def dort(self, i: int, weit: float) -> bool:
        return math.dist(self.ort[i], self.nabe) <= weit

    def spanne(self, i: int) -> list[float]:
        """Von wo bis wo es längs der Achsen reicht."""
        t = self.teile[i]
        if t["art"] in ("zahnrad", "zylinder", "schaufeln", "drehkoerper") and "mal" not in t and abs(_mal(_eins(_plus(t["punkte"][1], t["punkte"][0], -1)), self.u)) > 0.99:
            return sorted(_mal(q, self.u) for q in t["punkte"])
        l, h = self.p.dinge[i].kasten
        return [f(_mal([(l, h)[a][0], (l, h)[b][1], (l, h)[c][2]], self.u) for a in (0, 1) for b in (0, 1) for c in (0, 1)) for f in (min, max)]

    def gemeinsam(self, i: int, j: int) -> float:
        """So weit liegen sie in derselben Ebene; negativ: so viel Luft ist dazwischen."""
        return min(self.hoch[i][1], self.hoch[j][1]) - max(self.hoch[i][0], self.hoch[j][0])

    def soll(self, i: int, j: int) -> float:
        return self.teile[i]["r"] + self.teile[j]["r"]

    def luft(self, i: int, j: int) -> float:
        """So weit bleiben zwei Räder auseinander, die nicht ineinandergreifen: mehr, als eingriff noch gelten lässt."""
        return max(2.3 * max(_modul(self.teile[i]), _modul(self.teile[j])), 0.075 * self.soll(i, j))

    def _huelle(self, i: int):
        """Ein Gehäuse um die Räder herum: ("rund", Mitte, innerer Radius, Nummer) oder ("eckig", (links, unten), (rechts, oben), Nummer)."""
        t, p = self.teile[i], self.p
        dabei = [k for k in self.raeder if self.gemeinsam(i, k) > 0]
        if i in self.raeder or not dabei or "mal" in t or p.ist(UNRUH, i) or not (p.ist(STEHT, i) or t["art"] == "ring" or t.get("innen")):
            return None
        groesstes = max(self.teile[k]["r"] for k in dabei)
        if t["art"] in ("ring", "zylinder", "drehkoerper") and abs(_mal(p.achse(i)[1], self.u)) > 0.99:
            innen = t["r"] - t.get("r2", 0.15 * t["r"]) if t["art"] == "ring" else t.get("innen") or (0.97 * t["r"] if t.get("glas") else 0) if t["art"] == "zylinder" else min(r for _, r in t["profil"]) - t["dicke"] if t.get("dicke") else 0
            m = self.flach(p.achse(i)[0])
            if innen > 1.2 * groesstes and sum(math.dist(m, self.ort[k]) < innen for k in dabei) > 0.6 * len(dabei):
                return "rund", m, innen, i
        if t["art"] == "quader" and p.ist(STEHT, i) and all(max(map(abs, a)) > 0.99 for a in (self.u, self.x, self.y)):
            a, b = (self.flach(q) for q in p.dinge[i].kasten)
            l, h = tuple(map(min, a, b)), tuple(map(max, a, b))
            if min(h[0] - l[0], h[1] - l[1]) > 2.4 * groesstes and all(l[k] < self.ort[n][k] < h[k] for n in dabei for k in (0, 1)):
                return "eckig", l, h, i
        return None

    def ebenen(self) -> dict[int, float]:
        """Greifen zwei Achsen schon mit einem Paar ineinander, müssen ihre übrigen Räder aneinander vorbei: So viel rückt eines längs der Achse weg."""
        aus: dict[int, float] = {}
        for i, j in self.paare:
            kante = self.kante.get(frozenset((self.achse[i], self.achse[j])))
            if not kante or (i, j) in self.greift or self.soll(*kante) >= self.soll(i, j) + self.luft(i, j):
                continue
            frei = [k for k in (i, j) if k not in aus and not any(k in q for q in self.greift)] or [k for k in (i, j) if k not in aus and k not in kante]
            if frei:
                k, sonst = frei[0], j if frei[0] == i else i
                oben = sum(self.hoch[k]) >= sum(self.hoch[sonst])
                aus[k] = (self.hoch[sonst][1] - self.hoch[k][0] if oben else self.hoch[sonst][0] - self.hoch[k][1]) + (0.006 if oben else -0.006) * self.p.gross
        return aus

    def zuviel(self, h, ort, r: float) -> list[float]:
        """Der Weg, auf dem ein Kreis wieder ganz im Gehäuse ist."""
        if h[0] == "rund":
            weg = [m - o for m, o in zip(h[1], ort)]
            d = math.hypot(*weg)
            return [w * (d + r - h[2]) / d for w in weg] if d + r > h[2] and d > 1e-9 else [0.0, 0.0]
        return [max(l + r - o, 0.0) or min(g - r - o, 0.0) for l, g, o in zip(h[1], h[2], ort)]

    def stoesst(self) -> list[tuple[int, int]]:
        """Was sich hier sichtbar durchdringt: zwei Räder tiefer als ihre Zähne, oder ein Rad und das Gehäuse."""
        aus = [(i, j) for i, j in self.paare if math.dist(self.ort[i], self.ort[j]) < self.soll(i, j) - max(1.5 * max(_modul(self.teile[i]), _modul(self.teile[j])), 0.04 * self.soll(i, j))]
        return [q for q in aus if min(math.dist(self.ort[q[0]], self.ort[q[1]]), 1e9) > 0.02 * self.p.gross] + [(i, h[3]) for i in self.raeder for h in self.huellen if self.gemeinsam(i, h[3]) > 0.01 * self.p.gross and math.hypot(*self.zuviel(h, self.ort[i], self.teile[i]["r"] + 1.1 * _modul(self.teile[i]))) > 0.004 * self.p.gross]

    def loese(self, s: float) -> dict | None:
        """Die Achsen rücken, bis alles stimmt: Was greift, berührt sich am Teilkreis, der Rest hat Luft. s: so viel kleiner sind alle Räder. None: So geht es nicht."""
        nabe = next((h[1] for h in self.huellen if h[0] == "rund"), None) or [sum(o[k] for o in self.ort.values()) / len(self.ort) for k in (0, 1)]
        ort = {a: [n + (v - n) * s for v, n in zip(m, nabe)] if a not in self.fest else list(m) for a, m in self.mitte.items()}
        ort |= {a: [o + 0.002 * (n + 1) * self.p.gross / len(ort) for o in m] for n, (a, m) in enumerate(ort.items()) if a not in self.fest}  # genau übereinander kämen sie nie aneinander vorbei
        ort |= {("reif", i): list(self.flach(self.p.achse(i)[0])) for i in self.reifen}
        r = {i: self.teile[i]["r"] * s for i in self.raeder}
        aussen = {i: r[i] + 1.1 * _modul(self.teile[i]) * s for i in self.raeder} | {("reif", i): self.p.dick(i, self.p.achse(i)) for i in self.reifen}
        wo = self.achse | {("reif", i): ("reif", i) for i in self.reifen}
        schwer = {a: 0.0 if a in self.fest else 1 / sum(aussen[i] ** 2 for i in l) for a, l in (self.gruppen | {("reif", i): [("reif", i)] for i in self.reifen}).items()}
        bedingungen = [(i, j, r[i] + r[j] + (0 if (i, j) in self.greift else self.luft(i, j) * s), (i, j) in self.greift) for i, j in self.paare if (i, j) in self.greift or frozenset((self.achse[i], self.achse[j])) not in self.kante]
        bedingungen += [(i, ("reif", j), aussen[i] + aussen["reif", j] + 0.01 * self.p.gross, False) for i in self.raeder for j in self.reifen if self.gemeinsam(i, j) > 0]
        rand = lambda h: 0.015 * (h[2] if h[0] == "rund" else min(g - l for l, g in zip(h[1], h[2])))  # noqa: E731
        waende = [(k, h, aussen[k] + rand(h)) for k in aussen for h in self.huellen if self.gemeinsam(k[1] if isinstance(k, tuple) else k, h[3]) > 0]
        vorher = math.inf
        for runde in range(400):
            self.rest -= len(bedingungen) + len(waende)
            if self.rest < 0:  # sechzig Räder auf einem Haufen: Lieber bleibt es, wie es ist, als dass die Tafel wartet
                return None
            schlimm = 0.0
            for i, j, soll, genau in bedingungen:
                a, b = wo[i], wo[j]
                weg = [q - o for o, q in zip(ort[a], ort[b])]
                d, g = math.hypot(*weg), schwer[a] + schwer[b]
                if g == 0 or not genau and d >= soll:
                    continue
                weg, d = (weg, d) if d > 1e-9 else ([1.0, 0.0], 1.0)
                f = (d - soll) / d / g
                schlimm = max(schlimm, abs(d - soll))
                for k in (0, 1):
                    ort[a][k] += weg[k] * f * schwer[a]
                    ort[b][k] -= weg[k] * f * schwer[b]
            for k, h, aus in waende:
                a, weg = wo[k], self.zuviel(h, ort[wo[k]], aus)
                schlimm = max(schlimm, math.hypot(*weg))
                if schwer[a]:
                    ort[a] = [o + w for o, w in zip(ort[a], weg)]
            if schlimm < 0.0005 * self.p.gross:
                return ort
            if runde % 40 == 39:
                if schlimm > 0.8 * vorher:  # es wird nicht mehr besser
                    return None
                vorher = schlimm
        return None


MITTE = re.compile(r"minutenrad|stundenrad|zentral?rad|viertelrohr|(?:cent(?:er|re)|minute|hour)\s?wheel|cannon\s?pinion")


def _werke(p: _Plan) -> list[_Werk]:
    """Die Räderwerke eines Modells, je Richtung der Achsen eines. Was um ein Hohlrad oder mehrmals im Kreis steht, ist ein Planetengetriebe und hat seine eigene Ordnung."""
    alle = [i for i in p.dinge if p.teile[i]["art"] == "zahnrad"]
    hohl = [i for i in alle if _hohl(p.teile[i]) or "mal" in p.teile[i]]
    frei, aus = [i for i in alle if i not in hohl and not any(p.eingriff(i, k, 0.4) or p.gleiche_achse(p.achse(i), p.achse(k)) for k in hohl)], []
    while frei:
        gleich = [i for i in frei if abs(_mal(p.achse(i)[1], p.achse(frei[0])[1])) > 0.99]
        frei = [i for i in frei if i not in gleich]
        aus.append(_Werk(p, gleich))
    return aus


def _raeume(teile: list[dict], genau: bool = False) -> None:
    """Zahnräder, die tief ineinander oder im Gehäuse stecken: Sie rücken auseinander, bis sie mit den Zähnen greifen, mitsamt ihren Wellen. Reicht der
    Platz im Gehäuse nicht, wird das ganze Werk etwas kleiner. Was nur wenig danebenliegt, macht einrasten. Findet es keine Lösung, bleibt alles, wie es war."""
    for _ in range(3):
        p = _Plan(teile, {})
        werke = _werke(p)
        ebenen = [(i, weg, w.u) for w in werke for i, weg in w.ebenen().items() if abs(weg) < 0.12 * p.gross]
        for i, weg, u in ebenen:
            teile[i]["punkte"] = [_plus(q, u, weg) for q in teile[i]["punkte"]]
        if not ebenen:
            break
    for werk in werke:
        schief = any(math.dist(werk.ort[i], werk.mitte[werk.achse[i]]) > 0.02 * p.gross for i in werk.raeder)
        klemmt = [(i, j) for i, j in werk.paare if (i, j) in werk.greift and werk.greift[i, j] < 0.88 or (i, j) not in werk.greift and math.dist(werk.ort[i], werk.ort[j]) < 0.88 * werk.soll(i, j)]
        if not schief and not klemmt and not any(genau or j not in werk.raeder for _, j in werk.stoesst()):
            continue
        s, ort = next(((s, o) for s in (1 - 0.04 * n for n in range(11)) if (o := werk.loese(s))), (1.0, None))
        if ort is None:
            continue
        nabe = {}  # Nummer: (Weg, wird es kleiner?)
        for a, l in werk.gruppen.items():
            r = max(teile[i]["r"] for i in l)
            for i in l:
                nabe[i] = ([n - o for n, o in zip(ort[a], werk.ort[i])], True)
            for i in p.dinge:  # Wellen, Trommeln und was daran sitzt, gehen mit
                t = teile[i]
                if i in nabe or i in werk.raeder or i in p.zeiger or werk.nabe and math.dist(werk.nabe, werk.flach(p.dinge[i].mitte)) < 0.02 * p.gross or i in werk.reifen or any(h[3] == i for h in werk.huellen) or "mal" in t or t["art"] in ("linie", "pfeil", "rohr"):
                    continue
                hier = min(l, key=lambda k: math.dist(werk.ort[k], werk.flach(p.dinge[i].mitte)))  # noqa: B023
                neben = math.dist(werk.ort[hier], werk.flach(p.dinge[i].mitte))
                achsig = t["art"] in ("zylinder", "drehkoerper", "ring", "feder", "kugel") and neben < max(0.02 * p.gross, 0.06 * r) and p.dick(i, p.achse(hier)) < 1.3 * r
                if achsig or not p.text(i) and neben < 0.8 * r and p.dick(i, p.achse(hier)) < 1.1 * r and p.nah(i, hier):
                    nabe[i] = (nabe[hier][0], achsig and t.get("r", 0) > 0.4 * r)
        for i in werk.reifen:
            weg = [n - o for n, o in zip(ort["reif", i], werk.flach(p.achse(i)[0]))]
            nabe |= {k: (weg, False) for k in p.dinge if k == i or k not in nabe and k not in werk.raeder and k not in p.zeiger and "mal" not in teile[k] and not any(h[3] == k for h in werk.huellen)
                     and math.dist(werk.flach(p.dinge[k].mitte), werk.flach(p.dinge[i].mitte)) < 0.3 * teile[i]["r"] and p.dick(k, p.achse(i)) < 1.2 * p.dick(i, p.achse(i))}
        for i, (weg, kleiner) in nabe.items():
            schub = _plus([v * weg[0] for v in werk.x], werk.y, weg[1])
            teile[i] |= {k: [_plus(q, schub) for q in teile[i][k]] for k in ("punkte", "um") if teile[i].get(k)}
            if kleiner and s < 1:
                teile[i] |= {k: teile[i][k] * s for k in ("r", "r2", "innen") if k in teile[i]} | ({"profil": [[a, r * s] for a, r in teile[i]["profil"]]} if "profil" in teile[i] else {})


def _staffle(teile: list[dict]) -> None:
    """Die Zeiger einer Uhr fahren weder durcheinander noch durch die Stundenstriche: der Stundenzeiger zuunterst, der Sekundenzeiger zuoberst, und die Achse reicht bis zu ihm."""
    p = _Plan(teile, {})
    if not p.zeiger:
        return
    achse, vor = p.uhr, [p.vorn * v for v in p.uhr[1]]
    spanne = lambda i: sorted(_mal(e, vor) for e in p.dinge[i].kasten)  # noqa: E731
    boden, luft, vorher = -math.inf, 0.004 * p.gross, max(spanne(i)[1] for i in p.zeiger)
    for i in sorted(p.zeiger, key=lambda i: (p.zeiger[i], spanne(i)[0])):
        (l, h), weit, hoch = spanne(i), p.dick(i, achse), 0.0
        for _ in range(5):
            neu = max(boden - l, hoch)
            for j in p.dinge:
                a, b = spanne(j)
                if j in p.zeiger or teile[j].get("glas") or teile[j]["art"] in ("linie", "pfeil") or a >= h + neu - luft / 2 or b <= l + neu + luft / 2:
                    continue
                q = _plus(achse[0], achse[1], _mal(_plus([v * (max(a, l + neu) + min(b, h + neu)) / 2 for v in vor], achse[0], -1), achse[1]))
                d = p.dinge[j].naechster(q)[0]
                if d < 0.98 * weit and not (d <= 0 and p.dick(j, achse) < 0.35 * weit):  # die Achse und die Nabe, auf denen er sitzt, sind ihm nicht im Weg
                    neu = max(neu, b + luft - l)
            if neu <= hoch:
                break
            hoch = neu
        if hoch > 0.15 * p.gross:  # das ist kein kleiner Fehler mehr
            hoch = 0.0
        if hoch > 0:
            teile[i] |= {k: [_plus(q, vor, hoch) for q in teile[i][k]] for k in ("punkte", "um") if teile[i].get(k)}
            p.bau.miss(i)
        boden = max(boden, h + hoch + luft)
    oben = max(spanne(i)[1] for i in p.zeiger)
    welle = min((i for i in p.dinge if teile[i]["art"] == "zylinder" and "mal" not in teile[i] and p.gleiche_achse(achse, p.achse(i)) and spanne(i)[0] < vorher), key=lambda i: teile[i]["r"], default=None)
    if oben > vorher and welle is not None and vorher - 0.1 * p.gross < spanne(welle)[1] < oben:
        t, k = teile[welle], max((0, 1), key=lambda k: _mal(teile[welle]["punkte"][k], vor))
        t["punkte"][k] = _plus(t["punkte"][k], vor, oben + luft - spanne(welle)[1])


def stoesse(teile: list[dict]) -> str:
    """Für Claude, kurz: was sich noch durchdringt, nachdem das Programm zurechtgerückt hat, was es konnte. Leer: nichts."""
    if not any(t["art"] == "zahnrad" for t in teile):
        return ""
    try:
        p = _Plan(teile, {})
        name = lambda i: p.text(i) or f"z{i + 1}"  # noqa: E731
        paare = list(dict.fromkeys(f"{name(i)} und {name(j)}" for w in _werke(p) for i, j in w.stoesst()))
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):
        return ""
    return f" Es stecken noch ineinander: {', '.join(paare[:4])}. Beim nächsten Ändern auseinanderrücken oder in eine andere Ebene setzen." if paare else ""


def einrasten(teile: list[dict]) -> None:
    """Zahnräder, die ineinandergreifen, berühren sich genau am Teilkreis, und Zahn trifft auf Lücke. Ein Rad, dessen winkel Claude nannte, dreht es
    nicht. Drei Räder im Kreis, von denen jedes in jedes greift, klemmten: Das letzte rückt um das vorletzte herum, bis es das andere nicht mehr berührt."""
    zahn = [i for i, t in enumerate(teile) if t["art"] == "zahnrad"]
    if len(zahn) < 2:
        return
    p = _Plan([teile[i] for i in zahn], {})
    parallel = lambda i, j: abs(_mal(p.achse(i)[1], p.achse(j)[1])) > 0.99  # noqa: E731
    fertig: set[int] = set()
    for start in range(len(zahn)):  # jedes Räderwerk für sich: In einer Uhr hängen sie nur über ihre Wellen zusammen
        if start not in fertig:
            fertig |= _raste_ein(teile, zahn, p, start, parallel)


def _raste_ein(teile: list[dict], zahn: list[int], p: _Plan, start: int, parallel) -> set[int]:
    fest, dreht = {start: None}, {start: 1.0}
    for _ in zahn:
        for i in sorted(fest):
            for j in range(len(zahn)):
                if j in fest or not (e := p.eingriff(i, j, 0.12)):
                    continue
                a, b = p.teile[i], p.teile[j]
                if parallel(i, j):
                    d = p.abstand(p.achse(j)[0], p.achse(i))
                    if len(fest) == 1 and not _hohl(a) and not _hohl(b):
                        f = d / (a["r"] + b["r"])
                        a["r"], b["r"] = a["r"] * f, b["r"] * f
                    elif 0.88 < (r := a["r"] + d if _hohl(b) else a["r"] - d if _hohl(a) else d - a["r"]) / b["r"] < 1.12:
                        b |= {"r": r} | ({"r2": b["r2"] + r - b["r"]} if _hohl(b) else {})
                    passt = round(a["anzahl"] * b["r"] / a["r"])
                    if abs(b["anzahl"] / passt - 1) > 0.12 and 6 <= passt <= 80 and not re.search(rf"\b{b['anzahl']}\b", b.get("text", "")):  # grobe Zähne in feinen: So greift nichts
                        b["anzahl"] = passt
                        e = p.eingriff(i, j, 0.12) or e
                fest[j], dreht[j] = i, dreht[i] * e[0]
                for k in fest:
                    if k not in (i, j) and parallel(j, k) and not _hohl(b) and not _hohl(p.teile[k]) and (g := p.eingriff(k, j)) and abs(dreht[k] * g[0] / dreht[j] - 1) > 0.02:
                        _ruecke(teile, zahn[j], zahn[i], zahn[k], p.achse(j)[1])
                        p.achsen.pop(j, None)
                        p.bau.miss(j)
                e = p.eingriff(i, j) or e
                if "winkel" in b or abs(a["r"] / a["anzahl"] * b["anzahl"] / b["r"] - 1) > 0.15 or not parallel(i, j):
                    continue
                hin = e[1]
                dort = hin if _hohl(a) or _hohl(b) else [-v for v in hin]  # im Hohlrad liegt der Eingriff für beide auf derselben Seite

                def lage(t, richtung):  # (Winkel dieser Richtung, die Richtung quer dazu), gemessen wie in modell.js
                    u = _eins(_plus(t["punkte"][1], t["punkte"][0], -1))
                    x, y = _quer(u)
                    return math.atan2(_mal(richtung, y), _mal(richtung, x)), _kreuz(u, richtung)
                (wa, ta), (wb, tb) = lage(a, hin), lage(b, dort)
                stelle = (wa - math.radians(a.get("winkel", 0.0))) / (2 * math.pi) * a["anzahl"]
                ziel = stelle + 0.5 if _mal(ta, tb) > 0 else 0.5 - stelle
                b["winkel"] = round(math.degrees(wb - (ziel % 1) * 2 * math.pi / b["anzahl"]) % (360 / b["anzahl"]), 4)
    return set(fest)


def _wellen(teile: list[dict]) -> None:
    """Ragt die Welle eines Rads in die Zähne eines anderen, endet sie davor. Ihr eigenes Rad behält sie."""
    zahn = [t for t in teile if t["art"] == "zahnrad" and "mal" not in t]
    for t in teile if len(zahn) > 1 else ():
        if t["art"] != "zylinder" or "mal" in t or t["r"] > 0.7 * max(z["r"] for z in zahn):  # ein Gehäuse um die Räder ist keine Welle
            continue
        p, u = t["punkte"][0], _eins(_plus(t["punkte"][1], t["punkte"][0], -1))
        ort = lambda q: _mal(_plus(q, p, -1), u)  # noqa: E731, B023
        neben = lambda z: math.hypot(*_plus(_plus(z["punkte"][0], p, -1), u, -ort(z["punkte"][0])))  # noqa: E731, B023
        gleich = [z for z in zahn if abs(_mal(_eins(_plus(z["punkte"][1], z["punkte"][0], -1)), u)) > 0.99]
        eigene = [sorted(map(ort, z["punkte"])) for z in gleich if neben(z) < 0.05 * z["r"]]
        x, y = 0.0, ort(t["punkte"][1])
        eigene = [(l, h) for l, h in eigene if l < y and h > x]
        if not eigene:
            continue
        l, h = min(e[0] for e in eigene), max(e[1] for e in eigene)
        for z in gleich:
            m, n = sorted(map(ort, z["punkte"]))
            if z.get("r2", 0) > z["r"] or not 0.05 * z["r"] < neben(z) < z["r"] * (1 + 2 / z["anzahl"]) + t["r"] or m >= y or n <= x:
                continue
            if n <= l:
                x = max(x, (n + l) / 2)
            elif m >= h:
                y = min(y, (m + h) / 2)
        if x > 0 or y < ort(t["punkte"][1]):
            t["punkte"] = [_plus(p, u, x), _plus(p, u, y)]


def _ruecke(teile: list[dict], j: int, um: int, weg: int, u: list) -> None:
    """Rad j wandert um das Rad um herum, bis es weg nicht mehr berührt. Seine Welle geht mit."""
    q, m, k = (teile[i]["punkte"][0] for i in (j, um, weg))
    luft = teile[j]["r"] + teile[weg]["r"] + 5 * teile[j]["r"] / teile[j]["anzahl"]
    dreh = lambda p, w: _plus(m, _plus(_plus([math.cos(w) * v for v in _plus(p, m, -1)], _kreuz(u, _plus(p, m, -1)), math.sin(w)), u, _mal(u, _plus(p, m, -1)) * (1 - math.cos(w))))  # noqa: E731
    flach = lambda v: math.hypot(*_plus(v, u, -_mal(v, u)))  # noqa: E731
    seite = 1 if flach(_plus(dreh(q, 0.05), k, -1)) > flach(_plus(q, k, -1)) else -1
    w = next((seite * n * 0.02 for n in range(1, 80) if flach(_plus(dreh(q, seite * n * 0.02), k, -1)) >= luft), None)
    if w is None:
        return
    schub = _plus(dreh(q, w), q, -1)
    for t in teile:
        if t is teile[j] or t["art"] in ("zylinder", "drehkoerper", "ring") and flach(_plus(t["punkte"][0], q, -1)) < 0.05 * teile[j]["r"] and "um" not in t:
            t["punkte"] = [_plus(p, schub) for p in t["punkte"]]


def _kroepfe(teile: list[dict]) -> None:
    """Claude zeichnet meist Kolben, eine Linie als Pleuel und eine gerade Kurbelwelle. So kann sie nichts bewegen: Sie bekommt hier ihre Kröpfung (zwei
    Wangen, ein Zapfen dazwischen), der Hub passt in den Zylinder, und die Linie wird ein Pleuel, der vom Zapfen bis in den Kolben reicht."""
    p = _Plan(teile, {})
    kolben = [i for i in p.dinge if p.ist(KOLBEN, i) and not p.ist(STEHT, i) and teile[i]["art"] in ("zylinder", "quader", "drehkoerper") and "mal" not in teile[i]]
    staebe = [i for i in p.dinge if p.ist(PLEUEL, i) and teile[i]["art"] in ("linie", "zylinder", "rohr", "quader") and "mal" not in teile[i]]
    wellen = [i for i in p.dinge if (p.ist(KURBELWELLE, i) or p.ist(WELLE, i)) and teile[i]["art"] == "zylinder" and "mal" not in teile[i]]
    if not kolben or not staebe or not wellen or any(p.ist(KURBEL, i) for i in p.dinge):
        return
    welle = min(wellen, key=lambda i: (not p.ist(KURBELWELLE, i), i))
    w, achse = teile[welle], p.achse(welle)
    u, r_welle, luecken, zapfen, reicht = achse[1], w["r"], [], [], []
    for k in kolben:
        d, m = p.richtung(k), p.dinge[k].mitte
        stab = min((s for s in staebe), key=lambda s: p.dinge[s].naechster(m)[0], default=None)
        quer = _plus(m, achse[0], -1)
        if stab is None or abs(_mal(d, u)) > 0.2:
            continue
        staebe.remove(stab)
        d = d if _mal(quer, d) > 0 else [-v for v in d]
        seite, s = _kreuz(u, d), teile[stab]
        if abs(_mal(quer, seite)) > 0.25 * p.dick(k, (m, d)):  # die Welle liegt nicht unter dem Kolben
            continue
        hoch = lambda q: _mal(_plus(q, achse[0], -1), d)  # noqa: E731, B023  ab der Achse der Welle
        spanne = lambda i: sorted(hoch(e) for e in teile[i]["punkte"]) if teile[i]["art"] == "zylinder" else sorted(hoch(e) for e in p.dinge[i].kasten)  # noqa: E731, B023
        (l, h), r = spanne(k), p.dick(k, (m, d)) if teile[k]["art"] == "quader" else max(teile[k]["r"], *(x for _, x in teile[k].get("profil", ())), 0.0)
        lang, c = h - l, (l + h) / 2
        huelle = [spanne(i) for i in p.dinge if i != k and teile[i]["art"] in ("zylinder", "drehkoerper") and p.gleiche_achse((m, d if max(d, key=abs) > 0 else [-v for v in d]), p.achse(i)) and p.dick(i, (m, d)) > r]
        huelle = [(x, y) for x, y in huelle if x < c < y]
        unten, oben = max((x for x, _ in huelle), default=-math.inf), min((y for _, y in huelle), default=math.inf)
        dick = s["r"] if s["art"] in ("zylinder", "rohr") else s["dicke"] / 2 if s.get("dicke") else 0.18 * r
        dick = min(max(dick, 0.1 * r), 0.3 * r)
        for n in range(40):  # so viel Hub, wie Platz ist; meist etwa so viel wie der Kolben breit ist
            arm = 0.9 * r * 0.95 ** n
            wange, luft = arm + 1.5 * dick, 0.3 * dick
            hoechstens, tiefstens = oben - 0.04 * lang - lang / 2, max(unten + 0.3 * lang, wange + luft + lang / 2)
            ot = max(min(c + arm, hoechstens), min(tiefstens + 2 * arm, hoechstens))  # wo die Mitte des Kolbens zuoberst ist
            if ot - 2 * arm >= tiefstens - 1e-9 and ot - arm > 2.4 * arm:
                break
        else:
            continue
        stange = ot - arm
        neu = min(max(c, ot - 1.96 * arm), ot - 0.04 * arm)  # er bleibt, wo Claude ihn zeichnete, wenn er dort hinkommt
        teile[k]["punkte"] = [_plus(q, d, neu - c) for q in teile[k]["punkte"]]
        winkel = math.acos(min(max((arm ** 2 + neu ** 2 - stange ** 2) / (2 * arm * neu), -1.0), 1.0))
        rechts = 1 if sum(_mal(_plus(q, achse[0], -1), seite) for q in s["punkte"]) >= 0 else -1
        mitte = _plus(_plus(m, d, -hoch(m)), u, 0.0)  # auf der Achse der Welle, unter dem Kolben
        mitte = _plus(achse[0], u, _mal(_plus(mitte, achse[0], -1), u))
        a = _plus(_plus(mitte, d, arm * math.cos(winkel)), seite, rechts * arm * math.sin(winkel))
        for x in ("lauf", "tempo", "dicke", "r2", "innen", "von", "nach", "an", "seite"):
            s.pop(x, None)
        s |= {"art": "zylinder", "punkte": [a, _plus(mitte, d, neu)], "r": dick}
        halb, scheibe = dick + luft, max(1.1 * dick, 0.12 * r)
        ort = _mal(_plus(mitte, achse[0], -1), u)
        luecken.append((ort - halb, ort + halb, (scheibe, wange), (scheibe, wange)))
        zapfen.append({"punkte": [_plus(a, u, -halb - scheibe / 2), _plus(a, u, halb + scheibe / 2)], "r": 1.2 * dick})
        reicht += [ort - halb - 3 * scheibe, ort + halb + 3 * scheibe]
        r_welle = min(r_welle, 0.5 * arm)
    if not zapfen:
        return
    x, y = sorted(_mal(_plus(q, achse[0], -1), u) for q in w["punkte"])
    for t in teile:  # ein Schwungrad als blosser Ring schwebte um die Welle
        if t["art"] == "ring" and p.gleiche_achse(achse, p.achse(teile.index(t))) and t["r"] - t.get("r2", 0.15 * t["r"]) > r_welle and "mal" not in t:
            halb = t.pop("r2", 0.15 * t["r"])
            t |= {"art": "zylinder", "punkte": [_plus(t["punkte"][0], u, -halb), _plus(t["punkte"][0], u, halb)], "r": t["r"] + halb}
    w["r"] = r_welle
    _unterbrich(w, achse, min(x, *reicht), max(y, *reicht), sorted(luecken), _mal(_plus(w["punkte"][0], achse[0], -1), u))
    w["zapfen"] = zapfen


def _kurbeltrieb(teile: list[dict]) -> None:
    """Der Pleuel fährt einmal je Runde durch die Achse der Kurbelwelle: Dort darf nichts sein. Die Welle endet an ihrer Wange oder ist zwischen zwei
    Wangen unterbrochen, und Kolben und Zylinder bleiben von den Wangen weg."""
    p = _Plan(teile, {})
    p.baue()
    luecken: dict[int, list] = {}  # je Welle, wo sie unterbrochen ist: (von, bis, Scheibe links, Scheibe rechts)
    for kolben, stab, dreher, achse, a, b, d, arm in p.kurbeln:
        t, u, zug, zylindrisch = teile[stab], achse[1], p.zug(dreher), ("zylinder", "drehkoerper")
        dick = t["r"] if t["art"] not in ("quader", "platte") else sum(abs(v) * m for v, m in zip(u, p.dinge[stab].mass)) / 2
        ort = lambda q: _mal(_plus(q, achse[0], -1), u)  # noqa: E731, B023  wie weit auf der Achse
        breit = lambda i: tuple(sorted(ort(q) for q in teile[i]["punkte"])) if teile[i]["art"] in zylindrisch else tuple(sorted(ort(q) for q in p.dinge[i].kasten))  # noqa: E731, B023
        luft = max(0.25 * dick, 0.004 * p.gross)
        von, bis = min(ort(a), ort(b)) - dick - luft, max(ort(a), ort(b)) + dick + luft
        dreht_mit = [i for i, q in enumerate(p.plan) if q and "um" in q and p.zug(i) == zug and i != stab and p.gleiche_achse(achse, q["um"]) and "mal" not in teile[i]]
        zapfen = min((i for i in dreht_mit if teile[i]["art"] == "zylinder" and p.dinge[i].naechster(a)[0] <= 2 * p.genau and p.abstand(teile[i]["punkte"][0], achse) > 0.5 * arm), key=lambda i: p.dick(i, achse), default=None)  # noqa: B023
        rund = [i for i in dreht_mit if i != zapfen and teile[i]["art"] in zylindrisch and p.gleiche_achse(achse, p.achse(i))]
        wangen = [i for i in dreht_mit if i != zapfen and p.dick(i, achse) >= 0.7 * arm and (p.ist(KURBEL, i) or zapfen is not None and p.nah(i, zapfen, 3))]
        wellen = [i for i in rund if i not in wangen and breit(i)[0] < bis and breit(i)[1] > von and p.dick(i, achse) < 0.95 * arm]
        gross, seiten = max((p.dick(i, achse) for i in wangen), default=p.dick(dreher, achse) if teile[dreher].get("zapfen") else arm + (teile[zapfen]["r"] if zapfen is not None else dick)), {}
        for i in wangen:
            l, h = breit(i)
            if l < bis and h > von:  # sie steht im Weg
                if i in rund and von < (l + h) / 2 < bis:  # genau in der Mitte: Daraus werden zwei, der Pleuel dazwischen
                    s = max((h - l) / 2, dick)
                    _unterbrich(teile[i], achse, von - s, bis + s, [(von, bis, None, None)], ort(teile[i]["punkte"][0]))
                    seiten |= {-1: von - s / 2, 1: bis + s / 2}
                    continue
                schub = von - h if l + h < von + bis else bis - l
                teile[i]["punkte"] = [_plus(q, u, schub) for q in teile[i]["punkte"]]
                l, h = l + schub, h + schub
            seite = -1 if l + h < von + bis else 1
            seiten[seite] = max(seiten.get(seite, -math.inf), (l + h) / 2) if seite < 0 else min(seiten.get(seite, math.inf), (l + h) / 2)
        if zapfen is not None and seiten:  # der Zapfen reicht bis in jede Wange
            l, h = breit(zapfen)
            _laengs(teile[zapfen], u, min(l, seiten.get(-1, l)), max(h, seiten.get(1, h)), ort)
        for i in wellen:
            s = max(0.8 * dick, 0.3 * p.dick(i, achse))
            scheibe = None if seiten or zapfen is None else (s, gross)  # keine Wange da: Die Welle bekommt selbst zwei, sonst schwebte der Zapfen
            l, h = seiten.get(-1, None if seiten else von), seiten.get(1, None if seiten else bis)
            luecken.setdefault(i, []).append((-math.inf if l is None else l, math.inf if h is None else h, scheibe, achse, ort))
        _kolbenraum(teile, p, kolben, stab, achse, a, b, d, arm, dick, gross if wangen or teile[dreher].get("zapfen") else arm + dick, [i for i in wangen if i in rund])
    for i, l in luecken.items():
        achse, ort = l[0][3], l[0][4]
        x, y = sorted(ort(q) for q in teile[i]["punkte"])
        x, y = max([x, *(h for v, h, *_ in l if v == -math.inf)]), min([y, *(v for v, h, *_ in l if h == math.inf)])
        if y - x > 0.02 * p.gross:
            _unterbrich(teile[i], achse, x, y, sorted((v, h, s, s) for v, h, s, *_ in l if math.isfinite(v) and math.isfinite(h) and x < v < h < y), ort(teile[i]["punkte"][0]))


def _laengs(t: dict, u: list, von: float, bis: float, ort) -> None:
    """Ein Körper längs der Achse reicht neu von von bis bis, in derselben Richtung wie vorher."""
    a, b = t["punkte"][:2]
    x, y = (von, bis) if ort(a) < ort(b) else (bis, von)
    t["punkte"] = [_plus(a, u, x - ort(a)), _plus(b, u, y - ort(b))]


def _unterbrich(t: dict, achse, von: float, bis: float, luecken: list, a: float) -> None:
    """Ein Zylinder auf der Achse, der von von bis bis reicht und in den luecken fehlt; scheibe (Dicke, Radius) steht dort an seinen Enden."""
    if t["art"] != "zylinder" and luecken:
        return
    p, u = t["punkte"][0], achse[1]
    t["punkte"] = [_plus(p, u, von - a), _plus(p, u, bis - a)]
    if not luecken:
        return
    r, lang = t["r"], bis - von
    profil = [[0.0, r]]
    for l, h, links, rechts in luecken:
        for ort, scheibe, s in ((l, links, -1), (h, rechts, 1)):
            ecken = [[ort + s * scheibe[0], r], [ort + s * scheibe[0], scheibe[1]], [ort, scheibe[1]], [ort, 0.0]] if scheibe else [[ort, r], [ort, 0.0]]
            profil += [[(x - von) / lang, y] for x, y in (ecken if s < 0 else ecken[::-1])]
    t |= {"art": "drehkoerper", "profil": [*profil, [1.0, r]], "r": 0.0}
    for k in ("r2", "innen"):
        t.pop(k, None)


def _kolbenraum(teile: list[dict], p: _Plan, kolben: int, stab: int, achse, a, b, d, arm: float, dick: float, wange: float, wangen: list[int]) -> None:
    """Unten bleibt der Kolben über den Wangen und im Zylinder, und der Pleuel streift dessen Rand nicht."""
    k, u = teile[kolben], achse[1]
    if k["art"] != "zylinder":
        return
    d = d if _mal(_plus(b, achse[0], -1), d) > 0 else [-v for v in d]
    hoch = lambda q: _mal(_plus(q, achse[0], -1), d)  # noqa: E731
    quer = _kreuz(u, d)
    lang, lage = math.dist(a, b), []
    for n in range(48):  # (wie hoch der Kolben dann steht, wo der Zapfen ist)
        w = n * math.pi / 24
        z = (arm * math.sin(w), arm * math.cos(w))
        neben = _mal(_plus(b, achse[0], -1), quer) - z[0]
        lage.append((z[1] + math.sqrt(max(lang ** 2 - neben ** 2, 0.0)), z))
    tief, ganz_oben = min(h for h, _ in lage) - hoch(b), max(h for h, _ in lage) - hoch(b)
    unten, oben = sorted(hoch(q) for q in k["punkte"])
    luft = max(0.02 * p.gross, 0.25 * dick)
    fehlt = wange + luft - (unten + tief)
    if fehlt > 0:  # erst die Wangen etwas kleiner, dann der Kolben etwas kürzer
        for i in wangen:
            neu = max(teile[i]["r"] - fehlt, arm + 0.6 * dick) if teile[i]["art"] == "zylinder" else 0
            wange = min(wange, max(neu, 0)) if neu else wange
            teile[i] |= {"r": neu} if neu else {}
        fehlt = wange + luft - (unten + tief)
        if 0 < fehlt < 0.4 * (oben - unten):
            _laengs(k, d, unten + fehlt, oben, hoch)
            unten += fehlt
    for i, t in enumerate(teile):
        if t["art"] == "zylinder" and not t.get("innen") and p.ist(STEHT, i) and k["r"] < 0.98 * t["r"] and p.abstand(b, p.achse(i)) < 0.1 * t["r"] and (lambda x, y: x < unten < y)(*sorted(hoch(q) for q in t["punkte"])):
            t["innen"] = min(1.03 * k["r"], 0.98 * t["r"])  # ein voller Zylinder mit einem Kolben darin ist hohl gemeint
        if t["art"] != "zylinder" or i in (kolben, stab) or not t.get("innen") or abs(_mal(p.achse(i)[1], d)) < 0.99 or p.abstand(b, p.achse(i)) > 0.1 * t["r"] or t["r"] < k["r"]:
            continue
        if 0.85 * k["r"] < t["innen"] < 1.01 * k["r"]:
            k["r"] = 0.97 * t["innen"]
        x, y = sorted(hoch(q) for q in t["punkte"])
        x = max(min(x, unten + tief + 0.3 * (oben - unten)), min(x, wange + luft))  # so weit hinunter, dass er ihn unten noch führt
        eng = lambda x: any(abs(z[0]) * (h - x) / (h - z[1]) + dick * 1.1 > t["innen"] for h, z in lage if h > x > z[1])  # noqa: E731, B023
        while eng(x) and x < unten + tief + 0.7 * (oben - unten):
            x += 0.01 * p.gross
        _laengs(t, d, x, max(y, oben + ganz_oben + 0.01 * p.gross), hoch)


# -- Schaufeln und was um sie herum steht --
# Claude gibt Gehäuse oft als vollen Körper an, und in einer Grösse, in die seine Schaufeln nicht passen. Fest steht dann nur, was sich nie durchdringt: Was sich dreht, hat in dem, was steht, Platz
_TOPF = r"behälter|tank|becken|gefä(?:ss|ß)|becher|topf|schüssel|kessel|trog|container|vessel|bowl|jar|beaker|tub|pot"
GEFAESS = _endet(_TOPF)  # darin dreht sich etwas, nie davor
HUELLE = _endet(rf"gehäuse|mantel|hülle|verkleidung|haube|housing|casing|case|cover|shell|cowl|cowling|shroud|nacelle|{_TOPF}")
LUFT, WAND, KUERZER = 1.04, 0.06, 1.25  # so viel Luft lässt eine Hülle, so dick ist ihre Wand; bis zu so viel zu lange Schaufeln werden kürzer, darüber wird die Hülle weiter


def _breit(t: dict, s: float) -> float:
    """Wie weit ein Zylinder oder Drehkörper an dieser Stelle seiner Achse (0 bis 1) hinausreicht."""
    return _radius(t["profil"], s) if t["art"] == "drehkoerper" else t["r"] + (t.get("r2", t["r"]) - t["r"]) * s


def _spitze(t: dict) -> float:
    """So weit reichen die Ecken der verwundenen Blätter: etwas weiter als r2."""
    halb, w = math.dist(*t["punkte"][:2]) / 2, math.radians(t.get("winkel", 30.0)) * 1.4
    return math.hypot(t["r2"], halb * abs(math.sin(w)) + min(halb * 0.32, t["r2"] * 1.2 / t["anzahl"]) / 2)


def _reihen(teile: list[dict]) -> list[tuple]:
    """Jeder Kranz Schaufeln: (Teil, Mitte, Richtung, halbe Tiefe)."""
    aus = []
    for t in teile:
        if t["art"] == "schaufeln" and ("um" not in t or t.get("mal", 1) == 1):
            a, b = t["punkte"][:2]
            u, halb = _eins(_plus(b, a, -1)), math.dist(a, b) / 2
            aus += [(t, _plus(_plus(a, u, halb), t.get("schritt", (0, 0, 0)), k), u, halb) for k in range(t.get("mal", 1))]
    return aus


def _raum_fuer_schaufeln(teile: list[dict]) -> bool:
    """Was um Schaufeln herum steht, umschliesst sie oder hört vor ihnen auf. Eine volle Hülle wird hohl, eine viel zu enge weiter, und was aussen an ihr sitzt, rückt mit. Ein grosser Kranz am Ende einer
    einzigen Hülle, in die alles andere passt, steht vor ihr: der Propeller, der Rotor vor der Gondel. True: Eine Hülle ist weiter geworden."""
    reihen, weiter = _reihen(teile), []
    if not reihen:
        return False
    rund = [t for t in teile if t["art"] in ("zylinder", "drehkoerper") and "mal" not in t and t.get("lauf") not in ("dreht", "pendelt") and not (_heisst(DREHT, t.get("text", "")) > _heisst(STEHT, t.get("text", "")))]
    huellen = [t for t in rund if _heisst(HUELLE, t.get("text", "")) and _heisst(HUELLE, t["text"]) >= _heisst(DREHT, t["text"])]
    darin = {id(h): [x for x in huellen if x is not h and _drin(x, h)] for h in rund}  # wie es angegeben ist, bevor etwas weiter wird
    for h in sorted(rund, key=lambda t: max(_breit(t, x / 8) for x in range(9))):  # von innen nach aussen: Was aussen liegt, richtet sich nach dem, was innen weiter wurde
        c, v, lang, auf = _auf_der_achse(h, reihen)
        for davor in (True, False) if not _heisst(GEFAESS, h.get("text", "")) else ():  # ein Kranz, dessen Mitte schon ausserhalb liegt, ragt nur noch ein Stück hinein
            weg = [q[1] + 1.15 * q[2] if davor else q[1] - 1.15 * q[2] for q in auf if (q[1] < 0 if davor else q[1] > lang) and q[3] > (h.get("innen") or (_breit(h, 0 if davor else 1) - h["dicke"] if h.get("dicke") else 0))]
            if weg:
                _kuerze(h, max(weg) if davor else min(weg), davor, c, v, lang)
                c, v, lang, auf = _auf_der_achse(h, reihen)
        innere = _innere([x for x in darin[id(h)] if any(x is y for y in weiter)], c, v, lang)  # wurde eine Hülle in ihr weiter, braucht auch die Platz
        if not auf and all(r <= 0.97 * _breit(h, x) for x, _, r in innere):
            continue
        ist = any(h is x for x in huellen) or all(q[3] <= KUERZER * _breit(h, min(max(q[1] / lang, 0), 1)) for q in auf)  # wie auch immer es heisst: Die Schaufeln sind darin
        drin = darin[id(h)] if ist else []
        draussen = [q for q in auf if q[3] > KUERZER * _breit(h, min(max(q[1] / lang, 0), 1))]
        vorn = [q for q in draussen if not 0.2 * lang < q[1] < 0.8 * lang and not drin and not _heisst(GEFAESS, h.get("text", ""))]
        if vorn and (not ist or len(vorn) == len(draussen)) or not ist:  # sie hört davor auf
            for t, s, halb, _ in vorn if ist else [q for q in auf if not 0.3 * lang < q[1] < 0.7 * lang]:
                c, v, lang, _ = _auf_der_achse(h, ())
                s = _mal(_plus(_plus(*t["punkte"][:2]), [2 * x for x in c], -1), v) / 2 if "mal" not in t else s
                _kuerze(h, s + 1.15 * halb if s < lang / 2 else s - 1.15 * halb, s < lang / 2, c, v, lang)
            c, v, lang, auf = _auf_der_achse(h, reihen)
            auf, draussen = [q for q in auf if q[3] <= KUERZER * _breit(h, min(max(q[1] / lang, 0), 1))], []  # was in ihr bleibt, braucht dort trotzdem Platz
            if not ist or not auf:
                continue
        alt = dict(h, punkte=[c, _plus(c, v, lang)], **({"profil": [list(p) for p in h["profil"]]} if "profil" in h else {}))
        noetig, voll = [(min(max(q[1] / lang, 0), 1), q[2] / lang, LUFT * q[3]) for q in auf] + innere, not h.get("innen") and not h.get("dicke")
        if not draussen and all(r <= 0.97 * _breit(h, x) for x, _, r in innere):
            innen = max(n for _, _, n in noetig)
            aussen = min(_breit(h, x) for x, _, _ in noetig)
            hohl = h.get("innen") or aussen - h.get("dicke", aussen)
            if voll and not (h.get("glas") and innen <= (1 - WAND) * aussen):  # voll angegeben und hohl gemeint
                if h["art"] == "zylinder":
                    h["innen"] = min(max(innen, 0.88 * aussen), (1 - WAND) * aussen)
                else:
                    h["dicke"] = max(min(aussen - innen, 0.12 * aussen), WAND * aussen)
                _stirnen(teile, h, noetig, c, v, lang)
            elif 0 < hohl < 0.88 * innen / LUFT:  # hohl, aber so dickwandig, dass sie in der Wand steckten
                h |= {"innen": min(innen, (1 - WAND) * aussen)} if h["art"] == "zylinder" else {"dicke": max(aussen - innen, WAND * aussen)}
            continue
        wand = WAND * max(n for _, _, n in noetig)
        profil = sorted([[x, _breit(h, x)] for x in {0.0, 1.0, *(p[0] for p in h.get("profil", ()))}] + [[min(max(x + d * halb * 1.3, 0.0), 1.0), 0.0] for x, halb, _ in noetig for d in (-1, 1)])
        for p in profil:
            p[1] = max(p[1] or _breit(alt, p[0]), *(n + wand for x, halb, n in noetig if abs(p[0] - x) <= 1.31 * halb), 0.0)
        erste, letzte = min(noetig), max(noetig)  # vor dem ersten und nach dem letzten Kranz bleibt sie so weit: keine Stufe am Rand
        for p in profil:
            p[1] = max(p[1], erste[2] + wand if p[0] < erste[0] < 0.25 else 0, letzte[2] + wand if p[0] > letzte[0] > 0.75 else 0)
        h |= {"art": "drehkoerper", "profil": [p for i, p in enumerate(profil) if not i or p[0] - profil[i - 1][0] > 1e-6], "dicke": max(wand, h.get("dicke", 0.0) if h.get("dicke", 0) < 2 * wand else wand), "r": 0.0}
        h.pop("innen", None)
        h.pop("r2", None)
        _rueckt_mit(teile, alt, h)
        if voll:
            _stirnen(teile, h, noetig, c, v, lang)
        weiter.append(h)
    return bool(weiter)


def _stirnen(teile: list[dict], h: dict, noetig: list[tuple], c: list, v: list, lang: float) -> None:
    """Ein flaches Gehäuse (Pumpe, Getriebe) bleibt auch hohl vorn und hinten zu, bis auf ein Loch für das, was dort hineinführt. Ein langes ist ein Kanal und bleibt offen."""
    gross = max(_breit(h, x / 8) for x in range(9))
    if lang > 0.9 * gross:
        return
    profil = [list(p) for p in h["profil"]] if h["art"] == "drehkoerper" else [[0.0, h["r"]], [1.0, h.get("r2", h["r"])]]
    dicke = h.get("dicke") or min(_breit(h, 0), _breit(h, 1)) - h["innen"]
    for ende in (0.0, 1.0):
        rein = [t["r"] for t in teile if t is not h and t["art"] in ("zylinder", "rohr") and len(t["punkte"]) == 2 and any(math.dist(_plus(c, v, ende * lang), _plus(c, v, _mal(_plus(p, c, -1), v))) < 0.6 * lang for p in t["punkte"])
                and all(math.hypot(*_plus(w := _plus(p, c, -1), v, -_mal(w, v))) < 0.05 * gross for p in t["punkte"]) and min(_mal(_plus(p, c, -1), v) / lang for p in t["punkte"]) < ende + 0.05 and max(_mal(_plus(p, c, -1), v) / lang for p in t["punkte"]) > ende - 0.05]
        weg = min(abs(x - ende) - 1.15 * halb for x, halb, _ in noetig)  # so viel Platz ist bis zum ersten Kranz
        loch = max([1.08 * r + dicke for r in rein if r < 0.6 * gross], default=0.3 * gross)
        if weg > 0.03 and loch < 0.8 * gross:
            tief, rand = min(weg, 0.12), _breit(h, ende)
            profil = [p for p in profil if abs(p[0] - ende) > tief] + [[ende, loch], [abs(ende - tief), max(rand, _breit(h, abs(ende - tief)))]]
    h |= {"art": "drehkoerper", "profil": sorted(profil), "dicke": dicke, "r": 0.0}
    h.pop("innen", None)
    h.pop("r2", None)


def _auf_der_achse(h: dict, reihen) -> tuple[list, list, float, list]:
    """Anfang, Richtung und Länge des Körpers, und welche Kränze sich auf seiner Achse in ihm drehen: (Teil, so weit auf der Achse, halbe Tiefe, Spitze). Eine Welle oder Nabe, auf der sie sitzen, zählt nicht."""
    c, e = h["punkte"][:2]
    v, lang, auf = _eins(_plus(e, c, -1)), math.dist(c, e), []
    for t, m, u, halb in reihen:
        w = _plus(m, c, -1)
        s = _mal(w, v)
        if abs(_mal(u, v)) > 0.995 and math.hypot(*_plus(w, v, -s)) < 0.05 * t["r2"] and -1.15 * halb < s < lang + 1.15 * halb and _breit(h, min(max(s / lang, 0), 1)) > 1.1 * t["r"]:
            auf.append((t, s, halb, _spitze(t)))
    return c, v, lang, auf


def _innere(huellen: list[dict], c: list, v: list, lang: float) -> list[tuple]:
    """Wie weit die Hüllen in dieser reichen, an neun Stellen auf ihrer Achse: (Stelle, halbe Breite, Platz)."""
    aus = []
    for x in huellen:
        a, b = (_mal(_plus(p, c, -1), v) / lang for p in x["punkte"][:2])
        aus += [(a + (b - a) * k / 8, abs(b - a) / 16, 1.03 * _breit(x, k / 8)) for k in range(9) if 0 <= a + (b - a) * k / 8 <= 1]
    return aus


def _drin(x: dict, h: dict) -> bool:
    """Liegt diese Hülle in jener, auf derselben Achse?"""
    c, e = h["punkte"][:2]
    v, lang, m = _eins(_plus(e, c, -1)), math.dist(c, e), [(a + b) / 2 for a, b in zip(*x["punkte"][:2])]
    w = _plus(m, c, -1)
    s = _mal(w, v)
    return 0 < s < lang and math.hypot(*_plus(w, v, -s)) < 0.1 * _breit(h, s / lang) and _breit(x, 0.5) < _breit(h, s / lang)


def _kuerze(h: dict, bis: float, vorn: bool, c: list, v: list, lang: float) -> None:
    """Der Körper fängt erst dort an oder hört dort auf (bis: so weit auf seiner Achse). Ein Viertel bleibt ihm mindestens."""
    bis = min(max(bis, 0.0), 0.75 * lang) if vorn else max(min(bis, lang), 0.25 * lang)
    a, b = (bis, lang) if vorn else (0.0, bis)
    if h["art"] == "drehkoerper":
        mitte = [p for p in h["profil"] if a / lang < p[0] < b / lang]
        h["profil"] = [[(x * lang - a) / (b - a), r] for x, r in [[a / lang, _breit(h, a / lang)], *mitte, [b / lang, _breit(h, b / lang)]]]
    elif "r2" in h:
        h["r"], h["r2"] = _breit(h, a / lang), _breit(h, b / lang)
    h["punkte"] = [_plus(c, v, a), _plus(c, v, b)]


def _rueckt_mit(teile: list[dict], alt: dict, neu: dict) -> None:
    """Was aussen an der alten Hülle sass, sitzt danach auf der neuen."""
    c, e = alt["punkte"]
    v, lang = _eins(_plus(e, c, -1)), math.dist(c, e)

    def ort(p) -> tuple[float, float, list]:  # wo auf der Achse, wie weit daneben, in welcher Richtung
        w = _plus(p, c, -1)
        s = _mal(w, v)
        quer = _plus(w, v, -s)
        return s / lang, math.hypot(*quer), _eins(quer)
    mehr = lambda s: _breit(neu, min(max(s, 0), 1)) - _breit(alt, min(max(s, 0), 1))  # noqa: E731
    for t in teile:
        if t is neu or t["art"] in ("schaufeln", "flaeche"):
            continue
        p = t["punkte"]
        m = [(a + b) / 2 for a, b in zip(p[0], p[1] if len(p) == 2 else p[0])] if len(p) < 3 else [sum(q[i] for q in p) / len(p) for i in range(3)]
        s, weit, hin = ort(m)
        if not -0.02 < s < 1.02 or (d := mehr(s)) <= 0:
            continue
        aussen = _breit(alt, min(max(s, 0), 1))
        achse = len(p) >= 2 and t["art"] in ("zylinder", "drehkoerper", "ring", "zahnrad", "feder") and abs(_mal(_eins(_plus(p[1], p[0], -1)), v)) > 0.995
        if achse and weit < 0.05 * aussen:
            if (_breit(t, 0.5) if t["art"] in ("zylinder", "drehkoerper") else t["r"]) > 0.95 * aussen:
                for k in ("r", "innen") + (("r2",) if t["art"] == "zylinder" else ()):
                    if t.get(k):
                        t[k] += d
                if "profil" in t:
                    t["profil"] = [[x, r + d] for x, r in t["profil"]]
        elif t["art"] in ("rohr", "linie", "pfeil"):  # nur das Ende, das an ihr sass
            t["punkte"] = [_plus(q, r, mehr(x)) if 0.9 * aussen < w < 1.05 * (aussen + d) else q for q in p for x, w, r in [ort(q)]]
        elif weit > 0.9 * aussen:
            t["punkte"] = [_plus(q, hin, d) for q in p]


def _schaufeln(teile: list[dict]) -> None:
    """Schaufeln, die gerade noch durch ihr Gehäuse ragen, werden ein wenig kürzer."""
    huellen = [t for t in teile if (t["art"] == "zylinder" and t.get("innen") or t["art"] == "drehkoerper" and t.get("dicke")) and "mal" not in t]
    for t in teile if huellen else ():
        if t["art"] != "schaufeln" or "um" in t:
            continue
        a, b = t["punkte"]
        u, halb = _eins(_plus(b, a, -1)), math.dist(a, b) / 2
        for k in range(t.get("mal", 1)):
            m = _plus(_plus(a, u, halb), t.get("schritt", (0, 0, 0)), k)
            for h in huellen:
                c, e = h["punkte"][:2]
                v, lang = _eins(_plus(e, c, -1)), math.dist(c, e)
                w2 = _plus(m, c, -1)
                if abs(_mal(u, v)) < 0.995 or math.hypot(*_plus(w2, v, -_mal(w2, v))) > 0.02 * t["r2"]:
                    continue
                stellen = [s for s in (_mal(w2, v) + f * halb for f in (-1, -0.5, 0, 0.5, 1)) if 0 <= s <= lang]
                innen = [h["innen"] if h["art"] == "zylinder" else _radius(h["profil"], s / lang) - h["dicke"] for s in stellen]
                if innen and _spitze(t) / KUERZER * (1 - WAND) * 0.99 < min(innen) < 1.01 * _spitze(t):
                    t["r2"] = max(t["r2"] * 0.98 * min(innen) / _spitze(t), t["r"] * 1.05)


def _radius(profil: list, s: float) -> float:
    for (a, r), (b, q) in zip(profil, profil[1:]):
        if a <= s <= b:
            return r + (q - r) * (s - a) / (b - a) if b > a else min(r, q)
    return profil[-1][1]


# -- Zustand an der Tafel: was an der Form steht, solange ein Modell läuft -----------------------------------------------------------------
def lauf(teile: list[dict], dazu: dict[int, str] | None = None, zuege: list[int] | None = None, tempo: float = 1.0) -> dict | None:
    """Für die Bühne: Es läuft. zuege: nur diese; leer: alles. None: Hier bewegt sich nichts."""
    plan = plane(teile, dazu)
    if not any(plan):
        return None
    return {"an": True, "plan": plan, "tempo": round(tempo, 2), **({"nur": zuege} if zuege else {}), **({"dazu": {str(k): v for k, v in dazu.items()}} if dazu else {})}


def verlangt(teile: list[dict]) -> bool:
    """Will Claude, dass es läuft? Nur dann nennt er lauf."""
    return any(t.get("lauf") in ARTEN[:3] for t in teile)


_WUNSCH = re.compile(r"\b(?:lauf|läuf|dreh|rotier|beweg|kreisen|kreist|umkreis|flie(?:ss|ß)|ström|pendel|schwing|anim|funktionier|aktion|betrieb|start|schalt|arbeit|run|spin|turn|rotat|mov|flow|orbit|work|action)", re.I)


def gewuenscht(saetze) -> bool:
    """Wollte der Nutzer Bewegung sehen? Kleine Modelle geben lauf auch bei "Wie ist ein Triebwerk aufgebaut?" an, und dann soll es stehen."""
    return not saetze or bool(_WUNSCH.search(saetze[-1]))


def beginne(f: dict, saetze) -> None:
    """Bevor ein neu gezeichnetes Modell auf die Bühne geht: Es läuft nur, wenn der Nutzer das wollte. Was schon läuft (bis), bleibt, wie es ist."""
    if (l := f.get("lauf")) and "bis" not in l:
        if gewuenscht(saetze):
            f["lauf"] = merke(None, l)
        else:
            del f["lauf"]


def mit(f: dict, neu: dict, saetze=()) -> None:
    """Das Modell f ändert sich zu neu, während es läuft (es wächst noch, ein Teil wird genauer oder rot): Der Plan passt danach wieder zu den Teilen.
    Sagt Claude erst jetzt, wie sich etwas bewegt, läuft es los."""
    if f.get("form") != "modell" or "teile" not in neu or "lauf" in neu:
        return
    alt = f.get("lauf")
    los = gewuenscht(saetze) and verlangt(neu["teile"]) and [t.get("lauf") for t in neu["teile"]] != [t.get("lauf") for t in f["teile"]]
    if alt or los:
        l = lauf(neu["teile"], {int(k): v for k, v in (alt or {}).get("dazu", {}).items() if int(k) < len(neu["teile"])}, tempo=(alt or {}).get("tempo", 1.0))
        neu["lauf"] = {**(l or {"plan": [None] * len(neu["teile"])}), "an": True if los and l else False if (alt or {}).get("an") is False else None, **({"bis": time.monotonic() + LAUF_S} if los else {"bis": alt.get("bis", 0)})}  # None: läuft weiter, wenn es gerade läuft


# -- Was der Nutzer dazu sagt -------------------------------------------------------------------------------------------------------------
_ES = r"(?:es|s|das|die|den|ihn|sie|alles|it|this|that|everything|(?:das|the)\s+(?:(?:ganze|whole)\s+)?(?:modell|model|ding|thing|ganze))"
_NAME = r"(?:(?:den|die|das|dem|der|the)\s+)?(?P<{n}>(?!(?:es|s|sie|ihn|alles|it|this|that|everything|mir|me)\b)[\wäöüß][\wäöüß\s-]{{1,38}}?)"
_LAUF = r"(?:laufen|arbeiten|rennen|ausführen|abspielen|sich\s+bewegen|bewegen|in\s+bewegung|losgehen|loslaufen|weiterlaufen|run|move|go|work)"
_DREH = r"(?:(?:sich\s+)?(?:drehen|rotieren|kreisen|bewegen|rollen)|laufen|arbeiten|spin|rotate|turn|run|move|work)"
_FLIESS = r"(?:fliessen|fließen|strömen|laufen|flow|run)"
_WIEDER = r"(?:wieder|weiter|nochmals|noch\s+einmal|einmal|again)"
_TEMPO = r"(?P<viel>viel\s+|deutlich\s+|much\s+|a\s+lot\s+|way\s+)?(?P<t>schneller|langsamer|faster|slower|more\s+slowly|more\s+quickly|slow(?:\s+(?:it|this|that))?\s+down|speed(?:\s+(?:it|this|that))?\s+up|normal(?:\s+schnell)?|at\s+normal\s+speed)"
_VOR = r"^(?:(?:und|and|so|okay|ok|ja|yes|jetzt|now|nun|dann|then)\s+)*(?:(?:kannst|könntest)\s+du\s+(?=.*\b(?:lassen|einschalten|anschalten|starten|ausführen|abspielen|anhalten|stoppen|ausschalten)$)|(?:can|could)\s+you\s+)?"
AN = (
    re.compile(rf"{_VOR}(?:(?:lasse?|lasst|let|make)\s+{_ES}(?:\s+{_WIEDER})?\s+{_LAUF}|{_ES}(?:\s+{_WIEDER})?\s+(?:laufen|arbeiten)\s+lassen|lasse?\s+laufen|(?:{_WIEDER}\s+)?laufen\s+lassen)$"),
    re.compile(rf"{_VOR}(?:(?:schalte?|stelle?|mache?)\s+{_ES}(?:\s+{_WIEDER})?\s+(?:ein|an)|(?:starte?|start|run)\s+{_ES}(?:\s+(?:up|{_WIEDER}))?|(?:turn|switch)\s+{_ES}\s+(?:back\s+)?on|(?:turn|switch)\s+on\s+{_ES}|{_ES}\s+(?:einschalten|anschalten|starten|ausführen|abspielen)|führe?\s+{_ES}\s+aus|(?:zeige?|show)\s+(?:mir\s+|me\s+)?(?:wie|how)\s+{_ES}\s+(?:sich\s+)?(?:dreht|bewegt|läuft|runs|moves|spins|turns)|"
               rf"(?:setze?|set)\s+{_ES}\s+in\s+(?:bewegung|gang|motion)|{_ES}\s+soll\s+(?:sich\s+)?{_LAUF})$"))
NAME_AN = tuple((re.compile(rf"{_VOR}{m}$"), was) for m, was in (
    (rf"(?:lasse?|let|make)\s+{_NAME.format(n='n')}(?:\s+{_WIEDER})?\s+(?:fliessen|fließen|strömen|flow)", "fliesst"),
    (rf"(?:lasse?|let|make)\s+{_NAME.format(n='n')}(?:\s+{_WIEDER})?\s+{_DREH}", "dreht"),
    (rf"(?:schalte?|mache?|stelle?)\s+{_NAME.format(n='n')}(?:\s+{_WIEDER})?\s+(?:ein|an)", "dreht"), (rf"(?:turn|switch)\s+on\s+{_NAME.format(n='n')}", "dreht"), (rf"(?:turn|switch)\s+{_NAME.format(n='n')}\s+on", "dreht"),
    (rf"(?:starte?|drehe?|rotiere?|spin|rotate|turn|run)\s+{_NAME.format(n='n')}", "dreht"), (rf"{_NAME.format(n='n')}\s+soll\s+(?:sich\s+)?{_DREH}", "dreht"),
    (rf"{_NAME.format(n='n')}\s+(?:fliessen|fließen|strömen)\s+lassen", "fliesst"), (rf"{_NAME.format(n='n')}\s+{_DREH}\s+lassen", "dreht")))
AUS = re.compile(rf"{_VOR}(?:halte?\s+{_ES}\s+(?:wieder\s+)?an|(?:{_ES}\s+)?(?:anhalten|stoppen)|{_ES}\s+ausschalten|(?:schalte?|stelle?|mache?)\s+{_ES}\s+(?:wieder\s+)?(?:aus|ab)|(?:halt|pause|freeze)\s+{_ES}|(?:turn|switch)\s+{_ES}\s+off|(?:turn|switch)\s+off\s+{_ES}|stopp?e?\s+{_ES}|lasse?\s+{_ES}\s+(?:wieder\s+)?(?:stehen|anhalten|ruhen)|"
                 rf"(?:make|let)\s+{_ES}\s+(?:stop|stand\s+still)|{_ES}\s+soll\s+(?:wieder\s+)?(?:stehen(?:\s*bleiben)?|anhalten|aufhören)|(?:nicht\s+mehr|hör\s+auf\s+zu)\s+drehen|bleib\s+stehen|pause|pausiere?|freeze|hold\s+(?:it|still))$")
NAME_AUS = tuple(re.compile(rf"{_VOR}{m}$") for m in (rf"halte?\s+{_NAME.format(n='n')}\s+(?:wieder\s+)?an", rf"stopp?e?\s+{_NAME.format(n='n')}", rf"(?:schalte?|stelle?|mache?)\s+{_NAME.format(n='n')}\s+(?:wieder\s+)?(?:aus|ab)", rf"(?:turn|switch)\s+off\s+{_NAME.format(n='n')}",
                                                      rf"(?:turn|switch)\s+{_NAME.format(n='n')}\s+off", rf"{_NAME.format(n='n')}\s+anhalten", rf"lass\s+{_NAME.format(n='n')}\s+(?:stehen|anhalten)"))
_TEMPO_B, _TEMPO_C = (_TEMPO.replace("<viel>", f"<viel_{x}>").replace("<t>", f"<t_{x}>") for x in "bc")  # zwei weitere Stellen im selben Muster
_ETWAS = r"(?:(?:noch|etwas|ein\s+bisschen|bisschen|ein\s+wenig|wieder|a\s+bit|a\s+little|even)\s+)*"
SCHNELL = tuple(re.compile(rf"{_VOR}{m}$") for m in (rf"(?:(?:(?:mache?|make|go)\s+)?{_ETWAS}{_TEMPO}|(?:geht|kann|läuft)\s+{_ES}\s+(?:auch\s+)?{_ETWAS}{_TEMPO_B}(?:\s+(?:laufen|gehen|drehen))?|(?:kannst|könntest)\s+du\s+{_ES}\s+{_ETWAS}{_TEMPO_C}\s+(?:machen|drehen|laufen\s+lassen))", rf"(?:lasse?|let|make)\s+(?:{_ES}|{_NAME.format(n='n')})\s+(?:sich\s+)?{_ETWAS}{_TEMPO}\s+{_DREH}", rf"(?:lasse?|let|make)\s+(?:{_ES}|{_NAME.format(n='n')})\s+(?:run|spin|turn|move|go|rotate)\s+{_ETWAS}{_TEMPO}",
                                                      rf"(?:mache?|make|run|spin|turn|drehe?|rotate)\s+{_ES}\s+{_ETWAS}{_TEMPO}", rf"(?:lauf|laufe|run|{_LAUF})\s+{_ETWAS}{_TEMPO}", rf"{_ES}\s+soll\s+(?:sich\s+)?{_ETWAS}{_TEMPO}\s+{_DREH}"))
ZU = re.compile(rf"^(?:{_ES}\s+(?:läuft|dreht\s+sich|ist|geht|runs|turns|spins|is)\s+)?(?:(?P<viel>viel\s+|much\s+|way\s+)?(?:zu|too)|nicht\s+so|not\s+so)\s+(?P<s>schnell|langsam|fast|slow)$")


def satz_dazu(satz: str) -> tuple[str, str, str] | None:
    """(was, Name, wie) aus dem gesprochenen Satz: ("an", "turbine", "dreht"), ("aus", "", ""), ("tempo", "", "viel schneller"),
    ("bloss", "", "schneller") für ein "Schneller!", das auch etwas anderes meinen kann.
    None: Davon ist nicht die Rede. Ob es gilt, entscheidet, was an der Tafel steht (befehl)."""
    from .weiche import FUELLWOERTER, norm
    t = norm(satz)
    if len(t.split()) > 12:
        return None
    ohne = " ".join(FUELLWOERTER.sub(" ", t).split())
    return _verstehe(ohne) or _verstehe(re.sub(r"\b(?:bitte|please|jetzt|mal)\s+|\s+(?:bitte|please|jetzt|mal)$", "", t))  # "Halt es an": "halt" ist sonst ein Füllwort


def _verstehe(t: str) -> tuple[str, str, str] | None:
    for n, m in enumerate(SCHNELL):
        if x := m.match(t):
            g = {k[0]: v for k, v in x.groupdict().items() if v and k != "n"}
            wort = g["t"]
            wie = "normal" if "normal" in wort else ("viel " if "v" in g else "") + ("schneller" if wort in ("schneller", "faster", "more quickly") or wort.startswith("speed") else "langsamer")
            return "tempo" if n else "bloss", (x.groupdict().get("n") or "").strip(), wie
    if x := ZU.match(t):
        return "bloss", "", ("viel " if x["viel"] else "") + ("langsamer" if x["s"] in ("schnell", "fast") else "schneller")
    if AUS.match(t):
        return "aus", "", ""
    if any(m.match(t) for m in AN):
        return "an", "", ""
    for m in NAME_AUS:
        if x := m.match(t):
            return "aus", x["n"].strip(), ""
    for m, was in NAME_AN:
        if x := m.match(t):
            return "an", x["n"].strip(), was
    return None


_REGT_SICH = re.compile(r"\b(?:lauf\w*|läuft|laufen|dreh\w*|rotier\w*|beweg\w*|ausführen|abspielen|anhalten|einschalten|anschalten|flie(?:ss|ß)\w*|run|runs|running|spin\w*|turn\w*|rotat\w*|mov\w*|flow\w*)\b")
_ZEIGT_DARAUF = re.compile(r"\b(?:es|das|sie|ihn|sich|it|this|that)\b(?!\s+(?:licht|musik|video|light|music))")


def meint(satz: str, formen: list[dict]) -> bool:
    """Geht es darum, dass sich das Modell an der Tafel bewegt? Dann bleibt es stehen, auch wenn der Satz an Claude geht ("Kannst du sie bitte ausführen?")."""
    modelle = [f for f in formen if f.get("form") == "modell"]
    if not modelle or len(satz.split()) > 12:
        return False
    from .modelle import finde, teilnamen
    from .weiche import norm
    t = norm(satz)
    if s := satz_dazu(satz):
        return not s[1] or any(finde(s[1], [f.get("text", ""), *teilnamen(f["teile"])]) for f in modelle)
    return bool(_REGT_SICH.search(t) and _ZEIGT_DARAUF.search(t))


def laeuft(f: dict, seit: float = 0.0) -> bool:
    """Läuft das Modell gerade (noch)?"""
    l = f.get("lauf")
    return bool(l) and l.get("an") is not False and time.monotonic() < l.get("bis", seit + LAUF_S + 6)


RUNDE_S = 6.5  # so lange dreht es sich nach "Dreh es" einmal herum (RUNDE_MS in modell.js)


def _in_der_runde(w, f: dict) -> bool:
    """Dreht es sich noch von "Dreh es"? Die Bühne meldet es nicht, und sagte er es zweimal, sind es zwei Runden: lieber etwas zu lange ja."""
    return time.monotonic() - w.gedreht < 2 * RUNDE_S / f.get("tempo", 1.0) + 1


def regt_sich(w) -> bool:
    """Läuft oder dreht sich gerade ein Modell an der Tafel? Wartet auf keine Sperre."""
    return any(f.get("form") == "modell" and (laeuft(f, seit) or _in_der_runde(w, f)) for seit, _, f in list(w.zeichnungen))


def befehl(d, b, text: str):
    """Einstieg im Hauptprogramm: Meint der Satz das Modell an der Tafel, wird daraus der feste Befehl ("raum", ("laufe", ...)), sonst bleibt b, wie es ist."""
    from .weiche import ohne_weckwort
    if b.art not in ("frei", "raum"):
        return b
    if (s := satz_dazu(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text)) is None or (w := getattr(d, "werkzeuge", None)) is None:
        return b
    with w._tafel_sperre:
        if (i := w._modell()) is None:
            return b
        seit, _, f = w.zeichnungen[i]
    was, name, wie = s
    dreht, zuletzt = laeuft(f, seit), (f.get("lauf") or {}).get("ab", seit)
    if (b.art == "raum" or was == "bloss") and not (dreht and was in ("tempo", "bloss") and w.gedreht < zuletzt):  # "Dreh es" dreht das Ganze; laufen die Teile, gilt ein Tempo ihnen
        return b
    if was == "bloss" and d.beschaeftigt() and time.monotonic() - zuletzt > 20:  # "Schneller!" gilt dem Auftrag, an dem Claude gerade ist
        return b
    if was == "aus" and not dreht and not (_in_der_runde(w, f) and not name) or (auftrag := bestimme(f, "tempo" if was == "bloss" else was, name, wie, dreht)) is None:
        return b
    return type(b)("raum", text, ("laufe", auftrag))


def merke(alt: dict | None, neu: dict) -> dict:
    """Was an der Form stehen bleibt, nachdem die Bühne den Auftrag neu bekam."""
    if neu.get("an"):
        return {**{k: v for k, v in neu.items() if k != "weiter"}, "ab": time.monotonic(), "bis": time.monotonic() + LAUF_S}
    return {**(alt or {}), "an": bool(neu.get("nur"))}  # hielt nur ein Teil an, läuft der Rest weiter


def halte_an(w) -> None:
    """Notstopp: Auch das Modell steht, ob es lief oder sich nach "Dreh es" drehte. Wartet auf keine Sperre."""
    regte = regt_sich(w)
    for seit, _, f in list(w.zeichnungen):
        if f.get("form") == "modell" and laeuft(f, seit):
            f["lauf"] = {**f["lauf"], "an": False}
    w.gedreht = -1e9
    if regte:
        w.buehne.sende({"art": "raum", "aendern": {"lauf": {"an": False}}})


def bestimme(f: dict, was: str, name: str, wie: str, dreht: bool) -> dict | None:
    """Was die Bühne tun soll, oder None: Hier bewegt sich nichts, oder es gibt nichts, was so heisst."""
    from .modelle import finde, nummern, teilnamen
    alt, teile = f.get("lauf") or {}, f["teile"]
    if was == "aus" and not name:
        return {"an": False}
    dazu, nrn = {int(k): v for k, v in alt.get("dazu", {}).items() if int(k) < len(teile)}, []
    if name:
        nrn = nummern(gemeint, teile) if (gemeint := finde(name, teilnamen(teile))) else []
        if not nrn and not finde(name, [f.get("text", "")]) and wie != "fliesst":
            return None
    plan = plane(teile, dazu)
    if nrn and not any(plan[i] for i in nrn):  # er will, dass sich genau das dreht, auch wenn es dem Programm nicht einfiele
        if was != "an":
            return None
        dazu |= {i: wie for i in nrn}
        plan = plane(teile, dazu)
    if name and not nrn and wie == "fliesst":  # "Lass das Wasser fliessen": alles, was fliesst
        nrn = [i for i, p in enumerate(plan) if p and "fliesst" in p]
    zuege = sorted({plan[i]["zug"] for i in nrn if plan[i]})
    if not any(plan) or nrn and not zuege or name and not nrn and wie == "fliesst":
        return None
    if was == "aus":
        return {"an": False, "nur": zuege}
    tempo = alt.get("tempo", 1.0)
    if was == "tempo":
        tempo = 1.0 if wie == "normal" else min(max(tempo * TEMPO[wie], 0.2), 4.0)
        zuege = [] if dreht else zuege
    return {**lauf(teile, dazu, zuege, tempo), "an": True, **({"weiter": True} if was == "tempo" and dreht else {})}
