"""des Nutzers Nachmittag vom 24.12.2026: vierzehn Karten "Helfer 2: Seite öffnen", lange Ansagen, 13 bis 26 Sekunden, bis ein Fenster stand, und "die Helfer wurden nicht rechtzeitig fertig". Sie waren fertig:
Claude Code hörte nach genau 60 Sekunden auf, auf das Werkzeug zu warten."""
import datetime
import threading

import pytest

import attrappen as at
import test_schwarm as ts
from morph.brain import subscription_brain
from morph.helpers import swarm as sw
from morph.brain.tool_service import ToolService
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, check
from morph.self_checks.memory_watch import Measured
from morph.tools.tool_list import OWN_TOOLS

R = ts.R


def oeffnet(url, helfer=True): return check("webseite", {"url": url, **({"helfer": True} if helfer else {})}, Target(), R)


# -- Seiten öffnen, ohne zu fragen --------------------------------------------------------------------------------------------------------------------
# So sahen die Adressen aus, vor denen er stand (die Rechner aus dem Protokoll)
@pytest.mark.parametrize("url", ["https://techcrunch.com/2026/12/18/skydive-tempo/?utm_source=x", "https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool#best-practices", "https://community.openai.com/t/tempo/1234567?page=2",
                                 "https://www.bing.com/search?q=skydive+speed&form=QBLH", "https://aibenchmarkradar.com/list?sort=score&order=desc", "https://blog.example/a1b2c3d4e5f6a7b8c9d0e1f2a3b4"])
def test_ein_helfer_oeffnet_gewoehnliche_adressen_ohne_karte(url):
    assert oeffnet(url).kind == ALLOWED


@pytest.mark.parametrize("url, soll", [
    ("https://x.example/" + "a" * 201, ASK), ("https://x.example/?d=" + "a" * 300, ASK),  # auffällig lang
    ("https://x.example/unsubscribe?u=1", ASK), ("https://x.example/konto/bestellen?id=3", ASK), ("https://x.example/w?action=delete&id=1", ASK), ("https://x.example/?add-to-cart=5", ASK), ("https://x.example/login?u=a", ASK),
    ("https://x.example/setup.exe", ASK), ("https://x.example/?m=anna%40beispiel.ch", ASK), ("https://x.example/?k=4111111111111111", ASK),
    ("http://localhost:3000/", FORBIDDEN), ("http://192.168.1.1/x?y=1", FORBIDDEN), ("http://router.lan/", FORBIDDEN), ("https://paypal.com/x?y=1", FORBIDDEN), ("https://a:b@x.example/", FORBIDDEN), ("file:///C:/x", FORBIDDEN)])
def test_was_bei_einem_helfer_bleibt(url, soll):
    assert oeffnet(url).kind == soll


@pytest.mark.parametrize("url, soll", [
    ("https://venturebeat.com/ai/openai-launches-skydive-a-computer-use-agent-that-is-much-faster-than-before/", ALLOWED), ("https://www.bing.com/search?q=skydive", ALLOWED), ("https://www.ecosia.org/search?q=skydive", ALLOWED),
    ("https://www.bing.com/ck/a?u=a1aHR0cHM", ASK), ("https://bing.com.boese.example/search?q=x", ASK), ("https://x.example/" + "wort-" * 24, ASK), ("https://x.example/Wm9Xa1b2/" + "Zq7" * 20, ASK),
    ("https://x.example/?q=mein+test+war+positiv", ASK), ("https://x.example/a#b", ASK)])
def test_der_haupt_claude_oeffnet_lange_ueberschriften_und_suchen_aber_keine_zusaetze(url, soll):
    """Er sieht den Bildschirm. Darum bleibt bei ihm jede Karte bei Zusätzen auf fremden Seiten."""
    assert oeffnet(url, helfer=False).kind == soll


# -- Claude wartet, bis die Helfer fertig sind ----------------------------------------------------------------------------------------------------------
def test_claude_code_gibt_ein_werkzeug_nicht_nach_einer_minute_auf():
    d = ToolService(None, None, own_tools=[], execute=lambda n, a: ("", False), name="x")
    try:
        assert d.client_config()["mcpServers"]["x"]["timeout"] >= 1_800_000 and int(subscription_brain.environment()["MCP_TOOL_TIMEOUT"]) >= 1_800_000
    finally:
        d.close()


# -- Aufgeteilt von Claude, mehr Teile als Plätze, Fenster zu ----------------------------------------------------------------------------------------------
class Haus(ts.Haus):
    def __init__(self):
        super().__init__()
        self.geschlossen, self.zugleich, self.hoechstens, self.sperre = [], set(), 0, threading.Lock()

    def open_window(self, nr, platz, stopp, marke=""):
        with self.sperre:
            self.zugleich.add(nr)
            self.hoechstens = max(self.hoechstens, len(self.zugleich))
        return super().open_window(nr, platz, stopp, marke)

    def _close(self, nr):
        with self.sperre:
            self.zugleich.discard(nr)
            self.geschlossen.append(nr)


def baue(tmp_path, monkeypatch, frei=30.0, fragen=lambda *a, **kw: True, **einstellung):
    monkeypatch.setattr(sw, "measure", lambda: Measured(frei, 32))
    gerufen = []

    def regie(kw):
        gerufen.append(kw["system"][0]["text"][:40])
        return at.antwort(at.ruf("fertig", ergebnis="gefunden"))
    haus, gesagt = Haus(), []
    l = ts.leiter(tmp_path, ts.Klient(regie), haus=haus, einstellung=einstellung)
    l.announcement, l.ask, l._schirm = gesagt.append, fragen, None
    return l, haus, gesagt, gerufen


