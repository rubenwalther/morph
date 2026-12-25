"""des Nutzers Nachmittag vom 24.12.2026: vierzehn Karten "Helfer 2: Seite öffnen", lange Ansagen, 13 bis 26 Sekunden, bis ein Fenster stand, und "die Helfer wurden nicht rechtzeitig fertig". Sie waren fertig:
Claude Code hörte nach genau 60 Sekunden auf, auf das Werkzeug zu warten."""
import datetime
import threading

import pytest

import attrappen as at
import test_schwarm as ts
from dirigent import abo, schwarm as sw
from dirigent.mcp_dienst import McpDienst
from dirigent.pfoertner import ERLAUBT, FRAGEN, VERBOTEN, Lage, pruefe
from dirigent.speicher import Messung
from dirigent.werkzeuge import EIGENE

R = ts.R


def oeffnet(url, helfer=True): return pruefe("webseite", {"url": url, **({"helfer": True} if helfer else {})}, Lage(), R)


# -- Seiten öffnen, ohne zu fragen --------------------------------------------------------------------------------------------------------------------
# So sahen die Adressen aus, vor denen er stand (die Rechner aus dem Protokoll)
@pytest.mark.parametrize("url", ["https://techcrunch.com/2026/12/18/skydive-tempo/?utm_source=x", "https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool#best-practices", "https://community.openai.com/t/tempo/1234567?page=2",
                                 "https://www.bing.com/search?q=skydive+speed&form=QBLH", "https://aibenchmarkradar.com/list?sort=score&order=desc", "https://blog.example/a1b2c3d4e5f6a7b8c9d0e1f2a3b4"])
def test_ein_helfer_oeffnet_gewoehnliche_adressen_ohne_karte(url):
    assert oeffnet(url).art == ERLAUBT


@pytest.mark.parametrize("url, soll", [
    ("https://x.example/" + "a" * 201, FRAGEN), ("https://x.example/?d=" + "a" * 300, FRAGEN),  # auffällig lang
    ("https://x.example/unsubscribe?u=1", FRAGEN), ("https://x.example/konto/bestellen?id=3", FRAGEN), ("https://x.example/w?action=delete&id=1", FRAGEN), ("https://x.example/?add-to-cart=5", FRAGEN), ("https://x.example/login?u=a", FRAGEN),
    ("https://x.example/setup.exe", FRAGEN), ("https://x.example/?m=anna%40beispiel.ch", FRAGEN), ("https://x.example/?k=4111111111111111", FRAGEN),
    ("http://localhost:3000/", VERBOTEN), ("http://192.168.1.1/x?y=1", VERBOTEN), ("http://router.lan/", VERBOTEN), ("https://paypal.com/x?y=1", VERBOTEN), ("https://a:b@x.example/", VERBOTEN), ("file:///C:/x", VERBOTEN)])
def test_was_bei_einem_helfer_bleibt(url, soll):
    assert oeffnet(url).art == soll


@pytest.mark.parametrize("url, soll", [
    ("https://venturebeat.com/ai/openai-launches-skydive-a-computer-use-agent-that-is-much-faster-than-before/", ERLAUBT), ("https://www.bing.com/search?q=skydive", ERLAUBT), ("https://www.ecosia.org/search?q=skydive", ERLAUBT),
    ("https://www.bing.com/ck/a?u=a1aHR0cHM", FRAGEN), ("https://bing.com.boese.example/search?q=x", FRAGEN), ("https://x.example/" + "wort-" * 24, FRAGEN), ("https://x.example/Wm9Xa1b2/" + "Zq7" * 20, FRAGEN),
    ("https://x.example/?q=mein+test+war+positiv", FRAGEN), ("https://x.example/a#b", FRAGEN)])
def test_der_haupt_claude_oeffnet_lange_ueberschriften_und_suchen_aber_keine_zusaetze(url, soll):
    """Er sieht den Bildschirm. Darum bleibt bei ihm jede Karte bei Zusätzen auf fremden Seiten."""
    assert oeffnet(url, helfer=False).art == soll


# -- Claude wartet, bis die Helfer fertig sind ----------------------------------------------------------------------------------------------------------
def test_claude_code_gibt_ein_werkzeug_nicht_nach_einer_minute_auf():
    d = McpDienst(None, None, liste=[], ausfuehren=lambda n, a: ("", False), name="x")
    try:
        assert d.konfig()["mcpServers"]["x"]["timeout"] >= 1_800_000 and int(abo.umgebung()["MCP_TOOL_TIMEOUT"]) >= 1_800_000
    finally:
        d.ende()


# -- Aufgeteilt von Claude, mehr Teile als Plätze, Fenster zu ----------------------------------------------------------------------------------------------
class Haus(ts.Haus):
    def __init__(self):
        super().__init__()
        self.geschlossen, self.zugleich, self.hoechstens, self.sperre = [], set(), 0, threading.Lock()

    def fenster(self, nr, platz, stopp, marke=""):
        with self.sperre:
            self.zugleich.add(nr)
            self.hoechstens = max(self.hoechstens, len(self.zugleich))
        return super().fenster(nr, platz, stopp, marke)

    def _zu(self, nr):
        with self.sperre:
            self.zugleich.discard(nr)
            self.geschlossen.append(nr)


def baue(tmp_path, monkeypatch, frei=30.0, fragen=lambda *a, **kw: True, **einstellung):
    monkeypatch.setattr(sw, "messe", lambda: Messung(frei, 32))
    gerufen = []

    def regie(kw):
        gerufen.append(kw["system"][0]["text"][:40])
        return at.antwort(at.ruf("fertig", ergebnis="gefunden"))
    haus, gesagt = Haus(), []
    l = ts.leiter(tmp_path, ts.Klient(regie), haus=haus, einstellung=einstellung)
    l.ansage, l.fragen, l._schirm = gesagt.append, fragen, None
    return l, haus, gesagt, gerufen


