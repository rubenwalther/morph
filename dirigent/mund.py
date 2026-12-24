"""Sprechen: Google Chirp (Algenib), wenn ein Schlüssel da ist, sonst Piper oder die Windows-Stimme. NOCH NIE UNTER WINDOWS GELAUFEN.

Sprache: Jede Stimme spricht nur ihre Sprache. Welche gilt, sagt texte.sprache() in dem Augenblick, in dem ein Satz
hereinkommt (sage); dabei bleibt es, auch wenn der Auftrag zu Ende ist, bevor der Satz zu hören ist. Chirp nimmt dieselbe Stimme in dieser
Sprache (de-DE-...-Algenib wird en-US-...-Algenib), Piper nur ein Modell mit passender Sprache im Namen (de_DE-thorsten-high nur auf
Deutsch; liegt daneben ein en_...-Modell, spricht das Englisch), Windows eine Stimme in dieser Sprache. Hat der Nutzer eine gewählt (stimmen.py), kommt
die zuerst; fällt sie aus, gilt die Reihenfolge von oben. Im Videomodus mit [buehne] video_stumm (Vorgabe)
spricht er gar nicht, die Sprechblase zeigt den Text weiter.

Satz für Satz: Während der erste zu hören ist, entsteht schon der zweite. Der Text eines Satzes erscheint, wenn er zu hören ist, nicht vorher
(zeige). Ein Faden macht den Ton, ein zweiter spielt ihn, und nur dieser zweite fasst die Wiedergabe an: Früher hielt sie auch an, wer unterbrach,
und zwei Fäden schlossen denselben Strom (vermutlich der Absturz mit Code 3221225477 vom 22.12.)."""
from __future__ import annotations

import collections
import base64
import json
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import CancelledError, Future
from concurrent.futures import TimeoutError as NochNicht

from . import stimmen
from .mikrofon import SPERRE

ZEICHEN = re.compile(r"https?://\S+|\[\d+\]|[*_#`>|]")


# Kein Satzende, obwohl ein Punkt steht: "z.B.", "Dr.", "am 22. Dezember"
ABKUERZUNG = re.compile(r"(?:^|[\s(.])(?:\w|\d+|ca|bzw|usw|vgl|inkl|evtl|Nr|Dr|Prof|St|Mr|Mrs|Ms|vs|etc)\.$", re.I)
SATZENDE = re.compile(r"[.!?…]+[\"»“”')\]]*\s+")
KURZ = 18  # Zeichen: "Ja." oder "Gut." spricht er mit dem nächsten Satz zusammen
BLASE_SPAETESTENS_S = 1.2  # braucht die Stimme länger (erster Satz nach dem Start), erscheint der Text schon vorher
ALT_S = 60.0  # so lange bleibt ein fertiger Ton liegen, wenn der Vorrat voll ist
CHIRP_S = 6.0  # länger wartet er nicht auf Google: Dann spricht Piper oder Windows, und kein neuer Satz bleibt dahinter hängen
VORRAT = 40  # so viele Sätze entstehen höchstens im Voraus; was darüber ist, wenn es dran kommt


def zum_hoeren(text: str) -> str:
    return re.sub(r"\s+", " ", ZEICHEN.sub(" ", text)).strip()


def stuecke(text: str) -> list[tuple[str, str]]:
    """Satz für Satz (was er sagt, was dabei dasteht). Einen Link liest er nicht vor, in der Sprechblase steht er trotzdem."""
    aus, offen = [], ""
    for satz in saetze(re.sub(r"\s+", " ", stimmen.absaetze(text))):
        zeig, hoer = f"{offen} {satz}".strip(), zum_hoeren(satz)
        offen = "" if re.search(r"\w", hoer) else zeig
        if not offen:
            aus.append((hoer, zeig))
    if offen:
        aus = [*aus[:-1], (aus[-1][0], f"{aus[-1][1]} {offen}")] if aus else [("", offen)]
    return aus


def enden(text: str) -> list[int]:
    """Wo im Text ein Stück aufhört, das für sich gesprochen gut klingt (das Ende des Textes selbst steht nicht dabei)."""
    aus, ab = [], 0
    for m in SATZENDE.finditer(text):
        stueck = text[ab:m.end()].strip()
        if len(stueck) >= KURZ and not ABKUERZUNG.search(stueck) and not text[m.end():m.end() + 1].islower():
            aus.append(m.end())
            ab = m.end()
    return aus


