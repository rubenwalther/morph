import datetime as dt
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from api_errors import connection_error, status_error  # noqa: E402
from morph.brain import api_brain as hirnmodul  # noqa: E402
from morph.common import configuration, costs  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.desktop.coordinates import ScreenView, resized_size  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, check, has_payment_data  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.desktop.uia import Element  # noqa: E402
from morph.tools.errors import WrongInput, Stopped  # noqa: E402
from morph.tools.results import EARLIER_ERROR  # noqa: E402
from morph.tools.tool_list import OWN_TOOLS  # noqa: E402
from morph.tools.validation import check_schema  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_class_sources  # noqa: E402

K = configuration.read()
R = K.rules


def bau(ja=False, **kw):
    w = Toolbox(at.Haende(), at.Augen(**kw), at.Buehne(), at.Mund(), at.Freigabe(ja), R, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def hirn(tmp_path, klient, w, grenzen=(1.0, 5.0, 40.0), opus=False):
    k = configuration.Config({**K.values, "gehirn": {**K["gehirn"], "modell": "claude-opus-5-5", "schnell": True}}, R) if opus else K
    return hirnmodul.ApiBrain(klient, w, k, costs.CostBook(tmp_path / "k.json", *grenzen), w.log)


# -- Koordinaten ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("b,h", [(1920, 1080), (2560, 1440), (3840, 2160), (3440, 1440), (1080, 1920), (1366, 768)])
def test_bild_passt_und_geht_hin_und_zurueck(b, h):
    import math
    w, k = resized_size(b, h)
    assert math.ceil(w / 28) * 28 <= 1932 and math.ceil(w / 28) * math.ceil(k / 28) <= 2800
    a = ScreenView.of(-b, 100, b, h)  # Monitor links vom Hauptschirm
    for x, y in [(0, 0), (w - 1, k - 1), (w // 2, k // 3)]:
        sx, sy = a.to_screen(x, y)
        assert a.contains(sx, sy)
        bx, by = a.to_image(sx, sy)
        assert abs(bx - x) <= 1 and abs(by - y) <= 1
    assert a.contains(*a.to_screen(99999, -5))


def test_full_hd_bleibt_unveraendert():
    assert resized_size(1920, 1080) == (1920, 1080)


# -- Pförtner ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("type", {"text": "hallo"}, Target("notepad.exe", "Editor", "Text", "edit"), ALLOWED),
    ("type", {"text": "geheim"}, Target("chrome.exe", "Login", "Passwort", "edit", True), FORBIDDEN),
    ("key", {"text": "ctrl+v"}, Target("chrome.exe", "Login", "Passwort", "edit", True), FORBIDDEN),
    ("key", {"text": "Tab"}, Target("chrome.exe", "Login", "Passwort", "edit", True), ALLOWED),
    ("type", {"text": "4242 4242 4242 4242"}, Target("notepad.exe"), FORBIDDEN),
    ("type", {"text": "CH93 0076 2011 6238 5295 7"}, Target("notepad.exe"), FORBIDDEN),
    ("type", {"text": "dir\n"}, Target("WindowsTerminal.exe", "PowerShell"), ASK),
    ("key", {"text": "Return"}, Target("slack.exe", "Projektgruppe", "Nachricht", "edit"), ASK),
    ("key", {"text": "Return"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit", value="wetter bern"), ALLOWED),
    ("key", {"text": "Return"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), ASK),  # Inhalt unbekannt
    ("key", {"text": "Return"}, Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), ASK),
    ("key", {"text": "Return"}, Target("chrome.exe", "x", readable=False), ASK),
    ("key", {"text": "Return"}, Target("Code.exe", "main.py", "Terminal 1", "edit"), ASK),
    ("key", {"text": "ctrl+Return"}, Target("Code.exe", "main.py", "Message", "edit"), ASK),
    ("key", {"text": "super+r"}, Target("explorer.exe"), ASK),
    ("key", {"text": "Delete"}, Target("explorer.exe", "Dokumente", "brief.docx", "listitem"), ASK),
    ("key", {"text": "Delete"}, Target("notepad.exe"), ALLOWED),
    ("key", {"text": "space"}, Target("chrome.exe", "Gmail", "Senden", "button"), ASK),
    ("left_click", {}, Target("chrome.exe", "Gmail", "Senden \u202a(Strg+Enter)\u202c", "button"), ASK),
    ("left_click", {}, Target("chrome.exe", "Gmail", "Posteingang", "hyperlink"), ALLOWED),
    ("left_click", {}, Target("chrome.exe", "Gmail", "Gesendet", "hyperlink"), ALLOWED),
    ("left_click", {}, Target("chrome.exe", "Shop", "Jetzt kaufen", "button"), FORBIDDEN),
    ("left_click", {}, Target("chrome.exe", "Shop", "", "button"), ALLOWED),  # seit 21.12.: im Browser nur nach dem Tippen fragen
    ("left_click", {}, Target("chrome.exe", "Shop", readable=False), ALLOWED),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Target("chrome.exe", "Shop", "", "button"), ASK),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Target("chrome.exe", "Shop", readable=False), ASK),
    ("left_click", {}, Target("spotify.exe", "Spotify", "", "button"), ALLOWED),
    ("left_click", {}, Target("Code.exe", "main.py", "&Commit", "button"), ASK),
    ("left_click", {}, Target("chrome.exe", "PostFinance - Google Chrome", "Saldo", "text"), FORBIDDEN),
    ("screenshot", {}, Target("KeePassXC.exe", "Datenbank"), FORBIDDEN),
    ("double_click", {}, Target("explorer.exe", "Downloads", "setup.exe", "listitem"), ASK),
    ("left_click_drag", {}, Target("explorer.exe", "Downloads", "a.txt", "listitem"), ASK),
    ("webseite", {"url": "https://leetcode.com/problemset/"}, Target(), ALLOWED),
    ("webseite", {"url": "file:///C:/x"}, Target(), FORBIDDEN),
    ("webseite", {"url": "https://www.paypal.com/x"}, Target(), FORBIDDEN),
    ("webseite", {"url": "https://nichtpaypal.com/"}, Target(), ALLOWED),
    ("webseite", {"url": "https://a.b/?d=" + "x" * 90}, Target(), ASK),
    ("webseite", {"url": "https://ich:geheim@a.b/"}, Target(), FORBIDDEN),
    ("webseite", {"url": "https://[kaputt"}, Target(), FORBIDDEN),
])
def test_pfoertner(aktion, daten, lage, soll):
    assert check(aktion, daten, lage, R).kind == soll


def test_zahlungsdaten_kein_fehlalarm():
    for harmlos in ("Termin am 20.12.2026 um 20:33", "Telefon 044 123 45 67", "1111111111111111", "Matrikel 12-345-678", "print(1234567890)"):
        assert not has_payment_data(harmlos), harmlos


# -- Weiche -----------------------------------------------------------------------------------------------------------
KENNT = {"spotify", "chrome", "vs code", "leetcode"}.__contains__


@pytest.mark.parametrize("satz,art,teile", [
    ("Öffne Spotify.", "oeffnen", ("spotify",)), ("Mach mal Chrome auf", "oeffnen", ("chrome",)),
    ("Chrome links und VS Code rechts", "anordnen", ("chrome", "vs code")), ("Stopp!", "stopp", ()),
    ("Lies das vor", "vorlesen", ()), ("Öffne Spotify und spiel Jazz", "frei", ()), ("Öffne die Mail von Tom", "frei", ()),
    ("Stopp die Musik", "frei", ()), ("", "leer", ()), ("Mach weiter", "weiter", ())])
