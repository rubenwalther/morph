"""Eine Karte, die auf ein Ja wartet, liegt zuoberst, und ein Ja entsteht nur auf ihren sichtbaren Knöpfen: Liegt etwas anderes darüber, meint der Klick darauf dieses andere. Auf der echten Seite in Chromium mit
dem echten Fang; ohne Browser laufen nur die Teile ohne Seite. Wie sich Windows' eigene Fenster stapeln, lässt sich hier nicht prüfen."""
import re

import pytest

from buehne_im_browser import ImBrowser
from morph.addon_host import addons
from morph.overlay import stage
from morph.common import configuration
from test_addons import bis, halter  # noqa: F401
from test_bedienung_seite import browser  # noqa: F401
from test_lernkarte import DORT, HIER, h, uebt  # noqa: F401
from test_reflex_zeichen_seite import UEBEN
from test_sammelkarte_seite import viele

WEB = configuration.ROOT / "morph" / "web"
W = UEBEN | {"bisher": "bisher {wert}", "stopp": "Stopp"}
B, H = 1280, 760
FELDER = {"links": [60, 60, 760, 700], "rechts": [520, 60, 1220, 700], "mitte": [330, 160, 950, 600], "alles": [0, 36, 1280, 720]}
GEZOGEN = {"auf die Karte": [.7, .6], "in die Mitte": [.5, .5], "nach links": [.3, .5]}  # wohin der Nutzer die Übungskarte selbst zog


# -- Ohne Browser ----------------------------------------------------------------------------------------------------------------------------------
def test_nichts_auf_der_buehne_hat_eine_hoehere_ebene_als_die_karte():
    """Jede Ebene, die irgendwo in den Dateien der Bühne steht, auch in einer, die erst noch dazukommt. Über der Karte liegt nur die Linie, an der eyes.py ein Foto erkennt: Dann gibt es keine Knöpfe."""
    ebenen = []
    for p in [*WEB.glob("*.css"), *WEB.glob("*.js"), *(WEB / "sammelkarte").glob("*.*")]:
        text = re.sub(r"/\*.*?\*/", "", p.read_text(encoding="utf-8"), flags=re.S)
        ebenen += [(int(z), wer.strip().splitlines()[-1]) for wer, z in re.findall(r"([^{}]*)\{[^{}]*?z-index:\s*(\d+)", text)] + [(int(z), p.name) for z in re.findall(r"zIndex(?:\s*[:=]\s*|\s*=\s*q\.z\s*=\s*)(\d+)", text)]
    karte = next(z for z, wer in ebenen if wer == "#karte")
    sammel = next(z for z, wer in ebenen if wer == ".sk-platz")
    assert len(ebenen) > 25 and [(z, wer) for z, wer in ebenen if z >= karte] == [(karte, "#karte"), (99, ".fotolinie")]
    assert all(wer.startswith(".sk-") for z, wer in ebenen if sammel <= z < karte)  # über der Sammelkarte liegt nur, was von ihr selbst wegfliegt


# -- Im Browser -------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def auf(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    da = []

    def bau(**mehr):
        s = ImBrowser(browser, **{"breite": B, "hoehe": H, "ohne_grafik": True, "ruhig": True} | mehr)
        da.append(s)
        s.steht()
        return s
    yield bau
    for s in da:
        fehler = [f for f in s.fehler if "GPU" not in f]
        s.zu()
        assert not fehler, fehler


def uebe(s, feld, **mehr):
    s.send(**{"art": "reflex", "was": "uebt", "titel": "Blockspiel", "nr": 2, "form": "punkte", "griffe": [], "ziel": 10, "hoechstens": 30, "davor": [{"sekunden": 12, "punkte": 4, "griffe": [], "kurve": [[0, 0], [12, 4]]}], "worte": W, "meidet": feld, **mehr})


