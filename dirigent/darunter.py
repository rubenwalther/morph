"""Videomodus ohne Blinzeln: Was unter Figur und Zeichnung liegt, kommt aus dem Fenster darunter.

Bis 0.9.1 nahm sich die ganze Bühne für jedes Foto aus der Aufnahme (videomodus.py), und wer aufnahm oder teilte, sah sie blinzeln. Jetzt bleibt sie stehen: Das Foto
entsteht mit ihr, die Seite sagt, wo sie gerade etwas malt (web/buehne.js "decke"), und genau diese Stellen ersetzt er durch das Bild des Fensters, das dort liegt.

Welcher Weg, und warum (verglichen nach dem, was ihre Beschreibung sagt; gemessen wird am PC, "Prüf dich", Prüfung ohneblinzeln):
  SetWindowDisplayAffinity   nimmt die Bühne aus, für jede Aufnahme zugleich: Claude und OBS sehen dasselbe. Genau das ist das Blinzeln. Bleibt der Rückfall.
  Windows.Graphics.Capture   ein Bild je Fenster, auch von Video. Braucht je Fenster eine Sitzung auf der Grafikkarte, das erste Bild kommt erst danach, und Windows malt einen gelben Rand
                             um das Fenster, der sich erst ab Windows 11 und mit Erlaubnis abstellen lässt: Der stünde dann statt des Blinzelns in der Aufnahme. Dazu neue Pakete.
  Magnification-API          kann Fenster ausschliessen. MagSetImageScalingCallback, das einzige, was die Pixel hergibt, gilt seit Windows 7 als veraltet, und Chromium
                             (screen_capturer_win_magnifier) nimmt den Weg bei mehr als einem Bildschirm nicht, weil er dort abstürzen kann. Hier stehen zwei.
  PrintWindow (gewählt)      gibt das Bild eines Fensters, auch wo etwas darüber liegt, mit PW_RENDERFULLCONTENT (ab Windows 8.1) auch von Browsern. Nichts blinkt, kein Rand, kein neues Paket.
                             Es fragt das Programm selbst: Hängt das, wartet er nicht (FRIST_S). Manches gibt nur Schwarz her (Video auf der Grafikkarte, geschützte Fenster).

Darum glaubt er einem Fenster sein Bild nie einfach so. Rund um jede Stelle steht unverdeckt, was wirklich auf dem Bildschirm ist: Nur wenn das Fenster dort dasselbe zeigt, gilt sein Bild auch
unter der Figur. Sonst wird die Stelle grau und schraffiert. So sieht Claude nie seine eigene Zeichnung als Inhalt, und nie den Inhalt eines Fensters, das gar nicht zu sehen ist.
Gesperrte Fenster fragt er nie nach ihrem Bild; schwarz werden sie danach wie immer (augen.py).

Reine Logik mit numpy, bis auf Fensterbilder: Dort steht Windows. LIEF NOCH NIE UNTER WINDOWS.
"""
from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from .videomodus import ZIEHT_UM, KeinErsatz

RAND = 6  # so viele echte Pixel rund um das, was die Seite meldet, gelten noch als bedeckt
BAND = 16  # und so breit ist der Streifen darum herum, an dem er nachsieht, ob das Bild des Fensters stimmt
GENUG = 60  # weniger unverdeckte Punkte beweisen nichts
GLEICH, ANTEIL = 12, 0.86  # so weit darf ein Punkt abweichen, und so viele müssen stimmen (ein blinkender Cursor, eine laufende Zahl)
TIEF = 6  # so viele Fenster tief sucht er höchstens, und nur durch durchsichtige hindurch
GRAU, STRICH = (128, 128, 128), (156, 156, 156)  # die Stelle, unter die er nicht sehen konnte
UMZUG_S = 1.2  # so lange wartet ein Foto darauf; gemessen dauert es rund 0.35 s
ZU_VIEL = 0.05  # ist mehr als dieser Teil eines Bildes grau, macht er es lieber nochmals auf die alte Art: Blinzeln ist besser als blind


@dataclass(frozen=True)
class Fensterbild:
    feld: np.ndarray  # [Zeile, Spalte, BGRA]
    links: int
    oben: int

    def stueck(self, l: int, o: int, r: int, u: int) -> np.ndarray | None:
        """Dieser Teil des Bildschirms; None, wenn das Bild nicht so weit reicht."""
        x, y = l - self.links, o - self.oben
        if x < 0 or y < 0 or x + r - l > self.feld.shape[1] or y + u - o > self.feld.shape[0]:
            return None
        return self.feld[y:y + u - o, x:x + r - l, :3]


