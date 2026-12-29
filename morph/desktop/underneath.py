"""Video mode without blinking: what lies under figure and drawing comes from the window underneath.

Up to 9.1 the whole stage took itself out of the recording for every screenshot (video_mode.py), and
whoever recorded or shared saw it blink. Now it stays: the screenshot is taken with it, the page
says where it is painting something right now (web/buehne.js "decke"), and exactly these spots are
replaced by the image of the window that lies there.

Which way, and why (compared by what their documentation says; measured on the PC, "Prüf dich",
check ohneblinzeln):
- SetWindowDisplayAffinity: takes the stage out, for every recording at once: Claude and OBS see the
  same. Exactly that is the blinking. Stays as the fallback.
- Windows.Graphics.Capture: one image per window, also of video. Needs a session on the graphics
  card for every window, the first image comes only after that, and Windows paints a yellow border
  around the window that can be switched off only from Windows 11 on and with permission: it would
  then be in the recording instead of the blinking. New packages on top.
- Magnification API: can exclude windows. MagSetImageScalingCallback, the only thing that hands out
  the pixels, has been deprecated since Windows 7, and Chromium (screen_capturer_win_magnifier) does
  not take this way with more than one screen because it can crash there. Two screens are common
  here.
- PrintWindow (chosen): gives the image of one window, also where something lies on top, with
  PW_RENDERFULLCONTENT (from Windows 8.1 on) also of browsers. Nothing blinks, no border, no new
  package. It asks the program itself: if that hangs, Morph does not wait (DEADLINE_S). Some give
  only black (video on the graphics card, protected windows).

That is why a window's image is never simply believed. Around every spot, uncovered, is what is
really on the screen: only if the window shows the same there does its image count under the figure
too. Otherwise the spot becomes grey and hatched. So Claude never sees its own drawing as content,
and never the content of a window that cannot be seen at all. Blocked windows are never asked for
their image; they are blacked out afterwards as always (eyes.py).

Pure logic with numpy, except for WindowImages: there is Windows.
"""

from __future__ import annotations

import contextlib
import itertools
import math
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import numpy as np

from .video_mode import IS_MOVING, NoReplacementError

MARGIN = 6  # so many real pixels around what the page reports still count as covered
# and this wide is the strip around it where it checks whether the window's image is right
STRIP = 16
ENOUGH = 60  # fewer uncovered points prove nothing
# this far a point may differ, and so many must match (a blinking cursor, a running number)
SAME_WITHIN, SAME_SHARE = 12, 0.86
MAX_DEPTH = 6  # at most this many windows deep it searches, and only through see-through ones
GREY, HATCHING = (128, 128, 128), (156, 156, 156)  # the spot it could not look under
# this long a screenshot waits while the stage moves to another screen; measured, it takes about
# 0.35 s
MOVE_S = 1.2
# if more than this part of an image is grey, better take it again the old way: blinking is better
# than blind
TOO_MUCH = 0.05


@dataclass(frozen=True)
class WindowImage:
    field: np.ndarray  # [row, column, BGRA]
    left: int
    top: int

    def piece(self, left: int, top: int, right: int, bottom: int) -> np.ndarray | None:
        """This part of the screen; None if the image does not reach that far."""
        x, y = left - self.left, top - self.top
        if (
            x < 0
            or y < 0
            or x + right - left > self.field.shape[1]
            or y + bottom - top > self.field.shape[0]
        ):
            return None
        return self.field[y : y + bottom - top, x : x + right - left, :3]

    @cached_property
    def is_plain(self) -> bool:
        """One single colour, for example because the program has not painted anything yet."""
        colours = self.field[:, :, :3]
        return bool(
            (colours[::16, ::16] == colours[0, 0]).all() and (colours == colours[0, 0]).all()
        )


@dataclass
class CoverStats:
    """For the log and for "Prüf dich"."""

    spots: int = 0
    windows: int = 0
    grey: int = 0  # pixels
    covered: int = 0
    grey_share: float = 0.0
    why: list[str] = field(default_factory=list)


