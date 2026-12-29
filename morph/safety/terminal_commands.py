"""Commands in the terminal: what may run without a card? Nothing is run here.

Pure logic without Windows. Four verdicts, in this order:

- "heikel": deletes or overwrites, sends something out (git push, npm publish, curl -d), needs
  administrator rights, changes the registry or services, shuts down, runs something downloaded, or
  contains a secret. Always a card, even if the user said it themselves.
- "liest": is on a short, checked list, with checked options, without any character that could turn
  it into something else. No card.
- "genannt": the user said or typed exactly this command in their task, with all options and
  targets. It is compared with their sentence only, never with what is in the terminal or elsewhere
  on the screen.
- "neu": everything else. One card for the whole series.
"""

from __future__ import annotations

import ntpath
import os
import posixpath
import re
import subprocess
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, replace

from ..tasks.learned_routines import KEY_LIKE
from . import git_folder, safe_file_commands
from .gatekeeper import has_payment_data, normalized

# commands per series, characters per command, characters on the card
COMMANDS_MAX, LENGTH_MAX, TOTAL_MAX = 12, 500, 1500

# -- Delicate -------------------------------------------------------------------------------------
_START = (
    r"(?:^|[;|&({\n\"'=]\s*|\b(?:sudo|cmd(?:\.exe)?\s+/[ck]|xargs|exec|call|start|then|"
    r"do)\s+)"
)
# These words count anywhere in the command, also in quotation marks and behind a pipe
_ANYWHERE = re.compile(
    r"(?<![\w-])(?:remove-\w+|clear-(?:content|recyclebin|item\w*|disk|eventlog)|"
    r"uninstall(?:-\w+)?|format-volume|initialize-disk|(?:set|add)-content|out-file|copy-item|"
    r"move-item|set-item|"
    r"rm|rmdir|rmi|del|delete|destroy|erase|shred|mkfs\S*|dd|truncate|diskpart|cipher|"
    r"runas|sudo|gsudo|doas|set-executionpolicy|regedit|new-itemproperty|set-itemproperty|"
    r"rename-itemproperty|"
    r"(?:stop|start|restart|set|new|suspend|resume)-service|stop-process|taskkill|schtasks|"
    r"(?:un)?register-\w+|new-localuser|set-localuser|add-localgroupmember|"
    r"bcdedit|vssadmin|wmic|netsh|icacls|takeown|attrib|(?:set|add)-mppreference|shutdown|"
    r"restart-computer|stop-computer|logoff|"
    r"iex|invoke-expression|invoke-command|start-bitstransfer|certutil|mshta|rundll32|regsvr32|"
    r"bitsadmin|installutil|msiexec|cmdkey|net\s+(?:user|localgroup|start|stop|share|use)|"
    r"add-type|\[system\.|\[io\.|\[convert\]|downloadstring|downloadfile)(?![\w-])"
    r"|\.delete\(|::delete|os\.(?:remove|unlink|rmdir|system)|rmtree|unlink\(|-verb\s+runas|"
    r"hk(?:lm|cu|cr|u):|registry::|(?<!\d)>|\btee\b",
    re.I,
)
# These only where a command begins: "npm run format" formats code
_AT_START = re.compile(
    _START
    + r"(?:format|sc(?:\.exe)?|reg(?:\.exe)?|ri|rd|rp|rnp|clc|cli|clp|ac|si|sp|cp|copy|cpi|mv|"
    r"move|mi|kill|spps|sasv|spsv|icm|net|at|ni\s+-force|del)(?![\w-])",
    re.I,
)
_GIT = re.compile(
    r"\bgit\b.*?(?<![\w-])(?:push|clean|restore|rebase|filter-branch|filter-repo|gc|prune|"
    r"update-ref|reflog\s+(?:delete|expire)|stash\s+(?:drop|clear)|rm|send-email|"
    r"reset(?=.*--(?:hard|merge|keep))|checkout(?=\s+(?:.*\s)?(?:--(?:\s|$)|\.(?:\s|$)|-f\b|"
    r"--force))|(?:branch|tag)(?=.*\s(?:-d|-D|-f|--delete|--force)\b)|config)(?![\w-])",
    re.I,
)
_FORCE = re.compile(
    r"(?<!\S)(?:--force\S*|-force|--amend|--hard|/mir|/purge|/mov|/y|--delete\S*|"
    r"--no-preserve-root|--yes-i-\S+|-delete)(?!\S)",
    re.I,
)
# PowerShell accepts every abbreviation of -EncodedCommand; "pip install -e ." is something else
_ENCODED = re.compile(
    r"(?<![\w-])(?:powershell|pwsh)(?:\.exe)?(?![\w-]).*\s[-/\u2013\u2014\u2015](?:e|ec|en|"
    r"enc\w*)(?=[\s:]|$)",
    re.I,
)
# Fetched from the web and run at once, or started from the folder for downloads
_NETWORK = re.compile(
    r"(?<![\w-])(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)(?:\.exe)?(?![\w-])", re.I
)
_DOWNLOADS = re.compile(r"[\\/ ](?:downloads?|temp|tmp)(?:[\\/]|$)", re.I)
_STARTS = re.compile(
    rf"(?:{_START}(?:&\s*)?[\"']?[^\s\"']*(?:\.(?:exe|msi|bat|cmd|ps1|vbs|js|jar|scr|sh))\b)|"
    rf"(?<![\w-])(?:start(?:-process)?|saps|ii|invoke-item|explorer|python3?|py|node|bash|sh|pwsh|"
    rf"powershell|"
    r"npm|npx|pnpm|yarn|bun|deno|pip3?|uvx?|make|cargo|dotnet|pytest)(?:\.exe)?\s",
    re.I,
)
# Out to the web, except to one's own PC: uploading with curl and Invoke-RestMethod (-d, -F and -T
# only in this spelling, -f means something else there) and publishing
_UPLOADS = re.compile(
    r"(?<!\S)(?:-[A-Za-z]{0,3}[dFT](?![A-Za-z-])|(?i:-X\s?(?:post|put|patch|delete)|--(?:data|"
    r"form|json|upload-file|post-(?:data|file)|body-(?:data|file))(?![A-Za-z])|--(?:method|"
    r"request)[= ]\s*(?:post|put|patch|delete)|"
    r"-(?:infile|body|form)(?![\w-])|-method[: ]\s*(?:post|put|patch|delete)))"
)
_LOCAL, _REMOTE = (
    re.compile(r"(?<![\w.@-])(?:localhost|127\.0\.0\.1|\[::1\])(?=[:/\s\"']|$)", re.I),
    re.compile(r"https?://(?!(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/\s\"']|$))", re.I),
)
_PUBLISHES = re.compile(
    r"(?<![\w-])(?:(?:npm|pnpm|yarn|bun|uv|cargo|poetry|hatch|flit|vsce)\s+(?:run\s+)?publish|"
    r"twine\s+upload|docker\s+(?:image\s+|compose\s+)?push|scp|sftp|ftp|rclone|rsync(?=\s.*\S:)|"
    r"send-mailmessage|"
    r"gh\s+(?:gist|pr|release|issue|repo)\s+(?:create|comment|merge|close|edit|upload|review)|"
    r"wrangler\s+(?:deploy|publish)|(?:vercel|netlify)\s+deploy)(?!\S)",
    re.I,
)
# Files whose content nobody should see, and keys in the command itself
_SECRET_FILE = re.compile(
    r"\.env\b|secret|passw|kennw|credential|zugangsdat|token|schl(?:ü|ue)ssel|(?<![a-z])key(?:s|"
    r"store|ring)?(?![a-z])|apikey|id_(?:rsa|dsa|ecdsa|ed25519)|\.(?:pem|pfx|p12|kdbx?|ppk|key|"
    r"asc|gpg|ovpn)\b|"
    r"\.(?:ssh|aws|gnupg|azure|kube|netrc|npmrc|pypirc|git-credentials|docker)\b|cookies|"
    r"login\s?data|wallet|(?<![a-z])vault|consolehost_history|_history\b",
    re.I,
)
_PASSWORD_OPTION = re.compile(
    r"(?<!\S)(?:--?(?:password|passwd|pass|pwd|token|secret|api-?key|identity-?file)(?![\w-])|"
    r"-i\s+\S*(?:ssh|id_))|:[^\s/@]+@",
    re.I,
)


