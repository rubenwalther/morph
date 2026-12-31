"""On the real page: what a command does stands in ordinary type above the command itself, which
keeps its fixed width. The text as a whole stays one, so nothing gets lost when a card is shortened.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import buehne_im_browser as stage_in_browser  # noqa: E402
from test_bedienung_seite import browser  # noqa: E402, F401

WORDS = "Löscht «build» mit allem darin, endgültig, ohne Papierkorb.\n\n"
COMMAND = "Remove-Item -Recurse -Force build"
FONT = "q => getComputedStyle(document.querySelector(q)).fontFamily"


@pytest.fixture
def page(browser):  # noqa: F811
    shown = stage_in_browser.ImBrowser(browser)
    yield shown
    shown.zu()


def show(page, words: str = WORDS, command: str = COMMAND) -> None:
    page.send(
        art="karte",
        aktion="Soll ich das im Terminal ausführen?",
        ziel="WindowsTerminal.exe · Windows PowerShell",
        inhalt=words + command,
        worte=len(words),
        fest=True,
        hinweis="Zweimal kurz tippen: zustimmen. Escape: verwerfen.",
        tasten=["Escape"],
        rest="Es fehlen {n} Zeichen",
    )
    page.warte(300)


def test_the_words_are_easy_to_read_and_the_command_stays_a_command(page):
    show(page)
    assert page.js("document.querySelector('#ki .worte').textContent") == WORDS
    assert page.js("document.getElementById('ki').textContent") == WORDS + COMMAND
    assert "Mono" in page.js(FONT, "#ki") and "Mono" not in page.js(FONT, "#ki .worte")


def test_a_shortened_card_keeps_the_words(page):
    show(page, command="echo x\n" * 900)
    text = page.js("document.getElementById('ki').textContent")
    assert text.startswith(WORDS) and text.endswith("…")
    assert page.js("document.querySelector('#ki .worte').textContent") == WORDS


def test_the_next_card_without_words_has_none_left(page):
    show(page)
    page.karte()
    page.warte(200)
    assert page.js("document.querySelector('#ki .worte')") is None