def _intersection(first: Sequence[int], second: Sequence[int]) -> tuple[int, int, int, int] | None:
    left, top, right, bottom = (
        max(first[0], second[0]),
        max(first[1], second[1]),
        min(first[2], second[2]),
        min(first[3], second[3]),
    )
    return (left, top, right, bottom) if right > left and bottom > top else None


def _wider(box: Sequence[int], margin: int) -> tuple[int, int, int, int]:
    return box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin


def grouped(boxes: Iterable[tuple], margin: int) -> list[tuple[list, tuple]]:
    """What lies close together belongs together: [(the boxes, the box around all of them)]."""
    groups: list[tuple[list, tuple]] = []
    for box in boxes:
        members_new, around_new = [box], tuple(box)
        rest = []
        for members, around in groups:
            if _intersection(_wider(around, margin), _wider(around_new, margin)):
                members_new += members
                around_new = (
                    min(around_new[0], around[0]),
                    min(around_new[1], around[1]),
                    max(around_new[2], around[2]),
                    max(around_new[3], around[3]),
                )
            else:
                rest.append((members, around))
        groups = [*rest, (members_new, around_new)]
        # the larger group may touch one that stood alone before
        while (
            hit := next(
                (
                    i
                    for i, (_, other_around) in enumerate(groups[:-1])
                    if _intersection(_wider(other_around, margin), _wider(groups[-1][1], margin))
                ),
                None,
            )
        ) is not None:
            members, other_around = groups.pop(hit)
            last_members, around_last = groups.pop()
            groups.append(
                (
                    members + last_members,
                    (
                        min(other_around[0], around_last[0]),
                        min(other_around[1], around_last[1]),
                        max(other_around[2], around_last[2]),
                        max(other_around[3], around_last[3]),
                    ),
                )
            )
    return groups


def joined(before: Iterable[tuple], after: Iterable[tuple]) -> list[tuple[int, int, int, int]]:
    """Where the stage can have painted between two looks: both, and where something moved (the same
    name), also the way in between. Each entry (name, left, top, right, bottom).
    """
    old, out = {name: box for name, *box in before if name}, [tuple(box) for _, *box in before]
    for name, *box in after:
        out.append(tuple(box))
        if name and name in old and old[name] != box:
            earlier = old[name]
            out.append(
                (
                    min(earlier[0], box[0]),
                    min(earlier[1], box[1]),
                    max(earlier[2], box[2]),
                    max(earlier[3], box[3]),
                )
            )
    return list(dict.fromkeys(out))


def cover_mask(
    shape: tuple[int, int],
    boxes: Iterable[Sequence[int]],
    left: int,
    top: int,
    margin: int = MARGIN,
) -> np.ndarray:
    """Which pixels of a screenshot with the corner (left, top) are covered."""
    mask = np.zeros(shape, bool)
    for box_left, box_top, box_right, box_bottom in boxes:
        mask[
            max(box_top - margin - top, 0) : max(box_bottom + margin - top, 0),
            max(box_left - margin - left, 0) : max(box_right + margin - left, 0),
        ] = True
    return mask


def matches(photo: np.ndarray, in_window: np.ndarray) -> bool:
    """Do both show the same at these points?

    photo, in_window: [point, BGR]. If a video runs there, the window's image is a moment younger:
    then it is enough that it matches as a whole. A plain area never proves that, it must be the
    same point by point.
    """
    first, second = photo.astype(np.int16), in_window.astype(np.int16)
    distance = np.abs(first - second).max(axis=1)
    if float((distance <= SAME_WITHIN).mean()) >= SAME_SHARE:
        return True
    x, y = first.mean(axis=1), second.mean(axis=1)
    if x.std() < 12 or y.std() < 12:
        return False
    return float(np.corrcoef(x, y)[0, 1]) > 0.93 and float(np.abs(first - second).mean()) < 14


