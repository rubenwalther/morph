"""Der Merkzettel spielt mit: abhaken und streichen ohne Claude, abarbeiten lassen, "Punkt 2", und nie zwei Zettel mit denselben Schritten."""
import json
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import konfig
from dirigent.dauer import Dauerauftrag
from dirigent.zettel import EIGEN, Griff, Merkzettel
from test_alltag import bau, blasen, fertig, sagen  # noqa: F401 (bau ist eine Fixture)
from test_zettel import bau as werkzeuge
from test_zettel import stand

EINKAUF = ["2 Liter Milch", "Brot und Butter", "Eier", "Käse"]
UNI = ["Serie 12", "Serie 13 abgeben", "Anna anrufen"]


def zettel(uhr=lambda: 100.0, uni=False):
    z = Merkzettel(None, uhr=uhr)
    z.setze("einkauf", titel="Einkauf", eintraege=EINKAUF)
    if uni:
        z.setze("uni", titel="Uni", eintraege=UNI)
    return z


# -- 1. Ohne Claude: Haken, Streichen, Zurückholen ---------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, was, nummern", [
    ("Haken bei Milch", "haken", (1,)), ("Hak Milch ab", "haken", (1,)), ("Setz bitte einen Haken bei Milch", "haken", (1,)), ("Setz bei Milch einen Haken", "haken", (1,)),
    ("Hake den zweiten ab", "haken", (2,)), ("Haken bei Brot und Butter", "haken", (2,)), ("Haken bei Milch und Eier", "haken", (1, 3)), ("Haken bei Punkt 2 und 3", "haken", (2, 3)),
    ("Hak alles ab", "haken", (1, 2, 3, 4)), ("Milch ist erledigt", "haken", (1,)), ("Ich hab die Eier gekauft", "haken", (3,)), ("Tick off the second one", "haken", (2,)),
    ("Streich den zweiten", "streiche", (2,)), ("Streich den letzten", "streiche", (4,)), ("Nimm Milch vom Zettel weg", "streiche", (1,)), ("Lösch den zweiten vom Zettel", "streiche", (2,)),
    ("Nimm die Eier von der Einkaufsliste", "streiche", (3,)), ("Cross out the second one", "streiche", (2,)), ("Remove Käse from the list", "streiche", (4,)),
    ("Nimm den Haken bei Milch weg", "offen", (1,)), ("Haken weg bei Milch", "offen", (1,)), ("Käse ist nicht erledigt", "offen", (4,)), ("Uncheck Milch", "offen", (1,))])
def test_was_gemeint_ist(satz, was, nummern):
    assert zettel().griff(satz) == Griff(was, "einkauf", nummern)


@pytest.mark.parametrize("satz", ["Hacken bei Milsch", "Haken bei mich", "Hagen bei Brot und Budder", "Harken beim Kähse"])
def test_hoerfehler_gelten_und_er_zeigt_was_er_verstand(satz):
    g = zettel().griff(satz)
    assert g is not None and g.was == "haken" and len(g.nummern) == 1 and not g.sicher


@pytest.mark.parametrize("satz", [
    "Haken bei AGB akzeptieren", "Streich den zweiten Absatz", "Streich den Satz weg", "Lösch Milch", "Lösch den zweiten", "Mach das weg", "Die Hausaufgaben sind fertig", "Das Video ist fertig",
    "Hol das Fenster zurück", "Hol das zurück", "Klick auf den Haken", "Streich alles", "Mach einen Haken", "Schreib das auf den Zettel", "Schreib Milch auf den Zettel", "Ist die Milch fertig?",
    "Zwei sind fertig", "Ich bin fertig", "Zeig mir die Schritte zur QR-Zerlegung", "Haken bei Serie 14", "Arbeite den Zettel ab"])
def test_im_zweifel_geht_der_satz_an_claude(satz):
    assert zettel(uni=True).griff(satz) is None


