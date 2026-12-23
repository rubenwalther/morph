"""Schwarm über Abo (je Helfer ein claude -p mit eigenem MCP-Endpunkt), mit Gemini (Function Calling) und warum nicht mit
Antigravity. Alles mit Attrappen: ein nachgebautes Claude Code wie in test_abo.py, ein nachgebauter Gemini-Adapter."""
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
import test_schwarm as ts  # noqa: E402
from dirigent import konfig, kosten, weiche  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402
from dirigent import schwarm_cli as cli  # noqa: E402
from dirigent import schwarm_gemini as gm  # noqa: E402
from dirigent.mcp_dienst import McpDienst  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

K = konfig.lies()
R = K.regeln

# -- nachgebautes Claude Code: Helfer (stream-json mit MCP) und einfache Fragen (json) -------------------------------------
ERSATZ = r'''
import json, os, sys, time, urllib.request
args = sys.argv[1:]
open(sys.argv[0] + ".args", "a").write(json.dumps({"args": args, "schluessel": "ANTHROPIC_API_KEY" in os.environ}) + "\n")
modus = open(sys.argv[0] + ".modus").read()
prompt = sys.stdin.read()
if "--output-format" in args and args[args.index("--output-format") + 1] == "json":
    system = open(args[args.index("--system-prompt-file") + 1], encoding="utf-8").read()
    if modus == "zerlegen_kaputt" and "verteilen einen Auftrag" in system:
        print("Fehler beim Zerlegen", file=sys.stderr); sys.exit(1)
    if "verteilen einen Auftrag" in system:
        text = json.dumps({"teile": [{"titel": "A", "auftrag": "Teil A", "start_url": "https://shop.example/"},
                                     {"titel": "B", "auftrag": "Teil B", "start_url": ""}], "weggelassen": ""})
    else:
        text = "Zusammengefasst: A kostet 299."
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text}))
    sys.exit(0)
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["helfer"]
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r))["result"]
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
if modus == "login":
    print("Invalid API key · Please run /login", file=sys.stderr); sys.exit(1)
if modus == "haengt":
    time.sleep(30)
ergebnisse = []
ergebnisse.append(tool("oeffne_url", url="https://shop.example/"))
if modus == "boese":
    ergebnisse.append(tool("left_click", coordinate=[5, 5]))  # ein Werkzeug des Dirigenten: gibt es hier nicht
    ergebnisse.append(tool("klick", nummer=2))  # "Jetzt kaufen": verboten
open(sys.argv[0] + ".ergebnisse", "w").write(json.dumps(ergebnisse))
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Ich lese die Seite."},
      {"type": "tool_use", "id": "t1", "name": "mcp__helfer__fertig", "input": {}}]}}), flush=True)
if modus != "ohne_fertig":
    tool("fertig", ergebnis="Monitor CHF 299 bei " + ("Teil A" if "Teil A" in prompt else "Shop"))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Letzter Satz.", "num_turns": 3}), flush=True)
'''


@pytest.fixture
def ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-darf-nicht-durch")
    skript = tmp_path / "claude_ersatz.py"
    skript.write_text(ERSATZ)
    (tmp_path / "claude_ersatz.py.modus").write_text("ok")

    def modus(m):
        (tmp_path / "claude_ersatz.py.modus").write_text(m)
    return N(skript=skript, claude=[sys.executable, str(skript)], modus=modus, daten=tmp_path / "daten",
             aufrufe=lambda: [json.loads(z) for z in (tmp_path / "claude_ersatz.py.args").read_text().splitlines()],
             ergebnisse=lambda: json.loads((tmp_path / "claude_ersatz.py.ergebnisse").read_text()))


def helfer(tmp_path, seite=None, stopp=None, fragen=None, start_url=""):
    h = ts.helfer(tmp_path, ts.Klient(lambda kw: None), seite=seite, fragen=fragen, start_url=start_url, stopp=stopp)
    return h