def why_delicate(command: str, title: str = "", folder: str = "") -> str:
    """The reason why this command always needs a card, otherwise "".

    title: of the window; folder: where the terminal is right now.
    """
    text = re.sub(r"[`^]", "", command)  # r`m and r^m are rm
    # nobody runs what is in the message, except bash: "`rm x`"
    if re.match(r"\s*git\s+commit\b", text) and not re.search(r"[;&|$`]", command):
        text = re.sub(r"((?:^|\s)(?:-\w*m|--message)[ =]*)(?:\"[^\"]*\"|'[^']*')", r"\1Text", text)
    # git "push" and r"m" are git push and rm
    text = f"{text}\n{re.sub(chr(34) + '|' + chr(39), '', text)}"
    if normalized(title).startswith(("administrator", "admin:", "als administrator")) or re.search(
        r"\badministrator:", normalized(title)
    ):
        return "admin"
    without_hash = re.sub(r"\b[0-9a-f]{7,40}\b", "", text) if re.match(r"\s*git\b", text) else text
    if (
        has_payment_data(text)
        or KEY_LIKE.search(without_hash)
        or _SECRET_FILE.search(text)
        or _PASSWORD_OPTION.search(text)
        or re.match(r"\s*(?:mysql|psql|sshpass|net\s+use)\b.*\s-p", text, re.I)
    ):
        return "geheim"
    if _GIT.search(text):
        return "push" if re.search(r"\bpush\b", text, re.I) else "loescht"
    if (
        _NETWORK.search(text)
        and re.search(r"[|;&(]|-outfile|(?<!\S)-o\b|>", text, re.I)
        or _STARTS.search(text)
        and (_DOWNLOADS.search(text) or _DOWNLOADS.search(folder + "\\"))
    ):
        return "geladen"
    if (
        _PUBLISHES.search(text)
        or _NETWORK.search(text)
        and _UPLOADS.search(text)
        and (_REMOTE.search(text) or not _LOCAL.search(text))
    ):
        return "hinaus"
    if (
        _ANYWHERE.search(text)
        or _AT_START.search(text)
        or _FORCE.search(text)
        or _ENCODED.search(text)
    ):
        return "loescht"
    return ""


