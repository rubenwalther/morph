"""Sichtfehler der Bühne unter Windows: das echte Fenster (buehne.haupt) mit nachgebautem Qt und Windows. Man sieht es erst, wenn es liegt und die Seite da ist; legt Qt es neu an oder verstellt Windows es, kommt es zurück;
beim Umzug bleibt nichts Altes stehen; nach dem Schlaf startet niemand neu. Was davon geschah, steht im Protokoll. Das echte Windows sieht das nicht: Hier zählt nur, was verlangt wird und in welcher Reihenfolge."""
import ctypes
import json
import sys
import threading
from types import SimpleNamespace as N
from unittest.mock import MagicMock

import pytest

from dirigent import buehne

LINKS, RECHTS = (0, 0, 1920, 1080), (1920, 0, 3440, 1440)
SCHUTZ = 0x11


def schirm(s): return {"art": "schirm", **dict(zip(("links", "oben", "breite", "hoehe"), s))}


class RECT(ctypes.Structure):
    _fields_ = [(n, ctypes.c_long) for n in ("left", "top", "right", "bottom")]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class Signal:
    def __init__(self, *a): self.f = []
    def connect(self, f): self.f.append(f)
    def emit(self, *a): [f(*a) for f in self.f]


class Welt:
    """ablauf: der Reihe nach, was am Fenster geschah und was an die Seite ging. seite(b): was die Seite antwortet (None: sie schweigt)."""

    def __init__(self, monkeypatch, kann_huelle=True):
        self.ablauf, self.zeilen, self.uhr, self.uhren, self.takte = [], [], 100.0, [], []
        self.hwnd, self.lage, self.schutz, self.huelle, self.fest, self.vorn = 7, {}, {}, {}, None, 0
        self.zieht, self.schirme, self.voll, self.seiten = False, [LINKS, RECHTS], {}, []
        self.seite = lambda b: {"art": b["art"], "nr": b["nr"], "ok": True} if b["art"] in ("umzug", "passt", "sichtbar") else None
        welt = self

        class Seite:
            def __init__(self, *a): welt.seiten.append(self)
            def setBackgroundColor(self, f): pass  # noqa: N802

            def runJavaScript(self, js, *a):  # noqa: N802
                if js == buehne.PULS:
                    return a[-1](json.dumps({"ausfall": {"bilder": 0, "ms": 0, "weg": 0}, "leer": False, "foto": False, "figur": True})) if welt.seite({"art": "puls", "nr": 0}) != "stumm" else None
                b = json.loads(js[len("window.befehl("):-1])
                welt.ablauf.append(("seite", b["art"], b.get("links")))
                if (d := welt.seite(b)) is not None:
                    self.sage("ANTWORT:" + json.dumps(d))

            def sage(self, text): self.javaScriptConsoleMessage(0, text, 0, "")

        class Ansicht(MagicMock):
            def page(self): return welt.seiten[0]
            def winId(self): return welt.hwnd  # noqa: N802

            def show(self):
                welt.ablauf.append("zeigen")
                if welt.beim_zeigen:
                    welt.hwnd = welt.beim_zeigen
        self.beim_zeigen = 0
        self.ansicht = Ansicht()
        self.ansicht.loadFinished = Signal()

        class QTimer:
            def __init__(self): self.timeout, self.ms, self.ab = Signal(), 0, 0.0
            def start(self, ms): self.ms, self.ab = ms, welt.uhr; welt.takte.append(self) if self not in welt.takte else None
            @staticmethod
            def singleShot(ms, f): welt.uhren.append((welt.uhr + ms / 1000, f))  # noqa: N802

        class App:
            def __init__(self, *a): pass
            def quit(self): pass
            def exec(self): return welt.spiel(welt) or 0
        post = []
        da = N(connect=post.append, emit=lambda *a: None)
        self.sende = lambda b: post[0](json.dumps(b))
        module = {"PySide6": MagicMock(), "PySide6.QtCore": N(QObject=object, Qt=MagicMock(), QTimer=QTimer, Signal=lambda *a: da if a else Signal()), "PySide6.QtGui": MagicMock(),
                  "PySide6.QtWebEngineCore": N(QWebEnginePage=Seite), "PySide6.QtWebEngineWidgets": N(QWebEngineView=lambda: self.ansicht), "PySide6.QtWidgets": N(QApplication=App, QWidget=MagicMock)}
        for name, modul in module.items():
            monkeypatch.setitem(sys.modules, name, modul)
        u = MagicMock()

        def lege(h, vor, x, y, b, ho, flaggen):
            self.ablauf.append(("lege", h, (x, y, b, ho)))
            self.lage[h] = self.fest or (x, y, b, ho)

        def wo(h, z):
            x, y, b, ho = self.lage.get(h, (0, 0, 640, 480))
            z._obj.left, z._obj.top, z._obj.right, z._obj.bottom = x, y, x + b, y + ho
            return 1

        def gilt(h, z):
            z._obj.value = self.schutz.get(h.value, 0)
            return 1

        def schuetze(h, wert):
            self.ablauf.append(("schutz", h, wert))
            self.schutz[h] = wert
            return 1
        u.SetWindowPos, u.GetWindowRect, u.GetWindowDisplayAffinity, u.SetWindowDisplayAffinity = lege, wo, gilt, schuetze
        u.GetWindowLongPtrW = MagicMock(side_effect=lambda *a: 0x20 | 0x80000)
        u.GetForegroundWindow = lambda: self.vorn
        u.GetCursorPos = lambda z: 1

        def huelle(h, nr, zeiger, gross):
            assert (nr, gross) == (13, 4)
            if not kann_huelle:
                return -2147024809
            self.huelle[h.value] = zeiger._obj.value
            self.ablauf.append(("huelle", h.value, zeiger._obj.value))
            return 0
        w = N(user32=u, H=lambda x: x, POINT=POINT, RECT=RECT, C=ctypes, dwmapi=N(DwmSetWindowAttribute=huelle), zieht_fenster=lambda: self.zieht, fuellt=lambda h, bereich: self.voll.get(h) == bereich,
              rahmen=lambda h: N(**dict(zip(("left", "top", "right", "bottom"), self.voll.get(h, (0, 0, 10, 10))))),
              monitore=lambda: [{"bereich": (l, o, l + b, o + h), "arbeit": (l, o, l + b, o + h - 48)} for l, o, b, h in self.schirme])
        import dirigent
        monkeypatch.setitem(sys.modules, "dirigent.windows", w)
        monkeypatch.setattr(dirigent, "windows", w, raising=False)
        monkeypatch.setattr(ctypes, "WinDLL", lambda name, **kw: N(DwmFlush=lambda: self.ablauf.append("bild") or 0), raising=False)
        aus = N(write=lambda z: self.zeilen.append(json.loads(z)), flush=lambda: None, reconfigure=lambda **kw: None)
        ein = N(reconfigure=lambda **kw: None, __iter__=None)
        monkeypatch.setattr(buehne, "sys", N(platform="win32", stdin=ein, stdout=aus, stderr=sys.stderr, argv=["x"]))
        monkeypatch.setattr(buehne, "time", N(monotonic=lambda: self.uhr))
        monkeypatch.setattr(buehne.Umbauten.__init__, "__defaults__", (lambda: self.uhr,))
        monkeypatch.setattr(buehne, "threading", N(Thread=lambda **k: N(start=lambda: None), Timer=MagicMock(), RLock=threading.RLock, Lock=threading.Lock, Condition=threading.Condition))
        monkeypatch.setattr("signal.signal", lambda *a: None)

    def lauf(self, spiel):
        self.spiel = spiel
        buehne.haupt()
        return self

    def warte(self, s):
        ende = self.uhr + s
        while True:
            faellig = [(t, 0, i) for i, (t, _) in enumerate(self.uhren)] + [(q.ab + q.ms / 1000, 1, i) for i, q in enumerate(self.takte)]
            if not faellig or min(faellig)[0] > ende:
                break
            t, art, i = min(faellig)
            self.uhr = max(self.uhr, t)
            if art == 0:
                self.uhren.pop(i)[1]()
            else:
                self.takte[i].ab = self.uhr
                self.takte[i].timeout.emit()
        self.uhr = ende

    def laedt(self): self.ansicht.loadFinished.emit(True)
    def umbau(self, was): return [{k: v for k, v in z.items() if k not in ("art", "nr", "gezogen", "wartete_ms", "was")} for z in self.zeilen if z.get("nr") == -4 and z["was"] == was]
    def steht(self, was): return self.ablauf.index(was)