@dataclass
class Zahlen:
    """Fürs Protokoll und für "Prüf dich"."""
    stellen: int = 0
    fenster: int = 0
    grau: int = 0  # Pixel
    decke: int = 0
    anteil_grau: float = 0.0
    warum: list[str] = field(default_factory=list)


def _schnitt(a, b):
    l, o, r, u = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (l, o, r, u) if r > l and u > o else None


def _weiter(a, um: int):
    return a[0] - um, a[1] - um, a[2] + um, a[3] + um


def zusammen(kaesten, um: int) -> list[tuple[list, tuple]]:
    """Was nah beieinander liegt, gehört zusammen: [(die Kästen, der Kasten um alle)]."""
    gruppen: list[tuple[list, tuple]] = []
    for k in kaesten:
        neu, dort = [k], tuple(k)
        rest = []
        for g, um_g in gruppen:
            if _schnitt(_weiter(um_g, um), _weiter(dort, um)):
                neu += g
                dort = (min(dort[0], um_g[0]), min(dort[1], um_g[1]), max(dort[2], um_g[2]), max(dort[3], um_g[3]))
            else:
                rest.append((g, um_g))
        gruppen = [*rest, (neu, dort)]
        # die grössere Gruppe trifft vielleicht eine, die vorher allein stand
        while (treffer := next((i for i, (_, a) in enumerate(gruppen[:-1]) if _schnitt(_weiter(a, um), _weiter(gruppen[-1][1], um))), None)) is not None:
            g, a = gruppen.pop(treffer)
            h, b = gruppen.pop()
            gruppen.append((g + h, (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))))
    return gruppen


def verbinde(davor, danach) -> list[tuple[int, int, int, int]]:
    """Wo die Bühne zwischen zwei Blicken gemalt haben kann: beides, und wo sich etwas bewegt hat (derselbe Name), auch der Weg dazwischen. Je Eintrag (Name, l, o, r, u)."""
    alt, aus = {n: k for n, *k in davor if n}, [tuple(k) for _, *k in davor]
    for n, *k in danach:
        aus.append(tuple(k))
        if n and n in alt and alt[n] != k:
            a = alt[n]
            aus.append((min(a[0], k[0]), min(a[1], k[1]), max(a[2], k[2]), max(a[3], k[3])))
    return list(dict.fromkeys(aus))


def maske(form: tuple[int, int], kaesten, l: int, o: int, um: int = RAND) -> np.ndarray:
    """Welche Pixel eines Fotos mit der Ecke (l, o) bedeckt sind."""
    m = np.zeros(form, bool)
    for a, b, c, d in kaesten:
        m[max(b - um - o, 0):max(d + um - o, 0), max(a - um - l, 0):max(c + um - l, 0)] = True
    return m


def stimmt(foto: np.ndarray, fenster: np.ndarray) -> bool:
    """Zeigen beide an diesen Punkten dasselbe? foto, fenster: [Punkt, BGR]. Läuft dort ein Video, ist das Bild des Fensters einen Augenblick jünger: Dann genügt, dass es im Ganzen
    stimmt. Eine einfarbige Fläche beweist das nie, sie muss Punkt für Punkt gleich sein."""
    a, b = foto.astype(np.int16), fenster.astype(np.int16)
    weit = np.abs(a - b).max(axis=1)
    if float((weit <= GLEICH).mean()) >= ANTEIL:
        return True
    x, y = a.mean(axis=1), b.mean(axis=1)
    if x.std() < 12 or y.std() < 12:
        return False
    return float(np.corrcoef(x, y)[0, 1]) > 0.93 and float(np.abs(a - b).mean()) < 14


def _zellen(kasten, fenster) -> dict[tuple[int, ...], list[tuple]]:
    """Den Kasten so zerlegen, dass über jedem Stück überall dieselben Fenster liegen: {(Nummern, vorderstes zuerst): Stücke}."""
    l, o, r, u = kasten
    xs, ys = {l, r}, {o, u}
    for f in fenster:
        xs |= {v for v in (f.links, f.rechts) if l < v < r}
        ys |= {v for v in (f.oben, f.unten) if o < v < u}
    xs, ys, aus = sorted(xs), sorted(ys), {}
    for a, c in zip(xs, xs[1:]):
        for b, d in zip(ys, ys[1:]):
            da = tuple(i for i, f in enumerate(fenster) if f.links <= a and c <= f.rechts and f.oben <= b and d <= f.unten)
            aus.setdefault(da, []).append((a, b, c, d))
    return aus


