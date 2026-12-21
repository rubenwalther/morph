"""Schwarm mit Gemini: Helfer denken über die Gemini-API statt über Claude.

Die Schleife des Helfers bleibt dieselbe (schwarm.Helfer: Pförtner, Countdown, Notstopp, Kostendeckel). Hier steht nur die
Übersetzung: Gespräch und Werkzeuge ins Format von Gemini (Function Calling), die Antwort zurück in die Form, die der Helfer
kennt (Blöcke text und tool_use, stop_reason, usage). Die Kosten rechnet er mit den Preisen aus [schwarm] (Schätzung) und
bucht sie ins gemeinsame Kostenbuch: Die Grenzen je Auftrag, Tag und Monat gelten für alles zusammen.

Das SDK google-genai steckt allein in `GeminiAdapter` (Extra "gemini" in pyproject.toml). UNGEPRÜFT: Das SDK gibt es unter Linux
nicht, die Namen der Aufrufe stammen aus seiner Dokumentation (genai.Client, client.models.generate_content,
types.GenerateContentConfig, types.Tool, types.FunctionDeclaration, types.AutomaticFunctionCallingConfig). Die Schleife ist
mit einem nachgebauten Adapter getestet.
"""
from __future__ import annotations

import threading
from types import SimpleNamespace as N

from .werkzeuge import Gestoppt

TYPEN = {"object": "OBJECT", "string": "STRING", "integer": "INTEGER", "number": "NUMBER", "boolean": "BOOLEAN", "array": "ARRAY"}


def gemini_schema(schema: dict) -> dict | None:
    """JSON-Schema der Werkzeuge ins Schema von Gemini (OpenAPI-Teilmenge): Typen gross, additionalProperties weg.
    Ohne Felder: None (Gemini will dann gar keine Parameter)."""
    if not isinstance(schema, dict):
        return None
    aus: dict = {"type": TYPEN.get(schema.get("type", "string"), "STRING")}
    if "description" in schema:
        aus["description"] = str(schema["description"])
    if "enum" in schema:
        aus["enum"] = [str(x) for x in schema["enum"]]
    if schema.get("type") == "object":
        felder = {k: gemini_schema(v) for k, v in (schema.get("properties") or {}).items()}
        if not felder:
            return None
        aus["properties"] = felder
        if schema.get("required"):
            aus["required"] = list(schema["required"])
    if schema.get("type") == "array" and "items" in schema:
        aus["items"] = gemini_schema(schema["items"])
    return aus


def gemini_inhalte(nachrichten: list) -> list:
    """Das Gespräch des Helfers (Form der Claude-API) als Inhalte für Gemini: dicts mit role und parts. Antworten von Gemini
    selbst gehen unverändert zurück (Feld `roh`), damit deren Signaturen gültig bleiben."""
    namen: dict[str, str] = {}
    aus: list = []
    for n in nachrichten:
        inhalt = n.get("content")
        if n.get("role") == "assistant":
            bloecke = inhalt if isinstance(inhalt, list) else []
            for b in bloecke:
                if getattr(b, "type", "") == "tool_use":
                    namen[b.id] = b.name
            roh = next((getattr(b, "roh", None) for b in bloecke if getattr(b, "roh", None) is not None), None)
            if roh is not None:
                aus.append(roh)
                continue
            teile = []
            for b in bloecke:
                if getattr(b, "type", "") == "text" and b.text:
                    teile.append({"text": b.text})
                elif getattr(b, "type", "") == "tool_use":
                    teile.append({"function_call": {"name": b.name, "args": dict(b.input or {})}})
            aus.append({"role": "model", "parts": teile or [{"text": ""}]})
            continue
        if isinstance(inhalt, str):
            aus.append({"role": "user", "parts": [{"text": inhalt}]})
            continue
        teile = []
        for e in inhalt or []:
            if isinstance(e, dict) and e.get("type") == "tool_result":
                text = e.get("content")
                if isinstance(text, list):
                    text = " ".join(x.get("text", "") for x in text if isinstance(x, dict))
                schluessel = "fehler" if e.get("is_error") else "ergebnis"
                teile.append({"function_response": {"name": namen.get(e.get("tool_use_id"), "unbekannt"),
                                                    "response": {schluessel: str(text or "")}}})
            elif isinstance(e, dict) and e.get("type") == "text":
                teile.append({"text": e.get("text", "")})
        aus.append({"role": "user", "parts": teile or [{"text": ""}]})
    return aus


