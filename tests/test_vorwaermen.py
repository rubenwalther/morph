"""Vorwärmen auf dem Abo-Weg (Messung 21.12. am PC: 1.8 bis 2.1 s Start von Claude Code je Auftrag). Mit einem nachgebauten
Claude Code, der --input-format stream-json versteht; nie ein echter claude -p."""
import base64
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

K = configuration.read()

# Nachgebauter Claude Code. Im Modus stream-json meldet er sich gleich beim Start (init), wartet dann auf genau eine JSON-Zeile,
# quittiert sie (--replay-user-messages), klickt über den MCP-Dienst und gibt das Ergebnis. Danach bleibt er absichtlich
# 30 s am Leben: Der Dirigent darf nicht auf das Ende der Ausgabe warten.
ERSATZ = r'''
import json, os, sys, time, urllib.request
args = sys.argv[1:]
basis = sys.argv[0]
modus = open(basis + ".modus").read()
with open(basis + ".args", "a") as f:
    f.write(json.dumps({"args": args, "start": time.time(), "pid": os.getpid()}) + "\n")
strom = "--input-format" in args
if strom and modus == "alt":
    print("error: unknown option '--input-format'", file=sys.stderr); sys.exit(1)
assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args and args[args.index("--permission-mode") + 1] == "dontAsk"
assert args[args.index("--allowedTools") + 1] == "mcp__dirigent__*"
assert "ANTHROPIC_API_KEY" not in os.environ
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["dirigent"]
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r, timeout=60))["result"]
status = "failed" if modus == "mcp_kaputt" else "connected"
print(json.dumps({"type": "system", "subtype": "init", "mcp_servers": [{"name": "dirigent", "status": status}]}), flush=True)
if modus == "stumm_status":  # eine andere Systemzeile schon im Leerlauf: das ist keine Quittung
    print(json.dumps({"type": "system", "subtype": "status"}), flush=True)
if strom:
    zeile = sys.stdin.readline()
    while '"control_request"' in zeile:  # die Denkstufe umstellen, wie Claude Code 2.1.353 (dort am 22.12. nachgesehen)
        r = json.loads(zeile)
        assert r["request"]["subtype"] == "apply_flag_settings"
        open(basis + ".stufe", "a").write(r["request"]["settings"]["effortLevel"] + "\n")
        if modus == "stufe_tot":
            print("Unknown message type control_request", file=sys.stderr); sys.exit(1)
        print(json.dumps({"type": "control_response", "response": {"subtype": "error" if modus == "stufe_nein" else "success", "request_id": r["request_id"]}}), flush=True)
        zeile = sys.stdin.readline()
    if modus == "langsamer_dienst":  # er arbeitet daran, nur Anthropic antwortet lange nicht
        print(json.dumps({"type": "system", "subtype": "init", "mcp_servers": []}), flush=True)
        time.sleep(2)
    if modus in ("stumm", "stumm_status") or modus == "einmal_stumm" and not os.path.exists(basis + ".war_stumm"):
        open(basis + ".war_stumm", "w").close()
        time.sleep(60)
    n = json.loads(zeile)
    inhalt = n["message"]["content"]
    assert n["type"] == "user" and n["message"]["role"] == "user" and inhalt[-1]["type"] == "text"
    bilder = [b for b in inhalt if b["type"] == "image"]
    assert all(b["source"]["type"] == "base64" and b["source"]["media_type"] == "image/jpeg" for b in bilder)
    if modus == "bild_tot" and bilder:
        print("Could not process image", file=sys.stderr); sys.exit(1)
    if modus == "bild_nein" and bilder:  # eine Fassung, die das Bild nicht annimmt: still, wie bei unbekannter Form
        time.sleep(60)
    prompt = inhalt[-1]["text"]
    assert zeile.endswith("\n") and zeile.count("\n") == 1
    print(json.dumps(n), flush=True)  # Quittung
else:
    prompt, bilder = sys.stdin.read(), []
open(basis + ".prompt", "a").write(json.dumps({"strom": strom, "prompt": prompt, "bilder": [b["source"]["data"] for b in bilder]}) + "\n")
if modus == "mcp_kaputt":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Ich habe keine Werkzeuge."}), flush=True)
    sys.exit(0)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Ich klicke."},
      {"type": "tool_use", "id": "t1", "name": "mcp__dirigent__left_click", "input": {}}]}}), flush=True)
r = tool("left_click", coordinate=[10, 10])
if modus == "werkzeug_dann_tot":
    print("abgestuerzt", file=sys.stderr); sys.exit(3)
if modus.startswith("viele"):
    for _ in range(int(modus[5:])):
        r = tool("cursor_position")
print(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result"}]}}), flush=True)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Geklickt " + ("warm" if strom else "kalt"),
                  "num_turns": 2, "total_cost_usd": 0.01}), flush=True)
if strom:
    sys.stdin.read()
time.sleep(30)
'''


