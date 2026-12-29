"""Beim Ziehen blitzt nichts: Jede Ebene des App-Fensters hat denselben Grund (window_colour.py), die Bühne baut nichts an sich um, solange ein fremdes Fenster gezogen wird, und was umschlug,
steht als Kennwort im Protokoll. Windows und Qt sind hier nachgebaut: Ob es am PC wirklich nicht mehr blitzt, sagt kein Test. Mit der echten Seite: test_fensterfarbe_seite.py."""
import json
import random
import re
import sys
from types import SimpleNamespace as N

import pytest

import qt_attrappe
from morph.app import app_window as f, window_colour as ff
from morph.overlay import stage
from morph.common import configuration
from morph.desktop import windows
from morph.desktop.underneath import Underneath
from morph.app.app_feed import AppFeed
from morph.desktop.video_mode import IS_MOVING
from test_appfenster import v, zeile  # noqa: F401
from test_ausschnitt import buehnenfenster

WEB = configuration.ROOT / "morph" / "web"


def css(name): return (WEB / name).read_text(encoding="utf-8")


# -- Eine Farbe --------------------------------------------------------------------------------------------------------------------------------------------------
def test_der_grund_ist_der_der_seite():
    t = css("buehne.css")
    dunkel, hell = t[t.index(":root{"):].split("}")[0], t[t.index(':root[data-tafel="hell"]{'):].split("}")[0]
    lang = lambda x: "#" + "".join(z * 2 for z in x[1:]) if len(x) == 4 else x  # noqa: E731
    assert {n: lang(re.search(r"--grund:(#\w+)", k)[1]) for n, k in (("dunkel", dunkel), ("hell", hell))} == ff.BACKGROUND
    app = css("app/app.css")
    assert "html,body{height:100%;margin:0;background:var(--grund)}" in app and "color-scheme:dark" in app and ':root[data-tafel="hell"]{color-scheme:light' in app
    html = css("app/app.html")
    assert html.index("anfang.js") < html.index("stylesheet")  # der Ton steht fest, bevor die Farben kommen


def test_farbwert_und_ton():
    assert (ff.colour_ref("#112233"), ff.colour_ref("#1f1f1f"), ff.colour_ref("#ffffff")) == (0x332211, 0x1F1F1F, 0xFFFFFF)
    assert [ff.tone_of(x) for x in ("hell", "dunkel", "klassisch", None, "bunt")] == ["hell", "dunkel", "dunkel", "dunkel", "dunkel"]


class Windows:
    """user32, dwmapi und gdi32 in einem: schreibt auf, was gerufen wurde. Ein Aufruf mit "byref" zeigt seine Zahl."""
    def __init__(self, kann_nicht=()): self.rufe, self.kann_nicht, self.arrangiert, self.pinsel = [], kann_nicht, 0, 0

    def _f(self, name):
        def ruf(*a):
            self.rufe.append((name, *(getattr(getattr(x, "_obj", x), "value", x) for x in a)))
            if name == "CreateSolidBrush":
                self.pinsel += 1
                return 900 + self.pinsel
            return self.arrangiert if name == "IsWindowArranged" else 1
        return ruf

    def __getattr__(self, name):
        if name in self.__dict__.get("kann_nicht", ()):
            raise AttributeError(name)
        self.__dict__[name] = g = self._f(name)
        return g


def test_was_windows_gehoert_bekommt_dieselbe_farbe():
    w = Windows()
    r = ff.WindowFrame(w, w, w)
    r.paint(7, "hell")
    r.paint(7, "dunkel")
    r.paint(7, "hell")
    assert [x[2:4] for x in w.rufe if x[0] == "DwmSetWindowAttribute"] == [(20, 0), (35, 0xFFFFFF), (20, 1), (35, 0x1F1F1F), (20, 0), (35, 0xFFFFFF)]
    assert [x for x in w.rufe if x[0] == "CreateSolidBrush"] == [("CreateSolidBrush", 0xFFFFFF), ("CreateSolidBrush", 0x1F1F1F)]  # zwei im Ganzen, wie oft er auch umstellt
    assert [x[1:] for x in w.rufe if x[0] == "SetClassLongPtrW"] == [(7, -10, 901), (7, -10, 902), (7, -10, 901)]
    assert r.fill(7, 55, "dunkel") and w.rufe[-1][0] == "FillRect" and w.rufe[-1][1] == 55 and w.rufe[-1][3] == 902
    assert not r.fill(7, 0, "dunkel")  # ohne Leinwand löscht es Qt wie bisher


