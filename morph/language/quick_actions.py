"""Everyday actions without Claude: "Geh zu Chrome", "Scroll runter", "Neuer Tab", "Lauter", "Wie
spät ist es?".

Through Claude something like this takes about three seconds, here a fraction of that. That is why
only what is clear: a whole sentence from the list, nothing after it. What already means something
else ("Weiter", "Zurück", "Pause", "Schneller", "Grösser") is never in here. In doubt Claude
answers: do() then returns False.

Every action goes through the same gate as one of Claude's (toolbox.run_tool: gatekeeper, blocked
windows, emergency stop, the user's mouse). But it looks beforehand whether the gatekeeper allows it
without asking: a short sentence never becomes a card. Nothing here closes, deletes or sends
anything. Calls are in phone_calls.py. Keys for tabs and pages only go to a browser that is in front
right now.
"""

from __future__ import annotations

import datetime as dt
import re
import time
from collections.abc import Callable
from typing import Any

from ..common.configuration import OWN_PROGRAMS
from ..common.event_log import for_the_log
from ..common.texts import T, program_name
from ..desktop import phone_calls
from ..safety.gatekeeper import ALLOWED, check, why_blocked

NOTCHES = {"wenig": 3, "": 7, "viel": 15}  # notches of the mouse wheel
LOUDER_TIMES = 5  # Windows changes two percent per press
# "Ton aus" twice in quick succession: the key toggles and would otherwise switch the sound on again
SOUND_AGAIN_S = 15.0
LISTEN_S = 0.4  # this long it listens whether anything is running at all: the pause key toggles too
# only in the browser
KEYS = {
    "neu": "ctrl+t",
    "naechster": "ctrl+tab",
    "voriger": "ctrl+shift+tab",
    "zurueck": "alt+left",
    "laden": "f5",
}
# Names that also mean a spot in a page or in Morph itself: "Geh zu den Einstellungen"
PLACES = frozenset(
    """
        einstellungen settings kalender calendar mail mails email fotos photos karten maps uhr clock
        wecker wetter weather musik music notizen notes start home anfang ende oben unten kamera
        camera store download downloads desktop suche search hilfe help kontakte contacts dateien
        files aufgaben tasks nachrichten news tafel board zettel morph morph dirigent claude
        """.split()
)

