"""Die Seiten der App (0.9.1, morph/web/app): Texte, Farben, keine Verbindung nach aussen, und einmal von Hand durchgeklickt, wenn ein Browser da ist.
Der Kern dazu ist erfunden (beispiel.js); er zeigt auch, welche Nachricht worauf antwortet. Die Bedienung an der Figur steht in test_bedienung_seite.py."""
import json
import os
import re
import shutil
import subprocess

import pytest

from morph.common import configuration
from page_source import flat
from morph.app.app_window import window_size

APP = configuration.ROOT / "morph" / "web" / "app"
DATEI = {p.name: p.read_text(encoding="utf-8") for p in APP.iterdir() if p.suffix in (".html", ".css", ".js")}
SKRIPTE = {n: flat(t) for n, t in DATEI.items() if n.endswith(".js")}
node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def texte() -> dict:
    aus = subprocess.run(["node", "-e", "globalThis.window=globalThis;require(process.argv[1]);console.log(JSON.stringify(APP.TEXTS))", str(APP / "texte.js")], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(aus.stdout)


# -- Ohne Browser -----------------------------------------------------------------------------------------------------------------
@node
def test_jeder_text_steht_in_beiden_sprachen_mit_denselben_luecken():
    t = texte()
    assert t["de"].keys() == t["en"].keys()
    for k in t["de"]:
        fassungen = [x for s in ("de", "en") for x in (t[s][k] if isinstance(t[s][k], list) else [t[s][k]])]
        assert len({tuple(sorted(re.findall(r"\{\w+\}", x))) for x in fassungen}) == 1, k
        assert not re.search("[–—ß]", " ".join(fassungen)), k
        assert not isinstance(t["en"][k], list) and (isinstance(t["de"][k], str) or len(t["de"][k]) == 2), k


@node
def test_jeder_benutzte_text_ist_da_und_keiner_nennt_den_nutzer_falsch():
    t = texte()["de"]
    alle = "\n".join(v for n, v in SKRIPTE.items() if n not in ("texte.js", "beispiel.js", "addons.js"))  # addons.js kommt aus dem Entwurf und bringt seine Texte mit
    de, en = (dict.fromkeys(re.findall(r"(?:^|[,{]) ?'?([\w.]+)'?: '", teil, re.M)) for teil in SKRIPTE["addons.js"].split("const TEXTS = {")[1].split("};")[0].split("}, en: {"))
    assert de.keys() == en.keys() and len(de) > 20 and set(re.findall(r"\btr\('([\w.]+)'", SKRIPTE["addons.js"])) <= de.keys()
    for k in re.findall(r"\btr\('([\w.]+)'", alle):
        assert k in t or k.endswith(".") and any(x.startswith(k) for x in t), k  # 'zeit.' + n: der Rest kommt erst beim Laufen dazu
    for k in re.findall(r"\['([\w.]+)', '(?:schalter|segment|wahl|text|rufname|schieber|zahl|taste|mikrofon|woerter|stimme|aussehen|modell|stufen|kosten|schirm)'", SKRIPTE["einstellungen.js"].split("const settingText")[0]):  # jede Einstellung hat einen Namen
        assert "e." + k in t, k
    for k, v in t.items():  # hat ein Satz eine Du-Fassung, steht in ihr kein Sie mehr
        if isinstance(v, list):
            assert not re.search(r"\b(Sie|Ihnen|Ihr|Ihre)\b", v[1]), k


def test_nichts_geht_ins_netz_und_nichts_kommt_als_markup_herein():
    for n, t in DATEI.items():
        assert not re.search(r"https?://(?!www\.w3\.org)", t), n
        assert "fetch(" not in t and "XMLHttpRequest" not in t and "WebSocket" not in t and "eval(" not in t, n
    for n, t in SKRIPTE.items():  # innerHTML nur für die eigenen Zeichnungen: Sie stehen in einer Vorlage und enthalten nichts von aussen
        for z in re.findall(r"(\S+)\.innerHTML", t):
            assert z in ("t", "template"), (n, z)
    for n in ("app.html",):
        assert "default-src 'none'" in DATEI[n] and "'unsafe-inline'" not in DATEI[n].split("style-src")[0], n


@node
def test_was_man_nachsprechen_kann_versteht_er():
    """Unter jeder Rubrik steht ein Satz dazu. Er heisst wie der Schalter: "Zahlwörter-Sperre an" unter "Kassen und Rechnungen sperren" suchte man vergebens."""
    from morph.language.understanding import understand
    for sprache, t in texte().items():
        saetze = {k: w if isinstance(w, str) else w[0] for k, w in t.items() if re.fullmatch(r"r\.\w+\.sag", k) and k != "r.addons.sag"}  # Add-ons startet Claude, in jedem Wortlaut
        assert len(saetze) >= 8 and not [s for s in saetze.values() if understand(s, wake_words=["morph"]).kind == "frei"], sprache
        assert understand(saetze["r.darf.sag"]).parts == understand(saetze["r.versuche.sag"]).parts == ("an",)


def test_kein_fester_name():
    for n in ("app.html", "texte.js"):
        assert not re.search(r"\b(Morph|Juno|Dirigent)\b", DATEI[n].replace("'e.buehne.skin.morph': 'Morph'", "")), n  # dort heisst so nur die Figur, nicht er


@node
def test_die_umrisse_sind_dieselben_wie_auf_der_buehne():
    """formen.js ist eine Kopie, weil der Browser ein Modul nicht von der Festplatte lädt. Ändert sich die Quelle, fällt es hier auf."""
    app = json.loads(subprocess.run(["node", "-e", "let k;globalThis.HTMLElement=class{};globalThis.customElements={get:()=>k,define:(n,c)=>{k=c}};require(process.argv[1]);console.log(JSON.stringify(k.outlines))", str(APP / "formen.js")], capture_output=True, text=True, check=True).stdout)
    quelle = (configuration.ROOT / "morph" / "web" / "morph-blob.js").as_uri()
    skript = f"let k;globalThis.HTMLElement=class{{}};globalThis.customElements={{get:()=>k,define:(n,c)=>{{k=c}}}};globalThis.matchMedia=()=>({{matches:false,addEventListener(){{}}}});const t=(await import('node:fs')).readFileSync(new URL({json.dumps(quelle)}),'utf8');const m=await import('data:text/javascript;base64,'+Buffer.from(t).toString('base64'));console.log(JSON.stringify((m.DirigentBlob||k).outlines))"
    lauf = subprocess.run(["node", "--input-type=module", "-e", skript], capture_output=True, text=True)
    if lauf.returncode:
        pytest.skip("morph-blob.js läuft hier nicht ohne Browser: " + lauf.stderr[-200:])
    assert app == json.loads(lauf.stdout)


def test_jede_schrift_der_app_ist_lesbar():
    from test_aussehen import DUNKEL, HELL, kontrast
    for t, kopf in ((DUNKEL, ":root{"), (HELL, ':root[data-tafel="hell"]{')):
        css = DATEI["app.css"]
        a = dict(re.findall(r"--([\w-]+):([^;}]+)", css[css.index(kopf):].split("}")[0]))
        for flaeche in ((t["grund"],), (t["grund"], a["feld"]), (t["grund"], a["knopf"]), (t["grund"], a["feld"], a["knopf"]), (t["grund"], a["gewaehlt"])):
            assert kontrast(t["tinte"], *flaeche) >= 4.5 and kontrast(t["matt"], *flaeche) >= 4.5, flaeche
        assert kontrast(a["auf-voll"], a["voll"]) >= 4.5 and kontrast(t["mint"], t["grund"], a["feld"]) >= 4.5 and kontrast(t["rot-text"], t["grund"], a["feld"]) >= 4.5


# -- Mit Browser ------------------------------------------------------------------------------------------------------------------
BILDER = os.environ.get("BELEGE")  # ein Ordner: Dann legt der Test dort Bilder ab


@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as p:
        try:
            b = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        except Exception as e:  # noqa: BLE001 (kein Chromium geladen)
            pytest.skip(f"kein Browser: {str(e)[:80]}")
        yield b
        b.close()


def seite(browser, ort="start", frage="", breite=940, hoehe=680):
    pg = browser.new_page(viewport={"width": breite, "height": hoehe}, reduced_motion="reduce")  # die Figur steht still: Sie zu zeichnen kostet ohne Grafikkarte das meiste
    pg.fehler, pg.raus = [], []
    pg.on("pageerror", lambda e: pg.fehler.append(str(e)))
    pg.on("console", lambda m: pg.raus.append(json.loads(m.text[4:])) if m.text.startswith("APP:") else pg.fehler.append(m.text) if m.type == "error" else None)
    pg.goto(f"{(APP / 'app.html').as_uri()}?{frage}#beispiel/{ort}" if ort is not None else (APP / "app.html").as_uri())
    pg.wait_for_timeout(500)
    return pg


def test_ohne_kern_behauptet_die_app_nichts(browser):
    pg = seite(browser, None)
    assert pg.inner_text("h1") == "Einen Moment" and pg.raus[-1] == {"art": "bereit"}
    pg.evaluate("nachricht({art:'ansicht',seite:'einstellungen',rubrik:'darf'})")
    assert pg.evaluate("[...document.querySelectorAll('.reihe input,.reihe button')].every(e=>e.disabled&&getComputedStyle(e).visibility==='hidden')")
    pg.evaluate("nachricht({art:'einstellungen',werte:{'freigabe.countdown_s':3,'freigabe.ja_ohne_taste':false}})")
    assert pg.inner_text(".steller output") == "3 s" and pg.evaluate("[...document.querySelectorAll('.unbekannt')].length") == 7 and not pg.fehler


@pytest.mark.parametrize("sprache, knopf", [("de", "einstellungen.toml öffnen"), ("en", "Open einstellungen.toml")])
def test_startet_er_wegen_einer_datei_nicht_steht_daneben_wie_man_sie_oeffnet(browser, sprache, knopf):
    pg = seite(browser, "start", f"sprache={sprache}", 520, 580)  # so gross geht das Fenster auf
    grund = "einstellungen.toml, Zeile 158: Den Abschnitt [gehirn] gibt es schon in Zeile 3. Was darunter steht, gehört dorthin, und diese Zeile muss weg."
    pg.evaluate("g=>nachricht({art:'lage',zustand:'aus',grund:g})", grund)
    ganz = "(p=>p.scrollHeight<=p.clientHeight+1&&p.getBoundingClientRect().bottom<=p.closest('.sagt').getBoundingClientRect().bottom+1)(document.querySelector('.satz p'))"
    assert "Zeile 158" in pg.inner_text(".satz p") and pg.evaluate(ganz) and not pg.locator(".dazu button").count()
    pg.evaluate("g=>nachricht({art:'lage',zustand:'aus',grund:g,datei:'einstellungen.toml'})", grund)
    assert pg.evaluate(ganz)  # nichts abgeschnitten: Ohne den Schluss weiss niemand, was zu tun ist
    if BILDER:
        pg.screenshot(path=f"{BILDER}/v92g-oeffentlich_2_kaputte_datei_{sprache}.png")
    assert pg.inner_text(".dazu") == knopf and pg.evaluate("document.querySelector('.dazu').getBoundingClientRect().bottom<document.querySelector('.tat').getBoundingClientRect().top+1")
    pg.click(".dazu button")
    assert pg.raus[-1] == {"art": "tu", "was": "datei"} and not pg.fehler  # welche, sagt die Seite nicht
    pg.evaluate("nachricht({art:'lage',zustand:'laedt'})")
    assert not pg.locator(".dazu button").count()


def test_die_app_laeuft_auch_wo_die_adresse_gesperrt_ist(browser):
    """In einer Vorschau darf die Seite ihre Adresse nicht ändern (gemeldet am 23.12.: "replaceState on History"). Sie blieb dann auf "Einen Moment" stehen."""
    pg = browser.new_page()
    fehler, raus = [], []
    pg.on("pageerror", lambda e: fehler.append(str(e)))
    pg.on("console", lambda m: raus.append(m.text) if m.text.startswith("APP:") else None)
    pg.add_init_script("history.replaceState=()=>{throw new DOMException('gesperrt','SecurityError')}")
    pg.goto((APP / "app.html").as_uri() + "#beispiel/start")
    pg.wait_for_timeout(500)
    assert pg.inner_text("h1") == "Ich höre zu" and 'APP:{"art":"bereit"}' in raus
    pg.evaluate("APP.show('einstellungen','stimme')")
    pg.click("[data-r=darf]")
    assert pg.inner_text(".inhalt h1") == "Wie viel er selbst darf" and not fehler


def test_auftrag_anhalten_und_mikrofon(browser):
    pg = seite(browser)
    pg.fill(".pille input", "Öffne den Kalender")
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".tat .k")
    assert {"art": "tu", "was": "auftrag", "text": "Öffne den Kalender"} in pg.raus and pg.inner_text("h1") == "Öffne den Kalender"
    pg.click(".tat .k")
    pg.wait_for_timeout(100)
    assert pg.raus[-1] == {"art": "tu", "was": "anhalten"} and pg.inner_text("h1") == "Angehalten"
    pg.evaluate("nachricht({art:'lage',zustand:'ruht',mikrofon:'aus'})")
    assert pg.inner_text("h1") == "Mein Mikrofon ist aus" and not pg.fehler


