"""Sprechen: Google Chirp (Algenib), wenn ein Schlüssel da ist, sonst Piper oder die Windows-Stimme. NOCH NIE UNTER WINDOWS GELAUFEN.

Sprache ([ohr] sprache): Jede Stimme spricht nur ihre Sprache. Chirp nimmt dieselbe Stimme in der
eingestellten Sprache (de-DE-...-Algenib wird en-US-...-Algenib), Piper nur ein Modell mit passender Sprache im Namen
(de_DE-thorsten-high nur auf Deutsch), Windows eine Stimme in dieser Sprache. Im Videomodus mit [buehne] video_stumm (Vorgabe)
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
import urllib.request
from concurrent.futures import CancelledError, Future
from concurrent.futures import TimeoutError as NochNicht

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
    for satz in saetze(re.sub(r"\s+", " ", text)):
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


CHIRP_LAENDER = {"de": "de-DE", "en": "en-US"}
# Windows-Stimmen nach Sprache: LCIDs in Hex, wie Windows sie in "Language" nennt, und Wörter aus der Beschreibung
SAPI_SPRACHEN = {"de": ({"407", "807", "c07"}, ("german", "deutsch")),
                 "en": ({"409", "809", "c09", "1009", "1409", "4009"}, ("english", "englisch"))}


def stimme_fuer(stimme: str, sprache: str) -> str:
    """Die Chirp-Stimme in der eingestellten Sprache: "de-DE-Chirp3-HD-Algenib" wird auf Englisch "en-US-Chirp3-HD-Algenib".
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
        with urllib.request.urlopen(f"{PIPER_BASIS}/{piper_adresse(name)}{endung}", timeout=60) as r, teil.open("wb") as f:
            while block := r.read(1 << 20):
                f.write(block)
        teil.replace(datei)
    return ziel


AUSREDEN_S = 45.0  # so lange lässt er den Nutzer höchstens ausreden, bevor er etwas sagt