class Freigabe(at.Freigabe):
    def __init__(self, antwort=True, dauer=0.0):
        super().__init__(antwort)
        self.dauer = dauer

    def ask(self, *a):
        time.sleep(self.dauer)
        return super().ask(*a)


def bau_werkzeuge(freigabe=None):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), freigabe or at.Freigabe(), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def mit(**gehirn):
    return configuration.Config({**K.values, "gehirn": {**K["gehirn"], **gehirn}}, K.rules)


@pytest.fixture
def ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-darf-nicht-durch")
    skript = tmp_path / "claude_ersatz.py"
    skript.write_text(ERSATZ)
    gebaut = []

    def bau(modus="ok", k=K, werkzeuge=None):
        (tmp_path / "claude_ersatz.py.modus").write_text(modus)
        w = werkzeuge or bau_werkzeuge()
        p = EventLog(tmp_path / "p.jsonl")
        h = subscription_brain.SubscriptionBrain(w, k, p, tmp_path, report=lambda s: None, claude=[sys.executable, str(skript)])
        gebaut.append(h)
        return h, w, p
    yield bau
    for h in gebaut:
        h.close()


def laeufe(tmp_path):
    datei = tmp_path / "claude_ersatz.py.args"
    return [json.loads(z) for z in datei.read_text().splitlines()] if datei.exists() else []


def prompts(tmp_path):
    return [json.loads(z) for z in (tmp_path / "claude_ersatz.py.prompt").read_text().splitlines()]


def warte_bis(bedingung, s=10.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.02)
    return False


def test_befehl_vorgewaermt_gleiche_sicherheit(tmp_path):
    """Gegenprobe-Kern: Der vorgewärmte Prozess hat genau dieselben Optionen wie heute, nur stream-json kommt dazu."""
    kalt = subscription_brain.command_line(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", "high")
    warm = subscription_brain.command_line(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", "high", takes_stream=True)
    assert warm[:len(kalt)] == kalt and warm[len(kalt):] == ["--input-format", "stream-json", "--replay-user-messages"]
    for teil in (["--tools", ""], ["--allowedTools", "mcp__dirigent__*"], ["--permission-mode", "dontAsk"]):
        i = warm.index(teil[0])
        assert warm[i:i + 2] == teil
    assert "--strict-mcp-config" in warm and "--no-session-persistence" in warm


def test_nachricht_eine_zeile():
    n = subscription_brain.message_line("Zeit: jetzt\nAuftrag: öffne \"Spotify\"")
    assert n.endswith("\n") and n.count("\n") == 1
    d = json.loads(n)
    assert d == {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "Zeit: jetzt\nAuftrag: öffne \"Spotify\""}]}}


def test_vorgewaermt_auftrag_und_kein_warten_auf_das_ende(ersatz, tmp_path):
    h, w, p = ersatz()
    assert h.warm_up() and h.is_warm
    assert warte_bis(lambda: laeufe(tmp_path))  # er läuft schon, bevor es einen Auftrag gibt
    time.sleep(0.3)
    t = time.monotonic()
    e = h.run_task("klick")
    assert e.kind == "fertig" and e.text == "Geklickt warm" and time.monotonic() - t < 8  # nicht 30 s bis zum Ende des Prozesses
    assert len(laeufe(tmp_path)) == 1 and prompts(tmp_path)[-1]["strom"] is True
    assert "Auftrag: klick" in prompts(tmp_path)[-1]["prompt"]
    assert [x[0] for x in w.hands.taten()] == ["left_click"]
    tempo = next(z for z in p.lines if z["ereignis"] == "tempo")
    assert tempo["vorgewaermt"] is True and tempo["start_s"] == 0.0  # init kam schon im Leerlauf
    assert not h.is_warm  # nie zwei Aufträge im selben Prozess
    assert not list((tmp_path / "abo").glob("mcp-*.json"))  # Token-Datei weg


