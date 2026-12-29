"""Helpers that work in browser windows of their own (see swarm.py)."""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from ..common import configuration
from ..common.texts import T, current_language, translate
from ..safety.card_exemptions import LIKE_KEY
from .api_keys import key_instructions, read_key
from .console import result_name, say

if TYPE_CHECKING:
    from pathlib import Path

    from ..helpers.swarm import Leader
    from ..helpers.swarm_gemini import GeminiAdapter
    from ..overlay.stage import Stage

# cards of the helpers while the user is there: a countdown of 1 second instead of a waiting card,
# with every model (the helpers only work in their own Chromium without any sign-in). Paying,
# passwords and blocked pages stay forbidden.
HELPER_COUNTDOWN_S = 1.0


class ChipStage:
    """The stage for the helpers: their status chips ("Helfer 2", "liest ...") are written in
    German.

    In English this wrapper translates them (texts.translate), everything else goes through
    unchanged.
    """

    def __init__(self, buehne: Stage) -> None:
        self._buehne = buehne

    def send(self, message: dict) -> None:
        if message.get("art") == "chips" and current_language() == "en":
            message = {
                **message,
                "chips": [
                    {
                        **chip,
                        "name": translate(str(chip.get("name", ""))),
                        "text": translate(str(chip.get("text", ""))),
                    }
                    if isinstance(chip, dict)
                    else chip
                    for chip in message.get("chips") or []
                ],
            }
        self._buehne.send(message)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._buehne, name)