@pytest.fixture
def welt(monkeypatch): return Welt(monkeypatch)


def beginne(w, s=LINKS):
    w.sende(schirm(s))
    w.laedt()
    w.warte(1)
    w.ablauf.clear()


# -- Das erste Mal -------------------------------------------------------------------------------------------------------------------------
def test_man_sieht_es_erst_wenn_es_liegt_und_die_seite_da_ist_und_nie_ohne_schutz(welt):
    def spiel(w):
        assert w.ablauf == [("huelle", 7, 1), ("schutz", 7, SCHUTZ), "zeigen"]  # zuerst beides, dann zeigen
        w.sende(schirm(RECHTS))
        w.warte(4)
        assert w.huelle == {7: 1} and w.lage[7] == (1920, 0, 3440, 1439)  # die Seite lädt noch
        w.laedt()
        w.warte(.1)
    w = welt.lauf(spiel)
    assert w.huelle == {7: 0} and w.steht(("huelle", 7, 0)) > w.steht(("seite", "schirm", 1920)) > w.steht(("lege", 7, (1920, 0, 3440, 1439)))
    assert [x for x in w.ablauf if x[0] == "schutz"] == [("schutz", 7, SCHUTZ)]  # gilt es schon, bleibt es in Ruhe


def test_baut_qt_es_beim_zeigen_neu_gilt_beides_auch_fuer_das_neue(welt):
    welt.beim_zeigen = 8
    w = welt.lauf(lambda w: None)
    assert w.ablauf == [("huelle", 7, 1), ("schutz", 7, SCHUTZ), "zeigen", ("huelle", 8, 1), ("schutz", 8, SCHUTZ)]