def test_nach_dem_auftrag_neu_vorwaermen_ein_neuer_prozess(ersatz, tmp_path):
    h, _, _ = ersatz()
    h.warm_up()
    assert h.run_task("eins").text == "Geklickt warm"
    h.warm_up()
    assert h.run_task("zwei").text == "Geklickt warm"
    pids = [x["pid"] for x in laeufe(tmp_path)]
    assert len(pids) == 2 and pids[0] != pids[1]
    assert "Auftrag: zwei" in prompts(tmp_path)[-1]["prompt"] and "Auftrag: eins" not in prompts(tmp_path)[-1]["prompt"].split("Vorher:")[0]


def test_zweimal_vorwaermen_bleibt_ein_prozess(ersatz, tmp_path):
    h, _, _ = ersatz()
    assert h.warm_up() and h.warm_up()
    assert warte_bis(lambda: len(laeufe(tmp_path)) >= 1)
    time.sleep(0.3)
    assert len(laeufe(tmp_path)) == 1 and len(list((tmp_path / "abo").glob("mcp-*.json"))) == 1


@pytest.mark.parametrize("aenderung", [{"modell": "claude-haiku-5-5"}, {"konto": configuration.SECOND_ACCOUNT}])
def test_wechsel_verwirft_den_vorgewaermten(ersatz, tmp_path, aenderung):
    h, _, p = ersatz()
    h.warm_up()
    warm, davor = h._warm, {k: h.config["gehirn"].get(k, "privat") for k in aenderung}  # vorher merken: h.k ist K selbst
    h.config["gehirn"].update(aenderung)
    try:
        e = h.run_task("klick")
    finally:
        h.config["gehirn"].update(davor)
    assert e.text == "Geklickt kalt" and warm.proc.poll() is not None  # alter weg, Auftrag lief wie früher
    assert any(z["ereignis"] == "vorwaermen_weg" and z["grund"] == "veraltet" for z in p.lines)


def test_ohne_vorwaermen_wie_frueher(ersatz, tmp_path):
    h, _, p = ersatz(k=mit(vorwaermen=False))
    assert h.warm_up() is False
    e = h.run_task("klick")
    assert e.text == "Geklickt kalt" and len(laeufe(tmp_path)) == 1 and "--input-format" not in laeufe(tmp_path)[0]["args"]
    assert next(z for z in p.lines if z["ereignis"] == "tempo")["vorgewaermt"] is False


def test_alte_fassung_dann_wie_frueher(ersatz, tmp_path):
    h, _, p = ersatz("alt")
    h.warm_up()
    assert warte_bis(lambda: not h.is_warm)  # stirbt im Leerlauf: Option unbekannt
    e = h.run_task("klick")
    assert e.kind == "fertig" and e.text == "Geklickt kalt" and h.cannot_warm_up is True
    assert h.warm_up() is False  # ab jetzt nicht mehr versuchen


def test_stumm_nach_der_nachricht_dann_kalt(ersatz, tmp_path, monkeypatch):
    monkeypatch.setattr(subscription_brain, "ACKNOWLEDGED_WITHIN_S", 0.8)
    h, w, p = ersatz("stumm")
    h.warm_up()
    t = time.monotonic()
    e = h.run_task("klick")
    assert e.text == "Geklickt kalt" and time.monotonic() - t < 8 and not h.without_image and not h.cannot_warm_up  # einmal kann ein Aussetzer sein
    assert [x[0] for x in w.hands.taten()] == ["left_click"]  # genau einmal gehandelt
    assert any(z["ereignis"] == "vorwaermen_kalt" for z in p.lines)
    h.warm_up()
    # Zweimal hintereinander, mit Bild: dann liegt es zuerst am Bild. Ab jetzt ohne Bild, das Vorwärmen bleibt (seit 21.12.)
    assert h.run_task("klick").text == "Geklickt kalt" and h.without_image is True and h.cannot_warm_up is False
    assert any(z["ereignis"] == "vorab_bild_aus" for z in p.lines)
    h.warm_up()
    t = time.monotonic()
    e = h.run_task("klick")  # auch ohne Bild stumm: dann wie früher ohne Vorwärmen
    assert e.text == "Geklickt kalt" and h.cannot_warm_up is True and time.monotonic() - t < 8


