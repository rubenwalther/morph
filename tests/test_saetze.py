"""Mehrere Hundert Alltagssätze, deutsch und englisch, mit Füllwörtern und Hörfehlern: Jeder landet dort, wo man es erwartet."""
from pathlib import Path

import pytest

from morph.overlay.guide import guide_word
from morph.language.understanding import understand, wants_to_keep_going

PROGRAMME = {"spotify", "chrome", "paint", "word", "excel", "rechner", "editor", "vs code", "outlook"}
SAETZE = [z.rstrip("\n").split("\t") for z in (Path(__file__).parent / "saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]


@pytest.mark.parametrize("satz, art, teil", SAETZE, ids=[z[0][:60] for z in SAETZE])
def test_satz(satz, art, teil):
    if art == "dranbleiben":
        assert str(wants_to_keep_going(satz)) == teil
        return
    if art == "fuehrwort":
        assert (guide_word(satz) or "keines") == teil
        return
    b = understand(satz, PROGRAMME.__contains__, ["morph", "dirigent"])
    assert b.kind == art and (teil == "-" or (b.parts[0] if b.parts else "") == teil), b
