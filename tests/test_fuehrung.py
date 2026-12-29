"""Geführter Modus (guide.py): Morph zeigt, der Nutzer klickt. Zeit und Windows sind Attrappen."""
import threading
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.overlay import guide
from morph.common import configuration
from morph.brain import tool_service
from morph.helpers import swarm
from morph.overlay.guide import GuideStopped, Guide, guide_word, should_do_it
from morph.overlay.sticky_marks import Marks, WindowState
from morph.brain.api_brain import SYSTEM
from morph.common.event_log import EventLog
from morph.tools.tool_kinds import WHILE_GUIDING
from morph.tools.tool_list import OWN_SCHEMAS, ONLY_MORPH
from morph.tools.toolbox import Toolbox
from program_parts import tool_groups
from test_figur import dirigent
from test_kern import hirn
from test_marken import KREIS, Uhr, Welt


class Mund(at.Mund):
    def __init__(self):
        super().__init__()
        self.speaking, self.gestillt = threading.Event(), 0
    def silence(self):
        self.gestillt += 1
        self.speaking.clear()


def bau(plan=(), mit_welt=True):
    """plan: [(Sekunde, Tat)], die Tat bekommt (Fuehrung, Welt)."""
    post, uhr, welt, stopp, plan = [], Uhr(), Welt(), threading.Event(), sorted(plan, key=lambda p: p[0])
    m = Marks(post.append, welt if mit_welt else None, clock=uhr, threaded=False)
    start = uhr.t

    def schlafe(s):
        uhr.t += s
        while plan and uhr.t - start >= plan[0][0]:
            plan.pop(0)[1](f, welt)
        m.look()
    f = Guide(m, post.append, Mund(), stopp, uhr, schlafe)
    f.post, f.world, f.uhr0 = post, welt, uhr
    return f


def klick(x, y): return lambda f, w: w.tu(clicks=1, clicked_at=(x, y))
def vorn(titel): return lambda f, w: w.f.update({w.top[0]: WindowState(w.f[w.top[0]].frame, titel)})
def tippe(**mehr): return lambda f, w: w.tu(keys=1, **mehr)


def test_wartet_bis_auf_die_stelle_geklickt_ist():
    f = bau([(5.0, klick(350, 220))])
    satz = f.show_step("Oben auf Export.", KREIS)
    assert satz.startswith("Der Nutzer hat auf die markierte Stelle geklickt.") and 5.0 < f.uhr0.t - 100 < 6.2
    arten = [p["art"] for p in f.post]
    assert arten[:3] == ["marken", "fuehrung", "sage"] and "getroffen" in arten and f.post[2]["haelt"] is True
    assert f.voice.said == ["Oben auf Export."] and f.is_on and not f.is_waiting


def test_die_naechste_marke_gleitet_von_der_letzten():
    f = bau([(1, klick(350, 220)), (4, klick(520, 420))])
    f.show_step("Eins.", KREIS)
    f.show_step("Zwei.", {**KREIS, "x": 500, "y": 400, "x2": 540, "y2": 440})
    setze = [p["setze"][0] for p in f.post if p["art"] == "marken"]
    assert setze[1]["aus"] == setze[0]["id"]


def test_klick_daneben_kein_wort_erst_in_ruhe_dann_neu_hinsehen():
    f = bau([(1, klick(800, 600))])
    satz = f.show_step("Hier.", KREIS)
    assert "woanders" in satz and "Erwähnen Sie es nicht" in satz and f.uhr0.t - 101 >= guide.MISSED_S
    assert f.voice.said == ["Hier."] and "getroffen" not in [p["art"] for p in f.post]


def test_wer_oft_daneben_klickt_wird_nicht_staendig_unterbrochen():
    f = bau([(n, klick(800, 600)) for n in range(1, 60, 4)] + [(70, klick(350, 220))])
    antworten = []
    while not antworten or "markierte Stelle geklickt" not in antworten[-1]:
        antworten.append(f.show_step("" if antworten else "Hier.", KREIS))
    assert len(antworten) <= 5 and f.voice.said == ["Hier."]


def test_getroffen_auch_wenn_das_fenster_gewandert_ist():
    f = bau([(1, lambda f, w: w.schieb(300, 200)), (2, klick(650, 420))])
    assert "markierte Stelle" in f.show_step("Hier.", KREIS)


def test_tippen_bis_es_still_wird_oder_enter():
    f = bau([(1, klick(350, 220)), (2, tippe()), (3, tippe()), (4, tippe())])
    assert "getippt" in f.show_step("Ihren Namen.", KREIS, "tippen") and 6.4 < f.uhr0.t - 100 < 7.5
    f = bau([(2, tippe(finishing=1))])
    f.show_step("Ihren Namen.", KREIS, "tippen")
    assert f.uhr0.t - 100 < 3


