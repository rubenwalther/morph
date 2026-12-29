"""What the user means without having to know what it is called: only language, no window, no file,
no Claude.

"Was steht in meinen Unterlagen zu ...", "Warum hast du das gemacht?", "Was kannst du hier?", "Ich
nehme jetzt auf", "Nein, mach du das". Every function takes a sentence and says whether it is surely
meant like that. What only sounds similar ("Schick Tim meine Unterlagen", "Ich nehme das Paket auf",
"Wo ändere ich mein Leben") is an ordinary task: in doubt the sentence goes to Claude, because a
wrong hit costs the user their task, a missed one only two seconds. Checked against tests/saetze.tsv
and tests/test_ohnemodi.py. What becomes of it, no_modes.py decides.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from ..overlay.guide import should_do_it
from .understanding import Command, norm


def _whole(*patterns: str) -> re.Pattern:
    """Only the whole sentence."""
    return re.compile("|".join(rf"^(?:{pattern})$" for pattern in patterns))


# -- "Warum hast du das gemacht?", "Was hast du eben gemacht?" ------------------------------------
_DONE = (
    r"(?:\s+(?:denn|eigentlich|gerade|vorhin|da|hier|so|genau|nun|schon|wieder|überhaupt|"
    r"just|"
    r"now|right|there|here|actually))*"
)
DEED = {
    "gemacht": "",
    "getan": "",
    "geöffnet": "oeffnen",
    "aufgemacht": "oeffnen",
    "gestartet": "oeffnen",
    "geschlossen": "schliessen",
    "zugemacht": "schliessen",
    "beendet": "schliessen",
    "geklickt": "klicken",
    "draufgeklickt": "klicken",
    "angeklickt": "klicken",
    "gedrückt": "klicken",
    "getippt": "tippen",
    "eingetippt": "tippen",
    "eingegeben": "tippen",
    "verschoben": "legen",
    "gelegt": "legen",
    "hingelegt": "legen",
    "gestellt": "legen",
    "hingestellt": "legen",
    "angeordnet": "legen",
    "gescrollt": "rollen",
    "eingefügt": "einfuegen",
    "kopiert": "einfuegen",
    "do": "",
    "open": "oeffnen",
    "start": "oeffnen",
    "close": "schliessen",
    "quit": "schliessen",
    "click": "klicken",
    "press": "klicken",
    "type": "tippen",
    "enter": "tippen",
    "move": "legen",
    "arrange": "legen",
    "put": "legen",
    "scroll": "rollen",
    "paste": "einfuegen",
    "copy": "einfuegen",
}
_DEED_DE = "|".join(
    word
    for word in DEED
    if word.startswith("ge") or re.match(r"(?:auf|zu|be|an|ein|ver|hin|kop|drauf)", word)
)
_DEED_EN = "do|open|start|close|quit|click|press|type|enter|move|arrange|put|scroll|paste|copy"
_LEAD_IN = r"(?:(?:und|aber|hey|and|but|ok|okay)\s+)?"
WHY_DONE = _whole(
    rf"{_LEAD_IN}(?:warum|wieso|weshalb|wozu)\s+hast\s+du{_DONE}(?:\s+(?P<was>.{{1,60}}?))"
    rf"?{_DONE}\s+(?P<tat>{_DEED_DE})",
    rf"{_LEAD_IN}why\s+(?:did|have)\s+you{_DONE}\s+(?P<tat_en>{_DEED_EN})"
    rf"(?:\s+(?P<was_en>.{{1,60}}?))?",
    rf"{_LEAD_IN}(?:warum|wieso|weshalb|wozu)\s+(?:machst|tust)\s+du{_DONE}\s+(?:das|es|"
    rf"dies){_DONE}",
    rf"{_LEAD_IN}why\s+are\s+you{_DONE}\s+doing\s+(?:that|this|it){_DONE}",
)
WHAT_DONE = _whole(
    rf"{_LEAD_IN}was\s+hast\s+du{_DONE}(?:\s+alles)?{_DONE}\s+(?:gemacht|getan)",
    rf"{_LEAD_IN}what\s+(?:did\s+you{_DONE}\s+do|have\s+you{_DONE}\s+done){_DONE}",
)
WHY_STOPPED = _whole(
    rf"{_LEAD_IN}(?:warum|wieso|weshalb)\s+(?:hast\s+du{_DONE}\s+(?:aufgehört|angehalten|gestoppt|"
    rf"abgebrochen)|bist\s+du{_DONE}\s+stehen\s?geblieben)",
    rf"{_LEAD_IN}why\s+did\s+you{_DONE}\s+(?:stop|quit|give\s+up)",
)
_DENIED = re.compile(r"\b(?:nicht|nichts|kein\w*|nie|niemals|not|no|nothing|never)\b")
_IT = frozenset(
    """
        das es dies dieses diese den die der dem ein eine einen darauf drauf dort da hier fenster
        seite knopf programm feld text sowas etwas so was auf in ins im an that this it the a there
        here on window page button program app field to into gerade eben denn eigentlich
        """.split()
)


def why(said: str) -> tuple[str, str] | None:
    """(what kind of action, which thing): "Warum hast du Word zugemacht?" is ("schliessen",
    "word"), "Warum hast du das gemacht?" ("", ""), "Was hast du gemacht?" ("was", ""), "Warum
    hast du aufgehört?" ("ende", ""). said: norm(text).
    """
    if WHAT_DONE.match(said):
        return "was", ""
    if WHY_STOPPED.match(said):
        return "ende", ""
    match = WHY_DONE.match(said)
    if match is None or _DENIED.search(said):
        return None
    thing = match["was"] or match["was_en"] or ""
    return DEED.get(match["tat"] or match["tat_en"] or "", ""), " ".join(
        word for word in thing.split() if word not in _IT
    )


# -- "Was kannst du hier?" ------------------------------------------------------------------------
_HERE = (
    r"(?:hier(?:\s?(?:bei|mit|drin|in))?|in\s+diesem\s+(?:fenster|programm)|"
    r"mit\s+diesem\s+(?:fenster|programm)|damit)"
)
_DO = r"(?:\s+(?:alles|so|für\s+mich|machen|tun|helfen|anstellen|denn))*"
WHAT_HERE = _whole(
    rf"{_LEAD_IN}was\s+(?:kannst|könntest)\s+du(?:\s+(?:mir|alles|so|denn|"
    rf"für\s+mich))*\s+{_HERE}{_DO}",
    rf"{_LEAD_IN}(?:wobei|womit|wie)\s+(?:kannst|könntest)\s+du\s+mir\s+{_HERE}\s+helfen",
    rf"was\s+geht\s+hier{_DO}",
    rf"{_LEAD_IN}was\s+kann\s+ich\s+(?:dir\s+)?hier(?:\s+(?:alles|so))*\s+sagen",
    r"what\s+(?:else\s+)?can\s+you\s+do\s+(?:here|with\s+this|in\s+(?:here|this\s+(?:window|app|"
    r"program)))(?:\s+for\s+me)?",
    r"(?:what|how)\s+can\s+you\s+help\s+(?:me\s+)?(?:with\s+)?here",
    r"what\s+can\s+i\s+say\s+here",
)


# -- "Ich nehme jetzt auf", "Aufnahme fertig": video mode -----------------------------------------
_FILMING = (
    r"(?:\s+(?:das|es|dich|alles|gleich|nun|hier|dabei|den\s+bildschirm|"
    r"meinen\s+bildschirm|ein\s+video))*"
)
RECORDING_ON = _whole(
    rf"(?:(?:so|ok|okay|achtung)\s+)?(?:ich\s+nehme?|wir\s+nehmen){_FILMING}\s+auf",
    rf"(?:(?:so|ok|okay|achtung)\s+)?(?:ich\s+filme?|wir\s+filmen){_FILMING}",
    r"(?:die\s+)?aufnahme\s+(?:läuft|beginnt|startet)",
    r"ich\s+(?:mache?|starte)\s+(?:gleich\s+|nun\s+)?eine?\s+(?:video|bildschirm\s?video|"
    r"(?:bildschirm)?aufnahme)(?:\s+(?:davon|von\s+dir|vom\s+bildschirm))?",
    r"(?:ok\s+|okay\s+)?(?:i\s?m|i\s+am|we\s?re|we\s+are)\s+(?:now\s+)?(?:recording|"
    r"filming)(?:\s+(?:this|now|it|you|my\s+screen|the\s+screen))*",
    r"(?:the\s+)?recording\s+(?:has\s+|is\s+)?(?:started|running|on)",
)
RECORDING_OFF = _whole(
    r"(?:die\s+)?(?:aufnahme|bildschirmaufnahme|aufzeichnung)\s+(?:ist\s+)?(?:fertig|beendet|"
    r"vorbei|zu\s+ende|im\s+kasten|gestoppt|aus)",
    r"(?:ich\s+)?(?:bin\s+)?fertig\s+(?:mit\s+(?:der\s+aufnahme|(?:dem\s+)?(?:aufnehmen|filmen))|"
    r"gefilmt|aufgenommen)",
    r"ich\s+bin\s+mit\s+(?:der\s+aufnahme|dem\s+(?:filmen|aufnehmen))\s+fertig",
    r"ich\s+(?:nehme\s+(?:nun\s+)?nicht\s+mehr\s+auf|filme\s+(?:nun\s+)?nicht\s+mehr)",
    r"(?:the\s+)?recording\s+(?:is\s+)?(?:done|finished|over|stopped)",
    r"(?:i\s?m\s+|i\s+am\s+|we\s?re\s+)?(?:done|finished)\s+(?:recording|filming)",
    r"(?:i|we)\s+(?:stopped|finished)\s+(?:recording|filming)",
)


# -- "Red nicht so viel" --------------------------------------------------------------------------
BRIEF_ON = _whole(
    r"(?:red|rede|sprich|quatsch|quatsche|laber|labere|erzähl|"
    r"erzähle)\s+nicht\s+(?:immer\s+)?so\s+viel",
    r"(?:red|rede|sprich|quatsch|laber)\s+weniger",
    r"nicht\s+so\s+viel\s+(?:reden|quatschen|labern)",
    r"weniger\s+(?:reden|quatschen|labern)",
    r"(?:fass|fasse|halt|halte)\s+dich\s+(?:kürzer|(?:ab\s+)?immer\s+kurz)",
    r"(?:antworte|antwort)\s+(?:ab\s+)?(?:kürzer|knapper)",
    r"(?:du\s+(?:redest|laberst|quatschst|erzählst))\s+(?:mir\s+)?(?:zu|so)\s+viel",
    r"(?:talk|speak|say)\s+less",
    r"do\s?n\s?t\s+talk\s+so\s+much",
    r"you\s+talk\s+too\s+much",
    r"(?:give\s+me\s+)?shorter\s+answers",
    r"keep\s+(?:it|your\s+answers)\s+shorter",
)
BRIEF_OFF = _whole(
    r"(?:red|rede|sprich)\s+wieder\s+(?:mehr|normal|so\s+viel\s+wie\s+(?:vorher|sonst))",
    r"du\s+(?:darfst|kannst)\s+(?:ruhig\s+)?wieder\s+(?:mehr|normal)\s+(?:reden|sprechen|erzählen)",
    r"(?:antworte|erklär|erkläre)\s+wieder\s+(?:ausführlicher|normal|länger)",
    r"(?:talk|speak)\s+(?:normally|more)\s+again",
    r"you\s+can\s+talk\s+more(?:\s+again)?",
    r"(?:give\s+me\s+)?longer\s+answers\s+again",
)

# "Red nicht rein, wenn ein Video läuft", "Du kannst ruhig wieder in Videos hineinreden" (voice.py).
# Only a shortcut: said differently, Claude changes it (tool_list.FIXED_SETTINGS)
_CHATTERS = r"(?:red|rede|sprich|quatsch|quatsche|laber|labere|plapper|plappere|talk|speak)"
_VIDEO = (
    r"(?:(?:ein|einem|einen|das|dem|den|meine?n?|unsere?n?|a|the|my|"
    r"laufende[ns]?)\s+)?(?:videos?|filme?n?|musik|youtube|anrufe?n?|gespräche?n?|serien?|"
    r"spiele?n?|movies?|music|calls?|games?)"
)
_INTO = r"(?:rein|hinein|dazwischen|drüber)"
_IF = (
    rf"(?:(?:wenn|während|solange|when|while)\s+(?:(?:ich|i)\s+)?(?:(?:gerade|"
    rf"grad)\s+)?{_VIDEO}\s+(?:läuft|laufen|schaue?|höre?|an\s+ist|is\s+(?:on|playing|running)|"
    rf"are\s+playing))"
)
_KEEP_QUIET = [
    rf"{_CHATTERS}\s+(?:(?:mir|bitte|immer|einfach)\s+)*nicht\s+(?:(?:immer|mehr|einfach|so|"
    rf"mir)\s+)*(?:(?:in|über)\s+{_VIDEO}\s+)?{_INTO}(?:\s+{_IF})?",
    rf"{_CHATTERS}\s+(?:nichts?|not)\s+{_IF}",
    rf"{_IF}\s+{_CHATTERS}\s+nicht(?:\s+(?:mehr\s+)?{_INTO})?",
    rf"sei\s+(?:still|leise|ruhig)\s+{_IF}",
    rf"{_IF}\s+(?:sei|bleib)\s+(?:still|leise|ruhig)",
    rf"(?:do\s?n\s?t|stop)\s+talk(?:ing)?\s+(?:over|during|into)\s+{_VIDEO}",
    rf"do\s?n\s?t\s+(?:talk|speak)\s+{_IF}",
]
NOT_INTO_VIDEOS = _whole(*_KEEP_QUIET)
INTO_VIDEOS = _whole(
    rf"(?:{_CHATTERS}|du\s+(?:darfst|kannst))\s+(?:(?:ruhig|wieder|auch|gern)\s+)*(?:in|"
    rf"über)\s+{_VIDEO}\s+{_INTO}(?:\s*(?:reden|sprechen|quatschen|labern))?",
    rf"(?:du\s+(?:darfst|kannst)|{_CHATTERS})\s+(?:(?:ruhig|wieder|auch|"
    rf"gern)\s+)+{_INTO}(?:\s*(?:reden|sprechen|quatschen|labern))?",
    rf"(?:you\s+can\s+)?talk\s+(?:(?:over|during)\s+)?{_VIDEO}\s+(?:too|again)",
    rf"(?:you\s+can\s+)?talk\s+(?:over|during)\s+{_VIDEO}(?:\s+(?:too|again))?",
)

# -- what worked only in the menu of the app before -----------------------------------------------
RESTART = _whole(
    r"(?:starte?|start)\s+dich(?:\s+(?:selbst|selber|ganz))?\s+neu",
    r"(?:mach|mache)\s+(?:bei\s+dir\s+)?(?:einen|nen|ein)\s+neustart\s+(?:von|bei)\s+dir",
    r"(?:mach|mache)\s+bei\s+dir\s+(?:einen|nen|ein)\s+neustart",
    r"(?:dirigent|morph)\s+neu\s?starten",
    r"(?:restart|reboot)\s+yourself",
    r"start\s+yourself\s+(?:again|over|new)",
)
# "das Protokoll" is one on the screen
LOG = _whole(
    r"(?:zeig|zeige|öffne|mach|mache)\s+(?:mir\s+)?dein\s+protokoll(?:\s?fenster)?(?:\s+(?:auf|"
    r"an))?",
    r"(?:show|open)\s+(?:me\s+)?your\s+log(?:\s+window)?",
)


# -- documents ------------------------------------------------------------------------------------
class StudyRequest(NamedTuple):
    before: str  # "meinen Numerik-Unterlagen" -> Numerik
    # "Unterlagen zu Analysis" -> Analysis; it can also be the question: "zur QR-Zerlegung"
    after: str
    mine: bool
    # "lernen": the sentence says no more ("Lern mit meinen Unterlagen zu Analysis"); "fragen"
    kind: str


_DOCUMENTS = (
    r"(?:(?:vorlesungs|kurs|lern|uni|schul|prüfungs|studien)?[\s-]?unterlagen?|"
    r"(?:vorlesungs)?s[ck]ript(?:e[ns]?|s|um)?|(?:vorlesungs)?folien|(?:kurs|vorlesungs|"
    r"lern)materiali?(?:en)?|"
    r"(?:lecture|course|class)[\s-]notes|(?:course|study|lecture)[\s-](?:materials?|documents|"
    r"slides)|documents|slides|script)"
)
_MY = r"(?:mein(?:e[nmrs]?)?|unser(?:e[nmr]?)?|my|our)"
_ARTICLE = r"(?:dem|den|der|die|das|dieser|diesen|diesem|the|these|this)"
_ADJECTIVE = re.compile(
    r"^(?:(?:alten?|neuen?|ganzen?|eigenen?|gesamten?|vielen|own|old|new|whole|von|vom|der|dem|"
    r"den|die|vorlesung|kurs|fach)[\s-]+)+|^(?:alten?|neuen?|ganzen?|eigenen?|own|old|new|whole)$",
    re.I,
)
_WHERE = (
    r"(?P<wo>in|im|aus|auf|laut|nach|gemäss|mit|anhand|from|with|using|according\s+to|"
    r"based\s+on|on)"
)
# "in meinen Numerik-Unterlagen zur QR-Zerlegung": what stands before is surely a name, what stands
# after perhaps
DOCUMENTS = re.compile(
    rf"\b{_WHERE}\s+(?:(?P<mein>{_MY})\s+|{_ARTICLE}\s+)?(?P<vor>(?:(?!(?:mir|uns|dir|{_MY}|in|im|"
    rf"aus|auf|mit|with|from|me)\s)[^\W_][\w.&+]*[\s-]+){{0,3}}?)(?P<stoff>{_DOCUMENTS})\b(?!-)"
    rf"(?:\s+(?:zu|zur|zum|von|vom|über|der|des|für|aus|on|about|for|of)\s+(?:(?:der|dem|den|die|"
    rf"das|the)\s+)?(?P<nach>[^,.;:!?]+))?",
    re.I,
)
DOCUMENTS_FIRST = re.compile(
    rf"^\W*(?:und\s+|and\s+)?(?:was\s+sagen|was\s+sagt|was\s+meinen|"
    rf"what\s+do(?:es)?)\s+(?:(?P<mein>{_MY})\s+|{_ARTICLE}\s+)(?P<vor>(?:[^\W_][\w.&+]*[\s-]+)"
    rf"{{0,3}}?)(?P<stoff>{_DOCUMENTS})\b(?:\s+say)?(?:\s+(?:zu|zur|zum|über|about|"
    rf"on)\s+(?:(?:der|dem|den|die|das|the)\s+)?(?P<nach>[^,.;:!?]+))?",
    re.I,
)
# With this people ask or learn. Everything else ("Öffne", "Schick", "Druck", "Leg", "Schreib") does
# something with the files and stays a task
_LEARNS = re.compile(
    r"\b(?:was|wie|warum|wieso|wann|welche\w*|wo\s+steht|steht|erklär\w*|versteh\w*|lern\w*|"
    r"üb(?:e|en)?|frag\s+mich|abfragen|prüf\s+mich|fass\w*|zusammenfass\w*|such|suche|find|finde|"
    r"schau|schaue|nachschauen|nachschlagen|schlag|definier\w*|beweis\w*|herleit\w*|leite|"
    r"zeig\w*|rechne|lös|löse|what|how|why|when|which|where\s+does\s+it\s+say|explain|understand|"
    r"learn|study|practi[cs]e|quiz|test\s+me|summari[sz]e|look|find|search|define|prove|derive|"
    r"show)\b",
    re.I,
)
_DOES_SOMETHING = re.compile(
    r"\b(?:öffne\w*|mach\w*|schick\w*|sende?|kopier\w*|verschieb\w*|lösch\w*|druck\w*|ausdruck\w*|"
    r"lad|lade|herunterlad\w*|hochlad\w*|speicher\w*|leg|lege|ordne|räum\w*|sortier\w*|benenn\w*|"
    r"stell|stelle|teil|teile|abgeben|schreib\w*|mail|tipp\w*|füg\w*|übersetz\w*|"
    r"open|send|copy|move|delete|remove|print|download|upload|save|share|put|rename|write|mail|"
    r"type|insert|translate|make|create|buy|kauf\w*|bestell\w*|vergiss|erinner\w*|remind)\b",
    re.I,
)
_LEARN = re.compile(
    rf"^\W*(?:(?:ich\s+(?:will|möchte|muss)|lass\s+uns|kannst\s+du|komm|i\s+want\s+to|let\s?'?s|"
    rf"can\s+you)\s+)?(?:lern\w*|üb(?:e|en)?|studier\w*|learn|study|"
    rf"practi[cs]e)?\s*(?:mit\s+mir\s+|with\s+me\s+)?{DOCUMENTS.pattern}\s*(?:lernen|üben|"
    rf"studieren)?\W*$",
    re.I,
)
_LEARNING_WORD = re.compile(r"\b(?:lern\w*|üb(?:e|en)|studier\w*|learn|study|practi[cs]e)\b", re.I)


# -- "Lade den ganzen Ordner" ---------------------------------------------------------------------
_FOLDER = r"(?:ordner|folder|verzeichnis|directory)"
_WHOLE_WORD = r"(?:ganzen?|gesamten?|komplett(?:en?)?|vollständigen?|whole|entire|full|complete)"
_THE = r"(?:den|diesen|dem|diesem|das|dieses|meinen?|meinem|unseren?|the|this|that|my|our)"
_SIMPLY = (
    r"(?:(?:mir|dir|dich|mal|bitte|jetzt|doch|einfach|noch|nochmals?|kurz|gleich|zuerst|"
    r"please|just|now|again|first)\s+)*"
)
_WHAT_IS_IN = (
    r"(?:(?:alles|alle\s+(?:dateien|unterlagen|dokumente|pdfs)|"
    r"den\s+(?:ganzen\s+)?inhalt|everything|all(?:\s+(?:the\s+|of\s+the\s+)?(?:files|"
    r"documents|contents|pdfs))?)\s+(?:aus|von|in|from|of)\s+)?"
)
_FOLDER_NAME = r"[^\s,.;:!?][^,;:!?]{0,60}?"
_INTO_IT = (
    r"(?:\s+(?:(?:bitte|mal|jetzt|ganz|komplett|einmal|hier|please|now|completely|"
    r"here)\s+)*(?:rein|hinein|herein|ein|durch|an|neu|nochmals?|hier|ganz|komplett|bitte|"
    r"mal|in|up|again|here|now|please|completely))?"
)
_LOAD_FIRST = re.compile(
    rf"^(?:(?:kannst|könntest|würdest)\s+du\s+|(?:can|could)\s+you\s+)?{_SIMPLY}(?P<verb>lade?|"
    rf"lädst|lies|liest|les|nimm|hol|hole|schau|guck|sieh|geh|load|read|take|go|"
    rf"look)\s+{_SIMPLY}(?:(?:up|in|through|at)\s+)?{_WHAT_IS_IN}"
    rf"(?P<den>{_THE})\s+(?P<ganz>{_WHOLE_WORD}\s+)?(?P<vor>[^\s,.;:!?-]+(?:[\s-]+[^\s,.;:!?-]+)"
    rf"{{0,2}}?[\s-]+)?{_FOLDER}(?:\s+(?:namens\s+|called\s+|"
    rf"named\s+)?(?P<nach>{_FOLDER_NAME}))??(?P<hinein>{_INTO_IT})\s*[.!?]*$",
    re.I,
)
_LOAD_LAST = re.compile(
    rf"^(?:(?:kannst|könntest|würdest)\s+du|ich\s+(?:will|möchte),?\s+dass\s+du|du\s+(?:sollst|"
    rf"kannst))\s+{_SIMPLY}{_WHAT_IS_IN}(?P<den>{_THE})\s+(?P<ganz>{_WHOLE_WORD}\s+)"
    rf"?(?P<vor>[^\s,.;:!?-]+(?:[\s-]+[^\s,.;:!?-]+){{0,2}}?[\s-]+)?{_FOLDER}"
    rf"(?:\s+(?P<nach>{_FOLDER_NAME}))??\s+(?:{_SIMPLY})(?:ganz\s+|komplett\s+)?(?:laden|lädst|"
    rf"lesen|liest|einlesen|einliest|reinladen|reinlädst|durchlesen|anschauen|ansehen)\s*[.!?]*$",
    re.I,
)
_LOAD_TOO = re.compile(
    rf"^(?:öffne|open)\s+{_SIMPLY}{_THE}\s+(?:{_FOLDER}\s+(?P<nach>{_FOLDER_NAME})|"
    rf"(?P<vor>[^\s,.;:!?-]+[\s-]+){_FOLDER})\s+(?:und|and)\s+(?:lies|lade?|read|"
    rf"load)\s+{_SIMPLY}(?:alles|ihn|den\s+ganzen|everything|it(?:\s+all)?|"
    rf"all\s+of\s+it)(?:\s+(?:ein|durch|rein))?\s*[.!?]*$",
    re.I,
)
_NO_NAME = re.compile(
    r"(?:^|[\s-])(?:hoch|hinauf|runter|herunter|raus|heraus|weiter|vor|auf|in|ins|im|als|mit|und|"
    r"oder|nach|zu|zum|zur|an|bei|für|aus|von|vom|on|onto|into|to|from|as|with|and|or|for|out|"
    r"down|aloud|extension|erweiterung|projekt|project|posteingang|inbox|spam|"
    r"mail\w*|e-?mails?|chat|git|repo|repository|vs|code)(?:$|[\s-])",
    re.I,
)


PUT_AWAY = _whole(
    rf"(?:vergiss|entlade|forget|unload|close|drop)\s+(?:den|die|diesen|the|this|that|"
    rf"my)\s+(?:{_WHOLE_WORD}\s+)?(?:{_FOLDER}|unterlagen|documents)(?:\s+(?:wieder|again|now))?",
    rf"(?:leg|lege|pack|packe|nimm|tue?|put|take)\s+(?:den|die|the|my)\s+(?:{_FOLDER}|unterlagen|"
    rf"documents)\s+(?:wieder\s+)?(?:weg|away)",
)


def load(text: str) -> tuple | None:
    """ "Lade den ganzen Ordner", "Load the folder Numerics": ("an", name, "ganz"), without a name
    the one that is open or in front in the Explorer; ("an", "") for "diesen Ordner": always the
    one in the Explorer; "diesen ganzen Ordner" like "den ganzen Ordner". None: that is not
    wanted. Uploading, downloading and loading to somewhere is something else.
    """
    said = re.sub(
        r"^\W*(?:(?:hey\s+)?(?:morph|morph|dirigent)\W+)?(?:(?:bitte|please|ok|okay|also|so)\W+)*",
        "",
        " ".join(text.split()),
        flags=re.I,
    )
    match = _LOAD_TOO.match(said) or _LOAD_LAST.match(said) or _LOAD_FIRST.match(said)
    if match is None:
        return None
    groups = match.groupdict()
    name = " ".join(
        part
        for part in (
            (groups.get("vor") or "").strip(" -"),
            (groups.get("nach") or "").strip(" -\"'«»"),
        )
        if part
    )
    if re.fullmatch(
        r"hier|here|da|dort|there|offenen?|open|aktuellen?|current|selben|same", name, re.I
    ):
        name = ""
    verb, whole = (
        (groups.get("verb") or "").lower(),
        bool(groups.get("ganz"))
        or re.search(r"\b(?:alles|alle|everything|all)\b", said[: match.end()], re.I) is not None,
    )
    # "Schau dir den Ordner Downloads an" perhaps only wants to see what is in it
    if (
        _NO_NAME.search(name)
        or verb in ("schau", "guck", "sieh", "geh", "go", "look", "nimm", "hol", "hole", "take")
        and not whole
    ):
        return None
    whole = (
        whole
        or re.search(rf"\b(?:{_WHOLE_WORD}|ganz|completely)\b", groups.get("hinein") or "", re.I)
        is not None
    )
    return (
        ("an", "")
        if not name
        and not whole
        and re.fullmatch(r"dies\w*|this|that", groups.get("den") or "", re.I)
        else ("an", name, "ganz")
    )


def asks_for_content(text: str) -> bool:
    """Right after "Lade den ganzen Ordner": a question, also with a word that otherwise means doing
    something ("Was muss ich bis Freitag abgeben?").
    """
    return (
        re.match(
            r"(?:(?:und|aber|ok|okay|gut|also|and|but|so)\s+)*(?:was|wie|warum|wieso|weshalb|wann|"
            r"wo|welche\w*|wer|wem|wozu|worum|gibt\s+es|what|how|why|when|where|which|who|"
            r"is\s+there|are\s+there)\b",
            norm(text),
        )
        is not None
    )


def talks_about_folder(text: str) -> bool:
    """ "Schreib mir eine Zusammenfassung vom Ordner": does the user want something out of it?

    "Schick Tim den Ordner" only does something with it, nobody needs its content for that.
    """
    return (
        re.search(rf"\b(?:{_FOLDER}|{_DOCUMENTS})\b", text, re.I) is not None
        and re.search(
            r"\b(?:öffne\w*|schick\w*|sende?|mail\w*|kopier\w*|verschieb\w*|lösch\w*|druck\w*|lad|"
            r"lade|speicher\w*|leg|lege|räum\w*|sortier\w*|benenn\w*|teil|teile|zip\w*|open|send|"
            r"copy|move|delete|remove|print|download|upload|save|share|rename)\b",
            text,
            re.I,
        )
        is None
    )


def _clean_name(raw: str) -> str:
    raw = raw.strip(" -–")
    while (shorter := _ADJECTIVE.sub("", raw).strip(" -–")) != raw:
        raw = shorter
    return raw


# For a computer scientist "Skript" means both. Before these names it is a program, and "in Outlook
# Unterlagen suchen" searches in Outlook
_PROGRAM = re.compile(
    r"(?:^|[\s-])(?:python|powershell|bash|shell|batch|java|javascript|typescript|js|sql|matlab|"
    r"perl|ruby|php|lua|build|deploy|test|setup|install|outlook|gmail|mail|mails|word|excel|"
    r"powerpoint|onenote|notion|teams|slack|discord|whatsapp|chrome|firefox|edge|browser|"
    r"internet|explorer|dropbox|onedrive|github|git|repo|terminal|vs|code)(?:$|[\s-])",
    re.I,
)
_SCRIPT = re.compile(r"\bs[ck]ript(?:e[ns]?|s|um)?\b", re.I)
_LECTURE = re.compile(
    r"\b(?:vorlesung\w*|kapitel\w*|kurs\w*|semester\w*|prüfung\w*|klausur\w*|serie|übungsserie|"
    r"übungsblatt|dozent\w*|professor\w*|prof|uni|fach|theorem\w*|lemma|satz\s+von|beweis\w*|"
    r"lerne?n?|lecture\w*|chapter|course|exam|professor|learn|study|proof)\b",
    re.I,
)
_CODE = re.compile(
    r"\b(?:fehler\w*|bug\w*|zeile\w*|funktion\w*|variable\w*|schleife\w*|methode\w*|klasse|"
    r"import\w*|syntax|läuft|laufen|stürzt|abstürz\w*|bricht|exception|absturz|debug\w*|"
    r"programm\w*|error\w*|line|function\w*|loop\w*|crash\w*|runs?|running|class|method|code)\b",
    re.I,
)


def means_screen(text: str, code_in_front: bool, learning: bool = False) -> bool:
    """Does "Skript" mean the program on the screen, not the script of a lecture?

    code_in_front: an editor or terminal is in front. learning: the user is learning with a folder
    right now.
    """
    if _LECTURE.search(text):
        return False
    script, code = bool(_SCRIPT.search(text)), bool(_CODE.search(text))
    return (
        code_in_front
        and (script or code and not re.search(_DOCUMENTS, text, re.I))
        or not learning
        and script
        and code
    )


def is_certain(text: str) -> bool:
    """Are these without doubt the user's documents?

    Only then Morph searches on the disk or asks for the folder; otherwise only what it already
    knows counts.
    """
    return (
        bool(_LECTURE.search(text))
        or (request := study_request(text)) is not None
        and (request.mine or bool(request.before))
    )


# "Was steht im Ordner Numerik zur Kondition?", "Fass mir den Ordner Numerik zusammen": only where
# it is about the content, never about which files are there
_IN_FOLDER = re.compile(
    rf"^\W*(?:(?:was|what)\s+(?:steht|sagt|does\s+it\s+say)\s+(?:(?:da|genau|alles)\s+)*(?:im|"
    rf"in\s+(?:dem|meinem|the|my))|(?:fass\w*|erklär\w*|summari[sz]e|explain)\s+(?:(?:mir|bitte|"
    rf"mal|me|kurz)\s+)*(?P<den>den|the|my|meinen))\s+(?:ganzen\s+|whole\s+)?{_FOLDER}\s+"
    rf"(?P<vor>{_FOLDER_NAME})(?:\s+(?:zu|zur|zum|über|von|vom|about|on)\s+(?:(?:der|dem|den|die|"
    rf"das|the)\s+)?(?P<nach>[^,;:!?]+?))?(?P<zus>\s+zusammen)?\s*[.!?]*$",
    re.I,
)


def study_request(text: str) -> StudyRequest | None:
    """Does the user ask or learn with their documents? Otherwise None."""
    text = " ".join(text.split())
    if (
        (match := _IN_FOLDER.match(text))
        and not _DOES_SOMETHING.search(text)
        and not _NO_NAME.search(match["vor"])
        and (match["den"] is None or match["zus"] or not re.match(r"\W*fass", text, re.I))
    ):
        return StudyRequest(match["vor"].strip("\"'«» "), match["nach"] or "", True, "fragen")
    if (
        len(text.split()) > 40
        or not re.search(_DOCUMENTS, text, re.I)
        or _DOES_SOMETHING.search(text)
    ):
        return None
    match = DOCUMENTS_FIRST.search(text) or DOCUMENTS.search(text)
    if match is None:
        return None
    if _PROGRAM.search(match["vor"] or ""):
        return None
    before, after, mine = (
        _clean_name(match["vor"] or ""),
        _clean_name(match["nach"] or ""),
        bool(match["mein"]),
    )
    after = re.split(
        r"\s+(?:was|wie|warum|wo|wann|ob|dass|und|nach|steht|lernen|üben|erklären|durchgehen|what|"
        r"how|why|if|and|says?)\b",
        after,
        maxsplit=1,
    )[0].strip()
    # "Was steht auf den Folien?" means those on the screen
    if (match.groupdict().get("wo") or "").lower() in ("auf", "on") and not (before or mine):
        return None
    if _LEARNING_WORD.search(text) and _LEARN.match(text):
        return StudyRequest(before, after, mine, "lernen")
    return StudyRequest(before, after, mine, "fragen") if _LEARNS.search(text) else None


# Does the next sentence still belong to the learning? Only a question or a request for an
# explanation, never something that has to be done on the PC
_QUESTION = re.compile(
    r"^(?:(?:und|aber|ok|okay|gut|also|dann|jetzt|and|but|so|then|now)\s+)*(?:was|wie|warum|wieso|"
    r"weshalb|wann|wo|welche\w*|wer|wozu|gibt|gilt|ist|sind|kann|kannst\s+du\s+(?:mir\s+)?(?:das|"
    r"die|den|ein|eine)|stimmt|erklär\w*|zeig\w*|zeichne\w*|beweis\w*|rechne|definier\w*|leite|"
    r"fass|frag|gib|noch|"
    r"nochmals?|genauer|weiter|what|how|why|when|where|which|who|is|are|does|do|can|explain|show|"
    r"draw|prove|define|derive|summari[sz]e|quiz|give|more|again|another)\b"
)
_FOLLOW_UP = re.compile(
    r"^(?:und|aber|warum|wieso|weshalb|noch|nochmals?|genauer|weiter|wozu|and|but|why|more|again|"
    r"another|give\s+me\s+(?:an?|another)\s+example|gib\s+mir\s+(?:ein|noch\s+ein)\s+beispiel|"
    r"frag\s+mich|quiz\s+me)\b"
)


def asks_on(text: str) -> str:
    """ "frage" (could be about the subject, the words decide), "anschluss" (short, without a topic
    of its own: "Und warum?") or "".
    """
    said = norm(text)
    if _DOES_SOMETHING.search(re.sub(r"\b(?:mach\w*|make)\b", "", text)) or not (
        _QUESTION.match(said) or _FOLLOW_UP.match(said)
    ):
        return ""
    return "anschluss" if len(said.split()) <= 7 and _FOLLOW_UP.match(said) else "frage"


# -- who acts -------------------------------------------------------------------------------------
_ONLY_SHOW = _whole(
    r"zeige?(?:\s+(?:es|das|mir))*\s+(?:nur|bloss)(?:\s+(?:es|das|mir))*(?:\s+(?:wo|"
    r"wie)(?:\s+(?:es|das)\s+geht)?)?",
    r"(?:nur|bloss)\s+zeigen",
    r"nicht\s+(?:klicken|machen|tun)(?:\s+(?:nur|bloss)\s+zeigen)?",
    r"(?:klick|klicke)\s+(?:selbst\s+|selber\s+)?(?:nichts|nicht)(?:\s+selbst)?",
    r"(?:just|only)\s+show(?:\s+(?:me|it))*(?:\s+how)?",
    r"show\s+me\s+only",
    r"do\s?n\s?t\s+click(?:\s+(?:anything|it))?",
)
_MYSELF = _whole(
    r"(?:lass|lasst)\s+mich(?:\s+(?:das|es|da|hier|selbst|selber|lieber|mal))*\s+(?:machen|tun|"
    r"probieren|versuchen|klicken)",
    r"(?:ich\s+(?:mache?|will|möchte|kann)\s+(?:das|es)|(?:das|es)\s+(?:mache?|will|möchte|"
    r"kann)\s+ich)(?:\s+(?:lieber|selbst|selber|machen|tun|lernen|können))*",
    r"let\s+me\s+(?:do|try)(?:\s+(?:it|that|this))?(?:\s+myself)?",
    r"i\s?(?:ll|will|want\s+to|d\s+like\s+to)\s+(?:do|try)\s+(?:it|that|this)(?:\s+myself)?",
)
_EMPTY = _whole(
    r"(?:(?:nein|nee|nö|ne|no|nope|ok|okay|ja|gut|halt|stopp|stop|warte|wait|bitte|please|doch|"
    r"lieber|ach|komm|also)\s*)*"
)


def _clauses(text: str) -> list[str]:
    return [
        clause
        for piece in re.split(r"[,.;:!?]+", text)
        if (
            clause := re.sub(
                r"^(?:(?:nein|nee|nö|ne|no|nope|ok|okay|ja|gut|bitte|und|aber|and|but|please|also|"
                r"ach|komm)\s+)+|\s+(?:bitte|please)$",
                "",
                norm(re.sub(r"[’']", " ", piece)),
            )
        )
    ]


def who_acts(text: str) -> str:
    """ "tun": "Nein, mach du das".

    "zeigen": "Lass mich das machen, zeig nur". Otherwise "". On the whole sentence, every part has
    to fit. Only what the user says expressly about the hands: whether a question with "wo" or "wie"
    needs a sentence, a mark or a guided tour, Claude understands (showing is no fixed thing, Claude
    notices by itself).
    """
    clauses = [clause for clause in _clauses(text) if not _EMPTY.match(clause)]
    if not clauses or sum(len(clause.split()) for clause in clauses) > 14:
        return ""
    # Recognised without a comma: "lass mich das machen zeig nur"
    clauses = [
        piece
        for clause in clauses
        for piece in re.split(
            r"\s+(?=(?:zeig|zeige|nur\s+zeigen|just\s+show|only\s+show|do\s?n\s?t\s+click)\b)",
            clause,
        )
    ]
    if any(_ONLY_SHOW.match(clause) for clause in clauses) and all(
        _ONLY_SHOW.match(clause) or _MYSELF.match(clause) or _EMPTY.match(clause)
        for clause in clauses
    ):
        return "zeigen"
    return "tun" if should_do_it(text) and len(clauses) <= 2 else ""


# -- the entry for understanding.py ---------------------------------------------------------------
def command_in(said: str, text: str) -> Command | None:
    """Checked last, if no fixed sentence fits.

    said: norm(text) without filler words. New here: grund (parts: see why), hier, unterlagen
    (before, after, "mein" or "", "fragen" or "lernen"), knapp ("an" or "aus"), eigene (see
    OWN_MENU).
    """
    if (reason := why(said)) is not None:
        return Command("grund", text, reason)
    if WHAT_HERE.match(said):
        return Command("hier", text)
    if RECORDING_ON.match(said) or RECORDING_OFF.match(said):
        return Command("videomodus", text, ("aus" if RECORDING_OFF.match(said) else "an",))
    if BRIEF_ON.match(said) or BRIEF_OFF.match(said):
        return Command("knapp", text, ("an" if BRIEF_ON.match(said) else "aus",))
    if NOT_INTO_VIDEOS.match(said) or INTO_VIDEOS.match(said):
        return Command(
            "knapp", text, ("nicht_hinein" if NOT_INTO_VIDEOS.match(said) else "hinein",)
        )
    for pattern, what in OWN_MENU:
        if pattern.match(said):
            return Command("eigene", text, (what,))
    if PUT_AWAY.match(said):
        return Command("ordner", text, ("aus", ""))
    if (parts := load(text)) is not None:
        return Command("ordner", text, parts)
    if (request := study_request(text)) is not None:
        return Command(
            "unterlagen",
            text,
            (request.before, request.after, "mein" if request.mine else "", request.kind),
        )
    return None


# "Zeig mir deine Einstellungen": the same list as the button at the figure. "Die Einstellungen" are
# those of Windows. "Ich möchte dir lieber tippen": the input field opens. "Lass mich das tippen" on
# the other hand means the user wants to do it themselves in the program
SETTINGS = _whole(
    r"(?:zeige?|öffne|mache?)\s+(?:mir\s+)?(?:alle\s+)?deine\s+einstellungen(?:\s+(?:auf|an))?",
    r"wo\s+(?:sind|finde\s+ich|sehe\s+ich)\s+deine\s+einstellungen",
    r"(?:ich\s+(?:will|möchte)|kann\s+ich|lass\s+mich)\s+deine\s+einstellungen\s+(?:sehen|ansehen|"
    r"anschauen|ändern|öffnen)",
    r"(?:show|open)\s+(?:me\s+)?(?:all\s+)?your\s+settings",
    r"where\s+are\s+your\s+settings",
)
_MUTE = (
    r"(?:ich\s+(?:kann|will|möchte|mag|darf)\s+(?:(?:gerade|grad|hier|"
    r"im\s+moment)\s+)*nicht\s+(?:laut\s+)?(?:reden|sprechen)\s+(?:und\s+|also\s+|darum\s+)?)?"
)
TYPE = _whole(
    _MUTE + r"(?:ich\s+(?:möchte|will|würde)|kann\s+ich|darf\s+ich|möchte\s+ich|will\s+ich|"
    r"lass\s+mich)\s+(?:(?:es|das|lieber|auch|etwas)\s+)*dir\s+(?:(?:es|das|lieber|auch|etwas|"
    r"hier)\s+)*(?:(?:ein)?tippen|schreiben)",
    _MUTE + r"(?:ich\s+(?:möchte|will|würde)|möchte\s+ich)\s+lieber\s+tippen(?:\s+(?:als|"
    r"statt\s+zu)\s+(?:reden|sprechen))?",
    r"(?:kann|darf)\s+ich\s+(?:auch|statt\s+zu\s+(?:reden|sprechen))\s+tippen",
    r"(?:ein)?tippen\s+statt\s+(?:sprechen|reden)",
    r"(?:zeige?|öffne|mache?)\s+(?:mir\s+)?dein\s+eingabefeld(?:\s+auf)?",
    r"(?:i\s?(?:d|\s+would)\s+rather\s+type|can\s+i\s+type(?:\s+(?:it|to\s+you))?\s+instead|"
    r"let\s+me\s+type\s+(?:to\s+you|instead)|open\s+your\s+(?:input|text)\s+field|"
    r"type\s+instead\s+of\s+speaking)",
)
_SHOW = r"(?:zeige?|öffne|mache?|show|open)\s+(?:mir\s+|me\s+)?(?:bitte\s+|mal\s+)*"
OWN_MENU = [
    (RESTART, "neustart"),
    (LOG, "protokoll"),
    (SETTINGS, "einstellungen"),
    (TYPE, "tippen"),
    # The rest of the menu and of the window of the app, so that Claude can trigger that too
    # (tool_list.FIXED_SETTINGS). Shortcuts: nobody has to say them like this
    (
        _whole(
            _SHOW + r"(?:dein(?:e)?\s+(?:app\s?)?(?:fenster|startseite)|"
            r"your\s+(?:app\s+)?window)(?:\s+(?:auf|an))?"
        ),
        "fenster:start",
    ),
    (
        _whole(_SHOW + r"(?:deine\s+letzten\s+aufträge|your\s+(?:last|recent)\s+tasks)(?:\s+an)?"),
        "fenster:zuletzt",
    ),
    (_whole(_SHOW + r"(?:deinen\s+bericht|your\s+report)(?:\s+an)?"), "bericht"),
    (
        _whole(_SHOW + r"(?:deinen\s+(?:daten|protokoll)\s?ordner|your\s+(?:data|log)\s+folder)"),
        "ordner",
    ),
    (
        _whole(
            r"(?:kopiere?|copy)\s+(?:mir\s+)?(?:dein\s+(?:ganzes\s+)?protokoll|"
            r"your\s+(?:whole\s+)?log)"
        ),
        "kopieren:alles",
    ),
    (
        _whole(
            r"(?:kopiere?|copy)\s+(?:mir\s+)?(?:deine\s+fehler|"
            r"your\s+errors)(?:\s+(?:aus\s+dem\s+protokoll|from\s+the\s+log))?"
        ),
        "kopieren:fehler",
    ),
    (_whole(r"(?:starte?|start)\s+(?:ab\s+)?(?:immer\s+)?(?:mit|with)\s+windows"), "autostart:an"),
    (
        _whole(r"(?:starte?|start)\s+(?:nicht\s+mehr|no\s+longer)\s+(?:mit|with)\s+windows"),
        "autostart:aus",
    ),
    (_whole(r"debug[\s-]?(?:modus|mode)\s+(?:an|ein|on)"), "debug:an"),
    (_whole(r"debug[\s-]?(?:modus|mode)\s+(?:aus|off)"), "debug:aus"),
    *(
        (_whole(rf"(?:richte|set\s+up)\s+(?:{how})(?:\s+ein)?"), f"verbinden:{way}")
        for way, how in (
            ("api", r"deinen\s+api\s?schlüssel|your\s+api\s+key"),
            ("abo", r"dein\s+claude\s?abo|your\s+claude\s+subscription"),
            ("lokal", r"dein\s+ollama|your\s+ollama"),
        )
    ),
]