class Mund:
    """Reihenfolge: Chirp (mit Google-Schlüssel, im Gratis-Deckel), sonst Piper (lokal, gratis), sonst Windows-Stimme."""

    def __init__(self, stimme: str, google_schluessel: str | None, zaehler, pegel=lambda w: None, an: bool = True, piper_modell=None,
                 sprache=lambda: "de"):
        self.stimme, self.schluessel, self.zaehler, self.pegel, self.an = stimme, google_schluessel, zaehler, pegel, an
        self.piper_modell, self._piper = piper_modell, None
        self.sprache = sprache  # "de" oder "en", jedes Mal frisch (texte.sprache)
        self.stumm = False  # Videomodus mit [buehne] video_stumm: nichts sagen, [mund] an bleibt, wie es ist
        self.bei_stumm = lambda text: None  # stumm: das Hauptprogramm zeigt den Text in der Sprechblase
        self.warte = lambda: False  # vom Hauptprogramm: Redet der Nutzer gerade mit ihm? Dann beginnt kein Satz
        self.wartet = False  # ein Satz ist bereit, aber der Nutzer redet noch
        self.gesagt: collections.deque = collections.deque(maxlen=4)  # (wann, Satz): was zuletzt zu hören war
        self.beim_sprechen = lambda an: None  # das Hauptprogramm setzt hier den Zustand der Figur
        self._post: queue.Queue = queue.Queue()  # (Runde, Satz, was dabei dasteht, zeige), None: nur aufwachen
        self._runde = 0  # jede Unterbrechung beginnt eine neue: Was zu einer alten gehört, ist nie mehr zu hören
        self._sperre = threading.Lock()
        self._toene: dict[str, Future] = {}  # was schon entsteht oder fertig ist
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
        try:
            return "en" if self.sprache() == "en" else "de"
        except Exception:
            return "de"

    def _piper_da(self) -> bool:
        """Piper nur mit einem Modell in der eingestellten Sprache (sonst läse Thorsten Englisch vor)."""
        return bool(self.piper_modell and self.piper_modell.exists() and piper_passt(self.piper_modell.stem, self._sprache()))

    def welche(self) -> str:
        if self.schluessel:
            return "Chirp " + stimme_fuer(self.stimme, self._sprache())
        if self._piper_da():
            return "Piper " + self.piper_modell.stem
        from .texte import T
        return T("mund.windows_stimme")

    def sage(self, text: str, zeige=None) -> None:
        """zeige(satz): gerufen, sobald dieser Satz zu hören ist."""
        teile = stuecke(text)
        if not teile:
            return
        if self.stumm or not self.an:  # auch bei [mund] an = false: Was er sagen würde, zeigt die Sprechblase
            try:
                (zeige or self.bei_stumm)(text.strip())
            except Exception:
                pass
            return
        self.vorbereiten(text)  # zuerst: Sonst greift der Faden, der spielt, schon nach dem Satz, und er entstünde zweimal
        with self._sperre:
            self.spricht.set()
            for hoer, zeig in teile:
                self._post.put((self._runde, hoer, zeig, zeige))

    def vorbereiten(self, text: str) -> None:
        """Den Ton schon machen, bevor er dran ist: Dann beginnt er ohne Pause."""
        if self.stumm or not self.an:
            return
        for satz, _ in stuecke(text):
            with self._sperre:
                if len(self._toene) >= VORRAT:  # was lange niemand hören wollte (eine Erklärung, die doch nicht kam), macht Platz
                    self._toene = {s: f for s, f in self._toene.items() if not f.done() or time.monotonic() - f.seit < ALT_S}
                if not satz or satz in self._toene or len(self._toene) >= VORRAT:
                    continue
                self._toene[satz] = f = Future()
                f.seit = time.monotonic()
            self._werk.put((satz, f))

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
            satz, f = self._werk.get()
            try:
                if f.set_running_or_notify_cancel():
                    f.set_result(self._ton(satz))
            except Exception as e:  # nie den Faden sterben lassen
                if not f.done():
                    f.set_exception(e)

    def _ton(self, satz: str):
        """(Ton, Rate), oder None: dann spricht die Windows-Stimme. Fällt ein Weg aus, nimmt er den nächsten."""
        wege = []
        if self.schluessel and self.zaehler.reicht(len(satz)):
            wege.append(self._chirp)
        if self._piper_da():
            wege.append(self._piper_ton)
        for weg in wege:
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

    def _einer(self, runde: int, satz: str, zeig: str, zeige) -> None:
        gezeigt = []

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
            f = self._toene.pop(satz, None)
        if f is None and self._runde == runde:  # zweimal derselbe Satz, oder der Vorrat war voll
            f = Future()
            self._werk.put((satz, f))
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
        try:
            if ton is not None:
                try:
                    self._spiele(*ton, runde, beginnt)
                    return
                except Exception as e:
                    self._weg_fehlt(self._spiele, e)
            self._windows(satz, runde, beginnt)
        except Exception as e:
            self._weg_fehlt(self._windows, e)
        finally:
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

    def _chirp(self, text: str):
        anfrage = urllib.request.Request(
            "https://texttospeech.googleapis.com/v1/text:synthesize",
            data=json.dumps({"input": {"text": text}, "voice": {"languageCode": (stimme := stimme_fuer(self.stimme, self._sprache()))[:5],
                                                                "name": stimme},
                             "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}}).encode(),
            headers={"Content-Type": "application/json", "X-goog-api-key": self.schluessel})
        with urllib.request.urlopen(anfrage, timeout=CHIRP_S) as r:
            roh = base64.b64decode(json.load(r)["audioContent"])
        self.zaehler.buche(len(text))
        return self._wav(roh)

    def _piper_laden(self) -> None:
        if self._piper is None:
            from piper import PiperVoice
            self._piper = PiperVoice.load(str(self.piper_modell))

    def _piper_ton(self, text: str):
        import io
        import wave
        self._piper_laden()
        puffer = io.BytesIO()
        with wave.open(puffer, "wb") as w:
            if hasattr(self._piper, "synthesize_wav"):  # piper-tts 1.3
                self._piper.synthesize_wav(text, w)
            else:  # ältere Fassungen
                self._piper.synthesize(text, w)
        return self._wav(puffer.getvalue())

    def _windows(self, text: str, runde: int, beginnt=lambda: None) -> None:
        import math
        stimme = (getattr(self, "_sapi", None) or {}).get(self._sprache()) or self._sapi_laden()
        stimme.Speak(text, 1)  # nicht blockierend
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

    def _sapi_laden(self):
        """Eine Windows-Stimme in der eingestellten Sprache (je Sprache einmal gesucht). Gibt es keine, spricht die
        Standardstimme von Windows; das steht einmal in der Konsole (Englisch: Einstellungen, Zeit und Sprache, Sprache,
        Englisch mit Sprachausgabe hinzufügen)."""
        import comtypes.client
        sprache = self._sprache()
        lcids, woerter = SAPI_SPRACHEN[sprache]
        stimme = comtypes.client.CreateObject("SAPI.SpVoice")
        for s in stimme.GetVoices():
            sprachen = (s.GetAttribute("Language") or "").lower().split(";")  # Windows nennt LCIDs in Hex: 407, 807, c07
            if any(x.strip() in lcids for x in sprachen) or any(w in s.GetDescription().lower() for w in woerter):
                stimme.Voice = s
                break
        else:
            from .texte import T
            print(T("kon.keine_windows_stimme", sprache=sprache))
        self._sapi = {**(getattr(self, "_sapi", None) or {}), sprache: stimme}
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
