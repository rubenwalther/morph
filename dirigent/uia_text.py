"""Der ganze Text des vorderen Fensters, auch was weggerollt ist, für das Werkzeug `dokument` (dokument.py). NOCH NIE UNTER WINDOWS GELAUFEN.

Windows gibt ihn über das Textmuster her (TextPattern, wie uia.terminal). Zu erwarten ist:
- Word, Editor, Outlook (klassisch): alles, sofort. Terminals: alles, was sich dort hochrollen lässt.
- Chrome, Edge, Brave, Firefox und Programme aus Webteilen (neues Outlook, Slack): die ganze Seite. Sie bauen ihren Baum erst auf, wenn jemand fragt, ein PDF
  im Browser sogar Seite für Seite: Darum fragt er, bis nichts mehr dazukommt. Was eine Seite erst beim Rollen lädt, fehlt.
- VS Code: oft nur die sichtbaren Zeilen. Google Docs und Spiele: nichts, dort ist der Text gemalt.
Gibt es kein Textmuster, setzt er die Namen der einzelnen Textstellen zusammen ("baum").

Was in Passwort- und Kartenfeldern steht, wird herausgeschnitten. Geht das nicht sicher, gibt es gar keinen Text.

Läuft nur im eigenen Faden (dokument._neben): Ein Aufruf in ein fremdes Programm lässt sich nicht abbrechen.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import uia
from . import windows as w
from .pfoertner import ADRESSFELD, Lage, geschuetzt, glatt

TEXTMUSTER = 10014
EDIT, KOMBI, STELLE, DOKUMENT = 50004, 50003, 50020, 50030  # UIA_..ControlTypeId
TYP, NAME, NACHKOMMEN = 30003, 30005, 4  # UIA_ControlTypePropertyId, UIA_NamePropertyId, TreeScope_Descendants
ANFANG, ENDE = 0, 1  # TextPatternRangeEndpoint
ZEICHEN = 0  # TextUnit_Character
MAX = 3_000_000  # Zeichen
WAHL_S = 0.6  # so lange darf es dauern, bis Windows die neue Markierung nennt
GEDULD_S, TAKT_S, LEER_S = 5.0, 0.25, 1.2  # so lange wächst eine Webseite höchstens; so oft sieht er nach; so lange wartet er, wenn noch gar nichts kam
SICHT = "\ue000"  # steht im Text dort, wo das Sichtbare endet
VERDECKT = "[verdecktes Feld]"


class Unsicher(Exception):
    """Ein Passwort- oder Kartenfeld, dessen Inhalt sich nicht sicher herausschneiden lässt."""


class ZuLange(Unsicher):
    """Die Zeit reichte nicht, um alle Felder zu prüfen. Von einem Passwortfeld weiss er nichts."""


@dataclass(frozen=True)
class Fenstertext:
    text: str = ""
    wie: str = ""  # "muster" oder "baum"
    adresse: str = ""  # was in der Adresszeile des Browsers steht
    web: bool = False  # eine Webseite oder ein Programm daraus: Kommt sehr wenig, fehlt wohl der Rest
    grund: str = ""  # "geschuetzt": kein Text wegen eines Passwort- oder Kartenfelds; "zeit": nicht fertig geprüft; "eigen": das eigene Fenster


def _dienst():
    from uiautomation.uiautomation import _AutomationClient
    return _AutomationClient.instance().IUIAutomation


def _alle(element, typ: int, hoechstens: int = 2000) -> list:
    """Alle Nachkommen dieser Art. Windows sucht selbst (FindAll), das geht viel schneller, als jedes Element einzeln zu holen."""
    funde = element.FindAll(NACHKOMMEN, _dienst().CreatePropertyCondition(TYP, typ))
    if funde and funde.Length > hoechstens:
        raise Unsicher("zu viele")
    return [funde.GetElement(i) for i in range(funde.Length)] if funde else []


def _geheime(element, ende: float) -> list:
    """Die Passwort- und Kartenfelder darin."""
    aus = []
    for e in _alle(element, EDIT) + _alle(element, KOMBI):
        if time.monotonic() > ende:
            raise ZuLange("dauert zu lange")
        if geschuetzt(Lage(element=e.CurrentName or "", typ="edit", passwort=bool(e.CurrentIsPassword))):
            aus.append(e)
    return aus


def _bis(ganz, stueck, wo: int) -> int:
    """So viele Zeichen stehen vor dem Anfang oder dem Ende dieses Stücks."""
    davor = ganz.Clone()
    davor.MoveEndpointByRange(ENDE, stueck, wo)
    return len(davor.GetText(MAX))


def _text_von(c, ende: float) -> str:
    """Der ganze Text eines Elements, ohne Geheimes, mit SICHT am Ende des Sichtbaren."""
    muster = c.GetPattern(TEXTMUSTER)
    if not muster:
        return ""
    muster = getattr(muster, "pattern", muster)  # die Schnittstelle von Windows selbst: RangeFromChild ging in der Hülle nicht immer
    ganz = muster.DocumentRange
    text = ganz.GetText(MAX) or ""
    if not text.strip():
        return ""
    weg = []
    for e in _geheime(c.Element, ende):
        try:
            stueck = muster.RangeFromChild(e)
            inhalt = stueck.GetText(MAX) or ""
            ab = _bis(ganz, stueck, ANFANG) if inhalt.strip() else 0
        except Exception:
            raise Unsicher("Windows sagt nicht, wo das Feld steht") from None
        if inhalt.strip():
            if text[ab:ab + len(inhalt)] != inhalt:
                raise Unsicher("das Feld steht nicht, wo Windows sagt")
            weg.append((ab, ab + len(inhalt)))
    try:
        sicht = muster.GetVisibleRanges()
        bis = _bis(ganz, sicht.GetElement(sicht.Length - 1), ENDE) if sicht and sicht.Length else 0
    except Exception:  # nur ein Hinweis
        bis = 0
    text = text.replace(SICHT, " ")
    if 0 < bis < len(text.rstrip()):
        text = text[:bis] + SICHT + text[bis:]
        weg = [(a + (a >= bis), e + (e > bis)) for a, e in weg]
    for a, e in sorted(weg, reverse=True):
        text = text[:a] + VERDECKT + (SICHT if SICHT in text[a:e] else "") + text[e:]
    return text


def _flaeche(c) -> int:
    try:
        r = c.BoundingRectangle
        return max(r.right - r.left, 0) * max(r.bottom - r.top, 0)
    except Exception:
        return 0


def _kandidaten(auto, wurzel) -> list:
    """Wo der Text stehen kann: die Dokumente im Fenster, das grösste zuerst; ohne solche das Feld mit dem Cursor (auch ein Terminal)."""
    aus = []
    for e in _alle(wurzel.Element, DOKUMENT):
        if not e.CurrentIsOffscreen:  # Tabs im Hintergrund
            aus.append(auto.Control.CreateControlFromElement(e))
    if aus:
        return sorted(aus, key=_flaeche, reverse=True)[:12]
    c = auto.GetFocusedControl()
    for i in range(8):
        if c is None:
            break
        if (i == 0 or uia._typ(c) in ("document", "edit")) and not geschuetzt(Lage(element=c.Name or "", typ="edit", passwort=uia._passwort(c))) and c.GetPattern(TEXTMUSTER):
            return [c]
        c = c.GetParentControl()
    return []


def _eng(text: str) -> str:
    return "".join(text.split())


def _baum(element, ende: float) -> str:
    """Ohne Textmuster: die Namen aller Textstellen, in einem einzigen Aufruf geholt."""
    if _geheime(element, ende):  # ob das Feld leer ist, lässt sich hier nicht sicher sagen
        raise Unsicher("Passwort- oder Kartenfeld")
    dienst = _dienst()
    nur = dienst.CreateCacheRequest()
    nur.AddProperty(NAME)
    funde = element.FindAllBuildCache(NACHKOMMEN, dienst.CreatePropertyCondition(TYP, STELLE), nur)
    aus: list[str] = []
    for i in range(min(funde.Length if funde else 0, 20000)):
        name = (funde.GetElement(i).CachedName or "").strip()
        if name and (not aus or aus[-1] != name):
            aus.append(name)
    return "\n".join(aus)


def _adresse(auto, wurzel, ende: float) -> str:
    """Die Adresszeile des Browsers. Nie ein Feld in der Seite: Eine Seite könnte sonst selbst sagen, welche Datei offen ist."""
    for e in _alle(wurzel.Element, EDIT)[:60]:
        if time.monotonic() > ende:
            return ""
        if not ADRESSFELD.search(glatt(e.CurrentName or "")):
            continue
        c = feld = auto.Control.CreateControlFromElement(e)
        while c is not None and uia._typ(c) != "document" and time.monotonic() < ende:
            c = c.GetParentControl()
        if c is None:
            return uia._wert(feld)
    return ""


def _einmal(hwnd, ende: float) -> Fenstertext:
    auto = uia._auto()
    wurzel = auto.ControlFromHandle(hwnd)
    if wurzel is None:
        return Fenstertext()
    texte: list[str] = []
    web = False
    try:
        for c in _kandidaten(auto, wurzel):
            try:
                web = web or (c.FrameworkId or "") in ("Chrome", "Gecko")
                text = _text_von(c, ende)
            except Unsicher:
                raise
            except Exception:  # COM: Dieses Element antwortet nicht
                continue
            if text.strip() and not any(_eng(text.replace(SICHT, ""))[:400] in _eng(da.replace(SICHT, "")) for da in texte):  # ein Rahmen, dessen Text schon im äusseren steht
                texte.append(text if SICHT not in "".join(texte) else text.replace(SICHT, ""))
        text, wie = "\n\n".join(texte), "muster"
        if not text.strip():
            text, wie = _baum(wurzel.Element, ende), "baum"
    except ZuLange:
        return Fenstertext(grund="zeit", web=web)
    except Unsicher:
        return Fenstertext(grund="geschuetzt")
    try:
        adresse = _adresse(auto, wurzel, ende)
    except Exception:
        adresse = ""
    return Fenstertext(text, wie if text.strip() else "", adresse, web)


def lies(geduld_s: float = GEDULD_S) -> Fenstertext:
    """Der Text des vorderen Fensters. Wirft nie; ging es nicht, ist er leer."""
    hwnd = w.user32.GetForegroundWindow()
    if hwnd in uia.EIGENE_HWNDS or uia._pid(hwnd) in uia.APP_PIDS | uia.EIGENE_PIDS:
        return Fenstertext(grund="eigen")
    start, da = time.monotonic(), Fenstertext()
    while True:
        try:
            neu = _einmal(hwnd, start + geduld_s)
        except Exception:
            neu = Fenstertext()
        if neu.grund:  # lief nur die Zeit ab, gilt, was davor schon ganz geprüft war
            return da if neu.grund == "zeit" and da.text.strip() else neu
        gewachsen, leer = len(neu.text) > len(da.text), not (neu.text.strip() or da.text.strip())
        da = neu if gewachsen or leer else da
        if time.monotonic() - start > (LEER_S if leer else geduld_s) or not leer and not (neu.web and gewachsen):
            return da
        time.sleep(TAKT_S)


def _feld():
    """Das Textmuster des Felds mit dem Cursor. None: Es ist kein gewöhnliches Textfeld, oder Windows nennt seinen Text nicht. Nie das Dokument darum herum: In einem Chat wäre das der ganze Verlauf."""
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if hwnd in uia.EIGENE_HWNDS or uia._pid(hwnd) in uia.APP_PIDS | uia.EIGENE_PIDS or (c := auto.GetFocusedControl()) is None or uia._typ(c) not in ("edit", "document") \
            or geschuetzt(Lage(element=c.Name or "", typ="edit", passwort=uia._passwort(c))):
        return None
    muster = c.GetPattern(TEXTMUSTER)
    return getattr(muster, "pattern", muster) if muster else None


def feld_lesen() -> tuple[str, bool] | None:
    """(alles, was in dem Feld mit dem Cursor steht; steht der Cursor am Ende?), für textaendern.py. None: Das sagt Windows hier nicht."""
    if (muster := _feld()) is None:
        return None
    ganz = muster.DocumentRange
    text = ganz.GetText(MAX) or ""
    try:
        wahl = muster.GetSelection()
        am_ende = bool(wahl and wahl.Length) and _bis(ganz, wahl.GetElement(wahl.Length - 1), ENDE) >= len(text.rstrip())
    except Exception:  # nur, wohin der Cursor nachher soll
        am_ende = False
    return text, am_ende


def feld_waehlen(davor: str, alt: str) -> tuple[str, str] | None:
    """Markiert in diesem Feld die Stelle `alt`, vor der `davor` steht, und gibt zurück, was laut Windows danach wirklich davor steht und markiert ist. None: Es gibt sie nicht. Ob beides stimmt, prüft der
    Aufrufer, bevor er etwas ersetzt. Beides mit \\n als Umbruch; Windows nennt ihn oft anders, darum sucht er die erste Zeile mit Text und zählt von dort.

    Suchen lässt sich der Text nicht überall: Im eigenen Testfeld (Qt) ging es am 24.12. auf dem PC des Nutzers nicht, im Editor am selben Tag schon. Stimmt die Stelle danach nicht, zählt er sie von vorn ab."""
    if (muster := _feld()) is None or not alt.strip():
        return None
    ganz, da = muster.DocumentRange, None
    for finde in (_gesucht, _abgezaehlt):
        try:
            fund = finde(ganz, davor, alt)
        except Exception:  # dieses Programm kann es nicht: der andere Weg
            fund = None
        if fund is None:
            continue
        da = _markiert(muster, ganz, fund) or da
        if da is not None and (_umbruch(da[0]), _umbruch(da[1])) == (davor, alt):
            return da
    return da


def _umbruch(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")


def _gesucht(ganz, davor: str, alt: str):
    """Windows sucht die erste Zeile mit Text."""
    erste = next(z for z in alt.split("\n") if z.strip())
    vorn = alt.index(erste)
    if (fund := _fund(ganz, erste, (davor + alt).count(erste, 0, len(davor) + vorn))) is not None:
        _weite(fund, vorn, len(alt) - vorn - len(erste))
    return fund


def _abgezaehlt(ganz, davor: str, alt: str):
    """Zeichen für Zeichen vom Anfang des Felds. Was ein Zeichen ist, sieht nicht jedes Programm gleich (Umbrüche, Emojis): Er liest nach und rückt zurecht."""
    if davor + alt not in _umbruch(ganz.GetText(MAX) or ""):
        return None
    ab = ganz.Clone()
    ab.MoveEndpointByRange(ENDE, ganz, ANFANG)
    _dehne(ab, len(davor))
    fund = ab.Clone()
    fund.MoveEndpointByRange(ANFANG, ab, ENDE)
    _dehne(fund, len(alt))
    return fund


def _dehne(stueck, n: int) -> None:
    for _ in range(4):
        if not (fehlt := n - len(_umbruch(stueck.GetText(MAX) or ""))):
            return
        stueck.MoveEndpointByUnit(ENDE, ZEICHEN, fehlt)


def _markiert(muster, ganz, fund) -> tuple[str, str] | None:
    """Markiert es und liest nach: was laut Windows davor steht und was markiert ist."""
    soll = fund.GetText(MAX)
    fund.Select()
    ende = time.monotonic() + WAHL_S
    while True:  # Browser und Programme aus Webteilen markieren erst einen Augenblick später
        wahl = muster.GetSelection()
        ist = wahl.GetElement(0) if wahl and wahl.Length == 1 else None
        if ist is not None and ist.GetText(MAX) == soll or time.monotonic() > ende:
            break
        time.sleep(0.03)
    if ist is None:
        return None
    kopf = ganz.Clone()
    kopf.MoveEndpointByRange(ENDE, ist, ANFANG)
    return kopf.GetText(MAX) or "", ist.GetText(MAX) or ""


def _fund(ganz, erste: str, nr: int):
    """Die nr-te Stelle (ab 0), an der das steht, oder None."""
    rest, fund = ganz.Clone(), None
    for i in range(nr + 1):
        fund = rest.FindText(erste, False, False)
        if not fund:
            return None
        if i < nr:
            rest.MoveEndpointByRange(ANFANG, fund, ENDE)
    return fund


def _weite(fund, davor: int, dahinter: int) -> None:
    """Umbrüche davor und dahinter zählt Windows als je ein Zeichen."""
    if davor:
        fund.MoveEndpointByUnit(ANFANG, ZEICHEN, -davor)
    if dahinter:
        fund.MoveEndpointByUnit(ENDE, ZEICHEN, dahinter)


def adresse(sekunden: float = 1.5) -> str:
    """Nur die Adresszeile des Browsers vorn, ganz ("arxiv.org/pdf/1706.03762"), ohne auf den Text zu warten (papier.py). "" wenn Windows sie nicht nennt. NOCH NIE UNTER WINDOWS GELAUFEN."""
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if hwnd in uia.EIGENE_HWNDS or (wurzel := auto.ControlFromHandle(hwnd)) is None:
        return ""
    return _adresse(auto, wurzel, time.monotonic() + sekunden)


def waehle(alt: str, erste: str, nr: int) -> str | None:
    """Markiert im vorderen Text genau diese Stelle und gibt zurück, was danach laut Windows markiert ist; None, wenn es sie dort nicht gibt. erste: ihre erste Zeile mit Text, nr: die wievielte
    davon es ist, ab 0. Ob es das Richtige ist, vergleicht der Aufrufer (textaendern.py), bevor er etwas löscht."""
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if hwnd in uia.EIGENE_HWNDS or uia._pid(hwnd) in uia.APP_PIDS | uia.EIGENE_PIDS or (wurzel := auto.ControlFromHandle(hwnd)) is None:
        return None
    for c in _kandidaten(auto, wurzel)[:3]:
        muster = c.GetPattern(TEXTMUSTER)
        if not muster:
            continue
        muster = getattr(muster, "pattern", muster)
        if (fund := _fund(muster.DocumentRange, erste, nr)) is None:
            continue
        davor = alt.index(erste)
        _weite(fund, davor, len(alt) - davor - len(erste))
        fund.Select()
        wahl = muster.GetSelection()
        return wahl.GetElement(0).GetText(MAX) if wahl and wahl.Length else None
    return None
