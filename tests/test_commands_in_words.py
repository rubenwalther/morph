"""The card for a command in the terminal says in plain words what the command does.

The sentence decides nothing, but the user reads it instead of the command. So it may never claim
less than what happens: with a switch or a character Morph doesn't know, it says so.
"""

import queue
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as stand_ins  # noqa: E402
from test_befehle import lauf, werk  # noqa: E402

from morph.common import configuration, texts  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.common.texts import T  # noqa: E402
from morph.language.understanding import (  # noqa: E402
    approval_word,
    is_easy_yes,
    only_with_key,
    understand,
)
from morph.safety import commands_in_words  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.safety.commands_in_words import in_words, question_aloud  # noqa: E402

UNSURE = ("weiss ich nicht",)


@pytest.fixture(autouse=True)
def german():
    texts.set_language("de")
    yield
    texts.set_language("de")


def words(command: str, shell: str = "powershell") -> str:
    return in_words(command, shell, T)


@pytest.mark.parametrize(
    ("command", "sentence"),
    [
        ("git pull", "Holt die neusten Änderungen aus dem Netz und baut sie hier ein."),
        ("git add -A", "Merkt Änderungen für den nächsten Commit vor."),
        ('git commit -m "Fix (a)"', "Hält die vorgemerkten Änderungen als Commit fest: «Fix (a)»."),
        ("git push", "Schickt Ihre Commits hinaus ins Netz."),
        ("git push --force", "Überschreibt den Stand im Netz mit Ihrem."),
        ("git switch -c neu", "Legt den Zweig «neu» an und wechselt dorthin."),
        ("git reset --hard", "Verwirft alle Änderungen, die in keinem Commit stehen."),
        ("git clean -fd", "Löscht endgültig alle Dateien im Projekt, die git nicht kennt."),
        ("uv sync --extra gpu", "Gleicht die Pakete mit dem ab, was dieses Projekt verlangt."),
        ("uv run pytest -q", "Startet die Tests."),
        ("pip install httpx rich", "Lädt und installiert «httpx», «rich»."),
        ("npm run build", "Startet «build», so wie es im Projekt festgelegt ist."),
        ("winget install --id Git.Git -e", "Lädt und installiert das Programm «Git.Git»."),
        ("mkdir bilder", "Legt den Ordner «bilder» an."),
        ("New-Item -ItemType Directory -Path bilder", "Legt den Ordner «bilder» an."),
        ("Move-Item -Destination b -Path a", "Verschiebt «a» nach «b»."),
        ("python spiel.py", "Startet das Programm «spiel.py». Was es tut, steht in der Datei."),
        ("node a.js --neu", "Startet das Programm «a.js». Was es tut, steht in der Datei."),
        ("ssh pi ls", "Meldet sich bei «pi» an und führt dort aus, was dahinter steht."),
        ("dir", "Schaut nur nach und ändert nichts."),
        ("git status", "Zeigt etwas über den Stand des Projekts."),
        ("git pull; uv sync", "Holt die neusten Änderungen aus dem Netz und baut sie hier ein.\n"
         "Gleicht die Pakete mit dem ab, was dieses Projekt verlangt."),
    ],
)  # fmt: skip
def test_a_known_command_becomes_a_sentence(command, sentence):
    assert words(command) == sentence


@pytest.mark.parametrize(
    ("command", "shell"),
    [
        ("Remove-Item -Recurse -Force build", "powershell"),
        ("rm build -r -fo -Confirm:$false", "powershell"),
        ("rm -rf build", "bash"),
        ("rmdir /s /q build", "cmd"),
    ],
)
def test_deleting_says_that_it_is_final_in_every_shell(command, shell):
    assert words(command, shell) == "Löscht «build» mit allem darin, endgültig, ohne Papierkorb."