# -- Only reads -----------------------------------------------------------------------------------
# No character that could chain, redirect, replace or compute something; no typographic dashes and
# quotation marks either, which PowerShell reads like the ordinary ones
_PLAIN = re.compile(r"^[A-Za-z0-9äöüÄÖÜßéèàç _\-./\\:,=~*?+\"']+$")
# network paths ("\\\\x", but also "\\/x" and "\\??\\UNC") sign this PC in at a foreign computer,
# "Env:" shows secrets
_NEVER_A_PATH = re.compile(r"^[\\/]{2}|^[\\/]\?\?|::|^\w{2,}:|://")
_OPTION = re.compile(r"^(?:--?[A-Za-z][\w-]*|-\d+|/[A-Za-z?](?::?[\w-]*)?)$")
_SHOW_FOLDER = frozenset("ls dir gci get-childitem".split())
_SHOW_FILE = frozenset("cat type gc get-content".split())
# cmd looks for everything else in the current folder first: there could be an ls.bat
_CMD_BUILT_IN = frozenset("dir type cls ver cd chdir".split())
_WITHOUT_ARGUMENTS = frozenset(
    """
        pwd get-location gl cls clear clear-host hostname whoami get-date ver systeminfo tasklist
        get-process gps ps get-service gsv get-psdrive get-volume get-host nvidia-smi ipconfig
        """.split()
)
_WITH_PATH = frozenset(
    """
        cd chdir set-location sl test-path get-item gi get-command gcm where.exe which get-filehash
        """.split()
)
# Never cargo, rustc, dotnet and pytest: they load something from the folder even for --version
# (rust-toolchain.toml, global.json, conftest.py)
_ASKS_VERSION = {
    **dict.fromkeys(
        """
            git python python3 py pip pip3 uv node npm npx docker code gh ruff cmake gcc make pwsh
            ollama claude winget java go ffmpeg
            """.split(),
        {"--version", "--help"},
    )
}
_ASKS_VERSION |= {
    "node": {"--version", "--help", "-v"},
    "npm": {"--version", "--help", "-v"},
    "python": {"--version", "--help", "-V"},
    "py": {"--version", "--help", "-V"},
    "java": {"-version", "--version"},
    "go": {"version"},
    "ffmpeg": {"-version"},
    "winget": {"--version", "--help", "-v"},
}
_SHOWS = {
    ("pip", "list"),
    ("pip", "freeze"),
    ("pip3", "list"),
    ("uv", "pip", "list"),
    ("npm", "ls"),
    ("npm", "list"),
    ("winget", "list"),
    ("ollama", "list"),
    ("ollama", "ps"),
    ("docker", "ps"),
    ("docker", "images"),
}
_LOG = {
    "--oneline",
    "--stat",
    "--graph",
    "--all",
    "--decorate",
    "--name-only",
    "--name-status",
    "--no-merges",
    "--reverse",
    "--shortstat",
    "-p",
    "--patch",
    "-n",
    "-s",
    "-w",
    "--summary",
    "--no-pager",
}
_GIT_READS = {
    "status": {
        "-s",
        "--short",
        "-b",
        "--branch",
        "-sb",
        "-u",
        "-uno",
        "--long",
        "-v",
        "--ignored",
        "--porcelain",
    },
    "log": _LOG,
    "show": _LOG,
    "diff": _LOG | {"--cached", "--staged", "--word-diff"},
    "ls-files": {"-m", "-o", "--others", "--exclude-standard", "--modified"},
    "blame": set(),
    "shortlog": {"-s", "-n", "-sn"},
    "describe": {"--tags", "--always"},
    "rev-parse": {"--show-toplevel", "--abbrev-ref", "--short", "--is-inside-work-tree"},
}
# git starts what is in .git/config (core.fsmonitor), uv the environment in the folder: in an
# unpacked archive these are foreign
_READS_FOLDER = re.compile(r"\s*(?:git|uv)\s", re.I)
_GIT_OPTIONS_ONLY = {
    "branch": {
        "-a",
        "-r",
        "-v",
        "-vv",
        "--list",
        "--show-current",
        "--all",
        "--remotes",
        "--merged",
        "--no-merged",
    },
    "remote": {"-v"},
    "tag": {"-l", "--list"},
    "reflog": set(),
}


def split_words(command: str, shell: str = "") -> list[str] | None:
    r"""The words of the command as the shell separates them, without quotation marks; None if one
    stays open.

    shell: if it is known, what cancels a quotation mark there counts too (\\" in bash, `" in
    PowerShell).
    """
    out, word, quote, present, escape = (
        [],
        "",
        "",
        False,
        {"bash": "\\", "powershell": "`"}.get(shell, ""),
    )
    characters = iter(command.strip())
    for char in characters:
        if char == escape and quote != "'":
            # at the end: the shell waits for the next line
            if (escaped := next(characters, None)) is None:
                return None
            word, present = word + escaped, True
        elif quote:
            if char == quote:
                quote = ""
            else:
                word += char
        elif char in "\"'":
            quote, present = char, True
        elif char.isspace():
            if word or present:
                out.append(word)
            word, present = "", False
        else:
            word += char
    if quote:
        return None
    return out + ([word] if word or present else [])


def _are_paths(parts: list[str], wildcard: bool = True) -> bool:
    parts = [x for part in parts for x in part.split(",")]  # "a,b" are two for PowerShell
    return all(
        part
        and not _NEVER_A_PATH.search(part)
        and "=" not in part
        and not part.startswith("-")
        and (wildcard or not re.search(r"[*?]", part))
        for part in parts
    )