_CAN = r"(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?|(?:can|could|would)\s+you\s+)?"
_LITTLE = (
    r"(?P<wenig>ein\s+(?:bisschen|wenig|kleines\s+stück|stück)|etwas|"
    r"a\s+(?:little\s+)?bit(?:\s+(?:more|further))?|a\s+little(?:\s+(?:more|further))?|"
    r"slightly)"
)
_MUCH = r"(?P<viel>viel|weit|ein\s+ganzes\s+stück|a\s+lot|far)"
_AMOUNT = (
    rf"(?:(?:noch\s+|wieder\s+)?(?:{_LITTLE}|{_MUCH})|noch|weiter|wieder|noch\s+weiter|"
    rf"more|"
    rf"further|back)"
)
_DOWN, _UP = (
    r"(?:runter|hinunter|herunter|nach\s+unten|abwärts|down(?:wards)?)",
    r"(?:rauf|hoch|hinauf|herauf|nach\s+oben|aufwärts|up(?:wards)?)",
)
_WHERE_TO = rf"(?:(?P<runter>{_DOWN})|(?P<rauf>{_UP}))"
_ON_PAGE = r"(?:\s+(?:auf\s+der\s+seite|on\s+(?:the|this)\s+page))?"
SCROLL = (
    re.compile(rf"^{_CAN}(?:scrolle?|rolle?)\s+(?:{_AMOUNT}\s+)?{_WHERE_TO}{_ON_PAGE}$"),
    re.compile(rf"^{_CAN}(?:scrolle?|rolle?)\s+{_WHERE_TO}\s+{_AMOUNT}{_ON_PAGE}$"),
    re.compile(rf"^{_CAN}(?:{_AMOUNT}\s+)?{_WHERE_TO}\s?(?:scrollen|rollen){_ON_PAGE}$"),
)
_ALL_DOWN, _ALL_UP = (
    r"(?:ganz\s+(?:nach\s+unten|runter|hinunter)|(?:all\s+the\s+way|right)\s+down|"
    r"to\s+the\s+(?:very\s+)?bottom)",
    r"(?:ganz\s+(?:nach\s+oben|rauf|hoch|hinauf)|(?:all\s+the\s+way|right)\s+up|"
    r"to\s+the\s+(?:very\s+)?top)",
)
TO_THE_END = re.compile(
    rf"^{_CAN}(?P<verb>(?:scrolle?|rolle?|go|geh)\s+)?(?:(?P<runter>{_ALL_DOWN})|"
    rf"(?P<rauf>{_ALL_UP}))(?P<seite>\s+(?:auf\s+)?(?:der|of\s+the)\s+(?:seite|"
    rf"page))?(?P<ende>\s+scrollen)?$"
)
_TO_THE = (
    r"(?:(?:geh|wechsle?|wechsel|spring|go|switch|jump)\s+)?(?:(?:zum|in\s+den|"
    r"to\s+the)\s+)?"
)
TAB = (
    (
        "neu",
        re.compile(
            rf"^{_CAN}(?:(?:öffne?|mach|mache|open)\s+)?(?:(?:mir\s+)?(?:einen|ein|"
            rf"a)\s+)?(?:neue[rn]?|new)\s+tab(?:\s+(?:auf|öffnen|aufmachen))?$"
        ),
    ),
    ("naechster", re.compile(rf"^{_TO_THE}(?:nächste[rn]?|next)\s+tab$")),
    ("voriger", re.compile(rf"^{_TO_THE}(?:vorherige[rn]?|vorige[rn]?|previous)\s+tab$")),
    (
        "zurueck",
        re.compile(
            r"^(?:geh\s+)?(?:(?:eine|die|zur)\s+)?(?:(?:vorherige|vorige)n?\s+)?seite\s+zurück$|"
            r"^(?:geh\s+)?zurück\s+zur\s+(?:vorherigen|vorigen)\s+seite$|"
            r"^(?:go\s+)?(?:back\s+(?:a|one)\s+page|one\s+page\s+back|"
            r"back\s+to\s+the\s+previous\s+page)$"
        ),
    ),
    (
        "laden",
        re.compile(
            rf"^{_CAN}(?:(?:lade?|lad)\s+(?:(?:die|diese)\s+)?seite\s+neu|(?:(?:die|"
            rf"diese)\s+)?(?:seite\s+)?neu\s?laden|(?:reload|refresh)\s+(?:the|this)\s+page|"
            rf"reload)$"
        ),
    ),
)
_THE_SOUND = r"(?:es|das|den\s+ton|die\s+lautstärke|den\s+(?:pc|computer))"
LOUD = (
    re.compile(
        rf"^{_CAN}(?:(?:mach|mache|stell|stelle)\s+)?(?:{_THE_SOUND}\s+)?(?:(?:noch|etwas|viel|"
        rf"ein\s+(?:bisschen|wenig))\s+)*(?:(?P<lauter>lauter)|leiser)(?:\s+(?:machen|stellen))?$"
    ),
    re.compile(
        r"^(?:(?:(?:a\s+(?:little\s+)?bit|a\s+little|much|even)\s+)?(?:(?P<lauter>louder)|"
        r"quieter)|volume\s+(?:(?P<auf>up)|down)|turn\s+(?:it|the\s+(?:volume|"
        r"sound))\s+(?:(?P<hoch>up)|down)(?:\s+a\s+(?:bit|little))?|turn\s+(?:(?P<rauf>up)|"
        r"down)\s+the\s+(?:volume|sound))$"
    ),
)
_OFF, _ON = (
    r"(?:aus|ab|off|ausschalten|ausmachen|stumm(?:\s?schalten)?)",
    r"(?:wieder\s+)?(?:an|ein|on|anschalten|einschalten|anmachen)",
)
SOUND = re.compile(
    rf"^{_CAN}(?:(?:mach|mache|schalte?|turn)\s+)?(?:(?:den|the)\s+)?(?:ton|"
    rf"sound)\s+(?:(?P<aus>{_OFF})|{_ON})$|^{_CAN}(?:schalte?\s+)?den\s+(?:pc|"
    rf"computer)\s+(?P<stumm>stumm)(?:\s?schalten)?$|"
    r"^(?:turn\s+)?(?P<off>off|on)\s+the\s+sound$|^(?:(?P<mute>mute)|unmute)\s+the\s+(?:pc|"
    r"computer|sound|volume)$"
)
_SONG = r"(?:die\s+musik|den\s+song|das\s+(?:lied|video)|the\s+(?:music|song|video))"
MUSIC = (
    (
        "pause",
        re.compile(
            rf"^{_CAN}(?:(?:musik|song|lied|video)\s+pausieren|"
            rf"(?:mach\s+)?(?:die\s+)?musik\s+aus(?:machen)?|(?:stop|turn\s+off)\s+the\s+music|"
            rf"pausiere?\s+{_SONG}|{_SONG}\s+pausieren|pause\s+{_SONG})$"
        ),
    ),
    (
        "weiter",
        re.compile(
            rf"^{_CAN}(?:musik\s+(?:weiter|weiterspielen|fortsetzen)|(?:spiele?|"
            rf"mach)\s+die\s+musik\s+weiter|die\s+musik\s+weiterspielen|(?:resume|unpause|"
            rf"continue)\s+the\s+music)$"
        ),
    ),
    (
        "naechstes",
        re.compile(
            rf"^{_CAN}(?:(?:spiele?|mach|play)\s+)?(?:(?:das|den|"
            rf"the)\s+)?(?:nächste[sr]?n?\s+(?:lied|song|track)|next\s+(?:song|"
            rf"track))(?:\s+(?:spielen|abspielen|an))?$|^(?:skip|überspring)\s+(?:(?:this|the|das|"
            rf"den)\s+)?(?:song|track|lied)$|^(?:das\s+)?lied\s+überspringen$"
        ),
    ),
)
CLOCK = re.compile(
    r"^(?:(?:und\s+)?wie\s+spät\s+(?:ist\s+es|haben\s+wir(?:\s+es)?)|(?:weisst\s+du|sag\s+mir|"
    r"kannst\s+du\s+mir\s+sagen)\s+wie\s+spät\s+es\s+ist|wie\s?viel\s+uhr(?:\s+(?:ist\s+es|"
    r"haben\s+wir))|sag\s+mir\s+die\s+(?:uhrzeit|zeit)|what\s+time\s+is\s+it|what\s?(?:s|"
    r"\s+is)\s+the\s+time|(?:tell\s+me|do\s+you\s+know)\s+(?:the\s+time|"
    r"what\s+time\s+it\s+is))(?:\s+(?:gerade|now|right\s+now))?$"
)
DAY = re.compile(
    r"^(?:und\s+)?(?:welche[nr]?\s+(?:tag|wochentag)\s+(?:ist|haben\s+wir)(?:\s+(?:heute|es))?|"
    r"welches\s+datum\s+(?:ist|haben\s+wir)(?:\s+heute)?|(?:was\s+ist|"
    r"was\s+haben\s+wir)\s+heute\s+für\s+(?:ein|einen)\s+(?:tag|wochentag|datum)|"
    r"was\s+für\s+(?:ein|einen)\s+(?:tag|wochentag|datum)\s+(?:ist|haben\s+wir)(?:\s+heute)?|"
    r"(?:den|der)\s+wievielten?\s+(?:ist|haben\s+wir)(?:\s+heute)?|what\s+day\s+is\s+(?:it|today|"
    r"it\s+today)|what\s?(?:s|\s+is)\s+(?:the\s+date|today\s?s\s+date)(?:\s+today)?|"
    r"which\s+day\s+is\s+(?:it|today))$"
)
LARGE = re.compile(
    rf"^{_CAN}(?:(?:mach|mache)\s+(?:das|dieses)\s+fenster\s+(?:ganz\s+)?(?:gross|gro\u00df)|"
    rf"(?:das\s+)?fenster\s+maximieren|maximiere?\s+(?:das|dieses)\s+fenster|"
    rf"(?P<bloss>maximiere?\s+(?:das|es))|(?:maximi[sz]e|enlarge)\s+(?:the|this)\s+window|"
    rf"(?P<this>maximi[sz]e\s+(?:this|it)))$"
)
SMALL = re.compile(
    rf"^{_CAN}(?:(?:das\s+)?fenster\s+minimieren|minimiere?\s+(?:das|dieses)\s+fenster|"
    rf"(?P<bloss>minimiere?\s+(?:das|es))|minimi[sz]e\s+(?:the|this)\s+window|"
    rf"(?P<this>minimi[sz]e\s+(?:this|it)))$"
)
GO_TO = (
    re.compile(
        r"^(?:geh|gehe|wechsle?|wechsel|spring|switch|go|change|jump)\s+(?:(?:wieder|zurück|back|"
        r"over)\s+)*(?:zu|zum|zur|in|auf|to)\s+(?:(?:dem|the|my|"
        r"meinem)\s+)?(?P<name>.+?)(?:\s+(?:fenster|window))?$"
    ),
    re.compile(
        r"^(?:hole?|bring)\s+(?:mir\s+)?(?:(?:das|den|the)\s+)?(?P<name>.+?)(?:\s+(?:fenster|"
        r"window))?\s+(?:nach\s+vorne?|in\s+den\s+vordergrund|to\s+the\s+(?:front|foreground))$"
    ),
)


