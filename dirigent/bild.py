"""Ganze Bilder auf einmal einfügen statt Strich für Strich mit der Maus (Windows hat nur einen Mauszeiger).

Claude schreibt ein SVG. Hier wird es streng geprüft (nichts aus dem Netz, keine Dateien, keine Skripte, höchstens 200 KB),
in einem kurzen eigenen Prozess mit Qt (PySide6.QtSvg) zu Pixeln gerechnet, als Bild in die Windows-Zwischenablage
gelegt (CF_DIB) und mit Strg+V ins vordere Fenster eingefügt. Strg+V geht in werkzeuge.py durch den Pförtner wie jede Taste.

Warum ein eigener Prozess: Das Hauptprogramm hat keine Qt-Anwendung, und Text im SVG braucht eine. Stürzt Qt ab oder
hängt ein bösartig verschachteltes SVG, endet nur dieser Prozess (Zeitgrenze).

Prüfen, Grösse und das Zerlegen der BMP-Datei sind reine Logik und unter Linux getestet. Rechnen mit Qt und die
Zwischenablage: UNTER WINDOWS NOCH NIE GELAUFEN.
"""
from __future__ import annotations

import os
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

MAX_BYTES = 200_000
MAX_ELEMENTE = 3000
MAX_TIEFE = 32  # Verschachtelung; echte Zeichnungen brauchen kaum zehn
# Diese vier zeichnen ihren Inhalt jedes Mal neu, wenn etwas sie benutzt. Verweisen sie aufeinander, vervielfacht sich das (ein
# paar hundert Zeichen SVG, Milliarden Schritte): nie einer im anderen, wenige je Bild, kleiner Inhalt.
VERVIELFACHER = {"pattern", "marker", "mask", "clipPath"}
MAX_VERVIELFACHER = 24
MAX_INHALT = 60  # Elemente in einem davon
MAX_MASS = 20_000  # Breite oder Höhe in Einheiten: ein Muster mit 1e9 Pixeln füllt sonst den Speicher
MAX_SEITE = 2560
MIN_SEITE = 16
ZEITGRENZE_S = 20
SVG_NS, XLINK_NS, XML_NS = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace"
# Nur was ein Bild zeichnet. Weg bleiben unter anderem image (lädt Dateien), use (kann sich vervielfachen), style (CSS mit
# @import und url), a, script, foreignObject, Filter (feImage lädt Dateien) und Animationen.
ELEMENTE = {"svg", "g", "defs", "title", "desc", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text",
            "tspan", "textPath", "linearGradient", "radialGradient", "stop", "clipPath", "mask", "pattern", "marker"}
KOPF = re.compile(r"^\ufeff?\s*<\?xml\s[^<>]*?\?>")
BMP_KOPF, DIB_KOPF = 14, 40
# Unter Windows zuerst die normale Anbindung: Nur sie kennt die Windows-Schriften ("offscreen" sucht Schriften in einem Qt-Ordner,
# den PySide6 nicht mitbringt, dann fehlt Text). Ein Fenster entsteht dabei nicht. Anderswo zuerst ohne Bildschirm.
PLATTFORMEN = ("", "offscreen") if sys.platform == "win32" else ("offscreen", "")


class SvgFehler(ValueError):
    pass


def _name(tag: str) -> tuple[str, str]:
    if tag.startswith("{"):
        ns, _, lokal = tag[1:].partition("}")
        return ns, lokal
    return "", tag


def pruefe_svg(svg) -> str:
    """Gibt das SVG zurück, wenn es nur zeichnet. Sonst SvgFehler mit einem Satz, den Claude versteht."""
    if not isinstance(svg, str) or not svg.strip():
        raise SvgFehler("Das SVG ist leer.")
    groesse = len(svg.encode("utf-8"))
    if groesse > MAX_BYTES:
        raise SvgFehler(f"Das SVG hat {groesse // 1000} KB, erlaubt sind höchstens {MAX_BYTES // 1000} KB.")
    klein = svg.lower()
    if "<!doctype" in klein or "<!entity" in klein:
        raise SvgFehler("DOCTYPE und ENTITY sind nicht erlaubt.")
    if "<?" in KOPF.sub("", svg, count=1):  # nur die Kopfzeile <?xml ...?> ganz vorn, keine xml-stylesheet und dergleichen
        raise SvgFehler("Verarbeitungsanweisungen (<?...?>) sind nicht erlaubt.")
    if (kopf := KOPF.match(svg)) and (kodierung := re.search(r"encoding\s*=\s*['\"]([^'\"]*)", kopf[0])) and \
            kodierung[1].lower().replace("-", "").replace("_", "") != "utf8":
        raise SvgFehler("Nur UTF-8 (Qt bekommt Bytes und würde eine andere Kodierung anders lesen als diese Prüfung).")
    try:
        wurzel = ET.fromstring(svg)
    except ET.ParseError as e:
        raise SvgFehler(f"Kein gültiges XML: {e}") from None
    if _name(wurzel.tag) not in (("", "svg"), (SVG_NS, "svg")):
        raise SvgFehler("Das äusserste Element muss <svg> sein.")
    _pruefe_aufwand(wurzel)
    for n, el in enumerate(wurzel.iter()):
        if n >= MAX_ELEMENTE:
            raise SvgFehler(f"Mehr als {MAX_ELEMENTE} Elemente.")
        ns, lokal = _name(el.tag)
        if ns not in ("", SVG_NS) or lokal not in ELEMENTE:
            raise SvgFehler(f"<{lokal}> ist nicht erlaubt. Erlaubt: {', '.join(sorted(ELEMENTE))}.")
        for schluessel, wert in el.attrib.items():
            _pruefe_attribut(lokal, *_name(schluessel), wert)
    return svg