def saetze(text: str) -> list[str]:
    grenzen = [0, *enden(text)]
    aus = [text[a:b].strip() for a, b in zip(grenzen, grenzen[1:])]
    if rest := text[grenzen[-1]:].strip():
        if aus and len(rest) < KURZ:
            aus[-1] += " " + rest
        else:
            aus.append(rest)
    return aus


PIPER_BASIS = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
PIPER_NEUER = "https://huggingface.co/rhasspy/piper-voices/resolve/main"  # nur für Stimmen, die es in v1.0.0 noch nicht gab


CHIRP_LAENDER = {"de": "de-DE", "en": "en-US"}
# Windows-Stimmen nach Sprache: LCIDs in Hex, wie Windows sie in "Language" nennt, und Wörter aus der Beschreibung
SAPI_SPRACHEN = {"de": ({"407", "807", "c07"}, ("german", "deutsch")),
                 "en": ({"409", "809", "c09", "1009", "1409", "4009"}, ("english", "englisch"))}


def stimme_fuer(stimme: str, sprache: str) -> str:
    """Die Chirp-Stimme in dieser Sprache: "de-DE-Chirp3-HD-Algenib" wird auf Englisch "en-US-Chirp3-HD-Algenib".
    Passt die Sprache schon (auch "en-GB-..."), bleibt sie."""
    if not stimme or stimme[:2].lower() == sprache or sprache not in CHIRP_LAENDER or len(stimme) < 6 or stimme[5] != "-":
        return stimme
    return CHIRP_LAENDER[sprache] + stimme[5:]


def piper_passt(name: str, sprache: str) -> bool:
    """Spricht dieses Piper-Modell die Sprache? Am Namen: "de_DE-thorsten-high" ist Deutsch."""
    return str(name).lower().startswith(sprache + "_")


def piper_adresse(name: str) -> str:
    """'de_DE-thorsten-high' wird 'de/de_DE/thorsten/high/de_DE-thorsten-high' (Ablage der Piper-Stimmen)."""
    sprache, sprecher, guete = name.split("-")
    return f"{sprache.split('_')[0]}/{sprache}/{sprecher}/{guete}/{name}"


def piper_holen(name: str, ordner, melde=print):
    """Lädt die Stimme einmal herunter (rund 60 bis 110 MB). Gibt den Pfad zur .onnx-Datei."""
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f"{name}.onnx"
    for endung in (".onnx.json", ".onnx"):
        datei = ordner / f"{name}{endung}"
        if datei.exists() and datei.stat().st_size > 0:
            continue
        melde(f"Lade {datei.name} ...")
        teil = datei.with_suffix(datei.suffix + ".teil")
        try:
            r = urllib.request.urlopen(f"{PIPER_BASIS}/{piper_adresse(name)}{endung}", timeout=60)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            r = urllib.request.urlopen(f"{PIPER_NEUER}/{piper_adresse(name)}{endung}", timeout=60)
        with r, teil.open("wb") as f:
            soll = r.headers.get("Content-Length")
            while block := r.read(1 << 20):
                f.write(block)
        if soll and teil.stat().st_size != int(soll):  # die Verbindung brach ab: Eine halbe Datei lüde Piper nie
            raise OSError(f"{datei.name}: {teil.stat().st_size} von {soll} Bytes")
        teil.replace(datei)
    return ziel


AUSREDEN_S = 45.0  # so lange lässt er den Nutzer höchstens ausreden, bevor er etwas sagt
_BEIWERK = frozenset("es das sie ihn ab s bitte jetzt mal ja jo doch ok okay yes please now it that".split())


def _verwandt(a: str, b: str) -> bool:
    """Dasselbe Wort, auch gebeugt oder zusammengesetzt: "mach" und "mache", "schick" und "abschicken"."""
    if a == b:
        return True
    kurz, lang = sorted((a, b), key=len)
    return len(lang) - len(kurz) <= 2 and lang.startswith(kurz) or len(kurz) >= 4 and (kurz in lang or lang.startswith(kurz[:4]))


