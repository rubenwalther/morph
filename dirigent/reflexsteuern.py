"""Etwas steuern: eine Figur zu etwas hin und zugleich von etwas weg führen, in einer Zeile. steuere(feld, ich, hin, weg) in reflexsprache.

Was hier fehlte, war nicht das Drücken, sondern das Messen. Darum misst er alles selbst:
- Womit? Er drückt je eine Taste kurz und sieht, wohin die Figur zieht (Antrieb): sofort gleich schnell, mit Schwung, in Schritten, oder ein Stoss, nach dem sie wieder fällt. Hört sie auf keine Taste, versucht er die Maus.
- Wohin zieht der Rest? Jeder Fleck bekommt eine Spur und daraus eine Geschwindigkeit.
- Was jetzt? In jedem Bild rechnet er ein paar hundert Wege durch, rund eine Sekunde weit, mit dem Verzug zwischen Taste und Bild, und nimmt den, der am meisten einsammelt und nirgends anstösst.
- Aus? Rührt sich nichts mehr oder ist die Figur weg, lässt er alles los und beginnt eine neue Partie, wenn er weiss oder herausfindet, wie. Was er über die Tasten lernte, gilt weiter.

Jede Taste und jeder Klick geht durch dieselben Prüfungen wie sonst (Lauf._taste_ok, Lauf._klicke), und jedes Bild fragt zuerst, ob er anhalten soll. Orte hier: Pixel im Feld; Zeiten: wann etwas zu sehen war.
"""
from __future__ import annotations

import math
import re
from collections import deque

import numpy as np

from . import reflexknopf
from .reflexe import GLEICH, KNOPF_TYPEN, Angehalten, ebenen, flecke, haeufigste, in_der_naehe, _gruppen

GEGEN = {"right": "left", "left": "right", "down": "up", "up": "down", "d": "a", "a": "d", "s": "w", "w": "s"}
WASD = {"right": "d", "left": "a", "down": "s", "up": "w"}  # was gewöhnlich lenkt: Pfeile oder diese
WOHIN = {"right": (1, 0), "left": (-1, 0), "down": (0, 1), "up": (0, -1), "d": (1, 0), "a": (-1, 0), "s": (0, 1), "w": (0, -1)}
VERZUG_S, VERZUG_MAX_S = 0.06, 0.3  # von der Taste, bis man es sieht: bevor er es gemessen hat; mehr ist es nie
PROBE_S, PROBE_MAX_S, NACH_S = 0.17, 0.27, 0.13  # so lange hält er eine Taste, die wirkt; so lange gibt er ihr, bis etwas zu sehen ist; so lange sieht er danach noch zu
SCHAETZT = 95  # so weit darf eine aus dem Bild geschätzte Farbe danebenliegen, wenn keine andere genannte näher ist
TAKT_S = 0.012  # schneller als der Bildschirm zeichnet, braucht er nicht hinzusehen
TEXTFELD = frozenset({"edit", "combobox"})
WEITE_S, SCHRITT_S = 1.2, 0.05  # so weit rechnet er voraus, und so fein
ZEIGT_PX = 4  # so viel anders als von selbst muss sie ziehen, damit es die Taste war
WEG_S, STILL_S, TAUB_S = 0.7, 0.8, 1.2  # so lange ist keine Figur da, bewegt sich gar nichts, oder hört sie auf keine Taste: Die Partie ist aus
KURZ_S, KURZE_MAX = 2.0, 4  # so viele Partien hintereinander, die gleich wieder aus sind: Dann liegt es nicht am Üben
OHNE_ZIEL_S, NICHTS_DAVON = 12.0, "sie erreichte noch nichts"  # sammelt er so lange gar nichts ein, obwohl etwas da ist, probiert er die Tasten nochmals aus
LIEGEN_S = 3.0  # so lange, und dazu anderthalbmal der Weg, versucht er es mit demselben
TIPP_S = 0.055  # so schnell hintereinander tippt er höchstens
GLEITET = (0.004, 0.03, 0.05, 0.07, 0.09, 0.11, 0.13, 0.16, 0.19, 0.22)  # so lange dauert ein Schritt, bis sie drüben ist
TAUS = np.array([0.004, 0.03, 0.06, 0.12, 0.25, 0.5, 1.0, 4.0])  # so lange braucht eine Bewegung, bis sie folgt oder ausläuft


def antwort(s, dauer: float, tau: float):
    """Der Weg, den eine Kraft 1 nach s Sekunden bewirkt hat, wenn sie dauer lang wirkte und Bewegung mit tau ausläuft."""
    s = np.maximum(s, 0.0)
    an, aus = np.minimum(s, dauer), np.maximum(s - dauer, 0.0)
    v = tau * (1 - np.exp(-an / tau))
    return tau * (an - v) + v * tau * (1 - np.exp(-aus / tau))


class _Vorbei(Exception):
    """Mitten im Ausprobieren war die Partie aus."""


class Taste:
    """Was eine Eingabe tut. art: zieht (solange sie unten ist, mit oder ohne Schwung), schritt (jedes Drücken gleich weit; tau: so lange gleitet sie dabei hinüber), stoss (ein Ruck nach oben, dann fällt sie wieder),
    richtung (sie zieht von selbst, jedes Drücken ändert nur, wohin)."""

    def __init__(self, name: str, art: str, x: float, y: float, tau: float = 0.004, sicher: bool = True):
        self.name, self.art, self.x, self.y, self.tau, self.sicher = name, art, x, y, tau, sicher  # x, y: Pixel je Sekunde, in denen es endet; schritt: Pixel; stoss: Pixel je Sekunde gleich danach

    def daten(self) -> list:
        return [self.name, self.art, round(self.x, 1), round(self.y, 1), round(self.tau, 3)]

    def worte(self) -> str:
        weit = math.hypot(self.x, self.y)
        waag, senk = "rechts" if self.x > 0 else "links", "unten" if self.y > 0 else "oben"
        wohin = waag if abs(self.x) > 2.5 * abs(self.y) else senk if abs(self.y) > 2.5 * abs(self.x) else f"{senk} {waag}"
        return f"{self.name} nach {wohin} " + {"zieht": f"mit {weit:.0f} Pixeln je Sekunde" + (", mit Schwung" if self.tau > 0.1 else ""), "schritt": f"in Schritten zu {weit:.0f} Pixeln", "richtung": f"lenkt sie, sie zieht von selbst weiter mit {weit:.0f} Pixeln je Sekunde", "stoss": f"mit einem Stoss von {weit:.0f} Pixeln je Sekunde, danach fällt sie"}[self.art]


class Spur:
    """Ein Fleck über mehrere Bilder: Kasten (links, oben, rechts, unten) und wie schnell er zieht."""

    def __init__(self, klasse: str, um: float, kasten, teile, v=None):
        self.klasse, self.kasten, self.teile, self.v, self.neu = klasse, kasten, teile, v or (0.0, 0.0), v is None
        self.beruehrt = False
        self.war, self.seit, self.egal_bis = deque([(um, kasten)], maxlen=6), um, -1e9  # egal_bis: Dieses Ziel lässt er so lange liegen

    def dort(self, um: float) -> tuple[float, float]:
        dt = um - self.war[-1][0]
        return (self.kasten[0] + self.kasten[2]) / 2 + self.v[0] * dt, (self.kasten[1] + self.kasten[3]) / 2 + self.v[1] * dt

    def sah(self, um: float, kasten, teile, breite: int, hoehe: int) -> None:
        """Geschwindigkeit aus den Kanten, die nicht am Rand des Felds liegen: Was erst hereinkommt, zieht mit seiner vorderen Kante."""
        davor, alt = self.war[-1], self.v
        self.war.append((um, kasten))
        self.kasten, self.teile = kasten, teile

        def tempo(a, b):
            dt = max(b[0] - a[0], 1e-3)
            je = [(b[1][i] - a[1][i]) / dt for i in range(4)]
            frei = [min(a[1][0], b[1][0]) > 2, min(a[1][1], b[1][1]) > 2, max(a[1][2], b[1][2]) < breite - 2, max(a[1][3], b[1][3]) < hoehe - 2]
            return tuple((je[i] + je[i + 2]) / 2 if frei[i] == frei[i + 2] else je[i] if frei[i] else je[i + 2] for i in (0, 1))
        jetzt = tempo(davor, self.war[-1])
        if not self.neu and len(self.war) > 2 and any(abs(jetzt[i] - alt[i]) * (um - davor[0]) > 4 + 0.3 * abs(alt[i]) * (um - davor[0]) for i in (0, 1)):  # abgeprallt oder umgekehrt: Was davor war, gilt nicht mehr
            while len(self.war) > 2:
                self.war.popleft()
        ab = next(w for w in self.war if um - w[0] < 0.2)
        self.v, self.neu = tempo(ab, self.war[-1]) if ab is not self.war[-1] else jetzt, False


def zerlege(maske, l: int, o: int, tief: int = 5) -> list[tuple[int, int, int, int]]:
    """Ein Fleck als wenige volle Kästen: Eine Wand um die Ecke oder ein Rahmen ist nicht so gross wie der Kasten darum."""
    ys, xs = np.nonzero(maske)
    if not len(ys):
        return []
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    if tief == 0 or len(ys) > 0.62 * (y1 - y0) * (x1 - x0) or max(y1 - y0, x1 - x0) < 16:
        return [(l + x0, o + y0, l + x1, o + y1)]
    innen = maske[y0:y1, x0:x1]
    if x1 - x0 >= y1 - y0:
        m = (x1 - x0) // 2
        return zerlege(innen[:, :m], l + x0, o + y0, tief - 1) + zerlege(innen[:, m:], l + x0 + m, o + y0, tief - 1)
    m = (y1 - y0) // 2
    return zerlege(innen[:m], l + x0, o + y0, tief - 1) + zerlege(innen[m:], l + x0, o + y0 + m, tief - 1)


