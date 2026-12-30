"""A new sentence never leaves an empty dark box beside the figure, not even for a few pictures.

Found on 2026-12-29 by filming the stage on a real graphics chip: with every new sentence the old
words were gone at once, and the first new one could only be seen 120 ms later.
"""

import json

import pytest
from buehne_im_browser import ImBrowser
from test_bedienung_seite import browser  # noqa: F401

WATCH = """() => {
  window.PICTURES = [];
  const bubble = document.getElementById('blase'), since = performance.now();
  const look = () => {
    const words = [...bubble.querySelectorAll('span')].map(word => +getComputedStyle(word).opacity);
    PICTURES.push([Math.round(performance.now() - since), +getComputedStyle(bubble).opacity,
      Math.max(0, ...words)]);
    if (performance.now() - since < 700) requestAnimationFrame(look);
  };
  requestAnimationFrame(look);
}"""


@pytest.fixture
def page(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    shown = ImBrowser(browser, 1000, 700)
    yield shown
    assert not shown.fehler
    shown.pg.close()


def pictures_of(page, text):
    page.js(f"({WATCH})()")
    page.send(art="sage", text=text)
    page.warte(900)
    return page.js("PICTURES")


def test_the_next_sentence_takes_the_place_of_the_last_one_without_a_gap(page):
    page.send(art="sage", text="Ich öffne jetzt Spotify.")
    page.warte(1200)
    seen = pictures_of(page, "Das Triebwerk hat vorne einen grossen Fächer, der Luft ansaugt.")
    empty = [x for x in seen if x[1] > 0.5 and x[2] < 0.3]
    assert len(seen) > 5 and not empty, json.dumps(empty)
    assert seen[-1][2] == 1


def test_the_first_sentence_does_not_come_as_an_empty_box_either(page):
    seen = pictures_of(page, "Fertig.")
    empty = [x for x in seen if x[1] > 0.6 and x[2] < 0.3]
    assert seen[-1][1:] == [1, 1] and not empty, json.dumps(empty)


def test_no_word_stands_beside_its_box_while_it_grows(page):
    page.send(art="sage", text="Fertig.")
    page.warte(1200)
    page.js("""(() => {
      window.BESIDE = [];
      const bubble = document.getElementById('blase'), since = performance.now();
      const look = () => {
        const box = bubble.querySelector('.grund')?.getBoundingClientRect();
        if (box) for (const word of bubble.querySelectorAll('span')) {
          const at = word.getBoundingClientRect(), seen = +getComputedStyle(word).opacity;
          const over = Math.max(box.left - at.left, at.right - box.right, at.bottom - box.bottom);
          if (seen > .3 && over > 6)
            BESIDE.push([word.textContent, Math.round(over)]);
        }
        if (performance.now() - since < 1500) requestAnimationFrame(look);
      };
      requestAnimationFrame(look);
    })()""")
    page.send(
        art="sage",
        text="Das Triebwerk hat vorne einen grossen Fächer, der die Luft ansaugt und verdichtet.",
    )
    page.warte(1700)
    assert page.js("BESIDE") == []


def test_the_caption_below_the_board_is_there_at_once(page):
    board = {"form": "tafel", "nr": "t1", "text": "Seite", "x": 60, "y": 60, "x2": 700, "y2": 520}
    lesson = {"dauer_ms": 60000, "bleibt": True, "lektion": True, "sofort": True}
    page.send(art="unterricht", an=True)
    page.send(art="zeichne", formen=[board], **lesson)
    page.send(art="sage", text="Vorne kommt die Luft hinein.")
    page.warte(1200)
    seen = pictures_of(page, "Hinten geht sie wieder hinaus.")
    empty = [x for x in seen if x[1] > 0.5 and x[2] < 0.3]
    assert page.js("document.getElementById('blase').classList.contains('unterschrift')")
    assert not empty, json.dumps(empty)