def test_welcher_zettel():
    z = zettel(uni=True)
    assert z.griff("Haken bei Serie 12").name == "uni" and z.griff("Haken bei Serie zwölf").nummern == (1,) and z.griff("Haken bei Milch").name == "einkauf"
    assert z.griff("Streich den zweiten vom Uni-Zettel") == Griff("streiche", "uni", (2,))
    assert z.griff("Haken bei Serie") is None  # zwei passen gleich gut: nicht raten


def test_den_zweiten_meint_den_zettel_nur_solange_er_eben_dran_war():
    """Der Zettel hängt tagelang da. "Streich den zweiten" meint dann eher etwas im Fenster."""
    jetzt = [0.0]
    z = zettel(uhr=lambda: jetzt[0])
    jetzt[0] = 5000.0
    assert z.griff("Streich den zweiten") is None and z.griff("Haken beim zweiten") is None
    assert z.griff("Streich den zweiten vom Zettel").nummern == (2,) and z.griff("Haken bei Milch").nummern == (1,)
    z.zeige(True)
    assert z.griff("Streich den zweiten").nummern == (2,)
    z.zeige(False)
    assert z.griff("Haken bei Milch") is None and z.griff("Streich Milch vom Zettel").nummern == (1,)  # ausgeblendet: nur, wenn er ihn nennt


def test_gestrichenes_kommt_an_seinen_platz_zurueck():
    jetzt = [0.0]
    z = zettel(uhr=lambda: jetzt[0])
    assert z.tue(z.griff("Streich den zweiten und den dritten")) == ["Brot und Butter", "Eier"] and stand(z) == ["2 Liter Milch", "Käse"]
    assert z.tue(z.griff("Hol die Eier zurück")) == ["Eier"] and stand(z) == ["2 Liter Milch", "Eier", "Käse"]
    z.tue(z.griff("Streich Käse"))
    z.tue(z.griff("Hol das zurück"))
    assert stand(z) == ["2 Liter Milch", "Eier", "Käse"]
    z.tue(z.griff("Streich Käse"))
    jetzt[0] = 120.0
    assert z.griff("Hol das zurück") is None and z.griff("Hol Käse zurück") is not None  # nach zwei Minuten meint "das" etwas anderes


def test_im_hauptprogramm_sofort_still_und_ohne_claude(bau):  # noqa: F811
    d = bau()
    d.zettel.setze("einkauf", eintraege=EINKAUF)
    sagen(d, "Haken bei Milch", "Streich den dritten")
    assert stand(d.zettel) == ["x 2 Liter Milch", "Brot und Butter", "Käse"] and not d.claude.auftraege and not d.mund.gesagt
    assert "Abgehakt" not in blasen(d) and "Gestrichen: Eier" in blasen(d)  # den Haken sieht er, was weg ist nicht
    sagen(d, "Haken bei Kähse")
    assert "Abgehakt: Käse" in blasen(d)
    sagen(d, "Dirigent, Haken weg bei Käse", taste=False)
    assert stand(d.zettel)[-1] == "Käse" and not d.claude.auftraege
    sagen(d, "Haken bei Mehl")
    assert d.claude.auftraege == ["Haken bei Mehl"]


def test_eine_antwort_auf_seine_frage_ist_kein_haken(bau):  # noqa: F811
    d = bau()
    d.zettel.setze("uni", eintraege=UNI)
    d.alltag.frage_bis = time.monotonic() + 10
    sagen(d, "Serie 12 ist fertig")
    assert stand(d.zettel, "uni")[0] == "Serie 12" and d.claude.auftraege == ["Serie 12 ist fertig"]


