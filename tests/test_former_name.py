"""Up to 0.9.2 the package was called dirigent: what still uses the name, and what knows both."""

import json
import subprocess
import sys

import pytest

from morph.addon_host import addons
from morph.chats import bridge_registration
from morph.common import configuration
from morph.common.configuration import OWN_PROGRAMS
from morph.safety.gatekeeper import FORBIDDEN, Target, check, is_morphs_folder

RULES = configuration.read_rules(configuration.ROOT / "regeln.toml")


def run(*arguments):
    return subprocess.run(
        [sys.executable, "-m", *arguments],
        cwd=configuration.ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


def test_the_former_command_does_the_same():
    old, new = run("dirigent", "--help"), run("morph", "--help")
    assert old.returncode == new.returncode == 0
    assert old.stdout == new.stdout and "morph" in new.stdout


@pytest.mark.parametrize("program", OWN_PROGRAMS)
@pytest.mark.parametrize("action", ["left_click", "type", "key"])
def test_no_action_reaches_one_of_its_own_programs(program, action):
    assert check(action, {"text": "a"}, Target(program, "any title"), RULES).kind == FORBIDDEN
    assert program in configuration.minimum_rules()["gesperrte_prozesse"]


@pytest.mark.parametrize("folder", ["morph", "dirigent"])
def test_both_folders_count_as_its_own(folder):
    """What lands there could change what it may do: then a card asks."""
    onto = Target("explorer.exe", "Downloads", element=folder, role="listitem")
    assert is_morphs_folder({"ablage": onto}, Target("explorer.exe", "Desktop"))
    assert is_morphs_folder({}, Target("explorer.exe", folder))
    assert not is_morphs_folder({}, Target("explorer.exe", "Pictures"))


def test_a_connected_chat_is_recognised_under_both_names():
    for name in ("dirigent", "morph"):
        assert bridge_registration._is_ours({"args": ["-I", "-m", name, "bruecke", "x.json"]})
    assert not bridge_registration._is_ours({"args": ["-m", "other", "bruecke"]})


def addon(folder, name, content="own"):
    (folder / name).mkdir(parents=True)
    (folder / name / "addon.json").write_text(content, encoding="utf-8")


def test_own_addons_come_along_once_and_nothing_is_overwritten(tmp_path):
    former, new, data = tmp_path / "dirigent" / "addons", tmp_path / "morph", tmp_path / "data"
    data.mkdir()
    addon(former, "my-clock")
    addon(former, "fokus", "older")
    addon(former, "reflex-gelernt")  # replaced by another one long ago
    (former / "no-addon").mkdir()
    addon(new, "fokus", "newer")
    assert addons.bring_own_along(former, new, data) == ["my-clock"]
    assert (new / "my-clock" / "addon.json").read_text(encoding="utf-8") == "own"
    assert (new / "fokus" / "addon.json").read_text(encoding="utf-8") == "newer"
    assert (former / "my-clock").is_dir() and not (new / "reflex-gelernt").exists()
    (new / "my-clock" / "addon.json").unlink()
    (new / "my-clock").rmdir()
    assert addons.bring_own_along(former, new, data) == []  # deleted there: it does not come back
    assert json.loads((data / "addons_umzug.json").read_text(encoding="utf-8")) == ["my-clock"]


def test_a_fresh_installation_has_nothing_to_bring(tmp_path):
    assert addons.bring_own_along(tmp_path / "dirigent" / "addons", tmp_path, tmp_path) == []
    assert not (tmp_path / "addons_umzug.json").exists()
