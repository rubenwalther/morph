"""Auf welchem Bildschirm steht was?

Zwei Orte, die früher einer waren:
  das Bild für Claude    der Bildschirm, auf dem der Nutzer arbeitet (augen.py): Dort klickt er, und dorthin gehören die Marken
  die Tafel              steht auf genau einem Bildschirm und bleibt dort, bis er sie anderswohin will oder etwas Neues kommt
Fragt er nach dem, was dasteht, zeichnet Claude dort weiter, auch wenn die Maus inzwischen woanders ist, und sieht trotzdem den Bildschirm mit der Maus.
Die Bühne ist ein einziges Fenster (buehne.py): Sie liegt, wo gerade etwas zu sehen sein soll, und zieht nur um, wenn es sein muss.

Die Zeichen-Werkzeuge in werkzeuge.py rechnen mit self.abbild. Unter @an_der_tafel ist das für diesen Aufruf der Bildschirm der Tafel, und nur im eigenen
Faden: Ein Klick, der zugleich läuft, rechnet weiter mit dem Bild, das Claude sah.

Er bleibt auf dem Bildschirm, auf dem ein Auftrag begann, auch gleich danach. Nur was auf einem anderen schon offen ist, holt ihn dorthin, und das sagt er kurz
(Test mit dem Kollegen, 23.12.2026: Man sah nicht, was geschah, weil er zwischendurch den anderen nahm). Schickt man ihn weg, bleibt er weg, bis man ihn ruft
oder anderswohin schickt: Die Maus holt ihn nicht zurück, und gearbeitet wird trotzdem dort, wo sie ist. "Komm hierher" und "Bleib hier" sind das Gegenstück: Er kommt zur
Maus und bleibt auf diesem Bildschirm, bis man ihm etwas anderes sagt (Test vom 23.12., 22:51: "Move here" ging an Claude, und danach war er wieder drüben).

Hier stehen auch die festen Sätze dazu: "Tafel auf den anderen Bildschirm", "Zeig es links", "Schieb Brave auf den linken Bildschirm", "Geh weg", "Komm zurück", "Komm hierher".
"""
from __future__ import annotations

import functools
import re
import threading
import time
from contextlib import contextmanager

from . import ordnen
from .koordinaten import BILD_TOKENS, Abbild
from .modelle import meint_tafel
from .tafel import INHALT
from .texte import T, TEXTE
from .vormerken import Vormerken, nennt
from .weggehen import Weggehen, aussen, ist_frei

TAFEL = object()  # für den Faden: dort, wo die Tafel dieses Auftrags steht, auch wenn sie mittendrin umzieht
ZEIGT = ("kreis", "rahmen", "pfeil", "unterstrich", "linie", "text", "freihand")
# Hier handelt oder zeigt er auf ein Fenster: Dann muss die Bühne dort liegen, wo er es sieht
ZEIGT_DORT = frozenset({"zeige", "fuehre"})  # das geht nur dort, wo es steht: Dafür kommt er auch, wenn man ihn weggeschickt hat, und geht danach wieder
DANACH_S = 20.0  # so lange nach einem Auftrag geht es auf demselben Bildschirm weiter, auch wenn die Maus inzwischen auf einem anderen ist
WIE = {"ganz": ("weg", "hier"), "klein": ("klein", "klein"), "gross": ("", "normal")}  # wohin aus geh_befehl -> (wie es aussieht, was er sich dazu merkt)
MAUS_STEHT_PX = 4
FILM_BLICK_S, FILM_AUS_S, WIEDER_WEG_S = 2.0, 10.0, 10.0  # meide_film: so oft sieht er nach; so lange ohne Film ist er vorbei; so lange bleibt er, wenn man ihn dabei etwas fragte
NEBEN_PX = (90, 72)  # so weit neben der Maus steht er, wie wenn er zu einer Stelle fliegt (web/buehne.js, daneben)
HANDELT = frozenset({"left_click", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag", "left_mouse_down", "left_mouse_up", "mouse_move", "scroll",
                     "type", "key", "hold_key", "klick_element", "oeffne", "webseite", "fenster", "ordne", "zeige", "fuehre", "bild_einfuegen"})

# -- Sätze ---------------------------------------------------------------------------------------------------------------------------------------
_WELCHER = {"linken": "linken", "linke": "linken", "left": "linken", "rechten": "rechten", "rechte": "rechten", "right": "rechten", "anderen": "anderen", "andere": "anderen", "other": "anderen",
            "haupt": "haupt", "main": "haupt", "primary": "haupt", "ersten": "ersten", "first": "ersten", "zweiten": "zweiten", "second": "zweiten", "diesen": "hier", "diesem": "hier", "this": "hier",
            "oberen": "oberen", "obere": "oberen", "obersten": "oberen", "top": "oberen", "upper": "oberen", "unteren": "unteren", "untere": "unteren", "untersten": "unteren", "bottom": "unteren", "lower": "unteren",
            "mittleren": "mittleren", "mittlere": "mittleren", "middle": "mittleren", "center": "mittleren", "centre": "mittleren"}
# "der linke obere", "top left": bei vieren im Viereck; das Längere zuerst, sonst gälte nur sein Anfang
_WELCHER = {f"{a}{z} {b}{z}": f"{x}n {y}n" for a, x in (("linke", "linke"), ("rechte", "rechte")) for b, y in (("obere", "obere"), ("untere", "untere")) for z in ("n", "")} | {
    f"{b} {a}": f"{x}n {y}n" for a, x in (("left", "linke"), ("right", "rechte")) for b, y in (("top", "obere"), ("upper", "obere"), ("bottom", "untere"), ("lower", "untere"))} | _WELCHER
_SEITEN = {"links": "links", "left": "links", "rechts": "rechts", "right": "rechts", "oben": "oben", "above": "oben", "unten": "unten", "below": "unten"}


def _auf(name: str) -> str:
    return rf"(?:auf|on|to|onto)\s+(?:(?:den|dem|the|my|meinen|meinem)\s+)?(?P<{name}>{'|'.join(_WELCHER)})\s?(?:bildschirm|monitor|schirm|screen|display)"


_DINGE = r"(?:(?:die|das|the|deine|your|diese|this)\s+)?(?:(?:ganze|whole)\s+)?(?:tafel|whiteboard|blackboard|board|zeichnung|skizze|drawing|sketch|(?:3\s?d\s?)?mod(?:ell|el))"
_VERB = r"(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|leg|lege|mach|mache|tu|häng|hol|hole|bring|bringe|zeig|zeige|move|put|push|place|shift|show|bring)"
_ZULETZT = r"(?:\s+(?:hin|rüber|herüber|over|zeigen|schieben|verschieben|stellen|legen|packen|bringen|holen|tun))*"
_KANNST = r"(?:(?:kannst|könntest)\s+du\s+(?:mir\s+)?|(?:can|could)\s+you\s+)?"
_HIER = r"(?P<hier>hierher|hierhin|hier\s+hin|hier|zu\s+mir|wo\s+die\s+maus\s+ist|here|over\s+here|to\s+me)"
_MIR = r"(?:\s+(?:mir|me|weiter))?"
_ZEICHNE = r"(?:zeichne|zeig|zeige|erklär|erkläre|skizziere?|visualisiere?|draw|show|explain|sketch|visuali[sz]e)"
AUF_SCHIRM = re.compile(rf"^{_KANNST}(?:{_VERB}\s+)?{_DINGE}\s+(?:{_auf('w')}|{_HIER}){_ZULETZT}$")
ES_AUF_SCHIRM = re.compile(rf"^{_KANNST}(?:zeig|zeige|zeichne|show|draw){_MIR}\s+(?:es|sie|it){_MIR}\s+(?:{_auf('w')}|{_HIER}|(?:on\s+the\s+)?(?P<seite>{'|'.join(_SEITEN)}))$|"
                           rf"^{_KANNST}(?:{_VERB}\s+)?(?:es|sie|it)\s+{_auf('w5')}{_ZULETZT}$")  # "Leg es auf den linken Bildschirm": Steht eine Tafel, ist sie gemeint
# "Schieb Brave auf den linken Bildschirm", "Kannst du Discord auf den anderen Bildschirm schieben"
FENSTER = re.compile(rf"^{_KANNST}(?:{_VERB}\s+)?(?:(?:das|den|die|dieses|mein|the|this|my)\s+)?(?P<was>\S.{{1,40}}?)\s+{_auf('w')}{_ZULETZT}$")
# "Zeichne mir ein Triebwerk auf dem linken Bildschirm": der ganze Auftrag gehört dorthin, Bild und Tafel
WUNSCH = re.compile(rf"^(?:\w+\s+){{0,3}}?{_ZEICHNE}\b.*\s{_auf('w1')}$|^{_auf('w2')}\s+{_ZEICHNE}\b.+$|^{_KANNST}.*\b{_auf('w3')}\b.*\s(?:zeichnen|zeigen|erklären|skizzieren|visualisieren)$")
MAIN = re.compile(r"\b(dem|den|am)\s+(?:main|mein|mayn|primär(?:e[nm]?)?)\s?(bildschirm|monitor|schirm|screen)\b")  # "Main-Bildschirm", von der Erkennung oft "mein Bildschirm"
# "die Tafel", "den Kasten": was dasteht. "Ein Modell vom Auge" ist etwas Neues
_TAFELWORT = re.compile(r"(?:^|\b(?:die|das|der|den|dem|dein\w*|diese\w*|the|your|that)\s+(?:ganzen?\s+|whole\s+)?)(?:tafel|zeichnung|skizze|(?:3\W?d\W?)?mod(?:ell|el)|diagramm?|schaubild|kasten|kästchen|pfeile?|board|drawing|sketch|box|arrow)\b", re.I)
_NEUES = re.compile(r"\b(?:erklär\w*|explain|zeichne\w*|draw|zeige?|show|skizzier\w*|sketch|visualis\w*)\b(?:\s+(?:mir|uns|me|us|bitte|mal|jetzt|please))*", re.I)
_DARAN = re.compile(r"\b(?:das|es|dazu|davon|daran|darauf|it|that)\b(?!\s+(?:[a-zäöü]+\s+)?[A-ZÄÖÜ])", re.I)
_HIER_DORT = re.compile(r"\b(?:hier|das\s+da|dies\w*|this|here|these)\b", re.I)
_WOANDERS = re.compile(r"\b(?:hier|dort|dies\w*|mein\w*|fenster|seite|knopf|programm|mail|code|here|there|this|these|my|window|page|button|was ist das|what is that|what s that)\b", re.I)

