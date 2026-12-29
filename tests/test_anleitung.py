"""Morph schlägt in der eigenen Anleitung nach und kennt seine Version."""
import re
import tomllib

import pytest
from test_alltag import bau as dirigent_bauen  # noqa: F401
from test_alltag import sagen
from test_tor import at, bau

import morph
from morph import __version__
from morph.brain import own_manual
from morph.language import help_topics
from morph.common import configuration, texts
from morph.language.understanding import norm
from morph.tools.tool_list import OWN_TOOLS, ONLY_MORPH


def test_jeder_abschnitt_der_anleitung_steht_in_der_liste():
    alle, text = own_manual.sections(), next(w for w in OWN_TOOLS if w["name"] == "anleitung")["description"]
    assert {"Persistent mode", "Workflows", "What the figure tells you", "Payment words", "Known limits", "What is new"} <= set(alle)
    assert all(k in text for k in alle) and len(text) < 3500
    for seite in own_manual.PAGES:
        assert (own_manual.LOCATION / seite).is_file(), seite
    assert not any("mermaid" in t or "<img" in t for t in alle.values())


def test_platzhalter_in_befehlen_bleiben_stehen():
    assert "--model <model>" in own_manual.read(["Claude Code"])


def test_er_liest_nach_und_nennt_was_es_gibt():
    w = bau()
    gut = w.run_round([at.ruf("anleitung", abschnitte=["Your documents", "Your documents", "gibt es nicht"])])[0]
    assert not gut.get("is_error") and "Your documents" in str(gut)
    schlecht = w.run_round([at.ruf("anleitung", abschnitte=["../regeln.toml"])])[0]
    assert schlecht["is_error"] and "Workflows" in str(schlecht)


def test_nur_fuer_ihn_selbst_und_nur_die_eigenen_seiten():
    assert "anleitung" in ONLY_MORPH and own_manual.read(["einstellungen.toml", "docs/usage.md"]) == ""


@pytest.mark.parametrize("satz", ["Welche Version bist du?", "Was ist neu?", "Was gibt es Neues bei dir?", "Was hat sich bei dir geändert?", "Was ist bei dir alles neu?", "What changed with you?", "Which version are you?", "What's new?", "What is new with you?"])
def test_fragen_nach_der_version(satz):
    assert help_topics.question_about_morph(norm(satz)) == ("version", ())


@pytest.mark.parametrize("satz", ["Was ist neu in Python?", "Was gibt es Neues in der Welt?", "Welche Version hat Chrome?", "Was hat sich im Vertrag geändert?", "Was hat sich geändert?", "What changed?", "What's new in Paris?", "Was ist neu auf der Seite?"])
def test_andere_neuigkeiten_gehen_an_claude(satz):
    assert help_topics.question_about_morph(norm(satz)) is None


# -- Seine Nummer -------------------------------------------------------------------------------------------------------------------------------------------------
def stand(name: str) -> str:
    """Eine Datei, die im eigenen Repo als Vorlage in werkbank/oeffentlich/ liegt und in der öffentlichen Fassung am Ort selbst."""
    return next(p for p in (configuration.ROOT / "werkbank" / "oeffentlich" / name, configuration.ROOT / name) if p.is_file()).read_text(encoding="utf-8")


def test_dieselbe_nummer_steht_ueberall():
    stellen = {"pyproject.toml": tomllib.loads((configuration.ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"],
               "uv.lock": next(p["version"] for p in tomllib.loads(stand("uv.lock"))["package"] if p["name"] == "morph"),
               "docs/changelog.md": re.search(r"(?m)^## Version (\S+)$", stand("docs/changelog.md"))[1],
               "Handbuch": re.search(r"(?m)^## Version (\S+)$", (own_manual.LOCATION / "docs/changelog.md").read_text(encoding="utf-8"))[1]}
    assert stellen == dict.fromkeys(stellen, __version__)


def test_im_changelog_folgt_auf_die_neuste_nie_eine_hoehere():
    """Bis 0.9.1 stand dort 9.1: Eine 1.0 sähe daneben aus wie ein Rückschritt. Die Fassungen 1 bis 8 hiessen immer so, sie stehen am Schluss."""
    alle = re.findall(r"(?m)^## Versions? ([\d.]+)", stand("docs/changelog.md"))
    neu, alt = [n for n in alle if "." in n], [n for n in alle if "." not in n]
    assert alle == neu + alt and all(n.count(".") in (2, 3) for n in neu) and int(alt[0]) <= 8
    assert neu == sorted(neu, key=lambda n: tuple(map(int, n.split("."))), reverse=True) and alt == sorted(alt, key=int, reverse=True)


@pytest.mark.parametrize("nr", [__version__, "0.9.2", "1.0.0", "1.0.1"])
def test_er_nennt_seine_ganze_nummer_und_nie_neues_einer_anderen(dirigent_bauen, monkeypatch, nr):
    """In 1.0 hätte er "Ich bin Version 0" gesagt, und in jeder Fassung, was in der neunten neu war."""
    monkeypatch.setattr(morph, "__version__", nr)
    d = sagen(dirigent_bauen(), "Welche Version bist du?")
    satz = d.voice.said[-1]
    assert satz.startswith(f"Ich bin Version {nr}. ") and "{" not in satz and not d.claude.auftraege
    fremd = [texts.T(k) for k in texts.TEXTS if k.startswith("version.neu.") and k not in ("version.neu.sonst", f"version.neu.{nr}")]
    assert not any(t in satz for t in fremd) and (nr != __version__ or texts.T(f"version.neu.{nr}") in satz)


def test_zu_dieser_fassung_steht_da_was_neu_ist():
    """Rot nach einer neuen Nummer? In texts.py einen Satz "version.neu.<Nummer>" schreiben, in einfachen Worten, und in texts_informal.py, wo er anredet."""
    assert f"version.neu.{__version__}" in texts.TEXTS
