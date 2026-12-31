"""Models without a graphics card: no row of dark squares and no empty board on the way.

The picture is computed twice there, first coarse and then fine. In the coarse one the hatching of a
cut was a row of large dark squares, and while a changed model was prepared the board was empty.
"""

import json

import pytest
from buehne_im_browser import ImBrowser
from test_bedienung_seite import browser  # noqa: F401
from test_gelaende import STANDBILD, mit_node
from test_modell import rechne

from morph.graphics import motion
from morph.overlay.board import prepare_shape

SHAFT = {"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 6, "text": "Welle"}
RING = {"art": "zylinder", "punkte": [[0, 0, 0], [14, 0, 0]], "r": 18, "innen": 9, "text": "Ring"}


BLADES = {"art": "schaufeln", "punkte": [[20, 0, 0], [24, 0, 0]], "r": 6, "r2": 18, "text": "Rad"}


def engine(**more):
    parts = [dict(SHAFT), dict(RING), dict(BLADES)]
    shape = {"form": "modell", "text": "Motor", "schnitt": "viertel", "teile": parts}
    return prepare_shape(shape | more)


@mit_node
@pytest.mark.parametrize("tone", ["dunkel", "hell"])
def test_the_coarse_picture_has_no_hatching(tone):
    pictures = rechne(
        STANDBILD
        % (
            json.dumps(tone),
            json.dumps(engine()),
            """const l = []; k.drawImage = () => l.push(globalThis.fertig);
            runToEnd(o.renderStill(k, 420, 300));
            const c = o.parts[0].color[0], count = share => l.map(b => {
              const cap = (b.width * b.height) / 1e4, want = share(c); let n = 0;
              for (let i = 0; i < b.data.length; i += 4)
                if (b.data[i + 3] > 250 && Math.abs(b.data[i] - want) <= 1) n++;
              return n / cap; });
            return %s;"""
            % (
                "count(c => 255 * c * .34)"
                if tone == "dunkel"
                else "count(c => { const g = (c + (1 - c) * .34) * .22 + .765;"
                " return 255 * (.8 * .22 + .765 + .8 * .78 - .765 + g * 0); })"
            ),
        )
    )
    coarse, fine = pictures
    assert coarse < 0.35 * fine and fine > 20, pictures


@pytest.fixture
def page(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    shown = ImBrowser(browser, 1000, 700, ohne_grafik=True)
    yield shown
    assert not shown.fehler
    shown.pg.close()


def test_the_old_picture_stays_until_the_changed_model_is_ready(page):
    shape = engine()
    shape |= {"nr": "m1", "x": 90, "y": 130, "x2": 670, "y2": 490}
    shape["lauf"] = motion.run_order(shape["teile"])
    shape["m"] = [round(value, 3) for value in shape.pop("mass")[:2]]
    board = {"form": "tafel", "nr": "t1", "text": "Seite", "x": 60, "y": 60, "x2": 700, "y2": 520}
    lesson = {"dauer_ms": 60000, "bleibt": True, "lektion": True, "sofort": True}
    page.send(art="zeichne", formen=[board, shape], **lesson)
    page.bis("document.querySelector('#tafel canvas') && !document.querySelector('.neu')")
    page.warte(2500)
    page.js("""(() => {
      window.LACKING = 0; window.LOOKS = 0; const since = performance.now();
      const look = () => {
        LOOKS++;
        if (!document.querySelector('#tafel canvas')) LACKING++;
        if (performance.now() - since < 1500) setTimeout(look, 1);
      };
      look();
    })()""")
    change = engine(zerlegt=True)
    keys = ("text", "teile", "zoom", "schnitt", "zerlegt", "blick", "blick_frei")
    page.send(art="raum", aendern={key: change[key] for key in keys if key in change})
    page.warte(2500)
    assert page.js("LOOKS") > 5 and page.js("LACKING") == 0
    assert page.js("document.querySelectorAll('#tafel canvas').length") == 1
