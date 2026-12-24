"""Was der Nutzer meint, ohne dass er wissen muss, wie es heisst: nur Sprache, kein Fenster, keine Datei, kein Claude.

"Was steht in meinen Unterlagen zu ...", "Warum hast du das gemacht?", "Was kannst du hier?", "Ich nehme jetzt auf", "Nein, mach du das". Jede Funktion
nimmt einen Satz und sagt, ob er sicher so gemeint ist. Was nur ähnlich klingt ("Schick Tim meine Unterlagen", "Ich nehme das Paket auf", "Wo ändere ich
mein Leben"), ist ein gewöhnlicher Auftrag: Im Zweifel geht der Satz an Claude, denn ein falscher Treffer kostet den Nutzer seinen Auftrag, ein
verpasster nur zwei Sekunden. Geprüft an tests/saetze.tsv und tests/test_ohnemodi.py. Was daraus wird, entscheidet ohnemodi.py.
"""
from __future__ import annotations

import re
from typing import NamedTuple

from .fuehrung import soll_selbst
from .weiche import Befehl, norm


def _voll(*muster: str) -> re.Pattern:
    """Nur der ganze Satz."""
    return re.compile("|".join(rf"^(?:{m})$" for m in muster))


# -- "Warum hast du das gemacht?", "Was hast du eben gemacht?" --------------------------------------------------------------------------------
_G = r"(?:\s+(?:denn|eigentlich|gerade|vorhin|da|hier|so|genau|nun|schon|wieder|überhaupt|just|now|right|there|here|actually))*"
TAT = {"gemacht": "", "getan": "", "geöffnet": "oeffnen", "aufgemacht": "oeffnen", "gestartet": "oeffnen", "geschlossen": "schliessen", "zugemacht": "schliessen", "beendet": "schliessen",
       "geklickt": "klicken", "draufgeklickt": "klicken", "angeklickt": "klicken", "gedrückt": "klicken", "getippt": "tippen", "eingetippt": "tippen", "eingegeben": "tippen", "verschoben": "legen", "gelegt": "legen",
       "hingelegt": "legen", "gestellt": "legen", "hingestellt": "legen", "angeordnet": "legen", "gescrollt": "rollen", "eingefügt": "einfuegen", "kopiert": "einfuegen",
       "do": "", "open": "oeffnen", "start": "oeffnen", "close": "schliessen", "quit": "schliessen", "click": "klicken", "press": "klicken", "type": "tippen", "enter": "tippen",
       "move": "legen", "arrange": "legen", "put": "legen", "scroll": "rollen", "paste": "einfuegen", "copy": "einfuegen"}
_DE_TAT = "|".join(w for w in TAT if w.startswith("ge") or re.match(r"(?:auf|zu|be|an|ein|ver|hin|kop|drauf)", w))
_EN_TAT = "do|open|start|close|quit|click|press|type|enter|move|arrange|put|scroll|paste|copy"
_VORAN = r"(?:(?:und|aber|hey|and|but|ok|okay)\s+)?"
WARUM_GETAN = _voll(rf"{_VORAN}(?:warum|wieso|weshalb|wozu)\s+hast\s+du{_G}(?:\s+(?P<was>.{{1,60}}?))?{_G}\s+(?P<tat>{_DE_TAT})",
                    rf"{_VORAN}why\s+(?:did|have)\s+you{_G}\s+(?P<tat_en>{_EN_TAT})(?:\s+(?P<was_en>.{{1,60}}?))?",
                    rf"{_VORAN}(?:warum|wieso|weshalb|wozu)\s+(?:machst|tust)\s+du{_G}\s+(?:das|es|dies){_G}", rf"{_VORAN}why\s+are\s+you{_G}\s+doing\s+(?:that|this|it){_G}")
WAS_GETAN = _voll(rf"{_VORAN}was\s+hast\s+du{_G}(?:\s+alles)?{_G}\s+(?:gemacht|getan)", rf"{_VORAN}what\s+(?:did\s+you{_G}\s+do|have\s+you{_G}\s+done){_G}")
WARUM_ENDE = _voll(rf"{_VORAN}(?:warum|wieso|weshalb)\s+(?:hast\s+du{_G}\s+(?:aufgehört|angehalten|gestoppt|abgebrochen)|bist\s+du{_G}\s+stehen\s?geblieben)", rf"{_VORAN}why\s+did\s+you{_G}\s+(?:stop|quit|give\s+up)")
_VERNEINT = re.compile(r"\b(?:nicht|nichts|kein\w*|nie|niemals|not|no|nothing|never)\b")
_ES = frozenset("das es dies dieses diese den die der dem ein eine einen darauf drauf dort da hier fenster seite knopf programm feld text sowas etwas so was auf in ins im an that this it the a there here on window page button program app field "
                "to into gerade eben denn eigentlich".split())


def warum(t: str) -> tuple[str, str] | None:
    """(was für eine Handlung, welches Ding): "Warum hast du Word zugemacht?" ist ("schliessen", "word"), "Warum hast du das gemacht?" ("", ""), "Was hast
    du gemacht?" ("was", ""), "Warum hast du aufgehört?" ("ende", ""). t: norm(text)."""
    if WAS_GETAN.match(t):
        return "was", ""
    if WARUM_ENDE.match(t):
        return "ende", ""
    m = WARUM_GETAN.match(t)
    if m is None or _VERNEINT.search(t):
        return None
    was = m["was"] or m["was_en"] or ""
    return TAT.get(m["tat"] or m["tat_en"] or "", ""), " ".join(w for w in was.split() if w not in _ES)


