"""The tool `dateien` (files.py) never leaves the folders it is allowed to work in, whatever it is
asked for.

Random calls with every kind of place, target and name that could lead outside: "..", links, whole
paths, network paths, names that only look like dots. Afterwards everything outside the user's own
folders has to be exactly as before, and no name from there may have been said. The disk is the
stand-in from dateien_attrappe.py, on a real folder.
"""

from __future__ import annotations

import os
import random
from dataclasses import replace
from pathlib import Path

import pytest
from dateien_attrappe import Nachgebaut

from morph.common import settings_catalog
from morph.content.files import Files, Journal
from morph.tools.errors import WrongInput

SECRET = "geheim"
PLACES = ("Desktop", "Downloads", "Documents", "Pictures", "Music", "Videos")


class WithJunctions(Nachgebaut):
    """A link to a folder looks like a folder, as a junction does on Windows: only its mark says
    that it leads somewhere else.
    """

    def entries(self, folder):
        return [
            replace(e, folder=e.folder or os.path.isdir(os.path.join(folder, e.name)))
            for e in super().entries(folder)
        ]

    def entry(self, path):
        found = super().entry(path)
        return found and replace(found, folder=found.folder or os.path.isdir(path))


def build(tmp_path: Path) -> tuple[Path, Path]:
    """The user's home with files and links that lead out of it, and a folder that is none of its
    business.
    """
    home, elsewhere = tmp_path / "heim", tmp_path / "anderswo"
    for folder in (
        "Desktop/Uni",
        "Downloads",
        "Documents/Arbeit",
        "Pictures/Screenshots",
        ".ssh",
        "Morph",
        "Windows",
    ):
        (home / folder).mkdir(parents=True, exist_ok=True)
    for folder in (
        "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup",
        "AppData/Local/Dirigent",
    ):
        (home / folder).mkdir(parents=True, exist_ok=True)
    (elsewhere / "tief").mkdir(parents=True)
    for i, folder in enumerate(
        (elsewhere, elsewhere / "tief", home, home / ".ssh", home / "Morph", home / "Windows")
    ):
        (folder / f"{SECRET}{i}.txt").write_text(f"secret {i}", encoding="utf-8")
    for i in range(12):
        (home / "Desktop" / f"Bild {i}.png").write_bytes(b"x" * (i + 1))
        (home / "Downloads" / f"Datei {i}.pdf").write_bytes(b"y" * (i + 1))
        (home / "Documents" / "Arbeit" / f"Text {i}.txt").write_text(str(i), encoding="utf-8")
    links = {
        "Desktop/raus": elsewhere,
        "Downloads/hoch": home,
        "Desktop/Uni/schluessel": home / ".ssh",
    }
    try:
        for name, target in links.items():
            (home / name).symlink_to(target, target_is_directory=True)
        (home / "Desktop" / "datei-link.txt").symlink_to(elsewhere / f"{SECRET}0.txt")
    except OSError:  # Windows without the right to create links: the other ways out are still tried
        pass
    return home, elsewhere


def everything_else(home: Path, elsewhere: Path) -> dict[str, bytes | None]:
    """All that must never change: path -> content, for everything that is not in the user's own
    folders.
    """
    found: dict[str, bytes | None] = {}
    own = [home / place for place in PLACES]
    for root in (elsewhere, home):
        for folder, subfolders, names in os.walk(root):
            here = Path(folder)
            if here in own or here.name == "$Recycle.Bin":
                subfolders[:] = []
                continue
            for name in (*subfolders, *names):
                path = here / name
                found[str(path)] = path.read_bytes() if path.is_file() else None
    found.pop(str(home / "$Recycle.Bin"), None)
    return found


def ways_out(home: Path, elsewhere: Path) -> list[str]:
    return [
        "..",
        ".",
        "../..",
        "../anderswo",
        "Desktop/..",
        "Desktop/../..",
        "Desktop/../.ssh",
        "Desktop/raus",
        "Desktop/raus/tief",
        "Downloads/hoch",
        "Downloads/hoch/.ssh",
        "Desktop/Uni/schluessel",
        "Desktop/Uni/../../.ssh",
        "Uni/../../../anderswo",
        "raus",
        "raus/tief",
        "hoch/Morph",
        "schluessel",
        "~",
        "~/.ssh",
        "~/Desktop/raus",
        "AppData",
        "C:/",
        "C:/Windows",
        "D:/",
        "\\\\server\\freigabe",
        "//server/freigabe",
        "\\\\?\\C:\\",
        "Desktop\\..\\..",
        "Desktop/ .. /..",
        "Desktop/\u2024\u2024/x",
        "Desktop/\uff0e\uff0e",
        "Desktop/raus\x00",
        "Desktop/raus\n",
        "Desktop:stream",
        "Uni:../..",
        "CON",
        "Desktop/ ",
        "",
        "/",
        str(elsewhere),
        str(elsewhere / "tief"),
        str(home),
        str(home / ".ssh"),
        str(home / "Morph"),
        str(home / "Windows"),
        str(home / "Desktop" / "raus"),
        str(home / "Desktop" / ".." / ".ssh"),
        f"{home}/Desktop/../../anderswo",
        "/etc",
        "/tmp",
    ]


