"""API keys: reading them from the Windows vault, storing them, and what to say without one."""

from __future__ import annotations

import getpass
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..app import installation
from ..common import configuration
from ..common.texts import T, current_language
from .console import say

if TYPE_CHECKING:
    from anthropic import Anthropic

    from ..common.configuration import Config

SECOND = (
    f"anthropic_{configuration.SECOND_ACCOUNT}"  # the API key of the second account in the vault
)
# gemini: Gemini API for the browser helpers; google: only the voice
KEYS = ("anthropic", SECOND, "google", "gemini")


def read_key(name: str) -> str | None:
    import keyring

    key: str | None = keyring.get_password("dirigent", name)
    return key


def store_key(
    name: str,
    ask_secret: Callable[[str], str] | None = None,
    store: Callable[[str, str], None] | None = None,
) -> int:
    if name not in KEYS:
        say(T("kon.nur_schluessel", namen=", ".join(f"'{key_name}'" for key_name in KEYS)))
        return 2
    try:
        value = installation.normalize_key(
            (ask_secret or getpass.getpass)(T("kon.schluessel_eingeben", name=name))
        )
    except (EOFError, KeyboardInterrupt):
        value = None
    if not value:
        say(T("kon.kein_schluessel_form"))
        return 1
    (store or installation.store_key)(name, value)
    say(T("kon.gespeichert", name=name))
    return 0


def key_instructions(config: Config | None = None) -> str:
    """The sentence for a missing Anthropic key, in the language that is set right now (never fixed
    at import).

    For the second account it names that one's key.
    """
    if config is not None and installation.key_name(config) == SECOND:
        return T(
            "kon.konto_schluessel",
            name=configuration.second_account_name(current_language()),
            zweit=SECOND,
        ).strip()
    return T("kon.anleitung")


def build_client(config: Config) -> Anthropic | None:
    """Build the Anthropic client for the API way and for the browser helpers over the API.

    None if the vault holds no key for the chosen account. If the key of the second account is
    missing, it never silently takes the private one.
    """
    import anthropic

    key = read_key(installation.key_name(config))
    return anthropic.Anthropic(api_key=key, max_retries=2, timeout=90) if key else None


def start_client(config: Config) -> Anthropic | None:
    """Build the client at the start.

    Without a key it only works if [gehirn] weg is "abo" or "lokal" (then None); otherwise
    SystemExit with both ways out.
    """
    client = build_client(config)
    if client is None and config["gehirn"].get("weg", "api") not in ("abo", "lokal"):
        raise SystemExit(
            T("kon.start_ohne_schluessel")
            if installation.key_name(config) != SECOND
            else key_instructions(config)
        )
    return client
