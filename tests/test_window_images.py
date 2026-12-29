"""Images of windows (underneath.py): every handle is released, a wrong image is not believed."""

# ruff: noqa: N802  the fake carries the names of Windows

import ctypes
from types import SimpleNamespace

import numpy as np
import pytest

from morph.desktop import underneath
from morph.desktop.windows import RECT

WIDTH, HEIGHT = 60, 40


class FakeWindows:
    """GetDC, PrintWindow and the GDI calls behind them, with a list of what is still held."""

    def __init__(self, paint=lambda pixels: pixels.fill(200), fails: str = "") -> None:
        self.paint, self.fails = paint, fails
        self.held: list[str] = []
        self.selected = "old bitmap"
        self.window_dpi = self.screen_dpi = 96
        self.memory = np.zeros((HEIGHT, WIDTH, 4), np.uint8)
        self.user32 = self.gdi = self.shcore = self
        self.RECT = RECT

    def _take(self, name: str) -> str | None:
        if self.fails == name:
            return None
        self.held.append(name)
        return name

    def GetDC(self, _hwnd):
        return self._take("screen dc")

    def ReleaseDC(self, _hwnd, dc):
        self.held.remove(dc)

    def CreateCompatibleDC(self, _dc):
        return self._take("memory dc")

    def DeleteDC(self, dc):
        self.held.remove(dc)

    def CreateDIBSection(self, _dc, _header, _usage, bits, _section, _offset):
        if self.fails == "CreateDIBSection raises":
            raise OSError("no memory")
        bits._obj.value = self.memory.ctypes.data
        return self._take("bitmap")

    def SelectObject(self, _dc, new):
        previous, self.selected = self.selected, new
        return previous

    def DeleteObject(self, bitmap):
        if self.selected != bitmap:  # Windows refuses to delete a selected one
            self.held.remove(bitmap)

    def GdiFlush(self):
        return 1

    def IsHungAppWindow(self, _hwnd):
        return 0

    def GetWindowRect(self, _hwnd, rect):
        rect._obj.right, rect._obj.bottom = WIDTH, HEIGHT
        return 1

    def PrintWindow(self, _hwnd, _dc, _flags):
        if self.fails == "PrintWindow raises":
            raise OSError("access violation")
        self.paint(self.memory)
        return 1

    def GetDpiForWindow(self, _hwnd):
        return self.window_dpi

    def MonitorFromWindow(self, _hwnd, _flags):
        return 1

    def GetDpiForMonitor(self, _monitor, _kind, x, y):
        x._obj.value = y._obj.value = self.screen_dpi
        return 0


def images_of(fake: FakeWindows) -> underneath.WindowImages:
    images = underneath.WindowImages()
    images.w = images.gdi = images.shcore = fake
    images.ctypes = ctypes
    return images


@pytest.mark.parametrize(
    "fails",
    [
        "",
        "PrintWindow raises",
        "CreateDIBSection raises",
        "screen dc",
        "memory dc",
        "bitmap",
    ],
)
def test_every_handle_is_released_whatever_fails(fails: str) -> None:
    fake = FakeWindows(fails=fails)
    images = images_of(fake)
    if fails.endswith("raises"):
        with pytest.raises(OSError):
            images._image(7)
    else:
        images._image(7)
    assert fake.held == []


def small_original(pixels: np.ndarray) -> None:
    pixels[: HEIGHT * 2 // 3, : WIDTH * 2 // 3] = 200


def test_an_original_that_windows_enlarges_on_the_screen_is_no_image_of_it() -> None:
    fake = FakeWindows(paint=small_original)
    fake.screen_dpi = 144
    assert images_of(fake)._image(7) is None


def test_the_same_image_counts_where_nothing_is_enlarged() -> None:
    assert images_of(FakeWindows(paint=small_original))._image(7) is not None


def test_an_enlarged_image_counts_if_it_fills_the_window() -> None:
    fake = FakeWindows()
    fake.screen_dpi = 144
    assert images_of(fake)._image(7) is not None


def test_a_dark_window_with_a_single_bright_pixel_is_an_image() -> None:
    fake = FakeWindows(paint=lambda pixels: pixels.__setitem__((3, 3), 255))
    assert images_of(fake)._image(7) is not None


def white_window(with_text: bool) -> tuple[np.ndarray, SimpleNamespace, underneath.CoverStats]:
    """A window that gives a plain white image; the figure stands on it at (200, 200)."""
    screen = np.full((600, 900, 4), 255, np.uint8)
    if with_text:  # far away from the figure, and below it
        screen[40:50, 40:300, :3] = 0
    screen[200:300, 200:300, :3] = (201, 217, 95)
    window = SimpleNamespace(left=0, top=0, right=900, bottom=600, minimized=False)
    image = underneath.WindowImage(np.full((600, 900, 4), 255, np.uint8), 0, 0)
    stats = underneath.replace_stage(
        screen, (0, 0), [(200, 200, 300, 300)], [window], lambda _: image
    )
    return screen, window, stats


def test_a_window_that_has_not_painted_yet_does_not_hide_what_is_under_the_figure() -> None:
    """Around the figure the screen is white as well, so the strip alone would prove it."""
    screen, _, stats = white_window(with_text=True)
    assert stats.grey > 0 and stats.why == ["zeigt etwas anderes"]
    assert tuple(screen[250, 250, :3]) in {underneath.GREY, underneath.HATCHING}


def test_a_window_that_really_is_plain_counts() -> None:
    screen, _, stats = white_window(with_text=False)
    assert stats.grey == 0 and (screen[:, :, :3] == 255).all()
