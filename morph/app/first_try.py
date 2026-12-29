"""The very first start in the app window, before anyone has to speak: three steps to click through.
Does the microphone hear anything (mikrofon), does Morph understand a sentence with the key held,
and how long does it take (sprechen), can its voice be heard (stimme).

- It never speaks by itself here, only in the third step after a click.
- It only starts listening once the speech model is loaded. Until then the page shows what is
  loading and how far it is; the voice can already be tried.
- Every step can be skipped and repeated, also later (settings, "Zuhören").
- If this PC takes too long for the sentence, the smaller speech model is offered. It never switches
  before the answer, and a no also counts later (handles_slow_model).
- Afterwards the conversation (introduction.py) is only an offer. The question which AI to use comes
  by itself as long as nothing works without an answer.
- If no window shows the steps, they are skipped and the conversation starts as usual.
- Where the pictures of the screen go is written on the last page, before the first task. "Later"
  leads there too. Whoever never sees it reads it next to the figure, and until then no picture is
  sent in advance.

The page (web/app/erstprobe.js) shows page_state() and decides nothing itself. A sentence heard here
is never a task: no word and no picture goes out for it. That only holds while nothing is running
and no card is open (is_busy): otherwise every word belongs there, because a swallowed "no" would
let a countdown run out.
"""

from __future__ import annotations

import collections
import contextlib
import datetime as dt
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..common import texts
from ..common.texts import T
from . import app_link

# the page has a view for each of them (erstprobe.js STEPS)
STEPS = ("mikrofon", "sprechen", "stimme")
DONE = "fertig"  # afterwards: what worked, what can be repeated, and what else there is
TICK_S = 0.1
SILENT_S = 8.0  # if the level has not moved for this long, say what may be wrong
NO_KEY_S = 20.0  # if the key has not been pressed for this long, offer another key
LOUD_BLOCKS = 12  # this many loud blocks of sound (30 ms each) are someone speaking, not a click
WINDOW_TIMEOUT_S = 30.0  # how long the page may take to report (app_window.LOAD_TIMEOUT_S)
MB = 1_000_000