def test_weiche(satz, art, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


def test_weckwort():
    w = ["morph", "dirigent"]
    assert understanding.without_wake_word("Morph, öffne Chrome", w) == "öffne Chrome"
    assert understanding.without_wake_word("Hey Morf. Was ist das?", w) == "Was ist das?"
    assert understanding.without_wake_word("Ich habe Morph gestern gebaut", w) is None
    assert understanding.without_wake_word("Das ist ein Service", w) is None
    assert understanding.without_wake_word("Morph", w) == ""


def test_freigabe_nur_ganzer_satz():
    assert understanding.approval_word("Abschicken!") == "ja"
    assert understanding.approval_word("Ja perfekt, schick das ab.") == "ja"
    assert understanding.approval_word("Nein") == "nein"
    for s in ("Ich wollte es noch nicht abschicken", "schreib rein abschicken", "ja", "okay", ""):
        assert understanding.approval_word(s) == "", s


# -- Werkzeuge --------------------------------------------------------------------------------------------------------
def test_klick_rechnet_um():
    w = bau()
    e = w.run_round([at.ruf("left_click", True, coordinate=[w.view.image_width // 2, w.view.image_height // 2])])
    art, x, y, _ = w.hands.taten()[0]
    assert art == "left_click" and abs(x - 1280) <= 2 and abs(y - 720) <= 2
    assert e[0]["toolset_name"] == "computer" and e[0]["content"][1]["type"] == "image"
    assert {"art": "flieg", "x": x, "y": y} in w.stage.post


def test_hauptsperre_passwortfeld_tippt_nichts():
    w = bau(ja=True)
    w.hands.fokus = Target("chrome.exe", "Login", "Passwort", "edit", True)
    e = w.run_round([at.ruf("type", True, text="abc"), at.ruf("key", True, text="Return")])
    assert w.hands.taten() == [] and w.approval_card.fragen == []
    assert e[0]["is_error"] and e[1]["content"] == EARLIER_ERROR and e[1]["toolset_name"] == "computer"


@pytest.mark.parametrize("ja,soll", [(False, 0), (True, 1)])
def test_senden_nur_mit_freigabe(ja, soll):
    w = bau(ja)
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = Target("chrome.exe", "Gmail", "Senden", "button")
    e = w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
    assert len(w.hands.taten()) == soll and len(w.approval_card.fragen) == 1
    assert bool(e[0].get("is_error")) is not ja


def test_ziel_nach_freigabe_vertauscht():
    w = bau(ja=True)
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = [Target("chrome.exe", "Gmail", "Senden", "button"), Target("chrome.exe", "Gmail", "Allen antworten", "button")]
    e = w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
    assert w.hands.taten() == [] and e[0]["is_error"]


def test_klick_element_geht_durch_dasselbe_tor():
    w = bau()
    w.hands.el = [Element("button", "Senden", 200, 200), Element("button", "Weg", 9999, 0)]
    w.hands.unter[(200, 200)] = Target("chrome.exe", "Gmail", "Senden", "button")
    liste = w.run_round([at.ruf("elemente")])[0]["content"]
    assert "0: button 'Senden'" in liste and "Weg" not in liste
    e = w.run_round([at.ruf("klick_element", nummer=0)])
    assert e[0]["is_error"] and w.hands.taten() == [] and w.approval_card.fragen
    assert w.run_round([at.ruf("klick_element", nummer=5)])[0]["is_error"]


@pytest.mark.parametrize("ruf", [
    at.ruf("left_click", True, coordinate=[1]), at.ruf("left_click", True, coordinate=["a", 2]), at.ruf("tanze", True),
    at.ruf("left_mouse_down", True), at.ruf("type", True), at.ruf("scroll", True, coordinate=[1, 1], scroll_direction="schräg"),
    at.ruf("zoom", True, region=[5, 5, 5, 5]), at.ruf("fenster", titel="Editor", platz="irgendwo"), at.ruf("oeffne", name=3),
    at.ruf("oeffne", name="gibtsnicht"), at.ruf("oeffne", name="x", extra=1), at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1}]),
    at.ruf("bildschirm", nummer=4), at.ruf("left_click", True, coordinate=[float("nan"), 2])])
def test_falsche_eingaben_tun_nichts(ruf):
    w = bau(ja=True)
    e = w.run_round([ruf])
    assert e[0]["is_error"] and [t for t in w.hands.taten() if t[0] != "oeffne"] == []


def test_nach_einem_stopp_geschieht_nichts_mehr():
    """Die Maus beendet seit dem 24.12.2026 nichts mehr (test_maus_pause.py)."""
    w = bau()
    w.stop.set()
    with pytest.raises(Stopped):
        w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])
    assert w.hands.taten() == []


def test_gesperrte_fenster_stehen_nicht_in_der_liste():
    w = bau()
    assert "Editor" in w._window_text() and "postfinance" not in w._window_text().lower()


def test_zeichnen_rechnet_um():
    w = bau()
    assert "is_error" not in w.run_round([at.ruf("zeichne", formen=[{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50},
                                                              {"form": "freihand", "punkte": [[0, 0], [9, 9]]}], vorher_wischen=True)])[0]
    assert [p["art"] for p in w.stage.post] == ["wischen", "zeichne"]
    assert w.stage.post[1]["formen"][0]["x2"] == w.view.to_screen(90, 50)[0]


def test_schemas_sind_streng():
    for w in OWN_TOOLS:
        assert w["input_schema"]["additionalProperties"] is False
    with pytest.raises(WrongInput):
        check_schema({"formen": [{"form": "kreis"}] * 13}, next(w for w in OWN_TOOLS if w["name"] == "zeichne")["input_schema"])


# -- Schleife ---------------------------------------------------------------------------------------------------------
def test_ganzer_auftrag(tmp_path):
    w = bau()
    k = at.Klient(at.antwort(at.text("Ich öffne Spotify."), at.ruf("oeffne", name="Spotify"), at.ruf("fenster", titel="Editor", platz="links")),
                  at.antwort(at.ruf("screenshot", True), at.ruf("left_click", True, coordinate=[50, 60]), at.ruf("type", True, text="Jazz")),
                  at.antwort(at.text("Jazz läuft.")))
    h = hirn(tmp_path, k, w, opus=True)
    gemeldet = []
    h.report = gemeldet.append
    e = h.run_task("spiel Jazz")
    assert (e.kind, e.text, e.rounds) == ("fertig", "Jazz läuft.", 3) and gemeldet == ["Ich öffne Spotify."]
    assert [t[0] for t in w.hands.taten()] == ["oeffne", "platz", "left_click", "tippe"]
    a = k.anfragen[0]
    assert a["speed"] == "fast" and a["fallbacks"] == "default" and a["tools"][0] == {"type": "computer_toolset_20260801"}
    assert a["messages"][0]["content"][0]["type"] == "image" and "Auftrag: spiel Jazz" in a["messages"][0]["content"][1]["text"]
    k2 = at.Klient(at.antwort(at.text("Gern.")))
    h.client = k2
    h.run_task("lauter")
    assert "spiel Jazz" in k2.anfragen[0]["messages"][0]["content"][1]["text"] and len(k2.anfragen[0]["messages"]) == 1


