import contextlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.brain.tool_service import SCREEN_TOOLS, ToolService, tool_descriptions  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

K = configuration.read()


def bau(ja=False):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


@pytest.fixture
def dienst():
    w = bau()
    d = ToolService(w, EventLog(None), max_calls=5).start()
    yield d
    d.close()


def post(d, daten, token=True, kopf=None):
    anfrage = urllib.request.Request(d.url, data=json.dumps(daten).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                                              **({"Authorization": f"Bearer {d.token}"} if token else {}), **(kopf or {})})
    try:
        with urllib.request.urlopen(anfrage, timeout=5) as r:
            roh = r.read()
            return r.status, (json.loads(roh) if roh else None)
    except urllib.error.HTTPError as e:
        return e.code, None


def rufe(d, name, **argumente):
    code, a = post(d, {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": argumente}})
    assert code == 200
    return a["result"]


def test_handschlag_und_liste(dienst):
    code, a = post(dienst, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}})
    assert code == 200 and a["result"]["protocolVersion"] == "2025-06-18" and "tools" in a["result"]["capabilities"]
    assert post(dienst, {"jsonrpc": "2.0", "method": "notifications/initialized"}) == (202, None)
    namen = {t["name"]: t for t in post(dienst, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})[1]["result"]["tools"]}
    assert {"screenshot", "left_click", "type", "oeffne", "zeichne"} <= set(namen) and "left_mouse_down" not in namen
    assert namen["left_click_drag"]["inputSchema"]["required"] == ["start_coordinate", "coordinate"]
    assert namen["left_click"]["inputSchema"]["properties"]["coordinate"]["maxItems"] == 2
    assert post(dienst, {"jsonrpc": "2.0", "id": 3, "method": "gibtsnicht"})[1]["error"]["code"] == -32601


def test_ohne_token_oder_aus_dem_browser_nichts(dienst):
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
    assert post(dienst, init, token=False)[0] == 401
    assert post(dienst, init, kopf={"Authorization": "Bearer falsch"})[0] == 401
    assert post(dienst, init, kopf={"Origin": "https://boese.tld"})[0] == 403
    try:
        urllib.request.urlopen(urllib.request.Request(dienst.url, headers={"Authorization": f"Bearer {dienst.token}"}), timeout=5)
        assert False, "GET muss 405 geben"
    except urllib.error.HTTPError as e:
        assert e.code == 405


