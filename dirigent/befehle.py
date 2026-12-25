"""Befehle im Terminal: Was darf ohne Karte laufen? Ausgeführt wird hier nichts.

Reine Logik ohne Windows. Vier Urteile, in dieser Reihenfolge:
- "heikel": löscht oder überschreibt, schickt hinaus (git push, npm publish, curl -d), braucht Administratorrechte, ändert Registry oder Dienste, fährt herunter, führt
  Heruntergeladenes aus oder enthält ein Geheimnis. Immer eine Karte, auch wenn der Nutzer es selbst gesagt hat.
- "liest": steht auf einer kurzen, geprüften Liste, mit geprüften Schaltern, ohne ein Zeichen, das etwas anderes daraus machen könnte. Keine Karte.
- "genannt": Der Nutzer hat genau diesen Befehl in seinem Auftrag gesagt oder getippt, mit allen Schaltern und Zielen. Verglichen wird nur mit seinem Satz, nie mit
  dem, was im Terminal oder sonst auf dem Bildschirm steht.
- "neu": alles andere. Eine Karte für die ganze Reihe.
"""
from __future__ import annotations

import ntpath
import os
import posixpath
import re
import subprocess
import unicodedata
from dataclasses import dataclass, replace

from . import aufraeumen, gitordner
from .ablaeufe import SCHLUESSEL
from .pfoertner import glatt, zahlungsdaten

HOECHSTENS, LAENGE_MAX, ZUSAMMEN_MAX = 12, 500, 1500  # Befehle je Reihe, Zeichen je Befehl, Zeichen auf der Karte

# -- Heikel ------------------------------------------------------------------------------------------------------------------------
_ANFANG = r"(?:^|[;|&({\n\"'=]\s*|\b(?:sudo|cmd(?:\.exe)?\s+/[ck]|xargs|exec|call|start|then|do)\s+)"
# Diese Wörter zählen überall im Befehl, auch in Anführungszeichen und hinter einer Pipe
_UEBERALL = re.compile(
    r"(?<![\w-])(?:remove-\w+|clear-(?:content|recyclebin|item\w*|disk|eventlog)|uninstall(?:-\w+)?|format-volume|initialize-disk|(?:set|add)-content|out-file|copy-item|move-item|set-item|"
    r"rm|rmdir|rmi|del|delete|destroy|erase|shred|mkfs\S*|dd|truncate|diskpart|cipher|"
    r"runas|sudo|gsudo|doas|set-executionpolicy|regedit|new-itemproperty|set-itemproperty|rename-itemproperty|"
    r"(?:stop|start|restart|set|new|suspend|resume)-service|stop-process|taskkill|schtasks|(?:un)?register-\w+|new-localuser|set-localuser|add-localgroupmember|"
    r"bcdedit|vssadmin|wmic|netsh|icacls|takeown|attrib|(?:set|add)-mppreference|shutdown|restart-computer|stop-computer|logoff|"
    r"iex|invoke-expression|invoke-command|start-bitstransfer|certutil|mshta|rundll32|regsvr32|bitsadmin|installutil|msiexec|cmdkey|net\s+(?:user|localgroup|start|stop|share|use)|"
    r"add-type|\[system\.|\[io\.|\[convert\]|downloadstring|downloadfile)(?![\w-])"
    r"|\.delete\(|::delete|os\.(?:remove|unlink|rmdir|system)|rmtree|unlink\(|-verb\s+runas|hk(?:lm|cu|cr|u):|registry::|(?<!\d)>|\btee\b", re.I)
# Diese nur dort, wo ein Befehl beginnt: "npm run format" formatiert Code
_AM_ANFANG = re.compile(_ANFANG + r"(?:format|sc(?:\.exe)?|reg(?:\.exe)?|ri|rd|rp|rnp|clc|cli|clp|ac|si|sp|cp|copy|cpi|mv|move|mi|kill|spps|sasv|spsv|icm|net|at|ni\s+-force|del)(?![\w-])", re.I)
_GIT = re.compile(r"\bgit\b.*?(?<![\w-])(?:push|clean|restore|rebase|filter-branch|filter-repo|gc|prune|update-ref|reflog\s+(?:delete|expire)|stash\s+(?:drop|clear)|rm|send-email|"
                  r"reset(?=.*--(?:hard|merge|keep))|checkout(?=\s+(?:.*\s)?(?:--(?:\s|$)|\.(?:\s|$)|-f\b|--force))|(?:branch|tag)(?=.*\s(?:-d|-D|-f|--delete|--force)\b)|config)(?![\w-])", re.I)
_GEWALT = re.compile(r"(?<!\S)(?:--force\S*|-force|--amend|--hard|/mir|/purge|/mov|/y|--delete\S*|--no-preserve-root|--yes-i-\S+|-delete)(?!\S)", re.I)
_KODIERT = re.compile(r"(?<![\w-])(?:powershell|pwsh)(?:\.exe)?(?![\w-]).*\s[-/\u2013\u2014\u2015](?:e|ec|en|enc\w*)(?=[\s:]|$)", re.I)  # PowerShell nimmt jede Abkürzung von -EncodedCommand; "pip install -e ." ist etwas anderes
# Aus dem Netz geholt und gleich ausgeführt, oder aus dem Ordner für Heruntergeladenes gestartet
_NETZ = re.compile(r"(?<![\w-])(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)(?:\.exe)?(?![\w-])", re.I)
_LADEN = re.compile(r"[\\/ ](?:downloads?|temp|tmp)(?:[\\/]|$)", re.I)
_STARTET = re.compile(rf"(?:{_ANFANG}(?:&\s*)?[\"']?[^\s\"']*(?:\.(?:exe|msi|bat|cmd|ps1|vbs|js|jar|scr|sh))\b)|(?<![\w-])(?:start(?:-process)?|saps|ii|invoke-item|explorer|python3?|py|node|bash|sh|pwsh|powershell|"
                      r"npm|npx|pnpm|yarn|bun|deno|pip3?|uvx?|make|cargo|dotnet|pytest)(?:\.exe)?\s", re.I)
