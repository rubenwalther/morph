"""Fragen des Nutzers nach Morph selbst: "Was kannst du alles?", "Wie schalte ich den Videomodus ein?", "Kannst du auch ohne Taste zuhören?"

Ohne Claude, also sofort, auch ohne Netz und ohne Kontingent. Ein Thema steht hier einmal; der Satz dazu liegt in texte.py ("hilfe.<Thema>"),
und jeder Satz in «» darin ist ein fester Befehl, der wirklich geht (tests/test_alltag.py prüft beides). So sagt er nie, es gebe etwas nicht,
das er hat. Erkannt wird nur eine ganze Frage, in der ausser dem Thema bloss Fragewörter stehen; alles andere geht wie immer an Claude.
"""
from __future__ import annotations

import re

_MODUS = r"(?:\s?(?:modus|mode))"
_OHNE_TASTE = r"(?:ohne\s+(?:dass\s+ich\s+)?(?:immer\s+)?(?:die\s+|eine\s+)?(?:sprech\s?)?(?:taste|knopf)(?:\s+(?:immer\s+)?(?:zu\s+)?(?:halte|halten|drücke|drücken|muss))*|without\s+(?:holding\s+|pressing\s+)?(?:the\s+|a\s+)?(?:key|button))"
# Je Thema: (feste Befehle, die es erklärt; Namen, die nur Morph meinen; Namen, die auch ein anderes Programm meinen können). Die letzten gelten nur,
# wenn der Nutzer Morph anspricht ("deine Stimme", "bei dir"): "Wie schalte ich das Mikrofon aus?" fragt er in einer Zoom-Vorlesung
THEMEN: dict[str, tuple[tuple[str, ...], str, str]] = {
    "ohr": (("ohr",), rf"(?:(?:immer|dauerhaft|dauernd|ständig|permanent|durchgehend|die\s+ganze\s+zeit)\s+(?:zuhören|zuhörst)|zuhören\s+{_OHNE_TASTE}|{_OHNE_TASTE}(?:\s+(?:zuhören|zuhörst|hören|sprechen|reden))?|(?:immer\s+)?die\s+(?:sprech\s?)?taste\s+(?:halten|drücken)|dauerzuhören|freihand{_MODUS}?|hands\s?free{_MODUS}?|always\s+listen(?:ing)?|listen\s+(?:always|all\s+the\s+time|{_OHNE_TASTE}))", ""),
    "persistent": (("persistent",), rf"(?:persist\w*{_MODUS}|persistent|dranbleiben)", ""),
    "dauer": (("dauer",), r"(?:lange[nrs]?\s+(?:auftrag|aufträge)|long\s+tasks?)", ""),
    "ordner": (("ordner",), rf"(?:ordner{_MODUS}|folder\s+mode)", ""),
    "ablauf": (("ablauf",), r"(?:(?:ablauf|abläufe|workflows?)\s+(?:beibringen|zeigen|lernen)|(?:etwas|was)\s+(?:beibringen|vormachen)|teach\s+you\s+(?:something|a\s+workflow)|learn\s+workflows?)", r"(?:abläufe|ablauf|workflows?)"),
    "gewohnheit": (("gewohnheit",), r"(?:dir\s+(?:etwas|was|sachen)\s+(?:für\s+immer\s+)?merken|remember\s+(?:things|something))", r"(?:gewohnheit(?:en)?|habits?)"),
    "denken": (("denken",), r"(?:effort|denkaufwand|denkstufe|denktiefe|thinking\s+effort)", r"(?:gründlichkeit|thinking)"),
    "modell": (("modell",), r"(?:(?:anderes|dein)\s+modell(?:\s+nehmen)?|(?:another|your)\s+model)", r"(?:modelle?|models?)"),
    "weg": (("weg",), r"(?:(?:aufs|vom|über\s+das|mein)\s+(?:abo|abonnement)|my\s+subscription)", r"(?:abo|api|lokale\s+modell|subscription|local\s+model)"),
    "konto": (("konto",), r"(?:zweitkonto)", r"(?:(?:anderes?|zweites?|private?s?|second|other)\s+(?:konto|account)|konto|account)"),
    "schnell": (("schnell",), rf"(?:schnell{_MODUS}|schneller?n?\s+modus|fast\s+mode)", ""),
    "videomodus": (("videomodus",), rf"(?:(?:video|recording){_MODUS})", ""),
    "stoppuhr": (("stoppuhr",), r"(?:stop{1,2}\s?uhr)", r"(?:stop\s?watch)"),
    "sprache": (("sprache",), r"(?:(?:auf\s+)?(?:englisch|deutsch)\s+(?:sprechen|reden|antworten)|speak\s+(?:english|german))", r"(?:sprache|language|englisch|deutsch|english|german)"),
    "arbeitsschirm": (("arbeitsschirm",), r"(?:auf\s+(?:dem|einem|meinem)\s+(?:anderen|bestimmten|linken|rechten|zweiten)\s+(?:bildschirm|monitor)\s+arbeiten|work\s+on\s+(?:the\s+|my\s+)?(?:other|left|right|second)\s+(?:screen|monitor))", ""),
    "tafel": (("tafel",), "", r"(?:tafel|whiteboard|board)"),
    "raum": (("raum",), r"(?:3\s?d(?:[\s-]?(?:modelle?|models?))?|(?:modelle?|models?)\s+in\s+3\s?d|räumliche\s+modelle?)", ""),
    "zettel": (("zettel",), r"(?:merkzettel)", r"(?:zettel|notizen|notes?)"),
    "zahlwoerter": (("zahlwoerter",), r"(?:zahlwörter(?:\s?sperre)?|payment\s?words?(?:\s+block)?)", ""),
    "schlaf": (("schlaf", "weiter"), r"(?:nicht\s+mehr\s+zuhören|aufhören\s+zuzuhören|stop\s+listening)", ""),
    "mikrofon": (("mikrofon", "schlaf"), r"(?:(?:ein\s+|das\s+)?(?:anderes|neues?|anderen?)\s+mikrofon(?:\s+(?:nehmen|benutzen|wechseln))?|(?:another|a\s+new|other|the\s+new)\s+microphone)", r"(?:mikrofon|microphone|headset)"),
    "stimme": (("stimme", "still"), r"(?:deine\s+(?:stimme|sprachausgabe)|dich\s+stumm|your\s+voice|mute\s+you)", r"(?:stimme|sprachausgabe|voice)"),
    "kosten": (("kosten", "kontingent"), r"(?:mein\s+kontingent|my\s+quota)", r"(?:kosten|costs?|kontingent|quota)"),
    "speicher": (("speicher",), "", r"(?:arbeitsspeicher|memory)"),
    "schwarm": (("schwarm", "schwarm_zu", "schwarm_weg", "schwarm_modell"), r"(?:schwarm|swarm)", r"(?:helfer|helpers)"),
    "fenster": (("oeffnen", "schliessen", "anordnen", "ordnen"), r"(?:(?:die\s+)?fenster\s+(?:anordnen|ordnen)|programme\s+(?:öffnen|schliessen)(?:\s+und\s+schliessen)?|arrange\s+windows|open\s+(?:and\s+close\s+)?(?:programs|apps))", ""),
    "chat": (("chat",), r"(?:(?:mit\s+(?:dem|einem|meinem)\s+(?:claude[\s-]*)?chat\s+)verbinden|connect\s+to\s+(?:the|a|my)\s+(?:claude\s+)?chat)", ""),
    "vorlesen": (("vorlesen",), r"(?:(?:texte\s+|etwas\s+)vorlesen|read\s+(?:text\s+)?(?:aloud|out\s+loud))", ""),
    "wischen": (("wischen",), "", r"(?:zeichnung(?:en)?|kreise?|drawings?)"),
    "beenden": (("beenden", "stopp", "lassen"), r"(?:dich\s+(?:selbst\s+)?(?:beenden|ausschalten|anhalten|stoppen|aus|ab)|(?:quit|stop)\s+you)", ""),
    "karte": ((), "", r"(?:karten?|entw(?:u|ü)rfe?|freigabe|drafts?)"),
    "taste": ((), r"(?:sprechtaste|push\s+to\s+talk(?:\s+key)?)", ""),
}
# Diese Befehle erklären sich selbst: nach ihnen fragt niemand
OHNE_THEMA = frozenset({"frei", "leer", "mehrere", "hilfe", "stand", "warum", "version", "dank", "dran"})
# Was er gleich selbst tun kann, wenn der Nutzer mit der Sprechtaste "ja" sagt: (einschalten, ausschalten)
ANGEBOTE = {"ohr": ("Hör immer zu", "Nur noch auf das Weckwort"), "persistent": ("Persistent-Modus an", "Persistent-Modus aus"),
            "videomodus": ("Videomodus an", "Videomodus aus"), "stoppuhr": ("Stoppuhr an", "Stoppuhr aus"), "schnell": ("Schnellmodus an", "Schnellmodus aus"),
            "stimme": ("Stimme an", "Stimme aus"), "schlaf": ("Schlaf", "Schlaf")}

