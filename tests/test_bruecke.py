"""Verbinden, Weg 3 (morph/chats/chat_bridge.py, bridge_registration.py): das Tor mit seinen Karten, der Dienst, die Brücke über stdio und das Eintragen bei Claude.
Mit Attrappen für Karte und Claude Code; kein Konto, kein Netz ausser 127.0.0.1."""
import http.client
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.chats import bridge_registration  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.brain import tool_service  # noqa: E402
from morph.chats import chat_bridge as br  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from test_einrichten import Fragen  # noqa: E402

WURZEL = Path(__file__).resolve().parent.parent


class Karte:
    def __init__(self, *antworten):
        self.antworten, self.gezeigt = list(antworten), []

    def __call__(self, art, wer, text):
        self.gezeigt.append((art, wer, text))
        return self.antworten.pop(0) if self.antworten else "ja"


def tor(karte=None, **mehr):
    getan = []
    griffe = {"sprich": lambda a: getan.append(("sprich", a["text"])) or "Gesagt.", "auftrag": lambda a: getan.append(("auftrag", a["text"])) or "Erledigt.",
              "zettel": lambda a: getan.append(("zettel", a["name"], a["punkte"])) or "OK", "loesche_alles": lambda a: getan.append("nie")}
    t = br.ChatGate(griffe, karte or Karte(), **mehr)
    return t, getan


def satz(ergebnis) -> str:
    return ergebnis["content"][0]["text"]


# -- Karten ------------------------------------------------------------------------------------------------------------------------
def test_erster_aufruf_und_jedes_handeln_brauchen_die_karte():
    k = Karte("ja", "ja", "nein")
    t, getan = tor(k)
    assert not t.call("sprich", {"text": "Hallo"}, "c1", "Claude")["isError"]
    t.call("sprich", {"text": "nochmals"}, "c1", "Claude")
    assert k.gezeigt == [("verbinden", "Claude", "")]
    assert not t.call("auftrag", {"text": "Öffne Spotify"}, "c1", "Claude")["isError"]
    assert satz(t.call("auftrag", {"text": "Schick die Mail"}, "c1", "Claude")) == br.SAYS_CARD_REFUSED
    assert k.gezeigt[1:] == [("auftrag", "Claude", "Öffne Spotify"), ("auftrag", "Claude", "Schick die Mail")]
    assert getan == [("sprich", "Hallo"), ("sprich", "nochmals"), ("auftrag", "Öffne Spotify")]


def test_nein_bleibt_nein_auch_nach_dem_trennen():
    k = Karte("nein")
    t, getan = tor(k)
    for text in "ab":
        assert satz(t.call("sprich", {"text": text}, "c1")) == br.SAYS_REFUSED
    t.disconnect()
    t.stop()
    assert satz(t.call("sprich", {"text": "c"}, "c1")) == br.SAYS_REFUSED and len(k.gezeigt) == 1 and getan == []


def test_niemand_da_ist_kein_nein_aber_er_draengt_nicht():
    zeit = [0.0]
    k = Karte("zeit", "ja")
    t, getan = tor(k, clock=lambda: zeit[0])
    assert satz(t.call("sprich", {"text": "a"}, "c1")) == br.SAYS_NOBODY and satz(t.call("sprich", {"text": "b"}, "c1")) == br.SAYS_NOBODY
    assert len(k.gezeigt) == 1
    zeit[0] = br.LATER_S + 1
    assert not t.call("sprich", {"text": "c"}, "c1")["isError"] and getan == [("sprich", "c")]


def test_besetzt_merkt_er_sich_nicht():
    k = Karte("besetzt", "ja")
    t, _ = tor(k)
    assert satz(t.call("sprich", {"text": "a"}, "c1")) == br.SAYS_BUSY and not t.call("sprich", {"text": "a"}, "c1")["isError"]


def test_getrennt_kommt_nicht_sofort_die_naechste_karte():
    zeit = [0.0]
    k = Karte()
    t, _ = tor(k, clock=lambda: zeit[0])
    t.call("sprich", {"text": "a"}, "c1")
    assert t.disconnect() is True and t.disconnect() is False
    assert "getrennt" in satz(t.call("sprich", {"text": "b"}, "c1")) and len(k.gezeigt) == 1
    zeit[0] = br.DISCONNECTED_S + 1
    assert not t.call("sprich", {"text": "c"}, "c1")["isError"] and len(k.gezeigt) == 2


