"""Clicking, dragging, scrolling, typing and pressing keys."""

from __future__ import annotations

import re
import time

from ..desktop import buttons
from ..language.user_request import is_search
from ..safety.gatekeeper import (
    ALLOWED,
    CHAT_APPS,
    CONTAINER_ROLES,
    MAIL_APPS,
    OPENS_START,
    START_FIELD,
    START_SEARCH,
    TAB_IN_TEXT,
    Target,
    check,
    field_id,
    find_word,
    goes_in_one_piece,
    has_payment_data,
    is_address_bar,
    is_chat_search,
    is_mail_body,
    is_protected,
    key_steps,
    matches_typed,
    why_blocked,
)
from ..safety.gatekeeper import only_searches as only_searches
from ..safety.routine_permission import field_content_after
from .errors import WrongInput
from .results import Answer, image_block
from .target_checks import _is_area
from .tool_kinds import KEYBOARD

# if a drag begins here, the mouse takes a thing along. Elsewhere it becomes a line, a selection or
# a slider
CARRIABLE = frozenset({"listitem", "treeitem", "dataitem", "tabitem", "titlebar", "image"})
# wait at most this long for the start menu after the Windows key; if it did not come, Enter asks
# until then
START_WAIT_S, START_COMES_S = 2.0, 5.0
# this long for the hit that fits the text; this long if Windows names none at all
HIT_WAIT_S, NO_HIT_S = 0.8, 0.2
# the model waits blindly for at most this long; warte_bis says what it is waiting for
WAIT_MAX_S = 1.5
TEXT_IS_THERE = (
    "OK. Der Text steht im Feld, ohne Umbruch am Ende, und ist nicht abgeschickt. "
    "Zum "
    "Abschicken Return als eigene Taste, am besten in derselben Antwort."
)