# -- "Was kannst du hier?" --------------------------------------------------------------------------------------------------------------------
_HIER = r"(?:hier(?:\s?(?:bei|mit|drin|in))?|in\s+diesem\s+(?:fenster|programm)|mit\s+diesem\s+(?:fenster|programm)|damit)"
_MACHEN = r"(?:\s+(?:alles|so|für\s+mich|machen|tun|helfen|anstellen|denn))*"
WAS_HIER = _voll(rf"{_VORAN}was\s+(?:kannst|könntest)\s+du(?:\s+(?:mir|alles|so|denn|für\s+mich))*\s+{_HIER}{_MACHEN}", rf"{_VORAN}(?:wobei|womit|wie)\s+(?:kannst|könntest)\s+du\s+mir\s+{_HIER}\s+helfen", rf"was\s+geht\s+hier{_MACHEN}",
                 rf"{_VORAN}was\s+kann\s+ich\s+(?:dir\s+)?hier(?:\s+(?:alles|so))*\s+sagen", r"what\s+(?:else\s+)?can\s+you\s+do\s+(?:here|with\s+this|in\s+(?:here|this\s+(?:window|app|program)))(?:\s+for\s+me)?",
                 r"(?:what|how)\s+can\s+you\s+help\s+(?:me\s+)?(?:with\s+)?here", r"what\s+can\s+i\s+say\s+here")


# -- "Ich nehme jetzt auf", "Aufnahme fertig": der Videomodus -------------------------------------------------------------------------------------
_FILMT = r"(?:\s+(?:das|es|dich|alles|gleich|nun|hier|dabei|den\s+bildschirm|meinen\s+bildschirm|ein\s+video))*"
AUFNAHME_AN = _voll(rf"(?:(?:so|ok|okay|achtung)\s+)?(?:ich\s+nehme?|wir\s+nehmen){_FILMT}\s+auf", rf"(?:(?:so|ok|okay|achtung)\s+)?(?:ich\s+filme?|wir\s+filmen){_FILMT}", r"(?:die\s+)?aufnahme\s+(?:läuft|beginnt|startet)",
                    r"ich\s+(?:mache?|starte)\s+(?:gleich\s+|nun\s+)?eine?\s+(?:video|bildschirm\s?video|(?:bildschirm)?aufnahme)(?:\s+(?:davon|von\s+dir|vom\s+bildschirm))?",
                    r"(?:ok\s+|okay\s+)?(?:i\s?m|i\s+am|we\s?re|we\s+are)\s+(?:now\s+)?(?:recording|filming)(?:\s+(?:this|now|it|you|my\s+screen|the\s+screen))*", r"(?:the\s+)?recording\s+(?:has\s+|is\s+)?(?:started|running|on)")
AUFNAHME_AUS = _voll(r"(?:die\s+)?(?:aufnahme|bildschirmaufnahme|aufzeichnung)\s+(?:ist\s+)?(?:fertig|beendet|vorbei|zu\s+ende|im\s+kasten|gestoppt|aus)",
                     r"(?:ich\s+)?(?:bin\s+)?fertig\s+(?:mit\s+(?:der\s+aufnahme|(?:dem\s+)?(?:aufnehmen|filmen))|gefilmt|aufgenommen)", r"ich\s+bin\s+mit\s+(?:der\s+aufnahme|dem\s+(?:filmen|aufnehmen))\s+fertig",
                     r"ich\s+(?:nehme\s+(?:nun\s+)?nicht\s+mehr\s+auf|filme\s+(?:nun\s+)?nicht\s+mehr)", r"(?:the\s+)?recording\s+(?:is\s+)?(?:done|finished|over|stopped)",
                     r"(?:i\s?m\s+|i\s+am\s+|we\s?re\s+)?(?:done|finished)\s+(?:recording|filming)", r"(?:i|we)\s+(?:stopped|finished)\s+(?:recording|filming)")


# -- "Red nicht so viel" ----------------------------------------------------------------------------------------------------------------------
KNAPP_AN = _voll(r"(?:red|rede|sprich|quatsch|quatsche|laber|labere|erzähl|erzähle)\s+nicht\s+(?:immer\s+)?so\s+viel", r"(?:red|rede|sprich|quatsch|laber)\s+weniger", r"nicht\s+so\s+viel\s+(?:reden|quatschen|labern)", r"weniger\s+(?:reden|quatschen|labern)",
                 r"(?:fass|fasse|halt|halte)\s+dich\s+(?:kürzer|(?:ab\s+)?immer\s+kurz)", r"(?:antworte|antwort)\s+(?:ab\s+)?(?:kürzer|knapper)", r"(?:du\s+(?:redest|laberst|quatschst|erzählst))\s+(?:mir\s+)?(?:zu|so)\s+viel",
                 r"(?:talk|speak|say)\s+less", r"do\s?n\s?t\s+talk\s+so\s+much", r"you\s+talk\s+too\s+much", r"(?:give\s+me\s+)?shorter\s+answers", r"keep\s+(?:it|your\s+answers)\s+shorter")
KNAPP_AUS = _voll(r"(?:red|rede|sprich)\s+wieder\s+(?:mehr|normal|so\s+viel\s+wie\s+(?:vorher|sonst))", r"du\s+(?:darfst|kannst)\s+(?:ruhig\s+)?wieder\s+(?:mehr|normal)\s+(?:reden|sprechen|erzählen)", r"(?:antworte|erklär|erkläre)\s+wieder\s+(?:ausführlicher|normal|länger)",
                  r"(?:talk|speak)\s+(?:normally|more)\s+again", r"you\s+can\s+talk\s+more(?:\s+again)?", r"(?:give\s+me\s+)?longer\s+answers\s+again")

# -- Was bisher nur im Menü der App ging --------------------------------------------------------------------------------------------------------------
NEUSTART = _voll(r"(?:starte?|start)\s+dich(?:\s+(?:selbst|selber|ganz))?\s+neu", r"(?:mach|mache)\s+(?:bei\s+dir\s+)?(?:einen|nen|ein)\s+neustart\s+(?:von|bei)\s+dir", r"(?:mach|mache)\s+bei\s+dir\s+(?:einen|nen|ein)\s+neustart",
                 r"(?:dirigent|morph)\s+neu\s?starten", r"(?:restart|reboot)\s+yourself", r"start\s+yourself\s+(?:again|over|new)")
