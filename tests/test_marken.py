"""Marken gleiten und haften (haften.py): Eine Marke zeigt nie auf etwas Falsches. Windows ist hier eine Attrappe, die Regeln sind echt."""
import sys
import threading
import time
from pathlib import Path

import pytest

import attrappen as at
from dirigent import buehne, haften, konfig
from dirigent.haften import FORT_S, SPUREN_MAX, Element, Marken, Stand, Zaehler, deckung, mitgenommen, titelkern, zielpunkte
from dirigent.protokoll import Protokoll
from dirigent.werkzeuge import Werkzeuge

WEB = konfig.WURZEL / "dirigent" / "web"
KREIS = {"form": "kreis", "x": 300, "y": 200, "x2": 400, "y2": 240}


class Welt:
    """Ein Fenster (1) mit einem Knopf, dahinter Fenster 2. Alles lässt sich verschieben."""
    def __init__(self, element=None):
        self.f = {1: Stand((100, 100, 900, 700), "Bericht - Word"), 2: Stand((0, 0, 1920, 1080), "Anderes")}
        self.oben, self.element, self.lage, self.trifft = [1, 2], element, element.lage if element else None, True
        self.z, self.gefragt, self.faeden = Zaehler(), 0, set()

    def fenster_bei(self, x, y):
        self.faeden.add(threading.current_thread().name)
        return next((h for h in self.oben if h in self.f and not self.f[h].klein and self.f[h].rahmen[0] <= x < self.f[h].rahmen[2] and self.f[h].rahmen[1] <= y < self.f[h].rahmen[3]), None)
    def stand(self, h): return self.f.get(h)
    ort = (5, 5)
    def zeiger(self): return self.ort
    def vorn(self): return self.oben[0]
    def vorn_kennung(self):
        h = next(h for h in self.oben if h in self.f)
        return h, self.f[h].titel, "word.exe"
    def eingaben(self): return self.z
    def element_bei(self, h, form): return self.element
    def element_lage(self, e):
        self.gefragt += 1
        return self.lage
    def element_trifft(self, e, x, y): return self.trifft

    def tu(self, **was):
        self.z = Zaehler(**{**vars(self.z), **{k: vars(self.z)[k] + v if isinstance(v, int) else v for k, v in was.items()}})
    def schieb(self, dx, dy, db=0, dh=0, h=1):
        r = self.f[h].rahmen
        self.f[h] = Stand((r[0] + dx, r[1] + dy, r[2] + dx + db, r[3] + dy + dh), self.f[h].titel)


class Uhr:
    t = 100.0
    def __call__(self): return self.t


def bau(element=None, formen=(KREIS,), **kw):
    post, welt, uhr = [], Welt(element), Uhr()
    m = Marken(post.append, welt, uhr=uhr, faden=False)
    ids = m.setze([dict(f) for f in formen], 60, **kw)
    m.blick()
    post.clear()
    def weiter(s=0.1):
        uhr.t += s
        m.blick()
    return m, welt, post, ids, weiter


KNOPF = Element("k", (305, 205, 395, 235), "Export")
ABSATZ = Element("p", (150, 180, 800, 260), "", sicher=False)


# -- gleiten ---------------------------------------------------------------------------------------------------------------------------------
def test_eine_marke_reist_und_nimmt_die_alte_mit():
    post = []
    m = Marken(post.append)
    a = m.setze([KREIS], 60)[0]
    b = m.setze([{**KREIS, "form": "rahmen", "x": 10}], 60)[0]
    assert "aus" not in post[0]["setze"][0] and post[1]["setze"][0]["aus"] == a and post[1]["weg"] == post[1]["leise"] == []
    assert m.form(a) is None and m.form(b)["x"] == 10


def test_mehrere_zugleich_und_was_uebrig_ist_verblasst():
    post = []
    m = Marken(post.append)
    a, b, c = m.setze([KREIS, KREIS, KREIS], 60)
    d = m.setze([KREIS], 60)[0]
    assert post[1]["setze"][0] == {**KREIS, "id": d, "aus": c} and post[1]["weg"] == [a, b]


