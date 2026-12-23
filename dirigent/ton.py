"""Welches Programm macht gerade Ton? Für das Ja ohne Sprechtaste ("Morph, mach es trotzdem"): Es gilt nur, wenn am PC nichts läuft, was reden könnte.

Windows führt je Programm eine Audiositzung mit Pegel (IAudioSessionManager2, IAudioMeterInformation). Musikprogramme stören nicht, ein Browser nur dann nicht, wenn all seine
Fenster klar eine Musikseite zeigen. Wie eine Seite heisst, bestimmt sie aber selbst, und klingen kann auch ein Tab dahinter. Darum fragt er Windows nach der Adresse und den
Tabs (windows_seite). Sagt Windows das nicht, heisst es "titel": Dann genügt es für Karten, mit denen nichts nach aussen geht; für die übrigen braucht es die Taste.

Der eigene Ton zählt hier nicht, dafür gelten die Regeln zur eigenen Stimme (ohr.py). Lässt sich etwas nicht feststellen, heisst es "unbekannt", und dann braucht es die Taste.
Was ein Fernseher, ein Handy oder jemand im Zimmer sagt, sieht Windows nicht. NOCH NIE UNTER WINDOWS GELAUFEN.
"""
from __future__ import annotations

import functools
import re
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass

from .pfoertner import ADRESSFELD, glatt

LAUT = 0.0005  # Pegel (0 bis 1), ab dem etwas zu hören ist
TAKT_S, LUECKE_S = 0.12, 0.6  # so oft sieht er nach; war eine Lücke länger, weiss er es nicht
MUSIKPROGRAMME = frozenset({"spotify.exe", "applemusic.exe", "itunes.exe", "wmplayer.exe", "microsoft.media.player.exe", "music.ui.exe", "foobar2000.exe", "winamp.exe", "musicbee.exe", "aimp.exe",
                            "tidal.exe", "deezer.exe", "amazon music.exe", "cider.exe", "plexamp.exe", "mediamonkey.exe", "sonos.exe"})
# So heisst die Seite selbst, am Schluss des Titels: "Titel | Spotify", nie "Spotify erklärt - YouTube"
MUSIKSEITEN = frozenset({"youtube music", "spotify", "soundcloud", "apple music", "apple\u00a0music", "deezer", "tidal", "amazon music", "bandcamp"})
MUSIKADRESSEN = ("open.spotify.com", "music.youtube.com", "soundcloud.com", "music.apple.com", "deezer.com", "listen.tidal.com", "tidal.com", "music.amazon.com", "music.amazon.de", "music.amazon.co.uk", "bandcamp.com")
# So kennzeichnen Chrome, Edge, Brave und Firefox einen Tab, der Ton macht ("Lied - Spotify - Audio playing"); ob der deutsche Wortlaut stimmt, zeigt erst Windows
_KLINGT = re.compile(r"\baudio\s?(?:playing|wiedergabe|wird (?:wiedergegeben|abgespielt))|\bplaying audio|\bwiedergabe\b|\bgibt (?:ton|audio)\b|\bton wird\b")
_BROWSERNAME = re.compile(r"^(?:google chrome|brave|(?:persönlich|personal|arbeit|work|profil \d+) ?|microsoft.?edge|mozilla firefox|opera|vivaldi|arc)$")


def ist_musikseite(titel: str) -> bool:
    teile = [t for t in re.split(r"\s[-\u2013\u2014|\u00b7\u2022]\s", glatt(titel)) if not _BROWSERNAME.match(t)]
    return bool(teile) and teile[-1] in MUSIKSEITEN


@dataclass(frozen=True)
class Seite:
    """Was Windows über ein Browserfenster sagt. adresse: der Rechner in der Adresszeile, "" heisst unbekannt; tab: der Name des Tabs vorn; andere: die Namen der übrigen."""
    adresse: str = ""
    tab: str = ""
    andere: tuple[str, ...] = ()


def klingt_nach_musik(s: Seite) -> str:
    """"musik": Die Adresse ist eine Musikseite, und kein anderer Tab kann es sein. "ton": Es ist sicher etwas anderes. "titel": nicht sicher."""
    if not s.adresse:
        return "titel"
    if not any(s.adresse == a or s.adresse.endswith("." + a) for a in MUSIKADRESSEN) or any(_KLINGT.search(glatt(t)) for t in s.andere):
        return "ton"
    return "musik" if not s.andere or _KLINGT.search(glatt(s.tab)) else "titel"


class _Stand:
    """Was während einer Karte zu hören war. Je Karte ein eigener: Der Faden der letzten liest vielleicht noch, wenn die nächste schon steht."""

    def __init__(self):
        self.sperre = threading.Lock()
        self.proben: list[float] = []
        self.laut: dict[int, float] = {}  # Prozessnummer -> wann zuletzt zu hören