VERSION = re.compile(r"^(?:(?:welche|was\s+für\s+eine|which|what)\s+version\s+(?:bist|hast|läuft|nutzt|are|do|is)(?:\s+(?:du|gerade|von\s+dir|you|have|running|on|this))*|(?:was|gibt\s+es)(?:\s+(?:ist|gibt\s+es|denn|bei\s+dir|etwas|an\s+dir|alles))*\s+(?:neu(?:es)?|neuerungen)(?:\s+(?:bei\s+dir|an\s+dir))?|"
                     r"was\s+(?:hat\s+sich|wurde)(?:\s+alles)?\s+(?:bei|an)\s+dir(?:\s+alles)?\s+(?:geändert|verändert|verbessert)|was\s+(?:hat\s+sich|wurde)(?:\s+alles)?\s+(?:geändert|verändert|verbessert)\s+(?:bei|an)\s+dir|what\s?(?:s|\s+is)\s+new(?:\s+(?:with\s+you|in\s+this\s+version))?|what\s+(?:has\s+)?changed\s+(?:with|about|in)\s+you|(?:deine|your)\s+version)$")
_FRAGT = re.compile(r"^(?:und\s+|aber\s+)?(?:kann|kannst|könntest|wie|wo|wofür|was|gibt|hast|geht|muss|how|where|can|could|is|do|does|what)\b")
# Diese Wörter dürfen neben dem Thema stehen; bleibt etwas übrig, ist es ein Auftrag ("Wie stelle ich im Word die Sprache um")
_DRUMHERUM = frozenset("""und aber kann kannst könntest wie wo wofür was gibt hast geht muss man ich du sie es mir mich dich dir ihnen auch so etwas eine einen einem ein der die das den dem deine deinen
deinem ist sind bedeutet heisst macht mache machen tut tue stelle stell stellen schalte schalt schalten aktiviere aktivieren deaktiviere deaktivieren benutze nutze verwende verwenden nutzen benutzen bekomme
kriege an ein aus ab um wieder einschalten ausschalten anschalten abschalten anmachen ausmachen umstellen umschalten einstellen verstellen ändern ändere wechseln wechsle verschieben verschiebe starten starte beenden beende
für zu zum zur auf mit bei dafür da eigentlich denn schon nicht mehr einstellung option schalter funktion befehl modus damit dass funktioniert genau heissen lege leg weg wegmachen löschen lösche sehe zeigen
how where can could is are do does what i you there a an the your my to turn switch on off change set setting option for of use enable disable activate move get make work works mean way it that some up and""".split())
_AUS = re.compile(r"\b(?:aus|ab|ausschalten|abschalten|ausmachen|deaktivier\w*|beenden?|off|disable|nicht\s+mehr|stumm|mute)\b")

