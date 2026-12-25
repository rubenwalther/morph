"""Karte, Sprechblase und Helfer decken zu, was darunter liegt: Ein Klick darauf löst im Fenster darunter nichts aus. Wie bei der Tafel gehört ihm nur ein Stück um die Maus, nie die ganze Fläche.
Auf der echten Seite in Chromium mit dem echten Fang; ohne Browser überspringt es sich. Ob Windows den Klick wirklich zurückhält, lässt sich hier nicht prüfen."""
import json

import pytest

from dirigent import bedienung as b
from test_bedienung_seite import browser  # noqa: F401
from test_karte_zuoberst import B, H, auf, da, gemeldet, trifft  # noqa: F401
from test_sammelkarte_seite import viele

FLAECHEN = {
    "Karte": (lambda s: s.karte(), "#karte"),
    "Sprechblase": (lambda s: s.sende(art="sage", text="Ich habe drei Entwürfe gefunden, der neuste ist von heute Morgen."), "#blase"),
    "Helfer": (lambda s: s.sende(art="chips", chips=[{"name": n, "text": "liest die Preise", "zustand": "arbeitet"} for n in ("Laden", "Vergleich", "Tests")]), "#chips"),
    "Sammelkarte": (lambda s: s.karte("Soll ich diese 34 löschen?", "Downloads", SAMMLUNG.inhalt(), sammlung=SAMMLUNG.daten()), ".sk-karte"),
}
SAMMLUNG = viele(34)


def steht_da(s, was):
    zeig, wahl = FLAECHEN[was]
    zeig(s)
    s.steht()
    s.warte(900)
    return da(s, wahl)


def frei_auf(s, k):
    """Eine Stelle auf der Fläche, an der kein Knopf ist."""
    knoepfe = s.js("[...document.querySelectorAll('[data-tue],.sk-karte button,.sk-karte [role]')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })")
    return next((x, y) for y in range(int(k[1]) + 14, int(k[3]) - 6, 6) for x in range(int(k[0]) + 30, int(k[2]) - 30, 12) if not any(q[0] - 6 <= x <= q[2] + 6 and q[1] - 6 <= y <= q[3] + 6 for q in knoepfe))


@pytest.mark.parametrize("was", FLAECHEN)
def test_ein_klick_darauf_bleibt_dort_und_daneben_geht_er_durch(auf, was):  # noqa: F811
    s = auf()
    k = steht_da(s, was)
    s.fang.DOPPEL_S = 0
    x, y = frei_auf(s, k)
    s.geh(x, y)
    s.warte(500)
    assert s.klick() and s.durch == 0 and [t["was"] for t in s.tat] in (["nichts"], ["sammel"])
    assert da(s, FLAECHEN[was][1]) == pytest.approx(k, abs=2)  # und sie steht noch da
    s.geh(k[0] - 30 if k[0] > 60 else k[2] + 30, k[3] + 24 if k[3] < H - 40 else k[1] - 24)
    s.warte(500)
    assert not s.klick() and s.durch == 2  # drücken und loslassen


@pytest.mark.parametrize("was", ["Karte", "Sprechblase", "Helfer"])
def test_gemeldet_wird_nur_das_stueck_um_die_maus(auf, was):  # noqa: F811
    """Bliebe die Bühne stehen, wäre sonst eine ganze Karte lang kein Klick mehr möglich. So sind es höchstens zwei Knöpfe, und nach GILT_S keiner."""
    s = auf()
    k = steht_da(s, was)
    for x, y in ((k[0] + 3, k[1] + 3), ((k[0] + k[2]) / 2, (k[1] + k[3]) / 2), (k[2] - 3, k[3] - 3)):
        s.geh(x, y, 3)
        s.warte(300)
        q = [f.kasten for f in s.fang.flaechen if f.tue["was"] == "nichts"]
        assert len(q) == 1 and q[0][2] - q[0][0] <= b.HOECHSTENS[0] and q[0][3] - q[0][1] <= b.HOECHSTENS[1] and q[0][0] <= x < q[0][2] and q[0][1] <= y < q[0][3]
        assert q[0][0] >= k[0] - 2 and q[0][1] >= k[1] - 2 and q[0][2] <= k[2] + 2 and q[0][3] <= k[3] + 2  # nie über ihren Rand hinaus
    s.fang.uhr = lambda alt=s.fang.uhr: alt() + s.fang.GILT_S + .1
    assert not s.klick()  # die Bühne meldet sich nicht mehr: Alles geht wieder durch


