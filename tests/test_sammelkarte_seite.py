"""Die Sammelkarte auf der echten Seite der Bühne, mit dem echten Fang und den echten Daten (web/sammelkarte/, collection_card.py): Passt sie, nehmen ihre Knöpfe nur echte Klicks, und zeigt sie nie etwas anderes, als
das Hauptprogramm weiss? Ihr Aussehen kommt aus dem Entwurf; was hier steht, ist die Naht dazu."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.common import texts  # noqa: E402
from morph.safety.collection_card import CLICK, Item, Collection  # noqa: E402

from test_alltag import bau, fertig  # noqa: E402,F401
from test_karten_wichtig import sprich  # noqa: E402
from test_papierkorb import loesch, pc  # noqa: E402,F401

BOESE = "<img src=x onerror=window.kaputt=1>.png"
GETARNT = "Rechnung\u202egnp.exe"


def sammle(gruppen): return Collection("papierkorb", tuple(Item(n, g, 2_000_000) for g, ns in gruppen.items() for n in ns))
def viele(n): return sammle({"Alte Screenshots": [f"Screenshot {i}.png" for i in range(n * 3 // 5)], "Installer": [f"Setup {i}.exe" for i in range(n // 5)], "Doppelte Downloads": [f"Rechnung {i} (1).pdf" for i in range(n - n * 3 // 5 - n // 5)]})
def nachrichten(n, mal=4): return Collection("nachrichten", tuple(Item(f"Person {i}", text="Ich komme heute etwas später, fangt ruhig schon an. " * mal) for i in range(n)))


@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as p:
        try:
            br = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as e:  # noqa: BLE001 (kein Chromium geladen)
            pytest.skip(f"kein Browser: {str(e)[:80]}")
        yield br
        br.close()


@pytest.fixture
def seite(browser):
    from buehne_im_browser import ImBrowser
    offen = []

    def neu(s, breite=1280, hoehe=720, ruhig=True, reif=True, **kw):
        x = ImBrowser(browser, breite, hoehe, ruhig=ruhig, ohne_grafik=True, **kw)
        offen.append(x)
        x.zeige = lambda s, gehoert="", **mehr: x.karte(texts.card_sentence(s.action()), "Downloads", s.content(), sammlung={**s.data(), "sagen": {"muster": texts.T("sammel.sagen", a="{a}", b="{b}", c="{c}"), "bsp": s.example()}, **({"gehoert": gehoert} if gehoert else {})},
                                                        hinweis=texts.T("karte.hinweis_stimme", taste="rechte Umschalttaste"), **mehr)
        x.tu = lambda tu, **mehr: x.send(art="sammlung", tu=tu, id=s.id, **mehr)
        x.lage = lambda: x.js("SAMMELKARTE.state()")
        x.nr = x.zeige(s)
        if reif:
            x.bis("SAMMELKARTE.state().isReady")
            x.warte(60)
        return x
    yield neu
    for x in offen:
        assert not x.fehler
        x.zu()


def mitte(x, wahl):
    l, o, r, u = x.kasten(wahl)
    return (l + r) / 2, (o + u) / 2


# -- Passt sie? ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("was", [viele(3), viele(34), viele(400), sammle({f"Gruppe {g}": [f"{g} {i} {'langer Name ' * 6}.png" for i in range(9)] for g in range(8)}), nachrichten(3), nachrichten(12)], ids=["3", "34", "400", "acht Gruppen", "Nachrichten", "zwölf Nachrichten"])
@pytest.mark.parametrize("breite, hoehe, schrift", [(1920, 1032, 1.0), (1280, 720, 1.0), (1024, 600, 1.0), (1536, 816, 1.3)])
def test_sie_steht_neben_ihm_deckt_hoechstens_den_halben_bildschirm_und_die_knoepfe_sind_da(seite, was, breite, hoehe, schrift):
    x = seite(was, breite, hoehe, werte={"buehne": {"schrift": schrift}})
    l, o, r, u = x.kasten(".sk-karte")
    assert l >= 0 and o >= 0 and r <= breite and u <= hoehe and r - l <= max(breite / 2, 340) + 1 and u - o <= hoehe / 2 + 1 and not x.stoert()
    assert {"ja", "nein"} <= set(x.knoepfe()) and x.kasten("#karte") == [l, o, r, u] and x.js("getComputedStyle(document.getElementById('karte')).visibility") == "hidden"
    ja = x.kasten(".sk-ja")
    assert o <= ja[1] and ja[3] <= u


def test_ein_name_wird_nie_zu_code_und_was_er_versteckt_ist_zu_sehen(seite):
    s = Collection("papierkorb", (Item(BOESE, "<b>x</b>", 5), Item(GETARNT, "<b>x</b>", 5), Item("c</script><script>window.kaputt=1</script>.txt", "<b>x</b>", 5)))
    x = seite(s)
    x.warte(100)
    text = x.js("document.querySelector('.sk-karte').innerText")
    assert x.js("[window.kaputt === undefined, document.querySelectorAll('.sk-karte img, .sk-karte script').length]") == [True, 0] and BOESE in text.replace("\n", "") and "U+202E" in text
    y = seite(Collection("nachrichten", (Item("<i>Lea</i>", text="<img src=x onerror=window.kaputt=1> hoi"), Item("Tom", text="x"))))
    assert y.js("[window.kaputt === undefined, document.querySelectorAll('.sk-karte img').length, document.querySelector('.sk-karte').innerText.includes('<i>Lea</i>')]") == [True, 0, True]


# -- Wer drückt? ------------------------------------------------------------------------------------------------------------------------------------
def test_ja_zaehlt_erst_wenn_sie_steht_und_nur_aus_seiner_hand(seite):
    x = seite(viele(34), reif=False)
    ja = mitte(x, ".sk-ja")
    assert "ja" not in x.knoepfe()
    x.click(*ja)
    assert not x.tat  # sie ging eben erst auf: Der Klick galt dem Fenster darunter
    x.bis("SAMMELKARTE.state().isReady")
    x.geh(300, 300)
    x.warte(900)
    x.click(*ja, echt=False)  # Morph selbst
    assert not x.tat and x.lage()["phase"] == "fragt"
    x.js("document.querySelector('.sk-ja').click(); document.querySelector('.sk-g').click(); document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'})); 0")  # und auf der Seite selbst hört sie auf nichts
    assert not x.tat and x.lage()["phase"] == "fragt" and not x.js("!!document.querySelector('.sk-auf')")
    x.fang._fed_in = -1e9
    x.click(ja[0] - 40, ja[1] + 3)  # nicht genau dorthin, wo die Maus schon ruhte, als sie aufging (ClickCatcher.RESTS_S)
    assert x.tat == [{"was": "ja", "karte": x.nr}]


def test_aufklappen_einen_eintrag_herausnehmen_und_erst_wenn_beide_seiten_dasselbe_wissen_gibt_es_ein_ja(seite):
    s = viele(34)
    x = seite(s)
    x.click(*mitte(x, ".sk-g"))
    x.bis("!!document.querySelector('.sk-auf .sk-z')")
    x.bis("SAMMELKARTE.state().isReady")
    assert x.tat == [{"was": "sammel", "id": "gruppe:g0"}]
    x.click(*mitte(x, "#sk-z-1"))
    assert x.tat[-1] == {"was": "posten", "id": "1", "karte": x.nr} and x.lage()["count"] == 34  # noch weiss es nur die Seite
    s.click(CLICK + "1")
    x.tu("posten", ids=s.numbers())
    x.bis("SAMMELKARTE.state().count === 33 && document.querySelector('#sk-z-1').classList.contains('sk-bleibt')")
    x.geh(*mitte(x, ".sk-ja"))
    x.warte(60)
    assert "ja" in x.knoepfe()
    x.js("SAMMELKARTE.click('zeile:2')")  # zeigte sie je etwas anderes als das Hauptprogramm weiss
    x.stell(10, 10)
    x.warte(30)
    assert "ja" not in x.knoepfe()
    x.tu("posten", ids=s.numbers())
    x.warte(60)
    assert "ja" in x.knoepfe() and x.lage()["ids"] == [str(n) for n in s.numbers()]


def test_kein_klick_auf_die_eigene_karte_landet_im_fenster_darunter(seite):
    """Er klappt eine Gruppe auf, das Ja rückt und gilt einen Augenblick nicht."""
    x = seite(viele(34))
    x.click(*mitte(x, ".sk-g"))
    vorher = x.durch
    x.click(*mitte(x, ".sk-ja"))
    assert x.durch == vorher and not any(t["was"] == "ja" for t in x.tat)


# -- "Ja, ausser die PDFs" --------------------------------------------------------------------------------------------------------------------------------
def test_ausnehmen_zeigt_was_er_verstand_und_die_neue_zahl(seite):
    s = viele(34)
    x = seite(s)
    for wie, satz, rest in (("nochmal", "Ja, ausser die PDFs von letzter Woche", 26), ("los", "Ja, ausser die Installer", 20)):
        g = s.take_out(satz)
        assert g[0] == wie
        s = g[1]
        x.zeige(s, gehoert=satz, **({"sekunden": 1.2} if wie == "los" else {}))
        x.bis(f"SAMMELKARTE.state().count === {rest}")
        assert satz in x.js("document.querySelector('.sk-karte').innerText") and len(x.lage()["ids"]) == rest
        assert x.lage()["phase"] == ("fragt" if wie == "nochmal" else "gehoert")


def test_warum_sein_ja_nicht_zaehlte_steht_auf_der_karte_auch_auf_einem_niedrigen_schirm(seite):
    s = viele(400)
    x = seite(s, 1280, 640)
    x.zeige(s, warum="Am PC redet gerade Chrome mit.")
    l, o, r, u = x.kasten(".sk-hinweis")
    assert "Chrome" in x.js("document.querySelector('.sk-hinweis').innerText") and x.kasten(".sk-karte")[1] <= o < u <= x.kasten(".sk-ja")[1] and x.kasten(".sk-karte")[3] - x.kasten(".sk-karte")[1] <= 321


# -- Danach -------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ruhig", [True, False])
def test_nach_dem_ja_bleibt_sie_bis_alles_getan_ist_und_rueckgaengig_ist_ein_klick(seite, ruhig):
    s, satz = viele(34), "34 Dateien in den Papierkorb gelegt. Das lässt sich alles wieder zurückholen."
    x = seite(s, ruhig=ruhig)
    x.tu("los", ids=s.numbers())
    x.send(art="karte_weg")
    assert x.lage()["phase"] == "laeuft" and not x.js("document.getElementById('karte').classList.contains('da')")
    x.tu("weiter", ids=s.numbers()[:20])
    x.tu("weiter", ids=s.numbers()[20:])
    x.tu("fertig", anzahl=34, rueckgaengig=True, abgebrochen=False, satz=satz)
    x.send(art="sage", text=satz)  # dasselbe steht schon da
    x.bis("SAMMELKARTE.state().phase === 'fertig' && !!document.querySelector('.sk-pille.sk-da button')")
    assert not x.js("document.getElementById('blase').classList.contains('da')") and "34 Dateien im Papierkorb" in x.js("document.querySelector('.sk-pille').innerText")
    x.send(art="sage", text="Sonst noch etwas?")
    x.steht()
    b, p = x.kasten("#blase"), x.kasten(".sk-pille")
    assert x.js("document.getElementById('blase').classList.contains('da')") and (b[2] <= p[0] or p[2] <= b[0] or b[3] <= p[1] or p[3] <= b[1])  # daneben, nicht darauf
    x.warte(450)
    x.click(*mitte(x, ".sk-pille button"))
    assert x.tat == [{"was": "zurueck"}]
    x.tu("zurueck", ids=s.numbers())
    x.bis("SAMMELKARTE.state().phase === 'fertig' && document.querySelector('.sk-pille').innerText.includes('zurückgeholt')", 9000)


def test_was_liegen_blieb_steht_da_und_nach_stopp_auch(seite):
    s = viele(34)
    x = seite(s)
    x.tu("los", ids=s.numbers())
    x.send(art="karte_weg")
    x.tu("weiter", ids=s.numbers()[:12])
    x.click(*mitte(x, ".sk-anhalten"))
    x.warte(420)
    x.click(*mitte(x, ".sk-anhalten"))
    assert x.tat == [{"was": "halt"}]
    x.tu("fertig", anzahl=12, rueckgaengig=True, abgebrochen=True)
    x.bis("!!document.querySelector('.sk-pille.sk-da')")
    assert "12 im Papierkorb, 22 bleiben" in x.js("document.querySelector('.sk-pille').innerText")


def test_nein_schliesst_sie_und_die_naechste_gewoehnliche_karte_ist_wie_immer(seite):
    x = seite(viele(3))
    x.send(art="karte_weg")
    assert x.lage()["phase"] == "zu"
    x.tu("fertig", anzahl=0, rueckgaengig=False, abgebrochen=True)  # kommt auch dann, und tut nichts
    assert x.lage()["phase"] == "zu"
    n = x.karte()
    x.warte(700)
    x.stell(5, 5)
    l, o, r, u = x.kasten("#karte")
    assert r - l > 400 and u - o > 150 and x.js("getComputedStyle(document.getElementById('karte')).visibility") == "visible" and not x.js("document.getElementById('karte').classList.contains('sammlung')")
    x.click(*mitte(x, "#karte .knopf.ja"))
    assert x.tat == [{"was": "ja", "karte": n}]


def test_eine_neu_gestartete_buehne_zeigt_sie_wie_vorher(seite):
    s = viele(34)
    s = s.take_out("Ja, ausser die PDFs von letzter Woche")[1]
    x = seite(s)
    assert x.lage()["count"] == 26 and len(x.lage()["ids"]) == 26 and "ja" in x.knoepfe()


def test_kann_die_seite_sie_nicht_zeichnen_steht_alles_auf_der_gewoehnlichen_karte(seite):
    x = seite(viele(3))
    x.js("SAMMELKARTE.show = () => { throw new TypeError('x'); }; 0")
    x.zeige(viele(5))
    assert "Setup 0.exe" in x.js("document.getElementById('ki').textContent") and x.js("getComputedStyle(document.getElementById('karte')).visibility") == "visible"
    assert x.fehler == ["Sammelkarte: TypeError"]
    x.fehler.clear()


def test_was_das_hauptprogramm_wirklich_sendet_versteht_die_seite_von_der_karte_bis_zum_zurueckholen(seite, pc):  # noqa: F811
    d = loesch(pc())
    sprich(d, "Ja, ausser die PDFs", vor=0.0)
    fertig(d)
    sprich(d, "Morph, mach das rückgängig")
    fertig(d)
    post, x = [p for p in d.stage.post if p["art"] in ("karte", "karte_weg", "sammlung", "sage")], seite(viele(3))
    x.send(art="karte_weg")
    gesehen = []
    for p in post:
        x._sende(x.karten._give_number(p) if p["art"] == "karte" else p)
        if p["art"] == "karte" or p.get("tu") in ("fertig", "zurueck"):
            x.bis("SAMMELKARTE.state().inAir === 0")
            x.warte(700)
            gesehen.append(x.js("[...document.querySelectorAll('.sk-karte.sk-da,.sk-pille.sk-da')].map(e => e.innerText.replace(/\\s+/g, ' ')).join(' / ')"))
    assert len(gesehen) == 4 and gesehen[0].startswith("7 Dateien in den Papierkorb? Downloads,") and "Ja, alle 7" in gesehen[0]
    assert gesehen[1].startswith("5 Dateien in den Papierkorb?") and "2 bleiben" in gesehen[1] and "„Ja, ausser die PDFs“ Geht gleich los." in gesehen[1]
    assert gesehen[2] == "5 Dateien im Papierkorb Rückgängig" and gesehen[3] == "5 Dateien zurückgeholt"