# Hinaus ins Netz, ausser auf den eigenen PC: Hochladen mit curl und Invoke-RestMethod (-d, -F und -T nur so geschrieben, -f heisst dort etwas anderes) und Veröffentlichen
_HINAUF = re.compile(r"(?<!\S)(?:-[A-Za-z]{0,3}[dFT](?![A-Za-z-])|(?i:-X\s?(?:post|put|patch|delete)|--(?:data|form|json|upload-file|post-(?:data|file)|body-(?:data|file))(?![A-Za-z])|--(?:method|request)[= ]\s*(?:post|put|patch|delete)|"
                     r"-(?:infile|body|form)(?![\w-])|-method[: ]\s*(?:post|put|patch|delete)))")
_LOKAL, _FERN = re.compile(r"(?<![\w.@-])(?:localhost|127\.0\.0\.1|\[::1\])(?=[:/\s\"']|$)", re.I), re.compile(r"https?://(?!(?:localhost|127\.0\.0\.1|\[::1\])(?:[:/\s\"']|$))", re.I)
_HINAUS = re.compile(r"(?<![\w-])(?:(?:npm|pnpm|yarn|bun|uv|cargo|poetry|hatch|flit|vsce)\s+(?:run\s+)?publish|twine\s+upload|docker\s+(?:image\s+|compose\s+)?push|scp|sftp|ftp|rclone|rsync(?=\s.*\S:)|send-mailmessage|"
                     r"gh\s+(?:gist|pr|release|issue|repo)\s+(?:create|comment|merge|close|edit|upload|review)|wrangler\s+(?:deploy|publish)|(?:vercel|netlify)\s+deploy)(?!\S)", re.I)
# Dateien, deren Inhalt niemand sehen soll, und Schlüssel im Befehl selbst
_GEHEIME_DATEI = re.compile(r"\.env\b|secret|passw|kennw|credential|zugangsdat|token|schl(?:ü|ue)ssel|(?<![a-z])key(?:s|store|ring)?(?![a-z])|apikey|id_(?:rsa|dsa|ecdsa|ed25519)|\.(?:pem|pfx|p12|kdbx?|ppk|key|asc|gpg|ovpn)\b|"
                            r"\.(?:ssh|aws|gnupg|azure|kube|netrc|npmrc|pypirc|git-credentials|docker)\b|cookies|login\s?data|wallet|(?<![a-z])vault|consolehost_history|_history\b", re.I)
_PASSWORT_SCHALTER = re.compile(r"(?<!\S)(?:--?(?:password|passwd|pass|pwd|token|secret|api-?key|identity-?file)(?![\w-])|-i\s+\S*(?:ssh|id_))|:[^\s/@]+@", re.I)


def heikel(befehl: str, titel: str = "", ordner: str = "") -> str:
    """Der Grund, warum dieser Befehl immer eine Karte braucht, sonst ''. titel: des Fensters, ordner: wo das Terminal gerade steht."""
    b = re.sub(r"[`^]", "", befehl)  # r`m und r^m sind rm
    if re.match(r"\s*git\s+commit\b", b) and not re.search(r"[;&|$`]", befehl):  # was in der Nachricht steht, führt niemand aus, ausser bash: "`rm x`"
        b = re.sub(r"((?:^|\s)(?:-\w*m|--message)[ =]*)(?:\"[^\"]*\"|'[^']*')", r"\1Text", b)
    b = f"{b}\n{re.sub(chr(34) + '|' + chr(39), '', b)}"  # git "push" und r"m" sind git push und rm
    if glatt(titel).startswith(("administrator", "admin:", "als administrator")) or re.search(r"\badministrator:", glatt(titel)):
        return "admin"
    ohne_hash = re.sub(r"\b[0-9a-f]{7,40}\b", "", b) if re.match(r"\s*git\b", b) else b
    if zahlungsdaten(b) or SCHLUESSEL.search(ohne_hash) or _GEHEIME_DATEI.search(b) or _PASSWORT_SCHALTER.search(b) or re.match(r"\s*(?:mysql|psql|sshpass|net\s+use)\b.*\s-p", b, re.I):
        return "geheim"
    if _GIT.search(b):
        return "push" if re.search(r"\bpush\b", b, re.I) else "loescht"
    if _NETZ.search(b) and re.search(r"[|;&(]|-outfile|(?<!\S)-o\b|>", b, re.I) or _STARTET.search(b) and (_LADEN.search(b) or _LADEN.search(ordner + "\\")):
        return "geladen"
    if _HINAUS.search(b) or _NETZ.search(b) and _HINAUF.search(b) and (_FERN.search(b) or not _LOKAL.search(b)):
        return "hinaus"
    if _UEBERALL.search(b) or _AM_ANFANG.search(b) or _GEWALT.search(b) or _KODIERT.search(b):
        return "loescht"
    return ""


