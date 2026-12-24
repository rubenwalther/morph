"""An wen geht es? Bevor Morph etwas in einen Chat oder eine Mail schickt, nennen Ansage und Karte den Empfänger, so wie Windows ihn nennt.

Es gilt, was zuerst etwas hergibt: das Feld ("Nachricht an Lea"), der Titel des Fensters ("Lea Muster (DM) - Arbeit - Slack"), der Eintrag links, dessen Name oben im Fenster nochmals steht, der
ausgewählte Eintrag, sonst der, den Morph in diesem Auftrag selbst angeklickt hat. Gibt nichts davon etwas her, sagt die Karte genau das. Geraten wird nie.

Der Titel hinkt nach: In Discord nannte er zwei Sekunden nach dem Klick auf eine Person noch die davor (23.12., 22:57:35), und die Karte nannte die falsche. Öffnet Morph ein anderes Gespräch, zählt der
Titel darum erst wieder, wenn er sich geändert hat (wechselt).

Gefragt wird nur, wo es wirklich unklar ist (zweifel): Zu seinen eigenen Worten passt eine andere Unterhaltung, die links daneben steht, mindestens so gut wie die offene. Sonst bleibt es bei der kurzen
Ansage und dem Countdown. Nachgesehen wird im Hintergrund, sobald er in das Feld klickt oder tippt (Adressat.vorab): Bis zum Abschicken ist die Antwort da.
"""
from __future__ import annotations

import difflib
import re
import threading
import time
from dataclasses import dataclass

from .erlaubnis import FELD_AN, FELD_VERB
from .pfoertner import ALT, CHAT_FELD, CHAT_PROGRAMME, CHAT_TITEL, CTRL, EINFUEGEN, ENTER, HOCH, HUELLEN, MAIL, MAIL_TITEL, RUNTER, SUPER, glatt, schritte, suchfeld, titel_kern
from .verlangt import BROWSERNAMEN, KI_SEITEN, an_ki

WARTET_S = 0.5  # so lange wartet er an der Karte noch auf die Antwort von Windows, die seit dem Klick ins Feld unterwegs ist
WECHSEL_S = 10.0  # so lange darf der Titel nach einem Wechsel noch das Gespräch davor nennen; belegt sind zwei Sekunden
GILT_S = 30.0  # so lange gilt, was Windows zuletzt sagte
NAME_MAX = 60

EINTRAEGE = frozenset({"listitem", "treeitem", "dataitem", "hyperlink", "tabitem", "button", "custom", "group"})  # so nennt Windows eine Unterhaltung in der Liste links
GEKLICKT = frozenset({"listitem", "treeitem", "dataitem", "hyperlink"})
_BLAETTERT = frozenset({HOCH, RUNTER, 37, 39})  # Alt+Pfeil: das nächste Gespräch, oder zurück
AN_FELD = ("An", "To", "An:", "To:", "Empfänger", "An Empfänger", "Recipients", "To recipients")  # das Feld in einem Mailprogramm

_TRENNER = re.compile(r"\s+[-\u2013\u2014|\u00b7\u2022]\s+")
_PROGRAMME = KI_SEITEN | frozenset({"slack", "discord", "whatsapp", "whatsapp web", "whatsapp business", "telegram", "telegram web", "microsoft teams", "teams", "messenger", "facebook", "signal", "instagram", "zoom",
                                    "webex", "skype", "element", "threema", "claude code"})