# "Geh weg", auch grob gesagt, und wohin sonst. Nur ganze Sätze, die ihn meinen: "Geh weg von dieser Seite" ist ein Auftrag
_SCHIRM = r"(?:bildschirm|monitor|schirm|screen|display|desktop)"
_FUELL = r"(?:(?:ey|hey|he|oh|och|ach|man|mann|bitte|mal|doch|jetzt|endlich|einfach|sofort|gleich|du|sie|sich|und|also|ok|okay|nein|komm|alter|digga|bro|dude|mate|please|just|now|already|can\s+you|could\s+you|would\s+you|kannst\s+du|könntest\s+du|will\s+you|no|yo|and|then|dann)\s+)*"
_SCHLUSS = r"(?:\s+(?:bitte|mal|jetzt|endlich|sofort|hier|da|weg|runter|raus|herunter|verschwinden|gehen|please|now|already|man|mann|alter|bro|dude|mate|du\s+(?:idiot|depp|penner|arsch|nervensäge)|you\s+(?:idiot|moron|prick)|danke|thanks|will\s+you))*"
_VON = rf"(?:(?:von|vom|aus)\s+(?:(?:dem|meinem|diesem|mein)\s+)?|(?:off|from|of|out\s+of)\s+(?:(?:off|of)\s+)?(?:my|the|this)\s+){_SCHIRM}"
_WEG = (rf"(?:(?:geh|gehe|gehen|gang|hau|zisch|zieh|schieb|schwirr|mach)\s+(?:sie\s+|du\s+)?(?:mal\s+|bitte\s+|jetzt\s+|endlich\s+|doch\s+)*(?:weg|fort|ab|leine|zur\s+seite|beiseite|(?:mir\s+)?aus\s+(?:dem|meinem)\s+(?:weg|bild|blickfeld)|(?:mir\s+)?aus\s+den\s+augen|platz)(?:\s+{_VON})?|"
        rf"(?:geh|gehe|gehen)\s+(?:sie\s+)?(?:(?:bitte|mal|jetzt|endlich|doch)\s+)*(?:(?:runter|raus)\s+)?{_VON}|"
        rf"(?:verpiss|verzieh|verkriech|verkrümel|schleich|troll|scher|pack|entfern|entferne)\s+dich(?:\s+(?:endlich|jetzt|mal|bitte|doch|sofort))*(?:\s+{_VON}|\s+zum\s+teufel)?|verschwinde?(?:n\s+sie)?(?:\s+{_VON})?|mach\s+dich\s+(?:weg|dünn|vom\s+acker|aus\s+dem\s+staub)|"
        rf"(?:weg|runter|raus)\s+(?:da|hier|mit\s+dir|{_VON})|du\s+(?:bist|stehst|hängst|sitzt)\s+(?:mir\s+)?(?:(?:da|hier|voll|immer|schon\s+wieder|genau)\s+)*im\s+(?:weg|bild)|du\s+störst(?:\s+(?:hier|mich|gerade))*|ich\s+will\s+dich\s+(?:hier\s+)?nicht\s+(?:mehr\s+)?(?:sehen|hier\s+haben)|"
        rf"go\s+away(?:\s+{_VON})?|get\s+(?:lost|out|off|away)(?:\s+(?:of\s+)?(?:here|my\s+(?:way|face|sight)|the\s+way|{_VON}|(?:my|the|this)\s+{_SCHIRM}))?|(?:piss|fuck|bugger|buzz|sod|naff|shove|back|clear)\s+off(?:\s+(?:of\s+)?(?:(?:my|the|this)\s+{_SCHIRM}|{_VON}))?|"
        rf"move\s+(?:away|over|aside|out\s+of\s+(?:the|my)\s+way)(?:\s+{_VON})?|you\s?(?:re|\s+are)\s+(?:(?:right|always|just|totally)\s+)*(?:in\s+(?:the|my)\s+way|blocking\s+(?:my|the)\s+(?:view|{_SCHIRM}))|leave\s+(?:my|the|this)\s+{_SCHIRM}|off\s+my\s+{_SCHIRM}|"
        r"i\s+(?:do\s?n\s?t|do\s+not)\s+want\s+(?:to\s+see\s+you|you\s+(?:here|there))|vanish|disappear|shoo|"
        rf"(?:(?:mir\s+)?(?:weg|fort|zur\s+seite|beiseite|aus\s+dem\s+(?:weg|bild)|{_VON}(?:\s+(?:weg|runter))?)\s?gehen|(?:{_VON}\s+)?(?:verschwinden|abhauen)|dich\s+(?:{_VON}\s+)?(?:verziehen|verpissen|verkrümeln)))")
_FLUCH = re.compile(r"\bthe\s+(?:fuck|hell|heck)\b\s*|\b(?:fucking|freaking|fuckin|bloody|damn|goddamn|verdammt\w*|verfickt\w*|scheiss\w*|blöd\w*)\s+")  # ändert nichts daran, wohin
_BEWEG = (r"(?:(?:geh|gehe|gehen|wechsel|wechsle|spring|springe|hüpf|hüpfe|flieg|fliege|zieh|ziehe|verschwinde|komm|hau\s+ab|beweg\s+dich|setz\s+dich|stell\s+dich|verzieh\s+dich|verpiss\s+dich|mach\s+dich|zieh\s+um|geh\s+weg|"
          r"go|move|get|jump|switch|hop|fly|change|piss\s+off|fuck\s+off|bugger\s+off|get\s+lost|go\s+away|move\s+yourself|get\s+yourself)\s+(?:sie\s+)?(?:(?:bitte|mal|jetzt|doch|endlich|rüber|over|away|back)\s+)*)")
GEH_WEG = re.compile(rf"^{_FUELL}{_WEG}(?:(?:\s+(?:und|and))?\s+{_WEG})?{_SCHLUSS}$")
GEH_AUF = re.compile(rf"^{_FUELL}(?:{_WEG}\s+(?:(?:und|and|then|dann)\s+)*)?(?:{_BEWEG}{_auf('w')}|{_BEWEG}(?:to|on|onto|auf)\s+(?:the|den)\s+(?P<w2>{'|'.join(_WELCHER)})(?:\s+one)?)(?:\s+(?:rüber|hin|bleiben|gehen))?{_SCHLUSS}$|"
                     rf"^{_FUELL}{_auf('w3')}\s+(?:(?:rüber|hin)\s?)?(?:gehen|wechseln|springen|verschwinden|fliegen)$")
# Genauer als "Geh weg": ganz weg (in die Kante, auch wenn er sonst nur klein würde), klein und unauffällig am Rand, oder doch nicht so klein
_NUR = r"(?:(?:bitte|mal|jetzt|doch|einfach|lieber|nur|so|ganz|sehr|wieder|please|just|really|very)\s+)*"
GANZ_WEG = re.compile(rf"^{_FUELL}(?:(?:geh|gehe|gehen\s+sie|verschwinde|mach\s+dich|verzieh\s+dich|verpiss\s+dich)\s+{_NUR}(?:ganz|komplett|völlig)\s+(?:weg|fort|raus)|(?:lieber\s+)?(?:ganz|komplett|völlig)\s+(?:weg|fort)|(?:versteck|verstecke|verberg|verberge)\s+dich|mach\s+dich\s+unsichtbar|"
                      r"(?:go|get)\s+(?:completely|fully|all\s+the\s+way|away\s+(?:completely|fully|entirely))(?:\s+(?:away|off))?|hide(?:\s+yourself)?|(?:make\s+yourself|be|become|get)\s+invisible|(?:all\s+the\s+way|completely)\s+(?:gone|away))" + rf"{_SCHLUSS}$")
KLEIN = re.compile(rf"^{_FUELL}(?:(?:mach|mache|machen\s+sie|make)\s+(?:dich|sich|yourself)\s+{_NUR}(?:klein|winzig|unauffällig|small|tiny|unobtrusive)(?:\s+(?:und|and)\s+(?:unauffällig|still|quiet|unobtrusive))?|(?:werde?|sei|be|get|stay|bleib)\s+{_NUR}(?:klein|winzig|unauffällig|small|tiny|unobtrusive)|"
                   rf"(?:geh|gehe|setz\s+dich|ab|go|move)\s+{_NUR}(?:an\s+den\s+rand|to\s+the\s+(?:edge|side))|nicht\s+ganz\s+weg|not\s+(?:completely|all\s+the\s+way)\s+(?:gone|away))" + rf"{_SCHLUSS}$")
NICHT_SO_KLEIN = re.compile(rf"^{_FUELL}(?:(?:mach|mache|make)\s+(?:dich|yourself)\s+)?(?:nicht\s+(?:ganz\s+)?(?:so|zu)\s+klein|nicht\s+klein|not\s+(?:that|so|too)\s+(?:small|tiny))(?:\s+(?:machen|werden))?" + rf"{_SCHLUSS}$")
KOMM_HER = re.compile(rf"^{_FUELL}(?:(?:komm|kommen\s+sie)\s+(?:(?:mal|bitte|jetzt|doch|wieder|ruhig)\s+)*(?:zurück|wieder|raus|hervor)|du\s+(?:kannst|darfst)\s+(?:(?:jetzt|ruhig|gerne?)\s+)*(?:wieder\s+(?:kommen|her\s?kommen|zurück\s?kommen|da\s+sein)|zurück\s?kommen|her\s?kommen)|"
                      r"(?:you\s+can\s+)?(?:come|get)\s+(?:back|over|out)(?:\s+(?:again|to\s+my\s+(?:screen|monitor)))*)" + rf"{_SCHLUSS}$")
# "Move here", "Komm zur Maus", "Bleib hier": ohne ein Ding dazwischen, sonst ist das Fenster, die Tafel oder die Maus selbst gemeint
_MAUS_DE = r"(?:(?:zu|neben|bei)\s+(?:der|die|den|dem|meiner|meine|meinen|meinem)|zur|zum|beim)\s+(?:maus(?:\s?zeiger)?|zeiger|cursor)"
_MAUS_EN = r"(?:my|the)\s+(?:mouse(?:\s?(?:cursor|pointer))?|cursor|pointer)"
_BLEIB = (r"(?:(?:bleib|bleibe|bleiben\s+sie)\s+(?:(?:mal|bitte|jetzt|doch|einfach|genau|gleich)\s+)*(?:hier|bei\s+mir|" + _MAUS_DE + r"|auf\s+(?:diesem|meinem)\s+(?:bildschirm|monitor|schirm))(?:\s+(?:stehen|sitzen|bei\s+mir))?|(?:(?:du|sie)\s+(?:kannst|darfst|sollst|können|dürfen|sollen)\s+)?hier\s?bleiben|"
          rf"(?:you\s+(?:can|may|should)\s+)?stay\s+(?:(?:right|just|over|put)\s+)*(?:here|with\s+me|on\s+(?:this|my)\s+(?:screen|monitor|display)|(?:by|near|at|next\s+to|close\s+to|with)\s+{_MAUS_EN}))")
