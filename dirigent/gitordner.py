"""Startet git in diesem Ordner schon beim blossen Nachsehen (git status, git log, git diff) ein Programm, das der Ordner selbst mitbringt?

Ein Klon bringt keine Einstellung mit, ein entpacktes Archiv die ganze: .git/config, .git/hooks. Gesucht wird darum nicht, was böse ist, sondern ob alles bekannt und harmlos ist: Jede Zeile muss genau so
aussehen, wie git sie selbst schreibt, und auf der Liste stehen. Was hier niemand kennt, was sich nicht lesen lässt und was es nicht gibt, heisst ja. Reine Logik; es sieht nur nach, führt nichts aus und geht
nie auf einen anderen Rechner.
"""
from __future__ import annotations

import os
import re

BYTES_MAX, TIEFE_MAX, UNTER_MAX = 1_000_000, 4, 200
_ABSCHNITT = re.compile(r"[ \t]*\[([A-Za-z0-9-]+)(?:\.([^\]\[\"\\\s]+)|[ \t]+\"((?:[^\"\\\[\]]|\\[\"\\])*)\")?\][ \t]*")
_ZEILE = re.compile(r"[ \t]*([A-Za-z][A-Za-z0-9-]*)[ \t]*(?:=[ \t]*(.*?))?[ \t]*")
_JA_NEIN = re.compile(r"(?:true|false|yes|no|on|off|0|1)?", re.I)
_ALLES = re.compile(r".*", re.S)
_BLAETTERN = re.compile(r"(?:cat|less(?: -[FRXSKM]+)*)?")
# Abschnitte, aus denen git beim Nachsehen nie ein Programm nimmt: Namen, Adressen, Farben, und was erst beim Holen, Schicken, Festhalten oder Zusammenführen zählt (dann ist es ein anderer Befehl, und der fragt)
_GANZ = frozenset("advice alias am apply blame branch color column commit credential difftool feature fetch gc github gitflow gui help http i18n init maintenance mergetool notes pack pull push rebase rerere "
                  "safe stash status submodule tag url user versionsort vscode".split())
# Sonst zählt der einzelne Eintrag und, wo er ein Programm nennen könnte, auch sein Wert
_EINZELN = {
    "core": dict.fromkeys("repositoryformatversion filemode bare logallrefupdates symlinks ignorecase precomposeunicode autocrlf eol safecrlf longpaths quotepath hidedotfiles preloadindex fscache untrackedcache compression "
                          "bigfilethreshold abbrev sharedrepository trustctime checkstat protecthfs protectntfs whitespace commentchar worktree excludesfile attributesfile sparsecheckout sparsecheckoutcone multipackindex "
                          "commitgraph splitindex editor sshcommand loosecompression".split(), _ALLES) | {"fsmonitor": _JA_NEIN, "pager": _BLAETTERN, "hookspath": re.compile(r"[^%]*")},
    "diff": dict.fromkeys("algorithm renames renamelimit colormoved colormovedws mnemonicprefix noprefix context interhunkcontext tool guitool wserrorhighlight ignoresubmodules statgraphwidth indentheuristic relative "
                          "dirstat suppressblankempty wordregex xfuncname funcname binary cachetextconv".split(), _ALLES) | {"submodule": re.compile("short|log")},
    "extensions": dict.fromkeys("worktreeconfig objectformat refstorage compatobjectformat relativeworktrees noop preciousobjects".split(), _ALLES),
    "filter": {"clean": re.compile(r"git-lfs clean -- %f"), "smudge": re.compile(r"git-lfs smudge (?:--skip )?-- %f"), "process": re.compile(r"git-lfs filter-process(?: --skip)?"), "required": _JA_NEIN},
    "format": dict.fromkeys("pretty signoff numbered".split(), _ALLES), "gpg": {"format": _ALLES}, "index": dict.fromkeys("version threads sparse skiphash recordendofindexentries recordoffsettable".split(), _ALLES),
    "lfs": dict.fromkeys("repositoryformatversion access locksverify url pushurl fetchinclude fetchexclude concurrenttransfers activitytimeout".split(), _ALLES),
    "log": dict.fromkeys("date abbrevcommit decorate follow graphcolors mailmap showroot".split(), _ALLES),
    "merge": dict.fromkeys("ff conflictstyle renamelimit renames log stat autostash tool guitool verbosity branchdesc name driver recursive".split(), _ALLES),  # ein eigener Treiber läuft erst beim Zusammenführen
    "pager": {}, "protocol": {"version": _ALLES}, "remote": dict.fromkeys("url fetch pushurl push tagopt prune prunetags mirror gh-resolved skipfetchall skipdefaultupdate followremotehead pushdefault".split(), _ALLES)}


