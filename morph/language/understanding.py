"""Understands what works without a model: wake word, stop, approval and simple fixed commands.

Everything else goes to Claude.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from ..common import naming
from ..desktop import screens
from ..desktop.window_layouts import position_name, position_words
from ..safety.free_hand import do_it_yourself, i_do_it_myself, stop_asking

SEND = {
    "abschicken",
    "schick ab",
    "schick das ab",
    "schicks ab",
    "schick es ab",
    "ja abschicken",
    "ja perfekt schick das ab",
    "perfekt schick das ab",
    "ja schick das ab",
    "ja schick ab",
}
DISCARD = {"verwerfen", "nein", "abbrechen", "verwirf das", "nicht abschicken", "nein verwerfen"}
STOP = {
    "stopp",
    "stop",
    "halt",
    "halt an",
    "anhalten",
    "stopp stopp",
    "stop stop",
    "hör auf",
    "aufhören",
}
GO_ON = {"weiter", "mach weiter", "weitermachen"}
SLEEP = {"schlaf", "geh schlafen", "schlafen", "ruh dich aus", "versteck dich", "hör nicht mehr zu"}
WIPE = {
    "wisch weg",
    "wisch das weg",
    "alles wegwischen",
    "zeichnung weg",
    "zeichnungen weg",
    "tafel wischen",
    "mach das weg",
}
NOTE_AWAY = {
    "zettel weg",
    "merkzettel weg",
    "notiz weg",
    "notizen weg",
    "zettel ausblenden",
    "merkzettel ausblenden",
    "blende den merkzettel aus",
    "versteck den merkzettel",
    "versteck die zettel",
    "hide notes",
    "hide the notes",
    "hide my notes",
    "hide the note",
    "hide my list",
    "notes off",
    "notizen ausblenden",
    "blende die notizen aus",
    "mach den zettel weg",
}
NOTE_BACK = {
    "zettel zeigen",
    "merkzettel zeigen",
    "zeig den merkzettel",
    "zeig mir den merkzettel",
    "zeig meinen merkzettel",
    "zeig die zettel",
    "zeig meine zettel",
    "zettel einblenden",
    "merkzettel einblenden",
    "wo ist mein merkzettel",
    "show notes",
    "show the notes",
    "show my notes",
    "show the note",
    "show my list",
    "notes on",
    "zeig die notizen",
    "wo sind meine zettel",
    "show me my notes",
    "merkzettel wieder einblenden",
}
# Putting a note away or getting it back, without Claude: that also works when the quota is empty
_NOTE = r"(?P<n>[\w\- ]*?)(?:\s|-)?(?:(?:merk|notiz)?zettel|(?<=alle )notizen)"
DELETE_NOTE = re.compile(
    rf"^(?:lösch|lösche|entfern|entferne)\s+(?:(?:den|die|meinen|meine|alle|mir)\s+)*{_NOTE}$|"
    rf"^(?:wirf|schmeiss|schmeisse|schmeiß|nimm|wisch|wische|leg|tu|räum|räume)\s+(?:(?:den|die|"
    rf"meinen|meine|alle|mir)\s+)*{_NOTE.replace('?P<n>', '?P<n4>')}\s+weg$|^(?:(?:den|die|"
    rf"alle)\s+)?{_NOTE.replace('?P<n>', '?P<n2>')}\s+(?:löschen|entfernen|wegwerfen|wegwischen)$"
    r"|^(?:delete|remove|clear|wipe|throw\s+away|get\s+rid\s+of)\s+(?:(?:the|my|"
    r"all)\s+)*(?P<n3>[\w\- ]*?)\s?notes?$"
)
RESTORE_NOTE = re.compile(
    rf"^(?:hol|hole|bring|gib|stell|stelle)\s+(?:mir\s+)?(?:(?:den|die|meinen|"
    rf"meine)\s+)?{_NOTE}\s+(?:zurück|wieder)(?:\s+her)?$|^(?:(?:den|die)\s+)?(?:merk|"
    rf"notiz)?zettel\s+zurück(?:holen)?$|^(?:bring\s+(?:back\s+)?|restore\s+)(?:(?:the|"
    rf"my)\s+)?(?P<n3>[\w\- ]*?)\s?notes?(?:\s+back)?$"
)
# "Langer Auftrag: ..." keeps at it until everything is done (long_task.py). On the raw text, so
# that addresses stay whole. "Bleib dran" and "Keep at it" only with a punctuation mark after it,
# otherwise it is a remark; "Dauerauftrag" is something at the bank
LONG_TASK = re.compile(
    r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:(?:(?:start|starte|beginn|beginne|"
    r"mach|mache|begin|run|do)\s+(?:mir\s+)?(?:einen|ein|a|the)\s+)?(?:langer|langen|lange|"
    r"long)\s+(?:auftrag|task|job)\b\s*(?P<t1>[:,.!;]*)"
    r"|(?:bleib|bleiben\s+sie)\s+dran\b\s*(?P<t2>[:,.!;]*)|keep\s+(?:at\s+it|"
    r"going\s+until\s+it\s+is\s+done)\s*(?P<t3>[:,.!;]+))\s*(?P<auftrag>.*)$",
    re.I | re.S,
)
LONG_TASK_ON = re.compile(
    r"^(?:(?:mach|mache)\s+)?(?:mit\s+)?(?:den|dem|der)?\s*(?:langen|langer|"
    r"lange)\s+auftrag\s+(?:weiter|fortsetzen|weitermachen)$"
    r"|^(?:mach\s+)?weiter\s+(?:mit\s+dem|am)\s+langen\s+auftrag$|^(?:continue|"
    r"resume)\s+(?:with\s+)?(?:the\s+|my\s+)?long\s+(?:task|job)$|^long\s+(?:task|"
    r"job)\s+(?:continue|resume)$"
)
LONG_TASK_END = {
    "abbrechen",
    "beenden",
    "aus",
    "ende",
    "anhalten",
    "cancel",
    "quit",
    "end",
    "pause",
}
LONG_TASK_GO_ON = {
    "weiter",
    "mach weiter",
    "weitermachen",
    "fortsetzen",
    "continue",
    "resume",
    "go on",
}
NO_LONG_TASK = re.compile(
    r"^(?:ist|war|von|vom|is|was|of|from|manager|an|am|bis|bei|heisst|bedeutet|means)\b", re.I
)
# "... und bleib dran", "Zieh das durch", "Mach das ganz fertig": without "bis", and only at the end
# of the sentence or alone
_PULL_THROUGH = (
    r"(?:zieh(?:e)?\s+(?:das|es)(?:\s+(?:jetzt|bitte|ganz|einfach|wirklich))*\s+durch|(?:mach|"
    r"bring)(?:e)?\s+(?:das|es|alles)(?:\s+(?:jetzt|bitte|noch|mal))*\s+(?:(?:ganz|komplett|"
    r"wirklich|richtig|vollständig)\s+fertig|zu\s+ende)|"
    r"see\s+(?:it|this)\s+through|finish\s+(?:it|this|everything)\s+(?:completely|"
    r"all\s+the\s+way))"
)
# "Bleib dran", "Gib nicht auf", "Mach weiter, bis alles erledigt ist": means the task that is
# running or has just ended, also without the talk key, and gives it no rights (long_work.py)
_UNTIL_DONE = (
    r"(?:\s+(?:bis|until|till)\s+(?:zum\s+(?:schluss|ende)|the\s+end|(?:es|das|alles|"
    r"alle|du|sie|der|die|den|it|everything|all|you|the)\b.{0,40}?\b(?:fertig|erledigt|"
    r"geschafft|getan|gemacht|klappt|läuft|geht|funktioniert|stimmt|weg|hast|done|"
    r"finished|works?|complete|have\s+it))(?:\s+(?:ist|sind|hast|haben|is|are))?)?"
)
KEEP_AT_IT = re.compile(
    r"^(?:(?:ja|ok|okay|und|also|yes|and)\s+)*(?:bleib(?:e|en\s+sie)?(?:\s+(?:weiter|da|"
    r"daran))*\s+dran|gib(?:\s+(?:ja|bloss))?\s+nicht\s+auf|nicht\s+aufgeben|"
    r"hör(?:e)?\s+nicht\s+auf|lass\s+nicht\s+locker|" + _PULL_THROUGH + r"|"
    rf"(?:mach(?:e)?|arbeite)\s+(?:so\s+lange\s+)?weiter(?=\s+bis)|(?:stay|keep)\s+(?:on|at)\s+it|"
    rf"keep\s+(?:going|working)(?=\s+(?:until|till))|(?:don\s?t|do\s+not)\s+(?:give\s+up|"
    rf"stop(?=\s+(?:until|till))))(?:\s+(?:bitte|please))?{_UNTIL_DONE}(?:\s+(?:bitte|please))?$"
)
_UNTIL_FILLER = frozenset(
    """
        bis until till zum schluss ende the end es das alles alle du sie it everything all you
        wirklich ganz fertig erledigt geschafft getan gemacht klappt läuft geht funktioniert stimmt
        hast done finished work works complete have ist sind haben is are bitte please
        """.split()
)
READ_ALOUD = {"lies vor", "lies das vor", "lies mir das vor", "vorlesen", "les vor", "les das vor"}
READ_ALOUD_PATTERN = re.compile(
    r"^(?:kannst du |bitte |jetzt |mal )*(?:(?:lies|les|lese|lis|liest)(?: (?!\w*(?:zettel|liste|"
    r"notiz(?:en)?)\b)\w+){0,3} vor|(?:(?!\w*(?:zettel|liste|"
    r"notiz(?:en)?)\b)\w+ ){0,2}vor ?lesen)(?: bitte)?$"
)
COSTS = re.compile(
    r"^(?:und )?(?:was|wie ?viel) ha(?:t|ben) (?:mich )?(?:das|es|der auftrag|die aufträge|du|"
    r"ich)(?: (?:alles|alle|bisher|heute|jetzt|eben|gerade|insgesamt|zusammen|mich|uns|so|denn|"
    r"eigentlich|nun|bis|wieder|schon|gestern))* gekostet$"
    r"|^(?:die )?kosten$|^was kostet (?:das|es) (?:mich|bisher|heute|bis jetzt)$|"
    r"^wie teuer war (?:das|es)$"
)
# "Wie viel Kontingent habe ich noch?": the state of the subscription, without asking Claude (that
# would use some of it itself). "Das Limit" alone is often a limit of something else, so only "mein
# Limit"
_QUOTA = r"(?:(?:abo|claude)?\s?(?:kontingent|quota)|(?:abo|usage)\s?limit)"
_QUOTA_MY = rf"(?:{_QUOTA}|limit|nutzung|usage|allowance)"
_QUOTA_LEFT = (
    r"(?:\s+(?:mir|noch|heute|diese|woche|bisher|schon|übrig|frei|da|offen|verbraucht|"
    r"gebraucht|aufgebraucht|weg))*"
)
QUOTA = re.compile(
    rf"^(?:und\s+|and\s+)?(?:wie\s?viel\s+(?:(?:vom|von\s+(?:meinem|dem|"
    rf"deinem))\s+)?(?:{_QUOTA_MY}|abo)\s+(?:(?:habe|hab)\s+ich|haben\s+wir|hast\s+du|ist|bleibt|"
    rf"gibt\s+es){_QUOTA_LEFT}|"
    rf"wie\s?viel\s+(?:habe\s+ich|haben\s+wir|hast\s+du|ist)(?:\s+(?:noch|heute|diese|woche|"
    rf"bisher|schon))*\s+(?:(?:vom|von\s+(?:meinem|dem|deinem))\s+(?:{_QUOTA_MY}|"
    rf"abo){_QUOTA_LEFT}|gebraucht|verbraucht)|"
    rf"wie\s+(?:steht\s+es\s+(?:um|mit)|ist|steht)\s+(?:(?:mein|dein)(?:em)?\s+{_QUOTA_MY}|(?:das|"
    rf"dem)\s+{_QUOTA})|wann\s+(?:erneuert\s+sich|ist|kommt)\s+(?:(?:mein|dein)\s+{_QUOTA_MY}|"
    rf"das\s+{_QUOTA})(?:\s+(?:wieder|neu|zurück|voll|da))*|"
    rf"(?:zeige?\s+(?:mir\s+)?)?(?:(?:mein|das|my|the)\s+)?{_QUOTA}(?:\s?stand|\s+(?:zeigen|"
    rf"anzeigen|status))?|"
    rf"how\s+much\s+(?:of\s+)?(?:(?:my|the|your)\s+)?(?:{_QUOTA_MY}|plan|subscription)\s+(?:is|"
    rf"do\s+(?:i|we|you)\s+have|have\s+(?:i|we|you)|did\s+(?:i|we|you))(?:\s+(?:still|left|"
    rf"remaining|used|use|up|so|far|today|this|week))+|"
    rf"how\s+much\s+have\s+you\s+used(?:\s+(?:today|so\s+far|this\s+week))?|"
    rf"(?:what|how)\s?(?:s|\s+is)\s+(?:(?:my|your)\s+{_QUOTA_MY}|the\s+{_QUOTA})(?:\s+(?:status|"
    rf"now|like))*|when\s+does\s+(?:(?:my|your)\s+{_QUOTA_MY}|the\s+{_QUOTA})\s+(?:reset|renew|"
    rf"refresh))$"
)
WAY = re.compile(
    r"^(?:schalte?|wechsle?|wechsel|stell|geh|gehe)\s+(?:bitte\s+)?(?:auf|zum|zur|zu|"
    r"in)\s+(?:das\s+|die\s+|den\s+)?(abo|obo|abonnement|api|schlüssel|lokal|"
    r"ollama)\b(?!\s+(?:doku|docs|referenz|reference|seite))"
)
# Fable (experimental, only for the user): the recognition also writes "Fabel"; that counts only at
# the end of the sentence
FABLE = re.compile(r"\b(?:fabel|fabl|feibel|faible)$")
MODEL = re.compile(
    r"^(?:nimm|benutze|verwende|wechsle|wechsel|schalte|schalt|geh|gehe|stell|stelle)\s+(?:auf\s+|"
    r"zu\s+|zum\s+)?"
    r"(?:das\s+|den\s+)?(opus|sonnet|haiku|fable)\b|^(?:auf\s+)?(opus|sonnet|haiku|"
    r"fable)(?:\s+(?:wechseln|umschalten|nehmen|benutzen))?$"
)
CHANGE_OVER = re.compile(
    r"\b(?:switch\w*|wechs\w*|umstell\w*|umschalt\w*|schalt\w*|nimm|nehm\w*|benutz\w*|verwend\w*|"
    r"stell\w*|geh\w*|zurück)\b"
)
FILLER_WORDS = re.compile(
    r"\b(?:bitte|mal|doch|jetzt|gerne|gern|kurz|eben|einfach|halt|nochmal|also|please)\b"
)
# Also with a hyphen or as two words: that is how the speech recognition mostly writes it
# ("Schnell-Modus an")
_FAST_MODE = r"(?:den\s+|the\s+)?(?:schnell(?:er|en)?\s?(?:modus|mode)|fast\s?(?:modus|mode))"
FAST = re.compile(
    rf"^(?:{_FAST_MODE}|schnell)\s+(?:wieder\s+)?(an|aus|ein|on|off|einschalten|anschalten|"
    rf"ausschalten|abschalten)$|"
    rf"^(?:schalte?|mache?|stelle?|turn|switch)\s+{_FAST_MODE}\s+(?:wieder\s+)?(an|aus|ein|ab|on|"
    rf"off)$"
)
# "Denk gründlich" / "Denk schnell": only the whole sentence, otherwise it is a task ("Denk
# gründlich nach und mal mir ...")
THINKING = re.compile(
    r"^(?:ab\s+|und\s+|wieder\s+)*(?:denk|denke|denkt|denken|überleg|überlege|"
    r"überlegen)\s+(?:wieder\s+|ab\s+|sofort\s+)*"
    r"(gründlich\w*|genauer|länger|sorgfältig\w*|tiefer|schnell\w*|weniger)(?:\s+nach)?$"
    r"|^(?:ab\s+|wieder\s+)*(gründlich\w*|genauer|länger|sorgfältig\w*|"
    r"schnell\w*)\s+(?:nach)?denken$"
)
# assumed mishearings of the wake word (not measured); without_wake_word knows similar words anyway
WAKE_VARIANTS = {"morph", "morf", "moaf", "mortf"}
# Folder mode and routines: on the raw text, so that names stay whole
_IN_FRONT = r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:bitte\s+|please\s+)?"
FOLDER_OFF = re.compile(
    r"^(?:mach|schalte?)\s+(?:den\s+)?ordner\s?modus\s+(?:wieder\s+)?(?:aus|ab)$|"
    r"^(?:ordner\s?modus|folder\s+mode)\s+(?:aus|beenden|ausschalten|off)$|^(?:beende|"
    r"schalte?)\s+(?:den\s+)?ordner\s?modus(?:\s+aus)?$|^vergiss\s+den\s+ordner$|"
    r"^(?:wieder\s+)?ohne\s+(?:den\s+)?ordner$|^(?:turn\s+off|exit|"
    r"leave)\s+(?:the\s+)?folder\s+mode$"
)
FORGET_FOLDER = re.compile(
    _IN_FRONT
    + r"(?:vergiss|forget)\s+(?:den|meinen|the|my)\s+(?:ordner|folder)\s+(?!(?:nicht|zu|in|im|and|"
    r"und)\b)(?P<n>\S[^,.!?]{1,60}?)\s*[.!?]*$",
    re.I,
)
FOLDER_ON = re.compile(
    _IN_FRONT
    + r"(?:(?:(?:mach|schalte?|turn\s+on|enable)\s+(?:den\s+|the\s+)?)?(?:ordner[\s-]?modus|"
    r"folder\s+mode)\b\s*[:,]?\s*(?:(?:an|ein|on|mit|für|with|for)\b\s*)*(?:(?:dem|den|der|"
    r"the)\s+)?(?:(?:ordner|folder)\s+)?(?P<a>.*?)"
    r"|(?:nimm|nutze?|verwende|benutze?|arbeite|lerne?|"
    r"lies)\s+(?:ab\s+jetzt\s+)?(?:nur\s+)?(?:noch\s+)?(?:mit\s+|aus\s+)?(?:den|"
    r"dem)\s+ordner\s+(?P<b>.+?)(?:\s+ein)?"
    r"|(?:use|learn|read|work\s+with)\s+(?:only\s+)?the\s+folder\s+(?P<c>.+?)|(?:nimm|nutze?|"
    r"lerne?|lies|use|learn|read)\s+(?:nur\s+|only\s+)?(?P<d>diesen\s+ordner|"
    r"this\s+folder)(?:\s+ein)?)\s*[.!?]*$",
    re.I,
)
# After this comes a sentence, no name of a folder
NO_FOLDER_NAME = re.compile(
    r",|^(?:structure|names|on|is|ist|finde)\b|^(?:wieder\s+)?weg$|\b(?:nicht|weiter)\b|\b(?:und|"
    r"and)\s+(?:\w+\s+)?(?:verschieb|schick|benenn|kopier|lösch|zip|send|move|copy|delete|"
    r"rename)\w*",
    re.I,
)
NO_LEARNING = re.compile(
    r"^(?:hause|der|des|einer|eines|of)\b|\bmit\s+mir$|\bist\s+(?:online|neu)\b", re.I
)
_ROUTINE = r"(?:ablauf|workflow|work\s+flow)"
# "Schau mir zu" alone can also mean that Morph is only to watch along (watching.py): Claude
# understands that. Fixed is only what has a name after the colon or the word "Ablauf"
LEARN_ROUTINE = re.compile(
    _IN_FRONT + rf"(?:(?:schau(?:\s+mir)?(?:\s+mal)?(?:\s+jetzt)?\s+zu|sieh\s+mir(?:\s+mal)?\s+zu|"
    rf"guck\s+mir(?:\s+mal)?\s+zu|watch\s+me|watch\s+what\s+i\s+do)(?=\s*:\s*\S)|"
    rf"nimm\s+(?:den\s+|einen\s+)?{_ROUTINE}\s+auf|lerne?\s+(?:mal\s+)?(?:den\s+|"
    rf"einen\s+neuen\s+|einen\s+|diesen\s+)?{_ROUTINE}|neuer\s+{_ROUTINE}|"
    rf"(?:learn|record)\s+(?:the\s+|a\s+new\s+|a\s+|this\s+)?{_ROUTINE}|"
    rf"new\s+{_ROUTINE})\b\s*[:,.]?\s*(?P<rest>.*?)\s*[.!?]*$",
    re.I | re.S,
)
SHOW_ROUTINE = re.compile(
    _IN_FRONT
    + r"(?:pass\s+(?:mal\s+)?auf\s*[,:.!]?\s*)?(?:ich\s+zeige?\s+(?:dir|ihnen)(?:\s+(?:mal|"
    r"jetzt))*\s*,?\s*wie\s+(?:ich|man)|watch\s+how\s+i|(?:i'll|"
    r"let\s+me)\s+show\s+you\s+how\s+(?:i|to))\s+(?P<wie>.+?)\s*[.!?]*$",
    re.I,
)
REMEMBER_ROUTINE = re.compile(
    _IN_FRONT
    + rf"(?:(?:merke?\s+(?:dir\s+)?(?:das|es)(?:\s+(?:so|jetzt|bitte))?|speichere?\s+(?:das|"
    rf"es))\s+als\s+(?:neuen\s+)?{_ROUTINE}|(?:save|remember)\s+(?:that|this|it)\s+as\s+(?:a\s+|"
    rf"the\s+)?{_ROUTINE}(?:\s+called)?)\s*[:,]?\s*(?P<n>.+?)\s*[.!?]*$",
    re.I,
)
DELETE_ROUTINE = re.compile(
    _IN_FRONT + rf"(?:vergiss|lösche?|entferne?|forget|delete|remove)\s+(?:(?:den|the|my|"
    rf"meinen)\s+)?{_ROUTINE}\s+(?!(?:nicht\b|aus\s|file\s+in\b|in\s))(?P<n>.+?)\s*[.!?]*$|"
    + _IN_FRONT
    + rf"(?:den\s+)?{_ROUTINE}\s+(?P<n2>.+?)\s+(?:löschen|entfernen|vergessen)\s*[.!?]*$",
    re.I,
)
RESTORE_ROUTINE = re.compile(
    _IN_FRONT + rf"(?:hole?\s+(?:den\s+)?{_ROUTINE}\s+(?P<n>.+?)\s+zurück|bring\s+back\s+(?:the\s+|"
    rf"my\s+)?{_ROUTINE}\s+(?P<e>.+?))\s*[.!?]*$",
    re.I,
)
DO_ROUTINE = re.compile(
    _IN_FRONT + rf"(?:(?:mache?|starte?|führe?|run|do|execute)\s+)?(?:(?:den|mir\s+den|the|my|"
    rf"meinen)\s+)?(?:gelernten\s+)?{_ROUTINE}\b\s*[:,]?\s*(?P<n>.+?)\s*[.!?]*$",
    re.I,
)
LIST_ROUTINES = re.compile(
    r"^(?:welche\s+(?:abläufe|workflows)\s+gibt\s+es|welche\s+(?:abläufe|workflows)\s+(?:kannst|"
    r"kennst|hast)\s+du(?:\s+(?:gelernt|schon))?|(?:zeig(?:\s+mir)?\s+)?(?:die\s+|deine\s+|"
    r"meine\s+|alle\s+)?(?:gelernten\s+)?abläufe|(?:show|list)(?:\s+me)?\s+(?:my|your|the|"
    r"all)?\s*workflows(?:\s+you(?:\s+have)?\s+learned)?|(?:which|"
    r"what)\s+workflows\s+do\s+you\s+know)$"
)
RECORDING_DONE = {
    "fertig",
    "ich bin fertig",
    "das wars",
    "das war s",
    "das war es",
    "ende",
    "aufnahme beenden",
    "aufnahme fertig",
    "aufnahme ist fertig",
    "fertig gelernt",
    "gelernt",
    "done",
    "i am done",
    "i m done",
    "that s it",
    "thats it",
    "that is it",
    "finished",
    "stop recording",
}
RECORDING_DISCARD = {
    "abbrechen",
    "verwerfen",
    "vergiss es",
    "aufnahme abbrechen",
    "cancel",
    "discard",
    "never mind",
    "nevermind",
}


HABIT = re.compile(
    _IN_FRONT + r"(?:ab\s+(?:jetzt|sofort|heute)\s+(?:machst\s+du\s+)?immer|"
    r"merke?\s+(?:dir\s+)?(?:das\s+)?für\s+immer|gewöhne?\s+dir\s+(?:an|das\s+an)|"
    r"neue\s+gewohnheit|from\s+now\s+on,?\s+always|always\s+remember|"
    r"new\s+habit)\b\s*[:,.]?\s*(?:dass\s+|that\s+)?(?P<n>.{4,}?)\s*$",
    re.I | re.S,
)
DELETE_HABIT = re.compile(
    _IN_FRONT
    + r"(?:vergiss|lösche?|entferne?|forget|delete|remove)\s+(?:die\s+|alle\s+|the\s+|all\s+|"
    r"my\s+)?(?:gewohnheit(?:en)?|habits?)\b\s*(?P<n>.*?)\s*[.!?]*$",
    re.I,
)
LIST_HABITS = re.compile(
    r"^(?:welche\s+gewohnheiten\s+hast\s+du|(?:zeig(?:\s+mir)?\s+)?(?:deine\s+|meine\s+|"
    r"die\s+)?gewohnheiten|was\s+hast\s+du\s+dir\s+(?:angewöhnt|für\s+immer\s+gemerkt)|(?:show|"
    r"list)(?:\s+me)?\s+(?:your|my|the)\s+habits|what\s+habits\s+do\s+you\s+have)$"
)
# "Mach so lange, bis du es findest": the user wants persistent mode for this task without calling
# it that
_GOAL = (
    r"(?:durchläuft|durchlaufen|find\w*|gefunden|schaff\w*|geschafft|klapp\w*|geklappt|"
    r"funktioniert|läuft|lauf\w*|fertig|erledigt|hast|gelöst|stimmt|geht|besteh\w*|works?|"
    r"found|done|finished|solved|succeed\w*|passes|got\s+it|have\s+it|correct)"
)
KEEP_GOING = re.compile(
    rf"\b(?:so\s?lange?|bis)\b[^.!?]{{0,60}}?\bbis\b[^.!?]{{0,60}}?\b{_GOAL}\b|"
    rf"\b(?:so\s?lange?)\b[^.!?]{{0,40}}?\b(?:weiter|probier\w*|versuch\w*|such\w*)\b|"
    rf"\bbis\s+(?:du|sie)\s+(?:es|ihn|sie|das|die|den|alles|alle|etwas|was|"
    rf"eine?n?)\b[^.!?]{{0,50}}?\b{_GOAL}\b|\bbis\s+(?:es|alles|das)\s+(?:wirklich\s+|"
    rf"ganz\s+)?{_GOAL}\b|"
    rf"\bgib\s+(?:ja\s+|bloss\s+|bitte\s+)?nicht\s+auf\b|"
    rf"\bmach\w*\s+(?:\w+\s+){{0,2}}so\s?lange\b[^.!?]{{0,30}}?\bfindest\b|\bbis\s+(?:alle|der|"
    rf"die|das)\s+(?:\w+\s+)?(?:durchläuft|durchlaufen|grün\s+(?:ist|sind))\b|\bbis\s+(?:der|die|"
    rf"das)\s+(?:fehler|bug|problem)\s+(?:weg|behoben|gelöst)\b|\begal\s+was\s+es\s+kostet\b|"
    rf"\b(?:hör|höre)\s+(?:erst|nicht)\s+auf\b|\begal\s+wie\s+(?:lange|oft|viel\s+(?:zeit|"
    rf"versuche|es\s+kostet))\b|\bkoste\s+es\s+was\s+es\s+wolle\b|"
    rf"\bprobier\w*\s+(?:alles(?!\s+aus\b)|es\s+so\s+oft)\b|"
    rf"\b(?:until|till)\s+(?:you|it|everything|all)\b[^.!?]{{0,50}}?\b{_GOAL}\b|\b(?:don\s?t|"
    rf"do\s+not)\s+(?:stop(?!\s+(?:the|my)\b)|give\s+up)\b|\bkeep\s+(?:trying|searching|"
    rf"going(?!\s+straight)|looking(?!\s+at))\b|\bno\s+matter\s+how\s+(?:long|many|much)\b|"
    rf"\bwhatever\s+it\s+takes\b"
)
KEEP_GOING_AT_END = re.compile(
    rf"(?:^|\b(?:und|and|dann|then)\s+)(?:bleib(?:e)?\s+(?:bitte\s+)?(?:da\s+)?dran|(?:stay|"
    rf"keep)\s+(?:on|at)\s+it|{_PULL_THROUGH})(?:\s+(?:bitte|please))?$"
)
NO_KEEP_GOING = re.compile(
    r"^(?:put\s+on|antwort\w*|reply|answer|spiel\w*|play|öffne|open|lies|read|übersetz\w*|"
    r"translate|google|warte|wart|sag|sage|erinner\w*|stell|timer|wait|tell|remind|was|wie|wann|"
    r"warum|wieso|what|how|when|why|erklär\w*|explain)\b"
)


# Dictation or a title: the words are not meant for Morph
ONLY_MENTIONED = re.compile(
    r"^\s*(?:schreib\w*|write|mail|text)\b[^.!?]*?(?::|\bmit dem satz\b|\bdass\b|\bthat\b)|"
    r"\b(?:film|lied|song|video)\s+(?:heisst|namens|called)\b|\bsong\s+(?:don|never|keep)|"
    r"\b(?:satz|text|titel|sentence|line)\s+(?:gib|hör|don|keep|never)\b|\bis\s+the\s+title\b",
    re.I,
)


# Here Morph only waits ("Lass das Video laufen, bis es fertig ist") or something else is counted
# ("egal wie lange der Flug dauert")
ONLY_WAITING = re.compile(
    r"\b(?:warte|wart|wait|lass(?! nicht)|let)\b.*\b(?:bis|until|till)\b|\begal wie (?:lange|oft|"
    r"viel) (?!es\b|du\b|sie\b|das\b|zeit\b|versuche\b)"
)


def wants_to_keep_going(text: str) -> bool:
    """Does the user demand in their own words that Morph does not stop until it is done?

    "Warte, bis der Download fertig ist" does not.
    """
    # after this comes something dictated or a title, that is not meant for Morph
    text = re.split(r"[:\"„«“]", text, maxsplit=1)[0]
    said = norm(re.sub(r"'", " ", text))
    return (
        bool(
            KEEP_GOING.search(said)
            or KEEP_GOING_AT_END.search(norm(re.sub(r"[,;.]\s", " und ", text)))
        )
        and not ONLY_WAITING.search(said)
        and not NO_KEEP_GOING.match(said)
        and not ONLY_MENTIONED.search(text)
    )


def folder_or_routine(text: str, said: str) -> Command | None:
    """Folder mode and routines. said: norm(text)."""
    if FOLDER_OFF.match(said):
        return Command("ordner", text, ("aus", ""))
    if match := FORGET_FOLDER.match(text):  # afterwards Morph asks again before it reads the folder
        return Command("ordner", text, ("vergiss", match["n"].strip("\"'«» ")))
    if (
        (match := FOLDER_ON.match(text))
        and not NO_FOLDER_NAME.search(next((group for group in match.groups() if group), ""))
        and (
            match["a"] is not None
            or not re.search(
                r"^(?:auf|raus|auswendig)\b|\b(?:und|and|als|zum|for)\b",
                match["b"] or match["c"] or "",
                re.I,
            )
        )
    ):
        name = next((group for group in match.groups() if group), "").strip().strip("\"'«»")
        return Command(
            "ordner",
            text,
            (
                "an",
                ""
                if norm(name)
                in (
                    "diesen",
                    "diesen ordner",
                    "this",
                    "this folder",
                    "hier",
                    "diesem ordner",
                    "diesem",
                )
                else name,
            )
            if name
            else ("stand", ""),
        )
    if LIST_ROUTINES.match(said):
        return Command("ablauf", text, ("liste", "", ""))
    if LIST_HABITS.match(said):
        return Command("gewohnheit", text, ("liste", ""))
    if match := DELETE_HABIT.match(text):
        return Command(
            "gewohnheit",
            text,
            (
                "weg",
                match["n"].strip("\"'«»: ")
                or ("alle" if re.search(r"gewohnheiten|habits", said) else ""),
            ),
        )
    if (match := HABIT.match(text)) and not re.search(
        r",\s*(?:put|write|add|send|schreib|setz|schick)\b", match["n"], re.I
    ):
        return Command("gewohnheit", text, ("dazu", match["n"].strip()))
    for pattern, what in (
        (DELETE_ROUTINE, "weg"),
        (RESTORE_ROUTINE, "zurueck"),
        (REMEMBER_ROUTINE, "merken"),
    ):
        if match := pattern.match(text):
            return Command(
                "ablauf",
                text,
                (what, next(group for group in match.groups() if group).strip("\"'«» "), ""),
            )
    if match := SHOW_ROUTINE.match(text):
        return Command(
            "ablauf",
            text,
            ("lernen", re.sub(r"\s+(?:mache|macht|tue|do)$", "", match["wie"].strip("\"'«» ")), ""),
        )
    if (match := LEARN_ROUTINE.match(text)) and not NO_LEARNING.search(match["rest"]):
        rest = match["rest"].strip("\"'«» ")
        # explained right away: nothing to be shown
        if explained := re.match(r"(?P<n>[^:.]{2,60})[:.]\s+(?P<wie>.{15,})$", rest, re.S):
            return Command(
                "ablauf", text, ("erklaeren", explained["n"].strip(), explained["wie"].strip())
            )
        return Command("ablauf", text, ("lernen", rest, ""))
    if match := DO_ROUTINE.match(text):
        return Command(
            "ablauf",
            text,
            ("machen", re.sub(r"\s+(?:aus|ab)$", "", match["n"].strip("\"'«» ")), ""),
        )
    return None


# Always listening, without the talk key: "Hör immer zu" and everything else people say for it
_KEY = (
    r"(?:die\s+|eine\s+|der\s+|the\s+|a\s+)?(?:sprech\s?)?(?:taste|knopf|key|button|"
    r"push\s+to\s+talk(?:\s+key)?)"
)
_ALWAYS = r"(?:immer|dauernd|dauerhaft|ständig|permanent|durchgehend|die\s+ganze\s+zeit)"
_LISTENING_MODE = (
    rf"(?:den\s+|das\s+|the\s+)?(?:(?:{_ALWAYS}|dauer)\s?(?:zuhören|zuhör|hören|"
    rf"hör)(?:\s?(?:modus|mode))?|(?:freihand|freisprech|hands?\s?free|always\s+on|"
    rf"always\s+listening|always\s+listen)\s?(?:modus|mode)?)"
)
ALWAYS_LISTEN_ON = re.compile(
    rf"^(?:(?:schalte?|mach|mache|stell|stelle|aktivier\w*|turn|switch|enable|start)\s+(?:on\s+|"
    rf"an\s+)?)?{_LISTENING_MODE}(?:\s+(?:an|ein|on|einschalten|anschalten|aktivieren))?$|"
    rf"^(?:hör|höre|hoer)\s+(?:mir\s+)?(?:auch\s+)?(?:{_ALWAYS}\s+)?(?:zu\s+)"
    rf"?ohne\s+(?:dass\s+ich\s+)?{_KEY}(?:\s+(?:zu|halte|halten|drücke|drücken|muss|zuhalten|"
    rf"zudrücken))*$|^(?:hör|höre|hoer)\s+(?:mir\s+)?{_ALWAYS}\s+zu(?:\s+ohne\s+.*{_KEY}.*)?$|"
    rf"^(?:zuhören\s+|hören\s+)?ohne\s+{_KEY}(?:\s+zuhören)?$|^ich\s+(?:will|möchte|"
    rf"mag)\s+{_KEY}\s+nicht\s+(?:mehr\s+)?(?:immer\s+)?(?:halten|drücken)(?:\s+müssen)?$|"
    rf"^listen\s+(?:all\s+the\s+time\s+|always\s+)?without\s+(?:holding\s+|pressing\s+)?{_KEY}$|"
    rf"^i\s+don\s?t\s+want\s+to\s+(?:hold|press)\s+{_KEY}(?:\s+(?:all\s+the\s+time|anymore))?$"
)
ALWAYS_LISTEN_OFF = re.compile(
    rf"^(?:(?:schalte?|mach|mache|deaktivier\w*|turn|switch|disable|"
    rf"stop)\s+(?:off\s+)?)?{_LISTENING_MODE}\s+(?:wieder\s+)?(?:aus|ab|off|ausschalten)$|"
    rf"^(?:turn\s+off|disable|stop|deaktivier\w*)\s+{_LISTENING_MODE}$|^(?:hör|"
    rf"höre)\s+(?:wieder\s+)?nur\s+(?:noch\s+)?mit\s+{_KEY}(?:\s+zu)?$|"
    rf"^wieder\s+(?:nur\s+)?mit\s+{_KEY}$|"
    rf"^(?:stopp?|beende|lass|hör\s+(?:bitte\s+)?auf(?:\s+mit)?)\s+(?:(?:den|das|dem|die|mir|"
    rf"mich)\s+)*{_ALWAYS}\s+(?:zu\s?zuhören|zuzuhören|zu\s?hören)$|"
    r"^(?:stop|quit)\s+(?:always\s+listening|listening\s+(?:all\s+the\s+time|always|"
    r"to\s+everything))$|^(?:don\s?t|do\s+not)\s+(?:always\s+listen|listen\s+(?:all\s+the\s+time|"
    r"always))(?:\s+any\s?more)?$"
)
# "Persistent-Modus an": every task runs until it is done. With the mishearings of the speech
# recognition
_PERSISTENT_MODE = (
    r"(?:den\s+|the\s+)?(?:persist\w*|persisten\w*|persister\w*|persistence|"
    r"hartnäckig\w*|dranbleib\w*|bleib\s+dran)\s?(?:modus|mode|modi|mod|mood|moods)"
)
PERSISTENT = re.compile(
    rf"^(?:(?:(?P<da>deaktivier\w*|disable|stop\s+using|stop|end|beende)|aktivier\w*|enable|"
    rf"start)\s+|(?:mach|mache|schalt|schalte|stell|stelle|turn|switch)\s+(?:(?P<v>on|off|an|ein|"
    rf"aus)\s+)?)?{_PERSISTENT_MODE}(?:\s+(?:wieder\s+)?(?P<w>an|ein|aus|ab|on|off|einschalten|"
    rf"anschalten|ausschalten|aktivieren|deaktivieren|beenden))?$|"
    rf"^kein(?:en)?\s+(?P<d>{_PERSISTENT_MODE})\s+mehr$"
)
# "Bleib immer dran, bis es erledigt ist": that is what the switch in the window is called. Without
# "immer" it counts only for this task (KEEP_AT_IT)
ALWAYS_KEEP_AT_IT = re.compile(
    r"^(?:(?:bleib|bleibe|bleiben\s+sie)\s+(?:ab\s+(?:jetzt\s+)?)?immer\s+dran|"
    r"immer\s+dranbleiben)(?:\s+bis\s+(?:es|alles|du)\s+(?:erledigt|fertig)\s+(?:ist|bist))?$|"
    r"^always\s+(?:keep\s+(?:at\s+it|going)|stay\s+on\s+it)(?:\s+until\s+(?:it|you|"
    r"everything)\s?(?:s|re|is|are)\s+(?:done|finished))?$"
)
# "Prüf dich": the self-test (self_test.py). Only if Morph itself is meant: "Prüf das" and "Zeig
# mir den Prüfbericht" go to Claude
_SELF_TEST = r"(?:selbst\s?(?:test|check)|selbst\s?prüfung|self\s?(?:test|check))"
CHECK_YOURSELF = re.compile(
    rf"^(?:(?:über)?(?:prüf|prüfe|prüft|prüfen)|teste?|checke?|"
    rf"kontrolliere?)\s+dich(?:\s+(?:selbst|selber|einmal|jetzt|ganz|komplett|durch))*$|^(?:check|"
    rf"test)\s+yourself(?:\s+now)?$|"
    rf"^(?:(?:mach|mache|start|starte|run|do)\s+(?:(?:einen|den|deinen|a|the|"
    rf"your)\s+)?)?{_SELF_TEST}(?:\s+(?:starten|machen))?$"
)
# "Mach die Tafel hell", "Dunkles Aussehen", "Nimm die alte Tafel": what the stage looks like
# ([buehne] aussehen). Only with board, look, design or "dich": "Dunkelmodus an" alone rather means
# Windows and goes to Claude
_LOOK = (
    r"(?P<{0}>hell(?:e[ns]?|er)?|weiss(?:e[ns]?)?|dunkel|dunkle[ns]?|dunkler|schwarze?[ns]?|"
    r"klassisch(?:e[ns]?)?|alte[ns]?|bisherige[ns]?|neue[ns]?|light|bright|white|dark|black|"
    r"classic|old|new)"
)
_LOOK_THING = r"(?:tafeln?|whiteboard|board|aussehen|design|look|farben|colou?rs?)"
LOOK = re.compile(
    r"^(?:(?:mach|mache|stell|stelle|schalt|schalte|färb|färbe|make|turn|set)\s+)(?:(?:die|das|"
    r"dein|deine[ns]?|the|your)\s+)?(?:"
    + _LOOK_THING
    + r"|dich|yourself)\s+(?:wieder\s+|auf\s+|to\s+|again\s+)*"
    + _LOOK.format("a")
    + r"(?:\s+(?:um|again))?$|"
    r"^(?:(?:nimm|nehme|benutze?|zeige?|gib|wechsle?|wechsel|schalte?|stell|stelle|ich\s+(?:will|"
    r"möchte|hätte\s+gern)|use|show|switch|change|go|give)\s+)?(?:(?:mir|me|wieder|back|auf|zu|"
    r"zur|to)\s+)*(?:(?:die|das|dein|deine[ns]?|eine?|the|your|a)\s+)?"
    + _LOOK.format("b")
    + r"\s+"
    + _LOOK_THING
    + r"(?:\s+(?:wieder|um|an|bitte|haben|again|please))*$|"
    r"^(?:die\s+)?tafel\s+(?:wieder\s+)?(?:(?P<c>hell|dunkel|klassisch)|"
    r"(?P<frueher>wie\s+(?:früher|vorher|bisher)))$"
)


_OPUS_55 = re.compile(
    r"\b(?:5\s?5|55|fünf\s+(?:punkt\s+|komma\s+)?fünf|five\s+(?:point\s+)?five)\b"
)
_OPUS_56 = re.compile(
    r"\b(?:5\s?6|56|fünf\s+(?:punkt\s+|komma\s+)?sechs|five\s+(?:point\s+)?six)\b"
)


def exact_model(said: str, name: str) -> str:
    """ "Nimm Opus" means the newest one (core.settings_changes), "Nimm Opus 5.5" and "Nimm Opus
    5.6" exactly that one. said: norm(text).
    """
    return (
        name
        if name != "opus"
        else "opus56"
        if _OPUS_56.search(said)
        else "opus55"
        if _OPUS_55.search(said)
        else name
    )


# "Kannst du die Tafel auf Weiss wechseln?", "Macht die Tafel hell einfach", "Ich hätte die Tafel
# lieber dunkel": every word belongs to this request, otherwise it is none. One board, one colour,
# one word for changing; "wesseln" is a mishearing
_LOOK_TARGET = re.compile(r"^(?:tafel|whiteboard|board|aussehen|design|look)$")
_LOOK_COLOUR = re.compile(
    r"^(?:hell(?:e[ns]?)?|weiss(?:e[ns]?)?|dunkel|dunkle[ns]?|schwarz(?:e[ns]?)?|"
    r"klassisch(?:e[ns]?)?|light|white|dark|black|classic)$"
)
_LOOK_ACTION = re.compile(
    r"^(?:mach(?:e|en|t|st)?|wec?h?s(?:s|e)?ln?|wechsel[nt]?|wess?eln|umstellen|stell(?:e|en)?|"
    r"umschalten|schalt(?:e|en)?|ändern?|färben?|lieber|hätte|möchte|will|haben|"
    r"make|change|switch|turn|set|want|like|prefer|have)$"
)
_LOOK_FILLER = frozenset(
    """
        kannst könntest würdest du sie ich mir uns die das den dein deine auf in zu bitte mal doch
        einfach jetzt gerne gern wieder ganz lieber um eher hey ja und can could would you i me
        please the your a to into just now again back rather d
        """.split()
)


def _look_paraphrased(said: str) -> str:
    """The one colour in a request like this, otherwise empty."""
    words = said.split()
    colours, targets, actions = (
        [word for word in words if pattern.match(word)]
        for pattern in (_LOOK_COLOUR, _LOOK_TARGET, _LOOK_ACTION)
    )
    is_whole = len(words) <= 11 and all(
        word in _LOOK_FILLER
        or any(pattern.match(word) for pattern in (_LOOK_COLOUR, _LOOK_TARGET, _LOOK_ACTION))
        for word in words
    )
    return colours[0] if is_whole and len(colours) == 1 and len(targets) == 1 and actions else ""


def look_in(said: str) -> str | None:
    """ "dunkel", "hell" or "klassisch"; None if it is no such sentence.

    "alt" is the board with handwriting, "neu" the default. said: norm(text).
    """
    said = said.replace("ß", "ss")  # that is how the recognition writes it
    match = LOOK.match(said)
    wanted = (
        _look_paraphrased(said)
        if not match
        else "alt"
        if match["frueher"]
        else match["a"] or match["b"] or match["c"]
    )
    if not wanted:
        return None
    return (
        "hell"
        if wanted.startswith(("hell", "weiss", "light", "bright", "white"))
        else "klassisch"
        if wanted.startswith(("klass", "alt", "bisher", "classic", "old"))
        else "dunkel"
    )


# "Mach dich grösser", "Grössere Schrift": how large the figure and the writing are ([buehne] figur,
# schrift). "Mach die Schrift grösser" can also mean the document in front: Claude decides that
_A_BIT_LARGER = (
    r"(?:(?:noch|wieder|etwas|viel|ein\s+(?:bisschen|wenig|stück)|bisschen|"
    r"a\s+(?:little\s+)?bit|a\s+little|a\s+lot|much|even)\s+)*"
)
_LARGE = (
    r"(?P<{0}>grösser|größer|groesser|bigger|larger|kleiner|smaller|riesig|huge|"
    r"ganz\s+gross|"
    r"gross|groß|big|large|klein|small|tiny|normal(?:\s+gross|\s+size)?)"
)
FIGURE_SIZE = re.compile(
    rf"^(?:(?:mach|mache|make)\s+(?:dich|yourself|(?:die|the|deine|your)\s+(?:figur|"
    rf"figure))\s+(?:wieder\s+)?{_A_BIT_LARGER}{_LARGE.format('a')}|(?:kannst|"
    rf"könntest)\s+du\s+dich\s+{_A_BIT_LARGER}{_LARGE.format('b')}\s+machen|"
    rf"(?:werde?|get|be|sei)\s+{_A_BIT_LARGER}{_LARGE.format('c')}|"
    rf"(?:die\s+)?figur\s+{_A_BIT_LARGER}{_LARGE.format('d')}|(?:du\s+bist|you\s+are|"
    rf"you\s+re)\s+(?:mir\s+)?(?:viel\s+|etwas\s+|much\s+|way\s+)?(?:zu|too)\s+(?P<zu>klein|gross|"
    rf"groß|small|big|large)(?:\s+for\s+me)?)$"
)
WRITING_SIZE = re.compile(
    rf"^(?:(?:(?:mach|mache|make|stell|stelle)\s+)?(?:deine|your)\s+(?:schrift(?:grösse|größe)?|"
    rf"text|font)\s+(?:auf\s+|to\s+)?{_A_BIT_LARGER}{_LARGE.format('a')}|(?:(?:nimm|benutze?|use|"
    rf"ich\s+(?:möchte|will|brauche)|i\s+(?:want|need))\s+)?(?:(?:eine?|a)\s+)?{_A_BIT_LARGER}"
    r"(?P<b>grössere|größere|kleinere|sehr\s+gross[e]?|sehr\s+große|grosse|große|normale|normal|"
    r"bigger|larger|smaller|very\s+large|very\s+big|large|big)\s+(?:schrift(?:grösse|größe)?|"
    r"text(?:\s+size)?|font(?:\s+size)?))$"
)


def size_in(said: str) -> tuple[str, str] | None:
    """("figur" or "schrift", "groesser", "kleiner" or the level as a number); None if it is no such
    sentence. said: norm(text).
    """
    for what, pattern, very in (("figur", FIGURE_SIZE, "1.5"), ("schrift", WRITING_SIZE, "1.3")):
        if not (match := pattern.match(said)):
            continue
        if too := match.groupdict().get("zu"):
            return what, "groesser" if too in ("klein", "small") else "kleiner"
        size = " ".join(
            next(value for group, value in match.groupdict().items() if value and group != "zu")
            .replace("ß", "ss")
            .replace("groess", "gröss")
            .split()
        )
        if size.startswith(("grösser", "bigger", "larger")):
            return what, "groesser"
        if size.startswith(("kleiner", "smaller")):
            return what, "kleiner"
        return what, "1.0" if size.startswith("normal") else very if size.startswith(
            ("sehr", "very", "riesig", "huge", "ganz")
        ) else ("0.8" if what == "figur" else "1.0") if size in (
            "klein",
            "small",
            "tiny",
        ) else "1.25" if what == "figur" else "1.15"
    return None


CHECK_REPORT = re.compile(
    r"^(?:zeig|zeige|öffne)\s+(?:mir\s+)?deinen\s+prüf\s?bericht$|^(?:show|"
    r"open)\s+(?:me\s+)?your\s+(?:check|self\s?(?:test|check))\s+report$"
)
MEMORY = re.compile(
    r"^(?:wie\s*viel|wieviel)\s+(?:arbeits)?speicher\s+(?:ist\s+(?:noch\s+)?frei|"
    r"hast\s+du(?:\s+noch)?(?:\s+frei)?|hat\s+(?:er|es)|brauchst\s+du|habe\s+ich\s+noch|bleibt)$|"
    r"^speicher(?:stand|\s+anzeigen)$|"
    r"^(?:wie\s*viel|wieviel)\s+(?:ram|vram)\s+(?:ist\s+(?:noch\s+)?frei|brauchst\s+du)$|"
    r"^how\s+much\s+(?:memory|ram|vram)\s+(?:is\s+(?:still\s+)?(?:free|left)|do\s+you\s+(?:use|"
    r"need))$"
)
# "Warum ist der Speicher voll?", "What is using my RAM?": who uses it, without Claude
# (memory_watch.py). If the disk is meant, it is in the sentence
_RAM = (
    r"(?:(?:der|den|dein|mein|meinen|the|my|your|the\s+pc\s?s)\s+)?(?:arbeits\s?speicher|"
    r"speicher|ram|memory)"
)
MEMORY_WHY = re.compile(
    rf"^(?:warum|wieso|weshalb|why)\s+(?:ist|is|wird)\s+{_RAM}\s+(?:(?:so|fast|schon\s+wieder|"
    rf"immer|almost|nearly|always|getting)\s+)*(?:voll|knapp|full|low)$|^(?:warum|wieso|weshalb|"
    rf"why)\s+(?:ist|is)\s+(?:(?:so|fast|almost)\s+)*(?:wenig|little)\s+{_RAM}\s+(?:frei|free|"
    rf"left)$|"
    rf"^(?:was|wer|welche[sr]?\s+programme?|what|which\s+programs?|who)\s+(?:braucht|brauchen|"
    rf"belegt|belegen|frisst|fressen|verbraucht|verbrauchen|(?:is|s)\s+(?:using|eating|taking)|"
    rf"are\s+using|uses?|is\s+eating|is\s+taking|takes?|eats?)\s+(?:(?:(?:so|zu|gerade|denn|"
    rf"da)\s+)*(?:viel|am\s+meisten|den\s+ganzen|meinen\s+ganzen)\s+|"
    rf"(?:up\s+)?(?:all\s+(?:of\s+)?|the\s+most\s+|most\s+of\s+|so\s+much\s+)?)?{_RAM}$"
)
# "Tafel unten rechts", "Schieb die Tafel nach links", "Tafel kleiner", "Tafel wo Platz ist":
# without Claude, also while Morph is explaining
_BOARD = r"(?:tafeln?|whiteboard|board|zeichnung|skizze|drawing|blackboard)"
_VERTICAL, _HORIZONTAL = (
    {
        "oben": "oben",
        "unten": "unten",
        "unte": "unten",
        "top": "oben",
        "upper": "oben",
        "bottom": "unten",
        "lower": "unten",
    },
    {"links": "links", "rechts": "rechts", "left": "links", "right": "rechts"},
)
_PLACE = (
    rf"(?P<ort>(?:(?:{'|'.join([*_VERTICAL, *_HORIZONTAL])}|mitte|center|centre|"
    rf"middle)\s*){{1,2}})"
)
BOARD_PLACE = re.compile(
    rf"^(?:kannst\s+du\s+)?(?:(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|"
    rf"stelle|leg|lege|mach|tu|zeig|zeichne|häng|move|put|push|place|shift|show)\s+)?(?:(?:die|"
    rf"das|the|deine|your)\s+)?{_BOARD}\s+"
    rf"(?:(?:soll|muss|weiter|bitte|ganz|nach|to|in|an|auf|at|on|the|die|der|dem|den|ecke|corner|"
    rf"rand|bildschirmrand|seite|side|unten\s+in|oben\s+in)\s+)*{_PLACE}\s*(?:(?:hin|in|der|ecke|"
    rf"corner|side|seite|rand|vom|of|the|bildschirm|screen|am|on|schieben|verschieben|stellen|"
    rf"setzen|legen)\s*)*$"
)
BOARD_SIZE = re.compile(
    rf"^(?:(?:mach|make|zeig)\s+)?(?:(?:die|das|the)\s+)?{_BOARD}\s+(?:(?:etwas|viel|noch|"
    rf"ein\s+bisschen|bisschen|a\s+bit|a\s+little|much|even)\s+)*(?P<mass>kleiner|grösser|größer|"
    rf"groesser|smaller|bigger|larger)$"
)
# What people say when a board is there without calling it that: "Mach das grösser", "Nutz den
# ganzen Bildschirm", "Schieb das in die Mitte", "Wieder wie vorher". If none is there, it is an
# ordinary sentence (core.listening_modes.means_board): "Mach das grösser" then means something in
# the program
_THIS = (
    r"(?:(?:das|es|sie|die|dies(?:es)?|ihn|it|this|that)(?:\s+(?:ding|ganze|thing))?|"
    r"(?:(?:die|das|den|der|diese|dieses|the|this|that|your)\s+)?(?:tafeln?|whiteboard|board|"
    r"zeichnung|skizze|erklärung|drawing|sketch|(?:3\s?d\s?)?mod(?:ell|el)|diagramm?|grafik|"
    r"picture))"
)
_CAN_IT = r"(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?|(?:can|could|would)\s+you\s+)?"
_A_BIT = (
    r"(?:(?:noch|wieder|etwas|viel|ein\s+(?:bisschen|wenig|stück)|bisschen|"
    r"a\s+(?:little\s+)?bit|a\s+little|a\s+lot|much|even)\s+)*"
)
_SIZE_WORD = r"(?:kleiner|grösser|größer|groesser|smaller|bigger|larger)"
THIS_SIZE = re.compile(
    rf"^(?:{_CAN_IT}(?:mach|mache|zeig|zeige|zieh|ziehe|make|"
    rf"show)\s+(?:mir\s+)?{_THIS}\s+{_A_BIT}{_SIZE_WORD}|(?:kannst|"
    rf"könntest)\s+du\s+(?:mir\s+)?{_THIS}\s+{_A_BIT}{_SIZE_WORD}\s+(?:machen|zeigen|ziehen)|"
    rf"(?:(?:und|and)\s+)?{_A_BIT}{_SIZE_WORD}|(?:geht|ginge)\s+(?:das|"
    rf"es)\s+(?:auch\s+)?{_A_BIT}{_SIZE_WORD}|{_THIS}\s+(?:soll|muss|should\s+be|"
    rf"darf)\s+{_A_BIT}{_SIZE_WORD}(?:\s+(?:sein|werden))?)$"
)
ENLARGE_THIS = re.compile(
    rf"^(?:{_CAN_IT}(?:vergrösser|vergrößer|vergroesser|verkleiner)e?\s+{_THIS}(?:\s+(?:etwas|"
    rf"noch|wieder|ein\s+(?:bisschen|wenig)))?|(?:kannst|"
    rf"könntest)\s+du\s+{_THIS}\s+{_A_BIT}(?:vergrössern|vergrößern|verkleinern)|"
    rf"{_CAN_IT}(?:enlarge|shrink)\s+{_THIS})$"
)
# "Das ist mir zu klein"
THIS_TOO = re.compile(
    rf"^(?:(?:{_THIS}\s+(?:ist|is)|that\s?s|it\s?s)\s+(?:mir\s+)?)?(?:viel\s+|etwas\s+|"
    rf"ein\s+bisschen\s+|much\s+|way\s+|a\s+bit\s+)?(?:zu|too)\s+(?P<zu>klein|gross|groß|small|"
    rf"big|large)(?:\s+for\s+me)?$"
)
# "Ich kann das kaum lesen, mach das grösser"
PREAMBLE = re.compile(
    rf"^(?:{_THIS}\s+(?:ist|is)\s+(?:mir\s+)?(?:viel\s+|etwas\s+|much\s+|way\s+)?(?:zu|"
    rf"too)\s+(?:klein|gross|groß|small|big|large)|(?:ich\s+(?:kann|seh|sehe)|i\s+(?:can\s?t|"
    rf"cannot))\s+(?:das|es|this|that|it)?\s*(?:nicht|kaum)?\s*(?:lesen|sehen|erkennen|read|"
    rf"see)?)\s+(?=(?:mach|mache|zeig|zeige|make|show|nutz|nutze|use|schieb|schiebe|move)\b)"
)
_WHOLE = (
    r"(?:den\s+|the\s+|my\s+|meinen\s+)?(?:ganze[nr]?|gesamte[nr]?|komplette[nr]?|"
    r"volle[nr]?|"
    r"whole|entire|full)\s+(?:bildschirm|schirm|monitor|screen|display)"
)
_FULL = (
    r"(?:(?:im|in|als|auf|auf\s+den|in\s+den|to|in|into|go)\s+)?(?:vollbild(?:modus)?|"
    r"full\s?screen(?:\s+mode)?)"
)
THIS_WHOLE = re.compile(
    rf"^(?:{_CAN_IT}(?:nutze?|benutze?|nimm|verwende?|fülle?|brauche?|use|take|"
    rf"fill)\s+(?:dafür\s+|dazu\s+)?{_WHOLE}(?:\s+(?:dafür|dazu|aus|damit|for\s+(?:it|this|"
    rf"that)))?|(?:kannst|könntest)\s+du\s+(?:dafür\s+)?{_WHOLE}\s+(?:dafür\s+)?(?:nutzen|"
    rf"benutzen|nehmen|verwenden|füllen)|"
    rf"{_CAN_IT}(?:mach|mache|zeig|zeige|stell|stelle|zieh|make|show|"
    rf"put)\s+(?:mir\s+)?{_THIS}\s+(?:(?:auf|über|on|across|to)\s+{_WHOLE}|{_FULL}|"
    rf"bildschirmfüllend|so\s+gross\s+(?:wie\s+(?:möglich|es\s+geht)|es\s+geht)|as\s+(?:big|"
    rf"large)\s+as\s+possible|ganz\s+gross)|"
    rf"(?:kannst|könntest)\s+du\s+{_THIS}\s+(?:(?:auf|über)\s+{_WHOLE}|{_FULL}|"
    rf"ganz\s+gross)\s+(?:machen|zeigen|stellen|ziehen)|{_THIS}\s+(?:(?:auf|über|on)\s+{_WHOLE}|"
    rf"{_FULL}))$"
)
_TO_THE_MIDDLE = (
    r"(?:in\s+die|auf\s+die|to\s+the|in\s+the|into\s+the|to|in)\s+(?:mitte|center|"
    r"centre|middle)(?:\s+(?:vom|des|of\s+the)\s+(?:bildschirms?|screen))?"
)
THIS_MIDDLE = re.compile(
    rf"^(?:{_CAN_IT}(?:zentriere?|center|centre)\s+{_THIS}|(?:kannst|"
    rf"könntest)\s+du\s+{_THIS}\s+(?:zentrieren|{_TO_THE_MIDDLE}\s+(?:schieben|setzen|stellen|"
    rf"rücken|legen|machen|tun|holen))|"
    rf"{_CAN_IT}(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|rück|"
    rf"rücke|leg|lege|mach|mache|tu|hol|hole|move|put|push|place|shift|"
    rf"bring)\s+{_THIS}\s+(?:wieder\s+|back\s+)?{_TO_THE_MIDDLE}|"
    rf"(?:{_THIS}\s+)?(?:wieder\s+)?{_TO_THE_MIDDLE}(?:\s+(?:damit|bitte))?)$"
)
THIS_PLACE = re.compile(
    rf"^{_CAN_IT}(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|rück|"
    rf"rücke|leg|lege|move|put|push|place|shift)\s+(?:das|es|sie|it|this|that)\s+(?:(?:weiter|"
    rf"etwas|ganz|nach|to|in|an|auf|at|on|the|die|der|den|ecke|corner|rand|seite|side)\s+)*"
    rf"{_PLACE}\s*(?:(?:hin|in|der|ecke|corner|side|seite|rand|vom|of|the|bildschirm|screen|"
    rf"schieben|verschieben|stellen|setzen|legen)\s*)*$"
)
THIS_BEFORE = re.compile(
    rf"^(?:{_CAN_IT}(?:mach|mache|stell|stelle|setz|setze|schieb|schiebe|leg|lege|put|make|set|"
    rf"move)\s+{_THIS}\s+)?(?:(?:wieder|zurück|back|again)\s+)*(?:(?:so\s+)?wie\s+(?:(?:es|sie|"
    rf"das)\s+)?(?:vorher|zuvor|davor|(?<=wieder\swie\s)(?:vorhin|eben))(?:\s+war)?|"
    rf"(?:to\s+)?(?:how|(?:the\s+)?way)\s+(?:it|that)\s+was(?:\s+before)?|"
    rf"like\s+(?:it\s+was\s+)?before|as\s+(?:it\s+was\s+)?before)(?:\s+(?:machen|stellen))?$|"
    rf"^(?:die\s+)?tafel\s+(?:wieder\s+)?wie\s+(?:vorher|vorhin|zuvor)$"
)
BOARD_FREE = re.compile(
    rf"^(?:(?:die|das|the)\s+)?{_BOARD}\s+(?:wieder\s+)?(?:wo\s+(?:es\s+)?platz\s+(?:ist|hat)|"
    rf"automatisch|normal(?:\s+gross|\s+size)?|wo\s+du\s+willst|irgendwo|"
    rf"wherever\s+there\s+is\s+(?:room|space)|automatic|anywhere)$"
)


# If a three-dimensional model is on the board: turn it, cut it open, take it apart, look at it from
# above, without Claude. Without a model it is an ordinary task
_IT = (
    r"(?:(?:mir\s+)?(?:es|das|die|den|ihn|sie|it|this|that)(?:\s+(?:modell|model|ganze|ding|"
    r"thing|teile))?|the\s+(?:model|thing))"
)
_STILL = (
    r"(?:\s+(?:bitte|mal|einmal|nochmals|noch\s+(?:mal|einmal)|wieder|jetzt|again|please|"
    r"now|"
    r"for\s+me))*"
)
_SIDES = {
    "oben": "oben",
    "above": "oben",
    "top": "oben",
    "unten": "unten",
    "below": "unten",
    "vorne": "vorne",
    "vorn": "vorne",
    "front": "vorne",
    "hinten": "hinten",
    "behind": "hinten",
    "back": "hinten",
    "links": "links",
    "left": "links",
    "rechts": "rechts",
    "right": "rechts",
    "seite": "rechts",
    "side": "rechts",
    "schräg": "schraeg",
}
_YOU = r"(?:kannst|könntest)\s+du"
MODEL_SPACE = (
    (
        "drehe",
        re.compile(
            rf"^(?:(?:dreh|drehe|rotier|rotiere|rotate|spin|turn)\s+{_IT}{_STILL}(?:\s+(?:um|"
            rf"herum|rum|weiter|im\s+kreis|um\s+die\s+eigene\s+achse|around|round))?{_STILL}|"
            rf"(?:lass|let)\s+{_IT}(?:\s+sich)?\s+(?:drehen|spin|rotate)|"
            rf"{_YOU}\s+{_IT}{_STILL}\s+drehen|(?:das\s+)?modell\s+drehen|(?:(?:zeig|"
            rf"zeige)\s+(?:{_IT}\s+)?)?von\s+allen\s+seiten|show\s+me\s+all\s+sides)$"
        ),
    ),
    (
        "schneide",
        re.compile(
            rf"^(?:(?:schneid|schneide|schnied)\s+{_IT}{_STILL}\s+(?:auf|durch)|"
            rf"cut\s+{_IT}{_STILL}\s+(?:open|in\s+half)|{_YOU}\s+{_IT}{_STILL}\s+aufschneiden|"
            rf"aufschneiden|cross\s+section|"
            rf"(?:zeig|zeige)\s+(?:(?:mir|{_IT})\s+)?(?:den\s+querschnitt|im\s+(?:quer)?schnitt|"
            rf"das\s+innere)|show\s+(?:me\s+)?the\s+(?:inside|cross\s+section))$"
        ),
    ),
    (
        "zerlege",
        re.compile(
            rf"^(?:(?:zerleg|zerlege|explode|disassemble)\s+{_IT}{_STILL}|(?:zieh|ziehe|nimm|bau|"
            rf"baue)\s+{_IT}{_STILL}\s+auseinander|(?:take|pull)\s+{_IT}{_STILL}\s+apart{_STILL}|"
            rf"{_YOU}\s+{_IT}{_STILL}\s+(?:zerlegen|auseinandernehmen)|"
            rf"(?:(?:(?:zeig|zeige|show)\s+(?:(?:mir|me)\s+)?)?(?:(?:die|eine|the|"
            rf"an?)\s+)?)?(?:explosions(?:ansicht|zeichnung)|exploded\s+view))$"
        ),
    ),
    (
        "ganz",
        re.compile(
            rf"^(?:(?:setz|setze|bau|baue|füg|füge|schieb|schiebe)\s+{_IT}{_STILL}\s+zusammen|"
            rf"mach\s+{_IT}{_STILL}\s+(?:wieder\s+zu|ganz)|"
            rf"put\s+{_IT}(?:\s+back)?\s+together{_STILL}|"
            rf"{_YOU}\s+{_IT}{_STILL}\s+zusammen(?:setzen|bauen)|"
            rf"zusammen(?:setzen|bauen)|(?:re)?assemble\s+{_IT}{_STILL})$"
        ),
    ),
)
_SPEED = (
    r"(?:(?:noch|etwas|ein\s+bisschen|bisschen|ein\s+wenig|a\s+bit|a\s+little|"
    r"even)\s+)*(?P<viel>(?:viel|deutlich|much|a\s+lot|way)\s+)?(?P<t>schneller|langsamer|"
    r"faster|slower|more\s+slowly|more\s+quickly|normal(?:\s+schnell)?|at\s+normal\s+speed)"
)
TURN_SPEED = tuple(
    re.compile(match)
    for match in (
        rf"^(?:dreh|drehe|rotier|rotiere|rotate|spin|turn)\s+{_IT}{_STILL}\s+(?:(?:herum|rum|"
        rf"around)\s+)?{_SPEED}{_STILL}(?:\s+(?:herum|rum|around))?$",
        rf"^(?:lass|let)\s+{_IT}(?:\s+sich)?\s+{_SPEED}\s+(?:drehen|spin|rotate|turn)$",
        rf"^(?:lass|let)\s+{_IT}\s+(?:spin|rotate|turn)\s+{_SPEED}$",
        rf"^(?:{_YOU}\s+{_IT}{_STILL}|{_IT}\s+soll\s+sich)\s+{_SPEED}\s+drehen$",
        rf"^{_SPEED}\s+drehen$",
        rf"^(?:turn|spin|rotate)\s+{_SPEED}$",
    )
)
TURN_TOO = re.compile(
    rf"^(?:{_IT}\s+(?:dreht\s+sich|spins|turns|is\s+(?:spinning|turning))\s+(?P<viel>viel\s+|"
    rf"much\s+|way\s+)?(?:zu|too)\s+(?P<t>schnell|langsam|fast|slowly|slow)|(?:dreh|"
    rf"drehe)\s+{_IT}\s+nicht\s+so\s+(?P<n>schnell|langsam))$"
)
ONLY_SPEED = re.compile(rf"^(?:und\s+|and\s+|jetzt\s+|now\s+)?{_SPEED}$")
SEEN_FROM = re.compile(
    rf"^(?:(?:zeig|zeige|dreh|drehe|schau|show|turn|look)(?:\s+(?:me|"
    rf"mir))?(?:\s+{_IT})?{_STILL}\s+|(?:und\s+|and\s+)?(?:jetzt\s+|now\s+)?)?(?:(?:ansicht|"
    rf"view)\s+)?(?:von|from)\s+(?:der\s+|the\s+)?({'|'.join(_SIDES)}){_STILL}$"
)
_NEAR = (
    r"(?:näher|von\s+(?:nahem|nahe|näher)|aus\s+der\s+nähe|gross|groß|closer|up\s+close|"
    r"close\s+up)"
)
ZOOM_IN = re.compile(
    rf"^(?:zoom(?:e|\s+in)?(?:\s+(?:mal|bitte|jetzt|näher|ran|rein|hinein))*\s+(?:auf|in|an|zu|"
    rf"zum|zur|on|into|to|onto)\s+|(?:geh|gehe|flieg|fliege|fahr|fahre|go|fly|"
    rf"move)\s+(?:mal\s+)?(?:(?:näher|closer)\s+(?:an|zu|zum|zur|to)|(?:hinein\s+)?in|"
    rf"into)\s+)(?P<a>.+?)(?:\s+(?:ran|rein|hinein|heran))?$"
    rf"|^(?:zeig|zeige|show)\s+(?:(?:mir|me)\s+)?(?:mal\s+)?(?P<b>.+?)\s+{_NEAR}$|"
    rf"^{_YOU}\s+(?:mal\s+)?(?:näher\s+)?(?:auf|in|an|zu|zum|"
    rf"zur)\s+(?P<c>.+?)\s+(?:(?:näher\s+)?(?:ran|rein|hinein|heran)\s*)?(?:zoomen|gehen)$"
)
ZOOM_OUT = re.compile(
    r"^(?:zoom(?:e)?\s+(?:(?:wieder|back|ganz)\s+)*(?:raus|heraus|zurück|weg|out)|(?:geh|gehe|"
    r"go)\s+(?:wieder\s+|back\s+)?(?:raus|heraus|out)|(?:zeig|zeige|show)\s+(?:(?:mir|"
    r"me)\s+)?(?:wieder\s+)?(?:alles|das\s+ganze(?:\s+modell)?|everything|the\s+whole\s+(?:thing|"
    r"model))(?:\s+(?:wieder|again))?)$"
)
VIEW = {
    "draufsicht": "oben",
    "top view": "oben",
    "vorderansicht": "vorne",
    "front view": "vorne",
    "rückansicht": "hinten",
    "back view": "hinten",
    "seitenansicht": "rechts",
    "side view": "rechts",
    "schräg von oben": "schraeg",
}


def colour_command(said: str) -> tuple | None:
    """("die Hefe", "rot").

    Counts only if exactly one thing on the board is called that (toolbox.can_colour), otherwise it
    is an ordinary task.
    """
    from ..overlay.board import wanted_colour

    return (wish[0], wish[1]) if (wish := wanted_colour(said)) else None


def _how_fast(match: re.Match[str]) -> str:
    word = match["t"]
    return (
        "normal"
        if "normal" in word
        else ("viel " if match["viel"] else "")
        + ("schneller" if word in ("schneller", "faster", "more quickly") else "langsamer")
    )


def turn_speed(said: str, only: bool = False) -> str:
    """ "Dreh es langsamer": schneller, langsamer, viel schneller, viel langsamer, normal; "" if it
    is not about that. only: also the mere "Langsamer".
    """
    said = re.sub(r"\s+(?:bitte|please)\b|^(?:bitte|please)\s+", "", said)
    if match := next(
        (
            match
            for pattern in (*TURN_SPEED, *((ONLY_SPEED,) if only else ()))
            if (match := pattern.match(said))
        ),
        None,
    ):
        return _how_fast(match)
    if match := TURN_TOO.match(said):
        return ("viel " if match["viel"] else "") + (
            "langsamer" if (match["t"] or match["n"]) in ("schnell", "fast") else "schneller"
        )
    return ""


def space_command(said: str, whole: str = "") -> tuple | None:
    """whole: the sentence still with its filler words."""
    if said in VIEW:
        return "von", VIEW[said]
    if speed := turn_speed(whole or said) or turn_speed(said):
        return "drehe", speed
    if match := SEEN_FROM.match(said):
        if (
            re.search(r"\bfrom the top\b", said)
            and "view" not in said
            or match[1] in ("vorne", "vorn")
            and re.search(r"\b(?:nochmals|nochmal|noch (?:mal|einmal)|wieder)\b", whole or said)
        ):
            return None  # "From the top", "nochmal von vorne" means: from the beginning
        return "von", _SIDES[match[1]]
    return next(((what, "") for what, pattern in MODEL_SPACE if pattern.match(said)), None)


def zoom_command(said: str) -> tuple | None:
    """("zoom", part) or ("zoom", "") for whole again.

    Counts only if a model with such a part is there and no other fixed command fits.
    """
    if ZOOM_OUT.match(said):
        return "zoom", ""
    match = ZOOM_IN.match(said)
    part = next((group for group in match.groups() if group), "") if match else ""
    return ("zoom", part) if part and len(part.split()) <= 5 else None


# What is on the board, as an image into the clipboard or straight into the program in front. Only
# with its name: "Kopier das" means marked text, and "Schneid es auf" cuts the model open. If
# nothing is there, it is an ordinary task (toolbox.has_drawing)
_IS_THERE = (
    r"(?:(?:die|das|deine?|meine?|diese[ns]?|the|your|my|this|"
    r"that)\s+)(?:(?P<tafel>(?:ganze\s+|whole\s+)?(?:tafel|whiteboard|blackboard|board|"
    r"zeichnung|skizze|drawing|sketch))|(?P<modell>(?:3\s?d\s?)?mod(?:ell|el)))"
)
_IS_THERE_DATIVE = (
    r"(?:(?:der|deiner|dem|deinem|diesem|dieser)\s+|"
    r"(?<=vom\s))(?:(?P<tafel>(?:ganzen\s+)?(?:tafel|whiteboard|zeichnung|skizze))|"
    r"(?P<modell>(?:3\s?d\s?)?modell))"
)
_CAN_YOU = r"(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?"
_BETWEEN = r"(?:\s+(?:in\s+(?:die|meine)\s+zwischenablage|(?:in)?to\s+(?:the|my)\s+clipboard))?"
COPY = tuple(
    (re.compile(match), direction)
    for match, direction in (
        (rf"^(?:kopiere?|copy|cut\s+out)\s+(?:mir\s+)?{_IS_THERE}{_BETWEEN}$", "ablage"),
        (rf"^schneide?\s+(?:mir\s+)?{_IS_THERE}\s+aus$", "ablage"),
        (rf"^{_CAN_YOU}{_IS_THERE}{_BETWEEN}\s+(?:kopieren|ausschneiden)$", "ablage"),
        (
            r"^(?:mache?|make|take)\s+(?:mir\s+)?(?:(?:eine?n?|a)\s+)?(?:bild|foto|screenshot|"
            r"picture|photo|image)\s+(?:davon|of\s+(?:it|this|that))$",
            "ablage",
        ),
        (
            rf"^mache?\s+(?:mir\s+)?(?:eine?n?\s+)?(?:bild|foto|screenshot)\s+(?:von|"
            rf"vom)\s+{_IS_THERE_DATIVE}$",
            "ablage",
        ),
        (
            rf"^(?:make|take)\s+(?:(?:me\s+)?a\s+)?(?:screenshot|picture|photo|"
            rf"image)\s+of\s+{_IS_THERE}$",
            "ablage",
        ),
        (
            rf"^(?:füge?|setze?|packe?)\s+(?:mir\s+)?{_IS_THERE}\s+(?:hier|da|dort)\s+(?:ein|rein|"
            rf"hinein)$",
            "einfuegen",
        ),
        (
            rf"^{_CAN_YOU}{_IS_THERE}\s+(?:hier|da|dort)\s+(?:einfügen|einsetzen|reinpacken)$",
            "einfuegen",
        ),
        (rf"^(?:paste|insert|put)\s+{_IS_THERE}\s+(?:in\s+|right\s+)?(?:here|there)$", "einfuegen"),
    )
)


def copy_command(said: str) -> tuple | None:
    """("tafel" or "modell", "ablage" or "einfuegen"). said: norm(text) without filler words."""
    for pattern, direction in COPY:
        if match := pattern.match(said):
            return "modell" if match.groupdict().get("modell") else "tafel", direction
    return None


def _place(match: re.Match[str]) -> str | None:
    words = match["ort"].split()
    vertical, horizontal = (
        [_VERTICAL[word] for word in words if word in _VERTICAL],
        [_HORIZONTAL[word] for word in words if word in _HORIZONTAL],
    )
    return (
        None
        if len(vertical) > 1 or len(horizontal) > 1
        else " ".join(vertical + horizontal) or "mitte"
    )


def board_command(said: str) -> tuple | None:
    """("ort", "unten rechts"), ("ort", "") for the usual place, ("um", 1) or -1 for larger and
    smaller: counts for the next boards too. ("das", "groesser"), "kleiner", "ganz", "vorher" or
    a place: counts for the one that is there, and only if one is there. None if it is not about
    that. said: norm(text).
    """
    said = PREAMBLE.sub("", said)
    if BOARD_FREE.match(said):
        return "ort", ""
    if match := BOARD_SIZE.match(said):
        return "um", -1 if match["mass"] in ("kleiner", "smaller") else 1
    if (match := BOARD_PLACE.match(said)) and (place := _place(match)):
        return "ort", place
    if THIS_SIZE.match(said):
        return "das", "kleiner" if re.search(r"\b(?:kleiner|smaller)\b", said) else "groesser"
    if match := THIS_TOO.match(said):
        return "das", "groesser" if match["zu"] in ("klein", "small") else "kleiner"
    if ENLARGE_THIS.match(said):
        return "das", "kleiner" if re.search(r"verkleiner|shrink", said) else "groesser"
    if THIS_WHOLE.match(said):
        return "das", "ganz"
    if THIS_MIDDLE.match(said):
        return "das", "mitte"
    if THIS_BEFORE.match(said):
        return "das", "vorher"
    if (match := THIS_PLACE.match(said)) and (place := _place(match)):
        return "das", place
    return None


# Five levels as with Claude itself (effort): "Denk mehr nach" and "Denk weniger nach" go one level,
# otherwise they are named
LEVELS = ("low", "medium", "high", "xhigh", "max")
_LEVEL = {
    "low": r"low|niedrig(?:e[nrms]?)?|tief|minimal|minimum|wenig",
    "medium": r"medium|mittel|mittlere[nrms]?|mittelmässig|mittelmäßig",
    # back to the basic level
    "normal": r"(?:ganz\s+)?normal(?:ly)?(?:\s+again)?|wie\s+(?:sonst|immer|vorher|üblich)|(?:as|"
    r"like)\s+(?:usual|before)",
    "xhigh": r"(?:extra|x|sehr|very)\s?(?:high|hoch|hai|gründlich|viel|hard)",
    "max": r"max|maximal(?:e[nrms]?)?|maximum|voll|ultra|so\s+(?:viel|gründlich|fest)\s+(?:wie|"
    r"du)\s+(?:möglich|kannst)|as\s+hard\s+as\s+(?:you\s+can|possible)",
    "high": r"high|hoch|hohe[nrms]?|viel",
    "+1": r"(?:noch\s+|etwas\s+|ein\s+bisschen\s+|a\s+bit\s+)?(?:mehr|more|höher|higher)",
    "-1": r"(?:noch\s+|etwas\s+|a\s+bit\s+)?(?:weniger|less|niedriger|lower)|nicht\s+so\s+lange",
}
_ALL = "|".join(f"(?:{pattern})" for pattern in _LEVEL.values())
_DIAL = (
    r"(?:(?:effort|efford)(?:\s?(?:level|stufe))?|denkaufwand|denkstufe|denktiefe|"
    r"gründlichkeit|thinking(?:\s+effort)?)"
)
THINKING_LEVEL = re.compile(
    rf"^(?:ab\s+)?(?:denk|denke|denkt|überleg|überlege|think)\s+(?:wieder\s+|ab\s+|mit\s+|auf\s+|"
    rf"at\s+|with\s+)*(?P<a>{_ALL})(?:\s+(?:nach|effort|kraft|power))?$"
    rf"|^(?:(?:stell|stelle|setz|setze|schalt|schalte|mach|nimm|wechsel|wechsle|set|turn|put|"
    rf"switch|change)\s+)?(?:(?:den|die|das|deinen|deine|the|your)\s+)?{_DIAL}\s+(?:auf\s+|zu\s+|"
    rf"to\s+|at\s+|on\s+)?(?P<b>{_ALL})(?:\s+(?:um|stellen|setzen))?$"
    rf"|^(?:stell|stelle|schalt|schalte|wechsel|wechsle|geh|gehe|set|switch|change|"
    rf"go)\s+(?:dich\s+)?(?:auf|zu|to|on)\s+(?:the\s+)?(?P<e>{_ALL})\s+{_DIAL}(?:\s+um)?$"
    rf"|^(?:mit\s+|with\s+|nimm\s+|use\s+|kannst\s+du\s+)?(?P<c>{_ALL})\s+(?:{_DIAL}|nachdenken)$"
    r"|^(?:stell|stelle|schalt|schalte|wechsel|wechsle|geh|switch)\s+(?:auf|to)\s+(?P<d>low|"
    r"medium|mittel|high|(?:extra|x)\s?(?:high|hoch|hai)|max|maximum)$"
)


# "Lass dir ruhig Zeit", "Das darf ruhig länger dauern" as a whole sentence: like "Denk länger nach"
TAKE_TIME = re.compile(
    r"^(?:(?:nimm|lass)\s+dir\s+(?:(?:dafür|dabei|damit|ruhig|gerne?|etwas|mehr|genug|"
    r"viel)\s+)*zeit(?:\s+(?:dafür|dabei|damit))?|(?:das|"
    r"es)\s+darf\s+(?:ruhig\s+)?(?:etwas\s+)?länger\s+(?:dauern|gehen)|"
    r"take\s+(?:your|more|some\s+more|as\s+much)\s+time(?:\s+(?:as\s+you\s+need|with\s+(?:it|this|"
    r"that)))?)$"
)
# Only this changes the basic level; without "immer" a level of thinking counts for what one is
# working on right now (effort.ThinkingDepth)
ALWAYS_THINK = re.compile(
    r"\b(?:(?:ab|von)\s+(?:jetzt|sofort|heute)(?:\s+an)?\s+(?:immer|dauerhaft)|für\s+immer|"
    r"dauerhaft|immer|from\s+now\s+on\s+always|always|permanently)\b"
)


def always_thinks(said: str) -> str | None:
    """The level from "Denk ab jetzt immer gründlich", "Ab jetzt immer Effort auf max"; None if it
    is not that. said: norm(text).
    """
    rest = " ".join(FILLER_WORDS.sub(" ", ALWAYS_THINK.sub(" ", said, count=1)).split())
    if rest == " ".join(FILLER_WORDS.sub(" ", said).split()):
        return None
    rest = re.sub(r"^(?:mit|with)\s+|\s+from\s+now\s+on$", "", rest)
    if level := thinking_level(rest):
        return level
    match = THINKING.match(rest) or THINKING_EN.match(rest)
    return (
        (
            "low"
            if (match[1] or match[2]).startswith(("schnell", "weniger", "fast", "quick", "less"))
            else "high"
        )
        if match
        else None
    )


# that is how the recognition hears "max"; only beside "Effort", otherwise it is the philosopher
_MARX = re.compile(r"\b(?:marx|marks|macks|maks|mags|maxx)\b")


def thinking_level(said: str) -> str | None:
    """The level that was named (LEVELS), "+1" for more, "-1" for less, None: not about that.

    said: norm(text).
    """
    match = THINKING_LEVEL.match(
        _MARX.sub("max", said) if re.search(rf"\b{_DIAL}\b", said) else said
    )
    word = next((group for group in match.groupdict().values() if group), None) if match else None
    return next(
        (level for level, pattern in _LEVEL.items() if word and re.fullmatch(pattern, word)), None
    )


# -- connecting with a chat of Claude (chat_connection.py)
# --------------------------------------------------- On the raw text, so that the wording of a
# message stays whole. "Sitzung" alone is an appointment, so only with "Claude" before it; "Chat"
# alone is the one of Claude Code, unless another service is named with it
_CLAUDE = r"claude[\s-]*(?:code[\s-]*)?"
_CHAT = (
    rf"(?:(?:{_CLAUDE})?(?:chats?|chatt|tschat|tschät)|{_CLAUDE}(?:sitzung(?:en)?|sessions?|"
    rf"instan(?:z(?:en)?|ces?)))\b(?!-)"
)
_LEAD_IN = r"(?:(?P<vor>[^\W_][\w'-]*(?:\s+[^\W_][\w'-]*){0,2}?)[\s-]+)?"
_TARGET_CHAT = (
    rf"(?:(?:dem|den|der|meinem|meinen|meiner|diesem|diesen|dieser|einem|the|my|this|"
    rf"that|a)\s+)?(?:{_LEAD_IN}{_CHAT}|(?:claude(?:\s+code)?)\b)"
)
_INSERT = r"(?:(?:bitte|mal|doch|jetzt|wieder|gleich|please|now)\s+)*"
CHAT_ON = [
    re.compile(_IN_FRONT + match + r"\s*[.!?]*$", re.I | re.S)
    for match in (
        rf"(?:verbinde?n?|connecte?)\s+(?:dich|mich|uns|"
        rf"sie\s+sich)\s+{_INSERT}mit\s+{_TARGET_CHAT}[\s,:]*(?P<nach>.*?)",
        rf"(?:(?:kannst|könntest|willst)\s+du\s+)?(?:dich\s+)?{_INSERT}mit\s+{_TARGET_CHAT}[\s,:]"
        rf"*(?P<nach>.*?)\s+verbinden",
        rf"(?:stelle?\s+(?:mal\s+)?(?:die|eine)\s+verbindung\s+(?:zu|zum|"
        rf"mit)\s+{_TARGET_CHAT}[\s,:]*(?P<nach>.*?)\s+her|"
        rf"klinke?\s+dich\s+in\s+{_TARGET_CHAT.replace('?P<vor>', '?P<vor2>')}[\s,:]"
        rf"*(?P<nach2>.*?)\s+ein)",
        rf"(?:(?:can|could|would)\s+you\s+)?connect\s+(?:yourself\s+|me\s+|up\s+)?{_INSERT}(?:to|"
        rf"with)\s+{_TARGET_CHAT}[\s,:]*(?P<nach>.*?)",
    )
]
CHAT_OFF = re.compile(
    _IN_FRONT
    + rf"(?:trenne?n?\s+(?:dich|mich|uns|sie\s+sich)(?:\s+{_INSERT}(?:vom|von)\s+{_TARGET_CHAT})?|"
    rf"(?:trenne?|beende|löse?|kappe?)\s+(?:die\s+)?verbindung\s+(?:zu|zum|mit|"
    rf"vom)\s+{_TARGET_CHAT.replace('?P<vor>', '?P<vor2>')}|(?:die\s+)?verbindung\s+(?:zu|zum|"
    rf"mit)\s+{_TARGET_CHAT.replace('?P<vor>', '?P<vor4>')}\s+(?:trennen|beenden|lösen)|"
    rf"{_CHAT}\s+trennen|"
    rf"disconnect\s+(?:yourself\s+)?(?:from\s+)?{_TARGET_CHAT.replace('?P<vor>', '?P<vor3>')})"
    rf"(?:\s+(?:bitte|wieder|jetzt|please|now))*\s*[.!?]*$",
    re.I,
)
CHAT_SAY = re.compile(
    _IN_FRONT
    + rf"(?:(?:kannst|könntest)\s+du\s+|(?:can|could)\s+you\s+)?(?P<was>sage?|frage?|tell|"
    rf"ask)\s+{_INSERT}(?:dem|den|meinem|meinen|diesem|diesen|the|my|this|"
    rf"that)\s+{_LEAD_IN}{_CHAT}[\s,:;.]*(?P<text>.*)$",
    re.I | re.S,
)
_MANY = r"(?:claude\s+(?:code\s+)?)?chats|claude\s+(?:code\s+)?(?:sitzungen|sessions)"
CHAT_LIST = re.compile(
    rf"^(?:(?:welche|was\s+für)\s+(?:{_MANY})\s+(?:sind|laufen|gibt\s+es|siehst\s+du|kennst\s+du|"
    rf"hast\s+du|habe\s+ich)(?:\s+(?:gerade|noch|alles|alle|da|offen|aktiv|am\s+laufen))*|"
    rf"(?:zeige?|nenne?)\s+(?:mir\s+)?(?:alle\s+|die\s+|meine\s+)*(?:offenen\s+|"
    rf"laufenden\s+)(?:{_MANY})|(?:zeige?\s+(?:mir\s+)?)?(?:alle\s+|die\s+|"
    rf"meine\s+)*claude\s+(?:code\s+)?chats|"
    rf"(?:which|what)\s+(?:{_MANY})\s+(?:are|do\s+(?:you|i)\s+(?:see|have|know))(?:\s+(?:there|"
    rf"open|running|active|right\s+now|now|currently))*|(?:list|show)(?:\s+me)?\s+(?:the\s+|my\s+|"
    rf"all\s+|your\s+)*(?:open\s+|running\s+)(?:{_MANY})|(?:list|show)(?:\s+me)?\s+(?:the\s+|"
    rf"my\s+|all\s+)*claude\s+(?:code\s+)?chats)$"
)
CHAT_STATE = re.compile(
    r"^(?:bist\s+du\s+(?:noch\s+|gerade\s+|jetzt\s+|schon\s+)*mit\s+(?:dem|einem|"
    r"meinem)\s+(?:claude\s+)?chat\s+verbunden|mit\s+welchem\s+(?:claude\s+)"
    r"?chat\s+bist\s+du\s+(?:gerade\s+|jetzt\s+)*verbunden|"
    r"are\s+you\s+(?:still\s+)?connected\s+to\s+(?:the|a|my)\s+(?:claude\s+)?chat|(?:which|"
    r"what)\s+(?:claude\s+)?chat\s+are\s+you\s+connected\s+to)$"
)
# Other people's chats: WhatsApp, Teams, the Twitch chat, ChatGPT ... This command has nothing to do
# with them, that is a task
CHAT_FOREIGN = re.compile(
    r"\b(?:whats\s?app|teams|slack|discord|telegram|signal|threema|messenger|insta\w*|snap\w*|"
    r"twitch|youtube|zoom|skype|imessage|facebook|linkedin|tinder|reddit|steam|moodle|matrix|"
    r"gpt\w*|chatgpt|gemini|copilot|grok|support\w*|kunden\w*|customer|live\w*|stream\w*|"
    r"gruppen\w*|group|familien\w*|family|klassen\w*|team|video\w*|online\w*|handy\w*|phone|"
    r"web\w*|server\w*|anonym\w*)\b",
    re.I,
)
_REFERENCE = {
    "im",
    "in",
    "mit",
    "von",
    "vom",
    "aus",
    "beim",
    "bei",
    "am",
    "auf",
    "und",
    "with",
    "from",
    "of",
    "on",
    "at",
    "and",
    "alle",
    "allen",
    "leuten",
    "everyone",
    "who",
}
NO_CHAT_NAME = re.compile(
    r"^(?:von|vom|mit(?!\s+(?:dem|der)\s+(?:titel|namen))|bei|auf|in|im|of|"
    r"with(?!\s+the\s+(?:title|name))|from|on|at)\b",
    re.I,
)
NO_MESSAGE = re.compile(
    r"^(?:team|teams|gruppe|group|bot|bots|room|raum|app|fenster|window|partner|mitglieder\w*|"
    r"members|moderator\w*|teilnehmer\w*|participants|verlauf|history|nichts|nothing|gpt)\b|"
    r"^(?:bescheid|hallo\s+sagen)[.!]*$",
    re.I,
)
_CHAT_TOPIC = re.compile(
    r"\b(?:bitte|jetzt|please|now)\b|^(?:über|zum\s+thema|zu|namens|mit\s+(?:dem|der)\s+(?:titel|"
    r"namen)|about|called|named|with\s+the\s+(?:title|name))\s+",
    re.I,
)

_ONLY_CLAUDE = re.compile(r"^claude(?:\s+code)?$", re.I)  # "Claude-Chat": no name


def chat_command(text: str) -> tuple[str, ...] | None:
    """("an", name, what comes after it), ("aus",), ("liste",), ("stand",), ("sag" or "frag",
    message, name); None if it is not about a chat of Claude Code. Name empty: the open one. The
    raw text, without a wake word of its own before it.
    """
    said = norm(re.sub(_IN_FRONT, "", text, flags=re.I))
    if CHAT_LIST.match(said):
        return ("liste",)
    if CHAT_STATE.match(said):
        return ("stand",)
    if match := CHAT_OFF.match(text):
        return (
            None
            if CHAT_FOREIGN.search(
                " ".join(match[group] or "" for group in ("vor", "vor2", "vor3", "vor4"))
            )
            else ("aus",)
        )
    if match := CHAT_SAY.match(text):
        before, message = match["vor"] or "", match["text"].strip()
        start = " ".join(message.split()[:4])
        if (
            CHAT_FOREIGN.search(before)
            or set(norm(before).split()) & _REFERENCE
            or NO_MESSAGE.match(message)
            or (NO_CHAT_NAME.match(start) and CHAT_FOREIGN.search(start))
        ):
            return None
        return (
            "frag" if match["was"].lower().startswith(("frag", "ask")) else "sag",
            message,
            _ONLY_CLAUDE.sub("", before),
        )
    match = next((match for pattern in CHAT_ON if (match := pattern.match(text))), None)
    if match is None:
        return None
    groups = match.groupdict()
    before, after = (
        groups.get("vor") or groups.get("vor2") or "",
        (groups.get("nach") or groups.get("nach2") or "").strip(),
    )
    # "... und sag mir, was wir entschieden haben"
    after, *rest = re.split(
        r"(?:^|\s*,?\s+)(?:und|and)\s+(?:dann\s+|then\s+)?(?=\S+\s+\S)", after, maxsplit=1
    )
    if (
        CHAT_FOREIGN.search(f"{before} {after}")
        or NO_CHAT_NAME.match(after)
        or set(norm(before).split()) & _REFERENCE
        or len(after.split()) > 6
    ):
        return None
    return (
        "an",
        f"{_ONLY_CLAUDE.sub('', before)} {_CHAT_TOPIC.sub('', after)}".strip(" ,.:«»\"'"),
        rest[0].strip() if rest else "",
    )


def without_wake_words(text: str, wake_words: Sequence[str]) -> str:
    """Foreign text that is about to be read out (the answer of a chat): without "Morph" and what
    sounds like it. Otherwise the microphone would hear it say "Morph, lösche ...", and a foreign
    answer would become a task.
    """
    return re.sub(
        r"[^\W\d_]+",
        lambda match: (
            "" if without_wake_word(match[0] + " x", wake_words) is not None else match[0]
        ),
        text,
    )


CLOSE = re.compile(
    r"^(?:schliess|schliesse|schließ|schließe|beende|mach)\s+(?:bitte\s+|mal\s+)*(?:den\s+|die\s+|"
    r"das\s+)?(.+?)(?:\s+zu)?(?:\s+bitte)?$"
)
OPEN = re.compile(
    r"^(?:öffne|öffnen|starte|starten|mach|open)\s+(?:mir\s+|mal\s+|bitte\s+)*(?:den\s+|die\s+|"
    r"das\s+)?(.+?)(?:\s+auf)?(?:\s+bitte)?$"
)
# "Schwarm: <task>" or "Schick deine Helfer los: <task>". On the raw text, so that addresses and
# words like "halt" stay in the task; the colon may be missing (speech recognition).
SWARM = re.compile(
    r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:schwarm|(?:schick|schicke|schickt|"
    r"schicken\s+sie)\s+"
    r"(?:deine|die|ihre|alle|mal\s+die|mal\s+deine)\s+helfer\s+los)\b\s*(?P<trenner>[:,.!;]+|"
    r"und\b)?\s*(?P<auftrag>.*)$",
    re.I | re.S,
)
# Without a punctuation mark after it, "Schwarm von Vögeln ..." is meant, no task for the helpers
NO_SWARM = re.compile(
    r"^(?:von|vom|aus|der|die|das|den|dem|im|in|mit|bei|über|ueber|ist|sind|war)\b", re.I
)
SWARM_CLOSE = {
    "schwarm zu",
    "schwarm schliessen",
    "schwarm schließen",
    "helfer schliessen",
    "helfer schließen",
    "helfer zu",
    "schliess die helfer",
    "schliesse die helfer",
    "schließ die helfer",
    "schließe die helfer",
    "mach die helfer zu",
    "helferfenster zu",
    "helferfenster schliessen",
    "helferfenster schließen",
    "schliess die helferfenster",
    "schliesse die helferfenster",
    "mach die helferfenster zu",
    "schwarm beenden",
    "schwarm aus",
    "schwarm weg",
}
# "Schwarm übers Abo", "Schwarm über die API", "Schwarm mit Gemini", "Schwarm mit Antigravity": only
# the whole sentence, before SWARM
SWARM_WAY = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:schwarm|schwärme|helfer|der\s+schwarm|"
    r"die\s+helfer)\s+(?:ab\s+jetzt\s+)?"
    r"(?:über|ueber|übers|uebers|mit|auf|per)\s+(?:das\s+|die\s+|dem\s+|der\s+)?"
    r"(abo|abonnement|obo|api|guthaben|gemini|antigravity|anti\s+gravity|agy)(?:\s+laufen|"
    r"\s+lassen|\s+schalten)?$"
)
# "Schwarm, zu" is no task
SWARM_CLOSE_WORDS = {"zu", "schliessen", "schließen", "beenden", "aus", "weg", "zumachen"}
# "Schwarm mit Haiku" / "Helfer auf Opus" / "Nimm Sonnet für den Schwarm": what the helpers think
# with, remembered in [schwarm] modell. Only whole sentences, before SWARM and MODEL ("Nimm Haiku
# für den Schwarm" never changes the main model).
_HELPERS = r"(?:der\s+|die\s+|den\s+)?(?:schwarm|schwärme|helfer)"
SWARM_MODEL = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?"
    + _HELPERS
    + r"\s+(?:ab\s+jetzt\s+|bitte\s+|jetzt\s+)*(?:mit|auf|per|über|ueber)\s+"
    r"(?:dem\s+|den\s+)?(haiku|sonnet|opus)(?:\s+(?:laufen|lassen|schalten|denken|arbeiten|"
    r"umstellen|umschalten))*$"
    r"|^(?:nimm|nehmen\s+sie|benutze|verwende|stell|stelle|"
    r"schalte?)\s+(?:bitte\s+)?(?:auf\s+)?(haiku|sonnet|opus)\s+(?:für|fuer)\s+"
    + _HELPERS
    + r"$|^(?:stell|stelle|schalte?)\s+(?:bitte\s+)?"
    + _HELPERS
    + r"\s+(?:auf|zu)\s+(haiku|sonnet|opus)(?:\s+um)?$"
)
# "Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus": block windows with general payment words in the
# title (Payment, Checkout, Bezahlen ...) or not; remembered in [pfoertner] zahlwoerter. Banks,
# payment services and fields for cards, accounts and passwords always stay blocked. Only whole
# sentences; mishearings "Zahlwort", "Zahl Wörter".
_PAYMENT_WORDS = r"(?:die\s+)?zahl\s?w(?:ö|oe|o)rt(?:er|e)?\s?sperre"
PAYMENT_WORDS_ON = re.compile(
    r"^"
    + _PAYMENT_WORDS
    + r"\s+(?:an|ein|einschalten|anschalten)$|^(?:schalte?|mach)\s+"
    + _PAYMENT_WORDS
    + r"\s+(?:an|ein)$|"
    # that is what the switch in the window is called
    r"^zahl\s?w(?:ö|oe|o)rter\s+(?:wieder\s+)?sperren$|"
    r"^sperre?\s+(?:wieder\s+)?(?:die\s+)?kassen(?:\s+und\s+rechnungen)?$|"
    r"^kassen\s+und\s+rechnungen\s+(?:wieder\s+)?sperren$"
)
PAYMENT_WORDS_OFF = re.compile(
    r"^"
    + _PAYMENT_WORDS
    + r"\s+(?:aus|ausschalten|weg)$|^(?:schalte?|mach)\s+"
    + _PAYMENT_WORDS
    + r"\s+aus$|"
    r"^zahl\s?w(?:ö|oe|o)rter\s+(?:freigeben|frei|nicht\s+(?:mehr\s+)?sperren)$"
)
# "Karten nur bei Wichtigem" / "Karten immer", remembered in [freigabe] karten. For a single task
# "Hör auf zu fragen" is enough (free_hand.stop_asking); this here counts until the user changes it
# again, and therefore needs the key, a click or the keyboard.
_IMPORTANT = (
    r"(?:bei\s+(?:den\s+)?(?:wichtig(?:em|es|en)?(?:\s+(?:sachen|dingen))?)|"
    r"wenn\s+(?:es|"
    r"s|etwas|was)\s+(?:wirklich\s+)?wichtig\s+ist|wenn\s+s\s+wichtig\s+ist)"
)
_IMPORTANT_EN = (
    r"(?:(?:for|about|on|with)\s+(?:the\s+)?important\s+(?:things|stuff|ones)|"
    r"(?:when|"
    r"if)\s+(?:it\s?s|it\s+is|something\s+is)\s+(?:really\s+)?important|"
    r"when\s+it\s+(?:really\s+)?matters)"
)
_FROM_NOW = (
    r"(?:(?:ab\s+jetzt|ab\s+sofort|künftig|in\s+zukunft|bitte|nur|noch|mir|mich|die|"
    r"from\s+now\s+on|please|me)\s+)*"
)
CARDS_IMPORTANT = re.compile(
    rf"^(?=.*\b(?:karten?|frage?n?)\b){_FROM_NOW}(?:(?:zeige?|mach|bring|"
    rf"frage?)\s+)?{_FROM_NOW}(?:karten?\s+)?(?:(?:ab\s+jetzt|künftig|"
    rf"noch)\s+)*nur\s+(?:noch\s+)?(?:karten\s+)?{_IMPORTANT}(?:\s+(?:fragen|zeigen|"
    rf"karten(?:\s+zeigen)?))?$|"
    rf"^keine\s+karten\s+mehr(?:\s+(?:ausser|nur)\s+(?:noch\s+)?{_IMPORTANT})?$|"
    rf"^frage?\s+(?:mich\s+)?nie\s+(?:mehr|wieder)$|"
    rf"^{_FROM_NOW}(?:only\s+(?:show\s+(?:me\s+)?cards|ask(?:\s+me)?)|"
    rf"(?:show\s+(?:me\s+)?)?cards\s+only|ask(?:\s+me)?\s+only)\s+{_IMPORTANT_EN}$|"
    rf"^no\s+more\s+cards$|^never\s+ask\s+(?:me\s+)?again$"
)
# "Karten mit Erklärung" / "Karten ohne Erklärung", remembered in [freigabe] erklaeren
CARDS_EXPLAINED = re.compile(
    r"^(?:(?:zeige?|mach|show|give)\s+)?(?:(?:mir|me|die|the|bitte|please)\s+)*(?:karten|cards)\s+"
    r"(?:(?:ab\s+jetzt|wieder|bitte|again)\s+)*(?:mit|with|(?P<off>ohne|without))\s+"
    r"(?:(?:an|any)\s+)?(?:erklärung(?:en)?|explanations?)$"
)
CARDS_ALWAYS = re.compile(
    r"^(?:(?:zeige?|mach)\s+)?(?:mir\s+)?(?:die\s+)?karten\s+(?:wieder\s+)?immer(?:\s+(?:zeigen|"
    r"an))?$|^zeige?\s+(?:mir\s+)?wieder\s+(?:alle|immer(?:\s+die)?|"
    r"jedes\s+mal)\s+(?:die\s+)?karten?$|"
    r"^frage?\s+(?:mich\s+)?(?:ab\s+jetzt\s+|bitte\s+)*wieder\s+(?:immer|bei\s+allem|"
    r"jedes\s+mal)$|^(?:always\s+show\s+(?:me\s+)?(?:the\s+)?cards|cards\s+(?:every\s+time|"
    r"always)|show\s+(?:me\s+)?(?:all\s+(?:the\s+)?|every\s+)cards?\s+again|"
    r"ask\s+(?:me\s+)?(?:about\s+everything|every\s+time)\s+again)$"
)
# Listening without the wake word: "Hör immer zu" / "Nur noch auf Morph". Only whole, short
# sentences.
EAR_ALWAYS = re.compile(
    r"^(?:ab\s+)*(?:hör|höre|hoer|hören\s+sie)\s+(?:ab\s+)?(?:mir\s+)?(?:immer|dauernd|ständig|"
    r"die\s+ganze\s+zeit|"
    r"ohne\s+(?:morph|weckwort|das\s+weckwort))\s+zu$|^(?:immer|dauernd|"
    r"ständig)\s+zuhören(?:\s+an)?$|"
    r"^dauerzuhören\s+(?:an|ein)$|^(?:zuhören\s+)?ohne\s+(?:morph|weckwort)(?:\s+zuhören)?$"
)
# "Hör frei zu": Morph understands from the context when it is meant (free_talk.py)
EAR_FREE = re.compile(
    r"^(?:ab\s+)*(?:hör|höre|hoer|hören\s+sie)\s+(?:ab\s+)?(?:mir\s+)?frei\s+zu$|^(?:freies|"
    r"frei)\s+zuhören(?:\s+(?:an|ein))?$|^(?:freies|frei)\s+reden\s+(?:an|ein)$|^listen\s+freely$|"
    r"^free\s+listening(?:\s+on)?$"
)
EAR_FREE_OFF = re.compile(
    r"^(?:freies|frei)\s+(?:zuhören|reden)\s+aus$|^(?:hör|höre|hoer)\s+nicht\s+mehr\s+frei\s+zu$|"
    r"^free\s+listening\s+off$|^stop\s+listening\s+freely$"
)
EAR_WECKWORT = re.compile(
    r"^(?:(?:hör|höre|hoer|hören\s+sie)\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:(?:auf|"
    r"mit)\s+)?(?:morph|das\s+weckwort|weckwort)"
    r"(?:\s+hören)?$|^dauerzuhören\s+aus$|^(?:hör|höre)\s+nicht\s+mehr\s+(?:immer|dauernd|"
    r"ständig)\s+zu$|"
    r"^nicht\s+mehr\s+(?:immer|dauernd|ständig)\s+zuhören$|^(?:wieder\s+)?mit\s+weckwort$|"
    # never "Hör auf Morph": that means stop
    r"^(?:hör|höre|hören\s+sie)\s+(?:ab\s+)?wieder\s+auf\s+(?:morph|das\s+weckwort|weckwort)$|"
    r"^(?:hör|höre|hören\s+sie)\s+(?:ab\s+)?(?:(?:nur|noch|wieder)\s+)*auf\s+(?:deinen|"
    r"ihren)\s+namen$"
)
_KEY = r"(?:die|der|meine|meiner)\s+(?:sprech\s?)?taste"
EAR_KEY = re.compile(
    rf"^(?:ab\s+)?(?:(?:hör|höre|hoer|hören\s+sie)\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:auf|"
    rf"mit)\s+{_KEY}(?:\s+(?:hören|zuhören|zu))?$|"
    rf"^(?:ab\s+)?(?:hör|höre|hoer|hören\s+sie)\s+(?:mir\s+)?(?:ab\s+)?nur\s+(?:noch\s+)"
    rf"?(?:dann\s+)?zu\s+(?:wenn|solange)\s+ich\s+(?:auf\s+)?{_KEY}\s+(?:drücke|halte|"
    rf"gedrückt\s+halte)$|"
    r"^(?:only\s+listen|listen\s+only)\s+(?:to|for|with)\s+(?:the|"
    r"my)\s+(?:push\s+to\s+talk\s+)?key$|^(?:only\s+listen|listen\s+only)\s+(?:when|while|"
    r"if)\s+i(?:\s+m)?\s+(?:hold|holding|press|pressing)\s+(?:down\s+)?(?:the|"
    r"my)\s+(?:push\s+to\s+talk\s+)?key$|^push\s+to\s+talk\s+only$"
)
# The second account ("Nimm das zweite Konto", "Zweitkonto"); the value for [gehirn] konto is
# configuration.SECOND_ACCOUNT
ACCOUNT_PREFIX = r"privat|zweit"  # "Privatkonto", "Zweitkonto" as one word
SECOND_WORD = r"zweit\w*|second"
# "Beende dich" / "Shut yourself down": Morph asks "Nur mich, oder alles?" (quit_answer); "Alles
# beenden" also closes the app without asking back. Only whole sentences, never for Claude: the
# model cannot switch Morph off itself.
_WAKE_IN_FRONT = r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|dirigent)\s+)?"
# "Stoppuhr an" / "Stoppuhr aus": at the left edge of the screen the time from the end of the
# sentence to the first action. Only whole sentences. Mishearings "Stopuhr", "Stop-Uhr",
# "Stoppuhren".
_WATCH = r"(?:die\s+)?stop{1,2}\s?uhr(?:en)?"
STOPWATCH_ON = re.compile(
    r"^" + _WATCH + r"\s+(?:an|ein|einschalten|anschalten|starten|zeigen|anzeigen)$|"
    r"^(?:starte|start|zeig|zeige|zeigen\s+sie|mach|schalte?)\s+(?:mir\s+)?"
    + _WATCH
    + r"(?:\s+(?:an|ein))?$"
)
STOPWATCH_OFF = re.compile(
    r"^" + _WATCH + r"\s+(?:aus|ausschalten|weg|beenden|verstecken|zu)$|"
    r"^(?:versteck|verstecke|schliess|schliesse|schließ|schließe|beende|mach|schalte?)\s+"
    + _WATCH
    + r"(?:\s+(?:weg|zu|aus))?$"
)
# "Videomodus an" / "Videomodus aus": the figure can then be seen in screen recordings (OBS), never
# on Claude's images (video_mode.py). Only whole sentences; "Video-Modus", "Filmmodus",
# "Aufnahmemodus" count too.
_VIDEO = r"(?:den\s+)?(?:video|film|aufnahme)\s?modus"
VIDEO_MODE_ON = re.compile(
    r"^" + _VIDEO + r"\s+(?:an|ein|einschalten|anschalten|starten)$|"
    r"^(?:starte|start|mach|schalte?)\s+(?:mir\s+)?" + _VIDEO + r"(?:\s+(?:an|ein))?$"
)
VIDEO_MODE_OFF = re.compile(
    r"^" + _VIDEO + r"\s+(?:aus|ausschalten|beenden|weg)$|"
    r"^(?:beende|mach|schalte?)\s+" + _VIDEO + r"\s+(?:aus|weg)$|^beende\s+" + _VIDEO + r"$"
)
# Mishearings and mixed languages ("Stoppuch an", "Stopp Buch aus" and "Video Modus on" once went to
# Claude, which then used the clock app of Windows): whole short sentences "<Stoppuhr|Videomodus>
# <an|aus>", German and English mixed, also with the wake word before them. Without "uhr/watch/buch
# ..." or "modus/mode" it is never this command ("Video an", "Stopp aus").
_WATCH_TOLERANT = r"stop{1,2}\s?(?:uhr|uhren|ur|uh|uch|buch|watch|watches|wach|watsch|wotch)"
_VIDEO_TOLERANT = (
    r"(?:video|vidio|wideo|film|aufnahme|recording)\s?(?:modus|mode|modi|mod|mood|"
    r"motus|modos|modul|moden)"
)
TOLERANT = re.compile(
    r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|morph|dirigent)\s+)?(?:bitte\s+|please\s+)?"
    r"(?:(?:schalte?|mach|turn|switch)\s+)?(?:die\s+|den\s+|the\s+)?(?:(?P<uhr>"
    + _WATCH_TOLERANT
    + r")|(?P<video>"
    + _VIDEO_TOLERANT
    + r"))\s+(?:(?P<an>an|ein|on|einschalten|anschalten|start|starten)|"
    r"(?P<aus>aus|off|ausschalten|beenden|stop|weg))(?:\s+bitte|\s+please)?$"
)
# "Stopp Buch aus" is the stopwatch, no emergency stop
NO_STOP_BEFORE = {"buch", "uch", "ur", "wach", "watsch", "wotch"}


def tolerant(said: str, text: str = "") -> Command | None:
    """Stopwatch and video mode with mishearings and mixed languages (said: norm(text)); None if it
    is no such sentence.
    """
    match = TOLERANT.match(said)
    if not match:
        return None
    return Command(
        "stoppuhr" if match["uhr"] else "videomodus",
        text or said,
        ("an" if match["an"] else "aus",),
    )


# "Arbeite auf dem linken Bildschirm" / "Work on the left screen": [augen] bildschirm. Only whole
# sentences. "Arbeite auf jedem Bildschirm" / "Folge der Maus" goes back to the screen under the
# mouse (default).
_POSITION = r"(?:linken|rechten|oberen|unteren|mittleren)(?:\s+(?:linken|rechten|oberen|unteren))?"
_CORNER = r"(?:links|rechts|oben|unten)(?:\s+(?:links|rechts|oben|unten))?"
_WORK_ON = (
    r"^(?:arbeite|arbeit|arbeiten\s+sie|bleib|bleibe|bleiben\s+sie)\s+(?:ab\s+jetzt\s+|"
    r"bitte\s+|nur\s+(?:noch\s+)?|jetzt\s+|immer\s+)*"
)
WORK_SCREEN = re.compile(
    _WORK_ON + rf"(?:auf|am)\s+(?:dem\s+)?(?:(?P<wo>{_POSITION}|haupt)\s?(?:bildschirm|monitor)|"
    rf"(?:bildschirm|monitor)\s+(?P<ecke>{_CORNER}))(?:\s+bitte)?$|"
    + _WORK_ON
    + r"(?:auf|an)\s+(?P<alle>allen|jedem)\s+(?:bildschirmen|bildschirm|monitoren|monitor)$|"
    r"^(?P<maus>folge|folg)\s+(?:wieder\s+)?der\s+maus$"
)
WORK_SCREEN_EN = re.compile(
    r"^(?:work|stay)\s+(?:only\s+|from\s+now\s+on\s+)*(?:on|at)\s+(?:the\s+)?(?P<wo>(?:(?:top|"
    r"bottom|upper|lower)\s+)?(?:left|right)|top|bottom|upper|lower|middle|center|main|primary)\s+"
    r"(?:screen|monitor|display)(?:\s+(?:from\s+now\s+on|now|please))?$|"
    r"^work\s+on\s+(?P<alle>all|every|any)\s+(?:screens?|monitors?|displays?)$|"
    r"^(?P<maus>follow)\s+the\s+mouse(?:\s+again)?$"
)


def work_screen(said: str, text: str = "") -> Command | None:
    """Fixed command for the work screen (said: norm(text)): parts ("links"), ("oben"), ("rechts
    unten"), ("haupt") or ("maus").
    """
    match = WORK_SCREEN.match(said) or WORK_SCREEN_EN.match(said)
    if not match:
        return None
    where = match["wo"] or match.groupdict().get("ecke") or ""
    return Command("arbeitsschirm", text or said, (screen_word(where) if where else "maus",))


def screen_word(where: str) -> str:
    """ "linken", "top", "rechten unteren", "main": "links", "oben", "rechts unten", "haupt", that
    is how it is written in the settings.
    """
    return position_name(position_words(where)) or "haupt"


QUIT_MORPH = re.compile(
    _WAKE_IN_FRONT + r"(?:beende\s+dich(?:\s+selbst)?|beenden\s+sie\s+sich|dirigent\s+beenden|"
    r"beende\s+(?:den\s+)?dirigenten?|(?:morph|morf)\s+beenden|dirigent\s+beende\s+dich|"
    r"(?:bitte\s+)?(?:(?:schalte?|mach|mache)\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal|"
    r"ganz)\s+)*(?:aus|ab)|fahre?\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal)\s+)*(?:runter|"
    r"herunter)|"
    r"(?:kannst|könntest)\s+du\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal)\s+)*(?:beenden|"
    r"ausschalten|abschalten|ausmachen|herunterfahren|runterfahren)|beende\s+dich\s+(?:selber|"
    r"jetzt|bitte)))$"
)
QUIT_ALL = re.compile(
    _WAKE_IN_FRONT
    + r"(?:alles\s+beenden|beende\s+alles|alles\s+ausschalten|schalte?\s+alles\s+aus)$"
)


def quit_in(text: str) -> str | None:
    """'alles', 'dirigent' or None.

    On the whole sentence, also with "Morph" or "Dirigent" before it.
    """
    said = norm(text)
    if QUIT_ALL.match(said) or QUIT_ALL_EN.match(said):
        return "alles"
    if QUIT_MORPH.match(said) or QUIT_MORPH_EN.match(said):
        return "dirigent"
    return None


# The answer to "Nur mich, oder alles?". It is only understood if the whole sentence consists of it:
# "Öffne alles in Word" is a new task
_QUIT_NOT_ONLY = re.compile(
    r"\b(?:nicht|not)\s+(?:nur|bloss|just|only)\s+(?:dich|mich|du|you|yourself|me)\b"
)
_QUIT_NOT_ALL = re.compile(
    r"\b(?:(?:aber\s+)?nicht\s+(?:alles|die\s+app|beides)|not\s+(?:everything|all(?:\s+of\s+it)?|"
    r"the\s+app|both))\b"
)
_QUIT_ALL = re.compile(
    r"\b(?:alles(?:\s+zusammen)?|beides|beide|das\s+ganze|(?:auch\s+)?(?:die|deine|"
    r"the)\s+(?:ganze\s+|whole\s+|entire\s+)?(?:app|programm|program|thing)(?:\s+(?:auch|too|"
    r"as\s+well|mit))?|komplett|ganz|vollständig|everything|both(?:\s+of\s+(?:them|you))?|"
    r"all(?:\s+of\s+(?:it|them|you))?|the\s+lot|completely|entirely|(?:das|the)\s+(?:zweite|"
    r"second)(?:\s+one)?|zweiteres|letzteres|the\s+latter)\b"
)
_QUIT_MORPH = re.compile(
    r"\b(?:(?:nur|bloss|einfach|just|only)\s+)?(?:dich(?:\s+(?:selbst|selber|allein|alleine))?|"
    r"du(?:\s+(?:selbst|allein))?|mich|yourself|you(?:\s+(?:alone|only))?|me|morph|(?:sie|"
    r"sich)(?:\s+(?:selbst|selber|allein|alleine))?|den\s+(?:assistenten|helfer)|die\s+figur|"
    r"the\s+(?:assistant|figure|helper))\b(?:\s+(?:only|nur|allein))?|"
    r"\b(?:nur|just|only)\s+(?:das|that|eins|eines|one)\b|\b(?:das|the)\s+(?:erste|"
    r"first)(?:\s+one)?\b|\bersteres\b|\bthe\s+former\b"
)
_QUIT_NOTHING = re.compile(
    r"\b(?:gar\s+nichts|nichts(?:\s+davon)?|kein(?:e?s)?(?:\s+von\s+beiden)?|weder\s+noch|"
    r"doch\s+nicht|lieber\s+nicht|nothing(?:\s+at\s+all)?|neither(?:\s+of\s+them)?|"
    r"none(?:\s+of\s+(?:it|them))?|never\s?mind|cancel|abbrechen|vergiss\s+(?:es|das)|"
    r"forget\s+(?:it|that)|"
    r"lass(?:\s+(?:es|das))?(?:\s+(?:sein|gut\s+sein))?|leave\s+it|bleib(?:\s+(?:an|da|hier|so))?|"
    r"stay(?:\s+(?:on|here))?|(?:bitte\s+)?nicht|don\s?t|do\s+not|nein|nee|nö|nope|no|"
    r"egal\s+lass)\b"
)
_QUIT_FILLER = frozenset(
    """
        ja jo jep jawohl yes yeah yep sure ok okay gut klar genau also dann mal bitte danke halt
        einfach jetzt please thanks thank now just then well hm na äh oh und and mach mache beende
        beenden schliess schliesse schliessen schalte schalt ausschalten ausmachen machen fahren
        zumachen zu aus ab runter herunter fahr quit exit close shut turn switch off down it es das
        that kill end stop i mean meine ich want will wollte only nur egal whatever do so selbst
        """.split()
)


def quit_answer(text: str, wake_words: Sequence[str] = ()) -> str:
    """What the user says to "Nur mich, oder alles?": "dirigent" (only Morph), "alles", "nichts" or
    "" (no answer to it). A mere "Ja" means what Morph said first: only itself. If Morph hears
    its own "Nur mich, oder alles?", both are in it, and it means nothing. wake_words: "Nur
    Morph" is only Morph too.
    """
    names = {norm(word) for word in wake_words if norm(word)}
    names |= WAKE_VARIANTS if "morph" in names else set()
    said = norm(text)
    for word in names:
        said = re.sub(rf"\b{re.escape(word)}\b", "dich", said)
    # "Beenden Sie alles": here "Sie" is no choice
    said = re.sub(r"\b(beenden|machen|schalten|schliessen|fahren)\s+sie\b", r"\1", said)
    # "Alles klar" is no choice
    if (
        len(said.split()) > 9
        or not said
        or re.search(
            r"\balles\s+(?:klar|gut|okay|ok|super|bestens)\b|\ball\s+(?:right|good|clear|fine)\b",
            said,
        )
    ):
        return ""
    rest, everything = _QUIT_NOT_ONLY.subn(" ", said)
    rest, only_morph = _QUIT_NOT_ALL.subn(" ", rest)
    rest, hits = _QUIT_ALL.subn(" ", rest)
    everything += hits
    rest, hits = _QUIT_MORPH.subn(" ", rest)
    only_morph += hits
    rest, nothing = _QUIT_NOTHING.subn(" ", rest)
    if any(word not in _QUIT_FILLER for word in rest.split()) or everything and only_morph:
        return ""
    return (
        "alles"
        if everything
        else "dirigent"
        if only_morph
        else "nichts"
        if nothing
        else "dirigent"
        if is_yes_to_offer(text) or said in ("egal", "whatever")
        else ""
    )


# What Whisper invents out of silence or noise: in mode "immer" never a task
HALLUCINATION = re.compile(
    r"untertitel (?:im auftrag|der amara|von |by )|amara\.org|^(?:copyright|©)|vielen dank f(?:ü|"
    r"ue)rs zuschauen|"
    r"danke f(?:ü|ue)rs zuschauen|^bis zum nächsten mal|(?:den |meinen |"
    r"unseren )kanal\w* (?:zu )?abonnier|"
    r"thank you for watching|^(?:vielen )?dank(?:e)?(?: schön)?$|^tschüss$",
    re.I,
)


# English: in silence Whisper likes to invent "Thank you." or "You"
HALLUCINATION_EN = re.compile(
    r"^(?:thank you|thank you so much|thanks|you|bye|bye bye)$|thanks for watching|subtitles by|"
    r"please subscribe|like and subscribe|transcribed by|see you (?:next time|in the next video)",
    re.I,
)


def is_hallucination(text: str) -> bool:
    return bool(
        HALLUCINATION.search(norm(text))
        or HALLUCINATION.search(text.strip().lower())
        or HALLUCINATION_EN.search(norm(text))
    )


# "Ordne die Chrome-Fenster nebeneinander", "Kachle alle Fenster auf dem linken Bildschirm", "Ordne
# die Helfer an"
ARRANGE_VERB = re.compile(
    r"^(?:ordne|ordnen|kachle|kachel|kacheln|verteil|verteile|leg|lege|stell|stelle)\b\s*"
)
ARRANGE_SCREEN = re.compile(
    r"\s*\b(?:auf|am)\s+(?:dem\s+|den\s+)?("
    + _POSITION
    + r"|ersten|zweiten|diesen|diesem|anderen|hauptbildschirm|"
    r"haupt)\s*(?:bildschirm|monitor)?\b"
)
ARRANGE_LAYOUT = (
    ("nebeneinander", "nebeneinander"),
    ("untereinander", "untereinander"),
    ("übereinander", "untereinander"),
    ("drittel", "drittel"),
    ("drei spalten", "drittel"),
    ("raster", "raster"),
    ("gekachelt", "raster"),
)
HELPER_WORDS = {
    "helfer",
    "helferfenster",
    "schwarm",
    "schwarmfenster",
    "helfer fenster",
    "schwarm fenster",
}


def arrange_in(said: str, knows_target: Callable[[str], object]) -> Command | None:
    """Fixed command "ordnen": parts = (layout, screen word, names...).

    No names: all windows; ("helfer",): the windows of the swarm. Only if windows or a layout are
    mentioned (otherwise: "Leg eine Datei an").
    """
    match = ARRANGE_VERB.match(said)
    if not match:
        return None
    rest = said[match.end() :]
    screen = ""
    if on_screen := ARRANGE_SCREEN.search(rest):
        screen, rest = on_screen[1], (rest[: on_screen.start()] + " " + rest[on_screen.end() :])
    layout = next((known for word, known in ARRANGE_LAYOUT if word in rest), "")
    for word, _ in ARRANGE_LAYOUT:
        rest = rest.replace(word, " ")
    rest = re.sub(r"\b(?:im|in|als|einem|an|auf|bitte|mir|mal)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    words = rest.split()
    if not (
        layout
        or screen
        or any(
            each.endswith(("fenster", "helfer")) or each in ("schwarm", "browser") for each in words
        )
    ):
        return None
    if not layout and not match[0].startswith(("ordne", "ordnen", "kachel", "kachle", "verteil")):
        return None  # "leg" and "stell" only with a layout
    rest = re.sub(r"^(?:die|alle|meine|den|das)\s+", "", rest)
    rest = re.sub(r"\s*(?:fenster|browserfenster|browser)$", "", rest).strip()
    if rest in HELPER_WORDS or rest.removesuffix("fenster").strip() in HELPER_WORDS:
        return Command("ordnen", said, (layout or "raster", screen, "helfer"))
    if rest in ("", "alle", "die", "alles", "offenen", "die offenen", "alle offenen"):
        return Command("ordnen", said, (layout or "raster", screen))
    names = [name.strip() for name in re.split(r"\s*(?:,|\bund\b)\s*", rest) if name.strip()]
    names = [
        re.sub(r"^(?:die|den|das)\s+", "", name).removesuffix(" fenster").strip() for name in names
    ]
    if not names or len(names) > 6 or not all(knows_target(name) for name in names):
        return None
    return Command("ordnen", said, (layout or "raster", screen, *names))


LEFT_RIGHT = re.compile(
    r"^(?:(?:mach|stell|stelle|leg|lege|pack|schieb|tu|"
    r"setz)\s+)?(.+?)\s+(?:nach\s+)?links\s+(?:und\s+)?(.+?)\s+(?:nach\s+)?rechts$"
)


@dataclass(frozen=True)
class Command:
    # stopp, beenden (parts: "dirigent" or "alles"), weiter, schlaf, wischen, vorlesen, kosten, weg,
    # modell, schnell, denken, schliessen, oeffnen, anordnen, ohr (parts: "immer", "frei", "morph"
    # or "taste"), ordnen (parts: layout, screen, names...), schwarm (parts: the task word for
    # word), schwarm_zu, schwarm_weg (parts: api, abo, gemini or agy), schwarm_modell (parts: haiku,
    # sonnet or opus), zahlwoerter (parts: "an" or "aus"), karten (parts: "immer", "wichtig",
    # "erklaert" or "knapp"),
    # stoppuhr (parts: "an" or "aus"), videomodus (parts: "an" or "aus"), sprache (parts: "de" or
    # "en"), aussehen (parts: "dunkel", "hell" or "klassisch"), groesse (parts: see size_in), sofort
    # (parts: see quick_actions.command_in), arbeitsschirm (parts: "links", "oben", "rechts unten",
    # "haupt" or "maus"), abseits (parts: "weg", "her" or which screen), kontingent, chat (parts:
    # see chat_command), frei, leer
    kind: str
    text: str = ""
    parts: tuple = field(default=())


def norm(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


_UHM = re.compile(
    r"(?:^|(?<=[\s,.!?…]))(?:ä+h+m?|ö+h+m+|e+hm+|h+m+|uh+m?(?![\s-]*huh)|erm)(?![\w-])[\s,.…]*|"
    r"^um,\s+",
    re.I,
)


def without_uhm(text: str) -> str:
    """ "Ähm, wie spät ist es?" means "Wie spät ist es?": no fixed sentence is to fail because of a
    filler sound, and no "Ähm, ja" at a card is to count as a wish. If the sentence consists only
    of that, it stays as it is.
    """
    short = _UHM.sub("", text).strip()
    return short if re.search(r"\w", short) else text


def stop_at_start(text: str) -> bool:
    """For what was transcribed along (emergency stop before the end of the sentence): only "Stopp"
    or a sentence that begins with "Stopp". "Halt" and "Hör auf" only as a whole sentence ("Halt
    das Fenster fest", "Hör auf Morph" are no stops).
    """
    said = norm(text)
    words = said.split()
    # never "Stop-Uhr", "Stop watch", "Stop the video mode"
    never = ("uhr", "watch", "stopwatch", "video", "film", "recording")
    # "Stopp Buch aus", also as the early part "Stopp Buch"
    if TOLERANT.match(said) or (len(words) > 1 and words[1] in NO_STOP_BEFORE):
        return False
    return bool(said) and (
        said in STOP
        or (
            words[0] in ("stopp", "stop") and not any(word.startswith(never) for word in words[1:4])
        )
    )


# That is what people call when something goes wrong: "Nein, stopp!", "Oh nein, stopp", "Warte mal,
# stopp", "Okay stopp, das ist der falsche Chat"
_BEFORE_STOP = frozenset(
    """
        nein ne nee nö oh ach ey hey he hallo äh moment warte wart mal bitte jetzt sofort okay ok
        gut ja doch aber halt ich sage sagte sag no nope wait please now just i said say scheisse
        scheiss shit fuck verdammt mist morph morph dirigent alter alte bro brudi bruder digga
        digger diggah dude mate buddy junge man mann mensch kumpel boah whoa woah wow gott god eh
        och komm einfach fucking verdammte
        """.split()
)
_STOP_MISHEARD = {"stoppt": "stopp", "stoppe": "stopp", "stoppen": "stopp", "stops": "stop"}
_HALT_WRONG = re.compile(
    r"^halt\s+(?:falsch\w*|nicht\b|nein\b|das\s+ist\s+(?:falsch\w*|der\s+falsche|die\s+falsche|"
    r"das\s+falsche))"
)


# "Hör auf zu klicken", "Hör jetzt sofort auf", "Hör auf mit dem Scheiss". Never "Hör auf mich" and
# "Hör auf Lea": that means listening. And never what is only about its talking or asking: it does
# not stop for that
_CEASE = re.compile(
    r"^höre?\s+(?:(?:jetzt|sofort|bitte|mal|doch|endlich|verdammt|einfach)\s+)*auf(?:\s+(?:jetzt|"
    r"sofort|bitte|endlich|damit)\b|\s+(?:mit\s+(?!(?:de[mnr]|diese\w*|deine\w*)$)\w|zu\s+\w{4})|"
    r"$)"
)
_ONLY_THE_TALKING = re.compile(
    r"\b(?:\w*frag\w*|\w*rede[nt]?|gerede|sprechen|labern|gelaber|quatschen|bestätig\w*)\b"
)
_DO_NOT_SEND = re.compile(
    r"^(?:(?:nein|halt|stopp|morph|no|bitte|please|noch)\s+)*(?:nicht\s+(?:ab)?(?:schicken|"
    r"senden)|(?:schick|sende?)(?:\s+(?:es|das|sie))?\s+(?:noch\s+)?nicht(?:\s+ab)?|(?:don\s?t|"
    r"do\s+not)\s+send(?:\s+(?:it|that|this))?)(?:\s+(?:bitte|please|yet))?$"
)


def do_not_send(text: str) -> bool:
    """ "Nicht abschicken!", called in the middle of the work: Morph stops.

    As a call to Claude, Claude would only learn of it after the action that is running right now,
    and that one perhaps sends.
    """
    return bool(_DO_NOT_SEND.match(norm(text)))


def means_stop(text: str) -> bool:
    """Does the user want Morph to stop while it is working or talking?

    Like stop_at_start, only that what slips out in such a moment may stand before it. Rather
    stopped once too often than once too rarely. "Stop asking" means the opposite
    (free_hand.stop_asking).
    """
    if stop_asking(text):
        return False
    words = [_STOP_MISHEARD.get(word, word) for word in norm(text).replace("ß", "ss").split()]
    if _HALT_WRONG.match(" ".join(words)):
        return True
    for i in range(min(len(words), 6)):
        if (
            stop_at_start(rest := " ".join(words[i:]))
            or _CEASE.match(rest)
            and not _ONLY_THE_TALKING.search(rest)
        ):
            return True
        if words[i] not in _BEFORE_STOP:
            return False
    return False


# Nothing new comes after it: "Stopp das Interview", "Stopp die Bewegung", "Stopp, du Idiot"
_WHAT_RUNS = re.compile(
    r"^(?:mit\s+)?(?:(?:das|dem|die|der|den|dein\w*|diese\w*|the|this|that|your)\s+)?(?:interview|"
    r"gespräch|abfragen|abfragerei|üben|übung|reden|gerede|erklären|erklärung|erklärerei|bewegung|"
    r"animation|modell|drehen|arbeit|auftrag|quatsch|mist|"
    r"unsinn|scheiss|explanation|motion|model|talking|task|nonsense)$|^(?:du\s+)?(?:idiot|depp|"
    r"trottel|dummkopf|esel)$|^(?:ist\s+)?(?:schluss|genug|ruhe)(?:\s+damit)?$|^reicht\s+s$|"
    r"^enough$"
)
_ON_THE_SIDE = re.compile(
    r"^(?:(?:und|and|ja|jetzt|sofort|bitte|mal|doch|endlich|einfach|now|please|just|damit)\s+)+|"
    r"(?:\s+(?:jetzt|sofort|bitte|mal|doch|endlich|danke|wieder|now|please|thanks))+$"
)


def only_wants_to_stop(text: str) -> bool:
    """ "Nein, stopp", "Stopp, vergiss es", "Stopp, ich mach das selber", "Stopp das Interview": the
    user only wants Morph to stop. "Stopp, falsche Sitzung" and "Stopp, nimm die andere" still
    demand something after it.
    """
    words = list(re.finditer(r"\w+", text))
    stop = next(
        (
            match
            for match in words[:6]
            if means_stop(text[match.start() :])
            and _STOP_MISHEARD.get(match[0].lower(), match[0].lower())
            not in _BEFORE_STOP - {"halt"}
        ),
        None,
    )
    if stop is None or not means_stop(text):
        return False
    rest = text[stop.end() :]
    # "Hör auf zu klicken", "Hör jetzt auf mit dem Scheiss": what to stop with still belongs to it
    if stop[0].lower() in ("hör", "höre", "halt"):
        rest = re.sub(
            r"^(?:\s+(?:jetzt|sofort|bitte|mal|doch|endlich|verdammt|einfach))*\s+(?:auf|"
            r"an)\b(?:\s+damit\b|\s+(?:mit|zu)\s(?:(?!\s+(?:und|and|sondern)\s)[^,.;:!?\n])*)?",
            "",
            rest,
            flags=re.I,
        )
    for part in re.split(r"[,.;:!?\n]+", rest):
        said = _ON_THE_SIDE.sub("", _ON_THE_SIDE.sub("", norm(part)))
        if said and not (
            said in STOP
            or said in DISCARD
            or all(word in _BEFORE_STOP or word in ("stopp", "stop") for word in said.split())
            or _WHAT_RUNS.match(said)
            or _REFUSAL.match(said)
            or LEAVE_IT.match(said)
            or BE_QUIET.match(said)
            or THANKS.match(said)
            or only_acknowledges(said)
            or i_do_it_myself(part)
        ):
            return False
    return True


def from_wake_word(text: str, wake_words: Sequence[str]) -> str | None:
    """From the last wake word anywhere in the sentence on, otherwise None: "und die Hefe Morph,
    was heisst das" becomes "Morph, was heisst das". Only for recordings in which Morph itself
    could still be heard when the user addressed it.
    """
    words = text.strip().split()
    i = next(
        (
            i
            for i in range(len(words) - 1, -1, -1)
            if without_wake_word(words[i], wake_words) is not None
        ),
        None,
    )
    return None if i is None else " ".join(words[i:])


# this may stand before Morph's name
GREETING = ("hey", "hej", "he", "ok", "okay", "hallo", "hei", "so", "hi", "hello")
# this only if the user really addresses Morph: "Du Morph, was steht da?", not "Und Morph hat
# gestern ..."
ADDRESSING = ("du", "ja", "und", "also")


def without_wake_word(text: str, wake_words: Sequence[str]) -> str | None:
    """What comes after the wake word, or None.

    Tolerates mishearings ('Javis', 'Jarvice') and 'hey' before it. "Ja, Morph" means "Morph, ja".
    """
    words = text.strip().split()
    for i in range(min(2, len(words))):
        word, before = norm(words[i]), norm(words[0]) if i else ""
        if i == 1 and before not in GREETING + ADDRESSING:
            break
        count = (
            1
            if "morph" in wake_words and word in WAKE_VARIANTS
            else naming.words_of_name(
                [word, *(norm(following) for following in words[i + 1 : i + 2])], 0, wake_words
            )
        )
        if (
            count
            and before in ADDRESSING
            and words[i + count :]
            and words[i + count - 1][-1:] not in ",.:;!?"
        ):
            return None
        if count:
            return " ".join(words[i + count :]).lstrip(" ,.:;!?") or (
                "ja" if before == "ja" else ""
            )
    return None


# Answers to a card in the user's own words: only whole sentences, without filler words. "Ja" or
# "Okay" alone is not enough, it needs a word that means acting ("mach", "schick", "go"), or a clear
# consent ("passt"). Mishearings are never tolerated here, unlike with "abschicken".
_GOOD = (
    r"(?:sieht(?:\s+(?:alles|sehr|gut|super|perfekt|schön|prima|toll|top|ok|okay|"
    r"richtig))+\s+aus|ja|jawohl|jo|jep|ok|okay|gut|sehr|ist|sieht|alles|klar|perfekt|super|"
    r"schön|genau|stimmt|richtig|prima|top|toll|in|ordnung|yes|yeah|yep|sure|great|nice|good|"
    r"fine|right|perfect|looks|correct|alright)"
)
# "Sehr schick" praises the draft, it does not send it
_DO_IT = (
    r"(?:mach|machs|mach\s+(?:das|es|s)|schick\s+(?:das|es|s|sie)(?:\s+ab)?|schick\s+ab|"
    r"(?<!sehr )(?<!ist )(?<!sieht )(?<!super )(?<!richtig )(?<!toll )(?<!schön )schick|"
    r"sende?(?:\s+(?:das|es|sie))?|senden|(?:leg\s+)?los|los\s+geht\s?s|go|go\s+ahead|"
    r"do\s+it|send\s+(?:it|that)|freigeben)"
)
# never "los" alone: "lass" sounds like that too
YES_DO_IT = re.compile(
    rf"^(?:(?:{_GOOD}|passt)\s+)+{_DO_IT}$|^(?:ja\s+)?(?:passt|einverstanden)$|^(?:mach\s+(?:das|"
    rf"es)|leg\s+los|los\s+geht\s?s|freigeben|senden|do\s+it)$"
)
# only if the card is about deleting
YES_DELETE = re.compile(
    r"^(?:ja\s+|ok\s+|okay\s+|yes\s+)*(?:lösch(?:e|en)?(?:\s+(?:das|es|sie|ihn))?|"
    r"delete(?:\s+(?:it|that|them))?)$"
)
DELETE_CARD = re.compile(r"lösch|entfern|papierkorb|delet|remove|trash", re.I)
# never "halt" and "doch": "doch nicht"
_CARD_FILLER = re.compile(
    r"\b(?:bitte|mal|jetzt|gern|gerne|einfach|also|dann|so|endlich|(?<=mach )schon|please|now)\b"
)
ALMOST_YES = re.compile(rf"^(?:(?:{_GOOD}|mach|weiter|passt|continue)\s*)+$")
_NO = r"nein|nee+|ne|nö|nope|no|halt|falsch|wrong|cancel"
NO_IN_FRONT = re.compile(
    rf"^(?:{_NO})\b|^(?:lass|vergiss)\s+(?:es|das|mal|gut)\b|^(?:weg\s+damit|anders|doch\s+anders|"
    rf"forget\s+it|never\s*mind)\b"
)
WAIT = re.compile(
    r"^(?:(?:halt\s+)?(?:warte?|moment|sekunde|augenblick)(?:\s+(?:kurz|mal|noch|schnell|bitte|"
    r"einen?|moment|sekunde))*|eine?n?\s+(?:moment|augenblick|sekunde)(?:\s+(?:noch|bitte))*|"
    r"kurz\s+warten|noch\s+nicht|"
    r"wait(?:\s+(?:a\s+)?(?:moment|second|minute|sec))?|(?:hold|hang)\s+on(?:\s+(?:a\s+|"
    r"one\s+)?(?:moment|second|minute|sec))?|(?:one|just\s+a)\s+(?:moment|second|sec|minute)|"
    r"not\s+yet|pause)$"
)
BRAKE = re.compile(
    r"\b(?:nein|nee|ne|nicht|nö|niemals|nie|kein\w*|abbruch|brich|hör(?:e)?\s+(?:\w+\s+)?auf|"
    r"zurück|weg\s+damit|schei(?:ss|ß)e?|mist|shit|fuck|oh\s+gott|oje|oh\s+je|ups|oops|undo|"
    r"go\s+back|no|not|never|nope|stopp|stop|halt|warte?|moment|falsch\w*|abbrechen|lass\s+(?:es|"
    r"das|mal)|vergiss\s+es|don\s?t|wait|cancel|hold\s+on)\b"
)
_NO_LEAD_IN = re.compile(
    rf"^(?:(?:{_NO}|stopp?|anders|doch|bitte|please|ja|aber|but|lieber|nicht\s+so)\b\s*)+"
)
# After the no comes nothing the user wants differently: that is final, no wish for the draft
_REFUSAL = re.compile(
    r"^(?:auf\s+(?:gar\s+)?keinen\s+fall|niemals|nie(?:\s+im\s+leben)?|(?:ganz\s+)?(?:sicher|"
    r"bestimmt)\s+nicht|(?:blo(?:ss|\u00df)|besser|lieber)\s+nicht|kommt\s+nicht\s+in\s*frage|"
    r"hör\s+auf(?:\s+damit)?|"
    r"(?:das\s+(?:mache?|schicke?|erledige)\s+ich|ich\s+(?:mache?|schicke?|erledige)\s+(?:das|"
    r"es))\s+(?:lieber\s+)?selb(?:st|er)|(?:absolutely|definitely|certainly)\s+not|"
    r"(?:way\s+)?never(?:\s+ever)?|leave\s+it|"
    r"i\s?(?:ll|will)\s+do\s+(?:it|that)\s+myself|(?:verwirf|vergiss|forget)\s+(?:about\s+)?(?:es|"
    r"das|den\s+entwurf|it|that)|brich\s+(?:es\s+|das\s+)?ab|(?:nicht|"
    r"nichts)\s+(?:ab)?(?:schicken|senden)|"
    r"i\s+do\s?n\s?t\s+want\s+(?:it|that|this))(?:\s+(?:bitte|danke|please|thanks))?$"
)
_ONLY_NO = re.compile(
    r"^(?:(?:das|es|jetzt|noch|gar|will|möchte|ich|doch|so|schnell|mach|passt|abschicken|senden|"
    r"send|it|that|do|don|t|not|nicht|ab|schick|now)\b\s*)+$"
)


def is_question(text: str) -> bool:
    """ "Abschicken?", "Passt das?": whoever asks has not agreed yet.

    A question mark anywhere in the sentence is enough.
    """
    return "?" in text


def approval_word(text: str, card: str = "") -> str:
    """'ja', 'nein', 'warte' or ''. Only whole, short sentences from the list count as a yes, never
    a word in the middle of a dictation and never a question. Small mishearings ("ab schicken",
    "abschicke") are tolerated; a "nicht" or "nein" always discards, also with a sentence after
    it.

    card: what is on the card. "Lösch es" is a yes only where it is about deleting, otherwise it
    means the draft.
    """
    said = norm(text)
    # "Mach selber, frag nicht" is a yes in spite of the "nicht"
    if (
        not is_question(text)
        and (said in SEND or (DELETE_CARD.search(card) and YES_DELETE.match(said)))
        or do_it_yourself(text) == "ja"
    ):
        return "ja"
    # "Das mach ich selber": no wish for the draft, the user wants to do it themselves
    if i_do_it_myself(text):
        return "nein"
    if WAIT.match(said):
        return "warte"
    if (
        said in DISCARD
        or NO_IN_FRONT.match(said)
        or _REFUSAL.match(_NO_LEAD_IN.sub("", said))
        or (
            len(said) <= 30
            and (
                re.search(r"\b(nicht|nein|nö|stopp|abbrechen|verwerf)", said)
                or re.search(r"\b(?:no|not|don t|dont|cancel|discard|abort|stop)\b", said)
            )
        )
    ):
        return "nein"
    if is_question(text):
        return ""
    # "Mach es trotzdem" is written like that on the card
    if (
        YES_DO_IT.match(bare := re.sub(r"\s+", " ", _CARD_FILLER.sub(" ", said)).strip())
        or YES_ANYWAY.match(bare)
        or bare in SEND_FUZZY
    ):
        return "ja"
    if len(said) <= 30:
        if difflib.get_close_matches(said, list(DISCARD_FUZZY), n=1, cutoff=0.8):
            return "nein"
        # "Ja, schick das an Tom" changes the recipient
        if not re.search(r"\b(?:an|to)\s+\w", said) and difflib.get_close_matches(
            said.replace(" ", ""), [known.replace(" ", "") for known in SEND_FUZZY], n=1, cutoff=0.8
        ):
            return "ja"
    return ""


CARRY_ON = frozenset(
    """
        ja jo jep ok okay gut super passt perfekt danke genau mach machs los weiter weitermachen
        schön toll prima klar alles das es so bitte abschicken senden yes yeah yep sure good great
        fine thanks go ahead do it
        """.split()
)


# the opposite of "Lass es"
LET_IT_RUN = re.compile(
    r"^(?:ja\s+)?(?:lass\s+(?:(?:es|das|ihn|ruhig|mal|nur|einfach)\s+)*laufen|let\s+it\s+run|"
    r"continue|go\s+on|carry\s+on|keep\s+going)$"
)


def is_unclear(text: str) -> bool:
    """Every sentence that does not clearly mean "Mach weiter" ("Der Anhang", "Ja, schick das an
    Tom", "Passt das?") while something runs off by itself: rather stop and ask, however long it
    is. What Whisper invents out of noise does not count, a question always does.
    """
    words = norm(text).split()
    if do_it_yourself(text) == "ja":  # also as a request: "Kannst du bitte aufhören zu fragen?"
        return False
    if words and is_question(text):
        return True
    # "Ja, sieht gut aus", "Frag nicht immer": the user wants it to go on
    if is_easy_yes(text) or do_it_yourself(text) == "frag":
        return False
    return (
        bool(words)
        and not LET_IT_RUN.match(norm(text))
        and approval_word(text) != "ja"
        and not is_hallucination(text)
        and (
            not all(word in CARRY_ON for word in words)
            or all(word in ("alles", "das", "es", "so", "bitte", "do", "it") for word in words)
        )
    )


def brakes(text: str) -> bool:
    """For everything that would go on by itself (countdown, time to think): here one word anywhere
    in the sentence is enough, because stopping only makes it safer ("Nein, schreib Dienstag",
    "Ich will das doch nicht senden").
    """
    # the "nicht" in "Frag nicht" is about the asking
    if LET_IT_RUN.match(norm(text)) or do_it_yourself(text) in ("ja", "frag"):
        return False
    return approval_word(text) in ("nein", "warte") or bool(BRAKE.search(norm(text)))


def almost_yes(text: str) -> bool:
    """ "Ja", "Okay", "Sieht gut aus": consent, but no order to send.

    "Abschicken?" too: the recognition sometimes hears a question where there was none. Then Morph
    says what is still missing.
    """
    return (
        bool(ALMOST_YES.match(re.sub(r"\s+", " ", _CARD_FILLER.sub(" ", norm(text))).strip()))
        or is_question(text)
        and approval_word(text.replace("?", " ")) == "ja"
    )


EASY_YES = re.compile(
    rf"^(?:(?:{_GOOD}|passt|einverstanden|mach(?:s|\s+(?:das|es))?|do\s+it|go(?:\s+ahead)?)\s*)+$"
)
_AGREED = re.compile(
    r"\b(?:ja|jawohl|jo|jep|ok|okay|mach|machs|einverstanden|passt|yes|yeah|yep|sure|do it|go)\b"
)


def is_easy_yes(text: str) -> bool:
    """Is that enough as a yes to a card while the key is held?

    "Ja", "Okay", "Mach", also with trimmings ("Ja, sieht gut aus"). Never a question, never mere
    praise ("Sieht gut aus", "Alles klar") and never a sentence with something after it ("Ja, aber
    an Tom").
    """
    said = re.sub(r"\s+", " ", _CARD_FILLER.sub(" ", norm(text))).strip()
    return not is_question(text) and bool(EASY_YES.match(said)) and bool(_AGREED.search(said))


YES_ANYWAY = re.compile(
    r"^(?:(?:ja|jo|ok|okay|yes|doch)\s+)*(?:(?:mach|tu|schick|sende?)\s+(?:es|das|sie|"
    r"ihn)(?:\s+ab)?\s+trotzdem(?:\s+ab)?|trotzdem\s+(?:machen|abschicken|senden)|(?:do|"
    r"send)\s+(?:it|that)\s+anyway|go\s+ahead\s+anyway)$"
)


# The user is getting impatient: a yes is probably meant, but was not said. The card stays instead
# of Claude bringing the same one again
_URGES = re.compile(
    r"^(?:(?:ja+|doch|man|mann|mensch|boah|ey|hey|na|och|oh|verdammt|bitte|"
    r"jetzt)\s+)*(?:(?:ich\s+hab(?:e)?|hab(?:e)?\s+ich)(?:\s+(?:doch|schon|dir|gerade|eben|"
    r"bereits|ja))*\s+gesagt|sag(?:e)?\s+ich\s+doch|das\s+machst\s+du|du\s+machst\s+das|"
    r"passt\s+schon?|ja+\s+doch|doch|los|"
    r"mach(?:\s+(?:schon|hin|vorwärts|endlich))+|wird\s?s\s+bald|(?:i\s+)?(?:already\s+)?(?:said|"
    r"told\s+you)\s+yes|come\s+on|hurry(?:\s+up)?|you\s+do\s+it)(?:\s+(?:jetzt|endlich|schon|mann|"
    r"man))*$"
)


def urges(text: str) -> bool:
    return bool(_URGES.match(norm(text)))


def is_yes_with_name(text: str) -> bool:
    """Is what comes after the wake word a whole, clear sentence that may approve a waiting card
    also without the talk key ("mach es trotzdem", "mach selber", "ja, mach", "schick es ab")? A
    mere "Ja", "Passt" or a mishearing is never enough here.
    """
    said = re.sub(r"\s+", " ", re.sub(r"\b(?:bitte|jetzt|please|now)\b", " ", norm(text))).strip()
    return not is_question(text) and (
        bool(YES_ANYWAY.match(said))
        or do_it_yourself(text, exact=True) == "ja"
        or (
            (said in SEND or bool(YES_DO_IT.match(said)))
            and not re.fullmatch(r"(?:ja )?(?:passt|einverstanden)|send|submit|confirm", said)
        )
    )


_MEANT = (
    r"(?:(?:ja|jo|jep|yes|yeah|yep)\s+)?(?:(?:ganz\s+)?(?:genau|richtig|stimmt|korrekt|"
    r"exakt)|exactly|right|correct|that\s?s\s+right)"
)
# "Das habe ich" and "Das war's" alone are also just said in the room
YES_EXACTLY = re.compile(
    rf"^(?:(?:ja|jo|jep|yes|yeah|yep|{_MEANT})\s+)?(?:{_MEANT}|(?:genau\s+)?(?:das|den|die|dies|"
    rf"so)\s+(?:(?:meinte|meine)(?:\s+ich)?|(?:habe?\s+ich|war)(?:\s+(?:s|"
    rf"es))?(?:\s+so)?\s+(?:gemeint|gesagt))|(?:exactly\s+)?(?:that\s?s|that\s+is|"
    rf"that\s+was)\s+(?:exactly\s+)?(?:what\s+i\s+(?:meant|said)|it|the\s+one))(?:\s+(?:bitte|"
    rf"please))?$|^(?:ja|jo|jep|{_MEANT})\s+(?:das|so)\s+war\s+(?:s|es)$"
)
# Without the key and without the wake word a video is heard too: there only a distinct yes counts,
# never "Okay", "Right", "Stimmt" or "That's it"
_YES_WORD = r"(?:ja|jo|jep|yes|yeah|yep)"
SHORT_YES = re.compile(
    r"^(?:ja|jawohl|yes)(?:\s+(?:bitte|gern|gerne|klar|mach(?:s|\s+das|\s+es)?|please|do\s+(?:it|"
    r"that)|go\s+ahead))*$|^(?:genau|exactly)(?:\s+(?:bitte|please))?$"
)
MEANT = re.compile(r"\b(?:meinte|meine|gemeint|meant)\b")
I_MEANT = re.compile(r"^\s*(?:ich\s+meinte|i\s+meant)\b[\s,.:!]*(.{3,})$", re.I | re.S)
NO_TO_OFFER = re.compile(
    r"^(?:nein|nee|nö|ne|no|nope)(?:\s+(?:danke|thanks|nicht|nein|(?:bitte|lieber|doch|jetzt|"
    r"besser|gerade|grad|heute|im\s+moment|momentan|mach\s+(?:das|es))\s+nicht|"
    r"auf\s+(?:gar\s+)?keinen\s+fall|vergiss\s+(?:es|das)|no|don\s?t|please\s+don\s?t|"
    r"don\s?t\s+do\s+(?:that|it)|never\s+mind|leave\s+it|das\s+meinte\s+ich\s+nicht|"
    r"so\s+meinte\s+ich\s+(?:das|es)\s+nicht|that\s?s\s+not\s+what\s+i\s+meant|lass\s+(?:es|das|"
    r"mal)))?$|^das\s+meinte\s+ich\s+nicht$"
)
NO_BUT = re.compile(
    r"^\s*(?:nein|nee|nö|no|nope)\b[\s,.!]*(?:(?:ich\s+mein(?:t)?e|i\s+mean(?:t)?|"
    r"sondern)\b[\s,.:!]*)(.{3,})$",
    re.I | re.S,
)


RATHER_NOT = re.compile(
    r"^(?:(?:doch|lieber|bitte|besser|jetzt|noch|gerade|grad|heute|im\s+moment|momentan)\s+nicht|"
    r"nicht\s+(?:jetzt|gerade|heute|im\s+moment)|lass\s+mal|später(?:\s+vielleicht)?|"
    r"vielleicht\s+später|muss\s+nicht\s+sein|brauche?\s+ich\s+nicht|rather\s+not|"
    r"not\s+(?:right\s+)?now|not\s+(?:today|yet)|(?:maybe\s+)?later)$"
)
_TIME_WORD = re.compile(
    r"\b(?:jetzt|gerade|grad|heute|moment|momentan|noch|später|now|today|yet|later)\b"
)


def is_rather_not(text: str) -> bool:
    """ "Lieber nicht", "Später": to "Soll ich das tun?" a no.

    Not to "Meinten Sie ...?", there a no would carry out the sentence word for word.
    """
    return bool(RATHER_NOT.match(norm(text)))


def is_only_later(text: str) -> bool:
    """A no only for the moment: "Nein, jetzt nicht", "Gerade nicht", "Später".

    It says nothing about the matter itself.
    """
    return (no_to_offer(text) == "" or is_rather_not(text)) and _TIME_WORD.search(
        norm(text)
    ) is not None


def no_to_offer(text: str) -> str | None:
    """None: no no.

    "": a mere no. Otherwise what the user wants instead ("Nein, ich meinte Seite 14").
    """
    if match := NO_BUT.match(text):
        return match[1].strip()
    return "" if NO_TO_OFFER.match(norm(text)) else None


def is_yes_to_offer(text: str) -> bool:
    """A yes to "Soll ich das gleich tun?" needs a yes.

    "Alles klar" and "Gut" only take note of the explanation, "Aus" and "Weiter" mean something
    else.
    """
    said = norm(text)
    if do_it_yourself(text) == "ja":
        return True
    if is_question(text) or re.search(r"\b(?:aus|off|weiter|continue)\b", said):
        return False
    return (
        bool(YES_EXACTLY.match(said))
        or bool(
            re.search(
                r"\b(?:ja|jawohl|jo|jep|ok|okay|mach|machs|passt|einverstanden|yes|yeah|yep|sure|"
                r"do it|go ahead)\b",
                said,
            )
        )
        and (approval_word(text) == "ja" or almost_yes(text))
    )


_YES_WANTS = frozenset(
    """
        gern gerne bitte klar klaro mach machs mache tu tus sicher natürlich unbedingt super nett
        lieb toll cool prima perfekt danke jeden einverstanden kannst darfst sollst please sure
        thanks thank do go course definitely absolutely great nice
        """.split()
)
_YES_TRIMMINGS = _YES_WANTS | frozenset(
    """
        ja jawohl das es mal doch gut sehr wäre dir okay ok genau voll passt du dann so ruhig auf
        fall halt einfach schon jetzt gleich yes you it that ahead of would be
        """.split()
)


def is_clear_yes(text: str) -> bool:
    """Does the answer to Morph's question clearly begin with a yes, and does the user want it ("Ja,
    das wäre super")? "Ja gut" is also said on the phone, and "Ja, ich komme" is meant for
    somebody else. Only for offers, never for a card (approval_word, is_easy_yes).
    """
    words = norm(text).split()
    return (
        not is_question(text)
        and 1 < len(words) <= 9
        and words[0] in ("ja", "jawohl", "yes")
        and any(word in _YES_WANTS for word in words)
        and all(word in _YES_TRIMMINGS for word in words)
    )


_FOR_IT = frozenset("es das s it that die den sie ihn the".split())


def switches(text: str, name: str = "") -> str:
    """The user's answer to "Soll ich es einschalten?" in their own words: "an" ("Ja, schalt es
    ein", "Einschalten", "Mach das an", "Yes, turn it on"), "aus" (denied, or "Mach es aus"),
    otherwise "". Morph understands it as with every switch it already knows: in the place of
    "es" or the name from the question it puts one of those. Only for offers, never for a card.
    """
    if is_question(text):
        return ""
    said = re.sub(
        rf"\b(?:{re.escape(norm(name))})\b" if name else "$",
        " ",
        re.sub(r"\b(mach|schalt)(?:en sie|s)\b", r"\1", norm(text)),
    )
    bare = re.sub(rf"^(?:{_NO})\b|\b(?:nicht|not|don t)\b", " ", said)
    words = [
        word
        for word in bare.split()
        if word not in _FOR_IT
        and (word in ("mach", "mache") or word not in _YES_TRIMMINGS)
        and not re.fullmatch(_YES_WORD, word)
    ]
    if not set(words) - {"mach", "mache"}:  # "Ja", "Mach das": the ordinary answers
        return ""
    joined, switch = " ".join(words), "persistent modus"
    direction = next(
        (
            command.parts[0]
            for sentence in (
                f"{words[0]} {switch} {' '.join(words[1:])}",
                f"{switch} {joined}",
                f"kannst du {switch} {joined}",
            )
            if (command := understand(sentence)).kind == "persistent"
        ),
        "",
    )
    return direction if bare == said else "aus" if direction == "an" else ""


def is_yes_to_plan(text: str) -> bool:
    """A yes to a plan that was talked through and is not running yet: here "Los" or "Go" is enough
    too. Every addition is a correction, no yes.
    """
    return is_yes_to_offer(text) or (
        not is_question(text)
        and bool(
            re.match(
                r"^(?:ja |ok |okay |yes )?(?:los|leg los|los geht s|go|start|starte|let s go)$",
                norm(text),
            )
        )
    )


def is_yes_without_key(text: str, disturbed: bool = False) -> bool:
    """Is this yes enough also without the key and without the wake word?

    disturbed: since Morph's question another sentence has fallen, so people are talking in the room
    or a video is running. Then a mere "Ja" is perhaps not for Morph either, but "Ja genau, das
    meinte ich" is.
    """
    said = norm(text)
    if not (is_yes_to_offer(text) or is_clear_yes(text)):
        return False
    if YES_EXACTLY.match(said) and MEANT.search(said):
        return True
    return not disturbed and bool(
        is_clear_yes(text)
        or SHORT_YES.match(said)
        or YES_EXACTLY.match(said)
        and re.match(rf"(?:{_YES_WORD}|genau)\s", said)
    )


def wanted_change(text: str) -> str:
    """What the user wants differently in the draft ("Nein, schreib Dienstag statt Montag"), word
    for word; "" with a mere no or something that cannot be understood. Only for sentences with
    the talk key held, or typed.
    """
    rest = _NO_LEAD_IN.sub("", norm(text))
    if (
        len(rest.split()) < 2
        or rest in DISCARD
        or NO_IN_FRONT.match(rest)
        or _ONLY_NO.match(rest)
        or _REFUSAL.match(rest)
        or is_hallucination(text)
    ):
        return ""
    return "" if almost_yes(text) or approval_word(text) in ("ja", "warte") else text.strip()


# That is how a correction of what is on the card sounds. Without the key only this counts,
# otherwise all the talking in the room would be one (wanted_change takes almost every sentence)
_CHANGES = re.compile(
    r"^(?:(?:nein|nee|ne|nö|no|nope|ja|yes|yeah|ok|okay|aber|but|doch|bitte|please|"
    r"morph) )*(?:(?:schreib(?:e|s)?|sag|setz|nimm|write|say|put|use|add|remove|drop|change|"
    r"replace|änder\w*|ersetz\w*|streich\w*|lösch\w*|füge?) (?!(?:mir|ihm|ihr|ihnen|dir|me|him|"
    r"her|them)\b)\w|"
    r"(?:mach|make) (?:es|das|den text|it|that|the text) \w*(?:er|loser|freundlich\w*|höflich\w*|"
    r"formal\w*|shorter|longer)\b|lass (?:den|die|das|dem)? ?.{2,40} weg$|leave out \w|"
    r"(?:nicht )?(?:an|to) \w+(?: (?:sondern )?(?:an|to) \w+)?$|not to \w)",
    re.I,
)


def corrects(text: str) -> bool:
    """ "Nein, schreib Dienstag statt Montag", "Ja, aber an Tom", "Mach es kürzer": does the user
    want something different in the draft on the card? Only clear cases, for sentences without
    the key.
    """
    return (
        len(text) <= 160
        and not is_question(text)
        and bool(_CHANGES.match(norm(text)))
        and bool(wanted_change(text))
    )


SETTINGS = ("modell", "konto", "weg", "denken", "schnell", "name")  # may come connected with "und"

# -- the same fixed commands in English ------------------------------------------------------------
# They always count, also with [ohr] sprache = "de": whoever speaks English can say "stop". Only
# whole sentences like the German ones; everything else goes to Claude.
STOP |= {
    "stop right now",
    "okay stopp",
    "ok stopp",
    "okay stop",
    "stop stop stop",
    "stopp stopp stopp",
    "stopp das",
}
# Only the whole board and only as a whole sentence: "Wisch die Tafel ab und zeichne ein Auto" and
# "Nimm das Diagramm weg" belong to Claude
WIPE_BOARD = re.compile(
    r"^(?:(?:wische?|lösche?|leere?|putze?|säub(?:er|re|ere)|"
    r"reinige?)\s+(?:die\s+)?(?:ganze\s+)?tafel(?:\s+(?:ab|leer|sauber|weg))?|(?:mache?|"
    r"räume?)\s+(?:die\s+)?(?:ganze\s+)?tafel\s+(?:weg|leer|sauber|ab)|"
    r"wische?\s+(?:(?:mir\s+)?(?:bitte\s+)?(?:das|die|den|deine?|the)\s+)(?:ganze\s+)?(?:karte|"
    r"bild|zeichnung(?:en)?|skizze|modell|fenster|erklärung|picture|drawings?|model|"
    r"sketch)\s+(?:wieder\s+)?(?:weg|ab|away)|"
    r"(?:die\s+)?(?:ganze\s+)?tafel\s+(?:weg|leer|sauber|(?:weg|leer|sauber|ab)\s?(?:machen|"
    r"wischen)|leeren|putzen|säubern|abräumen)|(?:mach\s+|wisch\s+)?alles\s+(?:weg|wegmachen)|"
    r"(?:clear|clean|wipe|erase|empty)\s+(?:off\s+|up\s+)?the\s+(?:whole\s+)?(?:white|"
    r"black)?board(?:\s+(?:clean|off))?|(?:white|black)?board\s+(?:clear|clean))$"
)
STOP |= {
    "stop it",
    "stop now",
    "stop that",
    "please stop",
    "stop please",
    "cancel",
    "cancel that",
    "abort",
}
GO_ON |= {
    "continue",
    "go on",
    "carry on",
    "keep going",
    "resume",
    "wake up",
    "i m back",
    "listen again",
    "you can listen again",
}
SLEEP |= {"sleep", "go to sleep", "stop listening", "take a break", "hide", "go hide", "rest"}
WIPE |= {
    "wipe",
    "wipe it",
    "wipe that",
    "wipe it away",
    "wipe that away",
    "wipe everything",
    "wipe the board",
    "clear",
    "clear it",
    "clear that",
    "clear all",
    "clear the drawings",
    "clear drawings",
    "erase that",
    "erase the drawings",
    "remove the drawings",
    "wipe the screen",
    "wipe your screen",
    "wipe my screen",
    "clear the screen",
    "clear your screen",
    "clean the screen",
    "mach die zeichnung weg",
    "mach die zeichnungen weg",
    "nimm die zeichnungen weg",
    "zeichnungen wegmachen",
    "wisch den bildschirm",
    "wisch den bildschirm ab",
}
READ_ALOUD |= {
    "read aloud",
    "read out loud",
    "read it aloud",
    "read this aloud",
    "read that aloud",
    "read it out",
    "read this out",
}
# approval_word tolerates mishearings only with the German words: English ones are short, "end",
# "resend" or "summit" would otherwise be close enough to "send" and "submit" to send
SEND_FUZZY, DISCARD_FUZZY = frozenset(SEND), frozenset(DISCARD)
SEND |= {
    "send",
    "send it",
    "send that",
    "send it off",
    "submit",
    "submit it",
    "yes send",
    "yes send it",
    "yes submit",
    "go ahead",
    "confirm",
    "yes confirm",
    "yes go ahead",
    "ok send it",
    "okay send it",
}
DISCARD |= {
    "discard",
    "discard it",
    "discard that",
    "no",
    "cancel",
    "don t send",
    "do not send",
    "dont send",
    "no discard",
    "no cancel",
    "throw it away",
    "abort",
}
SWARM_CLOSE |= {
    "close the helpers",
    "close helpers",
    "close the helper windows",
    "close helper windows",
    "close the swarm",
    "close swarm",
    "swarm off",
    "end the swarm",
    "helpers away",
    "swarm close",
    "close all helpers",
    "close all the helpers",
}
SWARM_CLOSE_WORDS |= {"close", "off", "end", "away", "done"}
READ_ALOUD_EN = re.compile(
    r"^(?:can you |could you |please |now )*(?:read (?:\w+ ){0,3}(?:aloud|out loud|out)(?: (?:to|"
    r"for) me)?|"
    r"read (?:this|that|it) (?:to|for) me)(?: please)?$"
)
COSTS_EN = re.compile(
    r"^(?:and )?(?:what|how much) (?:did|has) (?:that|this|it|the task|the last task|"
    r"everything)(?: (?:all|just|really|now|me|so far|today))* "
    r"cost(?: me)?(?: so far| today)?$|^(?:the )?costs?$|^how expensive was (?:that|it|this)$|"
    r"^how much (?:have i|did i) spen[dt](?: today| so far)?$|^what are the costs$"
)
_EN_VERB = r"(?:switch|change|go|move|turn)\s+(?:back\s+)?(?:over\s+)?(?:to|on)"
MODEL_EN = re.compile(
    r"^(?:use|take|pick|select|"
    + _EN_VERB
    + r"|(?:switch|change|set)\s+(?:the\s+)?model\s+to)\s+(?:the\s+)?"
    r"(opus|sonnet|haiku|fable)(?:\s+(?:5\s?\d|five\s+(?:point\s+)?(?:five|"
    r"six)))?(?:\s+model)?(?:\s+(?:from\s+now\s+on|now))?$"
)
# "Claude Code" is missing on purpose: "Switch to Claude Code" often means the window
WAY_EN = re.compile(
    r"^(?:"
    + _EN_VERB
    + r"|use)\s+(?:the\s+|my\s+|your\s+)?(subscription|api\s+key|api|local\s+model|local|ollama)"
    r"(?:\s+(?:from\s+now\s+on|now))?$|^(?:go|run|work)\s+(local)(?:ly)?$"
)
ACCOUNT_EN = re.compile(
    r"^(?:(?:"
    + _EN_VERB
    + r"|use|take|back\s+to)\s+)?(?:the\s+|my\s+|your\s+)?(\w+)\s+account(?:\s+now)?$"
)
PRIVATE_EN = {"private", "personal", "my", "own", "main", "first", "primary", "default", "normal"}
THINKING_EN = re.compile(
    r"^think\s+(?:a\s+bit\s+|a\s+little\s+)?(harder|more|longer|deeper|more\s+carefully|carefully|"
    r"thoroughly|faster|quicker|less|quickly|fast)$|"
    r"^be\s+(?:more\s+)?(thorough|quick|quicker|faster)$"
)
FAST_EN = re.compile(
    r"^fast\s+mode\s+(on|off)$|^(?:turn|switch)\s+(on|off)\s+(?:the\s+)?fast\s+mode$|"
    r"^(?:turn|switch)\s+(?:the\s+)?fast\s+mode\s+(on|off)$|^(enable|"
    r"disable)\s+(?:the\s+)?fast\s+mode$"
)
# "always listen" / "only listen for Morph": wake words, "wake word" and "morph" are called
# "weckwort" before the check
EAR_ALWAYS_EN = re.compile(
    r"^(?:always\s+listen|listen\s+always|listen\s+all\s+the\s+time|always\s+listening(?:\s+on)?|"
    r"listen\s+to\s+everything|listen\s+without\s+(?:the\s+)?weckwort|no\s+(?:more\s+)?weckwort)$"
)
EAR_WAKE_EN = re.compile(
    r"^only\s+(?:(?:listen\s+)?(?:to|for|on|with)\s+)?(?:the\s+)?weckwort(?:\s+again)?$|"
    r"^listen\s+only\s+(?:to|for)\s+(?:the\s+)?weckwort$|^(?:back\s+to|"
    r"use)\s+(?:the\s+)?weckwort(?:\s+again)?$|"
    r"^weckwort\s+only$|^always\s+listening\s+off$"
)
_WATCH_EN = r"(?:the\s+)?stop\s?watch(?:es)?"
STOPWATCH_ON_EN = re.compile(
    r"^"
    + _WATCH_EN
    + r"\s+(?:on|start|show)$|^(?:start|show|open|turn\s+on|switch\s+on)\s+"
    + _WATCH_EN
    + r"(?:\s+on)?$|^(?:turn|switch)\s+"
    + _WATCH_EN
    + r"\s+on$"
)
STOPWATCH_OFF_EN = re.compile(
    r"^"
    + _WATCH_EN
    + r"\s+(?:off|hide|away|stop|close)$|^(?:stop|hide|close|remove|turn\s+off|switch\s+off)\s+"
    + _WATCH_EN
    + r"(?:\s+off)?$|^(?:turn|switch)\s+"
    + _WATCH_EN
    + r"\s+off$"
)
_VIDEO_EN = r"(?:the\s+)?(?:video|recording|film)\s?mode"
VIDEO_MODE_ON_EN = re.compile(
    r"^"
    + _VIDEO_EN
    + r"\s+(?:on|start)$|^(?:start|enable|enter|turn\s+on|switch\s+on)\s+"
    + _VIDEO_EN
    + r"(?:\s+on)?$|^(?:turn|switch)\s+"
    + _VIDEO_EN
    + r"\s+on$"
)
VIDEO_MODE_OFF_EN = re.compile(
    r"^"
    + _VIDEO_EN
    + r"\s+(?:off|stop|end)$|^(?:stop|end|exit|leave|disable|turn\s+off|switch\s+off)\s+"
    + _VIDEO_EN
    + r"(?:\s+off)?$|^(?:turn|switch)\s+"
    + _VIDEO_EN
    + r"\s+off$"
)
QUIT_MORPH_EN = re.compile(
    _WAKE_IN_FRONT
    + r"(?:(?:please|now|just|can\s+you|could\s+you|would\s+you)\s+)*(?:quit|exit|shut\s+down|"
    r"shut\s+yourself\s+(?:down|off)|turn\s+yourself\s+(?:down|off)|(?:power|"
    r"switch)\s+yourself\s+(?:down|off)|(?:kill|terminate|end)\s+yourself|"
    r"switch\s+yourself\s+off|quit\s+yourself|close\s+yourself|(?:quit|exit|close)\s+(?:the\s+)?"
    r"(?:dirigent|morph|morph))(?:\s+(?:please|now))*$"
)
QUIT_ALL_EN = re.compile(
    _WAKE_IN_FRONT + r"(?:(?:quit|exit|close|shut\s+down|turn\s+off|switch\s+off)\s+everything|"
    r"(?:quit|exit)\s+all|shut\s+everything\s+down|turn\s+everything\s+off|"
    r"switch\s+everything\s+off)$"
)
# "Swarm: <task>" or "Send your helpers: <task>", like SWARM on the raw text; "swarm of bees ..." is
# no task
SWARM_EN = re.compile(
    r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:swarm|send\s+(?:out\s+)?(?:your|the|"
    r"all|all\s+the|"
    r"all\s+your)\s+helpers(?:\s+out)?)\b\s*(?P<trenner>[:,.!;]+|and\b|to\b)?\s*(?P<auftrag>.*)$",
    re.I | re.S,
)
NO_SWARM_EN = re.compile(r"^(?:of|from|the|is|are|was|were|in|with|around|over|on)\b", re.I)
SWARM_WAY_EN = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:the\s+)?(?:swarm|"
    r"helpers)\s+(?:from\s+now\s+on\s+)?"
    r"(?:via|over|through|with|on|using|by)\s+(?:the\s+|my\s+|your\s+)?"
    r"(subscription|api|credits|gemini|antigravity|anti\s+gravity|agy)$"
)
# Changing the language: "Switch to English" / "Auf Deutsch umstellen", both directions
_LANGUAGE_VERB_EN = (
    r"^(?:switch\s+to|change\s+to|speak|talk\s+in|answer\s+in|use|go\s+to|"
    r"(?:change|set|switch)\s+(?:the\s+)?language\s+to)\s+"
)
_LANGUAGE_VERB_DE = (
    r"^(?:(?:sprich|sprechen\s+sie|rede|antworte|antworten\s+sie)\s+(?:auf\s+)?|(?:schalte?|stell|"
    r"stelle|wechsle?|wechsel)"
    r"\s+(?:bitte\s+)?(?:auf|zu)\s+)"
)
LANGUAGE_EN = re.compile(
    _LANGUAGE_VERB_EN
    + r"english$|^english\s+please$|"
    + _LANGUAGE_VERB_DE
    + r"englisch(?:\s+um)?$|"
    r"^auf\s+englisch\s+(?:umstellen|umschalten|wechseln)$|^englisch\s+bitte$"
)
LANGUAGE_DE = re.compile(
    _LANGUAGE_VERB_EN + r"german$|^german\s+please$|" + _LANGUAGE_VERB_DE + r"deutsch(?:\s+um)?$|"
    r"^auf\s+deutsch\s+(?:umstellen|umschalten|wechseln)$|^deutsch\s+bitte$"
)
# "Swarm with Haiku" / "Use Opus for the swarm": what the helpers think with (like SWARM_MODEL)
_HELPERS_EN = r"(?:the\s+)?(?:swarm|helpers)"
SWARM_MODEL_EN = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?"
    + _HELPERS_EN
    + r"\s+(?:from\s+now\s+on\s+)?(?:with|on|using)\s+"
    r"(?:the\s+)?(haiku|sonnet|opus)(?:\s+model)?$|^(?:use|take|pick)\s+(haiku|sonnet|"
    r"opus)\s+for\s+"
    + _HELPERS_EN
    + r"$|^(?:switch|set|change)\s+"
    + _HELPERS_EN
    + r"\s+to\s+(haiku|sonnet|opus)$"
)
# "Payment-word block on" / "off" (like PAYMENT_WORDS_ON and PAYMENT_WORDS_OFF)
_PAYMENT_WORDS_EN = r"(?:the\s+)?payment\s?words?\s+(?:block|lock|filter)"
PAYMENT_WORDS_ON_EN = re.compile(
    r"^"
    + _PAYMENT_WORDS_EN
    + r"\s+on$|^(?:turn|switch)\s+on\s+"
    + _PAYMENT_WORDS_EN
    + r"$|^(?:turn|switch)\s+"
    + _PAYMENT_WORDS_EN
    + r"\s+on$|^enable\s+"
    + _PAYMENT_WORDS_EN
    + r"$|^block\s+(?:payment\s+words|checkouts?(?:\s+and\s+(?:bills|invoices))?)(?:\s+again)?$"
)
PAYMENT_WORDS_OFF_EN = re.compile(
    r"^"
    + _PAYMENT_WORDS_EN
    + r"\s+off$|^(?:turn|switch)\s+off\s+"
    + _PAYMENT_WORDS_EN
    + r"$|^(?:turn|switch)\s+"
    + _PAYMENT_WORDS_EN
    + r"\s+off$|^disable\s+"
    + _PAYMENT_WORDS_EN
    + r"$|^(?:allow|unblock)\s+payment\s+words$"
)
LEFT_RIGHT_EN = re.compile(
    r"^(?:put\s+|place\s+|move\s+|show\s+)?(?:the\s+)?(.+?)\s+(?:on\s+the\s+|"
    r"to\s+the\s+)?left\s+(?:and\s+)?"
    r"(?:the\s+)?(.+?)\s+(?:on\s+the\s+|to\s+the\s+)?right$"
)
CLOSE_EN = re.compile(r"^(?:close|quit|exit|shut)\s+(?:the\s+|my\s+)?(.+?)(?:\s+window)?$")
OPEN_EN = re.compile(
    r"^(?:open|start|launch|run|bring\s+up|pull\s+up)\s+(?:up\s+)?(?:the\s+|my\s+)?(.+?)$"
)
ARRANGE_VERB_EN = re.compile(
    r"^(?:arrange|tile|organi[sz]e|lay\s+out|line\s+up|stack|put|place)\b\s*"
)
ARRANGE_SCREEN_EN = re.compile(
    r"\s*\b(?:on|to)\s+(?:the\s+|my\s+)?((?:(?:top|bottom|upper|lower)\s+)?(?:left|right)|top|"
    r"bottom|upper|lower|middle|center|first|second|this|other|main|primary)\s+(?:screen|monitor|"
    r"display)\b"
)
SCREEN_EN = {
    "left": "linken",
    "right": "rechten",
    "first": "ersten",
    "second": "zweiten",
    "this": "diesem",
    "other": "anderen",
    # the words that window_layouts.screen_by_word knows
    "main": "haupt",
    "primary": "haupt",
}
ARRANGE_LAYOUT_EN = (
    ("side by side", "nebeneinander"),
    ("next to each other", "nebeneinander"),
    ("on top of each other", "untereinander"),
    ("one above the other", "untereinander"),
    ("stacked", "untereinander"),
    ("in thirds", "drittel"),
    ("three columns", "drittel"),
    ("thirds", "drittel"),
    ("in a grid", "raster"),
    ("grid", "raster"),
    ("tiled", "raster"),
)
HELPER_WORDS_EN = {"helpers", "helper", "helper windows", "swarm", "swarm windows"}


def arrange_in_en(said: str, knows_target: Callable[[str], object]) -> Command | None:
    """Like arrange_in, in English: "Arrange the windows", "Arrange Chrome side by side", "Tile all
    windows on the left screen", "Arrange the helpers". Gives the same parts as arrange_in
    (German layout and screen words).
    """
    match = ARRANGE_VERB_EN.match(said)
    if not match:
        return None
    verb, rest, screen = match[0].strip(), said[match.end() :], ""
    if on_screen := ARRANGE_SCREEN_EN.search(rest):
        screen, rest = (
            SCREEN_EN.get(on_screen[1], on_screen[1]),
            (rest[: on_screen.start()] + " " + rest[on_screen.end() :]),
        )
    layout = next(
        (known for word, known in ARRANGE_LAYOUT_EN if word in rest),
        "untereinander" if verb == "stack" else "",
    )
    for word, _ in ARRANGE_LAYOUT_EN:
        rest = rest.replace(word, " ")
    rest = re.sub(r"\b(?:in|as|a|on|please|me|of)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    words = rest.split()
    if not (
        layout
        or screen
        or any(
            each.startswith(("window", "helper")) or each in ("swarm", "browser", "browsers")
            for each in words
        )
    ):
        return None
    if not layout and verb in ("put", "place", "line up"):
        return None  # "put" and "place" only with a layout
    rest = re.sub(r"^(?:(?:all|the|my|every)\s+)+", "", rest)
    rest = re.sub(r"\s*(?:browser\s+)?(?:windows?|browsers?)$", "", rest).strip()
    if rest in HELPER_WORDS_EN:
        return Command("ordnen", said, (layout or "raster", screen, "helfer"))
    if rest in ("", "all", "everything", "open", "all open", "all the open", "the open"):
        return Command("ordnen", said, (layout or "raster", screen))
    names = [
        re.sub(r"^(?:the|my)\s+", "", name.strip())
        for name in re.split(r"\s*(?:,|\band\b)\s*", rest)
        if name.strip()
    ]
    names = [re.sub(r"\s+windows?$", "", name).strip() for name in names]
    if not names or len(names) > 6 or not all(knows_target(name) for name in names):
        return None
    return Command("ordnen", said, (layout or "raster", screen, *names))


def english_command(
    said: str, text: str, knows_target: Callable[[str], object], wake_words: Sequence[str] = ()
) -> Command | None:
    """The English fixed commands (said: norm(text)).

    None: no English fixed command. The sets (STOP, WIPE ...) contain the English ones already,
    understand checks those itself.
    """
    if said in SWARM_CLOSE:
        return Command("schwarm_zu", text)
    if match := SWARM_MODEL_EN.match(said):
        return Command("schwarm_modell", text, (match[1] or match[2] or match[3],))
    if PAYMENT_WORDS_OFF_EN.match(said) or PAYMENT_WORDS_ON_EN.match(said):
        return Command("zahlwoerter", text, ("aus" if PAYMENT_WORDS_OFF_EN.match(said) else "an",))
    if match := SWARM_WAY_EN.match(said):
        name = match[1].replace(" ", "")
        return Command(
            "schwarm_weg",
            text,
            ({"subscription": "abo", "credits": "api", "antigravity": "agy"}.get(name, name),),
        )
    match = SWARM_EN.match(text)
    if match and (match["trenner"] or not NO_SWARM_EN.match(match["auftrag"])):
        rest = norm(match["auftrag"])
        if rest in STOP:
            return Command("stopp", text)
        if rest in SWARM_CLOSE_WORDS:
            return Command("schwarm_zu", text)
        return Command("schwarm", text, (match["auftrag"].strip(),))
    if STOPWATCH_ON_EN.match(said) or STOPWATCH_OFF_EN.match(said):
        return Command("stoppuhr", text, ("an" if STOPWATCH_ON_EN.match(said) else "aus",))
    if VIDEO_MODE_OFF_EN.match(said) or VIDEO_MODE_ON_EN.match(said):
        return Command("videomodus", text, ("aus" if VIDEO_MODE_OFF_EN.match(said) else "an",))
    if LANGUAGE_EN.match(said) or LANGUAGE_DE.match(said):
        return Command("sprache", text, ("en" if LANGUAGE_EN.match(said) else "de",))
    said = re.sub(r"\s+", " ", re.sub(r"\b(?:please|just)\b", " ", said)).strip() or said
    if READ_ALOUD_EN.match(said):
        return Command("vorlesen", text)
    if COSTS_EN.match(said):
        return Command("kosten", text)
    if level := thinking_level(re.sub(r"^from now on | from now on$", "", said)):
        return Command("denken", text, (level,))
    if match := THINKING_EN.match(re.sub(r"^from now on | from now on$", "", said)):
        word = match[1] or match[2]
        return Command(
            "denken", text, ("low" if word.startswith(("fast", "quick", "less")) else "high",)
        )
    if match := MODEL_EN.match(said):
        return Command("modell", text, (exact_model(said, match[1]),))
    if match := WAY_EN.match(said):
        name = match[1] or match[2]
        return Command(
            "weg",
            text,
            (
                "api"
                if name.startswith("api")
                else "lokal"
                if name.startswith(("local", "ollama"))
                else "abo",
            ),
        )
    if (match := ACCOUNT_EN.match(said)) and "bank" not in said:
        if re.fullmatch(SECOND_WORD, match[1]):
            from ..common.configuration import SECOND_ACCOUNT

            return Command("konto", text, (SECOND_ACCOUNT,))
        if match[1] in PRIVATE_EN:
            return Command("konto", text, ("privat",))
    if match := FAST_EN.match(said):
        word = match[1] or match[2] or match[3] or match[4]
        return Command("schnell", text, ("aus" if word in ("off", "disable") else "an",))
    wake = [re.escape(norm(name)) for name in wake_words if norm(name)]
    neutral = re.sub(r"\bwake\s?word\b", "weckwort", said)
    neutral = re.sub(r"\b(?:" + "|".join(wake + ["morph"]) + r")\b", "weckwort", neutral)
    if EAR_ALWAYS_EN.match(neutral):
        return Command("ohr", text, ("immer",))
    if EAR_WAKE_EN.match(neutral):
        return Command("ohr", text, ("morph",))
    if (match := LEFT_RIGHT_EN.match(said)) and knows_target(match[1]) and knows_target(match[2]):
        return Command("anordnen", text, (match[1], match[2]))
    if (
        (match := CLOSE_EN.match(said))
        and " and " not in f" {match[1]} "
        and knows_target(match[1])
    ):
        return Command("schliessen", text, (match[1],))
    if (command := arrange_in_en(said, knows_target)) is not None:
        return Command(command.kind, text, command.parts)
    if (match := OPEN_EN.match(said)) and " and " not in f" {match[1]} " and knows_target(match[1]):
        return Command("oeffnen", text, (match[1],))
    return None


# -- what people simply say in everyday life (everyday.py)
# ------------------------------------------- Without this, Morph would ask Claude for a "Danke" or
# "Sei still", with an image and three seconds of waiting.
THANKS = re.compile(
    r"^(?:(?:ok|okay|super|cool|gut|perfekt|toll|ja|aha|passt|alles\s+klar|great|perfect|nice|"
    r"got\s+it|alright|all\s+right)\s+)*(?:danke|merci|thanks|thx|thank\s+you)(?:\s+(?:dir|ihnen|"
    r"schön|sehr|vielmals?|morph|you|so\s+much|very\s+much|a\s+lot|das\s+war\s?s|that\s?s\s+(?:it|"
    r"all)))*$|^(?:vielen|besten|herzlichen)\s+dank$"
)
BE_QUIET = re.compile(
    r"^(?:sei\s+(?:bitte\s+)?(?:still|ruhig|leise)|(?:ruhe|psst|pst|schweig|klappe)|"
    r"(?:halt\s+)?(?:die|den)\s+(?:klappe|mund)|hör\s+auf\s+zu\s+(?:reden|sprechen|labern)|"
    r"(?:be\s+)?quiet|shut\s+up|stop\s+talking)$"
)
LEAVE_IT = re.compile(
    r"^(?:vergiss\s+(?:es|das)|schon\s+gut|hat\s+sich\s+erledigt|lass\s+(?:es|das|gut\s+sein|"
    r"es\s+(?:gut\s+sein|sein|bleiben))|(?:danke\s+)?(?:(?:das|es)\s+)?reicht(?:\s+(?:so|schon|"
    r"danke))*|genug(?:\s+danke)?|nicht|abbrechen|abbruch|brich\s+(?:das\s+|es\s+)?ab|"
    r"(?:ach\s+)?egal|doch\s+nicht|nein\s+danke|hör\s+auf\s+damit|never\s*mind|forget\s+it|"
    r"no\s+thanks|(?:thanks\s+)?that\s?s\s+enough(?:\s+thanks)?|leave\s+it)$"
)
IN_TOUCH = re.compile(
    r"^(?:bist\s+du\s+(?:noch\s+)?(?:da|dran|wach)|(?:was\s+(?:machst|tust)|woran\s+(?:bist|"
    r"arbeitest)|wie\s+weit\s+bist|wo\s+bist)\s+du(?:\s+(?:gerade|grad|da|jetzt|schon|denn))*|"
    r"how\s+far\s+(?:are|along\s+are)\s+you|what\s+are\s+you\s+(?:working\s+on|up\s+to)|"
    r"wie\s+lange(?:\s+(?:dauert\s+(?:das|es)|brauchst\s+du))?\s+noch|"
    r"hörst\s+du\s+mich(?:\s+noch)?|are\s+you\s+(?:still\s+)?(?:there|working)|"
    r"what\s+are\s+you\s+doing(?:\s+(?:right\s+)?now)?|how\s+much\s+longer|dauert\s+(?:das|"
    r"es)\s+noch\s+lange?|bist\s+du\s+(?:bald|schon|gleich|endlich)\s+fertig|"
    r"wann\s+bist\s+du\s+fertig|are\s+you\s+(?:almost\s+|nearly\s+)?(?:done|finished)(?:\s+yet)?|"
    r"can\s+you\s+hear\s+me)$"
)
_GONE_NOW = r"(?:\s+(?:mehr|nicht|gerade|jetzt|nirgends|hier|anymore|any\s+more|now))*"
_NOT_THERE = (
    rf"(?:ich\s+(?:sehe?|seh|finde)\s+dich{_GONE_NOW}\s+(?:nicht|nirgends)(?:\s+mehr)?|"
    rf"(?:wo\s+bist\s+du\s+(?:hin|geblieben)|wohin\s+bist\s+du\s+(?:verschwunden|weg))|"
    rf"du\s+bist\s+(?:(?:plötzlich|einfach|jetzt|ganz)\s+)*(?:weg|verschwunden|"
    rf"nicht\s+(?:mehr\s+)?zu\s+sehen|unsichtbar)|zeig\s+dich|"
    rf"i\s+(?:can\s?t|cannot|don\s?t)\s+see\s+you{_GONE_NOW}|where\s+(?:are\s+you|did\s+you\s+go)|"
    rf"you\s?(?:re|\s+are)\s+(?:gone|invisible)|show\s+yourself)"
)
# "Wo bist du? Ich sehe dich nicht mehr."
SHOW_YOURSELF = re.compile(
    rf"^(?:(?:hey|hallo|aber|und)\s+)*(?:(?:wo\s+bist\s+du|"
    rf"where\s+are\s+you)\s+)?{_NOT_THERE}(?:\s+(?:wo\s+bist\s+du|where\s+are\s+you))?$"
)
_VOICE = r"(?:die\s+|deine\s+|the\s+|your\s+)?(?:stimme|sprachausgabe|voice)"
VOICE = re.compile(
    rf"^(?:(?:schalte?|mach|turn|switch)\s+(?:(?P<v>on|"
    rf"off)\s+)?)?{_VOICE}(?:\s+(?:wieder\s+)?(?P<w>an|ein|aus|ab|on|off|einschalten|anschalten|"
    rf"ausschalten))?$|^(?P<stumm>(?:schalte?\s+dich|sei|mach\s+dich)\s+stumm|"
    rf"mute(?:\s+yourself)?)$|^(?P<laut>sprich\s+wieder|rede\s+wieder|unmute(?:\s+yourself)?)$"
)
COSTS_TOO = re.compile(
    r"^wie\s?viel\s+(?:hat\s+mich\s+das|habe\s+ich)(?:\s+(?:heute|bisher|bis))*\s+(?:gekostet|"
    r"ausgegeben)$"
)
_POLITE_STOP = {
    f"{before}{what}"
    for before in ("kannst du ", "kannst du bitte ", "kannst du mal ", "könntest du bitte ")
    for what in ("aufhören", "anhalten", "stoppen", "damit aufhören")
} | {
    "hör bitte auf",
    "hör jetzt auf",
    "hör sofort auf",
    "hör mal auf",
    "jetzt hör auf",
    "bitte aufhören",
    "stopp mal",
    "stopp bitte",
    "bitte stopp",
    "halt stopp",
    "stopp halt",
    "stopp alles",
    "can you stop",
    "can you stop please",
    "can you please stop",
    # never compared fuzzily: "Kannst du zuhören", "Hör jetzt zu"
    "could you stop",
    "could you please stop",
    "stop everything",
}
STOP |= _POLITE_STOP
STOP |= {"halt mal an", "halt bitte an", "stopp sofort", "sofort stopp", "stopp jetzt"}
SLEEP |= {
    "mikrofon aus",
    "mach das mikrofon aus",
    "schalte das mikrofon aus",
    "schalt das mikrofon aus",
    "nicht mehr zuhören",
    "zuhören aus",
    "hör auf zuzuhören",
    "microphone off",
    "turn off the microphone",
}
GO_ON |= {"wach auf", "aufwachen", "hör wieder zu", "mikrofon an", "microphone on"}
SEE_NOTE = re.compile(
    r"^(?:zeige?\s+(?:mir\s+)?|wo\s+(?:ist|sind)\s+)?(?:die\s+|den\s+|"
    r"mein(?:en?)?\s+)?(?:(?:merk)?zettel|notizen)(?:\s+(?:wieder|an|zeigen|einblenden|anzeigen|"
    r"her))*$"
)
NOTE_GONE = re.compile(
    r"^(?:mach|nimm|tu)\s+(?:die\s+|meine\s+)notizen\s+weg$|^kannst\s+du\s+(?:die\s+|meine\s+|"
    r"den\s+)?(?:notizen|(?:merk)?zettel)\s+(?:ausblenden|verstecken|wegmachen)$|^blende\s+(?:den|"
    r"die|meinen?)\s+(?:merk)?zettel\s+aus$"
)
# "Kannst du den Persistent-Modus anmachen?" is a request, no question. Only these switches,
# otherwise another program is meant
_REQUEST_DE = r"^(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+|dich\s+)?"
SWITCH_REQUEST = re.compile(
    _REQUEST_DE
    + r"(?:den\s+|die\s+|das\s+|deine\s+)?(?P<was>.+?)\s+(?:wieder\s+)?(?:(?P<an>anmachen|"
    r"einschalten|anschalten|aktivieren|starten)|(?P<aus>ausmachen|ausschalten|abschalten|"
    r"deaktivieren|beenden))$"
)
SWITCHES = frozenset(
    {"persistent", "videomodus", "stoppuhr", "schnell", "ohr", "zahlwoerter", "stimme", "zettel"}
)
# Parts of a window, never its name: "Schliess den Tab" would otherwise find "Tabelle1 - Excel" and
# close it
WINDOW_PARTS = frozenset(
    {
        "tab",
        "tabs",
        "registerkarte",
        "fenster",
        "datei",
        "dokument",
        "seite",
        "ordner",
        "mail",
        "nachricht",
        "chat",
        "bild",
        "video",
        "dialog",
        "window",
        "file",
        "document",
        "page",
        "folder",
        "message",
        "picture",
    }
)
PROGRAM_REQUEST = re.compile(
    r"^(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?)?(?:den\s+|die\s+|"
    r"das\s+)?(?P<was>.+?)\s+(?:(?P<auf>öffnen|aufmachen|starten)|schlie(?:ss|\u00df)en|zumachen)$"
)


def everyday(
    said: str, text: str, knows_target: Callable[[str], object] = lambda name: False
) -> Command | None:
    """Asked politely, short, or a question about Morph itself. said: norm(text) without filler
    words. Checked last.

    New here: dank, still, lassen, dran, zeigdich, stand, warum, stimme (parts: "an" or "aus"),
    hilfe (parts: topic from help_topics.TOPICS or "", then "an" or "aus").
    """
    for pattern, kind in (
        (THANKS, "dank"),
        (BE_QUIET, "still"),
        (LEAVE_IT, "lassen"),
        (IN_TOUCH, "dran"),
        (SHOW_YOURSELF, "zeigdich"),
        (COSTS_TOO, "kosten"),
    ):
        if pattern.match(said):
            return Command(kind, text)
    if (match := VOICE.match(said)) and (
        match["v"] or match["w"] or match["stumm"] or match["laut"]
    ):
        return Command(
            "stimme",
            text,
            (
                "aus"
                if match["stumm"]
                or (match["v"] or match["w"]) in ("off", "aus", "ab", "ausschalten")
                else "an",
            ),
        )
    if SEE_NOTE.match(said) or NOTE_GONE.match(said):
        return Command("zettel", text, ("an" if SEE_NOTE.match(said) else "aus",))
    if (match := SWITCH_REQUEST.match(said)) and (
        command := understand(f"{match['was']} {'an' if match['an'] else 'aus'}")
    ).kind in SWITCHES:
        return Command(command.kind, text, command.parts)
    if (
        (match := PROGRAM_REQUEST.match(said))
        and " und " not in f" {match['was']} "
        and match["was"] not in WINDOW_PARTS
        and knows_target(match["was"])
    ):
        return Command("oeffnen" if match["auf"] else "schliessen", text, (match["was"],))
    from .help_topics import question_about_morph

    return Command(found[0], text, found[1]) if (found := question_about_morph(said)) else None


# The user only takes note ("Okay", "Aha", "Cool"): no task, except as the answer to a question
# (everyday.Everyday.takes). "Ja" and "Nein" are never in here
ACKNOWLEDGED = re.compile(
    r"^(?:(?:ok|okay|okey|oke|aha|ah|oh|ach\s*so|alles\s+klar|klar|verstehe|verstanden|gut|super|"
    r"cool|toll|perfekt|prima|top|genial|krass|wow|genau|stimmt|interessant|passt(?:\s+(?:schon|"
    r"so))?|sehr|ganz|echt|ja|das|ist|"
    r"m+h+m+|h+m+|ä+h+m?|ö+h+m+|got\s+it|i\s+see|all\s+right|alright|right|great|nice|perfect|"
    r"good|makes\s+sense|sounds\s+good|understood|very|awesome|uh\s?huh)\s*)+$"
)
_ONLY_TRIMMINGS = re.compile(r"^(?:(?:ja|sehr|ganz|echt|das|ist|very|oh|ah)\s*)+$")


def only_acknowledges(text: str) -> bool:
    said = norm(text)
    return (
        "?" not in text
        and len(said.split()) <= 5
        and bool(ACKNOWLEDGED.match(said))
        and not _ONLY_TRIMMINGS.match(said)
    )


def is_to_wait(text: str) -> bool:
    """ "Warte mal", "Einen Moment": Morph is to do nothing for a moment.

    "Pause" often means the music, "Noch nicht" answers something.
    """
    said = norm(text)
    bare = " ".join(re.sub(r"\b(?:mal|bitte|doch|kurz|jetzt|please)\b", " ", said).split())
    return bool(WAIT.match(said) or WAIT.match(bare)) and bare not in (
        "pause",
        "noch nicht",
        "not yet",
    )


# Right after "Mach die Tafel hell", or as long as a board is there: "Dunkel", "Heller Modus", "Und
# jetzt wieder klassisch". Without a board "Dark mode" means the program in front
MERE_LOOK = re.compile(
    r"^(?:(?:und|and|ok|okay|ja|yes|jetzt|now|nun|dann|then|wieder|again|back|zurück|auf|zu|to|"
    r"mach|mache|make|nimm|use|sie|es|it|die|das|the|doch|lieber|bitte|please|mal|in|den|geh|go|"
    r"wechsle|switch)\s+)*"
    r"(?P<w>(?:helle[rn]|dunkle[rn]|light|dark)\s?(?:modus|mode)|helle?|dunkel|dunkle|"
    r"klassisch(?:e)?|light|dark|classic)(?:\s+(?:bitte|please|wieder|again|one|machen|an|on))*$"
)


def mere_look(text: str) -> str:
    """ "hell", "dunkel", "klassisch" or ""."""
    match = MERE_LOOK.match(norm(text))
    return (
        ""
        if match is None
        else "hell"
        if match["w"].startswith(("hell", "light"))
        else "klassisch"
        if match["w"].startswith(("klass", "classic"))
        else "dunkel"
    )


# "Mach das weg" without "wischen" or "Tafel": if no drawing is there, it means something on the
# screen, and if one is there, the sentences below are the wiping too
WIPE_WORD = re.compile(
    r"\b(?:\w*wisch\w*|wipe\w*|tafel|\w*zeichnung\w*|drawings?|\w*board|screen|bildschirm|karte|"
    r"skizze|modell|erklärung|picture|model|sketch|erase)\b"
)
THIS_AWAY = re.compile(
    r"^(?:(?:und|jetzt|bitte|mal|kannst\s+du|könntest\s+du|can\s+you|you\s+can|please|"
    r"now)\s+)*(?:(?:mach|nimm|tu|räum|take|clear|put)\s+)?(?:das|es|sie|die|alles|it|that|"
    r"this)\s+(?:(?:alles|kann|können|can)\s+)*(?:wieder\s+|jetzt\s+|bitte\s+|go\s+)*(?:weg|"
    r"wegmachen|wegnehmen|wegräumen|wegwischen|away)(?:\s+(?:bitte|please|now))?$"
)


# Commands that change or close something: through the wake word only if [freigabe]
# einstellungen_nur_mit_taste = false
ONLY_KEY = (
    "umstellen",
    "modell",
    "schnell",
    "konto",
    "denken",
    "weg",
    "videomodus",
    "zahlwoerter",
    "ohr",
    "schwarm_weg",
    "schwarm_modell",
    "arbeitsschirm",
    "sprache",
    "schliessen",
    "stimme",
    "mikrofon",
    "pruefdich",
    "vergleich",
    "knapp",
    "eigene",
    "name",
)


_MICROPHONE = r"(?:mikro(?:fon|phon|phone)?|micro(?:phone|phon)?|mic|headset)"
WHICH_MICROPHONE = re.compile(
    rf"^(?:(?:über|mit|auf|durch)\s+)?(?:welche[sn]?|which|"
    rf"what)\s+{_MICROPHONE}(?:\s+(?:(?:benutzt|nimmst|verwendest|nutzt|hörst)\s+du(?:\s+zu)?|"
    rf"(?:ist|läuft)\s+(?:an|aktiv|eingestellt|dran)|(?:are|do)\s+you\s+us(?:e|ing)|is\s+(?:on|"
    rf"active))(?:\s+(?:gerade|jetzt|eigentlich|now))?)?$"
)
# "Welches Mikrofon hörst du mich eigentlich gerade?"
MICROPHONE_QUESTION = re.compile(
    rf"^(?:und\s+|and\s+)?(?:(?:über|mit|auf|durch|through|on)\s+)?(?:welche[sn]?|"
    rf"was\s+für\s+(?:ein|eins|einem)|which|what)\s+{_MICROPHONE}\b(?P<rest>.*)$"
)
MICROPHONE_QUESTION_FILLER = frozenset(
    """
        du mich gerade jetzt eigentlich denn da das ist es hörst hört benutzt benutzen nimmst nimmt
        verwendest verwendet nutzt nutzen läuft an aktiv eingestellt ausgewählt verbunden dran zu
        zum hören über wird wirst hast hat sie are is do you use using used me hear hearing
        listening listen to through on active now right currently with connected selected
        """.split()
)
TAKE_MICROPHONE = re.compile(
    rf"^(?:bitte\s+)?(?:nimm|benutz(?:e)?|verwende|nutze?|wechsle?|wechsel|schalte?|hör(?:e)?|use|"
    rf"switch|take)\s+(?:(?:auf|zum|über|zu|to|via)\s+)?(?:(?:das|dem|the|my|mein(?:em)?)\s+)?"
    rf"(?:(?P<neu>neue[sn]?|andere[sn]?|new|other)\s+{_MICROPHONE}|(?P<standard>standard|"
    rf"default)[\s-]*{_MICROPHONE}|{_MICROPHONE}\s+(?P<name>[\w][\w .-]{{2,40}}?))(?:\s+(?:um|"
    rf"bitte|please))?$"
)

# That is how Morph is woken when it is not listening along right now. If it is listening already,
# "Mach das Mikrofon an" means that of Discord and goes to Claude (core.sentences)
LISTEN_AGAIN = re.compile(
    rf"^(?:(?:kannst|könntest)\s+du\s+|(?:can|could)\s+you\s+)?(?:(?:schalte?|mache?|stelle?|turn|"
    rf"switch)\s+)?(?:(?:das|dein|mein|the|your|my)\s+)?{_MICROPHONE}\s+(?:(?:wieder|"
    rf"back)\s+)*(?:an|ein|on|einschalten|anschalten|anmachen|einstellen|"
    rf"aktivieren)(?:\s+again)?$|"
    rf"^(?:(?:aktiviere?|(?:turn|switch)\s+(?:back\s+)?on|unmute)\s+)(?:(?:das|dein|mein|the|your|"
    rf"my)\s+)?{_MICROPHONE}(?:\s+(?:wieder|again))?$|"
    r"^(?:(?:du\s+(?:kannst|darfst|sollst)|kannst\s+du)\s+(?:mir\s+)?(?:wieder\s+)?(?:zuhören|"
    r"mithören)|höre?\s+(?:mir\s+)?(?:wieder\s+)?(?:zu|mit)|(?:wieder\s+)?zuhören(?:\s+(?:an|"
    r"ein))?|wach\s+(?:wieder\s+)?auf|aufwachen|"
    r"(?:you\s+can\s+|start\s+)?listen(?:ing)?(?:\s+to\s+me)?(?:\s+again)?|wake\s+up)$"
)


def listens_again(text: str) -> bool:
    return bool(LISTEN_AGAIN.match(" ".join(FILLER_WORDS.sub(" ", norm(text)).split())))


# "Schalte das Mikrofon bitte aus", "Schalte mein Mikro in Teams stumm", "Use the microphone to
# record": no name of a device
NO_MICROPHONE_NAME = re.compile(
    r"^(?:für|zum|und|for|to|and|settings|einstellungen)\b|\b(?:an|aus|ein|auf|ab|zu|on|off|stumm|"
    r"mute|leiser|lauter|quieter|louder)$"
)


def microphone_command(said: str, text: str) -> Command | None:
    """Which microphone Morph uses, and changing to another one.

    "Mikrofon an" and "aus" are sleeping and waking up (above).
    """
    if (
        WHICH_MICROPHONE.match(said)
        or (match := MICROPHONE_QUESTION.match(said))
        and all(word in MICROPHONE_QUESTION_FILLER for word in match["rest"].split())
    ):
        return Command("mikrofon", text, ("welches",))
    if not (match := TAKE_MICROPHONE.match(said)) or NO_MICROPHONE_NAME.search(match["name"] or ""):
        return None
    return Command(
        "mikrofon",
        text,
        ("neu",)
        if match["neu"]
        else ("standard",)
        if match["standard"]
        else ("name", match["name"]),
    )


# What otherwise exists only in the menu of the app and never needs a key: it only shows something
ONLY_SHOWS = frozenset(
    {"protokoll", "einstellungen", "fenster:start", "fenster:zuletzt", "bericht", "ordner"}
)


def only_with_key(command: Command, settings: bool = True) -> str:
    """May this fixed command only come with the talk key held, typed or from the menu?

    '' (no), "immer" or "einstellung". Always: listening without the wake word, changing to the paid
    API (the helpers too), quitting everything, payment word block off. What only makes it safer
    (payment word block on, only the wake word or the key from now on) always works.
    """
    if command.kind == "mehrere":
        reasons = [only_with_key(part, settings) for part in command.parts]
        return "immer" if "immer" in reasons else next((reason for reason in reasons if reason), "")
    # works alone for a long time: never because a video says "langer Auftrag"
    if command.kind == "dauer":
        return "immer"
    if command.kind == "ohr":
        return "immer" if command.parts[:1] in (("immer",), ("frei",)) else ""
    if (command.kind in ("weg", "schwarm_weg") and command.parts[:1] == ("api",)) or (
        command.kind == "beenden" and command.parts[:1] == ("alles",)
    ):
        return "immer"
    # reads files and gives parts of them to Claude; if the user has already confirmed the folder
    # once, the sentence is enough (everyday._ask_level)
    if command.kind == "ordner":
        return "immer" if command.parts[:1] == ("an",) else ""
    if command.kind == "ablauf":  # watching and learning only if it is really the user
        return (
            "immer"
            if command.parts[:1]
            and command.parts[0] in ("lernen", "erklaeren", "merken", "weg", "zurueck")
            else ""
        )
    if command.kind == "gewohnheit":  # counts for everything that follows
        return "" if command.parts[:1] == ("liste",) else "immer"
    # reads a foreign history along or writes to the chat; listing and disconnecting always work
    if command.kind == "chat":
        return "immer" if command.parts[:1] and command.parts[0] in ("an", "sag", "frag") else ""
    if command.kind == "persistent":  # on only by the user, off always works
        return "immer" if command.parts[:1] == ("an",) else ""
    if command.kind == "zahlwoerter":
        return "immer" if command.parts[:1] == ("aus",) else ""
    if command.kind == "karten":  # showing more cards again only makes it safer
        return "immer" if command.parts[:1] == ("wichtig",) else ""
    if command.kind == "mikrofon" and command.parts[:1] == ("welches",):
        return ""
    if command.kind == "eigene" and command.parts[0] in ONLY_SHOWS:
        return ""
    # only the folder; checking needs mouse and screen
    if command.kind == "pruefdich" and command.parts[:1] == ("zeigen",):
        return ""
    if command.kind == "denken" and command.parts[1:] != ("immer",):  # passes by itself
        return ""
    if command.kind == "stimme":
        from ..audio.voices import works_without_key

        if works_without_key(command.parts):
            return ""
    return "einstellung" if settings and command.kind in ONLY_KEY else ""


def changes_setting(command: Command) -> bool:
    """Does something count differently afterwards than before, also tomorrow, or does the setup
    begin or the playing of voices, after which the user chooses? With Morph's name most of it is
    allowed (only_with_key), after a sentence without the name (card_exemptions.OVERHEARD)
    nothing. Sleeping does not belong here: whoever switches the microphone off is to have it off
    at once.
    """
    if command.kind == "mehrere":
        return any(changes_setting(part) for part in command.parts)
    return (
        command.kind
        in ("ohr", "karten", "zahlwoerter", "persistent", "aussehen", "groesse", "einrichtung")
        or command.kind == "stimme"
        and command.parts[:1] != ("welche",)
    )


def only_real_key(command: Command) -> bool:
    """What never goes through Morph's name even with "Karten: Nur bei Wichtigem", but only with the
    key held, typed or clicked: "Hör immer zu", changing to the API, connecting a chat, quitting
    everything, allowing pages for paying, this setting itself.
    """
    if command.kind == "mehrere":
        return any(only_real_key(part) for part in command.parts)
    return (
        command.kind in ("ohr", "weg", "schwarm_weg", "chat", "karten", "beenden", "zahlwoerter")
        and only_with_key(command) == "immer"
    )


def is_long_task(text: str) -> bool:
    return understand(text).kind == "dauer"


# "Now take it apart", "Und jetzt zoom auf die Turbine": that is how people talk when they want
# something at the board one after the other
AHEAD_OF_IT = re.compile(
    r"^(?:(?:und|and|so|okay|ok|gut|good|great|super|perfekt|perfect|jetzt|now|nun|dann|then|"
    r"als\s+nächstes|next)\s+)+"
)


_THAT = frozenset("das es die den sie alles it that this".split())


def _is_misheard(said: str, known: Iterable[str]) -> bool:
    """A mishearing of one of these commands?

    Every word has to be similar on its own. Compared only as a whole, "Teil den Bildschirm" was
    beside "wisch den Bildschirm", "Ausführen" beside "aufhören" and "Wie bitte?" (without the
    filler word) beside "wipe": then the board was gone.
    """
    words = [word for word in said.split() if word != "du"]  # "Mach du das weg"

    def is_near(one: str, other: str) -> bool:
        return (
            one == other
            or {one, other} <= _THAT
            or difflib.SequenceMatcher(None, one, other).ratio()
            >= (0.88 if len(words) == 1 else 0.7)
        )

    return any(
        len(candidate.split()) == len(words) and all(map(is_near, words, candidate.split()))
        for candidate in difflib.get_close_matches(" ".join(words), list(known), n=5, cutoff=0.82)
    )


def understand(
    text: str,
    knows_target: Callable[[str], object] = lambda name: False,
    wake_words: Sequence[str] = (),
) -> Command:
    """wake_words: [ohr] weckwoerter; "Nur noch auf <wake word>" then counts for every wake word
    that is set.
    """
    said = screens.main_screen(norm(text))
    if not said:
        return Command("leer")
    # Right at the front: "Sag dem Chat, er soll auf Opus wechseln" changes nothing here, the rest
    # belongs to the chat
    if (
        parts := chat_command((without_wake_word(text, wake_words) if wake_words else None) or text)
    ) is not None:
        return Command("chat", text, parts)
    bare = (without_wake_word(text, wake_words) if wake_words else None) or text
    # "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir"
    if (parts := naming.understood(bare, norm(bare))) is not None:
        return Command("name", text, parts)
    if naming.SET_YOURSELF_UP.match(norm(bare)):  # "Richte dich neu ein"
        return Command("einrichtung", text)
    # before "Ab jetzt immer ..." (habit)
    if level := always_thinks(
        norm((without_wake_word(text, wake_words) if wake_words else None) or text)
    ):
        return Command("denken", text, (level, "immer"))
    if said in SWARM_CLOSE:
        return Command("schwarm_zu", text)
    if match := SWARM_MODEL.match(said):
        return Command("schwarm_modell", text, (match[1] or match[2] or match[3],))
    if match := SWARM_WAY.match(said):
        name = match[1].replace(" ", "")
        way = {"abonnement": "abo", "obo": "abo", "guthaben": "api", "antigravity": "agy"}.get(
            name, name
        )
        return Command("schwarm_weg", text, (way,))
    match = SWARM.match(text)
    # before all others: "Schwarm, geh auf opus.com" changes no model
    if match and (match["trenner"] or not NO_SWARM.match(match["auftrag"])):
        rest = norm(match["auftrag"])
        if rest in STOP:  # "Schwarm, stopp" starts no swarm
            return Command("stopp", text)
        if rest in SWARM_CLOSE_WORDS:
            return Command("schwarm_zu", text)
        return Command("schwarm", text, (match["auftrag"].strip(),))
    if KEEP_AT_IT.match(
        asked := re.sub(
            r"\b(bleib(?:e|en sie)?) (?:bitte|einfach|jetzt|mal) ",
            r"\1 ",
            norm(without_wake_word(text, wake_words) or text) if wake_words else said,
        )
    ):
        # "..., bis du die Rechnung hast": if nothing is running and nothing was, that is the task
        goal = re.search(r"\b(?:bis|until|till)\b.*", asked)
        return Command(
            "bleib",
            text,
            (goal[0],)
            if goal and not all(word in _UNTIL_FILLER for word in goal[0].split())
            else (),
        )
    if LONG_TASK_ON.match(re.sub(r"^(?:hey )?(?:morph|dirigent) ", "", said)):
        return Command("dauer", text, ("", "weiter"))
    if match := LONG_TASK.match(
        without_wake_word(text, wake_words) or text if wake_words else text
    ):
        rest = norm(match["auftrag"])
        if rest in STOP or rest in LONG_TASK_END:
            return Command("stopp", text)
        if rest in LONG_TASK_GO_ON:
            return Command("dauer", text, ("", "weiter"))
        # without a punctuation mark (the recognition sometimes leaves them out) only if a task
        # really follows: "Long task manager öffnen" is none
        keeps_at_it = match["t2"] is not None
        # "Bleib dran, bis du die Rechnung hast": that also means what Morph is working on right now
        if (keeps_at_it or match["t3"] is not None) and re.match(r"(?:bis|until|till)\b", rest):
            return Command("bleib", text, (match["auftrag"].strip(),))
        if rest and (
            match["t1"]
            or match["t2"]
            or match["t3"]
            or (
                len(rest.split()) >= (3 if keeps_at_it else 2)
                and not NO_LONG_TASK.match(match["auftrag"])
            )
        ):
            return Command(
                "dauer",
                text,
                (
                    re.sub(r"^und\s+", "", match["auftrag"].strip())
                    if keeps_at_it
                    else match["auftrag"].strip(),
                    "neu",
                ),
            )
        # "Langer Auftrag Fotos": ask instead of carrying it out as an ordinary task
        if not keeps_at_it and match["t3"] is None and not NO_LONG_TASK.match(match["auftrag"]):
            return Command("dauer", text, ("", "neu"))
    if (how := quit_in(text)) is not None:  # before "Beende Paint" (closing)
        return Command("beenden", text, (how,))
    if (command := microphone_command(said, text)) is not None:
        return command
    # before "Mach ... zu" (closing) and the mishearings of "Stopp"
    if STOPWATCH_ON.match(said) or STOPWATCH_OFF.match(said):
        return Command("stoppuhr", text, ("an" if STOPWATCH_ON.match(said) else "aus",))
    # with the talk key or typed, the wake word stays before it
    after_name = without_wake_word(text, wake_words) if wake_words else None
    for variant in (said, norm(after_name)) if after_name else (said,):
        # mishearings and mixed languages: "Stoppuch an", "Stopp Buch aus", "Video Modus on"
        if (command := tolerant(variant, text)) is not None:
            return command
        # "Arbeite auf dem linken Bildschirm" / "Work on the left screen"
        if (command := work_screen(variant, text)) is not None:
            return command
        # "Geh weg", "Get off my monitor", "Geh auf den anderen Bildschirm", "Komm zurück"
        if direction := screens.go_command(variant):
            return Command("abseits", text, (direction,))
    if CARDS_IMPORTANT.match(bare_said := norm(bare)) or CARDS_ALWAYS.match(bare_said):
        return Command(
            "karten", text, ("wichtig" if CARDS_IMPORTANT.match(bare_said) else "immer",)
        )
    if match := CARDS_EXPLAINED.match(bare_said):
        return Command("karten", text, ("knapp" if match["off"] else "erklaert",))
    if PAYMENT_WORDS_OFF.match(said) or PAYMENT_WORDS_ON.match(said):
        return Command("zahlwoerter", text, ("aus" if PAYMENT_WORDS_OFF.match(said) else "an",))
    # before "Zeig die Tafel ..." and "Mach ..."
    if look := look_in(re.sub(r"\s+", " ", FILLER_WORDS.sub(" ", said)).strip()):
        return Command("aussehen", text, (look,))
    if size := size_in(re.sub(r"\s+", " ", FILLER_WORDS.sub(" ", said)).strip()):
        return Command("groesse", text, size)
    # before "Mach ... aus" and "Starte ..." (opening)
    if VIDEO_MODE_OFF.match(said) or VIDEO_MODE_ON.match(said):
        return Command("videomodus", text, ("aus" if VIDEO_MODE_OFF.match(said) else "an",))
    # English fixed commands, independent of [ohr] sprache
    if (command := english_command(said, text, knows_target, wake_words)) is not None:
        return command
    # "Wechsel bitte auf Sonnet" like "Wechsel auf Sonnet"
    said = re.sub(r"\s+", " ", FILLER_WORDS.sub(" ", said)).strip() or said
    if TAKE_TIME.match(said):
        return Command("denken", text, ("high",))
    from ..audio.voices import understood

    # "Lass mich andere Stimmen hören", "Sprich langsamer"; "Schneller!" alone means the task
    if (parts := understood(said)) is not None:
        return Command("stimme", text, parts)
    # "Schalte auf das Privatkonto und auf Opus": every setting on its own
    if re.search(r" (?:und|and) ", said) and len(said.split()) <= 14:
        commands = [
            understand(sentence, knows_target)
            for sentence in re.split(r"\s+(?:und|and)\s+", said)
            if sentence.strip()
        ]
        if len(commands) >= 2 and all(each.kind in SETTINGS for each in commands):
            return Command("mehrere", text, tuple(commands))
    if (command := folder_or_routine(text, said)) is not None:
        return command
    without_filler = re.sub(r"\s+", " ", FILLER_WORDS.sub(" ", said)).strip()
    if EAR_FREE.match(said) or EAR_FREE_OFF.match(said):
        return Command("ohr", text, ("frei" if EAR_FREE.match(said) else "morph",))
    if ALWAYS_LISTEN_OFF.match(without_filler):
        return Command("ohr", text, ("morph",))
    if ALWAYS_LISTEN_ON.match(without_filler):
        return Command("ohr", text, ("immer",))
    if ALWAYS_KEEP_AT_IT.match(said):
        return Command("persistent", text, ("an",))
    if match := PERSISTENT.match(said):
        off = (
            match["da"]
            or match["d"]
            or (match["w"] or match["v"] or "an")
            in ("aus", "ab", "off", "ausschalten", "deaktivieren", "beenden")
        )
        return Command("persistent", text, ("aus" if off else "an",))
    if CHECK_YOURSELF.match(said) or CHECK_REPORT.match(said):
        return Command("pruefdich", text, ("los" if CHECK_YOURSELF.match(said) else "zeigen",))
    if MEMORY.match(said):
        return Command("speicher", text)
    if MEMORY_WHY.match(said):
        return Command("speicher", text, ("warum",))
    if copy := copy_command(said):
        return Command("kopie", text, copy)
    # "Tafel auf den anderen Bildschirm", "Schieb Brave auf den linken Bildschirm"
    if on_screen := screens.command_in(said, knows_target):
        return Command(on_screen[0], text, on_screen[1])
    if board := board_command(said):
        return Command("tafel", text, board)
    if space := space_command(said, norm(text)) or space_command(
        AHEAD_OF_IT.sub("", said), AHEAD_OF_IT.sub("", norm(text))
    ):
        return Command("raum", text, space)
    for pattern, what in ((DELETE_NOTE, "weg"), (RESTORE_NOTE, "zurueck")):
        if said not in NOTE_AWAY and (match := pattern.match(said)):
            return Command(
                "zettel",
                text,
                (
                    what,
                    next(
                        (
                            group.strip()
                            for group in match.groupdict().values()
                            if group and group.strip()
                        ),
                        "",
                    ),
                ),
            )
    if said in NOTE_AWAY or said in NOTE_BACK:
        return Command("zettel", text, ("aus" if said in NOTE_AWAY else "an",))
    for sentences, kind in (
        (STOP, "stopp"),
        (GO_ON, "weiter"),
        (SLEEP, "schlaf"),
        (WIPE, "wischen"),
        (READ_ALOUD, "vorlesen"),
    ):
        if said in sentences:
            return Command(kind, text)
    if WIPE_BOARD.match(said):
        return Command("wischen", text)
    if READ_ALOUD_PATTERN.match(said):
        return Command("vorlesen", text)
    if EAR_ALWAYS.match(said):
        return Command("ohr", text, ("immer",))
    wake = [re.escape(norm(name)) for name in wake_words if norm(name)]
    if EAR_KEY.match(said):
        return Command("ohr", text, ("taste",))
    if EAR_WECKWORT.match(said) or (
        wake and EAR_WECKWORT.match(re.sub(r"\b(?:" + "|".join(wake) + r")\b", "weckwort", said))
    ):
        return Command("ohr", text, ("morph",))
    if COSTS.match(said):
        return Command("kosten", text)
    if QUOTA.match(said):
        return Command("kontingent", text)
    if level := thinking_level(said):
        return Command("denken", text, (level,))
    if match := THINKING.match(said):
        word = match[1] or match[2]
        return Command(
            "denken", text, ("low" if word.startswith(("schnell", "weniger")) else "high",)
        )
    if match := MODEL.match(FABLE.sub("fable", re.sub(r"\b(?:sonet|sonnett)\b", "sonnet", said))):
        return Command("modell", text, (exact_model(said, match[1] or match[2]),))
    # "zweite Konto", "private Konto", "Privatkonto"; never "Bankkonto"
    if (
        len(said.split()) <= 9
        and not re.match(r"(?:wie|was|how|what|öffne|zeig)\b", said)
        and re.search(rf"\b(?:{ACCOUNT_PREFIX})?(?:konto|account)\b", said)
    ):
        if re.search(rf"\b(?:{SECOND_WORD})\b", said):
            from ..common.configuration import SECOND_ACCOUNT

            return Command("konto", text, (SECOND_ACCOUNT,))
        if re.search(r"\b(privat\w*|mein\w*|max|eigen\w*|normal\w*)\b", said):
            return Command("konto", text, ("privat",))
    # then another program is meant
    short_enough = (
        len(said.split()) <= 9
        and CHANGE_OVER.search(said)
        and not re.search(
            r"\b(browser|chrome|brave|edge|firefox|claude fenster|webseite|im fenster|doku\w*|"
            r"docs|referenz|seite)\b",
            said,
        )
    )
    if (
        short_enough
        and (
            match := re.search(
                r"\b(opus|sonnet|haiku)\b|\b(?:auf|mit|nimm|nehmen sie|benutze|"
                r"verwende)\s+(?:das\s+)?(?:modell\s+)?(fable)$",
                said,
            )
        )
        and not re.search(r"\b(abo|api|lokal)\b", said)
    ):
        return Command("modell", text, (exact_model(said, match[1] or match[2]),))
    if short_enough and (
        match := re.search(r"\b(abo|abos|obo|aufs abo|abonnement|api|lokal|lokale|ollama)\b", said)
    ):
        name = match[1].replace("aufs ", "")
        return Command(
            "weg",
            text,
            (
                "api"
                if name == "api"
                else "lokal"
                if name in ("lokal", "lokale", "ollama")
                else "abo",
            ),
        )
    if match := FAST.match(said):
        return Command(
            "schnell",
            text,
            (
                "aus"
                if (match[1] or match[2]) in ("aus", "ab", "off", "ausschalten", "abschalten")
                else "an",
            ),
        )
    if match := WAY.match(said):
        return Command(
            "weg",
            text,
            (
                "api"
                if match[1] in ("api", "schlüssel")
                else "lokal"
                if match[1] in ("lokal", "ollama")
                else "abo",
            ),
        )
    if 5 <= len(said) <= 25:  # mishearings in short commands ("lese vor", "stop halt")
        for sentences, kind in (
            (STOP - _POLITE_STOP, "stopp"),
            (WIPE, "wischen"),
            (READ_ALOUD, "vorlesen"),
        ):
            if _is_misheard(said, sentences):
                return Command(kind, text)
    if (
        (match := CLOSE.match(said))
        and (said.startswith(("schliess", "schließ", "beende")) or said.endswith(" zu"))
        and " und " not in f" {match[1]} "
        and knows_target(match[1])
    ):
        return Command("schliessen", text, (match[1],))
    if (match := LEFT_RIGHT.match(said)) and knows_target(match[1]) and knows_target(match[2]):
        return Command("anordnen", text, (match[1], match[2]))
    if (command := arrange_in(said, knows_target)) is not None:
        return Command(command.kind, text, command.parts)
    if (match := OPEN.match(said)) and " und " not in f" {match[1]} " and knows_target(match[1]):
        return Command("oeffnen", text, (match[1],))
    if (
        match := re.match(r"^kannst du (?:den |die |das )?(.+?) (?:öffnen|aufmachen)$", said)
    ) and knows_target(match[1]):
        return Command("oeffnen", text, (match[1],))
    if (match := re.match(r"^(?:can|could) you (.+)$", said)) and (
        inner := understand(match[1], knows_target)
    ).kind in (
        "denken",
        "tafel",
        "raum",
        "kopie",
        "zettel",
        "persistent",
        "modell",
        "oeffnen",
        "videomodus",
        "stoppuhr",
    ):
        return Command(inner.kind, text, inner.parts)
    if (command := everyday(said, text, knows_target)) is not None:
        return command
    from .intents import command_in

    # in the user's own words, without a name for it: "Ich nehme jetzt auf", "Was kannst du hier?"
    if (command := command_in(said, text)) is not None:
        return command
    # with the talk key "Morph" stays before it
    if after_name and (inner := understand(after_name, knows_target)).kind != "frei":
        return Command(inner.kind, text, inner.parts)
    if zoom := zoom_command(said) or zoom_command(AHEAD_OF_IT.sub("", said)):
        return Command("raum", text, zoom)
    from .quick_actions import command_in as quick_action

    # last of all: what already means something else stays that
    if (parts := quick_action(said, knows_target)) is not None:
        return Command("sofort", text, parts)
    return Command("frei", text)