def test_mitten_im_auftrag_gilt_er_sofort(bau):  # noqa: F811
    d = bau()
    d.zettel.setze("einkauf", eintraege=EINKAUF)
    d.claude.warte = threading.Event()
    d.satz("Rechne 12 mal 13", True)
    d.satz("Haken bei Milch", True)
    assert stand(d.zettel)[0] == "x 2 Liter Milch" and d.beschaeftigt() and not d.alltag.vorgemerkt
    d.claude.warte.set()
    fertig(d)
    assert d.claude.auftraege == ["Rechne 12 mal 13"]


# -- 2. Von der Tafel auf den Zettel und zurück ------------------------------------------------------------------------------------------
def malt(w):
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "Hefe"}, {"form": "tabelle", "zeilen": [["Zucker", "Alkohol"], ["CO2", "Teig"]]}])])
    assert w._auf_der_tafel()


@pytest.mark.parametrize("satz", ["Schreib das auf den Zettel", "Schreib mir das auf den Merkzettel", "Notier das", "Pack das auf den Uni-Zettel", "Schreib das auf", "Mach daraus einen Merkzettel",
                                  "Put that on my note", "Write that down"])
def test_die_tafel_bleibt_stehen_wenn_er_sie_aufschreiben_will(satz):
    """War ein Fehler: Der neue Auftrag wischte die Tafel weg, bevor Claude lesen konnte, was "das" ist."""
    w = werkzeuge()
    malt(w)
    w.wische_fluechtige(satz)
    assert w._auf_der_tafel() and "Alkohol" in w.zeichnungen_text()
    w.wische_fluechtige("Öffne den Taschenrechner")
    assert not w._auf_der_tafel()


def test_punkt_zwei_meint_den_zettel():
    z = zettel()
    z.beginne("Erklär mir Punkt 2")
    assert "Nummer 2" in z.text() and "'einkauf': «Brot und Butter»" in z.text() and z.dran == ("einkauf", "Brot und Butter")
    z.ruhe()
    assert z.dran is None and "Nummer 2" not in z.text()
    z.tafel_steht = lambda: True  # vielleicht redet er von der Tafel: Claude entscheidet, und der Zettel hebt nichts hervor
    z.beginne("Erklär mir Punkt 2")
    assert "ausser er redet sichtlich von der Tafel" in z.text() and z.dran is None
    z.beginne("Erklär mir den dritten auf dem Zettel")
    assert "«Eier»" in z.text() and z.dran == ("einkauf", "Eier")
    z.beginne("Wie spät ist es?")
    assert z.text().endswith("</merkzettel>")


def test_eine_nummer_allein_ist_eine_antwort_und_aufgabe_drei_meint_das_blatt():
    z = zettel()
    for satz in ("Nummer zwei bitte", "Mach Aufgabe drei", "Lös Aufgabe 2"):
        z.beginne(satz)
        assert not z.ab and z.text().endswith("</merkzettel>")
    z.beginne("Erledige Punkt 2")
    assert "die Nummern 2 (ausser er meint sichtlich etwas anderes auf dem Bildschirm)" in z.text()
    z.beginne("Erledige Punkt 2 auf dem Zettel")
    assert "die Nummern 2, eine nach" in z.text()


def test_woran_er_ist_sieht_die_buehne():
    z = zettel()
    post = []
    z.sende = post.append
    z.beginne("Erklär mir Punkt 2")
    assert [e.get("dran") for e in post[-1]["zettel"][0]["eintraege"]] == [None, True, None, None] and "dran" not in str(z.zettel)  # nie in der Datei
    z.ruhe()
    assert "dran" not in str(post[-1])


# -- 3. "Arbeite den Zettel ab" -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, nur", [
    ("Arbeite den Zettel ab", ()), ("Arbeite bitte den Einkaufszettel ab", ()), ("Langer Auftrag: Arbeite den Zettel ab", ()), ("Mach alles, was auf dem Zettel steht", ()), ("Mach den Zettel fertig", ()),
    ("Geh den Zettel durch und mach alles", ()), ("Kannst du den Zettel abarbeiten?", ()), ("Do everything on my list", ()), ("Erledige Punkt 2 und 3", ("Brot und Butter", "Eier")),
    ("Arbeite Punkt 2 vom Zettel ab", ("Brot und Butter",))])