def test_eine_einstellung_gilt_sofort_laesst_sich_zuruecknehmen_und_ablehnen(browser):
    pg = seite(browser, "einstellungen/aussehen")
    pg.click(".bild.hell")
    assert pg.evaluate("document.documentElement.dataset.tafel") == "hell"
    pg.click("#meldung button")
    pg.wait_for_timeout(100)
    assert pg.evaluate("document.documentElement.dataset.tafel") == "dunkel" and [d["wert"] for d in pg.raus if d["art"] == "setze"] == ["hell", "dunkel"]
    pg = seite(browser, None)
    pg.evaluate("nachricht({art:'ansicht',seite:'einstellungen',rubrik:'darf'});nachricht({art:'einstellungen',werte:{'freigabe.ja_ohne_taste':false}})")
    s = pg.locator("label:has-text('Karten ohne Taste freigeben') input")
    s.check()
    pg.evaluate("nachricht({art:'abgelehnt',id:'freigabe.ja_ohne_taste',grund:'Nicht jetzt.'})")
    assert not s.is_checked() and "Nicht jetzt." in pg.inner_text("#meldung") and not pg.fehler


def test_karten_nur_bei_wichtigem_ist_ein_klick_und_sagt_was_es_heisst(browser):
    pg = seite(browser, "einstellungen/darf")
    davor = pg.inner_text(".wann")
    assert pg.is_checked("input[value=immer]") and "Bei Aufträgen mit der Taste oder getippt" in pg.inner_text(".inhalt")
    pg.click("label:has-text('Nur bei Wichtigem')")
    pg.wait_for_timeout(150)
    danach = pg.inner_text(".wann")
    assert [(d["id"], d["wert"]) for d in pg.raus if d["art"] == "setze"] == [("freigabe.karten", "wichtig")]
    assert davor != danach and "niemand anderen betrifft" in danach and "weder diktiert" in danach and "die sicher von Ihnen kommen" in pg.inner_text(".inhalt") and not pg.fehler


