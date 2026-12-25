"""[freigabe] karten = "wichtig", im Menü "Karten: Nur bei Wichtigem".

Reine Logik ohne Windows. Hier, und nur hier, steht, was dann ohne Karte und ohne Countdown läuft: was sich zurücknehmen lässt und niemand anderen betrifft. Es ist eine Liste dessen, was sicher
unwichtig ist. Was nicht darauf steht, auch alles, was hier niemand kennt, ist wichtig und bekommt seine Karte wie immer:
Text an andere, den er weder diktiert noch ausdrücklich zu senden verlangt hat; löschen, überschreiben, ungespeichert schliessen; bezahlen, bestellen, kündigen; installieren, Heruntergeladenes starten, mehr
Rechte; Adressen mit Zusätzen auf unbekannten Seiten; Befehle im Terminal, die befehle.py und aufraeumen.py nicht sicher als lesend oder zurücknehmbar kennen. Gesperrtes bleibt gesperrt, das entscheidet vorher der Pförtner.

Gelten darf die Liste nur in einem Auftrag, der sicher vom Nutzer kommt: Taste, Tastatur, Klick, oder sein Name unter den Bedingungen von Dirigent.wie_taste. Nie für verbundene Chats, nie bei "Hör immer
zu", nie, wenn er in seinem Auftrag gefragt werden will. Das prüft Werkzeuge._seins.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .machselber import Freibrief, arten_im_text, harmloser_entwurf, ordnender_entwurf, umkehrbar
from .pfoertner import Entscheid, Lage, Regeln, glatt
from .verlangt import OHNE_NOTE, an_ki, seite, will
from .weiche import norm

WIE = "wie"  # statt True: Ohne Taste gesagt, zählt aber wie mit Taste (Dirigent.wie_taste). Wo es die wirkliche Taste braucht, steht "is True"


class _Frei(int):
    """Zählt in jeder Bedingung als "ohne Taste" und bleibt doch erkennbar."""

    def __repr__(self) -> str:
        return "FREI"


FREI = _Frei(0)  # statt False: ohne Namen und ohne Taste gesagt, und er verstand aus der Lage, dass er gemeint ist (gemeint.py). Er trägt das überallhin mit: Karten warten dann immer, und mehr Rechte gibt es so nie. Geprüft wird mit "is FREI"
# So sagt man, dass er wegen genau dieses Auftrags fragen soll. Dann zeigt er jede Karte wie sonst
_FRAG_MICH = re.compile(r"\b(?:frage?|fragst)\s+(?:(?:mich|mir|aber|bitte|zuerst|erst|vorher|jedes\s+mal|immer|noch|dann|doch|lieber|bei\s+mir)\s+)*(?:nach\b|vorher|zuerst|erst|bevor|jedes\s+mal|immer|wenn|ob\s+(?:das|es|ich|du|ok))|"
                        r"\bfrage?\s+(?:bei\s+)?mich\b(?!\s+(?:\w+\s+)*(?:ab|aus)\b|\s+(?:was|etwas|nicht|nichts|nie)\b)|\bzeige?\s+(?:(?:mir|es|das|sie|ihn|den|die|bitte|aber|entwurf)\s+)*(?:zuerst|vorher|erst|bevor)\b(?=\s*$|\s+(?:den\s+entwurf|was|wie|es|und|dann|du|bevor)\b)|\b(?:erst|zuerst|vorher)\s+fragen\b|\b(?:lass|will)\s+(?:mich|ich)\s+(?:es\s+|das\s+)?(?:zuerst|vorher|erst)\b|"
                        r"\bbevor\s+du\s+(?:etwas|was|es|das|irgendetwas)\b|\b(?:nicht|nichts)\s+(?:\w+\s+){0,2}ohne\s+(?:zu\s+|mich\s+zu\s+|mein\s+)?(?:fragen|ja|okay|ok)\b|"
                        r"\b(?:ask|check\s+with)\s+me\b(?!\s+(?:again|anymore|every|all))|\bshow\s+(?:me|it|them)\b(?:\s+\w+){0,4}\s+(?:first|before)\b|\bbefore\s+you\s+(?:do|send|move|change)\b|\bwithout\s+(?:my\s+(?:ok|okay|yes)|checking)\b")


def will_gefragt_werden(satz: str) -> bool:
    """"Räum auf, aber frag mich, bevor du etwas verschiebst". Nie "Frag nicht" und nie "Frag Lea"."""
    from .machselber import frag_nicht_mehr
    t = re.sub(r"\b(?:don\s?t|do\s+not|nicht|never|stop|quit|without)\s+(?:\w+\s+)?ask(?:ing)?\b(?:\s+me)?", " ", norm(satz or ""))
    return bool(_FRAG_MICH.search(t)) and not frag_nicht_mehr(satz)


@dataclass(frozen=True)
class Fall:
    """Eine Handlung, wegen der der Pförtner fragt, und was die Werkzeuge dazu wissen."""
    aktion: str
    tasten: str
    lage: Lage
    e: Entscheid
    stuecke: list = field(default_factory=list)  # was Morph hier schrieb und noch nicht abschickte (verlangt.Stueck)
    brief: Freibrief = field(default_factory=Freibrief)  # sein "Ja zu allem" mit dem, was er ausnahm
    terminal: bool = False  # öffnet nur ein gewöhnliches Terminal
    gesagt: bool = False  # nennt sein eigener Satz genau diese Handlung (verlangt.verlangt)? Beim Senden: "und schick es ab"
    diktiert: str = ""  # verlangt.diktiert: "ganz", "fast" oder ""
    gesehen: bool = False  # zu genau diesem Text sagte er eben an einer Karte Ja
    an: object | None = None  # an wen es geht (empfaenger.Ziel)
    wiederholt: bool = False  # aus "Nochmal"
    satz: str = ""  # sein letzter Satz in diesem Auftrag
    nur_ok: object = staticmethod(lambda: False)  # () -> bool: Hat das Fenster nichts als "OK"?


def ohne_karte(f: Fall, regeln: Regeln) -> str:
    """Warum diese Handlung keine Karte braucht (fürs Protokoll), sonst "": Dann ist sie wichtig."""
    e = f.e
    if f.brief.unklar or f.lage.passwort:
        return ""
    if f.terminal:
        return "terminal" if f.brief.deckt({"terminal", "starten"}) else ""  # was dort dann läuft, prüft er Befehl für Befehl
    if e.warten:  # löschen, installieren, starten, Adressen mit Zusätzen, Einfügen im Terminal
        return ""
    if e.harmlos:
        return "harmlos"
    if programmiert(f, regeln):
        return "programmieren"
    if e.sendet == "ja" or f.diktiert:
        return _senden(f)
    if f.wiederholt or not f.brief.deckt({"anmelden" if e.wort in ("login", "log in", "sign in") else "bestaetigen"}):
        return ""
    if e.wort == "commit" and f.lage.prozess.lower() in regeln.browser:  # auf GitHub sehen ihn die andern sofort: Das ist kein Commit auf diesem PC, sondern schon der Push
        return "verlangt" if f.gesagt else ""
    if umkehrbar(f.aktion, f.tasten, f.lage, e, f.stuecke, regeln):
        return "umkehrbar"
    if e.wort == "ok" and f.aktion in ("left_click", "klick_element") and not f.tasten and f.lage.prozess.lower() not in regeln.browser and f.nur_ok():
        return "nur ok"  # ein Hinweis, den man nur zur Kenntnis nehmen kann: Entscheiden lässt sich dort nichts
    return ""


# "Lös die Aufgabe und teste sie": Beim Programmieren gehört Laufenlassen dazu, und eine Lösung auf einer Übungsseite liest kein Mensch
EDITOREN = frozenset({"code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "pycharm64.exe", "idea64.exe", "clion64.exe", "webstorm64.exe", "devenv.exe"})
UEBUNGSSEITEN = frozenset({"leetcode", "neetcode", "hackerrank", "codeforces", "codewars", "code expert", "codeexpert"})
_WETTKAMPF = re.compile(r"contest|wettkampf|wettbewerb|assessment|interview|prüfung|exam", re.I)
_LAUFEN = frozenset("run ausführen starten code python java file datei test tests all alle cell zelle current aktuelle ohne without debugging debug".split())
_ABGEBEN = frozenset("submit einreichen abgeben code solution lösung".split())


def _will(vorn: str, hinten: str, mehr: str) -> re.Pattern:
    """Ein Teilsatz, dessen Tunwort eines von diesen ist. Es zählt der Platz, nicht das Wort: "Test", "Lauf", "run" und "Lösung" stehen auch als Ding da ("Lösch den Test", "Rename the run function"). Als Befehl
    steht das Tunwort zuvorderst ("Teste das", "Run it") oder, nach "Kannst du" und dergleichen, zuhinterst ("das mal testen", "führ das aus")."""
    noch = r"(?: (?:bitte|mal|jetzt|gleich|nochmal|please|now|again))*$"
    return re.compile(rf"^(?:{vorn})\b|^(?:das|den|die|es|ihn|sie|mir|uns|soll|sollst|musst|lass|(?:dies|mein|all|ein)\w*)\b.*\b(?:{hinten}){noch}|\b(?:you|want|need|like|try) to (?:{vorn})\b|(?:{mehr}){noch}")


_LOESEN = r"lös(?:e|en|t|st)?|solve"
_WILL_LAUFEN = _will(rf"{_LOESEN}|test(?:e|en|et)?|prob(?:e|ier\w*)?|try(?! to\b)|run|lauf(?:e|t)?|debugg?(?:e|en)?|programmier(?:e|en|t|st)?",
                     "lösen|testen|(?:aus)?probieren|ausführen|laufen lassen|debuggen|programmieren", r"^lass\b.*\blaufen|.*\bzum laufen(?: bringen)?|^(?:let|make|have)\b.*\brun|^führ(?:e|en|t)?\b.*\baus")
_WILL_ABGEBEN = _will(rf"{_LOESEN}|submit", "lösen|einreichen|abgeben", r"^let s submit(?: it| this| that)?|^reich(?:e|en|t)?\b.*\bein|^gib\b.*\bab")


def programmiert(f: Fall, regeln: Regeln) -> bool:
    """"Run" im Editor, wenn er etwas lösen, testen oder laufen lassen will, "Run" auf einer Übungsseite immer, "Submit" dort nur, wenn er es lösen oder abgeben lässt."""
    p, wo, worte = f.lage.prozess.lower(), seite(f.lage), set(re.findall(r"\w+", glatt(f"{f.lage.element} {f.lage.sichtbar}")))
    if f.aktion not in ("left_click", "klick_element") or f.tasten or f.wiederholt or not f.brief.deckt({"bestaetigen"}) or "senden" in f.brief.ausser:
        return False
    uebt = p in regeln.browser and wo in UEBUNGSSEITEN
    if f.e.wort in ("run", "ausführen"):
        return worte <= _LAUFEN and (uebt or p in EDITOREN and will(f.satz, _WILL_LAUFEN))
    return f.e.wort in ("submit", "einreichen", "abgeben") and worte <= _ABGEBEN and uebt and f.lage.adresse in OHNE_NOTE.get(wo, ()) and not _WETTKAMPF.search(f.lage.titel) and will(f.satz, _WILL_ABGEBEN)


# Was zum Rahmen jedes Fensters gehört: Damit entscheidet man nichts
_RAHMEN = frozenset({"schliessen", "schließen", "close", "minimieren", "minimize", "maximieren", "maximize", "wiederherstellen", "verkleinern", "restore", "system", "hilfe", "help", "app", "anwendung", "application"})


def nur_ok(elemente) -> bool:
    """Gibt es in diesem Fenster ausser seinem Rahmen nur einen Knopf "OK" und nichts, was man wählen oder ausfüllen kann? Weggehen ist dort das Einzige, was man tun kann. elemente: uia.elemente()."""
    uebrig = [e for e in elemente if not (e.typ in ("button", "menuitem", "menubar", "titlebar", "splitbutton") and glatt(e.name) in _RAHMEN)]
    return len(uebrig) == 1 and uebrig[0].typ == "button" and glatt(uebrig[0].name) == "ok"


_NUR_AB = frozenset({"", "senden", "send", "send now", "abschicken", "absenden", "submit", "antworten senden"})  # auch bei Claude gibt es "Veröffentlichen": Das sehen alle


def _senden(f: Fall) -> str:
    """Senden läuft nur, wenn der Text oder das Abschicken von ihm ist und feststeht, wohin. An Claude oder ChatGPT betrifft es niemand anderen."""
    neue = [x for x in f.stuecke if not x.alt]
    if f.wiederholt or "senden" in f.brief.ausser or f.brief.nur or any(x.fremd for x in f.stuecke) or getattr(f.an, "zweifel", "") or getattr(f.an, "ausgesucht", False):
        return ""  # Eingefügtes hat er vielleicht nie gesehen, und wo Claude die Unterhaltung wählte, sieht er zuerst, welche
    if an_ki(f.lage):
        return "an eine KI" if f.e.sendet == "ja" and neue and f.e.wort in _NUR_AB else ""
    if not getattr(f.an, "name", ""):  # Windows nennt niemanden
        return ""
    if f.e.wort not in _NUR_AB and not f.gesagt:  # "Schreib Tom: ..." heisst abschicken, nicht veröffentlichen, kündigen oder bewerben
        return ""
    return "diktiert" if f.diktiert == "ganz" or f.gesehen else "verlangt" if f.gesagt and getattr(f.an, "genannt", False) else ""


def befehle_ohne_karte(alle, brief: Freibrief) -> bool:
    """Kennt er jeden dieser Befehle (befehle.Einordnung) sicher als lesend oder als blosses Aufräumen, das man zurücknehmen kann? Was der Nutzer nur wörtlich nannte, ist deswegen noch nicht umkehrbar."""
    return bool(alle) and all(x.art == "liest" or x.ordnet is not None and brief.deckt(x.ordnet.arten) for x in alle)


def entwurf_ohne_karte(text: str, brief: Freibrief) -> bool:
    """Claudes eigene Karte (`freigabe`): nur Stummschalten, Ansicht, Fenster zu, oder Dateien ordnen."""
    return not (brief.unklar or arten_im_text(text) & brief.ausser) and harmloser_entwurf(text) or ordnender_entwurf(text, brief)
