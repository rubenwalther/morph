"""Alltägliche Handgriffe ohne Claude: "Geh zu Chrome", "Scroll runter", "Neuer Tab", "Lauter", "Wie spät ist es?".

Über Claude dauert so etwas rund drei Sekunden, hier Bruchteile davon. Darum nur, was eindeutig ist: ein ganzer Satz aus der Liste, nichts dahinter. Was
schon etwas anderes heisst ("Weiter", "Zurück", "Pause", "Schneller", "Grösser"), steht hier nie. Im Zweifel antwortet Claude: tu() gibt dann False.

Jeder Handgriff geht durch dasselbe Tor wie einer von Claude (werkzeuge.fuehre_aus: Pförtner, gesperrte Fenster, Notstopp, Maus des Nutzers). Er sieht aber
vorher nach, ob der Pförtner ihn ohne Frage erlaubt: Aus einem kurzen Satz entsteht nie eine Karte. Nichts hier schliesst, löscht oder schickt etwas ab. Anrufe stehen in anruf.py.
Tasten für Tabs und Seiten gehen nur an einen Browser, der gerade vorn ist.
"""
from __future__ import annotations

import datetime as dt
import re
import time

from . import anruf
from .pfoertner import ERLAUBT, gesperrt, pruefe
from .protokoll import fuers_protokoll
from .texte import T, programmname

SCHRITTE = {"wenig": 3, "": 7, "viel": 15}  # Rasten des Mausrads
LAUTER_MAL = 5  # Windows ändert je Druck zwei Prozent
TON_NOCHMAL_S = 15.0  # "Ton aus" zweimal kurz hintereinander: Die Taste schaltet um und machte ihn sonst wieder an
HORCHEN_S = 0.4  # so lange hört er hin, ob überhaupt etwas läuft: Auch die Pausentaste schaltet um
TASTEN = {"neu": "ctrl+t", "naechster": "ctrl+tab", "voriger": "ctrl+shift+tab", "zurueck": "alt+left", "laden": "f5"}  # nur im Browser
# Namen, die auch eine Stelle in einer Seite oder in Morph selbst meinen: "Geh zu den Einstellungen"
ORTE = frozenset("""einstellungen settings kalender calendar mail mails email fotos photos karten maps uhr clock wecker wetter weather musik music notizen notes start home anfang ende oben unten kamera camera
store download downloads desktop suche search hilfe help kontakte contacts dateien files aufgaben tasks nachrichten news tafel board zettel morph morph dirigent claude""".split())

_KANN = r"(?:(?:kannst|könntest|würdest)\s+du\s+(?:mir\s+)?|(?:can|could|would)\s+you\s+)?"
_WENIG = r"(?P<wenig>ein\s+(?:bisschen|wenig|kleines\s+stück|stück)|etwas|a\s+(?:little\s+)?bit(?:\s+(?:more|further))?|a\s+little(?:\s+(?:more|further))?|slightly)"
_VIEL = r"(?P<viel>viel|weit|ein\s+ganzes\s+stück|a\s+lot|far)"
_MASS = rf"(?:(?:noch\s+|wieder\s+)?(?:{_WENIG}|{_VIEL})|noch|weiter|wieder|noch\s+weiter|more|further|back)"
_RUNTER, _RAUF = r"(?:runter|hinunter|herunter|nach\s+unten|abwärts|down(?:wards)?)", r"(?:rauf|hoch|hinauf|herauf|nach\s+oben|aufwärts|up(?:wards)?)"
_WOHIN = rf"(?:(?P<runter>{_RUNTER})|(?P<rauf>{_RAUF}))"
_AUF_SEITE = r"(?:\s+(?:auf\s+der\s+seite|on\s+(?:the|this)\s+page))?"
ROLLEN = (re.compile(rf"^{_KANN}(?:scrolle?|rolle?)\s+(?:{_MASS}\s+)?{_WOHIN}{_AUF_SEITE}$"), re.compile(rf"^{_KANN}(?:scrolle?|rolle?)\s+{_WOHIN}\s+{_MASS}{_AUF_SEITE}$"),
          re.compile(rf"^{_KANN}(?:{_MASS}\s+)?{_WOHIN}\s?(?:scrollen|rollen){_AUF_SEITE}$"))