class Augen:
    """Findet Figur, Ziele und Hindernisse nach Farbe. Die genannten Farben sind aus einem Bild geschätzt: Er nimmt die, die wirklich dasteht."""

    def __init__(self, ich, hin: list, weg: list):
        self.soll = [("ich", ich), *(("hin", c) for c in hin), *(("weg", c) for c in weg)]
        self.ist: dict[int, tuple] = {}
        self.weit: dict[int, int] = {}
        self.vage: dict[int, float] = {}  # so weit liegt die gefundene von der genannten: Taucht später eine auf, die besser passt, gilt die
        self.bilder = 0

    def _suche_farben(self, bild) -> None:
        self.bilder += 1
        offen = [i for i in range(len(self.soll)) if i not in self.ist or self.vage.get(i, 0) > 25 and self.bilder % 8 == 0]
        if not offen:
            return
        grund = np.array(haeufigste(bild)[0], np.int16)
        probe = bild[::2, ::2].reshape(-1, 3).astype(np.int16)
        probe = probe[np.abs(probe - grund).max(axis=1) > 24]
        if len(probe):
            weit = np.stack([np.abs(probe - np.array(c, np.int16)).max(axis=1) for _, c in self.soll])
            naechste = weit.argmin(axis=0)
            for i in offen:
                meine = probe[(weit[i] <= GLEICH) if (weit[i] <= GLEICH).sum() >= 6 else (weit[i] <= SCHAETZT) & (naechste == i)]
                if len(meine) >= 6:
                    d = np.abs(meine - np.array(self.soll[i][1], np.int16)).max(axis=1)
                    if (jetzt := float(np.percentile(d, 10))) > self.vage.get(i, 1e9) - 10:
                        continue
                    self.vage[i] = jetzt
                    self.ist[i] = tuple(int(v) for v in np.median(meine[d <= np.percentile(d, 30) + 10], axis=0))
        for i, c in self.ist.items():  # liegen zwei nah beieinander, gehört jedem nur die Hälfte dazwischen
            nah = [max(abs(a - b) for a, b in zip(c, self.ist.get(k, self.soll[k][1]))) for k in range(len(self.soll)) if k != i and self.soll[k][0] != self.soll[i][0]]
            self.weit[i] = min(GLEICH, max(min(nah, default=99) // 2, 6))

    def sieh(self, bild) -> list[tuple[str, tuple, list, int]]:
        """[(Klasse, Kasten, Teile, Pixel)], die grössten zuerst."""
        self._suche_farben(bild)
        s = max(1, round(min(bild.shape[:2]) / 420))
        flaechen, masken, aus = ebenen(bild, s), {}, []
        for i, c in self.ist.items():
            m = in_der_naehe(flaechen, c, self.weit[i])
            k = self.soll[i][0]
            masken[k] = masken[k] | m if k in masken else m
        for klasse, da in masken.items():
            kern = da[1:-1, 1:-1] & da[2:, 1:-1] & da[:-2, 1:-1] & da[1:-1, 2:] & da[1:-1, :-2]
            ys, xs = np.nonzero(kern)
            if not len(ys):
                continue
            for o, u, l, r in _gruppen(kern, ys, xs)[:40]:
                maske = kern[o:u, l:r]
                zy, zx = np.nonzero(maske)
                kasten = tuple(float(v) * s for v in (l + zx.min(), o + zy.min(), l + zx.max() + 3, o + zy.max() + 3))
                voll = len(zy) > 0.62 * (np.ptp(zx) + 1) * (np.ptp(zy) + 1) or klasse != "weg"
                teile = [kasten] if voll else [tuple(float(v) * s for v in (a, b, c + 2, d + 2)) for a, b, c, d in zerlege(maske, l, o)]
                aus.append((klasse, kasten, teile, len(zy)))
        return sorted(aus, key=lambda z: -z[3])


class Steuerung:
    """Eine Figur in einem Feld, solange der Lauf dauert. kennt: was er von einem früheren Lauf über die Tasten weiss."""

    def __init__(self, lauf, feld, ich, hin: list, weg: list, punkt=None, mit=(), neu=None, abstand=None, kennt: dict | None = None):
        self.lauf, self.feld, self.boden, self.punkt, self.mit, self.neustart, self.abstand = lauf, feld, lauf.boden, punkt, mit, neu, abstand
        self.augen = Augen(ich, hin, weg)
        self.will, self.meidet = bool(hin) or punkt is not None, bool(weg)
        self.B, self.H = max(int(feld.b), 1), max(int(feld.h), 1)
        self.tasten: dict[str, Taste] = {}
        self.verzug, self.faellt, self.maus, self.boden_y = VERZUG_S, 0.0, None, None  # maus: (Anteil waagrecht, senkrecht, Tempo), wenn die Figur ihr folgt
        self.gelernt, self.ging_neu, self.neu_name = False, None, None  # ging_neu: womit eine neue Partie begann; neu_name: wie der Knopf dort hiess
        self.partien: list[dict] = []
        self._neue_partie()
        self.breit, self.hoch = 0.0, 0.0
        self.prallt: dict[tuple, list[int]] = {}  # (Klasse, Seite des Felds: links, oben, rechts, unten) -> [dort umgekehrt, dort verschwunden]: Ein Ball prallt oben und seitlich ab und fällt unten durch
        self.stoesse: list[float] = []
        self.verzoegert: list[float] = []
        self.fallen: list[float] = []
        self._gelernt_um = self._gedrueckt = self._maus_ort = None
        self.gleich, self.geklickt, self.konnte = None, False, False  # konnte: Sie gehorchte ihm schon einmal
        self.sonst, self.umsonst, self._angepasst, self.getippt_unten = [], 0, -1e9, {}
        self.selbst = False  # zog sie schon, ehe er etwas drückte?
        self._am_anfang = False  # sah er am Anfang schon nach, ob noch ein Schlussfenster dasteht?
        self.schranke, self.kam, self._schritt_ab = [-1e9, -1e9, 1e9, 1e9], None, None  # weiter als hierher kam sie in Schritten nicht, obwohl das Feld noch weitergeht; der Bereich, in dem sie schon war (links, oben, rechts, unten); (wann, Taste, wo sie davor war)
        self.gelernt_um, self.nochmals = self.boden.uhr(), 0
        self.stimmt = 0, 0  # so oft zog sie, wie er dachte, und so oft nicht
        self.nochmal_versucht, self.knopf_da = False, False  # knopf_da: Windows nennt mitten im Feld einen Knopf, der vorher nicht da war
        self.schritt_s = TIPP_S  # so lange dauert ein Schritt, wenn sie in Schritten geht
        self.anderes, self._anderes_um = {}, -1e9  # Farbe -> wo sie zuletzt war (orte), und wo sie neu auftauchte (zog)
        self.regt_sich = False  # bewegt sich in diesem Spiel etwas von selbst?
        self.takt = 0.05  # so lange dauert es von einem Bild zum nächsten
        self.je_da = False  # je_da: Sah er die Figur überhaupt einmal?
        self._fehlt_mal, self._fehlt_um = 0, -1e9
        self._fehlt: list[str] = []  # diese Richtungen antworteten beim Ausprobieren nicht
        self.treibt = [0.0, 0.0]  # dorthin zieht es sie auch ohne Taste, in Pixeln je Sekunde: eine Strömung, ein Auftrieb
        self.schraeg = 1.0  # so schnell zieht jede Achse, wenn beide zugleich ziehen
        self.kleine: deque = deque(maxlen=12)  # die letzten Bilder, grob: Was am Schluss neu dasteht, sieht er im Vergleich damit
        self._naechstes = None  # das nächste Ziel, das still liegt, seit wann, und wie weit es da war
        self.daneben: list[list] = []  # je Farbe, die weder in hin noch in weg steht: [Farbe, so oft war so etwas mitten im Spiel neben ihr, so oft am Ende einer Partie, so oft berührte sie es, und es ging weiter]
        self._beruehrt: list[tuple] = []  # (wann, Eintrag): eben berührt. Ob das harmlos war, zeigt sich erst danach
        self.nachgesehen, self.enden, self._daneben_um = 0, 0, -1e9  # so oft sah er mitten im Spiel nach; so viele Partien endeten, ohne dass ein bekanntes Hindernis neben ihr war
        self.dazu: list[tuple] = []  # was am Ende viel öfter neben ihr war als sonst: Auch dem weicht er von jetzt an aus
        if kennt:
            self._kenne(kennt)

    def _neue_partie(self) -> None:
        self.t = None  # wann das letzte Bild entstand
        self.p, self.v = None, (0.0, 0.0)
        self.war: deque = deque(maxlen=60)  # (um, x, y)
        self.spuren: list[Spur] = []
        self.verlauf: deque = deque([(-1e9, frozenset())], maxlen=60)  # (wann, welche Tasten unten): auf der Uhr
        self.getippt: deque = deque(maxlen=12)  # (wann, Name) der Stösse und Schritte
        self.gesammelt, self.beginn, self.weg_seit, self.still_seit, self.taub_seit, self.klein, self.lebte = 0, self.boden.uhr(), None, None, None, None, False
        self.zuletzt_tat, self.angestossen, self._bahn = frozenset(), 0, None
        self.gute: deque = deque(maxlen=4)  # die letzten Bilder, in denen sie noch lebte: (um, Bild, Ort, Platz bis zum nächsten Hindernis)

    # -- was er behält --
    def _kenne(self, d: dict) -> None:
        try:
            self.tasten = {t[0]: Taste(str(t[0]), t[1], *(float(v) for v in t[2:5])) for t in d.get("tasten", ()) if t[1] in ("schritt", "stoss") or t[1] in ("zieht", "richtung") and t[0] != "klick"}
            self.verzug, self.faellt = min(max(float(d.get("verzug", VERZUG_S)), 0.0), VERZUG_MAX_S), float(d.get("faellt", 0.0))
            self.schraeg, self.treibt = 0.707 if d.get("schraeg") == 0.707 else 1.0, [float(v) for v in d.get("treibt") or (0, 0)][:2]
            self.maus = tuple(float(v) for v in d["maus"][:3]) if d.get("maus") else None
            self.boden_y = float(d["boden_y"]) if d.get("boden_y") is not None else None
            self.ging_neu = d.get("neu") if type(d.get("neu")) in (str, list) else None
            self.neu_name = d["neu_name"] if type(d.get("neu_name")) is str else None
            self.dazu = [tuple(int(v) for v in c[:3]) for c in d.get("dazu") or ()][:4]
            if d.get("schranke") and d.get("kam"):
                self.schranke, self.kam = ([float(v) for v in (*d[k], 0, 0, 0, 0)][:4] for k in ("schranke", "kam"))
            self.augen.soll += [("weg", c) for c in self.dazu]
            self.fallen, self.stoesse = [self.faellt] if self.faellt else [], [x.y for x in self.tasten.values() if x.art == "stoss"]
            if not all(math.isfinite(v) for x in self.tasten.values() for v in (x.x, x.y, x.tau)) or not math.isfinite(self.faellt) or any(x.tau <= 0 for x in self.tasten.values()):
                raise ValueError
            self.gelernt = bool(self.tasten or self.maus)
        except (TypeError, ValueError, IndexError, KeyError):  # von Hand geändert: dann lernt er es eben nochmals
            self.tasten, self.maus, self.gelernt, self.faellt, self.fallen, self.stoesse, self.boden_y, self.treibt = {}, None, False, 0.0, [], [], None, [0.0, 0.0]

    def daten(self) -> dict | None:
        """Für den nächsten Lauf: was die Tasten hier tun."""
        if not self.gelernt:
            return None
        return {"tasten": [t.daten() for t in self.tasten.values()], "verzug": round(self.verzug, 3), "faellt": round(self.faellt, 1), "maus": list(self.maus) if self.maus else None,
                "boden_y": self.boden_y, "neu": self.ging_neu if type(self.ging_neu) is str or self.ging_neu and self.ging_neu[0] != "knopf" else None, "neu_name": self.neu_name, "dazu": [list(c) for c in self.dazu], "schraeg": self.schraeg, "treibt": [round(v, 1) for v in self.treibt], "schranke": self.schranke, "kam": self.kam}

    def worte(self) -> str:
        """Für Claude: Was fand er heraus?"""
        aus = [t.worte() for t in self.tasten.values() if t.sicher]
        if self.maus:
            aus.append("die Figur folgt der Maus" + ("" if self.maus[0] > 0.3 and self.maus[1] > 0.3 else " nur waagrecht" if self.maus[0] > 0.3 else " nur senkrecht"))
        return "; ".join(aus)

    # -- sehen --
    def sieh(self) -> bool:
        """Ein neues Bild: Wo ist die Figur, wo zieht alles hin? False: keine Figur zu sehen."""
        L, b = self.lauf, self.boden
        if self.t is not None and (rest := L._bild_um + TAKT_S - b.uhr()) > 0:
            L._schlafe(rest)
        L._bild = None
        bild = L._stueck(self.feld)
        um = (L._bild_um + L._bild_bis) / 2
        self._lass_getipptes()
        self.H, self.B = bild.shape[:2]
        with L._messe("finden"):
            da = self.augen.sieh(bild)
            klein = bild[::6, ::6].astype(np.int16)
            anders = self.klein is None or klein.shape != self.klein.shape or int((np.abs(klein - self.klein).max(axis=2) > 24).sum()) > 0
            self.klein = klein
            if not self.kleine or um - self.kleine[-1][0] > 0.15:
                self.kleine.append((um, klein))
            self.still_seit = None if anders else self.still_seit if self.still_seit is not None else um
            self._figur([z for z in da if z[0] == "ich"], um)
            self._spuren([z for z in da if z[0] != "ich" and not self._an_mir(z[1])], um)
            if self.t is not None:
                self.takt = 0.9 * self.takt + 0.1 * min(max(um - self.t, 0.012), 0.2)
            self.t = um
        self.lebte = self.lebte or anders and um - self.beginn > 0.3
        if um - self._anderes_um > 0.35 and self.weg_seit is None and self.still_seit is None:
            self._anderes_um = um
            self._sieh_anderes(bild)
        if self.weg_seit is None and self.still_seit is None and self.taub_seit is None:
            self.gute.append((um, bild, self.p, self._nah(), [k for s in self.spuren for k in s.teile]))
            if um - self._daneben_um > 0.1 and self.meidet and self.lebte:
                self._daneben_um, self.nachgesehen = um, self.nachgesehen + 1
                for c, beruehrt in self._fremde(bild, self.p, self.gute[-1][4]):
                    (e := self._merke_daneben(c))[1] += 1
                    if beruehrt:
                        self._beruehrt.append((um, e))
                while self._beruehrt and um - self._beruehrt[0][0] > WEG_S:
                    self._beruehrt.pop(0)[1][3] += 1
        return self.weg_seit is None

    def _sieh_anderes(self, bild) -> None:
        """Was ist im Feld, das Claude nicht nannte? Auf seinem Bild war es vielleicht gerade nicht zu sehen (ein Ball, der schon durch war), oder es hielt es nicht für wichtig."""
        jetzt: dict = {}
        for x, y, c, g in flecke(bild):  # alle: Vierzig bunte Steine sind auffälliger als der eine Ball
            if g < 8 or any(_gleich(c, self.augen.ist.get(i, soll)) for i, (_, soll) in enumerate(self.augen.soll)) or self.p is not None and max(abs(x - self.p[0]) - self.breit / 2, abs(y - self.p[1]) - self.hoch / 2) < 4:
                continue
            k = next((k for k in (*self.anderes, *jetzt) if _gleich(k, c)), c)
            jetzt.setdefault(k, []).append((x, y, g))
        for k, orte in jetzt.items():
            if k not in self.anderes and len(self.anderes) >= 16:
                continue
            a = self.anderes.setdefault(k, {"orte": orte, "zog": []})
            a["zog"] = [*a["zog"], *(o for o in orte if all(math.hypot(o[0] - p[0], o[1] - p[1]) > 6 for p in a["orte"]))][-40:]  # wo davor nichts in dieser Farbe war
            a["orte"] = orte

    def was_sonst_da_ist(self) -> str:
        """In Worten für Claude: nur, was sich bewegt."""
        aus = []
        for k, a in sorted(self.anderes.items(), key=lambda z: -len(z[1]["zog"])):
            if len(z := a["zog"]) >= 2 and max(max(o[i] for o in z) - min(o[i] for o in z) for i in (0, 1)) > 15:
                (x0, x1), (y0, y1) = ((min(o[i] for o in z), max(o[i] for o in z)) for i in (0, 1))
                harmlos = max((e[3] for e in self.daneben if _gleich(e[0], k)), default=0)
                aus.append(f"{k} ({max(o[2] for o in z):.0f} Pixel gross, zwischen x {x0 + self.feld.x:.0f} bis {x1 + self.feld.x:.0f} und y {y0 + self.feld.y:.0f} bis {y1 + self.feld.y:.0f} im Fenster" + (f"; die Figur berührte es schon {harmlos} Mal, ohne dass etwas geschah" if harmlos > 1 else "") + ")")
        return ", ".join(aus[:4])

    def _an_mir(self, k) -> bool:
        """Liegt das ganz auf der Figur und ist kleiner als sie? Dann ist es ein Teil von ihr: ein Auge, eine Maske, ein Fenster in der Farbe eines Hindernisses."""
        if self.p is None or self.weg_seit is not None:
            return False
        rand = 3
        return abs((k[0] + k[2]) / 2 - self.p[0]) + (k[2] - k[0]) / 2 <= self.breit / 2 + rand and abs((k[1] + k[3]) / 2 - self.p[1]) + (k[3] - k[1]) / 2 <= self.hoch / 2 + rand and max(k[2] - k[0], k[3] - k[1]) < 0.8 * max(self.breit, self.hoch)

    def _nah(self) -> float:
        """Wie viel Platz ist bis zum nächsten Hindernis?"""
        return min((self._abstand(k, self.p) for s in self.spuren if s.klasse == "weg" for k in s.teile), default=999.0)

    def _bleibt_frei(self, sekunden: float, rand: float) -> bool:
        """Käme so lange nichts näher als rand, wenn sie jetzt alles losliesse? Wer eine Taste ausprobiert, weicht unterdessen nicht aus."""
        (x, y), v = self._voraus(self.boden.uhr() + self.verzug)
        aus = max((t.tau for t in self.tasten.values() if t.art == "zieht"), default=0.0)
        weg, _ = self._dinge(np.arange(0.0, sekunden, 0.05, dtype=np.float32))
        x, y = x + v[0] * aus, y + v[1] * aus
        nah = np.max([weg[..., 0] - x - self.breit / 2, x - self.breit / 2 - weg[..., 2], weg[..., 1] - y - self.hoch / 2, y - self.hoch / 2 - weg[..., 3]], axis=0)
        return not nah.size or float(nah.min()) > rand

    def _fremde(self, bild, p, bekannt) -> list[tuple[tuple, bool]]:
        """[(Farbe, berührt sie es?)] von Dingen gleich neben der Figur, die er nicht kennt. Ein Ding hat eine Fläche: Der weiche Rand eines Hindernisses oder der Figur selbst ist eine Mischung zweier Farben und keines, und was an einem bekannten Ding klebt
        oder in der Figur sitzt (ein Fenster, ein Rad), gehört dazu. bekannt: die Kästen von Zielen und Hindernissen in diesem Bild."""
        r = max(self.breit, self.hoch) / 2 + 14
        o, l = max(int(p[1] - r), 0), max(int(p[0] - r), 0)
        teil = bild[o:int(p[1] + r) + 1, l:int(p[0] + r) + 1].astype(np.int16)
        if min(teil.shape[:2]) < 5:
            return []
        fremd = np.abs(teil - np.array(haeufigste(bild)[0], np.int16)).max(axis=2) > 48
        for i, (_, c) in enumerate(self.augen.soll):
            fremd &= np.abs(teil - np.array(self.augen.ist.get(i, c), np.int16)).max(axis=2) > 56
        kern = fremd[1:-1, 1:-1] & fremd[2:, 1:-1] & fremd[:-2, 1:-1] & fremd[1:-1, 2:] & fremd[1:-1, :-2]
        aus, (ys, xs) = [], np.nonzero(kern)
        for a, b, c, d in _gruppen(kern, ys, xs) if len(ys) >= 8 else ():
            k = l + c, o + a, l + d + 2, o + b + 2
            mx, my = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
            if abs(mx - p[0]) < self.breit / 2 and abs(my - p[1]) < self.hoch / 2 or any(k[0] < z[2] + 3 and k[2] > z[0] - 3 and k[1] < z[3] + 3 and k[3] > z[1] - 3 for z in bekannt):
                continue
            da = teil[1:-1, 1:-1][a:b, c:d][kern[a:b, c:d]]
            farbe = np.median(da, axis=0)
            if len(da) >= 8 and (np.abs(da - farbe).max(axis=1) <= 32).mean() > 0.6:
                aus.append((tuple(int(v) for v in farbe), abs(mx - p[0]) < (self.breit + k[2] - k[0]) / 2 + 2 and abs(my - p[1]) < (self.hoch + k[3] - k[1]) / 2 + 2))
        return aus[:6]

    def _merke_daneben(self, c) -> list:
        """Der Eintrag für diese Farbe."""
        if (e := next((e for e in self.daneben if _gleich(e[0], c)), None)) is None:
            self.daneben = [*self.daneben, e := [c, 0, 0, 0]][-24:]
        return e

    def _sonst_daneben(self, e: list) -> float:
        """Wie oft ist so etwas neben ihr, wenn nichts geschieht? Vorsichtig geschätzt, solange er erst wenige Male nachsah."""
        return (e[1] + 1) / (self.nachgesehen + 2)

    def _figur(self, da: list, um: float) -> None:
        """Von allem in ihrer Farbe das, was dort liegt, wo sie jetzt sein muss."""
        if not da:
            self.weg_seit = self.weg_seit if self.weg_seit is not None else um
            return
        mitte = lambda k: ((k[0] + k[2]) / 2, (k[1] + k[3]) / 2)  # noqa: E731
        if self.p is None:
            k = da[0][1]
        else:
            soll = self._voraus(um)[0] if self.gelernt else self.p
            gross = [z for z in da if z[3] >= 0.25 * da[0][3]] or da
            k = min((z[1] for z in gross), key=lambda k: math.hypot(mitte(k)[0] - soll[0], mitte(k)[1] - soll[1]))
            if math.hypot(mitte(k)[0] - soll[0], mitte(k)[1] - soll[1]) > 0.3 * max(self.B, self.H) and self.weg_seit is None:  # so weit springt sie nicht: Etwas liegt darüber
                self.weg_seit = um
                return
        x, y = mitte(k)
        if self.p is not None and self.t is not None and um > self.t:
            dt = um - self.t
            mess = ((x - self.p[0]) / dt, (y - self.p[1]) / dt)
            if self.gelernt:
                (vx, vy), (wx, wy) = self._voraus(um)
                ex, ey = x - vx, y - vy
                self.v = (wx + 0.35 * ex / dt, wy + 0.35 * ey / dt) if math.hypot(ex, ey) < 25 else mess
                self._pruefe_tasten(mess, dt, um, x, y)
            else:
                self.v = mess
        self.p, self.weg_seit, self.je_da = (x, y), None, True
        self._pruefe_schritt(um)
        br, h = k[2] - k[0], k[3] - k[1]
        self.breit, self.hoch = (br, h) if not self.breit else (max(0.9 * self.breit, br), max(0.9 * self.hoch, h))  # ein Stück davon ist manchmal verdeckt
        self.war.append((um, x, y))
        if self.gelernt and not self.faellt and um - self._angepasst > 0.8 and len(self.war) > 20:
            self._angepasst = um
            self._passe_an(um)

    def _spuren(self, da: list, um: float) -> None:
        frei, neu = list(self.spuren), []
        typisch = {}
        for klasse in ("hin", "weg"):
            v = [s.v for s in self.spuren if s.klasse == klasse and not s.neu and len(s.war) > 2]
            typisch[klasse] = tuple(sorted(c)[len(c) // 2] for c in zip(*v)) if len(v) >= 2 else None
        paare = sorted(((math.hypot((z[1][0] + z[1][2]) / 2 - (d := s.dort(um))[0], (z[1][1] + z[1][3]) / 2 - d[1]), i, k) for i, z in enumerate(da) for k, s in enumerate(frei) if s.klasse == z[0]), key=lambda p: p[0])
        vergeben, genommen = {}, set()
        for weit, i, k in paare:
            s, z = frei[k], da[i]
            gross = max(z[1][2] - z[1][0], z[1][3] - z[1][1])
            if i in vergeben or k in genommen or weit > (22 + 0.4 * gross if not s.neu else 45 + 0.5 * gross):
                continue
            vergeben[i] = s
            genommen.add(k)
        for i, z in enumerate(da):
            if (s := vergeben.get(i)) is not None:
                war = s.v
                s.sah(um, z[1], z[2], self.B, self.H)
                for a, weit in ((0, self.B), (1, self.H)):
                    if war[a] * s.v[a] < -400 and (z[1][a] < 25 and war[a] < 0 or z[1][a + 2] > weit - 25 and war[a] > 0):
                        self.prallt.setdefault((s.klasse, a if war[a] < 0 else a + 2), [0, 0])[0] += 1
            else:
                s = Spur(z[0], um, z[1], z[2], typisch[z[0]])
            neu.append(s)
        for k, s in enumerate(frei):
            if k in genommen:
                continue
            x, y = s.dort(um)
            dx, dy = x - (s.kasten[0] + s.kasten[2]) / 2, y - (s.kasten[1] + s.kasten[3]) / 2  # so weit kam es seither
            if s.klasse == "hin" and self.p is not None and self._abstand((s.kasten[0] + dx, s.kasten[1] + dy, s.kasten[2] + dx, s.kasten[3] + dy), self._voraus(um)[0] if self.gelernt else self.p) < 14 + 0.05 * math.hypot(*self.v):
                self.gesammelt += 1
            elif not (12 < x < self.B - 12 and 12 < y < self.H - 12):
                self.prallt.setdefault((s.klasse, min((x, 0), (y, 1), (self.B - x, 2), (self.H - y, 3))[1]), [0, 0])[1] += 1
            elif um - s.war[-1][0] < 0.12:  # kurz verdeckt oder mit einem anderen verschmolzen
                neu.append(s)
        for s in neu:  # ein Ziel, das nach der Berührung weiterlebt: ein Ball, den sie zurückspielt
            if s.klasse == "hin" and self.p is not None:
                if (weit := self._abstand(s.kasten, self.p)) < 4:
                    s.beruehrt = True
                elif s.beruehrt and weit > 15:
                    s.beruehrt, self.gesammelt = False, self.gesammelt + 1
        self.spuren = neu
        self.regt_sich = self.regt_sich or any(math.hypot(*s.v) > 20 and len(s.war) > 2 for s in neu)
        self._lass_liegen(um)

    def _lass_liegen(self, um: float) -> None:
        """Ein Ziel, das sich nicht rührt und das er nicht bekommt (ein Bildchen neben der Punktzahl, eine Münze hinter einer Wand), hält ihn nicht ewig fest: Nach ein paar Sekunden nimmt er sich zuerst die anderen vor."""
        still = [s for s in self.spuren if s.klasse == "hin" and um > s.egal_bis and math.hypot(*s.v) < 15]
        if self.p is None or not still or not self.gelernt:
            self._naechstes = None
            return
        s = min(still, key=lambda s: self._abstand(s.kasten, self.p))
        if self._naechstes is None or self._naechstes[0] is not s:
            self._naechstes = s, um, self._abstand(s.kasten, self.p)
        elif um - self._naechstes[1] > LIEGEN_S + 1.5 * max(self._naechstes[2], 0) / max(self._tempo(), 60.0):
            s.egal_bis, self._naechstes = um + 3 * LIEGEN_S, None

    def _abstand(self, k, p) -> float:
        return max(k[0] - p[0] - self.breit / 2, p[0] - self.breit / 2 - k[2], k[1] - p[1] - self.hoch / 2, p[1] - self.hoch / 2 - k[3])

    # -- wie sie sich bewegt --
    def _unten(self, um: float) -> frozenset:
        """Welche Tasten wirkten in dem Augenblick, der um diese Zeit zu sehen war?"""
        for wann, was in reversed(self.verlauf):
            if wann + self.verzug <= um:
                return was
        return frozenset()

    def _hat(self, art: str) -> bool:
        return any(x.art == art for x in self.tasten.values())

    def _gleitet(self) -> float:
        """So lange dauert ein Schritt, bis sie drüben ist."""
        return max((x.tau for x in self.tasten.values() if x.art == "schritt"), default=0.0)

    def _kraft(self, namen) -> tuple[float, float, float]:
        t = [self.tasten[n] for n in namen if n in self.tasten and self.tasten[n].art == "zieht"]
        tau = max((x.tau for x in self.tasten.values() if x.art == "zieht"), default=0.004)
        x, y = self._schraeg(sum(x.x for x in t), sum(x.y for x in t) + self.faellt * tau)
        return x + self.treibt[0], y + self.treibt[1], tau

    def _schraeg(self, x: float, y: float) -> tuple[float, float]:
        return (x * self.schraeg, y * self.schraeg) if x and y and not self.faellt else (x, y)

    def _voraus(self, um: float, p=None, v=None, ab: float | None = None) -> tuple[tuple[float, float], tuple[float, float]]:
        """Ort und Tempo der Figur zu einer späteren Zeit, mit allem, was er schon gedrückt hat, auch wenn man es noch nicht sieht."""
        (x, y), (vx, vy), t = p or self.p, v or self.v, self.t if ab is None else ab
        stoss, lenkt = next((k for k in self.tasten.values() if k.art == "stoss"), None), self._hat("richtung")
        while t < um - 1e-4:
            dt = min(0.02, um - t)
            ux, uy, tau = self._kraft(self._unten(t))
            if lenkt:
                gedrueckt = next((n for wann, n in reversed(self.getippt) if self.t - 0.12 < wann + self.verzug <= t and n in self.tasten), None)  # was schon länger her ist, sieht er ihr an
                ux, uy = (self.tasten[gedrueckt].x, self.tasten[gedrueckt].y) if gedrueckt else (vx, vy)
            e = math.exp(-dt / tau)
            nx, ny = ux + (vx - ux) * e, uy + (vy - uy) * e
            if stoss is not None:
                ny = vy + self.faellt * dt
                if any(t <= wann + self.verzug < t + dt for wann, n in self.getippt if n in self.tasten and self.tasten[n].art == "stoss"):
                    ny = stoss.y
            for wann, n in self.getippt:
                if n in self.tasten and self.tasten[n].art == "schritt" and (teil := (min(t + dt, wann + self.verzug + self.tasten[n].tau) - max(t, wann + self.verzug)) / self.tasten[n].tau) > 0:
                    x, y = x + self.tasten[n].x * teil, y + self.tasten[n].y * teil
            x, y, vx, vy = x + (vx + nx) / 2 * dt if tau > 0.02 else x + nx * dt, y + (vy + ny) / 2 * dt if tau > 0.02 or stoss is not None else y + ny * dt, nx, ny
            if self.boden_y is not None and y >= self.boden_y:
                y, vy = self.boden_y, min(vy, 0.0)
            t += dt
        if self.maus is not None and self._maus_ort is not None:
            x, y = self._zur_maus(p or self.p, self._maus_ort, um - (self.t if ab is None else ab))
        return (min(max(x, self.breit / 2), self.B - self.breit / 2), min(max(y, self.hoch / 2), self.H - self.hoch / 2)), (vx, vy)

    def _zur_maus(self, p, ziel, dauer: float) -> tuple[float, float]:
        zx, zy = ziel[0] if self.maus[0] > 0.3 else p[0], ziel[1] if self.maus[1] > 0.3 else p[1]
        weit = math.hypot(zx - p[0], zy - p[1])
        teil = min(1.0, self.maus[2] * max(dauer, 0.0) / weit) if weit > 1 else 1.0
        return p[0] + (zx - p[0]) * teil, p[1] + (zy - p[1]) * teil

    def _pruefe_schritt(self, um: float) -> None:
        """Tippte er sie an, und sie blieb stehen, obwohl das Feld noch ein Stück weitergeht? Dann ist hier die äusserste Spur, und dort hinaus weicht er nicht aus."""
        k = self.kam or [1e9, 1e9, -1e9, -1e9]
        self.kam = [min(k[0], self.p[0]), min(k[1], self.p[1]), max(k[2], self.p[0]), max(k[3], self.p[1])]
        if self._schritt_ab is None:
            return
        wann, n, davor = self._schritt_ab
        x = self.tasten.get(n)
        if x is not None and um < wann + self.verzug + x.tau + 0.08:
            return
        self._schritt_ab = None
        if x is None or x.art != "schritt":
            return
        a = 0 if abs(x.x) > abs(x.y) else 1
        schritt = (x.x, x.y)[a]
        kam, i, rest = (self.p[a] - davor[a]) / schritt, a if schritt < 0 else a + 2, (self.p[a] if schritt < 0 else (self.B, self.H)[a] - self.p[a])
        if abs(kam) < 0.25 and rest < 1.7 * abs(schritt) and self._nah() > 4:
            self.schranke[i] = self.p[a]
        self.stimmt = self.stimmt[0] + (kam > 0.7), self.stimmt[1] + (abs(kam) < 0.25 and rest >= 1.7 * abs(schritt))
        if kam > 0.7 and (self.p[a] < self.schranke[i] - 9 if schritt < 0 else self.p[a] > self.schranke[i] + 9):
            self.schranke[i] = -1e9 if schritt < 0 else 1e9

    def _pruefe_tasten(self, mess, dt: float, um: float, x: float, y: float) -> None:
        """Im Spiel weiterlernen: Zieht sie so schnell wie gedacht? Gar nicht mehr, obwohl Platz ist: Dann hört sie nicht mehr."""
        namen = self._unten(um - dt / 2)
        if namen != self._unten(um) or namen != self._unten(um - dt) or not namen:
            return
        ux, uy, tau = self._kraft(namen)
        soll = math.hypot(ux, uy)
        if soll < 30 or self.faellt:
            return
        am_rand = ux < 0 and x < self.breit / 2 + 6 or ux > 0 and x > self.B - self.breit / 2 - 6 or uy < 0 and y < self.hoch / 2 + 6 or uy > 0 and y > self.H - self.hoch / 2 - 6
        ist = (mess[0] * ux + mess[1] * uy) / soll
        self.stimmt = self.stimmt[0] + (ist > 0.5 * soll), self.stimmt[1] + (ist <= 0.3 * soll and not am_rand)
        if ist > 0.3 * soll:
            self.taub_seit = None
            if len(namen) == 1 and tau < 0.05 and 0.4 * soll < ist < 2.5 * soll and (t := self.tasten.get(next(iter(namen)))) is not None:
                t.x, t.y, t.sicher = 0.88 * t.x + 0.12 * mess[0], 0.88 * t.y + 0.12 * mess[1], True
        elif not am_rand and tau < 0.3 and self._nah() > 8:  # an einer Wand steht sie an
            self.taub_seit = self.taub_seit if self.taub_seit is not None else um - dt

    def _passe_an(self, um: float) -> None:
        """Aus den letzten anderthalb Sekunden Spiel: Wie schnell zieht jede Taste, und wie viel Schwung hat sie? Beim Ausprobieren waren es nur ein paar Bilder."""
        war = np.array([w for w in self.war if um - w[0] < 1.6])
        if len(war) < 15 or any(x.art != "zieht" for x in self.tasten.values()):
            return
        s, schritt = war[:, 0] - war[0, 0], 0.01
        fein = np.arange(0.0, s[-1] + schritt, schritt)
        davor = [self._unten(war[0, 0] + z) for z in fein]
        achsen = [{n: 1 if (x.x, x.y)[a] > 0 else -1 for n, x in self.tasten.items() if abs((x.x, x.y)[a]) > abs((x.x, x.y)[1 - a])} for a in (0, 1)]
        ein = np.array([[sum(m.get(n, 0) for n in d) for d in davor] for m in achsen], float)
        beide = (ein != 0).all(axis=0)
        for a, rand, bis in ((0, self.breit / 2, self.B), (1, self.hoch / 2, self.H)):
            meine, ort = achsen[a], war[:, 1 + a]
            if not meine or (ein[a] != 0).mean() < 0.15 or ort.min() < rand + 5 or ort.max() > bis - rand - 5:  # am Rand zieht sie nicht frei
                continue
            if beide.mean() > 0.1 and ((ein[a] != 0) & ~beide).mean() < 0.12:  # fast nur schräg: Ob das schräge Tempo auch das gerade ist, lässt sich daran nicht sehen
                continue
            eine = self.tasten[next(iter(meine))]
            jetzt = abs((eine.x, eine.y)[a]), eine.tau, self.schraeg
            beste, ohne = None, 1e9  # ohne: wie gut es sich erklären lässt, wenn die Tasten gar nichts tun
            for schraeg in (1.0, 0.707) if beide.mean() > 0.1 else (self.schraeg,):  # manches Spiel zieht schräg nicht schneller
                kraft = np.where(beide, ein[a] * schraeg, ein[a])
                v, weg, spur, aus = np.zeros(len(TAUS)), np.zeros(len(TAUS)), np.empty((len(fein), len(TAUS))), np.exp(-schritt / TAUS)
                for i, e in enumerate(kraft):
                    spur[i] = weg
                    neu = e + (v - e) * aus
                    weg, v = weg + (e * schritt - TAUS * (neu - v)), neu
                for k, tau in enumerate(TAUS):
                    lauf, folgt = tau * (1 - np.exp(-s / tau)), np.interp(s, fein, spur[:, k])
                    treibt = s - lauf  # der Weg, den eine stete Strömung von 1 bewirkt
                    m = np.stack([np.ones_like(s), lauf], axis=1)
                    ohne = min(ohne, float(((ort - m @ np.linalg.lstsq(m, ort, rcond=None)[0]) ** 2).mean()) ** 0.5)
                    if schraeg == jetzt[2] and abs(tau - jetzt[1]) < 0.002:  # was er bisher annimmt: erklärt es den Weg?
                        rest = ort - jetzt[0] * folgt - self.treibt[a] * treibt
                        bisher = float(((rest - m @ np.linalg.lstsq(m, rest, rcond=None)[0]) ** 2).mean()) ** 0.5
                        if bisher < 2.5:
                            break
                    for m, mal in ((np.stack([np.ones_like(s), lauf, folgt], axis=1), 1.0), (np.stack([np.ones_like(s), lauf, folgt, treibt], axis=1), 1.5)):  # mit Strömung nur, wenn es klar besser passt
                        loes = np.linalg.lstsq(m, ort, rcond=None)[0]
                        fehler = float(((ort - m @ loes) ** 2).mean()) ** 0.5
                        if loes[2] > 25 and (beste is None or fehler * mal < beste[4]):
                            beste = fehler, float(loes[2]), float(tau), schraeg, fehler * mal, float(loes[3]) if len(loes) > 3 and abs(loes[3]) < 400 else 0.0
                else:
                    continue
                break
            else:
                if ohne < 2.5 and (ein[a] != 0).mean() > 0.3 and self._nah() > 8:
                    self.taub_seit = um - TAUB_S - 0.01  # er drückte oft, und sie zog, als hätte er nichts getan
                elif beste is not None and beste[0] < 2.5:
                    self.schraeg, self.treibt[a] = beste[3], beste[5]
                    for n in meine:
                        x = self.tasten[n]
                        mal = beste[1] / max(abs((x.x, x.y)[a]), 1.0)
                        x.x, x.y, x.tau = x.x * mal, x.y * mal, beste[2]

    # -- drücken --
    def _halte(self, namen) -> None:
        """Genau diese Tasten sind unten."""
        L, soll = self.lauf, frozenset(namen)
        if self.boden.spricht():  # er redet mit gehaltener Taste: Finger weg, bis er fertig ist
            soll = frozenset()
        war = frozenset(L.unten) - self.getippt_unten.keys()
        for k in war - soll:
            L._hoch(k)
        for n in soll - war:
            kombi, _ = L._taste_ok(n, halten=True)
            L._merke_griff(f"taste {kombi}")
            L._drueck(kombi)
            self._zaehle(f"taste {kombi}")
        if soll != war:
            self.verlauf.append((self.boden.uhr(), soll))

    def _tippe(self, name: str) -> None:
        """Einmal antippen; klick: in die Mitte des Felds. Los lässt er mit dem nächsten Bild: Manches Spiel sieht nur nach, was gerade unten ist, und das nicht öfter, als es zeichnet."""
        L = self.lauf
        um = self.boden.uhr()
        if name == "klick":
            x, y = self.feld.mitte()
            n, L.nur_flaeche = L.bogen.klicks, True  # steht dort inzwischen ein Knopf, klickt er nicht: Ob es der richtige ist, weiss er nicht
            try:
                L._klicke(x / L.fx + L.ux, y / L.fy + L.uy, None, "left_click", "klick")
            finally:
                L.nur_flaeche = False
            L.bogen.gesteuert += L.bogen.klicks - n
        else:
            kombi, _ = L._taste_ok(name)
            L._hoch(kombi)
            L._merke_griff(f"taste {kombi}")
            um = self.boden.uhr()
            if self.p is not None and name in self.tasten and self.tasten[name].art == "schritt" and (self._schritt_ab is None or self._schritt_ab[1] != name):
                self._schritt_ab = um, name, self._voraus(um + self.verzug)[0]
            L._drueck(kombi)
            self.getippt_unten[kombi] = um
            self._zaehle(f"taste {kombi}")
        self.getippt.append((um, name))

    def _lass_getipptes(self) -> None:
        for k, um in list(self.getippt_unten.items()):
            if self.boden.uhr() - um > 0.02:
                del self.getippt_unten[k]
                self.lauf._hoch(k)

    def _zaehle(self, art: str) -> None:
        L = self.lauf
        L.bogen.haende += 1
        L.bogen.gesteuert += 1
        L._hand_um = self.boden.uhr()
        ja, nein = L.bogen.gelenkt.get(art, (0, 0))
        L.bogen.gelenkt[art] = ja + 1, nein

    def _zeige_maus(self, x: float, y: float) -> None:
        L = self.lauf
        self._maus_ort = (min(max(x, 2), self.B - 3), min(max(y, 2), self.H - 3))
        self._maus_um = self.boden.uhr()
        self.boden.bewege(*L._am_schirm(self.feld.x + self._maus_ort[0], self.feld.y + self._maus_ort[1]))
        self._zaehle("maus")

    # -- herausfinden, was hier lenkt --
    def vergiss(self) -> None:
        self._halte([])
        self.tasten.clear()
        self.maus, self.faellt, self.boden_y, self.sonst, self.gelernt, self.taub_seit, self._fehlt, self.schraeg, self.treibt = None, 0.0, None, [], False, None, [], 1.0, [0.0, 0.0]
        self.stimmt = 0, 0

    def lerne(self) -> bool | None:
        """Eine Taste nach der anderen, kurz: Was tut sie mit der Figur? True: Damit lässt sich lenken. False: Sie hört auf nichts. None: Die Partie ging dabei zu Ende, also nochmals."""
        if self._im_textfeld():  # dort würde er schreiben statt lenken
            self._tippe("klick")
            self._schau(0.15)
            if self._im_textfeld():
                raise Angehalten("wirkungslos", "Der Cursor steht in einem Textfeld, darum drückte er keine Taste. Zuerst ins Spiel klicken")
        aussen = self._aussen()
        try:
            self._lerne()
        except _Vorbei:
            if not self.tasten or self.faellt:
                self.vergiss()
                return None
            familie = WASD.values() if next(iter(self.tasten)) in WASD.values() else WASD  # eine Richtung weiss er schon: Die andere holt er in der nächsten Partie nach
            self._fehlt, self.gelernt, self.konnte, self.gelernt_um = [n for n in familie if n not in self.tasten], True, True, self.boden.uhr()
            return None
        if aussen is not None and self.tasten and (danach := self._aussen()) is not None and danach.shape == aussen.shape and float((np.abs(danach - aussen).max(axis=2) > 24).mean()) > 0.15:
            raise Angehalten("wirkungslos", f"Diese Tasten rollen die ganze Seite, nicht nur die Figur ({', '.join(self.tasten)}). Zuerst ins Spiel klicken, oder mit angeben, womit man lenkt")
        self.gelernt, self.taub_seit = bool(self.tasten or self.maus), None
        self.konnte, self.gelernt_um = self.konnte or self.gelernt, self.boden.uhr()
        return self.gelernt

    def _im_textfeld(self) -> bool:
        return self.lauf.fokus(frisch=True).typ in TEXTFELD

    def _aussen(self):
        """Was neben dem Feld steht, grob; None, wenn das Feld fast das ganze Fenster ist."""
        L, f = self.lauf, self.feld
        if f.b * f.h > 0.9 * L.fenster.breite * L.fenster.hoehe:
            return None
        L._bild = None
        bild = L._hinsehen(ganz=True)[0]
        L._bild = None
        maske = np.ones(bild.shape[:2], bool)
        maske[max(int(f.y) - 4, 0):int(f.y + f.h) + 4, max(int(f.x) - 4, 0):int(f.x + f.b) + 4] = False
        return np.where(maske[::6, ::6, None], bild[::6, ::6], 0).astype(np.int16)

    def _lerne(self) -> None:
        """Weiss er nicht, welche Tasten es sind: zuerst die Pfeile, dann WASD, dann die Leertaste, ein Klick, die Maus."""
        tasten = [n for n in self.mit if n not in ("maus", "klick")]
        self._schau(0.12)
        if math.hypot(*self.v) > 40:
            self._schau(0.18)
            if self._zieht_selbst():
                self.selbst = True
                quer = [n for n in self._sicherste([k for k in WOHIN if k in tasten] or list(WASD)) if abs(WOHIN[n][0] * self.v[0] + WOHIN[n][1] * self.v[1]) < 0.4 * math.hypot(*self.v)]  # quer dazu zeigt es sich am deutlichsten; umkehren darf man in manchem Spiel nicht
                for n in quer[:1] if tasten else [k for n in quer[:1] for k in (n, WASD[n])]:
                    if (x := self._probe([n])) is not None and x.art == "richtung":
                        self.tasten[n] = x
                        return self._alle_richtungen(n)
        if tasten:
            for n in self._sicherste(tasten):
                if (g := GEGEN.get(n)) in tasten and g in self.tasten and self.tasten[g].art != "stoss":  # das Gegenteil der anderen: Ob es stimmt, zeigt sich beim Lenken
                    self._gegenteil(g)
                elif (x := self._probe([n])) is not None:
                    self.tasten[n] = x
                    if x.art == "richtung":
                        return self._alle_richtungen(n)
            for n in tasten:  # stand sie dorthin gerade am Rand an: Das Gegenteil versteht sich trotzdem
                if n not in self.tasten and (g := GEGEN.get(n)) in self.tasten and self.tasten[g].art in ("zieht", "schritt"):
                    self._gegenteil(g)
        elif not self.mit:
            wasd, x = None, None
            for n in () if self.v[1] > 50 else self._sicherste(["right", "left", "down", "up"])[:2]:  # waagrecht und senkrecht je eine; das Gegenteil versteht sich
                for familie in (False, True) if wasd is None else (wasd,):
                    name = WASD[n] if familie else n
                    if (x := self._probe([name])) is not None or self.faellt:
                        break
                if x is None:
                    if self.faellt:
                        break
                    continue
                wasd, self.tasten[name] = familie, x
                if x.art == "richtung":
                    return self._alle_richtungen(name)
                if x.art == "stoss":
                    break
                self._gegenteil(name)
            if self.tasten and not self.faellt:
                self._fehlt = [n for n in (WASD.values() if wasd else WASD) if n not in self.tasten]
            if not self.tasten and (x := self._probe(["space", "up", "w"])) is not None:
                self.tasten["space"], self.sonst = x, ["up", "w"]  # welche davon es war, zeigt sich gleich: Tut die eine nichts, ist es die nächste
        if not self.tasten and (not self.mit or "maus" in self.mit) and not (self.faellt or self.v[1] > 50):  # vor dem Klick: Auch ein Klick bringt die Maus an einen Ort, und die Figur zöge ihr nach
            self._probe_maus()
        if not self.tasten and self.maus is None and (not self.mit or "klick" in self.mit) and (x := self._probe(["klick"])) is not None:
            self.tasten["klick"] = x
        if not self.tasten and self.maus is None and (not self.mit or "maus" in self.mit):
            self._probe_maus()

    def _hole_nach(self) -> None:
        """Lenkt sie bisher nur waagrecht oder nur senkrecht, versucht er die andere Richtung noch ein paar Mal, abwechselnd hin und zurück (vielleicht stand sie am Rand an), dann glaubt er es."""
        n = self._sicherste(self._fehlt)[0]
        self._fehlt_mal, self._fehlt_um = self._fehlt_mal + 1, self.boden.uhr()
        rest = [k for k in self._fehlt if k != n] if self._fehlt_mal % 2 else [k for k in GEGEN if k in (n, GEGEN[n])]
        self._fehlt = []
        try:
            if self.zuletzt_tat:  # zuerst loslassen und das abwarten, sonst hält er ihr Stehenbleiben für die Antwort
                self._halte([])
                self._schau(self.verzug + 0.05)
            if (x := self._probe([n])) is not None and x.art == "richtung":
                self.tasten[n] = x
                self._alle_richtungen(n)
            elif x is not None and x.art != "stoss" and not self.faellt:
                self.tasten[n] = x
                self._gegenteil(n)
            elif self._fehlt_mal < 4:
                self._fehlt = rest
            self.faellt = 0.0
        except _Vorbei:
            pass

    def _gegenteil(self, n: str) -> None:
        x = self.tasten[n]
        if x.art == "zieht" and self.faellt:  # ein Schub gegen das Fallen hat keines
            return
        self.tasten[GEGEN[n]] = Taste(GEGEN[n], x.art, -x.x, -x.y, x.tau, sicher=False)

    def _sicherste(self, namen: list) -> list:
        """Zuerst dorthin, wo nichts im Weg ist, und waagrecht und senkrecht abwechselnd."""
        if self.p is None or not all(n in WOHIN for n in namen):
            return namen

        def eng(n: str) -> float:
            q = self.p[0] + 60 * WOHIN[n][0], self.p[1] + 60 * WOHIN[n][1]
            wand = min(q[0] + 40 * WOHIN[n][0], q[1] + 40 * WOHIN[n][1], self.B - q[0] - 40 * WOHIN[n][0], self.H - q[1] - 40 * WOHIN[n][1])
            return max((200 - self._abstand(s.kasten, q) for s in self.spuren if s.klasse == "weg"), default=0) + (100 if wand < 20 else 0)
        waag, senk = sorted((n for n in namen if WOHIN[n][0]), key=eng), sorted((n for n in namen if WOHIN[n][1]), key=eng)
        return [x for paar in zip(waag, senk) for x in paar] + waag[len(senk):] + senk[len(waag):]

    def _schau(self, dauer: float) -> bool:
        """Nur zusehen."""
        bis, da = self.boden.uhr() + dauer, False
        while self.boden.uhr() < bis:
            da = self.sieh()
        return da

    def _probe(self, namen: list) -> Taste | None:
        """Diese Tasten kurz halten (oder klicken) und hinsehen, was die Figur danach anders macht als von selbst. Ein Schritt muss sich wiederholen: Blieb sie stehen, weil die Partie aus war, sähe es gleich aus."""
        x = self._probe_einmal(namen)
        verkehrt = lambda x: x is not None and x.art == "zieht" and namen[0] in WOHIN and x.x * WOHIN[namen[0]][0] + x.y * WOHIN[namen[0]][1] < 0  # noqa: E731  links hiesse hier rechts: Das gibt es, aber eher war es noch die Bewegung von davor
        if verkehrt(x) and not verkehrt(y := self._probe_einmal(namen)):
            x = y
        if x is not None and x.art == "schritt":
            if (y := self._probe_einmal(namen)) is None:
                raise _Vorbei
            if y.art != "schritt" or math.hypot(x.x - y.x, x.y - y.y) > 0.3 * math.hypot(x.x, x.y):
                return y
            x.tau = max(x.tau, y.tau)
        return x

    def _beruhige(self) -> None:
        """Gleitet sie noch von der letzten Probe her, wartet er, bis sie ruht oder gleichmässig zieht: Sonst hält er das Ausgleiten für die Antwort auf die nächste Taste. Nicht, wenn etwas auf sie zukommt oder sie immer schneller wird (sie fällt)."""
        bis = self.boden.uhr() + 1.5
        while self.boden.uhr() < bis and self.p is not None and self._nah() > 45:
            kurz = max(0.11, 2.2 * self.takt)
            neu, alt = [w for w in self.war if self.t - w[0] < kurz], [w for w in self.war if kurz <= self.t - w[0] < 2.2 * kurz]
            if len(neu) > 1 and len(alt) > 1:
                (ax, ay), (bx, by) = (((r[-1][1] - r[0][1]) / (r[-1][0] - r[0][0]), (r[-1][2] - r[0][2]) / (r[-1][0] - r[0][0])) for r in (alt, neu))
                if math.hypot(bx, by) < 20 or math.hypot(bx - ax, by - ay) < 12 or math.hypot(bx, by) > math.hypot(ax, ay) + 12:
                    return
            self.sieh()

    def _probe_einmal(self, namen: list) -> Taste | None:
        b = self.boden
        if namen == ["klick"]:  # zuerst nur hinfahren: Was die Figur danach tut, tut der Klick und nicht die Maus
            b.bewege(*self.lauf._am_schirm(*self.feld.mitte()))
            self._schau(0.1)
        self._beruhige()
        if self.p is None or len(self.war) < 2 or self.t - self.war[-1][0] > 0.1:
            self._schau(0.1)
        if self.p is None or self.weg_seit is not None and b.uhr() - self.weg_seit > 0.3:
            raise _Vorbei
        alt = [w for w in self.war if self.t - w[0] < 0.12]
        t0, x0, y0 = self.war[-1]
        vx, vy = ((x0 - alt[0][1]) / (t0 - alt[0][0]), (y0 - alt[0][2]) / (t0 - alt[0][0])) if len(alt) > 1 and t0 > alt[0][0] else (0.0, 0.0)
        halten, reihe, sah, dauer, gipfel = namen != ["klick"], [], None, None, 0.0
        lang, bis, nach = max(PROBE_S, 2.6 * self.takt), max(PROBE_MAX_S, 0.08 + 3.5 * self.takt), max(NACH_S, 2.6 * self.takt)  # kommen die Bilder langsam, braucht es mehr Zeit für ebenso viele
        if halten:
            self._halte(namen)
            ab = self.verlauf[-1][0]
        else:
            self._tippe("klick")
            ab = self.getippt[-1][0]
        while True:
            if not self.sieh() and b.uhr() - self.weg_seit > bis:
                raise _Vorbei
            um, x, y = self.war[-1]
            if um > ab and (not reihe or um > reihe[-1][0]):
                reihe.append((um, x - x0 - vx * (um - t0), y - y0 - vy * (um - t0)))
                gipfel = min(gipfel, reihe[-1][2])
            seit = b.uhr() - ab
            if sah is None and reihe and math.hypot(*reihe[-1][1:]) >= ZEIGT_PX:
                sah = seit
            if halten and dauer is None and (seit > bis if sah is None else seit > sah + lang):
                self._halte([])
                dauer = self.verlauf[-1][0] - ab
            if sah is None:
                if seit > bis:
                    break
            elif (dauer is not None or not halten) and seit > (dauer or sah) + VERZUG_S + nach:
                zuletzt = [r[2] for r in reihe if r[0] > um - 0.2]
                steigt = gipfel < -12 and max(zuletzt) - min(zuletzt) > 1.6  # sie zieht noch weiter: Schwung, oder kommt sie von selbst zurück?
                if not steigt or vy > 60 or seit > 1.1 or reihe[-1][2] > 6:
                    break
        self._halte([])
        if sah is None or len(reihe) < 3:
            if self.takt > 0.06:  # bei langsamen Bildern antwortet sie vielleicht erst jetzt: Das soll nicht als Antwort auf die nächste Taste gelten
                self._schau(2 * self.takt)
            return None
        return self._deute(namen[0], np.array(reihe) - (ab, 0, 0), dauer or self.lauf.druck_s, (vx, vy), y0)

    def _deute(self, name: str, q, dauer: float, davor, y0: float = 0.0) -> Taste | None:
        """Aus dem Weg, den sie danach zog: Welche Art erklärt ihn am besten, und mit welchem Verzug? Fällt sie dabei auch von selbst, gehört das nicht zur Taste."""
        t, xy = q[:, 0], q[:, 1:]
        klickt = name == "klick"  # ein Klick lässt sich nicht halten: Er zieht und schiebt nichts
        if (x := self._lenkt_sie(name, t, xy, dauer, davor)) is not None:
            return x
        beste, faellt = {}, davor[1] > 50
        gipfel = int(xy[:, 1].argmin())
        ruht = abs(davor[1]) < 8 and len(xy) - gipfel > 3 and xy[gipfel, 1] < -12 and abs(xy[-1, 1]) < 4 and abs(xy[-1, 1] - xy[-3, 1]) < 1.6  # sie stand still und steht wieder dort: Das ist der Boden
        if ruht:  # der Flug hört dort auf
            bis = gipfel + int((xy[gipfel:, 1] > -2).argmax())
            t, xy = t[:bis], xy[:bis]
        for verzug in np.arange(0.0, min(VERZUG_MAX_S, float(t[-1])), 0.01):
            s = np.maximum(t - verzug, 0.0)
            fall = (t if faellt else s) ** 2 / 2
            for tau in TAUS:
                f = antwort(s, dauer, tau)
                if (n := float(f @ f)) < 1e-12:
                    continue
                for rest in (xy, xy - np.outer(tau * (1 - np.exp(-t / tau)) - t, davor)) if tau >= 0.25 and math.hypot(*davor) > 20 else (xy,):  # mit Schwung läuft auch das aus, was sie davor tat
                    a = f @ rest / n
                    self._merke(beste, "zieht", float(((rest - np.outer(f, a)) ** 2).mean()), (verzug, a * tau, tau))
            for gleitet in GLEITET:  # ein Schritt: gleich weit, wie lange er auch drückt
                f = np.clip(s / gleitet, 0.0, 1.0)
                if (n := float(f @ f)) > 1e-12:
                    a = f @ xy / n
                    self._merke(beste, "schritt", float(((xy - np.outer(f, a)) ** 2).mean()), (verzug, a, gleitet))
            for art, f in (("schub", antwort(s, dauer, 4.0)), ("stoss", s)):
                if (s > 0).sum() >= 4:
                    m = np.stack([f, fall], axis=1)
                    loes, *_ = np.linalg.lstsq(m, xy[:, 1], rcond=None)
                    self._merke(beste, art, float(((xy[:, 1] - m @ loes) ** 2).mean() + (xy[:, 0] ** 2).mean()), (verzug, (0.0, float(loes[0])), float(loes[1])))
        fehler = {k: v[0] ** 0.5 for k, v in beste.items()}
        if klickt:
            fehler["zieht"] = float((xy ** 2).sum(axis=1).mean()) ** 0.5  # damit vergleicht sich der Rest: dass gar nichts geschah
            beste.pop("schub", None)
        if math.hypot(*davor) > 20 and not faellt:  # sie zog schon davor: Lief das einfach aus, war es nicht diese Taste
            weg, nichts = xy + np.outer(t, davor), 1e9
            for tau in TAUS[3:]:
                m = np.stack([np.ones_like(t), tau * (1 - np.exp(-t / tau))], axis=1)
                nichts = min(nichts, float(((weg - m @ np.linalg.lstsq(m, weg, rcond=None)[0]) ** 2).mean()) ** 0.5)
            if nichts < max(2.0, 1.25 * min(fehler.values())):
                return None
        verzug, w, gleitet = beste["schritt"][1]
        weit, drueben = math.hypot(*w), (t > verzug + gleitet) & (klickt or t < dauer + 0.02)  # dort ist sie, und die Taste ist noch unten
        if weit > 8 and (name not in WOHIN or abs(w[0] * WOHIN[name][0] + w[1] * WOHIN[name][1]) > 0.7 * weit) and not faellt and drueben.sum() >= 2 and (klickt or dauer > 0.12 and gleitet < dauer - 0.03) and fehler["schritt"] < max(2.0, 0.05 * weit) and fehler["schritt"] + 0.5 < 0.8 * fehler["zieht"]:
            self.verzug = self._mischt(float(verzug))
            return Taste(name, "schritt", *(float(v) for v in w), float(gleitet))
        kommt = xy[-1, 1] - xy[:, 1].min() > 5 or faellt or ruht  # was fällt, kommt zurück
        art = next((a for a in sorted((a for a in ("stoss", "schub") if a in beste), key=fehler.get) if kommt and beste[a][1][1][1] < -60 and beste[a][1][2] > 150 and fehler[a] < 0.7 * fehler["zieht"]), "zieht")
        verzug, w, tau = beste[art][1]
        if klickt and art == "zieht":
            return None
        if art == "zieht" and name in WOHIN and WOHIN[name][0] and abs(w[1]) > 3 * abs(w[0]) and w[1] > 0 and not faellt:  # sie fällt einfach: Mit dieser Taste hat das nichts zu tun
            self.faellt = 900.0
            return None
        if math.hypot(*w) < 30:
            return None
        self.verzug = self._mischt(float(verzug))
        if art != "zieht":
            self.faellt = tau
            self.boden_y = y0 if ruht else None
            self.stoesse, self.fallen = [w[1] + davor[1]], [tau]
            return Taste(name, "stoss", 0.0, w[1] + davor[1]) if art == "stoss" else Taste(name, "zieht", 0.0, 4.0 * w[1], 4.0)
        x, y = (float(v) if abs(v) > 0.3 * max(abs(w)) else 0.0 for v in w)
        if name in WOHIN:  # quer dazu ist es Rest von davor, oder etwas anderes schob sie
            if abs(x * WOHIN[name][0] + y * WOHIN[name][1]) < 0.4 * max(abs(x), abs(y)):
                return None
            x, y = x * abs(WOHIN[name][0]), y * abs(WOHIN[name][1])
        return Taste(name, "zieht", x, y, float(tau))

    def _lenkt_sie(self, name: str, t, xy, dauer: float, davor) -> Taste | None:
        """Zog sie schon von selbst, und zieht sie seit der Taste gleich schnell anderswohin, auch nach dem Loslassen? Dann ändert die Taste nur die Richtung."""
        schnell = math.hypot(*davor)
        if name not in WOHIN or schnell < 40:
            return None
        beste = None
        for verzug in np.arange(0.0, min(VERZUG_MAX_S, float(t[-1])), 0.01):
            s = np.maximum(t - verzug, 0.0)
            if float(s @ s) > 1e-9:
                a = s @ xy / float(s @ s)
                fehler = float(((xy - np.outer(s, a)) ** 2).mean()) ** 0.5
                if beste is None or fehler < beste[0]:
                    beste = fehler, float(verzug), a
        if beste is None or t[-1] < dauer + beste[1] + 0.06:
            return None
        fehler, verzug, a = beste
        x, y = a[0] + davor[0], a[1] + davor[1]
        jetzt, dorthin = math.hypot(x, y), x * WOHIN[name][0] + y * WOHIN[name][1]
        if fehler > max(2.5, 0.03 * schnell) or math.hypot(*a) < 0.5 * schnell or abs(jetzt - schnell) > 0.3 * schnell or dorthin < 0.95 * jetzt:
            return None
        self.verzug = self._mischt(verzug)
        return Taste(name, "richtung", jetzt * WOHIN[name][0], jetzt * WOHIN[name][1])

    def _alle_richtungen(self, n: str) -> None:
        """Weiss er es von einer, versteht sich der Rest: gleich schnell in jede."""
        tempo = math.hypot(self.tasten[n].x, self.tasten[n].y)
        for k in WASD.values() if n in WASD.values() else WASD:
            if not self.mit or k in self.mit:
                self.tasten[k] = Taste(k, "richtung", tempo * WOHIN[k][0], tempo * WOHIN[k][1], sicher=k == n)

    def _zieht_selbst(self) -> bool:
        """Zieht sie gleichmässig, ohne dass er etwas drückt? Was fällt, wird schneller."""
        neu, alt = [w for w in self.war if self.t - w[0] < 0.13], [w for w in self.war if 0.1 <= self.t - w[0] < 0.27]
        if self.verlauf[-1][1] or len(neu) < 2 or len(alt) < 2:
            return False
        (ax, ay), (bx, by) = (((r[-1][1] - r[0][1]) / (r[-1][0] - r[0][0]), (r[-1][2] - r[0][2]) / (r[-1][0] - r[0][0])) for r in (alt, neu))
        return math.hypot(bx, by) > 40 and math.hypot(bx - ax, by - ay) < 0.25 * math.hypot(bx, by) + 12

    def _mischt(self, verzug: float) -> float:
        return min(verzug, 0.12) if not self.tasten else min((self.verzug + verzug) / 2, 1.3 * self.verzug + 0.01)

    @staticmethod
    def _merke(beste: dict, art: str, fehler: float, was) -> None:
        if art not in beste or fehler < beste[art][0]:
            beste[art] = fehler, was

    def _probe_maus(self) -> None:
        """Folgt sie der Maus? Zweimal an einen anderen Ort, jedes Mal sehen, ob sie mitkommt."""
        if self.p is None:
            return
        gefolgt, tempo = [], []
        for fx, fy in ((0.3, 0.35), (0.7, 0.65)):
            x0, y0 = self.p
            zx, zy = self.B * fx, self.H * fy
            self._zeige_maus(zx, zy)
            ab, reihe = self.boden.uhr(), []
            while self.boden.uhr() - ab < 0.45:
                if self.sieh():
                    reihe.append((self.t - ab, *self.p))
            if len(reihe) < 2 or self.p is None:
                return
            gefolgt.append(tuple((self.p[i] - (x0, y0)[i]) / d if abs(d := (zx, zy)[i] - (x0, y0)[i]) > 30 else None for i in (0, 1)))
            weit = math.hypot(self.p[0] - x0, self.p[1] - y0)
            um = next((t for t, x, y in reihe if math.hypot(x - x0, y - y0) > 0.7 * weit), 0.3)
            tempo.append(0.7 * weit / max(um - VERZUG_S, 0.016))
        teil = [max((g[i] for g in gefolgt if g[i] is not None), default=0.0) if all(g[i] is None or g[i] > 0.15 for g in gefolgt) else 0.0 for i in (0, 1)]
        if max(teil) > 0.3:
            self.maus = (*teil, min(max(tempo), 6000.0))

    # -- entscheiden --
    def _dinge(self, zeiten) -> tuple[np.ndarray, np.ndarray]:
        """Wo Hindernisse (Zeit, Stück, 4) und Ziele zu diesen Zeiten sind."""
        aus = {"weg": [], "hin": []}
        da = [s for s in self.spuren if s.klasse == "weg" or s.war[-1][0] > s.egal_bis]
        for s in da if any(s.klasse == "hin" for s in da) else self.spuren:
            for k in s.teile if s.klasse == "weg" else [s.kasten]:
                aus[s.klasse].append((*k, *s.v, s.war[-1][0]))
        if self.punkt is not None:
            aus["hin"].append((self.punkt[0] - 4, self.punkt[1] - 4, self.punkt[0] + 4, self.punkt[1] + 4, 0.0, 0.0, self.t))
        fertig = []
        for klasse in ("weg", "hin"):
            if not aus[klasse]:
                fertig.append(np.zeros((len(zeiten), 0, 4), np.float32))
                continue
            d = np.array(aus[klasse], np.float32)
            dt = zeiten[:, None] - (d[:, 6] - self.t)[None, :]
            dx, dy = d[:, 4] * dt, d[:, 5] * dt
            for w, a, bis in ((dx, 0, self.B), (dy, 1, self.H)):  # wo sie bisher abprallten, wird der Weg zurückgefaltet
                davor, danach = (n > m for n, m in (self.prallt.get((klasse, a + k), (0, 0)) for k in (0, 2)))
                if davor:
                    grenze = -d[:, a][None, :]
                    w[:] = np.where(w < grenze, 2 * grenze - w, w)
                if danach:
                    grenze = bis - d[:, a + 2][None, :]
                    w[:] = np.where(w > grenze, 2 * grenze - w, w)
            fertig.append(np.stack([d[:, 0] + dx, d[:, 1] + dy, d[:, 2] + dx, d[:, 3] + dy], axis=2))
        return tuple(fertig)

    def _werte(self, wege, zeiten, dt: float = SCHRITT_S) -> np.ndarray:
        """Wie gut ist jeder Weg (Weg, Zeit, 2)? In Sekunden, kleiner ist besser: Anstossen kostet am meisten, dann die Zeit bis zum nächsten Ziel."""
        weg, hin = self._dinge(zeiten)
        P, K = wege.shape[:2]
        x, y, hb, hh = wege[:, :, 0, None], wege[:, :, 1, None], self.breit / 2, self.hoch / 2
        kosten = np.zeros(P, np.float32)
        luft = float(self.abstand) if self.abstand is not None else 8 + 0.35 * max(self.breit, self.hoch)

        def frei(d):
            return np.maximum(np.maximum(d[None, :, :, 0] - x - hb, x - hb - d[None, :, :, 2]), np.maximum(d[None, :, :, 1] - y - hh, y - hh - d[None, :, :, 3]))
        if weg.shape[1]:  # nur, was in dieser Zeit überhaupt in die Nähe kommt
            (l, o), (r, u), rand = wege.min(axis=(0, 1)), wege.max(axis=(0, 1)), 1.5 * luft + 20
            weg = weg[:, ((weg[:, :, 0] < r + hb + rand) & (weg[:, :, 2] > l - hb - rand) & (weg[:, :, 1] < u + hh + rand) & (weg[:, :, 3] > o - hh - rand)).any(axis=0)]
        if weg.shape[1]:
            eng = frei(weg).min(axis=2)
            stoss = eng < 1.5
            wann = np.where(stoss.any(axis=1), stoss.argmax(axis=1), K)
            kosten += np.where(wann < K, 30 + 20 * (K - wann) / K, 0)
            nah = np.clip((luft + 14 * zeiten[None, :] - eng) / luft, 0, 1.6) ** 2
            kosten += 2.2 * dt * (nah * np.linspace(1.6, 0.5, K)[None, :]).sum(axis=1)
            if not self.will:
                kosten -= 0.25 * np.clip(eng.min(axis=1), 0, 150) / 150
        if hin.shape[1]:
            d = frei(hin)
            da = d < 0
            wann = np.where(da.any(axis=1), da.argmax(axis=1), K)  # (Weg, Ziel)
            tempo = max(self._tempo(), 60.0)
            am_ende = np.hypot((hin[-1, :, 0] + hin[-1, :, 2]) / 2 - wege[:, -1, 0, None], (hin[-1, :, 1] + hin[-1, :, 3]) / 2 - wege[:, -1, 1, None])
            if (umweg := self._umweg(hin[0])) is not None:  # steht eine Wand dazwischen, zählt der Weg darum herum
                am_ende = np.maximum(am_ende, umweg(wege[:, -1, 0], wege[:, -1, 1])[:, None])
                kosten += 0.3 * umweg(wege[:, 3::4, 0], wege[:, 3::4, 1]).mean(axis=1) / tempo  # auch unterwegs schon näher: Auf dem groben Gitter wäre «gleich» sonst so gut wie «jetzt», und er ginge nie los
            dauer = np.where(wann < K, wann * dt, K * dt + am_ende / tempo)
            if (fang := self._wo_es_vorbeikommt(zeiten[0] - dt)) is not None:  # sie bewegt sich nur auf einer Linie: Es zählt, wo das Ziel diese kreuzt, nicht, wo es gerade ist
                a, orte, wann_dort = fang
                weg_dahin = np.abs(wege[:, -1, a, None] - orte[None, :]) / tempo
                dauer = np.where(wann < K, wann * dt, wann_dort[None, :] + 3 * np.maximum(K * dt + weg_dahin - wann_dort[None, :], 0) + 0.5 * np.abs(wege[:, :, a, None] - orte[None, None, :]).mean(axis=1) / tempo)  # im Mittel schon nah: lieber jetzt hin als im letzten Augenblick
            dauer = np.sort(dauer, axis=1)
            kosten += dauer[:, 0]
            if dauer.shape[1] > 1:
                kosten += 0.3 * dauer[:, 1]
        elif not self.will:  # nur ausweichen: in der Mitte ist nach beiden Seiten Platz
            kosten += 0.35 * (np.abs(wege[:, -1, 0] - self.B / 2) / self.B + np.abs(wege[:, -1, 1] - self.H / 2) / self.H * (self.faellt > 0))
        return kosten

    def _wo_es_vorbeikommt(self, ab: float):
        """Ein Schläger, ein Korb: Lenkt sie nur waagrecht (oder nur senkrecht), wo und wann kommt jedes Ziel auf ihrer Höhe an? (Achse, Orte, Sekunden) oder None. Kommt es in vier Sekunden nicht, gilt der Ort danach."""
        zieht = [(self.maus[0] > 0.3, self.maus[1] > 0.3)] if self.maus is not None else [(abs(x.x) > 1, abs(x.y) > 1) for x in self.tasten.values()]
        achsen = [any(z[i] for z in zieht) for i in (0, 1)]
        if self.p is None or self.faellt or self._fehlt or achsen[0] == achsen[1] or not any(s.klasse == "hin" and math.hypot(*s.v) > 25 for s in self.spuren):
            return None
        a = 0 if achsen[0] else 1
        zeiten = ab + 0.05 * np.arange(1, 81, dtype=np.float32)
        _, hin = self._dinge(zeiten)
        quer = 1 - a
        halb = (self.hoch if quer else self.breit) / 2
        da = (hin[:, :, quer] < self.p[quer] + halb) & (hin[:, :, quer + 2] > self.p[quer] - halb)
        k = np.where(da.any(axis=0), da.argmax(axis=0), len(zeiten) - 1)
        i = np.arange(hin.shape[1])
        return a, (hin[k, i, a] + hin[k, i, a + 2]) / 2, zeiten[k] - ab + np.where(da.any(axis=0), 0.0, 2.0)

    def _umweg(self, ziele):
        """Wie weit ist es von irgendwo bis zum nächsten Ziel, um alles herum, was fest dasteht? Eine Funktion (x, y) -> Pixel, auf einem groben Gitter gerechnet; None, wenn nichts im Weg steht."""
        fest = [k for s in self.spuren if s.klasse == "weg" and not s.neu and math.hypot(*s.v) < 8 and self.t - s.seit > 0.3 for k in s.teile if max(k[2] - k[0], k[3] - k[1]) > 1.5 * max(self.breit, self.hoch)]
        if not fest or self.maus is not None:
            return None
        c = max(0.7 * min(self.breit, self.hoch), self.B / 60, 8.0)
        x, y = np.arange(c / 2, self.B, c), np.arange(c / 2, self.H, c)
        zu = np.zeros((len(y), len(x)), bool)
        for l, o, r, u in fest:
            zu |= ((y > o - self.hoch / 2 - 3) & (y < u + self.hoch / 2 + 3))[:, None] & ((x > l - self.breit / 2 - 3) & (x < r + self.breit / 2 + 3))[None, :]
        weit = np.full((len(y) + 2, len(x) + 2), 1e6)
        for l, o, r, u in ziele:
            weit[1:-1, 1:-1][((y >= o - c) & (y <= u + c))[:, None] & ((x >= l - c) & (x <= r + c))[None, :] & ~zu] = 0.0
        for _ in range(3 * (len(x) + len(y))):
            innen = weit[1:-1, 1:-1]
            neu = np.minimum.reduce([innen, weit[:-2, 1:-1] + c, weit[2:, 1:-1] + c, weit[1:-1, :-2] + c, weit[1:-1, 2:] + c, weit[:-2, :-2] + 1.41 * c, weit[:-2, 2:] + 1.41 * c, weit[2:, :-2] + 1.41 * c, weit[2:, 2:] + 1.41 * c])
            neu[zu] = 1e6
            if np.array_equal(neu, innen):
                break
            weit[1:-1, 1:-1] = neu
        weit = np.where(weit >= 1e6, 2 * (self.B + self.H), weit)
        return lambda px, py: weit[1 + np.clip((py / c).astype(int), 0, len(y) - 1), 1 + np.clip((px / c).astype(int), 0, len(x) - 1)]

    def _tempo(self) -> float:
        if self.maus is not None:
            return self.maus[2]
        return max((math.hypot(t.x, t.y) / (self.schritt_s if t.art == "schritt" else 1) for t in self.tasten.values() if t.art != "stoss"), default=200.0)

    def entscheide(self) -> None:
        """Von allen Wegen den besten beginnen. Beim nächsten Bild rechnet er neu."""
        if self.p is None or self.weg_seit is not None and self.boden.uhr() - self.weg_seit > 0.15:
            return self._halte([])
        if self.still_seit is not None and not self.lebte and self.t - self.still_seit > 0.5 * (1 + self.angestossen):  # noch steht alles: Manches Spiel beginnt erst mit der ersten Taste
            self.angestossen += 1
            hebt = next((n for n, x in self.tasten.items() if x.art == "stoss" or self.faellt and x.y < 0), None)
            self._halte([])
            if not self._am_anfang:  # vielleicht steht noch das Schlussfenster vom letzten Mal da: Genau ein Knopf darin, dann ist es der
                self._am_anfang, f = True, self.feld
                if (einer := reflexknopf.der_eine(self.lauf, f.x, f.y, f.x + f.b, f.y + f.h)[0]) is not None:
                    self._beginne_mit(("knopf", *einer), self.klein)
                    self.angestossen = 1
                    return None
            was = hebt or ("space" if self.angestossen % 2 else "klick")
            return None if was != "klick" and self.lauf.fokus(frisch=True).typ in KNOPF_TYPEN else self._tippe(was)  # steht der Cursor auf einem Knopf, drückte die Taste ihn
        if self._fehlt and self.boden.uhr() - self._fehlt_um > 2.0 and (seit := self.boden.uhr() - self.beginn) > 1.5 and self._nah() > max(90 - 20 * (seit - 1.5), 35) and self._bleibt_frei(0.9, max(40 - 8 * (seit - 1.5), 12)):  # beim ersten Mal kam etwas dazwischen
            return self._hole_nach()
        jetzt = self.boden.uhr() + self.verzug
        (x, y), v = self._voraus(jetzt)
        if self.maus is not None:
            return self._mit_maus(x, y, jetzt)
        if self.faellt:
            return self._gegen_fallen(x, y, v, jetzt)
        gleitet, lenkt = self._gleitet(), self._hat("richtung")
        self.schritt_s = max(math.ceil(TIPP_S / self.takt - 0.1) * self.takt, 0.04, gleitet + 0.5 * self.takt if gleitet > 0.02 else 0)
        if gleitet > 0.02 and self.getippt and self.boden.uhr() < self.getippt[-1][0] + gleitet:  # mitten im Schritt: Den nächsten nimmt manches Spiel erst danach
            return None
        dt = self.schritt_s if self._hat("schritt") else SCHRITT_S  # geht sie in Schritten, rechnet er auch in ganzen, und so schnell, wie er wirklich tippt
        K = round(WEITE_S / dt)
        zeiten = jetzt - self.t + dt * np.arange(1, K + 1, dtype=np.float32)
        taten = self._taten()
        kraft = np.array([self._kraft_von(t) for t in taten], np.float32)
        if lenkt:  # nichts tun heisst hier: weiter wie jetzt
            kraft[0] = v
        n, wann = len(taten), [1, 3, 6, 11, 17] if dt < 0.09 else [1, 2, 3, 4, 6]
        erst = np.concatenate([np.arange(n), np.repeat(np.arange(n), n * len(wann))])
        dann = np.concatenate([np.arange(n), np.tile(np.repeat(np.arange(n), len(wann)), n)])
        bis = np.concatenate([np.full(n, K), np.tile(np.array(wann), n * n)])
        gut = (erst != dann) | (np.arange(len(erst)) < n)
        if lenkt:
            gut &= ((kraft[erst] * kraft[dann]).sum(axis=1) > -1) | (dann == 0)  # auf der Stelle umkehren darf man in manchem Spiel nicht
        erst, dann, bis = erst[gut], dann[gut], bis[gut]
        dann = np.where(dann == 0, erst, dann) if lenkt else dann
        tau = max((t.tau for t in self.tasten.values() if t.art == "zieht"), default=0.004)
        e, wege = math.exp(-dt / tau), np.empty((len(erst), K, 2), np.float32)
        ort, tempo = np.tile(np.array([x, y], np.float32), (len(erst), 1)), np.tile(np.array(v if tau > 0.02 else (0, 0), np.float32), (len(erst), 1))
        unten, oben = np.array([max(self.breit / 2, self.schranke[0]), max(self.hoch / 2, self.schranke[1])], np.float32), np.array([min(self.B - self.breit / 2, self.schranke[2]), min(self.H - self.hoch / 2, self.schranke[3])], np.float32)
        for k in range(K):
            u = kraft[np.where(k < bis, erst, dann)]
            neu = u + (tempo - u) * e
            ort = np.minimum(np.maximum(ort + (neu if tau < 0.02 else (tempo + neu) / 2) * dt, unten), oben)
            tempo, wege[:, k] = neu, ort
        if (fein := math.ceil(dt / SCHRITT_S - 0.3)) > 1:  # dauert ein Schritt länger, zählt auch, was unterwegs im Weg ist
            davor = np.concatenate([np.broadcast_to(np.array([x, y], np.float32), (len(wege), 1, 2)), wege[:, :-1]], axis=1)
            wege = np.stack([davor + (wege - davor) * (i + 1) / fein for i in range(fein)], axis=2).reshape(len(wege), K * fein, 2)
            dt = dt / fein
            zeiten = jetzt - self.t + dt * np.arange(1, K * fein + 1, dtype=np.float32)
        kosten = self._werte(wege, zeiten, dt)
        if gleitet and self.kam is not None:  # wo sie noch nie war, kommt sie vielleicht nicht hin: Dann stünde sie noch hier
            hier = np.clip(wege, np.array(self.kam[:2], np.float32), np.array(self.kam[2:], np.float32))
            if (neu := (np.abs(hier - wege) > 9).any(axis=(1, 2))).any():
                kosten[neu] = 0.65 * kosten[neu] + 0.35 * self._werte(hier[neu], zeiten, dt)
        if lenkt:  # sie hält nicht von selbst an: Am Rand ist meistens Schluss
            am_rand = ((wege < unten + 4) | (wege > oben - 4)).any(axis=2)
            wann = np.where(am_rand.any(axis=1), am_rand.argmax(axis=1), len(zeiten))
            platz = (wann - np.where(erst != dann, bis * fein, 0)) * dt  # so lange nach der letzten Wende: Kommt der Rand erst später, dreht er davor eben nochmals ab
            kosten += np.where(wann == len(zeiten), 0, np.where(platz > 0.35, 0.6, 28 + 20 * (len(zeiten) - wann) / len(zeiten)))
        kosten += 0.02 * np.array([t != self.zuletzt_tat for t in taten])[erst] + 0.004 * np.array([len(t) for t in taten])[erst]
        tat = taten[erst[int(kosten.argmin())]]
        self.zuletzt_tat = tat
        schritte = [n for n in tat if self.tasten[n].art in ("schritt", "richtung")]
        self._halte([n for n in tat if n not in schritte])
        for n in schritte:
            if self.boden.uhr() - max((w for w, k in self.getippt if k == n), default=-1e9) >= (self.verzug + self.takt if lenkt else max(gleitet, TIPP_S) - 0.1 * self.takt):
                self._tippe(n)

    def _taten(self) -> list[frozenset]:
        """Was er zugleich drücken kann: nichts, eine, oder zwei, die verschieden lenken."""
        t = [k for k in self.tasten.values() if k.art != "stoss"]
        aus = [frozenset(), *(frozenset([k.name]) for k in t)]
        if self._hat("richtung"):  # eine auf einmal, und nicht die, in die sie schon zieht
            (_, v), weit = self._voraus(self.boden.uhr() + self.verzug), max(self._tempo(), 1.0)
            return [frozenset(), *(frozenset([k.name]) for k in t if k.art == "richtung" and abs(k.x * v[0] + k.y * v[1]) < 0.5 * weit * math.hypot(*v))]
        for i, a in enumerate(t):
            for b in t[i + 1:]:
                if abs(a.x * b.x + a.y * b.y) < 0.5 * math.hypot(a.x, a.y) * math.hypot(b.x, b.y):
                    aus.append(frozenset([a.name, b.name]))
        return aus[:12]

    def _kraft_von(self, tat) -> tuple[float, float]:
        mal = [1 / self.schritt_s if self.tasten[n].art == "schritt" else 1.0 for n in tat]
        x, y = self._schraeg(sum(self.tasten[n].x * m for n, m in zip(tat, mal)), sum(self.tasten[n].y * m for n, m in zip(tat, mal)))
        return x + self.treibt[0], y + self.treibt[1]

    def _mit_maus(self, x: float, y: float, jetzt: float) -> None:
        K = round(WEITE_S / SCHRITT_S)
        zeiten = jetzt - self.t + SCHRITT_S * np.arange(1, K + 1, dtype=np.float32)
        _, hin = self._dinge(zeiten)
        orte = [(self.B * (i + 0.5) / 12, self.H * (k + 0.5) / 8) for i in range(12 if self.maus[0] > 0.3 else 1) for k in range(8 if self.maus[1] > 0.3 else 1)]
        orte += [(x + r * math.cos(w), y + r * math.sin(w)) for r in (30, 70, 130) for w in np.arange(0, 6.28, 0.785)] + [(x, y)]
        orte += [((k[0] + k[2]) / 2, (k[1] + k[3]) / 2) for i in (2, 6, 12, 20) for k in hin[min(i, K - 1)]]
        z = np.array(orte, np.float32)
        z = np.stack([np.clip(z[:, 0], self.breit / 2, self.B - self.breit / 2) if self.maus[0] > 0.3 else np.full(len(z), x), np.clip(z[:, 1], self.hoch / 2, self.H - self.hoch / 2) if self.maus[1] > 0.3 else np.full(len(z), y)], axis=1)
        d = z - np.array([x, y], np.float32)
        weit = np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-3)
        teil = np.minimum(self.maus[2] * SCHRITT_S * np.arange(1, K + 1)[None, :] / weit[:, None], 1.0)
        wege = np.array([x, y], np.float32) + d[:, None, :] * teil[:, :, None]
        kosten = self._werte(wege.astype(np.float32), zeiten) + 0.05 * weit / max(self.B, self.H)
        i = int(kosten.argmin())
        if self._maus_ort is None or math.hypot(z[i][0] - self._maus_ort[0], z[i][1] - self._maus_ort[1]) > 3:
            self._zeige_maus(float(z[i][0]), float(z[i][1]))

    def _gegen_fallen(self, x: float, y: float, v, jetzt: float) -> None:
        """Sie fällt, und eine Taste hebt sie: mit jedem Tippen ein Stück oder solange sie unten ist. Durchgerechnet wird, auf welcher Höhe er sie halten soll, zuerst hier und dann dort: Unter der Höhe drückt er. Steht sie
        auf einem Boden, fragt sich nur, wann sie springt."""
        t = next((k for k in self.tasten.values() if k.art == "stoss"), None) or min(self.tasten.values(), key=lambda k: k.y)
        stoss = t.art == "stoss"
        if stoss:
            self._lerne_stoss(t)
        if self.boden_y is not None and self.p[1] > self.boden_y + 6:
            self.boden_y = None
        if self.sonst and self._hebt_nicht(t):
            del self.tasten[t.name]
            t.name, self.umsonst = self.sonst.pop(0), 0
            self.tasten[t.name] = t
        dt, K, gross = 0.04, 45, self.hoch / 2
        zeiten = jetzt - self.t + dt * np.arange(1, K + 1, dtype=np.float32)
        if self.boden_y is not None:
            ab = np.arange(-1, 26)
            P = len(ab)
        else:
            n = min(max(round(self.H / 40), 8), 16)
            stufen, wann = np.linspace(gross + 12, self.H - gross - 8, n, dtype=np.float32), np.array([5, 11, 18])
            erst, dann, bis = np.repeat(stufen, n * 3), np.tile(np.repeat(stufen, 3), n), np.tile(wann, n * n)
            P = len(erst)
        yy, vv, wege = np.full(P, y, np.float32), np.full(P, v[1], np.float32), np.empty((P, K, 2), np.float32)
        letzte, schub, voraus = np.full(P, -9.0), t.y / t.tau, dt if stoss else 0.2
        darf_ab = max(0, math.ceil((max((w for w, n in self.getippt), default=-1e9) + TIPP_S - self.boden.uhr()) / dt))
        sofort = np.zeros(P, bool)
        for k in range(K):
            if self.boden_y is not None:
                tippt = (ab == k) & (yy > self.boden_y - 4)
            else:
                tippt = yy + vv * voraus > np.where(k < bis, erst, dann)
            if stoss:
                tippt &= (k - letzte >= 2) & (k >= darf_ab)
            letzte[tippt] = k
            if k == 0:
                sofort = tippt
            kraft = self.faellt + (0 if stoss else np.where(tippt, schub, 0.0))
            vv = (np.where(tippt, t.y, vv) if stoss else vv) + kraft * dt
            yy = yy + (vv - kraft * dt / 2) * dt
            if self.boden_y is not None:
                vv, yy = np.where(yy >= self.boden_y, 0, vv), np.minimum(yy, self.boden_y)
            wege[:, k, 0], wege[:, k, 1] = x, yy
        kosten = self._werte(wege, zeiten, dt)
        if self.boden_y is None:  # oben und unten ist meistens auch Schluss
            aussen = (wege[:, :, 1] < gross + 3) | (wege[:, :, 1] > self.H - gross - 3)
            wann = np.where(aussen.any(axis=1), aussen.argmax(axis=1), K)
            kosten += np.where(wann < K, 28 + 20 * (K - wann) / K, 0)
        else:
            kosten += 0.05 * (ab >= 0)
        drueckt = bool(sofort[int(kosten.argmin())])
        if not stoss:
            self._halte([t.name] if drueckt else [])
        elif drueckt:
            self._tippe(t.name)

    def _hebt_nicht(self, t: Taste) -> bool:
        """Drückte er, und sie fiel trotzdem weiter? Zweimal, dann ist es die falsche Taste."""
        um = max((w for w, n in self.getippt if n == t.name), default=None) if t.art == "stoss" else next((w for w, was in self.verlauf if t.name in was and self.t - w < 1.0), None)
        if um is None or um == self._gedrueckt or self.t - um - self.verzug < 0.1:
            return False
        self._gedrueckt = um
        flug = [(w, y) for w, _, y in self.war if w > um + self.verzug]
        if t.art != "stoss":  # ein Schub bremst zuerst nur: Fällt sie so schnell weiter, als hielte er nichts?
            if len(flug) < 6 or flug[-1][0] - flug[0][0] < 0.25:
                self._gedrueckt = None
                return False
            s, y = np.array(flug).T
            schneller = 2 * float(np.polyfit(s - s[0], y, 2)[0])
            self.umsonst = self.umsonst + 1 if schneller > 0.5 * self.faellt else -99
        elif len(flug) >= 2:
            self.umsonst = self.umsonst + 1 if flug[-1][1] - flug[0][1] > 4 else -99
        return self.umsonst >= 2

    def _lerne_stoss(self, t: Taste) -> None:
        """Aus jedem Flug zwischen zwei Stössen: Wie schnell fällt sie, wie stark war der Stoss, und wann nach dem Tippen kam er? Das Letzte sagt der Knick: wo sich die Bahn davor und die danach schneiden."""
        getippt = [w for w, n in self.getippt if n == t.name]
        ab = max((w for w in getippt if w < self.t - 0.1 - self.verzug), default=None)
        if ab is None or self._gelernt_um == ab or any(ab < w and w + self.verzug < self.t for w in getippt):
            return
        flug = [(um - ab, y) for um, _, y in self.war if um > ab + self.verzug + 0.025]
        if len(flug) < 4 or flug[-1][0] - flug[0][0] < 0.12:
            return
        s, y = np.array(flug).T
        if len(flug) >= 6 and s[-1] - s[0] > 0.2:
            (_, stoss, g), *_ = np.linalg.lstsq(np.stack([np.ones_like(s), s, s * s / 2], axis=1), y, rcond=None)
            if stoss < -40 and 0.4 * self.faellt < g < 2.5 * self.faellt:
                self.fallen = [*self.fallen, float(g)][-7:]
        g = float(np.median(self.fallen or [self.faellt]))
        (ort, tempo), *_ = np.linalg.lstsq(np.stack([np.ones_like(s), s], axis=1), y - g * s * s / 2, rcond=None)
        davor, self._bahn = self._bahn, (ab, float(ort), float(tempo))
        self._gelernt_um, self.faellt = ab, g
        if davor is not None and 0 < (d := ab - davor[0]) < 1.5:
            y0, v0 = davor[1] + davor[2] * d + g * d * d / 2, davor[2] + g * d  # die alte Bahn, bis zum neuen Tippen verlängert
            if abs(v0 - tempo) > 120 and -0.01 <= (knick := (ort - y0) / (v0 - tempo)) <= VERZUG_MAX_S / 2:
                self.verzoegert, self.stoesse = [*self.verzoegert, max(knick, 0.0)][-7:], [*self.stoesse, float(tempo + g * knick)][-7:]
                self.verzug = 0.7 * self.verzug + 0.3 * float(np.median(self.verzoegert))
                t.y = float(np.median(self.stoesse))

    # -- die Partie --
    def aus(self) -> str:
        """Warum die Partie aus ist, sonst ""."""
        um = self.boden.uhr()
        if self.knopf_da:
            return "mitten im Feld steht jetzt ein Knopf"
        if self.weg_seit is not None and um - self.weg_seit > WEG_S:
            return "die Figur ist weg"
        if self.still_seit is not None and um - self.still_seit > (STILL_S if self.lebte and self.regt_sich else 4 * STILL_S):  # bewegt sich hier auch sonst nur die Figur, heisst Stille noch nichts
            return "es bewegt sich nichts mehr"
        if self.taub_seit is not None and um - self.taub_seit > TAUB_S:
            return "die Figur hört nicht mehr"
        if self.will and self.gelernt and not self.gesammelt and self.nochmals < 3 and not (self.stimmt[0] >= 8 and self.stimmt[0] > 3 * self.stimmt[1]) and um - max(self.gelernt_um, self.beginn or um) > OHNE_ZIEL_S * (1 + self.nochmals) and any(s.klasse == "hin" for s in self.spuren):
            self.nochmals += 1
            return NICHTS_DAVON
        return ""

    def schluss(self, warum: str, stand: float | None = None) -> None:
        L = self.lauf
        L.lass_alles()
        self.getippt_unten.clear()
        L._probe, L._anders_um = None, self.boden.uhr()
        if self.beginn is not None:
            ende = min(x for x in (self.weg_seit, self.still_seit, self.taub_seit, self.boden.uhr()) if x is not None)
            partie = {"s": round(max(ende - self.beginn, 0.0), 1), "ziele": self.gesammelt if self.will and self.punkt is None else None, "warum": warum, "um": round(self.boden.uhr() - L.beginn, 2)}
            self._beruehrt = []
            if warum and self.gute and self.meidet:
                _, bild, p, nah, bekannt = next((g for g in reversed(self.gute) if g[0] < ende - 0.02), self.gute[0])  # im allerletzten steht vielleicht schon «Verloren» darüber
                partie["woran"] = "hindernis" if nah < 26 else next((f"{c}" for c in self._verdaechtig(bild, p, bekannt)), "rand" if min(p[0], p[1], self.B - p[0], self.H - p[1]) < max(self.breit, self.hoch) / 2 + 12 else "")
            if self.partien or partie["s"] >= 1.0 or not warum:  # am Anfang stand vielleicht noch der Schluss vom letzten Mal da: Das war keine Partie
                self.partien.append(partie)
        self.beginn = None

    def _verdaechtig(self, bild, p, bekannt) -> list[tuple]:
        """Was am Ende neben ihr war und sonst selten. War es das so oft, dass es kein Zufall mehr ist, weicht er ihm von jetzt an aus. Was sie schon berührte, ohne dass die Partie aus war, war es nicht."""
        self.enden, self._beruehrt = self.enden + 1, []
        aus = []
        for e in {id(e): e for c, _ in self._fremde(bild, p, bekannt) for e in (self._merke_daneben(c),)}.values():
            e[2] += 1
            q = self._sonst_daneben(e)
            if e[3] > 1:
                continue
            if q < 0.25:
                aus.append(e[0])
            if e[2] >= 2 and sum(math.comb(self.enden, k) * q ** k * (1 - q) ** (self.enden - k) for k in range(e[2], self.enden + 1)) < 0.02 and not any(_gleich(e[0], k) for k in self.dazu) and len(self.dazu) < 4:
                self.dazu.append(e[0])
                self.augen.soll.append(("weg", e[0]))
        return aus

    def neue_partie(self) -> bool:
        """Beginnt eine neue, so wie es zuletzt ging, wie Claude es nannte, mit dem einzigen Knopf, der neu dasteht, oder mit dem, was meistens geht: Leertaste, ein Klick ins Feld. Nie Enter von sich aus. True: Es läuft wieder."""
        L, schon = self.lauf, []
        self.schluss_um = min((x for x in (self.weg_seit, self.still_seit, self.taub_seit) if x is not None), default=self.boden.uhr() - 1.0)
        L._schlafe(0.1)  # das Schlussfenster geht vielleicht eben erst auf: Woran er sieht, dass es wieder läuft, ist das Bild mit ihm, nicht das von davor
        L._bild = None
        ende = self.klein = L._stueck(self.feld)[::6, ::6].astype(np.int16)
        for was in (self.ging_neu, self.neustart, *([("knopf", *L.wieder, L.wieder_name)] if L.wieder and L.wieder_name else [])):
            if was is not None and was not in schon:
                schon.append(was)
                if self._beginne_mit(was, ende, was == self.neustart):
                    return True
        for was in (None, "space", None, "klick", *(t.name for t in self.tasten.values() if t.art == "stoss"), "r"):  # None: Steht dort ein Knopf? Vielleicht erst nach der Leertaste
            if was is None:
                if (knopf := self._suche_knopf()) is not None:  # der ist es, oder es ist keiner: Danach drückt er nichts mehr auf gut Glück
                    return self._beginne_mit(knopf, ende)
            elif was not in schon:
                schon.append(was)
                if self._beginne_mit(was, ende):
                    return True
        self.beginn = None
        return False

    def _beginne_mit(self, was, ende, genannt: bool = False) -> bool:
        """Ein Versuch, eine neue Partie zu beginnen: eine Taste, "klick" ins Feld, ein Ort (x, y) oder ("knopf", x, y am Schirm, Aufschrift). genannt: Claude nannte es am Bild. Heisst der Knopf dort nicht mehr wie beim letzten Mal,
        oder steht ein Preis darauf, lässt er ihn. Mit einer Taste drückt er nie einen Knopf, auf dem der Cursor steht."""
        L, b = self.lauf, self.boden
        self._neue_partie()
        self.klein, name = ende, self.neu_name
        try:
            if type(was) in (list, tuple) and was[0] == "knopf":
                war, L.nur_knopf, ab = L.nur_knopf, True, L.beginn
                try:
                    L._neue_runde(*was[1:])
                finally:
                    L.nur_knopf, L.beginn = war, ab
            elif type(was) in (list, tuple):
                lage = b.lage_bei(*L._am_schirm(*L._ort(*was)))
                L.halt()
                if lage.typ in KNOPF_TYPEN:
                    if reflexknopf.kostet(lage) or name is not None and reflexknopf.aufschrift(lage) != name:
                        return False
                    name = reflexknopf.aufschrift(lage)
                L._klicke(*was, None, "left_click", "klick")
            else:
                if was != "klick" and ((cursor := L.fokus(frisch=True)).typ in TEXTFELD or cursor.typ in KNOPF_TYPEN and (not genannt or reflexknopf.kostet(cursor))):  # ein Feld für den Namen in der Bestenliste, oder ein Knopf, der schon ausgewählt ist
                    return False
                self._tippe(was)
        except Angehalten as e:
            if e.grund != "gesperrt" and e.warum != "anderer_knopf" or L.aus is not None:  # hält ihn etwas anderes an (Stopp, die Seite wurde gesperrt), gilt das
                raise
            return False  # diesen Weg darf er nicht gehen: dann eben einen anderen
        if not self._lebt_wieder(ende):
            return False
        self.ging_neu, self.neu_name, L.bogen.knopf, L._ende_schon, L._ende_nr, self.knopf_da = was, name, None, {}, 0, False
        self.beginn = b.uhr()
        return True

    def _suche_knopf(self) -> tuple | None:
        """Wo erschien am Schluss etwas Neues, und steht dort ein Knopf, genau einer? ("knopf", x, y, Aufschrift), oder None: gar keiner. Sind es mehrere, hält er an: Welcher es ist, sieht Claude am Bild (reflexknopf.py)."""
        L, f = self.lauf, self.feld
        x0, y0, x1, y1 = f.x, f.y, f.x + self.B, f.y + self.H
        davor = next((k for um, k in reversed(self.kleine) if um < self.schluss_um - 0.25), None)
        if davor is not None and self.klein is not None and davor.shape == self.klein.shape:
            anders = np.abs(davor - self.klein).max(axis=2) > 24
            ys, xs = np.nonzero(anders)
            if len(ys) and (kasten := _gruppen(anders, ys, xs)):  # das grösste Stück davon; daneben zog nur noch etwas ein wenig weiter
                o, u, l, r = kasten[0]
                if u - o > 5 and r - l > 5:
                    x0, x1, y0, y1 = x0 + 6 * l - 6, x0 + 6 * r + 6, y0 + 6 * o - 6, y0 + 6 * u + 6
        einer, warum = reflexknopf.der_eine(L, x0, y0, x1, y1)
        if warum:
            raise Angehalten("steht", f"Die Partie ist aus. {warum}. Geben Sie im programm den Knopf an, der nur eine neue Partie beginnt, neu=(x, y), oder die Taste dafür, etwa neu=\"space\": Dann drückt er sie jedes Mal selbst", "knopf")
        return einer and ("knopf", *einer)

    def _lebt_wieder(self, ende) -> bool:
        """Ist die Figur wieder da, und sieht es anders aus als am Schluss?"""
        bis = self.boden.uhr() + 1.0
        self.getippt.clear()
        while self.boden.uhr() < bis:
            if self.sieh() and self.klein.shape == ende.shape and float((np.abs(self.klein - ende).max(axis=2) > 24).mean()) > 0.004:
                self._schau(0.05)
                return True
        return False


def _gleich(a, b) -> bool:
    return max(abs(p - q) for p, q in zip(a, b)) <= 40


def punkt_oder_farbe(lauf, wert, feld) -> tuple[str, tuple]:
    """("farbe", (r, g, b)) oder ("ort", (x, y) im Feld)."""
    from .reflexsprache import Fehler
    zahlen = type(wert) in (tuple, list) and all(type(v) in (int, float) for v in wert)
    if zahlen and len(wert) == 3:
        return "farbe", tuple(int(min(max(v, 0), 255)) for v in wert)
    if type(wert) is str or zahlen and len(wert) == 2:
        x, y = lauf._ort(wert) if type(wert) is str else lauf._ort(*wert)
        return "ort", (x - feld.x, y - feld.y)
    raise Fehler("steuere braucht Farben (r, g, b) aus dem Bild, oder einen Ort")


def farbe_dort(bild, x: float, y: float) -> tuple:
    """Die Farbe dessen, was dort steht, nicht die des Grunds."""
    grund = np.array(haeufigste(bild)[0], np.int16)
    teil = bild[max(int(y) - 7, 0):int(y) + 8, max(int(x) - 7, 0):int(x) + 8].reshape(-1, 3).astype(np.int16)
    da = teil[np.abs(teil - grund).max(axis=1) > 30]
    if not len(da):
        from .reflexsprache import Fehler
        raise Fehler("dort, wo ich sein soll, ist nur Grund: ich ist die Farbe der Figur (r, g, b)")
    return tuple(int(v) for v in np.median(da, axis=0))


def _liste(lauf, wert, feld) -> tuple[list, tuple | None]:
    """hin und weg: eine Farbe, mehrere, oder (nur hin) ein Ort."""
    if wert is None:
        return [], None
    if type(wert) in (tuple, list) and wert and all(type(v) in (tuple, list, str) for v in wert):
        farben = [punkt_oder_farbe(lauf, v, feld) for v in wert]
        return [c for art, c in farben if art == "farbe"], next((c for art, c in farben if art == "ort"), None)
    art, c = punkt_oder_farbe(lauf, wert, feld)
    return ([c], None) if art == "farbe" else ([], c)


def steuere(lauf, feld, ich, hin=None, weg=None, mit=None, neu=None, abstand=None, sekunden=None):
    """Lenkt, bis die Zeit um ist oder keine neue Partie mehr beginnt; mit sekunden so lange, mit 0 ein einziges Bild. Gibt den Ort der Figur, wie ihn das Programm rechnet, oder None."""
    from .reflexsprache import Fehler
    L, b, f = lauf, lauf.boden, lauf._feld(feld, ("stelle", "raster"))
    if sekunden == 0 and not re.search(r"\b(?:while|for)\b", L.programm.quelle):  # ein einziges Bild will niemand: Die Schleife darum fehlt, also übernimmt er sie
        sekunden = None
    if mit is not None and (mit := [mit] if type(mit) is str else list(mit)) and any(type(n) is not str for n in mit) or type(abstand) not in (int, float, type(None)) or type(sekunden) not in (int, float, type(None)):
        raise Fehler('steuere(feld, ich, hin?, weg?, mit?, neu?, abstand?, sekunden?): mit ist eine Liste von Tasten, "maus" oder "klick"; abstand und sekunden sind Zahlen')
    mit = [("maus" if n.lower() in ("maus", "mouse") else "klick" if n.lower() in ("klick", "click") else L._tastenname(n)) for n in mit or ()]
    blind, greift, L.blind, L._greift = L.blind, L._greift, True, False  # ob die Handgriffe wirken, sieht er hier selbst und genauer: an der Figur
    try:
        s = L.steuerung
        gleich = feld, repr(ich), repr(hin), repr(weg), repr(mit)
        if s is None or s.gleich != gleich:
            (hin_, punkt), (weg_, _) = _liste(L, hin, f), _liste(L, weg, f)
            art, c = punkt_oder_farbe(L, ich, f)
            if art == "ort":
                c = farbe_dort(L._stueck(f), *c)
            if type(neu) is str and neu in L.felder:  # der Knopf als Feld
                x, y = L.felder[neu].mitte()
                neu = x / L.fx + L.ux, y / L.fy + L.uy
            s = L.steuerung = Steuerung(L, f, c, hin_, weg_, punkt, mit, neu if type(neu) in (str, tuple, list) else None, abstand, L.gelenk if s is None else s.daten())
            s.gleich = gleich
        s.feld, s.abstand = f, abstand
        ende = None if sekunden is None else b.uhr() + float(sekunden)
        while True:
            _bild(s)
            L.programm.neues_bild()
            if ende is not None and b.uhr() >= ende:
                break
        return None if s.p is None or s.weg_seit is not None else (round((s.p[0] + f.x) / L.fx + L.ux, 1), round((s.p[1] + f.y) / L.fy + L.uy, 1))
    finally:
        L.blind, L._greift = blind, greift
        L.gelenk = s.daten() or L.gelenk if (s := L.steuerung) is not None else L.gelenk


def _bild(s: Steuerung) -> None:
    """Ein Bild weit steuern, und wenn die Partie aus ist, die nächste beginnen."""
    L, taub = s.lauf, False
    try:
        da = s.sieh()
        if da and not s.gelernt:
            if s.lerne() is False:
                if s.konnte or not s.nochmal_versucht:  # vielleicht war die Partie schon aus, ehe er begann: zuerst eine neue
                    taub = s.nochmal_versucht = True
                elif s.geklickt:
                    raise Angehalten("wirkungslos", ("Die Figur zieht von selbst, und dass eine Taste ihre Richtung ändert, war nicht zu sehen (versucht: " + (", ".join(s.mit) or "Pfeile, WASD, Leertaste, Klick, Maus") + "). Geben Sie mit mit=[...] die Tasten an, die auf der Seite stehen") if s.selbst else f"Die Figur hört auf keine Taste und nicht auf die Maus (versucht: {', '.join(s.mit) or 'Pfeile, WASD, Leertaste, Klick, Maus'}). Stimmt die Farbe von ich, und läuft das Spiel schon?")
                else:
                    s.geklickt = True  # manche Seite nimmt Tasten erst, wenn man in sie klickte; manches Spiel beginnt erst dann
                    s._tippe("klick")
                    s._schau(0.15)
        elif da:
            s.entscheide()
        else:
            s._halte([])
        if L.boden.uhr() - L._hand_um > 3 and s.lebte:  # nichts zu tun ist auch gesteuert
            L._hand_um = L.boden.uhr()
        if s.will and s.punkt is None and not L.bogen.gelesen and not L.programm.benutzt & {"punkte", "sitzt"}:  # was die Pille zeigt, bis er am Schluss je Partie abrechnet
            L.bogen.punkte = s.gesammelt
        L._sag()
        warum = "die Figur hört nicht mehr" if taub else s.aus()
    except Angehalten as e:
        if e.grund != "steht" or L.aus not in (None, e) or L.stopp() or L.boden.esc():
            raise
        L._ende_ruht = True
        L.aus, warum = None, e.text or "die Partie ist aus"  # ein Knopf mitten im Feld, oder nichts rührt sich mehr
    if not warum:
        return
    if not taub and (s.taub_seit is not None or warum == NICHTS_DAVON) and s.still_seit is None and s.weg_seit is None:  # ringsum geht es weiter: Dann hat er die Tasten falsch verstanden, oder sie tun jetzt etwas anderes. Hört sie auf keine mehr, ist es aus
        s.vergiss()
        return
    s.schluss(warum)
    kurze = 0
    for p in reversed(s.partien):
        if p["s"] >= KURZ_S:
            break
        kurze += 1
    if kurze > (KURZE_MAX if s.gelernt and kurze == len(s.partien) else 3 * KURZE_MAX):  # ging es schon einmal länger, ist das Spiel nur schwer
        raise Angehalten("steht", f"Jede Partie war gleich wieder aus: {warum}", "kurz")
    L._ende_ruht = True
    try:
        geht = s.neue_partie()
    finally:
        L._ende_ruht = False
    if not geht and not s.je_da:
        raise Angehalten("steht", f"In der Farbe {s.augen.soll[0][1]} (ich) war im Feld nie eine Figur zu sehen, auch nicht nach Leertaste und Klick", "keine_figur")
    if not geht and not s.konnte:  # es ging nie eine: Dann ist es wohl keine Frage der Partie
        s.beginn, L.aus = L.boden.uhr(), None
        return
    if not geht:
        raise Angehalten("steht", f"Die Partie ist aus ({warum}), und er fand nicht heraus, wie eine neue beginnt: neu mitgeben, die Taste oder den Ort des Knopfs", "neu")


def abrechnen(lauf) -> None:
    """Nach dem Lauf: Was brachte jede Partie? Gilt der Stand, den das Spiel zeigt, dann der, sonst was er einsammelte, sonst wie lange er durchhielt. Es zählt der Durchschnitt je Partie: Wer öfter verliert, ist nicht besser."""
    from .texte import T
    L, s, v = lauf, lauf.steuerung, lauf.bogen
    if s.beginn is not None and (s.lebte or s.gelernt):
        s.schluss("")
    v.partien, v.gelernt_ueber, v.dazu, v.sonst_da = s.partien, s.worte(), list(s.dazu), s.was_sonst_da_ist()
    v.steuerte = True
    v.eigene = v.eigene if L.programm.benutzt & {"punkte"} else None
    v.gewirkt, v.fehl = (v.gewirkt or 0) + v.gesteuert, v.fehl
    v.bedienung |= v.gelenkt
    n = len(v.partien)
    if v.gelesen and n > 1:
        je_partie(v)
    elif not v.gelesen and n and not (L.programm.benutzt & {"punkte", "sitzt"}):
        v.punkte = im_schnitt(v.partien, "ziele" if s.will and s.punkt is None else "s", 1)
        v.einheit = "" if s.will and s.punkt is None else T("reflex.sekunden")
        v.kurve = []
    v.messbar = v.punkte is not None


def je_partie(v) -> None:
    """Mehrere Partien in einem Lauf: aus der Kurve der Punkte, was jede brachte; punkte ist dann der Durchschnitt."""
    grenzen, je = [p["um"] for p in v.partien[:-1]] + [1e9], []
    for i, ende in enumerate(grenzen):
        stueck = [p for um, p in v.kurve if (grenzen[i - 1] if i else -1.0) < um <= ende]
        je.append(max(stueck, default=0.0) - (min(v.anfang, stueck[0]) if stueck and not i else 0.0))
    for p, x in zip(v.partien, je):
        p["stand"] = round(max(x, 0.0), 2)
    v.punkte, v.anfang = im_schnitt(v.partien, "stand", 2), 0.0


def im_schnitt(partien: list[dict], was: str, stellen: int) -> float:
    """Der Durchschnitt je Partie. Die letzte war vielleicht nicht zu Ende, als die Zeit um war: Lief sie noch nicht so lange wie die anderen, sagt sie nichts."""
    fertig = [p for p in partien if p["warum"]]
    zaehlt = [p for p in partien if p["warum"] or not fertig or p["s"] >= sum(x["s"] for x in fertig) / len(fertig)]
    return round(sum(p[was] for p in zaehlt) / len(zaehlt), stellen)


def bericht(v) -> str:
    """Für Claude: was er über das Spiel lernte, was jede Partie brachte und woran sie endete."""
    aus = [f"Gesteuert, gemessen im Spiel: {v.gelernt_ueber or 'Welche Taste die Figur bewegt, fand er nicht heraus'}."]
    if v.partien:
        zahl = [f"{p['stand']:g} Punkte in " if "stand" in p else f"{p['ziele']} eingesammelt in " if p["ziele"] is not None else "" for p in v.partien]
        was = [p.get("stand", p.get("ziele")) for p in v.partien]
        zusammen = f", zusammen {sum(was):g}, am besten {max(was):g}" if len(was) > 1 and None not in was else ""
        aus.append(f"{len(v.partien)} Partie{'n' if len(v.partien) > 1 else ''}{zusammen}: " + "; ".join(f"{z}{p['s']:g} s" for z, p in list(zip(zahl, v.partien))[:12]) + ("." if len(v.partien) > 1 else ", ohne zu verlieren." if not v.partien[0]["warum"] else "."))
        enden = [p.get("woran", "") for p in v.partien if p["warum"]]
        if enden:
            fremd = [e for e in enden if e.startswith("(")]
            teile = [f"{n} Mal {wie}" for n, wie in ((enden.count("hindernis"), "gleich neben etwas aus weg (abstand grösser?)"), (enden.count("rand"), "am Rand"), (len(fremd), f"neben etwas anderem, das nicht in weg steht (nur daneben gesehen, ob es daran lag, ist nicht gemessen): {', '.join(dict.fromkeys(fremd))}"), (enden.count(""), "ohne dass ein Grund zu sehen war")) if n]
            aus.append("Verloren: " + ", ".join(teile) + ".")
        if v.sonst_da:
            aus.append(f"Im Feld bewegt sich auch, und steht weder in hin noch in weg: {v.sonst_da}. Soll die Figur es treffen, gehört es in hin, soll sie es meiden, in weg.")
        if v.dazu:
            aus.append(f"Am Ende war mehr als einmal etwas in {', '.join(map(str, v.dazu))} daneben und sonst kaum, darum weicht er dem jetzt auch aus. Das ist eine Vermutung: Ob es hilft, zeigt erst ein Vergleich, und gelernt hat er damit noch nichts.")
    return " ".join(aus)