def test_was_noch_aus_ist_steht_auf_einer_seite_und_laesst_sich_dort_einschalten_und_ausprobieren(browser):
    pg = seite(browser, "einstellungen/versuche", "schlank=1")
    gesetzt = lambda: [(d["id"], d["wert"]) for d in pg.raus if d["art"] == "setze"]  # noqa: E731
    auftraege = lambda: [d["text"] for d in pg.raus if d.get("was") == "auftrag"]  # noqa: E731
    from morph.common import experiments
    assert pg.locator(".xkarte").count() == len(experiments.EXPERIMENTS) and not pg.is_visible("[data-r=addons]")  # Add-ons stehen nur hier, solange sie aus sind
    assert pg.evaluate("[...document.querySelectorAll('.xkarte')].every(k=>k.querySelector('svg')&&k.querySelectorAll('.xtat button').length===2&&k.querySelector('.xsatz').textContent&&k.querySelector('.xwie').textContent)")
    karte, k = lambda i: pg.locator(f".xkarte[data-x='{i}']"), "text=Ausprobieren"  # noqa: E731
    karte("lernen.papier").locator("button").first.click()
    pg.wait_for_timeout(100)
    assert gesetzt() == [("lernen.papier", True)] and karte("lernen.papier").locator("button").first.inner_text() == "Ausschalten" and not auftraege()  # sie bleibt stehen, bis man wiederkommt
    pg.evaluate("nachricht({art:'einstellungen',gesperrt:{'versuche.frueh':'Dafür braucht es eine Grafikkarte von NVIDIA.'}})")
    assert karte("versuche.frueh").locator("button").first.is_disabled() and "Grafikkarte von NVIDIA" in karte("versuche.frueh").inner_text()
    karte("ohr.hoert").locator(k).click()  # das merkt man nur beim Reden: Er sagt, wie
    pg.wait_for_timeout(100)
    assert gesetzt()[-1] == ("ohr.hoert", "frei") and "Reden Sie ganz normal weiter" in karte("ohr.hoert").inner_text() and not auftraege()
    karte("versuche.anrufe").locator(k).click()  # wen, weiss nur er: Der Satz steht im Feld, und nichts geschieht
    assert gesetzt()[-1] == ("versuche.anrufe", True) and pg.input_value(".pille input") == "Ruf Alex auf Discord an" and not auftraege()
    pg.evaluate("APP.show('einstellungen','versuche')")
    assert not karte("lernen.papier").count() and pg.is_checked(".reihe[data-x='lernen.papier'] input") and not karte("ohr.hoert").count()  # an ist es: eine Zeile mit Schalter; frei zuhören steht unter "Zuhören"
    karte("schwarm.an").locator(k).click()
    assert gesetzt()[-1] == ("schwarm.an", True) and auftraege() == ["Schwarm: Vergleich die Preise von drei Monitoren mit 27 Zoll"] and pg.evaluate("document.documentElement.dataset.seite") == "start"
    pg.evaluate("APP.show('einstellungen','versuche')")
    pg.fill(".suche input", "zylinder")
    pg.click(".rubrik .reihe")
    assert "gefunden" in karte("lernen.nachlesen").get_attribute("class") and not pg.fehler