def test_auf_ein_fenster_warten():
    f = bau([(2, vorn("Drucken"))])
    satz = f.show_step("Drücken Sie Strg und P.", None, "aenderung", "Drucken")
    assert "wohl das Erwartete" in satz and f.uhr0.t - 100 < 3


def test_anderer_weg_ist_in_ordnung():
    f = bau([(2, vorn("Drucken"))])
    assert "einen anderen Weg gegangen" in f.show_step("Hier.", KREIS)


@pytest.mark.parametrize("wort, erwartet", [("Weiter", "Schritt erledigt"), ("Zurück", "einen Schritt zurück"), ("Wo ist denn der Knopf?", "Wo ist denn der Knopf?"), ("das reicht", "beendet")])
def test_gesagt(wort, erwartet):
    f = bau([(1, lambda f, w: f.hear(wort, True))])
    satz = f.show_step("Hier.", KREIS)
    assert erwartet in satz and f.is_on is (wort != "das reicht")


def test_nochmal_ohne_claude():
    f = bau([(1, lambda f, w: f.hear("Nochmal", False)), (3, klick(350, 220))])
    assert "markierte Stelle" in f.show_step("Oben auf Export.", KREIS)
    assert f.voice.said == ["Oben auf Export."] * 2 and {"art": "fuehrung", "marke": "m1", "puls": True} in f.post


def test_eine_frage_waehrend_claude_ueberlegt_geht_vor():
    f = bau([(1, klick(350, 220))])
    f.show_step("Eins.", KREIS)
    assert f.hear("Was war das eben?", True) and f.hear("weiter", True)
    n = len(f.post)
    assert "Was war das eben?" in f.show_step("Zwei.", KREIS) and len(f.post) == n and "Zwei." not in f.voice.said


def test_notstopp_sofort_und_nichts_bleibt():
    f = bau([(1, lambda f, w: f.stop.set())])
    with pytest.raises(GuideStopped):
        f.show_step("Hier.", KREIS)
    assert f.uhr0.t - 100 < 1.2 and not f.is_waiting


def test_nach_vier_minuten_ist_schluss():
    f = bau()
    satz = f.show_step("Hier.", KREIS)
    assert "Seit vier Minuten" in satz and not f.is_on and f.post[-1]["art"] == "marken_weg"
    assert sum(p.get("puls", False) for p in f.post) == 1 and f.voice.said == ["Hier."]  # einmal atmen, kein Nachfragen


def test_marke_verschwunden_dann_neu_hinsehen():
    f = bau([(1, lambda f, w: (w.tu(wheel=1, wheel_at=(500, 500))))])  # gerollt, und kein Element, an dem sie haften könnte
    assert "nicht mehr zu sehen" in f.show_step("Hier.", KREIS)
    f = bau([(1, lambda f, w: w.f.pop(1))])  # Fenster zu: Der Bildschirm ist ein anderer
    assert "geändert" in f.show_step("Hier.", KREIS)


def test_ohne_windows_wartet_er_auf_worte():
    f = bau([(2, lambda f, w: f.hear("weiter", True))], mit_welt=False)
    assert "erledigt" in f.show_step("Hier.", KREIS)


def test_wer_schon_klickt_muss_den_satz_nicht_zu_ende_hoeren():
    f = bau([(0.1, lambda f, w: f.voice.speaking.set()), (1, klick(350, 220))])
    f.show_step("Ein langer Satz.", KREIS)
    assert f.voice.gestillt == 1


def test_fertig_mit_kleinem_haken():
    f = bau([(1, klick(350, 220))])
    f.show_step("Eins.", KREIS)
    f.finish_well()
    assert f.post[-1] == {"art": "haken", "id": "m1"} and not f.is_on and not f.marks._marks and not f.hear("weiter", True)


# -- Worte ------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, wort", [("weiter", "weiter"), ("Okay, weiter bitte.", "weiter"), ("Next step, please", "weiter"), ("Hab ich", "weiter"), ("Geh zurück", "zurück"), ("Wo genau?", "nochmal"),
                                       ("Say that again", "nochmal"), ("Das reicht, danke", "schluss"), ("Weiter unten steht noch etwas", ""), ("Geh zurück zur letzten Folie", ""), ("Wo ist der Knopf", ""), ("Mach du das", "")])
def test_fuehrworte(satz, wort):
    assert guide_word(satz) == wort


@pytest.mark.parametrize("satz, ja", [("Mach du das bitte", True), ("Ich kann das nicht, mach du das.", True), ("Klick du drauf", True), ("Kannst du das für mich ausfüllen?", True), ("Übernimm das", True),
                                      ("Can you do it for me?", True), ("Do it yourself, please", True), ("Mach du das nicht", False), ("Wie machst du das?", False), ("Muss ich das selbst machen?", False),
                                      ("Kannst du das nochmals machen?", False), ("Schreib, was du siehst", False), ("Don't do it for me", False), ("What do you do here?", False), ("Ja", False),
                                      ("Du darfst nichts anklicken", False), ("Geht das auch, ohne dass du das machst?", False), ("You just take a look", False), ("Da steht Übernimm", False), ("Take over, please", True)])
