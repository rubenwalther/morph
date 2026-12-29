"""Pieces of the answers that tool calls send back to Claude."""

from __future__ import annotations

import base64

# What Claude gets back: text, or blocks of text and images
Content = str | list[dict]
# What a tool returns: the content, and whether it acted, so that a new image is needed
Answer = tuple[Content, bool]

EARLIER_ERROR = "Not executed: an earlier action in this turn failed."


def image_block(jpeg: bytes) -> dict:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/jpeg",
            "data": base64.b64encode(jpeg).decode(),
        },
    }