def startet_mehr(ordner: str, shell: str = "") -> bool:
    """ordner: so, wie er in der Eingabezeile steht; shell: wie in befehle.Zeile."""
    if os.name == "nt" and shell == "bash":  # WSL oder ein anderer Rechner: Von dort sieht er nur die Laufwerke dieses PCs, und "~" ist dort ein anderer Ordner als hier
        m = re.match(r"(?:/mnt)?/([a-z])(?=/|$)", ordner)
        ordner = f"{m[1]}:{ordner[m.end():] or '/'}" if m else ""
    ordner = os.path.expanduser(ordner)
    try:
        if not os.path.isabs(ordner) or _fern(ordner) or not os.path.isdir(ordner) or _fern(hier := os.path.realpath(ordner)):
            return True
        while True:  # bis ganz nach oben: Ist ein .git kaputt, nimmt git das nächste darüber
            for git in (os.path.join(hier, ".git"), hier):
                if os.path.lexists(git) and (git != hier or all(os.path.exists(os.path.join(hier, n)) for n in ("HEAD", "objects", "refs"))) and not _harmlos(hier, git, 0, []):
                    return True
            if (oben := os.path.dirname(hier)) == hier:
                return False
            hier = oben
    except (OSError, ValueError, IndexError):
        return True


def _harmlos(hier: str, git: str, tiefe: int, gesehen: list[str]) -> bool:
    """hier: der Ordner mit den Dateien; git: sein .git, ein Ordner oder eine Datei, in der steht, wo er liegt (ein zweiter Arbeitsbaum, ein Unterprojekt)."""
    if tiefe > TIEFE_MAX or len(gesehen) > UNTER_MAX:
        return False
    if os.path.isfile(git):
        vorn, _, wo = _text(git).partition(":")
        git = os.path.normpath(os.path.join(hier, wo.strip()))
        if vorn != "gitdir" or _fern(wo.strip()):
            return False
    if (echt := os.path.realpath(git)) in gesehen:
        return True
    gesehen.append(echt)
    orte = [git]
    if os.path.isfile(haupt := os.path.join(git, "commondir")):
        if _fern(wo := _text(haupt).strip()):
            return False
        orte.append(os.path.normpath(os.path.join(git, wo)))
    if any(_fern(z) for o in orte if os.path.isfile(p := os.path.join(o, "objects", "info", "alternates")) for z in _text(p).split("\n")):  # dort läse git gleich mit
        return False
    haken, sha = [os.path.join(o, "hooks") for o in orte], 20
    for o, n in ((o, n) for o in orte for n in ("config", "config.worktree") if os.path.lexists(os.path.join(o, n))):
        for art, was, wert in _eintraege(_text(os.path.join(o, n))):
            if not _bekannt(art, was, wert):
                return False
            if (art, was) == ("core", "worktree") and os.path.realpath(os.path.join(o, wert)) != os.path.realpath(hier):
                return False  # dann gälten die Dateien und Unterprojekte von anderswo
            if (art, was) == ("core", "hookspath"):
                haken.append(os.path.join(hier, os.path.expanduser(wert)))
            if (art, was, wert.lower()) == ("extensions", "objectformat", "sha256"):
                sha = 32
    if any(os.path.lexists(os.path.join(h, n)) for h in haken for n in ("post-index-change", "post-index-change.exe")):  # der einzige Haken, der beim Nachsehen läuft
        return False
    unter = [os.path.join(hier, *u.split("/")) for u in unterprojekte(git, sha)]  # in die geht "git status" auch hinein, und dort gilt deren eigene Einstellung
    return all(_harmlos(u, os.path.join(u, ".git"), tiefe + 1, gesehen) for u in unter if os.path.lexists(os.path.join(u, ".git")))