_ZU_MIR_DE = r"(?:hierher|hierhin|hier\s+(?:hin|rüber)|her|(?:rüber\s+)?zu\s+mir(?:\s+(?:rüber|her))?|rüber|" + _MAUS_DE + r"|(?:da|dort)?\s?hin\s+wo\s+(?:die|meine)\s+maus(?:\s+(?:ist|steht))?)"
KOMM_HIER = re.compile(
    rf"^{_FUELL}(?:{_BLEIB}|(?:(?:komm|komme|kommen|geh|gehe|gehen|flieg|fliege|spring|springe|hüpf|hüpfe|beweg|bewege|setz|setze|stell|stelle)\s+(?:sie\s+)?(?:(?:dich|sich|mal|bitte|jetzt|doch|wieder|ruhig|schnell|kurz|direkt)\s+)*{_ZU_MIR_DE}|"
    rf"{_ZU_MIR_DE}\s?(?:kommen|gehen|fliegen)|(?:come|move|get|fly|float|hop|walk|scoot|slide)\s+(?:(?:yourself|your\s+ass|your\s+butt|right|back|on|over|closer|straight)\s+)*(?:here|(?:to|towards?|near|by)\s+me|(?:to|towards?|near|by|next\s+to|close\s+to|beside)\s+{_MAUS_EN}|(?:to\s+)?where\s+{_MAUS_EN}\s+is)|"
    rf"(?:go|jump|switch)\s+(?:(?:right|back|over|straight)\s+)*(?:(?:to|near|next\s+to)\s+(?:my|the)\s+mouse(?:\s?(?:cursor|pointer))?|(?:to\s+)?where\s+(?:my|the)\s+mouse\s+is))"
    rf"(?:\s+(?:und|and)\s+(?:dann\s+|then\s+)?(?:{_BLEIB}|(?:bleib|bleibe)\s+(?:da|dort)|stay(?:\s+(?:there|put))?))?){_SCHLUSS}$")


def geh_befehl(t: str) -> str:
    """Wohin mit ihm? "weg", "ganz" (ganz weg, hier), "klein", "gross" (doch nicht so klein), "her" (zurück wie sonst), "hier" (zur Maus, und dort bleibt er), ein Bildschirm ("anderen", "linken",
    "oberen") oder "": Davon ist nicht die Rede. t: norm(text)."""
    t = _FLUCH.sub("", f"{t} ").strip()
    if (m := GEH_AUF.match(t)) and (wo := m["w"] or m["w2"] or m["w3"]):
        return _WELCHER[wo]
    for wohin, muster in (("ganz", GANZ_WEG), ("klein", KLEIN), ("gross", NICHT_SO_KLEIN)):
        if muster.match(t):
            return wohin
    return "weg" if GEH_WEG.match(t) else "hier" if KOMM_HIER.match(t) else "her" if KOMM_HER.match(t) else ""


def auf(name: str) -> str:
    """"auf dem linken Bildschirm", "on the top screen": so sagt er es. name: aus ordnen.schirm_namen, dazu "haupt"."""
    if (m := re.fullmatch(r"(\d+)\. von (links|oben)", name)):
        return T(f"schirm.auf.nr_{m[2]}", nr=m[1])
    return T(f"schirm.auf.{name.replace(' ', '_')}")


def liste(namen: list[str]) -> str:
    """"links und rechts", "top left, top right and bottom": wie seine Bildschirme stehen."""
    kurz = [T(k) if (k := f"schirm.kurz.{n.replace(' ', '_')}") in TEXTE else n for n in namen]
    return kurz[0] if len(kurz) == 1 else f"{', '.join(kurz[:-1])} {T('schirm.und')} {kurz[-1]}"


def hauptbildschirm(t: str) -> str:
    """"auf dem Main-Bildschirm" wie "auf dem Hauptbildschirm", für alle festen Sätze. t: norm(text)."""
    return MAIN.sub(r"\1 hauptbildschirm", t)


def befehl(t: str, kennt_ziel=lambda name: False) -> tuple[str, tuple] | None:
    """(Art, Teile) eines festen Satzes, None: davon ist nicht die Rede. t: norm(text) ohne Füllwörter.
      ("tafel", ("schirm", "anderen"))    "Tafel auf den anderen Bildschirm"; "hier" für "Tafel hierher"
      ("tafel", ("es", "links"))          "Zeig es links", "Zeig es auf dem rechten Bildschirm" ("rechten"): gilt nur, wenn eine Tafel steht
      ("schieben", ("brave", "linken"))   "Schieb Brave auf den linken Bildschirm"; "fenster" ist das vordere"""
    for was, m in (("schirm", AUF_SCHIRM.match(t)), ("es", ES_AUF_SCHIRM.match(t))):
        if m:
            g = m.groupdict()
            return "tafel", (was, _SEITEN[g["seite"]] if g.get("seite") else "hier" if g.get("hier") else _WELCHER[g["w"] or g.get("w5")])
    if (m := FENSTER.match(t)) and (m["was"] in ("fenster", "window") or kennt_ziel(m["was"])):
        return "schieben", (m["was"], _WELCHER[m["w"]])
    return None


def schirm_wunsch(satz: str) -> str:
    """Nennt ein Auftrag zum Zeichnen, Zeigen oder Erklären den Bildschirm? "linken", "anderen" ...; sonst leer."""
    m = WUNSCH.match(hauptbildschirm(" ".join(re.sub(r"[^\w\s]", " ", satz.lower()).split())))
    return _WELCHER[m["w1"] or m["w2"] or m["w3"]] if m else ""


def meint_die_andere(satz: str, da: list[dict]) -> dict | None:
    """Die Zeichnung, von der er redet, obwohl er gerade auf einem anderen Bildschirm ist. Strenger als meint_tafel: Dort liegt ja vielleicht, was er jetzt meint
    ("Warum ist mein Code hier falsch?"). Es braucht einen Namen von der Tafel, ein Wort für sie oder eine kurze Nachfrage ("Und warum?", aber nicht "Zeichne mir eine Mitose")."""
    if genannt := [f for f in da if nennt(satz, f)]:
        return genannt[-1]
    if not meint_tafel(satz, da):
        return None
    if _TAFELWORT.search(satz):
        return da[-1]
    rest = _NEUES.sub("", satz).strip()
    kurz = len(satz.split()) <= 7 and not _WOANDERS.search(satz)
    verlangt = rest != satz.strip()  # "Zeichne ...", "Erklär mir ...": "ein Diagramm" ist dann etwas Neues, "noch ein Beispiel" gehört dazu
    weiter = verlangt and _DARAN.search(rest) or not (verlangt and re.match(r"(?:ein\w*|an?|some)\b", rest, re.I)) and meint_tafel(rest, da)
    return da[-1] if kurz and weiter else None


# -- Dekoratoren für werkzeuge.py ----------------------------------------------------------------------------------------------------------------
def an_der_tafel(tut):
    """Was zeichnet oder ändert, was dasteht: auf dem Bildschirm, auf dem die Tafel steht."""
    @functools.wraps(tut)
    def dort(self, *a, **kw):
        if self._ort is not None:  # schon dort: ein Werkzeug ruft das andere
            return tut(self, *a, **kw)
        with self._tafel_sperre:
            ort, davor = self._waehle_ort(tut.__name__, a, kw), {f.get("nr") for f in self._stehen_da()}
        with self._auf(ort):
            try:
                return tut(self, *a, **kw)
            finally:  # auch wenn er mitten in der Erklärung unterbricht
                if tut.__name__ in ("_w_zeichne", "_w_erklaere", "erklaere_weiter"):
                    self._nur_hier(davor)
    return dort


def je_schirm(tut):
    """Eine Liste von Zeichnungen, die auf verschiedenen Bildschirmen stehen können: jede auf ihrem."""
    @functools.wraps(tut)
    def einzeln(self, formen):
        for ort in dict.fromkeys(f.get("schirm") for f in formen):
            with self._auf(self._abbild_von(ort) or self._ort):
                tut(self, [f for f in formen if f.get("schirm") == ort])
    return einzeln


TEILEN_S = 1.5  # beim Teilen: So lange ist der Nutzer schon auf dem anderen Bildschirm, bevor Morph nachkommt