def test_spuren_nur_auf_wunsch_und_nie_endlos():
    post = []
    m = Marken(post.append)
    for _ in range(12):
        m.setze([KREIS], 60, spur=True)
    assert post[1]["leise"] == ["m1"] and post[1]["setze"][0]["aus"] == "m1" and post[1]["weg"] == []
    assert len(m._marken) <= SPUREN_MAX + 2 and any(p["weg"] for p in post)


def test_was_bleiben_soll_gleitet_nicht_weg():
    post = []
    m = Marken(post.append)
    a = m.setze([KREIS], 86400, bleibt=True)[0]
    b = m.setze([KREIS], 60)[0]
    assert "aus" not in post[1]["setze"][0] and m.form(a) and m.form(b)
    m.weg("fluechtig")
    assert m.form(a) and m.form(b) is None


# -- haften -----------------------------------------------------------------------------------------------------------------------------------
def test_dem_fenster_nach():
    for element in (None, KNOPF):
        m, w, post, (i,), weiter = bau(element)
        w.schieb(50, -30)
        w.lage = (355, 175, 445, 205) if element else None
        weiter()
        assert post == [{"art": "marke_lage", "id": i, "x": 350, "y": 170, "x2": 450, "y2": 210}]
        post.clear()
        weiter(1)
        weiter(1)
        assert post == [] and m.sichtbar(i)


@pytest.mark.parametrize("was", ["groesse", "titel", "rad", "tasten", "klick", "zu", "minimiert"])
def test_ohne_element_lieber_weg_als_falsch(was):
    m, w, post, (i,), weiter = bau()
    if was == "groesse":
        w.schieb(0, 0, db=-200)
    if was == "titel":
        w.f[1] = Stand(w.f[1].rahmen, "Anderer Tab - Chrome")
    if was == "rad":
        w.tu(rad=1, rad_ort=(500, 500))
    if was == "tasten":
        w.tu(blaettern=1)
    if was == "klick":
        w.tu(klicks=1, klick_ort=(500, 500))
    if was == "zu":
        del w.f[1]
    if was == "minimiert":
        w.f[1] = Stand(w.f[1].rahmen, w.f[1].titel, True)
    weiter()
    assert post == [{"art": "marken_weg", "ids": [i]}] and m.form(i) is None


@pytest.mark.parametrize("tat", [dict(rad=1, rad_ort=(1500, 900)), dict(klicks=1, klick_ort=(1500, 900)), dict(tasten=1)])
def test_was_in_einem_anderen_fenster_geschieht_zaehlt_nicht(tat):
    m, w, post, (i,), weiter = bau()
    w.tu(**tat)
    weiter()
    assert post == [] and m.sichtbar(i)


def test_zaehler_im_titel_sind_keine_andere_seite():
    assert titelkern("(3) Gmail") == titelkern("(12) Gmail") and titelkern("*notiz.txt - Editor") == titelkern("notiz.txt - Editor") != titelkern("mail.txt - Editor")


def test_gerollt_mit_element_wartet_sie_und_geht_dann_mit():
    m, w, post, (i,), weiter = bau(KNOPF)
    w.tu(rad=1, rad_ort=(500, 500))
    w.lage = (305, 105, 395, 135)
    weiter()
    assert {"art": "marke_sicht", "id": i, "an": False} in post  # solange es rollt, sieht man sie nicht
    weiter()
    weiter(0.3)
    assert post[-1] == {"art": "marke_sicht", "id": i, "an": True} and m.form(i)["y"] == 100
    lage = max(n for n, p in enumerate(post) if p["art"] == "marke_lage")
    assert lage < len(post) - 1  # erst an die neue Stelle, dann wieder zeigen


def test_fester_knopf_blinkt_beim_rollen_nicht():
    m, w, post, (i,), weiter = bau(KNOPF)
    for _ in range(10):
        w.tu(rad=1, rad_ort=(500, 500))
        weiter()
    assert post == [] and m.sichtbar(i)


