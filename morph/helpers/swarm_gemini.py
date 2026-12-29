"""Swarm with Gemini: helpers think over the Gemini API instead of Claude.

The loop of the helper stays the same (swarm.Helper: gatekeeper, countdown, emergency stop, budget).
Here is only the translation: conversation and tools into Gemini's format (function calling), the
answer back into the form the helper knows (blocks text and tool_use, stop_reason, usage). The costs
are calculated with the prices from [schwarm] (an estimate) and go into the common cost book: the
limits per task, day and month count for everything together.

The SDK google-genai is only in `GeminiAdapter` (extra "gemini" in pyproject.toml). The names of its
calls come from its documentation (genai.Client, client.models.generate_content,
types.GenerateContentConfig, types.Tool, types.FunctionDeclaration,
types.AutomaticFunctionCallingConfig). The loop is tested with a stand-in for the adapter.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from types import SimpleNamespace as N
from typing import Any

from ..tools.errors import Stopped

TYPES = {
    "object": "OBJECT",
    "string": "STRING",
    "integer": "INTEGER",
    "number": "NUMBER",
    "boolean": "BOOLEAN",
    "array": "ARRAY",
}


def gemini_schema(schema: dict) -> dict | None:
    """JSON schema of the tools into Gemini's schema (a subset of OpenAPI): types in capitals,
    additionalProperties gone. Without fields: None (then Gemini wants no parameters at all).
    """
    if not isinstance(schema, dict):
        return None
    result: dict = {"type": TYPES.get(schema.get("type", "string"), "STRING")}
    if "description" in schema:
        result["description"] = str(schema["description"])
    if "enum" in schema:
        result["enum"] = [str(option) for option in schema["enum"]]
    if schema.get("type") == "object":
        fields = {
            key: gemini_schema(value) for key, value in (schema.get("properties") or {}).items()
        }
        if not fields:
            return None
        result["properties"] = fields
        if schema.get("required"):
            result["required"] = list(schema["required"])
    if schema.get("type") == "array" and "items" in schema:
        result["items"] = gemini_schema(schema["items"])
    return result


def gemini_contents(messages: list) -> list:
    """The conversation of the helper (in the form of the Claude API) as contents for Gemini: dicts
    with role and parts. Answers from Gemini itself go back unchanged (field `raw`), so that
    their signatures stay valid.
    """
    names: dict[str, str] = {}
    contents: list = []
    for message in messages:
        content = message.get("content")
        if message.get("role") == "assistant":
            blocks = content if isinstance(content, list) else []
            for block in blocks:
                if getattr(block, "type", "") == "tool_use":
                    names[block.id] = block.name
            raw = next(
                (
                    getattr(block, "raw", None)
                    for block in blocks
                    if getattr(block, "raw", None) is not None
                ),
                None,
            )
            if raw is not None:
                contents.append(raw)
                continue
            parts = []
            for block in blocks:
                if getattr(block, "type", "") == "text" and block.text:
                    parts.append({"text": block.text})
                elif getattr(block, "type", "") == "tool_use":
                    parts.append(
                        {"function_call": {"name": block.name, "args": dict(block.input or {})}}
                    )
            contents.append({"role": "model", "parts": parts or [{"text": ""}]})
            continue
        if isinstance(content, str):
            contents.append({"role": "user", "parts": [{"text": content}]})
            continue
        parts = []
        for entry in content or []:
            if isinstance(entry, dict) and entry.get("type") == "tool_result":
                text = entry.get("content")
                if isinstance(text, list):
                    text = " ".join(item.get("text", "") for item in text if isinstance(item, dict))
                key = "fehler" if entry.get("is_error") else "ergebnis"
                parts.append(
                    {
                        "function_response": {
                            "name": names.get(str(entry.get("tool_use_id")), "unbekannt"),
                            "response": {key: str(text or "")},
                        }
                    }
                )
            elif isinstance(entry, dict) and entry.get("type") == "text":
                parts.append({"text": entry.get("text", "")})
        contents.append({"role": "user", "parts": parts or [{"text": ""}]})
    return contents


def answer_from_gemini(raw: Any, counter: Iterator[int]) -> N:
    """Gemini's answer in the form the helper knows.

    `counter`: gives consecutive numbers for the ids.
    """
    candidate = (getattr(raw, "candidates", None) or [None])[0]
    content = getattr(candidate, "content", None)
    blocks = []
    for part in getattr(content, "parts", None) or []:
        call = getattr(part, "function_call", None)
        if call is not None and getattr(call, "name", None):
            call_id = getattr(call, "id", None) or f"gemini_{next(counter)}"
            blocks.append(
                N(
                    type="tool_use",
                    id=call_id,
                    name=call.name,
                    input=dict(getattr(call, "args", None) or {}),
                )
            )
        elif getattr(part, "text", None) and not getattr(part, "thought", False):
            blocks.append(N(type="text", text=part.text))
    if blocks and content is not None:
        blocks[0].raw = content  # goes back unchanged next time
    reason = str(getattr(candidate, "finish_reason", "") or "").upper()
    if any(block.type == "tool_use" for block in blocks):
        stop = "tool_use"
    elif "MAX_TOKENS" in reason:
        stop = "max_tokens"
    elif (
        any(word in reason for word in ("SAFETY", "PROHIBITED", "BLOCKLIST", "SPII", "RECITATION"))
        or candidate is None
    ):
        stop = "refusal"
    else:
        stop = "end_turn"
    usage = getattr(raw, "usage_metadata", None)
    tokens_in = int(getattr(usage, "prompt_token_count", 0) or 0)
    tokens_out = int(getattr(usage, "candidates_token_count", 0) or 0) + int(
        getattr(usage, "thoughts_token_count", 0) or 0
    )
    return N(
        content=blocks,
        stop_reason=stop,
        usage=N(
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
        model="gemini",
    )


def price_of(tokens_in: int, tokens_out: int, price_in: float, price_out: float) -> float:
    """USD from tokens and prices per million tokens (from [schwarm], an estimate, what counts is
    Google's bill).
    """
    return tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out


class GeminiAdapter:
    """The only place with the SDK google-genai."""

    def __init__(self, key: str, model: str) -> None:
        from google import genai  # if it is missing: ImportError, the leader says one sentence
        from google.genai import types

        self.types, self.model = types, model
        self.client = genai.Client(api_key=key)

    def generate(
        self, system: str, contents: list, tools: list[dict] | None, max_tokens: int
    ) -> Any:
        types = self.types
        declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters=gemini_schema(tool["input_schema"]),
            )
            for tool in tools or []
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        return self.client.models.generate_content(
            model=self.model, contents=contents, config=config
        )


class GeminiAsker:
    """Like swarm.Asker (ask returns (answer, USD)), but over Gemini.

    Thread safe; an emergency stop ends the waiting.
    """

    def __init__(
        self, adapter: Any, costs: Any, stop: Any, log: Any, price_in: float, price_out: float
    ) -> None:
        self.adapter, self.costs, self.stop, self.log = adapter, costs, stop, log
        self.price_in, self.price_out = price_in, price_out
        self._counter = iter(range(1, 10**9))
        self._lock = threading.Lock()

    def ask(
        self,
        system: str,
        messages: list,
        tools: list | None = None,
        format: dict | None = None,
        max_tokens: int = 8000,
    ) -> tuple[Any, float]:
        self.costs.check_limits()
        if format is not None:  # splitting: only JSON, read_parts is tolerant
            system += (
                "\n\nAntworten Sie nur mit einem JSON-Objekt nach diesem Schema, ohne Text darum: "
                + _short_schema(format)
            )
        result: dict = {}

        def run() -> None:
            try:
                result["roh"] = self.adapter.generate(
                    system, gemini_contents(messages), tools, max_tokens
                )
            except Exception as error:  # noqa: BLE001  raise it again in the leader's thread
                result["fehler"] = error

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        while thread.is_alive():
            if self.stop.is_set():
                # the call runs to its end in the background, its result does not count
                raise Stopped("Notstopp")
            thread.join(0.05)
        if self.stop.is_set():
            raise Stopped("Notstopp")
        if "fehler" in result:
            raise result["fehler"]
        with self._lock:
            answer = answer_from_gemini(result["roh"], self._counter)
        usd = price_of(
            answer.usage.input_tokens, answer.usage.output_tokens, self.price_in, self.price_out
        )
        self.costs.add(usd)
        return answer, usd


def _short_schema(format: dict) -> str:
    import json

    return json.dumps(format, ensure_ascii=False)[:1500]