# "Lauter" while Morph is explaining: that does not break off the explanation
ALONGSIDE = frozenset({"laut", "ton", "uhr", "tag"})


def command_in(
    said: str, knows_target: Callable[[str], object] = lambda name: False
) -> tuple[str, ...] | None:
    """said: understanding.norm(text) without filler words.

    (kind, value) or None. The third place "bloss": said like this, it could also mean the board.
    """
    for pattern in SCROLL:
        if match := pattern.match(said):
            return (
                "rollen",
                "runter" if match["runter"] else "rauf",
                "wenig" if match["wenig"] else "viel" if match["viel"] else "",
            )
    # "Ganz runter" alone can also mean the sound
    if (match := TO_THE_END.match(said)) and (
        match["verb"] or match["seite"] or match["ende"] or said.startswith(("ganz nach", "to the"))
    ):
        return (
            "ganz",
            "runter" if match["runter"] else "rauf",
            ""
            if match["seite"]
            or match["ende"]
            or (match["verb"] or "").startswith(("scroll", "roll"))
            else "bloss",
        )
    for kind, pattern in TAB:
        if pattern.match(said):
            return "tab", kind
    for pattern in LOUD:
        if match := pattern.match(said):
            return "laut", "lauter" if any(match.groupdict().values()) else "leiser"
    if match := SOUND.match(said):
        return "ton", "aus" if match["aus"] or match["stumm"] or match["mute"] or match[
            "off"
        ] == "off" else "an"
    for kind, pattern in MUSIC:
        if pattern.match(said):
            return "musik", kind
    if CLOCK.match(said) or DAY.match(said):
        return ("uhr",) if CLOCK.match(said) else ("tag",)
    for pattern, kind in ((LARGE, "maximiert"), (SMALL, "minimiert")):
        if match := pattern.match(said):
            return "fenster", kind, "bloss" if match["bloss"] or match["this"] else ""
    for pattern in GO_TO:
        if (
            (match := pattern.match(said))
            and match["name"] not in PLACES
            and not re.search(r"\b(?:und|and)\b", match["name"])
            and knows_target(match["name"])
        ):
            return "zu", match["name"]
    return phone_calls.command(said)