def test_unter_die_kopfzeile_gerollt_heisst_unsichtbar():
    m, w, post, (i,), weiter = bau(KNOPF)
    w.tu(rad=1, rad_ort=(500, 500))
    w.lage, w.trifft = (305, 105, 395, 135), False
    for _ in range(8):
        weiter()
    assert not m.sichtbar(i)
    w.trifft = True
    for _ in range(3):
        weiter(0.5)
    assert m.sichtbar(i)


def test_ein_wort_im_absatz():
    m, w, post, (i,), weiter = bau(ABSATZ, [{"form": "unterstrich", "x": 200, "y": 220, "x2": 300, "y2": 220}])
    w.lage = (150, 80, 800, 160)
    w.tu(rad=1, rad_ort=(500, 500))
    for _ in range(6):
        weiter()
    assert m.sichtbar(i) and m.form(i)["y"] == 120
    w.lage = (150, 80, 700, 190)  # neu umbrochen
    weiter(0.5)
    assert m.form(i) is None


def test_gerollt_aber_der_absatz_steht_dann_rollte_sein_inhalt():
    m, w, post, (i,), weiter = bau(ABSATZ)
    w.tu(rad=1, rad_ort=(500, 500))
    weiter()
    assert not m.sichtbar(i)
    for _ in range(4):
        weiter()
    assert m.form(i) is None


@pytest.mark.parametrize("lage", [None])
def test_element_weg_marke_weg(lage):
    m, w, post, (i,), weiter = bau(KNOPF)
    w.lage = lage
    weiter(0.5)
    assert m.form(i) is None


def test_verdeckt_erst_beim_zweiten_blick_und_kommt_wieder():
    m, w, post, (i,), weiter = bau()
    w.oben = [2, 1]
    weiter()
    assert post == []  # ein Hinweistext huscht oft nur vorbei
    weiter()
    assert post == [{"art": "marke_sicht", "id": i, "an": False}]
    w.oben = [1, 2]
    weiter()
    assert post[-1] == {"art": "marke_sicht", "id": i, "an": True}
    w.oben = [2, 1]
    weiter()
    weiter()
    weiter(FORT_S + 1)
    assert post[-1] == {"art": "marken_weg", "ids": [i]}


def test_minimiert_mit_element_kommt_sie_zurueck_wenn_es_noch_da_ist():
    m, w, post, (i,), weiter = bau(KNOPF)
    alt = w.f[1]
    w.f[1] = Stand((-32000, -32000, -31800, -31900), alt.titel, True)
    weiter()
    assert not m.sichtbar(i) and post == [{"art": "marke_sicht", "id": i, "an": False}]
    w.f[1] = alt
    weiter()
    weiter()
    assert m.sichtbar(i) and m.form(i)["x"] == KREIS["x"]


def test_ohne_fenster_darunter_und_ohne_windows_steht_sie_still():
    m, w, post, (i,), weiter = bau(None, [{**KREIS, "x": 5000, "x2": 5100}])
    w.schieb(9, 9)
    weiter()
    assert post == [] and m.form(i)
    ohne = Marken(post.append)
    ohne.setze([KREIS], 60)
    ohne.blick()
    assert ohne._faden is None


def test_ein_haengendes_programm_laesst_die_marke_verschwinden():
    m, w, post, (i,), weiter = bau(KNOPF)
    w.element_lage = lambda e: 1 / 0
    weiter(0.5)
    assert m.form(i) is None


def test_abgelaufen_ist_abgelaufen():
    m, w, post, (i,), weiter = bau()
    weiter(61)
    assert m.form(i) is None and not m._marken


def test_notstopp_nimmt_alles_auf_einmal():
    m, w, post, ids, weiter = bau(None, [KREIS, KREIS])
    m.notstopp()
    assert post == [{"art": "marken_weg", "sofort": True}] and not m._marken
    weiter()
    assert len(post) == 1