def test_abgelehnte_zusaetze_fallen_weg(tmp_path):
    w = bau()
    k = at.Klient(TypeError("stream() got an unexpected keyword argument 'fallbacks'"), status_error("BadRequestError", "speed: not available for this account"),
                  at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), status_error("BadRequestError", "tool_result: image content not allowed"),
                  at.antwort(at.text("Fertig.")))
    e = hirn(tmp_path, k, w, opus=True).run_task("klick")
    assert e.kind == "fertig" and w.image_after_action is False
    assert "speed" not in k.anfragen[-1] and "betas" not in k.anfragen[-1]
    assert k.anfragen[-1]["messages"][-1]["content"][0]["content"].startswith("OK")


@pytest.mark.parametrize("antworten,art", [
    ([at.antwort(grund="refusal")], "abgelehnt"),
    ([at.antwort(at.ruf("type", True, text="halb"), grund="max_tokens")], "fehler"),
    ([status_error("AuthenticationError", "x")], "fehler"), ([connection_error("x")], "fehler"),
    ([status_error("BadRequestError", "Your credit balance is too low")], "fehler"),
    ([at.antwort(at.ruf("wait", True, duration=0)) for _ in range(41)], "grenze")])
def test_enden(tmp_path, antworten, art):
    w = bau()
    e = hirn(tmp_path, at.Klient(*antworten), w, (9.0, 9.0, 40.0)).run_task("x")
    assert e.kind == art and not [t for t in w.hands.taten() if t[0] == "tippe"]


def test_kostengrenze_haelt_an(tmp_path):
    w = bau()
    h = hirn(tmp_path, at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(40)]), w, (0.10, 5.0, 40.0))
    e = h.run_task("x")
    assert e.kind == "grenze" and 0.10 <= e.usd < 0.14
    tag = json.loads((tmp_path / "k.json").read_text())
    assert abs(sum(tag.values()) - e.usd) < 1e-3
    h2 = hirn(tmp_path, at.Klient(), w, (1.0, 0.05, 40.0))
    assert h2.run_task("y").kind == "grenze"


def test_preis():
    n = N(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert costs.price("claude-opus-5-5", n) == 24 and costs.price("claude-opus-5-5", n, True) == 48
    assert costs.price("unbekannt", n) == 60


def test_kaputtes_kostenbuch_stoppt(tmp_path):
    (tmp_path / "k.json").write_text("{kaputt")
    with pytest.raises(costs.LimitReached):
        costs.CostBook(tmp_path / "k.json", 1, 1, 1)


def test_monat(tmp_path):
    tag = [dt.date(2026, 12, 30)]
    b = costs.CostBook(tmp_path / "k.json", 1, 1, 3, today=lambda: tag[0])
    b.add(2)
    tag[0] = dt.date(2026, 12, 31)
    assert (b.today_total(), b.month_total()) == (0, 2)
    tag[0] = dt.date(2027, 1, 1)
    assert b.month_total() == 0


def test_protokoll_ohne_klartext(tmp_path):
    w = bau()
    w.log = EventLog(tmp_path / "p.jsonl")
    w.run_round([at.ruf("type", True, text="streng geheim")])
    assert "streng geheim" not in (tmp_path / "p.jsonl").read_text()


def test_konfig_fehler(tmp_path):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    configuration.read(tmp_path)
    s = (tmp_path / "regeln.toml").read_text(encoding="utf-8")
    (tmp_path / "regeln.toml").write_text(s.replace('gesperrte_seiten = [', 'gesperrte_seiten = []\nalt = ['), encoding="utf-8")
    with pytest.raises(configuration.ConfigError):
        configuration.read(tmp_path)


def test_unerwarteter_fehler_endet_sauber(tmp_path):
    w = bau()
    e = hirn(tmp_path, at.Klient(RuntimeError("kaputt"), at.antwort(at.text("x"))), w).run_task("x")
    assert e.kind == "fehler" and "RuntimeError" in e.text


def test_cache_zusatz_faellt_weg(tmp_path):
    w = bau()
    k = at.Klient(TypeError("unexpected keyword argument 'cache_control'"), at.antwort(at.text("ok")))
    assert hirn(tmp_path, k, w).run_task("x").kind == "fertig" and "cache_control" not in k.anfragen[0]


def test_protokoll_kuerzt_texte_selbst(tmp_path):
    p = EventLog(tmp_path / "p.jsonl")
    p.write("x", text="geheim1", inhalt="geheim2", antwort="geheim3", url="https://a.b/" + "q" * 300)
    roh = (tmp_path / "p.jsonl").read_text()
    assert "geheim" not in roh and '"text_laenge": 7' in roh and len(roh) < 600


# -- Lücken aus einer Gegenprüfung durch ein zweites Modell -------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("type", {"text": "x\tgeheim"}, Target("notepad.exe", "Editor", "Text", "edit"), ASK),
    ("key", {"text": "tab space"}, Target("chrome.exe", "Shop", "Menge", "edit"), ASK),
    ("key", {"text": "tab Return"}, Target("notepad.exe", "Editor", "Text", "edit"), ASK),
    ("key", {"text": "windows+r"}, Target("notepad.exe"), ASK),
    ("key", {"text": "r+super"}, Target("notepad.exe"), ASK),
    ("key", {"text": "a super+r"}, Target("notepad.exe"), ASK),
    ("key", {"text": "super"}, Target("notepad.exe"), ALLOWED),  # öffnet nur das Startmenü (seit 24.12.); was Enter dort startet, prüft _startsuche
    ("key", {"text": "super c m d Return"}, Target("notepad.exe"), ASK),
    ("key", {"text": "control+enter"}, Target("notepad.exe"), ASK),
    ("key", {"text": "shift+ctrl+kp_enter"}, Target("notepad.exe"), ASK),
    ("key", {"text": "delete a"}, Target("explorer.exe", "Dokumente", "brief.docx", "listitem"), ASK),
    ("key", {"text": "hyper+x"}, Target("notepad.exe"), FORBIDDEN),  # unbekannt: der Pförtner lässt es nie durch; Werkzeuge melden es vorher mit Hilfe
    ("key", {"text": "shift+tab"}, Target("chrome.exe", "Login", "Passwort", "edit", True), ALLOWED),
    ("key", {"text": "ctrl+a"}, Target("chrome.exe", "Login", "Passwort", "edit", True), FORBIDDEN),
    ("type", {"text": "\n"}, Target("setup.exe", "Installer", "Kaufen", "button"), FORBIDDEN),
    ("type", {"text": " "}, Target("notepad.exe", "Editor", "Löschen", "button"), ASK),
    ("type", {"text": "\n"}, Target("notepad.exe", "Editor", "Text", "edit"), ALLOWED),
    ("type", {"text": "powershell -c x\n"}, Target("SearchHost.exe", "Suche", "Suchfeld", "edit"), ASK),
    ("type", {"text": "cmd\n"}, Target("explorer.exe", "Dokumente", "Adresse", "edit"), ASK),
    ("type", {"text": "https://www.paypal.com/x"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), FORBIDDEN),
    ("type", {"text": "javascript:alert(1)"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), FORBIDDEN),
    ("type", {"text": "https://boese.tld/?d=geheim"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), ASK),
    ("type", {"text": "leetcode two sum"}, Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit"), ALLOWED),
    ("left_click", {}, Target("chrome.exe", "YouTube", "", "custom"), ALLOWED),
    ("left_click", {}, Target("chrome.exe", "YouTube", "", "document"), ALLOWED),
    ("left_click", {"getippt_in": ("chrome.exe",)}, Target("chrome.exe", "Formular", "", "document"), ASK),
    ("left_click", {}, Target("steam.exe", "Steam", readable=False), ASK),
    ("left_click", {}, Target("chrome.exe", "Shop", "Weiter zum Bezahlvorgang", "button"), FORBIDDEN),
    ("left_click", {}, Target("chrome.exe", "Shop", "Mit PayPal Express zahlen", "custom"), FORBIDDEN),
    ("left_click", {}, Target("chrome.exe", "Shop", "x" * 70 + " jetzt kaufen", "group"), FORBIDDEN),
    ("left_click", {"text": "ctrl+shift"}, Target("explorer.exe", "Start", "PowerShell", "listitem"), ASK),
    ("left_click", {"text": "alt"}, Target("chrome.exe", "Seite", "Datei", "hyperlink"), ASK),
    ("left_click", {"text": "ctrl"}, Target("chrome.exe", "Seite", "Doku", "hyperlink"), ALLOWED),
    ("right_click", {}, Target("chrome.exe", "x", readable=False), ALLOWED),
    ("right_click", {}, Target("slack.exe", "x", readable=False), ALLOWED),  # ein Menü; seine Einträge prüft er wieder
    ("right_click", {}, Target("unbekannt.exe", "x", readable=False), ASK),
    ("webseite", {"url": "http://localhost:8099/"}, Target(), FORBIDDEN),
    ("webseite", {"url": "http://192.168.1.10/admin"}, Target(), FORBIDDEN),
    ("webseite", {"url": "http://2130706433/"}, Target(), FORBIDDEN),
    ("webseite", {"url": "https://boese.tld/x?d=geheim"}, Target(), ASK),
    ("webseite", {"url": "https://www.google.com/search?q=newton+verfahren"}, Target(), ALLOWED),
    ("webseite", {"url": "https://boese.tld/"}, Target(), ALLOWED),
])
def test_pfoertner_neon(aktion, daten, lage, soll):
    assert check(aktion, daten, lage, R).kind == soll