def applies(morph: Any, command: Any, text: str, direct: bool) -> Any:
    """From the main program when the sentence is there.

    Otherwise it is an ordinary sentence: while Morph is working (Claude gets it as a call), as the
    answer to its question, if in mode "immer" the television can have said it too, or if the board
    could be meant.
    """
    if (
        command.kind == "frei"
        and direct
        and not morph.is_busy()
        and (_bring_back(morph, text) or _last_step(morph, text))
    ):
        return type(command)("sofort", text, ("rueckgaengig",))
    if command.kind != "sofort":
        return command
    # also as long as its question can still be heard
    is_asking = morph.everyday.expects_answer() or getattr(
        morph.everyday, "_question_coming", False
    )
    if (
        not direct
        or is_asking
        or morph.is_busy()
        and not (command.parts[0] in ALONGSIDE and morph.is_only_talking())
        or (
            command.parts[-1] == "bloss"
            and (morph.tools.board_is_there() or morph.tools.has_model())
        )
    ):
        return type(command)("frei", text)
    return command


def _bring_back(morph: Any, text: str) -> bool:
    """ "Mach das rückgängig", and the last thing was a tidying up by Morph (files.py): that needs
    no Claude. If the user perhaps means something else, Claude has a look.
    """
    from .understanding import without_wake_word

    files = getattr(getattr(morph, "tools", None), "files", None)
    return (
        files is not None
        and not (
            morph.everyday.expects_answer() or getattr(morph.everyday, "_question_coming", False)
        )
        and files.means_undo(without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text)
    )