# -- sparsam -----------------------------------------------------------------------------------------------------------------------------------
def test_ruhende_elemente_werden_selten_gefragt():
    m, w, post, (i,), weiter = bau(KNOPF)
    for _ in range(100):  # zehn Sekunden
        weiter()
    assert w.gefragt <= 26 and haften.TAKT_S >= 0.1


def test_der_faden_schlaeft_ohne_marke_und_ist_ein_eigener():
    w = Welt()
    blicke = []
    m = Marken(lambda b: None, w)
    alt = m.blick
    m.blick = lambda: (blicke.append(threading.current_thread().name), alt())
    m.setze([KREIS], 60)
    time.sleep(0.35)
    assert 2 <= len(blicke) <= 5 and set(blicke) == {"marken"}
    m.weg()
    time.sleep(0.25)
    n = len(blicke)
    time.sleep(0.35)
    assert len(blicke) == n and threading.active_count() < 50


def test_was_vorher_geschah_zaehlt_nicht_fuer_eine_neue_marke():
    w = Welt()
    m = Marken(lambda b: None, w)
    w.tu(klicks=3, klick_ort=(500, 500), blaettern=2, rad=1, rad_ort=(500, 500))
    i = m.setze([KREIS], 60)[0]
    time.sleep(0.3)
    assert m.sichtbar(i)


# -- Rechnen -----------------------------------------------------------------------------------------------------------------------------------------
def test_rechnen():
    assert zielpunkte({"form": "pfeil", "x": 1, "y": 2, "x2": 30, "y2": 40}) == [(30, 40)]
    assert all(y < 220 for _, y in zielpunkte({"form": "unterstrich", "x": 200, "y": 220, "x2": 300, "y2": 220}))
    assert deckung((0, 0, 10, 10), (0, 0, 10, 10)) == 1 and deckung((0, 0, 10, 10), (20, 0, 30, 10)) == 0
    gross = mitgenommen(KREIS, (305, 205, 395, 235), (305, 205, 495, 235))  # das Element wurde breiter: Die Marke auch
    assert (gross["x"], gross["x2"]) == (300, 500)


# -- Windows-Seite mit Attrappen: nur gezählt, nie die Stopptaste ---------------------------------------------------------------------------------------
class User32:
    def __init__(self): self.unten, self.seither, self.tick, self.pos, self.gefragt = set(), set(), 1, (10, 10), set()
    def GetAsyncKeyState(self, v):
        self.gefragt.add(v)
        s = (0x8000 if v in self.unten else 0) | (1 if v in self.seither else 0)
        self.seither.discard(v)
        return s
    def GetCursorPos(self, p): p.x, p.y = self.pos
    def tu(self, unten=(), seither=(), pos=None):
        self.unten, self.seither, self.pos, self.tick = set(unten), set(seither), pos or self.pos, self.tick + 1


def fensterwelt(monkeypatch):
    import ctypes
    from types import SimpleNamespace as N
    u = User32()
    w = N(user32=u, POINT=lambda *a: N(x=0, y=0), C=N(byref=lambda p: p, c_int=ctypes.c_int))
    f = haften.Fensterwelt(w, N(EIGENE_PIDS=set()), stopptaste=19)
    monkeypatch.setattr(f, "_letzte_eingabe", lambda: u.tick)
    f.eingaben()
    return f, u


def test_rad_folgt_aus_eingabe_ohne_weg_und_ohne_taste(monkeypatch):
    f, u = fensterwelt(monkeypatch)
    u.tu()
    assert (f.eingaben().rad, f.eingaben().rad) == (1, 1)  # einmal je Eingabe
    u.tu(pos=(20, 10))
    assert f.eingaben().rad == 1  # die Maus wurde bewegt
    u.tu(unten={0xA1, 0x10}, seither={0xA1, 0x10})
    z = f.eingaben()
    assert (z.rad, z.tasten) == (1, 0)  # die Sprechtaste ist weder Rad noch Tippen
    u.tu()
    assert f.eingaben().rad == 1  # auch ihr Loslassen nicht


