"""Untertitel im Videomodus: die Bühne zeigt, was der Nutzer gesagt hat."""
import pytest

from dirigent import konfig


@pytest.mark.parametrize("teil,soll", [({"videomodus": True}, True), ({"videomodus": True, "video_untertitel": False}, False),
                                       ({"videomodus": False}, False), ({}, False), (None, False)])
def test_video_untertitel(teil, soll):
    k = konfig.Konfig({"buehne": teil} if teil is not None else {})
    assert konfig.video_untertitel(k) is soll


def test_buehne_kennt_den_untertitel():
    web = konfig.WURZEL / "dirigent" / "web"
    js, css, html = ((web / n).read_text(encoding="utf-8") for n in ("buehne.js", "buehne.css", "buehne.html"))
    assert "prompt: d =>" in js and '#prompt.da' in css and 'id="prompt"' in html and "#prompt.da" in js  # auch Hindernis für die Blase
    regel = css[css.index("#prompt{"):css.index("}", css.index("#prompt{"))]
    assert "pointer-events:none" in regel


def test_untertitel_behaelt_frage_und_ausrufezeichen():
    js = (konfig.WURZEL / "dirigent" / "web" / "buehne.js").read_text(encoding="utf-8")
    assert r"t.replace(/\.+$/, '')" in js and "[.!?]+$/, ''" not in js  # nur der Schlusspunkt fällt weg


def test_hauptprogramm_schickt_ihn_vor_dem_auftrag():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    i = quelle.index("if konfigmodul.video_untertitel(self.k):")
    assert quelle.index('self.buehne.sende({"art": "prompt", "text": text})', i) < quelle.index("e = self.hirn.auftrag(text, markierung=markierung)", i)