ALLES = re.compile(r"^(?:hilfe|help|help\s+me\s+out|was\s+(?:kannst|könntest)\s+du(?:\s+(?:alles|so|denn|überhaupt|eigentlich|für\s+mich|noch|machen|tun))*|"
                   r"(?:welche|was\s+für)\s+(?:befehle|sätze|kommandos|sprachbefehle|funktionen|features|einstellungen)\s+(?:gibt\s+es|hast\s+du|kennst\s+du|verstehst\s+du|kann\s+ich\s+sagen)(?:\s+(?:alle|alles|denn|so))*|"
                   r"zeige?\s+(?:mir\s+)?(?:alle\s+|deine\s+|die\s+)*(?:befehle|sprachbefehle|funktionen|hilfe)|was\s+kann\s+ich\s+(?:dir\s+|zu\s+dir\s+|alles\s+|so\s+)*(?:sagen|fragen)|wie\s+(?:benutze|bediene|verwende)\s+ich\s+dich|"
                   r"what\s+(?:else\s+)?can\s+you\s+do(?:\s+for\s+me)?|what\s+can\s+i\s+(?:say|ask)(?:\s+(?:you|to\s+you))?|(?:which|what)\s+(?:commands|features|settings)\s+(?:are\s+there|do\s+you\s+(?:have|know|understand))|"
                   r"(?:show|list)\s+(?:me\s+)?(?:all\s+|your\s+|the\s+)*commands|how\s+do\s+i\s+use\s+you)$")
