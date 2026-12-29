"""Questions about Morph itself: "Was kannst du alles?", "Wie schalte ich den Videomodus ein?",
"Kannst du auch ohne Taste zuhören?"

Answered without Claude, so at once, also offline and without quota. Every topic is listed here
once; its sentence is in texts.py ("hilfe.<topic>"), and every sentence in «» there is a fixed
command that really works (tests/test_alltag.py checks both). So Morph never says something does not
exist although it has it. Only a whole question is recognised in which there are just question words
besides the topic; everything else goes to Claude as always.
"""

from __future__ import annotations

import re

_MODE = r"(?:\s?(?:modus|mode))"
_WITHOUT_KEY = (
    r"(?:ohne\s+(?:dass\s+ich\s+)?(?:immer\s+)?(?:die\s+|"
    r"eine\s+)?(?:sprech\s?)?(?:taste|knopf)(?:\s+(?:immer\s+)?(?:zu\s+)?(?:halte|"
    r"halten|drücke|drücken|muss))*|without\s+(?:holding\s+|pressing\s+)?(?:the\s+|"
    r"a\s+)?(?:key|button))"
)
# Per topic: (fixed commands it explains; names that only mean Morph; names that can mean another
# program too). The last ones only count if the user addresses Morph ("deine Stimme", "bei dir"):
# "Wie schalte ich das Mikrofon aus?" is a question in a Zoom lecture
TOPICS: dict[str, tuple[tuple[str, ...], str, str]] = {
    "ohr": (
        ("ohr",),
        rf"(?:(?:immer|dauerhaft|dauernd|ständig|permanent|durchgehend|"
        rf"die\s+ganze\s+zeit)\s+(?:zuhören|zuhörst)|zuhören\s+{_WITHOUT_KEY}|"
        rf"{_WITHOUT_KEY}(?:\s+(?:zuhören|zuhörst|hören|sprechen|reden))?|"
        rf"(?:immer\s+)?die\s+(?:sprech\s?)?taste\s+(?:halten|drücken)|dauerzuhören|"
        rf"freihand{_MODE}?|hands\s?free{_MODE}?|always\s+listen(?:ing)?|listen\s+(?:always|"
        rf"all\s+the\s+time|{_WITHOUT_KEY}))",
        "",
    ),
    "persistent": (("persistent",), rf"(?:persist\w*{_MODE}|persistent|dranbleiben)", ""),
    "dauer": (("dauer", "bleib"), r"(?:lange[nrs]?\s+(?:auftrag|aufträge)|long\s+tasks?)", ""),
    "ordner": (
        ("ordner", "unterlagen"),
        rf"(?:ordner{_MODE}|folder\s+mode|(?:mit|aus)\s+(?:meinen\s+)?unterlagen\s+(?:lernen|"
        rf"antworten)|(?:from|with)\s+my\s+documents)",
        "",
    ),
    "ablauf": (
        ("ablauf",),
        r"(?:(?:ablauf|abläufe|workflows?)\s+(?:beibringen|zeigen|lernen)|(?:etwas|"
        r"was)\s+(?:beibringen|vormachen)|teach\s+you\s+(?:something|a\s+workflow)|"
        r"learn\s+workflows?)",
        r"(?:abläufe|ablauf|workflows?)",
    ),
    "gewohnheit": (
        ("gewohnheit",),
        r"(?:dir\s+(?:etwas|was|sachen)\s+(?:für\s+immer\s+)?merken|remember\s+(?:things|"
        r"something))",
        r"(?:gewohnheit(?:en)?|habits?)",
    ),
    "denken": (
        ("denken",),
        r"(?:effort|denkaufwand|denkstufe|denktiefe|thinking\s+effort)",
        r"(?:gründlichkeit|thinking)",
    ),
    "modell": (
        ("modell", "vergleich"),
        r"(?:(?:anderes|dein)\s+modell(?:\s+nehmen)?|(?:another|your)\s+model)",
        r"(?:modelle?|models?)",
    ),
    "weg": (
        ("weg",),
        r"(?:(?:aufs|vom|über\s+das|mein)\s+(?:abo|abonnement)|my\s+subscription)",
        r"(?:abo|api|lokale\s+modell|subscription|local\s+model)",
    ),
    "konto": (
        ("konto",),
        r"(?:zweitkonto)",
        r"(?:(?:anderes?|zweites?|private?s?|second|other)\s+(?:konto|account)|konto|account)",
    ),
    "schnell": (("schnell",), rf"(?:schnell{_MODE}|schneller?n?\s+modus|fast\s+mode)", ""),
    "videomodus": (("videomodus",), rf"(?:(?:video|recording){_MODE})", ""),
    "stoppuhr": (("stoppuhr",), r"(?:stop{1,2}\s?uhr)", r"(?:stop\s?watch)"),
    "sprache": (
        ("sprache",),
        r"(?:(?:auf\s+)?(?:englisch|deutsch)\s+(?:sprechen|reden|antworten)|speak\s+(?:english|"
        r"german))",
        r"(?:sprache|language|englisch|deutsch|english|german)",
    ),
    "arbeitsschirm": (
        ("arbeitsschirm",),
        r"(?:auf\s+(?:dem|einem|meinem)\s+(?:anderen|bestimmten|linken|rechten|oberen|unteren|"
        r"zweiten)\s+(?:bildschirm|monitor)\s+arbeiten|work\s+on\s+(?:the\s+|my\s+)?(?:other|left|"
        r"right|top|bottom|second)\s+(?:screen|monitor))",
        "",
    ),
    "tafel": (("tafel",), "", r"(?:tafel|whiteboard|board)"),
    "aussehen": (
        ("aussehen", "groesse"),
        r"(?:(?:helles?|dunkles?|klassisches?|anderes)\s+(?:aussehen|design)|(?:light|dark|"
        r"classic)\s+(?:look|theme|design))",
        r"(?:(?:dein\s+)?(?:aussehen|design)|(?:deine\s+)?farben|look|theme)",
    ),
    "raum": (
        ("raum",),
        r"(?:3\s?d(?:[\s-]?(?:modelle?|models?))?|(?:modelle?|models?)\s+in\s+3\s?d|"
        r"räumliche\s+modelle?)",
        "",
    ),
    "kopie": (
        ("kopie",),
        r"(?:(?:zeichnung(?:en)?|tafel|modelle?)\s+(?:kopieren|einfügen|ausschneiden)|(?:copy|"
        r"paste)\s+(?:a\s+|the\s+|your\s+)?(?:drawings?|board|models?))",
        "",
    ),
    "zettel": (("zettel",), r"(?:merkzettel)", r"(?:zettel|notizen|notes?)"),
    "zahlwoerter": (
        ("zahlwoerter",),
        r"(?:zahlwörter(?:\s?sperre)?|payment\s?words?(?:\s+block)?)",
        "",
    ),
    "schlaf": (
        ("schlaf", "weiter"),
        r"(?:nicht\s+mehr\s+zuhören|aufhören\s+zuzuhören|stop\s+listening)",
        "",
    ),
    "mikrofon": (
        ("mikrofon", "schlaf"),
        r"(?:(?:ein\s+|das\s+)?(?:anderes|neues?|anderen?)\s+mikrofon(?:\s+(?:nehmen|benutzen|"
        r"wechseln))?|(?:another|a\s+new|other|the\s+new)\s+microphone)",
        r"(?:mikrofon|microphone|headset)",
    ),
    "stimme": (
        ("stimme", "still", "knapp"),
        r"(?:deine\s+(?:stimme|sprachausgabe)|dich\s+stumm|your\s+voice|mute\s+you)",
        r"(?:stimme|sprachausgabe|voice)",
    ),
    "kosten": (
        ("kosten", "kontingent"),
        r"(?:mein\s+kontingent|my\s+quota)",
        r"(?:kosten|costs?|kontingent|quota)",
    ),
    "speicher": (("speicher",), "", r"(?:arbeitsspeicher|memory)"),
    "stimmen": (
        ("stimme",),
        r"(?:(?:deine\s+)?(?:anderen?|andere[rn]?|verschiedene|bessere)\s+stimmen?|sprechtempo|"
        r"(?:other|another|different|better)\s+voices?|speaking\s+speed)",
        "",
    ),
    "pruefdich": (
        ("pruefdich",),
        r"(?:dich\s+(?:selbst\s+|selber\s+)?(?:prüfen|testen|checken|überprüfen)|(?:check|"
        r"test)\s+yourself|selbst\s?(?:test|check)|self\s?(?:test|check))",
        "",
    ),
    "schwarm": (
        ("schwarm", "schwarm_zu", "schwarm_weg", "schwarm_modell"),
        r"(?:schwarm|swarm)",
        r"(?:helfer|helpers)",
    ),
    "fenster": (
        ("oeffnen", "schliessen", "anordnen", "ordnen"),
        r"(?:(?:die\s+)?fenster\s+(?:anordnen|ordnen)|programme\s+(?:öffnen|"
        r"schliessen)(?:\s+und\s+schliessen)?|arrange\s+windows|"
        r"open\s+(?:and\s+close\s+)?(?:programs|apps))",
        "",
    ),
    "chat": (
        ("chat",),
        r"(?:(?:mit\s+(?:dem|einem|meinem)\s+(?:claude[\s-]*)?chat\s+)verbinden|"
        r"connect\s+to\s+(?:the|a|my)\s+(?:claude\s+)?chat)",
        "",
    ),
    "sofort": (
        ("sofort",),
        r"(?:scrollen|(?:die\s+)?tabs?\s+wechseln|(?:die\s+)?lautstärke(?:\s+(?:ändern|"
        r"einstellen))?|(?:die\s+)?musik\s+(?:pausieren|steuern)|scroll|switch\s+tabs|"
        r"(?:the\s+)?volume)",
        "",
    ),
    "vorlesen": (
        ("vorlesen",),
        r"(?:(?:texte\s+|etwas\s+)vorlesen|read\s+(?:text\s+)?(?:aloud|out\s+loud))",
        "",
    ),
    "wischen": (("wischen",), "", r"(?:zeichnung(?:en)?|kreise?|drawings?)"),
    "beenden": (
        ("beenden", "stopp", "lassen", "eigene"),
        r"(?:dich\s+(?:selbst\s+)?(?:beenden|ausschalten|anhalten|stoppen|neu\s?starten|aus|ab)|"
        r"(?:quit|stop)\s+you)",
        "",
    ),
    "karte": ((), "", r"(?:karten?|entw(?:u|ü)rfe?|freigabe|drafts?)"),
    "taste": ((), r"(?:sprechtaste|push\s+to\s+talk(?:\s+key)?)", ""),
}
# these commands explain themselves: nobody asks about them
WITHOUT_TOPIC = frozenset(
    {
        "frei",
        "leer",
        "mehrere",
        "hilfe",
        "stand",
        "warum",
        "langsam",
        "version",
        "dank",
        "dran",
        "zeigdich",
        "grund",
        "hier",
        "abseits",
    }
)
# what Morph can do right away if the user says "ja" with the key: (turn on, turn off)
OFFERED_COMMANDS = {
    "ohr": ("Hör immer zu", "Nur noch auf das Weckwort"),
    "persistent": ("Persistent-Modus an", "Persistent-Modus aus"),
    "videomodus": ("Videomodus an", "Videomodus aus"),
    "stoppuhr": ("Stoppuhr an", "Stoppuhr aus"),
    "schnell": ("Schnellmodus an", "Schnellmodus aus"),
    "stimme": ("Stimme an", "Stimme aus"),
    "schlaf": ("Schlaf", "Schlaf"),
    "pruefdich": ("Prüf dich", "Prüf dich"),
}
TOPICS["name"] = (
    ("name",),
    r"(?:(?:anders|einen\s+anderen\s+namen)\s+(?:nennen|heissen|geben)|umbenennen|(?:duzen|"
    r"siezen)|rename|(?:another|a\s+different)\s+name)",
    r"(?:namen?|weckwort|wake\s?word|names?)",
)
TOPICS["einrichtung"] = (
    ("einrichtung",),
    "",
    r"(?:(?:erst)?einrichtung|einführung|(?:neu\s+)?einrichten|setup|introduction)",
)
OFFERED_COMMANDS["einrichtung"] = ("Richte dich neu ein", "Richte dich neu ein")
TOPICS["karten"] = (
    ("karten",),
    r"(?:(?:nur\s+)?(?:bei\s+)?wichtige[nm]?\s+(?:sachen\s+)?(?:fragen|nachfragen|karten)|"
    r"weniger\s+(?:fragen|nachfragen|karten)|(?:ask|asking)\s+less|fewer\s+cards|less\s+cards)",
    r"(?:karten|cards)",
)
OFFERED_COMMANDS["karten"] = ("Karten nur bei Wichtigem", "Karten immer")
OFFERED_COMMANDS["stimmen"] = ("Lass mich andere Stimmen hören", "Lass mich andere Stimmen hören")

