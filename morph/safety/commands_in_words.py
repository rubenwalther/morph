"""What a command in the terminal does, in plain words for the card.

Pure logic: no other program, no file, no request to a model, so the card appears as fast as
without it. The user reads the sentence instead of the command, therefore it may never claim less
than what happens. It only comes if the whole command is known: the program, every switch and what
it names. Everywhere else the card says that Morph doesn't know. That a program of this name does
what it usually does is taken for granted; the sentence decides nothing. Which command needs a card
stands in terminal_commands.py.
"""

from __future__ import annotations

import ntpath
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..common.deeds import one_line
from ..language.recipient import spoken_name
from .terminal_commands import only_reads, split_words

# names in one sentence, characters of one name; the whole command stands below on the card anyway
NAMES_MAX, NAME_MAX = 3, 48

Texts = Callable[..., str]


@dataclass(frozen=True)
class Form:
    """One known form of a command. Any other switch makes the command unknown.

    text: the key of the sentence. fewest, most: how many names it takes. switches: change nothing
    about the sentence. needs: one of these must be there. values: switches whose value the
    sentence doesn't need. names: switches whose value is one of the names; last: the same, but this
    name comes last (the target). open_end: whatever stands behind the names belongs to the program
    that is started, and the sentence is true all the same.
    """

    text: str
    fewest: int = 0
    most: int = 0
    switches: str = ""
    needs: str = ""
    values: str = ""
    names: str = ""
    last: str = ""
    open_end: bool = False


MANY = 99
_QUIET = "-q --quiet -v --verbose"
# PowerShell; it does not matter there how the letters are written
_ERRORS = "-erroraction -ea"
_PATH = "-path -literalpath -lp"

