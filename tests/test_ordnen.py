"""Fenster ordnen: mehrere Fenster nebeneinander, untereinander, im Raster oder in Dritteln, in
echten Pixeln der Arbeitsfläche eines Bildschirms. Werkzeug ordne und fester Befehl."""
import itertools
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig, ordnen, weiche  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.windows import Fenster  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()
ZWEI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (-1920, 200, 0, 1280), "arbeit": (-1920, 200, 0, 1232)}]  # zweiter links davon, wie oft bei Laptops
_hwnd = itertools.count(100)


def f(titel, prozess, l=100, o=100, b=800, h=600, klein=False):
    return Fenster(next(_hwnd), titel, prozess, l, o, l + b, o + h, klein)


def flaeche_ok(plaetze, arbeit):
    l, o, r, u = arbeit
    assert all(l <= x and o <= y and x + b <= r and y + h <= u and b > 0 and h > 0 for x, y, b, h in plaetze)
    for (x1, y1, b1, h1), (x2, y2, b2, h2) in itertools.combinations(plaetze, 2):
        assert x1 + b1 <= x2 or x2 + b2 <= x1 or y1 + h1 <= y2 or y2 + h2 <= y1, "Fenster überlappen"


# -- Plätze -------------------------------------------------------------------------------------------------------------
def test_nebeneinander_lueckenlos():
    p = ordnen.plaetze(3, (0, 0, 3440, 1392), "nebeneinander")
    assert p == [(0, 0, 1146, 1392), (1146, 0, 1147, 1392), (2293, 0, 1147, 1392)]
    assert sum(b for _, _, b, _ in p) == 3440


def test_untereinander():
    assert ordnen.plaetze(2, (0, 0, 1920, 1040), "untereinander") == [(0, 0, 1920, 520), (0, 520, 1920, 520)]


def test_raster_quadratisch_und_ultrabreit():
    assert len({y for _, y, _, _ in ordnen.plaetze(4, (0, 0, 2560, 1392), "raster")}) == 2  # 2 mal 2
    assert len({y for _, y, _, _ in ordnen.plaetze(3, (0, 0, 3440, 1392), "raster")}) == 1  # breit: drei nebeneinander
    p = ordnen.plaetze(5, (0, 0, 1920, 1040), "raster")
    assert [b for _, _, b, _ in p] == [640, 640, 640, 960, 960]  # die letzte Zeile teilt sich die ganze Breite


def test_drittel_bleiben_drittel():
    p = ordnen.plaetze(2, (0, 0, 3000, 1000), "drittel")
    assert [(x, b) for x, _, b, _ in p] == [(0, 1000), (1000, 1000)]


@pytest.mark.parametrize("n", range(1, 13))
@pytest.mark.parametrize("art", ordnen.ANORDNUNGEN)
@pytest.mark.parametrize("arbeit", [(0, 0, 3440, 1392), (-1920, 200, 0, 1232), (0, 40, 1080, 1920)])
def test_nie_ueberlappend_und_auf_der_arbeitsflaeche(n, art, arbeit):
    p = ordnen.plaetze(n, arbeit, art)
    assert len(p) == n
    flaeche_ok(p, arbeit)


def test_bildschirme_nach_lage():
    maus_rechts, maus_links = (1000, 500), (-500, 600)
    assert ordnen.schirm_wort(ZWEI, "linken", maus_rechts) == 1 and ordnen.schirm_wort(ZWEI, "rechten", maus_rechts) == 0
    assert ordnen.schirm_wort(ZWEI, "diesem", maus_links) == 1 and ordnen.schirm_wort(ZWEI, "anderen", maus_links) == 0
    assert ordnen.schirm_wort(ZWEI, "zweiten", maus_links) == 1 and ordnen.schirm_wort(ZWEI, "1", maus_links) == 1
    assert ordnen.schirm_wort(ZWEI, "7", maus_links) is None and ordnen.schirm_wort(ZWEI[:1], "zweiten", maus_links) is None
    assert ordnen.anderer_schirm(ZWEI[:1], 5, 5) == 0 and ordnen.schirm_von(ZWEI, 99999, 5) == 0


