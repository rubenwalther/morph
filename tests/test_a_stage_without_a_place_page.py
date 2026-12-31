"""On the real page: a stage that has not been put anywhere yet shows nothing.

The window for cards starts with a task and gets its place only with its first card. On 2026-12-30 a
second figure stood on the screen once while it was starting.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import buehne_im_browser as stage_in_browser  # noqa: E402
from test_bedienung_seite import browser  # noqa: E402, F401

SHOWN = "() => +getComputedStyle(document.body).opacity"


class WithoutPlace(stage_in_browser.ImBrowser):
    """The page as it is loaded, before anybody has said where it lies."""

    def send(self, **message):
        self.waiting = [*getattr(self, "waiting", []), message]


def test_it_shows_nothing_until_it_is_put_on_a_screen(browser):  # noqa: F811
    stage = WithoutPlace(browser)
    stage.warte(300)
    assert stage.js(SHOWN) == 0
    for message in stage.waiting:
        assert stage.js(SHOWN) == 0
        super(WithoutPlace, stage).send(**message)
        if message["art"] == "schirm":
            break
    stage.warte(300)
    assert stage.js(SHOWN) == 1
    stage.zu()
