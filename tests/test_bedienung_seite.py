"""Die Bedienung an der Figur, die Karte und das Eintippen auf der echten Seite, mit dem echten Fang (buehne_im_browser.py). Ohne Browser überspringen sich diese Teile.
Gemessen wird, was man sieht: Wo etwas liegt, ob es sich überlappt, und dass ein Klick genau das trifft, worauf er steht."""
import json
import sys
from types import SimpleNamespace as N

import pytest

import attrappen as at
from buehne_im_browser import ImBrowser
from morph.overlay import controls as b
from morph.overlay import stage
from morph.common import configuration, texts
from morph.common.texts import T

WEB = configuration.ROOT / "morph" / "web"


# -- Ohne Browser ----------------------------------------------------------------------------------------------------------------------
def test_es_gibt_genau_eine_bedienung():
    """Der Entwurf meldete seine Knöpfe auf eigenem Weg. Übernommen sind Aussehen und Bewegung; gemeldet wird nur, was controls.py prüft."""
    html = stage.page()
    assert html.count("FLAECHEN:") >= 1 and "APP:" not in html and "/*SYMBOLE" not in html
    assert not [p.name for p in (WEB / "app").iterdir() if p.name.startswith(("bedienung", "eintippen", "beispiel_bedienung"))]
    js = (WEB / "bedienung.js").read_text(encoding="utf-8")
    assert "lauscht'" not in js.replace("tu.lauscht", "") and "'feld'" not in js  # weder das dauernde Mikrofonzeichen noch die alte Leiste


@pytest.mark.parametrize("sprache, taste, ja, wort", [("de", "rshift", "zweimal ⇧", "Rechte Umschalttaste halten"), ("de", "f8", "zweimal F8", "F8 halten"), ("en", "rctrl", "Ctrl twice", "Hold the right Ctrl key")])
@pytest.mark.parametrize("hinweis", ["karte.hinweis", "karte.hinweis_leicht"])
def test_die_taste_steht_im_knopf_und_darunter_genuegt_ein_satz(sprache, taste, ja, wort, hinweis):
    texts.set_language(sprache)
    name = texts.key_name(taste).removeprefix("die ")
    satz = T(hinweis, taste=name)
    k = b.shortcuts_on({"hinweis": "Zu früh. " + satz[:1].upper() + satz[1:], "tasten": ["Zu früh", name.removeprefix("the "), "Escape"]})
    assert k["kurz"] == {"ja": ja, "nein": "Esc"} and k["hinweis_kurz"].startswith("Zu früh. ") and wort in k["hinweis_kurz"] and "Escape" not in k["hinweis_kurz"]  # warum ein Ja nicht zählte, bleibt stehen


def test_ein_anderer_hinweis_bleibt_ganz():
    assert b.shortcuts_on({"hinweis": T("karte.angehalten"), "tasten": ["rechte Umschalttaste", "Escape"]}) == {"kurz": {"nein": "Esc"}} == b.shortcuts_on({})


@pytest.mark.parametrize("werte, ist", [({}, (1, 1)), ({"buehne": {"figur": 1.25, "schrift": 1.15}}, (1.25, 1.15)), ({"buehne": {"figur": 1, "schrift": 1}}, (1, 1)), ({"buehne": {"figur": 40, "schrift": 0}}, (1.5, 1)),
                                        ({"buehne": {"figur": "gross", "schrift": True}}, (1, 1)), ({"buehne": {"figur": float("nan")}}, (1, 1)), ({"buehne": 3}, (1, 1))])
def test_groesse_aus_den_einstellungen(werte, ist):
    assert tuple(b.size_of(werte).values()) == ist


@pytest.fixture
def haupt(monkeypatch, tmp_path):
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))

    def bau(**werte):
        d = N(stage=at.Buehne(), config=N(values={"buehne": werte}))
        return d, b.Controls(d)
    return bau


def test_groesse_und_platz_gehen_beim_start_hinaus_und_danach_nur_eine_aenderung(haupt):
    d, x = haupt(figur=1.25, schrift=1.15)
    x.show_size()
    assert d.stage.post == [{"art": "bedienung", "figur": 1.25, "schrift": 1.15}]
    x._placed({"wo": [0.25, 0.6667]})
    x.show_size()
    assert d.stage.post[1:] == [{"art": "platz", "wo": [0.25, 0.6667]}]
    d.config.values["buehne"]["figur"] = 0.8  # ein Klick in den Einstellungen: beim nächsten Blick, 20 ms später
    x.show_size()
    assert d.stage.post[-1] == {"art": "bedienung", "figur": 0.8, "schrift": 1.15}
    d, x = haupt()  # nach einem Neustart
    x.show_size()
    assert d.stage.post == [{"art": "platz", "wo": [0.25, 0.6667]}]