def _last_step(morph: Any, text: str) -> bool:
    """The same for everything else Morph has just done: a drawing, a text, a window
    (building_together.py).
    """
    from .understanding import without_wake_word

    tools = getattr(morph, "tools", None)
    exchange = None if tools is None else tools.features.building_together
    return (
        exchange is not None
        and not (
            morph.everyday.expects_answer()
            and not exchange.afterwards
            or getattr(morph.everyday, "_question_coming", False)
        )
        and exchange.steps.can_undo_directly(
            without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
        )
    )


def _undo(morph: Any) -> bool:
    exchange = morph.tools.features.building_together
    if (
        exchange is not None
        and exchange.steps.taken
        and exchange.steps.taken[-1].kind not in ("datei", "fest")
    ):
        what = exchange.steps.taken[-1].what
        morph.tools.raise_if_interrupted()
        try:
            exchange.steps.undo()
        finally:
            morph.tools.hands.release()
        morph._only_show(T("austausch.zurueck", was=what))
        return True
    _handle(morph, "dateien", {"zurueck": True}, box=False)
    morph.reply(morph.tools.files.closing_sentence())
    return True


def do(morph: Any, command: Any) -> bool:
    """False: here it does not work for sure, then Claude is to do it."""
    from ..tools.errors import Stopped, WrongInput

    kind, *values = command.parts
    if kind in ("uhr", "tag"):
        now = dt.datetime.now()
        morph.reply(
            T("sofort.uhr", uhr=f"{now:%H:%M}")
            if kind == "uhr"
            else T(
                "sofort.tag",
                tag=T("kontingent.tage").split("|")[now.weekday()],
                nr=now.day,
                monat=T("sofort.monate").split("|")[now.month - 1],
                jahr=now.year,
            )
        )
        return True
    try:
        morph._own_window_away()
        if morph.stop.is_set():
            return True
        actions: dict[str, Callable[..., bool]] = {
            "rollen": _scroll,
            "ganz": _to_the_end,
            "tab": _tab,
            "laut": _louder,
            "ton": _sound,
            "musik": _music,
            "fenster": _window,
            "zu": _go_to,
            "rueckgaengig": _undo,
        }
        ok = (
            phone_calls.at_once(morph, kind, *values)
            if kind in ("anruf", "auflegen", "mikro")
            else actions[kind](morph, *values)
        )
    except Stopped:
        morph._only_show(T("blase.gestoppt"))
        return True
    except (WrongInput, OSError) as error:
        morph.log.write("fehler", name="sofort", grund=for_the_log(error)[:200])
        return False
    morph.log.write("sofort", art=kind, ok=ok)
    return ok


