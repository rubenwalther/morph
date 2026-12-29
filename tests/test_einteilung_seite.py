"""Tafeln, die den Platz nutzen, auf der echten Seite im Browser: ziehen, loslassen, Zuruf, Stopp mittendrin. Die Rechnung dahinter prüft test_einteilung.py."""
import itertools

import pytest

from tafel_im_browser import SIEHT, TafelImBrowser
from test_einteilung import FORMEL, GRAPH, LISTE, MODELL, NETZ, TABELLE, ZEIT

TITEL = {"form": "tafel", "text": "Alkoholische Gärung"}


@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as p:
        try:
            br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as f:  # noqa: BLE001 (kein Chromium geladen)
            pytest.skip(f"kein Browser: {str(f)[:80]}")
        yield br
        br.close()


@pytest.fixture
def auf(browser):
    da = []

    def bau(*formen, mehr=None, ruhig=True, **kw):
        t = TafelImBrowser(browser, ruhig=ruhig, **kw)
        da.append(t)
        assert t.zeichne([TITEL, *formen], mehr=mehr).startswith("OK")
        return t
    yield bau
    for t in da:
        assert not t.fehler
        t.zu()


def felder(t):
    """Name -> Feld in Seitenpixeln, wie das Hauptprogramm glaubt."""
    a = t.w.view
    return {f.get("name") or f["form"]: tuple(v / t.dpr for v in (*a.to_screen(f["x"], f["y"]), *a.to_screen(f["x2"], f["y2"]))) for _, _, f in t.w.drawings}


def sauber(t, klein=11.5):
    s = t.sieh()
    assert s["raus"] == [] and s["ueber"] == [] and s["klein"] >= klein, (s["raus"], s["ueber"], s["klein"], s["wort"])
    return s


def test_an_der_ecke_gezogen_ordnet_es_sich_und_beide_wissen_es(auf):
    t = auf(NETZ, LISTE, GRAPH)
    t.fertig()
    sauber(t)
    buchstaben = lambda: t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg) text')].map(t => t.textContent.replace(/[^\\p{L}]/gu, '').length).reduce((a, b) => a + b, 0)")  # noqa: E731
    n = buchstaben()
    for b, h, neben in ((360, 860, False), (1240, 480, True), (1200, 860, None)):
        t.auf(b, h)
        s, f = sauber(t), felder(t)
        assert s["brett"][2] - s["brett"][0] == pytest.approx(b, abs=70) and [round(v) for v in s["brett"]] == pytest.approx([round(v) for v in f["tafel"]], abs=3)
        je = {nr: q for nr, *q in s["felder"]}
        for _, _, q in t.w.drawings:  # was gezeichnet ist, liegt in dem Feld, das das Hauptprogramm kennt
            l, o, r, u = f[q.get("name") or q["form"]]
            x = je[q["nr"]]
            assert x[0] >= l - 6 and x[1] >= o - 6 and x[2] <= r + 6 and x[3] <= u + 6, (q["form"], x, (l, o, r, u))
        if neben is not None:
            assert any(p[2] <= q[0] or q[2] <= p[0] for p, q in itertools.combinations([f["L"], f["N"], f["G"]], 2)) is neben
        assert buchstaben() == n  # Zeilen werden mehr oder weniger, Wörter fehlen keine
    assert len([p for p in t.post if p["art"] == "zeichne"]) == 1
    t.fass()  # und gleich nochmals: Auch dann weiss die Seite schon, wie es sich ordnet
    t.zieh(-300, 0, 3)
    s = t.sieh()["brett"]
    assert (s[2] - s[0]) / (s[3] - s[1]) < 0.9 * 1200 / 860
    t.lass()


def test_waehrend_er_zieht_steht_immer_alles_da(auf):
    t = auf(NETZ, LISTE, FORMEL, ruhig=False)
    t.fertig()
    t.warte(500)
    worte = """[...document.querySelectorAll('#tafel > g:not(.weg) text')].filter(t => t.style.opacity !== '0').map(t => t.textContent.replace(/\\s+/g, '').length).reduce((a, b) => a + b, 0)"""
    voll = t.pg.evaluate(worte)
    x, y = t.fass()
    for i in range(24):
        t.mouse(x - 18 * i, y + 9 * i)
        t.warte(16)
        s = t.sieh()
        assert t.pg.evaluate(worte) >= 0.9 * voll and s["raus"] == [], (i, s["raus"])
    t.place = (x - 18 * 23, y + 9 * 23)
    t.lass()
    sauber(t)