def test_gleich_beachtet_titel():
    assert not Target("chrome.exe", "Gmail: an Tom", "Senden", "button").is_same(Target("chrome.exe", "Gmail: an Chef", "Senden", "button"))


def test_gesperrte_programme_weder_oeffnen_noch_holen():
    w = bau()
    w.hands.open.append(N(process="bitwarden.exe", title="Bitwarden"))
    assert w.run_round([at.ruf("oeffne", name="Bitwarden")])[0]["is_error"]
    assert w.run_round([at.ruf("fenster", titel="Bitwarden", platz="vorn")])[0]["is_error"]
    assert w.run_round([at.ruf("fenster", titel="PostFinance", platz="vorn")])[0]["is_error"]
    assert not [t for t in w.hands.taten() if t[0] in ("oeffne", "platz")]


def test_fokus_wechselt_waehrend_des_tippens():
    w = bau()
    fokus = iter([Target("notepad.exe", "Editor", "Text", "edit")] * 2 + [Target("chrome.exe", "Login", "Passwort", "edit", True)] * 9)
    w.hands.target_in_focus = lambda: next(fokus)
    e = w.run_round([at.ruf("type", True, text="a" * 200)])
    assert e[0]["is_error"] and "Passwort" in e[0]["content"]


def test_aktionsbild_auch_wenn_danach_gezeigt_wird():
    w = bau()
    e = w.run_round([at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("zeige", x=5, y=5, text="da")])
    assert e[-1]["content"][1]["type"] == "image"


def test_bildschirmwechsel_verschiebt_buehne():
    w = bau(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    w._lies_at = (0, 0, 2560, 1440)
    w.run_round([at.ruf("bildschirm", nummer=1)])
    dort = {"art": "schirm", "links": 2560, "oben": 0, "breite": 1920, "hoehe": 1080}
    assert dort not in w.stage.post  # nur angesehen: Der Nutzer sieht weiter, was hier geschieht (Test mit dem Kollegen, 23.12.2026)
    w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])
    assert dort in w.stage.post


def test_ohr_schneidet_und_trennt_taste(monkeypatch):
    import queue as q
    import numpy as np
    from morph.audio import hearing
    k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de"}
    taste = {"an": False}
    o = hearing.Ear(None, k, lambda: taste["an"])
    gesehen = []
    o._hand_over = lambda ton, mit, *eigen: gesehen.append((round(len(ton) / hearing.RATE, 1), mit))
    laut, leise = np.full(480, 0.05, np.float32), np.zeros(480, np.float32)
    ablauf = [(laut, False)] * 30 + [(laut, True)] * 50 + [(leise, False)] * 5 + [(laut, False)] * 40 + [(leise, False)] * 30
    def naechster():
        if not ablauf:
            raise SystemExit
        b, t = ablauf.pop(0)
        taste["an"] = t
        return b
    o._sound = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen[0] == (1.5, True)  # nur die 1.5 s mit Taste, nicht das Gerede davor
    assert gesehen[1][1] is False and 1.2 <= gesehen[1][0] <= 2.1
    assert len(hearing.to_16k(np.zeros(4800, np.float32), 48000)) == 1600


def test_apps_deutsch_und_englisch():
    from morph.desktop.apps import AppDirectory
    de = AppDirectory({}, {"rechner": "shell:AppsFolder\\Microsoft.WindowsCalculator!App", "editor": "e", "einstellungen": "s",
                          "visual studio code": "c", "google chrome": "g"})
    en = AppDirectory({"leetcode": "https://leetcode.com/"}, {"calculator": "x", "notepad": "n", "settings": "s"})
    assert de.find("Rechner")[1].endswith("Calculator!App") and de.find("Taschenrechner") and de.find("VS Code") and de.find("Chrome")
    assert en.find("Rechner") == ("app", "x") and en.find("Editor") == ("app", "n") and en.find("LeetCode") == ("seite", "https://leetcode.com/")
    assert de.find("gibtsnicht") is None and understanding.understand("Öffne den Rechner", lambda n: de.find(n) is not None).kind == "oeffnen"


def test_tastennamen_fehler_hilft_statt_sperre():
    w = bau()
    e = w.run_round([at.ruf("key", True, text="ctrl+hyper")])
    assert e[0]["is_error"] and "unbekannt" in e[0]["content"] and "Pförtner" not in e[0]["content"]
    assert "is_error" not in w.run_round([at.ruf("key", True, text="ctrl+slash")])[0] and "is_error" not in w.run_round([at.ruf("key", True, text="kp_5")])[0]
    assert w.run_round([at.ruf("key", True, text="F8")])[0].get("is_error") is None  # F8 ist frei, solange die Sprechtaste rctrl ist


def test_rechner_ohne_startmenue_und_store_liste():
    from morph.desktop.apps import AppDirectory
    leer = AppDirectory({}, {})  # Store-Liste fehlt, wie am 20.12. am PC
    assert leer.find("Rechner") == ("app", "calc.exe") and leer.find("Editor") == ("app", "notepad.exe")
    assert leer.find("Einstellungen") == ("app", "ms-settings:") and leer.find("Spotify") is None


@pytest.mark.parametrize("roh,kurz", [("Mikrofon (2- Webcam-HD-20X1 Audi", "Webcam-HD-20X1"), ("Mikrofon (Contoso PRO 7 Wirele", "Contoso"),
                                      ("Mikrofon (Steam Streaming Micro", "Steam Streaming"), ("Headset \"x\" \\ y", "Headset")])