def test_ein_windows_das_es_nicht_kennt_stoert_nicht():
    w = Windows(kann_nicht=("IsWindowArranged",))
    r = ff.WindowFrame(w, w, w)
    r.paint(7, "hell")
    assert r.is_docked(7) is False


# -- Das Fenster ------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def fenster(v, monkeypatch):  # noqa: F811
    """baue() -> (Fenster, sein Windows): mit der Attrappe von Qt und einem Rahmen, der alles aufschreibt."""
    def baue(aussehen=None):
        s = qt_attrappe.lade(monkeypatch)
        if aussehen:
            v.values["buehne.aussehen"] = aussehen
        w = Windows()
        monkeypatch.setattr(f, "frame_of_this_pc", lambda: ff.WindowFrame(w, w, w))
        v.is_ready = False
        fe = f.build_window(v, lambda: "x", on_failure=lambda g: pytest.fail(g))
        v.js, v.is_ready = v.s.append, True
        fe.w, fe.schleife = w, s
        return fe
    return baue


def grund(fe) -> set:
    """Die Farbe jeder Ebene, die dieses Fenster gerade hat."""
    rahmen = [x for x in fe.w.rufe if x[0] == "DwmSetWindowAttribute" and x[2] == 35]
    pinsel = [x[3] for x in fe.w.rufe if x[0] == "SetClassLongPtrW"]
    alle = {fe.palette().farben[10].lower(), fe.page.reason.lower(), ff.BACKGROUND[fe.tone]}
    if rahmen:
        farben = [x[1] for x in fe.w.rufe if x[0] == "CreateSolidBrush"]
        alle |= {f"#{x & 255:02x}{x >> 8 & 255:02x}{x >> 16:02x}" for x in (rahmen[-1][3], farben[pinsel[-1] - 901])}
    return alle


@pytest.mark.parametrize("aussehen, soll", [("dunkel", "#1f1f1f"), ("hell", "#ffffff"), ("klassisch", "#1f1f1f")])
def test_jede_ebene_hat_denselben_grund_schon_beim_ersten_zeigen(fenster, v, aussehen, soll):  # noqa: F811
    fe = fenster(aussehen)
    assert grund(fe) == {soll} and f"ton={aussehen}" in v.address()
    fe.present()
    assert grund(fe) == {soll} and fe.w.rufe  # der Rahmen dazu


def test_wechselt_der_ton_wechseln_alle_ebenen_mit(fenster, v):  # noqa: F811
    fe = fenster("dunkel")
    fe.present()
    v.from_page(zeile(art="setze", id="buehne.aussehen", wert="hell"))
    assert grund(fe) == {"#ffffff"}  # die Seite ist schon umgestellt, eine Antwort braucht es dafür nicht
    v.from_core("gesetzt", {"id": "buehne.aussehen", "fehler": "Das geht gerade nicht."})
    assert grund(fe) == {"#1f1f1f"}  # abgelehnt: zurück
    v.from_core("stand", {"werte": {"buehne.aussehen": "hell"}})  # mit der Stimme umgestellt
    assert grund(fe) == {"#ffffff"}
    v.from_core("stand", {"werte": {"buehne.aussehen": "klassisch"}})
    assert grund(fe) == {"#1f1f1f"}


def test_nach_dem_schlaf_stimmt_der_grund_noch_bevor_die_seite_laedt(fenster, v):  # noqa: F811
    fe = fenster("dunkel")
    fe.present()
    fe.hide()
    fe._unload()
    v.from_core("stand", {"werte": {"buehne.aussehen": "hell"}})
    fe.present()
    assert grund(fe) == {"#ffffff"} and not v.is_ready


def test_der_rahmen_kommt_wieder_wenn_windows_ihn_umstellt(fenster):
    fe = fenster("hell")
    fe.present()
    fe._on_window_message(ff.WM_SIZE, 0, 0, 7)
    fe.schleife.laufe(s=.05)
    fe.w.rufe.clear()
    assert fe._on_window_message(ff.WM_SETTING, 0, 0, 7) is False
    fe.schleife.laufe(s=.05)
    assert (20, 0) in [x[2:4] for x in fe.w.rufe] and (35, 0xFFFFFF) in [x[2:4] for x in fe.w.rufe]
    assert fe._on_window_message(ff.WM_ERASE, 55, 0, 7) is True and fe.w.rufe[-1][0] == "FillRect"