DA = "q => { const e = document.querySelector(q); if (!e) return null; const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.visibility === 'visible' && +s.opacity > .1 && r.width ? [r.left, r.top, r.right, r.bottom] : null; }"
# Was man an diesen Stellen zuoberst sieht: Alles nimmt dafür kurz die Maus an, sonst fände der Browser hinter der durchklickbaren Bühne nichts. Der Strich um die Karte und die Luft, durch die ihre Einträge
# fliegen, sind durchsichtig und zählen nicht
OBEN = """orte => { const s = document.createElement('style'); s.textContent = '*{pointer-events:auto!important}'; document.head.append(s);
  const wer = orte.map(([x, y]) => { const e = document.elementsFromPoint(x, y).find(e => !e.closest('#karte .lauf') && !e.matches('.sk-luft')); return !e ? '' : e.closest('#karte .knopf.ja,.sk-ja') ? 'ja' : e.closest('#karte,.sk-karte') ? 'karte' : e.closest('.rx') ? 'reflex' : e.closest('body > *')?.id || e.closest('body > *')?.className?.baseVal || String(e.closest('body > *')?.className || e.nodeName); }); s.remove(); return wer; }"""


def da(s, wahl): return s.js(DA, wahl)
def trifft(a, b): return bool(a and b) and min(a[2], b[2]) - max(a[0], b[0]) > 0 and min(a[3], b[3]) - max(a[1], b[1]) > 0
def netz(k, je=9): return [(x + .5, y + .5) for x in range(int(k[0]) + 2, int(k[2]) - 2, je) for y in range(int(k[1]) + 2, int(k[3]) - 2, je)]


def ohne_ecken(k): return [o for o in netz(k) if min(o[0] - k[0], k[2] - o[0]) > 24 or min(o[1] - k[1], k[3] - o[1]) > 24]  # sie sind rund: Dort sieht man, was dahinter liegt


def gemeldet(s, x, y):
    """Was der Fang dort nähme."""
    return next((f.action["was"] for f in s.fang.areas if f.hits(round(x * s.dpr), round(y * s.dpr))), None)


def pruefe(s, sammel=False):
    """Übungskarte, Zeile und Pille verdecken die Karte nie, und wo ein Ja entstünde, sieht man seinen Knopf."""
    wahl = ".sk-karte" if sammel else "#karte"
    k = da(s, wahl)
    s.stell((k[0] + k[2]) / 2, k[3] - 40)  # die Maus bei den Knöpfen: Was in der Nähe steht, ist jetzt gemeldet
    s.warte(700)
    k, rx = da(s, wahl), [q for w in ("#rx-uebt", "#rx-pille") if (q := da(s, w))]
    assert not [q for q in rx if trifft(q, k)], (k, rx)
    orte = [o for q in (k, *rx) for o in netz(q)]
    wer = dict(zip(orte, s.js(OBEN, [list(o) for o in orte])))
    falsch = [(o, wer[o]) for o in orte if gemeldet(s, *o) in ("ja", "nichtmehr") and wer[o] not in ("ja", "karte")]
    fremd = {wer[o] for o in ohne_ecken(k) if wer[o] not in ("ja", "karte")}
    l, o_, r, u = da(s, ".sk-ja" if sammel else "#karte .knopf.ja")
    daneben = [o for o in orte if gemeldet(s, *o) == "ja" and not (l - 1 <= o[0] <= r + 1 and o_ - 1 <= o[1] <= u + 1)]
    assert not daneben, (daneben[:5], (l, o_, r, u))
    assert not falsch and not fremd and "ja" in {gemeldet(s, *o) for o in orte} and "ja" in wer.values(), (falsch[:5], fremd)
    return rx


@pytest.mark.parametrize("zuerst", ["Übung", "Karte"])
@pytest.mark.parametrize("feld", FELDER)
def test_die_uebungskarte_liegt_nie_auf_der_karte(auf, feld, zuerst):
    s = auf()
    for was in (lambda: uebe(s, FELDER[feld]), s.karte) if zuerst == "Übung" else (s.karte, lambda: uebe(s, FELDER[feld])):
        was()
        s.warte(1700)  # die schmale Zeile kommt erst nach gut einer Sekunde
    pruefe(s)


