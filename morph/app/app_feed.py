"""What the main program tells the app so that its window is right, and what a click there does. The
other end is app_window.py, the lines in between are app_link.py.

- By itself (check, from the key loop): what Morph is doing (lage) and which settings have changed
  (stand). Only changes are sent.
- On request (take): everything at once, change a setting, a task, stop, play a voice ...
- The recent tasks (task_started, task_ended) are only kept in memory and are gone after a restart:
  the log deliberately contains no content, and that stays so. "Nochmals" only sends the number; the
  sentence is looked up here and goes the same way as typed text.
"""

from __future__ import annotations

import collections
import datetime as dt
import threading
import time
from collections.abc import Callable
from typing import Any, ClassVar

from ..audio import voices
from ..common import configuration as config
from ..common import settings_catalog, texts
from ..common.texts import T
from . import app_link

# number of tasks kept; maximum length of a sentence; of a reason
MAX_RECENT, MAX_TEXT, MAX_REASON = 30, 120, 160
# how long "Angehalten" or "Das ging nicht" stays visible when nothing else is going on
LINGER_S = 8.0
SETTINGS_INTERVAL_S = 2.0  # how often to check whether a setting was changed by voice or by Claude
LEVEL_INTERVAL_S = 0.08  # the level meter next to the microphone: at most twelve times a second
# how long it listens for its name; how long it waits for the new key
CALL_TEST_S, KEY_CHOICE_S = 6.0, 15.0
PAGE_STATES = {
    "idle": "ruht",
    "listening": "hoert",
    "thinking": "denkt",
    "speaking": "spricht",
    "confirm": "karte",
    "stopped": "gestoppt",
    "error": "fehler",
}


def shorten(text: str, length: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0].rstrip(" ,.;:") + " …"


