"""Cost records with hard limits. Prices per million tokens in USD (as documented on 03.11.2026)."""

from __future__ import annotations

import datetime as dt
import json
import threading
from pathlib import Path
from typing import Any

PRICES = {  # input, output, cache read, cache write (5 minutes)
    "claude-fable-5-2": (8.00, 40.00, 0.20, 10.00),  # experimental; as documented on 21.12.2026
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
    "claude-sonnet-5": (2.00, 10.00, 0.20, 2.50),
}
MOST_EXPENSIVE = (10.00, 50.00, 1.00, 12.50)  # unknown model: better to calculate too much


class LimitReached(Exception):  # noqa: N818 - it is a reason, not a defect
    which = ""  # "Auftrag", "Tag" or "Monat" if a limit of the cost records is reached


def price(model: str, usage: Any, is_fast: bool = False) -> float:
    def count(name: str) -> int:
        return int(getattr(usage, name, None) or 0)

    input_price, output_price, read_price, write_price = PRICES.get(model, MOST_EXPENSIVE)
    fresh, read, written = (
        count("input_tokens"),
        count("cache_read_input_tokens"),
        count("cache_creation_input_tokens"),
    )
    if model == "claude-haiku-5-5" and fresh + read + written > 100_000:
        input_price, output_price, read_price, write_price = (
            5 * x for x in (input_price, output_price, read_price, write_price)
        )
    total = (
        fresh * input_price
        + count("output_tokens") * output_price
        + read * read_price
        + written * write_price
    ) / 1e6
    return total * (2 if is_fast else 1)


class CostBook:
    def __init__(
        self,
        file: Path,
        per_task: float,
        per_day: float,
        per_month: float,
        today: Any = dt.date.today,
    ) -> None:
        self.file, self.limits, self.today = file, (per_task, per_day, per_month), today
        self.task_total = 0.0
        self._lock = threading.Lock()
        self._days: dict[str, float] = {}
        if file.exists():  # broken cost records: do not silently start at zero
            try:
                self._days = {
                    str(day): float(amount)
                    for day, amount in json.loads(file.read_text(encoding="utf-8")).items()
                }
            except (ValueError, AttributeError, TypeError) as error:
                raise LimitReached(f"Kostenbuch unlesbar: {file}") from error

    def today_total(self) -> float:
        return self._days.get(self.today().isoformat(), 0.0)

    def month_total(self) -> float:
        month = self.today().isoformat()[:7]
        return sum(amount for day, amount in self._days.items() if day.startswith(month))

    def new_task(self) -> None:
        self.task_total = 0.0

    def check_limits(self) -> None:
        for name, spent, limit in zip(
            ("Auftrag", "Tag", "Monat"),
            (self.task_total, self.today_total(), self.month_total()),
            self.limits,
            strict=False,
        ):
            if spent >= limit:
                error = LimitReached(
                    f"Kostengrenze je {name} erreicht ({spent:.2f} von {limit:.2f} USD)"
                )
                error.which = name
                raise error

    def remaining(self) -> tuple[float, str]:
        """What is left until the closest limit, in USD, and which one that is ("Auftrag", "Tag" or
        "Monat").
        """
        left = [
            (limit - spent, name)
            for name, spent, limit in zip(
                ("Auftrag", "Tag", "Monat"),
                (self.task_total, self.today_total(), self.month_total()),
                self.limits,
                strict=False,
            )
        ]
        amount, name = min(left, key=lambda item: item[0])
        return max(0.0, amount), name

    def add(self, usd: float) -> None:
        with self._lock:
            day = self.today().isoformat()
            self.task_total += usd
            self._days[day] = self._days.get(day, 0.0) + usd
            new_file = self.file.with_suffix(".neu")
            new_file.write_text(json.dumps(self._days, indent=1), encoding="utf-8")
            new_file.replace(self.file)