def _pruefe_aufwand(wurzel) -> None:
    """Tiefe, Zahl und gegenseitige Verweise der Vervielfacher begrenzen (siehe VERVIELFACHER). Ohne Rekursion: Ein sehr tief
    verschachteltes SVG soll hier eine Meldung geben, nicht den Stapel von Python oder Qt sprengen."""
    ids = {el.get("id"): _name(el.tag)[1] for el in wurzel.iter() if el.get("id")}
    offen, gesamt, zahl = [(wurzel, 1, None)], 0, 0
    inhalt: dict[int, int] = {}
    while offen:
        el, tiefe, in_wem = offen.pop()
        gesamt += 1
        if gesamt > MAX_ELEMENTE:
            raise SvgFehler(f"Mehr als {MAX_ELEMENTE} Elemente.")
        if tiefe > MAX_TIEFE:
            raise SvgFehler(f"Tiefer als {MAX_TIEFE} Ebenen verschachtelt.")
        lokal = _name(el.tag)[1]
        if lokal in VERVIELFACHER:
            zahl += 1
            if zahl > MAX_VERVIELFACHER:
                raise SvgFehler(f"Mehr als {MAX_VERVIELFACHER} pattern, marker, mask und clipPath zusammen.")
            if in_wem is not None:
                raise SvgFehler(f"<{lokal}> in einem anderen pattern, marker, mask oder clipPath ist nicht erlaubt.")
        if in_wem is not None or lokal in VERVIELFACHER:
            for ziel in _verweise(el):
                if ids.get(ziel) in VERVIELFACHER:
                    raise SvgFehler(f"<{lokal}> verweist aus einem pattern, marker, mask oder clipPath auf ein weiteres (#{ziel[:40]}).")
        if in_wem is not None:
            inhalt[in_wem] = inhalt.get(in_wem, 0) + 1
            if inhalt[in_wem] > MAX_INHALT:
                raise SvgFehler(f"Mehr als {MAX_INHALT} Elemente in einem pattern, marker, mask oder clipPath.")
        for name in ("width", "height", "markerWidth", "markerHeight"):
            zahlen = re.match(r"\s*([+-]?[\d.]+(?:e[+-]?\d+)?)", el.get(name) or "", re.I)
            if zahlen and _zu_gross(zahlen[1]):
                raise SvgFehler(f"{name} an <{lokal}> ist zu gross (höchstens {MAX_MASS}).")
        innen = id(el) if lokal in VERVIELFACHER else in_wem
        offen.extend((kind, tiefe + 1, innen) for kind in el)


def _zu_gross(zahl: str) -> bool:
    try:
        return not abs(float(zahl)) <= MAX_MASS
    except ValueError:
        return False


def _verweise(el) -> list[str]:
    """Die ids, auf die ein Element zeigt: href="#id" und url(#id) in jedem Attribut."""
    aus = []
    for schluessel, wert in el.attrib.items():
        if _name(schluessel)[1] == "href" and wert.strip().startswith("#"):
            aus.append(wert.strip()[1:])
        aus += [m.strip() for m in re.findall(r"url\(\s*['\"]?\s*#([^)'\"]*)", wert, re.I)]
    return aus


