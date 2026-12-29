"""Erster Start nach den Gegenprüfungen vom 21.12.: falscher Schlüssel lässt sich korrigieren, Claude Code und Ollama gelten erst als
eingerichtet, wenn sie antworten, Dialogfehler stehen sofort da, gesperrtes Mikrofon und Administrator sagen verständlich, was zu tun
ist, der Download des Sprachmodells kündigt sich an, die Verknüpfung zeigt nie ins Leere."""
import http.server
import io
import json
import sys
import threading
import types
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from test_einrichten import SCHLUESSEL, Fragen, Tresor, dialog, ordner, weg_in  # noqa: E402, F401
from morph.app import app, installation  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402

import morph.__main__ as haupt  # noqa: E402
from morph.core import api_keys, exit_codes, orchestrator  # noqa: E402
from program_parts import replace_in_main  # noqa: E402

NEU = "y" * 30


# -- Schlüssel ------------------------------------------------------------------------------------------------------------------
def test_falscher_schluessel_wird_nicht_gespeichert_und_nochmals_gefragt(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(installation, "check_key", lambda w: "falsch" if w == SCHLUESSEL else "")
    tresor, f = Tresor(), Fragen("1", ask_secret=[SCHLUESSEL, NEU])
    assert installation.run_setup(f, "api", store=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": NEU} and "nimmt diesen Schlüssel nicht an" in f.alles() and SCHLUESSEL not in f.alles()


def test_ohne_internet_wird_er_trotzdem_gespeichert(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(installation, "check_key", lambda w: "ungeprueft")
    tresor, f = Tresor(), Fragen("1", ask_secret=[SCHLUESSEL])
    assert installation.run_setup(f, "api", store=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and "Ausprobieren ging gerade nicht" in f.alles()


def test_zweimal_eingefuegt_faellt_auf():
    einer = "sk-ant-" + "a" * 40
    assert installation.normalize_key(einer) == einer and installation.normalize_key(einer + einer) is None


def test_setup_api_darf_ersetzen(ordner, monkeypatch):  # noqa: F811
    tresor = Tresor(anthropic=SCHLUESSEL)
    ruf = lambda f: installation.setup_command("api", f, {"gehirn": {}}, True, read=tresor.holen, store=tresor.setzen)  # noqa: E731
    f = Fragen(ask_secret=[""])  # Enter: behalten
    assert ruf(f) == 0 and tresor.werte == {"anthropic": SCHLUESSEL} and "liegt schon" in f.alles()
    assert ruf(Fragen(ask_secret=[NEU])) == 0 and tresor.werte == {"anthropic": NEU}
    monkeypatch.setattr(installation, "check_key", lambda w: "falsch" if w == NEU else "")
    f = Fragen(ask_secret=[SCHLUESSEL])  # der gespeicherte ist falsch: gleich nach einem neuen fragen
    assert ruf(f) == 0 and tresor.werte == {"anthropic": SCHLUESSEL} and "nimmt diesen Schlüssel nicht an" in f.alles()


def test_schluessel_fuer_das_zweite_konto(ordner):  # noqa: F811
    werte = {"gehirn": {"weg": "api", "konto": configuration.SECOND_ACCOUNT}}
    tresor = Tresor(anthropic=SCHLUESSEL)  # nur der private: gilt nicht für das zweite Konto
    assert installation.missing_setup(werte, tresor.holen) == "zweit"
    assert api_keys.SECOND in installation.reason_text("zweit") and "nie still" in installation.reason_text("zweit")
    f = Fragen("1", ask_secret=[NEU])
    assert installation.run_setup(f, "zweit", store=tresor.setzen, name=installation.key_name(werte)) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL, api_keys.SECOND: NEU} and installation.missing_setup(werte, tresor.holen) is None


@pytest.mark.echte_pruefung
@pytest.mark.parametrize("fehler,soll", [(None, ""), ("AuthenticationError", "falsch"), ("APIConnectionError", "ungeprueft")])
def test_pruefe_schluessel_fragt_nur_die_modelle(monkeypatch, fehler, soll):
    gerufen = []

    def liste(**kw):
        gerufen.append(kw)
        if fehler:
            raise type(fehler, (Exception,), {})("sk-geheim")
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(models=N(list=liste))))
    assert installation.check_key(SCHLUESSEL) == soll and gerufen == [{"limit": 1}]


# -- Claude Code und Ollama: erst eingerichtet, wenn sie antworten -------------------------------------------------------------------
def test_claude_code_das_nicht_startet_gilt_nicht_und_die_wahl_kommt_wieder(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(installation, "claude_starts", lambda b: False)
    tresor, f = Tresor(), Fragen("2", "1", ask_secret=[SCHLUESSEL])
    assert installation.run_setup(f, "api", store=tresor.setzen, claude=lambda: ["claude"]) == "api"
    assert "startet aber nicht" in f.alles() and f.alles().count("Womit soll Morph denken?") == 2


@pytest.mark.parametrize("stand,wort", [("aus", "Ollama antwortet nicht"), ("modell", "das Modell qwen2.5vl:3b fehlt")])
def test_ollama_das_nicht_antwortet_gilt_nicht(ordner, monkeypatch, stand, wort):  # noqa: F811
    monkeypatch.setattr(installation, "ollama_status", lambda m, url="": stand)
    f = Fragen("3", "q")
    assert installation.run_setup(f, "api") is None and weg_in(ordner) == "api" and wort in f.alles() and "ollama pull" in f.alles()
    assert installation.setup_command("local", Fragen(), {}, True) == 1 and weg_in(ordner) == "api"


@pytest.mark.echte_pruefung
def test_claude_antwortet_ruft_nur_version_auf(tmp_path):
    skript = tmp_path / "claude.py"
    skript.write_text("import sys; open(sys.argv[0] + '.args', 'w').write(' '.join(sys.argv[1:])); sys.exit(0 if sys.argv[1:] == ['--version'] else 3)")
    assert installation.claude_starts([sys.executable, str(skript)]) is True
    assert (tmp_path / "claude.py.args").read_text() == "--version"
    assert installation.claude_starts([str(tmp_path / "gibtsnicht")]) is False
    assert installation.claude_starts([sys.executable, "-c", "import sys; sys.exit(1)"]) is False


@pytest.mark.echte_pruefung
def test_ollama_stand_am_eigenen_pc():
    class Antwort(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"models": [{"name": "qwen2.5vl:3b"}, {"name": "llava:latest"}]}).encode())

        def log_message(self, *a): pass
    dienst = http.server.HTTPServer(("127.0.0.1", 0), Antwort)
    threading.Thread(target=dienst.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{dienst.server_port}"
    try:
        assert [installation.ollama_status(m, url) for m in ("qwen2.5vl:3b", "llava", "anderes")] == ["", "", "modell"]
    finally:
        dienst.shutdown()
        dienst.server_close()
    assert installation.ollama_status("llava", url) == "aus"


def test_start_mit_lokal_ohne_ollama_sagt_es_und_startet_trotzdem(ordner, monkeypatch):  # noqa: F811
    configuration.save_value(ordner / "einstellungen.toml", "gehirn", "weg", "lokal")
    monkeypatch.setattr(installation, "ollama_status", lambda m, url="": "aus")
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    texts.set_language("en")
    assert haupt.setup_before_start(configuration.read(ordner), may_ask=False) == 0
    assert len(gesagt) == 1 and "Ollama does not answer" in gesagt[0]


@pytest.mark.parametrize("satz,wort", [
    ("Ollama läuft nicht. Installieren: winget install Ollama.Ollama, dann: ollama pull llava", "Ollama is not running"),
    ("Das Modell fehlt. In PowerShell: ollama pull llava", "The model is missing"),
    ("Das lokale Modell hat zweimal kein gültiges JSON geliefert.", "invalid JSON")])
def test_fehler_des_lokalen_wegs_auf_englisch(satz, wort):
    import inspect
    from morph.brain import local_brain
    texts.set_language("en")
    assert wort in texts.translate(satz) and satz.split("llava")[0][:40] in inspect.getsource(local_brain)


# -- Dialog der App --------------------------------------------------------------------------------------------------------------------
def test_dialog_zeigt_den_fehler_gleich_im_naechsten_fenster(ordner):  # noqa: F811
    f, g = dialog(lambda o: (o[0], True), ("kurz", True))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "api"}}, read=lambda n: None, store=lambda n, w: None) is None
    assert "nicht nach einem Schlüssel" not in g["geheim"][0] and "nicht nach einem Schlüssel" in g["geheim"][1]