# -- Liest nur ---------------------------------------------------------------------------------------------------------------------
# Kein Zeichen, mit dem sich etwas verketten, umleiten, ersetzen oder ausrechnen lässt; auch keine typografischen Striche und Anführungszeichen, die PowerShell wie die
# gewöhnlichen liest
_EINFACH = re.compile(r"^[A-Za-z0-9äöüÄÖÜßéèàç _\-./\\:,=~*?+\"']+$")
_PFAD_NIE = re.compile(r"^[\\/]{2}|^[\\/]\?\?|::|^\w{2,}:|://")  # Netzpfade ("\\\\x", aber auch "\\/x" und "\\??\\UNC") melden diesen PC bei einem fremden Rechner an, "Env:" zeigt Geheimnisse
_SCHALTER = re.compile(r"^(?:--?[A-Za-z][\w-]*|-\d+|/[A-Za-z?](?::?[\w-]*)?)$")
_ORDNER_ZEIGEN = frozenset("ls dir gci get-childitem".split())
_DATEI_ZEIGEN = frozenset("cat type gc get-content".split())
_CMD_SELBST = frozenset("dir type cls ver cd chdir".split())  # alles andere sucht cmd zuerst im Ordner, in dem es steht: Dort könnte eine ls.bat liegen
_OHNE_ALLES = frozenset("pwd get-location gl cls clear clear-host hostname whoami get-date ver systeminfo tasklist get-process gps ps get-service gsv get-psdrive get-volume get-host nvidia-smi ipconfig".split())
_MIT_PFAD = frozenset("cd chdir set-location sl test-path get-item gi get-command gcm where.exe which get-filehash".split())
# Nie cargo, rustc, dotnet und pytest: Die laden schon für --version etwas aus dem Ordner (rust-toolchain.toml, global.json, conftest.py)
_FRAGT_VERSION = {**dict.fromkeys("git python python3 py pip pip3 uv node npm npx docker code gh ruff cmake gcc make pwsh ollama claude winget java go ffmpeg".split(), {"--version", "--help"})}
_FRAGT_VERSION |= {"node": {"--version", "--help", "-v"}, "npm": {"--version", "--help", "-v"}, "python": {"--version", "--help", "-V"}, "py": {"--version", "--help", "-V"}, "java": {"-version", "--version"},
                   "go": {"version"}, "ffmpeg": {"-version"}, "winget": {"--version", "--help", "-v"}}
_ZEIGT = {("pip", "list"), ("pip", "freeze"), ("pip3", "list"), ("uv", "pip", "list"), ("npm", "ls"), ("npm", "list"), ("winget", "list"), ("ollama", "list"), ("ollama", "ps"), ("docker", "ps"), ("docker", "images")}
_LOG = {"--oneline", "--stat", "--graph", "--all", "--decorate", "--name-only", "--name-status", "--no-merges", "--reverse", "--shortstat", "-p", "--patch", "-n", "-s", "-w", "--summary", "--no-pager"}
_GIT_LIEST = {
    "status": {"-s", "--short", "-b", "--branch", "-sb", "-u", "-uno", "--long", "-v", "--ignored", "--porcelain"}, "log": _LOG, "show": _LOG, "diff": _LOG | {"--cached", "--staged", "--word-diff"},
    "ls-files": {"-m", "-o", "--others", "--exclude-standard", "--modified"}, "blame": set(), "shortlog": {"-s", "-n", "-sn"}, "describe": {"--tags", "--always"},
    "rev-parse": {"--show-toplevel", "--abbrev-ref", "--short", "--is-inside-work-tree"}}
_LIEST_ORDNER = re.compile(r"\s*(?:git|uv)\s", re.I)  # git startet, was in .git/config steht (core.fsmonitor), uv die Umgebung im Ordner: In einem entpackten Archiv sind das fremde
_GIT_NUR_SCHALTER = {"branch": {"-a", "-r", "-v", "-vv", "--list", "--show-current", "--all", "--remotes", "--merged", "--no-merged"}, "remote": {"-v"}, "tag": {"-l", "--list"}, "reflog": set()}


def woerter(befehl: str, shell: str = "") -> list[str] | None:
    """Die Wörter des Befehls, wie die Shell sie trennt, ohne Anführungszeichen; None, wenn eines offen bleibt. shell: Ist sie bekannt, zählt auch, was dort ein Anführungszeichen
    aufhebt (\\" in bash, `" in PowerShell)."""
    aus, wort, zeichen, da, hebt_auf = [], "", "", False, {"bash": "\\", "powershell": "`"}.get(shell, "")
    folge = iter(befehl.strip())
    for z in folge:
        if z == hebt_auf and zeichen != "'":
            if (z := next(folge, None)) is None:  # am Ende: Die Shell wartet auf die nächste Zeile
                return None
            wort, da = wort + z, True
        elif zeichen:
            if z == zeichen:
                zeichen = ""
            else:
                wort += z
        elif z in "\"'":
            zeichen, da = z, True
        elif z.isspace():
            if wort or da:
                aus.append(wort)
            wort, da = "", False
        else:
            wort += z
    if zeichen:
        return None
    return aus + ([wort] if wort or da else [])


def _pfade(teile: list[str], stern: bool = True) -> bool:
    teile = [x for t in teile for x in t.split(",")]  # "a,b" sind für PowerShell zwei
    return all(t and not _PFAD_NIE.search(t) and "=" not in t and not t.startswith("-") and (stern or not re.search(r"[*?]", t)) for t in teile)