VERSION = re.compile(
    r"^(?:(?:welche|was\s+für\s+eine|which|what)\s+version\s+(?:bist|hast|läuft|nutzt|are|do|"
    r"is)(?:\s+(?:du|gerade|von\s+dir|you|have|running|on|this))*|(?:was|gibt\s+es)(?:\s+(?:ist|"
    r"gibt\s+es|denn|bei\s+dir|etwas|an\s+dir|alles))*\s+(?:neu(?:es)?|"
    r"neuerungen)(?:\s+(?:bei\s+dir|an\s+dir))?|"
    r"was\s+(?:hat\s+sich|wurde)(?:\s+alles)?\s+(?:bei|an)\s+dir(?:\s+alles)?\s+(?:geändert|"
    r"verändert|verbessert)|was\s+(?:hat\s+sich|wurde)(?:\s+alles)?\s+(?:geändert|verändert|"
    r"verbessert)\s+(?:bei|an)\s+dir|what\s?(?:s|\s+is)\s+new(?:\s+(?:with\s+you|"
    r"in\s+this\s+version))?|what\s+(?:has\s+)?changed\s+(?:with|about|in)\s+you|(?:deine|"
    r"your)\s+version)$"
)
_ASKS = re.compile(
    r"^(?:und\s+|aber\s+)?(?:kann|kannst|könntest|wie|wo|wofür|was|gibt|hast|geht|muss|how|where|"
    r"can|could|is|do|does|what)\b"
)
# These words may stand next to the topic; if anything is left over it is a task ("Wie stelle ich im
# Word die Sprache um")
_FILLER = frozenset(
    """
        und aber kann kannst könntest wie wo wofür was gibt hast geht muss man ich du sie es mir
        mich dich dir ihnen auch so etwas eine einen einem ein der die das den dem deine deinen
        deinem ist sind bedeutet heisst macht mache machen tut tue stelle stell stellen schalte
        schalt schalten aktiviere aktivieren deaktiviere deaktivieren benutze nutze verwende
        verwenden nutzen benutzen bekomme kriege an ein aus ab um wieder einschalten ausschalten
        anschalten abschalten anmachen ausmachen umstellen umschalten einstellen verstellen ändern
        ändere wechseln wechsle verschieben verschiebe starten starte beenden beende für zu zum zur
        auf mit bei dafür da eigentlich denn schon nicht mehr einstellung option schalter funktion
        befehl modus damit dass funktioniert genau heissen lege leg weg wegmachen löschen lösche
        sehe zeigen how where can could is are do does what i you there a an the your my to s that
        turn switch on off change set setting option for of use enable disable activate move get
        make work works mean way it that some up and
        """.split()
)
_OFF = re.compile(
    r"\b(?:aus|ab|ausschalten|abschalten|ausmachen|deaktivier\w*|beenden?|off|disable|"
    r"nicht\s+mehr|stumm|mute)\b"
)

