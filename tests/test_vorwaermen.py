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
from dirigent import abo, konfig  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()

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

    def frage(self, *a):
        time.sleep(self.dauer)
        return super().frage(*a)


def bau_werkzeuge(freigabe=None):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), freigabe or at.Freigabe(), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def mit(**gehirn):
    return konfig.Konfig({**K.werte, "gehirn": {**K["gehirn"], **gehirn}}, K.regeln)


@pytest.fixture
def ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-darf-nicht-durch")
    skript = tmp_path / "claude_ersatz.py"
    skript.write_text(ERSATZ)
    gebaut = []

    def bau(modus="ok", k=K, werkzeuge=None):
        (tmp_path / "claude_ersatz.py.modus").write_text(modus)
        w = werkzeuge or bau_werkzeuge()
        p = Protokoll(tmp_path / "p.jsonl")
        h = abo.AboHirn(w, k, p, tmp_path, melde=lambda s: None, claude=[sys.executable, str(skript)])
        gebaut.append(h)
        return h, w, p
    yield bau
    for h in gebaut:
        h.ende()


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
    kalt = abo.befehl(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", "high")
    warm = abo.befehl(["claude"], "claude-opus-5-5", tmp_path / "s.txt", tmp_path / "m.json", "high", strom=True)
    assert warm[:len(kalt)] == kalt and warm[len(kalt):] == ["--input-format", "stream-json", "--replay-user-messages"]
    for teil in (["--tools", ""], ["--allowedTools", "mcp__dirigent__*"], ["--permission-mode", "dontAsk"]):
        i = warm.index(teil[0])
        assert warm[i:i + 2] == teil
    assert "--strict-mcp-config" in warm and "--no-session-persistence" in warm


def test_nachricht_eine_zeile():
    n = abo.nachricht("Zeit: jetzt\nAuftrag: öffne \"Spotify\"")
    assert n.endswith("\n") and n.count("\n") == 1
    d = json.loads(n)
    assert d == {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": "Zeit: jetzt\nAuftrag: öffne \"Spotify\""}]}}


def test_vorgewaermt_auftrag_und_kein_warten_auf_das_ende(ersatz, tmp_path):
    h, w, p = ersatz()
    assert h.vorwaermen() and h.vorgewaermt
    assert warte_bis(lambda: laeufe(tmp_path))  # er läuft schon, bevor es einen Auftrag gibt
    time.sleep(0.3)
    t = time.monotonic()
    e = h.auftrag("klick")
    assert e.art == "fertig" and e.text == "Geklickt warm" and time.monotonic() - t < 8  # nicht 30 s bis zum Ende des Prozesses
    assert len(laeufe(tmp_path)) == 1 and prompts(tmp_path)[-1]["strom"] is True
    assert "Auftrag: klick" in prompts(tmp_path)[-1]["prompt"]
    assert [x[0] for x in w.haende.taten()] == ["left_click"]
    tempo = next(z for z in p.zeilen if z["ereignis"] == "tempo")
    assert tempo["vorgewaermt"] is True and tempo["start_s"] == 0.0  # init kam schon im Leerlauf
    assert not h.vorgewaermt  # nie zwei Aufträge im selben Prozess
    assert not list((tmp_path / "abo").glob("mcp-*.json"))  # Token-Datei weg


def test_nach_dem_auftrag_neu_vorwaermen_ein_neuer_prozess(ersatz, tmp_path):
    h, _, _ = ersatz()
    h.vorwaermen()
    assert h.auftrag("eins").text == "Geklickt warm"
    h.vorwaermen()
    assert h.auftrag("zwei").text == "Geklickt warm"
    pids = [x["pid"] for x in laeufe(tmp_path)]
    assert len(pids) == 2 and pids[0] != pids[1]
    assert "Auftrag: zwei" in prompts(tmp_path)[-1]["prompt"] and "Auftrag: eins" not in prompts(tmp_path)[-1]["prompt"].split("Vorher:")[0]


def test_zweimal_vorwaermen_bleibt_ein_prozess(ersatz, tmp_path):
    h, _, _ = ersatz()
    assert h.vorwaermen() and h.vorwaermen()
    assert warte_bis(lambda: len(laeufe(tmp_path)) >= 1)
    time.sleep(0.3)
    assert len(laeufe(tmp_path)) == 1 and len(list((tmp_path / "abo").glob("mcp-*.json"))) == 1


@pytest.mark.parametrize("aenderung", [{"modell": "claude-haiku-5-5"}, {"konto": konfig.ZWEITKONTO}])
def test_wechsel_verwirft_den_vorgewaermten(ersatz, tmp_path, aenderung):
    h, _, p = ersatz()
    h.vorwaermen()
    warm, davor = h._warm, {k: h.k["gehirn"].get(k, "privat") for k in aenderung}  # vorher merken: h.k ist K selbst
    h.k["gehirn"].update(aenderung)
    try:
        e = h.auftrag("klick")
    finally:
        h.k["gehirn"].update(davor)
    assert e.text == "Geklickt kalt" and warm.proc.poll() is not None  # alter weg, Auftrag lief wie früher
    assert any(z["ereignis"] == "vorwaermen_weg" and z["grund"] == "veraltet" for z in p.zeilen)