class AppFeed:
    def __init__(
        self,
        morph: Any,
        send: Callable[..., object] = app_link.send,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.d, self.send, self.clock = morph, send, clock
        self.is_connected = app_link.is_app_connected()  # in a console nobody is reading
        self._lock = threading.RLock()
        self._sent: dict[str, object] = {}  # what the app received last, per kind
        self._has_failed = False
        # has its window ever asked for everything?
        self._was_asked, self._next_settings_check = False, 0.0
        self._entries: collections.deque = collections.deque(maxlen=MAX_RECENT)
        # _outcome: (until when, "gestoppt" or "fehler", reason)
        self._last_number = 0
        self._current: dict | None = None
        self._outcome: tuple[float, str, str] | None = None
        self._sends_level, self._level_sent_at = False, 0.0
        # number of the last key choice, of the last call test, and of the call test that is running
        # (0: none)
        self._key_choice = self._call_tests = self._active_call_test = 0
        self._was_listening = False
        self._probe_answer: dict = {}  # to probe()
        self._has_answered = threading.Event()

    def _send_if_changed(self, kind: str, data: dict) -> None:
        """Sends only if something has changed."""
        with self._lock:
            if self._sent.get(kind) != data:
                self._sent[kind] = data
                self.send(kind, data)

    # -- what Morph is doing ----------------------------------------------------------------------
    def check(self) -> None:
        """Called from the key loop fifty times a second: reads a few values and usually sends
        nothing. Sending never blocks (app_link.send).
        """
        if not self.is_connected:
            return
        try:
            self._send_if_changed("lage", self.status())
            if self._was_asked and self.clock() > self._next_settings_check:
                self._next_settings_check = self.clock() + SETTINGS_INTERVAL_S
                self.send_settings()
                self.send_wishes()
        # noqa: BLE001  the emergency stop runs in the same loop: a display must never hold it up
        except Exception as error:
            if not self._has_failed:
                self._has_failed = True
                self.d.log.write("fehler_app", teil="lage", grund=repr(error)[:200])

    def status(self) -> dict:
        """zustand, mikrofon, and during a task the user's words (tut) and the current step, or the
        reason of an error. arbeitet: a task is running or a card is open, even if the figure is
        showing something else (it listens while the user holds the key).
        """
        morph = self.d
        condition, is_busy = PAGE_STATES.get(morph.figure.last or "idle", "ruht"), morph.is_busy()
        # only asleep: the microphone already shows that
        if condition == "gestoppt" and self.clock() >= morph.figure.stopped_until:
            condition = "ruht"
        if morph.figure.loading and not is_busy:
            condition = "laedt"
        status = {"zustand": condition, "mikrofon": self.microphone()} | (
            {"arbeitet": True} if is_busy or getattr(morph.approval_card, "open", False) else {}
        )
        if getattr(getattr(morph, "ear", None), "missing", "") == "gesperrt":
            # Windows denies access to the microphone: the start page shows the way there
            status["gesperrt"] = True
        # a line in einstellungen.toml is wrong (config_repair.py)
        if (
            condition == "ruht"
            and (
                wrong_line := next(
                    (
                        finding
                        for finding in getattr(morph.config, "findings", ())
                        if finding.is_loud
                    ),
                    None,
                )
            )
            is not None
        ):
            status |= {"hinweis": wrong_line.sentence, "datei": "einstellungen.toml"}
        if condition in ("denkt", "spricht") and self._current is not None:
            activity = morph.tools.activity
            return status | {"tut": self._current["text"], "schritt": activity.line()}
        outcome = self._outcome
        if (
            condition in ("ruht", "gestoppt", "fehler")
            and outcome is not None
            and self.clock() < outcome[0]
            and not is_busy
        ):
            return status | {"zustand": outcome[1], "grund": outcome[2], "schritt": outcome[2]}
        return status

    def microphone(self) -> str:
        """name, frei, taste, immer, aus or fehlt."""
        morph, ear = self.d, getattr(self.d, "ear", None)
        if (
            ear is None
            and not morph.figure.loading
            or ear is not None
            and getattr(ear, "deaf", lambda: False)()
        ):
            return "fehlt"
        return (
            "aus" if morph.figure.asleep else settings_catalog.listening_mode(morph.config.values)
        )

    def set_microphone(self, mode: str) -> None:
        """A click on the microphone: "aus" lasts until the next click or start, anything else is
        the setting "Worauf er hört".
        """
        morph = self.d
        if mode == "aus":
            morph.controls.microphone_off()
        else:
            settings_catalog.change(morph, settings_catalog.LISTENING, mode)

    # -- recent tasks -----------------------------------------------------------------------------
    def task_started(self, text: str, is_repeatable: bool = True) -> dict:
        """A task starts.

        text: the user's words. is_repeatable: may it be repeated exactly like this? Not if it
        referred to something on the screen, did not come from the user, or would have more rights
        with the key than the first time.
        """
        from ..language.understanding import without_wake_word

        text = " ".join(
            (without_wake_word(text, self.d.config["ohr"]["weckwoerter"]) or text).split()
        ).strip(" ,")
        with self._lock:
            self._last_number += 1
            self._current = entry = {
                "nr": self._last_number,
                "ganz": text,
                "text": shorten(text[:1].upper() + text[1:], MAX_TEXT),
                "um": dt.datetime.now(),
                "wie": "fertig",
                "mehr": "",
                "nochmal": is_repeatable and bool(text),
            }
            self._outcome = None
        return entry

    def task_result(self, kind: str, reason: str) -> None:
        """From the end of a task: "fertig", "gestoppt" or something that did not work."""
        # the task of this thread: an old one that is still finishing never means the new one
        entry = getattr(threading.current_thread(), "eintrag", None)
        if entry is not None and kind != "fertig":
            entry["wie"], entry["mehr"] = (
                "angehalten" if kind == "gestoppt" else "fehler",
                shorten(reason, MAX_REASON),
            )
            if kind == "gestoppt" and entry["mehr"].rstrip(".") == T("angehalten").rstrip("."):
                entry["mehr"] = ""  # the icon next to it already says so

    def task_ended(self, entry: dict, was_stopped: bool = False) -> None:
        with self._lock:
            if was_stopped and entry["wie"] == "fertig":
                entry["wie"] = "angehalten"
            entry["um"] = dt.datetime.now()
            if entry["text"]:
                self._entries.appendleft(entry)
            if self._current is entry:
                self._current = None
            if entry["wie"] != "fertig":
                self._outcome = (
                    self.clock() + LINGER_S,
                    "gestoppt" if entry["wie"] == "angehalten" else "fehler",
                    entry["mehr"],
                )
            if self.is_connected:
                self._send_if_changed("zuletzt", self.last())
                self._send_if_changed("kosten", self.costs())

    def last(self) -> dict:
        today = dt.date.today()

        def day_name(moment: dt.datetime) -> str:
            return {0: "heute", 1: "gestern"}.get((today - moment.date()).days, "frueher")

        return {
            "eintraege": [
                {field: entry[field] for field in ("nr", "text", "wie", "mehr", "nochmal")}
                | {"wann": f"{entry['um']:%H:%M}", "tag": day_name(entry["um"])}
                for entry in list(self._entries)
            ]
        }

    def costs(self) -> dict:
        book = self.d.cost_book
        return {"heute": round(book.today_total(), 4), "monat": round(book.month_total(), 4)}

    def send_wishes(self) -> None:
        """The wish list (self_adjusting.py), empty while the experiment is off."""
        self_adjusting = getattr(self.d, "self_adjusting", None)
        self._send_if_changed(
            "wuensche",
            {"eintraege": self_adjusting.for_app() if self_adjusting is not None else []},
        )

    def _remove_wish(self, message: dict) -> None:
        if (self_adjusting := getattr(self.d, "self_adjusting", None)) is not None:
            self_adjusting.wishes.remove(str(message.get("text") or ""))
            self.send_wishes()

    # -- settings ---------------------------------------------------------------------------------
    def values(self) -> dict:
        """The current values under our own ids.

        stimme: the voice actually used in this language, even if none was chosen.
        """
        try:
            voice = self.d.voice.identifier()
        except Exception:  # noqa: BLE001  without it the voice is simply greyed out
            voice = None
        return settings_catalog.current_values(self.d.config.values) | (
            {"stimme": voice} if voice else {}
        )

    def send_settings(self, complete: bool = False) -> None:
        with self._lock:
            before: Any = {} if complete else self._sent.get("werte") or {}
            current = self.values()
            if changed := {
                setting_id: value
                for setting_id, value in current.items()
                if setting_id not in before or before[setting_id] != value
            }:
                self._sent["werte"] = current
                self.send("stand", {"werte": changed})

    def send_everything(self) -> None:
        """The window opened: first what is available at once, then what Windows has to be asked for
        (voices, microphones, Claude Code).
        """
        self._was_asked = True
        self.send_settings(complete=True)
        with self._lock:
            for kind in ("lage", "zuletzt", "kosten"):
                self._sent.pop(kind, None)
            self._send_if_changed("lage", self.status())
            self._send_if_changed("zuletzt", self.last())
            self._send_if_changed("kosten", self.costs())
            self._sent.pop("wuensche", None)
            self.send_wishes()
        self.send_reflexes()
        self.send(
            "stand",
            {
                "wahl": self.choices(),
                "schirme": self.screens(),
                "gesperrt": self.locked(),
                "neustart": [
                    error.id
                    for error in settings_catalog.SETTINGS
                    if error.takes_effect == settings_catalog.RESTART
                ],
            },
        )

    # -- reflexes (reflexes.py) --------------------------------------------------------------------
    def send_reflexes(self) -> None:
        """What it can do without thinking, after every change; an False: turned off."""
        reflexes, everyday = (
            getattr(self.d, "reflexes", None),
            getattr(self.d, "everyday_reflexes", None),
        )
        if self.is_connected:
            self._send_if_changed(
                "reflexe",
                {
                    "an": reflexes is not None,
                    "liste": everyday.for_app()
                    if everyday is not None
                    else reflexes.for_app()
                    if reflexes is not None
                    else [],
                },
            )

    def _reflex_action(self, message: dict) -> None:
        """Trying out and practising go the same way as when spoken; forgetting and renaming happen
        at once.
        """
        morph, reflexes, id_ = (
            self.d,
            getattr(self.d, "reflexes", None),
            str(message.get("id") or ""),
        )
        # an everyday reflex (everyday_reflexes.py)
        if (
            everyday := getattr(morph, "everyday_reflexes", None)
        ) is not None and everyday.from_app(
            str(message.get("tat")), id_, str(message.get("neu") or "")
        ):
            return
        if reflexes is None or message.get("tat") != "zurueck" and reflexes.find(id_) is None:
            return
        action = message.get("tat")
        if action == "vergessen":
            reflexes.forget(id_)
        elif action == "zurueck":
            reflexes.bring_back(id_)
        elif action == "umbenennen":
            from ..reflex.reflexes import ReflexError

            try:
                reflexes.rename(id_, str(message.get("neu") or ""))
            except ReflexError:
                self.send("meldung", {"text": T("reflex.name_da"), "rot": True})
                self._sent.pop("reflexe", None)  # otherwise the page keeps showing the new one
                self.send_reflexes()
        elif morph.is_busy():
            self.send("meldung", {"text": T("kon.app.nein.arbeitet"), "rot": True})
        elif action == "ausprobieren":
            from ..language.understanding import Command

            morph._with_key_now = True  # a click of the user
            morph.run_task(
                reflexes.find(id_)["titel"],
                Command("reflex", reflexes.find(id_)["titel"], (id_,)),
            )
        elif action == "ueben":
            # as if typed: Claude goes on practising
            morph.take_sentence(T("reflex.weiter", titel=reflexes.find(id_)["titel"]), True)

    def _or_default(self, name: str, action: Callable[..., Any], default: Any) -> Any:
        """If Windows fails to answer one question, only that choice is missing."""
        try:
            return action()
        except Exception as error:  # noqa: BLE001
            self.d.log.write("fehler_app", teil=name, grund=repr(error)[:200])
            return default

    def choices(self) -> dict:
        return {
            setting_id: self._or_default(setting_id, action, [])
            for setting_id, action in (
                ("stimme", self._voices),
                ("ohr.mikrofon", self._microphones),
                ("gehirn.modell", self._models),
                ("gehirn.weg", self._ways),
                ("gehirn.konto", self._accounts),
            )
        }

    def _voices(self) -> list[dict]:
        language = texts.base_language()
        installed = voices.available(self.d.voice, language)
        downloadable = voices.downloadable(language, installed) if voices.has_piper() else []
        return [{"wert": voice.identifier, "name": voice.label()} for voice in installed[:10]] + [
            {"wert": voice.identifier, "name": voice.label(), "mb": voice.mb}
            for voice in downloadable
        ]

    def _microphones(self) -> list[dict]:
        from ..audio import audio_inputs

        configured = str(self.d.config["ohr"].get("mikrofon") or "")
        found: list[dict] = []
        for name in (
            device for device in (audio_inputs.connected_inputs() or ((), ""))[0] if device
        ):
            is_configured = (
                bool(configured)
                and configured.lower() in name.lower()
                and all(item["wert"] != configured for item in found)
            )
            found.append({"wert": configured if is_configured else name, "name": name})
        return found

    @staticmethod
    def _models() -> list[dict]:
        def name(model_id: str) -> str:  # "claude-opus-5-6" is Opus 5.6
            parts = model_id.split("-")
            return f"{parts[1].capitalize()} {'.'.join(parts[2:])}"

        setting = settings_catalog.SETTINGS_BY_ID["gehirn.modell"]
        order = ("haiku", "sonnet", "opus-5-5", "opus-5-6", "fable")
        return [
            {
                "wert": choice.value,
                "name": name(str(choice.value)),
                "empfohlen": choice.value == setting.default,
            }
            for choice in sorted(
                setting.choices,
                key=lambda choice: next(
                    (i for i, part in enumerate(order) if part in str(choice.value)), 9
                ),
            )
        ]

    def _ways(self) -> list[dict]:
        from ..brain.subscription_brain import find_claude
        from .installation import ollama_status

        morph = self.d
        is_missing = {
            "abo": lambda: not find_claude(),
            "api": lambda: not morph.api_is_ready(),
            "lokal": lambda: bool(
                ollama_status(str(morph.config["gehirn"].get("lokal_modell") or ""))
            ),
        }
        return [
            {"wert": way, "fehlt": morph.way != way and bool(self._or_default(way, check, True))}
            for way, check in is_missing.items()
        ]

    def _accounts(self) -> list[dict]:
        from pathlib import Path

        second = config.SECOND_ACCOUNT
        has_second = (
            self.d.config["gehirn"].get("konto") == second
            or (Path.home() / f".claude-{second}").exists()
        )
        if not has_second:
            from .installation import read_key

            has_second = bool(
                self._or_default("konto", lambda: read_key(f"anthropic_{second}"), None)
            )
        return (
            [
                {"wert": choice.value, "name": choice.name[texts.base_language() == "en"]}
                for choice in settings_catalog.SETTINGS_BY_ID["gehirn.konto"].choices
            ]
            if has_second
            else []
        )

    def screens(self) -> list[dict]:
        """The arrangement of the screens, and the name of each in [augen] bildschirm: by its
        position (window_layouts.screen_names), or a number where there is no name.
        """

        def describe() -> list[dict]:
            from ..desktop.window_layouts import screen_names

            eyes = self.d.eyes
            all_screens, chosen = eyes.all_screens(), eyes.fixed_screen()
            names = screen_names(
                [
                    {"bereich": (x, y, x + width, y + height)}
                    for x, y, width, height in (screen[:4] for screen in all_screens)
                ]
            )

            def id_of(i: int) -> str:
                return (
                    names[i]
                    if names[i] in config.SCREEN_CHOICES
                    else "haupt"
                    if tuple(all_screens[i][:2]) == (0, 0)
                    else str(i)
                )

            found = [
                {
                    "wert": (screen_id := id_of(i)),
                    "x": screen[0],
                    "y": screen[1],
                    "b": screen[2],
                    "h": screen[3],
                    **({"name": T("kon.app.schirm", nr=i + 1)} if screen_id.isdigit() else {}),
                }
                for i, screen in enumerate(all_screens)
            ]
            # the chosen one keeps the name it was chosen by ("haupt"), otherwise none would be
            # checked
            if chosen is not None and 0 <= chosen < len(found):
                found[chosen]["wert"] = config.work_screen(self.d.config)
            return found

        screens: list[dict] = self._or_default("schirme", describe, [])
        return screens

    def locked(self) -> dict:
        ear = getattr(self.d, "ear", None)
        return dict.fromkeys(
            ("ohr.zweisprachig", "versuche.frueh"),
            T("kon.app.nein.grafikkarte")
            if ear is not None and getattr(ear, "on_cpu", False)
            else "",
        )

    def _change_setting(self, data: dict) -> None:
        """Exactly one answer per change, with the value that is really in effect afterwards."""
        morph, id_ = self.d, str(data.get("id"))
        try:
            takes_effect = settings_catalog.change(
                morph, id_, data.get("wert"), data.get("trotzdem") is True
            )
            if getattr(morph.config, "findings", ()):  # it may have been exactly this line
                morph.config.findings = self._or_default(
                    "befunde", lambda: config.read(config.ROOT).findings, morph.config.findings
                )
            self.send(
                "gesetzt",
                {
                    "id": id_,
                    "gilt": takes_effect,
                    "wert": self.values().get("stimme" if id_.startswith("mund.stimme_") else id_),
                },
            )
        except settings_catalog.InvalidValueError as error:
            self.send(
                "gesetzt",
                {
                    "id": id_,
                    "fehler": str(error),
                    **({"nochmals": True} if error.can_insist else {}),
                },
            )
        except Exception as error:  # noqa: BLE001  otherwise the page would wait forever
            morph.log.write("fehler_app", teil="setze", was=id_, grund=repr(error)[:200])
            self.send(
                "gesetzt", {"id": id_, "fehler": T("programmfehler", name=type(error).__name__)}
            )
        if id_ == "ohr.sprache":  # another language has other voices
            self._in_thread(self.send_everything)
        else:
            self.send_settings()

    # -- incoming messages ------------------------------------------------------------------------
    @staticmethod
    def _in_thread(action: Callable[..., Any], *arguments: object) -> None:
        threading.Thread(target=action, args=arguments, daemon=True).start()

    def take(self, kind: str, data: dict) -> None:
        """Handles a message of the app: stand, setze, probe, umschlag, or what the page sends
        (schritt, tu). The first start takes what belongs to it first.
        """
        if kind == "stand":
            self._in_thread(self.send_everything)
        elif kind == "setze":
            self._change_setting(data)
        elif kind == "sag":  # what the app did because the user said so (app._on_spoken_request)
            if (sentence := str(data.get("satz"))).startswith("eigene."):
                self.d.reply(T(sentence))
        elif kind == "probe":
            self._probe_answer = data
            self._has_answered.set()
        # what happened to the window while it was dragged (window_colour.DragChanges): a keyword
        # and numbers, nothing else
        elif kind == "umschlag":
            if (what := data.get("was")) in ("gezogen", "skala", "neu"):
                self.d.log.write(
                    "app_fenster",
                    was=what,
                    **{
                        field: data[field]
                        for field in ("ms", "groesse", "skala", "schirm", "von", "nach")
                        if isinstance(data.get(field), int)
                    },
                    **(
                        {"wechsel": changes}
                        if isinstance(changes := data.get("wechsel"), list)
                        and all(
                            isinstance(change, list)
                            and all(isinstance(number, int) for number in change)
                            for change in changes
                        )
                        else {}
                    ),
                )
        elif kind in ("schritt", "tu"):
            from_app = getattr(self.d.introduction, "from_app", None)
            if from_app is not None and from_app({"art": kind, **data}) or kind != "tu":
                return
            if (action := self.CLICKS.get(str(data.get("was")))) is not None:
                action(self, data)

    def send_introduction(self, state: dict) -> None:
        """From the first start, on every change: what the page should show
        (introduction.page_messages). Empty state: it is over.
        """
        messages = getattr(self.d.introduction, "page_messages", None)
        self.send(
            "einrichten",
            {
                "laeuft": bool(state),
                "nachrichten": list(messages() or []) if messages is not None else [],
            },
        )

    def _first_try_click(self, message: dict) -> None:
        """A click in the three steps of the first start (first_try.py)."""
        self.d.first_try.click(message)

    def _give_task(self, message: dict) -> None:
        if text := str(message.get("text") or "").strip():
            self.d.take_sentence(text[:4000], True)  # as if typed

    def _repeat_task(self, message: dict) -> None:
        entry = next(
            (
                entry
                for entry in self._entries
                if entry["nr"] == message.get("nr") and entry["nochmal"]
            ),
            None,
        )
        if entry is not None:
            self.d.log.write("app_nochmal")
            self.d.take_sentence(entry["ganz"], True)

    def _addon_action(self, message: dict) -> None:
        """A click under "Add-ons" (addons.py)."""
        if (addons := getattr(self.d, "addons", None)) is None:
            self.send("meldung", {"text": T("kon.s.a.addon"), "rot": True})
        else:
            addons.from_app(message)
        self.send("addons", addons.for_app() if addons is not None else {})

    def _stop(self, message: dict) -> None:
        self._in_thread(self.d.stop_key)

    def _microphone_click(self, message: dict) -> None:
        self.set_microphone(str(message.get("auf")))
        self.send_settings()

    def _self_test(self, message: dict) -> None:
        self.d.take_sentence(T("kon.app.pruef_dich"), True)

    def _switch_level(self, message: dict) -> None:
        self._sends_level = message.get("an") is True
        if (ear := getattr(self.d, "ear", None)) is not None:
            ear.on_volume = self.on_volume if self._sends_level else None

    def on_volume(self, volume: float) -> None:
        """From the ear, for every block of sound while the app shows the meter."""
        if (first_try := getattr(self.d, "_first_try", None)) is not None:
            first_try.on_volume(volume)
        now = self.clock()
        if self._sends_level and now - self._level_sent_at >= LEVEL_INTERVAL_S:
            self._level_sent_at = now
            self.send("pegel", {"wert": round(min(volume * 12, 1.0), 2)})

    # -- playing or downloading a voice -----------------------------------------------------------
    def _play_voice(self, message: dict) -> None:
        morph, voice = self.d, str(message.get("stimme") or "")
        morph.voice.silence()
        if not voice:
            self.send("stimme_spielt", {"stimme": ""})
        elif morph.is_busy():
            self.send("meldung", {"text": T("kon.app.nein.arbeitet"), "rot": True})
        elif morph.voice.muted or not morph.voice.is_on:
            self.send("meldung", {"text": T("stimme.gerade_aus"), "rot": True})
        else:
            self._in_thread(self._play, voice)

    def _play(self, voice: str) -> None:
        morph = self.d
        self.send("stimme_spielt", {"stimme": voice})
        try:
            with texts.in_language(texts.base_language()):
                morph.voice.say(T("kon.app.hoerprobe"), show=lambda _: None, voice=voice)
            until = self.clock() + 30
            while morph.voice.speaking.is_set() and self.clock() < until:
                time.sleep(0.05)
        finally:
            self.send("stimme_spielt", {"stimme": ""})

    def _download_voice(self, message: dict) -> None:
        choice, wanted = (
            voices.choice_of(self.d),
            next(
                (
                    wanted
                    for voices_there in voices.CATALOGUE.values()
                    for wanted in voices_there
                    if wanted.identifier == message.get("stimme")
                ),
                None,
            ),
        )
        if wanted is None or not voices.has_piper():
            self.send("meldung", {"text": T("stimme.piper_fehlt"), "rot": True})
        elif choice._downloading:
            self.send("meldung", {"text": T("stimme.laedt_schon")})
        else:
            choice._downloading = True
            self.send("meldung", {"text": T("stimme.laedt", namen=wanted.label(), mb=wanted.mb)})
            self._in_thread(self._download, choice, wanted)

    def _download(self, choice: Any, wanted: Any) -> None:
        from ..audio import voice

        try:
            voice.download_piper(
                wanted.short_id,
                self.d.voice.piper_model.parent,
                lambda line: print(texts.translate(line), flush=True),
            )
            self.d.log.write("stimme_geladen", namen=[wanted.short_id])
            self.send("meldung", {"text": T("kon.app.geladen", name=wanted.label())})
        except Exception as error:  # noqa: BLE001
            self.d.log.write("fehler_stimme", grund=repr(error)[:200])
            reason = (
                "fehlt"
                if getattr(error, "code", None) == 404
                else "platz"
                if getattr(error, "errno", None) == 28
                else "netz"
            )
            self.send(
                "meldung",
                {"text": T("stimme.lade_fehler", grund=T(f"stimme.grund.{reason}")), "rot": True},
            )
        finally:
            choice._downloading = False
        self.send("stand", {"wahl": self.choices()})

    # -- another push-to-talk key -----------------------------------------------------------------
    def _choose_key(self, message: dict) -> None:
        self._key_choice += 1
        if message.get("an") is True:
            self._in_thread(self._wait_for_key, self._key_choice)

    def _wait_for_key(self, number: int) -> None:
        """The next key the user presses and releases.

        It only counts after the release, otherwise releasing it would already be recorded as a
        sentence.
        """
        from ..desktop.windows import TALK_KEYS

        morph, until = self.d, self.clock() + KEY_CHOICE_S
        candidates = [key for key in TALK_KEYS if key != morph.config["tasten"]["stopp"]]
        # whatever is already down is stuck or belongs to the click
        already_down, chosen = {key for key in candidates if morph.windows.is_pressed(key)}, ""
        while self._key_choice == number and self.clock() < until:
            down = {key for key in candidates if morph.windows.is_pressed(key)}
            already_down &= down
            if chosen and chosen not in down:
                settings_catalog.change(morph, "tasten.sprechen", chosen)
                break
            chosen = chosen or next(iter(down - already_down), "")
            time.sleep(0.02)
        if self._key_choice == number:
            # also if no key came: then it stays the old one
            self.send("taste", {"id": morph.config["tasten"]["sprechen"]})
            self.send_settings()

    # -- calling Morph without it doing anything --------------------------------------------------
    def _test_call(self, message: dict) -> None:
        self._end_call_test()
        if message.get("an") is not True:
            return
        ear = getattr(self.d, "ear", None)
        if ear is None or self.microphone() == "fehlt":
            self.send("gerufen", {"gehoert": False})
            return
        self._call_tests += 1
        number = self._active_call_test = self._call_tests
        self._was_listening = ear.listening.is_set()
        # even if it otherwise only listens while the key is held: this click asked for it
        ear.listening.set()

        def give_up() -> None:
            if self._active_call_test == number:
                self._call_heard(False)

        timer = threading.Timer(CALL_TEST_S, give_up)
        timer.daemon = True
        timer.start()

    def _end_call_test(self) -> None:
        if self._active_call_test:
            self._active_call_test = 0
            if not self._was_listening and getattr(self.d, "ear", None) is not None:
                self.d.ear.listening.clear()

    def _call_heard(self, was_heard: bool) -> None:
        self._end_call_test()
        self.send("gerufen", {"gehoert": was_heard})

    def is_test_call(self, text: str) -> bool:
        """From the main program, for every sentence without the key: was this the call the test is
        waiting for? Then it is not a task.
        """
        if not self._active_call_test:
            return False
        from ..common import naming
        from ..language.understanding import without_wake_word

        wake_words = self.d.config["ohr"]["weckwoerter"]
        if without_wake_word(text, wake_words) is None:
            if not (
                getattr(wake_words, "is_new", False)
                and (word := naming.learn(text, wake_words.name))
            ):
                return True  # people are talking in the room: not a task, and the test goes on
            naming.remember_sound(self.d, word)
        naming.name_heard(self.d, text)
        self._call_heard(True)
        return True

    # -- for the self-test ------------------------------------------------------------------------
    def probe(self, timeout_s: float) -> dict:
        """Does the window of the app open? {"ok", "ms", "grund"}; empty: it does not answer."""
        self._probe_answer = {}
        self._has_answered.clear()
        self.send("probe", {})
        self._has_answered.wait(timeout_s)
        return self._probe_answer

    # what the page calls it -> what it does (take)
    CLICKS: ClassVar[dict[str, Callable[[AppFeed, dict], None]]] = {
        "wunsch_weg": _remove_wish,
        "reflex": _reflex_action,
        "erstprobe": _first_try_click,
        "auftrag": _give_task,
        "nochmal": _repeat_task,
        "addon": _addon_action,
        "anhalten": _stop,
        "mikrofon": _microphone_click,
        "pruefen": _self_test,
        "pegel": _switch_level,
        "anhoeren": _play_voice,
        "stimme_laden": _download_voice,
        "taste_waehlen": _choose_key,
        "rufprobe": _test_call,
    }
