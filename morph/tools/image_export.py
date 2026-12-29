"""A picture together with the drawings on it: looking at it, copying it, inserting it."""

from __future__ import annotations

import time

from ..desktop.screens import on_the_board
from ..safety.gatekeeper import find_word
from .board_shapes import name_of
from .errors import WrongInput
from .results import Answer, image_block

# Speed, measured on the PC: `wait` 3 s twice on YouTube, `oeffne` for the calculator up to the
# limit of 6 s
# a picture of the board waits this long until everything that is still being drawn is there
DRAWING_MAX_S = 8.0


class ImageExport:
    """Takes pictures that include the drawings and puts them on the clipboard."""

    def _w_bild_einfuegen(
        self, svg: str, breite: float | None = None, hoehe: float | None = None
    ) -> Answer:
        """Check and render first, gatekeeper and clipboard afterwards: a blocked target leaves the
        clipboard alone.
        """
        from ..desktop.images import SvgError, check_svg

        try:
            check_svg(svg)
            # a process of its own, OSError if it does not work
            dib, (width, height) = self.hands.render_image(svg, breite, hoehe)
        except SvgError as error:
            raise WrongInput(f"SVG abgelehnt: {error}") from None
        return self._insert_image(dib, width, height)

    def _insert_image(
        self, dib: bytes, width: int, height: int, shows_screen: bool = False
    ) -> tuple[str, bool]:
        """Paste a finished picture into the front window with Ctrl+V and restore the clipboard
        afterwards.

        shows_screen: the picture shows the screen and not only Morph's own drawings. Then Morph
        asks first in browsers and chats, unless the task came with the talk key.
        """
        self._raise_if_stopped()
        # only now: rendering takes a while, and the user may move the mouse meanwhile
        self._wait_for_mouse()
        from ..common.texts import T

        content = (
            T("aktion.schirmbild_inhalt", b=width, h=height)
            if shows_screen
            else T("aktion.bild_inhalt", b=width, h=height)
        )
        target = self._gate(
            "key",
            {"text": "ctrl+v", "schirmbild": shows_screen and not self.card_policy.with_talk_key()},
            self.hands.target_in_focus,
            "Bild einfügen",
            content,
        )
        self._take_mouse(target, self.hands.target_in_focus, typing=True)
        # remember what the user had on the clipboard; that does not work with images and files,
        # then this picture stays on it afterwards
        try:
            old = (
                self._remember_clipboard()
                if hasattr(self.hands, "read_clipboard")
                else ("anderes", None)
            )
        except OSError:
            old = ("anderes", None)
        number = self.hands.put_image_on_clipboard(dib)
        # if it stays there, the same rule still holds later
        self._screen_cutout = (number,) if shows_screen else None
        self.hands.key("ctrl+v", 1)
        if old[0] in ("text", "leer", "reich"):
            self._restore_clipboard_later(number, self.image_restore_s)
        elif not self._clipboard_pending:
            self._clipboard_before = None
        self._work_target = "vorn"
        process = target.process.lower()
        if process in self.rules.enter_sendet or (
            process in self.rules.browser
            and not find_word(target.element, self.rules.enter_harmlos)
        ):
            # an inserted picture in a chat is like typed text: a click into the unknown might send
            # it
            self.typed_into.add(process)
            self._remember_trace(target, "", pasted=True)
        return (
            f"OK: Bild {width} x {height} eingefügt in {target.process or 'das vordere Fenster'}. "
            f"Im neuen Bild prüfen, ob es da ist.",
            True,
        )

    # -- a picture with its drawings: look at it, copy it, insert it (video_mode.py, eyes.py) ----
    @on_the_board
    def _which(self, what: str, name: str = "") -> list[str]:
        """Which drawings belong in the picture.

        Those with this name, the model, or everything that is here. Without marks: they point at a
        window.
        """
        with self._board_lock:
            standing = [shape["nr"] for _, _, shape in self._standing() if shape.get("nr")]
            if what == "modell":
                meant = [self.drawings[i][2].get("nr")] if (i := self._model()) is not None else []
            else:
                meant = [shape.get("nr") for shape in self._named(name)] if name else standing
            return [number for number in standing if number in meant]

    def has_drawing(self, what: str) -> bool:
        return bool(self._which(what))

    def _with_stage(
        self, numbers: list[str] | None, area: tuple | None = None, looking: bool = False
    ) -> tuple[bytes, tuple[int, int], bool]:
        """Let the drawing be finished first, then take the picture."""
        ask = getattr(self.stage, "ask", None)
        if ask is not None and self.stage.is_alive():
            self._wait(
                lambda: (ask({"art": "fertig"}, 0.4) or {}).get("ok") is True,
                DRAWING_MAX_S,
                interval=0.02,
            )
        self.raise_if_interrupted()
        start = time.monotonic()
        try:
            return self.eyes.with_stage(self.view, numbers, area, looking)
        finally:
            self.times["bild_s"] += time.monotonic() - start

    def _to_clipboard(self, dib: bytes, shows_screen: bool = False) -> None:
        """Put a picture on the clipboard for good, until the user pastes it.

        A clock that still wanted to put back their text from before no longer counts.
        """
        with self._clipboard_lock:
            number = self.hands.put_image_on_clipboard(dib)
            self._clipboard_before, self._clipboard_number, self._clipboard_pending = (
                None,
                None,
                False,
            )
            self._screen_cutout = (number,) if shows_screen else None

    def _screenshot_on_clipboard(self) -> bool:
        """Is a cutout of the screen that Morph made itself still on the clipboard, and did the task
        come without the talk key (gatekeeper.SCREENSHOT_VERDICT)?
        """
        if self._screen_cutout is None or self.card_policy.with_talk_key():
            return False
        try:
            return self.hands.clipboard_number() == self._screen_cutout[0]
        except (AttributeError, OSError):  # if in doubt, Morph asks
            return True

    @on_the_board
    def copy(self, what: str, insert: bool) -> bool:
        """Carry out a fixed command such as "Copy the board" or "Insert the model here", without
        Claude.

        True: a part of the picture is black, because a blocked window lies below.
        """
        if not (numbers := self._which(what)):
            raise WrongInput("Es steht keine Zeichnung mehr da.")
        self.hands.release()
        dib, (width, height), blacked_out = self._with_stage(numbers)
        self._insert_image(dib, width, height) if insert else self._to_clipboard(dib)
        return blacked_out

    @on_the_board
    def _w_ausschnitt(
        self,
        was: str,
        wohin: str,
        name: str = "",
        x: float | None = None,
        y: float | None = None,
        x2: float | None = None,
        y2: float | None = None,
    ) -> Answer:
        if self.view is None:
            raise WrongInput("Zuerst ein Bild machen (screenshot)")
        numbers = area = None
        if was in ("tafel", "zeichnung"):
            if was == "zeichnung" and not name.strip():
                raise WrongInput("zeichnung braucht name, ihren «Namen» aus der Liste")
            if not (numbers := self._which(was, name if was == "zeichnung" else "")):
                present = (
                    ", ".join(
                        f"{shape['form']} «{name_of(shape)}»"
                        for _, _, shape in self._standing()
                        if shape.get("nr")
                    )
                    or "nichts"
                )
                raise WrongInput(
                    f"Davon steht hier nichts als Zeichnung. Es steht da: {present}. Was auf ein "
                    f"Fenster zeigt (Kreis, Pfeil, Rahmen), kommt mit was: bereich aufs Bild."
                )
        elif was == "bereich":
            if (
                x is None
                or y is None
                or x2 is None
                or y2 is None
                or abs(x2 - x) < 4
                or abs(y2 - y) < 4
            ):
                raise WrongInput(
                    "bereich braucht x, y, x2 und y2 im letzten Bild, mindestens 4 Pixel gross"
                )
            area = (min(x, x2), min(y, y2), max(x, x2), max(y, y2))
        image, (width, height), blacked_out = self._with_stage(numbers, area, wohin == "ansehen")
        dark = (
            " Ein Teil davon ist schwarz, weil dort ein gesperrtes Fenster liegt"
            + (
                ", vielleicht hinter anderen. Steht die Tafel woanders, geht es."
                if numbers
                else "."
            )
            if blacked_out
            else ""
        )
        if wohin == "ansehen":
            explained = (
                "So sieht der Nutzer den Bildschirm samt Ihren Zeichnungen. Die Koordinaten "
                "gelten wie im letzten Bild."
                if was == "bildschirm"
                else "Der Ausschnitt mit Ihren Zeichnungen."
            )
            return [{"type": "text", "text": explained + dark}, image_block(image)], False
        if wohin == "ablage":
            self._to_clipboard(image, numbers is None)
            return (
                f"OK: Bild {width} x {height} liegt in der Zwischenablage und bleibt dort, bis "
                f"der Nutzer es mit Strg+V einfügt.{dark}",
                False,
            )
        text, deed = self._insert_image(image, width, height, numbers is None)
        return text + dark, deed
