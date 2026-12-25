"""Hören: Sprechtaste halten oder "Morph, ..." sagen. Die Erkennung läuft auf dem PC, nichts geht dafür ins Netz.
Bei "Hör frei zu" ([ohr] modus = "frei") gehen erkannte Sätze ohne seinen Namen, bei denen offen ist, ob sie ihm gelten, danach als kurze Frage an Claude (gemeint.py).
NOCH NIE UNTER WINDOWS GELAUFEN."""
from __future__ import annotations

import collections
import os
import queue
import sys
import threading
import time
from pathlib import Path

from . import mikrofon

RATE = 16000
NACHHALL_S = 0.6  # so lange nach seiner eigenen Stimme gilt Gehörtes noch als "eigen" (Lautsprecher, Raumhall)
TASTE_VOLL_S = 19.0  # länger mit Taste könnte auch eine klemmende Taste sein: gilt noch als Auftrag, aber ohne die Rechte der Taste (nie "abschicken", nie ein Countdown)
TASTE_MAX_S = 45.0  # noch länger klemmt sie sicher: verworfen (und gesagt)
FREI_MAX_S = 30.0  # ohne Taste wird ein Satz spätestens hier geschnitten (früher 15 s; Whisper liest 30 s am Stück)
# Mitschreiben: Während der Nutzer spricht, erkennt der Erkenner-Faden
# schon das bisher Gehörte, nur auf der Grafikkarte. Nie zusammengestückelt: Jedes Teilstück ist die ganze Aufnahme bis dahin,
# mit denselben Einstellungen wie das Endergebnis. Das Endergebnis ist das letzte Teilstück nur, wenn es in einer Pause
# entstand und danach nichts mehr zu hören war; sonst wird die Aufnahme wie bisher einmal ganz erkannt.
PAUSE_S = 0.2  # so lange still nach Sprache: das bisher Gehörte erkennen (vielleicht ist der Satz fertig)
FRUEH_S = 1.5  # dazu ein frühes Teilstück je Aufnahme, sobald so viel Ton da ist ("Stopp", "Morph" am Anfang)
# Vorausdenken (voraus.py): Claude soll schon lesen, während der Nutzer spricht. Mit Taste genügt dafür seine Stimme, ohne Taste muss das Weckwort
# erkannt sein: Dafür kommt das eine frühe Teilstück etwas früher (nur wenn gerade nichts läuft), nicht ein zusätzliches. Die Grafikkarte hat also
# gleich viel zu tun, und "Stopp" während der Arbeit kommt so schnell wie bisher.
VORAUS_S = 1.0
VORAUS_TASTE_S = 0.6  # so lange gehalten, und so viele laute Blöcke darin: spricht wirklich jemand, oder schreibt er nur gross?
VORAUS_LAUT = 10
TAUB_S = 1.5  # so lange kein Block Ton (sonst alle 30 ms): Das Mikrofon hört gerade nichts, auch kein "Nein"
WECK_S = 0.6  # arbeitet oder spricht er gerade: so oft hört er schon mitten im Satz nach, ob sein Name fiel
WECK_FENSTER_S = 3.0  # ... und dafür in so viel des Letzten
# Hört er nur zu, sieht man an der Figur, dass er gemeint ist, sobald sein Name fiel, nicht erst nach dem Satz. Dafür hört er am Anfang jeder Aufnahme
# nach, bis klar ist, ob sie mit seinem Namen beginnt. Bei fremdem Ton ist das meist nach einem Mal klar ("Und dann"), und fiel der Name, braucht es das
# frühe Teilstück nicht mehr: Die Grafikkarte hat also kaum mehr zu tun, und Claude beginnt noch etwas früher zu lesen.
KOPF_TAKT_S = 0.25  # so oft höchstens (rund so lange braucht die Grafikkarte für ein kurzes Stück), das erste Mal nach TEIL_AB_S
KOPF_BIS_S = 1.5  # beginnt ein Satz mit seinem Namen, steht er bis dahin da
KOPF_LAUT = 6  # so viele laute Blöcke hat sein Name mindestens (0.18 s), ein Klick oder Husten kaum
KOPF_LUECKE_S = 0.9  # danach nie in einer Lücke: Wird daraus das Satzende, wartete es sonst darauf
MEHR_S = 0.3  # so lange nach einem Teilstück kommt das nächste, wenn das Hauptprogramm es braucht
TEIL_AB_S = 0.5  # kürzere Aufnahmen (Husten, Klick) schreibt er nicht mit
REDET_BLOECKE = 3  # so viele laute Blöcke (je 30 ms) sind ein Wort und kein Mausklick
# Was nach Sprache klang und doch kein Satz wird, steht mit Grund im Protokoll ("ueberhoert"), nie mit Inhalt
WORT_BLOECKE, WORT_LUECKE = 4, 2  # so viele laute Blöcke, höchstens so viele leise dazwischen (das "pp" in "Stopp"): klingt nach einem Wort. Ein Klick hat einen oder zwei
UEBERHOERT_JE, UEBERHOERT_S = 3, 600.0  # so viele Zeilen je Grund und Zeit, der Rest wird nur gezählt: Ein lautes Zimmer füllt das Protokoll sonst
LEISE_BLOECKE = 10  # so lange (0.3 s) klar über dem Grundrauschen, aber unter der Schwelle: vielleicht sprach jemand zu leise
STOPP_S = 2.5  # ein gerufenes "Stopp" ist samt der Stille danach nie länger
LANGSAM_S, LANG_S = 1.0, 20.0  # dauert eine Erkennung länger, steht im Protokoll, welche und warum; ab so viel Ton liegt es an der Länge
SPAET_S = 1.5  # so lange blieb eine fertige Aufnahme liegen, bevor der Erkenner sie nahm: Das steht auch im Protokoll
ENDE_S = 0.8  # ohne Taste: so lange still, dann ist der Satz zu Ende (wie bisher)
ENDE_KURZ_S = 0.45  # ... schon nach so viel, wenn das Mitgeschriebene alles umfasst und wie ein fertiger Satz klingt
# Endet ein Satz auf eines dieser Wörter (oder auf Komma, Strich, Auslassung), geht er wohl weiter: dann wie bisher 0.8 s.
OFFEN_AM_ENDE = frozenset("""und oder dann mit zu zum zur der die das den dem des ein eine einen einem einer eines auf in im ins an am
von vom für fuer bei beim nach aus über ueber unter vor hinter neben zwischen durch gegen ohne um bis aber weil dass wenn ob sondern
denn also sowie als wie so mal plus minus geteilt mein meine meinen meinem meiner dein deine deinen ihr ihre ihren sein seine
dieser diese dieses diesen diesem welche welcher welches noch auch und/oder ähm äh öhm hm the a an and or to of with
for in on at from by into onto about my your his her their our its this that these those but so then than because if when
while which who what um uh""".split())  # die letzten zwei Zeilen: Englisch ([ohr] sprache = "en")


_DLL = []  # Griffe von os.add_dll_directory: ohne Verweis würde Python den Pfad wieder entfernen


def cuda_pfade() -> None:
    """faster-whisper braucht cuBLAS und cuDNN; die liegen nach uv sync in site-packages/nvidia/*/bin.
    Muss vor dem ersten Import von faster_whisper laufen."""
    for p in sys.path:
        nv = Path(p) / "nvidia"
        if nv.is_dir():
            for b in nv.glob("*/bin"):
                _DLL.append(os.add_dll_directory(str(b)))
                os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")