def test_legt_qt_das_fenster_neu_an_bekommt_es_seinen_rahmen_wieder_und_es_steht_im_protokoll(fenster, v):  # noqa: F811
    fe = fenster("hell")
    fe.present()
    fe._on_window_message(ff.WM_SIZE, 0, 0, 7)
    fe.schleife.laufe(s=.05)
    assert not [k for k in v.k.kam if k[0] == "umschlag"]  # das erste ist kein neues
    fe.w.rufe.clear()
    fe._on_window_message(ff.WM_SIZE, 0, 0, 8)
    fe.schleife.laufe(s=.05)
    assert (35, 0xFFFFFF) in [x[2:4] for x in fe.w.rufe] and [k[1] for k in v.k.kam if k[0] == "umschlag"] == [{"was": "neu"}]


def test_die_adresse_sagt_der_seite_womit_sie_beginnt(v):  # noqa: F811
    v.values |= {"buehne.aussehen": "hell", "buehne.schrift": 1.3, "sprache": "en", "anrede": "du", "name": "A & B"}
    assert set(v.address().split("&")) == {"ton=hell", "schrift=1.3", "sprache=en", "anrede=du", "name=A+%26+B", "seite=start"}
    v.is_ready = False
    v.show("einstellungen", "stimme")
    assert v.address().endswith("&seite=einstellungen%2Fstimme")
    v.s.clear()
    for n in (zeile(art="seite", seite="einstellungen", rubrik="stimme"), zeile(art="bereit")):
        v.from_page(n)
    assert not [n for n in v.s if n["art"] == "ansicht"]  # sie ist schon dort: kein zweites Mal
    v.is_ready = False
    v.show("protokoll")
    v.from_page(zeile(art="bereit"))
    assert [n["seite"] for n in v.s if n["art"] == "ansicht"] == ["protokoll"]
    v.is_setting_up = True
    assert v.address().endswith("&seite=einrichten")


# -- Die Grösse -------------------------------------------------------------------------------------------------------------------------------------------------
def test_die_seite_weiss_vorher_wie_gross_das_fenster_wird(fenster, v):  # noqa: F811
    fe = fenster()
    fe.show()
    v.s.clear()
    fe.fit_to_page("einstellungen")
    soll = [n for n in v.s if n["art"] == "masse"][-1]["soll"]
    assert soll["start"] == [520, 580] and soll["einstellungen"] == soll["protokoll"] == [940, 700] and set(soll) == set(f.PAGES)
    fe.resize(1000, 720)
    fe.fit_to_page("start")
    fe.resize(521, 580)  # so rundet Qt nach einem Wechsel der Skalierung: Das hat nicht er gezogen
    fe.fit_to_page("einstellungen")
    assert v.s[-1]["soll"]["start"] == [520, 580]
    fe.fit_to_page("protokoll")  # dieselbe Grösse wie die Einstellungen: Zieht er die eine grösser, springt das Fenster bei der anderen nicht zurück
    assert (fe.width(), fe.height()) == (1000, 720)
    fe.setWindowState(2)
    fe.schleife.laufe(s=.05)
    assert v.s[-1] == {"art": "masse", "soll": None}


def test_es_wechselt_ort_und_groesse_in_einem_zug(fenster, monkeypatch):
    fe, zuege = fenster(), []
    fe.place = (1500, 700)
    fe.show()
    alt = type(fe).setGeometry
    monkeypatch.setattr(type(fe).__mro__[1], "setGeometry", lambda self, *a: zuege.append(a) or alt(self, *a))
    monkeypatch.setattr(type(fe).__mro__[1], "move", lambda self, *a: pytest.fail("ein zweiter Zug"))
    fe.fit_to_page("einstellungen")
    assert zuege == [(1920 - 940 - 8 + 8, 1040 - 700 - 40 + 31, 940, 700)] and fe.place == (972, 300)


def test_nach_dem_schlaf_hat_es_die_groesse_seiner_seite_bevor_man_es_sieht(fenster, v, monkeypatch):  # noqa: F811
    fe, gezeigt = fenster(), []
    monkeypatch.setattr(type(fe).__mro__[1], "show", lambda self: gezeigt.append((self.width(), self.height(), *self.place)) or setattr(self, "open", True))

    def schlafe():
        fe.clock.stop()  # sie hat längst geladen
        fe.hide()
        v.is_ready = True
        fe._unload()
    fe.present()
    fe.fit_to_page("einstellungen")
    schlafe()
    fe.present()  # sie beginnt auf der Startseite
    v.is_ready = True
    fe.move(1380, 300)
    schlafe()
    v.show("protokoll")  # und jetzt im Protokoll: grösser, aber nicht über den Rand hinaus
    fe.present()
    assert gezeigt == [(520, 580, 100, 100), (520, 580, 100, 100), (940, 700, 1920 - 940 - 8, 300)]
    v.is_ready = True
    fe.w.arrangiert = 1  # am Rand angedockt geschlossen: So kommt es wieder
    fe.resize(960, 1000)
    schlafe()
    v._target = None
    fe.present()
    assert gezeigt[-1][:2] == (960, 1000)


