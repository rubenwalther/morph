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
from dirigent import app, bericht, einrichten, konfig, texte  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402

SCHLUESSEL = "x" * 24  # sieht wie ein Schlüssel aus (Länge), ist keiner


class Fragen:
    """Attrappe für die Konsole und den Dialog: Antworten der Reihe nach; merkt sich, was gesagt wurde."""

    def __init__(self, *antworten, geheim=()):
        self.antworten, self.geheime, self.gesagt = list(antworten), list(geheim), []

    def sage(self, text):
        self.gesagt.append(text)

    def waehle(self, frage, optionen):
        self.gesagt += [frage, *optionen]
        return self.antworten.pop(0) if self.antworten else None

    def geheim(self, frage):
        self.gesagt.append(frage)
        return self.geheime.pop(0) if self.geheime else None

    def frage(self, text):
        self.gesagt.append(text)
        return self.antworten.pop(0) if self.antworten else None

    def alles(self):
        return "\n".join(self.gesagt)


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
    """Eine Kopie von einstellungen.toml und regeln.toml; konfig.merke schreibt nur dorthin."""
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    return tmp_path


def weg_in(ordner):
    return konfig.lies(ordner).werte["gehirn"]["weg"]


# -- Was fehlt beim Start -------------------------------------------------------------------------------------------------
def test_fehlt_je_weg():
    ohne, mit = Tresor(), Tresor(anthropic=SCHLUESSEL)
    assert einrichten.fehlt({"gehirn": {"weg": "api"}}, ohne.holen) == "api"
    assert einrichten.fehlt({"gehirn": {}}, ohne.holen) == "api"  # ohne Angabe: API wie bisher
    assert einrichten.fehlt({"gehirn": {"weg": "api"}}, mit.holen) is None
    assert einrichten.fehlt({"gehirn": {"weg": "abo"}}, ohne.holen, claude=lambda: None) == "abo"
    assert einrichten.fehlt({"gehirn": {"weg": "abo"}}, ohne.holen, claude=lambda: ["claude"]) is None
    assert einrichten.fehlt({"gehirn": {"weg": "lokal"}}, ohne.holen) is None
    zweit = Tresor(**{f"anthropic_{konfig.ZWEITKONTO}": SCHLUESSEL})
    assert einrichten.fehlt({"gehirn": {"weg": "api", "konto": konfig.ZWEITKONTO}}, zweit.holen) is None

    def kaputt(name):
        raise RuntimeError("kein Tresor")
    assert einrichten.fehlt({"gehirn": {"weg": "api"}}, kaputt) == "api"  # nicht lesbar: wie kein Schlüssel


def test_schluessel_form():
    assert einrichten.schluessel_form("  " + SCHLUESSEL + "\n") == SCHLUESSEL
    assert einrichten.schluessel_form("kurz") is None and einrichten.schluessel_form("x" * 12 + " " + "x" * 12) is None
    assert einrichten.schluessel_form(None) is None