PROTOKOLL = _voll(r"(?:zeig|zeige|öffne|mach|mache)\s+(?:mir\s+)?dein\s+protokoll(?:\s?fenster)?(?:\s+(?:auf|an))?", r"(?:show|open)\s+(?:me\s+)?your\s+log(?:\s+window)?")  # "das Protokoll" ist eines am Bildschirm


# -- Unterlagen ---------------------------------------------------------------------------------------------------------------------------------
class Stoff(NamedTuple):
    vor: str  # "meinen Numerik-Unterlagen" -> Numerik
    nach: str  # "Unterlagen zu Analysis" -> Analysis; es kann auch die Frage sein: "zur QR-Zerlegung"
    mein: bool
    art: str  # "lernen": Mehr sagt der Satz nicht ("Lern mit meinen Unterlagen zu Analysis"); "fragen"


_STOFF = (r"(?:(?:vorlesungs|kurs|lern|uni|schul|prüfungs|studien)?[\s-]?unterlagen?|(?:vorlesungs)?s[ck]ript(?:e[ns]?|s|um)?|(?:vorlesungs)?folien|(?:kurs|vorlesungs|lern)materiali?(?:en)?|"
          r"(?:lecture|course|class)[\s-]notes|(?:course|study|lecture)[\s-](?:materials?|documents|slides)|documents|slides|script)")
_MEIN = r"(?:mein(?:e[nmrs]?)?|unser(?:e[nmr]?)?|my|our)"
_ARTIKEL = r"(?:dem|den|der|die|das|dieser|diesen|diesem|the|these|this)"
_EIGENSCHAFT = re.compile(r"^(?:(?:alten?|neuen?|ganzen?|eigenen?|gesamten?|vielen|own|old|new|whole|von|vom|der|dem|den|die|vorlesung|kurs|fach)[\s-]+)+|^(?:alten?|neuen?|ganzen?|eigenen?|own|old|new|whole)$", re.I)
_WO = r"(?P<wo>in|im|aus|auf|laut|nach|gemäss|mit|anhand|from|with|using|according\s+to|based\s+on|on)"
# "in meinen Numerik-Unterlagen zur QR-Zerlegung": Das Ding davor ist sicher ein Name, das danach vielleicht
STOFF = re.compile(rf"\b{_WO}\s+(?:(?P<mein>{_MEIN})\s+|{_ARTIKEL}\s+)?(?P<vor>(?:(?!(?:mir|uns|dir|{_MEIN}|in|im|aus|auf|mit|with|from|me)\s)[^\W_][\w.&+]*[\s-]+){{0,3}}?)(?P<stoff>{_STOFF})\b(?!-)(?:\s+(?:zu|zur|zum|von|vom|über|der|des|für|aus|on|about|for|of)\s+(?:(?:der|dem|den|die|das|the)\s+)?(?P<nach>[^,.;:!?]+))?", re.I)
STOFF_VORN = re.compile(rf"^\W*(?:und\s+|and\s+)?(?:was\s+sagen|was\s+sagt|was\s+meinen|what\s+do(?:es)?)\s+(?:(?P<mein>{_MEIN})\s+|{_ARTIKEL}\s+)(?P<vor>(?:[^\W_][\w.&+]*[\s-]+){{0,3}}?)(?P<stoff>{_STOFF})\b(?:\s+say)?(?:\s+(?:zu|zur|zum|über|about|on)\s+(?:(?:der|dem|den|die|das|the)\s+)?(?P<nach>[^,.;:!?]+))?", re.I)
# Damit fragt oder lernt man. Alles andere ("Öffne", "Schick", "Druck", "Leg", "Schreib") tut etwas mit den Dateien und bleibt ein Auftrag
_LERNT = re.compile(r"\b(?:was|wie|warum|wieso|wann|welche\w*|wo\s+steht|steht|erklär\w*|versteh\w*|lern\w*|üb(?:e|en)?|frag\s+mich|abfragen|prüf\s+mich|fass\w*|zusammenfass\w*|such|suche|find|finde|schau|schaue|nachschauen|nachschlagen|schlag|definier\w*|beweis\w*|herleit\w*|leite|"
                    r"zeig\w*|rechne|lös|löse|what|how|why|when|which|where\s+does\s+it\s+say|explain|understand|learn|study|practi[cs]e|quiz|test\s+me|summari[sz]e|look|find|search|define|prove|derive|show)\b", re.I)
_TUT_ETWAS = re.compile(r"\b(?:öffne\w*|mach\w*|schick\w*|sende?|kopier\w*|verschieb\w*|lösch\w*|druck\w*|ausdruck\w*|lad|lade|herunterlad\w*|hochlad\w*|speicher\w*|leg|lege|ordne|räum\w*|sortier\w*|benenn\w*|stell|stelle|teil|teile|abgeben|schreib\w*|mail|tipp\w*|füg\w*|übersetz\w*|"
                        r"open|send|copy|move|delete|remove|print|download|upload|save|share|put|rename|write|mail|type|insert|translate|make|create|buy|kauf\w*|bestell\w*|vergiss|erinner\w*|remind)\b", re.I)
_LERNEN = re.compile(rf"^\W*(?:(?:ich\s+(?:will|möchte|muss)|lass\s+uns|kannst\s+du|komm|i\s+want\s+to|let\s?'?s|can\s+you)\s+)?(?:lern\w*|üb(?:e|en)?|studier\w*|learn|study|practi[cs]e)?\s*(?:mit\s+mir\s+|with\s+me\s+)?{STOFF.pattern}\s*(?:lernen|üben|studieren)?\W*$", re.I)
_LERNWORT = re.compile(r"\b(?:lern\w*|üb(?:e|en)|studier\w*|learn|study|practi[cs]e)\b", re.I)