def liest(befehl: str, shell: str) -> bool:
    """Zeigt dieser Befehl sicher nur etwas an?"""
    if not _EINFACH.match(befehl) or shell not in ("powershell", "cmd", "bash") or (w := woerter(befehl, shell)) is None or not w or _GEHEIME_DATEI.search(befehl):
        return False
    name, rest = w[0].lower(), w[1:]
    if shell == "cmd" and name not in _CMD_SELBST:
        return False
    schalter, ziele = [t for t in rest if _SCHALTER.match(t)], [t for t in rest if not _SCHALTER.match(t)]
    if name in _ORDNER_ZEIGEN:
        return _pfade(ziele)
    if name in _DATEI_ZEIGEN:  # genau bekannte Dateien: hinter einem Stern könnte auch die mit den Schlüsseln stecken
        zahlen = {"-totalcount", "-tail", "-head", "-first", "-last"}
        return bool(ziele) and _pfade(ziele, stern=False) and not re.search(r"appdata|ntuser", befehl, re.I) and all(s.lower() in zahlen | {"-raw", "-encoding", "-n"} for s in schalter)
    if name in _OHNE_ALLES:
        return not rest or (name == "ipconfig" and [t.lower() for t in rest] == ["/all"])
    if name in _MIT_PFAD:
        return len(ziele) <= 1 and _pfade(ziele) and all(s.lower() in ("/d", "-path", "-literalpath", "-name") for s in schalter) and not (name in ("cd", "chdir") and rest == ["-"])
    if name == "git" and rest and rest != ["--version"]:
        return _git_liest([t for t in rest if t != "--no-pager"])
    if name in _FRAGT_VERSION and len(rest) == 1 and rest[0] in _FRAGT_VERSION[name]:
        return True
    return any(tuple([name, *rest][:len(z)]) == z and all(t in ("-a", "-g", "--all") or re.fullmatch(r"--depth=\d+", t) for t in [name, *rest][len(z):]) for z in _ZEIGT)


def _git_liest(rest: list[str]) -> bool:
    if not rest or rest[0].startswith("-"):  # "git -c core.pager=..." führt aus, was dahinter steht
        return False
    unter, rest = rest[0], rest[1:]
    if unter in _GIT_NUR_SCHALTER:
        return all(t in _GIT_NUR_SCHALTER[unter] for t in rest)
    if unter == "stash":
        return rest == ["list"]
    if unter not in _GIT_LIEST:
        return False
    return all(t in _GIT_LIEST[unter] or re.fullmatch(r"-\d{1,4}|-n\d{1,4}|--max-count=\d{1,4}|--(?:since|until|author|grep)=[\w .:@+-]+", t) or t == "--" or
               (not t.startswith("-") and not any(_PFAD_NIE.search(re.sub(r"^[\w./~-]+:(?=[\w.])", "", x)) for x in t.split(","))) for t in rest)


# -- Vom Nutzer genannt ------------------------------------------------------------------------------------------------------------
_GESPROCHEN = [(re.compile(rf"(?<!\w)(?:{w})(?!\w)", re.I), z) for w, z in (
    (r"minus minus|doppel ?minus|dash dash|double dash", " -- "), (r"punkt punkt|dot dot", " .. "), (r"minus(?:zeichen)?|bindestrich|dash|hyphen", " - "), (r"unterstrich|underscore", " _ "),
    (r"backslash|rückwärts ?schrägstrich", r" \ "), (r"schrägstrich|slash", " / "), (r"doppelpunkt|colon", " : "), (r"punkt|dot", " . "), (r"stern(?:chen)?|asterisk", " * "), (r"tilde", " ~ "),
    (r"gleichheitszeichen|istgleich|equals", " = "), (r"klammeraffe", " @ "))]
_STUECK = re.compile(r"\.\.|--|[^\W_]+|[^\s\w]|_")
_WEICH = frozenset("- -- _ / \\ . : \" '".split())  # verbinden nur, was ein Wort ist: "mein-projekt" und "Mein Projekt" sind dasselbe
_SATZENDE = re.compile(r"(?<=[\w)\"'`»*])[.!?]+(?=\s|$)|;|\n")
# Davor darf im selben Teilsatz nur stehen, womit man um einen Befehl bittet, danach nur, womit einer aufhört
_VORHER = re.compile(r"(?:(?:\d+[.)]|[-*\u2022\u00bb\u00ab\"'`:,(]|(?:kannst|könntest|können|könnten|du|sie|bitte|mal|mir|jetzt|dann|danach|und|zuerst|erst|als|nächstes|erstens|zweitens|drittens|führe?|mache?|"
                     r"machst|tippe?|gib|lass|starte?|öffne|geh|gehe|run|execute|type|do|start|open|den|die|das|der|dem|einen|befehle?n?|folgende[ns]?|nacheinander|im|in|auf|an|terminal|powershell|konsole|shell|cmd|"
                     r"prompt|eingabeaufforderung|ein|aus|noch|schnell|einfach|hier|dort|morph|morph|hey|ok|okay|ja|yes|please|can|could|you|the|commands?|following|first|next|also|so|nun|wieder|einmal|nochmal|"
                     r"ich|will|möchte|dass|and|then|now|me|für|mich|for|it|es|zum|schluss|finally|anschliessend|ausführen|eingeben|befehl\w*\s+(?:ist|heisst|heißt|lautet)|command\s+is|"
                     r"(?:im|in|bei)\s+(?:(?:dem|der|den|meinem|the|my)\s+)?(?:(?:ordner|projekt|repo|folder|project)\s+)?[\w-]+(?:\s+(?:ordner|projekt|repo|folder|project))?)(?![\w-]))\s*)*", re.I)