def test_zeile_im_leerlauf_ist_keine_quittung(ersatz, tmp_path, monkeypatch):
    monkeypatch.setattr(subscription_brain, "ACKNOWLEDGED_WITHIN_S", 0.8)
    h, _, _ = ersatz("stumm_status")
    h.warm_up()
    time.sleep(0.6)  # die Systemzeile kommt, bevor es einen Auftrag gibt
    t = time.monotonic()
    e = h.run_task("klick")
    assert e.text == "Geklickt kalt" and time.monotonic() - t < 8  # nicht 300 s warten


def test_nach_einem_werkzeug_nie_nochmals(ersatz, tmp_path):
    h, w, _ = ersatz("werkzeug_dann_tot")
    h.warm_up()
    e = h.run_task("klick")
    assert e.kind == "fehler" and "ohne fertig zu werden" in e.text
    assert len(laeufe(tmp_path)) == 1 and [x[0] for x in w.hands.taten()] == ["left_click"]


def test_notstopp_im_leerlauf_toetet_den_wartenden_nicht(ersatz, tmp_path):
    h, w, _ = ersatz()
    w.stop.set()  # ein Stopp vom letzten Auftrag steht noch
    h.warm_up()
    time.sleep(0.5)
    assert h.is_warm
    w.stop.clear()  # das macht der Dirigent am Anfang jedes Auftrags
    assert h.run_task("klick").text == "Geklickt warm"


def test_notstopp_beendet_den_vorgewaermten_lauf(ersatz, tmp_path):
    freigabe = Freigabe(True, dauer=3.0)
    w = bau_werkzeuge(freigabe)
    w.hands.unter[w.view.to_screen(10, 10)] = Target("chrome.exe", "Gmail", "Senden", "button")
    h, _, _ = ersatz(werkzeuge=w)
    h.warm_up()
    threading.Timer(0.8, w.stop.set).start()
    t = time.monotonic()
    e = h.run_task("klick")
    assert e.kind == "gestoppt" and time.monotonic() - t < 6


def test_verwerfen_und_ende_raeumen_auf(ersatz, tmp_path):
    h, _, _ = ersatz()
    h.warm_up()
    proc = h._warm.proc
    h.discard()
    assert proc.poll() is not None and not list((tmp_path / "abo").glob("mcp-*.json"))
    h.warm_up()
    proc = h._warm.proc
    h.close()
    assert proc.poll() is not None and warte_bis(lambda: not h.service.is_alive())  # sein Faden braucht einen Augenblick


def test_werkzeug_dienst_nicht_erreicht(ersatz, tmp_path):
    h, w, p = ersatz("mcp_kaputt")
    alt = h.service
    e = h.run_task("klick")
    assert e.kind == "fehler" and "Werkzeuge nicht erreicht" in e.text
    h.run_task("klick")  # vor dem nächsten Auftrag ein neuer Dienst
    assert h.service is not alt and any(z["ereignis"] == "dienst_neu" for z in p.lines)


# -- Erstes Bild in der Nachricht ----------------------------------------------
def test_nachricht_mit_bild_vor_dem_text():
    d = json.loads(subscription_brain.message_line("Auftrag: klick", b"\xff\xd8jpeg"))
    inhalt = d["message"]["content"]
    assert inhalt[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(b"\xff\xd8jpeg").decode()}}
    assert inhalt[1] == {"type": "text", "text": "Auftrag: klick"}


