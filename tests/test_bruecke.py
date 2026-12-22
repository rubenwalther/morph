"""Verbinden, Weg 3 (dirigent/bruecke.py, anschluss.py): das Tor mit seinen Karten, der Dienst, die Brücke über stdio und das Eintragen bei Claude.
Mit Attrappen für Karte und Claude Code; kein Konto, kein Netz ausser 127.0.0.1."""
import io
import json
import os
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
from dirigent import anschluss, konfig  # noqa: E402
from dirigent import bruecke as br  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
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
    t = br.ChatTor(griffe, karte or Karte(), **mehr)
    return t, getan


def satz(ergebnis) -> str:
    return ergebnis["content"][0]["text"]


# -- Karten ------------------------------------------------------------------------------------------------------------------------
def test_erster_aufruf_und_jedes_handeln_brauchen_die_karte():
    k = Karte("ja", "ja", "nein")
    t, getan = tor(k)
    assert not t.rufe("sprich", {"text": "Hallo"}, "c1", "Claude")["isError"]
    t.rufe("sprich", {"text": "nochmals"}, "c1", "Claude")
    assert k.gezeigt == [("verbinden", "Claude", "")]
    assert not t.rufe("auftrag", {"text": "Öffne Spotify"}, "c1", "Claude")["isError"]
    assert satz(t.rufe("auftrag", {"text": "Schick die Mail"}, "c1", "Claude")) == br.S_KARTE_NEIN
    assert k.gezeigt[1:] == [("auftrag", "Claude", "Öffne Spotify"), ("auftrag", "Claude", "Schick die Mail")]
    assert getan == [("sprich", "Hallo"), ("sprich", "nochmals"), ("auftrag", "Öffne Spotify")]


def test_nein_bleibt_nein_auch_nach_dem_trennen():
    k = Karte("nein")
    t, getan = tor(k)
    for text in "ab":
        assert satz(t.rufe("sprich", {"text": text}, "c1")) == br.S_NEIN
    t.trennen()
    t.stopp()
    assert satz(t.rufe("sprich", {"text": "c"}, "c1")) == br.S_NEIN and len(k.gezeigt) == 1 and getan == []


def test_niemand_da_ist_kein_nein_aber_er_draengt_nicht():
    zeit = [0.0]
    k = Karte("zeit", "ja")
    t, getan = tor(k, uhr=lambda: zeit[0])
    assert satz(t.rufe("sprich", {"text": "a"}, "c1")) == br.S_NIEMAND and satz(t.rufe("sprich", {"text": "b"}, "c1")) == br.S_NIEMAND
    assert len(k.gezeigt) == 1
    zeit[0] = br.SPAETER_S + 1
    assert not t.rufe("sprich", {"text": "c"}, "c1")["isError"] and getan == [("sprich", "c")]


def test_besetzt_merkt_er_sich_nicht():
    k = Karte("besetzt", "ja")
    t, _ = tor(k)
    assert satz(t.rufe("sprich", {"text": "a"}, "c1")) == br.S_BESETZT and not t.rufe("sprich", {"text": "a"}, "c1")["isError"]


def test_getrennt_kommt_nicht_sofort_die_naechste_karte():
    zeit = [0.0]
    k = Karte()
    t, _ = tor(k, uhr=lambda: zeit[0])
    t.rufe("sprich", {"text": "a"}, "c1")
    assert t.trennen() is True and t.trennen() is False
    assert "getrennt" in satz(t.rufe("sprich", {"text": "b"}, "c1")) and len(k.gezeigt) == 1
    zeit[0] = br.GETRENNT_S + 1
    assert not t.rufe("sprich", {"text": "c"}, "c1")["isError"] and len(k.gezeigt) == 2


def test_immer_neue_namen_bekommen_nicht_immer_neue_karten():
    k = Karte(*["nein"] * 50)
    t, _ = tor(k)
    for i in range(12):
        assert t.rufe("sprich", {"text": "x"}, f"c{i}")["isError"]
    assert len(k.gezeigt) == br.KARTEN_MAX


def test_zwei_aufrufe_zugleich_eine_karte():
    offen = threading.Event()

    class Langsam(Karte):
        def __call__(self, *a):
            super().__call__(*a)
            offen.wait(3)
            return "ja"
    k = Langsam()
    t, getan = tor(k)
    faeden = [threading.Thread(target=t.rufe, args=("sprich", {"text": str(i)}, "c1")) for i in range(3)]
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
    assert t.rufe(name, arg, "c")["isError"] and getan == [] and k.gezeigt == []