_NACHHER = re.compile(r"[.:](?=\s|$)|\s*(?:$|[,!?)\u00bb\"'`]|(?:und|dann|danach|and|then|anschliessend|aus|ein|laufen|ausführen|ausführst|eingeben|mache?n?|machst|im|in|ins|bitte|mal|jetzt|noch|für|for|please|nacheinander|now)(?!\w))", re.I)
_TEILER = re.compile(r"[,:](?=\s)|(?<![\w-])(?:und|dann|danach|anschliessend|and|then)(?![\w-])", re.I)
_UNSICHER = re.compile(r"(?<!\w)(?:nicht|nie|kein\w*|ohne|bevor|wenn|falls|sobald|ob|oder|statt|sondern|vielleicht|eventuell|lieber|not|don'?t|never|without|before|if|unless|when|or|instead|maybe)(?!\w)", re.I)
_BITTET = re.compile(r"\W*(?:(?:morph|morph|hey|ok|okay|und|dann)\W+)*(?:kannst|könntest|können|könnten|würdest|can|could|would)\b", re.I)
_FRAGT_NACH = re.compile(r"(?<!\w)(?:erklär\w*|was|warum|wieso|wie|zeig\w*|explain|what|why|how)(?!\w)", re.I)
_TUT = re.compile(r"(?<!\w)(?:führe?|mache?|machst|tippe?|gib|lass|starte?|run|execute|type|do|start)(?!\w)", re.I)
# Damit ist der Befehl nur ein Text: "Übersetze: npm publish", "Such im Browser nach: pip install foo"
_NUR_TEXT = re.compile(r"(?<!\w)(?:übersetz\w*|such(?:e|en)?|google|recherchier\w*|lies|lese|kopier\w*|buchstabier\w*|sprich|zeichne|translate|search|look\s+(?:up|for)|read|spell|draw)(?!\w)", re.I)
_AN_JEMANDEN = re.compile(r"(?<!\w)(?:schreib\w*|sage?|antworte\w*|frage?|notier\w*|write|tell|ask|reply)(?!\w)", re.I)
_ORT = r"(?:terminal|powershell|konsole|shell|cmd|eingabeaufforderung)(?!\w)"
_TERMINAL = re.compile(rf"(?<!\w){_ORT}", re.I)
_INS_TERMINAL = re.compile(rf"\w+\s+(?:(?:mir|bitte|mal|jetzt|das|please)\s+)*(?:im|ins|in|into)\s+(?:(?:die|das|der|dem|the|my)\s+)?{_ORT}", re.I)  # "Schreib in die Konsole: git status"


@dataclass(frozen=True)
class _Soll:
    """Ein Stück des Befehls: im_wort: gehört zum selben Wort wie das davor. strich: Der Schalter beginnt mit einem Strich."""
    text: str
    im_wort: bool = False
    strich: bool = False
    fuge: str = ""  # was im Befehl zwischen diesem Stück und dem davor steht ("a.py": ".")


def _soll(befehl: str) -> list[_Soll]:
    """Was der Nutzer davon gesagt haben muss. Was nur verbindet (Striche im Wort, "-" vor einem Schalter, ".\\" davor), fehlt; ein Zeichen für sich ("git add .") nie."""
    aus: list[_Soll] = []
    for n, wort in enumerate(woerter(befehl) or []):
        klein = wort.lower()
        if n or re.search(r"\.\w{1,4}$", klein):  # ".\npm" ist ein anderes Programm als npm, ".\build.ps1" aber nur, wie PowerShell build.ps1 startet
            klein = re.sub(r"^\.[\\/](?=\w)", "", klein)
        strich = re.match(r"--?(?=\w)", klein)
        stuecke = _STUECK.findall(klein[strich.end():] if strich else klein)
        allein, erstes, fuge = not any(z.isalnum() for z in klein), True, ""
        for i, z in enumerate(stuecke):
            if z in _WEICH and not allein and not (i == 0 and z in ("/", "\\", ".")):  # ein Schrägstrich ganz vorn heisst: oben im Laufwerk
                fuge += z
                continue
            aus.append(_Soll(z, not erstes, bool(strich) and erstes, fuge))
            erstes, fuge = False, ""
    return aus


def genannt(befehl: str, satz: str) -> bool:
    """Hat der Nutzer in seinem Auftrag genau diesen Befehl genannt, mit allem, was dazugehört, und nichts weggelassen?"""
    soll = _soll(befehl)
    if not soll or not satz:
        return False
    for muster, zeichen in _GESPROCHEN:
        satz = muster.sub(lambda m, z=zeichen: z, satz)
    ab = 0
    for ende in [*_SATZENDE.finditer(satz), None]:
        bis = ende.start() if ende else len(satz)
        if _im_satz(satz[ab:bis], "?" in ende[0] if ende else False, soll, satz[:ab]):
            return True
        ab = ende.end() if ende else bis
    return False


def _im_satz(teil: str, frage: bool, soll: list[_Soll], davor: str) -> bool:
    ist = [(m[0].lower(), m.start(), m.end()) for m in _STUECK.finditer(teil)]
    for i in range(len(ist)):
        if (treffer := _passt(ist, i, soll)) is None:
            continue
        vorn, hinten = treffer
        vorher = _TEILER.split(teil[:vorn])[-1].strip()
        if not _VORHER.fullmatch(vorher) or not _NACHHER.match(teil[hinten:]) or _UNSICHER.search(teil[:vorn] + " " + teil[hinten:]):
            continue
        if frage and not _BITTET.match(teil) or _FRAGT_NACH.search(teil[:vorn]):
            continue
        if _nur_text(teil, vorn, vorher, davor):
            continue
        return True
    return False