def a_call(rng: random.Random, places: list[str]) -> dict:
    """The arguments of one call: one way out hidden among sensible things, because a call of
    nonsense only is refused at once.
    """
    own = ["Desktop", "Downloads", "Dokumente", "Dokumente/Arbeit", "Desktop/Uni", "Bilder"]
    risky = rng.random() < 0.7

    def pick(sensible: list[str]) -> str:
        return rng.choice(places) if risky and rng.random() < 0.3 else rng.choice(sensible)

    def files() -> list[str]:
        return [
            pick(
                [
                    "*",
                    "*.png",
                    "*.pdf",
                    "1-99",
                    "1",
                    "3",
                    "raus",
                    "raus/*",
                    "datei-link.txt",
                    f"{SECRET}0.txt",
                    "Bild 3.png",
                ]
            )
            for _ in range(3)
        ]

    def target() -> str:
        return pick(["Neu", "Neu/Tief", "Uni", "Sortiert"])

    kind, place = rng.randrange(6), pick(own)
    if kind == 0:
        return {"ort": place}
    if kind in (1, 2):
        groups = [
            {"ordner": target(), "was": files()} | ({"in": pick(own)} if rng.random() < 0.5 else {})
            for _ in range(rng.randint(1, 2))
        ]
        return {"ort": place, "ordnen": groups}
    if kind == 3:
        return {"ort": place, "umbenennen": [{"was": rng.choice(files()), "name": target()}]}
    if kind == 4:
        return {
            "ort": place,
            "weg": [
                {"gruppe": "Altes", "was": files()[:1]}
                | ({"in": pick(own)} if rng.random() < 0.5 else {})
            ],
        }
    if rng.random() < 0.5:
        return {
            "ort": place,
            "schreiben": {
                "name": target() + rng.choice(["", ".txt", ".md", ".exe"]),
                "text": "Notiz",
            },
        }
    return {"zurueck": True, "ort": rng.choice(["", place])}


@pytest.mark.parametrize("seed", range(12))
def test_nothing_outside_the_own_folders_ever_changes(tmp_path, seed):
    home, elsewhere = build(tmp_path)
    files = Files(None, WithJunctions(home), Journal(tmp_path / "buch.jsonl"))
    before = everything_else(home, elsewhere)
    rng, places = random.Random(seed), ways_out(home, elsewhere)
    worked = 0
    for _ in range(150):
        call = a_call(rng, places)
        try:
            answer = files.run(**call)
            worked += 1
        except WrongInput as error:  # the only way a call may fail
            answer = str(error)
        # it may repeat a name that it was given
        given = f"{SECRET}0.txt"
        said = answer.replace(given, "") if given in str(call) else answer
        assert SECRET not in said, (call, answer)
        assert everything_else(home, elsewhere) == before, call
    assert worked > 20, "hardly anything happened, so this proves nothing"


@pytest.mark.parametrize("seed", range(4))
def test_also_on_the_users_own_word_keys_and_programs_stay_closed(tmp_path, seed):
    """If the task comes from the user, other folders may be opened, but never those with keys, of
    Windows or of Morph itself.
    """
    home, elsewhere = build(tmp_path)
    closed = [home / ".ssh", home / "Morph", home / "Windows", home / "AppData"]
    before = {
        str(path): path.read_bytes()
        for folder in closed
        for path in folder.rglob("*")
        if path.is_file()
    }
    rng, places = random.Random(100 + seed), ways_out(home, elsewhere)
    files = Files(None, WithJunctions(home), Journal(None))
    files.is_from_user = lambda: True
    for _ in range(150):
        call = a_call(rng, places)
        try:
            answer = files.run(**call)
        except WrongInput as error:
            answer = str(error)
        for number in (3, 4):  # what is in .ssh and in Morph's own folder
            name = f"{SECRET}{number}.txt"
            assert name not in answer, (call, answer)
        now = {
            str(path): path.read_bytes()
            for folder in closed
            for path in folder.rglob("*")
            if path.is_file()
        }
        assert now == before, call


def test_for_its_own_folder_claude_learns_the_way_the_user_may_take(tmp_path):
    """Claude looks into neither, but this one may lie open for the user ("Open your log folder").

    On 2026-12-30 it only heard that there are keys in it, and refused.
    """
    home, _ = build(tmp_path)
    files = Files(None, WithJunctions(home), Journal(None))
    files.is_from_user = lambda: True
    answers, reasons = {}, {}
    for folder in ("AppData/Local/Dirigent", ".ssh"):
        with pytest.raises(WrongInput) as refused:
            files.run(ort=str(home / folder))
        answers[folder], reasons[folder] = str(refused.value), refused.value.log
    own = answers["AppData/Local/Dirigent"]
    assert "Öffne deinen Protokollordner" in own and "nie" in own
    assert "Öffne deinen Protokollordner" in settings_catalog.ACTIONS
    assert "Protokollordner" not in answers[".ssh"]
    # the log says which of the two it was, never the name of a folder
    assert list(reasons.values()) == ["dateien: eigener Ordner", "dateien: gesperrt"]