FORMS: dict[str, tuple[Form, ...]] = {
    # -- git --------------------------------------------------------------------------------------
    "git add": (Form("git_add", 0, MANY, "-A --all -u -v ."),),
    "git commit": (
        Form("git_commit_alle", 1, 1, _QUIET, needs="-am", names="-am"),
        Form("git_commit_alle", 1, 1, _QUIET, needs="-a --all", names="-m --message"),
        Form("git_commit", 1, 1, _QUIET, needs="-m --message", names="-m --message"),
    ),
    "git push": (
        Form("git_push_force", 0, 2, f"{_QUIET} -u", needs="-f --force --force-with-lease"),
        Form("git_push", 0, 2, f"{_QUIET} -u --set-upstream --tags"),
    ),
    "git pull": (Form("git_pull", 0, 2, f"{_QUIET} --rebase --ff-only"),),
    "git fetch": (Form("git_fetch", 0, 1, f"{_QUIET} --all"),),
    "git clone": (Form("git_clone", 1, 1, _QUIET, values="--depth -b --branch"),),
    "git switch": (
        Form("git_neuer_zweig", 1, 1, "-q", needs="-c --create", names="-c --create"),
        Form("git_wechselt", 1, 1, "-q"),
    ),
    "git checkout": (
        Form("git_neuer_zweig", 1, 1, "-q", needs="-b", names="-b"),
        Form("git_checkout", 1, 1, "-q"),
    ),
    "git merge": (Form("git_merge", 1, 1, "--no-ff --ff-only --no-edit"),),
    "git rebase": (Form("git_rebase", 1, 1),),
    "git branch": (
        Form("git_zweig_loeschen", 1, MANY, needs="-d -D --delete"),
        Form("git_zweig_anlegen", 1, 1),
    ),
    "git stash": (Form("git_stash", 0, 0, "-u --include-untracked"),),
    "git stash pop": (Form("git_stash_pop"),),
    "git stash drop": (Form("git_stash_weg"),),
    "git stash clear": (Form("git_stash_alle_weg"),),
    "git reset": (
        Form("git_reset_hart", 0, 0, "-q", needs="--hard"),
        Form("git_reset_hart_auf", 1, 1, "-q", needs="--hard"),
    ),
    "git restore": (
        Form("git_nicht_vorgemerkt", 1, MANY, needs="--staged"),
        Form("git_restore", 1, MANY),
    ),
    "git clean": (
        Form("git_clean", needs="-f -fd -df --force", switches="-d"),
        Form("git_clean_alles", needs="-fdx -fxd -dfx -xdf -xfd -dxf"),
    ),
    "git init": (Form("git_init"),),
    # -- packages and programs --------------------------------------------------------------------
    "uv sync": (
        Form("pakete_abgleichen", switches=f"{_QUIET} --all-extras --frozen", values="--extra"),
    ),
    "uv add": (Form("installiert", 1, MANY, f"{_QUIET} --dev"),),
    "uv remove": (Form("paket_weg", 1, MANY, f"{_QUIET} --dev"),),
    "uv tool install": (Form("installiert", 1, 1, _QUIET),),
    "uv pip install": (Form("installiert", 1, MANY, f"{_QUIET} -U --upgrade"),),
    "pip install": (
        Form("installiert_liste", 1, 1, f"{_QUIET} -U --upgrade --user", "-r", names="-r"),
        Form("installiert", 1, MANY, f"{_QUIET} -U --upgrade --user"),
    ),
    "pip uninstall": (Form("paket_weg", 1, MANY, f"{_QUIET} -y --yes"),),
    "npm install": (
        Form("projekt_pakete", 0, 0, "--no-audit --no-fund --legacy-peer-deps"),
        Form("installiert_pc", 1, MANY, needs="-g --global"),
        Form("installiert", 1, MANY, "-D --save-dev -S --save --save-exact"),
    ),
    "npm ci": (Form("projekt_pakete_neu"),),
    "npm uninstall": (Form("paket_weg", 1, MANY, "-g --global -D --save-dev"),),
    "npm run": (Form("projekt_startet", 1, 1, "-s --silent", open_end=True),),
    "npm test": (Form("tests"),),
    "npm start": (Form("projekt_start"),),
    "npm publish": (Form("npm_publish"),),
    "npx": (Form("npx", 1, 1, "-y --yes", open_end=True),),
    "winget install": (
        Form(
            "programm_installiert",
            1,
            1,
            "-e --exact --silent -h --accept-package-agreements --accept-source-agreements",
            values="--source -s",
            names="--id",
        ),
    ),
    "winget uninstall": (Form("programm_weg", 1, 1, "-e --exact --silent -h", names="--id"),),
    "winget upgrade": (
        Form("programme_neu", needs="--all", switches="--silent -h"),
        Form("programm_neu", 1, 1, "-e --exact --silent -h", names="--id"),
    ),
    # -- files ------------------------------------------------------------------------------------
    "remove-item": (
        Form("loescht_alles", 1, MANY, "-force -fo", "-recurse -r -rec", _ERRORS, _PATH),
        Form("loescht", 1, MANY, "-force -fo", values=_ERRORS, names=_PATH),
    ),
    "bash rm": (
        Form("loescht_alles", 1, MANY, "-f -v", "-r -R -rf -fr -Rf -fR --recursive"),
        Form("loescht", 1, MANY, "-f -v"),
    ),
    "cmd del": (Form("loescht", 1, MANY, "/q /f"),),
    "cmd rmdir": (
        Form("loescht_alles", 1, MANY, "/q", "/s"),
        Form("loescht", 1, MANY, "/q"),
    ),
    "rmdir": (Form("loescht", 1, MANY),),
    "mkdir": (Form("ordner_neu", 1, MANY, "-p -v -force", values=_ERRORS, names="-path"),),
    "new-item": (
        Form("ordner_neu", 1, 1, "-force", "-itemtype=directory", _ERRORS, "-path"),
        Form("datei_neu", 1, 1, "", "-itemtype=file", _ERRORS, "-path"),
    ),
    "copy-item": (
        Form("kopiert", 2, 2, "-recurse -r -force", "", _ERRORS, _PATH, "-destination"),
    ),
    "move-item": (Form("verschiebt", 2, 2, "-force", "", _ERRORS, _PATH, "-destination"),),
    "rename-item": (Form("umbenannt", 2, 2, "", "", _ERRORS, _PATH, "-newname"),),
    "bash cp": (Form("kopiert", 2, 2, "-r -R -n -v -a -f"),),
    "bash mv": (Form("verschiebt", 2, 2, "-n -v -f"),),
    "cmd copy": (Form("kopiert", 2, 2, "/y"),),
    "cmd move": (Form("verschiebt", 2, 2, "/y"),),
    "cmd ren": (Form("umbenannt", 2, 2),),
    "cd": (Form("ordner_wechsel", 1, 1),),
    "set-location": (Form("ordner_wechsel", 1, 1, names="-path"),),
    "invoke-item": (Form("oeffnet", 1, 1),),
    "start-process": (Form("oeffnet", 1, 1, names="-filepath"),),
    "explorer": (Form("oeffnet", 1, 1),),
    "code": (Form("vscode", 1, 1, "-r -n"),),
    # -- programs that run ------------------------------------------------------------------------
    "stop-process": (Form("beendet", 1, MANY, "-force", values=_ERRORS, names="-name -id"),),
    "taskkill": (Form("beendet", 1, MANY, "/f /t", names="/im /pid"),),
    "restart-computer": (Form("pc_neustart", 0, 0, "-force"),),
    "stop-computer": (Form("pc_aus", 0, 0, "-force"),),
    "shutdown": (
        Form("pc_neustart", needs="/r", switches="/f", values="/t"),
        Form("pc_aus", needs="/s", switches="/f", values="/t"),
        Form("pc_doch_nicht", needs="/a"),
    ),
    "python": (Form("skript", 1, 1, "-u", open_end=True),),
    "node": (Form("skript", 1, 1, open_end=True),),
    "pytest": (
        Form("tests_aus", 1, MANY, "-q -v -vv -x -s", values="-k -n"),
        Form("tests", 0, 0, "-q -v -vv -x -s", values="-k -n"),
    ),
    "ruff check": (
        Form("code_besser", 0, MANY, needs="--fix"),
        Form("code_pruefen", 0, MANY),
    ),
    "ruff format": (Form("code_form", 0, MANY),),
    "mypy": (Form("code_pruefen", 0, MANY),),
    "claude": (Form("claude", 0, 0, "-c --continue"),),
    "ssh": (Form("ssh", 1, 1), Form("ssh_befehl", 1, 1, open_end=True)),
    "scp": (Form("uebers_netz", 2, 2, "-r -q"),),
    "curl": (Form("holt_seite", 1, 1, "-s -L -sL -I -v"),),
    "invoke-webrequest": (
        Form("holt_datei", 2, 2, "-usebasicparsing", names="-uri", last="-outfile"),
        Form("holt_seite", 1, 1, "-usebasicparsing", names="-uri"),
    ),
}  # fmt: skip

