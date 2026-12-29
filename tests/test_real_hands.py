"""The real hands (core/real_hands.py): the tools get what Windows offers, but no own window."""

from types import SimpleNamespace

import pytest

from morph.common import configuration
from morph.core.real_hands import RealHands
from morph.desktop import clipboard, images, uia, uia_scroll, uia_text, windows

HAND = (
    "cursor release wait_until_key_is_up taken_over remember_mouse moved_ago used_ago acted_ago "
    "move click drag scroll type_text press hold"
).split()
RULES = configuration.read_rules(configuration.ROOT / "regeln.toml")


class Config(dict):
    rules = RULES

    def __init__(self):
        super().__init__(tasten={"stopp": "pause"})


@pytest.fixture
def hands():
    hand = SimpleNamespace(**{name: object() for name in HAND})
    apps = SimpleNamespace(launch=object(), installed_target=object(), find=object())
    real = RealHands(hand, apps, Config(), lambda: {4711})
    real.given = hand, apps
    return real


def test_each_name_leads_to_exactly_this_function_of_windows(hands):
    wanted = {
        uia: (
            "target_at target_in_focus front_target elements selected_text search field_text "
            "survey button_at wake field_trace drafts page_at front_page has_draft near_field "
            "inner_focus front_address read_start_menu open_chat texts terminal typed_file_name "
            "writing_spot"
        ),
        windows: "front_scale close_menu text_cursor monitors hidden_windows",
        uia_text: "select_text",
    }
    for module, names in wanted.items():
        for name in names.split():
            assert getattr(hands, name) is getattr(module, name), name
    others = {
        "window_text": uia_text.read_window,
        "scroll_view": uia_scroll.ScrollView,
        "full_address": uia_text.address,
        "whole_field": uia_text.read_field,
        "select_in_field": uia_text.select_in_field,
        "render_image": images.render,
        "put_image_on_clipboard": images.put_on_clipboard,
        "read_clipboard": clipboard.read,
        "set_clipboard": clipboard.set_text,
        "clear_clipboard": clipboard.clear,
        "clipboard_number": clipboard.sequence_number,
        "set_rich_clipboard": clipboard.set_rich_text,
    }
    for name, function in others.items():
        assert getattr(hands, name) is function, name


def test_mouse_keyboard_and_programs_come_from_the_main_program(hands):
    hand, apps = hands.given
    for name in HAND:
        ours = "key" if name == "press" else name
        assert getattr(hands, ours) is getattr(hand, name), name
    assert hands.launch is apps.launch
    assert (hands.installed_target, hands.find_target) == (apps.installed_target, apps.find)


def window(hwnd, title, process):
    return windows.Window(hwnd, title, process, 0, 0, 800, 600, False)


def test_its_own_windows_are_never_listed_and_blocked_ones_never_found(hands, monkeypatch):
    asked = []
    shown = [
        window(1, "Report - Word", "winword.exe"),
        window(2, "Morph", "python.exe"),
        window(3, f"{RULES.gesperrte_titel[0]} - Vault", "vault.exe"),
    ]
    monkeypatch.setattr(windows, "all_windows", lambda without: asked.append(without) or shown)
    monkeypatch.setattr(uia, "OWN_HWNDS", {2})
    monkeypatch.setattr(uia, "APP_PIDS", {88})
    assert [found.hwnd for found in hands.all_windows()] == [1, 3] and asked == [{4711, 88}]
    assert hands.find_window("word").hwnd == 1 and hands.find_window("WINWORD").hwnd == 1
    assert hands.find_window("vault") is None and hands.find_window("morph") is None


@pytest.mark.parametrize(
    ("title", "process", "pid", "is_minimised", "size", "is_listed", "is_foremost"),
    [
        ("Report - Word", "winword.exe", 5, False, (800, 600), True, True),
        ("Program Manager", "explorer.exe", 5, False, (800, 600), False, False),
        ("", "winword.exe", 5, False, (800, 600), False, False),
        ("Report - Word", "winword.exe", 5, True, (800, 600), False, False),
        ("Report - Word", "winword.exe", 5, False, (40, 600), False, False),
        ("Report - Word", "winword.exe", 5, False, (800, 30), False, False),
        ("Morph", "python.exe", 4711, False, (800, 600), False, False),  # itself
        ("Morph", "python.exe", 88, False, (800, 600), False, True),  # its app
        ("BLOCKED", "vault.exe", 5, False, (800, 600), False, True),
    ],
)
def test_where_one_works_and_what_lies_in_front(
    hands, monkeypatch, title, process, pid, is_minimised, size, is_listed, is_foremost
):
    title = title.replace("BLOCKED", RULES.gesperrte_titel[0])
    user32 = SimpleNamespace(GetForegroundWindow=lambda: 7, IsIconic=lambda hwnd: is_minimised)
    frame = SimpleNamespace(left=10, top=20, right=10 + size[0], bottom=20 + size[1])
    for name, value in {
        "user32": user32,
        "title_of": lambda hwnd: title,
        "process_of": lambda hwnd: process,
        "visible_frame": lambda hwnd: frame,
    }.items():
        # user32 only exists on Windows
        monkeypatch.setattr(windows, name, value, raising=False)
    monkeypatch.setattr(uia, "pid_of", lambda hwnd: pid)
    monkeypatch.setattr(uia, "OWN_PIDS", {4711})
    monkeypatch.setattr(uia, "APP_PIDS", {88})
    monkeypatch.setattr(uia, "OWN_HWNDS", set())
    expected = (7, 10, 20, 10 + size[0], 20 + size[1])
    assert hands.working_window() == (expected if is_listed else None)
    assert hands.foremost() == (expected if is_foremost else None)


def test_nothing_in_front_is_no_window(hands, monkeypatch):
    user32 = SimpleNamespace(GetForegroundWindow=lambda: 0)
    monkeypatch.setattr(windows, "user32", user32, raising=False)
    monkeypatch.setattr(uia, "pid_of", lambda hwnd: 0)
    assert hands.working_window() is None and hands.foremost() is None


def test_a_page_opens_in_the_browser_of_that_window(hands, monkeypatch):
    started = []
    monkeypatch.setattr("subprocess.Popen", lambda command, **how: started.append(command))
    monkeypatch.setattr(windows, "program_path", lambda hwnd: "C:\\Browser\\chrome.exe")
    chrome = window(1, "News", "chrome.exe")
    assert hands.open_in_browser(chrome, "https://example.org", True)
    assert hands.open_in_browser(chrome, "https://example.org", False)
    assert started == [
        ["C:\\Browser\\chrome.exe", "--new-window", "https://example.org"],
        ["C:\\Browser\\chrome.exe", "https://example.org"],
    ]
    monkeypatch.setattr(windows, "program_path", lambda hwnd: "")
    assert not hands.open_in_browser(chrome, "https://example.org", True) and len(started) == 2


def test_a_window_that_does_not_move_is_an_error(hands, monkeypatch):
    word = window(1, "Report", "winword.exe")
    for name in ("place_window", "move_to_monitor"):
        monkeypatch.setattr(windows, name, lambda *_: False)
    with pytest.raises(OSError):
        hands.place_window(word, "links")
    with pytest.raises(OSError):
        hands.move_to_screen(word, (0, 0, 10, 10))
