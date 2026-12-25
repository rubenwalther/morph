"""Sprechen: Google Chirp (Algenib), wenn ein Schlüssel da ist, sonst Piper oder die Windows-Stimme. NOCH NIE UNTER WINDOWS GELAUFEN.

Sprache: Jede Stimme spricht nur ihre Sprache. Welche gilt, sagt texte.sprache() in dem Augenblick, in dem ein Satz
hereinkommt (sage); dabei bleibt es, auch wenn der Auftrag zu Ende ist, bevor der Satz zu hören ist. Chirp nimmt dieselbe Stimme in dieser
Sprache (de-DE-...-Algenib wird en-US-...-Algenib), Piper nur ein Modell mit passender Sprache im Namen (de_DE-thorsten-high nur auf
Deutsch; liegt daneben ein en_...-Modell, spricht das Englisch), Windows eine Stimme in dieser Sprache. Hat der Nutzer eine gewählt (stimmen.py), kommt
die zuerst; fällt sie aus, gilt die Reihenfolge von oben. Im Videomodus mit [buehne] video_stumm (Vorgabe)
spricht er gar nicht, die Sprechblase zeigt den Text weiter.

Satz für Satz: Während der erste zu hören ist, entsteht schon der zweite. Der Text eines Satzes erscheint, wenn er zu hören ist, nicht vorher
(zeige). Ein Faden macht den Ton, ein zweiter spielt ihn, und nur dieser zweite fasst die Wiedergabe an: Früher hielt sie auch an, wer unterbrach,
und zwei Fäden schlossen denselben Strom (vermutlich der Absturz mit Code 3221225477 vom 22.12.).

Nicht alles, was er zu sagen hat, muss man hören. Wozu ein Satz dient, sagt das Hauptprogramm (wofuer), und
ob er dann zu hören ist, entscheidet sich erst, wenn er dran wäre (_nur_zeigen): Bis dahin hat das Video vielleicht begonnen. Sonst steht er zum Lesen an der Figur (lesen).
  ANTWORT   er hat etwas gefragt und will es hören                              immer laut
  KARTE     ohne ihn geht es nicht weiter, oder gleich geschieht etwas von selbst  immer laut: Wer ein Video schaut, sieht nicht zur Figur, und sein Auftrag stünde still oder liefe ab
  DRINGEND  etwas ist kaputt, und er merkte es sonst nicht                       immer laut
  ERGEBNIS  der Schlusssatz eines Auftrags, der keine Frage war                   nie in ein Video hinein
  NEBENBEI  Bestätigung, Zwischenstand, Vorschlag, alles Übrige                   nie in ein Video hinein, und nie, wenn er wenig reden soll
Ist die Stimme ganz aus, steht alles nur da."""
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
ANTWORT, KARTE, DRINGEND, ERGEBNIS, NEBENBEI = "antwort", "karte", "dringend", "ergebnis", "nebenbei"
KLANG_S = 2.2  # klingt etwas erst seit einem Augenblick, wartet ein Satz, der nicht eilt, höchstens so lange: Dann ist es ein Video oder schon vorbei
GEHOERT_S = 1.2  # wer nach so viel eines Satzes hineinredet, hat verstanden, worum es ging
GEZEIGT_S = 0.3  # so lange gilt ein bloss gezeigter Satz als eben gesagt: Wer danach auf die Antwort hören will, hat es bis dahin eingerichtet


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


# Damit will er etwas erfahren, auch ohne Fragezeichen: Die Antwort will er hören
_FRAGEWORT = r"(?:was|wer|wen|wem|wessen|wie|wo|woher|wohin|wann|warum|wieso|weshalb|wozu|wofür|womit|worum|welche[rsnm]?|wieviele?|what|who|whose|how|where|when|why|which)"
_BERICHTE = (r"(?:erklär\w*|erzähl\w*|beschreib\w*|definier\w*|fass\w*\b.*\bzusammen|zusammenfass\w*|sag\w*\s+(?:mir|mal|uns)|nenn\w*\s+(?:mir|uns)|les\w*\b.*\bvor|lies\b.*\bvor|lies\s+mir|vorles\w*|vorzulesen|frag\w*\s+mich|hilf\s+mir\b.*\bversteh\w*|"
             r"übersetz\w*\s+(?:mir|uns)|(?:be)?rechne\w*|zeig\w*\s+(?:mir|uns)\s+wie|finde?\s+(?:mal\s+)?heraus|(?:schau|schaue|sieh|guck|gucke|check|prüf|prüfe|look|see)\b.*\b(?:ob|wann|wie|was|wo|wer|if|whether|when|what|how)\b|find\s+out|calculate|"
             r"explain|describe|tell\s+(?:me|us)|summari[sz]e|read\b.*\b(?:aloud|out|to\s+me)|quiz\s+me|help\s+me\s+understand)")
