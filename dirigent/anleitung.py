"""Morph schlägt in seiner eigenen Anleitung nach (README.md und docs/), statt über sich selbst zu raten: Was kann er, wie geht es, was ist neu?

Gelesen werden nur diese mitgelieferten Dateien, sonst nichts. Die Überschriften stehen in der Beschreibung des Werkzeugs `anleitung`: Kommt in
docs/ ein Abschnitt dazu, kennt er ihn ohne weiteres Zutun.
"""
from __future__ import annotations

import functools
import re

from . import konfig

SEITEN = ("README.md", *(f"docs/{n}.md" for n in ("usage", "safety", "known-limits", "configuration", "voices-and-languages", "claude", "swarm", "video-mode", "speed", "privacy", "installation", "changelog")))
WO = konfig.WURZEL
HOECHSTENS = 12000  # Zeichen je Abschnitt


@functools.lru_cache(maxsize=1)
def abschnitte() -> dict[str, str]:
    """Überschrift → Text. Gleiche Überschriften auf zwei Seiten bekommen den Namen der Seite dazu."""
    aus: dict[str, str] = {}
    for seite in SEITEN:
        try:
            text = (WO / seite).read_text(encoding="utf-8")
        except OSError:  # eine Seite fehlt: dann eben ohne sie
            continue
        titel = (re.findall(r"^# (.+)$", text, re.M) or [seite])[0]
        teile = re.split(r"^## (.+)$" if "changelog" not in seite else r"(?!)()", re.sub(r"```mermaid.*?```|</?(?:img|details|summary|br|p|a|div|picture|source|sub|sup|kbd)\b[^>\n]*>|!\[[^\]]*\]\([^)]*\)|^\[Back to[^\n]*$", "", text, flags=re.S | re.M), flags=re.M)
        for kopf, rumpf in zip([titel, *teile[1::2]], [re.sub(r"^# .+$", "", teile[0], count=1, flags=re.M), *teile[2::2]]):
            if len(rumpf.strip()) > 40:
                aus[kopf if kopf not in aus else f"{kopf} ({titel})"] = re.sub(r"\n{3,}", "\n\n", rumpf.strip())[:HOECHSTENS]
    return aus


def version_satz() -> str:
    """Seine ganze Nummer und was darin neu ist. Der Satz dazu gehört genau zu einer Nummer: Fehlt er, sagt er, wo es steht, statt Altes als neu auszugeben."""
    from . import __version__ as nr
    from .texte import TEXTE, T
    neu = f"version.neu.{nr}"
    return f"{T('version.satz', nr=nr)} {T(neu if neu in TEXTE else 'version.neu.sonst')} {T('version.fragen')}"


def lies(namen: list[str]) -> str:
    alle = abschnitte()
    return "\n\n".join(f"## {n}\n{alle[n]}" for n in dict.fromkeys(namen) if n in alle)