_REMOVE = dict.fromkeys(("rm", "del", "erase", "rd", "rmdir", "ri"), "remove-item")
# What a short name means depends on the shell. Where it is unknown, a name listed here is unknown
# too
_ALIASES = {
    "powershell": {
        **_REMOVE,
        "ni": "new-item",
        "md": "mkdir",
        **dict.fromkeys(("cp", "copy", "cpi"), "copy-item"),
        **dict.fromkeys(("mv", "move", "mi"), "move-item"),
        **dict.fromkeys(("ren", "rni"), "rename-item"),
        **dict.fromkeys(("sl", "chdir"), "set-location"),
        **dict.fromkeys(("kill", "spps"), "stop-process"),
        **dict.fromkeys(("start", "saps"), "start-process"),
        **dict.fromkeys(("curl", "wget", "iwr"), "invoke-webrequest"),
        "ii": "invoke-item",
    },
    "cmd": {
        **dict.fromkeys(("del", "erase"), "cmd del"),
        **dict.fromkeys(("rd", "rmdir"), "cmd rmdir"),
        "md": "mkdir",
        "copy": "cmd copy",
        "move": "cmd move",
        **dict.fromkeys(("ren", "rename"), "cmd ren"),
        "chdir": "cd",
    },
    "bash": {"rm": "bash rm", "cp": "bash cp", "mv": "bash mv"},
}
_AMBIGUOUS = {name for names in _ALIASES.values() for name in names}
_OTHER_NAMES = {"pip3": "pip", "py": "python", "python3": "python", "pnpm": "npm"}
_OTHER_VERBS = {"npm i": "npm install", "npm t": "npm test", "winget update": "winget upgrade"}
# "uv run pytest" is pytest, "python -m pip install x" is pip
_WRAPPERS = (("uv", "run"), ("uvx",), *((name, "-m") for name in ("python", "python3", "py")))
# Written so, these only silence something
_SILENCED = re.compile(
    r"\s+-confirm:\$false(?=\s|$)|\s+2>\s?(?:\$null|/dev/null|nul)(?=\s|$)", re.I
)
_QUOTED = r"\"[^\"$`%]*\""
# PowerShell reads curly quotation marks and long dashes like the ordinary ones
_STRANGE = re.compile(r"[\x00-\x1f\u2013-\u2015\u2018-\u201f]")
# A switch that may be written in any case; git and npm tell "-d" and "-D" apart
_ANY_CASE = {"mkdir", "shutdown", "taskkill"}
_ACTS = re.compile(r"[|<>&`(){};^$#%'\"!\r\n]")
# git reads these as orders of their own: ":x" deletes a branch over there, "+x" overwrites it
_GIT_ORDER = re.compile(r"^\+|:(?!//)")


