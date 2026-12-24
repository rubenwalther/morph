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
from dirigent import app, einrichten, konfig, ohr, texte  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402

NEU = "y" * 30


# -- Schlüssel ------------------------------------------------------------------------------------------------------------------
def test_falscher_schluessel_wird_nicht_gespeichert_und_nochmals_gefragt(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(einrichten, "pruefe_schluessel", lambda w: "falsch" if w == SCHLUESSEL else "")
    tresor, f = Tresor(), Fragen("1", geheim=[SCHLUESSEL, NEU])
    assert einrichten.ablauf(f, "api", setzen=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": NEU} and "nimmt diesen Schlüssel nicht an" in f.alles() and SCHLUESSEL not in f.alles()


def test_ohne_internet_wird_er_trotzdem_gespeichert(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(einrichten, "pruefe_schluessel", lambda w: "ungeprueft")
    tresor, f = Tresor(), Fragen("1", geheim=[SCHLUESSEL])
    assert einrichten.ablauf(f, "api", setzen=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and "Ausprobieren ging gerade nicht" in f.alles()


def test_zweimal_eingefuegt_faellt_auf():
    einer = "sk-ant-" + "a" * 40
    assert einrichten.schluessel_form(einer) == einer and einrichten.schluessel_form(einer + einer) is None


def test_setup_api_darf_ersetzen(ordner, monkeypatch):  # noqa: F811
    tresor = Tresor(anthropic=SCHLUESSEL)
    ruf = lambda f: einrichten.befehl("api", f, {"gehirn": {}}, True, holen=tresor.holen, setzen=tresor.setzen)  # noqa: E731
    f = Fragen(geheim=[""])  # Enter: behalten
    assert ruf(f) == 0 and tresor.werte == {"anthropic": SCHLUESSEL} and "liegt schon" in f.alles()
    assert ruf(Fragen(geheim=[NEU])) == 0 and tresor.werte == {"anthropic": NEU}
    monkeypatch.setattr(einrichten, "pruefe_schluessel", lambda w: "falsch" if w == NEU else "")
    f = Fragen(geheim=[SCHLUESSEL])  # der gespeicherte ist falsch: gleich nach einem neuen fragen
    assert ruf(f) == 0 and tresor.werte == {"anthropic": SCHLUESSEL} and "nimmt diesen Schlüssel nicht an" in f.alles()


def test_schluessel_fuer_das_zweite_konto(ordner):  # noqa: F811
    werte = {"gehirn": {"weg": "api", "konto": konfig.ZWEITKONTO}}
    tresor = Tresor(anthropic=SCHLUESSEL)  # nur der private: gilt nicht für das zweite Konto
    assert einrichten.fehlt(werte, tresor.holen) == "zweit"
    assert haupt.ZWEIT in einrichten.grund_text("zweit") and "nie still" in einrichten.grund_text("zweit")
    f = Fragen("1", geheim=[NEU])
    assert einrichten.ablauf(f, "zweit", setzen=tresor.setzen, name=einrichten.schluessel_name(werte)) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL, haupt.ZWEIT: NEU} and einrichten.fehlt(werte, tresor.holen) is None


@pytest.mark.echte_pruefung
@pytest.mark.parametrize("fehler,soll", [(None, ""), ("AuthenticationError", "falsch"), ("APIConnectionError", "ungeprueft")])
def test_pruefe_schluessel_fragt_nur_die_modelle(monkeypatch, fehler, soll):
    gerufen = []

    def liste(**kw):
        gerufen.append(kw)
        if fehler:
            raise type(fehler, (Exception,), {})("sk-geheim")
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(models=N(list=liste))))
    assert einrichten.pruefe_schluessel(SCHLUESSEL) == soll and gerufen == [{"limit": 1}]


# -- Claude Code und Ollama: erst eingerichtet, wenn sie antworten -------------------------------------------------------------------
def test_claude_code_das_nicht_startet_gilt_nicht_und_die_wahl_kommt_wieder(ordner, monkeypatch):  # noqa: F811
    monkeypatch.setattr(einrichten, "claude_antwortet", lambda b: False)
    tresor, f = Tresor(), Fragen("2", "1", geheim=[SCHLUESSEL])
    assert einrichten.ablauf(f, "api", setzen=tresor.setzen, claude=lambda: ["claude"]) == "api"
    assert "startet aber nicht" in f.alles() and f.alles().count("Womit soll Morph denken?") == 2


@pytest.mark.parametrize("stand,wort", [("aus", "Ollama antwortet nicht"), ("modell", "das Modell qwen2.5vl:3b fehlt")])
def test_ollama_das_nicht_antwortet_gilt_nicht(ordner, monkeypatch, stand, wort):  # noqa: F811
    monkeypatch.setattr(einrichten, "ollama_stand", lambda m, url="": stand)
    f = Fragen("3", "q")
    assert einrichten.ablauf(f, "api") is None and weg_in(ordner) == "api" and wort in f.alles() and "ollama pull" in f.alles()
    assert einrichten.befehl("local", Fragen(), {}, True) == 1 and weg_in(ordner) == "api"


@pytest.mark.echte_pruefung
def test_claude_antwortet_ruft_nur_version_auf(tmp_path):
    skript = tmp_path / "claude.py"
    skript.write_text("import sys; open(sys.argv[0] + '.args', 'w').write(' '.join(sys.argv[1:])); sys.exit(0 if sys.argv[1:] == ['--version'] else 3)")
    assert einrichten.claude_antwortet([sys.executable, str(skript)]) is True
    assert (tmp_path / "claude.py.args").read_text() == "--version"
    assert einrichten.claude_antwortet([str(tmp_path / "gibtsnicht")]) is False
    assert einrichten.claude_antwortet([sys.executable, "-c", "import sys; sys.exit(1)"]) is False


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
        assert [einrichten.ollama_stand(m, url) for m in ("qwen2.5vl:3b", "llava", "anderes")] == ["", "", "modell"]
    finally:
        dienst.shutdown()
        dienst.server_close()
    assert einrichten.ollama_stand("llava", url) == "aus"


def test_start_mit_lokal_ohne_ollama_sagt_es_und_startet_trotzdem(ordner, monkeypatch):  # noqa: F811
    konfig.merke(ordner / "einstellungen.toml", "gehirn", "weg", "lokal")
    monkeypatch.setattr(einrichten, "ollama_stand", lambda m, url="": "aus")
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    texte.setze("en")
    assert haupt.einrichtung_vor_start(konfig.lies(ordner), frage_erlaubt=False) == 0
    assert len(gesagt) == 1 and "Ollama does not answer" in gesagt[0]


@pytest.mark.parametrize("satz,wort", [
    ("Ollama läuft nicht. Installieren: winget install Ollama.Ollama, dann: ollama pull llava", "Ollama is not running"),
    ("Das Modell fehlt. In PowerShell: ollama pull llava", "The model is missing"),
    ("Das lokale Modell hat zweimal kein gültiges JSON geliefert.", "invalid JSON")])
def test_fehler_des_lokalen_wegs_auf_englisch(satz, wort):
    import inspect
    from dirigent import lokal
    texte.setze("en")
    assert wort in texte.uebersetze(satz) and satz.split("llava")[0][:40] in inspect.getsource(lokal)


# -- Dialog der App --------------------------------------------------------------------------------------------------------------------
def test_dialog_zeigt_den_fehler_gleich_im_naechsten_fenster(ordner):  # noqa: F811
    f, g = dialog(lambda o: (o[0], True), ("kurz", True))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "api"}}, holen=lambda n: None, setzen=lambda n, w: None) is None
    assert "nicht nach einem Schlüssel" not in g["geheim"][0] and "nicht nach einem Schlüssel" in g["geheim"][1]