# -- "Lade den ganzen Ordner" -----------------------------------------------------------------------------------------------------------------------
_ORDNER = r"(?:ordner|folder|verzeichnis|directory)"
_GANZ = r"(?:ganzen?|gesamten?|komplett(?:en?)?|vollständigen?|whole|entire|full|complete)"
_DEN = r"(?:den|diesen|dem|diesem|das|dieses|meinen?|meinem|unseren?|the|this|that|my|our)"
_EINFACH = r"(?:(?:mir|dir|dich|mal|bitte|jetzt|doch|einfach|noch|nochmals?|kurz|gleich|zuerst|please|just|now|again|first)\s+)*"
_WAS_DARIN = r"(?:(?:alles|alle\s+(?:dateien|unterlagen|dokumente|pdfs)|den\s+(?:ganzen\s+)?inhalt|everything|all(?:\s+(?:the\s+|of\s+the\s+)?(?:files|documents|contents|pdfs))?)\s+(?:aus|von|in|from|of)\s+)?"
_ORDNERNAME = r"[^\s,.;:!?][^,;:!?]{0,60}?"
_HINEIN = r"(?:\s+(?:(?:bitte|mal|jetzt|ganz|komplett|einmal|hier|please|now|completely|here)\s+)*(?:rein|hinein|herein|ein|durch|an|neu|nochmals?|hier|ganz|komplett|bitte|mal|in|up|again|here|now|please|completely))?"
_LADEN_VORN = re.compile(rf"^(?:(?:kannst|könntest|würdest)\s+du\s+|(?:can|could)\s+you\s+)?{_EINFACH}(?P<verb>lade?|lädst|lies|liest|les|nimm|hol|hole|schau|guck|sieh|geh|load|read|take|go|look)\s+{_EINFACH}(?:(?:up|in|through|at)\s+)?{_WAS_DARIN}"
                         rf"(?P<den>{_DEN})\s+(?P<ganz>{_GANZ}\s+)?(?P<vor>[^\s,.;:!?-]+(?:[\s-]+[^\s,.;:!?-]+){{0,2}}?[\s-]+)?{_ORDNER}(?:\s+(?:namens\s+|called\s+|named\s+)?(?P<nach>{_ORDNERNAME}))??(?P<hinein>{_HINEIN})\s*[.!?]*$", re.I)
_LADEN_HINTEN = re.compile(rf"^(?:(?:kannst|könntest|würdest)\s+du|ich\s+(?:will|möchte),?\s+dass\s+du|du\s+(?:sollst|kannst))\s+{_EINFACH}{_WAS_DARIN}(?P<den>{_DEN})\s+(?P<ganz>{_GANZ}\s+)?(?P<vor>[^\s,.;:!?-]+(?:[\s-]+[^\s,.;:!?-]+){{0,2}}?[\s-]+)?{_ORDNER}"
                           rf"(?:\s+(?P<nach>{_ORDNERNAME}))??\s+(?:{_EINFACH})(?:ganz\s+|komplett\s+)?(?:laden|lädst|lesen|liest|einlesen|einliest|reinladen|reinlädst|durchlesen|anschauen|ansehen)\s*[.!?]*$", re.I)
_LADEN_DAZU = re.compile(rf"^(?:öffne|open)\s+{_EINFACH}{_DEN}\s+(?:{_ORDNER}\s+(?P<nach>{_ORDNERNAME})|(?P<vor>[^\s,.;:!?-]+[\s-]+){_ORDNER})\s+(?:und|and)\s+(?:lies|lade?|read|load)\s+{_EINFACH}(?:alles|ihn|den\s+ganzen|everything|it(?:\s+all)?|all\s+of\s+it)(?:\s+(?:ein|durch|rein))?\s*[.!?]*$", re.I)
_KEIN_NAME = re.compile(r"(?:^|[\s-])(?:hoch|hinauf|runter|herunter|raus|heraus|weiter|vor|auf|in|ins|im|als|mit|und|oder|nach|zu|zum|zur|an|bei|für|aus|von|vom|on|onto|into|to|from|as|with|and|or|for|out|down|aloud|extension|erweiterung|projekt|project|posteingang|inbox|spam|"
                        r"mail\w*|e-?mails?|chat|git|repo|repository|vs|code)(?:$|[\s-])", re.I)


WEGLEGEN = _voll(rf"(?:vergiss|entlade|forget|unload|close|drop)\s+(?:den|die|diesen|the|this|that|my)\s+(?:{_GANZ}\s+)?(?:{_ORDNER}|unterlagen|documents)(?:\s+(?:wieder|again|now))?", rf"(?:leg|lege|pack|packe|nimm|tue?|put|take)\s+(?:den|die|the|my)\s+(?:{_ORDNER}|unterlagen|documents)\s+(?:wieder\s+)?(?:weg|away)")


def laden(text: str) -> tuple | None:
    """"Lade den ganzen Ordner", "Load the folder Numerics": ("an", Name, "ganz"), ohne Namen der, der offen ist oder im Explorer vorn liegt; ("an", "") für "diesen Ordner": immer der im Explorer; "diesen ganzen Ordner" wie "den ganzen Ordner". None: Das
    will er nicht. Hochladen, herunterladen und irgendwohin laden ist etwas anderes."""
    t = re.sub(r"^\W*(?:(?:hey\s+)?(?:morph|morph|dirigent)\W+)?(?:(?:bitte|please|ok|okay|also|so)\W+)*", "", " ".join(text.split()), flags=re.I)
    m = _LADEN_DAZU.match(t) or _LADEN_HINTEN.match(t) or _LADEN_VORN.match(t)
    if m is None:
        return None
    g = m.groupdict()
    name = " ".join(x for x in ((g.get("vor") or "").strip(" -"), (g.get("nach") or "").strip(" -\"'«»")) if x)
    if re.fullmatch(r"hier|here|da|dort|there|offenen?|open|aktuellen?|current|selben|same", name, re.I):
        name = ""
    verb, ganz = (g.get("verb") or "").lower(), bool(g.get("ganz")) or re.search(r"\b(?:alles|alle|everything|all)\b", t[:m.end()], re.I) is not None
    if _KEIN_NAME.search(name) or verb in ("schau", "guck", "sieh", "geh", "go", "look", "nimm", "hol", "hole", "take") and not ganz:  # "Schau dir den Ordner Downloads an" will vielleicht nur sehen, was darin liegt
        return None
    ganz = ganz or re.search(rf"\b(?:{_GANZ}|ganz|completely)\b", g.get("hinein") or "", re.I) is not None
    return ("an", "") if not name and not ganz and re.fullmatch(r"dies\w*|this|that", g.get("den") or "", re.I) else ("an", name, "ganz")


