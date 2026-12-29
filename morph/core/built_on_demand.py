"""Parts of Morph that are built when they are needed for the first time."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..common import configuration

if TYPE_CHECKING:
    from ..app.app_feed import AppFeed
    from ..app.first_try import FirstTry
    from ..app.introduction import Introduction
    from ..language.no_modes import NoModes
    from ..language.once_more import OnceMore
    from ..overlay.controls import Controls
    from ..tasks.everyday import Everyday
    from ..tasks.long_work import LongWork


class BuiltOnDemand:
    """Gives access to these parts, each of them built once."""

    @property
    def everyday(self) -> Everyday:
        """Noted sentences, offers ("yes" instead of saying it all again), questions back and
        questions about Morph itself (everyday.py).
        """
        if getattr(self, "_everyday", None) is None:
            from ..tasks.everyday import Everyday

            self._everyday = Everyday(self)
        return self._everyday

    @property
    def once_more(self) -> OnceMore:
        """What "Do that again" and "As before" mean (once_more.py)."""
        from ..language.once_more import OnceMore

        return getattr(getattr(self, "tools", None), "once_more", None) or OnceMore()

    @property
    def introduction(self) -> Introduction:
        """The first start as a conversation, and "Set yourself up again" (introduction.py)."""
        if getattr(self, "_introduction", None) is None:
            from ..app.introduction import Introduction

            self._introduction = Introduction(
                self,
                configuration.data_folder() / "kennenlernen.json",
                lambda image: self.for_app.send_introduction(image),
            )
        return self._introduction

    @property
    def first_try(self) -> FirstTry:
        """The very first start in the app: three steps to click before anybody has to speak
        (first_try.py).
        """
        if getattr(self, "_first_try", None) is None:
            from ..app.first_try import FirstTry

            self._first_try = FirstTry(self, configuration.data_folder() / "erstprobe.json")
        return self._first_try

    @property
    def for_app(self) -> AppFeed:
        """What the window of the app shows and what a click in it does (app_feed.py)."""
        if getattr(self, "_for_app", None) is None:
            from ..app.app_feed import AppFeed

            self._for_app = AppFeed(self)
        return self._for_app

    @property
    def no_modes(self) -> NoModes:
        if getattr(self, "_no_modes", None) is None:
            from ..language.no_modes import NoModes

            self._no_modes = NoModes(self)
        return self._no_modes

    @property
    def controls(self) -> Controls:
        """Everything that also works with the mouse: clicks on the stage, typing, and whether Morph
        listens (controls.py).
        """
        if getattr(self, "_controls", None) is None:
            from ..overlay.controls import Controls

            self._controls = Controls(self)
        return self._controls

    @property
    def long_work(self) -> LongWork:
        """Long tasks, recognised by themselves, and "Keep at it" (long_work.py)."""
        if getattr(self, "_long_work", None) is None:
            from ..tasks.long_work import LongWork

            self._long_work = LongWork(self)
        return self._long_work
