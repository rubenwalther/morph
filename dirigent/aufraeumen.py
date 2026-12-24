"""Dateien ordnen, ohne dass etwas verloren geht: verschieben, umbenennen, kopieren, Ordner anlegen. Nur nach "Ja zu allem" (machselber.Freibrief) läuft so etwas ohne eigene Karte.

Reine Logik, ausgeführt wird hier nichts. Es ist eine kurze Liste erlaubter Formen, keine Liste verbotener: Was nicht genau so aussieht, bekommt seine Karte wie immer.
- Ein Befehl (ordnet) darf nur Bekanntes enthalten, jeder Schalter ist aufgezählt. Überschreiben kann er nichts: PowerShell und cmd brechen ab, wenn es das Ziel schon gibt, bash nur mit -n.
  Wo ein Programm doch überschriebe (Copy-Item) oder nachfragte (move in cmd), muss auf der Platte zu sehen sein, dass dort noch nichts ist.
- Ein Ort (frei) liegt bei den Dateien des Nutzers auf diesem PC. Nie dort, wo etwas von selbst startet oder ein Programm nachsieht (Autostart, AppData, .ssh, PowerShell-Profil), nie in einem
  geteilten Ordner oder auf einem anderen Rechner (das hiesse senden), nie im Papierkorb und nie bei Morph selbst.
"""
from __future__ import annotations

import ntpath
import os
import re
import sys
from dataclasses import dataclass, field, replace

from .konfig import WURZEL
from .pfoertner import GELADENES, GETEILT, NUTZERORDNER, PAPIERKORB, STARTBAR

ANLEGEN, VERSCHIEBEN, UMBENENNEN, KOPIEREN, ANSEHEN = "anlegen", "verschieben", "umbenennen", "kopieren", "ansehen"

# Hier sucht Windows oder ein Programm von selbst nach Dateien: Etwas hineinzulegen gäbe ihm mehr, als der Nutzer meint
_NIE_ORT = re.compile(r"^(?:\..*|~.*|appdata|application data|lokale einstellungen|local settings|programdata|program files(?: \(x86\))?|programme(?: \(x86\))?|windows|winnt|system32|syswow64|startup|autostart|start ?menu|startmenü|"
                      r"(?:windows)?powershell|node_modules|site-packages|recovery|perflogs|system volume information|\$.*|"
                      r".*~\d+(?:\..*)?|box(?: sync)?|seafile|resilio sync|tresorit|creative cloud files.*|mega)$", re.I)  # "APPDAT~1" ist AppData; und Ordner, die andere mitlesen könnten
_NIE_NAME = re.compile(r"^(?:desktop\.ini|autorun\.inf|thumbs\.db|ntuser.*|.*profile\.ps1|\..*|(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?)$", re.I)
_WOLKE = re.compile(r"^onedrive(?: - .+)?$", re.I)


def _fest_verbaut(laufwerk: str) -> bool:
    """Ist das eine Platte in diesem PC? Ein verbundenes Netzlaufwerk oder ein Stick nicht."""
    if sys.platform != "win32":
        return False
    import ctypes
    return ctypes.windll.kernel32.GetDriveTypeW(laufwerk.rstrip("\\") + "\\") == 3


def _namen(ordner: str) -> list[str] | None:
    """Was in diesem Ordner liegt, None: Man sieht es nicht."""
    try:
        return os.listdir(ordner)
    except (OSError, ValueError):
        return None