def fragt_nach_inhalt(text: str) -> bool:
    """Gleich nach "Lade den ganzen Ordner": eine Frage, auch mit einem Wort, das sonst etwas zu tun heisst ("Was muss ich bis Freitag abgeben?")."""
    return re.match(r"(?:(?:und|aber|ok|okay|gut|also|and|but|so)\s+)*(?:was|wie|warum|wieso|weshalb|wann|wo|welche\w*|wer|wem|wozu|worum|gibt\s+es|what|how|why|when|where|which|who|is\s+there|are\s+there)\b", norm(text)) is not None


def redet_vom_ordner(text: str) -> bool:
    """"Schreib mir eine Zusammenfassung vom Ordner": Will er etwas aus ihm? "Schick Tim den Ordner" tut nur etwas damit, dafür braucht niemand den Inhalt."""
    return re.search(rf"\b(?:{_ORDNER}|{_STOFF})\b", text, re.I) is not None and \
        re.search(r"\b(?:öffne\w*|schick\w*|sende?|mail\w*|kopier\w*|verschieb\w*|lösch\w*|druck\w*|lad|lade|speicher\w*|leg|lege|räum\w*|sortier\w*|benenn\w*|teil|teile|zip\w*|open|send|copy|move|delete|remove|print|download|upload|save|share|rename)\b", text, re.I) is None


def _name(roh: str) -> str:
    roh = roh.strip(" -–")
    while (kurz := _EIGENSCHAFT.sub("", roh).strip(" -–")) != roh:
        roh = kurz
    return roh


# "Skript" heisst für einen Informatiker beides. Vor diesen Namen ist es ein Programm, und "in Outlook Unterlagen suchen" sucht in Outlook
_PROGRAMM = re.compile(r"(?:^|[\s-])(?:python|powershell|bash|shell|batch|java|javascript|typescript|js|sql|matlab|perl|ruby|php|lua|build|deploy|test|setup|install|outlook|gmail|mail|mails|word|excel|powerpoint|onenote|notion|teams|slack|discord|whatsapp|chrome|firefox|edge|browser|"
                       r"internet|explorer|dropbox|onedrive|github|git|repo|terminal|vs|code)(?:$|[\s-])", re.I)
_SKRIPT = re.compile(r"\bs[ck]ript(?:e[ns]?|s|um)?\b", re.I)
_VORLESUNG = re.compile(r"\b(?:vorlesung\w*|kapitel\w*|kurs\w*|semester\w*|prüfung\w*|klausur\w*|serie|übungsserie|übungsblatt|dozent\w*|professor\w*|prof|uni|fach|theorem\w*|lemma|satz\s+von|beweis\w*|lerne?n?|lecture\w*|chapter|course|exam|professor|learn|study|proof)\b", re.I)
_CODE = re.compile(r"\b(?:fehler\w*|bug\w*|zeile\w*|funktion\w*|variable\w*|schleife\w*|methode\w*|klasse|import\w*|syntax|läuft|laufen|stürzt|abstürz\w*|bricht|exception|absturz|debug\w*|programm\w*|error\w*|line|function\w*|loop\w*|crash\w*|runs?|running|class|method|code)\b", re.I)


def meint_bildschirm(text: str, vor_code: bool, offen: bool = False) -> bool:
    """Meint "Skript" das Programm am Bildschirm, nicht das Skript einer Vorlesung? vor_code: Vorn liegt ein Editor oder Terminal. offen: Er lernt gerade mit einem Ordner."""
    if _VORLESUNG.search(text):
        return False
    skript, code = bool(_SKRIPT.search(text)), bool(_CODE.search(text))
    return vor_code and (skript or code and not re.search(_STOFF, text, re.I)) or not offen and skript and code


def sicher(text: str) -> bool:
    """Sind es ohne Zweifel seine Unterlagen? Nur dann sucht er auf der Platte oder fragt nach dem Ordner; sonst gilt nur, was er schon kennt."""
    return bool(_VORLESUNG.search(text)) or (s := stoff(text)) is not None and (s.mein or bool(s.vor))


# "Was steht im Ordner Numerik zur Kondition?", "Fass mir den Ordner Numerik zusammen": nur, wo es um den Inhalt geht, nie darum, welche Dateien dort liegen
_IM_ORDNER = re.compile(rf"^\W*(?:(?:was|what)\s+(?:steht|sagt|does\s+it\s+say)\s+(?:(?:da|genau|alles)\s+)*(?:im|in\s+(?:dem|meinem|the|my))|(?:fass\w*|erklär\w*|summari[sz]e|explain)\s+(?:(?:mir|bitte|mal|me|kurz)\s+)*(?P<den>den|the|my|meinen))\s+(?:ganzen\s+|whole\s+)?{_ORDNER}\s+"
                        rf"(?P<vor>{_ORDNERNAME})(?:\s+(?:zu|zur|zum|über|von|vom|about|on)\s+(?:(?:der|dem|den|die|das|the)\s+)?(?P<nach>[^,;:!?]+?))?(?P<zus>\s+zusammen)?\s*[.!?]*$", re.I)


