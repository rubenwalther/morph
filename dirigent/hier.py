""""Was kannst du hier?": drei Dinge, die zum Fenster vorn und zu dem passen, was er schon gelernt hat, sofort und ohne Claude.

Je Programmart steht in texte.py eine Zeile mit drei Sätzen, die man so sagen kann ("hier.word"). Kennt er einen Ablauf für dieses Programm oder die
Unterlagen, die gerade offen sind, kommen die zuerst. Für ein Programm, das hier nicht steht, antwortet Claude mit dem Bild.
"""
from __future__ import annotations

import re

from .texte import TEXTE, T

# Programmart, Programme, Titel (im Browser), Wörter, an denen ein gelernter Ablauf erkennt, dass er hierher gehört. Der erste Treffer gilt
_BROWSER = r"^(?:chrome|brave|msedge|firefox|opera|vivaldi|arc)\.exe$"
ARTEN = tuple((art, re.compile(prozess, re.I) if prozess else None, re.compile(titel, re.I) if titel else None, woran) for art, prozess, titel, woran in (
    ("mail", r"^(?:outlook|olk|thunderbird|hxoutlook)\.exe$", "", ("mail", "outlook", "gmail", "posteingang")),
    ("mail", _BROWSER, r"gmail|posteingang|\binbox\b|outlook", ("mail", "outlook", "gmail", "posteingang")),
    ("video", _BROWSER, r"youtube", ("youtube", "video")),
    ("chat", r"^(?:slack|discord|whatsapp(?:\.root|desktop)?|telegram|signal|ms-teams|teams|messenger)\.exe$", "", ("slack", "discord", "whatsapp", "teams", "telegram", "signal", "chat")),
    ("chat", _BROWSER, r"\b(?:slack|discord|whatsapp|messenger)\b", ("slack", "discord", "whatsapp", "chat")),
    ("pdf", r"^(?:acrobat|acrord32|sumatrapdf|foxitpdfreader|okular)\.exe$", "", ("pdf", "acrobat")),
    ("pdf", _BROWSER, r"\.pdf\b", ("pdf",)),
    ("word", r"^winword\.exe$", "", ("word",)), ("word", _BROWSER, r"google (?:docs|dokumente)", ("word", "docs", "dokument")),
    ("excel", r"^excel\.exe$", "", ("excel", "tabelle")), ("excel", _BROWSER, r"google (?:sheets|tabellen)", ("excel", "tabelle", "sheets")),
    ("powerpoint", r"^powerpnt\.exe$", "", ("powerpoint", "folie", "folien")), ("powerpoint", _BROWSER, r"google (?:slides|präsentationen)", ("powerpoint", "folie", "folien", "slides")),
    ("explorer", r"^explorer\.exe$", r"\S", ("explorer", "ordner", "datei", "dateien")),
    ("terminal", r"^(?:windowsterminal|powershell|pwsh|cmd|wezterm-gui|alacritty)\.exe$", "", ("terminal", "powershell")),
    ("code", r"^(?:code(?: - insiders)?|cursor|idea64|pycharm64|clion64|webstorm64|devenv|sublime_text|notepad\+\+|eclipse|rstudio)\.exe$", "", ("code", "git", "commit")),
    ("musik", r"^spotify\.exe$", "", ("spotify", "musik")), ("musik", _BROWSER, r"\bspotify\b", ("spotify", "musik")),
    ("paint", r"^(?:mspaint|paintstudio\.view)\.exe$", "", ("paint",)),
    ("einstellungen", r"^(?:systemsettings|applicationframehost)\.exe$", r"^(?:einstellungen|settings)$", ("einstellungen",)),
    ("notiz", r"^(?:onenote|onenotem|notepad|obsidian|notion)\.exe$", "", ("onenote", "notiz", "notizen", "obsidian", "notion")),
    ("browser", _BROWSER, "", ("chrome", "browser", "webseite")),
))


def art(prozess: str, titel: str) -> tuple[str, tuple[str, ...]]:
    """(Programmart, Wörter) oder ("", ())."""
    return next(((a, woran) for a, p, t, woran in ARTEN if (p is None or p.search(prozess)) and (t is None or t.search(titel))), ("", ()))


def saetze(prozess: str, titel: str, ablaeufe=(), unterlagen: str = "") -> tuple[str, list[str]]:
    """(wie das Fenster heisst, höchstens drei Sätze). ablaeufe: ablaeufe.Ablaeufe.alle.values(); unterlagen: der bestätigte Ordner, der gerade offen ist."""
    a, woran = art(prozess, titel)
    if not a or f"hier.{a}" not in TEXTE:
        return "", []
    name, *fest = T(f"hier.{a}").split("|")
    eigene = []
    for x in sorted(ablaeufe, key=lambda x: -x["gelaufen"]):
        text = f"{x['name']} {x['wofuer']} {' '.join(x['schritte'])}".lower()
        if any(re.search(rf"\b{re.escape(w)}", text) for w in woran):
            eigene.append(T("hier.gelernt", name=x["titel"]))
            break
    if unterlagen:
        eigene.append(T("hier.unterlagen", name=unterlagen))
    return name, [*eigene, *fest][:3]


def satz(prozess: str, titel: str, ablaeufe=(), unterlagen: str = "") -> str:
    name, liste = saetze(prozess, titel, ablaeufe, unterlagen)
    if not liste:
        return ""
    liste = [f"«{s}»" for s in liste]
    return T("hier.satz", programm=name, liste=T("hier.oder", a=", ".join(liste[:-1]), b=liste[-1]))
