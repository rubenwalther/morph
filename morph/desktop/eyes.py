"""Screenshots. Blocked windows are blacked out before the image leaves the PC."""

from __future__ import annotations

import contextlib
import io
import time
from collections.abc import Callable, Iterator, Sequence
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from ..safety.gatekeeper import ALWAYS_BLOCKED, why_blocked
from .coordinates import IMAGE_TOKENS, ScreenView, resized_size
from .video_mode import NoReplacementError

if TYPE_CHECKING:
    from ..common.configuration import Rules
    from ..overlay.board_spot import LastLook
    from .stage_picture import StagePhotographer, StagePicture
    from .underneath import StageCover
    from .windows import Window

# this long a window of TextInputHost as large as the screen counts as the open history of the
# clipboard
PERMANENT_HOST_S = 30.0


def black_areas(
    windows: Sequence[Window], view: ScreenView, rules: Rules
) -> list[tuple[int, int, int, int]]:
    """Rectangles in the image for all blocked windows that are not minimised, also if they are half
    covered.
    """
    out = []
    for window in windows:
        if window.minimized or not why_blocked(window.process, window.title, rules):
            continue
        left, top = max(window.left, view.left), max(window.top, view.top)
        right, bottom = (
            min(window.right, view.left + view.width),
            min(window.bottom, view.top + view.height),
        )
        if right > left and bottom > top:
            (x0, y0), (x1, y1) = view.to_image(left, top), view.to_image(right, bottom)
            out.append((max(x0 - 2, 0), max(y0 - 2, 0), x1 + 2, y1 + 2))
    return out


def sample(bgra: Any) -> Any:
    """Every 397th byte of the raw image, as in wait_until_still(): cheap, and hits almost every
    visible change.
    """
    import numpy as np

    return np.frombuffer(bgra, np.uint8)[::397].astype(np.int16)


COVERED = -999  # in a sample: the stage stood here in video mode, that does not count


def without_stage(
    pixels: Any, cover: StageCover | None, size: tuple[int, int], corner: tuple[int, int]
) -> Any:
    """The same sample (step 397) where the stage does not stand; cover None: it is not in the image
    at all.
    """
    if cover is not None:
        import numpy as np

        try:
            pixels[
                cover.mask_only((size[1], size[0]), corner).reshape(-1)[
                    np.arange(0, size[0] * size[1] * 4, 397) // 4
                ]
            ] = COVERED
        # it stops answering in the middle: then this look never counts as the same
        except NoReplacementError:
            pixels[:] = COVERED
    return pixels


def same_image(first: Any, second: Any) -> bool:
    """Are two samples the same image?

    What is covered does not count; if almost everything is covered, nobody knows.
    """
    import numpy as np

    if len(first) != len(second):
        return False
    counts = (first != COVERED) & (second != COVERED)
    return counts.mean() > 0.5 and bool((np.abs(first - second)[counts] > 12).mean() < 0.002)


def window_state(windows: Sequence[Window]) -> tuple:
    """All windows with title, position and order: if any of it changes, an image taken ahead is out
    of date (also its blacking out).
    """
    return tuple(
        (
            getattr(window, "hwnd", 0),
            window.process,
            window.title,
            window.left,
            window.top,
            window.right,
            window.bottom,
            window.minimized,
        )
        for window in windows
    )