def test_ohne_vorwaermen_wie_frueher(ersatz, tmp_path):
    h, _, p = ersatz(k=mit(vorwaermen=False))
    assert h.vorwaermen() is False
    e = h.auftrag("klick")
    assert e.text == "Geklickt kalt" and len(laeufe(tmp_path)) == 1 and "--input-format" not in laeufe(tmp_path)[0]["args"]
    assert next(z for z in p.zeilen if z["ereignis"] == "tempo")["vorgewaermt"] is False


def test_alte_fassung_dann_wie_frueher(ersatz, tmp_path):
    h, _, p = ersatz("alt")
    h.vorwaermen()
    assert warte_bis(lambda: not h.vorgewaermt)  # stirbt im Leerlauf: Option unbekannt
    e = h.auftrag("klick")
    assert e.art == "fertig" and e.text == "Geklickt kalt" and h.ohne_strom is True
    assert h.vorwaermen() is False  # ab jetzt nicht mehr versuchen


def test_stumm_nach_der_nachricht_dann_kalt(ersatz, tmp_path, monkeypatch):
    monkeypatch.setattr(abo, "QUITTUNG_S", 0.8)
    h, w, p = ersatz("stumm")
    h.vorwaermen()
    t = time.monotonic()
    e = h.auftrag("klick")
    assert e.text == "Geklickt kalt" and time.monotonic() - t < 8 and not h.ohne_bild and not h.ohne_strom  # einmal kann ein Aussetzer sein
    assert [x[0] for x in w.haende.taten()] == ["left_click"]  # genau einmal gehandelt
    assert any(z["ereignis"] == "vorwaermen_kalt" for z in p.zeilen)
    h.vorwaermen()
    # Zweimal hintereinander, mit Bild: dann liegt es zuerst am Bild. Ab jetzt ohne Bild, das Vorwärmen bleibt (seit 21.12.)
    assert h.auftrag("klick").text == "Geklickt kalt" and h.ohne_bild is True and h.ohne_strom is False
    assert any(z["ereignis"] == "vorab_bild_aus" for z in p.zeilen)
    h.vorwaermen()
    t = time.monotonic()
    e = h.auftrag("klick")  # auch ohne Bild stumm: dann wie früher ohne Vorwärmen
    assert e.text == "Geklickt kalt" and h.ohne_strom is True and time.monotonic() - t < 8


def test_zeile_im_leerlauf_ist_keine_quittung(ersatz, tmp_path, monkeypatch):
    monkeypatch.setattr(abo, "QUITTUNG_S", 0.8)
    h, _, _ = ersatz("stumm_status")
    h.vorwaermen()
    time.sleep(0.6)  # die Systemzeile kommt, bevor es einen Auftrag gibt
    t = time.monotonic()
    e = h.auftrag("klick")
    assert e.text == "Geklickt kalt" and time.monotonic() - t < 8  # nicht 300 s warten


def test_nach_einem_werkzeug_nie_nochmals(ersatz, tmp_path):
    h, w, _ = ersatz("werkzeug_dann_tot")
    h.vorwaermen()
    e = h.auftrag("klick")
    assert e.art == "fehler" and "ohne fertig zu werden" in e.text
    assert len(laeufe(tmp_path)) == 1 and [x[0] for x in w.haende.taten()] == ["left_click"]


def test_notstopp_im_leerlauf_toetet_den_wartenden_nicht(ersatz, tmp_path):
    h, w, _ = ersatz()
    w.stopp.set()  # ein Stopp vom letzten Auftrag steht noch
    h.vorwaermen()
    time.sleep(0.5)
    assert h.vorgewaermt
    w.stopp.clear()  # das macht der Dirigent am Anfang jedes Auftrags
    assert h.auftrag("klick").text == "Geklickt warm"


def test_notstopp_beendet_den_vorgewaermten_lauf(ersatz, tmp_path):
    freigabe = Freigabe(True, dauer=3.0)
    w = bau_werkzeuge(freigabe)
    w.haende.unter[w.abbild.zum_schirm(10, 10)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    h, _, _ = ersatz(werkzeuge=w)
    h.vorwaermen()
    threading.Timer(0.8, w.stopp.set).start()
    t = time.monotonic()
    e = h.auftrag("klick")
    assert e.art == "gestoppt" and time.monotonic() - t < 6


def test_verwerfen_und_ende_raeumen_auf(ersatz, tmp_path):
    h, _, _ = ersatz()
    h.vorwaermen()
    proc = h._warm.proc
    h.verwerfen()
    assert proc.poll() is not None and not list((tmp_path / "abo").glob("mcp-*.json"))
    h.vorwaermen()
    proc = h._warm.proc
    h.ende()
    assert proc.poll() is not None and warte_bis(lambda: not h.dienst.lebt())  # sein Faden braucht einen Augenblick


def test_werkzeug_dienst_nicht_erreicht(ersatz, tmp_path):
    h, w, p = ersatz("mcp_kaputt")
    alt = h.dienst
    e = h.auftrag("klick")
    assert e.art == "fehler" and "Werkzeuge nicht erreicht" in e.text
    h.auftrag("klick")  # vor dem nächsten Auftrag ein neuer Dienst
    assert h.dienst is not alt and any(z["ereignis"] == "dienst_neu" for z in p.zeilen)


# -- Erstes Bild in der Nachricht ----------------------------------------------
def test_nachricht_mit_bild_vor_dem_text():
    d = json.loads(abo.nachricht("Auftrag: klick", b"\xff\xd8jpeg"))
    inhalt = d["message"]["content"]
    assert inhalt[0] == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                     "data": base64.b64encode(b"\xff\xd8jpeg").decode()}}
    assert inhalt[1] == {"type": "text", "text": "Auftrag: klick"}