def test_nur_ein_deutlicher_satz_gibt_das_handeln_ab(satz, ja):
    assert should_do_it(satz) is ja


def test_ohne_taste_nur_das_eindeutige():
    assert guide_word("weiter", True) == "weiter" and guide_word("wo", True) == "" and guide_word("das reicht", True) == ""


# -- Werkzeug -----------------------------------------------------------------------------------------------------------------------------------------------
def werk(monkeypatch, antwort="Der Nutzer hat geklickt."):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), Mund(), at.Freigabe(ja := True), configuration.read().rules, EventLog(None), at.stoppknopf())
    assert ja
    w.new_image()
    gesehen = []
    monkeypatch.setattr(w.guide, "show_step", lambda *a: (gesehen.append(a), setattr(w.guide, "is_on", True), setattr(w.guide, "only_shows", True), antwort)[-1])
    return w, gesehen


def test_werkzeug_gibt_ergebnis_und_neues_bild(monkeypatch):
    w, gesehen = werk(monkeypatch)
    e = w.run_round([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])[0]
    assert "is_error" not in e and e["content"][0]["text"].startswith("Der Nutzer") and e["content"][1]["type"] == "image"
    satz, form, warte, titel = gesehen[0]
    assert (form["x"], form["y"]) == w.view.to_screen(100, 50) and form["form"] == "kreis" and (satz, warte, titel) == ("Hier.", "klick", "")


def test_morph_klickt_im_gefuehrten_modus_nie_selbst(monkeypatch):
    w, _ = werk(monkeypatch)
    w.run_round([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])
    for ruf in (at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("type", True, text="x"), at.ruf("key", True, text="Return"), at.ruf("oeffne", name="paint"), at.ruf("klick_element", nummer=0)):
        assert "macht der Nutzer alles selbst" in w.run_round([ruf])[0]["content"]
    w.run_round([at.ruf("fuehre", satz="Geschafft.", fertig=True)])  # bis v7 hob Claude die Sperre damit selbst auf
    assert "macht der Nutzer alles selbst" in w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])[0]["content"] and not w.hands.taten()
    w.features.long_task = N(is_running=True, results=[1], is_further_round=True, already_refused=lambda *a: "", was_blocked=lambda: None)
    w.new_task()  # der nächste Durchgang desselben langen Auftrags
    assert w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])[0]["is_error"]
    w.features.long_task = None
    w.new_task()
    assert "is_error" not in w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])[0]


def test_nach_einem_satz_an_ihn_entscheidet_claude_und_nur_bis_zum_naechsten_schritt():
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), Mund(), at.Freigabe(True), configuration.read().rules, EventLog(None), at.stoppknopf())
    w.new_image()
    w.guide.is_on = True
    assert w.guide.hear("Wo ist denn der Knopf?", True)
    assert "Wo ist denn der Knopf?" in w.run_round([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])[0]["content"][0]["text"]
    klick, f = at.ruf("left_click", True, coordinate=[5, 5]), w.guide
    assert f.is_free
    w.run_round([at.ruf("fuehre", satz="Gut.", fertig=True)])  # er beantwortete sie: Wieder klickt nur der Nutzer
    assert w.run_round([klick])[0]["is_error"] and not w.hands.taten()
    f.is_on = True
    f.hear("Das ist mir zu kompliziert", True)
    f.show_step("Hier.", None)
    f.hear("Nein warte, ich hab ihn", True)  # noch ein Satz, bevor Claude handelt: Der geht vor
    assert "ich hab ihn" in w.run_round([klick])[0]["content"] and not w.hands.taten() and f.is_free
    assert "is_error" not in w.run_round([klick])[0] and w.hands.taten() and not f.is_on and not f.only_shows
    f.is_on = f.only_shows = f.is_free = True
    f.hear("Das reicht", True)
    assert "möchte aufhören" in w.run_round([klick])[0]["content"] and w.run_round([klick])[0]["is_error"] and len(w.hands.taten()) == 1


def test_maus_bewegen_ist_im_gefuehrten_modus_kein_stopp(monkeypatch):
    w, _ = werk(monkeypatch)
    monkeypatch.setattr(w.guide, "show_step", lambda *a: (setattr(w.hands, "weg", True), "ok")[-1])  # der Nutzer nimmt die Maus
    e = w.run_round([at.ruf("fuehre", satz="Hier."), at.ruf("fuehre", satz="Und hier.")])
    assert not any(x.get("is_error") for x in e)