def _handle(morph: Any, name: str, data: dict, box: bool = True) -> None:
    tools = morph.tools
    tools.raise_if_interrupted()
    try:
        tools.run_tool(name, data, box)
    finally:
        tools.hands.release()


def _press(morph: Any, key: str, show: str, times: int = 1) -> bool:
    target = morph.hands.target_in_focus()
    if target.process not in OWN_PROGRAMS and why_blocked(
        target.process, target.title, morph.config.rules
    ):
        morph._only_show(T("fenster_gesperrt"))  # Claude would not be allowed to either
        return True
    if check("key", {"text": key, "repeat": times}, target, morph.config.rules).kind != ALLOWED:
        return False
    _handle(morph, "key", {"text": key, "repeat": times})
    morph._only_show(show)
    return True


def _scroll(morph: Any, direction: str, amount: str = "") -> bool:
    x, y = morph.hands.cursor()
    down, data = (
        direction == "runter",
        {
            "scroll_direction": "down" if direction == "runter" else "up",
            "scroll_amount": NOTCHES[amount],
        },
    )
    under_mouse = morph.hands.target_at(x, y)
    if (
        under_mouse.process not in ("dirigent", "", *OWN_PROGRAMS)
        and check("scroll", data, under_mouse, morph.config.rules).kind == ALLOWED
    ):
        _handle(morph, "scroll", data)
        morph._only_show(T("sofort.runter" if down else "sofort.rauf"))
        return True
    # the mouse is on the figure or on a blocked window: then the one in front
    return _press(
        morph, "pagedown" if down else "pageup", T("sofort.runter" if down else "sofort.rauf")
    )


def _to_the_end(morph: Any, direction: str, _mere: str = "") -> bool:
    return _press(
        morph,
        "ctrl+end" if direction == "runter" else "ctrl+home",
        T("sofort.ganz_runter" if direction == "runter" else "sofort.ganz_rauf"),
    )


def _tab(morph: Any, what: str) -> bool:
    front = morph.hands.front_target()
    # in a PDF "Seite zurück" means the sheet before
    if (
        front.process.lower() not in morph.config.rules.browser
        or what == "zurueck"
        and ".pdf" in front.title.lower()
    ):
        return False
    return _press(morph, KEYS[what], T(f"sofort.tab.{what}"))


def _alongside(morph: Any, key: str, show: str, times: int = 1) -> bool | None:
    """Morph is explaining right now: the media keys go to Windows, never to a window, and nobody
    needs the hands for it. At the gate (toolbox.run_tool) the key press would wait until it has
    finished speaking.
    """
    if not morph.is_only_talking():
        return None
    morph.hands.key(key, times)
    morph.log.write("sofort", art="nebenher", taste=key)
    print(T("kon.fest", satz=show), flush=True)
    morph._fixed_line = True
    return True


def _louder(morph: Any, how: str) -> bool:
    return _alongside(
        morph, "volumeup" if how == "lauter" else "volumedown", T(f"sofort.{how}"), LOUDER_TIMES
    ) or _press(
        morph, "volumeup" if how == "lauter" else "volumedown", T(f"sofort.{how}"), LOUDER_TIMES
    )


