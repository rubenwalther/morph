"""Image size for Claude, and converting between image and screen (real pixels)."""

from __future__ import annotations

import math
from dataclasses import dataclass

# The limits of the high resolution would be 2576 and 4784. 1932 and 2800 let 1920x1080 through
# unchanged.
MAX_EDGE, MAX_TOKENS = 1932, 2800
# For the screenshots ([gehirn] bild_tokens): 3440x1440 becomes 1708x715 (1586 tiles instead of 2001
# at 1932x809), 1920x1080 becomes 1484x835. Fewer tokens per image, and every image stays in the
# conversation and is read again in every round.
IMAGE_TOKENS = 1600
TOKEN_LIMITS = (400, 4784)


def image_tokens(value: object) -> int:
    """Setting [gehirn] bild_tokens, clamped to sensible limits; nonsense gives the default."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return IMAGE_TOKENS
    return int(min(max(value, TOKEN_LIMITS[0]), TOKEN_LIMITS[1]))


def resized_size(
    width: int, height: int, max_edge: int = MAX_EDGE, max_tokens: int = MAX_TOKENS
) -> tuple[int, int]:
    """From the Anthropic documentation (vision-coordinates), unchanged except for the defaults."""

    def fits(w: float, h: float) -> bool:
        return (
            math.ceil(w / 28) * 28 <= max_edge
            and math.ceil(h / 28) * 28 <= max_edge
            and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens
        )

    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


@dataclass(frozen=True)
class ScreenView:
    """A screen and its reduced image."""

    left: int
    top: int
    width: int
    height: int
    image_width: int
    image_height: int

    @classmethod
    def of(
        cls, left: int, top: int, width: int, height: int, max_tokens: int = MAX_TOKENS
    ) -> ScreenView:
        return cls(left, top, width, height, *resized_size(width, height, max_tokens=max_tokens))

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        x = min(max(float(x), 0.0), self.image_width - 1)
        y = min(max(float(y), 0.0), self.image_height - 1)
        return (
            self.left + min(round(x * self.width / self.image_width), self.width - 1),
            self.top + min(round(y * self.height / self.image_height), self.height - 1),
        )

    def to_image(self, x: float, y: float) -> tuple[int, int]:
        return (
            round((x - self.left) * self.image_width / self.width),
            round((y - self.top) * self.image_height / self.height),
        )

    def contains(self, x: float, y: float) -> bool:
        return self.left <= x < self.left + self.width and self.top <= y < self.top + self.height