def _pruefe_attribut(element: str, ns: str, name: str, wert: str) -> None:
    if ns not in ("", XLINK_NS, XML_NS) or (ns == XML_NS and name not in ("space", "lang")) or (ns == XLINK_NS and name != "href"):
        raise SvgFehler(f"Attribut {name} an <{element}> ist nicht erlaubt.")
    if name.lower().startswith("on"):
        raise SvgFehler(f"Ereignis-Attribute wie {name} sind nicht erlaubt.")
    if "\\" in wert:  # CSS-Umschreibungen wie u\72l( könnten die Prüfung unten umgehen
        raise SvgFehler(f"Rückstriche in Attributen sind nicht erlaubt ({name} an <{element}>).")
    if name == "href" and not wert.strip().startswith("#"):
        raise SvgFehler("Verweise nur innerhalb des SVG (#id), nie auf Dateien oder Webseiten.")
    dicht = re.sub(r"\s+", "", wert).lower()
    if any(not teil.lstrip("'\"").startswith("#") for teil in dicht.split("url(")[1:]):
        raise SvgFehler("url(...) nur innerhalb des SVG (#id), nie auf Dateien oder Webseiten.")
    if any(w in dicht for w in ("javascript:", "@import", "expression(")):
        raise SvgFehler(f"Unerlaubter Inhalt in {name} an <{element}>.")


def masse(svg_breite, svg_hoehe, breite=None, hoehe=None) -> tuple[int, int]:
    """Zielgrösse in Pixeln: aus breite und hoehe, sonst aus dem SVG. Ist nur eines angegeben, bleibt das Seitenverhältnis.
    Höchstens MAX_SEITE je Seite (dann verkleinert, Seitenverhältnis bleibt), mindestens MIN_SEITE."""
    gut = lambda w: isinstance(w, (int, float)) and not isinstance(w, bool) and w == w and 0 < w < 1e6  # noqa: E731
    sb, sh = (svg_breite, svg_hoehe) if gut(svg_breite) and gut(svg_hoehe) else (800, 600)
    breite, hoehe = (breite if gut(breite) else None), (hoehe if gut(hoehe) else None)
    if breite and hoehe:
        b, h = breite, hoehe
    elif breite:
        b, h = breite, breite * sh / sb
    elif hoehe:
        b, h = hoehe * sb / sh, hoehe
    else:
        b, h = sb, sh
    f = min(1.0, MAX_SEITE / max(b, h))
    return max(MIN_SEITE, min(MAX_SEITE, round(b * f))), max(MIN_SEITE, min(MAX_SEITE, round(h * f)))


def dib_aus_bmp(bmp: bytes) -> tuple[bytes, tuple[int, int]]:
    """Die BMP-Datei aus dem Rechenprozess ohne ihren 14-Byte-Kopf ist genau das Format CF_DIB. Prüft den Aufbau streng."""
    if not isinstance(bmp, (bytes, bytearray)) or len(bmp) < BMP_KOPF + DIB_KOPF or bmp[:2] != b"BM":
        raise OSError("Der Rechenprozess lieferte kein BMP-Bild.")
    versatz = struct.unpack_from("<I", bmp, 10)[0]
    kopf, breite, hoehe, ebenen, bits, kompression = struct.unpack_from("<IiiHHI", bmp, BMP_KOPF)
    if kopf != DIB_KOPF or versatz != BMP_KOPF + DIB_KOPF or ebenen != 1 or bits not in (24, 32) or kompression != 0:
        raise OSError(f"Unerwartetes BMP (Kopf {kopf}, {bits} Bit, Kompression {kompression}).")
    if not (0 < breite <= MAX_SEITE and 0 < abs(hoehe) <= MAX_SEITE):
        raise OSError(f"Unerwartete Bildgrösse {breite} x {hoehe}.")
    zeile = (breite * bits + 31) // 32 * 4
    ende = versatz + zeile * abs(hoehe)
    if len(bmp) < ende:
        raise OSError("Das BMP ist abgeschnitten.")
    return bytes(bmp[BMP_KOPF:ende]), (breite, abs(hoehe))


def dib_aus_foto(foto) -> tuple[bytes, tuple[int, int]]:
    """Ein Stück Bildschirmfoto (Pillow) fürs Einfügen (CF_DIB), höchstens MAX_SEITE je Seite."""
    import io
    f = min(1.0, MAX_SEITE / max(foto.size))
    if f < 1:
        from PIL import Image
        foto = foto.resize((max(round(foto.width * f), 1), max(round(foto.height * f), 1)), Image.LANCZOS)
    puffer = io.BytesIO()
    foto.save(puffer, "BMP")
    return dib_aus_bmp(puffer.getvalue())


def _zahl_arg(w) -> str:
    return str(int(w)) if isinstance(w, (int, float)) and not isinstance(w, bool) and w == w and 0 < w < 1e6 else "-"