def schraffiere(feld: np.ndarray, wo: np.ndarray) -> None:
    """Grau mit schrägen Strichen: So sieht kein Fenster aus, und Claude erkennt, dass er dort nichts sieht."""
    zeile, spalte = np.nonzero(wo)
    feld[zeile, spalte, :3] = np.where(((zeile + spalte) % 14 < 2)[:, None], np.array(STRICH, np.uint8), np.array(GRAU, np.uint8))


def ersetze(feld: np.ndarray, ecke: tuple[int, int], kaesten, fenster, bild_von, durchsichtig=lambda f: False, schwarz=lambda f: False) -> Zahlen:
    """Ändert feld ([Zeile, Spalte, BGRA], echte Pixel, oben links bei ecke) an Ort und Stelle. kaesten: wo die Bühne malt. fenster: alle anderen, vorderstes zuerst (Fenster mit links, oben,
    rechts, unten). bild_von(f): sein Fensterbild oder None. schwarz(f): ist gesperrt, wird ohnehin geschwärzt und nie gefragt."""
    (l0, o0), (hoehe, breite) = ecke, feld.shape[:2]
    alles, z = (l0, o0, l0 + breite, o0 + hoehe), Zahlen()
    drauf = [s for k in kaesten if (s := _schnitt(_weiter(k, RAND), alles))]
    if not drauf:
        return z
    offen = [f for f in fenster if not getattr(f, "klein", False) and _schnitt((f.links, f.oben, f.rechts, f.unten), alles)]
    if len(offen) > 40:  # das Zerlegen wächst mit jedem Fenster; der Schreibtisch ganz zuunterst bleibt dabei
        offen = [*offen[:39], offen[-1]]
    bilder: dict[int, Fensterbild | None] = {}
    glaubt: set[int] = set()  # diese Fenster zeigten in diesem Foto schon einmal genau, was auf dem Bildschirm steht
    spaeter, bedeckt = [], maske(feld.shape[:2], drauf, l0, o0, 0)
    z.decke = int(bedeckt.sum())
    ueberall: dict = {}

    def hier(k) -> tuple[slice, slice]:
        return slice(k[1] - o0, k[3] - o0), slice(k[0] - l0, k[2] - l0)

    def hole(i: int) -> Fensterbild | None:
        if i not in bilder:
            bilder[i] = bild_von(offen[i])
        return bilder[i]

    def teile_von(i: int, stuecke) -> list[np.ndarray]:
        """Das Bild des Fensters in diesen Stücken; leer, wenn es eines davon nicht hergibt."""
        teile = [b.stueck(*s) for s in stuecke] if (b := hole(i)) is not None else []
        return [] if any(t is None for t in teile) else teile

    def nimm(i: int, stuecke) -> None:
        for s, t in zip(stuecke, teile_von(i, stuecke)):
            wo = bedeckt[hier(s)]
            feld[hier(s)][:, :, :3][wo] = t[wo]

    def punkte(i: int, stuecke, ringe) -> tuple[np.ndarray, np.ndarray]:
        """An den unverdeckten Punkten: was auf dem Bildschirm steht und was das Fenster von sich zeigt."""
        teile = teile_von(i, stuecke)
        return np.concatenate([feld[hier(s)][:, :, :3][r] for s, r in zip(stuecke, ringe)]), np.concatenate([t[r] for t, r in zip(teile, ringe)])

    def auch_im_ganzen(i: int, liegen) -> bool:
        """Unter einem durchsichtigen Fenster genügt der Streifen nicht: Ist es dort nur weiss, passte jedes weisse Fenster. Es muss überall stimmen, wo dieselben Fenster übereinander liegen,
        und dort muss auch etwas zu sehen sein."""
        if not ueberall:
            ueberall.update(_zellen(alles, offen))
        stuecke = ueberall.get(liegen, [])
        if not teile_von(i, stuecke):
            return False
        schritt = max(int((sum((c - a) * (d - b) for a, b, c, d in stuecke) / 20_000) ** 0.5), 1)
        foto, dort = punkte(i, stuecke, [_raster(~bedeckt[hier(s)], schritt) for s in stuecke])
        return len(foto) >= GENUG and float(foto.mean(axis=1).std()) >= 6 and stimmt(foto, dort)

    for gruppe, um_alle in zusammen(drauf, BAND):
        z.stellen += 1
        kasten = _schnitt(_weiter(um_alle, BAND), alles)
        nah = maske((kasten[3] - kasten[1], kasten[2] - kasten[0]), gruppe, kasten[0], kasten[1], BAND) & ~bedeckt[hier(kasten)]
        for liegen, stuecke in _zellen(kasten, offen).items():
            if not any(bedeckt[hier(s)].any() for s in stuecke):
                continue
            if any(schwarz(offen[i]) for i in liegen):  # wird gleich geschwärzt, auch wo etwas darüber liegt
                for s in stuecke:
                    feld[hier(s)][bedeckt[hier(s)]] = 0
                continue
            ringe = [nah[s[1] - kasten[1]:s[3] - kasten[1], s[0] - kasten[0]:s[2] - kasten[0]] for s in stuecke]
            fertig, warum = False, "kein Fenster"
            for tiefe, i in enumerate(liegen[:TIEF]):
                if not teile_von(i, stuecke):
                    warum = "gibt kein Bild"
                elif sum(int(r.sum()) for r in ringe) < GENUG:
                    warum = "ringsum nichts zu sehen"
                    if tiefe == 0:
                        spaeter.append((i, stuecke))
                        fertig = True
                        break
                elif stimmt(*punkte(i, stuecke, ringe)) and (tiefe == 0 or auch_im_ganzen(i, liegen)):
                    glaubt.add(i)
                    nimm(i, stuecke)
                    fertig = True
                    break
                else:
                    warum = "zeigt etwas anderes"
                if not durchsichtig(offen[i]):  # was darunter liegt, verdeckt es: Das steht nicht auf dem Bildschirm und gehört auf kein Bild
                    break
            if not fertig:
                z.warum.append(warum)
                spaeter.append((None, stuecke))
    for i, stuecke in spaeter:  # ringsum war nichts zu sehen: Es gilt nur, was sich anderswo in diesem Foto bewährt hat
        if i is not None and i in glaubt:
            nimm(i, stuecke)
            continue
        if i is not None:
            z.warum.append("ringsum nichts zu sehen")
        for s in stuecke:
            schraffiere(feld[hier(s)], bedeckt[hier(s)])
            z.grau += int(bedeckt[hier(s)].sum())
    z.fenster = sum(b is not None for b in bilder.values())
    z.anteil_grau = z.grau / max(hoehe * breite, 1)
    return z


