"""Welches Programm macht gerade Ton? Für das Ja ohne Sprechtaste ("Morph, mach es trotzdem"): Es gilt nur, wenn am PC nichts läuft, was reden könnte.

Windows führt je Programm eine Audiositzung mit Pegel (IAudioSessionManager2, IAudioMeterInformation). Musikprogramme stören nicht, ein Browser nur dann nicht, wenn all seine
Fenster klar eine Musikseite zeigen. Wie eine Seite heisst, bestimmt sie aber selbst, und klingen kann auch ein Tab dahinter. Darum fragt er Windows nach der Adresse und den
Tabs (windows_seite). Sagt Windows das nicht, heisst es "titel": Dann genügt es für Karten, mit denen nichts nach aussen geht; für die übrigen braucht es die Taste.

Der eigene Ton zählt hier nicht, dafür gelten die Regeln zur eigenen Stimme (ohr.py). Lässt sich etwas nicht feststellen, heisst es "unbekannt", und dann braucht es die Taste.
Was ein Fernseher, ein Handy oder jemand im Zimmer sagt, sieht Windows nicht.

Kommt der Ton aus demselben Headset, in dem das Mikrofon steckt, hört ihn nur der Nutzer: Dann stört auch ein Video oder ein Anruf nicht. Am Namen lässt sich das nicht sicher
erkennen, Windows nennt beide verschieden und kürzt ("Mikrofon (Contoso PRO 7 Wirele"). Darum zählt, was Windows über das Gerät selbst weiss: Beide tragen dieselbe Gerätekennung (ContainerId), und es ist
ein Kopfhörer oder Headset (dasselbe Headset). Eine Freisprechanlage, ein Monitor mit Mikrofon oder ein Laptop hat auch eine gemeinsame Kennung, spielt aber ins Zimmer: Das zählt nie. Fehlt eine Angabe,
heisst es "unbekannt" und gilt wie kein Headset. Gefragt wird je Ausgabegerät, denn ein Programm kann auch über den anderen Lautsprecher spielen. Der Teil mit dem Headset lief NOCH NIE UNTER WINDOWS;
was er dort findet, sagt "Prüf dich".
"""
from __future__ import annotations

import functools
import re
import threading
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

from .pfoertner import ADRESSFELD, glatt

# Woran man einem Gerät ansieht, dass man es auf den Ohren hat: an der Bauart, die der Treiber meldet (EndpointFormFactor: 3 Kopfhörer, 5 Headset), sonst an seinem ganzen Namen
KOPFHOERER, BAUART = re.compile(r"head\s?-?(?:set|phone)|kopfhörer|ohrhörer|ear\s?-?(?:bud|phone|pod)|airpod|\bbuds\b", re.I), frozenset({3, 5})
_INS_ZIMMER = re.compile(r"speaker\s?phone|\bspeak\b|freisprechanlage|konferenz|conference", re.I)  # nennt sich manchmal trotzdem "Headset Earphone (Jabra SPEAK 510 USB)"
# Die Kennung des PCs selbst: Eingebautes Mikrofon und eingebaute Lautsprecher tragen beide diese, und ein Gerät ohne Kennung nur Nullen
_KEIN_GERAET = re.compile(r"^\{?0{8}-0{4}-0{4}-(?:0{4}-0{12}|f{4}-f{12})\}?$", re.I)
GERAET_S = 5.0  # so oft fragt er Windows neu, über welches Mikrofon er hört und was das für Geräte sind


@dataclass(frozen=True)
class Geraet:
    """Ein Ein- oder Ausgabegerät, wie Windows es nennt. kennung: die ContainerId, bei allen Teilen eines Geräts gleich; bauart: EndpointFormFactor, None: Windows sagt es nicht."""
    name: str = ""
    kennung: str = ""
    bauart: int | None = None


def dasselbe_headset(mikrofon: Geraet | None, ausgabe: Geraet | None) -> bool | None:
    """Steckt das Mikrofon im selben Headset, aus dem der Ton kommt? True nur, wenn beides feststeht: dasselbe Gerät, und man trägt es auf den Ohren. None: Das sagt Windows nicht."""
    if mikrofon is None or ausgabe is None or not mikrofon.kennung or not ausgabe.kennung:
        return None
    if mikrofon.kennung.lower() != ausgabe.kennung.lower() or _KEIN_GERAET.match(mikrofon.kennung) or _INS_ZIMMER.search(ausgabe.name):
        return False
    return ausgabe.bauart in BAUART or bool(KOPFHOERER.search(ausgabe.name))  # nur was die Ausgabe von sich sagt: "Headset" heisst über Bluetooth auch das Mikrofon eines Lautsprechers


