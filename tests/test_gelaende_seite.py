"""Flächen über einer Ebene auf der echten Seite im Browser: Namen stehen auf der Tafel und nie übereinander, in Ruhe zeichnet nichts, und ohne Grafikkarte sieht es gleich aus.
Gerechnet wird hier unter Linux in Software; wie eine Grafikkarte unter Windows zeichnet, sieht man hier nicht."""
import pytest

from tafel_im_browser import TafelImBrowser
from test_einteilung_seite import browser  # noqa: F401  derselbe Browser
from test_gelaende import MULDE, RINNE, punkt, weg

SATZ, ZAHL = {"form": "kasten", "name": "S", "text": "Jeder Punkt ist ein Versuch. Es spürt nur, wie steil es gerade ist"}, {"form": "kasten", "name": "Z", "text": "0.04 Fehler, zu Beginn 1.81"}
LERNEN = {"form": "modell", "name": "M", "text": "Fehlerfläche", "teile": [RINNE, weg([-1.7, 1.3]), punkt(-1.7, 1.3, "Start"), punkt(1.3, -0.85, "Tal")]}
GEWINN = {"form": "modell", "name": "M", "text": "Gewinn", "x_name": "Preis", "y_name": "Werbung", "teile": [{**MULDE, "ausdruck": "x*(100-x)*0.4 + 30y - 0.6y^2 - 0.1xy", "punkte": [[0, 0], [100, 50]], "text": "Ertrag"}, punkt(47, 21, "bester Preis", farbe="gelb")]}
WORTE = "[...document.querySelectorAll('#tafel > g:not(.weg) text')].map(t => t.textContent)"
# Was im Bild des Modells zu sehen ist, auf 40 mal 30 verkleinert: Farbe mal Deckung
BILD = """(() => { const c = [...document.querySelectorAll('#tafel > g:not(.weg) foreignObject canvas')].at(-1), k = document.createElement('canvas'); k.width = 40; k.height = 30; const x = k.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(c, 0, 0, 40, 30);
  const d = x.getImageData(0, 0, 40, 30).data; return Array.from({ length: 1200 }, (_, i) => [d[i * 4] * d[i * 4 + 3] / 255, d[i * 4 + 1] * d[i * 4 + 3] / 255, d[i * 4 + 3]]); })()"""
ZAEHLE = "(() => { window.gemalt = 0; for (const n of ['drawElements', 'drawArrays']) { const a = WebGL2RenderingContext.prototype[n]; WebGL2RenderingContext.prototype[n] = function (...x) { window.gemalt++; return a.apply(this, x); }; } })()"


@pytest.fixture
def auf(browser):  # noqa: F811
    da = []

    def bau(*formen, ruhig=True, vorher="", **kw):
        t = TafelImBrowser(browser, ruhig=ruhig, **{"ohne_grafik": False, **kw})
        da.append(t)
        if vorher:
            t.pg.evaluate(vorher)
        assert t.zeichne([{"form": "tafel", "text": "Lernen heisst bergab gehen"}, *formen]).startswith("OK")
        t.fertig()
        return t
    yield bau
    for t in da:
        assert not t.fehler
        t.zu()


def stell(t, b, h):
    """Die Tafel so gross, als wäre sie so entstanden."""
    with t.w._tafel_sperre:
        q = t.tafel()
        q["zuerst"] = b * h
        t.w._setze_tafel(q, [q["x"], q["y"], q["x"] + b, q["y"] + h])
    t.fertig()
    t.warte(700)


@pytest.mark.parametrize("ton", ["dunkel", "hell"])
@pytest.mark.parametrize("form, namen", [(LERNEN, {"Start", "Tal"}), (GEWINN, {"bester Preis", "Preis", "Werbung", "Ertrag"})])
def test_jeder_name_steht_auf_der_tafel_und_keiner_auf_einem_anderen(auf, form, namen, ton):
    t = auf(SATZ, ZAHL, form, ton=ton)
    for b, h in ((None, None), (560, 330), (1100, 640), (420, 640)):
        if b:
            stell(t, b, h)
        s = t.sieh()
        assert s["raus"] == [] and s["ueber"] == [] and s["klein"] >= 11.5, ((b, h), s["raus"], s["ueber"], s["klein"], s["wort"])
        worte = set(t.pg.evaluate(WORTE))
        assert namen <= worte and form["text"] not in worte  # der Titel der Tafel genügt


