"""On which screen is what?

Two places that used to be one:

- the image for Claude: the screen on which the user is working (eyes.py): there Morph clicks, and
  the marks belong there
- the board: stands on exactly one screen and stays there until the user wants it elsewhere or
  something new comes

If the user asks about what stands there, Claude goes on drawing there, even if the mouse is
somewhere else meanwhile, and sees the screen with the mouse all the same. The stage is a single
window (stage.py): it lies where something is to be seen right now, and only moves if it has to.

The drawing tools count with self.mapping. Under @on_the_board that is the screen of the board for
this call, and only in its own thread: a click that runs at the same time goes on counting with the
image that Claude saw.

Morph stays on the screen on which a task began, also right after it. Only what is open already on
another one fetches it there, and it says so briefly. If it is sent away, it stays away until it is
called or sent elsewhere: the mouse does not fetch it back, and work is done all the same where the
mouse is. "Komm hierher" and "Bleib hier" are the counterpart: it comes to the mouse and stays on
this screen until it is told something else.

The fixed sentences for this are here too: "Tafel auf den anderen Bildschirm", "Zeig es links",
"Schieb Brave auf den linken Bildschirm", "Geh weg", "Komm zurück", "Komm hierher".
"""

from __future__ import annotations

import functools
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from ..common.texts import TEXTS, T
from ..graphics.saved_models import means_board
from ..overlay.board import BOARD_FORMS
from ..overlay.board_lifetime import DRAW_AHEAD, BoardLifetime, names_shape
from ..overlay.going_away import is_free, outer_edges
from ..tools.connections import FigurePlace
from . import window_layouts
from .coordinates import IMAGE_TOKENS, ScreenView

if TYPE_CHECKING:
    from ..overlay.card_window import CardWindow

# for the thread: where the board of this task stands, even if it moves in the middle of it
BOARD = object()
SHOWS = ("kreis", "rahmen", "pfeil", "unterstrich", "linie", "text", "freihand")
# Here Morph acts or points at a window: then the stage has to lie where the user sees it
# this only works where it stands: for that it comes even if it was sent away, and leaves again
# afterwards
SHOWS_THERE = frozenset({"zeige", "fuehre"})
# this long after a task it goes on on the same screen, even if the mouse is on another one
# meanwhile
AFTERWARDS_S = 20.0
# direction from go_command -> (what it looks like, what it remembers about it)
HOW = {"ganz": ("weg", "hier"), "klein": ("klein", "klein"), "gross": ("", "normal")}
MOUSE_RESTS_PX = 4
# avoid_film: this often it looks; without a film for this long it is over; this long it stays if it
# was asked something meanwhile
FILM_LOOK_S, FILM_OVER_S, AWAY_AGAIN_S = 2.0, 10.0, 10.0
# this far beside the mouse it stands, as when it flies to a spot (web/buehne.js, daneben)
BESIDE_PX = (90, 72)
ACTS = frozenset(
    {
        "left_click",
        "right_click",
        "middle_click",
        "double_click",
        "triple_click",
        "left_click_drag",
        "left_mouse_down",
        "left_mouse_up",
        "mouse_move",
        "scroll",
        "type",
        "key",
        "hold_key",
        "klick_element",
        "oeffne",
        "webseite",
        "fenster",
        "ordne",
        "zeige",
        "fuehre",
        "bild_einfuegen",
    }
)

# -- sentences ------------------------------------------------------------------------------------
_WHICH = {
    "linken": "linken",
    "linke": "linken",
    "left": "linken",
    "rechten": "rechten",
    "rechte": "rechten",
    "right": "rechten",
    "anderen": "anderen",
    "andere": "anderen",
    "other": "anderen",
    "haupt": "haupt",
    "main": "haupt",
    "primary": "haupt",
    "ersten": "ersten",
    "first": "ersten",
    "zweiten": "zweiten",
    "second": "zweiten",
    "diesen": "hier",
    "diesem": "hier",
    "this": "hier",
    "oberen": "oberen",
    "obere": "oberen",
    "obersten": "oberen",
    "top": "oberen",
    "upper": "oberen",
    "unteren": "unteren",
    "untere": "unteren",
    "untersten": "unteren",
    "bottom": "unteren",
    "lower": "unteren",
    "mittleren": "mittleren",
    "mittlere": "mittleren",
    "middle": "mittleren",
    "center": "mittleren",
    "centre": "mittleren",
}
# "der linke obere", "top left": with four in a square; the longer one first, otherwise only its
# beginning would count
_WHICH = (
    {
        f"{monitor}{drawing} {command}{drawing}": f"{x}n {y}n"
        for monitor, x in (("linke", "linke"), ("rechte", "rechte"))
        for command, y in (("obere", "obere"), ("untere", "untere"))
        for drawing in ("n", "")
    }
    | {
        f"{command} {monitor}": f"{x}n {y}n"
        for monitor, x in (("left", "linke"), ("right", "rechte"))
        for command, y in (
            ("top", "obere"),
            ("upper", "obere"),
            ("bottom", "untere"),
            ("lower", "untere"),
        )
    }
    | _WHICH
)
_SIDES = {
    "links": "links",
    "left": "links",
    "rechts": "rechts",
    "right": "rechts",
    "oben": "oben",
    "above": "oben",
    "unten": "unten",
    "below": "unten",
}


def _to_screen(name: str) -> str:
    return (
        rf"(?:auf|on|to|onto)\s+(?:(?:den|dem|the|my|meinen|"
        rf"meinem)\s+)?(?P<{name}>{'|'.join(_WHICH)})\s?(?:bildschirm|monitor|schirm|screen|"
        rf"display)"
    )


_THINGS = (
    r"(?:(?:die|das|the|deine|your|diese|this)\s+)?(?:(?:ganze|whole)\s+)?(?:tafel|"
    r"whiteboard|blackboard|board|zeichnung|skizze|drawing|sketch|(?:3\s?d\s?)?mod(?:ell|"
    r"el))"
)
_VERB = (
    r"(?:schieb|schiebe|verschieb|verschiebe|pack|packe|setz|setze|stell|stelle|leg|lege|"
    r"mach|"
    r"mache|tu|häng|hol|hole|bring|bringe|zeig|zeige|move|put|push|place|shift|show|bring)"
)
_LAST = (
    r"(?:\s+(?:hin|rüber|herüber|over|zeigen|schieben|verschieben|stellen|legen|packen|"
    r"bringen|holen|tun))*"
)
_CAN_YOU = r"(?:(?:kannst|könntest)\s+du\s+(?:mir\s+)?|(?:can|could)\s+you\s+)?"
_HERE = (
    r"(?P<hier>hierher|hierhin|hier\s+hin|hier|zu\s+mir|wo\s+die\s+maus\s+ist|here|"
    r"over\s+here|to\s+me)"
)
_ME = r"(?:\s+(?:mir|me|weiter))?"
_DRAW = (
    r"(?:zeichne|zeig|zeige|erklär|erkläre|skizziere?|visualisiere?|draw|show|explain|sketch|"
    r"visuali[sz]e)"
)
TO_SCREEN = re.compile(
    rf"^{_CAN_YOU}(?:{_VERB}\s+)?{_THINGS}\s+(?:{_to_screen('w')}|{_HERE}){_LAST}$"
)
IT_TO_SCREEN = re.compile(
    rf"^{_CAN_YOU}(?:zeig|zeige|zeichne|show|draw){_ME}\s+(?:es|sie|"
    rf"it){_ME}\s+(?:{_to_screen('w')}|{_HERE}|(?:on\s+the\s+)?(?P<seite>{'|'.join(_SIDES)}))$|"
    # "Leg es auf den linken Bildschirm": if a board is there, it is meant
    rf"^{_CAN_YOU}(?:{_VERB}\s+)?(?:es|sie|it)\s+{_to_screen('w5')}{_LAST}$"
)
# "Schieb Brave auf den linken Bildschirm", "Kannst du Discord auf den anderen Bildschirm schieben"
WINDOW = re.compile(
    rf"^{_CAN_YOU}(?:{_VERB}\s+)?(?:(?:das|den|die|dieses|mein|the|this|"
    rf"my)\s+)?(?P<was>\S.{{1,40}}?)\s+{_to_screen('w')}{_LAST}$"
)
# "Zeichne mir ein Triebwerk auf dem linken Bildschirm": the whole task belongs there, image and
# board
WISH = re.compile(
    rf"^(?:\w+\s+){{0,3}}?{_DRAW}\b.*\s{_to_screen('w1')}$|^{_to_screen('w2')}\s+{_DRAW}\b.+$|"
    rf"^{_CAN_YOU}.*\b{_to_screen('w3')}\b.*\s(?:zeichnen|zeigen|erklären|skizzieren|"
    rf"visualisieren)$"
)
# "Main-Bildschirm", the recognition often writes "mein Bildschirm"
MAIN = re.compile(
    r"\b(dem|den|am)\s+(?:main|mein|mayn|primär(?:e[nm]?)?)\s?(bildschirm|monitor|schirm|screen)\b"
)
# "die Tafel", "den Kasten": what stands there. "Ein Modell vom Auge" is something new
_BOARD_WORD = re.compile(
    r"(?:^|\b(?:die|das|der|den|dem|dein\w*|diese\w*|the|your|that)\s+(?:ganzen?\s+|"
    r"whole\s+)?)(?:tafel|zeichnung|skizze|(?:3\W?d\W?)?mod(?:ell|el)|diagramm?|schaubild|kasten|"
    r"kästchen|pfeile?|board|drawing|sketch|box|arrow)\b",
    re.I,
)
_SOMETHING_NEW = re.compile(
    r"\b(?:erklär\w*|explain|zeichne\w*|draw|zeige?|show|skizzier\w*|sketch|"
    r"visualis\w*)\b(?:\s+(?:mir|uns|me|us|bitte|mal|jetzt|please))*",
    re.I,
)
_ABOUT_IT = re.compile(
    r"\b(?:das|es|dazu|davon|daran|darauf|it|that)\b(?!\s+(?:[a-zäöü]+\s+)?[A-ZÄÖÜ])", re.I
)
_HERE_THERE = re.compile(r"\b(?:hier|das\s+da|dies\w*|this|here|these)\b", re.I)
_ELSEWHERE = re.compile(
    r"\b(?:hier|dort|dies\w*|mein\w*|fenster|seite|knopf|programm|mail|code|here|there|this|these|"
    r"my|window|page|button|was ist das|what is that|what s that)\b",
    re.I,
)