def antwort_aus_gemini(roh, zaehler) -> N:
    """Die Antwort von Gemini in der Form, die der Helfer kennt. `zaehler`: liefert fortlaufende Nummern für die Kennungen."""
    kandidat = (getattr(roh, "candidates", None) or [None])[0]
    inhalt = getattr(kandidat, "content", None)
    bloecke = []
    for teil in getattr(inhalt, "parts", None) or []:
        aufruf = getattr(teil, "function_call", None)
        if aufruf is not None and getattr(aufruf, "name", None):
            kennung = getattr(aufruf, "id", None) or f"gemini_{next(zaehler)}"
            bloecke.append(N(type="tool_use", id=kennung, name=aufruf.name, input=dict(getattr(aufruf, "args", None) or {})))
        elif getattr(teil, "text", None) and not getattr(teil, "thought", False):
            bloecke.append(N(type="text", text=teil.text))
    if bloecke and inhalt is not None:
        bloecke[0].roh = inhalt  # für das nächste Mal unverändert zurück
    grund = str(getattr(kandidat, "finish_reason", "") or "").upper()
    if any(b.type == "tool_use" for b in bloecke):
        stop = "tool_use"
    elif "MAX_TOKENS" in grund:
        stop = "max_tokens"
    elif any(w in grund for w in ("SAFETY", "PROHIBITED", "BLOCKLIST", "SPII", "RECITATION")) or kandidat is None:
        stop = "refusal"
    else:
        stop = "end_turn"
    u = getattr(roh, "usage_metadata", None)
    ein = int(getattr(u, "prompt_token_count", 0) or 0)
    aus = int(getattr(u, "candidates_token_count", 0) or 0) + int(getattr(u, "thoughts_token_count", 0) or 0)
    return N(content=bloecke, stop_reason=stop, usage=N(input_tokens=ein, output_tokens=aus, cache_read_input_tokens=0,
                                                         cache_creation_input_tokens=0), model="gemini")


def preis(ein: int, aus: int, preis_ein: float, preis_aus: float) -> float:
    """USD aus Tokens und Preisen je Million Tokens (aus [schwarm], eine Schätzung, massgebend ist Googles Abrechnung)."""
    return ein / 1e6 * preis_ein + aus / 1e6 * preis_aus


class GeminiAdapter:
    """Die einzige Stelle mit dem SDK google-genai. UNGEPRÜFT (siehe oben)."""

    def __init__(self, schluessel: str, modell: str):
        from google import genai  # fehlt es: ImportError, der Leiter sagt einen Satz
        from google.genai import types
        self.types, self.modell = types, modell
        self.klient = genai.Client(api_key=schluessel)

    def erzeuge(self, system: str, inhalte: list, werkzeuge: list[dict] | None, max_tokens: int):
        t = self.types
        deklarationen = [t.FunctionDeclaration(name=w["name"], description=w["description"], parameters=gemini_schema(w["input_schema"]))
                         for w in werkzeuge or []]
        config = t.GenerateContentConfig(system_instruction=system, max_output_tokens=max_tokens,
                                         tools=[t.Tool(function_declarations=deklarationen)] if deklarationen else None,
                                         automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True))
        return self.klient.models.generate_content(model=self.modell, contents=inhalte, config=config)


class GeminiAnfrager:
    """Wie schwarm.Anfrager (frage gibt (Antwort, USD)), aber über Gemini. Fadensicher; Notstopp bricht das Warten ab."""

    def __init__(self, adapter, kosten, stopp, protokoll, preis_ein: float, preis_aus: float):
        self.adapter, self.kosten, self.stopp, self.protokoll = adapter, kosten, stopp, protokoll
        self.preis_ein, self.preis_aus = preis_ein, preis_aus
        self._zaehler = iter(range(1, 10 ** 9))
        self._sperre = threading.Lock()

    def frage(self, system: str, nachrichten: list, werkzeuge: list | None = None, format: dict | None = None,
              max_tokens: int = 8000):
        self.kosten.pruefen()
        if format is not None:  # Zerlegen: nur JSON, lies_teile ist tolerant
            system += "\n\nAntworten Sie nur mit einem JSON-Objekt nach diesem Schema, ohne Text darum: " + _kurzschema(format)
        ergebnis: dict = {}

        def los():
            try:
                ergebnis["roh"] = self.adapter.erzeuge(system, gemini_inhalte(nachrichten), werkzeuge, max_tokens)
            except Exception as e:  # noqa: BLE001  im Faden des Leiters wieder werfen
                ergebnis["fehler"] = e
        faden = threading.Thread(target=los, daemon=True)
        faden.start()
        while faden.is_alive():
            if self.stopp.is_set():
                raise Gestoppt("Notstopp")  # der Aufruf läuft im Hintergrund zu Ende, sein Ergebnis zählt nicht
            faden.join(0.05)
        if self.stopp.is_set():
            raise Gestoppt("Notstopp")
        if "fehler" in ergebnis:
            raise ergebnis["fehler"]
        with self._sperre:
            antwort = antwort_aus_gemini(ergebnis["roh"], self._zaehler)
        usd = preis(antwort.usage.input_tokens, antwort.usage.output_tokens, self.preis_ein, self.preis_aus)
        self.kosten.buchen(usd)
        return antwort, usd


def _kurzschema(format: dict) -> str:
    import json
    return json.dumps(format, ensure_ascii=False)[:1500]

