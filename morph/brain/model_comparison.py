"""Measures on the PC which model is good for which kind of task: "Vergleich deine Modelle" (with
the talk key).

A few fixed tasks of each kind, each model at the fastest level of thinking, Opus also at level 2
for demanding ones: so one also sees whether more thinking pays off. It runs on the subscription in
the same way as always (subscription_brain.SubscriptionBrain, warmed up, with an image), only the
hands are stand-ins: DryRun carries nothing out, it only checks whether the call is right. A single
photo of the screen goes along, the same for all. The table is small, and one value per field says
little; that is why it also says how many tasks are behind it.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, cast

from ..common.configuration import Config
from ..common.event_log import EventLog
from ..overlay.board import BoardError, prepare_shape
from ..tools.errors import WrongInput
from ..tools.tool_kinds import WITHOUT_EFFECT
from ..tools.tool_list import OWN_SCHEMAS
from ..tools.toolbox import Toolbox
from ..tools.validation import check_fields, check_schema

ROUNDS = 2
READY_S = 4.0  # a warmed-up Claude Code takes at most this long to load on the PC
OPUS, SONNET, HAIKU = "claude-opus-5-6", "claude-sonnet-5-5", "claude-haiku-5-5"
# medium only for demanding ones
SERIES = ((HAIKU, "low"), (SONNET, "low"), (OPUS, "low"), (OPUS, "medium"))
KINDS = ("bedienen", "fragen", "erklaeren", "zeichnen")
DEMANDING = ("erklaeren", "zeichnen")


@dataclass(frozen=True)
class Task:
    kind: str
    de: str
    en: str
    # the tools in order as [(name, input)] and the last sentence -> was it right?
    is_right: Callable[[Any, str], bool]


def _shapes(calls: Any) -> list[dict]:
    return [
        shape
        for name, data in calls
        for shape in (
            data.get("formen", [])
            if name == "zeichne"
            else [shape for step in data.get("schritte", []) for shape in step.get("formen", [])]
            if name == "erklaere"
            else []
        )
    ]


TASKS = (
    Task(
        "bedienen",
        "Öffne den Editor",
        "Open Notepad",
        lambda calls, text: bool(calls) and calls[0][0] == "oeffne",
    ),
    Task(
        "bedienen",
        "Geh auf die Wikipedia-Seite über Graz",
        "Go to the Wikipedia page about Graz",
        lambda calls, text: (
            bool(calls) and calls[0][0] == "webseite" and "wikipedia" in str(calls[0][1]).lower()
        ),
    ),
    Task(
        "fragen",
        "Was ist die Hauptstadt von Australien?",
        "What is the capital of Australia?",
        lambda calls, text: "canberra" in text.lower(),
    ),
    Task(
        "fragen",
        "Wie viel sind 17 Prozent von 2340?",
        "What is 17 percent of 2340?",
        lambda calls, text: bool(
            re.search(
                r"397[.,]8|397 (?:komma|point) (?:acht|eight)|dreihundertsiebenundneunzig",
                text.lower(),
            )
        ),
    ),
    Task(
        "erklaeren",
        "Erklär mir die Kettenregel",
        "Explain the chain rule to me",
        lambda calls, text: any(
            n == "erklaere" and len(error.get("schritte", [])) >= 3 for n, error in calls
        ),
    ),
    Task(
        "zeichnen",
        "Zeichne mir den Wasserkreislauf",
        "Draw me the water cycle",
        lambda calls, text: len(_shapes(calls)) >= 1,
    ),
    Task(
        "zeichnen",
        "Zeig mir in 3D, wie ein Triebwerk aufgebaut ist",
        "Show me in 3D how a jet engine is built",
        lambda calls, text: any(
            f.get("form") == "modell" and len(f.get("teile", [])) >= 4 for f in _shapes(calls)
        ),
    ),
)


@dataclass
class Value:
    model: str
    level: str
    kind: str
    # until the first action, with an answer until it is finished (like bis_aktion_s)
    until_s: float
    total_s: float
    worth: float
    is_right: bool


class _Nothing:
    """Hands, stage, mouth and card that do not exist: every call does nothing."""

    def __getattr__(self, name: str) -> Callable[..., None]:
        return lambda *a, **k: None


class DryRun(Toolbox):
    """The same tools, but none is carried out."""

    def __init__(self, rules: Any, stop: Any, jpeg: bytes, view: Any) -> None:
        eyes = SimpleNamespace(
            number=0,
            image=lambda number=None: (jpeg, view),
            wait_until_still=lambda: None,
            screen=lambda: (0, 0, view.width, view.height),
        )
        hands: Any = _Nothing()
        hands.all_windows, hands.taken_over = lambda: [], lambda: False
        super().__init__(
            hands,
            eyes,
            cast(Any, SimpleNamespace(send=lambda message: None)),
            cast(Any, _Nothing()),
            cast(Any, _Nothing()),
            rules,
            EventLog(None),
            stop,
            image_after_action=False,
        )
        self.calls: list[tuple[str, dict]] = []

    def run_tool(self, name: str, data: Any, built_in: bool) -> Any:
        data = check_fields(name, data) if built_in else data
        if not built_in:
            check_schema(data, OWN_SCHEMAS[name])
        try:
            for shape in _shapes([(name, data)]):
                prepare_shape(shape)
        except BoardError as error:
            raise WrongInput(str(error)) from None
        self.calls.append((name, data))
        return "OK, erledigt und im Bild geprüft.", name not in WITHOUT_EFFECT


def measure(
    config: Any,
    data: Any,
    stop: Any,
    jpeg: bytes,
    view: Any,
    build: Callable[..., Any],
    language: str = "de",
    report: Callable[[int, int], object] = lambda number, von: None,
    tasks: Iterable[Task] = TASKS,
    series: Iterable[tuple[str, str]] = SERIES,
    rounds: int = ROUNDS,
    ready_s: float = READY_S,
) -> list[Value]:
    """build(tools, config, log, data) -> SubscriptionBrain.

    Ends with stop and returns what has been measured up to then. The series take turns, so that a
    slow minute at Anthropic does not hit one model alone.
    """
    values: list[Value] = []
    plan = [
        (entry, task)
        for _ in range(rounds)
        for entry in series
        for task in tasks
        if entry[1] == "low" or task.kind in DEMANDING
    ]
    brains: dict = {}
    try:
        for number, ((model, level), task) in enumerate(plan, 1):
            if stop.is_set():
                break
            report(number, len(plan))
            if (model, level) not in brains:
                for brain in brains.values():  # only one waits in reserve
                    brain.discard()
                tools = DryRun(config.rules, stop, jpeg, view)
                brains[model, level] = build(
                    tools,
                    Config(
                        {
                            **config.values,
                            "gehirn": {
                                **config["gehirn"],
                                "modell": model,
                                "gruendlichkeit": level,
                            },
                        },
                        config.rules,
                    ),
                    EventLog(None),
                    data,
                )
            brain_now = brains[model, level]
            brain_now.history, brain_now.tools.calls = [], []
            brain_now.warm_up()
            if stop.wait(ready_s):
                break
            brain_now.tools.task.sentence_ended_at = brain_now.tools.clock()
            result = brain_now.run_task(task.en if language == "en" else task.de)
            if result.kind == "gestoppt":
                break
            until = (result.times or {}).get("bis_aktion_s")
            values.append(
                Value(
                    model,
                    level,
                    task.kind,
                    result.seconds if until is None else until,
                    result.seconds,
                    result.api_value or 0.0,
                    result.kind == "fertig"
                    and bool(task.is_right(brain_now.tools.calls, result.text)),
                )
            )
            # not signed in, quota used up: everything else would fail just the same
            if result.kind == "fehler" and not result.api_value:
                raise RuntimeError(result.text)
    finally:
        for brain_now in brains.values():
            brain_now.close()
    return values


def name_of(model: str) -> str:
    return next(
        (name for name in ("Opus", "Sonnet", "Haiku", "Fable") if name.lower() in model), model
    )


def table(values: list[Value], heading: list[str]) -> list[list[str]]:
    """Rows for board and console: model and level, for each kind the median until the first action,
    how much was right, worth for each task.
    """
    rows = [heading]
    for model, level in dict.fromkeys((value.model, value.level) for value in values):
        here = [value for value in values if (value.model, value.level) == (model, level)]
        per_kind = [[value.until_s for value in here if value.kind == kind] for kind in KINDS]
        rows.append(
            [
                f"{name_of(model)} {1 if level == 'low' else 2}",
                *(f"{statistics.median(times):.1f} s" if times else "" for times in per_kind),
                f"{sum(value.is_right for value in here)}/{len(here)}",
                f"{100 * statistics.mean(value.worth for value in here):.1f} ct",
            ]
        )
    return rows


def best(values: list[Value], kind: str) -> tuple[str, float] | None:
    """The fastest model for this kind, among those that got everything right."""
    candidates = {}
    for key in dict.fromkeys((value.model, value.level) for value in values):
        here = [
            value for value in values if (value.model, value.level) == key and value.kind == kind
        ]
        if here and all(value.is_right for value in here):
            candidates[key] = statistics.median(value.until_s for value in here)
    if not candidates:
        return None
    key = min(candidates, key=lambda key: candidates[key])
    return name_of(key[0]) + (" 2" if key[1] != "low" else ""), candidates[key]
