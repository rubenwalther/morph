"""Finding, checking and changing the microphone, and the speech model behind it."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..app import app_link
from ..audio import audio_inputs
from ..common import configuration
from ..common.texts import T
from .console import say

if TYPE_CHECKING:
    from faster_whisper import WhisperModel


class Microphones:
    """Keeps listening possible and says what is missing."""

    # -- microphone and speech model --------------------------------------------------------------
    def _graphics_card_full(self) -> WhisperModel | None:
        """The memory of the graphics card is full: load the small model for the processor, until
        the next start.

        Runs in the thread of the recogniser, which waits for that long. None if that does not work
        either.
        """
        model = self.config["ohr"].get("modell_cpu", "small")
        say(T("kon.karte_voll", neu=model))
        self.log.write("grafikkarte_voll", neu=model)
        try:
            from faster_whisper import WhisperModel

            smaller = WhisperModel(model, device="cpu", compute_type="int8")
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler_modell_cpu", grund=repr(error)[:200])
            return None
        self._hears_without_card("voll")
        self.bubble(T("ohr.karte_voll"), red=True)
        self.voice.say(T("ohr.karte_voll"))
        return smaller

    # this PC has a graphics card, but the speech recognition has to do without it until the next
    # start
    is_without_card = False

    def _hears_without_card(self, reason: str) -> None:
        """Slower, and with a model that understands less: the user would only notice that Morph
        hears badly.
        """
        self.is_without_card = True
        self.log.write("ohr_ohne_karte", grund=reason)

    def _recognition_too_slow(self, seconds: float) -> None:
        """On the processor, two sentences in a row took too long: change to the next smaller speech
        model.

        At the first start Morph asks for that (first_try.py), and "leave it like this" also counts
        later.
        """
        if not self.first_try.handles_slow_model():
            self.smaller_speech_model(seconds)

    def smaller_speech_model(
        self, seconds: float, then: Callable[[bool], object] = lambda ok: None
    ) -> None:
        """Load it in a thread of its own; until then Morph goes on listening with the old one.

        It is only remembered on a PC that always listens on the processor. Where the graphics card
        is only missing this time, one bad day would otherwise make it hear badly for good.
        then(ok): whether it now listens with it.
        """
        from ..audio.hearing import smaller_model

        new_name = smaller_model(self.config["ohr"].get("modell_cpu", "small"))
        if new_name is None or getattr(self, "_model_changing", False):
            then(False)
            return
        self._model_changing = True

        def load() -> None:
            ok = False
            try:
                say(T("kon.modell_kleiner", s=f"{seconds:.0f}", neu=new_name))
                from faster_whisper import WhisperModel

                self.ear.recogniser = WhisperModel(new_name, device="cpu", compute_type="int8")
                ok = True
                self.config["ohr"]["modell_cpu"] = new_name
                if not self.is_without_card:
                    configuration.save_value(
                        configuration.ROOT / "einstellungen.toml", "ohr", "modell_cpu", new_name
                    )
                until = "neustart" if self.is_without_card else "immer"
                self.log.write("einstellung", art="modell_cpu", wert=new_name, dauer=until)
                key = "bis_start" if self.is_without_card else "fertig"
                say(T(f"kon.modell_kleiner_{key}", neu=new_name))
            # no network for the download: the old model stays, slow, but it works
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler_modell_cpu", grund=repr(error)[:200])
            finally:
                self._model_changing = False
                then(ok)

        threading.Thread(target=load, daemon=True).start()

    def _check_microphone(self) -> None:
        """If the microphone has delivered nothing for 5 seconds (headset asleep, USB connected
        anew), Morph hears nothing.

        Not even with the talk key. Then it says so and starts the recording anew, at most once a
        minute.
        """
        ear = self.ear
        last_block = getattr(ear, "last_block", None) if ear is not None else None
        if last_block is None:
            return
        if time.monotonic() - last_block < 5:
            # sound really comes again: opening it alone already counts as a sign of life
            if last_block - getattr(self, "_microphone_tried_at", -1e9) > 6:
                self._said_microphone = False
            return
        if time.monotonic() - getattr(self, "_microphone_tried_at", -1e9) < 60:
            return
        self._microphone_tried_at = time.monotonic()
        # there is none at all: if the user plugs one in, the guard reports it
        if (devices := audio_inputs.connected_inputs()) is not None and not devices[0]:
            return
        self.log.write("mikrofon_still", sekunden=round(time.monotonic() - last_block, 1))
        # say it once, then only try again silently (every minute)
        if not getattr(self, "_said_microphone", False):
            self._said_microphone = True
            self.voice.say(T("mikrofon.neu"))
        threading.Thread(target=ear.restart, daemon=True).start()

    def _microphones_changed(self, added: list, removed: list, standard: str) -> None:
        """A microphone was added or went away, or Windows takes another one as its standard:
        afterwards Morph listens through the right one.

        If one is set and there, Morph stays with it and says how to change.
        """
        ear = self.ear
        if ear is None:
            return
        self.log.write("mikrofone", neu=added, weg=removed, standard=standard)
        if added:
            self._new_microphone = added[-1]
        before, failed = ear.device_name(), 0
        # only when Morph is not speaking and the user is not in the middle of a sentence, however
        # long that takes. If the microphone is gone, no sentence arrives any more
        while failed < 3:
            ok = (
                False
                if self.talk_key() or (ear.talking() and not ear.deaf())
                else ear.restart(True)
            )
            if ok:
                break
            failed += ok is None
            time.sleep(0.5)
        else:  # none is left, or it does not open: say it once. The guard reports the next one
            devices = audio_inputs.connected_inputs()
            self.bubble(
                T("mikrofon.geht_nicht", name=standard or "?")
                if devices and devices[0]
                else T("mikrofon.warte"),
                red=True,
            )
            return
        now = ear.device_name()
        if now != before:
            # otherwise the window would still show the one from the start
            say(T("kon.mikrofon", name=now))
            self.bubble(T("mikrofon.jetzt", name=now))
        elif added and not audio_inputs.same_device(added[-1], now):
            self.bubble(T("mikrofon.gefunden", name=added[-1]))

    def microphone_command(self, what: str, name: str = "") -> str:
        """Name or change the microphone: the new one, one by its name, the standard one."""
        ear, devices = self.ear, audio_inputs.connected_inputs()
        all_names, standard = devices or ((), "")
        if ear is None:
            return T("mikrofon.keines")
        if what == "welches":
            now = ear.device_name()
            others = [
                name_there
                for name_there in all_names
                if name_there and not audio_inputs.same_device(name_there, now)
            ]
            self.log.write(
                "mikrofon",
                name=now,
                standard=standard,
                fest=str(self.config["ohr"].get("mikrofon") or ""),
            )
            return (
                (T("mikrofon.welches", name=now) if now != "?" else T("mikrofon.keines"))
                + (
                    " " + T("mikrofon.standard", name=standard)
                    if standard and now != "?" and not audio_inputs.same_device(now, standard)
                    else ""
                )
                + (" " + T("mikrofon.auch", namen=", ".join(others)) if others else "")
            )
        new_name = getattr(self, "_new_microphone", "")  # perhaps unplugged again already
        target = (
            ""
            if what == "standard"
            else audio_inputs.find(name, all_names)
            if name
            else new_name
            if new_name in all_names
            else next(
                (
                    name_there
                    for name_there in all_names
                    if name_there and not audio_inputs.same_device(name_there, ear.device_name())
                ),
                "",
            )
        )
        if what != "standard" and not target:
            return T(
                "mikrofon.nicht_gefunden",
                namen=", ".join(name_there for name_there in all_names if name_there) or "?",
            )
        from ..audio.hearing import remember_microphone, short_name

        short, before = short_name(target) if target else "", self.config["ohr"]["mikrofon"]
        # often two are called "Realtek": then the whole name
        if sum(short.lower() in name_there.lower() for name_there in all_names) > 1:
            short = target
        self.config["ohr"]["mikrofon"] = short
        self.voice.silence()
        for _ in range(20):
            if (ok := ear.restart(True)) is not False:
                break
            time.sleep(0.1)
        if not ok:  # back to the old one, otherwise Morph would be deaf afterwards
            self.config["ohr"]["mikrofon"] = before
            ear.restart(True)
            return T("mikrofon.geht_nicht", name=target or standard or "?")
        try:
            remember_microphone(configuration.ROOT / "einstellungen.toml", short)
        except OSError as error:
            self.log.write("fehler_einstellung", art="mikrofon", grund=repr(error)[:200])
        self.log.write("einstellung", art="mikrofon", wert=short)
        return T("mikrofon.jetzt", name=ear.device_name())

    def _wait_for_microphone(self) -> None:
        """At the start there is no microphone at all, or Windows blocks it: do not give up, wait
        until one is there or allowed.

        Typing and clicking work meanwhile, and the app names the reason. Only without the app and
        without a conversation that could say it does Morph end with a blocked one: then the
        terminal says what to do (_without_microphone).
        """
        said, tries = "", 0
        while True:
            try:
                self.ear.start()
                self.ear.missing = ""
                return
            except Exception as error:  # noqa: BLE001 - mostly sounddevice.PortAudioError
                devices = audio_inputs.connected_inputs()
                if devices is None or devices[0]:
                    if not self._microphone_missing("gesperrt"):
                        if not app_link.is_app_connected():
                            self._without_microphone(error)
                        if said != "gesperrt":
                            said = "gesperrt"
                            self.log.write("fehler_mikrofon", grund=repr(error)[:200])
                            self.figure.loading = False
                            say(T("blase.kein_mikrofon"))
                            self.bubble(T("blase.kein_mikrofon"), red=True)
                    # often at first: perhaps the user is allowing it right now
                    time.sleep(min(3 + tries // 20, 15))
                    tries += 1
                    self._reload_audio()
                    continue
            self._microphone_missing("kein_mikrofon")
            if said != "kein_mikrofon":
                said = "kein_mikrofon"
                self.figure.loading = False
                say(T("mikrofon.warte"))
                self.bubble(T("mikrofon.warte"), red=True)
            while not (audio_inputs.connected_inputs() or ((),))[0]:
                time.sleep(audio_inputs.LOOK_EVERY_S)
            time.sleep(1)  # Windows is still setting it up
            self._reload_audio()

    def _microphone_missing(self, reason: str) -> bool:
        """True: at the first start somebody shows or says it already, and Morph goes on waiting for
        it.
        """
        self.ear.missing = reason
        return self.first_try.no_microphone(reason) or self.introduction.no_microphone(reason)

    def _reload_audio(self) -> None:
        """Start PortAudio anew, but never while Morph itself is speaking (it does so in the
        introduction): that would tear down the whole program.
        """
        while True:
            with audio_inputs.exclusive_portaudio():
                if not self.voice.sounding.is_set():
                    audio_inputs.read_anew()
                    return
            time.sleep(0.2)

    def _without_microphone(self, error: Exception) -> None:
        """Say clearly what is missing, tidy up and end with code 13: the app does not take that for
        a crash and does not restart.
        """
        self.log.write("fehler_mikrofon", grund=repr(error)[:200])
        self._give_up(
            T("kon.mikrofon_gesperrt", fehler=type(error).__name__), T("blase.kein_mikrofon")
        )
