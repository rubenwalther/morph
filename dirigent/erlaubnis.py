"""Ein Ja für einen ganzen Ablauf: zuerst durchsprechen, dann läuft er ohne weitere Karten für das, was dabei vereinbart ist.

Das Ja gilt für Regeln, die Claude VOR dem Start vorschlägt, die das Programm in eigenen Worten ansagt und die danach eingefroren sind. Ob eine
Handlung darunter fällt, prüft nur dieses Modul, und nur an Angaben von Windows und dem, was die Werkzeuge selbst getippt haben. Was es nicht
sicher sieht, deckt das Ja nicht: Dann kommt die Karte wie immer. Es gibt genau zwei Regeln:

- senden: Enter in einem Chat-Programm, dessen Nachrichtenfeld den Empfänger nennt ("Nachricht an Lea Muster"). Nicht im Browser (eine Seite nennt
  ihre Felder, wie sie will), nicht in Mailprogrammen (Windows sagt nicht, an wen die Mail geht), nicht in Kanälen ("#allgemein" gibt es auf jedem
  Server). Der Inhalt muss ganz aus diesem Lauf stammen: Feld mit Strg+A geleert, Text getippt, Enter, nichts dazwischen.
- loeschen: Entf im Explorer für Dateien eines Ordners, die erst nach dem Ja entstanden sind. Was vorher da war, löscht er nie ohne Karte.

Es endet mit dem Lauf, dem Notstopp, der Übernahme der Maus oder nach GILT_S. Verbotenes kommt hier nie an, das entscheidet vorher der Pförtner.
"""
from __future__ import annotations

import os
import re
import stat
import time
from dataclasses import dataclass

from .ablaeufe import GEHEIM, _offen, _text
from .pfoertner import CTRL, DEL, ENTER, Entscheid, Lage, _nutzerordner, feldkennung, glatt, schritte
from .texte import T

REGELN_MAX, MAL_MAX = 4, 20
GILT_S = 900  # so lange gilt ein Ja höchstens, auch wenn der Ablauf dann noch läuft
OFFEN_S = 180  # so lange wartet ein durchgesprochener Plan auf das Ja
# Nur Programme, die genau das sind: Hüllen wie ApplicationFrameHost zeigen irgendeines, und Claude oder ChatGPT handeln selbst weiter
CHATS = {"slack.exe": "slack", "discord.exe": "discord", "whatsapp.exe": "whatsapp", "whatsapp.root.exe": "whatsapp", "whatsappdesktop.exe": "whatsapp", "telegram.exe": "telegram",
         "ms-teams.exe": "teams", "teams.exe": "teams", "signal.exe": "signal", "messenger.exe": "messenger", "element.exe": "element", "threema.exe": "threema", "skype.exe": "skype"}
FELD_AN = re.compile(r"^(?:(?:(?:schreib\w*|sende) )?(?:eine )?nachricht an|(?:(?:type|write|send) )?(?:a )?message(?: to)?|type to) (?P<wer>.+)$")
FELD_VERB = re.compile(r" (?:eingeben|schreiben|senden)\.?$")  # klein geschrieben: "Nachricht an Lea senden", aber "Nachricht an Lea Senden" ist ein Name
DEUTSCHE_NAMEN = {"dokumente": "Documents", "bilder": "Pictures", "musik": "Music"}  # so zeigt sie der Explorer, auf der Platte heissen sie anders


class PlanFehler(ValueError):
    """Ein Satz für Claude, warum diese Regel nicht geht."""


@dataclass(frozen=True)
class Regel:
    art: str  # "senden" oder "loeschen"
    programm: str  # "slack", "teams", ... oder "explorer.exe": Neues und altes Teams heissen verschieden und sind dasselbe
    ziel: str  # womit verglichen wird: der Empfänger, wie das Feld ihn nennt, oder der ganze Pfad des Ordners
    gezeigt: str  # was der Nutzer dafür hört und liest
    mal: int  # so viele Nachrichten oder Dateien höchstens

    def __str__(self) -> str:  # fürs Protokoll
        return f"{self.art} {self.programm} «{self.gezeigt}» höchstens {self.mal}"

    def satz(self) -> str:
        return T(f"plan.{self.art}", programm=programmname(self.programm), ziel=self.gezeigt, mal=self.mal)


def programmname(programm: str) -> str:
    return {"whatsapp": "WhatsApp"}.get(programm, programm.split(".")[0].capitalize())


def empfaenger(lage: Lage) -> str:
    """An wen ein Chat-Programm schickt, was in diesem Feld steht; "" heisst, das sieht man nicht sicher. Ob es das vereinbarte Programm ist, prüft deckt()."""
    if not lage.lesbar or lage.passwort or lage.typ not in ("edit", "combobox"):
        return ""
    m = FELD_AN.match(glatt(FELD_VERB.sub("", lage.element.strip())).rstrip("."))
    return _wer(m["wer"]) if m else ""


def _wer(name: str) -> str:
    wer = glatt(name).removeprefix("@").strip()
    return "" if wer.startswith("#") else wer