class MouseAndKeyboard:
    """Carries out the mouse and keyboard tools."""

    # -- screen toolset ---------------------------------------------------------------------------
    def _toolset(self, name: str, data: dict) -> Answer:
        hands = self.hands
        if name == "screenshot":
            return [image_block(self.new_image())], False
        if name == "zoom":
            if self.view is None:
                raise WrongInput("Zuerst ein Bild machen (screenshot)")
            from_x, from_y, to_x, to_y = data["region"]
            if to_x - from_x < 4 or to_y - from_y < 4:
                raise WrongInput("Bereich zu klein: region = [x0, y0, x1, y1]")
            return [image_block(self.eyes.cutout(self.view, (from_x, from_y, to_x, to_y)))], False
        if name == "wait":
            wanted = max(float(data["duration"]) if data.get("duration") is not None else 1.0, 0.0)
            duration = min(wanted, WAIT_MAX_S)
            self._wait(lambda: False, duration, interval=0.05)
            if wanted > WAIT_MAX_S:
                return (
                    f"OK, aber nur {WAIT_MAX_S:g} s gewartet (blind höchstens {WAIT_MAX_S:g} s). "
                    f"Worauf Sie warten, sagt "
                    "warte_bis: fenster, seite oder ruhig, mit neuem Bild, sobald es so weit ist."
                ), True
            return "OK", True
        if name == "cursor_position":
            x, y = hands.cursor()
            return "X={}, Y={}".format(*(self.view.to_image(x, y) if self.view else (x, y))), False

        if name in KEYBOARD:
            return self._keyboard(name, data)
        x, y = (
            self._point(data["coordinate"])
            if data.get("coordinate") is not None
            else hands.cursor()
        )
        if name == "mouse_move":
            hands.wait_until_key_is_up()

            def fetch() -> Target:
                return hands.target_at(x, y)

            # never over a blocked window
            self._take_mouse(self._gate("mouse_move", data, fetch, "Maus"), fetch)
            hands.move(x, y)
            # who has the mouse (web/zeiger.js); for clicks and drags, tippe and zug say it
            self.stage.send({"art": "zeiger", "x": x, "y": y})
            return "OK", True
        if name == "scroll":
            direction = data["scroll_direction"].lower()
            if direction not in ("up", "down", "left", "right"):
                raise WrongInput("scroll_direction: up, down, left oder right")
            hands.wait_until_key_is_up()

            def fetch() -> Target:
                return hands.target_at(x, y)

            self._take_mouse(self._gate("scroll", data, fetch, "Rollen"), fetch)
            hands.scroll(x, y, direction, int(min(max(data.get("scroll_amount") or 3, 1), 30)))
            self.stage.send({"art": "zeiger", "x": x, "y": y})
            self._work_target = (x, y)
            return "OK", True
        if name == "left_click_drag":
            from_x, from_y = self._point(data["start_coordinate"])
            hands.wait_until_key_is_up()
            drop = {**data, "ablage": hands.target_at(x, y)}
            drop["ordner"] = self._windows_says("folder_at", x, y)
            drop["ablage_eigen"] = self._harmless_is_free() and self._own_folder(
                from_x, from_y, x, y, drop["ablage"]
            )
            start = self._gate(name, drop, lambda: hands.target_at(from_x, from_y), "Ziehen")

            def fetch() -> Target:
                return hands.target_at(x, y)

            if carries := start.role in CARRIABLE:
                # Aurora has the thing in her hand already when it starts
                self.busy_sign.soon("traegt", ort=(from_x, from_y))
            target = self._gate(name, drop, fetch, "Ablegen")
            self._drew_line = all(
                _is_area(end) and end.process.lower() != "explorer.exe" for end in (start, target)
            )
            # otherwise she would fly to the aim first and would have to come back
            if not (carries and self.busy_sign.counts()):
                self._fly_figure(x, y)
            hands.wait_until_key_is_up()
            self._take_mouse(target, fetch)
            # a trace that runs along with the mouse
            self.stage.send(
                {
                    "art": "zug",
                    "x": from_x,
                    "y": from_y,
                    "x2": x,
                    "y2": y,
                    **({"traegt": True} if carries else {}),
                }
            )
            try:
                hands.drag(from_x, from_y, x, y)
            except BaseException:
                self.busy_sign.did_not_drag()
                raise
            self.busy_sign.carried()
            self._work_target = (from_x, from_y)
            return "OK", True
        return self._click(name, x, y, data.get("text") or "", data)

    def _click(self, name: str, x: int, y: int, keys: str, data: dict) -> Answer:
        self._fly_figure(x, y)
        # "Click more slowly": Morph points there first. Before the gatekeeper, so that it checks
        # what is really there at the click
        if self.options.click_pause_s > 0:
            self._wait(lambda: False, self.options.click_pause_s)
        self.hands.wait_until_key_is_up()
        last_field = self._last_field
        field_state = (
            "" if last_field is None else "geschuetzt" if is_protected(last_field) else "frei"
        )
        right_clicked, self._right_clicked_program = self._right_clicked_program, ""
        right_clicked_on, self._right_clicked_on = self._right_clicked_on, ""
        target = self._gate(
            name,
            {
                **data,
                **self._for_names(),
                "davor": self._typed_text,
                "letztes": last_field,
                "rechts_auf": right_clicked_on,
                "getippt_in": tuple(self.typed_into),
                "feld": field_state,
                "punkt": (x, y),
                "anruf_gewollt": self._call_wanted,
                "startet": lambda target: (
                    right_clicked
                    if target.role == "menuitem"
                    else self._hidden_program(target, (x, y))
                ),
            },
            lambda: buttons.stricter(
                self.hands.target_at(x, y), data.get("gemeint") or "", self.rules
            ),
            "Klick",
        )
        if name == "right_click" and target.process.lower() == "explorer.exe":
            # "Open" and "Paste" in the menu are for what was right-clicked just now
            self._right_clicked_program, self._right_clicked_on = (
                self._hidden_program(target, (x, y)),
                target.element,
            )
        x, y = self._new_spot or (x, y)
        self._take_mouse(
            target,
            lambda: buttons.stricter(
                self.hands.target_at(x, y), data.get("gemeint") or "", self.rules
            ),
        )
        self.hands.click(x, y, name, keys)
        # a wave where the click really was
        self.stage.send(
            {
                "art": "tippe",
                "x": x,
                "y": y,
                **({"wie": "doppel"} if name in ("double_click", "triple_click") else {}),
            }
        )
        self._arrow_field = None
        # this closes the Windows search, or the hit is clicked: next time it is empty
        if self._typed_text and self._typed_text[0] == START_FIELD != field_id(target):
            self._typed_text = None
        if target.role in ("edit", "combobox"):
            self._last_field = target
        # a menu leaves the focus in the field
        elif name != "right_click" and target.role not in ("menuitem", "listitem"):
            self._last_field = None
        if name == "left_click" and not keys:
            self.recipient_finder.clicked(target)
        self._searching_in = (
            target.process.lower()
            if name != "right_click" and self._is_chat_search_field(target)
            else self._searching_in
            if name == "right_click"
            else ""
        )
        self._work_target = (x, y)
        instead = (
            " (das liegt erst seit der Karte an dieser Stelle: im Bild nachsehen, ob es stimmt)"
            if self._instead
            else ""
        )
        return (
            f"OK: {target.role} '{target.element[:80]}'{instead}"
            if target.element
            else f"OK{instead}",
            True,
        )

    @staticmethod
    def _is_chat_search_field(target: Target) -> bool:
        """A search field in a chat or a mail program: Windows often no longer names it after the
        click, so Morph remembers it.
        """
        return (
            is_chat_search(target) or target.process.lower() in MAIL_APPS and only_searches(target)
        )

    def _types_into_search(self, target: Target) -> bool:
        """Does this text land in a search field?

        If something is in there already, Windows names the top hit as the focus instead of the
        field (Discord), and WhatsApp names the field only when it is clicked. Therefore it counts
        where the cursor surely was last; after a click, Enter, Tab or Escape in between it no
        longer holds.
        """
        process = target.process.lower()
        if (
            self._maybe_searching == process
            and process in CHAT_APPS
            and _is_area(target)
            and (inside := self._focus_inside()) is not None
        ):
            target = inside
        self._maybe_searching = ""
        if self._is_chat_search_field(target):
            self._searching_in = process
        elif self._searching_in != process or not (
            target.role in ("listitem", "dataitem", "treeitem")
            or target.role in CONTAINER_ROLES
            and not target.element.strip()
        ):
            self._searching_in = ""
        return self._searching_in == process

    def _keyboard(self, name: str, data: dict) -> Answer:
        hands, text = self.hands, data["text"]
        action = "Tippen" if name == "type" else "Taste"
        if name != "type":
            from ..desktop.windows import UnusableKeyError, parse_keys

            try:
                parse_keys(text)
            # a typing error in the name of a key is no matter of safety
            except UnusableKeyError as error:
                raise WrongInput(str(error)) from error
            self._check_window_switch(key_steps(text) or [])
        elif (
            "\t" in text
            and self._harmless_is_free()
            and not has_payment_data(text.replace("\t", " "))
            and not (
                # field by field, each one checked by itself, instead of one card for everything
                TAB_IN_TEXT.search(text)
                and goes_in_one_piece(text, hands.target_in_focus(), self.rules)
            )
        ):
            pieces, answer = text.split("\t"), "OK"
            for i, piece in enumerate(pieces):
                self.raise_if_interrupted()
                if i:
                    # waits for the next field: otherwise the gatekeeper would still check the old
                    # one while the text goes into the new one already
                    self._keyboard("key", {"text": "Tab"})
                    if self._last_field is None and any(pieces[i:]):
                        raise WrongInput(
                            f"Nach Tab sagt Windows nicht, welches Feld den Fokus hat, darum ist "
                            f"ab «{' '.join(pieces[i:]).strip()[:40]}» nichts mehr getippt. Neu "
                            "ansehen, das Feld anklicken und den Rest dort tippen, Feld für Feld.",
                            "Nach Tab sagt Windows nicht, welches Feld den Fokus hat",
                        )
                if piece and self._keyboard("type", {"text": piece})[0] != "OK":
                    answer = TEXT_IS_THERE
            return answer, True
        elif (
            text.strip()
            and text.rstrip("\r\n") != text
            and (
                is_address_bar(focus := hands.target_in_focus(), self.rules)
                or focus.process.lower() in START_SEARCH
            )
        ):
            # Address and Enter in one call: type first, then Enter by itself. So the gatekeeper
            # checks the whole address that is really there (also completed by the browser) instead
            # of only the typed piece. In the Windows search it is only known after typing what
            # Enter starts.
            self._keyboard("type", {"text": text.rstrip("\r\n")})
            time.sleep(self.address_pause_s)
            return self._keyboard("key", {"text": "Return"})
        hands.wait_until_key_is_up()
        in_field, draft = self._surely_in_field, self._draft
        checked = {
            **data,
            "getippt_in": tuple(self.typed_into),
            "davor": self._typed_text,
            "pfeil_feld": self._arrow_field,
            "adresse_frei": self._address_allowed,
            "rein": in_field,
            "entwurf": draft,
            "am_stueck": name == "type",
            "gesucht": is_search(self.said[-1] if self.said else "", self._written),
            "startsuche": self._start_search,
            "installiert": getattr(hands, "installed_target", None),
            "start_kommt": self.clock() - self._start_since < START_COMES_S,
            "anruf_gewollt": self._call_wanted,
        }
        checked |= {"startet": self._hidden_program, **self._for_names()}
        target = self._gate(name, checked, hands.target_in_focus, action, text)
        # from the first key press: if the user reaches for the mouse, it stops at once, also
        # without a click before
        self._take_mouse(target, hands.target_in_focus, typing=True)
        process = target.process.lower()
        self._remember_started(name, text, target)
        in_one_piece = name == "type" and goes_in_one_piece(text, target, self.rules)
        self._wrote = False
        remember, searching = (
            False,
            name == "type"
            and (
                self._types_into_search(target) or process in START_SEARCH or only_searches(target)
            ),
        )
        if (
            name == "type"
            and not searching
            and (
                in_one_piece
                or process in self.rules.enter_sendet
                or (
                    process in self.rules.browser
                    and not find_word(target.element, self.rules.enter_harmlos)
                )
            )
        ):
            # afterwards a click into the unknown asks there: it might send
            self.typed_into.add(process)
            remember = True
        if name == "type":
            verdict = check(name, checked, target, self.rules).kind
            # Enter could send here: line breaks are pasted, the one at the end is dropped
            if in_one_piece:
                text = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
            # Enter without a card because it is harmless in this program
            enter_allowed = (
                not in_one_piece and verdict == ALLOWED and re.search(r"[\r\n]", text) is not None
            )
            # allowed without a card, but only there
            paragraphs = re.search(r"[\r\n]", text) is not None and is_mail_body(target, self.rules)

            # if the focus jumps to another field in the middle of the text, stop at once
            def check_focus() -> Target:
                self.raise_if_interrupted()
                start = time.monotonic()
                now = hands.target_in_focus()
                self.times["fokus_s"] += time.monotonic() - start
                if now.password or why_blocked(now.process, now.title, self.rules):
                    raise WrongInput(
                        "Fokus ist in ein Passwortfeld oder gesperrtes Fenster gesprungen, Tippen "
                        "abgebrochen"
                    )
                if paragraphs and now.readable and not is_mail_body(now, self.rules):
                    raise WrongInput(
                        "Der Fokus ist mitten im Text der Mail in ein anderes Feld gesprungen, "
                        "Tippen abgebrochen. Neu ansehen."
                    )
                if (
                    enter_allowed
                    and now.process.lower() != process
                    and check("type", {"text": "\n"}, now, self.rules).kind != ALLOWED
                ):
                    raise WrongInput(
                        "Mitten im Text ist ein anderes Programm nach vorn gekommen, in dem Enter "
                        "etwas abschicken könnte, Tippen abgebrochen. Neu ansehen."
                    )
                return now

            start = time.monotonic()
            try:
                self._write_text(text, target, check_focus, verdict, in_one_piece)
            finally:
                self.times["tippen_s"] += time.monotonic() - start
                if remember:
                    start = time.monotonic()
                    self._remember_trace(target, text)
                    self.times["fokus_s"] += time.monotonic() - start
                self._remember_text(target, text, in_one_piece)
                # if an Enter in the middle of the text has sent it already, only what came after it
                # is still there
                if not searching:
                    self._remember_written(
                        target,
                        text
                        if in_one_piece or verdict == ALLOWED
                        else re.split(r"[\r\n]", text)[-1],
                        self._wrote,
                    )
            if in_one_piece or not re.search(r"[\r\n\t]", text):
                ids = field_id(target)
                self._draft = (ids, (draft[1] if draft and draft[0] == ids else "") + text)
        elif name == "key":
            hands.key(text, int(min(max(data.get("repeat") or 1, 1), 50)))
            self._remember_keys(target, text, data)
            self._wait_for_start_menu(text)
        else:
            hands.hold(
                text, min(max(float(data["duration"]), 0.05), 5.0), self.raise_if_interrupted
            )
            self._remember_keys(target, text, data)
            self._wait_for_start_menu(text)
        self.recipient_finder.keyed(target, name, text)
        self._surely_in_field = field_content_after(
            name, text, data.get("repeat") or 1, target, in_field
        )
        self._work_target = "vorn"  # the keyboard works in the front window
        return TEXT_IS_THERE if in_one_piece else "OK", True

    def _wait_for_start_menu(self, text: str) -> None:
        """After the Windows key: wait until the start menu or the search is in front.

        Otherwise the next text would still go into the window before it, and the wrong thing would
        have been checked. If it does not come, Enter asks for a while (START_COMES_S).
        """
        if (key_steps(text) or [frozenset()])[-1] not in OPENS_START:
            return
        self._typed_text = None  # the search field is empty now
        self._start_since = self.clock()
        if self._wait(
            lambda: self.hands.front_target().process.lower() in START_SEARCH,
            START_WAIT_S,
            interval=0.03,
        ):
            self._start_since = -1e9

    def _start_search(self, content: str) -> tuple[str | None, str | None]:
        """For the gatekeeper, before Enter in the Windows search: what is in the field and what is
        at the top.

        As far as Windows says. The hits lag behind the typing: Morph waits briefly until the top
        one fits the text; if it does not fit, it is probably still the one from before and does not
        count.
        """
        ask, found = getattr(self.hands, "read_start_menu", None), [None, None]
        if ask is None:
            return None, None
        end_without = self.clock() + NO_HIT_S

        def is_there() -> bool:
            try:
                found[:] = ask() or (None, None)
            except Exception as error:  # noqa: BLE001 - then only what Morph typed itself counts
                self.log.write("fehler", name="startsuche", grund=repr(error)[:200])
                found[:] = None, None
                return True
            return (
                found[1] is not None
                and matches_typed(found[0] if found[0] is not None else content, found[1])
                or found[1] is None
                and self.clock() >= end_without
            )

        fits = self._wait(is_there, HIT_WAIT_S, interval=0.05)
        self.log.write(
            "startsuche", feld=found[0] is not None, treffer=found[1] is not None, passt=fits
        )
        return found[0], found[1] if fits else None