# -- Werkzeugliste und Aufruf --------------------------------------------------------------------------------------------
def test_befehl_ohne_eingebaute_werkzeuge_nur_eigene():
    argv = cli.befehl(["claude"], "claude-sonnet-5-5", Path("s.txt"), Path("m.json"), ["oeffne_url", "fertig"], "high")
    assert argv[argv.index("--tools") + 1] == "" and "--strict-mcp-config" in argv
    assert argv[argv.index("--allowedTools") + 1] == "mcp__helfer__oeffne_url,mcp__helfer__fertig"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk" and argv[argv.index("--effort") + 1] == "high"
    niedrig = cli.befehl(["claude"], "m", Path("s"), Path("m"), ["fertig"], "low")  # bis v8 fehlte es: Dann galt die höhere Vorgabe von Claude Code
    assert niedrig[niedrig.index("--effort") + 1] == "low" and "--effort" not in cli.befehl(["claude"], "m", Path("s"), Path("m"), ["fertig"], None)


def post(d, daten, token=True, kopf=None):
    anfrage = urllib.request.Request(d.url, data=json.dumps(daten).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {d.token}"} if token else {}),
                                              **(kopf or {})})
    try:
        with urllib.request.urlopen(anfrage, timeout=5) as r:
            roh = r.read()
            return r.status, (json.loads(roh) if roh else None)
    except urllib.error.HTTPError as e:
        return e.code, None