class Tafelort(Vormerken):
    """Für Werkzeuge: Wo steht die Tafel, und wo liegt die Bühne?"""
    _abbild: Abbild | None = None  # das letzte Bild, das Claude sah
    tafel_abbild: Abbild | None = None  # der Bildschirm der Tafel in diesem Auftrag, wenn es nicht der im Bild ist
    _gewuenscht = False  # er hat gesagt, wohin: bis zum nächsten Auftrag wird nicht mehr geraten
    _genannt = False  # ... und zwar im Auftrag selbst: Dann zeigt auch das Bild diesen Bildschirm
    _liegt: tuple | None = None  # wo die Bühne liegt: (links, oben, breite, hoehe)
    _satz_neu = ""  # der Satz, mit dem der nächste Auftrag beginnt
    _antwortet = False  # und er ist die Antwort auf Claudes Frage
    _fort: tuple | None = None  # weggeschickt oder hergeholt: Auf diesem Bildschirm (Ecke) bleibt die Figur, bis man ihn ruft oder etwas anderes sagt
    _hergeholt = False  # ... und zwar mit "Komm hierher": Dann ruht er neben der Maus, und sein Name allein holt ihn nicht wieder weg
    _wie = ""  # ... und zwar so (weggehen.WEISEN): "weg" in der Kante verschwunden, "klein" klein am Rand, "" steht dort wie sonst
    blieb = True  # ging er zuletzt auf demselben Bildschirm aus dem Weg?
    schaut_zu = staticmethod(lambda: False)  # vom Hauptprogramm: Vollbild, oder vorn läuft ein Video
    _arbeitet: tuple | None = None  # auf welchem Bildschirm dieser Auftrag läuft (Ecke): dort, wo er begann
    _war: frozenset | None = None  # wo er in diesem Auftrag schon war; None: Es läuft keiner
    _letzter_ort: tuple | None = None  # der letzte Auftrag: (Ecke, wann zu Ende, wo er die Maus stehen liess oder None)
    _maus_liess: tuple | None = None
    sein_platz = staticmethod(lambda: None)  # vom Hauptprogramm: wohin er die Figur zuletzt zog, als Anteil des Bildschirms (bedienung.py)
    selbst_gewaehlt = staticmethod(lambda ecke: False)  # vom Hauptprogramm: Steht sie auf diesem Bildschirm, wo der Nutzer sie haben will (bedienung.py)?
    stammplatz = staticmethod(lambda: False)  # vom Hauptprogramm: [buehne] stammplatz
    merke_heim = staticmethod(lambda ecke: None)  # vom Hauptprogramm: auf welchem Bildschirm er ab jetzt wohnt, auch nach einem Neustart
    _heim: tuple | None = None  # dorthin zog ihn der Nutzer mit der Maus. None: Er geht mit, wohin der Nutzer geht
    _nach_tafel: tuple | None = None  # er steht nur wegen einer Tafel, die hierher kam, auf diesem Bildschirm (_fort): Ist sie weg, gehört er wieder dorthin (Ecke)
    _haelt: tuple | None = None  # eine Tafel, über die Kante gezogen und noch nicht losgelassen: (woher, wohin). Bis dahin steht sie bei den Zeichnungen noch auf dem alten
    platz_auf = staticmethod(lambda: None)  # ... und auf welchem Bildschirm (Ecke) das war
    im_auftrag = staticmethod(lambda: True)  # vom Hauptprogramm: Läuft einer? Die Bühne wird auch beim Start und nach dem Umstellen gelegt

    @property
    def merker(self) -> Weggehen:
        """Was er sich zum Weggehen gemerkt hat. Das Hauptprogramm gibt ihm eine Datei, sonst gilt es bis zum Neustart."""
        return self.__dict__.setdefault("_merker", Weggehen())

    @merker.setter
    def merker(self, m: Weggehen) -> None:
        self.__dict__["_merker"] = m

    # -- was self.abbild gerade heisst --
    @property
    def _faden(self) -> threading.local:
        return self.__dict__.setdefault("_faden_ort", threading.local())

    @property
    def _ort(self):
        return getattr(self._faden, "ort", None)

    @property
    def abbild(self) -> Abbild | None:
        ort = self._ort
        return (self.tafel_abbild or self._abbild) if ort is TAFEL else ort if isinstance(ort, Abbild) else self._abbild

    @abbild.setter
    def abbild(self, a: Abbild | None) -> None:
        self._abbild = a

    @contextmanager
    def _auf(self, ort):
        """In diesem Faden: TAFEL, ein bestimmter Bildschirm, oder None für den im Bild."""
        faden, davor = self._faden, self._ort
        faden.ort = ort
        try:
            yield
        finally:
            faden.ort = davor

    def _im_bild(self):
        """Für Stellen auf einem Fenster, mitten in einer Erklärung an der Tafel."""
        return self._auf(None)

    def _hier(self) -> tuple[int, int]:
        return self.abbild.links, self.abbild.oben

    # -- Bildschirme --
    def _alle(self) -> list[tuple[int, int, int, int]]:
        alle = getattr(self.augen, "alle", None)
        try:
            return alle() if alle is not None else []
        except Exception as e:  # ohne die Liste bleibt alles auf dem Bildschirm im Bild
            self.protokoll.schreibe("fehler", name="bildschirme", grund=repr(e)[:200])
            return []

    def _als_abbild(self, schirm: tuple) -> Abbild:
        return Abbild.von(*schirm, max_tokens=getattr(self.augen, "bild_tokens", None) or BILD_TOKENS)

    def _abbild_von(self, ort: tuple | None) -> Abbild | None:
        """Zur Ecke eines Bildschirms, wie sie bei den Zeichnungen steht. None: Es gibt ihn nicht (mehr)."""
        if self._abbild is not None and ort == (self._abbild.links, self._abbild.oben):
            return self._abbild
        return next((self._als_abbild(s) for s in self._alle() if tuple(s[:2]) == ort), None) if ort is not None else None

    def schirme_text(self) -> str:
        """Für Claude, nur bei mehreren: wie sie heissen und stehen. Ohne das riet er nach der Nummer und nannte den oberen den rechten."""
        alle = self._alle()
        if len(alle) < 2:
            return ""
        monitore, haupt, hier = self._monitore(alle), ordnen.hauptschirm(self._monitore(alle)), getattr(self.augen, "nummer", 0) or 0
        namen = ordnen.schirm_namen(monitore)
        return ("Bildschirme: " + ", ".join(f"{i} {n}" + (" (Hauptbildschirm)" if i == haupt else "") for i, n in enumerate(namen)) + f". So stehen sie wirklich, so nennt sie auch der Nutzer. Sie arbeiten auf {hier} {namen[hier]} "
                "und bleiben dort; auf einem anderen nur, wenn dort offen ist, was der Auftrag braucht." if hier < len(namen) else "")

    def schirm_name(self, a: Abbild | tuple | None) -> str:
        """"links", "oben" ...; "" bei nur einem oder wenn es ihn nicht gibt."""
        ecke, alle = (a.links, a.oben) if isinstance(a, Abbild) else a, self._alle()
        return next((n for n, s in zip(ordnen.schirm_namen(self._monitore(alle)), alle) if tuple(s[:2]) == ecke), "")

    def kein_schirm(self) -> str:
        """Er nennt einen, den es so nicht gibt: Der Satz sagt, wie sie stehen."""
        alle = self._alle()
        return T("schirm.nur_einer") if len(alle) < 2 else T("schirm.gibt_nicht", liste=liste([n for _, n in sorted(zip(alle, ordnen.schirm_namen(self._monitore(alle))))]))

    # -- die Bühne --
    def buehne_auf(self, a: Abbild, holt: bool = True) -> None:
        """holt: auch, wenn man ihn weggeschickt hat."""
        if not holt and self._fort is not None and (a.links, a.oben) != self._fort:
            if self._liegt is not None and self._liegt[:2] == self._fort or (dort := self._abbild_von(self._fort)) is None:
                return
            a = dort
        self._liegt = (a.links, a.oben, a.breite, a.hoehe)
        if self._haelt is not None and self._haelt[1] != self._liegt[:2]:
            self._haelt = None
        self.buehne.sende({"art": "schirm", "links": a.links, "oben": a.oben, "breite": a.breite, "hoehe": a.hoehe, **self._leiste(a)})
        if self._fort in (None, self._liegt[:2]):  # wieder dort, wo er ist, oder man rief ihn
            self._leihe_aus()

    def _leiste(self, a: Abbild) -> dict:
        """Wie hoch die Taskleiste unten auf diesem Bildschirm ist (echte Pixel): Nur der Stammplatz richtet sich danach."""
        if not self.stammplatz():
            return {}
        try:
            m = next(m for m in self.haende.monitore() if tuple(m["bereich"][:2]) == (a.links, a.oben))
            return {"leiste": max(m["bereich"][3] - m["arbeit"][3], 0)}
        except Exception:  # noqa: BLE001  Windows sagt es nicht: Die Seite nimmt die übliche Höhe
            return {}

    def buehne_nochmal(self) -> None:
        """Dieselbe Lage nochmals: Die Seite erfährt, was sich daran änderte (_leiste)."""
        if self._liegt is not None:
            self.buehne_auf(self._abbild_von(self._liegt[:2]) or self._als_abbild(self._liegt))

    def buehne_zu(self, a: Abbild | None, holt: bool = True) -> None:
        """Nur, wenn sie nicht schon dort liegt."""
        if a is not None and self._liegt is not None and self._liegt[:2] != (a.links, a.oben):
            self.buehne_auf(a, holt)

    def buehne_zur_arbeit(self, name: str) -> None:
        """Vor jeder Handlung: Sie gehört dorthin, wo er handelt. Sieht Claude sich einen anderen Bildschirm nur an, bleibt sie, wo sie ist."""
        if name in HANDELT:
            self.arbeitet_auf(self._abbild, name in ZEIGT_DORT)

    def arbeitet_auf(self, a: Abbild | None, holt: bool = False, umgezogen: bool = False) -> None:
        """Ab hier geht es auf diesem Bildschirm weiter. Ist es ein anderer als der, auf dem der Auftrag begann, sagt er es kurz, jeden nur einmal.
        holt: auch, wenn man ihn weggeschickt hat. umgezogen: Das Bild zeigt sicher einen neuen Bildschirm."""
        if a is None:
            return
        if umgezogen or self._liegt is not None and self._liegt[:2] != (a.links, a.oben):
            self.buehne_auf(a, holt)
        ecke, davor = (a.links, a.oben), self._arbeitet
        self._arbeitet = ecke
        if self._war is None or ecke == davor or ecke in self._war:
            return
        self._war |= {ecke}
        if self._fort is None or holt:
            satz = T("schirm.wechsel", wo=auf(name)) if (name := self.schirm_name(ecke)) else ""
            if satz:
                self.protokoll.schreibe("schirm_wechsel", nach=name)
                self.sag_schirm(satz)

    def nur_jetzt_auf(self, wahl: str) -> str:
        """Nur für diesen Auftrag auf diesem Bildschirm (Werte wie [augen] bildschirm), auch wenn sonst ein anderer fest eingestellt ist. Gibt, was Claude davon wissen muss."""
        alle = self._alle()
        monitore = self._monitore(alle)
        if len(alle) < 2 or (nr := ordnen.arbeitsschirm(monitore, wahl)) is None:
            return "So einen Bildschirm gibt es hier nicht. " + self.schirme_text()
        ziel, self._genannt = self._als_abbild(alle[nr]), True
        self.augen.nummer = nr
        self._war = (self._war or frozenset()) | {(ziel.links, ziel.oben)}  # er hat es verlangt: kein Satz dazu
        self.neues_bild()
        self.arbeitet_auf(ziel, umgezogen=True)
        self.protokoll.schreibe("schirm_nur_jetzt", nach=self.schirm_name(ziel))
        return f"Gilt für diesen Auftrag: Sie arbeiten jetzt auf dem Bildschirm {self.schirm_name(ziel) or nr}, neue Fenster kommen dorthin. Danach ist es wieder wie vorher. Für immer nur, wenn er das klar sagt; sind Sie nicht sicher, fragen Sie ihn am Schluss kurz."

    def sag_schirm(self, satz: str) -> None:
        """Das Hauptprogramm zeigt es zugleich an der Figur."""
        self.mund.sage(satz)

    def auftrag_zu_ende(self) -> None:
        """Vom Hauptprogramm nach jedem Auftrag: Gleich danach geht es auf demselben Bildschirm weiter (bleibt_auf)."""
        if self._war is not None:
            self._letzter_ort = (self._arbeitet, time.monotonic(), self._maus_liess)
            self.sag_inhalt(nochmal=True)  # gleich geht sie heim: Das letzte Foto sagt ihr, wo dort Text steht
        self._war = self._maus_liess = None

    def maus_gefuehrt(self) -> None:
        """Nach einer Handlung mit der Maus: Wo sie jetzt steht, hat Morph sie hingestellt. Das sagt nichts darüber, wo der Nutzer ist."""
        self._maus_liess = tuple(self.haende.cursor() or ()) or None  # beim Vergleichen der Modelle gibt es keine Hände, und Windows weiss es manchmal nicht

    def bleibt_auf(self) -> tuple | None:
        """Für augen.arbeits_schirm: der Bildschirm (Ecke) des letzten Auftrags, solange die Maus noch steht, wo er sie liess, oder gleich danach. None: der mit der Maus."""
        if self._letzter_ort is None:
            return None
        ecke, wann, maus = self._letzter_ort
        steht = maus is not None and max(abs(a - b) for a, b in zip(self.haende.cursor(), maus)) <= MAUS_STEHT_PX
        return ecke if steht or time.monotonic() - wann < DANACH_S else None

    # -- "Geh weg", "Geh auf den anderen Bildschirm", "Komm zurück", "Komm hierher" --
    def geh(self, wohin: str, klick: bool = False, selbst: bool = False) -> str:
        """wohin: aus geh_befehl. Gibt den Satz, den er dazu zeigt, "" heisst: Er geht wortlos. klick: mit dem Kreuz an ihm statt gesagt. selbst: Niemand schickte ihn (meide_film)."""
        alle = self._alle()
        monitore, jetzt = self._monitore(alle), next((i for i, s in enumerate(alle) if self._liegt is not None and tuple(s[:2]) == self._liegt[:2]), None)
        if wohin == "her" or not alle:
            if self._ging_selbst:
                self._ging_selbst = False
                self.merker.doch_da("video")
            if alle and self._fort is not None and self._nach_tafel is None and self._zuhause():  # er steht schon da, wo er wohnt, und soll trotzdem kommen: Ab jetzt geht er wieder mit
                self.heim = None
            self.bleibt_nicht_fort()
            if alle:
                self.buehne_auf(self._abbild_von(self._fort) or self._als_abbild(alle[ordnen.schirm_von(monitore, *self.haende.cursor())]))
            return ""
        jetzt = ordnen.schirm_von(monitore, *self.haende.cursor()) if jetzt is None else jetzt
        nr, satz, wie, ohne = None, "", "", len(alle) < 2
        eben = self.merker.eben()
        if wohin in WIE:  # gleich nach dem Weggehen gesagt, meint er den Bildschirm, von dem er ihn wegschickte, und so bleibt es in dieser Lage
            wie, weise = WIE[wohin]
            nr = next((i for i, s in enumerate(alle) if eben is not None and tuple(s[:2]) == eben[1]), jetzt)
            self._lernt(weise)
        elif wohin == "hier":
            nr = ordnen.schirm_von(monitore, *self.haende.cursor())
        elif wohin == "weg":  # in die Kante, auf dem anderen Bildschirm, wenn der frei ist, sonst hier; oder so, wie er es für diese Lage wollte
            lage, ecke = "video" if self._schaut_zu() else "sonst", tuple(alle[jetzt][:2])
            steckt = self._wie == "klein" or self._wie == "weg" and self._fort == ecke  # auch klein war er noch im Weg; oder er schaute nur kurz aus seiner Kante heraus
            bleibt = klick and (bool(getattr(self.freigabe, "offen", False)) or any(f["form"] in INHALT or f["form"] == "tafel" for f in self._stehen_da(ecke)))  # die Karte und die Tafel braucht er noch, und zwar hier
            weise = "hier" if steckt or bleibt else self.merker.wie(lage)
            if klick and weise == "normal":  # wer das Kreuz drückt, will ihn nicht mehr sehen
                weise = "hier"
            if weise in ("", "anderer") and not ohne:
                nr = self._anderer(monitore, jetzt, egal=weise == "anderer")
            wie = {"klein": "klein", "normal": ""}.get(weise, "weg")
            nr = jetzt if nr is None else nr
            self.merker.ging(lage, tuple(alle[jetzt][:2]))
            if not (steckt or selbst):
                self.merker.zaehle(lage)
        elif ohne:
            satz, wie, nr = T("schirm.nur_einer"), "klein", jetzt
        else:
            l, o, b, h = alle[jetzt]
            if (nr := ordnen.schirm_wort(monitore, wohin, (l + b / 2, o + h / 2))) is None:
                return self.kein_schirm()
            wie = "weg" if eben is not None and nr != jetzt else ""  # "Nein, auf den anderen": auch dort in die Kante. Sonst steht er dort wie immer
            self._lernt("anderer" if wie else "")
        self._platz_wie_sonst()
        ziel = self._als_abbild(alle[nr])
        with self._tafel_sperre:
            alt = self._abbild_von(self._liegt[:2]) if self._liegt is not None else None
            mit = nr != jetzt and alt is not None and any(f["form"] in INHALT or f["form"] == "tafel" for f in self._stehen_da((alt.links, alt.oben)))
            self._nach_tafel = None
            self._fort, self._wie, self.blieb = (ziel.links, ziel.oben), wie, nr == jetzt
            if nr == jetzt or not wie:  # auf dem anderen Bildschirm schlüpft er erst dort in die Kante
                self._abseits(wie, monitore)
            if mit:  # die Tafel geht mit ihm
                self._bringe(alt, ziel)
            else:
                self.buehne_zu(ziel) if self._liegt is not None else self.buehne_auf(ziel)
            if nr != jetzt and wie:
                self._abseits(wie, monitore)
        if wohin == "hier":
            self._neben_die_maus(ziel)
        self.protokoll.schreibe("abseits", wohin=wohin, wie=wie or "normal", schirm=self.schirm_name(ziel), **({"lage": (self.merker.eben() or ("",))[0]} if wohin == "weg" else {}))
        return satz

    @property
    def _klein(self) -> bool:
        """Steht er klein am Rand, oder ist er in der Kante verschwunden?"""
        return bool(self._wie)

    def _abseits(self, wie: str, monitore: list[dict] | None = None) -> None:
        self.buehne.sende({"art": "abseits", "an": bool(wie), **({"wie": wie} if wie else {}), **({"kanten": self._kanten(monitore)} if wie == "weg" else {})})

    def _kanten(self, monitore: list[dict] | None) -> dict[str, list[str]]:
        """Je Bildschirm (seine Ecke, wie die Seite ihn nennt), an welchen Kanten er sich verstecken darf. Von allen: Eine Karte holt die Bühne zwischendurch auf einen anderen."""
        monitore = monitore or []
        try:
            flaechen = {tuple(m["bereich"]): m.get("arbeit") for m in self.haende.monitore()}
        except Exception:  # noqa: BLE001  dann zählt die Taskleiste nicht
            flaechen = {}
        mit = [{**m, "arbeit": flaechen.get(tuple(m["bereich"]))} for m in monitore]
        return {f"{m['bereich'][0]},{m['bereich'][1]}": aussen(mit, i) for i, m in enumerate(mit)}

    def _lernt(self, weise: str) -> None:
        if weise and (lage := self.merker.anders(weise)):
            self.protokoll.schreibe("abseits_gemerkt", lage=lage, wie=weise)

    def _schaut_zu(self) -> bool:
        try:
            return bool(self.schaut_zu())
        except Exception as e:  # noqa: BLE001  Windows sagt es nicht: dann wie bei der Arbeit
            self.protokoll.schreibe("fehler", name="schaut_zu", grund=repr(e)[:200])
            return False

    def _anderer(self, monitore: list[dict], jetzt: int, egal: bool = False) -> int | None:
        """Der nächste andere Bildschirm, auf dem er niemanden stört. egal: Er hat es so verlangt, dann auch auf einem, auf dem etwas läuft."""
        maus, da = self.haende.cursor(), []
        try:
            vorn, fenster, flaechen = getattr(self.haende, "arbeitsfenster", lambda p: None)(None), self.haende.fenster(), {tuple(m["bereich"]): m.get("arbeit") for m in self.haende.monitore()}
        except Exception:  # noqa: BLE001
            vorn, fenster, flaechen = None, [], {}
        for i, m in enumerate(monitore):
            m = {**m, "arbeit": flaechen.get(tuple(m["bereich"]))}
            if i != jetzt and ((f := ist_frei(m, maus, vorn[1:5] if vorn else None, fenster)) or egal):
                da.append((not f, abs(m["bereich"][0] - monitore[jetzt]["bereich"][0]) + abs(m["bereich"][1] - monitore[jetzt]["bereich"][1]), i))
        return min(da)[2] if da else None

    def weg_satz(self, t: str) -> str:
        """Was nur gleich nach dem Weggehen etwas heisst ("Nein, auf den anderen"); "" sonst. t: norm(text)."""
        return self.merker.satz(t)

    def _neben_die_maus(self, a: Abbild) -> None:
        """Dorthin fliegt er, und dort ruht er auch, solange er hier bleiben soll: neben ihr, auf der Seite, auf der Platz ist, nie darauf."""
        x, y = self.haende.cursor()
        x, y = min(max(x, a.links), a.links + a.breite - 1), min(max(y, a.oben), a.oben + a.hoehe - 1)
        dort = (x + (-NEBEN_PX[0] if x > a.links + a.breite - 2 * NEBEN_PX[0] else NEBEN_PX[0]), y + (-NEBEN_PX[1] if y > a.oben + a.hoehe - 2 * NEBEN_PX[1] else NEBEN_PX[1]))
        self._hergeholt = True
        self.buehne.sende({"art": "platz", "wo": [round((dort[0] - a.links) / a.breite, 4), round((dort[1] - a.oben) / a.hoehe, 4)], "auf": [a.links, a.oben]})
        self.buehne.sende({"art": "flieg", "x": x, "y": y})

    def _platz_wie_sonst(self) -> None:
        """Er soll nicht mehr neben der Maus bleiben: Sein Ruheplatz ist wieder, wohin der Nutzer ihn zuletzt zog, sonst der Rand."""
        if self._hergeholt:
            self._hergeholt = False
            self.buehne.sende({"art": "platz", "wo": self.sein_platz(), **({"auf": list(auf)} if (auf := self.platz_auf()) else {})})

    def weggeschickt(self) -> bool:
        """Steht er anderswo, weil man ihn wegschickte? Dann holt ihn sein Name zurück. Wen man hergeholt hat, der bleibt."""
        return self._fort is not None and not self._hergeholt

    def bleibt_nicht_fort(self) -> None:
        """Man hat ihn gerufen oder ihm gesagt, wo er arbeiten soll."""
        self._platz_wie_sonst()
        if self._klein:
            self._abseits("")
        self._nach_tafel = None  # zuerst: Die Tastenschleife liest mit (wieder_weg)
        self._fort, self._wie = None, ""
        self._zieh_ein()
        if self._fort is None or self._liegt is not None and self._liegt[:2] == self._fort:
            self._leihe_aus()

    @property
    def heim(self) -> tuple | None:
        """Der Bildschirm, auf dem er wohnt."""
        return self._heim

    @heim.setter
    def heim(self, ecke: tuple | None) -> None:
        if ecke != self._heim:
            self._heim = ecke
            self.merke_heim(ecke)

    def _zieh_ein(self) -> None:
        """Nach Hause, wenn er eines hat und es den Bildschirm gerade gibt."""
        if self._heim is not None and self._abbild_von(self._heim) is not None:
            self._fort, self._hergeholt = self._heim, True

    def _gehoert(self) -> tuple | None:
        """Der Bildschirm, auf dem er steht oder auf den er zurückgeht, sobald die Tafel weg ist, mit der er kam. None: Er geht mit dem Nutzer."""
        return self._nach_tafel or self._fort

    def _zuhause(self) -> bool:
        """Steht er da wie sonst, weder weggeschickt noch zur Maus geholt? Auch, wenn er nur mit einer Tafel auf einem anderen Bildschirm ist."""
        return self._fort is None or self._gehoert() == self._heim and self._hergeholt and not self._klein

    def _mit_der_tafel(self, ecke: tuple) -> None:
        """Eine Tafel kommt auf diesen Bildschirm, und er mit ihr. Hat er einen eigenen Platz, bleibt der, wo er ist: Er ist bei ihr, solange sie dasteht, und geht danach zurück (wieder_weg)."""
        if self._fort is not None:
            daheim = self._gehoert()
            self._fort, self._nach_tafel = ecke, daheim if daheim != ecke else None

    def _haelt_tafel(self) -> bool:
        """Zieht der Nutzer gerade eine Tafel herüber?"""
        return self._haelt is not None and bool(self._stehen_da(self._haelt[0]))

    # -- mit der Maus über die Kante gezogen (web/bedienung.js, hinueber) --
    _zog: tuple | None = None  # wie es war, als er ihn anfasste: (wo die Bühne lag, _fort, _hergeholt, _nach_tafel)

    def hinueber(self, x: float, y: float, tafel: bool = False) -> bool:
        """Er zieht die Figur (oder eine Tafel) über die Kante: Die Bühne geht mit, noch während er hält. Die Figur ist ab jetzt dort zu Hause: Keine Handlung holt sie ihm aus der Hand zurück.
        Mit einer Tafel ist sie nur auf Besuch. False: Dort ist kein anderer Bildschirm."""
        ziel = next((s for s in self._alle() if s[0] <= x < s[0] + s[2] and s[1] <= y < s[1] + s[3]), None)
        if self._liegt is None or ziel is None or tuple(ziel[:2]) == self._liegt[:2]:
            return False
        if not tafel:
            if self._zog is None or self._klein:  # aus der Ecke gezogen ist er zurückgerufen
                self._zog = (self._liegt[:2], None, False, None) if self._klein else (self._liegt[:2], self._fort, self._hergeholt, self._nach_tafel)
            self._wohnt_auf(tuple(ziel[:2]))
        else:
            von = self._haelt[0] if self._haelt is not None else self._liegt[:2]
            self._haelt = (von, tuple(ziel[:2])) if von != tuple(ziel[:2]) else None
            self._mit_der_tafel(tuple(ziel[:2]))
        self.buehne_auf(self._als_abbild(ziel))
        return True

    def _wohnt_auf(self, ecke: tuple) -> None:
        """Wie nach "Bleib hier": Er steht auf diesem Bildschirm, auch wenn die Maus oder die Arbeit anderswo ist."""
        if self._klein:
            self._abseits("")
        self._nach_tafel = None
        self._fort, self._wie, self._hergeholt = ecke, "", True

    def tafel_drueben(self, nr: str, kasten: list, ecke: tuple) -> bool:
        """Er hat eine Tafel auf diesen anderen Bildschirm gezogen und dort losgelassen (kasten in echten Pixeln). Die übrigen kommen mit: Es gibt nur eine Bühne, sonst wären sie weg."""
        try:
            with self._tafel_sperre:
                f, neu = next((f for f in self._stehen_da() if f.get("nr") == nr), None), self._abbild_von(ecke)
                alt = self._abbild_von(f.get("schirm")) if f is not None else None
                if alt is None or neu is None:
                    return False
                if (alt.links, alt.oben) == ecke:  # er brachte sie wieder zurück
                    return self.tafel_gelegt(nr, kasten)
                with self._auf(alt):
                    t = f if f["form"] == "tafel" else self._gemeinte()
                self._bringe(alt, neu, (t, [*neu.zum_bild(*kasten[:2]), *neu.zum_bild(*kasten[2:])]) if t is not None else None)
                self._halte(60)
                self.protokoll.schreibe("tafel_gezogen", nach=self.schirm_name(ecke))
                return True
        finally:  # erst jetzt: Bis dahin stand sie bei den Zeichnungen noch drüben
            self._haelt = None

    def figur_gelegt(self) -> None:
        """Losgelassen. Drüben: Dort wohnt er, und was an der Tafel stand, kommt mit. Doch wieder zurück: Es bleibt, wie es war. Sonst holte er ihn höchstens aus seiner Ecke, oder er legte ihn auf dem
        Bildschirm ab, auf den er nur kam, um etwas zu zeigen oder mit einer Tafel: Dann bleibt er dort."""
        zog, self._zog = self._zog, None
        if zog is None:
            if self._klein:
                self.bleibt_nicht_fort()
            elif self._hergeholt and not self._geliehen and self._liegt is not None and self._liegt[:2] != self._gehoert():
                war, self._nach_tafel = self._gehoert(), None
                self._fort = self._liegt[:2]
                self.heim = self._fort if war == self.heim else self.heim
            return
        if self._liegt is not None and self._liegt[:2] == zog[0]:
            _, self._fort, self._hergeholt, self._nach_tafel = zog
            return
        neu, alt = self._abbild_von(self._fort), self._abbild_von(zog[0])
        self.protokoll.schreibe("figur_gezogen", nach=self.schirm_name(self._fort))
        self.heim = self._fort
        if neu is not None and alt is not None and any(f["form"] in INHALT or f["form"] == "tafel" for f in self._stehen_da(zog[0])):
            with self._tafel_sperre:
                self._bringe(alt, neu)

    # -- er weiss, wo er steht, und lernt, wo er stört --
    _film: bool = False  # läuft vorn schon länger etwas, dem der Nutzer zuschaut?
    _film_um = _film_blick = _da_seit = 0.0  # wann zuletzt, der nächste Blick, und seit wann er dabei wieder zu sehen ist
    _ging_selbst = False
    besprechung = staticmethod(lambda: False)  # vom Hauptprogramm: Ist eine Videokonferenz offen?
    fuellt_alles = staticmethod(lambda: False)  # und: Füllt, was vorn läuft, den ganzen Bildschirm (Film, Präsentation)?
    andere_sehen_ihn = staticmethod(lambda: False)  # und: Ist er in Aufnahmen und Bildschirmfreigaben mit drauf (Videomodus)?

    def meide_film(self) -> None:
        """Aus der Tastenschleife: Schickte man ihn beim Zuschauen schon zweimal weg, geht er dort von selbst, sobald es beginnt, auch wieder, nachdem man ihn kurz etwas fragte. Ist es vorbei, ist er wieder da."""
        jetzt = time.monotonic()
        if jetzt < self._film_blick or not (self._ging_selbst or self.merker.meidet("video")):
            return
        self._film_blick = jetzt + FILM_BLICK_S
        if not self._zuhause() or self._war is not None or getattr(self.freigabe, "offen", False):
            self._da_seit = jetzt
        if self._schaut_zu():
            self._film_um = jetzt
            if self._zuhause() and self._stoert_dort() and self.merker.meidet("video") and (not self._film or jetzt - self._da_seit > WIEDER_WEG_S) and self._war is None and not getattr(self.freigabe, "offen", False):
                self._film, self._ging_selbst, self._da_seit = True, True, jetzt
                self.geh("weg", selbst=True)
        elif self._film and jetzt - self._film_um > FILM_AUS_S:  # eine Pause im Film ist noch kein Ende
            if self._ging_selbst and self._fort is not None and self._war is None:
                self.bleibt_nicht_fort()
            self._film = self._ging_selbst = False

    def _stoert_dort(self) -> bool:
        """Läuft der Film auf dem Bildschirm, auf dem er wohnt? Auf dem anderen stört er niemanden. Geht er sonst mit, ist es immer dieser."""
        vorn = getattr(self.haende, "arbeitsfenster", lambda p: None)(None) if self._fort is not None else None
        return vorn is None or (s := self._abbild_von(self._fort)) is None or s.drin((vorn[1] + vorn[3]) // 2, (vorn[2] + vorn[4]) // 2)

    def figur_text(self) -> str:
        """Für Claude, mit dem Auftrag: wo seine Figur gerade etwas verdecken könnte, und ob andere sie sehen. Auf seinen Bildern fehlt sie. "": Sie stört wohl niemanden, oder die Bühne sagt es nicht."""
        ort = getattr(self.buehne, "figur_ort", None)
        if ort is None or self._klein or self.weggeschickt():  # das Zweite steht schon unter "Eingestellt"
            return ""
        x, y, r = ort
        vorn = getattr(self.haende, "arbeitsfenster", lambda p: None)(None)
        alles, reden = bool(self.fuellt_alles()), bool(self.besprechung())
        darueber = vorn is not None and vorn[1] <= x < vorn[3] and vorn[2] <= y < vorn[4]
        if not (darueber or alles or reden):
            return ""
        a = self._abbild
        wo = f", im Bild bei {a.zum_bild(x, y)[0]},{a.zum_bild(x, y)[1]} und rund {round(2 * r * a.bild_breite / a.breite)} Pixel gross" if a is not None and a.drin(x, y) else ""
        return ("Ihre Figur steht " + ("über dem vorderen Fenster" if darueber else "neben dem vorderen Fenster") + wo + " (auf Ihren Bildern fehlt sie)." +
                (" Vorn füllt etwas den ganzen Bildschirm." if alles else "") + (" Eine Besprechung ist offen." if reden else "") +
                (f" In einer Bildschirmfreigabe sehen andere sie{'' if self.andere_sehen_ihn() else ' nicht'}." if alles or reden else "") + " Nur wenn sie genau das verdeckt, worum es ihm geht, gehen Sie mit «Geh weg» (`einstellung`) von selbst; sonst kein Wort darüber.")

    def zur_karte(self, da: bool) -> None:
        """Weggeschickt oder hergeholt, und eine Karte braucht den Nutzer: Sie steht auf dem Bildschirm, auf dem gearbeitet wird, und danach geht er wieder. Auf dem anderen sähe er sie vielleicht nicht."""
        if self._fort is not None and self._war is not None:
            self.buehne_zu(self._abbild_von(self._arbeitet) if da else self._abbild_von(self._fort))

    # -- Die Zeichen eines Reflexes (reflexzeichen.py) --
    _geliehen = False  # die Bühne liegt gerade beim Reflex, und die Figur, die man woandershin schickte, ist so lange nicht zu sehen
    _zeichen_bis = 0.0  # so lange steht dort noch etwas

    def zeichen_bei(self, kasten=None) -> None:
        """Ein Reflex beginnt in diesem Kasten (links, oben, rechts, unten; ohne: im vorderen Fenster): Die Bühne liegt auf diesem Bildschirm. Wer weggeschickt ist, bleibt weg."""
        self._zeichen_bis, alle = float("inf"), self._alle()
        if len(alle) < 2 or self._liegt is None:
            return
        if not kasten:
            vorn = getattr(self.haende, "arbeitsfenster", lambda p: None)(None)
            kasten = vorn[1:5] if vorn else None
        punkt = ((kasten[0] + kasten[2]) // 2, (kasten[1] + kasten[3]) // 2) if kasten else self.haende.cursor()
        ziel = self._als_abbild(alle[ordnen.schirm_von(self._monitore(alle), *punkt)])
        if self._liegt[:2] == (ziel.links, ziel.oben):
            return
        if self._fort is None:  # er arbeitet jetzt dort, wie bei jeder anderen Handlung
            return self.arbeitet_auf(ziel)
        if (ziel.links, ziel.oben) != self._fort:
            self._geliehen = True
            self.buehne.sende({"art": "leihe", "an": True})  # zuerst: Er kommt nicht mit
        self.buehne_auf(ziel)

    def _leihe_aus(self) -> None:
        if self._geliehen:
            self._geliehen = False
            self.buehne.sende({"art": "leihe", "an": False})

    def zeichen_zu_ende(self, s: float) -> None:
        self._zeichen_bis = time.monotonic() + s

    def wieder_weg(self) -> None:
        """Aus der Tastenschleife: Musste er kurz herkommen, um etwas zu zeigen, geht er wieder, sobald es nicht mehr dasteht. Kam er mit einer Tafel, geht er nach ihr."""
        if (daheim := self._nach_tafel) is not None and self._war is None and not self._haelt_tafel() and not self._stehen_da(self._fort):
            self._nach_tafel = None
            if self._abbild_von(daheim) is not None:
                self._fort = daheim
            else:  # diesen Bildschirm gibt es nicht mehr
                self.bleibt_nicht_fort()
        if self._fort is not None and self._war is None and self._liegt is not None and self._liegt[:2] != self._fort and time.monotonic() > self._zeichen_bis:
            jetzt, ort = time.monotonic(), self._liegt[:2]
            if not any(jetzt - seit < dauer and f.get("schirm") == ort for seit, dauer, f in list(self.zeichnungen)):
                self.buehne_auf(self._abbild_von(self._fort) or self._als_abbild(self.augen.schirm()))

    # -- Beim Teilen (Videomodus: Discord, Teams, OBS) --
    _teilen: tuple = (-1e9, None, 0.0)  # (nächster Blick, auf welchem anderen Bildschirm der Nutzer ist, seit wann)

    def beim_teilen(self) -> None:
        """Aus der Tastenschleife, nur im Videomodus: Wer teilt oder aufnimmt, will ihn dort haben, wo er selbst gerade ist, auch ohne Auftrag. Nannte er einen Bildschirm ("Bleib links", "Arbeite rechts"),
        bleibt er dort. Er kommt nicht nach, solange er arbeitet, eine Tafel steht oder die Maus noch liegt, wo er sie selbst liess."""
        jetzt, (ab, dort, seit) = time.monotonic(), self._teilen
        if jetzt < ab:
            return
        self._teilen = (jetzt + 0.5, None, 0.0)
        if self._fort is not None or self._war is not None or self._liegt is None or getattr(self.augen, "fester_schirm", lambda: None)() is not None or self.bleibt_auf() is not None or self.tafel_steht():
            return
        if len(alle := self._alle()) < 2:
            return
        schirm = alle[ordnen.schirm_von(self._monitore(alle), *self.haende.cursor())]
        if (hier := tuple(schirm[:2])) == self._liegt[:2]:
            return
        self._teilen = (jetzt + 0.5, hier, seit if hier == dort else jetzt)
        if hier == dort and jetzt - seit >= TEILEN_S:  # nicht bei jedem kurzen Ausflug der Maus
            self.protokoll.schreibe("schirm_teilen")
            self.buehne_auf(self._als_abbild(schirm))

    def umkreist_bei(self, x: float | None, y: float | None, fertig: bool = False) -> None:
        """Er umkreist etwas mit der Maus: Die Bühne kommt zu seinem Strich, sonst sähe er ihn nicht. Ist er fertig, gilt der Bereich auf diesem Bildschirm."""
        if x is None:
            return
        self.marke_zog_um(x, y, True)
        if fertig and hasattr(self.augen, "wechsel_zu"):
            self.augen.wechsel_zu(x, y)

    def marke_zog_um(self, x: float, y: float, sicher: bool = False) -> None:
        """Vom Faden der Marken: Das Fenster, an dem eine haftet, liegt jetzt hier. Ist es ein anderer Bildschirm, kommt die Bühne mit, ausser auf ihrem steht eine
        Tafel: Die soll ihm niemand wegnehmen (sicher: doch, er zeigt gerade selbst dorthin)."""
        l, o, b, h = self._liegt or (0, 0, 0, 0)
        if not b or l <= x < l + b and o <= y < o + h or not sicher and self._stehen_da((l, o)):
            return
        if neu := next((s for s in self._alle() if s[0] <= x < s[0] + s[2] and s[1] <= y < s[1] + s[3]), None):
            self.buehne_auf(self._als_abbild(neu), holt=sicher)

    # -- Zeichnungen, die dastehen (ohne Marken) --
    def _stehen_da(self, ort: tuple | None = None) -> list[dict]:
        jetzt = time.monotonic()
        return [f for seit, dauer, f in list(self.zeichnungen) if jetzt - seit < dauer and "marke" not in f and (ort is None or f.get("schirm") == ort)]

    def tafel_steht(self) -> bool:
        return any(f["form"] in INHALT or f["form"] == "tafel" for f in self._stehen_da())

    def _wo_steht_sie(self, da: list[dict] | None = None) -> Abbild | None:
        """Wo die Bühne liegt, geht vor: Das sieht er. Sonst dort, wo zuletzt gezeichnet wurde."""
        orte = [f.get("schirm") for f in (self._stehen_da() if da is None else da)]
        return self._abbild_von(self._liegt[:2] if self._liegt and self._liegt[:2] in orte else orte[-1] if orte else None)

    # -- der Anfang eines Auftrags --
    def buehne_zum_auftrag(self) -> None:
        """Die Augen haben ihren Bildschirm gewählt (den eingestellten oder den mit der Maus). Dorthin kommt auch die Bühne, ausser er redet von dem, was auf einem
        anderen steht. Nennt er den Bildschirm selbst, gilt der für Bild und Tafel."""
        satz, self._satz_neu = self._satz_neu, ""
        self.tafel_abbild, self._gewuenscht, self._genannt = None, False, False
        if wunsch := schirm_wunsch(satz) if satz else "":
            alle, (l, o, b, h) = self._alle(), self.augen.schirm()
            nr = ordnen.schirm_wort(self._monitore(alle), wunsch, (l + b / 2, o + h / 2)) if len(alle) > 1 else None
            if nr is not None:
                self.augen.nummer, self._gewuenscht, self._genannt = nr, True, True
        elif satz and _HIER_DORT.search(satz) and self.bleibt_auf() is not None and getattr(self.augen, "fester_schirm", lambda: None)() is None and hasattr(self.augen, "zeiger_schirm"):
            self.augen.nummer = self.augen.zeiger_schirm()  # "Was ist das hier?": Er zeigt auf etwas, auch gleich nach dem letzten Auftrag
        ort = hier = self._als_abbild(self.augen.schirm())
        self._arbeitet, self._war, self._maus_liess = (hier.links, hier.oben), frozenset({(hier.links, hier.oben)}) if self.im_auftrag() else None, None
        if self._fort is not None and self._abbild_von(self._fort) is None:  # diesen Bildschirm gibt es nicht mehr
            self.bleibt_nicht_fort()
        elif self._fort is None:  # beim Start, oder sein Bildschirm ist wieder da
            self._zieh_ein()
        if satz and not self._gewuenscht and (da := self._stehen_da()):
            f = da[-1] if self._antwortet else meint_die_andere(satz, da)
            if f is None and self._vorgemerkt and not _WOANDERS.search(satz) and len(satz.split()) <= (8 if self._redet_davon else 3):  # "Das stimmt nicht", "Hä?": Er sieht sie ja gerade an
                f = da[-1]
            dort = self._abbild_von(f.get("schirm")) if f is not None else None
            if dort is not None and (dort.links, dort.oben) != (hier.links, hier.oben):
                ort = self.tafel_abbild = dort
                with self._auf(dort), self._tafel_sperre:
                    self._halte(60)
            elif not self._stehen_da((hier.links, hier.oben)):
                self._zur_tafel = False  # auf seinem Bildschirm steht nichts, woran es weiterginge
        self.buehne_auf(ort, holt=self._gewuenscht or ort is not hier)

    def schirm_hinweis(self) -> str:
        """Für Claude: Er muss den genannten Bildschirm nicht erst holen."""
        return "Bildschirm: Das Bild zeigt schon den Bildschirm, den der Nutzer nennt, und dort steht, was Sie zeichnen. Kein `bildschirm`." if self._genannt else ""

    @staticmethod
    def _monitore(alle: list[tuple]) -> list[dict]:
        return [{"bereich": (l, o, l + b, o + h)} for l, o, b, h in alle]

    # -- wo ein Aufruf zeichnet --
    def _waehle_ort(self, name: str, a: tuple, kw: dict):
        """Gibt den Ort für den Faden und legt die Bühne dorthin. Unter der Sperre der Tafel."""
        wert = lambda i, k, sonst=None: kw.get(k, a[i] if len(a) > i else sonst)  # noqa: E731
        if name in ("_w_zeichne", "_w_erklaere", "erklaere_weiter") or name.startswith("vorgezogen_"):
            eingabe, schritte = None, ()
            if name.startswith("vorgezogen_"):  # (eingabe, formen), beim Modell (eingabe, davor, form) oder (eingabe, form)
                eingabe, *rest = a
                formen = [f for r in rest for f in ([r] if isinstance(r, dict) else r)]
            elif name == "_w_zeichne":
                formen = wert(0, "formen", ())
            else:
                schritte = wert(0, "schritte", ())
                formen = [f for s in schritte for f in s.get("formen", ())]
            if name != "erklaere_weiter":  # dort hat es der Mitzeichner schon gesagt
                self.sinn_merken(getattr(getattr(eingabe, "strom", None), "wurzel", None) if name.startswith("vorgezogen_") else kw)
            formen, namen = [f for f in formen if isinstance(f, dict)], [h["name"] for s in schritte for h in s.get("hebe", ()) if h.get("name")]
            self.urteile(name, formen, namen)
            ort = self._ort_fuer(name, formen, namen, eingabe)
            with self._auf(ort):
                wo = self.abbild
            if ort is None or self._gewuenscht or self.tafel_abbild is None and not self._am_platz():
                self.arbeitet_auf(wo, holt=True)  # es zeigt auf ein Fenster, das dort liegt
            else:
                self.buehne_zu(wo)
            with self._auf(ort):
                self.sag_inhalt()  # damit sich auch die Figur daneben auf keinen Text setzt
            return ort
        if name == "_w_ausschnitt" and wert(0, "was") not in ("tafel", "zeichnung"):  # der Bildschirm im Bild, samt dem, was darauf zeigt
            self.buehne_zu(self._abbild)
            return None
        da = self._stehen_da()
        if name == "_w_ausschnitt" and wert(2, "name"):
            da = [f for f in self._genannte(wert(2, "name")) if "marke" not in f] or da
        elif name == "modell_aendern" or wert(0, "was") == "modell":
            da = [f for f in da if f["form"] == "modell"][-1:]
        dort = self._wo_steht_sie(da)
        if name not in ("faerbbar", "_welche"):  # die fragen nur
            self.buehne_zu(dort)
        return dort

    def _ort_fuer(self, name: str, formen: list[dict], namen: list[str], eingabe=None):
        if self._abbild is None:
            return None
        e = self._vorgezogen if name == "_w_zeichne" else eingabe
        if e is not None and getattr(e, "gelegt", None) or name in ("_w_erklaere", "erklaere_weiter") and self._erklaerte:  # was schon steht, wird dort fertig, wo es begann
            return TAFEL
        dort = self.tafel_abbild
        auf_ihr = self._stehen_da((dort.links, dort.oben)) if dort is not None else []
        aufs_fenster = [f for f in formen if f.get("form") in ZEIGT and {"x", "y", "x2", "y2"} <= set(f) and not self._am_inhalt(f, auf_ihr)]
        if name == "_w_zeichne" and aufs_fenster and all(f.get("form") in ZEIGT for f in formen):
            return None  # Marken und Striche: Die gehören zum Fenster im Bild
        if self._gewuenscht:
            return TAFEL
        if name in ("_w_erklaere", "erklaere_weiter") and aufs_fenster:  # sie zeigt auch auf Fenster: Dann gehört sie dorthin, wo die liegen
            self.tafel_abbild = None
        elif dort is None and (f := self._steht_anderswo(formen, namen)) is not None:
            self.tafel_abbild = self._abbild_von(f.get("schirm"))
        elif dort is None and not self._am_platz() and not self._stehen_da((self._abbild.links, self._abbild.oben)):
            self.tafel_abbild = self._abbild_von(self._fort or self._arbeitet)  # er sah nur kurz auf einen anderen, oder er ist weggeschickt: Eine neue Tafel steht, wo er ist
        elif dort is None and not aufs_fenster and self._fort is None and not self._will_dorthin and any(f.get("form") in INHALT and "x" not in f for f in formen) and not self._stehen_da((self._abbild.links, self._abbild.oben)):
            if (ecke := self._anderer_schirm(formen, "gross" if name in ("_w_erklaere", "erklaere_weiter") else "")) is not None:
                self.tafel_abbild = self._abbild_von(ecke)  # hier stünde sie im Weg, dort nicht (tafelwahl.py)
        return TAFEL

    def _am_platz(self) -> bool:
        """Zeigt das letzte Bild den Bildschirm, auf dem er in diesem Auftrag arbeitet (weggeschickt: auf dem die Figur steht)?"""
        ort = self._fort or self._arbeitet
        return ort is None or self._abbild is None or ort == (self._abbild.links, self._abbild.oben)

    def _steht_anderswo(self, formen: list[dict], namen: list[str]) -> dict | None:
        """Claude nennt etwas beim Namen, das auf dem anderen Bildschirm steht und hier nicht: Dann geht es dort weiter, statt dass es zweimal dasteht."""
        hier, klein = (self._abbild.links, self._abbild.oben), {str(n).lower() for n in namen}
        gemeint = [f for f in self._stehen_da() if f.get("name") and str(f["name"]).lower() in klein or any(self._dasselbe(g, f) for g in formen)]
        return None if any(f.get("schirm") == hier for f in gemeint) else gemeint[-1] if gemeint else None

    def _dasselbe(self, g: dict, f: dict) -> bool:
        """Meint die neue Form g das, was als f schon dasteht?"""
        from .werkzeuge import EINMALIG
        name = str(g.get("name") or "").strip().lower()
        if name and name in (str(f.get("name", "")).lower(), f.get("nr")):
            return True
        if g.get("form") != f["form"] or f["form"] not in EINMALIG:
            return False
        if g.get("vorlage") and self.modelle is not None and self.modelle.vorlage(g) == f.get("text"):
            return True
        return bool(g.get("text")) and str(g["text"]).strip().lower() == str(f.get("text", "")).lower()

    def _nur_hier(self, davor: set) -> None:
        """Nach dem Zeichnen: Eine Tafel steht auf genau einem Bildschirm. Was anderswo flüchtig war, zu einer Erklärung gehörte oder dasselbe zeigt, ist dort weg; was er
        ausdrücklich stehen lassen wollte, bleibt. davor: die Nummern, die vorher schon dastanden."""
        with self._tafel_sperre:
            if self.abbild is None or not (neu := [f for f in self._stehen_da(self._hier()) if (f["form"] in INHALT or f["form"] == "tafel") and f.get("nr") not in davor]):
                return
            weg = [f for f in self._stehen_da() if f.get("schirm") != self._hier() and f.get("nr") and (not f.get("bleibt") or f.get("lektion") or any(self._dasselbe(g, f) for g in neu))]
            if weg:
                self._nimm(weg)

    # -- "Tafel auf den anderen Bildschirm", "Zeig es links" --
    def tafel_auf_schirm(self, wohin: str) -> str:
        """Was dasteht, zieht um, auch mitten in der Erklärung. wohin: "linken", "oberen", "anderen", "haupt", "ersten", "zweiten", "hier" oder nur "links", "oben" ...:
        der Bildschirm auf dieser Seite, und gibt es dort keinen, der Rand. Gibt den Schlüssel für die Antwort (texte.py)."""
        with self._tafel_sperre:
            alt, alle = self._wo_steht_sie(), self._alle()
            if alt is None or not self.tafel_steht():
                return "tafel.keine"
            monitore = self._monitore(alle)
            jetzt = next((i for i, s in enumerate(alle) if tuple(s[:2]) == (alt.links, alt.oben)), None)
            if wohin in ("links", "rechts", "oben", "unten"):
                nr = ordnen.nachbar(monitore, jetzt, wohin) if jetzt is not None else None
                if nr is None:
                    with self._auf(alt):
                        self.buehne_zu(alt)
                        self.tafel_umziehen(wohin)
                    return "tafel.umgezogen"
            else:
                ort = self.haende.cursor() if wohin == "hier" else (alt.links + alt.breite / 2, alt.oben + alt.hoehe / 2)
                nr = ordnen.schirm_wort(monitore, wohin, ort) if len(alle) > 1 else None
            if nr is None:
                return "tafel.ein_schirm"
            if nr == jetzt:
                self.buehne_zu(alt)
                return "tafel.schon_dort"
            self._bringe(alt, neu := self._als_abbild(alle[nr]))
            self._mit_der_tafel((neu.links, neu.oben))
            return "tafel.umgezogen"

    def _bringe(self, alt: Abbild, neu: Abbild, gelegt: tuple[dict, list] | None = None) -> None:
        """Alles, was auf dem einen Bildschirm an der Tafel steht, an dieselbe Stelle auf dem anderen, im Verhältnis gleich gross. gelegt: Diese Tafel hat er in dieses Feld gezogen (Bildpixel, neu)."""
        from .brett import nacheinander, verlege
        from .platz import innen, kopf_mit
        mit = [f for f in self._stehen_da((alt.links, alt.oben)) if f.get("nr")]
        tafeln, wege = [f for f in mit if f["form"] == "tafel"], {}
        with self._auf(neu):
            for t in tafeln:
                hin = gelegt is not None and t["nr"] == gelegt[0].get("nr")
                feld = gelegt[1] if hin else self._auf_neuem_schirm(alt, t)
                q = (feld[2] - feld[0]) / max(t["x2"] - t["x"], 1)
                wege[t["nr"]] = (t, {**t, **dict(zip(("x", "y", "x2", "y2"), feld)), "gross": t.get("gross", 1.0) * q, **kopf_mit(t, q), **({"gestellt": True, "verschoben": True} if hin else {})}, q)

        def weg(f: dict) -> tuple[float, float, float]:
            from .werkzeuge import umriss
            t = next((t for t in reversed(tafeln) if self._auf_tafel(umriss(f), [t])), None)
            if t is None and gelegt is not None and gelegt[0].get("nr") is None:  # einzelne Formen, zusammen gezogen
                (r, z), q = gelegt, (gelegt[1][2] - gelegt[1][0]) / max(gelegt[0]["x2"] - gelegt[0]["x"], 1)
                return q, z[0] - q * r["x"], z[1] - q * r["y"]
            if t is None:  # auf keiner Tafel: dieselbe Stelle im Verhältnis
                r = umriss(f)
                return 1.0, (r["x"] + r["x2"]) / 2 * (neu.bild_breite / alt.bild_breite - 1), (r["y"] + r["y2"]) / 2 * (neu.bild_hoehe / alt.bild_hoehe - 1)
            _, n, q = wege[t["nr"]]
            (l, o, *_), (l2, o2, *_) = innen(t), innen(n)
            return q, l2 - q * l, o2 - q * o
        nummern, davor = {f["nr"] for f in mit}, self._umzug
        neue = {f["nr"]: {**(wege[f["nr"]][1] if f["form"] == "tafel" else verlege(f, weg(f))), "schirm": (neu.links, neu.oben)} for f in mit}
        if (t := next((t for t in reversed(tafeln) if self._erklaert_an(t)), None)) is not None:  # für die Schritte einer laufenden Erklärung, die noch kommen
            _, n, q = wege[t["nr"]]
            (l, o, *_), (l2, o2, *_) = innen(t), innen(n)
            self._umzug = (n, nacheinander((q, l2 - q * l, o2 - q * o), davor[1] if davor else (1.0, 0.0, 0.0)))
        self.zeichnungen = [(z[0], z[1], neue[z[2]["nr"]]) if z[2].get("nr") in nummern and "marke" not in z[2] else z for z in self.zeichnungen]
        self._fluss, self._davor = None, []
        self.tafel_abbild = None if self._abbild is not None and (neu.links, neu.oben) == (self._abbild.links, self._abbild.oben) else neu
        self._gewuenscht = True
        with self._auf(neu):
            self.buehne_auf(neu)
            self._zeichne_neu()  # am alten Ort ist sie damit weg

    # -- "Schieb Brave auf den linken Bildschirm" --
    def fenster_auf_schirm(self, name: str, wohin: str) -> bool:
        """Ohne Claude: das Fenster (oder "fenster": das vordere) in gleicher Grösse auf diesen Bildschirm und nach vorn. False: Das soll Claude versuchen, etwa weil das
        Programm gar nicht offen ist. Gesperrte Fenster rührt er nicht an."""
        from .pfoertner import gesperrt
        legen, monitore = getattr(self.haende, "auf_schirm", None), self.haende.monitore()
        if legen is None or len(monitore) < 2:
            return False
        if name in ("fenster", "window"):
            vorn = self.haende.vorn_merken()
            f = next((f for f in self.haende.fenster() if getattr(f, "hwnd", None) == vorn), None)
        else:
            f = self.haende.finde_fenster(name)
        if f is None or gesperrt(f.prozess, f.titel, self.regeln):
            return False
        try:
            if getattr(f, "klein", False):  # Minimiertes liegt für Windows weit links draussen (-32000): Wo es wirklich liegt, zeigt sich erst danach
                self.haende.platziere(f, "vorn")
                f = next((g for g in self.haende.fenster() if getattr(g, "hwnd", None) == f.hwnd), f)
            nr = ordnen.schirm_wort(monitore, wohin, self.haende.cursor() if wohin == "hier" else ordnen.mitte(f))
            if nr is None:
                return False
            self.haende.platziere(f, "vorn")
            if ordnen.schirm_von(monitore, *ordnen.mitte(f)) != nr:
                legen(f, monitore[nr]["arbeit"])
        except OSError as e:
            self.protokoll.schreibe("fehler", name="schieben", grund=repr(e)[:200])
            return False
        self.protokoll.schreibe("schieben", prozess=f.prozess, schirm=nr)
        return True