def test_auf_der_karte_steht_genau_was_geschieht():
    k = Karte()
    t, getan = tor(k)
    t.rufe("auftrag", {"text": "Öffne\u202e Spotify\u200b\x07"}, "c", "Claude\u202e\nCode")
    assert k.gezeigt[-1] == ("auftrag", "Claude Code", "Öffne Spotify") and getan == [("auftrag", "Öffne Spotify")]


def test_zu_oft_und_programmfehler():
    t, getan = tor(uhr=lambda: 0.0)
    for _ in range(br.JE_MINUTE):
        t.rufe("sprich", {"text": "x"}, "c")
    assert satz(t.rufe("sprich", {"text": "x"}, "c")) == br.S_ZU_OFT and len(getan) == br.JE_MINUTE
    t, _ = tor()
    t.griffe["sprich"] = lambda a: 1 / 0
    assert satz(t.rufe("sprich", {"text": "x"}, "c")) == "Programmfehler: ZeroDivisionError"


def test_im_protokoll_steht_nie_was_gesagt_wurde():
    p = Protokoll(None)
    t, _ = tor(protokoll=p)
    t.rufe("sprich", {"text": "geheimer Satz"}, "c")
    t.rufe("geheimes Werkzeug", {}, "c")
    assert "geheim" not in json.dumps(p.zeilen) and [z["name"] for z in p.zeilen] == ["sprich", "?"]


