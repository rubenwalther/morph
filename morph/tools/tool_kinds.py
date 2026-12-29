"""Which tools act, which only look, and which of them some modes allow."""

from __future__ import annotations

from ..safety.gatekeeper import CLICKS

WITH_POINT = CLICKS - {"klick_element"} | {"mouse_move", "scroll"}
KEYBOARD = {"type", "key", "hold_key"}
# these use mouse or keyboard: if the user is moving the mouse, they wait until it rests
WITH_HANDS = WITH_POINT | CLICKS | KEYBOARD
# If another one of these follows in the same reply, the screenshot comes only with that one. Tools
# that draw or point need the fresh image to find room. Morph still waits for the screen to settle
# every time: at the next step the gatekeeper must see what the last one opened or what the browser
# completed.
IMAGE_LATER = WITH_HANDS | {"screenshot", "bildschirm", "warte_bis", "wait", "folge"}
# afterwards another window is in front, on purpose, and these three check it themselves
CHANGES_WINDOW = {"oeffne", "webseite", "fenster"}
NO_SETTLING = {"wait"}  # has waited itself; the image comes without waiting again
# these deliver a fresh image themselves, so no other one follows
GIVES_IMAGE = {"screenshot", "bildschirm", "zoom", "warte_bis"}
# does not belong into a routine
NOT_IN_ROUTINES = frozenset(
    {
        "anleitung",
        "nachlesen",
        "papier",
        "zeichne",
        "erklaere",
        "tafel",
        "fuehre",
        "zeige",
        "wische",
        "merkzettel",
        "stand",
        "ordner",
        "ablauf",
        "vorlesen",
        "freigabe",
        "mouse_move",
        "folge",
        "gespraech",
        "anruf",
        "zuschauen",
        "addon",
        "reflex",
        "vorschlag",
    }
)
# While guiding, the user acts: Morph looks and points but never clicks, for the whole task
# (guide.py)
WHILE_GUIDING = frozenset(
    {
        "screenshot",
        "zoom",
        "wait",
        "cursor_position",
        "warte_bis",
        "fenster_liste",
        "elemente",
        "bildschirm",
        "markierung",
        "fuehre",
        "zeige",
        "zeichne",
        "erklaere",
        "tafel",
        "wische",
        "vorlesen",
        "merkzettel",
        "stand",
        "ordner",
        "anleitung",
        "dokument",
        "nachlesen",
        "papier",
        "maus",
        "zuschauen",
        "vorschlag",
    }
)
# while the user teaches a routine, Morph only looks: the recording contains texts of others
WHILE_LEARNING = WHILE_GUIDING - {"fuehre", "nachlesen", "zuschauen", "vorschlag"} | {"ablauf"}
# before the yes, a routine is only talked through
WHILE_PLANNING = frozenset(
    {
        "screenshot",
        "zoom",
        "wait",
        "cursor_position",
        "warte_bis",
        "fenster_liste",
        "elemente",
        "markierung",
        "ordner",
        "anleitung",
        "ablauf",
        "dokument",
    }
)
# For the measure "from the end of the sentence to the first action": these tools do nothing that
# can be seen or heard on the screen. Everything else (click, typing, oeffne, zeichne, card,
# vorlesen ...) counts as the first action from its beginning, also if it fails afterwards, for
# example at the gatekeeper: that can be seen as well.
WITHOUT_EFFECT = frozenset(
    {
        "screenshot",
        "zoom",
        "cursor_position",
        "wait",
        "warte_bis",
        "fenster_liste",
        "elemente",
        "markierung",
        "bildschirm",
        "einstellung",
        "anleitung",
        "dokument",
        "nachlesen",
        "papier",
        "vorschlag",
        "maus",
        "noch_aus",
    }
)
# only looked or looked something up: no tick is shown afterwards
NOTHING_DONE = WITHOUT_EFFECT - {"einstellung", "maus"} | {"stand"}
# does not change the result either: this is how Morph checks whether everything is right
ONLY_LOOKED = NOTHING_DONE | {"scroll", "mouse_move", "maus"}
# here the program knows whether it worked (Toolbox.steht): with fertig: true no extra round is
# needed just for an OK
SELF_CHECKED = frozenset({"oeffne", "webseite", "fenster", "addon", "warte_bis"})
# Before `warte_bis` the same reply may also click and type: that another window or page is there
# than before the first step proves that it worked
FINE_BEFORE = frozenset({"left_click", "double_click", "klick_element", "type", "key", "wait"})


def closes_safely(names: list[str]) -> bool:
    """May a reply end without another round?

    Its last call carries fertig: true and all its calls went well. For both ways (api_brain.py,
    subscription_brain.Reply.closing_sentence).
    """
    return bool(names) and all(
        name in SELF_CHECKED or name in FINE_BEFORE and names[-1] == "warte_bis" for name in names
    )
