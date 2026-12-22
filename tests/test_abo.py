import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import abo, konfig  # noqa: E402
from dirigent.mcp_dienst import KASTEN, McpDienst, werkzeugliste  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()


def bau(ja=False):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


@pytest.fixture
def dienst():
    w = bau()
    d = McpDienst(w, Protokoll(None), max_aufrufe=5).start()
    yield d
    d.ende()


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
    w = dienst.werkzeuge
    r = rufe(dienst, "left_click", coordinate=[w.abbild.bild_breite // 2, w.abbild.bild_hoehe // 2])
    assert r["isError"] is False and r["content"][-1]["type"] == "image" and r["content"][-1]["mimeType"] == "image/jpeg"
    art, x, y, _ = w.haende.taten()[0]
    assert art == "left_click" and abs(x - 1280) <= 2 and abs(y - 720) <= 2


def test_passwortfeld_gesperrt(dienst):
    w = dienst.werkzeuge
    w.haende.fokus = Lage("chrome.exe", "Login", "Passwort", "edit", True)
    r = rufe(dienst, "type", text="geheim")
    assert r["isError"] is True and w.haende.taten() == []


def test_senden_fragt_karte(dienst):
    w = dienst.werkzeuge
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = Lage("chrome.exe", "Gmail", "Senden", "button")
    r = rufe(dienst, "left_click", coordinate=[100, 100])
    assert r["isError"] is True and len(w.freigabe.fragen) == 1 and w.haende.taten() == []


def test_stopp_und_grenze(dienst):
    w = dienst.werkzeuge
    w.stopp.set()
    r = rufe(dienst, "left_click", coordinate=[5, 5])
    assert r["isError"] and "Angehalten" in r["content"][0]["text"] and dienst.gestoppt
    assert rufe(dienst, "screenshot")["isError"]  # bleibt angehalten bis zum nächsten Auftrag
    w.stopp.clear()
    dienst.neuer_auftrag()
    for _ in range(5):
        assert rufe(dienst, "cursor_position")["isError"] is False
    assert rufe(dienst, "cursor_position")["isError"] and "Aktionen" in dienst.gestoppt
    assert rufe(dienst, "tanze")["isError"]


def test_alle_kasten_werkzeuge_haben_beschreibung():
    from dirigent.mcp_dienst import BESCHREIBUNG
    from dirigent.werkzeuge import EIGENE
    assert set(KASTEN) <= set(BESCHREIBUNG) and len(werkzeugliste()) == len(KASTEN) + len(EIGENE)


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
        h = abo.AboHirn(w, k, Protokoll(tmp_path / "p.jsonl"), tmp_path, melde=gemeldet.append, claude=[sys.executable, str(skript)])
        return h, w, gemeldet
    yield bau_hirn


def test_abo_auftrag(ersatz, tmp_path):
    h, w, gemeldet = ersatz()
    e = h.auftrag("spiel Jazz")
    assert (e.art, e.text, e.usd, e.runden) == ("fertig", "Geklickt. P", 0.0, 1) and gemeldet == ["Ich klicke."]
    assert w.haende.taten()[0][0] == "left_click"
    assert not list((tmp_path / "abo").glob("mcp-*.json"))  # Token-Datei wieder weg
    zeilen = [json.loads(z) for z in (tmp_path / "p.jsonl").read_text().splitlines()]
    assert zeilen[-1]["weg"] == "abo" and zeilen[-1]["abo_kosten_usd"] == 0.0123
    assert h.verlauf[-1][1:] == ("spiel Jazz", "Geklickt. P")
    h.dienst.ende()


@pytest.mark.parametrize("modus,art,wort", [("login", "fehler", "angemeldet"), ("limit", "fehler", "Kontingent")])
def test_abo_fehler(ersatz, modus, art, wort):
    h, _, _ = ersatz(modus)
    e = h.auftrag("x")
    assert e.art == art and wort in e.text
    h.dienst.ende()


def test_abo_notstopp_beendet_claude(ersatz):
    h, w, _ = ersatz("haengt")
    threading.Timer(0.5, w.stopp.set).start()
    t = time.monotonic()
    e = h.auftrag("x")
    assert e.art == "gestoppt" and time.monotonic() - t < 6
    h.dienst.ende()


def test_abo_ohne_claude(tmp_path, monkeypatch):
    monkeypatch.setattr(abo, "finde_claude", lambda: None)
    w = bau()
    h = abo.AboHirn(w, K, Protokoll(None), tmp_path)
    assert h.auftrag("x").text == "Claude Code ist auf diesem PC nicht installiert."
    h.dienst.ende()


def test_befehl_ohne_eingebaute_werkzeuge(tmp_path):
    b = abo.befehl(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json")
    assert b[b.index("--tools") + 1] == "" and b[b.index("--allowedTools") + 1] == "mcp__dirigent__*" and "--strict-mcp-config" in b


def test_umgebung_ohne_schluessel(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "y")
    u = abo.umgebung()
    assert "ANTHROPIC_API_KEY" not in u and "CLAUDE_CODE_OAUTH_TOKEN" not in u and "PATH" in u


# -- Gründlichkeit auf dem Abo-Weg (--effort) ---------------------------------------------------------------------------
def mit(gruendlichkeit):
    return konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], "gruendlichkeit": gruendlichkeit}}, K.regeln)