def test_klicks_und_tasten_werden_nur_gezaehlt(monkeypatch):
    f, u = fensterwelt(monkeypatch)
    u.tu(seither={1}, pos=(7, 8))
    z = f.eingaben()
    assert (z.klicks, z.klick_ort, z.tasten) == (1, (7, 8), 0)
    u.tu(unten={65}, seither={65})
    u.tick += 1
    f.eingaben()
    u.tu()
    f.eingaben()
    u.tu(seither={13})
    z = f.eingaben()
    assert (z.tasten, z.abschluss, z.blaettern, z.rad) == (2, 1, 1, 0)
    assert set(vars(z)) == {"klicks", "klick_ort", "tasten", "abschluss", "blaettern", "rad", "rad_ort"}  # keine Tastencodes


def test_die_stopptaste_wird_nie_abgefragt(monkeypatch):
    f, u = fensterwelt(monkeypatch)
    u.tu(seither={19})
    f.eingaben()
    assert 19 not in u.gefragt and 19 in u.seither  # sonst verlöre die Notstopp-Schleife den Druck


# -- Werkzeuge: zeigen oder zeichnen? --------------------------------------------------------------------------------------------------------------------
def werk():
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def arten(w): return [p["art"] for p in w.buehne.post if p["art"] in ("marken", "zeichne")]


def test_zeigen_gleitet_zeichnen_nicht():
    w = werk()
    k = {"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50}
    w.runde([at.ruf("zeichne", formen=[k]), at.ruf("zeichne", formen=[{**k, "x": 300, "x2": 400}])])
    assert arten(w) == ["marken", "marken"] and w.buehne.post[-1]["setze"][0]["aus"] == "m1" and w.zeichnungen_text().count("kreis") == 1
    w.runde([at.ruf("zeichne", formen=[k, {"form": "linie", "x": 1, "y": 1, "x2": 9, "y2": 9}])])  # ein Haus aus Linien ist eine Zeichnung
    assert arten(w)[-1] == "zeichne"


def test_loser_text_wird_schild_und_ein_kreis_auf_der_tafel_bleibt_auf_der_tafel():
    w = werk()
    w.runde([at.ruf("zeichne", formen=[{"form": "pfeil", "x": 500, "y": 500, "x2": 600, "y2": 600}, {"form": "text", "x": 480, "y": 480, "text": "Hier"}])])
    assert w.buehne.post[-1]["setze"][0]["text"] == "Hier"
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, {"form": "liste", "eintraege": ["a", "b"]}])])
    t = next(z[2] for z in w.zeichnungen if z[2]["form"] == "liste")
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": t["x"] + 5, "y": t["y"] + 5, "x2": t["x"] + 40, "y2": t["y"] + 30}])])
    assert arten(w)[-1] == "zeichne"


def test_claude_erfaehrt_wo_die_marke_jetzt_steht():
    w = werk()
    w.marken.welt = Welt()
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 200, "y": 150, "x2": 260, "y2": 180}])])
    w.marken.welt.schieb(100, 0)
    w.marken.blick()
    x = w.abbild.zum_bild(*w.abbild.zum_schirm(200, 150))[0]
    neu = w._ohne_verblasste()[0][2]["x"]
    assert neu > x + 30
    del w.marken.welt.f[1]
    w.marken.blick()
    assert w.zeichnungen_text() == ""