# -- Die Wahl beim ersten Start ----------------------------------------------------------------------------------------------
def test_wahl_1_legt_den_schluessel_verdeckt_ab(ordner):
    tresor, f = Tresor(), Fragen("1", geheim=["zu kurz", SCHLUESSEL])
    assert einrichten.ablauf(f, "api", setzen=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and weg_in(ordner) == "api"
    assert SCHLUESSEL not in f.alles()  # der Schlüssel erscheint nie in einer Meldung
    assert "Das sieht nicht nach einem Schlüssel aus" in f.alles() and "Weg: API" in f.alles()


def test_wahl_1_dreimal_falsch_oder_abgebrochen_speichert_nichts(ordner):
    konfig.merke(ordner / "einstellungen.toml", "gehirn", "weg", "lokal")
    tresor = Tresor()
    assert einrichten.ablauf(Fragen("1", geheim=["a", "b", "c"]), "api", setzen=tresor.setzen) is None
    assert einrichten.ablauf(Fragen("1"), "api", setzen=tresor.setzen) is None  # Eingabe abgebrochen
    assert tresor.werte == {} and weg_in(ordner) == "lokal"


def test_wahl_1_tresor_fehler_ohne_schluessel_in_der_meldung(ordner):
    def setzen(name, wert):
        raise RuntimeError(f"kaputt {wert}")
    f = Fragen("1", geheim=[SCHLUESSEL])
    assert einrichten.ablauf(f, "api", setzen=setzen) is None
    assert "RuntimeError" in f.alles() and SCHLUESSEL not in f.alles()


def test_wahl_2_mit_claude_code(ordner):
    f = Fragen("2")
    assert einrichten.ablauf(f, "api", claude=lambda: ["C:/claude.exe"]) == "abo"
    assert weg_in(ordner) == "abo" and "Claude Code gefunden" in f.alles()


def test_wahl_2_ohne_claude_code_zeigt_die_anleitung_und_aendert_nichts(ordner):
    f = Fragen("2")
    assert einrichten.ablauf(f, "api", claude=lambda: None) is None
    assert "irm https://claude.ai/install.ps1 | iex" in f.alles() and weg_in(ordner) == "api"


def test_wahl_3_lokal(ordner):
    f = Fragen("3")
    assert einrichten.ablauf(f, "abo", modell="qwen2.5vl:7b") == "lokal"
    assert weg_in(ordner) == "lokal" and "Ollama läuft mit qwen2.5vl:7b" in f.alles()
    assert "Claude Code nicht gefunden" in f.alles()  # der Grund steht zuerst


@pytest.mark.parametrize("eingaben", [["q"], ["x", "q"], [], ["7"] * 6])
def test_konsole_beenden_und_unsinn(eingaben, ordner):
    gesagt = []

    def eingabe(text):
        if not eingaben:
            raise EOFError
        return eingaben.pop(0)
    k = einrichten.Konsole(eingabe=eingabe, geheim=lambda t: None, ausgabe=gesagt.append)
    assert einrichten.ablauf(k, "api") is None and weg_in(ordner) == "api"
    assert any("[q]" in z for z in gesagt) and any("Nichts eingerichtet" in z for z in gesagt)


def test_konsole_auf_englisch(ordner):
    texte.setze("en")
    gesagt = []
    antworten = iter(["2", "q"])
    k = einrichten.Konsole(eingabe=lambda t: next(antworten), ausgabe=gesagt.append)
    assert einrichten.ablauf(k, "api", claude=lambda: None) is None
    alles = "\n".join(gesagt)
    assert "No Anthropic API key found" in alles and "[2] With your own paid Claude subscription" in alles and "pictures of your screen" in alles
    assert "uv run morph setup claude-code" in alles and "Schlüssel" not in alles


# -- Vor dem Start --------------------------------------------------------------------------------------------------------
def test_ohne_konsole_endet_er_mit_12_und_sagt_warum(ordner, monkeypatch):
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    k = konfig.lies(ordner)
    assert haupt.einrichtung_vor_start(k, frage_erlaubt=False, holen=lambda n: None) == haupt.EXIT_EINRICHTEN == 12
    assert "Einrichtung fehlt" in gesagt[-1] and "uv run morph einrichten api" in gesagt[-1]
    texte.setze("en")
    assert haupt.einrichtung_vor_start(k, frage_erlaubt=False, holen=lambda n: None) == 12
    assert gesagt[-1].startswith("Setup needed: No Anthropic API key found") and "uv run morph setup api" in gesagt[-1]


def test_in_der_konsole_wird_gefragt_und_es_geht_weiter(ordner):
    k = konfig.lies(ordner)
    assert haupt.einrichtung_vor_start(k, frage_erlaubt=True, ui=Fragen("3"), holen=lambda n: None) == 0
    assert k.werte["gehirn"]["weg"] == "lokal" and weg_in(ordner) == "lokal"  # im Speicher und in der Datei
    assert haupt.einrichtung_vor_start(konfig.lies(ordner), frage_erlaubt=False, holen=lambda n: None) == 0  # danach: nichts fehlt


def test_mit_schluessel_wird_nicht_gefragt(ordner):
    f = Fragen()
    assert haupt.einrichtung_vor_start(konfig.lies(ordner), frage_erlaubt=True, ui=f, holen=lambda n: SCHLUESSEL) == 0
    assert f.gesagt == []


def test_start_ohne_schluessel_kommt_nicht_mehr_bis_zum_dirigenten(ordner, monkeypatch):
    """haupt(["start"]) ohne Schlüssel und ohne Konsole: Rückgabe 12, bevor Windows, Bühne oder Ohr anfangen."""
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    monkeypatch.setattr(einrichten, "interaktiv", lambda: False)
    monkeypatch.setattr(haupt, "Dirigent", lambda *a, **kw: pytest.fail("darf nicht starten"))
    assert haupt.haupt(["start"]) == 12


# -- Unterbefehl einrichten / setup ----------------------------------------------------------------------------------------
def test_setup_aus_install_ps1(ordner, monkeypatch):
    monkeypatch.setattr(haupt, "sag", lambda t: None)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: SCHLUESSEL if name == "anthropic" else None)
    assert haupt.haupt(["setup", "local"]) == 0 and weg_in(ordner) == "lokal"
    assert haupt.haupt(["einrichten", "api"]) == 0 and weg_in(ordner) == "api"  # Schlüssel schon da
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: None)
    assert haupt.haupt(["setup", "claude-code"]) == 1 and weg_in(ordner) == "api"  # ohne claude: nichts geändert
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: ["claude"])
    assert haupt.haupt(["einrichten", "abo"]) == 0 and weg_in(ordner) == "abo"