def meine_worte(gehoert: str, gesagt: list[str], weckwoerter) -> bool:
    """Könnte dieses Ja (ohne den Namen davor; leer: nur der Name) seine eigene Stimme sein? gesagt: was er dabei selbst laut sagte (Mund.worte_seit). Aus dem Lautsprecher
    kommt nur, was er sagte: Dann fiele darin sein Name oder jedes Wort des Ja ("Ich mache es trotzdem"). Eines davon genügt, damit es nicht gilt."""
    from .weiche import ab_weckwort, norm
    if any(ab_weckwort(satz, weckwoerter) is not None for satz in gesagt):
        return True
    eigene, ja = norm(" ".join(gesagt)).split(), [w for w in norm(gehoert).split() if w not in _BEIWERK]
    if gehoert.strip() and not ja:  # nur "Ja" oder "Okay": Es ist seine Stimme, wenn er eines dieser Wörter eben selbst sagte
        return bool(set(norm(gehoert).split()) & set(eigene))
    return bool(gehoert) and all(any(_verwandt(w, e) for e in eigene) for w in [w for w in ja if len(w) > 2] or ja)  # "do it anyway": "anyway" genügt


class Mund:
    """Reihenfolge: was der Nutzer gewählt hat, sonst Chirp (mit Google-Schlüssel, im Gratis-Deckel), sonst Piper (lokal, gratis), sonst Windows-Stimme."""
    wahl = staticmethod(lambda sprache: "")  # die gewählte Stimme je Sprache, "": die übliche Reihenfolge (stimmen.anschliessen)
    tempo = staticmethod(lambda: 1.0)

    def __init__(self, stimme: str, google_schluessel: str | None, zaehler, pegel=lambda w: None, an: bool = True, piper_modell=None,
                 sprache=lambda: "de"):
        self.stimme, self.schluessel, self.zaehler, self.pegel, self.an = stimme, google_schluessel, zaehler, pegel, an
        self.piper_modell, self._piper = piper_modell, {}  # geladene Modelle nach Pfad
        self.sprache = sprache  # "de" oder "en", jedes Mal frisch (texte.sprache)
        self._faden = threading.local()  # in den beiden Fäden der Stimme: die Sprache des Satzes, der gerade dran ist, und bei der Hörprobe seine Stimme
        self.stumm = False  # Videomodus mit [buehne] video_stumm: nichts sagen, [mund] an bleibt, wie es ist
        self.bei_stumm = lambda text: None  # stumm: das Hauptprogramm zeigt den Text in der Sprechblase
        self.warte = lambda: False  # vom Hauptprogramm: Redet der Nutzer gerade mit ihm? Dann beginnt kein Satz
        self.wartet = False  # ein Satz ist bereit, aber der Nutzer redet noch
        self.gesagt: collections.deque = collections.deque(maxlen=4)  # (wann, Satz): was zuletzt zu hören war
        self._klang = collections.deque(maxlen=60)
        self.beim_sprechen = lambda an: None  # das Hauptprogramm setzt hier den Zustand der Figur
        self._post: queue.Queue = queue.Queue()  # (Runde, Satz, was dabei dasteht, zeige, Sprache[, Stimme]), None: nur aufwachen
        self._runde = 0  # jede Unterbrechung beginnt eine neue: Was zu einer alten gehört, ist nie mehr zu hören
        self._sperre = threading.Lock()
        self._toene: dict[tuple[str, ...], Future] = {}  # (Sprache, Satz[, Stimme]): was schon entsteht oder fertig ist
        self._werk: queue.Queue = queue.Queue()
        self.spricht = threading.Event()  # vom Auftrag zu sprechen bis zum Ende: dann hört er sich selbst
        self.toent = threading.Event()  # nur solange wirklich Ton kommt: dann zeigt die Figur "spricht"
        threading.Thread(target=self._werkstatt, daemon=True).start()
        threading.Thread(target=self._arbeit, daemon=True).start()

    @property
    def zeigt_mit(self) -> bool:
        """Ist er zu hören? Dann erscheint der Text Satz für Satz mit der Stimme (sage(text, zeige))."""
        return self.an and not self.stumm

    def _sprache(self) -> str:
        """In den Fäden der Stimme die Sprache des Satzes, der dran ist, sonst die, die gerade gilt."""
        try:
            return getattr(getattr(self, "_faden", None), "sprache", None) or ("en" if self.sprache() == "en" else "de")
        except Exception:
            return "de"

    def _wunsch(self) -> str:
        """Die Stimme, die dieser Satz haben soll ("piper:de_DE-kerstin-low"): die der Hörprobe, sonst die gewählte dieser Sprache, sonst ""."""
        return getattr(getattr(self, "_faden", None), "stimme", None) or self.wahl(self._sprache())

    @staticmethod
    def piper_ganz(pfad) -> bool:
        """Beide Dateien da? Ohne die Beschreibung daneben liesse sich die Stimme nicht laden."""
        neben = pfad.with_name(pfad.name + ".json")
        return pfad.exists() and neben.exists() and pfad.stat().st_size > 0 and neben.stat().st_size > 0

    def _piper_pfad(self):
        """Das Piper-Modell für die Sprache, die gilt: das gewählte, das eingestellte, sonst eines, das daneben liegt. None: keines (sonst läse Thorsten Englisch vor)."""
        m, sp = self.piper_modell, self._sprache()
        if not m:
            return None
        art, _, name = self._wunsch().partition(":")
        if art == "piper" and piper_passt(name, sp) and self.piper_ganz(p := m.with_name(name + ".onnx")):
            return p
        if piper_passt(m.stem, sp) and m.exists():
            return m
        return next((p for p in sorted(m.parent.glob(f"{sp}_*.onnx")) if self.piper_ganz(p)), None)

    def _piper_da(self) -> bool:
        return self._piper_pfad() is not None

    def _wege(self) -> list[str]:
        """Womit er diese Sprache sprechen kann, das Gewählte zuerst. Windows ist immer der letzte Ausweg."""
        wunsch = self._wunsch().partition(":")[0]
        da = [w for w, geht in (("google", bool(self.schluessel)), ("piper", self._piper_da()), ("windows", True)) if geht]
        return sorted(da, key=lambda w: w != wunsch)

    def _chirp_name(self) -> str:
        """[mund] stimme in dieser Sprache, oder die gewählte ("google:Kore")."""
        art, _, name = self._wunsch().partition(":")
        return stimme_fuer(f"{self.stimme.rpartition('-')[0] or 'de-DE-Chirp3-HD'}-{name}" if art == "google" else self.stimme, self._sprache())

    def kennung(self) -> str:
        """Wer diese Sprache jetzt spricht, wie es stimmen.py nennt; "windows:" ohne Namen: welche Windows gerade nimmt."""
        weg = self._wege()[0]
        return f"google:{self._chirp_name().rpartition('-')[2]}" if weg == "google" else f"piper:{self._piper_pfad().stem}" if weg == "piper" else \
            w if (w := self._wunsch()).startswith("windows:") else "windows:"

    def welche(self) -> str:
        art, _, name = self.kennung().partition(":")
        if art == "windows":
            from .texte import T
            return f"Windows {name}" if name else T("mund.windows_stimme")
        return "Chirp " + self._chirp_name() if art == "google" else "Piper " + name

    def stimme_neu(self) -> None:
        """Stimme oder Tempo hat gewechselt: Was schon mit der alten entstand, entsteht neu, wenn es dran kommt. Modelle, die niemand mehr braucht, gehen."""
        from .texte import in_sprache
        with self._sperre:
            self._toene.clear()
        bleibt = set()
        for sp in ("de", "en"):
            with in_sprache(sp):
                bleibt.add(str(self._piper_pfad()))
        self._piper = {pfad: m for pfad, m in self._piper.items() if pfad in bleibt}

    def piper_vorladen(self) -> None:
        self._piper_laden()

    gesprochen: list | None = None  # (wann, Satz): was er zuletzt laut sagte
    _klang: collections.deque | tuple = ()  # [bis wann (None: noch zu hören), Satz]

    def worte_seit(self, wann: float) -> list[str]:
        """Was seit `wann` von ihm zu hören war, auch was da schon klang. Nur das kann in einer Aufnahme von da an seine eigene Stimme sein."""
        return [satz for bis, satz in tuple(self._klang) if bis is None or bis >= wann]

    def sage(self, text: str, zeige=None, stimme: str = "") -> None:
        """zeige(satz): gerufen, sobald dieser Satz zu hören ist. stimme: nur für die Hörprobe, sonst die gewählte."""
        teile = stuecke(text)
        if not teile:
            return
        if self.stumm or not self.an:  # auch bei [mund] an = false: Was er sagen würde, zeigt die Sprechblase
            try:
                (zeige or self.bei_stumm)(text.strip())
            except Exception:
                pass
            return
        self.vorbereiten(text, stimme)  # zuerst: Sonst greift der Faden, der spielt, schon nach dem Satz, und er entstünde zweimal
        sprache = self._sprache()  # jetzt, nicht erst beim Sprechen: Bis dahin ist der Auftrag vielleicht zu Ende
        with self._sperre:
            self.spricht.set()
            for hoer, zeig in teile:
                self._post.put((self._runde, hoer, zeig, zeige, sprache, *([stimme] if stimme else [])))

    def vorbereiten(self, text: str, stimme: str = "") -> None:
        """Den Ton schon machen, bevor er dran ist: Dann beginnt er ohne Pause."""
        if self.stumm or not self.an:
            return
        sprache = self._sprache()
        for satz, _ in stuecke(text):
            was = (sprache, satz, stimme) if stimme else (sprache, satz)
            with self._sperre:
                if len(self._toene) >= VORRAT:  # was lange niemand hören wollte (eine Erklärung, die doch nicht kam), macht Platz
                    self._toene = {s: f for s, f in self._toene.items() if not f.done() or time.monotonic() - f.seit < ALT_S}
                if not satz or was in self._toene or len(self._toene) >= VORRAT:
                    continue
                self._toene[was] = f = Future()
                f.seit = time.monotonic()
            self._werk.put((satz, f, sprache, stimme))

    def still(self) -> None:
        """Sofort nichts mehr davon, auch nicht der Rest. Die Wiedergabe hält der Faden an, dem sie gehört (höchstens 50 ms später)."""
        with self._sperre:
            self._runde += 1
            while True:
                try:
                    self._post.get_nowait()
                except queue.Empty:
                    break
            for f in self._toene.values():
                f.cancel()
            self._toene.clear()
            self._post.put(None)

    def _werkstatt(self) -> None:
        """Macht aus Sätzen Ton, einen nach dem anderen."""
        while True:
            satz, f, self._faden.sprache, self._faden.stimme = self._werk.get()
            try:
                if f.set_running_or_notify_cancel():
                    f.set_result(self._ton(satz))
            except Exception as e:  # nie den Faden sterben lassen
                if not f.done():
                    f.set_exception(e)

    def _ton(self, satz: str):
        """(Ton, Rate), oder None: dann spricht die Windows-Stimme. Fällt ein Weg aus, nimmt er den nächsten."""
        for wer in self._wege()[:1 if getattr(self._faden, "stimme", None) else None]:  # bei der Hörprobe nie eine andere unter diesem Namen
            if wer == "windows":
                return None
            if wer == "google" and not self.zaehler.reicht(len(satz)):
                continue
            weg = self._chirp if wer == "google" else self._piper_ton
            try:
                return weg(satz)
            except Exception as e:
                self._weg_fehlt(weg, e)
        return None

    @staticmethod
    def _weg_fehlt(weg, fehler: Exception) -> None:
        from .texte import T
        print(T("kon.stimme_fehler", weg=weg.__name__, fehler=fehler))

    def _arbeit(self) -> None:
        try:
            import comtypes
            comtypes.CoInitialize()  # die Windows-Stimme ist COM und braucht das in diesem Faden
        except ImportError:
            pass
        while True:
            auftrag = self._post.get()
            try:
                if auftrag is not None and auftrag[0] == self._runde:
                    self._melde(True)
                    self._einer(*auftrag)
            except Exception as e:
                self._weg_fehlt(self._einer, e)
            with self._sperre:
                fertig = self._post.empty()
                if fertig:
                    self.spricht.clear()
            if fertig:
                self.pegel(0)
                self._melde(False)

    def _einer(self, runde: int, satz: str, zeig: str, zeige, sprache: str = "de", stimme: str = "") -> None:
        gezeigt, self._faden.sprache, self._faden.stimme = [], sprache, stimme
        self.gesprochen = [*(self.gesprochen or [])[-7:], (time.monotonic(), satz)]  # damit er ein "Stopp" des Nutzers von seinen eigenen Worten unterscheidet

        def beginnt() -> None:
            if zeige is not None and not gezeigt and self._runde == runde:
                gezeigt.append(True)
                try:
                    zeige(zeig)
                except Exception:
                    pass
        if not satz:  # nur ein Link: zu sehen, sobald er dran ist, sonst stünde gleich wieder der Satz davor da
            beginnt()
            return
        with self._sperre:
            f = self._toene.pop((sprache, satz, stimme) if stimme else (sprache, satz), None)
        if f is None and self._runde == runde:  # zweimal derselbe Satz, oder der Vorrat war voll
            f = Future()
            self._werk.put((satz, f, sprache, stimme))
        ton, start = None, time.monotonic()
        while f is not None:
            if self._runde != runde:
                return
            try:
                ton = f.result(timeout=0.03)
                break
            except (NochNicht, TimeoutError):
                if time.monotonic() - start > BLASE_SPAETESTENS_S:
                    beginnt()
            except (CancelledError, Exception):
                break
        seit = time.monotonic()
        while self._runde == runde and self.warte() and time.monotonic() - seit < AUSREDEN_S:
            self.wartet = True
            if time.monotonic() - seit > 0.3:
                beginnt()  # lesen kann er es schon
            time.sleep(0.03)
        self.wartet = False
        if self._runde != runde:
            return
        self.gesagt.append((time.monotonic(), satz))
        self._klang.append(klang := [None, satz])
        try:
            if ton is not None:
                try:
                    self._spiele(*ton, runde, beginnt)
                    return
                except Exception as e:
                    self._weg_fehlt(self._spiele, e)
            if not stimme or stimme.startswith("windows:"):
                self._windows(satz, runde, beginnt)
        except Exception as e:
            self._weg_fehlt(self._windows, e)
        finally:
            klang[0] = time.monotonic()
            beginnt()  # keine Stimme geht: Der Text kommt trotzdem

    def _melde(self, an: bool) -> None:
        try:
            self.beim_sprechen(an)
        except Exception:
            pass

    def _spiele(self, ton, rate: int, runde: int, beginnt=lambda: None) -> None:
        import numpy as np
        import sounddevice as sd
        with SPERRE:  # nie, während PortAudio die Mikrofone neu einliest
            if self._runde != runde:
                return
            sd.play(ton, rate)
            self._toent(True)
        try:
            beginnt()
            schritt = rate // 20
            for i in range(0, len(ton), schritt):  # Pegel für die Figur, 20 Mal pro Sekunde
                if self._runde != runde:
                    break
                stueck = ton[i:i + schritt].astype(np.float32) / 32768
                self.pegel(min(float(np.sqrt((stueck ** 2).mean())) * 4, 1.0))
                sd.sleep(50)
            ende = time.monotonic() + 1.0
            while self._runde == runde and time.monotonic() < ende:  # der letzte Rest ist noch unterwegs zum Lautsprecher
                with SPERRE:
                    if not sd.get_stream().active:
                        break
                sd.sleep(20)
            with SPERRE:  # nur hier: Zwei Fäden, die denselben Strom schliessen, reissen das Programm mit
                sd.stop()
        finally:
            self._toent(False)

    def _toent(self, an: bool) -> None:
        (self.toent.set if an else self.toent.clear)()
        self._melde(an)

    @staticmethod
    def _wav(roh: bytes):
        import io
        import wave
        import numpy as np
        with wave.open(io.BytesIO(roh)) as w:
            return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2"), w.getframerate()

    _chirp_tempo = True  # nimmt Google diese Stimme mit speakingRate? Sagt es einmal nein, spricht sie in ihrem eigenen Tempo

    def _chirp(self, text: str):
        stimme, tempo = self._chirp_name(), self.tempo()
        klingt = {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000} | ({"speakingRate": tempo} if tempo != 1.0 and self._chirp_tempo else {})
        anfrage = urllib.request.Request(
            "https://texttospeech.googleapis.com/v1/text:synthesize",
            data=json.dumps({"input": {"text": stimmen.scharf(text) if stimme.startswith("de") else text}, "voice": {"languageCode": stimme[:5], "name": stimme}, "audioConfig": klingt}).encode(),
            headers={"Content-Type": "application/json", "X-goog-api-key": self.schluessel})
        try:
            with urllib.request.urlopen(anfrage, timeout=CHIRP_S) as r:
                roh = base64.b64decode(json.load(r)["audioContent"])
        except urllib.error.HTTPError as e:
            if e.code != 400 or "speakingRate" not in klingt:
                raise
            self._chirp_tempo = False
            return self._chirp(text)
        self.zaehler.buche(len(text))
        return self._wav(roh)

    def _piper_laden(self):
        pfad = str(self._piper_pfad())
        if (modell := self._piper.get(pfad)) is None:
            from piper import PiperVoice
            modell = self._piper[pfad] = PiperVoice.load(pfad)
        return modell

    def _piper_ton(self, text: str):
        pfad = self._piper_pfad()
        return stimmen.piper_ton(self._piper_laden(), stimmen.fuers_ohr(text, self._sprache()), self.tempo(), stimmen.sprecher_nr(pfad, f"piper:{pfad.stem}"))

    def _windows(self, text: str, runde: int, beginnt=lambda: None) -> None:
        import math
        sprache, wunsch = self._sprache(), self._wunsch()
        text, was = stimmen.fuers_ohr(text, sprache), (sprache, wunsch if wunsch.startswith("windows:") else "")
        merke = self._sapi = getattr(self, "_sapi", None) or {}
        try:
            stimme = merke.get(was) or merke.setdefault(was, self._sapi_laden(True))
            stimme.Rate = stimmen.windows_tempo(self.tempo())
            stimme.Speak(text, 1)  # nicht blockierend
        except Exception as e:  # eine der neueren Stimmen, die sich nur von Windows selbst benutzen lässt: dann die alte
            self._weg_fehlt(self._windows, e)
            stimme = merke[was] = self._sapi_laden()
            stimme.Rate = stimmen.windows_tempo(self.tempo())
            stimme.Speak(text, 1)
        self._toent(True)
        try:
            beginnt()
            t = 0.0
            while not stimme.WaitUntilDone(50):
                if self._runde != runde:
                    stimme.Speak("", 3)  # abbrechen, ohne zu warten
                    break
                t += 0.05
                self.pegel(0.35 + 0.3 * abs(math.sin(t * 9)))  # die Windows-Stimme liefert keinen Pegel
        finally:
            self._toent(False)

    def _sapi_laden(self, auch_neuere: bool = False):
        """Eine Windows-Stimme in der Sprache dieses Satzes, mit auch_neuere die gewählte oder die beste (stimmen.py). Gibt es keine, spricht die
        Standardstimme von Windows; das steht einmal in der Konsole (Englisch: Einstellungen, Zeit und Sprache, Sprache,
        Englisch mit Sprachausgabe hinzufügen)."""
        import comtypes.client
        sprache = self._sprache()
        lcids, woerter = SAPI_SPRACHEN[sprache]
        stimme = comtypes.client.CreateObject("SAPI.SpVoice")
        wunsch = self._wunsch() if auch_neuere else ""
        marke = stimmen.windows_marke(stimme, lcids, woerter, auch_neuere, wunsch.partition(":")[2] if wunsch.startswith("windows:") else "",
                                      stimmen.wer_ist(self.wahl("de") or self.wahl("en")) or "m" if auch_neuere else "")  # wie seine anderen: Thorsten und Algenib sind Männer
        if marke is not None:
            stimme.Voice = marke
        else:
            from .texte import T
            print(T("kon.keine_windows_stimme", sprache=sprache))
        return stimme


class Zeichenzaehler:
    """Chirp ist bis 1 Mio. Zeichen im Monat frei; andere Programme brauchen vielleicht auch davon. Über der Grenze spricht Windows."""

    def __init__(self, datei, grenze: int):
        import datetime as dt
        self.datei, self.grenze, self.monat = datei, grenze, dt.date.today().isoformat()[:7]
        try:
            self.stand = json.loads(datei.read_text()).get(self.monat, 0)
        except (OSError, ValueError, AttributeError):
            self.stand = 0

    def reicht(self, n: int) -> bool:
        return self.stand + n <= self.grenze

    def buche(self, n: int) -> None:
        self.stand += n
        self.datei.write_text(json.dumps({self.monat: self.stand}))