DACH = {"form": "modell", "name": "M", "text": "Zwei Flächen", "teile": [{**MULDE, "text": "Schale"}, {**MULDE, "ausdruck": "4 - x^2", "text": "Dach", "farbe": "gelb"}, punkt(0, 0, "Mitte", an="Dach")]}
TARIFE = {"form": "modell", "name": "M", "text": "Tarife", "x_name": "Minuten", "y_name": "Daten", "teile": [{**MULDE, "ausdruck": "x + y", "text": "Tarif A"}, {**MULDE, "ausdruck": "2x + 3", "text": "Tarif B"}]}


@pytest.mark.parametrize("ohne", [False, True])
@pytest.mark.parametrize("form, namen", [(DACH, {"Schale", "Dach", "Mitte"}), (TARIFE, {"Tarif A", "Tarif B", "Minuten", "Daten"})])
def test_zwei_flaechen_haben_zwei_namen_die_man_lesen_kann(auf, form, namen, ohne):
    t = auf(SATZ, form, ohne_grafik=ohne)
    for b, h in ((None, None), (560, 330)):
        if b:
            stell(t, b, h)
        s = t.sieh()
        assert s["raus"] == [] and s["ueber"] == [] and namen <= set(t.pg.evaluate(WORTE)), ((b, h), s["raus"], s["ueber"])


@pytest.mark.parametrize("form, wer", [(GEWINN, "bester Preis"), (LERNEN, "Tal")])
def test_von_nahem_sieht_man_die_stelle_im_gelaende(auf, form, wer):
    t = auf(SATZ, form)
    ganz = t.pg.evaluate(BILD)
    assert t.w.modell_aendern("zoom", wer)
    t.warte(1500)
    nah = t.pg.evaluate(BILD)
    flaeche = [p for p in nah if p[2] > 150]
    assert nah != ganz and len(flaeche) > 0.5 * len(nah)  # der Boden ringsum, nicht nur der Punkt
    grau = [p for p in flaeche if abs(p[0] - p[1]) < 14]
    assert len(grau) > 0.8 * len(flaeche) and sorted(p[1] for p in grau)[len(grau) // 2] > 35  # und hell genug: Schwarz wie die Tafel wäre 31
    s = t.sieh()
    assert s["raus"] == [] and s["ueber"] == [] and wer in t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg) text')].filter(e => { for (let q = e; q; q = q.parentElement) if (getComputedStyle(q).opacity < .3) return false; return true; }).map(e => e.textContent)")
    assert not {"Preis", "Werbung"} & set(t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg) .f-neben')].filter(e => getComputedStyle(e).opacity > .3).map(e => e.textContent)"))  # die Namen der Achsen stünden lose am Rand
    assert t.w.modell_aendern("zoom", "")
    t.warte(1500)
    assert sum(abs(a[k] - b[k]) for a, b in zip(t.pg.evaluate(BILD), ganz) for k in range(3)) / 3600 < 3


def test_gedreht_bleiben_die_faehnchen_ueber_ihren_stellen(auf):
    t = auf(SATZ, LERNEN)
    vorher = t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg) .fahne')].map(e => e.getAttribute('d'))")
    assert t.w.modell_aendern("von", "oben")
    t.warte(1800)
    s = t.sieh()
    assert s["raus"] == [] and s["ueber"] == [] and t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg) .fahne')].map(e => e.getAttribute('d'))") != vorher


def test_in_ruhe_wird_nichts_gezeichnet(auf):
    t = auf(LERNEN, ruhig=False, vorher=ZAEHLE)
    assert t.pg.evaluate("window.gemalt") > 0
    still, davor = 0, -1
    for _ in range(120):  # erst schwingt es eine halbe Minute hin und her; auf einem vollen Rechner liegt zwischen zwei Bildern auch einmal eine Sekunde
        t.warte(1000)
        n = t.pg.evaluate("window.gemalt")
        still, davor = still + 1 if n == davor else 0, n
        if still == 5:
            break
    t.warte(4000)
    assert still == 5 and t.pg.evaluate("window.gemalt") == davor


@pytest.mark.parametrize("ton", ["dunkel", "hell"])
def test_ohne_grafikkarte_sieht_es_gleich_aus(auf, ton):
    mit, ohne = (auf(SATZ, LERNEN, ton=ton, ohne_grafik=o) for o in (False, True))
    for t in (mit, ohne):
        t.warte(400)
    a, b = mit.pg.evaluate(BILD), ohne.pg.evaluate(BILD)
    voll = [i for i, p in enumerate(a) if p[2] > 200]
    assert len(voll) > 200  # die Fläche füllt das Bild
    assert sum(abs(a[i][k] - b[i][k]) for i in range(1200) for k in range(3)) / 3600 < 6
    assert {"Start", "Tal"} <= set(ohne.pg.evaluate(WORTE)) and ohne.sieh()["ueber"] == []
