"""Welche Stimme er hat, wie sie klingt, und wie der Nutzer sie mit ein paar Worten wechselt.

"Lass mich andere Stimmen hören" spielt zwei bis vier Stimmen mit demselben Satz, nummeriert, mit Namen in der Sprechblase. Danach genügt "die zweite",
"nimm Katja" oder "bleib bei deiner". "Nimm eine Frauenstimme", "Sprich langsamer" und "Welche Stimme hast du?" gehen immer. Die Wahl gilt je Sprache und steht
in [mund] stimme_de, stimme_en und tempo. Fehlt eine Stimme auf dem PC, sagt er, was er laden würde und wie gross es ist, und lädt erst nach einem Ja.

Eine Stimme heisst im Programm "google:Algenib", "piper:de_DE-thorsten-high" oder "windows:Katja". Gesucht wird nur, wenn er danach fragt: Der gewöhnliche
Satz liest zwei Werte aus den Einstellungen und wartet auf nichts.

Dazu, was jede lokale Stimme besser vorliest (fuers_ohr): Die Texte stehen in Schweizer Schreibung, und "gross" oder "Strasse" liest eine deutsche Stimme mit
kurzem Selbstlaut; "z.B." hört sie als zwei Satzenden, einen Gedankenstrich gar nicht.
"""
from __future__ import annotations

import importlib.util
import io
import json
import math
import re
import threading
import time
import wave
from dataclasses import dataclass

from . import konfig as konfigmodul
from . import texte
from .sprachwahl import klang
from .texte import T

WAHL_S = 60.0  # so lange gilt "die zweite" nach der Frage; ohne Taste und Weckwort nur, solange er zuhört (alltag.FRAGE_S)
HOECHSTENS = 4  # so viele spielt er vor
SCHRITT, LANGSAMST, SCHNELLST = 1.15, 0.65, 1.6
PAUSE_S = 0.14  # zwischen zwei Sätzen in einem Stück ("Ja. Das mache ich."): Piper hängt sie sonst ohne Atem aneinander


@dataclass(frozen=True)
class Stimme:
    kennung: str
    name: str
    wer: str = ""  # "m", "w" oder unbekannt
    mb: int = 0  # Grösse des Downloads, gerundet
    name_en: str = ""
    sprecher: str = ""  # Modelle mit mehreren Sprechern oder Stimmungen: welche

    @property
    def art(self) -> str:
        return self.kennung.partition(":")[0]

    @property
    def was(self) -> str:
        return self.kennung.partition(":")[2]

    def heisst(self) -> str:
        return self.name_en if self.name_en and texte.sprache() == "en" else self.name


# Was er zum Laden vorschlägt: nur Piper-Stimmen, deren Aufnahmen frei sind (CC0, gemeinfrei, CC BY-SA). Die Lizenz steht je Stimme in ihrer MODEL_CARD
# (hier ohne Netz notiert, ebenso die Grössen: Gültig ist nur, was dort steht).
# Andere Piper-Stimmen gehen auch, wenn die beiden Dateien im Ordner "piper" liegen; vorgeschlagen werden sie nicht (lessac, ryan, pavoque: nicht frei)
KATALOG = {
    "de": (Stimme("piper:de_DE-thorsten-high", "Thorsten", "m", 114),  # CC0
           Stimme("piper:de_DE-kerstin-low", "Kerstin", "w", 63),  # CC0; 16 kHz, klingt etwas dumpfer
           Stimme("piper:de_DE-thorsten_emotional-medium", "Thorsten munter", "m", 77, "Thorsten cheerful", "amused")),  # CC0
    "en": (Stimme("piper:en_GB-northern_english_male-medium", "Brite", "m", 63, "Brit"),  # CC BY-SA 4.0
           Stimme("piper:en_US-ljspeech-high", "Linda", "w", 114)),  # gemeinfrei
}
_BEKANNT = {s.kennung: s for reihe in KATALOG.values() for s in reihe}
_WER = {**dict.fromkeys("hedda katja zira hazel susan jenny aria kerstin ramona eva_k amy lessac alba cori jenny_dioco kristin kathleen ljspeech hfc_female kore".split(), "w"),
        **dict.fromkeys("stefan karsten conrad david mark george guy ryan thorsten thorsten_emotional karlsson pavoque alan joe john norman bryce danny hfc_male northern_english_male algenib".split(), "m")}


def benenne(kennung: str) -> Stimme:
    """Die Stimme zu einer Kennung, auch zu einer Datei, die der Nutzer selbst hingelegt hat."""
    if kennung in _BEKANNT:
        return _BEKANNT[kennung]
    if kennung == "windows:":  # die Standardstimme von Windows, vielleicht in einer anderen Sprache
        return Stimme(kennung, "Windows")
    art, _, was = kennung.partition(":")
    kern = was.split("-")[1] if art == "piper" and was.count("-") >= 2 else was.split(" ")[0]
    name = kern.replace("_", " ").title()
    return Stimme(kennung, f"{name} ({'Google' if art == 'google' else 'Windows'})" if art != "piper" else name, _WER.get(kern.lower(), ""))


def sprecher_nr(pfad, kennung: str) -> int | None:
    """Welcher Sprecher in einem Modell mit mehreren; None: Es hat nur einen, oder es ist gleich."""
    if not (wer := benenne(kennung).sprecher):
        return None
    try:
        return int(json.loads(pfad.with_name(pfad.name + ".json").read_text(encoding="utf-8"))["speaker_id_map"][wer])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# -- Was eine Stimme bekommt --------------------------------------------------------------------------------------------------------------------
# Schweizer Schreibung für das Ohr: nur, wo vor "ss" ein langer Selbstlaut steht. Nach au, ei, eu und ie klingt beides gleich, "Masse" und "Busse" gibt es wirklich
_LANG = re.compile(r"(?:(?<=gro)|(?<=grö)|(?<=gru)|(?<=grü)|(?<=sü)|(?<=blo)|(?<=blö)|(?<=sto)|(?<=stö)|(?<=spa)|(?<=gemä)|(?<=gefä)|(?<=\bausma)|(?<=\bverga)|(?<=\bbesa))ss|(?<=stra)ss(?=e|b)|(?<=strä)ss(?=chen)|"
                   r"(?<=fu)ss(?!el)|(?<=fü)ss(?=e|ig|chen)|(?<=spä)ss(?=e|chen)|(?<=mä)ss(?=ig)|(?<=\bma)ss(?=\b|es\b|nahm|stab|stäb|geb|geschneider|halten)|(?:(?<=\bsa)|(?<=\ba))ss(?=\b|en\b)", re.I)