def test_setup_api_ohne_schluessel_ohne_konsole_sagt_wie(ordner):
    f = Fragen()
    assert einrichten.befehl("api", f, {"gehirn": {"weg": "lokal"}}, False, holen=lambda n: None) == 1
    assert "uv run morph schluessel anthropic" in f.alles() and weg_in(ordner) == "api"  # Vorlage: api, unverändert
    tresor = Tresor()
    assert einrichten.befehl("api", Fragen(geheim=[SCHLUESSEL]), {}, True, holen=tresor.holen, setzen=tresor.setzen) == 0
    assert tresor.werte == {"anthropic": SCHLUESSEL}


# -- Die App: Code 12 ohne Neustart-Schleife, Dialog mit Attrappen ----------------------------------------------------------
@pytest.mark.parametrize("code,gewollt,neustarts,einrichtungen,soll", [
    (12, False, 0, 0, "einrichten"), (12, False, 0, 1, "einrichten"), (12, False, 0, 2, "aus"), (12, True, 0, 0, "einrichten"),
    (10, False, 0, 0, "aus"), (11, False, 0, 0, "app_zu"), (1, True, 0, 0, "aus"), (1, False, 0, 0, "neustart"),
    (1, False, 1, 0, "fehler"), (0, False, 0, 0, "neustart")])
def test_nach_ende(code, gewollt, neustarts, einrichtungen, soll):
    assert app.nach_ende(code, gewollt, neustarts, einrichtungen) == soll


def test_code_12_gleich_in_app_und_dirigent():
    assert app.EXIT_EINRICHTEN == haupt.EXIT_EINRICHTEN == einrichten.EXIT_EINRICHTEN == 12
    assert app.beendet_wie(12) == "einrichten" and app.beendet_wie(1) is None


def dialog(antwort_wahl, antwort_geheim=("", False)):
    gesehen = {"wahl": [], "geheim": [], "meldung": [], "fenster": []}

    def waehlen(titel, frage, optionen):
        gesehen["wahl"].append((titel, frage, optionen))
        return antwort_wahl(optionen)

    def geheim(titel, frage):
        gesehen["geheim"].append(frage)
        return antwort_geheim
    f = app.DialogFragen(waehlen, geheim, lambda titel, text: gesehen["meldung"].append(text), gesehen["fenster"].append)
    return f, gesehen


def test_dialog_wahl_1_mit_verdecktem_schluessel(ordner):
    tresor = Tresor()
    f, g = dialog(lambda o: (o[0], True), (SCHLUESSEL, True))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "api"}}, holen=tresor.holen, setzen=tresor.setzen) == "api"
    assert tresor.werte == {"anthropic": SCHLUESSEL} and weg_in(ordner) == "api"
    titel, frage, optionen = g["wahl"][0]
    assert titel == "Morph einrichten" and "Kein Anthropic-API-Schlüssel" in frage and len(optionen) == 3
    assert g["meldung"] and SCHLUESSEL not in "\n".join(g["meldung"] + g["fenster"])


def test_dialog_abbrechen_startet_nichts(ordner):
    f, g = dialog(lambda o: ("", False))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "api"}}, holen=lambda n: None) is None
    assert any("Nichts eingerichtet" in m for m in g["meldung"])


