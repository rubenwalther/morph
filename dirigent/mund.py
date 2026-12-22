"""Sprechen: Google Chirp (Algenib), wenn ein Schlüssel da ist, sonst Piper oder die Windows-Stimme. NOCH NIE UNTER WINDOWS GELAUFEN.

Sprache ([ohr] sprache): Jede Stimme spricht nur ihre Sprache. Chirp nimmt dieselbe Stimme in der
eingestellten Sprache (de-DE-...-Algenib wird en-US-...-Algenib), Piper nur ein Modell mit passender Sprache im Namen
(de_DE-thorsten-high nur auf Deutsch), Windows eine Stimme in dieser Sprache. Im Videomodus mit [buehne] video_stumm (Vorgabe)
spricht er gar nicht, die Sprechblase zeigt den Text weiter."""
from __future__ import annotations

import base64
import json
import queue
import re
import threading
import urllib.request

from .mikrofon import SPERRE

ZEICHEN = re.compile(r"https?://\S+|\[\d+\]|[*_#`>|]")


def zum_hoeren(text: str) -> str:
    return re.sub(r"\s+", " ", ZEICHEN.sub(" ", text)).strip()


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


class Mund:
    """Reihenfolge: Chirp (mit Google-Schlüssel, im Gratis-Deckel), sonst Piper (lokal, gratis), sonst Windows-Stimme."""

    def __init__(self, stimme: str, google_schluessel: str | None, zaehler, pegel=lambda w: None, an: bool = True, piper_modell=None,
                 sprache=lambda: "de"):
        self.stimme, self.schluessel, self.zaehler, self.pegel, self.an = stimme, google_schluessel, zaehler, pegel, an
        self.piper_modell, self._piper = piper_modell, None
        self.sprache = sprache  # "de" oder "en", jedes Mal frisch (texte.sprache)
        self.stumm = False  # Videomodus mit [buehne] video_stumm: nichts sagen, [mund] an bleibt, wie es ist
        self.bei_stumm = lambda text: None  # stumm: das Hauptprogramm zeigt den Text in der Sprechblase
        self.beim_sprechen = lambda an: None  # das Hauptprogramm setzt hier den Zustand der Figur
        self._post: queue.Queue = queue.Queue()
        self.spricht = threading.Event()  # von der Vorbereitung (Chirp, Piper) bis zum Ende: dann hört er sich selbst
        self.toent = threading.Event()  # nur solange wirklich Ton kommt: dann zeigt die Figur "spricht"
        self._still = threading.Event()
        threading.Thread(target=self._arbeit, daemon=True).start()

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

    def sage(self, text: str) -> None:
        text = zum_hoeren(text)
        if text and (self.stumm or not self.an):  # auch bei [mund] an = false: Was er sagen würde, zeigt die Sprechblase
            try:
                self.bei_stumm(text)
            except Exception:
                pass
            return
        if text and self.an:
            self._still.clear()
            self._post.put(text)

    def still(self) -> None:
        self._still.set()
        while True:
            try:
                self._post.get_nowait()
            except queue.Empty:
                break
        if not self.toent.is_set():  # nichts zu hören: Vielleicht liest PortAudio gerade die Mikrofone neu ein, dann stürzte es ab
            return
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    def _arbeit(self) -> None:
        try:
            import comtypes
            comtypes.CoInitialize()  # die Windows-Stimme ist COM und braucht das in diesem Faden
        except ImportError:
            pass
        while True:
            text = self._post.get()
            if self._still.is_set():
                continue
            self.spricht.set()
            self._melde(True)
            try:
                wege = []
                if self.schluessel and self.zaehler.reicht(len(text)):
                    wege.append(self._chirp)
                if self._piper_da():
                    wege.append(self._piper_sprechen)
                wege.append(self._windows)
                for weg in wege:  # fällt einer aus, spricht der nächste
                    try:
                        weg(text)
                        break
                    except Exception as e:
                        from .texte import T
                        print(T("kon.stimme_fehler", weg=weg.__name__, fehler=e))
            finally:
                self.spricht.clear()
                self.pegel(0)
                if self._post.empty():
                    self._melde(False)

    def _melde(self, an: bool) -> None:
        try:
            self.beim_sprechen(an)
        except Exception:
            pass

    def _spiele(self, ton, rate: int) -> None:
        import numpy as np
        import sounddevice as sd
        if self._still.is_set():
            return
        with SPERRE:  # nie, während PortAudio die Mikrofone neu einliest
            sd.play(ton, rate)
            self._toent(True)
        try:
            schritt = rate // 20
            for i in range(0, len(ton), schritt):  # Pegel für die Figur, 20 Mal pro Sekunde
                if self._still.is_set():
                    break
                stueck = ton[i:i + schritt].astype(np.float32) / 32768
                self.pegel(min(float(np.sqrt((stueck ** 2).mean())) * 4, 1.0))
                sd.sleep(50)
            sd.stop() if self._still.is_set() else sd.wait()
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

    def _chirp(self, text: str) -> None:
        anfrage = urllib.request.Request(
            "https://texttospeech.googleapis.com/v1/text:synthesize",
            data=json.dumps({"input": {"text": text}, "voice": {"languageCode": (stimme := stimme_fuer(self.stimme, self._sprache()))[:5],
                                                                "name": stimme},
                             "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000}}).encode(),
            headers={"Content-Type": "application/json", "X-goog-api-key": self.schluessel})
        with urllib.request.urlopen(anfrage, timeout=15) as r:
            roh = base64.b64decode(json.load(r)["audioContent"])
        self.zaehler.buche(len(text))
        self._spiele(*self._wav(roh))

    def _piper_sprechen(self, text: str) -> None:
        import io
        import wave
        if self._piper is None:
            from piper import PiperVoice
            self._piper = PiperVoice.load(str(self.piper_modell))
        puffer = io.BytesIO()
        with wave.open(puffer, "wb") as w:
            if hasattr(self._piper, "synthesize_wav"):  # piper-tts 1.3
                self._piper.synthesize_wav(text, w)
            else:  # ältere Fassungen
                self._piper.synthesize(text, w)
        self._spiele(*self._wav(puffer.getvalue()))

    def _windows(self, text: str) -> None:
        import math
        import time
        stimme = (getattr(self, "_sapi", None) or {}).get(self._sprache()) or self._sapi_laden()
        stimme.Speak(text, 1)  # nicht blockierend
        self._toent(True)
        try:
            t = 0.0
            while not stimme.WaitUntilDone(50):
                if self._still.is_set():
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
