"""Stress test ("uv run morph pruefen speicher"): how much memory does Morph need, and does it
grow over time?

Four loads one after the other, each measured before, in the middle and afterwards: recognise many
sentences, draw many boards, one to four windows of helpers, and the local model if it is chosen. It
is never filled up on purpose: if memory gets low, it stops at once and clears up. Costs nothing,
Claude is not called. The result is also in stresstest.json in the data folder.
"""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from ..common.texts import T
from .memory_watch import GOOD, Measured, measure, own_use

SENTENCES, BOARDS, HELPERS = 80, 120, 4
# this much it may still grow between the middle and the end; more probably means a leak
GROWTH_MB = 60
# the names in stresstest.json
SAVED_AS = {
    "before": "vorher",
    "middle": "mitte",
    "after": "nachher",
    "vram_before": "vram_vorher",
    "vram_after": "vram_nachher",
    "ram_free": "ram_frei",
    "done": "getan",
    "stopped_by": "abbruch",
    "seconds": "sekunden",
}


@dataclass
class Result:
    name: str
    before: float | None = None  # what Morph took up, GB
    middle: float | None = None
    after: float | None = None
    vram_before: float | None = None  # free on the card, GB
    vram_after: float | None = None
    ram_free: float | None = None  # the lowest it got
    done: int = 0
    stopped_by: str = ""
    seconds: float = 0.0

    @property
    def growth_mb(self) -> float:
        """How much more it took up at the end than in the middle."""
        if self.middle is None or self.after is None:
            return 0.0
        return (self.after - self.middle) * 1024

    @property
    def is_growing(self) -> bool:
        return self.growth_mb > GROWTH_MB

    def data(self) -> dict:
        return {SAVED_AS.get(key, key): value for key, value in asdict(self).items()}


@dataclass
class Load:
    name: str
    action: Callable[[int], object]  # with the number of the repetition, from 0
    times: int
    # every repetition is more load (windows of helpers): there growing is normal
    in_steps: bool = False
    afterwards: Callable[[], object] = field(default=lambda: None)


