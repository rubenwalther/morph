"""Tidying files without losing anything: move, rename, copy, create folders. Only after "Ja zu
allem" (free_hand.FreeHand) does something like this run without a card of its own.

Pure logic, nothing is carried out here. It is a short list of allowed forms, not a list of
forbidden ones: whatever does not look exactly like this gets its card as always.
- A command (tidy_command) may only contain known things, every switch is listed. It cannot
  overwrite anything: PowerShell and cmd stop if the target exists already, bash only with -n. Where
  a program would overwrite (Copy-Item) or ask (move in cmd), the disk has to show that nothing is
  there yet.
- A place (is_allowed) is among the files of the user on this PC. Never where something starts by
  itself or a program looks by itself (startup, AppData, .ssh, PowerShell profile), never in a
  shared folder or on another computer (that would mean sending), never in the recycle bin and never
  at Morph itself.
"""

from __future__ import annotations

import ntpath
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..common.configuration import ROOT
from .gatekeeper import DOWNLOADED, RECYCLE_BIN, RUNNABLE, SHARED, USER_FOLDERS

CREATE, MOVE, RENAME, COPY, LOOK = "anlegen", "verschieben", "umbenennen", "kopieren", "ansehen"

# Windows or a program looks for files here by itself: putting something in there would give it more
# than the user means
_NEVER_PLACE = re.compile(
    r"^(?:\..*|~.*|appdata|application data|lokale einstellungen|local settings|programdata|"
    r"program files(?: \(x86\))?|programme(?: \(x86\))?|windows|winnt|system32|syswow64|startup|"
    r"autostart|start ?menu|startmenü|"
    r"(?:windows)?powershell|node_modules|site-packages|recovery|perflogs|"
    r"system volume information|\$.*|"
    # "APPDAT~1" is AppData; and folders that others could read
    r".*~\d+(?:\..*)?|box(?: sync)?|seafile|resilio sync|tresorit|creative cloud files.*|mega)$",
    re.I,
)
_NEVER_NAME = re.compile(
    r"^(?:desktop\.ini|autorun\.inf|thumbs\.db|ntuser.*|.*profile\.ps1|\..*|(?:con|prn|aux|nul|"
    r"com\d|lpt\d)(?:\..*)?)$",
    re.I,
)
_CLOUD = re.compile(r"^onedrive(?: - .+)?$", re.I)


def _is_built_in(drive: str) -> bool:
    """Is this a disk inside this PC? A connected network drive or a stick is not."""
    if sys.platform != "win32":
        return False
    import ctypes

    kind_of_drive = ctypes.WinDLL("kernel32").GetDriveTypeW
    kind_of_drive.argtypes, kind_of_drive.restype = [ctypes.c_wchar_p], ctypes.c_uint
    return bool(kind_of_drive(drive.rstrip("\\") + "\\") == 3)  # DRIVE_FIXED


def _names_in(folder: str) -> list[str] | None:
    """What is in this folder, None: it cannot be seen."""
    try:
        return os.listdir(folder)
    except (OSError, ValueError):
        return None


