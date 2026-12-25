"""Startet er nicht, sagt er, woran es liegt: eine kaputte Einstellungsdatei mit Datei und Zeile, eine fehlende Laufzeit von Windows beim Namen. In der eingestellten Sprache, und für die App
ist nichts davon ein Absturz. Windows gibt es hier nicht: Welchen Fehler es dort beim Laden wirft, ist nachgestellt."""
import re
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dirigent import app, konfig, leitung, ohr, texte  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402

VORDATEI = next(p for p in (konfig.WURZEL / "werkbank" / "oeffentlich" / "einstellungen.toml", konfig.WURZEL / "einstellungen.toml") if p.is_file())


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    """Wie frisch installiert. schreib(sprache, aendern): die Einstellungen, von Hand verändert."""
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    monkeypatch.setattr(konfig.lies, "__defaults__", (tmp_path,))
    monkeypatch.setattr(leitung, "ganze_zeilen", lambda: None)
    monkeypatch.setattr(haupt, "als_admin", lambda: pytest.fail("so weit kommt er nicht"))
    (tmp_path / "regeln.toml").write_text((Path(haupt.__file__).parent.parent / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    vorlage = re.sub(r"\{\{\w+\}\}", "morph", VORDATEI.read_text(encoding="utf-8"))

    def schreib(sprache="en", aendern=lambda s: s):
        text = re.sub(r'(?m)^sprache = "\w+"', f'sprache = "{sprache}"', vorlage)
        (tmp_path / "einstellungen.toml").write_text(neu := aendern(text), encoding="utf-8")
        return neu
    yield N(pfad=tmp_path, schreib=schreib)
    texte.setze("de")


def zeile_von(text, wo): return next(nr for nr, z in enumerate(text.splitlines(), 1) if z.startswith(wo))


FAELLE = {  # was jemand von Hand falsch macht -> (in welcher Zeile, was dort steht)
    "doppelt": (lambda s: s + "\n[gehirn]\nvorausdenken = false\n", lambda s: len(s.splitlines()) - 1, {"en": "[gehirn] already exists in line {oben}", "de": "[gehirn] gibt es schon in Zeile {oben}"}),
    "zweimal": (lambda s: s.replace("vorwaermen = true", "vorausdenken = false", 1), lambda s: 15, {"en": "already further up", "de": "steht im selben Abschnitt schon weiter oben"}),
    "tippfehler": (lambda s: s.replace("vorausdenken = true", "vorausdenken = flase", 1), lambda s: zeile_von(s, "vorausdenken"), {"en": "can't be read", "de": "lässt sich nicht lesen"}),
    "zeile_fehlt": (lambda s: re.sub(r"(?m)^max_runden.*\n", "", s), lambda s: zeile_von(s, "[gehirn]"), {"en": "max_runden is missing in the section [gehirn]. It has to be a whole number.", "de": "Im Abschnitt [gehirn] fehlt max_runden. Dort gehört eine ganze Zahl hin."}),
    "falscher_wert": (lambda s: re.sub(r"(?m)^max_runden = \d+", 'max_runden = "viele"', s), lambda s: zeile_von(s, "max_runden"), {"en": "has to be a whole number", "de": "gehört eine ganze Zahl hin"}),
    "kostet_nichts": (lambda s: re.sub(r"(?m)^je_tag = [\d.]+", "je_tag = 0", s), lambda s: zeile_von(s, "je_tag"), {"en": "has to be a number above 0", "de": "muss eine Zahl über 0 sein"}),
}


@pytest.mark.parametrize("sprache", ["en", "de"])
@pytest.mark.parametrize("fall", FAELLE)
def test_eine_kaputte_einstellung_nennt_datei_und_zeile(ordner, capsys, fall, sprache):
    """Vorher: "Einstellungen: Cannot declare ('gehirn',) twice (at line 156, column 8)", auf Deutsch auch bei sprache = "en", ohne Datei, und die App hielt es für einen Absturz."""
    aendern, wo, sagt = FAELLE[fall]
    text = ordner.schreib(sprache, aendern)
    if fall == "zweimal":
        wo = lambda s: [nr for nr, z in enumerate(s.splitlines(), 1) if z.startswith("vorausdenken")][1]  # noqa: E731
    code = haupt.haupt(["start"])
    aus = capsys.readouterr().out.strip()
    vorn = {"en": "Settings: einstellungen.toml, line {}: ", "de": "Einstellungen: einstellungen.toml, Zeile {}: "}[sprache].format(wo(text))
    assert aus.startswith(vorn) and sagt[sprache].format(oben=zeile_von(text, "[gehirn]")) in aus and "{" not in aus and len(aus) < 250  # so viel hebt die App vom letzten Fehler auf
    assert app.klasse(aus) == "fehler" and app.beendet_wie(code) == "grund" and app.nach_ende(code, False, 0) == "aus"  # kein Neustart, kein "abgestürzt"
    assert konfig.kaputt() == "einstellungen.toml"


def test_auch_die_hilfe_bleibt_in_seiner_sprache(ordner, capsys):
    ordner.schreib("en", lambda s: s + "\n[gehirn]\n")
    with pytest.raises(SystemExit):
        haupt.haupt(["--help"])
    assert "usage" in (aus := capsys.readouterr().out).lower() and "zeigt" not in aus and texte.sprache() == "en"


def test_was_noch_zu_lesen_ist_gilt(ordner):
    text = ordner.schreib("en", lambda s: s.replace('sprache = "en"', 'sprache = "en"\nkaputt = = 3', 1) + "\n[gehirn]\nmodell = \"spaeter\"\n")
    werte = konfig.lies_nachsichtig()
    assert werte["ohr"]["sprache"] == "en" and werte["ohr"]["immer_zuhoeren"] is True and "kaputt" not in werte["ohr"]
    assert werte["gehirn"]["modell"] != "spaeter" and f'modell = "{werte["gehirn"]["modell"]}"' in text  # der erste Abschnitt gilt


@pytest.mark.parametrize("vorgabe, fehlt", [("en", "This file is missing."), ("de", "Diese Datei fehlt.")])
def test_nennt_die_datei_keine_sprache_gilt_die_mitgelieferte(ordner, capsys, monkeypatch, vorgabe, fehlt):
    """Vorher: In der öffentlichen Fassung, die auf Englisch steht, kam gerade dann ein deutscher Satz, wenn die Datei fehlte oder leer war."""
    monkeypatch.setattr(konfig, "VORGABE_SPRACHE", vorgabe)
    assert haupt.haupt(["start"]) == 13 and fehlt in capsys.readouterr().out and texte.sprache() == vorgabe
    for text in ("", "hallo", 'sprache = "en', "[ohr]\nsprache = = 3\n"):
        (ordner.pfad / "einstellungen.toml").write_text(text, encoding="utf-8")
        gemeint = "en" if '"en' in text else vorgabe
        assert haupt.haupt(["start"]) == 13 and ("Settings: " if gemeint == "en" else "Einstellungen: ") in capsys.readouterr().out and texte.sprache() == gemeint, text


@pytest.mark.parametrize("sprache, wort", [("en", "line"), ("de", "Zeile")])
def test_auch_wenn_der_fehler_in_der_sprachzeile_steht_ist_klar_welche_gemeint_war(ordner, capsys, monkeypatch, sprache, wort):
    monkeypatch.setattr(konfig, "VORGABE_SPRACHE", "de" if sprache == "en" else "en")
    datei = ordner.pfad / "einstellungen.toml"
    for neu in (f"sprache = {sprache}", f'sprache = "{sprache}', f"sprache = '{sprache}\"", f'sprache = "{sprache}" oder'):
        text = ordner.schreib(sprache, lambda s: re.sub(r'(?m)^sprache = "\w+"', neu, s))
        datei.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))  # wie unter Windows gespeichert
        assert haupt.haupt(["start"]) == 13 and f"einstellungen.toml, {wort} {zeile_von(text, 'sprache')}: " in capsys.readouterr().out, neu
    datei.write_bytes(ordner.schreib(sprache).encode("utf-16"))  # "Unicode" heisst das in manchem Editor
    assert haupt.haupt(["start"]) == 13 and f"einstellungen.toml, {wort} 1: " in (aus := capsys.readouterr().out) and "UTF-8" in aus and konfig.lies_nachsichtig()["gehirn"]["modell"]