def only_reads(command: str, shell: str) -> bool:
    """Does this command surely only show something?"""
    if (
        not _PLAIN.match(command)
        or shell not in ("powershell", "cmd", "bash")
        or (words := split_words(command, shell)) is None
        or not words
        or _SECRET_FILE.search(command)
    ):
        return False
    name, rest = words[0].lower(), words[1:]
    if shell == "cmd" and name not in _CMD_BUILT_IN:
        return False
    options, targets = (
        [part for part in rest if _OPTION.match(part)],
        [part for part in rest if not _OPTION.match(part)],
    )
    if name in _SHOW_FOLDER:
        return _are_paths(targets)
    # exactly known files: behind an asterisk there could also be the one with the keys
    if name in _SHOW_FILE:
        number_options = {"-totalcount", "-tail", "-head", "-first", "-last"}
        return (
            bool(targets)
            and _are_paths(targets, wildcard=False)
            and not re.search(r"appdata|ntuser", command, re.I)
            and all(
                option.lower() in number_options | {"-raw", "-encoding", "-n"} for option in options
            )
        )
    if name in _WITHOUT_ARGUMENTS:
        return not rest or (name == "ipconfig" and [part.lower() for part in rest] == ["/all"])
    if name in _WITH_PATH:
        return (
            len(targets) <= 1
            and _are_paths(targets)
            and all(
                option.lower() in ("/d", "-path", "-literalpath", "-name") for option in options
            )
            and not (name in ("cd", "chdir") and rest == ["-"])
        )
    if name == "git" and rest and rest != ["--version"]:
        return _git_only_reads([part for part in rest if part != "--no-pager"])
    if name in _ASKS_VERSION and len(rest) == 1 and rest[0] in _ASKS_VERSION[name]:
        return True
    return any(
        tuple([name, *rest][: len(shown)]) == shown
        and all(
            part in ("-a", "-g", "--all") or re.fullmatch(r"--depth=\d+", part)
            for part in [name, *rest][len(shown) :]
        )
        for shown in _SHOWS
    )


def _git_only_reads(rest: list[str]) -> bool:
    if not rest or rest[0].startswith("-"):  # "git -c core.pager=..." runs what follows
        return False
    subcommand, rest = rest[0], rest[1:]
    if subcommand in _GIT_OPTIONS_ONLY:
        return all(part in _GIT_OPTIONS_ONLY[subcommand] for part in rest)
    if subcommand == "stash":
        return rest == ["list"]
    if subcommand not in _GIT_READS:
        return False
    return all(
        part in _GIT_READS[subcommand]
        or re.fullmatch(
            r"-\d{1,4}|-n\d{1,4}|--max-count=\d{1,4}|--(?:since|until|author|grep)=[\w .:@+-]+",
            part,
        )
        or part == "--"
        or (
            not part.startswith("-")
            and not any(
                _NEVER_A_PATH.search(re.sub(r"^[\w./~-]+:(?=[\w.])", "", x))
                for x in part.split(",")
            )
        )
        for part in rest
    )


