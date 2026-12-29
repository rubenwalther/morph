"""The way to Claude: API or subscription, warming up, and reading along early."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from ..app import installation
from ..common import configuration
from ..common.texts import T, current_language, translate
from .api_keys import build_client, read_key
from .console import say

if TYPE_CHECKING:
    from ..brain.api_brain import TaskResult


class BrainConnection:
    """Keeps a connection to Claude ready and changes it on request."""

    def compare_models(self) -> str:
        """Measure the models against each other for "Compare your models" (model_comparison.py).

        It runs in the thread of the task: "Stop" cancels it, and what has been measured is shown
        all the same.
        """
        if self.way != "abo":
            return T("vergleich.nur_abo")
        from ..brain import model_comparison as comparison
        from ..brain.subscription_brain import SubscriptionBrain

        count = (
            sum(
                1
                for row in comparison.SERIES
                for test_task in comparison.TASKS
                if row[1] == "low" or test_task.kind in comparison.DEMANDING
            )
            * comparison.ROUNDS
        )
        self.reply(T("vergleich.los", n=count, min=round(count * (comparison.READY_S + 8) / 60)))
        self.ways["abo"].discard()  # its waiting Claude Code would only take memory away
        tools, reason = self.tools, T("angehalten")
        jpeg = tools.new_image()
        try:
            values = comparison.measure(
                self.config,
                configuration.data_folder(),
                self.stop,
                jpeg,
                tools.view,
                lambda *args: SubscriptionBrain(*args, claude=self.ways["abo"].claude),
                current_language(),
                report=lambda number, total: self.bubble(
                    T("vergleich.stand", nr=number, von=total)
                ),
            )
        except Exception as error:  # noqa: BLE001 - not signed in, quota empty, Claude Code missing
            values, reason = [], translate(str(error))
        if not values:
            return T("vergleich.keine_werte", grund=reason)
        for value in values:
            self.log.write(
                "vergleich",
                modell=value.model,
                stufe=value.level,
                art=value.kind,
                bis_aktion_s=value.until_s,
                sekunden=value.total_s,
                gegenwert_usd=round(value.worth, 5),
                gut=value.is_right,
            )
        lines = comparison.table(values, T("vergleich.kopf").split("|"))
        for line in lines:
            say("  " + "  ".join(f"{cell:<13}" for cell in line))
        try:
            tools._w_zeichne(
                [
                    {"form": "tafel", "text": T("vergleich.titel")},
                    {"form": "tabelle", "zeilen": lines},
                ],
                dauer_s=600,
            )
        except Exception as error:  # noqa: BLE001 - the numbers are in the window and in the log
            self.log.write("fehler_zeichnen", grund=repr(error)[:200])
        parts = [
            T(f"vergleich.teil.{task_kind}", name=best[0], s=f"{best[1]:.1f}")
            for task_kind in comparison.KINDS
            if (best := comparison.best(values, task_kind))
        ]
        return (
            T("vergleich.satz", teile=", ".join(parts), n=len(values))
            if parts
            else T("vergleich.ohne_sieger", n=len(values))
        )

    def api_is_ready(self) -> bool:
        """Is there an API key?

        If it was missing at the start (subscription or local), the vault is looked at again each
        time: stored with "uv run morph schluessel anthropic", it counts without a restart.
        """
        if self.client is None:
            try:
                self.client = build_client(self.config)
            # vault not readable: as if there were no key, the reason is in the log
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler_schluessel", grund=repr(error)[:200])
            if self.client is not None and "api" in getattr(self, "ways", {}):
                self.ways["api"].client = self.client
        return self.client is not None

    def connection_missing(self) -> bool:
        """Did Morph start without a connection to Claude, and is it still missing?

        It is set up in the conversation, in the settings or in PowerShell: therefore it looks each
        time.
        """
        if (
            self.missing_connection
            and installation.missing_setup(self.config.values, read_key) is None
        ):
            self.missing_connection = None
            self.api_is_ready()
        return bool(self.missing_connection)

    def switch_way(self, target: str) -> None:
        if target == "abo" and "abo" not in self.ways:
            from ..brain.subscription_brain import SubscriptionBrain

            self.ways["abo"] = SubscriptionBrain(
                self.tools,
                self.config,
                self.log,
                configuration.data_folder(),
                report=self.tools.activity.thought,
            )
            self.ways["abo"].on_thinking = getattr(self, "_show_thoughts", None)
            self.ways["abo"].stream, self.ways["abo"].on_quota = self.stream, self._remember_quota
        if target == "lokal" and "lokal" not in self.ways:
            from ..brain.local_brain import LocalBrain

            self.ways["lokal"] = LocalBrain(
                self.tools,
                self.config,
                self.log,
                report=lambda sentence: self.stage.send({"art": "sage", "text": sentence}),
            )
        old = self.brain
        self.way, self.brain = target, self.ways[target]
        self.config["gehirn"]["weg"] = target  # "Take Opus" means another one depending on the way
        self.brain.history = old.history  # the context moves along
        configuration.save_value(configuration.ROOT / "einstellungen.toml", "gehirn", "weg", target)
        self.log.write("weg", ziel=target)
        if target != "abo" and "abo" in self.ways:
            # a waiting Claude Code without the subscription way is only ballast
            self.ways["abo"].discard()
        # otherwise it would stay on the graphics card for another 15 minutes
        if target != "lokal" and "lokal" in self.ways:
            threading.Thread(target=self.ways["lokal"].unload, daemon=True).start()
        self.warm_up()

    # a Claude Code in store that started before the sign-in would know nothing of it: until the
    # next answer every task starts a new one
    _signed_out = False

    def _remember_connection(self, result: TaskResult) -> None:
        """After every task: did Claude really answer, or is Claude Code not signed in?"""
        if result.kind == "fertig" and result.rounds:
            self._signed_out = False
        elif (
            self.way == "abo"
            and result.kind == "fehler"
            and installation.is_signed_out(self.config.values, result.text)
        ):
            self._signed_out = True
            self.ways["abo"].discard()
        self.introduction.after_task(result)

    def warm_up(self) -> None:
        """On the subscription way: start the next Claude Code already now, in the background.

        Whether the waiting really uses nothing of the quota still has to be checked on the PC
        (subscription_brain.py).

        After the start, after every task and after a change of model, account or depth of thinking.
        """
        if (
            getattr(self, "way", "api") != "abo"
            or "abo" not in getattr(self, "ways", {})
            or self._signed_out
        ):
            return
        # little memory: rather wait a moment than keep a Claude Code in store
        if not self._memory_is_fine():
            return
        brain = self.ways["abo"]

        def start() -> None:
            try:
                brain.warm_up()
                # and a second one; only when the first is loaded, so that it does not slow it down
                if self._ahead_is_on() and hasattr(brain, "think_ahead"):
                    time.sleep(max(brain.loading_left_s(), 0.0))
                    if self.way == "abo" and self._memory_is_fine() and not self.is_busy():
                        brain.warm_up(reserve=True)
            # warming up is only speed: an error must never hold up anything else
            except Exception as error:  # noqa: BLE001
                self.log.write("vorwaermen_fehler", grund=repr(error)[:200])

        threading.Thread(target=start, daemon=True).start()

    def _memory_is_fine(self) -> bool:
        return getattr(getattr(getattr(self, "memory", None), "last", None), "ram", "gut") == "gut"

    # -- thinking ahead (read_ahead.py): Claude already reads while the user is still speaking
    # --------
    def _ahead_is_on(self) -> bool:
        return self.config["gehirn"].get("vorausdenken", True) is not False

    def can_think_ahead(self) -> bool:
        """Asked by the ear while somebody is speaking: may Claude begin to read?

        Only on the subscription, if nothing is running and the sentence can become an ordinary
        task. While getting to know the user only when the first task is due: there it says where
        the images go, and before that their sentences are answers, not tasks.
        """
        if (
            (introduction := getattr(self, "_introduction", None)) is not None
            and introduction.is_running
            and introduction.step != "auftrag"
            or (first_try := getattr(self, "_first_try", None)) is not None
            and (first_try.is_visible or first_try.owes_picture_note)
        ):
            return False
        brain = getattr(self, "ways", {}).get("abo") if getattr(self, "way", "") == "abo" else None
        if (
            brain is None
            or not self._ahead_is_on()
            or not brain.can_think_ahead()
            or self.is_busy()
            or getattr(self, "_ended", False)
        ):
            return False
        return not (
            self.approval_card.open
            or self.plan is not None
            or getattr(self, "recording", None) is not None
            or self.circles.has_any()
            or self.is_persistent()
            or self.chat.needs_cards()
            or not self._memory_is_fine()
        )

    def think_ahead(self, number: int | None = None) -> bool:
        """The sentence surely counts for Morph, and somebody is still speaking: Claude already gets
        everything except the sentence. Returns at once.
        """
        if not self.can_think_ahead():
            return False
        threading.Thread(target=self.ways["abo"].think_ahead, daemon=True).start()
        return True

    def drop_thinking_ahead(self, reason: str) -> None:
        if (brain := getattr(self, "ways", {}).get("abo")) is not None and hasattr(
            brain, "drop_attempt"
        ):
            brain.drop_attempt(reason)
