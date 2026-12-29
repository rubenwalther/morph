"""Das erste Bild der App und der Augenblick zwischen zwei Seiten, mit der echten Seite in einem echten Browser: Nichts schlägt um, und im kleinsten Fenster sieht man, was zu tun ist.
Ohne Browser übersprungen. Die Ebenen darunter (Fenster, Rahmen): test_fensterfarbe.py."""
import pytest

import qt_attrappe
from morph.app import app_window as f, window_colour as ff
from morph.common import configuration, texts
from test_app_seiten import browser, seite  # noqa: F401

GRUND = "(()=>{const z=e=>getComputedStyle(e).backgroundColor;return [z(document.documentElement),z(document.body)]})()"


@pytest.fixture
def app(monkeypatch, tmp_path, browser):  # noqa: F811
    """baue(ton, schrift, sprache, ziel) -> (Schleife, Fenster, Seite): das echte app_window.py; die App hat der Seite noch nicht geantwortet."""
    auf = []

    def baue(ton="dunkel", schrift=1.0, sprache="de", ziel=""):
        for n in ("einstellungen.toml", "regeln.toml"):
            (tmp_path / n).write_text((configuration.ROOT / n).read_text(encoding="utf-8"), encoding="utf-8")
        for wo, was, wert in (("ohr", "sprache", sprache), ("buehne", "aussehen", ton), ("buehne", "schrift", schrift)):
            configuration.save_value(tmp_path / "einstellungen.toml", wo, was, wert)
        monkeypatch.setattr(configuration, "ROOT", tmp_path)
        texts.set_language(sprache)
        s, w = qt_attrappe.lade(monkeypatch, browser), []
        v = f.Mediator(lambda art, daten: False, lambda was, n: w[0].fit_to_page(n["seite"]) if was == "seite" else None, configuration.read_leniently, lambda ms, tut: s.in_ms(ms, tut), lambda: "Kiwi")
        if ziel:
            v.show(ziel)
        w.append(f.build_window(v, lambda: "x"))
        w[0].vermittler = v
        w[0].show()
        auf.append(s.fenster.pg)
        return s, w[0], s.fenster.pg
    yield baue
    texts.set_language("de")
    for pg in auf:
        pg.close()


@pytest.mark.parametrize("ton", ["dunkel", "hell", "klassisch"])
def test_das_erste_bild_stimmt_und_danach_schlaegt_nichts_um(app, ton):
    s, w, pg = app(ton, 1.3, "en")
    pg.evaluate("window.war=[];new MutationObserver(l=>l.forEach(x=>war.push(x.attributeName))).observe(document.documentElement,{attributes:true,attributeFilter:['data-tafel','lang']});0")
    vorher = pg.evaluate("[document.documentElement.dataset.tafel,document.documentElement.lang,document.querySelector('h1').textContent,getComputedStyle(document.documentElement).getPropertyValue('--schrift')]")
    assert vorher == ["hell" if ton == "hell" else "dunkel", "en", "One moment", "1.3"]
    n = int(ff.BACKGROUND[ff.tone_of(ton)][1:3], 16)
    assert pg.evaluate(GRUND) == [f"rgb({n}, {n}, {n})"] * 2 and w.page.reason == ff.BACKGROUND[ff.tone_of(ton)] and pg.evaluate("innerWidth") == 676  # die Grösse stimmt auch schon
    s.laufe(s=.5)
    assert pg.evaluate("[document.documentElement.dataset.tafel,document.documentElement.lang,document.querySelector('h1').textContent,getComputedStyle(document.documentElement).getPropertyValue('--schrift')]") == vorher
    assert pg.evaluate("APP.state.values['buehne.aussehen']") == ton and not pg.fehler


def test_wer_das_protokoll_will_sieht_nie_die_startseite(app):
    s, w, pg = app(ziel="protokoll")
    assert pg.inner_text("h1") == "Protokoll" and w.width() == 940
    s.laufe(s=.4)
    assert pg.inner_text("h1") == "Protokoll" and [z for z in pg.zeilen if '"art":"seite"' in z] == ['APP:{"art":"seite","seite":"protokoll","rubrik":""}'] and not pg.fehler