@pytest.mark.parametrize("fall", ["die Seite schweigt", "kein Bildschirm", "Windows kann es nicht"])
def test_verhuellt_bleibt_es_nie(monkeypatch, fall):
    def spiel(w):
        if fall == "die Seite schweigt":
            w.seite = lambda b: None
        if fall != "kein Bildschirm":
            w.sende(schirm(LINKS))
        w.laedt()
        w.warte(3.1)
        assert not any(w.huelle.values())
    Welt(monkeypatch, kann_huelle=fall != "Windows kann es nicht").lauf(spiel)


# -- Neu angelegt oder verstellt --------------------------------------------------------------------------------------------------------------
def test_legt_qt_es_neu_an_liegt_es_wieder_richtig_und_ist_geschuetzt(welt):
    def spiel(w):
        beginne(w, RECHTS)
        w.hwnd = 9
        w.warte(.2)
    w = welt.lauf(spiel)
    assert w.lage[9] == (1920, 0, 3440, 1439) and w.schutz[9] == SCHUTZ and len(w.umbau("neues_fenster")) == 1 and not w.umbau("umzug")


def test_verstellt_windows_es_beim_aufwachen_kommt_es_zurueck_und_steht_im_protokoll(welt):
    falsch = (0, 0, 1720, 720)

    def spiel(w):
        beginne(w, RECHTS)
        w.schirme, w.lage[7] = [LINKS], falsch  # der grosse Bildschirm schläft noch
        w.warte(7)
        assert w.lage[7] == falsch and not w.umbau("lage")  # wohin sie dann soll, sagt das Hauptprogramm
        w.schirme = [LINKS, RECHTS]
        w.warte(3.1)
        assert w.lage[7] == (1920, 0, 3440, 1439)
        assert w.umbau("lage") == [{"soll": [1920, 0, 3440, 1439], "ist": list(falsch), "liegt": True}]
        w.fest = w.lage[7] = falsch  # Windows bleibt dabei: nicht alle drei Sekunden dasselbe
        w.ablauf.clear()
        w.warte(30)
        assert len([x for x in w.ablauf if x[0] == "lege"]) == 4 and w.umbau("lage")[1:] == [{"soll": [1920, 0, 3440, 1439], "ist": list(falsch), "liegt": False}]
        w.fest = None
        w.lage[7] = (5, 5, 50, 50)  # wieder anders: Das versucht sie
        w.warte(3.1)
        assert w.lage[7] == (1920, 0, 3440, 1439)
    welt.lauf(spiel)