def _cells(box: Sequence[int], windows: Iterable) -> dict[tuple[int, ...], list[tuple]]:
    """Split the box so that the same windows lie over all of every piece: {(numbers, front one
    first): pieces}.
    """
    left, top, right, bottom = box
    all_x, all_y = {left, right}, {top, bottom}
    for window in windows:
        all_x |= {value for value in (window.left, window.right) if left < value < right}
        all_y |= {value for value in (window.top, window.bottom) if top < value < bottom}
    xs, ys = sorted(all_x), sorted(all_y)
    out: dict[tuple[int, ...], list[tuple]] = {}
    for cell_left, cell_right in itertools.pairwise(xs):
        for cell_top, cell_bottom in itertools.pairwise(ys):
            lying_there = tuple(
                i
                for i, window in enumerate(windows)
                if window.left <= cell_left
                and cell_right <= window.right
                and window.top <= cell_top
                and cell_bottom <= window.bottom
            )
            out.setdefault(lying_there, []).append((cell_left, cell_top, cell_right, cell_bottom))
    return out


def hatch(pixels: np.ndarray, mask_there: np.ndarray) -> None:
    """Grey with slanting lines: no window looks like that, and Claude sees that it sees nothing
    there.
    """
    row, column = np.nonzero(mask_there)
    pixels[row, column, :3] = np.where(
        ((row + column) % 14 < 2)[:, None], np.array(HATCHING, np.uint8), np.array(GREY, np.uint8)
    )