@pytest.mark.parametrize("eingabe, grund", [(dict(satz=""), "eine Stelle oder einen satz"), (dict(satz="a", x=1, y=1), "es fehlt x2, y2"), (dict(satz="a", form="linie"), "muss eines sein")])
def test_falsche_eingaben(monkeypatch, eingabe, grund):
    w, gesehen = werk(monkeypatch)
    e = w.run_round([at.ruf("fuehre", **eingabe)])[0]
    assert e["is_error"] and grund in e["content"] and not gesehen


def test_ein_neuer_auftrag_und_das_ende_beenden_die_fuehrung(monkeypatch):
    for ende in ("new_task", "hide_work"):
        w, _ = werk(monkeypatch)
        w.guide.is_on = True
        getattr(w, ende)()
        assert not w.guide.is_on


def test_fertig_schliesst_ohne_weitere_runde(tmp_path, monkeypatch):
    w, _ = werk(monkeypatch)
    e = hirn(tmp_path, at.Klient(at.antwort(at.ruf("fuehre", satz="Das war alles.", fertig=True))), w).run_task("zeig mir, wie das geht")
    assert (e.kind, e.text, e.rounds) == ("fertig", "Das war alles.", 1)


def test_nur_fuer_den_dirigenten_und_ueber_beide_wege():
    assert "fuehre" in OWN_SCHEMAS and "fuehre" in ONLY_MORPH and "fuehre" in {w["name"] for w in tool_service.tool_descriptions()}
    assert "fuehre" not in swarm.SCHEMAS and "`fuehre`" in SYSTEM and "left_click" not in WHILE_GUIDING
    assert guide.LONGEST_WAIT_S < 290  # Claude Code bricht sonst die Verbindung ab


# -- im Hauptprogramm -------------------------------------------------------------------------------------------------------------------------------------------
def haupt(an=True):
    d = dirigent()
    gehoert = []
    d.tools = N(guide=N(is_on=an, is_waiting=True, hear=lambda t, direkt: (gehoert.append((t, direkt)), direkt or guide_word(t, True) != "")[-1]), clear_pointers=lambda: gehoert.append("weg"), go_along=lambda: None, **tool_groups())
    d.work = N(is_alive=lambda: True)
    d.noch = []
    d._still_busy = lambda direct=True: d.noch.append(direct)
    return d, gehoert


def test_worte_kommen_zur_fuehrung_statt_noch_dran():
    d, gehoert = haupt()
    d._handle_sentence("weiter", False)
    d._handle_sentence("Morph, wo finde ich das?", False)
    d._handle_sentence("Wo ist der Knopf?", True)
    assert gehoert == [("weiter", False), ("wo finde ich das?", True), ("Wo ist der Knopf?", True)] and d.noch == []
    d._handle_sentence("Hast du die Milch gekauft", False)  # nicht an ihn gerichtet
    assert gehoert[-1] == ("Hast du die Milch gekauft", False) and d.noch == []


def test_die_eigene_stimme_fuehrt_nicht():
    d, gehoert = haupt()
    d._handle_sentence("weiter", False, own=True)
    d.voice.speaking.set()
    d._handle_sentence("weiter", False)
    assert gehoert == []


def test_ohne_fuehrung_alles_wie_bisher():
    d, gehoert = haupt(an=False)
    d.everyday._catch_up = lambda: None
    d._handle_sentence("Wo ist der Knopf?", True)
    assert gehoert == [] and [v[1] for v in d.everyday.noted] == ["Wo ist der Knopf?"]  # kommt nach dem laufenden Auftrag dran


def test_stopp_raeumt_zuerst_auf():
    d, gehoert = haupt()
    d._handle_sentence("Stopp", False)
    assert gehoert == ["weg"] and d.stop.is_set()


def test_figur_ruht_solange_der_nutzer_dran_ist():
    d, _ = haupt()
    d.figure.task = lambda: True
    d.figure.is_waiting = lambda: d.tools.guide.is_waiting or d._is_resting()
    assert d.figure.check() == "idle"
    d.tools.guide.is_waiting = False
    assert d.figure.check() == "thinking"


def test_figur_je_modus_nur_aenderungen():
    d, _ = haupt()
    d._check_mode()
    assert d.stage.post == []
    d.folder, d._swarm_leader = N(is_open=True), N(_own_stops={1: 0, 2: 0, 3: 0})
    d._check_mode()
    d._check_mode()
    assert d.stage.post == [{"art": "modus", "ordner": True, "schwarm": 3, "ruht": False}]
    d.way, d.api_is_ready = "abo", lambda: False
    d._show_end("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.")
    d._check_mode()
    assert d.stage.post[-1]["ruht"] is True
    d._show_end("fertig", "Erledigt.")
    d._check_mode()
    assert d.stage.post[-1]["ruht"] is False