def stoff(text: str) -> Stoff | None:
    """Fragt oder lernt er mit seinen Unterlagen? Sonst None."""
    text = " ".join(text.split())
    if (m := _IM_ORDNER.match(text)) and not _TUT_ETWAS.search(text) and not _KEIN_NAME.search(m["vor"]) and (m["den"] is None or m["zus"] or not re.match(r"\W*fass", text, re.I)):
        return Stoff(m["vor"].strip("\"'«» "), m["nach"] or "", True, "fragen")
    if len(text.split()) > 40 or not re.search(_STOFF, text, re.I) or _TUT_ETWAS.search(text):
        return None
    m = STOFF_VORN.search(text) or STOFF.search(text)
    if m is None:
        return None
    if _PROGRAMM.search(m["vor"] or ""):
        return None
    vor, nach, mein = _name(m["vor"] or ""), _name(m["nach"] or ""), bool(m["mein"])
    nach = re.split(r"\s+(?:was|wie|warum|wo|wann|ob|dass|und|nach|steht|lernen|üben|erklären|durchgehen|what|how|why|if|and|says?)\b", nach, maxsplit=1)[0].strip()
    if (m.groupdict().get("wo") or "").lower() in ("auf", "on") and not (vor or mein):  # "Was steht auf den Folien?" meint die am Bildschirm
        return None
    if _LERNWORT.search(text) and _LERNEN.match(text):
        return Stoff(vor, nach, mein, "lernen")
    return Stoff(vor, nach, mein, "fragen") if _LERNT.search(text) else None


# Gehört der nächste Satz noch zum Lernen? Nur eine Frage oder eine Bitte um eine Erklärung, nie etwas, das am PC zu tun ist
_FRAGE = re.compile(r"^(?:(?:und|aber|ok|okay|gut|also|dann|jetzt|and|but|so|then|now)\s+)*(?:was|wie|warum|wieso|weshalb|wann|wo|welche\w*|wer|wozu|gibt|gilt|ist|sind|kann|kannst\s+du\s+(?:mir\s+)?(?:das|die|den|ein|eine)|stimmt|erklär\w*|zeig\w*|zeichne\w*|beweis\w*|rechne|definier\w*|leite|fass|frag|gib|noch|"
                    r"nochmals?|genauer|weiter|what|how|why|when|where|which|who|is|are|does|do|can|explain|show|draw|prove|define|derive|summari[sz]e|quiz|give|more|again|another)\b")
_ANSCHLUSS = re.compile(r"^(?:und|aber|warum|wieso|weshalb|noch|nochmals?|genauer|weiter|wozu|and|but|why|more|again|another|give\s+me\s+(?:an?|another)\s+example|gib\s+mir\s+(?:ein|noch\s+ein)\s+beispiel|frag\s+mich|quiz\s+me)\b")


def fragt_weiter(text: str) -> str:
    """"frage" (könnte um den Stoff gehen, die Wörter entscheiden), "anschluss" (kurz, ohne eigenes Thema: "Und warum?") oder ""."""
    t = norm(text)
    if _TUT_ETWAS.search(re.sub(r"\b(?:mach\w*|make)\b", "", text)) or not (_FRAGE.match(t) or _ANSCHLUSS.match(t)):
        return ""
    return "anschluss" if len(t.split()) <= 7 and _ANSCHLUSS.match(t) else "frage"


# -- Zeigen oder tun -------------------------------------------------------------------------------------------------------------------------------
_ICH = r"(?:ich|man|i|you)"
_STELLT = r"(?:änder|ändere|ändert|verstell|verstelle|verstellt|aktiviere|aktiviert|deaktiviere|deaktiviert|formatiere|formatiert|exportiere|exportiert|importiere|importiert|klick|klicke|klickt|drück|drücke|drückt)"
_TRENNT = r"(?:stell|stelle|stellt|schalt|schalte|schaltet)"  # nur mit "um", "ein", "aus" am Schluss: "Wo stelle ich mein Auto ab?"
_STELLEN = r"(?:\w*klicken|\w*drücken|ändern|einstellen|umstellen|verstellen|\w*schalten|aktivieren|deaktivieren|eintippen|eingeben|hochladen|herunterladen|exportieren|importieren|hinzufügen|einfügen|auswählen|anpassen|umbenennen|konfigurieren)"
_TEIL = r"(?:einstellung\w*|knopf|button|menü|menu|option\w*|schalter|funktion|symbol|reiter|leiste|werkzeugleiste|settings?|toggle|switch|icon|toolbar)"
_EN_STELLT = r"(?:click|press|change|set|adjust|enable|disable|turn\s+(?:on|off)|switch\s+(?:on|off|to)|export|import|format|upload|download|find\s+the\s+[\w ]*(?:setting|settings|button|menu|option|toggle))"
_WO_WIE = rf"(?:wo|wie)\s+(?:{_ICH}\s+)?(?:genau\s+)?"
_KLICKT = rf"(?:(?:{_STELLT})\s+{_ICH}\b.*|(?:{_TRENNT})\s+{_ICH}\b.*\b(?:um|ein|aus|an|höher|tiefer|lauter|leiser|heller|dunkler)|(?:muss|kann|soll|könnte|müsste)\s+{_ICH}\b.*\b{_STELLEN}(?:\s+(?:muss|kann))?|(?:finde?|sehe|seh|ist|sind)\s+(?:{_ICH}\s+)?(?:hier\s+)?(?:der|die|das|den)\s+(?:[\w-]+\s+)?{_TEIL}(?:\s+.*)?)"
_NEBENSATZ = rf"(?:wo|wie)\s+(?:genau\s+)?(?:{_ICH}\b.*\b(?:{_STELLT}|\w*(?:stelle|stellt|schalte|schaltet)|{_STELLEN}\s+(?:muss|kann|soll|könnte)|{_STELLEN})|(?:das|es)\s+(?:geht|weitergeht)(?:\s+.*)?)"
ZEIGEN = _voll(rf"{_VORAN}wo\s+(?:genau\s+)?{_KLICKT}", rf"{_VORAN}wie\s+(?:stell|stelle|schalt|schalte)\s+{_ICH}\b.*\b(?:um|ein|aus|an)", rf"{_VORAN}wie\s+(?:aktiviere|deaktiviere|verstelle)\s+{_ICH}\b.*",
               rf"{_VORAN}wie\s+(?:änder|ändere)\s+ich\b.*\b(?:auflösung|helligkeit|lautstärke|schrift\w*|hintergrund\w*|sprache|design|theme|ausrichtung|ränder|einstellung\w*|format\w*|tastatur\w*|mauszeiger|bildschirm\w*)\b.*",
               rf"{_VORAN}(?:kannst\s+du\s+mir\s+)?zeige?n?(?:\s+(?:mir|uns|bloss|nur))*\s+{_NEBENSATZ}(?:\s+zeigen)?", rf"{_VORAN}kannst\s+du\s+(?:mir\s+)?zeigen\s+{_NEBENSATZ}",
               r"führe?\s+mich\s+(?:da\s+|hier\s+)?(?:durch|hin)", r"führe?\s+mich\s+durch\s+(?:die|das|den)\s+(?:einstellung\w*|installation|einrichtung|menü\w*|formular|programm)",
               rf"where\s+(?:do|can|should|must)\s+i\s+(?:have\s+to\s+)?{_EN_STELLT}\b.*", rf"(?:can\s+you\s+)?show\s+me\s+(?:only\s+)?(?:how|where)\s+(?:to|i\s+(?:can\s+|have\s+to\s+)?|you\s+(?:can\s+)?)\s*{_EN_STELLT}\b.*",
               r"(?:can\s+you\s+)?show\s+me\s+how\s+(?:to\s+do\s+)?(?:that|this|it)(?:\s+is\s+done)?", r"(?:walk|guide)\s+me\s+through\s+(?:it|this|that|the\s+(?:settings|setup|installation|menu|form))")