def finde_mikrofon(name: str, geraete: list[Geraet], standard: Geraet | None = None) -> Geraet | None:
    """Welches Gerät von Windows meint der Name, unter dem die Aufnahme läuft? Er ist oft nach 31 Zeichen abgeschnitten. Passt keines oder passen mehrere, None: nie raten."""
    kurz = glatt(name)
    if not kurz or kurz == "?":
        return None
    if re.match(r"(?:microsoft )?sound ?mapper|primärer sound|primary sound", kurz):  # "Microsoft Soundmapper - Input": das übliche Mikrofon
        return standard
    passt = [g for g in geraete if glatt(g.name) == kurz] or [g for g in geraete if len(name) >= 30 and glatt(g.name).startswith(kurz)]
    return passt[0] if len(passt) == 1 else None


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
        self.im_headset: dict[int, float] = {}  # dasselbe für Ton, den nur der Nutzer hört, weil er aus dem Headset mit dem Mikrofon kommt


class Horcher:
    """Hört mit, welche Programme Ton machen: solange eine Karte wartet, oder die ganze Zeit (dauernd), wenn auch Aufträge mit seinem Namen wie mit der Taste zählen."""
    DAUERND_S, NOCHMAL_S = 0.25, 5.0  # so oft sieht er dann nach; und so lange wartet er nach einem Fehler von Windows
    seite = None  # vom Hauptprogramm: (Fenster) -> Seite (unter Windows: windows_seite)
    fehler = ""  # der letzte Fehler von Windows, fürs Protokoll

    def __init__(self, sitzungen, name_von, fenster, eigene=lambda: (), browser=(), uhr=time.monotonic):
        """sitzungen(): ein Kontext, der eine Funktion () -> [(Prozessnummer, Pegel)] gibt (unter Windows: windows_sitzungen). name_von(pid): "chrome.exe" oder "".
        fenster(): die offenen Fenster (prozess, titel). eigene(): die eigenen Prozessnummern."""
        self.sitzungen, self.name_von, self.fenster, self.eigene, self.browser, self.uhr = sitzungen, name_von, fenster, eigene, frozenset(browser), uhr
        self._stand, self._dauernd = _Stand(), None

    def dauernd(self, an: bool, wach=lambda: True) -> None:
        """Die ganze Zeit mithören, solange wach() es will (das Mikrofon ist offen). Sonst wüsste er erst nach dem Satz, was während des Satzes klang."""
        if an is (self._dauernd is not None):
            return
        if not an:
            self._dauernd.set()
            self._dauernd = None
            return
        ende = self._dauernd = threading.Event()

        def lauf():
            while not ende.is_set():
                self._stand = stand = _Stand()
                self._lauf(ende, stand, self.DAUERND_S, wach)
                ende.wait(self.NOCHMAL_S)  # Windows fing die Audioausgabe neu an, oder es gibt sie nicht: gleich nochmals versuchen, bis dahin heisst es "unbekannt"
        threading.Thread(target=lauf, daemon=True).start()

    @contextmanager
    def waehrend(self):
        """Solange die Karte steht: in einem eigenen Faden, denn COM-Zeiger gelten nur dort, wo sie entstanden."""
        if self._dauernd is not None:
            yield self
            return
        ende, stand = threading.Event(), _Stand()
        self._stand, self.fehler = stand, ""
        threading.Thread(target=self._lauf, args=(ende, stand), daemon=True).start()
        try:
            yield self
        finally:
            ende.set()

    def _lauf(self, ende: threading.Event, stand: _Stand, takt: float = TAKT_S, wach=lambda: True) -> None:
        try:
            with self.sitzungen() as lies:
                while not ende.is_set():
                    if not wach():  # Mikrofon aus: Dann muss er auch nicht wissen, was klingt
                        ende.wait(takt)
                        continue
                    try:
                        werte, jetzt = lies(), self.uhr()
                    except Exception as f:  # ein Gerät ging weg, ein Programm endete eben: Dieser Durchgang zählt nicht. Bleibt es dabei, macht die Lücke daraus "unbekannt"
                        self.fehler = repr(f)[:200]
                        traceback.clear_frames(f.__traceback__)  # darin stecken Zeiger: weg, solange COM in diesem Faden noch gilt
                    else:
                        with stand.sperre:
                            stand.proben = [*stand.proben[-600:], jetzt]
                            for pid, pegel, *headset in werte:  # ein drittes Feld sagt, ob der Ton aus dem Headset mit dem Mikrofon kommt
                                if pegel >= LAUT:
                                    (stand.im_headset if headset and headset[0] is True else stand.laut)[pid] = jetzt
                    ende.wait(takt)
        except Exception as f:  # ohne Proben gilt es als unbekannt, dann braucht es die Taste
            self.fehler = repr(f)[:200]
            with stand.sperre:
                stand.proben = []

    def _gehoert(self, wann: float) -> tuple[dict, dict] | None:
        """(was ins Zimmer klang, was nur im Headset klang) seit `wann`, je Programm wann zuletzt; None: Er hörte nicht die ganze Zeit mit."""
        stand = self._stand
        with stand.sperre:
            proben, laut, drin = [p for p in stand.proben if p >= wann - LUECKE_S], dict(stand.laut), dict(stand.im_headset)
        jetzt = self.uhr()
        if not proben or proben[0] > wann or jetzt - proben[-1] > LUECKE_S or any(b - a > LUECKE_S for a, b in zip(proben, proben[1:])):
            return None
        return tuple({p: t for p, t in d.items() if t >= wann - LUECKE_S} for d in (laut, drin))

    def nur_im_headset(self, wann: float) -> bool:
        """Klang seine eigene Stimme seit `wann` sicher nur im Headset mit dem Mikrofon? Dann kann, was das Mikrofon hörte, nicht von ihm sein."""
        if (gehoert := self._gehoert(wann)) is None:
            return False
        (laut, drin), eigene = gehoert, set(self.eigene())
        return bool(eigene & set(drin)) and not eigene & set(laut)

    def seit(self, wann: float) -> tuple[str, str]:
        """Was war seit `wann` (Beginn seines Satzes) zu hören, gleich woraus? ("still", ""), ("musik", Programm), ("titel", Programm: Musik, aber nur dem
        Titel nach), ("ton", Programm) oder ("unbekannt", "")."""
        gehoert = self._gehoert(wann)
        return ("unbekannt", "") if gehoert is None else self._was({**gehoert[1], **gehoert[0]})

    def im_zimmer(self, wann: float) -> tuple[str, str]:
        """Dasselbe, aber nur, was das Mikrofon gehört haben kann: Was nur im Headset mit diesem Mikrofon klang, zählt nicht."""
        gehoert = self._gehoert(wann)
        return ("unbekannt", "") if gehoert is None else self._was(gehoert[0])

    def _was(self, laut: dict) -> tuple[str, str]:
        art, wer, eigene = "still", "", set(self.eigene())
        for pid in laut:
            if pid in eigene or pid == 0:  # 0: die Klänge von Windows selbst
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

    class Angaben(IUnknown):  # IPropertyStore
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [*leer(2), COMMETHOD([], HRESULT, "GetValue", (["in"], C.c_void_p, "was"), (["in"], C.c_void_p, "wert"))]

    class Geraet(IUnknown):  # IMMDevice
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID), "iid"), (["in"], DWORD, "ctx"), (["in"], C.c_void_p, "p"), (["out"], POINTER(POINTER(IUnknown)), "s")),
                     COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD, "zugriff"), (["out"], POINTER(POINTER(Angaben)), "a")), COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(C.c_void_p), "id"))]

    class Geraete(IUnknown):  # IMMDeviceCollection
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "n")), COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "i"), (["out"], POINTER(POINTER(Geraet)), "g"))]

    class Sammler(IUnknown):  # IMMDeviceEnumerator
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int, "richtung"), (["in"], DWORD, "stand"), (["out"], POINTER(POINTER(Geraete)), "g")),
                     COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int, "richtung"), (["in"], c_int, "rolle"), (["out"], POINTER(POINTER(Geraet)), "g"))]
    return Sammler, Verwalter, Regler, Pegel