@dataclass
class Platte:
    """Was auf diesem PC wo liegt; in den Tests eine nachgebaute. angelegt: Ordner, die er in diesem Auftrag selbst angelegt hat."""
    heim: str = field(default_factory=lambda: os.path.expanduser("~"))
    gibt_es: object = os.path.lexists
    ist_ordner: object = os.path.isdir
    echt: object = os.path.realpath
    namen: object = _namen
    fest: object = _fest_verbaut
    eigene: tuple[str, ...] = (str(WURZEL),)
    angelegt: set[str] = field(default_factory=set)

    def _teile(self, pfad: str) -> tuple[str, list[str]] | None:
        """("heim" oder das Laufwerk, die Ordner darunter) eines ganzen Pfads, None: nichts, was er anrührt."""
        p, heim = ntpath.normpath(pfad), ntpath.normpath(self.heim)
        lauf, rest = ntpath.splitdrive(p)
        if p.lower() == heim.lower():
            return "heim", []
        if p.lower().startswith(heim.lower().rstrip("\\") + "\\"):
            return "heim", p[len(heim.rstrip("\\")) + 1:].split("\\")
        if re.fullmatch(r"[A-Za-z]:", lauf) and lauf.lower() != ntpath.splitdrive(heim)[0].lower() and rest.startswith("\\") and self.fest(lauf):
            return lauf.lower(), [t for t in rest.split("\\") if t]
        return None

    def frei(self, pfad: str, ziel: bool = False, inhalt: bool = False) -> bool:
        """Liegt dieser ganze Pfad dort, wo er für den Nutzer Dateien ordnen darf? ziel: Dorthin kommt etwas. inhalt: Bewegt wird, was darin liegt, nicht der Ordner. Verknüpfungen
        aufgelöst: Beides muss stimmen."""
        try:
            echt = self.echt(pfad)  # auch wenn es ihn noch nicht gibt: Der Ordner davor kann eine Verknüpfung sein
        except (OSError, ValueError):
            return False
        return self._frei(pfad, ziel, inhalt) and (ntpath.normcase(ntpath.normpath(echt)) == ntpath.normcase(ntpath.normpath(pfad)) or self._frei(echt, ziel, inhalt))

    def _frei(self, pfad: str, ziel: bool, inhalt: bool = False) -> bool:
        if (ort := self._teile(pfad)) is None or not ort[1] and not ziel or any(ord(z) < 32 for z in pfad):
            return False
        teile = ort[1]
        if not ziel and not inhalt and ort[0] == "heim" and len(teile) == 1 and (teile[0].lower() in NUTZERORDNER or _WOLKE.match(teile[0])):  # nie die Ordner von Windows selbst ("Dokumente"): Damit rechnen andere Programme
            return False
        if any(_NIE_ORT.match(t) or PAPIERKORB.search(t) for t in teile) or any(":" in t or t.endswith((".", " ")) for t in teile):
            return False
        for eigen in self.eigene:  # weder er selbst noch ein Ordner, in dem er liegt
            a, b = (ntpath.normcase(ntpath.normpath(x)) + "\\" for x in (eigen, pfad))
            if b.startswith(a) or not ziel and a.startswith(b):
                return False
        wolke = bool(teile) and bool(_WOLKE.match(teile[0]))
        if any(GETEILT.search(t) for t in (teile[1:] if wolke else teile)):
            return False
        return not (wolke and ziel) or self._nicht_geteilt(pfad, teile)

    def _nicht_geteilt(self, pfad: str, teile: list[str]) -> bool:
        """In OneDrive sagt Windows nicht, ob ein Unterordner mit anderen geteilt ist. Sicher nicht: die Ordner selbst (Desktop, Dokumente) und was er in ihnen eben erst angelegt hat."""
        while len(teile) > 2 and ntpath.normcase(ntpath.normpath(pfad)) in self.angelegt:
            pfad, teile = ntpath.dirname(pfad), teile[:-1]
        return len(teile) == 2 and teile[1].lower() in NUTZERORDNER

    def wolke(self, pfad: str) -> str:
        ort = self._teile(pfad)
        return ort[1][0].lower() if ort is not None and ort[1] and _WOLKE.match(ort[1][0]) else ""