def rendere(svg: str, breite=None, hoehe=None, kind: list[str] | None = None) -> tuple[bytes, tuple[int, int]]:
    """SVG zu CF_DIB, in einem eigenen Prozess. Gibt (dib, (breite, hoehe)) zurück. Unerlaubtes SVG: SvgFehler,
    jede andere Panne (kein PySide6, Zeitgrenze, kaputtes Bild): OSError."""
    pruefe_svg(svg)
    befehl = (kind or [sys.executable, "-m", "dirigent.bild"]) + [_zahl_arg(breite), _zahl_arg(hoehe)]
    letzter = ""
    for plattform in PLATTFORMEN:  # geht die erste Anbindung nicht, die zweite
        env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"} | ({"QT_QPA_PLATFORM": plattform} if plattform else {})
        try:
            r = subprocess.run(befehl, input=svg.encode("utf-8"), capture_output=True, timeout=ZEITGRENZE_S, env=env,
                               creationflags=0x08000000 if sys.platform == "win32" else 0)  # kein Konsolenfenster
        except subprocess.TimeoutExpired:
            raise OSError(f"Das Bild zu rechnen dauerte länger als {ZEITGRENZE_S} Sekunden. Einfacher zeichnen.") from None
        if r.returncode == 0:
            return dib_aus_bmp(r.stdout)
        letzter = r.stderr.decode("utf-8", "replace").strip()
        if r.returncode == 4:  # Qt versteht das SVG nicht: eine andere Anbindung hilft dann auch nicht
            break
    raise OSError(f"Das Bild liess sich nicht rechnen: {letzter[-200:] or 'ohne Meldung'}")


def _rechne(svg: bytes, breite, hoehe) -> bytes:
    """Im Rechenprozess: SVG mit Qt zu einer BMP-Datei, weisser Hintergrund (Paint kennt keine Durchsicht)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    _app = QGuiApplication([sys.argv[0]])  # noqa: F841  Schriften für <text> brauchen eine Qt-Anwendung
    maler = QSvgRenderer(QByteArray(svg))
    if not maler.isValid():
        raise SvgFehler("Qt versteht dieses SVG nicht.")
    standard = maler.defaultSize()
    b, h = masse(standard.width(), standard.height(), breite, hoehe)
    bild = QImage(b, h, QImage.Format.Format_RGB32)
    bild.fill(QColor("white"))
    pinsel = QPainter(bild)
    pinsel.setRenderHint(QPainter.RenderHint.Antialiasing)
    pinsel.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    maler.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    maler.render(pinsel, QRectF(0, 0, b, h))
    pinsel.end()
    puffer = QByteArray()
    ziel = QBuffer(puffer)
    ziel.open(QIODevice.OpenModeFlag.WriteOnly)
    if not bild.save(ziel, "BMP"):
        raise OSError("Qt konnte das BMP nicht schreiben.")
    ziel.close()
    return bytes(puffer.data())


def in_zwischenablage(dib: bytes) -> int:
    """Legt das Bild als CF_DIB in die Windows-Zwischenablage, nicht in ihren Verlauf und nicht in die Cloud. Gibt die Folgenummer;
    was vorher darin war (Text), legt werkzeuge.py nach dem Einfügen zurück. Der ctypes-Teil steht in ablage.py."""
    from . import ablage
    return ablage.setze(ablage.CF_DIB, dib, privat=True)


def haupt(argv: list[str]) -> int:
    """Rechenprozess: SVG auf der Standardeingabe, BMP auf der Standardausgabe. Rückgabe 4: Qt versteht das SVG nicht."""
    zahl = lambda a: int(a) if a.isdigit() else None  # noqa: E731
    breite, hoehe = (zahl(argv[0]), zahl(argv[1])) if len(argv) == 2 else (None, None)
    roh = sys.stdin.buffer.read(MAX_BYTES + 1)
    try:
        pruefe_svg(roh.decode("utf-8"))  # nochmals: der Prozess prüft selbst, wer auch immer ihn aufruft
        bmp = _rechne(roh, breite, hoehe)
    except SvgFehler as e:
        print(f"SVG abgelehnt: {e}", file=sys.stderr)
        return 4
    except UnicodeDecodeError:
        print("SVG ist kein UTF-8", file=sys.stderr)
        return 4
    except ImportError as e:
        print(f"PySide6 fehlt ({e.name}); unter Windows mit uv sync installieren", file=sys.stderr)
        return 3
    except Exception as e:  # noqa: BLE001  jede andere Panne als kurze Meldung, ohne Bild
        print(f"{type(e).__name__}: {str(e)[:160]}", file=sys.stderr)
        return 2
    sys.stdout.buffer.write(bmp)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(haupt(sys.argv[1:]))
