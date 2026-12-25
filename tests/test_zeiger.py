"""Wer hat die Maus? Die Haut um den Mauszeiger (web/zeiger.js, zeiger.py): Vorgabe aus, sie bremst keinen Klick, und sie fliesst zurück, sobald der Nutzer zugreift."""
import json
import re
import shutil
import subprocess

import pytest

import attrappen as at
from dirigent import buehne, konfig, zeiger
from test_zettel import bau

WEB = konfig.WURZEL / "dirigent" / "web"
JS = (WEB / "zeiger.js").read_text(encoding="utf-8")


def test_eine_zeile_schaltet_ihn_aus_und_vorgabe_ist_an():
    assert konfig.lies().werte["buehne"]["zeiger"] is True
    haupt = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert haupt.count('self.buehne.sende({"art": "zeiger", "an": (k.werte.get("buehne") or {}).get("zeiger") is not False})') == 1
    seite = buehne.seite()
    assert seite.index("dirigent-morph") < seite.index("const zeiger = ") and "/*ZEIGER*/" not in seite and "let zeigerAn = false" in JS


def test_der_mauszeiger_von_windows_bleibt_wie_er_ist():
    """Systemweit umgestellt bliebe er nach einem Absturz falsch stehen."""
    for p in (konfig.WURZEL / "dirigent").glob("*.py"):
        assert not any(w in p.read_text(encoding="utf-8") for w in ("SetSystemCursor", "SPI_SETCURSORS", "ShowCursor")), p.name


@pytest.mark.parametrize("ruf, davor", [
    (dict(name="left_click", coordinate=[300, 200]), ["flieg"]), (dict(name="double_click", coordinate=[300, 200]), ["flieg"]),
    (dict(name="scroll", coordinate=[300, 200], scroll_direction="down", scroll_amount=3), []), (dict(name="mouse_move", coordinate=[300, 200]), [])])
