"""bild_einfuegen: SVG prüfen, rechnen (eigener Prozess), Zwischenablage und Strg+V durch den Pförtner."""
import importlib.util
import io
import struct
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import bild, konfig  # noqa: E402
from dirigent.bild import SvgFehler, dib_aus_bmp, masse, pruefe_svg  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import EIGENE, Gestoppt, Werkzeuge, pruefe_schema  # noqa: E402

K = konfig.lies()
WURZEL = Path(__file__).resolve().parent.parent
GUT = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="400" height="300" viewBox="0 0 400 300">'
       '<defs><linearGradient id="himmel"><stop offset="0" stop-color="#8cf"/><stop offset="1" stop-color="white"/></linearGradient>'
       '<path id="bogen" d="M20,250 Q200,50 380,250"/></defs>'
       '<rect width="400" height="300" fill="url(#himmel)" style="stroke: url( \'#himmel\' )"/>'
       '<circle cx="320" cy="60" r="30" fill="gold"/><g transform="translate(10 10)"><ellipse cx="80" cy="220" rx="40" ry="15"/></g>'
       '<text x="20" y="40" font-size="24" xml:space="preserve">Hallo Max &amp; Co</text>'
       '<text><textPath xlink:href="#bogen">über den Bogen</textPath></text></svg>')


def svg(innen, aussen=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" {aussen}>{innen}</svg>'


# -- Prüfen ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [GUT, '<?xml version="1.0" encoding="UTF-8"?>\n' + GUT, "<?xml version='1.0' encoding='utf8'?>" + GUT, "<svg><rect width='9' height='9'/></svg>",
                                  svg('<rect width="1" height="1"/><!-- ein Kommentar -->')])
def test_gutes_svg_geht_durch(text):
    assert pruefe_svg(text) == text


@pytest.mark.parametrize("text,wort", [
    ("", "leer"), (None, "leer"),
    (svg("<desc>" + "x" * 200_001 + "</desc>"), "KB"),
    ('<!DOCTYPE svg [<!ENTITY a "aaaa">]>' + svg("<text>&a;</text>"), "DOCTYPE"),
    ('<?xml version="1.0"?><?xml-stylesheet href="http://boese.ch/a.css"?>' + svg(""), "Verarbeitungsanweisungen"),
    (svg("<rect"), "XML"),
    ('<html xmlns="http://www.w3.org/1999/xhtml"><body/></html>', "<svg>"),
    (svg("<script>alert(1)</script>"), "<script>"),
    (svg('<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">x</div></foreignObject>'), "<foreignObject>"),
    (svg('<image href="data:image/png;base64,AAAA" width="9" height="9"/>'), "<image>"),
    (svg('<image xlink:href="file:///C:/Users/nutzer/geheim.png"/>', 'xmlns:xlink="http://www.w3.org/1999/xlink"'), "<image>"),
    (svg('<rect id="r"/><use href="#r"/>'), "<use>"),
    (svg('<style>@import url(http://boese.ch/x.css);</style>'), "<style>"),
    (svg('<a href="https://boese.ch"><rect/></a>'), "<a>"),
    (svg('<filter id="f"><feImage href="http://boese.ch/x.png"/></filter>'), "<filter>"),
    (svg('<rect><animate attributeName="x" to="9"/></rect>'), "<animate>"),
    (svg('<textPath href="http://boese.ch/pfad"/>'), "Verweise"),
    (svg('<textPath xlink:href="file:///C:/x.svg#p"/>', 'xmlns:xlink="http://www.w3.org/1999/xlink"'), "Verweise"),
    (svg('<textPath href="&#104;ttp://boese.ch/p"/>'), "Verweise"),  # als Zeichenreferenz versteckt
    (svg('<rect fill="url(http://boese.ch/muster)"/>'), "url"),
    (svg('<rect fill="URL( \'https://boese.ch/m\' )"/>'), "url"),
    (svg('<rect style="fill: url(#a); stroke: url(file:///C:/x)"/>'), "url"),
    (svg('<rect style="fill: u\\72l(http://boese.ch)"/>'), "Rückstriche"),
    (svg("<rect/>", 'onload="alert(1)"'), "Ereignis"),
    (svg('<rect style="background:javascript:alert(1)"/>'), "Unerlaubt"),
    (svg('<x:ding xmlns:x="urn:fremd"/>'), "<ding>"), (svg('<x:rect xmlns:x="urn:fremd" width="9" height="9"/>'), "<rect>"),
    (svg('<rect x:farbe="rot" xmlns:x="urn:fremd"/>'), "farbe"),
    (svg('<rect xml:base="http://boese.ch/"/>'), "base"),
    (svg("<g/>" * 5001), "Elemente"), ('<?xml version="1.0" encoding="UTF-16"?>' + svg(""), "UTF-8"),
    ("<?xml version='1.0' encoding='latin-1'?>" + svg(""), "UTF-8")])