def test_starten_im_menue_zaehlt_die_dialoge_neu():
    import inspect
    quelle = inspect.getsource(app.main)
    assert 'add_entry(menu, "Starten", self.start_by_user)' in quelle
    assert "self.restarts = self.setups = 0\n            self.start()" in quelle


def test_code_13_ist_kein_absturz():
    assert app.EXIT_REASON == exit_codes.EXIT_REASON == 13 and app.ending_for(13) == "grund"
    assert app.next_step(13, False, 0) == "aus"  # kein Neustart, kein "abgestürzt"


# -- Verknüpfung ----------------------------------------------------------------------------------------------------------------------
def test_verknuepfung_zeigt_nie_ins_leere(tmp_path, monkeypatch):
    monkeypatch.setattr(app.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(app.shutil, "which", lambda name: None)
    with pytest.raises(OSError, match="uv nicht gefunden"):
        app.launcher()
    bin_ = tmp_path / ".local" / "bin"
    bin_.mkdir(parents=True)
    endung = ".exe" if sys.platform == "win32" else ""
    (bin_ / f"uv{endung}").write_text("")
    assert app.launcher() == str(bin_ / f"uv{endung}")  # ohne uvw: uv mit Konsolenfenster
    (bin_ / f"uvw{endung}").write_text("")
    assert app.launcher() == str(bin_ / f"uvw{endung}")


# -- Administrator, Mikrofon, Sprachmodell ----------------------------------------------------------------------------------------------
def test_administrator_vor_der_einrichtungsfrage(ordner, monkeypatch):  # noqa: F811
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: True)
    monkeypatch.setattr(haupt, "setup_before_start", lambda k: pytest.fail("zuerst der Administrator"))
    assert haupt.main(["start"]) == exit_codes.EXIT_REASON and app.line_kind(gesagt[-1]) == "fehler"