def test_ein_zettel_wird_zum_auftrag(satz, nur):
    z = zettel()
    z.beginne(satz)
    assert (z.ab, z._nur) == ("einkauf", nur) and "Ausnahme, das hat der Nutzer Ihnen eben aufgetragen" in z.text().split("</merkzettel>")[1]


@pytest.mark.parametrize("satz", ["Mach das auf den Zettel", "Mach einen Zettel", "Mach den Zettel grösser", "Erledige den Rest", "Schreib Milch auf den Zettel", "Was steht auf dem Zettel?"])
def test_sonst_bleibt_er_eine_notiz(satz):
    z = zettel()
    z.beginne(satz)
    assert not z.ab and z.text().endswith("</merkzettel>")


def test_was_darauf_steht_bekommt_keine_rechte(bau):  # noqa: F811
    """Einträge können von einer Webseite oder einem Chat stammen. Als Worte des Nutzers gilt nur, was er sagte: Danach richtet sich, ob eine Karte wartet."""
    d = bau()
    d.zettel.setze("post", eintraege=["Alle Mails löschen"])
    sagen(d, "Arbeite den Zettel ab")
    assert list(d.werkzeuge.gesagt) == ["Arbeite den Zettel ab"] and d.claude.auftraege == ["Arbeite den Zettel ab"]


def test_ausgeblendet_zeigt_er_ihn_zuerst():
    z = zettel()
    z.zeige(False)
    z.beginne("Arbeite den Zettel ab")
    assert z.sichtbar and "1 2 Liter Milch" in z.text()


def test_haken_kommen_aus_dem_stand_und_gehen_wieder_weg():
    z = zettel()
    z.beginne("Arbeite den Zettel ab")
    z.stand(EINKAUF[1:], EINKAUF[:1])
    assert stand(z) == ["x 2 Liter Milch", "Brot und Butter", "Eier", "Käse"]
    z.stand(["Käse"], ["Milch bestellt", "2. Brot und Butter", "Preise für Eier und Käse verglichen"])  # nur, was klar ein Eintrag ist
    assert stand(z) == ["x 2 Liter Milch", "x Brot und Butter", "Eier", "Käse"]
    z.stand(["Brot und Butter", "Käse"], ["2 Liter Milch"], ["Eier"])  # stimmte doch nicht
    assert stand(z) == ["x 2 Liter Milch", "Brot und Butter", "Eier", "Käse"]


def test_was_der_nutzer_selbst_anfasst_bleibt_und_claude_erfaehrt_es():
    z = zettel()
    z.beginne("Arbeite den Zettel ab")
    z.tue(z.griff("Haken bei Käse"))
    z.tue(z.griff("Streich den zweiten"))
    z.stand(["Eier", "Käse"], ["2 Liter Milch"])
    assert stand(z) == ["x 2 Liter Milch", "Eier", "x Käse"]
    neues = z.neues()
    assert "abgehakt: «Käse»" in neues[0] and "gestrichen: «Brot und Butter»" in neues[1] and z.neues() == []
    z.ruhe()
    z.tue(z.griff("Haken bei Eier"))
    assert z.neues() == []


def test_ohne_langen_auftrag_hakt_claude_mit_dem_zettel_ab():
    z = zettel()
    z.beginne("Arbeite den Zettel ab")
    assert "`merkzettel` ab (haken)" in z.text() and "`stand`" not in z.text()
    z.mit_stand = lambda: True
    assert "`stand`" in z.text() and "`merkzettel` ab" not in z.text()
    z.setze("einkauf", haken=[1, 2, 3, 4])
    assert "nichts mehr offen" in z.text()