def test_unerlaubtes_svg(text, wort):
    with pytest.raises(SvgFehler) as e:
        pruefe_svg(text)
    assert wort in str(e.value)


def test_groesse_zaehlt_bytes_nicht_zeichen():
    umlaute = svg("<desc>" + "ä" * 99_990 + "</desc>")  # unter 200 000 Zeichen, aber über 200 000 Bytes
    assert len(umlaute) < 200_000
    with pytest.raises(SvgFehler):
        pruefe_svg(umlaute)


@pytest.mark.parametrize("ein,soll", [
    ((400, 300, None, None), (400, 300)), ((400, 300, 800, None), (800, 600)), ((400, 300, None, 150), (200, 150)),
    ((400, 300, 100, 100), (100, 100)), ((10000, 5000, None, None), (2560, 1280)), ((0, -1, None, None), (800, 600)),
    ((400, 300, -5, float("nan")), (400, 300)), ((1, 1, None, None), (16, 16)), ((400, 300, 99999, 3), (2560, 16))])
def test_masse(ein, soll):
    assert masse(*ein) == soll


# -- BMP aus dem Rechenprozess -> CF_DIB -------------------------------------------------------------------------------
def bmp(breite=3, hoehe=2, bits=24, kompression=0, kopf=40, versatz=54, magie=b"BM", kuerzer=0):
    zeile = (breite * bits + 31) // 32 * 4
    pixel = bytes(range(256)) * (zeile * hoehe // 256 + 1)
    pixel = pixel[:zeile * hoehe]
    info = struct.pack("<IiiHHIIiiII", kopf, breite, hoehe, 1, bits, kompression, len(pixel), 2834, 2834, 0, 0)
    datei = magie + struct.pack("<IHHI", 14 + len(info) + len(pixel), 0, 0, versatz) + info + pixel
    return datei[:len(datei) - kuerzer]


def test_dib_ist_bmp_ohne_dateikopf():
    roh = bmp(5, 3)
    dib, groesse = dib_aus_bmp(roh + b"Rest")
    assert dib == roh[14:] and groesse == (5, 3) and dib[:4] == struct.pack("<I", 40)
    assert dib_aus_bmp(bmp(2, 2, bits=32))[1] == (2, 2)


@pytest.mark.parametrize("roh", [b"", b"BM", bmp(magie=b"PN"), bmp(bits=8), bmp(kompression=1), bmp(kopf=124), bmp(versatz=60),
                                 bmp(kuerzer=1), bmp(breite=3000, hoehe=1), bmp(breite=0), "kein bytes"])
def test_kaputtes_bmp(roh):
    with pytest.raises(OSError):
        dib_aus_bmp(roh)


# -- Rechnen im eigenen Prozess ----------------------------------------------------------------------------------------
KIND = r'''
import os, struct, sys, time
from pathlib import Path
ablage = Path(sys.argv[0] + ".log")
svg = sys.stdin.buffer.read()
with ablage.open("a") as f:
    f.write(f"{os.environ.get('QT_QPA_PLATFORM', '')}|{sys.argv[1]}|{sys.argv[2]}|{len(svg)}\n")
modus = Path(sys.argv[0] + ".modus").read_text()
if modus == "langsam":
    time.sleep(5)
if modus.startswith("code"):
    print("Panne im Kind", file=sys.stderr); sys.exit(int(modus[4:]))
b = int(sys.argv[1]) if sys.argv[1] != "-" else 7
zeile = (b * 24 + 31) // 32 * 4
pixel = b"\x80" * zeile * 4
info = struct.pack("<IiiHHIIiiII", 40, b, 4, 1, 24, 0, len(pixel), 0, 0, 0, 0)
sys.stdout.buffer.write(b"BM" + struct.pack("<IHHI", 54 + len(pixel), 0, 0, 54) + info + pixel)
'''


@pytest.fixture
def kind(tmp_path):
    skript = tmp_path / "kind.py"
    skript.write_text(KIND)

    def mache(modus="gut"):
        (tmp_path / "kind.py.modus").write_text(modus)
        return [sys.executable, str(skript)]
    mache.log = lambda: (tmp_path / "kind.py.log").read_text().splitlines() if (tmp_path / "kind.py.log").exists() else []
    return mache


def test_rendern_im_eigenen_prozess(kind):
    dib, groesse = bild.rendere(GUT, 12, None, kind=kind())
    assert groesse == (12, 4) and len(dib) == 40 + 4 * 36
    assert kind.log() == [f"{bild.PLATTFORMEN[0]}|12|-|{len(GUT.encode())}"]  # das SVG kam ganz an


def test_rendern_zweiter_versuch_ohne_offscreen_und_klare_fehler(kind, monkeypatch):
    with pytest.raises(OSError) as e:
        bild.rendere(GUT, kind=kind("code2"))
    assert "Panne im Kind" in str(e.value) and [z.split("|")[0] for z in kind.log()] == list(bild.PLATTFORMEN)
    assert set(bild.PLATTFORMEN) == {"", "offscreen"}
    with pytest.raises(OSError):
        bild.rendere(GUT, kind=kind("code4"))  # Qt versteht das SVG nicht: kein zweiter Versuch
    assert len(kind.log()) == 3
    monkeypatch.setattr(bild, "ZEITGRENZE_S", 0.5)
    with pytest.raises(OSError) as e:
        bild.rendere(GUT, kind=kind("langsam"))
    assert "länger als" in str(e.value)


def test_rendern_prueft_vor_dem_start(kind):
    with pytest.raises(SvgFehler):
        bild.rendere(svg('<image href="http://boese.ch/x.png"/>'), kind=kind())
    assert kind.log() == []


def test_echter_rechenprozess_prueft_selbst_nochmals():
    r = subprocess.run([sys.executable, "-m", "dirigent.bild", "-", "-"], input=svg("<script>x</script>").encode(), capture_output=True,
                       cwd=WURZEL, timeout=60)
    assert r.returncode == 4 and b"SVG abgelehnt" in r.stderr and r.stdout == b""


def test_echter_rechenprozess_ohne_oder_mit_pyside6():
    if importlib.util.find_spec("PySide6") is None:  # unter Linux: klare Meldung statt Absturz
        with pytest.raises(OSError) as e:
            bild.rendere(GUT)
        assert "PySide6 fehlt" in str(e.value)
    else:
        dib, groesse = bild.rendere(GUT, 200, None)
        assert groesse == (200, 150) and dib[:4] == struct.pack("<I", 40)


def test_haupt_im_prozess(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", type("E", (), {"buffer": io.BytesIO(b"\xff\xfe kein utf8")})())
    assert bild.haupt(["-", "-"]) == 4


def test_zwischenablage_nur_unter_windows():
    if sys.platform != "win32":
        with pytest.raises(OSError):
            bild.in_zwischenablage(b"DIB")


# -- Werkzeug bild_einfuegen: Pförtner, Reihenfolge, Chats --------------------------------------------------------------
def bau(ja=False, fokus=None, gehirn=None):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    if fokus is not None:
        w.haende.fokus = fokus
    if gehirn:
        w.gehirn = lambda: gehirn
    return w


def einfuegen(w, **mehr):
    return w.runde([at.ruf("bild_einfuegen", svg=GUT, **mehr)])[0]


def test_bild_in_paint_auf_einmal():
    w = bau(fokus=Lage("mspaint.exe", "Unbenannt - Paint", "", "pane"))
    e = einfuegen(w, breite=640, hoehe=480)
    assert not e.get("is_error") and "640 x 480" in e["content"][0]["text"] and e["content"][1]["type"] == "image"
    assert w.haende.taten() == [("rendern", len(GUT), 640, 480), ("ablage", b"DIB"), ("taste", "ctrl+v", 1)]
    assert w.freigabe.fragen == [] and w.freigabe.countdowns == []


@pytest.mark.parametrize("fokus", [Lage("chrome.exe", "Login", "Passwort", "edit", True),
                                   Lage("chrome.exe", "PostFinance - Google Chrome", "Suche", "edit"),
                                   Lage("keepass.exe", "KeePass", "", "pane")])
def test_gesperrtes_ziel_laesst_zwischenablage_in_ruhe(fokus):
    w = bau(ja=True, fokus=fokus)
    e = einfuegen(w)
    assert e["is_error"] and "gesperrt" in e["content"]
    assert [t[0] for t in w.haende.taten()] == ["rendern"] and w.freigabe.fragen == []


def test_eigenes_fenster_nie():
    w = bau(ja=True, fokus=Lage("WindowsTerminal.exe", "Dirigent läuft (nicht anfassen)", "", "pane"))
    e = einfuegen(w)
    assert e["is_error"] and "Dirigent läuft" in e["content"] and [t[0] for t in w.haende.taten()] == ["rendern"]


@pytest.mark.parametrize("ja", [False, True])
def test_terminal_fragt_erst(ja):
    w = bau(ja=ja, fokus=Lage("WindowsTerminal.exe", "PowerShell", "", "pane"))
    e = einfuegen(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.fragen[0][0] == "Bild einfügen"
    assert bool(e.get("is_error")) is not ja
    assert [t[0] for t in w.haende.taten()] == (["rendern", "ablage", "taste"] if ja else ["rendern"])


def test_terminal_wartet_auch_mit_opus_auf_das_ja():
    w = bau(ja=True, fokus=Lage("WindowsTerminal.exe", "PowerShell", "", "pane"), gehirn=("claude-opus-5-5", "abo"))
    einfuegen(w)
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []


def test_bild_im_chat_danach_fragt_ein_klick_ins_ungewisse():
    """Wie beim WhatsApp-Ablauf vom 20.12.: nach dem Einfügen könnte der unbenannte Knopf Senden sein."""
    w = bau(fokus=Lage("WhatsApp.Root.exe", "WhatsApp", "", "pane"))
    assert not einfuegen(w).get("is_error")
    p = w.abbild.zum_schirm(1517, 760)
    w.haende.unter[p] = Lage("WhatsApp.Root.exe", "WhatsApp", "WhatsApp", "document")
    e = w.runde([at.ruf("left_click", True, coordinate=[1517, 760])])[0]
    assert e["is_error"] and len(w.freigabe.fragen) == 1 and not any(t[0] == "left_click" for t in w.haende.taten())


def test_schlechtes_svg_oder_rechenpanne_tut_nichts():
    w = bau()
    e = w.runde([at.ruf("bild_einfuegen", svg=svg('<image href="http://boese.ch/x.png"/>'))])[0]
    assert e["is_error"] and e["content"].startswith("SVG abgelehnt") and w.haende.taten() == []

    def kaputt(*a):
        raise OSError("Das Bild liess sich nicht rechnen: PySide6 fehlt")
    w.haende.bild_rendern = kaputt
    e = einfuegen(w)
    assert e["is_error"] and "PySide6" in e["content"] and w.haende.taten() == []


def test_notstopp_waehrend_des_rechnens():
    w = bau()
    alt = w.haende.bild_rendern
    w.haende.bild_rendern = lambda *a: (w.stopp.set(), alt(*a))[1]
    with pytest.raises(Gestoppt):
        einfuegen(w)
    assert [t[0] for t in w.haende.taten()] == ["rendern"]
    assert not any(z["ereignis"] == "pfoertner" for z in w.protokoll.zeilen)  # nach dem Stopp nicht einmal mehr gefragt


def test_schema_und_dienst():
    schema = next(x for x in EIGENE if x["name"] == "bild_einfuegen")["input_schema"]
    pruefe_schema({"svg": GUT, "breite": 10}, schema)
    for falsch in ({}, {"svg": GUT, "url": "http://x"}, {"svg": GUT, "breite": "gross"}, {"svg": 5}):
        with pytest.raises(Exception):
            pruefe_schema(falsch, schema)
    from dirigent.mcp_dienst import werkzeugliste
    assert "bild_einfuegen" in {t["name"] for t in werkzeugliste()}


def test_hauptprogramm_reicht_rechnen_und_ablage_durch():
    quelle = (WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "bild_rendern, bild_ablegen = staticmethod(bild.rendere), staticmethod(bild.in_zwischenablage)" in quelle