# Was Windows über ein Gerät weiss: PKEY_Device_FriendlyName, PKEY_Device_ContainerId, PKEY_AudioEndpoint_FormFactor
_NAME, _KENNUNG, _BAUART = ("a45c254e-df1c-4efd-8020-67d146a850e0", 14), ("8c7ed206-3f8a-4827-b3ab-ae9e1faefc6c", 2), ("1da5d803-d492-4edd-8c23-e0c0ffee7f0e", 0)


def _angabe(angaben, schluessel: tuple[str, int]):
    """Eine Angabe aus dem IPropertyStore: Text, Zahl oder Kennung; None, wenn Windows sie nicht hat."""
    import ctypes as C
    was = (C.c_ubyte * 20).from_buffer_copy(uuid.UUID(schluessel[0]).bytes_le + schluessel[1].to_bytes(4, "little"))  # PROPERTYKEY
    wert = (C.c_ubyte * 24)()  # PROPVARIANT: Art in den ersten zwei Bytes, der Wert ab dem achten
    angaben.GetValue(C.byref(was), C.byref(wert))
    try:
        art, zeiger = int.from_bytes(bytes(wert[:2]), "little"), int.from_bytes(bytes(wert[8:16]), "little")
        if art == 31 and zeiger:  # VT_LPWSTR
            return C.wstring_at(zeiger)
        if art == 72 and zeiger:  # VT_CLSID
            return str(uuid.UUID(bytes_le=C.string_at(zeiger, 16)))
        return zeiger & 0xFFFFFFFF if art == 19 else None  # VT_UI4
    finally:
        C.windll.ole32.PropVariantClear(C.byref(wert))