def in_words(command: str, shell: str, text_for: Texts) -> str:
    """One sentence per line for what this command does."""
    pieces = _pieces(command, shell)
    if not pieces:
        return text_for("wort.unklar")
    return "\n".join(_sentence(piece, shell, text_for) for piece in pieces)


def series_in_words(commands: Sequence[str], shell: str, text_for: Texts) -> str:
    """The sentences for the card, numbered like the commands below them."""
    said = [in_words(command, shell, text_for) for command in commands]
    if len(said) == 1:
        return said[0]
    return "\n".join(f"{i}. {' '.join(x.splitlines())}" for i, x in enumerate(said, 1))


def question_aloud(commands: Sequence[str], decisive: int, shell: str, text_for: Texts) -> str:
    """ "Soll ich build mit allem darin endgültig löschen?"

    Of a series it names how many there are and the decisive one. "" if that one is not known
    completely: then Morph asks in general, and the card shows why.
    """
    pieces = _pieces(commands[decisive], shell)
    known = [_known(piece, shell) for piece in pieces]
    if len(known) != 1 or known[0] is None:
        return ""
    form, names = known[0]
    does = _fill(f"tun.{form.text}", form, names, text_for, aloud)
    if len(commands) == 1:
        return text_for("karte.sage.tun", tun=does)
    return text_for("karte.sage.reihe", n=len(commands), tun=does)


def _pieces(command: str, shell: str) -> list[str]:
    """Split at ";" and "&&". [] if there is anything the sentence could not tell."""
    command = _SILENCED.sub("", command.strip())
    if _STRANGE.search(command):
        return []
    # In cmd "'" is an ordinary character, and ";" separates nothing
    quoted = _QUOTED if shell in ("cmd", "") else rf"{_QUOTED}|'[^']*'"
    kept: list[str] = []

    def keep(match: re.Match[str]) -> str:
        kept.append(match[0])
        return f"\0{len(kept) - 1}\0"

    bare = re.sub(quoted, keep, command)
    pieces = re.split(r"&&" if shell == "cmd" else r"&&|;", bare)
    if not all(piece.strip() for piece in pieces) or any(_ACTS.search(x) for x in pieces):
        return []
    return [re.sub(r"\0(\d+)\0", lambda match: kept[int(match[1])], x).strip() for x in pieces]


def _sentence(piece: str, shell: str, text_for: Texts) -> str:
    if (known := _known(piece, shell)) is not None:
        form, names = known
        return _fill(f"wort.{form.text}", form, names, text_for, _written)
    words = split_words(piece, shell)
    if not words:
        return text_for("wort.unklar")
    if only_reads(piece, shell):
        # git may start more in a folder of somebody else (git_folder.py): no promise there
        return text_for("wort.git_liest" if words[0].lower() == "git" else "wort.liest")
    return text_for("wort.fremd", was=_written(words[0]))