# "Geh weg", also said rudely, and where else to. Only whole sentences that mean Morph: "Geh weg von
# dieser Seite" is a task
_SCREEN = r"(?:bildschirm|monitor|schirm|screen|display|desktop)"
_FILLER = (
    r"(?:(?:ey|hey|he|oh|och|ach|man|mann|bitte|mal|doch|jetzt|endlich|einfach|sofort|"
    r"gleich|du|sie|sich|und|also|ok|okay|nein|komm|alter|digga|bro|dude|mate|please|just|"
    r"now|already|can\s+you|could\s+you|would\s+you|kannst\s+du|könntest\s+du|will\s+you|no|"
    r"yo|and|then|dann)\s+)*"
)
_ENDING = (
    r"(?:\s+(?:bitte|mal|jetzt|endlich|sofort|hier|da|weg|runter|raus|herunter|"
    r"verschwinden|"
    r"gehen|please|now|already|man|mann|alter|bro|dude|mate|du\s+(?:idiot|depp|penner|arsch|"
    r"nervensäge)|you\s+(?:idiot|moron|prick)|danke|thanks|will\s+you))*"
)
_FROM = (
    rf"(?:(?:von|vom|aus)\s+(?:(?:dem|meinem|diesem|mein)\s+)?|(?:off|from|of|"
    rf"out\s+of)\s+(?:(?:off|of)\s+)?(?:my|the|this)\s+){_SCREEN}"
)
_AWAY = (
    rf"(?:(?:geh|gehe|gehen|gang|hau|zisch|zieh|schieb|schwirr|mach)\s+(?:sie\s+|du\s+)?(?:mal\s+|"
    rf"bitte\s+|jetzt\s+|endlich\s+|doch\s+)*(?:weg|fort|ab|leine|zur\s+seite|beiseite|"
    rf"(?:mir\s+)?aus\s+(?:dem|meinem)\s+(?:weg|bild|blickfeld)|(?:mir\s+)?aus\s+den\s+augen|"
    rf"platz)(?:\s+{_FROM})?|"
    rf"(?:geh|gehe|gehen)\s+(?:sie\s+)?(?:(?:bitte|mal|jetzt|endlich|doch)\s+)*(?:(?:runter|"
    rf"raus)\s+)?{_FROM}|"
    rf"(?:verpiss|verzieh|verkriech|verkrümel|schleich|troll|scher|pack|entfern|"
    rf"entferne)\s+dich(?:\s+(?:endlich|jetzt|mal|bitte|doch|sofort))*(?:\s+{_FROM}|"
    rf"\s+zum\s+teufel)?|verschwinde?(?:n\s+sie)?(?:\s+{_FROM})?|mach\s+dich\s+(?:weg|dünn|"
    rf"vom\s+acker|aus\s+dem\s+staub)|"
    rf"(?:weg|runter|raus)\s+(?:da|hier|mit\s+dir|{_FROM})|du\s+(?:bist|stehst|hängst|"
    rf"sitzt)\s+(?:mir\s+)?(?:(?:da|hier|voll|immer|schon\s+wieder|genau)\s+)*im\s+(?:weg|bild)|"
    rf"du\s+störst(?:\s+(?:hier|mich|gerade))*|ich\s+will\s+dich\s+(?:hier\s+)?nicht\s+(?:mehr\s+)"
    rf"?(?:sehen|hier\s+haben)|"
    rf"go\s+away(?:\s+{_FROM})?|get\s+(?:lost|out|off|away)(?:\s+(?:of\s+)?(?:here|my\s+(?:way|"
    rf"face|sight)|the\s+way|{_FROM}|(?:my|the|this)\s+{_SCREEN}))?|(?:piss|fuck|bugger|buzz|sod|"
    rf"naff|shove|back|clear)\s+off(?:\s+(?:of\s+)?(?:(?:my|the|this)\s+{_SCREEN}|{_FROM}))?|"
    rf"move\s+(?:away|over|aside|out\s+of\s+(?:the|my)\s+way)(?:\s+{_FROM})?|you\s?(?:re|"
    rf"\s+are)\s+(?:(?:right|always|just|totally)\s+)*(?:in\s+(?:the|my)\s+way|blocking\s+(?:my|"
    rf"the)\s+(?:view|{_SCREEN}))|leave\s+(?:my|the|this)\s+{_SCREEN}|off\s+my\s+{_SCREEN}|"
    r"i\s+(?:do\s?n\s?t|do\s+not)\s+want\s+(?:to\s+see\s+you|you\s+(?:here|there))|vanish|"
    r"disappear|shoo|"
    rf"(?:(?:mir\s+)?(?:weg|fort|zur\s+seite|beiseite|aus\s+dem\s+(?:weg|bild)|"
    rf"{_FROM}(?:\s+(?:weg|runter))?)\s?gehen|(?:{_FROM}\s+)?(?:verschwinden|abhauen)|"
    rf"dich\s+(?:{_FROM}\s+)?(?:verziehen|verpissen|verkrümeln)))"
)
# changes nothing about where to
_CURSE = re.compile(
    r"\bthe\s+(?:fuck|hell|heck)\b\s*|\b(?:fucking|freaking|fuckin|bloody|damn|goddamn|"
    r"verdammt\w*|verfickt\w*|scheiss\w*|blöd\w*)\s+"
)
_MOVE = (
    r"(?:(?:geh|gehe|gehen|wechsel|wechsle|spring|springe|hüpf|hüpfe|flieg|fliege|zieh|ziehe|"
    r"verschwinde|komm|hau\s+ab|beweg\s+dich|setz\s+dich|stell\s+dich|verzieh\s+dich|"
    r"verpiss\s+dich|mach\s+dich|zieh\s+um|geh\s+weg|"
    r"go|move|get|jump|switch|hop|fly|change|piss\s+off|fuck\s+off|bugger\s+off|get\s+lost|"
    r"go\s+away|move\s+yourself|get\s+yourself)\s+(?:sie\s+)?(?:(?:bitte|mal|jetzt|doch|endlich|"
    r"rüber|over|away|back)\s+)*)"
)
GO_AWAY = re.compile(rf"^{_FILLER}{_AWAY}(?:(?:\s+(?:und|and))?\s+{_AWAY})?{_ENDING}$")
GO_TO = re.compile(
    rf"^{_FILLER}(?:{_AWAY}\s+(?:(?:und|and|then|dann)\s+)*)?(?:{_MOVE}{_to_screen('w')}|"
    rf"{_MOVE}(?:to|on|onto|auf)\s+(?:the|den)\s+(?P<w2>{'|'.join(_WHICH)})(?:\s+one)?)"
    rf"(?:\s+(?:rüber|hin|bleiben|gehen))?{_ENDING}$|"
    rf"^{_FILLER}{_to_screen('w3')}\s+(?:(?:rüber|hin)\s?)?(?:gehen|wechseln|springen|"
    rf"verschwinden|fliegen)$"
)
# More exactly than "Geh weg": completely away (into the edge, even if it would otherwise only
# become small), small and inconspicuous at the edge, or not so small after all
_ONLY = (
    r"(?:(?:bitte|mal|jetzt|doch|einfach|lieber|nur|so|ganz|sehr|wieder|please|just|really|"
    r"very)\s+)*"
)
COMPLETELY_AWAY = re.compile(
    rf"^{_FILLER}(?:(?:geh|gehe|gehen\s+sie|verschwinde|mach\s+dich|verzieh\s+dich|"
    rf"verpiss\s+dich)\s+{_ONLY}(?:ganz|komplett|völlig)\s+(?:weg|fort|raus)|"
    rf"(?:lieber\s+)?(?:ganz|komplett|völlig)\s+(?:weg|fort)|(?:versteck|verstecke|verberg|"
    rf"verberge)\s+dich|mach\s+dich\s+unsichtbar|"
    r"(?:go|get)\s+(?:completely|fully|all\s+the\s+way|away\s+(?:completely|fully|"
    r"entirely))(?:\s+(?:away|off))?|hide(?:\s+yourself)?|(?:make\s+yourself|be|become|"
    r"get)\s+invisible|(?:all\s+the\s+way|completely)\s+(?:gone|away))" + rf"{_ENDING}$"
)
SMALL = re.compile(
    rf"^{_FILLER}(?:(?:mach|mache|machen\s+sie|make)\s+(?:dich|sich|yourself)\s+{_ONLY}(?:klein|"
    rf"winzig|unauffällig|small|tiny|unobtrusive)(?:\s+(?:und|and)\s+(?:unauffällig|still|quiet|"
    rf"unobtrusive))?|(?:werde?|sei|be|get|stay|bleib)\s+{_ONLY}(?:klein|winzig|unauffällig|small|"
    rf"tiny|unobtrusive)|"
    rf"(?:geh|gehe|setz\s+dich|ab|go|move)\s+{_ONLY}(?:an\s+den\s+rand|to\s+the\s+(?:edge|side))|"
    rf"nicht\s+ganz\s+weg|not\s+(?:completely|all\s+the\s+way)\s+(?:gone|away))" + rf"{_ENDING}$"
)
NOT_SO_SMALL = re.compile(
    rf"^{_FILLER}(?:(?:mach|mache|make)\s+(?:dich|yourself)\s+)?(?:nicht\s+(?:ganz\s+)?(?:so|"
    rf"zu)\s+klein|nicht\s+klein|not\s+(?:that|so|too)\s+(?:small|tiny))(?:\s+(?:machen|werden))?"
    + rf"{_ENDING}$"
)
COME_BACK = re.compile(
    rf"^{_FILLER}(?:(?:komm|kommen\s+sie)\s+(?:(?:mal|bitte|jetzt|doch|wieder|"
    rf"ruhig)\s+)*(?:zurück|wieder|raus|hervor)|du\s+(?:kannst|darfst)\s+(?:(?:jetzt|ruhig|"
    rf"gerne?)\s+)*(?:wieder\s+(?:kommen|her\s?kommen|zurück\s?kommen|da\s+sein)|zurück\s?kommen|"
    rf"her\s?kommen)|"
    r"(?:you\s+can\s+)?(?:come|get)\s+(?:back|over|out)(?:\s+(?:again|to\s+my\s+(?:screen|"
    r"monitor)))*)" + rf"{_ENDING}$"
)
# "Move here", "Komm zur Maus", "Bleib hier": without a thing in between, otherwise the window, the
# board or the mouse itself is meant
_MOUSE_DE = (
    r"(?:(?:zu|neben|bei)\s+(?:der|die|den|dem|meiner|meine|meinen|meinem)|zur|zum|"
    r"beim)\s+(?:maus(?:\s?zeiger)?|zeiger|cursor)"
)
_MOUSE_EN = r"(?:my|the)\s+(?:mouse(?:\s?(?:cursor|pointer))?|cursor|pointer)"
_STAY = (
    r"(?:(?:bleib|bleibe|bleiben\s+sie)\s+(?:(?:mal|bitte|jetzt|doch|einfach|genau|"
    r"gleich)\s+)*(?:hier|bei\s+mir|"
    + _MOUSE_DE
    + r"|auf\s+(?:diesem|meinem)\s+(?:bildschirm|monitor|schirm))(?:\s+(?:stehen|sitzen|"
    r"bei\s+mir))?|(?:(?:du|sie)\s+(?:kannst|darfst|sollst|können|dürfen|"
    r"sollen)\s+)?hier\s?bleiben|"
    rf"(?:you\s+(?:can|may|should)\s+)?stay\s+(?:(?:right|just|over|put)\s+)*(?:here|with\s+me|"
    rf"on\s+(?:this|my)\s+(?:screen|monitor|display)|(?:by|near|at|next\s+to|close\s+to|"
    rf"with)\s+{_MOUSE_EN}))"
)
_TO_ME_DE = (
    r"(?:hierher|hierhin|hier\s+(?:hin|rüber)|her|(?:rüber\s+)?zu\s+mir(?:\s+(?:rüber|her))?|"
    r"rüber|" + _MOUSE_DE + r"|(?:da|dort)?\s?hin\s+wo\s+(?:die|meine)\s+maus(?:\s+(?:ist|steht))?)"
)
COME_HERE = re.compile(
    rf"^{_FILLER}(?:{_STAY}|(?:(?:komm|komme|kommen|geh|gehe|gehen|flieg|fliege|spring|springe|"
    rf"hüpf|hüpfe|beweg|bewege|setz|setze|stell|stelle)\s+(?:sie\s+)?(?:(?:dich|sich|mal|bitte|"
    rf"jetzt|doch|wieder|ruhig|schnell|kurz|direkt)\s+)*{_TO_ME_DE}|"
    rf"{_TO_ME_DE}\s?(?:kommen|gehen|fliegen)|(?:come|move|get|fly|float|hop|walk|scoot|"
    rf"slide)\s+(?:(?:yourself|your\s+ass|your\s+butt|right|back|on|over|closer|"
    rf"straight)\s+)*(?:here|(?:to|towards?|near|by)\s+me|(?:to|towards?|near|by|next\s+to|"
    rf"close\s+to|beside)\s+{_MOUSE_EN}|(?:to\s+)?where\s+{_MOUSE_EN}\s+is)|"
    rf"(?:go|jump|switch)\s+(?:(?:right|back|over|straight)\s+)*(?:(?:to|near|next\s+to)\s+(?:my|"
    rf"the)\s+mouse(?:\s?(?:cursor|pointer))?|(?:to\s+)?where\s+(?:my|the)\s+mouse\s+is))"
    rf"(?:\s+(?:und|and)\s+(?:dann\s+|then\s+)?(?:{_STAY}|(?:bleib|bleibe)\s+(?:da|dort)|"
    rf"stay(?:\s+(?:there|put))?))?){_ENDING}$"
)