def test_auch_die_groesste_karte_bleibt_unter_der_grenze_und_verliert_keinen_knopf(auf):  # noqa: F811
    """Mehr als SUMME nimmt die Bühne nicht an: Dann gälte kein einziger Knopf mehr."""
    s = auf(werte={"buehne": {"figur": 1.5, "schrift": 1.3}})
    s.bedienung.zeige_groesse()
    s.karte(unwichtig=True)  # mit "Nicht mehr fragen": so viele Knöpfe hat keine andere
    s.steht()
    s.warte(900)
    k = da(s, "#karte")
    for x, y in ((k[0] + 40, k[1] + 30), ((k[0] + k[2]) / 2, k[3] - 60)):
        s.geh(x, y, 4)
        s.warte(400)
        assert {"ja", "nein", "nichtmehr", "nichts"} <= set(s.knoepfe())
        roh = json.loads(next(z for z in reversed(s.roh) if z.startswith(b.FLAECHEN))[len(b.FLAECHEN):])["f"]
        assert sum((f["k"][2] - f["k"][0]) * (f["k"][3] - f["k"][1]) for f in roh) <= b.SUMME


def test_ging_sie_eben_erst_auf_gehoert_der_klick_noch_dem_fenster(auf):  # noqa: F811
    s = auf()
    x, y = frei_auf(s, steht_da(s, "Karte"))
    s.sende(art="karte_weg")
    s.sende(art="zustand", zustand="idle")
    s.geh(x, y)
    s.steht()
    s.durch = 0
    s.karte()
    s.stell(x, y)
    assert not s.klick() and s.durch == 2


def test_das_kreuz_an_der_sprechblase_geht_weiter(auf):  # noqa: F811
    """Es sitzt auf ihrer Ecke, und nach einem Klick daneben bleibt es stehen."""
    s = auf()
    k = steht_da(s, "Sprechblase")
    s.geh(k[0] + 40, (k[1] + k[3]) / 2)
    s.warte(500)
    assert s.klick() and s.tat[-1] == {"was": "nichts"}
    s.fang.DOPPEL_S = 0
    s.warte(300)
    x, y, _ = s.ort_von("blase")
    s.geh(x, y)
    s.warte(300)
    assert s.klick() and s.tat[-1] == {"was": "blase"}


def test_unter_der_karte_ist_kein_knopf_mehr_zu_treffen(auf):  # noqa: F811
    """Was auf ihr zu sehen ist, ist sie. Lag dort vorher ein Knopf, meint ein Klick ihn nicht mehr, und er leuchtet auch nicht auf."""
    s = auf()
    k = steht_da(s, "Karte")
    x, y = frei_auf(s, k)
    s.js("([x, y]) => { const e = document.createElement('div'); e.className = 'probeknopf'; e.dataset.tue = JSON.stringify({ was: 'halt' }); e.style.cssText = `position:fixed;left:${x - 20}px;top:${y - 20}px;width:40px;height:40px;z-index:6`; document.body.append(e); }", [x, y])
    s.geh(x, y)
    s.warte(500)
    assert gemeldet(s, x, y) == "nichts" and not s.js("document.querySelector('.probeknopf').classList.contains('drauf')")
    assert s.klick() and [t["was"] for t in s.tat] == ["nichts"]