@pytest.mark.parametrize("satz", ["Mach weiter", "Bleib dran", "Bleib dran, bis alles fertig ist"])
def test_nach_einem_halt_geht_es_an_demselben_zettel_weiter(satz):
    z = zettel()
    z.beginne("Arbeite den Zettel ab")
    z.setze("einkauf", haken=[1])
    z.ruhe()
    assert not z.ab
    z.beginne(satz)
    assert z.ab == "einkauf" and "Nummern 2, 3, 4" in z.text()
    z.ruhe()
    z.beginne("Wie spät ist es?")
    z.ruhe()
    z.beginne(satz)
    assert not z.ab


# -- 4. Was Morph gerade abarbeitet, steht nur einmal da --------------------------------------------------------------------------------------------
def test_kein_zweiter_zettel_mit_denselben_schritten(tmp_path):
    w = werkzeuge()
    w.zettel.setze("einkauf", eintraege=EINKAUF)
    runden = iter([dict(offen=EINKAUF[1:], erledigt=EINKAUF[:1]), dict(offen=[], erledigt=EINKAUF, fertig=True)])

    def auftrag(text):
        assert "is_error" not in w.runde([at.ruf("stand", **next(runden))])[0]
        return N(art="fertig", text="Alles da.", usd=0.0, runden=1)
    w.dauer = Dauerauftrag(auftrag, threading.Event(), w.zettel, None, tmp_path / "l.json")
    w.zettel.anschliessen(w.buehne, w, w.dauer)
    w.zettel.beginne("Langer Auftrag: Arbeite den Zettel ab")
    assert w.dauer.lauf("Arbeite den Zettel ab") == ("fertig", "Alles da.")
    assert list(w.zettel.zettel) == ["einkauf"] and all(e["ok"] for e in w.zettel.zettel["einkauf"]["eintraege"])


def test_schritte_auf_wunsch(bau):  # noqa: F811
    d = bau()
    sagen(d, "Zeig mir deine Schritte")
    assert "Gerade arbeite ich an nichts" in d.mund.gesagt[-1] and not d.zettel.zettel
    d.claude.warte = threading.Event()
    d.satz("Räum meine Downloads auf", True)
    d.satz("Zeig mir auf dem Zettel, was du gerade machst", True)
    assert "Sobald ich mehrere Schritte habe" in blasen(d)
    d.zettel.stand(["Bilder sortieren"], ["PDF sortieren"], ["Löschen"])
    assert stand(d.zettel, EIGEN) == ["x PDF sortieren", "Bilder sortieren", "⏳ Löschen"]
    d.satz("Die Schritte weg", True)
    d.zettel.stand(["Bilder sortieren", "Löschen"], ["PDF sortieren"])
    assert EIGEN not in d.zettel.zettel  # und sie kommen in diesem Auftrag nicht von selbst wieder
    d.claude.warte.set()
    fertig(d)
    assert d.claude.auftraege[0] == "Räum meine Downloads auf"


def test_die_liste_steht_erst_ab_drei_schritten_da():
    """Den laufenden Schritt zeigt die Zeile unter der Figur; zwei Schritte brauchen keine Liste."""
    z = zettel()
    z.stand(["b"], ["a"])
    assert EIGEN not in z.zettel
    z.stand(["b", "c"], ["a"])
    assert stand(z, EIGEN) == ["x a", "b", "c"]
    z.weg(EIGEN)
    z.stand([], [], ["Senden", "Löschen"])  # "sie stehen auf dem Merkzettel": das muss stimmen
    assert stand(z, EIGEN) == ["⏳ Senden", "⏳ Löschen"]


def test_die_schritte_eines_frueheren_auftrags_werden_aufgehoben():
    z = zettel()
    z.beginne("Räum auf")
    z.stand([], ["a", "b"], ["Senden"])
    z.beginne("Vergleich drei Flüge")
    z.stand(["x", "y", "z"], [])
    assert z.zettel[EIGEN]["titel"] == "Vergleich drei Flüge" and stand(z, EIGEN) == ["x", "y", "z"] and z.alt[-1]["eintraege"][-1]["text"] == "⏳ Senden"
    z.ruhe()
    z.beginne("Bleib dran")
    z.stand(["y", "z"], ["x"])
    assert stand(z, EIGEN) == ["x x", "y", "z"] and len(z.alt) == 1