@dataclass
class Disk:
    """What is where on this PC; a stand-in in the tests.

    created: folders it created itself in this task.
    """

    home: str = field(default_factory=lambda: os.path.expanduser("~"))
    exists: Callable[[str], bool] = os.path.lexists
    is_folder: Callable[[str], bool] = os.path.isdir
    real_path: Callable[[str], str] = os.path.realpath
    names_in: Callable[[str], list[str] | None] = _names_in
    is_built_in: Callable[[str], bool] = _is_built_in
    own_folders: tuple[str, ...] = (str(ROOT),)
    created: set[str] = field(default_factory=set)

    def _parts(self, path: str) -> tuple[str, list[str]] | None:
        """("heim" or the drive, the folders below) of a whole path, None: nothing it touches."""
        normal, home = ntpath.normpath(path), ntpath.normpath(self.home)
        drive, rest = ntpath.splitdrive(normal)
        if normal.lower() == home.lower():
            return "heim", []
        if normal.lower().startswith(home.lower().rstrip("\\") + "\\"):
            return "heim", normal[len(home.rstrip("\\")) + 1 :].split("\\")
        if (
            re.fullmatch(r"[A-Za-z]:", drive)
            and drive.lower() != ntpath.splitdrive(home)[0].lower()
            and rest.startswith("\\")
            and self.is_built_in(drive)
        ):
            return drive.lower(), [part for part in rest.split("\\") if part]
        return None

    def is_allowed(self, path: str, target: bool = False, content_only: bool = False) -> bool:
        """Is this whole path where it may tidy files for the user?

        target: something goes there. content: what is in it is moved, not the folder. With links
        resolved: both have to be right.
        """
        try:
            # also if it does not exist yet: the folder before it can be a link
            real = self.real_path(path)
        except (OSError, ValueError):
            return False
        return self._is_allowed(path, target, content_only) and (
            ntpath.normcase(ntpath.normpath(real)) == ntpath.normcase(ntpath.normpath(path))
            or self._is_allowed(real, target, content_only)
        )

    def _is_allowed(self, path: str, target: bool, content_only: bool = False) -> bool:
        if (
            (place := self._parts(path)) is None
            or not place[1]
            and not target
            or any(ord(character) < 32 for character in path)
        ):
            return False
        parts = place[1]
        # never the folders of Windows itself ("Dokumente"): other programs count on them
        if (
            not target
            and not content_only
            and place[0] == "heim"
            and len(parts) == 1
            and (parts[0].lower() in USER_FOLDERS or _CLOUD.match(parts[0]))
        ):
            return False
        if any(_NEVER_PLACE.match(part) or RECYCLE_BIN.search(part) for part in parts) or any(
            ":" in part or part.endswith((".", " ")) for part in parts
        ):
            return False
        for own in self.own_folders:  # neither Morph itself nor a folder it is in
            ours, theirs = (ntpath.normcase(ntpath.normpath(x)) + "\\" for x in (own, path))
            if theirs.startswith(ours) or not target and ours.startswith(theirs):
                return False
        is_cloud = bool(parts) and bool(_CLOUD.match(parts[0]))
        if any(SHARED.search(part) for part in (parts[1:] if is_cloud else parts)):
            return False
        return not (is_cloud and target) or self._is_not_shared(path, parts)

    def _is_not_shared(self, path: str, parts: list[str]) -> bool:
        """In OneDrive Windows does not say whether a subfolder is shared with others.

        Certainly not shared: the folders themselves (desktop, documents) and what it has just
        created in them.
        """
        while len(parts) > 2 and ntpath.normcase(ntpath.normpath(path)) in self.created:
            path, parts = ntpath.dirname(path), parts[:-1]
        return len(parts) == 2 and parts[1].lower() in USER_FOLDERS

    def cloud(self, path: str) -> str:
        place = self._parts(path)
        return (
            place[1][0].lower()
            if place is not None and place[1] and _CLOUD.match(place[1][0])
            else ""
        )