def teile(n): return [sw.Teil(f"Teil {i}", f"Such {i}") for i in range(1, n + 1)]


def test_mit_teilen_kein_zerlegen_und_keine_zusammenfassung(tmp_path, monkeypatch):
    l, haus, _, gerufen = baue(tmp_path, monkeypatch)
    e = l.los("Vergleiche", teile=teile(3), zusammen=False)
    assert e.art == "fertig" and len(e.teile) == 3 and set(gerufen) == {sw.HELFER_SYSTEM[:40]}
    text = e.fuer_claude()
    assert "Zusammenfassung zum Vorlesen" not in text and text.count("gefunden") == 3 and "Die Helferfenster sind zu." in text


def test_sechs_teile_auf_zwei_plaetzen_kommen_nacheinander_dran(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch, max_helfer=2)
    e = l.los("Vergleiche", teile=teile(6), zusammen=False)
    assert [x.nr for x in e.teile] == [1, 2, 3, 4, 5, 6] and all(x.art == "fertig" for x in e.teile) and haus.hoechstens <= 2 and sorted(haus.geschlossen) == [1, 2, 3, 4, 5, 6]


def test_acht_auf_einmal_wenn_er_es_so_einstellt(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch, max_helfer=8)
    assert l.einstellung["max_helfer"] == 8 and len(l.los("Vergleiche", teile=teile(8), zusammen=False).teile) == 8
    assert sw.VORGABEN["max_helfer"] == 4


def test_reicht_der_speicher_nicht_starten_weniger_und_er_sagt_es(tmp_path, monkeypatch):
    l, haus, gesagt, _ = baue(tmp_path, monkeypatch, frei=2.0 + 3 * 0.7 + 0.1, max_helfer=8)
    e = l.los("Vergleiche", teile=teile(6), zusammen=False)
    assert len(e.teile) == 6 and haus.hoechstens <= 3 and gesagt[0].endswith("Für 6 reicht der freie Arbeitsspeicher gerade nicht.")


@pytest.mark.parametrize("einstellung, bitte, zu", [({}, False, [1, 2]), ({}, True, []), ({"fenster_behalten": True}, False, [])])
def test_die_fenster_schliessen_sich_ausser_er_will_sie_behalten(tmp_path, monkeypatch, einstellung, bitte, zu):
    l, haus, _, _ = baue(tmp_path, monkeypatch, **einstellung)
    e = l.los("Vergleiche", teile=teile(2), zusammen=False, behalten=bitte)
    assert sorted(haus.geschlossen) == zu and [x.offen for x in e.teile] == [not zu] * 2


def test_ein_ausgefuelltes_formular_bleibt_stehen(tmp_path, monkeypatch):
    l, haus, _, _ = baue(tmp_path, monkeypatch)
    lauf = sw.Helfer.lauf

    def getippt(h):
        h.getippt_bei = "form.example" if h.nr == 1 else ""
        return lauf(h)
    monkeypatch.setattr(sw.Helfer, "lauf", getippt)
    e = l.los("Füll die Formulare aus", teile=teile(2), zusammen=False)
    assert haus.geschlossen == [2] and "Noch offen: das Fenster von Helfer 1" in e.fuer_claude()


def test_die_lange_ansage_nur_beim_ersten_mal_am_tag(tmp_path, monkeypatch):
    l, _, gesagt, _ = baue(tmp_path, monkeypatch)
    l.angesagt = tmp_path / "neu" / "angesagt.txt"
    for _ in range(2):
        l.los("Vergleiche", teile=teile(2), zusammen=False)
    assert gesagt[0].startswith("Der Schwarm startet") and gesagt[1].startswith("2 Helfer sind unterwegs, höchstens") and len(gesagt[1]) < 60
    l.angesagt.write_text(f"{datetime.date(2026, 12, 1)} api", encoding="utf-8")
    l.los("Vergleiche", teile=teile(2), zusammen=False)
    assert gesagt[2].startswith("Der Schwarm startet")
    assert sw.kosten_satz("abo", 4, 0, kurz_genug=True) == "4 Helfer sind unterwegs."


def test_claude_teilt_selbst_auf():
    w = next(w for w in EIGENE if w["name"] == "schwarm")
    assert w["input_schema"]["required"] == ["auftrag", "teile"] and w["input_schema"]["properties"]["teile"]["maxItems"] == sw.MAX_HELFER
    t = sw.teile_von([{"titel": "A", "auftrag": "x", "start_url": "https://a.example/?q=1"}, {"titel": "B", "auftrag": " "}, {"titel": "", "auftrag": "Such y", "start_url": "http://localhost/"}], R)
    assert [(x.titel, x.start_url) for x in t] == [("A", "https://a.example/?q=1"), ("Such y", "")]


def test_nach_seinem_ja_geht_es_an_der_karte_eines_helfers_gleich_los():
    """Zwischen seinem Ja und der Freigabe lagen im Protokoll jedes Mal genau 5.0 s."""
    import test_sicherheit as si
    d = si.schwarm_dirigent()
    d.freigabe = at.Freigabe(True)
    d.werkzeuge._leicht = lambda: True
    assert d._schwarm_frage("Helfer 1: Seite öffnen", "x.example", "y", warten=True) and d.freigabe.leicht
    d._zuletzt_da = -1e9  # sieht er vielleicht nicht zu, bleibt die Bedenkzeit
    assert d._schwarm_frage("Helfer 1: Seite öffnen", "x.example", "y", warten=True) and not d.freigabe.leicht