def test_das_mikrofon_wird_nur_gemessen_solange_man_den_balken_sieht(browser):
    pg = seite(browser, "einstellungen/zuhoeren")
    pg.click("[data-r=stimme]")
    pg.wait_for_timeout(100)
    gemessen = lambda: [d["an"] for d in pg.raus if d.get("was") == "pegel"]  # noqa: E731
    assert (davor := gemessen())[-1] is False
    schau = """an => { for (const [n, w] of [['hidden', !an], ['visibilityState', an ? 'visible' : 'hidden']]) Object.defineProperty(document, n, { value: w, configurable: true });
        document.dispatchEvent(new Event('visibilitychange')); }"""
    pg.evaluate(schau, False)  # er schliesst das Fenster, und es ging sonst weiter, solange Morph lief
    pg.evaluate(schau, True)
    assert gemessen() == davor  # dort ist kein Balken
    pg.click("[data-r=zuhoeren]")
    assert gemessen()[-1] is True
    pg.evaluate(schau, False)
    assert gemessen()[-1] is False
    pg.evaluate(schau, True)
    assert gemessen()[-1] is True and not pg.fehler


def test_fremder_text_bleibt_text(browser):
    pg = seite(browser)
    pg.evaluate("""nachricht({art:'zuletzt',eintraege:[{nr:1,text:'<img src=x onerror=alert(1)>',mehr:'<b>x</b>',wann:'1'}]});nachricht({art:'lage',zustand:'denkt',mikrofon:'name',tut:'<b>fett</b>'})""")
    assert pg.inner_text("h1") == "<b>fett</b>" and pg.evaluate("document.querySelectorAll('main img, h1 b').length") == 0
    pg.click(".letztes")
    assert "<img" in pg.inner_text(".liste") and pg.evaluate("document.querySelectorAll('main img').length") == 0