def test_nie_zwei_auftraege_zugleich():
    los = threading.Event()
    t, _ = tor()
    t.griffe["auftrag"] = lambda a: los.wait(3) and "Erledigt."
    f = threading.Thread(target=t.rufe, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    assert satz(t.rufe("auftrag", {"text": "b"}, "c")) == br.S_BESETZT
    assert not t.rufe("sprich", {"text": "dazwischen"}, "c")["isError"]  # reden darf er dabei
    los.set()
    f.join(3)


def test_bricht_der_chat_seinen_auftrag_ab_haelt_morph_an():
    los, gehalten = threading.Event(), []
    t, _ = tor()
    t.halt = lambda: gehalten.append(1)
    t.griffe["auftrag"] = lambda a: los.wait(3) and "Erledigt."
    f = threading.Thread(target=t.rufe, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    t.weg("fremd", "auftrag")
    t.weg("c", "sprich")
    assert gehalten == []
    t.weg("c")  # "lange nichts gehört" beendet nur das Zuhören
    assert gehalten == []
    t.weg("c", "auftrag")
    los.set()
    f.join(3)
    assert gehalten == [1]
    t.weg("c", zu=True)
    t.trennen()
    assert gehalten == [1]  # es läuft keiner mehr


@pytest.mark.parametrize("womit", [lambda t: t.trennen(), lambda t: t.weg("c", zu=True)])
def test_trennen_und_schliessen_halten_den_laufenden_auftrag_des_chats_an(womit):
    los, gehalten = threading.Event(), []
    t, _ = tor()
    t.halt = lambda: (gehalten.append(1), los.set())
    t.griffe["auftrag"] = lambda a: los.wait(3) and "Angehalten."
    f = threading.Thread(target=t.rufe, args=("auftrag", {"text": "a"}, "c"))
    f.start()
    time.sleep(0.1)
    womit(t)
    f.join(3)
    los.set()
    assert gehalten == [1]


# -- Zuhören -------------------------------------------------------------------------------------------------------------------------
def hoere(t, chat="c", warte=5):
    aus = []
    f = threading.Thread(target=lambda: aus.append(t.rufe("hoere", {"warte_s": warte}, chat, f"Chat {chat}")), daemon=True)
    f.start()
    ende = time.monotonic() + 3
    while not (t._hoerer == chat) and time.monotonic() < ende:
        time.sleep(0.01)
    return f, aus


def test_hoere_nur_mit_taste():
    t, _ = tor()
    assert t.gespraech() == "" and not t.lege("zu früh", True)
    f, aus = hoere(t)
    assert t.gespraech() == "Chat c" and not t.lege("aus dem Video", False) and not t.lege("  ", True)
    assert t.lege(" Mach weiter ", True)
    f.join(3)
    assert satz(aus[0]) == "Der Nutzer sagt: Mach weiter" and t.gespraech()  # während er arbeitet, geht der nächste Satz auch an ihn


def test_hoere_haelt_sprich_nicht_auf():
    t, getan = tor()
    f, _ = hoere(t)
    start = time.monotonic()
    t.rufe("sprich", {"text": "dazwischen"}, "c")
    assert time.monotonic() - start < 1.0 and f.is_alive() and getan
    t.stopp()
    f.join(3)


@pytest.mark.parametrize("womit, wort", [("stopp", "Stopp gesagt"), ("trennen", "getrennt")])
def test_stopp_und_trennen_beenden_das_warten_sofort(womit, wort):
    t, _ = tor()
    f, aus = hoere(t, warte=100)
    start = time.monotonic()
    getattr(t, womit)()
    f.join(3)
    assert time.monotonic() - start < 1.0 and wort in satz(aus[0]) and t.gespraech() == "" and not t.lege("x", True)


def test_stopp_erreicht_auch_einen_chat_der_gerade_arbeitet_aber_nur_kurz(monkeypatch):
    t, getan = tor()
    t.rufe("sprich", {"text": "a"}, "c")
    t.stopp()
    r = t.rufe("auftrag", {"text": "weiter"}, "c")
    assert r["isError"] and "Stopp gesagt" in satz(r) and getan == [("sprich", "a")]
    assert not t.rufe("sprich", {"text": "b"}, "c")["isError"]  # einmal genügt, danach darf der Nutzer im Chat neu anfangen
    t.stopp()
    monkeypatch.setattr(br, "GRUND_S", -1.0)
    assert not t.rufe("sprich", {"text": "c"}, "c")["isError"]


def test_ein_zweiter_chat_uebernimmt():
    t, _ = tor()
    f1, aus1 = hoere(t, "c1")
    f2, aus2 = hoere(t, "c2")
    f1.join(3)
    assert "anderer Chat" in satz(aus1[0]) and t.gespraech() == "Chat c2"
    t.lege("für zwei", True)
    f2.join(3)
    assert "für zwei" in satz(aus2[0])


def test_ein_abgebrochenes_hoere_nimmt_keinen_satz_mit():
    t, _ = tor()
    f1, _ = hoere(t)
    f2, aus = hoere(t)
    f1.join(3)
    time.sleep(0.1)
    t.lege("los", True)
    f2.join(3)
    assert "los" in satz(aus[0])
    f3, _ = hoere(t)
    t.weg("fremd")
    assert t.gespraech()
    t.weg("c", "hoere")
    f3.join(3)
    assert t.gespraech() == ""


def test_eine_wortlos_beendete_bruecke_faellt_auf(monkeypatch):
    monkeypatch.setattr(br, "TOT_S", 0.3)
    t, _ = tor()
    t.da("c")
    f, _ = hoere(t, warte=100)
    assert t.gespraech()
    f.join(3)
    assert not f.is_alive() and t.gespraech() == "" and not t.lege("x", True)


def test_lange_nichts_gehoert_beendet_die_schleife(monkeypatch):
    t, _ = tor()
    t.rufe("sprich", {"text": "a"}, "c")
    zeit = [0.0]
    monkeypatch.setattr(br.time, "monotonic", lambda: zeit.__setitem__(0, zeit[0] + 3.0) or zeit[0])
    texte = [satz(t.rufe("hoere", {"warte_s": "x"}, "c")) for _ in range(br.LEER_MAX)]
    assert "wieder auf" in texte[0] and "nicht mehr" in texte[-1] and t._hoerer == ""


# -- Dienst und Brücke ---------------------------------------------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform == "win32", reason="Unter Windows wird sie wortlos beendet, dafür gibt es das Lebenszeichen")
def test_beim_beenden_durch_claude_sagt_sie_noch_bescheid(dienst):
    los = f"import sys; sys.path.append({str(WURZEL)!r}); from dirigent.__main__ import haupt; sys.exit(haupt(['bruecke', {str(dienst.datei)!r}]))"
    p = subprocess.Popen([sys.executable, "-I", "-c", los], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.stdin.write((rpc(1, "tools/call", name="hoere", arguments={"warte_s": 100}) + "\n").encode())
    p.stdin.flush()
    assert warte_auf(dienst.tor.gespraech, 10)
    p.terminate()
    assert p.wait(10) == 0 and warte_auf(lambda: not dienst.tor.gespraech()) and p.stderr.read() == b""


@pytest.fixture
def dienst(tmp_path):
    t, getan = tor()
    d = br.chat_dienst(t, Protokoll(None)).start()
    datei = br.verbindungsdatei(tmp_path)
    br.verbindung_schreiben(datei, d.url, d.token)
    yield N(tor=t, getan=getan, d=d, datei=datei)
    d.ende()


def warte_auf(bedingung, s=3.0) -> bool:
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    return bool(bedingung())


def rpc(kennung, methode, **params) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": kennung, "method": methode, "params": params})


def durch_die_bruecke(datei, *zeilen) -> dict:
    aus = io.StringIO()
    br.Bruecke(datei, aus).lauf(io.StringIO("\n".join(zeilen) + "\n"))
    return {a["id"]: a for a in map(json.loads, aus.getvalue().splitlines())}


def test_bruecke_ganz_durch(dienst):
    a = durch_die_bruecke(dienst.datei, rpc(1, "initialize", protocolVersion="2099-01-01", clientInfo={"name": "claude-code"}), '{"jsonrpc":"2.0","method":"notifications/initialized"}',
                          "kaputt", "[1]", rpc(2, "tools/list"), rpc(3, "tools/call", name="sprich", arguments={"text": "Grüezi"}), rpc(4, "gibtsnicht"), rpc(5, "ping"))
    assert a[1]["result"]["protocolVersion"] == "2025-06-18" and "Morph" in a[1]["result"]["instructions"] and a[5]["result"] == {}
    assert {w["name"] for w in a[2]["result"]["tools"]} == {"sprich", "hoere", "zettel", "bild", "auftrag"}
    assert a[3]["result"] == {"content": [{"type": "text", "text": "Gesagt."}], "isError": False} and a[4]["error"]["code"] == -32601
    assert dienst.getan == [("sprich", "Grüezi")] and dienst.tor.karte.gezeigt == [("verbinden", "claude-code", "")]


def test_abbruch_im_chat_kommt_bei_morph_an(dienst):
    aus = io.StringIO()
    b = br.Bruecke(dienst.datei, aus)
    b.zeile(rpc(7, "tools/call", name="hoere", arguments={"warte_s": 100}))
    ende = time.monotonic() + 3
    while not dienst.tor.gespraech() and time.monotonic() < ende:
        time.sleep(0.01)
    assert dienst.tor.gespraech() and warte_auf(lambda: dienst.tor._herz)  # und sie meldet sich, solange er zuhört
    b.zeile(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 7}}))
    for f in b.faeden:
        f.join(3)
    assert dienst.tor.gespraech() == "" and aus.getvalue() == ""  # auf einen abgebrochenen Aufruf keine Antwort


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
    assert dienst.getan == [("sprich", "x")] and dienst.d._server.server_address[0] == "127.0.0.1"