def replace_stage(
    pixels: np.ndarray,
    corner: tuple[int, int],
    boxes: Iterable[Sequence[int]],
    windows: Iterable,
    image_of: Callable[[Any], WindowImage | None],
    is_see_through: Callable[[Any], bool] = lambda window: False,
    is_blocked: Callable[[Any], bool] = lambda window: False,
) -> CoverStats:
    """Change pixels ([row, column, BGRA], real pixels, top left at corner) in place.

    boxes: where the stage paints. windows: all the others, the front one first. image_of(window):
    its WindowImage or None. is_blocked(window): it is blacked out anyway and never asked.
    """
    (left0, top0), (height, width) = corner, pixels.shape[:2]
    whole, stats = (left0, top0, left0 + width, top0 + height), CoverStats()
    covered_boxes = [
        box_there for area in boxes if (box_there := _intersection(_wider(area, MARGIN), whole))
    ]
    if not covered_boxes:
        return stats
    visible_windows = [
        window
        for window in windows
        if not getattr(window, "minimized", False)
        and _intersection((window.left, window.top, window.right, window.bottom), whole)
    ]
    # the splitting grows with every window; the desktop at the very bottom stays in
    if len(visible_windows) > 40:
        visible_windows = [*visible_windows[:39], visible_windows[-1]]
    images: dict[int, WindowImage | None] = {}
    # these windows have already shown in this screenshot exactly what is on the screen
    trusted: set[int] = set()
    later: list[tuple[int | None, list[tuple]]] = []
    covered = cover_mask(pixels.shape[:2], covered_boxes, left0, top0, 0)
    stats.covered = int(covered.sum())
    everywhere: dict = {}

    def at(box: Sequence[int]) -> tuple[slice, slice]:
        return slice(box[1] - top0, box[3] - top0), slice(box[0] - left0, box[2] - left0)

    def fetch(i: int) -> WindowImage | None:
        if i not in images:
            images[i] = image_of(visible_windows[i])
        return images[i]

    def parts_of(i: int, pieces: Sequence[tuple]) -> list[np.ndarray]:
        """The window's image in these pieces; empty if it does not give one of them."""
        parts = [image.piece(*piece) for piece in pieces] if (image := fetch(i)) is not None else []
        return [] if any(pixels_there is None for pixels_there in parts) else parts

    def take(i: int, pieces: Sequence[tuple]) -> None:
        for box_there, pixels_there in zip(pieces, parts_of(i, pieces), strict=False):
            mask_there = covered[at(box_there)]
            pixels[at(box_there)][:, :, :3][mask_there] = pixels_there[mask_there]

    def points(
        i: int, pieces: Sequence[tuple], rings: Sequence[np.ndarray]
    ) -> tuple[np.ndarray, np.ndarray]:
        """At the uncovered points: what is on the screen and what the window shows of itself."""
        parts = parts_of(i, pieces)
        return np.concatenate(
            [
                pixels[at(box_there)][:, :, :3][ring]
                for box_there, ring in zip(pieces, rings, strict=False)
            ]
        ), np.concatenate(
            [pixels_there[ring] for pixels_there, ring in zip(parts, rings, strict=False)]
        )

    def also_as_a_whole(i: int, lying_there: tuple[int, ...]) -> bool:
        """Under a see-through window the strip is not enough: if it is only white there, every
        white window would match. It must match everywhere the same windows lie on top of each
        other, and something must be visible there too.
        """
        if not everywhere:
            everywhere.update(_cells(whole, visible_windows))
        pieces = everywhere.get(lying_there, [])
        if not parts_of(i, pieces):
            return False
        step = max(
            int(
                (
                    sum(
                        (cell_right - cell_left) * (cell_bottom - cell_top)
                        for cell_left, cell_top, cell_right, cell_bottom in pieces
                    )
                    / 20_000
                )
                ** 0.5
            ),
            1,
        )
        photo, in_window = points(
            i, pieces, [_grid(~covered[at(box_there)], step) for box_there in pieces]
        )
        return (
            len(photo) >= ENOUGH
            and float(photo.mean(axis=1).std()) >= 6
            and matches(photo, in_window)
        )

    def plain_only_nearby(i: int) -> bool:
        """The window gives a plain image, but on the screen it is not plain everywhere.

        Then the strip around the spot proves nothing: the same colour there is a coincidence.
        """
        image = fetch(i)
        if image is None or not image.is_plain:
            return False
        if not everywhere:
            everywhere.update(_cells(whole, visible_windows))
        colour = image.field[0, 0, :3].astype(np.int16)
        return any(
            (np.abs(pixels[at(piece)][:, :, :3][~covered[at(piece)]] - colour) > SAME_WITHIN).any()
            for lying_there, pieces in everywhere.items()
            if lying_there and lying_there[0] == i
            for piece in pieces
        )

    for group, around_all in grouped(covered_boxes, STRIP):
        stats.spots += 1
        box = _intersection(_wider(around_all, STRIP), whole) or whole
        near = (
            cover_mask((box[3] - box[1], box[2] - box[0]), group, box[0], box[1], STRIP)
            & ~covered[at(box)]
        )
        for lying_there, pieces in _cells(box, visible_windows).items():
            if not any(covered[at(box_there)].any() for box_there in pieces):
                continue
            # is blacked out in a moment, also where something lies on top
            if any(is_blocked(visible_windows[i]) for i in lying_there):
                for box_there in pieces:
                    pixels[at(box_there)][covered[at(box_there)]] = 0
                continue
            rings = [
                near[
                    box_there[1] - box[1] : box_there[3] - box[1],
                    box_there[0] - box[0] : box_there[2] - box[0],
                ]
                for box_there in pieces
            ]
            done, why = False, "kein Fenster"
            for depth, i in enumerate(lying_there[:MAX_DEPTH]):
                if not parts_of(i, pieces):
                    why = "gibt kein Bild"
                elif sum(int(ring.sum()) for ring in rings) < ENOUGH:
                    why = "ringsum nichts zu sehen"
                    if depth == 0:
                        later.append((i, pieces))
                        done = True
                        break
                elif (
                    matches(*points(i, pieces, rings))
                    and (depth == 0 or also_as_a_whole(i, lying_there))
                    and not plain_only_nearby(i)
                ):
                    trusted.add(i)
                    take(i, pieces)
                    done = True
                    break
                else:
                    why = "zeigt etwas anderes"
                # it covers what lies underneath: that is not on the screen and belongs in no image
                if not is_see_through(visible_windows[i]):
                    break
            if not done:
                stats.why.append(why)
                later.append((None, pieces))
    # there was nothing to see around it: only what has proved itself elsewhere in this screenshot
    # counts
    for front, pieces in later:
        if front is not None and front in trusted:
            take(front, pieces)
            continue
        if front is not None:
            stats.why.append("ringsum nichts zu sehen")
        for box_there in pieces:
            hatch(pixels[at(box_there)], covered[at(box_there)])
            stats.grey += int(covered[at(box_there)].sum())
    stats.windows = sum(image is not None for image in images.values())
    stats.grey_share = stats.grey / max(height * width, 1)
    return stats


def _grid(mask_there: np.ndarray, step: int) -> np.ndarray:
    out = np.zeros_like(mask_there)
    out[::step, ::step] = mask_there[::step, ::step]
    return out