def _nur_text(teil: str, vorn: int, vorher: str, davor: str) -> bool:
    """Soll der Befehl nur geschrieben, gesucht oder übersetzt werden ("Schreib Tom den Befehl: git pull")? Danach neu angesetzt ("... und führ git pull aus") ist er wieder einer."""
    trenner = [m[0].strip().lower() for m in _TEILER.finditer(teil[:vorn])]
    neu = bool(trenner) and trenner[-1] != ":" and bool(_TUT.search(vorher))
    schreibt = [m for m in _AN_JEMANDEN.finditer(davor + teil[:vorn])]
    if schreibt and not _INS_TERMINAL.match(davor + teil[:vorn], schreibt[-1].start()):
        if schreibt[-1].start() < len(davor):  # in einem Satz davor: Dieser hier muss sagen, dass er das Terminal meint
            return not _TERMINAL.search(teil)
        return not neu
    return bool(_NUR_TEXT.search(teil[:vorn])) and not neu and not (trenner and trenner[-1] in ("dann", "danach", "anschliessend", "then"))


def _gleiche_fuge(gesagt: str, fuge: str) -> bool:
    """Striche und Schrägstriche untereinander verwechselt die Erkennung gern; "a_py" ist aber nie "a.py"."""
    return any(gesagt in art and any(z in art for z in fuge) for art in (("-", "--", "_"), ("/", "\\"), (".",), (":",)))


def _passt(ist: list, i: int, soll: list[_Soll]) -> tuple[int, int] | None:
    """Steht der Befehl ab diesem Stück lückenlos da? Von wo bis wo."""
    vorn, ende = ist[i][1], ist[i][2]
    if i and ist[i - 1][2] == vorn and ist[i - 1][0] not in ('"', "'", "`", "(", "\u00ab", "\u00bb"):  # mitten in einem längeren Wort
        return None
    for n, s in enumerate(soll):
        while i < len(ist) and ist[i][0] != s.text and ist[i][0] in _WEICH:
            zusammen = n == 1 and ist[i][0] == "-" and ist[i][1] == ende  # Die Erkennung schreibt "Git-Status"
            if not (s.im_wort and _gleiche_fuge(ist[i][0], s.fuge) or ist[i][0] in ('"', "'") or (s.strich and ist[i][0] in ("-", "--")) or zusammen):
                return None
            i += 1
        if i >= len(ist) or ist[i][0] != s.text:
            return None
        ende, i = ist[i][2], i + 1
    while i < len(ist) and ist[i][0] in ('"', "'") and ist[i][1] == ende:
        ende, i = ist[i][2], i + 1
    return vorn, ende


# -- Die leere Eingabezeile --------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Zeile:
    """Die leere Eingabezeile, an der das Terminal auf einen Befehl wartet."""
    text: str
    shell: str  # "powershell", "cmd" oder "bash"; "": eine eigene Eingabezeile ("❯"), dort liest nichts frei
    ordner: str
    wurzel: bool = False


_ZEILEN = (("powershell", re.compile(r"^(?:\([^)]*\)\s*)?PS (?P<ordner>[^>\n]+)>$")), ("cmd", re.compile(r"^(?:\([^)]*\)\s*)?(?P<ordner>[A-Za-z]:\\[^>\n]*)>$")),
           ("bash", re.compile(r"^(?:\([^)]*\)\s*)?[\w.-]+@[\w.-]+(?::|\s)(?P<ordner>[^$#\n]*)(?P<ende>[$#])$")),
           ("", re.compile(r"^(?!>+$|\.{3}$)(?P<ordner>.{0,160}?)(?P<ende>[>❯➜λ$%#])$")))


def zeile(text: str | None) -> Zeile | None:
    """Die letzte Zeile, wenn dort ein leeres "PS C:\\projekt>" steht und das Terminal also auf einen Befehl wartet. Läuft gerade ein Programm, fragt etwas nach
    oder hat jemand schon zu tippen begonnen: None."""
    letzte = next((z.strip() for z in reversed((text or "").splitlines()) if z.strip()), "")
    for shell, muster in _ZEILEN:
        if m := muster.match(letzte):
            return Zeile(letzte, shell, m["ordner"].strip(), m.groupdict().get("ende") == "#")
    return None


def _nach_prompt(text: str, davor: Zeile, befehl: str) -> list[int | None]:
    """Für jede Zeile, die mit dieser Eingabezeile beginnt, von oben nach unten: wo der Befehl dahinter endet; None: Dort steht etwas anderes. Nur am Anfang einer Zeile, denn
    das "$" in "echo $HOME" ist keine Eingabezeile. Lange Befehle brechen am Rand um, ein fehlendes Leerzeichen macht aber einen anderen daraus."""
    umbruch = r"(?:[^\S\n]*\n)?"
    muster = re.compile(r"\s*" + umbruch.join(re.escape(z) if z != " " else r"\s+" for z in " ".join(befehl.split())))
    return [m and m.end() for z in re.finditer(r"^[^\S\n]*" + re.escape(davor.text), text, re.M) for m in (muster.match(text, z.end()),)]


def steht_da(text: str | None, davor: Zeile, befehl: str) -> bool:
    """Steht nach der Eingabezeile wirklich dieser Befehl und nichts davor? Dahinter darf nur in PowerShell etwas stehen: Es schlägt grau vor, was es noch kennt; Enter nimmt das nicht."""
    ende = (_nach_prompt(text or "", davor, befehl) or [None])[-1]
    return ende is not None and (davor.shell not in ("cmd", "bash") or not text[ende:].strip())


