"""No need to know any modes: the user says what they want, and this module connects it with what
Morph can already do.

intents.py says what a sentence means. This module says what comes of it: documents
(known_folders.py, documents.py), routines recognised by their meaning (routine_matching.py,
learned_routines.py), showing or doing (guide.py), "Warum hast du das gemacht?" (deeds.py), "Was
kannst du hier?" (window_tips.py), talking less (habits.py), restart and log (app.py). The main
program, everyday.py and understanding.py each have only a small entry point to it.

Two rules: what can be done at once never costs a round with Claude, and what is not certain goes to
Claude unchanged. d: the main program.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from ..app import app_link
from ..brain.effort import rank
from ..common import configuration
from ..common.texts import T
from ..desktop import window_tips
from ..desktop.known_folders import KnownFolders, fits
from ..tasks import routine_matching
from ..tasks.habits import is_correction
from . import intents
from .understanding import Command, no_to_offer, norm, without_wake_word

KINDS = frozenset({"grund", "hier", "knapp", "eigene", "unterlagen"})
# What the app does if the user says it instead of clicking in the menu or the window
# (app._on_spoken_request), and what Morph shows for it; empty: it only says so once it has worked,
# or it restarts at once
APP_REQUESTS = {
    "fenster": "eigene.protokoll",
    "bericht": "eigene.protokoll",
    "ordner": "eigene.protokoll",
    "kopieren": "eigene.kopiert",
    "autostart": "",
    "verbinden": "eigene.verbinden",
    "debug": "",
}
# a question waits at most this long for the first pages to be read; then Claude searches by itself
FIRST_PAGES_S = 2.5
QUOTA_LOW_FROM = 80  # percent
_ONLY_NAME = re.compile(
    r"^(?:(?:ja|nein|nimm|ich\s+mein\w*|in|im|zu|zum|zur|für|aus|das|die|den|dem|der|fach|ordner|"
    r"unterlagen|mein\w*|the|folder|for|on|my|use|i\s+mean)\s+)+",
    re.I,
)
_ORDINALS = (
    re.compile(r"\b(?:erste\w*|eins|first|one)\b"),
    re.compile(r"\b(?:zweite\w*|zwei|second|two|andere\w*|other)\b"),
    re.compile(r"\b(?:dritte\w*|drei|third|three)\b"),
)


class FollowUp(str):
    """An offer (everyday.angebot) that is followed by more than a sentence.

    action(with_key): after the yes. on_answer(command, text, with_key): any other answer; True
    means it is dealt with. As text it is what would be carried out again otherwise. needs_real_key:
    the yes needs a click or the real key (understanding.only_real_key). question: what to ask if
    its turn only comes after the task (_change_after_task).
    """

    action: Any
    on_answer: Any
    needs_real_key: bool
    question: str
    level: str  # what may be done at once (settings_by_claude.py), if it comes after a task

    def __new__(
        cls,
        sentence: str,
        action: Any = None,
        on_answer: Any = None,
        needs_real_key: bool = False,
        question: str = "",
    ) -> FollowUp:
        follow_up = super().__new__(cls, sentence)
        follow_up.action, follow_up.on_answer, follow_up.needs_real_key, follow_up.question = (
            action,
            on_answer,
            needs_real_key,
            question,
        )
        return follow_up


def quota_is_low(quota: Any) -> bool:
    """Is more than four fifths of the subscription's quota used up in one of its windows (five
    hours, week)?
    """
    if not isinstance(quota, dict):
        return False
    windows = (
        [
            quota,
            *(
                window
                for window in (quota.get("unifiedWindows") or {}).values()
                if isinstance(window, dict)
            ),
        ]
        if isinstance(quota.get("unifiedWindows") or {}, dict)
        else [quota]
    )
    shares = [
        float(window["utilization"])
        for window in windows
        if isinstance(window.get("utilization"), (int, float))
    ]
    # Claude Code reports 0.84 for 84 percent
    return any((share if share > 2 else share * 100) >= QUOTA_LOW_FROM for share in shares)


def _or_list(names: list[str]) -> str:
    names = [f"«{name}»" for name in names]
    return names[0] if len(names) == 1 else T("hier.oder", a=", ".join(names[:-1]), b=names[-1])


class NoModes:
    def __init__(self, morph: Any, data: Path | None = None) -> None:
        self.d = morph
        self.documents = KnownFolders(data / "unterlagen.json" if data else None)
        self.repeated = routine_matching.RepeatedTasks(data / "wiederholt.json" if data else None)
        self._ready_for = ""  # for this sentence the folder is ready already
        self._is_about_folder = False  # is the running task about the open folder?

    # -- what Claude knows about Morph itself with every sentence ---------------------------------
    def text(self) -> str:
        """At most three lines, and only what differs from the default: what is set or running, the
        quota if it is low, what Morph has just done, and which reflexes it knows. All of it is
        ready already, nothing is collected here.
        """
        morph = self.d
        try:
            config, values = morph.config, morph.config.values
            active = [
                label
                for label, is_so in (
                    ("hört immer zu", morph.always_listens()),
                    ("hört frei zu, auch ohne Ihren Namen", morph.acts_freely()),
                    ("Persistent-Modus an", configuration.is_persistent(config)),
                    ("Videomodus an", (values.get("buehne") or {}).get("videomodus") is True),
                    ("Stimme aus, er liest nur", not getattr(morph.voice, "is_on", True)),
                    (
                        "er hat Sie klein gemacht"
                        if morph.tools._way == "klein"
                        else "er hat Sie weggeschickt",
                        morph.tools._is_small or morph.tools.was_sent_away(),
                    ),
                    (
                        f"Denkstufe {rank(config['gehirn'].get('gruendlichkeit')) + 1} von 5",
                        rank(config["gehirn"].get("gruendlichkeit")) > 0,
                    ),
                )
                if is_so
            ]
            active += (
                morph.addons.now_running() if getattr(morph, "addons", None) is not None else []
            )
            line = "Eingestellt: " + ", ".join(active) + "." if active else ""
            if morph.way == "abo" and quota_is_low(getattr(morph, "subscription_state", None)):
                from ..brain.subscription_brain import quota_sentence

                line = f"{line} {quota_sentence(morph.subscription_state)}".strip()
        except Exception as error:  # only for information: a task never fails because of it
            morph.log.write("fehler_selbst", grund=repr(error)[:200])
            line = ""
        figure = place_text = ""
        try:
            figure = morph.tools.figure_text()
            if morph.in_a_film():
                figure = (
                    f"{figure} Vorn läuft etwas im Vollbild und mit Ton: nur genau das, "
                    f"wonach er fragt, in wenigen Wörtern, nie alles, was dort eingeblendet "
                    f"ist."
                ).strip()
        except Exception as error:  # the same here
            morph.log.write("fehler_selbst", grund=repr(error)[:200])
        if getattr(morph, "addons", None) is not None:
            try:
                place_text = morph.addons.workspace.text()
            except Exception as error:  # the same here
                morph.log.write("fehler_selbst", grund=repr(error)[:200])
        reflexes = getattr(morph, "everyday_reflexes", None)
        brevity = (
            f"So will es der Nutzer: {T('knapp.gewohnheit')}."
            if configuration.talkativeness(morph.config) == "wenig"
            else ""
        )
        return "\n".join(
            part
            for part in (
                line,
                figure,
                place_text,
                brevity,
                morph.tools.deeds.just_now(),
                reflexes.text() if reflexes is not None else "",
            )
            if part
        )

    # -- the sentence -----------------------------------------------------------------------------
    def interpret(self, command: Command, text: str) -> Command:
        """From the main program if no fixed sentence matches: does the user mean a learned routine
        without saying "Ablauf"?
        """
        if command.kind != "frei":
            return command
        if (
            self_adjusting := getattr(self.d, "self_adjusting", None)
        ) is not None and self_adjusting.means_undo(
            without_wake_word(text, self.d.config["ohr"]["weckwoerter"]) or text
        ):
            return Command("umstellen", text, ("zurueck",))
        if is_correction(text):
            self.repeated.was_wrong()
            if (reflexes := getattr(self.d, "everyday_reflexes", None)) is not None:
                reflexes.was_wrong()
            if (tools := getattr(self.d, "tools", None)) is not None:
                # "Nein, falsch": also the button it learned while doing so
                tools.features.known_buttons.was_wrong()
        routines = getattr(self.d, "routines", None)
        if routines is None or not routines.entries or getattr(self.d, "way", "") == "lokal":
            return command
        matches = routine_matching.meant_routines(routines.entries.values(), text)
        if len(matches) == 1:
            return Command("ablauf", text, ("machen", matches[0]["name"], text))
        return (
            Command(
                "ablauf", text, ("welcher", "|".join(routine["name"] for routine in matches), text)
            )
            if matches
            else command
        )

    def leave_to_claude(self, command: Command) -> bool:
        """If Morph itself is not certain, Claude answers."""
        if command.kind == "grund":
            return not self.d.tools.deeds.answer(*command.parts)
        if command.kind == "hier":
            return not self._here()
        return command.kind == "unterlagen" and self._means_screen(command.text)

    def answer(self, command: Command) -> bool:
        """What Morph answers or does by itself. False: it is Claude's turn."""
        morph = self.d
        if command.kind == "unterlagen":
            return self._documents_command(command)
        if command.kind == "grund":
            sentence = morph.tools.deeds.answer(*command.parts)
            if sentence:
                morph.reply(sentence)
            return bool(sentence)
        if command.kind == "hier":
            sentence = self._here()
            if sentence:
                morph.reply(sentence)
                self._listen_on()
            return bool(sentence)
        if command.kind == "knapp":
            what = command.parts[0]
            changes: dict[str, dict[str, Any]] = {
                "an": {"how_much": "wenig"},
                "aus": {"how_much": "normal"},
                "nicht_hinein": {"into_videos": False},
                "hinein": {"into_videos": True},
            }
            morph.set_talkativeness(**changes[what])
            morph.reply(T(f"knapp.{what}"))
            return True
        return self._app_request(command.parts[0])

    def _app_request(self, what: str) -> bool:
        """What was only possible in the menu of the app or with the mouse before."""
        morph = self.d
        if what == "einstellungen":
            morph.controls._settings({})
        elif what == "tippen":
            morph.stage.send({"art": "tippen"})
        # started in PowerShell: nobody starts it again, and the log is the window itself
        elif not os.environ.get("DIRIGENT_APP_PID", "").isdigit():
            morph.reply(T("eigene.protokoll_hier" if what == "protokoll" else "eigene.ohne_app"))
        elif what == "protokoll":
            print(app_link.format_message("protokoll", prefix=app_link.prefix_for()), flush=True)
            morph._only_show(T("eigene.protokoll"))
        elif (kind := what.partition(":")[0]) in APP_REQUESTS:
            app_link.send("app", {"was": what})
            if APP_REQUESTS[kind]:
                morph._only_show(T(APP_REQUESTS[kind]))
        else:
            morph.end(what)
        return True

    def _listen_on(self) -> None:
        """Afterwards it listens for a moment without the wake word, as after every question
        (everyday.stimme_fertig).
        """
        everyday, voice = self.d.everyday, self.d.voice
        everyday._question_coming, everyday._only_yes, everyday._is_noisy = True, False, False
        if getattr(voice, "muted", False) or not getattr(voice, "is_on", True):
            everyday.voice_done()

    # -- "Was kannst du hier?" --------------------------------------------------------------------
    def _front(self) -> tuple[str, str]:
        try:
            target = self.d.hands.front_target()
            return str(target.process), str(target.title)
        except Exception:  # Windows does not say anything right now: Claude answers
            return "", ""

    def _here(self) -> str:
        from ..safety.gatekeeper import why_blocked

        process, title = self._front()
        if not process or title == "Program Manager" or "morph läuft" in title.lower():
            return ""
        if why_blocked(process, title, self.d.config.rules):
            return T("hier.gesperrt")
        open_folder = self.documents.from_title(title)
        routines = getattr(self.d, "routines", None)
        return window_tips.tip_sentence(
            process,
            title,
            routines.entries.values() if routines is not None else (),
            open_folder.name if open_folder else "",
        )

    # -- documents --------------------------------------------------------------------------------
    def _means_screen(self, text: str) -> bool:
        """ "Warum ist im Skript ein Fehler?" in front of the editor means the program there."""
        # otherwise it does not even ask Windows
        if not (intents._SCRIPT.search(text) or intents._CODE.search(text)):
            return False
        return intents.means_screen(
            text,
            window_tips.kind_of(*self._front())[0] in ("code", "terminal"),
            bool(getattr(getattr(self.d, "folder", None), "is_open", False)),
        )

    def _documents_command(self, command: Command) -> bool:
        """True: Morph has answered or asked.

        False: Claude answers, with the folder if one is certainly meant.
        """
        morph, documents, folder = self.d, self.documents, self.d.folder
        before, after, mine, kind = command.parts
        if morph.chat.task_from_chat:  # a chat never releases a folder
            return False
        if morph.way == "lokal":
            morph.reply(T("ordner.lokal"))
            return True
        name, is_certain = before or after, intents.is_certain(command.text)
        path = documents.known(name) if name else None
        # it is open already: what follows "Unterlagen zu" is the question
        if path is None and folder.is_open and not before:
            path = folder.path
        # "in den Unterlagen vom Zahnarzt": no reason to search or ask
        if path is None and not is_certain:
            return False
        if path is None and name:
            candidates = self._search(name)
            if morph.stop.is_set():
                return True
            if candidates:
                self._ask_about_folder(candidates, name, command)
                return True
            if before:
                folder.hint = (
                    f"Einen Ordner '{name[:60]}' fand das Programm nicht. Steht die "
                    f"Antwort nicht auf dem Bildschirm, fragen Sie ihn kurz, wo er "
                    f"liegt, und laden Sie ihn dann selbst mit `ordner`."
                )
                return False
        if path is None:
            process, title = self._front()
            path = documents.from_title(title)
            # the script is open in front
            if path is None and window_tips.kind_of(process, title)[0] in (
                "pdf",
                "word",
                "powerpoint",
            ):
                return False
        known = documents.names()
        if path is None and len(known) == 1:
            path = documents.known(known[0])
        if path is None:
            self._ask_which(known, command)
            return True
        if not (folder.is_open and folder.path == path) and not (
            reachable := documents.is_reachable(path)
        ):
            if reachable is None:
                folder.hint = (
                    f"Der Ordner '{path.name}' antwortet gerade nicht, wohl ein "
                    f"getrenntes Netzlaufwerk oder ein Stick. Sagen Sie das in einem "
                    f"Satz."
                )
                return False
            documents.has_vanished(path)
            # moved or deleted: search again, and the first yes needs the key again
            return self._documents_command(command)
        return self._use_folder(path, before or (after if documents.known(after) else ""), command)

    def _use_folder(self, path: Path, name: str, command: Command) -> bool:
        morph, documents, folder = self.d, self.documents, self.d.folder
        if not folder.is_open or folder.path != path:
            documents.by_itself, documents.for_a_while = True, False
            morph.log.write("unterlagen", neu=True)
            folder.open(path)
        documents.remember(name, path)
        folder.is_resting, folder.is_asked, self._is_about_folder = False, True, True
        if command.parts[3] == "lernen":
            documents.used()
            morph.reply(T("unterlagen.dabei", name=path.name))
            self._listen_on()
            return True
        morph.bubble(T("unterlagen.schaue", name=path.name))
        self._ready_for = command.text
        documents.used(command.text)
        folder.look_up(
            self._question_of(command.text), FIRST_PAGES_S, morph.tools.raise_if_interrupted
        )
        return False

    @staticmethod
    def _question_of(text: str) -> str:
        """Without "Was steht in meinen Unterlagen": these words are in the files too."""
        return " ".join(
            word
            for word in intents.DOCUMENTS.sub(lambda match: match["nach"] or " ", text).split()
            if norm(word)
            not in ("was", "steht", "sagt", "sagen", "erklär", "erkläre", "such", "suche")
        )

    def confirmed_folders(self, name: str, search: Any) -> list[Path]:
        """For "Ordner-Modus X": the confirmed folder of this name if it is there, otherwise none;
        without one, whatever search() finds.
        """
        if (path := self.documents.known(name)) is None:
            found: list[Path] = search()
            return found
        if reachable := self.documents.is_reachable(path):
            return [path]
        if reachable is False:
            self.documents.has_vanished(path)
        return []

    def _search(self, name: str) -> list[Path]:
        from ..content.documents import ROOTS, find

        morph = self.d
        morph.bubble(T("unterlagen.suche", name=name))
        own_roots = (morph.config.values.get("ordner") or {}).get("wurzeln")
        roots = (
            [str(x) for x in own_roots]
            if isinstance(own_roots, list) and own_roots
            else [*ROOTS, *(root for root in (os.environ.get("OneDrive"),) if root)]  # noqa: SIM112 - its name on Windows
        )
        return [folder for folder in find(name, roots, margin=0.06) if fits(name, folder)][:3]

    def _ask_about_folder(self, candidates: list[Path], name: str, command: Command) -> None:
        """ "Meinen Sie den Ordner Numerik?" Once per folder, because afterwards its content goes to
        Claude: the yes must certainly come from the user, or be a click. A no asks about the
        next one.
        """
        morph, folder = self.d, candidates[0]

        def on_yes(with_key: bool) -> None:
            self.documents.remember(name, folder)
            morph.log.write("unterlagen", bestaetigt=True)
            morph.everyday._accept(command.text, with_key)

        def on_answer(other_command: Command, text: str, with_key: bool) -> bool:
            refusal = no_to_offer(text)
            if refusal is None or morph.is_busy():
                return False
            rest = [
                other
                for other in candidates[1:]
                if not refusal
                or fits(_ONLY_NAME.sub("", norm(refusal)), other)
                or set(norm(refusal).split()) & set(norm(other.parent.name).split())
            ]
            if rest:
                self._ask_about_folder(rest, name, command)
            elif refusal and (other_name := _ONLY_NAME.sub("", norm(refusal) + " ").strip()):
                morph.run_task(
                    command.text,
                    Command("unterlagen", command.text, (other_name, "", "mein", command.parts[3])),
                )
            else:
                morph.ask_user(T("unterlagen.keine"))
            return True

        morph.everyday._offer(
            FollowUp(command.text, on_yes, on_answer),
            T("unterlagen.meinen", name=folder.name, wo=folder.parent.name or str(folder.parent)),
            level="immer",
        )

    def _ask_which(self, names: list[str], command: Command) -> None:
        morph = self.d

        def on_answer(other_command: Command, text: str, with_key: bool) -> bool:
            normalized = norm(text)
            name = (
                next(
                    (
                        known
                        for known, pattern in zip(names, _ORDINALS, strict=False)
                        if pattern.search(normalized)
                    ),
                    "",
                )
                or _ONLY_NAME.sub("", normalized + " ").strip()
            )
            if (
                morph.is_busy()
                or other_command.kind != "frei"
                or not name
                or len(name.split()) > 4
                or no_to_offer(text) is not None
            ):
                return False
            # something else: a task like any other
            if self.documents.known(name) is None and (
                names or intents._LEARNS.search(text) or intents._DOES_SOMETHING.search(text)
            ):
                return False
            morph.run_task(
                command.text,
                Command("unterlagen", command.text, (name, "", "mein", command.parts[3])),
            )
            return True

        morph.everyday._offer(
            FollowUp(command.text, None, on_answer),
            T("unterlagen.welche_davon", namen=_or_list(names))
            if names
            else T("unterlagen.welche"),
            level="",
        )
        self._listen_on()

    def folder_meant(self, this_one: bool = False) -> Path | str:
        """ "Lade den ganzen Ordner", without a name: the one in Explorer if that is in front,
        otherwise the one that is open already, otherwise the one in the Explorer window behind,
        otherwise the only known one. this_one: "Lies diesen Ordner" always means the one in
        Explorer. If Windows does not know the path, its name; "" means unknown.
        """
        morph, folder = self.d, self.d.folder

        def in_explorer(candidate: Any) -> bool:
            is_explorer = candidate.process.lower() == "explorer.exe" and candidate.title.strip()
            return bool(is_explorer) and candidate.title != "Program Manager"

        window = next((x for x in morph.hands.all_windows() if in_explorer(x)), None)
        if (
            not this_one
            and folder.is_open
            and not (
                window is not None
                and self._front()[0].lower() == "explorer.exe"
                and self._front()[1] != "Program Manager"
            )
        ):
            open_folder: Path = folder.path
            return open_folder
        if window is not None:
            path = getattr(morph.windows, "explorer_path", lambda hwnd: "")(window.hwnd)
            return re.sub(
                r"\s+(?:und|and)\s+\d+\s+.*$|\s+[-\u2013]\s+(?:Datei-)?(?:Explorer|File Explorer)$",
                "",
                path or window.title,
            ).strip()
        names = [] if this_one else self.documents.names(2)
        if len(names) != 1:
            return ""
        only: Path | None = self.documents.known(names[0])
        return only or ""

    def is_released(self, name: str, this_one: bool = False) -> bool:
        """Has the user confirmed the folder they mean with the key before?"""
        if name:
            return self.documents.known(name) is not None
        try:
            place = str(self.folder_meant(this_one))
        except Exception:  # Windows does not say what is open right now: then only with the key
            return False
        return bool(place) and (
            self.documents.knows_folder(Path(place))
            or not re.search(r"[\\/]", place)
            and self.documents.known(place) is not None
        )

    # -- around every task ------------------------------------------------------------------------
    def before_task(self, text: str, is_users_own: bool = True) -> None:
        """Right before Claude gets it: only patterns and lookups in memory, below a millisecond (a
        few more with an open folder). is_users_own False: a chat, a routine or something to
        learn, not the user's own sentence.
        """
        morph, documents, folder = self.d, self.documents, getattr(self.d, "folder", None)
        morph.tools.guide.wanted = (
            intents.who_acts(text) if is_users_own and getattr(morph, "way", "") != "lokal" else ""
        )
        if (
            is_users_own
            and (routines := getattr(morph, "routines", None)) is not None
            and routines.entries
            and getattr(morph, "way", "") != "lokal"
        ):
            routines.hint = "\n".join(
                f"Den Ablauf '{title}' hat das Programm nicht gestartet: Der Satz sagt mehr oder "
                f"anderes, als er kennt («{unknown_words}»). Es gilt, was der Nutzer jetzt sagt; "
                "nehmen Sie den Ablauf nur, soweit er dazu passt."
                for title, unknown_words in routine_matching.similar_routines(
                    routines.entries.values(), text
                )
            )
        if (papers := morph.tools.features.papers) is not None:
            papers.before_task(text, is_users_own)
        if folder is None:
            return
        if not folder.is_open:
            folder.hint = folder.hint or (documents.put_away_text() if is_users_own else "")
            return
        ready_for, self._ready_for = self._ready_for, ""
        if ready_for == text:
            return
        belongs = is_users_own and not self._means_screen(text) and documents.belongs(text, folder)
        folder.ahead = ""
        if documents.lets_go(text, belongs):
            morph.log.write("unterlagen", losgelassen=True)
            documents.put_away(folder.name)
            folder.close()
            folder.hint = documents.put_away_text() if is_users_own else ""
            return
        folder.is_resting = documents.by_itself and not belongs
        # The whole folder goes along with every question about it. If the user loaded it, also with
        # the first question afterwards that does not mention it in any word ("Was muss ich bis
        # Freitag abgeben?")
        self._is_about_folder = (
            belongs or is_users_own and not documents.by_itself and intents.talks_about_folder(text)
        )
        folder.is_asked = (
            self._is_about_folder
            or is_users_own
            and not documents.by_itself
            and folder.goes_on
            and intents.asks_for_content(text)
        )
        if belongs:
            is_short = intents.asks_on(text) == "anschluss"
            folder.look_up(self._question_of(f"{text} {documents.question}" if is_short else text))
            documents.used("" if is_short else text)

    def after_task(self) -> None:
        """After every task: the next one does not learn what only belonged to this one."""
        morph, folder = self.d, getattr(self.d, "folder", None)
        morph.tools.guide.wanted = ""
        morph.tools.free_hand_over()
        if morph.tools.features.papers is not None:
            morph.tools.features.papers.after_task()
        self._ready_for = ""
        if getattr(morph, "routines", None) is not None:
            morph.routines.hint = ""
        if folder is not None:
            if folder.was_looked_up:  # it is still needed, whatever the sentence said
                self.documents.used()
                folder.was_looked_up = False
            folder.ahead, folder.hint = "", ""
            folder.is_resting = self.documents.by_itself
            folder.goes_on, folder.is_asked, self._is_about_folder = (
                self._is_about_folder,
                False,
                False,
            )

    def tidy_up(self) -> None:
        """From the key loop: if nobody asked about the folder for a long time, the figure puts it
        away. And if a setting has changed, Morph remembers what was there before.
        """
        if (self_adjusting := getattr(self.d, "self_adjusting", None)) is not None:
            self_adjusting.check()
        if self.documents.has_expired() and not self.d.is_busy():
            self.documents.put_away(self.d.folder.name)
            self.d.folder.close()

    def finished(self, outcome: Any, text: str, said: str, is_users_own: bool = True) -> None:
        """A task is done.

        If the same one has worked before, Morph asks a single time whether to remember it.
        """
        morph, tools = self.d, self.d.tools
        looked_up, done, reflexes = (
            self._needed_reading(outcome, is_users_own),
            list(tools.done),
            getattr(morph, "everyday_reflexes", None),
        )
        # one offer, not two: with reflexes only they ask, the third time, whether it should become
        # a reflex or a routine. Only what Morph has just looked up comes first
        if reflexes is not None:
            reflexes.finished(outcome, text, is_users_own, offers=not looked_up)
        if outcome.kind != "fertig":
            tools.deeds.stopped_with = T("grund.stopp") if said == T("angehalten") else said
            return
        if reflexes is not None and not looked_up:
            return
        if (
            not is_users_own
            or getattr(morph, "routines", None) is None
            or not configuration.experiment_on(morph.config, "ablaeufe")
            or tools.read_routine
            or getattr(morph, "_routine_running", False)
            or getattr(morph, "way", "") == "lokal"
            or tools.guide.only_shows
        ):
            return
        if (
            outcome.text.rstrip(' "»”)').endswith("?")
            or morph.everyday.noted
            or morph.everyday.offer is not None
        ):
            return

        def may_offer() -> bool:
            return bool(morph.offers.may_offer("merken"))

        if not (self.repeated.succeeded(text, done, may_offer) or looked_up and may_offer()):
            return
        from ..tasks.learned_routines import remembering_task

        question = T("nachlesen.merken" if looked_up else "merken.frage")

        def on_yes(with_key: bool) -> None:
            if morph.is_busy():  # the user was faster with something new: afterwards
                morph.reply(T("merken.gleich"))
                morph._after_task = [
                    *morph._after_task,
                    FollowUp(question, on_yes, question=question),
                ]
                return
            morph.run_task(
                remembering_task("", done, text), short=T("merken.verlauf"), teaches=True
            )

        follow_up = FollowUp(question, on_yes)
        morph.log.write("merken_angeboten", schritte=len(done))
        morph.offers.has_asked()
        # learning needs a yes that certainly comes from the user (understanding.only_with_key)
        morph.everyday._offer(follow_up, question, level="immer", says=morph._say_afterwards)

    def _needed_reading(self, outcome: Any, is_users_own: bool) -> bool:
        """Did it look something up during this task (web_lookup.py), and did that make it work?

        This is worth remembering the first time.
        """
        morph, tools = self.d, self.d.tools
        if (
            outcome.kind != "fertig"
            or not is_users_own
            or tools.features.web_lookup is None
            or getattr(morph, "routines", None) is None
            or tools.read_routine
            or getattr(morph, "_routine_running", False)
            or getattr(morph, "way", "") == "lokal"
            or tools.guide.only_shows
        ):
            return False
        return tools.features.web_lookup.task_done(True) and len(tools.done) >= 2

    def ask_which_routine(self, names: list[str], text: str) -> None:
        """Two learned routines match equally well."""
        morph = self.d
        morph.plan = None  # a plan that is still waiting for a yes is off the table now
        titles = [
            morph.routines.entries[known]["titel"] if known in morph.routines.entries else known
            for known in names
        ]

        def on_answer(other_command: Command, answer: str, with_key: bool) -> bool:
            if morph.is_busy() or len(answer.split()) > 8:
                return False
            words = set(routine_matching._stems(answer))
            scores = {
                candidate: len(words & set(routine_matching._stems(candidate)))
                for candidate in names
            }
            best = [
                candidate
                for candidate in names
                if scores[candidate] == max(scores.values()) and scores[candidate]
            ]
            name = (
                best[0]
                if len(best) == 1
                else next(
                    (
                        candidate
                        for candidate, pattern in zip(names, _ORDINALS, strict=False)
                        if pattern.search(norm(answer))
                    ),
                    "",
                )
                if not best
                else ""
            )
            if not name:
                return False
            morph._knowledge_command(Command("ablauf", text, ("machen", name, text)), text)
            return True

        morph.everyday._offer(
            FollowUp(text, None, on_answer), T("ablauf.welcher", namen=_or_list(titles)), level=""
        )
        self._listen_on()

    # -- in the middle of a task ------------------------------------------------------------------
    def switches_role(self, text: str) -> bool:
        """ "Nein, mach du das" and "Lass mich das machen, zeig nur" while it works: the task goes
        on, only the other way round. True: it was not misunderstood and does not start again
        (everyday._waehrend); Claude gets the sentence with the next result.
        """
        tools = self.d.tools
        who = intents.who_acts(text)
        if (
            not who
            or getattr(self.d, "way", "") == "lokal"
            or tools.task.plan is not None
            or tools.task.teaches_routine
            or (who == "zeigen") == bool(tools.guide.only_shows)
        ):
            return False
        self.d.log.write("wechsel", wie=who)
        tools.guide.switch(who, text)
        return True
