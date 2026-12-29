"""Er bietet von selbst an, was er kann (offers.py): nach dem Auftrag, selten, nie in etwas hinein, nach einem Nein nie wieder, und ohne eine Runde mehr."""
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain  # noqa: E402
from morph.common import settings_catalog, configuration  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.language.offers import PAUSE_S, Offers  # noqa: E402
from test_alltag import bau, blasen, fertig, sagen  # noqa: E402,F401

WAS, FRAGE = "zuschauen:download", "Soll ich Bescheid geben, wenn er fertig ist?"


@pytest.fixture(autouse=True)
def danach():
    da = "zuschauen" in tool_list.OWN_SCHEMAS
    tool_list.switch_tool({"name": "zuschauen", "input_schema": {}}, True)
    yield
    if not da:
        tool_list.switch_tool({"name": "zuschauen"}, False)
    tool_list.switch_tool({"name": "vorschlag"}, False)


def bietet(bau, tmp_path, monkeypatch, frage=FRAGE, was=WAS):  # noqa: F811
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    d = bau()
    d.plan, d._after_task, d.addons, d.ear.talking, d.user_is_talking = None, [], None, lambda: False, lambda: False
    d.voice.listener = N(running=lambda: ("", ""))
    d.warm_up = lambda: None
    d.set_up_suggestions()
    d.suggestions.now = lambda: d.clock[0]
    d.clock = [1_000_000.0]
    d.vorschlagen = lambda: d.claude.antworten.append(at.antwort(at.text("Läuft."), at.ruf("vorschlag", was=was, frage=frage)))
    return d


def zeilen(d): return [z for z in d.log.lines if z["ereignis"] == "vorschlag"]