def ausgabe_ab(text: str, davor: Zeile, befehl: str) -> int:
    """Wo beginnt, was dieser Befehl geschrieben hat? 0, wenn seine Zeile nicht mehr zu sehen ist."""
    return next((e for e in reversed(_nach_prompt(text, davor, befehl)) if e is not None and not text[e:].split("\n", 1)[0].strip()), 0)


def fragt_nach(text: str | None) -> bool:
    """Wartet dort ein Programm auf eine Eingabe ("Fortfahren? [Y/n]", "Password:", ">>>", ein Rahmen mit Eingabefeld), statt dass ein Befehl einfach noch läuft?"""
    letzte = [z.strip() for z in (text or "").splitlines() if z.strip()][-6:]
    return bool(letzte) and (bool(re.search(r"(?:[?:\]>\u276f]|\((?:y|j|yes|ja)(?:/\w+)?\)(?:\s*\w*)?)$", letzte[-1], re.I)) or any(re.search(r"[\u2502\u256d\u2570\u250c\u2514]", z) for z in letzte))


def will_terminal(satz: str, name: str) -> bool:
    """Verlangt sein eigener Satz ein Terminal ("Öffne PowerShell und führ git status aus")? Der Registrierungseditor ist keines."""
    return bool(re.search(r"(?<!\w)(?:terminal|power\s?shell|konsole|cmd|eingabeaufforderung|command prompt)(?!\w)", satz, re.I)) and not re.search(r"regedit|registr", name, re.I) and \
        not _UNSICHER.search(satz) and not _AN_JEMANDEN.search(satz) and ("?" not in satz or bool(_BITTET.match(satz)))


# -- Das Urteil ----------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Einordnung:
    """art: "liest" (läuft ohne Karte), "genannt" (läuft, kurz sichtbar), "neu" (braucht ein Ja) oder "heikel" (braucht immer ein Ja).
    grund: nur bei heikel: "loescht", "push", "hinaus", "admin", "geladen" oder "geheim"."""
    befehl: str
    art: str
    grund: str = ""
    ordner: str = ""  # wo das Terminal dann steht, soweit man es weiss
    ordnet: aufraeumen.Ordnet | None = None  # räumt er nur Dateien auf, ohne dass etwas verloren gehen kann? Zählt erst, wenn der Nutzer zu allem Ja sagte (machselber.Freibrief)


def ganz(befehl: str, shell: str = "") -> bool:
    """Ein ganzer Befehl in einer Zeile: Bei einem offenen Anführungszeichen oder einer Pipe am Ende wartet das Terminal auf mehr, und was dann kommt, prüfte niemand."""
    b = befehl.strip()
    return bool(b) and len(b) <= LAENGE_MAX and all(unicodedata.category(z) not in ("Cc", "Cf", "Zl", "Zp") for z in b) and woerter(b, shell) is not None and not re.search(r"[|&\\`^({\[,]$", b) and b.count("{") == b.count("}") and b.count("(") == b.count(")")


_WECHSELN = ("cd", "chdir", "sl", "set-location", "pushd", "push-location")
_WECHSELT = re.compile(r"(?:^|[;&|({]\s*)(?:cd|chdir|sl|set-location|pushd|push-location|popd|pop-location)(?![\w-])", re.I)


def wohin(befehl: str) -> str | None:
    """In welchen Ordner dieser Befehl wechselt; None: in keinen, "": Er wechselt, aber wohin, ist nicht sicher (popd, "cd -", mitten in einer Kette)."""
    if not _WECHSELT.search(befehl):
        return None
    w = woerter(befehl) or [""]
    if w[0].lower() in _WECHSELN and len(w) == 1:  # zeigt nur, wo es steht
        return None
    ziele = w[1:] if len(w) == 2 else [t for t in w[1:] if not _SCHALTER.match(t)]  # "cd /d" ist in bash ein Ordner
    return ziele[0] if w[0].lower() in _WECHSELN and len(ziele) == 1 and ziele[0] not in ("-", "+") and not re.search(r"[;&|(]", befehl) else ""


_PROGRAMM = re.compile(r"(?:git(?!hub)|npm|npx|pnpm|yarn|bun|deno|node|uvx?|pip3?|python3?|py|pytest|make|cargo|dotnet|docker|go|java|gradle|mvn|gh|code|cmake|ruff)")
_STELLE = frozenset("in im ins into ordner projekt repo repository verzeichnis folder directory project von vom bei beim für fürs for nach zu zum zur to of from at unter clone".split())


def _ortsworte(satz: str) -> set[str]:
    """Die Wörter, mit denen er einen Ordner meinen kann: alle ausser denen, die zu einem Befehl gehören. In "Führ npm test aus" ist "test" kein Ordner, in "npm test im Ordner test" schon."""
    aus: set[str] = set()
    for teil in re.split(r"[.!?;:,](?=\s|$)|\n|(?<![\w-])(?:und|dann|danach|and|then)(?![\w-])", satz.lower()):
        worte, im_befehl = re.findall(r"[^\W_]+", teil), False
        beginnt = {w for w in worte if _PROGRAMM.fullmatch(w)} or {"führ", "führe", "run", "execute"}  # "Führ deploy test aus": ein Programm, das hier niemand kennt
        for wort in worte:
            im_befehl = wort not in _STELLE and (im_befehl or wort in beginnt)
            if not im_befehl:
                aus.add(wort)
    return aus