def test_welche_fenster():
    fenster = [f("Gmail - Google Chrome", "chrome.exe"), f("Docs - Google Chrome", "chrome.exe", l=-1500, o=300),
               f("Unbenannt - Editor", "notepad.exe"), f("klein", "notepad.exe", klein=True), f("", "textinputhost.exe"),
               f("Mini", "foo.exe", b=50, h=50)]
    assert [x.titel for x in ordnen.waehle(fenster, ["chrome"])] == ["Gmail - Google Chrome", "Docs - Google Chrome"]
    assert [x.titel for x in ordnen.waehle(fenster, [], ZWEI, 0)] == ["Gmail - Google Chrome", "Unbenannt - Editor"]
    assert [x.titel for x in ordnen.waehle(fenster, ["alle"], ZWEI, 1)] == ["Docs - Google Chrome"]
    assert len(ordnen.waehle([f(f"Chrome {i}", "chrome.exe") for i in range(20)], ["chrome"])) == 12


# -- Werkzeug ordne ----------------------------------------------------------------------------------------------------
def bau(fenster, monitore=ZWEI):
    h = at.Haende()
    h.offen, h.monitore_liste = fenster, monitore
    w = Werkzeuge(h, at.Augen(schirme=((0, 0, 3440, 1440), (-1920, 200, 1920, 1080))), at.Buehne(), at.Mund(), at.Freigabe(),
                  K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def test_werkzeug_ordnet_chrome_nebeneinander():
    fenster = [f("Gmail - Google Chrome", "chrome.exe"), f("Unbenannt - Editor", "notepad.exe"), f("Docs - Google Chrome", "chrome.exe")]
    w = bau(fenster)
    e = w.runde([at.ruf("ordne", titel=["chrome"], anordnung="nebeneinander")])[0]
    assert not e.get("is_error") and "2 Fenster nebeneinander auf Bildschirm 0" in e["content"][0]["text"]
    assert w.haende.taten() == [("rechteck", "Docs - Google Chrome", (1720, 0, 1720, 1392)),
                                ("rechteck", "Gmail - Google Chrome", (0, 0, 1720, 1392))]  # das erste zuletzt: es liegt oben


def test_werkzeug_anderer_bildschirm_und_bild_folgt():
    w = bau([f("A", "code.exe"), f("B", "code.exe")])
    w.augen.wechsel_zu = lambda x, y: (setattr(w.augen, "nr", 1), True)[1] if x < 0 else False
    e = w.runde([at.ruf("ordne", titel=["code"], anordnung="untereinander", bildschirm=1)])[0]
    assert ("rechteck", "A", (-1920, 200, 1920, 516)) in w.haende.taten() and "diesen Bildschirm" in e["content"][0]["text"]
    assert w.buehne.post[-1]["art"] == "schirm" and w.buehne.post[-1]["links"] == -1920


def test_gesperrte_fenster_bleiben_wo_sie_sind():
    w = bau([f("PostFinance - Google Chrome", "chrome.exe"), f("Gmail - Google Chrome", "chrome.exe")])
    w.runde([at.ruf("ordne", titel=["chrome"], anordnung="raster")])
    assert [t[1] for t in w.haende.taten()] == ["Gmail - Google Chrome"]
    w = bau([f("KeePass", "keepass.exe")])
    assert w.runde([at.ruf("ordne", titel=["keepass"], anordnung="raster")])[0]["is_error"] and w.haende.taten() == []


def test_werkzeug_falsche_eingaben():
    w = bau([f("A", "code.exe")])
    assert w.runde([at.ruf("ordne", titel=["gibtsnicht"], anordnung="raster")])[0]["is_error"]
    assert w.runde([at.ruf("ordne", titel=["code"], anordnung="raster", bildschirm=5)])[0]["is_error"]
    assert w.runde([at.ruf("ordne", titel=["code"], anordnung="kreuz")])[0]["is_error"]
    assert w.haende.taten() == []


def test_notstopp_mitten_im_ordnen():
    w = bau([f(f"Code {i}", "code.exe") for i in range(4)])
    gesetzt = []

    def setze(fe, ziel):
        gesetzt.append(fe.titel)
        w.stopp.set()
        return ziel
    w.haende.setze_rechteck = setze
    with pytest.raises(Exception):
        w.runde([at.ruf("ordne", titel=["code"], anordnung="raster")])
    assert len(gesetzt) == 1


# -- fester Befehl ---------------------------------------------------------------------------------------------------------
KENNT = lambda n: n in ("chrome", "vs code", "paint", "spotify")  # noqa: E731


@pytest.mark.parametrize("satz,teile", [
    ("Ordne die Chrome-Fenster nebeneinander", ("nebeneinander", "", "chrome")),
    ("Kachle alle Fenster auf dem linken Bildschirm", ("raster", "linken")),
    ("Ordne Chrome und VS Code nebeneinander", ("nebeneinander", "", "chrome", "vs code")),
    ("Ordne die Helferfenster nebeneinander", ("nebeneinander", "", "helfer")), ("Ordne die Helfer an", ("raster", "", "helfer")),
    ("Leg alle Fenster untereinander", ("untereinander", "")), ("Ordne die Fenster in Drittel", ("drittel", "")),
    ("Ordne Paint und Spotify auf dem rechten Bildschirm nebeneinander", ("nebeneinander", "rechten", "paint", "spotify"))])
def test_weiche_ordnen(satz, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == ("ordnen", teile)


@pytest.mark.parametrize("satz", ["Leg eine neue Datei an", "Ordne die Dateien nach Datum", "Ordne das Zimmer auf",
                                  "Ordne Gimp und Blender nebeneinander"])
def test_weiche_kein_ordnen(satz):
    assert weiche.verstehe(satz, KENNT).art == "frei"


def dirigent(fenster, leiter=None):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k, d.protokoll, d.buehne, d.mund = K, Protokoll(None), at.Buehne(), at.Mund()
    d.werkzeuge = bau(fenster)
    d.haende, d.hand, d._leiter = d.werkzeuge.haende, d.werkzeuge.haende, leiter
    d.hand.maus = (1000, 500)  # Der Nutzer ist auf dem grossen Bildschirm
    d.figur, d.stopp = at.figur(d.buehne), threading.Event()
    return d


def test_fester_befehl_alle_auf_dem_linken():
    d = dirigent([f("A", "code.exe"), f("B", "chrome.exe", l=-1500, o=300), f("C", "notepad.exe", l=-1000, o=400)])
    assert d.fest(weiche.verstehe("Kachle alle Fenster auf dem linken Bildschirm", KENNT)) is True
    assert [t[1] for t in d.haende.taten()] == ["C", "B"] and all(t[2][0] < 0 for t in d.haende.taten())


def test_fester_befehl_ohne_treffer_geht_an_claude():
    d = dirigent([f("A", "code.exe")])
    assert d.fest(weiche.Befehl("ordnen", "x", ("raster", "", "spotify"))) is False


def test_fester_befehl_helfer_auf_den_anderen_bildschirm():
    helfer = [f("Digitec", "chrome.exe"), f("Galaxus", "chrome.exe")]
    d = dirigent(helfer + [f("Gmail - Google Chrome", "chrome.exe")], leiter=N(fenster_hwnds=lambda: [x.hwnd for x in helfer]))
    assert d.fest(weiche.verstehe("Ordne die Helfer nebeneinander", KENNT)) is True
    assert [t[1] for t in d.haende.taten()] == ["Galaxus", "Digitec"] and all(t[2][0] < 0 for t in d.haende.taten())
    d = dirigent([f("A", "code.exe")])
    assert d.fest(weiche.verstehe("Ordne die Helfer an", KENNT)) is True and "keine Helferfenster" in d.mund.gesagt[-1]
