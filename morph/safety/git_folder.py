"""Does git start a program that this folder brings along itself when it is only looked at (git
status, git log, git diff)?

A clone brings no settings along, an unpacked archive brings all of them: .git/config, .git/hooks.
So this module does not look for what is evil, but whether everything is known and harmless: every
line has to look exactly the way git writes it itself, and be on the list. What nobody here knows,
what cannot be read and what does not exist means yes. Pure logic; it only looks, runs nothing and
never goes to another computer.
"""

from __future__ import annotations

import os
import re
from typing import Any

MAX_BYTES, MAX_DEPTH, MAX_SUBMODULES = 1_000_000, 4, 200
_SECTION = re.compile(
    r"[ \t]*\[([A-Za-z0-9-]+)(?:\.([^\]\[\"\\\s]+)|[ \t]+\"((?:[^\"\\\[\]]|\\[\"\\])*)\")?\][ \t]*"
)
_LINE = re.compile(r"[ \t]*([A-Za-z][A-Za-z0-9-]*)[ \t]*(?:=[ \t]*(.*?))?[ \t]*")
_YES_NO = re.compile(r"(?:true|false|yes|no|on|off|0|1)?", re.I)
_ANYTHING = re.compile(r".*", re.S)
_PAGER = re.compile(r"(?:cat|less(?: -[FRXSKM]+)*)?")
# Sections from which git never takes a program when it only looks: names, addresses, colours, and
# what only counts when fetching, sending, committing or merging (that is another command then, and
# that one asks)
_HARMLESS_SECTIONS = frozenset(
    """
        advice alias am apply blame branch color column commit credential difftool feature fetch gc
        github gitflow gui help http i18n init maintenance mergetool notes pack pull push rebase
        rerere safe stash status submodule tag url user versionsort vscode
        """.split()
)
# Otherwise the single entry counts and, where it could name a program, its value too
_HARMLESS_ENTRIES = {
    "core": dict.fromkeys(
        """
            repositoryformatversion filemode bare logallrefupdates symlinks ignorecase
            precomposeunicode autocrlf eol safecrlf longpaths quotepath hidedotfiles preloadindex
            fscache untrackedcache compression bigfilethreshold abbrev sharedrepository trustctime
            checkstat protecthfs protectntfs whitespace commentchar worktree excludesfile
            attributesfile sparsecheckout sparsecheckoutcone multipackindex commitgraph splitindex
            editor sshcommand loosecompression
            """.split(),
        _ANYTHING,
    )
    | {"fsmonitor": _YES_NO, "pager": _PAGER, "hookspath": re.compile(r"[^%]*")},
    "diff": dict.fromkeys(
        """
            algorithm renames renamelimit colormoved colormovedws mnemonicprefix noprefix context
            interhunkcontext tool guitool wserrorhighlight ignoresubmodules statgraphwidth
            indentheuristic relative dirstat suppressblankempty wordregex xfuncname funcname binary
            cachetextconv
            """.split(),
        _ANYTHING,
    )
    | {"submodule": re.compile("short|log")},
    "extensions": dict.fromkeys(
        """
            worktreeconfig objectformat refstorage compatobjectformat relativeworktrees noop
            preciousobjects
            """.split(),
        _ANYTHING,
    ),
    "filter": {
        "clean": re.compile(r"git-lfs clean -- %f"),
        "smudge": re.compile(r"git-lfs smudge (?:--skip )?-- %f"),
        "process": re.compile(r"git-lfs filter-process(?: --skip)?"),
        "required": _YES_NO,
    },
    "format": dict.fromkeys("pretty signoff numbered".split(), _ANYTHING),
    "gpg": {"format": _ANYTHING},
    "index": dict.fromkeys(
        "version threads sparse skiphash recordendofindexentries recordoffsettable".split(),
        _ANYTHING,
    ),
    "lfs": dict.fromkeys(
        """
            repositoryformatversion access locksverify url pushurl fetchinclude fetchexclude
            concurrenttransfers activitytimeout
            """.split(),
        _ANYTHING,
    ),
    "log": dict.fromkeys(
        "date abbrevcommit decorate follow graphcolors mailmap showroot".split(), _ANYTHING
    ),
    # a merge driver of its own only runs when merging
    "merge": dict.fromkeys(
        """
            ff conflictstyle renamelimit renames log stat autostash tool guitool verbosity
            branchdesc name driver recursive
            """.split(),
        _ANYTHING,
    ),
    "pager": {},
    "protocol": {"version": _ANYTHING},
    "remote": dict.fromkeys(
        """
            url fetch pushurl push tagopt prune prunetags mirror gh-resolved skipfetchall
            skipdefaultupdate followremotehead pushdefault
            """.split(),
        _ANYTHING,
    ),
}