# -- commands -------------------------------------------------------------------------------------
# a word without a character that the shell turns into something else
_WORD = r"(?:'[^'\"$`]*'|\"[^'\"$`]*\"|[^\s'\"$`|;&<>(){}@#%^,*?\[\]!=]+)"
# the same with * and ?
_GLOB = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|[^\s'\"$`|;&<>(){}@#%^,\[\]!=]+)"
# and certainly no switch
_VALUE = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|(?!-)[^\s'\"$`|;&<>(){}@#%^,\[\]!=]+)"
# only text in quotation marks and numbers in brackets: (calc) is no text for PowerShell but starts
# calc
_LITERAL = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|\d+(?:\.\d+)?(?:kb|mb|gb)?)"
_LIST = rf"(?:@?\(\s*{_LITERAL}(?:\s*,\s*{_LITERAL})*\s*\)|{_GLOB}(?:\s*,\s*{_GLOB})*)"
# becomes "~"
_HOME = {
    "powershell": re.compile(r"\$env:userprofile\b|\$home\b", re.I),
    "cmd": re.compile(r"%userprofile%", re.I),
    "bash": re.compile(r"\$HOME\b"),
}
_CONDITION = (
    rf"\$_\.(?:Extension|Name|BaseName|Length|PSIsContainer)\s+-[ic]?(?:eq|ne|in|notin|"
    rf"like|notlike|match|notmatch|gt|lt|ge|le)\s+(?:\d+(?:kb|mb|gb)?|\$true|\$false|"
    rf"{_LIST})"
)
_WHERE = re.compile(
    rf"^(?:where-object|where|\?)\s*(?:\{{\s*{_CONDITION}(?:\s+-(?:and|or)\s+{_CONDITION})*\s*\}}|"
    rf"(?:Extension|Name|BaseName)\s+-(?:eq|ne|in|like|match)\s+{_LIST})$",
    re.I,
)
_LISTS = re.compile(
    rf"^(?:get-childitem|gci|ls|dir)(?P<rest>(?:\s+(?:-file|-directory|(?:-(?:path|literalpath|"
    rf"filter|include|exclude)\s+)?{_VALUE}(?:\s*,\s*{_VALUE})*))*)$",
    re.I,
)
# Before and after tidying Claude looks: "Get-ChildItem -File | Group-Object Extension | Sort-Object
# Count -Descending". With the real Claude it was just this that caused the card (23.12.2026)
_LOOKS = re.compile(
    rf"^(?:get-childitem|gci|ls|dir|test-path)(?P<rest>(?:\s+(?:-(?:file|directory|recurse|name|"
    rf"hidden|force)|-depth\s+\d+|(?:-(?:path|literalpath|filter|include|"
    rf"exclude)\s+)?{_VALUE}(?:\s*,\s*{_VALUE})*))*)$",
    re.I,
)
_PROPERTY = r"(?:[A-Za-z*]+|\{\s*\$_\.[A-Za-z]+\s*\})"
_DISPLAYS = re.compile(
    rf"^(?:(?:sort|group|select|measure|format|out)-(?:object|table|list|wide|string|host)|sort|"
    rf"group|select|measure|ft|fl|fw)(?:\s+(?:-[A-Za-z]+(?:\s+\d+)?|"
    rf"{_PROPERTY}(?:\s*,\s*{_PROPERTY})*))*$",
    re.I,
)
# this is how Claude asks where "Bilder" is for this user
_KNOWN_FOLDER = re.compile(
    r"\(?\[(?:system\.)?environment\]::getfolderpath\(\s*['\"][a-z]+['\"]\s*\)\)?", re.I
)
_SILENCED = re.compile(r"\s*\|\s*out-null$", re.I)  # "mkdir x | Out-Null"
# does not change what happens. Never -Force: Move-Item overwrites with it
_WITHOUT_EFFECT = {"-verbose": 0, "-passthru": 0, "-whatif": 0, "-erroraction": 1}

_PS = {
    "move-item": MOVE,
    "mv": MOVE,
    "move": MOVE,
    "mi": MOVE,
    "rename-item": RENAME,
    "ren": RENAME,
    "rni": RENAME,
    "copy-item": COPY,
    "cp": COPY,
    "copy": COPY,
    "cpi": COPY,
    "mkdir": CREATE,
    "md": CREATE,
    "new-item": CREATE,
    "ni": CREATE,
}
_CMD = {"move": MOVE, "ren": RENAME, "rename": RENAME, "copy": COPY, "mkdir": CREATE, "md": CREATE}
_BASH = {"mv": MOVE, "cp": COPY, "mkdir": CREATE}


class _Refused(Exception):  # noqa: N818 - it is an answer, no defect
    """Not exactly one of the allowed forms."""


@dataclass(frozen=True)
class TidyCommand:
    """What a command does with files: kinds, the whole paths it names, and whether it hits more
    than the ones named (a star, a list).
    """

    kinds: frozenset[str]
    paths: tuple[str, ...]
    is_many: bool = False
    created: tuple[str, ...] = ()  # folders it creates


def _split(text: str, separator: str) -> list[str]:
    """Split at ";", "&&" or "|" outside quotation marks.

    A single "&" starts something, "||" is a condition: both never.
    """
    found, word, quote, i = [], "", "", 0
    while i < len(text):
        character = text[i]
        if quote:
            quote = "" if character == quote else quote
        elif character in "'\"":
            quote = character
        elif text.startswith(separator, i):
            found.append(word)
            word, i = "", i + len(separator)
            continue
        word += character
        i += 1
    if quote:
        raise _Refused
    return [piece.strip() for piece in (*found, word)]


def _words(text: str, allows_star: bool, allows_comma: bool = False) -> list[str]:
    """comma: PowerShell takes "a, b" as one list; it stays one word here."""
    pattern = _GLOB if allows_star else _WORD
    pattern = rf"{pattern}(?:\s*,\s*{pattern})*" if allows_comma else pattern
    if not re.fullmatch(rf"{pattern}(?:\s+{pattern})*", text):
        raise _Refused
    return re.findall(pattern, text)


def _items(word: str) -> list[str]:
    return re.findall(_GLOB, word)


class _Reader:
    def __init__(self, shell: str, folder: str, disk: Disk) -> None:
        self.shell, self.folder, self.disk = shell, folder, disk
        self.kinds: set[str] = set()
        self.paths: list[str] = []
        self.created: list[str] = []
        self.is_many = False

    def path(
        self,
        word: str,
        target: bool = False,
        allows_star: bool = False,
        is_new: bool = False,
        content_only: bool = False,
    ) -> str:
        """The whole path if it may be there. is_new: it is about to create this folder."""
        raw = word[1:-1] if word[:1] in "'\"" else word
        raw = self.disk.home + raw[1:] if re.match(r"~(?=[\\/]|$)", raw) else raw
        if raw.startswith("-"):
            raise _Refused
        if self.shell == "bash":
            raw = re.sub(r"^/([a-z])/", lambda match: f"{match[1].upper()}:/", raw)  # Git Bash
            # "./-f": behind the next star that would be a switch
            if raw.startswith("/") or re.split(r"[\\/]", raw.rstrip("\\/"))[-1].startswith("-"):
                raise _Refused
        raw = raw.replace("/", "\\")
        head, name = ntpath.split(raw.rstrip("\\") or raw)
        # "AppDat[a]" is a pattern there and hits AppData
        if self.shell == "powershell" and re.search(r"[\[\]]", raw):
            raise _Refused
        if (
            not raw
            or re.search(r"[*?]", head)
            or re.search(r"[*?]", name)
            and not allows_star
            or raw.startswith("\\")
            or re.match(r"^[A-Za-z]:(?!\\)", raw)
            or ":" in raw[2:]
            or re.search(r"[$%`]", raw)
        ):
            raise _Refused
        if not ntpath.isabs(raw):
            if not re.match(r"^[A-Za-z]:\\", self.folder):
                raise _Refused
            raw = ntpath.join(self.folder, raw)
        raw = ntpath.normpath(raw)
        if is_new and not self.disk.exists(raw):
            self.created.append(raw)
            self.disk.created.add(ntpath.normcase(raw))
        is_many = bool(re.search(r"[*?]", raw))
        if not self.disk.is_allowed(
            ntpath.dirname(raw) if is_many else raw, target, content_only or is_many
        ) or _NEVER_NAME.match(ntpath.basename(raw)):
            raise _Refused
        self.paths.append(raw)
        self.is_many = self.is_many or is_many
        return raw

    def _exists(self, path: str) -> bool:
        return ntpath.normcase(path) in {
            ntpath.normcase(created) for created in self.created
        } or self.disk.exists(path)

    def _folder_exists(self, path: str) -> bool:
        return (
            ntpath.normcase(path) in {ntpath.normcase(created) for created in self.created}
            or ntpath.normcase(path) in self.disk.created
            or self.disk.is_folder(path)
        )

    def _check_new_name(self, source: str, target: str) -> None:
        """ "Rechnung.txt" never becomes "Rechnung.exe"."""
        old, new = ntpath.splitext(source)[1].lower(), ntpath.splitext(target)[1].lower()
        if new != old and (
            RUNNABLE.search(target)
            or DOWNLOADED.search(target)
            or new in (".hta", ".scr", ".pif", ".url", ".library-ms", ".settingcontent-ms")
        ):
            raise _Refused

    def move_to(self, sources: list[str], target: str, kind: str, is_safe: bool) -> None:
        """is_safe: the shell itself stops if the target exists already."""
        into_folder = self._folder_exists(target)
        # otherwise the first file would be named like the folder afterwards
        if (len(sources) > 1 or self.is_many) and not into_folder:
            raise _Refused
        for source in sources:
            # to OneDrive means uploading
            if self.disk.cloud(target) and self.disk.cloud(target) != self.disk.cloud(source):
                raise _Refused
            if into_folder and not re.search(r"[*?]", source):
                if not is_safe and self._exists(ntpath.join(target, ntpath.basename(source))):
                    raise _Refused
            elif into_folder:
                if not is_safe:  # behind a star it cannot be seen what is there already
                    raise _Refused
            else:
                self._check_new_name(source, target)
                if (
                    not is_safe
                    and self._exists(target)
                    or not self._folder_exists(ntpath.dirname(target))
                ):
                    raise _Refused
        self.kinds.add(kind)

    def create(self, words: list[str]) -> None:
        if not words:
            raise _Refused
        for path in words:
            self.path(path, target=True, is_new=True)
        self.kinds.add(CREATE)

    # -- PowerShell -------------------------------------------------------------------------------
    def _only_lists(self, pipeline: list[str]) -> bool:
        """Does this pipeline only show a list of files, on this PC?"""
        if (match := _LOOKS.match(pipeline[0])) is None or not all(
            _WHERE.match(command) or _DISPLAYS.match(command) for command in pipeline[1:]
        ):
            return False
        # another computer, "Env:", "Cert:"
        return not any(
            re.match(r"[\\/]{2}|[A-Za-z]{2,}:|[\\/]\?", word.strip("'\"")) or "://" in word
            for word in re.findall(_VALUE, match["rest"])
        )

    def powershell(self, piece: str) -> None:
        pipeline = _split(_SILENCED.sub("", piece), "|")
        if _KNOWN_FOLDER.fullmatch(piece) or self._only_lists(
            [_KNOWN_FOLDER.sub("~", pipeline[0]), *pipeline[1:]]
        ):
            self.kinds.add(LOOK)
            return
        piece = pipeline[0]
        if len(pipeline) > 1:
            return self._pipeline(pipeline)
        words = _words(piece, allows_star=True, allows_comma=True)
        kind = _PS.get(words[0].lower())
        if kind is None:
            raise _Refused
        names = {
            MOVE: ("-path", "-destination"),
            COPY: ("-path", "-destination"),
            RENAME: ("-path", "-newname"),
            CREATE: ("-path", "-itemtype", "-name"),
        }[kind]
        values, positional, i = {}, [], 1
        while i < len(words):
            switch = words[i].lower()
            switch = "-path" if switch in ("-literalpath", "-lp") else switch
            if switch in names and i + 1 < len(words) and switch not in values:
                values[switch] = words[i + 1]
                i += 2
            elif switch in _WITHOUT_EFFECT:
                i += 1 + _WITHOUT_EFFECT[switch]
            # a folder that exists already stays as it is
            elif kind == CREATE and switch == "-force" or kind == COPY and switch == "-recurse":
                i += 1
            elif switch.startswith("-"):
                raise _Refused
            else:
                positional.append(words[i])
                i += 1
        for name in names[:2]:
            if name not in values and positional and name != "-itemtype":
                values[name] = positional.pop(0)
        if kind == CREATE:
            if words[0].lower() in ("new-item", "ni") and values.get("-itemtype", "").strip(
                "'\""
            ).lower() not in ("directory", "container"):
                raise _Refused
            if "-name" in values:
                raise _Refused
            return self.create(
                [
                    path
                    for word in (
                        [values["-path"], *positional] if "-path" in values else positional
                    )
                    for path in _items(word)
                ]
            )
        if (
            positional
            or names[0] not in values
            or names[1] not in values
            or "," in re.sub(r"'[^']*'|\"[^\"]*\"", "", values[names[1]])
        ):
            raise _Refused
        sources = [self.path(path, allows_star=kind == MOVE) for path in _items(values["-path"])]
        if kind == RENAME:
            if len(sources) != 1:
                raise _Refused
            return self._rename(sources[0], values["-newname"])
        self.move_to(
            sources, self.path(values["-destination"], target=True), kind, is_safe=kind == MOVE
        )

    def _rename(self, source: str, word: str) -> None:
        name = word[1:-1] if word[:1] in "'\"" else word
        if (
            not name
            or re.search(r"[\\/:*?]", name)
            or _NEVER_NAME.match(name)
            or _NEVER_PLACE.match(name)
        ):
            raise _Refused
        self._check_new_name(source, name)
        self.paths.append(ntpath.join(ntpath.dirname(source), name))
        self.kinds.add(RENAME)

    def _pipeline(self, pipeline: list[str]) -> None:
        """Get-ChildItem ... | Where-Object { ... } | Move-Item -Destination folder"""
        listing, *filter_, last = pipeline
        if (
            (match := _LISTS.match(listing)) is None
            or not all(_WHERE.match(filter_part) for filter_part in filter_)
            or len(filter_) > 3
        ):
            raise _Refused
        places, words, i = [], re.findall(rf"-\w+|{_GLOB}(?:\s*,\s*{_GLOB})*", match["rest"]), 0
        while i < len(words):
            switch = words[i].lower()
            if switch in ("-file", "-directory"):
                i += 1
            elif switch in ("-filter", "-include", "-exclude"):
                i += 2
            elif switch in ("-path", "-literalpath"):
                places.append(words[i + 1])
                i += 2
            else:
                places.append(words[i])
                i += 1
        if len(places) > 1:
            raise _Refused
        # "Desktop, Downloads" are two
        sources = [
            self.path(path, allows_star=True, content_only=True)
            for path in (_items(places[0]) if places else [self.folder])
        ]
        last_words = _words(last, allows_star=False)
        rest = [x for x in last_words[1:] if x.lower() not in _WITHOUT_EFFECT]
        if (
            _PS.get(last_words[0].lower()) != MOVE
            or len(rest) != 2
            or rest[0].lower() != "-destination"
        ):
            raise _Refused
        self.is_many = True
        self.move_to(
            [
                ntpath.join(source, "*") if not re.search(r"[*?]", source) else source
                for source in sources
            ],
            self.path(rest[1], target=True),
            MOVE,
            is_safe=True,
        )

    # -- cmd --------------------------------------------------------------------------------------
    def cmd(self, piece: str) -> None:
        # without a star: move and copy would ask, and the next line would be the answer
        words = _words(piece, allows_star=False)
        kind = _CMD.get(words[0].lower())
        # "Bilder/y" is the folder Bilder and the switch /y there: overwrite without asking
        if kind is None or any("/" in x for x in words[1:]):
            raise _Refused
        if kind == CREATE:
            return self.create(words[1:])
        if len(words) != 3:
            raise _Refused
        source = self.path(words[1])
        if kind == RENAME:
            return self._rename(source, words[2])
        self.move_to([source], self.path(words[2], target=True), kind, is_safe=False)

    # -- bash -------------------------------------------------------------------------------------
    def bash(self, piece: str) -> None:
        words = _words(piece, allows_star=True)
        kind = _BASH.get(words[0])
        switches, rest = (
            [x for x in words[1:] if x.startswith("-")],
            [x for x in words[1:] if not x.startswith("-")],
        )
        letters = set("".join(switch[1:] for switch in switches if not switch.startswith("--")))
        if (
            kind is None
            or not rest
            or any(
                switch.startswith("--") and switch not in ("--no-clobber", "--verbose", "--parents")
                for switch in switches
            )
        ):
            raise _Refused
        if kind == CREATE:
            if not letters <= set("pv"):
                raise _Refused
            return self.create(rest)
        # bash fills in the names itself: if a file is called "-f", it is a switch for mv and
        # cancels -n
        if any(re.match(r"[*?]", path) for path in rest):
            names = self.disk.names_in(self.folder) if self.folder else None
            if names is None or any(name.startswith("-") for name in names):
                raise _Refused
        if (
            not letters <= set("nv" if kind == MOVE else "nvrRp")
            or "n" not in letters
            and "--no-clobber" not in switches
            or len(rest) < 2
        ):
            raise _Refused
        self.move_to(
            [self.path(path, allows_star=True) for path in rest[:-1]],
            self.path(rest[-1], target=True),
            kind,
            is_safe=True,
        )


def tidy_command(
    command: str, shell: str, folder: str, disk: Disk | None = None
) -> TidyCommand | None:
    """Does this command only tidy files, and can nothing be lost?

    None: it does something else, or it is not certain. folder: where the terminal is, "" unknown.
    """
    # also no dashes and characters that PowerShell reads like the ordinary ones
    if (
        shell not in ("powershell", "cmd", "bash")
        or not command.strip()
        or len(command) > 500
        or re.search(r"[\x00-\x1f`^\u2013\u2014\u2015\u2018-\u201f]", command)
    ):
        return None
    # In cmd "'" is an ordinary character: mkdir 'x & calc & y' starts calc. In bash "\" escapes the
    # next character (A\ppData is AppData, "a\" goes on), and "!!" brings back the last line
    # there it would stay as it is written
    if (
        shell == "cmd"
        and re.search(r"[~']", command)
        or shell == "bash"
        and re.search(r"['\"]~|'\$|[\\!]", command)
        or shell == "powershell"
        and "'$" in command
    ):
        return None
    disk = disk or Disk()
    disk, command = replace(disk, created=set(disk.created)), _HOME[shell].sub("~", command)
    folder = re.sub(r"^~(?=[\\/]|$)", lambda _: disk.home, folder)
    if shell == "bash":
        folder = re.sub(r"^/([a-z])(?=/|$)", lambda match: f"{match[1].upper()}:", folder)
    folder = ntpath.normpath(folder.replace("/", "\\")) if folder else ""
    reader = _Reader(shell, folder, disk)
    try:
        pieces = [
            piece
            for part in _split(command, "&&")
            for piece in ([part] if shell == "cmd" else _split(part, ";"))
        ]
        if not all(pieces) or len(pieces) > 12:
            return None
        for piece in pieces:
            getattr(reader, shell)(piece)
    except (_Refused, IndexError):
        return None
    return (
        TidyCommand(
            frozenset(reader.kinds),
            tuple(dict.fromkeys(reader.paths)),
            reader.is_many,
            tuple(reader.created),
        )
        if reader.kinds
        else None
    )