EVERYTHING = re.compile(
    r"^(?:hilfe|help|help\s+me\s+out|was\s+(?:kannst|könntest)\s+du(?:\s+(?:alles|so|denn|"
    r"überhaupt|eigentlich|für\s+mich|noch|machen|tun))*|"
    r"(?:welche|was\s+für)\s+(?:befehle|sätze|kommandos|sprachbefehle|funktionen|features|"
    r"einstellungen)\s+(?:gibt\s+es|hast\s+du|kennst\s+du|verstehst\s+du|"
    r"kann\s+ich\s+sagen)(?:\s+(?:alle|alles|denn|so))*|"
    r"zeige?\s+(?:mir\s+)?(?:alle\s+|deine\s+|die\s+)*(?:befehle|sprachbefehle|funktionen|hilfe)|"
    r"was\s+kann\s+ich\s+(?:dir\s+|zu\s+dir\s+|alles\s+|so\s+)*(?:sagen|fragen)|wie\s+(?:benutze|"
    r"bediene|verwende)\s+ich\s+dich|"
    r"what\s+(?:else\s+)?can\s+you\s+do(?:\s+for\s+me)?|what\s+can\s+i\s+(?:say|ask)(?:\s+(?:you|"
    r"to\s+you))?|(?:which|what)\s+(?:commands|features|settings)\s+(?:are\s+there|"
    r"do\s+you\s+(?:have|know|understand))|"
    r"(?:show|list)\s+(?:me\s+)?(?:all\s+|your\s+|the\s+)*commands|how\s+do\s+i\s+use\s+you)$"
)
_ON_OFF = r"(?:\s+(?:noch|gerade|jetzt|eigentlich|schon))*\s+(?:an|aus|eingeschaltet|aktiv|on|off)"
STATUS = re.compile(
    rf"^(?:(?:welches|was\s+für\s+ein)\s+modell\s+(?:nutzt|benutzt|verwendest|nimmst|hast|bist|"
    rf"läuft|ist)(?:\s+(?:du|gerade|an|aktiv|eingestellt|jetzt))*|"
    rf"mit\s+welchem\s+modell\s+(?:denkst|arbeitest|läufst)\s+du(?:\s+gerade)?|"
    rf"(?:was|wie)\s+(?:ist|bist\s+du)(?:\s+(?:gerade|alles|jetzt|bei\s+dir))*\s+eingestellt|"
    rf"hörst\s+du(?:\s+(?:gerade|jetzt|noch))*\s+(?:immer\s+)?zu|bist\s+du(?:\s+gerade)?\s+(?:auf|"
    rf"über|mit)\s+(?:dem\s+|der\s+)?(?:abo|api|lokal|opus|sonnet|haiku)|"
    rf"(?:ist|läuft)\s+(?:der\s+|die\s+)?(?:persist\w*\s?modus|video\s?modus|schnell\s?modus|"
    rf"ordner\s?modus|stop{{1,2}}\s?uhr){_ON_OFF}|"
    rf"(?:which|what)\s+model\s+(?:are\s+you\s+(?:using|on)|do\s+you\s+use|is\s+(?:on|"
    rf"active))(?:\s+(?:right\s+)?now)?|what\s+are\s+your\s+(?:current\s+)?settings|"
    rf"are\s+you\s+(?:always\s+)?listening|are\s+you\s+on\s+(?:the\s+)?(?:subscription|api)|"
    rf"is\s+(?:persist\w*\s+mode|video\s+mode|fast\s+mode|folder\s+mode|"
    rf"the\s+stop\s?watch){_ON_OFF})$"
)
WHY_ASKING = re.compile(
    r"^(?:(?:warum|wieso|weshalb)\s+(?:fragst|musst)\s+du(?:\s+(?:mich|immer|dauernd|ständig|"
    r"jedes(?:\s+mal)?|jedesmal|so\s+oft|schon\s+wieder|wieder|nach|fragen|denn|eigentlich|zuerst|"
    r"noch))*|"
    r"(?:warum|wieso)\s+(?:muss|soll)\s+ich\s+(?:(?:das|es|immer|alles|jedes(?:\s+mal)?|jedesmal|"
    r"dauernd|noch|erst|zuerst)\s+)*(?:bestätigen|abschicken\s+sagen|freigeben|"
    r"die\s+taste\s+(?:halten|drücken))|"
    r"hör\s+auf\s+(?:mich\s+)?(?:(?:immer|dauernd|ständig)\s+)?(?:zu\s+fragen|nachzufragen)|"
    r"frage?\s+(?:mich\s+)?nicht(?:\s+(?:mehr|immer|jedes(?:\s+mal)?|jedesmal|so\s+(?:oft|viel)|"
    r"dauernd|ständig))+(?:\s+nach)?|"
    r"why\s+(?:do\s+you\s+(?:always\s+|keep\s+)?ask(?:ing)?|"
    r"are\s+you\s+(?:always\s+)?asking)(?:\s+(?:me|every\s+time|again|so\s+often))*|(?:stop|"
    r"quit)\s+asking(?:\s+me)?|do(?:n\s?t|\s+not)\s+ask(?:\s+me)?\s+(?:every\s+time|again|"
    r"anymore))$"
)