def test_solange_er_ein_fenster_zieht_baut_sie_nichts_um(welt):
    def spiel(w):
        beginne(w)
        w.zieht, w.lage[7] = True, (1, 2, 3, 4)
        w.warte(7)
        assert not [x for x in w.ablauf if x[0] == "lege"]
        w.zieht = False
        w.warte(3.1)
        assert w.lage[7] == (0, 0, 1920, 1079)
    welt.lauf(spiel)


# -- Der Umzug ------------------------------------------------------------------------------------------------------------------------------
def test_beim_umzug_ist_es_leer_und_verhuellt_bevor_es_sich_bewegt(welt):
    def spiel(w):
        beginne(w)
        w.sende(schirm(RECHTS))
        w.warte(.5)
    w = welt.lauf(spiel)
    a = [x for x in w.ablauf if x != ("seite", "maus", None)]
    assert a == [("seite", "umzug", None), "bild", ("huelle", 7, 1), ("lege", 7, (1920, 0, 3440, 1439)), ("seite", "passt", None), ("seite", "schirm", 1920), ("seite", "sichtbar", None), ("huelle", 7, 0)]
    assert not w.umbau("frist") and len(w.umbau("umzug")) == 1


@pytest.mark.parametrize("stumm, ok, steht", [("umzug", True, "umzug"), ("passt", True, "passt"), ("", False, "passt")])
def test_kam_die_seite_nicht_nach_steht_das_im_protokoll(welt, stumm, ok, steht):
    def spiel(w):
        beginne(w)
        w.seite = lambda b: {"art": b["art"], "nr": b["nr"], "ok": ok or b["art"] != "passt"} if b["art"] in ("umzug", "passt", "sichtbar") and b["art"] != stumm else None
        w.sende(schirm(RECHTS))
        w.warte(4)
        assert w.umbau("frist") == [{"bei": steht}] and w.huelle[7] == 0
    welt.lauf(spiel)


def test_aurora_erfaehrt_die_neue_leiste_erst_beim_ankommen_und_der_film_drueben_laeuft_weiter(welt):
    """Links läuft ein Film, sie steckt dort in der Kante. Er zieht rechts ein Fenster, die Bühne soll dorthin und wartet auf seine Hand: Bis dahin gilt links, was links gilt."""
    def spiel(w):
        w.sende({"art": "skin", "wer": "aurora"})
        w.voll, w.vorn = {50: (0, 0, 1920, 1080)}, 50
        gesagt = []
        alt = w.seite
        w.seite = lambda b: gesagt.append(b) or alt(b)
        beginne(w)
        assert [(b["links"], b["voll"]) for b in gesagt if b["art"] == "leiste"] == [(0, True)] and [b["art"] for b in gesagt if b["art"] in ("leiste", "schirm")] == ["leiste", "schirm"]
        gesagt.clear()
        w.voll[60], w.vorn, w.zieht = (2000, 100, 2900, 900), 60, True
        w.sende(schirm(RECHTS))
        w.warte(1.5)
        assert not [b for b in gesagt if b["art"] == "leiste"]
        w.zieht = False
        w.warte(1)
        assert [(b["art"], b.get("voll")) for b in gesagt if b["art"] in ("leiste", "schirm")] == [("leiste", False), ("schirm", None)]
    welt.lauf(spiel)


# -- Aufnahmeschutz --------------------------------------------------------------------------------------------------------------------------
def test_auch_das_eingabefeld_wird_nicht_unnoetig_neu_geschuetzt(welt, monkeypatch):
    monkeypatch.setattr(buehne.bedienung, "baue_eingabe", lambda *a: N(winId=lambda: 21, offen=True, auf=lambda *a: None, raise_=lambda: None, lege=lambda k: None))

    def spiel(w):
        beginne(w)
        w.seiten[0].sage(buehne.bedienung.EINTIPPEN + json.dumps({"f": [{"tue": {"was": "tippen", "kasten": [10, 10, 200, 50]}, "k": [10, 10, 200, 50]}], "dpr": 1}))
        w.sende(schirm(LINKS))
        w.sende(schirm(LINKS))
        assert [x for x in w.ablauf if x[0] == "schutz"] == [("schutz", 21, SCHUTZ)]
    welt.lauf(spiel)


