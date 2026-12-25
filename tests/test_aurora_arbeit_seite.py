"""Aurora bei der Arbeit auf der echten Seite in Chromium, mit gestellter Uhr (web/aurora_arbeit.js, aurora_lupe.js, aurora_bogen.js): Sie wird zu dem, was Morph wirklich tut, nur solange er es tut, und nichts
wartet auf sie. Ein Ja entsteht nur auf den Knöpfen der Karte, und erst, wenn man sie ganz sieht. Gemessen wird, was gemalt ist. Braucht einen Browser, sonst überspringen sich die Tests."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_aurora_seite import A, Aurora, neu  # noqa: F401,E402
from test_bedienung_seite import browser  # noqa: F401,E402
from test_kuppe_seite import Kuppe  # noqa: E402
from test_zeigen_seite import marke  # noqa: E402

BRIEF = [120, 60, 740, 520]
ORT = f"(() => {{ const r = {A}.leinwand.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }})()"  # wo ihr Körper ist


@pytest.fixture
def a(neu): return neu()  # noqa: F811


def werk(a): return a.js(f"{A}.werk && {A}.werk.name")
def ort(a): return a.js(ORT)
def liest(a, an=True, feld=BRIEF, **mehr): a.sende(art="taetig", was="liest", an=an, **({"feld": feld} if an else mehr))
def daheim(a, ms=2600):
    a.warte(ms)
    assert a.ist_daheim() and not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2) and not a.rechnet()


# -- Lesen -----------------------------------------------------------------------------------------------------------------------------
def test_die_linie_kommt_erst_unten_an_wenn_er_alles_gelesen_hat(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    assert werk(a) == "linie" and a.ist_daheim() and a.hat("#auroradaheim canvas")  # nur ihr Körper ist fort: Satz, Zeile und Knöpfe bleiben an ihrem Platz
    l, o, r, u = a.gemalt()[0]
    assert 120 <= l < 150 and 710 < r <= 740 and u - o < 8 and 60 < o < 520
    a.warte(9000)  # er liest immer noch
    y = ort(a)[1]
    assert werk(a) == "linie" and o < y < 495
    liest(a, False, gut=True)
    hoehen = []
    for _ in range(12):
        a.warte(66)
        hoehen.append(ort(a)[1])
    assert max(hoehen) == pytest.approx(508, abs=3) and hoehen[:5] == sorted(hoehen[:5])
    a.zustand("idle")
    daheim(a)


def test_ging_es_nicht_bricht_die_linie_ab(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1300)
    y = ort(a)[1]
    liest(a, False, gut=False)
    tief = []
    for _ in range(4):
        a.warte(33)
        tief.append(ort(a)[1])
    assert max(tief) < y + 40 and werk(a) is None  # nie bis unten
    a.zustand("idle")
    daheim(a)


def test_eine_neue_seite_beginnt_wieder_oben(a):
    a.zustand("thinking")
    liest(a)
    a.warte(3000)
    tief = ort(a)[1]
    liest(a, feld=[100, 40, 1000, 640])
    a.warte(300)
    assert werk(a) == "linie" and ort(a)[1] < 100 < tief
    a.sende(art="arbeit", an=False)  # der Auftrag ist zu Ende, die Meldung ging verloren
    a.zustand("idle")
    daheim(a)


@pytest.mark.parametrize("feld", [[3000, 60, 3600, 520], [120, 60, 260, 520], [120, 60, 740, 130], None, [1, 2, 3], ["a", 0, 9, 9]])
def test_ist_das_fenster_nicht_hier_oder_winzig_bleibt_sie_daheim(a, feld):
    liest(a, feld=feld)
    a.warte(600)
    assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2)


def test_er_hoert_zu_und_sie_laesst_sofort_los(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    a.zustand("listening")
    a.warte(1500)
    assert not werk(a) and a.m("zustand") == "listening" and ort(a) == pytest.approx(a.daheim(), abs=2)


def test_der_naechste_klick_holt_sie_von_dort_wo_sie_ist(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1500)
    a.sende(art="flieg", x=900, y=200)
    a.warte(33)
    assert not werk(a) and abs(ort(a)[0] - a.figur()[0]) < 2  # sie ist wieder ganz sie selbst, ohne Sprung
    a.warte(900)
    assert a.gemalt(900, 200)[1] < 2.5 and a.gemalt()[0][2] - a.gemalt()[0][0] < 90  # mit der Spitze auf der Stelle, und kein Rest der Linie
    a.sende(art="tippe", x=900, y=200)
    a.zustand("idle")
    daheim(a, 4500)


def test_unterwegs_haelt_man_sie_daheim_an(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    x, y = a.daheim()
    a.geh(x, y - 200)
    a.geh(x, y)
    a.warte(900)
    assert a.klasse("bedient") and "halt" in a.knoepfe() and werk(a) == "linie"
    hx, hy, _ = a.ort_von("halt")
    a.klick(hx, hy)
    assert a.tat[-1]["was"] == "halt"


def test_wo_malst_du_nennt_auch_die_linie_und_nicht_den_halben_bildschirm(a):
    """Videomodus ohne Blinzeln (dirigent/darunter.py): Was hier fehlt, stünde auf dem Bild, das Claude vom Dokument bekommt."""
    a.zustand("thinking")
    liest(a)
    a.warte(1500)
    a.sende(art="decke", nr=7, ruhig=False)
    a.warte(100)
    orte = [k for _, *k in next(json.loads(t[8:]) for t in reversed(a.roh) if t.startswith("ANTWORT:") and '"decke"' in t)["decke"]]
    l, o, r, u = a.gemalt()[0]
    assert any(k[0] <= l and k[1] <= o and k[2] >= r and k[3] >= u for k in orte) and not [k for k in orte if (k[2] - k[0]) * (k[3] - k[1]) > .5 * a.b * a.h]


# -- Früh da sein ------------------------------------------------------------------------------------------------------------------------
def gleich(a, an=True, **mehr): a.sende(art="taetig", was="gleich", an=an, **mehr)


def test_weiss_er_dass_er_gleich_liest_liegt_die_linie_schon_oben_bereit(a):
    a.zustand("thinking")
    gleich(a, wie="liest", feld=BRIEF)
    a.warte(120)
    assert a.m("name") == "idle"  # im Flug ist sie die Perle, nicht drei Tropfen
    a.warte(1100)
    oben = ort(a)[1]
    a.warte(600)
    assert werk(a) == "linie" and ort(a)[1] == pytest.approx(oben, abs=.5) and oben < 90  # sie wartet: Noch liest er nicht
    liest(a)
    a.warte(200)
    assert werk(a) == "linie" and ort(a)[1] > oben + 5  # und fährt sofort los
    liest(a, False, gut=True)
    a.warte(2600)
    assert a.m("name") == "thinking" and a.ist_daheim()  # daheim sieht man ihr wieder an, dass sie denkt
    a.zustand("idle")
    daheim(a)


@pytest.mark.parametrize("wie", [dict(wie="liest", feld=BRIEF), dict(wie="schreibt", ort=[300, 400, 301, 419]), dict(wie="traegt", ort=[300, 300]), dict(wie="meint", feld=[300, 250, 420, 270])])
def test_kommt_es_doch_nicht_dazu_geht_sie_wieder(a, wie):
    a.zustand("thinking")
    gleich(a, **wie)
    a.warte(1100)
    assert werk(a) in ("linie", "marke", "rahmen")
    gleich(a, False)
    a.zustand("idle")
    daheim(a, 3000)


def test_der_rahmen_liegt_schon_um_die_stelle_wenn_die_marke_kommt(a):
    a.zustand("thinking")
    gleich(a, wie="meint", feld=[300, 250, 420, 270])
    a.warte(1000)
    a.sende(art="marken", setze=[dict(form="rahmen", id="z1", x=300, y=250, x2=420, y2=270)], dauer_ms=60000)
    a.sende(art="fuehrung", marke="z1", puls=True)
    a.zustand("speaking")
    for _ in range(4):
        a.warte(100)
        assert werk(a) == "rahmen" and ort(a) == pytest.approx([360, 260], abs=1)  # kein zweiter Anlauf
    a.warte(2200)
    assert not werk(a) and a.gemalt(420, 260)[1] < 40
    a.sende(art="marken_weg", ids=["z1"])
    a.sende(art="fuehrung", marke="")
    a.zustand("idle")
    daheim(a, 4500)


def test_von_unterwegs_geht_sie_gerade_zur_karte(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1500)
    x, y = ort(a)
    a.karte()
    tief = []
    for _ in range(6):
        a.warte(66)
        tief.append(ort(a)[1])
    a.warte(300)
    l, o, r, u = a.kasten("#karte")
    assert werk(a) == "karte" and max(tief) < a.daheim()[1] - 60 and a.gemalt()[0] == pytest.approx([l - 2, o - 2, r + 2, u + 2], abs=3)  # nicht zuerst heim
    a.sende(art="karte_weg")
    a.zustand("idle")
    daheim(a, 3500)


def test_was_sie_auch_wird_ihre_knoepfe_bleiben_unten_in_der_mitte(a):
    """Ein Nutzer, eine Stelle: Satz, Knöpfe und Kreuz stehen, wo sie wohnt, und danach ist sie wieder genau dort."""
    hier = pytest.approx(a.daheim(), abs=1)
    formen = {"linie": dict(art="taetig", was="liest", an=True, feld=BRIEF), "marke": dict(art="taetig", was="schreibt", an=True, ort=[300, 400, 301, 419]), "rahmen": dict(art="zug", x=200, y=200, x2=800, y2=300, traegt=True)}
    for name, d in formen.items():
        a.zustand("thinking")
        a.sende(**d)
        a.warte(1300)
        assert werk(a) == name and a.figur() == hier and a.klasse("daheim"), name
        a.sende(art="arbeit", an=False)
        a.zustand("idle")
        daheim(a, 3500)
    x, y = a.daheim()
    a.sende(**formen["linie"])
    a.warte(1200)
    a.geh(x, y - 200)
    a.geh(x, y)
    assert a.druecke()  # an ihrem Platz genommen und weggezogen
    for i in range(1, 9):
        a.stell(x + 45 * i, y - 45 * i)
        a.warte(33)
    a.lass()
    a.stell(550, 20)
    daheim(a, 3500)


# -- Tippen ----------------------------------------------------------------------------------------------------------------------------
def test_die_textmarke_steht_wo_er_tippt_und_geht_mit(a):
    def tippt(x, y=400, h=19): a.sende(art="taetig", was="schreibt", an=True, ort=[x, y, x + 1, y + h])
    a.zustand("thinking")
    tippt(300)
    a.warte(900)
    l, o, r, u = a.gemalt()[0]
    assert werk(a) == "marke" and r - l < 8 and (l + r) / 2 == pytest.approx(300.5, abs=1.5) and 396 < o < u < 423
    for x in (340, 420, 420.4):
        tippt(x)
        a.warte(200)
    assert ort(a)[0] == pytest.approx(420.9, abs=1)
    a.sende(art="taetig", was="schreibt", an=False)
    a.zustand("idle")
    daheim(a)


def test_kennt_windows_den_textcursor_nicht_rahmt_sie_das_feld(a):
    a.zustand("thinking")
    a.sende(art="taetig", was="schreibt", an=True, feld=[300, 400, 640, 440])
    a.warte(1100)
    l, o, r, u = a.gemalt()[0]
    assert werk(a) == "rahmen" and [l, o, r, u] == pytest.approx([296, 396, 644, 444], abs=3) and a.gemalt(470, 420)[1] > 15  # darin steht nichts von ihr
    a.sende(art="taetig", was="schreibt", an=False)
    a.zustand("idle")
    daheim(a)


# -- Zeigen und Ziehen --------------------------------------------------------------------------------------------------------------------
def test_sie_schliesst_sich_um_genau_die_stelle_und_zeigt_dann_darauf(a):
    a.zustand("speaking")
    a.sende(art="marken", setze=[dict(form="rahmen", id="z1", x=300, y=250, x2=420, y2=270)], dauer_ms=60000)
    a.sende(art="fuehrung", marke="z1", puls=True)
    a.warte(420)
    assert a.js("+getComputedStyle(document.querySelector('#tafel .zeiger')).opacity > .9 && document.querySelectorAll('#tafel .zeiger path').length === 2")  # auf die Marke wartet niemand
    a.warte(700)
    l, o, r, u = a.gemalt()[0]
    assert werk(a) == "rahmen" and l < 300 < 420 < r and o < 250 < 270 < u and r - l < 150 and u - o < 50
    a.warte(2200)
    assert not werk(a) and a.gemalt(420, 260)[1] < 40 and not a.klasse("daheim")  # daneben, mit der Spitze darauf, solange er davon redet
    a.sende(art="marken_weg", ids=["z1"])
    a.sende(art="fuehrung", marke="")
    a.zustand("idle")
    daheim(a, 4500)


def test_nur_ein_ding_traegt_sie_und_nur_wenn_es_ging(a):
    zug = dict(art="zug", x=200, y=200, x2=800, y2=420)
    a.zustand("thinking")
    a.sende(**zug)
    a.warte(900)
    assert not werk(a) and a.ist_daheim()  # eine Markierung im Text
    a.sende(**zug, traegt=True)
    a.warte(150)
    a.sende(art="taetig", was="traegt", an=False)  # der Nutzer griff zu
    nie = []
    for _ in range(12):
        a.warte(100)
        nie.append(ort(a))
    assert not any(x > 640 and y < 500 for x, y in nie)
    a.warte(1500)
    a.sende(**zug, traegt=True)
    wege = []
    for _ in range(30):
        a.warte(66)
        if werk(a) == "rahmen":
            wege.append(ort(a))
    assert wege[0] == pytest.approx([200, 200], abs=40) and wege[-1] == pytest.approx([800, 420], abs=3) and [p[0] for p in wege] == sorted(p[0] for p in wege)
    a.zustand("idle")
    daheim(a, 3500)


def test_seine_tafel_holt_sie_unterwegs_ein_und_setzt_sie_mit_ab(a):
    a.zustand("thinking")
    a.sende(art="zeichne", formen=[dict(form="tafel", nr="t1", text="Fristen", x=140, y=80, x2=560, y2=300)], dauer_ms=60000, bleibt=True)
    a.warte(4000)
    vorher = a.kasten(".brett")
    a.sende(art="verlege", nr="t1", k=[540, 140, 960, 360], titel=[1, 400, 60], je={"t1": [1, 400, 60]})
    a.warte(530)  # so lange gleitet sie, mit oder ohne Aurora
    tafel = a.kasten(".brett")
    assert tafel == pytest.approx([540, 140, 960, 360], abs=2) and vorher[0] < 200 and werk(a) == "rahmen"
    a.warte(200)
    assert a.gemalt()[0] == pytest.approx([533, 133, 967, 367], abs=4)
    a.zustand("idle")
    daheim(a, 3500)


# -- Die Karte: Sie ist ihr Rand, und ein Ja entsteht nur auf ihren sichtbaren Knöpfen ---------------------------------------------------------
def test_sie_oeffnet_sich_zur_karte_und_zieht_sich_wieder_zusammen(a):
    a.karte()
    a.warte(1200)
    l, o, r, u = a.kasten("#karte")
    L, O, R, U = a.gemalt()[0]
    assert werk(a) == "karte" and [L, O, R, U] == pytest.approx([l - 2, o - 2, r + 2, u + 2], abs=2.5) and a.m("farbe") == "gelb"
    assert a.ist_daheim() and u < a.unten and a.js("+getComputedStyle(document.querySelector('#karte')).opacity") == 1
    a.sende(art="karte_weg")
    a.zustand("thinking")
    a.warte(700)
    assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2)
    a.zustand("idle")
    daheim(a)


def test_ein_ja_gibt_es_erst_wenn_man_den_knopf_ganz_sieht(a):
    a.stell(20, 20)
    a.karte()
    gesehen = []
    for _ in range(30):
        a.warte(33)
        offen = a.js("+getComputedStyle(document.querySelector('#karte')).opacity >= .98")
        ja = [f for f in a.fang.flaechen if f.tue["was"] == "ja"]
        assert offen or not ja, "ein Knopf, den man noch nicht ganz sieht"
        gesehen.append((offen, bool(ja)))
    assert not gesehen[0][0] and gesehen[-1] == (True, True) and next(i for i, g in enumerate(gesehen) if g[0]) * 33 < 600  # und lange wartet man darauf nicht


def test_nur_auf_den_knoepfen_entsteht_ein_ja_nie_auf_ihr(a):
    a.karte()
    a.warte(1800)
    l, o, r, u = a.kasten("#karte")
    jx, jy, _ = a.ort_von("ja")
    mitte = ((l + r) / 2, (o + u) / 2)
    x, y = a.daheim()
    for punkt in [mitte, (l - 1.5, mitte[1]), (r + 1.5, mitte[1]), (mitte[0], o - 1.5), (mitte[0], u + 1.5), (l + 12, o + 12), (x, y)]:  # ihr Körper, ihr Rand, ihr Platz daheim
        a.geh(*punkt)
        a.warte(300)
        a.klick()
        assert not [t for t in a.tat if t["was"] in ("ja", "nichtmehr", "nein")], punkt
    a.geh(20, 20)
    a.warte(900)
    a.klick(jx, jy)
    assert [t["was"] for t in a.tat if t["was"] == "ja"] == ["ja"]


def test_kommt_die_karte_waehrend_sie_unterwegs_ist_steht_sie_trotzdem_sofort_da(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    a.karte()
    a.warte(420)
    assert a.js("+getComputedStyle(document.querySelector('#karte')).opacity") > .95
    a.warte(2600)
    assert werk(a) == "karte"  # und sie kommt nach
    assert a.js("document.querySelector('#karte').classList.contains('ausihr')") is False  # ohne dass die Karte nochmals verschwindet


def test_laeuft_eine_uhr_ab_gehoert_der_rand_der_uhr(a):
    a.karte(sekunden=6)
    a.warte(1200)
    assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2) and a.js("getComputedStyle(document.querySelector('#kl')).stroke") != "none"
    a.karte()  # er hält ihn an, jetzt fragt er
    a.warte(1300)
    assert werk(a) == "karte"
    a.karte(sekunden=6)
    a.warte(1300)
    assert not werk(a) and a.hat("#karte.da") and ort(a) == pytest.approx(a.daheim(), abs=2)


def test_faellt_die_grafikkarte_mitten_darin_aus_bleibt_die_karte(a):
    a.karte()
    a.warte(100)
    a.js(f"{A}.leinwand.dispatchEvent(new Event('webglcontextlost'))")
    for ms, da in ((250, False), (1500, True)):  # zuerst ohne sie, dann ist sie wieder da: Die Karte steht die ganze Zeit
        a.warte(ms)
        assert a.js("+getComputedStyle(document.querySelector('#karte')).opacity") == 1 and "ja" in a.knoepfe() and a.hat("dirigent-aurora") is da


@pytest.mark.parametrize("wie", ["ruhig", "weggeschickt", "riesig"])
def test_wo_es_nicht_passt_bleibt_die_karte_wie_sie_war(neu, wie):  # noqa: F811
    a = neu(**{"ruhig": dict(ruhig=True), "riesig": dict(breite=1700, hoehe=950, dpr=2.0)}.get(wie, {}))
    if wie == "weggeschickt":
        a.fort()
        a.warte(1500)
    a.karte(**({"inhalt": "Ein langer Entwurf mit vielen Wörtern darin. " * 260} if wie == "riesig" else {}))
    a.warte(1600)
    assert not werk(a) and a.js("+getComputedStyle(document.querySelector('#karte')).opacity") == 1 and "ja" in a.knoepfe()


# -- Die Karte steht noch da, und er tut schon etwas anderes: Dann ist sie wieder sie selbst, darunter ----------------------------------------------
def rand(a): return a.js("getComputedStyle(document.querySelector('#kl')).stroke")
def steht_da(a): return a.js("+getComputedStyle(document.querySelector('#karte')).opacity") > .95
def ist_karte(a, ms=1300):
    a.warte(ms)
    return werk(a) == "karte" and steht_da(a) and "ja" in a.knoepfe() and rand(a) == "none"  # nur ihr Licht ist der Rand, nicht zwei übereinander


def ist_darunter(a, ms=700):
    """Wie früher unter der Karte, mit ihrem ganzen Körper, und die Karte bleibt dabei ruhig stehen."""
    for _ in range(ms // 33):
        a.warte(33)
        assert steht_da(a)
    return not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2) and a.gemalt()[0][1] > a.kasten("#karte")[3] and "ja" in a.knoepfe() and rand(a) != "none"


def umrisse(a, n=12):
    """So viel Platz nimmt sie ein, ein Bild ums andere."""
    aus = []
    for _ in range(n):
        a.warte(66)
        l, o, r, u = a.gemalt()[0]
        aus.append((r - l, u - o))
    return aus


def test_auf_der_karte_sieht_man_ihr_an_ob_sie_zuhoert_denkt_oder_redet(a):
    a.karte()
    assert ist_karte(a)
    a.zustand("listening")
    a.sende(art="pegel", wert=0)
    assert ist_darunter(a) and a.m("farbe") == "mint"
    leise = umrisse(a)
    a.sende(art="pegel", wert=.9)
    a.warte(400)
    laut = umrisse(a)
    assert max(max(b, h) for b, h in laut) > max(max(b, h) for b, h in leise) + 4  # seine Stimme bewegt sie
    a.zustand("thinking")
    a.sende(art="pegel", wert=0)
    assert ist_darunter(a)
    denkt = umrisse(a)
    a.zustand("speaking")
    a.sende(art="pegel", wert=.6)
    assert ist_darunter(a)
    redet = umrisse(a)
    mitte = lambda q: [sorted(x[i] for x in q)[len(q) // 2] for i in (0, 1)]  # noqa: E731
    assert max(abs(x - y) for x, y in zip(mitte(denkt), mitte(redet))) > 8  # und nicht zweimal dasselbe Bild
    a.zustand("confirm")
    assert ist_karte(a)  # er fragt wieder: Sie ist wieder der Rand


def test_ihr_tropfen_daheim_hat_ihre_farbe_auch_wenn_sie_sie_unterwegs_wechselt(a):
    tropfen = lambda: a.js("(() => { const c = document.querySelector('#auroradaheim canvas'); return [...c.getContext('2d').getImageData(c.width >> 1, c.height >> 1, 1, 1).data]; })()")  # noqa: E731
    a.karte()
    assert ist_karte(a)
    gelb = tropfen()
    a.zustand("idle")  # die Karte einer blossen Frage: Sie steht noch da, und er ruht
    assert ist_karte(a) and a.m("farbe") == "mint"
    mint = tropfen()
    assert gelb[0] > gelb[2] + 60 and mint[2] > mint[0] + 60 and gelb[3] == mint[3] == 255


def test_sagt_er_die_frage_erst_noch_oeffnet_sie_sich_danach(a):
    """Sonst öffnete sie sich, zöge sich zum Reden zusammen und öffnete sich nochmals."""
    a.zustand("thinking")
    a.karte(spricht=True)
    for _ in range(12):
        a.warte(33)
        assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2)
    assert steht_da(a)
    a.zustand("speaking")
    assert ist_darunter(a)
    a.zustand("idle")
    assert ist_karte(a)


def test_liegt_ein_ring_um_sie_ist_ihr_koerper_darin(a):
    """Ein gebrochener Reflex zeigt den offenen Ring und fragt gleich darauf mit einer Karte. Ein Add-on erfährt nur, wo sie wohnt: Dort muss sie dann auch sein."""
    a.karte()
    assert ist_karte(a)
    a.sende(art="wo", an=True, platz=True)
    assert ist_darunter(a)
    wo = json.loads([z for z in a.roh if z.startswith("WO:")][-1][3:])
    assert [wo["x"], wo["y"]] == pytest.approx(ort(a), abs=2) and wo["r"] == 60
    a.karte(aktion="Noch eine Frage?")  # auch die nächste Karte holt sie nicht heraus
    assert ist_darunter(a)
    a.sende(art="wo", an=False, platz=False)
    assert ist_karte(a)


def test_der_ring_kommt_einen_augenblick_nach_der_karte(a):
    a.karte()
    a.warte(66)
    a.sende(art="wo", an=True, platz=True)
    a.warte(500)
    assert ist_darunter(a)


def test_liegt_ein_ring_um_sie_geht_sie_auch_nicht_lesen(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    assert werk(a) == "linie"
    a.sende(art="wo", an=True, platz=True)
    a.warte(900)
    assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2)
    liest(a)
    a.warte(900)
    assert not werk(a) and ort(a) == pytest.approx(a.daheim(), abs=2)
    a.sende(art="wo", an=False, platz=False)
    liest(a)
    a.warte(1200)
    assert werk(a) == "linie"  # und danach wieder wie immer
    a.sende(art="arbeit", an=False)
    a.zustand("idle")
    daheim(a)


def test_weggeschickt_mit_offener_karte_geht_sie_ganz_weg_und_die_karte_bleibt(a):
    a.karte()
    a.warte(1200)
    a.fort()
    a.warte(1800)
    assert a.klasse("versteckt") and a.deckt() == 0 and not werk(a) and a.hat("#karte.da") and "ja" in a.knoepfe()


def test_mit_der_maus_genommen_ist_sie_wieder_sie_selbst(a):
    a.zustand("thinking")
    liest(a)
    a.warte(1200)
    x, y = a.daheim()
    a.stell(x, y - 160)
    a.warte(100)
    a.stell(x, y + 4)
    a.warte(700)
    assert a.druecke()
    for i in range(1, 9):
        a.stell(x + 30 * i, y - 40 * i)
        a.warte(33)
    a.warte(200)
    l, o, r, u = a.gemalt()[0]
    assert not werk(a) and r - l < 90 and (l + r) / 2 == pytest.approx(x + 240, abs=25)
    a.lass()


# -- Die Lupe ----------------------------------------------------------------------------------------------------------------------------
def test_die_lupe_ist_ein_glas_am_selben_ort_mit_demselben_bild(a):
    a.sende(art="marken", setze=[marke()], weg=[], leise=[], dauer_ms=60000)
    a.warte(900)
    a.pg.wait_for_timeout(150)  # das Bild entpackt sich nebenher
    a.warte(1200)
    kasten = [round(v) for v in a.kasten(".lupe")]
    assert kasten == [160, 356, 760, 451] and a.hat(".lupe.glas canvas")
    was = a.js("""(() => { const c = document.querySelector('.lupe.glas canvas'), g = c.getContext('2d'), p = (x, y) => [...g.getImageData(Math.round((x + 44) * c.width / (600 + 88)), Math.round((y + 44) * c.height / (95 + 88)), 1, 1).data]; return { mitte: p(300, 47), rand: p(4, 47), oben: p(300, 1), aussen: p(-9, 47), fern: p(-43, -43), css: [c.offsetWidth, c.offsetHeight] }; })()""")
    assert all(abs(v - s) <= 3 for v, s in zip(was["mitte"], (250, 250, 250, 255))) and was["css"] == [688, 183]  # das Bild von eben, unverändert
    assert was["oben"][3] > 240 and was["oben"][:3] != was["mitte"][:3] and 0 < was["aussen"][3] < 200 and was["fern"][3] == 0  # am Rand ihr Licht, aussen ein Schein, der ausläuft
    a.sende(art="skin", wer="morph")
    a.warte(900)
    assert a.hat(".lupe:not(.glas) img") and not a.hat(".lupe canvas") and [round(v) for v in a.kasten(".lupe")] == kasten  # bei Morph wieder das Blatt
    a.sende(art="skin", wer="aurora")
    a.warte(900)
    assert a.hat(".lupe.glas canvas")
    a.sende(art="marken_weg", ids=["m1"])
    a.warte(400)
    assert not a.hat(".lupe")


# -- Ein Reflex läuft an --------------------------------------------------------------------------------------------------------------------
BOGEN = "(() => { const c = document.getElementById('rx-faden'), g = c.getContext('2d'); if (!c.width) return 0; const d = g.getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) n += d[i] > 30; return n; })()"


def test_laeuft_ein_reflex_an_huscht_ein_bogen_um_sie(a):
    a.sende(art="sternchen")
    mal = []
    for _ in range(8):
        a.warte(66)
        mal.append(a.js(BOGEN))
    a.warte(300)
    assert max(mal) > 120 and mal[1] > 0 and a.js(BOGEN) == 0  # gut eine halbe Sekunde, danach ist nichts mehr da


# -- Bei Morph ---------------------------------------------------------------------------------------------------------------------------
def test_bei_morph_geschieht_nichts_davon(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = Kuppe(browser, monkeypatch)
    vorher = s.figur()
    for d in (dict(was="liest", an=True, feld=BRIEF), dict(was="liest", an=False, gut=True), dict(was="schreibt", an=True, ort=[300, 400, 301, 419]), dict(was="schreibt", an=False), dict(was="traegt", an=False)):
        s.sende(art="taetig", **d)
        s.warte(300)
    s.sende(art="zug", x=200, y=200, x2=800, y2=420, traegt=True)
    s.warte(900)
    assert s.figur() == pytest.approx(vorher, abs=1) and not s.fehler
    s.karte()
    s.warte(1200)
    assert not s.hat("#karte.ausihr") and s.js("+getComputedStyle(document.querySelector('#karte')).opacity") == 1 and "ja" in s.knoepfe()
    s.zu()