# "Warum bist du so langsam?": the reason comes from its own measurements (effort.slowest_part).
# "Warum ist Word so langsam?" is a question for Claude
_LATELY = (
    r"(?:\s+(?:heute|gerade|denn|eigentlich|immer|schon|wieder|manchmal|ab\s+und\s+zu|"
    r"plötzlich|auf\s+einmal|bei\s+dir|today|sometimes|again|right\s+now|"
    r"all\s+of\s+a\s+sudden))*"
)
_WHY_ONLY = r"^(?:(?:und|aber|and|but|hey)\s+)?(?:(?:warum|wieso|weshalb|why)\s+"
SLOW = re.compile(
    rf"{_WHY_ONLY}(?:(?:bist|warst|arbeitest|denkst|antwortest)\s+du{_LATELY}\s+(?:so|derart|"
    rf"nur\s+so)?\s*(?:ultra\s+|super\s+|extrem\s+)?(?:langsam|lahm|träge|lange){_LATELY}|"
    rf"(?:dauert|dauerte|braucht|brauchte|geht|ging)\s+(?:das|es|alles|dies){_LATELY}\s+(?:so|"
    rf"derart)\s+(?:ultra\s+|super\s+|extrem\s+)?(?:lange?|ewig|langsam){_LATELY}|(?:brauchst|"
    rf"brauchtest)\s+du{_LATELY}\s+(?:so\s+)?(?:lange?|ewig){_LATELY}|"
    rf"(?:are|were)\s+you{_LATELY}\s+(?:so|this|being\s+so)\s+slow{_LATELY}|(?:is|does|did|"
    rf"was)\s+(?:this|that|it|everything){_LATELY}\s+(?:taking|take)\s+(?:you\s+)?(?:so|"
    rf"this)\s+(?:long|much\s+time){_LATELY}|(?:do|did)\s+you\s+(?:take|"
    rf"need)\s+so\s+long{_LATELY})|"
    r"woran\s+liegt\s+es\s+dass\s+(?:du\s+so\s+langsam\s+bist|(?:das|es)\s+so\s+lange\s+(?:dauert|"
    r"geht)|du\s+so\s+lange\s+brauchst)|was\s+dauert\s+(?:da|denn|hier)?\s*so\s+lange|what\s?(?:s|"
    r"\s+is)\s+taking\s+(?:you\s+)?so\s+long)$"
)


