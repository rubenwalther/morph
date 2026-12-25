"""Mitlesen (mitlesen.py): Er liest ein Brett laufend mit, rechnet und zeigt den nächsten Zug, auf Wunsch macht er ihn. Ein nachgebautes "Vier gewinnt" gegen einen Menschen, gemalt in echte Pixel.
Dazu die Naht zwischen Alltag und Kern (reflexe.py)."""
import json
import random
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import reflexalltag as ra  # noqa: E402
from dirigent import fuerapp, reflexe  # noqa: E402
from dirigent.koordinaten import Abbild  # noqa: E402
from spielwelt import Klickfolge, Welt  # noqa: E402
from test_alltag import antwort, blasen, fertig, sagen  # noqa: E402
from test_alltag import bau as alltag_bau  # noqa: E402,F401  eine Vorrichtung
from dirigent.taten import Tat  # noqa: E402
from test_reflexalltag import SAETZE, SCHRITTE  # noqa: E402
from videoseite import Browser, Uhr  # noqa: E402

ROT, GELB = (220, 50, 40), (240, 205, 40)
# So, wie Claude es schreiben könnte: Rot ist er. Zählt die Steine, um zu wissen, wer dran ist, und rechnet einige Züge voraus
PROGRAMM = '''
def frei(b, s):
    for z in range(5, -1, -1):
        if b[z][s] == 0:
            return z
    return -1

def vier(b, z, s, w):
    for dz, ds in ((0, 1), (1, 0), (1, 1), (1, -1)):
        n = 1
        for r in (1, -1):
            y, x = z + r * dz, s + r * ds
            while 0 <= y < 6 and 0 <= x < 7 and b[y][x] == w:
                n += 1
                y += r * dz
                x += r * ds
        if n >= 4:
            return True
    return False

def wert(b, w, tief, alpha, beta):
    if tief == 0:
        return 0
    best = -1000
    for s in (3, 2, 4, 1, 5, 0, 6):
        z = frei(b, s)
        if z < 0:
            continue
        b[z][s] = w
        v = 100 + tief if vier(b, z, s, w) else -wert(b, 3 - w, tief - 1, -beta, -alpha)
        b[z][s] = 0
        if v > best:
            best = v
        alpha = max(alpha, v)
        if alpha >= beta:
            break
    return 0 if best == -1000 else best

def lies():
    b = []
    for z in range(6):
        zeile = []
        for s in range(7):
            r, g, bl = farbe(("brett", s, z))
            zeile.append(1 if r > 180 and g < 110 else 2 if r > 180 and g > 160 and bl < 120 else 0)
        b.append(zeile)
    return b

alt = None
while True:
    b = lies()
    if b != alt:
        alt = [z.copy() for z in b]
        ich = sum([len([x for x in z if x == 1]) for z in b])
        er = sum([len([x for x in z if x == 2]) for z in b])
        if ich > er:
            zug()
        else:
            best, wo = -2000, 3
            for s in (3, 2, 4, 1, 5, 0, 6):
                z = frei(b, s)
                if z >= 0:
                    b[z][s] = 1
                    v = 200 if vier(b, z, s, 1) else -wert(b, 2, 3, -1000, 1000)
                    b[z][s] = 0
                    if v > best:
                        best, wo = v, s
            zug(("brett", wo, max(frei(b, wo), 0)), text="Spalte " + str(wo + 1))
    warte(0.1)
'''