def test_auch_nach_einem_absturz_der_seite_stimmt_die_groesse_gleich(fenster, v):  # noqa: F811
    fe = fenster()
    fe.present()
    fe.fit_to_page("einstellungen")
    v.is_ready = True
    fe.page.renderProcessTerminated.emit(1, -9)
    fe.schleife.laufe(s=.5)
    assert fe.web_view.geladen == 2 and (fe.width(), fe.height()) == (520, 580)


@pytest.mark.parametrize("wie", ["gross", "angedockt"])
def test_wechselt_die_seite_im_grossen_fenster_bekommt_es_ihre_groesse_danach(fenster, wie):
    fe = fenster()
    fe.show()
    if wie == "gross":
        fe.setWindowState(2)
    else:
        fe.w.arrangiert = 1
    fe.schleife.laufe(s=.05)
    fe.fit_to_page("einstellungen")
    assert (fe.width(), fe.height()) == (520, 580)
    if wie == "gross":  # er zieht es an der Titelleiste herunter: Solange er es hält, bleibt die Grösse
        fe._on_window_message(ff.WM_DRAG_BEGINS, 0, 0, 7)
        fe.setWindowState(0)
        fe.schleife.laufe(s=.05)
        assert (fe.width(), fe.height()) == (520, 580)
    fe.w.arrangiert = 0
    fe._on_window_message(ff.WM_DRAG_BEGINS, 0, 0, 7)
    fe._on_window_message(ff.WM_DRAG_ENDS, 0, 0, 7)
    fe.schleife.laufe(s=.05)
    assert (fe.width(), fe.height()) == (940, 700)
    fe.fit_to_page("start")
    fe.fit_to_page("einstellungen")
    assert (fe.width(), fe.height()) == (940, 700)  # und die kleine von vorhin gilt nie als von ihm gewählt


# -- Was umschlug, steht im Protokoll ------------------------------------------------------------------------------------------------------------------------------
def test_ein_zug_wird_eine_zeile():
    uhr, kam, wo = [10.0], [], [(0, 0)]
    u = ff.DragChanges(lambda was, z: kam.append((was, z)), lambda: wo[0], lambda: uhr[0])
    u.opened_with(100)
    u.take(ff.WM_SIZE, 0, 5)  # sonst zählt niemand
    u.take(ff.WM_DRAG_BEGINS, 0, 0)
    assert u.is_dragged
    for n, w, l in ((ff.WM_SCALE, 144 | 144 << 16, 0), (ff.WM_SIZE, 0, 1), (ff.WM_SIZE, 0, 1), (ff.WM_SIZE, 0, 2), (0x0200, 0, 0), (ff.WM_SCALE, 96, 0)):
        u.take(n, w, l)
    wo[0], uhr[0] = (-1920, 0), 11.25
    u.take(ff.WM_DRAG_ENDS, 0, 0)
    assert kam == [("gezogen", {"ms": 1250, "groesse": 2, "skala": 2, "schirm": True, "wechsel": [[100, 150], [150, 100]]})] and not u.is_dragged
    kam.clear()
    u.take(ff.WM_SCALE, 120, 0)
    u.take(ff.WM_SCALE, 120, 0)
    u.take(ff.WM_DRAG_ENDS, 0, 0)
    assert kam == [("skala", {"von": 100, "nach": 125})]
    u.take(ff.WM_DRAG_BEGINS, 0, 0)
    u.take(ff.WM_DRAG_ENDS, 0, 0)
    assert kam[-1] == ("gezogen", {"ms": 0, "groesse": 0, "skala": 0, "schirm": False})


