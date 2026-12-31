"""Startet er nicht, sagt er, woran es liegt: eine kaputte Einstellungsdatei mit Datei und Zeile, eine fehlende Laufzeit von Windows beim Namen. In der eingestellten Sprache, und für die App
ist nichts davon ein Absturz. Windows gibt es hier nicht: Welchen Fehler es dort beim Laden wirft, ist nachgestellt."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.app import app, app_link  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import hearing  # noqa: E402

import morph.__main__ as haupt  # noqa: E402
from morph.core import exit_codes, orchestrator  # noqa: E402

VORDATEI = next(p for p in (configuration.ROOT / "werkbank" / "oeffentlich" / "einstellungen.toml", configuration.ROOT / "einstellungen.toml") if p.is_file())


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    """Wie frisch installiert. schreib(sprache, aendern): die Einstellungen, von Hand verändert."""
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    monkeypatch.setattr(configuration.read, "__defaults__", (tmp_path,))
    monkeypatch.setattr(app_link, "write_whole_lines", lambda: None)
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: pytest.fail("so weit kommt er nicht"))
    (tmp_path / "regeln.toml").write_text((Path(haupt.__file__).parent.parent / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    vorlage = re.sub(r"\{\{\w+\}\}", "morph", VORDATEI.read_text(encoding="utf-8"))

    def schreib(sprache="en", aendern=lambda s: s):
        text = re.sub(r'(?m)^sprache = "\w+"', f'sprache = "{sprache}"', vorlage)
        (tmp_path / "einstellungen.toml").write_text(neu := aendern(text), encoding="utf-8")
        return neu
    yield N(path=tmp_path, schreib=schreib)
    texts.set_language("de")


def zeile_von(text, wo): return next(nr for nr, z in enumerate(text.splitlines(), 1) if z.startswith(wo))


FAELLE = {  # was jemand von Hand falsch macht -> (in welcher Zeile, was dort steht)
    "doppelt": (lambda s: s + "\n[gehirn]\nvorausdenken = false\n", lambda s: len(s.splitlines()) - 1, {"en": "[gehirn] already exists in line {oben}", "de": "[gehirn] gibt es schon in Zeile {oben}"}),
    "zweimal": (lambda s: s.replace("vorwaermen = true", "vorausdenken = false", 1), lambda s: 15, {"en": "already further up", "de": "steht im selben Abschnitt schon weiter oben"}),
    "tippfehler": (lambda s: s.replace("vorausdenken = true", "vorausdenken = flase", 1), lambda s: zeile_von(s, "vorausdenken"), {"en": "can't be read", "de": "lässt sich nicht lesen"}),
    "zeile_fehlt": (lambda s: re.sub(r"(?m)^max_runden.*\n", "", s), lambda s: zeile_von(s, "[gehirn]"), {"en": "max_runden is missing in the section [gehirn]. It has to be a whole number.", "de": "Im Abschnitt [gehirn] fehlt max_runden. Dort gehört eine ganze Zahl hin."}),
    "falscher_wert": (lambda s: re.sub(r"(?m)^max_runden = \d+", 'max_runden = "viele"', s), lambda s: zeile_von(s, "max_runden"), {"en": "has to be a whole number", "de": "gehört eine ganze Zahl hin"}),
    "kostet_nichts": (lambda s: re.sub(r"(?m)^je_tag = [\d.]+", "je_tag = 0", s), lambda s: zeile_von(s, "je_tag"), {"en": "has to be a number above 0", "de": "muss eine Zahl über 0 sein"}),
}


GILT = {"doppelt": ("gehirn", "vorausdenken", False), "zweimal": ("gehirn", "vorausdenken", False), "tippfehler": ("gehirn", "vorausdenken", False), "zeile_fehlt": ("gehirn", "max_runden", 40), "falscher_wert": ("gehirn", "max_runden", 40), "kostet_nichts": ("kosten", "je_tag", 0.05)}


@pytest.mark.parametrize("sprache", ["en", "de"])
@pytest.mark.parametrize("fall", FAELLE)
def test_eine_kaputte_einstellung_haelt_ihn_nicht_auf_und_er_nennt_die_zeile(ordner, capsys, monkeypatch, fall, sprache):
    """Vorher endete er mit Code 13, bis jemand die Zeile von Hand richtete."""
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: True)  # weiter soll er hier nicht starten
    aendern, wo, sagt = FAELLE[fall]
    text = ordner.schreib(sprache, aendern)
    if fall == "zweimal":
        wo = lambda s: [nr for nr, z in enumerate(s.splitlines(), 1) if z.startswith("vorausdenken")][1]  # noqa: E731
    haupt.main(["start"])
    aus = next(z for z in capsys.readouterr().out.splitlines() if "einstellungen.toml" in z)
    vorn = {"en": "  ! einstellungen.toml, line {}: ", "de": "  ! einstellungen.toml, Zeile {}: "}[sprache].format(wo(text))
    assert aus.startswith(vorn) and sagt[sprache].format(oben=zeile_von(text, "[gehirn]")) in aus and "{" not in aus and len(aus) < 250
    k = configuration.read()
    teil, name, wert = GILT[fall]
    assert k[teil][name] == wert and type(k[teil][name]) is type(wert) and configuration.read_leniently()["gehirn"]["modell"]
    assert configuration.broken_file() == "" and configuration.broken_file(include_wrong_lines=True) == "einstellungen.toml"


SPERREN = {  # so stand es da, bevor jemand die Datei verdarb: strenger als die Vorgabe, oder strenger als die eigene Ergänzung
    "karten": ('karten = "immer"', "freigabe", "karten", {"immer"}), "taste": ("einstellungen_nur_mit_taste = true", "freigabe", "einstellungen_nur_mit_taste", {True}), "zahlwoerter": ("zahlwoerter = true", "pfoertner", "zahlwoerter", {True}),
    "tag": ("je_tag = 1.50", "kosten", "je_tag", {1.5}), "bedenkzeit": ("bedenkzeit_s = 20", "freigabe", "bedenkzeit_s", {20}), "nur_taste": ("immer_zuhoeren = false", "ohr", "immer_zuhoeren", {False}), "modus": ('modus = "morph"', "ohr", "modus", {"morph", "morph"})}


@pytest.mark.parametrize("schaden", [lambda z: z[:3] + z[4:], lambda z: z.split(" = ")[0].upper() + " = " + z.split(" = ")[1], lambda z: "", lambda z: z.replace(" = ", " ", 1), lambda z: z + " oder so", lambda z: z + '\n' + z.replace("true", "false").replace('"immer"', '"wichtig"').replace("1.50", "90.0").replace("20", "1").replace('"morph"', '"immer"')], ids=["name_vertippt", "name_gross", "zeile_weg", "ohne_gleich", "zu_viel", "zweimal"])
@pytest.mark.parametrize("was", SPERREN)
def test_eine_sperre_wird_durch_einen_tippfehler_nie_lockerer(ordner, monkeypatch, was, schaden):
    """Auch nicht über die eigene Ergänzung, die nur füllt, was fehlt. Ein Zufallstest mit 4000 verdorbenen Dateien fand die ersten beiden."""
    zeile, teil, name, streng = SPERREN[was]
    monkeypatch.setattr(configuration, "read_private", lambda *a, **kw: {"freigabe": {"karten": "wichtig", "einstellungen_nur_mit_taste": False, "ja_ohne_taste": True}, "pfoertner": {"zahlwoerter": False}})
    ordner.schreib("de", lambda s: re.sub(rf"(?m)^{name} = [^#\n]*", lambda m: schaden(zeile) + " ", s, count=1) if re.search(rf"(?m)^{name} =", s) else s.replace(f"[{teil}]", f"[{teil}]\n{schaden(zeile)}", 1))
    if not schaden(zeile):  # sie ist weg, und eine andere Zeile verrät, dass mit der Datei etwas geschah
        (ordner.path / "einstellungen.toml").write_text((ordner.path / "einstellungen.toml").read_text(encoding="utf-8") + "\n[buehne\n", encoding="utf-8")
        streng = streng | ({5.0} if was == "tag" else {5} if was == "bedenkzeit" else set())  # was sie begrenzte, weiss niemand mehr: Dann gilt die Vorgabe
    k = configuration.read()
    assert k[teil][name] in streng and any(b.is_loud for b in k.findings)


@pytest.mark.parametrize("kopf", ["freigabe]", "[freigabe", "[fragabe", "[ freigabe }", "= freigabe ="])
def test_eine_kaputte_ueberschrift_lockert_nichts(ordner, monkeypatch, kopf):
    monkeypatch.setattr(configuration, "read_private", lambda *a, **kw: {"freigabe": {"karten": "wichtig", "ja_ohne_taste": True}})
    ordner.schreib("de", lambda s: s.replace("[freigabe]", kopf, 1).replace("[schwarm]", "ja_ohne_taste = true\n[schwarm]", 1))
    k = configuration.read()
    assert configuration.card_mode(k) == "immer" and not configuration.yes_without_key(k) and configuration.countdown_needs_key(k) and k["freigabe"]["warten_s"] == 120 and k["schwarm"]["max_helfer"] == 4


STRENG = {"kosten": ("je_tag", 1.5), "freigabe": ("bedenkzeit_s", 20), "ohr": ("immer_zuhoeren", False), "gehirn": ("weg", "lokal"), "mund": ("an", False), "versuche": ("reflexe", False)}


@pytest.mark.parametrize("kopf", [lambda t: f"[{t[:-1]}]", lambda t: f"[{t[1]}{t[0]}{t[2:]}]", lambda t: f"[{t.capitalize()}]", lambda t: f"[[{t}]]", lambda t: ""], ids=["zu_kurz", "verdreht", "gross", "doppelte_klammer", "weg"])
@pytest.mark.parametrize("teil", STRENG)
def test_eine_vertippte_oder_verlorene_ueberschrift_nimmt_niemandem_seine_grenzen(ordner, monkeypatch, teil, kopf):
    """Für TOML ist [koste] ein ganz gewöhnlicher Abschnitt. Vorher galt dann still die Vorgabe: 5 statt 1.50 am Tag, und das Mikrofon hörte wieder mit."""
    name, wert = STRENG[teil]
    monkeypatch.setattr(configuration, "read_private", lambda *a, **kw: {"freigabe": {"karten": "wichtig", "ja_ohne_taste": True}})
    text = ordner.schreib("de", lambda s: re.sub(rf"(?m)^{name} = .*\n", "", s).replace(f"[{teil}]", f"[{teil}]\n{name} = {str(wert).lower() if isinstance(wert, bool) else repr(wert)}", 1).replace(f"[{teil}]", kopf(teil), 1))
    k = configuration.read()
    befund = next(b for b in k.findings if b.is_loud)
    assert k[teil][name] == wert and f"[{teil}]" in befund.sentence and befund.line in range(1, len(text.splitlines()) + 1) and configuration.broken_file(include_wrong_lines=True) == "einstellungen.toml"
    assert teil != "freigabe" or configuration.card_mode(k) == "immer" and not configuration.yes_without_key(k)


def test_unter_einer_geratenen_ueberschrift_gilt_nichts_womit_er_mehr_duerfte(ordner):
    ordner.schreib("de", lambda s: re.sub(r"(?m)^(je_tag = |ja_ohne_taste = )[\w.]+", lambda m: m[1] + ("80" if m[1][3] == "t" else "true"), s).replace("[kosten]", "[koste]", 1).replace("[freigabe]", "[freigbe]", 1))
    k = configuration.read()
    assert k["kosten"]["je_tag"] == 5.0 and not configuration.yes_without_key(k) and sum(b.is_loud for b in k.findings) == 2
    assert configuration.save_value(ordner.path / "einstellungen.toml", "kosten", "je_tag", 2.5) and configuration.read()["kosten"]["je_tag"] == 2.5  # aus der App: Es steht dort, wo die alte Zeile stand
    assert (ordner.path / "einstellungen.toml").read_text(encoding="utf-8").count("je_tag = ") == 1


def test_fehlt_ein_ganzer_abschnitt_sagt_er_es_und_die_eigene_ergaenzung_lockert_nichts(ordner, monkeypatch):
    monkeypatch.setattr(configuration, "read_private", lambda *a, **kw: {"freigabe": {"karten": "wichtig", "ja_ohne_taste": True}})
    ordner.schreib("de", lambda s: s[:s.index("[freigabe]")] + s[s.index("[schwarm]"):])
    k, gesagt = configuration.read(), []
    assert configuration.card_mode(k) == "immer" and not configuration.yes_without_key(k) and k["freigabe"]["warten_s"] == 120 and [("[freigabe]" in b.sentence, b.line) for b in k.findings if b.is_loud] == [(True, 0)]
    orchestrator.Morph._say_wrong_settings(N(config=k, log=N(write=lambda *a, **kw: None), first_try=N(is_running=False), voice=N(say=gesagt.append)))
    assert len(gesagt) == 1 and "fehlt etwas" in gesagt[0] and "Zeile 0" not in gesagt[0]


def test_die_app_zeigt_die_zeile_und_wer_sie_dort_umstellt_hat_sie_geheilt(ordner):
    """Vorher liess sich eine kaputte Datei auch aus der App nicht mehr ändern."""
    from morph.app.app_feed import AppFeed
    ordner.schreib("de", lambda s: s.replace('aussehen = "dunkel"', "aussehen = Hell Dunkel", 1))
    k, raus = configuration.read(), []
    d = N(config=k, figure=N(last="idle", stopped_until=0, loading=False, asleep=False), is_busy=lambda: False, ear=None, approval_card=N(open=False), log=N(write=lambda *a, **kw: None), voice=N(identifier=lambda: ""), tools=None, stage=N(send=lambda n: None))
    fa = AppFeed(d, lambda art, daten: raus.append((art, daten)))
    assert (lage := fa.status())["datei"] == "einstellungen.toml" and re.search(r"Zeile \d+: .*gilt \"dunkel\"", lage["hinweis"])
    assert configuration.save_value(ordner.path / "einstellungen.toml", "buehne", "aussehen", "hell") and configuration.read().findings == [] and configuration.appearance(configuration.read()) == "hell"
    ordner.schreib("de", lambda s: s.replace('aussehen = "dunkel"', "aussehen = Hell Dunkel", 1))
    assert configuration.save_value(ordner.path / "einstellungen.toml", "mund", "an", False) and not configuration.read()["mund"]["an"] and len(configuration.read().findings) == 1  # eine andere Zeile: Die kaputte bleibt, wie sie war


def test_auch_die_hilfe_bleibt_in_seiner_sprache(ordner, capsys):
    ordner.schreib("en", lambda s: s + "\n[gehirn]\n")
    with pytest.raises(SystemExit):
        haupt.main(["--help"])
    assert "usage" in (aus := capsys.readouterr().out).lower() and "zeigt" not in aus and texts.current_language() == "en"


def test_was_noch_zu_lesen_ist_gilt(ordner):
    text = ordner.schreib("en", lambda s: s.replace('sprache = "en"', 'sprache = "en"\nkaputt = = 3', 1) + "\n[gehirn]\nmodell = \"spaeter\"\n")
    werte = configuration.read_leniently()
    assert werte["ohr"]["sprache"] == "en" and werte["ohr"]["immer_zuhoeren"] is True and "kaputt" not in werte["ohr"]
    assert werte["gehirn"]["modell"] != "spaeter" and f'modell = "{werte["gehirn"]["modell"]}"' in text  # der erste Abschnitt gilt


@pytest.mark.parametrize("vorgabe, fehlt", [("en", "This file is missing."), ("de", "Diese Datei fehlt.")])
def test_nennt_die_datei_keine_sprache_gilt_die_mitgelieferte(ordner, capsys, monkeypatch, vorgabe, fehlt):
    """Vorher: In der öffentlichen Fassung, die auf Englisch steht, kam gerade dann ein deutscher Satz, wenn die Datei fehlte oder leer war."""
    monkeypatch.setattr(configuration, "DEFAULT_LANGUAGE", vorgabe)
    assert haupt.main(["start"]) == 13 and fehlt in capsys.readouterr().out and texts.current_language() == vorgabe
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: True)
    for text in ("", "hallo", 'sprache = "en', "[ohr]\nsprache = = 3\n"):
        (ordner.path / "einstellungen.toml").write_text(text, encoding="utf-8")
        gemeint = "en" if '"en' in text else vorgabe
        haupt.main(["start"])
        assert ("toml, line " if gemeint == "en" else "toml, Zeile ") in capsys.readouterr().out and texts.current_language() == gemeint == configuration.language(k := configuration.read()) and k["kosten"]["je_tag"] == 5.0, text


@pytest.mark.parametrize("sprache, wort", [("en", "line"), ("de", "Zeile")])
def test_auch_wenn_der_fehler_in_der_sprachzeile_steht_ist_klar_welche_gemeint_war(ordner, capsys, monkeypatch, sprache, wort):
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: True)
    monkeypatch.setattr(configuration, "DEFAULT_LANGUAGE", "de" if sprache == "en" else "en")
    datei = ordner.path / "einstellungen.toml"
    for neu in (f"sprache = {sprache}", f'sprache = "{sprache}', f"sprache = '{sprache}\"", f'sprache = "{sprache}" oder'):
        text = ordner.schreib(sprache, lambda s: re.sub(r'(?m)^sprache = "\w+"', neu, s))
        datei.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))  # wie unter Windows gespeichert
        haupt.main(["start"])
        assert f"einstellungen.toml, {wort} {zeile_von(text, 'sprache')}: " in capsys.readouterr().out and configuration.language(configuration.read()) == sprache, neu
    datei.write_bytes(ordner.schreib(sprache).encode("utf-16"))  # "Unicode" heisst das in manchem Editor
    haupt.main(["start"])
    assert f"einstellungen.toml, {wort} 1: " in (aus := capsys.readouterr().out) and "UTF-8" in aus and configuration.read_leniently()["gehirn"]["modell"]


def test_eine_kaputte_oder_fehlende_datei_beim_namen(ordner, capsys, monkeypatch):
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: True)
    ordner.schreib()
    (ordner.path / "einstellungen.toml").write_bytes(ordner.schreib().encode("utf-8") + "\n# für später\n".encode("latin-1"))
    haupt.main(["start"])
    assert re.search(r"einstellungen\.toml, line \d+: .*UTF-8", capsys.readouterr().out) and not any(b.is_loud for b in configuration.read().findings)  # alles liess sich lesen: Er redet nicht davon
    (ordner.path / "einstellungen.toml").write_text("\ufeff" + ordner.schreib(), encoding="utf-8")  # drei unsichtbare Zeichen eines Editors sind kein Fehler
    assert configuration.broken_file() == "" and configuration.save_value(ordner.path / "einstellungen.toml", "mund", "an", False) and configuration.read(ordner.path)["mund"]["an"] is False
    regeln = ordner.path / "regeln.toml"
    regeln.write_text(regeln.read_text(encoding="utf-8").replace("gesperrte_seiten = [", "gesperrte_seiten = []\nalt = [", 1), encoding="utf-8")
    assert haupt.main(["start"]) == 13 and "regeln.toml: These lists are missing or empty: gesperrte_seiten" in capsys.readouterr().out and configuration.broken_file() == "regeln.toml"
    regeln.rename(ordner.path / "weg.toml")
    assert haupt.main(["start"]) == 13 and "regeln.toml: This file is missing." in capsys.readouterr().out


# -- Die Spracherkennung lädt nicht ----------------------------------------------------------------------------------------------------------------------------------
def windows_fehler(nummer, text=""):
    e = OSError(text)
    e.winerror = nummer
    return e


@pytest.mark.parametrize("fehler, warum", [
    (ImportError("DLL load failed while importing _ext: The specified module could not be found."), "laufzeit"), (windows_fehler(126), "laufzeit"), (windows_fehler(1114), "laufzeit"),
    (FileNotFoundError("Could not find module 'ctranslate2.dll' (or one of its dependencies). Try using the full path with constructor syntax."), "laufzeit"),
    (ModuleNotFoundError("No module named 'faster_whisper'", name="faster_whisper"), "paket"),
    (ConnectionError("kein Netz"), ""), (OSError(28, "No space left on device"), ""), (windows_fehler(10060), ""), (RuntimeError("CUDA"), "")])
def test_woran_die_spracherkennung_scheitert(fehler, warum):
    assert hearing.why_not_loading(fehler) == warum


@pytest.mark.parametrize("sprache", ["en", "de"])
@pytest.mark.parametrize("fehler, da, sagt", [(ImportError("DLL load failed"), False, "vc_redist.x64.exe"), (windows_fehler(126), True, "vc_redist.x64.exe"),
                                              (ModuleNotFoundError("No module named 'av'", name="av"), True, "(av)"), (ConnectionError("kein Netz"), False, "Internet|internet")])
def test_er_gibt_nie_dem_internet_die_schuld_wenn_ein_paket_nicht_laedt(monkeypatch, sprache, fehler, da, sagt):
    """Vorher: "The speech model could not be downloaded (ImportError). Is the internet working?" """
    texts.set_language(sprache)

    def laden(*a, **kw):
        raise fehler
    monkeypatch.setattr(hearing, "load_recogniser", laden)
    monkeypatch.setattr(hearing, "model_is_here", lambda modell: da)
    gesagt = []

    def aufgeben(reason, short):
        gesagt.append((reason, short))
        raise SystemExit(exit_codes.EXIT_REASON)
    d = N(config=configuration.Config({"ohr": {"modell": "small", "sprache": sprache}}), figure=N(loading=False), typed_only=False, _try_step=lambda *a: None, report_screen=None, bubble=lambda *a, **kw: None, watch_keys=lambda: None,
          chat=N(start_service=None), introduction=N(at_startup=None), first_try=N(at_startup=None, loading_started=None, wants_retry=lambda: False), read_console=lambda: None, prepare_sentences=lambda: None, log=N(write=lambda *a, **kw: None), _give_up=aufgeben)
    d._hears_without_card = lambda reason: None
    d._load_speech_recognition = lambda: orchestrator.Morph._load_speech_recognition(d)
    try:
        with pytest.raises(SystemExit) as ende:
            orchestrator.Morph.run(d)
    finally:
        texts.set_language("de")
    (grund, kurz), = gesagt
    assert ende.value.code == 13 and re.search(sagt, grund) and ("nternet" in grund) == isinstance(fehler, ConnectionError) and kurz and len(grund) < 245
