"""Mehrere Hundert Alltagssätze, deutsch und englisch, mit Füllwörtern und Hörfehlern: Jeder landet dort, wo man es erwartet."""
from pathlib import Path

import pytest

from dirigent.fuehrung import fuehrwort
from dirigent.weiche import verstehe, will_dranbleiben

PROGRAMME = {"spotify", "chrome", "paint", "word", "excel", "rechner", "editor", "vs code", "outlook"}
SAETZE = [z.rstrip("\n").split("\t") for z in (Path(__file__).parent / "saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]


@pytest.mark.parametrize("satz, art, teil", SAETZE, ids=[z[0][:60] for z in SAETZE])
def test_satz(satz, art, teil):
    if art == "dranbleiben":
        assert str(will_dranbleiben(satz)) == teil
        return
    if art == "fuehrwort":
        assert (fuehrwort(satz) or "keines") == teil
        return
    b = verstehe(satz, PROGRAMME.__contains__, ["morph", "dirigent"])
    assert b.art == art and (teil == "-" or (b.teile[0] if b.teile else "") == teil), b