# -- Named by the user ----------------------------------------------------------------------------
_SPOKEN_SIGNS = [
    (re.compile(rf"(?<!\w)(?:{words})(?!\w)", re.I), char)
    for words, char in (
        (r"minus minus|doppel ?minus|dash dash|double dash", " -- "),
        (r"punkt punkt|dot dot", " .. "),
        (r"minus(?:zeichen)?|bindestrich|dash|hyphen", " - "),
        (r"unterstrich|underscore", " _ "),
        (r"backslash|rückwärts ?schrägstrich", r" \ "),
        (r"schrägstrich|slash", " / "),
        (r"doppelpunkt|colon", " : "),
        (r"punkt|dot", " . "),
        (r"stern(?:chen)?|asterisk", " * "),
        (r"tilde", " ~ "),
        (r"gleichheitszeichen|istgleich|equals", " = "),
        (r"klammeraffe", " @ "),
    )
]
_PIECE = re.compile(r"\.\.|--|[^\W_]+|[^\s\w]|_")
# only connect what is one word: "mein-projekt" and "Mein Projekt" are the same
_SOFT = frozenset("- -- _ / \\ . : \" '".split())
_SENTENCE_END = re.compile(r"(?<=[\w)\"'`»*])[.!?]+(?=\s|$)|;|\n")
# In the same clause, only what one uses to ask for a command may stand before it, and only what
# ends such a request after it
_BEFORE = re.compile(
    r"(?:(?:\d+[.)]|[-*\u2022\u00bb\u00ab\"'`:,(]|(?:kannst|könntest|können|könnten|du|sie|bitte|"
    r"mal|mir|jetzt|dann|danach|und|zuerst|erst|als|nächstes|erstens|zweitens|drittens|führe?|"
    r"mache?|"
    r"machst|tippe?|gib|lass|starte?|öffne|geh|gehe|run|execute|type|do|start|open|den|die|das|"
    r"der|dem|einen|befehle?n?|folgende[ns]?|nacheinander|im|in|auf|an|terminal|powershell|"
    r"konsole|shell|cmd|"
    r"prompt|eingabeaufforderung|ein|aus|noch|schnell|einfach|hier|dort|morph|morph|hey|ok|okay|"
    r"ja|yes|please|can|could|you|the|commands?|following|first|next|also|so|nun|wieder|einmal|"
    r"nochmal|"
    r"ich|will|möchte|dass|and|then|now|me|für|mich|for|it|es|zum|schluss|finally|anschliessend|"
    r"ausführen|eingeben|befehl\w*\s+(?:ist|heisst|heißt|lautet)|command\s+is|"
    r"(?:im|in|bei)\s+(?:(?:dem|der|den|meinem|the|my)\s+)?(?:(?:ordner|projekt|repo|folder|"
    r"project)\s+)?[\w-]+(?:\s+(?:ordner|projekt|repo|folder|project))?)(?![\w-]))\s*)*",
    re.I,
)
_AFTER = re.compile(
    r"[.:](?=\s|$)|\s*(?:$|[,!?)\u00bb\"'`]|(?:und|dann|danach|and|then|anschliessend|aus|ein|"
    r"laufen|ausführen|ausführst|eingeben|mache?n?|machst|im|in|ins|bitte|mal|jetzt|noch|für|for|"
    r"please|nacheinander|now)(?!\w))",
    re.I,
)
_CLAUSE_BREAK = re.compile(
    r"[,:](?=\s)|(?<![\w-])(?:und|dann|danach|anschliessend|and|then)(?![\w-])", re.I
)
_UNCERTAIN = re.compile(
    r"(?<!\w)(?:nicht|nie|kein\w*|ohne|bevor|wenn|falls|sobald|ob|oder|statt|sondern|vielleicht|"
    r"eventuell|lieber|not|don'?t|never|without|before|if|unless|when|or|instead|maybe)(?!\w)",
    re.I,
)
_POLITE_QUESTION = re.compile(
    r"\W*(?:(?:morph|morph|hey|ok|okay|und|dann)\W+)*(?:kannst|könntest|können|könnten|würdest|"
    r"can|could|would)\b",
    re.I,
)
_ASKS_ABOUT = re.compile(
    r"(?<!\w)(?:erklär\w*|was|warum|wieso|wie|zeig\w*|explain|what|why|how)(?!\w)", re.I
)
_DOES = re.compile(
    r"(?<!\w)(?:führe?|mache?|machst|tippe?|gib|lass|starte?|run|execute|type|do|start)(?!\w)", re.I
)
# With these the command is only a text: "Translate: npm publish", "Search the browser for: pip
# install foo"
_JUST_TEXT = re.compile(
    r"(?<!\w)(?:übersetz\w*|such(?:e|en)?|google|recherchier\w*|lies|lese|kopier\w*|"
    r"buchstabier\w*|sprich|zeichne|translate|search|look\s+(?:up|for)|read|spell|draw)(?!\w)",
    re.I,
)
_TO_SOMEONE = re.compile(
    r"(?<!\w)(?:schreib\w*|sage?|antworte\w*|frage?|notier\w*|write|tell|ask|reply)(?!\w)", re.I
)
_TERMINAL_NAME = r"(?:terminal|powershell|konsole|shell|cmd|eingabeaufforderung)(?!\w)"
_TERMINAL = re.compile(rf"(?<!\w){_TERMINAL_NAME}", re.I)
# "Write into the console: git status"
_INTO_TERMINAL = re.compile(
    rf"\w+\s+(?:(?:mir|bitte|mal|jetzt|das|please)\s+)*(?:im|ins|in|into)\s+(?:(?:die|das|der|dem|"
    rf"the|my)\s+)?{_TERMINAL_NAME}",
    re.I,
)


@dataclass(frozen=True)
class _Expected:
    """A piece of the command.

    in_word: it belongs to the same word as the one before. dash: the option begins with a dash.
    """

    text: str
    in_word: bool = False
    dash: bool = False
    # what stands in the command between this piece and the one before ("a.py": ".")
    joint: str = ""


def _expected_pieces(command: str) -> list[_Expected]:
    r"""What the user must have said of it.

    What only connects is left out (dashes inside a word, "-" before an option, ".\\" in front); a
    sign of its own never ("git add .").
    """
    out: list[_Expected] = []
    for index, word in enumerate(split_words(command) or []):
        lowered = word.lower()
        # ".\npm" is another program than npm, but ".\build.ps1" is only how PowerShell starts
        # build.ps1
        if index or re.search(r"\.\w{1,4}$", lowered):
            lowered = re.sub(r"^\.[\\/](?=\w)", "", lowered)
        dash = re.match(r"--?(?=\w)", lowered)
        pieces = _PIECE.findall(lowered[dash.end() :] if dash else lowered)
        alone, first, joint = not any(char.isalnum() for char in lowered), True, ""
        for i, char in enumerate(pieces):
            # a slash at the very front means: at the top of the drive
            if char in _SOFT and not alone and not (i == 0 and char in ("/", "\\", ".")):
                joint += char
                continue
            out.append(_Expected(char, not first, bool(dash) and first, joint))
            first, joint = False, ""
    return out


def is_named(command: str, sentence: str) -> bool:
    """Did the user name exactly this command in their task, with everything that belongs to it and
    nothing left out?
    """
    expected = _expected_pieces(command)
    if not expected or not sentence:
        return False
    for pattern, sign in _SPOKEN_SIGNS:
        sentence = pattern.sub(lambda _, sign_now=sign: sign_now, sentence)  # type: ignore[misc]
    start = 0
    for end in [*_SENTENCE_END.finditer(sentence), None]:
        stop = end.start() if end else len(sentence)
        if _in_clause(
            sentence[start:stop], "?" in end[0] if end else False, expected, sentence[:start]
        ):
            return True
        start = end.end() if end else stop
    return False


