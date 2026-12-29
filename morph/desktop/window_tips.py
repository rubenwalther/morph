""" "Was kannst du hier?": three things that fit the window in front and what Morph has learned, at
once and without Claude.

texts.py has one line per kind of program with three sentences that can be said like this
("window_tips.word"). If Morph knows a routine for this program or the documents that are open,
those come first. For a program that is not listed here Claude answers with the image.
"""

from __future__ import annotations

import re
from typing import Any

from ..common.texts import TEXTS, T

# Kind of program, programs, title (in the browser), words by which a learned routine shows that it
# belongs here. The first match counts
_BROWSER = r"^(?:chrome|brave|msedge|firefox|opera|vivaldi|arc)\.exe$"
PROGRAM_KINDS = tuple(
    (
        kind_of,
        re.compile(process, re.I) if process else None,
        re.compile(title, re.I) if title else None,
        woran,
    )
    for kind_of, process, title, woran in (
        (
            "mail",
            r"^(?:outlook|olk|thunderbird|hxoutlook)\.exe$",
            "",
            ("mail", "outlook", "gmail", "posteingang"),
        ),
        (
            "mail",
            _BROWSER,
            r"gmail|posteingang|\binbox\b|outlook",
            ("mail", "outlook", "gmail", "posteingang"),
        ),
        ("video", _BROWSER, r"youtube", ("youtube", "video")),
        (
            "chat",
            r"^(?:slack|discord|whatsapp(?:\.root|desktop)?|telegram|signal|ms-teams|teams|"
            r"messenger)\.exe$",
            "",
            ("slack", "discord", "whatsapp", "teams", "telegram", "signal", "chat"),
        ),
        (
            "chat",
            _BROWSER,
            r"\b(?:slack|discord|whatsapp|messenger)\b",
            ("slack", "discord", "whatsapp", "chat"),
        ),
        (
            "pdf",
            r"^(?:acrobat|acrord32|sumatrapdf|foxitpdfreader|okular)\.exe$",
            "",
            ("pdf", "acrobat"),
        ),
        ("pdf", _BROWSER, r"\.pdf\b", ("pdf",)),
        ("word", r"^winword\.exe$", "", ("word",)),
        ("word", _BROWSER, r"google (?:docs|dokumente)", ("word", "docs", "dokument")),
        ("excel", r"^excel\.exe$", "", ("excel", "tabelle")),
        ("excel", _BROWSER, r"google (?:sheets|tabellen)", ("excel", "tabelle", "sheets")),
        ("powerpoint", r"^powerpnt\.exe$", "", ("powerpoint", "folie", "folien")),
        (
            "powerpoint",
            _BROWSER,
            r"google (?:slides|präsentationen)",
            ("powerpoint", "folie", "folien", "slides"),
        ),
        ("explorer", r"^explorer\.exe$", r"\S", ("explorer", "ordner", "datei", "dateien")),
        (
            "terminal",
            r"^(?:windowsterminal|powershell|pwsh|cmd|wezterm-gui|alacritty)\.exe$",
            "",
            ("terminal", "powershell"),
        ),
        (
            "code",
            r"^(?:code(?: - insiders)?|cursor|idea64|pycharm64|clion64|webstorm64|devenv|"
            r"sublime_text|notepad\+\+|eclipse|rstudio)\.exe$",
            "",
            ("code", "git", "commit"),
        ),
        ("musik", r"^spotify\.exe$", "", ("spotify", "musik")),
        ("musik", _BROWSER, r"\bspotify\b", ("spotify", "musik")),
        ("paint", r"^(?:mspaint|paintstudio\.view)\.exe$", "", ("paint",)),
        (
            "einstellungen",
            r"^(?:systemsettings|applicationframehost)\.exe$",
            r"^(?:einstellungen|settings)$",
            ("einstellungen",),
        ),
        (
            "notiz",
            r"^(?:onenote|onenotem|notepad|obsidian|notion)\.exe$",
            "",
            ("onenote", "notiz", "notizen", "obsidian", "notion"),
        ),
        ("browser", _BROWSER, "", ("chrome", "browser", "webseite")),
    )
)


def kind_of(process: str, title: str) -> tuple[str, tuple[str, ...]]:
    """(kind of program, words) or ("", ())."""
    return next(
        (
            (kind, words)
            for kind, process_pattern, title_pattern, words in PROGRAM_KINDS
            if (process_pattern is None or process_pattern.search(process))
            and (title_pattern is None or title_pattern.search(title))
        ),
        ("", ()),
    )


def tips(
    process: str, title: str, routines: Any = (), documents: str = ""
) -> tuple[str, list[str]]:
    """(what the window is called, at most three sentences).

    routines: learned_routines.LearnedRoutines.entries.values(); documents: the confirmed folder
    that is open.
    """
    kind, words = kind_of(process, title)
    if not kind or f"hier.{kind}" not in TEXTS:
        return "", []
    name, *fixed = T(f"hier.{kind}").split("|")
    own = []
    for x in sorted(routines, key=lambda x: -x["gelaufen"]):
        text = f"{x['name']} {x['wofuer']} {' '.join(x['schritte'])}".lower()
        if any(re.search(rf"\b{re.escape(word)}", text) for word in words):
            own.append(T("hier.gelernt", name=x["titel"]))
            break
    if documents:
        own.append(T("hier.unterlagen", name=documents))
    return name, [*own, *fixed][:3]


def tip_sentence(process: str, title: str, routines: Any = (), documents: str = "") -> str:
    name, sentences = tips(process, title, routines, documents)
    if not sentences:
        return ""
    sentences = [f"«{tip}»" for tip in sentences]
    return T(
        "hier.satz",
        programm=name,
        liste=T("hier.oder", a=", ".join(sentences[:-1]), b=sentences[-1]),
    )