_GANZ_U, _GANZ_O = r"(?:ganz\s+(?:nach\s+unten|runter|hinunter)|(?:all\s+the\s+way|right)\s+down|to\s+the\s+(?:very\s+)?bottom)", r"(?:ganz\s+(?:nach\s+oben|rauf|hoch|hinauf)|(?:all\s+the\s+way|right)\s+up|to\s+the\s+(?:very\s+)?top)"
GANZ = re.compile(rf"^{_KANN}(?P<verb>(?:scrolle?|rolle?|go|geh)\s+)?(?:(?P<runter>{_GANZ_U})|(?P<rauf>{_GANZ_O}))(?P<seite>\s+(?:auf\s+)?(?:der|of\s+the)\s+(?:seite|page))?(?P<ende>\s+scrollen)?$")
_ZUM = r"(?:(?:geh|wechsle?|wechsel|spring|go|switch|jump)\s+)?(?:(?:zum|in\s+den|to\s+the)\s+)?"
TAB = (("neu", re.compile(rf"^{_KANN}(?:(?:öffne?|mach|mache|open)\s+)?(?:(?:mir\s+)?(?:einen|ein|a)\s+)?(?:neue[rn]?|new)\s+tab(?:\s+(?:auf|öffnen|aufmachen))?$")),
       ("naechster", re.compile(rf"^{_ZUM}(?:nächste[rn]?|next)\s+tab$")), ("voriger", re.compile(rf"^{_ZUM}(?:vorherige[rn]?|vorige[rn]?|previous)\s+tab$")),
       ("zurueck", re.compile(r"^(?:geh\s+)?(?:(?:eine|die|zur)\s+)?(?:(?:vorherige|vorige)n?\s+)?seite\s+zurück$|^(?:geh\s+)?zurück\s+zur\s+(?:vorherigen|vorigen)\s+seite$|^(?:go\s+)?(?:back\s+(?:a|one)\s+page|one\s+page\s+back|back\s+to\s+the\s+previous\s+page)$")),
       ("laden", re.compile(rf"^{_KANN}(?:(?:lade?|lad)\s+(?:(?:die|diese)\s+)?seite\s+neu|(?:(?:die|diese)\s+)?(?:seite\s+)?neu\s?laden|(?:reload|refresh)\s+(?:the|this)\s+page|reload)$")))
_DEN_TON = r"(?:es|das|den\s+ton|die\s+lautstärke|den\s+(?:pc|computer))"
LAUT = (re.compile(rf"^{_KANN}(?:(?:mach|mache|stell|stelle)\s+)?(?:{_DEN_TON}\s+)?(?:(?:noch|etwas|viel|ein\s+(?:bisschen|wenig))\s+)*(?:(?P<lauter>lauter)|leiser)(?:\s+(?:machen|stellen))?$"),
        re.compile(r"^(?:(?:(?:a\s+(?:little\s+)?bit|a\s+little|much|even)\s+)?(?:(?P<lauter>louder)|quieter)|volume\s+(?:(?P<auf>up)|down)|turn\s+(?:it|the\s+(?:volume|sound))\s+(?:(?P<hoch>up)|down)(?:\s+a\s+(?:bit|little))?|turn\s+(?:(?P<rauf>up)|down)\s+the\s+(?:volume|sound))$"))
_AUS, _AN = r"(?:aus|ab|off|ausschalten|ausmachen|stumm(?:\s?schalten)?)", r"(?:wieder\s+)?(?:an|ein|on|anschalten|einschalten|anmachen)"
TON = re.compile(rf"^{_KANN}(?:(?:mach|mache|schalte?|turn)\s+)?(?:(?:den|the)\s+)?(?:ton|sound)\s+(?:(?P<aus>{_AUS})|{_AN})$|^{_KANN}(?:schalte?\s+)?den\s+(?:pc|computer)\s+(?P<stumm>stumm)(?:\s?schalten)?$|"
                 r"^(?:turn\s+)?(?P<off>off|on)\s+the\s+sound$|^(?:(?P<mute>mute)|unmute)\s+the\s+(?:pc|computer|sound|volume)$")