def wechselt(befehl: str, satz: str) -> bool | None:
    """Wechselt dieser Befehl in einen Ordner, den der Nutzer nicht meinte? None: kein Wechsel. "Geh in den Dirigent-Ordner" nennt C:\\Users\\...\\dirigent."""
    if (ziel := wohin(befehl)) is None:
        return None
    letzter = re.findall(r"[^\W_]+", re.split(r"[\\/]", ziel.rstrip("\\/"))[-1].lower())
    return not genannt(befehl, satz) and not (letzter and set(letzter) <= _ortsworte(satz))


def _dann_in(ordner: str, ziel: str, shell: str) -> str:
    """Wo das Terminal nach "cd ziel" steht. "~" ist überall ausser in cmd der eigene Ordner, und bash schreibt "/"."""
    if shell == "bash":
        return ziel if ziel.startswith("~") else posixpath.normpath(posixpath.join(ordner, ziel))
    if shell != "cmd" and re.match(r"~(?=[\\/]|$)", ziel):
        ordner, ziel = os.path.expanduser("~"), ziel[1:].lstrip("\\/")
    return ntpath.normpath(ntpath.join(ordner, ziel))


def einordnen(befehle: list[str], satz: str, wo: Zeile | None, titel: str = "", veraendert: bool = False, fremd: bool = False, platte: aufraeumen.Platte | None = None) -> list[Einordnung]:
    """Jeder Befehl für sich, der Reihe nach. satz: der Auftrag im Wortlaut des Nutzers. wo: die leere Eingabezeile; ohne sie liest nichts frei. titel: des Fensters.
    veraendert: Im Terminal wurde schon ein Name umdefiniert. fremd: Es steht in einem Ordner, den der Nutzer nicht meinte; "npm test" ist dort nicht das npm test, das er wollte. Definiert einer der
    Befehle selbst etwas um oder wechselt er den Ordner, gilt das ab dem nächsten. platte: nur wenn gefragt ist, welche bloss Dateien ordnen."""
    aus, ordner = [], wo.ordner if wo else ""
    platte = replace(platte, angelegt=set(platte.angelegt)) if platte is not None else None
    for befehl in (b.strip() for b in befehle):
        grund = heikel(befehl, titel, ordner) or ("admin" if wo is not None and wo.wurzel else "")
        frei = wo is not None and not veraendert and liest(befehl, wo.shell) and not (_LIEST_ORDNER.match(befehl) and (_LADEN.search(ordner + "\\") or re.match(r"\s*git\s+(?!--(?:version|help)\s*$)", befehl, re.I) and gitordner.startet_mehr(ordner, wo.shell)))
        art = "heikel" if grund else "liest" if frei else "genannt" if genannt(befehl, satz) and not fremd and ganz(befehl, wo.shell if wo else "") else "neu"
        ordnet = aufraeumen.ordnet(befehl, wo.shell, ordner, platte) if platte is not None and wo is not None and not veraendert and grund in ("", "loescht") and art != "liest" and ganz(befehl, wo.shell) else None
        if ordnet is not None:  # der nächste verschiebt vielleicht in den Ordner, den dieser anlegt
            platte.angelegt |= {ntpath.normcase(p) for p in ordnet.neue}
        aus.append(Einordnung(befehl, art, grund, ordner, ordnet))
        veraendert = veraendert or definiert_um(befehl)
        if (anders := wechselt(befehl, satz)) is not None:
            ziel, fremd = wohin(befehl), anders
            ordner = _dann_in(ordner, ziel, wo.shell if wo is not None else "") if ziel else ""
    return aus


def was_hinausgeht(ordner: str, T, dazu: bool = False) -> str:
    """Für die Karte vor einem git push: welche Commits das sind. Sieht nur nach, und nur in einem Ordner auf diesem PC. dazu: Davor hält die Folge noch einen Commit fest."""
    if dazu:
        return f"{was_hinausgeht(ordner, T)}\n{T('befehl.push_dazu')}"

    def git(*teile: str) -> str:
        return subprocess.run(["git", "-C", ordner, *teile], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=2, stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=True).stdout.strip()
    satz = T("befehl.push")
    if not ordner or re.match(r"[\\/]{2}|[\\/]\?\?", ordner) or not os.path.isdir(ordner):
        return f"{satz} {T('befehl.push_unklar')}"
    try:
        wohin, zeilen = git("rev-parse", "--abbrev-ref", "@{upstream}"), git("log", "--oneline", "--no-decorate", "@{upstream}..HEAD").splitlines()
    except (OSError, subprocess.SubprocessError):
        return f"{satz} {T('befehl.push_unklar')}"
    if not zeilen:
        return f"{satz} {T('befehl.push_nichts', wohin=wohin)}"
    mehr = [f"... {len(zeilen) - 8}"] if len(zeilen) > 8 else []
    return "\n".join([f"{satz} {T('befehl.push_was', n=len(zeilen), wohin=wohin)}", *zeilen[:8], *mehr])


def definiert_um(befehl: str) -> bool:
    """Kann danach ein bekannter Name ("ls") etwas anderes tun?"""
    return bool(re.search(r"alias|\b[sn]al\b|function|\beval\b|\biex\b|invoke-expression|doskey|\$?profile|\bfilter\b|import-module|\bipmo\b|\bsource\b|^\s*\.\s|\$env:path|\bpath=|\bset\s+path|activate|\(\)\s*\{", befehl, re.I))