def test_vorgewaermt_schickt_das_erste_bild_mit(ersatz, tmp_path):
    h, w, p = ersatz()
    h.warm_up()
    w.task.sentence_ended_at = w.clock() - 0.5
    e = h.run_task("klick")
    assert e.text == "Geklickt warm"
    gesendet = prompts(tmp_path)[-1]
    assert [base64.b64decode(b) for b in gesendet["bilder"]] == [b"\xff\xd8bild"]
    a = w.view  # Klicks rechnen über das Abbild des mitgeschickten Bildes um
    assert f"Bild: Das Bild in dieser Nachricht ist der aktuelle Bildschirm 0, {a.image_width}x{a.image_height} Pixel" in gesendet["prompt"]
    assert "Zu Beginn kein screenshot" in gesendet["prompt"] and (a.image_width, a.image_height) == (1932, 1087)
    tempo = next(z for z in p.lines if z["ereignis"] == "tempo")
    assert tempo["mit_bild"] is True and tempo["erstes_werkzeug"] == "left_click" and tempo["bis_aktion_s"] >= 0.5
    assert "bis_antwort_s" in tempo
    assert "Liegt dem Auftrag ein Bild bei" in subscription_brain.SYSTEM and "kein Bild" in subscription_brain.SUBSCRIPTION_ADDITION and "mcp__dirigent__screenshot" in subscription_brain.SUBSCRIPTION_ADDITION


def test_kalt_ohne_bild_und_ohne_hinweis(ersatz, tmp_path):
    h, _, _ = ersatz(k=mit(vorwaermen=False))
    assert h.run_task("klick").text == "Geklickt kalt"
    gesendet = prompts(tmp_path)[-1]
    assert gesendet["bilder"] == [] and "Bild:" not in gesendet["prompt"]


def test_ohne_vorab_bild_einstellung(ersatz, tmp_path):
    h, _, _ = ersatz(k=mit(vorab_bild=False))
    h.warm_up()
    assert h.run_task("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"] == []


def test_nimmt_claude_code_kein_bild_dann_ohne_bild_weiter(ersatz, tmp_path, monkeypatch):
    """Nimmt diese Fassung von Claude Code das Bild nicht an (zweimal keine Quittung), laufen diese Aufträge kalt, und ab dann
    gehen Aufträge vorgewärmt ohne Bild: Das Vorwärmen bleibt."""
    monkeypatch.setattr(subscription_brain, "ACKNOWLEDGED_WITHIN_S", 0.8)
    h, w, p = ersatz("bild_nein")
    h.warm_up()
    assert h.run_task("klick").text == "Geklickt kalt" and not h.without_image
    h.warm_up()
    assert h.run_task("klick").text == "Geklickt kalt" and h.without_image and not h.cannot_warm_up
    assert h.warm_up()
    assert h.run_task("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"] == []
    assert [x[0] for x in w.hands.taten()] == ["left_click"] * 3


def test_starb_er_einmal_am_bild_versucht_er_es_spaeter_wieder(ersatz):
    """Vorher galt ein einziger Absturz bis zum Neustart: kein erstes Bild und kein Vorausdenken mehr."""
    h, w, p = ersatz("bild_tot")
    h.warm_up()
    assert h.run_task("klick").text == "Geklickt kalt" and h.without_image
    jetzt = h.clock()
    h.clock = lambda: jetzt + subscription_brain.IMAGE_OFF_S + 1
    assert not h.without_image
    h.without_image = True  # wieder: Dann wartet er länger
    h.clock = lambda: jetzt + 3 * subscription_brain.IMAGE_OFF_S
    assert h.without_image
    h.clock = lambda: jetzt + 6 * subscription_brain.IMAGE_OFF_S
    assert not h.without_image


def test_nahm_er_das_bild_inzwischen_wieder_zaehlt_der_alte_absturz_nicht_mehr(ersatz, tmp_path):
    """Sonst kostete der dritte Absturz in einer Woche fast drei Stunden lang das erste Bild, der fünfte einen ganzen Tag."""
    h, w, p = ersatz()
    echt, h.without_image = h.clock, True
    h.clock = lambda: echt() + subscription_brain.IMAGE_OFF_S + 1
    assert h.warm_up() and h.run_task("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"]
    h.without_image = True
    h.clock = lambda: echt() + 2 * subscription_brain.IMAGE_OFF_S + 10
    assert not h.without_image