def test_dialog_wahl_2_ohne_claude_zeigt_die_anleitung(ordner):
    texte.setze("en")
    f, g = dialog(lambda o: (o[1], True))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "abo"}}, holen=lambda n: None, claude=lambda: None) is None
    assert g["wahl"][0][0] == "Set up Morph" and "Claude Code was not found" in g["wahl"][0][1]
    assert "irm https://claude.ai/install.ps1 | iex" in g["meldung"][0] and weg_in(ordner) == "api"


def test_dialog_aus_dem_menue_ohne_falschen_grund(ordner):
    """Aus dem Menü "Einrichten …", wenn alles da ist: keine Behauptung, es fehle ein Schlüssel."""
    f, g = dialog(lambda o: (o[2], True))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "api"}}, holen=lambda n: SCHLUESSEL) == "lokal"
    kopf = g["wahl"][0][1].splitlines()
    assert kopf[0] == "Womit soll Morph denken?" and len(kopf) == 2 and "Bilder Ihres Bildschirms an Anthropic" in kopf[1]  # vor der Wahl, auch wer das Installationsskript übersprang


def test_dialog_wahl_3(ordner):
    f, g = dialog(lambda o: (o[2], True))
    assert app.einrichten_dialog(f, {"gehirn": {"weg": "api", "lokal_modell": "llava"}}, holen=lambda n: None) == "lokal"
    assert "Ollama läuft mit llava" in g["meldung"][0]


def test_menue_hat_einrichten_in_beiden_sprachen():
    assert app.menue_text("Einrichten …", "en") == "Set up …"
    import inspect
    assert 'eintrag(m, "Einrichten …", self.einrichten)' in inspect.getsource(app.haupt)


# -- Englische Unterbefehle und Hilfe --------------------------------------------------------------------------------------
@pytest.mark.parametrize("argv,befehl", [
    (["check"], "pruefen"), (["pruefen"], "pruefen"), (["check", "mic"], "pruefen"), (["key", "anthropic"], "schluessel"),
    (["schluessel", "google"], "schluessel"), (["report"], "bericht"), (["report", "measure"], "bericht"), (["hotkey"], "taste"),
    (["taste"], "taste"), (["setup", "claude-code"], "einrichten"), (["einrichten", "lokal"], "einrichten"),
    (["uninstall", "--yes"], "deinstallieren"), (["deinstallieren"], "deinstallieren"), (["start", "--type"], "start"),
    (["app"], "app")])
@pytest.mark.parametrize("sprache", ["de", "en"])
def test_beide_namen_gelten_in_beiden_sprachen(argv, befehl, sprache):
    texte.setze(sprache)
    a = haupt.parser().parse_args(argv)
    assert a.befehl == befehl
    if argv == ["start", "--type"]:
        assert a.tippen is True


@pytest.mark.parametrize("name,soll", [("mic", "mikrofon"), ("microphone", "mikrofon"), ("mikrofon", "mikrofon"),
                                       ("screenshot", "bild"), ("overlay", "buehne"), ("recognition", "erkennung"),
                                       ("key", "schluessel"), ("voice", "stimme"), ("calculator", "rechner"), ("all", "alle"),
                                       ("alle", "alle"), ("Probe", "probe"), ("quatsch", None)])
def test_stufen_englisch_und_deutsch(name, soll):
    assert haupt.stufe_deutsch(name) == soll


@pytest.mark.parametrize("sprache,erst,auch,satz", [("en", "check", "pruefen", "check step by step"),
                                                    ("de", "pruefen", "check", "Prüfleiter Stufe für Stufe")])
def test_hilfe_in_der_sprache_mit_beiden_namen(sprache, erst, auch, satz, capsys):
    texte.setze(sprache)
    with pytest.raises(SystemExit):
        haupt.parser().parse_args(["--help"])
    hilfe = capsys.readouterr().out
    assert erst in hilfe and auch in hilfe and satz in hilfe
    for de, en in haupt.BEFEHLE.values():
        assert de in hilfe and en in hilfe


def test_haupt_nimmt_die_sprache_aus_den_einstellungen(tmp_path, monkeypatch, capsys):
    (tmp_path / "protokoll-2026-12.jsonl").write_text("\n".join(json.dumps(z) for z in [
        {"zeit": "2026-12-21T19:02:00", "ereignis": "stoppuhr", "an": True}, {"ereignis": "tempo", "bis_aktion_s": 2.0},
        {"ereignis": "ende", "art": "fertig", "usd": 0.04}]), encoding="utf-8")
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    monkeypatch.setattr(konfig, "lies_nachsichtig", lambda wurzel=None: {"ohr": {"sprache": "en"}})
    assert haupt.haupt(["report", "measure"]) == 0
    aus = capsys.readouterr().out
    assert "Measurement since stopwatch on (21.12. 19:02): 1 tasks, 1 done." in aus and "Aufträge" not in aus
    assert haupt.haupt(["report", "nonsense"]) == 2 and "report [number] or report measure" in capsys.readouterr().out
    assert haupt.haupt(["check", "nonsense"]) == 2 and "Unknown step. Steps: system, screenshot, overlay, mic" in capsys.readouterr().out


