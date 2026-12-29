"""What Morph can do that is still off at first: one list (EXPERIMENTS) that everything else is
derived from.

- Most of them are in configuration.OFF_AT_FIRST, plus a few that are off for everyone. This only
  applies to new users ([versuche] schlank): whoever updates keeps what was on (keep_what_was_on).
- The page "Experimente" of the app lists them, each with a sentence, how well tested it is and an
  example (web/app/nochaus.js, texts in texte.js).
- If someone asks for one of them, Morph does not say it cannot do it but offers to turn it on, and
  does the task right after the yes. Of what is off, Claude only learns the name and what it is good
  for, in the small tool `noch_aus`, and matches by meaning. It gets the actual tools only once they
  are on; if everything is on, `noch_aus` disappears too.
- Whatever allows Morph more (Choice.raises in settings_catalog.py) needs a click or the real key
  for the yes, never just its name.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import configuration as config
from . import settings_catalog
from .settings_catalog import SETTINGS_BY_ID, Setting, current_value
from .texts import T
from .texts import current_language as current_language

TOOL_NAME = "noch_aus"
# what the user wants with the sentence. Only the last one may happen without asking: asking whether
# something is possible does not turn it on
INTENTS = ("tun", "wissen", "einschalten")
# these replace the waiting Claude Code themselves when switched (Morph.set_up_learning ...)
REWARMS_ITSELF = frozenset(
    {"lernen.nachlesen", "lernen.papier", "versuche.vorschlagen", "versuche.austausch"}
)


@dataclass(frozen=True)
class Experiment:
    id: str  # id in settings_catalog.py
    # what it is good for, told to Claude. Empty: changed with a fixed sentence (tool `einstellung`)
    purpose: str = ""
    # this tool from tool_list only exists while it is on. What comes with its own module is
    # switched by the main program
    tool: str = ""
    # the fixed command that needs it: (kind, beginnings of parts), empty: any of this kind
    command: tuple[str, tuple[str, ...]] = ("", ())
    on_value: object = True  # the value that turns it on
    requires: str = ""  # "grafikkarte": does not work without a GPU

    @property
    def setting(self) -> Setting:
        return SETTINGS_BY_ID[self.id]

    @property
    def allows_more(self) -> bool:
        """Does it allow Morph more than before?"""
        return any(
            choice.allows_more and choice.value == self.on_value for choice in self.setting.choices
        )


EXPERIMENTS: tuple[Experiment, ...] = (
    # works by itself
    Experiment(
        "versuche.reflexe",
        "üben und danach ohne Nachdenken tun, was zu schnell oder immer gleich ist: ein Spiel für "
        "ihn spielen, dieselben Klicks jeden Tag",
    ),
    Experiment(
        "versuche.ablaeufe",
        "ihm einmal bei etwas zusehen und es danach selbst so machen",
        "ablauf",
        ("ablauf", ("lernen", "erklaeren", "machen")),
    ),
    Experiment(
        "versuche.von_selbst",
        "bei jedem Auftrag von sich aus einen Schritt weiterdenken; nur, wenn er sich das für "
        "immer wünscht, nie bei einem gewöhnlichen «Öffne das Video»",
    ),
    Experiment("dauer.immer"),
    # talking and listening
    Experiment("ohr.modus", on_value="frei"),
    Experiment(
        "versuche.frueh",
        "Programme schon öffnen, während er noch spricht; nur, wenn es ihm zu lange dauert, bis "
        "etwas aufgeht",
        requires="grafikkarte",
    ),
    Experiment(
        "versuche.gespraech",
        "mit ihm ein Vorstellungsgespräch, eine Prüfung oder ein schwieriges Telefonat üben, ihn "
        "abfragen",
        "gespraech",
    ),
    Experiment(
        "versuche.vorschlagen",
        "von jetzt an von sich aus anbieten, was gerade passt; nur, wenn er sich das wünscht",
    ),
    # explaining and building
    Experiment(
        "lernen.papier",
        "ein ganzes Paper lesen und mit den Abbildungen daraus an der Tafel erklären",
    ),
    Experiment(
        "lernen.nachlesen",
        "im Internet nachlesen, wie etwas geht, wenn Sie nicht weiterwissen oder er es will",
    ),
    Experiment(
        "versuche.austausch",
        "zusammen etwas bauen, in kleinen Schritten, und er redet dabei hinein",
    ),
    Experiment(
        "buehne.tafel_ordnet",
        "eine Tafel, die schon dasteht, schmaler, breiter oder anderswo, neu geordnet und mit "
        "Einzelheiten",
    ),
    # connected to other programs
    Experiment(
        "schwarm.an",
        "mehrere Webseiten gleichzeitig lesen und vergleichen, mit eigenen Helfern im Browser",
        "schwarm",
        ("schwarm", ()),
    ),
    Experiment(
        "versuche.anrufe",
        "jemanden in Discord, WhatsApp, Teams oder Slack anrufen",
        "anruf",
        ("sofort", ("anruf",)),
    ),
    Experiment(
        "versuche.chat",
        "wissen, was er in einem Chat von Claude Code besprochen hat, und dort etwas ausrichten",
        command=("chat", ("an", "sag", "frag", "liste")),
    ),
    Experiment("verbinden.an", "aus einem Claude-Chat auf diesem PC heraus benutzt werden"),
    Experiment(
        "addons.an",
        "Zusätze am Bildschirm: Fokus (alles ausser dem vordersten Fenster dunkel), offene "
        "Fenster als Arbeitsplatz merken und zurückholen, kleine Animationen",
    ),
)
BY_ID = {item.id: item for item in EXPERIMENTS}


def is_on(experiment: Experiment, values: dict) -> bool:
    current = current_value(experiment.setting, values)
    return (
        current == experiment.on_value
        if experiment.on_value is True
        else current in settings_catalog.ALWAYS_LISTENING
    )


def needs_real_key(id_: str, value: object) -> bool:
    """Does the yes to this change need a click or the real key, even where the name would normally
    do? Yes, if it turns on something that allows Morph more.
    """
    experiment = BY_ID.get(id_)
    return experiment is not None and experiment.allows_more and value == experiment.on_value


def tool_schema(values: dict) -> dict | None:
    """What Claude learns about them; None if nothing is off."""
    turned_off = [
        experiment
        for experiment in EXPERIMENTS
        if experiment.purpose and not is_on(experiment, values)
    ]
    if not turned_off:
        return None
    return {
        "name": TOOL_NAME,
        "description": "Das können Sie auch, es ist nur noch ausgeschaltet, darum fehlt Ihnen das "
        "Werkzeug dafür: "
        + "; ".join(f"{experiment.id}: {experiment.purpose}" for experiment in turned_off)
        + ". "
        "Will er am Sinn etwas davon, in welchen Worten auch immer, oder fragt er, ob Sie es "
        "können: Sagen Sie nie, das gehe nicht, und basteln Sie es nicht mühsam von Hand nach. "
        "Rufen Sie sofort, vor allem anderen, "
        "dieses Werkzeug mit was auf. Das Programm fragt ihn dann, ob es das einschalten soll, "
        "und macht seinen Auftrag nach dem Ja gleich. "
        "Passt nichts davon, lassen Sie es weg und bieten es nicht an.",
        "input_schema": {
            "type": "object",
            "properties": {
                "was": {"type": "string", "enum": [experiment.id for experiment in turned_off]},
                "will": {
                    "type": "string",
                    "enum": list(INTENTS),
                    "description": "tun: Er will es jetzt getan haben. wissen: Er fragt, ob Sie "
                    "es können. einschalten: Er verlangt ausdrücklich, es "
                    "einzuschalten, oder sagt auf die Frage des Programms danach "
                    "Ja, in welchen Worten auch immer.",
                },
            },
            "required": ["was", "will"],
            "additionalProperties": False,
        },
    }


def keep_what_was_on(root: Path, data_folder: Path) -> bool:
    """Updating with git merges the new einstellungen.toml with `schlank = true` into the user's
    file, which would turn off what they use. If they have already talked to Morph, everything
    stays on. True: that was the case. Decided exactly once, at the first start with this
    version, even if the line is missing: if it appears later, the user wrote it, and it counts.
    """
    from ..app.introduction import has_talked_before

    marker = data_folder / "schlank.json"
    try:
        if marker.exists():
            return False
        knows_morph = has_talked_before(data_folder)
        restore = knows_morph and config.starts_lean(config.read_toml(root / "einstellungen.toml"))
        if restore and not config.save_value(
            root / "einstellungen.toml", "versuche", "schlank", False
        ):
            return False
        marker.write_text(json.dumps({"wie_bisher": knows_morph}), encoding="utf-8")
    # cannot be read or written right now (git left lines of both sides): again at the next start
    except (OSError, config.ConfigError):
        return False
    return restore


class ExperimentOffers:
    """morph: the main program."""

    def __init__(self, morph: Any) -> None:
        self.d = morph
        # what it just asked about: (id, the task behind it, how it came in, when)
        self.open: tuple[str, str, object, float] | None = None
        # declined in this session: Claude does not ask about it again with every task
        self.declined: set[str] = set()

    def update(self, changed_id: str = "") -> None:
        """At the start and after every change (changed_id: what was just changed): which tools
        exist, and what `noch_aus` contains. If something changes, a waiting Claude Code still
        knows the old list and is replaced.
        """
        from ..tools import tool_list

        morph, version = self.d, tool_list.LIST_VERSION[0]
        morph.tools.features.not_yet_on = self
        for experiment in EXPERIMENTS:
            if experiment.tool:
                tool_list.switch_built_in(experiment.tool, is_on(experiment, morph.config.values))
        new, old = (
            tool_schema(morph.config.values),
            next((tool for tool in tool_list.OWN_TOOLS if tool["name"] == TOOL_NAME), None),
        )
        if new != old:
            tool_list.switch_tool({"name": TOOL_NAME}, False)
            if new is not None:
                tool_list.switch_tool(new, True)
        if (
            version == tool_list.LIST_VERSION[0]
            or not getattr(morph, "ways", None)
            or changed_id in REWARMS_ITSELF
        ):
            return
        # the instructions only mention a tool if it exists (api_brain.system_prompt)
        if hasattr(subscription := morph.ways.get("abo"), "write_instructions"):
            subscription.write_instructions()
            subscription.discard()
        morph.warm_up()

    def needed_by(self, command: Any) -> Experiment | None:
        """The experiment this fixed command needs, if it is off."""
        return next(
            (
                experiment
                for experiment in EXPERIMENTS
                if experiment.command[0] == command.kind
                and command.parts[:1]
                and command.parts[0]
                and (not experiment.command[1] or command.parts[0] in experiment.command[1])
                and not is_on(experiment, self.d.config.values)
            ),
            None,
        )

    def offer_for(self, command: Any, text: str, how: Any) -> bool:
        """ "Schwarm: ..." or "Ruf Alex an" while that is still off: offer it.

        True: it is one of them. how: how the sentence came in (key, name, freely), and that is how
        it runs afterwards.
        """
        if (experiment := self.needed_by(command)) is None:
            return False
        offer = self._offer(experiment, text, how)
        self.d.log.write("noch_aus", was=experiment.id, tat="gefragt")
        self.d.everyday._offer(offer, offer.question, level=offer.ask_level)
        return True

    def offer_instead(self, command: Any, text: str) -> Any:
        """A fixed command that needs a yes without the key anyway (everyday._ohne_taste) and is
        still off: one question for both instead of two in a row. None: it is not off.
        """
        if (experiment := self.needed_by(command)) is None:
            return None
        self.d.log.write("noch_aus", was=experiment.id, tat="gefragt")
        return self._offer(experiment, text, None)

    def is_waiting_for(self, id_: str) -> bool:
        """Did it just ask whether to turn this on, with a task behind it?"""
        from ..tasks.everyday import OFFER_S

        return (
            self.open is not None
            and self.open[0] == id_
            and time.monotonic() - self.open[3] < OFFER_S
        )

    def from_claude(
        self, what: str, intent: str = "tun", sentence: str = "", is_users_own: bool = True
    ) -> str:
        """The tool `noch_aus`.

        Returns what Claude reads; ValueError with a sentence if it does not fit. intent: see
        INTENTS. sentence: the fixed command Claude wanted to trigger (`einstellung`, was = befehl);
        otherwise the task in its original wording. is_users_own: False if it contains something the
        user did not say; then it runs without the rights of the key.
        """
        from ..language.understanding import without_wake_word
        from ..safety.card_exemptions import LIKE_KEY, OVERHEARD

        morph, experiment = self.d, BY_ID.get(what)
        if morph.chat.task_from_chat:
            return "Abgelehnt: Das schaltet nur der Nutzer selbst ein, nicht ein Chat."
        if experiment is None or not experiment.purpose or is_on(experiment, morph.config.values):
            raise ValueError("Das ist nicht ausgeschaltet.")
        if experiment.requires == "grafikkarte" and getattr(
            getattr(morph, "ear", None), "on_cpu", False
        ):
            return (
                "Das geht nur mit einer Grafikkarte von NVIDIA, und hier ist keine. Sagen Sie "
                "ihm das in einem Satz."
            )
        if experiment.id in self.declined and intent == "tun" and not sentence:
            return (
                "Er wollte es vorhin nicht einschalten. Machen Sie den Auftrag mit dem, was "
                "Sie haben, ohne nochmals danach zu fragen; geht es gar nicht ohne, sagen Sie "
                "ihm in einem Satz, wo er es einschaltet: Einstellungen, Experimente."
            )
        is_command, sentence = (
            bool(sentence),
            " ".join(str(sentence or morph.tools._wording()).split()),
        )
        sentence = without_wake_word(sentence, morph.config["ohr"]["weckwoerter"]) or sentence
        was_overheard, has_key = (
            getattr(morph, "_task_overheard", False),
            getattr(morph, "_task_with_key", False) and is_users_own,
        )
        # a yes in the user's own words: it belongs to the task from before, the way it came in then
        if intent == "einschalten" and self.open and self.is_waiting_for(experiment.id):
            offer = self._offer(experiment, *self.open[1:3])
        elif intent != "tun":
            offer = self._offer(experiment, "", False)
        elif is_command and is_users_own and not (was_overheard or has_key):
            offer = self._offer(experiment, sentence, None)
        else:
            offer = self._offer(
                experiment,
                sentence if was_overheard or has_key else f"{morph.wake_name()}, {sentence}",
                OVERHEARD if was_overheard else LIKE_KEY if has_key else False,
            )
        # explicitly requested: with the key it happens at once, unless it needs a click
        # (Morph._change_after_task)
        if intent == "einschalten":
            offer.level = offer.ask_level
        morph._after_task = [*morph._after_task, offer]
        morph.log.write("noch_aus", was=experiment.id, tat="gefragt")
        return (
            "Das Programm fragt ihn gleich nach diesem Auftrag selbst und macht ihn nach "
            "seinem Ja sofort. Tun Sie jetzt nichts mehr und antworten nur mit OK, ohne "
            "Erklärung und ohne Frage."
        )

    def _offer(self, experiment: Experiment, sentence: str, how: Any) -> Any:
        """The offer. sentence: the user's task, which runs right after the yes with the same rights
        as the first time (how); empty: only turn it on. how None: a fixed command that needs a
        yes anyway. Then it is part of the question and one yes counts for both, so it has to
        carry as much weight as the stricter of the two, and the sentence runs with it like with
        any other offer (everyday._accept).
        """
        from ..language.no_modes import FollowUp
        from ..language.understanding import (
            no_to_offer,
            only_real_key,
            switches,
            understand,
            without_wake_word,
        )

        morph, setting = self.d, experiment.setting
        name, allows_more, needs_real_key = (
            setting.name[current_language() == "en"],
            experiment.allows_more,
            experiment.allows_more,
        )
        question = T("nochaus.frage", name=name)
        if how is None:
            command, sentence = (
                understand(sentence, wake_words=morph.config["ohr"]["weckwoerter"]),
                without_wake_word(sentence, morph.config["ohr"]["weckwoerter"]) or sentence,
            )
            allows_more, needs_real_key, question = (
                allows_more or morph.everyday._ask_level(command) == "immer",
                needs_real_key or only_real_key(command),
                f"«{sentence}»: {question}",
            )
        if sentence:
            self.open = (experiment.id, sentence, how, time.monotonic())

        def on_yes(with_key: object = None) -> None:
            self.declined.discard(experiment.id)
            self.open = None
            try:
                settings_catalog.change(morph, setting.id, experiment.on_value, anyway=True)
            except settings_catalog.InvalidValueError as error:
                morph.reply(str(error))
                return
            morph.log.write("noch_aus", was=setting.id, tat="an")
            morph.reply(T("nochaus.los" if sentence else "nochaus.an"))
            if sentence and how is None:
                morph.everyday.note_for_later(
                    sentence if with_key else f"{morph.wake_name()}, {sentence}",
                    with_key or False,
                    not with_key,
                )
            elif sentence:
                morph.everyday.note_for_later(sentence, how)

        def on_other_answer(command: Any, answer: str, with_key: object) -> bool:
            if no_to_offer(answer) is not None or switches(answer, name) == "aus":
                self.declined.add(experiment.id)
                self.open = None
            return False  # yes, no and everything else go their usual way

        offer: Any = FollowUp(
            question, on_yes, on_other_answer, needs_real_key=needs_real_key, question=question
        )
        offer.ask_level, offer.has_button, offer.setting_name = (
            "immer" if allows_more else "einstellung",
            True,
            name,
        )
        return offer