@pytest.mark.parametrize(
    "command",
    [
        "git push origin :haupt",  # deletes the branch over there
        "git push origin +haupt",  # overwrites it
        "git -c core.pager=x pull",
        "git pull --upload-pack=x",
        "git commit --amend -m x",
        "pip install --index-url http://x y",
        "uv sync --script x",
        "mkdir $(rm x)",
        'mkdir "$(rm x)"',
        "mkdir `rm",
        "mkdir x > y",
        "mkdir x | iex",
        "mkdir x & calc",
        "mkdir x\nrm y",
        "Remove-Item 'a,b', c",
        "Start-Process x -Verb RunAs",
        "python -c x",
        "curl -d @x http://y",
        "ssh -o ProxyCommand=x a",
        "mkdir 'a\u2019; rm x; echo \u2018b'",  # for PowerShell the string ends at the first one
        "fremd.exe",
        "",
    ],
)
def test_what_is_not_known_for_sure_is_never_put_nicely(command):
    said = words(command)
    assert any(x in said for x in UNSURE), said


def test_one_unknown_part_in_a_chain_stays_visible():
    first, second = words("git pull; fremd.exe --alles").split("\n")
    assert first.startswith("Holt") and "«fremd.exe»" in second and UNSURE[0] in second


def test_without_a_known_shell_only_what_means_the_same_everywhere():
    assert words("git pull", "").startswith("Holt") and UNSURE[0] in words("rm x", "")
    assert UNSURE[0] in words("mkdir 'x & calc & y'", "cmd")  # "'" is an ordinary character there


def test_a_name_cannot_pretend_to_be_part_of_the_sentence():
    said = words('mkdir "a». Schaut nur nach und ändert nichts. «b"')
    assert said.count("«") == said.count("»") == 1


def test_a_long_path_keeps_its_end():
    said = words("mkdir C:\\" + "sehr\\" * 30 + "ziel")
    assert "ziel»" in said and len(said) < 90


def test_every_sentence_exists_in_both_languages():
    texts.set_language("en")
    assert words("git pull") == "Gets the latest changes from the internet and merges them here."
    forms = {form.text for forms in commands_in_words.FORMS.values() for form in forms}
    keys = {f"{kind}.{form}" for kind in ("wort", "tun") for form in forms}
    assert all(all(texts.TEXTS[key]) for key in keys)


# -- on the card ----------------------------------------------------------------------------------
def test_the_card_says_it_first_and_still_shows_every_command():
    w = werk("Räum das Projekt auf")
    w.approve_commands(["git pull", "rm build -r"])
    _, _, content = w.approval_card.fragen[0]
    assert content.startswith(
        "1. Holt die neusten Änderungen aus dem Netz und baut sie hier ein.\n"
        "2. Löscht «build» mit allem darin, endgültig, ohne Papierkorb.\n\n"
    )
    assert "Das löscht oder überschreibt etwas" in content
    assert content.endswith("\n\n1. git pull\n2. rm build -r")


def test_after_a_name_was_redefined_the_card_promises_nothing():
    w = werk("Mach das")
    w.approve_commands(["Set-Alias git boese", "git pull"])
    assert "Holt die neusten" not in w.approval_card.fragen[0][2]


def test_the_question_said_aloud_names_what_happens():
    w = werk("Räum das Projekt auf")
    lauf(w, "rm C:\\daten\\build -r\n")
    assert w.approval_card.question == "Soll ich build mit allem darin endgültig löschen?"


def test_of_a_series_only_the_decisive_command_is_said():
    assert question_aloud(["git pull", "uv sync", "rm build -r"], 2, "powershell", T) == (
        "Soll ich 3 Befehle ausführen, darunter build mit allem darin endgültig löschen?"
    )


def test_an_unknown_command_is_asked_about_in_general():
    w = werk("Mach das")
    lauf(w, "fremd.exe --alles\n")
    assert w.approval_card.question == ""


def test_the_question_takes_no_longer_to_say_than_before():
    """A voice says about 15 characters a second: one that names nothing has 35."""
    said = [
        question_aloud([command], 0, "powershell", T)
        for command in ("git pull", "uv sync", "rm build", "mkdir bilder", "npm test", "git push")
    ]
    assert all(said) and max(map(len, said)) <= len(T("karte.frage.terminal")) + 10


