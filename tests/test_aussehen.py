"""Das Aussehen (0.9.0): Farben, Schrift und die neuen Nachrichten der Bühne. Gerechnet wird mit den Werten aus buehne.css, gelaufen wird in node mit Attrappen."""
import base64
import json
import re
import shutil
import subprocess

import pytest

from morph.overlay import stage
from morph.common import configuration

WEB = configuration.ROOT / "morph" / "web"
CSS, JS, TAFEL, MODELL, HTML = ((WEB / n).read_text(encoding="utf-8") for n in ("buehne.css", "figuren.js", "tafel.js", "modell.js", "buehne.html"))
OHNE_SCHRIFT = "\n".join(z for z in CSS.splitlines() if not z.startswith("@font-face"))


def werte(kopf: str) -> dict[str, str]:
    block = CSS[CSS.index(kopf) + len(kopf):]
    return dict(re.findall(r"--([\w-]+):([^;]+);", re.sub(r"/\*.*?\*/", "", block[:block.index("\n}")], flags=re.S)))


DUNKEL = werte(":root{")
HELL = DUNKEL | werte(':root[data-tafel="hell"]{')
KLASSISCH = DUNKEL | werte(':root[data-tafel="klassisch"] :is(#tafel,.brett){')  # gilt nur auf der Tafel


def farbe(w: str) -> tuple[float, ...]:
    if w.startswith("#"):
        w = w[1:] if len(w) == 7 else "".join(c * 2 for c in w[1:])
        return (*(int(w[i:i + 2], 16) for i in (0, 2, 4)), 1.0)
    return tuple(float(x) for x in re.search(r"rgba\(([^)]+)\)", w)[1].split(","))


def ueber(oben, unten):
    return (*(o * oben[3] + u * (1 - oben[3]) for o, u in zip(oben[:3], unten[:3])), 1.0)


def kontrast(schrift: str, *flaechen: str) -> float:
    grund = farbe(flaechen[0])
    for f in flaechen[1:]:
        grund = ueber(farbe(f), grund)

    def hell(c):
        r, g, b = ((x / 255 / 12.92) if x / 255 <= .03928 else ((x / 255 + .055) / 1.055) ** 2.4 for x in c[:3])
        return .2126 * r + .7152 * g + .0722 * b
    a, b = sorted((hell(ueber(farbe(schrift), grund)), hell(grund)), reverse=True)
    return (a + .05) / (b + .05)


@pytest.mark.parametrize("t", [DUNKEL, HELL], ids=["dunkel", "hell"])
def test_jede_schrift_ist_lesbar(t):
    for name in ("tinte", "matt", "mint", "bern", "blau", "rot-text"):
        assert kontrast(t[name], t["grund"]) >= 4.5 and kontrast(t[name], t["grund-hoch"]) >= 4.5, name
    assert kontrast(t["tinte"], t["grund-hoch"], t["vertieft"]) >= 4.5 and kontrast(t["bern"], t["grund-hoch"], t["vertieft"]) >= 4.5
    assert all(kontrast(t[auf], t[f]) >= 4.5 for auf, f in (("auf-gelb", "gelb"), ("auf-mint", "mint"), ("auf-rot", "rot")))


def test_die_klassische_tafel_ist_lesbar_und_laesst_alles_andere_dunkel():
    assert all(kontrast(KLASSISCH[n], KLASSISCH["grund"]) >= 4.5 for n in ("tinte", "matt", "mint", "bern", "blau", "rot-text"))
    regeln = re.findall(r':root\[data-tafel="klassisch"\] ([^{]+)\{', CSS)
    assert regeln and all(x.startswith((":is(#tafel,.brett)", ".brett", "#tafel", ".fotogrund")) for x in regeln)  # .fotogrund: die Tafel auf einem Foto
    assert TAFEL.count("isClassic()") >= 4 and "'strich'" in TAFEL  # Kästen von Hand, Code im Kasten, Strich unter dem Titel


