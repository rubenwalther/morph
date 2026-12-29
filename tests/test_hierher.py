""""Move here", "Komm zur Maus", "Bleib hier": Es ging an Claude, der zur Maus zeigte, und die Figur ging danach zurück. Das ist das Gegenstück zu
"Geh weg": Er kommt sofort auf den Bildschirm mit der Maus, in deren Nähe, und bleibt dort, bis man ihm etwas anderes sagt, auch wenn anderswo gearbeitet wird."""
import time

import pytest

import attrappen as at
from morph.common import texts
from morph.safety.gatekeeper import Target
from morph.language.understanding import understand
from test_alltag import bau as buero  # noqa: F401
from test_alltag import fertig, sagen
from test_bildschirme import UNTEN, an_der_karte, maus, zwei  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_schirme import TABELLE, liegt, orte

HIER = ["Move here", "Come over here", "Move to my mouse", "Komm hierher", "Komm zur Maus", "Stay here", "Bleib hier", "Move over here", "Come here", "Komm her", "Komm mal bitte her", "Komm zu mir", "Komm rüber", "Come to me",
        "Morph, move here.", "Can you move here please?", "Could you come over here?", "Kannst du hierher kommen?", "Kannst du bitte zur Maus kommen", "Geh zu meiner Maus", "Komm zum Mauszeiger", "Komm dahin, wo meine Maus ist", "Move to where my mouse is",
        "Move next to my mouse", "Go to my mouse", "Move over to my mouse", "Come back here", "Get back here", "Get over here", "Move yourself over here", "Beweg dich hierher", "Bleib bitte hier", "Bleib hier stehen", "Bleib bei mir", "Bleib auf diesem Bildschirm",
        "Stay right here", "Stay on this screen", "Stay with me", "Stay by my mouse", "Come over here and stay here", "Komm hierher und bleib da", "Du kannst hier bleiben", "You can stay here", "Move to this screen", "Move your ass over here"]
# meint etwas anderes: ein Fenster, die Tafel, eine Stelle im Text, einen Auftrag
ANDERS = ["Move this here", "Move the window here", "Move it here", "Move the board here", "Tafel hierher", "Schieb das Fenster hierher", "Komm zum Punkt", "Go here", "Click here", "Jump to the cursor", "Stay", "Stay focused", "Bleib dran", "Bleib auf dieser Seite",
          "Come here and open Spotify", "Move here the file", "Bleib hier auf der Seite und lies vor", "Move over", "Geh weg", "Komm zurück", "Come back", "Move the mouse here", "Move my mouse here", "Leg es hierher"]


@pytest.fixture
def d(d_zwei):  # noqa: F811
    yield d_zwei
    texts.set_language("de")


def flug(d):
    """Wohin er zuletzt flog, in echten Pixeln."""
    return [(p["x"], p["y"]) for p in d.stage.post if p["art"] == "flieg"][-1]


def platz(d):
    return [p["wo"] for p in d.stage.post if p["art"] == "platz"][-1]


@pytest.mark.parametrize("satz", HIER)
def test_so_sagt_man_es(satz):
    b = understand(satz, lambda n: n == "spotify", ("morph", "morph"))
    assert (b.kind, b.parts) == ("abseits", ("hier",))


@pytest.mark.parametrize("satz", ANDERS)
def test_das_meint_etwas_anderes(satz):
    b = understand(satz, lambda n: n == "spotify", ("morph", "morph"))
    assert (b.kind, b.parts) != ("abseits", ("hier",))


@pytest.mark.parametrize("satz", ["Move here", "Komm zur Maus", "Bleib hier"])
def test_er_kommt_sofort_zur_maus_und_ohne_claude(d, satz):
    assert liegt(d) == 0
    maus(d, 1700, -600)
    sagen(d, satz)
    assert liegt(d) == 960 and d.claude.auftraege == [] and d.voice.said == []
    (x, y), wo = flug(d), platz(d)
    assert max(abs(x - 1700), abs(y + 600)) < 200  # in ihrer Nähe
    assert abs(960 + wo[0] * 1920 - 1700) < 200 and abs(-1080 + wo[1] * 1080 + 600) < 200 and (wo[0] * 1920 + 960, wo[1] * 1080 - 1080) != (1700, -600)  # und dort ruht er, daneben, nicht darauf


def test_und_bleibt_dort_auch_wenn_anderswo_gearbeitet_wird(d):
    maus(d, 1700, -600)
    sagen(d, "Move here")
    maus(d, 500, 500)
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Klick da drauf")
    assert ("left_click", 50, 50, "") in d.hands.taten() and liegt(d) == 960
    for satz in ("Öffne den Bericht", "Schreib das fertig"):
        sagen(d, satz)
        assert liegt(d) == 960 and d.tools.view.top == 0
    assert d.voice.said == [] or not any("Bildschirm" in s for s in d.voice.said)


def test_auch_wenn_der_arbeitsbildschirm_fest_ist(d):
    """So stand es beim Nutzer: [augen] bildschirm = "haupt"."""
    d.eyes.fixed_screen = lambda: 0
    d.eyes.follow_pointer = lambda: setattr(d.eyes, "number", 0)
    maus(d, 1700, -600)
    sagen(d, "Move here", "Öffne den Bericht")
    assert liegt(d) == 960 and d.tools.view.top == 0