class VierGewinnt(Welt):
    """7 mal 6. Rot ist der Nutzer, Gelb ein anderer Mensch: Er überlegt eine Weile, nimmt vier, wenn er sie sieht, und verhindert sie meistens."""
    titel_, X, Y, C = "Vier gewinnt - Google Chrome", 200, 120, 80

    def __init__(self, saat=1):
        super().__init__()
        self.w, self.feld, self.dran, self.ab, self.sieger, self.zuege = random.Random(saat), [[0] * 7 for _ in range(6)], 1, 0.0, 0, []

    def frei(self, s): return next((z for z in range(5, -1, -1) if not self.feld[z][s]), -1)

    def _vier(self, z, s, w):
        for dz, ds in ((0, 1), (1, 0), (1, 1), (1, -1)):
            n = 1
            for r in (1, -1):
                y, x = z + r * dz, s + r * ds
                while 0 <= y < 6 and 0 <= x < 7 and self.feld[y][x] == w:
                    n, y, x = n + 1, y + r * dz, x + r * ds
            if n >= 4:
                return True
        return False

    def wirf(self, s, w):
        z = self.frei(s)
        if self.sieger or self.dran != w or z < 0:
            return
        self.feld[z][s] = w
        self.zuege.append((w, s))
        if self._vier(z, s, w):
            self.sieger = w
        elif all(map(all, self.feld)):
            self.sieger = 3
        self.dran, self.ab = 3 - w, self.uhr() + self.w.uniform(0.3, 1.2)

    def _gut(self, s, w):
        z = self.frei(s)
        if z < 0:
            return False
        self.feld[z][s] = w
        gut = self._vier(z, s, w)
        self.feld[z][s] = 0
        return gut

    def weiter(self):
        if not self.sieger and self.dran == 2 and self.uhr() >= self.ab:
            offen = [s for s in range(7) if self.frei(s) >= 0]
            self.wirf(next((s for s in offen if self._gut(s, 2)), None) if any(self._gut(s, 2) for s in offen) else next((s for s in offen if self._gut(s, 1)), None) if any(self._gut(s, 1) for s in offen) and self.w.random() < 0.9 else self.w.choice(offen), 2)

    def geklickt(self, x, y):
        if self.X <= x < self.X + 7 * self.C and self.Y <= y < self.Y + 6 * self.C:
            self.wirf(int(x - self.X) // self.C, 1)

    def bild(self):
        b = np.full((700, 1000, 3), 246, np.uint8)
        b[self.Y - 8:self.Y + 6 * self.C + 8, self.X - 8:self.X + 7 * self.C + 8] = (30, 70, 190)
        for z in range(6):
            for s in range(7):
                o, l = self.Y + z * self.C + 10, self.X + s * self.C + 10
                b[o:o + 60, l:l + 60] = {0: (235, 238, 245), 1: ROT, 2: GELB}[self.feld[z][s]]
        return b


@pytest.fixture
def bau(alltag_bau, tmp_path):  # noqa: F811
    offen = []

    def neu(welt, modus="morph"):
        d = alltag_bau(modus)
        d.k["freigabe"]["karten"] = "wichtig"
        w = d.werkzeuge
        d.reflexe = w.reflexe = reflexe.Reflexe(tmp_path / "reflexe.json", lambda: welt, d.buehne.sende, d.protokoll)
        w.neues_bild()
        w.abbild = Abbild(0, 0, 1484, 835, 1484, 835)
        w.selbst = d.ohnemodi
        d.reflexalltag = ra.stelle(d, True, tmp_path)
        w.neues_bild = lambda nummer=None: b"\xff\xd8"
        offen.append(d)
        return d
    yield neu
    for d in offen:
        d.reflexalltag.aus()
    ra.schalte(False)


def mitlesen(welt, **mehr):
    x, y, b = welt.f[0] + welt.X, welt.f[1] + welt.Y, welt.C
    return at.antwort(at.ruf("reflex", tu="mitlesen", name="Vier gewinnt", saetze=["hilf mir bei vier gewinnt"], programm=PROGRAMM, felder=[{"name": "brett", "art": "raster", "x": x, "y": y, "x2": x + 7 * b, "y2": y + 6 * b, "spalten": 7, "zeilen": 6}], **mehr))


def bis(was, s=20.0):
    ende = time.monotonic() + s
    while not was() and time.monotonic() < ende:
        time.sleep(0.002)
    return was()


def markiert(d):
    """Die Spalte, die gerade markiert ist, wie man sie sähe: aus den Nachrichten an die Bühne."""
    da = {}
    for p in list(d.buehne.post):
        if p["art"] == "marken":
            da = {k: v for k, v in da.items() if k not in p["weg"]} | {m["id"]: m for m in p["setze"]}
            for m in p["setze"]:
                da.pop(m.get("aus"), None)
        elif p["art"] == "marken_weg":
            da = {} if not p.get("ids") else {k: v for k, v in da.items() if k not in p["ids"]}
    return next(iter(da.values()), None)


def spalte(welt, m): return (m["x"] + m["x2"]) // 2 - welt.f[0] - welt.X >= 0 and ((m["x"] + m["x2"]) // 2 - welt.f[0] - welt.X) // welt.C


def spiele(d, welt, s=60.0):
    """Er schaut hin und wirft, wo die Marke steht; gerechnet wird wirklich."""
    ende = time.monotonic() + s
    while not welt.sieger and time.monotonic() < ende:
        m = markiert(d)
        if welt.dran == 1 and m is not None:
            welt.wirf(spalte(welt, m), 1)
            assert bis(lambda: markiert(d) is None or welt.sieger, 5)  # der andere ist dran: Dann steht nichts da
        time.sleep(0.002)


def test_er_zeigt_jeden_zug_bis_stopp_und_gewinnt_gegen_einen_menschen(bau):
    welt = VierGewinnt()
    d = bau(welt)
    d.claude.antworten = [mitlesen(welt), antwort("Ich lese mit.")]
    sagen(d, "Hilf mir mal bei dem Spiel gegen meinen Kollegen")
    assert "Er zeigt jetzt auf" in d.claude.zurueck and "«Spalte" in d.claude.zurueck and "Raster brett jetzt (7 Spalten, 6 Zeilen" in d.claude.zurueck
    assert markiert(d)["neben"] == [300, 170, 860, 650]  # Figur und Schild stehen neben dem Brett, nie darauf
    assert d.reflexalltag.liest_mit and not d.beschaeftigt()  # der Auftrag ist zu Ende, er liest weiter, und man kann mit ihm reden
    spiele(d, welt)
    assert welt.sieger == 1 and not [g for g in welt.getan if g[0].endswith("click")]  # gezeigt, nie selbst geklickt
    d.satz("Stopp", True)
    assert bis(lambda: not d.reflexalltag.liest_mit, 1) and bis(lambda: markiert(d) is None, 1)
    # Beim nächsten Mal genügt der Satz, ohne Claude
    welt.__init__(2)
    n = len(d.claude.auftraege)
    sagen(d, "Hilf mir wieder bei Vier gewinnt")
    assert len(d.claude.auftraege) == n and d.reflexalltag.liest_mit and bis(lambda: markiert(d) is not None, 5)


def test_mach_du_zeig_nur_und_die_maus_gehoert_dem_nutzer(bau):
    welt = VierGewinnt(3)
    d = bau(welt)
    d.claude.antworten = [mitlesen(welt), antwort("Ich lese mit.")]
    sagen(d, "Lies bei dem Spiel mit")
    sagen(d, "Mach du")
    assert bis(lambda: sum(w == 1 for w, _ in welt.zuege) >= 3) and len(d.claude.auftraege) == 1  # ohne Claude, und nie zweimal derselbe Zug
    klicks = [g for g in welt.getan if g[0] == "left_click"]
    assert len(klicks) <= sum(w == 1 for w, _ in welt.zuege) + 1
    welt.maus_merken = lambda: setattr(welt, "maus_weg", True)
    assert bis(lambda: "ich zeige nur noch" in blasen(d) or welt.sieger, 10) and d.reflexalltag.liest_mit  # er griff selbst zur Maus: ab jetzt nur zeigen, aber weiterlesen
    assert welt.sieger or not d.reflexalltag.mit.selbst
    sagen(d, "Okay das reicht")
    assert not d.reflexalltag.liest_mit and "ich lese nicht mehr mit" in blasen(d)


def test_anderes_fenster_ruht_verschoben_liest_weiter_und_anders_gross_bricht(bau):
    welt = VierGewinnt(4)
    d = bau(welt)
    d.claude.antworten = [mitlesen(welt), antwort("Ich lese mit.")]
    sagen(d, "Lies bei dem Spiel mit")
    welt.vorn_ = 8
    assert bis(lambda: markiert(d) is None, 3) and d.reflexalltag.liest_mit
    welt.vorn_, welt.f[0] = 7, 160
    assert bis(lambda: (m := markiert(d)) is not None and m["x"] > 160 + welt.X, 3)  # am neuen Ort
    welt.f[2] = 700  # viel schmaler: Darin liegt alles woanders
    assert bis(lambda: "Der Reflex ist gebrochen, hier sieht jetzt etwas anders aus" in blasen(d), 5) and not d.reflexalltag.liest_mit and d.reflexalltag.sammlung.alle["vier gewinnt"]["gebrochen"]


@pytest.mark.parametrize("programm, sagt", [("while True:\n    taste(\"left\")\n    warte(0.1)", "taste"), ("while True:\n    x = 1", "endet"), ("import os", "Zeile 1")])
def test_ohne_haende_ohne_ende_und_nie_fremder_code(bau, programm, sagt):
    welt = VierGewinnt()
    d = bau(welt)
    a = mitlesen(welt)
    a.content[0].input["programm"] = programm
    d.claude.antworten = [a, antwort("Das ging nicht.")]
    sagen(d, "Lies bei dem Spiel mit")
    assert "Es liest NICHT mit" in d.claude.zurueck and sagt in d.claude.zurueck and not d.reflexalltag.liest_mit and "vier gewinnt" not in d.reflexalltag.sammlung.alle


def test_nur_was_sicher_von_ihm_kommt(bau):
    welt = VierGewinnt()
    d = bau(welt, "immer")
    d.claude.antworten = [mitlesen(welt), antwort("Nein.")]
    sagen(d, "Hilf mir bei dem Spiel", taste=False)
    assert not d.reflexalltag.liest_mit and "sicher vom Nutzer" in d.claude.zurueck


# -- die übrige Naht zum Kern --------------------------------------------------------------------------------------------------------------------------------------
KNOEPFE = [{"name": n.lower(), "art": "stelle", "x": 100 + l, "y": 50 + o, "x2": 100 + l + b, "y2": 50 + o + h} for n, l, o, b, h in Klickfolge.KNOEPFE]
FOLGE = "\n".join(["taste(\"Escape\")", "warte(0.05)", *(z for a, b in zip(Klickfolge.KNOEPFE, Klickfolge.KNOEPFE[1:]) for z in (f"klick(\"{a[0].lower()}\")", f"sitzt(\"{a[0]}\", warte_bis(\"{b[0].lower()}\", 1))")), "klick(\"fertigstellen\")"])


def test_auch_ein_programm_des_kerns_behaelt_immer_den_besten_versuch(bau, tmp_path):
    d = bau(Klickfolge())

    def ueben(programm, **mehr): return d.werkzeuge._w_reflex(tu="ueben", name="Als PDF sichern", programm=programm, felder=KNOEPFE, **mehr)[0]
    def platte(): return next(iter(reflexe.Reflexe(tmp_path / "reflexe.json", None).alle.values()), None)
    halb = FOLGE.replace("warte_bis(\"querformat\", 1)", "warte_bis(\"querformat\", 0.05)")
    ueben(halb)
    assert platte() is not None and not platte()["kann"] and d.reflexe.alt == []  # sofort gespeichert, nicht erst am Ende des Auftrags
    ueben(FOLGE)
    erster = platte()
    assert erster["kann"] and erster["programm"] == FOLGE
    ueben(FOLGE.replace("warte(0.05)", "warte(3)"))  # geht auch, ist aber langsamer
    assert platte()["programm"] == FOLGE and platte()["jetzt"] == erster["jetzt"]
    ueben(halb)
    d.reflexe.beende()
    assert platte()["programm"] == FOLGE and platte()["kann"]
    assert "'Als PDF sichern'" in d.reflexe.text() and any(x["id"] == "als pdf sichern" for x in d.reflexalltag.fuer_app())


def test_bricht_ein_programm_des_kerns_fragt_er_dasselbe(bau):
    d = bau(Klickfolge())
    r = {"name": "als pdf sichern", "titel": "Als PDF sichern"}
    d.werkzeuge.uhr, d.werkzeuge.schlafe = (u := Uhr()), u.schlafe
    gut, brach = reflexe.Bogen("fertig", griffe={"Datei": 0}), reflexe.Bogen("anders", "Das Feld datei sieht ganz anders aus")
    assert not d.reflexalltag.kern_brach(r, gut, "Mach das als PDF") and not blasen(d)
    assert d.reflexalltag.kern_brach(r, brach, "Mach das als PDF") and "Der Reflex ist gebrochen" in blasen(d)
    d.reflexalltag.spiele("Mach das als PDF")
    assert "diesmal gewöhnlich fertig" in d.reflexalltag.text() and "sieht ganz anders aus" in d.reflexalltag.text()


def test_die_sammlung_in_der_app_zeigt_beide_arten_und_jeder_knopf_tut_etwas(bau, monkeypatch):
    d, post = bau(Klickfolge()), []
    monkeypatch.setattr(fuerapp.leitung, "app_da", lambda: True)
    a = d._fuer_app = fuerapp.FuerApp(d, lambda art, daten: post.append((art, json.loads(json.dumps(daten)))))
    d.reflexe.geaendert = a.reflexe
    s, b = d.reflexalltag.sammlung, Browser()
    d.haende = d.hand = d.werkzeuge.haende = b
    d.werkzeuge.uhr, d.werkzeuge.schlafe = b.uhr, b.uhr.schlafe
    for name in ("Als PDF sichern", "Lied auf YouTube"):
        d.werkzeuge._w_reflex(**({"tu": "ueben", "name": name, "programm": FOLGE, "felder": KNOEPFE} if "PDF" in name else
                                 {"tu": "ueben", "name": name, "saetze": SAETZE, "schritte": SCHRITTE, "inhalt": [{"platz": "lied", "wert": "Geheim"}], "zweiter": [{"platz": "lied", "wert": "Yesterday"}]}))
    liste = post[-1][1]["liste"]
    assert [x["titel"] for x in liste] == ["Lied auf YouTube", "Als PDF sichern"] and not any(k in str(post) for k in ("search_query", "Geheim"))
    assert liste[0]["zustand"] == "kann" and "von" not in liste[0] and "von" not in liste[1]
    n = len(b.gespielt)
    a._tu_reflex({"tat": "ausprobieren", "id": "lied auf youtube"})  # mit dem Beispiel, das sich Claude ausdachte
    fertig(d)
    assert b.gespielt[n:] == ["Yesterday (Official Video)"] and not d.claude.auftraege
    a._tu_reflex({"tat": "umbenennen", "id": "lied auf youtube", "neu": "Musik"})
    a._tu_reflex({"tat": "vergessen", "id": "musik"})
    assert [x["titel"] for x in post[-1][1]["liste"]] == ["Als PDF sichern"]
    a._tu_reflex({"tat": "zurueck", "id": "musik"})
    s.alle["musik"]["gebrochen"] = {"nr": 2, "grund": "Nichts hier passt"}
    s.sichere()
    assert post[-1][1]["liste"][0]["zustand"] == "gebrochen"
    a._tu_reflex({"tat": "reparieren", "id": "musik"})
    fertig(d)
    assert d.claude.auftraege == ["Reparier den Reflex «Musik»"]
    a._tu_reflex({"tat": "vergessen", "id": "als pdf sichern"})  # und die des Kerns wie bisher
    assert [x["titel"] for x in post[-1][1]["liste"]] == ["Musik"]


def test_ein_programm_des_kerns_bricht_im_ganzen_programm_und_die_frage_kommt(bau, monkeypatch):
    welt = Klickfolge()
    d = bau(welt)
    d.werkzeuge._w_reflex(tu="ueben", name="Als PDF sichern", programm=FOLGE, felder=KNOEPFE, rufe=["Mach das PDF"])
    d.ohnemodi._vorn = lambda: (welt.prozess_, welt.titel_)
    welt.da = lambda i: i == 0  # nach dem ersten Klick kommt nichts mehr
    d.werkzeuge.uhr, d.werkzeuge.schlafe = (u := Uhr()), u.schlafe
    erste, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: erste.append(str(messages[0]["content"])) or stream(messages=messages, **kw)
    sagen(d, "Als PDF sichern")
    assert "Der Reflex ist gebrochen. Soll ich ihn reparieren" in blasen(d) and len(erste) == 1 and "diesmal gewöhnlich fertig" in erste[0]


def test_was_er_eben_erst_nachlas_geht_vor_und_es_bleibt_bei_einem_angebot(bau):
    d = bau(Klickfolge())
    d.ablaeufe = N(alle={}, hinweis="", text=lambda: "")
    d.werkzeuge.nachlesen = N(zu_ende=lambda gut: True, text=lambda: "", geklappt=lambda: None, gescheitert=lambda *a, **k: "", neuer_auftrag=lambda: None)
    for _ in range(3):
        d.reflexalltag.oefter.lief("Leg den Editor links", [Tat("fenster", "Editor", "links", "", "", 0.0, 1), Tat("type", "Feld", "", "", "", 0.0, 1)], 5.0)
    d.werkzeuge.taten.neuer_auftrag()
    for _ in range(2):
        d.werkzeuge.taten.merke("fenster", {"titel": "Editor", "platz": "links"}, "OK", "Leg den Editor links")
        d.werkzeuge.getan = [*d.werkzeuge.getan, "fenster(Editor)"]
    d.ohnemodi.zu_ende(N(art="fertig", text="Erledigt.", sekunden=5.0), "Leg den Editor links", "Erledigt.")
    assert "Soll ich mir merken, wie das geht?" in blasen(d) and "einen Reflex daraus machen" not in blasen(d)


def test_auch_beim_kern_kommen_die_vier_momente_mit_echten_zahlen_und_nie_zwei_zeichen_fuer_dasselbe(bau):
    from test_reflexalltag import addons_attrappe
    d, gesehen = bau(Klickfolge()), []
    d.addons = addons_attrappe(gesehen.append)
    d.werkzeuge.uhr, d.werkzeuge.schlafe = (u := Uhr()), u.schlafe  # auf seine Frage antwortet niemand

    def ueben(programm): return d.werkzeuge._w_reflex(tu="ueben", name="Als PDF sichern", programm=programm, felder=KNOEPFE)[0]
    def was(): return [p["was"] for p in d.buehne.post if p["art"] == "reflex" and p["was"] not in ("stand", "hand")]
    halb = FOLGE.replace("warte_bis(\"querformat\", 1)", "warte_bis(\"querformat\", 0.05)")
    ueben(halb)
    assert not gesehen
    ueben(FOLGE)
    m = gesehen[-1]
    assert m["was"] == "gelernt" and m["name"] == "Als PDF sichern" and len(m["versuche"]) == 2 and m["versuche"][0] < m["versuche"][1] == 1.0 and m["vorher_s"] > 0 and m["nachher_s"] > 0 and not m["naht"]
    assert "kann" not in was() and was()[-1] == "weg"  # das Add-on feiert, der Kern nicht auch noch
    assert d._reflex_los("Als PDF sichern", "Mach das als PDF")
    assert gesehen[-1]["was"] == "angewendet" and next(p for p in reversed(d.buehne.post) if p.get("was") == "laeuft")["spaet"] > 0
    d.reflexe.alle["als pdf sichern"]["programm"] = halb  # das Fenster ist langsamer geworden
    assert not d._reflex_los("Als PDF sichern", "Mach das als PDF")  # Claude ist dran
    b = gesehen[-1]
    assert b["was"] == "gebrochen" and b["kennung"] == m["kennung"] and b["versuche"] == m["versuche"] and 0 < b["stelle"] < 1 and "Der Reflex ist gebrochen" in blasen(d)
    ueben(FOLGE)
    assert gesehen[-1]["was"] == "repariert" and gesehen[-1]["naht"] and gesehen[-1]["stelle"] == b["stelle"]
    assert d.reflexe.alle["als pdf sichern"]["programm"] == FOLGE  # der reparierte gilt, auch wenn der alte einmal schneller war
    d.addons = None
    ueben(FOLGE)
    assert was()[-1] == "kann"  # ohne das Add-on wie bisher
    assert d._reflex_los("Als PDF sichern", "Mach das als PDF") and next(p for p in reversed(d.buehne.post) if p.get("was") == "laeuft")["spaet"] == 0
