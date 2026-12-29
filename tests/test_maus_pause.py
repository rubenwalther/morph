"""24.12.2026: "Ich habe nicht mal die Maus bewegt", und Morph hörte nach 314 Sekunden mit "Sie haben die Maus" auf. Was keine Hand ist, hält nichts an; eine Hand hält ihn kurz an, und beendet
wird ein Auftrag nur mit einem klaren Stopp."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.desktop import windows  # noqa: E402
from test_sicherheit import EchteHand, input_clock_unknown  # noqa: E402,F401  (applies to every test here)


# -- Was ist eine Hand? (windows.Hand) ------------------------------------------------------------------------------------
@pytest.fixture
def hand(monkeypatch):
    """Die Uhr stellt der Test. eingabe: wann Windows zuletzt eine Eingabe sah (None: sagt es nicht)."""
    h = EchteHand()
    h.jetzt, h.eingabe, h.gemeldet = 100.0, None, []
    monkeypatch.setattr(windows, "time", type("Uhr", (), {"monotonic": staticmethod(lambda: h.jetzt), "sleep": staticmethod(lambda s: None)}))
    monkeypatch.setattr(windows, "last_input", lambda: h.eingabe)
    monkeypatch.setattr(windows, "_own_input", None)
    h.report = lambda **was: h.gemeldet.append(was)

    def geht(px, sekunden, eingabe=True):
        """So viele Pixel nach rechts, in Blicken alle 20 ms wie aus der Tastenschleife."""
        x, n = h.place[0], max(round(sekunden / 0.02), 1)
        for i in range(1, n + 1):
            h.jetzt += 0.02
            h.place = (round(x + px * i / n), h.place[1])
            if eingabe and h.eingabe is not None:
                h.eingabe += 20
            h.look()
    h.geht = geht
    return h


def test_eine_hand_ist_sofort_da(hand):
    hand.remember_mouse()
    hand.geht(200, 0.16)
    assert hand.taken_over() and hand.gemeldet[-1]["art"] == "hand" and hand.gemeldet[-1]["px_s"] > 200
    hand.release()
    assert not hand.taken_over()


@pytest.mark.parametrize("px, sekunden", [(40, 0.06), (70, 0.04), (300, 60.0)])
def test_ein_stoss_an_den_tisch_und_langsames_wandern_sind_keine(hand, px, sekunden):
    """24 Pixel sind bei einer feinen Maus nicht einmal ein halber Millimeter. Und in einer Minute wandert sie von selbst so weit."""
    hand.remember_mouse()
    hand.geht(px, sekunden)
    hand.geht(0, 2.0)
    assert not hand.taken_over() and {m["art"] for m in hand.gemeldet} == {"gewandert"}
    hand.geht(200, 0.16)  # und danach zählt eine Hand wie immer
    assert hand.taken_over()


def test_setzt_ein_programm_den_zeiger_war_es_niemand(hand):
    """Ein Dialog holt ihn zum Knopf, ein Spiel in die Mitte, ein Bildschirm geht aus: Windows sah dabei keine Eingabe."""
    hand.eingabe = 5000
    hand.remember_mouse()
    hand.geht(900, 0.02, eingabe=False)
    assert not hand.taken_over() and hand.gemeldet[-1]["art"] == "programm" and hand.gemeldet[-1]["weit"] == 900
    hand.geht(200, 0.16)
    assert hand.taken_over() and hand.gemeldet[-1]["eingabe"] is True


def test_nennt_windows_die_stelle_nicht_ist_sie_nicht_oben_links(monkeypatch):
    """Bei der Frage nach mehr Rechten und am Sperrbildschirm gibt GetCursorPos nichts her; das leere (0, 0) galt als weiter Griff."""
    from types import SimpleNamespace as N
    ort = [(700, 400)]

    def lies(p):
        if ort[0] is None:
            return 0
        p._obj.x, p._obj.y = ort[0]
        return 1
    monkeypatch.setattr(windows, "user32", N(GetCursorPos=lies), raising=False)
    h = windows.Hand("rctrl", "pause", talk_key=lambda: False)
    h.remember_mouse()
    ort[0] = None
    assert h.cursor() == (700, 400) and not h.taken_over()


def test_bewegt_morph_sie_selbst_sieht_kein_anderer_faden_eine_hand(hand, monkeypatch):
    hand.remember_mouse()
    gesehen = []

    def bewege(x, y):
        hand.place = (x, y)  # schon dort, aber noch nicht gemerkt
        t = threading.Thread(target=lambda: gesehen.append(hand.taken_over()))
        t.start()
        t.join()
        hand._remember((x, y))
    monkeypatch.setattr(hand, "_move", bewege)
    hand.move(900, 700)
    assert gesehen == [False] and not hand.taken_over()


def test_unmittelbar_vor_dem_klick_reisst_er_sie_nicht_aus_der_hand(hand, monkeypatch):
    monkeypatch.setattr(hand, "_move", lambda x, y: pytest.fail("bewegt"))
    hand.remember_mouse()
    hand.geht(40, 0.04)  # noch keine Hand, aber sie bewegt sich gerade
    assert not hand.taken_over()
    with pytest.raises(OSError):
        hand.move(900, 700)
    assert hand.taken_over()


# -- Der Auftrag geht weiter (werkzeuge) ------------------------------------------------------------------------------------
import attrappen as at  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.tools import errors, shared_mouse  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from test_sicherheit import KLICKE, TIPPE, werkzeuge_mit_hand  # noqa: E402
from test_sicherheit import wandert as _wandert  # noqa: E402


def wandert(hand, sekunden):
    hand.look()  # die Tastenschleife kennt die Stelle davor
    _wandert(hand, sekunden)

TASTE = at.ruf("key", True, text="Down")


@pytest.fixture
def schnell(monkeypatch):
    for name, s in (("MOUSE_REST_S", 0.15), ("MOUSE_WAIT_S", 0.4), ("MOUSE_PAUSE_S", 0.25), ("MOUSE_PATIENCE_S", 0.6), ("MOUSE_JUST_S", 0.1), ("MOUSE_REPLY_S", 0.1)):
        monkeypatch.setattr(shared_mouse, name, s)


def text(ergebnis):
    c = ergebnis["content"]
    return c if isinstance(c, str) else " ".join(t.get("text", "") for t in c)


def mit_bild(ergebnis):
    return isinstance(ergebnis["content"], list) and ergebnis["content"][-1]["type"] == "image"


def test_16_46_31_windows_antwortet_lange_und_derweil_bewegte_er_die_maus(schnell):
    """65 Sekunden brauchte Windows am 24.12. für eine Taste in Brave; nach 13 davon klickte er auf die Tafel. Danach galt noch die Stelle von davor, und eine Recherche nach 314 s war weg."""
    w, hand, h = werkzeuge_mit_hand()
    echt = h.target_in_focus

    def langsam():
        hand.place = (900, 900)
        hand.look()
        hand._moved_at -= 50  # das ist lange her, als die Antwort endlich da ist
        return echt()
    h.target_in_focus = langsam
    e = w.run_round([TASTE])[0]
    assert not e.get("is_error") and h.taten() == [("taste", "Down", 1)] and w.voice.said == []


def test_nennt_windows_danach_etwas_anderes_drueckt_er_nicht_blind(schnell):
    w, hand, h = werkzeuge_mit_hand()
    felder = iter([Target("brave.exe", "Seite", "Suche", "edit"), Target("brave.exe", "Seite", "Nachricht", "edit")])

    def langsam():
        hand.place = (hand.place[0] + 500, 900)
        hand.look()
        hand._moved_at -= 50
        return next(felder)
    h.target_in_focus = langsam
    e = w.run_round([TASTE])[0]
    assert not e.get("is_error") and "Noch nicht ausgeführt" in text(e) and mit_bild(e) and h.taten() == []


@pytest.mark.parametrize("art, ruf, getan", [("type_text", TIPPE, []), ("click", KLICKE, ["left_click"])])
def test_mitten_in_der_handlung_laesst_er_sofort_los_und_der_auftrag_geht_weiter(schnell, art, ruf, getan):
    w, hand, h = werkzeuge_mit_hand()
    echt = getattr(h, art)

    def zugriff(*a):
        wandert(hand, 0.2)
        hand.place = (hand.place[0] + 200, 900)
        return echt(*a)
    setattr(h, art, zugriff)
    a, b = w.run_round([ruf, at.ruf("key", True, text="Return")])
    assert [x[0] for x in h.taten()] == getan and not w.stop.is_set()  # nichts mehr danach, auch nicht das Enter aus derselben Antwort
    if art == "type_text":
        assert "griff der Nutzer selbst zu" in text(a) and mit_bild(a) and b["is_error"]
    else:
        assert text(a).startswith("OK") and "Noch nicht ausgeführt" in text(b) and mit_bild(b)
    setattr(h, art, echt)
    w._stuck = None  # die nächste Antwort von Claude
    assert not w.run_round([at.ruf("key", True, text="Return")])[0].get("is_error") and h.taten()[-1] == ("taste", "Return", 1)


def test_bewegt_er_sie_nur_geht_es_nach_kurzer_ruhe_ohne_umweg_weiter(schnell):
    w, hand, h = werkzeuge_mit_hand()
    wandert(hand, 0.1)
    hand.look()
    assert not w.run_round([TIPPE])[0].get("is_error") and h.taten() == [("tippe", "Welt")] and w.voice.said == []


def neue_antwort(w, ruf):
    w._stuck = None
    return w.run_round([ruf])[0]


def test_klickte_er_seit_dem_letzten_bild_selbst_sieht_claude_zuerst_neu_hin(schnell):
    """Bewegen ändert nichts am Bildschirm, ein Klick oder das Rad vielleicht schon, und zwar auch anderswo als am Ziel."""
    w, hand, h = werkzeuge_mit_hand()
    h.acted_ago = lambda: 0.02
    w._image_at = time.monotonic() - 1
    wandert(hand, 0.1)
    hand.look()
    assert "Noch nicht ausgeführt" in text(neue_antwort(w, KLICKE)) and h.taten() == [] and w.voice.said == []
    h.acted_ago = lambda: 50.0
    assert not neue_antwort(w, KLICKE).get("is_error") and len(h.taten()) == 1


def test_arbeitet_er_sichtlich_damit_macht_morph_zuerst_was_ohne_geht_und_meldet_sich_dann(schnell):
    w, hand, h = werkzeuge_mit_hand()
    wandert(hand, 1.4)
    hand.look()
    e = neue_antwort(w, KLICKE)
    assert "zuerst alles, was ohne Maus" in text(e) and w.voice.said == [] and h.taten() == []  # er drängt sich nicht vor
    assert not neue_antwort(w, at.ruf("fenster_liste")).get("is_error")
    e = neue_antwort(w, KLICKE)
    assert w.voice.said == [texts.T("maus.brauche")] and "Noch nicht ausgeführt" in text(e) and mit_bild(e) and h.taten() == []  # gewartet, und dann zuerst neu hinsehen
    assert not neue_antwort(w, KLICKE).get("is_error") and len(h.taten()) == 1 and w.outside_time() > 1.0  # seine Zeit, nicht die des Auftrags


def test_auch_nach_langem_warten_endet_nichts(schnell):
    w, hand, h = werkzeuge_mit_hand()
    wandert(hand, 3.5)
    hand.look()
    for _ in range(3):
        e = neue_antwort(w, KLICKE)
        assert "arbeitet gerade selbst mit Maus oder Tastatur" in text(e) and "gilt weiter" in text(e) and h.taten() == []
    assert w.voice.said == [texts.T("maus.brauche")]  # einmal, nicht jedes Mal


def test_auch_wer_tippt_oder_klickt_ohne_die_maus_zu_bewegen_arbeitet_damit(hand):
    hand.eingabe = 5000
    hand.look()
    assert hand.used_ago() > 1000
    hand.jetzt, hand.eingabe = hand.jetzt + 5, 9000
    assert hand.used_ago() < 0.1 and hand.acted_ago() < 0.1 and hand.moved_ago() > 1000
    hand.jetzt += 5
    windows._own_input = hand.eingabe = 14000  # das war Morph selbst
    hand.look()
    assert hand.used_ago() >= 5


def test_ohne_maus_stoert_ihn_nichts(schnell):
    """Lesen, warten, Helfer: Er darf sie bewegen, wie er will, und Morph sagt kein Wort."""
    w, hand, h = werkzeuge_mit_hand()
    w.brain.run_helpers = lambda auftrag, *a, **kw: (wandert(hand, 0.3), "gefunden")[1]
    for ruf in (at.ruf("schwarm", auftrag="Such etwas", teile=[{"titel": "Das", "auftrag": "Such das"}, {"titel": "Jenes", "auftrag": "Such jenes"}]), at.ruf("fenster_liste"), at.ruf("wait", True, duration=0.3)):
        assert not w.run_round([ruf])[0].get("is_error")
    assert w.voice.said == []


@pytest.mark.parametrize("wann", ["wartet", "tippt"])
def test_stopp_beendet_ihn_auch_waehrend_er_auf_die_maus_wartet_sofort(schnell, monkeypatch, wann):
    monkeypatch.setattr(shared_mouse, "MOUSE_WAIT_S", 5.0)
    w, hand, h = werkzeuge_mit_hand()
    if wann == "wartet":
        wandert(hand, 3.0)
        hand.look()
        threading.Timer(0.2, w.stop.set).start()
    else:
        h.type_text = lambda text, halt: (w.stop.set(), halt())
    t = time.monotonic()
    with pytest.raises(errors.Stopped) as e:
        w.run_round([TIPPE])
    assert not isinstance(e.value, errors.MouseTaken) and time.monotonic() - t < 0.6


def test_nach_einem_programmfehler_zaehlt_die_alte_stelle_nicht_mehr():
    w, hand, h = werkzeuge_mit_hand()
    h.type_text = lambda *a: 1 / 0
    with pytest.raises(ZeroDivisionError):
        w.run_round([TIPPE])
    hand.place = (900, 900)
    assert not w.run_round([at.ruf("fenster_liste")])[0].get("is_error") and hand.last_spot is None


# -- "Ich brauche sie noch fünf Minuten", "Warte mal", "Nein, die andere": im ganzen Programm ------------------------------------
from morph.language.mouse_talk import interpret  # noqa: E402
from test_alltag import bau, blasen, fertig  # noqa: E402,F401
from test_zuruf import arbeitet  # noqa: E402


@pytest.mark.parametrize("satz, was", [("Sorry, ich brauche sie noch für fünf Minuten", ("noch", 300)), ("Gleich", ("noch", 60)), ("Warte noch", ("noch", 120)), ("In zehn Minuten kannst du sie haben", ("noch", 600)),
                                       ("Noch nicht", ("noch", 120)), ("Jetzt darfst du", ("frei", 0)), ("Nein, du hast die Maus, du darfst weitermachen", ("frei", 0)), ("I still need it for two minutes", ("noch", 120)),
                                       ("Go ahead", ("frei", 0)), ("Warte, nimm lieber das andere Bild", None), ("Schick Lea in fünf Minuten eine Mail", None)])
def test_was_ein_satz_ueber_die_maus_sagt(satz, was):
    assert interpret(satz, True) == was


def test_wer_die_maus_hat_ohne_thema_nur_wenn_er_sie_nennt():
    assert interpret("Gleich", False) is None and interpret("Ich brauche die Maus noch kurz", False) == ("noch", 60)


def test_er_braucht_sie_noch_und_gibt_sie_dann_frei(schnell):
    w, hand, h = werkzeuge_mit_hand()
    assert "ohne Maus" in text(w.run_round([at.ruf("maus", seine=True, minuten=5)])[0])
    assert "noch rund 5 Minuten" in text(neue_antwort(w, KLICKE)) and not neue_antwort(w, at.ruf("fenster_liste")).get("is_error")
    threading.Timer(0.2, w.mouse_is_free).start()
    assert h.taten() == []
    e = neue_antwort(w, KLICKE)  # wartet, bis er sie freigibt
    assert "Noch nicht ausgeführt" in text(e) and mit_bild(e)
    assert not neue_antwort(w, KLICKE).get("is_error") and len(h.taten()) == 1


@pytest.mark.parametrize("satz", ["Warte mal", "Einen Moment", "Hold on"])
def test_warte_mal_haelt_nur_an_und_weiter_macht_weiter(bau, satz):  # noqa: F811
    d, ende = arbeitet(bau)
    d.take_sentence(satz, True)
    assert not d.stop.is_set() and d.tools._waits_entirely and blasen(d).endswith("Ich warte.") and d.is_busy()
    d.take_sentence("Okay, mach weiter", True)
    assert not d.tools._waits_entirely and not d.tools._their_time() and not d.stop.is_set() and d.everyday.noted == []
    d.take_sentence("Stopp", True)
    assert d.stop.is_set()
    ende.set()


def test_waehrend_warte_mal_geschieht_nichts_am_pc(schnell):
    w, hand, h = werkzeuge_mit_hand()
    w.mouse_is_theirs(1e9, entirely=True)
    threading.Timer(0.2, w.mouse_is_free).start()
    e = w.run_round([at.ruf("oeffne", name="Word")])[0]
    assert "liess Sie kurz warten" in text(e) and h.taten() == []
    assert not neue_antwort(w, at.ruf("oeffne", name="Word")).get("is_error") and h.taten() == [("oeffne", "Word")]


def test_nein_die_andere_berichtigt_ihn_und_der_auftrag_geht_weiter(bau):  # noqa: F811
    """Dreimal am 23. und 24.12. begann er dafür ganz von vorn. Jetzt führt er nichts mehr aus, bis Claude den Satz kennt."""
    d, ende = arbeitet(bau)
    d.tools.user.interjection_waits, d.tools.first_tool = d.everyday.interjection_waits, "webseite"
    d.take_sentence("Morph, nein, nimm die andere", False)
    assert not d.stop.is_set()
    e = d.tools.run_round([at.ruf("oeffne", name="Word")])[0]
    assert e["is_error"] and "berichtigt" in e["content"] and "«nein, nimm die andere»" in e["content"] and d.hands.taten() == []
    d.tools._stuck = None
    assert not d.tools.run_round([at.ruf("oeffne", name="Word")])[0].get("is_error")
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []  # nicht noch einmal als neuer Auftrag


def test_eine_berichtigung_haelt_ihn_mitten_im_tippen_an(schnell):
    w, hand, h = werkzeuge_mit_hand()
    echt = h.type_text

    def tippe(t, halt):
        w.user.interjection_waits, w.user.interjections = lambda: True, lambda: ["Der Nutzer sagt gerade: «Nein, auf Englisch»."]
        w.corrected()
        return echt(t, halt)
    h.type_text = tippe
    e = w.run_round([TIPPE])[0]
    assert "mittendrin angehalten" in text(e) and "Nein, auf Englisch" in text(e) and h.taten() == [] and not w.stop.is_set()


def test_denkt_oder_liest_er_nur_haelt_ihn_auch_eine_berichtigung_nicht_an():
    """halt fragt auch Claudes Strom (api_brain.py) und wer ein Paper liest: Dort gilt nur ein Stopp."""
    w, hand, h = werkzeuge_mit_hand()
    w.user.interjection_waits = lambda: True
    w.corrected()
    w.mouse_is_theirs(300)
    w.raise_if_interrupted()
    w.stop.set()
    with pytest.raises(errors.Stopped):
        w.raise_if_interrupted()


def test_auf_seine_ansage_genuegt_moment_noch_ohne_seinen_namen(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.tools.speech.announce_mouse = d.everyday.ask_on_the_side
    d.tools._say_mouse_needed()
    d.everyday.voice_done()
    assert d.voice.said == [texts.T("maus.brauche")] and texts.T("maus.brauche") in blasen(d)
    d._awake_until = time.monotonic() + 5
    d.take_sentence("Moment noch", False)
    assert 0 < d.tools._their_time() <= 60 and not d.stop.is_set() and d.everyday.noted == []
    d._awake_until = time.monotonic() + 5
    d.take_sentence("Jetzt darfst du", False)
    assert not d.tools._their_time()
    ende.set()