def _known(piece: str, shell: str) -> tuple[Form, list[str]] | None:
    """The form this one command has, and what it names."""
    words = _unwrapped(split_words(piece, shell) or [])
    for length in range(min(3, len(words)), 0, -1):
        key = _key(words[:length], shell)
        for form in FORMS.get(key, ()):
            names = _names(form, words[length:], key, shell)
            if names is not None and _are_plain(names, key, piece, shell):
                return form, names
    return None


def _unwrapped(words: list[str]) -> list[str]:
    for wrapper in _WRAPPERS:
        length = len(wrapper)
        if tuple(words[:length]) == wrapper and words[length:] and words[length][0] != "-":
            inner = words[length:]
            return ["python", *inner] if inner[0].endswith(".py") else inner
    return words


def _key(words: list[str], shell: str) -> str:
    first = words[0].lower().removesuffix(".exe")
    first = _OTHER_NAMES.get(first, first)
    if shell in _ALIASES:
        first = _ALIASES[shell].get(first, first)
    elif first in _AMBIGUOUS:
        return ""
    key = " ".join([first, *words[1:]])
    return _OTHER_VERBS.get(key, key)


def _names(form: Form, words: list[str], key: str, shell: str) -> list[str] | None:
    """What the command names, if it has exactly this form; otherwise None."""
    any_case = key in _ANY_CASE or key.startswith("cmd ") or "-" in key
    is_switch = re.compile(r"-" if shell == "bash" else r"-|/[a-zA-Z?]+$").match
    names: list[str] = []
    last: list[str] = []
    seen: set[str] = set()
    rest = iter(words)
    for word in rest:
        switch = word.lower() if any_case else word
        if switch in form.names.split() or switch in form.last.split():
            (names if switch in form.names.split() else last).append(value := next(rest, ""))
            if not value:
                return None
        elif switch in form.values.split() and not next(rest, ""):
            return None
        elif switch == "-itemtype":
            switch = f"{switch}={next(rest, '').lower()}"
            if switch not in form.needs.split():
                return None
        elif not is_switch(word):
            names.append(word)
            if form.open_end and len(names) == form.most:
                break
            continue
        elif switch not in " ".join((form.switches, form.needs, form.values)).split():
            return None
        seen.add(switch)
    names += last
    if form.needs and not seen & set(form.needs.split()):
        return None
    return names if form.fewest <= len(names) <= form.most else None


def _are_plain(names: list[str], key: str, piece: str, shell: str) -> bool:
    """Is every name just that, and does it stand for one thing?"""
    if key.startswith("git ") and key != "git commit" and any(map(_GIT_ORDER.search, names)):
        return False
    # "Bilder/y" is the folder Bilder and the switch /y for cmd
    if key.startswith("cmd ") and any("/" in name for name in names):
        return False
    # "a, b" are two for PowerShell, "'a, b'" is one
    return not (shell == "powershell" and "," in "".join(names) and re.search(r"['\"]", piece))


def _fill(
    key: str, form: Form, names: list[str], text_for: Texts, as_text: Callable[[str], str]
) -> str:
    if form.fewest == form.most == 2:
        return text_for(key, was=as_text(names[0]), wohin=as_text(names[1]))
    # "a,b" are two for PowerShell
    single = [part for name in names for part in name.split(",") if part]
    listed = ", ".join(as_text(name) for name in single[:NAMES_MAX])
    if (more := len(single) - NAMES_MAX) > 0:
        listed = f"{listed} {text_for('sammel.weitere', n=more)}"
    return text_for(key, was=listed)


def _written(name: str) -> str:
    line = one_line(name, len(name))
    # of a path the end says most
    return f"«{line if len(line) <= NAME_MAX else '…' + line[1 - NAME_MAX :]}»"


def aloud(name: str) -> str:
    """Only the last part of a path, without signs."""
    return spoken_name(ntpath.basename(name.rstrip("\\/")) or name)[:NAME_MAX].strip()