# Satz und Helfer kommen ungefragt: Hier gehen sie dort auf, wo die Maus schon ist. zeig, wahl, weg
UNGEFRAGT = {
    "gesprochener Satz": (lambda s: s.sende(art="sage", text="Der Entwurf liegt jetzt in Ihrem Ordner, ich habe den Betreff angepasst und die beiden Anhänge dazugelegt."), "#blase", lambda s: s.sende(art="sage", text="")),
    "geschriebener Satz": (lambda s: s.sende(art="sage", lesen=True, text="Der Entwurf liegt jetzt in Ihrem Ordner, ich habe den Betreff angepasst und die beiden Anhänge dazugelegt."), "#blase", lambda s: s.sende(art="sage", text="")),
    "Helfer": (FLAECHEN["Helfer"][0], "#chips", lambda s: s.sende(art="chips", chips=[])),
}


def unter_die_maus(s, was):
    """Die Maus steht dort, wo die Fläche gleich aufgeht. Gibt ihre Mitte."""
    zeig, wahl, weg = UNGEFRAGT[was]
    zeig(s)
    s.steht()
    s.warte(400)
    k = da(s, wahl)
    weg(s)
    x, y = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
    s.geh(x, y)
    s.warte(500)
    assert not da(s, wahl) and gemeldet(s, x, y) is None
    s.tat.clear()
    s.durch, s.fang.DOPPEL_S = 0, 0
    zeig(s)
    return x, y, wahl


@pytest.mark.parametrize("was", UNGEFRAGT)
def test_geht_sie_unter_der_maus_auf_arbeitet_man_darunter_weiter(auf, was):  # noqa: F811
    """Morph legte den Satz selbst über die Arbeit und schluckte dann jeden Klick, solange die Maus dort blieb. Der Takt spielt keine Rolle. Wer die Maus wegnimmt und wieder auf sie fährt, meint sie."""
    s = auf()
    x, y, wahl = unter_die_maus(s, was)
    klicks = ((-9, 3, 100), (12, -4, 450), (0, 5, 500), (-14, 0, 1700), (6, -5, 250))
    for dx, dy, pause in klicks:
        s.stell(x + dx, y + dy)
        s.warte(pause)
        assert not s.klick() and da(s, wahl)
    assert s.durch == 2 * len(klicks) and not s.tat
    s.geh(x, y + 200, 4)
    s.geh(x, y, 4)
    s.warte(450)
    assert da(s, wahl) and s.klick() and [t["was"] for t in s.tat] == ["nichts"] and s.durch == 2 * len(klicks)


@pytest.mark.parametrize("wie", ["gesprochen", "geschrieben"])
def test_ein_satz_bleibt_nur_stehen_wenn_man_auf_ihn_faehrt(auf, wie):  # noqa: F811
    """Der geschriebene blieb, solange die Maus auf ihm war, also gerade dann, wenn jemand darunter weiterarbeitete. Der gesprochene ging, während man ihn las."""
    s, lesen = auf(), {"lesen": True} if wie == "geschrieben" else {}
    x, y, wahl = unter_die_maus(s, f"{wie}er Satz")
    s.sende(art="sage", text="Der Entwurf liegt jetzt in Ihrem Ordner.", **lesen)
    for i in range(24):
        s.stell(x + i % 3, y)
        s.warte(400)
        if not da(s, wahl):
            break
    assert not da(s, wahl)
    s.geh(x, y + 200, 4)
    s.sende(art="sage", text="Der Entwurf liegt jetzt in Ihrem Ordner.", **lesen)
    s.warte(300)
    s.geh(x, y, 4)
    s.warte(8000)
    assert da(s, wahl) and s.klick() and s.tat[-1] == {"was": "nichts"}
    s.geh(x, y + 200, 4)
    s.bis("!document.querySelector('#blase').classList.contains('da')")


