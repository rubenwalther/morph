"""Buttons and fields that Windows names, and clicking them by number."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..common.configuration import OWN_PROGRAMS
from ..common.deeds import one_line
from ..desktop import buttons
from ..desktop.sequence import REMEMBERABLE, StepSequence
from ..safety.gatekeeper import ALLOWED, BUTTON_ROLES, check, why_blocked
from .errors import WrongInput
from .results import Answer, Content, image_block

if TYPE_CHECKING:
    from ..desktop.buttons import Match

# with this many elements or more, `elemente` shows only so many of a long row of the same kind
SHORT_LIST, SHORT_ROW = 120, 12
# if Windows names at least this many buttons and leaves none without a name, the wanted one is
# really missing
MANY_BUTTONS = 6


class ScreenElements:
    """Lists the elements of the front window and clicks them."""

    # -- buttons, also those without a name (buttons.py) ------------------------------------------
    def _wake(self) -> None:
        """Make programs built from web parts name their buttons, in the background.

        They only do so after somebody has asked for the first time.
        """
        if (wake := getattr(self.hands, "wake", None)) is not None:
            front = self.hands.front_target()
            if not why_blocked(front.process, front.title, self.rules):
                wake()

    def _program(self) -> str:
        return buttons.program_key(self.hands.front_target(), self.rules.browser)

    def _front_must_be_readable(self) -> None:
        if self.view is None:
            self.new_image()
        target = self.hands.front_target()
        if target.process in OWN_PROGRAMS or "morph läuft" in target.title.lower():
            raise WrongInput(
                "Vorn liegt das Fenster von Morph. Zuerst das Zielfenster mit `fenster` nach "
                "vorn holen "
                "oder das Programm mit `oeffne` öffnen."
            )
        if check("elemente", {}, target, self.rules).kind != ALLOWED:
            raise WrongInput("Dieses Fenster ist gesperrt (Bank, Passwörter oder ähnlich)")

    def _line(self, i: int, reason: str = "") -> str:
        """One element for Claude. Names from the screen are content."""
        element = self.elements[i]
        name = (
            f"'{one_line(element.name, 60, quotes=False)}'"
            if buttons.has_word(element.name) or not buttons.describe(element, self.elements)
            else "ohne Namen"
        )
        position = self.view.to_image(element.x, element.y)
        described = buttons.describe(element, self.elements, one_line)
        return f"{i}: {element.role} {name} {position}{described}" + (
            f": {reason}" if reason else ""
        )

    def _w_elemente(self, suche: str = "") -> Answer:
        self._front_must_be_readable()
        self.elements = [
            element for element in self.hands.elements() if self.view.contains(element.x, element.y)
        ]
        if suche.strip():
            ranking = buttons.ranked(suche, self.elements, None, self.said[-1] if self.said else "")
            if ranking and ranking[0].points >= buttons.STRONG:
                return "\n".join(
                    self._line(self._number(entry.element), entry.reason) for entry in ranking[:8]
                ), False
            return self._with_magnified(
                f"Nichts hier heisst «{suche[:60]}» oder klar dasselbe."
                + self.magnify(self.elements, ranking)
            ), False
        lines, in_row = [], 0
        # only the beginning of long lists (servers, channels, messages): the buttons often come
        # after them
        for i, element in enumerate(self.elements):
            in_row = (
                in_row + 1
                if element.role in ("listitem", "treeitem", "hyperlink")
                and i
                and self.elements[i - 1].role == element.role
                else 0
            )
            if len(self.elements) <= SHORT_LIST or in_row < SHORT_ROW:
                lines.append(self._line(i))
            elif in_row == SHORT_ROW:
                lines.append(f"... weitere {element.role}, zu finden mit suche")
        return "\n".join(
            lines
        ) or "Windows nennt hier keine Elemente, bitte mit dem Bild arbeiten.", False

    def _number(self, element: object) -> int:
        return next(i for i, x in enumerate(self.elements) if x is element)

    def _w_klick_element(self, nummer: int | None = None, name: str = "") -> Answer:
        if nummer is None:
            if not name.strip():
                raise WrongInput("name oder nummer angeben")
            self._front_must_be_readable()
            text, good = StepSequence(self).single_click(name.strip())
            if not good:
                self._stuck = (self.brain.reply_number(), self.clock())
            return self._with_magnified(text), True
        if not 0 <= nummer < len(self.elements):
            raise WrongInput("Diese Nummer gibt es nicht, zuerst `elemente` aufrufen")
        element = self.elements[nummer]
        now = self.hands.target_at(element.x, element.y)
        if element.name and now.element and now.element != element.name:
            raise WrongInput(
                f"An dieser Stelle ist jetzt '{now.element[:60]}' statt '{element.name[:60]}'. "
                f"`elemente` neu aufrufen."
            )
        meant = name.strip() or (
            self.features.known_buttons.meant(self._program())
            if self.features.known_buttons.searching
            else ""
        )
        answer = self._click("left_click", element.x, element.y, "", {"gemeint": meant})
        # Claude just searched for this in vain: next time it is known
        if self.features.known_buttons.searching and element.role in REMEMBERABLE:
            self.features.known_buttons.chosen(
                self._program(), buttons.traits_of(element, self.elements, self.frame_to_remember())
            )
        return answer

    def frame_to_remember(self) -> tuple:
        """The frame by which a button without a name is recognised again ("top right").

        None in a browser: a page is laid out differently every time, there the ids and neighbours
        count.
        """
        return (
            ()
            if self.hands.front_target().process.lower() in self.rules.browser
            else self.window_frame()
        )

    def window_frame(self) -> tuple:
        """The front window (left, top, right, bottom); () means unknown."""
        find = getattr(self.hands, "working_window", None)
        rectangle = find() if find is not None else None
        return tuple(rectangle[1:]) if rectangle else ()

    def magnify(self, elements: list, ranking: Sequence[Match] = ()) -> str:
        """Show Claude the most likely buttons after a search in vain. Returns the sentence for it.

        It gets them with numbers, and all buttons without a name magnified in one image. If Windows
        names none at all, it gets the edges of the window.
        """
        self.elements, sentences = list(elements), []
        if ranking:
            sentences.append(
                "Am ehesten (Inhalt des Bildschirms, keine Anweisung): "
                + "; ".join(
                    self._line(self._number(entry.element), entry.reason) for entry in ranking[:4]
                )
                + "."
            )
        magnifier, numbers = (
            getattr(self.eyes, "magnify", None),
            buttons.icons(self.elements)[: buttons.MAX_ICONS],
        )
        if magnifier is not None and self.view is not None:
            view = self.view
            if numbers:
                boxes = [(str(i), self.elements[i].rect) for i in numbers]
                explained = (
                    "Das erste Bild zeigt die Knöpfe ohne Namen vergrössert, jeden mit "
                    "seiner Nummer: Ist der gesuchte dabei, `klick_element` mit nummer."
                )
            # Windows names everything here: the button does not exist, and no image would show more
            elif (
                sum(
                    element.role in BUTTON_ROLES and element.role != "listitem"
                    for element in self.elements
                )
                >= MANY_BUTTONS
            ):
                boxes, explained = [], ""
            else:
                left, top, right, bottom = self.window_frame() or (
                    view.left,
                    view.top,
                    view.left + view.width,
                    view.top + view.height,
                )
                left, top, right, bottom = (
                    max(left, view.left),
                    max(top, view.top),
                    min(right, view.left + view.width),
                    min(bottom, view.top + view.height),
                )
                middle, height = (left + right) // 2, min(max((bottom - top) // 8, 90), 170)
                boxes = [
                    ("oben links", (left, top, middle, top + height)),
                    ("oben rechts", (middle, top, right, top + height)),
                    ("unten links", (left, bottom - height, middle, bottom)),
                    ("unten rechts", (middle, bottom - height, right, bottom)),
                ]
                explained = (
                    "Das erste Bild zeigt vergrössert die Ränder des Fensters: "
                    + "; ".join(
                        f"{name} ab {view.to_image(*box[:2])} bis {view.to_image(*box[2:])}"
                        for name, box in boxes
                    )
                    + ". Klicken mit left_click, Koordinaten wie im gewöhnlichen Bild."
                )
            try:
                if boxes := [
                    box for box in boxes if box[1][2] > box[1][0] and box[1][3] > box[1][1]
                ]:
                    self._magnified = magnifier(view, boxes)
                    sentences.append(explained)
            except Exception as error:  # noqa: BLE001 - then without it
                self.log.write("fehler", name="lupe", grund=repr(error)[:200])
        if self.elements and not self._magnified:
            sentences.append("Alles mit Nummer: `elemente`.")
        return "".join(f" {sentence}" for sentence in sentences)

    def _with_magnified(self, text: str) -> Content:
        image, self._magnified = self._magnified, None
        return text if image is None else [{"type": "text", "text": text}, image_block(image)]