# Gleich gut eine Frage zum Stoff an der Tafel; steht dort etwas, entscheidet Claude
WIE_GEHT_DAS = _voll(rf"{_VORAN}wie\s+geht\s+das{_G}(?:\s+(?:in|im|am)\s+[\w ]{{2,20}})?", rf"{_VORAN}wie\s+(?:macht\s+man|mache\s+ich)\s+das{_G}(?:\s+(?:selbst|selber))?(?:\s+(?:in|im|am)\s+[\w ]{{2,20}})?", rf"{_VORAN}how\s+do\s+(?:i|you)\s+do\s+(?:that|this|it){_G}(?:\s+(?:in|on)\s+[\w ]{{2,20}})?")
TUN = _voll(r"(?:(?:kannst|könntest)\s+du\s+)?(?:mir\s+)?(?:stell|stelle|schalt|schalte|änder|ändere|verstell|verstelle|aktivier|aktiviere|deaktivier|deaktiviere)\b.*", r"(?:kannst|könntest)\s+du\s+(?:mir\s+)?(?:die|das|den)\b.*\b(?:umstellen|einstellen|ausschalten|einschalten|ändern|verstellen|aktivieren|deaktivieren)",
            r"(?:(?:can|could)\s+you\s+)?(?:change|set|adjust|enable|disable|turn\s+(?:on|off))\b.*")
_BEIDES = re.compile(r"\b(?:zeig\w*|wie|wo|selbst|selber|erklär\w*|show|how|where|myself|explain)\b")
_ZEIG_NUR = _voll(r"zeige?(?:\s+(?:es|das|mir))*\s+(?:nur|bloss)(?:\s+(?:es|das|mir))*(?:\s+(?:wo|wie)(?:\s+(?:es|das)\s+geht)?)?", r"(?:nur|bloss)\s+zeigen", r"nicht\s+(?:klicken|machen|tun)(?:\s+(?:nur|bloss)\s+zeigen)?", r"(?:klick|klicke)\s+(?:selbst\s+|selber\s+)?(?:nichts|nicht)(?:\s+selbst)?",
                  r"(?:just|only)\s+show(?:\s+(?:me|it))*(?:\s+how)?", r"show\s+me\s+only", r"do\s?n\s?t\s+click(?:\s+(?:anything|it))?")
_ICH_SELBST = _voll(r"(?:lass|lasst)\s+mich(?:\s+(?:das|es|da|hier|selbst|selber|lieber|mal))*\s+(?:machen|tun|probieren|versuchen|klicken)", r"(?:ich\s+(?:mache?|will|möchte|kann)\s+(?:das|es)|(?:das|es)\s+(?:mache?|will|möchte|kann)\s+ich)(?:\s+(?:lieber|selbst|selber|machen|tun|lernen|können))*",
                    r"let\s+me\s+(?:do|try)(?:\s+(?:it|that|this))?(?:\s+myself)?", r"i\s?(?:ll|will|want\s+to|d\s+like\s+to)\s+(?:do|try)\s+(?:it|that|this)(?:\s+myself)?")
_LEER = _voll(r"(?:(?:nein|nee|nö|ne|no|nope|ok|okay|ja|gut|halt|stopp|stop|warte|wait|bitte|please|doch|lieber|ach|komm|also)\s*)*")


def _teilsaetze(text: str) -> list[str]:
    return [t for s in re.split(r"[,.;:!?]+", text) if (t := re.sub(r"^(?:(?:nein|nee|nö|ne|no|nope|ok|okay|ja|gut|bitte|und|aber|and|but|please|also|ach|komm)\s+)+|\s+(?:bitte|please)$", "", norm(re.sub(r"[’']", " ", s))))]


