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

TAFEL = object()  # für den Faden: dort, wo die Tafel dieses Auftrags steht, auch wenn sie mittendrin umzieht
ZEIGT = ("kreis", "rahmen", "pfeil", "unterstrich", "linie", "text", "freihand")
# Hier handelt oder zeigt er auf ein Fenster: Dann muss die Bühne dort liegen, wo er es sieht
ZEIGT_DORT = frozenset({"zeige", "fuehre"})  # das geht nur dort, wo es steht: Dafür kommt er auch, wenn man ihn weggeschickt hat, und geht danach wieder
DANACH_S = 20.0  # so lange nach einem Auftrag geht es auf demselben Bildschirm weiter, auch wenn die Maus inzwischen auf einem anderen ist
WEG_S = 60.0  # von hier und eben schon von dort weggeschickt: Dann hilft nur noch der Rand
MAUS_STEHT_PX = 4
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
    """Wohin mit ihm? "weg", "her" (zurück wie sonst), "hier" (zur Maus, und dort bleibt er), ein Bildschirm ("anderen", "linken", "oberen") oder "": Davon ist nicht die Rede. t: norm(text)."""
    t = _FLUCH.sub("", f"{t} ").strip()
    if (m := GEH_AUF.match(t)) and (wo := m["w"] or m["w2"] or m["w3"]):
        return _WELCHER[wo]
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
    _klein = False  # und dort klein am Rand, weil es keinen anderen gibt
    _verscheucht: dict = {}  # Ecke -> wann er dort weggeschickt wurde; nie verändert, nur ersetzt
    _arbeitet: tuple | None = None  # auf welchem Bildschirm dieser Auftrag läuft (Ecke): dort, wo er begann
    _war: frozenset | None = None  # wo er in diesem Auftrag schon war; None: Es läuft keiner
    _letzter_ort: tuple | None = None  # der letzte Auftrag: (Ecke, wann zu Ende, wo er die Maus stehen liess oder None)
    _maus_liess: tuple | None = None
    sein_platz = staticmethod(lambda: None)  # vom Hauptprogramm: wohin er die Figur zuletzt zog, als Anteil des Bildschirms (bedienung.py)
    im_auftrag = staticmethod(lambda: True)  # vom Hauptprogramm: Läuft einer? Die Bühne wird auch beim Start und nach dem Umstellen gelegt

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
        self.buehne.sende({"art": "schirm", "links": a.links, "oben": a.oben, "breite": a.breite, "hoehe": a.hoehe})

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

    def sag_schirm(self, satz: str) -> None:
        """Das Hauptprogramm zeigt es zugleich an der Figur."""
        self.mund.sage(satz)

    def auftrag_zu_ende(self) -> None:
        """Vom Hauptprogramm nach jedem Auftrag: Gleich danach geht es auf demselben Bildschirm weiter (bleibt_auf)."""
        if self._war is not None:
            self._letzter_ort = (self._arbeitet, time.monotonic(), self._maus_liess)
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
    def geh(self, wohin: str) -> str:
        """wohin: aus geh_befehl. Gibt den Satz, den er dazu zeigt, "" heisst: Er geht wortlos."""
        alle = self._alle()
        monitore, jetzt = self._monitore(alle), next((i for i, s in enumerate(alle) if self._liegt is not None and tuple(s[:2]) == self._liegt[:2]), None)
        if wohin == "her" or not alle:
            self.bleibt_nicht_fort()
            if alle:
                self.buehne_auf(self._als_abbild(alle[ordnen.schirm_von(monitore, *self.haende.cursor())]))
            return ""
        jetzt = ordnen.schirm_von(monitore, *self.haende.cursor()) if jetzt is None else jetzt
        nr, satz = None, ""
        if wohin == "hier":
            nr = ordnen.schirm_von(monitore, *self.haende.cursor())
        elif len(alle) < 2:
            satz = "" if wohin == "weg" else T("schirm.nur_einer")
        elif wohin == "weg":  # am liebsten dorthin, wo weder die Maus ist noch er eben erst weggeschickt wurde
            maus, eben = ordnen.schirm_von(monitore, *self.haende.cursor()), {e for e, wann in self._verscheucht.items() if time.monotonic() - wann < WEG_S}
            frei = [i for i in range(len(alle)) if i != jetzt and tuple(alle[i][:2]) not in eben]
            nr = min(frei, key=lambda i: (i == maus, abs(alle[i][0] - alle[jetzt][0]) + abs(alle[i][1] - alle[jetzt][1])), default=None)
            self._verscheucht = {e: w for e, w in self._verscheucht.items() if e in eben} | {tuple(alle[jetzt][:2]): time.monotonic()}
        else:
            l, o, b, h = alle[jetzt]
            if (nr := ordnen.schirm_wort(monitore, wohin, (l + b / 2, o + h / 2))) is None:
                return self.kein_schirm()
        self._platz_wie_sonst()
        klein = nr is None
        ziel = self._als_abbild(alle[jetzt if klein else nr])
        with self._tafel_sperre:
            alt = self._abbild_von(self._liegt[:2]) if self._liegt is not None else None
            mit = not klein and nr != jetzt and alt is not None and any(f["form"] in INHALT or f["form"] == "tafel" for f in self._stehen_da((alt.links, alt.oben)))
            self._fort, self._klein = (ziel.links, ziel.oben), klein
            self.buehne.sende({"art": "abseits", "an": klein})
            if mit:  # die Tafel geht mit ihm
                self._bringe(alt, ziel)
            else:
                self.buehne_zu(ziel) if self._liegt is not None else self.buehne_auf(ziel)
        if wohin == "hier":
            self._neben_die_maus(ziel)
        self.protokoll.schreibe("abseits", wohin=wohin, klein=klein)
        return satz

    def _neben_die_maus(self, a: Abbild) -> None:
        """Dorthin fliegt er, und dort ruht er auch, solange er hier bleiben soll: neben ihr, auf der Seite, auf der Platz ist, nie darauf."""
        x, y = self.haende.cursor()
        x, y = min(max(x, a.links), a.links + a.breite - 1), min(max(y, a.oben), a.oben + a.hoehe - 1)
        dort = (x + (-NEBEN_PX[0] if x > a.links + a.breite - 2 * NEBEN_PX[0] else NEBEN_PX[0]), y + (-NEBEN_PX[1] if y > a.oben + a.hoehe - 2 * NEBEN_PX[1] else NEBEN_PX[1]))
        self._hergeholt = True
        self.buehne.sende({"art": "platz", "wo": [round((dort[0] - a.links) / a.breite, 4), round((dort[1] - a.oben) / a.hoehe, 4)]})
        self.buehne.sende({"art": "flieg", "x": x, "y": y})

    def _platz_wie_sonst(self) -> None:
        """Er soll nicht mehr neben der Maus bleiben: Sein Ruheplatz ist wieder, wohin der Nutzer ihn zuletzt zog, sonst der Rand."""
        if self._hergeholt:
            self._hergeholt = False
            self.buehne.sende({"art": "platz", "wo": self.sein_platz()})

    def weggeschickt(self) -> bool:
        """Steht er anderswo, weil man ihn wegschickte? Dann holt ihn sein Name zurück. Wen man hergeholt hat, der bleibt."""
        return self._fort is not None and not self._hergeholt

    def bleibt_nicht_fort(self) -> None:
        """Man hat ihn gerufen oder ihm gesagt, wo er arbeiten soll."""
        self._platz_wie_sonst()
        if self._klein:
            self.buehne.sende({"art": "abseits", "an": False})
        self._fort, self._klein, self._verscheucht = None, False, {}

    def zur_karte(self, da: bool) -> None:
        """Weggeschickt oder hergeholt, und eine Karte braucht den Nutzer: Sie steht auf dem Bildschirm, auf dem gearbeitet wird, und danach geht er wieder. Auf dem anderen sähe er sie vielleicht nicht."""
        if self._fort is not None and self._war is not None:
            self.buehne_zu(self._abbild_von(self._arbeitet) if da else self._abbild_von(self._fort))

    def wieder_weg(self) -> None:
        """Aus der Tastenschleife: Musste er kurz herkommen, um etwas zu zeigen, geht er wieder, sobald es nicht mehr dasteht."""
        if self._fort is not None and self._war is None and self._liegt is not None and self._liegt[:2] != self._fort:
            jetzt, ort = time.monotonic(), self._liegt[:2]
            if not any(jetzt - seit < dauer and f.get("schirm") == ort for seit, dauer, f in list(self.zeichnungen)):
                self.buehne_auf(self._abbild_von(self._fort) or self._als_abbild(self.augen.schirm()))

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
            formen, namen = [f for f in formen if isinstance(f, dict)], [h["name"] for s in schritte for h in s.get("hebe", ()) if h.get("name")]
            self.urteile(name, formen, namen)
            ort = self._ort_fuer(name, formen, namen, eingabe)
            with self._auf(ort):
                wo = self.abbild
            if ort is None or self._gewuenscht or self.tafel_abbild is None and not self._am_platz():
                self.arbeitet_auf(wo, holt=True)  # es zeigt auf ein Fenster, das dort liegt
            else:
                self.buehne_zu(wo)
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
            if self._fort is not None:  # dort bleibt er jetzt auch
                self._fort = (neu.links, neu.oben)
            return "tafel.umgezogen"

    def _bringe(self, alt: Abbild, neu: Abbild) -> None:
        """Alles, was auf dem einen Bildschirm an der Tafel steht, an dieselbe Stelle auf dem anderen, im Verhältnis gleich gross."""
        from .brett import nacheinander, verlege
        from .platz import innen
        mit = [f for f in self._stehen_da((alt.links, alt.oben)) if f.get("nr")]
        tafeln, wege = [f for f in mit if f["form"] == "tafel"], {}
        with self._auf(neu):
            for t in tafeln:
                feld = self._auf_neuem_schirm(alt, t)
                q = (feld[2] - feld[0]) / max(t["x2"] - t["x"], 1)
                wege[t["nr"]] = (t, {**t, **dict(zip(("x", "y", "x2", "y2"), feld)), "kopf": t.get("kopf", 72) * q, "gross": t.get("gross", 1.0) * q}, q)

        def weg(f: dict) -> tuple[float, float, float]:
            from .werkzeuge import umriss
            t = next((t for t in reversed(tafeln) if self._auf_tafel(umriss(f), [t])), None)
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