# -- Nach dem Schlaf -------------------------------------------------------------------------------------------------------------------------
def test_die_stunden_im_schlaf_zaehlen_nicht_als_haengen(welt):
    def spiel(w):
        beginne(w)
        w.seite = lambda b: "stumm" if b["art"] == "puls" else None
        w.warte(4)  # eine Frage ist offen
        w.uhr += 7 * 3600
        w.warte(.1)  # die Uhren holen ihren Durchgang nach
        w.sende({"art": "puls", "nr": 5})
        assert w.zeilen[-1]["nr"] == 5 and w.zeilen[-1]["seite_s"] < 1 and not buehne.krank(w.zeilen[-1], 9.0)
        w.warte(21)
        w.sende({"art": "puls", "nr": 6})
        assert "Seite antwortet nicht" in buehne.krank(w.zeilen[-1], 9.0)  # hängt sie wirklich, fällt es weiterhin auf
    welt.lauf(spiel)


def test_wacht_der_pc_auf_startet_niemand_die_buehne_neu(monkeypatch):
    uhr, runden, neu, zeilen = [1000.0], [0], [], []
    b = buehne.Buehne(False, N(schreibe=lambda art, **k: zeilen.append((art, k))))
    b.prozess, b._gestartet = N(poll=lambda: None), 990.0
    schlaf = {3: 8 * 3600.0}  # in der dritten Runde geht der Deckel zu

    def sleep(s):
        runden[0] += 1
        uhr[0] += s + schlaf.get(runden[0], 0)
        b._schluss = runden[0] > 6
    monkeypatch.setattr(buehne, "time", N(monotonic=lambda: uhr[0], sleep=sleep))
    monkeypatch.setattr(b, "neu", lambda grund, prozess=None: neu.append(grund))
    monkeypatch.setattr(b, "frage", lambda befehl, frist: {"geladen": runden[0] >= 6, "seite_s": 30 if runden[0] == 2 else 0})  # vor dem Schlaf hing sie einmal, und geladen war sie noch nicht
    b._hueter = threading.current_thread()
    b._huete()
    assert neu == [] and zeilen == [("aufgewacht", {"schlief_s": pytest.approx(28800, abs=10)})]


# -- Was ins Protokoll kommt -----------------------------------------------------------------------------------------------------------------
def test_die_grafikkarte_und_ihre_verluste_stehen_sparsam_im_protokoll(welt, monkeypatch):
    def spiel(w):
        beginne(w)
        sage = w.seiten[0].sage
        for d in ({"was": "grafikkarte", "karte": "ANGLE (NVIDIA,\n NVIDIA GeForce RTX 4070 Direct3D11)" + "x" * 300, "lebend": 1}, {"was": "kontext_weg", "flaeche": "figur", "lebend": 1}, {"was": "kontext_weg", "flaeche": "modell", "lebend": 0},
                  {"was": "kontext_da", "flaeche": "figur", "lebend": 1, "titel": "Rechnung"}, {"was": "Rechnung.pdf"}, {"was": "kontext_weg", "flaeche": "Rechnung", "lebend": "x"}, [], None):
            sage("GRAFIK:" + json.dumps(d))
        for _ in range(500):  # ein Treiber, der dauernd aussteigt
            sage("GRAFIK:" + json.dumps({"was": "kontext_weg", "flaeche": "figur", "lebend": 0, "mal": 9}))
            w.warte(1)
        sage("GRAFIK:kaputt")
    w = welt.lauf(spiel)
    steht, b = [], buehne.Buehne(an=False, protokoll=N(schreibe=lambda name, **d: steht.append(d)))
    b._schluss = True
    b._leser(N(stdout=[json.dumps(z) + "\n" for z in w.zeilen if z.get("nr") == -4]))
    karte = steht[0]
    assert karte["was"] == "grafikkarte" and karte["karte"].startswith("ANGLE (NVIDIA, NVIDIA GeForce RTX 4070") and len(karte["karte"]) == 120
    assert [(d["was"], d.get("flaeche"), d.get("lebend")) for d in steht[1:5]] == [("kontext_weg", "figur", 1), ("kontext_weg", "modell", 0), ("kontext_da", "figur", 1), ("kontext_weg", None, None)]
    assert "Rechnung" not in json.dumps(steht) and len(steht) < 16 and sum(d.get("mal", 1) for d in steht if d["was"] == "kontext_weg" and d.get("flaeche") == "figur") > 240


def test_die_blosse_frage_ob_die_seite_steht_braucht_keine_flaeche_auf_der_grafikkarte():
    assert "DAUER ? document.createElement('canvas').getContext('webgl2') : null" in buehne.MESSEN