# So heisst in Chats kein Gegenüber, sondern eine Ansicht des Programms
_ANSICHT = frozenset("""chat chats freunde friends posteingang inbox aktivität activity threads entwürfe drafts nitro shop kalender calendar anrufe calls startseite home direktnachrichten direct direct messages einstellungen settings
status updates kanäle channels communities nachrichten messages später later dateien files suche search benachrichtigungen notifications""".split() + ["direct messages", "direct message", "neue nachricht", "new message"])
_ART = re.compile(r"^(?P<name>.+?) \((?P<art>dm|direktnachricht|direct message|gruppen?-?dm|group dm|kanal|channel|privater kanal|private channel)\)$", re.I)
_WEITERE = re.compile(r" (?:und|and) \d+ (?:weitere seiten?|more pages?)$", re.I)
_ANTWORT = re.compile(r"^(?:antwort(?:en)?|reply) (?:an|to) (?P<wer>.+)$", re.I)
_KEIN_NAME = frozenset({"thread", "unterhaltung", "conversation", "diese nachricht", "this message", "nachricht", "message"})
# Was in einer Liste hinter dem Namen steht: wann und was zuletzt kam
_DAHINTER = re.compile(r"\n|, |\s(?=\d{1,2}[:.]\d{2}\b|\d{1,2}[./]\d{1,2}[./]|(?:gestern|heute|yesterday|today|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b)", re.I)
_UNGELESEN = re.compile(r"^\d+ (?:ungelesene?|unread|neue?|new)(?: (?:nachricht(?:en)?|messages?))?(?: (?:von|from))? ", re.I)


def _ohne_zeichen(titel: str) -> str:
    """Wie pfoertner.titel_kern, nur gross und klein, wie es dasteht."""
    t = " ".join((titel or "").replace("\u200b", "").split())
    kern = titel_kern(t)
    return t[-len(kern):] if kern and glatt(t[-len(kern):]) == kern else t


def aus_feld(name: str) -> str:
    """"Nachricht an Lea Muster" nennt Lea Muster, "Nachricht an #allgemein" den Kanal. "Prompt an Claude schreiben" nennt niemanden: Das ist das Programm, nicht die Unterhaltung."""
    feld = FELD_VERB.sub("", " ".join((name or "").split())).rstrip(".\u2026 ")
    m = re.match(FELD_AN.pattern, feld, re.I) or _ANTWORT.match(feld)
    wer = m["wer"].strip().removeprefix("@").strip() if m else ""
    return "" if glatt(wer) in KI_SEITEN | _KEIN_NAME or CHAT_FELD.fullmatch(glatt(wer)) else wer[:NAME_MAX]


def aus_titel(prozess: str, titel: str) -> str:
    """Der Name der Unterhaltung im Titel eines Chats, sonst "". Im Titel einer Mail steht ihr Betreff: der zählt nie."""
    p, t = prozess.lower(), _ohne_zeichen(titel)
    teile = [x for x in (_WEITERE.sub("", x.strip()) for x in _TRENNER.split(t)) if x and glatt(x) not in BROWSERNAMEN]
    if not teile or p in MAIL or MAIL_TITEL.search(glatt(titel)) or not (p in CHAT_PROGRAMME or p == "msedgewebview2.exe" or CHAT_TITEL.search(glatt(" - ".join(teile)))):
        return ""
    rest = [x for x in teile if glatt(x) not in _PROGRAMME and not re.fullmatch(r"\d+ .*", x)]
    if (kanal := next((x for x in rest if x[0] in "#@" and len(x) > 1), "")):  # Discord: "#allgemein | Lerngruppe", "@Lea"
        server = next((x for x in rest if x != kanal), "")
        return kanal[1:][:NAME_MAX] if kanal[0] == "@" else f"{kanal} ({server})"[:NAME_MAX] if server else kanal[:NAME_MAX]
    if not rest:
        return ""
    if m := _ART.match(rest[0]):
        return ("#" if "an" in m["art"].lower() and "message" not in m["art"].lower() else "").replace("##", "#") + m["name"][:NAME_MAX]
    if p in ("slack.exe", "discord.exe"):  # dort ist alles andere eine Ansicht ("Threads - Arbeit - Slack")
        return ""
    return next((x[:NAME_MAX] for x in rest if glatt(x) not in _ANSICHT), "")


def kurzname(name: str) -> str:
    """Aus einem Eintrag der Liste nur, wer es ist: "Lea Muster 12:05 Bis später" und "Lea Muster (Direktnachricht)" sind Lea Muster."""
    name = _UNGELESEN.sub("", (name or "").strip())
    if (m := _ART.match(name)) and m["art"].lower() in ("dm", "direktnachricht", "direct message"):
        name = m["name"]
    return " ".join((_DAHINTER.split(name, 1)[0] or name).split())[:NAME_MAX]


