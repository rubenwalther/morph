"""Wo stört die Tafel am wenigsten? Er sieht nach, was auf dem Bildschirm gerade zählt, und sucht ihr danach den Platz.

Was zählt (Sicht), aus dem Bild und den Fenstern, die er ohnehin schon hat:
- nie darüber       wo der Nutzer schreibt, ein laufendes Video, die Stelle, zu der die Tafel gehört, eine offene Karte
- möglichst nicht   die gefüllten Teile des vorderen Fensters, weniger die anderer Fenster, und am wenigsten leere Flächen; rund um die Maus zählt es mehr
Von einem Bild bleibt nur, in welchen Feldern etwas steht (fuelle), nie das Bild selbst.

Wozu die Tafel da ist, sagt Claude (sinn), den Ort rechnet das Programm:
- daneben    gehört zu etwas auf dem Schirm: neben seiner Stelle, nie auf dem anderen Bildschirm
- haupt      ist selbst die Sache: gross in der Mitte, auch über einer Seite, aber nicht über einem Video oder dort, wo er schreibt
- nebenbei   oder nichts gesagt: freie Fläche hier, sonst der andere Bildschirm, wenn dort nichts Wichtiges ist, sonst kleiner am Rand
Was der Nutzer sagt ("Tafel unten rechts"), geht allem vor und gilt auch für die nächste. Zieht er eine mit der Maus weg, gilt das für diese und alles, was noch auf sie kommt; die nächste sucht sich wieder
selbst den Ort, ausser er will, dass es so bleibt ("bleib da"): Das versteht Claude und sagt es mit `tafel` (immer).

Steht sie, bleibt sie stehen, auch wenn sich darunter etwas ändert. Nur wenn der Nutzer unter ihr zu schreiben beginnt, gleitet sie einmal zur Seite (tafel_im_weg).
Auch die Figur setzt sich nicht auf Text. Was unter ihr steht, erfährt die Bühne (sag_inhalt) mit jeder Zeichnung und am Ende jedes Auftrags, und ruht sie, sieht er selbst nach, sobald ein anderes Fenster unter ihr
liegt oder dort etwas auftaucht, wo nichts war (figur_frei): Verdeckt sie dort etwas, geht sie an die nächste freie Stelle. Steht sie, wo der Nutzer sie hingestellt hat, bleibt sie: Das ist sein Wille, und er soll sie nie suchen müssen.
Weiss er nichts (kein Fenster, kein Bild), im Videomodus und bei einer Präsentation gilt wie früher der feste Platz je Grösse (platz.py).
"""
from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from .platz import ABSTAND, AM_RAND, GROESSEN, KURZ, RAND, RASTER, UNTEN, grenzen_fuer, stammplatz, tafelmass
from .schirme import an_der_tafel
from .tafel import INHALT
from .weggehen import ist_frei

SINNE = ("daneben", "haupt", "nebenbei")
VIDEOSEITE = re.compile(r"\b(?:youtube|netflix|twitch|disney\+?|prime video|vimeo|play suisse|play srf|zattoo|crunchyroll|plex)\b", re.I)  # so heisst die Seite im Titel des Fensters
SPIELER = frozenset({"vlc.exe", "mpc-hc64.exe", "mpc-be64.exe", "mpv.exe", "potplayermini64.exe", "microsoft.media.player.exe", "video.ui.exe", "wmplayer.exe", "netflix.exe"})

ZELLE = 16  # so viele Bildpixel ist ein Feld breit und hoch
VORN, HINTEN, GRUND = (0.06, 0.94), (0.02, 0.4), 0.12  # was dort zählt, leer und gefüllt: im vorderen Fenster, in den anderen; und Symbole auf dem Desktop
MAUS_PX, MAUS_MEHR = 130, 0.8  # rund um die Maus zählt, was dort steht, so viel mehr
GAR_NICHT, KAUM = 0.002, 0.03  # so viel der Tafel darf über etwas liegen, das im vorderen Fenster steht: zuerst kein Wort, dann allenfalls ein Zipfel
FREI, LEICHT = 0.07, 0.45  # so viel davon darf im Mittel unter ihr liegen: Sie stört nicht; sie deckt nur zu, woran er gerade nicht arbeitet
KLEINER = (0.92, 0.84, 0.76)  # bevor sie woanders hingeht, darf sie so viel kleiner werden
FIGUR_S, FIGUR_STUECK_S, FIGUR_FOTO_S = 1.0, 3.0, 5.0  # so oft fragt er, welches Fenster unter der ruhenden Figur liegt; so oft sieht er sich das Stück unter ihr an; und so oft höchstens den ganzen Bildschirm
STEHT_DA = 0.15  # so viel dieses Stücks muss gefüllt sein, damit dort etwas steht
SCHREIBT_S, SCHAUT_S, STAND_S = 90.0, 0.4, 180.0  # so lange gilt, wo er zuletzt schrieb; so oft sieht er nach, ob sie im Weg steht; so lange kommt die nächste an denselben Ort


def fuelle(bild) -> np.ndarray:
    """In welchen Feldern steht etwas? 0 bis 1 je Feld, aus einem Foto (PIL)."""
    return gefuellt(np.asarray(bild.convert("L").reduce(2), np.int16))


