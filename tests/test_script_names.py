"""Every message of the stage to the main program carries the name of the script it comes from. A
script without a name of its own is called like the page, and with Qt that is one address of 1.7
million characters. Measured on Windows: 3.2 MB for every flight of the figure, never given back."""

import re

import pytest

from morph.addon_host import addons
from morph.overlay import stage

SCRIPT = re.compile(r"<script[^>]*>(.*?)</script>", re.S)
NAME = re.compile(r"\n//# sourceURL=(\S+)\s*$")


def test_every_script_of_the_stage_has_a_short_name_of_its_own():
    scripts = SCRIPT.findall(stage.page())
    names = [NAME.search(script) for script in scripts]
    assert len(scripts) >= 4 and all(names)
    assert len({name[1] for name in names}) == len(scripts)
    assert all(len(name[1]) < 40 for name in names)


def test_nothing_else_of_the_page_changes():
    html = "<p>a</p><script>one()</script><b>b</b><script type=module>two()</script>end"
    named = stage.with_script_names(html)
    assert re.sub(r"\n//# sourceURL=\S+\n", "", named) == html
    assert stage.with_script_names("<p>no script</p>") == "<p>no script</p>"


def test_a_script_that_ends_with_a_comment_keeps_its_name():
    named = stage.with_script_names("<script>one() // done</script>")
    assert named == "<script>one() // done\n//# sourceURL=stage-1.js\n</script>"


@pytest.mark.parametrize("load", [addons.host_page])
def test_pages_without_names_are_small(load):
    """The host of the add-ons has none: what its messages carry is only as large as the page."""
    assert len(load()) < 60_000