class BrowserHelpers:
    """Starts the helpers, places their windows and asks the user for them."""

    # -- helpers that work in the browser at the same time (swarm.py) ------------------
    def helper_leader(self) -> Leader:
        if self._swarm_leader is None:
            from ..helpers.swarm import Leader

            self._swarm_leader = Leader(
                lambda: self.client,
                self.config,
                self.cost_book,
                self.config.rules,
                self.stop,
                self.log,
                ask=self._ask_for_helper,
                stage=ChipStage(self.stage),
                screens=self._screens,
                place_window=self._place_helper,
                announcement=self._announce_helpers,
                cli=self._helpers_claude_code,
                gemini=self._gemini_adapter,
                fixed_screen=self.tools.fixed_screen,
            )
            self._swarm_leader.where, self._swarm_leader.announced = (
                self._where_window_is,
                configuration.data_folder() / "schwarm" / "angesagt.txt",
            )
        return self._swarm_leader

    def _where_window_is(self, hwnd: int) -> tuple[int, int, int, int] | None:
        """The visible frame of a window in real pixels, None: closed or minimised."""
        user32 = self.windows.user32
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return None
        frame = self.windows.visible_frame(hwnd)
        return frame.left, frame.top, frame.right, frame.bottom

    def _helpers_without_key(self) -> str | None:
        """The helpers need the key over the API: the sentence for it before a Chromium starts,
        otherwise None.
        """
        from ..helpers.swarm import WAYS

        raw = self.config.values.get("schwarm") or {}
        way = raw.get("weg", "api") if isinstance(raw, dict) else "api"
        if (way if way in WAYS else "api") != "api" or self.api_is_ready():
            return None
        from ..brain.subscription_brain import find_claude

        # Morph works with the subscription anyway: then the helpers do too, instead of not starting
        # at all
        if self.way == "abo" and find_claude():
            self.helpers_way("abo")
            self.bubble(T("schwarm.nimmt_abo"))
            say("  " + T("schwarm.nimmt_abo"))
            return None
        say("  " + key_instructions(self.config) + T("kon.schwarm_ohne"))
        return T("schwarm.kein_schluessel")

    def run_helpers(
        self, task: str, helpers: int = 4, parts: list | None = None, keep_open: bool = False
    ) -> str:
        """For the tool `schwarm`.

        parts: Claude has divided the work itself ({titel, auftrag, start_url}). keep_open: the
        windows stay afterwards. The helpers think over the way from [schwarm] weg (API,
        subscription or Gemini), whatever way Morph itself is using.
        """
        missing = self._helpers_without_key()
        if missing:
            return missing
        if self.way != "api":
            # subscription and local book nothing: the limit per task then holds for the helpers
            # alone
            self.cost_book.new_task()
        from ..helpers.swarm import parts_from

        result = self.helper_leader().run(
            task,
            helpers,
            parts=parts_from(parts or [], self.config.rules),
            with_summary=False,
            keep_open=keep_open,
        )
        say(
            T(
                "kon.schwarm_ergebnis",
                art=result_name(result.kind),
                n=len(result.parts),
                s=result.seconds,
                usd=f"{result.usd:.3f}",
            )
        )
        return result.for_claude()

    def _ask_for_helper(
        self, action: str, target: str, content: str, must_wait: bool = False
    ) -> bool:
        """Ask for a helper, from its thread; the leader makes sure that only one card is open.

        While the user is there, a countdown of 1 second with every model: cancel with Escape, the
        talk key or the Pause key. The mouse cancels nothing, the helpers do not need it. Otherwise
        the card waits: if the user has said or typed nothing with the key for two minutes, and
        always when it would also wait on the PC (only_card: "always listen", wake word, long task,
        connected chat).

        must_wait: deleting, installing and suspicious addresses always wait for the yes, also with
        helpers; ordinary addresses do not ask there at all (gatekeeper._check_address). Action and
        reason come from the helpers in German (texts.card_texts); when typing, the content is the
        text itself.
        """
        import re

        from ..common.texts import card_texts

        what, where = re.sub(r"^Helfer \d+: ", "", action), "helfer"
        action, content = (
            card_texts(action, "", content)
            if not what.startswith("Tippen")
            else (card_texts(action, content)[0], content)
        )
        long_task = getattr(self, "long_task", None)
        # long task: a no counts until the end, for all helpers
        if long_task is not None and long_task.already_refused(what, where):
            return False
        if must_wait or self.only_card() or not self._is_present():
            # if the user is surely watching, it goes on right after the yes, as with every other
            # card
            easy = (
                {"easy": True}
                if self._is_present() and getattr(self.tools, "_easy", lambda: False)()
                else {}
            )
            agreed = self.approval_card.ask(action, target, content, **easy)
            # a yes only comes with the key or typed: the user is there, the next steps need no card
            if agreed:
                self._last_seen = time.monotonic()
        else:
            agreed = self.approval_card.countdown(
                action, target, content, lambda: False, seconds=HELPER_COUNTDOWN_S
            )
        # "No, take the other one": the helper cannot ask, Morph does it afterwards
        if not agreed and (wish := getattr(self.approval_card, "wish", "")):
            # perhaps said with Morph's name: what needs the real key never works this way
            self.everyday.note_for_later(wish, LIKE_KEY)
        if not agreed and long_task is not None:
            long_task.refuse(what, where, getattr(self.approval_card, "reason", "") or "nein")
        self.hand.release()
        return agreed

    def _helpers_claude_code(self) -> tuple[list[str] | None, Path, str]:
        """For the helpers over the subscription: Claude Code, data folder, account (like the
        subscription way of Morph).
        """
        from ..brain.subscription_brain import find_claude

        return (
            find_claude(),
            configuration.data_folder(),
            self.config["gehirn"].get("konto", "privat"),
        )

    @staticmethod
    def _gemini_adapter(model: str) -> GeminiAdapter:
        from ..helpers.swarm_gemini import GeminiAdapter

        key = read_key("gemini")
        if not key:
            raise OSError("Kein Gemini-Schlüssel")
        return GeminiAdapter(key, model)

    def helpers_way(self, way: str) -> str:
        """Fixed command "Helpers over the subscription" / "over the API" / "with Gemini" / "with
        Antigravity". Returns the sentence for the user.
        """
        from ..helpers.swarm import AGY_SENTENCE

        if way == "agy":
            return AGY_SENTENCE
        if way == "abo":
            from ..brain.subscription_brain import find_claude

            if not find_claude():
                return T("schwarm.weg.claude_fehlt")
        if way == "api" and not self.api_is_ready():
            say("  " + key_instructions(self.config))
            return T("schwarm.weg.api_fehlt")
        if way == "gemini":
            import importlib.util

            if (
                importlib.util.find_spec("google") is None
                or importlib.util.find_spec("google.genai") is None
            ):
                from ..app.app import installed_extras, sync_command

                say(
                    T(
                        "kon.gemini_paket",
                        befehl=" ".join(
                            sync_command("uv", sorted(set(installed_extras()) | {"gemini"}))
                        ),
                    )
                )
                return T("schwarm.weg.gemini_paket")
            if not read_key("gemini"):
                say(T("kon.gemini_schluessel"))
                return T("schwarm.weg.gemini_schluessel")
        if (self.config.values.get("schwarm") or {}).get("weg", "api") == way:
            return T("schwarm.weg.schon")
        self.config.values.setdefault("schwarm", {})["weg"] = way
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "schwarm", "weg", way
        ):
            say(T("kon.tabelle_fehlt", tabelle="schwarm"))
        self.log.write("einstellung", art="schwarm_weg", wert=way)
        return T(f"schwarm.weg.{way}")

    def helpers_model(self, name: str) -> str:
        """Fixed command "Helpers with Haiku" / "with Sonnet" / "with Opus": what they think with,
        remembered in [schwarm] modell.

        Dividing and summing up stay with the main model. Returns the sentence for the user.
        """
        from ..helpers.swarm import MODEL_NAMES, amount, budget_for, rounds_for

        model = MODEL_NAMES[name]
        self.config.values.setdefault("schwarm", {})["modell"] = model
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "schwarm", "modell", model
        ):
            say(T("kon.tabelle_fehlt", tabelle="schwarm"))
        self.log.write("einstellung", art="schwarm_modell", wert=model)
        sentence = T("schwarm.modell", name=name.capitalize())
        section = self.config.values.get("schwarm") or {}
        way = section.get("weg", "api") if isinstance(section, dict) else "api"
        if way == "api":
            leader = self._swarm_leader
            cap = (
                leader.settings["deckel"]
                if leader is not None and hasattr(leader, "settings")
                else budget_for(model, section.get("je_helfer", "auto"))
            )
            rounds = rounds_for(model, cap)
            sentence += T(
                "schwarm.modell_deckel",
                betrag=translate(amount(cap)),
                reicht=translate("alle 20" if rounds >= 20 else f"etwa {rounds}"),
            )
        return sentence

    def _announce_helpers(self, sentence: str) -> None:
        # the sentences of the helpers are German; in English through the templates in texts.py
        sentence = translate(sentence)
        say(f"  · {sentence}")
        self.bubble(sentence)
        self.voice.say(sentence)

    def _screens(self) -> tuple[list[dict], tuple[int, int], float]:
        """Screens with their work area (real pixels), where the mouse is now, and the scaling of
        Windows.
        """
        try:
            scale = self.windows.user32.GetDpiForSystem() / 96
        except Exception:  # noqa: BLE001
            scale = 1.0
        return self.windows.monitors(), self.hand.cursor(), scale

    def _place_helper(self, number: int, marker: str, target: Sequence[int]) -> int | None:
        """Find the Chromium window of the helper by its title (at most 3 s) and put it in its place
        in real pixels.

        On top in the order, without taking the focus away from the user. Wanted and actual place
        are in the log.
        """
        end = time.monotonic() + 3
        while time.monotonic() < end and not self.stop.is_set():
            window = next(
                (window for window in self.windows.all_windows() if marker in window.title), None
            )
            if window is not None:
                actual = self.windows.set_rect(window.hwnd, *target)
                self.log.write("schwarm_platz", nr=number, soll=list(target), ist=list(actual))
                return window.hwnd
            time.sleep(0.1)
        self.log.write(
            "schwarm_platz", nr=number, soll=list(target), fehler="Fenster nicht gefunden"
        )
        return None
