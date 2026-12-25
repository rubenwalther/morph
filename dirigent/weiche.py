"""Versteht, was ohne Modell geht: Weckwort, Stopp, Freigabe und einfache feste Befehle. Alles andere geht an Claude."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from . import namen, schirme
from .machselber import frag_nicht_mehr, ich_selber, mach_selber
from .ordnen import lagename, lageworte

ABSCHICKEN = {"abschicken", "schick ab", "schick das ab", "schicks ab", "schick es ab", "ja abschicken",
              "ja perfekt schick das ab", "perfekt schick das ab", "ja schick das ab", "ja schick ab"}
VERWERFEN = {"verwerfen", "nein", "abbrechen", "verwirf das", "nicht abschicken", "nein verwerfen"}
STOPP = {"stopp", "stop", "halt", "halt an", "anhalten", "stopp stopp", "stop stop", "hör auf", "aufhören"}
WEITER = {"weiter", "mach weiter", "weitermachen"}
SCHLAF = {"schlaf", "geh schlafen", "schlafen", "ruh dich aus", "versteck dich", "hör nicht mehr zu"}
WISCHEN = {"wisch weg", "wisch das weg", "alles wegwischen", "zeichnung weg", "zeichnungen weg", "tafel wischen", "mach das weg"}
ZETTEL_AUS = {"zettel weg", "merkzettel weg", "notiz weg", "notizen weg", "zettel ausblenden", "merkzettel ausblenden", "blende den merkzettel aus", "versteck den merkzettel",
              "versteck die zettel", "hide notes", "hide the notes", "hide my notes", "hide the note", "hide my list", "notes off",
              "notizen ausblenden", "blende die notizen aus", "mach den zettel weg"}
ZETTEL_AN = {"zettel zeigen", "merkzettel zeigen", "zeig den merkzettel", "zeig mir den merkzettel", "zeig meinen merkzettel", "zeig die zettel", "zeig meine zettel", "zettel einblenden",
             "merkzettel einblenden", "wo ist mein merkzettel", "show notes", "show the notes", "show my notes", "show the note", "show my list", "notes on",
             "zeig die notizen", "wo sind meine zettel", "show me my notes", "merkzettel wieder einblenden"}
# Einen Zettel weglegen oder zurückholen, ohne Claude: Das geht auch, wenn das Kontingent leer ist
_ZETTEL = r"(?P<n>[\w\- ]*?)(?:\s|-)?(?:(?:merk|notiz)?zettel|(?<=alle )notizen)"
ZETTEL_WEG = re.compile(rf"^(?:lösch|lösche|entfern|entferne)\s+(?:(?:den|die|meinen|meine|alle|mir)\s+)*{_ZETTEL}$|^(?:wirf|schmeiss|schmeisse|schmeiß|nimm|wisch|wische|leg|tu|räum|räume)\s+(?:(?:den|die|meinen|meine|alle|mir)\s+)*{_ZETTEL.replace('?P<n>', '?P<n4>')}\s+weg$|^(?:(?:den|die|alle)\s+)?{_ZETTEL.replace('?P<n>', '?P<n2>')}\s+(?:löschen|entfernen|wegwerfen|wegwischen)$"
                        r"|^(?:delete|remove|clear|wipe|throw\s+away|get\s+rid\s+of)\s+(?:(?:the|my|all)\s+)*(?P<n3>[\w\- ]*?)\s?notes?$")
ZETTEL_ZURUECK = re.compile(rf"^(?:hol|hole|bring|gib|stell|stelle)\s+(?:mir\s+)?(?:(?:den|die|meinen|meine)\s+)?{_ZETTEL}\s+(?:zurück|wieder)(?:\s+her)?$|^(?:(?:den|die)\s+)?(?:merk|notiz)?zettel\s+zurück(?:holen)?$|^(?:bring\s+(?:back\s+)?|restore\s+)(?:(?:the|my)\s+)?(?P<n3>[\w\- ]*?)\s?notes?(?:\s+back)?$")
# "Langer Auftrag: ..." bleibt dran, bis alles getan ist (dauer.py). Auf dem rohen Text, damit Adressen heil bleiben. "Bleib dran"
# und "Keep at it" nur mit Satzzeichen danach, sonst ist es eine Bemerkung; "Dauerauftrag" ist etwas bei der Bank
DAUER = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:(?:(?:start|starte|beginn|beginne|mach|mache|begin|run|do)\s+(?:mir\s+)?(?:einen|ein|a|the)\s+)?(?:langer|langen|lange|long)\s+(?:auftrag|task|job)\b\s*(?P<t1>[:,.!;]*)"
                   r"|(?:bleib|bleiben\s+sie)\s+dran\b\s*(?P<t2>[:,.!;]*)|keep\s+(?:at\s+it|going\s+until\s+it\s+is\s+done)\s*(?P<t3>[:,.!;]+))\s*(?P<auftrag>.*)$", re.I | re.S)
DAUER_WEITER = re.compile(r"^(?:(?:mach|mache)\s+)?(?:mit\s+)?(?:den|dem|der)?\s*(?:langen|langer|lange)\s+auftrag\s+(?:weiter|fortsetzen|weitermachen)$"
                          r"|^(?:mach\s+)?weiter\s+(?:mit\s+dem|am)\s+langen\s+auftrag$|^(?:continue|resume)\s+(?:with\s+)?(?:the\s+|my\s+)?long\s+(?:task|job)$|^long\s+(?:task|job)\s+(?:continue|resume)$")
DAUER_ENDE = {"abbrechen", "beenden", "aus", "ende", "anhalten", "cancel", "quit", "end", "pause"}
DAUER_FORT = {"weiter", "mach weiter", "weitermachen", "fortsetzen", "continue", "resume", "go on"}
KEIN_DAUER = re.compile(r"^(?:ist|war|von|vom|is|was|of|from|manager|an|am|bis|bei|heisst|bedeutet|means)\b", re.I)
# "... und bleib dran", "Zieh das durch", "Mach das ganz fertig": ohne "bis", und nur am Schluss des Satzes oder allein
_DURCHZIEHEN = (r"(?:zieh(?:e)?\s+(?:das|es)(?:\s+(?:jetzt|bitte|ganz|einfach|wirklich))*\s+durch|(?:mach|bring)(?:e)?\s+(?:das|es|alles)(?:\s+(?:jetzt|bitte|noch|mal))*\s+(?:(?:ganz|komplett|wirklich|richtig|vollständig)\s+fertig|zu\s+ende)|"
                r"see\s+(?:it|this)\s+through|finish\s+(?:it|this|everything)\s+(?:completely|all\s+the\s+way))")
# "Bleib dran", "Gib nicht auf", "Mach weiter, bis alles erledigt ist": gilt dem laufenden oder eben beendeten Auftrag, auch ohne Sprechtaste, und gibt ihm keine Rechte (lang.py)
_BIS_FERTIG = r"(?:\s+(?:bis|until|till)\s+(?:zum\s+(?:schluss|ende)|the\s+end|(?:es|das|alles|alle|du|sie|der|die|den|it|everything|all|you|the)\b.{0,40}?\b(?:fertig|erledigt|geschafft|getan|gemacht|klappt|läuft|geht|funktioniert|stimmt|weg|hast|done|finished|works?|complete|have\s+it))(?:\s+(?:ist|sind|hast|haben|is|are))?)?"
BLEIB_DRAN = re.compile(rf"^(?:(?:ja|ok|okay|und|also|yes|and)\s+)*(?:bleib(?:e|en\s+sie)?(?:\s+(?:weiter|da|daran))*\s+dran|gib(?:\s+(?:ja|bloss))?\s+nicht\s+auf|nicht\s+aufgeben|hör(?:e)?\s+nicht\s+auf|lass\s+nicht\s+locker|" + _DURCHZIEHEN + r"|"
                        rf"(?:mach(?:e)?|arbeite)\s+(?:so\s+lange\s+)?weiter(?=\s+bis)|(?:stay|keep)\s+(?:on|at)\s+it|keep\s+(?:going|working)(?=\s+(?:until|till))|(?:don\s?t|do\s+not)\s+(?:give\s+up|stop(?=\s+(?:until|till))))(?:\s+(?:bitte|please))?{_BIS_FERTIG}(?:\s+(?:bitte|please))?$")
_BIS_FUELL = frozenset("bis until till zum schluss ende the end es das alles alle du sie it everything all you wirklich ganz fertig erledigt geschafft getan gemacht klappt läuft geht funktioniert stimmt hast done finished "
                       "work works complete have ist sind haben is are bitte please".split())
VORLESEN = {"lies vor", "lies das vor", "lies mir das vor", "vorlesen", "les vor", "les das vor"}
VORLESEN_MUSTER = re.compile(r"^(?:kannst du |bitte |jetzt |mal )*(?:(?:lies|les|lese|lis|liest)(?: (?!\w*(?:zettel|liste|notiz(?:en)?)\b)\w+){0,3} vor|(?:(?!\w*(?:zettel|liste|notiz(?:en)?)\b)\w+ ){0,2}vor ?lesen)(?: bitte)?$")
KOSTEN = re.compile(r"^(?:und )?(?:was|wie ?viel) ha(?:t|ben) (?:mich )?(?:das|es|der auftrag|die aufträge|du|ich)(?: (?:alles|alle|bisher|heute|jetzt|eben|gerade|insgesamt|zusammen|mich|uns|so|denn|eigentlich|nun|bis|wieder|schon|gestern))* gekostet$"
                    r"|^(?:die )?kosten$|^was kostet (?:das|es) (?:mich|bisher|heute|bis jetzt)$|^wie teuer war (?:das|es)$")
# "Wie viel Kontingent habe ich noch?": der Stand des Abos, ohne Claude zu fragen (das würde ja selbst etwas davon verbrauchen). "Das Limit" allein
# ist oft ein Grenzwert, darum nur "mein Limit"
_KONT = r"(?:(?:abo|claude)?\s?(?:kontingent|quota)|(?:abo|usage)\s?limit)"
_KONT_MEIN = rf"(?:{_KONT}|limit|nutzung|usage|allowance)"
_KONT_NOCH = r"(?:\s+(?:mir|noch|heute|diese|woche|bisher|schon|übrig|frei|da|offen|verbraucht|gebraucht|aufgebraucht|weg))*"
KONTINGENT = re.compile(rf"^(?:und\s+|and\s+)?(?:wie\s?viel\s+(?:(?:vom|von\s+(?:meinem|dem|deinem))\s+)?(?:{_KONT_MEIN}|abo)\s+(?:(?:habe|hab)\s+ich|haben\s+wir|hast\s+du|ist|bleibt|gibt\s+es){_KONT_NOCH}|"
                        rf"wie\s?viel\s+(?:habe\s+ich|haben\s+wir|hast\s+du|ist)(?:\s+(?:noch|heute|diese|woche|bisher|schon))*\s+(?:(?:vom|von\s+(?:meinem|dem|deinem))\s+(?:{_KONT_MEIN}|abo){_KONT_NOCH}|gebraucht|verbraucht)|"
                        rf"wie\s+(?:steht\s+es\s+(?:um|mit)|ist|steht)\s+(?:(?:mein|dein)(?:em)?\s+{_KONT_MEIN}|(?:das|dem)\s+{_KONT})|wann\s+(?:erneuert\s+sich|ist|kommt)\s+(?:(?:mein|dein)\s+{_KONT_MEIN}|das\s+{_KONT})(?:\s+(?:wieder|neu|zurück|voll|da))*|"
                        rf"(?:zeige?\s+(?:mir\s+)?)?(?:(?:mein|das|my|the)\s+)?{_KONT}(?:\s?stand|\s+(?:zeigen|anzeigen|status))?|"
                        rf"how\s+much\s+(?:of\s+)?(?:(?:my|the|your)\s+)?(?:{_KONT_MEIN}|plan|subscription)\s+(?:is|do\s+(?:i|we|you)\s+have|have\s+(?:i|we|you)|did\s+(?:i|we|you))(?:\s+(?:still|left|remaining|used|use|up|so|far|today|this|week))+|how\s+much\s+have\s+you\s+used(?:\s+(?:today|so\s+far|this\s+week))?|"
                        rf"(?:what|how)\s?(?:s|\s+is)\s+(?:(?:my|your)\s+{_KONT_MEIN}|the\s+{_KONT})(?:\s+(?:status|now|like))*|when\s+does\s+(?:(?:my|your)\s+{_KONT_MEIN}|the\s+{_KONT})\s+(?:reset|renew|refresh))$")
WEG = re.compile(r"^(?:schalte?|wechsle?|wechsel|stell|geh|gehe)\s+(?:bitte\s+)?(?:auf|zum|zur|zu|in)\s+(?:das\s+|die\s+|den\s+)?(abo|obo|abonnement|api|schlüssel|lokal|ollama)\b(?!\s+(?:doku|docs|referenz|reference|seite))")
# Fable (experimentell, nur für den Nutzer selbst): Die Erkennung schreibt auch "Fabel"; das gilt nur am Satzende
FABEL = re.compile(r"\b(?:fabel|fabl|feibel|faible)$")
MODELL = re.compile(r"^(?:nimm|benutze|verwende|wechsle|wechsel|schalte|schalt|geh|gehe|stell|stelle)\s+(?:auf\s+|zu\s+|zum\s+)?"
                    r"(?:das\s+|den\s+)?(opus|sonnet|haiku|fable)\b|^(?:auf\s+)?(opus|sonnet|haiku|fable)(?:\s+(?:wechseln|umschalten|nehmen|benutzen))?$")
UMSTELLEN = re.compile(r"\b(?:switch\w*|wechs\w*|umstell\w*|umschalt\w*|schalt\w*|nimm|nehm\w*|benutz\w*|verwend\w*|stell\w*|geh\w*|zurück)\b")
FUELLWOERTER = re.compile(r"\b(?:bitte|mal|doch|jetzt|gerne|gern|kurz|eben|einfach|halt|nochmal|also|please)\b")
# Auch mit Bindestrich oder als zwei Wörter: So schreibt es die Spracherkennung meistens ("Schnell-Modus an", 22.12.)
_SCHNELLMODUS = r"(?:den\s+|the\s+)?(?:schnell(?:er|en)?\s?(?:modus|mode)|fast\s?(?:modus|mode))"
SCHNELL = re.compile(rf"^(?:{_SCHNELLMODUS}|schnell)\s+(?:wieder\s+)?(an|aus|ein|on|off|einschalten|anschalten|ausschalten|abschalten)$|"
                     rf"^(?:schalte?|mache?|stelle?|turn|switch)\s+{_SCHNELLMODUS}\s+(?:wieder\s+)?(an|aus|ein|ab|on|off)$")
# "Denk gründlich" / "Denk schnell": nur der ganze Satz, sonst ist es ein Auftrag ("Denk gründlich nach und mal mir ...")
DENKEN = re.compile(r"^(?:ab\s+|und\s+|wieder\s+)*(?:denk|denke|denkt|denken|überleg|überlege|überlegen)\s+(?:wieder\s+|ab\s+|sofort\s+)*"
                    r"(gründlich\w*|genauer|länger|sorgfältig\w*|tiefer|schnell\w*|weniger)(?:\s+nach)?$"
                    r"|^(?:ab\s+|wieder\s+)*(gründlich\w*|genauer|länger|sorgfältig\w*|schnell\w*)\s+(?:nach)?denken$")
WECK_VARIANTEN = {"morph", "morf", "moaf", "mortf"}  # vermutete Hörfehler des Weckworts (nicht gemessen); ähnliche Wörter erkennt ohne_weckwort ohnehin
# Ordner-Modus und Abläufe: auf dem rohen Text, damit Namen heil bleiben
_VORN = r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:bitte\s+|please\s+)?"
ORDNER_AUS = re.compile(r"^(?:mach|schalte?)\s+(?:den\s+)?ordner\s?modus\s+(?:wieder\s+)?(?:aus|ab)$|^(?:ordner\s?modus|folder\s+mode)\s+(?:aus|beenden|ausschalten|off)$|^(?:beende|schalte?)\s+(?:den\s+)?ordner\s?modus(?:\s+aus)?$|^vergiss\s+den\s+ordner$|^(?:wieder\s+)?ohne\s+(?:den\s+)?ordner$|^(?:turn\s+off|exit|leave)\s+(?:the\s+)?folder\s+mode$")
ORDNER_VERGESSEN = re.compile(_VORN + r"(?:vergiss|forget)\s+(?:den|meinen|the|my)\s+(?:ordner|folder)\s+(?!(?:nicht|zu|in|im|and|und)\b)(?P<n>\S[^,.!?]{1,60}?)\s*[.!?]*$", re.I)
ORDNER_AN = re.compile(_VORN + r"(?:(?:(?:mach|schalte?|turn\s+on|enable)\s+(?:den\s+|the\s+)?)?(?:ordner[\s-]?modus|folder\s+mode)\b\s*[:,]?\s*(?:(?:an|ein|on|mit|für|with|for)\b\s*)*(?:(?:dem|den|der|the)\s+)?(?:(?:ordner|folder)\s+)?(?P<a>.*?)"
                       r"|(?:nimm|nutze?|verwende|benutze?|arbeite|lerne?|lies)\s+(?:ab\s+jetzt\s+)?(?:nur\s+)?(?:noch\s+)?(?:mit\s+|aus\s+)?(?:den|dem)\s+ordner\s+(?P<b>.+?)(?:\s+ein)?"
                       r"|(?:use|learn|read|work\s+with)\s+(?:only\s+)?the\s+folder\s+(?P<c>.+?)|(?:nimm|nutze?|lerne?|lies|use|learn|read)\s+(?:nur\s+|only\s+)?(?P<d>diesen\s+ordner|this\s+folder)(?:\s+ein)?)\s*[.!?]*$", re.I)
# Danach steht ein Satz, kein Ordnername
KEIN_ORDNERNAME = re.compile(r",|^(?:structure|names|on|is|ist|finde)\b|^(?:wieder\s+)?weg$|\b(?:nicht|weiter)\b|\b(?:und|and)\s+(?:\w+\s+)?(?:verschieb|schick|benenn|kopier|lösch|zip|send|move|copy|delete|rename)\w*", re.I)
KEIN_LERNEN = re.compile(r"^(?:hause|der|des|einer|eines|of)\b|\bmit\s+mir$|\bist\s+(?:online|neu)\b", re.I)
_ABLAUF = r"(?:ablauf|workflow|work\s+flow)"
# "Schau mir zu" allein kann auch heissen, dass er nur mitschauen soll (zuschauen.py): Das versteht Claude. Fest ist nur, was einen Namen hinter dem Doppelpunkt oder das Wort Ablauf hat
ABLAUF_LERNEN = re.compile(_VORN + rf"(?:(?:schau(?:\s+mir)?(?:\s+mal)?(?:\s+jetzt)?\s+zu|sieh\s+mir(?:\s+mal)?\s+zu|guck\s+mir(?:\s+mal)?\s+zu|watch\s+me|watch\s+what\s+i\s+do)(?=\s*:\s*\S)|nimm\s+(?:den\s+|einen\s+)?{_ABLAUF}\s+auf|lerne?\s+(?:mal\s+)?(?:den\s+|einen\s+neuen\s+|einen\s+|diesen\s+)?{_ABLAUF}|neuer\s+{_ABLAUF}|"
                           rf"(?:learn|record)\s+(?:the\s+|a\s+new\s+|a\s+|this\s+)?{_ABLAUF}|new\s+{_ABLAUF})\b\s*[:,.]?\s*(?P<rest>.*?)\s*[.!?]*$", re.I | re.S)
ABLAUF_ZEIGEN = re.compile(_VORN + r"(?:pass\s+(?:mal\s+)?auf\s*[,:.!]?\s*)?(?:ich\s+zeige?\s+(?:dir|ihnen)(?:\s+(?:mal|jetzt))*\s*,?\s*wie\s+(?:ich|man)|watch\s+how\s+i|(?:i'll|let\s+me)\s+show\s+you\s+how\s+(?:i|to))\s+(?P<wie>.+?)\s*[.!?]*$", re.I)
ABLAUF_MERKEN = re.compile(_VORN + rf"(?:(?:merke?\s+(?:dir\s+)?(?:das|es)(?:\s+(?:so|jetzt|bitte))?|speichere?\s+(?:das|es))\s+als\s+(?:neuen\s+)?{_ABLAUF}|(?:save|remember)\s+(?:that|this|it)\s+as\s+(?:a\s+|the\s+)?{_ABLAUF}(?:\s+called)?)\s*[:,]?\s*(?P<n>.+?)\s*[.!?]*$", re.I)
ABLAUF_WEG = re.compile(_VORN + rf"(?:vergiss|lösche?|entferne?|forget|delete|remove)\s+(?:(?:den|the|my|meinen)\s+)?{_ABLAUF}\s+(?!(?:nicht\b|aus\s|file\s+in\b|in\s))(?P<n>.+?)\s*[.!?]*$|" + _VORN + rf"(?:den\s+)?{_ABLAUF}\s+(?P<n2>.+?)\s+(?:löschen|entfernen|vergessen)\s*[.!?]*$", re.I)
ABLAUF_ZURUECK = re.compile(_VORN + rf"(?:hole?\s+(?:den\s+)?{_ABLAUF}\s+(?P<n>.+?)\s+zurück|bring\s+back\s+(?:the\s+|my\s+)?{_ABLAUF}\s+(?P<e>.+?))\s*[.!?]*$", re.I)
ABLAUF_MACHEN = re.compile(_VORN + rf"(?:(?:mache?|starte?|führe?|run|do|execute)\s+)?(?:(?:den|mir\s+den|the|my|meinen)\s+)?(?:gelernten\s+)?{_ABLAUF}\b\s*[:,]?\s*(?P<n>.+?)\s*[.!?]*$", re.I)
ABLAUF_LISTE = re.compile(rf"^(?:welche\s+(?:abläufe|workflows)\s+gibt\s+es|welche\s+(?:abläufe|workflows)\s+(?:kannst|kennst|hast)\s+du(?:\s+(?:gelernt|schon))?|(?:zeig(?:\s+mir)?\s+)?(?:die\s+|deine\s+|meine\s+|alle\s+)?(?:gelernten\s+)?abläufe|(?:show|list)(?:\s+me)?\s+(?:my|your|the|all)?\s*workflows(?:\s+you(?:\s+have)?\s+learned)?|(?:which|what)\s+workflows\s+do\s+you\s+know)$")
AUFNAHME_FERTIG = {"fertig", "ich bin fertig", "das wars", "das war s", "das war es", "ende", "aufnahme beenden", "aufnahme fertig", "aufnahme ist fertig", "fertig gelernt", "gelernt", "done", "i am done", "i m done", "that s it", "thats it", "that is it", "finished", "stop recording"}
AUFNAHME_WEG = {"abbrechen", "verwerfen", "vergiss es", "aufnahme abbrechen", "cancel", "discard", "never mind", "nevermind"}


GEWOHNHEIT = re.compile(_VORN + r"(?:ab\s+(?:jetzt|sofort|heute)\s+(?:machst\s+du\s+)?immer|merke?\s+(?:dir\s+)?(?:das\s+)?für\s+immer|gewöhne?\s+dir\s+(?:an|das\s+an)|neue\s+gewohnheit|from\s+now\s+on,?\s+always|always\s+remember|new\s+habit)\b\s*[:,.]?\s*(?:dass\s+|that\s+)?(?P<n>.{4,}?)\s*$", re.I | re.S)
GEWOHNHEIT_WEG = re.compile(_VORN + r"(?:vergiss|lösche?|entferne?|forget|delete|remove)\s+(?:die\s+|alle\s+|the\s+|all\s+|my\s+)?(?:gewohnheit(?:en)?|habits?)\b\s*(?P<n>.*?)\s*[.!?]*$", re.I)
GEWOHNHEIT_LISTE = re.compile(r"^(?:welche\s+gewohnheiten\s+hast\s+du|(?:zeig(?:\s+mir)?\s+)?(?:deine\s+|meine\s+|die\s+)?gewohnheiten|was\s+hast\s+du\s+dir\s+(?:angewöhnt|für\s+immer\s+gemerkt)|(?:show|list)(?:\s+me)?\s+(?:your|my|the)\s+habits|what\s+habits\s+do\s+you\s+have)$")
# "Mach so lange, bis du es findest": Der Nutzer will den Persistent-Modus für diesen Auftrag, ohne ihn so zu nennen
_ZIEL = r"(?:durchläuft|durchlaufen|find\w*|gefunden|schaff\w*|geschafft|klapp\w*|geklappt|funktioniert|läuft|lauf\w*|fertig|erledigt|hast|gelöst|stimmt|geht|besteh\w*|works?|found|done|finished|solved|succeed\w*|passes|got\s+it|have\s+it|correct)"
DRANBLEIBEN = re.compile(rf"\b(?:so\s?lange?|bis)\b[^.!?]{{0,60}}?\bbis\b[^.!?]{{0,60}}?\b{_ZIEL}\b|\b(?:so\s?lange?)\b[^.!?]{{0,40}}?\b(?:weiter|probier\w*|versuch\w*|such\w*)\b|\bbis\s+(?:du|sie)\s+(?:es|ihn|sie|das|die|den|alles|alle|etwas|was|eine?n?)\b[^.!?]{{0,50}}?\b{_ZIEL}\b|\bbis\s+(?:es|alles|das)\s+(?:wirklich\s+|ganz\s+)?{_ZIEL}\b|"
                         rf"\bgib\s+(?:ja\s+|bloss\s+|bitte\s+)?nicht\s+auf\b|\bmach\w*\s+(?:\w+\s+){{0,2}}so\s?lange\b[^.!?]{{0,30}}?\bfindest\b|\bbis\s+(?:alle|der|die|das)\s+(?:\w+\s+)?(?:durchläuft|durchlaufen|grün\s+(?:ist|sind))\b|\bbis\s+(?:der|die|das)\s+(?:fehler|bug|problem)\s+(?:weg|behoben|gelöst)\b|\begal\s+was\s+es\s+kostet\b|\b(?:hör|höre)\s+(?:erst|nicht)\s+auf\b|\begal\s+wie\s+(?:lange|oft|viel\s+(?:zeit|versuche|es\s+kostet))\b|\bkoste\s+es\s+was\s+es\s+wolle\b|\bprobier\w*\s+(?:alles(?!\s+aus\b)|es\s+so\s+oft)\b|"
                         rf"\b(?:until|till)\s+(?:you|it|everything|all)\b[^.!?]{{0,50}}?\b{_ZIEL}\b|\b(?:don\s?t|do\s+not)\s+(?:stop(?!\s+(?:the|my)\b)|give\s+up)\b|\bkeep\s+(?:trying|searching|going(?!\s+straight)|looking(?!\s+at))\b|\bno\s+matter\s+how\s+(?:long|many|much)\b|\bwhatever\s+it\s+takes\b")
DRANBLEIBEN_ENDE = re.compile(rf"(?:^|\b(?:und|and|dann|then)\s+)(?:bleib(?:e)?\s+(?:bitte\s+)?(?:da\s+)?dran|(?:stay|keep)\s+(?:on|at)\s+it|{_DURCHZIEHEN})(?:\s+(?:bitte|please))?$")
KEIN_DRANBLEIBEN = re.compile(r"^(?:put\s+on|antwort\w*|reply|answer|spiel\w*|play|öffne|open|lies|read|übersetz\w*|translate|google|warte|wart|sag|sage|erinner\w*|stell|timer|wait|tell|remind|was|wie|wann|warum|wieso|what|how|when|why|erklär\w*|explain)\b")


# Diktat oder ein Titel: die Worte sind nicht an ihn gerichtet
NUR_ERWAEHNT = re.compile(r"^\s*(?:schreib\w*|write|mail|text)\b[^.!?]*?(?::|\bmit dem satz\b|\bdass\b|\bthat\b)|\b(?:film|lied|song|video)\s+(?:heisst|namens|called)\b|\bsong\s+(?:don|never|keep)|\b(?:satz|text|titel|sentence|line)\s+(?:gib|hör|don|keep|never)\b|\bis\s+the\s+title\b", re.I)


# Hier wird nur gewartet ("Lass das Video laufen, bis es fertig ist") oder etwas anderes gezählt ("egal wie lange der Flug dauert")
NUR_WARTEN = re.compile(r"\b(?:warte|wart|wait|lass(?! nicht)|let)\b.*\b(?:bis|until|till)\b|\begal wie (?:lange|oft|viel) (?!es\b|du\b|sie\b|das\b|zeit\b|versuche\b)")


def will_dranbleiben(text: str) -> bool:
    """Verlangt der Nutzer in eigenen Worten, dass er nicht aufhört, bis es geschafft ist? "Warte, bis der Download fertig ist" nicht."""
    text = re.split(r"[:\"„«“]", text, maxsplit=1)[0]  # danach kommt Diktiertes oder ein Titel, das ist nicht an ihn gerichtet
    t = norm(re.sub(r"'", " ", text))
    return bool(DRANBLEIBEN.search(t) or DRANBLEIBEN_ENDE.search(norm(re.sub(r"[,;.]\s", " und ", text)))) and not NUR_WARTEN.search(t) and not KEIN_DRANBLEIBEN.match(t) and not NUR_ERWAEHNT.search(text)


def wissen(text: str, t: str) -> Befehl | None:
    """Ordner-Modus und Abläufe. t: norm(text)."""
    if ORDNER_AUS.match(t):
        return Befehl("ordner", text, ("aus", ""))
    if m := ORDNER_VERGESSEN.match(text):  # danach fragt er wieder, bevor er ihn liest
        return Befehl("ordner", text, ("vergiss", m["n"].strip("\"'«» ")))
    if (m := ORDNER_AN.match(text)) and not KEIN_ORDNERNAME.search(next((g for g in m.groups() if g), "")) and \
            (m["a"] is not None or not re.search(r"^(?:auf|raus|auswendig)\b|\b(?:und|and|als|zum|for)\b", m["b"] or m["c"] or "", re.I)):
        name = next((g for g in m.groups() if g), "").strip().strip("\"'«»")
        return Befehl("ordner", text, ("an", "" if norm(name) in ("diesen", "diesen ordner", "this", "this folder", "hier", "diesem ordner", "diesem") else name) if name else ("stand", ""))
    if ABLAUF_LISTE.match(t):
        return Befehl("ablauf", text, ("liste", "", ""))
    if GEWOHNHEIT_LISTE.match(t):
        return Befehl("gewohnheit", text, ("liste", ""))
    if m := GEWOHNHEIT_WEG.match(text):
        return Befehl("gewohnheit", text, ("weg", m["n"].strip("\"'«»: ") or ("alle" if re.search(r"gewohnheiten|habits", t) else "")))
    if (m := GEWOHNHEIT.match(text)) and not re.search(r",\s*(?:put|write|add|send|schreib|setz|schick)\b", m["n"], re.I):
        return Befehl("gewohnheit", text, ("dazu", m["n"].strip()))
    for muster, was in ((ABLAUF_WEG, "weg"), (ABLAUF_ZURUECK, "zurueck"), (ABLAUF_MERKEN, "merken")):
        if m := muster.match(text):
            return Befehl("ablauf", text, (was, next(g for g in m.groups() if g).strip("\"'«» "), ""))
    if m := ABLAUF_ZEIGEN.match(text):
        return Befehl("ablauf", text, ("lernen", re.sub(r"\s+(?:mache|macht|tue|do)$", "", m["wie"].strip("\"'«» ")), ""))
    if (m := ABLAUF_LERNEN.match(text)) and not KEIN_LERNEN.search(m["rest"]):
        rest = m["rest"].strip("\"'«» ")
        if (k := re.match(r"(?P<n>[^:.]{2,60})[:.]\s+(?P<wie>.{15,})$", rest, re.S)):  # gleich dazu erklärt: nichts vorzumachen
            return Befehl("ablauf", text, ("erklaeren", k["n"].strip(), k["wie"].strip()))
        return Befehl("ablauf", text, ("lernen", rest, ""))
    if m := ABLAUF_MACHEN.match(text):
        return Befehl("ablauf", text, ("machen", re.sub(r"\s+(?:aus|ab)$", "", m["n"].strip("\"'«» ")), ""))
    return None


# Immer zuhören, ohne Sprechtaste: "Hör immer zu" und alles, was Leute sonst dafür sagen
_TASTE = r"(?:die\s+|eine\s+|der\s+|the\s+|a\s+)?(?:sprech\s?)?(?:taste|knopf|key|button|push\s+to\s+talk(?:\s+key)?)"
_IMMER = r"(?:immer|dauernd|dauerhaft|ständig|permanent|durchgehend|die\s+ganze\s+zeit)"
_ZUHOERMODUS = rf"(?:den\s+|das\s+|the\s+)?(?:(?:{_IMMER}|dauer)\s?(?:zuhören|zuhör|hören|hör)(?:\s?(?:modus|mode))?|(?:freihand|freisprech|hands?\s?free|always\s+on|always\s+listening|always\s+listen)\s?(?:modus|mode)?)"
ZUHOEREN_AN = re.compile(rf"^(?:(?:schalte?|mach|mache|stell|stelle|aktivier\w*|turn|switch|enable|start)\s+(?:on\s+|an\s+)?)?{_ZUHOERMODUS}(?:\s+(?:an|ein|on|einschalten|anschalten|aktivieren))?$|"
                         rf"^(?:hör|höre|hoer)\s+(?:mir\s+)?(?:auch\s+)?(?:{_IMMER}\s+)?(?:zu\s+)?ohne\s+(?:dass\s+ich\s+)?{_TASTE}(?:\s+(?:zu|halte|halten|drücke|drücken|muss|zuhalten|zudrücken))*$|^(?:hör|höre|hoer)\s+(?:mir\s+)?{_IMMER}\s+zu(?:\s+ohne\s+.*{_TASTE}.*)?$|"
                         rf"^(?:zuhören\s+|hören\s+)?ohne\s+{_TASTE}(?:\s+zuhören)?$|^ich\s+(?:will|möchte|mag)\s+{_TASTE}\s+nicht\s+(?:mehr\s+)?(?:immer\s+)?(?:halten|drücken)(?:\s+müssen)?$|"
                         rf"^listen\s+(?:all\s+the\s+time\s+|always\s+)?without\s+(?:holding\s+|pressing\s+)?{_TASTE}$|^i\s+don\s?t\s+want\s+to\s+(?:hold|press)\s+{_TASTE}(?:\s+(?:all\s+the\s+time|anymore))?$")
ZUHOEREN_AUS = re.compile(rf"^(?:(?:schalte?|mach|mache|deaktivier\w*|turn|switch|disable|stop)\s+(?:off\s+)?)?{_ZUHOERMODUS}\s+(?:wieder\s+)?(?:aus|ab|off|ausschalten)$|^(?:turn\s+off|disable|stop|deaktivier\w*)\s+{_ZUHOERMODUS}$|^(?:hör|höre)\s+(?:wieder\s+)?nur\s+(?:noch\s+)?mit\s+{_TASTE}(?:\s+zu)?$|^wieder\s+(?:nur\s+)?mit\s+{_TASTE}$|"
                          rf"^(?:stopp?|beende|lass|hör\s+(?:bitte\s+)?auf(?:\s+mit)?)\s+(?:(?:den|das|dem|die|mir|mich)\s+)*{_IMMER}\s+(?:zu\s?zuhören|zuzuhören|zu\s?hören)$|"
                          r"^(?:stop|quit)\s+(?:always\s+listening|listening\s+(?:all\s+the\s+time|always|to\s+everything))$|^(?:don\s?t|do\s+not)\s+(?:always\s+listen|listen\s+(?:all\s+the\s+time|always))(?:\s+any\s?more)?$")
# "Persistent-Modus an": jeder Auftrag läuft, bis er erledigt ist. Mit den Hörfehlern der Spracherkennung
_PERSISTENT = r"(?:den\s+|the\s+)?(?:persist\w*|persisten\w*|persister\w*|persistence|hartnäckig\w*|dranbleib\w*|bleib\s+dran)\s?(?:modus|mode|modi|mod|mood|moods)"
PERSISTENT = re.compile(rf"^(?:(?:(?P<da>deaktivier\w*|disable|stop\s+using|stop|end|beende)|aktivier\w*|enable|start)\s+|(?:mach|mache|schalt|schalte|stell|stelle|turn|switch)\s+(?:(?P<v>on|off|an|ein|aus)\s+)?)?{_PERSISTENT}(?:\s+(?:wieder\s+)?(?P<w>an|ein|aus|ab|on|off|einschalten|anschalten|ausschalten|aktivieren|deaktivieren|beenden))?$|^kein(?:en)?\s+(?P<d>{_PERSISTENT})\s+mehr$")
# "Bleib immer dran, bis es erledigt ist": So heisst der Schalter im Fenster. Ohne "immer" gilt es nur diesem Auftrag (BLEIB_DRAN)
IMMER_DRAN = re.compile(r"^(?:(?:bleib|bleibe|bleiben\s+sie)\s+(?:ab\s+(?:jetzt\s+)?)?immer\s+dran|immer\s+dranbleiben)(?:\s+bis\s+(?:es|alles|du)\s+(?:erledigt|fertig)\s+(?:ist|bist))?$|"
                        r"^always\s+(?:keep\s+(?:at\s+it|going)|stay\s+on\s+it)(?:\s+until\s+(?:it|you|everything)\s?(?:s|re|is|are)\s+(?:done|finished))?$")
# "Prüf dich": der Selbsttest (selbsttest.py). Nur, wenn er selbst gemeint ist: "Prüf das" und "Zeig mir den Prüfbericht" gehen an Claude
_SELBSTTEST = r"(?:selbst\s?(?:test|check)|selbst\s?prüfung|self\s?(?:test|check))"
PRUEF_DICH = re.compile(rf"^(?:(?:über)?(?:prüf|prüfe|prüft|prüfen)|teste?|checke?|kontrolliere?)\s+dich(?:\s+(?:selbst|selber|einmal|jetzt|ganz|komplett|durch))*$|^(?:check|test)\s+yourself(?:\s+now)?$|"
                        rf"^(?:(?:mach|mache|start|starte|run|do)\s+(?:(?:einen|den|deinen|a|the|your)\s+)?)?{_SELBSTTEST}(?:\s+(?:starten|machen))?$")
# "Mach die Tafel hell", "Dunkles Aussehen", "Nimm die alte Tafel": wie die Bühne aussieht ([buehne] aussehen). Nur mit Tafel, Aussehen, Design oder "dich":
# "Dunkelmodus an" allein meint eher Windows und geht an Claude
_LOOK = r"(?P<{0}>hell(?:e[ns]?|er)?|weiss(?:e[ns]?)?|dunkel|dunkle[ns]?|dunkler|schwarze?[ns]?|klassisch(?:e[ns]?)?|alte[ns]?|bisherige[ns]?|neue[ns]?|light|bright|white|dark|black|classic|old|new)"
_LOOK_WAS = r"(?:tafeln?|whiteboard|board|aussehen|design|look|farben|colou?rs?)"
AUSSEHEN = re.compile(r"^(?:(?:mach|mache|stell|stelle|schalt|schalte|färb|färbe|make|turn|set)\s+)(?:(?:die|das|dein|deine[ns]?|the|your)\s+)?(?:" + _LOOK_WAS + r"|dich|yourself)\s+(?:wieder\s+|auf\s+|to\s+|again\s+)*" + _LOOK.format("a") + r"(?:\s+(?:um|again))?$|"
                      r"^(?:(?:nimm|nehme|benutze?|zeige?|gib|wechsle?|wechsel|schalte?|stell|stelle|ich\s+(?:will|möchte|hätte\s+gern)|use|show|switch|change|go|give)\s+)?(?:(?:mir|me|wieder|back|auf|zu|zur|to)\s+)*(?:(?:die|das|dein|deine[ns]?|eine?|the|your|a)\s+)?"
                      + _LOOK.format("b") + r"\s+" + _LOOK_WAS + r"(?:\s+(?:wieder|um|an|bitte|haben|again|please))*$|"
                      r"^(?:die\s+)?tafel\s+(?:wieder\s+)?(?:(?P<c>hell|dunkel|klassisch)|(?P<frueher>wie\s+(?:früher|vorher|bisher)))$")


_OPUS_55 = re.compile(r"\b(?:5\s?5|55|fünf\s+(?:punkt\s+|komma\s+)?fünf|five\s+(?:point\s+)?five)\b")
_OPUS_56 = re.compile(r"\b(?:5\s?6|56|fünf\s+(?:punkt\s+|komma\s+)?sechs|five\s+(?:point\s+)?six)\b")


def genaues_modell(t: str, name: str) -> str:
    """"Nimm Opus" meint das neueste (__main__.einstellen), "Nimm Opus 5.5" und "Nimm Opus 5.6" genau dieses. t: norm(text)."""
    return name if name != "opus" else "opus56" if _OPUS_56.search(t) else "opus55" if _OPUS_55.search(t) else name


# "Kannst du die Tafel auf Weiss wechseln?", "Macht die Tafel hell einfach", "Ich hätte die Tafel lieber dunkel": Jedes Wort gehört zu dieser Bitte, sonst ist es keine.
# Eine Tafel, eine Farbe, ein Wort fürs Ändern; "wesseln" ist ein Hörfehler
_LOOK_ZIEL = re.compile(r"^(?:tafel|whiteboard|board|aussehen|design|look)$")
_LOOK_FARBE = re.compile(r"^(?:hell(?:e[ns]?)?|weiss(?:e[ns]?)?|dunkel|dunkle[ns]?|schwarz(?:e[ns]?)?|klassisch(?:e[ns]?)?|light|white|dark|black|classic)$")
_LOOK_TUN = re.compile(r"^(?:mach(?:e|en|t|st)?|wec?h?s(?:s|e)?ln?|wechsel[nt]?|wess?eln|umstellen|stell(?:e|en)?|umschalten|schalt(?:e|en)?|ändern?|färben?|lieber|hätte|möchte|will|haben|"
                       r"make|change|switch|turn|set|want|like|prefer|have)$")
_LOOK_FUELL = frozenset("kannst könntest würdest du sie ich mir uns die das den dein deine auf in zu bitte mal doch einfach jetzt gerne gern wieder ganz lieber um eher hey ja und "
                        "can could would you i me please the your a to into just now again back rather d".split())


def _aussehen_umschrieben(t: str) -> str:
    """Die eine Farbe in so einer Bitte, sonst leer."""
    w = t.split()
    farbe, ziel, tun = ([x for x in w if muster.match(x)] for muster in (_LOOK_FARBE, _LOOK_ZIEL, _LOOK_TUN))
    ganz = len(w) <= 11 and all(x in _LOOK_FUELL or any(muster.match(x) for muster in (_LOOK_FARBE, _LOOK_ZIEL, _LOOK_TUN)) for x in w)
    return farbe[0] if ganz and len(farbe) == 1 and len(ziel) == 1 and tun else ""


def aussehen(t: str) -> str | None:
    """"dunkel", "hell" oder "klassisch"; None, wenn es nicht so ein Satz ist. "alt" ist die Tafel mit Handschrift, "neu" die Vorgabe. t: norm(text)."""
    t = t.replace("ß", "ss")  # so schreibt es die Erkennung
    m = AUSSEHEN.match(t)
    w = _aussehen_umschrieben(t) if not m else "alt" if m["frueher"] else m["a"] or m["b"] or m["c"]
    if not w:
        return None
    return "hell" if w.startswith(("hell", "weiss", "light", "bright", "white")) else "klassisch" if w.startswith(("klass", "alt", "bisher", "classic", "old")) else "dunkel"


# "Mach dich grösser", "Grössere Schrift": wie gross die Figur und die Schrift sind ([buehne] figur, schrift). "Mach die Schrift grösser" kann auch das Dokument meinen, das
# vorn steht: Das entscheidet Claude
_ETWAS_G = r"(?:(?:noch|wieder|etwas|viel|ein\s+(?:bisschen|wenig|stück)|bisschen|a\s+(?:little\s+)?bit|a\s+little|a\s+lot|much|even)\s+)*"
_GROSS = r"(?P<{0}>grösser|größer|groesser|bigger|larger|kleiner|smaller|riesig|huge|ganz\s+gross|gross|groß|big|large|klein|small|tiny|normal(?:\s+gross|\s+size)?)"
FIGUR_GROSS = re.compile(rf"^(?:(?:mach|mache|make)\s+(?:dich|yourself|(?:die|the|deine|your)\s+(?:figur|figure))\s+(?:wieder\s+)?{_ETWAS_G}{_GROSS.format('a')}|(?:kannst|könntest)\s+du\s+dich\s+{_ETWAS_G}{_GROSS.format('b')}\s+machen|"
                         rf"(?:werde?|get|be|sei)\s+{_ETWAS_G}{_GROSS.format('c')}|(?:die\s+)?figur\s+{_ETWAS_G}{_GROSS.format('d')}|(?:du\s+bist|you\s+are|you\s+re)\s+(?:mir\s+)?(?:viel\s+|etwas\s+|much\s+|way\s+)?(?:zu|too)\s+(?P<zu>klein|gross|groß|small|big|large)(?:\s+for\s+me)?)$")
SCHRIFT_GROSS = re.compile(rf"^(?:(?:(?:mach|mache|make|stell|stelle)\s+)?(?:deine|your)\s+(?:schrift(?:grösse|größe)?|text|font)\s+(?:auf\s+|to\s+)?{_ETWAS_G}{_GROSS.format('a')}|(?:(?:nimm|benutze?|use|ich\s+(?:möchte|will|brauche)|i\s+(?:want|need))\s+)?(?:(?:eine?|a)\s+)?{_ETWAS_G}"
                           r"(?P<b>grössere|größere|kleinere|sehr\s+gross[e]?|sehr\s+große|grosse|große|normale|normal|bigger|larger|smaller|very\s+large|very\s+big|large|big)\s+(?:schrift(?:grösse|größe)?|text(?:\s+size)?|font(?:\s+size)?))$")


def groesse(t: str) -> tuple[str, str] | None:
    """("figur" oder "schrift", "groesser", "kleiner" oder die Stufe als Zahl); None, wenn es nicht so ein Satz ist. t: norm(text)."""
    for was, muster, sehr in (("figur", FIGUR_GROSS, "1.5"), ("schrift", SCHRIFT_GROSS, "1.3")):
        if not (m := muster.match(t)):
            continue
        if zu := m.groupdict().get("zu"):
            return was, "groesser" if zu in ("klein", "small") else "kleiner"
        w = " ".join(next(x for n, x in m.groupdict().items() if x and n != "zu").replace("ß", "ss").replace("groess", "gröss").split())
        if w.startswith(("grösser", "bigger", "larger")):
            return was, "groesser"
        if w.startswith(("kleiner", "smaller")):
            return was, "kleiner"
        return was, "1.0" if w.startswith("normal") else sehr if w.startswith(("sehr", "very", "riesig", "huge", "ganz")) else ("0.8" if was == "figur" else "1.0") if w in ("klein", "small", "tiny") else "1.25" if was == "figur" else "1.15"
    return None


PRUEF_BERICHT = re.compile(r"^(?:zeig|zeige|öffne)\s+(?:mir\s+)?deinen\s+prüf\s?bericht$|^(?:show|open)\s+(?:me\s+)?your\s+(?:check|self\s?(?:test|check))\s+report$")
SPEICHER = re.compile(r"^(?:wie\s*viel|wieviel)\s+(?:arbeits)?speicher\s+(?:ist\s+(?:noch\s+)?frei|hast\s+du(?:\s+noch)?(?:\s+frei)?|hat\s+(?:er|es)|brauchst\s+du|habe\s+ich\s+noch|bleibt)$|^speicher(?:stand|\s+anzeigen)$|"
                      r"^(?:wie\s*viel|wieviel)\s+(?:ram|vram)\s+(?:ist\s+(?:noch\s+)?frei|brauchst\s+du)$|^how\s+much\s+(?:memory|ram|vram)\s+(?:is\s+(?:still\s+)?(?:free|left)|do\s+you\s+(?:use|need))$")
# "Warum ist der Speicher voll?", "What is using my RAM?": wer ihn braucht, ohne Claude (speicher.py). Ist die Platte gemeint, steht sie im Satz
_RAM = r"(?:(?:der|den|dein|mein|meinen|the|my|your|the\s+pc\s?s)\s+)?(?:arbeits\s?speicher|speicher|ram|memory)"
SPEICHER_WARUM = re.compile(rf"^(?:warum|wieso|weshalb|why)\s+(?:ist|is|wird)\s+{_RAM}\s+(?:(?:so|fast|schon\s+wieder|immer|almost|nearly|always|getting)\s+)*(?:voll|knapp|full|low)$|^(?:warum|wieso|weshalb|why)\s+(?:ist|is)\s+(?:(?:so|fast|almost)\s+)*(?:wenig|little)\s+{_RAM}\s+(?:frei|free|left)$|"
                            rf"^(?:was|wer|welche[sr]?\s+programme?|what|which\s+programs?|who)\s+(?:braucht|brauchen|belegt|belegen|frisst|fressen|verbraucht|verbrauchen|(?:is|s)\s+(?:using|eating|taking)|are\s+using|uses?|is\s+eating|is\s+taking|takes?|eats?)\s+(?:(?:(?:so|zu|gerade|denn|da)\s+)*(?:viel|am\s+meisten|den\s+ganzen|meinen\s+ganzen)\s+|(?:up\s+)?(?:all\s+(?:of\s+)?|the\s+most\s+|most\s+of\s+|so\s+much\s+)?)?{_RAM}$")
# "Tafel unten rechts", "Schieb die Tafel nach links", "Tafel kleiner", "Tafel wo Platz ist": ohne Claude, auch während er erklärt
_TAFEL = r"(?:tafeln?|whiteboard|board|zeichnung|skizze|drawing|blackboard)"
_SENK, _WAAG = {"oben": "oben", "unten": "unten", "unte": "unten", "top": "oben", "upper": "oben", "bottom": "unten", "lower": "unten"}, {"links": "links", "rechts": "rechts", "left": "links", "right": "rechts"}
_ORT = rf"(?P<ort>(?:(?:{'|'.join([*_SENK, *_WAAG])}|mitte|center|centre|middle)\s*){{1,2}})"
TAFEL_ORT = re.compile(rf"^(?:kannst\s+du\s+)?(?:(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|leg|lege|mach|tu|zeig|zeichne|häng|move|put|push|place|shift|show)\s+)?(?:(?:die|das|the|deine|your)\s+)?{_TAFEL}\s+"
                       rf"(?:(?:soll|muss|weiter|bitte|ganz|nach|to|in|an|auf|at|on|the|die|der|dem|den|ecke|corner|rand|bildschirmrand|seite|side|unten\s+in|oben\s+in)\s+)*{_ORT}\s*(?:(?:hin|in|der|ecke|corner|side|seite|rand|vom|of|the|bildschirm|screen|am|on|schieben|verschieben|stellen|setzen|legen)\s*)*$")
TAFEL_MASS = re.compile(rf"^(?:(?:mach|make|zeig)\s+)?(?:(?:die|das|the)\s+)?{_TAFEL}\s+(?:(?:etwas|viel|noch|ein\s+bisschen|bisschen|a\s+bit|a\s+little|much|even)\s+)*(?P<mass>kleiner|grösser|größer|groesser|smaller|bigger|larger)$")
# Was man sagt, wenn eine Tafel dasteht, ohne sie so zu nennen: "Mach das grösser", "Nutz den ganzen Bildschirm", "Schieb das in die Mitte", "Wieder wie vorher". Steht keine da, ist es ein
# gewöhnlicher Satz (__main__._tafel_gemeint): "Mach das grösser" meint dann etwas im Programm
_DIES = r"(?:(?:das|es|sie|die|dies(?:es)?|ihn|it|this|that)(?:\s+(?:ding|ganze|thing))?|(?:(?:die|das|den|der|diese|dieses|the|this|that|your)\s+)?(?:tafeln?|whiteboard|board|zeichnung|skizze|erklärung|drawing|sketch|(?:3\s?d\s?)?mod(?:ell|el)|diagramm?|grafik|picture))"
_KANN_ES = r"(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?|(?:can|could|would)\s+you\s+)?"
_ETWAS = r"(?:(?:noch|wieder|etwas|viel|ein\s+(?:bisschen|wenig|stück)|bisschen|a\s+(?:little\s+)?bit|a\s+little|a\s+lot|much|even)\s+)*"
_MASSWORT = r"(?:kleiner|grösser|größer|groesser|smaller|bigger|larger)"
DAS_MASS = re.compile(rf"^(?:{_KANN_ES}(?:mach|mache|zeig|zeige|zieh|ziehe|make|show)\s+(?:mir\s+)?{_DIES}\s+{_ETWAS}{_MASSWORT}|(?:kannst|könntest)\s+du\s+(?:mir\s+)?{_DIES}\s+{_ETWAS}{_MASSWORT}\s+(?:machen|zeigen|ziehen)|"
                      rf"(?:(?:und|and)\s+)?{_ETWAS}{_MASSWORT}|(?:geht|ginge)\s+(?:das|es)\s+(?:auch\s+)?{_ETWAS}{_MASSWORT}|{_DIES}\s+(?:soll|muss|should\s+be|darf)\s+{_ETWAS}{_MASSWORT}(?:\s+(?:sein|werden))?)$")
DAS_VERGROESSERN = re.compile(rf"^(?:{_KANN_ES}(?:vergrösser|vergrößer|vergroesser|verkleiner)e?\s+{_DIES}(?:\s+(?:etwas|noch|wieder|ein\s+(?:bisschen|wenig)))?|(?:kannst|könntest)\s+du\s+{_DIES}\s+{_ETWAS}(?:vergrössern|vergrößern|verkleinern)|{_KANN_ES}(?:enlarge|shrink)\s+{_DIES})$")
DAS_ZU = re.compile(rf"^(?:(?:{_DIES}\s+(?:ist|is)|that\s?s|it\s?s)\s+(?:mir\s+)?)?(?:viel\s+|etwas\s+|ein\s+bisschen\s+|much\s+|way\s+|a\s+bit\s+)?(?:zu|too)\s+(?P<zu>klein|gross|groß|small|big|large)(?:\s+for\s+me)?$")  # "Das ist mir zu klein"
VORREDE = re.compile(rf"^(?:{_DIES}\s+(?:ist|is)\s+(?:mir\s+)?(?:viel\s+|etwas\s+|much\s+|way\s+)?(?:zu|too)\s+(?:klein|gross|groß|small|big|large)|(?:ich\s+(?:kann|seh|sehe)|i\s+(?:can\s?t|cannot))\s+(?:das|es|this|that|it)?\s*(?:nicht|kaum)?\s*(?:lesen|sehen|erkennen|read|see)?)\s+(?=(?:mach|mache|zeig|zeige|make|show|nutz|nutze|use|schieb|schiebe|move)\b)")  # "Ich kann das kaum lesen, mach das grösser"
_GANZER = r"(?:den\s+|the\s+|my\s+|meinen\s+)?(?:ganze[nr]?|gesamte[nr]?|komplette[nr]?|volle[nr]?|whole|entire|full)\s+(?:bildschirm|schirm|monitor|screen|display)"
_VOLL = r"(?:(?:im|in|als|auf|auf\s+den|in\s+den|to|in|into|go)\s+)?(?:vollbild(?:modus)?|full\s?screen(?:\s+mode)?)"
DAS_GANZ = re.compile(rf"^(?:{_KANN_ES}(?:nutze?|benutze?|nimm|verwende?|fülle?|brauche?|use|take|fill)\s+(?:dafür\s+|dazu\s+)?{_GANZER}(?:\s+(?:dafür|dazu|aus|damit|for\s+(?:it|this|that)))?|(?:kannst|könntest)\s+du\s+(?:dafür\s+)?{_GANZER}\s+(?:dafür\s+)?(?:nutzen|benutzen|nehmen|verwenden|füllen)|"
                      rf"{_KANN_ES}(?:mach|mache|zeig|zeige|stell|stelle|zieh|make|show|put)\s+(?:mir\s+)?{_DIES}\s+(?:(?:auf|über|on|across|to)\s+{_GANZER}|{_VOLL}|bildschirmfüllend|so\s+gross\s+(?:wie\s+(?:möglich|es\s+geht)|es\s+geht)|as\s+(?:big|large)\s+as\s+possible|ganz\s+gross)|"
                      rf"(?:kannst|könntest)\s+du\s+{_DIES}\s+(?:(?:auf|über)\s+{_GANZER}|{_VOLL}|ganz\s+gross)\s+(?:machen|zeigen|stellen|ziehen)|{_DIES}\s+(?:(?:auf|über|on)\s+{_GANZER}|{_VOLL}))$")
_IN_DIE_MITTE = r"(?:in\s+die|auf\s+die|to\s+the|in\s+the|into\s+the|to|in)\s+(?:mitte|center|centre|middle)(?:\s+(?:vom|des|of\s+the)\s+(?:bildschirms?|screen))?"
DAS_MITTE = re.compile(rf"^(?:{_KANN_ES}(?:zentriere?|center|centre)\s+{_DIES}|(?:kannst|könntest)\s+du\s+{_DIES}\s+(?:zentrieren|{_IN_DIE_MITTE}\s+(?:schieben|setzen|stellen|rücken|legen|machen|tun|holen))|"
                       rf"{_KANN_ES}(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|rück|rücke|leg|lege|mach|mache|tu|hol|hole|move|put|push|place|shift|bring)\s+{_DIES}\s+(?:wieder\s+|back\s+)?{_IN_DIE_MITTE}|(?:{_DIES}\s+)?(?:wieder\s+)?{_IN_DIE_MITTE}(?:\s+(?:damit|bitte))?)$")
DAS_ORT = re.compile(rf"^{_KANN_ES}(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|rück|rücke|leg|lege|move|put|push|place|shift)\s+(?:das|es|sie|it|this|that)\s+(?:(?:weiter|etwas|ganz|nach|to|in|an|auf|at|on|the|die|der|den|ecke|corner|rand|seite|side)\s+)*"
                     rf"{_ORT}\s*(?:(?:hin|in|der|ecke|corner|side|seite|rand|vom|of|the|bildschirm|screen|schieben|verschieben|stellen|setzen|legen)\s*)*$")
DAS_VORHER = re.compile(rf"^(?:{_KANN_ES}(?:mach|mache|stell|stelle|setz|setze|schieb|schiebe|leg|lege|put|make|set|move)\s+{_DIES}\s+)?(?:(?:wieder|zurück|back|again)\s+)*(?:(?:so\s+)?wie\s+(?:(?:es|sie|das)\s+)?(?:vorher|zuvor|davor|(?<=wieder\swie\s)(?:vorhin|eben))(?:\s+war)?|(?:to\s+)?(?:how|(?:the\s+)?way)\s+(?:it|that)\s+was(?:\s+before)?|like\s+(?:it\s+was\s+)?before|as\s+(?:it\s+was\s+)?before)(?:\s+(?:machen|stellen))?$|"
                        rf"^(?:die\s+)?tafel\s+(?:wieder\s+)?wie\s+(?:vorher|vorhin|zuvor)$")
TAFEL_FREI = re.compile(rf"^(?:(?:die|das|the)\s+)?{_TAFEL}\s+(?:wieder\s+)?(?:wo\s+(?:es\s+)?platz\s+(?:ist|hat)|automatisch|normal(?:\s+gross|\s+size)?|wo\s+du\s+willst|irgendwo|wherever\s+there\s+is\s+(?:room|space)|automatic|anywhere)$")


# Steht ein räumliches Modell auf der Tafel: drehen, aufschneiden, zerlegen, von oben ansehen, ohne Claude. Ohne Modell ist es ein gewöhnlicher Auftrag
_ES = r"(?:(?:mir\s+)?(?:es|das|die|den|ihn|sie|it|this|that)(?:\s+(?:modell|model|ganze|ding|thing|teile))?|the\s+(?:model|thing))"
_NOCH = r"(?:\s+(?:bitte|mal|einmal|nochmals|noch\s+(?:mal|einmal)|wieder|jetzt|again|please|now|for\s+me))*"
_SEITEN = {"oben": "oben", "above": "oben", "top": "oben", "unten": "unten", "below": "unten", "vorne": "vorne", "vorn": "vorne", "front": "vorne", "hinten": "hinten", "behind": "hinten", "back": "hinten",
           "links": "links", "left": "links", "rechts": "rechts", "right": "rechts", "seite": "rechts", "side": "rechts", "schräg": "schraeg"}
_DU = r"(?:kannst|könntest)\s+du"
RAUM = (("drehe", re.compile(rf"^(?:(?:dreh|drehe|rotier|rotiere|rotate|spin|turn)\s+{_ES}{_NOCH}(?:\s+(?:um|herum|rum|weiter|im\s+kreis|um\s+die\s+eigene\s+achse|around|round))?{_NOCH}|(?:lass|let)\s+{_ES}(?:\s+sich)?\s+(?:drehen|spin|rotate)|"
                             rf"{_DU}\s+{_ES}{_NOCH}\s+drehen|(?:das\s+)?modell\s+drehen|(?:(?:zeig|zeige)\s+(?:{_ES}\s+)?)?von\s+allen\s+seiten|show\s+me\s+all\s+sides)$")),
        ("schneide", re.compile(rf"^(?:(?:schneid|schneide|schnied)\s+{_ES}{_NOCH}\s+(?:auf|durch)|cut\s+{_ES}{_NOCH}\s+(?:open|in\s+half)|{_DU}\s+{_ES}{_NOCH}\s+aufschneiden|aufschneiden|cross\s+section|"
                                rf"(?:zeig|zeige)\s+(?:(?:mir|{_ES})\s+)?(?:den\s+querschnitt|im\s+(?:quer)?schnitt|das\s+innere)|show\s+(?:me\s+)?the\s+(?:inside|cross\s+section))$")),
        ("zerlege", re.compile(rf"^(?:(?:zerleg|zerlege|explode|disassemble)\s+{_ES}{_NOCH}|(?:zieh|ziehe|nimm|bau|baue)\s+{_ES}{_NOCH}\s+auseinander|(?:take|pull)\s+{_ES}{_NOCH}\s+apart{_NOCH}|{_DU}\s+{_ES}{_NOCH}\s+(?:zerlegen|auseinandernehmen)|"
                               rf"(?:(?:(?:zeig|zeige|show)\s+(?:(?:mir|me)\s+)?)?(?:(?:die|eine|the|an?)\s+)?)?(?:explosions(?:ansicht|zeichnung)|exploded\s+view))$")),
        ("ganz", re.compile(rf"^(?:(?:setz|setze|bau|baue|füg|füge|schieb|schiebe)\s+{_ES}{_NOCH}\s+zusammen|mach\s+{_ES}{_NOCH}\s+(?:wieder\s+zu|ganz)|put\s+{_ES}(?:\s+back)?\s+together{_NOCH}|{_DU}\s+{_ES}{_NOCH}\s+zusammen(?:setzen|bauen)|"
                            rf"zusammen(?:setzen|bauen)|(?:re)?assemble\s+{_ES}{_NOCH})$")))
_TEMPO = r"(?:(?:noch|etwas|ein\s+bisschen|bisschen|ein\s+wenig|a\s+bit|a\s+little|even)\s+)*(?P<viel>(?:viel|deutlich|much|a\s+lot|way)\s+)?(?P<t>schneller|langsamer|faster|slower|more\s+slowly|more\s+quickly|normal(?:\s+schnell)?|at\s+normal\s+speed)"
DREH_TEMPO = tuple(re.compile(m) for m in (
    rf"^(?:dreh|drehe|rotier|rotiere|rotate|spin|turn)\s+{_ES}{_NOCH}\s+(?:(?:herum|rum|around)\s+)?{_TEMPO}{_NOCH}(?:\s+(?:herum|rum|around))?$", rf"^(?:lass|let)\s+{_ES}(?:\s+sich)?\s+{_TEMPO}\s+(?:drehen|spin|rotate|turn)$",
    rf"^(?:lass|let)\s+{_ES}\s+(?:spin|rotate|turn)\s+{_TEMPO}$", rf"^(?:{_DU}\s+{_ES}{_NOCH}|{_ES}\s+soll\s+sich)\s+{_TEMPO}\s+drehen$", rf"^{_TEMPO}\s+drehen$", rf"^(?:turn|spin|rotate)\s+{_TEMPO}$"))
DREH_ZU = re.compile(rf"^(?:{_ES}\s+(?:dreht\s+sich|spins|turns|is\s+(?:spinning|turning))\s+(?P<viel>viel\s+|much\s+|way\s+)?(?:zu|too)\s+(?P<t>schnell|langsam|fast|slowly|slow)|(?:dreh|drehe)\s+{_ES}\s+nicht\s+so\s+(?P<n>schnell|langsam))$")
NUR_TEMPO = re.compile(rf"^(?:und\s+|and\s+|jetzt\s+|now\s+)?{_TEMPO}$")
RAUM_VON = re.compile(rf"^(?:(?:zeig|zeige|dreh|drehe|schau|show|turn|look)(?:\s+(?:me|mir))?(?:\s+{_ES})?{_NOCH}\s+|(?:und\s+|and\s+)?(?:jetzt\s+|now\s+)?)?(?:(?:ansicht|view)\s+)?(?:von|from)\s+(?:der\s+|the\s+)?({'|'.join(_SEITEN)}){_NOCH}$")
_NAH = r"(?:näher|von\s+(?:nahem|nahe|näher)|aus\s+der\s+nähe|gross|groß|closer|up\s+close|close\s+up)"
RAUM_NAH = re.compile(rf"^(?:zoom(?:e|\s+in)?(?:\s+(?:mal|bitte|jetzt|näher|ran|rein|hinein))*\s+(?:auf|in|an|zu|zum|zur|on|into|to|onto)\s+|(?:geh|gehe|flieg|fliege|fahr|fahre|go|fly|move)\s+(?:mal\s+)?(?:(?:näher|closer)\s+(?:an|zu|zum|zur|to)|(?:hinein\s+)?in|into)\s+)(?P<a>.+?)(?:\s+(?:ran|rein|hinein|heran))?$"
                      rf"|^(?:zeig|zeige|show)\s+(?:(?:mir|me)\s+)?(?:mal\s+)?(?P<b>.+?)\s+{_NAH}$|^{_DU}\s+(?:mal\s+)?(?:näher\s+)?(?:auf|in|an|zu|zum|zur)\s+(?P<c>.+?)\s+(?:(?:näher\s+)?(?:ran|rein|hinein|heran)\s*)?(?:zoomen|gehen)$")
RAUM_FERN = re.compile(r"^(?:zoom(?:e)?\s+(?:(?:wieder|back|ganz)\s+)*(?:raus|heraus|zurück|weg|out)|(?:geh|gehe|go)\s+(?:wieder\s+|back\s+)?(?:raus|heraus|out)|(?:zeig|zeige|show)\s+(?:(?:mir|me)\s+)?(?:wieder\s+)?(?:alles|das\s+ganze(?:\s+modell)?|everything|the\s+whole\s+(?:thing|model))(?:\s+(?:wieder|again))?)$")
ANSICHT = {"draufsicht": "oben", "top view": "oben", "vorderansicht": "vorne", "front view": "vorne", "rückansicht": "hinten", "back view": "hinten", "seitenansicht": "rechts", "side view": "rechts", "schräg von oben": "schraeg"}


def farbe_befehl(t: str) -> tuple | None:
    """("die Hefe", "rot"). Gilt nur, wenn an der Tafel genau eine Sache so heisst (werkzeuge.faerbbar), sonst ist es ein gewöhnlicher Auftrag."""
    from .tafel import farbwunsch
    return (f[0], f[1]) if (f := farbwunsch(t)) else None


def _wie_schnell(m) -> str:
    wort = m["t"]
    return "normal" if "normal" in wort else ("viel " if m["viel"] else "") + ("schneller" if wort in ("schneller", "faster", "more quickly") else "langsamer")


def dreh_tempo(t: str, nur: bool = False) -> str:
    """"Dreh es langsamer": schneller, langsamer, viel schneller, viel langsamer, normal; "" wenn es nicht darum geht. nur: auch das blosse "Langsamer"."""
    t = re.sub(r"\s+(?:bitte|please)\b|^(?:bitte|please)\s+", "", t)
    if m := next((m for muster in (*DREH_TEMPO, *((NUR_TEMPO,) if nur else ())) if (m := muster.match(t))), None):
        return _wie_schnell(m)
    if m := DREH_ZU.match(t):
        return ("viel " if m["viel"] else "") + ("langsamer" if (m["t"] or m["n"]) in ("schnell", "fast") else "schneller")
    return ""


def raum_befehl(t: str, ganz: str = "") -> tuple | None:
    """ganz: der Satz noch mit Füllwörtern."""
    if t in ANSICHT:
        return "von", ANSICHT[t]
    if tempo := dreh_tempo(ganz or t) or dreh_tempo(t):
        return "drehe", tempo
    if m := RAUM_VON.match(t):
        if re.search(r"\bfrom the top\b", t) and "view" not in t or m[1] in ("vorne", "vorn") and re.search(r"\b(?:nochmals|nochmal|noch (?:mal|einmal)|wieder)\b", ganz or t):
            return None  # "From the top", "nochmal von vorne" heisst: von Anfang an
        return "von", _SEITEN[m[1]]
    return next(((was, "") for was, muster in RAUM if muster.match(t)), None)


def zoom_befehl(t: str) -> tuple | None:
    """("zoom", Teil) oder ("zoom", "") für wieder ganz. Gilt nur, wenn ein Modell mit so einem Teil dasteht, und kein anderer fester Befehl passt."""
    if RAUM_FERN.match(t):
        return "zoom", ""
    m = RAUM_NAH.match(t)
    teil = next((g for g in m.groups() if g), "") if m else ""
    return ("zoom", teil) if teil and len(teil.split()) <= 5 else None


# Was an der Tafel steht, als Bild in die Zwischenablage oder gleich ins Programm vorn. Nur mit seinem Namen: "Kopier das" meint markierten Text, und
# "Schneid es auf" schneidet das Modell auf. Steht nichts da, ist es ein gewöhnlicher Auftrag (werkzeuge.zeichnung_da)
_STEHT = r"(?:(?:die|das|deine?|meine?|diese[ns]?|the|your|my|this|that)\s+)(?:(?P<tafel>(?:ganze\s+|whole\s+)?(?:tafel|whiteboard|blackboard|board|zeichnung|skizze|drawing|sketch))|(?P<modell>(?:3\s?d\s?)?mod(?:ell|el)))"
_STEHT_DEM = r"(?:(?:der|deiner|dem|deinem|diesem|dieser)\s+|(?<=vom\s))(?:(?P<tafel>(?:ganzen\s+)?(?:tafel|whiteboard|zeichnung|skizze))|(?P<modell>(?:3\s?d\s?)?modell))"
_KANNST = r"(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?"
_ZWISCHEN = r"(?:\s+(?:in\s+(?:die|meine)\s+zwischenablage|(?:in)?to\s+(?:the|my)\s+clipboard))?"
KOPIE = tuple((re.compile(m), wohin) for m, wohin in (
    (rf"^(?:kopiere?|copy|cut\s+out)\s+(?:mir\s+)?{_STEHT}{_ZWISCHEN}$", "ablage"), (rf"^schneide?\s+(?:mir\s+)?{_STEHT}\s+aus$", "ablage"), (rf"^{_KANNST}{_STEHT}{_ZWISCHEN}\s+(?:kopieren|ausschneiden)$", "ablage"),
    (r"^(?:mache?|make|take)\s+(?:mir\s+)?(?:(?:eine?n?|a)\s+)?(?:bild|foto|screenshot|picture|photo|image)\s+(?:davon|of\s+(?:it|this|that))$", "ablage"),
    (rf"^mache?\s+(?:mir\s+)?(?:eine?n?\s+)?(?:bild|foto|screenshot)\s+(?:von|vom)\s+{_STEHT_DEM}$", "ablage"),
    (rf"^(?:make|take)\s+(?:(?:me\s+)?a\s+)?(?:screenshot|picture|photo|image)\s+of\s+{_STEHT}$", "ablage"),
    (rf"^(?:füge?|setze?|packe?)\s+(?:mir\s+)?{_STEHT}\s+(?:hier|da|dort)\s+(?:ein|rein|hinein)$", "einfuegen"), (rf"^{_KANNST}{_STEHT}\s+(?:hier|da|dort)\s+(?:einfügen|einsetzen|reinpacken)$", "einfuegen"),
    (rf"^(?:paste|insert|put)\s+{_STEHT}\s+(?:in\s+|right\s+)?(?:here|there)$", "einfuegen")))


def kopie_befehl(t: str) -> tuple | None:
    """("tafel" oder "modell", "ablage" oder "einfuegen"). t: norm(text) ohne Füllwörter."""
    for muster, wohin in KOPIE:
        if m := muster.match(t):
            return "modell" if m.groupdict().get("modell") else "tafel", wohin
    return None


def _ort(m) -> str | None:
    w = m["ort"].split()
    senk, waag = [_SENK[x] for x in w if x in _SENK], [_WAAG[x] for x in w if x in _WAAG]
    return None if len(senk) > 1 or len(waag) > 1 else " ".join(senk + waag) or "mitte"


def tafel_befehl(t: str) -> tuple | None:
    """("ort", "unten rechts"), ("ort", "") für den gewohnten Platz, ("um", 1) oder -1 für grösser und kleiner: gilt auch für die nächsten Tafeln. ("das", "groesser"), "kleiner", "ganz",
    "vorher" oder ein Ort: gilt der einen, die dasteht, und nur wenn eine dasteht. None, wenn es nicht darum geht. t: norm(text)."""
    t = VORREDE.sub("", t)
    if TAFEL_FREI.match(t):
        return "ort", ""
    if m := TAFEL_MASS.match(t):
        return "um", -1 if m["mass"] in ("kleiner", "smaller") else 1
    if (m := TAFEL_ORT.match(t)) and (ort := _ort(m)):
        return "ort", ort
    if DAS_MASS.match(t):
        return "das", "kleiner" if re.search(r"\b(?:kleiner|smaller)\b", t) else "groesser"
    if m := DAS_ZU.match(t):
        return "das", "groesser" if m["zu"] in ("klein", "small") else "kleiner"
    if DAS_VERGROESSERN.match(t):
        return "das", "kleiner" if re.search(r"verkleiner|shrink", t) else "groesser"
    if DAS_GANZ.match(t):
        return "das", "ganz"
    if DAS_MITTE.match(t):
        return "das", "mitte"
    if DAS_VORHER.match(t):
        return "das", "vorher"
    if (m := DAS_ORT.match(t)) and (ort := _ort(m)):
        return "das", ort
    return None


# Fünf Stufen, wie bei Claude selbst (effort): "Denk mehr nach" und "Denk weniger nach" gehen eine Stufe, sonst nennt man sie
STUFEN = ("low", "medium", "high", "xhigh", "max")
_STUFE = {"low": r"low|niedrig(?:e[nrms]?)?|tief|minimal|minimum|wenig", "medium": r"medium|mittel|mittlere[nrms]?|mittelmässig|mittelmäßig",
          "normal": r"(?:ganz\s+)?normal(?:ly)?(?:\s+again)?|wie\s+(?:sonst|immer|vorher|üblich)|(?:as|like)\s+(?:usual|before)",  # zurück auf seine Grundstufe
          "xhigh": r"(?:extra|x|sehr|very)\s?(?:high|hoch|hai|gründlich|viel|hard)", "max": r"max|maximal(?:e[nrms]?)?|maximum|voll|ultra|so\s+(?:viel|gründlich|fest)\s+(?:wie|du)\s+(?:möglich|kannst)|as\s+hard\s+as\s+(?:you\s+can|possible)",
          "high": r"high|hoch|hohe[nrms]?|viel", "+1": r"(?:noch\s+|etwas\s+|ein\s+bisschen\s+|a\s+bit\s+)?(?:mehr|more|höher|higher)", "-1": r"(?:noch\s+|etwas\s+|a\s+bit\s+)?(?:weniger|less|niedriger|lower)|nicht\s+so\s+lange"}
_ALLE = "|".join(f"(?:{r})" for r in _STUFE.values())
_REGLER = r"(?:(?:effort|efford)(?:\s?(?:level|stufe))?|denkaufwand|denkstufe|denktiefe|gründlichkeit|thinking(?:\s+effort)?)"
DENKSTUFE = re.compile(rf"^(?:ab\s+)?(?:denk|denke|denkt|überleg|überlege|think)\s+(?:wieder\s+|ab\s+|mit\s+|auf\s+|at\s+|with\s+)*(?P<a>{_ALLE})(?:\s+(?:nach|effort|kraft|power))?$"
                       rf"|^(?:(?:stell|stelle|setz|setze|schalt|schalte|mach|nimm|wechsel|wechsle|set|turn|put|switch|change)\s+)?(?:(?:den|die|das|deinen|deine|the|your)\s+)?{_REGLER}\s+(?:auf\s+|zu\s+|to\s+|at\s+|on\s+)?(?P<b>{_ALLE})(?:\s+(?:um|stellen|setzen))?$"
                       rf"|^(?:stell|stelle|schalt|schalte|wechsel|wechsle|geh|gehe|set|switch|change|go)\s+(?:dich\s+)?(?:auf|zu|to|on)\s+(?:the\s+)?(?P<e>{_ALLE})\s+{_REGLER}(?:\s+um)?$"
                       rf"|^(?:mit\s+|with\s+|nimm\s+|use\s+|kannst\s+du\s+)?(?P<c>{_ALLE})\s+(?:{_REGLER}|nachdenken)$"
                       r"|^(?:stell|stelle|schalt|schalte|wechsel|wechsle|geh|switch)\s+(?:auf|to)\s+(?P<d>low|medium|mittel|high|(?:extra|x)\s?(?:high|hoch|hai)|max|maximum)$")


# "Lass dir ruhig Zeit", "Das darf ruhig länger dauern" als ganzer Satz: wie "Denk länger nach"
ZEIT_LASSEN = re.compile(r"^(?:(?:nimm|lass)\s+dir\s+(?:(?:dafür|dabei|damit|ruhig|gerne?|etwas|mehr|genug|viel)\s+)*zeit(?:\s+(?:dafür|dabei|damit))?|(?:das|es)\s+darf\s+(?:ruhig\s+)?(?:etwas\s+)?länger\s+(?:dauern|gehen)|"
                         r"take\s+(?:your|more|some\s+more|as\s+much)\s+time(?:\s+(?:as\s+you\s+need|with\s+(?:it|this|that)))?)$")
# Nur das ändert die Grundstufe; ohne "immer" gilt eine Denkstufe für das, woran man gerade ist (tempo.Denktiefe)
DENKT_IMMER = re.compile(r"\b(?:(?:ab|von)\s+(?:jetzt|sofort|heute)(?:\s+an)?\s+(?:immer|dauerhaft)|für\s+immer|dauerhaft|immer|from\s+now\s+on\s+always|always|permanently)\b")


def denkt_immer(t: str) -> str | None:
    """Die Stufe aus "Denk ab jetzt immer gründlich", "Ab jetzt immer Effort auf max"; None, wenn es das nicht ist. t: norm(text)."""
    rest = " ".join(FUELLWOERTER.sub(" ", DENKT_IMMER.sub(" ", t, count=1)).split())
    if rest == " ".join(FUELLWOERTER.sub(" ", t).split()):
        return None
    rest = re.sub(r"^(?:mit|with)\s+|\s+from\s+now\s+on$", "", rest)
    if stufe := denkstufe(rest):
        return stufe
    m = DENKEN.match(rest) or DENKEN_EN.match(rest)
    return ("low" if (m[1] or m[2]).startswith(("schnell", "weniger", "fast", "quick", "less")) else "high") if m else None


_MARX = re.compile(r"\b(?:marx|marks|macks|maks|mags|maxx)\b")  # so hört die Erkennung "max"; nur neben "Effort", sonst ist es der Philosoph


def denkstufe(t: str) -> str | None:
    """Die genannte Stufe (STUFEN), "+1" für mehr, "-1" für weniger, None: nicht davon die Rede. t: norm(text)."""
    m = DENKSTUFE.match(_MARX.sub("max", t) if re.search(rf"\b{_REGLER}\b", t) else t)
    wort = next((g for g in m.groupdict().values() if g), None) if m else None
    return next((s for s, r in _STUFE.items() if wort and re.fullmatch(r, wort)), None)


# -- Verbinden mit einem Claude-Chat (chat.py): auf dem rohen Text, damit der Wortlaut einer Nachricht heil bleibt --------------------
# "Sitzung" allein ist ein Termin, darum nur mit "Claude" davor; "Chat" allein ist der von Claude Code, ausser ein anderer Dienst steht dabei
_CLAUDE = r"claude[\s-]*(?:code[\s-]*)?"
_CHAT = rf"(?:(?:{_CLAUDE})?(?:chats?|chatt|tschat|tschät)|{_CLAUDE}(?:sitzung(?:en)?|sessions?|instan(?:z(?:en)?|ces?)))\b(?!-)"
_VORWORT = r"(?:(?P<vor>[^\W_][\w'-]*(?:\s+[^\W_][\w'-]*){0,2}?)[\s-]+)?"
_ZIEL_CHAT = rf"(?:(?:dem|den|der|meinem|meinen|meiner|diesem|diesen|dieser|einem|the|my|this|that|a)\s+)?(?:{_VORWORT}{_CHAT}|(?:claude(?:\s+code)?)\b)"
_EINSCHUB = r"(?:(?:bitte|mal|doch|jetzt|wieder|gleich|please|now)\s+)*"
CHAT_AN = [re.compile(_VORN + m + r"\s*[.!?]*$", re.I | re.S) for m in (
    rf"(?:verbinde?n?|connecte?)\s+(?:dich|mich|uns|sie\s+sich)\s+{_EINSCHUB}mit\s+{_ZIEL_CHAT}[\s,:]*(?P<nach>.*?)",
    rf"(?:(?:kannst|könntest|willst)\s+du\s+)?(?:dich\s+)?{_EINSCHUB}mit\s+{_ZIEL_CHAT}[\s,:]*(?P<nach>.*?)\s+verbinden",
    rf"(?:stelle?\s+(?:mal\s+)?(?:die|eine)\s+verbindung\s+(?:zu|zum|mit)\s+{_ZIEL_CHAT}[\s,:]*(?P<nach>.*?)\s+her|klinke?\s+dich\s+in\s+{_ZIEL_CHAT.replace('?P<vor>', '?P<vor2>')}[\s,:]*(?P<nach2>.*?)\s+ein)",
    rf"(?:(?:can|could|would)\s+you\s+)?connect\s+(?:yourself\s+|me\s+|up\s+)?{_EINSCHUB}(?:to|with)\s+{_ZIEL_CHAT}[\s,:]*(?P<nach>.*?)")]
CHAT_AUS = re.compile(_VORN + rf"(?:trenne?n?\s+(?:dich|mich|uns|sie\s+sich)(?:\s+{_EINSCHUB}(?:vom|von)\s+{_ZIEL_CHAT})?|(?:trenne?|beende|löse?|kappe?)\s+(?:die\s+)?verbindung\s+(?:zu|zum|mit|vom)\s+{_ZIEL_CHAT.replace('?P<vor>', '?P<vor2>')}|(?:die\s+)?verbindung\s+(?:zu|zum|mit)\s+{_ZIEL_CHAT.replace('?P<vor>', '?P<vor4>')}\s+(?:trennen|beenden|lösen)|{_CHAT}\s+trennen|"
                      rf"disconnect\s+(?:yourself\s+)?(?:from\s+)?{_ZIEL_CHAT.replace('?P<vor>', '?P<vor3>')})(?:\s+(?:bitte|wieder|jetzt|please|now))*\s*[.!?]*$", re.I)
CHAT_SAGEN = re.compile(_VORN + rf"(?:(?:kannst|könntest)\s+du\s+|(?:can|could)\s+you\s+)?(?P<was>sage?|frage?|tell|ask)\s+{_EINSCHUB}(?:dem|den|meinem|meinen|diesem|diesen|the|my|this|that)\s+{_VORWORT}{_CHAT}[\s,:;.]*(?P<text>.*)$", re.I | re.S)
_VIELE = r"(?:claude\s+(?:code\s+)?)?chats|claude\s+(?:code\s+)?(?:sitzungen|sessions)"
CHAT_LISTE = re.compile(rf"^(?:(?:welche|was\s+für)\s+(?:{_VIELE})\s+(?:sind|laufen|gibt\s+es|siehst\s+du|kennst\s+du|hast\s+du|habe\s+ich)(?:\s+(?:gerade|noch|alles|alle|da|offen|aktiv|am\s+laufen))*|(?:zeige?|nenne?)\s+(?:mir\s+)?(?:alle\s+|die\s+|meine\s+)*(?:offenen\s+|laufenden\s+)(?:{_VIELE})|(?:zeige?\s+(?:mir\s+)?)?(?:alle\s+|die\s+|meine\s+)*claude\s+(?:code\s+)?chats|"
                        rf"(?:which|what)\s+(?:{_VIELE})\s+(?:are|do\s+(?:you|i)\s+(?:see|have|know))(?:\s+(?:there|open|running|active|right\s+now|now|currently))*|(?:list|show)(?:\s+me)?\s+(?:the\s+|my\s+|all\s+|your\s+)*(?:open\s+|running\s+)(?:{_VIELE})|(?:list|show)(?:\s+me)?\s+(?:the\s+|my\s+|all\s+)*claude\s+(?:code\s+)?chats)$")
CHAT_STAND = re.compile(r"^(?:bist\s+du\s+(?:noch\s+|gerade\s+|jetzt\s+|schon\s+)*mit\s+(?:dem|einem|meinem)\s+(?:claude\s+)?chat\s+verbunden|mit\s+welchem\s+(?:claude\s+)?chat\s+bist\s+du\s+(?:gerade\s+|jetzt\s+)*verbunden|are\s+you\s+(?:still\s+)?connected\s+to\s+(?:the|a|my)\s+(?:claude\s+)?chat|(?:which|what)\s+(?:claude\s+)?chat\s+are\s+you\s+connected\s+to)$")
# Chats von anderen: WhatsApp, Teams, der Twitch-Chat, ChatGPT ... Damit hat dieser Befehl nichts zu tun, das ist ein Auftrag
CHAT_FREMD = re.compile(r"\b(?:whats\s?app|teams|slack|discord|telegram|signal|threema|messenger|insta\w*|snap\w*|twitch|youtube|zoom|skype|imessage|facebook|linkedin|tinder|reddit|steam|moodle|matrix|gpt\w*|chatgpt|gemini|copilot|grok|support\w*|kunden\w*|customer|live\w*|stream\w*|gruppen\w*|group|familien\w*|family|klassen\w*|team|video\w*|online\w*|handy\w*|phone|web\w*|server\w*|anonym\w*)\b", re.I)
_BEZUG = {"im", "in", "mit", "von", "vom", "aus", "beim", "bei", "am", "auf", "und", "with", "from", "of", "on", "at", "and", "alle", "allen", "leuten", "everyone", "who"}
KEIN_CHATNAME = re.compile(r"^(?:von|vom|mit(?!\s+(?:dem|der)\s+(?:titel|namen))|bei|auf|in|im|of|with(?!\s+the\s+(?:title|name))|from|on|at)\b", re.I)
KEINE_NACHRICHT = re.compile(r"^(?:team|teams|gruppe|group|bot|bots|room|raum|app|fenster|window|partner|mitglieder\w*|members|moderator\w*|teilnehmer\w*|participants|verlauf|history|nichts|nothing|gpt)\b|^(?:bescheid|hallo\s+sagen)[.!]*$", re.I)
_CHAT_THEMA = re.compile(r"\b(?:bitte|jetzt|please|now)\b|^(?:über|zum\s+thema|zu|namens|mit\s+(?:dem|der)\s+(?:titel|namen)|about|called|named|with\s+the\s+(?:title|name))\s+", re.I)

_NUR_CLAUDE = re.compile(r"^claude(?:\s+code)?$", re.I)  # "Claude-Chat": kein Name


def chat_befehl(text: str) -> tuple[str, ...] | None:
    """("an", Name, was danach kommt), ("aus",), ("liste",), ("stand",), ("sag" oder "frag", Nachricht, Name); None, wenn es nicht um einen Chat von
    Claude Code geht. Name leer: der offene. Der rohe Text, ohne ein eigenes Weckwort davor."""
    t = norm(re.sub(_VORN, "", text, flags=re.I))
    if CHAT_LISTE.match(t):
        return ("liste",)
    if CHAT_STAND.match(t):
        return ("stand",)
    if m := CHAT_AUS.match(text):
        return None if CHAT_FREMD.search(" ".join(m[g] or "" for g in ("vor", "vor2", "vor3", "vor4"))) else ("aus",)
    if m := CHAT_SAGEN.match(text):
        vor, nachricht = m["vor"] or "", m["text"].strip()
        anfang = " ".join(nachricht.split()[:4])
        if CHAT_FREMD.search(vor) or set(norm(vor).split()) & _BEZUG or KEINE_NACHRICHT.match(nachricht) or (KEIN_CHATNAME.match(anfang) and CHAT_FREMD.search(anfang)):
            return None
        return ("frag" if m["was"].lower().startswith(("frag", "ask")) else "sag", nachricht, _NUR_CLAUDE.sub("", vor))
    m = next((m for muster in CHAT_AN if (m := muster.match(text))), None)
    if m is None:
        return None
    g = m.groupdict()
    vor, nach = g.get("vor") or g.get("vor2") or "", (g.get("nach") or g.get("nach2") or "").strip()
    nach, *rest = re.split(r"(?:^|\s*,?\s+)(?:und|and)\s+(?:dann\s+|then\s+)?(?=\S+\s+\S)", nach, maxsplit=1)  # "... und sag mir, was wir entschieden haben"
    if CHAT_FREMD.search(f"{vor} {nach}") or KEIN_CHATNAME.match(nach) or set(norm(vor).split()) & _BEZUG or len(nach.split()) > 6:
        return None
    return "an", f"{_NUR_CLAUDE.sub('', vor)} {_CHAT_THEMA.sub('', nach)}".strip(" ,.:«»\"'"), rest[0].strip() if rest else ""


def ohne_weckworte(text: str, weckwoerter) -> str:
    """Fremder Text, den er gleich vorliest (die Antwort eines Chats): ohne "Morph" und was so klingt. Sonst hörte das Mikrofon ihn sagen
    "Morph, lösche ...", und aus einer fremden Antwort würde ein Auftrag."""
    return re.sub(r"[^\W\d_]+", lambda m: "" if ohne_weckwort(m[0] + " x", weckwoerter) is not None else m[0], text)


SCHLIESSEN = re.compile(r"^(?:schliess|schliesse|schließ|schließe|beende|mach)\s+(?:bitte\s+|mal\s+)*(?:den\s+|die\s+|das\s+)?(.+?)(?:\s+zu)?(?:\s+bitte)?$")
OEFFNEN = re.compile(r"^(?:öffne|öffnen|starte|starten|mach|open)\s+(?:mir\s+|mal\s+|bitte\s+)*(?:den\s+|die\s+|das\s+)?(.+?)(?:\s+auf)?(?:\s+bitte)?$")
# "Schwarm: <auftrag>" oder "Schick deine Helfer los: <auftrag>". Auf dem rohen Text, damit Adressen und Wörter wie
# "halt" im Auftrag bleiben; der Doppelpunkt darf fehlen (Spracherkennung).
SCHWARM = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:schwarm|(?:schick|schicke|schickt|schicken\s+sie)\s+"
                     r"(?:deine|die|ihre|alle|mal\s+die|mal\s+deine)\s+helfer\s+los)\b\s*(?P<trenner>[:,.!;]+|und\b)?\s*(?P<auftrag>.*)$", re.I | re.S)
# Ohne Satzzeichen danach ist "Schwarm von Vögeln ..." gemeint, kein Auftrag an die Helfer
KEIN_SCHWARM = re.compile(r"^(?:von|vom|aus|der|die|das|den|dem|im|in|mit|bei|über|ueber|ist|sind|war)\b", re.I)
SCHWARM_ZU = {"schwarm zu", "schwarm schliessen", "schwarm schließen", "helfer schliessen", "helfer schließen", "helfer zu",
              "schliess die helfer", "schliesse die helfer", "schließ die helfer", "schließe die helfer", "mach die helfer zu",
              "helferfenster zu", "helferfenster schliessen", "helferfenster schließen", "schliess die helferfenster",
              "schliesse die helferfenster", "mach die helferfenster zu", "schwarm beenden", "schwarm aus", "schwarm weg"}
# "Schwarm übers Abo", "Schwarm über die API", "Schwarm mit Gemini", "Schwarm mit Antigravity": nur der ganze Satz, vor SCHWARM
SCHWARM_WEG = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:schwarm|schwärme|helfer|der\s+schwarm|die\s+helfer)\s+(?:ab\s+jetzt\s+)?"
                         r"(?:über|ueber|übers|uebers|mit|auf|per)\s+(?:das\s+|die\s+|dem\s+|der\s+)?"
                         r"(abo|abonnement|obo|api|guthaben|gemini|antigravity|anti\s+gravity|agy)(?:\s+laufen|\s+lassen|\s+schalten)?$")
SCHWARM_ZU_WORT = {"zu", "schliessen", "schließen", "beenden", "aus", "weg", "zumachen"}  # "Schwarm, zu" ist kein Auftrag
# "Schwarm mit Haiku" / "Helfer auf Opus" / "Nimm Sonnet für den Schwarm": womit die Helfer denken,
# gemerkt in [schwarm] modell. Nur ganze Sätze, vor SCHWARM und MODELL ("Nimm Haiku für den Schwarm" stellt nie das Hauptmodell um).
_HELFER = r"(?:der\s+|die\s+|den\s+)?(?:schwarm|schwärme|helfer)"
SCHWARM_MODELL = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?" + _HELFER + r"\s+(?:ab\s+jetzt\s+|bitte\s+|jetzt\s+)*(?:mit|auf|per|über|ueber)\s+"
    r"(?:dem\s+|den\s+)?(haiku|sonnet|opus)(?:\s+(?:laufen|lassen|schalten|denken|arbeiten|umstellen|umschalten))*$"
    r"|^(?:nimm|nehmen\s+sie|benutze|verwende|stell|stelle|schalte?)\s+(?:bitte\s+)?(?:auf\s+)?(haiku|sonnet|opus)\s+(?:für|fuer)\s+"
    + _HELFER + r"$|^(?:stell|stelle|schalte?)\s+(?:bitte\s+)?" + _HELFER + r"\s+(?:auf|zu)\s+(haiku|sonnet|opus)(?:\s+um)?$")
# "Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus": Fenster mit allgemeinen Zahlwörtern im Titel
# (Payment, Checkout, Bezahlen ...) sperren oder nicht; gemerkt in [pfoertner] zahlwoerter. Banken, Zahlungsdienste und Felder
# für Karten, Konten und Passwörter bleiben immer gesperrt. Nur ganze Sätze; Hörfehler "Zahlwort", "Zahl Wörter".
_ZW = r"(?:die\s+)?zahl\s?w(?:ö|oe|o)rt(?:er|e)?\s?sperre"
ZAHLWOERTER_AN = re.compile(r"^" + _ZW + r"\s+(?:an|ein|einschalten|anschalten)$|^(?:schalte?|mach)\s+" + _ZW + r"\s+(?:an|ein)$|"
                            r"^zahl\s?w(?:ö|oe|o)rter\s+(?:wieder\s+)?sperren$|^sperre?\s+(?:wieder\s+)?(?:die\s+)?kassen(?:\s+und\s+rechnungen)?$|^kassen\s+und\s+rechnungen\s+(?:wieder\s+)?sperren$")  # so heisst der Schalter im Fenster
ZAHLWOERTER_AUS = re.compile(r"^" + _ZW + r"\s+(?:aus|ausschalten|weg)$|^(?:schalte?|mach)\s+" + _ZW + r"\s+aus$|"
                             r"^zahl\s?w(?:ö|oe|o)rter\s+(?:freigeben|frei|nicht\s+(?:mehr\s+)?sperren)$")
# "Karten nur bei Wichtigem" / "Karten immer", gemerkt in [freigabe] karten. Für einen einzelnen Auftrag genügt "Hör auf zu fragen"
# (machselber.frag_nicht_mehr); das hier gilt, bis er es wieder umstellt, und braucht darum die Taste, einen Klick oder die Tastatur.
_WICHTIG = r"(?:bei\s+(?:den\s+)?(?:wichtig(?:em|es|en)?(?:\s+(?:sachen|dingen))?)|wenn\s+(?:es|s|etwas|was)\s+(?:wirklich\s+)?wichtig\s+ist|wenn\s+s\s+wichtig\s+ist)"
_WICHTIG_EN = r"(?:(?:for|about|on|with)\s+(?:the\s+)?important\s+(?:things|stuff|ones)|(?:when|if)\s+(?:it\s?s|it\s+is|something\s+is)\s+(?:really\s+)?important|when\s+it\s+(?:really\s+)?matters)"
_AB_JETZT = r"(?:(?:ab\s+jetzt|ab\s+sofort|künftig|in\s+zukunft|bitte|nur|noch|mir|mich|die|from\s+now\s+on|please|me)\s+)*"
KARTEN_WICHTIG = re.compile(rf"^(?=.*\b(?:karten?|frage?n?)\b){_AB_JETZT}(?:(?:zeige?|mach|bring|frage?)\s+)?{_AB_JETZT}(?:karten?\s+)?(?:(?:ab\s+jetzt|künftig|noch)\s+)*nur\s+(?:noch\s+)?(?:karten\s+)?{_WICHTIG}(?:\s+(?:fragen|zeigen|karten(?:\s+zeigen)?))?$|"
                            rf"^keine\s+karten\s+mehr(?:\s+(?:ausser|nur)\s+(?:noch\s+)?{_WICHTIG})?$|^frage?\s+(?:mich\s+)?nie\s+(?:mehr|wieder)$|"
                            rf"^{_AB_JETZT}(?:only\s+(?:show\s+(?:me\s+)?cards|ask(?:\s+me)?)|(?:show\s+(?:me\s+)?)?cards\s+only|ask(?:\s+me)?\s+only)\s+{_WICHTIG_EN}$|^no\s+more\s+cards$|^never\s+ask\s+(?:me\s+)?again$")
KARTEN_IMMER = re.compile(r"^(?:(?:zeige?|mach)\s+)?(?:mir\s+)?(?:die\s+)?karten\s+(?:wieder\s+)?immer(?:\s+(?:zeigen|an))?$|^zeige?\s+(?:mir\s+)?wieder\s+(?:alle|immer(?:\s+die)?|jedes\s+mal)\s+(?:die\s+)?karten?$|"
                          r"^frage?\s+(?:mich\s+)?(?:ab\s+jetzt\s+|bitte\s+)*wieder\s+(?:immer|bei\s+allem|jedes\s+mal)$|^(?:always\s+show\s+(?:me\s+)?(?:the\s+)?cards|cards\s+(?:every\s+time|always)|show\s+(?:me\s+)?(?:all\s+(?:the\s+)?|every\s+)cards?\s+again|ask\s+(?:me\s+)?(?:about\s+everything|every\s+time)\s+again)$")
# Zuhören ohne Weckwort: "Hör immer zu" / "Nur noch auf Morph". Nur ganze, kurze Sätze.
OHR_IMMER = re.compile(r"^(?:ab\s+)*(?:hör|höre|hoer|hören\s+sie)\s+(?:ab\s+)?(?:mir\s+)?(?:immer|dauernd|ständig|die\s+ganze\s+zeit|"
                       r"ohne\s+(?:morph|weckwort|das\s+weckwort))\s+zu$|^(?:immer|dauernd|ständig)\s+zuhören(?:\s+an)?$|"
                       r"^dauerzuhören\s+(?:an|ein)$|^(?:zuhören\s+)?ohne\s+(?:morph|weckwort)(?:\s+zuhören)?$")
# "Hör frei zu": Er versteht aus dem Zusammenhang, wann er gemeint ist (gemeint.py)
OHR_FREI = re.compile(r"^(?:ab\s+)*(?:hör|höre|hoer|hören\s+sie)\s+(?:ab\s+)?(?:mir\s+)?frei\s+zu$|^(?:freies|frei)\s+zuhören(?:\s+(?:an|ein))?$|^(?:freies|frei)\s+reden\s+(?:an|ein)$|^listen\s+freely$|^free\s+listening(?:\s+on)?$")
OHR_FREI_AUS = re.compile(r"^(?:freies|frei)\s+(?:zuhören|reden)\s+aus$|^(?:hör|höre|hoer)\s+nicht\s+mehr\s+frei\s+zu$|^free\s+listening\s+off$|^stop\s+listening\s+freely$")
OHR_WECKWORT = re.compile(r"^(?:(?:hör|höre|hoer|hören\s+sie)\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:(?:auf|mit)\s+)?(?:morph|das\s+weckwort|weckwort)"
                        r"(?:\s+hören)?$|^dauerzuhören\s+aus$|^(?:hör|höre)\s+nicht\s+mehr\s+(?:immer|dauernd|ständig)\s+zu$|"
                        r"^nicht\s+mehr\s+(?:immer|dauernd|ständig)\s+zuhören$|^(?:wieder\s+)?mit\s+weckwort$|"
                        r"^(?:hör|höre|hören\s+sie)\s+(?:ab\s+)?wieder\s+auf\s+(?:morph|das\s+weckwort|weckwort)$|^(?:hör|höre|hören\s+sie)\s+(?:ab\s+)?(?:(?:nur|noch|wieder)\s+)*auf\s+(?:deinen|ihren)\s+namen$")  # nie "Hör auf Morph": Das heisst Schluss
_TASTE = r"(?:die|der|meine|meiner)\s+(?:sprech\s?)?taste"
OHR_TASTE = re.compile(rf"^(?:ab\s+)?(?:(?:hör|höre|hoer|hören\s+sie)\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:auf|mit)\s+{_TASTE}(?:\s+(?:hören|zuhören|zu))?$|"
                       rf"^(?:ab\s+)?(?:hör|höre|hoer|hören\s+sie)\s+(?:mir\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:dann\s+)?zu\s+(?:wenn|solange)\s+ich\s+(?:auf\s+)?{_TASTE}\s+(?:drücke|halte|gedrückt\s+halte)$|"
                       r"^(?:only\s+listen|listen\s+only)\s+(?:to|for|with)\s+(?:the|my)\s+(?:push\s+to\s+talk\s+)?key$|^(?:only\s+listen|listen\s+only)\s+(?:when|while|if)\s+i(?:\s+m)?\s+(?:hold|holding|press|pressing)\s+(?:down\s+)?(?:the|my)\s+(?:push\s+to\s+talk\s+)?key$|^push\s+to\s+talk\s+only$")
# Das zweite Konto ("Nimm das zweite Konto", "Zweitkonto"); der Wert für [gehirn] konto ist konfig.ZWEITKONTO
KONTO_VORSILBE = r"privat|zweit"  # "Privatkonto", "Zweitkonto" als ein Wort
ZWEIT_WORT = r"zweit\w*|second"
# "Beende dich" / "Shut yourself down": Er fragt "Nur mich, oder alles?" (beenden_antwort); "Alles beenden" schliesst ohne Rückfrage auch die App
#. Nur ganze Sätze, nie für Claude: Das Modell kann den Dirigenten nicht selbst ausschalten.
_WECK_VORN = r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|dirigent)\s+)?"
# "Stoppuhr an" / "Stoppuhr aus": links am Bildschirmrand die Zeit vom Satzende bis
# zur ersten Aktion. Nur ganze Sätze. Hörfehler "Stopuhr", "Stop-Uhr", "Stoppuhren".
_UHR = r"(?:die\s+)?stop{1,2}\s?uhr(?:en)?"
STOPPUHR_AN = re.compile(r"^" + _UHR + r"\s+(?:an|ein|einschalten|anschalten|starten|zeigen|anzeigen)$|"
                         r"^(?:starte|start|zeig|zeige|zeigen\s+sie|mach|schalte?)\s+(?:mir\s+)?" + _UHR + r"(?:\s+(?:an|ein))?$")
STOPPUHR_AUS = re.compile(r"^" + _UHR + r"\s+(?:aus|ausschalten|weg|beenden|verstecken|zu)$|"
                          r"^(?:versteck|verstecke|schliess|schliesse|schließ|schließe|beende|mach|schalte?)\s+" + _UHR + r"(?:\s+(?:weg|zu|aus))?$")
# "Videomodus an" / "Videomodus aus": Die Figur ist dann in Bildschirmaufnahmen (OBS) zu sehen,
# nie auf Claudes Bildern (dirigent/videomodus.py). Nur ganze Sätze; "Video-Modus", "Filmmodus", "Aufnahmemodus" gelten auch.
_VIDEO = r"(?:den\s+)?(?:video|film|aufnahme)\s?modus"
VIDEOMODUS_AN = re.compile(r"^" + _VIDEO + r"\s+(?:an|ein|einschalten|anschalten|starten)$|"
                           r"^(?:starte|start|mach|schalte?)\s+(?:mir\s+)?" + _VIDEO + r"(?:\s+(?:an|ein))?$")
VIDEOMODUS_AUS = re.compile(r"^" + _VIDEO + r"\s+(?:aus|ausschalten|beenden|weg)$|"
                            r"^(?:beende|mach|schalte?)\s+" + _VIDEO + r"\s+(?:aus|weg)$|^beende\s+" + _VIDEO + r"$")
# Hörfehler und Sprachmix (Probelauf 21.12. 15:20: "Stoppuch an", "Stopp Buch aus" und "Video Modus on" gingen an Claude,
# der dann die Uhr-App von Windows bediente): ganze kurze Sätze "<Stoppuhr|Videomodus> <an|aus>", Deutsch und Englisch gemischt,
# auch mit Weckwort davor. Ohne "uhr/watch/buch ..." bzw. "modus/mode" ist es nie dieser Befehl ("Video an", "Stopp aus").
_UHR_TOL = r"stop{1,2}\s?(?:uhr|uhren|ur|uh|uch|buch|watch|watches|wach|watsch|wotch)"
_VIDEO_TOL = r"(?:video|vidio|wideo|film|aufnahme|recording)\s?(?:modus|mode|modi|mod|mood|motus|modos|modul|moden)"
TOLERANT = re.compile(r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|morph|dirigent)\s+)?(?:bitte\s+|please\s+)?"
                      r"(?:(?:schalte?|mach|turn|switch)\s+)?(?:die\s+|den\s+|the\s+)?(?:(?P<uhr>" + _UHR_TOL + r")|(?P<video>"
                      + _VIDEO_TOL + r"))\s+(?:(?P<an>an|ein|on|einschalten|anschalten|start|starten)|"
                      r"(?P<aus>aus|off|ausschalten|beenden|stop|weg))(?:\s+bitte|\s+please)?$")
NIE_STOPP_DANACH = {"buch", "uch", "ur", "wach", "watsch", "wotch"}  # "Stopp Buch aus" ist die Stoppuhr, kein Notstopp


def tolerant(t: str, text: str = "") -> Befehl | None:
    """Stoppuhr und Videomodus mit Hörfehlern und Sprachmix (t: norm(text)); None, wenn es nicht so ein Satz ist."""
    m = TOLERANT.match(t)
    if not m:
        return None
    return Befehl("stoppuhr" if m["uhr"] else "videomodus", text or t, ("an" if m["an"] else "aus",))


# "Arbeite auf dem linken Bildschirm" / "Work on the left screen": [augen] bildschirm. Nur ganze
# Sätze. "Arbeite auf jedem Bildschirm" / "Folge der Maus" stellt zurück auf den Bildschirm unter der Maus (Vorgabe).
_LAGE = r"(?:linken|rechten|oberen|unteren|mittleren)(?:\s+(?:linken|rechten|oberen|unteren))?"
_ECKE = r"(?:links|rechts|oben|unten)(?:\s+(?:links|rechts|oben|unten))?"
_ARBEITE = r"^(?:arbeite|arbeit|arbeiten\s+sie|bleib|bleibe|bleiben\s+sie)\s+(?:ab\s+jetzt\s+|bitte\s+|nur\s+(?:noch\s+)?|jetzt\s+|immer\s+)*"
ARBEITSSCHIRM = re.compile(_ARBEITE + rf"(?:auf|am)\s+(?:dem\s+)?(?:(?P<wo>{_LAGE}|haupt)\s?(?:bildschirm|monitor)|(?:bildschirm|monitor)\s+(?P<ecke>{_ECKE}))(?:\s+bitte)?$|"
                           + _ARBEITE + r"(?:auf|an)\s+(?P<alle>allen|jedem)\s+(?:bildschirmen|bildschirm|monitoren|monitor)$|"
                           r"^(?P<maus>folge|folg)\s+(?:wieder\s+)?der\s+maus$")
ARBEITSSCHIRM_EN = re.compile(r"^(?:work|stay)\s+(?:only\s+|from\s+now\s+on\s+)*(?:on|at)\s+(?:the\s+)?(?P<wo>(?:(?:top|bottom|upper|lower)\s+)?(?:left|right)|top|bottom|upper|lower|middle|center|main|primary)\s+"
                              r"(?:screen|monitor|display)(?:\s+(?:from\s+now\s+on|now|please))?$|"
                              r"^work\s+on\s+(?P<alle>all|every|any)\s+(?:screens?|monitors?|displays?)$|^(?P<maus>follow)\s+the\s+mouse(?:\s+again)?$")

def arbeitsschirm(t: str, text: str = "") -> Befehl | None:
    """Fester Befehl Arbeitsbildschirm (t: norm(text)): teile ("links"), ("oben"), ("rechts unten"), ("haupt") oder ("maus")."""
    m = ARBEITSSCHIRM.match(t) or ARBEITSSCHIRM_EN.match(t)
    if not m:
        return None
    wo = m["wo"] or m.groupdict().get("ecke") or ""
    return Befehl("arbeitsschirm", text or t, (schirmwort(wo) if wo else "maus",))


def schirmwort(wo: str) -> str:
    """"linken", "top", "rechten unteren", "main": "links", "oben", "rechts unten", "haupt", so steht es in den Einstellungen."""
    return lagename(lageworte(wo)) or "haupt"


BEENDEN_DIRIGENT = re.compile(_WECK_VORN + r"(?:beende\s+dich(?:\s+selbst)?|beenden\s+sie\s+sich|dirigent\s+beenden|"
                              r"beende\s+(?:den\s+)?dirigenten?|(?:morph|morf)\s+beenden|dirigent\s+beende\s+dich|(?:bitte\s+)?(?:(?:schalte?|mach|mache)\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal|ganz)\s+)*(?:aus|ab)|fahre?\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal)\s+)*(?:runter|herunter)|"
                              r"(?:kannst|könntest)\s+du\s+dich\s+(?:(?:selbst|selber|bitte|jetzt|mal)\s+)*(?:beenden|ausschalten|abschalten|ausmachen|herunterfahren|runterfahren)|beende\s+dich\s+(?:selber|jetzt|bitte)))$")
BEENDEN_ALLES = re.compile(_WECK_VORN + r"(?:alles\s+beenden|beende\s+alles|alles\s+ausschalten|schalte?\s+alles\s+aus)$")


def beenden(text: str) -> str | None:
    """'alles', 'dirigent' oder None. Auf dem ganzen Satz, auch mit "Morph" oder "Dirigent" davor."""
    t = norm(text)
    if BEENDEN_ALLES.match(t) or BEENDEN_ALLES_EN.match(t):
        return "alles"
    if BEENDEN_DIRIGENT.match(t) or BEENDEN_DIRIGENT_EN.match(t):
        return "dirigent"
    return None


# Die Antwort auf "Nur mich, oder alles?". Verstanden wird sie nur, wenn der ganze Satz daraus besteht: "Öffne alles in Word" ist ein neuer Auftrag
_BEENDE_NICHT_NUR = re.compile(r"\b(?:nicht|not)\s+(?:nur|bloss|just|only)\s+(?:dich|mich|du|you|yourself|me)\b")
_BEENDE_NICHT_ALLES = re.compile(r"\b(?:(?:aber\s+)?nicht\s+(?:alles|die\s+app|beides)|not\s+(?:everything|all(?:\s+of\s+it)?|the\s+app|both))\b")
_BEENDE_ALLES = re.compile(r"\b(?:alles(?:\s+zusammen)?|beides|beide|das\s+ganze|(?:auch\s+)?(?:die|deine|the)\s+(?:ganze\s+|whole\s+|entire\s+)?(?:app|programm|program|thing)(?:\s+(?:auch|too|as\s+well|mit))?|komplett|ganz|vollständig|everything|both(?:\s+of\s+(?:them|you))?|"
                           r"all(?:\s+of\s+(?:it|them|you))?|the\s+lot|completely|entirely|(?:das|the)\s+(?:zweite|second)(?:\s+one)?|zweiteres|letzteres|the\s+latter)\b")
_BEENDE_IHN = re.compile(r"\b(?:(?:nur|bloss|einfach|just|only)\s+)?(?:dich(?:\s+(?:selbst|selber|allein|alleine))?|du(?:\s+(?:selbst|allein))?|mich|yourself|you(?:\s+(?:alone|only))?|me|morph|(?:sie|sich)(?:\s+(?:selbst|selber|allein|alleine))?|den\s+(?:assistenten|helfer)|die\s+figur|the\s+(?:assistant|figure|helper))\b(?:\s+(?:only|nur|allein))?|"
                         r"\b(?:nur|just|only)\s+(?:das|that|eins|eines|one)\b|\b(?:das|the)\s+(?:erste|first)(?:\s+one)?\b|\bersteres\b|\bthe\s+former\b")
_BEENDE_NICHTS = re.compile(r"\b(?:gar\s+nichts|nichts(?:\s+davon)?|kein(?:e?s)?(?:\s+von\s+beiden)?|weder\s+noch|doch\s+nicht|lieber\s+nicht|nothing(?:\s+at\s+all)?|neither(?:\s+of\s+them)?|none(?:\s+of\s+(?:it|them))?|never\s?mind|cancel|abbrechen|vergiss\s+(?:es|das)|forget\s+(?:it|that)|"
                            r"lass(?:\s+(?:es|das))?(?:\s+(?:sein|gut\s+sein))?|leave\s+it|bleib(?:\s+(?:an|da|hier|so))?|stay(?:\s+(?:on|here))?|(?:bitte\s+)?nicht|don\s?t|do\s+not|nein|nee|nö|nope|no|egal\s+lass)\b")
_BEENDE_FUELL = frozenset("ja jo jep jawohl yes yeah yep sure ok okay gut klar genau also dann mal bitte danke halt einfach jetzt please thanks thank now just then well hm na äh oh und and mach mache beende beenden schliess schliesse schliessen schalte schalt ausschalten "
                          "ausmachen machen fahren zumachen zu aus ab runter herunter fahr quit exit close shut turn switch off down it es das that kill end stop i mean meine ich want will wollte only nur egal whatever do so selbst".split())


def beenden_antwort(text: str, weckwoerter=()) -> str:
    """Was er auf "Nur mich, oder alles?" sagt: "dirigent" (nur ihn), "alles", "nichts" oder "" (keine Antwort darauf). Ein blosses "Ja" meint, was er zuerst sagte: nur ihn. Hört er sein eigenes
    "Nur mich, oder alles?", steht beides darin, und es heisst nichts. weckwoerter: "Nur Morph" ist auch nur er."""
    heisst = {norm(w) for w in weckwoerter if norm(w)}
    heisst |= WECK_VARIANTEN if "morph" in heisst else set()
    t = norm(text)
    for w in heisst:
        t = re.sub(rf"\b{re.escape(w)}\b", "dich", t)
    t = re.sub(r"\b(beenden|machen|schalten|schliessen|fahren)\s+sie\b", r"\1", t)  # "Beenden Sie alles": Hier ist "Sie" keine Wahl
    if len(t.split()) > 9 or not t or re.search(r"\balles\s+(?:klar|gut|okay|ok|super|bestens)\b|\ball\s+(?:right|good|clear|fine)\b", t):  # "Alles klar" ist keine Wahl
        return ""
    rest, alles = _BEENDE_NICHT_NUR.subn(" ", t)
    rest, ihn = _BEENDE_NICHT_ALLES.subn(" ", rest)
    rest, n = _BEENDE_ALLES.subn(" ", rest)
    alles += n
    rest, n = _BEENDE_IHN.subn(" ", rest)
    ihn += n
    rest, nichts = _BEENDE_NICHTS.subn(" ", rest)
    if any(w not in _BEENDE_FUELL for w in rest.split()) or alles and ihn:
        return ""
    return "alles" if alles else "dirigent" if ihn else "nichts" if nichts else "dirigent" if ja_zum_angebot(text) or t in ("egal", "whatever") else ""


# Was Whisper aus Stille oder Rauschen erfindet: im Modus "immer" nie ein Auftrag
HALLUZINATION = re.compile(r"untertitel (?:im auftrag|der amara|von |by )|amara\.org|^(?:copyright|©)|vielen dank f(?:ü|ue)rs zuschauen|"
                           r"danke f(?:ü|ue)rs zuschauen|^bis zum nächsten mal|(?:den |meinen |unseren )kanal\w* (?:zu )?abonnier|"
                           r"thank you for watching|^(?:vielen )?dank(?:e)?(?: schön)?$|^tschüss$", re.I)


# Englisch: Whisper erfindet bei Stille gern "Thank you." oder "You"
HALLUZINATION_EN = re.compile(r"^(?:thank you|thank you so much|thanks|you|bye|bye bye)$|thanks for watching|subtitles by|"
                              r"please subscribe|like and subscribe|transcribed by|see you (?:next time|in the next video)", re.I)


def halluzination(text: str) -> bool:
    return bool(HALLUZINATION.search(norm(text)) or HALLUZINATION.search(text.strip().lower()) or HALLUZINATION_EN.search(norm(text)))


# "Ordne die Chrome-Fenster nebeneinander", "Kachle alle Fenster auf dem linken Bildschirm", "Ordne die Helfer an"
ORDNEN_VERB = re.compile(r"^(?:ordne|ordnen|kachle|kachel|kacheln|verteil|verteile|leg|lege|stell|stelle)\b\s*")
ORDNEN_SCHIRM = re.compile(r"\s*\b(?:auf|am)\s+(?:dem\s+|den\s+)?(" + _LAGE + r"|ersten|zweiten|diesen|diesem|anderen|hauptbildschirm|"
                           r"haupt)\s*(?:bildschirm|monitor)?\b")
ORDNEN_ART = (("nebeneinander", "nebeneinander"), ("untereinander", "untereinander"), ("übereinander", "untereinander"),
              ("drittel", "drittel"), ("drei spalten", "drittel"), ("raster", "raster"), ("gekachelt", "raster"))
HELFER_WOERTER = {"helfer", "helferfenster", "schwarm", "schwarmfenster", "helfer fenster", "schwarm fenster"}


def ordnen(t: str, kennt_ziel) -> Befehl | None:
    """Fester Befehl "ordnen": teile = (Anordnung, Bildschirmwort, Namen...). Keine Namen: alle Fenster; ("helfer",): die
    Fenster des Schwarms. Nur, wenn von Fenstern oder einer Anordnung die Rede ist (sonst: "Leg eine Datei an")."""
    m = ORDNEN_VERB.match(t)
    if not m:
        return None
    rest = t[m.end():]
    schirm = ""
    if (ms := ORDNEN_SCHIRM.search(rest)):
        schirm, rest = ms[1], (rest[:ms.start()] + " " + rest[ms.end():])
    art = next((a for wort, a in ORDNEN_ART if wort in rest), "")
    for wort, _ in ORDNEN_ART:
        rest = rest.replace(wort, " ")
    rest = re.sub(r"\b(?:im|in|als|einem|an|auf|bitte|mir|mal)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    worte = rest.split()
    if not (art or schirm or any(w.endswith(("fenster", "helfer")) or w in ("schwarm", "browser") for w in worte)):
        return None
    if not art and not m[0].startswith(("ordne", "ordnen", "kachel", "kachle", "verteil")):
        return None  # "leg" und "stell" nur mit einer Anordnung
    rest = re.sub(r"^(?:die|alle|meine|den|das)\s+", "", rest)
    rest = re.sub(r"\s*(?:fenster|browserfenster|browser)$", "", rest).strip()
    if rest in HELFER_WOERTER or rest.removesuffix("fenster").strip() in HELFER_WOERTER:
        return Befehl("ordnen", t, (art or "raster", schirm, "helfer"))
    if rest in ("", "alle", "die", "alles", "offenen", "die offenen", "alle offenen"):
        return Befehl("ordnen", t, (art or "raster", schirm))
    namen = [n.strip() for n in re.split(r"\s*(?:,|\bund\b)\s*", rest) if n.strip()]
    namen = [re.sub(r"^(?:die|den|das)\s+", "", n).removesuffix(" fenster").strip() for n in namen]
    if not namen or len(namen) > 6 or not all(kennt_ziel(n) for n in namen):
        return None
    return Befehl("ordnen", t, (art or "raster", schirm, *namen))


LINKS_RECHTS = re.compile(r"^(?:(?:mach|stell|stelle|leg|lege|pack|schieb|tu|setz)\s+)?(.+?)\s+(?:nach\s+)?links\s+(?:und\s+)?(.+?)\s+(?:nach\s+)?rechts$")


@dataclass(frozen=True)
class Befehl:
    art: str  # stopp, beenden (teile: "dirigent" oder "alles"), weiter, schlaf, wischen, vorlesen, kosten, weg, modell, schnell, denken, schliessen, oeffnen, anordnen,
    #           ohr (teile: "immer", "frei", "morph" oder "taste"), ordnen (teile: Anordnung, Bildschirm, Namen...), schwarm (teile: Auftrag im
    #           Wortlaut), schwarm_zu, schwarm_weg (teile: api, abo, gemini oder agy), schwarm_modell (teile: haiku, sonnet
    #           oder opus), zahlwoerter (teile: "an" oder "aus"), karten (teile: "immer" oder "wichtig"),
    #           stoppuhr (teile: "an" oder "aus"), videomodus (teile: "an" oder "aus"), sprache (teile: "de" oder "en"),
    #           aussehen (teile: "dunkel", "hell" oder "klassisch"), groesse (teile: siehe groesse), sofort (teile: siehe sofort.befehl),
    #           arbeitsschirm (teile: "links", "oben", "rechts unten", "haupt" oder "maus"), abseits (teile: "weg", "her" oder welcher Bildschirm), kontingent, chat (teile: siehe chat_befehl), frei, leer
    text: str = ""
    teile: tuple[str, ...] = field(default=())


def norm(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


_AEH = re.compile(r"(?:^|(?<=[\s,.!?…]))(?:ä+h+m?|ö+h+m+|e+hm+|h+m+|uh+m?(?![\s-]*huh)|erm)(?![\w-])[\s,.…]*|^um,\s+", re.I)


def ohne_aeh(text: str) -> str:
    """"Ähm, wie spät ist es?" heisst "Wie spät ist es?": Kein fester Satz soll an einem Füllaut scheitern, und kein "Ähm, ja" an einer Karte als Wunsch gelten. Besteht
    der Satz nur daraus, bleibt er, wie er ist."""
    kurz = _AEH.sub("", text).strip()
    return kurz if re.search(r"\w", kurz) else text


def stopp_am_anfang(text: str) -> bool:
    """Für das Mitgeschriebene (Notstopp vor dem Satzende): nur "Stopp" oder ein Satz, der mit "Stopp" beginnt. "Halt" und
    "Hör auf" nur als ganzer Satz ("Halt das Fenster fest", "Hör auf Morph" sind keine Stopps)."""
    t = norm(text)
    w = t.split()
    nie = ("uhr", "watch", "stopwatch", "video", "film", "recording")  # nie "Stop-Uhr", "Stop watch", "Stop the video mode"
    if TOLERANT.match(t) or (len(w) > 1 and w[1] in NIE_STOPP_DANACH):  # "Stopp Buch aus", auch als Teilstück "Stopp Buch"
        return False
    return bool(t) and (t in STOPP or (w[0] in ("stopp", "stop") and not any(x.startswith(nie) for x in w[1:4])))


# So ruft man, wenn etwas schiefläuft: "Nein, stopp!", "Oh nein, stopp", "Warte mal, stopp", "Okay stopp, das ist der falsche Chat"
_VOR_STOPP = frozenset("nein ne nee nö oh ach ey hey he hallo äh moment warte wart mal bitte jetzt sofort okay ok gut ja doch aber halt ich sage sagte sag "
                       "no nope wait please now just i said say scheisse scheiss shit fuck verdammt mist morph morph dirigent "
                       # so redet er mit ihm (dieselben wie in machselber._FLUCH): "Digga stopp", "Oh Gott, stopp", "Einfach stopp"
                       "alter alte bro brudi bruder digga digger diggah dude mate buddy junge man mann mensch kumpel boah whoa woah wow gott god eh och komm einfach fucking verdammte".split())
_STOPP_VERHOERT = {"stoppt": "stopp", "stoppe": "stopp", "stoppen": "stopp", "stops": "stop"}
_HALT_FALSCH = re.compile(r"^halt\s+(?:falsch\w*|nicht\b|nein\b|das\s+ist\s+(?:falsch\w*|der\s+falsche|die\s+falsche|das\s+falsche))")


# "Hör auf zu klicken", "Hör jetzt sofort auf", "Hör auf mit dem Scheiss". Nie "Hör auf mich" und "Hör auf Lea": Das heisst zuhören. Und nie, was nur seinem Reden oder Fragen gilt: Dafür hält er nicht an
_AUFHOEREN = re.compile(r"^höre?\s+(?:(?:jetzt|sofort|bitte|mal|doch|endlich|verdammt|einfach)\s+)*auf(?:\s+(?:jetzt|sofort|bitte|endlich|damit)\b|\s+(?:mit\s+(?!(?:de[mnr]|diese\w*|deine\w*)$)\w|zu\s+\w{4})|$)")
_NUR_DAS_REDEN = re.compile(r"\b(?:\w*frag\w*|\w*rede[nt]?|gerede|sprechen|labern|gelaber|quatschen|bestätig\w*)\b")
_NICHT_SENDEN = re.compile(r"^(?:(?:nein|halt|stopp|morph|no|bitte|please|noch)\s+)*(?:nicht\s+(?:ab)?(?:schicken|senden)|(?:schick|sende?)(?:\s+(?:es|das|sie))?\s+(?:noch\s+)?nicht(?:\s+ab)?|(?:don\s?t|do\s+not)\s+send(?:\s+(?:it|that|this))?)(?:\s+(?:bitte|please|yet))?$")


def nicht_senden(text: str) -> bool:
    """"Nicht abschicken!", mitten in der Arbeit gerufen: Er hält an. Als Zuruf erführe es Claude erst nach dem Handgriff, der gerade läuft, und der schickt vielleicht ab."""
    return bool(_NICHT_SENDEN.match(norm(text)))


def stopp_gemeint(text: str) -> bool:
    """Will er, dass Morph aufhört, während der gerade arbeitet oder redet? Wie stopp_am_anfang, nur darf davor stehen, was einem da so herausrutscht.
    Lieber einmal zu viel angehalten als einmal zu wenig. "Stop asking" heisst das Gegenteil (machselber.frag_nicht_mehr)."""
    if frag_nicht_mehr(text):
        return False
    w = [_STOPP_VERHOERT.get(x, x) for x in norm(text).replace("ß", "ss").split()]
    if _HALT_FALSCH.match(" ".join(w)):
        return True
    for i in range(min(len(w), 6)):
        if stopp_am_anfang(rest := " ".join(w[i:])) or _AUFHOEREN.match(rest) and not _NUR_DAS_REDEN.search(rest):
            return True
        if w[i] not in _VOR_STOPP:
            return False
    return False


# Dahinter kommt nichts Neues: "Stopp das Interview", "Stopp die Bewegung", "Stopp, du Idiot"
_WAS_LAEUFT = re.compile(r"^(?:mit\s+)?(?:(?:das|dem|die|der|den|dein\w*|diese\w*|the|this|that|your)\s+)?(?:interview|gespräch|abfragen|abfragerei|üben|übung|reden|gerede|erklären|erklärung|erklärerei|bewegung|animation|modell|drehen|arbeit|auftrag|quatsch|mist|"
                         r"unsinn|scheiss|explanation|motion|model|talking|task|nonsense)$|^(?:du\s+)?(?:idiot|depp|trottel|dummkopf|esel)$|^(?:ist\s+)?(?:schluss|genug|ruhe)(?:\s+damit)?$|^reicht\s+s$|^enough$")
_AM_RAND = re.compile(r"^(?:(?:und|and|ja|jetzt|sofort|bitte|mal|doch|endlich|einfach|now|please|just|damit)\s+)+|(?:\s+(?:jetzt|sofort|bitte|mal|doch|endlich|danke|wieder|now|please|thanks))+$")


def will_nur_halten(text: str) -> bool:
    """"Nein, stopp", "Stopp, vergiss es", "Stopp, ich mach das selber", "Stopp das Interview": Er will nur, dass Morph aufhört. "Stopp, falsche Sitzung" und "Stopp, nimm die andere"
    verlangen danach noch etwas."""
    worte = list(re.finditer(r"\w+", text))
    stopp = next((m for m in worte[:6] if stopp_gemeint(text[m.start():]) and _STOPP_VERHOERT.get(m[0].lower(), m[0].lower()) not in _VOR_STOPP - {"halt"}), None)
    if stopp is None or not stopp_gemeint(text):
        return False
    rest = text[stopp.end():]
    if stopp[0].lower() in ("hör", "höre", "halt"):  # "Hör auf zu klicken", "Hör jetzt auf mit dem Scheiss": Womit, gehört noch dazu
        rest = re.sub(r"^(?:\s+(?:jetzt|sofort|bitte|mal|doch|endlich|verdammt|einfach))*\s+(?:auf|an)\b(?:\s+damit\b|\s+(?:mit|zu)\s(?:(?!\s+(?:und|and|sondern)\s)[^,.;:!?\n])*)?", "", rest, flags=re.I)
    for teil in re.split(r"[,.;:!?\n]+", rest):
        t = _AM_RAND.sub("", _AM_RAND.sub("", norm(teil)))
        if t and not (t in STOPP or t in VERWERFEN or all(w in _VOR_STOPP or w in ("stopp", "stop") for w in t.split()) or _WAS_LAEUFT.match(t) or _ABSAGE.match(t) or LASSEN.match(t) or STILL.match(t)
                      or DANK.match(t) or nur_gehoert(t) or ich_selber(teil)):
            return False
    return True


def ab_weckwort(text: str, weckwoerter) -> str | None:
    """Ab dem letzten Weckwort irgendwo im Satz ("... und die Hefe Morph, was heisst das" → "Morph, was heisst das"), sonst None. Nur für Aufnahmen, in
    denen er selbst noch zu hören war, als der Nutzer ihn ansprach."""
    teile = text.strip().split()
    i = next((i for i in range(len(teile) - 1, -1, -1) if ohne_weckwort(teile[i], weckwoerter) is not None), None)
    return None if i is None else " ".join(teile[i:])


GRUSS = ("hey", "hej", "he", "ok", "okay", "hallo", "hei", "so", "hi", "hello")  # das darf vor seinem Namen stehen
ANREDE = ("du", "ja", "und", "also")  # das nur, wenn er ihn wirklich anredet: "Du Morph, was steht da?", nicht "Und Morph hat gestern ..."


def ohne_weckwort(text: str, weckwoerter) -> str | None:
    """Der Rest nach dem Weckwort oder None. Duldet Hörfehler ('Javis', 'Jarvice') und 'hey' davor. "Ja, Morph" heisst "Morph, ja"."""
    teile = text.strip().split()
    for i in range(min(2, len(teile))):
        wort, davor = norm(teile[i]), norm(teile[0]) if i else ""
        if i == 1 and davor not in GRUSS + ANREDE:
            break
        n = 1 if "morph" in weckwoerter and wort in WECK_VARIANTEN else namen.ruft([wort, *(norm(x) for x in teile[i + 1:i + 2])], 0, weckwoerter)
        if n and davor in ANREDE and teile[i + n:] and teile[i + n - 1][-1:] not in ",.:;!?":
            return None
        if n:
            return " ".join(teile[i + n:]).lstrip(" ,.:;!?") or ("ja" if davor == "ja" else "")
    return None


# Antworten auf eine Karte in eigenen Worten: nur ganze Sätze, ohne Füllwörter. "Ja" oder "Okay" allein genügt nicht, es braucht ein Wort, das
# handeln heisst ("mach", "schick", "go"), oder ein klares Einverständnis ("passt"). Hörfehler duldet er hier nie, anders als bei "abschicken".
_GUT = r"(?:sieht(?:\s+(?:alles|sehr|gut|super|perfekt|schön|prima|toll|top|ok|okay|richtig))+\s+aus|ja|jawohl|jo|jep|ok|okay|gut|sehr|ist|sieht|alles|klar|perfekt|super|schön|genau|stimmt|richtig|prima|top|toll|in|ordnung|yes|yeah|yep|sure|great|nice|good|fine|right|perfect|looks|correct|alright)"
# "Sehr schick" lobt den Entwurf, es schickt ihn nicht ab
_MACH = r"(?:mach|machs|mach\s+(?:das|es|s)|schick\s+(?:das|es|s|sie)(?:\s+ab)?|schick\s+ab|(?<!sehr )(?<!ist )(?<!sieht )(?<!super )(?<!richtig )(?<!toll )(?<!schön )schick|sende?(?:\s+(?:das|es|sie))?|senden|(?:leg\s+)?los|los\s+geht\s?s|go|go\s+ahead|do\s+it|send\s+(?:it|that)|freigeben)"
JA_MACH = re.compile(rf"^(?:(?:{_GUT}|passt)\s+)+{_MACH}$|^(?:ja\s+)?(?:passt|einverstanden)$|^(?:mach\s+(?:das|es)|leg\s+los|los\s+geht\s?s|freigeben|senden|do\s+it)$")  # nie "los" allein: So klingt auch "lass"
JA_LOESCH = re.compile(r"^(?:ja\s+|ok\s+|okay\s+|yes\s+)*(?:lösch(?:e|en)?(?:\s+(?:das|es|sie|ihn))?|delete(?:\s+(?:it|that|them))?)$")  # nur, wenn die Karte vom Löschen spricht
LOESCHKARTE = re.compile(r"lösch|entfern|papierkorb|delet|remove|trash", re.I)
_FUELL_KARTE = re.compile(r"\b(?:bitte|mal|jetzt|gern|gerne|einfach|also|dann|so|endlich|(?<=mach )schon|please|now)\b")  # nie "halt" und "doch": "doch nicht"
FAST_JA = re.compile(rf"^(?:(?:{_GUT}|mach|weiter|passt|continue)\s*)+$")
_NEIN = r"nein|nee+|ne|nö|nope|no|halt|falsch|wrong|cancel"
NEIN_VORN = re.compile(rf"^(?:{_NEIN})\b|^(?:lass|vergiss)\s+(?:es|das|mal|gut)\b|^(?:weg\s+damit|anders|doch\s+anders|forget\s+it|never\s*mind)\b")
WARTE = re.compile(r"^(?:(?:halt\s+)?(?:warte?|moment|sekunde|augenblick)(?:\s+(?:kurz|mal|noch|schnell|bitte|einen?|moment|sekunde))*|eine?n?\s+(?:moment|augenblick|sekunde)(?:\s+(?:noch|bitte))*|kurz\s+warten|noch\s+nicht|"
                   r"wait(?:\s+(?:a\s+)?(?:moment|second|minute|sec))?|(?:hold|hang)\s+on(?:\s+(?:a\s+|one\s+)?(?:moment|second|minute|sec))?|(?:one|just\s+a)\s+(?:moment|second|sec|minute)|not\s+yet|pause)$")
BREMSE = re.compile(r"\b(?:nein|nee|ne|nicht|nö|niemals|nie|kein\w*|abbruch|brich|hör(?:e)?\s+(?:\w+\s+)?auf|zurück|weg\s+damit|schei(?:ss|ß)e?|mist|shit|fuck|oh\s+gott|oje|oh\s+je|ups|oops|undo|go\s+back|no|not|never|nope|stopp|stop|halt|warte?|moment|falsch\w*|abbrechen|lass\s+(?:es|das|mal)|vergiss\s+es|don\s?t|wait|cancel|hold\s+on)\b")
_NEIN_VORSPANN = re.compile(rf"^(?:(?:{_NEIN}|stopp?|anders|doch|bitte|please|ja|aber|but|lieber|nicht\s+so)\b\s*)+")
# Nach dem Nein kommt nichts, was er anders will: Das ist endgültig, kein Wunsch zum Entwurf
_ABSAGE = re.compile(r"^(?:auf\s+(?:gar\s+)?keinen\s+fall|niemals|nie(?:\s+im\s+leben)?|(?:ganz\s+)?(?:sicher|bestimmt)\s+nicht|(?:blo(?:ss|\u00df)|besser|lieber)\s+nicht|kommt\s+nicht\s+in\s*frage|hör\s+auf(?:\s+damit)?|"
                     r"(?:das\s+(?:mache?|schicke?|erledige)\s+ich|ich\s+(?:mache?|schicke?|erledige)\s+(?:das|es))\s+(?:lieber\s+)?selb(?:st|er)|(?:absolutely|definitely|certainly)\s+not|(?:way\s+)?never(?:\s+ever)?|leave\s+it|"
                     r"i\s?(?:ll|will)\s+do\s+(?:it|that)\s+myself|(?:verwirf|vergiss|forget)\s+(?:about\s+)?(?:es|das|den\s+entwurf|it|that)|brich\s+(?:es\s+|das\s+)?ab|(?:nicht|nichts)\s+(?:ab)?(?:schicken|senden)|"
                     r"i\s+do\s?n\s?t\s+want\s+(?:it|that|this))(?:\s+(?:bitte|danke|please|thanks))?$")
_NUR_NEIN = re.compile(r"^(?:(?:das|es|jetzt|noch|gar|will|möchte|ich|doch|so|schnell|mach|passt|abschicken|senden|send|it|that|do|don|t|not|nicht|ab|schick|now)\b\s*)+$")


def fragt(text: str) -> bool:
    """"Abschicken?", "Passt das?": Wer fragt, hat noch nicht zugestimmt. Ein Fragezeichen irgendwo im Satz genügt."""
    return "?" in text


def freigabe_wort(text: str, karte: str = "") -> str:
    """'ja', 'nein', 'warte' oder ''. Nur ganze, kurze Sätze aus der Liste zählen als Ja, nie ein Wort mitten im Diktat und nie eine Frage.
    Kleine Hörfehler ("ab schicken", "abschicke") werden geduldet; ein "nicht" oder "nein" verwirft immer, auch mit einem Satz dahinter.
    karte: was auf der Karte steht. "Lösch es" ist nur dort ein Ja, wo es ums Löschen geht, sonst meint es den Entwurf."""
    t = norm(text)
    if not fragt(text) and (t in ABSCHICKEN or (LOESCHKARTE.search(karte) and JA_LOESCH.match(t))) or mach_selber(text) == "ja":  # "Mach selber, frag nicht" ist trotz des "nicht" ein Ja
        return "ja"
    if ich_selber(text):  # "Das mach ich selber": kein Wunsch zum Entwurf, er will es selbst tun
        return "nein"
    if WARTE.match(t):
        return "warte"
    if t in VERWERFEN or NEIN_VORN.match(t) or _ABSAGE.match(_NEIN_VORSPANN.sub("", t)) or (len(t) <= 30 and (re.search(r"\b(nicht|nein|nö|stopp|abbrechen|verwerf)", t)
                                                                or re.search(r"\b(?:no|not|don t|dont|cancel|discard|abort|stop)\b", t))):
        return "nein"
    if fragt(text):
        return ""
    if JA_MACH.match(ohne := re.sub(r"\s+", " ", _FUELL_KARTE.sub(" ", t)).strip()) or JA_TROTZDEM.match(ohne) or ohne in ABSCHICKEN_UNSCHARF:  # "Mach es trotzdem" steht so auf der Karte
        return "ja"
    if len(t) <= 30:
        if difflib.get_close_matches(t, list(VERWERFEN_UNSCHARF), n=1, cutoff=0.8):
            return "nein"
        if not re.search(r"\b(?:an|to)\s+\w", t) and \
                difflib.get_close_matches(t.replace(" ", ""), [a.replace(" ", "") for a in ABSCHICKEN_UNSCHARF], n=1, cutoff=0.8):  # "Ja, schick das an Tom" ändert den Empfänger
            return "ja"
    return ""


WEITER_SO = frozenset("ja jo jep ok okay gut super passt perfekt danke genau mach machs los weiter weitermachen schön toll prima klar alles das es so bitte abschicken senden yes yeah yep sure good great fine thanks go ahead do it".split())


LAUFEN = re.compile(r"^(?:ja\s+)?(?:lass\s+(?:(?:es|das|ihn|ruhig|mal|nur|einfach)\s+)*laufen|let\s+it\s+run|continue|go\s+on|carry\s+on|keep\s+going)$")  # das Gegenteil von "Lass es"


def unklar(text: str) -> bool:
    """Jeder Satz, der nicht klar "Mach weiter" heisst ("Der Anhang", "Ja, schick das an Tom", "Passt das?"), während etwas von selbst abläuft: lieber
    stehen bleiben und fragen, wie lang er auch ist. Was Whisper aus Rauschen erfindet, zählt nicht, eine Frage immer."""
    worte = norm(text).split()
    if mach_selber(text) == "ja":  # auch als Bitte: "Kannst du bitte aufhören zu fragen?"
        return False
    if worte and fragt(text):
        return True
    if ja_leicht(text) or mach_selber(text) == "frag":  # "Ja, sieht gut aus", "Frag nicht immer": Er will ja, dass es weitergeht
        return False
    return bool(worte) and not LAUFEN.match(norm(text)) and freigabe_wort(text) != "ja" and not halluzination(text) and \
        (not all(w in WEITER_SO for w in worte) or all(w in ("alles", "das", "es", "so", "bitte", "do", "it") for w in worte))


def bremst(text: str) -> bool:
    """Für alles, was von selbst weiterliefe (Countdown, Bedenkzeit): Hier genügt ein Wort irgendwo im Satz, denn Anhalten macht nur sicherer
    ("Nein, schreib Dienstag", "Ich will das doch nicht senden")."""
    if LAUFEN.match(norm(text)) or mach_selber(text) in ("ja", "frag"):  # das "nicht" in "Frag nicht" gilt dem Fragen
        return False
    return freigabe_wort(text) in ("nein", "warte") or bool(BREMSE.search(norm(text)))


def fast_ja(text: str) -> bool:
    """"Ja", "Okay", "Sieht gut aus": Zustimmung, aber kein Auftrag zum Abschicken. "Abschicken?" auch: Die Erkennung hört manchmal eine Frage, wo
    keine war. Dann sagt er, was noch fehlt."""
    return bool(FAST_JA.match(re.sub(r"\s+", " ", _FUELL_KARTE.sub(" ", norm(text))).strip())) or fragt(text) and freigabe_wort(text.replace("?", " ")) == "ja"


JA_LEICHT = re.compile(rf"^(?:(?:{_GUT}|passt|einverstanden|mach(?:s|\s+(?:das|es))?|do\s+it|go(?:\s+ahead)?)\s*)+$")
_ZUGESTIMMT = re.compile(r"\b(?:ja|jawohl|jo|jep|ok|okay|mach|machs|einverstanden|passt|yes|yeah|yep|sure|do it|go)\b")


def ja_leicht(text: str) -> bool:
    """Genügt das bei gehaltener Taste als Ja zu einer Karte? "Ja", "Okay", "Mach", auch mit Beiwerk ("Ja, sieht gut aus"). Nie eine Frage, nie blosses
    Lob ("Sieht gut aus", "Alles klar") und nie ein Satz mit etwas dahinter ("Ja, aber an Tom")."""
    t = re.sub(r"\s+", " ", _FUELL_KARTE.sub(" ", norm(text))).strip()
    return not fragt(text) and bool(JA_LEICHT.match(t)) and bool(_ZUGESTIMMT.search(t))


JA_TROTZDEM = re.compile(r"^(?:(?:ja|jo|ok|okay|yes|doch)\s+)*(?:(?:mach|tu|schick|sende?)\s+(?:es|das|sie|ihn)(?:\s+ab)?\s+trotzdem(?:\s+ab)?|trotzdem\s+(?:machen|abschicken|senden)|(?:do|send)\s+(?:it|that)\s+anyway|go\s+ahead\s+anyway)$")


# Er wird ungeduldig: gemeint ist wohl ja, gesagt hat er es nicht. Die Karte bleibt, statt dass Claude dieselbe nochmals bringt
_DRAENGT = re.compile(r"^(?:(?:ja+|doch|man|mann|mensch|boah|ey|hey|na|och|oh|verdammt|bitte|jetzt)\s+)*(?:(?:ich\s+hab(?:e)?|hab(?:e)?\s+ich)(?:\s+(?:doch|schon|dir|gerade|eben|bereits|ja))*\s+gesagt|sag(?:e)?\s+ich\s+doch|das\s+machst\s+du|du\s+machst\s+das|passt\s+schon?|ja+\s+doch|doch|los|"
                      r"mach(?:\s+(?:schon|hin|vorwärts|endlich))+|wird\s?s\s+bald|(?:i\s+)?(?:already\s+)?(?:said|told\s+you)\s+yes|come\s+on|hurry(?:\s+up)?|you\s+do\s+it)(?:\s+(?:jetzt|endlich|schon|mann|man))*$")


def draengt(text: str) -> bool:
    return bool(_DRAENGT.match(norm(text)))


def ja_mit_namen(text: str) -> bool:
    """Ist das nach dem Weckwort ein ganzer, klarer Satz, der eine wartende Karte auch ohne Sprechtaste freigeben darf ("mach es trotzdem", "mach selber", "ja, mach", "schick es ab")? Ein blosses
    "Ja", "Passt" oder ein Hörfehler genügt hier nie."""
    t = re.sub(r"\s+", " ", re.sub(r"\b(?:bitte|jetzt|please|now)\b", " ", norm(text))).strip()
    return not fragt(text) and (bool(JA_TROTZDEM.match(t)) or mach_selber(text, genau=True) == "ja" or ((t in ABSCHICKEN or bool(JA_MACH.match(t))) and not re.fullmatch(r"(?:ja )?(?:passt|einverstanden)|send|submit|confirm", t)))


_MEINTE = r"(?:(?:ja|jo|jep|yes|yeah|yep)\s+)?(?:(?:ganz\s+)?(?:genau|richtig|stimmt|korrekt|exakt)|exactly|right|correct|that\s?s\s+right)"
JA_GENAU = re.compile(rf"^(?:(?:ja|jo|jep|yes|yeah|yep|{_MEINTE})\s+)?(?:{_MEINTE}|(?:genau\s+)?(?:das|den|die|dies|so)\s+(?:(?:meinte|meine)(?:\s+ich)?|(?:habe?\s+ich|war)(?:\s+(?:s|es))?(?:\s+so)?\s+(?:gemeint|gesagt))|(?:exactly\s+)?(?:that\s?s|that\s+is|that\s+was)\s+(?:exactly\s+)?(?:what\s+i\s+(?:meant|said)|it|the\s+one))(?:\s+(?:bitte|please))?$|^(?:ja|jo|jep|{_MEINTE})\s+(?:das|so)\s+war\s+(?:s|es)$")  # "Das habe ich" und "Das war's" allein sagt man im Zimmer auch so
# Ohne Taste und ohne Weckwort hört auch ein Video mit: Dort zählt nur ein deutliches Ja, nie "Okay", "Right", "Stimmt" oder "That's it"
_JA_WORT = r"(?:ja|jo|jep|yes|yeah|yep)"
JA_KNAPP = re.compile(r"^(?:ja|jawohl|yes)(?:\s+(?:bitte|gern|gerne|klar|mach(?:s|\s+das|\s+es)?|please|do\s+(?:it|that)|go\s+ahead))*$|^(?:genau|exactly)(?:\s+(?:bitte|please))?$")
GEMEINT = re.compile(r"\b(?:meinte|meine|gemeint|meant)\b")
ICH_MEINTE = re.compile(r"^\s*(?:ich\s+meinte|i\s+meant)\b[\s,.:!]*(.{3,})$", re.I | re.S)
NEIN_ANGEBOT = re.compile(r"^(?:nein|nee|nö|ne|no|nope)(?:\s+(?:danke|thanks|nicht|nein|(?:bitte|lieber|doch|jetzt|besser|gerade|grad|heute|im\s+moment|momentan|mach\s+(?:das|es))\s+nicht|auf\s+(?:gar\s+)?keinen\s+fall|vergiss\s+(?:es|das)|no|don\s?t|please\s+don\s?t|don\s?t\s+do\s+(?:that|it)|never\s+mind|leave\s+it|das\s+meinte\s+ich\s+nicht|so\s+meinte\s+ich\s+(?:das|es)\s+nicht|that\s?s\s+not\s+what\s+i\s+meant|lass\s+(?:es|das|mal)))?$|^das\s+meinte\s+ich\s+nicht$")
NEIN_SONDERN = re.compile(r"^\s*(?:nein|nee|nö|no|nope)\b[\s,.!]*(?:(?:ich\s+mein(?:t)?e|i\s+mean(?:t)?|sondern)\b[\s,.:!]*)(.{3,})$", re.I | re.S)


NEIN_LIEBER = re.compile(r"^(?:(?:doch|lieber|bitte|besser|jetzt|noch|gerade|grad|heute|im\s+moment|momentan)\s+nicht|nicht\s+(?:jetzt|gerade|heute|im\s+moment)|lass\s+mal|später(?:\s+vielleicht)?|vielleicht\s+später|muss\s+nicht\s+sein|brauche?\s+ich\s+nicht|rather\s+not|not\s+(?:right\s+)?now|not\s+(?:today|yet)|(?:maybe\s+)?later)$")
_ZEITWORT = re.compile(r"\b(?:jetzt|gerade|grad|heute|moment|momentan|noch|später|now|today|yet|later)\b")


def lieber_nicht(text: str) -> bool:
    """"Lieber nicht", "Später": auf "Soll ich das tun?" ein Nein. Auf "Meinten Sie ...?" nicht, dort führte ein Nein den Satz wörtlich aus."""
    return bool(NEIN_LIEBER.match(norm(text)))


def erst_spaeter(text: str) -> bool:
    """Ein Nein nur für den Augenblick: "Nein, jetzt nicht", "Gerade nicht", "Später". Es sagt nichts über die Sache selbst."""
    return (nein_zum_angebot(text) == "" or lieber_nicht(text)) and _ZEITWORT.search(norm(text)) is not None


def nein_zum_angebot(text: str) -> str | None:
    """None: kein Nein. "": ein blosses Nein. Sonst, was er stattdessen will ("Nein, ich meinte Seite 14")."""
    if m := NEIN_SONDERN.match(text):
        return m[1].strip()
    return "" if NEIN_ANGEBOT.match(norm(text)) else None


def ja_zum_angebot(text: str) -> bool:
    """Ein Ja zu "Soll ich das gleich tun?" braucht ein Ja. "Alles klar" und "Gut" nehmen nur die Erklärung zur Kenntnis, "Aus" und "Weiter" meinen etwas anderes."""
    t = norm(text)
    if mach_selber(text) == "ja":
        return True
    if fragt(text) or re.search(r"\b(?:aus|off|weiter|continue)\b", t):
        return False
    return bool(JA_GENAU.match(t)) or bool(re.search(r"\b(?:ja|jawohl|jo|jep|ok|okay|mach|machs|passt|einverstanden|yes|yeah|yep|sure|do it|go ahead)\b", t)) and (freigabe_wort(text) == "ja" or fast_ja(text))


_JA_WILL = frozenset("gern gerne bitte klar klaro mach machs mache tu tus sicher natürlich unbedingt super nett lieb toll cool prima perfekt danke jeden einverstanden kannst darfst sollst please sure thanks thank do go course definitely absolutely great nice".split())
_JA_BEIWERK = _JA_WILL | frozenset("ja jawohl das es mal doch gut sehr wäre dir okay ok genau voll passt du dann so ruhig auf fall halt einfach schon jetzt gleich yes you it that ahead of would be".split())


def klares_ja(text: str) -> bool:
    """Beginnt die Antwort auf seine Frage klar mit Ja, und will er es ("Ja, das wäre super")? "Ja gut" sagt man auch am Telefon, und "Ja, ich komme" gilt jemand anderem. Nur für Angebote, nie für eine
    Karte (freigabe_wort, ja_leicht)."""
    worte = norm(text).split()
    return not fragt(text) and 1 < len(worte) <= 9 and worte[0] in ("ja", "jawohl", "yes") and any(w in _JA_WILL for w in worte) and all(w in _JA_BEIWERK for w in worte)


def ja_zum_plan(text: str) -> bool:
    """Ein Ja zu einem durchgesprochenen Ablauf, der noch nicht läuft: Hier genügt auch "Los" oder "Go". Jeder Zusatz ist eine Korrektur, kein Ja."""
    return ja_zum_angebot(text) or (not fragt(text) and bool(re.match(r"^(?:ja |ok |okay |yes )?(?:los|leg los|los geht s|go|start|starte|let s go)$", norm(text))))


def ja_ohne_taste(text: str, gestoert: bool = False) -> bool:
    """Reicht dieses Ja auch ohne Taste und ohne Weckwort? gestoert: Seit seiner Frage fiel schon ein anderer Satz, im Zimmer wird also geredet oder ein
    Video läuft. Dann ist auch ein blosses "Ja" vielleicht nicht für ihn, "Ja genau, das meinte ich" schon."""
    t = norm(text)
    if not (ja_zum_angebot(text) or klares_ja(text)):
        return False
    if JA_GENAU.match(t) and GEMEINT.search(t):
        return True
    return not gestoert and bool(klares_ja(text) or JA_KNAPP.match(t) or JA_GENAU.match(t) and re.match(rf"(?:{_JA_WORT}|genau)\s", t))


def aenderung(text: str) -> str:
    """Was der Nutzer am Entwurf anders will ("Nein, schreib Dienstag statt Montag"), im Wortlaut; "" bei einem blossen Nein oder etwas
    Unverständlichem. Nur für Sätze mit gehaltener Sprechtaste oder getippt."""
    rest = _NEIN_VORSPANN.sub("", norm(text))
    if len(rest.split()) < 2 or rest in VERWERFEN or NEIN_VORN.match(rest) or _NUR_NEIN.match(rest) or _ABSAGE.match(rest) or halluzination(text):
        return ""
    return "" if fast_ja(text) or freigabe_wort(text) in ("ja", "warte") else text.strip()



# So klingt eine Korrektur an dem, was auf der Karte steht. Ohne Taste zählt nur das, sonst wäre jedes Gerede im Zimmer eine (aenderung nimmt fast jeden Satz)
_AENDERT = re.compile(r"^(?:(?:nein|nee|ne|nö|no|nope|ja|yes|yeah|ok|okay|aber|but|doch|bitte|please|morph) )*(?:(?:schreib(?:e|s)?|sag|setz|nimm|write|say|put|use|add|remove|drop|change|replace|änder\w*|ersetz\w*|streich\w*|lösch\w*|füge?) (?!(?:mir|ihm|ihr|ihnen|dir|me|him|her|them)\b)\w|"
                      r"(?:mach|make) (?:es|das|den text|it|that|the text) \w*(?:er|loser|freundlich\w*|höflich\w*|formal\w*|shorter|longer)\b|lass (?:den|die|das|dem)? ?.{2,40} weg$|leave out \w|(?:nicht )?(?:an|to) \w+(?: (?:sondern )?(?:an|to) \w+)?$|not to \w)", re.I)


def korrigiert(text: str) -> bool:
    """"Nein, schreib Dienstag statt Montag", "Ja, aber an Tom", "Mach es kürzer": will er am Entwurf auf der Karte etwas anders? Nur klare Fälle, für Sätze ohne Taste."""
    return len(text) <= 160 and not fragt(text) and bool(_AENDERT.match(norm(text))) and bool(aenderung(text))


EINSTELLUNGEN = ("modell", "konto", "weg", "denken", "schnell", "name")  # dürfen mit "und" verbunden kommen

# -- Englisch: dieselben festen Befehle auf Englisch. Sie gelten immer, auch mit [ohr] sprache
# = "de": Wer Englisch spricht, kann "stop" sagen. Nur ganze Sätze, wie die deutschen; alles andere geht an Claude.
STOPP |= {"stop right now", "okay stopp", "ok stopp", "okay stop", "stop stop stop", "stopp stopp stopp", "stopp das"}
# Nur die ganze Tafel und nur als ganzer Satz: "Wisch die Tafel ab und zeichne ein Auto" und "Nimm das Diagramm weg" gehören Claude
WISCHEN_TAFEL = re.compile(r"^(?:(?:wische?|lösche?|leere?|putze?|säub(?:er|re|ere)|reinige?)\s+(?:die\s+)?(?:ganze\s+)?tafel(?:\s+(?:ab|leer|sauber|weg))?|(?:mache?|räume?)\s+(?:die\s+)?(?:ganze\s+)?tafel\s+(?:weg|leer|sauber|ab)|"
                           r"wische?\s+(?:(?:mir\s+)?(?:bitte\s+)?(?:das|die|den|deine?|the)\s+)(?:ganze\s+)?(?:karte|bild|zeichnung(?:en)?|skizze|modell|fenster|erklärung|picture|drawings?|model|sketch)\s+(?:wieder\s+)?(?:weg|ab|away)|"
                           r"(?:die\s+)?(?:ganze\s+)?tafel\s+(?:weg|leer|sauber|(?:weg|leer|sauber|ab)\s?(?:machen|wischen)|leeren|putzen|säubern|abräumen)|(?:mach\s+|wisch\s+)?alles\s+(?:weg|wegmachen)|"
                           r"(?:clear|clean|wipe|erase|empty)\s+(?:off\s+|up\s+)?the\s+(?:whole\s+)?(?:white|black)?board(?:\s+(?:clean|off))?|(?:white|black)?board\s+(?:clear|clean))$")
STOPP |= {"stop it", "stop now", "stop that", "please stop", "stop please", "cancel", "cancel that", "abort"}
WEITER |= {"continue", "go on", "carry on", "keep going", "resume", "wake up", "i m back", "listen again", "you can listen again"}
SCHLAF |= {"sleep", "go to sleep", "stop listening", "take a break", "hide", "go hide", "rest"}
WISCHEN |= {"wipe", "wipe it", "wipe that", "wipe it away", "wipe that away", "wipe everything", "wipe the board", "clear",
            "clear it", "clear that", "clear all", "clear the drawings", "clear drawings", "erase that", "erase the drawings",
            "remove the drawings", "wipe the screen", "wipe your screen", "wipe my screen", "clear the screen", "clear your screen", "clean the screen",
            "mach die zeichnung weg", "mach die zeichnungen weg", "nimm die zeichnungen weg", "zeichnungen wegmachen", "wisch den bildschirm", "wisch den bildschirm ab"}
VORLESEN |= {"read aloud", "read out loud", "read it aloud", "read this aloud", "read that aloud", "read it out", "read this out"}
# Hörfehler duldet freigabe_wort nur bei den deutschen Wörtern: Englische sind kurz, "end", "resend" oder "summit" lägen
# sonst nahe genug an "send" und "submit", um abzuschicken
ABSCHICKEN_UNSCHARF, VERWERFEN_UNSCHARF = frozenset(ABSCHICKEN), frozenset(VERWERFEN)
ABSCHICKEN |= {"send", "send it", "send that", "send it off", "submit", "submit it", "yes send", "yes send it", "yes submit",
               "go ahead", "confirm", "yes confirm", "yes go ahead", "ok send it", "okay send it"}
VERWERFEN |= {"discard", "discard it", "discard that", "no", "cancel", "don t send", "do not send", "dont send", "no discard",
              "no cancel", "throw it away", "abort"}
SCHWARM_ZU |= {"close the helpers", "close helpers", "close the helper windows", "close helper windows", "close the swarm",
               "close swarm", "swarm off", "end the swarm", "helpers away", "swarm close", "close all helpers", "close all the helpers"}
SCHWARM_ZU_WORT |= {"close", "off", "end", "away", "done"}
VORLESEN_EN = re.compile(r"^(?:can you |could you |please |now )*(?:read (?:\w+ ){0,3}(?:aloud|out loud|out)(?: (?:to|for) me)?|"
                         r"read (?:this|that|it) (?:to|for) me)(?: please)?$")
KOSTEN_EN = re.compile(r"^(?:and )?(?:what|how much) (?:did|has) (?:that|this|it|the task|the last task|everything)(?: (?:all|just|really|now|me|so far|today))* "
                       r"cost(?: me)?(?: so far| today)?$|^(?:the )?costs?$|^how expensive was (?:that|it|this)$|"
                       r"^how much (?:have i|did i) spen[dt](?: today| so far)?$|^what are the costs$")
_EN_VERB = r"(?:switch|change|go|move|turn)\s+(?:back\s+)?(?:over\s+)?(?:to|on)"
MODELL_EN = re.compile(r"^(?:use|take|pick|select|" + _EN_VERB + r"|(?:switch|change|set)\s+(?:the\s+)?model\s+to)\s+(?:the\s+)?"
                       r"(opus|sonnet|haiku|fable)(?:\s+(?:5\s?\d|five\s+(?:point\s+)?(?:five|six)))?(?:\s+model)?(?:\s+(?:from\s+now\s+on|now))?$")
# "Claude Code" fehlt absichtlich: "Switch to Claude Code" meint oft das Fenster
WEG_EN = re.compile(r"^(?:" + _EN_VERB + r"|use)\s+(?:the\s+|my\s+|your\s+)?(subscription|api\s+key|api|local\s+model|local|ollama)"
                    r"(?:\s+(?:from\s+now\s+on|now))?$|^(?:go|run|work)\s+(local)(?:ly)?$")
KONTO_EN = re.compile(r"^(?:(?:" + _EN_VERB + r"|use|take|back\s+to)\s+)?(?:the\s+|my\s+|your\s+)?(\w+)\s+account(?:\s+now)?$")
PRIVAT_EN = {"private", "personal", "my", "own", "main", "first", "primary", "default", "normal"}
DENKEN_EN = re.compile(r"^think\s+(?:a\s+bit\s+|a\s+little\s+)?(harder|more|longer|deeper|more\s+carefully|carefully|thoroughly|faster|quicker|less|quickly|fast)$|"
                       r"^be\s+(?:more\s+)?(thorough|quick|quicker|faster)$")
SCHNELL_EN = re.compile(r"^fast\s+mode\s+(on|off)$|^(?:turn|switch)\s+(on|off)\s+(?:the\s+)?fast\s+mode$|"
                        r"^(?:turn|switch)\s+(?:the\s+)?fast\s+mode\s+(on|off)$|^(enable|disable)\s+(?:the\s+)?fast\s+mode$")
# "always listen" / "only listen for Morph": Weckwörter, "wake word" und "morph" heissen vor dem Prüfen "weckwort"
OHR_IMMER_EN = re.compile(r"^(?:always\s+listen|listen\s+always|listen\s+all\s+the\s+time|always\s+listening(?:\s+on)?|"
                          r"listen\s+to\s+everything|listen\s+without\s+(?:the\s+)?weckwort|no\s+(?:more\s+)?weckwort)$")
OHR_WECK_EN = re.compile(r"^only\s+(?:(?:listen\s+)?(?:to|for|on|with)\s+)?(?:the\s+)?weckwort(?:\s+again)?$|"
                         r"^listen\s+only\s+(?:to|for)\s+(?:the\s+)?weckwort$|^(?:back\s+to|use)\s+(?:the\s+)?weckwort(?:\s+again)?$|"
                         r"^weckwort\s+only$|^always\s+listening\s+off$")
_UHR_EN = r"(?:the\s+)?stop\s?watch(?:es)?"
STOPPUHR_AN_EN = re.compile(r"^" + _UHR_EN + r"\s+(?:on|start|show)$|^(?:start|show|open|turn\s+on|switch\s+on)\s+" + _UHR_EN
                            + r"(?:\s+on)?$|^(?:turn|switch)\s+" + _UHR_EN + r"\s+on$")
STOPPUHR_AUS_EN = re.compile(r"^" + _UHR_EN + r"\s+(?:off|hide|away|stop|close)$|^(?:stop|hide|close|remove|turn\s+off|switch\s+off)\s+"
                             + _UHR_EN + r"(?:\s+off)?$|^(?:turn|switch)\s+" + _UHR_EN + r"\s+off$")
_VIDEO_EN = r"(?:the\s+)?(?:video|recording|film)\s?mode"
VIDEOMODUS_AN_EN = re.compile(r"^" + _VIDEO_EN + r"\s+(?:on|start)$|^(?:start|enable|enter|turn\s+on|switch\s+on)\s+" + _VIDEO_EN
                              + r"(?:\s+on)?$|^(?:turn|switch)\s+" + _VIDEO_EN + r"\s+on$")
VIDEOMODUS_AUS_EN = re.compile(r"^" + _VIDEO_EN + r"\s+(?:off|stop|end)$|^(?:stop|end|exit|leave|disable|turn\s+off|switch\s+off)\s+"
                               + _VIDEO_EN + r"(?:\s+off)?$|^(?:turn|switch)\s+" + _VIDEO_EN + r"\s+off$")
BEENDEN_DIRIGENT_EN = re.compile(_WECK_VORN + r"(?:(?:please|now|just|can\s+you|could\s+you|would\s+you)\s+)*(?:quit|exit|shut\s+down|shut\s+yourself\s+(?:down|off)|turn\s+yourself\s+(?:down|off)|(?:power|switch)\s+yourself\s+(?:down|off)|(?:kill|terminate|end)\s+yourself|"
                                 r"switch\s+yourself\s+off|quit\s+yourself|close\s+yourself|(?:quit|exit|close)\s+(?:the\s+)?"
                                 r"(?:dirigent|morph|morph))(?:\s+(?:please|now))*$")
BEENDEN_ALLES_EN = re.compile(_WECK_VORN + r"(?:(?:quit|exit|close|shut\s+down|turn\s+off|switch\s+off)\s+everything|"
                              r"(?:quit|exit)\s+all|shut\s+everything\s+down|turn\s+everything\s+off|switch\s+everything\s+off)$")
# "Swarm: <task>" oder "Send your helpers: <task>", wie SCHWARM auf dem rohen Text; "swarm of bees ..." ist kein Auftrag
SCHWARM_EN = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:swarm|send\s+(?:out\s+)?(?:your|the|all|all\s+the|"
                        r"all\s+your)\s+helpers(?:\s+out)?)\b\s*(?P<trenner>[:,.!;]+|and\b|to\b)?\s*(?P<auftrag>.*)$", re.I | re.S)
KEIN_SCHWARM_EN = re.compile(r"^(?:of|from|the|is|are|was|were|in|with|around|over|on)\b", re.I)
SCHWARM_WEG_EN = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:the\s+)?(?:swarm|helpers)\s+(?:from\s+now\s+on\s+)?"
                            r"(?:via|over|through|with|on|using|by)\s+(?:the\s+|my\s+|your\s+)?"
                            r"(subscription|api|credits|gemini|antigravity|anti\s+gravity|agy)$")
# Sprache umschalten (wenn billig, laut Auftrag): "Switch to English" / "Auf Deutsch umstellen", beide Richtungen
_SPRACH_VERB_EN = r"^(?:switch\s+to|change\s+to|speak|talk\s+in|answer\s+in|use|go\s+to|(?:change|set|switch)\s+(?:the\s+)?language\s+to)\s+"
_SPRACH_VERB_DE = (r"^(?:(?:sprich|sprechen\s+sie|rede|antworte|antworten\s+sie)\s+(?:auf\s+)?|(?:schalte?|stell|stelle|wechsle?|wechsel)"
                   r"\s+(?:bitte\s+)?(?:auf|zu)\s+)")
SPRACHE_EN = re.compile(_SPRACH_VERB_EN + r"english$|^english\s+please$|" + _SPRACH_VERB_DE + r"englisch(?:\s+um)?$|"
                        r"^auf\s+englisch\s+(?:umstellen|umschalten|wechseln)$|^englisch\s+bitte$")
SPRACHE_DE = re.compile(_SPRACH_VERB_EN + r"german$|^german\s+please$|" + _SPRACH_VERB_DE + r"deutsch(?:\s+um)?$|"
                        r"^auf\s+deutsch\s+(?:umstellen|umschalten|wechseln)$|^deutsch\s+bitte$")
# "Swarm with Haiku" / "Use Opus for the swarm": womit die Helfer denken (wie SCHWARM_MODELL)
_HELFER_EN = r"(?:the\s+)?(?:swarm|helpers)"
SCHWARM_MODELL_EN = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?" + _HELFER_EN + r"\s+(?:from\s+now\s+on\s+)?(?:with|on|using)\s+"
                               r"(?:the\s+)?(haiku|sonnet|opus)(?:\s+model)?$|^(?:use|take|pick)\s+(haiku|sonnet|opus)\s+for\s+"
                               + _HELFER_EN + r"$|^(?:switch|set|change)\s+" + _HELFER_EN + r"\s+to\s+(haiku|sonnet|opus)$")
# "Payment-word block on" / "off" (wie ZAHLWOERTER_AN und ZAHLWOERTER_AUS)
_ZW_EN = r"(?:the\s+)?payment\s?words?\s+(?:block|lock|filter)"
ZAHLWOERTER_AN_EN = re.compile(r"^" + _ZW_EN + r"\s+on$|^(?:turn|switch)\s+on\s+" + _ZW_EN + r"$|^(?:turn|switch)\s+" + _ZW_EN
                               + r"\s+on$|^enable\s+" + _ZW_EN + r"$|^block\s+(?:payment\s+words|checkouts?(?:\s+and\s+(?:bills|invoices))?)(?:\s+again)?$")
ZAHLWOERTER_AUS_EN = re.compile(r"^" + _ZW_EN + r"\s+off$|^(?:turn|switch)\s+off\s+" + _ZW_EN + r"$|^(?:turn|switch)\s+" + _ZW_EN
                                + r"\s+off$|^disable\s+" + _ZW_EN + r"$|^(?:allow|unblock)\s+payment\s+words$")
LINKS_RECHTS_EN = re.compile(r"^(?:put\s+|place\s+|move\s+|show\s+)?(?:the\s+)?(.+?)\s+(?:on\s+the\s+|to\s+the\s+)?left\s+(?:and\s+)?"
                             r"(?:the\s+)?(.+?)\s+(?:on\s+the\s+|to\s+the\s+)?right$")
SCHLIESSEN_EN = re.compile(r"^(?:close|quit|exit|shut)\s+(?:the\s+|my\s+)?(.+?)(?:\s+window)?$")
OEFFNEN_EN = re.compile(r"^(?:open|start|launch|run|bring\s+up|pull\s+up)\s+(?:up\s+)?(?:the\s+|my\s+)?(.+?)$")
ORDNEN_VERB_EN = re.compile(r"^(?:arrange|tile|organi[sz]e|lay\s+out|line\s+up|stack|put|place)\b\s*")
ORDNEN_SCHIRM_EN = re.compile(r"\s*\b(?:on|to)\s+(?:the\s+|my\s+)?((?:(?:top|bottom|upper|lower)\s+)?(?:left|right)|top|bottom|upper|lower|middle|center|first|second|this|other|main|primary)\s+(?:screen|monitor|display)\b")
SCHIRM_EN = {"left": "linken", "right": "rechten", "first": "ersten", "second": "zweiten", "this": "diesem", "other": "anderen",
             "main": "haupt", "primary": "haupt"}  # die Wörter, die ordnen.schirm_wort kennt
ORDNEN_ART_EN = (("side by side", "nebeneinander"), ("next to each other", "nebeneinander"), ("on top of each other", "untereinander"),
                 ("one above the other", "untereinander"), ("stacked", "untereinander"), ("in thirds", "drittel"),
                 ("three columns", "drittel"), ("thirds", "drittel"), ("in a grid", "raster"), ("grid", "raster"), ("tiled", "raster"))
HELFER_WOERTER_EN = {"helpers", "helper", "helper windows", "swarm", "swarm windows"}


def ordnen_en(t: str, kennt_ziel) -> Befehl | None:
    """Wie ordnen, auf Englisch: "Arrange the windows", "Arrange Chrome side by side", "Tile all windows on the left screen",
    "Arrange the helpers". Gibt dieselben Teile wie ordnen (deutsche Anordnung und Bildschirmwörter)."""
    m = ORDNEN_VERB_EN.match(t)
    if not m:
        return None
    verb, rest, schirm = m[0].strip(), t[m.end():], ""
    if (ms := ORDNEN_SCHIRM_EN.search(rest)):
        schirm, rest = SCHIRM_EN.get(ms[1], ms[1]), (rest[:ms.start()] + " " + rest[ms.end():])
    art = next((a for wort, a in ORDNEN_ART_EN if wort in rest), "untereinander" if verb == "stack" else "")
    for wort, _ in ORDNEN_ART_EN:
        rest = rest.replace(wort, " ")
    rest = re.sub(r"\b(?:in|as|a|on|please|me|of)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    worte = rest.split()
    if not (art or schirm or any(w.startswith(("window", "helper")) or w in ("swarm", "browser", "browsers") for w in worte)):
        return None
    if not art and verb in ("put", "place", "line up"):
        return None  # "put" und "place" nur mit einer Anordnung
    rest = re.sub(r"^(?:(?:all|the|my|every)\s+)+", "", rest)
    rest = re.sub(r"\s*(?:browser\s+)?(?:windows?|browsers?)$", "", rest).strip()
    if rest in HELFER_WOERTER_EN:
        return Befehl("ordnen", t, (art or "raster", schirm, "helfer"))
    if rest in ("", "all", "everything", "open", "all open", "all the open", "the open"):
        return Befehl("ordnen", t, (art or "raster", schirm))
    namen = [re.sub(r"^(?:the|my)\s+", "", n.strip()) for n in re.split(r"\s*(?:,|\band\b)\s*", rest) if n.strip()]
    namen = [re.sub(r"\s+windows?$", "", n).strip() for n in namen]
    if not namen or len(namen) > 6 or not all(kennt_ziel(n) for n in namen):
        return None
    return Befehl("ordnen", t, (art or "raster", schirm, *namen))


def englisch(t: str, text: str, kennt_ziel, weckwoerter=()) -> Befehl | None:
    """Die englischen festen Befehle (t: norm(text)). None: kein englischer fester Befehl. Die Mengen (STOPP, WISCHEN ...)
    enthalten das Englische schon, die prüft verstehe selbst."""
    if t in SCHWARM_ZU:
        return Befehl("schwarm_zu", text)
    if m := SCHWARM_MODELL_EN.match(t):
        return Befehl("schwarm_modell", text, (m[1] or m[2] or m[3],))
    if ZAHLWOERTER_AUS_EN.match(t) or ZAHLWOERTER_AN_EN.match(t):
        return Befehl("zahlwoerter", text, ("aus" if ZAHLWOERTER_AUS_EN.match(t) else "an",))
    if m := SCHWARM_WEG_EN.match(t):
        w = m[1].replace(" ", "")
        return Befehl("schwarm_weg", text, ({"subscription": "abo", "credits": "api", "antigravity": "agy"}.get(w, w),))
    m = SCHWARM_EN.match(text)
    if m and (m["trenner"] or not KEIN_SCHWARM_EN.match(m["auftrag"])):
        rest = norm(m["auftrag"])
        if rest in STOPP:
            return Befehl("stopp", text)
        if rest in SCHWARM_ZU_WORT:
            return Befehl("schwarm_zu", text)
        return Befehl("schwarm", text, (m["auftrag"].strip(),))
    if STOPPUHR_AN_EN.match(t) or STOPPUHR_AUS_EN.match(t):
        return Befehl("stoppuhr", text, ("an" if STOPPUHR_AN_EN.match(t) else "aus",))
    if VIDEOMODUS_AUS_EN.match(t) or VIDEOMODUS_AN_EN.match(t):
        return Befehl("videomodus", text, ("aus" if VIDEOMODUS_AUS_EN.match(t) else "an",))
    if SPRACHE_EN.match(t) or SPRACHE_DE.match(t):
        return Befehl("sprache", text, ("en" if SPRACHE_EN.match(t) else "de",))
    t = re.sub(r"\s+", " ", re.sub(r"\b(?:please|just)\b", " ", t)).strip() or t
    if VORLESEN_EN.match(t):
        return Befehl("vorlesen", text)
    if KOSTEN_EN.match(t):
        return Befehl("kosten", text)
    if stufe := denkstufe(re.sub(r"^from now on | from now on$", "", t)):
        return Befehl("denken", text, (stufe,))
    if m := DENKEN_EN.match(re.sub(r"^from now on | from now on$", "", t)):
        wort = m[1] or m[2]
        return Befehl("denken", text, ("low" if wort.startswith(("fast", "quick", "less")) else "high",))
    if m := MODELL_EN.match(t):
        return Befehl("modell", text, (genaues_modell(t, m[1]),))
    if m := WEG_EN.match(t):
        w = m[1] or m[2]
        return Befehl("weg", text, ("api" if w.startswith("api") else "lokal" if w.startswith(("local", "ollama")) else "abo",))
    if (m := KONTO_EN.match(t)) and "bank" not in t:
        if re.fullmatch(ZWEIT_WORT, m[1]):
            from .konfig import ZWEITKONTO
            return Befehl("konto", text, (ZWEITKONTO,))
        if m[1] in PRIVAT_EN:
            return Befehl("konto", text, ("privat",))
    if m := SCHNELL_EN.match(t):
        wort = m[1] or m[2] or m[3] or m[4]
        return Befehl("schnell", text, ("aus" if wort in ("off", "disable") else "an",))
    weck = [re.escape(norm(w)) for w in weckwoerter if norm(w)]
    u = re.sub(r"\bwake\s?word\b", "weckwort", t)
    u = re.sub(r"\b(?:" + "|".join(weck + ["morph"]) + r")\b", "weckwort", u)
    if OHR_IMMER_EN.match(u):
        return Befehl("ohr", text, ("immer",))
    if OHR_WECK_EN.match(u):
        return Befehl("ohr", text, ("morph",))
    if (m := LINKS_RECHTS_EN.match(t)) and kennt_ziel(m[1]) and kennt_ziel(m[2]):
        return Befehl("anordnen", text, (m[1], m[2]))
    if (m := SCHLIESSEN_EN.match(t)) and " and " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("schliessen", text, (m[1],))
    if (b := ordnen_en(t, kennt_ziel)) is not None:
        return Befehl(b.art, text, b.teile)
    if (m := OEFFNEN_EN.match(t)) and " and " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("oeffnen", text, (m[1],))
    return None



# -- Was man im Alltag einfach so sagt (alltag.py). Ohne das fragte er für ein "Danke" oder "Sei still" Claude, mit Bild und drei Sekunden Warten.
DANK = re.compile(r"^(?:(?:ok|okay|super|cool|gut|perfekt|toll|ja|aha|passt|alles\s+klar|great|perfect|nice|got\s+it|alright|all\s+right)\s+)*(?:danke|merci|thanks|thx|thank\s+you)(?:\s+(?:dir|ihnen|schön|sehr|vielmals?|morph|you|so\s+much|very\s+much|a\s+lot|das\s+war\s?s|that\s?s\s+(?:it|all)))*$|^(?:vielen|besten|herzlichen)\s+dank$")
STILL = re.compile(r"^(?:sei\s+(?:bitte\s+)?(?:still|ruhig|leise)|(?:ruhe|psst|pst|schweig|klappe)|(?:halt\s+)?(?:die|den)\s+(?:klappe|mund)|hör\s+auf\s+zu\s+(?:reden|sprechen|labern)|(?:be\s+)?quiet|shut\s+up|stop\s+talking)$")
LASSEN = re.compile(r"^(?:vergiss\s+(?:es|das)|schon\s+gut|hat\s+sich\s+erledigt|lass\s+(?:es|das|gut\s+sein|es\s+(?:gut\s+sein|sein|bleiben))|(?:danke\s+)?(?:(?:das|es)\s+)?reicht(?:\s+(?:so|schon|danke))*|genug(?:\s+danke)?|nicht|abbrechen|abbruch|brich\s+(?:das\s+|es\s+)?ab|(?:ach\s+)?egal|doch\s+nicht|nein\s+danke|hör\s+auf\s+damit|never\s*mind|forget\s+it|no\s+thanks|(?:thanks\s+)?that\s?s\s+enough(?:\s+thanks)?|leave\s+it)$")
DRAN = re.compile(r"^(?:bist\s+du\s+(?:noch\s+)?(?:da|dran|wach)|(?:was\s+(?:machst|tust)|woran\s+(?:bist|arbeitest)|wie\s+weit\s+bist|wo\s+bist)\s+du(?:\s+(?:gerade|grad|da|jetzt|schon|denn))*|how\s+far\s+(?:are|along\s+are)\s+you|what\s+are\s+you\s+(?:working\s+on|up\s+to)|wie\s+lange(?:\s+(?:dauert\s+(?:das|es)|brauchst\s+du))?\s+noch|hörst\s+du\s+mich(?:\s+noch)?|are\s+you\s+(?:still\s+)?(?:there|working)|what\s+are\s+you\s+doing(?:\s+(?:right\s+)?now)?|how\s+much\s+longer|dauert\s+(?:das|es)\s+noch\s+lange?|bist\s+du\s+(?:bald|schon|gleich|endlich)\s+fertig|wann\s+bist\s+du\s+fertig|are\s+you\s+(?:almost\s+|nearly\s+)?(?:done|finished)(?:\s+yet)?|can\s+you\s+hear\s+me)$")
_WEG_GRAD = r"(?:\s+(?:mehr|nicht|gerade|jetzt|nirgends|hier|anymore|any\s+more|now))*"
_NICHT_DA = (rf"(?:ich\s+(?:sehe?|seh|finde)\s+dich{_WEG_GRAD}\s+(?:nicht|nirgends)(?:\s+mehr)?|(?:wo\s+bist\s+du\s+(?:hin|geblieben)|wohin\s+bist\s+du\s+(?:verschwunden|weg))|"
             rf"du\s+bist\s+(?:(?:plötzlich|einfach|jetzt|ganz)\s+)*(?:weg|verschwunden|nicht\s+(?:mehr\s+)?zu\s+sehen|unsichtbar)|zeig\s+dich|"
             rf"i\s+(?:can\s?t|cannot|don\s?t)\s+see\s+you{_WEG_GRAD}|where\s+(?:are\s+you|did\s+you\s+go)|you\s?(?:re|\s+are)\s+(?:gone|invisible)|show\s+yourself)")
ZEIG_DICH = re.compile(rf"^(?:(?:hey|hallo|aber|und)\s+)*(?:(?:wo\s+bist\s+du|where\s+are\s+you)\s+)?{_NICHT_DA}(?:\s+(?:wo\s+bist\s+du|where\s+are\s+you))?$")  # "Wo bist du? Ich sehe dich nicht mehr."
_STIMME = r"(?:die\s+|deine\s+|the\s+|your\s+)?(?:stimme|sprachausgabe|voice)"
STIMME = re.compile(rf"^(?:(?:schalte?|mach|turn|switch)\s+(?:(?P<v>on|off)\s+)?)?{_STIMME}(?:\s+(?:wieder\s+)?(?P<w>an|ein|aus|ab|on|off|einschalten|anschalten|ausschalten))?$|^(?P<stumm>(?:schalte?\s+dich|sei|mach\s+dich)\s+stumm|mute(?:\s+yourself)?)$|^(?P<laut>sprich\s+wieder|rede\s+wieder|unmute(?:\s+yourself)?)$")
KOSTEN_AUCH = re.compile(r"^wie\s?viel\s+(?:hat\s+mich\s+das|habe\s+ich)(?:\s+(?:heute|bisher|bis))*\s+(?:gekostet|ausgegeben)$")
_STOPP_HOEFLICH = {f"{vor}{was}" for vor in ("kannst du ", "kannst du bitte ", "kannst du mal ", "könntest du bitte ") for was in ("aufhören", "anhalten", "stoppen", "damit aufhören")} | {
          "hör bitte auf", "hör jetzt auf", "hör sofort auf", "hör mal auf", "jetzt hör auf", "bitte aufhören", "stopp mal", "stopp bitte", "bitte stopp", "halt stopp", "stopp halt", "stopp alles", "can you stop", "can you stop please", "can you please stop",
          "could you stop", "could you please stop", "stop everything"}  # nie unscharf verglichen: "Kannst du zuhören", "Hör jetzt zu"
STOPP |= _STOPP_HOEFLICH
STOPP |= {"halt mal an", "halt bitte an", "stopp sofort", "sofort stopp", "stopp jetzt"}
SCHLAF |= {"mikrofon aus", "mach das mikrofon aus", "schalte das mikrofon aus", "schalt das mikrofon aus", "nicht mehr zuhören", "zuhören aus", "hör auf zuzuhören", "microphone off", "turn off the microphone"}
WEITER |= {"wach auf", "aufwachen", "hör wieder zu", "mikrofon an", "microphone on"}
ZETTEL_SEHEN = re.compile(r"^(?:zeige?\s+(?:mir\s+)?|wo\s+(?:ist|sind)\s+)?(?:die\s+|den\s+|mein(?:en?)?\s+)?(?:(?:merk)?zettel|notizen)(?:\s+(?:wieder|an|zeigen|einblenden|anzeigen|her))*$")
ZETTEL_FORT = re.compile(r"^(?:mach|nimm|tu)\s+(?:die\s+|meine\s+)notizen\s+weg$|^kannst\s+du\s+(?:die\s+|meine\s+|den\s+)?(?:notizen|(?:merk)?zettel)\s+(?:ausblenden|verstecken|wegmachen)$|^blende\s+(?:den|die|meinen?)\s+(?:merk)?zettel\s+aus$")
# "Kannst du den Persistent-Modus anmachen?" ist eine Bitte, keine Frage. Nur diese Schalter, sonst meint man ein anderes Programm
_BITTE_DE = r"^(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+|dich\s+)?"
SCHALTER_BITTE = re.compile(_BITTE_DE + r"(?:den\s+|die\s+|das\s+|deine\s+)?(?P<was>.+?)\s+(?:wieder\s+)?(?:(?P<an>anmachen|einschalten|anschalten|aktivieren|starten)|(?P<aus>ausmachen|ausschalten|abschalten|deaktivieren|beenden))$")
SCHALTER = frozenset({"persistent", "videomodus", "stoppuhr", "schnell", "ohr", "zahlwoerter", "stimme", "zettel"})
# Teile eines Fensters, nie sein Name: "Schliess den Tab" fände sonst "Tabelle1 - Excel" und schlösse es
FENSTERTEILE = frozenset({"tab", "tabs", "registerkarte", "fenster", "datei", "dokument", "seite", "ordner", "mail", "nachricht", "chat", "bild", "video", "dialog",
                          "window", "file", "document", "page", "folder", "message", "picture"})
PROGRAMM_BITTE = re.compile(r"^(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?)?(?:den\s+|die\s+|das\s+)?(?P<was>.+?)\s+(?:(?P<auf>öffnen|aufmachen|starten)|schlie(?:ss|\u00df)en|zumachen)$")


def alltag(t: str, text: str, kennt_ziel=lambda name: False) -> Befehl | None:
    """Höflich gefragt, kurz angebunden, oder eine Frage nach Morph selbst. t: norm(text) ohne Füllwörter. Als Letztes geprüft.
    Neu hier: dank, still, lassen, dran, zeigdich, stand, warum, stimme (teile: "an" oder "aus"), hilfe (teile: Thema aus hilfe.THEMEN oder "", dann "an" oder "aus")."""
    for muster, art in ((DANK, "dank"), (STILL, "still"), (LASSEN, "lassen"), (DRAN, "dran"), (ZEIG_DICH, "zeigdich"), (KOSTEN_AUCH, "kosten")):
        if muster.match(t):
            return Befehl(art, text)
    if (m := STIMME.match(t)) and (m["v"] or m["w"] or m["stumm"] or m["laut"]):
        return Befehl("stimme", text, ("aus" if m["stumm"] or (m["v"] or m["w"]) in ("off", "aus", "ab", "ausschalten") else "an",))
    if ZETTEL_SEHEN.match(t) or ZETTEL_FORT.match(t):
        return Befehl("zettel", text, ("an" if ZETTEL_SEHEN.match(t) else "aus",))
    if (m := SCHALTER_BITTE.match(t)) and (b := verstehe(f"{m['was']} {'an' if m['an'] else 'aus'}")).art in SCHALTER:
        return Befehl(b.art, text, b.teile)
    if (m := PROGRAMM_BITTE.match(t)) and " und " not in f" {m['was']} " and m["was"] not in FENSTERTEILE and kennt_ziel(m["was"]):
        return Befehl("oeffnen" if m["auf"] else "schliessen", text, (m["was"],))
    from .hilfe import frage
    return Befehl(h[0], text, h[1]) if (h := frage(t)) else None


# Er nimmt nur zur Kenntnis ("Okay", "Aha", "Cool"): kein Auftrag, ausser als Antwort auf eine Frage (alltag.Alltag.nimmt). "Ja" und "Nein" stehen hier nie
GEHOERT = re.compile(r"^(?:(?:ok|okay|okey|oke|aha|ah|oh|ach\s*so|alles\s+klar|klar|verstehe|verstanden|gut|super|cool|toll|perfekt|prima|top|genial|krass|wow|genau|stimmt|interessant|passt(?:\s+(?:schon|so))?|sehr|ganz|echt|ja|das|ist|"
                     r"m+h+m+|h+m+|ä+h+m?|ö+h+m+|got\s+it|i\s+see|all\s+right|alright|right|great|nice|perfect|good|makes\s+sense|sounds\s+good|understood|very|awesome|uh\s?huh)\s*)+$")
_NUR_BEIWERK = re.compile(r"^(?:(?:ja|sehr|ganz|echt|das|ist|very|oh|ah)\s*)+$")


def nur_gehoert(text: str) -> bool:
    t = norm(text)
    return "?" not in text and len(t.split()) <= 5 and bool(GEHOERT.match(t)) and not _NUR_BEIWERK.match(t)


def soll_warten(text: str) -> bool:
    """"Warte mal", "Einen Moment": Er soll kurz nichts tun. "Pause" meint oft die Musik, "Noch nicht" antwortet auf etwas."""
    t = norm(text)
    ohne = " ".join(re.sub(r"\b(?:mal|bitte|doch|kurz|jetzt|please)\b", " ", t).split())
    return bool(WARTE.match(t) or WARTE.match(ohne)) and ohne not in ("pause", "noch nicht", "not yet")


# Gleich nach "Mach die Tafel hell", oder solange eine Tafel dasteht: "Dunkel", "Heller Modus", "Und jetzt wieder klassisch". Ohne Tafel meint "Dark mode" das Programm davor
BLOSS_AUSSEHEN = re.compile(r"^(?:(?:und|and|ok|okay|ja|yes|jetzt|now|nun|dann|then|wieder|again|back|zurück|auf|zu|to|mach|mache|make|nimm|use|sie|es|it|die|das|the|doch|lieber|bitte|please|mal|in|den|geh|go|wechsle|switch)\s+)*"
                            r"(?P<w>(?:helle[rn]|dunkle[rn]|light|dark)\s?(?:modus|mode)|helle?|dunkel|dunkle|klassisch(?:e)?|light|dark|classic)(?:\s+(?:bitte|please|wieder|again|one|machen|an|on))*$")


def bloss_aussehen(text: str) -> str:
    """"hell", "dunkel", "klassisch" oder ""."""
    m = BLOSS_AUSSEHEN.match(norm(text))
    return "" if m is None else "hell" if m["w"].startswith(("hell", "light")) else "klassisch" if m["w"].startswith(("klass", "classic")) else "dunkel"


# "Mach das weg" ohne "wischen" oder "Tafel": Steht keine Zeichnung da, meint es etwas am Bildschirm, und steht eine da, sind auch die Sätze darunter das Wischen
WISCHWORT = re.compile(r"\b(?:\w*wisch\w*|wipe\w*|tafel|\w*zeichnung\w*|drawings?|\w*board|screen|bildschirm|karte|skizze|modell|erklärung|picture|model|sketch|erase)\b")
DAS_WEG = re.compile(r"^(?:(?:und|jetzt|bitte|mal|kannst\s+du|könntest\s+du|can\s+you|you\s+can|please|now)\s+)*(?:(?:mach|nimm|tu|räum|take|clear|put)\s+)?(?:das|es|sie|die|alles|it|that|this)\s+(?:(?:alles|kann|können|can)\s+)*(?:wieder\s+|jetzt\s+|bitte\s+|go\s+)*(?:weg|wegmachen|wegnehmen|wegräumen|wegwischen|away)(?:\s+(?:bitte|please|now))?$")


# Befehle, die etwas umstellen oder schliessen: über das Weckwort nur, wenn [freigabe] einstellungen_nur_mit_taste = false
NUR_TASTE = ("umstellen", "modell", "schnell", "konto", "denken", "weg", "videomodus", "zahlwoerter", "ohr", "schwarm_weg", "schwarm_modell",
             "arbeitsschirm", "sprache", "schliessen", "stimme", "mikrofon", "pruefdich", "vergleich", "knapp", "eigene", "name")


_MIKRO = r"(?:mikro(?:fon|phon|phone)?|micro(?:phone|phon)?|mic|headset)"
MIKRO_WELCHES = re.compile(rf"^(?:(?:über|mit|auf|durch)\s+)?(?:welche[sn]?|which|what)\s+{_MIKRO}(?:\s+(?:(?:benutzt|nimmst|verwendest|nutzt|hörst)\s+du(?:\s+zu)?|(?:ist|läuft)\s+(?:an|aktiv|eingestellt|dran)|(?:are|do)\s+you\s+us(?:e|ing)|is\s+(?:on|active))(?:\s+(?:gerade|jetzt|eigentlich|now))?)?$")
MIKRO_FRAGE = re.compile(rf"^(?:und\s+|and\s+)?(?:(?:über|mit|auf|durch|through|on)\s+)?(?:welche[sn]?|was\s+für\s+(?:ein|eins|einem)|which|what)\s+{_MIKRO}\b(?P<rest>.*)$")  # "Welches Mikrofon hörst du mich eigentlich gerade?"
MIKRO_FRAGE_FUELL = frozenset("du mich gerade jetzt eigentlich denn da das ist es hörst hört benutzt benutzen nimmst nimmt verwendest verwendet nutzt nutzen läuft an aktiv eingestellt ausgewählt verbunden dran zu zum hören über wird wirst hast hat sie "
                              "are is do you use using used me hear hearing listening listen to through on active now right currently with connected selected".split())
MIKRO_NIMM = re.compile(rf"^(?:bitte\s+)?(?:nimm|benutz(?:e)?|verwende|nutze?|wechsle?|wechsel|schalte?|hör(?:e)?|use|switch|take)\s+(?:(?:auf|zum|über|zu|to|via)\s+)?(?:(?:das|dem|the|my|mein(?:em)?)\s+)?"
                        rf"(?:(?P<neu>neue[sn]?|andere[sn]?|new|other)\s+{_MIKRO}|(?P<standard>standard|default)[\s-]*{_MIKRO}|{_MIKRO}\s+(?P<name>[\w][\w .-]{{2,40}}?))(?:\s+(?:um|bitte|please))?$")

# So weckt man ihn, wenn er gerade nicht mithört. Hört er schon mit, meint "Mach das Mikrofon an" das von Discord und geht an Claude (__main__._satz)
WIEDER_ZUHOEREN = re.compile(rf"^(?:(?:kannst|könntest)\s+du\s+|(?:can|could)\s+you\s+)?(?:(?:schalte?|mache?|stelle?|turn|switch)\s+)?(?:(?:das|dein|mein|the|your|my)\s+)?{_MIKRO}\s+(?:(?:wieder|back)\s+)*(?:an|ein|on|einschalten|anschalten|anmachen|einstellen|aktivieren)(?:\s+again)?$|"
                             rf"^(?:(?:aktiviere?|(?:turn|switch)\s+(?:back\s+)?on|unmute)\s+)(?:(?:das|dein|mein|the|your|my)\s+)?{_MIKRO}(?:\s+(?:wieder|again))?$|"
                             r"^(?:(?:du\s+(?:kannst|darfst|sollst)|kannst\s+du)\s+(?:mir\s+)?(?:wieder\s+)?(?:zuhören|mithören)|höre?\s+(?:mir\s+)?(?:wieder\s+)?(?:zu|mit)|(?:wieder\s+)?zuhören(?:\s+(?:an|ein))?|wach\s+(?:wieder\s+)?auf|aufwachen|"
                             r"(?:you\s+can\s+|start\s+)?listen(?:ing)?(?:\s+to\s+me)?(?:\s+again)?|wake\s+up)$")


def wieder_zuhoeren(text: str) -> bool:
    return bool(WIEDER_ZUHOEREN.match(" ".join(FUELLWOERTER.sub(" ", norm(text)).split())))


# "Schalte das Mikrofon bitte aus", "Schalte mein Mikro in Teams stumm", "Use the microphone to record": kein Name eines Geräts
KEIN_MIKRONAME = re.compile(r"^(?:für|zum|und|for|to|and|settings|einstellungen)\b|\b(?:an|aus|ein|auf|ab|zu|on|off|stumm|mute|leiser|lauter|quieter|louder)$")


def mikrofon_befehl(t: str, text: str) -> Befehl | None:
    """Welches Mikrofon er benutzt, und auf ein anderes wechseln. "Mikrofon an" und "aus" sind Schlafen und Aufwachen (oben)."""
    if MIKRO_WELCHES.match(t) or (m := MIKRO_FRAGE.match(t)) and all(w in MIKRO_FRAGE_FUELL for w in m["rest"].split()):
        return Befehl("mikrofon", text, ("welches",))
    if not (m := MIKRO_NIMM.match(t)) or KEIN_MIKRONAME.search(m["name"] or ""):
        return None
    return Befehl("mikrofon", text, ("neu",) if m["neu"] else ("standard",) if m["standard"] else ("name", m["name"]))


# Was es sonst nur im Menü der App gibt und nie eine Taste braucht: Es zeigt nur etwas
ZEIGT_NUR = frozenset({"protokoll", "einstellungen", "fenster:start", "fenster:zuletzt", "bericht", "ordner"})


def nur_mit_taste(b: Befehl, einstellungen: bool = True) -> str:
    """Darf dieser feste Befehl nur mit gehaltener Sprechtaste, getippt oder aus dem Menü kommen? '' (nein), "immer" oder
    "einstellung". Immer: ohne Weckwort zuhören, auf die bezahlte API umstellen (auch die Helfer), alles beenden, Zahlwörter-Sperre
    aus. Was nur sicherer macht (Zahlwörter-Sperre an, nur noch auf das Weckwort oder die Taste), geht immer."""
    if b.art == "mehrere":
        gruende = [nur_mit_taste(t, einstellungen) for t in b.teile]
        return "immer" if "immer" in gruende else next((g for g in gruende if g), "")
    if b.art == "dauer":  # arbeitet lange allein: nie, weil ein Video "langer Auftrag" sagt
        return "immer"
    if b.art == "ohr":
        return "immer" if b.teile[:1] in (("immer",), ("frei",)) else ""
    if (b.art in ("weg", "schwarm_weg") and b.teile[:1] == ("api",)) or (b.art == "beenden" and b.teile[:1] == ("alles",)):
        return "immer"
    if b.art == "ordner":  # liest Dateien und gibt Teile davon an Claude; hat er den Ordner schon einmal bestätigt, genügt der Satz (alltag._stufe)
        return "immer" if b.teile[:1] == ("an",) else ""
    if b.art == "ablauf":  # zuschauen und dazulernen nur, wenn es wirklich der Nutzer ist
        return "immer" if b.teile[:1] and b.teile[0] in ("lernen", "erklaeren", "merken", "weg", "zurueck") else ""
    if b.art == "gewohnheit":  # gilt für alles Weitere
        return "" if b.teile[:1] == ("liste",) else "immer"
    if b.art == "chat":  # liest einen fremden Verlauf mit oder schreibt dem Chat; auflisten und trennen gehen immer
        return "immer" if b.teile[:1] and b.teile[0] in ("an", "sag", "frag") else ""
    if b.art == "persistent":  # an nur vom Nutzer selbst, aus geht immer
        return "immer" if b.teile[:1] == ("an",) else ""
    if b.art == "zahlwoerter":
        return "immer" if b.teile[:1] == ("aus",) else ""
    if b.art == "karten":  # wieder mehr Karten zu zeigen, macht es nur sicherer
        return "immer" if b.teile[:1] == ("wichtig",) else ""
    if b.art == "mikrofon" and b.teile[:1] == ("welches",):
        return ""
    if b.art == "eigene" and b.teile[0] in ZEIGT_NUR:
        return ""
    if b.art == "pruefdich" and b.teile[:1] == ("zeigen",):  # nur der Ordner; prüfen braucht Maus und Bildschirm
        return ""
    if b.art == "denken" and b.teile[1:] != ("immer",):  # geht von selbst wieder vorbei
        return ""
    if b.art == "stimme":
        from .stimmen import ohne_taste
        if ohne_taste(b.teile):
            return ""
    return "einstellung" if einstellungen and b.art in NUR_TASTE else ""


def stellt_um(b: Befehl) -> bool:
    """Gilt danach etwas anders als bisher, auch morgen noch, oder beginnt die Einrichtung oder eine Hörprobe, nach der er wählt? Mit seinem Namen darf das meiste davon (nur_mit_taste), nach einem Satz ohne Namen (wichtig.FREI) nichts. Schlafen gehört
    nicht dazu: Wer das Mikrofon ausschaltet, soll es gleich aus haben."""
    if b.art == "mehrere":
        return any(stellt_um(t) for t in b.teile)
    return b.art in ("ohr", "karten", "zahlwoerter", "persistent", "aussehen", "groesse", "einrichtung") or b.art == "stimme" and b.teile[:1] != ("welche",)


def nur_echte_taste(b: Befehl) -> bool:
    """Was auch bei "Karten: Nur bei Wichtigem" nie über seinen Namen geht, sondern nur mit gehaltener Taste, getippt oder angeklickt: "Hör immer zu", auf die API umstellen,
    einen Chat verbinden, alles beenden, Seiten zum Bezahlen freigeben, diese Einstellung selbst."""
    if b.art == "mehrere":
        return any(nur_echte_taste(t) for t in b.teile)
    return b.art in ("ohr", "weg", "schwarm_weg", "chat", "karten", "beenden", "zahlwoerter") and nur_mit_taste(b) == "immer"


def ist_dauer(text: str) -> bool:
    return verstehe(text).art == "dauer"


# "Now take it apart", "Und jetzt zoom auf die Turbine": So redet man, wenn man an der Tafel etwas nacheinander will
VORWEG = re.compile(r"^(?:(?:und|and|so|okay|ok|gut|good|great|super|perfekt|perfect|jetzt|now|nun|dann|then|als\s+nächstes|next)\s+)+")


_DAS = frozenset("das es die den sie alles it that this".split())


def _verhoert(t: str, menge) -> bool:
    """Ein Hörfehler von einem dieser Befehle? Jedes Wort muss für sich ähnlich sein. Nur als Ganzes verglichen lag "Teil den Bildschirm" neben "wisch den Bildschirm", "Ausführen"
    neben "aufhören" und "Wie bitte?" (ohne das Füllwort) neben "wipe": Dann war die Tafel weg."""
    w = [x for x in t.split() if x != "du"]  # "Mach du das weg"

    def nah(a: str, b: str) -> bool:
        return a == b or {a, b} <= _DAS or difflib.SequenceMatcher(None, a, b).ratio() >= (0.88 if len(w) == 1 else 0.7)
    return any(len(s.split()) == len(w) and all(map(nah, w, s.split())) for s in difflib.get_close_matches(" ".join(w), list(menge), n=5, cutoff=0.82))


def verstehe(text: str, kennt_ziel=lambda name: False, weckwoerter=()) -> Befehl:
    """weckwoerter: [ohr] weckwoerter; "Nur noch auf <Weckwort>" gilt dann für jedes eingestellte Weckwort."""
    t = schirme.hauptbildschirm(norm(text))
    if not t:
        return Befehl("leer")
    # Ganz vorn: "Sag dem Chat, er soll auf Opus wechseln" stellt hier nichts um, der Rest gehört dem Chat
    if (teile := chat_befehl((ohne_weckwort(text, weckwoerter) if weckwoerter else None) or text)) is not None:
        return Befehl("chat", text, teile)
    ohne = (ohne_weckwort(text, weckwoerter) if weckwoerter else None) or text
    if (teile := namen.verstanden(ohne, norm(ohne))) is not None:  # "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir"
        return Befehl("name", text, teile)
    if namen.RICHTE_EIN.match(norm(ohne)):  # "Richte dich neu ein"
        return Befehl("einrichtung", text)
    if stufe := denkt_immer(norm((ohne_weckwort(text, weckwoerter) if weckwoerter else None) or text)):  # vor "Ab jetzt immer ..." (gewohnheit)
        return Befehl("denken", text, (stufe, "immer"))
    if t in SCHWARM_ZU:
        return Befehl("schwarm_zu", text)
    if m := SCHWARM_MODELL.match(t):
        return Befehl("schwarm_modell", text, (m[1] or m[2] or m[3],))
    if m := SCHWARM_WEG.match(t):
        w = m[1].replace(" ", "")
        weg = {"abonnement": "abo", "obo": "abo", "guthaben": "api", "antigravity": "agy"}.get(w, w)
        return Befehl("schwarm_weg", text, (weg,))
    m = SCHWARM.match(text)
    if m and (m["trenner"] or not KEIN_SCHWARM.match(m["auftrag"])):  # vor allen anderen: "Schwarm, geh auf opus.com" wechselt kein Modell
        rest = norm(m["auftrag"])
        if rest in STOPP:  # "Schwarm, stopp" startet keinen Schwarm
            return Befehl("stopp", text)
        if rest in SCHWARM_ZU_WORT:
            return Befehl("schwarm_zu", text)
        return Befehl("schwarm", text, (m["auftrag"].strip(),))
    if BLEIB_DRAN.match(b := re.sub(r"\b(bleib(?:e|en sie)?) (?:bitte|einfach|jetzt|mal) ", r"\1 ", norm(ohne_weckwort(text, weckwoerter) or text) if weckwoerter else t)):
        ziel = re.search(r"\b(?:bis|until|till)\b.*", b)  # "..., bis du die Rechnung hast": Läuft nichts und lief nichts, ist das der Auftrag
        return Befehl("bleib", text, (ziel[0],) if ziel and not all(w in _BIS_FUELL for w in ziel[0].split()) else ())
    if DAUER_WEITER.match(re.sub(r"^(?:hey )?(?:morph|dirigent) ", "", t)):
        return Befehl("dauer", text, ("", "weiter"))
    if (m := DAUER.match(ohne_weckwort(text, weckwoerter) or text if weckwoerter else text)):
        rest = norm(m["auftrag"])
        if rest in STOPP or rest in DAUER_ENDE:
            return Befehl("stopp", text)
        if rest in DAUER_FORT:
            return Befehl("dauer", text, ("", "weiter"))
        # ohne Satzzeichen (die Erkennung lässt sie manchmal weg) nur, wenn wirklich ein Auftrag folgt: "Long task manager öffnen" ist keiner
        bleib = m["t2"] is not None
        if (bleib or m["t3"] is not None) and re.match(r"(?:bis|until|till)\b", rest):  # "Bleib dran, bis du die Rechnung hast": auch das meint, woran er gerade ist
            return Befehl("bleib", text, (m["auftrag"].strip(),))
        if rest and (m["t1"] or m["t2"] or m["t3"] or (len(rest.split()) >= (3 if bleib else 2) and not KEIN_DAUER.match(m["auftrag"]))):
            return Befehl("dauer", text, (re.sub(r"^und\s+", "", m["auftrag"].strip()) if bleib else m["auftrag"].strip(), "neu"))
        if not bleib and m["t3"] is None and not KEIN_DAUER.match(m["auftrag"]):  # "Langer Auftrag Fotos": nachfragen statt als gewöhnlichen Auftrag ausführen
            return Befehl("dauer", text, ("", "neu"))
    if (wie := beenden(text)) is not None:  # vor "Beende Paint" (schliessen)
        return Befehl("beenden", text, (wie,))
    if (b := mikrofon_befehl(t, text)) is not None:
        return b
    if STOPPUHR_AN.match(t) or STOPPUHR_AUS.match(t):  # vor "Mach ... zu" (schliessen) und den Hörfehlern von "Stopp"
        return Befehl("stoppuhr", text, ("an" if STOPPUHR_AN.match(t) else "aus",))
    rest = ohne_weckwort(text, weckwoerter) if weckwoerter else None  # mit Sprechtaste oder getippt bleibt das Weckwort davor
    for u in (t, norm(rest)) if rest else (t,):
        if (b := tolerant(u, text)) is not None:  # Hörfehler und Sprachmix: "Stoppuch an", "Stopp Buch aus", "Video Modus on"
            return b
        if (b := arbeitsschirm(u, text)) is not None:  # "Arbeite auf dem linken Bildschirm" / "Work on the left screen"
            return b
        if wohin := schirme.geh_befehl(u):  # "Geh weg", "Get off my monitor", "Geh auf den anderen Bildschirm", "Komm zurück"
            return Befehl("abseits", text, (wohin,))
    if KARTEN_WICHTIG.match(n := norm(ohne)) or KARTEN_IMMER.match(n):
        return Befehl("karten", text, ("wichtig" if KARTEN_WICHTIG.match(n) else "immer",))
    if ZAHLWOERTER_AUS.match(t) or ZAHLWOERTER_AN.match(t):
        return Befehl("zahlwoerter", text, ("aus" if ZAHLWOERTER_AUS.match(t) else "an",))
    if ton := aussehen(re.sub(r"\s+", " ", FUELLWOERTER.sub(" ", t)).strip()):  # vor "Zeig die Tafel ..." und "Mach ..."
        return Befehl("aussehen", text, (ton,))
    if gross := groesse(re.sub(r"\s+", " ", FUELLWOERTER.sub(" ", t)).strip()):
        return Befehl("groesse", text, gross)
    if VIDEOMODUS_AUS.match(t) or VIDEOMODUS_AN.match(t):  # vor "Mach ... aus" und "Starte ..." (öffnen)
        return Befehl("videomodus", text, ("aus" if VIDEOMODUS_AUS.match(t) else "an",))
    if (b := englisch(t, text, kennt_ziel, weckwoerter)) is not None:  # englische feste Befehle, unabhängig von [ohr] sprache
        return b
    t = re.sub(r"\s+", " ", FUELLWOERTER.sub(" ", t)).strip() or t  # "Wechsel bitte auf Sonnet" wie "Wechsel auf Sonnet"
    if ZEIT_LASSEN.match(t):
        return Befehl("denken", text, ("high",))
    from .stimmen import verstanden
    if (teile := verstanden(t)) is not None:  # "Lass mich andere Stimmen hören", "Sprich langsamer"; "Schneller!" allein gilt dem Auftrag
        return Befehl("stimme", text, teile)
    if re.search(r" (?:und|and) ", t) and len(t.split()) <= 14:  # "Schalte auf das Privatkonto und auf Opus": jede Einstellung für sich (21.12.)
        teile = [verstehe(s, kennt_ziel) for s in re.split(r"\s+(?:und|and)\s+", t) if s.strip()]
        if len(teile) >= 2 and all(b.art in EINSTELLUNGEN for b in teile):
            return Befehl("mehrere", text, tuple(teile))
    if (b := wissen(text, t)) is not None:
        return b
    ohne_fuell = re.sub(r"\s+", " ", FUELLWOERTER.sub(" ", t)).strip()
    if OHR_FREI.match(t) or OHR_FREI_AUS.match(t):
        return Befehl("ohr", text, ("frei" if OHR_FREI.match(t) else "morph",))
    if ZUHOEREN_AUS.match(ohne_fuell):
        return Befehl("ohr", text, ("morph",))
    if ZUHOEREN_AN.match(ohne_fuell):
        return Befehl("ohr", text, ("immer",))
    if IMMER_DRAN.match(t):
        return Befehl("persistent", text, ("an",))
    if m := PERSISTENT.match(t):
        aus = m["da"] or m["d"] or (m["w"] or m["v"] or "an") in ("aus", "ab", "off", "ausschalten", "deaktivieren", "beenden")
        return Befehl("persistent", text, ("aus" if aus else "an",))
    if PRUEF_DICH.match(t) or PRUEF_BERICHT.match(t):
        return Befehl("pruefdich", text, ("los" if PRUEF_DICH.match(t) else "zeigen",))
    if SPEICHER.match(t):
        return Befehl("speicher", text)
    if SPEICHER_WARUM.match(t):
        return Befehl("speicher", text, ("warum",))
    if kopie := kopie_befehl(t):
        return Befehl("kopie", text, kopie)
    if b := schirme.befehl(t, kennt_ziel):  # "Tafel auf den anderen Bildschirm", "Schieb Brave auf den linken Bildschirm"
        return Befehl(b[0], text, b[1])
    if tafel := tafel_befehl(t):
        return Befehl("tafel", text, tafel)
    if raum := raum_befehl(t, norm(text)) or raum_befehl(VORWEG.sub("", t), VORWEG.sub("", norm(text))):
        return Befehl("raum", text, raum)
    for muster, was in ((ZETTEL_WEG, "weg"), (ZETTEL_ZURUECK, "zurueck")):
        if t not in ZETTEL_AUS and (m := muster.match(t)):
            return Befehl("zettel", text, (was, next((g.strip() for g in m.groupdict().values() if g and g.strip()), "")))
    if t in ZETTEL_AUS or t in ZETTEL_AN:
        return Befehl("zettel", text, ("aus" if t in ZETTEL_AUS else "an",))
    for menge, art in ((STOPP, "stopp"), (WEITER, "weiter"), (SCHLAF, "schlaf"), (WISCHEN, "wischen"), (VORLESEN, "vorlesen")):
        if t in menge:
            return Befehl(art, text)
    if WISCHEN_TAFEL.match(t):
        return Befehl("wischen", text)
    if VORLESEN_MUSTER.match(t):
        return Befehl("vorlesen", text)
    if OHR_IMMER.match(t):
        return Befehl("ohr", text, ("immer",))
    weck = [re.escape(norm(w)) for w in weckwoerter if norm(w)]
    if OHR_TASTE.match(t):
        return Befehl("ohr", text, ("taste",))
    if OHR_WECKWORT.match(t) or (weck and OHR_WECKWORT.match(re.sub(r"\b(?:" + "|".join(weck) + r")\b", "weckwort", t))):
        return Befehl("ohr", text, ("morph",))
    if KOSTEN.match(t):
        return Befehl("kosten", text)
    if KONTINGENT.match(t):
        return Befehl("kontingent", text)
    if stufe := denkstufe(t):
        return Befehl("denken", text, (stufe,))
    if m := DENKEN.match(t):
        wort = m[1] or m[2]
        return Befehl("denken", text, ("low" if wort.startswith(("schnell", "weniger")) else "high",))
    if m := MODELL.match(FABEL.sub("fable", re.sub(r"\b(?:sonet|sonnett)\b", "sonnet", t))):
        return Befehl("modell", text, (genaues_modell(t, m[1] or m[2]),))
    if len(t.split()) <= 9 and not re.match(r"(?:wie|was|how|what|öffne|zeig)\b", t) and re.search(rf"\b(?:{KONTO_VORSILBE})?(?:konto|account)\b", t):  # "zweite Konto", "private Konto", "Privatkonto"; nie "Bankkonto"
        if re.search(rf"\b(?:{ZWEIT_WORT})\b", t):
            from .konfig import ZWEITKONTO
            return Befehl("konto", text, (ZWEITKONTO,))
        if re.search(r"\b(privat\w*|mein\w*|max|eigen\w*|normal\w*)\b", t):
            return Befehl("konto", text, ("privat",))
    kurz_genug = len(t.split()) <= 9 and UMSTELLEN.search(t) and \
        not re.search(r"\b(browser|chrome|brave|edge|firefox|claude fenster|webseite|im fenster|doku\w*|docs|referenz|seite)\b", t)  # dann ist ein anderes Programm gemeint
    if kurz_genug and (m := re.search(r"\b(opus|sonnet|haiku)\b|\b(?:auf|mit|nimm|nehmen sie|benutze|verwende)\s+(?:das\s+)?(?:modell\s+)?(fable)$", t)) and not re.search(r"\b(abo|api|lokal)\b", t):
        return Befehl("modell", text, (genaues_modell(t, m[1] or m[2]),))
    if kurz_genug and (m := re.search(r"\b(abo|abos|obo|aufs abo|abonnement|api|lokal|lokale|ollama)\b", t)):
        w = m[1].replace("aufs ", "")
        return Befehl("weg", text, ("api" if w == "api" else "lokal" if w in ("lokal", "lokale", "ollama") else "abo",))
    if m := SCHNELL.match(t):
        return Befehl("schnell", text, ("aus" if (m[1] or m[2]) in ("aus", "ab", "off", "ausschalten", "abschalten") else "an",))
    if m := WEG.match(t):
        return Befehl("weg", text, ("api" if m[1] in ("api", "schlüssel") else "lokal" if m[1] in ("lokal", "ollama") else "abo",))
    if 5 <= len(t) <= 25:  # Hörfehler bei kurzen Befehlen ("lese vor", "stop halt")
        for menge, art in ((STOPP - _STOPP_HOEFLICH, "stopp"), (WISCHEN, "wischen"), (VORLESEN, "vorlesen")):
            if _verhoert(t, menge):
                return Befehl(art, text)
    if (m := SCHLIESSEN.match(t)) and (t.startswith(("schliess", "schließ", "beende")) or t.endswith(" zu")) \
            and " und " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("schliessen", text, (m[1],))
    if (m := LINKS_RECHTS.match(t)) and kennt_ziel(m[1]) and kennt_ziel(m[2]):
        return Befehl("anordnen", text, (m[1], m[2]))
    if (b := ordnen(t, kennt_ziel)) is not None:
        return Befehl(b.art, text, b.teile)
    if (m := OEFFNEN.match(t)) and " und " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("oeffnen", text, (m[1],))
    if (m := re.match(r"^kannst du (?:den |die |das )?(.+?) (?:öffnen|aufmachen)$", t)) and kennt_ziel(m[1]):
        return Befehl("oeffnen", text, (m[1],))
    if (m := re.match(r"^(?:can|could) you (.+)$", t)) and (b := verstehe(m[1], kennt_ziel)).art in ("denken", "tafel", "raum", "kopie", "zettel", "persistent", "modell", "oeffnen", "videomodus", "stoppuhr"):
        return Befehl(b.art, text, b.teile)
    if (b := alltag(t, text, kennt_ziel)) is not None:
        return b
    from .absicht import befehl
    if (b := befehl(t, text)) is not None:  # in seinen eigenen Worten, ohne einen Namen dafür: "Ich nehme jetzt auf", "Was kannst du hier?"
        return b
    if rest and (b := verstehe(rest, kennt_ziel)).art != "frei":  # mit Sprechtaste bleibt "Morph" davor
        return Befehl(b.art, text, b.teile)
    if zoom := zoom_befehl(t) or zoom_befehl(VORWEG.sub("", t)):
        return Befehl("raum", text, zoom)
    from .sofort import befehl as handgriff
    if (teile := handgriff(t, kennt_ziel)) is not None:  # ganz zuletzt: Was schon etwas anderes heisst, bleibt es
        return Befehl("sofort", text, teile)
    return Befehl("frei", text)