def put_under_load(
    load: Load,
    measure: Callable[[], Measured] = measure,
    own_use: Callable[[], float | None] = own_use,
    clock: Callable[[], float] = time.monotonic,
) -> Result:
    started, measured = clock(), measure()
    result = Result(
        load.name, before=own_use(), vram_before=measured.vram_free, ram_free=measured.ram_free
    )
    try:
        for i in range(load.times):
            measured = measure()
            result.ram_free = min(
                (value for value in (result.ram_free, measured.ram_free) if value is not None),
                default=None,
            )
            if measured.ram != GOOD:
                result.stopped_by = "speicher"
                break
            load.action(i)
            result.done = i + 1
            if result.done == max(load.times // 2, 1) and not load.in_steps:
                result.middle = own_use()
        measured = measure()
        result.after, result.vram_after = own_use(), measured.vram_free
        result.ram_free = min(
            (value for value in (result.ram_free, measured.ram_free) if value is not None),
            default=None,
        )
    # a load that does not work (no Chromium, no model) does not hold up the others
    except Exception as error:
        result.stopped_by = f"{type(error).__name__}: {str(error)[:120]}"
    finally:
        with contextlib.suppress(Exception):
            load.afterwards()
    result.seconds = round(clock() - started, 1)
    return result


def line(result: Result) -> str:
    in_gb = lambda value: "?" if value is None else f"{value:.2f}"  # noqa: E731
    text = T(
        "stress.zeile",
        name=T(f"stress.{result.name}"),
        n=result.done,
        vorher=in_gb(result.before),
        nachher=in_gb(result.after),
        frei=in_gb(result.ram_free),
    )
    if result.vram_before is not None and result.vram_after is not None:
        text += " " + T(
            "stress.vram", vorher=in_gb(result.vram_before), nachher=in_gb(result.vram_after)
        )
    if result.stopped_by:
        text += " " + (
            T("stress.knapp")
            if result.stopped_by == "speicher"
            else T("stress.ging_nicht", grund=result.stopped_by)
        )
    elif result.is_growing:
        text += " " + T("stress.waechst", mb=f"{result.growth_mb:.0f}")
    return text


def sample_boards() -> list[list[dict]]:
    """Shapes for the stage that are checked already, a different kind for each board."""
    from ..overlay.board import prepare_shape
    from ..overlay.board_placement import place_shapes

    raw: list[list[dict]] = [
        [{"form": "matrixprodukt", "a": [[1, 2], [3, 4]], "b": [[5, 6], [7, 8]]}],
        [{"form": "graph", "kurven": [{"ausdruck": "sin(x)", "von": -6, "bis": 6}]}],
        [{"form": "formel", "text": r"\int_0^1 x^2\,dx = \frac{1}{3}"}],
        [{"form": "liste", "eintraege": ["Eins", "Zwei", "Drei"]}],
        [
            {
                "form": "netz",
                "knoten": [{"id": "a", "text": "Start"}, {"id": "b", "text": "Ziel"}],
                "kanten": [{"von": "a", "nach": "b"}],
            }
        ],
    ]
    boards = []
    for shapes in raw:
        checked = []
        for shape in place_shapes(
            [{"form": "tafel", "text": "Stresstest"}, *(prepare_shape(shape) for shape in shapes)],
            1456,
            819,
        ):
            entry = {key: value for key, value in shape.items() if key != "mass"}
            if "mass" in shape:
                entry["m"] = [round(value, 3) for value in shape["mass"][:2]]
            if shape["form"] == "tafel":
                entry["kopf"] = 72
            checked.append(entry)
        boards.append(checked)
    return boards


def loads(config: Any, tools: Any, say: Callable[[str], object], data: Any) -> list[Load]:
    loads: list[Load] = []
    made: dict[str, Any] = {}

    def listen(i: int) -> None:
        import numpy as np

        from ..audio.hearing import load_recogniser
        from ..common.configuration import language

        if "m" not in made:
            made["m"], how = load_recogniser(
                config["ohr"]["modell"],
                lambda message: None,
                config["ohr"].get("modell_cpu", "small"),
                language(config),
            )
            say("  " + how)
        rng = np.random.default_rng(i)
        sound = (
            0.05 * rng.standard_normal(16000 * 6)
            + 0.2 * np.sin(np.arange(16000 * 6) * (0.05 + i % 7 / 100))
        ).astype(np.float32)
        # without a filter: noise is really to be calculated
        list(
            made["m"].transcribe(sound, language=language(config), beam_size=1, vad_filter=False)[0]
        )

    def stage(i: int) -> None:
        from ..overlay.stage import Stage

        if "b" not in made:
            made["b"], made["tafeln"] = Stage(), sample_boards()
            time.sleep(4)  # the window is loading
        made["b"].send({"art": "wischen"})
        made["b"].send(
            {
                "art": "zeichne",
                "formen": made["tafeln"][i % len(made["tafeln"])],
                "dauer_ms": 60000,
                "bleibt": True,
                "sofort": True,
            }
        )
        time.sleep(0.25)

    def helper(i: int) -> None:
        import threading

        from ..helpers.swarm import BrowserHouse

        made.setdefault("h", BrowserHouse()).open_window(
            i + 1, None, threading.Event(), f"Stresstest {i + 1}"
        )
        time.sleep(2)

    def model(i: int) -> None:
        import types

        from ..brain.local_brain import LocalBrain
        from ..common.event_log import EventLog

        made.setdefault(
            "l", LocalBrain(types.SimpleNamespace(halt=lambda: None), config, EventLog(None))
        )._request([{"role": "user", "content": "Antworte mit bild."}])

    loads.append(Load("hoeren", listen, SENTENCES, afterwards=lambda: made.pop("m", None)))
    loads.append(Load("buehne", stage, BOARDS, afterwards=lambda: made["b"].end()))
    loads.append(
        Load("helfer", helper, HELPERS, in_steps=True, afterwards=lambda: made["h"].close_all())
    )
    if config["gehirn"].get("weg") == "lokal":
        loads.append(Load("lokal", model, 3, in_steps=True, afterwards=lambda: made["l"].unload()))
    return loads


def run(
    config: Any,
    tools: Any,
    say: Callable[[str], object],
    data: Any,
    only: Iterable[Load] | None = None,
) -> int:
    measured = measure()
    say(
        T(
            "stress.start",
            frei="?" if measured.ram_free is None else f"{measured.ram_free:.1f}",
            ganz="?" if measured.ram_total is None else f"{measured.ram_total:.0f}",
        )
    )
    results = []
    for load in only if only is not None else loads(config, tools, say, data):
        say(f"  {T(f'stress.{load.name}')} ...")
        result = put_under_load(load)
        results.append(result)
        say("  " + line(result))
        import gc

        gc.collect()
    with contextlib.suppress(OSError):
        (data / "stresstest.json").write_text(
            json.dumps([result.data() for result in results], ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
    failed = [result for result in results if result.is_growing or result.stopped_by == "speicher"]
    say(T("stress.schlecht") if failed else T("stress.gut"))
    return 1 if failed else 0