def test_immer_neue_namen_bekommen_nicht_immer_neue_karten():
    k = Karte(*["nein"] * 50)
    t, _ = tor(k)
    for i in range(12):
        assert t.call("sprich", {"text": "x"}, f"c{i}")["isError"]
    assert len(k.gezeigt) == br.MAX_CARDS


def test_zwei_aufrufe_zugleich_eine_karte():
    offen = threading.Event()

    class Langsam(Karte):
        def __call__(self, *a):
            super().__call__(*a)
            offen.wait(3)
            return "ja"
    k = Langsam()
    t, getan = tor(k)
    faeden = [threading.Thread(target=t.call, args=("sprich", {"text": str(i)}, "c1")) for i in range(3)]
    for f in faeden:
        f.start()
    time.sleep(0.1)
    offen.set()
    for f in faeden:
        f.join(3)
    assert len(k.gezeigt) == 1 and len(getan) == 3


# -- Was ein Chat verlangen darf ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, arg", [
    ("loesche_alles", {}), ("bild", {"wofuer": "x"}), ("left_click", {}), (None, {}), (["sprich"], {}), ("sprich", {}), ("sprich", {"text": 3}), ("sprich", "Hallo"),
    ("sprich", {"text": "x" * 601}), ("sprich", {"text": " \u200b "}), ("auftrag", {"text": "ok", "karte": False}), ("zettel", {"name": "x", "punkte": ["y" * 91]}),
    ("zettel", {"name": "x", "punkte": ["y"] * 31}), ("zettel", {"name": "n" * 31, "punkte": ["y"]})])
def test_falsches_wird_abgelehnt_bevor_etwas_gezeigt_wird(name, arg):
    k = Karte()
    t, getan = tor(k)
    assert t.call(name, arg, "c")["isError"] and getan == [] and k.gezeigt == []


def test_auf_der_karte_steht_genau_was_geschieht():
    k = Karte()
    t, getan = tor(k)
    t.call("auftrag", {"text": "Öffne\u202e Spotify\u200b\x07"}, "c", "Claude\u202e\nCode")
    assert k.gezeigt[-1] == ("auftrag", "Claude Code", "Öffne Spotify") and getan == [("auftrag", "Öffne Spotify")]


def test_zu_oft_und_programmfehler():
    t, getan = tor(clock=lambda: 0.0)
    for _ in range(br.PER_MINUTE):
        t.call("sprich", {"text": "x"}, "c")
    assert satz(t.call("sprich", {"text": "x"}, "c")) == br.SAYS_TOO_OFTEN and len(getan) == br.PER_MINUTE
    t, _ = tor()
    t.actions["sprich"] = lambda a: 1 / 0
    assert satz(t.call("sprich", {"text": "x"}, "c")) == "Programmfehler: ZeroDivisionError"


def test_im_protokoll_steht_nie_was_gesagt_wurde():
    p = EventLog(None)
    t, _ = tor(log=p)
    t.call("sprich", {"text": "geheimer Satz"}, "c")
    t.call("geheimes Werkzeug", {}, "c")
    assert "geheim" not in json.dumps(p.lines) and [z["name"] for z in p.lines] == ["sprich", "?"]