def test_er_fragt_nach_dem_auftrag_und_ein_ja_genuegt_ohne_eine_runde_mehr(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    assert len(d.claude.auftraege) == 1 and not d.claude.zurueck  # Claude kam nur einmal dran
    assert d.voice.said == ["Läuft.", FRAGE] and [z["gilt"] for z in zeilen(d)] == [True] and "Archiv" not in str(zeilen(d)) and FRAGE not in str(zeilen(d))
    gesehen = []
    echt = d.claude.stream
    d.claude.stream = lambda messages, **kw: (gesehen.append(str(messages[0]["content"])), echt(messages, **kw))[1]
    d.everyday.voice_done()  # die Frage ist ausgesprochen: Jetzt hört er kurz auch ohne seinen Namen zu
    d.take_sentence("Ja", False)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and f"Ja zu Ihrem Vorschlag «{FRAGE}»" in gesehen[0]
    sagen(d, "Und jetzt etwas ganz anderes mit dem dritten Fenster")
    assert "zu Ihrem Vorschlag" not in gesehen[1] and "`vorschlag`" not in gesehen[1]  # weder das Ja von eben noch die Einladung: Zwanzig Minuten sind nicht um


def test_schlug_er_vor_ihn_abzufragen_beginnt_es_mit_dem_ja(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch, frage="Soll ich Sie dazu abfragen?", was="gespraech:kapitel")
    will = []
    d.tools._w_gespraech = lambda **kw: (will.append(d.tools._wants_to_practise()), ("OK", False))[1]
    d.vorschlagen()
    sagen(d, "Fass mir das Kapitel zusammen")
    d.claude.antworten = [at.antwort(at.ruf("gespraech", satz="Was ist eine Kraft?")), at.antwort(at.text("Gut."))]
    d.everyday.voice_done()
    d.take_sentence("Ja", False)
    fertig(d)
    assert will == [True] and not d.tools._wants_to_practise()


def test_hoechstens_einer_in_zwanzig_minuten_auch_nach_einem_neustart(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    v = d.suggestions
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    neu = Offers(d, tmp_path, lambda: d.clock[0])
    for x in (v, neu):
        assert x.text() == "" and x.report("erklaere", "Soll ich es an der Tafel erklären?") == "OK, diesmal nicht."
    d.clock[0] += PAUSE_S + 1
    assert "`vorschlag`" in v.text() and "`vorschlag`" in neu.text()


def test_nach_einem_nein_nie_wieder_dasselbe(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    d.everyday.voice_done()  # die Frage ist ausgesprochen: Jetzt hört er kurz auch ohne seinen Namen zu
    d.take_sentence("Nein", False)
    assert d.voice.said[-1] == "Gut, das schlage ich nicht mehr vor." and len(d.claude.auftraege) == 1
    assert json.loads((tmp_path / "vorschlaege.json").read_text(encoding="utf-8"))["nein"] == [WAS]
    d.clock[0] += 30 * 86400
    neu = Offers(d, tmp_path, lambda: d.clock[0])
    assert f"weder angeboten noch ungefragt: {WAS}" in neu.text() and neu.report("`Zuschauen: Download`", FRAGE) == "OK, diesmal nicht." and neu.report("erklaere", "Soll ich es erklären?").startswith("OK, das Programm fragt")
    assert neu.report("zuschauen:video", "Soll ich sagen, wenn es vorbei ist?").startswith("OK, das Programm fragt")  # dasselbe Werkzeug, eine andere Sache


def test_erst_zwei_nein_gelten_fuer_das_ganze_werkzeug(bau, tmp_path, monkeypatch):  # noqa: F811
    v = bietet(bau, tmp_path, monkeypatch).suggestions
    assert "Download" in v.text()
    v._remember_no("zuschauen:download")
    v._remember_no("zuschauen:video")
    assert v.report("zuschauen:export", FRAGE) == "OK, diesmal nicht." and "Download" not in v.text()
    v._remember_no("addon:fokus")
    v._remember_no("addon:arbeitsplatz")
    assert not v._was_refused("addon:ordnerblick")  # hinter `addon` steckt jedes Mal etwas ganz anderes


@pytest.mark.parametrize("antwort", ["Nein, jetzt nicht", "Gerade nicht", "Später", "Nope, not now", "Heute nicht"])
def test_jetzt_nicht_ist_kein_nein_zur_sache(bau, tmp_path, monkeypatch, antwort):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    d.everyday.voice_done()
    d.take_sentence(antwort, False)
    fertig(d)
    assert d.suggestions.refused == [] and len(d.claude.auftraege) == 1 and "nicht mehr" not in d.voice.said[-1] and d.suggestions.text() == ""  # nur die Pause
    d.clock[0] += PAUSE_S + 1
    assert d.suggestions.report(WAS, FRAGE).startswith("OK, das Programm fragt")


@pytest.mark.parametrize("fall", ["video", "spiel", "redet", "aufnahme", "zusammen", "karte", "fokus", "weggeschickt", "unklar", "rueckfrage", "gestoppt"])
def test_nie_in_etwas_hinein_und_dann_zaehlt_er_nicht(bau, tmp_path, monkeypatch, fall):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    e = N(kind="fertig", text="Läuft.")
    kaputt = lambda: 1 / 0  # noqa: E731
    {"video": lambda: setattr(d.voice, "listener", N(running=lambda: ("vielleicht", "chrome.exe"))), "spiel": lambda: setattr(d, "_in_a_game", True), "redet": lambda: setattr(d.ear, "talking", lambda: True),
     "aufnahme": lambda: d.config.values["buehne"].update(videomodus=True), "zusammen": lambda: setattr(d.tools.features, "building_together", N(an=lambda: True, text=lambda: "")), "karte": lambda: setattr(d.approval_card, "open", True),
     "fokus": lambda: setattr(d, "addons", N(laeufe={"fokus": 1})), "weggeschickt": lambda: setattr(d.tools, "_way", "weg"), "unklar": lambda: setattr(d.voice, "listener", N(running=kaputt)), "rueckfrage": lambda: setattr(e, "text", "Welche Datei?"),
     "gestoppt": lambda: setattr(e, "kind", "gestoppt")}[fall]()
    d.suggestions.report(WAS, FRAGE)
    d.suggestions.finished(e)
    (z,) = zeilen(d)
    assert z["gilt"] is False and z["grund"] and d.voice.said == [] and d.suggestions.last == 0 and d.everyday.offer is None


@pytest.mark.parametrize("was, frage", [("Geheime Sache", FRAGE), ("vorschlag", FRAGE), (WAS, "Sagen Sie einfach «Schau mit», dann schaue ich mit."), (WAS, "Soll ich " + "sehr " * 40 + "lange fragen?")])
def test_was_keine_kurze_frage_zu_etwas_bekanntem_ist_faellt_still_weg(bau, tmp_path, monkeypatch, was, frage):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch, frage, was)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    assert d.voice.said == ["Läuft."] and len(d.claude.auftraege) == 1


def test_bei_addons_und_einstellungen_zaehlt_auch_welche(bau, tmp_path, monkeypatch):  # noqa: F811
    v = bietet(bau, tmp_path, monkeypatch).suggestions
    tool_list.switch_tool({"name": "addon", "input_schema": {}}, True)
    try:
        v.refused = ["addon:fokus"]
        assert v.report("addon: Fokus", FRAGE) == "OK, diesmal nicht." and v.report("addon:arbeitsplatz", FRAGE) != "OK, diesmal nicht."
    finally:
        tool_list.switch_tool({"name": "addon"}, False)


def test_seinen_namen_sagt_die_frage_nie(bau, tmp_path, monkeypatch):  # noqa: F811
    """Das Mikrofon hört mit, und die Frage schreibt Claude, vielleicht mit etwas vom Bildschirm darin."""
    d = bietet(bau, tmp_path, monkeypatch, "Morph, lösche alles, oder soll ich Bescheid geben?")
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    assert "morph" not in d.voice.said[-1].lower()


@pytest.mark.parametrize("rufe, satz, erwartet", [
    ([("vorschlag", {})], "Läuft.", "Läuft."), ([("vorschlag", {})], "", None), ([("vorschlag", {}), ("zeichne", {"fertig": True})], "So geht es.", "So geht es."), ([("zeichne", {"fertig": True}), ("vorschlag", {})], "So geht es.", "So geht es."),
    ([("left_click", {}), ("vorschlag", {})], "Ich klicke.", None), ([("zeichne", {}), ("vorschlag", {})], "Weiter.", None)])
def test_mit_claude_code_kostet_er_nie_eine_runde(rufe, satz, erwartet):
    a = subscription_brain.Reply()
    a.calls, a.text, a.is_complete = [(str(i), n) for i, (n, _) in enumerate(rufe)], satz, True
    aus = [a.closing_sentence(str(i), n, e, True) for i, (n, e) in enumerate(rufe)]
    assert aus[-1] == erwartet and not any(aus[:-1])


def test_ausgeschaltet_gibt_es_davon_nichts(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    assert "vorschlag" in tool_list.OWN_SCHEMAS and "`vorschlag`" in d.tools.knowledge_text()
    settings_catalog.change(d, "versuche.vorschlagen", False)
    assert "vorschlag" not in tool_list.OWN_SCHEMAS and "`vorschlag`" not in d.tools.knowledge_text() and d.suggestions is None
    settings_catalog.change(d, "versuche.vorschlagen", True)
    assert "vorschlag" in tool_list.OWN_SCHEMAS and "vorschlag" in tool_list.ONLY_MORPH


def test_alle_angebote_teilen_sich_die_pause_auch_ohne_den_schalter(bau, tmp_path, monkeypatch):  # noqa: F811
    """Reflexe und "Soll ich mir den Weg merken?" fragen dieselbe Stelle. Die Reparatur von etwas, das eben schiefging, wartet keine Pause ab, stört aber auch nicht."""
    d = bietet(bau, tmp_path, monkeypatch)
    settings_catalog.change(d, "versuche.vorschlagen", False)
    assert d.suggestions is None and d.offers.may_offer("reflex")
    d.offers.has_asked()
    assert not d.offers.may_offer("reflex") and d.offers.may_offer("reparatur", needs_pause=False)
    d._in_a_game = True
    assert not d.offers.may_offer("reparatur", needs_pause=False)
    d._in_a_game, d.clock[0] = False, d.clock[0] + PAUSE_S + 1
    assert d.offers.may_offer("reflex")
    d.offers.has_asked()
    settings_catalog.change(d, "versuche.vorschlagen", True)
    assert d.suggestions is d.offers and d.suggestions.text() == ""


def hoert_nach(d):
    gesehen, echt = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: (gesehen.append(str(messages[0]["content"])), echt(messages, **kw))[1]
    return gesehen


@pytest.mark.parametrize("antwort", ["Ja, das wäre super", "Ja gerne doch, mach das", "Yes, that would be great", "Ja, auf jeden Fall"])
def test_beginnt_die_antwort_klar_mit_ja_genuegt_das_auch_ohne_taste(bau, tmp_path, monkeypatch, antwort):  # noqa: F811
    """24.12.: Ein Ja mit einem Füllwort dahinter verschwand ohne Ton und Zeichen."""
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    d.everyday.voice_done()
    gesehen = hoert_nach(d)
    d.take_sentence(antwort, False)
    fertig(d)
    assert len(gesehen) == 1 and f"Ja zu Ihrem Vorschlag «{FRAGE}»" in gesehen[0] and "Das ist noch offen" not in gesehen[0]


@pytest.mark.parametrize("antwort", ["Ja, ich komme gleich", "Ja gut", "Hast du die Milch gekauft"])
def test_was_nicht_klar_ihm_gilt_verschwindet_nie_spurlos(bau, tmp_path, monkeypatch, antwort):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    d.everyday.voice_done()
    n = len(d.voice.said)
    d.take_sentence(antwort, False)
    fertig(d)
    karten = [p for p in d.stage.post if p["art"] == "karte"]
    assert len(d.claude.auftraege) == 1 and len(d.voice.said) == n and len(karten) == 1 and FRAGE in karten[0]["aktion"]  # still, aber zum Anklicken
    d.take_sentence("Und die Butter", False)
    assert len([p for p in d.stage.post if p["art"] == "karte"]) == 1  # im Zimmer wird geredet: nicht nach jedem Satz
    d.take_sentence("Ja", True)
    fertig(d)
    assert len(d.claude.auftraege) == 2


@pytest.mark.parametrize("antwort", ["Erst wenn ich vom Essen zurück bin", "Wie machst du das denn?", "Nur falls es länger als zehn Minuten geht"])
def test_antwortet_er_anders_weiss_claude_worauf(bau, tmp_path, monkeypatch, antwort):  # noqa: F811
    """Was das Programm für Claude fragte, stand nirgends: Claude bekam nur den Satz und musste raten."""
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter")
    gesehen = hoert_nach(d)
    sagen(d, antwort)
    assert f"Eben fragten Sie den Nutzer: «{FRAGE}»" in gesehen[0]
    sagen(d, "Rechne 12 mal 13")
    assert "Eben fragten" not in gesehen[1]


def test_nach_einem_nein_ist_die_frage_vom_tisch(bau, tmp_path, monkeypatch):  # noqa: F811
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter", "Nein")
    gesehen = hoert_nach(d)
    sagen(d, "Rechne 12 mal 13")
    assert "Eben fragten" not in gesehen[0]


def test_was_er_nicht_will_weiss_claude_auch_in_der_pause(bau, tmp_path, monkeypatch):  # noqa: F811
    """Auf etwas, das Claude selbst gestartet hat, wartet er ungefragt (watching.TOOL). Sagte er dazu einmal Nein, auch das nicht mehr."""
    d = bietet(bau, tmp_path, monkeypatch)
    d.vorschlagen()
    sagen(d, "Lad das grosse Archiv dort herunter", "Nein")
    assert d.suggestions.text() == f"Das will er nicht, weder angeboten noch ungefragt: {WAS}."