def _black_share(piece: Any) -> dict:
    """How much of it is completely black and on which side, for the log.

    Windows gives back black for a video or a window that cannot be recorded: then the magnifier is
    half black, and nobody would know why.
    """
    import numpy as np

    empty = np.asarray(piece.convert("RGB")).max(axis=2) == 0
    width = max(empty.shape[1] // 2, 1)
    return {
        "ganz": round(float(empty.mean()), 2),
        "links": round(float(empty[:, :width].mean()), 2),
        "rechts": round(float(empty[:, width:].mean()), 2) if empty.shape[1] > 1 else 0.0,
    }


class Eyes:
    clock = staticmethod(time.monotonic)
    # from the tools (screens.stays_on): the screen of the last task as long as the mouse says
    # nothing new
    stays_on = staticmethod(lambda: None)
    # hwnd of TextInputHost -> since when as large as the screen; never changed, only replaced
    _host_since: dict = {}

    def __init__(
        self,
        fetch_windows: Callable[[], list[Window]],
        rules: Rules,
        fetch_cursor: Callable[[], tuple[int, int]],
    ) -> None:
        import mss

        self._mss, self.fetch_windows, self.rules, self.fetch_cursor = (
            mss,
            fetch_windows,
            rules,
            fetch_cursor,
        )
        with contextlib.suppress(Exception):  # only a hint of what was there already
            self._host_at_start(fetch_windows())
        self.number: int | None = None
        # [gehirn] bild_tokens: smaller images, fewer tokens and less time
        self.image_tokens = IMAGE_TOKENS
        # Around every photo (also for comparing and waiting for quiet): in video mode this hides
        # the stage for it (video_mode.Curtain)
        self.curtain: Callable[..., contextlib.AbstractContextManager] = lambda purpose="bild": (
            contextlib.nullcontext()
        )
        # the drawings themselves, without the screen (stage_picture.py); None: there is no stage
        self.photographer: StagePhotographer | None = None
        # [augen] bildschirm: "maus", "haupt", "links", "rechts" or a number; the main program sets
        # here what holds right now. It is resolved anew for every task, by the position of the
        # monitors.
        self.choice = lambda: "maus"

    # -- the raw image ----------------------------------------------------------------------------
    def _grab(
        self,
        grabber: Any,
        area: dict,
        purpose: str,
        windows: Callable[[], Sequence[Window]] | None = None,
    ) -> Any:
        """This piece of the screen, never with the stage on it.

        Usually the stage is excluded from recordings. In video mode it is there; then a cover
        (underneath.py) replaces the spots from the window below, and if that does not work, the
        stage hides briefly as before. Not while watching: then this one look is dropped.

        windows: the list, if it is there already.
        """
        try:
            with self.curtain(purpose) as cover:
                raw = grabber.grab(area)
                if cover is None:
                    return raw
                entries = self._without_clear_host(
                    self.fetch_windows() if windows is None else windows()
                )
                return SimpleNamespace(
                    size=raw.size,
                    bgra=cover.clear_up(
                        raw.bgra,
                        raw.size,
                        (area["left"], area["top"]),
                        entries,
                        lambda window: why_blocked(window.process, window.title, self.rules),
                    ),
                )
        except NoReplacementError:
            if purpose == "schaut":
                raise
        with self.curtain(purpose, blink=True):
            return grabber.grab(area)

    def _without_clear_host(self, windows: Sequence[Window]) -> list:
        """A transparent window of TextInputHost as large as the screen is not blacked out
        (_without_permanent_host): then it covers nothing here either.
        """
        large = {
            window.hwnd for window in windows if getattr(window, "hwnd", None) in self._host_since
        }
        return [window for window in windows if getattr(window, "hwnd", None) not in large]

    # -- history of the clipboard (Win+V, TextInputHost.exe) --------------------------------------
    def _host_at_start(self, windows: Sequence[Window] | None) -> None:
        self._host_since = {
            getattr(window, "hwnd", 0): float("-inf")
            for window in windows or ()
            if window.process.lower() in ALWAYS_BLOCKED
        }

    def _without_permanent_host(self, windows: Sequence[Window], view: ScreenView) -> list:
        """The list of windows for blacking out.

        Windows often leaves TextInputHost as a transparent window over the whole screen; that would
        make every image black. Small (only the history) it is always blacked out, as large as the
        screen only if it has just appeared (then the history is open), for at most
        PERMANENT_HOST_S.
        """
        now, out, since = self.clock(), [], {}  # at the start (-inf) nobody has the history open
        for window in windows:
            size = (window.right - window.left) * (window.bottom - window.top)
            if (
                window.process.lower() in ALWAYS_BLOCKED
                and not window.minimized
                and size >= 0.6 * view.width * view.height
            ):
                hwnd = getattr(window, "hwnd", 0)
                since[hwnd] = self._host_since.get(hwnd, now)
                if now - since[hwnd] > PERMANENT_HOST_S:
                    continue
            out.append(window)
        self._host_since = since
        return out

    def _screens(self, grabber: Any) -> list[dict]:
        return grabber.monitors[1:]  # 0 is the whole area

    def fixed_screen(self) -> int | None:
        """Number of the chosen work screen; None for "maus" or if it does not exist (any more)."""
        from .window_layouts import work_screen

        try:
            choice = self.choice()
        except Exception:
            return None
        if choice in ("", "maus", None):
            return None
        with self._mss.mss() as grabber:
            entries = [
                {
                    "bereich": (
                        monitor["left"],
                        monitor["top"],
                        monitor["left"] + monitor["width"],
                        monitor["top"] + monitor["height"],
                    )
                }
                for monitor in self._screens(grabber)
            ]
        return work_screen(entries, choice)

    def fixed_area(self) -> tuple[int, int, int, int] | None:
        """The chosen work screen as (left, top, width, height) in real pixels; None like
        fixed_screen.
        """
        number = self.fixed_screen()
        return None if number is None else self.screen(number)

    def work_screen_number(self) -> int:
        """The screen for the next task and the image while speaking.

        The chosen one, otherwise that of the last task if it goes on right away, otherwise the one
        under the mouse.
        """
        if (number := self.fixed_screen()) is not None:
            return number
        corner = self.stays_on()
        number = (
            next((i for i, screen in enumerate(self.all_screens()) if screen[:2] == corner), None)
            if corner is not None
            else None
        )
        return self.pointer_screen() if number is None else number

    def count(self) -> int:
        with self._mss.mss() as grabber:
            return len(self._screens(grabber))

    def all_screens(self) -> list[tuple[int, int, int, int]]:
        """All screens as (left, top, width, height) in real pixels, in order of their numbers."""
        with self._mss.mss() as grabber:
            return [
                (monitor["left"], monitor["top"], monitor["width"], monitor["height"])
                for monitor in self._screens(grabber)
            ]

    def pointer_screen(self) -> int:
        """Number of the screen the mouse is on right now, without switching (for the image while
        speaking).
        """
        x, y = self.fetch_cursor()
        with self._mss.mss() as grabber:
            for i, monitor in enumerate(self._screens(grabber)):
                if (
                    monitor["left"] <= x < monitor["left"] + monitor["width"]
                    and monitor["top"] <= y < monitor["top"] + monitor["height"]
                ):
                    return i
        return 0

    def follow_pointer(self) -> None:
        """Before every task: the chosen work screen ([augen] bildschirm), otherwise the one the
        mouse is on right now.
        """
        self.number = self.work_screen_number()

    def switch_to(self, x: int, y: int) -> bool:
        """Switch to the screen that holds the point. True if that was another one."""
        with self._mss.mss() as grabber:
            for i, monitor in enumerate(self._screens(grabber)):
                if (
                    monitor["left"] <= x < monitor["left"] + monitor["width"]
                    and monitor["top"] <= y < monitor["top"] + monitor["height"]
                ):
                    old, self.number = self.number, i
                    return i != (old or 0)
        return False

    def screen(self, number: int | None = None) -> tuple[int, int, int, int]:
        with self._mss.mss() as grabber:
            screens = self._screens(grabber)
            index = (self.number or 0) if number is None else number
            # a monitor unplugged: the first one instead of a program error
            monitor = screens[index if 0 <= index < len(screens) else 0]
            return monitor["left"], monitor["top"], monitor["width"], monitor["height"]

    def _photo(
        self, view: ScreenView, purpose: str = "bild"
    ) -> tuple[Any, list[tuple[int, int, int, int]], tuple | None]:
        """Raw image, black areas and a mark (sample of the pixels, state of the windows) for
        comparing later.

        If the windows change during the photo, the mark is None: then the image never counts as
        unchanged.
        """
        from PIL import Image

        before = self.fetch_windows()
        during: list = []

        def now() -> list[Window]:
            during.append(self.fetch_windows())
            return during[-1]

        with self._mss.mss() as grabber:
            raw = self._grab(
                grabber,
                {"left": view.left, "top": view.top, "width": view.width, "height": view.height},
                purpose,
                now,
            )
        afterwards = self.fetch_windows()
        black = self._black(view, before, *during, afterwards)
        state, self._last_windows = window_state(afterwards), afterwards
        mark = (sample(raw.bgra), state) if window_state(before) == state else None
        return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX"), black, mark

    def _black(self, view: ScreenView, *lists: Sequence[Window]) -> list[tuple[int, int, int, int]]:
        """Before and after: a window that opens or closes in between is surely included."""
        return [
            rect
            for entries in lists
            for rect in black_areas(self._without_permanent_host(entries, view), view, self.rules)
        ]

    @staticmethod
    def _jpeg(image: Any) -> bytes:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=82)
        return buffer.getvalue()

    def image(self, number: int | None = None) -> tuple[bytes, ScreenView]:
        if number is not None:
            self.number = number
        jpeg, view, _ = self._image(self.number or 0, "bild")
        return jpeg, view

    def ahead(self, number: int) -> tuple[bytes, ScreenView, tuple | None]:
        """The first image, taken while the user is still speaking.

        Exactly the same way as image(), also the blacking out of blocked windows, only without
        switching Morph's screen. With it the mark for is_unchanged().
        """
        return self._image(number, "vorab")

    def _image(self, number: int, purpose: str) -> tuple[bytes, ScreenView, tuple | None]:
        from PIL import Image, ImageDraw

        view = ScreenView.of(*self.screen(number), max_tokens=self.image_tokens)
        photo, black, mark = self._photo(view, purpose)
        # reducing_gap: first roughly, then finely, clearly faster, hardly worse
        if photo.size != (view.image_width, view.image_height):
            photo = photo.resize(
                (view.image_width, view.image_height), Image.LANCZOS, reducing_gap=3.0
            )
        pen = ImageDraw.Draw(photo)
        for rect in black:
            pen.rectangle(rect, fill="black")
        self._report_brightness(photo, view, Image)
        self._remember_look(photo, view, black)
        return self._jpeg(photo), view, mark

    # board_spot.LastLook: what stays of the last photo, so that a board covers nothing important
    last_look = None

    def _remember_look(
        self, photo: Any, view: ScreenView, black: list[tuple[int, int, int, int]]
    ) -> None:
        """Which windows were there, and where is something?

        From the photo that is blacked out already, never the image itself.
        """
        try:
            self.last_look = self._look_of(photo, view, black)
        except Exception:  # only for the place of the board
            self.last_look = None

    def _look_of(
        self, photo: Any, view: ScreenView, black: list[tuple[int, int, int, int]]
    ) -> LastLook:
        from ..overlay.board_spot import LastLook, fill_of

        small = (
            photo
            if photo.size == (view.image_width, view.image_height)
            else photo.reduce(max(photo.width // view.image_width, 1)).resize(
                (view.image_width, view.image_height)
            )
        )
        return LastLook(view, self._without_clear_host(self._last_windows), fill_of(small), black)

    def look_there(self, view: ScreenView) -> LastLook | None:
        """What is where there right now (board_spot.LastLook)? Only for the resting place of the
        figure.

        Nobody gets the image, what is blocked is black, and in video mode nothing blinks for it.
        None: it does not work right now.
        """
        from PIL import ImageDraw

        try:
            photo, black, _ = self._photo(view, "schaut")
            pen = ImageDraw.Draw(photo)
            for x0, y0, x1, y1 in black:
                (left, top), (right, bottom) = view.to_screen(x0, y0), view.to_screen(x1, y1)
                pen.rectangle(
                    (
                        left - view.left - 3,
                        top - view.top - 3,
                        right - view.left + 3,
                        bottom - view.top + 3,
                    ),
                    fill="black",
                )
            return self._look_of(photo, view, black)
        except Exception:  # noqa: BLE001 - the screen is locked, or it has just gone away
            return None

    _last_windows: list[Window] = []  # from the last photo

    on_brightness = None  # from the main program: (view, values), after every photo

    def _report_brightness(self, photo: Any, view: ScreenView, image_module: Any) -> None:
        """How bright it is where, in 16 x 9 fields from the photo that is blacked out already,
        never the image itself.

        The colour of the writing at the figure goes by it (web/figuren.js).
        """
        if self.on_brightness is None:
            return
        with contextlib.suppress(Exception):  # only for the looks
            small = photo.convert("L").resize((16, 9), image_module.BOX)
            self.on_brightness(view, list(small.getdata()))

    def is_unchanged(self, number: int, view: ScreenView, mark: tuple | None) -> bool:
        """Does the screen still look as in the image taken ahead?

        Same size, same state of the windows (windows, titles, position, order, also those without a
        title) and the same sample of the pixels as in wait_until_still(). Otherwise take a new
        photo.
        """
        if (
            mark is None
            or ScreenView.of(*self.screen(number), max_tokens=self.image_tokens) != view
        ):
            return False
        earlier, state = mark
        with self._mss.mss() as grabber, self._to_compare("vergleich") as cover:
            raw = grabber.grab(
                {"left": view.left, "top": view.top, "width": view.width, "height": view.height}
            )
            now = without_stage(sample(raw.bgra), cover, raw.size, (view.left, view.top))
        return window_state(self.fetch_windows()) == state and same_image(now, earlier)

    def _full_resolution(self, view: ScreenView) -> Any:
        """The screen in full resolution, what is blocked is black."""
        from PIL import ImageDraw

        photo, black, _ = self._photo(view, "zoom")
        pen = ImageDraw.Draw(photo)
        for x0, y0, x1, y1 in black:
            (left, top), (right, bottom) = view.to_screen(x0, y0), view.to_screen(x1, y1)
            pen.rectangle(
                (
                    left - view.left - 3,
                    top - view.top - 3,
                    right - view.left + 3,
                    bottom - view.top + 3,
                ),
                fill="black",
            )
        # just scrolled (pointing.py): the text is somewhere else now
        self._remember_look(photo, view, black)
        return photo

    def magnify(
        self, view: ScreenView, boxes: list[tuple[str, tuple[int, int, int, int]]]
    ) -> bytes:
        """Small spots (label, rectangle in real pixels) enlarged on one sheet, each with its label
        below.

        For symbols without names that cannot be recognised in the reduced image.
        """
        from PIL import Image, ImageDraw, ImageFont

        photo, wide = self._full_resolution(view), max(box[2] - box[0] for _, box in boxes) > 200
        width, height, columns, label_height = (690, 200, 2, 26) if wide else (112, 104, 8, 26)
        sheet = Image.new(
            "RGB",
            (min(len(boxes), columns) * width, -(-len(boxes) // columns) * (height + label_height)),
            (226, 229, 233),
        )
        pen, font = ImageDraw.Draw(sheet), ImageFont.load_default(20)
        for i, (name, (left, top, right, bottom)) in enumerate(boxes):
            piece = photo.crop(
                (
                    max(left - view.left - 3, 0),
                    max(top - view.top - 3, 0),
                    min(right - view.left + 3, photo.width),
                    min(bottom - view.top + 3, photo.height),
                )
            )
            factor = min((width - 12) / piece.width, (height - 8) / piece.height, 5)
            piece = piece.resize(
                (max(int(piece.width * factor), 1), max(int(piece.height * factor), 1)),
                Image.LANCZOS,
            )
            x, y = i % columns * width, i // columns * (height + label_height)
            sheet.paste(
                piece, (x + (width - piece.width) // 2, y + (height - piece.height) // 2 + 2)
            )
            pen.text(
                (x + width // 2, y + height + label_height // 2),
                name,
                fill=(20, 24, 30),
                font=font,
                anchor="mm",
            )
        return self._jpeg(sheet)

    def cutout(self, view: ScreenView, area: Sequence[float]) -> bytes:
        photo = self._full_resolution(view)
        (left, top), (right, bottom) = view.to_screen(*area[:2]), view.to_screen(*area[2:])
        return self._enlarged(
            photo.crop(
                (
                    left - view.left,
                    top - view.top,
                    max(right - view.left, left - view.left + 1),
                    max(bottom - view.top, top - view.top + 1),
                )
            )
        )

    def page_image(self, view: ScreenView, area: Sequence[float]) -> bytes:
        """Like cutout, but a large piece stays as sharp as it is on the screen, as far as Claude
        takes it without reducing it (open_document.py: much text in one image).
        """
        from PIL import Image

        photo = self._full_resolution(view)
        (left, top), (right, bottom) = view.to_screen(*area[:2]), view.to_screen(*area[2:])
        piece = photo.crop(
            (
                left - view.left,
                top - view.top,
                max(right - view.left, left - view.left + 1),
                max(bottom - view.top, top - view.top + 1),
            )
        )
        target = resized_size(*piece.size)
        if target[0] <= piece.width * min(1400 / piece.width, 1000 / piece.height, 4):
            return self._enlarged(piece)
        return self._jpeg(piece if target == piece.size else piece.resize(target, Image.LANCZOS))

    def enlarged_url(self, view: ScreenView, box: tuple[int, int, int, int], times: float) -> str:
        """This piece of the screen (real pixels), so many times larger, for the magnifier on the
        stage (pointing.py).

        What is blocked is black. It only goes there, never to Claude and never to the disk.
        """
        import base64

        from PIL import Image

        left, top, right, bottom = box
        piece = self._full_resolution(view).crop(
            (left - view.left, top - view.top, right - view.left, bottom - view.top)
        )
        self.magnifier_black = _black_share(piece)
        buffer = io.BytesIO()
        piece.resize(
            (max(round(piece.width * times), 1), max(round(piece.height * times), 1)), Image.LANCZOS
        ).save(buffer, "JPEG", quality=92)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()

    def watch(self, box: Sequence[int]) -> Any:
        """For watching.py: this piece of the screen (real pixels) as [row, column, RGB].

        What is blocked is black before anybody gets it; nothing of it goes to the disk. OSError if
        it does not work right now: then this one look is dropped, and in video mode nobody ever
        blinks because of it.
        """
        import numpy as np

        left, top, right, bottom = (int(v) for v in box)
        view, before, during = (
            ScreenView(
                left,
                top,
                max(right - left, 1),
                max(bottom - top, 1),
                max(right - left, 1),
                max(bottom - top, 1),
            ),
            self.fetch_windows(),
            [],
        )

        def now() -> list[Window]:
            during.append(self.fetch_windows())
            return during[-1]

        with self._mss.mss() as grabber:
            raw = self._grab(
                grabber,
                {"left": left, "top": top, "width": view.width, "height": view.height},
                "schaut",
                now,
            )
        pixels = (
            np.frombuffer(raw.bgra, np.uint8)
            .reshape(raw.size[1], raw.size[0], 4)[:, :, 2::-1]
            .copy()
        )
        for x0, y0, x1, y1 in self._black(view, before, *during, self.fetch_windows()):
            pixels[y0:y1, x0:x1] = 0
        return pixels

    @staticmethod
    def as_url(pixels: Any) -> str:
        """What watch gave, as an image for the stage (reading_bar.py).

        It only goes there, never to Claude and never to the disk.
        """
        import base64

        from PIL import Image

        buffer = io.BytesIO()
        # without thinning the colours: small writing would not stay sharp otherwise
        Image.fromarray(pixels).save(buffer, "JPEG", quality=92, subsampling=0)
        return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()

    def pixel_rows(self, view: ScreenView, area: Sequence[float]) -> list[bytes]:
        """A few bytes per row of pixels from the middle of the area: open_document.shift_between
        sees from them how far it was scrolled. They never leave the PC.
        """
        import numpy as np

        (left, top), (right, bottom) = view.to_screen(*area[:2]), view.to_screen(*area[2:])
        width = max(right - left, 8)
        with self._mss.mss() as grabber:
            raw = self._grab(
                grabber,
                {
                    "left": left + width * 3 // 8,
                    "top": top,
                    "width": max(width * 3 // 8, 1),
                    "height": max(bottom - top, 1),
                },
                "vergleich",
            )
        return [
            row.tobytes()
            for row in np.frombuffer(raw.bgra, np.uint8).reshape(raw.size[1], -1)[:, 1::12]
        ]

    def _enlarged(self, piece: Any) -> bytes:
        """A cutout for Claude: so large that it can be read well."""
        from PIL import Image

        factor = min(1400 / piece.width, 1000 / piece.height, 4)
        return self._jpeg(
            piece.resize(
                (max(int(piece.width * factor), 1), max(int(piece.height * factor), 1)),
                Image.LANCZOS,
            )
        )

    def with_stage(
        self,
        view: ScreenView,
        numbers: list[str] | None = None,
        area: Sequence[float] | None = None,
        for_claude: bool = False,
    ) -> tuple[bytes, tuple[int, int], bool]:
        """A picture with the drawings (tool ausschnitt).

        numbers: exactly these drawings on the colour of the board, nothing of the screen is on it.
        area: this part of the screen (image pixels), without either the whole one, each with the
        drawings on top. Blocked windows are always black. Returns (image, (width, height), whether
        a part is black): for_claude a JPEG, otherwise the format of the clipboard. OSError if it
        does not work.
        """
        from PIL import Image

        if self.photographer is None:
            raise OSError("Ein Bild mit Zeichnungen gibt es hier nicht.")
        drawn: StagePicture | None
        if numbers:
            drawn = self.photographer.drawings(numbers)
            left, top, right, bottom = drawn.box
            photo = Image.new("RGB", (right - left, bottom - top), drawn.ground)
            any_black = False
        else:
            left, top, right, bottom = (
                (*view.to_screen(*area[:2]), *view.to_screen(*area[2:]))
                if area is not None
                else (view.left, view.top, view.left + view.width, view.top + view.height)
            )
            drawn = self.photographer.part(left, top, right, bottom)
            photo, any_black = self._part_of_screen(view, (left, top, right, bottom))
        if drawn is not None:
            x0, y0, x1, y1 = drawn.box
            layer = Image.open(io.BytesIO(drawn.png)).convert("RGBA").resize((x1 - x0, y1 - y0))
            photo.paste(layer, (x0 - left, y0 - top), layer)
        if not for_claude:
            from .images import dib_from_photo

            return (*dib_from_photo(photo), any_black)
        if numbers or area is not None:
            return self._enlarged(photo), (photo.width, photo.height), any_black
        # like every ordinary image: the coordinates are right
        if photo.size != (view.image_width, view.image_height):
            photo = photo.resize(
                (view.image_width, view.image_height), Image.LANCZOS, reducing_gap=3.0
            )
        return self._jpeg(photo), photo.size, any_black

    def _part_of_screen(self, view: ScreenView, box: tuple[int, int, int, int]) -> tuple[Any, bool]:
        """This part of an ordinary photo in its full size, and whether something on it is black."""
        from PIL import ImageDraw

        photo, black, _ = self._photo(view, "ausschnitt")
        part = photo.crop(
            (box[0] - view.left, box[1] - view.top, box[2] - view.left, box[3] - view.top)
        )
        pen, any_black = ImageDraw.Draw(part), False
        for x0, y0, x1, y1 in black:
            (x0, y0), (x1, y1) = view.to_screen(x0, y0), view.to_screen(x1, y1)
            # a little larger: the numbers were rounded
            spot = (x0 - box[0] - 3, y0 - box[1] - 3, x1 - box[0] + 3, y1 - box[1] + 3)
            if spot[0] < part.width and spot[1] < part.height and spot[2] >= 0 and spot[3] >= 0:
                pen.rectangle(spot, fill="black")
                any_black = True
        return part, any_black

    def spot(self, x: int, y: int, border: int = 20) -> Any:
        """What can be seen around this point right now, raw, only for same_spot: it never leaves
        the PC, and nobody looks at it. None: it did not work.
        """
        import numpy as np

        try:
            with self._mss.mss() as grabber:
                return np.frombuffer(
                    self._grab(
                        grabber,
                        {
                            "left": x - border,
                            "top": y - border,
                            "width": 2 * border,
                            "height": 2 * border,
                        },
                        "stelle",
                    ).bgra,
                    np.uint8,
                ).astype(np.int16)
        except Exception:  # at the edge of the screen, screen locked
            return None

    @staticmethod
    def same_spot(before: Any, now: Any) -> bool:
        """Does it still look the same there?

        A little may change (a shimmer, a blinking dot), another button may not.
        """
        import numpy as np

        return (
            before is not None
            and now is not None
            and len(before) == len(now) > 0
            and float((np.abs(now - before) > 24).mean()) < 0.04
        )

    @contextlib.contextmanager
    def _to_compare(self, purpose: str = "ruhe") -> Iterator[StageCover | None]:
        """The curtain for looks that are only compared: what the stage covers in video mode does
        not count.

        If it does not say where it paints, it hides for so long.
        """
        curtain = self.curtain(purpose)
        try:
            cover = curtain.__enter__()
        except NoReplacementError:
            curtain = self.curtain(purpose, blinzeln=True)
            cover = curtain.__enter__()
        try:
            yield cover
        finally:
            curtain.__exit__(None, None, None)

    def wait_until_still(self, at_most: float = 0.6) -> bool:
        """Wait until nothing moves on the screen any more: two equal looks in a row, at most 0.6
        seconds.

        If a video is running, it ends at the limit. True if it became quiet (warte_bis).
        """
        import numpy as np

        left, top, width, height = self.screen()
        end, before = time.monotonic() + at_most, None
        time.sleep(0.05)
        # in video mode once for the whole loop, not for every look
        with self._mss.mss() as grabber, self._to_compare() as cover:
            while time.monotonic() < end:
                raw = grabber.grab({"left": left, "top": top, "width": width, "height": height})
                now = without_stage(
                    np.frombuffer(raw.bgra, np.uint8)[::397].astype(np.int16),
                    cover,
                    raw.size,
                    (left, top),
                )
                if before is not None and same_image(now, before):
                    return True
                before = now
                time.sleep(0.06)
        return False