def test_die_schrift_an_der_figur_hat_nie_einen_rand_und_ist_doch_lesbar():
    """"sehr clean", kein weisser Rand um die Schrift. Lesbar hält sie allein ihre Farbe."""
    def stand(wo): return re.search(re.escape(wo) + r"\{[^}]*?--stand:(#\w+)", CSS)[1]
    regel = CSS[CSS.index("#stand,#anlauf,#chatzeichen{"):]
    assert "shadow" not in regel[:regel.index("}")] and "stroke" not in regel[:regel.index("}")] and "text-shadow" not in CSS
    oben, unten = (int(re.search(p, JS)[1]) for p in (r"Math\.min\(\.\.\.values\) >= (\d+)", r"Math\.max\(\.\.\.values\) <= (\d+)"))
    ruhig = '#figur.ruhiger-grund[data-grund="{}"]'
    assert kontrast(stand(ruhig.format("hell")), "#" + f"{oben:02x}" * 3) >= 4.5 and kontrast(stand(ruhig.format("dunkel")), "#" + f"{unten:02x}" * 3) >= 4.5
    assert kontrast(stand('#figur[data-grund="hell"]'), "#808080") >= 3.5 and kontrast(stand('#figur[data-grund="dunkel"]'), "#7f7f7f") >= 3.5  # genau dazwischen, der schlechteste Fall
    assert min(kontrast(stand("#figur"), g) for g in ("#ffffff", "#000000")) >= 3.9  # er weiss noch nicht, was darunter liegt


def test_die_sprechblase_steht_am_rand_nicht_hochkant():
    """Am 23.12. in Paint: Neben der Figur am Bildschirmrand stand der Satz Buchstabe unter Buchstabe. Ohne eigene Breite nimmt eine Blase nur den Platz bis zum Rand."""
    regel = CSS[CSS.index("#blase{"):]
    assert "width:max-content" in regel[:regel.index("}")] and "max-width:320px" in regel[:regel.index("}")]


def test_dunkel_ist_neutral_und_beide_kennen_dieselben_farben():
    for name in ("grund", "grund-hoch"):
        r, g, b, _ = farbe(DUNKEL[name])
        assert r == g == b  # wie die Claude-App, nie blaugrau
    farbig = {n for n, w in DUNKEL.items() if "#" in w or "rgba" in w} - {"nutzer", "nutzer-rand", "auf-gelb"}
    assert farbig <= set(werte(':root[data-tafel="hell"]{'))  # sonst bliebe im Hellen etwas dunkel
    assert '<html lang="de-CH" data-tafel="dunkel">' in HTML


def test_nichts_zeichnet_weich_was_dahinter_liegt_und_nichts_scheint_durch():
    assert "backdrop-filter" not in OHNE_SCHRIFT and "http" not in OHNE_SCHRIFT.replace("http://www.w3.org/2000/svg", "")
    assert all(farbe(t[n])[3] == 1 for t in (DUNKEL, HELL) for n in ("grund", "grund-hoch"))


def test_die_schriften_liegen_daneben_mit_lizenz():
    seite = [base64.b64decode(x) for x in re.findall(r"data:font/woff2;base64,([\w+/=]+)", stage.page())]
    assert seite == [(WEB / n).read_bytes() for n in ("PatrickHand-latin.woff2", "Inter-Morph.woff2")]  # die Handschrift braucht nur die klassische Tafel
    assert "SIL Open Font License" in (WEB / "Inter-OFL.txt").read_text(encoding="utf-8")


def test_ziffern_gleicher_breite_nur_wo_gezaehlt_wird():
    regel = CSS[CSS.index("html,body{"):CSS.index("}", CSS.index("html,body{"))]
    assert "tabular-nums" not in regel and "tabular-nums" in CSS[CSS.index("#stoppuhr .z{"):][:220]


def test_nichts_verdeckt_die_karte():
    """Aktion, Ziel und Tasten müssen zu sehen sein. Bei gleicher Ebene liegt oben, was im HTML später kommt."""
    ebene = {n: int(re.search(rf"^#{n}\{{[^}}]*?z-index:(\d+)", CSS, re.M)[1]) for n in ("karte", "chips", "stoppuhr", "prompt", "figur", "tafel", "zettel", "blase", "arbeit")}
    html = (WEB / "buehne.html").read_text(encoding="utf-8")
    assert ebene["karte"] == max(ebene.values()) and html.index('id="karte"') == max(html.index(f'id="{n}"') for n in ("karte", "chips", "stoppuhr"))


def test_die_seite_kennt_die_neuen_nachrichten():
    seite = stage.page()
    assert all(f"{n}: " in JS for n in ("stand", "helligkeit", "tafel", "klassisch")) and 'id="stand"' in seite and 'id="kl"' in seite and 'id="kr"' in seite
    assert "innerHTML" not in JS and "uHell" in MODELL and "classList.add('frei')" in TAFEL


NODE = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


def node(js: str):
    lauf = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-800:]
    return json.loads(lauf.stdout)


def teil(von: str, bis: str) -> str:
    return JS[JS.index(von):JS.index(bis)]