class FirstTry:
    def __init__(
        self,
        morph: Any,
        file: Path | None = None,
        report: Callable[[dict], object] | None = None,
        clock: Callable[[], float] = time.monotonic,
        uses_thread: bool = True,
    ) -> None:
        """morph: the main program.

        report(state): on every change, {} at the end. uses_thread: off in the tests, which call
        tick() themselves.
        """
        self.d, self.file, self.clock, self._uses_thread = morph, file, clock, uses_thread
        self.report = report or (lambda state: app_link.send("erstprobe", state or {"schritt": ""}))
        self.step = ""  # empty: not running
        self.results: dict[str, str] = {}  # per step "gut" or "uebersprungen"
        # True: the page shows the steps. False: the window is closed. None: it has never reported
        self.is_window_open: bool | None = None
        self.is_listening = False  # the speech model is loaded and the microphone is running
        # (speech model, is it being downloaded first?)
        self.loading_model: tuple[str, bool] | None = None
        # load_error: loading failed. reason: what is wrong in this step
        self.load_error = self.reason = self.heard = ""
        # how long the last sentence took; how long it took with the previous speech model
        self.duration = self.previous_duration = 0.0
        self.smaller_model = ""  # the smaller speech model currently on offer
        self.is_playing = self.has_played = False
        # the user is new and has not been told yet where the pictures of the screen go
        self.owes_picture_note = False
        self._loaded_mb = self._loud_blocks = self._run_number = 0
        self._recent_volumes: collections.deque = collections.deque(maxlen=33)
        self._step_since = self._started_at = 0.0
        self._is_key_down, self._microphone = False, ""  # _microphone: the selected one
        self._retry = threading.Event()
        self._lock = threading.RLock()
        self._last: dict | None = None

    @property
    def is_running(self) -> bool:
        return bool(self.step)

    @property
    def is_visible(self) -> bool:
        return self.is_running and self.is_window_open is True

    @property
    def is_busy(self) -> bool:
        """Is a task running, or is something waiting for a word of the user: a card, a countdown, a
        recording? Then nothing they say is a trial.
        """
        morph = self.d
        return bool(
            morph.approval_card.open
            or morph.approval_card.counting
            or morph.is_busy()
            or getattr(morph, "recording", None) is not None
        )

    @property
    def is_trying(self) -> bool:
        """Is what the user says now a trial and not a task?"""
        return self.is_visible and self.step != DONE and not self.is_busy

    def _read(self) -> dict:
        try:
            return dict(json.loads(self.file.read_text(encoding="utf-8"))) if self.file else {}
        except (OSError, ValueError, TypeError):
            return {}

    def _save(self, **changes: object) -> None:
        # then it simply comes again
        with contextlib.suppress(OSError):
            if self.file is not None:
                self.file.write_text(json.dumps(self._read() | changes), encoding="utf-8")

    # -- start and end ----------------------------------------------------------------------------
    def at_startup(self) -> bool:
        """At the very beginning, before the speech recognition loads: only for someone who does not
        know Morph, and only with a window. True: it is running.
        """
        from .introduction import has_talked_before

        if self.file is None or not app_link.is_app_connected():
            return False
        saved, introduction_saved = self._read(), self.d.introduction._read()
        if (
            saved.get(DONE)
            or any(
                introduction_saved.get(name) for name in ("fertig", "spaeter", "angeboten", "bis")
            )
            or has_talked_before(self.file.parent)
        ):
            return False
        results, self.owes_picture_note = saved.get("stand"), True
        self.start(
            {
                name: result
                for name, result in results.items()
                if name in STEPS and result in ("gut", "uebersprungen")
            }
            if isinstance(results, dict)
            else {}
        )
        return True

    def start(self, results: dict | None = None) -> None:
        with self._lock:
            self._run_number += 1
            self.results = dict(results or {})
            ear = getattr(self.d, "ear", None)
            # started from the settings: it has been listening for long, unless the microphone is
            # still missing (reason)
            self.is_listening = (
                self.is_listening
                or ear is not None
                and not self.d.figure.loading
                and not getattr(ear, "missing", "")
            )
            self._started_at, self._microphone = (
                self.clock(),
                str(self.d.config["ohr"].get("mikrofon") or ""),
            )
            self.d.log.write("erstprobe", was="start")
            self._go_to(next((step for step in STEPS if step not in self.results), DONE))
            if self._uses_thread:
                threading.Thread(
                    target=self._loop, args=(self._run_number,), daemon=True, name="erstprobe"
                ).start()

    def _finish(self, outcome: str) -> None:
        if not self.is_running:
            return
        self.d.log.write("erstprobe", was=outcome, stand=dict(self.results))
        if self.is_playing:
            self.d.voice.silence()
        self.step, self.is_playing = "", False
        self._do_not_show_again()
        self._show()
        self._mention_pictures()

    def _do_not_show_again(self) -> None:
        """Does not show the steps by themselves at the next start.

        The same for the conversation: it was offered on the last page.
        """
        self._save(fertig=dt.date.today().isoformat(), stand=self.results)
        self.d.introduction._save(angeboten=dt.date.today().isoformat())

    def _mention_pictures(self) -> None:
        """The user never saw the last page: show the note next to the figure before the first task
        starts.
        """
        if self.owes_picture_note:
            self.owes_picture_note = False
            if self.d.introduction._picture_use():
                self.d.bubble(T("kennen.auftrag.bilder"))

    # -- what the page shows ----------------------------------------------------------------------
    def page_state(self) -> dict:
        """The state for the page, without its texts, which are in web/app/texte.js.

        {}: not running. schritt, stand (per step "gut", "uebersprungen" or nothing), hoert, laedt
        {modell, neu: is being downloaded, mb, von, fehler}, grund (still, kein_mikrofon, gesperrt,
        keine_taste, stumm, undeutlich, ohne_taste, stimme_aus, nicht_gehoert, hier_nicht: a task
        where none belongs; netz: the smaller speech model could not be downloaded), arbeitet (every
        word belongs to what is running), bilder (are pictures of the screen sent for a task? as in
        introduction.page_state), gehoert and dauer (the last sentence), langsam, kleiner {name, mb,
        neu}, kleinstes (there is no smaller one), vorher, taste (held), denkt (recognizing), spielt
        and gespielt (its voice), denken (no AI connected yet), haltung (of the figure).
        """
        if not self.is_running:
            return {}
        from ..audio import hearing

        morph, ear = self.d, getattr(self.d, "ear", None)
        is_thinking = ear is not None and self.is_listening and ear.recognising_key.is_set()
        loading = None
        if self.loading_model is not None:
            model, is_new = self.loading_model
            total = hearing.MODEL_MB.get(model, 0)
            loading = {
                "modell": model,
                "neu": is_new,
                "mb": min(self._loaded_mb, total) if total else self._loaded_mb,
                "von": total,
                "fehler": self.load_error,
            }
        elif not self.is_listening and self.reason not in ("kein_mikrofon", "gesperrt"):
            loading = {"modell": "", "neu": False, "mb": 0, "von": 0, "fehler": self.load_error}
        is_smallest = (
            hearing.smaller_model(str(morph.config["ohr"].get("modell_cpu") or "small")) is None
        )
        smaller = (
            {
                "name": self.smaller_model,
                "mb": hearing.MODEL_MB.get(self.smaller_model, 0),
                "neu": not hearing.model_is_here(self.smaller_model),
            }
            if self.smaller_model and self.loading_model is None
            else None
        )
        return {
            "schritt": self.step,
            "stand": dict(self.results),
            "hoert": self.is_listening,
            "laedt": loading,
            "grund": self.reason,
            "arbeitet": self.is_busy,
            "bilder": morph.introduction._picture_use(),
            "gehoert": self.heard,
            "dauer": self.duration,
            "langsam": self._is_too_slow(self.duration),
            "kleiner": smaller,
            "kleinstes": is_smallest,
            "vorher": self.previous_duration,
            "taste": self._is_key_down and self.is_listening,
            "denkt": is_thinking,
            "spielt": self.is_playing,
            "gespielt": self.has_played,
            "denken": bool(getattr(morph, "missing_connection", None)),
            "haltung": "spricht"
            if self.is_playing
            else "hoert"
            if self._is_key_down and self.is_listening
            else "denkt"
            if is_thinking
            else "ruht"
            if self.is_listening
            else "laedt",
        }

    def _is_too_slow(self, duration: float) -> bool:
        from ..audio.hearing import CPU_TOO_SLOW_S

        return duration > CPU_TOO_SLOW_S and bool(
            getattr(getattr(self.d, "ear", None), "on_cpu", False)
        )

    def _show(self) -> None:
        """Sends changes only, and nothing while the window is closed, so that it does not call
        anyone back. The end is always sent.
        """
        state = self.page_state()
        if state == self._last or state and self.is_window_open is False:
            return
        self._last = state
        self.report(state)
        if self.step == DONE and self.is_visible:
            self.owes_picture_note = False

    # -- from step to step ------------------------------------------------------------------------
    def _go_to(self, step: str) -> None:
        if self.is_playing:
            self.d.voice.silence()
        self.step, self.is_playing, self.has_played = step, False, False
        if self.reason not in ("kein_mikrofon", "gesperrt"):
            self.reason = ""
        self._step_since, self._loud_blocks = self.clock(), 0
        self._recent_volumes.clear()
        self.heard, self.duration, self.previous_duration, self.smaller_model = "", 0.0, 0.0, ""
        self._show()

    def _go_on(self, result: str = "") -> None:
        """result: "gut" or "uebersprungen"; empty: keep what is there."""
        if self.step in STEPS:
            if self.results.get(self.step) != "gut":
                self.results[self.step] = result or "uebersprungen"
                self.d.log.write("erstprobe", was=self.results[self.step], schritt=self.step)
                self._save(stand=self.results)
            i = STEPS.index(self.step) + 1
            self._go_to(STEPS[i] if i < len(STEPS) else DONE)

    def _succeed(self) -> None:
        self.reason = ""
        if self.results.get(self.step) != "gut":
            self.results[self.step] = "gut"
            self.d.log.write(
                "erstprobe",
                was="gut",
                schritt=self.step,
                **({"dauer_s": self.duration} if self.step == "sprechen" else {}),
            )
            self._save(stand=self.results)

    def click(self, message: dict) -> None:
        """tat: weiter, geh (wert: a step), nochmals (the whole step, or the download), hoeren (its
        voice), ja, nein (heard or not), kleiner, so_lassen, einstellung, spaeter, kennenlernen,
        neu (from the beginning, from the settings), and da and fort: the page is visible or not
        any more. weg: the user went elsewhere in the app.
        """
        action, value, morph = str(message.get("tat") or ""), str(message.get("wert") or ""), self.d
        if action == "neu":
            self.is_window_open = True
            self.start()
            return
        # also from the start page, which has the button while Windows blocks the microphone
        if action == "einstellung":
            from .introduction import open_microphone_settings

            open_microphone_settings(morph)
            return
        if not self.is_running:
            self._last = None
            self._show()
            return
        if action == "hoeren":
            threading.Thread(target=self._play, daemon=True).start()
            return
        with self._lock, texts.in_language(texts.base_language()):
            if action in ("da", "fort"):
                self.is_window_open = action == "da"
                self._last = None
                self._show()
                return
            self.is_window_open = True
            if action == "weiter":
                self._finish(DONE) if self.step == DONE else self._go_on()
                if not self.is_running:
                    morph.introduction.ask_for_way()  # only if it is missing
            elif action == "geh" and value in (*STEPS, DONE):
                self._go_to(value)
            elif action == "nochmals":
                if self.load_error:
                    self.load_error = ""
                    self._retry.set()
                else:
                    self._go_to(self.step)
            elif action == "ja" and self.step == "stimme":
                self._succeed()
                self._go_on()
            elif action == "nein" and self.step == "stimme":
                self.reason, self.has_played = "nicht_gehoert", False
            elif action == "kleiner" and self.smaller_model:
                self._take_smaller_model()
            elif action == "so_lassen":
                self.smaller_model = self.reason = ""
                self._save(modell_bleibt=True)
            # show the last page: where to find this again, and where the pictures go
            elif action == "spaeter" and self.step != DONE:
                self._do_not_show_again()
                self._go_to(DONE)
            elif action in ("spaeter", "weg"):
                self._finish("spaeter")
            elif action == "kennenlernen":
                has_spoken = self.results.get("sprechen") == "gut"
                self._finish(DONE)
                morph.introduction.start("name" if has_spoken else "")  # the key is already known
            self._show()

    # -- loading ----------------------------------------------------------------------------------
    def loading_started(self, model: str, is_new: bool) -> None:
        """From hearing.load_recogniser: this speech model is loading now.

        is_new: it is not on the PC yet.
        """
        self.loading_model, self._loaded_mb, self.load_error = (model, is_new), 0, ""

    def wants_retry(self) -> bool:
        """The speech model could not be downloaded.

        True: the user wants to try again. False: nobody is asked here.
        """
        if not self.is_running:
            return False
        self._retry.clear()
        self.load_error = "netz"
        until = self.clock() + WINDOW_TIMEOUT_S  # the page may still be loading
        while self.is_running and (
            self.is_window_open is True or self.is_window_open is None and self.clock() < until
        ):
            if self._retry.wait(0.2):
                return True
        return False

    def ready(self) -> bool:
        """It is listening now. True: the steps are running."""
        self.is_listening, self.loading_model, self.load_error, self.reason = True, None, "", ""
        self._step_since = self.clock()
        return self.is_running

    def no_microphone(self, reason: str) -> bool:
        """There is none ("kein_mikrofon"), or Windows blocks it ("gesperrt").

        True: the page says so, keep waiting for it.
        """
        self.loading_model, self.reason = None, reason
        return self.is_running

    def _take_smaller_model(self) -> None:
        from ..audio.hearing import model_is_here

        new_model, old_duration, self.reason = self.smaller_model, self.duration, ""
        self.loading_started(new_model, not model_is_here(new_model))

        def finished(ok: bool) -> None:
            with self._lock:
                self.loading_model = None
                if ok:
                    (
                        self.smaller_model,
                        self.heard,
                        self.duration,
                        self.previous_duration,
                        self._step_since,
                    ) = "", "", 0.0, old_duration, self.clock()
                else:
                    self.reason = "netz"

        self.d.smaller_speech_model(old_duration, finished)

    def handles_slow_model(self) -> bool:
        """Two sentences took too long.

        True: the user decides here, or has already decided to keep the model.
        """
        return self.is_visible or self._read().get("modell_bleibt") is True

    # -- what it hears ----------------------------------------------------------------------------
    def on_volume(self, volume: float) -> None:
        """From the ear, every block of sound while the page shows the level.

        Loud means clearly above the constant noise of the room.
        """
        if self.step != "mikrofon" or not self.is_listening:
            return
        self._recent_volumes.append(volume)
        self._loud_blocks += volume > max(min(self._recent_volumes) * 3.2, 0.006)
        if self._loud_blocks >= LOUD_BLOCKS and self.results.get("mikrofon") != "gut":
            with self._lock:
                self._succeed()

    def takes(self, text: str, with_key: object, duration: float | None) -> bool:
        """From the main program, before anything else: this sentence belongs here and is not a
        task. duration: from releasing the key until now, None: typed. "Stopp" always goes its
        usual way.
        """
        if not self.is_running or duration is None:
            return False
        from ..audio.hearing import smaller_model
        from ..language.understanding import means_stop, without_wake_word

        rest = without_wake_word(text, self.d.config["ohr"]["weckwoerter"])
        is_for_morph = with_key is True or rest is not None
        if not self.is_trying:
            if is_for_morph and not self.is_visible:
                # the first task is about to start, and the last page was never seen
                self._mention_pictures()
            return False
        if means_stop(text if rest is None else rest):
            return False
        if is_for_morph:
            self.d.log.write(
                "erstprobe",
                was="gehoert",
                schritt=self.step,
                taste=with_key is True,
                laenge=len(text),
            )
        with self._lock:
            if is_for_morph and self.step == "stimme":
                self._answer(text if rest is None else rest)
            elif with_key is True:
                if self.step == "mikrofon":  # the key was already held: that proves both
                    self._succeed()
                    self._go_to("sprechen")
                self.heard, self.duration = text, round(duration, 1)
                self._succeed()
                self.smaller_model = (
                    ""
                    if not self._is_too_slow(self.duration) or self._read().get("modell_bleibt")
                    else smaller_model(str(self.d.config["ohr"].get("modell_cpu") or "small")) or ""
                )
            elif self.step == "sprechen" and rest is not None and not self.heard:
                self.reason = "ohne_taste"
        return True

    def _answer(self, text: str) -> None:
        """Said in the third step: "Did you hear me?" can be answered by voice as well as by click.

        Anything else is shown with the note that it has no effect here yet.
        """
        from ..language.understanding import approval_word, is_yes_to_offer, norm

        if self.has_played and approval_word(text) == "nein":
            self.reason, self.has_played, self.heard = "nicht_gehoert", False, ""
        elif self.has_played and is_yes_to_offer(norm(text).partition(" ")[0]):
            self._succeed()
            self._go_on()
        else:
            self.reason, self.heard = "hier_nicht", text

    def key_was_silent(self) -> None:
        """From the ear: the key was held and the microphone delivered only silence."""
        if self.is_trying and self.step == "sprechen":
            self.reason = "stumm"

    def key_was_unclear(self) -> bool:
        """From the ear: there was sound with the key but no word. True: it is shown here."""
        if not self.is_trying or self.step != "sprechen":
            return False
        self.reason = "undeutlich"
        return True

    # -- playing the voice ------------------------------------------------------------------------
    def _play(self) -> None:
        morph = self.d
        if self.is_playing:
            morph.voice.silence()
            return
        if morph.voice.muted or not morph.voice.is_on:
            self.reason = "stimme_aus"
            return
        self.is_playing, self.has_played, self.reason, self.heard = True, False, "", ""
        try:
            with texts.in_language(texts.base_language()):
                morph.voice.say(T("erstprobe.stimme", ich=morph.wake_name()), show=lambda _: None)
            until = self.clock() + 30
            while morph.voice.speaking.is_set() and self.clock() < until:
                time.sleep(0.05)
        finally:
            self.has_played, self.is_playing = self.is_playing, False

    # -- the thread -------------------------------------------------------------------------------
    def _loop(self, run_number: int) -> None:
        while self.is_running and self._run_number == run_number:
            time.sleep(TICK_S)
            try:
                self.tick()
            except Exception as error:  # noqa: BLE001  a display must never stop it
                self.d.log.write("fehler_erstprobe", schritt=self.step, grund=repr(error)[:200])
                time.sleep(1.0)

    def tick(self) -> None:
        if not self.is_running:
            return
        morph, now, elapsed = self.d, self.clock(), self.clock() - self._step_since
        # no window: the conversation takes over
        if self.is_window_open is None and now - self._started_at > WINDOW_TIMEOUT_S:
            # the conversation says it itself before the first task
            self.step, self.owes_picture_note = "", False
            morph.log.write("erstprobe", was="ohne_fenster")
            # if the page loads after all, it should show the conversation and not a step that no
            # longer exists
            self._show()
            morph.introduction.start()
            return
        if self.loading_model is not None and self.loading_model[1] and not self.load_error:
            from ..audio.hearing import downloaded_bytes

            self._loaded_mb = downloaded_bytes(self.loading_model[0]) // MB
        if self._microphone != (microphone := str(morph.config["ohr"].get("mikrofon") or "")):
            self._microphone = microphone
            if self.step == "mikrofon":  # a different one: it has to be heard first as well
                self.results.pop("mikrofon", None)
                self._go_to("mikrofon")
        is_down = bool(morph.talk_key())
        if is_down and not self._is_key_down and self.reason not in ("kein_mikrofon", "gesperrt"):
            self.reason, self._step_since = "", now
        self._is_key_down = is_down
        if self.is_busy:  # what happens now says nothing about this step
            self._step_since = now
        if self.is_listening and not is_down and not self.reason and self.step not in self.results:
            if self.step == "mikrofon" and elapsed > SILENT_S:
                self.reason = "still"
            elif (
                self.step == "sprechen"
                and elapsed > NO_KEY_S
                and not morph.ear.recognising_key.is_set()
            ):
                self.reason = "keine_taste"
        elif self.reason == "still" and self.results.get("mikrofon") == "gut":
            self.reason = ""
        with self._lock:
            self._show()
