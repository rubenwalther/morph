"""Fixed commands that change a setting: model, account, voice, approval cards."""

from __future__ import annotations

from ..common import configuration
from ..common.texts import T, current_language
from .api_keys import SECOND, key_instructions, read_key
from .console import say


class SettingsChanges:
    """Applies a changed setting at once and remembers it."""

    def change_setting(self, what: str, value: str) -> str:
        """Change model, way, account or depth of thinking, for fixed commands and the tool
        `einstellung`. Returns the sentence for the user.
        """
        if what == "konto":
            from pathlib import Path

            import anthropic

            second, name = configuration.SECOND_ACCOUNT, configuration.SECOND_ACCOUNT_NAME
            spoken_name = configuration.second_account_name(current_language())
            key = read_key(SECOND if value == second else "anthropic")
            changes = self.config["gehirn"].get("konto", "privat") != value
            # never silently go on spending on the other account
            if (changes or value == second) and not key and self.way == "api":
                account_name = spoken_name if value == second else T("konto.privat_name")
                say(
                    T(
                        "kon.konto_schluessel",
                        name=account_name,
                        zweit=SECOND if value == second else "anthropic",
                    )
                )
                return T("konto.schluessel_fehlt", name=account_name)
            if (
                value == second
                and self.way == "abo"
                and not (Path.home() / f".claude-{second}").exists()
            ):
                say(T("kon.konto_anmelden", name=spoken_name, zweit=second))
                return T("konto.anmelden", name=spoken_name)
            self.config["gehirn"]["konto"] = value
            if changes:
                self.subscription_state = None  # the state belongs to the other account
            # Without a key for this account there is no client: the old one belonged to the other
            # account. API and helpers over the API then say that it is missing (api_is_ready)
            # instead of silently spending there.
            if key or changes:
                self.client = (
                    anthropic.Anthropic(api_key=key, max_retries=2, timeout=90) if key else None
                )
                if "api" in getattr(self, "ways", {}):
                    self.ways["api"].client = self.client
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml", "gehirn", "konto", value
            )
            self.log.write("einstellung", art="konto", wert=value)
            # the chat belongs to the old account
            separated = " " + T("chat.aus") if changes and self.chat.release() else ""
            # the prewarmed Claude Code belongs to the old account: discard it, start a new one
            self.warm_up()
            return (
                T("konto.zweit", name=spoken_name) if value == second else T("konto.privat")
            ) + separated
        # for "Think deeply" and "Think quickly"; works for the API (effort) and the subscription
        # (--effort)
        if what == "gruendlichkeit":
            return self.think(value) + (T("denken.nicht_lokal") if self.way == "lokal" else "")
        if what == "modell":
            # "Take Opus": the newest, Opus 5.6. Over the API 5.5, because the cost book does not
            # know the price of 5.6
            self.config["gehirn"]["modell"] = {
                "opus": "claude-opus-5-5"
                if self.config["gehirn"].get("weg") == "api"
                else "claude-opus-5-6",
                "opus55": "claude-opus-5-5",
                "opus56": "claude-opus-5-6",
                "sonnet": "claude-sonnet-5-5",
                "haiku": "claude-haiku-5-5",
                "fable": "claude-fable-5-2",
            }[value]
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml",
                "gehirn",
                "modell",
                self.config["gehirn"]["modell"],
            )
            self.log.write("einstellung", art="modell", wert=value)
            self.warm_up()
            name = {"claude-opus-5-5": "Opus 5.5", "claude-opus-5-6": "Opus 5.6"}.get(
                self.config["gehirn"]["modell"], value.capitalize()
            )
            return T("modell", name=name) + (T("modell.fable") if value == "fable" else "")
        from pathlib import Path

        from ..brain.subscription_brain import find_claude

        # before switch_way: otherwise weg = "api" would be in the file, and the next start would
        # fail
        if value == "api" and not self.api_is_ready():
            say("  " + key_instructions(self.config))
            return T(
                {"abo": "weg.api_fehlt.abo", "lokal": "weg.api_fehlt.lokal"}.get(
                    self.way, "weg.api_fehlt.sonst"
                )
            )
        second, name = configuration.SECOND_ACCOUNT, configuration.SECOND_ACCOUNT_NAME
        if (
            value == "abo"
            and self.config["gehirn"].get("konto") == second
            and not (Path.home() / f".claude-{second}").exists()
        ):
            say(
                T(
                    "kon.konto_anmelden",
                    name=configuration.second_account_name(current_language()),
                    zweit=second,
                )
            )
            return T(
                "weg.zweit_abmeldet", name=configuration.second_account_name(current_language())
            )
        if value == "abo" and not find_claude():
            say(T("kon.claude_fehlt"))
            return T("weg.claude_fehlt")
        # knowing about it only works through Claude Code
        separated = " " + T("chat.aus") if value != "abo" and self.chat.release() else ""
        self.switch_way(value)
        return T(f"weg.{value}") + separated

    def payment_words(self, on: bool) -> str:
        """Fixed command "Payment words lock on" / "off", also in the menu of the app; remembered in
        [pfoertner] zahlwoerter.

        Holds at once for gatekeeper, images and tools. Banks, payment services and fields for
        cards, accounts and passwords always stay blocked, and the browser helpers always block
        payment words.
        """
        self.config.rules.switches.number_words = on
        self.config.values.setdefault("pfoertner", {})["zahlwoerter"] = on
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "pfoertner", "zahlwoerter", on
        ):
            say(T("kon.tabelle_fehlt", tabelle="pfoertner"))
        self.log.write("einstellung", art="zahlwoerter", wert=on)
        return T("zahlwoerter.an" if on else "zahlwoerter.aus")

    def set_talkativeness(self, how_much: str = "", into_videos: bool | None = None) -> None:
        """How much Morph talks ("normal", "wenig", "nichts"), and whether into a video as well: at
        once and in the file.
        """
        changes = {
            **(configuration.talkativeness_lines(how_much) if how_much else {}),
            **({} if into_videos is None else {"nicht_hineinreden": not into_videos}),
        }
        for name, value in changes.items():
            self.config["mund"][name] = value
            configuration.save_value(configuration.ROOT / "einstellungen.toml", "mund", name, value)
        self.log.write("einstellung", art="redet", wert=str(changes))
        if how_much:
            self.voice.is_on = changes["an"]
        if into_videos is not None:
            self.set_up_voice_approval()

    def set_bilingual(self) -> None:
        """Setting [ohr] zweisprachig: a whole sentence in the other language is written down like
        that. Only on the graphics card.
        """
        if self.ear is None or getattr(self.ear, "on_cpu", True):
            return
        from ..audio.spoken_language import SpokenLanguage

        self.ear.spoken_language = (
            SpokenLanguage(self.log.write) if self.config["ohr"].get("zweisprachig", True) else None
        )