def test_erklaeren_am_bildschirm_mit_einer_wandernden_marke(monkeypatch):
    monkeypatch.setattr(Werkzeuge, "_sprich_und_warte", lambda self, satz, m: self.buehne.sende({"art": "sage", "text": satz}))
    w = werk()
    k = {"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50}
    schritte = [{"satz": "Hier.", "formen": [{**k, "name": "A"}]}, {"satz": "Dann hier.", "formen": [{**k, "x": 300, "x2": 400, "form": "rahmen"}]}, {"satz": "Ein Gedanke."}, {"satz": "Zurück.", "hebe": [{"name": "A"}]}]
    e = w.runde([at.ruf("erklaere", schritte=schritte, frage="Klar?")])[0]
    post = [p for p in w.buehne.post if p["art"] in ("marken", "sage", "zeichne", "hebe")]
    assert "is_error" not in e and [p["art"] for p in post] == ["marken", "sage", "marken", "sage", "sage", "marken", "sage"]
    ziele = [p["setze"][0] for p in post if p["art"] == "marken"]
    assert [z.get("aus") for z in ziele] == [None, "m1", "m2"] and ziele[2]["x"] == ziele[0]["x"]
    w.wische_fluechtige()
    assert "kreis" in w.zeichnungen_text()  # wie die Tafel: übersteht die Antwort des Nutzers
    w.runde([at.ruf("erklaere", schritte=[{"satz": "Neu."}], frage="?")])
    assert "kreis" not in w.zeichnungen_text()


def test_tafel_umziehen_laesst_marken_stehen():
    w = werk()
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 10, "y": 700, "x2": 60, "y2": 740}])])
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, {"form": "liste", "eintraege": ["a", "b"]}])])
    w.buehne.post.clear()
    w.tafel_umziehen("oben rechts")
    assert "marken_weg" not in [p["art"] for p in w.buehne.post] and "kreis" in w.zeichnungen_text()
    assert not any(f["form"] == "kreis" for p in w.buehne.post if p["art"] == "zeichne" for f in p["formen"])


def test_welle_beim_klick_und_spur_beim_ziehen_erst_nach_dem_pfoertner():
    w = werk()
    w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    x, y = w.abbild.zum_schirm(100, 100)
    assert {"art": "tippe", "x": x, "y": y} in w.buehne.post
    w.runde([at.ruf("left_click_drag", True, start_coordinate=[100, 100], coordinate=[200, 200])])
    assert [p["art"] for p in w.buehne.post].count("zug") == 1
    w.buehne.post.clear()
    from dirigent.pfoertner import Lage
    w.haende.unter[w.abbild.zum_schirm(300, 300)] = Lage("chrome.exe", "PostFinance", "Weiter", "button")
    assert w.runde([at.ruf("left_click", True, coordinate=[300, 300])])[0]["is_error"]
    assert "tippe" not in [p["art"] for p in w.buehne.post]


# -- Bühne: steht im Quelltext (ein Browser fehlt in den Tests; gemessen und angesehen mit Playwright) ------------------------------------------------------
def test_buehne_bringt_die_marken_mit_und_bleibt_sparsam():
    js, seite = (WEB / "marken.js").read_text(encoding="utf-8"), buehne.seite()
    assert "/*MARKEN*/" not in seite and "/*MARKEN_CSS*/" not in seite and "const marken = new Map()" in seite
    assert "innerHTML" not in js and "setInterval" not in js and "addEventListener" not in js  # nur Text, kein eigener Takt, keine Maus
    assert "wandert = unterwegs.size ? requestAnimationFrame(wandere) : 0" in js  # steht alles, läuft nichts
    assert "if (ruhig || m.fort)" in js and js.count("ruhig") >= 6  # weniger Bewegung gilt überall
    css = (WEB / "marken.css").read_text(encoding="utf-8")
    assert css.count("pointer-events:none") >= 3 and "prefers-reduced-motion" in css and "@import" not in css and "http://" not in css.replace("http://www.w3.org/2000/svg", "")


@pytest.mark.skipif(sys.platform == "win32", reason="nur der Quelltext")
def test_keine_hooks():
    quelle = Path(haften.__file__).read_text(encoding="utf-8")
    assert "SetWindowsHookEx" not in quelle and "SetWinEventHook" not in quelle and "GetWindowText" not in quelle.replace("titel_von", "")