def _in_clause(clause: str, is_question: bool, expected: list[_Expected], before: str) -> bool:
    actual = [(match[0].lower(), match.start(), match.end()) for match in _PIECE.finditer(clause)]
    for i in range(len(actual)):
        if (hit := _matches(actual, i, expected)) is None:
            continue
        front, back = hit
        lead_in = _CLAUSE_BREAK.split(clause[:front])[-1].strip()
        if (
            not _BEFORE.fullmatch(lead_in)
            or not _AFTER.match(clause[back:])
            or _UNCERTAIN.search(clause[:front] + " " + clause[back:])
        ):
            continue
        if is_question and not _POLITE_QUESTION.match(clause) or _ASKS_ABOUT.search(clause[:front]):
            continue
        if _only_text(clause, front, lead_in, before):
            continue
        return True
    return False


def _only_text(clause: str, front: int, lead_in: str, before: str) -> bool:
    """Is the command only to be written, searched for or translated ("Write Tom the command: git
    pull")?

    After a new start ("... and run git pull") it is a command again.
    """
    breaks = [match[0].strip().lower() for match in _CLAUSE_BREAK.finditer(clause[:front])]
    restarted = bool(breaks) and breaks[-1] != ":" and bool(_DOES.search(lead_in))
    writing = [match for match in _TO_SOMEONE.finditer(before + clause[:front])]
    if writing and not _INTO_TERMINAL.match(before + clause[:front], writing[-1].start()):
        # in a sentence before: this one has to say that it means the terminal
        if writing[-1].start() < len(before):
            return not _TERMINAL.search(clause)
        return not restarted
    return (
        bool(_JUST_TEXT.search(clause[:front]))
        and not restarted
        and not (breaks and breaks[-1] in ("dann", "danach", "anschliessend", "then"))
    )


def _same_joint(said: str, joint: str) -> bool:
    """The recognition likes to mix up dashes among themselves and slashes among themselves; but
    "a_py" is never "a.py".
    """
    return any(
        said in family and any(sign in family for sign in joint)
        for family in (("-", "--", "_"), ("/", "\\"), (".",), (":",))
    )


def _matches(actual: list, i: int, expected: list[_Expected]) -> tuple[int, int] | None:
    """Does the command stand here without a gap, from this piece on? From where to where."""
    front, end = actual[i][1], actual[i][2]
    # in the middle of a longer word
    if (
        i
        and actual[i - 1][2] == front
        and actual[i - 1][0] not in ('"', "'", "`", "(", "\u00ab", "\u00bb")
    ):
        return None
    for index, wanted in enumerate(expected):
        while i < len(actual) and actual[i][0] != wanted.text and actual[i][0] in _SOFT:
            # the recognition writes "Git-Status"
            joined = index == 1 and actual[i][0] == "-" and actual[i][1] == end
            if not (
                wanted.in_word
                and _same_joint(actual[i][0], wanted.joint)
                or actual[i][0] in ('"', "'")
                or (wanted.dash and actual[i][0] in ("-", "--"))
                or joined
            ):
                return None
            i += 1
        if i >= len(actual) or actual[i][0] != wanted.text:
            return None
        end, i = actual[i][2], i + 1
    while i < len(actual) and actual[i][0] in ('"', "'") and actual[i][1] == end:
        end, i = actual[i][2], i + 1
    return front, end


# -- The empty prompt -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Prompt:
    """The empty prompt at which the terminal waits for a command."""

    text: str
    # "powershell", "cmd" or "bash"; "": a prompt of the user's own ("\u276f"), nothing counts as
    # reading there
    shell: str
    folder: str
    root: bool = False


_PROMPTS = (
    ("powershell", re.compile(r"^(?:\([^)]*\)\s*)?PS (?P<ordner>[^>\n]+)>$")),
    ("cmd", re.compile(r"^(?:\([^)]*\)\s*)?(?P<ordner>[A-Za-z]:\\[^>\n]*)>$")),
    (
        "bash",
        re.compile(r"^(?:\([^)]*\)\s*)?[\w.-]+@[\w.-]+(?::|\s)(?P<ordner>[^$#\n]*)(?P<ende>[$#])$"),
    ),
    ("", re.compile(r"^(?!>+$|\.{3}$)(?P<ordner>.{0,160}?)(?P<ende>[>❯➜λ$%#])$")),
)


def prompt_in(text: str | None) -> Prompt | None:
    r"""The last line, if there is an empty "PS C:\\project>" and the terminal therefore waits for a
    command.

    None if a program is running, something asks a question, or somebody has already begun to type.
    """
    last = next((line.strip() for line in reversed((text or "").splitlines()) if line.strip()), "")
    for shell, pattern in _PROMPTS:
        if match := pattern.match(last):
            return Prompt(
                last, shell, match["ordner"].strip(), match.groupdict().get("ende") == "#"
            )
    return None


def _after_prompt(text: str, before: Prompt, command: str) -> list[int | None]:
    """For each line that begins with this prompt, from top to bottom: where the command behind it
    ends.

    None: there is something else. Only at the start of a line, because the "$" in "echo $HOME" is
    no prompt. Long commands wrap at the edge, but a missing space turns them into another one.
    """
    line_break = r"(?:[^\S\n]*\n)?"
    pattern = re.compile(
        r"\s*"
        + line_break.join(
            re.escape(char) if char != " " else r"\s+" for char in " ".join(command.split())
        )
    )
    return [
        match and match.end()
        for char in re.finditer(r"^[^\S\n]*" + re.escape(before.text), text, re.M)
        for match in (pattern.match(text, char.end()),)
    ]