_KURZFORM = {"de": (("z. ?B", "zum Beispiel"), ("d. ?h", "das heisst"), ("u. ?a", "unter anderem"), ("bzw", "beziehungsweise"), ("ca", "circa"), ("evtl", "eventuell"), ("inkl", "inklusive"),
                    ("vgl", "vergleiche"), ("Nr", "Nummer"), ("St", "Sankt"), ("Dr", "Doktor"), ("Prof", "Professor"), ("usw", "und so weiter")),
             "en": (("e. ?g", "for example"), ("i. ?e", "that is"), ("approx", "approximately"), ("vs", "versus"), ("Mr", "Mister"), ("Mrs", "Missis"), ("Dr", "Doctor"))}
_KURZ_RE = {sp: [(re.compile(rf"(?<![\w.]){kurz.replace('.', '[.]')}\.(?=\s+(\S)|$|[,;)])", 0 if kurz[0].isupper() else re.I), lang) for kurz, lang in reihe] for sp, reihe in _KURZFORM.items()}
_KOMMAZAHL = re.compile(r"(?<![\d.,\w])(\d+)\.(\d{1,2}|\d{4,}|(?<=\b0\.)\d{3})(?![\d.\w]|\s*Uhr\b)")
# "am 22.12", "Kapitel 3.2", "Python 3.12": keine Kommazahl
_KEIN_KOMMA = re.compile(r"(?:\b(?:am|vom|bis|zum|ab|den|Version|Fassung|Kapitel|Abschnitt|Aufgabe|Übung|Satz|Definition|Lemma|Teil|Nummer|Abbildung|Figur|Tabelle|Python|Windows))\s+$", re.I)
TEILE = re.compile(r"(?<=[.!?…])(?<!\d\.)(?<!\b\w\.)\s+(?=[\"«„“(]?[A-ZÄÖÜ0-9])")


def _ausgeschrieben(lang: str):
    """"usw." am Ende des Satzes: Der Punkt bleibt, sonst redet er ohne Pause weiter."""
    return lambda m: lang + ("." if lang.endswith("weiter") and (m.end() == len(m.string) or (m[1] or "").isupper()) else "")


def fuers_ohr(text: str, sprache: str) -> str:
    """Der Satz, wie ihn Piper und Windows bekommen. Blase, Tafel und Protokoll behalten den richtigen."""
    de = sprache != "en"
    text = re.sub(r"(?<=\d)['’](?=\d{3}\b)", "", re.sub(r"^\s*[-*•]\s+", "", text))  # 1'000
    text = re.sub(r"(?<=\d)\s?–\s?(?=\d)", " bis " if de else " to ", text)
    text = re.sub(r"\s+[–—-]\s+(?!\d)|\s*[–—]\s*|\s*(?:→|=>|->)\s*", ", ", text)
    text = re.sub(r"\s*\(([^()]{3,})\)(?=\s*([.!?,;:]|$)?)", lambda m: f", {m[1]}" + ("," if m[2] is None else ""), text)
    for muster, lang in _KURZ_RE["de" if de else "en"]:
        text = muster.sub(_ausgeschrieben(lang), text)
    if de:
        text = _KOMMAZAHL.sub(lambda m: m[0] if _KEIN_KOMMA.search(m.string[:m.start()]) else f"{m[1]},{m[2]}", text)
        text = scharf(text)
    text = re.sub(r"[«»„“”]", "", re.sub(r"\s+&\s+", " und " if de else " and ", text))
    text = re.sub(r"([:;!?])\s*,", r"\1", re.sub(r"(?:,\s*)+,", ",", text))
    return klang(re.sub(r"\s+([,.;:!?])(?=\s|$)", r"\1", text).lstrip(", "), sprache)


def scharf(text: str) -> str:
    """"Grosse Strasse" mit scharfem S: So spricht eine deutsche Stimme den Selbstlaut davor lang."""
    return _LANG.sub(lambda m: "ß" if m[0] == "ss" else m[0], text)


def absaetze(text: str) -> str:
    """Eine Überschrift oder ein Punkt einer Liste ohne Satzzeichen ist auch ein Satz: Sonst liest er alles in einem Atem. Ein Umbruch mitten im Satz (PDF) bleibt einer."""
    return re.sub(r"(?<=[^\s.!?…:;,])[ \t]*\n(?=\s*\n|\s*(?:[-*•]|\d{1,2}[.)])\s)", ".\n", text) if "\n" in text else text