_LIED = r"(?:die\s+musik|den\s+song|das\s+(?:lied|video)|the\s+(?:music|song|video))"
MUSIK = (("pause", re.compile(rf"^{_KANN}(?:(?:musik|song|lied|video)\s+pausieren|(?:mach\s+)?(?:die\s+)?musik\s+aus(?:machen)?|(?:stop|turn\s+off)\s+the\s+music|pausiere?\s+{_LIED}|{_LIED}\s+pausieren|pause\s+{_LIED})$")),
         ("weiter", re.compile(rf"^{_KANN}(?:musik\s+(?:weiter|weiterspielen|fortsetzen)|(?:spiele?|mach)\s+die\s+musik\s+weiter|die\s+musik\s+weiterspielen|(?:resume|unpause|continue)\s+the\s+music)$")),
         ("naechstes", re.compile(rf"^{_KANN}(?:(?:spiele?|mach|play)\s+)?(?:(?:das|den|the)\s+)?(?:nächste[sr]?n?\s+(?:lied|song|track)|next\s+(?:song|track))(?:\s+(?:spielen|abspielen|an))?$|^(?:skip|überspring)\s+(?:(?:this|the|das|den)\s+)?(?:song|track|lied)$|^(?:das\s+)?lied\s+überspringen$")))
UHR = re.compile(r"^(?:(?:und\s+)?wie\s+spät\s+(?:ist\s+es|haben\s+wir(?:\s+es)?)|(?:weisst\s+du|sag\s+mir|kannst\s+du\s+mir\s+sagen)\s+wie\s+spät\s+es\s+ist|wie\s?viel\s+uhr(?:\s+(?:ist\s+es|haben\s+wir))|sag\s+mir\s+die\s+(?:uhrzeit|zeit)|what\s+time\s+is\s+it|what\s?(?:s|\s+is)\s+the\s+time|(?:tell\s+me|do\s+you\s+know)\s+(?:the\s+time|what\s+time\s+it\s+is))(?:\s+(?:gerade|now|right\s+now))?$")
TAG = re.compile(r"^(?:und\s+)?(?:welche[nr]?\s+(?:tag|wochentag)\s+(?:ist|haben\s+wir)(?:\s+(?:heute|es))?|welches\s+datum\s+(?:ist|haben\s+wir)(?:\s+heute)?|(?:was\s+ist|was\s+haben\s+wir)\s+heute\s+für\s+(?:ein|einen)\s+(?:tag|wochentag|datum)|was\s+für\s+(?:ein|einen)\s+(?:tag|wochentag|datum)\s+(?:ist|haben\s+wir)(?:\s+heute)?|"
                 r"(?:den|der)\s+wievielten?\s+(?:ist|haben\s+wir)(?:\s+heute)?|what\s+day\s+is\s+(?:it|today|it\s+today)|what\s?(?:s|\s+is)\s+(?:the\s+date|today\s?s\s+date)(?:\s+today)?|which\s+day\s+is\s+(?:it|today))$")
GROSS = re.compile(rf"^{_KANN}(?:(?:mach|mache)\s+(?:das|dieses)\s+fenster\s+(?:ganz\s+)?(?:gross|gro\u00df)|(?:das\s+)?fenster\s+maximieren|maximiere?\s+(?:das|dieses)\s+fenster|(?P<bloss>maximiere?\s+(?:das|es))|(?:maximi[sz]e|enlarge)\s+(?:the|this)\s+window|(?P<this>maximi[sz]e\s+(?:this|it)))$")
KLEIN = re.compile(rf"^{_KANN}(?:(?:das\s+)?fenster\s+minimieren|minimiere?\s+(?:das|dieses)\s+fenster|(?P<bloss>minimiere?\s+(?:das|es))|minimi[sz]e\s+(?:the|this)\s+window|(?P<this>minimi[sz]e\s+(?:this|it)))$")
ZU = (re.compile(r"^(?:geh|gehe|wechsle?|wechsel|spring|switch|go|change|jump)\s+(?:(?:wieder|zurück|back|over)\s+)*(?:zu|zum|zur|in|auf|to)\s+(?:(?:dem|the|my|meinem)\s+)?(?P<name>.+?)(?:\s+(?:fenster|window))?$"),
      re.compile(r"^(?:hole?|bring)\s+(?:mir\s+)?(?:(?:das|den|the)\s+)?(?P<name>.+?)(?:\s+(?:fenster|window))?\s+(?:nach\s+vorne?|in\s+den\s+vordergrund|to\s+the\s+(?:front|foreground))$"))


NEBENHER = frozenset({"laut", "ton", "uhr", "tag"})  # "Lauter", während er erklärt: Das bricht die Erklärung nicht ab