def test_mikrofon_kurzname(roh, kurz):
    from morph.audio.hearing import short_name
    assert short_name(roh) == kurz


def test_mikrofon_merken(tmp_path):
    from morph.audio.hearing import remember_microphone
    settings = (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8")
    comment = next(line for line in settings.splitlines() if line.startswith("mikrofon = ")).partition("#")[2]
    (tmp_path / "einstellungen.toml").write_text(settings, encoding="utf-8")
    (tmp_path / "regeln.toml").write_text((configuration.ROOT / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    assert remember_microphone(tmp_path / "einstellungen.toml", 'Webcam"-HD')
    assert configuration.read(tmp_path)["ohr"]["mikrofon"] == "Webcam-HD"
    written = (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")
    assert comment.strip() and f"#{comment}" in written  # what stands behind it stays, in whatever language


def test_fenster_mit_schluesseln_und_eigene_konsole_gesperrt():
    for titel in ("API keys - Claude Console - Brave", "Credentials – APIs & Services – Google Cloud console"):
        assert check("left_click", {}, Target("brave.exe", titel, "Kopieren", "button"), R).kind == FORBIDDEN
    assert check("type", {"text": "abschicken"}, Target("dirigent.exe", "Dirigent-Konsole"), R).kind == FORBIDDEN


def test_piper_adresse():
    from morph.audio.voice import piper_address
    assert piper_address("de_DE-thorsten-high") == "de/de_DE/thorsten/high/de_DE-thorsten-high"
    assert piper_address("de_DE-karlsson-low") == "de/de_DE/karlsson/low/de_DE-karlsson-low"


def test_bericht(tmp_path):
    from morph.tasks import report
    p = EventLog(tmp_path / "p.jsonl")
    p.write("satz", taste=True, laenge=10)
    p.write("ende", art="fertig", runden=1, usd=0.01, sekunden=2)
    p.write("satz", taste=True, laenge=20)
    p.write("aufruf", name="left_click", eingabe={"coordinate": [5, 5]})
    p.write("pfoertner", aktion="left_click", art="erlaubt")
    p.write("pfoertner", aktion="key", art="fragen", grund="Startmenü")
    p.write("ende", art="fertig", runden=4, usd=0.138, sekunden=125.3)
    t = report.format_entries(report.last_tasks(report.read_entries(tmp_path / "p.jsonl")))
    assert "left_click" in t and "Startmenü" in t and "laenge=10" not in t and "usd=0.138" in t
    assert "art=erlaubt" in t and "aktion=left_click, art=erlaubt" not in t  # erlaubte Schritte kurz, ohne Ballast
    (tmp_path / "k.json").write_text('{"2026-12-20": 0.2, "2026-12-01": 0.1, "2026-11-30": 5}')
    assert "heute 0.200 USD, diesen Monat 0.300" in report.cost_text(tmp_path / "k.json", "2026-12-20")


def test_fokus_in_eigener_konsole_hilft_statt_sperrt():
    w = bau()
    w.hands.fokus = Target("dirigent.exe", "Dirigent-Konsole")
    e = w.run_round([at.ruf("type", True, text="12*12")])
    assert e[0]["is_error"] and "fenster" in e[0]["content"] and "Pförtner" not in e[0]["content"] and w.hands.taten() == []


def test_oeffne_wartet_bis_vorn():
    w = bau()
    w.hands.vorn = Target("dirigent.exe", "Dirigent-Konsole")
    e = w.run_round([at.ruf("oeffne", name="Rechner")])
    assert "vorn ist jetzt: Rechner" in e[0]["content"][0]["text"]


def test_nach_freigabe_kommt_das_ziel_wieder_nach_vorn():
    w = bau(ja=True)
    w.hands.fokus = Target("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    e = w.run_round([at.ruf("key", True, text="Return")])
    assert len(w.approval_card.fragen) == 1 and ("taste", "Return", 1) in w.hands.taten() and "is_error" not in e[0]


# -- Funde aus dem ersten freien Einsatz am PC (20.12. 22:20) ---------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("key", {"text": "Return"}, Target("ApplicationFrameHost.exe", "WhatsApp", "Nachricht eingeben", "edit"), ASK),
    ("key", {"text": "Return"}, Target("unbekannt.exe", "Chat", "Type a message", "edit"), ASK),
    ("type", {"text": "Ich komme\n"}, Target("neueapp.exe", "Neue App", "Nachricht an Tobias", "edit"), ASK),
    ("key", {"text": "Return"}, Target("WhatsApp.Root.exe", "WhatsApp", "Suche", "edit"), ALLOWED),  # Suchen ist kein Schreiben
    ("key", {"text": "Return"}, Target("msedgewebview2.exe", "App", "Text", "edit"), ASK),
    ("key", {"text": "Return"}, Target("chrome.exe", "YouTube", "Suchen", "combobox"), ALLOWED),
    ("key", {"text": "alt+F4"}, Target("mspaint.exe", "Unbenannt - Paint", "Zeichenfläche", "pane"), ALLOWED),
    ("key", {"text": "alt+F4"}, Target("explorer.exe", "", "Desktop", "list"), ASK),
    ("left_click", {}, Target("mspaint.exe", "Paint", "Nicht speichern", "button"), ASK),
    ("left_click", {}, Target("mspaint.exe", "Paint", "Speichern", "button"), ALLOWED),
])
def test_pfoertner_einsatz(aktion, daten, lage, soll):
    assert check(aktion, daten, lage, R).kind == soll


@pytest.mark.parametrize("satz,art,teile", [
    ("Lese vor.", "vorlesen", ()), ("Lies mal vor", "vorlesen", ()), ("Kannst du das vorlesen?", "vorlesen", ()),
    ("lies mir das bitte vor", "vorlesen", ()), ("Lies die Mail von Tom vor und antworte ihm", "frei", ()),
    ("Was hat das gekostet?", "kosten", ()), ("Wie viel hat das bisher gekostet", "kosten", ()), ("Kosten", "kosten", ()),
    ("Wie viel kostet ein iPhone?", "frei", ()), ("Schalte auf Abo", "weg", ("abo",)), ("Wechsle zur API!", "weg", ("api",)),
    ("Schalte das Licht aus", "frei", ()), ("lese vorr", "vorlesen", ())])
def test_weiche_einsatz(satz, art, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


def test_anweisungen_im_zwischenspeicher_und_abbruch_im_verlauf(tmp_path):
    w = bau()
    w.hands.weg = False
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("ok")))
    h = hirn(tmp_path, k, w)
    w.stop.set()
    assert h.run_task("Schreib Tobias").kind == "gestoppt"
    w.stop.clear()
    h.run_task("mach weiter")
    a = k.anfragen[-1]
    assert a["system"][0]["cache_control"] == {"type": "ephemeral"} and "abgebrochen" in a["messages"][0]["content"][1]["text"]


def test_bericht_mehrere(tmp_path):
    from morph.tasks import report
    p = EventLog(tmp_path / "p.jsonl")
    for i in range(3):
        p.write("satz", taste=True, laenge=i)
        p.write("aufruf", name=f"klick{i}")
        p.write("ende", art="fertig", runden=1, usd=0.1, sekunden=1)
    t = report.format_entries(report.last_tasks(report.read_entries(tmp_path / "p.jsonl"), 2))
    assert "klick1" in t and "klick2" in t and "klick0" not in t


def test_modell_wechsel_und_merken(tmp_path):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    assert configuration.save_value(tmp_path / "einstellungen.toml", "gehirn", "modell", "claude-haiku-5-5")
    assert configuration.save_value(tmp_path / "einstellungen.toml", "gehirn", "schnell", True)
    k = configuration.read(tmp_path)
    assert k["gehirn"]["modell"] == "claude-haiku-5-5" and k["gehirn"]["schnell"] is True and k["ohr"]["modell"] == "large-v3-turbo"
    assert understanding.understand("Nimm Haiku", KENNT).parts == ("haiku",) and understanding.understand("Schneller Modus aus", KENNT).parts == ("aus",)


def test_zusaetze_folgen_dem_modell(tmp_path):
    w = bau()
    h = hirn(tmp_path, at.Klient(), w)
    h.config = {**K.values, "gehirn": {**K["gehirn"], "modell": "claude-opus-5-5", "schnell": True}}
    assert h.extras["speed"] == "fast"
    h.config["gehirn"]["modell"] = "claude-haiku-5-5"
    assert "speed" not in h.extras and "fallbacks" not in h.extras


def test_klemmende_sprechtaste():
    import time as t
    from morph.desktop.windows import TalkKey, TALK_KEYS
    zustand = {"an": True}
    s = TalkKey("rshift", stuck_after=0.05, read=lambda n: zustand["an"])
    assert s() is True
    t.sleep(0.08)
    assert s() is False and s.is_stuck
    zustand["an"] = False
    assert s() is False and not s.is_stuck
    zustand["an"] = True
    assert s() is True
    assert "rshift" in TALK_KEYS and "lctrl" not in TALK_KEYS and "capslock" not in TALK_KEYS


@pytest.mark.parametrize("satz,art,teile", [
    ("Schliesse Paint", "schliessen", ("paint",)), ("Mach Chrome zu", "schliessen", ("chrome",)),
    ("Schließe bitte Spotify", "schliessen", ("spotify",)), ("Mach Chrome auf", "oeffnen", ("chrome",)),
    ("Schliesse Paint und öffne YouTube", "frei", ()), ("Mach mal Pause", "frei", ())])
def test_schliessen(satz, art, teile):
    b = understanding.understand(satz, {"paint", "chrome", "spotify"}.__contains__)
    assert (b.kind, b.parts) == (art, teile)


def test_ohr_verwirft_aufnahme_einer_klemmenden_taste():
    import numpy as np
    from morph.audio import hearing
    taste = {"an": True}
    o = hearing.Ear(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: taste["an"])
    gesehen = []
    o._hand_over = lambda ton, mit, *eigen: gesehen.append(len(ton))
    bloecke = [True] * (46 * 16000 // 480) + [False] * 3
    def naechster():
        if not bloecke:
            raise SystemExit
        taste["an"] = bloecke.pop(0)
        return np.full(480, 0.05, np.float32)
    o._sound = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen == []


@pytest.mark.parametrize("satz,soll", [("Ab schicken.", "ja"), ("Abschicke!", "ja"), ("Schicks ab", "ja"),
                                       ("Nicht abschicken", "nein"), ("Nein, nicht senden", "nein"), ("verwerfe", "nein"),
                                       ("Schreib noch abschicken rein und dann warte", ""), ("Okay", ""), ("Morph", "")])
def test_freigabe_duldet_hoerfehler(satz, soll):
    assert understanding.approval_word(satz) == soll


def test_bericht_zeigt_erlaubte_klicks(tmp_path):
    from morph.tasks import report
    p = EventLog(tmp_path / "p.jsonl")
    p.write("satz", taste=False, laenge=5)
    p.write("pfoertner", aktion="left_click", art="erlaubt", grund="", prozess="WhatsApp.Root.exe", typ="button", ziel="", lesbar=True)
    p.write("ende", art="fertig", runden=1, usd=0.1, sekunden=1)
    assert "prozess=WhatsApp.Root.exe" in report.format_entries(report.last_tasks(report.read_entries(tmp_path / "p.jsonl")))


def test_ohr_meldet_stilles_mikrofon():
    import numpy as np
    from morph.audio import hearing
    taste = {"an": True}
    hinweise, gesehen = [], []
    o = hearing.Ear(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: taste["an"], on_hint=hinweise.append)
    o._hand_over = lambda ton, mit, *eigen: gesehen.append(len(ton))
    bloecke = [True] * 60 + [False] * 2
    def naechster():
        if not bloecke:
            raise SystemExit
        taste["an"] = bloecke.pop(0)
        return np.full(480, 0.0005, np.float32)
    o._sound = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen == [] and len(hinweise) == 1 and "Stille" in hinweise[0]


def test_dirigent_aufbau_setzt_alles():
    """Der Windows-Teil läuft hier nie; darum prüft dieser Test den Bauplan des Programms statt es zu starten.
    Am 20.12. 22:44 fehlte self.arbeit, weil eine Methode mitten in __init__ gerutscht war."""
    import ast
    klassen = [ast.parse(quelle).body[0] for quelle in main_class_sources().values()]
    methoden = {f.name: f for klasse in klassen for f in klasse.body if isinstance(f, ast.FunctionDef)}
    teile = [methoden["__init__"]]
    teile += [methoden[c.func.attr] for c in ast.walk(teile[0]) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name) and c.func.value.id == "self" and c.func.attr.startswith(("_build", "_connect", "_mark", "_prepare"))]
    gesetzt = {z.attr for teil in teile for z in ast.walk(teil) if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Store)}
    ueberall = {z.attr for f in methoden.values() for z in ast.walk(f) if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Store)}
    gelesen = {z.attr for f in methoden.values() for z in ast.walk(f)
               if isinstance(z, ast.Attribute) and isinstance(z.ctx, ast.Load) and isinstance(z.value, ast.Name) and z.value.id == "self"}
    fehlt = gelesen - ueberall - set(methoden) - {"windows", "config"}
    assert {"work", "ear", "brain", "ways", "way", "stop", "voice", "stage", "tools", "approval_card"} <= gesetzt
    assert not fehlt, f"gelesen, aber nirgends gesetzt: {fehlt}"