_KNAPPE_FRAGE = r"(?:hilfe|help|stand|status|version|kosten|kontingent|uhrzeit|wetter|prüf\s+dich|check\s+yourself|(?:lass\s+mich\b.*|let\s+me\b.*|spiel\w*\b.*)\b(?:stimmen?\s+hören|hear\b.*\bvoices?|stimmen?\s+vor))"
_BITTE = re.compile(r"^(?:(?:und|aber|also|ja|nein|bitte|mal|hey|and|but|so|please|ok|okay)\s+)*(?:(?:kannst|könntest|würdest|willst|magst)\s+du|(?:können|könnten|würden)\s+sie|(?:can|could|would|will)\s+you)\s+(?:(?:mir|mich|bitte|mal|kurz|schnell|noch|auch|me|please)\s+)*")
_FRAGT = re.compile(rf"^(?:(?:und|aber|also|ja|nein|ok|okay|sag\s+mal|weisst\s+du|du\s+weisst|ich\s+(?:will|möchte|würde\s+gern\w*)\s+wissen|and|but|so|do\s+you\s+know|i\s+want\s+to\s+know|in|auf|an|mit|für|von|über|um|seit|bis|zu)\s+)*{_FRAGEWORT}\b|\b{_BERICHTE}\b|^{_KNAPPE_FRAGE}$")
_DIKTAT = re.compile(r"^(?:schreib\w*|schick\w*|send\w*|antwort\w*|tipp\w*|such\w*|googl\w*|frag\w*(?!\s+mich)|write|text|reply|ask|type|search)\b")  # "Schreib Tim: Kommst du morgen?" ist keine Frage an ihn
_ANGEBOT = re.compile(r"^(?:soll(?:te)?\s+ich|möchten\s+sie|möchtest\s+du|wollen\s+sie|willst\s+du|darf\s+ich|kann\s+ich\s+(?:sonst|noch)|brauch\w*\s+(?:sie|du)|sonst\s+noch|noch\s+etwas|shall\s+i|should\s+i|do\s+you\s+want|would\s+you\s+like|want\s+me|anything\s+else|can\s+i\s+(?:do|help))\b", re.I)


def will_hoeren(satz: str) -> bool:
    """Fragt er etwas oder will er etwas erklärt haben, oder soll nur etwas geschehen? "Kannst du Spotify öffnen?" ist trotz des Fragezeichens ein Auftrag, "Kannst du mir das erklären?" nicht.
    Entscheidet nur, ob die Antwort auch in ein Video hinein zu hören ist; liegt es daneben, steht sie zum Lesen da."""
    from .weiche import norm
    for teil in re.findall(r"[^.!?]+[.!?]*", satz):
        t = norm(teil)
        rest = _BITTE.sub("", t)
        if _FRAGT.search(rest) or rest == t and not _DIKTAT.match(t) and teil.rstrip().endswith("?") and not re.search(r"(?:,|\s)\s*(?:ok(?:ay)?|ja|gell|oder|bitte|right|please)\s*\?$", teil.strip(), re.I):
            return True
    return False