def test_vor_der_hand_kommt_nichts_dazu(ruf, davor):
    """Er darf das Klicken um keine Millisekunde bremsen: Bis die Maus getan hat, was sie soll, weiss niemand von ihm."""
    w = bau()
    w.buehne.post.clear()
    bis = []
    for n in ("klick", "rolle", "bewege"):
        echt = getattr(w.haende, n)
        setattr(w.haende, n, lambda *a, echt=echt: (bis.extend(p["art"] for p in w.buehne.post), echt(*a)))
    e = w.runde([at.ruf(ruf.pop("name"), True, **ruf)])[0]
    danach = [p for p in w.buehne.post if p["art"] in ("tippe", "zeiger")]
    assert "is_error" not in e and bis == davor and len(danach) == 1 and danach[0]["x"] == w.abbild.zum_schirm(300, 200)[0]


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_sie_liegt_nur_um_den_zeiger_solange_morph_die_maus_hat():
    """Attrappe der Bühne: Die Uhr läuft von Hand, gerechnet wird nur, solange sich der Tropfen bewegt."""
    aus = _node("""
    const aus = [], an = w => { tu.zeiger({ an: w }); }, maus1 = (x, y) => { maus = { x, y }; tu.maus({ x, y }); }, form1 = (form, gross = 1) => tu.maus({ form, gross }), da = () => zeigerEl.classList.contains('da');
    const merke = n => aus.push([n, da(), bilder.length > 0, zeigerEl.style.transform || '']);
    tu.schirm({}); tu.tippe({ x: 100, y: 100 }); merke('aus');
    an(true); form1('pfeil'); maus1(50, 50); merke('nur eingeschaltet');
    tu.tippe({ x: 100, y: 100 }); merke('geklickt'); laufe(900); merke('haengt still');
    maus1(100, 100); maus1(103, 98); merke('Maus zittert'); maus1(160, 100); merke('Nutzer greift zu'); laufe(900); merke('Nutzer hat sie');
    tu.tippe({ x: 100, y: 100 }); laufe(3000); tu.tippe({ x: 120, y: 100 }); laufe(3000); merke('klickt immer wieder'); laufe(2500); merke('arbeitet ohne Maus weiter');
    tu.tippe({ x: 5000, y: 100 }); merke('anderer Bildschirm');
    tu.zug({ x: 10, y: 10, x2: 300, y2: 300 }); maus1(80, 80); merke('zieht noch'); laufe(400); maus1(300, 300); maus1(200, 300); laufe(900); merke('danach zugegriffen');
    tu.zeiger({ x: 200, y: 300 }); laufe(900); tu.arbeit({ an: true }); merke('arbeitet weiter'); tu.arbeit({ an: false }); merke('fliesst zurück'); laufe(900); merke('wieder in Morph');
    tu.tippe({ x: 100, y: 100 }); tu.schirm({ links: 0, oben: 0 }); merke('Bühne bleibt'); schirm.links = 1920; tu.schirm({}); merke('Bühne wechselt'); schirm.links = 0; tu.schirm({});
    tu.tippe({ x: 100, y: 100 }); tu.schlaf({ an: true }); merke('schläft');
    tu.tippe({ x: 100, y: 100 }); an(false); merke('ausgeschaltet');
    console.log(JSON.stringify([aus, lagen]));""")
    aus, lagen = aus
    stand = {n: (sichtbar, rechnet) for n, sichtbar, rechnet, _ in aus}
    assert stand["aus"] == stand["nur eingeschaltet"] == (False, False)
    assert stand["geklickt"] == (True, True) and stand["haengt still"] == (True, False)  # am Pfeil kostet er nichts
    assert next(o for n, *_, o in aus if n == "haengt still") == "translate(100.0px,100.0px)" and lagen[:2] == ["perle", "pfeil"]  # unterwegs ein Tropfen
    assert stand["Maus zittert"][0] and stand["Nutzer greift zu"] == (True, True) and stand["Nutzer hat sie"] == (False, False) and not stand["anderer Bildschirm"][0]
    assert stand["klickt immer wieder"][0] and stand["arbeitet ohne Maus weiter"] == (False, False)  # man sieht, dass die Maus frei ist
    assert stand["zieht noch"][0] and not stand["danach zugegriffen"][0]
    assert stand["arbeitet weiter"][0] and stand["fliesst zurück"] == (True, True) and stand["wieder in Morph"] == (False, False)
    assert stand["Bühne bleibt"][0] and not stand["Bühne wechselt"][0] and not stand["schläft"][0] and not stand["ausgeschaltet"][0]


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_sie_nimmt_die_form_des_zeigers_an():
    """Pfeil, Hand, Textstrich; bei jedem anderen die Perle. Blendet Windows den Zeiger beim Tippen aus, ist auch sie nicht zu sehen."""
    aus = _node("""
    tu.zeiger({ an: true }); tu.schirm({}); tu.maus({ form: 'hand', gross: 1 }); tu.tippe({ x: 100, y: 100 }); laufe(900); const blind = () => zeigerEl.classList.contains('blind'), aus = [];
    for (const [f, g] of [['strich', 1], ['pfeil', 2], ['perle', 1], ['weg', 1], ['hand', 1]]) { maus = { x: 100, y: 100 }; tu.maus({ form: f, gross: g }); aus.push([lagen.at(-1), blind(), bildStil.transform]); }
    console.log(JSON.stringify([aus, lagen, gedrueckt]));""")
    formen, lagen, gedrueckt = aus
    assert lagen[:2] == ["perle", "hand"] and gedrueckt == 1  # ein Klick, einmal zusammengezogen
    assert formen == [["strich", False, "scale(1)"], ["pfeil", False, "scale(2)"], ["perle", False, "scale(1)"], ["perle", True, "scale(1)"], ["hand", False, "scale(1)"]]
    punkte = {n: HAUT[n].count("C") for n in HAUT}
    assert set(HAUT) == {"pfeil", "hand", "strich", "perle"} and len(set(punkte.values())) == 1  # nur gleich viele Punkte fliessen ineinander