def _raster(wo: np.ndarray, schritt: int) -> np.ndarray:
    aus = np.zeros_like(wo)
    aus[::schritt, ::schritt] = wo[::schritt, ::schritt]
    return aus


class Decke:
    """Für genau ein Foto (videomodus.Vorhang.fuer_foto): Wo die Bühne davor malte, weiss sie schon; danach fragt sie nochmals und räumt auf."""

    def __init__(self, darunter: "Darunter", davor: list, frist_s: float):
        self.darunter, self.davor, self.frist_s, self.zahlen = darunter, davor, frist_s, None

    def _kaesten(self) -> list[tuple[int, int, int, int]]:
        danach = self.darunter.wo(self.frist_s)
        alle, self.davor = verbinde(self.davor, danach), danach  # für den nächsten Blick derselben Schleife (augen.ruhe)
        return alle

    def nur_maske(self, form: tuple[int, int], ecke: tuple[int, int]) -> np.ndarray:
        """Zum blossen Vergleichen: Diese Pixel zählen nicht. Dafür braucht es kein Bild von darunter."""
        return maske(form, self._kaesten(), *ecke)

    def raeume(self, bgra, groesse: tuple[int, int], ecke: tuple[int, int], fenster, schwarz) -> bytes:
        """Das Rohbild ohne die Bühne. fenster: Liste von danach, schwarz(f): gesperrt."""
        d, kaesten = self.darunter, self._kaesten()
        try:
            feld = np.frombuffer(bgra, np.uint8).reshape(groesse[1], groesse[0], 4).copy()
            self.zahlen = ersetze(feld, ecke, kaesten, [*fenster, *d.bilder.schreibtisch()], d.bilder, d.bilder.durchsichtig, schwarz)
        except Exception as e:  # noqa: BLE001  ein Fenster ging mittendrin zu, oder der Speicher reicht nicht: Dann der alte Weg, nie ein halbes Bild
            raise KeinErsatz(f"{type(e).__name__}: {e}"[:120]) from e
        d.zuletzt = self.zahlen
        if self.zahlen.anteil_grau > ZU_VIEL:
            raise KeinErsatz("zu viel bliebe grau: " + ", ".join(sorted(set(self.zahlen.warum)))[:120])
        return feld.tobytes()


