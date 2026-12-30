"""Die Figur Aurora: der Schalter dafür (konfig, einstellungen, App, gesprochen), was die Bühne davon erfährt, wo die Taskleiste beginnt, und der Umriss für die Add-ons. Wie sie sich bewegt, steht in test_aurora_seite.py."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.addon_host import addons  # noqa: E402
from morph.app import app_window  # noqa: E402
from morph.overlay import controls, stage  # noqa: E402
from morph.common import settings_catalog as e, configuration  # noqa: E402
from morph.overlay import second_stage  # noqa: E402
from morph.desktop import windows  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_lernen_umstellen import bitte, datei, morph, stelle  # noqa: E402,F401
from page_source import read_page  # noqa: E402

WEB = configuration.ROOT / "morph" / "web"
AURORA, MORPH, LEBT = map(read_page, ("aurora.js", "morph.js", "aurora_buehne.js"))


def post(d): return [p for p in d.stage.post if p.get("art") == "skin"]


# -- Der Schalter ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("werte, soll", [
    ({}, ("morph", "bogen", "auto")), ({"buehne": {"skin": "aurora"}}, ("aurora", "bogen", "auto")), ({"buehne": {"skin": " Aurora "}, "aurora": {"bewegung": "strom", "look": "perle"}}, ("aurora", "strom", "perle")),
    ({"buehne": {"skin": "drache"}, "aurora": {"bewegung": 3, "look": None}}, ("morph", "bogen", "auto")), ({"buehne": 3, "aurora": "ja"}, ("morph", "bogen", "auto"))])
def test_was_in_der_datei_steht(werte, soll):
    assert tuple(configuration.skin(werte).values()) == soll


def test_die_vorgaben_sind_ueberall_dieselben():
    vorgabe = configuration.skin({})
    fuer = {"buehne.skin": "wer", "aurora.bewegung": "bewegung", "aurora.look": "look"}
    for ident, name in fuer.items():
        x = e.SETTINGS_BY_ID[ident]
        erlaubt = {"wer": configuration.SKINS, "bewegung": configuration.MOVEMENTS, "look": configuration.LOOKS}[name]
        assert x.default == vorgabe[name] and tuple(w.value for w in x.choices) == erlaubt and x.takes_effect == e.AT_ONCE and ident in app_window.SAME_ID and not x.grants_rights
        zeile = re.search(rf"\['{re.escape(ident)}', 'segment', \{{ values: \[(.*?)\]", read_page("app/einstellungen.js"))
        assert tuple(re.findall(r"'(\w+)'", zeile[1])) == erlaubt
        assert (("onlyIf: values => values['buehne.skin'] === 'aurora'" in read_page("app/einstellungen.js")[zeile.start():zeile.end() + 70]) is (name != "wer"))  # Bewegung und Farbe erst, wenn sie gewählt ist
    assert set(configuration.MOVEMENTS) == set(re.findall(r"(?:AURORA_)?MOVES\.(\w+) = \{", AURORA)) and "who: 'morph', move: 'bogen', look: 'auto'" in (WEB / "figuren.js").read_text(encoding="utf-8")


def test_ein_klick_gilt_sofort_und_steht_in_der_datei(bau):  # noqa: F811
    d = bau()
    assert post(d) == []  # Morph steht schon da
    for ident, wert, soll in (("aurora.look", "perle", None), ("buehne.skin", "aurora", ("aurora", "bogen", "perle")), ("aurora.bewegung", "tropfen", ("aurora", "tropfen", "perle")), ("buehne.skin", "morph", ("morph", "tropfen", "perle"))):
        vorher = len(post(d))
        assert e.change(d, ident, wert) == "sofort"
        assert len(post(d)) == vorher + (soll is not None) and (soll is None or tuple(post(d)[-1][n] for n in ("wer", "bewegung", "look")) == soll)
    gemerkt = configuration.read(configuration.ROOT).values
    assert gemerkt["buehne"]["skin"] == "morph" and gemerkt["aurora"] == {"bewegung": "tropfen", "look": "perle", "plopp": True}
    for ident, falsch in (("buehne.skin", "blob"), ("buehne.skin", True), ("aurora.look", ""), ("aurora.bewegung", "Bogen")):
        with pytest.raises(e.InvalidValueError):
            e.change(d, ident, falsch)


def test_gesprochen_stellt_claude_sie_um_und_zurueck(morph):  # noqa: F811
    """Kein fester Satz: Er versteht am Sinn, und Claude nimmt das Werkzeug, das es dafür schon gibt."""
    d = bitte(morph(), "Ich hätte lieber die andere Figur, diese Aurora", stelle("buehne.skin", "Aurora"))
    assert post(d)[-1]["wer"] == "aurora" == datei()["buehne"]["skin"] and "Aurora" in d.voice.said[-1]
    bitte(d, "Sie soll sich beim Losfliegen ausgiessen", stelle("aurora.bewegung", "Strom"))
    assert post(d)[-1]["bewegung"] == "strom"
    d.take_sentence("Nein, lieber wie vorher", True)
    fertig(d)
    assert datei()["aurora"]["bewegung"] == "bogen" and post(d)[-1]["bewegung"] == "bogen"
    assert all(not w.sentence[0] for n in ("buehne.skin", "aurora.bewegung", "aurora.look") for w in e.SETTINGS_BY_ID[n].choices)


def test_beim_start_weiss_es_die_buehne_und_die_zweite_auch(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.config.values["buehne"]["skin"] = "aurora"
    d.show_skin()
    d.show_skin()
    assert len(post(d)) == 1  # nur eine Änderung
    x = stage.Stage(False, None)
    x.send({"art": "skin", "wer": "aurora", "bewegung": "bogen", "look": "auto"})
    x.send({"art": "schirm", "links": 0})
    assert [k["art"] for k in x.already_known()] == ["schirm", "skin"] and "skin" in second_stage.TAKES_OVER  # auch nach einem Neustart der Bühne, und neben der Lernkarte auf dem anderen Bildschirm


# -- Der Plopp, wenn sie heimkommt -----------------------------------------------------------------------------------------------------
def stiller(**anders):
    """Ein Hauptprogramm, in dem es klingen darf, ausser an einer Stelle."""
    was = {"skin": "aurora", "plopp": True, "stimme": True, "video": False, "aufnahme": None, "redet": False, "besprechung": False, "anruf": False, "fremdes_mikrofon": "", "film": "", **anders}
    return N(config=configuration.Config({"buehne": {"skin": was["skin"], "videomodus": was["video"]}, "aurora": {"plopp": was["plopp"]}}), voice=N(shows_along=was["stimme"]), recording=was["aufnahme"], user_is_talking=lambda: was["redet"], in_a_meeting=lambda: was["besprechung"],
             _listener=N(call=lambda: was["anruf"], microphone_of_others=lambda von, bis: was["fremdes_mikrofon"], running=lambda: (was["film"], "")), stage=N(post=[]))


def darf(d):
    b = controls.Controls.__new__(controls.Controls)
    b.morph = d
    return b._plop_allowed()


@pytest.mark.parametrize("anders", [{"plopp": False}, {"skin": "morph"}, {"stimme": False}, {"video": True}, {"aufnahme": object()}, {"redet": True}, {"besprechung": True}, {"anruf": True}, {"fremdes_mikrofon": "obs64.exe"}, {"film": "laeuft"}, {"film": "vielleicht"}])
def test_der_plopp_klingt_nie_in_etwas_hinein(anders):
    assert darf(stiller()) is True and darf(stiller(**anders)) is False


def test_laesst_es_sich_nicht_feststellen_bleibt_es_still():
    d = stiller()
    d.in_a_meeting = lambda: 1 / 0
    assert darf(d) is False


def test_der_plopp_hat_einen_eigenen_schalter_und_die_buehne_erfaehrt_nur_aenderungen(bau, monkeypatch):  # noqa: F811
    x = e.SETTINGS_BY_ID["aurora.plopp"]
    assert x.default is True and x.group == "aussehen" and "aurora.plopp" in app_window.SAME_ID and "['aurora.plopp', 'schalter'" in read_page("app/einstellungen.js")
    d = bau()
    b, darf_es = d.controls, [True, True, False]
    monkeypatch.setattr(b, "PLOP_S", -1.0)
    monkeypatch.setattr(b, "_plop_allowed", lambda: darf_es.pop(0))
    for _ in range(3):
        b._plop()
    assert [p for p in d.stage.post if p["art"] == "plopp"] == [{"art": "plopp", "an": True}, {"art": "plopp", "an": False}]


# -- Wo die Taskleiste beginnt ---------------------------------------------------------------------------------------------------------
class Windows:
    """Zwei Bildschirme, links mit Taskleiste. fenster: hwnd -> (Rechteck, Klasse, Stil)."""
    TITEL = 0x00CF0000

    def __init__(self):
        self.fenster, self.vorn, self.user32 = {}, 0, self
        self.minimized, self.weg = set(), set()

    def monitors(self): return [{"bereich": (0, 0, 1920, 1080), "arbeit": (0, 0, 1920, 1032)}, {"bereich": (1920, 0, 4480, 1440), "arbeit": (1920, 0, 4480, 1440)}]
    def GetForegroundWindow(self): return self.vorn
    def IsWindowVisible(self, h): return h in self.fenster and h not in self.weg
    def IsIconic(self, h): return h in self.minimized
    def GetWindowLongPtrW(self, h, was): return self.fenster[h][2]
    def visible_frame(self, h): return N(**dict(zip(("left", "top", "right", "bottom"), self.fenster[h][0])))
    def window_class(self, h): return self.fenster[h][1]

    def fills(self, h, bereich):
        alt = {n: getattr(windows, n, None) for n in ("user32", "visible_frame", "window_class")}
        windows.user32, windows.visible_frame, windows.window_class = self, self.visible_frame, self.window_class
        try:
            return windows.fills(h, bereich)
        finally:
            for n, v in alt.items():
                setattr(windows, n, v)


LINKS, RECHTS = (0, 0, 1920, 1080), (1920, 0, 2560, 1440)


def test_die_buehne_sagt_wo_die_taskleiste_beginnt_und_ob_etwas_alles_fuellt():
    w = Windows()
    w.fenster = {1: ((0, 0, 1920, 1032), "Chrome_WidgetWin_1", w.TITEL), 2: ((0, 0, 1920, 1080), "Chrome_WidgetWin_1", 0x96000000), 3: ((2000, 100, 2900, 900), "Notepad", w.TITEL), 4: ((0, 0, 1920, 1080), "WorkerW", 0x96000000), 5: ((-8, -8, 1928, 1088), "Notepad", w.TITEL)}
    x, t = stage.Taskbar(w), 0.0

    def blick(vorn, schirm=LINKS):
        nonlocal t
        w.vorn, t = vorn, t + 1
        return x.look(schirm, t)
    assert blick(1) is None  # Morph braucht das nicht, und es kostet nichts
    x.is_on = True
    assert blick(1) == {"art": "leiste", "links": 0, "oben": 0, "unten": 1032, "voll": False} and blick(1) is None  # nur eine Änderung
    assert blick(2)["voll"] is True
    assert blick(3) is None  # er schreibt daneben auf dem anderen Bildschirm weiter: Der Film läuft hier noch
    w.minimized.add(2)
    assert blick(3)["voll"] is False
    w.minimized.clear()
    assert blick(2)["voll"] is True and blick(4)["voll"] is False and blick(5) is None  # der Desktop zählt nicht, und ein maximiertes Fenster mit Titel auch nicht, wenn sich die Leiste versteckt
    assert blick(3, RECHTS) == {"art": "leiste", "links": 1920, "oben": 0, "unten": 1440, "voll": False}  # hier ist keine
    x.renew()
    assert blick(3, RECHTS) is not None and x.look(None, t + 9) is None and x.look(LINKS, t + .1) is None
    w.fenster.clear()
    w.vorn = 0
    assert blick(0)["voll"] is False


# -- Der Körper ------------------------------------------------------------------------------------------------------------------------
def test_sie_kann_was_morph_kann_und_laedt_nichts():
    def namen(quelle, anfang): return set(re.findall(r"(\w+): \[", quelle[quelle.index(anfang):].split("};", 1)[0]))
    zustaende = set(re.findall(r"(\w+):", re.search(r"const HEIGHT_OF = \{(.*?)\}", MORPH)[1]))
    assert zustaende == namen(AURORA, "const SHAPES = {")
    farben = re.search(r"perle: \{(.*?)\]\] \}", AURORA)[1] + "]]", re.search(r"aurora: \{(.*?)\]\] \}", AURORA)[1] + "]]"
    assert [set(re.findall(r"(\w+): \[\[", f)) for f in farben] == [namen(MORPH, "const TINTS = {")] * 2
    assert set(re.findall(r"^  (\w+): \{(?:(?!^  \}).)*?\bseconds: [\d.]+", (WEB / "morph.js").read_text(encoding="utf-8"), re.M | re.S)) == {"unendlich", "haken", "mappe", "mond", "zwei"} == set(re.findall(r"\b(unendlich|haken|mappe|mond|zwei): \{", AURORA[AURORA.index("const GESTURES"):AURORA.index("for (const gesture of")]))
    for schlecht in ("http", "fetch(", "eval(", "import(", "XMLHttp", "WebSocket", "innerHTML = t"):
        assert schlecht not in AURORA + LEBT, schlecht
    assert "if (!goesOn || document.hidden) return;" in AURORA and "webglcontextlost" in AURORA


def test_die_app_zeigt_dieselbe_figur():
    teile, html = ((WEB / "app" / n).read_text(encoding="utf-8") for n in ("teile.js", "app.html"))
    assert html.index("../morph.js") < html.index("../aurora.js") < html.index("teile.js")
    assert "valueOf('buehne.skin') === 'aurora'" in teile and "body.look = valueOf('aurora.look')" in teile and "body.isDark = valueOf('buehne.aussehen') !== 'hell'" in teile


# -- Der Umriss für die Add-ons --------------------------------------------------------------------------------------------------------
def test_die_addons_bekommen_ihren_umriss():
    """Goldnaht und die Linien enden sonst dort, wo Morph wäre: Sie ist kleiner und rund."""
    r, k = (float(x) for x in re.search(r"\bRADIUS = ([\d.]+);", AURORA).groups() + re.search(r"handle = radius \* ([\d.]+);", AURORA).groups())
    k *= r
    soll = eval("[" + re.search(r"// prettier-ignore return \[([^]]*)\]; \}", AURORA)[1] + "]", {"radius": r, "handle": k})  # noqa: S307  die Zeile aus aurora.js, nur Zahlen
    assert addons.AURORA_OUTLINE == pytest.approx(soll) and len(soll) == 26
    d = N(config=configuration.Config({"buehne": {"skin": "aurora"}}), voice=None, user_is_talking=lambda: False)
    x = N(morph=d, _figure=(900.0, 1000.0, 60.0), _may_sound=lambda: True)
    lage = addons.Addons._situation(x)
    assert lage["figur"] == {"x": 900.0, "y": 1000.0, "r": 60.0, "umriss": addons.AURORA_OUTLINE} and json.dumps(lage)
    d.config.values["buehne"]["skin"] = "morph"
    assert addons.Addons._situation(x)["figur"] == {"x": 900.0, "y": 1000.0, "r": 60.0}


@pytest.mark.parametrize("name", ["goldnaht", "reflex", "arbeitsplatz", "loesung"])
def test_diese_vier_richten_sich_danach(name):
    seite = (configuration.ROOT / "morph" / "addons" / name / "index.html").read_text(encoding="utf-8")
    assert "window.FIG?.umriss?.(Array.isArray(a.lage.figur?.umriss) ? a.lage.figur.umriss : null)" in seite and "umriss(P) { P = P || ALT;" in seite and "FIG.nr++" in seite
    assert seite.count("FIG.nr") >= 2  # und rechnen neu, was sie sich gemerkt hatten