def gefuellt(a: np.ndarray) -> np.ndarray:
    """a: Helligkeit, halb so gross wie das Bild. Text zählt als Fläche: Lücken zwischen Zeilen und Wörtern sind nicht frei."""
    z = ZELLE // 2
    rand = np.zeros(a.shape, bool)
    rand[:, 1:] = np.abs(a[:, 1:] - a[:, :-1]) > 12
    rand[1:] |= np.abs(a[1:] - a[:-1]) > 12
    hoch, breit = -(-a.shape[0] // z), -(-a.shape[1] // z)
    voll = np.zeros((hoch * z, breit * z), np.float32)
    voll[:a.shape[0], :a.shape[1]] = rand
    d = np.clip(voll.reshape(hoch, z, breit, z).mean((1, 3)) / 0.06, 0, 1)
    return -_weiter(-_weiter(d, 2), 2)


def _weiter(d: np.ndarray, n: int) -> np.ndarray:
    """Das Grösste in n Feldern Umkreis; ausserhalb zählt der Rand weiter."""
    for achse in (0, 1):
        q = np.pad(d, [(n, n) if i == achse else (0, 0) for i in (0, 1)], mode="edge")
        d = np.max([np.take(q, range(k, k + d.shape[achse]), achse) for k in range(2 * n + 1)], axis=0)
    return d


@dataclass
class Blick:
    """Was vom letzten Foto bleibt (augen.py): welcher Bildschirm, welche Fenster, vorderstes zuerst, und wo etwas steht."""
    abbild: object
    fenster: list
    dicht: np.ndarray | None = None
    schwarz: list = field(default_factory=list)  # gesperrte Fenster, in Bildpixeln: Was darin steht, weiss er nicht, also zählt es ganz


def _im_bild(a, r) -> list[float]:
    return [(r[0] - a.links) * a.bild_breite / a.breite, (r[1] - a.oben) * a.bild_hoehe / a.hoehe, (r[2] - a.links) * a.bild_breite / a.breite, (r[3] - a.oben) * a.bild_hoehe / a.hoehe]


def _zellen(r, form) -> tuple[slice, slice]:
    return slice(max(int(r[1] // ZELLE), 0), min(max(int(-(-r[3] // ZELLE)), 0), form[0])), slice(max(int(r[0] // ZELLE), 0), min(max(int(-(-r[2] // ZELLE)), 0), form[1]))


def _echte(fenster) -> list:
    return [f for f in fenster or () if not getattr(f, "klein", False) and getattr(f, "titel", "") and all(isinstance(getattr(f, k, None), (int, float)) for k in ("links", "oben", "rechts", "unten"))]


def ist_video(f) -> bool:
    return f.prozess.lower() in SPIELER or bool(VIDEOSEITE.search(f.titel))


class Sicht:
    """Ein Bildschirm, wie er gerade zählt. Alles in Bildpixeln."""

    def __init__(self, breite: int, hoehe: int, last: np.ndarray, tabu=(), kanten=(), wichtig: np.ndarray | None = None):
        self.breite, self.hoehe, self.last, self.tabu = breite, hoehe, last, [list(r) for r in tabu]
        self.kanten = [list(r) for r in kanten]  # Ränder der Fenster, an denen sie bündig stehen kann
        self.vorn = self.kanten[:1] if wichtig is not None else []  # das vordere, wenn es auf diesem Bildschirm liegt; wichtig: wo darin etwas steht
        self._summe, self._wichtig = (np.pad(q.cumsum(0).cumsum(1), ((1, 0), (1, 0))) for q in (last.astype(float), np.zeros(last.shape) if wichtig is None else wichtig.astype(float)))

    @classmethod
    def von(cls, a, fenster, dicht=None, schwarz=(), maus=None, schreibt=None, video=False, karte=None) -> "Sicht":
        """a: der Bildschirm (Abbild); fenster in echten Pixeln, vorderstes zuerst; schreibt: das Feld, in dem er tippt; video: Ist gerade eines zu hören?"""
        form = -(-a.bild_hoehe // ZELLE), -(-a.bild_breite // ZELLE)
        if dicht is not None and dicht.shape != form:
            dicht = None
        voll = dicht.copy() if dicht is not None else np.full(form, 0.7, np.float32)
        for r in schwarz:
            voll[_zellen(r, form)] = 1.0
        last, frei, tabu, kanten = (GRUND * dicht if dicht is not None else np.zeros(form, np.float32)), np.ones(form, bool), [], []
        wichtig = None
        for i, f in enumerate(_echte(fenster)):
            r = _im_bild(a, (f.links, f.oben, f.rechts, f.unten))
            wo = _zellen(r, form)
            if not (neu := frei[wo]).size or not neu.any():
                continue
            leer, mehr = VORN if i == 0 else HINTEN
            if i == 0:
                wichtig = np.zeros(form, bool)
                wichtig[wo] = voll[wo] > 0.5
            last[wo] = np.where(neu, leer + mehr * voll[wo], last[wo])
            if video and ist_video(f) and neu.mean() > 0.5:
                tabu.append(_bild_im_fenster(f, r))
            frei[wo] = False
            kanten.append(r)
        if maus is not None and a.drin(*maus):
            x, y = _im_bild(a, (*maus, *maus))[:2]
            wo = _zellen((x - MAUS_PX, y - MAUS_PX, x + MAUS_PX, y + MAUS_PX), form)
            last[wo] = last[wo] * (1 + MAUS_MEHR)
        if schreibt is not None and a.drin((schreibt[0] + schreibt[2]) / 2, (schreibt[1] + schreibt[3]) / 2):
            tabu.append(zeile_um(_im_bild(a, schreibt)))
        if karte is not None:
            tabu.append(list(karte))
        return cls(a.bild_breite, a.bild_hoehe, last, tabu, kanten, wichtig)

    def als_karte(self) -> str:
        """Für die Figur auf der Bühne: je Feld 0 bis 9, zeilenweise."""
        k = np.minimum(self.last, 1.0)
        for r in self.tabu:
            k[_zellen(r, k.shape)] = 1.0
        return "".join(map(str, (k * 9 + 0.05).astype(int).ravel()))

    def stoert(self, r, wichtig: bool = False) -> float:
        """Wie viel im Mittel unter diesem Feld zählt, 0 bis rund 1. wichtig: welcher Teil davon das ist, was im vorderen Fenster steht."""
        zeilen, spalten = _zellen(r, self.last.shape)
        n = max((zeilen.stop - zeilen.start) * (spalten.stop - spalten.start), 1)
        s = self._wichtig if wichtig else self._summe
        return float(s[zeilen.stop, spalten.stop] - s[zeilen.start, spalten.stop] - s[zeilen.stop, spalten.start] + s[zeilen.start, spalten.start]) / n

    def _alle(self, s, X, Y, b: float, h: float) -> np.ndarray:
        """Das Mittel aus dieser Summentafel für jede Stelle."""
        zeilen, spalten = self.last.shape
        l, r = np.clip((X // ZELLE).astype(int), 0, spalten), np.clip(np.ceil((X + b) / ZELLE).astype(int), 0, spalten)
        o, u = np.clip((Y // ZELLE).astype(int), 0, zeilen), np.clip(np.ceil((Y + h) / ZELLE).astype(int), 0, zeilen)
        return (s[u, r] - s[o, r] - s[u, l] + s[o, l]) / np.maximum((r - l) * (u - o), 1)

    def finde(self, b: float, h: float, grenzen, sperren, ziel, hoechstens: float, luft: bool = False, schont: float = 1.0, preis: float = 240.0):
        """Linke obere Ecke für ein Feld b x h: nichts Verbotenes darunter, im Mittel höchstens so viel, und so nah am Ziel (Mitte), wie es geht. None: So einen Platz gibt es nicht.
        luft: steht sie zwischen zwei Dingen, dann in der Mitte dazwischen statt eng am einen. schont: So viel von ihr darf über dem liegen, was im vorderen Fenster steht. preis: So viele
        Bildpixel weiter weg geht sie, um statt allem nichts zuzudecken."""
        x0, y0, x1, y1 = grenzen
        if x1 - x0 < b - 0.5 or y1 - y0 < h - 0.5:
            return None
        sperren = [*sperren, *([r[0] - 12, r[1] - 12, r[2] + 12, r[3] + 12] for r in self.tabu)]
        rand = [*sperren, *([r[0] - ABSTAND, r[1] - ABSTAND, r[2] + ABSTAND, r[3] + ABSTAND] for r in self.kanten)]

        def stellen(von, bis, laenge, mitte, i):
            q = [*np.arange(von, bis - laenge + 0.5, RASTER), bis - laenge, mitte - laenge / 2, *(r[i + 2] for r in rand), *(r[i] - laenge for r in rand)]
            return np.unique(np.clip(q, von, max(bis - laenge, von)))
        X, Y = np.meshgrid(stellen(x0, x1, b, ziel[0], 0), stellen(y0, y1, h, ziel[1], 1))
        frei, wert = np.ones(X.shape, bool), self._alle(self._summe, X, Y, b, h)
        for r in sperren:
            frei &= ~((X < r[2] - 0.5) & (X + b > r[0] + 0.5) & (Y < r[3] - 0.5) & (Y + h > r[1] + 0.5))
        frei &= wert <= hoechstens
        if schont < 1:
            frei &= self._alle(self._wichtig, X, Y, b, h) <= schont
        if hoechstens <= FREI or schont < 1:  # daneben heisst daneben: nicht mit einem Streifen über den Rand eines Fensters, dort sitzt sein Rollbalken
            for r in self.kanten if hoechstens <= FREI else self.vorn:
                drauf = np.clip(np.minimum(X + b, r[2]) - np.maximum(X, r[0]), 0, None) * np.clip(np.minimum(Y + h, r[3]) - np.maximum(Y, r[1]), 0, None) / (b * h)
                frei &= (drauf < 0.002) | (drauf > 0.3)
        if not frei.any():
            return None
        weit = np.hypot(X + b / 2 - ziel[0], Y + h / 2 - ziel[1])
        i = np.unravel_index(np.argmin(np.where(frei, weit + preis * wert, np.inf)), X.shape)
        x, y = float(X[i]), float(Y[i])
        if luft and abs(x + b / 2 - ziel[0]) > 1:  # sie musste ausweichen: Wie weit ginge es auf dieser Höhe noch?
            zeile, grenze = i[0], max(wert[i] + 0.01, 0.02)
            geht = frei[zeile] & (wert[zeile] <= grenze)
            l = r = i[1]
            while l > 0 and geht[l - 1]:
                l -= 1
            while r < len(geht) - 1 and geht[r + 1]:
                r += 1
            x = float(X[zeile, l] + X[zeile, r]) / 2
        return x, y


def _bild_im_fenster(f, r) -> list[float]:
    """Wo im Fenster das Video läuft: beim Spieler überall, auf einer Seite oben links, daneben stehen Vorschläge und Kommentare."""
    if f.prozess.lower() in SPIELER:
        return list(r)
    b, h = r[2] - r[0], r[3] - r[1]
    return [r[0], r[1], r[0] + 0.72 * b, r[1] + 0.82 * h]


def zeile_um(r) -> list[float]:
    """Wo er schreibt: der Cursor mit dem Satz davor und den nächsten zwei Zeilen, oder das ganze Feld."""
    hoch = max(r[3] - r[1], 14)
    return [r[0] - 16, r[1] - 10, r[2] + 16, r[3] + 10] if r[2] - r[0] > 40 else [r[0] - 200, r[1] - 1.5 * hoch, r[2] + 200, r[3] + 2.5 * hoch]


def _flaeche(g) -> float:
    """Einer festen Grösse oder (Grösse, Faktor)."""
    name, m = (g, 1.0) if isinstance(g, str) else g
    return GROESSEN[name][0] * GROESSEN[name][1] * m * m


class Wahl:
    """Für platz.lege_tafel: in welcher Reihenfolge er Grössen und Plätze versucht."""
    SCHONT = {"frei": GAR_NICHT, "kleiner": GAR_NICHT, "beinah": KAUM, "leicht": KAUM}

    def __init__(self, sicht: Sicht, sinn: str = "", bei=None, stand=None, nur_eigene: bool = False, hoechstens: float | None = None, schont: bool = False):
        self.schont = schont
        self.sicht, self.sinn, self.bei, self.stand, self.nur_eigene, self.hoechstens = sicht, sinn, bei, stand, nur_eigene, hoechstens
        self.wie, self.stufe = "", ("", 0.0)  # fürs Protokoll, wie sie zu ihrem Platz kam; und (Grösse, wie viel sie zudecken durfte), damit die nächste dort bleibt

    def stufen(self, eigene: str, kleinere, enge):
        """(Name fürs Protokoll, Grössen, wie viel sie zudecken darf), das Beste zuerst."""
        if self.hoechstens is not None:
            yield "waechst", [eigene], self.hoechstens
            return
        if self.stand and (g := self.stand[0]) and (g if isinstance(g, str) else g[0]) == eigene:  # dieselbe Art Tafel stand eben noch: Die nächste kommt an denselben Ort, wenn es dort noch geht
            yield "stand", [g], self.stand[2]
        yield "frei", [eigene], FREI
        if self.nur_eigene:
            yield "beinah", [eigene], FREI
            yield "leicht", [eigene], LEICHT
            yield "mitte", [eigene], 9.0
            return
        fast = [(eigene, m) for m in KLEINER] if eigene not in AM_RAND else []
        yield "kleiner", fast, FREI
        yield "beinah", [eigene, *fast], FREI
        if self.sinn == "haupt":
            yield "leicht", [eigene, *fast], LEICHT
            yield "mitte", [eigene, *fast], 9.0
        kleinere = [*kleinere(), *enge]  # erst jetzt: Jede Grösse auszumessen kostet Zeit
        yield "kleiner", kleinere, FREI
        yield "beinah", kleinere, FREI
        yield "leicht", [eigene, *fast, *kleinere], LEICHT
        yield "rand", kleinere or [eigene], LEICHT
        for hoechstens in (0.6, 0.8, 9.0):  # es gibt keinen guten Platz: klein, und dort, wo am wenigsten steht
            yield "rand", [g for g in kleinere if _flaeche(g) <= 0.75 * _flaeche(eigene)] or kleinere or [eigene], hoechstens

    def ort(self, wie: str, name: str, b: float, h: float, breite: int, hoehe: int, fuss: int, sperren, hoechstens: float):
        rand = grenzen_fuer(name, breite, hoehe, fuss)
        if self.bei is not None:
            return self.sicht.finde(b, h, rand, sperren, ((self.bei[0] + self.bei[2]) / 2, (self.bei[1] + self.bei[3]) / 2), hoechstens, schont=self.SCHONT.get(wie, 1.0), preis=900.0)
        if wie == "stand":
            x, y = self.stand[1]
            ort = self.sicht.finde(b, h, rand, sperren, (x, y), hoechstens)
            return ort if ort is not None and max(abs(ort[0] + b / 2 - x), abs(ort[1] + h / 2 - y)) < 4 else None
        return self.sicht.finde(b, h, rand, sperren, self.stand[1] if wie == "waechst" else stammplatz(name, breite, hoehe), hoechstens, luft=name not in AM_RAND and wie != "waechst", schont=self.SCHONT.get(wie, KAUM if self.schont else 1.0),
                                 preis=0.0 if wie == "mitte" else 240.0)


def grob(formen: list[dict], art: str) -> str:
    """Welche Grösse die Tafel etwa bekommt, bevor sie gemessen ist: für die Frage, auf welchem Bildschirm."""
    inhalt = [f for f in formen if f.get("form") in INHALT]
    return art if art in GROESSEN else "gross" if any(f["form"] == "modell" for f in inhalt) else "notiz" if len(inhalt) == 1 and inhalt[0]["form"] in KURZ else "mittel"


class Platzwahl:
    """Für Werkzeuge: Was er dafür wissen muss, und was er sich merkt."""
    wie_immer = staticmethod(lambda: False)  # vom Hauptprogramm: Videomodus oder Präsentation, da steht sie am festen Platz
    video_laeuft = staticmethod(lambda: False)  # vom Hauptprogramm: Ist gerade ein Video zu hören?
    karte_offen = staticmethod(lambda: False)
    _sinn: tuple[str, list | None] = ("", None)  # was Claude zu dieser Tafel sagte
    _will_dorthin = False  # und nannte er dabei den Ort, den der Nutzer sagte?
    _immer_dort: tuple[tuple, tuple[float, float]] | None = None  # (Bildschirm, Mitte als Anteil): Dort will er sie alle haben, bis "Tafel wo Platz ist" oder zum Neustart
    _stand: tuple | None = None  # (Bildschirm, wann, (Grösse, Mitte, wie viel sie zudecken durfte)): wo die letzte stand
    _schreibt: tuple | None = None  # (Feld in echten Pixeln, wann)
    _im_weg: tuple | None = None  # (Nummer der Tafel, Tasten beim ersten Mal)
    _geschaut = -1e9
    _gesagt_inhalt: dict | None = None  # was die Bühne zuletzt bekam

    # -- was er weiss --
    def sinn_merken(self, angaben) -> None:
        """sinn, bei und wo aus einem Aufruf, auch einem, an dem Claude noch schreibt."""
        d = angaben if isinstance(angaben, dict) else {}
        bei, self._will_dorthin = d.get("bei"), bool(d.get("wo"))
        gut = isinstance(bei, (list, tuple)) and len(bei) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in bei)
        self._sinn = (d["sinn"] if d.get("sinn") in SINNE else "daneben" if gut else "", [min(bei[0], bei[2]), min(bei[1], bei[3]), max(bei[0], bei[2]), max(bei[1], bei[3])] if gut else None)

    def _wozu(self, formen: list[dict], art: str, zeigt=()) -> str:
        """Hat Claude nichts gesagt: Zeigt sie auf eine Stelle, gehört sie dorthin; eine Erklärung und ein Modell sind selbst die Sache."""
        return self._sinn[0] or ("daneben" if zeigt else "haupt" if art == "gross" or any(f.get("form") == "modell" for f in formen) else "")

    def frag_schreibstelle(self) -> None:
        """Wo schreibt er? Manche Programme antworten langsam: in einem eigenen Faden, die Antwort liegt dann bereit, wenn Claude zeichnet."""
        if (frage := getattr(self.haende, "schreibstelle", None)) is None or (f := self.__dict__.get("_schreib_faden")) is not None and f.is_alive():
            return

        def los() -> None:
            try:
                r = frage()
            except Exception:  # noqa: BLE001  dann weiss er es nicht
                r = None
            self._schreibt = (tuple(r), time.monotonic()) if r else None
        self._schreib_faden = threading.Thread(target=los, daemon=True, name="schreibstelle")
        self._schreib_faden.start()

    def _vorn_zuerst(self, fenster: list) -> list:
        """Vorderstes zuerst, wie Windows es meint. Manches liegt unsichtbar über allem (Überlagerung einer Grafikkarte) und wäre sonst das vordere Fenster."""
        v = getattr(self.haende, "vorderstes", lambda: None)()
        i = next((i for i, f in enumerate(fenster) if v and getattr(f, "hwnd", None) == v[0]), 0)
        if not i:
            return fenster
        q = fenster[i]
        darueber = [f for f in fenster[:i] if not (f.links <= q.links + 8 and f.oben <= q.oben + 8 and f.rechts >= q.rechts - 8 and f.unten >= q.unten - 8)]
        return [q, *darueber, *fenster[i + 1:]]

    def _sicht(self, a, fenster=None, maus: bool = True, blick: Blick | None = None) -> Sicht | None:
        """Was auf diesem Bildschirm zählt. None: Er weiss nichts, oder es gilt der feste Platz. blick: statt des letzten Fotos."""
        try:
            if a is None or self.wie_immer():
                return None
            b = blick or getattr(self.augen, "blick", None)
            hier = b is not None and (b.abbild.links, b.abbild.oben) == (a.links, a.oben)
            fenster = self._vorn_zuerst(_echte(fenster if fenster is not None else b.fenster if hier and b.fenster else self.haende.fenster()))
            if not fenster and not (hier and b.dicht is not None):
                return None
            schreibt = self._schreibt[0] if self._schreibt and time.monotonic() - self._schreibt[1] < SCHREIBT_S else None
            karte = [a.bild_breite * 0.68, a.bild_hoehe * 0.55, a.bild_breite, a.bild_hoehe] if self.karte_offen() else None
            return Sicht.von(a, fenster, b.dicht if hier else None, b.schwarz if hier else (), self.haende.cursor() if maus else None, schreibt, self.video_laeuft(), karte)
        except Exception as e:  # noqa: BLE001  ohne das alles steht sie, wo sie früher stand
            self.protokoll.schreibe("fehler", name="tafelwahl", grund=repr(e)[:200])
            return None

    def sag_inhalt(self, blick: Blick | None = None, nochmal: bool = False) -> None:
        """Dieselbe Karte an die Bühne, bevor er zeichnet oder zeigt: Auch die Figur setzt sich daneben auf keinen Text. Im Videomodus und wenn er nichts weiss, steht sie, wo sie immer stand.
        blick: Er sah eben nach, weil sich unter ihr etwas änderte (figur_frei). Dann geht sie auch weg, wenn sie auf Text sitzt. nochmal: auch wenn es noch stimmt, denn ihr gilt es nur eine Minute."""
        if (a := blick.abbild if blick is not None else self.abbild) is None:
            return
        b = blick or getattr(self.augen, "blick", None)  # ohne Foto von diesem Bildschirm weiss er nicht, wo dort Text steht
        s = self._sicht(a, maus=False, blick=blick) if b is not None and b.dicht is not None and (b.abbild.links, b.abbild.oben) == (a.links, a.oben) else None
        neu = {"art": "inhalt", "links": a.links, "oben": a.oben, "feld": [ZELLE * a.breite / a.bild_breite, ZELLE * a.hoehe / a.bild_hoehe], "spalten": s.last.shape[1], "voll": s.als_karte()} if s is not None else None
        if neu != self._gesagt_inhalt or neu is not None and (nochmal or blick is not None):
            self._gesagt_inhalt = neu
            self.buehne.sende({**neu, **({"frei": True} if blick is not None else {})} if neu else {"art": "inhalt", "spalten": 0})

    # -- die Figur, wenn sie ruht --
    _unter_ihr: tuple = (None, None, -1e9)  # (was zuletzt unter ihr lag, wofür er schon nachsah, wann er zuletzt nachsah)
    _stueck: tuple = (True, -1e9)  # (stand dort beim letzten Blick etwas, und wann war der)
    _figur_blick = -1e9
    _figur_faden = None

    def figur_frei(self) -> None:
        """Aus der Tastenschleife: Liegt unter der ruhenden Figur jetzt ein anderes Fenster, oder steht dort, wo eben noch nichts war, auf einmal etwas (er rollte, eine Seite lud), sieht er einmal nach, ob sie
        Text verdeckt, auch neben einer Tafel. Nicht, solange er arbeitet oder erklärt, der Nutzer eine Tafel herüberzieht, ein Spiel oder ein Film den Bildschirm füllt, und nie, wo der Nutzer sie selbst
        hingestellt hat. In einem eigenen Faden: An der Schleife hängt der Notstopp."""
        jetzt = time.monotonic()
        if jetzt - self._figur_blick < FIGUR_S or self._figur_faden is not None and self._figur_faden.is_alive():
            return
        self._figur_blick, liegt = jetzt, self._liegt
        if liegt is None or getattr(self.buehne, "figur_ort", None) is None or self._war is not None or self._klein or self._hergeholt and self._nach_tafel is None and self._fort != self._heim or \
                self.karte_offen() or self.selbst_gewaehlt(liegt[:2]) or getattr(self, "erklaert", False) or self._haelt_tafel():
            return
        self._figur_faden = threading.Thread(target=self._sieh_unter_sie, args=(liegt,), daemon=True, name="figur_frei")
        self._figur_faden.start()

    def _sieh_unter_sie(self, liegt: tuple) -> None:
        try:
            x, y, r = self.buehne.figur_ort
            a, (lage, fertig, um) = self._als_abbild(liegt), self._unter_ihr
            if not a.drin(x, y) or self.wie_immer() or self.fuellt_alles():
                return
            f = next((f for f in _echte(self.haende.fenster()) if f.links <= x < f.rechts and f.oben <= y < f.unten), None)
            hier = (round(x), round(y), getattr(f, "hwnd", 0), f.titel, f.links, f.oben, f.rechts, f.unten) if f is not None else None
            if hier != lage:  # eben erst: Er sieht nach, wenn es stehen bleibt
                self._unter_ihr = (hier, fertig, um)
            elif hier is not None and time.monotonic() - um > FIGUR_FOTO_S and (hier != fertig or self._kam_dazu(a, x, y, r)) and (blick := self.augen.sieh_nach(a)) is not None:
                self._unter_ihr, self._stueck = (hier, hier, time.monotonic()), (self._steht_da(a, x, y, r) is not False, time.monotonic())
                if self._liegt == liegt and self._war is None:
                    self.sag_inhalt(blick)
        except Exception as e:  # noqa: BLE001  dann bleibt sie, wo sie ist
            self._unter_ihr = (None, self._unter_ihr[1], time.monotonic())
            self.protokoll.schreibe("fehler", name="figur_frei", grund=repr(e)[:200])

    def _steht_da(self, a, x: float, y: float, r: float) -> bool | None:
        """Steht in dem Stück Bildschirm unter ihr etwas? Nur dieses Stück, und nur gezählt. None: Es geht gerade nicht."""
        k = (max(x - r, a.links), max(y - r, a.oben), min(x + r, a.links + a.breite), min(y + r, a.oben + a.hoehe))
        try:
            n = max(round(2 * a.breite / a.bild_breite), 1)
            return float(gefuellt(self.augen.schau(k)[::n, ::n].mean(2).astype(np.int16)).mean()) > STEHT_DA
        except OSError:
            return None

    def _kam_dazu(self, a, x: float, y: float, r: float) -> bool:
        """Dasselbe Fenster wie beim letzten Nachsehen: Steht unter ihr jetzt etwas, wo davor nichts war? Stand schon etwas da und sie blieb, war nirgends mehr Platz."""
        war, um = self._stueck
        if time.monotonic() - um <= FIGUR_STUECK_S or (da := self._steht_da(a, x, y, r)) is None:
            return False
        self._stueck = (da, time.monotonic())
        return da and not war

    # -- eine neue Tafel --
    def _bei_hier(self) -> list | None:
        """Die Stelle, zu der sie gehört, wenn sie auf diesem Bildschirm liegt: Dort bleibt es frei."""
        bei, a, b = self._sinn[1], self.abbild, self._abbild
        return bei if bei is not None and a is not None and b is not None and (a.links, a.oben) == (b.links, b.oben) else None

    def _tafelwahl(self, formen: list[dict], art: str, zeigt=(), nur_eigene: bool = False) -> Wahl | None:
        a = self.abbild
        if (sicht := self._sicht(a)) is None:
            return None
        s = self._stand
        stand = s[2] if s and s[0] == (a.links, a.oben) and time.monotonic() - s[1] < STAND_S and self._bei_hier() is None else None
        return Wahl(sicht, self._wozu(formen, art, zeigt), self._bei_hier(), stand, nur_eigene)

    def _bleibt_dort(self) -> tuple[float, float] | None:
        """Hier will er alle Tafeln auf diesem Bildschirm haben (Mitte, Bildpixel)."""
        a = self.abbild
        return (self._immer_dort[1][0] * a.bild_breite, self._immer_dort[1][1] * a.bild_hoehe) if self._immer_dort and self._immer_dort[0] == (a.links, a.oben) else None

    @an_der_tafel
    def tafel_immer(self, an: bool) -> bool:
        """"Bleib da", "immer hier": Die nächsten kommen dorthin, wo die jetzige steht. an False: Jede sucht sich wieder selbst den Ort. False: Es steht keine da."""
        if not an:
            self._immer_dort, self.tafel_wo = None, ""
            return True
        if (t := self._gemeinte()) is None:
            return False
        a = self.abbild
        self._immer_dort, self.tafel_wo = ((a.links, a.oben), ((t["x"] + t["x2"]) / 2 / a.bild_breite, (t["y"] + t["y2"]) / 2 / a.bild_hoehe)), ""
        return True

    @staticmethod
    def _verschoben(t: dict, feld: list) -> bool:
        """Hat er sie nur verschoben, nicht an einer Ecke gezogen? Dann darf sie dort noch wachsen."""
        return abs((feld[2] - feld[0]) - (t["x2"] - t["x"])) < 0.02 * (t["x2"] - t["x"]) and abs((feld[3] - feld[1]) - (t["y2"] - t["y"])) < 0.02 * (t["y2"] - t["y"])

    def _waechst(self, t: dict) -> Wahl | None:
        """Sie braucht mehr Platz: nur dorthin, wo sie nicht viel mehr zudeckt als jetzt schon. None: überall."""
        if self.tafel_wo or (sicht := self._sicht(self.abbild)) is None:
            return None
        r = [t[k] for k in ("x", "y", "x2", "y2")]
        stand = ("", ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2), 0.0)
        return Wahl(sicht, stand=stand, hoechstens=9.0) if self._sinn[0] == "haupt" else Wahl(sicht, stand=stand, hoechstens=max(sicht.stoert(r) + 0.1, FREI), schont=sicht.stoert(r, True) <= 0.03)

    def _merke_stand(self, t: dict, wahl: Wahl, seit: float) -> None:
        a, wie = self.abbild, wahl.wie
        self._stand = ((a.links, a.oben), time.monotonic(), (wahl.stufe[0], ((t["x"] + t["x2"]) / 2, (t["y"] + t["y2"]) / 2), wahl.stufe[1]))
        if (neu := (wie, self._sinn[0], (a.links, a.oben), t["x"], t["y"], t["x2"], t["y2"])) != self.__dict__.get("_gesagt_wie"):  # geplant wird oft mehrmals
            self._gesagt_wie = neu
            self.protokoll.schreibe("tafel_ort", wie=wie, sinn=self._sinn[0], groesse=t.get("groesse", ""), ms=round((time.perf_counter() - seit) * 1000, 1))

    def _anderer_schirm(self, formen: list[dict], art: str) -> tuple | None:
        """Hier hat sie keinen freien Platz, und auf einem anderen Bildschirm stört sie niemanden: seine Ecke. None: Sie bleibt hier."""
        hier = self._abbild
        if self.tafel_wo or self._immer_dort or self._wozu(formen, art) == "daneben" or len(alle := self._alle()) < 2 or (sicht := self._sicht(hier)) is None:
            return None
        g, haupt = grob(formen, art), self._wozu(formen, art) == "haupt"

        def passt(s: Sicht, a, hoechstens: float) -> bool:
            with self._auf(a):
                fuss = self._fuss()
            b, h = tafelmass(g, a.bild_breite, a.bild_hoehe, fuss)
            mal = (1.0,) if g in AM_RAND else (1.0, *KLEINER)
            return any(s.finde(b * m, h * m, grenzen_fuer(g, a.bild_breite, a.bild_hoehe, fuss), (), stammplatz(g, a.bild_breite, a.bild_hoehe), hoechstens) is not None for m in mal)
        if passt(sicht, hier, 9.0 if haupt else FREI):
            return None
        fenster, maus = self._vorn_zuerst(_echte(self.haende.fenster())), self.haende.cursor()
        flaechen = {tuple(m["bereich"]): m.get("arbeit") for m in self.haende.monitore()}
        vorn = next(iter(fenster), None)
        for s in sorted((s for s in alle if tuple(s[:2]) != (hier.links, hier.oben)), key=lambda s: abs(s[0] - hier.links) + abs(s[1] - hier.oben)):
            l, o, b, h = s
            m = {"bereich": (l, o, l + b, o + h), "arbeit": flaechen.get((l, o, l + b, o + h))}
            a = self._als_abbild(s)
            if ist_frei(m, maus, (vorn.links, vorn.oben, vorn.rechts, vorn.unten) if vorn else None, fenster) and (dort := self._sicht(a, fenster)) is not None and passt(dort, a, LEICHT):
                return l, o
        return None

    # -- eine, die schon steht --
    def tafel_im_weg(self) -> bool:
        """Aus der Tastenschleife: Beginnt der Nutzer unter der Tafel zu schreiben, gleitet sie zur Seite, jede höchstens einmal. Was er selbst dorthin stellte, bleibt."""
        if not self.zeichnungen or (jetzt := time.monotonic()) - self._geschaut < SCHAUT_S:
            return False
        self._geschaut = jetzt
        try:
            return self._weiche_aus()
        except Exception as e:  # noqa: BLE001  an derselben Schleife hängt der Notstopp
            self.protokoll.schreibe("fehler", name="tafel_im_weg", grund=repr(e)[:200])
            return False

    def _weiche_aus(self) -> bool:
        if self._fuehrt or self.tafel_wo or not hasattr(self.haende, "schreibstelle") or (a := self._wo_steht_sie()) is None or not self._tafel_sperre.acquire(blocking=False):
            return False
        try:
            with self._auf(a):
                t = next((t for t in reversed(self._tafeln()) if not t.get("gestellt") and not t.get("wich")), None)
                if t is None or self.wie_immer():
                    return False
                tasten = self.haende.welt.eingaben().tasten
                if self._im_weg is None or self._im_weg[0] != t["nr"]:
                    self._im_weg = (t["nr"], tasten)
                if tasten == self._im_weg[1]:  # seit sie dasteht, tippte er nichts
                    return False
                if self._schreibt is None or self._schreibt[1] < self._geschaut - 2 * SCHAUT_S:
                    self.frag_schreibstelle()
                    return False
                feld = zeile_um(_im_bild(a, self._schreibt[0]))
                mitte = (max(feld[0], 0) + min(feld[2], a.bild_breite)) / 2, (feld[1] + feld[3]) / 2
                if not (t["x"] < mitte[0] < t["x2"] and t["y"] < mitte[1] < t["y2"]):
                    self._im_weg = (t["nr"], tasten)
                    return False
                neu = self._neben(t, feld)
                if neu is None:
                    self._im_weg = (t["nr"], tasten)
                    return False
                self._setze_tafel({**t, "wich": True}, neu, eile=True, merken=False)
                self.protokoll.schreibe("tafel_weicht", grund="schreibt darunter")
                return True
        finally:
            self._tafel_sperre.release()

    def _neben(self, t: dict, feld: list) -> list[int] | None:
        """Wohin sie geht: so nah wie möglich, wo wenig steht, und nur wenn nötig kleiner."""
        a = self.abbild
        if (sicht := self._sicht(a)) is None:
            return None
        b, h, ziel = t["x2"] - t["x"], t["y2"] - t["y"], ((t["x"] + t["x2"]) / 2, (t["y"] + t["y2"]) / 2)
        andere = [[q["x"] - ABSTAND, q["y"] - ABSTAND, q["x2"] + ABSTAND, q["y2"] + ABSTAND] for q in self._tafeln() if q.get("nr") != t.get("nr")]
        for hoechstens in (FREI, LEICHT, 9.0):
            for m in (1.0, 0.85, 0.7, 0.55):
                if (ort := sicht.finde(b * m, h * m, [RAND, RAND, a.bild_breite - RAND, a.bild_hoehe - UNTEN], [feld, *andere], ziel, hoechstens, schont=KAUM if hoechstens <= FREI else 1.0)) is not None:
                    return [round(ort[0]), round(ort[1]), round(ort[0] + b * m), round(ort[1] + h * m)]
        return None