class StageCover:
    """For exactly one screenshot (video_mode.Curtain.for_photo): where the stage painted before, it
    knows already; afterwards it asks again and clears up.
    """

    def __init__(self, underneath: Underneath, before: list, deadline_s: float) -> None:
        self.underneath, self.before, self.deadline_s = underneath, before, deadline_s
        self.stats: CoverStats | None = None

    def _boxes(self) -> list[tuple[int, int, int, int]]:
        after = self.underneath.where(self.deadline_s)
        # for the next look of the same loop (eyes.wait_until_still)
        everything, self.before = joined(self.before, after), after
        return everything

    def mask_only(self, shape: tuple[int, int], corner: tuple[int, int]) -> np.ndarray:
        """Only for comparing: these pixels do not count. That needs no image from underneath."""
        return cover_mask(shape, self._boxes(), *corner)

    def clear_up(
        self,
        bgra: Any,
        size: tuple[int, int],
        corner: tuple[int, int],
        windows: Iterable,
        is_blocked: Callable[[Any], bool],
    ) -> bytes:
        """The raw image without the stage.

        windows: the list from afterwards, is_blocked(window): it is blacked out.
        """
        underneath, boxes = self.underneath, self._boxes()
        try:
            pixels = np.frombuffer(bgra, np.uint8).reshape(size[1], size[0], 4).copy()
            stats = replace_stage(
                pixels,
                corner,
                boxes,
                [*windows, *underneath.images.desktop()],
                underneath.images,
                underneath.images.is_see_through,
                is_blocked,
            )
        # a window closed halfway, or there is not enough memory: then the old way, never half an
        # image
        except Exception as error:
            raise NoReplacementError(f"{type(error).__name__}: {error}"[:120]) from error
        underneath.last = self.stats = stats
        if stats.grey_share > TOO_MUCH:
            raise NoReplacementError(
                "zu viel bliebe grau: " + ", ".join(sorted(set(stats.why)))[:120]
            )
        return pixels.tobytes()


class Underneath:
    """Belongs to the curtain (video_mode.py).

    stage.ask({"art": "decke"}) answers with [(name, left, top, right, bottom), ...] in real pixels.
    """

    clock, sleep = staticmethod(time.monotonic), staticmethod(time.sleep)

    def __init__(self, stage: Any, images: WindowImages) -> None:
        self.stage, self.images = stage, images
        self.last: CoverStats | None = None
        # more windows of its own that are visible in recordings and must be in no image for Claude
        # (add-ons for example): each () -> [(name, left, top, right, bottom)]
        self.others: list = []

    def where(self, deadline_s: float, settled: bool = False) -> list[tuple]:
        """settled: only once what it changed just now has been painted as well.

        Otherwise what it took away in the same moment is still on the screen.
        """
        end = self.clock() + MOVE_S
        while (
            isinstance(
                answer := self.stage.ask({"art": "decke", "ruhig": settled}, deadline_s), dict
            )
            and answer.get("grund") == IS_MOVING
            and self.clock() < end
        ):
            # it is just changing the screen, for example to the card: in a moment it knows again.
            # Otherwise it would have to hide exactly when everybody is looking
            self.sleep(0.03)
        boxes = (
            answer.get("decke") if isinstance(answer, dict) and answer.get("ok") is True else None
        )
        if not isinstance(boxes, list):
            raise NoReplacementError(
                "die Bühne sagt nicht, wo sie malt: "
                + (
                    str(answer.get("grund") or "?")[:60]
                    if isinstance(answer, dict)
                    else "keine Antwort"
                )
            )
        return [
            (str(name), int(left), int(top), int(right), int(bottom))
            for name, left, top, right, bottom in (
                *boxes,
                *(entry for others_of in self.others for entry in others_of()),
            )
        ]

    def begin(self, deadline_s: float, settled: bool = True) -> StageCover:
        return StageCover(self, self.where(deadline_s, settled), deadline_s)


# -- Windows --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class _Desktop:
    hwnd: int
    title: str
    process: str
    left: int
    top: int
    right: int
    bottom: int
    minimized: bool = False