@pytest.mark.parametrize("frage", ["", "anrede=du&schrift=1.3", "sprache=en&ton=hell&schrift=1.15"])
def test_nichts_ist_abgeschnitten(browser, frage):
    zu_breit = "[...document.querySelectorAll('main *,header *')].filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1&&!e.closest('.figur')&&!e.matches('.gespraech,.nurohr')&&getComputedStyle(e).display!=='inline'&&getComputedStyle(e).overflowX==='visible').map(e=>e.className+':'+e.textContent.slice(0,40))"
    for breite in (940, 460):
        pg = seite(browser, "einstellungen/name", frage, breite)
        for r in ("name", "stimme", "zuhoeren", "aussehen", "darf", "denken", "schirme", "versuche"):
            pg.evaluate("r=>APP.show('einstellungen',r)", r)
            assert pg.evaluate(zu_breit) == [], (frage, breite, r)
        for s in ("hallo", "name", "anrede", "stimme", "aussehen", "denken", "auftrag", "anhalten", "nie"):
            pg.evaluate("s=>nachricht({art:'einrichten',schritt:s,schritte:['hallo','name','anrede','stimme','aussehen','denken','auftrag','anhalten','nie']})", s)
            assert pg.evaluate(zu_breit) == [], (frage, breite, s)
        assert not pg.fehler
        pg.close()