@pytest.mark.parametrize("wo", GEZOGEN)
@pytest.mark.parametrize("schmal", [False, True])
def test_auch_wohin_er_sie_selbst_zog_weicht_sie_und_kommt_danach_dorthin_zurueck(auf, wo, schmal):
    s = auf()
    s.send(art="reflexplatz", wo=GEZOGEN[wo], schmal=schmal)
    uebe(s, FELDER["links"])
    s.warte(400)
    welche = "#rx-pille" if schmal else "#rx-uebt"
    vorher = da(s, welche)
    assert vorher
    s.karte()
    s.warte(500)
    pruefe(s)
    s.send(art="karte_weg")
    s.warte(400)
    assert da(s, welche) == pytest.approx(vorher, abs=1)


@pytest.mark.parametrize("feld", ["links", "alles"])
def test_auch_auf_der_sammelkarte_liegt_sie_nie(auf, feld):
    s, sammlung = auf(), viele(34)
    uebe(s, FELDER[feld])
    s.warte(1700)
    s.karte("Soll ich diese 34 löschen?", "Downloads", sammlung.content(), sammlung=sammlung.data())
    s.bis("SAMMELKARTE.state().isReady")
    pruefe(s, sammel=True)


def test_findet_sie_neben_der_karte_keinen_platz_ist_sie_so_lange_weg(auf):
    s = auf(breite=1100, hoehe=640)
    uebe(s, [250, 150, 750, 550])
    s.warte(300)
    vorher = da(s, "#rx-uebt")
    s.karte(inhalt="Guten Tag, die Heizung im dritten Stock ist seit gestern kalt.\n" * 12)
    s.warte(500)
    assert vorher and da(s, "#rx-uebt") is None and da(s, "#karte") and "ja" in s.knoepfe()
    s.stell(*[(a + b) / 2 for a, b in ((vorher[0], vorher[2]), (vorher[1], vorher[3]))])  # wo sie stand, lässt sie sich so lange auch nicht greifen
    s.warte(300)
    assert "reflexzug" not in s.knoepfe()
    s.send(art="karte_weg")
    s.warte(400)
    assert da(s, "#rx-uebt") == pytest.approx(vorher, abs=1)


def test_ein_klick_auf_die_uebungskarte_ist_nie_ein_ja(auf):
    """Der Befund selbst: Wer sie wegziehen wollte, stimmte zu."""
    s = auf()
    uebe(s, FELDER["links"])
    s.warte(300)
    s.karte()
    s.warte(900)
    rx = da(s, "#rx-uebt")
    if rx is None:  # sie wich ganz: Dort, wo sie stand, ist jetzt nur die Karte
        return
    s.fang.DOUBLE_S = 0
    for x, y in netz(rx, 60):
        s.geh(x, y, 2)
        s.warte(700)
        s.click()
    assert not [t for t in s.tat if t["was"] in ("ja", "nichtmehr", "nein")]


def test_laeuft_ein_reflex_bleibt_sein_stopp_neben_der_karte(auf):
    """Die Pille ist klein: Sie findet immer einen Platz, und ihr Knopf hält den Reflex an, nicht die Karte."""
    s = auf()
    s.karte()
    s.send(art="reflex", was="laeuft", titel="Blockspiel", meidet=FELDER["links"], worte=W, spaet=0)
    s.warte(1700)
    assert pruefe(s)
    q = da(s, "#rx-pille .stopp")
    s.geh((q[0] + q[2]) / 2, (q[1] + q[3]) / 2)
    s.warte(300)
    assert s.click() and s.tat[-1] == {"was": "halt"}