def test_schluessel_eingeben_englisch_und_deutsch(monkeypatch):
    gesagt, tresor = [], Tresor()
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    fragen = []
    assert haupt.schluessel_setzen("anthropic", geheim=lambda t: fragen.append(t) or SCHLUESSEL, setzen=tresor.setzen) == 0
    assert tresor.werte == {"anthropic": SCHLUESSEL} and "Gespeichert im Windows-Tresor" in gesagt[-1]
    texte.setze("en")
    assert haupt.schluessel_setzen("google", geheim=lambda t: fragen.append(t) or "kurz", setzen=tresor.setzen) == 1
    assert fragen[-1].startswith("Paste the google key") and gesagt[-1] == "That does not look like a key. Nothing was saved."
    assert haupt.schluessel_setzen("nichts") == 2 and gesagt[-1].startswith("Only 'anthropic'")
    assert SCHLUESSEL not in "\n".join(gesagt)


# -- Konsole in beiden Sprachen ---------------------------------------------------------------------------------------------
def test_start_ohne_schluessel_englisch(monkeypatch):
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    monkeypatch.setitem(sys.modules, "anthropic", N(Anthropic=lambda **kw: N()))
    texte.setze("en")
    with pytest.raises(SystemExit) as e:
        haupt.start_klient({"gehirn": {"weg": "api"}})
    assert "uv run morph key anthropic" in str(e.value) and "uv run morph setup claude-code" in str(e.value)


def test_bericht_englisch():
    texte.setze("en")
    z = {"gesamt_s": 9.0, "modell_s": 5.0, "aktionen_s": 2.0, "tippen_s": 1.0, "bild_s": 1.0, "ruhe_s": 0.5, "rest_s": 0.5,
         "bis_aktion_s": 1.2, "weg": "abo", "start_s": 2.0, "vorgewaermt": True}
    s = bericht.tempo_satz(z)
    assert s.startswith("From the end of the sentence to the first action 1.2 s. Time 9.0 s: Waiting for Claude 5.0 s")
    assert "Actions 2.0 s (of which typing 1.0 s)" in s and "Most: Waiting for Claude." in s and "pre-warmed" in s
    assert "Warten" not in s and "Kostenbuch" not in bericht.kosten(Path("/gibt/es/nicht.json"), "2026-12-21")


def test_app_liest_beide_sprachen():
    for zeile, soll in [("Ready. Recognition: small on the CPU.", "ruht"), ("  [done, 1 rounds, 1.4 s, 0.105 USD] Done.", "ruht"),
                        ("  [command] From now on I think with Sonnet.", "ruht"), ("  [stopped, 6 rounds] x", "gestoppt"),
                        ("  [error, 0 rounds] Ollama is not running", "fehler"), ("  ? Card: Send mail", "karte"),
                        ("Error: AttributeError('x')", "fehler"), ("Bereit. Erkennung: small auf dem Prozessor.", "ruht")]:
        assert app.zustand(zeile) == soll, zeile
    for zeile in ("Error: x", "  [limit, 40 rounds] x", "Settings: regeln.toml", "Step mic failed. Stop here and read the output above.",
                  "  [refused] x"):
        assert app.klasse(zeile) == "fehler", zeile
    assert app.klasse("Microphone: Contoso") == "normal"


def test_karte_und_erkennung_englisch(capsys):
    from dirigent import ohr
    texte.setze("en")
    assert texte.uebersetze("large-v3-turbo auf der Grafikkarte") == "large-v3-turbo on the GPU"
    assert texte.uebersetze("Taste 2.6 s gehalten, aber das Mikrofon lieferte nur Stille (Spitze 0.0010). Ist das Headset an, und dürfen "
                            "Desktop-Apps ans Mikrofon (Windows-Einstellungen, Datenschutz und Sicherheit, Mikrofon)? Prüfen: uv run morph pruefen mikrofon").endswith("Check: uv run morph check mic")
    assert texte.T("kon.karte", aktion="Click") == "  ? Card: Click" and app.zustand(texte.T("kon.karte", aktion="x")) == "karte"
    assert ohr is not None