def test_vom_fenster_bis_ins_protokoll(fenster, v):  # noqa: F811
    fe = fenster()
    fe.present()
    v.k.kam.clear()
    fe._on_window_message(ff.WM_DRAG_BEGINS, 0, 0, 7)
    fe._on_window_message(ff.WM_SCALE, 144, 0, 7)
    fe._on_window_message(ff.WM_DRAG_ENDS, 0, 0, 7)
    (art, daten), = [k for k in v.k.kam if k[0] == "umschlag"]
    steht = []
    app = AppFeed.__new__(AppFeed)
    app.d = N(log=N(write=lambda name, **d: steht.append((name, d))))
    app.take(art, daten)
    assert steht[0][0] == "app_fenster" and steht[0][1]["wechsel"] == [[100, 150]] and steht[0][1]["was"] == "gezogen"
    app.take("umschlag", {"was": "Mein Brief an die Bank"})
    app.take("umschlag", {"was": "skala", "von": "geheim", "nach": 150, "wechsel": ["x"], "titel": "geheim"})
    assert steht[1:] == [("app_fenster", {"was": "skala", "nach": 150})]


# -- Die Bühne baut nichts um, solange ein fremdes Fenster gezogen wird ------------------------------------------------------------------------------------------------
def test_ob_gerade_ein_fenster_gezogen_wird(monkeypatch):
    marken = [0]

    def info(faden, zeiger):
        zeiger._obj.flags = marken[0]
        return 1
    monkeypatch.setattr(windows, "user32", N(GetGUIThreadInfo=info), raising=False)
    aus = []
    for marken[0] in (0, 0x02, 0x04, 0x03):
        aus.append(windows.is_dragging_window())
    assert aus == [False, True, False, True]
    monkeypatch.setattr(windows, "user32", N(), raising=False)
    assert windows.is_dragging_window() is False


def umzug(hand):
    uhren, ablauf = [], []
    u = stage.Move(lambda b: ablauf.append(f"fenster {b['links']}"), lambda b: True, lambda b: ablauf.append(b["art"]), lambda s, tue: uhren.append((s, tue)), hand)
    return u, uhren, ablauf


def hier(links): return {"art": "schirm", "links": links, "oben": 0, "breite": 1920, "hoehe": 1080}


def test_der_umzug_wartet_bis_er_das_fenster_loslaesst():
    zieht = [True]
    u, uhren, ablauf = umzug(lambda: zieht[0])
    u.screen(hier(0))
    assert ablauf == ["fenster 0", "schirm"]  # beim Start ist noch nichts zu sehen
    u.screen(hier(1920))
    for _ in range(5):
        uhren.pop(0)[1]()
    assert ablauf == ["fenster 0", "schirm"] and u.waiting and not u.is_moving and len(uhren) == 1  # sie steht noch da wie immer
    zieht[0] = False
    uhren.pop(0)[1]()
    assert ablauf[-1] == "umzug" and .4 <= u.waited_s <= .5 and u.is_moving and not u.waiting
    u.answer(1)
    u.answer(2)
    assert ablauf[-3:] == ["fenster 1920", "passt", "schirm"] and not u.is_moving


def test_er_wartet_nicht_ewig_und_ohne_fremdes_fenster_gar_nicht():
    u, uhren, ablauf = umzug(lambda: True)
    u.screen(hier(0))
    u.screen(hier(1920))
    n = 0
    while "umzug" not in ablauf:
        uhren.pop(0)[1]()
        n += 1
    assert n * u.LOOK_S <= u.HAND_S + u.LOOK_S
    u, uhren, ablauf = umzug(lambda: False)  # er zieht die Figur selbst über die Kante, oder niemand zieht etwas
    u.screen(hier(0))
    u.screen(hier(1920))
    assert ablauf[-1] == "umzug"


def test_beim_warten_gilt_gleich_was_keinen_ort_hat_und_der_rest_der_reihe_nach():
    """Der Zustand der Figur, wo sie malt, und eine Marke am gezogenen Fenster: Darauf wartet nichts, die Bühne steht ja noch da. Eine Zeichnung gehört auf den neuen Bildschirm."""
    u, uhren, ablauf = umzug(lambda: True)
    u.screen(hier(0))
    u.screen(hier(1920))
    ablauf.clear()

    def sende(*arten):
        for a in arten:
            u.then(lambda a=a: ablauf.append(a), a)
    sende("zustand", "decke", "marke_lage", "sage", "zeichne", "prompt", "marke_lage", "sage", "marken", "marke_lage", "pegel")
    assert ablauf == ["zustand", "decke", "marke_lage", "sage", "prompt", "marke_lage", "pegel"] and u.waiting  # der zweite Satz nie vor der Zeichnung, die letzte Lage nie vor ihrer Marke
    ablauf.clear()
    u.then(lambda: ablauf.append("karte"), "karte", is_urgent=True)  # darauf wartet jemand: Sie zieht jetzt um
    assert ablauf == ["umzug"] and u.is_moving
    sende("zustand")  # und ab hier wartet alles
    u.answer(1)
    u.answer(2)
    assert ablauf == ["umzug", "fenster 1920", "passt", "schirm", "zeichne", "sage", "marken", "marke_lage", "karte", "zustand"] and not u.is_moving and not u._queue
    for _, tue in list(uhren):  # die alten Uhren richten nichts mehr an
        tue()
    assert len(ablauf) == 10