def test_eine_kaputte_oder_fehlende_datei_beim_namen(ordner, capsys):
    ordner.schreib()
    (ordner.pfad / "einstellungen.toml").write_bytes(ordner.schreib().encode("utf-8").replace("für".encode("utf-8"), "für".encode("latin-1"), 1))
    assert haupt.haupt(["start"]) == 13 and re.search(r"einstellungen\.toml, line \d+: .*UTF-8", capsys.readouterr().out)
    (ordner.pfad / "einstellungen.toml").write_text("\ufeff" + ordner.schreib(), encoding="utf-8")  # drei unsichtbare Zeichen eines Editors sind kein Fehler
    assert konfig.kaputt() == "" and konfig.merke(ordner.pfad / "einstellungen.toml", "mund", "an", False) and konfig.lies(ordner.pfad)["mund"]["an"] is False
    regeln = ordner.pfad / "regeln.toml"
    regeln.write_text(regeln.read_text(encoding="utf-8").replace("gesperrte_seiten = [", "gesperrte_seiten = []\nalt = [", 1), encoding="utf-8")
    assert haupt.haupt(["start"]) == 13 and "regeln.toml: These lists are missing or empty: gesperrte_seiten" in capsys.readouterr().out and konfig.kaputt() == "regeln.toml"
    regeln.rename(ordner.pfad / "weg.toml")
    assert haupt.haupt(["start"]) == 13 and "regeln.toml: This file is missing." in capsys.readouterr().out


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
    assert ohr.laedt_nicht(fehler) == warum