# Wie weit der Knopf "Ja" bei jedem Bild von dem Ort entfernt ist, an dem ein Klick gerade als Ja gälte
GLEITET = """(() => { window.schief = 0; let ja = null; const log = console.log.bind(console);
  console.log = t => { if (String(t).startsWith('FLAECHEN:')) ja = JSON.parse(t.slice(9)).f.find(f => f.tue.was === 'ja') || null; log(t); };
  const sieh = () => { const r = document.querySelector('#karte .knopf.ja').getBoundingClientRect(); if (ja && !ja.in) window.schief = Math.max(window.schief, Math.abs(ja.k[0] - r.left), Math.abs(ja.k[1] - r.top)); requestAnimationFrame(sieh); }; sieh(); })()"""


def test_gleitet_die_karte_gilt_kein_ja_wo_der_knopf_eben_noch_stand(auf):
    """Gemeldet wird sonst nur alle paar Zehntelsekunden, wenn die Maus ruht: So lange gälte dort, wo der Knopf war, weiterhin ein Ja."""
    s = auf(ruhig=False)
    s.karte()
    s.steht()
    s.warte(900)
    vorher = da(s, "#karte .knopf.ja")
    s.js(GLEITET)
    s.send(art="bedienung", figur=1.5, schrift=1)  # die Figur wird grösser, die Karte rückt zur Seite
    s.warte(900)
    assert abs(da(s, "#karte .knopf.ja")[0] - vorher[0]) > 15 and s.js("window.schief") <= 3
    assert gemeldet(s, *[(a + b) / 2 for a, b in zip(da(s, "#karte .knopf.ja")[:2], da(s, "#karte .knopf.ja")[2:])]) == "ja"  # und am neuen Ort gilt es wieder


def test_den_klick_bekommt_was_man_sieht_auch_ohne_karte(auf):
    """Die Übungskarte liegt auf der Figur, weil er sie dorthin zog: Dann meint er sie, nicht die Figur darunter."""
    s = auf()
    x, y = s.steht()
    s.send(art="reflexplatz", wo=[x / B, (y + 6) / H], schmal=False)
    uebe(s, FELDER["links"])
    s.warte(300)
    s.stell(x, y + 6)
    s.warte(300)
    rx = da(s, "#rx-uebt")
    assert trifft(rx, (x, y, x + 1, y + 1)) and gemeldet(s, x, y + 6) == "reflexzug"


# Alles andere, was auf der Bühne liegen kann, hier mit Gewalt mitten auf die Karte geschoben: So nah kommt es ihr sonst kaum, aber die Ebene muss auch dann stimmen
AUF_DER_BUEHNE = {
    "Tafel": (lambda s: s.send(art="zeichne", dauer_ms=60000, formen=[{"form": "tafel", "nr": "f1", "text": "Bremsweg", "x": 700, "y": 200, "x2": 1200, "y2": 640}]), ".brett"),
    "Merkzettel": (lambda s: s.send(art="zettel", an=True, zettel=[{"name": "heute", "titel": "Heute", "art": "haken", "eintraege": [{"text": "Milch"}]}]), "#zettel"),
    "Helfer": (lambda s: s.send(art="chips", chips=[{"name": "Laden", "text": "liest die Preise", "zustand": "arbeitet"}]), "#chips"),
    "Aufnahme": (lambda s: s.send(art="aufnahme", an=True, text="Ich sehe zu"), "#aufnahme"),
    "Untertitel": (lambda s: s.send(art="prompt", text="Vergleich mir die Preise"), "#prompt"),
    "Stoppuhr": (lambda s: s.send(art="stoppuhr", an=True, zustand="bereit"), "#stoppuhr"),
    "Eingabe": (lambda s: s.send(art="eingabe", an=True), "#platte"),
    "Pille beim Zuschauen": (lambda s: s.send(art="zuschauen", an=True, neu=True, satz="Schaut zu", was="", knopf="Beenden", kasten=[100, 80, 640, 500]), "#schau .pille"),
    "Pille eines Reflexes": (lambda s: s.send(art="reflex", was="laeuft", titel="Blockspiel", meidet=None, worte=W, spaet=0), "#rx-pille"),
    "Lupe": (lambda s: s.js("() => { const e = document.createElement('div'); e.className = 'lupe da'; document.body.append(e); }"), ".lupe"),
    "Welle": (lambda s: s.js("() => { const e = document.createElement('div'); e.className = 'welle'; document.body.append(e); }"), ".welle"),
    "Figur": (lambda s: None, "#figur"),
    "Tropfen": (lambda s: None, ".tropfen"),
    "Kreuz": (lambda s: None, "#kreuz"),
    "Wort am Knopf": (lambda s: None, ".wort"),
    "Strich eines Reflexes": (lambda s: None, "#rx-faden"),
    "Zeichenfläche": (lambda s: None, "#flaeche"),
}