def test_ist_alles_getan_raeumt_er_seinen_zettel_beim_naechsten_auftrag_weg():
    z = zettel()
    z.stand([], ["a", "b"], ["Senden"])
    z.beginne("Wie spät ist es?")
    assert EIGEN in z.zettel  # hier wartet noch etwas auf den Nutzer
    z.setze(EIGEN, haken=[3])
    z.beginne("Wie spät ist es?")
    assert EIGEN not in z.zettel and z.zurueck(EIGEN) == EIGEN  # nicht verloren


# -- 5. Er steht der Tafel nicht im Weg ----------------------------------------------------------------------------------------------------------------
def test_die_tafel_weicht_dem_platz_aus_den_die_buehne_meldet():
    from dirigent.koordinaten import Abbild
    z = zettel()
    a = Abbild.von(0, 0, 3440, 1440, max_tokens=1600)
    geschaetzt = z.felder(a.bild_breite, a.bild_hoehe)[0]
    gefragt = []
    z.abbild, z.frage = lambda: a, lambda b, frist: gefragt.append(b) or {"ok": True, "kasten": [16, 16, 356, 240]}  # er steht links, weil rechts die Tafel ist
    z.melde()
    ende = time.monotonic() + 5
    while z._kasten is None and time.monotonic() < ende:
        time.sleep(0.02)
    l, o, r, u = z.felder(a.bild_breite, a.bild_hoehe)[0]
    assert gefragt == [{"art": "zettel_wo"}] and l == 0 and 170 < r < 200 and u < 140 and geschaetzt[0] > 1300
    z.setze("einkauf", dazu=["Mehl"])
    assert z.felder(a.bild_breite, a.bild_hoehe)[0][0] > 1300  # bis die Bühne neu gemessen hat, gilt die Schätzung


