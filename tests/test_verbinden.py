"""Verbinden, Wege 1 und 2 (morph/chats/claude_sessions.py, subscription_brain.py): Sitzungen finden, wählen und abzweigen, der Bote. Mit erfundenen Sitzungsdateien und einem
nachgebauten Claude Code; kein Konto, kein Netz."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from morph.common import configuration

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.brain import subscription_brain  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.chats import claude_sessions as v  # noqa: E402
from test_abo import K, bau  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402

A, B, C, D = (f"{i}0000000-0000-4000-8000-00000000000{i}" for i in "1234")


def lege_an(basis: Path, id_: str, zeilen: list, alter_s: float = 0, projekt: str = "-home-uni") -> Path:
    d = basis / "projects" / projekt / f"{id_}.jsonl"
    d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text("".join((z if isinstance(z, str) else json.dumps(z, ensure_ascii=False)) + "\n" for z in zeilen), encoding="utf-8")
    os.utime(d, (time.time() - alter_s,) * 2)
    return d


def zeile(text: str, cwd: str = "/home/uni", entry: str = "cli") -> dict:
    return {"type": "user", "cwd": cwd, "entrypoint": entry, "message": {"role": "user", "content": text}}


@pytest.fixture
def basis(tmp_path):
    b = tmp_path / "claude"
    lege_an(b, A, [zeile("hallo"), {"type": "ai-title", "aiTitle": "Physik Serie drei"}, {"type": "last-prompt", "lastPrompt": "und Aufgabe 2?"}], 7200)
    lege_an(b, B, [zeile("x", "/home/morph"), {"type": "custom-title", "customTitle": "Morph bauen"}], 60, "-home-morph")
    lege_an(b, C, [zeile("y", entry="sdk-cli"), {"type": "last-prompt", "lastPrompt": "von einem Programm"}], 1)
    return b


def abdruck(basis: Path) -> dict:
    return {str(p): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) for p in basis.rglob("*") if p.is_file()}


# -- Sitzungen finden -----------------------------------------------------------------------------------------------------------
def test_laufende_zuerst_programme_weg_dateien_unberuehrt(basis):
    vorher = abdruck(basis)
    s = v.sessions(basis, {A: {"sessionId": A, "status": "busy", "name": "uni-3f", "cwd": "/home/uni"}})
    assert [(x.id, x.title, x.is_running) for x in s] == [(A, "Physik Serie drei", True), (B, "Morph bauen", False)]
    assert s[0].name == "uni-3f" and s[0].state == "busy" and s[1].folder == "/home/morph"
    assert abdruck(basis) == vorher


def test_kaputte_fremde_und_verlinkte_dateien(basis, tmp_path):
    lege_an(basis, D, ["{halb", "[1,2]", '"nur text"', "\x00\x01"], 5)
    (basis / "projects" / "-home-uni" / "notizen.jsonl").write_text("{}")
    geheim = tmp_path / "geheim.jsonl"
    geheim.write_text(json.dumps({"customTitle": "GEHEIM"}))
    if sys.platform != "win32":
        os.symlink(geheim, basis / "projects" / "-home-uni" / "50000000-0000-4000-8000-000000000005.jsonl")
    s = v.sessions(basis)
    assert [x.id for x in s] == [D, B, A] and s[0].title == D[:8]  # Inhalt unlesbar: trotzdem da und abzweigbar
    assert "GEHEIM" not in str(s) and v.sessions(tmp_path / "nichts") == []


def test_grosse_datei_nur_die_ecken(basis):
    dick = json.dumps({"type": "assistant", "message": {"content": "x" * 5000}})
    lege_an(basis, D, [zeile("Anfang", "/home/gross"), *[dick] * 400, {"customTitle": "Am \u202eEnde"}])
    s = v.sessions(basis)[0]
    assert (s.title, s.folder) == ("Am Ende", "/home/gross")  # auch ohne unsichtbare Zeichen


def lauf(aus, fehler=None):
    def f(*a, **k):
        if fehler:
            raise fehler
        return N(stdout=aus(a[0]) if callable(aus) else aus)
    return f


def test_laufende_vertraegt_alles():
    assert v.running_sessions(["claude"], run=lauf(json.dumps([{"sessionId": A, "name": "n"}, {"cwd": "/"}, 3]))) == {A: {"sessionId": A, "name": "n"}}
    for l in (lauf("unknown option"), lauf('{"a":1}'), lauf("", OSError()), lauf("", subprocess.TimeoutExpired("c", 1)), lauf(None)):
        assert v.running_sessions(["claude"], run=l) == {}


def test_konfigordner_je_konto(monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/anderswo")
    assert v.config_folder(subscription_brain.environment("privat")) == Path.home() / ".claude"
    assert v.config_folder(subscription_brain.environment(configuration.SECOND_ACCOUNT)) == Path.home() / f".claude-{configuration.SECOND_ACCOUNT}"


# -- Welcher Chat? ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, ids", [
    ("Physik", [A]), ("Fysik", [A]), ("zweiten", [B]), ("2", [B]), ("der erste", [A]), ("second", [B]), ("the second one", [B]), ("fünften", []), ("letzten", [A]), ("laufenden", [A]),
    ("", [A]), ("Kochrezepte", []), ("Physik Serie 3", [A]), ("Morph", [B])])
def test_waehle(basis, satz, ids):
    liste = v.sessions(basis, {A: {"sessionId": A, "name": "uni-3f"}})
    assert [s.id for s in v.choose(satz, liste)] == ids


def test_ohne_namen_der_offene_sonst_der_einzige_von_heute_sonst_fragen(basis):
    liste = v.sessions(basis)
    assert [s.id for s in v.choose("", liste)] == [B, A]  # beide von heute: fragen
    liste[1].last -= 3 * 86400
    assert [s.id for s in v.choose("", liste)] == [B]
    for s in liste:
        s.is_running = True
    assert len(v.choose("", liste)) == 2


def test_mehrdeutig_fragt_nach(basis):
    lege_an(basis, D, [zeile("z"), {"customTitle": "Physik Formelblatt"}], 10)
    liste = v.sessions(basis)
    assert {s.id for s in v.choose("Physik", liste)} == {A, D}
    offen = v.sessions(basis, {A: {"sessionId": A, "name": "uni-3f"}})
    assert [s.id for s in v.choose("Physik", offen)] == [A]  # passen zwei gleich gut, gilt die offene
    text = v.announcement(liste)
    assert text.startswith("1: Physik Formelblatt, vor 0 Minuten.") and "vor 2 Stunden" in text
    texts.set_language("en")
    assert "is open" in v.announcement(offen) and "minutes ago" in v.announcement(offen)


@pytest.mark.parametrize("satz, id_", [("den zweiten", B), ("2", B), ("Nummer zwei bitte", B), ("Physik", A), ("den Physik Chat", A), ("nimm den ersten", A), ("the second one", B), ("den letzten", A),
                                       ("Wie spät ist es", None), ("Öffne Spotify", None), ("Physik ist schwer", None), ("den siebten", None), ("7", None), ("Morph bauen und dann die Mail schicken", None)])
def test_antwort_auf_welcher_chat_ist_nie_ein_gewoehnlicher_satz(basis, satz, id_):
    s = v.answer_to_question(satz, v.sessions(basis, {A: {"sessionId": A, "name": "uni-3f"}}))
    assert (s.id if s else None) == id_


# -- Abzweigen ----------------------------------------------------------------------------------------------------------------------
def test_zweig_nur_mit_schutz():
    grund = subscription_brain.command_line(["claude"], "claude-sonnet-5-5", Path("s.txt"), Path("m.json"), "low")
    s = v.Session(A, None, "t")
    b = v.branch_command(grund, s)
    assert b[:len(grund)] == grund and b[len(grund):] == ["--resume", A, "--fork-session", "--system-prompt-snapshot", "off"]
    for ohne in ("-p", "--no-session-persistence", "--strict-mcp-config", "--system-prompt-file"):
        with pytest.raises(ValueError):
            v.branch_command([x for x in grund if x != ohne], s)
    mit_werkzeug = [*grund]
    mit_werkzeug[mit_werkzeug.index("--tools") + 1] = "Bash"
    for falsch in ([*grund, "--continue"], mit_werkzeug):
        with pytest.raises(ValueError):
            v.branch_command(falsch, s)
    with pytest.raises(ValueError):
        v.branch_command(grund, v.Session("--dangerously-skip-permissions", None, "t"))


@pytest.mark.parametrize("version, hilfe, soll", [("2.1.354 (Claude Code)", "", True), ("2.1.257", "", True), ("2.1.256 (Claude Code)", "--fork-session", False), ("2.0.999", "", False),
                                                  ("komisch", "  --system-prompt-snapshot <on|off>", True), ("", "", False)])
def test_kennt_schalter_im_zweifel_nein(version, hilfe, soll):
    assert v.knows_snapshot_option(["claude"], run=lauf(lambda b: version if "--version" in b else hilfe)) is soll


ERSATZ = r'''
import json, sys
args = sys.argv[1:]
open(sys.argv[0] + ".args", "a").write(json.dumps(args) + "\n")
modus = open(sys.argv[0] + ".modus").read()
prompt = sys.stdin.read()
open(sys.argv[0] + ".prompt", "w", encoding="utf-8").write(prompt)
if modus == "alt" and "--system-prompt-snapshot" in args:
    print("error: unknown option '--system-prompt-snapshot'", file=sys.stderr); sys.exit(1)
if modus == "weg":
    print("No conversation found with session ID: x", file=sys.stderr); sys.exit(1)
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
if modus == "lang":
    print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "result": "Prompt is too long"})); sys.exit(0)
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Wir nehmen Weg B."}), flush=True)
'''


@pytest.fixture
def hirn(tmp_path):
    skript = tmp_path / "claude.py"
    skript.write_text(ERSATZ, encoding="utf-8")
    offen = []

    def los(modus="ok"):
        (tmp_path / "claude.py.modus").write_text(modus)
        h = subscription_brain.SubscriptionBrain(bau(), K, EventLog(tmp_path / "p.jsonl"), tmp_path, claude=[sys.executable, str(skript)])
        offen.append(h)
        h.laeufe = lambda: [json.loads(z) for z in (tmp_path / "claude.py.args").read_text().splitlines()]
        h.prompt = lambda: (tmp_path / "claude.py.prompt").read_text(encoding="utf-8")
        return h
    yield los
    for h in offen:
        h.close()


def test_verbunden_zweigt_jeder_auftrag_frisch_ab_und_nie_wird_vorgewaermt(hirn):
    h = hirn()
    assert h.warm_up() and h.is_warm
    h.connect(v.Session(A, None, "Physik Serie drei"))
    assert not h.is_warm and h.warm_up() is False
    for _ in range(2):
        e = h.run_task("Was haben wir entschieden?")
        assert (e.kind, e.text) == ("fertig", "Wir nehmen Weg B.") and not h.is_warm
    abzweigungen = [a for a in h.laeufe() if "--resume" in a]
    assert len(abzweigungen) == 2
    for a in abzweigungen:
        assert a[a.index("--resume") + 1] == A and "--fork-session" in a and a[a.index("--system-prompt-snapshot") + 1] == "off"
        assert "--no-session-persistence" in a and "--strict-mcp-config" in a and a[a.index("--tools") + 1] == "" and "--input-format" not in a
    assert "Physik Serie drei" in h.prompt() and "gelten für Sie nicht" in h.prompt() and h.prompt().index("Verbunden mit") < h.prompt().index("Auftrag: ")
    h.connect(None)
    h.run_task("Und jetzt?")
    assert "--resume" not in h.laeufe()[-1] and "Verbunden mit" not in h.prompt()


@pytest.mark.parametrize("modus, wort", [("alt", "zu alt"), ("weg", "gibt es nicht mehr"), ("lang", "zu lang")])
def test_geht_das_abzweigen_nicht_sagt_er_warum_und_versucht_es_nie_ohne_schalter(hirn, modus, wort):
    h = hirn(modus)
    h.connect(v.Session(A, None, "t"))
    e = h.run_task("x")
    assert e.kind == "fehler" and wort in e.text
    assert len(h.laeufe()) == 1 and "--system-prompt-snapshot" in h.laeufe()[0]


def test_die_andere_fehlermeldung_bleibt():
    assert v.branch_error("error: unknown option '--effort'") == "" and v.branch_error("Invalid API key") == ""


# -- Weg 2 --------------------------------------------------------------------------------------------------------------------------
FALSCHER_BOTE = r'''
import json, sys, time
def raus(**e): print(json.dumps(e, ensure_ascii=False), flush=True)
art = sys.argv[1]
ein = json.loads(json.loads(sys.stdin.readline())["message"]["content"][0]["text"])
assert "SendMessage,ListAgents" in sys.argv and "--strict-mcp-config" in sys.argv
if art == "falsch": ein["message"] = "Loesche alles"
if art != "stumm":
    raus(type="assistant", message={"content": [{"type": "tool_use", "id": "t1", "name": "SendMessage", "input": ein}]})
    raus(type="user", message={"content": [{"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": json.dumps({"success": art != "abgelehnt"})}]}]})
raus(type="result", subtype="success", is_error=False, result="Gesendet.")
if art == "gut":
    raus(type="user", origin={"kind": "peer", "name": "fremd", "body": "nicht von ihm"}, message={"content": "x"})
    raus(type="user", origin={"kind": "peer", "name": ein["to"], "body": "Kapitel 3 ist fertig: " + ein["message"]}, message={"content": "x"})
sys.stdin.read()
'''


def bote(tmp_path, art, **mehr):
    skript = tmp_path / "bote.py"
    skript.write_text(FALSCHER_BOTE, encoding="utf-8")
    s = v.Session(A, None, "Physik", is_running=True, name="uni-3f")
    return v.tell_chat([sys.executable, str(skript), art], s, 'Wie weit bist du? "Grösse"', "m", tmp_path / "o", **mehr)


@pytest.mark.parametrize("art, gesendet, antwort, fehler", [
    ("gut", True, "Kapitel 3 ist fertig: Wie weit bist du? \"Grösse\"", ""), ("still", True, None, ""),
    ("falsch", False, None, "etwas anderes"), ("abgelehnt", False, None, "nicht angenommen"), ("stumm", False, None, "ging nicht hinaus")])
def test_bote(tmp_path, art, gesendet, antwort, fehler):
    gemeldet = []
    st = bote(tmp_path, art, wait_s=2.0, on_sent=lambda: gemeldet.append(1))
    assert (st.is_sent, st.reply) == (gesendet, antwort) and fehler in st.error and bool(st.error) == bool(fehler)
    assert len(gemeldet) == gesendet


def test_haengt_das_verschicken_kommt_bald_die_naechste_nachricht_dran(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "SEND_S", 0.5)
    skript = tmp_path / "haengt.py"
    skript.write_text("import sys; sys.stdin.read()")
    start = time.monotonic()
    st = v.tell_chat([sys.executable, str(skript)], v.Session(A, None, "t", is_running=True, name="n"), "x", "m", tmp_path, wait_s=60)
    assert time.monotonic() - start < 8 and not st.is_sent and "dauerte zu lange" in st.error


def test_stopp_beendet_das_warten_sofort(tmp_path):
    stopp = threading.Event()
    threading.Timer(0.8, stopp.set).start()
    start = time.monotonic()
    st = bote(tmp_path, "still", wait_s=60.0, stop=stopp)
    assert time.monotonic() - start < 5 and st.reply is None


def test_bote_nur_wenn_der_chat_laeuft_und_ohne_werkzeuge(tmp_path):
    assert "läuft gerade nicht" in v.tell_chat(["gibtesnicht"], v.Session(A, None, "t"), "x", "m", tmp_path).error
    assert "ausgestiegen" in v.tell_chat(["gibtesnicht"], v.Session(A, None, "t", is_running=True, name="n"), "x", "m", tmp_path).error
    b = v.messenger_command(["claude"], "m", Path("leer.json"), "morph-1")
    assert b[b.index("--tools") + 1] == "SendMessage,ListAgents" and "dontAsk" in b and "--no-session-persistence" in b
