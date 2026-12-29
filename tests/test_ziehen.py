"""Mit der Maus auf den anderen Bildschirm gezogen: Was das Hauptprogramm daraus macht. Er wohnt dort, auch nach einem Neustart und während anderswo gearbeitet wird, bis man ihn ruft oder wieder zurückzieht. Dazu
der Stammplatz, und wann er nachsieht, ob unter der ruhenden Figur Text steht. Die Seite selbst: test_ziehen_seite.py."""
import json
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

import attrappen as at
from morph.overlay import controls as b
from morph.overlay import stage
from morph.common import configuration
from morph.desktop import screens
from morph.overlay import board_spot as tw
from morph.desktop.coordinates import ScreenView
from test_schirme import HAUPT, LINKS, MAUS_HAUPT, MAUS_LINKS, TABELLE, auftrag, bau, liegt, orte, zeichne
from test_tafelwahl import GANZ, VOLL, fenster, werk

RECHTS, DRUEBEN = (0, 0), (-1680, 0)


@pytest.fixture
def x(monkeypatch, tmp_path):
    """Die echten Werkzeuge mit der echten Bedienung, zwei Bildschirme."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))

    def neu(**werte):
        w = bau()
        w.hands.open = []
        w.hands.monitore_liste = [{"bereich": (l, o, l + br, o + h), "arbeit": (l, o, l + br, o + h - 48)} for l, o, br, h in (HAUPT, LINKS)]
        d = N(tools=w, stage=w.stage, config=N(values={"buehne": werte}), log=w.log)
        e = N(w=w, d=d, b=b.Controls(d), post=w.stage.post)
        w._home, w.figure.remember_home, w.figure.chosen_by_user, w.figure.in_a_task = e.b.home(), e.b.lives_on, e.b.chosen_by_user, lambda: False
        w.figure.usual_spot, w.figure.usual_screen, w.figure.has_fixed_spot = e.b._remembered, lambda: e.b._home_data().get("auf"), lambda: werte.get("stammplatz") is True
        e.b.show_size()
        auftrag(w, "", MAUS_HAUPT)
        w.task_over()
        return e
    return neu


def zieh(e, ort, wo=(.5, .5)):
    """Über die Kante und losgelassen, wie es von der Bühne kommt."""
    e.w.hands.mouse = e.w.eyes.mouse = ort
    e.b._over_there(b.read_line(json.dumps({"art": "klick", **b.read_over_there(json.dumps({"was": "figur", "bei": list(ort)}))})))
    e.b._placed({"wo": list(wo)})


def test_was_die_seite_meldet():
    assert b.read_over_there('{"was": "tafel", "bei": [-12.4, 300]}') == {"was": "hinueber", "id": "tafel", "bei": [-12, 300]}
    for falsch in ("", "[]", "{}", '{"was": "karte", "bei": [1, 2]}', '{"was": "figur", "bei": [1]}', '{"was": "figur", "bei": ["a", 2]}', '{"was": "figur", "bei": [1e9, 2]}', '{"was": "figur", "bei": 3}'):
        assert b.read_over_there(falsch) is None
    assert "hinueber" in b.WHAT and "bei" not in b.read_line('{"art": "klick", "was": "hinueber", "id": "figur", "bei": [1, true]}')
    k = b.read_placed('{"nr": "f3", "k": [100, 50, 900, 650], "dpr": 1.5, "drueben": true}', -1680, 20)
    assert k["bei"] == [-1680, 20] and "bei" not in b.read_placed('{"nr": "f3", "k": [100, 50, 900, 650], "dpr": 1.5}', -1680, 20)


def test_er_wohnt_dort_auch_wenn_anderswo_gearbeitet_wird_und_nach_einem_neustart(x):
    e = x()
    zieh(e, MAUS_LINKS, (.3, .6))
    assert liegt(e.w) == -1680 and e.w._away == DRUEBEN and not e.w.was_sent_away()
    e.w.figure.in_a_task = lambda: True
    auftrag(e.w, "Klick auf Speichern", MAUS_HAUPT)
    e.w.works_on(e.w._mapping)
    e.w.task_over()
    e.w.away_again()
    assert e.w.view.left == 0 and liegt(e.w) == -1680  # gearbeitet wird, wo die Maus ist
    neu = x()
    assert liegt(neu.w) == -1680 and neu.w._away == DRUEBEN
    assert {"art": "platz", "wo": [.3, .6], "auf": [-1680, 0]} in neu.post


def test_komm_zurueck_und_er_geht_wieder_mit(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.go("weg")
    assert e.w._is_small and e.w.home == DRUEBEN
    e.w.go("her")  # weggeschickt und wieder gerufen: nach Hause
    assert liegt(e.w) == -1680 and e.w._away == DRUEBEN and not e.w._is_small
    e.w.hands.mouse = e.w.eyes.mouse = MAUS_HAUPT
    e.w.go("her")  # er steht schon zu Hause und soll trotzdem kommen
    assert liegt(e.w) == 0 and e.w._away is None and e.w.home is None and x().w._away is None


def test_zurueckgezogen_wohnt_er_wieder_dort_und_doch_nicht_losgelassen_ist_nichts_geschehen(x):
    e = x()
    e.w.over_there(*MAUS_LINKS)
    assert e.w._away == DRUEBEN and not e.w.over_there(*MAUS_LINKS)  # schon dort
    e.w.over_there(*MAUS_HAUPT)
    e.b._placed({"wo": [.2, .2]})
    assert e.w._away is None and e.w.home is None and liegt(e.w) == 0
    zieh(e, MAUS_LINKS)
    zieh(e, MAUS_HAUPT)
    assert e.w._away == RECHTS == e.w.home and liegt(e.w) == 0
    assert not e.w.over_there(9000, 9000) and not e.w.over_there(-500, 1200)  # dort ist kein Bildschirm


def test_haelt_er_ihn_holt_ihm_keine_arbeit_die_figur_aus_der_hand(x):
    e = x()
    e.w.figure.in_a_task = lambda: True
    auftrag(e.w, "Klick auf Speichern", MAUS_HAUPT)
    e.w.over_there(*MAUS_LINKS)
    e.w.stage_to_work("left_click")
    assert liegt(e.w) == -1680


def test_ist_sein_bildschirm_weg_geht_er_mit_und_kommt_er_wieder_wohnt_er_wieder_dort(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.eyes.schirme = (HAUPT,)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert liegt(e.w) == 0 and e.w._away is None and e.w.home == DRUEBEN
    e.w.eyes.schirme = (HAUPT, LINKS)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert liegt(e.w) == -1680


def test_aus_der_kante_ueber_die_kante_gezogen_ist_er_zurueckgerufen(x):
    e = x()
    e.w.go("ganz")
    assert e.w._is_small
    zieh(e, MAUS_LINKS)
    assert not e.w._is_small and e.w._away == DRUEBEN and [p for p in e.post if p["art"] == "abseits"][-1] == {"art": "abseits", "an": False}


def test_er_kam_nur_zum_zeigen_her_und_dort_legt_man_ihn_ab_dann_bleibt_er_da(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.stage_on(e.w._mapping_of(RECHTS))
    e.b._placed({"wo": [.7, .7]})
    e.w.away_again()
    assert liegt(e.w) == 0 and e.w._away == RECHTS == e.w.home and x().w._away == RECHTS


def test_beim_ziehen_weggeschickt_ist_der_naechste_zug_ein_neuer(x):
    e = x()
    e.w.over_there(*MAUS_LINKS)
    e.w.go("ganz")  # gesagt, während er ihn hält: Die Seite meldet dann keinen Platz
    assert e.w._is_small
    e.w.over_there(*MAUS_HAUPT)
    e.b._placed({"wo": [.5, .5]})
    assert liegt(e.w) == 0 and not e.w._is_small and e.w._away == RECHTS == e.w.home


def test_mit_nur_noch_einem_bildschirm_gilt_wo_er_sie_jetzt_hinstellt(x):
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    e.w.eyes.schirme = (HAUPT,)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert not e.b.chosen_by_user(RECHTS)
    e.b._placed({"wo": [.4, .4]})
    assert e.b.chosen_by_user(RECHTS) and e.post[-1] == {"art": "platz", "wo": [.4, .4]} and e.w.home == DRUEBEN  # steckt er den anderen wieder an, wohnt sie wieder dort


def test_auf_der_zweiten_buehne_eines_reflexes_gezogen(x):
    from morph.reflex.reflex_card import ReflexCard
    e, n = x(), []
    r = ReflexCard(N(log=e.w.log, stage=e.w.stage, tools=e.w, controls=N(take=n.append)))
    r._there = DRUEBEN
    r._clicked({"art": "klick", "was": "hinueber", "id": "figur", "bei": [5, 5]})
    r._clicked({"art": "klick", "was": "halt"})
    r._clicked({"art": "klick", "was": "platz", "wo": [.2, .3]})
    assert [k["was"] for k in n] == ["halt", "platz"]  # die erste Bühne bleibt beim Spiel
    e.b._placed(n[1])
    assert e.b.chosen_by_user(DRUEBEN) and not e.b.chosen_by_user(RECHTS) and liegt(e.w) == 0 and e.w.home is None


def test_eine_tafel_kommt_mit_und_eine_gezogene_steht_wo_er_sie_losliess(x):
    e = x()
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE)
    zieh(e, MAUS_LINKS)
    assert orte(e.w) == {DRUEBEN}
    t = next(f for _, _, f in e.w.drawings if f["form"] == "tafel")
    assert not t.get("gestellt")
    kasten = [900, 300, 1700, 860]
    e.w.over_there(*MAUS_HAUPT, board=True)
    assert liegt(e.w) == 0 and orte(e.w) == {DRUEBEN}  # noch hält er sie
    e.b._board_placed({"id": t["nr"], "kasten": kasten, "bei": [0, 0]})
    t2, a = next(f for _, _, f in e.w.drawings if f["form"] == "tafel"), e.w._mapping_of(RECHTS)
    assert orte(e.w) == {RECHTS} and t2["gestellt"] and [*a.to_screen(t2["x"], t2["y"]), *a.to_screen(t2["x2"], t2["y2"])] == pytest.approx(kasten, abs=3)
    innen = [f for _, _, f in e.w.drawings if f["form"] == "tabelle"]
    assert innen and all(t2["x"] <= f["x"] < f["x2"] <= t2["x2"] and t2["y"] <= f["y"] < f["y2"] <= t2["y2"] for f in innen)
    assert not e.w.board_over_there("gibtsnicht", kasten, RECHTS) and not e.w.board_over_there(t["nr"], kasten, (7, 7))


def tafel_rueber(e, ort, wie="gezogen"):
    """Die stehende Tafel auf den Bildschirm mit diesem Punkt: mit der Maus, oder gesagt."""
    if wie == "gesagt":
        assert e.w.board_to_screen("anderen") == "tafel.umgezogen"
        return
    t = next(f for _, _, f in e.w.drawings if f["form"] == "tafel")
    l, o = RECHTS if ort[0] >= 0 else DRUEBEN
    assert e.w.over_there(*ort, board=True)
    e.w.away_again()  # die Tastenschleife läuft, während er sie noch hält
    assert liegt(e.w) == l and e.w._holds_board()
    e.b._board_placed({"id": t["nr"], "kasten": [l + 300, 200, l + 1100, 760], "bei": [l, o]})
    assert not e.w._holds_board() and orte(e.w) == {(l, o)}


def tafel_zu(e):
    e.w._take_away([f for _, _, f in list(e.w.drawings)])
    e.w.away_again()


ANFANG = {"dort zu Hause": lambda e: zieh(e, MAUS_LINKS), "zur Maus geholt": lambda e: e.w.go("hier"), "dorthin geschickt": lambda e: e.w.go("linken")}


@pytest.mark.parametrize("wie", ["gezogen", "gesagt"])
@pytest.mark.parametrize("woher", ANFANG)
def test_mit_einer_tafel_ist_er_nur_auf_besuch_ist_sie_weg_geht_er_zurueck(x, wie, woher):
    e = x()
    e.w.hands.mouse = e.w.eyes.mouse = MAUS_LINKS
    ANFANG[woher](e)
    davor = (e.w._away, e.w._fetched_here, e.w.home, e.w._is_at_home())
    assert davor[0] == DRUEBEN and davor[3] == (woher == "dort zu Hause")
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    assert orte(e.w) == {DRUEBEN}
    tafel_rueber(e, MAUS_HAUPT, wie)
    e.w.away_again()
    auftrag(e.w, "Klick auf Speichern", MAUS_LINKS)  # solange sie dasteht, bleibt er bei ihr
    e.w.task_over()
    e.w.away_again()
    assert liegt(e.w) == 0 and e.w._away == RECHTS and e.w._is_at_home() == davor[3] and e.w.home == davor[2] == e.b.home()
    tafel_zu(e)
    assert liegt(e.w) == -1680 and (e.w._away, e.w._fetched_here, e.w.home, e.w._is_at_home()) == davor
    n = len(e.post)
    e.w.away_again()
    assert len(e.post) == n


def test_eine_tafel_hin_und_zurueck_gezogen_oder_beim_halten_verblasst(x):
    e = x()
    zieh(e, MAUS_LINKS)
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    e.w.over_there(*MAUS_HAUPT, board=True)
    e.w.over_there(*MAUS_LINKS, board=True)  # in einem Zug
    assert e.w._away == DRUEBEN and e.w._after_board is None and not e.w._holds_board()
    tafel_rueber(e, MAUS_HAUPT)
    tafel_rueber(e, MAUS_LINKS)  # nach dem Loslassen wieder zurück
    assert e.w._away == DRUEBEN == e.w.home and e.w._after_board is None
    e.w.over_there(*MAUS_HAUPT, board=True)
    tafel_zu(e)  # sie ist weg, bevor er loslässt: Es kommt keine Meldung mehr
    assert liegt(e.w) == -1680 and e.w._away == DRUEBEN


def test_auf_besuch_gilt_was_er_mit_der_figur_macht(x):
    def besuch():
        e = x()
        zieh(e, MAUS_LINKS)
        zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
        tafel_rueber(e, MAUS_HAUPT)
        return e
    e = besuch()
    e.b._placed({"wo": [.7, .7]})  # neben der Tafel hingestellt: Ab jetzt wohnt er hier
    tafel_zu(e)
    assert liegt(e.w) == 0 and e.w._away == RECHTS == e.w.home == e.b.home()
    e = besuch()
    e.w.hands.mouse = e.w.eyes.mouse = MAUS_HAUPT
    e.w.go("her")  # gerufen, bevor sie weg ist: nach Hause, und dort wohnt er weiter
    assert liegt(e.w) == -1680 and e.w._away == DRUEBEN == e.w.home and e.w._after_board is None
    e = besuch()
    e.w.go("ganz")
    tafel_zu(e)
    assert liegt(e.w) == 0 and e.w._is_small and e.w._away == RECHTS  # weggeschickt bleibt weggeschickt
    e = besuch()
    e.w.over_there(*MAUS_LINKS)  # die Figur in die Hand genommen und doch nicht drüben abgelegt
    e.w.over_there(*MAUS_HAUPT)
    e.b._placed({"wo": [.2, .2]})
    tafel_zu(e)
    assert liegt(e.w) == -1680 and e.w._away == DRUEBEN


def test_ist_sein_bildschirm_weg_waehrend_er_auf_besuch_ist_bleibt_er_ruhig_hier(x):
    e = x()
    zieh(e, MAUS_LINKS)
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    tafel_rueber(e, MAUS_HAUPT)
    e.w.eyes.schirme = (HAUPT,)
    tafel_zu(e)
    n = len([p for p in e.post if p["art"] == "schirm"])
    for _ in range(5):
        e.w.away_again()
    assert liegt(e.w) == 0 and e.w._away is None and e.w.home == DRUEBEN and len([p for p in e.post if p["art"] == "schirm"]) == n


def test_beim_film_geht_er_auch_von_zuhause_von_selbst_nur_wenn_er_dort_laeuft(x, monkeypatch):
    e, jetzt = x(), [5000.0]
    zieh(e, MAUS_LINKS)
    monkeypatch.setattr(screens, "time", N(monotonic=lambda: jetzt[0]))
    e.w.figure.user_is_watching, e.w.figure.going_away = lambda: True, N(avoids=lambda lage: True, how=lambda lage: "", just_went=lambda: None, went=lambda *a: None, count=lambda lage: None, stays_after_all=lambda lage: None)

    def weiter(rahmen):
        e.w.hands.working_window = lambda p: (1, *rahmen)
        jetzt[0] += 3
        e.w.avoid_film()
        return e.w._is_small
    assert not weiter((0, 0, 3440, 1440)) and weiter((-1680, 0, 0, 1050))


# -- Stammplatz -----------------------------------------------------------------------------------------------------------------------------------
def test_der_stammplatz_ist_ein_schalter_und_aus(x, tmp_path):
    from morph.common.configuration import read
    assert read()["buehne"].get("stammplatz") is False and "stamm" not in b.size_of({"buehne": {}}) and "stamm" not in b.size_of({"buehne": {"stammplatz": "ja"}})
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    assert not any("leiste" in p for p in e.post)
    e.d.config.values["buehne"]["stammplatz"] = True
    e.w.figure.has_fixed_spot = lambda: True
    e.post.clear()
    e.b.show_size()
    assert e.post == [{"art": "platz", "wo": None}, {"art": "schirm", "links": -1680, "oben": 0, "breite": 1680, "hoehe": 1050, "leiste": 48}, {"art": "bedienung", "figur": 1.0, "schrift": 1.0, "stamm": True}]
    assert e.b._remembered() is None and e.b.chosen_by_user(RECHTS)  # dort, wo er immer ist, sucht sie sich nichts anderes
    e.b._placed({"wo": [.8, .9]})
    assert e.b.chosen_by_user(DRUEBEN) and not e.b.chosen_by_user(RECHTS)  # dort ist es nur dieselbe Stelle, und vielleicht steht da Text
    e.b.show_size()
    assert x(stammplatz=True).b._remembered() == [.8, .9]  # verschoben bleibt verschoben, auch nach einem Neustart


@pytest.mark.parametrize("neustart", [False, True])
def test_mit_aurora_gibt_es_ihn_immer_und_morph_wohnt_danach_wieder_wo_er_war(x, neustart):
    assert b.size_of({"buehne": {"skin": "aurora"}})["stamm"] is True and "stamm" not in b.size_of({"buehne": {"skin": "morph"}})
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    war = e.b._remembered()
    e.d.config.values["buehne"]["skin"] = "aurora"
    e.b.show_size()
    assert e.b._remembered() is None and e.b.chosen_by_user(RECHTS)
    e.b._placed({"wo": [.5, 1]})  # man zog sie weg: Sie fliegt zurück, gemerkt wird nichts
    assert e.b._remembered() is None
    if neustart:
        e = x(skin="aurora")
        assert e.b._remembered() is None
    e.d.config.values["buehne"]["skin"] = "morph"
    e.post.clear()
    e.b.show_size()
    assert e.b._remembered() == war and e.b.chosen_by_user(DRUEBEN) and not e.b.chosen_by_user(RECHTS)
    assert e.post[0] == {"art": "platz", "wo": war, "auf": list(DRUEBEN)}


def test_beim_start_schon_eingeschaltet_beginnt_er_auch_in_der_mitte(x):
    zieh(x(), MAUS_LINKS, (.1, .1))
    e = x(stammplatz=True)  # bei ausgeschaltetem Programm in der Datei geändert
    assert e.b._remembered() is None and not [p for p in e.post if p["art"] == "platz" and p["wo"]] and e.w._away == DRUEBEN


@pytest.mark.parametrize("inhalt", ["", "kaputt", "[]", '{"heim": [1], "auf": "x"}', '{"heim": [true, 2], "stamm": 1}', '{"heim": null}'])
def test_eine_kaputte_datei_schadet_nie(x, tmp_path, inhalt):
    (tmp_path / "Dirigent").mkdir(exist_ok=True)
    (tmp_path / "Dirigent" / b.Controls.HOME).write_text(inhalt, encoding="utf-8")
    e = x()
    assert e.b.home() is None and e.w._away is None and not e.b.chosen_by_user(RECHTS)


def test_der_alte_gemerkte_platz_gilt_weiter_und_ueberall(x, tmp_path):
    (tmp_path / "Dirigent").mkdir(exist_ok=True)
    (tmp_path / "Dirigent" / b.Controls.PLACE).write_text("[0.25, 0.75]", encoding="utf-8")
    e = x()
    assert {"art": "platz", "wo": [.25, .75]} in e.post and e.b.chosen_by_user(RECHTS) and e.b.chosen_by_user(DRUEBEN)


# -- Unter der ruhenden Figur ----------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def ruht(monkeypatch):
    uhr = [100.0]
    w = werk([GANZ], VOLL)
    monkeypatch.setattr(tw, "time", N(monotonic=lambda: uhr[0], perf_counter=time.perf_counter))
    w._lies_at, w._has_been, w.blicke = (0, 0, 1920, 1080), None, []
    w.stage.figure_place = (960.0, 540.0, 60.0)
    w.eyes.look_there = lambda a: w.blicke.append(a) or tw.LastLook(a, w.hands.open, w.eyes.last_look.density)
    w.stueck = []  # welche Stücke er sich ansah
    w.text = False

    def schau(k):
        w.stueck.append(k)
        l, o, r, u = (int(v) for v in k)
        feld = np.full((u - o, r - l, 3), 250, np.uint8)
        if w.text:
            feld[4::12, ::3] = feld[5::12, ::3] = feld[6::12, ::3] = 20
        return feld
    w.eyes.watch = schau

    def weiter(n=1):
        for _ in range(n):  # etwas mehr als FIGUR_S
            uhr[0] += 1.1
            w.free_figure()
            if w._figure_thread is not None:
                w._figure_thread.join(5)
        return len(w.blicke)
    w.weiter = weiter
    return w


def test_rollt_text_unter_sie_sieht_er_nach_und_zwar_nur_einmal(ruht):
    w = ruht
    assert w.weiter(12) == 1 and w.stueck and all(k == (900, 480, 1020, 600) for k in w.stueck)
    assert len(w.stueck) <= 5  # nicht jede Sekunde
    w.text = True  # dasselbe Fenster, derselbe Titel
    assert w.weiter(8) == 2 and len(frei(w)) == 2
    assert w.weiter(30) == 2  # sie blieb: Es ist nirgends mehr Platz
    w.text = False
    w.weiter(6)
    w.text = True
    assert w.weiter(8) == 3
    w.eyes.watch = lambda k: (_ for _ in ()).throw(OSError("gerade nicht"))
    assert w.weiter(10) == 3 and w._below_figure[0] is not None
    w.stage.figure_place = (1900.0, 20.0, 60.0)  # am Rand: nie über ihn hinaus
    w.eyes.watch = lambda k: w.stueck.append(k) or np.zeros((8, 8, 3), np.uint8)
    w.weiter(12)
    assert w.stueck[-1] == (1840, 0, 1920, 80)


def steht(w, schirm=(0, 0)):
    """Eine Tafel, die stehen bleiben soll."""
    w.drawings.append((time.monotonic(), 86400.0, {"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 20, "y": 20, "x2": 400, "y2": 300, "schirm": schirm, "bleibt": True}))


def test_auch_neben_einer_tafel_die_stehen_bleibt_sieht_er_nach(ruht):
    w = ruht
    steht(w)
    assert w.weiter(12) == 1 and len(frei(w)) == 1
    w._fetched_here, w._home, w._away, w._after_board = True, (-1920, 0), (0, 0), (-1920, 0)  # und wenn er nur mit ihr hier ist
    w.hands.open = [fenster(200, 0, 1920, 1040, "Anderes"), GANZ]
    assert w.weiter(3) == 2


def frei(w): return [p for p in w.stage.post if p["art"] == "inhalt" and p.get("frei")]


def test_liegt_ein_neues_fenster_unter_ihr_sieht_er_einmal_nach(ruht):
    w = ruht
    assert w.weiter() == 0  # eben erst da: Es könnte gleich wieder weg sein
    assert w.weiter() == 1 and len(frei(w)) == 1 and frei(w)[0]["spalten"] > 50 and w.weiter(20) == 1  # danach nichts mehr, solange sich nichts ändert
    w.hands.open = [fenster(200, 0, 1920, 1040, "Anderes"), GANZ]
    assert w.weiter(2) == 2 and len(frei(w)) == 2
    w.hands.open = [fenster(0, 0, 400, 300, "Klein und anderswo")]
    assert w.weiter(10) == 2  # unter ihr ist nichts mehr
    assert not [z for z in getattr(w.log, "lines", []) if z[0] == "fehler"]


@pytest.mark.parametrize("warum, stellt", [
    ("er stellte sie selbst dorthin", lambda w: setattr(w.figure, "chosen_by_user", lambda ecke: ecke == (0, 0))), ("er arbeitet", lambda w: setattr(w, "_has_been", frozenset())), ("Karte", lambda w: setattr(w.figure, "card_is_open", lambda: True)),
    ("er erklärt", lambda w: setattr(w, "explaining", True)), ("er zieht eine Tafel herüber", lambda w: (steht(w, (-1920, 0)), setattr(w, "_holding", ((-1920, 0), (0, 0))))),
    ("weggeschickt", lambda w: setattr(w, "_way", "weg")), ("zur Maus geholt", lambda w: (setattr(w, "_fetched_here", True), setattr(w, "_away", (0, 0)))), ("Videomodus", lambda w: setattr(w.figure, "board_is_fixed", lambda: True)),
    ("Spiel", lambda w: setattr(w.figure, "screen_is_filled", lambda: True)), ("die Bühne sagt nichts", lambda w: setattr(w.stage, "figure_place", None))])
def test_dann_sieht_er_nicht_nach(ruht, warum, stellt):
    stellt(ruht)
    assert ruht.weiter(12) == 0 and not frei(ruht)


def test_geht_kein_foto_versucht_er_es_spaeter_und_ein_fehler_haelt_nichts_auf(ruht):
    w = ruht
    gut, w.eyes.look_there = w.eyes.look_there, lambda a: None
    assert w.weiter(5) == 0
    w.eyes.look_there = gut
    assert w.weiter(6) == 1
    w.hands.all_windows = lambda: 1 / 0
    w.weiter(8)
    assert w.weiter() == 1


def test_am_ende_des_auftrags_weiss_sie_wo_text_steht(ruht):
    w = ruht
    w.tell_content()
    w._has_been = frozenset({(0, 0)})
    n = len([p for p in w.stage.post if p["art"] == "inhalt"])
    w.task_over()
    neu = [p for p in w.stage.post if p["art"] == "inhalt"][n:]
    assert len(neu) == 1 and "frei" not in neu[0] and neu[0]["spalten"] > 50  # dieselbe Karte nochmals: Sie gilt nur eine Minute


def test_dafuer_schaut_niemand_hin_gesperrtes_zaehlt_als_voll_und_im_videomodus_blinzelt_nichts(monkeypatch):
    pytest.importorskip("PIL")
    from test_darunter import B, H, Tisch
    from test_darunter import bau as augen_bau
    t = Tisch()
    leer = t.dazu("leer.exe", 0, 0, B, H)
    leer.field[:, :, :3] = 250
    leer.field[100:300:9, 40:300:3, :3] = 20
    a, _, bu, _ = augen_bau(monkeypatch, t)
    a.blick, ab = None, ScreenView.of(0, 0, B, H, max_tokens=1600)
    k = a.look_there(ab)
    m = ab.image_width / B / tw.CELL
    assert k.density[int(200 * m), int(150 * m)] == 1 and k.density[int(200 * m), int(600 * m)] == 0 and not k.blocked and a.blick is None  # was Claude zuletzt sah, bleibt
    assert set(bu.routine) == {"decke"} and bu.visible
    t.dazu("chrome.exe", 400, 100, 700, 400).title = configuration.read().rules.gesperrte_titel[0]
    t.fenster.insert(0, t.fenster.pop())
    k = a.look_there(ab)
    assert k.blocked and tw.ScreenWeight.of(ab, k.windows, k.density, k.blocked).weight[int(200 * m), int(600 * m)] > .9  # was dort steht, weiss er nicht: Sie setzt sich nicht darauf
    bu.sagt = False
    assert a.look_there(ab) is None and "verbergen" not in bu.routine


# -- die Bühne ----------------------------------------------------------------------------------------------------------------------------------------
def test_die_buehne_sagt_wo_die_maus_ist_bevor_sie_zeigt_was_hierher_gehoert():
    quelle = (stage.WEB.parent / "overlay" / "stage.py").read_text(encoding="utf-8")
    assert "move = Move( put, is_there, arrival," in " ".join(quelle.split()) and '**({"bei": read_mouse()} if move.is_moving else {})' in quelle