def starts_more(folder: str, shell: str = "") -> bool:
    """folder: as it is written on the prompt; shell: as in terminal_commands.Prompt."""
    # WSL or another computer: from there it only sees the drives of this PC, and "~" is another
    # folder there than here
    if os.name == "nt" and shell == "bash":
        match = re.match(r"(?:/mnt)?/([a-z])(?=/|$)", folder)
        folder = f"{match[1]}:{folder[match.end() :] or '/'}" if match else ""
    folder = os.path.expanduser(folder)
    try:
        if (
            not os.path.isabs(folder)
            or _is_remote(folder)
            or not os.path.isdir(folder)
            or _is_remote(here := os.path.realpath(folder))
        ):
            return True
        while True:  # all the way up: if a .git is broken, git takes the next one above it
            for git in (os.path.join(here, ".git"), here):
                if (
                    os.path.lexists(git)
                    and (
                        git != here
                        or all(
                            os.path.exists(os.path.join(here, entry))
                            for entry in ("HEAD", "objects", "refs")
                        )
                    )
                    and not _is_harmless(here, git, 0, [])
                ):
                    return True
            if (parent := os.path.dirname(here)) == here:
                return False
            here = parent
    except (OSError, ValueError, IndexError):
        return True


def _is_harmless(here: str, git: str, depth: int, seen: list[str]) -> bool:
    """here: the folder with the files; git: its .git, a folder or a file that says where it is (a
    second worktree, a submodule).
    """
    if depth > MAX_DEPTH or len(seen) > MAX_SUBMODULES:
        return False
    if os.path.isfile(git):
        prefix, _, location = _text(git).partition(":")
        git = os.path.normpath(os.path.join(here, location.strip()))
        if prefix != "gitdir" or _is_remote(location.strip()):
            return False
    if (real := os.path.realpath(git)) in seen:
        return True
    seen.append(real)
    places = [git]
    if os.path.isfile(common := os.path.join(git, "commondir")):
        if _is_remote(location := _text(common).strip()):
            return False
        places.append(os.path.normpath(os.path.join(git, location)))
    # git would read there too
    if any(
        _is_remote(line)
        for place in places
        if os.path.isfile(alternates := os.path.join(place, "objects", "info", "alternates"))
        for line in _text(alternates).split("\n")
    ):
        return False
    hooks, sha = [os.path.join(place, "hooks") for place in places], 20
    for place, entry in (
        (place, entry)
        for place in places
        for entry in ("config", "config.worktree")
        if os.path.lexists(os.path.join(place, entry))
    ):
        for section, entry_name, value in _entries(_text(os.path.join(place, entry))):
            if not _is_known(section, entry_name, value):
                return False
            if (section, entry_name) == ("core", "worktree") and os.path.realpath(
                os.path.join(place, value)
            ) != os.path.realpath(here):
                return False  # then the files and submodules from somewhere else would count
            if (section, entry_name) == ("core", "hookspath"):
                hooks.append(os.path.join(here, os.path.expanduser(value)))
            if (section, entry_name, value.lower()) == ("extensions", "objectformat", "sha256"):
                sha = 32
    # the only hook that runs when looking
    if any(
        os.path.lexists(os.path.join(hook, entry))
        for hook in hooks
        for entry in ("post-index-change", "post-index-change.exe")
    ):
        return False
    # "git status" goes into those too, and their own settings count there
    submodule_paths = [
        os.path.join(here, *submodule.split("/")) for submodule in submodules(git, sha)
    ]
    return all(
        _is_harmless(submodule, os.path.join(submodule, ".git"), depth + 1, seen)
        for submodule in submodule_paths
        if os.path.lexists(os.path.join(submodule, ".git"))
    )