def bis(pg, js, ms=6000):  # wait_for_function geht nicht: Die Seite verbietet eval
    for _ in range(ms // 50):
        if pg.evaluate(js):
            return
        pg.wait_for_timeout(50)
    raise AssertionError(js)


def test_der_erste_start_von_vorn_bis_hinten(browser):
    """Mit dem gespielten Kern (beispiel.js). Mit dem wirklichen Gespräch: test_erster_start_seite.py."""
    pg = seite(browser, "einrichten", breite=880, hoehe=560)
    kommt = lambda t: bis(pg, f"document.querySelector('h1').textContent.includes({json.dumps(t)})", 20000)  # noqa: E731  was geschafft ist, geht von selbst weiter
    weiter = lambda: pg.click("footer .k.voll")  # noqa: E731
    kommt("Hallo. Halten Sie diese Taste")
    assert not pg.is_visible("footer .k.voll")
    pg.keyboard.down("ShiftRight")
    kommt("Ich höre")
    pg.keyboard.up("ShiftRight")
    kommt("Klar und deutlich"), kommt("Wie soll ich heissen?")
    pg.fill("input.gross", "Kiwi")
    pg.keyboard.press("Enter")
    kommt("Rufen Sie mich einmal")
    assert "Kiwi, hörst du mich?" in pg.inner_text(".gehoert")
    kommt("Sagen wir du oder Sie?")
    pg.check("input[value=du]")
    bis(pg, "document.getElementById('en').textContent==='Und wie nenne ich dich?'")
    assert pg.evaluate("document.title") == "Kiwi"
    weiter(), kommt("So klinge ich"), weiter(), kommt("für deine Augen"), weiter(), kommt("erster Auftrag")
    pg.click(".wahl")
    kommt("So einfach ist das"), kommt("du hältst mich an")
    pg.keyboard.press("Escape"), pg.keyboard.press("Escape")
    kommt("Ich stehe still"), kommt("Das tue ich nie")
    pg.click("#kopf button")
    kommt("du hältst mich an")
    pg.click("footer button:has-text('Überspringen')")
    kommt("Das tue ich nie"), weiter()
    bis(pg, "document.documentElement.dataset.seite==='start'")
    klicks = [d for d in pg.raus if d.get("was") == "einrichten"]
    assert {frozenset(d) for d in klicks} == {frozenset(("art", "was", "tat", "wert", "feld", "gang"))}  # die App prüft jedes Feld (app_window.py)
    assert not [d for d in pg.raus if d["art"] in ("setze", "schritt")] and not pg.fehler  # alles geht durch das Gespräch


def wert(pg, id_):
    return pg.evaluate("i=>APP.state.values[i]", id_)


def test_erst_die_letzte_antwort_des_kerns_gilt(browser):
    """Zwei schnelle Klicks, die erste Antwort ist ein Nein: Es darf weder der zweite Klick verloren gehen noch ein falscher Wert stehen bleiben."""
    pg = seite(browser, None)
    n = lambda d: pg.evaluate("d=>nachricht(d)", d)  # noqa: E731
    n({"art": "einstellungen", "werte": {"freigabe.countdown_s": 3, "freigabe.ja_ohne_taste": True, "pfoertner.zahlwoerter": True}})
    pg.evaluate("APP.change('freigabe.countdown_s',5);APP.change('freigabe.countdown_s',10)")
    n({"art": "abgelehnt", "id": "freigabe.countdown_s", "grund": "x"})
    assert wert(pg, "freigabe.countdown_s") == 10
    n({"art": "abgelehnt", "id": "freigabe.countdown_s", "grund": "x"})
    assert wert(pg, "freigabe.countdown_s") == 3
    pg.evaluate("APP.change('freigabe.ja_ohne_taste',false);APP.change('pfoertner.zahlwoerter',false)")
    n({"art": "abgelehnt", "id": "freigabe.ja_ohne_taste", "grund": "x"})
    assert wert(pg, "freigabe.ja_ohne_taste") is True and wert(pg, "pfoertner.zahlwoerter") is False


def test_eine_nachricht_verschluckt_keinen_klick_und_keinen_satz(browser):
    pg = seite(browser, "einstellungen/denken")
    k = pg.locator("input[value='claude-opus-5-6']").bounding_box()
    pg.mouse.move(k["x"] + 5, k["y"] + 5)
    pg.mouse.down()
    pg.evaluate("nachricht({art:'lage',zustand:'ruht',mikrofon:'name'});nachricht({art:'kosten',heute:1,monat:2})")
    pg.mouse.up()
    assert wert(pg, "gehirn.modell") == "claude-opus-5-6"
    pg = seite(browser)
    pg.click(".pille input")
    pg.keyboard.type("Öffne den ")
    pg.evaluate("nachricht({art:'lage',zustand:'denkt',mikrofon:'name',tut:'x'})")
    pg.keyboard.type("Kalender")
    assert pg.input_value(".pille input") == "Öffne den Kalender" and pg.inner_text(".dazu") == "Anhalten"
    pg.evaluate("nachricht({art:'einstellungen',werte:{anrede:'du'}})")
    assert pg.input_value(".pille input") == "Öffne den Kalender" and pg.evaluate("document.activeElement.matches('.pille input')")


def test_jedes_modell_hat_seinen_eigenen_satz_und_keiner_verspricht_einen_preis_den_er_nicht_kennt(browser):
    from morph.common import costs
    from morph.app.app_feed import AppFeed
    pg = seite(browser, "einstellungen/denken")
    modelle = AppFeed._models()
    pg.evaluate("w => nachricht({art: 'einstellungen', wahl: {'gehirn.modell': w}})", modelle)
    saetze = {m["wert"]: pg.locator(f"label:has(input[value='{m['wert']}']) small").inner_text() for m in modelle}
    assert len(set(saetze.values())) == len(modelle) and all(saetze.values())
    for m, satz in saetze.items():
        assert ("Preis noch fehlt" in satz) == (m not in costs.PRICES), (m, satz)
    pg.close()


def test_auf_eine_taste_wartet_er_nur_solange_man_dort_ist(browser):
    for weg in ("pg.click('[data-r=stimme]')", "pg.keyboard.press('Escape')", "pg.click('#kopf button')"):
        pg = seite(browser, "einstellungen/zuhoeren")
        pg.click("button:has-text('Ändern')")
        eval(weg, {"pg": pg})  # noqa: S307 (eigene Zeilen von oben)
        assert [d["an"] for d in pg.raus if d.get("was") == "taste_waehlen"] == [True, False], weg
        pg.close()


def gemalt(pg):
    """[Platz der Figur, wie gross sie gemalt ist]. Wegen des Scheins ringsum ist die Leinwand immer 1.67-mal so gross wie ihr Platz."""
    m = pg.evaluate("(() => { const k = document.querySelector('.figur'), l = k.firstChild, c = l.shadowRoot?.querySelector('canvas'); return c ? [k.getBoundingClientRect().height, c.getBoundingClientRect().height] : null; })()")
    if m is None:
        pytest.skip("ohne WebGL steht hier nur der Umriss, und der wird von selbst mit kleiner")
    return m


LAGEN = ({"zustand": "ruht", "mikrofon": "name"}, {"zustand": "denkt", "tut": "Öffne den Kalender", "schritt": "öffnet Kalender"}, {"zustand": "ruht", "mikrofon": "aus"}, {"zustand": "karte"},
         {"zustand": "denkt", "tut": "Such mir bitte drei günstige Flüge nach Lissabon für das zweite Wochenende im Februar und vergleiche die Preise mit dem …", "schritt": "liest swiss.com"},
         {"zustand": "fehler", "grund": "Das Kontingent ist aufgebraucht, es erneuert sich um 21.00 Uhr. Bis dahin kann ich nur, was ohne Claude geht."})


@pytest.mark.parametrize("schrift, platz", [(1, (1920, 1040)), (1, (1092, 574)), (1.3, (1092, 574)), (1.3, None)], ids=["gewöhnlich", "kleiner Laptop", "kleiner Laptop, sehr gross", "so klein wie möglich gezogen"])
def test_auf_der_startseite_steht_alles_still_und_nichts_liegt_aufeinander(browser, schrift, platz):
    """1092 x 574 bleibt von 1366 x 768 bei 125 Prozent. Wie lang der Satz auch ist: Figur und Feld bleiben, wo sie sind, und die Zeile mit dem Letzten liegt darunter."""
    b, h = window_size("start", schrift, platz) if platz else window_size("mindestens", schrift, (1920, 1040))
    pg = seite(browser, "start", f"schrift={schrift}&leiste=system", b, h)
    orte = set()
    for lage in LAGEN:
        pg.evaluate("d => nachricht({art: 'lage', ...d})", lage)
        pg.wait_for_timeout(120)
        m = pg.evaluate("""(() => { const q = s => document.querySelector(s)?.getBoundingClientRect(), f = q('.mitte .figur'), t = q('.sagt'), k = q('.tat .pille') || q('.tat .k'), l = q('.letztes'), d = q('.dazu button');
            return { figur: f.top, kopf: q('main').top, spitze: f.top + f.height * .2, koerper: f.top + f.height * .8, titel: q('h1').top, text: t.bottom, dazu: d ? d.bottom : 0, feld: k.top, unten: k.bottom, letztes: l.top, rechts: k.right }; })()""")
        orte.add((round(m["figur"]), round(m["titel"]), round(m["feld"])))
        assert m["koerper"] <= m["titel"] and m["spitze"] >= m["kopf"] and max(m["text"], m["dazu"]) <= m["feld"] and m["unten"] <= m["letztes"] and m["rechts"] <= b, (lage, m)
        platz_, bild = gemalt(pg)
        assert bild == pytest.approx(platz_ * 1.67, rel=.03)
    assert len(orte) == 1, orte
    pg.close()


def test_auch_in_der_app_ist_er_die_gewaehlte_figur(browser):
    """Auf der Startseite, im ersten Start und wenn man sie umstellt, während sie zu sehen ist (gesprochen oder an der Bühne)."""
    wer = "(() => { const l = [...document.querySelectorAll('.figur > *')]; return l.map(e => [e.localName, e.palette || '', Math.abs(e.offsetWidth - parseFloat(getComputedStyle(e.parentNode).width)) < 1]); })()"
    for ort, frage, soll in (("start", "", ["dirigent-morph", "", True]), ("start", "figur=aurora", ["dirigent-aurora", "aurora", True]), ("start", "figur=aurora&ton=hell", ["dirigent-aurora", "perle", True]), ("einrichten", "figur=aurora", ["dirigent-aurora", "aurora", True])):
        pg = seite(browser, ort, frage)
        if not pg.evaluate("document.createElement('dirigent-aurora').works"):
            pytest.skip("kein WebGL 2")
        assert pg.evaluate(wer) == [soll], (ort, frage)
        pg.evaluate("nachricht({art:'einstellungen',werte:{'buehne.skin':'aurora','aurora.look':'perle'}})")
        assert pg.evaluate(wer) == [["dirigent-aurora", "perle", True]]
        pg.evaluate("nachricht({art:'einstellungen',werte:{'buehne.skin':'morph'}})")
        assert pg.evaluate(wer) == [["dirigent-morph", "", True]] and not pg.fehler
        pg.close()


def test_ohne_grafikkarte_wird_auch_der_umriss_grau_wenn_das_mikrofon_aus_ist(browser):
    pg = browser.new_page(viewport={"width": 520, "height": 580}, reduced_motion="reduce")
    pg.add_init_script("HTMLCanvasElement.prototype.getContext = (a => function (t, ...r) { return t === 'webgl2' ? null : a.call(this, t, ...r); })(HTMLCanvasElement.prototype.getContext)")
    pg.goto(f"{(APP / 'app.html').as_uri()}?leiste=system#beispiel/start")
    pg.wait_for_timeout(500)
    grau = "getComputedStyle(document.querySelector('.figur svg')).filter"
    for mikrofon, soll in (("name", "none"), ("aus", "grayscale(1)"), ("taste", "none")):
        pg.evaluate("m => nachricht({art: 'lage', zustand: 'ruht', mikrofon: m})", mikrofon)
        assert pg.evaluate(grau) == soll
    pg.close()


@pytest.mark.parametrize("sprache, tasten", [("de", "LÖÄ"), ("en", "L;'")])
def test_die_gezeichnete_tastatur_ist_die_der_sprache(browser, sprache, tasten):
    pg = seite(browser, "einrichten", f"schritt=hallo&sprache={sprache}", 880, 580)
    assert "".join(pg.evaluate("[...document.querySelectorAll('.tastatur>div:first-child kbd')].slice(0,3).map(k => k.textContent)")) == tasten
    pg.close()


def test_im_schmalen_ersten_start_liegt_die_figur_nicht_auf_der_frage(browser):
    pg = seite(browser, "einrichten", "schritt=anrede&leiste=system", 880, 580)
    gross = gemalt(pg)
    pg.set_viewport_size({"width": 460, "height": 580})
    pg.wait_for_timeout(300)
    klein = gemalt(pg)
    assert klein[0] < gross[0] and all(bild == pytest.approx(platz * 1.67, rel=.03) for platz, bild in (gross, klein))
    pg.close()


def test_suche_im_schmalen_fenster(browser):
    pg = seite(browser, "einstellungen", breite=460)
    pg.click(".suche input")
    pg.keyboard.type("stimme")
    assert pg.input_value(".suche input") == "stimme" and pg.locator(".inhalt button.reihe").count() >= 2
    pg.click("#kopf button")
    assert pg.is_visible("[data-r=darf]")


def test_die_sprache_wechselt_auch_mitten_im_ersten_start(browser):
    for s in ("name", "stimme", "aussehen", "auftrag", "anhalten", "nie"):
        pg = seite(browser, "einrichten", "schritt=" + s)
        vorher = len(pg.raus)
        pg.evaluate("nachricht({art:'einstellungen',werte:{sprache:'en'}})")
        t = pg.inner_text("main")
        assert not re.search(r"\b(ich|nie|Taste|Anhören|Dunkel|Weiter|Überspringen|Minute[n]?)\b", t), (s, t)
        assert not [d for d in pg.raus[vorher:] if d.get("was") == "einrichten"], s
        pg.close()


def test_kaputte_nachrichten_halten_die_seite_nicht_an(browser):
    pg = seite(browser, "einstellungen/schirme")
    for d in ({"art": "einstellungen", "wahl": {"mund.stimme": [None, 3], "ohr.mikrofon": {}}, "schirme": {}, "extra": [None]}, {"art": "einstellungen", "schirme": [{"wert": 1, "x": "a"}], "werte": {"tasten.sprechen": 7}}, {"art": "abgelehnt"}, {"art": "zuletzt"},
              {"art": "protokoll", "zeilen": [None]}, {"art": "lage"}, {"art": "lage", "zustand": "gibtsnicht"}, {"art": "kosten"}, {"art": "einrichten", "schritte": []}, {"art": "einrichten", "schritte": ["x"]}, {"art": "ansicht", "seite": "x"}, {"art": "gehoert"}):
        pg.evaluate("d=>nachricht(d)", d)
    for r in ("stimme", "zuhoeren", "schirme"):
        pg.evaluate("r=>APP.show('einstellungen',r)", r)
        assert pg.inner_text(".inhalt h1")
    pg.evaluate("APP.show('start')")
    assert pg.inner_text("h1") == "Einen Moment" and not pg.fehler  # was er nicht kennt, behauptet er nicht


def test_eine_lage_ohne_zustand_nimmt_anhalten_nicht_weg(browser):
    pg = seite(browser)
    pg.evaluate("nachricht({art:'lage',zustand:'denkt',mikrofon:'name',tut:'x'});nachricht({art:'lage',mikrofon:'aus'})")
    assert pg.inner_text(".tat") == "Anhalten" and pg.inner_text("h1") == "x"