def test_kommt_das_fenster_in_seiner_hand_zurueck_bleibt_die_buehne_liegen():
    u, uhren, ablauf = umzug(lambda: True)
    u.screen(hier(0))
    for links in (1920, 0, 1920, 0):
        u.screen(hier(links))
    assert "umzug" not in ablauf and not u.waiting and not u.is_moving and u.here[0] == 0
    u.screen(hier(1920))
    u.screen(hier(3840))
    while u.waiting:
        uhren.pop(0)[1]()
    u.answer(1)
    assert [x for x in ablauf if x.startswith("fenster")][-1] == "fenster 3840" and "fenster 1920" not in ablauf


@pytest.mark.parametrize("same", range(6))
def test_was_auch_kommt_nichts_geht_verloren_und_nichts_ueberholt_seinesgleichen(same):
    r = random.Random(same)
    gehalten, kam = [False], []
    uhren = []
    u = stage.Move(lambda b: None, lambda b: True, lambda b: kam.append(b), lambda s, tue: uhren.append(tue), lambda: gehalten[0])
    arten = ("zeichne", "zustand", "marken", "marke_lage", "sage", "decke", "karte")
    gesendet, zuletzt = [], None
    for i in range(400):
        was = r.random()
        if was < .1:
            gehalten[0] = r.random() < .6
        elif was < .2:
            zuletzt = hier(r.choice((0, 1920, 3840)))
            u.screen(zuletzt)
        elif was < .7:
            b = {"art": r.choice(arten), "i": i}
            gesendet.append(b)
            u.then(lambda b=b: kam.append(b), b["art"], is_urgent=b["art"] == "karte")
        elif was < .8 and u._afterwards:
            u.answer(u._afterwards[0])
        elif uhren:
            uhren.pop(0)()
    gehalten[0] = False
    while uhren:
        uhren.pop(0)()
    da = [b for b in kam if "i" in b]
    assert sorted(b["i"] for b in da) == [b["i"] for b in gesendet] and u.here[0] == zuletzt["links"] and not u.is_moving and not u.waiting and not u._queue
    for paar in (*((a,) for a in arten), ("marken", "marke_lage"), ("zeichne", "sage", "karte", "marken")):
        reihe = [b["i"] for b in da if b["art"] in paar]
        assert reihe == sorted(reihe), paar


@pytest.mark.parametrize("haelt_s", [0, 1.0, 1.5, 2.5, 60])
def test_ein_bild_fuer_claude_gelingt_auch_solange_er_ein_fenster_haelt(haelt_s):
    """Im Videomodus fragt er zuerst, wo die Bühne malt (underneath.py). Bis sie wirklich umzieht, weiss sie es, und den Umzug selbst wartet er ab."""
    jetzt, uhren = [0.0], []

    def vor(s):
        ende = jetzt[0] + s
        while faellig := sorted((u for u in uhren if u[0] <= ende), key=lambda u: u[0])[:1]:
            uhren.remove(faellig[0])
            jetzt[0] = max(jetzt[0], faellig[0][0])
            faellig[0][1]()
        jetzt[0] = ende
    spaeter = lambda s, tue: uhren.append((jetzt[0] + s, tue))  # noqa: E731
    u = stage.Move(lambda b: None, lambda b: True, lambda b: spaeter(.17, lambda: u.answer(b["nr"])) if "nr" in b else None, spaeter, lambda: jetzt[0] < haelt_s)
    u.screen(hier(0))
    u.screen(hier(1920))

    def frage(b, frist):
        da = []
        if not u.is_moving:  # wie annehmen in stage.main
            u.then(lambda: da.append({"ok": True, "decke": []}), b["art"], is_urgent=True)
        return da[0] if da else {"ok": False, "grund": IS_MOVING}
    d = Underneath(N(ask=frage), None)
    d.clock, d.sleep = lambda: jetzt[0], vor
    for _ in range(100):  # drei Sekunden lang ein Blick nach dem anderen, also auch genau beim Umziehen
        assert d.where(.3) == []
        vor(.03)


