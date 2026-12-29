"""Morph looks things up in its own manual (README.md and docs/) instead of guessing about itself:
what can it do, how does it work, what is new?

It reads only these files, which come with it. The headings are part of the description of the tool
`anleitung`: a new section in docs/ is known without any further work.
"""

from __future__ import annotations

import functools
import re

from ..common import configuration

PAGES = (
    "README.md",
    *(
        f"docs/{n}.md"
        for n in (
            "usage",
            "safety",
            "known-limits",
            "configuration",
            "voices-and-languages",
            "claude",
            "swarm",
            "video-mode",
            "speed",
            "privacy",
            "installation",
            "changelog",
        )
    ),
)
LOCATION = configuration.ROOT
MAX_CHARACTERS = 12000  # characters per section


@functools.lru_cache(maxsize=1)
def sections() -> dict[str, str]:
    """Heading -> text.

    If two pages have the same heading, the second one gets the name of the page as well.
    """
    found: dict[str, str] = {}
    for page in PAGES:
        try:
            text = (LOCATION / page).read_text(encoding="utf-8")
        except OSError:  # a page is missing: then without it
            continue
        title = (re.findall(r"^# (.+)$", text, re.M) or [page])[0]
        parts = re.split(
            r"^## (.+)$" if "changelog" not in page else r"(?!)()",
            re.sub(
                r"```mermaid.*?```|</?(?:img|details|summary|br|p|a|div|picture|source|sub|sup|"
                r"kbd)\b[^>\n]*>|!\[[^\]]*\]\([^)]*\)|^\[Back to[^\n]*$",
                "",
                text,
                flags=re.S | re.M,
            ),
            flags=re.M,
        )
        for heading, body in zip(
            [title, *parts[1::2]],
            [re.sub(r"^# .+$", "", parts[0], count=1, flags=re.M), *parts[2::2]],
            strict=False,
        ):
            if len(body.strip()) > 40:
                found[heading if heading not in found else f"{heading} ({title})"] = re.sub(
                    r"\n{3,}", "\n\n", body.strip()
                )[:MAX_CHARACTERS]
    return found


def version_sentence() -> str:
    """The whole version number and what is new in it.

    The sentence belongs to exactly one number: if there is none, Morph says where to look instead
    of calling something old new.
    """
    from .. import __version__ as version
    from ..common.texts import TEXTS, T

    key = f"version.neu.{version}"
    return (
        f"{T('version.satz', nr=version)} {T(key if key in TEXTS else 'version.neu.sonst')} "
        f"{T('version.fragen')}"
    )


def read(names: list[str]) -> str:
    every = sections()
    return "\n\n".join(
        f"## {name}\n{every[name]}" for name in dict.fromkeys(names) if name in every
    )