class Horcher:
    """Hört mit, welche Programme Ton machen, solange eine Karte wartet."""
    seite = None  # vom Hauptprogramm: (Fenster) -> Seite (unter Windows: windows_seite)
    fehler = ""  # der letzte Fehler von Windows, fürs Protokoll

    def __init__(self, sitzungen, name_von, fenster, eigene=lambda: (), browser=(), uhr=time.monotonic):
        """sitzungen(): ein Kontext, der eine Funktion () -> [(Prozessnummer, Pegel)] gibt (unter Windows: windows_sitzungen). name_von(pid): "chrome.exe" oder "".
        fenster(): die offenen Fenster (prozess, titel). eigene(): die eigenen Prozessnummern."""
        self.sitzungen, self.name_von, self.fenster, self.eigene, self.browser, self.uhr = sitzungen, name_von, fenster, eigene, frozenset(browser), uhr
        self._stand = _Stand()

    @contextmanager
    def waehrend(self):
        """Solange die Karte steht: in einem eigenen Faden, denn COM-Zeiger gelten nur dort, wo sie entstanden."""
        ende, stand = threading.Event(), _Stand()
        self._stand, self.fehler = stand, ""
        threading.Thread(target=self._lauf, args=(ende, stand), daemon=True).start()
        try:
            yield self
        finally:
            ende.set()

    def _lauf(self, ende: threading.Event, stand: _Stand) -> None:
        try:
            with self.sitzungen() as lies:
                while not ende.is_set():
                    try:
                        werte, jetzt = lies(), self.uhr()
                    except Exception as f:  # ein Gerät ging weg, ein Programm endete eben: Dieser Durchgang zählt nicht. Bleibt es dabei, macht die Lücke daraus "unbekannt"
                        self.fehler = repr(f)[:200]
                        traceback.clear_frames(f.__traceback__)  # darin stecken Zeiger: weg, solange COM in diesem Faden noch gilt
                    else:
                        with stand.sperre:
                            stand.proben = [*stand.proben[-600:], jetzt]
                            stand.laut.update({pid: jetzt for pid, pegel in werte if pegel >= LAUT})
                    ende.wait(TAKT_S)
        except Exception as f:  # ohne Proben gilt es als unbekannt, dann braucht es die Taste
            self.fehler = repr(f)[:200]
            with stand.sperre:
                stand.proben = []

    def seit(self, wann: float) -> tuple[str, str]:
        """Was war seit `wann` (Beginn seines Satzes) zu hören? ("still", ""), ("musik", Programm), ("titel", Programm: Musik, aber nur dem
        Titel nach), ("ton", Programm) oder ("unbekannt", "")."""
        with self._stand.sperre:
            proben, laut = [p for p in self._stand.proben if p >= wann - LUECKE_S], dict(self._stand.laut)
        jetzt = self.uhr()
        if not proben or proben[0] > wann or jetzt - proben[-1] > LUECKE_S or any(b - a > LUECKE_S for a, b in zip(proben, proben[1:])):
            return "unbekannt", ""
        art, wer, eigene = "still", "", set(self.eigene())
        for pid, zuletzt in laut.items():
            if zuletzt < wann - LUECKE_S or pid in eigene or pid == 0:  # 0: die Klänge von Windows selbst
                continue
            try:
                name = (self.name_von(pid) or "").lower()
            except Exception:
                name = ""
            if not name:
                return "unbekannt", ""
            if (was := self._musik(name)) == "ton":
                return "ton", name
            if art != "titel":
                art, wer = was, name
        return art, wer

    def _musik(self, name: str) -> str:
        """"musik", "titel" (nur dem Titel nach) oder "ton"."""
        if name in MUSIKPROGRAMME:
            return "musik"
        if name not in self.browser:
            return "ton"
        try:
            offen = [f for f in self.fenster() if f.prozess.lower() == name and f.titel.strip()]
        except Exception:
            return "ton"
        if not offen or not all(ist_musikseite(f.titel) for f in offen):  # Ein zweites Fenster könnte das Video sein
            return "ton"
        try:
            arten = {klingt_nach_musik(self.seite(f)) for f in offen} if self.seite is not None else {"titel"}
        except Exception as f:
            self.fehler, arten = repr(f)[:200], {"titel"}
        return next(a for a in ("ton", "titel", "musik") if a in arten)