def gehalten(monkeypatch, zeilen):
    """Was die echte Bühne tut, während er ein fremdes Fenster an der Maus hält: der Ablauf wie in test_ausschnitt."""
    monkeypatch.setattr(sys.modules["test_ausschnitt"], "N", lambda **k: N(**k, **({"is_dragging_window": lambda: True} if "POINT" in k else {})))
    return buehnenfenster(monkeypatch, [hier(0), hier(1920), *zeilen], lambda b: "ANTWORT:" + json.dumps({"art": "decke", "nr": b["nr"], "ok": True, "decke": [["figur", 1, 2, 3, 4]], "dpr": 1}) if b["art"] == "decke" else "")


def test_die_wartende_buehne_antwortet_und_zeigt_den_zustand(monkeypatch):
    a = gehalten(monkeypatch, [{"art": "decke", "nr": 5}, {"art": "zustand", "zustand": "hoert"}, {"art": "marke_lage", "id": "m1", "x": 1, "y": 2}, {"art": "zeichne", "formen": []}, {"art": "foto", "an": False, "nr": 6}])
    assert [x[1] for x in a if x[0] == "seite"] == ["schirm", "decke", "zustand", "marke_lage", "foto"]  # die Zeichnung wartet, und umgezogen ist sie noch nicht
    assert [(x[1]["nr"], x[1]["ok"]) for x in a if x[0] == "antwort"] == [(5, True), (6, True)]


@pytest.mark.parametrize("befehl", [{"art": "foto", "an": True, "nr": 5}, {"art": "messen", "ms": 0, "nr": 5}, {"art": "fertig", "nr": 5}, {"art": "karte", "aktion": "x"}])
def test_worauf_jemand_mit_einer_frist_wartet_beendet_das_warten(monkeypatch, befehl):
    assert [x[1] for x in gehalten(monkeypatch, [befehl]) if x[0] == "seite"] == ["schirm", "umzug"]


def test_die_buehne_schreibt_ihre_umbauten_als_kennwort_ins_protokoll(monkeypatch):
    """Und eine Karte wartet nicht: Ihre Bedenkzeit läuft schon."""
    antwort = lambda b: "ANTWORT:" + json.dumps({"art": b["art"], "nr": b["nr"], "ok": True}) if b["art"] in ("umzug", "passt") else ""  # noqa: E731
    gesagt = []
    echt = json.dumps
    monkeypatch.setattr(stage.json, "dumps", lambda x, **k: (gesagt.append(x), echt(x, **k))[1])
    orte = [hier(0), {"art": "karte", "aktion": "x"}, hier(1920), {"art": "karte_weg"}]
    monkeypatch.setattr(sys.modules["test_ausschnitt"], "N", lambda **k: N(**k, **({"is_dragging_window": lambda: True} if "POINT" in k else {})))
    a = buehnenfenster(monkeypatch, orte, antwort)
    assert ("seite", "umzug", None) in a  # sofort, obwohl er gerade ein Fenster zieht
    assert [x for x in gesagt if isinstance(x, dict) and x.get("nr") == -4 and x["was"] == "umzug"] == [{"art": "antwort", "nr": -4, "was": "umzug", "gezogen": True, "wartete_ms": 0}]


def test_solange_er_ein_fremdes_fenster_zieht_hoert_der_fang_nicht_mit(monkeypatch):
    """Sonst ginge jede Bewegung der Maus erst durch den Prozess der Bühne. Hält er die Figur oder eine Tafel, hört er weiter mit. Und ihr Fenster fasst sie dabei nicht an."""
    blicke, eigen, fremd, stil = [], [False], [False], []

    class Fang:
        areas, blind = (1,), False
        def __init__(self, *a, **k): pass
        def is_holding(self): return eigen[0]
        def look(self, place, visible): blicke.append(visible)
    monkeypatch.setattr(stage.controls, "ClickCatcher", Fang)
    monkeypatch.setattr(stage.controls, "pointer_is_visible", lambda u: True)
    monkeypatch.setattr(stage.controls, "keep_click_through", lambda u, h: stil.append(h) or "")
    monkeypatch.setattr(sys.modules["test_ausschnitt"], "N", lambda **k: N(**k | ({"is_dragging_window": lambda: fremd[0], "POINT": lambda: N(x=5, y=6)} if "POINT" in k else {})))
    a = buehnenfenster(monkeypatch, [hier(0)], lambda b: "")
    maus = next(c.args[0] for c in sys.modules["PySide6.QtCore"].QTimer.return_value.timeout.connect.call_args_list if c.args[0].__name__ == "mouse")
    a.clear()
    for eigen[0], fremd[0] in ((False, False), (False, True), (True, True)):
        maus()
    assert blicke == [True, False, True] and len(stil) == 3 and not [x for x in a if x[0] == "affinität"]