class WindowImages:
    """The whole image of a window, also where something lies on top: PrintWindow with
    PW_RENDERFULLCONTENT. Every call in a thread of its own with a deadline, because the program
    paints itself: if it hangs, the call would never come back.
    """

    DEADLINE_S, PAUSE_S = 0.35, 30.0
    TOO_LARGE = 12_000 * 8_000  # pixels; above that something is wrong

    def __init__(self, w: Any = None, clock: Callable[[], float] = time.monotonic) -> None:
        self.w, self.clock = w, clock
        self._without: dict[int, float] = {}  # hwnd -> until when it is not asked any more
        self._hanging: dict[int, threading.Thread] = {}
        if w is not None:
            self._prepare()

    def _prepare(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = self.w.user32
        self.ctypes, self.gdi = ctypes, ctypes.WinDLL("gdi32", use_last_error=True)
        self.shcore = ctypes.WinDLL("shcore")
        uint_pointer = ctypes.POINTER(wintypes.UINT)
        for lib, name, res, args in [
            (user32, "PrintWindow", wintypes.BOOL, [wintypes.HWND, wintypes.HDC, wintypes.UINT]),
            (user32, "GetDC", wintypes.HDC, [wintypes.HWND]),
            (user32, "ReleaseDC", ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
            (user32, "IsHungAppWindow", wintypes.BOOL, [wintypes.HWND]),
            (user32, "GetShellWindow", wintypes.HWND, []),
            (user32, "GetWindowLongPtrW", ctypes.c_ssize_t, [wintypes.HWND, ctypes.c_int]),
            (user32, "MonitorFromWindow", wintypes.HMONITOR, [wintypes.HWND, wintypes.DWORD]),
            (
                self.shcore,
                "GetDpiForMonitor",
                ctypes.c_long,
                [wintypes.HMONITOR, ctypes.c_int, uint_pointer, uint_pointer],
            ),
            (self.gdi, "CreateCompatibleDC", wintypes.HDC, [wintypes.HDC]),
            (self.gdi, "DeleteDC", wintypes.BOOL, [wintypes.HDC]),
            (self.gdi, "SelectObject", wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
            (self.gdi, "DeleteObject", wintypes.BOOL, [wintypes.HGDIOBJ]),
            (self.gdi, "GdiFlush", wintypes.BOOL, []),
            (
                self.gdi,
                "CreateDIBSection",
                wintypes.HBITMAP,
                [
                    wintypes.HDC,
                    ctypes.c_void_p,
                    wintypes.UINT,
                    ctypes.POINTER(ctypes.c_void_p),
                    wintypes.HANDLE,
                    wintypes.DWORD,
                ],
            ),
        ]:
            function = getattr(lib, name)
            function.restype, function.argtypes = res, args

    def is_see_through(self, window: Any) -> bool:
        """Can one look through this window?

        Overlays of graphics cards and games often lie empty over the whole screen.
        """
        if self.w is None:
            return False
        try:
            # WS_EX_LAYERED, TRANSPARENT, NOREDIRECTIONBITMAP
            return bool(
                self.w.user32.GetWindowLongPtrW(window.hwnd, -20) & (0x80000 | 0x20 | 0x200000)
            )
        except OSError:
            return False

    def desktop(self) -> list:
        """At the very bottom: the wallpaper with the icons."""
        if self.w is None:
            return []
        try:
            hwnd, rect = self.w.user32.GetShellWindow(), self.w.RECT()
            if not hwnd or not self.w.user32.GetWindowRect(hwnd, self.ctypes.byref(rect)):
                return []
            return [
                _Desktop(
                    hwnd,
                    "Program Manager",
                    "explorer.exe",
                    rect.left,
                    rect.top,
                    rect.right,
                    rect.bottom,
                )
            ]
        except OSError:
            return []

    def __call__(self, window: Any) -> WindowImage | None:
        hwnd, now = getattr(window, "hwnd", 0), self.clock()
        if not hwnd or self._without.get(hwnd, -1e9) > now:
            return None
        if (old := self._hanging.get(hwnd)) is not None:
            if old.is_alive():
                return None
            del self._hanging[hwnd]
        out: list = []

        def run() -> None:
            # a window that closed just now, or Windows gives no memory: then there is no image
            with contextlib.suppress(Exception):
                out.append(self._image(hwnd))

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(self.DEADLINE_S)
        if thread.is_alive():
            self._hanging[hwnd] = thread
        if not out or out[0] is None:
            self._without = {
                handle: until for handle, until in self._without.items() if until > now
            } | {hwnd: now + self.PAUSE_S}
            return None
        return out[0]

    @contextlib.contextmanager
    def _canvas(self, width: int, height: int) -> Iterator[tuple[int, int] | None]:
        """A bitmap in memory to print on: (its device context, the address of its pixels).

        None if Windows does not give one. Everything is released, whatever happens meanwhile.
        """
        ctypes, user32, gdi = self.ctypes, self.w.user32, self.gdi
        # BITMAPINFOHEADER, 32 bits, top row first (negative height)
        header = (ctypes.c_uint32 * 10)()
        header[0], header[1], header[2], header[3] = 40, width, (-height) & 0xFFFFFFFF, 1 | 32 << 16
        memory_dc = bitmap = previous = None
        bits = ctypes.c_void_p()
        try:
            screen_dc = user32.GetDC(None)
            try:
                memory_dc = gdi.CreateCompatibleDC(screen_dc)
                bitmap = gdi.CreateDIBSection(
                    screen_dc, ctypes.byref(header), 0, ctypes.byref(bits), None, 0
                )
            finally:
                if screen_dc:
                    user32.ReleaseDC(None, screen_dc)
            if memory_dc and bitmap and bits.value:
                previous = gdi.SelectObject(memory_dc, bitmap)
                yield memory_dc, bits.value
            else:
                yield None
        finally:
            if previous:  # a bitmap that is still selected cannot be deleted
                gdi.SelectObject(memory_dc, previous)
            if bitmap:
                gdi.DeleteObject(bitmap)
            if memory_dc:
                gdi.DeleteDC(memory_dc)

    def _image(self, hwnd: int) -> WindowImage | None:
        ctypes, user32, rect = self.ctypes, self.w.user32, self.w.RECT()
        if user32.IsHungAppWindow(hwnd) or not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if width < 1 or height < 1 or width * height > self.TOO_LARGE:
            return None
        with self._canvas(width, height) as canvas:
            if canvas is None:
                return None
            memory_dc, address = canvas
            if not user32.PrintWindow(hwnd, memory_dc, 2):  # PW_RENDERFULLCONTENT
                return None
            self.gdi.GdiFlush()
            memory = (ctypes.c_ubyte * (width * height * 4)).from_address(address)
            pixels = np.frombuffer(memory, np.uint8).reshape(height, width, 4).copy()
        # completely black: the program paints on the graphics card and gives nothing
        if not (pixels[::5, ::5, :3].any() or pixels[:, :, :3].any()):
            return None
        if self._is_unscaled(hwnd, pixels):
            return None
        return WindowImage(pixels, rect.left, rect.top)

    def _is_unscaled(self, hwnd: int, pixels: np.ndarray) -> bool:
        """Did the program print itself smaller than it is on the screen?

        Windows enlarges programs that do not know the scaling of their screen. If it gives the
        small original, that lies in the top left corner and the rest of the image is black.
        """
        user32, uint = self.w.user32, self.ctypes.c_uint
        across, down = uint(0), uint(0)
        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        failed = self.shcore.GetDpiForMonitor(
            monitor, 0, self.ctypes.byref(across), self.ctypes.byref(down)
        )
        window_dpi = user32.GetDpiForWindow(hwnd)
        if failed or not 0 < window_dpi < across.value:
            return False
        height, width = pixels.shape[:2]
        original_width = math.ceil(width * window_dpi / across.value)
        original_height = math.ceil(height * window_dpi / across.value)
        return not (pixels[original_height:, :, :3].any() or pixels[:, original_width:, :3].any())


def for_windows(stage: Any) -> Underneath | None:
    """None where there is no PrintWindow."""
    if sys.platform != "win32":
        return None
    from . import windows

    return Underneath(stage, WindowImages(windows))