def test_ein_langer_gesprochener_satz_wartet_mit_dem_naechsten_stueck_und_neues_kommt_trotzdem(auf):  # noqa: F811
    """Er läuft in Stücken weiter, ohne Zurück: Fährt man auf eines, wartet er damit. Sagt Morph inzwischen etwas Neues, steht das da."""
    s = auf()
    eins, zwei = "Der Entwurf liegt jetzt in Ihrem Ordner, ich habe den Betreff angepasst und beide Anhänge dazugelegt.", "Die Adresse von Frau Muster fehlt noch, die habe ich nirgends gefunden, auch nicht in den alten Mails."
    s.sende(art="sage", text=f"{eins} {zwei}")
    s.steht()
    s.warte(700)
    k = da(s, "#blase")
    s.geh((k[0] + k[2]) / 2, (k[1] + k[3]) / 2, 4)
    s.warte(9000)
    dort = "document.querySelector('#blase').textContent.trim()"
    assert da(s, "#blase") and s.js(dort) == eins
    s.geh(k[0] + 20, k[3] + 200, 4)
    s.bis(f"{dort} === {json.dumps(zwei)}")
    k = da(s, "#blase")
    s.geh((k[0] + k[2]) / 2, (k[1] + k[3]) / 2, 4)
    s.warte(400)
    s.sende(art="sage", text="Gefunden.")
    s.warte(300)
    assert s.js(dort) == "Gefunden."


@pytest.mark.parametrize("darunter", ["Tafel", "Beenden"])
def test_liegt_darunter_etwas_von_morph_geht_der_klick_auch_dann_nicht_daran_vorbei(auf, darunter):  # noqa: F811
    """Die Liste geht unter der Maus auf, aber dort lag nicht das Fenster, sondern eine Tafel oder ein Knopf: Er träfe unsichtbar, was hinter beiden liegt."""
    s = auf(breite=1536, hoehe=816)
    if darunter == "Tafel":
        s.sende(art="zeichne", dauer_ms=60000, formen=[{"form": "tafel", "nr": "f1", "text": "Bremsweg", "x": 460, "y": 20, "x2": 1080, "y2": 500}])
        s.warte(1500)
        x, y = 768, 55
    else:
        zuschauen = {"art": "zuschauen", "an": True, "neu": True, "satz": "Schaut zu", "was": "", "knopf": "Beenden", "voll": False, "kasten": [200, 60, 1300, 780]}
        s.sende(**zuschauen)
        k, c = steht_da(s, "Helfer"), da(s, "#schau .pille .knopf")
        assert trifft(k, c)
        x, y = (max(k[0], c[0]) + min(k[2], c[2])) / 2, (max(k[1], c[1]) + min(k[3], c[3])) / 2
        s.sende(art="chips", chips=[])
        s.sende(**zuschauen)  # die Pille geht sonst nach ein paar Sekunden von selbst
    s.geh(x, y)
    s.warte(500)
    assert gemeldet(s, x, y) == {"Tafel": "zieh", "Beenden": "schau_zu"}[darunter]
    FLAECHEN["Helfer"][0](s)
    s.warte(300)
    s.stell(x + 1, y)
    s.warte(700)
    assert s.klick() and [t["was"] for t in s.tat] == ["nichts"] and s.durch == 0


# Was man zuoberst sieht: die Liste oder die Pille
LISTE_ODER_PILLE = """orte => { const s = document.createElement('style'); s.textContent = '*{pointer-events:auto!important}'; document.head.append(s);
  const wer = orte.map(([x, y]) => { const e = document.elementsFromPoint(x, y).find(e => e.closest('#chips,#schau .pille')); return !e ? '' : e.closest('#chips') ? 'nichts' : 'schau_zu'; }); s.remove(); return wer; }"""