def test_helfer_endpunkt_nur_mit_token_nie_aus_dem_browser_nur_eigene_werkzeuge(tmp_path):
    ch = cli.CliHelfer(helfer(tmp_path), ["claude"], "m", tmp_path)
    d = McpDienst(None, Protokoll(None), max_aufrufe=5, liste=cli.werkzeugliste(sw.HELFER_WERKZEUGE), ausfuehren=ch._ausfuehren,
                  name="helfer").start()
    try:
        ruf = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "oeffne_url", "arguments": {"url": "https://shop.example/"}}}
        assert post(d, ruf, token=False)[0] == 401
        assert post(d, ruf, kopf={"Origin": "https://boese.example"})[0] == 403
        assert d.url.startswith("http://127.0.0.1:")
        code, a = post(d, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert code == 200 and [w["name"] for w in a["result"]["tools"]] == [w["name"] for w in sw.HELFER_WERKZEUGE]
        _, a = post(d, {**ruf, "params": {"name": "left_click", "arguments": {"coordinate": [1, 1]}}})
        assert a["result"]["isError"] and "gibt es hier nicht" in a["result"]["content"][0]["text"]
        _, a = post(d, ruf)
        assert not a["result"]["isError"] and "Monitor 27 Zoll" in a["result"]["content"][0]["text"]
        _, a = post(d, {**ruf, "params": {"name": "fertig", "arguments": {"ergebnis": "CHF 299"}}})
        assert not a["result"]["isError"] and ch.fertig == "CHF 299"
        assert d.konfig()["mcpServers"]["helfer"]["headers"]["Authorization"] == f"Bearer {d.token}"
    finally:
        d.ende()


def test_zwei_dienste_zwei_tokens(tmp_path):
    a = McpDienst(None, liste=[], ausfuehren=lambda n, x: ("", False), name="helfer")
    b = McpDienst(None, liste=[], ausfuehren=lambda n, x: ("", False), name="helfer")
    assert a.token != b.token and a.port != b.port


# -- ein Helfer über das Abo -----------------------------------------------------------------------------------------------
def test_cli_helfer_arbeitet_ueber_seine_werkzeuge(tmp_path, ersatz):
    seite = ts.Seite()
    ch = cli.CliHelfer(helfer(tmp_path, seite=seite), ersatz.claude, "claude-sonnet-5-5", ersatz.daten)
    e = ch.lauf()
    assert (e.art, e.text, e.usd) == ("fertig", "Monitor CHF 299 bei Shop", 0.0)
    assert ("oeffne", "https://shop.example/") in seite.taten
    aufruf = ersatz.aufrufe()[-1]
    args = aufruf["args"]
    assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args and not aufruf["schluessel"]
    assert all(t.startswith("mcp__helfer__") for t in args[args.index("--allowedTools") + 1].split(","))
    assert not list((ersatz.daten / "schwarm").glob("mcp-*.json"))  # Token-Datei wieder weg


def test_cli_helfer_pfoertner_gilt(tmp_path, ersatz):
    ersatz.modus("boese")
    seite = ts.Seite()
    e = cli.CliHelfer(helfer(tmp_path, seite=seite, fragen=lambda *a: True), ersatz.claude, "m", ersatz.daten).lauf()
    ergebnisse = ersatz.ergebnisse()
    assert ergebnisse[1]["isError"] and "gibt es hier nicht" in ergebnisse[1]["content"][0]["text"]
    assert ergebnisse[2]["isError"] and "gesperrt" in ergebnisse[2]["content"][0]["text"]  # Jetzt kaufen: nie, auch mit Ja
    assert not any(t[0] == "klick" for t in seite.taten) and e.art == "fertig"


def test_cli_helfer_ohne_fertig_nimmt_den_schlusssatz(tmp_path, ersatz):
    ersatz.modus("ohne_fertig")
    e = cli.CliHelfer(helfer(tmp_path), ersatz.claude, "m", ersatz.daten).lauf()
    assert (e.art, e.text) == ("fertig", "Letzter Satz.")


def test_cli_helfer_notstopp_beendet_den_prozess(tmp_path, ersatz):
    ersatz.modus("haengt")
    stopp = threading.Event()
    threading.Timer(0.6, stopp.set).start()
    t = time.monotonic()
    e = cli.CliHelfer(helfer(tmp_path, stopp=stopp), ersatz.claude, "m", ersatz.daten).lauf()
    assert e.art == "gestoppt" and time.monotonic() - t < 6


def test_cli_helfer_nicht_angemeldet(tmp_path, ersatz):
    ersatz.modus("login")
    e = cli.CliHelfer(helfer(tmp_path), ersatz.claude, "m", ersatz.daten).lauf()
    assert e.art == "fehler" and "angemeldet" in e.text


def test_cli_frage(tmp_path, ersatz):
    assert cli.cli_frage(ersatz.claude, "m", "Sie fassen zusammen", "x", ersatz.daten, "privat", threading.Event()) == "Zusammengefasst: A kostet 299."
    args = ersatz.aufrufe()[-1]["args"]
    assert args[args.index("--tools") + 1] == "" and "--strict-mcp-config" in args and "--mcp-config" not in args
    assert not list(ersatz.daten.glob("frage-*.txt"))  # die Datei mit der Anweisung ist wieder weg


@pytest.mark.parametrize("aus,soll", [
    ('{"type": "result", "subtype": "success", "result": "A"}', "A"),
    ('[{"type": "system"}, {"type": "result", "subtype": "success", "result": "B"}]', "B"),
    ('{"type": "system"}\n{"type": "result", "subtype": "success", "result": "C"}\n', "C")])
def test_cli_ergebnis_in_jeder_form(aus, soll):
    assert cli._ergebnisse(aus)[0]["result"] == soll


def test_abo_zerlegen_kaputt_dann_ein_helfer(tmp_path, ersatz):
    ersatz.modus("zerlegen_kaputt")
    l = leiter(tmp_path, "abo", cli=lambda: (ersatz.claude, ersatz.daten, "privat"))
    e = l.los("Vergleiche den Monitor", 3)
    assert e.art == "fertig" and len(e.teile) == 1


def test_abo_laeuft_auch_wenn_die_api_grenze_erreicht_ist(tmp_path, ersatz):
    l = leiter(tmp_path, "abo", cli=lambda: (ersatz.claude, ersatz.daten, "privat"))
    l.kosten.buchen(100.0)  # API-Grenze des Tages längst überschritten
    assert l.los("Vergleiche", 1).art == "fertig"


def test_gemini_zusammenfassen_kaputt_dann_die_funde(tmp_path):
    def regie(system, inhalte):
        if "fassen für den Nutzer zusammen" in system:
            raise RuntimeError("Dienst weg")
        return gemini_regie(system, inhalte)
    l = leiter(tmp_path, "gemini", einstellung={"gemini_modell": "gemini-test"}, gemini=lambda m: Adapter(regie))
    e = l.los("Vergleiche", 2)
    assert e.art == "fertig" and "CHF 299" in e.text


# -- der ganze Schwarm über das Abo ---------------------------------------------------------------------------------------
def leiter(tmp_path, weg, **mehr):
    k = konfig.Konfig({**K.werte, "schwarm": {**sw.VORGABEN, "weg": weg, **mehr.pop("einstellung", {})}}, R)
    klient = mehr.pop("klient", ts.Klient(lambda kw: (_ for _ in ()).throw(AssertionError("die API darf hier nicht gefragt werden"))))
    gesagt = []
    l = sw.Leiter(lambda: klient, k, ts.buch(tmp_path), R, mehr.pop("stopp", threading.Event()), Protokoll(None),
                  fragen=lambda *a: True, buehne=at.Buehne(), haus=mehr.pop("haus", ts.Haus()), ansage=gesagt.append, **mehr)
    l.gesagt = gesagt
    return l


def test_schwarm_ueber_das_abo(tmp_path, ersatz):
    l = leiter(tmp_path, "abo", cli=lambda: (ersatz.claude, ersatz.daten, "privat"))
    e = l.los("Vergleiche den Monitor", 2)
    assert e.art == "fertig" and e.text == "Zusammengefasst: A kostet 299." and e.usd == 0.0
    assert sorted(x.text for x in e.teile) == ["Monitor CHF 299 bei Shop", "Monitor CHF 299 bei Teil A"]
    assert "Abo" in l.gesagt[0] and "Kontingent" in l.gesagt[0]
    helfer_aufrufe = [a for a in ersatz.aufrufe() if "stream-json" in a["args"]]
    assert len(helfer_aufrufe) == 2 and all(not a["schluessel"] for a in ersatz.aufrufe())


def test_schwarm_ueber_das_abo_ohne_claude(tmp_path):
    l = leiter(tmp_path, "abo", cli=lambda: (None, tmp_path, "privat"))
    e = l.los("x", 2)
    assert e.art == "fehler" and "Claude Code" in e.text and l.gesagt == []


# -- Antigravity: nicht gebaut ---------------------------------------------------------------------------------------------
def test_antigravity_sagt_warum_nicht_und_startet_nichts(tmp_path):
    haus = ts.Haus()
    l = leiter(tmp_path, "agy", haus=haus)
    e = l.los("Vergleiche", 2)
    assert e.art == "fehler" and e.text == sw.AGY_SATZ and haus.seiten == {} and l.gesagt == []


# -- Gemini ----------------------------------------------------------------------------------------------------------------
def test_gemini_schema():
    s = gm.gemini_schema(sw.SCHEMAS["tippe"])
    assert s == {"type": "OBJECT", "properties": {"nummer": {"type": "INTEGER"}, "text": {"type": "STRING"}, "enter": {"type": "BOOLEAN"}},
                 "required": ["nummer", "text"]}
    assert gm.gemini_schema(sw.SCHEMAS["lies_seite"]) is None  # ohne Felder: keine Parameter
    assert "additionalProperties" not in json.dumps(gm.gemini_schema(sw.SCHEMAS["klick"]))


def test_gemini_inhalte_und_rueckweg():
    roh = N(role="model", parts=["signiert"])
    nachrichten = [{"role": "user", "content": "Teilauftrag: X"},
                   {"role": "assistant", "content": [N(type="tool_use", id="g1", name="oeffne_url", input={"url": "https://a.example/"}, roh=roh)]},
                   {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "g1", "content": "Seite A"}]},
                   {"role": "assistant", "content": [N(type="text", text="Und jetzt"), N(type="tool_use", id="x2", name="klick", input={"nummer": 3})]},
                   {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x2", "is_error": True, "content": "gesperrt"}]}]
    i = gm.gemini_inhalte(nachrichten)
    assert i[0] == {"role": "user", "parts": [{"text": "Teilauftrag: X"}]} and i[1] is roh
    assert i[2] == {"role": "user", "parts": [{"function_response": {"name": "oeffne_url", "response": {"ergebnis": "Seite A"}}}]}
    assert i[3] == {"role": "model", "parts": [{"text": "Und jetzt"}, {"function_call": {"name": "klick", "args": {"nummer": 3}}}]}
    assert i[4]["parts"][0]["function_response"] == {"name": "klick", "response": {"fehler": "gesperrt"}}


def g_antwort(*teile, grund="STOP", ein=1000, aus=50):
    inhalt = N(role="model", parts=list(teile))
    return N(candidates=[N(content=inhalt, finish_reason=grund)], usage_metadata=N(prompt_token_count=ein, candidates_token_count=aus,
                                                                                    thoughts_token_count=10))


def aufruf(name, **args):
    return N(function_call=N(name=name, args=args, id=None), text=None)


def text(t):
    return N(function_call=None, text=t, thought=False)


def test_antwort_aus_gemini():
    z = iter(range(1, 100))
    a = gm.antwort_aus_gemini(g_antwort(text("Ich öffne"), aufruf("oeffne_url", url="https://a.example/")), z)
    assert a.stop_reason == "tool_use" and [b.type for b in a.content] == ["text", "tool_use"] and a.content[1].id == "gemini_1"
    assert a.content[0].roh.parts and a.usage.input_tokens == 1000 and a.usage.output_tokens == 60
    assert gm.antwort_aus_gemini(g_antwort(text("x"), grund="MAX_TOKENS"), z).stop_reason == "max_tokens"
    assert gm.antwort_aus_gemini(g_antwort(grund="SAFETY"), z).stop_reason == "refusal"
    assert gm.antwort_aus_gemini(N(candidates=[], usage_metadata=None), z).stop_reason == "refusal"
    assert gm.antwort_aus_gemini(g_antwort(text("fertig")), z).stop_reason == "end_turn"


class Adapter:
    """Nachgebauter GeminiAdapter: spielt eine Regie ab und merkt sich die Aufrufe."""
    def __init__(self, regie, pause=0.0):
        self.regie, self.pause, self.aufrufe, self.sperre = regie, pause, [], threading.Lock()
    def erzeuge(self, system, inhalte, werkzeuge, max_tokens):
        with self.sperre:
            self.aufrufe.append((system, inhalte, werkzeuge))
        if self.pause:
            time.sleep(self.pause)
        return self.regie(system, inhalte)


def test_gemini_anfrager_bucht_kosten_und_stoppt(tmp_path):
    b = ts.buch(tmp_path)
    a = gm.GeminiAnfrager(Adapter(lambda s, i: g_antwort(text("ok"), ein=1_000_000, aus=0)), b, threading.Event(), Protokoll(None), 0.5, 3.0)
    antwort, usd = a.frage("S", [{"role": "user", "content": "x"}])
    assert usd == pytest.approx(0.5 + 10 * 3.0 / 1e6) and b.auftrag == pytest.approx(usd)  # Denk-Tokens zählen als Ausgabe
    stopp = threading.Event()
    a = gm.GeminiAnfrager(Adapter(lambda s, i: g_antwort(text("spät")), pause=5), b, stopp, Protokoll(None), 0.5, 3.0)
    threading.Timer(0.2, stopp.set).start()
    t = time.monotonic()
    with pytest.raises(sw.Gestoppt):
        a.frage("S", [{"role": "user", "content": "x"}])
    assert time.monotonic() - t < 1


def gemini_regie(system, inhalte):
    if "verteilen einen Auftrag" in system:
        return g_antwort(text(json.dumps({"teile": [{"titel": "A", "auftrag": "Teil A", "start_url": ""},
                                                    {"titel": "B", "auftrag": "Teil B", "start_url": ""}], "weggelassen": ""})))
    if "fassen für den Nutzer zusammen" in system:
        return g_antwort(text("Gemini fasst zusammen."))
    if len(inhalte) == 1:
        return g_antwort(aufruf("oeffne_url", url="https://shop.example/"))
    return g_antwort(aufruf("fertig", ergebnis="CHF 299"))


def test_schwarm_mit_gemini(tmp_path):
    adapter = Adapter(gemini_regie)
    l = leiter(tmp_path, "gemini", einstellung={"gemini_modell": "gemini-test"}, gemini=lambda modell: adapter)
    e = l.los("Vergleiche", 2)
    assert e.art == "fertig" and e.text == "Gemini fasst zusammen." and [x.text for x in e.teile] == ["CHF 299", "CHF 299"]
    assert e.usd > 0 and "Gemini" in l.gesagt[0]
    helfer_aufrufe = [a for a in adapter.aufrufe if a[2]]
    assert helfer_aufrufe and {w["name"] for w in helfer_aufrufe[0][2]} == set(sw.SCHEMAS)


def test_gemini_helfer_pfoertner_gilt(tmp_path):
    def regie(system, inhalte):
        if len(inhalte) == 1:
            return g_antwort(aufruf("oeffne_url", url="https://shop.example/"))
        if len(inhalte) == 3:
            return g_antwort(aufruf("klick", nummer=2))  # Jetzt kaufen
        return g_antwort(aufruf("fertig", ergebnis="nicht gekauft"))
    seite = ts.Seite()
    anfrager = gm.GeminiAnfrager(Adapter(regie), ts.buch(tmp_path), threading.Event(), Protokoll(None), 0.5, 3.0)
    h = sw.Helfer(1, sw.Teil("T", "Kauf den Monitor"), anfrager, R, threading.Event(), seite, fragen=lambda *a: True,
                  protokoll=Protokoll(None), deckel_usd=1.0)
    e = h.lauf()
    assert e.art == "fertig" and not any(t[0] == "klick" for t in seite.taten)


@pytest.mark.parametrize("einstellung,fabrik,wort", [({}, lambda m: None, "gemini_modell"),
                                                      ({"gemini_modell": "x"}, None, "eingerichtet"),
                                                      ({"gemini_modell": "x"}, "import", "uv sync --extra gemini"),
                                                      ({"gemini_modell": "x"}, "schluessel", "schluessel gemini")])
def test_gemini_fehlt_etwas(tmp_path, einstellung, fabrik, wort):
    def fehlt_paket(m):
        raise ImportError("google")

    def fehlt_schluessel(m):
        raise OSError("Kein Gemini-Schlüssel")
    fabrik = {"import": fehlt_paket, "schluessel": fehlt_schluessel}.get(fabrik, fabrik)
    l = leiter(tmp_path, "gemini", einstellung=einstellung, gemini=fabrik)
    e = l.los("x", 2)
    assert e.art == "fehler" and wort in e.text and l.gesagt == []


# -- Sprachbefehle und Umschalten --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz,weg", [("Schwarm übers Abo", "abo"), ("Schwarm über die API", "api"), ("Schwarm mit Gemini", "gemini"),
                                      ("Schwarm mit Antigravity", "agy"), ("Helfer übers Abo", "abo"), ("Schwarm über das Abonnement", "abo")])