def befehl(t: str, kennt_ziel=lambda name: False) -> tuple[str, ...] | None:
    """t: weiche.norm(text) ohne Füllwörter. (Art, Wert) oder None. Die dritte Stelle "bloss": So gesagt könnte es auch die Tafel meinen."""
    for muster in ROLLEN:
        if m := muster.match(t):
            return "rollen", "runter" if m["runter"] else "rauf", "wenig" if m["wenig"] else "viel" if m["viel"] else ""
    if (m := GANZ.match(t)) and (m["verb"] or m["seite"] or m["ende"] or t.startswith(("ganz nach", "to the"))):  # "Ganz runter" allein kann auch den Ton meinen
        return "ganz", "runter" if m["runter"] else "rauf", "" if m["seite"] or m["ende"] or (m["verb"] or "").startswith(("scroll", "roll")) else "bloss"
    for art, muster in TAB:
        if muster.match(t):
            return "tab", art
    for muster in LAUT:
        if m := muster.match(t):
            return "laut", "lauter" if any(m.groupdict().values()) else "leiser"
    if m := TON.match(t):
        return "ton", "aus" if m["aus"] or m["stumm"] or m["mute"] or m["off"] == "off" else "an"
    for art, muster in MUSIK:
        if muster.match(t):
            return "musik", art
    if UHR.match(t) or TAG.match(t):
        return ("uhr",) if UHR.match(t) else ("tag",)
    for muster, art in ((GROSS, "maximiert"), (KLEIN, "minimiert")):
        if m := muster.match(t):
            return "fenster", art, "bloss" if m["bloss"] or m["this"] else ""
    for muster in ZU:
        if (m := muster.match(t)) and m["name"] not in ORTE and not re.search(r"\b(?:und|and)\b", m["name"]) and kennt_ziel(m["name"]):
            return "zu", m["name"]
    return anruf.befehl(t)


def gilt(d, b, text: str, direkt: bool):
    """Vom Hauptprogramm, wenn der Satz da ist. Sonst ist es ein gewöhnlicher Satz: während er arbeitet (Claude bekommt ihn als Zuruf), als Antwort auf seine Frage,
    wenn ihn im Modus "immer" auch der Fernseher gesagt haben kann, oder wenn die Tafel gemeint sein könnte."""
    if b.art == "frei" and direkt and not d.beschaeftigt() and (_zurueckholen(d, text) or _letzten_schritt(d, text)):
        return type(b)("sofort", text, ("rueckgaengig",))
    if b.art != "sofort":
        return b
    fragt = d.alltag.erwartet_antwort() or getattr(d.alltag, "_frage_kommt", False)  # auch, solange seine Frage noch zu hören ist
    if not direkt or fragt or d.beschaeftigt() and not (b.teile[0] in NEBENHER and d.redet_nur()) or (b.teile[-1] == "bloss" and (d.werkzeuge.tafel_steht() or d.werkzeuge.modell_da())):
        return type(b)("frei", text)
    return b


def _zurueckholen(d, text: str) -> bool:
    """"Mach das rückgängig", und das Letzte war ein Aufräumen von Morph (dateien.py): Dafür braucht es kein Claude. Meint er vielleicht etwas anderes, sieht Claude nach."""
    from .weiche import ohne_weckwort
    dateien = getattr(getattr(d, "werkzeuge", None), "dateien", None)
    return dateien is not None and not (d.alltag.erwartet_antwort() or getattr(d.alltag, "_frage_kommt", False)) and dateien.meint_zurueck(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text)


def _letzten_schritt(d, text: str) -> bool:
    """Dasselbe für alles andere, was Morph eben tat: eine Zeichnung, ein Text, ein Fenster (austausch.py)."""
    from .weiche import ohne_weckwort
    a = getattr(getattr(d, "werkzeuge", None), "austausch", None)
    return a is not None and not (d.alltag.erwartet_antwort() and not a.nachher or getattr(d.alltag, "_frage_kommt", False)) and a.schritte.gleich_zurueck(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text)


def _rueckgaengig(d) -> bool:
    a = getattr(d.werkzeuge, "austausch", None)
    if a is not None and a.schritte.liste and a.schritte.liste[-1].art not in ("datei", "fest"):
        was = a.schritte.liste[-1].was
        d.werkzeuge.halt()
        try:
            a.schritte.nimm()
        finally:
            d.werkzeuge.haende.loslassen()
        d._zeig_nur(T("austausch.zurueck", was=was))
        return True
    _handle(d, "dateien", {"zurueck": True}, kasten=False)
    d.antwort(d.werkzeuge.dateien.schlusssatz())
    return True


