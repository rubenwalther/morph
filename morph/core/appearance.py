"""How Morph looks and sounds: size, theme, language, video mode."""

from __future__ import annotations

import time

from ..common import configuration
from ..common.texts import T
from .console import say


class Appearance:
    """Changes the appearance at once and remembers it."""

    # -- video mode (video_mode.py) ---------------------------------------------------------------
    def video_mode(self, on: bool, announcement: bool = False) -> str:
        """Fixed command "Video mode on" / "off", also in the menu of the app; remembered in
        [buehne] videomodus.

        On: figure, drawings and stopwatch can be seen in screen recordings (OBS, Game Bar); before
        each of its own screenshots the stage hides briefly. Returns the sentence for the user.
        """
        curtain = getattr(self, "curtain", None)
        ok = curtain.switch(on) if curtain is not None else not on
        if on and not ok:
            return T("video.geht_nicht")
        self.config.values.setdefault("buehne", {})["videomodus"] = on
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "buehne", "videomodus", on
        ):
            say(T("kon.tabelle_fehlt", tabelle="buehne"))
        self.log.write("einstellung", art="videomodus", wert=on)
        # [buehne] video_stumm: no voice in the video, only the speech bubble
        mute = on and configuration.is_muted_in_video(self.config)
        if getattr(self, "voice", None) is not None:
            # announcement (fixed command): the sentence for it can still be heard, Morph only goes
            # mute afterwards (_run_fixed sets it)
            self._mute_afterwards = bool(announcement and mute)
            self.voice.muted = mute and not announcement
        if on:
            return T("video.an") + (T("video.stumm") if mute else "")
        return T("video.aus") if ok else T("video.aus_offen")

    # whoever says "Take that away" twice in a row means the drawing both times
    _look_since = _wiped_at = -1e9

    def appearance(self, tone: str) -> str:
        """Fixed command "Make the board bright", also in the menu: [buehne] aussehen, remembered.

        Holds at once, also for what is there already. Returns the sentence for the user.
        """
        self._look_since = time.monotonic()
        self.config.values.setdefault("buehne", {})["aussehen"] = tone
        self.stage.send({"art": "tafel", "ton": tone})
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "buehne", "aussehen", tone
        ):
            say(T("kon.tabelle_fehlt", tabelle="buehne"))
        self.log.write("einstellung", art="aussehen", wert=tone)
        return T(f"aussehen.{tone}")

    def size(self, what: str, how: str) -> str:
        """Fixed command "Make yourself bigger", "Bigger writing": [buehne] figur or schrift,
        remembered.

        how: "groesser", "kleiner" or the level itself. Returns the sentence for the user.
        """
        levels, now = (
            {"figur": configuration.FIGURE_SIZES, "schrift": configuration.FONT_SIZES}[what],
            configuration.size_of(self.config, what),
        )
        i = (
            levels.index(now) + (1 if how == "groesser" else -1)
            if how in ("groesser", "kleiner")
            else levels.index(float(how))
        )
        if not 0 <= i < len(levels):
            return T(f"groesse.{what}.ende")
        self.config.values.setdefault("buehne", {})[what] = levels[i]
        self.show_size()
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "buehne", what, levels[i]
        ):
            say(T("kon.tabelle_fehlt", tabelle="buehne"))
        self.log.write("einstellung", art=what, wert=levels[i])
        return T(f"groesse.{what}")

    def show_size(self) -> None:
        """Both sizes to the stage at once; they are only sent in one place (controls.py).

        The app reads them itself.
        """
        self.controls.show_size()

    def show_skin(self) -> None:
        """[buehne] skin, [aurora] bewegung and look to the stage at once: Morph or Aurora.

        At the start only if it is not Morph, who is there already.
        """
        now = configuration.skin(self.config)
        if now != getattr(self, "_skin", None) and (
            now["wer"] != configuration.SKINS[0] or hasattr(self, "_skin")
        ):
            self._skin = now
            self.stage.send({"art": "skin", **now})

    def video_mode_now(self, on: bool) -> str:
        """In the middle of a task: holds at once, also being mute.

        Only a short sentence in the bubble, otherwise Morph would interrupt itself.
        """
        sentence = self.video_mode(on)
        if on and sentence != T("video.geht_nicht"):
            sentence = T(
                "video.jetzt_stumm" if getattr(self.voice, "muted", False) else "video.jetzt_an"
            )
        self._only_show(sentence)
        return sentence

    def _video_hint(self) -> None:
        """At a start in video mode and mute: say on the console and once in the bubble why nothing
        can be heard.
        """
        if (self.config.values.get("buehne") or {}).get("videomodus") is True and getattr(
            self.voice, "muted", False
        ):
            say(T("video.start"))
            self.bubble(T("video.start"))

    def language(self, language: str) -> str:
        """Fixed command "Switch to English" / "Auf Deutsch umstellen": [ohr] sprache, remembered in
        einstellungen.toml.

        Holds at once for recognition, announcements, stage and Claude (the instructions are made
        anew for each task); a prewarmed Claude Code on the subscription still has the old
        instructions and is restarted.
        """
        from ..common import texts

        self.config["ohr"]["sprache"], self._last_language = language, None
        texts.set_language(language)
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "ohr", "sprache", language
        ):
            say(T("kon.tabelle_fehlt", tabelle="ohr"))
        self.log.write("einstellung", art="sprache", wert=language)
        watch = getattr(self, "_stopwatch", None)
        # the stopwatch is there already: title and median in the new language
        if watch is not None and not watch.get("laeuft"):
            state, more = watch.get("zuletzt") or ("bereit", {})
            self._show_stopwatch(state, **more)
        subscription = getattr(self, "ways", {}).get("abo")
        if subscription is not None:
            subscription.write_instructions()
            subscription.discard()
        self.warm_up()
        return T(f"sprache.{language}")

    def _video_mode_off(self, reason: str) -> None:
        """The curtain switched off video mode because of an error (no confirmation before a
        screenshot): remember and say it.
        """
        self.config.values.setdefault("buehne", {})["videomodus"] = False
        try:
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml", "buehne", "videomodus", False
            )
        except OSError as error:
            self.log.write("fehler", name="videomodus_merken", grund=repr(error)[:200])
        say(T("kon.video_aus", grund=reason))
        if getattr(self, "voice", None) is not None:
            self.voice.muted = False  # without video mode Morph speaks again as [mund] an says
        self.bubble(T("blase.videomodus_aus"))