@pytest.mark.parametrize("was", AUF_DER_BUEHNE)
def test_was_auch_immer_auf_die_karte_geraet_liegt_darunter(auf, was):
    s = auf()
    s.karte()
    s.warte(300)
    mache, wahl = AUF_DER_BUEHNE[was]
    mache(s)
    s.warte(300)
    k = da(s, "#karte")
    s.js("""([wahl, x, y]) => { const e = document.querySelector(wahl); for (const [n, v] of Object.entries({ position: 'fixed', display: 'block', left: x - 90 + 'px', top: y - 60 + 'px', right: 'auto', bottom: 'auto', width: '180px', height: '120px', margin: 0, transform: 'none', translate: 'none', visibility: 'visible', opacity: 1, transition: 'none' })) e.style.setProperty(n.replace(/[A-Z]/g, c => '-' + c.toLowerCase()), v, 'important'); }""",
         [wahl, (k[0] + k[2]) / 2, k[3] - 60])
    orte = ohne_ecken(k)
    assert set(s.js(OBEN, [list(o) for o in orte])) <= {"karte", "ja"}


@pytest.mark.parametrize("breite, hoehe, schrift, zeilen", [(1280, 760, 1, 2), (1280, 720, 1.3, 30), (1024, 600, 1, 60), (1536, 816, 1.3, 14)])
def test_die_eingabe_liegt_nie_auf_den_knoepfen(auf, breite, hoehe, schrift, zeilen):
    """Das Feld darin ist ein eigenes Fenster und liegt über der Bühne: Hier hilft keine Ebene, es muss daneben stehen, auch wenn die Karte fast den ganzen Bildschirm braucht."""
    s = auf(breite=breite, hoehe=hoehe, werte={"buehne": {"schrift": schrift}})
    s.bedienung.show_size()
    for platz in ((.9, .5), (.5, .85), (.1, .9), (.92, .92)):
        s.send(art="platz", wo=list(platz))
        s.warte(80)
        s.send(art="eingabe", an=True)
        s.karte(inhalt="Guten Tag, die Heizung im dritten Stock ist seit gestern kalt.\n" * zeilen)
        s.steht()
        feld = da(s, "#platte")
        assert feld and not [w for w in ("ja", "nein") if trifft(feld, da(s, f"#karte .knopf.{w}"))], (platz, feld, da(s, "#karte .knopf.ja"))
        s.send(art="eingabe", an=False)
        s.send(art="karte_weg")
        s.send(art="zustand", zustand="idle")


# -- Die zweite Bühne: ein eigenes Fenster auf dem anderen Bildschirm (reflex_card.py) ----------------------------------------------------------------
def auf_dem(b, schirm): b.screen = dict(zip(("links", "oben", "breite", "hoehe"), schirm))