def test_so_klein_dass_man_nichts_mehr_liest_wird_sie_nicht(auf):
    t = auf(TABELLE, ZEIT)
    t.fertig()
    t.auf(200, 120)
    s = sauber(t)
    assert s["brett"][2] - s["brett"][0] > 220


def test_einzelheiten_erst_auf_der_grossen(auf):
    t = auf(NETZ, LISTE, mehr=[{"zu": "N", "an": "h", "text": "ein Pilz, der ohne Luft lebt"}, {"zu": "L", "an": "z2", "text": "über 40 Grad stirbt sie"}])
    t.fertig()
    da = lambda: t.pg.evaluate("document.querySelectorAll('#tafel .notizen').length")  # noqa: E731
    assert da() == 0
    t.auf(1300, 860)
    assert da() == 2
    sauber(t)
    assert t.w.change_board("kleiner") and t.w.change_board("kleiner")
    t.fertig()
    t.warte(600)
    assert da() == 0
    sauber(t)


@pytest.mark.parametrize("wann", ["beim Zeichnen", "beim Ziehen"])
def test_stopp_und_wisch_weg_mittendrin(auf, wann):
    """Er redet hinein, während sich alles bewegt: Nichts Halbes bleibt stehen, und die Maus hängt an nichts."""
    t = auf(NETZ, LISTE, GRAPH, ruhig=False)
    if wann == "beim Ziehen":
        t.fertig()
        t.warte(500)
    else:
        t.warte(700)
    x, y = t.fass()
    for i in range(6):
        t.mouse(x - 30 * i, y + 20 * i)
        t.warte(16)
    t.send({"art": "anhalten"})  # "Stopp"
    t.warte(30)
    t.mouse(x - 300, y + 150)
    t.bis(f"({SIEHT}).n > 10")  # bis die Wörter gelandet sind
    t.w.wipe_everything()
    t.mouse(x - 320, y + 160)
    t.warte(60)
    t.finger("los")
    t.warte(500)
    assert t.pg.evaluate("document.querySelectorAll('.brett').length + document.querySelectorAll('#tafel > g').length") == 0
    assert t.zeichne([TITEL, LISTE]).startswith("OK")
    t.fertig()
    t.warte(300)
    sauber(t)


def test_antwortet_das_hauptprogramm_nicht_wird_sie_als_ganzes_kleiner(auf):
    t = auf(NETZ, LISTE)
    t.fertig()
    t.w.send_arrangement = lambda nr: None
    vorher = t.sieh()["brett"]
    x, y = t.fass()
    t.mouse(x - 100, y - 60)
    t.warte(200)
    s = t.sieh()
    assert (s["brett"][2] - s["brett"][0]) / (s["brett"][3] - s["brett"][1]) == pytest.approx((vorher[2] - vorher[0]) / (vorher[3] - vorher[1]), abs=0.02)
    t.lass()


def test_die_ziehprobe_von_pruef_dich(auf):
    """"Prüf dich" misst damit die Bilder je Sekunde: hin und zurück durch die Einteilungen, und danach steht alles wie vorher."""
    t = auf(NETZ, LISTE, GRAPH, ruhig=False)
    t.fertig()
    t.warte(400)
    t.w.send_arrangement(t.tafel()["nr"])
    vorher = t.sieh()["brett"]
    t.send({"art": "ziehprobe", "nr": 7, "ms": 1500})
    ende = 200
    while not any(a.get("nr") == 7 for a in t.antworten) and ende:
        t.warte(50)
        ende -= 1
    a = next(a for a in t.antworten if a.get("nr") == 7)
    assert a["ok"] and a["plaene"] >= 2
    t.bis(f"({SIEHT}).n > 10")
    assert t.sieh()["brett"] == pytest.approx(vorher, abs=2)
    sauber(t)


def test_ein_modell_neben_text_und_bei_125_prozent(auf):
    t = auf(MODELL, LISTE, breite=2400, hoehe=1350, dpr=1.25)
    t.fertig()
    for b, h in ((420, 700), (1300, 700)):
        t.auf(b, h)
        s = t.sieh()
        assert s["raus"] == [] and not [u for u in s["ueber"]]
        f = felder(t)
        assert all(a[2] <= c[0] + 2 or c[2] <= a[0] + 2 or a[3] <= c[1] + 2 or c[3] <= a[1] + 2 for a, c in itertools.combinations([f["3D"], f["L"]], 2))