@pytest.mark.parametrize("inhalt", ["", "kaputt", "[]", "[3, 0.5]", "[0.5]", '["a", 0.5]', "[NaN, 0.5]", "{}", "[-0.1, 0.2]", "[true, 0.2]"])
def test_ein_ort_ausserhalb_gilt_nie(haupt, tmp_path, inhalt):
    d, x = haupt()
    (tmp_path / "Dirigent").mkdir(exist_ok=True)
    (tmp_path / "Dirigent" / b.Controls.PLACE).write_text(inhalt, encoding="utf-8")
    x.show_size()
    assert d.stage.post == [] and b.read_place(inhalt) is None and "wo" not in (b.read_line(json.dumps({"art": "klick", "was": "platz", "wo": [5, 0.2]})) or {})


def test_auch_eine_neu_gestartete_buehne_weiss_wie_gross_und_wo():
    """Zuerst der Bildschirm, dann Grösse und Platz, die Karte am Schluss: Sonst stünde sie dort, wo die Figur nicht ist."""
    x = stage.Stage(False, None)
    for art, mehr in (("karte", {"aktion": "x"}), ("platz", {"wo": [0.2, 0.3]}), ("bedienung", {"figur": 1.5, "schrift": 1.3}), ("schirm", {"links": 0})):
        x.send({"art": art, **mehr})
    assert [k["art"] for k in x._already_known()] == ["schirm", "bedienung", "platz", "karte"]


def test_wer_nur_auf_die_taste_hoert_ist_nicht_anders_als_sonst():
    """So eingestellt ist es das Gewöhnliche: keine Marke. Mit der Maus ausgeschaltet schon."""
    gesetzt = N(is_set=lambda: False)
    d = N(stage=at.Buehne(), config=N(values={}, __getitem__=None), ear=N(listening=gesetzt), figure=N(asleep=False), always_listens=lambda: False, wake_name=lambda: "Juno")
    for an, wie in ((False, "taste"), (True, "aus")):
        class K(dict):
            values = {}
        d.config = K(ohr={"immer_zuhoeren": an})
        x = b.Controls(d)
        x._size = {"figur": 1.0, "schrift": 1.0}
        x.check()
        assert d.stage.post[-1]["wie"] == wie and d.stage.post[-1]["satz"] == "Hört nur mit der Sprechtaste"
    assert d.stage.post[0]["worte"]["klick"] == "Klick: Mikrofon aus" and d.stage.post[-1]["worte"]["klick"] == "Klick: wieder zuhören"


# -- Im Browser ------------------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as p:
        try:
            br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as e:  # noqa: BLE001 (kein Chromium geladen)
            pytest.skip(f"kein Browser: {str(e)[:80]}")
        yield br
        br.close()


