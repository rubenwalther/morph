"""Defects that only showed up in the first full test runs on a real Windows PC."""

import ctypes
from types import SimpleNamespace

import pytest
from platform_support import set_home
from test_papierkorb import raum  # noqa: F401

from morph.safety import routine_permission
from morph.desktop import uia_scroll, windows

CLOCK_STEP_S = 0.015625  # how far time.monotonic() advances at once on Windows with Python 3.12


@pytest.mark.parametrize("name, character", [("slash", "/"), ("question", "?"), ("ü", "ü")])
def test_a_symbol_is_passed_to_windows_as_a_character(monkeypatch, name, character):
    """Windows was given a number instead, so every shortcut such as Ctrl+/ failed."""
    asked = []

    def key_for(symbol):
        asked.append(symbol)
        return 0x0137  # Shift and the key 7

    class User32:
        VkKeyScanW = staticmethod(
            ctypes.CFUNCTYPE(ctypes.c_short, ctypes.c_wchar)(key_for)
        )

    monkeypatch.setattr(windows, "ON_WINDOWS", True)
    monkeypatch.setattr(windows, "user32", User32, raising=False)

    assert windows.parse_keys(f"ctrl+{name}") == [[17, 16, 0x37]]
    assert asked == [character]


def test_an_emoji_is_no_key(monkeypatch):
    monkeypatch.setattr(windows, "ON_WINDOWS", True)

    with pytest.raises(windows.UnusableKeyError):
        windows.parse_keys("ctrl+\U0001f600")


def test_scrolling_stays_smooth_with_the_coarse_windows_clock(monkeypatch):
    """With the coarse clock the page jumped in five steps instead of gliding."""
    fine_clock = uia_scroll.time.monotonic
    monkeypatch.setattr(
        uia_scroll.time, "monotonic", lambda: fine_clock() // CLOCK_STEP_S * CLOCK_STEP_S
    )
    positions = []
    page = SimpleNamespace(
        position=lambda: positions[-1] if positions else 0.0,
        _hidden_part=lambda: (600.0, 3000.0),
        pattern=SimpleNamespace(SetScrollPercent=lambda _across, down: positions.append(down)),
    )

    uia_scroll.Scroller.glide_to(page, 80.0)

    pauses = len(positions) - 1
    assert positions[-1] == 80.0
    assert len(set(positions)) > 0.9 * pauses  # nearly every pause moves the page on


@pytest.mark.parametrize("reason", ["open", "zu_gross"])
def test_a_failed_deletion_is_reported_as_a_deletion(raum, reason):  # noqa: F811
    """He was asked to delete, and answered that he had not moved anything."""
    raum.fuelle("a.txt")
    getattr(raum.platte, reason).add("a.txt")
    files = raum.neu()

    files.run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}])

    assert files.closing_sentence().startswith("Gelöscht habe ich nichts.")


def test_a_failed_move_is_still_reported_as_a_move(raum):  # noqa: F811
    raum.fuelle("a.txt")
    raum.platte.open.add("a.txt")
    files = raum.neu()

    files.run("Downloads", [{"ordner": "Neu", "was": ["a.txt"]}])

    assert files.closing_sentence().startswith("Bewegt habe ich nichts.")


def test_a_folder_keeps_its_spelling_in_what_the_user_hears(tmp_path, monkeypatch):
    """Windows compares paths in lower case, and that version was read out to the user."""
    set_home(monkeypatch, tmp_path)
    (tmp_path / "Downloads" / "Export").mkdir(parents=True)
    monkeypatch.setattr(routine_permission.os.path, "normcase", str.lower)

    rule = routine_permission.rule_from({"art": "loeschen", "ziel": "Downloads/Export", "mal": 3})

    assert rule.shown == "Downloads / Export"
    assert rule.target == str(tmp_path / "Downloads" / "Export").lower()


@pytest.fixture
def same_creation_time(raum):  # noqa: F811
    """Windows gives a new file the creation time of the one that just had its name."""
    original = raum.platte.identity

    def identify(path):
        found = original(path)
        return [found[0], 1_700_000_000, *found[2:]] if found else found

    raum.platte.identity = identify
    raum.fuelle("Report.pdf")
    raum.neu().run("Downloads", [{"ordner": "PDF", "was": ["Report.pdf"]}])
    return raum


def test_undo_leaves_a_new_file_with_the_same_name_alone(same_creation_time):
    downloads = same_creation_time.folder
    placed = downloads / "PDF" / "Report.pdf"
    placed.rename(same_creation_time.platte.heim / "Documents" / "Report.pdf")
    placed.write_text("something new")

    same_creation_time.neu().run(zurueck=True)

    assert placed.read_text() == "something new"
    assert not (downloads / "Report.pdf").exists()


def test_undo_still_brings_back_a_document_that_word_replaced(same_creation_time):
    downloads = same_creation_time.folder
    placed = downloads / "PDF" / "Report.pdf"
    replacement = downloads / "PDF" / "~WRD0001.tmp"
    replacement.write_text("edited")
    replacement.replace(placed)

    same_creation_time.neu().run(zurueck=True)

    assert (downloads / "Report.pdf").read_text() == "edited"