def test_starten_im_menue_zaehlt_die_dialoge_neu():
    import inspect
    quelle = inspect.getsource(app.haupt)
    assert 'eintrag(m, "Starten", self.starten_von_hand)' in quelle
    assert "self.neustarts = self.einrichtungen = 0\n            self.starten()" in quelle


def test_code_13_ist_kein_absturz():
    assert app.EXIT_GRUND == haupt.EXIT_GRUND == 13 and app.beendet_wie(13) == "grund"
    assert app.nach_ende(13, False, 0) == "aus"  # kein Neustart, kein "abgestürzt"


# -- Verknüpfung ----------------------------------------------------------------------------------------------------------------------
def test_verknuepfung_zeigt_nie_ins_leere(tmp_path, monkeypatch):
    monkeypatch.setattr(app.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(app.shutil, "which", lambda name: None)
    with pytest.raises(OSError, match="uv nicht gefunden"):
        app.starter()
    bin_ = tmp_path / ".local" / "bin"
    bin_.mkdir(parents=True)
    endung = ".exe" if sys.platform == "win32" else ""
    (bin_ / f"uv{endung}").write_text("")
    assert app.starter() == str(bin_ / f"uv{endung}")  # ohne uvw: uv mit Konsolenfenster
    (bin_ / f"uvw{endung}").write_text("")
    assert app.starter() == str(bin_ / f"uvw{endung}")


# -- Administrator, Mikrofon, Sprachmodell ----------------------------------------------------------------------------------------------
def test_administrator_vor_der_einrichtungsfrage(ordner, monkeypatch):  # noqa: F811
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    monkeypatch.setattr(haupt, "als_admin", lambda: True)
    monkeypatch.setattr(haupt, "einrichtung_vor_start", lambda k: pytest.fail("zuerst der Administrator"))
    assert haupt.haupt(["start"]) == haupt.EXIT_GRUND and app.klasse(gesagt[-1]) == "fehler"


class PortAudioError(Exception):
    pass


def test_gesperrtes_mikrofon_sagt_was_zu_tun_ist(monkeypatch):
    gesagt, zu = [], []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    d = object.__new__(haupt.Dirigent)
    d.k, d.protokoll, d.buehne, d.mund = konfig.lies(), Protokoll(None), at.Buehne(), at.Mund()
    d.buehne.ende = lambda: zu.append("buehne")
    d.figur, d.wege = at.figur(d.buehne), {"abo": N(ende=lambda: zu.append("claude")), "api": N()}
    d.mund.spricht, d.mund.toent = threading.Event(), threading.Event()
    d.tippen, d.w, d.sprechtaste = False, None, lambda: False
    d.schirm_melden = d.tasten = d._video_hinweis = lambda: None
    monkeypatch.setattr(ohr, "lade_erkenner", lambda *a, **kw: (None, "small auf dem Prozessor"))

    def start(self):
        raise PortAudioError("Unanticipated host error [PaErrorCode -9999]")
    monkeypatch.setattr(ohr.Ohr, "start", start)
    monkeypatch.setattr(haupt.sys, "stdin", io.StringIO())
    texte.setze("en")
    with pytest.raises(SystemExit) as e:
        d.los()
    assert e.value.code == haupt.EXIT_GRUND and zu == ["claude", "buehne"]
    assert "Let desktop apps access your microphone" in gesagt[-1] and "--type" in gesagt[-1] and app.klasse(gesagt[-1]) == "fehler"


def test_download_des_sprachmodells_wird_angekuendigt(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    gesagt = []
    ohr._vor_download("large-v3-turbo", gesagt.append)
    texte.setze("en")
    assert texte.uebersetze(gesagt[0]).startswith("Downloading speech model (about 1.6 GB")
    ohr._vor_download("small", gesagt.append)
    assert "0.5 GB" in gesagt[1]
    repo = tmp_path / "hub" / "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo" / "snapshots" / "abc"
    repo.mkdir(parents=True)
    (repo / "model.bin").write_text("x")
    assert ohr.modell_da("large-v3-turbo") and ohr.modell_da(str(tmp_path)) and not ohr.modell_da("small")
    ohr._vor_download("large-v3-turbo", gesagt.append)
    assert len(gesagt) == 2  # schon da: keine Zeile