def _ordner(pfad: str) -> str:
    """Der wirkliche Pfad, oder "", wenn es kein gewöhnlicher Ordner des Nutzers ist (geteilt, Autostart, der eigene)."""
    pfad = pfad.strip().strip("\"'«»").replace("\\", "/")
    if not pfad:
        return ""
    if not os.path.isabs(pfad):
        erster, _, rest = pfad.partition("/")
        pfad = os.path.join(os.path.expanduser("~"), erster, rest)
        if not os.path.isdir(pfad):
            pfad = os.path.join(os.path.expanduser("~"), DEUTSCHE_NAMEN.get(erster.lower(), erster), rest)
    try:
        return _gleich(pfad) if _nutzerordner(pfad) else ""
    except (OSError, ValueError):  # ValueError: anderes Laufwerk
        return ""


def _gleich(pfad: str) -> str:
    return os.path.normcase(os.path.realpath(pfad))


def regel(r: dict) -> Regel:
    """Aus Claudes Vorschlag eine Regel, die das Programm wirklich prüfen kann."""
    mal = r.get("mal", 1)
    if not isinstance(mal, int) or not 1 <= mal <= MAL_MAX:
        raise PlanFehler(f"mal: 1 bis {MAL_MAX}")
    if r["art"] == "senden":
        programm = glatt(r.get("programm", ""))
        gruppe = CHATS.get(programm) or CHATS.get(programm + ".exe") or (programm if programm in CHATS.values() else "")
        if not gruppe:
            raise PlanFehler(f"In {programm} sieht das Programm nicht sicher, an wen etwas geht. Diese Regel weglassen und im Plan sagen, dass dort eine Karte kommt.")
        gezeigt = _text(r["ziel"], 60).removeprefix("@")
        if not _wer(gezeigt):
            raise PlanFehler("Für Kanäle und ohne Namen gibt es keine Regel: weglassen und im Plan sagen, dass dort eine Karte kommt.")
        return Regel("senden", gruppe, _wer(gezeigt), gezeigt, mal)
    if not (pfad := _ordner(r["ziel"])):
        raise PlanFehler("Diesen Ordner gibt es nicht, oder er ist geteilt oder kein gewöhnlicher Ordner des Nutzers. Den ganzen Pfad nennen (etwa Downloads/Export) oder die Regel weglassen; dann kommt dort eine Karte.")
    teile = os.path.relpath(pfad, _gleich(os.path.expanduser("~"))).split(os.sep)
    return Regel("loeschen", "explorer.exe", pfad, _text(" / ".join(teile), 120), mal)


class Plan:
    """Ein Ablauf, den er gerade durchspricht. regeln None: Claude hat noch nichts vorgeschlagen, es gibt also noch nichts zu bejahen."""

    def __init__(self, ablauf: dict, zusatz: str = "", davor: "Plan | None" = None, wort: str = ""):
        """davor und wort: der Plan, zu dem der Nutzer eben etwas sagte. Von ihm bleiben nur die Worte, nie seine Regeln."""
        self.ablauf, self.zusatz = ablauf, zusatz
        self.worte: tuple[str, ...] = (*davor.worte, wort) if davor is not None else ()
        self.davor = davor.erzaehlt if davor is not None else ""
        self.regeln: tuple[Regel, ...] | None = None
        self.erzaehlt = ""
        self.seit = -1e9  # ab wann ein Ja diesem Plan gilt

    def schlage_vor(self, regeln: list[dict]) -> list[str]:
        """Prüft die Vorschläge; gibt, was das Programm dazu ansagt. Wirft PlanFehler, dann gibt es keine Regeln."""
        self.regeln = None
        neu = tuple(regel(r) for r in regeln)
        if len({(r.art, r.programm, r.ziel) for r in neu}) < len(neu):
            raise PlanFehler("Zwei Regeln für dasselbe Ziel: zu einer zusammenfassen.")
        self.regeln = neu
        return [r.satz() for r in neu]

    def fertig(self, erzaehlt: str, jetzt: float) -> str:
        """Claude hat ihn erzählt. Gibt, was das Programm dazu sagt, oder "", wenn Claude zuerst etwas wissen will: Dann gibt es noch nichts zu bejahen. Ohne Vorschlag gibt es keine Regeln,
        dann läuft er nach dem Ja mit Karten."""
        self.erzaehlt, self.seit = erzaehlt, jetzt
        if erzaehlt.rstrip(' "»”)').endswith("?") or self.regeln is None and "?" in erzaehlt:
            self.regeln = None  # sonst gälte sein "Ja" auf diese Frage dem ganzen Lauf
            return ""
        self.regeln = self.regeln or ()
        return self.ansage()

    def ansage(self) -> str:
        was = T("plan.darf", liste="; ".join(r.satz() for r in self.regeln)) if self.regeln else T("plan.darf_nichts")
        return f"{was} {T('plan.stimmt')}"