def test_der_satz_liegt_nie_auf_dem_ziel():
    """Blase und Figur suchen ihren Platz nach dem Ziel der Marke, nicht nach dem Ort, an dem sie gerade vorbeifliegt."""
    js, marken = ((WEB / n).read_text(encoding="utf-8") for n in ("buehne.js", "marken.js"))
    assert ".concat(markenZiele())" in js and "kastenVon(m.form)" in marken[marken.index("const markenZiele"):][:200]


def test_nach_dem_notstopp_kommt_keine_marke_mehr():
    w = werk()
    w.stopp.set()
    with pytest.raises(Exception, match="Notstopp"):
        w._marken_setzen([KREIS], [KREIS], 60, False)
    assert not w.marken._marken


# -- eine Stelle, von der er redet (zeigen.py) ------------------------------------------------------------------------------------------------------
LUPE = {**KREIS, "form": "unterstrich", "y": 240, "lupe": {"bild": "data:image/png;base64,", "ort": [250, 300, 850, 400]}}


def gezeigt(element=None, formen=(LUPE,), **zeiten):
    m, w, post, ids, weiter = bau(element, formen)
    m.zeigt(ids)
    if zeiten:
        m.lass(ids, **zeiten)
    return m, w, post, ids, weiter


def test_das_bild_geht_zuerst_die_marke_spaeter_und_beide_sagen_es_der_buehne():
    m, w, post, (i,), weiter = gezeigt(lupe_s=5, marke_s=20)
    weiter(4)
    assert post == [] and m.form(i)["lupe"]
    weiter(2)
    assert post == [{"art": "lupe_weg", "id": i}] and "lupe" not in m.form(i)
    weiter(15)
    assert post[1:] == [{"art": "marken_weg", "ids": [i]}] and m.form(i) is None


def test_solange_er_redet_hat_es_kein_ende():
    m, w, post, (i,), weiter = gezeigt()
    weiter(50)
    assert post == [] and m.sichtbar(i)


@pytest.mark.parametrize("ort", [(350, 225), (600, 350)])
def test_die_maus_auf_stelle_oder_bild_haelt_beides(ort):
    m, w, post, (i,), weiter = gezeigt(lupe_s=5, marke_s=20)
    w.ort = ort
    for _ in range(40):
        weiter(1)
    assert post == [] and m.unter_maus([i])
    w.ort = (5, 700)
    weiter(1)
    weiter(1)
    assert {"art": "lupe_weg", "id": i} in post and not m.unter_maus([i])


def test_die_maus_darf_auch_nach_einem_umzug_des_fensters_drauf_sein():
    m, w, post, (i,), weiter = gezeigt()
    w.schieb(100, 50)
    weiter()
    w.ort = (940, 440)  # die rechte untere Ecke des Bilds, mitgewandert
    assert m.unter_maus([i])


def test_lag_die_maus_schon_dort_zaehlt_sie_nicht():
    m, w, post, ids, weiter = bau(None, (LUPE,))
    w.ort = (350, 225)
    m.zeigt(ids)
    assert not m.unter_maus(ids)
    w.ort = (352, 226)
    assert m.unter_maus(ids)


@pytest.mark.parametrize("element", [None, KNOPF])
def test_ein_klick_nimmt_alles_ein_rad_zuerst_das_bild(element):
    m, w, post, (i,), weiter = gezeigt(element)
    w.tu(klicks=1, klick_ort=(500, 500))
    weiter()
    assert {"art": "marken_weg", "ids": [i]} in post
    m, w, post, (i,), weiter = gezeigt(element)
    w.tu(rad=1, rad_ort=(500, 500))
    weiter()
    assert post[0] == {"art": "lupe_weg", "id": i}


def test_eine_stelle_ueber_zwei_zeilen_geht_als_ganzes():
    m, w, post, (a, b), weiter = gezeigt(None, ({**KREIS, "form": "unterstrich"}, LUPE))
    c = m.setze([KREIS], 60, bleibt=True)[0]
    m.nimm([a])
    assert m.form(b) is None and m.form(c)