def test_beim_namen_gerufen_bleibt_er_wo_er_ist(d):
    """"Geh weg" endet, wenn man ihn ruft. Wen man hergeholt hat, der bleibt: Sonst holte ihn jeder Satz mit seinem Namen wieder zur Maus."""
    maus(d, 1700, -600)
    sagen(d, "Komm hierher")
    maus(d, 500, 500)
    for taste in (False, True):
        sagen(d, "Morph", taste=taste)
        assert liegt(d) == 960
    sagen(d, "Öffne den Bericht")
    assert liegt(d) == 960


@pytest.mark.parametrize("satz, wo", [("Geh weg", 960), ("Komm zurück", 0), ("Geh auf den unteren Bildschirm", 0), ("Komm hierher", 0), ("Arbeite auf dem unteren Bildschirm", 0)])
def test_bis_man_etwas_anderes_sagt(d, satz, wo):
    if satz != "Geh weg":  # von oben herunter, sonst von unten hinauf
        maus(d, 1700, -600)
    sagen(d, "Move here")
    maus(d, 500, 500)
    sagen(d, satz)
    assert liegt(d) == wo


def test_danach_wohnt_er_wieder_wo_man_ihn_hinzog(d, monkeypatch, tmp_path):
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    d.tools.figure.usual_spot = d.controls._remembered  # wie im Hauptprogramm
    d.controls._placed({"wo": [.25, .75]})
    maus(d, 1700, -600)
    sagen(d, "Move here")
    assert platz(d) != [.25, .75] and d.controls._remembered() == [.25, .75]  # gilt nur, solange er hier bleiben soll
    sagen(d, "Komm zurück")
    assert platz(d) == [.25, .75]


def test_mit_nur_einem_bildschirm_kommt_er_auch_und_macht_sich_nicht_klein(d):
    d.eyes.schirme, d.hands.monitore_liste = [UNTEN], d.hands.monitore_liste[:1]
    maus(d, 1000, 300)
    sagen(d, "Come over here")
    assert not d.tools._is_small and {"art": "abseits", "an": True} not in d.stage.post and abs(flug(d)[0] - 1000) < 200
    sagen(d, "Geh weg")
    assert d.tools._is_small
    sagen(d, "Komm hierher")
    assert not d.tools._is_small and [p for p in d.stage.post if p["art"] == "abseits"][-1] == {"art": "abseits", "an": False}


def test_am_rand_kommt_er_auf_die_seite_mit_platz(d):
    maus(d, 1910, 1070)
    sagen(d, "Move here")
    fx, fy = platz(d)
    assert 1700 < fx * 1920 < 1900 and 900 < fy * 1080 < 1060  # links über ihr


def test_eine_karte_steht_dort_wo_gearbeitet_wird_und_danach_ist_er_wieder_hier(d):
    maus(d, 1700, -600)
    sagen(d, "Move here")
    maus(d, 500, 500)
    wo = []
    d.approval_card.ask = lambda *a, **kw: (wo.append(liegt(d)), True)[1]
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Mach das fertig")
    assert wo == [0] and liegt(d) == 960


@pytest.mark.parametrize("wie", ["wartet", "zaehlt"])
def test_steht_schon_eine_karte_da_kommt_sie_mit_und_wartet(d, wie):
    """Der Satz käme sonst als Änderungswunsch zum Entwurf bei Claude an. Er sagt nichts zur Karte: Sie steht jetzt, wo die Maus ist, und läuft dort nicht ab."""
    an_der_karte(d, wie)
    maus(d, 1700, -600)
    d.take_sentence("Morph, komm hierher", wie == "wartet")
    time.sleep(.2)
    assert d.approval_card.open and not d.approval_card.counting and liegt(d) == 960 and not [t for t in d.hands.taten() if t[0] == "left_click"]
    d.stop.set()
    fertig(d)
    assert liegt(d) == 960


def test_steht_eine_tafel_da_kommt_sie_mit(d):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Teile"}, TABELLE]))]
    sagen(d, "Zeichne mir die Teile auf")
    maus(d, 1700, -600)
    sagen(d, "Move here")
    assert orte(d.tools) == {(960, -1080)} and liegt(d) == 960


def test_mitten_in_der_arbeit_kommt_er_und_arbeitet_weiter(d):
    import threading
    d.claude.warte = threading.Event()
    d.take_sentence("Räum meine Mails auf", True)
    ende = time.monotonic() + 3
    while not d.claude.auftraege and time.monotonic() < ende:
        time.sleep(.01)
    maus(d, 1700, -600)
    d.take_sentence("Move here", True)
    assert liegt(d) == 960 and not d.stop.is_set() and d.is_busy() and not d.everyday.noted
    d.claude.warte.set()
    fertig(d)
    assert liegt(d) == 960


def test_ein_video_holt_ihn_nicht(d):
    d.config["ohr"]["modus"] = "immer"
    maus(d, 1700, -600)
    d.take_sentence("Come here", False)
    assert liegt(d) == 0 and d.tools._away is None