def test_sprachbefehl_schwarm_weg(satz, weg):
    b = weiche.verstehe(satz, lambda n: False)
    assert (b.art, b.teile) == ("schwarm_weg", (weg,))


@pytest.mark.parametrize("satz", ["Schwarm: vergleiche Preise mit Gemini", "Schwarm übers Abo bitte, und dann"])
def test_sprachbefehl_kein_schwarm_weg(satz):
    assert weiche.verstehe(satz, lambda n: False).art != "schwarm_weg"  # nur der ganze Satz schaltet um


def test_merke_mit_kommentar_hinter_der_tabelle(tmp_path):
    d = tmp_path / "e.toml"
    d.write_text('[schwarm]                 # Browser-Helfer\nmax_helfer = 4\n\n[seiten]\n', encoding="utf-8")
    assert konfig.merke(d, "schwarm", "weg", "abo")
    import tomllib
    assert tomllib.loads(d.read_text(encoding="utf-8"))["schwarm"] == {"weg": "abo", "max_helfer": 4}


def dirigent(tmp_path, monkeypatch):
    from dirigent.__main__ import Dirigent
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(Dirigent)
    d.k, d.protokoll, d.buehne, d.mund = konfig.lies(tmp_path), Protokoll(None), at.Buehne(), at.Mund()
    d.figur = at.figur(d.buehne)
    d.klient = object()  # API-Schlüssel da (ohne Schlüssel: tests/test_ohne_schluessel.py)
    return d


