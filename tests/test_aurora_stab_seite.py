"""Der Lesestab, die Lupe und der Plopp von Aurora auf der echten Seite in Chromium, mit gestellter Uhr (web/aurora_stab.js, aurora_lupe.js, aurora_buehne.js): Der Stab geht mit der Stimme oder der Maus
von Zeile zu Zeile, nimmt keinen Klick und ist sofort weg, wenn etwas anderes sie braucht. Braucht einen Browser, sonst überspringen sich die Tests."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_aurora_arbeit_seite import a, daheim, ort, werk  # noqa: F401,E402
from test_aurora_seite import A, neu  # noqa: F401,E402
from test_bedienung_seite import browser  # noqa: F401,E402
from test_zeigen_seite import bild, marke  # noqa: E402

ZEILEN = [[100, 200, 500, 220], [100, 224, 480, 244], [100, 248, 300, 268]]
STAB = "(() => { const c = document.querySelector('.stab canvas'); if (!c || !c.width) return null; const r = c.getBoundingClientRect(); return [r.left + 44, r.top + 44, r.right - 44, r.bottom - 44].map(Math.round); })()"
UNSICHTBAR = f"getComputedStyle({A}).visibility === 'hidden'"


def stab(a, wie="stimme", **mehr):  # noqa: F811
    a.send(art="stab", an=True, wie=wie, **{"bild": bild(), "von": [60, 120, 900, 420], "zeilen": ZEILEN, "mal": 2.0, **mehr})
    a.pg.wait_for_timeout(150)  # das Bild entpackt sich nebenher


def mitte(a):  # noqa: F811
    l, o, r, u = a.js(STAB)
    return (l + r) / 2, (o + u) / 2


# -- mit der Stimme ----------------------------------------------------------------------------------------------------------------------
def test_er_gleitet_mit_der_stimme_zeile_fuer_zeile_und_sie_ist_der_stab(a):  # noqa: F811
    a.zustand("speaking")
    stab(a, satz=ZEILEN, dauer=9.0, schon=0)
    a.warte(1500)
    assert a.js(UNSICHTBAR) and a.ist_daheim() and a.hat("#auroradaheim canvas")  # sie ist das Glas, und daheim liegt ihr Tropfen
    l, o, r, u = a.js(STAB)
    assert o < 200 < 220 < u and r - l > 2 * 400  # die ganze Zeile hat Platz
    hoehen = []
    for _ in range(26):
        a.warte(330)
        hoehen.append(mitte(a)[1])
    assert hoehen == sorted(hoehen) and hoehen[0] == pytest.approx(210, abs=3) and hoehen[-1] == pytest.approx(258, abs=3) and any(abs(h - 234) < 3 for h in hoehen)
    a.send(art="stab", an=False)
    a.zustand("idle")
    daheim(a, 3500)
    assert not a.hat(".stab") and not a.js(UNSICHTBAR)


def test_ueber_einer_kurzen_zeile_reicht_das_glas_nicht_ueber_das_bild_hinaus(a):  # noqa: F811
    """Sonst stünde neben dem Wort eine gefärbte Fläche, wo auf der Seite einfach Weiss ist."""
    kurz, weiss = [[100, 200, 500, 220], [100, 224, 150, 244]], a.js("(() => { const c = document.createElement('canvas'), g = c.getContext('2d'); c.width = 508; c.height = 152; g.fillStyle = '#fff'; g.fillRect(0, 0, 508, 152); return c.toDataURL('image/png'); })()")
    a.zustand("speaking")
    stab(a, satz=kurz[1:], zeilen=kurz, von=[46, 146, 554, 298], bild=weiss, dauer=9.0)
    a.warte(2500)
    l, o, r, u = a.js(STAB)
    farben = [a.js(FARBE.replace(".lupe.glas", ".stab"), [x, (o + u) / 2])[:3] for x in (l + 45, l + 120, l + 200, (l + r) / 2, r - 120, r - 45)]
    assert all(min(f) > 240 for f in farben), farben  # überall das Weiss der Seite


@pytest.mark.parametrize("was", ["listening", "karte", "flieg"])
def test_braucht_man_sie_ist_er_sofort_weg(a, was):  # noqa: F811
    a.zustand("speaking")
    stab(a, satz=ZEILEN, dauer=9.0)
    a.warte(1500)
    if was == "karte":
        a.karte()
    elif was == "flieg":
        a.send(art="flieg", x=900, y=200)
    else:
        a.zustand("listening")
    a.warte(33)
    assert not a.hat(".stab") and not a.js(UNSICHTBAR)
    a.warte(1500)
    if was == "karte":
        assert werk(a) == "karte"
        a.send(art="karte_weg")
    a.zustand("idle")
    daheim(a, 6500)


# -- unter der Maus ----------------------------------------------------------------------------------------------------------------------
def test_unter_der_maus_bleibt_sie_daheim_und_jeder_klick_geht_hindurch(a):  # noqa: F811
    a.stell(300, 212)
    stab(a, "maus")
    a.warte(1200)
    assert mitte(a)[1] == pytest.approx(210, abs=2) and a.ist_daheim() and not a.js(UNSICHTBAR) and ort(a) == pytest.approx(a.daheim(), abs=2)
    a.stell(320, 239)
    a.warte(700)
    x, y = mitte(a)
    assert y == pytest.approx(234, abs=2) and a.js("getComputedStyle(document.querySelector('.stab')).pointerEvents") == "none"
    vor = a.durch
    a.click(320, 239)
    assert a.durch == vor + 2 and a.hat(".stab")  # gedrückt und losgelassen, beides beim Fenster darunter
    a.zustand("listening")
    a.warte(600)
    assert a.hat(".stab") and a.m("state") == "listening"  # sie hört derweil zu
    a.stell(300, 380)  # keine Zeile in der Nähe: Er geht frei mit
    a.warte(700)
    assert mitte(a)[1] == pytest.approx(380, abs=2)
    a.warte(400)
    a.send(art="stab", an=False)
    a.zustand("idle")
    daheim(a, 2500)
    assert not a.hat(".stab")


def test_nach_dem_vorlesen_ist_er_wieder_unter_der_maus_und_sie_daheim(a):  # noqa: F811
    a.stell(300, 212)
    a.zustand("speaking")
    stab(a, satz=ZEILEN, dauer=9.0)
    a.warte(1500)
    assert a.js(UNSICHTBAR)
    stab(a, "maus")  # noch bevor das Glas der Stimme zu ist
    a.zustand("idle")
    a.warte(3500)
    assert a.ist_daheim() and not a.js(UNSICHTBAR) and ort(a) == pytest.approx(a.daheim(), abs=2) and mitte(a)[1] == pytest.approx(210, abs=2)
    a.send(art="stab", an=False)
    a.warte(900)
    assert not a.hat(".stab")


# -- Die Lupe: Licht auf der Stelle, das Schild, das runde Glas, der Bildwechsel ---------------------------------------------------------------
FARBE = """([x, y]) => { const c = document.querySelector('.lupe.glas canvas'), r = c.getBoundingClientRect(), k = c.width / r.width; return [...c.getContext('2d').getImageData(Math.round((x - r.left) * k), Math.round((y - r.top) * k), 1, 1).data]; }"""


def zeig(a, m, **mehr):  # noqa: F811
    a.send(art="marken", setze=[m], weg=[], leise=[], dauer_ms=60000, **mehr)
    for _ in range(4):
        a.warte(300)
        a.pg.wait_for_timeout(80)


def test_auf_dem_wortlaut_liegt_licht_und_am_rand_steht_die_antwort(a):  # noqa: F811
    m = marke()
    m["lupe"].update(felder=[[400, 300, 520, 310]], antwort="48 Franken im Monat")
    zeig(a, m)
    a.warte(1800)
    l, o, r, u = a.kasten(".lupe")
    da, daneben = a.js(FARBE, [(l + r) / 2, (o + u) / 2]), a.js(FARBE, [l + 60, (o + u) / 2])
    assert max(daneben[:3]) - min(daneben[:3]) < 4 and max(da[:3]) - min(da[:3]) > 25  # nur auf der Stelle, sonst ist das Bild unverändert
    assert a.js("[...document.querySelectorAll('#tafel .zeiger')].filter(e => getComputedStyle(e).display === 'none').length") == 1  # statt des Strichs im Bild
    s = a.kasten(".antwort.da")
    assert s[1] >= u and s[3] <= a.bottom and (s[0] + s[2]) / 2 == pytest.approx((l + r) / 2, abs=2) and a.js("document.querySelector('.antwort').textContent") == "48 Franken im Monat"
    a.send(art="marken_weg", ids=["m1"])
    a.warte(500)
    assert not a.hat(".antwort") and not a.hat(".lupe")


def test_um_ein_ding_ohne_text_ist_das_glas_rund(a):  # noqa: F811
    m = marke()
    m.update(form="kreis", x=440, y=296, x2=466, y2=322, hin=[440, 296, 466, 322])
    m["lupe"].update(x=403, y=259, x2=503, y2=359, mal=2.0, ort=[353, 370, 553, 570], strichform="kreis", rund=True)
    zeig(a, m)
    l, o, r, u = a.kasten(".lupe")
    assert r - l == pytest.approx(u - o, abs=1) and a.js(FARBE, [(l + r) / 2, (o + u) / 2])[3] > 250 and a.js(FARBE, [l + 6, o + 6])[3] < 120


def test_im_selben_zug_gleitet_das_glas_zur_naechsten_stelle_statt_zu_und_auf_zu_gehen(a):  # noqa: F811
    zeig(a, marke())
    a.warte(900)
    vor = a.kasten(".lupe")
    a.send(art="marken", setze=[{**marke("m2", x=620, y=200), "aus": "m1"}], weg=[], leise=[], dauer_ms=60000)
    a.warte(66)
    a.pg.wait_for_timeout(120)
    wege = []
    for _ in range(12):
        a.warte(66)
        assert a.js("document.querySelectorAll('.lupe').length") == 1 and a.js(FARBE, [sum(a.kasten(".lupe")[::2]) / 2, sum(a.kasten(".lupe")[1::2]) / 2])[3] > 250  # immer eines, und immer offen
        wege.append(a.kasten(".lupe")[0])
    a.warte(900)
    nach = a.kasten(".lupe")
    assert vor[0] < wege[2] < nach[0] and wege == sorted(wege) and nach[:2] == pytest.approx([380, 256], abs=2)


def test_wandert_das_fenster_im_selben_augenblick_bleibt_kein_altes_glas_liegen(a):  # noqa: F811
    """Zur nächsten Stelle und gleich darauf ein Stück gerollt: Nach einem Umzug auf den anderen Bildschirm kommt beides in einem Zug."""
    zeig(a, marke())
    a.warte(900)
    a.js("alle => { for (const b of alle) befehl(b); }", [{"art": "marken", "setze": [{**marke("m2", x=620, y=200), "aus": "m1"}], "weg": [], "leise": [], "dauer_ms": 60000}, {"art": "marke_lage", "id": "m2", "x": 620, "y": 216, "x2": 740, "y2": 216}])
    a.pg.wait_for_timeout(120)
    for _ in range(4):
        a.warte(400)
        a.pg.wait_for_timeout(60)
    assert a.js("document.querySelectorAll('.lupe').length") == 1 and a.kasten(".lupe")[:2] == pytest.approx([380, 262], abs=2)  # eines, und an der neuen Stelle
    a.send(art="wischen")
    a.warte(500)
    assert not a.hat(".lupe")


# -- Der Plopp ------------------------------------------------------------------------------------------------------------------------------
TON = """window.toene = []; window.AudioContext = class { state = 'running'; currentTime = 0; destination = {}; resume() {} suspend() {} createGain() { return { gain: { setValueAtTime() {}, linearRampToValueAtTime(v) { toene.at(-1).laut = v; }, exponentialRampToValueAtTime() {} }, connect() {} }; }
  createOscillator() { toene.push({ um: performance.now() }); return { frequency: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {}, start() {}, stop(t) { toene.at(-1).lang = t; } }; } }; void 0;"""  # Playwright calls what an expression returns


def test_kommt_sie_von_einem_flug_heim_macht_es_einmal_leise_plopp(a):  # noqa: F811
    def flug(warte=6000):
        a.send(art="flieg", x=250, y=150)
        a.warte(900)
        a.send(art="tippe", x=250, y=150)
        a.warte(warte)
        assert a.ist_daheim()
        return a.js("window.toene.length")
    a.js(TON)
    assert flug() == 0  # niemand sagte, dass es darf
    a.send(art="plopp", an=True)
    assert flug() == 1 and a.js("toene[0].laut") <= .06 and a.js("toene[0].lang") < .2
    for _ in range(3):
        flug(2600)
    um = a.js("toene.map(t => t.um)")
    assert len(um) < 4 and all(b - v >= 5000 for v, b in zip(um, um[1:]))  # nie dicht hintereinander
    a.send(art="plopp", an=False)
    a.warte(6000)
    n = a.js("toene.length")
    assert flug() == n