LAGEN = {"ganz verdeckt": (1536, 816, [200, 60, 1300, 780], 3), "ganz verdeckt, schmal": (1024, 600, [100, 80, 640, 500], 6), "halb verdeckt": (1536, 816, [200, 60, 1400, 780], 3), "oben ein Streifen frei": (1536, 816, [300, 10, 1200, 700], 4)}


@pytest.mark.parametrize("lage", LAGEN)
def test_die_helferliste_liegt_ueber_der_zuschau_pille_und_bekommt_dort_den_klick(auf, lage):  # noqa: F811
    """Der Knopf "Beenden" lag unsichtbar unter der Liste, und ein Klick auf sie beendete das Zuschauen. Wo man ihn sieht, gilt er weiterhin."""
    breite, hoehe, kasten, helfer = LAGEN[lage]
    s = auf(breite=breite, hoehe=hoehe)
    s.fang.DOPPEL_S = 0

    def zeig():
        s.sende(art="zuschauen", an=True, neu=True, satz="Schaut zu", was="", knopf="Beenden", voll=False, kasten=kasten)
        s.sende(art="chips", chips=[{"name": n, "text": "liest die Preise und vergleicht sie", "zustand": "arbeitet"} for n in ("Laden", "Vergleich", "Tests", "Suche", "Reise", "Hotel")[:helfer]])
        s.steht()
        s.warte(700)
        return da(s, "#schau .pille .knopf"), da(s, "#chips")
    k, c = zeig()
    assert trifft(k, c)
    orte = [(k[0] + (k[2] - k[0]) * i / 8, k[1] + (k[3] - k[1]) * j / 4) for i in range(1, 8) for j in (1, 2, 3)]
    orte = [o for o in orte if min(abs(o[0] - c[0]), abs(o[0] - c[2])) > 16 or min(abs(o[1] - c[1]), abs(o[1] - c[3])) > 16]  # die Ecken der Liste sind rund: Dort sieht man, was dahinter liegt
    wer = dict(zip(orte, s.js(LISTE_ODER_PILLE, [list(o) for o in orte])))  # was ein Klick dort tun soll
    assert "nichts" in wer.values() and "" not in wer.values() and (lage != "halb verdeckt" or "schau_zu" in wer.values())
    for o in orte:
        s.stell(*o)
        assert gemeldet(s, *o) == wer[o], (o, wer[o])
        assert s.js("document.querySelector('#schau .knopf').classList.contains('drauf')") == (wer[o] == "schau_zu")  # und er leuchtet nur auf, wo man ihn trifft
    for oben in sorted(set(wer.values())):
        zeig()
        o = next(o for o in reversed(orte) if wer[o] == oben)
        s.stell(o[0] - 3, o[1])
        s.warte(700)
        s.stell(*o)
        s.tat.clear()
        assert s.klick() and [t["was"] for t in s.tat] == [oben] and s.durch == 0


def test_das_kreuz_gehoert_zu_dem_was_man_unter_der_maus_sieht(auf):  # noqa: F811
    """Liegen Liste und Pille übereinander, schliesst es die Liste: Sie liegt oben."""
    s = auf(breite=1536, hoehe=816)
    s.sende(art="zuschauen", an=True, neu=True, satz="Schaut zu", was="", knopf="Beenden", voll=False, kasten=[200, 60, 1300, 780])
    k = steht_da(s, "Helfer")
    p = da(s, "#schau .pille")
    assert trifft(p, k)
    s.geh((max(p[0], k[0]) + min(p[2], k[2])) / 2, (max(p[1], k[1]) + min(p[3], k[3])) / 2)
    s.warte(400)
    assert "chips" in s.knoepfe() and "pille" not in s.knoepfe()


def test_morphs_eigener_klick_geht_hindurch(auf):  # noqa: F811
    s = auf()
    x, y = frei_auf(s, steht_da(s, "Sprechblase"))
    s.geh(x, y)
    s.warte(500)
    assert not s.klick(echt=False) and s.durch and not s.tat