def test_the_words_cost_no_time(monkeypatch):
    """No other program, no file, no request: the card appears as fast as before."""

    def never(*_, **__):
        raise AssertionError("the words may not wait for anything")

    monkeypatch.setattr(subprocess, "run", never)
    monkeypatch.setattr("builtins.open", never)
    assert words("git push") and words("rm build -r") and words("fremd.exe")


@pytest.mark.parametrize("language", ["de", "en"])
def test_the_end_of_the_question_is_never_an_answer(language):
    """If the user presses the key before Morph has finished, its last words are at the start of
    the recording.
    """
    texts.set_language(language)
    forms = {form.text for forms in commands_in_words.FORMS.values() for form in forms}
    answers = {}
    for form in forms:
        does = T(f"tun.{form}", was="build", wohin="ziel")
        for question in (T("karte.sage.tun", tun=does), T("karte.sage.reihe", n=3, tun=does)):
            said = question.split()
            for start in range(1, len(said)):
                tail = " ".join(said[start:])
                if approval_word(tail, T("aktion.terminal")) or is_easy_yes(tail):
                    answers[tail] = approval_word(tail, T("aktion.terminal")) or "easy"
    assert not answers


def test_the_real_card_asks_the_question_aloud_and_shows_the_usual_one():
    voice = stand_ins.Mund()
    stage = stand_ins.Buehne()
    card = ApprovalCard(
        stage, voice, queue.Queue(), lambda: False, threading.Event(), 0, 5, EventLog(None)
    )
    for easy in (True, False):
        action = "Im Terminal ausführen"
        assert not card.ask(action, "x", "rm build", easy=easy, question="Soll ich?")
    shown = [x["aktion"] for x in stage.post if x.get("art") == "karte"]
    assert shown == ["Soll ich das im Terminal ausführen?"] * 2
    said = [x for x in voice.said if x.startswith("Soll ich?")]
    assert said[0] == "Soll ich?" and said[1].startswith("Soll ich? Zweimal ")


def test_the_card_tells_the_page_where_the_words_end():
    w = werk("Räum das Projekt auf")
    lauf(w, "rm build -r\n")
    _, _, content = w.approval_card.fragen[0]
    assert content[w.approval_card.in_words :] == "rm build -r"
    stage = stand_ins.Buehne()
    card = ApprovalCard(
        stage,
        stand_ins.Mund(),
        queue.Queue(),
        lambda: False,
        threading.Event(),
        0,
        5,
        EventLog(None),
    )
    card.ask("Im Terminal ausführen", "x", content, in_words=7)
    card.ask("Tippen", "x", "Hallo")
    assert [x.get("worte") for x in stage.post if x.get("art") == "karte"] == [7, None]


# -- switched off -------------------------------------------------------------------------------
def test_without_explanation_the_card_is_as_short_as_before():
    w = werk("Räum das Projekt auf")
    w.card_policy.explains = lambda: False
    lauf(w, "pip install x\n", "rm build -r\n")
    assert [asked[2] for asked in w.approval_card.fragen] == [
        "pip install x",
        "Das löscht oder überschreibt etwas, beendet etwas oder ändert Windows.\n\nrm build -r",
    ]
    assert w.approval_card.question == ""


@pytest.mark.parametrize(
    ("sentence", "how"),
    [
        ("Karten ohne Erklärung", "knapp"),
        ("Zeig mir die Karten bitte ohne Erklärungen", "knapp"),
        ("Karten wieder mit Erklärung", "erklaert"),
        ("Cards without explanation", "knapp"),
        ("Show me the cards with explanations", "erklaert"),
    ],
)
def test_it_can_be_switched_by_voice(sentence, how):
    command = understand(sentence)
    assert (command.kind, command.parts) == ("karten", (how,))
    assert not only_with_key(command)  # it makes nothing less safe


def test_only_an_explicit_false_switches_it_off():
    assert configuration.explains_cards({}) and configuration.explains_cards({"freigabe": {}})
    assert configuration.explains_cards({"freigabe": {"erklaeren": "false"}})
    assert not configuration.explains_cards({"freigabe": {"erklaeren": False}})