def go_command(said: str) -> str:
    """Where to with it?

    "weg", "ganz" (completely away, here), "klein", "gross" (not so small after all), "her" (back as
    otherwise), "hier" (to the mouse, and it stays there), a screen ("anderen", "linken", "oberen")
    or "": it is not about that. said: norm(text).
    """
    said = _CURSE.sub("", f"{said} ").strip()
    if (match := GO_TO.match(said)) and (where := match["w"] or match["w2"] or match["w3"]):
        return _WHICH[where]
    for direction, pattern in (
        ("ganz", COMPLETELY_AWAY),
        ("klein", SMALL),
        ("gross", NOT_SO_SMALL),
    ):
        if pattern.match(said):
            return direction
    return (
        "weg"
        if GO_AWAY.match(said)
        else "hier"
        if COME_HERE.match(said)
        else "her"
        if COME_BACK.match(said)
        else ""
    )


def on_screen(name: str) -> str:
    """ "auf dem linken Bildschirm", "on the top screen": that is how Morph says it.

    name: from window_layouts.screen_names, and "haupt".
    """
    if match := re.fullmatch(r"(\d+)\. von (links|oben)", name):
        return T(f"schirm.auf.nr_{match[2]}", nr=match[1])
    return T(f"schirm.auf.{name.replace(' ', '_')}")


def listing(names: list[str]) -> str:
    """ "links und rechts", "top left, top right and bottom": how the user's screens stand."""
    short = [
        T(key) if (key := f"schirm.kurz.{count.replace(' ', '_')}") in TEXTS else count
        for count in names
    ]
    return (
        short[0] if len(short) == 1 else (f"{', '.join(short[:-1])} {T('schirm.und')} {short[-1]}")
    )


def main_screen(said: str) -> str:
    """ "auf dem Main-Bildschirm" like "auf dem Hauptbildschirm", for all fixed sentences.

    said: norm(text).
    """
    return MAIN.sub(r"\1 hauptbildschirm", said)


def command_in(
    said: str, knows_target: Callable[[str], object] = lambda name: False
) -> tuple[str, tuple] | None:
    """(kind, parts) of a fixed sentence, None: it is not about that. said: norm(text) without
    filler words.

        ("tafel", ("schirm", "anderen"))    "Tafel auf den anderen Bildschirm"; "hier" for "Tafel
        hierher"
        ("tafel", ("es", "links"))          "Zeig es links", "Zeig es auf dem rechten Bildschirm"
        ("rechten"): only counts if a board is there
        ("schieben", ("brave", "linken"))   "Schieb Brave auf den linken Bildschirm"; "fenster" is
        the one in front
    """
    for what, match in (("schirm", TO_SCREEN.match(said)), ("es", IT_TO_SCREEN.match(said))):
        if match:
            group = match.groupdict()
            return "tafel", (
                what,
                _SIDES[group["seite"]]
                if group.get("seite")
                else "hier"
                if group.get("hier")
                else _WHICH[str(group["w"] or group.get("w5"))],
            )
    if (match := WINDOW.match(said)) and (
        match["was"] in ("fenster", "window") or knows_target(match["was"])
    ):
        return "schieben", (match["was"], _WHICH[match["w"]])
    return None


def screen_wish(sentence: str) -> str:
    """Does a task to draw, show or explain name the screen?

    "linken", "anderen" ...; otherwise empty.
    """
    match = WISH.match(main_screen(" ".join(re.sub(r"[^\w\s]", " ", sentence.lower()).split())))
    return _WHICH[match["w1"] or match["w2"] or match["w3"]] if match else ""


def means_the_other_one(sentence: str, there_now: list[dict]) -> dict | None:
    """The drawing the user is talking about although they are on another screen right now.

    Stricter than means_board: perhaps what they mean now lies there ("Warum ist mein Code hier
    falsch?"). It needs a name from the board, a word for it or a short question ("Und warum?", but
    not "Zeichne mir eine Mitose").
    """
    if named := [shape for shape in there_now if names_shape(sentence, shape)]:
        return named[-1]
    if not means_board(sentence, there_now):
        return None
    if _BOARD_WORD.search(sentence):
        return there_now[-1]
    rest = _SOMETHING_NEW.sub("", sentence).strip()
    short = len(sentence.split()) <= 7 and not _ELSEWHERE.search(sentence)
    # "Zeichne ...", "Erklär mir ...": "ein Diagramm" is something new then, "noch ein Beispiel"
    # belongs to it
    asked = rest != sentence.strip()
    goes_on = (
        asked
        and _ABOUT_IT.search(rest)
        or not (asked and re.match(r"(?:ein\w*|an?|some)\b", rest, re.I))
        and means_board(rest, there_now)
    )
    return there_now[-1] if short and goes_on else None


# -- decorators for the drawing tools -------------------------------------------------------------
def on_the_board(action: Callable) -> Callable:
    """What draws or changes what stands there: on the screen on which the board stands."""

    @functools.wraps(action)
    def there(self: Any, *monitor: Any, **options: Any) -> Any:
        if self._thread_place is not None:  # there already: one tool calls the other
            return action(self, *monitor, **options)
        with self._board_lock:
            place, before = (
                self._choose_place(action.__name__, monitor, options),
                {draw.get("nr") for draw in self._standing_on_screen()},
            )
        with self._corner_screen(place):
            try:
                return action(self, *monitor, **options)
            finally:  # even if the user interrupts in the middle of the explanation
                if action.__name__ in ("_w_zeichne", "_w_erklaere", "explain_further"):
                    self._only_here(before)

    return there


def per_screen(action: Callable) -> Callable:
    """A list of drawings that can stand on different screens: each one on its own."""

    @functools.wraps(action)
    def one_by_one(self: Any, shapes: list[dict]) -> None:
        for place in dict.fromkeys(shape.get("schirm") for shape in shapes):
            with self._corner_screen(self._mapping_of(place) or self._thread_place):
                action(self, [shape for shape in shapes if shape.get("schirm") == place])

    return one_by_one


# while sharing: this long the user has been on the other screen before Morph follows
# the page shows what the user has circled for this long (USER_STROKE_MS in web/buehne.js)
STROKE_SHOWN_S = 30.0
SHARING_S = 1.5