# -- Wie es aussieht: ein Gedanke ist mint, alles andere tritt zurück --------------------------------------------------------------------------------------
KURVE = {"form": "graph", "name": "G", "x_name": "km/h", "kurven": [{"ausdruck": "(x/3.6)^2/14", "von": 0, "bis": 120}], "marken": [{"x": 30, "y": 5, "text": "5 m"}, {"x": 60, "y": 19.8, "text": "60: 20 m"}, {"x": 120, "y": 79.4, "text": "79 m"}]}
WORTE = "[...document.querySelectorAll('#tafel > g:not(.weg) text')].map(t => t.textContent)"


def test_am_graphen_stehen_nur_die_werte_die_etwas_sagen_und_daneben_das_warum(auf):
    t = auf(KURVE)
    t.fertig()
    s = sauber(t)
    worte = t.pg.evaluate(WORTE)
    assert sorted(w for w in worte if w not in ("Alkoholische Gärung",)) == sorted(["5 m", "20 m", "79 m", "30", "60", "120", "km/h", "= 5 m"])  # die 60 steht an der Achse, nicht zweimal
    assert t.pg.evaluate("[...document.querySelectorAll('#tafel rect.haeuschen')].slice(0, 3).map(r => r.getBoundingClientRect().width)") == pytest.approx([4 * (q := t.pg.evaluate("document.querySelectorAll('#tafel rect.haeuschen')[2].getBoundingClientRect().width")), 2 * q, q], rel=0.02)  # 1, 4 und 16 Häuschen
    assert s["brett"][2] - max(q[3] for q in s["felder"]) < 60  # bis fast an den Rand


@pytest.mark.parametrize("kurve, marken", [("x^3/100", [{"x": 10, "y": 10, "text": "a"}, {"x": 20, "y": 80, "text": "b"}]), ("x^2 + 9", [{"x": 3, "y": 18, "text": "a"}, {"x": 6, "y": 45, "text": "b"}]), ("x^2", [{"x": 3, "y": 9, "text": "a"}, {"x": 7, "y": 49, "text": "b"}])])
def test_quadrate_nur_wo_es_wirklich_ein_quadrat_ist(auf, kurve, marken):
    t = auf({"form": "graph", "name": "G", "kurven": [{"ausdruck": kurve, "von": 0, "bis": 20}], "marken": marken})
    t.fertig()
    assert t.pg.evaluate("document.querySelectorAll('#tafel rect.haeuschen').length") == 0


def test_der_weg_auf_den_es_ankommt_ist_mint(auf):
    netz = {"form": "netz", "name": "N", "hervor": ["s", "a", "z"], "knoten": [{"id": k, "text": k.upper()} for k in "saz"], "kanten": [{"von": "s", "nach": "a", "text": "2"}, {"von": "a", "nach": "z", "text": "3"}, {"von": "s", "nach": "z", "text": "9"}]}
    t = auf(netz)
    t.fertig()
    sauber(t)
    assert t.pg.evaluate("[document.querySelectorAll('#tafel .s.weg-linie:not(.leise)').length, document.querySelectorAll('#tafel .s.weg-linie.leise').length, document.querySelectorAll('#tafel .marke').length]") == [4, 2, 0]


def test_ein_merksatz_hat_keinen_kasten_und_eine_hochzahl_ist_der_gedanke(auf):
    t = auf({"form": "kasten", "name": "K", "text": "Das Tempo zählt im Quadrat"}, FORMEL)
    t.fertig()
    sauber(t)
    assert t.pg.evaluate("document.querySelectorAll('#tafel rect').length") == 0
    assert t.pg.evaluate("[...document.querySelectorAll('#tafel .t-mint')].map(t => t.textContent)") == ["v", "2"]


def test_klassisch_bleibt_ein_kasten_ein_kasten(auf):
    t = auf(LISTE)
    t.pg.evaluate("document.documentElement.dataset.tafel = 'klassisch'")
    t.w.wipe_everything()
    assert t.zeichne([TITEL, NETZ, KURVE]).startswith("OK")
    t.fertig()
    assert t.pg.evaluate("[document.querySelectorAll('#tafel .f-mint > rect.grund').length > 2, document.querySelectorAll('#tafel rect.haeuschen').length]") == [True, 0]