def _derselbe(a: str, b: str) -> bool:
    """Meinen beide Namen dieselbe Person? "Lea Muster" und "@lea muster" ja, "Lea" und "Leander" nein."""
    a, b = (" ".join(re.findall(r"\w+", glatt(x).replace("_", " "))) for x in (a, b))
    return bool(a) and a == b


_GRUPPE = frozenset("gruppe group team familie family wg klasse class chat party geburtstag birthday verein kurs projekt project kanal channel eltern freunde friends und and".split())


def gemeint(karte: str, fenster: str) -> bool:
    """Steht auf der Sammelkarte dieselbe Person, die das Fenster nennt? "Lea" ist auch "Lea Muster", aber nie "Leander", "Lea, Tom, Mia" oder "Lea Geburtstag"."""
    if _derselbe(karte, fenster):
        return True
    k, f = (re.findall(r"[^\W_]+", glatt(x)) for x in (karte, fenster))
    return bool(k) and f[:len(k)] == k and len(f) - len(k) <= 2 and not re.search(r"[,;&#+/|\d]", fenster) and not any(w in _GRUPPE or re.fullmatch(r"c(?:lub|rew)s?", w) for w in f)


def aus_fenster(fund: dict | None, geklickt: str = "") -> tuple[str, str]:
    """(Name der offenen Unterhaltung, woher) nach dem, was im Fenster steht (uia.unterhaltung). "kopf": Ein Eintrag der Liste steht oben nochmals, oder er ist der ausgewählte. "klick": Nur er selbst
    klickte ihn eben an. ("", ""): Das sieht man nicht."""
    liste, oben = (fund or {}).get("liste") or [], {glatt(x) for x in (fund or {}).get("oben") or []}

    def eindeutig(eintraege) -> str:
        namen = {glatt(n): n for n in eintraege if n and glatt(n) not in _ANSICHT | _PROGRAMME}
        return next(iter(namen.values())) if len(namen) == 1 else ""
    kopf = [(name if glatt(name) in oben else kurzname(name), an) for name, an in liste if glatt(name) in oben or glatt(kurzname(name)) in oben]
    if name := eindeutig(n for n, _ in kopf) or eindeutig(n for n, an in kopf if an) or ("" if kopf else eindeutig(kurzname(n) for n, an in liste if an)):
        return name, "kopf"
    zur_wahl = {glatt(kurzname(n)) for n, _ in kopf or liste}  # ein Link mitten im Verlauf ist keine Unterhaltung
    return (geklickt, "klick") if geklickt and (glatt(geklickt) in zur_wahl or not zur_wahl and not re.search(r"://|^www\.", geklickt)) else ("", "")


# -- Passt das zu dem, was der Nutzer sagte? -------------------------------------------------------------------------------------------
_FUELL = frozenset("""der die das den dem des ein eine einen einer eines und oder mit von vom für fürs zur zum bei im in an am auf aus über unter the a an and or with from for to of on in at about my your mein meine meinen meiner
claude chatgpt gemini copilot chat chats sitzung sitzungen session sessions unterhaltung unterhaltungen gespräch gruppe group kanal channel thread projekt project neue neuer neues new code fenster window nachricht message""".split())
# Ab hier kommt der Inhalt: "Schreib Lea, dass Tom kommt" nennt Lea, nicht Tom
_INHALT = re.compile(r":(?!\d)|[\u00ab\u201e\u201c\"]|\b(?:dass|ob|weil|damit|that|whether|if|because)\b|\b(?:und|and) (?:frag|sag|schreib|bitte ihn|ask|tell|say|write)\w*\b", re.I)
# Gleich dahinter steht, wer: "Schreib Lea", "Sag Tom". Bei "Schick das Bild an Mami" steht zuerst, was: Dort zählt erst, was nach "an" oder "in" kommt
_WEM = re.compile(r"\b(?:schreib\w*|sag\w*|antworte\w*|frag\w*|tell|ask|text|message|reply|write)\b", re.I)
_WOHIN = re.compile(r"\b(?:an|in|zu[mr]?|bei[m]?|im|ins|to|into)\b", re.I)
_SCHICK = re.compile(r"\b(?:schick\w*|sende?|send)\b", re.I)
_HIER = re.compile(r"\bhier (?:rein|hinein|herein|drin)\b|\bin here\b|\b(?:offene\w*|aktuelle\w*|gleiche\w*|open|current|same|diese[nrsm]?|this) (?:\w+ )?(?:chat|sitzung|session|unterhaltung|conversation|gespräch|fenster|window)\b", re.I)