def _fern(wert: str) -> bool:
    """Schon das Nachsehen dort meldete diesen PC bei einem fremden Rechner an."""
    return bool(re.match(r"[\"' ]*[\\/]{2}", wert))


def _text(datei: str) -> str:
    """Die ganze Datei, sonst ein Fehler: Was hinter dem Gelesenen steht, liest git auch."""
    with open(datei, "rb") as f:
        roh = f.read(BYTES_MAX + 1)
    if len(roh) > BYTES_MAX or b"\0" in roh:
        raise ValueError("zu gross oder kein Text")
    return roh.decode("utf-8", errors="replace")


def _eintraege(text: str):
    """(Abschnitt, Eintrag, Wert) für jede Zeile. Eine Form, die git nicht selbst schreibt (zwei Dinge auf einer Zeile, ein Umbruch mit "\\", ein Zeichen am Anfang, das man nicht sieht), ist ein Fehler: Dort läse
    git vielleicht etwas anderes als wir."""
    art = ""
    for zeile in text.split("\n"):
        zeile = zeile.removesuffix("\r")
        if not zeile.strip(" \t") or zeile.lstrip(" \t")[0] in "#;":
            continue
        if m := _ABSCHNITT.fullmatch(zeile):
            art = m[1].lower()
            if art == "filter" and (m[2] or m[3] or "").lower() != "lfs":
                raise ValueError("ein Filter, den hier niemand kennt")
            continue
        if not art or (m := _ZEILE.fullmatch(zeile)) is None or (wert := m[2] or "").endswith("\\"):
            raise ValueError("so schreibt git keine Zeile")
        yield art, m[1].lower(), wert[1:-1] if re.fullmatch(r'"[^"\\]*"', wert) else wert


def _bekannt(art: str, was: str, wert: str) -> bool:
    if art == "pager":  # "pager.log = false" schaltet das Blättern ab, alles andere ist ein Programm
        return bool(_JA_NEIN.fullmatch(wert))
    muster = _ALLES if art in _GANZ else _EINZELN.get(art, {}).get(was)
    return muster is not None and bool(muster.fullmatch(wert)) and not _fern(wert)


def unterprojekte(git: str, sha: int = 20) -> list[str]:
    """Die Pfade der Unterprojekte (Submodule), wie sie im Verzeichnis der Dateien von git stehen (.git/index und was davon ausgelagert ist)."""
    aus = []
    for name in sorted(n for n in os.listdir(git) if n == "index" or n.startswith("sharedindex.")):
        with open(os.path.join(git, name), "rb") as f:
            roh = f.read()
        if b"\0\0\xe0\0" in roh:  # so steht dort ein Unterprojekt (160000). Die meisten haben keines, dann liest er nicht jeden Eintrag
            aus += _index(roh, sha)
    return aus


def _index(roh: bytes, sha: int) -> list[str]:
    fassung, anzahl = int.from_bytes(roh[4:8], "big"), int.from_bytes(roh[8:12], "big")
    aus, ort, pfad = [], 12, b""
    if roh[:4] != b"DIRC" or fassung not in (2, 3, 4):
        raise ValueError("ein Verzeichnis, das er nicht kennt")
    for _ in range(anzahl):
        anfang, art, ort = ort, roh[ort + 24:ort + 28], ort + 42 + sha
        if fassung > 2 and roh[ort - 2:ort - 1] and roh[ort - 2] & 0x40:
            ort += 2
        if fassung == 4:  # nur, was anders ist als beim Eintrag davor
            weg, ort = _zahl(roh, ort)
            ende = roh.index(b"\0", ort)
            pfad, ort = pfad[:len(pfad) - weg] + roh[ort:ende], ende + 1
        else:
            ende = roh.index(b"\0", ort)
            pfad, ort = roh[ort:ende], anfang + (ende - anfang + 8) // 8 * 8
        if art == b"\0\0\xe0\0":
            aus.append(pfad.decode("utf-8", errors="surrogateescape"))
    return aus


def _zahl(roh: bytes, ort: int) -> tuple[int, int]:
    """Eine Zahl, wie git sie dort kurz schreibt, und wo es weitergeht."""
    n = roh[ort] & 0x7F
    while roh[ort] & 0x80:
        ort += 1
        n = ((n + 1) << 7) | (roh[ort] & 0x7F)
    return n, ort + 1