# "Vergleich die Modelle" alone may mean the laptops on the web page: only Morph's own models
COMPARE_MODELS = re.compile(
    r"^(?:(?:vergleiche?|teste?)\s+(?:mal\s+)?(?:alle\s+)?(?:deine|die\s+claude)|(?:miss|"
    r"messe)\s+(?:mal\s+)?(?:alle\s+)?(?:deine|die(?:\s+claude)?))\s?modelle(?:\s+(?:miteinander|"
    r"durch))?$|"
    r"^welches\s+(?:deiner|von\s+deinen)\s+modellen?\s+ist\s+(?:am\s+schnellsten|das\s+schnellste|"
    r"schneller)$|"
    r"^(?:(?:compare|test|measure|benchmark)\s+(?:all\s+)?(?:of\s+)?your\s+models|"
    r"which\s+of\s+your\s+models\s+is\s+(?:the\s+)?(?:fastest|faster))$"
)


_TO_MORPH = re.compile(r"\b(?:dich|dir|dein\w*|your|yourself|morph|dirigent)\b")


# "Erklär mir den Persistent-Modus", "Persistent mode, what's that?": the same as "Was ist der
# Persistent-Modus?", and only for its modes, whose names mean nothing else
_EXPLAIN = re.compile(
    r"^(?:erkläre?|explain|tell\s+me\s+about|describe)\s+(?:(?:mir|me|to\s+me)\s+)?"
)
_NAME_FIRST = re.compile(
    r"^(?P<name>(?!was\b|what\b|wie\b|how\b).+?)\s+(?P<question>(?:was|what|wofür|how)\b.*)$"
)
_WHAT_IS = re.compile(
    r"^(?:und\s+|aber\s+|and\s+)?(?:was\s+(?:macht|ist|tut|bringt|heisst|bedeutet|kann)|"
    r"what(?:\s+s|\s+is|\s+does|\s+do)?|wofür)\b"
)


