"""Typing into the Editor of Windows 11.

It asks for the character of a key without a key (VK_PACKET) only when it gets round to it, and then
Windows names the newest one. On 2026-12-28 "Noch einmal kontrollieren" became
"Nlllllllllllllllllllieren" in the user's own text.
"""

from types import SimpleNamespace

import pytest
from tastatur import Tastatur

from morph.desktop import windows

SENTENCES = [
    "Noch einmal kontrollieren",
    "Grüsse für Müller, 5 % (à la Zoë)",
    "a\tb\nc",
    "Reis für zwei @ 3^2 ~n",
]
NOT_ON_THE_KEYBOARD = ["Straße", "„Hallo“, sagte sie – und ging", "Ёжик 😀"]
GETS_ROUND_TO_IT_S = 0.02


class Notepad(Tastatur):
    """user32 with the Editor in front; it is busy until somebody gives it time."""

    def __init__(self):
        self.text, self.waiting = "", []

    def klasse(self, hwnd):
        return "Notepad" if hwnd == 88 else ""

    def GetForegroundWindow(self):  # noqa: N802  as in user32
        return 88

    def zeichen_an(self, hwnd, character):
        self.text += character

    def taste_an(self, hwnd, key):
        if not key.dwFlags & 4:
            super().taste_an(hwnd, key)
        elif not key.dwFlags & 2:
            self.text += chr(key.wScan)  # an emoji comes in two halves

    def SendInput(self, count, inputs, size):  # noqa: N802
        for one in inputs:
            key = one.u.ki
            self.waiting.append(SimpleNamespace(wVk=key.wVk, wScan=key.wScan, dwFlags=key.dwFlags))
        return count

    def sleep(self, seconds):
        if seconds >= GETS_ROUND_TO_IT_S:
            self.get_round_to_it()

    def get_round_to_it(self):
        packets = [key for key in self.waiting if key.dwFlags & 4 and not key.dwFlags & 2]
        for key in self.waiting:
            # the first one was read at once, all the others too late
            if key in packets[1:]:
                key.wScan = packets[-1].wScan
            self.taste_an(88, key)
        self.waiting = []


@pytest.fixture
def notepad(monkeypatch):
    world = Notepad()
    monkeypatch.setattr(windows, "user32", world, raising=False)
    monkeypatch.setattr(windows.time, "sleep", world.sleep)
    return world


def type_into(world, text, check_stop=lambda: None):
    windows.Hand("rshift", "pause", talk_key=lambda: False).type_text(text, check_stop)
    world.get_round_to_it()
    return world.text.encode("utf-16", "surrogatepass").decode("utf-16")


@pytest.mark.parametrize("sentence", SENTENCES + NOT_ON_THE_KEYBOARD)
def test_every_character_arrives_as_it_is(notepad, sentence):
    assert type_into(notepad, sentence) == sentence
    assert not notepad._gehalten and not notepad._tot


def test_with_caps_lock_on_too(notepad):
    notepad.fest = True
    assert type_into(notepad, SENTENCES[0]) == SENTENCES[0]


def test_a_stop_in_between_leaves_no_key_down(notepad):
    looks = []

    def stop():
        looks.append(1)
        if len(looks) > 2:
            raise RuntimeError("stop")

    with pytest.raises(RuntimeError):
        type_into(notepad, "ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 3, stop)
    notepad.get_round_to_it()
    assert 0 < len(notepad.text) < 60 and not notepad._gehalten