def test_umschalten_abo_und_zurueck(tmp_path, monkeypatch):
    from dirigent import abo
    d = dirigent(tmp_path, monkeypatch)
    monkeypatch.setattr(abo, "finde_claude", lambda: ["claude"])
    assert d.fest(weiche.verstehe("Schwarm übers Abo", lambda n: False)) is True
    assert konfig.lies(tmp_path).werte["schwarm"]["weg"] == "abo" and "Abo" in d.mund.gesagt[-1]
    d.fest(weiche.verstehe("Schwarm über die API", lambda n: False))
    assert konfig.lies(tmp_path).werte["schwarm"]["weg"] == "api"


def test_umschalten_geht_nicht_ohne_claude_oder_gemini_und_nie_auf_agy(tmp_path, monkeypatch):
    from dirigent import abo
    import dirigent.__main__ as haupt
    d = dirigent(tmp_path, monkeypatch)
    monkeypatch.setattr(abo, "finde_claude", lambda: None)
    d.fest(weiche.verstehe("Schwarm übers Abo", lambda n: False))
    assert "fehlt Claude Code" in d.mund.gesagt[-1]
    d.fest(weiche.verstehe("Schwarm mit Antigravity", lambda n: False))
    assert d.mund.gesagt[-1] == sw.AGY_SATZ
    monkeypatch.setattr(haupt, "schluessel_holen", lambda n: None)
    d.fest(weiche.verstehe("Schwarm mit Gemini", lambda n: False))
    assert "fehlt" in d.mund.gesagt[-1]
    assert konfig.lies(tmp_path).werte["schwarm"]["weg"] == "api"


def test_schluessel_gemini_zugelassen():
    from dirigent.__main__ import SCHLUESSEL
    assert "gemini" in SCHLUESSEL and "google" in SCHLUESSEL


def test_einstellungen_haben_den_weg(tmp_path):
    assert K.werte["schwarm"]["weg"] == "api" and K.werte["schwarm"]["gemini_modell"] == ""
    l = leiter(tmp_path, "lila")
    assert l.einstellung["weg"] == "api"  # Unsinn heisst API


def test_mehrere_einstellungen_stellt_beides_um(tmp_path, monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **k: object()))  # unter Linux nicht installiert
    import dirigent.__main__ as haupt
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)  # Tresor (keyring) gibt es unter Linux nicht
    d = dirigent(tmp_path, monkeypatch)
    assert d.fest(weiche.verstehe("Schaltet bitte auf das Privatkonto und auf Opus.", lambda n: False)) is True
    roh = konfig.lies(tmp_path).werte["gehirn"]
    assert roh["modell"] == "claude-opus-5-5" and roh["konto"] == "privat" and len(d.mund.gesagt) >= 2