def _worte(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", glatt(text))


def _kern(name: str) -> set[str]:
    return {w for w in _worte(name) if w not in _FUELL and (len(w) > 2 or w[0].isdigit())}


def _trifft(wort: str, gesagt: set[str]) -> bool:
    return any(wort == g or min(len(wort), len(g)) >= 4 and wort[0].isalpha() and (wort.startswith(g) or g.startswith(wort) or len(wort) > 4 and difflib.SequenceMatcher(None, wort, g).ratio() >= 0.85) for g in gesagt)


def genannt(satz: str) -> set[str]:
    """Die Wörter in seinem Satz, die sagen könnten, wohin es geht; leer, wenn er nur "hier" oder gar nichts dazu sagt."""
    vorn = _INHALT.split(satz or "", 1)[0]
    if _HIER.search(vorn) or not (m := _WEM.search(vorn) or _WOHIN.search(vorn) or _SCHICK.search(vorn)):
        return set()
    return {w for w in _worte(vorn[m.start():]) if w not in _FUELL}


def _davon(name: str, gesagt: set[str]) -> set[str]:
    """Welche seiner Wörter in diesem Namen vorkommen."""
    return {g for g in gesagt if any(_trifft(w, {g}) for w in _kern(name))}


def zweifel(satz: str, name: str, andere, angesehen: int = 0) -> str:
    """Eine andere Unterhaltung, zu der seine Worte mindestens so gut passen wie zur offenen, sonst "": Sie enthält alles, was er von der offenen nannte, und mehr davon, oder gleich viel, ohne dass er die
    offene ganz nannte. angesehen: so viele hat er in diesem Auftrag geöffnet. Hat er verglichen, zählt nur noch eine, die besser passt."""
    gesagt = genannt(satz)
    if not gesagt or not name:
        return ""
    hier, offen = _davon(name, gesagt), _kern(name)
    ganz, beste, punkte = bool(offen) and all(_trifft(w, gesagt) for w in offen), "", 0.0
    for a in dict.fromkeys(kurzname(x) for x in andere):
        dort, kern = _davon(a, gesagt), _kern(a)
        if not dort or glatt(a) in _ANSICHT | {glatt(name)} or not dort >= hier:
            continue
        treffer = sum(_trifft(w, gesagt) for w in kern)
        besser = dort > hier and (bool(hier) or treffer >= 2 or treffer * 2 >= len(kern))
        if (besser or dort == hier and not ganz and angesehen < 2) and (p := len(dort) + treffer / len(kern)) > punkte:
            beste, punkte = a, p
    return beste


def gesprochen(name: str) -> str:
    """Zum Hören: ohne Zeichen, und nichts darin beendet den Satz."""
    return " ".join(re.sub(r"[^\w\s.,'&+-]|(?<!\d)[.,]|[.,](?!\d)", " ", name).split())


@dataclass(frozen=True)
class Ziel:
    """An wen es geht, für Karte und Ansage. name "": Windows nennt niemanden."""
    name: str
    ki: bool = False
    zweifel: str = ""  # diese andere Unterhaltung passt zu seinen Worten auch
    woher: str = ""  # feld, titel, an (Mail), kopf oder klick (aus_fenster)
    ausgesucht: bool = False  # öffnete er die Unterhaltung in diesem Auftrag selbst, und sein Satz nennt sie nicht beim Namen? Dann soll Zeit für ein "Nein" bleiben
    genannt: bool = False  # nannte er den Empfänger in seinem Satz selbst, oder sagte er "hier rein"?


class Adressat:
    """Merkt sich, was Windows über die offene Unterhaltung sagt. w: die Werkzeuge."""

    def __init__(self, w):
        self.w = w
        self._feld: tuple = ("", "", None)  # (Programm, wie das Textfeld heisst, in das er zuletzt klickte, wo die Maus steht). WhatsApp nennt es nur an seiner Stelle, beim Tippen und bei Enter nicht mehr
        self._geklickt: dict[str, list[str]] = {}  # je Programm: die Unterhaltungen, die er in diesem Auftrag öffnete, die letzte zuletzt
        self._fund: tuple | None = None  # ((Prozess, Kern des Titels, wo die Maus steht), wann, was uia.unterhaltung sagte)
        self._faden: threading.Thread | None = None
        self._wechsel: tuple | None = None  # (Programm, Kern des Titels davor, wen er öffnete, wann); wen "": über die Tastatur, das weiss er nicht
        self._davor: list = []  # was er vor diesem Wechsel schrieb: Dessen Feld gehört zum Gespräch davor
        self._stand = 0  # ändert sich mit jedem Klick auf einen Eintrag: Was davor gelesen wurde, gilt nicht mehr
        self.bejaht: set[tuple] = set()  # (Unterhaltung, die andere): Danach fragt er nicht zweimal

    def neuer_auftrag(self) -> None:
        self._geklickt.clear()  # der Wechsel bleibt: Kommt der nächste Auftrag gleich danach, hinkt der Titel noch nach
        self._vergiss()

    def _vergiss(self) -> None:
        self._stand, self._fund, self._feld = self._stand + 1, None, ("", "", None)

    def _chat(self, lage) -> bool:
        p, titel = lage.prozess.lower(), glatt(lage.titel)
        return p in CHAT_PROGRAMME or p in MAIL or p in self.w.regeln.browser and bool(CHAT_TITEL.search(titel) or MAIL_TITEL.search(titel) or CHAT_FELD.search(glatt(lage.element)))

    def geklickt(self, lage) -> None:
        """Nach jedem Klick: Ein Eintrag der Liste öffnet vielleicht eine andere Unterhaltung, ein Klick ins Textfeld heisst, dass gleich etwas geschrieben wird."""
        p = lage.prozess.lower()
        if not self._chat(lage):
            self._vergiss()
            return
        in_der_liste = {glatt(n) for n, _ in (self._fund[2].get("liste") or [] if self._fund else [])}
        if lage.element.strip() and (lage.typ in GEKLICKT or lage.typ == "button" and glatt(lage.element) in in_der_liste - _ANSICHT):  # manche Programme nennen ihre Einträge Knöpfe
            alle = self._geklickt.setdefault(p, [])
            name = kurzname(lage.element)
            self._oeffnet(lage, name)
            alle[:] = [x for x in alle if glatt(x) != glatt(name)] + [name]
        if lage.typ in ("edit", "combobox"):
            self._feld = (p, lage.element, self.maus())
            self.vorab(lage)
        else:
            self._vergiss()

    def getastet(self, lage, name: str, text: str) -> None:
        """Nach jeder Taste und jedem Text: Schreibt oder fügt er etwas ein, geht es gleich wohl hinaus. Enter und Kürzel wie Strg+K oder Alt+Pfeil öffnen vielleicht eine andere Unterhaltung."""
        folge = schritte(text) or [] if name != "type" else []
        if name == "type" or folge and all(s in EINFUEGEN for s in folge):
            self.vorab(lage)
        elif any(ENTER in s or s & {CTRL, ALT, SUPER} and s not in EINFUEGEN and s != frozenset({CTRL, 65}) for s in folge):  # 65: Strg+A
            self._vergiss()
            self._geklickt.pop(lage.prozess.lower(), None)
            if any(ENTER in s and (lage.typ in EINTRAEGE or suchfeld(lage)) or ALT in s and s & _BLAETTERT for s in folge) and self._chat(lage):  # Enter in der Nachricht selbst wechselt nichts
                self._oeffnet(lage, kurzname(lage.element) if lage.typ in GEKLICKT and any(ENTER in s for s in folge) and len(folge) == 1 else "")

    # -- der Titel hinkt nach -----------------------------------------------------------------------------------------------------------
    def _oeffnet(self, lage, name: str) -> None:
        """Gleich ist wohl ein anderes Gespräch offen. lage: von davor, also auch ihr Titel."""
        if name and _derselbe(name, aus_titel(lage.prozess, lage.titel)):  # es ist schon offen
            self._wechsel = None
            return
        self._wechsel, self._davor = (lage.prozess.lower(), titel_kern(lage.titel), name, self.w.uhr()), list(self.w._geschrieben)

    def wechselt(self, lage, hoechstens: float = WECHSEL_S) -> bool:
        """Nennt der Titel noch das Gespräch, das vor dem letzten Wechsel offen war? Dann zählt er nicht. Ein Titel, der gar niemanden nennt ("WhatsApp"), sagt auch nichts Falsches. Steht er nach
        `hoechstens` Sekunden immer noch da, hat der Klick wohl kein Gespräch geöffnet, und er stimmt."""
        w = self._wechsel
        return w is not None and w[0] == lage.prozess.lower() and w[1] == titel_kern(lage.titel) and self.w.uhr() - w[3] < hoechstens and aus_titel(lage.prozess, lage.titel) != ""

    def nachgezogen(self, vorher, jetzt, an: Ziel | None) -> bool:
        """Änderte sich zwischen vorher und jetzt nur der Titel, weil er das Gespräch, das Morph eben selbst öffnete, erst jetzt nennt? an: was auf der Karte stand; nannte sie jemand anderen, nie."""
        w, neu = self._wechsel, aus_titel(jetzt.prozess, jetzt.titel)
        return w is not None and w[2] != "" and vorher.prozess == jetzt.prozess and self.wechselt(vorher, float("inf")) and _derselbe(w[2], neu) and (an is None or not an.name or _derselbe(an.name, neu))

    def vorab(self, lage) -> None:
        """Liest im Hintergrund, wer links in der Liste und oben im Fenster steht. Kehrt sofort zurück."""
        if getattr(self.w.haende, "unterhaltung", None) is None or not self._chat(lage) or self._gilt(lage) is not None or self._faden is not None and self._faden.is_alive():
            return
        schluessel, stand = self._schluessel(lage), self._stand

        def lies() -> None:
            try:
                fund, vorn = self.w.haende.unterhaltung(), self.w.haende.lage_vorn()
            except Exception as e:  # dann nennt ihn eben niemand
                fund, vorn = None, lage
                self.w.protokoll.schreibe("fehler", name="unterhaltung", grund=repr(e)[:200])
            if stand == self._stand and titel_kern(vorn.titel) == schluessel[1] and vorn.prozess.lower() in HUELLEN | {schluessel[0]}:  # lag inzwischen etwas anderes vorn, gehört das nicht hierher
                self._fund = (schluessel, self.w.uhr(), fund or {})
        self._faden = threading.Thread(target=lies, daemon=True, name="an wen")
        self._faden.start()

    def maus(self):
        """Wo die Maus steht; None, wo man es nicht fragen kann (die Hände der Selbstprüfung)."""
        frage = getattr(self.w.haende, "cursor", None)
        return frage() if frage is not None else None

    def _schluessel(self, lage) -> tuple:
        """Dazu gehört, wo die Maus steht: Steht sie anderswo, klickte der Nutzer inzwischen vielleicht selbst auf jemand anderen."""
        return lage.prozess.lower(), titel_kern(lage.titel), self.maus()

    def _gilt(self, lage) -> dict | None:
        f = self._fund
        return f[2] if f is not None and f[0] == self._schluessel(lage) and self.w.uhr() - f[1] < GILT_S else None

    def _gelesen(self, lage, warten_s: float) -> dict:
        ende, fund = time.perf_counter() + warten_s, self._gilt(lage)
        for _ in range(2):  # läuft noch eine Frage von vor dem letzten Klick, gilt ihre Antwort nicht: dann gleich nochmals
            if fund is not None or (rest := ende - time.perf_counter()) <= 0:
                break
            self.vorab(lage)
            if self._faden is not None:
                self._faden.join(rest)
            fund = self._gilt(lage)
        return fund or {}

    def ziel(self, lage, stuecke) -> Ziel | None:
        """An wen das geht, was gleich abgeschickt wird; None, wenn es keine Nachricht ist (ein Formular)."""
        p, satz = lage.prozess.lower(), self.w.gesagt[-1] if self.w.gesagt else ""
        geklickt_feld = self._feld[1] if self._feld[0] == p and self._feld[2] == self.maus() else ""
        stuecke = [s for s in stuecke if not any(s is x for x in self._davor)] if self._wechsel is not None and self._wechsel[0] == p else list(stuecke)
        ki, feld = an_ki(lage) or CHAT_FELD.search(glatt(lage.element or geklickt_feld)) is not None, aus_feld(lage.element) or aus_feld(geklickt_feld)
        beschrieben = next((n for s in reversed(stuecke) if not s.alt and (n := aus_feld(s.name))), "")  # das Feld, in das er schrieb; er klickt gerade auf "Senden"
        if not (ki or feld or beschrieben or self._chat(lage)):
            return None
        mail = p in MAIL or MAIL_TITEL.search(glatt(lage.titel)) is not None
        titel = "" if feld or self.wechselt(lage) else aus_titel(lage.prozess, lage.titel)
        getippt = next((" ".join(s.text.split())[:NAME_MAX] for s in stuecke if mail and glatt(s.name).rstrip(":") in {glatt(a).rstrip(":") for a in AN_FELD}), "")
        geklickt = self._geklickt.get(p, [])
        # Steht der Name schon im Feld oder im Titel, wartet er auf nichts: Die Liste daneben braucht es nur, um zu sehen, ob eine andere besser passt
        fund = self._gelesen(lage, 0.0 if feld or titel or getippt or beschrieben else WARTET_S)
        fenster, wie = ("", "") if mail else aus_fenster(fund, geklickt[-1] if geklickt else "")
        name, woher = next(((n, w) for n, w in ((feld, "feld"), (getippt, "an"), (", ".join(fund.get("an") or [])[:NAME_MAX] if mail else "", "an"), (titel, "titel"),
                                               (fenster if wie == "kopf" else "", wie), (beschrieben, "feld"), (fenster, wie)) if n), ("", ""))
        andere = [n for n, _ in fund.get("liste") or []]
        doch = "" if mail else zweifel(satz, name, andere, len(geklickt))
        if (glatt(name), glatt(doch)) in self.bejaht:
            doch = ""
        worte, er_sieht_es = genannt(satz), _HIER.search(_INHALT.split(satz, 1)[0]) is not None  # "Schreib hier rein": Das hat er vor sich
        self.w.protokoll.schreibe("an_wen", prozess=lage.prozess, woher=woher or "unbekannt", ki=ki, andere=len(andere), zweifel=bool(doch))  # nie, wer es ist
        beim_namen = er_sieht_es or any(_trifft(w, worte) for w in _kern(name))
        return Ziel(name, ki, doch, woher, bool(geklickt) and not beim_namen, beim_namen)

    def noch_dort(self, ziel: Ziel, lage) -> bool:
        """Nach der Karte: Ist noch dieselbe Unterhaltung offen? Nur, wo weder Feld noch Titel sie nennen; dort merkte es sonst niemand."""
        if ziel.woher not in ("kopf", "klick"):
            return True
        geklickt = self._geklickt.get(lage.prozess.lower(), [])
        self._vergiss()
        fund = self._gelesen(lage, WARTET_S * 2)
        return not fund or glatt(aus_fenster(fund, geklickt[-1] if geklickt else "")[0]) == glatt(ziel.name)