def wechsel(text: str) -> str:
    """"tun": "Nein, mach du das". "zeigen": "Lass mich das machen, zeig nur". Sonst "". Auf dem ganzen Satz, jeder Teil muss dazu passen."""
    teile = [t for t in _teilsaetze(text) if not _LEER.match(t)]
    if not teile or sum(len(t.split()) for t in teile) > 14:
        return ""
    # Ohne Komma erkannt: "lass mich das machen zeig nur"
    teile = [s for t in teile for s in re.split(r"\s+(?=(?:zeig|zeige|nur\s+zeigen|just\s+show|only\s+show|do\s?n\s?t\s+click)\b)", t)]
    if any(_ZEIG_NUR.match(t) for t in teile) and all(_ZEIG_NUR.match(t) or _ICH_SELBST.match(t) or _LEER.match(t) for t in teile):
        return "zeigen"
    return "tun" if soll_selbst(text) and len(teile) <= 2 else ""


def zeigen_oder_tun(text: str, an_der_tafel: bool = False) -> str:
    """"zeigen": Er will sehen, wo oder wie, und selbst klicken. "tun": Er will, dass Morph es tut. "": nicht eindeutig, dann entscheidet Claude.
    an_der_tafel: Dort steht etwas, "Wie geht das?" meint dann vielleicht den Stoff."""
    if (w := wechsel(text)):
        return w
    t = norm(text)
    if len(t.split()) > 16 or re.search(r"\b(?:und|and)\s+(?:dann\s+)?(?:mach|stell|schalt|änder|öffne|klick|schreib|do|change|turn|open|click|write)\w*", t):
        return ""
    if ZEIGEN.match(t) or WIE_GEHT_DAS.match(t) and not an_der_tafel:
        return "zeigen"
    return "tun" if TUN.match(t) and not _BEIDES.search(t) else ""


# -- Der Einstieg für die Weiche -----------------------------------------------------------------------------------------------------------------------
def befehl(t: str, text: str) -> Befehl | None:
    """Als Letztes geprüft, wenn kein fester Satz passt. t: norm(text) ohne Füllwörter. Neu hier: grund (teile: siehe warum), hier, unterlagen (vor, nach,
    "mein" oder "", "fragen" oder "lernen"), knapp ("an" oder "aus"), eigene (siehe EIGENE)."""
    if (g := warum(t)) is not None:
        return Befehl("grund", text, g)
    if WAS_HIER.match(t):
        return Befehl("hier", text)
    if AUFNAHME_AN.match(t) or AUFNAHME_AUS.match(t):
        return Befehl("videomodus", text, ("aus" if AUFNAHME_AUS.match(t) else "an",))
    if KNAPP_AN.match(t) or KNAPP_AUS.match(t):
        return Befehl("knapp", text, ("an" if KNAPP_AN.match(t) else "aus",))
    for muster, was in EIGENE:
        if muster.match(t):
            return Befehl("eigene", text, (was,))
    if WEGLEGEN.match(t):
        return Befehl("ordner", text, ("aus", ""))
    if (teile := laden(text)) is not None:
        return Befehl("ordner", text, teile)
    if (s := stoff(text)) is not None:
        return Befehl("unterlagen", text, (s.vor, s.nach, "mein" if s.mein else "", s.art))
    return None


# "Zeig mir deine Einstellungen": dieselbe Liste wie der Knopf an der Figur. "Die Einstellungen" sind die von Windows. "Ich möchte dir lieber tippen": Das Eingabefeld geht auf.
# "Lass mich das tippen" heisst dagegen, er will es im Programm selbst tun
EINSTELLUNGEN = _voll(r"(?:zeige?|öffne|mache?)\s+(?:mir\s+)?(?:alle\s+)?deine\s+einstellungen(?:\s+(?:auf|an))?", r"wo\s+(?:sind|finde\s+ich|sehe\s+ich)\s+deine\s+einstellungen", r"(?:ich\s+(?:will|möchte)|kann\s+ich|lass\s+mich)\s+deine\s+einstellungen\s+(?:sehen|ansehen|anschauen|ändern|öffnen)",
                      r"(?:show|open)\s+(?:me\s+)?(?:all\s+)?your\s+settings", r"where\s+are\s+your\s+settings")
_STUMM = r"(?:ich\s+(?:kann|will|möchte|mag|darf)\s+(?:(?:gerade|grad|hier|im\s+moment)\s+)*nicht\s+(?:laut\s+)?(?:reden|sprechen)\s+(?:und\s+|also\s+|darum\s+)?)?"
TIPPEN = _voll(_STUMM + r"(?:ich\s+(?:möchte|will|würde)|kann\s+ich|darf\s+ich|möchte\s+ich|will\s+ich|lass\s+mich)\s+(?:(?:es|das|lieber|auch|etwas)\s+)*dir\s+(?:(?:es|das|lieber|auch|etwas|hier)\s+)*(?:(?:ein)?tippen|schreiben)",
               _STUMM + r"(?:ich\s+(?:möchte|will|würde)|möchte\s+ich)\s+lieber\s+tippen(?:\s+(?:als|statt\s+zu)\s+(?:reden|sprechen))?", r"(?:kann|darf)\s+ich\s+(?:auch|statt\s+zu\s+(?:reden|sprechen))\s+tippen", r"(?:ein)?tippen\s+statt\s+(?:sprechen|reden)", r"(?:zeige?|öffne|mache?)\s+(?:mir\s+)?dein\s+eingabefeld(?:\s+auf)?",
               r"(?:i\s?(?:d|\s+would)\s+rather\s+type|can\s+i\s+type(?:\s+(?:it|to\s+you))?\s+instead|let\s+me\s+type\s+(?:to\s+you|instead)|open\s+your\s+(?:input|text)\s+field|type\s+instead\s+of\s+speaking)")
EIGENE = [(NEUSTART, "neustart"), (PROTOKOLL, "protokoll"), (EINSTELLUNGEN, "einstellungen"), (TIPPEN, "tippen")]