def test_deutsch_bleibt_wie_bisher():
    assert texte.T("kon.anleitung") == "Kein Anthropic-API-Schlüssel. Einmal: uv run morph schluessel anthropic"
    assert texte.T("kon.fest", satz="Ab jetzt denke ich mit Opus.") == "  [fest] Ab jetzt denke ich mit Opus."
    assert haupt.art_name("fertig") == "fertig" and haupt.tasten_name("rshift") == "rechte Umschalttaste"
    texte.setze("en")
    assert haupt.art_name("fertig") == "done" and haupt.art_name("neu") == "neu" and haupt.tasten_name("rshift") == "right Shift key"


def test_keine_deutschen_saetze_mehr_im_oeffentlichen_teil_der_konsole():
    """Was in __main__.py ausserhalb der privaten Teile mit sag() oder SystemExit ausgegeben wird, geht über T (oder ist ein
    Zeichen ohne Sprache); deutsche Sätze stehen nur noch in texte.py."""
    import re
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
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
    code = einrichten.entfernen(f, False, True, haupt.SCHLUESSEL, loeschen=tresor.loeschen,
                                verknuepfung_weg=lambda o: weg.append(o) or o != "Startup", daten=daten, ordner=tmp_path / "morph")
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
    assert einrichten.entfernen(f, False, frage_erlaubt, ["anthropic"], loeschen=tresor.loeschen,
                                verknuepfung_weg=lambda o: pytest.fail("nichts entfernen"), daten=daten) == 1
    assert daten.exists() and tresor.werte and "Nichts entfernt" in f.alles()


def test_deinstallieren_nur_ein_ordner_namens_dirigent(tmp_path):
    fremd = tmp_path / "Daten"
    fremd.mkdir()
    texte.setze("en")
    f = Fragen()
    assert einrichten.entfernen(f, True, False, [], loeschen=lambda n: False, daten=fremd, ordner=tmp_path) == 0
    assert fremd.exists() and "Credential Manager: no keys of Morph found" in f.alles()


def test_verknuepfung_entfernen_nur_die_eigene():
    for ordner in einrichten.VERKNUEPFUNGEN:
        s = app.ps_verknuepfung_weg(ordner)
        assert f"GetFolderPath('{ordner}')" in s and "'Morph.lnk'" in s and s.count("Remove-Item") == 2
    assert app.ps_autostart_weg() == app.ps_verknuepfung_weg("Startup")
    with pytest.raises(ValueError):
        app.ps_verknuepfung_weg("Documents")


# -- Helfer des Schwarms auf dem Arbeitsbildschirm -------------------------------------------------------------------------
ZWEI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (-1920, 200, 0, 1280), "arbeit": (-1920, 200, 0, 1232)}]


@pytest.mark.parametrize("fest,maus,soll", [(None, (1000, 500), 1), (None, (-500, 600), 0), (1, (-500, 600), 1),
                                            (0, (1000, 500), 0), (7, (1000, 500), 1), (-1, (-500, 600), 0)])
def test_helfer_auf_dem_arbeitsbildschirm(fest, maus, soll):
    """Gewählter Arbeitsbildschirm: dort, auch wenn die Maus dort ist; ohne Wahl (oder ungültig) wie bisher ohne Maus."""
    schirm, plaetze = sw.helfer_plaetze(3, ZWEI, maus, fest)
    assert schirm == soll and len(plaetze) == 3
    l, o, r, u = ZWEI[soll]["arbeit"]
    assert all(l <= x and x + b <= r and o <= y and y + h <= u for x, y, b, h in plaetze)


def test_leiter_fragt_nach_dem_arbeitsbildschirm():
    import inspect
    quelle = inspect.getsource(sw.Leiter)
    assert "fest = self.fester_schirm(monitore)" in quelle and "helfer_plaetze(n, monitore, maus, fest)" in quelle
    assert sw.Leiter.__init__.__defaults__[-1] is None  # ohne Angabe: wie bisher
    haupt_quelle = inspect.getsource(haupt.Dirigent)
    assert "fester_schirm=self.werkzeuge.fester_schirm" in haupt_quelle
