"""Switching experiments on and off while Morph is running."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from ..common import configuration
from ..overlay.board_spot import is_video
from .api_keys import SECOND, read_key

if TYPE_CHECKING:
    from ..chats.chat_connection import ChatConnection
    from ..common.configuration import Config
    from ..common.experiments import ExperimentOffers
    from ..language.offers import Offers


class FeatureSwitches:
    """Loads or unloads a feature when its setting changes."""

    def set_up_watching(self) -> None:
        """Settings [versuche] zuschauen and ohne_blinzeln: at the start and after every change.

        Switched off, nothing of it is loaded.
        """
        on, before = configuration.experiment_on(self.config, "zuschauen"), self.watcher is not None
        if on or before:
            from ..tasks.watching import switch

            switch(self, on)
        # the prewarmed Claude Code still knows the old list of tools
        if on != before and getattr(self, "ways", None):
            self.warm_up()
        if not configuration.experiment_on(self.config, "ohne_blinzeln"):
            self.curtain.underneath = None
        elif self.curtain.underneath is None:
            from ..desktop.underneath import for_windows

            self.curtain.underneath = for_windows(self.stage)

    @property
    def not_yet_on(self) -> ExperimentOffers:
        """What Morph can do and what is still switched off (experiments.py)."""
        if getattr(self, "_not_yet_on", None) is None:
            from ..common.experiments import ExperimentOffers

            self._not_yet_on = ExperimentOffers(self)
        return self._not_yet_on

    @property
    def chat(self) -> ChatConnection:
        """Connecting with a Claude chat (chat_connection.py)."""
        if getattr(self, "_chat", None) is None:
            from ..chats.chat_connection import ChatConnection

            self._chat = ChatConnection(self)
        return self._chat

    # -- building together (building_together.py, experiment)
    # ---------------------------------------------
    def _load_building_together(self, config: Config) -> None:
        """Only with [versuche] austausch: otherwise the tool does not exist, not a word of it goes
        to Claude, and the file is not loaded.
        """
        from ..tools import tool_list

        on = configuration.experiment_on(config, "austausch")
        tool_list.switch_building_together(on)
        self.tools.features.building_together = None
        if on:
            from ..tasks.building_together import BuildingTogether

            self.tools.features.building_together = BuildingTogether(self.tools)
            self.tools.features.building_together.connect(self)

    def set_up_building_together(self) -> None:
        """The switch in the settings: holds from the next task on.

        The waiting Claude Code still knows the old tools and is replaced.
        """
        self._load_building_together(self.config)
        brain = getattr(self, "ways", {}).get("abo")
        if brain is None or not hasattr(brain, "write_instructions"):
            return

        def restart() -> None:
            brain.write_instructions()
            brain.discard()
            self.warm_up()

        threading.Thread(target=restart, daemon=True).start()

    def set_up_one_step_further(self) -> None:
        """Setting [versuche] von_selbst: "Open the video" also means playing it and making it large
        (one_step_further.py). Holds from the next task on.
        """
        self.tools.features.one_step_further = None
        if configuration.experiment_on_request(self.config, "von_selbst"):
            from ..language.one_step_further import OneStepFurther

            self.tools.features.one_step_further = OneStepFurther()

    suggestions = None  # offers.Offers
    _offers = None

    @property
    def offers(self) -> Offers:
        """May Morph offer something right now (offers.Offers.may_offer)?

        That holds for every offer, also with [versuche] vorschlagen = false.
        """
        if self._offers is None:
            from ..language.offers import Offers

            self._offers = Offers(self)
        return self._offers

    def set_up_suggestions(self) -> None:
        """Setting [versuche] vorschlagen: after a task Morph offers what fits right now
        (offers.py).

        Off: no tool, not a word to Claude; only the pause still holds, for the other offers.
        """
        from ..language import offers
        from ..tools import tool_list

        on, version = (
            configuration.experiment_on(self.config, "vorschlagen"),
            tool_list.LIST_VERSION[0],
        )
        if self._offers is None:
            self._offers = offers.Offers(self, configuration.data_folder())
        if on and self.suggestions is None:
            self.suggestions = self.tools.features.suggestions = self.offers
            tool_list.switch_tool(offers.TOOL, True)
        elif not on:
            self.suggestions = self.tools.features.suggestions = None
            tool_list.switch_tool({"name": "vorschlag"}, False)
        # the prewarmed Claude Code still knows the old list
        if version != tool_list.LIST_VERSION[0] and getattr(self, "ways", None):
            self.warm_up()

    def set_up_learning(self) -> None:
        """Setting [lernen]: switch the experiments nachlesen, papier and umstellen on or off, at
        the start and at once when changed.

        Switched off, one costs nothing: it is not loaded, has no thread, and Claude learns nothing
        about it.
        """
        from ..tools import tool_list

        tools, folder, version = self.tools, configuration.data_folder(), tool_list.LIST_VERSION[0]
        on = {
            what: configuration.learning_on(self.config, what)
            for what in ("nachlesen", "papier", "umstellen")
        }
        if on["nachlesen"] and tools.features.web_lookup is None:
            from ..brain import web_lookup

            tools.features.web_lookup = web_lookup.WebLookup(
                tools,
                self.config,
                folder,
                way=lambda: self.way,
                charge=self.cost_book.add,
                say=self._speak,
                key=lambda: read_key(
                    SECOND
                    if self.config["gehirn"].get("konto") == configuration.SECOND_ACCOUNT
                    else "anthropic"
                ),
            )
            tool_list.switch_tool(web_lookup.TOOL, True)
        elif not on["nachlesen"] and tools.features.web_lookup is not None:
            tools.features.web_lookup = None
            tool_list.switch_tool({"name": "nachlesen"}, False)
        if on["papier"] and tools.features.papers is None:
            from ..content.papers import Papers

            tools.features.papers = Papers(tools, folder)
        elif not on["papier"] and tools.features.papers is not None:
            tools.features.papers.close()
            tools.features.papers = None
        tool_list.switch_papers(on["papier"])
        if on["umstellen"] and self.self_adjusting is None:
            from ..tasks.self_adjusting import SelfAdjusting

            self.self_adjusting = tools.features.self_adjusting = SelfAdjusting(self, folder)
        elif not on["umstellen"]:
            self.self_adjusting = tools.features.self_adjusting = None
        tool_list.extend_settings(on["umstellen"])
        # the prewarmed Claude Code still knows the old list
        if version != tool_list.LIST_VERSION[0] and getattr(self, "ways", None):
            self.warm_up()

    def set_up_writing(self) -> None:
        """Setting [versuche] datei_schreiben: at the start and after every change.

        Off: Claude knows nothing about it and takes the editor again.
        """
        from ..content.files import switch_writing

        switch_writing(configuration.experiment_on(self.config, "datei_schreiben"))

    def set_up_pointing(self) -> None:
        """Setting [versuche] zeigen: at the start and after every change.

        Off: Claude knows nothing about it and only says its answer.
        """
        from ..tools.tool_list import switch_pointing

        switch_pointing(configuration.experiment_on(self.config, "zeigen"))

    def _board_is_fixed(self) -> bool:
        """In video mode and during a presentation (full screen, but no film) the board does not
        look for a place, it stands at the usual one.
        """
        return (
            bool(getattr(getattr(self, "curtain", None), "is_on", False))
            or bool(self.windows.full_screen())
            and not is_video(self.hands.front_target())
        )

    def set_up_board_layout(self) -> None:
        """Setting [buehne] tafel_ordnet: the content of a board arranges itself by its room
        (board_arrangement.py), and Claude writes details for the large one.
        """
        from ..tools.tool_list import switch_details

        self.tools.options.arranges_board = on = configuration.is_switched_on(
            self.config, "buehne.tafel_ordnet"
        )
        switch_details(on)

    addons = None  # addons.Addons while [addons] an is on

    def set_up_addons(self) -> None:
        """Setting [addons] an: at the start and after every change.

        Off: nothing of it is loaded, no tool, no thread.
        """
        on = configuration.addons_on(self.config)
        if on is (self.addons is not None):
            return
        if on:
            from ..addon_host.addons import Addons, switch_tool

            self.addons = self.tools.features.addons = Addons(
                self, configuration.data_folder() / "addons.json"
            )
            self.stage.on_where = self.addons.figure_at
            self.tools.files.folder_view = self.addons.view
        else:
            from ..addon_host.addons import switch_tool

            old, self.addons, self.tools.features.addons = self.addons, None, None
            self.tools.files.folder_view = None
            if old is not None:
                old.halt("ausgeschaltet")
        switch_tool(self.addons)