@pytest.mark.parametrize("sprache", ["en", "de"])
@pytest.mark.parametrize("fehler, da, sagt", [(ImportError("DLL load failed"), False, "vc_redist.x64.exe"), (windows_fehler(126), True, "vc_redist.x64.exe"),
                                              (ModuleNotFoundError("No module named 'av'", name="av"), True, "(av)"), (ConnectionError("kein Netz"), False, "Internet|internet")])
def test_er_gibt_nie_dem_internet_die_schuld_wenn_ein_paket_nicht_laedt(monkeypatch, sprache, fehler, da, sagt):
    """Vorher: "The speech model could not be downloaded (ImportError). Is the internet working?" """
    texte.setze(sprache)

    def laden(*a):
        raise fehler
    monkeypatch.setattr(ohr, "lade_erkenner", laden)
    monkeypatch.setattr(ohr, "modell_da", lambda modell: da)
    gesagt = []

    def aufgeben(grund, kurz):
        gesagt.append((grund, kurz))
        raise SystemExit(haupt.EXIT_GRUND)
    d = N(k=konfig.Konfig({"ohr": {"modell": "small", "sprache": sprache}}), figur=N(laedt=False), tippen=False, _versuch=lambda *a: None, schirm_melden=None, blase=lambda *a, **kw: None, tasten=lambda: None,
          chat=N(dienst_start=None), kennenlernen=N(beim_start=None), konsole=lambda: None, saetze_vorbereiten=lambda: None, protokoll=N(schreibe=lambda *a, **kw: None), _aufgeben=aufgeben)
    try:
        with pytest.raises(SystemExit) as ende:
            haupt.Dirigent.los(d)
    finally:
        texte.setze("de")
    (grund, kurz), = gesagt
    assert ende.value.code == 13 and re.search(sagt, grund) and ("nternet" in grund) == isinstance(fehler, ConnectionError) and kurz and len(grund) < 245