class BoardPlace(BoardLifetime):
    """For tools: where does the board stand, and where does the stage lie?"""

    _mapping: ScreenView | None = None  # the last image that Claude saw
    # the screen of the board in this task, if it is not the one in the image
    board_mapping: ScreenView | None = None
    _wished = False  # the user has said where to: until the next task there is no more guessing
    # ... in the task itself at that, or by circling something: then the image shows this screen
    # too, and it counts instead of the one that is set as the work screen
    _screen_was_named = False
    _lies_at: tuple | None = None  # where the stage lies: (left, top, width, height)
    _new_sentence = ""  # the sentence with which the next task begins
    _is_answer = False  # and it is the answer to Claude's question
    # sent away or fetched here: on this screen (corner) the figure stays until it is called or told
    # something else
    _away: tuple | None = None
    # ... with "Komm hierher" at that: then it rests beside the mouse, and its name alone does not
    # fetch it away again
    _fetched_here = False
    # ... in this way (going_away.WAYS): "weg" disappeared in the edge, "klein" small at the edge,
    # "" stands there as otherwise
    _way = ""
    stayed = True  # did it get out of the way on the same screen last?
    _works_on: tuple | None = None  # on which screen this task runs (corner): where it began
    # where it has been in this task already; None: none is running
    _has_been: frozenset | None = None
    # the last task: (corner, when it ended, where it left the mouse or None)
    _last_place: tuple | None = None
    _mouse_left_at: tuple | None = None
    # the user dragged it there with the mouse. None: it goes along wherever the user goes
    _home: tuple | None = None
    # it only stands on this screen because of a board that came here (_away): once that is gone, it
    # belongs there again (corner)
    _after_board: tuple | None = None
    # where a card stands while the figure is on another screen; None: there is no such window
    card_window: CardWindow | None = None
    # a board that was dragged over the edge and not let go yet: (from where, to where). Until then
    # it is still on the old one among the drawings
    _holding: tuple | None = None

    @property
    def figure(self) -> FigurePlace:
        """What the main program connects for the place of the figure (tools/connections.py)."""
        return self.__dict__.setdefault("_figure", FigurePlace())

    # -- what self.mapping means right now --------------------------------------------------------
    @property
    def _thread(self) -> threading.local:
        return self.__dict__.setdefault("_faden_ort", threading.local())

    @property
    def _thread_place(self) -> Any:
        return getattr(self._thread, "place", None)

    @property
    def view(self) -> ScreenView | None:
        place = self._thread_place
        return (
            (self.board_mapping or self._mapping)
            if place is BOARD
            else place
            if isinstance(place, ScreenView)
            else self._mapping
        )

    @view.setter
    def view(self, monitor: ScreenView | None) -> None:
        self._mapping = monitor

    @contextmanager
    def _corner_screen(self, place: Any) -> Iterator[None]:
        """In this thread: BOARD, a certain screen, or None for the one in the image."""
        thread, before = self._thread, self._thread_place
        thread.place = place
        try:
            yield
        finally:
            thread.place = before

    def _in_image(self) -> Any:
        """For spots on a window, in the middle of an explanation at the board."""
        return self._corner_screen(None)

    def _here(self) -> tuple[int, int]:
        view: Any = self.view
        return view.left, view.top

    # -- screens ----------------------------------------------------------------------------------
    def _all_screens(self) -> list[tuple[int, int, int, int]]:
        all_of_them = getattr(self.eyes, "all_screens", None)
        try:
            return all_of_them() if all_of_them is not None else []
        except Exception as error:  # without the list everything stays on the screen in the image
            self.log.write("fehler", name="bildschirme", grund=repr(error)[:200])
            return []

    def screen_at(self, x: float, y: float) -> tuple[int, int, int, int] | None:
        """The screen that holds this point, as (left, top, width, height) in real pixels."""
        return next(
            (
                (left, top, width, height)
                for left, top, width, height in self._all_screens()
                if left <= x < left + width and top <= y < top + height
            ),
            None,
        )

    def _as_mapping(self, screen: tuple) -> ScreenView:
        return ScreenView.of(
            *screen, max_tokens=getattr(self.eyes, "image_tokens", None) or IMAGE_TOKENS
        )

    def _mapping_of(self, place: tuple | None) -> ScreenView | None:
        """For the corner of a screen as it stands with the drawings.

        None: it does not exist (any more).
        """
        if self._mapping is not None and place == (self._mapping.left, self._mapping.top):
            return self._mapping
        return (
            next(
                (
                    self._as_mapping(screen)
                    for screen in self._all_screens()
                    if tuple(screen[:2]) == place
                ),
                None,
            )
            if place is not None
            else None
        )

    def screens_text(self) -> str:
        """For Claude, only with several: what they are called and how they stand.

        Without this it guessed by the number and called the upper one the right one.
        """
        all_of_them = self._all_screens()
        if len(all_of_them) < 2:
            return ""
        monitors, main_one, here = (
            self._monitors(all_of_them),
            window_layouts.main_screen(self._monitors(all_of_them)),
            getattr(self.eyes, "number", 0) or 0,
        )
        names = window_layouts.screen_names(monitors)
        return (
            "Bildschirme: "
            + ", ".join(
                f"{i} {name}" + (" (Hauptbildschirm)" if i == main_one else "")
                for i, name in enumerate(names)
            )
            + f". So stehen sie wirklich, so nennt sie auch der Nutzer. Sie arbeiten auf {here} "
            f"{names[here]} "
            "und bleiben dort; auf einem anderen nur, wenn dort offen ist, was der Auftrag "
            "braucht."
            if here < len(names)
            else ""
        )

    def screen_name(self, monitor: ScreenView | tuple | None) -> str:
        """ "links", "oben" ...; "" if there is only one or if it does not exist."""
        corner, all_of_them = (
            (monitor.left, monitor.top) if isinstance(monitor, ScreenView) else monitor,
            self._all_screens(),
        )
        return next(
            (
                name
                for name, screen in zip(
                    window_layouts.screen_names(self._monitors(all_of_them)),
                    all_of_them,
                    strict=False,
                )
                if tuple(screen[:2]) == corner
            ),
            "",
        )

    def no_such_screen(self) -> str:
        """The user names one that does not exist like that: the sentence says how they stand."""
        all_of_them = self._all_screens()
        return (
            T("schirm.nur_einer")
            if len(all_of_them) < 2
            else T(
                "schirm.gibt_nicht",
                liste=listing(
                    [
                        name
                        for _, name in sorted(
                            zip(
                                all_of_them,
                                window_layouts.screen_names(self._monitors(all_of_them)),
                                strict=False,
                            )
                        )
                    ]
                ),
            )
        )

    # -- the stage --------------------------------------------------------------------------------
    def stage_on(self, monitor: ScreenView, fetches: bool = True) -> None:
        """fetches: even if it was sent away."""
        if not fetches and self._away is not None and (monitor.left, monitor.top) != self._away:
            if (
                self._lies_at is not None
                and self._lies_at[:2] == self._away
                or (there := self._mapping_of(self._away)) is None
            ):
                return
            monitor = there
        self._lies_at = (monitor.left, monitor.top, monitor.width, monitor.height)
        if self._holding is not None and self._holding[1] != self._lies_at[:2]:
            self._holding = None
        self.stage.send(
            {
                "art": "schirm",
                "links": monitor.left,
                "oben": monitor.top,
                "breite": monitor.width,
                "hoehe": monitor.height,
                **self._taskbar(monitor),
            }
        )
        if self._away in (None, self._lies_at[:2]):  # where it is again, or it was called
            self._end_loan()

    def _taskbar(self, corner: ScreenView) -> dict:
        """How high the taskbar at the bottom of this screen is (real pixels): only the fixed place
        goes by that.
        """
        if not self.figure.has_fixed_spot():
            return {}
        try:
            monitor = next(
                monitor
                for monitor in self.hands.monitors()
                if tuple(monitor["bereich"][:2]) == (corner.left, corner.top)
            )
            return {"leiste": max(monitor["bereich"][3] - monitor["arbeit"][3], 0)}
        except Exception:  # noqa: BLE001  Windows does not say: the page takes the usual height
            return {}

    def stage_again(self) -> None:
        """The same position again: the page learns what changed about it (_taskbar)."""
        if self._lies_at is not None:
            self.stage_on(self._mapping_of(self._lies_at[:2]) or self._as_mapping(self._lies_at))

    def stage_to(self, monitor: ScreenView | None, fetches: bool = True) -> None:
        """Only if it does not lie there already."""
        if (
            monitor is not None
            and self._lies_at is not None
            and self._lies_at[:2] != (monitor.left, monitor.top)
        ):
            self.stage_on(monitor, fetches)

    def stage_to_work(self, name: str) -> None:
        """Before every action: it belongs where Morph acts.

        If Claude only looks at another screen, it stays where it is.
        """
        if name in ACTS:
            self._raise_if_stopped()  # the user may have stopped while it waited for the mouse
            self.works_on(self._mapping, name in SHOWS_THERE)

    def works_on(
        self, monitor: ScreenView | None, fetches: bool = False, moved: bool = False
    ) -> None:
        """From here on it goes on on this screen.

        If it is another one than the one on which the task began, Morph says so briefly, each one
        only once. fetches: even if it was sent away. moved: the image surely shows a new screen.
        """
        if monitor is None:
            return
        if moved or self._lies_at is not None and self._lies_at[:2] != (monitor.left, monitor.top):
            self.stage_on(monitor, fetches)
        corner, before = (monitor.left, monitor.top), self._works_on
        self._works_on = corner
        if self._has_been is None or corner == before or corner in self._has_been:
            return
        self._has_been |= {corner}
        if self._away is None or fetches:
            sentence = (
                T("schirm.wechsel", wo=on_screen(name))
                if (name := self.screen_name(corner))
                else ""
            )
            if sentence:
                self.log.write("schirm_wechsel", nach=name)
                self.speech.announce_screen(sentence)

    def only_now_on(self, choice: str) -> str:
        """Only for this task on this screen (values as [augen] bildschirm), even if otherwise
        another one is set. Gives what Claude has to know about it.
        """
        all_of_them = self._all_screens()
        monitors = self._monitors(all_of_them)
        if len(all_of_them) < 2 or (number := window_layouts.work_screen(monitors, choice)) is None:
            return "So einen Bildschirm gibt es hier nicht. " + self.screens_text()
        target, self._screen_was_named = self._as_mapping(all_of_them[number]), True
        self.eyes.number = number
        # the user asked for it: no sentence about it
        self._has_been = (self._has_been or frozenset()) | {(target.left, target.top)}
        self.new_image()
        self.works_on(target, moved=True)
        self.log.write("schirm_nur_jetzt", nach=self.screen_name(target))
        return (
            f"Gilt für diesen Auftrag: Sie arbeiten jetzt auf dem Bildschirm "
            f"{self.screen_name(target) or number}, neue Fenster kommen dorthin. Danach ist es "
            f"wieder wie vorher. Für immer nur, wenn er das klar sagt; sind Sie nicht sicher, "
            f"fragen Sie ihn am Schluss kurz."
        )

    def task_over(self) -> None:
        """From the main program after every task: right afterwards it goes on on the same screen
        (stays_on).
        """
        if self._has_been is not None:
            self._last_place = (self._works_on, time.monotonic(), self._mouse_left_at)
            # in a moment it goes home: the last photo tells it where there is text
            self.tell_content(again=True)
        self._has_been = self._mouse_left_at = None

    def mouse_guided(self) -> None:
        """After an action with the mouse: where it stands now, Morph has put it.

        That says nothing about where the user is.
        """
        # when comparing the models there are no hands, and Windows sometimes does not know
        self._mouse_left_at = tuple(self.hands.cursor() or ()) or None

    def stays_on(self) -> tuple | None:
        """For eyes.work_screen_number: the screen (corner) of the last task, as long as the mouse
        still stands where Morph left it, or right afterwards. None: the one with the mouse.
        """
        if self._last_place is None:
            return None
        corner, when, mouse = self._last_place
        rests = (
            mouse is not None
            and max(
                abs(monitor - height)
                for monitor, height in zip(self.hands.cursor(), mouse, strict=False)
            )
            <= MOUSE_RESTS_PX
        )
        return corner if rests or time.monotonic() - when < AFTERWARDS_S else None

    # -- "Geh weg", "Geh auf den anderen Bildschirm", "Komm zurück", "Komm hierher" ---------------
    def go(self, direction: str, clicked: bool = False, by_itself: bool = False) -> str:
        """direction: from go_command.

        Gives the sentence it shows with it, "" means: it goes without a word. clicked: with the
        cross at it instead of said. by_itself: nobody sent it (avoid_film).
        """
        all_of_them = self._all_screens()
        monitors, now = (
            self._monitors(all_of_them),
            next(
                (
                    i
                    for i, screen in enumerate(all_of_them)
                    if self._lies_at is not None and tuple(screen[:2]) == self._lies_at[:2]
                ),
                None,
            ),
        )
        if direction == "her" or not all_of_them:
            if self._went_by_itself:
                self._went_by_itself = False
                self.figure.going_away.stays_after_all("video")
            # it stands where it lives already and is to come all the same: from now on it goes
            # along again
            if (
                all_of_them
                and self._away is not None
                and self._after_board is None
                and self._is_at_home()
            ):
                self.home = None
            self.stays_away_no_longer()
            if all_of_them:
                self.stage_on(
                    self._mapping_of(self._away)
                    or self._as_mapping(
                        all_of_them[window_layouts.screen_of(monitors, *self.hands.cursor())]
                    )
                )
            return ""
        now = window_layouts.screen_of(monitors, *self.hands.cursor()) if now is None else now
        number, sentence, how, without = None, "", "", len(all_of_them) < 2
        just_went = self.figure.going_away.just_went()
        # said right after going away, the user means the screen from which they sent it away, and
        # so it stays in this situation
        if direction in HOW:
            how, way = HOW[direction]
            number = next(
                (
                    i
                    for i, screen in enumerate(all_of_them)
                    if just_went is not None and tuple(screen[:2]) == just_went[1]
                ),
                now,
            )
            self._learns(way)
        elif direction == "hier":
            number = window_layouts.screen_of(monitors, *self.hands.cursor())
        # into the edge, on the other screen if that one is free, otherwise here; or the way the
        # user wanted it for this situation
        elif direction == "weg":
            situation, corner = (
                "video" if self._is_watching() else "sonst",
                tuple(all_of_them[now][:2]),
            )
            # even small it was still in the way; or it only peeped out of its edge for a moment
            in_edge = self._way == "klein" or self._way == "weg" and self._away == corner
            # the user still needs the card and the board, and here at that
            stays = clicked and (
                bool(getattr(self.approval_card, "open", False))
                or any(
                    figure["form"] in BOARD_FORMS or figure["form"] == "tafel"
                    for figure in self._standing_on_screen(corner)
                )
            )
            way = "hier" if in_edge or stays else self.figure.going_away.how(situation)
            # whoever presses the cross does not want to see it any more
            if clicked and way == "normal":
                way = "hier"
            if way in ("", "anderer") and not without:
                number = self._other_screen(monitors, now, anyway=way == "anderer")
            how = {"klein": "klein", "normal": ""}.get(way, "weg")
            number = now if number is None else number
            self.figure.going_away.went(situation, tuple(all_of_them[now][:2]))
            if not (in_edge or by_itself):
                self.figure.going_away.count(situation)
        elif without:
            sentence, how, number = T("schirm.nur_einer"), "klein", now
        else:
            left, top, command, here = all_of_them[now]
            if (
                number := window_layouts.screen_by_word(
                    monitors, direction, (left + command / 2, top + here / 2)
                )
            ) is None:
                return self.no_such_screen()
            # "Nein, auf den anderen": into the edge there too. Otherwise it stands there as always
            how = "weg" if just_went is not None and number != now else ""
            self._learns("anderer" if how else "")
        self._place_as_usual()
        target = self._as_mapping(all_of_them[number])
        with self._board_lock:
            old = self._mapping_of(self._lies_at[:2]) if self._lies_at is not None else None
            along = (
                number != now
                and old is not None
                and any(
                    figure["form"] in BOARD_FORMS or figure["form"] == "tafel"
                    for figure in self._standing_on_screen((old.left, old.top))
                )
            )
            self._after_board = None
            self._away, self._way, self.stayed = (target.left, target.top), how, number == now
            if number == now or not how:  # on the other screen it only slips into the edge there
                self._aside(how, monitors)
            if along and old is not None:  # the board goes with it
                self._bring(old, target)
            else:
                self.stage_to(target) if self._lies_at is not None else self.stage_on(target)
            if number != now and how:
                self._aside(how, monitors)
        if direction == "hier":
            self._beside_the_mouse(target)
        self.log.write(
            "abseits",
            wohin=direction,
            wie=how or "normal",
            schirm=self.screen_name(target),
            **(
                {"lage": (self.figure.going_away.just_went() or ("",))[0]}
                if direction == "weg"
                else {}
            ),
        )
        return sentence

    @property
    def _is_small(self) -> bool:
        """Does it stand small at the edge, or has it disappeared in the edge?"""
        return bool(self._way)

    def _aside(self, how: str, monitors: list[dict] | None = None) -> None:
        self.stage.send(
            {
                "art": "abseits",
                "an": bool(how),
                **({"wie": how} if how else {}),
                **({"kanten": self._edges(monitors)} if how == "weg" else {}),
            }
        )

    def _edges(self, monitors: list[dict] | None) -> dict[str, list[str]]:
        """Per screen (its corner, as the page calls it), at which edges it may hide.

        Of all of them: a card fetches the stage to another one now and then.
        """
        monitors = monitors or []
        try:
            areas = {
                tuple(monitor["bereich"]): monitor.get("arbeit")
                for monitor in self.hands.monitors()
            }
        except Exception:  # noqa: BLE001  then the taskbar does not count
            areas = {}
        with_taskbar = [
            {**monitor, "arbeit": areas.get(tuple(monitor["bereich"]))} for monitor in monitors
        ]
        return {
            f"{monitor['bereich'][0]},{monitor['bereich'][1]}": outer_edges(with_taskbar, i)
            for i, monitor in enumerate(with_taskbar)
        }

    def _learns(self, way: str) -> None:
        if way and (situation := self.figure.going_away.correct(way)):
            self.log.write("abseits_gemerkt", lage=situation, wie=way)

    def _is_watching(self) -> bool:
        try:
            return bool(self.figure.user_is_watching())
        except Exception as error:  # noqa: BLE001  Windows does not say: then as at work
            self.log.write("fehler", name="schaut_zu", grund=repr(error)[:200])
            return False

    def _other_screen(self, monitors: list[dict], now: int, anyway: bool = False) -> int | None:
        """The nearest other screen on which it disturbs nobody.

        anyway: the user asked for it like that, then also on one on which something is running.
        """
        mouse, there_now = self.hands.cursor(), []
        try:
            front, window, areas = (
                getattr(self.hands, "working_window", lambda place: None)(None),
                self.hands.all_windows(),
                {tuple(match["bereich"]): match.get("arbeit") for match in self.hands.monitors()},
            )
        except Exception:  # noqa: BLE001
            front, window, areas = None, [], {}
        for i, match in enumerate(monitors):
            match = {**match, "arbeit": areas.get(tuple(match["bereich"]))}
            if i != now and (
                (each := is_free(match, mouse, front[1:5] if front else None, window)) or anyway
            ):
                there_now.append(
                    (
                        not each,
                        abs(match["bereich"][0] - monitors[now]["bereich"][0])
                        + abs(match["bereich"][1] - monitors[now]["bereich"][1]),
                        i,
                    )
                )
        return min(there_now)[2] if there_now else None

    def away_sentence(self, said: str) -> str:
        """What only means something right after going away ("Nein, auf den anderen"); otherwise "".

        said: norm(text).
        """
        return self.figure.going_away.sentence(said)

    def _beside_the_mouse(self, monitor: ScreenView) -> None:
        """It flies there, and it rests there too, as long as it is to stay here: beside the mouse,
        on the side where there is room, never on it.
        """
        x, y = self.hands.cursor()
        x, y = (
            min(max(x, monitor.left), monitor.left + monitor.width - 1),
            min(max(y, monitor.top), monitor.top + monitor.height - 1),
        )
        there = (
            x
            + (
                -BESIDE_PX[0]
                if x > monitor.left + monitor.width - 2 * BESIDE_PX[0]
                else BESIDE_PX[0]
            ),
            y
            + (
                -BESIDE_PX[1]
                if y > monitor.top + monitor.height - 2 * BESIDE_PX[1]
                else BESIDE_PX[1]
            ),
        )
        self._fetched_here = True
        self.stage.send(
            {
                "art": "platz",
                "wo": [
                    round((there[0] - monitor.left) / monitor.width, 4),
                    round((there[1] - monitor.top) / monitor.height, 4),
                ],
                "auf": [monitor.left, monitor.top],
            }
        )
        self.stage.send({"art": "flieg", "x": x, "y": y})

    def _place_as_usual(self) -> None:
        """It is no longer to stay beside the mouse: its resting place is again where the user
        dragged it last, otherwise the edge.
        """
        if self._fetched_here:
            self._fetched_here = False
            self.stage.send(
                {
                    "art": "platz",
                    "wo": self.figure.usual_spot(),
                    **({"auf": list(usual)} if (usual := self.figure.usual_screen()) else {}),
                }
            )

    def was_sent_away(self) -> bool:
        """Does it stand elsewhere because it was sent away?

        Then its name fetches it back. If it was fetched here, it stays.
        """
        return self._away is not None and not self._fetched_here

    def stays_away_no_longer(self) -> None:
        """It was called or told where to work."""
        self._place_as_usual()
        if self._is_small:
            self._aside("")
        self._after_board = None  # first: the key loop reads along (away_again)
        self._away, self._way = None, ""
        self._move_in()
        if self._away is None or self._lies_at is not None and self._lies_at[:2] == self._away:
            self._end_loan()

    @property
    def home(self) -> tuple | None:
        """The screen on which it lives."""
        return self._home

    @home.setter
    def home(self, corner: tuple | None) -> None:
        if corner != self._home:
            self._home = corner
            self.figure.remember_home(corner)

    def _move_in(self) -> None:
        """Home, if it has one and the screen exists right now."""
        if self._home is not None and self._mapping_of(self._home) is not None:
            self._away, self._fetched_here = self._home, True

    def _belongs_to(self) -> tuple | None:
        """The screen on which it stands or to which it goes back as soon as the board with which it
        came is gone. None: it goes along with the user.
        """
        return self._after_board or self._away

    def _is_at_home(self) -> bool:
        """Does it stand there as otherwise, neither sent away nor fetched to the mouse?

        Also if it is only on another screen with a board.
        """
        return (
            self._away is None
            or self._belongs_to() == self._home
            and self._fetched_here
            and not self._is_small
        )

    def _with_the_board(self, corner: tuple) -> None:
        """A board comes to this screen, and Morph with it.

        If it has a place of its own, that stays where it is: it is with the board as long as that
        stands there, and goes back afterwards (away_again).
        """
        if self._away is not None:
            at_home = self._belongs_to()
            self._away, self._after_board = corner, at_home if at_home != corner else None

    def _holds_board(self) -> bool:
        """Is the user dragging a board over right now?"""
        return self._holding is not None and bool(self._standing_on_screen(self._holding[0]))

    # -- dragged over the edge with the mouse (web/bedienung.js, hinueber) ------------------------
    # how it was when the user took hold of it: (where the stage lay, _away, _fetched_here,
    # _after_board)
    _dragged: tuple | None = None

    def over_there(self, x: float, y: float, board: bool = False) -> bool:
        """The user is dragging the figure (or a board) over the edge: the stage goes along while
        they are still holding. The figure is at home there from now on: no action fetches it
        back out of their hand. With a board it is only on a visit. False: there is no other
        screen there.
        """
        target = next(
            (
                sentence
                for sentence in self._all_screens()
                if sentence[0] <= x < sentence[0] + sentence[2]
                and sentence[1] <= y < sentence[1] + sentence[3]
            ),
            None,
        )
        if self._lies_at is None or target is None or tuple(target[:2]) == self._lies_at[:2]:
            return False
        if not board:
            # pulled out of the corner, it is called back
            if self._dragged is None or self._is_small:
                self._dragged = (
                    (self._lies_at[:2], None, False, None)
                    if self._is_small
                    else (self._lies_at[:2], self._away, self._fetched_here, self._after_board)
                )
            self._lives_on(tuple(target[:2]))
        else:
            from_screen = self._holding[0] if self._holding is not None else self._lies_at[:2]
            self._holding = (
                (from_screen, tuple(target[:2])) if from_screen != tuple(target[:2]) else None
            )
            self._with_the_board(tuple(target[:2]))
        self.stage_on(self._as_mapping(target))
        return True

    def _lives_on(self, corner: tuple) -> None:
        """Like after "Bleib hier": it stands on this screen, even if the mouse or the work is
        elsewhere.
        """
        if self._is_small:
            self._aside("")
        self._after_board = None
        self._away, self._way, self._fetched_here = corner, "", True

    def board_over_there(self, number: str, box: list, corner: tuple) -> bool:
        """The user has dragged a board to this other screen and let go there (box in real pixels).

        The others come along: there is only one stage, otherwise they would be gone.
        """
        try:
            with self._board_lock:
                shape, new = (
                    next(
                        (
                            shape
                            for shape in self._standing_on_screen()
                            if shape.get("nr") == number
                        ),
                        None,
                    ),
                    self._mapping_of(corner),
                )
                old = self._mapping_of(shape.get("schirm")) if shape is not None else None
                if old is None or new is None:
                    return False
                if (old.left, old.top) == corner:  # the user brought it back again
                    return self.board_was_dragged(number, box)
                with self._corner_screen(old):
                    is_board = shape is not None and shape["form"] == "tafel"
                    shape_text = shape if is_board else self._meant_board()
                self._bring(
                    old,
                    new,
                    (shape_text, [*new.to_image(*box[:2]), *new.to_image(*box[2:])])
                    if shape_text is not None
                    else None,
                )
                self._hold(60)
                self.log.write("tafel_gezogen", nach=self.screen_name(corner))
                return True
        finally:  # only now: until then it was still over there among the drawings
            self._holding = None

    def figure_placed(self) -> None:
        """Let go. Over there: it lives there, and what was on the board comes along.

        Back again after all: it stays as it was. Otherwise the user at most fetched it out of its
        corner, or they put it down on the screen to which it only came to show something or with a
        board: then it stays there.
        """
        dragged, self._dragged = self._dragged, None
        if dragged is None:
            if self._is_small:
                self.stays_away_no_longer()
            elif (
                self._fetched_here
                and not self._on_loan
                and self._lies_at is not None
                and self._lies_at[:2] != self._belongs_to()
            ):
                was, self._after_board = self._belongs_to(), None
                self._away = self._lies_at[:2]
                self.home = self._away if was == self.home else self.home
            return
        if self._lies_at is not None and self._lies_at[:2] == dragged[0]:
            _, self._away, self._fetched_here, self._after_board = dragged
            return
        new, old = self._mapping_of(self._away), self._mapping_of(dragged[0])
        self.log.write("figur_gezogen", nach=self.screen_name(self._away))
        self.home = self._away
        if (
            new is not None
            and old is not None
            and any(
                shape["form"] in BOARD_FORMS or shape["form"] == "tafel"
                for shape in self._standing_on_screen(dragged[0])
            )
        ):
            with self._board_lock:
                self._bring(old, new)

    # -- it knows where it stands, and learns where it disturbs -----------------------------------
    # has something been running in front for a while that the user is watching?
    _film: bool = False
    # when last, the next look, and since when it can be seen again meanwhile
    _film_at = _film_look = _there_since = 0.0
    _went_by_itself = False

    def avoid_film(self) -> None:
        """From the key loop: if it was sent away twice already while the user was watching, it goes
        there by itself as soon as that begins, also again after it was briefly asked something.
        Once it is over, it is there again.
        """
        now = time.monotonic()
        if now < self._film_look or not (
            self._went_by_itself or self.figure.going_away.avoids("video")
        ):
            return
        self._film_look = now + FILM_LOOK_S
        if (
            not self._is_at_home()
            or self._has_been is not None
            or getattr(self.approval_card, "open", False)
        ):
            self._there_since = now
        if self._is_watching():
            self._film_at = now
            if (
                self._is_at_home()
                and self._disturbs_there()
                and self.figure.going_away.avoids("video")
                and (not self._film or now - self._there_since > AWAY_AGAIN_S)
                and self._has_been is None
                and not getattr(self.approval_card, "open", False)
            ):
                self._film, self._went_by_itself, self._there_since = True, True, now
                self.go("weg", by_itself=True)
        elif self._film and now - self._film_at > FILM_OVER_S:  # a pause in the film is no end yet
            if self._went_by_itself and self._away is not None and self._has_been is None:
                self.stays_away_no_longer()
            self._film = self._went_by_itself = False

    def _disturbs_there(self) -> bool:
        """Is the film running on the screen on which it lives?

        On the other one it disturbs nobody. If it goes along otherwise, it is always this one.
        """
        front = (
            getattr(self.hands, "working_window", lambda point: None)(None)
            if self._away is not None
            else None
        )
        return (
            front is None
            or (screen := self._mapping_of(self._away)) is None
            or screen.contains((front[1] + front[3]) // 2, (front[2] + front[4]) // 2)
        )

    def figure_text(self) -> str:
        """For Claude, with the task: where its figure could be covering something right now, and
        whether others see it. It is missing on Claude's images. "": it probably disturbs nobody,
        or the stage does not say.
        """
        place = getattr(self.stage, "figure_place", None)
        # the second one stands under "Eingestellt" already
        if place is None or self._is_small or self.was_sent_away():
            return ""
        x, y, radius = place
        front = getattr(self.hands, "working_window", lambda point: None)(None)
        everything, talking = bool(self.figure.screen_is_filled()), bool(self.figure.in_a_meeting())
        above = front is not None and front[1] <= x < front[3] and front[2] <= y < front[4]
        if not (above or everything or talking):
            return ""
        monitor = self._mapping
        where = (
            f", im Bild bei {monitor.to_image(x, y)[0]},{monitor.to_image(x, y)[1]} und rund "
            f"{round(2 * radius * monitor.image_width / monitor.width)} Pixel gross"
            if monitor is not None and monitor.contains(x, y)
            else ""
        )
        return (
            "Ihre Figur steht "
            + ("über dem vorderen Fenster" if above else "neben dem vorderen Fenster")
            + where
            + " (auf Ihren Bildern fehlt sie)."
            + (" Vorn füllt etwas den ganzen Bildschirm." if everything else "")
            + (" Eine Besprechung ist offen." if talking else "")
            + (
                f" In einer Bildschirmfreigabe sehen andere "
                f"sie{'' if self.figure.others_see_it() else ' nicht'}."
                if everything or talking
                else ""
            )
            + " Nur wenn sie genau das verdeckt, worum es ihm geht, gehen Sie mit «Geh weg» "
            "(`einstellung`) von selbst; sonst kein Wort darüber."
        )

    def to_the_card(self, there_now: bool) -> None:
        """Sent away or fetched here, and a card needs the user: the card stands on the screen on
        which work is done. On the other one the user would perhaps not see it.

        The rest stays where it is (card_window.py). Only where that does not work, the stage comes
        itself and leaves again afterwards.
        """
        if self._away is None or self._has_been is None:
            return
        window, work = self.card_window, self._mapping_of(self._works_on)
        if not there_now:
            if window is not None:
                window.close_card()
            self.stage_to(self._mapping_of(self._away))
        elif (
            window is None
            or work is None
            or self._lies_at is None
            or self._lies_at[:2] == (work.left, work.top)
            or not window.open_on((work.left, work.top, work.width, work.height))
        ):
            self.stage_to(work)

    # -- the signs of a reflex (reflex_signs.py) -------------------------------------------------
    # the stage lies with the reflex right now, and the figure that was sent elsewhere cannot be
    # seen for that long
    _on_loan = False
    _signs_until = 0.0  # this long something still stands there
    _stroke_until = 0.0  # this long what the user has circled can be seen

    def signs_at(self, box: Sequence[int] | None = None) -> None:
        """A reflex begins in this box (left, top, right, bottom; without: in the window in front):
        the stage lies on this screen. If it was sent away, it stays away.
        """
        self._signs_until, all_of_them = float("inf"), self._all_screens()
        if len(all_of_them) < 2 or self._lies_at is None:
            return
        if not box:
            front = getattr(self.hands, "working_window", lambda spot: None)(None)
            box = front[1:5] if front else None
        point = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2) if box else self.hands.cursor()
        target = self._as_mapping(
            all_of_them[window_layouts.screen_of(self._monitors(all_of_them), *point)]
        )
        if self._lies_at[:2] == (target.left, target.top):
            return
        if self._away is None:  # it is working there now, as with every other action
            return self.works_on(target)
        if (target.left, target.top) != self._away:
            self._on_loan = True
            self.stage.send({"art": "leihe", "an": True})  # first: it does not come along
        self.stage_on(target)

    def _end_loan(self) -> None:
        if self._on_loan:
            self._on_loan = False
            self.stage.send({"art": "leihe", "an": False})

    def signs_over(self, seconds: float) -> None:
        self._signs_until = time.monotonic() + seconds

    def away_again(self) -> None:
        """From the key loop: if it had to come here briefly to show something, it leaves again as
        soon as that no longer stands there. If it came with a board, it leaves after that.
        """
        if (
            (at_home := self._after_board) is not None
            and self._has_been is None
            and not self._holds_board()
            and not self._standing_on_screen(self._away)
        ):
            self._after_board = None
            if self._mapping_of(at_home) is not None:
                self._away = at_home
            else:  # this screen no longer exists
                self.stays_away_no_longer()
        if (
            self._away is not None
            and self._has_been is None
            and self._lies_at is not None
            and self._lies_at[:2] != self._away
            and time.monotonic() > max(self._signs_until, self._stroke_until)
        ):
            now, place = time.monotonic(), self._lies_at[:2]
            if not any(
                now - since < duration and shape.get("schirm") == place
                for since, duration, shape in list(self.drawings)
            ):
                self.stage_on(self._mapping_of(self._away) or self._as_mapping(self.eyes.screen()))

    # -- while sharing (video mode: Discord, Teams, OBS) ------------------------------------------
    # (next look, on which other screen the user is, since when)
    _sharing: tuple = (-1e9, None, 0.0)

    def while_sharing(self) -> None:
        """From the key loop, only in video mode: whoever shares or records wants it where they are
        themselves right now, also without a task. If the user named a screen ("Bleib links",
        "Arbeite rechts"), it stays there. It does not follow as long as it is working, a board
        stands there or the mouse still lies where Morph left it itself.
        """
        now, (started, there, since) = time.monotonic(), self._sharing
        if now < started:
            return
        self._sharing = (now + 0.5, None, 0.0)
        if (
            self._away is not None
            or self._has_been is not None
            or self._lies_at is None
            or getattr(self.eyes, "fixed_screen", lambda: None)() is not None
            or self.stays_on() is not None
            or self.board_is_there()
        ):
            return
        if len(all_of_them := self._all_screens()) < 2:
            return
        screen = all_of_them[
            window_layouts.screen_of(self._monitors(all_of_them), *self.hands.cursor())
        ]
        if (here := tuple(screen[:2])) == self._lies_at[:2]:
            return
        self._sharing = (now + 0.5, here, since if here == there else now)
        if here == there and now - since >= SHARING_S:  # not with every short trip of the mouse
            self.log.write("schirm_teilen")
            self.stage_on(self._as_mapping(screen))

    def circled_at(self, x: float | None, y: float | None) -> None:
        """The user circles something with the mouse: the stage comes to their stroke, otherwise
        they would not see it, and it stays as long as the stroke is shown, wherever it lives. The
        eyes stay where they are: a task may be running, and the next one is about the circle
        anyway (stage_for_task).
        """
        if x is None or y is None:
            return
        self._stroke_until = time.monotonic() + STROKE_SHOWN_S
        self.mark_moved(x, y, True)

    def mark_moved(self, x: float, y: float, certain: bool = False) -> None:
        """From the thread of the marks: the window to which one sticks lies here now.

        If it is another screen, the stage comes along, unless a board stands on its own one: nobody
        is to take that away from the user (certain: yes it does, the user is pointing there
        themselves).
        """
        left, top, command, here = self._lies_at or (0, 0, 0, 0)
        if (
            not command
            or left <= x < left + command
            and top <= y < top + here
            or not certain
            and self._standing_on_screen((left, top))
        ):
            return
        if new := self.screen_at(x, y):
            self.stage_on(self._as_mapping(new), fetches=certain)

    # -- drawings that stand there (without marks) ------------------------------------------------
    def _standing_on_screen(self, place: tuple | None = None) -> list[dict]:
        now = time.monotonic()
        return [
            shape
            for since, duration, shape in list(self.drawings)
            if now - since < duration
            and "marke" not in shape
            and (place is None or shape.get("schirm") == place)
        ]

    def board_is_there(self) -> bool:
        return any(
            shape["form"] in BOARD_FORMS or shape["form"] == "tafel"
            for shape in self._standing_on_screen()
        )

    def _where_is_it(self, there_now: list[dict] | None = None) -> ScreenView | None:
        """Where the stage lies goes first: that is what the user sees.

        Otherwise where something was drawn last.
        """
        places = [
            shape.get("schirm")
            for shape in (self._standing_on_screen() if there_now is None else there_now)
        ]
        return self._mapping_of(
            self._lies_at[:2]
            if self._lies_at and self._lies_at[:2] in places
            else places[-1]
            if places
            else None
        )

    # -- the beginning of a task ------------------------------------------------------------------
    def stage_for_task(self, is_circled: bool = False) -> None:
        """The eyes have chosen their screen (the set one or the one with the mouse).

        The stage comes there too, unless the user is talking about what stands on another one. If
        they name the screen themselves, that one counts for image and board.

        is_circled: it is the screen on which the user has just circled something. That says what
        they mean, no word of the sentence changes it; for this task the set work screen does not
        count, otherwise the window with the circle would be fetched over there.
        """
        sentence, self._new_sentence = self._new_sentence, ""
        self.board_mapping, self._wished, self._screen_was_named = None, False, is_circled
        if is_circled:
            sentence = ""
        if wish := screen_wish(sentence) if sentence else "":
            all_of_them, (left, top, width, height) = self._all_screens(), self.eyes.screen()
            number = (
                window_layouts.screen_by_word(
                    self._monitors(all_of_them), wish, (left + width / 2, top + height / 2)
                )
                if len(all_of_them) > 1
                else None
            )
            if number is not None:
                self.eyes.number, self._wished, self._screen_was_named = number, True, True
        elif (
            sentence
            and _HERE_THERE.search(sentence)
            and self.stays_on() is not None
            and getattr(self.eyes, "fixed_screen", lambda: None)() is None
            and hasattr(self.eyes, "pointer_screen")
        ):
            # "Was ist das hier?": the user is pointing at something, also right after the last task
            self.eyes.number = self.eyes.pointer_screen()
        place = here = self._as_mapping(self.eyes.screen())
        self._works_on, self._has_been, self._mouse_left_at = (
            (here.left, here.top),
            frozenset({(here.left, here.top)}) if self.figure.in_a_task() else None,
            None,
        )
        # this screen no longer exists
        if self._away is not None and self._mapping_of(self._away) is None:
            self.stays_away_no_longer()
        elif self._away is None:  # at the start, or its screen is there again
            self._move_in()
        if (
            self.card_window is not None
            and self._has_been is not None
            and self._away not in (None, self._works_on)
        ):
            self.card_window.prepare()
        if sentence and not self._wished and (there_now := self._standing_on_screen()):
            shape = there_now[-1] if self._is_answer else means_the_other_one(sentence, there_now)
            # "Das stimmt nicht", "Hä?": the user is looking at it right now, after all
            if (
                shape is None
                and self._noted
                and not _ELSEWHERE.search(sentence)
                and len(sentence.split()) <= (8 if self._talks_about_it else 3)
            ):
                shape = there_now[-1]
            there = self._mapping_of(shape.get("schirm")) if shape is not None else None
            if there is not None and (there.left, there.top) != (here.left, here.top):
                place = self.board_mapping = there
                with self._corner_screen(there), self._board_lock:
                    self._hold(60)
            elif not self._standing_on_screen((here.left, here.top)):
                # on their screen nothing stands with which it would go on
                self._about_board = False
        self.stage_on(place, fetches=self._wished or place is not here or is_circled)

    def screen_hint(self) -> str:
        """For Claude: it does not have to fetch the named screen first."""
        return (
            "Bildschirm: Das Bild zeigt schon den Bildschirm, den der Nutzer nennt, und dort "
            "steht, was Sie zeichnen. Kein `bildschirm`."
            if self._screen_was_named
            else ""
        )

    @staticmethod
    def _monitors(all_of_them: list[tuple]) -> list[dict]:
        return [
            {"bereich": (left, top, left + width, top + height)}
            for left, top, width, height in all_of_them
        ]

    # -- where a call draws -----------------------------------------------------------------------
    def _choose_place(self, name: str, monitor: tuple, options: dict) -> Any:
        """Gives the place for the thread and puts the stage there. Under the lock of the board."""

        def value(i: int, key: str, otherwise: Any = None) -> Any:
            return options.get(key, monitor[i] if len(monitor) > i else otherwise)

        if name in ("_w_zeichne", "_w_erklaere", "explain_further") or name in DRAW_AHEAD:
            given: Any = None
            steps: Any = ()
            # (input, shapes), with a model (input, before, shape) or (input, shape)
            if name in DRAW_AHEAD:
                given, *rest = monitor
                shapes = [
                    shape
                    for result in rest
                    for shape in ([result] if isinstance(result, dict) else result)
                ]
            elif name == "_w_zeichne":
                shapes = value(0, "formen", ())
            else:
                steps = value(0, "schritte", ())
                shapes = [shape for step in steps for shape in step.get("formen", ())]
            if name != "explain_further":  # there the drawing ahead has said it already
                self.remember_purpose(
                    getattr(getattr(given, "stream", None), "root", None)
                    if name in DRAW_AHEAD
                    else options
                )
            shapes, names = (
                [shape for shape in shapes if isinstance(shape, dict)],
                [
                    raised["name"]
                    for step in steps
                    for raised in step.get("hebe", ())
                    if raised.get("name")
                ],
            )
            self.judge_board(name, shapes, names)
            place = self._place_for(name, shapes, names, given)
            with self._corner_screen(place):
                where = self.view
            if (
                place is None
                or self._wished
                or self.board_mapping is None
                and not self._at_its_place()
            ):
                self.works_on(where, fetches=True)  # it points at a window that lies there
            else:
                self.stage_to(where)
            with self._corner_screen(place):
                # so that the figure beside it does not sit down on any text either
                self.tell_content()
            return place
        # the screen in the image, with what points at it
        if name == "_w_ausschnitt" and value(0, "was") not in ("tafel", "zeichnung"):
            self.stage_to(self._mapping)
            return None
        there_now = self._standing_on_screen()
        if name == "_w_ausschnitt" and value(2, "name"):
            there_now = [
                shape for shape in self._named(value(2, "name")) if "marke" not in shape
            ] or there_now
        elif name == "change_model" or value(0, "was") == "modell":
            there_now = [shape for shape in there_now if shape["form"] == "modell"][-1:]
        there = self._where_is_it(there_now)
        if name not in ("can_colour", "_which"):  # these only ask
            self.stage_to(there)
        return there

    def _place_for(self, name: str, shapes: list[dict], names: list[str], given: Any = None) -> Any:
        if self._mapping is None:
            return None
        entry = self._ahead if name == "_w_zeichne" else given
        # what stands there already is finished where it began
        if (
            entry is not None
            and getattr(entry, "placed", None)
            or name in ("_w_erklaere", "explain_further")
            and self._explained_steps
        ):
            return BOARD
        there = self.board_mapping
        on_it = self._standing_on_screen((there.left, there.top)) if there is not None else []
        on_window = [
            shape
            for shape in shapes
            if shape.get("form") in SHOWS
            and {"x", "y", "x2", "y2"} <= set(shape)
            and not self._at_content(shape, on_it)
        ]
        if (
            name == "_w_zeichne"
            and on_window
            and all(shape.get("form") in SHOWS for shape in shapes)
        ):
            return None  # marks and strokes: they belong to the window in the image
        if self._wished:
            return BOARD
        # it points at windows too: then it belongs where those lie
        if name in ("_w_erklaere", "explain_further") and on_window:
            self.board_mapping = None
        elif there is None and (shape := self._stands_elsewhere(shapes, names)) is not None:
            self.board_mapping = self._mapping_of(shape.get("schirm"))
        elif (
            there is None
            and not self._at_its_place()
            and not self._standing_on_screen((self._mapping.left, self._mapping.top))
        ):
            # it only looked at another one briefly, or it was sent away: a new board stands where
            # it is
            self.board_mapping = self._mapping_of(self._away or self._works_on)
        elif (
            there is None
            and not on_window
            and self._away is None
            and not self._wants_that_place
            and any(shape.get("form") in BOARD_FORMS and "x" not in shape for shape in shapes)
            and not self._standing_on_screen((self._mapping.left, self._mapping.top))
        ) and (
            corner := self._screen_with_room(
                shapes, "gross" if name in ("_w_erklaere", "explain_further") else ""
            )
        ) is not None:
            # here it would be in the way, there it would not (board_spot.py)
            self.board_mapping = self._mapping_of(corner)
        return BOARD

    def _at_its_place(self) -> bool:
        """Does the last image show the screen on which it is working in this task (sent away: on
        which the figure stands)?
        """
        place = self._away or self._works_on
        return (
            place is None
            or self._mapping is None
            or place == (self._mapping.left, self._mapping.top)
        )

    def _stands_elsewhere(self, shapes: list[dict], names: list[str]) -> dict | None:
        """Claude calls something by its name that stands on the other screen and not here: then it
        goes on there instead of standing there twice.
        """
        mapping: Any = self._mapping
        here, small = (mapping.left, mapping.top), {str(name).lower() for name in names}
        meant = [
            shape
            for shape in self._standing_on_screen()
            if shape.get("name")
            and str(shape["name"]).lower() in small
            or any(self._is_same(shape_wanted, shape) for shape_wanted in shapes)
        ]
        return (
            None
            if any(shape.get("schirm") == here for shape in meant)
            else meant[-1]
            if meant
            else None
        )

    def _is_same(self, wanted: dict, known: dict) -> bool:
        """Does the new shape mean what stands there already as the known one?"""
        from ..tools.drawing_updates import ONCE_PER_TITLE

        name = str(wanted.get("name") or "").strip().lower()
        if name and name in (str(known.get("name", "")).lower(), known.get("nr")):
            return True
        if wanted.get("form") != known["form"] or known["form"] not in ONCE_PER_TITLE:
            return False
        if (
            wanted.get("vorlage")
            and self.features.models is not None
            and self.features.models.template(wanted) == known.get("text")
        ):
            return True
        return (
            bool(wanted.get("text"))
            and str(wanted["text"]).strip().lower() == str(known.get("text", "")).lower()
        )

    def _only_here(self, before: set) -> None:
        """After drawing: a board stands on exactly one screen.

        What was fleeting elsewhere, belonged to an explanation or shows the same is gone there;
        what the user expressly wanted to leave standing stays. before: the numbers that stood there
        before already.
        """
        with self._board_lock:
            if self.view is None or not (
                new := [
                    shape
                    for shape in self._standing_on_screen(self._here())
                    if (shape["form"] in BOARD_FORMS or shape["form"] == "tafel")
                    and shape.get("nr") not in before
                ]
            ):
                return
            gone = [
                shape
                for shape in self._standing_on_screen()
                if shape.get("schirm") != self._here()
                and shape.get("nr")
                and (
                    not shape.get("bleibt")
                    or shape.get("lektion")
                    or any(self._is_same(other, shape) for other in new)
                )
            ]
            if gone:
                self._take_away(gone)

    # -- "Tafel auf den anderen Bildschirm", "Zeig es links" --------------------------------------
    def board_to_screen(self, direction: str) -> str:
        """What stands there moves, also in the middle of the explanation.

        direction: "linken", "oberen", "anderen", "haupt", "ersten", "zweiten", "hier" or only
        "links", "oben" ...: the screen on this side, and if there is none, the edge. Gives the key
        for the answer (texts.py).
        """
        with self._board_lock:
            old, all_of_them = self._where_is_it(), self._all_screens()
            if old is None or not self.board_is_there():
                return "tafel.keine"
            monitors = self._monitors(all_of_them)
            now = next(
                (
                    i
                    for i, sentence in enumerate(all_of_them)
                    if tuple(sentence[:2]) == (old.left, old.top)
                ),
                None,
            )
            if direction in ("links", "rechts", "oben", "unten"):
                number = (
                    window_layouts.neighbour(monitors, now, direction) if now is not None else None
                )
                if number is None:
                    with self._corner_screen(old):
                        self.stage_to(old)
                        self.move_board(direction)
                    return "tafel.umgezogen"
            else:
                place = (
                    self.hands.cursor()
                    if direction == "hier"
                    else (old.left + old.width / 2, old.top + old.height / 2)
                )
                number = (
                    window_layouts.screen_by_word(monitors, direction, place)
                    if len(all_of_them) > 1
                    else None
                )
            if number is None:
                return "tafel.ein_schirm"
            if number == now:
                self.stage_to(old)
                return "tafel.schon_dort"
            self._bring(old, new := self._as_mapping(all_of_them[number]))
            self._with_the_board((new.left, new.top))
            return "tafel.umgezogen"

    def _bring(
        self, old: ScreenView, new: ScreenView, placed: tuple[dict, list] | None = None
    ) -> None:
        """Everything that stands on the board on the one screen, to the same spot on the other one,
        equally large in proportion. placed: the user dragged this board into this field (image
        pixels, new).
        """
        from ..overlay.board_changes import moved, one_after_another
        from ..overlay.board_placement import inner_area, scaled_title_bar

        along = [
            shape for shape in self._standing_on_screen((old.left, old.top)) if shape.get("nr")
        ]
        boards, ways = [shape for shape in along if shape["form"] == "tafel"], {}
        with self._corner_screen(new):
            for board in boards:
                there_to = placed is not None and board["nr"] == placed[0].get("nr")
                box = (
                    placed[1]
                    if placed is not None and there_to
                    else self._on_new_screen(old, board)
                )
                factor = (box[2] - box[0]) / max(board["x2"] - board["x"], 1)
                ways[board["nr"]] = (
                    board,
                    {
                        **board,
                        **dict(zip(("x", "y", "x2", "y2"), box, strict=False)),
                        "gross": board.get("gross", 1.0) * factor,
                        **scaled_title_bar(board, factor),
                        **({"gestellt": True, "verschoben": True} if there_to else {}),
                    },
                    factor,
                )

        def way(shape: dict) -> tuple[float, float, float]:
            from ..tools.board_shapes import outline

            board = next(
                (board for board in reversed(boards) if self._on_board(outline(shape), [board])),
                None,
            )
            # single shapes, dragged together
            if board is None and placed is not None and placed[0].get("nr") is None:
                (right, drawing), factor = (
                    placed,
                    (placed[1][2] - placed[1][0]) / max(placed[0]["x2"] - placed[0]["x"], 1),
                )
                return factor, drawing[0] - factor * right["x"], drawing[1] - factor * right["y"]
            if board is None:  # on no board: the same spot in proportion
                right = outline(shape)
                return (
                    1.0,
                    (right["x"] + right["x2"]) / 2 * (new.image_width / old.image_width - 1),
                    (right["y"] + right["y2"]) / 2 * (new.image_height / old.image_height - 1),
                )
            _, moved_shape, factor = ways[board["nr"]]
            (left, top, *_), (left2, top2, *_) = inner_area(board), inner_area(moved_shape)
            return factor, left2 - factor * left, top2 - factor * top

        numbers, before = {shape["nr"] for shape in along}, self._moved
        new_ones = {
            shape["nr"]: {
                **(ways[shape["nr"]][1] if shape["form"] == "tafel" else moved(shape, way(shape))),
                "schirm": (new.left, new.top),
            }
            for shape in along
        }
        # for the steps of a running explanation that are still to come
        explained = next((each for each in reversed(boards) if self._explains_on(each)), None)
        if explained is not None:
            board = explained
            _, moved_shape, factor = ways[board["nr"]]
            (left, top, *_), (left2, top2, *_) = inner_area(board), inner_area(moved_shape)
            self._moved = (
                moved_shape,
                one_after_another(
                    (factor, left2 - factor * left, top2 - factor * top),
                    before[1] if before else (1.0, 0.0, 0.0),
                ),
            )
        self.drawings = [
            (drawing[0], drawing[1], new_ones[drawing[2]["nr"]])
            if drawing[2].get("nr") in numbers and "marke" not in drawing[2]
            else drawing
            for drawing in self.drawings
        ]
        self._flow, self._board_before = None, []
        self.board_mapping = (
            None
            if self._mapping is not None
            and (new.left, new.top) == (self._mapping.left, self._mapping.top)
            else new
        )
        self._wished = True
        with self._corner_screen(new):
            self.stage_on(new)
            self._redraw()  # with this it is gone at the old place

    # -- "Schieb Brave auf den linken Bildschirm" -------------------------------------------------
    def window_to_screen(self, name: str, direction: str) -> bool:
        """Without Claude: the window (or "fenster": the one in front) in the same size to this
        screen and to the front. False: Claude is to try that, for example because the program is
        not open at all. It does not touch blocked windows.
        """
        from ..safety.gatekeeper import why_blocked

        put, monitors = getattr(self.hands, "move_to_screen", None), self.hands.monitors()
        if put is None or len(monitors) < 2:
            return False
        if name in ("fenster", "window"):
            front = self.hands.front_handle()
            window = next(
                (
                    window
                    for window in self.hands.all_windows()
                    if getattr(window, "hwnd", None) == front
                ),
                None,
            )
        else:
            window = self.hands.find_window(name)
        if window is None or why_blocked(window.process, window.title, self.rules):
            return False
        try:
            # for Windows what is minimised lies far outside on the left (-32000): where it really
            # lies only shows afterwards
            if getattr(window, "minimized", False):
                self.hands.place_window(window, "vorn")
                window = next(
                    (
                        box
                        for box in self.hands.all_windows()
                        if getattr(box, "hwnd", None) == window.hwnd
                    ),
                    window,
                )
            number = window_layouts.screen_by_word(
                monitors,
                direction,
                self.hands.cursor() if direction == "hier" else window_layouts.middle_of(window),
            )
            if number is None:
                return False
            self.hands.place_window(window, "vorn")
            if window_layouts.screen_of(monitors, *window_layouts.middle_of(window)) != number:
                put(window, monitors[number]["arbeit"])
        except OSError as error:
            self.log.write("fehler", name="schieben", grund=repr(error)[:200])
            return False
        self.log.write("schieben", prozess=window.process, schirm=number)
        return True