def test_wartet_dort_eine_karte_ist_die_zweite_buehne_so_lange_nicht_zu_sehen(h):  # noqa: F811
    """Ihre Lernkarte weiss nichts von der Karte der ersten, und wessen Fenster oben liegt, entscheidet, welches zuletzt umzog."""
    h.k.send(uebt())
    h.eng()
    [n] = h.neue
    auf_dem(n, DORT)
    auf_dem(h.d.stage, HIER)
    schlaf = lambda: [p["an"] for p in n.post if p["art"] == "schlaf"]  # noqa: E731
    assert h.k.is_over_there and schlaf() == [False]
    h.d.stage.card_is_open = True  # auf dem Bildschirm mit dem Spiel: Die beiden begegnen sich nicht
    h.k.check()
    assert schlaf() == [False]
    auf_dem(h.d.stage, DORT)  # die Bühne zog für die Karte hinüber
    h.k.check()
    h.k.check()
    assert schlaf() == [False, True]
    h.k.send({"art": "reflex", "was": "stand", "haende": 5})  # der Reflex merkt davon nichts
    h.d.stage.card_is_open = False
    h.k.check()
    assert schlaf() == [False, True, False] and h.k.is_over_there
    h.d.stage.card_is_open = True
    h.k.check()
    h.k.send({"art": "reflex", "was": "weg"})
    h.d.stage.card_is_open = False
    h.k.check()
    assert schlaf() == [False, True, False, True, True] and not h.k.is_over_there  # ist er fertig, bleibt sie weg


def test_steht_die_karte_schon_da_kommt_die_zweite_buehne_gar_nicht_erst_hervor(h):  # noqa: F811
    auf_dem(h.d.stage, DORT)
    h.d.stage.card_is_open = True
    h.k.send(uebt())
    h.eng()
    [n] = h.neue
    assert h.k.is_over_there and [p["an"] for p in n.post if p["art"] == "schlaf"] == [True]  # die Attrappe sagt nicht, wo sie liegt: im Zweifel weg
    h.d.stage.card_is_open = False
    h.k.check()
    assert n.post[-1] == {"art": "schlaf", "an": False}


def test_die_buehne_sagt_ob_eine_karte_dasteht():
    b = stage.Stage(False, None)
    assert b.card_is_open is False
    b.send({"art": "karte", "aktion": "x"})
    assert b.card_is_open is True
    b.send({"art": "karte_weg"})
    assert b.card_is_open is False


# -- Ein Add-on: auch ein eigenes Fenster, und ein Moment liegt sonst über der Bühne (addons.py) ------------------------------------------------------
def test_ein_moment_geht_unter_die_buehne_sobald_dort_eine_karte_steht(halter):  # noqa: F811
    """Eine Karte zur Freigabe beendet ihn ohnehin. Eine blosse Frage ("Soll ich ihn reparieren?") lässt ihn stehen: Dann liegt sie über ihm."""
    hh = halter
    a = hh.dazu("glanz", dauer_s=8)
    hh.d.stage.card_is_open = False
    hh.a._show(a, {})
    bis(lambda: hh.a.runs["glanz"].ready_at is not None)
    hh.takt(0.02, 3)
    assert not [x for x in hh.erhalten("glanz") if x["art"] == "unter"]
    hh.d.stage.card_is_open = True
    hh.takt(0.02, 3)
    bis(lambda: [x for x in hh.erhalten("glanz") if x["art"] == "unter"])
    assert len([x for x in hh.erhalten("glanz") if x["art"] == "unter"]) == 1 and "glanz" in hh.a.runs


def test_unter_die_buehne_legt_der_prozess_jedes_seiner_fenster():
    gelegt = []
    stand = {"start": {"ueber": True}, "liegt": [("bild1", [0, 0, 10, 10], {11}), ("bild2", [10, 0, 10, 10], {11})]}
    addons.below_the_stage(stand, lambda *a: gelegt.append((stand["start"]["ueber"], *a)))
    assert gelegt == [(False, "bild1", [0, 0, 10, 10], {11}), (False, "bild2", [10, 0, 10, 10], {11})]