def test_klick_geht_durch_pfoertner_und_bringt_bild(dienst):
    w = dienst.tools
    r = rufe(dienst, "left_click", coordinate=[w.view.image_width // 2, w.view.image_height // 2])
    assert r["isError"] is False and r["content"][-1]["type"] == "image" and r["content"][-1]["mimeType"] == "image/jpeg"
    art, x, y, _ = w.hands.taten()[0]
    assert art == "left_click" and abs(x - 1280) <= 2 and abs(y - 720) <= 2


def test_passwortfeld_gesperrt(dienst):
    w = dienst.tools
    w.hands.fokus = Target("chrome.exe", "Login", "Passwort", "edit", True)
    r = rufe(dienst, "type", text="geheim")
    assert r["isError"] is True and w.hands.taten() == []


def test_senden_fragt_karte(dienst):
    w = dienst.tools
    p = w.view.to_screen(100, 100)
    w.hands.unter[p] = Target("chrome.exe", "Gmail", "Senden", "button")
    r = rufe(dienst, "left_click", coordinate=[100, 100])
    assert r["isError"] is True and len(w.approval_card.fragen) == 1 and w.hands.taten() == []


def test_stopp_und_grenze(dienst):
    w = dienst.tools
    w.stop.set()
    r = rufe(dienst, "left_click", coordinate=[5, 5])
    assert r["isError"] and "Angehalten" in r["content"][0]["text"] and dienst.stopped
    assert rufe(dienst, "screenshot")["isError"]  # bleibt angehalten bis zum nächsten Auftrag
    w.stop.clear()
    dienst.new_task()
    for _ in range(5):
        assert rufe(dienst, "cursor_position")["isError"] is False
    assert rufe(dienst, "cursor_position")["isError"] and "Aktionen" in dienst.stopped
    assert rufe(dienst, "tanze")["isError"]


def test_alle_kasten_werkzeuge_haben_beschreibung():
    from morph.brain.tool_service import DESCRIPTIONS
    from morph.tools.tool_list import OWN_TOOLS
    assert set(SCREEN_TOOLS) <= set(DESCRIPTIONS) and len(tool_descriptions()) == len(SCREEN_TOOLS) + len(OWN_TOOLS)


# -- AboHirn mit einem nachgebauten Claude Code -----------------------------------------------------------------------
ERSATZ = r'''
import json, sys, time, urllib.request
args = sys.argv[1:]
open(sys.argv[0] + ".args", "a").write(json.dumps(args) + "\n")
if open(sys.argv[0] + ".modus").read() == "alt" and "--effort" in args:
    print("error: unknown option '--effort'", file=sys.stderr); sys.exit(1)
prompt = sys.stdin.read()
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["dirigent"]
assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args and args[args.index("--permission-mode") + 1] == "dontAsk"
assert "ANTHROPIC_API_KEY" not in __import__("os").environ
modus = open(sys.argv[0] + ".modus").read()
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r))["result"]
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
if modus == "login":
    print("Invalid API key · Please run /login", file=sys.stderr); sys.exit(1)
if modus == "haengt":
    time.sleep(30)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Ich klicke."},
      {"type": "tool_use", "id": "t1", "name": "mcp__dirigent__left_click", "input": {}}]}}), flush=True)
r = tool("left_click", coordinate=[10, 10])
print(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result"}]}}), flush=True)
ergebnis = {"type": "result", "subtype": "success", "is_error": False, "result": "Geklickt. " + ("Auftrag: spiel" in prompt and "P" or "-"),
            "num_turns": 2, "total_cost_usd": 0.0123}
if modus == "limit":
    ergebnis = {"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "Claude usage limit reached"}
print(json.dumps(ergebnis), flush=True)
'''


@pytest.fixture
def ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-darf-nicht-durch")
    skript = tmp_path / "claude_ersatz.py"
    skript.write_text(ERSATZ)

    def bau_hirn(modus="ok", k=K):
        (tmp_path / "claude_ersatz.py.modus").write_text(modus)
        w = bau()
        gemeldet = []
        h = subscription_brain.SubscriptionBrain(w, k, EventLog(tmp_path / "p.jsonl"), tmp_path, report=gemeldet.append, claude=[sys.executable, str(skript)])
        return h, w, gemeldet
    yield bau_hirn


def test_abo_auftrag(ersatz, tmp_path):
    h, w, gemeldet = ersatz()
    e = h.run_task("spiel Jazz")
    assert (e.kind, e.text, e.usd, e.rounds) == ("fertig", "Geklickt. P", 0.0, 1) and gemeldet == ["Ich klicke."]
    assert w.hands.taten()[0][0] == "left_click"
    assert not list((tmp_path / "abo").glob("mcp-*.json"))  # Token-Datei wieder weg
    zeilen = [json.loads(z) for z in (tmp_path / "p.jsonl").read_text().splitlines()]
    assert zeilen[-1]["weg"] == "abo" and zeilen[-1]["abo_kosten_usd"] == 0.0123
    assert h.history[-1][1:] == ("spiel Jazz", "Geklickt. P")
    h.service.close()


@pytest.mark.parametrize("modus,art,wort", [("login", "fehler", "angemeldet"), ("limit", "fehler", "Kontingent")])
def test_abo_fehler(ersatz, modus, art, wort):
    h, _, _ = ersatz(modus)
    e = h.run_task("x")
    assert e.kind == art and wort in e.text
    h.service.close()


def test_abo_notstopp_beendet_claude(ersatz):
    h, w, _ = ersatz("haengt")
    threading.Timer(0.5, w.stop.set).start()
    t = time.monotonic()
    e = h.run_task("x")
    assert e.kind == "gestoppt" and time.monotonic() - t < 6
    h.service.close()


def test_abo_ohne_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: None)
    w = bau()
    h = subscription_brain.SubscriptionBrain(w, K, EventLog(None), tmp_path)
    assert h.run_task("x").text == "Claude Code ist auf diesem PC nicht installiert."
    h.service.close()


def test_befehl_ohne_eingebaute_werkzeuge(tmp_path):
    b = subscription_brain.command_line(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json")
    assert b[b.index("--tools") + 1] == "" and b[b.index("--allowedTools") + 1] == "mcp__dirigent__*" and "--strict-mcp-config" in b


def test_umgebung_ohne_schluessel(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "y")
    u = subscription_brain.environment()
    assert "ANTHROPIC_API_KEY" not in u and "CLAUDE_CODE_OAUTH_TOKEN" not in u and "PATH" in u


# -- Gründlichkeit auf dem Abo-Weg (--effort) ---------------------------------------------------------------------------
def mit(gruendlichkeit):
    return configuration.Config({**K.values, "gehirn": {**K["gehirn"], "gruendlichkeit": gruendlichkeit}}, K.rules)


@pytest.mark.parametrize("wert,soll", [("high", ["--effort", "high"]), ("low", ["--effort", "low"]), ("max", ["--effort", "max"]),
                                       (None, []), ("sehr", []), ("--verbose", [])])
def test_befehl_mit_effort(tmp_path, wert, soll):
    b = subscription_brain.command_line(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", wert)
    assert b[b.index("--model") + 2:] == soll and b[b.index("--model") + 1] == "claude-opus-5-5"


def args_der_laeufe(tmp_path):
    return [json.loads(z) for z in (tmp_path / "claude_ersatz.py.args").read_text().splitlines()]


@pytest.mark.parametrize("wert", ["high", "low"])
def test_abo_gibt_gruendlichkeit_mit(ersatz, tmp_path, wert):
    h, _, _ = ersatz(k=mit(wert))
    assert h.run_task("mal ein Bild").kind == "fertig"
    a = args_der_laeufe(tmp_path)[-1]
    assert a[a.index("--effort") + 1] == wert  # seit 21.12. auch "low": schneller als die Vorgabe von Claude Code
    h.service.close()


def test_abo_alte_fassung_ohne_effort(ersatz, tmp_path):
    h, w, _ = ersatz("alt", k=mit("high"))
    e = h.run_task("mal ein Bild")
    assert e.kind == "fertig" and h.without_effort is True
    laeufe = args_der_laeufe(tmp_path)
    assert len(laeufe) == 2 and "--effort" in laeufe[0] and "--effort" not in laeufe[1]
    assert [t[0] for t in w.hands.taten()] == ["left_click"]  # genau einmal gehandelt
    h.run_task("nochmals")
    assert "--effort" not in args_der_laeufe(tmp_path)[-1] and len(args_der_laeufe(tmp_path)) == 3
    h.service.close()


def test_effort_unbekannt_nur_bei_dieser_meldung():
    assert subscription_brain.effort_unknown("error: unknown option '--effort'")
    assert not subscription_brain.effort_unknown("Invalid API key · Please run /login") and not subscription_brain.effort_unknown("unknown option '--foo'")


# -- "Wie viel Kontingent habe ich noch?" (22.12.) -----------------------------------------------------------------------------------
def test_kontingent_in_einem_satz():
    import datetime as dt
    jetzt = dt.datetime(2026, 12, 22, 16, 0).timestamp()
    in2h, do = dt.datetime(2026, 12, 22, 18, 30).timestamp(), dt.datetime(2026, 12, 24, 9, 0).timestamp()
    stand = {"status": "allowed", "resetsAt": in2h, "rateLimitType": "five_hour",
             "unifiedWindows": {"five_hour": {"utilization": 0.01, "resetsAt": in2h, "status": "allowed"}, "seven_day": {"utilization": 0.4, "resetsAt": do}}}
    assert subscription_brain.quota_sentence(stand, jetzt) == "Stand nach dem letzten Auftrag: 1 Prozent vom 5-Stunden-Fenster verbraucht (neu ab 18:30 Uhr), 40 Prozent von der Woche verbraucht (neu ab Donnerstag 09:00 Uhr)."
    spaeter = subscription_brain.quota_sentence(stand, in2h + 60)
    assert "seither erneuert" in spaeter and "1 Prozent" not in spaeter  # eine alte Zahl wäre falsch
    assert "aufgebraucht (neu ab 18:30 Uhr)" in subscription_brain.quota_sentence({"status": "rejected", "resetsAt": in2h}, jetzt)


@pytest.mark.parametrize("stand", [None, {}, [1], "x", {"status": None}, {"status": ["x"], "rateLimitType": {}, "resetsAt": 1e300}, {"unifiedWindows": [1]}, {"unifiedWindows": {"five_hour": None, "seven_day": 3}},
                                   {"unifiedWindows": {"five_hour": {"utilization": "viel", "resetsAt": "morgen"}, "seven_day": {"utilization": float("nan"), "resetsAt": float("inf")}}},
                                   {"unifiedWindows": {"five_hour": {"utilization": True, "resetsAt": -5}}}, {"status": "allowed_warning"}])
def test_kontingent_mit_fremden_feldern_stuerzt_nie_ab(stand):
    satz = subscription_brain.quota_sentence(stand)
    assert satz.endswith(".") and "Prozent" not in satz and ("nach dem nächsten Auftrag" in satz or "noch Kontingent da" in satz)


# -- Woran es scheiterte: je Meldung der passende Grund, beim Kontingent mit Uhrzeit (24.12., 02:32 und 17:55) ---------------------------------
JETZT = __import__("datetime").datetime(2026, 12, 24, 17, 55)  # ein Donnerstag
LEER = "Das Abo-Kontingent ist gerade aufgebraucht."


@pytest.mark.parametrize("meldung, kennwort, satz", [
    ("You've hit your 5-hour limit · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("You've hit your session limit · resets 11:30pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 23:30 Uhr geht es wieder."),
    ("You've hit your 5-hour limit · resets 3:40am (Europe/Berlin)", "kontingent", f"{LEER} Ab 03:40 Uhr geht es wieder."),
    ("You've hit your weekly limit · resets Dec 27, 9am (Europe/Berlin)", "kontingent", f"{LEER} Ab Sonntag 09:00 Uhr geht es wieder."),
    ("Claude usage limit reached", "kontingent", LEER),
    ("Server is temporarily limiting requests (not your usage limit) · Rate limited", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("API Error: Request rejected (429)", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("API Error: Request rejected (429) · This request would exceed your account's rate limit. Please try again later.", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("API Error: 429 This request would exceed your organization's rate limit of 40,000 input tokens per minute", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("API Error: 429 Number of request tokens has exceeded your per-minute rate limit", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("You're out of extra usage · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("Fable limit reached · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("You've hit your org's monthly spend limit · visit the usage page", "kontingent", LEER),
    ("This request exceeds your group's budget. Ask your organization's admins to raise it, or try again after it resets on Friday", "kontingent", LEER),
    ("Request exceeds the maximum allowed number of bytes", "zu_lang", "Das ist zu viel Text auf einmal. In Teilen kann es gehen."),
    ("API Error: Repeated 529 Overloaded errors", "ueberlastet", "Claude ist gerade überlastet."),
    ("Prompt is too long", "zu_lang", "Das ist zu viel Text auf einmal. In Teilen kann es gehen."),
    ("API Error: 400 input length and max_tokens exceed context limit: 197202 + 21333 > 200000", "zu_lang", "Das ist zu viel Text auf einmal. In Teilen kann es gehen."),
    ("Not logged in · Please run /login", "abgemeldet", "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen."),
    ("OAuth token has expired · Please run /login", "abgemeldet", "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen."),
    ("Credit balance is too low", "guthaben", "Auf dem Claude-Konto ist kein Guthaben."),
    ("API Error: 500 Internal server error", "unbekannt", ""),
    ("Subagent nesting limit reached", "unbekannt", ""),
    ("API Error: File size exceeds the limit for this usage", "unbekannt", ""), ("", "unbekannt", "")])
def test_jede_meldung_bekommt_ihren_eigenen_grund(meldung, kennwort, satz):
    assert subscription_brain.error_reason(meldung, now=JETZT.timestamp()) == (kennwort, satz)


def test_was_claude_code_als_zahl_meldet_gilt_vor_dem_satz():
    um = JETZT.replace(hour=21, minute=9, second=59).timestamp()
    abgelehnt = {"status": "rejected", "resetsAt": um, "rateLimitType": "five_hour"}
    assert subscription_brain.error_reason("API Error", quota=abgelehnt, now=JETZT.timestamp()) == ("kontingent", f"{LEER} Ab 21:10 Uhr geht es wieder.")  # nie eine Minute zu früh
    assert subscription_brain.error_reason("You've hit your 5-hour limit · resets 6pm", quota=abgelehnt, now=JETZT.timestamp())[1].endswith("Ab 21:10 Uhr geht es wieder.")
    assert subscription_brain.error_reason("API Error", kind="authentication_failed")[0] == "abgemeldet" and subscription_brain.error_reason("API Error", kind="rate_limit")[0] == "drossel"
    for unfug in ({"status": "rejected", "resetsAt": "bald"}, {"status": "rejected", "resetsAt": 1e300}, {"status": "rejected", "resetsAt": -4}):
        assert subscription_brain.error_reason("API Error", quota=unfug, now=JETZT.timestamp()) == ("kontingent", LEER)
    assert subscription_brain.error_reason("API Error: 500", quota={"status": "allowed", "resetsAt": um}, now=JETZT.timestamp())[0] == "unbekannt"
    assert subscription_brain.error_reason("API Error: 500", quota=abgelehnt | {"isUsingOverage": True}, now=JETZT.timestamp())[0] == "unbekannt"  # es läuft auf dazugekauftem Guthaben weiter: Daran lag es nicht


@pytest.mark.parametrize("stand", [None, {"status": "allowed", "resetsAt": 1}, {"status": "rejected", "isUsingOverage": True}])
@pytest.mark.parametrize("meldung, kennwort, satz", [
    ("Fable limit reached", "kontingent", LEER), ("Limit hit for this model · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("You're out of extra usage · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("Something new · resets 6pm (Europe/Berlin)", "kontingent", f"{LEER} Ab 18:00 Uhr geht es wieder."),
    ("The request exceeds what is allowed right now", "drossel", "Claude bremst gerade, bitte gleich nochmals."), ("Please run it again later", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("Server is temporarily limiting requests (not your usage limit)", "drossel", "Claude bremst gerade, bitte gleich nochmals.")])
def test_nennt_claude_code_die_art_geht_sie_dem_wortlaut_vor(meldung, kennwort, satz, stand):
    """Bei "rate_limit" ist es das Kontingent oder die Drosselung, nie ein zu langer Text, auch bei einem Satz, den hier noch niemand kennt."""
    assert subscription_brain.error_reason(meldung, quota=stand, kind="rate_limit", now=JETZT.timestamp()) == (kennwort, satz)


@pytest.mark.parametrize("meldung", ["You've hit your 5-hour limit · resets", "You've hit your 5-hour limit · resets 25:99", "You've hit your 5-hour limit · resets Dec 99, 9am", "You've hit your 5-hour limit · resets 0pm",
                                     "You've hit your 5-hour limit · resets Feb 30, 9am", "You've hit your 5-hour limit · resets 5:54pm"])
def test_ohne_brauchbare_uhrzeit_nennt_er_keine(meldung):
    assert subscription_brain.error_reason(meldung, now=JETZT.timestamp()) == ("kontingent", LEER)


def nur_ein_fehler(tmp_path, *zeilen):
    """Ein Claude Code, der ohne ein einziges Werkzeug scheitert."""
    alle = [{"type": "system", "subtype": "init"}, *zeilen]
    (tmp_path / "claude_ersatz.py").write_text(f"import json, sys\nsys.stdin.read()\nfor z in {alle!r}:\n    print(json.dumps(z), flush=True)\n")


@pytest.mark.parametrize("meldung, kennwort, satz", [
    ("You've hit your 5-hour limit", "kontingent", LEER), ("Server is temporarily limiting requests (not your usage limit)", "drossel", "Claude bremst gerade, bitte gleich nochmals."),
    ("Prompt is too long", "zu_lang", "Das ist zu viel Text auf einmal. In Teilen kann es gehen."),
    ("Not logged in · Please run /login", "abgemeldet", "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen."),
    ("API Error: 500", "unbekannt", "Claude Code meldet: API Error: 500")])
def test_fuenf_meldungen_fuenf_gruende_im_ganzen_auftrag(ersatz, tmp_path, meldung, kennwort, satz):
    """Bis hierher hiess jede Meldung mit "limit" oder "usage" «Kontingent aufgebraucht», auch die Drosselung, und bei "abgemeldet" las er den englischen Satz vor."""
    h, _, _ = ersatz()
    nur_ein_fehler(tmp_path, {"type": "result", "subtype": "success", "is_error": True, "result": meldung})
    e = h.run_task("x")
    h.service.close()
    assert (e.kind, e.text) == ("fehler", satz)
    assert [z["art"] for z in map(json.loads, (tmp_path / "p.jsonl").read_text().splitlines()) if z["ereignis"] == "abo_fehler"] == [kennwort]


def test_beim_leeren_kontingent_nennt_er_die_uhrzeit_in_beiden_sprachen(ersatz, tmp_path):
    import datetime as dt

    from morph.common import texts
    um = dt.datetime.now().replace(second=0, microsecond=0) + dt.timedelta(hours=1)
    h, _, _ = ersatz()
    nur_ein_fehler(tmp_path, {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": um.timestamp()}}, {"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your 5-hour limit"})
    e = h.run_task("x")
    h.service.close()
    assert (e.kind, e.text) == ("fehler", f"{LEER} Ab {um:%H:%M} Uhr geht es wieder.")
    assert texts.translate(e.text, "en") == f"Your quota is used up right now. It works again at {um:%H:%M}."
    assert texts.translate(f"{LEER} Ab Sonntag 09:00 Uhr geht es wieder.", "en") == "Your quota is used up right now. It works again on Sunday at 09:00."


def test_im_ganzen_auftrag_zaehlt_auch_die_art_an_der_antwort(ersatz, tmp_path):
    meldung = "API Error: Request rejected (429) · This request would exceed your account's rate limit. Please try again later."
    h, _, _ = ersatz()
    nur_ein_fehler(tmp_path, {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}}, {"type": "assistant", "error": "rate_limit", "message": {"content": [{"type": "text", "text": meldung}]}},
                   {"type": "result", "subtype": "success", "is_error": True, "result": meldung})
    e = h.run_task("Schreib Tom, dass ich später komme")
    h.service.close()
    assert (e.kind, e.text) == ("fehler", "Claude bremst gerade, bitte gleich nochmals.")


def test_eine_fremde_aufzaehlung_von_fehlern_stuerzt_nie_ab(ersatz, tmp_path):
    h, _, _ = ersatz()
    nur_ein_fehler(tmp_path, {"type": "rate_limit_event", "rate_limit_info": ["x"]}, {"type": "result", "subtype": "error_during_execution", "is_error": True, "errors": ["Prompt is too long", 3]})
    assert h.run_task("x").text.startswith("Das ist zu viel Text")
    nur_ein_fehler(tmp_path, {"type": "result", "subtype": "error_during_execution", "is_error": True, "errors": 5})
    assert h.run_task("x").text == "Claude Code meldet: error_during_execution"
    h.service.close()


def test_mehrere_zuege_in_einer_antwort_zaehlen_als_einer():
    """Ein Brettspiel, das er in Bündeln von acht Klicks löste, brach nach 80 Klicks mitten im Spiel ab, nach nur sechzehn Antworten."""
    d = ToolService(bau(), EventLog(None), max_calls=5)
    d.current_reply = N(reply_of=lambda ruf: int(ruf.split("-")[0]), following=lambda ruf: False)
    d.tools = N(run_round=lambda b: [{"content": [{"type": "text", "text": "OK"}]}], for_run=lambda f: contextlib.nullcontext(), image_missing=False)
    for antwort in range(5):
        for zug in range(6):
            assert not d._call("left_click", {"coordinate": [1, 1]}, None, f"{antwort}-{zug}")["isError"]
    assert d._call("left_click", {"coordinate": [1, 1]}, None, "5-0")["isError"] and d.limit_reached