class Darunter:
    """Gehört dem Vorhang (videomodus.py). buehne.frage({"art": "decke"}) antwortet mit [(Name, l, o, r, u), ...] in echten Pixeln."""

    uhr, schlafe = staticmethod(time.monotonic), staticmethod(time.sleep)

    def __init__(self, buehne, bilder):
        self.buehne, self.bilder, self.zuletzt = buehne, bilder, None
        self.auch: list = []  # weitere eigene Fenster, die in Aufnahmen zu sehen sind und auf keinem Bild für Claude sein dürfen (etwa Add-ons): je () -> [(Name, l, o, r, u)]

    def wo(self, frist_s: float, ruhig: bool = False) -> list[tuple]:
        """ruhig: erst, wenn auch gemalt ist, was sie eben noch änderte. Was sie in demselben Augenblick wegnahm, steht sonst noch auf dem Bildschirm."""
        ende = self.uhr() + UMZUG_S
        while isinstance(a := self.buehne.frage({"art": "decke", "ruhig": ruhig}, frist_s), dict) and a.get("grund") == ZIEHT_UM and self.uhr() < ende:
            self.schlafe(0.03)  # sie wechselt eben den Bildschirm, etwa zur Karte: gleich weiss sie es wieder. Ausblenden müsste sie sich sonst genau dann, wenn alle hinsehen
        k = a.get("decke") if isinstance(a, dict) and a.get("ok") is True else None
        if not isinstance(k, list):
            raise KeinErsatz("die Bühne sagt nicht, wo sie malt: " + (str(a.get("grund") or "?")[:60] if isinstance(a, dict) else "keine Antwort"))
        return [(str(n), int(l), int(o), int(r), int(u)) for n, l, o, r, u in (*k, *(e for wo in self.auch for e in wo()))]

    def beginne(self, frist_s: float, ruhig: bool = True) -> Decke:
        return Decke(self, self.wo(frist_s, ruhig), frist_s)


# -- Windows -----------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Schreibtisch:
    hwnd: int
    titel: str
    prozess: str
    links: int
    oben: int
    rechts: int
    unten: int
    klein: bool = False