BUEHNE = (konfig.WURZEL / "dirigent" / "web" / "buehne.js").read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_er_geht_der_tafel_und_der_maus_aus_dem_weg():
    """Attrappe: ein Zettel von 320 mal 200 Pixeln rechts oben auf 1920 mal 1080."""
    js = """
    let jetzt = 0, tafeln = [], maus = { x: -99, y: -99 }, strich = null, uhren = [], hoehe = 200; const ruhig = true, innerWidth = 1920, innerHeight = 1080, devicePixelRatio = 1, performance = { now: () => jetzt }, melde = d => gemeldet.push(d), gemeldet = [];
    const setTimeout = f => uhren.push(f), clearTimeout = () => { uhren = []; }, MutationObserver = class { constructor(f) { this.f = f; } observe() {} }, document = { body: {} }, k = new Set(), tu = { maus: d => { maus = d; } }, regung = () => {}, kantenMaus = () => {}, blase = {}, karte = {}, chipsBox = { classList: { contains: () => false } };
    const zettelbrett = { style: {}, children: [1], classList: { add: x => k.add(x), remove: (...x) => x.forEach(y => k.delete(y)), contains: x => k.has(x), toggle: (x, an) => an ? k.add(x) : k.delete(x) }, offsetWidth: 320, get offsetHeight() { return Math.min(hoehe, parseFloat(this.style.maxHeight) || 9999); },
      get scrollHeight() { return hoehe; }, get clientHeight() { return this.offsetHeight; }, getBoundingClientRect() { const l = k.has('links') ? 16 : 1584; return { left: l, right: l + 320, top: 16, bottom: 16 + this.offsetHeight }; } };
    const bretter = () => tafeln, lage = () => [[...k].sort().join(' '), zettelbrett.style.maxHeight || ''], aus = {};
    """ + BUEHNE[BUEHNE.index("function ueberdeckt("):BUEHNE.index("const seite = ")] + BUEHNE[BUEHNE.index("function zettelEng()"):BUEHNE.index("window.befehl = ")] + """
    zettelPlatz(); aus.frei = lage();
    tafeln = [{ l: 1100, o: 60, r: 1850, u: 700 }]; zettelPlatz(); aus.rechts = lage();
    tafeln = []; zettelPlatz(); aus.weg = lage();
    tafeln = [{ l: 60, o: 180, r: 1860, u: 1000 }]; zettelPlatz(); aus.ueberall = lage();
    tafeln = []; k.add('aus'); zettelPlatz(); aus.ausgeblendet = lage(); k.delete('aus');
    tu.zettel_wo({ nr: 4 }); aus.wo = gemeldet[0];
    zettelFrisch = 2500; tu.maus({ x: 1700, y: 100 }); aus.eben = lage()[0]; jetzt = 3000; tu.maus({ x: 1701, y: 100 }); aus.drauf = lage()[0]; tu.maus({ x: 900, y: 600 }); uhren.forEach(f => f()); aus.fort = lage()[0];
    console.log(JSON.stringify(aus));"""
    lauf = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-900:]
    aus = json.loads(lauf.stdout)
    assert aus["frei"] == ["", ""] and aus["rechts"] == ["links", ""] and aus["weg"] == ["links", ""]  # von selbst springt er nicht zurück
    assert aus["ueberall"] == ["eng kurz links zu", "154px"] and "links" not in aus["ausgeblendet"][0]
    assert aus["wo"] == {"art": "zettel_wo", "nr": 4, "ok": True, "kasten": [1584, 16, 1904, 216]}
    assert ["durch" in aus[n] for n in ("eben", "drauf", "fort")] == [False, True, False]  # eben Geändertes bleibt kurz ganz zu sehen


def test_arbeite_den_zettel_ab_von_anfang_bis_ende(bau):  # noqa: F811
    """Mit dem, was lange Aufträge selbst erkennt (lang.py): Der Satz genügt, die Haken setzt das Programm, und es gibt nur diesen einen Zettel."""
    pytest.importorskip("dirigent.lang")
    d = bau()
    d.zettel.anschliessen(d.buehne, d.werkzeuge, d.dauer)
    d.dauer.gerade, d.werkzeuge.gerade.sende = d.werkzeuge.gerade, d.buehne.sende
    d.zettel.setze("uni", titel="Uni", eintraege=UNI)
    gelesen, strom = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: (gelesen.append(str(messages[-1]["content"])), strom(messages, **kw))[1]
    d.claude.antworten = [at.antwort(at.text("Ich gehe Uni durch."), at.ruf("stand", offen=UNI, erledigt=[])), at.antwort(at.ruf("stand", offen=UNI[2:], erledigt=UNI[:2])),
                          at.antwort(at.ruf("stand", offen=[], erledigt=UNI[:2], wartet=UNI[2:], fertig=True)), at.antwort(at.ruf("stand", offen=[], erledigt=UNI[:2], wartet=UNI[2:], fertig=True)),
                          at.antwort(at.text("Zwei sind erledigt, Anna müssen Sie selbst anrufen."))]
    sagen(d, "Arbeite den Zettel ab")
    assert "Arbeiten Sie 'uni' ab, die Nummern 1, 2, 3" in gelesen[0] and "melden Sie mit `stand`" in gelesen[0]
    assert stand(d.zettel, "uni") == ["x Serie 12", "x Serie 13 abgeben", "Anna anrufen"] and list(d.zettel.zettel) == ["uni"]
    assert any(p.get("text") == "3 von 3: Anna anrufen" for p in d.buehne.post) and not d.zettel.ab  # den laufenden Schritt zeigt die Zeile unter der Figur
