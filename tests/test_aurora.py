"""Die Figur Aurora: der Schalter dafür (konfig, einstellungen, App, gesprochen), was die Bühne davon erfährt, wo die Taskleiste beginnt, und der Umriss für die Add-ons. Wie sie sich bewegt, steht in test_aurora_seite.py."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import addons, appfenster, bedienung, buehne, einstellungen as e, konfig, reflexkarte, windows  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_lernen_umstellen import bitte, datei, morph, stelle  # noqa: E402,F401

WEB = konfig.WURZEL / "dirigent" / "web"
AURORA, MORPH, LEBT = ((WEB / n).read_text(encoding="utf-8") for n in ("aurora.js", "morph.js", "aurora_buehne.js"))


def post(d): return [p for p in d.buehne.post if p.get("art") == "skin"]


# -- Der Schalter ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("werte, soll", [
    ({}, ("morph", "bogen", "auto")), ({"buehne": {"skin": "aurora"}}, ("aurora", "bogen", "auto")), ({"buehne": {"skin": " Aurora "}, "aurora": {"bewegung": "strom", "look": "perle"}}, ("aurora", "strom", "perle")),
    ({"buehne": {"skin": "drache"}, "aurora": {"bewegung": 3, "look": None}}, ("morph", "bogen", "auto")), ({"buehne": 3, "aurora": "ja"}, ("morph", "bogen", "auto"))])
def test_was_in_der_datei_steht(werte, soll):
    assert tuple(konfig.skin(werte).values()) == soll


def test_die_vorgaben_sind_ueberall_dieselben():
    vorgabe = konfig.skin({})
    fuer = {"buehne.skin": "wer", "aurora.bewegung": "bewegung", "aurora.look": "look"}
    for ident, name in fuer.items():
        x = e.NACH_ID[ident]
        erlaubt = {"wer": konfig.SKINS, "bewegung": konfig.BEWEGUNGEN, "look": konfig.LOOKS}[name]
        assert x.vorgabe == vorgabe[name] and tuple(w.wert for w in x.werte) == erlaubt and x.gilt == e.SOFORT and ident in appfenster.GLEICH and not x.rechte
        zeile = re.search(rf"\['{re.escape(ident)}', 'segment', \{{ werte: \[(.*?)\]", (WEB / "app" / "einstellungen.js").read_text(encoding="utf-8"))
        assert tuple(re.findall(r"'(\w+)'", zeile[1])) == erlaubt
        assert (("nur: w => w['buehne.skin'] === 'aurora'" in (WEB / "app" / "einstellungen.js").read_text(encoding="utf-8")[zeile.start():zeile.end() + 70]) is (name != "wer"))  # Bewegung und Farbe erst, wenn sie gewählt ist
    assert set(konfig.BEWEGUNGEN) == set(re.findall(r"BEWEGUNG(?:_AURORA)?\.(\w+) = \{", AURORA)) and "wer: 'morph', bewegung: 'bogen', look: 'auto'" in (WEB / "figuren.js").read_text(encoding="utf-8")


def test_ein_klick_gilt_sofort_und_steht_in_der_datei(bau):  # noqa: F811
    d = bau()
    assert post(d) == []  # Morph steht schon da
    for ident, wert, soll in (("aurora.look", "perle", None), ("buehne.skin", "aurora", ("aurora", "bogen", "perle")), ("aurora.bewegung", "tropfen", ("aurora", "tropfen", "perle")), ("buehne.skin", "morph", ("morph", "tropfen", "perle"))):
        vorher = len(post(d))
        assert e.setze(d, ident, wert) == "sofort"
        assert len(post(d)) == vorher + (soll is not None) and (soll is None or tuple(post(d)[-1][n] for n in ("wer", "bewegung", "look")) == soll)
    gemerkt = konfig.lies(konfig.WURZEL).werte
    assert gemerkt["buehne"]["skin"] == "morph" and gemerkt["aurora"] == {"bewegung": "tropfen", "look": "perle", "plopp": True}
    for ident, falsch in (("buehne.skin", "blob"), ("buehne.skin", True), ("aurora.look", ""), ("aurora.bewegung", "Bogen")):
        with pytest.raises(e.FalscherWert):
            e.setze(d, ident, falsch)


def test_gesprochen_stellt_claude_sie_um_und_zurueck(morph):  # noqa: F811
    """Kein fester Satz: Er versteht am Sinn, und Claude nimmt das Werkzeug, das es dafür schon gibt."""
    d = bitte(morph(), "Ich hätte lieber die andere Figur, diese Aurora", stelle("buehne.skin", "Aurora"))
    assert post(d)[-1]["wer"] == "aurora" == datei()["buehne"]["skin"] and "Aurora" in d.mund.gesagt[-1]
    bitte(d, "Sie soll sich beim Losfliegen ausgiessen", stelle("aurora.bewegung", "Strom"))
    assert post(d)[-1]["bewegung"] == "strom"
    d.satz("Nein, lieber wie vorher", True)
    fertig(d)
    assert datei()["aurora"]["bewegung"] == "bogen" and post(d)[-1]["bewegung"] == "bogen"
    assert all(not w.satz[0] for n in ("buehne.skin", "aurora.bewegung", "aurora.look") for w in e.NACH_ID[n].werte)


def test_beim_start_weiss_es_die_buehne_und_die_zweite_auch(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.k.werte["buehne"]["skin"] = "aurora"
    d.skin_zeigen()
    d.skin_zeigen()
    assert len(post(d)) == 1  # nur eine Änderung
    x = buehne.Buehne(False, None)
    x.sende({"art": "skin", "wer": "aurora", "bewegung": "bogen", "look": "auto"})
    x.sende({"art": "schirm", "links": 0})
    assert [k["art"] for k in x._bekannt()] == ["schirm", "skin"] and "skin" in reflexkarte.UEBERNIMMT  # auch nach einem Neustart der Bühne, und neben der Lernkarte auf dem anderen Bildschirm


# -- Der Plopp, wenn sie heimkommt -----------------------------------------------------------------------------------------------------
def stiller(**anders):
    """Ein Hauptprogramm, in dem es klingen darf, ausser an einer Stelle."""
    was = {"skin": "aurora", "plopp": True, "stimme": True, "video": False, "aufnahme": None, "redet": False, "besprechung": False, "anruf": False, "fremdes_mikrofon": "", "film": "", **anders}
    return N(k=konfig.Konfig({"buehne": {"skin": was["skin"], "videomodus": was["video"]}, "aurora": {"plopp": was["plopp"]}}), mund=N(zeigt_mit=was["stimme"]), aufnahme=was["aufnahme"], redet_er=lambda: was["redet"], in_besprechung=lambda: was["besprechung"],
             _horcher=N(anruf=lambda: was["anruf"], mikrofon_andere=lambda von, bis: was["fremdes_mikrofon"], laeuft=lambda: (was["film"], "")), buehne=N(post=[]))


def darf(d):
    b = bedienung.Bedienung.__new__(bedienung.Bedienung)
    b.d = d
    return b._plopp_darf()


@pytest.mark.parametrize("anders", [{"plopp": False}, {"skin": "morph"}, {"stimme": False}, {"video": True}, {"aufnahme": object()}, {"redet": True}, {"besprechung": True}, {"anruf": True}, {"fremdes_mikrofon": "obs64.exe"}, {"film": "laeuft"}, {"film": "vielleicht"}])
def test_der_plopp_klingt_nie_in_etwas_hinein(anders):
    assert darf(stiller()) is True and darf(stiller(**anders)) is False


def test_laesst_es_sich_nicht_feststellen_bleibt_es_still():
    d = stiller()
    d.in_besprechung = lambda: 1 / 0
    assert darf(d) is False


def test_der_plopp_hat_einen_eigenen_schalter_und_die_buehne_erfaehrt_nur_aenderungen(bau, monkeypatch):  # noqa: F811
    x = e.NACH_ID["aurora.plopp"]
    assert x.vorgabe is True and x.gruppe == "aussehen" and "aurora.plopp" in appfenster.GLEICH and "['aurora.plopp', 'schalter'" in (WEB / "app" / "einstellungen.js").read_text(encoding="utf-8")
    d = bau()
    b, darf_es = d.bedienung, [True, True, False]
    monkeypatch.setattr(b, "PLOPP_S", -1.0)
    monkeypatch.setattr(b, "_plopp_darf", lambda: darf_es.pop(0))
    for _ in range(3):
        b._plopp()
    assert [p for p in d.buehne.post if p["art"] == "plopp"] == [{"art": "plopp", "an": True}, {"art": "plopp", "an": False}]


# -- Wo die Taskleiste beginnt ---------------------------------------------------------------------------------------------------------
class Windows:
    """Zwei Bildschirme, links mit Taskleiste. fenster: hwnd -> (Rechteck, Klasse, Stil)."""
    TITEL = 0x00CF0000

    def __init__(self):
        self.fenster, self.vorn, self.user32 = {}, 0, self
        self.klein, self.weg = set(), set()

    def monitore(self): return [{"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1032)}, {"bereich": (1920, 0, 4480, 1440), "arbeit": (1920, 0, 4480, 1440)}]
    def GetForegroundWindow(self): return self.vorn
    def IsWindowVisible(self, h): return h in self.fenster and h not in self.weg
    def IsIconic(self, h): return h in self.klein
    def GetWindowLongPtrW(self, h, was): return self.fenster[h][2]
    def rahmen(self, h): return N(**dict(zip(("left", "top", "right", "bottom"), self.fenster[h][0])))
    def fensterklasse(self, h): return self.fenster[h][1]

    def fuellt(self, h, bereich):
        alt = {n: getattr(windows, n, None) for n in ("user32", "rahmen", "fensterklasse")}
        windows.user32, windows.rahmen, windows.fensterklasse = self, self.rahmen, self.fensterklasse
        try:
            return windows.fuellt(h, bereich)
        finally:
            for n, v in alt.items():
                setattr(windows, n, v)


LINKS, RECHTS = (0, 0, 1920, 1080), (1920, 0, 2560, 1440)


def test_die_buehne_sagt_wo_die_taskleiste_beginnt_und_ob_etwas_alles_fuellt():
    w = Windows()
    w.fenster = {1: ((0, 0, 1920, 1032), "Chrome_WidgetWin_1", w.TITEL), 2: ((0, 0, 1920, 1080), "Chrome_WidgetWin_1", 0x96000000), 3: ((2000, 100, 2900, 900), "Notepad", w.TITEL), 4: ((0, 0, 1920, 1080), "WorkerW", 0x96000000), 5: ((-8, -8, 1928, 1088), "Notepad", w.TITEL)}
    x, t = buehne.Leiste(w), 0.0

    def blick(vorn, schirm=LINKS):
        nonlocal t
        w.vorn, t = vorn, t + 1
        return x.blick(schirm, t)
    assert blick(1) is None  # Morph braucht das nicht, und es kostet nichts
    x.an = True
    assert blick(1) == {"art": "leiste", "links": 0, "oben": 0, "unten": 1032, "voll": False} and blick(1) is None  # nur eine Änderung
    assert blick(2)["voll"] is True
    assert blick(3) is None  # er schreibt daneben auf dem anderen Bildschirm weiter: Der Film läuft hier noch
    w.klein.add(2)
    assert blick(3)["voll"] is False
    w.klein.clear()
    assert blick(2)["voll"] is True and blick(4)["voll"] is False and blick(5) is None  # der Desktop zählt nicht, und ein maximiertes Fenster mit Titel auch nicht, wenn sich die Leiste versteckt
    assert blick(3, RECHTS) == {"art": "leiste", "links": 1920, "oben": 0, "unten": 1440, "voll": False}  # hier ist keine
    x.neu()
    assert blick(3, RECHTS) is not None and x.blick(None, t + 9) is None and x.blick(LINKS, t + .1) is None
    w.fenster.clear()
    w.vorn = 0
    assert blick(0)["voll"] is False


# -- Der Körper ------------------------------------------------------------------------------------------------------------------------
def test_sie_kann_was_morph_kann_und_laedt_nichts():
    def namen(quelle, anfang): return set(re.findall(r"(\w+): \[", quelle[quelle.index(anfang):].split("};", 1)[0]))
    zustaende = set(re.findall(r"(\w+):", re.search(r"const HOEHE = \{(.*?)\}", MORPH)[1]))
    assert zustaende == namen(AURORA, "const FORM = {")
    farben = re.search(r"perle: \{(.*?)\]\] \}", AURORA)[1] + "]]", re.search(r"aurora: \{(.*?)\]\] \}", AURORA)[1] + "]]"
    assert [set(re.findall(r"(\w+): \[\[", f)) for f in farben] == [namen(MORPH, "const FARBEN = {")] * 2
    assert set(re.findall(r"^  (\w+): \{.*?\bs: [\d.]+", MORPH, re.M)) == {"unendlich", "haken", "mappe", "mond", "zwei"} == set(re.findall(r"\b(unendlich|haken|mappe|mond|zwei): \{", AURORA[AURORA.index("const BAHN"):AURORA.index("for (const b of")]))
    for schlecht in ("http", "fetch(", "eval(", "import(", "XMLHttp", "WebSocket", "innerHTML = t"):
        assert schlecht not in AURORA + LEBT, schlecht
    assert "if (!weiter || document.hidden) return;" in AURORA and "webglcontextlost" in AURORA


def test_die_app_zeigt_dieselbe_figur():
    teile, html = ((WEB / "app" / n).read_text(encoding="utf-8") for n in ("teile.js", "app.html"))
    assert html.index("../morph.js") < html.index("../aurora.js") < html.index("teile.js")
    assert "wert('buehne.skin') === 'aurora'" in teile and "leib.look = wert('aurora.look')" in teile and "leib.dunkel = wert('buehne.aussehen') !== 'hell'" in teile


# -- Der Umriss für die Add-ons --------------------------------------------------------------------------------------------------------
def test_die_addons_bekommen_ihren_umriss():
    """Goldnaht und die Linien enden sonst dort, wo Morph wäre: Sie ist kleiner und rund."""
    r, k = (float(x) for x in re.search(r"RUND = ([\d.]+);", AURORA).groups() + re.search(r"k = r \* ([\d.]+);", AURORA).groups())
    k *= r
    soll = eval("[" + re.search(r"return \[(.*?)\]; \}   // sein Umriss", AURORA)[1] + "]", {"r": r, "k": k})  # noqa: S307  die Zeile aus aurora.js, nur Zahlen
    assert addons.UMRISS_AURORA == pytest.approx(soll) and len(soll) == 26
    d = N(k=konfig.Konfig({"buehne": {"skin": "aurora"}}), mund=None, redet_er=lambda: False)
    x = N(d=d, _figur=(900.0, 1000.0, 60.0), _ton=lambda: True)
    lage = addons.Addons._lage(x)
    assert lage["figur"] == {"x": 900.0, "y": 1000.0, "r": 60.0, "umriss": addons.UMRISS_AURORA} and json.dumps(lage)
    d.k.werte["buehne"]["skin"] = "morph"
    assert addons.Addons._lage(x)["figur"] == {"x": 900.0, "y": 1000.0, "r": 60.0}


@pytest.mark.parametrize("name", ["goldnaht", "reflex", "arbeitsplatz", "loesung"])
def test_diese_vier_richten_sich_danach(name):
    seite = (konfig.WURZEL / "dirigent" / "addons" / name / "index.html").read_text(encoding="utf-8")
    assert "window.FIG?.umriss?.(Array.isArray(a.lage.figur?.umriss) ? a.lage.figur.umriss : null)" in seite and "umriss(P) { P = P || ALT;" in seite and "FIG.nr++" in seite
    assert seite.count("FIG.nr") >= 2  # und rechnen neu, was sie sich gemerkt hatten