def tu(d, b) -> bool:
    """False: Hier geht es nicht sicher, dann soll es Claude tun."""
    from .werkzeuge import FalscheEingabe, Gestoppt
    art, *wert = b.teile
    if art in ("uhr", "tag"):
        jetzt = dt.datetime.now()
        d.antwort(T("sofort.uhr", uhr=f"{jetzt:%H:%M}") if art == "uhr" else
                  T("sofort.tag", tag=T("kontingent.tage").split("|")[jetzt.weekday()], nr=jetzt.day, monat=T("sofort.monate").split("|")[jetzt.month - 1], jahr=jetzt.year))
        return True
    try:
        d._eigenes_fenster_weg()
        if d.stopp.is_set():
            return True
        ok = anruf.sofort(d, art, *wert) if art in ("anruf", "auflegen", "mikro") else {"rollen": _rolle, "ganz": _ganz, "tab": _tab, "laut": _laut, "ton": _ton, "musik": _musik, "fenster": _fenster, "zu": _zu, "rueckgaengig": _rueckgaengig}[art](d, *wert)
    except Gestoppt:
        d._zeig_nur(T("blase.gestoppt"))
        return True
    except (FalscheEingabe, OSError) as e:
        d.protokoll.schreibe("fehler", name="sofort", grund=fuers_protokoll(e)[:200])
        return False
    d.protokoll.schreibe("sofort", art=art, ok=ok)
    return ok


def _handle(d, name: str, daten: dict, kasten: bool = True) -> None:
    w = d.werkzeuge
    w.halt()
    try:
        w.fuehre_aus(name, daten, kasten)
    finally:
        w.haende.loslassen()


def _taste(d, taste: str, zeige: str, mal: int = 1) -> bool:
    lage = d.haende.lage_fokus()
    if lage.prozess != "dirigent.exe" and gesperrt(lage.prozess, lage.titel, d.k.regeln):
        d._zeig_nur(T("fenster_gesperrt"))  # Claude dürfte es auch nicht
        return True
    if pruefe("key", {"text": taste, "repeat": mal}, lage, d.k.regeln).art != ERLAUBT:
        return False
    _handle(d, "key", {"text": taste, "repeat": mal})
    d._zeig_nur(zeige)
    return True


def _rolle(d, wohin: str, mass: str = "") -> bool:
    x, y = d.haende.cursor()
    unten, daten = wohin == "runter", {"scroll_direction": "down" if wohin == "runter" else "up", "scroll_amount": SCHRITTE[mass]}
    unter = d.haende.lage_bei(x, y)
    if unter.prozess not in ("dirigent", "dirigent.exe", "") and pruefe("scroll", daten, unter, d.k.regeln).art == ERLAUBT:
        _handle(d, "scroll", daten)
        d._zeig_nur(T("sofort.runter" if unten else "sofort.rauf"))
        return True
    return _taste(d, "pagedown" if unten else "pageup", T("sofort.runter" if unten else "sofort.rauf"))  # die Maus steht auf der Figur oder auf einem gesperrten Fenster: dann das vordere


def _ganz(d, wohin: str, _bloss: str = "") -> bool:
    return _taste(d, "ctrl+end" if wohin == "runter" else "ctrl+home", T("sofort.ganz_runter" if wohin == "runter" else "sofort.ganz_rauf"))


def _tab(d, was: str) -> bool:
    vorn = d.haende.lage_vorn()
    if vorn.prozess.lower() not in d.k.regeln.browser or was == "zurueck" and ".pdf" in vorn.titel.lower():  # in einem PDF meint "Seite zurück" das Blatt davor
        return False
    return _taste(d, TASTEN[was], T(f"sofort.tab.{was}"))


def _nebenher(d, taste: str, zeige: str, mal: int = 1) -> bool | None:
    """Er erklärt gerade: Die Medientasten gehen an Windows, nie an ein Fenster, und die Hände braucht dabei niemand. Am Tor (fuehre_aus) wartete der Tastendruck, bis er fertig geredet hat."""
    if not d.redet_nur():
        return None
    d.haende.taste(taste, mal)
    d.protokoll.schreibe("sofort", art="nebenher", taste=taste)
    print(T("kon.fest", satz=zeige), flush=True)
    d._fest_zeile = True
    return True