def is_typed(text: str | None, before: Prompt, command: str) -> bool:
    """Does this command really stand behind the prompt, and nothing before it?

    Only in PowerShell may something stand behind it: it suggests in grey what it still knows, and
    Enter does not take that.
    """
    shown = text or ""
    end = (_after_prompt(shown, before, command) or [None])[-1]
    return end is not None and (before.shell not in ("cmd", "bash") or not shown[end:].strip())


def output_start(text: str, before: Prompt, command: str) -> int:
    """Where does the output of this command begin? 0 if its line is no longer to be seen."""
    return next(
        (
            end
            for end in reversed(_after_prompt(text, before, command))
            if end is not None and not text[end:].split("\n", 1)[0].strip()
        ),
        0,
    )


def waits_for_input(text: str | None) -> bool:
    """Is a program waiting for input there ("Continue?

    [Y/n]", "Password:", ">>>", a frame with an input field), rather than a command simply still
    running?
    """
    last = [line.strip() for line in (text or "").splitlines() if line.strip()][-6:]
    return bool(last) and (
        bool(
            re.search(r"(?:[?:\]>\u276f]|\((?:y|j|yes|ja)(?:/\w+)?\)(?:\s*\w*)?)$", last[-1], re.I)
        )
        or any(re.search(r"[\u2502\u256d\u2570\u250c\u2514]", line) for line in last)
    )


def wants_terminal(sentence: str, name: str) -> bool:
    """Does the user's own sentence ask for a terminal ("Open PowerShell and run git status")?

    The registry editor is none.
    """
    return (
        bool(
            re.search(
                r"(?<!\w)(?:terminal|power\s?shell|konsole|cmd|eingabeaufforderung|"
                r"command prompt)(?!\w)",
                sentence,
                re.I,
            )
        )
        and not re.search(r"regedit|registr", name, re.I)
        and not _UNCERTAIN.search(sentence)
        and not _TO_SOMEONE.search(sentence)
        and ("?" not in sentence or bool(_POLITE_QUESTION.match(sentence)))
    )


# -- The verdict ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Assessment:
    """What was found out about one command.

    kind: "liest" (runs without a card), "genannt" (runs, shown for a moment), "neu" (needs a yes)
    or "heikel" (always needs a yes). reason: only with heikel: "loescht", "push", "hinaus",
    "admin", "geladen" or "geheim".
    """

    command: str
    kind: str
    reason: str = ""
    folder: str = ""  # where the terminal is then, as far as is known
    # does it only tidy up files without anything getting lost? Counts only once the user has said
    # yes to everything (free_hand.FreeHand)
    tidies: safe_file_commands.TidyCommand | None = None


def is_complete(command: str, shell: str = "") -> bool:
    """A complete command in one line.

    With an open quotation mark or a pipe at the end the terminal waits for more, and nobody has
    checked what comes then.
    """
    text = command.strip()
    return (
        bool(text)
        and len(text) <= LENGTH_MAX
        and all(unicodedata.category(char) not in ("Cc", "Cf", "Zl", "Zp") for char in text)
        and split_words(text, shell) is not None
        and not re.search(r"[|&\\`^({\[,]$", text)
        and text.count("{") == text.count("}")
        and text.count("(") == text.count(")")
    )


_CHANGE_COMMANDS = ("cd", "chdir", "sl", "set-location", "pushd", "push-location")
_CHANGES_FOLDER = re.compile(
    r"(?:^|[;&|({]\s*)(?:cd|chdir|sl|set-location|pushd|push-location|popd|pop-location)(?![\w-])",
    re.I,
)


def folder_change(command: str) -> str | None:
    """Which folder this command changes to.

    None: to none. "": it changes, but where to is not certain (popd, "cd -", in the middle of a
    chain).
    """
    if not _CHANGES_FOLDER.search(command):
        return None
    words = split_words(command) or [""]
    if words[0].lower() in _CHANGE_COMMANDS and len(words) == 1:  # only shows where it is
        return None
    # "cd /d" is a folder in bash
    targets = (
        words[1:] if len(words) == 2 else [part for part in words[1:] if not _OPTION.match(part)]
    )
    return (
        targets[0]
        if words[0].lower() in _CHANGE_COMMANDS
        and len(targets) == 1
        and targets[0] not in ("-", "+")
        and not re.search(r"[;&|(]", command)
        else ""
    )


_PROGRAM = re.compile(
    r"(?:git(?!hub)|npm|npx|pnpm|yarn|bun|deno|node|uvx?|pip3?|python3?|py|pytest|make|cargo|"
    r"dotnet|docker|go|java|gradle|mvn|gh|code|cmake|ruff)"
)
_PLACE_HINTS = frozenset(
    """
        in im ins into ordner projekt repo repository verzeichnis folder directory project von vom
        bei beim für fürs for nach zu zum zur to of from at unter clone
        """.split()
)


def _place_words(sentence: str) -> set[str]:
    """The words with which the user can mean a folder: all except those that belong to a command.

    In "Run npm test", "test" is no folder; in "npm test in the folder test" it is.
    """
    out: set[str] = set()
    for clause in re.split(
        r"[.!?;:,](?=\s|$)|\n|(?<![\w-])(?:und|dann|danach|and|then)(?![\w-])", sentence.lower()
    ):
        words, in_command = re.findall(r"[^\W_]+", clause), False
        # "Run deploy test": a program that nobody here knows
        starters = {candidate for candidate in words if _PROGRAM.fullmatch(candidate)} or {
            "führ",
            "führe",
            "run",
            "execute",
        }
        for word in words:
            in_command = word not in _PLACE_HINTS and (in_command or word in starters)
            if not in_command:
                out.add(word)
    return out