def _beschreibe(geraet) -> Geraet:
    angaben = geraet.OpenPropertyStore(0)  # nur lesen
    return Geraet(str(_angabe(angaben, _NAME) or ""), str(_angabe(angaben, _KENNUNG) or ""), _angabe(angaben, _BAUART))


def _id(geraet) -> str:
    import ctypes as C
    zeiger = geraet.GetId()
    try:
        return C.wstring_at(zeiger)
    finally:
        C.windll.ole32.CoTaskMemFree(C.c_void_p(zeiger))


def _mikrofon(sammler, name: str) -> Geraet | None:
    """Das Gerät hinter dem Namen, unter dem die Aufnahme läuft (EnumAudioEndpoints 1: Aufnahme)."""
    geraete = sammler.EnumAudioEndpoints(1, 1)
    return finde_mikrofon(name, [_beschreibe(geraete.Item(i)) for i in range(geraete.GetCount())], _beschreibe(sammler.GetDefaultAudioEndpoint(1, 0)))


@contextmanager
def _sammler():
    import comtypes
    from comtypes import GUID
    sammler = None
    comtypes.CoInitialize()
    try:
        sammler = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), interface=_schnittstellen()[0], clsctx=comtypes.CLSCTX_ALL)
        yield [sammler]
    except BaseException as fehler:
        traceback.clear_frames(fehler.__traceback__)  # auch darin stecken noch Zeiger
        raise
    finally:
        sammler = None  # alle Zeiger weg, bevor COM in diesem Faden endet: Danach losgelassen, stürzt Windows ab
        comtypes.CoUninitialize()


def windows_headset(name: str) -> tuple[bool | None, Geraet | None, Geraet | None]:
    """Für "Prüf dich": (dasselbe Headset?, das Mikrofon, die übliche Ausgabe), so wie Windows sie nennt. name: unter dem die Aufnahme läuft."""
    with _sammler() as halter:
        mikrofon, ausgabe = _mikrofon(halter[0], name), _beschreibe(halter[0].GetDefaultAudioEndpoint(0, 0))
        halter.clear()
    return dasselbe_headset(mikrofon, ausgabe), mikrofon, ausgabe


class _Headset:
    """Welche Ausgabegeräte das Headset sind, in dem das Mikrofon steckt. Fragt Windows je Gerät nur einmal und nach dem Mikrofon alle paar Sekunden."""

    def __init__(self, name):
        self.name, self.um, self.mikrofon, self.geraete, self.zuletzt = name, -1e9, None, {}, None

    def ist(self, sammler, geraet) -> bool:
        try:
            jetzt, name = time.monotonic(), self.name()
            if jetzt - self.um > GERAET_S or name != self.zuletzt:
                self.um, self.zuletzt, self.geraete = jetzt, name, {}
                self.mikrofon = _mikrofon(sammler, name)
            if (nr := _id(geraet)) not in self.geraete:
                self.geraete[nr] = dasselbe_headset(self.mikrofon, _beschreibe(geraet)) is True
            return self.geraete[nr]
        except Exception as fehler:  # dann gilt sein Ton, als käme er aus einem Lautsprecher
            traceback.clear_frames(fehler.__traceback__)
            self.um, self.mikrofon = time.monotonic(), None
            return False


@contextmanager
def windows_sitzungen(mikrofon=None):
    """Gibt eine Funktion, die alle Audiositzungen aller Ausgabegeräte mit Prozessnummer und Pegel nennt. mikrofon: () -> der Name, unter dem die Aufnahme läuft; dann steht dazu, ob der Ton nur im
    Headset mit genau diesem Mikrofon klingt."""
    import ctypes as C

    import comtypes
    _, Verwalter, Regler, Pegel = _schnittstellen()
    headset = _Headset(mikrofon) if mikrofon is not None else None
    with _sammler() as halter:
        def lies() -> list[tuple]:
            aus, geraete = [], halter[0].EnumAudioEndpoints(0, 1)  # Ausgabe, und nur was angeschlossen ist
            for i in range(geraete.GetCount()):
                geraet = geraete.Item(i)
                liste, hier = geraet.Activate(C.byref(Verwalter._iid_), comtypes.CLSCTX_ALL, None).QueryInterface(Verwalter).GetSessionEnumerator(), []
                for j in range(liste.GetCount()):
                    s = liste.GetSession(j)
                    pegel = s.QueryInterface(Pegel).GetPeakValue()
                    if pegel >= LAUT:
                        hier.append((int(s.QueryInterface(Regler).GetProcessId()), float(pegel)))
                aus += hier if headset is None or not hier else [(*x, headset.ist(halter[0], geraet)) for x in hier]
            return aus
        try:
            yield lies
        finally:
            halter.clear()
