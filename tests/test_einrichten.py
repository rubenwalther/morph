"""Frisch-Test 21.12. auf einem zweiten Windows-Konto: Der Dirigent endete ohne Schlüssel sofort mit Code 1, alles in der Konsole
war deutsch, obwohl die Sprache englisch war, und es gab keine Wahl, mit Claude Code zu starten. Hier: erster Start mit Wahl
(Konsole und Dialog der App, mit Attrappen für Eingabe, Tresor und Claude Code), Code 12 ohne Neustart-Schleife, englische
Unterbefehle, die Konsole in beiden Sprachen, deinstallieren und die Helfer des Schwarms auf dem Arbeitsbildschirm."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.app import app, installation  # noqa: E402
from morph.tasks import report  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.helpers import swarm as sw  # noqa: E402

import morph.__main__ as haupt  # noqa: E402
from morph.core import api_keys, checks, console, exit_codes  # noqa: E402
from program_parts import main_source, replace_in_main  # noqa: E402

SCHLUESSEL = "x" * 24  # sieht wie ein Schlüssel aus (Länge), ist keiner


class Fragen:
    """Attrappe für die Konsole und den Dialog: Antworten der Reihe nach; merkt sich, was gesagt wurde."""

    def __init__(self, *antworten, ask_secret=()):
        self.antworten, self.geheime, self.said = list(antworten), list(ask_secret), []

    def say(self, text):
        self.said.append(text)

    def choose(self, question, options):
        self.said += [question, *options]
        return self.antworten.pop(0) if self.antworten else None

    def ask_secret(self, question):
        self.said.append(question)
        return self.geheime.pop(0) if self.geheime else None

    def ask(self, text):
        self.said.append(text)
        return self.antworten.pop(0) if self.antworten else None

    def alles(self):
        return "\n".join(self.said)


class Tresor:
    def __init__(self, **werte):
        self.werte = dict(werte)

    def holen(self, name):
        return self.werte.get(name)

    def setzen(self, name, wert):
        self.werte[name] = wert

    def loeschen(self, name):
        return self.werte.pop(name, None) is not None


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    """Eine Kopie von einstellungen.toml und regeln.toml; configuration.save_value schreibt nur dorthin."""
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    return tmp_path


def weg_in(ordner):
    return configuration.read(ordner).values["gehirn"]["weg"]


# -- Was fehlt beim Start -------------------------------------------------------------------------------------------------
def test_fehlt_je_weg():
    ohne, mit = Tresor(), Tresor(anthropic=SCHLUESSEL)
    assert installation.missing_setup({"gehirn": {"weg": "api"}}, ohne.holen) == "api"
    assert installation.missing_setup({"gehirn": {}}, ohne.holen) == "api"  # ohne Angabe: API wie bisher
    assert installation.missing_setup({"gehirn": {"weg": "api"}}, mit.holen) is None
    assert installation.missing_setup({"gehirn": {"weg": "abo"}}, ohne.holen, claude=lambda: None) == "abo"
    assert installation.missing_setup({"gehirn": {"weg": "abo"}}, ohne.holen, claude=lambda: ["claude"]) is None
    assert installation.missing_setup({"gehirn": {"weg": "lokal"}}, ohne.holen) is None
    zweit = Tresor(**{f"anthropic_{configuration.SECOND_ACCOUNT}": SCHLUESSEL})
    assert installation.missing_setup({"gehirn": {"weg": "api", "konto": configuration.SECOND_ACCOUNT}}, zweit.holen) is None

    def kaputt(name):
        raise RuntimeError("kein Tresor")
    assert installation.missing_setup({"gehirn": {"weg": "api"}}, kaputt) == "api"  # nicht lesbar: wie kein Schlüssel


def test_schluessel_form():
    assert installation.normalize_key("  " + SCHLUESSEL + "\n") == SCHLUESSEL
    assert installation.normalize_key("kurz") is None and installation.normalize_key("x" * 12 + " " + "x" * 12) is None
    assert installation.normalize_key(None) is None


# -- Die Wahl beim ersten Start ----------------------------------------------------------------------------------------------
def test_wahl_1_legt_den_schluessel_verdeckt_ab(ordner):
    tresor, f = Tresor(), Fragen("1", ask_secret=["zu kurz", SCHLUESSEL])
    assert installation.run_setup(f, "api", store=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and weg_in(ordner) == "api"
    assert SCHLUESSEL not in f.alles()  # der Schlüssel erscheint nie in einer Meldung
    assert "Das sieht nicht nach einem Schlüssel aus" in f.alles() and "Weg: API" in f.alles()


def test_wahl_1_dreimal_falsch_oder_abgebrochen_speichert_nichts(ordner):
    configuration.save_value(ordner / "einstellungen.toml", "gehirn", "weg", "lokal")
    tresor = Tresor()
    assert installation.run_setup(Fragen("1", ask_secret=["a", "b", "c"]), "api", store=tresor.setzen) is None
    assert installation.run_setup(Fragen("1"), "api", store=tresor.setzen) is None  # Eingabe abgebrochen
    assert tresor.werte == {} and weg_in(ordner) == "lokal"


def test_wahl_1_tresor_fehler_ohne_schluessel_in_der_meldung(ordner):
    def setzen(name, wert):
        raise RuntimeError(f"kaputt {wert}")
    f = Fragen("1", ask_secret=[SCHLUESSEL])
    assert installation.run_setup(f, "api", store=setzen) is None
    assert "RuntimeError" in f.alles() and SCHLUESSEL not in f.alles()


def test_wahl_2_mit_claude_code(ordner):
    f = Fragen("2")
    assert installation.run_setup(f, "api", claude=lambda: ["C:/claude.exe"]) == "abo"
    assert weg_in(ordner) == "abo" and "Claude Code gefunden" in f.alles()


def test_wahl_2_ohne_claude_code_zeigt_die_anleitung_und_aendert_nichts(ordner):
    f = Fragen("2")
    assert installation.run_setup(f, "api", claude=lambda: None) is None
    assert "irm https://claude.ai/install.ps1 | iex" in f.alles() and weg_in(ordner) == "api"


def test_wahl_3_lokal(ordner):
    f = Fragen("3")
    assert installation.run_setup(f, "abo", model="qwen2.5vl:7b") == "lokal"
    assert weg_in(ordner) == "lokal" and "Ollama läuft mit qwen2.5vl:7b" in f.alles()
    assert "Claude Code nicht gefunden" in f.alles()  # der Grund steht zuerst


@pytest.mark.parametrize("eingaben", [["q"], ["x", "q"], [], ["7"] * 6])
def test_konsole_beenden_und_unsinn(eingaben, ordner):
    gesagt = []

    def eingabe(text):
        if not eingaben:
            raise EOFError
        return eingaben.pop(0)
    k = installation.ConsolePrompts(read_input=eingabe, ask_secret=lambda t: None, print_line=gesagt.append)
    assert installation.run_setup(k, "api") is None and weg_in(ordner) == "api"
    assert any("[q]" in z for z in gesagt) and any("Nichts eingerichtet" in z for z in gesagt)


def test_konsole_auf_englisch(ordner):
    texts.set_language("en")
    gesagt = []
    antworten = iter(["2", "q"])
    k = installation.ConsolePrompts(read_input=lambda t: next(antworten), print_line=gesagt.append)
    assert installation.run_setup(k, "api", claude=lambda: None) is None
    alles = "\n".join(gesagt)
    assert "No Anthropic API key found" in alles and "[2] With your own paid Claude subscription" in alles and "pictures of your screen" in alles
    assert "uv run morph setup claude-code" in alles and "Schlüssel" not in alles


# -- Vor dem Start --------------------------------------------------------------------------------------------------------
def test_ohne_konsole_endet_er_mit_12_und_sagt_warum(ordner, monkeypatch):
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    k = configuration.read(ordner)
    assert haupt.setup_before_start(k, may_ask=False, key_reader=lambda n: None) == exit_codes.EXIT_SETUP == 12
    assert "Einrichtung fehlt" in gesagt[-1] and "uv run morph einrichten api" in gesagt[-1]
    texts.set_language("en")
    assert haupt.setup_before_start(k, may_ask=False, key_reader=lambda n: None) == 12
    assert gesagt[-1].startswith("Setup needed: No Anthropic API key found") and "uv run morph setup api" in gesagt[-1]


def test_in_der_konsole_wird_gefragt_und_es_geht_weiter(ordner):
    k = configuration.read(ordner)
    assert haupt.setup_before_start(k, may_ask=True, ui=Fragen("3"), key_reader=lambda n: None) == 0
    assert k.values["gehirn"]["weg"] == "lokal" and weg_in(ordner) == "lokal"  # im Speicher und in der Datei
    assert haupt.setup_before_start(configuration.read(ordner), may_ask=False, key_reader=lambda n: None) == 0  # danach: nichts fehlt


def test_mit_schluessel_wird_nicht_gefragt(ordner):
    f = Fragen()
    assert haupt.setup_before_start(configuration.read(ordner), may_ask=True, ui=f, key_reader=lambda n: SCHLUESSEL) == 0
    assert f.said == []


def test_start_ohne_schluessel_kommt_nicht_mehr_bis_zum_dirigenten(ordner, monkeypatch):
    """haupt(["start"]) ohne Schlüssel und ohne Konsole: Rückgabe 12, bevor Windows, Bühne oder Ohr anfangen."""
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    monkeypatch.setattr(installation, "is_interactive", lambda: False)
    replace_in_main(monkeypatch, "Morph", lambda *a, **kw: pytest.fail("darf nicht starten"))
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: False)  # the machine of GitHub does
    assert haupt.main(["start"]) == 12


# -- Unterbefehl einrichten / setup ----------------------------------------------------------------------------------------
def test_setup_aus_install_ps1(ordner, monkeypatch):
    replace_in_main(monkeypatch, "say", lambda t: None)
    replace_in_main(monkeypatch, "read_key", lambda name: SCHLUESSEL if name == "anthropic" else None)
    assert haupt.main(["setup", "local"]) == 0 and weg_in(ordner) == "lokal"
    assert haupt.main(["einrichten", "api"]) == 0 and weg_in(ordner) == "api"  # Schlüssel schon da
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: None)
    assert haupt.main(["setup", "claude-code"]) == 1 and weg_in(ordner) == "api"  # ohne claude: nichts geändert
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: ["claude"])
    assert haupt.main(["einrichten", "abo"]) == 0 and weg_in(ordner) == "abo"


def test_setup_api_ohne_schluessel_ohne_konsole_sagt_wie(ordner):
    f = Fragen()
    assert installation.setup_command("api", f, {"gehirn": {"weg": "lokal"}}, False, read=lambda n: None) == 1
    assert "uv run morph schluessel anthropic" in f.alles() and weg_in(ordner) == "api"  # Vorlage: api, unverändert
    tresor = Tresor()
    assert installation.setup_command("api", Fragen(ask_secret=[SCHLUESSEL]), {}, True, read=tresor.holen, store=tresor.setzen) == 0
    assert tresor.werte == {"anthropic": SCHLUESSEL}


# -- Die App: Code 12 ohne Neustart-Schleife, Dialog mit Attrappen ----------------------------------------------------------
@pytest.mark.parametrize("code,gewollt,neustarts,einrichtungen,soll", [
    (12, False, 0, 0, "einrichten"), (12, False, 0, 1, "einrichten"), (12, False, 0, 2, "aus"), (12, True, 0, 0, "einrichten"),
    (10, False, 0, 0, "aus"), (11, False, 0, 0, "app_zu"), (1, True, 0, 0, "aus"), (1, False, 0, 0, "neustart"),
    (1, False, 1, 0, "fehler"), (0, False, 0, 0, "neustart")])
def test_nach_ende(code, gewollt, neustarts, einrichtungen, soll):
    assert app.next_step(code, gewollt, neustarts, einrichtungen) == soll


def test_code_12_gleich_in_app_und_dirigent():
    assert app.EXIT_SETUP == exit_codes.EXIT_SETUP == installation.EXIT_SETUP == 12
    assert app.ending_for(12) == "einrichten" and app.ending_for(1) is None


def dialog(antwort_wahl, antwort_geheim=("", False)):
    gesehen = {"wahl": [], "geheim": [], "meldung": [], "fenster": []}

    def waehlen(titel, frage, optionen):
        gesehen["wahl"].append((titel, frage, optionen))
        return antwort_wahl(optionen)

    def geheim(titel, frage):
        gesehen["geheim"].append(frage)
        return antwort_geheim
    f = app.DialogPrompts(waehlen, geheim, lambda titel, text: gesehen["meldung"].append(text), gesehen["fenster"].append)
    return f, gesehen


def test_dialog_wahl_1_mit_verdecktem_schluessel(ordner):
    tresor = Tresor()
    f, g = dialog(lambda o: (o[0], True), (SCHLUESSEL, True))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "api"}}, read=tresor.holen, store=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and weg_in(ordner) == "api"
    titel, frage, optionen = g["wahl"][0]
    assert titel == "Morph einrichten" and "Kein Anthropic-API-Schlüssel" in frage and len(optionen) == 3
    assert g["meldung"] and SCHLUESSEL not in "\n".join(g["meldung"] + g["fenster"])


def test_dialog_abbrechen_startet_nichts(ordner):
    f, g = dialog(lambda o: ("", False))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "api"}}, read=lambda n: None) is None
    assert any("Nichts eingerichtet" in m for m in g["meldung"])


def test_dialog_wahl_2_ohne_claude_zeigt_die_anleitung(ordner):
    texts.set_language("en")
    f, g = dialog(lambda o: (o[1], True))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "abo"}}, read=lambda n: None, claude=lambda: None) is None
    assert g["wahl"][0][0] == "Set up Morph" and "Claude Code was not found" in g["wahl"][0][1]
    assert "irm https://claude.ai/install.ps1 | iex" in g["meldung"][0] and weg_in(ordner) == "api"


def test_dialog_aus_dem_menue_ohne_falschen_grund(ordner):
    """Aus dem Menü "Einrichten …", wenn alles da ist: keine Behauptung, es fehle ein Schlüssel."""
    f, g = dialog(lambda o: (o[2], True))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "api"}}, read=lambda n: SCHLUESSEL) == "lokal"
    kopf = g["wahl"][0][1].splitlines()
    assert kopf[0] == "Womit soll Morph denken?" and len(kopf) == 2 and "Bilder Ihres Bildschirms an Anthropic" in kopf[1]  # vor der Wahl, auch wer das Installationsskript übersprang


def test_dialog_wahl_3(ordner):
    f, g = dialog(lambda o: (o[2], True))
    assert app.run_setup_dialog(f, {"gehirn": {"weg": "api", "lokal_modell": "llava"}}, read=lambda n: None) == "lokal"
    assert "Ollama läuft mit llava" in g["meldung"][0]


def test_menue_hat_einrichten_in_beiden_sprachen():
    assert app.menu_text("Einrichten …", "en") == "Set up …"
    import inspect
    assert 'add_entry(menu, "Einrichten …", self.set_up)' in inspect.getsource(app.main)


# -- Englische Unterbefehle und Hilfe --------------------------------------------------------------------------------------
@pytest.mark.parametrize("argv,befehl", [
    (["check"], "pruefen"), (["pruefen"], "pruefen"), (["check", "mic"], "pruefen"), (["key", "anthropic"], "schluessel"),
    (["schluessel", "google"], "schluessel"), (["report"], "bericht"), (["report", "measure"], "bericht"), (["hotkey"], "taste"),
    (["taste"], "taste"), (["setup", "claude-code"], "einrichten"), (["einrichten", "lokal"], "einrichten"),
    (["uninstall", "--yes"], "deinstallieren"), (["deinstallieren"], "deinstallieren"), (["start", "--type"], "start"),
    (["app"], "app")])
@pytest.mark.parametrize("sprache", ["de", "en"])
def test_beide_namen_gelten_in_beiden_sprachen(argv, befehl, sprache):
    texts.set_language(sprache)
    a = haupt.parser().parse_args(argv)
    assert a.befehl == befehl
    if argv == ["start", "--type"]:
        assert a.tippen is True


@pytest.mark.parametrize("name,soll", [("mic", "mikrofon"), ("microphone", "mikrofon"), ("mikrofon", "mikrofon"),
                                       ("screenshot", "bild"), ("overlay", "buehne"), ("recognition", "erkennung"),
                                       ("key", "schluessel"), ("voice", "stimme"), ("calculator", "rechner"), ("all", "alle"),
                                       ("alle", "alle"), ("Probe", "probe"), ("quatsch", None)])
def test_stufen_englisch_und_deutsch(name, soll):
    assert checks.step_id(name) == soll


@pytest.mark.parametrize("sprache,erst,auch,satz", [("en", "check", "pruefen", "check step by step"),
                                                    ("de", "pruefen", "check", "Prüfleiter Stufe für Stufe")])
def test_hilfe_in_der_sprache_mit_beiden_namen(sprache, erst, auch, satz, capsys):
    texts.set_language(sprache)
    with pytest.raises(SystemExit):
        haupt.parser().parse_args(["--help"])
    hilfe = capsys.readouterr().out
    assert erst in hilfe and auch in hilfe and satz in hilfe
    for de, en in haupt.COMMANDS.values():
        assert de in hilfe and en in hilfe


def test_haupt_nimmt_die_sprache_aus_den_einstellungen(tmp_path, monkeypatch, capsys):
    (tmp_path / "protokoll-2026-12.jsonl").write_text("\n".join(json.dumps(z) for z in [
        {"zeit": "2026-12-21T19:02:00", "ereignis": "stoppuhr", "an": True}, {"ereignis": "tempo", "bis_aktion_s": 2.0},
        {"ereignis": "ende", "art": "fertig", "usd": 0.04}]), encoding="utf-8")
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    monkeypatch.setattr(configuration, "read_leniently", lambda wurzel=None: {"ohr": {"sprache": "en"}})
    assert haupt.main(["report", "measure"]) == 0
    aus = capsys.readouterr().out
    assert "Measurement since stopwatch on (21.12. 19:02): 1 tasks, 1 done." in aus and "Aufträge" not in aus
    assert haupt.main(["report", "nonsense"]) == 2 and "report [number] or report measure" in capsys.readouterr().out
    assert haupt.main(["check", "nonsense"]) == 2 and "Unknown step. Steps: system, screenshot, overlay, mic" in capsys.readouterr().out


def test_schluessel_eingeben_englisch_und_deutsch(monkeypatch):
    gesagt, tresor = [], Tresor()
    replace_in_main(monkeypatch, "say", gesagt.append)
    fragen = []
    assert api_keys.store_key("anthropic", ask_secret=lambda t: fragen.append(t) or SCHLUESSEL, store=tresor.setzen) == 0
    assert tresor.werte == {"anthropic": SCHLUESSEL} and "Gespeichert im Windows-Tresor" in gesagt[-1]
    texts.set_language("en")
    assert api_keys.store_key("google", ask_secret=lambda t: fragen.append(t) or "kurz", store=tresor.setzen) == 1
    assert fragen[-1].startswith("Paste the google key") and gesagt[-1] == "That does not look like a key. Nothing was saved."
    assert api_keys.store_key("nichts") == 2 and gesagt[-1].startswith("Only 'anthropic'")
    assert SCHLUESSEL not in "\n".join(gesagt)


# -- Konsole in beiden Sprachen ---------------------------------------------------------------------------------------------
def test_start_ohne_schluessel_englisch(monkeypatch):
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    monkeypatch.setitem(sys.modules, "anthropic", N(Anthropic=lambda **kw: N()))
    texts.set_language("en")
    with pytest.raises(SystemExit) as e:
        api_keys.start_client({"gehirn": {"weg": "api"}})
    assert "uv run morph key anthropic" in str(e.value) and "uv run morph setup claude-code" in str(e.value)


def test_bericht_englisch():
    texts.set_language("en")
    z = {"gesamt_s": 9.0, "modell_s": 5.0, "aktionen_s": 2.0, "tippen_s": 1.0, "bild_s": 1.0, "ruhe_s": 0.5, "rest_s": 0.5,
         "bis_aktion_s": 1.2, "weg": "abo", "start_s": 2.0, "vorgewaermt": True}
    s = report.timing_sentence(z)
    assert s.startswith("From the end of the sentence to the first action 1.2 s. Time 9.0 s: Waiting for Claude 5.0 s")
    assert "Actions 2.0 s (of which typing 1.0 s)" in s and "Most: Waiting for Claude." in s and "pre-warmed" in s
    assert "Warten" not in s and "Kostenbuch" not in report.cost_text(Path("/gibt/es/nicht.json"), "2026-12-21")


def test_app_liest_beide_sprachen():
    for zeile, soll in [("Ready. Recognition: small on the CPU.", "ruht"), ("  [done, 1 rounds, 1.4 s, 0.105 USD] Done.", "ruht"),
                        ("  [command] From now on I think with Sonnet.", "ruht"), ("  [stopped, 6 rounds] x", "gestoppt"),
                        ("  [error, 0 rounds] Ollama is not running", "fehler"), ("  ? Card: Send mail", "karte"),
                        ("Error: AttributeError('x')", "fehler"), ("Bereit. Erkennung: small auf dem Prozessor.", "ruht")]:
        assert app.state_from_line(zeile) == soll, zeile
    for zeile in ("Error: x", "  [limit, 40 rounds] x", "Settings: regeln.toml", "Step mic failed. Stop here and read the output above.",
                  "  [refused] x"):
        assert app.line_kind(zeile) == "fehler", zeile
    assert app.line_kind("Microphone: Contoso") == "normal"


def test_karte_und_erkennung_englisch(capsys):
    from morph.audio import hearing
    texts.set_language("en")
    assert texts.translate("large-v3-turbo auf der Grafikkarte") == "large-v3-turbo on the GPU"
    assert texts.translate("Taste 2.6 s gehalten, aber das Mikrofon lieferte nur Stille (Spitze 0.0010). Ist das Headset an, und dürfen "
                            "Desktop-Apps ans Mikrofon (Windows-Einstellungen, Datenschutz und Sicherheit, Mikrofon)? Prüfen: uv run morph pruefen mikrofon").endswith("Check: uv run morph check mic")
    assert texts.T("kon.karte", aktion="Click") == "  ? Card: Click" and app.state_from_line(texts.T("kon.karte", aktion="x")) == "karte"
    assert hearing is not None


def test_deutsch_bleibt_wie_bisher():
    assert texts.T("kon.anleitung") == "Kein Anthropic-API-Schlüssel. Einmal: uv run morph schluessel anthropic"
    assert texts.T("kon.fest", satz="Ab jetzt denke ich mit Opus.") == "  [fest] Ab jetzt denke ich mit Opus."
    assert console.result_name("fertig") == "fertig" and console.key_label("rshift") == "rechte Umschalttaste"
    texts.set_language("en")
    assert console.result_name("fertig") == "done" and console.result_name("neu") == "neu" and console.key_label("rshift") == "right Shift key"


def test_keine_deutschen_saetze_mehr_im_oeffentlichen_teil_der_konsole():
    """Was in __main__.py ausserhalb der privaten Teile mit sag() oder SystemExit ausgegeben wird, geht über T (oder ist ein
    Zeichen ohne Sprache); deutsche Sätze stehen nur noch in texts.py."""
    import re
    quelle = main_source()
    marke = "# PRIVAT-"  # zusammengesetzt, damit die Marke hier nicht selbst als Marke zählt
    quelle = re.sub(rf"(?s){marke}BEGINN.*?{marke}ENDE", "", quelle)
    for m in re.finditer(r'(?:sag|SystemExit)\(f?"([^"]*)"', quelle):
        assert not re.search(r"[äöüÄÖÜ]|\b(?:nicht|und|ist|der|die|das|Sie|fehlt|Bitte|Einmal)\b", m[1]), m[0]


# -- deinstallieren / uninstall ---------------------------------------------------------------------------------------------
def test_deinstallieren_mit_attrappen(tmp_path):
    daten = tmp_path / "Dirigent"
    (daten / "piper").mkdir(parents=True)
    (daten / "protokoll-2026-12.jsonl").write_text("{}", encoding="utf-8")
    nachbar = tmp_path / "Anderes"
    nachbar.mkdir()
    tresor = Tresor(anthropic=SCHLUESSEL, google=SCHLUESSEL)
    weg = []
    f = Fragen("ja")
    code = installation.uninstall(f, False, True, api_keys.KEYS, delete=tresor.loeschen,
                                remove_shortcut=lambda o: weg.append(o) or o != "Startup", data_folder=daten, folder=tmp_path / "morph")
    assert code == 0 and not daten.exists() and nachbar.exists() and tresor.werte == {}
    assert weg == ["Desktop", "Programs", "Startup"]
    alles = f.alles()
    assert "Verknüpfung Startup: war nicht da" in alles and "entfernt anthropic, google" in alles
    assert f"Remove-Item -LiteralPath '{tmp_path / 'morph'}' -Recurse -Force" in alles and "ms-playwright" in alles
    assert SCHLUESSEL not in alles


@pytest.mark.parametrize("antwort,frage_erlaubt", [("nein", True), ("", True), (None, False)])
def test_deinstallieren_ohne_ja_entfernt_nichts(tmp_path, antwort, frage_erlaubt):
    daten = tmp_path / "Dirigent"
    daten.mkdir()
    tresor = Tresor(anthropic=SCHLUESSEL)
    f = Fragen(antwort)
    assert installation.uninstall(f, False, frage_erlaubt, ["anthropic"], delete=tresor.loeschen,
                                remove_shortcut=lambda o: pytest.fail("nichts entfernen"), data_folder=daten) == 1
    assert daten.exists() and tresor.werte and "Nichts entfernt" in f.alles()


def test_deinstallieren_nur_ein_ordner_namens_dirigent(tmp_path):
    fremd = tmp_path / "Daten"
    fremd.mkdir()
    texts.set_language("en")
    f = Fragen()
    assert installation.uninstall(f, True, False, [], delete=lambda n: False, data_folder=fremd, folder=tmp_path) == 0
    assert fremd.exists() and "Credential Manager: no keys of Morph found" in f.alles()


def test_verknuepfung_entfernen_nur_die_eigene():
    for ordner in installation.SHORTCUT_FOLDERS:
        s = app.ps_remove_shortcut(ordner)
        assert f"GetFolderPath('{ordner}')" in s and "'Morph.lnk'" in s and s.count("Remove-Item") == 2
    assert app.ps_disable_autostart() == app.ps_remove_shortcut("Startup")
    with pytest.raises(ValueError):
        app.ps_remove_shortcut("Documents")


# -- Helfer des Schwarms auf dem Arbeitsbildschirm -------------------------------------------------------------------------
ZWEI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (-1920, 200, 0, 1280), "arbeit": (-1920, 200, 0, 1232)}]


@pytest.mark.parametrize("fest,maus,soll", [(None, (1000, 500), 1), (None, (-500, 600), 0), (1, (-500, 600), 1),
                                            (0, (1000, 500), 0), (7, (1000, 500), 1), (-1, (-500, 600), 0)])
def test_helfer_auf_dem_arbeitsbildschirm(fest, maus, soll):
    """Gewählter Arbeitsbildschirm: dort, auch wenn die Maus dort ist; ohne Wahl (oder ungültig) wie bisher ohne Maus."""
    schirm, plaetze = sw.helper_places(3, ZWEI, maus, fest)
    assert schirm == soll and len(plaetze) == 3
    l, o, r, u = ZWEI[soll]["arbeit"]
    assert all(l <= x and x + b <= r and o <= y and y + h <= u for x, y, b, h in plaetze)


def test_leiter_fragt_nach_dem_arbeitsbildschirm():
    import inspect
    quelle = inspect.getsource(sw.Leader)
    assert "fixed = self.fixed_screen(monitors)" in quelle and "helper_places(count, monitors, mouse, fixed)" in quelle
    assert sw.Leader.__init__.__defaults__[-1] is None  # ohne Angabe: wie bisher
    haupt_quelle = main_source()
    assert "fixed_screen=self.tools.fixed_screen" in haupt_quelle