def test_neues_token_bei_jedem_start_und_nur_fuer_mich(dienst, tmp_path):
    zweiter = br.chat_dienst(tor()[0])
    assert zweiter.token != dienst.d.token
    zweiter._server.server_close()
    assert [p.name for p in dienst.datei.parent.iterdir()] == ["morph.json"]
    if sys.platform != "win32":
        assert dienst.datei.stat().st_mode & 0o777 == 0o600 and dienst.datei.parent.stat().st_mode & 0o777 == 0o700


def test_als_eigener_prozess_nur_mcp_auf_der_ausgabe(dienst, tmp_path):
    (tmp_path / "json.py").write_text("raise SystemExit('fremder Code')")
    los = f"import sys; sys.path.append({str(WURZEL)!r}); from dirigent.__main__ import haupt; sys.exit(haupt(['bruecke', {str(dienst.datei)!r}]))"
    r = subprocess.run([sys.executable, "-I", "-c", los], input=(rpc(1, "initialize", clientInfo={"title": "Claude Ü"}) + "\n" + rpc(2, "tools/call", name="sprich", arguments={"text": "Grüezi"}) + "\n").encode(),
                       capture_output=True, cwd=tmp_path, timeout=60)
    zeilen = r.stdout.split(b"\n")
    assert r.returncode == 0 and zeilen[-1] == b"" and b"\r" not in r.stdout and [json.loads(z)["id"] for z in zeilen[:-1]] == [1, 2]
    assert dienst.getan == [("sprich", "Grüezi")] and dienst.tor.karte.gezeigt[0][1] == "Claude Ü"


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
    code = anschluss.einrichten(ui, True, claude=claude, lauf=lauf, dateien=list(dateien), merken=gemerkt.append, python="py thon", daten=tmp_path)
    return N(code=code, ui=ui, gemerkt=gemerkt, lauf=lauf)