@pytest.fixture
def auf(browser, monkeypatch, tmp_path):
    """auf(**mehr): eine Bühne, die Figur steht rechts in der Mitte. Am Schluss darf auf der Seite nichts schiefgegangen sein."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    da = []

    def bau(platz=(.9, .5), **mehr):
        s = ImBrowser(browser, **{"ohne_grafik": True} | mehr)
        da.append(s)
        if platz:
            s.send(art="platz", wo=list(platz))
            s.warte(100)
        s.steht()
        return s
    yield bau
    for s in da:
        fehler = [f for f in s.fehler if "GPU" not in f]
        s.zu()
        assert not fehler, fehler


def test_faehrt_man_hin_loesen_sich_drei_tropfen_und_er_bleibt_stehen(auf):
    s = auf()
    x, y = s.figure()
    for i in range(9):  # vorbei, ohne anzuhalten
        s.stell(x - 340 + i * 85, y - 6)
    s.warte(400)
    assert "tippen" not in s.knoepfe()
    ort = s.hin()
    assert s.knoepfe() == ["figur_weg", "einstellungen", "tippen", "mikro", "figur"] and s.figure() == list(ort)  # so, wie sie übereinander liegen: die Figur zuunterst
    assert s.ort_von("einstellungen")[1] < s.ort_von("tippen")[1] < s.ort_von("mikro")[1] and all(s.ort_von(w)[0] < x - 50 for w in ("einstellungen", "tippen", "mikro"))
    s.geh(*s.ort_von("tippen")[:2])
    s.warte(600)
    assert "tippen" in s.knoepfe() and s.js("document.querySelector('.satz').textContent") == "Eintippen"  # auf dem Weg dorthin geht nichts zu
    s.send(art="flieg", x=200, y=200)  # er würde gebraucht: Er holt es nach
    s.warte(300)
    assert s.figure() == list(ort)
    s.geh(300, 100)
    s.bis("!document.getElementById('figur').classList.contains('bedient')")
    s.bis("document.getElementById('bedienung').getBoundingClientRect().left < 500")


def test_ein_tropfen_liegt_genau_dort_wo_er_gemeldet_ist(auf):
    s = auf(dpr=1.5)
    s.hin()
    for was in ("einstellungen", "tippen", "mikro"):
        x, y, r = s.ort_von(was)
        l, o, r2, u = s.js(f"(() => {{ const e = [...document.querySelectorAll('.tropfen')].find(e => e.dataset.tue.includes('\"{was}\"')), r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }})()")
        assert abs((l + r2) / 2 - x) < 1.5 and abs((o + u) / 2 - y) < 1.5 and 0 < r - (r2 - l) / 2 < 5


def test_vor_morphs_eigener_maus_oeffnet_sich_nichts(auf):
    s = auf()
    x, y = s.figure()
    s.send(art="tippe", x=round(x - 10), y=round(y + 5))  # er klickt dort
    s.stell(x - 10, y + 5)
    s.warte(500)
    assert "tippen" not in s.knoepfe()
    s.geh(x + 6, y + 8, 3)  # jetzt hat sie der Nutzer
    s.bis("document.getElementById('figur').classList.contains('bedient')")


def marke(s): return s.js("[...document.querySelectorAll('.tropfen')].filter(e => getComputedStyle(e).visibility === 'visible').map(e => e.dataset.wie)")


def test_nur_eine_marke_wenn_etwas_anders_ist_als_sonst(auf):
    s = auf()
    assert marke(s) == []  # er hört auf seinen Namen: nichts zu sehen
    s.d.config["ohr"]["modus"] = "immer"
    s.bedienung.check()
    assert marke(s) == ["immer"]
    s.send(art="unterricht", an=True)  # an der Tafel stört sie
    assert marke(s) == []
    s.send(art="unterricht", an=False)
    s.d.config["ohr"]["modus"] = "morph"
    s.d.ear.listening.clear()
    s.bedienung.check()
    assert marke(s) == ["aus"]
    s.send(art="zustand", zustand="listening")  # die Taste ist unten: Er hört
    assert marke(s) == []
    s.send(art="zustand", zustand="idle")
    s.d.config["ohr"]["immer_zuhoeren"] = False  # so eingestellt
    s.bedienung.check()
    assert marke(s) == []


def test_ein_klick_aufs_mikrofon_schaltet_zuerst_aus(auf):
    s = auf()
    s.hin()
    s.geh(*s.ort_von("mikro")[:2])
    wort = lambda: s.js("document.querySelector('.satz').textContent")  # noqa: E731
    assert wort() == "Hört auf «Juno». Klick: Mikrofon aus"
    licht = lambda: s.js("getComputedStyle(document.querySelector('#figur dirigent-blob')).getPropertyValue('--dg-accent').trim()")  # noqa: E731
    mint = licht()
    assert s.click() and not s.d.ear.listening.is_set() and wort() == "Hört nur mit der Sprechtaste. Klick: wieder zuhören"
    s.warte(500)
    assert licht() == "#5C6B80" != mint  # auch ohne Grafikkarte: Licht heisst, er hört
    assert s.click() and s.d.ear.listening.is_set()
    s.warte(500)
    assert licht() == mint


def test_solange_er_arbeitet_ist_oben_anhalten(auf):
    s = auf()
    s.hin()
    assert "einstellungen" in s.knoepfe() and "halt" not in s.knoepfe()
    s.send(art="zustand", zustand="thinking")
    s.warte(400)
    assert "halt" in s.knoepfe() and "einstellungen" not in s.knoepfe() and s.click(*s.ort_von("halt")[:2]) and s.tat[-1] == {"was": "halt"}
    s.send(art="zustand", zustand="idle")
    s.send(art="stand", text="wartet auf Kontingent")  # er ruht, aber es läuft noch etwas
    s.warte(400)
    assert "halt" in s.knoepfe() and "einstellungen" not in s.knoepfe()


def test_wohin_man_ihn_zieht_dort_wohnt_er(auf):
    s = auf(platz=None)
    x, y = s.figure()
    s.geh(x, y + 6)
    s.warte(300)
    assert s.druecke()
    s.geh(500, 300)
    s.send(art="flieg", x=1100, y=100)
    s.lass()
    s.warte(200)
    s.steht()
    fx, fy = s.figure()
    assert abs(fx - 500) < 3 and abs(fy - 294) < 3
    zeile = [t for t in s.roh if t.startswith(b.PLACE)]
    wo = b.read_place(zeile[-1][len(b.PLACE):])
    assert len(zeile) == 1 and wo == [pytest.approx(500 / 1280, abs=.004), pytest.approx(294 / 760, abs=.004)]
    s.geh(1000, 700)
    s.send(art="flieg", x=1000, y=100)
    s.send(art="zustand", zustand="idle")
    s.bis("document.getElementById('bedienung').getBoundingClientRect().left > 900")
    s.bis("Math.abs(document.getElementById('bedienung').getBoundingClientRect().left - 500) < 3", 9000)


def test_aus_der_ecke_laesst_er_sich_holen_und_wohnt_nie_dort(auf):
    """"Geh weg" mit nur einem Bildschirm: Er steht klein in der Ecke. Wegziehen heisst zurückrufen, und die Ecke wird nie sein Platz."""
    s = auf(platz=(.9, .4))
    s.send(art="abseits", an=True)
    s.warte(1500)
    x, y = s.steht()
    assert x > s.b - 60 and y > s.h - 120
    s.hin()
    assert s.druecke()
    s.geh(x - 400, y - 300, schritte=12)
    s.warte(300)
    fx, fy = s.figure()
    assert fx < x - 300 and fy < y - 200 and not s.js("document.getElementById('figur').classList.contains('abseits')")  # er geht mit
    s.send(art="abseits", an=True)  # noch beim Ziehen schickt man ihn wieder weg
    s.lass()
    s.warte(200)
    assert not [z for z in s.roh if z.startswith(b.PLACE)]
    s.steht()
    s.hin()
    assert s.druecke()
    s.geh(x - 400, y - 300, schritte=12)
    s.lass()
    s.warte(200)
    wo = [b.read_place(z[len(b.PLACE):]) for z in s.roh if z.startswith(b.PLACE)]
    assert len(wo) == 1 and wo[0][0] < .75 and wo[0][1] < .7
    s.send(art="abseits", an=False)  # das Hauptprogramm weiss es jetzt auch
    s.send(art="platz", wo=wo[0])
    s.geh(200, 100)
    s.warte(4000)
    fx, fy = s.steht()
    assert abs(fx - wo[0][0] * s.b) < 5 and abs(fy - wo[0][1] * s.h) < 5


def test_hergeholt_steht_er_neben_der_maus_und_bleibt_dort(auf):
    """"Move here" (screens._beside_the_mouse schickt genau diese zwei Befehle): Er ruht neben der Maus, bis man ihm etwas anderes sagt, dann wieder dort, wo er wohnte."""
    from morph.desktop.coordinates import ScreenView
    from morph.desktop.screens import BoardPlace
    s = auf(platz=(.9, .4))
    t = BoardPlace()
    t.stage, t.hands, t.figure.usual_spot = s.d.stage, N(cursor=lambda: (420, 300)), lambda: (.9, .4)
    t._beside_the_mouse(ScreenView.of(0, 0, s.b, s.h))
    s.warte(1500)
    for ms in (0, 5000):  # auch wenn der Ruheplatz neu gesucht wird
        s.warte(ms)
        x, y = s.steht()
        assert 60 < abs(x - 420) < 160 and abs(y - 300) < 130, (x, y)
    t._place_as_usual()
    s.warte(2500)
    x, y = s.steht()
    assert abs(x - .9 * s.b) < 5 and abs(y - .4 * s.h) < 5


@pytest.mark.parametrize("breite, hoehe", [(1280, 760), (911, 512), (2293, 960)])
@pytest.mark.parametrize("wo", [(0, 0), (1, 1), (.02, .98), (.5, .4)])
def test_auf_jedem_bildschirm_liegt_er_ganz_darauf(auf, breite, hoehe, wo):
    """Gemerkt ist der Anteil des Bildschirms: Fehlt der andere oder ist dieser kleiner, liegt er trotzdem ganz zu sehen da."""
    s = auf(platz=wo, breite=breite, hoehe=hoehe, ruhig=True, werte={"buehne": {"figur": 1.5}})
    x, y = s.figure()
    assert 60 <= x <= breite - 60 and 60 <= y <= hoehe - 60 and not s.stoert()
    if wo == (.5, .4):
        assert (x, y) == (pytest.approx(breite / 2, abs=2), pytest.approx(hoehe * .4, abs=2))


# -- Die Karte ----------------------------------------------------------------------------------------------------------------------------
def test_senden_und_nein_mit_kuerzel_und_neben_den_knoepfen_bewirkt_ein_klick_nichts(auf):
    s = auf()
    nr = s.karte()
    s.steht()
    s.warte(800)
    assert s.knoepfe()[:2] == ["ja", "nein"]
    assert s.js("[...document.querySelectorAll('#karte .knopf')].map(e => [...e.children].map(k => k.textContent))") == [["Senden", "zweimal ⇧"], ["Nein", "Esc"]]
    assert s.js("document.querySelector('#karte .hk').textContent") == "Etwas ändern? Rechte Umschalttaste halten und sagen, was anders sein soll." and s.js("getComputedStyle(document.querySelector('#karte .h')).display") == "none"
    l, o, r, u = s.kasten("#karte")
    for x, y in ((l + 40, o + 30), ((l + r) / 2, (o + u) / 2), (l + 30, u - 12)):  # auf der Karte: Auch das Fenster darunter bekommt ihn nicht
        s.geh(x, y)
        s.warte(450)
        assert s.click() and s.tat.pop() == {"was": "nichts"} and s.durch == 0
    s.geh(l + 40, o - 60)
    assert not s.click()  # gleich daneben gehört er dem Fenster
    for was in ("ja", "nein"):  # wo der Knopf zu sehen ist, dort und nur dort gilt er
        q, (x, y, _) = s.kasten(f"#karte .knopf.{was}"), s.ort_von(was)
        assert abs((q[0] + q[2]) / 2 - x) <= 1 and abs((q[1] + q[3]) / 2 - y) <= 1 and q[2] - q[0] <= b.AT_MOST[0]
    s.geh(*s.ort_von("ja")[:2])
    assert not s.click(echt=False) and not s.tat  # Morphs eigener Klick geht hindurch
    s.fang.FED_IN_S = s.fang.DOUBLE_S = 0
    assert s.click() and s.tat == [{"was": "ja", "karte": nr}]


def test_eine_neue_karte_nimmt_nicht_sofort_ein_ja_an(auf):
    """Sie kann genau dort auftauchen, wo man gerade klicken will. Und eine neue Karte an derselben Stelle ist eine andere Karte."""
    s = auf()
    s.karte()
    s.steht()
    s.geh(*[(q[0] + q[2]) / 2 if i == 0 else (q[1] + q[3]) / 2 for i, q in enumerate([s.kasten("#karte .knopf.ja")] * 2)])
    zweite = s.karte("Soll ich das löschen?")
    s.warte(120)
    assert not s.click() and not s.tat
    s.warte(900)
    s.geh(s.place[0] + 4, s.place[1], 2)
    s.warte(300)
    assert s.click() and s.tat == [{"was": "ja", "karte": zweite}]


@pytest.mark.parametrize("ton, schrift, dpr, sprache", [("dunkel", 1, 1.0, "de"), ("hell", 1.3, 1.5, "de"), ("dunkel", 1.3, 1.25, "en")])
@pytest.mark.parametrize("sekunden", [0, 3])
def test_nicht_mehr_fragen_steht_leise_daneben_und_ist_ein_eigener_knopf(auf, ton, schrift, dpr, sprache, sekunden):
    """Er überdeckt nichts, ragt nicht hinaus, sieht nie aus wie das Ja, und ein Klick darauf trifft genau ihn und genau diese Karte."""
    texts.set_language(sprache)
    s = auf(ton=ton, dpr=dpr, ruhig=True, werte={"buehne": {"schrift": schrift}})
    s.bedienung.show_size()
    nr = s.karte(T("karte.gleich.klick_auf" if sekunden else "karte.frage.klick_auf", name="Einstellungen übernehmen"), "notepad++.exe · Einstellungen", "", unwichtig=True,
                 **({"sekunden": sekunden, "hinweis": T("karte.countdown_hinweis")} if sekunden else {}))
    s.steht()
    s.warte(900)
    knoepfe = ["nein", "nichtmehr"] if sekunden else ["ja", "nein", "nichtmehr"]
    assert [k for k in s.knoepfe() if k != "figur"] == knoepfe and not s.stoert()
    karte, k = s.kasten("#karte"), [s.kasten(f"#karte .{w}") for w in knoepfe]
    assert all(q[0] >= karte[0] and q[1] >= karte[1] and q[2] <= karte[2] and q[3] <= karte[3] for q in k)
    assert all(a[2] <= b_[0] or b_[2] <= a[0] or a[3] <= b_[1] or b_[3] <= a[1] for i, a in enumerate(k) for b_ in k[i + 1:])
    grund = s.js("[...document.querySelectorAll('#karte .knopf')].map(e => getComputedStyle(e).backgroundColor)")
    assert len(set(grund)) == len(grund) and s.js("(() => { const e = document.querySelector('#karte .nichtmehr span'); return e.scrollWidth <= e.clientWidth; })()")
    x, y, _ = s.ort_von("nichtmehr")
    assert s.click(x, y, echt=False) is False and not s.tat  # Morph selbst
    s.warte(900)
    assert s.click(x + 6, y) and s.tat == [{"was": "nichtmehr", "karte": nr}]


def test_auf_wichtigem_fehlt_er_und_ein_ja_genuegt(auf):
    s = auf()
    h = T("karte.hinweis_stimme", taste="rechte Umschalttaste")
    s.karte("Soll ich das löschen?", "explorer.exe", "alt.pdf", hinweis=h)
    s.steht()
    assert s.kasten("#karte .nichtmehr") is None and s.js("document.querySelector('#karte .hk').textContent") == "«Ja» oder «Nein» sagen genügt."


def test_kommen_klicks_nicht_an_steht_wieder_da_wie_es_ohne_sie_geht(auf):
    s = auf()
    s.karte()
    s.steht()
    s.send(art="finger", wie="blind", tue={})
    assert s.js("[getComputedStyle(document.querySelector('#karte .knoepfe')).opacity, getComputedStyle(document.querySelector('#karte .h')).display, getComputedStyle(document.querySelector('#karte .hk')).display]") == ["0", "grid", "none"]
    assert "Escape" in s.js("document.querySelector('#karte .h').textContent")


def test_auf_einem_foto_und_beim_umzug_gibt_es_keine_knoepfe(auf):
    s = auf()
    s.karte()
    s.steht()
    s.warte(700)
    for an, aus in (({"art": "foto", "an": True, "nr": 5}, {"art": "foto", "an": False, "nr": 6}), ({"art": "umkreisen", "an": True}, {"art": "umkreisen", "an": False})):
        s.send(**an)
        assert s.knoepfe() == []
        s.send(**aus)
        s.warte(400)
        assert "ja" in s.knoepfe()
    s.send(art="umzug", nr=7)
    assert s.knoepfe() == []


# -- Kreuz und Eingabe -----------------------------------------------------------------------------------------------------------------------
def test_ein_kreuz_mit_schildchen_an_tafel_zettel_und_sprechblase(auf):
    s = auf(ruhig=True)
    s.send(art="zeichne", dauer_ms=60000, formen=[{"form": "tafel", "nr": "f1", "text": "Das Newton-Verfahren", "x": 60, "y": 120, "x2": 560, "y2": 460}])
    s.send(art="zettel", an=True, zettel=[{"name": "heute", "titel": "Heute", "art": "haken", "eintraege": [{"text": "Milch und Brot", "ok": True}, {"text": "Zug nach Bern buchen"}]}])
    s.send(art="sage", text="Erledigt.")
    s.warte(400)
    kreuz = lambda: s.js("(() => { const k = document.getElementById('kreuz'), w = document.querySelector('.wort.da:not(.satz)'); return [k.classList.contains('da'), JSON.parse(k.dataset.tue), w && w.textContent]; })()")  # noqa: E731
    assert not kreuz()[0]
    for wahl, tue, wort in ((".brett", {"was": "tafel", "nrn": ["f1"]}, "Tafel weg"), (".zettelkarte", {"was": "zettel", "name": "heute"}, "Merkzettel weg"), ("#blase", {"was": "blase"}, "Weg")):
        l, o, r, u = s.kasten(wahl)
        s.geh((l + r) / 2, (o + u) / 2, 4)
        s.warte(250)
        assert kreuz() == [True, tue, None], wahl  # das Schildchen kommt erst am Kreuz
        l, o, r, u = s.kasten("#kreuz")
        s.geh((l + r) / 2, (o + u) / 2, 4)
        s.warte(300)
        assert kreuz()[2] == wort and all("kreuzwort" in x for x in s.stoert()), (wahl, s.stoert())  # das Schildchen liegt am Rand dessen, was weggeht
        assert s.click() and s.tat[-1] == tue
        s.geh(640, 740, 3)


def test_das_kreuz_geht_mit_der_blase(auf):
    s = auf()
    s.send(art="sage", text="Erledigt.")
    s.steht()
    l, o, r, u = s.kasten("#blase")
    s.geh((l + r) / 2, (o + u) / 2)
    s.bis("document.getElementById('kreuz').classList.contains('da')")
    s.send(art="sage", text="")
    s.stell(s.place[0] + 1, s.place[1])
    s.warte(300)
    assert not s.js("document.getElementById('kreuz').classList.contains('da')") and "blase" not in s.knoepfe()


@pytest.mark.parametrize("platz, seite", [((.9, .5), "links"), ((.1, .5), "rechts")])
def test_die_runde_eingabe_steht_neben_ihm_und_geht_mit(auf, platz, seite):
    s = auf(platz=platz)
    s.hin()
    assert s.click(*s.ort_von("tippen")[:2])
    s.warte(400)
    s.steht()

    def lage():
        (l, o, r, u), (x, y) = s.kasten("#platte"), s.figure()
        return round(x - r if seite == "links" else l - x), round((o + u) / 2 - y)
    neben, hoch = lage()
    assert 60 <= neben <= 80 and abs(hoch) <= 8 and s.eingabe == [round(v) for v in s.kasten("#platte .schreibfeld")] and not s.stoert()
    x, y = s.figure()
    s.geh(x, y + 6)
    s.warte(300)
    s.druecke()
    s.geh(640, 300, 12)
    s.lass()
    s.steht()
    s.warte(400)
    assert abs(s.figure()[0] - 640) < 3 and abs(lage()[0]) in range(60, 81) or seite == "links"  # in der Mitte darf sie auf die andere Seite
    assert s.eingabe == [round(v) for v in s.kasten("#platte .schreibfeld")] and not s.stoert()  # das echte Feld liegt wieder genau darauf
    s.geh(*s.ort_von("tippen_ab")[:2])
    assert s.click() and s.tat[-1]["was"] == "tippen_ab"


def test_auch_die_eingabe_hat_ein_kreuz(auf):
    s = auf(ruhig=True)
    s.send(art="eingabe", an=True)
    l, o, r, u = s.kasten("#platte")
    s.geh(l + 40, (o + u) / 2, 4)
    s.warte(300)
    l, o, r, u = s.kasten("#kreuz")
    s.geh((l + r) / 2, (o + u) / 2, 3)
    s.warte(300)
    assert s.click() and s.tat[-1] == {"was": "tippen_zu"}


# -- Grösse der Figur und der Schrift ----------------------------------------------------------------------------------------------------------
MITTE = "(() => { const e = document.querySelector('#figur dirigent-morph') || document.querySelector('#figur dirigent-blob'), r = e.getBoundingClientRect(), m = document.getElementById('bedienung').getBoundingClientRect(); return [r.width, (r.left + r.right) / 2 - m.left, (r.top + r.bottom) / 2 - m.top]; })()"


@pytest.mark.parametrize("g", [.8, 1.25, 1.5])
@pytest.mark.parametrize("ohne_grafik", [False, True])
def test_er_waechst_um_seine_mitte_und_bleibt_beim_zeichnen_klein(auf, g, ohne_grafik):
    s = auf(ruhig=True, ohne_grafik=ohne_grafik)
    assert s.js(MITTE) == [120, 0, 0]
    s.d.config.values["buehne"] = {"figur": g, "schrift": 1.3}
    s.bedienung.check()  # wie nach einem Klick in den Einstellungen: ohne Neustart
    assert s.js(MITTE) == [pytest.approx(v, abs=.6) for v in (120 * g, 0, 0)]
    s.send(art="unterricht", an=True)
    klein = .6 if ohne_grafik else .62
    assert s.js(MITTE) == [pytest.approx(v, abs=.6) for v in (120 * klein, 0, 0)]  # dort zeigt seine Spitze auf den Punkt genau
    s.send(art="unterricht", an=False)
    assert s.js(MITTE)[0] == pytest.approx(120 * g, abs=.6)
    s.karte()
    assert s.js("getComputedStyle(document.querySelector('#karte .a')).fontSize") == "22.1px"


@pytest.mark.parametrize("g", [.8, 1, 1.5])
def test_die_spitze_liegt_beim_zeichnen_auf_der_tinte_auch_wenn_er_gross_ist(auf, g):
    """fuehrt() rechnet mit einer festen Grösse und einer festen Spitze. Stimmte eines nicht, schriebe er neben den Strich: Seine Spitze war schon gesetzt, bevor er klein wurde."""
    s = auf(ohne_grafik=False)
    s.send(art="bedienung", figur=g, schrift=1)
    s.steht()
    s.js("window.stand = []; window.sieh = setInterval(() => { const m = document.querySelector('#figur dirigent-morph'); if (m.isPointing && document.getElementById('spitze').classList.contains('an')) stand.push([m.pixelSize, m.springs.tipX.target, m.springs.tipY.target]); }, 5)")
    s.send(art="zeichne", dauer_ms=20000, formen=[{"form": "pfeil", "nr": f"l{i}", "x": 200, "y": 200 + 90 * i, "x2": 900, "y2": 300 + 90 * i} for i in range(4)])
    s.bis("stand.length > 20", 15000)
    assert {tuple(round(v, 1) for v in x) for x in s.js("stand.slice(2)")} == {(120, -53.3, 46.9)}


@pytest.mark.parametrize("breite, hoehe, dpr, figur, schrift", [(1920, 1080, 1, 1, 1), (1536, 864, 1.25, .8, 1.15), (1280, 720, 1.5, 1.5, 1.3), (1366, 768, 1, 1.25, 1.3)])
def test_nichts_ueberlappt(auf, breite, hoehe, dpr, figur, schrift):
    """Tropfen am Rand und in der Ecke, ihr Wort, ein Satz daneben, die Eingabe, die Karte: bei jeder Skalierung, klein und gross."""
    s = auf(ruhig=True, breite=breite, hoehe=hoehe, dpr=dpr, werte={"buehne": {"figur": figur, "schrift": schrift}})
    schlecht = []

    def sieh(was):
        s.steht()
        if x := s.stoert():
            schlecht.append((was, x))
    for wo in ((0, 0), (1, 1), (.95, .5)):
        s.geh(breite * (.98 if wo[0] < .5 else .02), hoehe * .3, 1)
        s.bis("!document.getElementById('figur').classList.contains('bedient')")
        s.send(art="zustand", zustand="idle")
        s.send(art="platz", wo=list(wo))
        s.warte(60)
        x, y = s.steht()
        s.geh(x + 3, y + 6, 2)
        s.bis("document.getElementById('figur').classList.contains('bedient')")
        for was in ("einstellungen", "tippen", "mikro"):
            s.geh(*s.ort_von(was)[:2], 1)
            sieh((wo, was))
        s.send(art="sage", text="Ich höre nicht mehr mit, nur noch, wenn Sie die rechte Umschalttaste halten.")
        sieh((wo, "Satz"))
        s.send(art="eingabe", an=True)
        sieh((wo, "Eingabe"))
        s.karte()
        sieh((wo, "Eingabe und Karte"))
        s.send(art="eingabe", an=False)
        x, y = s.steht()
        s.geh(x + 3, y + 6, 2)
        s.bis("document.getElementById('figur').classList.contains('bedient')")
        sieh((wo, "Tropfen neben der Karte"))
        s.geh(*s.ort_von("mikro")[:2], 1)
        sieh((wo, "Wort neben der Karte"))
        s.send(art="karte_weg")
    assert not schlecht, schlecht


def test_steht_alles_still_rechnet_nichts(auf):
    s = auf(ohne_grafik=False)
    s.d.ear.listening.clear()
    s.bedienung.check()  # mit der Marke
    s.hin()
    s.geh(200, 100)
    s.warte(6000)
    n = s.js("new Promise(r => { let n = 0; const a = requestAnimationFrame; window.requestAnimationFrame = f => { n++; return a.call(window, f); }; setTimeout(() => r(n), 700); })")
    assert n == 0


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))


def test_eine_blosse_frage_zeigt_ja_und_nein_und_der_klick_gilt_ihr(auf):
    """"Soll ich ...?" statt "nur mit gehaltener Sprechtaste" (everyday.Everyday._show_buttons): kein Escape und keine Taste auf den Knöpfen, denn dort gelten sie nicht. Ein Klick von Morph selbst zählt nie."""
    s, geklickt = auf(), []
    nr = s.karte(aktion=T("soll.persistent.an"), ziel="", inhalt="", hinweis=T("angebot.klick_genuegt"), tasten=[], tut=geklickt.append)
    s.steht()
    s.warte(b.ClickCatcher.RESTS_S * 1000 + 400 if hasattr(b.ClickCatcher, "RESTS_S") else 900)
    assert s.js("[...document.querySelectorAll('#karte .knopf')].map(e => e.innerText.trim())") == [T("bedien.ja"), T("bedien.nein")]
    assert s.js("document.getElementById('karte').innerText").split("\n")[0] == T("soll.persistent.an") and T("angebot.klick_genuegt") in s.js("document.getElementById('karte').innerText")
    x, y, _ = s.ort_von("ja")
    s.click(x, y, echt=False)
    assert s.tat == []
    s.warte(600)
    s.click(x + 3, y)
    assert s.tat == [{"was": "ja", "karte": nr}] and not s.stoert()