def test_die_naechste_seite_steht_nie_im_alten_fenster(app):
    s, w, pg = app()
    s.laufe(s=.4)
    zu_sehen = "[innerWidth,...['main','header'].map(e=>getComputedStyle(document.querySelector(e)).opacity)]"
    assert pg.evaluate(f"document.querySelector('#kopf .rund').click(),{zu_sehen}") == [520, "0", "0"]  # bevor das Fenster davon weiss
    assert s.laufe(lambda: pg.evaluate(zu_sehen) == [940, "1", "1"], 5)
    pg.click(".leise:last-child")  # das Protokoll ist gleich gross: Da verschwindet nichts
    assert pg.evaluate("document.body.className") == "" and pg.inner_text("h1") == "Protokoll"
    s.laufe(s=.3)
    w.setWindowState(2)  # gross: Es bleibt gross, also gibt es nichts abzuwarten
    s.laufe(s=.2)
    pg.evaluate("APP.show('start');0")
    assert pg.evaluate("document.body.className") == ""
    assert pg.evaluate("nachricht({art:'masse',soll:{start:[520,580],zuletzt:[700,700]}}),APP.show('zuletzt'),document.body.className") == "gleich"  # und bleibt die neue Grösse aus, geht es trotzdem weiter
    pg.wait_for_timeout(300)
    assert pg.evaluate("document.body.className") == "" and not pg.fehler


def test_nach_dem_schlaf_laedt_sie_wirklich_neu(app):
    """Die Adresse ist dann vielleicht dieselbe wie vorher. Stünde der Ort im Anker, bliebe sie stehen, und nach 25 s gälte sie als stumm."""
    s, w, pg = app("hell")
    s.laufe(s=.4)
    pg.evaluate("window.alt=1")
    w.hide()
    w._unload()
    w.present()
    assert s.laufe(lambda: pg.evaluate("window.bereit===true&&!window.alt"), 10) and not pg.fehler


@pytest.mark.parametrize("vorher, ziel, breit, titel", [("einstellungen", "", 520, "Einen Moment"), ("start", "protokoll", 940, "Protokoll")])
def test_nach_dem_schlaf_steht_schon_das_erste_bild_im_passenden_fenster(app, vorher, ziel, breit, titel):
    """Er schloss es bei den Einstellungen, oder er will jetzt das Protokoll: Die Seite steht nie zuerst im Fenster von vorhin."""
    s, w, pg = app("hell")
    w.present()
    s.laufe(s=.4)
    pg.evaluate(f"APP.show('{vorher}');0")
    s.laufe(s=.4)
    w.hide()
    w._unload()
    if ziel:
        w.vermittler.show(ziel)
    w.present()
    bild = "[innerWidth,document.querySelector('h1').textContent,document.body.className]"
    assert pg.evaluate(bild) == [breit, titel, ""]
    s.laufe(s=.4)
    assert pg.evaluate(bild) == [breit, titel, ""] and not pg.fehler


def test_eine_meldung_nutzt_die_breite_und_der_satz_ist_nie_halb_zu_sehen(browser):  # noqa: F811
    pg = seite(browser, "start", "", 380, 400)
    lang = "Vergleiche die Preise der drei günstigsten Flüge nach Lissabon und schreib sie mit allen Gebühren in die Tabelle"
    pg.evaluate("t=>{nachricht({art:'meldung',text:t,rot:true});nachricht({art:'lage',zustand:'denkt',tut:t,schritt:t})}", lang)
    pg.wait_for_timeout(200)
    assert pg.evaluate("document.getElementById('meldung').offsetWidth") >= 330
    assert pg.evaluate("(()=>{const p=document.querySelector('.satz p').getBoundingClientRect(),s=document.querySelector('.sagt').getBoundingClientRect();return p.bottom<=s.bottom+1&&p.height>=40})()")
    pg.close()


@pytest.mark.parametrize("schrift", [1, 1.3])
def test_im_kleinsten_fenster_sieht_man_was_zu_tun_ist(browser, schrift):  # noqa: F811
    b, h = f.window_size("mindestens", schrift, (1920, 1040))
    ganz = "(q=>{const e=document.querySelector(q),r=e.getBoundingClientRect(),l=document.querySelector('.links')?.getBoundingClientRect()||{bottom:innerHeight};return r.height>0&&r.top>=0&&r.bottom<=Math.min(l.bottom,innerHeight)+1})"
    for schritt, was in (("hallo", ".tastatur .hier"), ("name", "input.gross"), ("anrede", "label.gross"), ("auftrag", ".wahl"), ("nie", ".nie li")):
        pg = seite(browser, "einrichten", f"schrift={schrift}&schritt={schritt}", b, h)
        assert pg.evaluate(f"{ganz}('{was}')"), schritt
        assert not pg.fehler
        pg.close()
    for sprache in ("de", "en"):
        pg = seite(browser, "protokoll", f"schrift={schrift}&sprache={sprache}", b, h)
        assert pg.evaluate(f"{ganz}('.voll>.pille')") and pg.evaluate("(e=>e.scrollHeight<=e.clientHeight+1)(document.querySelector('.voll:not(button)'))"), sprache
        pg.close()
