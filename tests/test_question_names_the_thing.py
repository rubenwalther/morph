"""The question said aloud names what it is about: "Shall I open the page lichess.org", not "Shall I
open this page". Whoever listens instead of reading then knows what to say yes to.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as stand_ins  # noqa: E402
from test_befehle import TERM, werk  # noqa: E402

from morph.common import texts  # noqa: E402
from morph.common.texts import T  # noqa: E402
from morph.language.understanding import approval_word, is_easy_yes  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402

NAMED = ("oeffnet", "seite", "tasten", "terminal_tasten", "neuer_tab", "tab_zu", "abbruch")


@pytest.fixture(autouse=True)
def german():
    texts.set_language("de")
    yield
    texts.set_language("de")


def question_after(call, front=TERM) -> str:
    tools = werk("Mach das")
    tools.hands.fokus = tools.hands.vorn = front
    tools.run_round([call])
    assert len(tools.approval_card.fragen) == 1
    return tools.approval_card.question


def test_a_page_is_named_by_its_site():
    call = stand_ins.ruf("webseite", url="https://lichess.org/analysis?fen=8&x=" + "a" * 90)
    # names are said without signs (recipient.spoken_name): a dot would end the sentence
    assert question_after(call) == "Soll ich die Seite lichess org öffnen?"


def test_a_program_is_named():
    call = stand_ins.ruf("oeffne", name="Windows PowerShell")
    assert question_after(call) == "Soll ich Windows PowerShell öffnen?"


@pytest.mark.parametrize(
    ("keys", "question"),
    [
        ("ctrl+shift+t", "Soll ich im Terminal einen neuen Tab öffnen?"),
        ("ctrl+shift+w", "Soll ich diesen Tab im Terminal schliessen?"),
        ("ctrl+c", "Soll ich beenden, was im Terminal gerade läuft?"),
        ("ctrl+alt+b", "Soll ich im Terminal Strg Alt B drücken?"),
    ],
)
def test_a_shortcut_in_the_terminal_says_what_it_does(keys, question):
    assert question_after(stand_ins.ruf("key", True, text=keys)) == question


def test_another_terminal_may_use_the_same_keys_for_something_else():
    front = Target("mintty.exe", "bash", "bash", "text")
    asked = question_after(stand_ins.ruf("key", True, text="ctrl+shift+t"), front)
    assert asked == "Soll ich im Terminal Strg Umschalt T drücken?"


def test_any_other_key_is_named_too():
    front = Target("notepad.exe", "Notiz", "Text", "document")
    asked = question_after(stand_ins.ruf("key", True, text="super+r"), front)
    assert asked == "Soll ich Windows R drücken?"


@pytest.mark.parametrize("language", ["de", "en"])
def test_the_end_of_the_question_is_never_an_answer(language):
    """If the user presses the key before Morph has finished, its last words are at the start of
    the recording.
    """
    texts.set_language(language)
    for kind in NAMED:
        said = T("karte.sage.tun", tun=T(f"tun.{kind}", was="Brave")).split()
        for start in range(1, len(said)):
            tail = " ".join(said[start:])
            assert not approval_word(tail, T("aktion.terminal")) and not is_easy_yes(tail), tail
