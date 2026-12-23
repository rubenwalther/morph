"""Morph schlägt in der eigenen Anleitung nach und kennt seine Version."""
import re

import pytest
from test_tor import at, bau

from dirigent import __version__, anleitung, hilfe, konfig, texte
from dirigent.weiche import norm
from dirigent.werkzeuge import EIGENE, NUR_DIRIGENT


def test_jeder_abschnitt_der_anleitung_steht_in_der_liste():
    alle, text = anleitung.abschnitte(), next(w for w in EIGENE if w["name"] == "anleitung")["description"]
    assert {"Persistent mode", "Workflows", "What the figure tells you", "Payment words", "Known limits", "What is new"} <= set(alle)
    assert all(k in text for k in alle) and len(text) < 3500
    for seite in anleitung.SEITEN:
        assert (anleitung.WO / seite).is_file(), seite
    assert not any("mermaid" in t or "<img" in t for t in alle.values())


def test_platzhalter_in_befehlen_bleiben_stehen():
    assert "--model <model>" in anleitung.lies(["Claude Code"])


def test_er_liest_nach_und_nennt_was_es_gibt():
    w = bau()
    gut = w.runde([at.ruf("anleitung", abschnitte=["Your documents", "Your documents", "gibt es nicht"])])[0]
    assert not gut.get("is_error") and "Your documents" in str(gut)
    schlecht = w.runde([at.ruf("anleitung", abschnitte=["../regeln.toml"])])[0]
    assert schlecht["is_error"] and "Workflows" in str(schlecht)


def test_nur_fuer_ihn_selbst_und_nur_die_eigenen_seiten():
    assert "anleitung" in NUR_DIRIGENT and anleitung.lies(["einstellungen.toml", "docs/usage.md"]) == ""


@pytest.mark.parametrize("satz", ["Welche Version bist du?", "Was ist neu?", "Was gibt es Neues bei dir?", "Was hat sich bei dir geändert?", "Was ist bei dir alles neu?", "What changed with you?", "Which version are you?", "What's new?", "What is new with you?"])
def test_fragen_nach_der_version(satz):
    assert hilfe.frage(norm(satz)) == ("version", ())


@pytest.mark.parametrize("satz", ["Was ist neu in Python?", "Was gibt es Neues in der Welt?", "Welche Version hat Chrome?", "Was hat sich im Vertrag geändert?", "Was hat sich geändert?", "What changed?", "What's new in Paris?", "Was ist neu auf der Seite?"])
def test_andere_neuigkeiten_gehen_an_claude(satz):
    assert hilfe.frage(norm(satz)) is None


def test_die_neueste_version_steht_ueberall_gleich():
    nr = __version__.split(".")[1]
    versionen = re.findall(r"^## Version (\d+)$", (anleitung.WO / "docs/changelog.md").read_text(encoding="utf-8"), re.M)
    assert versionen[0] == nr and versionen == sorted(versionen, key=int, reverse=True)
    assert f'version = "{__version__}"' in (konfig.WURZEL / "pyproject.toml").read_text(encoding="utf-8")
    assert nr in texte.T("version.satz", nr=nr)