class PortAudioError(Exception):
    pass


def test_gesperrtes_mikrofon_sagt_was_zu_tun_ist(monkeypatch):
    gesagt, zu = [], []
    replace_in_main(monkeypatch, "say", gesagt.append)
    d = object.__new__(orchestrator.Morph)
    d.config, d.log, d.stage, d.voice = configuration.read(), EventLog(None), at.Buehne(), at.Mund()
    d.stage.end = lambda: zu.append("buehne")
    d.figure, d.ways = at.figur(d.stage), {"abo": N(close=lambda: zu.append("claude")), "api": N()}
    d.voice.speaking, d.voice.sounding = threading.Event(), threading.Event()
    d.typed_only, d.windows, d.talk_key = False, None, lambda: False
    d.report_screen = d.watch_keys = d._video_hint = lambda: None
    monkeypatch.setattr(hearing, "load_recogniser", lambda *a, **kw: (None, "small auf dem Prozessor"))

    def start(self):
        raise PortAudioError("Unanticipated host error [PaErrorCode -9999]")
    monkeypatch.setattr(hearing.Ear, "start", start)
    monkeypatch.setattr(haupt.sys, "stdin", io.StringIO())
    texts.set_language("en")
    with pytest.raises(SystemExit) as e:
        d.run()
    assert e.value.code == exit_codes.EXIT_REASON and zu == ["claude", "buehne"]
    assert "Let desktop apps access your microphone" in gesagt[-1] and "--type" in gesagt[-1] and app.line_kind(gesagt[-1]) == "fehler"


def test_download_des_sprachmodells_wird_angekuendigt(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    gesagt = []
    hearing._before_download("large-v3-turbo", gesagt.append)
    texts.set_language("en")
    assert texts.translate(gesagt[0]).startswith("Downloading speech model (about 1.6 GB")
    hearing._before_download("small", gesagt.append)
    assert "0.5 GB" in gesagt[1]
    repo = tmp_path / "hub" / "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo" / "snapshots" / "abc"
    repo.mkdir(parents=True)
    (repo / "model.bin").write_text("x")
    assert hearing.model_is_here("large-v3-turbo") and hearing.model_is_here(str(tmp_path)) and not hearing.model_is_here("small")
    hearing._before_download("large-v3-turbo", gesagt.append)
    assert len(gesagt) == 2  # schon da: keine Zeile
