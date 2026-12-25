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

Nicht hineinreden: Horcher.laeuft sagt, ob gerade ein Video, ein Anruf oder ein Spiel zu hören ist. Dafür zählt nicht
ein Klang, sondern wie lange: Ein "Ping" ist nach zwei Sekunden vorbei, ein Video nicht. Muss er trotzdem reden, macht Leiser die anderen Programme so lange leiser.
"""
from __future__ import annotations

import functools
import json
import re
import threading
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, replace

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
LAEUFT_AB_S, STILLE_S = 2.0, 3.0  # so lange muss ein Programm zu hören sein, bis es kein blosser Klang mehr ist; war es dazwischen so lange still, beginnt das Zählen neu
NACHLAUF_S, ANRUF_S = 5.0, 30.0  # so lange läuft es noch, wenn es verstummt: Im Video ist eine Pause, im Anruf überlegt jemand
ZUHOERER = frozenset({"msedgewebview2.exe", "ms-teams_modulehost.exe"})  # öffnen das Mikrofon für ein anderes Programm, auch für einen Anruf. Für welches, sieht man ihnen nicht an
ANRUFE = frozenset({"discord.exe", "ms-teams.exe", "teams.exe", "msteams.exe", "zoom.exe", "webex.exe", "ciscocollabhost.exe", "skype.exe", "whatsapp.exe", "whatsapp.root.exe", "signal.exe", "telegram.exe", "slack.exe",
                    "phoneexperiencehost.exe"})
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


# So nennen sich Programme und Seiten für Besprechungen selbst, am Schluss des Titels: "Chat | Microsoft Teams", nie "Die besten Teams der Liga" oder "Kamera mit 10-fach Zoom"
_BESPRECHUNG = re.compile(r"^(?:(?:microsoft )?teams|zoom|(?:cisco )?webex)(?:[ -](?:meetings?|webinar|workplace))?$|^google meet$")


def besprechung(prozess: str, titel: str) -> str:
    """"raum": Dieses Fenster ist eine Besprechung (Google Meet nennt nur dort zuerst sich und dann den Raum). "offen": ein Programm oder eine Seite dafür, vielleicht ohne Besprechung. "": nichts davon."""
    teile = [t for t in re.split(r"\s[-\u2013\u2014|\u00b7\u2022]\s", glatt(titel)) if not _BROWSERNAME.match(t)]
    if len(teile) > 1 and teile[0] == "meet":
        return "raum"
    return "offen" if re.match(r"(?:ms-?)?teams|zoom|webex|ciscocollab", prozess.lower()) or teile and _BESPRECHUNG.match(teile[-1]) else ""


@dataclass(frozen=True)
class Seite:
    """Was Windows über ein Browserfenster sagt. adresse: der Rechner in der Adresszeile, "" heisst unbekannt; tab: der Name des Tabs vorn; andere: die Namen der übrigen; weg: was hinter dem Rechner steht, ohne Zusätze."""
    adresse: str = ""
    tab: str = ""
    andere: tuple[str, ...] = ()
    weg: str = ""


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
        self.dauer: dict[int, tuple[float, float]] = {}  # Prozessnummer -> (wie lange schon zu hören, wann zuletzt): nur für laeuft()

    def zaehle(self, laut: set[int], eigene: set[int], jetzt: float, davor: float | None) -> None:
        """Wie lange klingt jedes Programm schon? Was erst beginnt, während er selbst spricht, zählt noch nicht: Manche Mischpulte (Voicemeeter, Sonar) geben auch seine eigene Stimme wieder."""
        schritt, spricht = min(jetzt - davor, LUECKE_S) if davor is not None else 0.0, bool(laut & eigene)
        for pid in laut - eigene - {0}:  # 0: die Klänge von Windows selbst
            schon, zuletzt = self.dauer.get(pid, (0.0, -1e9))
            if schon < LAEUFT_AB_S:
                if spricht:
                    continue
                schon = 0.0 if jetzt - zuletzt > STILLE_S else schon + schritt
            self.dauer[pid] = (schon, jetzt)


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
                        eigene = set(self.eigene())
                        with stand.sperre:
                            stand.zaehle({pid for pid, pegel, *_ in werte if pegel >= LAUT}, eigene, jetzt, stand.proben[-1] if stand.proben else None)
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

    def laeuft(self) -> tuple[str, str]:
        """Läuft am PC etwas, in das er nicht hineinreden soll? ("laeuft", Programm), auch in einer kurzen Pause davon; ("vielleicht", Programm): erst seit einem Augenblick zu hören, das kann auch ein Klang
        sein; sonst ("", ""), auch wenn er es nicht weiss. Dann redet er wie immer."""
        with self._stand.sperre:
            dauer = dict(self._stand.dauer)
        jetzt, vielleicht = self.uhr(), ("", "")
        for pid, (schon, zuletzt) in sorted(dauer.items(), key=lambda x: -x[1][1]):
            if jetzt - zuletzt > ANRUF_S:
                break
            name = self._name(pid)
            if name not in ANRUFE and self._musik(name) == "musik":  # In ein Lied darf er reden: Wer immer Musik hört, hörte ihn sonst nie
                continue
            if schon >= LAEUFT_AB_S:
                if jetzt - zuletzt <= (ANRUF_S if name in ANRUFE else NACHLAUF_S):
                    return "laeuft", name
            elif jetzt - zuletzt <= LUECKE_S:
                vielleicht = "vielleicht", name
        return vielleicht

    def anruf(self, nach: float = ANRUF_S) -> bool:
        """Redet jemand in einem Anruf-Programm, oder tat er das in den letzten `nach` Sekunden? Anders als laeuft() verdeckt ihn dabei kein Video, das zuletzt klang. Ein kurzer Klang ist noch keiner."""
        return bool(self.anrufer(nach))

    def anrufer(self, nach: float = ANRUF_S) -> str:
        """Und in welchem? "": in keinem."""
        with self._stand.sperre:
            dauer = dict(self._stand.dauer)
        jetzt = self.uhr()
        return next((name for pid, (schon, zuletzt) in dauer.items() if schon >= LAEUFT_AB_S and jetzt - zuletzt <= nach and (name := self._name(pid)) in ANRUFE), "")

    buch = None  # vom Hauptprogramm, nur für "frei" ([ohr] modus): () -> [Nutzung] (unter Windows: windows_mikrofon_buch)
    dauernd_offen: frozenset = frozenset()  # Programme, die das Mikrofon schon hielten, bevor "frei" begann: Mischpulte tun das immer, das sagt nichts über den Satz

    def mikrofon_merken(self) -> None:
        """Wer hält das Mikrofon jetzt schon? Als Mischpult gilt nur ein gewöhnliches Programm, das weder Anrufe noch Seiten macht. Was aus dem Store kommt, steht im Buch unter seiner Kennung statt unter seinem
        Dateinamen ("MSTeams_8wekyb3d8bbwe"): Ob dahinter ein Anruf steckt, weiss er dann nicht, also zählt es immer."""
        try:
            self.dauernd_offen = frozenset(n.programm for n in self.buch() if n.bis is None and not n.ich and n.programm.endswith(".exe") and n.programm not in ANRUFE | ZUHOERER and n.programm not in self.browser) if self.buch is not None else frozenset()
        except Exception as f:
            self.fehler = repr(f)[:200]

    def mikrofon_andere(self, von: float, bis: float, wanduhr=time.time) -> str:
        """Das andere Programm, das zwischen von und bis (uhr) das Mikrofon offen hatte: Dann galt das Gesagte wohl ihm. "": keines, oder Windows sagt es nicht."""
        if self.buch is None:
            return ""
        try:
            schub = wanduhr() - self.uhr()  # Windows schreibt Uhrzeiten auf
            return next((n.programm for n in self.buch() if not n.ich and n.programm not in self.dauernd_offen and n.von <= bis + schub and (n.bis is None or n.bis >= von + schub)), "")
        except Exception as f:
            self.fehler = repr(f)[:200]
            return ""

    def hatte_mikrofon(self, prozess: str, nach: float, wanduhr=time.time) -> bool | None:
        """Hat dieses Programm das Mikrofon offen, oder hatte es das in den letzten `nach` Sekunden? Eine Kennung aus dem Store kann jedes sein. None: Darauf ist kein Verlass, denn im Buch steht nicht einmal er selbst als
        offen, obwohl er gerade zuhört."""
        try:
            buch = self.buch() if self.buch is not None else ()
        except Exception as f:
            self.fehler = repr(f)[:200]
            return None
        if not any(n.ich and n.bis is None for n in buch):
            return None
        return any((n.programm in (prozess.lower(), *ZUHOERER) or not n.programm.endswith(".exe")) and (n.bis is None or n.bis >= wanduhr() - nach) for n in buch if not n.ich)

    def _name(self, pid: int) -> str:
        try:
            return (self.name_von(pid) or "").lower()
        except Exception:
            return ""

    def _was(self, laut: dict) -> tuple[str, str]:
        art, wer, eigene = "still", "", set(self.eigene())
        for pid in laut:
            if pid in eigene or pid == 0:  # 0: die Klänge von Windows selbst
                continue
            if not (name := self._name(pid)):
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


@dataclass(frozen=True)
class Nutzung:
    """Ein Programm und wann es das Mikrofon zuletzt öffnete und schloss (Unix-Zeit). bis None: Es ist noch offen. ich: Das ist er selbst."""
    programm: str
    von: float
    bis: float | None = None
    ich: bool = False


def mikrofon_eintrag(name: str, von: int, bis: int) -> Nutzung | None:
    """Ein Eintrag aus dem Buch von Windows. Die Zeiten sind Zehntelmikrosekunden seit 1601, 0 beim Ende heisst: noch offen. Bei gewöhnlichen Programmen steht der ganze Pfad da, mit # statt Schrägstrich, bei
    solchen aus dem Store nur die Kennung ("Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe")."""
    if not von:
        return None
    zeit = lambda z: z / 1e7 - 11644473600  # noqa: E731
    return Nutzung(re.split(r"[#\\/]", name)[-1].lower(), zeit(von), None if not bis or bis < von else zeit(bis))


def windows_mikrofon_buch(eigene=()) -> list[Nutzung]:
    """Was unter "Datenschutz, Mikrofon, zuletzt verwendet" steht: Windows schreibt je Programm auf, wann es das Mikrofon öffnete und schloss. eigene: Pfade, die er selbst ist (Nutzung.ich). Wo und wie es dort steht, ist aus der
    Erinnerung und NOCH NIE UNTER WINDOWS GELAUFEN; was er findet, sagt "dirigent pruefen mikrofon"."""
    import winreg
    ort, aus = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone", []
    ich = {str(p).lower().replace("\\", "#") for p in eigene}
    for zweig in (ort, ort + r"\NonPackaged"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, zweig) as k:
                namen = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        except FileNotFoundError:
            continue
        for name in namen:
            if name == "NonPackaged":
                continue
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{zweig}\{name}") as k:
                    n = mikrofon_eintrag(name, *(int(winreg.QueryValueEx(k, w)[0]) for w in ("LastUsedTimeStart", "LastUsedTimeStop")))
            except (OSError, TypeError, ValueError):  # ein Programm, das es noch nie benutzte
                continue
            aus += [replace(n, ich=name.lower() in ich)] if n is not None else []
    return aus


class Leiser:
    """Solange er in ein Video hineinreden muss, sind die anderen Programme leiser, danach genau so laut wie vorher. Nur, was gerade etwas abspielt, nie er selbst und nie ein Anruf: Den will man weiter verstehen.
    Drehte der Nutzer inzwischen selbst daran, bleibt es, wie er es will. Windows merkt sich die Lautstärke je Programm. Damit nach einem Absturz mitten im Satz kein Video leise bleibt, steht in einer Datei,
    wie laut es war, bis es wieder so ist."""
    AUF, HALTEN_S = 0.3, 0.8  # so viel bleibt davon; und so lange nach seinem letzten Wort noch, denn vielleicht kommt gleich der nächste Satz
    STUFEN, STUFE_S = 5, 0.04

    def __init__(self, regler, name_von, eigene=lambda: (), datei=None, melde=lambda fehler: None, uhr=time.monotonic, schlafe=time.sleep):
        """regler(): ein Kontext, der (lies, setze) gibt (unter Windows: windows_lautstaerken). lies() -> {Kennung: (Prozessnummer, Lautstärke, spielt gerade)}, setze({Kennung: Lautstärke})."""
        self.regler, self.name_von, self.eigene, self.datei, self.melde, self.uhr, self.schlafe = regler, name_von, eigene, datei, melde, uhr, schlafe
        self._sperre, self._faden, self._an, self._aus_um = threading.Lock(), None, False, -1e9

    def __call__(self, an: bool) -> None:
        with self._sperre:
            if self._an and not an:
                self._aus_um = self.uhr()
            self._an = an
            if an and self._faden is None:
                self._faden = threading.Thread(target=self._lauf, daemon=True)
                self._faden.start()

    def heile(self) -> None:
        """Beim Start: Blieb beim letzten Mal etwas leise?"""
        if self.datei is not None and self.datei.exists():
            threading.Thread(target=self._heile, daemon=True).start()

    def _heile(self) -> None:
        try:
            with self.regler() as (lies, setze):
                self._nachholen(lies, setze)
        except Exception as f:
            self.melde(repr(f)[:200])

    def _nachholen(self, lies, setze) -> None:
        offen, jetzt = self._offen(), lies()
        for alt, (vorher, gesenkt) in list(offen.items()):  # die Nummer des Prozesses am Ende der Kennung ist nach einem Neustart des Programms eine andere
            if treffer := [k for k in jetzt if k == alt or "|" in alt and k.rpartition("|")[0] == alt.rpartition("|")[0]]:
                setze({k: vorher for k in treffer if abs(jetzt[k][1] - gesenkt) < 0.02})
                del offen[alt]
        self._merke(offen)

    def _offen(self) -> dict:
        try:
            return {k: (float(v[0]), float(v[1])) for k, v in json.loads(self.datei.read_text(encoding="utf-8")).items()}
        except (AttributeError, OSError, ValueError, TypeError, IndexError):
            return {}

    def _merke(self, offen: dict) -> None:
        if self.datei is None:
            return
        try:
            self.datei.write_text(json.dumps(offen), encoding="utf-8") if offen else self.datei.unlink(missing_ok=True)
        except OSError:
            pass

    def _lauf(self) -> None:
        try:
            with self.regler() as (lies, setze):
                while self._einmal(lies, setze):
                    pass
        except Exception as f:  # dann bleibt eben alles, wie es ist
            self.melde(repr(f)[:200])
            with self._sperre:
                self._faden, self._an = None, False

    def _einmal(self, lies, setze) -> bool:
        """Senken, warten, wieder lauter. True: Inzwischen redet er schon wieder."""
        if self._offen():
            self._nachholen(lies, setze)
        eigene, davor = set(self.eigene()), {}
        for kennung, (pid, wert, spielt) in lies().items():
            if spielt and wert > 0.02 and pid and pid not in eigene and (self.name_von(pid) or "").lower() not in ANRUFE:
                davor[kennung] = wert
        tief = {k: w * self.AUF for k, w in davor.items()}
        if davor:
            self._merke({**self._offen(), **{k: (w, tief[k]) for k, w in davor.items()}})  # vor dem ersten Griff
        try:
            self._gleite(setze, davor, tief)
            while self._an or self.uhr() - self._aus_um < self.HALTEN_S:
                self.schlafe(0.05)
        finally:
            jetzt = lies() if davor else {}
            zurueck = {k: w for k, w in davor.items() if k in jetzt and abs(jetzt[k][1] - tief[k]) < 0.02}
            self._gleite(setze, {k: tief[k] for k in zurueck}, zurueck)
            if davor:
                self._merke({k: v for k, v in self._offen().items() if k not in davor})
        with self._sperre:
            if not self._an:
                self._faden = None
            return self._an

    def _gleite(self, setze, von: dict, bis: dict) -> None:
        for i in range(1, self.STUFEN + 1) if bis else ():
            setze({k: von[k] + (bis[k] - von[k]) * i / self.STUFEN for k in bis})
            self.schlafe(self.STUFE_S)


def windows_seite(fenster, sekunden: float = 0.5) -> Seite:
    """Adresszeile und Tabs dieses Browserfensters, aus der Leiste oben und nie aus der Seite selbst: Was dort steht, bestimmt nicht die Seite. Reicht die Zeit nicht, bleibt es unbekannt."""
    from .uia import _auto, _typ
    auto, ende, adresse, weg, tab, andere = _auto(), time.monotonic() + sekunden, "", "", "", []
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
            m = re.match(r"(?:https?://)?([\w.-]+)(?![^:/?#])(?::\d*)?([^?#]*)", str(c.GetValuePattern().Value or "").strip().lower())
            adresse, weg = (m[1].removeprefix("www.").rstrip("."), m[2]) if m else ("", "")
            continue
        reihe += c.GetChildren()
    return Seite(adresse, tab, tuple(andere), weg) if tab else Seite()  # ohne Tabs (eine Webseite als eigenes Programm, eine andere Fassung des Browsers) ist nichts sicher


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

    class Lautstaerke(IUnknown):  # ISimpleAudioVolume
        _iid_ = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
        _methods_ = [COMMETHOD([], HRESULT, "SetMasterVolume", (["in"], c_float, "wert"), (["in"], C.c_void_p, "wer")), COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float), "wert"))]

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
    return Sammler, Verwalter, Regler, Pegel, Lautstaerke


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
    _, Verwalter, Regler, Pegel, _ = _schnittstellen()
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


@contextmanager
def windows_lautstaerken():
    """Für Leiser: (lies, setze) über alle Audiositzungen. Zeiger hält er dazwischen keine: Endet ein Programm, während er redet, fehlt beim nächsten Mal einfach sein Eintrag. NOCH NIE UNTER WINDOWS GELAUFEN."""
    import ctypes as C

    import comtypes
    _, Verwalter, Regler, _, Lautstaerke = _schnittstellen()
    with _sammler() as halter:
        def alle():
            geraete = halter[0].EnumAudioEndpoints(0, 1)
            for i in range(geraete.GetCount()):
                liste = geraete.Item(i).Activate(C.byref(Verwalter._iid_), comtypes.CLSCTX_ALL, None).QueryInterface(Verwalter).GetSessionEnumerator()
                for j in range(liste.GetCount()):
                    s = liste.GetSession(j)
                    r = s.QueryInterface(Regler)
                    yield r.GetSessionInstanceIdentifier() or "", r, s.QueryInterface(Lautstaerke)

        def lies() -> dict[str, tuple[int, float, bool]]:
            return {kennung: (int(r.GetProcessId()), float(v.GetMasterVolume()), r.GetState() == 1) for kennung, r, v in alle() if kennung}  # 1: AudioSessionStateActive

        def setze(werte: dict[str, float]) -> None:
            for kennung, _, v in alle() if werte else ():
                if kennung in werte:
                    v.SetMasterVolume(min(max(werte[kennung], 0.0), 1.0), None)
        try:
            yield lies, setze
        finally:
            halter.clear()
