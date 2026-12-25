"""Eine kleine Stelle auf der echten Bühne (web/marken.js): Die Marke bleibt auf der Seite, das vergrösserte Bild liegt daneben, ein Pfeil verbindet beide, und alles geht zusammen."""
import base64
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bedienung_seite import auf, browser  # noqa: E402,F401


def bild(b=8, h=8, farbe=(250, 250, 250)):
    def stueck(art, daten): return struct.pack(">I", len(daten)) + art + daten + struct.pack(">I", zlib.crc32(art + daten))
    roh = b"".join(b"\0" + bytes(farbe) * b for _ in range(h))
    return "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + stueck(b"IHDR", struct.pack(">IIBBBBB", b, h, 8, 2, 0, 0, 0)) + stueck(b"IDAT", zlib.compress(roh)) + stueck(b"IEND", b"")).decode()


def marke(nr="m1", x=400, y=300, mal=2.5, **mehr):
    """Eine kleine Zeile, 120 mal 10 echte Pixel, unterstrichen; das Bild dazu kommt darunter."""
    return {"form": "unterstrich", "x": x, "y": y + 10, "x2": x + 120, "y2": y + 10, "id": nr,
            "lupe": {"bild": bild(), "x": x - 60, "y": y - 14, "x2": x + 180, "y2": y + 24, "mal": mal, "ort": [x - 240, y + 56, x + 360, y + 151], "strichform": "unterstrich", "striche": [[x, y + 10, x + 120, y + 10]]}, "hin": [x, y, x + 120, y + 10], **mehr}


KASTEN = "() => [...document.querySelectorAll('.lupe')].map(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return { l: r.left, o: r.top, r: r.right, u: r.bottom, da: s.visibility === 'visible' && +s.opacity > .9, klick: s.pointerEvents }; })"
STRICHE = """() => [...document.querySelectorAll('#tafel .zeiger:not(.weg):not(.fremd) .s')].map(p => { const r = p.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); })"""


def zeig(s, *marken, **mehr):
    s.sende(art="marken", setze=list(marken), weg=[], leise=[], dauer_ms=60000)
    s.bis("document.querySelector('.lupe.da') !== null")
    s.warte(120)


def test_die_marke_bleibt_auf_der_seite_und_das_bild_liegt_daneben(auf):  # noqa: F811
    s = auf(ruhig=True)
    zeig(s, marke())
    [q] = s.js(KASTEN)
    assert q["da"] and q["klick"] == "none" and [round(q[k]) for k in "loru"] == [160, 356, 760, 451]
    auf_seite, im_bild, pfeil = s.js(STRICHE)
    assert abs(auf_seite[0] - 400) < 4 and abs(auf_seite[2] - 520) < 4 and 308 <= auf_seite[1] < auf_seite[3] <= 322  # unter dem Text auf der Seite, nicht im Bild
    assert auf_seite[3] - 4 <= pfeil[1] and pfeil[3] <= 360 and 400 <= (pfeil[0] + pfeil[2]) / 2 <= 520  # von dort zum Bild
    assert abs(im_bild[0] - (160 + 60 * 2.5)) < 6 and abs(im_bild[2] - (160 + 180 * 2.5)) < 6 and 356 + 24 * 2.5 - 2 <= im_bild[1] and im_bild[3] <= 451  # dieselbe nochmals auf dem Grossen
    s.sende(art="marken_weg", ids=["m1"])
    s.bis("document.querySelector('.lupe') === null && document.querySelectorAll('#tafel .zeiger').length === 0")


def test_zuerst_die_stelle_dann_das_bild(auf):  # noqa: F811
    s = auf()
    s.js("""() => { window.folge = []; new MutationObserver(l => { for (const m of l) for (const e of m.addedNodes) if (e.classList && e.classList.contains('lupe'))
        folge.push(getComputedStyle(document.querySelector('#tafel .zeiger .s')).strokeDasharray); }).observe(document.body, { childList: true }); }""")
    s.sende(art="marken", setze=[marke()], weg=[], leise=[], dauer_ms=60000)
    s.bis("document.querySelector('.lupe.da') !== null")
    assert s.js("() => folge") == ["none"]  # der Strich auf der Seite war da schon ganz gezogen


def test_steht_das_bild_darueber_zeigt_der_pfeil_nicht_auf_den_text(auf):  # noqa: F811
    s = auf(ruhig=True)
    m = marke(y=600)
    m["lupe"]["ort"] = [160, 459, 760, 554]
    zeig(s, m)
    _, _, pfeil = s.js(STRICHE)
    assert 550 <= pfeil[1] and pfeil[3] <= 600


@pytest.mark.parametrize("dpr", [1.0, 1.5])
def test_am_rand_bleibt_es_auf_dem_bildschirm_und_neben_der_stelle(auf, dpr):  # noqa: F811
    s = auf(ruhig=True, dpr=dpr)
    zeig(s, marke(x=70, y=20))
    [q] = s.js(KASTEN)
    assert q["l"] >= 7.5 and q["o"] >= 30 / dpr and round(q["r"] - q["l"]) == round(600 / dpr)