def test_whatsapp_ablauf_vom_20_12():
    """Nachgestellt nach dem Bericht von 22:13 bis 22:14: Chat anklicken, ins Feld klicken, tippen, auf Senden klicken."""
    w = bau()
    p = {k: w.view.to_screen(*k) for k in [(140, 217), (1100, 760), (1517, 760)]}
    w.hands.unter[p[(140, 217)]] = Target("WhatsApp.Root.exe", "WhatsApp", "", "pane")
    w.hands.unter[p[(1100, 760)]] = Target("WhatsApp.Root.exe", "WhatsApp", "WhatsApp", "document")
    w.hands.unter[p[(1517, 760)]] = Target("WhatsApp.Root.exe", "WhatsApp", "WhatsApp", "document")
    w.hands.fokus = Target("WhatsApp.Root.exe", "WhatsApp", "", "pane")
    e = w.run_round([at.ruf("left_click", True, coordinate=[140, 217]), at.ruf("left_click", True, coordinate=[1100, 760]),
                 at.ruf("type", True, text="Ich komme in zwei Minuten")])
    assert not any(x.get("is_error") for x in e) and w.approval_card.fragen == []  # Chat öffnen und tippen: ohne Karte
    e = w.run_round([at.ruf("left_click", True, coordinate=[1517, 760])])
    assert e[0]["is_error"] and len(w.approval_card.fragen) == 1  # Senden: Karte, und ohne Ja passiert nichts
    assert [t for t in w.hands.taten() if t[0] == "left_click"] == [("left_click", *p[(140, 217)], ""), ("left_click", *p[(1100, 760)], "")]