# -- Befehle ------------------------------------------------------------------------------------------------------------------------------------
_WORT = r"(?:'[^'\"$`]*'|\"[^'\"$`]*\"|[^\s'\"$`|;&<>(){}@#%^,*?\[\]!=]+)"  # ein Wort ohne ein Zeichen, aus dem die Shell etwas anderes macht
_STERN = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|[^\s'\"$`|;&<>(){}@#%^,\[\]!=]+)"  # dasselbe mit * und ?
_WERT = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|(?!-)[^\s'\"$`|;&<>(){}@#%^,\[\]!=]+)"  # und sicher kein Schalter
_FEST = r"(?:'[^'\"$`\[\]]*'|\"[^'\"$`\[\]]*\"|\d+(?:\.\d+)?(?:kb|mb|gb)?)"  # in Klammern nur Text in Anführungszeichen und Zahlen: (calc) ist für PowerShell kein Text, sondern startet calc
_LISTE = rf"(?:@?\(\s*{_FEST}(?:\s*,\s*{_FEST})*\s*\)|{_STERN}(?:\s*,\s*{_STERN})*)"
_HEIM = {"powershell": re.compile(r"\$env:userprofile\b|\$home\b", re.I), "cmd": re.compile(r"%userprofile%", re.I), "bash": re.compile(r"\$HOME\b")}  # wird zu "~"
_BEDINGUNG = rf"\$_\.(?:Extension|Name|BaseName|Length|PSIsContainer)\s+-[ic]?(?:eq|ne|in|notin|like|notlike|match|notmatch|gt|lt|ge|le)\s+(?:\d+(?:kb|mb|gb)?|\$true|\$false|{_LISTE})"
_WO = re.compile(rf"^(?:where-object|where|\?)\s*(?:\{{\s*{_BEDINGUNG}(?:\s+-(?:and|or)\s+{_BEDINGUNG})*\s*\}}|(?:Extension|Name|BaseName)\s+-(?:eq|ne|in|like|match)\s+{_LISTE})$", re.I)
_ZEIGT = re.compile(rf"^(?:get-childitem|gci|ls|dir)(?P<rest>(?:\s+(?:-file|-directory|(?:-(?:path|literalpath|filter|include|exclude)\s+)?{_WERT}(?:\s*,\s*{_WERT})*))*)$", re.I)
# Vor und nach dem Aufräumen sieht Claude nach: "Get-ChildItem -File | Group-Object Extension | Sort-Object Count -Descending". Mit dem echten Claude kam gerade dafür die Karte (23.12.2026)
_SIEHT = re.compile(rf"^(?:get-childitem|gci|ls|dir|test-path)(?P<rest>(?:\s+(?:-(?:file|directory|recurse|name|hidden|force)|-depth\s+\d+|(?:-(?:path|literalpath|filter|include|exclude)\s+)?{_WERT}(?:\s*,\s*{_WERT})*))*)$", re.I)
_EIGENSCHAFT = r"(?:[A-Za-z*]+|\{\s*\$_\.[A-Za-z]+\s*\})"
_ZEIGT_AN = re.compile(rf"^(?:(?:sort|group|select|measure|format|out)-(?:object|table|list|wide|string|host)|sort|group|select|measure|ft|fl|fw)(?:\s+(?:-[A-Za-z]+(?:\s+\d+)?|{_EIGENSCHAFT}(?:\s*,\s*{_EIGENSCHAFT})*))*$", re.I)
_WO_LIEGT = re.compile(r"\(?\[(?:system\.)?environment\]::getfolderpath\(\s*['\"][a-z]+['\"]\s*\)\)?", re.I)  # so fragt Claude, wo "Bilder" bei diesem Nutzer liegt
_STUMM = re.compile(r"\s*\|\s*out-null$", re.I)  # "mkdir x | Out-Null"
_STILL = {"-verbose": 0, "-passthru": 0, "-whatif": 0, "-erroraction": 1}  # ändert nichts daran, was geschieht. Nie -Force: Damit überschreibt Move-Item

_PS = {"move-item": VERSCHIEBEN, "mv": VERSCHIEBEN, "move": VERSCHIEBEN, "mi": VERSCHIEBEN, "rename-item": UMBENENNEN, "ren": UMBENENNEN, "rni": UMBENENNEN, "copy-item": KOPIEREN, "cp": KOPIEREN, "copy": KOPIEREN, "cpi": KOPIEREN,
       "mkdir": ANLEGEN, "md": ANLEGEN, "new-item": ANLEGEN, "ni": ANLEGEN}
_CMD = {"move": VERSCHIEBEN, "ren": UMBENENNEN, "rename": UMBENENNEN, "copy": KOPIEREN, "mkdir": ANLEGEN, "md": ANLEGEN}
_BASH = {"mv": VERSCHIEBEN, "cp": KOPIEREN, "mkdir": ANLEGEN}


class _Nein(Exception):
    """Nicht genau eine der erlaubten Formen."""


@dataclass(frozen=True)
class Ordnet:
    """Was ein Befehl mit Dateien tut: arten, die ganzen Pfade, die er nennt, und ob er mehr als die genannten trifft (ein Stern, eine Liste)."""
    arten: frozenset[str]
    pfade: tuple[str, ...]
    viele: bool = False
    neue: tuple[str, ...] = ()  # Ordner, die er anlegt


def _teile_auf(text: str, trenner: str) -> list[str]:
    """An ";", "&&" oder "|" ausserhalb von Anführungszeichen getrennt. Ein einzelnes "&" startet etwas, "||" ist eine Bedingung: beides nie."""
    aus, wort, zeichen, i = [], "", "", 0
    while i < len(text):
        z = text[i]
        if zeichen:
            zeichen = "" if z == zeichen else zeichen
        elif z in "'\"":
            zeichen = z
        elif text.startswith(trenner, i):
            aus.append(wort)
            wort, i = "", i + len(trenner)
            continue
        wort += z
        i += 1
    if zeichen:
        raise _Nein
    return [t.strip() for t in (*aus, wort)]


def _worte(text: str, stern: bool, komma: bool = False) -> list[str]:
    """komma: PowerShell nimmt "a, b" als eine Liste; sie bleibt hier ein Wort."""
    muster = _STERN if stern else _WORT
    muster = rf"{muster}(?:\s*,\s*{muster})*" if komma else muster
    if not re.fullmatch(rf"{muster}(?:\s+{muster})*", text):
        raise _Nein
    return re.findall(muster, text)


def _liste(wort: str) -> list[str]:
    return re.findall(_STERN, wort)


class _Leser:
    def __init__(self, shell: str, ordner: str, platte: Platte):
        self.shell, self.ordner, self.platte = shell, ordner, platte
        self.arten, self.pfade, self.neue, self.viele = set(), [], [], False

    def pfad(self, wort: str, ziel: bool = False, stern: bool = False, neu: bool = False, inhalt: bool = False) -> str:
        """Der ganze Pfad, wenn er dort sein darf. neu: Diesen Ordner legt er gleich an."""
        w = wort[1:-1] if wort[:1] in "'\"" else wort
        w = self.platte.heim + w[1:] if re.match(r"~(?=[\\/]|$)", w) else w
        if w.startswith("-"):
            raise _Nein
        if self.shell == "bash":
            w = re.sub(r"^/([a-z])/", lambda m: f"{m[1].upper()}:/", w)  # Git Bash
            if w.startswith("/") or re.split(r"[\\/]", w.rstrip("\\/"))[-1].startswith("-"):  # "./-f": Hinter dem nächsten Stern wäre das ein Schalter
                raise _Nein
        w = w.replace("/", "\\")
        kopf, name = ntpath.split(w.rstrip("\\") or w)
        if self.shell == "powershell" and re.search(r"[\[\]]", w):  # "AppDat[a]" ist dort ein Muster und trifft AppData
            raise _Nein
        if not w or re.search(r"[*?]", kopf) or re.search(r"[*?]", name) and not stern or w.startswith("\\") or re.match(r"^[A-Za-z]:(?!\\)", w) or ":" in w[2:] or re.search(r"[$%`]", w):
            raise _Nein
        if not ntpath.isabs(w):
            if not re.match(r"^[A-Za-z]:\\", self.ordner):
                raise _Nein
            w = ntpath.join(self.ordner, w)
        w = ntpath.normpath(w)
        if neu and not self.platte.gibt_es(w):
            self.neue.append(w)
            self.platte.angelegt.add(ntpath.normcase(w))
        viele = bool(re.search(r"[*?]", w))
        if not self.platte.frei(ntpath.dirname(w) if viele else w, ziel, inhalt or viele) or _NIE_NAME.match(ntpath.basename(w)):
            raise _Nein
        self.pfade.append(w)
        self.viele = self.viele or viele
        return w

    def _da(self, p: str) -> bool:
        return ntpath.normcase(p) in {ntpath.normcase(n) for n in self.neue} or self.platte.gibt_es(p)

    def _ordner_da(self, p: str) -> bool:
        return ntpath.normcase(p) in {ntpath.normcase(n) for n in self.neue} or ntpath.normcase(p) in self.platte.angelegt or self.platte.ist_ordner(p)

    def _name_bleibt_harmlos(self, von: str, nach: str) -> None:
        """Aus "Rechnung.txt" wird nie "Rechnung.exe"."""
        alt, neu = ntpath.splitext(von)[1].lower(), ntpath.splitext(nach)[1].lower()
        if neu != alt and (STARTBAR.search(nach) or GELADENES.search(nach) or neu in (".hta", ".scr", ".pif", ".url", ".library-ms", ".settingcontent-ms")):
            raise _Nein

    def nach(self, quellen: list[str], ziel: str, art: str, sicher: bool) -> None:
        """sicher: Die Shell selbst bricht ab, wenn es das Ziel schon gibt."""
        in_ordner = self._ordner_da(ziel)
        if (len(quellen) > 1 or self.viele) and not in_ordner:  # sonst hiesse die erste Datei nachher wie der Ordner
            raise _Nein
        for q in quellen:
            if self.platte.wolke(ziel) and self.platte.wolke(ziel) != self.platte.wolke(q):  # nach OneDrive heisst hochladen
                raise _Nein
            if in_ordner and not re.search(r"[*?]", q):
                if not sicher and self._da(ntpath.join(ziel, ntpath.basename(q))):
                    raise _Nein
            elif in_ordner:
                if not sicher:  # hinter einem Stern sieht man nicht, was schon dort liegt
                    raise _Nein
            else:
                self._name_bleibt_harmlos(q, ziel)
                if not sicher and self._da(ziel) or not self._ordner_da(ntpath.dirname(ziel)):
                    raise _Nein
        self.arten.add(art)

    def lege_an(self, worte: list[str]) -> None:
        if not worte:
            raise _Nein
        for p in worte:
            self.pfad(p, ziel=True, neu=True)
        self.arten.add(ANLEGEN)

    # -- PowerShell --
    def _sieht_nur(self, kette: list[str]) -> bool:
        """Zeigt diese Kette nur eine Liste von Dateien an, auf diesem PC?"""
        if (m := _SIEHT.match(kette[0])) is None or not all(_WO.match(k) or _ZEIGT_AN.match(k) for k in kette[1:]):
            return False
        return not any(re.match(r"[\\/]{2}|[A-Za-z]{2,}:|[\\/]\?", w.strip("'\"")) or "://" in w for w in re.findall(_WERT, m["rest"]))  # ein fremder Rechner, "Env:", "Cert:"

    def powershell(self, stueck: str) -> None:
        kette = _teile_auf(_STUMM.sub("", stueck), "|")
        if _WO_LIEGT.fullmatch(stueck) or self._sieht_nur([_WO_LIEGT.sub("~", kette[0]), *kette[1:]]):
            self.arten.add(ANSEHEN)
            return
        stueck = kette[0]
        if len(kette) > 1:
            return self._kette(kette)
        w = _worte(stueck, stern=True, komma=True)
        art = _PS.get(w[0].lower())
        if art is None:
            raise _Nein
        namen = {VERSCHIEBEN: ("-path", "-destination"), KOPIEREN: ("-path", "-destination"), UMBENENNEN: ("-path", "-newname"), ANLEGEN: ("-path", "-itemtype", "-name")}[art]
        werte, frei, i = {}, [], 1
        while i < len(w):
            s = w[i].lower()
            s = "-path" if s in ("-literalpath", "-lp") else s
            if s in namen and i + 1 < len(w) and s not in werte:
                werte[s] = w[i + 1]
                i += 2
            elif s in _STILL:
                i += 1 + _STILL[s]
            elif art == ANLEGEN and s == "-force" or art == KOPIEREN and s == "-recurse":  # ein Ordner, den es schon gibt, bleibt dabei, wie er ist
                i += 1
            elif s.startswith("-"):
                raise _Nein
            else:
                frei.append(w[i])
                i += 1
        for name in namen[:2]:
            if name not in werte and frei and name != "-itemtype":
                werte[name] = frei.pop(0)
        if art == ANLEGEN:
            if w[0].lower() in ("new-item", "ni") and werte.get("-itemtype", "").strip("'\"").lower() not in ("directory", "container"):
                raise _Nein
            if "-name" in werte:
                raise _Nein
            return self.lege_an([p for wort in ([werte["-path"], *frei] if "-path" in werte else frei) for p in _liste(wort)])
        if frei or namen[0] not in werte or namen[1] not in werte or "," in re.sub(r"'[^']*'|\"[^\"]*\"", "", werte[namen[1]]):
            raise _Nein
        von = [self.pfad(p, stern=art == VERSCHIEBEN) for p in _liste(werte["-path"])]
        if art == UMBENENNEN:
            if len(von) != 1:
                raise _Nein
            return self._benenne_um(von[0], werte["-newname"])
        self.nach(von, self.pfad(werte["-destination"], ziel=True), art, sicher=art == VERSCHIEBEN)

    def _benenne_um(self, von: str, wort: str) -> None:
        name = wort[1:-1] if wort[:1] in "'\"" else wort
        if not name or re.search(r"[\\/:*?]", name) or _NIE_NAME.match(name) or _NIE_ORT.match(name):
            raise _Nein
        self._name_bleibt_harmlos(von, name)
        self.pfade.append(ntpath.join(ntpath.dirname(von), name))
        self.arten.add(UMBENENNEN)

    def _kette(self, kette: list[str]) -> None:
        """Get-ChildItem ... | Where-Object { ... } | Move-Item -Destination Ordner"""
        zeigt, *filter_, zuletzt = kette
        if (m := _ZEIGT.match(zeigt)) is None or not all(_WO.match(f) for f in filter_) or len(filter_) > 3:
            raise _Nein
        orte, w, i = [], re.findall(rf"-\w+|{_STERN}(?:\s*,\s*{_STERN})*", m["rest"]), 0
        while i < len(w):
            s = w[i].lower()
            if s in ("-file", "-directory"):
                i += 1
            elif s in ("-filter", "-include", "-exclude"):
                i += 2
            elif s in ("-path", "-literalpath"):
                orte.append(w[i + 1])
                i += 2
            else:
                orte.append(w[i])
                i += 1
        if len(orte) > 1:
            raise _Nein
        von = [self.pfad(p, stern=True, inhalt=True) for p in (_liste(orte[0]) if orte else [self.ordner])]  # "Desktop, Downloads" sind zwei
        z = _worte(zuletzt, stern=False)
        rest = [x for x in z[1:] if x.lower() not in _STILL]
        if _PS.get(z[0].lower()) != VERSCHIEBEN or len(rest) != 2 or rest[0].lower() != "-destination":
            raise _Nein
        self.viele = True
        self.nach([ntpath.join(v, "*") if not re.search(r"[*?]", v) else v for v in von], self.pfad(rest[1], ziel=True), VERSCHIEBEN, sicher=True)

    # -- cmd --
    def cmd(self, stueck: str) -> None:
        w = _worte(stueck, stern=False)  # ohne Stern: move und copy fragten nach, und die nächste Zeile wäre die Antwort
        art = _CMD.get(w[0].lower())
        if art is None or any("/" in x for x in w[1:]):  # "Bilder/y" ist dort der Ordner Bilder und der Schalter /y: überschreiben, ohne zu fragen
            raise _Nein
        if art == ANLEGEN:
            return self.lege_an(w[1:])
        if len(w) != 3:
            raise _Nein
        von = self.pfad(w[1])
        if art == UMBENENNEN:
            return self._benenne_um(von, w[2])
        self.nach([von], self.pfad(w[2], ziel=True), art, sicher=False)

    # -- bash --
    def bash(self, stueck: str) -> None:
        w = _worte(stueck, stern=True)
        art = _BASH.get(w[0])
        schalter, rest = [x for x in w[1:] if x.startswith("-")], [x for x in w[1:] if not x.startswith("-")]
        zeichen = set("".join(s[1:] for s in schalter if not s.startswith("--")))
        if art is None or not rest or any(s.startswith("--") and s not in ("--no-clobber", "--verbose", "--parents") for s in schalter):
            raise _Nein
        if art == ANLEGEN:
            if not zeichen <= set("pv"):
                raise _Nein
            return self.lege_an(rest)
        if any(re.match(r"[*?]", p) for p in rest):  # bash setzt die Namen selbst ein: Heisst eine Datei "-f", ist sie für mv ein Schalter und hebt -n auf
            namen = self.platte.namen(self.ordner) if self.ordner else None
            if namen is None or any(n.startswith("-") for n in namen):
                raise _Nein
        if not zeichen <= set("nv" if art == VERSCHIEBEN else "nvrRp") or "n" not in zeichen and "--no-clobber" not in schalter or len(rest) < 2:
            raise _Nein
        self.nach([self.pfad(p, stern=True) for p in rest[:-1]], self.pfad(rest[-1], ziel=True), art, sicher=True)


def ordnet(befehl: str, shell: str, ordner: str, platte: Platte | None = None) -> Ordnet | None:
    """Räumt dieser Befehl nur Dateien auf, und kann dabei nichts verloren gehen? None: Er tut etwas anderes, oder es ist nicht sicher. ordner: wo das Terminal steht, "" unbekannt."""
    if shell not in ("powershell", "cmd", "bash") or not befehl.strip() or len(befehl) > 500 or re.search(r"[\x00-\x1f`^\u2013\u2014\u2015\u2018-\u201f]", befehl):  # auch keine Striche und Zeichen, die PowerShell wie die gewöhnlichen liest
        return None
    # In cmd ist "'" ein gewöhnliches Zeichen: mkdir 'x & calc & y' startet calc. In bash hebt "\" das nächste Zeichen auf (A\ppData ist AppData, "a\" geht weiter), und "!!" holt die letzte Zeile zurück
    if shell == "cmd" and re.search(r"[~']", befehl) or shell == "bash" and re.search(r"['\"]~|'\$|[\\!]", befehl) or shell == "powershell" and "'$" in befehl:  # dort bliebe es stehen, wie es dasteht
        return None
    platte = platte or Platte()
    platte, befehl = replace(platte, angelegt=set(platte.angelegt)), _HEIM[shell].sub("~", befehl)
    ordner = re.sub(r"^~(?=[\\/]|$)", lambda _: platte.heim, ordner)
    if shell == "bash":
        ordner = re.sub(r"^/([a-z])(?=/|$)", lambda m: f"{m[1].upper()}:", ordner)
    ordner = ntpath.normpath(ordner.replace("/", "\\")) if ordner else ""
    leser = _Leser(shell, ordner, platte)
    try:
        stuecke = [s for teil in _teile_auf(befehl, "&&") for s in ([teil] if shell == "cmd" else _teile_auf(teil, ";"))]
        if not all(stuecke) or len(stuecke) > 12:
            return None
        for s in stuecke:
            getattr(leser, shell)(s)
    except (_Nein, IndexError):
        return None
    return Ordnet(frozenset(leser.arten), tuple(dict.fromkeys(leser.pfade)), leser.viele, tuple(leser.neue)) if leser.arten else None
