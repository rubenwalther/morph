"""Was auf der Bühne unschön aussah, gemessen an dem, was wirklich dasteht: Namen in einem Graphen, Getauschtes auf einer Tafel, Übergänge, Karten und Zettel auf einem kleinen Bildschirm mit sehr grosser
Schrift. Auf der echten Seite in Chromium. Braucht einen Browser, sonst überspringen sich die Tests."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tafel_im_browser import TafelImBrowser  # noqa: E402
from test_bedienung_seite import auf, browser  # noqa: F401,E402
from test_uebergaenge_seite import UHR  # noqa: E402
from test_zeigen_seite import KASTEN, bild, marke, zeig  # noqa: E402

ANTEILE = {"form": "anteile", "name": "a", "werte": [{"name": "Miete", "wert": 34, "farbe": "gelb"}, {"name": "Steuern und Krankenkasse", "wert": 27}, {"name": "Essen", "wert": 14}, {"name": "Verkehr", "wert": 9},
                                                     {"name": "Freizeit", "wert": 8}, {"name": "Rest", "wert": 5}, {"name": "Kleinkram", "wert": 3}]}
BALKEN = {"form": "balken", "name": "a", "einheit": "kWh", "werte": [{"name": "Raumheizung im Winterhalbjahr", "wert": 9800, "farbe": "gelb"}, {"name": "Warmwasser", "wert": 2300}, {"name": "Kochen", "wert": 450}, {"name": "Beleuchtung", "wert": 300},
                                                                     {"name": "Unterhaltungselektronik", "wert": 520}, {"name": "Waschen und Trocknen", "wert": 610}, {"name": "Lüftung", "wert": 12}, {"name": "Übriges", "wert": 240}]}
VERGESSEN = {"form": "graph", "x_name": "Tage", "y_name": "behalten in Prozent", "kurven": [{"ausdruck": f"100*exp(-x/{t})", "von": 0, "bis": 30, "text": n} for t, n in ((12, "dreimal wiederholt"), (5, "einmal wiederholt"), (2, "nie wiederholt"))],
             "marken": [{"x": 7, "y": 55.8, "text": "nach einer Woche 56 %"}, {"x": 7, "y": 24.7, "text": "25 %"}, {"x": 7, "y": 3, "text": "3 %"}]}
ZINS = {"form": "graph", "x_name": "Jahre", "y_name": "Franken", "kurven": [{"ausdruck": "1000*1.05^x", "von": 0, "bis": 30, "text": "mit Zinseszins", "farbe": "gelb"}, {"ausdruck": "1000+50*x", "von": 0, "bis": 30, "text": "ohne Zinseszins", "farbe": "blau"}],
        "marken": [{"x": 30, "y": 4322, "text": "4322 Fr."}, {"x": 14.2, "y": 2000, "text": "verdoppelt: 14 Jahre"}, {"x": 30, "y": 2500, "text": "2500 Fr."}, {"x": 0, "y": 1000, "text": "1000 Fr."}]}
CODE = {"form": "code", "text": "def suche(liste, ziel):\n    links, rechts = 0, len(liste) - 1\n    while links <= rechts:\n        mitte = (links + rechts) // 2\n        if liste[mitte] == ziel:\n            return mitte\n    return None"}
FELD = {"form": "feld", "zellen": ["2", "5", "8", "12", "16", "23", "38", "56"], "zeiger": [{"index": 0, "text": "links"}, {"index": 7, "text": "rechts"}]}
ENERGIE = {"form": "netz", "knoten": [{"id": i, "text": t} for i, t in (("z", "Glucose"), ("p", "Pyruvat"), ("l", "Laktat"), ("a", "Acetyl-CoA"), ("c", "Citratzyklus"), ("k", "Atmungskette"), ("t", "32 ATP"), ("o", "Sauerstoff"), ("w", "Wasser"))],
           "kanten": [{"von": "z", "nach": "p", "text": "Glykolyse"}, {"von": "p", "nach": "l", "text": "ohne Sauerstoff"}, {"von": "p", "nach": "a", "text": "mit Sauerstoff"}, {"von": "a", "nach": "c"}, {"von": "c", "nach": "k", "text": "NADH und FADH2"},
                      {"von": "k", "nach": "t"}, {"von": "o", "nach": "k"}, {"von": "k", "nach": "w"}]}
KISTE = {"form": "skizze", "teile": [{"art": "vieleck", "punkte": [[5, 90], [95, 90], [95, 35]], "text": "schiefe Ebene"}, {"art": "vieleck", "punkte": [[48, 50], [62, 41], [68, 51], [54, 60]], "gefuellt": True, "text": "Kiste", "farbe": "gelb"},
                                     {"art": "pfeil", "punkte": [[58, 50], [58, 80]], "text": "Gewichtskraft", "farbe": "rot"}, {"art": "pfeil", "punkte": [[58, 50], [44, 59]], "text": "Hangabtrieb", "farbe": "gelb"},
                                     {"art": "pfeil", "punkte": [[58, 50], [47, 28]], "text": "Normalkraft", "farbe": "blau"}, {"art": "pfeil", "punkte": [[62, 47], [74, 39]], "text": "Reibung"}]}
FOTO = [{"form": "tafel", "text": "Fotosynthese auf einen Blick"}, {"form": "netz", "knoten": [{"id": "s", "text": "Sonne"}, {"id": "b", "text": "Blatt"}, {"id": "z", "text": "Zucker"}, {"id": "o", "text": "Sauerstoff"}], "kanten": [{"von": "s", "nach": "b"}, {"von": "b", "nach": "z"}, {"von": "b", "nach": "o"}]},
        {"form": "formel", "text": r"6\,CO_2 + 6\,H_2O \rightarrow C_6H_{12}O_6 + 6\,O_2"}, {"form": "liste", "text": "Was es braucht", "eintraege": ["Licht", "Wasser", "Kohlendioxid", "Blattgrün"]},
        {"form": "balken", "text": "Ausbeute", "einheit": "%", "werte": [{"name": "Weizen", "wert": 1.5}, {"name": "Zuckerrohr", "wert": 3.5, "farbe": "gelb"}]}, {"form": "kasten", "text": "Aus Licht wird Zucker"}]

# Zu jedem Namen in einem Graphen: wie weit es von ihm zu jeder der drei Linien ist, und wie weit zum nächsten Namen darüber oder darunter, in Zeilenhöhen
GRAPH = """namen => { const g = [...document.querySelectorAll('#tafel > g:not(.weg)')].find(e => e.form && e.form.form === 'graph'), kasten = t => { const r = t.getBoundingClientRect(), h = +t.getAttribute('font-size') * (g.placement ? g.placement[0] : 1); return { l: r.left, r: r.right, o: (r.top + r.bottom) / 2 - .5 * h, u: (r.top + r.bottom) / 2 + .5 * h, h }; };
  const zu = (k, x, y) => Math.hypot(Math.max(k.l - x, 0, x - k.r), Math.max(k.o - y, 0, y - k.u)), M = g.getScreenCTM(), linien = [...g.querySelectorAll('path.s')].filter(p => !p.matches('.achse,.lot,.muster')).map(p => { const n = p.getTotalLength(); return Array.from({ length: 200 }, (_, i) => p.getPointAtLength(n * i / 199).matrixTransform(M)); });
  const texte = [...g.querySelectorAll('text.fest')].map(t => [t.textContent, kasten(t)]); return namen.map(n => { const k = texte.find(t => t[0] === n)[1], muster = [...g.querySelectorAll('text.fest')].find(t => t.textContent === n).parentNode.querySelector('.muster'); return { muster: muster && getComputedStyle(muster).strokeDasharray, zu: linien.map(l => Math.min(...l.map(p => zu(k, p.x, p.y)))), drin: Math.max(...linien.map(l => l.filter(p => zu(k, p.x, p.y) < .5).length)), luft: Math.min(...texte.filter(t => t[0] !== n && t[1].l < k.r && k.l < t[1].r).map(t => Math.max(t[1].o - k.u, k.o - t[1].u) / k.h), 9) }; }); }"""
# Was gerade übereinander zu lesen ist: zwei Wörter aus verschiedenen Zeichnungen (oder zwei einzeln fliegende), beide deutlich zu sehen
DOPPELT = """() => { const da = e => { let o = 1; for (let q = e; q && q.id !== 'tafel'; q = q.parentNode) o *= +getComputedStyle(q).opacity * +(q.getAttribute('opacity') ?? 1); return o; }, alle = [...document.querySelectorAll('#tafel > g:not(.weg) text')].filter(t => t.textContent.trim() && da(t) > .4 && !/1[01]0%/.test(t.style.clipPath)).map(t => { const r = t.getBoundingClientRect(), h = r.height * .24; return { t: t.textContent, g: t.closest('#tafel > g'), l: r.left + 2, r: r.right - 2, o: r.top + h, u: r.bottom - h }; });
  const aus = []; alle.forEach((a, i) => { for (const b of alle.slice(i + 1)) if ((a.g !== b.g || a.g.classList.contains('kopf')) && Math.min(a.r, b.r) - Math.max(a.l, b.l) > 3 && Math.min(a.u, b.u) - Math.max(a.o, b.o) > 3) aus.push(a.t + ' / ' + b.t); }); return aus; }"""


@pytest.fixture
def tafel(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    da = []

    def bau(*formen, titel="Ein Gedanke", **mehr):
        t = TafelImBrowser(browser, **{"breite": 1920, "hoehe": 1080, "ruhig": True} | mehr)
        da.append(t)
        t.zeichne([*([{"form": "tafel", "text": titel}] if titel else []), *formen])
        t.fertig()
        return t
    yield bau
    for t in da:
        fehler = t.fehler
        t.zu()
        assert not fehler


# -- Tafel ---------------------------------------------------------------------------------------------------------------------------------
def test_was_ein_anderes_ersetzt_liegt_nicht_auf_dem_titel(tafel):
    """Aus Anteilen werden Balken: Sie brauchen mehr Platz und wuchsen vorher in den Titel hinein, und so blieb es stehen."""
    t = tafel(ANTEILE, {"form": "kasten", "text": "34 % für die Miete", "name": "k"}, titel="Wohnen kostet ein Drittel")
    t.zeichne([BALKEN])
    t.fertig()
    s = t.sieh()
    assert s["ueber"] == [] and s["raus"] == [] and s["n"] > 16


def test_jeder_name_im_graphen_steht_bei_seiner_linie_und_keiner_klebt_am_andern(tafel):
    """"nie wiederholt" stand vorher bei der Linie von "einmal wiederholt", und dieses unter der Achse."""
    t = tafel(VERGESSEN, {"form": "kasten", "text": "56 % statt 3 % nach einer Woche"}, titel="Wer oft wiederholt, vergisst langsamer")
    for i, n in enumerate(t.pg.evaluate(GRAPH, [k["text"] for k in VERGESSEN["kurven"]])):
        assert n["drin"] <= 4 and n["luft"] > 0.3, (i, n)  # 4 von 200 Stellen der Linie: Sie streift ihn höchstens
        assert n["zu"][i] == min(n["zu"]) or n["muster"] and (n["muster"] != "none") == (i == 2), (i, n)  # wo sich alle drei an der Achse treffen, sagt das Stück Linie davor, welche gemeint ist
    assert t.pg.evaluate("[...document.querySelectorAll('#tafel path.s')].filter(p => p.matches('.gestrichelt:not(.muster)')).map(p => getComputedStyle(p).strokeDasharray !== 'none')") == [True]  # fertig gezogen war sie vorher nicht mehr gestrichelt
    t = tafel(ZINS, {"form": "formel", "text": r"1000 \cdot 1{,}05^{30} \approx 4322"}, titel="Bei 5 % vervierfacht sich Geld in 30 Jahren")
    for i, n in enumerate(t.pg.evaluate(GRAPH, ["mit Zinseszins", "ohne Zinseszins"])):
        assert n["zu"][i] == min(n["zu"]) and n["drin"] <= 4 and n["luft"] > 0.3, (i, n)


def test_code_steht_in_einer_groesse_und_balken_sind_keine_eier(tafel):
    t = tafel(CODE, FELD)
    assert len(set(t.pg.evaluate("[...document.querySelectorAll('#tafel text.code:not(.matt)')].map(e => (+e.getAttribute('font-size')).toFixed(2))"))) == 1
    t = tafel(BALKEN)
    for b, h, rx, ry in t.pg.evaluate("[...document.querySelectorAll('#tafel rect.balken')].map(e => ['width', 'height', 'rx', 'ry'].map(n => +(e.getAttribute(n) ?? e.getAttribute('rx'))))"):
        assert min(rx, b / 2) == pytest.approx(min(ry, h / 2), abs=0.05) and b >= 0.2 * h
    assert not [z for z in t.pg.evaluate("[...document.querySelectorAll('#tafel text')].map(e => e.textContent)") if z.endswith("…")]


def test_jeder_teil_eines_ganzen_hat_seine_eigene_farbe(tafel):
    t = tafel(ANTEILE)
    farben = t.pg.evaluate("[...document.querySelectorAll('#tafel path.ring')].map(e => getComputedStyle(e).stroke + ' ' + e.getAttribute('opacity'))")
    assert len(farben) == 7 == len(set(farben))


def test_kein_wort_liegt_auf_einer_pfeilspitze_oder_einem_fremden_weg(tafel):
    t = tafel(KISTE, {"form": "formel", "text": r"F_H = m \cdot g \cdot \sin\alpha"}, titel="Die Hangabtriebskraft zieht nach unten")
    drauf = """w => { const M = document.querySelector('#tafel > g').getScreenCTM(), texte = [...document.querySelectorAll('#tafel ' + w.text)].map(t => [t, t.getBoundingClientRect()]).filter(q => q[1].width); return [...document.querySelectorAll('#tafel ' + w.linie)].flatMap(p => {
      const n = p.getTotalLength(), l = Array.from({ length: 400 }, (_, i) => p.getPointAtLength(n * i / 399).matrixTransform(M)); return texte.filter(([t, r]) => l.filter(q => q.x > r.left - 3 && q.x < r.right + 3 && q.y > r.top + r.height * .1 && q.y < r.bottom - r.height * .1).length).map(([t]) => t.textContent); }); }"""
    spitzen = t.pg.evaluate("[...document.querySelectorAll('#tafel path.s')].filter(p => (p.getAttribute('d').match(/L/g) || []).length === 2 && !/Z/.test(p.getAttribute('d'))).map((p, i) => { p.classList.add('spitze-probe'); return i; })")
    assert len(spitzen) == 4 and t.pg.evaluate(drauf, {"text": "text.fest", "linie": "path.spitze-probe"}) == []
    t = tafel(ENERGIE, titel="Vom Zucker zur Energie")
    assert t.pg.evaluate(drauf, {"text": "text.klein.hof", "linie": "path.weg-linie.s"}) == []


@pytest.fixture
def gestellt(browser, monkeypatch, tmp_path):  # noqa: F811
    """Eine Tafel mit gestellter Uhr, Bild für Bild."""
    from morph.overlay import stage
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    echt = stage.page
    monkeypatch.setattr(stage, "page", lambda *a: echt(*a).replace('<script type="module">', f'<script>{UHR}</script><script type="module">', 1))

    class Gestellt(TafelImBrowser):
        def warte(self, ms):
            self.pg.evaluate(f"window.weiter ? weiter({ms}, 33) : 0")
            self.erledige()

        def fertig(self, ms=60000):
            self.nr += 1
            self.pg.evaluate(f"window.befehl({{ art: 'fertig', nr: {self.nr} }})")
            for _ in range(400):
                if self.da >= self.nr:
                    break
                self.warte(100)
            self.warte(600)
    t = Gestellt(browser, breite=1920, hoehe=1080)
    yield t
    fehler = t.fehler
    t.zu()
    assert not fehler


def test_ordnet_sich_die_tafel_um_liest_man_nie_zwei_dinge_uebereinander(gestellt):
    """Vorher zog die Formel quer über Netz und Balken, und eine Titelzeile durch die andere."""
    t = gestellt
    t.zeichne(FOTO)
    t.fertig()
    plan = lambda: t.pg.evaluate("document.querySelector('.brett').layout && document.querySelector('.brett').layout.jetzt")  # noqa: E731
    t.fass()
    x, y = t.place
    plaene, doppelt = set(), []
    for i in range(1, 40):
        t.mouse(x - 10 * i, y + 7 * i)
        t.warte(33)
        plaene.add(plan())
        doppelt.append(tuple(t.pg.evaluate(DOPPELT)))
    t.lass()
    assert len(plaene) > 1
    assert sum(map(bool, doppelt)) <= 2, [d for d in doppelt if d]  # im ersten Bild steht noch alles, wo es war


# Zeichnungen derselben Tafel, die übereinander liegen und beide deutlich zu sehen sind, auch eine, die gerade geht
FORMEN = """() => { const alle = [...document.querySelectorAll('#tafel > g')].filter(g => g.form && g.form.form !== 'tafel' && +getComputedStyle(g).opacity > .4).map(g => [g.form.form, g.getBoundingClientRect()]);
  return alle.flatMap(([a, p], i) => alle.slice(i + 1).filter(([, q]) => Math.min(p.right, q.right) - Math.max(p.left, q.left) > 12 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 12).map(([b]) => a + ' / ' + b)); }"""


def test_was_ersetzt_wird_geht_bevor_das_uebrige_an_seinen_platz_gleitet(gestellt):
    """Das Übrige stand schon voll an seinem neuen Platz, während das Alte dort noch zu sehen war: Eine Fünftelsekunde lang lag die Liste auf dem Netz."""
    t = gestellt
    netz, _, liste, _, kasten = FOTO[1:]
    t.zeichne([FOTO[0], {**netz, "name": "n"}, {**liste, "name": "l"}, {**kasten, "name": "k"}])
    t.fertig()
    for neu in ([{"form": "code", "name": "n", "text": "def f(x):\n    if x > 0:\n        return x\n    return -x"}],
                [{"form": "tabelle", "name": "n", "zeilen": [["", "Bern", "Basel"], ["Miete", "1850", "2350"], ["Weg", "32 Minuten", "18 Minuten"]]}, {"form": "liste", "name": "k", "eintraege": ["eins", "zwei", "drei", "vier"]}]):
        gelesen = []
        for f in neu:  # auch zweimal kurz nacheinander
            t.zeichne([f])
            for _ in range(5 if f is not neu[-1] else 40):
                t.warte(33)
                gelesen.append(t.pg.evaluate(FORMEN))
        assert not any(gelesen), [(33 * (i + 1), g) for i, g in enumerate(gelesen) if g]
        t.fertig()
        assert t.pg.evaluate("[...document.querySelectorAll('#tafel > g:not(.weg)')].filter(g => +getComputedStyle(g).opacity < 1).length") == 0  # nichts bleibt unsichtbar stehen


# -- Karten, Zettel, Helfer ---------------------------------------------------------------------------------------------------------------------
LANG = "\n".join(f"Absatz {i}: " + "Die Zelle gewinnt Energie, indem sie Zucker in kleinen Schritten abbaut und dabei Elektronen weiterreicht. " * 2 for i in range(1, 9))
HELFER = [{"name": f"Helfer {i}", "zustand": z, "text": t} for i, (z, t) in enumerate((("arbeitet", "liest die Preise der Zugverbindungen nach Bern und vergleicht"), ("wartet", "braucht Ihr Ja für den Kauf"), ("fertig", "hat die Wohnung gefunden"), ("fehler", "Seite antwortet nicht"), ("arbeitet", "sucht weiter")), 1)]
ZETTEL = [{"name": "heute", "titel": "Heute", "art": "haken", "eintraege": [{"text": "Milch und Brot", "ok": True}, {"text": "Zug nach Bern buchen"}]}, {"name": "ein", "titel": "Einkaufen", "art": "punkte", "eintraege": [{"text": t} for t in "Mehl Butter Eier Zucker Vanille Hefe Salz Rahm Käse Birnen".split()]}]


def flaeche(a, b): return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def test_mit_sehr_grosser_schrift_wird_die_lange_karte_breit_statt_schmal_und_gekappt(auf):  # noqa: F811
    """Vorher blieb sie 567 Pixel breit, mit drei Spalten zu drei Wörtern, und 684 Zeichen fehlten."""
    s = auf(breite=1366, hoehe=768)
    s.send(art="bedienung", figur=1, schrift=1.3)
    s.karte(inhalt=LANG)
    s.steht()
    l, _, r, _ = s.kasten("#karte")
    assert r - l > 1000 and not s.js("document.getElementById('karte').classList.contains('gekappt')")


def test_weder_figur_noch_helfer_liegen_auf_dem_merkzettel(auf):  # noqa: F811
    s = auf(breite=1366, hoehe=768, platz=None)
    s.send(art="bedienung", figur=1, schrift=1.3)
    s.send(art="zettel", an=True, zettel=ZETTEL)
    s.send(art="chips", chips=HELFER)
    s.warte(700)
    s.steht()
    zettel, chips = s.kasten("#zettel"), s.js("[...document.querySelectorAll('.chip')].map(e => { const r = e.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.top)]; })")
    assert flaeche(zettel, s.kasten("#chips")) == 0
    assert len({o for _, o in chips}) == 2 and {l for l, _ in chips[3:]} <= {l for l, _ in chips[:3]}  # in Spalten: Die zweite Reihe steht unter der ersten
    s.karte()
    s.steht()
    x, y = s.figure()
    assert flaeche(s.kasten("#zettel"), [x - 40, y - 34, x + 40, y + 34]) == 0 and flaeche(s.kasten("#zettel"), s.kasten("#karte")) == 0


@pytest.mark.parametrize("breite,hoehe,schrift,punkte,helfer,lang", [(1366, 768, 1.3, 4, 5, False), (1366, 768, 1, 4, 8, False), (1920, 1080, 1, 18, 0, True), (1366, 768, 1.3, 18, 0, True)])
def test_auch_die_karte_liegt_nicht_auf_dem_merkzettel(auf, breite, hoehe, schrift, punkte, helfer, lang):  # noqa: F811
    """Vorher zählte nur die Figur: Sass sie selbst nicht auf dem Zettel, blieb die Karte dort liegen und verdeckte drei von vier Punkten halb."""
    s = auf(breite=breite, hoehe=hoehe, platz=None)
    s.send(art="bedienung", figur=1, schrift=schrift)
    s.send(art="zettel", an=True, zettel=[{"name": "heute", "titel": "Heute", "art": "haken", "eintraege": [{"text": f"Punkt {i} auf der Liste"} for i in range(punkte)]}])
    if helfer:
        s.send(art="chips", chips=[{"name": f"Helfer {i}", "zustand": "arbeitet", "text": "liest die Preise der Zugverbindungen nach Bern"} for i in range(helfer)])
    s.warte(700)
    s.karte(**({"inhalt": LANG} if lang else {}))
    s.steht()
    s.warte(400)
    deckt = lambda: float(s.js("getComputedStyle(document.getElementById('zettel')).opacity"))  # noqa: E731
    (x, y), karte = s.figure(), s.kasten("#karte")
    assert flaeche(karte, [x - 40, y - 34, x + 40, y + 34]) == 0
    if breite == 1366 and lang:  # zu breit für beides: Dann tritt der Zettel zurück, solange die Karte fragt
        assert deckt() < 0.2
    else:
        assert flaeche(s.kasten("#zettel"), karte) == 0 and flaeche(s.kasten("#chips"), karte) == 0 and deckt() == 1
    s.send(art="karte_weg")
    s.warte(500)
    assert deckt() == 1


def test_sehr_grosse_schrift_gilt_auch_fuer_helfer_untertitel_und_uebungskarte(auf):  # noqa: F811
    s = auf()
    gross = lambda: s.js("['.chip span', '#prompt', '#rx-uebt header b', '#rx-uebt small', '#rx-pille b', '#stoppuhr', '#arbeitsschild'].map(q => parseFloat(getComputedStyle(document.querySelector(q)).fontSize))")  # noqa: E731
    s.send(art="chips", chips=HELFER)
    vorher = gross()
    s.send(art="bedienung", figur=1, schrift=1.3)
    assert gross() == [pytest.approx(1.3 * v, abs=0.1) for v in vorher]


def test_das_bild_der_lupe_laeuft_am_rand_in_die_seite_aus(auf):  # noqa: F811
    """Vorher hörte es mitten in einem Buchstaben auf, mit dem Grau der Tafel dahinter."""
    s = auf(ruhig=True)
    m = marke()
    m["lupe"]["bild"] = bild(farbe=(240, 230, 210))
    zeig(s, m)
    assert s.js(KASTEN)[0]["da"] and s.js("getComputedStyle(document.querySelector('.lupe')).backgroundColor") == "rgb(240, 230, 210)"
    assert "gradient" in s.js("(e => getComputedStyle(e).maskImage || getComputedStyle(e).webkitMaskImage)(document.querySelector('.lupe img'))")