class User32:
    """Attrappe von Windows: Jeder Zeiger hat eine Kennung, seine Nummer mal zehn."""
    def __init__(self): self.zeiger, self.flags, self.geht, self.geladen = 325120, 1, True, 0

    def LoadCursorW(self, _, nr):
        self.geladen += 1
        return nr * 10

    def GetCursorInfo(self, ref):
        z = ref._obj
        assert z.cbSize == zeiger.C.sizeof(type(z))  # sonst lehnt Windows ab
        z.hCursor, z.flags = self.zeiger, self.flags
        return self.geht


def test_windows_nennt_form_und_groesse():
    jetzt, u = [0.0], User32()
    f = zeiger.Zeigerform(u, groesse=lambda: 48, uhr=lambda: jetzt[0])
    assert f.lies() == {} and u.geladen == 0  # aus: Es wird nichts gefragt
    f.an = True
    for nr, form in ((32512, "pfeil"), (32649, "hand"), (32513, "strich"), (32644, "perle"), (7, "perle")):  # Doppelpfeil und ein eigener Zeiger: Perle
        u.zeiger = nr * 10
        assert f.lies() == {"form": form, "gross": 1.5}
    assert u.geladen == len(zeiger.FORMEN)  # die Kennungen nicht bei jedem Blick neu
    u.flags = 0
    assert f.lies()["form"] == "weg"
    jetzt[0], u.flags, u.zeiger = 9.0, 1, 325120
    assert f.lies()["form"] == "pfeil" and u.geladen == 2 * len(zeiger.FORMEN)


def test_klemmt_windows_ist_es_die_perle():
    def fehlt(): raise FileNotFoundError("CursorBaseSize")
    f = zeiger.Zeigerform(User32(), groesse=fehlt)
    f.an = True
    assert f.lies() == {"form": "pfeil", "gross": 1.0}
    f.user32.GetCursorInfo = lambda ref: (_ for _ in ()).throw(OSError("weg"))
    assert f.lies() == {"form": "perle", "gross": 1.0}


HAUT = dict(re.findall(r"^  (\w+): '(M[^']+Z)',$", JS, re.M))


def _node(js: str):
    vor = """
    let jetzt = 0, bilder = [], maus = { x: -9, y: -9 }, schlaeft = false, zeigerEl = null; const ruhig = false, sanft = { x: 700, y: 400 }, schirm = { links: 0, oben: 0 }, innerWidth = 1920, innerHeight = 1080;
    const performance = { now: () => jetzt }, requestAnimationFrame = f => bilder.push(f), seite = (x, y) => [x, y], schirmName = () => `${schirm.links},${schirm.oben}`;
    let wecker = []; const setTimeout = (f, ms) => { wecker.push([jetzt + ms, f]); return wecker.at(-1); }, clearTimeout = w => { wecker = wecker.filter(x => x !== w); };
    const lagen = [], bildStil = {}; let gedrueckt = 0;
    const element = art => { const k = new Set(), klassen = { add: x => k.add(x), remove: x => k.delete(x), contains: x => k.has(x), toggle: (x, an) => an ? k.add(x) : k.delete(x) };
      const style = art === 'svg' ? bildStil : {}; style.setProperty = (n, v) => lagen.push(Object.keys(FORMEN).find(f => v.includes(FORMEN[f])));
      return { style, set id(v) { if (v === 'zeiger') zeigerEl = this; }, setAttribute() {}, append() {}, animate() { gedrueckt++; }, classList: klassen }; };
    const document = { createElement: element, createElementNS: (_, art) => element(art), head: { append() {} }, body: { append() {} } }, FORMEN = """ + json.dumps(HAUT) + """;
    const tu = Object.fromEntries(['tippe', 'zug', 'maus', 'arbeit', 'schlaf', 'schirm'].map(n => [n, () => {}])); tu.schlaf = d => { schlaeft = d.an; };
    const laufe = ms => { for (const ende = jetzt + ms; jetzt < ende;) { jetzt += 16; for (const w of wecker.filter(w => w[0] <= jetzt)) { clearTimeout(w); w[1](); } const l = bilder; bilder = []; for (const f of l) f(jetzt); } };
    """
    lauf = subprocess.run(["node", "-e", vor + JS + js], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-900:]
    return json.loads(lauf.stdout)