def teile(n): return [sw.Part(f"Teil {i}", f"Such {i}") for i in range(1, n + 1)]


def test_mit_teilen_kein_zerlegen_und_keine_zusammenfassung(tmp_path, monkeypatch):
    l, haus, _, gerufen = baue(tmp_path, monkeypatch)
    e = l.run("Vergleiche", parts=teile(3), with_summary=False)
    assert e.kind == "fertig" and len(e.parts) == 3 and set(gerufen) == {sw.HELPER_SYSTEM[:40]}
    text = e.for_claude()
    assert "Zusammenfassung zum Vorlesen" not in text and text.count("gefunden") == 3 and "Die Helferfenster sind zu." in text


def test_sechs_teile_auf_zwei_plaetzen_kommen_nacheinander_dran(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch, max_helfer=2)
    e = l.run("Vergleiche", parts=teile(6), with_summary=False)
    assert [x.number for x in e.parts] == [1, 2, 3, 4, 5, 6] and all(x.kind == "fertig" for x in e.parts) and haus.hoechstens <= 2 and sorted(haus.geschlossen) == [1, 2, 3, 4, 5, 6]


def test_acht_auf_einmal_wenn_er_es_so_einstellt(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch, max_helfer=8)
    assert l.settings["max_helfer"] == 8 and len(l.run("Vergleiche", parts=teile(8), with_summary=False).parts) == 8
    assert sw.DEFAULTS["max_helfer"] == 4


def test_reicht_der_speicher_nicht_starten_weniger_und_er_sagt_es(tmp_path, monkeypatch):
    l, haus, gesagt, _ = baue(tmp_path, monkeypatch, frei=2.0 + 3 * 0.7 + 0.1, max_helfer=8)
    e = l.run("Vergleiche", parts=teile(6), with_summary=False)
    assert len(e.parts) == 6 and haus.hoechstens <= 3 and gesagt[0].endswith("Für 6 reicht der freie Arbeitsspeicher gerade nicht.")


@pytest.mark.parametrize("einstellung, bitte, zu", [({}, False, [1, 2]), ({}, True, []), ({"fenster_behalten": True}, False, [])])
def test_die_fenster_schliessen_sich_ausser_er_will_sie_behalten(tmp_path, monkeypatch, einstellung, bitte, zu):
    l, haus, _, _ = baue(tmp_path, monkeypatch, **einstellung)
    e = l.run("Vergleiche", parts=teile(2), with_summary=False, keep_open=bitte)
    assert sorted(haus.geschlossen) == zu and [x.open for x in e.parts] == [not zu] * 2


def test_ein_ausgefuelltes_formular_bleibt_stehen(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch)
    lauf = sw.Helper.run

    def getippt(h):
        h.typed_at = "form.example" if h.number == 1 else ""
        return lauf(h)
    monkeypatch.setattr(sw.Helper, "run", getippt)
    e = l.run("Füll die Formulare aus", parts=teile(2), with_summary=False)
    assert haus.geschlossen == [2] and "Noch offen: das Fenster von Helfer 1" in e.for_claude()


def test_die_lange_ansage_nur_beim_ersten_mal_am_tag(tmp_path, monkeypatch):
    l, _, gesagt, _ = baue(tmp_path, monkeypatch)
    l.announced = tmp_path / "neu" / "angesagt.txt"
    for _ in range(2):
        l.run("Vergleiche", parts=teile(2), with_summary=False)
    assert gesagt[0].startswith("Der Schwarm startet") and gesagt[1].startswith("2 Helfer sind unterwegs, höchstens") and len(gesagt[1]) < 60
    l.announced.write_text(f"{datetime.date(2026, 12, 1)} api", encoding="utf-8")
    l.run("Vergleiche", parts=teile(2), with_summary=False)
    assert gesagt[2].startswith("Der Schwarm startet")
    assert sw.cost_sentence("abo", 4, 0, is_short=True) == "4 Helfer sind unterwegs."


def test_claude_teilt_selbst_auf():
    w = next(w for w in OWN_TOOLS if w["name"] == "schwarm")
    assert w["input_schema"]["required"] == ["auftrag", "teile"] and w["input_schema"]["properties"]["teile"]["maxItems"] == sw.MAX_HELPERS
    t = sw.parts_from([{"titel": "A", "auftrag": "x", "start_url": "https://a.example/?q=1"}, {"titel": "B", "auftrag": " "}, {"titel": "", "auftrag": "Such y", "start_url": "http://localhost/"}], R)
    assert [(x.title, x.start_url) for x in t] == [("A", "https://a.example/?q=1"), ("Such y", "")]


def test_nach_seinem_ja_geht_es_an_der_karte_eines_helfers_gleich_los():
    """Zwischen seinem Ja und der Freigabe lagen im Protokoll jedes Mal genau 5.0 s."""
    import test_sicherheit as si
    d = si.schwarm_dirigent()
    d.approval_card = at.Freigabe(True)
    d.tools._easy = lambda: True
    assert d._ask_for_helper("Helfer 1: Seite öffnen", "x.example", "y", must_wait=True) and d.approval_card.easy
    d._last_seen = -1e9  # sieht er vielleicht nicht zu, bleibt die Bedenkzeit
    assert d._ask_for_helper("Helfer 1: Seite öffnen", "x.example", "y", must_wait=True) and not d.approval_card.easy