@pytest.mark.parametrize("wert,soll", [("high", ["--effort", "high"]), ("low", ["--effort", "low"]), ("max", ["--effort", "max"]),
                                       (None, []), ("sehr", []), ("--verbose", [])])
def test_befehl_mit_effort(tmp_path, wert, soll):
    b = abo.befehl(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", wert)
    assert b[b.index("--model") + 2:] == soll and b[b.index("--model") + 1] == "claude-opus-5-5"


def args_der_laeufe(tmp_path):
    return [json.loads(z) for z in (tmp_path / "claude_ersatz.py.args").read_text().splitlines()]


@pytest.mark.parametrize("wert", ["high", "low"])
def test_abo_gibt_gruendlichkeit_mit(ersatz, tmp_path, wert):
    h, _, _ = ersatz(k=mit(wert))
    assert h.auftrag("mal ein Bild").art == "fertig"
    a = args_der_laeufe(tmp_path)[-1]
    assert a[a.index("--effort") + 1] == wert  # seit 21.12. auch "low": schneller als die Vorgabe von Claude Code
    h.dienst.ende()


def test_abo_alte_fassung_ohne_effort(ersatz, tmp_path):
    h, w, _ = ersatz("alt", k=mit("high"))
    e = h.auftrag("mal ein Bild")
    assert e.art == "fertig" and h.ohne_effort is True
    laeufe = args_der_laeufe(tmp_path)
    assert len(laeufe) == 2 and "--effort" in laeufe[0] and "--effort" not in laeufe[1]
    assert [t[0] for t in w.haende.taten()] == ["left_click"]  # genau einmal gehandelt
    h.auftrag("nochmals")
    assert "--effort" not in args_der_laeufe(tmp_path)[-1] and len(args_der_laeufe(tmp_path)) == 3
    h.dienst.ende()


def test_effort_unbekannt_nur_bei_dieser_meldung():
    assert abo.effort_unbekannt("error: unknown option '--effort'")
    assert not abo.effort_unbekannt("Invalid API key · Please run /login") and not abo.effort_unbekannt("unknown option '--foo'")


# -- "Wie viel Kontingent habe ich noch?" (22.12.) -----------------------------------------------------------------------------------
def test_kontingent_in_einem_satz():
    import datetime as dt
    jetzt = dt.datetime(2026, 12, 22, 16, 0).timestamp()
    in2h, do = dt.datetime(2026, 12, 22, 18, 30).timestamp(), dt.datetime(2026, 12, 24, 9, 0).timestamp()
    stand = {"status": "allowed", "resetsAt": in2h, "rateLimitType": "five_hour",
             "unifiedWindows": {"five_hour": {"utilization": 0.01, "resetsAt": in2h, "status": "allowed"}, "seven_day": {"utilization": 0.4, "resetsAt": do}}}
    assert abo.kontingent_satz(stand, jetzt) == "Stand nach dem letzten Auftrag: 1 Prozent vom 5-Stunden-Fenster verbraucht (neu ab 18:30 Uhr), 40 Prozent von der Woche verbraucht (neu ab Donnerstag 09:00 Uhr)."
    spaeter = abo.kontingent_satz(stand, in2h + 60)
    assert "seither erneuert" in spaeter and "1 Prozent" not in spaeter  # eine alte Zahl wäre falsch
    assert "aufgebraucht (neu ab 18:30 Uhr)" in abo.kontingent_satz({"status": "rejected", "resetsAt": in2h}, jetzt)


@pytest.mark.parametrize("stand", [None, {}, [1], "x", {"status": None}, {"status": ["x"], "rateLimitType": {}, "resetsAt": 1e300}, {"unifiedWindows": [1]}, {"unifiedWindows": {"five_hour": None, "seven_day": 3}},
                                   {"unifiedWindows": {"five_hour": {"utilization": "viel", "resetsAt": "morgen"}, "seven_day": {"utilization": float("nan"), "resetsAt": float("inf")}}},
                                   {"unifiedWindows": {"five_hour": {"utilization": True, "resetsAt": -5}}}, {"status": "allowed_warning"}])
def test_kontingent_mit_fremden_feldern_stuerzt_nie_ab(stand):
    satz = abo.kontingent_satz(stand)
    assert satz.endswith(".") and "Prozent" not in satz and ("nach dem nächsten Auftrag" in satz or "noch Kontingent da" in satz)
