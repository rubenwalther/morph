"""Bewegung der Figur und der Sprechblase: Was die Bühne dafür braucht, steht im Quelltext (ein Browser fehlt in den Tests)."""
from dirigent import konfig

WEB = konfig.WURZEL / "dirigent" / "web"


def test_flug_verformt_den_tropfen_und_die_blase_sucht_ihren_platz_nur_einmal():
    js, figur = ((WEB / n).read_text(encoding="utf-8") for n in ("buehne.js", "dirigent-blob.js"))
    assert "leib.flow(sanft.vx, sanft.vy)" in js and "let leib = blob" in js and "flow(vx, vy)" in figur and "if (this.reduced) return;" in figur
    takt = js[js.index("function takt("):js.index("function setze()")]
    assert "legeDaneben" not in takt and "getBoundingClientRect" not in takt  # sonst springt die Blase im Flug und es ruckelt


def test_ruhe_kostet_nichts_und_weniger_bewegung_gilt():
    figur = (WEB / "dirigent-blob.js").read_text(encoding="utf-8")
    assert "this._doneAt > DONE_S" in figur  # nach dem Aufleuchten schläft die Schleife wieder
    assert "const br = this._rest || red ? 0" in figur and "sq = red ? 0" in figur and "dg = !red &&" in figur