def test_zeigt_genau_was_es_ausfuehrt_und_schaltet_ein(tmp_path):
    e = richte_ein(tmp_path, "ja")
    start = ["py thon", "-I", "-m", "dirigent", "bruecke", str(br.verbindungsdatei(tmp_path))]
    assert e.lauf.befehle == [start, ["claude", "mcp", "add", "--scope", "user", "morph", "--", *start]]
    assert "claude mcp add --scope user morph -- \"py thon\" -I -m dirigent bruecke" in e.ui.alles() and (e.code, e.gemerkt) == (0, [True])


@pytest.mark.parametrize("antworten", [("nein",), ("",), (), ("vielleicht",)])
def test_ohne_ja_geschieht_nichts(tmp_path, antworten):
    e = richte_ein(tmp_path, *antworten)
    assert (e.code, e.gemerkt) == (1, []) and all("mcp" not in b for b in e.lauf.befehle)


def test_ohne_konsole_oder_wenn_die_bruecke_nicht_startet(tmp_path):
    ui = Fragen("ja")
    assert anschluss.einrichten(ui, False, claude=lambda: ["claude"], lauf=Lauf(), dateien=[], merken=lambda an: 1 / 0) == 1 and "connect" not in ui.alles()
    e = richte_ein(tmp_path, "ja", lauf=Lauf(startet=False))
    assert (e.code, e.gemerkt) == (1, []) and len(e.lauf.befehle) == 1


def test_schon_eingetragen(tmp_path):
    datei = str(br.verbindungsdatei(tmp_path))
    e = richte_ein(tmp_path, "ja", lauf=Lauf(da=f"Command: py thon\n Args: -I -m dirigent bruecke {datei}"))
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
    alt = {"mcpServers": {"morph": {"command": "alt", "args": ["-m", "dirigent", "bruecke", "weg.json"]}}}
    datei.write_text(json.dumps(alt))
    assert richte_ein(tmp_path, "nein", "nein", dateien=[datei]).code == 1 and json.loads(datei.read_text()) == alt
    assert richte_ein(tmp_path, "nein", "ja", dateien=[datei]).code == 0 and json.loads(datei.read_text())["mcpServers"]["morph"]["command"] == "py thon"


def test_wo_die_desktop_app_ihre_datei_hat(tmp_path):
    env = {"APPDATA": str(tmp_path / "R"), "LOCALAPPDATA": str(tmp_path / "L")}
    assert anschluss.desktop_dateien(env) == [] and anschluss.desktop_dateien({}) == []
    klassisch, store = tmp_path / "R" / "Claude", tmp_path / "L" / "Packages" / "Claude_abc" / "LocalCache" / "Roaming" / "Claude"
    for o in (klassisch, store):
        o.mkdir(parents=True)
        (o / "claude_desktop_config.json").write_text("{}")
    assert anschluss.desktop_dateien(env) == [klassisch / "claude_desktop_config.json", store / "claude_desktop_config.json"]


def test_vorgabe_ist_aus_und_der_befehl_merkt_es(tmp_path, monkeypatch):
    assert konfig.verbinden_an(konfig.lies()) is False and not konfig.verbinden_an({"verbinden": {"an": "true"}}) and not konfig.verbinden_an({})
    ohne = (konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8").split("[verbinden]")[0]  # wie eine ältere Datei ohne diesen Abschnitt
    (tmp_path / "einstellungen.toml").write_text(ohne, encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    anschluss._merken(True)
    assert konfig.verbinden_an(konfig.lies_nachsichtig(tmp_path))
    import dirigent.__main__ as haupt
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    for wort in (["verbinden", "aus"], ["connect", "off"]):
        assert haupt.haupt(wort) == 0 and not konfig.verbinden_an(konfig.lies_nachsichtig(tmp_path))
    assert "claude mcp remove" in gesagt[0]
    monkeypatch.setattr(haupt.einrichten, "interaktiv", lambda: False)
    assert haupt.haupt(["connect"]) == 1
    assert haupt.BEFEHLE["verbinden"] == ("verbinden", "connect") and os.name