_AN_AUS = r"(?:\s+(?:noch|gerade|jetzt|eigentlich|schon))*\s+(?:an|aus|eingeschaltet|aktiv|on|off)"
STAND = re.compile(rf"^(?:(?:welches|was\s+für\s+ein)\s+modell\s+(?:nutzt|benutzt|verwendest|nimmst|hast|bist|läuft|ist)(?:\s+(?:du|gerade|an|aktiv|eingestellt|jetzt))*|mit\s+welchem\s+modell\s+(?:denkst|arbeitest|läufst)\s+du(?:\s+gerade)?|"
                   rf"(?:was|wie)\s+(?:ist|bist\s+du)(?:\s+(?:gerade|alles|jetzt|bei\s+dir))*\s+eingestellt|hörst\s+du(?:\s+(?:gerade|jetzt|noch))*\s+(?:immer\s+)?zu|bist\s+du(?:\s+gerade)?\s+(?:auf|über|mit)\s+(?:dem\s+|der\s+)?(?:abo|api|lokal|opus|sonnet|haiku)|"
                   rf"(?:ist|läuft)\s+(?:der\s+|die\s+)?(?:persist\w*\s?modus|video\s?modus|schnell\s?modus|ordner\s?modus|stop{{1,2}}\s?uhr){_AN_AUS}|"
                   rf"(?:which|what)\s+model\s+(?:are\s+you\s+(?:using|on)|do\s+you\s+use|is\s+(?:on|active))(?:\s+(?:right\s+)?now)?|what\s+are\s+your\s+(?:current\s+)?settings|are\s+you\s+(?:always\s+)?listening|are\s+you\s+on\s+(?:the\s+)?(?:subscription|api)|"
                   rf"is\s+(?:persist\w*\s+mode|video\s+mode|fast\s+mode|folder\s+mode|the\s+stop\s?watch){_AN_AUS})$")
WARUM = re.compile(r"^(?:(?:warum|wieso|weshalb)\s+(?:fragst|musst)\s+du(?:\s+(?:mich|immer|dauernd|ständig|jedes(?:\s+mal)?|jedesmal|so\s+oft|schon\s+wieder|wieder|nach|fragen|denn|eigentlich|zuerst|noch))*|"
                   r"(?:warum|wieso)\s+(?:muss|soll)\s+ich\s+(?:(?:das|es|immer|alles|jedes(?:\s+mal)?|jedesmal|dauernd|noch|erst|zuerst)\s+)*(?:bestätigen|abschicken\s+sagen|freigeben|die\s+taste\s+(?:halten|drücken))|"
                   r"hör\s+auf\s+(?:mich\s+)?(?:(?:immer|dauernd|ständig)\s+)?(?:zu\s+fragen|nachzufragen)|frage?\s+(?:mich\s+)?nicht\s+(?:mehr|immer|jedes(?:\s+mal)?|jedesmal|so\s+oft|dauernd)(?:\s+nach)?|"
                   r"why\s+(?:do\s+you\s+(?:always\s+|keep\s+)?ask(?:ing)?|are\s+you\s+(?:always\s+)?asking)(?:\s+(?:me|every\s+time|again|so\s+often))*|(?:stop|quit)\s+asking(?:\s+me)?|do(?:n\s?t|\s+not)\s+ask(?:\s+me)?\s+(?:every\s+time|again|anymore))$")


_AN_IHN = re.compile(r"\b(?:dich|dir|dein\w*|your|yourself|morph|dirigent)\b")


def thema(t: str) -> tuple[str, str] | None:
    """(Thema, "an" oder "aus") zu einer Frage nach Morph selbst, None, wenn es keine ist. t: norm(text) ohne Füllwörter."""
    if not _FRAGT.match(t) or len(t.split()) > 14 or (re.search(r"\b(?:heisst|bedeutet|mean)\b", t) and not re.search(r"modus|mode", t)):
        return None  # "Was heisst persistent?" fragt nach dem Wort
    for name, (_, eigen, sonst) in THEMEN.items():
        for woran in (eigen, sonst if _AN_IHN.search(t) else ""):
            m = re.search(rf"\b{woran}\b", t) if woran else None
            if m and all(w in _DRUMHERUM for w in (t[:m.start()] + " " + t[m.end():]).split()):
                return name, "aus" if _AUS.search(t) else "an"
    return None


def frage(t: str) -> tuple[str, tuple[str, ...]] | None:
    """("hilfe", (Thema, an/aus)), ("stand", ()), ("warum", ()), ("version", ()) oder None."""
    if ALLES.match(t):
        return "hilfe", ("", "an")
    if WARUM.match(t):
        return "warum", ()
    if STAND.match(t):
        return "stand", ()
    if VERSION.match(t):
        return "version", ()
    return ("hilfe", treffer) if (treffer := thema(t)) else None
