"""Ein Discord, das lebt: Es reagiert auf Tasten, Text und Klicks, und es ist so träge und so wortkarg wie das echte. uia.py und die Werkzeuge laufen dabei selbst, die Uhr ist gestellt.

Belegt (ein Protokoll vom 23.12.2026, 22:57:15 bis 22:57:45):
- Strg+K öffnet den Quick Switcher: Der Cursor steht in einer combobox "Quick Switcher"; steht dort Text, meldet Windows als Fokus den obersten Treffer (listitem "Alex, Benutzer, alexkaa").
- Neben der Trefferliste nennt Windows überall nur ein window "Quick Switcher", auch dort, wo dahinter die Liste der Gespräche liegt.
- Oben rechts nennt Windows neben "Sprachanruf starten" (button) eine group ohne Namen.
- Der Titel des Fensters nannte zwei Sekunden nach dem Klick auf eine Person noch die davor.
Angenommen: "Name (Direktnachricht)" in der Liste links, "Verbindung trennen" während eines Anrufs, dass das Feld "Nachricht an @..." gleich mit dem Gespräch wechselt, und alle Zeiten ausser der des Titels.
Die Namen sind erfunden.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import programme as pr  # noqa: E402
from dirigent import empfaenger, konfig, uia, werkzeuge  # noqa: E402
from dirigent.pfoertner import glatt  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

R = konfig.lies().regeln
SCHIRM = (0, 0, 1720, 1000)
# Wo etwas liegt, wie im Protokoll: Dorthin klickte Claude damals nach dem Bild
NEBEN_DEM_FENSTER, ERSTER_TREFFER, OHNE_NAMEN, ANRUF = (88, 180), (758, 325), (1611, 28), (1489, 28)
TITEL_S, GESPRAECH_S, LEISTE_S, TREFFER_S, ZU_S = 2.6, 0.3, 0.5, 0.25, 0.3  # so lange hinken Titel, Gespräch, Leiste oben und Trefferliste nach; und so lange geht der Quick Switcher zu
KENNT = {"Nora": "nora.k", "Tom": "tomate", "Drachenmir": "drachenmir", "alexander": "xander_b", "Alex": "alexkaa", "Lea": "lea_m", "Leander": "leander99"}
WINDOWS_S, SUCHE_S, ALLES_S = 0.015, 0.05, 0.25  # was es ungefähr kostet, eine Stelle zu fragen, Windows nach einem Namen suchen zu lassen, und alles zu holen. Geschätzt: Der ganze Auftrag samt `elemente` brauchte im Protokoll 0.42 s
RUNDE_S = 0.9  # so lange brauchte Claude im Protokoll im Schnitt für eine weitere Antwort (17 Aufrufe, 12.1 s Modell, ohne die ersten beiden)


class Uhr:
    def __init__(self): self.t = 1000.0
    def monotonic(self): return self.t
    perf_counter = monotonic
    time = monotonic
    def sleep(self, s): self.t += max(s, 0.0005)
    def strftime(self, *a): return "12:00"


class Discord(pr.Programm):
    """zuletzt (leute): die Gespräche in der Liste links, das oberste zuerst; offen: welches gerade offen ist. englisch: wie das englische Discord."""

    def __init__(self, uhr, offen="Nora", zuletzt=("Nora", "Tom", "Drachenmir"), kennt=None, englisch=False, stumm=False, im_anruf=False, entwurf="", stumme_leiste=False, werte=True, luegt=False):
        self.uhr, self.kennt, self.leute, self.en, self.werte = uhr, dict(KENNT if kennt is None else kennt), list(zuletzt), englisch, werte
        self.luegt = luegt  # es nennt sein Textfeld immer leer
        self.offen, self.davor, self.seit = offen, offen, -1e9  # seit: wann das Gespräch zuletzt gewechselt hat
        self.suche: str | None = None  # was im Quick Switcher steht; None: Er ist zu
        self.gesucht_seit, self.alte_suche, self.zu_ab = -1e9, "", None
        self.stumm, self.im_anruf, self.leiste_stumm = stumm, im_anruf, stumme_leiste
        self.entwurf, self.gesendet, self.angerufen, self.gedrueckt = entwurf, [], [], []
        self._baum = (None, None)
        super().__init__(7, "Discord.exe", "", kasten=SCHIRM, framework="Chrome", klasse="Chrome_WidgetWin_1")

    # -- was gerade gilt
    @property
    def titel(self): return f"@{self.davor if self.uhr.t - self.seit < TITEL_S else self.offen} - Discord"
    @titel.setter
    def titel(self, _): pass

    def gespraech(self): return self.davor if self.uhr.t - self.seit < GESPRAECH_S else self.offen

    def treffer(self):
        t = glatt(self.suche if self.uhr.t - self.gesucht_seit >= TREFFER_S else self.alte_suche).replace(" ", "").replace("_", "")
        if not t:
            return self.leute
        return sorted((n for n in self.kennt if t in f"{n} {self.kennt[n]}".lower().replace("_", "").replace(".", "")), key=lambda n: (-len(n), n))[:6]  # nicht nach Güte: wie im Protokoll, wo "alexander" zuoberst stand

    def offen_switcher(self):
        if self.zu_ab is not None and self.uhr.t >= self.zu_ab:
            self.suche, self.zu_ab = None, None
        return self.suche is not None

    # -- was Windows davon sieht
    @property
    def ganz(self):
        merkmal = (self.offen_switcher(), self.suche and tuple(self.treffer()), self.suche, self.gespraech(), self.titel, self.stumm, self.im_anruf, self.entwurf, self.uhr.t - self.seit < LEISTE_S)
        if self._baum[0] != merkmal:
            self._baum = (merkmal, self._baue())
            for d in (self._baum[1], *self._baum[1].alle()):
                d.programm = self
        return self._baum[1]
    @ganz.setter
    def ganz(self, _): pass

    def _baue(self):
        D, en = pr.Ding, self.en
        oben = [D("button", "Minimize" if en else "Minimieren", (1580, 0, 1610, 14))]
        if self.suche is not None:
            art = "User" if en else "Benutzer"
            liste = D("list", "", (540, 300, 1180, 700), *[D("listitem", f"{n}, {art}, {self.kennt.get(n, n)}", (540, 305 + 44 * i, 1180, 347 + 44 * i)) for i, n in enumerate(self.treffer())])
            seite = D("document", "Discord", SCHIRM, D("window", "Quick Switcher", SCHIRM, D("combobox", "Quick Switcher", (560, 230, 1160, 280), wert=self.suche), liste))
            return D("window", self.titel, SCHIRM, seite, *oben)
        wer = self.gespraech()
        links = D("list", "Direct Messages" if en else "Direktnachrichten", (72, 150, 320, 900), *[D("hyperlink", f"{n} ({'direct message' if en else 'Direktnachricht'})", (76, 160 + 44 * i, 316, 200 + 44 * i), ausloesbar=True)
                                                                                                    for i, n in enumerate(self.leute)])
        namen = ("Start Voice Call", "Start Video Call") if en else ("Sprachanruf starten", "Videoanruf starten")
        leiste = [] if self.uhr.t - self.seit < LEISTE_S else [D("button", "" if self.leiste_stumm else n, (1470 + 40 * i, 10, 1506 + 40 * i, 46)) for i, n in enumerate(namen)]
        kopf = (D("text", wer, (380, 10, 520, 40)), D("group", "", (1590, 14, 1640, 44), ausloesbar=True))
        if self.im_anruf:  # im Gespräch nochmals dieselben Knöpfe
            leiste += [D("button", "Disconnect" if en else "Verbindung trennen", (1000, 200, 1040, 240)), D("button", "Mute" if en else "Stummschalten", (950, 200, 990, 240), schalter=self.stumm)]
        verlauf = D("list", f"Messages in {wer}" if en else f"Nachrichten in {wer}", (320, 50, 1720, 900), *[D("listitem", f"{wer}: Nachricht {i}", (330, 60 + 40 * i, 1700, 96 + 40 * i)) for i in range(5)])
        feld = D("edit", f"Message @{wer}" if en else f"Nachricht an @{wer}", (380, 920, 1600, 970), wert="\ufeff" + ("" if self.luegt else self.entwurf))
        feld.kein_wert = not self.werte
        unten = [D("button", "Mute" if en else "Stummschalten", (210, 930, 240, 960), schalter=self.stumm), D("button", "User Settings" if en else "Benutzereinstellungen", (280, 930, 310, 960))]
        if self.im_anruf:
            unten.append(D("button", "Disconnect" if en else "Verbindung trennen", (240, 880, 270, 910)))
        return D("window", self.titel, SCHIRM, D("document", "Discord", SCHIRM, links, verlauf, *kopf, *leiste, feld, D("group", "User area" if en else "Benutzerbereich", (72, 870, 320, 970), *unten)), *oben)

    def fokus(self):
        g = self.ganz
        if self.suche is not None:
            erster = next((d for d in g.alle() if d.typ == "listitem"), None)
            return erster if self.suche and erster is not None else next(d for d in g.alle() if d.typ == "combobox")
        return next(d for d in g.alle() if d.typ == ("button" if self.seit < 0 else "edit"))

    # -- was es tut
    def _oeffne(self, wer):
        self.suche = self.zu_ab = None
        if wer != self.offen:
            self.davor, self.offen = self.offen, wer
        self.seit = self.uhr.t
        self.leute = [wer, *[n for n in self.leute if n != wer]]

    def taste(self, kombi):
        k = kombi.lower().replace("return", "enter")
        if k == "ctrl+k":
            self.suche, self.alte_suche, self.zu_ab = ("" if self.suche is None else None), "", None
        elif k == "ctrl+shift+m":
            self.stumm = not self.stumm
        elif self.suche is not None and k in ("escape", "esc"):
            self.zu_ab = self.uhr.t + ZU_S
        elif self.suche is not None and k == "enter" and self.treffer():
            self._oeffne(self.treffer()[0])
        elif self.suche is not None and k in ("backspace", "ctrl+a"):
            self.alles = k == "ctrl+a"
            if k == "backspace":
                self.alte_suche, self.suche, self.gesucht_seit = self.suche, "", self.uhr.t
        elif k == "enter" and self.entwurf:
            self.gesendet.append((self.offen, self.entwurf))
            self.entwurf = ""

    alles = False

    def tippe(self, text):
        if self.offen_switcher():
            self.alte_suche, self.suche, self.gesucht_seit, self.alles = self.suche, text if self.alles else self.suche + text, self.uhr.t, False
        else:
            self.entwurf += text

    def klick(self, x, y):
        d = self.windows.innerstes(self.ganz, x, y)
        while d.typ in ("text", "image") and d.eltern is not None:
            d = d.eltern
        self.gedrueckt.append((d.typ, d.Name))
        if d.typ == "window" and self.suche is not None:
            self.suche = None
        elif d.typ == "listitem" and self.suche is not None:
            self._oeffne(d.Name.split(", ")[0])
        elif d.typ == "hyperlink":
            self._oeffne(d.Name.rsplit(" (", 1)[0])
        elif d.kasten[:2] in ((1470, 10), (1510, 10)):
            self.angerufen.append((self.offen, "video" if d.kasten[0] == 1510 else "sprache", self.uhr.t))
            self.im_anruf = True
        elif d.Name in ("Stummschalten", "Mute"):
            self.stumm = not self.stumm
        elif d.Name in ("Verbindung trennen", "Disconnect"):
            self.im_anruf = False


class Haende(at.Haende):
    """Sehen über uia.py; Klicken, Tippen und Tasten treffen das Programm vorn."""

    def __init__(self, win, uhr, offen):
        super().__init__()
        self.win, self.uhr, self.offen_liste = win, uhr, offen
        for name in ("lage_bei", "lage_vorn", "lage_fokus", "suche", "umschau", "elemente", "knopf_bei", "wecke", "unterhaltung", "feld_spur", "entwuerfe", "feld_text", *(["entwurf"] if hasattr(uia, "entwurf") else [])):
            setattr(self, name, self._mit_zeit(name, getattr(uia, name)))

    def _mit_zeit(self, name, frage):
        def gefragt(*a, **kw):
            self.uhr.t += ALLES_S if name in ("umschau", "elemente", "unterhaltung", "entwurf") else SUCHE_S if name == "suche" else WINDOWS_S
            return frage(*a, **kw)
        return gefragt

    def arbeitsfenster(self, punkt=None): return (self.win.vorn.hwnd, *self.win.vorn.fenster)
    def fenster(self): return self.offen_liste
    def finde_fenster(self, t): return next((f for f in self.offen_liste if t.lower() in (f.titel + f.prozess).lower()), None)
    def vorn_merken(self): return self.win.vorn.hwnd
    def vorn_zurueck(self, h):
        self.win.vorn = next(p for p in self.win.programme if p.hwnd == h)
    def platziere(self, f, platz):
        super().platziere(f, platz)
        self.win.vorn = next(p for p in self.win.programme if p.hwnd == f.hwnd)
        self.uhr.sleep(0.1)

    def klick(self, x, y, art, tasten):
        super().klick(x, y, art, tasten)
        self.maus = (x, y)
        self.uhr.sleep(0.03)
        if hasattr(self.win.vorn, "klick"):
            self.win.vorn.klick(x, y)

    def taste(self, kombi, mal):
        super().taste(kombi, mal)
        self.uhr.sleep(0.03)
        if hasattr(self.win.vorn, "taste"):
            self.win.vorn.taste(kombi)

    def tippe(self, text, halt):
        super().tippe(text, halt)
        self.uhr.sleep(0.05)
        self.win.vorn.tippe(text)


class Freigabe(at.Freigabe):
    """Der Countdown braucht seine drei Sekunden; kurz: So lange steht eine Karte, die nur zeigt."""

    def __init__(self, uhr, ja=True):
        super().__init__(ja)
        self.uhr = uhr

    def countdown(self, *a, **kw):
        self.uhr.sleep(kw.get("sekunden") or 3.0)
        return super().countdown(*a, **kw)

    def frage(self, *a, **kw):
        self.uhr.sleep(4.0)
        return super().frage(*a, **kw)

    def karten(self): return self.fragen + self.countdowns


def windows(monkeypatch, *daneben, vorn=None, **mehr):
    """(Uhr, Hände, Discord). daneben: andere offene Programme; vorn: welches davon zuerst vorn ist, sonst Discord."""
    uhr = Uhr()
    d = Discord(uhr, **mehr)
    win = pr.Windows(monkeypatch, d)
    for p in daneben:
        p.windows = win
    win.programme, win.vorn = [d, *daneben], vorn or d
    for modul in (uia, werkzeuge, empfaenger):
        monkeypatch.setattr(modul, "time", uhr)
    win.auto.GetFocusedControl = lambda: win.vorn.fokus() if hasattr(win.vorn, "fokus") else None

    class Offen(N):  # der Titel ändert sich, während er zuhört
        titel = property(lambda s: s.programm.titel)
    return uhr, Haende(win, uhr, [Offen(prozess=p.prozess, hwnd=p.hwnd, klein=False, programm=p, links=0, oben=0, rechts=1720, unten=1000) for p in win.programme]), d


class Mitschrift(Protokoll):
    def __init__(self):
        super().__init__(None)
        self.zeilen = []

    def schreibe(self, ereignis, **mehr):
        self.zeilen.append((ereignis, mehr))

    def gibt(self, ereignis): return [m for e, m in self.zeilen if e == ereignis]


def bau(monkeypatch, satz="", ja=True, daneben=(), vorn=None, **mehr):
    """(Werkzeuge, Discord)"""
    uhr, haende, d = windows(monkeypatch, *daneben, vorn=vorn, **mehr)
    w = werkzeuge.Werkzeuge(haende, at.Augen(((0, 0, 1720, 1000),)), at.Buehne(), at.Mund(), Freigabe(uhr, ja), R, Mitschrift(), at.stoppknopf())
    w.uhr, w.schlafe, w.einfuegen_ab = uhr.monotonic, uhr.sleep, 0
    w.gehirn = lambda: ("claude-opus-5-6", "abo")
    w.neues_bild()
    if satz:
        w.gesagt.append(satz)
    return w, d


def tu(w, werkzeug, kasten=False, /, **eingabe):
    """Ein Aufruf in einer eigenen Antwort von Claude: (Text, ging es?)."""
    w.uhr.__self__.sleep(RUNDE_S)
    e = w.runde([at.ruf(werkzeug, kasten, **eingabe)])[0]
    inhalt = e["content"]
    return (" ".join(b.get("text", "[Bild]") for b in inhalt) if isinstance(inhalt, list) else inhalt), not e.get("is_error")


def klick(w, ort):
    return tu(w, "left_click", True, coordinate=list(w.abbild.zum_bild(*ort)))


def karte_an(w):
    """Was auf den Karten stand, als Text."""
    return [" / ".join(str(x) for x in k) for k in w.freigabe.karten()]