class Fensterbilder:
    """Das ganze Bild eines Fensters, auch wo etwas darüber liegt: PrintWindow mit PW_RENDERFULLCONTENT. Jeder Aufruf in einem eigenen Faden mit Frist, denn das Programm malt selbst: Hängt es,
    käme der Aufruf nie zurück."""
    FRIST_S, PAUSE_S = 0.35, 30.0
    GROSS = 12_000 * 8_000  # Pixel; darüber stimmt etwas nicht

    def __init__(self, w=None, uhr=time.monotonic):
        self.w, self.uhr = w, uhr
        self._ohne: dict[int, float] = {}  # hwnd -> bis wann er es nicht mehr fragt
        self._haengt: dict[int, threading.Thread] = {}
        if w is not None:
            self._vorbereiten()

    def _vorbereiten(self) -> None:
        import ctypes as C
        u, h = self.w.user32, C.c_void_p
        self.C, self.gdi = C, C.WinDLL("gdi32", use_last_error=True)
        for lib, name, res, args in [
                (u, "PrintWindow", C.c_int, [h, h, C.c_uint]), (u, "GetDC", h, [h]), (u, "ReleaseDC", C.c_int, [h, h]), (u, "IsHungAppWindow", C.c_int, [h]), (u, "GetShellWindow", h, []),
                (u, "GetWindowLongPtrW", C.c_ssize_t, [h, C.c_int]),
                (self.gdi, "CreateCompatibleDC", h, [h]), (self.gdi, "DeleteDC", C.c_int, [h]), (self.gdi, "SelectObject", h, [h, h]), (self.gdi, "DeleteObject", C.c_int, [h]), (self.gdi, "GdiFlush", C.c_int, []),
                (self.gdi, "CreateDIBSection", h, [h, C.c_void_p, C.c_uint, C.POINTER(C.c_void_p), h, C.c_uint32])]:
            f = getattr(lib, name)
            f.restype, f.argtypes = res, args

    def durchsichtig(self, f) -> bool:
        """Kann man durch dieses Fenster hindurchsehen? Überlagerungen von Grafikkarte und Spielen liegen oft leer über dem ganzen Bildschirm."""
        if self.w is None:
            return False
        try:
            return bool(self.w.user32.GetWindowLongPtrW(f.hwnd, -20) & (0x80000 | 0x20 | 0x200000))  # WS_EX_LAYERED, TRANSPARENT, NOREDIRECTIONBITMAP
        except OSError:
            return False

    def schreibtisch(self) -> list:
        """Ganz zuunterst: das Hintergrundbild mit den Symbolen."""
        if self.w is None:
            return []
        try:
            hwnd, r = self.w.user32.GetShellWindow(), self.w.RECT()
            if not hwnd or not self.w.user32.GetWindowRect(hwnd, self.C.byref(r)):
                return []
            return [_Schreibtisch(hwnd, "Program Manager", "explorer.exe", r.left, r.top, r.right, r.bottom)]
        except OSError:
            return []

    def __call__(self, f) -> Fensterbild | None:
        hwnd, jetzt = getattr(f, "hwnd", 0), self.uhr()
        if not hwnd or self._ohne.get(hwnd, -1e9) > jetzt:
            return None
        if (alt := self._haengt.get(hwnd)) is not None:
            if alt.is_alive():
                return None
            del self._haengt[hwnd]
        aus: list = []

        def lauf():
            try:
                aus.append(self._bild(hwnd))
            except Exception:  # noqa: BLE001  ein Fenster, das eben zuging, oder Windows gibt keinen Speicher her: Dann gibt es kein Bild
                pass
        faden = threading.Thread(target=lauf, daemon=True)
        faden.start()
        faden.join(self.FRIST_S)
        if faden.is_alive():
            self._haengt[hwnd] = faden
        if not aus or aus[0] is None:
            self._ohne = {h: t for h, t in self._ohne.items() if t > jetzt} | {hwnd: jetzt + self.PAUSE_S}
            return None
        return aus[0]

    def _bild(self, hwnd) -> Fensterbild | None:
        C, u, g, r = self.C, self.w.user32, self.gdi, self.w.RECT()
        if u.IsHungAppWindow(hwnd) or not u.GetWindowRect(hwnd, C.byref(r)):
            return None
        b, h = r.right - r.left, r.bottom - r.top
        if b < 1 or h < 1 or b * h > self.GROSS:
            return None
        kopf = (C.c_uint32 * 10)()  # BITMAPINFOHEADER, 32 Bit, oben zuerst (negative Höhe)
        kopf[0], kopf[1], kopf[2], kopf[3] = 40, b, (-h) & 0xFFFFFFFF, 1 | 32 << 16
        dc = u.GetDC(None)
        speicher, bits = g.CreateCompatibleDC(dc), C.c_void_p()
        bild = g.CreateDIBSection(dc, C.byref(kopf), 0, C.byref(bits), None, 0)
        u.ReleaseDC(None, dc)
        try:
            if not speicher or not bild or not bits.value:
                return None
            davor = g.SelectObject(speicher, bild)
            ok = u.PrintWindow(hwnd, speicher, 2)  # PW_RENDERFULLCONTENT
            g.GdiFlush()
            feld = np.frombuffer((C.c_ubyte * (b * h * 4)).from_address(bits.value), np.uint8).reshape(h, b, 4).copy() if ok else None
            g.SelectObject(speicher, davor)
            return Fensterbild(feld, r.left, r.top) if feld is not None and feld[::5, ::5, :3].any() else None  # ganz schwarz: Das Programm malt auf der Grafikkarte und gibt nichts her
        finally:
            if bild:
                g.DeleteObject(bild)
            if speicher:
                g.DeleteDC(speicher)


def fuer_windows(buehne) -> Darunter | None:
    """None, wo es kein PrintWindow gibt."""
    if sys.platform != "win32":
        return None
    from . import windows
    return Darunter(buehne, Fensterbilder(windows))