def gpu_bereit() -> str:
    """Leer, wenn die Grafikkarte nutzbar scheint, sonst der Grund. Spart den Download des grossen Modells umsonst."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            return "keine CUDA-Grafikkarte gefunden"
    except Exception as e:
        return f"ctranslate2: {e}"
    if sys.platform == "win32":
        import ctypes
        for dll in ("cublas64_12.dll", "cudnn64_9.dll"):
            try:
                ctypes.WinDLL(dll)
            except OSError:
                return f"{dll} fehlt (uv sync --extra gpu)"
    return ""


# Grösse des Downloads beim ersten Mal in GB und das Repo bei Hugging Face (falls faster-whisper seine Tabelle umbenennt)
MODELL_GB = {"large-v3-turbo": "1.6", "small": "0.5", "base": "0.15"}
MODELL_REPO = {"large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo", "small": "Systran/faster-whisper-small",
               "base": "Systran/faster-whisper-base"}
# Auf dem Prozessor: dauert das Erkennen eines kurzen Satzes länger, wechselt er selbst auf das nächstkleinere Modell. Am Laptop
# brauchte large-v3-turbo 12 bis 20 s je Satz (21.12.), die Aufträge stauten sich auf bis zu 50 s.
CPU_ZU_LANGSAM_S = 3.0
CPU_EIGEN_MAX_S = 2.0  # seine eigene Stimme erkennt er auf dem Prozessor nur in kurzen Stücken: gebraucht wird nur "Stopp"


def kleineres_modell(modell: str) -> str | None:
    """Das nächstkleinere Modell für den Prozessor; None, wenn es kein kleineres mehr gibt."""
    if modell in ("base", "tiny", "base.en", "tiny.en"):
        return None
    return "base" if modell in ("small", "small.en") else "small"


def modell_da(modell: str) -> bool:
    """Liegt das Sprachmodell schon auf dem PC (Zwischenspeicher von Hugging Face oder ein eigener Ordner)? Im Zweifel ja: Dann
    steht nur kein Hinweis da."""
    if os.path.isdir(modell):
        return True
    try:
        from faster_whisper.utils import _MODELS as tabelle
    except Exception:
        tabelle = MODELL_REPO
    repo = tabelle.get(modell) or MODELL_REPO.get(modell) or (modell if "/" in modell else None)
    if repo is None:
        return True
    basis = os.environ.get("HF_HUB_CACHE") or os.path.join(os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface"), "hub")
    return any((Path(basis) / ("models--" + repo.replace("/", "--"))).glob("snapshots/*/model.bin"))


def laedt_nicht(e: BaseException) -> str:
    """Warum die Spracherkennung schon beim Laden scheitert: "paket" (es fehlt), "laufzeit" (es ist da, aber Windows kann eine Datei darin oder dahinter nicht laden) oder "" (etwas anderes,
    etwa der Download). ctranslate2 lädt seine Dateien selbst: Dann ist es kein ImportError, sondern ein Fehler von Windows mit der Nummer 126, 127 oder 1114."""
    if isinstance(e, ModuleNotFoundError):
        return "paket"
    return "laufzeit" if isinstance(e, ImportError) or isinstance(e, OSError) and (getattr(e, "winerror", None) in (126, 127, 1114) or "or one of its dependencies" in str(e)) else ""


def _vor_download(modell: str, melde) -> None:
    """Der Download beim ersten Mal ist still (faster-whisper zeigt keinen Balken): ohne diese Zeile wirkt es eingefroren."""
    if not modell_da(modell):
        melde(f"Lade das Sprachmodell herunter (etwa {MODELL_GB.get(modell, '1 bis 3')} GB, nur beim ersten Mal, das kann einige Minuten dauern) ...")


def lade_erkenner(modell: str, melde=print, modell_cpu: str = "small", sprache: str = "de"):
    """Zuerst die Grafikkarte, sonst der Prozessor mit einem kleineren Modell. Gibt (Modell, Beschreibung).
    sprache: dieselbe wie später beim Erkennen (erkennungssprache), damit die Probe denselben Weg nimmt."""
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")  # harmlos unter Windows, nur laut
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")  # sonst Warnung "unauthenticated requests"
    if sys.platform == "win32":
        cuda_pfade()
    import warnings
    warnings.filterwarnings("ignore", message=".*unauthenticated requests.*")
    import numpy as np
    from faster_whisper import WhisperModel
    probe = np.zeros(RATE, np.float32)
    from .speicher import karte_frei_fuer_erkenner, messe
    grund = gpu_bereit()
    if not grund and not karte_frei_fuer_erkenner(m := messe()):
        grund = f"nur {m.vram_frei:.1f} GB frei"  # ein Spiel oder ein lokales Modell belegt sie: lieber langsamer als alles zum Ruckeln bringen
    if grund:
        melde(f"Grafikkarte nicht bereit ({grund}), nehme den Prozessor")
        _vor_download(modell_cpu, melde)
        m = WhisperModel(modell_cpu, device="cpu", compute_type="int8")
        list(m.transcribe(probe, language=sprache, vad_filter=True)[0])
        return m, f"{modell_cpu} auf dem Prozessor"
    try:
        _vor_download(modell, melde)
        m = WhisperModel(modell, device="cuda", compute_type="int8_float16")
        list(m.transcribe(probe, language=sprache, vad_filter=True)[0])  # fehlt eine DLL, knallt es erst hier
        list(m.transcribe(probe, language=sprache)[0])
        return m, f"{modell} auf der Grafikkarte"
    except Exception as e:
        melde(f"Grafikkarte geht nicht ({type(e).__name__}: {str(e)[:120]}), nehme den Prozessor")
        _vor_download(modell_cpu, melde)
        m = WhisperModel(modell_cpu, device="cpu", compute_type="int8")
        list(m.transcribe(probe, language=sprache, vad_filter=True)[0])
        return m, f"{modell_cpu} auf dem Prozessor"


def speicher_voll(e: Exception) -> bool:
    """Ist der Speicher der Grafikkarte voll (etwa weil ein Spiel oder ein lokales Modell läuft)? ctranslate2 wirft dann RuntimeError
    "CUDA failed with error out of memory" oder "CUBLAS_STATUS_ALLOC_FAILED"."""
    t = str(e).lower()
    return isinstance(e, MemoryError) or "out of memory" in t or "alloc_failed" in t or "failed to allocate" in t


UNVERSTANDEN_AB_S = 1.0  # kürzer gehalten ist die rechte Umschalttaste meist zum Schreiben da


def klingt_fertig(text: str, weckwoerter=("morph",)) -> bool:
    """Sieht das Mitgeschriebene wie ein fertiger Satz aus? Ein Punkt am Ende zählt nicht (Whisper setzt ihn auch an
    abgeschnittene Sätze). Nicht fertig: Endet auf ein Bindewort, einen Artikel, eine Präposition, ein Komma, einen Strich oder
    eine Auslassung, hat unter drei Wörtern oder ist nur das Weckwort."""
    from .weiche import norm, ohne_weckwort
    roh = text.strip()
    if not roh or roh.endswith((",", "-", "–", "…", "...", ":", ";")):
        return False
    rest = ohne_weckwort(roh, weckwoerter)
    woerter = norm(rest if rest is not None else roh).split()
    return len(woerter) >= 3 and woerter[-1] not in OFFEN_AM_ENDE


def kommt_der_name_noch(text: str) -> bool:
    """Das bisher Gehörte hört mitten im Wort auf ("Jar", "Hey"): Könnte der Satz noch mit seinem Namen beginnen?"""
    from .weiche import GRUSS, norm
    w = norm(text).split()
    return len(w) < 2 or len(w) < 3 and w[0] in GRUSS


def nachgeplappert(text: str, vorlauf: str, ab: int = 3) -> bool:
    """Bei Rauschen wiederholt Whisper manchmal seinen Vorlauf, und der beginnt mit seinem Namen ("Morph, Dirigent, Claude"): Das hat niemand gesagt."""
    from .weiche import norm
    t, v = norm(text).split(), norm(vorlauf).split()
    return ab <= len(t) <= len(v) and t[:-1] == v[:len(t) - 1] and v[len(t) - 1].startswith(t[-1])


def erkennungssprache(k: dict) -> str:
    """Die Sprache für Whisper aus [ohr] sprache, über konfig.sprache: "de" oder "en", aus dem
    Schalter statt fest "de". Wird bei jedem Satz neu gelesen, ein Umschalten gilt also sofort."""
    from .konfig import sprache
    return sprache({"ohr": k})


_LIEF = threading.local()  # was die Erkennung in diesem Faden zuletzt brauchte: laeufe, s, warm, laden (Ohr._erledige)


def _hoere(modell, ton, **mehr) -> list:
    """Ein Lauf von Whisper, bis zum letzten Teil, und was er kostete."""
    _LIEF.laeufe, uhr = getattr(_LIEF, "laeufe", 0) + 1, getattr(_LIEF, "uhr", time.monotonic)
    start = uhr()
    try:
        teile = list(modell.transcribe(ton, beam_size=1, condition_on_previous_text=False, **mehr)[0])  # gerechnet wird erst hier
        _LIEF.warm = max(getattr(_LIEF, "warm", 0.0), *(getattr(t, "temperature", None) or 0.0 for t in teile), 0.0)
        return teile
    finally:
        _LIEF.s = getattr(_LIEF, "s", 0.0) + uhr() - start


def verschriftlichen(modell, ton, sprache: str, woerter: str, **mehr) -> str:
    teile = _hoere(modell, ton, language=sprache, vad_filter=True, initial_prompt=woerter, no_speech_threshold=0.5, **mehr)
    return " ".join(t.text.strip() for t in teile if t.no_speech_prob < 0.7).strip()


def nur_stopp(modell, ton, sprache: str, woerter: str, weckwoerter=("morph",)) -> str:
    """Nochmals ohne den Sprachfilter, der ein einzelnes kurzes Wort für Lärm halten kann. Aus Lärm wird so aber leicht ein erfundener Satz: Darum zählt hier nur, was ihn anhält."""
    from .weiche import ohne_weckwort, stopp_gemeint
    teile = _hoere(modell, ton, language=sprache, vad_filter=False, initial_prompt=woerter, no_speech_threshold=None, temperature=0.0)
    text = " ".join(t.text.strip() for t in teile).strip()
    rest = ohne_weckwort(text, weckwoerter)
    return text if len(text.split()) <= 5 and stopp_gemeint(text if rest is None else rest) else ""


def kurzname(geraet: str) -> str:
    """'Mikrofon (2- Webcam-HD-20X1 Audi' wird 'Webcam-HD-20X1'. Ohne die Nummer, die Windows beim Umstecken ändert."""
    import re
    m = re.search(r"\(([^)]*)", geraet)
    innen = re.sub(r"^\d+-\s*", "", (m[1] if m else geraet)).strip()
    teile = next((s for s in re.split(r"[^\w .\-]", innen) if s.strip()), "?").split()  # nur bis zum ersten Sonderzeichen: Was nicht am Stück im Namen steht ("RealtekR"), fände er nie wieder
    return teile[0] if len(teile[0]) >= 6 else " ".join(teile[:2])


def merke_mikrofon(datei: Path, name: str) -> bool:
    """Schreibt das Mikrofon in einstellungen.toml, Kommentar bleibt."""
    from .konfig import merke
    return merke(datei, "ohr", "mikrofon", name)


def auf_16k(block, rate: int):
    import numpy as np
    if rate == RATE:
        return block
    n = max(int(round(len(block) * RATE / rate)), 1)
    return np.interp(np.linspace(0, len(block) - 1, n), np.arange(len(block)), block).astype(np.float32)


def hoerwoerter(k: dict, vorgabe: str) -> str:
    """Wörter, die die Erkennung kennen soll: [ohr] woerter (sonst die Vorgabe), davor jedes Weckwort, das dort fehlt."""
    eigene = k.get("woerter") if isinstance(k.get("woerter"), str) and k.get("woerter").strip() else vorgabe
    weck = [str(w).capitalize() for w in k.get("weckwoerter", []) if str(w).lower() not in eigene.lower()]
    return ", ".join(weck + [eigene]) if weck else eigene


class Ohr:
    """Liefert gesprochene Sätze als (text, mit_taste, sekunden, eigen, satzende, wie, nr) in `saetze`. eigen: Der Satz wurde
    ganz oder teilweise aufgenommen, während der Dirigent selbst sprach (oder kurz danach). Im Modus "immer" zählt davon nur
    "Stopp". satzende: letzter Sprachblock oder Loslassen der Taste (Uhr wie _uhr). wie: "mitschrift" (schon beim Sprechen
    erkannt) oder "ganz". nr: Nummer der Aufnahme."""
    # Vorlauf für Whisper je Sprache (initial_prompt): Namen und Wörter aus den Aufträgen, damit "Notepad" nicht "no pet" wird
    # (Probelauf 21.12. 15:20). Nur Einzelwörter, keine ganzen Befehle: Whisper wiederholt den Vorlauf bei Rauschen manchmal.
    # Vorlauf für Whisper je Sprache (initial_prompt): Namen und Wörter aus den Aufträgen, damit "Notepad" nicht "no pet" wird
    # (Probelauf 21.12. 15:20). Kurz und nur Einzelwörter, keine ganzen Befehle: Whisper wiederholt den Vorlauf bei Rauschen
    # manchmal. [ohr] woerter ersetzt die Vorgabe in beiden Sprachen.
    WOERTER_JE_SPRACHE = {
        "de": "Morph, Dirigent, Claude, Claude Code, VS Code, Spotify, Chrome, Brave, Edge, YouTube, Wikipedia, Editor, Rechner, "
              "Paint, Word, Excel, Explorer, Stoppuhr, Videomodus, Merkzettel, Tafel, Ordner-Modus, Persistent-Modus, Ablauf, Effort, an, aus.",
        "en": "Morph, Claude, Claude Code, VS Code, Spotify, Chrome, Brave, Edge, YouTube, Wikipedia, Notepad, Calculator, Paint, "
              "Word, Excel, File Explorer, stopwatch, video mode, notes, board, folder mode, persistent mode, workflow, effort, on, off.",
    }
    WOERTER = WOERTER_JE_SPRACHE["de"]
    misst = None  # vom Hauptprogramm, solange die App den Balken neben dem Mikrofon zeigt: bekommt jede Lautstärke, auch wenn er gerade nicht zuhört
    hoersprache = None  # vom Hauptprogramm, nur auf der Grafikkarte: erkennt ganze Sätze in der anderen Sprache (hoersprache.Hoersprache)
    laeuft_ab = staticmethod(lambda: False)  # vom Hauptprogramm: Zählt gerade ein Countdown? Dann muss er jedes "Nein" hören
    _zu = _gescheitert = _verwirf = False  # Mikrofon gerade geschlossen; es ging zuletzt nicht auf; die angefangene Aufnahme gilt nicht mehr

    def __init__(self, erkenner, k: dict, taste_gedrueckt, pegel=lambda w: None, spricht=None, wach=None, hinweis=print, toent=None,
                 verworfen=lambda sekunden: None, fehler=print, teilstueck=None, pause=None, satzende=None, leer=None):
        self.erkenner, self.k, self.taste, self.pegel, self.hinweis = erkenner, k, taste_gedrueckt, pegel, hinweis
        self.WOERTER = hoerwoerter(k, self.WOERTER)  # Weckwörter aus den Einstellungen, dazu [ohr] woerter (alt, für Tests)
        self.verworfen, self.fehler = verworfen, fehler  # verworfen(sekunden): Aufnahme mit Taste zu lang; fehler(e): in der Schleife
        self.letzter_block: float | None = None  # wann das Mikrofon zuletzt etwas lieferte (bleibt es still, merkt es der Dirigent)
        self._leise: collections.deque = collections.deque(maxlen=33)  # Lautstärke der letzten Sekunde ohne Taste
        self.spricht, self.wach = spricht or threading.Event(), wach or threading.Event()
        self.toent = toent or self.spricht  # wann wirklich Ton aus dem Lautsprecher kommt
        self._ton_zuletzt = -1e9
        self._uhr = time.monotonic
        self.saetze: queue.Queue = queue.Queue()
        self._ton: queue.Queue = queue.Queue(maxsize=400)
        self._erkennen: queue.Queue = queue.Queue(maxsize=8)
        self.zuhoeren = threading.Event()
        self.erkennt_taste = threading.Event()  # schreibt gerade einen Satz mit Sprechtaste: die Figur denkt
        self.rate = RATE
        if k["immer_zuhoeren"]:
            self.zuhoeren.set()
        # Mitschreiben: aus, bis das Hauptprogramm weiss, dass der Erkenner auf der Grafikkarte läuft (auf dem Prozessor zu
        # langsam). teilstueck(text, mit_taste, eigen, nr) kommt aus dem Erkenner-Faden, pause(mit_taste, eigen, nr) aus dem
        # Ohr-Faden (in einer Pause und beim Loslassen der Taste; muss sofort zurückkehren). Beide nur für Notstopp und das
        # erste Bild, nie für Aufträge oder feste Befehle: Die gibt es nur aus dem Endergebnis in `saetze`.
        self.mitschreiben = False
        self.teilstueck = teilstueck or (lambda text, mit_taste, eigen, nr: None)
        self.pause = pause or (lambda mit_taste, eigen, nr: None)
        # satzende(mit_taste, eigen, nr, t): aus dem Ohr-Faden, sobald eine Aufnahme zu Ende ist, vor dem Erkennen (Stoppuhr)
        self.satzende = satzende or (lambda mit_taste, eigen, nr, t: None)
        # leer(nr): aus dieser Aufnahme wird kein Satz (zu kurz, Erkennung leer, Erkenner überlastet); die Stoppuhr hört auf
        self.leer = leer or (lambda nr: None)
        self._unterwegs = 0  # Aufnahmen, in denen jemand sprach, die aber noch nicht als Satz in `saetze` liegen
        self._nr = 0  # Nummer der laufenden Aufnahme
        self._a: dict | None = None  # Stand der laufenden Aufnahme (nur der Ohr-Faden schreibt)
        self._teil_job: dict | None = None  # ein Platz: das neueste Teilstück, das noch erkannt werden soll
        self._teil_fertig: dict | None = None  # das zuletzt erkannte Teilstück (nr, n, text); vom Erkenner-Faden ersetzt
        self._ende_info: dict | None = None  # für _weiter: Satzende, Nummer, Teilstück zum Übernehmen
        self._weck_job: dict | None = None  # ein Platz: das Letzte einer laufenden Aufnahme, in dem vielleicht sein Name fiel
        self.horcht = lambda: False  # vom Hauptprogramm: Könnte er dem Nutzer jetzt ins Wort fallen?
        self.gerufen = lambda text, nr, hall: False  # vom Hauptprogramm, aus dem Erkenner-Faden: True, wenn der Nutzer ihn darin anspricht
        self.gemeint = lambda: False  # vom Hauptprogramm: Gilt, was gerade ohne Taste gesprochen wird, ihm? Dann bewegt sich die Figur mit der Stimme
        self.lohnt_frueh = lambda: False  # vom Hauptprogramm: Könnte Claude jetzt schon anfangen zu lesen?
        self.beginnt = lambda nr: False  # vom Hauptprogramm, aus dem Ohr-Faden: Mit Taste spricht jemand. True: angekommen, nicht nochmals melden
        self._sperre = threading.Lock()
        self._wecker = threading.Event()  # weckt den Erkenner-Faden
        self.auf_cpu = False  # vom Hauptprogramm gesetzt; dann gelten CPU_ZU_LANGSAM_S und CPU_EIGEN_MAX_S
        self.karte_voll = lambda: None  # vom Hauptprogramm: gibt ein Modell für den Prozessor zurück, None: keines da
        self.zu_langsam = lambda sekunden: None  # nach zwei langsamen Sätzen hintereinander, aus dem Erkenner-Faden
        self._langsam = 0
        self.lange: collections.deque = collections.deque(maxlen=8)  # Nummern der Aufnahmen mit Taste, die nur wie nach dem Weckwort gelten: länger als TASTE_VOLL_S gehalten, oder nur die eigene Stimme darin
        self.begonnen: dict[int, float] = {}  # Nummer der Aufnahme -> wann sie begann, für die letzten paar: Ein "abschicken" gilt nur der Karte, die da schon stand
        self.ins_wort: collections.deque = collections.deque(maxlen=8)  # Nummern der Aufnahmen, in denen jemand ausserhalb der eigenen Stimme sprach
        self.unverstanden = lambda: None  # vom Hauptprogramm: mit Taste gesprochen, aber kein Wort erkannt
        self.melde = lambda ereignis, **werte: None  # vom Hauptprogramm: eine Zeile fürs Protokoll
        self._verluste: dict[tuple, list] = {}  # (Grund, arbeitet) -> [seit wann, Zeilen, nur gezählt]
        self._nachgehoert = None  # (Nummer, Länge) der Aufnahme, in der er schon nach einem "Stopp" suchte
        self._verpasst = 0  # Blöcke, für die kein Platz mehr war
        self._leises: dict | None = None  # etwas unter der Schwelle, das gerade zu hören ist
        self._ton_ab: float | None = None  # seit wann die eigene Stimme ohne Pause zu hören ist

    def start(self) -> None:
        self._oeffne_strom()
        threading.Thread(target=self._schleife, daemon=True).start()
        threading.Thread(target=self._erkenner, daemon=True).start()

    def neu_starten(self, frisch: bool = False) -> bool | None:
        """Das Mikrofon lieferte nichts mehr, oder es ist ein anderes da: Aufnahme schliessen und neu öffnen (die Fäden laufen weiter).
        frisch: vorher die Geräte neu einlesen. Nur, wenn gerade nichts tönt und kein Countdown läuft, sonst False. None: Es ging nicht."""
        with mikrofon.SPERRE:
            stoert = self.toent.is_set() or self.laeuft_ab()
            if frisch and stoert:
                return False
            self._zu = True
            try:
                return self._neu_starten(frisch or (self._gescheitert and not stoert))
            finally:
                self._zu = False

    def _neu_starten(self, frisch: bool) -> bool | None:
        alt, self._strom = getattr(self, "_strom", None), None
        try:
            if alt is not None:
                alt.stop()
                alt.close()
        except Exception:
            pass
        try:
            if frisch:
                mikrofon.neu_einlesen()
            self.rate = RATE
            self._oeffne_strom()
            self._gescheitert, self._verwirf = False, True
            return True
        except Exception as e:
            self._gescheitert = True
            self.fehler(e)
            return None

    def geraet(self) -> str:
        """Der Name des Mikrofons, über das er gerade hört."""
        try:
            import sounddevice as sd
            with mikrofon.SPERRE:
                return str(sd.query_devices(self._strom.device, "input")["name"])
        except Exception:
            return "?"

    def ende(self) -> None:
        """Ohr zu (Dirigent beenden): nicht mehr zuhören, Aufnahme schliessen."""
        self.zuhoeren.clear()
        with mikrofon.SPERRE:  # nie, während die Wache es gerade neu öffnet
            try:
                if getattr(self, "_strom", None) is not None:
                    self._strom.stop()
                    self._strom.close()
            except Exception:
                pass

    def _oeffne_strom(self) -> None:
        import sounddevice as sd
        geraet = None
        if self.k["mikrofon"]:
            geraet = next((i for i, g in enumerate(sd.query_devices())
                           if g["max_input_channels"] > 0 and self.k["mikrofon"].lower() in g["name"].lower()), None)

        def rein(d, *_):
            if not self._ton.full():
                self._ton.put_nowait(d[:, 0].copy())
            else:
                self._verpasst += 1
        try:
            self._strom = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=480, device=geraet, callback=rein)
        except Exception:  # manche Treiber können kein 16 kHz: dann in der eigenen Rate aufnehmen und umrechnen
            self.rate = int(sd.query_devices(geraet, "input")["default_samplerate"])
            self._strom = sd.InputStream(samplerate=self.rate, channels=1, dtype="float32", blocksize=self.rate // 33, device=geraet, callback=rein)
        self._strom.start()
        self.letzter_block = time.monotonic()

    def _schleife(self) -> None:
        """Nur Ton sammeln und schneiden, nie selbst erkennen: so verpasst er die Sprechtaste nie."""
        boden, stueck, still, taste_vorher, spitze, eigen = 0.004, [], 0.0, False, 0.0, False
        while True:
            roh = self._ton.get()
            self.letzter_block = time.monotonic()
            if self._verpasst and self._ton.qsize() < 200:
                n, self._verpasst = self._verpasst, 0
                self._ueberhoert("der PC kam nicht nach", {"dauer_s": round(n * 0.03, 2)})
            try:
                boden, stueck, still, taste_vorher, spitze, eigen = self._block(roh, boden, stueck, still, taste_vorher, spitze, eigen)
            except Exception as e:  # ein Fehler in einem Block darf das Ohr nie stilllegen (der Faden starb früher wortlos)
                self.fehler(e)
                stueck, still, taste_vorher, spitze, eigen, self._a = [], 0.0, False, 0.0, False, None

    def _block(self, roh, boden, stueck, still, taste_vorher, spitze, eigen):
        """Ein Block Ton: gibt den neuen Stand zurück (boden, stueck, still, taste_vorher, spitze, eigen).
        Der Stand fürs Mitschreiben liegt in self._a (nur dieser Faden schreibt ihn)."""
        import numpy as np
        if self._verwirf:  # neu geöffnet: Ein halber Satz von davor ist kein Auftrag, und was bei noch gehaltener Taste folgt, auch nicht
            self._ueberhoert("Mikrofon neu geöffnet", self._spur())
            stueck, still, spitze, eigen, self._a = [], 0.0, 0.0, False, None
            if self.taste():
                return boden, stueck, still, True, spitze, eigen
            self._verwirf = False
            if taste_vorher:  # mit Taste gesprochen und nichts angekommen: nie still
                self.unverstanden()
            taste_vorher = False
        block = auf_16k(roh, self.rate)
        if self.toent.is_set():
            self._ton_zuletzt = self._uhr()
            self._ton_ab = self._ton_zuletzt if self._ton_ab is None else self._ton_ab
        else:
            self._ton_ab = None
        hallt = self.hallt()
        laut = float(np.sqrt((block ** 2).mean()))
        if self.misst is not None:
            self.misst(laut)
        taste = self.taste()
        if taste and not taste_vorher:
            self._ueberhoert("Sprechtaste gedrückt", self._spur())
            stueck, still, spitze = [], 0.0, 0.0  # was ohne Taste lief (etwa ein Video), gehört nie in eine Aufnahme mit Taste
            self._neu(True)
        if taste:
            self.pegel(min(laut * 12, 1.0))
            spitze = max(spitze, laut)
        if taste or taste_vorher:  # Sprechtaste: alles aufnehmen, bis sie losgelassen ist
            if taste:
                stueck.append(block)
                if len(stueck) > TASTE_MAX_S * RATE // max(len(block), 1):
                    stueck.pop(0)  # mehr als das wird ohnehin verworfen
                    if self._a is not None:
                        self._a["ganz"] = False  # Teilstücke passen nicht mehr zur Aufnahme
                self._mit(stueck, block, laut, boden, False)
            elif stueck:
                dauer = sum(map(len, stueck)) / RATE
                if dauer >= 1.5 and spitze < 0.002:  # kurzes Antippen (Stimme unterbrechen) ist kein Fehler
                    self.hinweis(f"Taste {dauer:.1f} s gehalten, aber das Mikrofon lieferte nur Stille (Spitze {spitze:.4f}). "
                                 "Ist das Headset an, und dürfen Desktop-Apps ans Mikrofon (Windows-Einstellungen, Datenschutz "
                                 "und Sicherheit, Mikrofon)? Prüfen: uv run morph pruefen mikrofon")
                elif dauer < TASTE_MAX_S:  # länger gehalten heisst: die Taste klemmt, kein Auftrag
                    if self._a is not None and (dauer >= TASTE_VOLL_S or self._a["hall_n"] and self._a["laut_n"] < REDET_BLOECKE):
                        self.lange.append(self._a["nr"])  # laut war es nur, solange er selbst sprach oder nachhallte: Sein "abschicken" ist kein Ja
                    self._ende(self._uhr(), False)  # Satzende mit Taste: das Loslassen
                    self._weiter(np.concatenate(stueck), True)
                else:
                    self.verworfen(dauer)  # nie still: der Dirigent sagt, warum nichts passiert
                stueck = []
                self._a = None
            taste_vorher = taste
            return boden, stueck, still, taste_vorher, spitze, eigen
        if not self.zuhoeren.is_set() or ((self.toent.is_set() or hallt) and not self.k.get("waehrend_sprechen", True)):
            self._ueberhoert("hört nicht mehr zu", self._spur())
            stueck, still, eigen = [], 0.0, False  # mit Lautsprechern statt Headset: nicht sich selbst zuhören
            self._a = None
            return boden, stueck, still, taste_vorher, spitze, eigen
        # Dauerzuhören: einfache Lautstärke-Schwelle über dem Grundrauschen. Das Grundrauschen steigt höchstens bis zum leisesten
        # Block der letzten Sekunde, um höchstens 1 % je Block: Beim Sprechen sind zwischen den Wörtern immer leise Stellen, es
        # steigt also nicht mit (21.12.: früher stieg es mit, nach rund 10 s Rede galt Sprache als Stille, ein langer Auftrag wurde
        # mitten im Satz geschnitten und der Rest ohne "Morph" ging verloren). Gleichmässiger Lärm (Musik, Lüfter) hebt es wie
        # früher in wenigen Sekunden. Sinken darf es immer.
        self._leise.append(laut)
        leisestes = min(self._leise)
        if leisestes > boden:
            boden = min(boden * 1.01, leisestes)
        elif laut < boden:
            boden = boden * 0.995 + laut * 0.005
        sprache = laut > max(boden * 3.2, 0.006)
        self._zu_leise(laut, boden, sprache or bool(stueck))
        if sprache or stueck:
            if not stueck:
                self._neu(False)
            stueck.append(block)
            eigen = eigen or hallt
            still = 0.0 if sprache else still + len(block) / RATE
            dauer = sum(map(len, stueck)) / RATE
            self._mit(stueck, block, laut, boden, eigen)
            if self.gemeint():
                self.pegel(min(laut * 12, 1.0))
            grenze = ENDE_KURZ_S if self._kurz_genug() else ENDE_S  # Satzende klüger: kürzer, wenn der Satz fertig klingt
            if (still > grenze and dauer > 0.6) or dauer > FREI_MAX_S:
                self._ende((self._a or {}).get("sprache_t") or self._uhr(), eigen)  # Satzende ohne Taste: der letzte Sprachblock
                self._weiter(np.concatenate(stueck), False, eigen)
                stueck, still, eigen = [], 0.0, False
                self._a = None
        return boden, stueck, still, taste_vorher, spitze, eigen

    # -- Mitschreiben (nur auf der Grafikkarte) ---------------------------------------------------------------------------
    def _neu(self, mit_taste: bool) -> None:
        """Eine neue Aufnahme beginnt."""
        self._nr += 1
        self.begonnen = {**{n: t for n, t in self.begonnen.items() if n > self._nr - 16}, self._nr: self._uhr()}  # neu statt geändert: Das Hauptprogramm liest mit
        self._a = {"nr": self._nr, "taste": mit_taste, "n": 0, "sprache_n": 0, "sprache_t": None, "still": 0.0, "job_n": -1,
                   "job_pause": False, "ruhig": True, "frueh": False, "ganz": True, "laut_n": 0, "hall_n": 0, "weck_n": 0, "gerufen": False,
                   "kopf": not mit_taste, "kopf_laeuft": False, "voraus_n": VORAUS_TASTE_S * RATE, "spitze": 0.0, "schwelle": 0.0, "lauf": 0, "luecke": 0, "wort": 0,
                   "mitten": self._ton_ab is not None and self._uhr() - self._ton_ab > 0.5}  # er redete schon, und das Mikrofon hörte ihn nicht (Headset): Das ist der Nutzer

    def _mit(self, stueck: list, block, laut: float, boden: float, eigen: bool) -> None:
        """Nach jedem Block einer Aufnahme: Stand nachführen und, wenn es Zeit ist, ein Teilstück bestellen. Nur ein Platz,
        das Neueste gewinnt; nie warten. In einer Pause bekommt das Hauptprogramm Bescheid (erstes Bild vorbereiten)."""
        a = self._a
        if a is None:
            return
        a["n"] += len(block)
        schwelle = max(boden * 3.2, 0.006)  # dieselbe wie für das Satzende
        if laut > a["spitze"]:
            a["spitze"], a["schwelle"] = laut, schwelle
        if laut > schwelle:
            a["hall_n" if self.hallt() else "laut_n"] += 1  # laut_n: nur, was sicher nicht die eigene Stimme ist
            a["sprache_n"], a["sprache_t"], a["still"] = a["n"], self._uhr(), 0.0
            a["lauf"], a["luecke"] = a["lauf"] + 1 if a["luecke"] <= WORT_LUECKE else 1, 0
            a["wort"] = max(a["wort"], a["lauf"])
        else:
            a["still"] += len(block) / RATE
            a["luecke"] += 1
        if laut > max(boden * 1.6, 0.003):  # strenger: auch Leises nach dem Teilstück verbietet das Übernehmen
            a["ruhig"] = False
        if a["taste"] and a["voraus_n"] is not None and a["n"] >= a["voraus_n"] and a["laut_n"] >= VORAUS_LAUT:
            try:
                a["voraus_n"] = None if self.beginnt(a["nr"]) else a["n"] + 0.3 * RATE  # läuft gerade noch etwas: gleich nochmals fragen
            except Exception as e:  # nie das Ohr aufhalten
                a["voraus_n"] = None
                self.fehler(e)
        if not self.mitschreiben or not a["ganz"] or a["n"] < TEIL_AB_S * RATE:
            return
        if not a["taste"] and not a["gerufen"] and a["n"] - a["weck_n"] >= WECK_S * RATE and a["sprache_n"] > a["weck_n"] and (a["hall_n"] or a["n"] < WECK_FENSTER_S * RATE) and self.horcht():
            self._weck_bestellen(stueck[-max(int(WECK_FENSTER_S * RATE / max(len(block), 1)), 1):], bool(a["hall_n"]))
        elif a["kopf"] and not (a["kopf_laeuft"] or eigen) and a["laut_n"] >= KOPF_LAUT and a["n"] - a["weck_n"] >= KOPF_TAKT_S * RATE and \
                (a["still"] == 0.0 or a["n"] < KOPF_LUECKE_S * RATE) and not self.horcht():
            a["kopf"] = a["kopf_laeuft"] = a["n"] <= KOPF_BIS_S * RATE
            if a["kopf"]:
                self._weck_bestellen(stueck, False, kopf=True)
        if a["still"] >= PAUSE_S and (a["sprache_n"] > a["job_n"] or a["sprache_n"] == a["job_n"] and not a["job_pause"]):  # Pause nach neuer Sprache: vielleicht ist der Satz fertig
            self._teil_bestellen(stueck, True, eigen)
            try:
                self.pause(a["taste"], eigen, a["nr"])
            except Exception as e:  # nie das Ohr aufhalten
                self.fehler(e)
        elif a.get("mehr_n") is not None and a["n"] >= a["mehr_n"] and a["still"] == 0.0:  # "Öffne Spotify und ...": Das Hauptprogramm will es ein zweites Mal hören (frueh.py). Nie in einer Lücke, wie oben
            a["mehr_n"] = None
            self._teil_bestellen(stueck, False, eigen)
        elif not a["frueh"] and a["job_n"] < 0 and (a["n"] >= FRUEH_S * RATE or a["n"] >= VORAUS_S * RATE and self._lohnt_frueh(a, eigen)):
            self._teil_bestellen(stueck, False, eigen)

    def nochmals(self, nr) -> None:
        """Vom Hauptprogramm, aus dem Erkenner-Faden: Aus dieser Aufnahme bald noch ein Teilstück, ohne auf eine Pause zu warten."""
        a = self._a
        if a is not None and a["nr"] == nr:
            a["mehr_n"] = a["n"] + MEHR_S * RATE

    def _weck_bestellen(self, stueck: list, hall: bool, kopf: bool = False) -> None:
        import numpy as np
        a = self._a
        a["weck_n"] = a["n"]
        with self._sperre:
            self._weck_job = {"nr": a["nr"], "ton": np.concatenate(stueck), "hall": hall, "kopf": kopf}
        self._wecker.set()

    def _lohnt_frueh(self, a: dict, eigen: bool) -> bool:
        """Nie in einer Lücke: Wird daraus eine Pause, wartete deren Teilstück (und mit ihm das Satzende) sonst auf dieses."""
        try:
            return not a["taste"] and not eigen and a["still"] == 0.0 and bool(self.lohnt_frueh())
        except Exception as e:
            self.fehler(e)
            return False

    def _teil_bestellen(self, stueck: list, pause: bool, eigen: bool) -> None:
        import numpy as np
        a = self._a
        job = {"nr": a["nr"], "n": a["n"], "ton": np.concatenate(stueck), "mit_taste": a["taste"], "eigen": eigen, "pause": pause, "stopp": pause and self._vielleicht_stopp(self._spur())}
        a["job_n"], a["job_pause"], a["ruhig"] = a["n"], pause, True
        a["frueh"] = True
        with self._sperre:
            self._teil_job = job
        self._wecker.set()

    def _uebernehmbar(self) -> int | None:
        """Darf das Endergebnis das letzte Teilstück sein? Nur wenn es in einer Pause entstand und danach nichts mehr zu
        hören war (auch nichts Leises). Gibt seine Länge in Samples, sonst None."""
        a = self._a
        if a is None or not a["ganz"] or not a["job_pause"] or not a["ruhig"] or a["sprache_n"] > a["job_n"] or a["job_n"] < 0:
            return None
        return a["job_n"]

    def _kurz_genug(self) -> bool:
        """Satzende ohne Taste schon nach ENDE_KURZ_S: Das letzte Teilstück ist fertig erkannt, umfasst alles Gesagte und klingt
        wie ein fertiger Satz."""
        n, f = self._uebernehmbar(), self._teil_fertig
        return (n is not None and f is not None and f["nr"] == self._a["nr"] and f["n"] == n
                and klingt_fertig(f["text"], self.k.get("weckwoerter", ("morph",))))

    def _ende(self, satzende: float, eigen: bool) -> None:
        """Gleich geht die Aufnahme an den Erkenner: was _weiter dazu wissen muss. Das Hauptprogramm bekommt Bescheid (Stoppuhr;
        mit Taste auch: erstes Bild vorbereiten, während erkannt wird)."""
        a = self._a or {}
        self._ende_info = {"satzende": satzende, "nr": a.get("nr"), "uebernehmen_n": self._uebernehmbar(), "redet": a.get("laut_n", 0) >= REDET_BLOECKE,
                           "spur": self._spur(), "mitten": a.get("mitten", False)}
        rufe = [(self.satzende, (bool(a.get("taste")), eigen, a.get("nr"), satzende))]
        if a.get("taste") and self.mitschreiben:
            rufe.append((self.pause, (True, False, a.get("nr"))))
        for ruf, argumente in rufe:
            try:
                ruf(*argumente)
            except Exception as e:  # nie das Ohr aufhalten
                self.fehler(e)

    def _weiter(self, ton, mit_taste: bool, eigen: bool = False) -> None:
        info, self._ende_info = self._ende_info or {}, None
        spur, kurz = info.get("spur"), len(ton) < RATE * 0.3
        stopp = self._vielleicht_stopp(spur)
        nur_ich = self.auf_cpu and eigen and not (mit_taste or info.get("redet") or info.get("mitten")) and len(ton) > RATE * CPU_EIGEN_MAX_S
        if nur_ich or kurz and not stopp:
            self._ueberhoert("eigene Stimme" if nur_ich else "zu kurz", spur, mit_taste, eigen)
            self._leer(info.get("nr"))  # auf dem Prozessor staute seine eigene Stimme sonst Ihre Sätze auf
            return
        job = {"ton": ton, "mit_taste": mit_taste, "eigen": eigen, "satzende": info.get("satzende", self._uhr()), "um": self._uhr(), "spur": spur, "stopp": stopp, "kurz": kurz,
               "nr": info.get("nr"), "uebernehmen_n": info.get("uebernehmen_n"), "zaehlt": not eigen or info.get("redet", False)}
        if eigen and job["zaehlt"]:
            self.ins_wort.append(job["nr"])
        self._zaehle(job, 1)  # vor dem Abgeben: Der Erkenner ist manchmal schneller fertig als diese Zeile
        try:
            self._erkennen.put_nowait(job)
        except queue.Full:
            self._zaehle(job, -1)
            self._ueberhoert("die Erkennung kam nicht nach", spur, mit_taste, eigen)
            self._leer(job["nr"])  # die Erkennung kommt nicht nach: lieber einen Satz verlieren als alles verzögern
        self._wecker.set()

    def _zaehle(self, job: dict, um: int) -> None:
        if job["zaehlt"]:
            with self._sperre:
                self._unterwegs += um

    def _leer(self, nr) -> None:
        try:
            self.leer(nr)
        except Exception as e:
            self.fehler(e)

    # -- Was verloren geht, hinterlässt eine Spur -------------------------------------------------------------------------
    def _spur(self) -> dict | None:
        """Wie die laufende Aufnahme klang, ohne ein Wort davon."""
        a = self._a
        return None if a is None else {"dauer_s": round(a["n"] / RATE, 2), "laut": round(a["spitze"], 4), "schwelle": round(a["schwelle"], 4), "wort": a["wort"]}

    def _dringend(self) -> bool:
        """Arbeitet oder spricht er gerade? Dann könnte es ein "Stopp" sein."""
        try:
            return bool(self.horcht())
        except Exception as e:  # nie das Ohr aufhalten
            self.fehler(e)
            return False

    def _vielleicht_stopp(self, spur: dict | None) -> bool:
        return spur is not None and spur["wort"] >= WORT_BLOECKE and spur["dauer_s"] <= STOPP_S and self._dringend()

    def _ueberhoert(self, grund: str, spur: dict | None, mit_taste: bool = False, eigen: bool = False) -> None:
        """Aus diesem Stück wird kein Satz. Klang es nach Sprache, steht es im Protokoll. Während er arbeitet oder spricht, wird eigens gezählt: Das Zimmer von vorher nimmt einem
        überhörten "Stopp" nie den Platz weg."""
        if spur is None or spur.get("wort", WORT_BLOECKE) < WORT_BLOECKE:
            return
        arbeitet, jetzt = self._dringend(), self._uhr()
        with self._sperre:
            z = self._verluste.setdefault((grund, arbeitet), [jetzt, 0, 0])
            if jetzt - z[0] >= UEBERHOERT_S:
                z[0], z[1] = jetzt, 0
            if z[1] >= UEBERHOERT_JE:
                z[2] += 1
                return
            z[1], weitere, z[2] = z[1] + 1, z[2], 0
        self._schreibe("ueberhoert", grund=grund, **{k: w for k, w in spur.items() if k != "wort"}, taste=mit_taste, eigen=eigen, arbeitet=arbeitet, **({"weitere": weitere} if weitere else {}))

    def _schreibe(self, ereignis: str, **werte) -> None:
        try:
            self.melde(ereignis, **werte)
        except Exception as e:  # nie das Ohr aufhalten
            self.fehler(e)

    def _zu_leise(self, laut: float, boden: float, nimmt_auf: bool) -> None:
        """Etwas Längeres klar über dem Grundrauschen, das die Schwelle nie erreichte: Vielleicht sprach jemand zu leise, oder das Mikrofon ist zu leise gestellt."""
        z = self._leises
        if nimmt_auf:
            self._leises = None
        elif laut > max(boden * 1.6, 0.003):
            z = self._leises = z or {"n": 0, "still": 0, "bloecke": 0, "laut": 0.0, "schwelle": 0.0}
            z["n"], z["still"], z["bloecke"] = z["n"] + 1, 0, z["bloecke"] + 1
            if laut > z["laut"]:
                z["laut"], z["schwelle"] = laut, max(boden * 3.2, 0.006)
        elif z is not None:
            z["still"], z["bloecke"] = z["still"] + 1, z["bloecke"] + 1
            if z["still"] >= LEISE_BLOECKE:
                self._leises = None
                if z["n"] >= LEISE_BLOECKE:
                    self._ueberhoert("unter der Schwelle", {"dauer_s": round((z["bloecke"] - z["still"]) * 0.03, 2), "laut": round(z["laut"], 4), "schwelle": round(z["schwelle"], 4)}, eigen=self.hallt())

    def _naechster(self) -> tuple[str, dict]:
        """Ein Faden für die Grafikkarte: zuerst Endergebnisse, dann das neueste Teilstück einer noch laufenden Aufnahme."""
        while True:
            try:
                return "ende", self._erkennen.get_nowait()
            except queue.Empty:
                pass
            a = self._a
            with self._sperre:
                weck, self._weck_job = self._weck_job, None
            if weck is not None and a is not None and a["nr"] == weck["nr"]:
                return "weck", weck
            with self._sperre:
                job, self._teil_job = self._teil_job, None
            if job is not None and a is not None and a["nr"] == job["nr"]:
                return "teil", job
            if job is None:
                self._wecker.wait(0.5)
                self._wecker.clear()

    def _erkenner(self) -> None:
        while True:
            art, job = self._naechster()
            try:
                self._erledige(art, job)
            except Exception as e:  # der Faden darf nie sterben
                from .texte import T
                print(T("kon.erkennung_fehler", fehler=e))
            finally:
                if art == "ende":  # erst jetzt: Der Satz liegt schon in `saetze`
                    self._zaehle(job, -1)

    _davor = ("", 0.0, 0.0)  # was der Faden zuletzt erkannte: (Art, von, bis)
    _schon_erkannt = False

    def _erledige(self, art: str, job: dict) -> None:
        """Eines davon erkennen. Dauert es über eine Sekunde, steht im Protokoll, was es war und woran es lag, so weit sich das messen lässt: Alles andere wartet so lange, auch ein "Stopp"."""
        _LIEF.laeufe, _LIEF.s, _LIEF.warm, _LIEF.laden, _LIEF.uhr = 0, 0.0, 0.0, None, self._uhr
        start, cpu, war_cpu = self._uhr(), time.thread_time(), self.auf_cpu
        try:
            {"ende": self._ende_erkennen, "teil": self._teil_erkennen, "weck": self._weck_erkennen}[art](job)
        finally:
            bis, name, pause = self._uhr(), {"ende": "Ende", "teil": "Teil", "weck": "Name"}[art], start - self._davor[2]
            dauer, cpu, erste = bis - start, time.thread_time() - cpu, not self._schon_erkannt
            self._davor, self._schon_erkannt = (name, start, bis), self._schon_erkannt or _LIEF.laeufe > 0
            if dauer > LANGSAM_S:
                ton_s = len(job["ton"]) / RATE
                warum = "hauptprogramm" if _LIEF.s + (_LIEF.laden or 0.0) < dauer / 2 else "karte_voll" if _LIEF.laden is not None else "erste" if erste else "prozessor" if war_cpu else \
                    "wiederholt" if _LIEF.laeufe > 1 or _LIEF.warm > 0 else "langer_ton" if ton_s >= LANG_S else "rechnet" if cpu > dauer / 2 else "wartet"  # wartet: Der Faden selbst rechnete kaum, die Zeit ging an die Grafikkarte oder an andere
                self._schreibe("erkennung_langsam", art=name, warum=warum, dauer_s=round(dauer, 2), davon_hoeren_s=round(_LIEF.s, 2), ton_s=round(ton_s, 2), laeufe=_LIEF.laeufe, cpu_s=round(cpu, 2), **({} if erste else {"pause_s": round(pause, 1)}),
                              **({} if _LIEF.laden is None else {"davon_laden_s": round(_LIEF.laden, 2)}))  # laden: Die Karte war voll, und das Modell für den Prozessor musste erst her

    def hallt(self) -> bool:
        """Klingt gerade die eigene Stimme, oder hallt sie noch nach?"""
        return self._uhr() - self._ton_zuletzt < NACHHALL_S

    def taub(self) -> bool:
        """Liefert das Mikrofon gerade nichts (abgesteckt, eingeschlafen, wird neu geöffnet)? Dann hört er auch kein "Nein"."""
        return self._zu or (self.letzter_block is not None and time.monotonic() - self.letzter_block > TAUB_S)

    def redet(self) -> bool:
        """Spricht gerade jemand, wird das Gesagte noch erkannt, oder hat das Hauptprogramm den Satz noch nicht verteilt (es meldet das mit
        saetze.task_done)? Ein "Warte" ist erst rund eine Sekunde nach dem Wort ein Satz: Solange darf kein Countdown ablaufen. Die eigene
        Stimme zählt nicht, ein einzelnes Knacken auch nicht."""
        a = self._a
        return self._unterwegs > 0 or self.saetze.unfinished_tasks > 0 or (a is not None and a["laut_n"] >= REDET_BLOECKE)

    def satz_laeuft(self, fremd: bool = False) -> int | None:
        """Nummer der Aufnahme ohne Taste, in der gerade jemand spricht. None: keine, oder das Mikrofon liefert nichts mehr. fremd: ohne die eigene Stimme."""
        a = self._a
        return a["nr"] if a is not None and not a["taste"] and a["laut_n"] + (0 if fremd else a["hall_n"]) >= REDET_BLOECKE and not self.taub() else None

    def woerter(self, sprache: str | None = None) -> str:
        """Der Vorlauf für die Erkennung in der Sprache, die gerade gilt ([ohr] sprache, jedes Mal frisch); [ohr] woerter ersetzt
        die Vorgabe in beiden Sprachen, Weckwörter kommen immer dazu."""
        sprache = sprache or erkennungssprache(self.k)
        return hoerwoerter(self.k, self.WOERTER_JE_SPRACHE.get(sprache, self.WOERTER_JE_SPRACHE["de"]))

    def _verschriftlichen(self, ton, nur_eine: bool = False) -> str:
        """nur_eine: sicher in der eingestellten Sprache (sein Name, in dem noch die eigene Stimme steckt). Ist die Grafikkarte voll, wäre er sonst taub, auch für "Stopp": dann ab jetzt auf dem Prozessor, derselbe Satz nochmals."""
        sp = erkennungssprache(self.k)
        hoere = verschriftlichen if nur_eine or self.auf_cpu or self.hoersprache is None else self.hoersprache.verschriftlichen
        try:
            return hoere(self.erkenner, ton, sp, self.woerter(sp))
        except Exception as e:
            if self.auf_cpu or not speicher_voll(e):
                raise
            start = (uhr := getattr(_LIEF, "uhr", time.monotonic))()
            neu = self.karte_voll()
            _LIEF.laden = uhr() - start  # auch vergeblich: Beides kommt von der vollen Karte und nicht vom Hauptprogramm
            if neu is None:
                raise
            self.erkenner, self.auf_cpu, self.mitschreiben = neu, True, False  # mitschreiben ist auf dem Prozessor zu langsam
        return verschriftlichen(self.erkenner, ton, sp, self.woerter(sp))

    def _teil_erkennen(self, job: dict) -> None:
        text = self._gesprochen(self._verschriftlichen(job["ton"]))
        if not text and job.get("stopp"):
            text = self._nachhoeren(job, job["n"])
        self._teil_fertig = {"nr": job["nr"], "n": job["n"], "text": text}
        if text:
            self.teilstueck(text, job["mit_taste"], job["eigen"], job["nr"])

    def _nachhoeren(self, job: dict, n) -> str:
        """Kurz und laut, während er arbeitet oder spricht, und die Erkennung fand kein Wort darin: War es ein "Stopp"? Je Stück einmal, und nie, wenn auf dem Prozessor schon etwas wartet."""
        if self._nachgehoert == (job["nr"], n) or self.auf_cpu and not self._erkennen.empty():
            return ""
        self._nachgehoert = (job["nr"], n)
        sp = erkennungssprache(self.k)
        return self._gesprochen(nur_stopp(self.erkenner, job["ton"], sp, self.woerter(sp), self.k.get("weckwoerter", ("morph",))))

    def _gesprochen(self, text: str) -> str:
        return "" if nachgeplappert(text, self.woerter()) else text

    def _weck_erkennen(self, job: dict) -> None:
        a, text = self._a, self._verschriftlichen(job["ton"], nur_eine=True)
        text = "" if nachgeplappert(text, self.woerter(), 2) else text
        ja = bool(text) and self.gerufen(text, job["nr"], job["hall"])
        if a is None or a["nr"] != job["nr"]:
            return
        a["gerufen"] = a["gerufen"] or ja
        if job.get("kopf"):  # beginnt der Satz mit seinem Namen? Sonst gleich nochmals, solange er noch kommen könnte
            a["frueh"], a["kopf"], a["kopf_laeuft"] = a["frueh"] or ja, not ja and kommt_der_name_noch(text), False

    def nimmt_auf(self, nr) -> bool:
        """Läuft diese Aufnahme noch, oder ist sie noch nicht als Satz verteilt?"""
        a = self._a
        return a is not None and a["nr"] == nr or self._unterwegs > 0 or self.saetze.unfinished_tasks > 0

    def _tempo_pruefen(self, sekunden: float, ton_s: float) -> None:
        """Nur auf dem Prozessor: zwei langsame Sätze hintereinander heissen, das Modell ist für diesen PC zu gross."""
        if not self.auf_cpu:
            return
        self._langsam = self._langsam + 1 if sekunden > CPU_ZU_LANGSAM_S and ton_s <= 15 else 0
        if self._langsam >= 2:
            self._langsam = 0
            self.zu_langsam(sekunden)

    def _ende_erkennen(self, job: dict) -> None:
        self.wach.set()
        if job["mit_taste"]:
            self.erkennt_taste.set()
        start, wie, grund = time.monotonic(), "ganz", "kein Wort erkannt"
        if (um := job.get("um")) is not None and (self._uhr() - um > SPAET_S or um - job["satzende"] > ENDE_S + SPAET_S):  # am 23.12. um 12:04 kam ein Ja fast 3 s zu spät an, und niemand wusste, warum
            self._schreibe("erkennung_spaet", wartete_s=round(self._uhr() - um, 2), aufnahme_s=round(um - job["satzende"], 2), stau_s=round(self._ton.qsize() * 0.03, 2),
                           **({"davor": self._davor[0], "davor_s": round(self._davor[2] - self._davor[1], 2)} if self._davor[0] and self._davor[2] > um else {}))  # womit der Faden da noch beschäftigt war
        try:
            f = self._teil_fertig
            if job["uebernehmen_n"] is not None and f is not None and f["nr"] == job["nr"] and f["n"] == job["uebernehmen_n"] \
                    and f["text"]:
                text, wie = f["text"], "mitschrift"  # schon beim Sprechen erkannt, danach war nichts mehr zu hören
            else:
                roh = "" if job.get("kurz") else self._verschriftlichen(job["ton"])  # unter 0.3 s zählt nur ein "Stopp"
                text = self._gesprochen(roh)
                if not text:
                    grund = "nur sein Vorlauf erkannt" if roh else grund
                    text = self._nachhoeren(job, job["uebernehmen_n"]) if job.get("stopp") else ""
        except Exception as e:
            text, grund = "", f"Fehler: {type(e).__name__}"
            from .texte import T
            print(T("kon.erkennung_fehler", fehler=e))
        finally:
            self.wach.clear()
        self._tempo_pruefen(time.monotonic() - start, len(job["ton"]) / RATE)
        if text:
            self.saetze.put((text, job["mit_taste"], round(time.monotonic() - start, 2), job["eigen"], job["satzende"], wie, job["nr"]))
        else:
            self._ueberhoert(grund, job.get("spur"), job["mit_taste"], job["eigen"])
            self._leer(job["nr"])
            if job["mit_taste"] and len(job["ton"]) >= UNVERSTANDEN_AB_S * RATE:  # nie still, wenn jemand wirklich gesprochen hat
                self.unverstanden()
        self.erkennt_taste.clear()  # erst nach dem Abgeben: sonst stünde die Figur kurz auf "ruht"