def test_vorgewaermt_schickt_das_erste_bild_mit(ersatz, tmp_path):
    h, w, p = ersatz()
    h.vorwaermen()
    w.satzende = w.uhr() - 0.5
    e = h.auftrag("klick")
    assert e.text == "Geklickt warm"
    gesendet = prompts(tmp_path)[-1]
    assert [base64.b64decode(b) for b in gesendet["bilder"]] == [b"\xff\xd8bild"]
    a = w.abbild  # Klicks rechnen über das Abbild des mitgeschickten Bildes um
    assert f"Bild: Das Bild in dieser Nachricht ist der aktuelle Bildschirm 0, {a.bild_breite}x{a.bild_hoehe} Pixel" in gesendet["prompt"]
    assert "Zu Beginn kein screenshot" in gesendet["prompt"] and (a.bild_breite, a.bild_hoehe) == (1932, 1087)
    tempo = next(z for z in p.zeilen if z["ereignis"] == "tempo")
    assert tempo["mit_bild"] is True and tempo["erstes_werkzeug"] == "left_click" and tempo["bis_aktion_s"] >= 0.5
    assert "bis_antwort_s" in tempo
    assert "Liegt dem Auftrag ein Bild bei" in abo.SYSTEM and "kein Bild" in abo.ABO_ZUSATZ and "mcp__dirigent__screenshot" in abo.ABO_ZUSATZ


def test_kalt_ohne_bild_und_ohne_hinweis(ersatz, tmp_path):
    h, _, _ = ersatz(k=mit(vorwaermen=False))
    assert h.auftrag("klick").text == "Geklickt kalt"
    gesendet = prompts(tmp_path)[-1]
    assert gesendet["bilder"] == [] and "Bild:" not in gesendet["prompt"]


def test_ohne_vorab_bild_einstellung(ersatz, tmp_path):
    h, _, _ = ersatz(k=mit(vorab_bild=False))
    h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"] == []


def test_nimmt_claude_code_kein_bild_dann_ohne_bild_weiter(ersatz, tmp_path, monkeypatch):
    """Nimmt diese Fassung von Claude Code das Bild nicht an (zweimal keine Quittung), laufen diese Aufträge kalt, und ab dann
    gehen Aufträge vorgewärmt ohne Bild: Das Vorwärmen bleibt."""
    monkeypatch.setattr(abo, "QUITTUNG_S", 0.8)
    h, w, p = ersatz("bild_nein")
    h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt kalt" and not h.ohne_bild
    h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt kalt" and h.ohne_bild and not h.ohne_strom
    assert h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"] == []
    assert [x[0] for x in w.haende.taten()] == ["left_click"] * 3


def test_starb_er_einmal_am_bild_versucht_er_es_spaeter_wieder(ersatz):
    """Vorher galt ein einziger Absturz bis zum Neustart: kein erstes Bild und kein Vorausdenken mehr."""
    h, w, p = ersatz("bild_tot")
    h.vorwaermen()
    assert h.auftrag("klick").text == "Geklickt kalt" and h.ohne_bild
    jetzt = h.uhr()
    h.uhr = lambda: jetzt + abo.BILD_AUS_S + 1
    assert not h.ohne_bild
    h.ohne_bild = True  # wieder: Dann wartet er länger
    h.uhr = lambda: jetzt + 3 * abo.BILD_AUS_S
    assert h.ohne_bild
    h.uhr = lambda: jetzt + 6 * abo.BILD_AUS_S
    assert not h.ohne_bild


def test_nahm_er_das_bild_inzwischen_wieder_zaehlt_der_alte_absturz_nicht_mehr(ersatz, tmp_path):
    """Sonst kostete der dritte Absturz in einer Woche fast drei Stunden lang das erste Bild, der fünfte einen ganzen Tag."""
    h, w, p = ersatz()
    echt, h.ohne_bild = h.uhr, True
    h.uhr = lambda: echt() + abo.BILD_AUS_S + 1
    assert h.vorwaermen() and h.auftrag("klick").text == "Geklickt warm" and prompts(tmp_path)[-1]["bilder"]
    h.ohne_bild = True
    h.uhr = lambda: echt() + 2 * abo.BILD_AUS_S + 10
    assert not h.ohne_bild