def test_verliert_sie_ihre_eigenschaft_bei_jedem_blick_steht_es_einmal_da(monkeypatch):
    gesagt, echt = [], json.dumps
    monkeypatch.setattr(stage.json, "dumps", lambda x, **k: (gesagt.append(x), echt(x, **k))[1])
    monkeypatch.setattr(stage.controls, "keep_click_through", lambda u, h: "wieder")
    monkeypatch.setattr(sys.modules["test_ausschnitt"], "N", lambda **k: N(**k | ({"is_dragging_window": lambda: False, "POINT": lambda: N(x=5, y=6)} if "POINT" in k else {})))
    buehnenfenster(monkeypatch, [hier(0)], lambda b: "")
    maus = next(c.args[0] for c in sys.modules["PySide6.QtCore"].QTimer.return_value.timeout.connect.call_args_list if c.args[0].__name__ == "mouse")
    for _ in range(200):
        maus()
    assert [x for x in gesagt if isinstance(x, dict) and x.get("nr") == -4] == [{"art": "antwort", "nr": -4, "was": "stil", "gezogen": False, "wartete_ms": 0}]


def test_einzelnes_steht_gleich_im_protokoll_und_eine_flut_wird_eine_zahl():
    jetzt, zeilen = [0.0], []
    u = stage.Rebuilds(lambda **d: zeilen.append((jetzt[0], d)), lambda: jetzt[0])
    for jetzt[0] in (0, 5, 60):  # er zieht dreimal etwas herum
        u.take("umzug", True, 400)
    assert [(t, d.get("mal")) for t, d in zeilen] == [(0, None), (5, None), (60, None)]
    zeilen.clear()
    n = 0
    for jetzt[0] in (100 + i * .04 for i in range(25 * 3600)):  # eine Stunde lang bei jedem Blick
        u.take("stil", False)
        n += 1
        if n == 1000:
            u.take("stil", True)  # und mittendrin zog er ein Fenster: Das steht zu seiner Zeit da
    assert len(zeilen) <= 14 and [t for t, d in zeilen if d["gezogen"]] == [pytest.approx(139.96)]
    jetzt[0] += 3600
    u.catch_up()  # der Rest kommt von selbst
    assert sum(d.get("mal", 1) for _, d in zeilen if not d["gezogen"]) == n
    zeilen.clear()
    jetzt[0] += 3601
    u.take("stil", False)
    jetzt[0] += 3
    u.take("stil", False)
    assert len(zeilen) == 2  # war lange Ruhe, steht Einzelnes wieder gleich da


def test_gilt_die_aufnahme_schon_bleibt_das_fenster_in_ruhe():
    ist = [0]

    def lies(hwnd, zeiger):
        zeiger._obj.value = ist[0]
        return 1
    u = N(GetWindowDisplayAffinity=lies)
    assert stage.recording_state(u, 7) == 0
    ist[0] = 0x11
    assert stage.recording_state(u, 7) == 0x11
    assert stage.recording_state(N(), 7) is None and stage.recording_state(N(GetWindowDisplayAffinity=lambda *a: 0), 7) is None  # sagt Windows nichts, wird gesetzt wie bisher


def test_das_hauptprogramm_nimmt_nur_die_kennworte(monkeypatch):
    steht = []
    b = stage.Stage(is_on=False, log=N(write=lambda name, **d: steht.append((name, d))))
    b._closing = True
    zeilen = [{"was": "umzug", "gezogen": True, "wartete_ms": 480}, {"was": "Rechnung.pdf"}, {"was": "stil", "titel": "x", "mal": 7}]
    b._read_lines(N(stdout=[json.dumps({"art": "antwort", "nr": -4, **z}) + "\n" for z in zeilen]))
    assert steht == [("buehne_umbau", {"was": "umzug", "gezogen": True, "wartete_ms": 480}), ("buehne_umbau", {"was": "stil", "gezogen": False, "wartete_ms": 0, "mal": 7})]