def leaves_folder(command: str, sentence: str) -> bool | None:
    r"""Does this command change to a folder the user did not mean? None: no change.

    "Go to the Dirigent folder" names C:\\Users\\...\\dirigent.
    """
    if (destination := folder_change(command)) is None:
        return None
    last_part = re.findall(r"[^\W_]+", re.split(r"[\\/]", destination.rstrip("\\/"))[-1].lower())
    return not is_named(command, sentence) and not (
        last_part and set(last_part) <= _place_words(sentence)
    )


def _folder_after(folder: str, destination: str, shell: str) -> str:
    """Where the terminal is after "cd destination".

    "~" is the user's own folder everywhere but in cmd, and bash writes "/".
    """
    if shell == "bash":
        return (
            destination
            if destination.startswith("~")
            else posixpath.normpath(posixpath.join(folder, destination))
        )
    if shell != "cmd" and re.match(r"~(?=[\\/]|$)", destination):
        folder, destination = os.path.expanduser("~"), destination[1:].lstrip("\\/")
    return ntpath.normpath(ntpath.join(folder, destination))


def assess(
    commands: list[str],
    sentence: str,
    prompt: Prompt | None,
    title: str = "",
    altered: bool = False,
    foreign: bool = False,
    disk: safe_file_commands.Disk | None = None,
) -> list[Assessment]:
    """Each command on its own, one after the other.

    sentence: the task in the user's words. prompt: the empty prompt; without it nothing counts as
    reading. title: of the window. altered: a name has already been redefined in the terminal.
    foreign: it is in a folder the user did not mean, and "npm test" there is not the npm test they
    wanted. If one of the commands redefines something itself or changes the folder, that counts
    from the next one on. disk: only if it is asked which ones merely tidy up files.
    """
    out, folder = [], prompt.folder if prompt else ""
    disk = replace(disk, created=set(disk.created)) if disk is not None else None
    for command in (raw.strip() for raw in commands):
        reason = why_delicate(command, title, folder) or (
            "admin" if prompt is not None and prompt.root else ""
        )
        free = (
            prompt is not None
            and not altered
            and only_reads(command, prompt.shell)
            and not (
                _READS_FOLDER.match(command)
                and (
                    _DOWNLOADS.search(folder + "\\")
                    or re.match(r"\s*git\s+(?!--(?:version|help)\s*$)", command, re.I)
                    and git_folder.starts_more(folder, prompt.shell)
                )
            )
        )
        kind = (
            "heikel"
            if reason
            else "liest"
            if free
            else "genannt"
            if is_named(command, sentence)
            and not foreign
            and is_complete(command, prompt.shell if prompt else "")
            else "neu"
        )
        tidies = (
            safe_file_commands.tidy_command(command, prompt.shell, folder, disk)
            if disk is not None
            and prompt is not None
            and not altered
            and reason in ("", "loescht")
            and kind != "liest"
            and is_complete(command, prompt.shell)
            else None
        )
        # the next one may move something into the folder that this one creates
        if tidies is not None and disk is not None:
            disk.created |= {ntpath.normcase(path) for path in tidies.created}
        out.append(Assessment(command, kind, reason, folder, tidies))
        altered = altered or redefines(command)
        if (elsewhere := leaves_folder(command, sentence)) is not None:
            destination, foreign = folder_change(command), elsewhere
            folder = (
                _folder_after(folder, destination, prompt.shell if prompt is not None else "")
                if destination
                else ""
            )
    return out


def what_leaves(folder: str, text_for: Callable[..., str], with_commit: bool = False) -> str:
    """For the card before a git push: which commits it is.

    Only looks, and only in a folder on this PC. with_commit: before it, the series makes another
    commit.
    """
    if with_commit:
        return f"{what_leaves(folder, text_for)}\n{text_for('befehl.push_dazu')}"

    def git(*parts: str) -> str:
        return subprocess.run(
            ["git", "-C", folder, *parts],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
        ).stdout.strip()

    sentence = text_for("befehl.push")
    if not folder or re.match(r"[\\/]{2}|[\\/]\?\?", folder) or not os.path.isdir(folder):
        return f"{sentence} {text_for('befehl.push_unklar')}"
    try:
        upstream, lines = (
            git("rev-parse", "--abbrev-ref", "@{upstream}"),
            git("log", "--oneline", "--no-decorate", "@{upstream}..HEAD").splitlines(),
        )
    except (OSError, subprocess.SubprocessError):
        return f"{sentence} {text_for('befehl.push_unklar')}"
    if not lines:
        return f"{sentence} {text_for('befehl.push_nichts', wohin=upstream)}"
    more = [f"... {len(lines) - 8}"] if len(lines) > 8 else []
    return "\n".join(
        [
            f"{sentence} {text_for('befehl.push_was', n=len(lines), wohin=upstream)}",
            *lines[:8],
            *more,
        ]
    )


def redefines(command: str) -> bool:
    """Can a known name ("ls") do something else afterwards?"""
    return bool(
        re.search(
            r"alias|\b[sn]al\b|function|\beval\b|\biex\b|invoke-expression|doskey|\$?profile|"
            r"\bfilter\b|import-module|\bipmo\b|\bsource\b|^\s*\.\s|\$env:path|\bpath=|"
            r"\bset\s+path|activate|\(\)\s*\{",
            command,
            re.I,
        )
    )