def test_nie_zwei_auftraege_zugleich():
    los = threading.Event()
    t, _ = tor()
    t.actions["auftrag"] = lambda a: los.wait(3) and "Erledigt."
    f = threading.Thread(target=t.call, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    assert satz(t.call("auftrag", {"text": "b"}, "c")) == br.SAYS_BUSY
    assert not t.call("sprich", {"text": "dazwischen"}, "c")["isError"]  # reden darf er dabei
    los.set()
    f.join(3)


def test_bricht_der_chat_seinen_auftrag_ab_haelt_morph_an():
    los, gehalten = threading.Event(), []
    t, _ = tor()
    t.stop_task = lambda: gehalten.append(1)
    t.actions["auftrag"] = lambda a: los.wait(3) and "Erledigt."
    f = threading.Thread(target=t.call, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    t.gone("fremd", "auftrag")
    t.gone("c", "sprich")
    assert gehalten == []
    t.gone("c")  # "lange nichts gehört" beendet nur das Zuhören
    assert gehalten == []
    t.gone("c", "auftrag")
    los.set()
    f.join(3)
    assert gehalten == [1]
    t.gone("c", is_closed=True)
    t.disconnect()
    assert gehalten == [1]  # es läuft keiner mehr


@pytest.mark.parametrize("womit", [lambda t: t.disconnect(), lambda t: t.gone("c", is_closed=True)])
def test_trennen_und_schliessen_halten_den_laufenden_auftrag_des_chats_an(womit):
    los, gehalten = threading.Event(), []
    t, _ = tor()
    t.stop_task = lambda: (gehalten.append(1), los.set())
    t.actions["auftrag"] = lambda a: los.wait(3) and "Angehalten."
    f = threading.Thread(target=t.call, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    womit(t)
    f.join(3)
    los.set()
    assert gehalten == [1]


# -- Zuhören -------------------------------------------------------------------------------------------------------------------------
def hoere(t, chat="c", warte=5):
    aus = []
    f = threading.Thread(target=lambda: aus.append(t.call("hoere", {"warte_s": warte}, chat, f"Chat {chat}")), daemon=True)
    f.start()
    ende = time.monotonic() + 3
    while not (t._listener == chat) and time.monotonic() < ende:
        time.sleep(0.01)
    return f, aus


def test_hoere_nur_mit_taste():
    t, _ = tor()
    assert t.conversation() == "" and not t.put("zu früh", True)
    f, aus = hoere(t)
    assert t.conversation() == "Chat c" and not t.put("aus dem Video", False) and not t.put("  ", True)
    assert t.put(" Mach weiter ", True)
    f.join(3)
    assert satz(aus[0]) == "Der Nutzer sagt: Mach weiter" and t.conversation()  # während er arbeitet, geht der nächste Satz auch an ihn


def test_hoere_haelt_sprich_nicht_auf():
    t, getan = tor()
    f, _ = hoere(t)
    start = time.monotonic()
    t.call("sprich", {"text": "dazwischen"}, "c")
    assert time.monotonic() - start < 1.0 and f.is_alive() and getan
    t.stop()
    f.join(3)


@pytest.mark.parametrize("womit, wort", [("stop", "Stopp gesagt"), ("disconnect", "getrennt")])
def test_stopp_und_trennen_beenden_das_warten_sofort(womit, wort):
    t, _ = tor()
    f, aus = hoere(t, warte=100)
    start = time.monotonic()
    getattr(t, womit)()
    f.join(3)
    assert time.monotonic() - start < 1.0 and wort in satz(aus[0]) and t.conversation() == "" and not t.put("x", True)


def test_stopp_erreicht_auch_einen_chat_der_gerade_arbeitet_aber_nur_kurz(monkeypatch):
    t, getan = tor()
    t.call("sprich", {"text": "a"}, "c")
    t.stop()
    r = t.call("auftrag", {"text": "weiter"}, "c")
    assert r["isError"] and "Stopp gesagt" in satz(r) and getan == [("sprich", "a")]
    assert not t.call("sprich", {"text": "b"}, "c")["isError"]  # einmal genügt, danach darf der Nutzer im Chat neu anfangen
    t.stop()
    monkeypatch.setattr(br, "REASON_HOLDS_S", -1.0)
    assert not t.call("sprich", {"text": "c"}, "c")["isError"]


def test_ein_zweiter_chat_uebernimmt():
    t, _ = tor()
    f1, aus1 = hoere(t, "c1")
    f2, aus2 = hoere(t, "c2")
    f1.join(3)
    assert "anderer Chat" in satz(aus1[0]) and t.conversation() == "Chat c2"
    t.put("für zwei", True)
    f2.join(3)
    assert "für zwei" in satz(aus2[0])


def test_ein_abgebrochenes_hoere_nimmt_keinen_satz_mit():
    t, _ = tor()
    f1, _ = hoere(t)
    f2, aus = hoere(t)
    f1.join(3)
    time.sleep(0.1)
    t.put("los", True)
    f2.join(3)
    assert "los" in satz(aus[0])
    f3, _ = hoere(t)
    t.gone("fremd")
    assert t.conversation()
    t.gone("c", "hoere")
    f3.join(3)
    assert t.conversation() == ""


def test_eine_wortlos_beendete_bruecke_faellt_auf(monkeypatch):
    monkeypatch.setattr(br, "DEAD_AFTER_S", 0.3)
    t, _ = tor()
    t.heartbeat("c")
    f, _ = hoere(t, warte=100)
    assert t.conversation()
    f.join(3)
    assert not f.is_alive() and t.conversation() == "" and not t.put("x", True)


def test_lange_nichts_gehoert_beendet_die_schleife(monkeypatch):
    t, _ = tor()
    t.call("sprich", {"text": "a"}, "c")
    zeit = [0.0]
    monkeypatch.setattr(br.time, "monotonic", lambda: zeit.__setitem__(0, zeit[0] + 3.0) or zeit[0])
    texte = [satz(t.call("hoere", {"warte_s": "x"}, "c")) for _ in range(br.MAX_EMPTY)]
    assert "wieder auf" in texte[0] and "nicht mehr" in texte[-1] and t._listener == ""


# -- Dienst und Brücke ---------------------------------------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform == "win32", reason="Unter Windows wird sie wortlos beendet, dafür gibt es das Lebenszeichen")
def test_beim_beenden_durch_claude_sagt_sie_noch_bescheid(dienst):
    los = f"import sys; sys.path.append({str(WURZEL)!r}); from morph.__main__ import main; sys.exit(main(['bruecke', {str(dienst.datei)!r}]))"
    p = subprocess.Popen([sys.executable, "-I", "-c", los], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.stdin.write((rpc(1, "tools/call", name="hoere", arguments={"warte_s": 100}) + "\n").encode())
    p.stdin.flush()
    assert warte_auf(dienst.tor.conversation, 10)
    p.terminate()
    assert p.wait(10) == 0 and warte_auf(lambda: not dienst.tor.conversation()) and p.stderr.read() == b""


@pytest.fixture
def dienst(tmp_path):
    t, getan = tor()
    d = br.chat_service(t, EventLog(None)).start()
    datei = br.connection_file(tmp_path)
    br.write_connection(datei, d.url, d.token)
    yield N(tor=t, done=getan, d=d, datei=datei)
    d.close()


def warte_auf(bedingung, s=3.0) -> bool:
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    return bool(bedingung())


def rpc(kennung, methode, **params) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": kennung, "method": methode, "params": params})


def durch_die_bruecke(datei, *zeilen) -> dict:
    aus = io.StringIO()
    br.Bridge(datei, aus).run(io.StringIO("\n".join(zeilen) + "\n"))
    return {a["id"]: a for a in map(json.loads, aus.getvalue().splitlines())}


def test_bruecke_ganz_durch(dienst):
    a = durch_die_bruecke(dienst.datei, rpc(1, "initialize", protocolVersion="2099-01-01", clientInfo={"name": "claude-code"}), '{"jsonrpc":"2.0","method":"notifications/initialized"}',
                          "kaputt", "[1]", rpc(2, "tools/list"), rpc(3, "tools/call", name="sprich", arguments={"text": "Grüezi"}), rpc(4, "gibtsnicht"), rpc(5, "ping"))
    assert a[1]["result"]["protocolVersion"] == "2025-06-18" and "Morph" in a[1]["result"]["instructions"] and a[5]["result"] == {}
    assert {w["name"] for w in a[2]["result"]["tools"]} == {"sprich", "hoere", "zettel", "bild", "auftrag"}
    assert a[3]["result"] == {"content": [{"type": "text", "text": "Gesagt."}], "isError": False} and a[4]["error"]["code"] == -32601
    assert dienst.done == [("sprich", "Grüezi")] and dienst.tor.card.gezeigt == [("verbinden", "claude-code", "")]


def test_abbruch_im_chat_kommt_bei_morph_an(dienst):
    aus = io.StringIO()
    b = br.Bridge(dienst.datei, aus)
    b.on_line(rpc(7, "tools/call", name="hoere", arguments={"warte_s": 100}))
    ende = time.monotonic() + 3
    while not dienst.tor.conversation() and time.monotonic() < ende:
        time.sleep(0.01)
    assert dienst.tor.conversation() and warte_auf(lambda: dienst.tor._heartbeats)  # und sie meldet sich, solange er zuhört
    b.on_line(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}))
    for f in b.threads:
        f.join(3)
    assert dienst.tor.conversation() == "" and aus.getvalue() == ""  # auf einen abgebrochenen Aufruf keine Antwort


def test_bruecke_ohne_morph_und_nie_an_fremde(tmp_path, dienst):
    for i, inhalt in enumerate(({"url": "http://boese.example:80/mcp", "token": "t"}, {"url": "https://127.0.0.1:1/mcp", "token": "t"}, {"url": "http://127.0.0.1:1/mcp", "token": "t"}, [], None)):
        datei = tmp_path / f"{i}.json"
        if inhalt is not None:
            datei.write_text(json.dumps(inhalt))
        a = durch_die_bruecke(datei, rpc(1, "tools/list"), rpc(2, "tools/call", name="sprich", arguments={"text": "x"}))
        assert a[1]["result"]["tools"] and a[2]["result"]["isError"] and "läuft gerade nicht" in satz(a[2]["result"])


def test_dienst_ohne_token_und_aus_dem_browser(dienst):
    def code(**kopf):
        r = urllib.request.Request(dienst.d.url, rpc(1, "tools/call", name="sprich", arguments={"text": "x"}).encode(), kopf)
        try:
            return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=5).status
        except urllib.error.HTTPError as e:
            return e.code
    gut = {"Authorization": f"Bearer {dienst.d.token}"}
    assert (code(), code(**gut, Origin="https://boese.example"), code(**gut)) == (401, 403, 200)
    assert dienst.done == [("sprich", "x")] and dienst.d._server.server_address[0] == "127.0.0.1"


def test_a_rejected_request_is_read_to_its_end(dienst):
    """Otherwise its body is taken for the next request on the same connection, and Windows drops the answer."""
    connection = http.client.HTTPConnection("127.0.0.1", dienst.d.port, timeout=5)
    call = rpc(1, "tools/call", name="sprich", arguments={"text": "x"})
    codes = []
    for headers in ({}, {"Authorization": f"Bearer {dienst.d.token}"}):
        connection.request("POST", "/mcp", call, headers)
        answer = connection.getresponse()
        answer.read()
        codes.append(answer.status)
    connection.close()
    assert codes == [401, 200] and dienst.done == [("sprich", "x")]


def test_a_body_that_never_comes_does_not_hold_the_service(dienst, monkeypatch):
    monkeypatch.setattr(tool_service, "BODY_TIMEOUT_S", 0.2)
    with socket.create_connection(("127.0.0.1", dienst.d.port), timeout=5) as half:
        half.sendall(b"POST /mcp HTTP/1.1\r\nHost: x\r\nContent-Length: 50\r\n\r\n{")
        assert half.makefile("rb").read().startswith(b"HTTP/1.1 401")  # answered and closed


def test_neues_token_bei_jedem_start_und_nur_fuer_mich(dienst, tmp_path):
    zweiter = br.chat_service(tor()[0])
    assert zweiter.token != dienst.d.token
    zweiter._server.server_close()
    assert [p.name for p in dienst.datei.parent.iterdir()] == ["morph.json"]
    if sys.platform != "win32":
        assert dienst.datei.stat().st_mode & 0o777 == 0o600 and dienst.datei.parent.stat().st_mode & 0o777 == 0o700


def test_als_eigener_prozess_nur_mcp_auf_der_ausgabe(dienst, tmp_path):
    (tmp_path / "json.py").write_text("raise SystemExit('fremder Code')")
    los = f"import sys; sys.path.append({str(WURZEL)!r}); from morph.__main__ import main; sys.exit(main(['bruecke', {str(dienst.datei)!r}]))"
    r = subprocess.run([sys.executable, "-I", "-c", los], input=(rpc(1, "initialize", clientInfo={"title": "Claude Ü"}) + "\n" + rpc(2, "tools/call", name="sprich", arguments={"text": "Grüezi"}) + "\n").encode(),
                       capture_output=True, cwd=tmp_path, timeout=60)
    zeilen = r.stdout.split(b"\n")
    assert r.returncode == 0 and zeilen[-1] == b"" and b"\r" not in r.stdout and [json.loads(z)["id"] for z in zeilen[:-1]] == [1, 2]
    assert dienst.done == [("sprich", "Grüezi")] and dienst.tor.card.gezeigt[0][1] == "Claude Ü"


# -- Eintragen -------------------------------------------------------------------------------------------------------------------------
class Lauf:
    """Attrappe für subprocess.run: merkt sich die Befehle; mcp add gelingt, ausser es ist schon da."""

    def __init__(self, da="", startet=True):
        self.befehle, self.da, self.startet = [], da, startet

    def __call__(self, befehl, **k):
        self.befehle.append(befehl)
        if "bruecke" in befehl and "mcp" not in befehl:
            return N(returncode=0 if self.startet else 1, stdout="", stderr="")
        if "get" in befehl:
            return N(returncode=0, stdout=self.da, stderr="")
        return N(returncode=1 if self.da else 0, stdout="", stderr="MCP server morph already exists in user config" if self.da else "")


def richte_ein(tmp_path, *antworten, lauf=None, dateien=(), claude=lambda: ["claude"]):
    ui, gemerkt, lauf = Fragen(*antworten), [], lauf or Lauf()
    code = bridge_registration.connect(ui, True, claude=claude, run_command=lauf, configs=list(dateien), save=gemerkt.append, python="py thon", data_folder=tmp_path)
    return N(code=code, ui=ui, gemerkt=gemerkt, lauf=lauf)


def test_zeigt_genau_was_es_ausfuehrt_und_schaltet_ein(tmp_path):
    e = richte_ein(tmp_path, "ja")
    start = ["py thon", "-I", "-m", "morph", "bruecke", str(br.connection_file(tmp_path))]
    assert e.lauf.befehle == [start, ["claude", "mcp", "add", "--scope", "user", "morph", "--", *start]]
    assert "claude mcp add --scope user morph -- \"py thon\" -I -m morph bruecke" in e.ui.alles() and (e.code, e.gemerkt) == (0, [True])


@pytest.mark.parametrize("antworten", [("nein",), ("",), (), ("vielleicht",)])
def test_ohne_ja_geschieht_nichts(tmp_path, antworten):
    e = richte_ein(tmp_path, *antworten)
    assert (e.code, e.gemerkt) == (1, []) and all("mcp" not in b for b in e.lauf.befehle)


def test_ohne_konsole_oder_wenn_die_bruecke_nicht_startet(tmp_path):
    ui = Fragen("ja")
    assert bridge_registration.connect(ui, False, claude=lambda: ["claude"], run_command=Lauf(), configs=[], save=lambda an: 1 / 0) == 1 and "connect" not in ui.alles()
    e = richte_ein(tmp_path, "ja", lauf=Lauf(startet=False))
    assert (e.code, e.gemerkt) == (1, []) and len(e.lauf.befehle) == 1


def test_schon_eingetragen(tmp_path):
    datei = str(br.connection_file(tmp_path))
    e = richte_ein(tmp_path, "ja", lauf=Lauf(da=f"Command: py thon\n Args: -I -m morph bruecke {datei}"))
    assert (e.code, e.gemerkt) == (0, [True]) and "schon eingetragen" in e.ui.alles()
    e = richte_ein(tmp_path, "ja", lauf=Lauf(da="Command: anderes"))
    assert (e.code, e.gemerkt) == (1, []) and "claude mcp remove --scope user morph" in e.ui.alles()


ALT = '{\r\n  "theme": "dark",\r\n  "mcpServers": {"anderer": {"command": "x", "env": {"A": "ü"}}},\r\n  "zuletzt": [1, 2]\r\n}'


def test_desktop_app_eigene_frage_kopie_und_alles_andere_bleibt(tmp_path):
    datei = tmp_path / "claude_desktop_config.json"
    datei.write_bytes(b"\xef\xbb\xbf" + ALT.encode())
    e = richte_ein(tmp_path, "nein", "ja", dateien=[datei])
    neu = json.loads(datei.read_text(encoding="utf-8"))
    assert (e.code, e.gemerkt) == (0, [True]) and neu.pop("mcpServers") == {"anderer": {"command": "x", "env": {"A": "ü"}}, "morph": {"command": "py thon", "args": e.lauf.befehle[0][1:]}}
    assert neu == {"theme": "dark", "zuletzt": [1, 2]} and '"morph"' in e.ui.alles() and str(datei) in e.ui.alles()
    kopien = [p for p in tmp_path.iterdir() if "vor-morph" in p.name]
    assert len(kopien) == 1 and kopien[0].read_bytes() == b"\xef\xbb\xbf" + ALT.encode() and str(kopien[0]) in e.ui.alles()
    e = richte_ein(tmp_path, "nein", dateien=[datei])  # nochmals: schon da, keine Frage, keine neue Kopie
    assert e.code == 0 and "steht Morph schon" in e.ui.alles() and len([p for p in tmp_path.iterdir() if "vor-morph" in p.name]) == 1


@pytest.mark.parametrize("inhalt", ["{kaputt", "[1]", '{"mcpServers": []}', '{"a": 1, "a": 2}', '{"mcpServers": {"morph": {"command": "ein anderer"}}}', '// Kommentar\n{}'])
def test_was_er_nicht_versteht_fasst_er_nicht_an(tmp_path, inhalt):
    datei = tmp_path / "claude_desktop_config.json"
    datei.write_text(inhalt)
    e = richte_ein(tmp_path, "nein", "ja", dateien=[datei])
    assert (e.code, e.gemerkt) == (1, []) and datei.read_text() == inhalt and len(list(tmp_path.glob("claude_desktop*"))) == 1


def test_eigener_alter_eintrag_wird_ersetzt_nein_laesst_alles(tmp_path):
    datei = tmp_path / "claude_desktop_config.json"
    alt = {"mcpServers": {"morph": {"command": "alt", "args": ["-m", "morph", "bruecke", "weg.json"]}}}
    datei.write_text(json.dumps(alt))
    assert richte_ein(tmp_path, "nein", "nein", dateien=[datei]).code == 1 and json.loads(datei.read_text()) == alt
    assert richte_ein(tmp_path, "nein", "ja", dateien=[datei]).code == 0 and json.loads(datei.read_text())["mcpServers"]["morph"]["command"] == "py thon"


def test_wo_die_desktop_app_ihre_datei_hat(tmp_path):
    env = {"APPDATA": str(tmp_path / "R"), "LOCALAPPDATA": str(tmp_path / "L")}
    assert bridge_registration.desktop_configs(env) == [] and bridge_registration.desktop_configs({}) == []
    klassisch, store = tmp_path / "R" / "Claude", tmp_path / "L" / "Packages" / "Claude_abc" / "LocalCache" / "Roaming" / "Claude"
    for o in (klassisch, store):
        o.mkdir(parents=True)
        (o / "claude_desktop_config.json").write_text("{}")
    assert bridge_registration.desktop_configs(env) == [klassisch / "claude_desktop_config.json", store / "claude_desktop_config.json"]


def test_vorgabe_ist_aus_und_der_befehl_merkt_es(tmp_path, monkeypatch):
    assert configuration.connection_on(configuration.read()) is False and not configuration.connection_on({"verbinden": {"an": "true"}}) and not configuration.connection_on({})
    ohne = (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8").split("[verbinden]")[0]  # wie eine ältere Datei ohne diesen Abschnitt
    (tmp_path / "einstellungen.toml").write_text(ohne, encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    bridge_registration._save_enabled(True)
    assert configuration.connection_on(configuration.read_leniently(tmp_path))
    import morph.__main__ as haupt
    from program_parts import replace_in_main
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    for wort in (["verbinden", "aus"], ["connect", "off"]):
        assert haupt.main(wort) == 0 and not configuration.connection_on(configuration.read_leniently(tmp_path))
    assert "claude mcp remove" in gesagt[0]
    monkeypatch.setattr(haupt.installation, "is_interactive", lambda: False)
    assert haupt.main(["connect"]) == 1
    assert haupt.COMMANDS["verbinden"] == ("verbinden", "connect") and os.name