@pytest.mark.parametrize("satz,teile", [("Wechsel bitte auf Sonnet!", ("sonnet",)), ("Auf Opus wechseln", ("opus",)),
                                        ("Nimm doch mal Haiku", ("haiku",)), ("Schalte bitte auf Sonnet um", ("sonnet",))])
def test_modell_mit_fuellwoertern(satz, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == ("modell", teile)


def test_merke_legt_fehlende_zeile_an(tmp_path):
    d = tmp_path / "e.toml"
    d.write_text('[gehirn]\nmodell = "x"\n\n[ohr]\nmodell = "large-v3-turbo"\nsprache = "de"\n', encoding="utf-8")
    assert configuration.save_value(d, "ohr", "modell_cpu", "large-v3-turbo")
    import tomllib
    k = tomllib.loads(d.read_text(encoding="utf-8"))
    assert k["ohr"]["modell_cpu"] == "large-v3-turbo" and k["gehirn"] == {"modell": "x"} and k["ohr"]["sprache"] == "de"


def test_schalte_auf_lokal():
    assert understanding.understand("Schalte bitte auf lokal", KENNT).parts == ("lokal",)
    assert understanding.understand("Wechsle zu Ollama", KENNT).parts == ("lokal",)


@pytest.mark.parametrize("satz,art,teile", [
    ("Kannst du bitte auf Sonnet switchen?", "modell", ("sonnet",)), ("Bitte wechsle auf Abo-Kontingent.", "weg", ("abo",)),
    ("Geh zurück auf die API", "weg", ("api",)), ("Stell dich auf lokal um", "weg", ("lokal",)),
    ("Kannst du im Browser auf Sonnet umstellen", "frei", ()),
    ("Öffne im Browser die API-Doku von Anthropic und such nach Abo", "frei", ()), ("Schalte das Licht aus", "frei", ()),
    ("Stell im Brave das Abo um", "frei", ())])
def test_umstellen_freier(satz, art, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


def test_werkzeug_einstellung():
    w = bau()
    w.brain.change_setting = lambda was, wert: f"{was}={wert}"
    assert w.run_round([at.ruf("einstellung", was="modell", wert="sonnet")])[0]["content"].startswith("modell=sonnet")
    assert w.run_round([at.ruf("einstellung", was="modell", wert="abo")])[0]["is_error"]
    assert w.run_round([at.ruf("einstellung", was="weg", wert="lila")])[0]["is_error"]


@pytest.mark.parametrize("text,lage,soll", [
    ("alt+F4", Target("WindowsTerminal.exe", "Morph läuft (nicht anfassen)"), FORBIDDEN),
    ("alt+F4", Target("WindowsTerminal.exe", "PowerShell"), ASK), ("ctrl+c", Target("powershell.exe", "PowerShell"), ASK),
    ("ctrl+d", Target("pwsh.exe", "PowerShell"), ASK), ("Up", Target("cmd.exe", "Eingabeaufforderung"), ALLOWED),
    ("alt+F4", Target("mspaint.exe", "Paint"), ALLOWED)])
def test_terminals_geschuetzt(text, lage, soll):
    assert check("key", {"text": text}, lage, R).kind == soll


def test_eigenes_fenster_am_titel():
    w = bau()
    w.hands.fokus = Target("WindowsTerminal.exe", "Morph läuft (nicht anfassen)")
    e = w.run_round([at.ruf("key", True, text="alt+F4")])
    assert e[0]["is_error"] and "fenster" in e[0]["content"] and w.hands.taten() == []


def test_verbrauch_im_ergebnis(tmp_path):
    w = bau()
    e = hirn(tmp_path, at.Klient(at.antwort(at.ruf("wait", True, duration=0)), at.antwort(at.text("ok"))), w).run_task("x")
    assert (e.tokens_in, e.tokens_out, e.api_value) == (6000, 200, None)


def test_auftrag_mit_markierung_hat_ausschnitt(tmp_path):
    w = bau()
    k = at.Klient(at.antwort(at.text("Das ist der Newton-Schritt.")))
    e = hirn(tmp_path, k, w).run_task("Was ist das?", marking=(100, 100, 400, 300))
    inhalt = k.anfragen[0]["messages"][0]["content"]
    assert e.kind == "fertig" and [b["type"] for b in inhalt] == ["image", "image", "text"]
    assert "umkreist" in inhalt[2]["text"] and inhalt[2]["text"].rstrip().endswith("Auftrag: Was ist das?")


def test_mausweg_logik():
    from morph.desktop.windows import MousePath
    m = MousePath()
    assert m.on_event(m.DOWN, 10, 10, False) is False  # aus: alles geht an die Programme
    m.active = True
    assert m.on_event(m.DOWN, 10, 10, True) is False  # eigene, eingespielte Klicks laufen durch
    assert m.on_event(m.DOWN, 10, 10, False) is True
    assert m.on_event(m.MOVED, 11, 10, False) is False and m.stroke() == [(10, 10)]  # zu nah, Zeiger bewegt sich trotzdem
    for x in range(20, 200, 20):
        m.on_event(m.MOVED, x, 50, False)
    assert len(m.stroke()) == 10 and m.pressed
    assert m.on_event(m.UP, 200, 50, False) is True and not m.pressed
    assert m.take_finished() == [[(10, 10)] + [(x, 50) for x in range(20, 200, 20)]] and m.take_finished() == []
    m.on_event(m.DOWN, 5, 5, False)
    m.on_event(m.MOVED, 50, 50, False)
    m.switch_off()  # Taste los, Maus noch unten: der Strich zählt trotzdem
    assert m.take_finished() == [[(5, 5), (50, 50)]] and m.on_event(m.DOWN, 1, 1, False) is False


def test_eigenes_fenster_vorn_heisst_nicht_gesperrt():
    w = bau()
    w.hands.vorn = Target("WindowsTerminal.exe", "Morph läuft (nicht anfassen)")
    e = w.run_round([at.ruf("elemente")])
    assert e[0]["is_error"] and "Fenster von Morph" in e[0]["content"] and "gesperrt" not in e[0]["content"]


@pytest.mark.parametrize("satz,art,teile", [
    ("Nimm das zweite Konto", "konto", (configuration.SECOND_ACCOUNT,)), ("Wechsle aufs Zweitkonto", "konto", (configuration.SECOND_ACCOUNT,)),
    ("Zurück auf mein privates Konto", "konto", ("privat",)), ("Öffne mein Bankkonto", "frei", ())])
def test_konto_befehle(satz, art, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


def test_werkzeug_einstellung_konto():
    w = bau()
    w.brain.change_setting = lambda was, wert: f"{was}={wert}"
    z = configuration.SECOND_ACCOUNT
    assert w.run_round([at.ruf("einstellung", was="konto", wert=z)])[0]["content"].startswith(f"konto={z}")
    assert w.run_round([at.ruf("einstellung", was="weg", wert="api")])[0]["content"].startswith("weg=api")
    for was, wert in (("konto", "opus"), ("modell", "abo"), ("weg", "privat")):
        assert w.run_round([at.ruf("einstellung", was=was, wert=wert)])[0]["is_error"]


def test_abo_zweitkonto_eigener_ordner(monkeypatch):
    from morph.brain.subscription_brain import environment
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x" * 30)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/irgendwo")
    assert "ANTHROPIC_API_KEY" not in environment() and "CLAUDE_CONFIG_DIR" not in environment()
    assert environment(configuration.SECOND_ACCOUNT)["CLAUDE_CONFIG_DIR"].endswith(f".claude-{configuration.SECOND_ACCOUNT}")


def test_zeichnungen_mit_dauer_und_liste(tmp_path):
    w = bau()
    w.run_round([at.ruf("zeichne", formen=[{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50, "text": "Newton-Schritt"}], dauer_s=300)])
    post = [p for p in w.stage.post if p["art"] == "marken"][-1]  # zeigt auf eine Stelle: haftet dort (sticky_marks.py)
    assert post["dauer_ms"] == 300000 and "kreis bei 10,10 bis 90,50 mit Schild 'Newton-Schritt'" in w.drawings_text()
    k = at.Klient(at.antwort(at.text("Das ist der Startwert.")))
    hirn(tmp_path, k, w).run_task("Und was ist das?", marking=(0, 0, 200, 200))
    assert "Newton-Schritt" in k.anfragen[0]["messages"][0]["content"][-1]["text"]
    w.drawings = [(0.0, 1.0, {"form": "linie", "x": 1, "y": 1, "x2": 2, "y2": 2})]  # längst verblasst
    assert w.drawings_text() == ""


def test_debug_zeigt_jede_zeile():
    gesehen = []
    p = EventLog(None, echo=gesehen.append)
    p.write("pfoertner", aktion="left_click", art="fragen", text="geheim")
    assert len(gesehen) == 1 and "pfoertner" in gesehen[0] and "fragen" in gesehen[0] and "geheim" not in gesehen[0]



def test_browser_fragt_nur_nach_tippen_ins_formular():
    w = bau(ja=False)
    p = w.view.to_screen(300, 300)
    w.hands.unter[p] = Target("brave.exe", "YouTube", "", "document")
    assert "is_error" not in w.run_round([at.ruf("left_click", True, coordinate=[300, 300])])[0] and w.approval_card.fragen == []
    w.hands.fokus = Target("brave.exe", "YouTube", "Suchen", "edit")
    w.run_round([at.ruf("type", True, text="lofi")])  # Suchfeld: zählt nicht als Formular
    assert "is_error" not in w.run_round([at.ruf("left_click", True, coordinate=[300, 300])])[0] and w.approval_card.fragen == []
    w.hands.fokus = Target("brave.exe", "Kontakt", "Ihre Anfrage", "edit")
    w.run_round([at.ruf("type", True, text="Hallo")])
    assert w.run_round([at.ruf("left_click", True, coordinate=[300, 300])])[0]["is_error"] and len(w.approval_card.fragen) == 1


def test_bildschirm_folgt_dem_vorderen_fenster():
    w = bau(schirme=((-1680, 0, 1680, 1050), (0, 0, 3440, 1440)))
    w.eyes.switch_to = lambda x, y: (setattr(w.eyes, "nr", 0), True)[1] if x < 0 else False
    w.hands.front_centre = lambda: (-800, 500)
    e = w.run_round([at.ruf("webseite", url="https://www.youtube.com/")])
    assert "anderen Bildschirm" in e[0]["content"][0]["text"] and w.stage.post[-1]["links"] == -1680


# -- "Denk gründlich" / "Denk schnell" (21.12.) -------------------------------------------------------------------------
@pytest.mark.parametrize("satz,art,teile", [
    ("Denk gründlich", "denken", ("high",)), ("Denk gründlicher nach!", "denken", ("high",)), ("Denk schnell.", "denken", ("low",)),
    ("Denk wieder schnell", "denken", ("low",)), ("Ab jetzt gründlich denken", "denken", ("high",)),
    ("Denk mal länger nach", "denken", ("high",)), ("Überleg genauer", "denken", ("high",)),
    ("Denk gründlich darüber nach und mal mir ein Bild", "frei", ()), ("Denk schnell an Mama", "frei", ()),
    ("Schneller Modus an", "schnell", ("an",))])
def test_denken_befehl(satz, art, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


@pytest.mark.parametrize("satz,wert,weg", [("Denk ab jetzt immer gründlich", "high", "abo"), ("Denk schnell", "low", "api"), ("Denk immer gründlich", "high", "lokal")])
def test_denken_stellt_um_und_merkt(tmp_path, monkeypatch, satz, wert, weg):
    from morph.core.orchestrator import Morph
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    d = object.__new__(Morph)  # ohne Windows: nur was fest() und einstellen() brauchen
    d.config, d.log, d.way, d.stage, d.voice = configuration.read(tmp_path), EventLog(None), weg, at.Buehne(), at.Mund()
    d.figure = at.figur(d.stage)
    assert d.run_fixed(understanding.understand(satz, KENNT)) is True
    assert d.config["gehirn"]["gruendlichkeit"] == wert and configuration.read(tmp_path)["gehirn"]["gruendlichkeit"] == wert
    assert d.voice.said and ("gründlich" if wert == "high" else "schnell") in d.voice.said[-1]
    assert ("lokale Modell" in d.voice.said[-1]) is (weg == "lokal")



def test_merke_legt_fehlende_tabelle_an(tmp_path):
    from morph.common import configuration as km
    import tomllib
    d = tmp_path / "einstellungen.toml"
    d.write_text('[ohr]\nmodell = "x"   # Kommentar\n', encoding="utf-8")
    assert km.save_value(d, "schwarm", "weg", "abo") is True
    assert km.save_value(d, "schwarm", "weg", "api") is True
    roh = tomllib.loads(d.read_text(encoding="utf-8"))
    assert roh["schwarm"]["weg"] == "api" and roh["ohr"]["modell"] == "x" and "# Kommentar" in d.read_text(encoding="utf-8")


@pytest.mark.parametrize("satz,soll", [
    ("Schaltet bitte auf das Privatkonto und auf Opus.", [("konto", "privat"), ("modell", "opus")]),
    ("Nimm Sonnet und das zweite Konto", [("modell", "sonnet"), ("konto", configuration.SECOND_ACCOUNT)]),
    ("Schalte auf Abo und nimm Opus", [("weg", "abo"), ("modell", "opus")]),
])
def test_mehrere_einstellungen_in_einem_satz(satz, soll):
    from morph.language import understanding as w
    b = w.understand(satz, lambda n: False)
    assert b.kind == "mehrere" and [(t.kind, t.parts[0]) for t in b.parts] == soll


@pytest.mark.parametrize("satz", ["Bitte auf das Privatkonto schalten.", "Schalte aufs Privatkonto", "zurück aufs private Konto"])
def test_privatkonto_als_ein_wort(satz):
    from morph.language import understanding as w
    b = w.understand(satz, lambda n: False)
    assert b.kind == "konto" and b.parts == ("privat",)


@pytest.mark.parametrize("satz", ["Öffne Paint und mal ein Haus", "Such Opus und Sonnet auf YouTube und spiel das erste Video",
                                  "Schreib im Editor Opus und Sonnet"])
def test_und_ohne_reine_einstellungen_bleibt_auftrag(satz):
    from morph.language import understanding as w
    assert w.understand(satz, lambda n: False).kind != "mehrere"