def windows_seite(fenster, sekunden: float = 0.5) -> Seite:
    """Adresszeile und Tabs dieses Browserfensters, aus der Leiste oben und nie aus der Seite selbst: Was dort steht, bestimmt nicht die Seite. Reicht die Zeit nicht, bleibt es unbekannt."""
    from .uia import _auto, _typ
    auto, ende, adresse, tab, andere = _auto(), time.monotonic() + sekunden, "", "", []
    reihe = [auto.ControlFromHandle(fenster.hwnd)]
    while reihe:
        if time.monotonic() > ende:
            return Seite()
        c = reihe.pop(0)
        typ, name = _typ(c), c.Name or ""
        if typ == "document":  # ab hier spricht die Webseite
            continue
        if typ == "tabitem":
            if c.GetSelectionItemPattern().IsSelected:
                tab = name
            else:
                andere.append(name)
            continue
        if typ in ("edit", "combobox") and ADRESSFELD.search(glatt(name)):
            m = re.match(r"(?:https?://)?([\w.-]+)(?:[:/?#]|$)", str(c.GetValuePattern().Value or "").strip().lower())
            adresse = m[1].removeprefix("www.").rstrip(".") if m else ""
            continue
        reihe += c.GetChildren()
    return Seite(adresse, tab, tuple(andere)) if tab else Seite()  # ohne Tabs (eine Webseite als eigenes Programm, eine andere Fassung des Browsers) ist nichts sicher


@functools.cache
def _schnittstellen():
    """Was Windows dafür anbietet, in der Reihenfolge seiner Methoden."""
    import ctypes as C
    from ctypes import POINTER, c_float, c_int, c_uint
    from ctypes.wintypes import DWORD, LPWSTR

    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    def leer(n: int, ab: int = 0) -> list:  # Methoden, die hier niemand ruft: Es zählt nur ihr Platz in der Reihe
        return [COMMETHOD([], HRESULT, f"_leer{ab + i}") for i in range(n)]

    class Regler(IUnknown):  # IAudioSessionControl2
        _iid_ = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
        _methods_ = [COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int), "stand")), *leer(8),
                     COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(LPWSTR), "id")), COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(LPWSTR), "id")),
                     COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD), "pid"))]

    class Pegel(IUnknown):  # IAudioMeterInformation
        _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
        _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float), "pegel"))]

    class Liste(IUnknown):  # IAudioSessionEnumerator
        _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
        _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int), "n")), COMMETHOD([], HRESULT, "GetSession", (["in"], c_int, "i"), (["out"], POINTER(POINTER(IUnknown)), "s"))]

    class Verwalter(IUnknown):  # IAudioSessionManager2
        _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
        _methods_ = [*leer(2), COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(Liste)), "l"))]

    class Geraet(IUnknown):  # IMMDevice
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], DWORD, "ctx"), (["in"], C.c_void_p, "p"), (["out"], POINTER(POINTER(IUnknown)), "s"))]

    class Geraete(IUnknown):  # IMMDeviceCollection
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "n")), COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "i"), (["out"], POINTER(POINTER(Geraet)), "g"))]

    class Sammler(IUnknown):  # IMMDeviceEnumerator
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "richtung"), (["in"], DWORD, "stand"), (["out"], POINTER(POINTER(Geraete)), "g"))]
    return Sammler, Verwalter, Regler, Pegel


@contextmanager
def windows_sitzungen():
    """Gibt eine Funktion, die alle Audiositzungen aller Ausgabegeräte mit Prozessnummer und Pegel nennt."""
    import ctypes as C

    import comtypes
    from comtypes import GUID
    Sammler, Verwalter, Regler, Pegel = _schnittstellen()
    sammler = None
    comtypes.CoInitialize()
    try:
        sammler = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=Sammler, clsctx=comtypes.CLSCTX_ALL)

        def lies() -> list[tuple[int, float]]:
            aus, geraete = [], sammler.EnumAudioEndpoints(0, 1)  # Ausgabe, und nur was angeschlossen ist
            for i in range(geraete.GetCount()):
                liste = geraete.Item(i).Activate(C.byref(Verwalter._iid_), comtypes.CLSCTX_ALL, None).QueryInterface(Verwalter).GetSessionEnumerator()
                for j in range(liste.GetCount()):
                    s = liste.GetSession(j)
                    pegel = s.QueryInterface(Pegel).GetPeakValue()
                    if pegel >= LAUT:
                        aus.append((int(s.QueryInterface(Regler).GetProcessId()), float(pegel)))
            return aus
        yield lies
    except BaseException as fehler:
        traceback.clear_frames(fehler.__traceback__)  # auch darin stecken noch Zeiger
        raise
    finally:
        sammler = None  # alle Zeiger weg, bevor COM in diesem Faden endet: Danach losgelassen, stürzt Windows ab
        comtypes.CoUninitialize()
