"""Where the practice card and the label of a reflex go when the game fills the whole screen: there
they would be in the way, and one could not see what it is doing.

The page puts both beside the field (web/reflexe.js). If there is not enough room there, it reports
"eng", and this is where it is decided:
- If there is another screen on which nobody is disturbed, card, label and figure go there. Star and
  strokes stay with the field, after all they show what it is doing. The stage is a single window
  and cannot be in two places: that is why a second one runs for that long, the same page in a
  process of its own. It draws nothing with the graphics card, so that the reflex does not get
  slower, and goes again as soon as nobody has practised for a while.
- Otherwise a narrow line stays in the corner in which least is moving. The whole card only comes
  between two rounds, or when the mouse goes onto it. If the user dragged card or line somewhere,
  that holds, next time and after a restart as well.

In video mode there is no second stage: in the recording one wants to see what is there where one is
recording.
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from ..common.configuration import data_folder

# in the data folder: where the user last dragged them, on the screen with the game and on the other
# one
PLACE_FILE = "lernkarte_platz.json"
# what the second stage has to know from the first to look the same
TAKES_OVER = frozenset({"tafel", "bedienung", "skin", "aussehen", "platz"})
# for this long it may load; this long after the last reflex it goes; for this long the label stays
# after a run
LOADING_S, REST_S, STAYS_S = 12.0, 120.0, 2.5
# this often it checks where something is moving: less than a second in all, so that the line is
# there right away
LOOKS_S = (0.0, 0.35, 0.45)
CORNERS = ("lu", "ru", "lo", "ro")  # bottom left ...; if equally calm, the first one holds


def calmest_corner(images: list[np.ndarray]) -> str:
    """In which corner of the field is least moving?

    If equally calm, the one in which there is least. images: [row, column, RGB], in quick
    succession.
    """
    small = [width[::3, ::3].astype(np.int16).mean(2) for width in images]
    full_height, full_width = small[-1].shape
    height, width = max(min(full_height // 5, 34), 2), max(min(full_width // 3, 170), 2)
    pieces = {
        "lu": (slice(full_height - height, full_height), slice(0, width)),
        "ru": (slice(full_height - height, full_height), slice(full_width - width, full_width)),
        "lo": (slice(0, height), slice(0, width)),
        "ro": (slice(0, height), slice(full_width - width, full_width)),
    }

    def unrest(corner: str) -> float:
        parts = [image[pieces[corner]] for image in small]
        moved = sum(
            float((np.abs(x - y) > 14).mean()) for x, y in zip(parts, parts[1:], strict=False)
        )
        return round(moved, 3) + 0.05 * round(
            float((np.abs(np.diff(parts[-1], axis=1)) > 14).mean()), 2
        )

    return min(CORNERS, key=unrest)


def read_place(data: Any) -> dict | None:
    """{"wo": [share across, share down], "schmal": ...} from a message of the page or from the
    file; None: nonsense.
    """
    where = data.get("wo") if isinstance(data, dict) else None
    if (
        not isinstance(where, list)
        or len(where) != 2
        or not all(
            isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1
            for value in where
        )
    ):
        return None
    return {"wo": [round(float(value), 4) for value in where], "schmal": data.get("schmal") is True}


class ReflexCard:
    """morph: the main program.

    Everything the stage gets from a reflex goes through here (reflex_signs.py).
    """

    def __init__(
        self,
        morph: Any,
        build: Callable[[], Any] | None = None,
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        self.morph, self._build, self._sleep = morph, build or self._new_stage, sleep
        self.second: Any = None  # the second stage, as long as it is needed
        self.is_over_there = False  # are card and label over there right now?
        self._is_hidden = False  # there, but not to be seen for that long (_card_goes_first)
        self._lock = threading.RLock()
        # which run it is; and what the second stage has to know if it joins in the middle
        self._run_number = 0
        self._latest: dict[Any, dict] = {}
        self._box: Any = None  # the field
        self._corner: tuple[str, Any] = ("", None)  # the calmest corner of this field
        self._closes_at: float | None = None
        self._last = -1e9
        self._is_searching = False
        self.places = self._remembered()

    # -- from the reflex --------------------------------------------------------------------------
    def send(self, message: dict) -> None:
        what, is_new = message.get("was"), message.get("was") in ("uebt", "laeuft")
        with self._lock:
            if is_new:
                self._run_number, self._latest, self._closes_at = (
                    self._run_number + 1,
                    {what: message},
                    None,
                )
                if message.get("meidet") != self._box:
                    self._box, self._corner = message.get("meidet"), ("", None)
            elif what in ("stand", "versuch") and self._latest:
                self._latest[what] = message
            elif what == "ende":
                self._closes_at = time.monotonic() + STAYS_S
            elif what in ("weg", "kann"):
                self._latest = {}
                self._back_here()
            self._last = time.monotonic()
            self.morph.stage.send(message)
            if self.is_over_there and what != "hand":
                self.second.send(self._for_second(message))

    @staticmethod
    def _for_second(message: dict) -> dict:
        return {**message, "meidet": None, "ohneFlug": True}

    # -- from the page ----------------------------------------------------------------------------
    def reported(self, where: str, data: dict) -> None:
        """From the reader of the stage ("hier") or of the second one ("drueben"): it is too tight,
        or the user dragged the card away. Never holds up the reader.
        """
        if (place := read_place(data)) is not None:
            self.places = {**self.places, where: place}
            self.morph.log.write("lernkarte_gezogen", wo=where, schmal=place["schmal"])
            self._tell_place(where)
            # holds all the same until quitting
            with contextlib.suppress(OSError):
                (data_folder() / PLACE_FILE).write_text(json.dumps(self.places), encoding="utf-8")
        elif data.get("eng") is True and where == "hier" and not self._is_searching:
            self._is_searching = True
            threading.Thread(
                target=self._search, args=(self._run_number,), daemon=True, name="reflexkarte"
            ).start()

    def _search(self, run_number: int) -> None:
        try:
            box = self._box
            screen = self._other_screen(box)  # never under the lock: the reflex would wait with it
            is_there = (
                self.second is not None and self.second.is_alive() and not self.second.is_missing()
            )
            if screen is None or not is_there:  # the line stays until the second stage is loaded
                self._tell_corner(box)
            if screen is not None:
                self._move_over(screen, run_number)
        except Exception as error:  # noqa: BLE001  only where something stands: the reflex goes on
            self.morph.log.write("fehler", name="reflexkarte", grund=repr(error)[:200])
        finally:
            self._is_searching = False

    # -- the calmest corner -----------------------------------------------------------------------
    def _tell_corner(self, box: Any) -> None:
        if not self._corner[0] and box:
            images = []
            for seconds in LOOKS_S:
                if seconds:
                    self._sleep(seconds)
                # not right now: then with fewer
                with contextlib.suppress(OSError, AttributeError):
                    images.append(self.morph.eyes.watch(box))
            self._corner = (
                calmest_corner(images)
                if images and all(image.shape == images[0].shape for image in images)
                else CORNERS[0],
                box,
            )
        self.morph.stage.send(
            {"art": "reflex", "was": "ecke", "ecke": self._corner[0] or CORNERS[0]}
        )

    # -- the other screen -------------------------------------------------------------------------
    def _other_screen(self, box: Any) -> tuple | None:
        """The other screen (left, top, width, height) if it disturbs nobody there."""
        from ..desktop import window_layouts

        tools = self.morph.tools
        if (
            not box
            or getattr(getattr(self.morph, "curtain", None), "is_on", False)
            or len(screens := tools._all_screens()) < 2
        ):
            return None
        monitors = tools._monitors(screens)
        i = tools._other_screen(
            monitors,
            window_layouts.screen_of(monitors, (box[0] + box[2]) // 2, (box[1] + box[3]) // 2),
        )
        return tuple(screens[i]) if i is not None else None

    def _new_stage(self) -> Any:
        from ..overlay.stage import Stage

        return Stage(True, self.morph.log, watch=False, model_mode="aus")

    def _move_over(self, screen: tuple, run_number: int) -> None:
        second = self.second
        if second is None or not second.is_alive():
            second = self._build()
            second.on_click, second.on_reflex_card = (
                self._clicked,
                (lambda data: self.reported("drueben", data)),
            )
            second.on_pid = getattr(self.morph.stage, "on_pid", second.on_pid)
            self.second = second
            for message in self.morph.stage._already_known():
                if message["art"] in TAKES_OVER:
                    second.send(message)
            self._tell_place("drueben")
        self._there = tuple(screen[:2])
        second.send(
            dict(
                zip(("art", "links", "oben", "breite", "hoehe"), ("schirm", *screen), strict=False)
            )
        )
        second.send({"art": "zustand", "zustand": "acting"})
        # whoever was sent away stays away: then only the card is there
        second.send({"art": "leihe", "an": bool(self.morph.tools.was_sent_away())})
        until = time.monotonic() + LOADING_S
        while second.is_missing():
            if time.monotonic() > until or not second.is_alive():
                self.morph.log.write(
                    "reflex_zeichen", was="uebt", fehlt=["Karte"], grund="zweite Bühne kam nicht"
                )
                return
            self._sleep(0.05)
        with self._lock:
            if not self._latest or self._closes_at is not None:  # it has finished in the meantime
                return
            for message in self._latest.values():
                second.send(self._for_second(message))
            self._is_hidden = self._card_goes_first()
            second.send({"art": "schlaf", "an": self._is_hidden})
            self.morph.stage.send({"art": "reflex", "was": "drueben", "an": True})
            self.is_over_there = True
            # from now on the figure over there shows what it does and says: otherwise one would
            # think, and the other would only stand there
            self.morph.stage.on_figure = self._figure
            self.morph.log.write("reflexkarte", wo="anderer Bildschirm")

    def _figure(self, message: dict) -> None:
        """From Stage.send, from any thread: only pass it on."""
        if self.is_over_there and self.second is not None:
            self.second.send(message)

    def _card_goes_first(self) -> bool:
        """Is a card of the first stage waiting for an answer on the same screen?

        Then the second one cannot be seen for that long: it knows nothing of this card, and which
        of the two windows lies on top is only decided by which moved last. If it is not certain
        where they are, the answer is yes.
        """
        if not getattr(self.morph.stage, "card_is_open", False):
            return False
        here, there = (
            screen and (screen.get("links"), screen.get("oben"))
            for screen in (
                getattr(stage, "screen", None) for stage in (self.morph.stage, self.second)
            )
        )
        return not here or not there or here == there

    _there: tuple = (0, 0)  # the corner of the other screen

    def _clicked(self, click: dict) -> None:
        """On the second stage.

        If the user drags the figure there, its place holds for that screen. It does not go over the
        edge: over there is the first stage with the strokes, and that stays with the game.
        """
        if click.get("was") != "hinueber":
            self.morph.controls.take(
                {**click, "auf": self._there} if click.get("was") == "platz" else click
            )

    def _back_here(self) -> None:
        """Under the lock: card and label are gone, the figure is where it was again."""
        self._closes_at = None
        if self.is_over_there:
            self.is_over_there, self.morph.stage.on_figure = False, None
            self.second.send({"art": "sage", "text": ""})
            self.second.send({"art": "reflex", "was": "weg"})
            self.second.send({"art": "schlaf", "an": True})
            self.morph.stage.send({"art": "reflex", "was": "drueben", "an": False})

    # -- remembering, clearing up -----------------------------------------------------------------
    def _remembered(self) -> dict:
        try:
            data = json.loads((data_folder() / PLACE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {
            where: place
            for where in ("hier", "drueben")
            if isinstance(data, dict) and (place := read_place(data.get(where))) is not None
        }

    def _tell_place(self, where: str) -> None:
        stage = self.morph.stage if where == "hier" else self.second
        if stage is not None and where in self.places:
            stage.send({"art": "reflexplatz", **self.places[where]})

    def start(self) -> None:
        """At the start: where the user dragged it last time."""
        self._tell_place("hier")

    @property
    def pids(self) -> set[int]:
        """This window belongs to Morph as well: it is in no list and on no image."""
        return self.second.pid if self.second is not None else set()

    def check(self) -> None:
        """From the key loop. If it is no longer needed, these are two comparisons."""
        if self._closes_at is not None and time.monotonic() > self._closes_at:
            with self._lock:
                if self._closes_at is not None:
                    self._back_here()
        if self.is_over_there and self._card_goes_first() != self._is_hidden:
            with self._lock:
                if self.is_over_there:
                    self._is_hidden = not self._is_hidden
                    self.second.send({"art": "schlaf", "an": self._is_hidden})
        if (
            self.second is not None
            and not self.is_over_there
            and not self._is_searching
            and not self._latest
            and time.monotonic() - self._last > REST_S
        ):
            self.close()

    def close(self) -> None:
        second, self.second, self.is_over_there = self.second, None, False
        if second is not None:
            threading.Thread(target=second.end, daemon=True).start()