@NODE
@pytest.mark.parametrize("n, spalten", [(300, ""), (2400, "zwei"), (4000, "drei"), (20000, "drei gekappt"), (500000, "drei gekappt")])
def test_die_karte_kuerzt_nie_still(n, spalten):
    """Attrappe: So viele Zeichen gehen in jeder Breite auf den Bildschirm. Was nicht passt, steht als Zahl da."""
    aus = node("""
    const k = new Set(), innerHeight = 800, formBox = { ki: { textContent: 'x'.repeat(%d) }, kr: { textContent: '' } }, $ = id => formBox[id];
    const card = { classList: { add: x => k.add(x), remove: (...x) => x.forEach(y => k.delete(y)) }, get offsetHeight() { const platz = k.has('drei') ? 5000 : k.has('zwei') ? 3000 : k.has('breit') ? 1500 : 900; return 200 + 560 * formBox.ki.textContent.length / platz; } };
    """ % n + teil("const MAX_CARD_TEXT", "// Helpers:") + """
    fitCard(formBox.ki.textContent); console.log(JSON.stringify([[...k].join(' '), formBox.ki.textContent.replace('…', '').length, formBox.kr.textContent]));""")
    assert aus[0] == spalten and aus[1] + int(re.sub(r"\D", "", aus[2]) or 0) == n
    assert bool(aus[2]) == ("gekappt" in spalten)


@NODE
def test_die_zeile_hat_hoechstens_vierzig_zeichen_und_verschwindet_wenn_sie_leer_ist():
    aus = node("""
    const neu = () => { const k = new Set(); return { textContent: '', offsetWidth: 10, classList: { add: x => k.add(x), remove: x => k.delete(x), contains: x => k.has(x), toggle: (x, an) => an ? k.add(x) : k.delete(x) } }; };
    const box = { children: [neu(), neu()] }, figure = neu(), $ = () => box, measureLabel = () => {}; let statusFront = 0;
    """ + teil("function showStatus", "// How light is it") + """
    const da = () => box.children.filter(e => e.classList.contains('da')).map(e => e.textContent), aus = [];
    for (const t of ['Liest Seite 3', 'Liest Seite 3', 'x'.repeat(90), '', null, 'Fertig']) { showStatus(t); aus.push([da(), figure.classList.contains('steht')]); } console.log(JSON.stringify(aus));""")
    assert aus[0] == aus[1] == [["Liest Seite 3"], True] and len(aus[2][0]) == 1 and len(aus[2][0][0]) == 40
    assert aus[3] == aus[4] == [[], False] and aus[5] == [["Fertig"], True]


@NODE
def test_das_tempo_beim_mitlesen_richtet_sich_nach_der_stimme():
    aus = node("""
    let jetzt = 1000; const performance = { now: () => jetzt }, clamp = (v, a, b) => Math.min(Math.max(v, a), b);
    """ + teil("let msPerChar", "const highlightAll") + """
    const aus = [msPerChar]; for (const ms of [80, 80, 80, 500, 1]) { reading = { startedAt: jetzt, length: 100 }; jetzt += ms * 100; stopReading(); aus.push(msPerChar); }
    reading = { startedAt: jetzt, length: 3 }; jetzt += 9000; stopReading(); aus.push(msPerChar); console.log(JSON.stringify(aus));""")
    assert aus[0] < aus[1] < aus[2] < aus[3] < 80 and aus[4] == 100 and aus[5] >= 40  # ein Aussetzer verstellt es nie ganz
    assert aus[6] == aus[5]  # "Ja." sagt nichts über das Tempo


def test_nach_jedem_foto_erfaehrt_die_buehne_nur_wie_hell_es_ist():
    from types import SimpleNamespace as N
    from morph.core.orchestrator import Morph
    from morph.desktop.eyes import Eyes
    klein = N(getdata=lambda: [200] * 144)
    foto = N(convert=lambda modus: N(resize=lambda mass, wie: klein) if modus == "L" else None)
    a, post = Eyes.__new__(Eyes), []
    a._report_brightness(foto, N(left=0, top=0), N(BOX=4))  # ohne Hauptprogramm: nichts
    d = Morph.__new__(Morph)
    d.stage, d.tools = N(send=post.append), N(_lies_at=(0, 0, 1920, 1080))
    a.on_brightness = d._brightness
    a._report_brightness(foto, N(left=0, top=0), N(BOX=4))
    a._report_brightness(foto, N(left=-1680, top=0), N(BOX=4))  # der andere Bildschirm: dort liegt die Bühne nicht
    a._report_brightness(N(), N(left=0, top=0), N(BOX=4))  # ein Fehler hält kein Foto auf
    assert post == [{"art": "helligkeit", "breite": 16, "hoehe": 9, "werte": [200] * 144}]