def _sound(morph: Any, how: str) -> bool:
    last_way, when = getattr(morph, "_last_sound_key", ("", -1e9))
    if last_way == how and time.monotonic() - when < SOUND_AGAIN_S:
        morph._only_show(T(f"sofort.ton_{how}"))
        return True
    if not (
        _alongside(morph, "volumemute", T(f"sofort.ton_{how}"))
        or _press(morph, "volumemute", T(f"sofort.ton_{how}"))
    ):
        return False
    morph._last_sound_key = (how, time.monotonic())
    return True


def _music(morph: Any, what: str) -> bool:
    if what != "naechstes":
        kind, program = _hears(morph)
        is_playing = (
            kind in ("musik", "titel") or kind == "ton" and program in morph.config.rules.browser
        )
        # the key toggles: pause, if nothing is running, would start playing; in a call it would hit
        # Spotify
        if not (is_playing if what == "pause" else kind == "still"):
            return False
    return _press(
        morph, "medianext" if what == "naechstes" else "playpause", T(f"sofort.musik.{what}")
    )


def _hears(morph: Any) -> tuple[str, str]:
    """What can be heard right now (other_sounds.SoundWatch.since); ("unbekannt", "") if Windows
    does not tell.
    """
    listener = getattr(morph.approval_card, "listener", None)
    if listener is None:
        return "unbekannt", ""
    with listener.meanwhile():
        time.sleep(LISTEN_S / 2)
        since = time.monotonic()
        time.sleep(LISTEN_S)
        heard: tuple[str, str] = listener.since(since)
        return heard


def _window(morph: Any, place: str, _mere: str = "") -> bool:
    front = morph.hands.front_target()
    window = (
        morph.hands.find_window(front.title)
        if front.title.strip() and front.process not in OWN_PROGRAMS
        else None
    )
    if window is None or (window.title, window.process.lower()) != (
        front.title,
        front.process.lower(),
    ):
        return False
    _handle(morph, "fenster", {"titel": window.title, "platz": place}, box=False)
    morph._only_show(T("sofort.gross" if place == "maximiert" else "sofort.klein"))
    return True


def _go_to(morph: Any, name: str) -> bool:
    names = morph.tools._names_of(name)
    windows = [window for window in morph.hands.all_windows() if _is_program(window, names)]
    open_windows = [
        window
        for window in windows
        if not why_blocked(window.process, window.title, morph.config.rules)
    ]
    # otherwise a new start would bring exactly the blocked one to the front
    if windows and not open_windows:
        morph._only_show(T("fenster_gesperrt"))
        return True
    for window in open_windows:  # the one furthest in front first
        if (
            window.title.strip()
            and morph.hands.find_window(window.title) is not None
            and _same_window(morph.hands.find_window(window.title), window)
        ):
            _handle(morph, "fenster", {"titel": window.title, "platz": "vorn"}, box=False)
            morph._only_show(T("sofort.vorn", name=program_name(name)))
            return True
    if open_windows or (target := morph.apps.find(name)) is None or target[0] != "app":
        return False
    from .understanding import Command

    opened: bool = morph._run_fixed(Command("oeffnen", name, (name,)))
    return opened


def _same_window(first: Any, second: Any) -> bool:
    return getattr(first, "hwnd", None) == getattr(second, "hwnd", None) and (
        first.title,
        first.process,
    ) == (second.title, second.process)


def _is_program(window: Any, names: set[str]) -> bool:
    """Recognised by the program, never by the content: "WordPress - Google Chrome" is not Word."""
    stem = window.process.lower().removesuffix(".exe").split(".")[0]  # "WhatsApp.Root.exe"
    # Edge writes an invisible character into its name
    ending = re.sub(
        r"[^\w ]", "", re.split(r"\s[-\u2013\u2014]\s", window.title.lower())[-1]
    ).strip()
    return window.title != "Program Manager" and any(
        word in (stem, stem.removeprefix("ms"), ending) for word in names
    )