def _laut(d, wie: str) -> bool:
    return _nebenher(d, "volumeup" if wie == "lauter" else "volumedown", T(f"sofort.{wie}"), LAUTER_MAL) or _taste(d, "volumeup" if wie == "lauter" else "volumedown", T(f"sofort.{wie}"), LAUTER_MAL)


def _ton(d, wie: str) -> bool:
    davor, wann = getattr(d, "_ton_sofort", ("", -1e9))
    if davor == wie and time.monotonic() - wann < TON_NOCHMAL_S:
        d._zeig_nur(T(f"sofort.ton_{wie}"))
        return True
    if not (_nebenher(d, "volumemute", T(f"sofort.ton_{wie}")) or _taste(d, "volumemute", T(f"sofort.ton_{wie}"))):
        return False
    d._ton_sofort = (wie, time.monotonic())
    return True


def _musik(d, was: str) -> bool:
    if was != "naechstes":
        art, programm = _hoert(d)
        spielt = art in ("musik", "titel") or art == "ton" and programm in d.k.regeln.browser
        if not (spielt if was == "pause" else art == "still"):  # die Taste schaltet um: Pause, wenn nichts läuft, spielte los; in einem Anruf träfe sie Spotify
            return False
    return _taste(d, "medianext" if was == "naechstes" else "playpause", T(f"sofort.musik.{was}"))


def _hoert(d) -> tuple[str, str]:
    """Was gerade zu hören ist (ton.Horcher.seit); ("unbekannt", ""), wenn Windows es nicht sagt."""
    horcher = getattr(d.freigabe, "horcher", None)
    if horcher is None:
        return "unbekannt", ""
    with horcher.waehrend():
        time.sleep(HORCHEN_S / 2)
        ab = time.monotonic()
        time.sleep(HORCHEN_S)
        return horcher.seit(ab)


def _fenster(d, platz: str, _bloss: str = "") -> bool:
    vorn = d.haende.lage_vorn()
    f = d.haende.finde_fenster(vorn.titel) if vorn.titel.strip() and vorn.prozess != "dirigent.exe" else None
    if f is None or (f.titel, f.prozess.lower()) != (vorn.titel, vorn.prozess.lower()):
        return False
    _handle(d, "fenster", {"titel": f.titel, "platz": platz}, kasten=False)
    d._zeig_nur(T("sofort.gross" if platz == "maximiert" else "sofort.klein"))
    return True


def _zu(d, name: str) -> bool:
    namen = d.werkzeuge._namen_von(name)
    alle = [f for f in d.haende.fenster() if _ist(f, namen)]
    offen = [f for f in alle if not gesperrt(f.prozess, f.titel, d.k.regeln)]
    if alle and not offen:  # sonst holte ein neuer Start genau das gesperrte nach vorn
        d._zeig_nur(T("fenster_gesperrt"))
        return True
    for f in offen:  # das vorderste zuerst
        if f.titel.strip() and d.haende.finde_fenster(f.titel) is not None and _dasselbe(d.haende.finde_fenster(f.titel), f):
            _handle(d, "fenster", {"titel": f.titel, "platz": "vorn"}, kasten=False)
            d._zeig_nur(T("sofort.vorn", name=programmname(name)))
            return True
    if offen or (ziel := d.apps.finde(name)) is None or ziel[0] != "app":
        return False
    from .weiche import Befehl
    return d._fest(Befehl("oeffnen", name, (name,)))


def _dasselbe(a, b) -> bool:
    return getattr(a, "hwnd", None) == getattr(b, "hwnd", None) and (a.titel, a.prozess) == (b.titel, b.prozess)


def _ist(f, namen: set[str]) -> bool:
    """Am Programm erkannt, nie am Inhalt: "WordPress - Google Chrome" ist nicht Word."""
    stamm = f.prozess.lower().removesuffix(".exe").split(".")[0]  # "WhatsApp.Root.exe"
    ende = re.sub(r"[^\w ]", "", re.split(r"\s[-\u2013\u2014]\s", f.titel.lower())[-1]).strip()  # Edge schreibt ein unsichtbares Zeichen in seinen Namen
    return f.titel != "Program Manager" and any(w in (stamm, stamm.removeprefix("ms"), ende) for w in namen)