class Erlaubnis:
    """Das Ja zu einem Plan, für genau einen Lauf."""
    titel = ""  # wie der Ablauf heisst: In der App stünde sonst nur "Ja" unter "Zuletzt"

    def __init__(self, regeln: tuple[Regel, ...], stopp, uhr=time.monotonic, jetzt=time.time):
        self.regeln, self.stopp, self.uhr = tuple(regeln), stopp, uhr
        self._rest = {r: r.mal for r in self.regeln}
        self._bis, self._seit = uhr() + GILT_S, jetzt()
        self._aus = False
        self.karten = 0  # was er in diesem Lauf mit einer Karte freigab
        self.fehlte = ""  # warum die letzte Handlung nicht darunter fiel, fürs Protokoll

    def ende(self) -> None:
        self._aus = True

    @property
    def gilt(self) -> bool:
        if self.stopp.is_set() or self.uhr() >= self._bis:
            self._aus = True  # für immer: Der nächste Auftrag löscht den Stopp wieder
        return not self._aus

    def deckt(self, aktion: str, daten: dict, lage: Lage, e: Entscheid, auswahl=lambda: ()) -> Regel | None:
        """Die Regel, unter die diese Handlung fällt, sonst None. Zählt sie gleich ab. auswahl(): was im Explorer vorn gewählt ist."""
        self.fehlte = "gilt nicht mehr"
        if not self.gilt:
            return None
        self.fehlte = "keine Regel dafür"
        if aktion != "key" or (daten.get("repeat") or 1) != 1:
            return None
        folge = schritte(daten.get("text", ""))
        if folge == [frozenset({ENTER})]:
            art, ziel, n = "senden", self._sendet_an(daten, lage, e), 1
        elif folge == [frozenset({DEL})]:
            art, (ziel, n) = "loeschen", self._loescht_in(lage, e, auswahl)
        else:
            return None
        prozess = lage.prozess.lower()
        r = next((r for r in self.regeln if ziel and (r.art, r.programm, r.ziel) == (art, CHATS.get(prozess, prozess), ziel)), None)
        if r is None:
            return None
        if self._rest[r] < n:
            self.fehlte = "schon so oft wie vereinbart"
            return None
        self._rest[r] -= n
        return r

    def _sendet_an(self, daten: dict, lage: Lage, e: Entscheid) -> str:
        if e.warten or not e.grund.startswith("Enter "):
            return ""
        kennung, text = daten.get("rein") or (None, "")
        if kennung != feldkennung(lage) or not text.strip():
            self.fehlte = "Inhalt nicht sicher bekannt"
            return ""
        if text.lstrip().startswith("/") or GEHEIM.search(text) or _offen(text) != text:  # "/msg #alle ..." geht an andere
            self.fehlte = "Befehl oder etwas Geheimes im Text"
            return ""
        return empfaenger(lage)

    def _loescht_in(self, lage: Lage, e: Entscheid, auswahl) -> tuple[str, int]:
        if e.grund != "löscht Dateien" or not lage.lesbar or lage.typ != "listitem":  # im Baum links löscht Entf den Ordner, nicht die Auswahl
            return "", 0
        try:
            pfade = auswahl()
            ordner = {_gleich(os.path.dirname(p)) for p in pfade}
            if len(ordner) != 1 or not all(self._neu(p) for p in pfade):
                self.fehlte = "Datei von vorher oder Auswahl unklar"
                return "", 0
        except (OSError, ValueError):
            return "", 0
        return ordner.pop(), len(pfade)

    def _neu(self, pfad: str) -> bool:
        """Eine gewöhnliche Datei, die es vor dem Ja noch nicht gab. Verschieben und Umbenennen ändern unter Windows nicht, wann sie entstand."""
        s = os.lstat(pfad)
        return stat.S_ISREG(s.st_mode) and entstanden(s) >= self._seit

    def bilanz(self) -> str:
        """Was er in diesem Lauf ohne Karte gesendet und gelöscht hat, und wie vieles der Nutzer mit einer bestätigte."""
        teile = [T(f"plan.getan.{r.art}", programm=programmname(r.programm), ziel=r.gezeigt, n=r.mal - self._rest[r]) for r in self.regeln if self._rest[r] < r.mal]
        satz = T("plan.getan", liste="; ".join(teile)) if teile else T("plan.getan_nichts") if self.regeln else ""
        return " ".join(s for s in (satz, T("plan.getan_karten", n=self.karten) if self.karten else "") if s)


def entstanden(s: os.stat_result) -> float:
    return getattr(s, "st_birthtime", s.st_ctime)


def rein_danach(name: str, text: str, mal: float, lage: Lage, rein: tuple | None) -> tuple | None:
    """Was sicher in diesem Feld steht: (Feld, Text), seit alles darin mit Strg+A gewählt und überschrieben wurde. Jede andere Handlung dazwischen
    (Einfügen, Klick, Pfeiltaste) macht es ungewiss, dann None."""
    kennung = feldkennung(lage)
    if name == "key" and mal == 1 and schritte(text) == [frozenset({CTRL, 65})]:
        return kennung, ""
    if name == "type" and rein is not None and rein[0] == kennung and not re.search(r"[\r\n\t]", text):
        return kennung, rein[1] + text
    return None