def rueckfrage(text: str) -> bool:
    """Endet dieser Schlusssatz mit einer Frage, ohne deren Antwort es nicht weitergeht ("Welcher Ordner?")? Ein Angebot nach getaner Arbeit ("Erledigt. Soll ich noch ...?") ist keine."""
    alle = [t.strip() for t in re.split(r"(?<=[.!?…])\s+", text.strip()) if t.strip()]
    return bool(alle) and alle[-1].rstrip(" \"'»“”)").endswith("?") and (len(alle) == 1 or not _ANGEBOT.match(alle[-1]))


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
    laut = staticmethod(lambda: 1.0)  # [mund] lautstaerke: "Red leiser" meint ihn, nicht die Lautstärke von Windows

    def __init__(self, stimme: str, google_schluessel: str | None, zaehler, pegel=lambda w: None, an: bool = True, piper_modell=None,
                 sprache=lambda: "de"):
        self.stimme, self.schluessel, self.zaehler, self.pegel, self.an = stimme, google_schluessel, zaehler, pegel, an
        self.piper_modell, self._piper = piper_modell, {}  # geladene Modelle nach Pfad
        self.sprache = sprache  # "de" oder "en", jedes Mal frisch (texte.sprache)
        self._faden = threading.local()  # in den beiden Fäden der Stimme: die Sprache des Satzes, der gerade dran ist, und bei der Hörprobe seine Stimme
        self.stumm = False  # Videomodus mit [buehne] video_stumm: nichts sagen, [mund] an bleibt, wie es ist. Mit schweigt() zusammen (stumm, unten)
        self.bei_stumm = lambda text: None  # stumm: das Hauptprogramm zeigt den Text in der Sprechblase
        self.warte = lambda: False  # vom Hauptprogramm: Redet der Nutzer gerade mit ihm? Dann beginnt kein Satz
        self.wartet = False  # ein Satz ist bereit, aber der Nutzer redet noch
        self.wofuer = lambda text: ANTWORT  # vom Hauptprogramm: wozu dieser Satz dient (siehe oben)
        self.wenig = lambda: False  # und: Soll er wenig reden ([mund] redet)?
        self.lesen = None  # und: (text, wozu) zeigt einen Text zum Lesen. Ohne: immer mit der Stimme
        self.sichtbar = lambda: True  # und: Sieht man die Sprechblase überhaupt? Sonst ginge verloren, was er nicht sagt
        self.horcher = None  # ton.Horcher, solange er nicht hineinreden soll ([mund] nicht_hineinreden)
        self.leiser = None  # ton.Leiser: an, solange er trotz eines Videos redet
        self.gesagt: collections.deque = collections.deque(maxlen=4)  # (wann, Satz): was zuletzt zu hören war
        self._klang = collections.deque(maxlen=60)
        self.beim_sprechen = lambda an: None  # das Hauptprogramm setzt hier den Zustand der Figur
        self._post: queue.Queue = queue.Queue()  # (Runde, Satz, was dabei dasteht, zeige, Sprache, Stimme, wozu, der wievielte, alle zusammen), None: nur aufwachen
        self._runde = 0  # jede Unterbrechung beginnt eine neue: Was zu einer alten gehört, ist nie mehr zu hören
        self._sperre = threading.Lock()
        self._toene: dict[tuple[str, ...], Future] = {}  # (Sprache, Satz[, Stimme]): was schon entsteht oder fertig ist
        self._werk: queue.Queue = queue.Queue()
        self.spricht = threading.Event()  # vom Auftrag zu sprechen bis zum Ende: dann hört er sich selbst
        self.toent = threading.Event()  # nur solange wirklich Ton kommt: dann zeigt die Figur "spricht"
        threading.Thread(target=self._werkstatt, daemon=True).start()
        threading.Thread(target=self._arbeit, daemon=True).start()

    klingt_s = 0.0  # so lange dauert der Satz, der gerade zu hören ist; 0: Das sagt diese Stimme nicht (lesestab.py)
    schweigt = staticmethod(lambda: False)  # vom Hauptprogramm: Ist er still, bis man ihn ruft (weggehen.Stille)?
    _stumm = False

    @property
    def stumm(self) -> bool:
        """Nichts sagen, nur zeigen. Alle, die danach ihr Tempo richten (die Erklärung an der Tafel wartet dann, bis man gelesen hat), fragen hier."""
        return self._stumm or self.schweigt()

    @stumm.setter
    def stumm(self, an: bool) -> None:
        self._stumm = an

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

    def sage(self, text: str, zeige=None, stimme: str = "", da=None) -> None:
        """zeige(satz): gerufen, sobald dieser Satz zu hören ist. stimme: nur für die Hörprobe, sonst die gewählte. da(): gerufen, wenn der erste Satz davon wirklich ankam, zu hören oder zu lesen.
        Kommt es nie, bevor er wieder still ist, fiel ihm jemand ins Wort (zuschauen.py)."""
        teile = stuecke(text)
        if not teile:
            return
        if self.stumm or not self.an:  # auch bei [mund] an = false: Was er sagen würde, zeigt die Sprechblase
            try:
                (zeige or self.bei_stumm)(text.strip())
            except Exception:
                pass
            if da is not None:
                da()
            return
        wozu = ANTWORT if stimme else self._wozu(text)
        if not self.bleibt_still(wozu):
            self.vorbereiten(text, stimme)  # zuerst: Sonst greift der Faden, der spielt, schon nach dem Satz, und er entstünde zweimal
        sprache = self._sprache()  # jetzt, nicht erst beim Sprechen: Bis dahin ist der Auftrag vielleicht zu Ende
        with self._sperre:
            self.spricht.set()
            alle = [zeig for _, zeig in teile]
            for i, (hoer, zeig) in enumerate(teile):
                self._post.put((self._runde, hoer, zeig, zeige, sprache, stimme, wozu, i, alle, da if i == 0 else None))

    def _wozu(self, text: str) -> str:
        try:
            return self.wofuer(text)
        except Exception:  # im Zweifel hört man ihn, wie immer
            return ANTWORT

    # -- Laut oder nur zum Lesen? -------------------------------------------------------------------------------------------
    def _klingt(self) -> str:
        """"laeuft", "vielleicht" oder "" (ton.Horcher.laeuft)."""
        try:
            return self.horcher.laeuft()[0] if self.horcher is not None else ""
        except Exception:
            return ""

    def bleibt_still(self, wozu: str, klingt: str | None = None) -> bool:
        """Bliebe ein Satz, der dazu dient, jetzt still und stünde nur da?"""
        if wozu not in (ERGEBNIS, NEBENBEI) or self.lesen is None or not self.sichtbar():
            return False
        return wozu == NEBENBEI and self.wenig() or (self._klingt() if klingt is None else klingt) == "laeuft"

    def _nur_zeigen(self, wozu: str, runde: int) -> bool:
        """Jetzt wäre er dran. Klingt erst seit einem Augenblick etwas, wartet er kurz, bis feststeht, ob es ein "Ping" war oder ein Video beginnt."""
        start = time.monotonic()
        while (klingt := self._klingt()) == "vielleicht" and wozu in (ERGEBNIS, NEBENBEI) and self._runde == runde and time.monotonic() - start < KLANG_S:
            self.wartet = True
            time.sleep(0.05)
        self.wartet = False
        return self.bleibt_still(wozu, klingt)

    def _leiser(self, an: bool) -> None:
        if self.leiser is not None and (an or self._gesenkt):
            self._gesenkt = an
            try:
                self.leiser(an)
            except Exception as e:
                self._weg_fehlt(self._leiser, e)

    _gesenkt = False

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
                self._leiser(False)
                self.pegel(0)
                self._melde(False)

    def _einer(self, runde: int, satz: str, zeig: str, zeige, sprache: str = "de", stimme: str = "", wozu: str = ANTWORT, nr: int = 0, alle: list | None = None, da=None) -> None:
        """alle: Was sonst noch zu diesem Text gehört. Steht der Satz nur zum Lesen da, dann gleich mit allem, was danach käme."""
        if alle is not None and nr >= len(alle):
            return
        gezeigt, self._faden.sprache, self._faden.stimme = [], sprache, stimme
        if self._nur_zeigen(wozu, runde):
            with self._sperre:
                if (f := self._toene.pop((sprache, satz), None)) is not None:
                    f.cancel()
            if self._runde == runde:
                self.lesen(" ".join(alle[nr:]) if alle else zeig, wozu)
                del (alle or [])[nr:]
                self.gesagt.append((time.monotonic(), "?" if satz.rstrip().endswith("?") else ""))  # seit wann es dasteht (alltag._fragte_ab). Die Worte nicht: Zu hören war nichts
                if da is not None:
                    da()
                time.sleep(GEZEIGT_S)
            return
        self.klingt_s = 0.0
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
            if da is not None:
                da()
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
        self._leiser(self._klingt() == "laeuft")
        self._klang.append(klang := [None, satz])
        klingt_seit: list[float] = []

        def zu_hoeren() -> None:
            klingt_seit.append(time.monotonic())
            beginnt()
        try:
            if ton is not None:
                try:
                    self._spiele(*ton, runde, zu_hoeren)
                    return
                except Exception as e:
                    self._weg_fehlt(self._spiele, e)
            if not stimme or stimme.startswith("windows:"):
                self._windows(satz, runde, zu_hoeren)
        except Exception as e:
            self._weg_fehlt(self._windows, e)
        finally:
            klang[0] = time.monotonic()
            beginnt()  # keine Stimme geht: Der Text kommt trotzdem
            if da is not None and (self._runde == runde or klingt_seit and time.monotonic() - klingt_seit[0] >= GEHOERT_S):
                da()

    def _melde(self, an: bool) -> None:
        try:
            self.beim_sprechen(an)
        except Exception:
            pass

    def _spiele(self, ton, rate: int, runde: int, beginnt=lambda: None) -> None:
        import numpy as np
        import sounddevice as sd
        laut, self.klingt_s = self.laut(), len(ton) / rate
        with SPERRE:  # nie, während PortAudio die Mikrofone neu einliest
            if self._runde != runde:
                return
            sd.play(ton if laut >= 1 else (ton.astype(np.float32) * laut).astype(ton.dtype), rate)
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
            stimme.Rate, stimme.Volume = stimmen.windows_tempo(self.tempo()), round(100 * self.laut())
            stimme.Speak(text, 1)  # nicht blockierend
        except Exception as e:  # eine der neueren Stimmen, die sich nur von Windows selbst benutzen lässt: dann die alte
            self._weg_fehlt(self._windows, e)
            stimme = merke[was] = self._sapi_laden()
            stimme.Rate, stimme.Volume = stimmen.windows_tempo(self.tempo()), round(100 * self.laut())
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