def test_es_wandert_mit_verschwindet_mit_und_zur_naechsten_stelle_kommt_ein_neues(auf):  # noqa: F811
    s = auf(ruhig=True)
    zeig(s, marke())
    [vor], alt = s.js(KASTEN), s.js(STRICHE)
    s.sende(art="marke_lage", id="m1", x=450, y=340, x2=570, y2=340)  # das Fenster wanderte um 50, 30
    [nach], neu = s.js(KASTEN), s.js(STRICHE)
    assert round(nach["l"] - vor["l"]) == 50 and round(nach["o"] - vor["o"]) == 30 and all(abs(b[0] - a[0] - 50) <= 1 and abs(b[1] - a[1] - 30) <= 1 for a, b in zip(alt, neu))
    s.sende(art="marke_sicht", id="m1", an=False)
    s.warte(300)
    assert not s.js(KASTEN)[0]["da"] and s.js("() => [...document.querySelectorAll('#tafel .zeiger')].every(g => +getComputedStyle(g).opacity < .1)")
    s.sende(art="marke_sicht", id="m1", an=True)
    s.warte(300)
    assert s.js(KASTEN)[0]["da"]
    zeig(s, {**marke("m2", x=600, y=420), "aus": "m1"})
    s.warte(400)
    [q] = s.js(KASTEN)
    assert round(q["l"]) == 360 and q["da"]
    s.sende(art="marken", setze=[{"form": "rahmen", "x": 100, "y": 100, "x2": 200, "y2": 130, "id": "m3", "aus": "m2"}], weg=[], leise=[], dauer_ms=60000)  # die nächste ist gross genug
    s.warte(400)
    assert s.js(KASTEN) == [] and len(s.js(STRICHE)) == 1 and s.js(STRICHE)[0][0] < 110


def test_ohne_bild_zeigt_der_pfeil_allein_darauf(auf):  # noqa: F811
    """Eine Überschrift, oder kein Platz: Ein Strich allein genügt nie."""
    s = auf(ruhig=True)
    for y, unten in ((300, True), (700, False)):
        s.sende(art="marken", setze=[{k: v for k, v in marke(y=y).items() if k != "lupe"}], weg=[], leise=[], dauer_ms=60000)
        s.warte(300)
        strich, pfeil = s.js(STRICHE)
        assert s.js(KASTEN) == [] and pfeil[3] - pfeil[1] > 70 and (pfeil[1] > y + 10 if unten else pfeil[3] < y + 2)
        s.sende(art="marken_weg", ids=["m1"])
        s.warte(300)


def test_die_figur_steht_daneben_und_zeigt_darauf_bis_das_bild_geht(auf):  # noqa: F811
    s = auf(ruhig=True, platz=(.95, .8))
    s.sende(art="zustand", zustand="speaking")
    zeig(s, marke())
    s.sende(art="fuehrung", marke="m1", puls=True)
    s.warte(200)
    x, y = s.figur()
    assert s.js("() => document.getElementById('figur').classList.contains('zeigt')") and 40 < x < 900 and 200 < y < 560
    s.sende(art="zustand", zustand="idle")
    s.warte(4000)
    assert list(s.figur()) == [x, y]  # auch wenn er fertig geredet hat, solange das Bild dasteht
    s.sende(art="lupe_weg", id="m1")
    s.warte(4000)
    assert list(s.figur()) != [x, y] and not s.js("() => document.getElementById('figur').classList.contains('zeigt')")


def test_im_videomodus_weiss_die_buehne_wo_das_bild_liegt(auf):  # noqa: F811
    """Dort ersetzt das Programm auf Claudes Bild alles, was die Bühne malt (darunter.py): Auch das vergrösserte Bild und der Pfeil stehen in ihrer Antwort."""
    s = auf(ruhig=True)
    zeig(s, marke())
    s.roh.clear()
    s.sende(art="decke", nr=9)
    s.warte(150)
    import json
    [antwort] = [json.loads(t.partition(":")[2]) for t in s.roh if t.startswith("ANTWORT:") and '"decke"' in t]
    def bedeckt(l, o, r, u): return any(a <= l and b <= o and c >= r and d >= u for _, a, b, c, d in antwort["decke"])
    assert bedeckt(160, 356, 760, 451) and bedeckt(400, 312, 520, 318)


def test_das_bild_geht_zuerst_die_marke_bleibt_noch(auf):  # noqa: F811
    s = auf(ruhig=True)
    zeig(s, marke())
    s.sende(art="lupe_weg", id="m1")
    s.bis("document.querySelector('.lupe') === null")
    assert len(s.js(STRICHE)) == 2  # der Strich und der Pfeil darauf
    s.sende(art="marke_lage", id="m1", x=450, y=340, x2=570, y2=340)
    s.warte(100)
    assert s.js(KASTEN) == []  # und es kommt nicht wieder


def test_ein_notstopp_nimmt_alles_sofort(auf):  # noqa: F811
    s = auf(ruhig=True)
    zeig(s, marke())
    s.sende(art="marken_weg", sofort=True)
    assert s.js(KASTEN) == [] and s.js(STRICHE) == []


def test_auf_dem_anderen_bildschirm_ist_nichts_davon_zu_sehen(auf):  # noqa: F811
    s = auf(ruhig=True)
    s.sende(art="marken", setze=[marke(x=3000)], weg=[], leise=[], dauer_ms=60000)
    s.warte(300)
    assert [q for q in s.js(KASTEN) if q["da"] and q["r"] > q["l"]] == [] and s.js(STRICHE) == []


def test_satz_und_figur_verdecken_weder_stelle_noch_bild(auf):  # noqa: F811
    s = auf(ruhig=True, platz=(.36, .45))
    zeig(s, marke())
    s.sende(art="zustand", zustand="speaking")
    s.sende(art="sage", text="Es kostet 48 Franken im Monat.")
    s.warte(500)
    [q] = s.js(KASTEN)
    b = s.js("() => { const r = document.getElementById('blase').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }")
    for l, o, r, u in ((q["l"], q["o"], q["r"], q["u"]), (400, 298, 520, 316)):
        assert min(r, b[2]) - max(l, b[0]) <= 0 or min(u, b[3]) - max(o, b[1]) <= 0, (q, b)