def _wav(roh: bytes):
    import numpy as np
    with wave.open(io.BytesIO(roh)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2"), w.getframerate()


def piper_ton(stimme, text: str, tempo: float = 1.0, sprecher: int | None = None):
    """(Ton, Rate). Satz für Satz wie Piper selbst, aber mit einer kurzen Pause dazwischen."""
    import numpy as np
    neu, mehr = hasattr(stimme, "synthesize_wav"), {}
    if tempo != 1.0:
        mehr["length_scale"] = round((getattr(getattr(stimme, "config", None), "length_scale", None) or 1.0) / tempo, 3)
    if sprecher is not None:
        mehr["speaker_id"] = sprecher
    if neu and mehr:  # piper-tts ab 1.3
        try:
            from piper import SynthesisConfig
            mehr = {"syn_config": SynthesisConfig(**mehr)}
        except (ImportError, TypeError) as e:  # eine Fassung, die es anders nennt: lieber im gewohnten Tempo als mit der Windows-Stimme
            print(T("kon.stimme_fehler", weg="Piper", fehler=e), flush=True)
            mehr = {}
    toene, rate = [], 22050
    for teil in TEILE.split(text):
        puffer = io.BytesIO()
        with wave.open(puffer, "wb") as w:
            (stimme.synthesize_wav if neu else stimme.synthesize)(teil, w, **mehr)
        ton, rate = _wav(puffer.getvalue())
        toene += [np.zeros(int(rate * PAUSE_S), np.int16), ton] if toene else [ton]
    return (np.concatenate(toene) if len(toene) > 1 else toene[0]), rate


# -- Die Stimmen von Windows ----------------------------------------------------------------------------------------------------------------------
# Die alten ("Hedda Desktop") kennt jedes Programm, die neueren ("Katja", "Stefan") stehen an einem zweiten Ort. Die natürlichen Stimmen der Sprachausgabe
# von Windows 11 gibt Windows anderen Programmen nicht; steht doch eine da ("Natural"), kommt sie zuerst
NEUERE = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"


def _neuere():
    import comtypes.client
    ort = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
    ort.SetId(NEUERE, False)
    return ort.EnumerateTokens()


def windows_marken(sapi, lcids, woerter, auch_neuere: bool = True, wer: str = "") -> list[tuple[Stimme, object]]:
    """Die Windows-Stimmen einer Sprache, die beste zuerst: natürliche, dann die alten (sicher), dann die neueren; darin zuerst, wer passt."""
    aus = []
    for alt, quelle in ((True, sapi.GetVoices), (False, _neuere))[:2 if auch_neuere else 1]:
        try:
            marken = list(quelle())
        except Exception:
            if alt:
                raise
            continue
        for s in marken:
            wie = str(s.GetDescription() or "")
            sprachen = str(s.GetAttribute("Language") or "").lower().split(";")  # Windows nennt LCIDs in Hex: 407, 807, c07
            if not (any(x.strip() in lcids for x in sprachen) or any(w in wie.lower() for w in woerter)):
                continue
            name = re.sub(r"^Microsoft\s+", "", wie.split(" - ")[0]).strip() or wie
            try:
                g = {"male": "m", "female": "w"}.get(str(s.GetAttribute("Gender") or "").lower(), "")
            except Exception:
                g = _WER.get(name.split(" ")[0].lower(), "")
            aus.append(((not re.search(r"natural", wie, re.I), not alt, bool(wer) and g != wer, len(aus)), Stimme(f"windows:{name}", f"{name.split(' ')[0]} (Windows)", g), s))
    return [(st, s) for _, st, s in sorted(aus, key=lambda x: x[0])]


def windows_marke(sapi, lcids, woerter, auch_neuere: bool = False, name: str = "", wer: str = ""):
    """Die Marke für SpVoice.Voice, None: keine Stimme in dieser Sprache."""
    alle = windows_marken(sapi, lcids, woerter, auch_neuere, wer)
    return next((s for st, s in alle if name and st.was == name), alle[0][1] if alle else None)


def windows_liste(sprache: str) -> list[Stimme]:
    """Für die Hörprobe, in einem eigenen Faden: COM verlangt es, und hängt Windows, wartet hier niemand lange."""
    from .mund import SAPI_SPRACHEN
    aus: list[Stimme] = []

    def suche():
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            gesehen: set[str] = set()
            for st, _ in windows_marken(comtypes.client.CreateObject("SAPI.SpVoice"), *SAPI_SPRACHEN[sprache]):
                if st.name not in gesehen:  # "David Desktop" und "David" sind dieselbe
                    gesehen.add(st.name)
                    aus.append(st)
        except Exception:  # kein Windows, oder die Sprachausgabe fehlt
            pass
    f = threading.Thread(target=suche, daemon=True)
    f.start()
    f.join(4)
    return list(aus)


def windows_tempo(tempo: float) -> int:
    """SAPI zählt von -10 (ein Drittel) bis 10 (dreimal so schnell)."""
    return max(-10, min(10, round(10 * math.log(tempo) / math.log(3))))


# -- Einstellungen ----------------------------------------------------------------------------------------------------------------------------------
def tempo_aus(wert) -> float:
    try:
        return min(max(float(str(wert).replace(",", ".")), LANGSAMST), SCHNELLST)
    except ValueError:
        return 1.0


def anschliessen(mund, k) -> None:
    """Der Mund fragt bei jedem Satz hier nach, was gewählt ist: eine Zeile in den Einstellungen, kein Suchen."""
    mund.wahl = lambda sprache: str(k["mund"].get(f"stimme_{sprache}") or "")
    mund.tempo = lambda: tempo_aus(k["mund"].get("tempo") or 1)
    mund.laut = lambda: konfigmodul.lautstaerke(k)


def wer_ist(kennung: str) -> str:
    return benenne(kennung).wer if kennung else ""


def nach_dem_start(d, warte_s: float = 15.0) -> None:
    """Ins Protokoll, womit er spricht, und die Stimme der anderen Sprache schon laden, wenn es ruhig ist: Sonst wartet der erste englische Satz eine Sekunde."""
    andere = "de" if texte.grundsprache() == "en" else "en"

    def los():
        try:
            stimmen = {}
            for sp in ("de", "en"):
                with texte.in_sprache(sp):
                    stimmen[sp] = d.mund.welche()
            d.protokoll.schreibe("stimme", **stimmen, tempo=d.mund.tempo())
            time.sleep(warte_s)
            from .speicher import GUT, messe
            with texte.in_sprache(andere):
                if d.mund.an and messe().ram == GUT and d.mund.kennung().startswith("piper:"):
                    d.mund.piper_vorladen()
        except Exception as e:  # nur ein Vorsprung
            d.protokoll.schreibe("fehler_stimme", grund=repr(e)[:200])
    threading.Thread(target=los, daemon=True).start()


# -- Was der Nutzer dazu sagt -------------------------------------------------------------------------------------------------------------------------
# Was Claude auf Wunsch selbst umstellen darf, wenn der Nutzer es umschreibt (werkzeuge.UMSTELLEN)
SAETZE = {"Lass mich andere Stimmen hören": "Let me hear other voices", "Nimm eine Frauenstimme": "Use a female voice", "Nimm eine Männerstimme": "Use a male voice",
          "Sprich langsamer": "Speak slower", "Sprich schneller": "Speak faster", "Sprich in normalem Tempo": "Speak at normal speed"}
_STIMME = re.compile(r"(?:stimmen?|voices?)$")
_ANDERE = re.compile(r"(?:ander|verschieden|weiter|neu|besser|schöner|natürlicher)(?:e|en|er|es)|(?:an)?other|different|new|better|nicer")
_DEINE = re.compile(r"deine[rn]?|your|du|you")
_FRAU = re.compile(r"\b(?:frauen\s?stimmen?|weibliche[nr]?\s+stimmen?|stimme\s+(?:einer|von\s+einer)\s+frau|(?:female|women|woman|woman\s?s)\s+voices?)\b")
_MANN = re.compile(r"\b(?:männer\s?stimmen?|männliche[nr]?\s+stimmen?|stimme\s+(?:eines|von\s+einem)\s+mann(?:es|s)?|(?:male|men|man|man\s?s)\s+voices?)\b")
_WIE_WER = re.compile(r"^(?:sprich|rede|klinge?|speak|talk|sound)\s+(?:wie|als|like|as)\s+(?:(?:eine?|a)\s+)?(?:(?P<w>frau|woman)|(?P<m>mann|man))$")
_SPRACHE = {**dict.fromkeys("englische englischen englischer english".split(), "en"), **dict.fromkeys("deutsche deutschen deutscher german".split(), "de")}
_HOEREN = frozenset("hören anhören vorspielen spiel spiele hear listen play".split())
_WECHSELN = frozenset("ändern ändere änder wechseln wechsle wechsel umstellen auswählen aussuchen tauschen tausche change switch choose pick select".split())
# Nur solche Wörter dürfen daneben stehen; bleibt eines übrig ("im Video", "aufnehmen", "zum Klimawandel"), ist ein Auftrag gemeint
_DARF = _HOEREN | _WECHSELN | frozenset("""lass lasse mich uns mir ich du dir deine deiner deinen die der das eine einer einen ein paar zeig zeige gib nimm nehme benutz benutze verwende nutze nehmen benutzen probier probiere teste
sprich rede sprechen reden mit von hast hättest gibt es bei kennst welche welchen was für will möchte hätte brauche vor an aus um haben wählen kannst könntest kann könnte man wie auch noch eigentlich denn gern wieder alle ab
let me i you your a an the some all with use take try give show do does have has are there which what can could would like want to need speak talk sound using out over how any""".split())
_WELCHE = re.compile(r"^(?:(?:welche|was\s+für\s+eine)\s+(?:deutsche\s+|englische\s+)?stimme\s+(?:hast|benutzt|nutzt|nimmst|verwendest)\s+du(?:\s+(?:da|gerade|eigentlich|denn))*|mit\s+welcher\s+stimme\s+(?:sprichst|redest)\s+du(?:\s+(?:gerade|eigentlich))*|"
                     r"(?:which|what)\s+voice\s+(?:are\s+you\s+using|do\s+you\s+(?:use|have))(?:\s+(?:right\s+)?now)?)$")
_WAS_TEMPO = r"(?P<{0}>langsamer|langsam|gemächlicher|schneller|schnell|zügiger|slower|more\s+slowly|slowly|faster|quicker|more\s+quickly|(?:wieder\s+)?normal\s+schnell|in\s+normalem\s+tempo|(?:at\s+)?(?:a\s+)?normal\s+(?:speed|pace))"
_ETWAS = r"(?:(?:etwas|ein\s+(?:bisschen|wenig)|bisschen|noch|ab|immer|wieder|(?P<{0}>viel|deutlich|much|a\s+lot)|a\s+bit|a\s+little|even)\s+)*"
_REDE = r"(?:sprich|sprech|spreche|sprechen(?:\s+sie)?|rede?|reden|lies|speak|talk|read)"
_TEMPO = tuple(re.compile(m) for m in (
    rf"^{_REDE}\s+{_ETWAS.format('v')}{_WAS_TEMPO.format('t')}(?:\s+(?:vor|mit\s+mir|to\s+me|again))?$",
    rf"^(?:(?:kannst|könntest)\s+du|can\s+you|could\s+you)\s+(?:(?:speak|talk|read)\s+)?{_ETWAS.format('v')}{_WAS_TEMPO.format('t')}(?:\s+(?:sprechen|reden|vorlesen))?$",
    rf"^{_ETWAS.format('v')}{_WAS_TEMPO.format('t')}\s+(?:sprechen|reden|vorlesen)$"))
_ZU = re.compile(r"^(?:du\s+(?:sprichst|redest)\s+(?:(?P<v>viel)\s+|mir\s+|etwas\s+|ein\s+bisschen\s+)*zu\s+(?P<a>schnell|langsam)|(?:sprich|rede?|redest|sprechen|reden)\s+(?:doch\s+)?nicht\s+so\s+(?P<b>schnell|langsam)|nicht\s+so\s+(?P<c>schnell|langsam)\s+(?:sprechen|reden)|"
                 r"you(?:\s+a|\s?)re\s+(?:talking|speaking)\s+(?:(?P<w>way|much)\s+|a\s+bit\s+)?too\s+(?P<d>fast|slow|quickly|slowly)|(?:don\s?t|do\s+not)\s+(?:talk|speak)\s+so\s+(?P<e>fast|slow|quickly|slowly))$")
_NIMM = re.compile(r"^(?:(?:nimm|benutze?|verwende|nutze?|use|take)\s+(?:wieder\s+|again\s+)?(?:(?:die|the)\s+)?(?:stimme|voice)\s+(?:von\s+|of\s+)?(?P<a>[^\W\d_]{3,20}(?:\s+(?:munter|cheerful))?)|(?:nimm|benutze?|use)\s+(?P<b>[^\W\d_]{3,20}(?:\s+(?:munter|cheerful))?)\s+(?:als|as\s+(?:the|your))\s*(?:stimme|voice)|"
                   r"(?:sprich|rede|speak)\s+(?:wieder\s+)?(?:mit\s+der\s+stimme\s+von|wie|with\s+the\s+voice\s+of)\s+(?P<c>thorsten(?:\s+munter)?|kerstin|linda|katja|stefan|hedda|zira|david|mark))$")
_ALTE = re.compile(r"^(?:(?:nimm|benutze?|use|go\s+back\s+to|back\s+to|zurück\s+zu)\s+)(?:wieder\s+)?(?:deine[r]?|die|der|your|the)\s+(?:alte[n]?|normale[n]?|übliche[n]?|vorherige[n]?|old|normal|usual|previous)\s+(?:stimme|voice)(?:\s+(?:wieder|again))?$")
_KEIN_NAME = frozenset("auf ab weg an aus raus heraus runter herunter leiser lauter wieder und oder lied video chor file off out up down from louder quieter for eines einer memo memos recorder mail chat input control assistant typing note message search".split())
_LADEN = re.compile(r"^(?:lade?|hol|hole|download|load|get)\s+(?:mir\s+)?(?:die\s+|the\s+)?(?:stimmen?|voices?)\s+(?P<n>.+?)(?P<nimm>\s+(?:und|and)\s+(?:nimm|use)\s+(?:sie|ihn|it))?(?:\s+(?:herunter|runter))?$")
KEHRT = {"schnell": "langsamer", "fast": "langsamer", "quickly": "langsamer"}


def _katalog(namen: str) -> list[Stimme]:
    """"Kerstin und Thorsten munter": die Stimmen zu den Namen; leer, sobald einer keiner ist."""
    aus = []
    for name in re.split(r"\s+(?:und|and)\s+", namen.strip()):
        treffer = next((s for s in _BEKANNT.values() if name in (s.name.lower(), s.name_en.lower())), None)
        if treffer is None:
            return []
        aus.append(treffer)
    return aus


def _wie_schnell(t: str) -> str:
    if m := next((m for muster in _TEMPO if (m := muster.match(t))), None):
        wort = m["t"]
        return "normal" if "normal" in wort else ("viel " if m["v"] else "") + ("langsamer" if wort.startswith(("langsam", "gemächlich", "slow", "more slowly")) else "schneller")
    if m := _ZU.match(t):
        return ("viel " if m["v"] or m["w"] else "") + KEHRT.get(next(m[g] for g in "abcde" if m[g]), "schneller")
    return ""


def verstanden(t: str) -> tuple[str, ...] | None:
    """Was ein ganzer Satz über seine Stimme will; None: nichts, dann geht er weiter wie bisher. t: norm(text) ohne Füllwörter.
    ("tempo", wie), ("hoeren", Sprache oder ""), ("frau" | "mann", Sprache oder ""), ("nimm", Name), ("lade", Kennungen, "nimm" oder ""), ("welche",)."""
    worte = t.split()
    if not 2 <= len(worte) <= 12:
        return None
    if wie := _wie_schnell(t):  # "Schneller!" allein gilt weiter dem Auftrag
        return "tempo", wie
    if _WELCHE.match(t):
        return ("welche",)
    if m := _WIE_WER.match(t):
        return ("frau" if m["w"] else "mann"), ""
    if _ALTE.match(t):
        return "nimm", ""
    if (m := _NIMM.match(t)) and not _KEIN_NAME & set((name := next(g for g in m.groups() if g)).split()):
        return "nimm", name
    if (m := _LADEN.match(t)) and (reihe := _katalog(m["n"])):
        return "lade", ",".join(s.kennung for s in reihe), "nimm" if m["nimm"] else ""
    if worte[0] in ("es", "there"):  # "Es gibt andere Stimmen": eine Bemerkung
        return None
    sprache = next((_SPRACHE[w] for w in worte if w in _SPRACHE), "")  # sonst die, in der er gerade spricht (Stimmwahl._welche_sprache)
    for wer, muster in (("frau", _FRAU), ("mann", _MANN)):
        if (m := muster.search(t)) and all(w in _DARF or w in _SPRACHE or _ANDERE.fullmatch(w) for w in (t[:m.start()] + t[m.end():]).split()):
            return ("hoeren", sprache) if _HOEREN & set(worte) else (wer, sprache)
    rest = [w for w in worte if not _STIMME.match(w)]
    if len(rest) != len(worte) - 1 or not all(w in _DARF or w in _SPRACHE or _ANDERE.fullmatch(w) for w in rest):
        return None
    andere, deine, wechseln = any(_ANDERE.fullmatch(w) for w in rest), any(_DEINE.fullmatch(w) for w in rest), bool(_WECHSELN & set(rest))
    hoeren, mehrere = bool(_HOEREN & set(rest)), bool({"stimmen", "voices"} & set(worte))
    gemeint = andere or deine and (wechseln or hoeren or mehrere) or len(rest) <= 2 and (wechseln or hoeren and mehrere) or len(rest) > 1 and any(w in _SPRACHE for w in rest) \
        or mehrere and worte[0] in ("welche", "which", "what") and {"gibt", "are"} & set(rest)
    return ("hoeren", sprache) if gemeint else None


def ohne_taste(teile: tuple) -> bool:
    """Hören, langsamer sprechen und eine andere Stimme von diesem PC: harmlos und gleich wieder anders. Laden und Stummschalten brauchen mehr."""
    return bool(teile) and teile[0] in ("hoeren", "tempo", "welche", "nimm", "frau", "mann")


# -- Hören und wählen ---------------------------------------------------------------------------------------------------------------------------------
_ZAHL = {**dict.fromkeys("erste eins 1 first".split(), 1), **dict.fromkeys("zweite zwei zwo 2 second two".split(), 2), **dict.fromkeys("dritte drei 3 third three".split(), 3),
         **dict.fromkeys("vierte vier 4 fourth four".split(), 4), **dict.fromkeys("letzte last".split(), -1)}
_WAHL_DARF = frozenset("""nimm ich nehme will möchte hätte gern gerne die den das der stimme nummer ja jo ok okay gut dann also lieber doch bitte mal gefällt mir am besten besser ist klingt finde bleib bei ab jetzt als deine
use take i ll d want like the voice number one please is sounds best better nice yes yeah let s go with would prefer""".split())
_NOCH = frozenset("nochmal nochmals wiederhole wiederhol again repeat replay".split())
_DIESE = re.compile(r"^(?:(?:ja|nimm|genau|yes|use|take|i\s+like)\s+)*(?:die|diese|die\s+da|diese\s+da|this|that|this\s+one|that\s+one)(?:\s+(?:stimme|hier|nehme\s+ich|will\s+ich|gefällt\s+mir|ist\s+(?:gut|super|perfekt)|passt|bitte|please|voice|is\s+(?:good|great|perfect)))*$")
_BLEIB = re.compile(r"^(?:(?:nein|ne|no|ach|nee)\s+)*(?:bleib(?:e)?\s+(?:lieber\s+|doch\s+|bitte\s+)*(?:bei\s+(?:deiner|der|dieser)(?:\s+(?:alten|jetzigen|bisherigen))?(?:\s+stimme)?|so|wie\s+du\s+bist)|behalte?\s+(?:deine|die\s+(?:alte|jetzige))(?:\s+stimme)?|keine(?:\s+(?:davon|von\s+(?:denen|beiden)))?|lass\s+(?:es|mal|sie)(?:\s+so)?|"
                    r"(?:deine|die\s+(?:alte|jetzige))(?:\s+(?:stimme|ist\s+(?:besser|am\s+besten)))*|(?:keep|stay\s+with|stick\s+with)\s+(?:yours|your\s+(?:old\s+|current\s+)?(?:voice|one)|the\s+(?:old|current)\s+one|it)|none(?:\s+of\s+(?:them|those))?|nein(?:\s+danke)?|no(?:\s+(?:thanks|thank\s+you))?|vergiss\s+es|egal|danke|never\s?mind|thanks)$")
_LADE_SIE = re.compile(r"^(?:ja\s+|yes\s+|ok\s+|okay\s+)*(?:bitte\s+|please\s+)?(?:lade?|hol|hole|download|load|get)\s+(?:sie|die|beide|alle|es|ihn|it|them|both|die\s+anderen?|the\s+others?)(?:\s+(?:beide|alle|bitte|mal|dazu|herunter|runter|please))*$")


def antwort(t: str, liste: list[Stimme], ladbar: list[Stimme], spielt: bool) -> tuple | None:
    """Was ein Satz nach der Hörprobe meint: ("nr", i), ("diese",), ("bleib",), ("nochmals", i oder 0), ("laden", [Stimmen]), ("ja",), None: etwas anderes. t: norm(text)."""
    if t in ("ja", "ok", "okay", "gut", "ja gerne", "ja bitte", "yes", "yes please"):  # ja, aber welche?
        return ("ja",)
    if _LADE_SIE.match(t):
        return ("laden", ladbar) if ladbar else None
    if (m := re.match(r"^(?:ja\s+)?(?:lade?|hol|download|get)\s+(.+)$", t)) and (reihe := [s for s in _katalog(m[1]) if s in ladbar]):
        return "laden", reihe
    if _BLEIB.match(t):
        return ("bleib",)
    if _DIESE.match(t):  # nach dem Vorspielen sagt "die" nicht mehr, welche: nochmals fragen
        return ("diese",) if spielt else ("ja",)
    worte = [re.sub(r"^(erst|zweit|dritt|viert|letzt)e[nrs]?$", r"\1e", w) for w in re.split(r"\s+(?:als|than)\s+", t)[0].split()]  # "Die zweite klingt besser als die erste"
    if not 1 <= len(worte) <= 9:
        return None
    noch, worte = bool(_NOCH & set(worte)) or worte[-2:] == ["once", "more"], [w for w in worte if w not in _NOCH and w not in ("once", "more", "spiel", "spiele", "vor", "play")]
    zahlen = [w for w in worte if w in _ZAHL] or [w for w in worte if w == "one" and len(worte) <= 3]
    if len(zahlen) == 1 and all(w in _WAHL_DARF or w in _ZAHL for w in worte):
        n = _ZAHL.get(zahlen[0], 1)
        return ("nochmals" if noch else "nr"), len(liste) if n < 0 else n
    if noch and all(w in _WAHL_DARF or w in ("sie", "alle", "beide", "them", "all", "it") for w in worte):
        return "nochmals", 0
    rest = " ".join(worte)
    for i, s in sorted(enumerate(liste, 1), key=lambda x: -len(x[1].name)):
        for name in {re.sub(r"\s*\(.*", "", n).lower() for n in (s.name, s.name_en) if n}:
            if re.search(rf"\b{re.escape(name)}\b", rest) and all(w in _WAHL_DARF for w in re.sub(rf"\b{re.escape(name)}\b", " ", rest).split()):
                return "nr", i
    wer = {w: "w" for w in ("frau", "frauenstimme", "weibliche", "woman", "female", "lady")} | {w: "m" for w in ("mann", "männerstimme", "männliche", "man", "male")}
    if (wen := [w for w in worte if w in wer]) and len(wen) == 1 and all(w in _WAHL_DARF or w in wer for w in worte):
        return ("nr", next(iter(p), 0)) if (p := [i for i, s in enumerate(liste, 1) if s.wer == wer[wen[0]]]) and len(p) == 1 else None
    return None


def piper_geht() -> bool:
    return importlib.util.find_spec("piper") is not None


def vorhanden(mund, sprache: str) -> list[Stimme]:
    """Was auf diesem PC in dieser Sprache geht, die jetzige zuerst."""
    with texte.in_sprache(sprache):
        jetzt, alle = mund.kennung(), []
        if mund.schluessel:
            alle += [f"google:{mund.stimme.rpartition('-')[2] or 'Algenib'}", "google:Kore"]
        ordner = getattr(mund.piper_modell, "parent", None)
        if ordner is not None and piper_geht():
            alle += [f"piper:{p.stem}" for p in sorted(ordner.glob(f"{sprache}_*.onnx"), key=lambda p: (f"piper:{p.stem}" not in _BEKANNT, p.stem)) if mund.piper_ganz(p)]
    fenster = windows_liste(sprache)
    if jetzt == "windows:" and fenster:
        jetzt = fenster[0].kennung
    kennt = {s.kennung: s for s in fenster}
    return [kennt.get(x) or benenne(x) for x in dict.fromkeys([jetzt, *alle, *kennt])]


def zum_vorspielen(da: list[Stimme]) -> list[Stimme]:
    """Höchstens vier, die jetzige zuerst. Die gewöhnlichen Windows-Stimmen klingen alle ähnlich nach Computer: nur, wenn sonst eine Frau oder ein Mann fehlt."""
    einfach = [s for s in da[1:] if s.art == "windows" and "natural" not in s.was.lower()]
    vorn = [s for s in da if s not in einfach]
    for wer in "wm":
        if not any(s.wer == wer for s in vorn) and (dazu := next((s for s in einfach if s.wer == wer), None)):
            vorn = [*vorn[:HOECHSTENS - 1], dazu]
    return vorn[:HOECHSTENS] if len(vorn) > 1 else [*vorn, *einfach][:2]


def ladbar(sprache: str, da: list[Stimme]) -> list[Stimme]:
    hier = {s.kennung for s in da}
    return [s for s in KATALOG[sprache] if s.kennung not in hier][:2]


def fuer(d) -> Stimmwahl:
    """Eine je Hauptprogramm, gebaut beim ersten Gebrauch."""
    if getattr(d, "_stimmwahl", None) is None:
        d._stimmwahl = Stimmwahl(d)
    return d._stimmwahl


class Stimmwahl:
    def __init__(self, d):
        self.d = d
        self.liste: list[Stimme] = []  # was er eben vorgespielt hat; leer: Es ist nichts zu wählen
        self.ladbar: list[Stimme] = []
        self.sprache, self.dran, self.gefragt, self.bis, self._stopps = "de", 0, False, 0.0, 0
        self._google_gesagt = self._laedt = False

    # -- ein Satz -----------------------------------------------------------------------------------------------------------------------------------
    def fragt(self, text: str) -> bool:
        """Für "Hör frei zu" (Dirigent._fenster): Wartet er nach einer Hörprobe auf die Wahl, und ist dieser Satz klar eine? Liest nur. Beginnen kann eine Hörprobe nur mit seinem Namen, der Taste oder einem Klick."""
        from .weiche import norm, ohne_weckwort
        return bool(self.liste) and time.monotonic() <= self.bis and antwort(norm(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text), self.liste, self.ladbar, not self.gefragt) is not None

    def nimmt(self, text: str, mit_taste: bool) -> bool:
        """Vom Alltag, vor allem anderen: "Die zweite" nach der Hörprobe. Jeder andere Satz an ihn beendet die Wahl und geht seinen gewohnten Weg."""
        if not self.liste:
            return False
        d = self.d
        if time.monotonic() > self.bis or getattr(d, "_stopps", 0) != self._stopps:
            self._zu()
            return False
        from .weiche import norm, ohne_weckwort
        was = antwort(norm(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text), self.liste, self.ladbar, not self.gefragt)
        if was is None:
            if mit_taste or getattr(d, "_mit_weckwort", False):
                self._zu()
            return False
        d.alltag._frage_kommt, d.alltag._nur_ja, d.alltag.angebot, d.alltag.frage_bis, d._wach_bis = False, False, None, 0.0, 0
        if was[0] == "bleib" or was[0] == "nr" and was[1] == 1:  # die erste ist die, die er schon hat
            with texte.in_sprache(self.sprache):
                d.antwort(T("stimme.bleibt"))
            self._zu()
        elif was[0] == "laden":
            reihe = was[1]
            self._zu()
            self.lade(reihe)
        elif was[0] == "ja":
            self._frage(kurz=True)
        elif was[0] == "nochmals":
            self._spiele([was[1]] if 1 <= was[1] <= len(self.liste) else range(1, len(self.liste) + 1), nochmals=True)
        elif was[0] == "nr" and not 1 <= was[1] <= len(self.liste):
            self._frage(T("stimme.nur_so_viele", n=len(self.liste)))
        else:
            self.nimm(self.liste[(self.dran or 1) - 1 if was[0] == "diese" else was[1] - 1], self.sprache)
        return True

    @staticmethod
    def _welche_sprache(genannt: str, text: str) -> str:
        """"Let me hear other voices" meint die englischen, auch wenn er sonst deutsch spricht."""
        return genannt or ("en" if re.search(r"\bvoices?\b|\b(?:speak|talk|sound)\b", text, re.I) else texte.sprache())

    def befehl(self, b) -> bool:
        """Ein fester Satz über seine Stimme (weiche: Art "stimme", ausser "an" und "aus")."""
        d, (was, *rest) = self.d, b.teile
        if d.beschaeftigt() and was not in ("tempo", "welche"):  # erst fertig arbeiten oder erklären, dann vorspielen
            from .wichtig import FREI, WIE
            d.alltag.vormerken(b.text, FREI if getattr(d, "_satz_frei", False) else WIE if getattr(d, "_mit_taste_jetzt", False) is True else False, bejaht=d.alltag.bejaht)
            d.blase(T("blase.vorgemerkt", satz=b.text[:80]))
            return True
        if was == "tempo":
            self.tempo(rest[0])
        elif was == "welche":
            d.antwort(T("stimme.welche_jetzt", name=vorhanden(d.mund, texte.sprache())[0].heisst()))
        elif was == "hoeren":
            self.hoeren(self._welche_sprache(rest[0], b.text))
        elif was in ("frau", "mann"):
            self.wer("w" if was == "frau" else "m", self._welche_sprache(rest[0], b.text))
        elif was == "nimm":
            self.nimm_namen(rest[0])
        elif was == "lade":
            self.lade([_BEKANNT[x] for x in rest[0].split(",")], bool(rest[1]))
        return True

    # -- was sie tun --------------------------------------------------------------------------------------------------------------------------------
    def _merke(self, name: str, wert: str) -> None:
        self.d.k["mund"][name] = wert
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "mund", name, wert)
        self.d.protokoll.schreibe("einstellung", art=name, wert=wert)
        self.d.mund.stimme_neu()

    def tempo(self, wie: str) -> None:
        d, jetzt = self.d, self.d.mund.tempo()
        schritt = SCHRITT ** (2 if wie.startswith("viel") else 1)
        neu = 1.0 if wie == "normal" else tempo_aus(round(jetzt / schritt if wie.endswith("langsamer") else jetzt * schritt, 2))
        satz = T("stimme.grenze" if neu == jetzt and wie != "normal" else f"stimme.{wie.removeprefix('viel ')}")
        if neu != jetzt:
            self._merke("tempo", str(neu))
        (d._zeig_nur if d.beschaeftigt() else d.antwort)(satz)  # mitten in der Erklärung hört man es am nächsten Satz

    def nimm(self, s: Stimme, sprache: str, sagen: bool = True) -> None:
        self._zu()
        self._merke(f"stimme_{sprache}", s.kennung)
        if sagen:
            with texte.in_sprache(sprache):  # mit der neuen Stimme, also in ihrer Sprache
                self.d.antwort(T("stimme.genommen"))

    def nimm_namen(self, name: str) -> None:
        d = self.d
        if not name:
            self._zu()
            self._merke(f"stimme_{texte.sprache()}", "")
            d.antwort(T("stimme.genommen"))
            return
        for sp in sorted(("de", "en"), key=lambda sp: sp != texte.sprache()):
            for s in vorhanden(d.mund, sp):
                if name in {re.sub(r"\s*\(.*", "", n).lower() for n in (s.name, s.name_en) if n}:
                    self.nimm(s, sp)
                    return
        if reihe := _katalog(name):
            self._biete_laden(reihe, nimm=True)
        else:
            d.antwort(T("stimme.unbekannt", name=name.title()))

    def wer(self, wer: str, sprache: str) -> None:
        """"Nimm eine Frauenstimme": die beste, die da ist. Ist es nur eine von Windows, bietet er dazu eine an, die natürlicher klingt."""
        d, da = self.d, vorhanden(self.d.mund, sprache)
        if da and da[0].wer == wer and da[0].art != "windows":
            d.antwort(T("stimme.schon"))
            return
        beste = next((s for s in sorted(da, key=lambda s: ("google", "piper", "windows").index(s.art)) if s.wer == wer), None)
        mehr = [s for s in ladbar(sprache, da) if s.wer == wer] if piper_geht() and (beste is None or beste.art == "windows" and "natural" not in beste.was.lower()) else []
        if beste is not None:
            self.nimm(beste, sprache, sagen=not mehr)
        if mehr:
            self._biete_laden(mehr[:1], nimm=True, davor=T("stimme.genommen") if beste is not None else "")
        elif beste is None:
            d.antwort(T("stimme.keine_andere" if piper_geht() else "stimme.piper_fehlt"))

    def hoeren(self, sprache: str) -> None:
        """Spielt vor, was da ist, und fragt, welche es sein soll."""
        d, m = self.d, self.d.mund
        if m.stumm or not m.an:
            d.alltag._biete("Stimme an", T("stimme.gerade_aus"))
            return
        if not m.schluessel:  # eben erst eingetragen: gilt ohne Neustart
            try:
                from .einrichten import tresor_holen
                m.schluessel = tresor_holen("google")
            except Exception:
                pass
        da = vorhanden(m, sprache)
        self.liste, self.ladbar = zum_vorspielen(da), ladbar(sprache, da) if piper_geht() else []
        self.sprache, self._stopps = sprache, getattr(d, "_stopps", 0)
        if len(self.liste) < 2:
            reihe, self.liste = self.ladbar, []
            if reihe:
                self._biete_laden(reihe, davor=T("stimme.nur_eine"))
            else:
                d.antwort(T("stimme.keine_andere" if piper_geht() else "stimme.piper_fehlt"))
            return
        d.protokoll.schreibe("stimmen", sprache=sprache, da=[s.kennung for s in self.liste])
        self._spiele(range(1, len(self.liste) + 1))

    def _spiele(self, nummern, nochmals: bool = False) -> None:
        d, self.gefragt, self.bis = self.d, False, time.monotonic() + 180
        d._fest_zeile = True
        for i in nummern:
            s = self.liste[i - 1]
            zeile = T("stimme.blase", i=i, n=len(self.liste), name=self._name(i))
            satz = T("stimme.probe", self.sprache, nr=T("stimme.zahlen", self.sprache).split("|")[i - 1])
            print(T("kon.fest", satz=zeile), flush=True)

            def zeige(_, i=i, zeile=zeile):
                self.dran = i
                d.blase(zeile)
            with texte.in_sprache(self.sprache):
                d.mund.sage(satz, zeige=zeige, stimme=s.kennung)
        self._frage(kurz=nochmals)

    def _name(self, i: int) -> str:
        return T("stimme.jetzige", name=self.liste[i - 1].heisst()) if i == 1 else self.liste[i - 1].heisst()

    def _frage(self, davor: str = "", kurz: bool = False) -> None:
        """Was es sonst noch gäbe, und zuletzt die Frage: Dann hört er zu. Jeder Satz hat seine eigene Zeile in der Blase."""
        d = self.d
        zeilen, kurz = [], kurz or bool(davor)
        if not d.mund.schluessel and not self._google_gesagt and not kurz:
            zeilen.append((T("stimme.google"), T("stimme.google_wie")))
            self._google_gesagt = True
        if self.ladbar and not kurz:
            satz = T("stimme.auch", namen=self._namen(self.ladbar), mb=sum(s.mb for s in self.ladbar))
            zeilen.append((satz, satz))
        liste = ", ".join(f"{i} {self._name(i)}" for i in range(1, len(self.liste) + 1))
        zeilen.append((f"{davor} {T('stimme.frage')}".strip(), T("stimme.liste", liste=liste)))
        self.bis = time.monotonic() + 180
        for satz, zeile in zeilen:
            print(T("kon.fest", satz=zeile), flush=True)

            def zeige(_, zeile=zeile):
                d.blase(zeile)
                if zeile == zeilen[-1][1]:
                    self.gefragt, self.bis = True, time.monotonic() + WAHL_S
            d.mund.sage(satz, zeige=zeige)
        d._sprache_zuletzt = texte.sprache()
        a = d.alltag
        a.angebot, a._frage_kommt, a._nur_ja, a._gestoert = None, True, True, False  # _nur_ja: Was sonst im Zimmer geredet wird, ist kein Auftrag
        uhr = threading.Timer(180 + WAHL_S, lambda: time.monotonic() > self.bis and self._zu())
        uhr.daemon = True
        uhr.start()

    def _zu(self) -> None:
        if self.liste:
            self.liste, self.ladbar, self.dran = [], [], 0
            self.d.mund.stimme_neu()  # was nur zur Probe geladen war, gibt den Speicher frei

    # -- laden --------------------------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _namen(reihe: list[Stimme]) -> str:
        return T("stimme.und").join(f"{s.heisst()}{T('stimme.' + s.wer) if s.wer else ''}" for s in reihe)

    def _biete_laden(self, reihe: list[Stimme], nimm: bool = False, davor: str = "") -> None:
        if not piper_geht():
            self.d.antwort(T("stimme.piper_fehlt"))
            return
        satz = T("stimme.lade_satz", namen=T("stimme.und").join(s.heisst() for s in reihe)) + (T("stimme.nimm_satz") if nimm else "")
        self.d.alltag._biete(satz, f"{davor} {T('stimme.lade_frage', namen=self._namen(reihe), mb=sum(s.mb for s in reihe))}".strip())

    def lade(self, reihe: list[Stimme], nimm: bool = False) -> None:
        d = self.d
        if self._laedt or not piper_geht():
            d.antwort(T("stimme.laedt_schon" if self._laedt else "stimme.piper_fehlt"))
            return
        self._laedt = True
        d.antwort(T("stimme.laedt", namen=T("stimme.und").join(s.heisst() for s in reihe), mb=sum(s.mb for s in reihe)))
        threading.Thread(target=texte.mitnehmen(self._lade), args=(reihe, nimm), daemon=True).start()

    def _lade(self, reihe: list[Stimme], nimm: bool) -> None:
        d = self.d
        from . import mund
        try:
            for s in reihe:
                mund.piper_holen(s.was, d.mund.piper_modell.parent, lambda zeile: print(texte.uebersetze(zeile), flush=True))
        except Exception as e:
            d.protokoll.schreibe("fehler_stimme", grund=repr(e)[:200])
            grund = "fehlt" if getattr(e, "code", None) == 404 else "platz" if getattr(e, "errno", None) == 28 else "netz"
            (d._zeig_nur if d.beschaeftigt() else d.antwort)(T("stimme.lade_fehler", grund=T(f"stimme.grund.{grund}")))
            return
        finally:
            self._laedt = False
        d.protokoll.schreibe("stimme_geladen", namen=[s.was for s in reihe])
        englisch = reihe[0].was.startswith("en_")  # der gewohnte Weg: Arbeitet er gerade, kommt es danach
        satz = f"{'Use the voice' if englisch else 'Nimm die Stimme'} {(reihe[0].name_en or reihe[0].name) if englisch else reihe[0].name}" if nimm else f"Lass mich {'englische' if englisch else 'deutsche'} Stimmen hören"
        d.alltag.vormerken(satz, False)
