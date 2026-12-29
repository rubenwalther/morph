"""Die Figur und eine Tafel mit der Maus auf den anderen Bildschirm ziehen: Die Bühne ist ein einziges Fenster und kommt mit, und was man hält, liegt dort sofort wieder unter der Maus. Dazu der Stammplatz und
der Ruheplatz, unter dem plötzlich Text steht. Die echte Seite in Chromium auf zwei Bildschirmen (zwei_schirme.py). Braucht einen Browser, sonst überspringen sich die Tests."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from test_bedienung_seite import browser  # noqa: F401,E402
from test_tafelwahl import fenster  # noqa: E402
from zwei_schirme import Zwei  # noqa: E402

LAGEN = {"links davon, höher und kleiner": [(0, 0, 1100, 700, 1.0), (-900, -80, 900, 600, 1.0)],
         "rechts davon, feiner und grösser": [(0, 0, 1100, 700, 1.0), (1100, 150, 2000, 1300, 2.0)],
         "darüber, und unten 150 Prozent": [(0, 0, 1650, 1050, 1.5), (200, -700, 1300, 700, 1.0)]}


@pytest.fixture
def bau(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    alle = []

    def neu(lage="links davon, höher und kleiner", **mehr):
        alle.append(Zwei(browser, monkeypatch, LAGEN[lage] if isinstance(lage, str) else lage, **mehr))
        return alle[-1]
    yield neu
    for z in alle:
        z.zu()
        assert not [f for f in z.fehler if "Zeichnung" not in f]


def mitte(s, x=.5, y=.5): return s[0] + s[2] * x, s[1] + s[3] * y
def nah(a, b, um=3): return abs(a[0] - b[0]) <= um and abs(a[1] - b[1]) <= um


@pytest.mark.parametrize("lage", LAGEN)
def test_ueber_die_kante_gezogen_liegt_sie_drueben_unter_der_maus_und_wohnt_dort(bau, lage):
    z = bau(lage)
    a, b = z.schirme
    z.packe_figur()
    ziel = mitte(b, .4, .55)
    z.geh_nach(*ziel, schritte=30, sieh=True)
    z.warte(700)
    s = z.sieh()
    assert s.liegt == b[:2] and s.da and nah(s.figure, (ziel[0], ziel[1] - 5 * 1), 8)
    assert z.umzuege == [False]  # als sich das Fenster bewegte, war nichts zu sehen, und es bewegte sich nur einmal
    for ort, s in z.seen:  # nie in der falschen Grösse, nie am alten Ort, nie doppelt: Es gibt nur diese eine
        if s.da:
            assert s.size == pytest.approx(next(q[2:4] for q in z.schirme if q[:2] == s.liegt), abs=2)
            assert s.liegt == a[:2] or nah(s.figure, ort, 160), (ort, s.figure)  # drüben schon im ersten Bild bei der Maus
    z.los()
    z.warte(6000)
    z.mouse(*mitte(b, .9, .2))
    z.warte(500)
    s, wo = z.sieh(), json.loads((Path(__import__("os").environ["DIRIGENT_DATEN"]) / "Dirigent" / "figur_platz.json").read_text())
    assert nah(s.figure, (ziel[0], ziel[1] - 5), 8) and z.w._away == b[:2] == z.bedienung.home() and not s.schweif
    assert wo == [pytest.approx((s.figure[0] - b[0]) / b[2], abs=.01), pytest.approx((s.figure[1] - b[1]) / b[3], abs=.01)]  # gemerkt wie bisher: als Anteil des Bildschirms


def test_auf_der_kante_zittern_bringt_die_buehne_nicht_ins_flattern(bau):
    z = bau()
    z.packe_figur()
    z.geh_nach(2, 300)
    for n in range(20):
        z.mouse(-8 if n % 2 else 6, 300 + n)
        z.warte(33)
    assert z.umzuege == [] and z.sieh().da
    z.geh_nach(-60, 300)
    z.warte(500)
    for n in range(20):
        z.mouse(8 if n % 2 else -9, 300 + n)
        z.warte(33)
    assert z.umzuege == [False] and z.sieh().liegt == (-900, -80)
    z.mouse(-3, 300)
    z.los()
    z.warte(1500)
    x, y = z.sieh().figure
    assert z.sieh().liegt == (-900, -80) and -60 <= x <= -50  # losgelassen rückt sie ganz ins Bild


@pytest.mark.parametrize("wann", ["kaum drüben", "mitten im Umzug", "weit geworfen"])
def test_losgelassen_bevor_die_buehne_da_ist(bau, wann):
    z = bau()
    z.packe_figur()
    z.geh_nach(3, 300)
    ziel = {"kaum drüben": (-5, 310), "mitten im Umzug": (-300, 250), "weit geworfen": (-300, 250)}[wann]
    if wann == "weit geworfen":  # zwischen zwei Blicken ist die Maus schon dort, und der Finger oben
        z.mouse(*ziel)
        z.los()
    else:
        z.mouse(*(ziel if wann == "kaum drüben" else (-60, 290)))
        z.warte(66)
        z.mouse(*ziel)
        z.los()
    z.mouse(-700, 100)  # und die Hand geht gleich weiter: Es gilt, wo er losliess
    z.warte(2500)
    s = z.sieh()
    assert s.liegt == (-900, -80) and nah(s.figure, (min(ziel[0], -56), ziel[1] - 5), 8) and z.w._away == (-900, -80)


def test_beginnt_ein_reflex_waehrend_er_ihn_haelt_ist_die_ecke_nicht_sein_platz(bau):
    z = bau()
    z.packe_figur()
    z.geh_nach(600, 300)
    z.send(art="leihe", an=True)
    z.warte(200)
    z.los()
    z.warte(500)
    assert "platz" not in [t["was"] for t in z.tat]
    z.send(art="leihe", an=False)
    z.warte(1500)
    s = z.sieh()
    assert s.da and 0 < s.figure[0] < 1100 and 0 < s.figure[1] < 700


def test_kommt_die_buehne_nicht_bleibt_sie_am_rand(bau):
    z = bau()
    z.w.over_there = lambda *a: False
    z.packe_figur()
    z.geh_nach(-200, 300)
    z.warte(500)
    assert z.sieh().figure[0] == pytest.approx(0, abs=4)  # an der Maus geht sie bis an die Kante
    z.los()
    z.warte(2500)
    assert z.sieh().figure[0] == pytest.approx(56, abs=2) and z.umzuege == [] and [t["was"] for t in z.tat][-1] == "platz" and z.w._away is None


TAFEL = [{"form": "tafel", "text": "Bremsweg"}, {"form": "liste", "eintraege": ["Tempo mal zwei", "Weg mal vier"]}]


def zeichne(z, formen=TAFEL):
    e = z.w.run_round([at.ruf("zeichne", formen=formen, bleiben=True)])[0]
    assert "is_error" not in e
    z.warte(9000)
    return z.sieh().bretter


@pytest.mark.parametrize("lage", ["links davon, höher und kleiner", "rechts davon, feiner und grösser"])
def test_eine_tafel_haengt_drueben_an_derselben_stelle_an_der_maus(bau, lage):
    z = bau(lage)
    a, b = z.schirme
    (l, o, r, u), = zeichne(z)
    griff = z.packe_tafel((l, o, r, u))
    ziel = mitte(b, .5, .7)
    z.geh_nach(*ziel, schritte=24, sieh=True)
    z.warte(800)
    mal = b[4] / a[4]  # drüben gleich gross in Punkten, wie ein Fenster, das man hinüberzieht
    soll = (ziel[0] - (griff[0] - l) * mal, ziel[1] - (griff[1] - o) * mal)
    (brett,) = z.sieh().bretter
    assert nah(brett, soll, 4) and brett[2] - brett[0] == pytest.approx((r - l) * mal, abs=4) and z.umzuege == [False]
    assert all(len(s.bretter) <= 1 for _, s in z.seen)
    z.los()
    z.warte(3000)
    (brett,) = z.sieh().bretter
    assert nah(brett, soll, 6) and {f["schirm"] for _, _, f in z.w.drawings} == {b[:2]} and z.w._lies_at[:2] == b[:2]
    t = next(f for _, _, f in z.w.drawings if f["form"] == "tafel")
    assert t["gestellt"] and t["verschoben"]


def test_eine_geworfene_tafel_kommt_ganz_ins_bild(bau):
    z = bau()
    (l, o, r, u), = zeichne(z)
    griff = l + .5 * (r - l), o + .8 * (u - o)
    z.mouse(*griff)
    z.warte(1000)
    z.mouse(griff[0] + 2, griff[1])
    assert z.key(0x0201)
    z.geh_nach(4, 300, schritte=6)
    z.mouse(-40, 280)
    z.los()
    z.warte(4000)
    (brett,) = z.sieh().bretter
    assert z.sieh().liegt == (-900, -80) and brett[2] <= -7 and brett[1] >= -73 and {f["schirm"] for _, _, f in z.w.drawings} == {(-900, -80)}


def test_steht_neben_ihr_eine_tafel_kommt_sie_mit(bau):
    z = bau()
    zeichne(z)
    z.packe_figur()
    z.geh_nach(-500, 200, schritte=20)
    z.warte(500)
    assert z.sieh().bretter == []  # noch hält er: Zieht er doch wieder zurück, steht sie dort wie davor
    z.los()
    z.warte(3000)
    (brett,), s = z.sieh().bretter, z.sieh()
    assert s.liegt == (-900, -80) and brett[0] >= -900 and brett[2] <= 0 and {f["schirm"] for _, _, f in z.w.drawings} == {(-900, -80)}


def test_hin_und_wieder_zurueck_ist_nichts_geschehen(bau):
    z = bau()
    vorher = zeichne(z)
    z.packe_figur()
    z.geh_nach(-300, 200)
    z.warte(500)
    z.geh_nach(700, 80)
    z.warte(500)
    z.los()
    z.warte(1500)
    assert z.umzuege == [False, False] and z.sieh().bretter == vorher and z.w._away is None and z.bedienung.home() is None and nah(z.sieh().figure, (700, 75), 8)


# -- Stammplatz ----------------------------------------------------------------------------------------------------------------------------------
def test_der_stammplatz_ist_unten_in_der_mitte_ueber_der_taskleiste(bau):
    z = bau("darüber, und unten 150 Prozent")
    z.d.config.values["buehne"] = {"stammplatz": True}
    z.w.figure.has_fixed_spot = lambda: True
    z.bedienung.show_size()
    z.warte(2500)
    unten = lambda s: (s[0] + s[2] / 2, s[1] + s[3] - 48 * s[4] - 56 * s[4])  # noqa: E731
    assert nah(z.sieh().figure, unten(z.schirme[0]), 3)
    z.send(art="zustand", zustand="thinking")
    z.send(art="flieg", x=400, y=300)  # er klickt dort
    z.warte(1500)
    assert nah(z.sieh().figure, (400 + 90 * 1.5, 300 + 72 * 1.5), 3)
    z.warte(4500)  # er denkt noch, und ist trotzdem wieder daheim
    assert nah(z.sieh().figure, unten(z.schirme[0]), 3)
    z.send(art="zustand", zustand="idle")
    z.packe_figur()
    z.geh_nach(500, -300, schritte=20)
    z.warte(500)
    z.los()
    z.warte(500)
    z.send(art="flieg", x=1000, y=-500)
    z.warte(6000)
    assert nah(z.sieh().figure, (500, -305), 8)  # verschiebbar: Dort ist jetzt sein Stammplatz
    z.d.config.values["buehne"] = {}
    z.w.figure.has_fixed_spot = lambda: False
    z.bedienung.show_size()
    z.d.config.values["buehne"] = {"stammplatz": True}
    z.w.figure.has_fixed_spot = lambda: True
    z.bedienung.show_size()
    z.warte(3000)
    assert nah(z.sieh().figure, unten(z.schirme[1]), 3)  # neu eingeschaltet beginnt er wieder unten in der Mitte


def figur(z, wer):
    z.d.config.values["buehne"] = {"skin": wer}
    for l, o, br, h, dpr in z.schirme:
        z.send(art="leiste", links=l, oben=o, unten=round(o + h - 48 * dpr), voll=False)
    z.send(art="skin", wer=wer, bewegung="bogen", look="auto")
    z.bedienung.show_size()
    z.warte(4500)


def ueber_der_leiste(s): return s[0] + s[2] / 2, s[1] + s[3] - (48 + 41.5 * 120 / 128) * s[4]


@pytest.mark.parametrize("lage", LAGEN)
def test_auch_aurora_zieht_man_ueber_die_kante_und_sie_wohnt_dort(bau, lage):
    z = bau(lage, ohne_grafik=False)
    figur(z, "aurora")
    a, b = z.schirme
    assert nah(z.sieh().figure, ueber_der_leiste(a), 4)
    z.packe_figur()
    ziel = mitte(b, .4, .45)
    z.seen.clear()
    z.geh_nach(*ziel, schritte=30, sieh=True)
    z.warte(700)
    s = z.sieh()
    assert s.liegt == b[:2] and s.da and nah(s.figure, ziel, 12) and z.umzuege == [False]  # gepackt hat er sie fünf Seitenpixel neben der Mitte
    for ort, s in z.seen:
        assert not s.da or s.liegt == a[:2] or nah(s.figure, ort, 160), (ort, s.figure)  # nicht erst unten in der Mitte
    z.los()
    z.warte(3000)
    assert nah(z.sieh().figure, ueber_der_leiste(b), 4) and z.w._away == b[:2] == z.bedienung.home()  # losgelassen fliegt sie nach unten in die Mitte, auf dem Bildschirm, auf den er sie zog
    z.mouse(*mitte(b, .9, .2))
    z.send(art="flieg", x=round(b[0] + b[2] * .7), y=round(b[1] + b[3] * .3))
    z.warte(1200)
    assert not nah(z.sieh().figure, ueber_der_leiste(b), 60)
    z.warte(6000)
    assert nah(z.sieh().figure, ueber_der_leiste(b), 4) and z.bedienung._remembered() is None  # Morph behält seinen eigenen Platz


def test_aurora_wohnt_unten_in_der_mitte_und_morph_danach_wieder_wo_er_war(bau):
    z = bau([(0, 0, 1650, 1050, 1.0)], ohne_grafik=False)
    z.packe_figur()
    z.geh_nach(400, 300)
    z.los()
    z.warte(1500)
    dort = z.sieh().figure
    figur(z, "aurora")
    assert nah(z.sieh().figure, ueber_der_leiste(z.schirme[0]), 4)
    figur(z, "morph")
    assert nah(z.sieh().figure, dort, 4) and z.bedienung._remembered() == [pytest.approx(dort[0] / 1650, abs=.01), pytest.approx(dort[1] / 1050, abs=.02)]


def test_nach_einer_tafel_kehrt_er_heim_auch_wenn_er_noch_spricht(bau):
    z = bau([(0, 0, 1650, 1050, 1.0)])
    z.d.config.values["buehne"], z.w.figure.has_fixed_spot = {"stammplatz": True}, lambda: True
    z.bedienung.show_size()
    z.warte(2500)
    daheim = z.sieh().figure
    z.send(art="zustand", zustand="speaking")
    unterwegs = []
    assert "is_error" not in z.w.run_round([at.ruf("zeichne", formen=TAFEL, bleiben=True)])[0]
    for _ in range(30):
        z.warte(100)
        unterwegs.append(z.sieh().figure)
    assert not all(nah(f, daheim, 40) for f in unterwegs)  # er malt selbst
    z.warte(9000)
    assert z.sieh().bretter and nah(z.sieh().figure, daheim, 3) and nah(daheim, (825, 1050 - 48 - 56), 3)


def test_ohne_den_schalter_bleibt_alles_wie_bisher(bau):
    z = bau()
    z.send(art="zustand", zustand="thinking")
    z.send(art="flieg", x=500, y=300)
    z.warte(6000)
    assert nah(z.sieh().figure, (590, 372), 3)


@pytest.mark.parametrize("stamm", [False, True])
def test_mit_einer_tafel_ging_er_mit_und_ist_sie_weg_kehrt_er_heim(bau, stamm):
    """Sie steht auf dem Bildschirm, auf dem er wohnt, und der Nutzer zieht sie von dort weg."""
    z = bau()
    if stamm:
        z.d.config.values["buehne"], z.w.figure.has_fixed_spot = {"stammplatz": True}, lambda: True
        z.bedienung.show_size()
        z.warte(2500)
    z.packe_figur()
    z.geh_nach(-450, 300, schritte=20)
    z.warte(600)
    z.los()
    z.warte(2000)
    daheim = z.sieh().figure
    z.auftrag(-600, 60)
    (brett,) = zeichne(z)
    z.packe_tafel(brett)
    z.geh_nach(600, 350, schritte=24)
    z.schleife(2)
    assert z.sieh().liegt == (0, 0)  # noch hält er sie
    z.los()
    z.schleife(5)
    s = z.sieh()
    assert s.liegt == (0, 0) and len(s.bretter) == 1 and z.w._away == (0, 0) and z.bedienung.home() == (-900, -80)
    z.w.explaining = False
    z.bedienung._board({"nrn": [f["nr"] for _, _, f in z.w.drawings]})  # das Kreuz an ihr
    z.schleife(6)
    s = z.sieh()
    assert s.liegt == (-900, -80) and nah(s.figure, daheim, 3) and s.bretter == [] and z.w._is_at_home()
    z.auftrag(500, 60)
    z.schleife(6)
    assert z.sieh().liegt == (-900, -80) and nah(z.sieh().figure, daheim, 3)


# -- Unter der ruhenden Figur steht plötzlich Text ----------------------------------------------------------------------------------------------------
def karte(z, text, **mehr):
    """In 16er-Feldern: Text, wo text(x, y) es sagt (Anteile)."""
    l, o, b, h, _ = next(s for s in z.schirme if s[:2] == (z.left, z.top))
    sp, ze = -(-b // 16), -(-h // 16)
    z.send(art="inhalt", links=l, oben=o, feld=[16, 16], spalten=sp, voll="".join("9" if text((i + .5) / sp, (j + .5) / ze) else "0" for j in range(ze) for i in range(sp)), **mehr)


def test_steht_unter_ihr_ploetzlich_text_geht_sie_an_die_naechste_freie_stelle(bau):
    z = bau()
    x0, y0 = z.sieh().figure
    karte(z, lambda x, y: y > .25, frei=False)
    z.warte(1500)
    assert z.sieh().figure == (x0, y0)  # nebenbei gesagt bewegt sie sich deswegen nicht
    karte(z, lambda x, y: y > .25, frei=True)
    z.warte(1500)
    x, y = z.sieh().figure
    assert y + 44 <= .25 * 700 + 8 and (x < 150 or x > 950)
    karte(z, lambda x, y: y > .25, frei=True)
    z.warte(1500)
    assert z.sieh().figure == (x, y)


def test_wo_er_sie_hinstellte_bleibt_sie_auf_dem_anderen_bildschirm_sucht_sie_sich_etwas(bau):
    z = bau()
    z.packe_figur()
    z.geh_nach(500, 300)
    z.los()
    z.mouse(900, 60)
    z.warte(1500)
    dort = z.sieh().figure
    karte(z, lambda x, y: x < .7, frei=True)
    z.warte(5000)
    assert z.sieh().figure == dort and z.w.figure.chosen_by_user((0, 0)) and not z.w.figure.chosen_by_user((-900, -80))
    z.w.stage_on(z.w._mapping_of((-900, -80)))
    z.warte(1500)
    assert nah(z.sieh().figure, (-900 + dort[0] / 1100 * 900, -80 + dort[1] / 700 * 600), 3)
    karte(z, lambda x, y: x < .7, frei=True)
    z.warte(1500)
    assert z.sieh().figure[0] > -900 + .7 * 900 + 40


GLEICHE = [(0, 0, 1650, 1050, 1.0), (1650, 0, 1650, 1050, 1.0)]


def test_auf_einem_zweiten_gleichen_bildschirm_weiss_er_wo_die_figur_steht(bau, monkeypatch):
    """Dieselbe Stelle, dieselbe Grösse, dieselbe Skalierung: Für die Seite sieht das aus, als hätte sich nichts geändert."""
    z = bau(GLEICHE)
    steht = []
    z.text_steht(monkeypatch, lambda x, y: bool(steht) and x > 1650 and y > 260, [])
    x0, y0 = z.schleife(4)
    assert z.leitung.figure_place[:2] == pytest.approx((x0, y0), abs=1)
    z.auftrag(2400, 60)
    x, y = z.schleife(8)
    assert (x, y) == (x0 + 1650, y0) and z.leitung.figure_place[:2] == pytest.approx((x, y), abs=1)  # sie flog nirgends hin
    steht.append(True)
    z.w.hands.open = [fenster(1650, 0, 3300, 1000, "Word")]
    x, y = z.schleife(20)
    assert z.fotos and x > 1650 and y + 40 <= 270


def test_eine_marke_am_gezogenen_fenster_geht_mit_solange_die_buehne_auf_seine_hand_wartet(bau):
    """Er zieht das Fenster, an dem sie haftet, auf den anderen Bildschirm und hält es noch. Die Bühne liegt so lange unverändert da: Die Marke folgt bis an die Kante, die Figur zeigt, dass sie zuhört, und
    drüben steht die Marke dort, wo das Fenster zuletzt lag."""
    z = bau(GLEICHE)
    marke = "(() => { const g = [...document.querySelectorAll('#tafel .zeiger')].at(-1), r = g.getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2, !g.classList.contains('fremd') && document.body.style.opacity !== '0']; })()"
    lage = lambda x: {"id": "m1", "x": x - 50, "y": 380, "x2": x + 50, "y2": 420}  # noqa: E731
    z.send(art="marken", setze=[{"form": "rahmen", **lage(1400)}], leise=[], weg=[], dauer_ms=60000)
    z.warte(2500)
    assert z.js(marke) == [pytest.approx(1400, abs=6), pytest.approx(400, abs=6), True]
    hoert = "document.querySelector('#figur dirigent-blob').state === 'listening'"
    assert not z.js(hoert)
    z.haelt = True
    z.send(art="schirm", links=1650, oben=0, breite=1650, hoehe=1050)
    z.send(art="marke_lage", **lage(1580))
    z.send(art="zustand", zustand="listening")
    z.warte(600)
    assert z.js(marke) == [pytest.approx(1580, abs=6), pytest.approx(400, abs=6), True] and z.js(hoert) and not z.umzuege
    z.send(art="marke_lage", **lage(1900))
    z.warte(400)
    assert not z.js(marke)[2] and z.sieh().da and not z.umzuege  # über die Kante: hier nicht mehr zu sehen, und drüben ist die Bühne noch nicht
    z.haelt = False
    z.warte(900)
    assert z.sieh().liegt == (1650, 0) and z.umzuege == [False]
    assert z.js(marke) == [pytest.approx(250, abs=6), pytest.approx(400, abs=6), True]


def test_hat_sie_platz_gemacht_bleibt_sie_dort_auch_wenn_man_ihn_spaeter_ruft(bau, monkeypatch):
    z = bau(GLEICHE[:1])
    z.text_steht(monkeypatch, lambda x, y: y > 260, [fenster(0, 0, 1650, 1000, "Word")])
    dort, n = z.schleife(15), len(z.fotos)
    assert dort[1] + 40 <= 270 and n == 2  # der zweite Blick gilt der neuen Stelle
    for _ in range(2):
        z.schleife(70)  # länger als eine Karte gilt
        z.send(art="zustand", zustand="listening")  # nur beim Namen gerufen: Ein neues Bild gibt es nicht
        z.warte(800)
        z.send(art="zustand", zustand="idle")
        for _ in range(8):
            assert nah(z.schleife(1), dort, 1)
    assert len(z.fotos) == n
    z.send(art="zustand", zustand="acting")
    z.send(art="flieg", x=500, y=600)  # war er inzwischen anderswo, kommt er dorthin zurück
    z.warte(1500)
    assert not nah(z.sieh().figure, dort, 300)
    z.send(art="zustand", zustand="idle")
    z.warte(6000)
    assert nah(z.sieh().figure, dort, 1)


def test_neben_einer_tafel_die_er_heruebergezogen_hat_sitzt_sie_nicht_auf_text(bau, monkeypatch):
    z = bau("rechts davon, feiner und grösser")
    (brett,) = zeichne(z)
    text = lambda x, y: x > 1500 and y > 250  # noqa: E731
    z.text_steht(monkeypatch, text, [fenster(1400, 200, 3100, 1400, "Word")])
    z.packe_tafel(brett)
    z.geh_nach(1900, 700, schritte=24)
    z.schleife(3)
    assert z.sieh().liegt == (1100, 150) and text(*z.sieh().figure) and not z.fotos  # solange er sie hält, bleibt alles ruhig
    z.los()
    x, y = z.schleife(20)
    (l, o, r, u), = z.sieh().bretter
    assert z.fotos and not text(x, y) and not (l < x < r and o < y < u) and z.sieh().liegt == (1100, 150)
