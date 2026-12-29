"""Checks what Claude passes to a tool before anything happens on the screen."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from .errors import WrongInput

MEMBERS = tomllib.loads(
    (Path(__file__).parent.parent / "mitglieder.toml").read_text(encoding="utf-8")
)


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e7


def check_fields(name: str, data: Any) -> dict:
    """Check a call of the screen toolset against mitglieder.toml."""
    if name not in MEMBERS:
        raise WrongInput(
            f"Werkzeug '{name}' kennt dieser PC nicht. Vorhanden: {', '.join(MEMBERS)}"
        )
    fields = MEMBERS[name]
    if "gesperrt" in fields:
        raise WrongInput(f"'{name}' ist hier abgeschaltet: {fields['gesperrt']}")
    if not isinstance(data, dict):
        raise WrongInput("Eingabe ist kein Objekt")
    for field, kind in fields.items():
        optional, kind = kind.endswith("?"), kind.rstrip("?")
        value = data.get(field)
        if value is None:
            if optional:
                continue
            raise WrongInput(
                f"'{name}' braucht das Feld '{field}' ({kind}). Bekommen: {sorted(data)}"
            )
        valid = {
            "punkt": lambda x: (
                isinstance(x, (list, tuple)) and len(x) == 2 and all(map(_is_number, x))
            ),
            "bereich": lambda x: (
                isinstance(x, (list, tuple)) and len(x) == 4 and all(map(_is_number, x))
            ),
            "text": lambda x: isinstance(x, str),
            "zahl": _is_number,
        }[kind](value)
        if not valid:
            raise WrongInput(f"'{name}': Feld '{field}' ist kein {kind}")
    return data


def title_as_shape(name: str, data: Any) -> None:
    """Turn a title given next to the shapes into a heading.

    Haiku likes to call `zeichne` that way, and would otherwise lose a round over it.
    """
    if (
        name == "zeichne"
        and isinstance(data, dict)
        and isinstance(data.get("titel"), str)
        and isinstance(data.get("formen"), list)
    ):
        title = data.pop("titel").strip()
        if title and not any(
            isinstance(shape, dict)
            and (
                shape.get("form") == "tafel" or shape.get("form") == "modell" and shape.get("text")
            )
            for shape in data["formen"]
        ):
            data["formen"].insert(0, {"form": "tafel", "text": title})


def check_schema(data: Any, schema: dict, where: str = "Eingabe") -> None:
    """Check the input of Morph's own tools: only what their schemas use."""
    kind = str(schema.get("type"))
    checks = {
        "object": lambda x: isinstance(x, dict),
        "array": lambda x: isinstance(x, list),
        "string": lambda x: isinstance(x, str),
        "number": _is_number,
        "integer": lambda x: isinstance(x, int) and not isinstance(x, bool),
        "boolean": lambda x: isinstance(x, bool),
    }
    if not checks[kind](data):
        raise WrongInput(f"{where} ist kein {kind}")
    if "enum" in schema and data not in schema["enum"]:
        raise WrongInput(f"{where} muss eines sein von: {', '.join(schema['enum'])}")
    if kind == "object":
        missing = [key for key in schema["required"] if key not in data]
        unknown = [key for key in data if key not in schema["properties"]]
        # one field too many on a part of a model (Haiku likes to write `symbol`): leave it out
        # instead of losing a round
        if unknown and re.search(r"\.teile\[\d+\]$", where):
            # this is how it means the label
            if isinstance(data.get("name"), str) and not data.get("text"):
                data["text"] = data["name"]
            for key in unknown:
                del data[key]
            unknown = []
        if missing or unknown:
            raise WrongInput(f"{where}: fehlt {missing}, unbekannt {unknown}")
        for key, x in data.items():
            check_schema(x, schema["properties"][key], f"{where}.{key}")
    if kind == "array":
        if len(data) > schema.get("maxItems", 1000):
            raise WrongInput(f"{where}: zu viele Einträge")
        for i, x in enumerate(data):
            check_schema(x, schema["items"], f"{where}[{i}]")