def _is_remote(value: str) -> bool:
    """Even looking there would announce this PC to a foreign computer."""
    return bool(re.match(r"[\"' ]*[\\/]{2}", value))


def _text(file: str) -> str:
    """The whole file, otherwise an error: git also reads what comes after the part that was
    read.
    """
    with open(file, "rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or b"\0" in raw:
        raise ValueError("zu gross oder kein Text")
    return raw.decode("utf-8", errors="replace")


def _entries(text: str) -> Any:
    r"""(section, entry, value) for every line.

    A form that git does not write itself (two things on one line, a line break with "\\", an
    invisible character at the beginning) is an error: git may read something else there than we do.
    """
    section = ""
    for line in text.split("\n"):
        line = line.removesuffix("\r")
        if not line.strip(" \t") or line.lstrip(" \t")[0] in "#;":
            continue
        if match := _SECTION.fullmatch(line):
            section = match[1].lower()
            if section == "filter" and (match[2] or match[3] or "").lower() != "lfs":
                raise ValueError("ein Filter, den hier niemand kennt")
            continue
        if (
            not section
            or (match := _LINE.fullmatch(line)) is None
            or (value := match[2] or "").endswith("\\")
        ):
            raise ValueError("so schreibt git keine Zeile")
        yield section, match[1].lower(), value[1:-1] if re.fullmatch(r'"[^"\\]*"', value) else value


def _is_known(section: str, entry: str, value: str) -> bool:
    # "pager.log = false" switches the pager off, everything else is a program
    if section == "pager":
        return bool(_YES_NO.fullmatch(value))
    pattern = (
        _ANYTHING
        if section in _HARMLESS_SECTIONS
        else _HARMLESS_ENTRIES.get(section, {}).get(entry)
    )
    return pattern is not None and bool(pattern.fullmatch(value)) and not _is_remote(value)


def submodules(git: str, sha: int = 20) -> list[str]:
    """The paths of the submodules as they are in git's index (.git/index and what is split off from
    it).
    """
    found = []
    for name in sorted(
        entry for entry in os.listdir(git) if entry == "index" or entry.startswith("sharedindex.")
    ):
        with open(os.path.join(git, name), "rb") as stream:
            raw = stream.read()
        # this is how a submodule is stored there (160000). Most have none, then it does not read
        # every entry
        if b"\0\0\xe0\0" in raw:
            found += _index(raw, sha)
    return found


def _index(raw: bytes, sha: int) -> list[str]:
    version, count = int.from_bytes(raw[4:8], "big"), int.from_bytes(raw[8:12], "big")
    found, at, path = [], 12, b""
    if raw[:4] != b"DIRC" or version not in (2, 3, 4):
        raise ValueError("ein Verzeichnis, das er nicht kennt")
    for _ in range(count):
        begin, mode, at = at, raw[at + 24 : at + 28], at + 42 + sha
        if version > 2 and raw[at - 2 : at - 1] and raw[at - 2] & 0x40:
            at += 2
        if version == 4:  # only what differs from the entry before
            dropped, at = _number(raw, at)
            end = raw.index(b"\0", at)
            path, at = path[: len(path) - dropped] + raw[at:end], end + 1
        else:
            end = raw.index(b"\0", at)
            path, at = raw[at:end], begin + (end - begin + 8) // 8 * 8
        if mode == b"\0\0\xe0\0":
            found.append(path.decode("utf-8", errors="surrogateescape"))
    return found


def _number(raw: bytes, at: int) -> tuple[int, int]:
    """A number in the short form git uses there, and where it goes on."""
    count = raw[at] & 0x7F
    while raw[at] & 0x80:
        at += 1
        count = ((count + 1) << 7) | (raw[at] & 0x7F)
    return count, at + 1
