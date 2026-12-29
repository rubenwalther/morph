"""Bewegung der Figur und der Sprechblase: Was die Bühne dafür braucht, steht im Quelltext (ein Browser fehlt in den Tests)."""
from dirigent import configuration
from page_source import read_page

WEB = configuration.ROOT / "dirigent" / "web"


def test_flug_verformt_den_tropfen_und_die_blase_sucht_ihren_platz_nur_einmal():
    js, figur = read_page("buehne.js"), read_page("dirigent-blob.js")
    assert "activeBody.flow(figureAt.vx, figureAt.vy)" in js and "let activeBody = blob" in js and "flow(vx, vy)" in figur and "if (this.reduced) return;" in figur
    takt = js[js.index("function frame("):js.index("function applyPosition()")]
    assert "legeDaneben" not in takt and "getBoundingClientRect" not in takt  # sonst springt die Blase im Flug und es ruckelt


def test_ruhe_kostet_nichts_und_weniger_bewegung_gilt():
    figur = read_page("dirigent-blob.js")
    assert "this._doneAt > DONE_S" in figur  # nach dem Aufleuchten schläft die Schleife wieder
    assert "const br = this._rest || red ? 0" in figur and "sq = red ? 0" in figur and "dg = !red &&" in figur