def only_wants_to_know(normalized: str) -> bool:
    """Does the user only ask what it is ("Was macht der Persistent-Modus?") and not how to turn it
    on? Then the answer is enough, without "Soll ich das gleich tun?".
    """
    return bool(_WHAT_IS.match(_as_question(normalized)))


def _as_question(normalized: str) -> str:
    if not re.search(r"modus|modi\b|mode\b", normalized):
        return normalized
    normalized = _EXPLAIN.sub("was ist ", normalized)
    return (
        f"{match['question']} {match['name']}"
        if (match := _NAME_FIRST.match(normalized))
        else normalized
    )


def topic_of(normalized: str) -> tuple[str, str] | None:
    """(topic, "an" or "aus") for a question about Morph itself, None if it is none.

    normalized: norm(text) without filler words.
    """
    normalized = _as_question(normalized)
    if (
        not _ASKS.match(normalized)
        or len(normalized.split()) > 14
        or (
            re.search(r"\b(?:heisst|bedeutet|mean)\b", normalized)
            and not re.search(r"modus|mode", normalized)
        )
    ):
        return None  # "Was heisst persistent?" asks about the word
    for name, (_, own_names, shared_names) in TOPICS.items():
        for pattern in (own_names, shared_names if _TO_MORPH.search(normalized) else ""):
            match = re.search(rf"\b{pattern}\b", normalized) if pattern else None
            if match and all(
                word in _FILLER
                for word in (normalized[: match.start()] + " " + normalized[match.end() :]).split()
            ):
                return name, "aus" if _OFF.search(normalized) else "an"
    return None


def question_about_morph(normalized: str) -> tuple[str, tuple[str, ...]] | None:
    """("hilfe", (topic, an/aus)), ("stand", ()), ("warum", ()), ("langsam", ()), ("version", ()) or
    None.
    """
    if EVERYTHING.match(normalized):
        return "hilfe", ("", "an")
    if WHY_ASKING.match(normalized):
        return "warum", ()
    if SLOW.match(normalized):
        return "langsam", ()
    if COMPARE_MODELS.match(normalized):
        return "vergleich", ()
    if STATUS.match(normalized):
        return "stand", ()
    if VERSION.match(normalized):
        return "version", ()
    return ("hilfe", topic) if (topic := topic_of(normalized)) else None
