"""Hat der Nutzer genau diese Handlung selbst verlangt? Dann zeigt die Karte sie nur kurz, statt auf ein Ja zu warten.

Verglichen wird nur sein eigener Satz aus diesem Auftrag mit dem, was Windows am Ziel nennt. Was Claude behauptet und was auf dem Bildschirm steht,
kommt hier nie hinein. Es zählt nur ein klarer Befehl ("Klick auf Commit changes", "Commit das", "Speicher es nicht", "Schick es ab"): kein Wort, das
irgendwo im Satz vorkommt, keine Frage, keine Bedingung, kein Entweder-oder. Im Zweifel nein, dann kommt die Karte wie sonst.

Für Text, der nach aussen geht, gilt dazu: Hat der Nutzer ihn Wort für Wort diktiert, ist es seiner. Hat Claude ihn formuliert, hat er ihn noch nicht
gesehen, und die Karte wartet mit dem ganzen Wortlaut.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .erlaubnis import empfaenger
from .pfoertner import (CHAT_FELD, CHAT_PROGRAMME, CHAT_TITEL, CTRL, EINRICHTEN, ENTER, LOESCHEN, MAIL, MAIL_TITEL, SELBST_GENUEGT, Entscheid, Lage, Regeln, _nachrichtenfeld, glatt,
                        hat_wort, schritte, unter_leuten)
from .weiche import fragt, norm

KI_PROGRAMME = frozenset({"claude.exe", "chatgpt.exe"})
KI_SEITEN = frozenset({"claude", "chatgpt", "gemini", "google gemini", "copilot", "microsoft copilot"})
OHNE_NOTE = {"leetcode": ("leetcode.com", "www.leetcode.com", "leetcode.cn"), "neetcode": ("neetcode.io", "www.neetcode.io")}  # Übungsseiten, auf denen er abgeben darf, so oft er will, und ihre Adressen. Nie Code Expert: Dort zählt es für die Note
KI_ADRESSEN = frozenset({"claude.ai", "chatgpt.com", "chat.openai.com", "gemini.google.com", "copilot.microsoft.com"})
# Auf denselben Rechnern liegen auch veröffentlichte Seiten und Helfer, die jemand anderes gemacht hat: Was man dort eingibt, bekommt vielleicht er. Als KI zählt darum nur ein eigenes Gespräch
_KI_GESPRAECH = re.compile(r"(?:claude\.ai(?:/(?:new|recents|chats|projects|(?:chat|project)/[^/]+|code(?:/(?!artifact)[^/]+)?))?|chat(?:gpt|\.openai)\.com(?:/(?:c/[^/]+|g/g-p-[^/]+(?:/.*)?))?|"
                           r"gemini\.google\.com(?:/u/\d+)?(?:/app(?:/[^/]+)?)?|copilot\.microsoft\.com(?:/chats(?:/[^/]+)?)?)/?")
BROWSERNAMEN = frozenset({"google chrome", "brave", "microsoft edge", "mozilla firefox", "opera", "vivaldi", "arc", "persönlich", "personal"})

_TRENNER = re.compile(r"[,;:.!\n]+|\s(?:und|dann|danach|anschliessend|and|then)\s", re.I)
# Damit beginnt ein Teilsatz oft, ohne dass es etwas ändert
_VORSPANN = re.compile(r"^(?:(?:hey|ok|okay|ja|yes|gut|super|so|also|bitte|jetzt|mal|und|dann|danach|nun|noch|please|now|just|then|and|also|einfach|schnell|du|sie|morph|morph|"
                       r"kannst\s+du|könntest\s+du|können\s+sie|könnten\s+sie|würdest\s+du|can\s+you|could\s+you)\s+)+")
# Eines davon irgendwo, und es ist kein klarer Befehl mehr: verneint, bedingt, entweder oder, zuerst ansehen
_KEIN_BEFEHL = re.compile(r"\b(?:nicht|nichts|nie|niemals|nein|kein\w*|ohne|bevor|vorher|wenn|falls|sobald|ob|oder|sondern|statt|stattdessen|lieber|vielleicht|eventuell|glaub\w*|warte\w*|ausser|bis|"
                          r"frag\s+mich|zeig\w*\s+(?:(?:es|das|ihn|sie)\s+|mir)|lass\s+mich|entwurf|vorschlag|vorbereiten|bereite|"
                          r"not|no|don\s?t|doesn\s?t|never|without|before|until|if|unless|when|once|or|instead|rather|maybe|perhaps|wait|except|draft|ask\s+me|show\s+me|let\s+me)\b")
# Unmittelbar vor "schick es ab" gilt das dem Senden; weiter vorn ist es sein Text ("Schreib Lea, dass ich nicht komme, und schick es ab")
_BEDINGT = re.compile(r"^(?:(?:aber|nur|erst|und|but|only|first)\s+)*(?:wenn|falls|sobald|sofern|bevor|nachdem|ob|warte\w*|zeig\w*|frag\s+mich|lass\s+mich|(?:noch\s+)?nicht|if|when|once|before|after|unless|until|wait|show|ask\s+me|let\s+me|not)\b")
_BEI_KNOPF = r"(?:\s+(?:hier|da|dort|mal|bitte|jetzt|noch|nochmal|nochmals|einfach|here|please|now|again))*"
_KNOPF_VORN = re.compile(rf"^(?:klick(?:e)?|click|drück(?:e)?|drücke|press|hit|tap|tipp(?:e)?\s+auf|wähl(?:e)?){_BEI_KNOPF}(?:\s+(?:auf|on))?(?:\s+(?:den|die|das|dem|der|the))?(?:\s+(?:knopf|button|taste|key))?\s+(?P<name>.+)$")
_KNOPF_HINTEN = re.compile(r"^(?:auf\s+)?(?:(?:den|die|das)\s+)?(?P<name>.+?)\s+(?:an)?(?:klicken|drücken|tippen)$")
_KNOPF_REST = re.compile(r"(?:\s+(?:knopf|button|taste|key|link|oben|unten|rechts|links|da|dort|hier|bitte|jetzt|mal|nochmal|nochmals|noch|einmal|now|please|again|here|there))+$")
# So viel mehr darf auf dem Knopf stehen, als er sagte: Es ändert nichts daran, was er tut ("Commit changes", "Nachricht senden"), anders als "Commit and push"
_ZUSATZ = frozenset("nachricht message mail email e kommentar comment antwort änderungen änderung changes change jetzt now timer stoppuhr prompt formular form".split())
_ES = (r"(?:\s+(?:das|es|s|ihn|sie|dies|die|den|dem|der|diese|diesen|dieses|meine|meinen|alles|it|this|that|the|my|bitte|mal|jetzt|gleich|so|nun|now|please|nachricht|message|mail|email|e|"
       r"antwort|reply|kommentar|comment|änderung|änderungen|change|changes|formular|form|beitrag|post|prompt|text|frage|datei|file|bild|picture|dokument|document|du|selber|selbst|doch|einfach|yourself))*")
_AB = r"(?:\s+(?:ab|los|raus|weg|off))?"
_SENDEN = rf"(?:schick(?:e|s)?|sende?|send){_ES}{_AB}|(?:das\s+|es\s+|die\s+\w+\s+)?(?:abschicken|absenden|senden)"
_BEFEHL = {  # Wort im Knopf -> was der Nutzer sagt, wenn er genau das will. Löschen, Installieren, Kündigen und Bewerben fehlen: Dort muss er den Knopf nennen oder zustimmen
    **dict.fromkeys(("senden", "send", "send now", "abschicken", "absenden", "antworten senden"), _SENDEN),
    **dict.fromkeys(("submit", "einreichen", "abgeben"), rf"{_SENDEN}|reich(?:e)?{_ES}\s+ein|gib{_ES}\s+ab|submit{_ES}|hand{_ES}\s+in|{_ES}\s*(?:einreichen|abgeben)"),
    **dict.fromkeys(("post", "posten", "publish", "veröffentlichen"), rf"poste?{_ES}|publish{_ES}|veröffentliche?{_ES}|(?:das\s+|es\s+)?(?:posten|veröffentlichen)"),
    "commit": rf"(?:commit|committe|commite){_ES}|mach(?:e)?(?:\s+(?:mir|bitte|jetzt|mal|den|einen|das|the|a))*\s+commit|make\s+(?:the|a)\s+commit|(?:das\s+|es\s+)?committen",
    "push": rf"(?:push|pushe){_ES}|(?:das\s+|es\s+)?pushen", "merge": rf"merge{_ES}|(?:das\s+|es\s+)?mergen", "sync": rf"(?:sync|synce|synchronisiere?){_ES}",
    **dict.fromkeys(("zurücksetzen", "reset"), rf"(?:setz(?:e)?|stell(?:e)?){_ES}(?:\s+(?:timer|stoppuhr|uhr|zähler))?\s+zurück|(?:reset|resette){_ES}(?:\s+(?:timer|stopwatch|counter))?|"
                                               r"(?:(?:das|es|den|die)\s+)?(?:\w+\s+)?zurücksetzen"),
    **dict.fromkeys(("anmelden", "login", "log in", "sign in"), r"(?:meld(?:e)?|logg?(?:e)?)\s+mich(?:\s+(?:hier|da|dort|bitte|jetzt|mal))*\s+(?:an|ein)|(?:log|sign)\s+(?:me\s+)?in|(?:mich\s+)?(?:anmelden|einloggen)"),
    **dict.fromkeys(("teilen", "share"), rf"teil(?:e)?{_ES}|share{_ES}"),
    **dict.fromkeys(("hochladen", "upload"), rf"lad(?:e)?{_ES}\s+hoch|upload{_ES}|(?:das\s+|es\s+|die\s+\w+\s+)?hochladen"),
}
_NICHT_SPEICHERN = re.compile(rf"^(?:(?:speicher(?:e)?|sicher(?:e)?){_ES}(?:\s+aber)?\s+nicht|(?:das\s+|es\s+|bitte\s+)*nicht\s+speichern|(?:schliess(?:e)?|mach|beend(?:e)?){_ES}(?:\s+(?!nicht\b)\w+)?(?:\s+zu)?\s+ohne\s+(?:(?:es|das)\s+)?(?:zu\s+)?speichern|"
                              rf"ohne\s+(?:zu\s+)?speichern(?:\s+(?:schliessen|beenden))?|verw[ei]rf(?:e)?{_ES}|(?:don\s?t|do\s+not)\s+save{_ES}|(?:close|quit|exit){_ES}(?:\s+\w+)?\s+without\s+saving|discard{_ES}|"
                              r"(?:klick(?:e)?|drück(?:e)?|click|press)(?:\s+(?:auf|on))?(?:\s+(?:den|the))?(?:\s+(?:knopf|button))?\s+(?:nicht\s+speichern|don\s?t\s+save))$")
_ENTER = re.compile(r"^(?:drück(?:e)?|press|hit)(?:\s+(?:die|the|mal|bitte|jetzt|now))*\s+(?:enter|return|eingabe(?:taste)?|enter\s?taste)(?:\s+key)?$")
# Danach kommt der Inhalt einer Nachricht oder eines Texts: Was darin steht, ist nie ein Befehl
_DIKTAT = re.compile(r"\b(?:schreib\w*|sag|sage|antworte\w*|frag|frage|tipp|tippe|notier\w*|such|suche|google|formulier\w*|write|say|tell|reply|answer|ask|type|search|text)\b")
_SCHREIBT = r"(?:schreib(?:e)?|sag(?:e)?|antworte|frag(?:e)?|schick(?:e)?|sende?|poste?|kommentier(?:e)?|write|say|tell|text|send|reply|answer|message|ask|post|comment)"
# Zwischen "Schreib" und dem Text: Was hier steht, geht nicht verloren
_BRUECKE = frozenset("dem der den die das ihm ihr ihnen ihn mir an auf in per bei im ins mal bitte kurz einfach folgendes nur nachricht message antwort reply kommentar comment text chat feld über via to the a an on in my "
                     "him her them just please saying that mit with zurück back eine einen ein mail whatsapp slack discord teams telegram signal messenger instagram gmail outlook".split())
# Diese Wörter in Titel und Feldnamen nennen nie den Empfänger
_ALLGEMEIN = _BRUECKE | frozenset("google chrome brave edge firefox microsoft mozilla opera vivaldi neue neuer neues new direct direktnachricht unterhaltung conversation und and schreiben eingeben senden type write enter hier "
                                  "here exe app web posteingang inbox prompt chat chats messages nachrichten messaging facebook linkedin google workspace business dm "
                                  "persönlich personal profil profile weitere weiteren seite seiten more page pages other".split())  # die letzten hängt Edge an den Titel
_FUERWORT = frozenset("ich du er sie es wir ihr man i you he she it we they das dies this that".split())  # nie ein Name, auch gross geschrieben
_ERLAUBT_IM_TEXT = frozenset(".,;:!?'\"()-\u2013\u2014\u2026\u2019\u2018\u201c\u201d\u201e\u00ab\u00bb \n\r%&€$+")


@dataclass
class Stueck:
    """Was Morph in ein Feld geschrieben hat, das noch nicht abgeschickt ist."""
    prozess: str
    feld: tuple
    name: str
    text: str
    alt: bool = False  # aus einem früheren Auftrag: Der Nutzer hat es dort stehen sehen
    fremd: bool = False  # eingefügt statt getippt (Zwischenablage, Bild): nie diktiert
    alles: bool = False  # Strg+A: Der nächste Text ersetzt diesen
    genau: bool = True  # steht es sicher noch so im Feld? Nach einer Pfeiltaste oder Rückgängig vielleicht nicht
    da: bool = True  # kam es überhaupt an? False: abgelehnt, bevor das erste Zeichen dastand
    ort: object | None = field(default=None, compare=False)  # auf welcher Seite (seiten.Ort); None heisst unbekannt


def an_ki(lage: Lage) -> bool:
    """Geht es sicher an Claude, ChatGPT oder Gemini statt an einen Menschen? Im Browser zählt die Adresse, die Windows dort liest: So wie im Titel kann sich auch ein Server in Discord oder ein Forum nennen."""
    return lage.prozess.lower() in KI_PROGRAMME or lage.adresse in KI_ADRESSEN and nennt_sich_ki(lage)


def ki_rechner(rechner: str, weg: str) -> str:
    """Was in Lage.adresse steht. Auf dem Rechner einer KI hängt der Anfang des Wegs daran, sobald es nicht sicher ein eigenes Gespräch ist ("claude.ai/public"): Dann gilt sie als irgendeine Seite."""
    return f"{rechner}/{weg.split('/')[1]}" if rechner in KI_ADRESSEN and weg.strip("/") and not _KI_GESPRAECH.fullmatch(rechner + weg) else rechner


def nennt_sich_ki(lage: Lage) -> bool:
    """Sieht es im Browser so aus, nach dem Namen der Seite am Schluss des Titels?"""
    p = lage.prozess.lower()
    if p in KI_PROGRAMME or p in CHAT_PROGRAMME or p in MAIL or p.endswith("webview2.exe"):
        return False
    return seite(lage) in KI_SEITEN


def seite(lage: Lage) -> str:
    """Der Name der Seite am Schluss des Titels, ohne den des Browsers: "Two Sum - LeetCode - Brave" gibt "leetcode"."""
    teile = [t for t in re.split(r"\s[-\u2013\u2014|\u00b7]\s", glatt(lage.titel)) if t not in BROWSERNAMEN]
    return teile[-1] if teile else ""


def will(satz: str, muster: re.Pattern) -> bool:
    """Verlangt er das in einem klaren Befehl, also ohne "nicht", "wenn" oder "zeig mir zuerst"?"""
    return any(muster.search(t) for t in _befehle(satz))


_SUCHT = re.compile(r"\b(?:such\w*|find\w*|google\w*|search\w*|look\s+(?:for|up)|schlag\w*)\b")
SUCHWOERTER_MAX = 8


def gesucht(satz: str, stuecke) -> bool:
    """Sind es nur Suchwörter? "Such auf Reddit nach Wärmepumpen": Sein ganzer Satz ist eine Suche, und was Morph tippte, ist kurz und kein Satz an jemanden. "Such Lea und gratulier ihr" ist mehr."""
    from .machselber import _SATZ
    s, neue = norm(satz or ""), [x for x in stuecke if not x.alt]
    return bool(neue) and bool(_SUCHT.search(s)) and not re.search(rf"\b{_SCHREIBT}\b|\b(?:und|dann|danach|and|then)\b", s) and \
        not any(x.fremd or len(x.text.split()) > SUCHWOERTER_MAX or _SATZ.search(x.text) for x in neue)


def _kommentar(titel: str, stuecke) -> bool:
    """Auf YouTube sucht man meistens; steht dort ein Satz, ist es wohl ein Kommentar."""
    from .machselber import _SATZ
    return re.search(r"(?:^| - )youtube(?= - |$)", titel) is not None and any(_SATZ.search(x.text) for x in stuecke if not x.alt)


def an_menschen(lage: Lage, stuecke, regeln: Regeln, satz: str = "") -> bool:
    """Steht dort, wo Morph geschrieben hat, sicher oder wahrscheinlich eine Nachricht an jemanden? satz: der Auftrag, wie der Nutzer ihn sagte."""
    p, titel = lage.prozess.lower(), glatt(lage.titel)
    return not an_ki(lage) and (p in CHAT_PROGRAMME or p in MAIL or bool(CHAT_TITEL.search(titel) or MAIL_TITEL.search(titel)) or
                                unter_leuten(lage, regeln) and not gesucht(satz, stuecke) or p in regeln.browser and _kommentar(titel, stuecke) or
                                any(_nachrichtenfeld(Lage(p, "", s.name, "edit"), regeln) and not CHAT_FELD.search(glatt(s.name)) for s in stuecke))


def _worte(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", glatt(text))


def _teilsaetze(satz: str, weckwoerter=()) -> list[str]:
    return [t for t in (_VORSPANN.sub("", norm(roh) + " ").strip() for roh in _TRENNER.split(satz)) if t]


def _befehle(satz: str, stuecke=()) -> list[str]:
    """Seine Befehle, Teilsatz für Teilsatz; leer, wenn der Satz kein klarer Befehl ist. Ab "Schreib ..." ist alles Inhalt, nur ein Schluss wie "und schick es ab" nicht."""
    if not satz or fragt(satz):
        return []
    teile = _teilsaetze(satz)
    ab = next((i for i, t in enumerate(teile) if _DIKTAT.search(t)), None)
    if ab is not None:
        schluss = [teile[-1]] if len(teile) > ab + 1 and re.fullmatch(_SENDEN, teile[-1]) else []
        if schluss and any(norm(s.text).endswith(schluss[0]) for s in stuecke):  # "Schreib Tom: Schick es ab"
            schluss = []
        if schluss and (_KEIN_BEFEHL.search(teile[ab]) or _BEDINGT.search(teile[-2])):  # "Schreib einen Entwurf, falls er gut ist, schick ihn ab"
            schluss = []
        teile = teile[:ab] + schluss
    speichern = [t for t in teile if _NICHT_SPEICHERN.match(t)]
    if any(_KEIN_BEFEHL.search(t) for t in teile if t not in speichern):
        return []
    return teile


def _beschriftung(name: str) -> list[str]:
    """Die Wörter auf dem Knopf, ohne das Tastenkürzel dahinter ("Senden (Strg+Enter)")."""
    return _worte(re.sub(r"\((?:strg|ctrl|alt|umschalt|shift|cmd|\u2318)[^)]*\)", "", glatt(name)))


def nur_dieses_wort(lage: Lage, wort: str) -> bool:
    """Steht auf dem Knopf, im Namen und in der Aufschrift, nichts als dieses Wort und was nichts daran ändert ("Commit changes", nie "Commit and push")?"""
    return bool(lage.element.strip()) and all(set(_worte(wort)) <= set(w) and set(w) - set(_worte(wort)) <= _ZUSATZ for w in (_beschriftung(lage.element), _beschriftung(lage.sichtbar)) if w)


def _knopf_genannt(teile: list[str], name: str, wort: str) -> bool:
    """Nennt er diesen Knopf ("Klick auf Commit changes")? Auf dem Knopf darf nur mehr stehen, was nichts daran ändert."""
    label = _beschriftung(name)
    for t in teile:
        m = _KNOPF_VORN.match(t) or _KNOPF_HINTEN.match(t)
        gesagt = _worte(_KNOPF_REST.sub("", " " + m["name"])) if m else []
        if not gesagt or not label or not set(_worte(wort)) <= set(gesagt):
            continue
        rest = iter(label)
        if all(g in rest for g in gesagt) and set(label) - set(gesagt) <= _ZUSATZ:
            return True
    return False


def sagt_senden(satz: str, stuecke=()) -> bool:
    """Hat er gesagt, dass es abgeschickt wird ("und schick es ab", "Drück Enter")?"""
    return any(re.fullmatch(_SENDEN, t) or _ENTER.match(t) for t in _befehle(satz, stuecke))


def verlangt(satz: str, aktion: str, tasten: str, lage: Lage, e: Entscheid, stuecke=()) -> bool:
    """Nennt sein eigener Satz genau diese Handlung? stuecke: was Morph hier geschrieben hat (nur, um es nicht für einen Befehl zu halten)."""
    teile = _befehle(satz, stuecke)
    if not teile:
        return False
    if aktion == "key":
        folge = schritte(tasten) or []
        return e.sendet == "ja" and not e.warten and len(folge) == 1 and ENTER in folge[0] and folge[0] <= {ENTER, CTRL} and sagt_senden(satz, stuecke)
    if aktion not in ("left_click", "klick_element") or tasten:
        return False
    if e.sendet == "vielleicht":  # Schlimmstenfalls schickt der Klick ab, und genau das hat er verlangt. Heisst die Stelle aber anders ("Videoanruf starten"), meint er sie nicht
        return not e.warten and sagt_senden(satz, stuecke) and (lage.typ in ("document", "pane", "window", "") or not _worte(f"{lage.element} {lage.sichtbar}"))
    if not e.wort:
        return False
    name, sichtbar = glatt(lage.element), glatt(lage.sichtbar)
    if sichtbar and _worte(sichtbar) != _worte(name) and not (set(_worte(sichtbar)) <= set(_worte(name)) and e.wort in sichtbar):  # der Knopf heisst anders, als er aussieht
        return False
    heikel = {w for w in LOESCHEN | EINRICHTEN if hat_wort(f"{name} {sichtbar}", (w,))}
    if heikel - SELBST_GENUEGT or e.warten and not heikel:
        return False
    if _knopf_genannt(teile, name, e.wort):
        return True
    muster = _BEFEHL.get(e.wort)
    zuviel = set(_beschriftung(name)) - set(_worte(e.wort)) - _ZUSATZ  # "Commit das" meint nie "Commit and push"
    if e.wort in ("nicht speichern", "don't save", "dont save", "discard"):
        return not zuviel and any(_NICHT_SPEICHERN.match(t) for t in teile)
    return muster is not None and not zuviel and any(re.fullmatch(muster, t) for t in teile)


def schon_gesehen(stuecke, bejaht: str, lage: Lage | None = None, karte: str = "") -> bool:
    """Stand auf der Karte, zu der er eben Ja sagte, genau das, was Morph geschrieben hat? Mehr als ein paar Wörter ("Nachricht an Lea: ...") darf dort nicht gestanden haben, und
    kein "nicht", das im Feld fehlt. lage und karte: Nennt der Chat jemanden, der nirgends auf der Karte stand, galt sein Ja einem anderen."""
    if lage is not None and (offen := {x for x in _worte(empfaenger(lage) or (lage.titel if _nennt_andere(lage) else "")) if x not in _ALLGEMEIN and len(x) > 1}):
        auf_der_karte = _worte(karte)
        if not any(x == y or min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x)) for x in offen for y in auf_der_karte):
            return False
    rest, texte = norm(bejaht), [norm(x.text) for x in stuecke if x.text.strip()]
    if not texte or any(x.fremd or not x.genau for x in stuecke):  # nach einer Pfeiltaste oder Rückgängig steht dort vielleicht etwas anderes
        return False
    for t in texte:
        if not t or not re.search(rf"(?<!\w){re.escape(t)}(?!\w)", rest):
            return False
        rest = rest.replace(t, " ", 1)
    return len(rest.split()) <= 8 and not _KEIN_BEFEHL.search(rest)


def diktiert(satz: str, stuecke, lage: Lage) -> str:
    """Hat der Nutzer diesen Text Wort für Wort gesagt und damit verlangt, dass er hinausgeht? "ganz": ja, und das Feld nennt den, den er nannte. "fast": ja, nur sagt Windows nicht, an
    wen es geht. "": nein oder nicht sicher. Verlangt wird der ganze Text: Fehlt ein Wort ("nicht"), ist es nicht mehr seiner."""
    if len(stuecke) != 1 or stuecke[0].fremd or stuecke[0].alt or not stuecke[0].genau or not satz:
        return ""
    text = stuecke[0].text
    if any(z not in _ERLAUBT_IM_TEXT and not z.isalnum() and unicodedata.category(z) not in ("Mn", "Mc") for z in text):  # Emoji, @, #, /: hat er nicht gesagt
        return ""
    w, t = norm(satz).split(), norm(text).split()
    if not t:
        return ""
    wer = empfaenger(lage)
    namen = set(_worte(wer) if wer else _worte(f"{lage.element} {lage.titel}")) - _ALLGEMEIN
    for i in range(len(w) - len(t), 0, -1):
        if w[i:i + len(t)] != t:
            continue
        kopf, rest = _VORSPANN.sub("", " ".join(w[:i]) + " ").split(), " ".join(w[i + len(t):])
        rest = _VORSPANN.sub("", rest + " ").strip()
        if rest and not re.fullmatch(_SENDEN, rest) or not kopf or not re.fullmatch(_SCHREIBT, kopf[0]) or _KEIN_BEFEHL.search(" ".join(kopf)):
            continue
        if not _vollstaendig(satz, i - len(kopf), i, bool(wer)):
            return ""
        dazwischen = [x for x in kopf[1:] if x not in _BRUECKE]
        genannt = [x for x in dazwischen if x in namen]
        fremd = [x for x in dazwischen if x not in namen]
        if genannt and not fremd and not re.search(r",|\+|&|\b(?:und|and)\b", wer) and (wer or _im_chat(lage)):  # der Betreff einer Mail nennt nicht den Empfänger
            return "ganz"
        if wer and fremd or len(fremd) > 2 or fremd and _nennt_andere(lage):  # Das Feld oder das Fenster nennt jemand anderen, oder von seinem Text fehlt der Anfang
            return ""
        return "fast"
    return ""


def _im_chat(lage: Lage) -> bool:
    return lage.prozess.lower() in CHAT_PROGRAMME or bool(CHAT_TITEL.search(glatt(lage.titel)))


def _nennt_andere(lage: Lage) -> bool:
    """Steht im Titel eines Chats, mit wem er offen ist ("Tom Meier (DM) - Arbeit - Slack")? WhatsApp nennt dort niemanden."""
    return _im_chat(lage) and any(x not in _ALLGEMEIN | KI_SEITEN and not x.isdigit() for x in _worte(lage.titel))


def _vollstaendig(satz: str, verb: int, text: int, wer: bool) -> bool:
    """Beginnt der getippte Text dort, wo seiner beginnt? verb und text: das wievielte Wort. Nach einem Doppelpunkt oder Komma ist alles sein Text ("Schreib: Maximal 100 Euro" ist nicht
    "100 Euro"); ohne Satzzeichen steht zwischen "Schreib" und dem Text nur ein Name, und der ist gross geschrieben."""
    n, grenze, worte = 0, None, []
    for m in re.finditer(r"\w+|[:,](?=\s)", satz):
        if m[0] in ":,":
            if verb < n <= text and (grenze is None or m[0] == ":"):
                grenze = n
        else:
            worte.append(m[0])
            n += 1
    if grenze is not None:
        return all(x.lower() in _BRUECKE for x in worte[grenze:text])
    return wer or all(x.lower() in _BRUECKE or x[0].isupper() and x.lower() not in _FUERWORT for x in worte[verb + 1:text])
