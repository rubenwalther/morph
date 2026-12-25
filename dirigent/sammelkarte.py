"""Eine Karte und ein Ja für alles, was zusammengehört: 34 Dateien in den Papierkorb, drei Nachrichten.

Reine Logik ohne Windows. Hier steht, was auf der Karte steht (Sammlung.daten; wie es aussieht, wissen nur web/sammelkarte/sammelkarte.js und .css) und was ein Satz davon ausnimmt (Sammlung.nimm_aus):
"Ja, ausser die PDFs", "Alle ausser den Screenshots", "Lass die Rechnung drin", "Yes, but keep the PDFs". Ein Klick auf einen Eintrag nimmt ihn auch heraus, der nächste wieder hinein (klick).
- Das Ja gilt genau für diese Liste. Aus einem Satz wird sie nur je kleiner, und nie steht etwas darauf, das nicht schon stand, als die Karte aufging.
- Ist klar, was er meint, geht es mit dem Rest gleich los. Sonst nimmt das Programm heraus, was gemeint sein könnte, und fragt mit der kleineren Karte nochmals; findet es gar nichts, mit derselben.
Namen von Dateien sind Daten: Sie stehen auf der Karte, nie im Protokoll. Dort stehen sie, wie sie wirklich heissen; was man sonst nicht sähe (unsichtbare Zeichen, Umkehr der Schreibrichtung), macht die Seite sichtbar.
"""
from __future__ import annotations

import difflib
import itertools
import re
import unicodedata
from dataclasses import dataclass, field, replace

from .machselber import ja_zu_allem, mach_selber
from .taten import einzeilig
from .texte import T, sprache

NAMEN_MAX = 24  # so viele Namen stehen im Text (inhalt), auf alle Gruppen verteilt; dahinter nur noch, wie viele es sind. Die Seite zeigt alle
TEXTE_MAX, NACHRICHTEN_MAX = 2400, 12  # was hinausgeht, steht immer ganz da: So viel hat auf einer Karte Platz
KLICK = "\0posten:"  # so kommt ein Klick auf einen Eintrag bei der Karte an (bedienung.py). Gesprochen oder getippt kann das nie dastehen
_kennung = itertools.count(1)


@dataclass(frozen=True)
class Posten:
    name: str  # wie es auf der Karte steht: Datei oder Empfänger
    gruppe: str = ""
    groesse: int = 0
    text: str = ""  # der ganze Text einer Nachricht
    sache: object = field(default=None, compare=False)  # was der braucht, der es dann tut (dateien.Weg)
    nr: int = field(default=-1, compare=False)  # auf dieser Karte: Daran erkennt ihn die Seite


@dataclass
class Sammlung:
    """art: papierkorb, verschieben (Dateien ausserhalb seiner eigenen Ordner) oder nachrichten. posten: was mitgeht; heraus: was er davon wegnahm. Zusammen sind sie immer, was auf der Karte stand, als sie aufging."""
    art: str
    posten: tuple[Posten, ...]
    heraus: tuple[Posten, ...] = ()
    id: str = ""

    def __post_init__(self):
        self.id = self.id or f"s{next(_kennung)}"
        if any(p.nr < 0 for p in self.posten):
            self.posten = tuple(replace(p, nr=i) for i, p in enumerate(self.posten))

    def nrn(self) -> list[int]:
        return sorted(p.nr for p in self.posten)

    def wie_viele(self, n: int | None = None) -> str:
        n = len(self.posten) if n is None else n
        return T("sammel.nachrichten.eine" if self.art == "nachrichten" else "sammel.papierkorb.eine") if n == 1 else T("dateien.dateien" if self.art != "nachrichten" else "sammel.nachrichten.viele", n=n)

    def aktion(self) -> str:
        """Wie die Karte heisst; texte.kartensatz macht daraus die Frage."""
        return T(f"aktion.{self.art}", name=self.wie_viele())

    def gruppen(self) -> list[tuple[str, list[Posten]]]:
        aus: dict[str, list[Posten]] = {}
        for p in self.posten:
            aus.setdefault(p.gruppe, []).append(p)
        return list(aus.items())

    # -- was die Seite malt -------------------------------------------------------------------------------------------------------------
    def daten(self) -> dict:
        """Nur Daten, kein Aussehen, in der Form, die web/sammelkarte/sammelkarte.js erwartet. Es steht immer alles darin, was einmal auf der Karte stand; heraus sagt, was davon nicht mehr mitgeht."""
        alle = sorted((*self.posten, *self.heraus), key=lambda p: p.nr)
        d = {"id": self.id, "sprache": sprache(), "heraus": [str(p.nr) for p in self.heraus]}
        if self.art == "nachrichten":
            return {**d, "art": "nachrichten", "aktion": "senden", "eintraege": [{"id": str(p.nr), "name": p.name, "text": p.text} for p in alle]}
        gruppen: dict[str, list[dict]] = {}
        for p in alle:
            gruppen.setdefault(p.gruppe, []).append({"id": str(p.nr), "name": p.name, "art": _blatt(p.name), "groesse": p.groesse})
        return {**d, "art": "dateien", "aktion": self.art, "gruppen": [{"id": f"g{i}", "name": _im_satz(name) or None, "eintraege": e} for i, (name, e) in enumerate(gruppen.items())]}

    def beispiel(self) -> str:
        """Ein Satz, mit dem er hier etwas herausnehmen kann, wie ihn die Karte zeigt. Nur einer, der auch wirklich geht."""
        if self.art == "nachrichten":
            saetze = [T("sammel.ausser", was=p.name) for p in self.posten[1:2]]
        else:
            saetze = [T("sammel.ausser_pdf"), *(T("sammel.ausser", was=_im_satz(name)) for name, _ in reversed(self.gruppen()[1:]) if name)]
        return next((s for s in saetze if len(s) < 60 and (g := self.nimm_aus(s)) is not None and g[0] == "los" and len(g[1].posten) < len(self.posten)), "")

    def inhalt(self) -> str:
        """Dasselbe als Text: für alles, was nur Text zeigen kann."""
        if self.art == "nachrichten":
            return "\n\n".join(f"{p.name}: {p.text}" for p in self.posten)
        gruppen = self.gruppen()
        return "\n\n".join("\n".join([" · ".join(x for x in (name, str(len(ps)), gross(sum(p.groesse for p in ps))) if x), *(einzeilig(p.name, 90) for p in ps[:k]), *([T("sammel.weitere", n=len(ps) - k)] if len(ps) > k else [])])
                           for (name, ps), k in zip(gruppen, _verteile(NAMEN_MAX, [len(ps) for _, ps in gruppen])))

    def satz(self) -> str:
        """Nach dem Ja zu mehreren Nachrichten, wenn er davor welche herausnahm: die neue Zahl. Die Karte ist dann schon zu; bei Dateien bleibt sie stehen und zeigt es selbst."""
        return T("sammel.nachrichten.los", rest=self.wie_viele(), n=len(self.heraus))

    # -- was er herausnimmt -------------------------------------------------------------------------------------------------------------
    def klick(self, satz: str) -> bool:
        """Klickte er einen Eintrag an (KLICK)? Dann geht er jetzt nicht mehr mit, oder wieder. Mehr als das, was von Anfang an auf der Karte stand, wird es nie."""
        if not satz.startswith(KLICK):
            return False
        nr = satz[len(KLICK):]
        drin, raus = ([p for p in ps if str(p.nr) == nr] for ps in (self.posten, self.heraus))
        if drin:
            self.posten, self.heraus = tuple(p for p in self.posten if p.nr != drin[0].nr), (*self.heraus, *drin)
        elif raus:
            self.posten, self.heraus = tuple(sorted((*self.posten, *raus), key=lambda p: p.nr)), tuple(p for p in self.heraus if p.nr != raus[0].nr)
        return True

    def nimm_aus(self, satz: str) -> tuple[str, Sammlung] | None:
        """("los", Rest): klar, gleich loslegen. ("nochmal", Rest oder dieselbe): nicht eindeutig, nochmals fragen. ("nein", dieselbe): Er will alles behalten. None: Der Satz nimmt nichts heraus."""
        if (g := _zerlege(satz)) is None:
            return None
        art, was, klar, nein = g
        teile = [t for t in re.split(r"\s*,\s*|\s+(?:und|and|sowie|oder|or|plus)\s+", was) if t.strip()]
        worte = [w for w in (_inhalt(t) for t in teile) if w is not None]
        if not worte:  # "Lass sie drin", "Keep them"; bei "Lass das" weiss es die Karte selbst
            return ("nein", self) if art == "behalt" and re.search(r"\b(?:alles?|allen|sie|all|them|everything)\b", was) else None if art in ("behalt", "hinten", "vorn") else ("nochmal", self)
        gemeint: set[int] = set()
        for w in worte:
            treffer, sicher = self._welche(w)
            gemeint |= treffer
            klar = klar and sicher
        if not gemeint and (nein or art in ("hinten", "vorn") or ja_zu_allem(satz) is not None or mach_selber(satz)):  # "Nein, ich will das nicht", "Ja zu allem, nur nichts löschen": Darauf antwortet die Karte wie immer
            return None
        weg = set(range(len(self.posten))) - gemeint if art == "nur" and gemeint else gemeint
        bleibt = tuple(p for i, p in enumerate(self.posten) if i not in weg)
        if not weg or not bleibt:  # nichts gefunden, oder es bliebe nichts übrig: Dann ist wohl etwas falsch verstanden
            return ("los", self) if klar and bleibt and gemeint else ("nochmal", self)
        return "los" if klar else "nochmal", Sammlung(self.art, bleibt, (*self.heraus, *(p for i, p in enumerate(self.posten) if i in weg)), self.id)

    def _welche(self, worte: list[str]) -> tuple[set[int], bool]:
        """Welche Posten meint "rechnung swisscom" oder "alten screenshots", und ist das sicher? Mehrere Treffer auf ein Wort in der Einzahl sind es nicht: Dann nimmt er alle heraus und fragt."""
        ganz = {i for i, p in enumerate(self.posten) if p.gruppe and {_gleich(w) for w in worte} <= {_gleich(w) for w in _woerter(p.gruppe)}}
        if all(w in _EIGENSCHAFT for w in worte):  # "die alten" sagt nicht, welche; "die Doppelten" schon, wenn eine Gruppe nur so heisst
            ganz = {i for i in ganz if all(w in _EIGENSCHAFT for w in _woerter(self.posten[i].gruppe))}
            return ganz, bool(ganz)
        if ganz:
            sache = [w for w in worte if w not in _EIGENSCHAFT]
            return ganz.union(*(self._ein_wort(w)[0] for w in sache)) if len(worte) == len(sache) else ganz, True
        mengen, sicher, einzahl = [], True, False
        for w in worte:
            menge, wie = self._ein_wort(w)
            if not menge:
                sicher = False
                continue
            mengen.append(menge)
            sicher, einzahl = sicher and wie != "aehnlich", einzahl or wie == "einzahl"
        if not mengen:
            return set(), False
        alle = set.intersection(*mengen)
        if not alle:
            return set.union(*mengen), False
        return alle, sicher and not (einzahl and len(alle) > 1)

    def _ein_wort(self, w: str) -> tuple[set[int], str]:
        """(Posten, "mehrzahl", "einzahl" oder "aehnlich")"""
        if w in _EIGENSCHAFT:
            return set(), ""
        if w in _ZAHLEN or w.isdigit() and self.art != "nachrichten" and len(w) < 3:
            return {i for i, p in enumerate(self.posten) if w.isdigit() and int(w) in {int(z) for z in re.findall(r"\d+", p.name)}}, "aehnlich"
        art = next((k for k, (m, _) in _ARTEN.items() if re.fullmatch(m, w)), "") if self.art != "nachrichten" else ""
        aus = {i for i, p in enumerate(self.posten) if art and _ARTEN[art][1].search(p.name)}
        stamm = _stamm(w)
        aus |= {i for i, p in enumerate(self.posten) if _gleich(w) in {_gleich(x) for x in _woerter(p.gruppe)}}
        if art and aus:
            return aus | {i for i, p in enumerate(self.posten) if len(stamm) > 3 and stamm in _glatt(p.name)}, "einzahl" if w in _EINZAHL else "mehrzahl"
        if len(w) >= 3:
            wie = "einzahl" if any(w in _glatt(p.name) for p in self.posten) else "mehrzahl"
            suche = w if wie == "einzahl" else stamm
            aus |= {i for i, p in enumerate(self.posten) if len(suche) >= 3 and (suche in _glatt(p.name) if len(suche) > 3 else suche in _woerter(p.name))}
            if aus:
                return aus, wie
        return {i for i, p in enumerate(self.posten) if len(w) >= 4 and any(difflib.SequenceMatcher(None, w, x).ratio() >= 0.8 for x in _woerter(p.name))}, "aehnlich"


def _verteile(platz: int, zahlen: list[int]) -> list[int]:
    """Wie viele Namen jede Gruppe zeigt: reihum je einen, bis der Platz weg ist. So steht von jeder Gruppe etwas da."""
    aus = [0] * len(zahlen)
    while platz > 0 and any(a < z for a, z in zip(aus, zahlen)):
        for i, z in enumerate(zahlen):
            if aus[i] < z and platz > 0:
                aus[i], platz = aus[i] + 1, platz - 1
    return aus


def lesbar(name: str) -> str:
    """Ein Name, wie Windows ihn kennt, für die Karte: ganz, auch mit unsichtbaren Zeichen, die zeigt die Seite. Nur was sich nicht einmal übertragen liesse (halbe Zeichen), wird ein Fragezeichen: Sonst käme die Karte gar nicht an."""
    return name.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _im_satz(gruppe: str) -> str:
    """"Alte Screenshots" -> "alte Screenshots": Davor steht auf der Karte die Zahl, im Beispiel "ausser"."""
    vorn, _, rest = gruppe.partition(" ")
    return f"{vorn.lower()} {rest}" if rest and vorn.casefold() in _EIGENSCHAFT else gruppe


def _blatt(name: str) -> str:
    """Welches Blättchen die Seite dafür zeichnet."""
    return next((blatt for art, blatt in (("pdf", "pdf"), ("bild", "bild"), ("archiv", "zip"), ("programm", "paket"), ("word", "text"), ("text", "text")) if _ARTEN[art][1].search(name)), "sonst")


def gross(n: int) -> str:
    return f"{n} B" if n < 1000 else f"{n / 1e3:.0f} KB" if n < 1e6 else f"{n / 1e6:.1f} MB" if n < 1e9 else f"{n / 1e9:.1f} GB"


# -- wie er es sagt ------------------------------------------------------------------------------------------------------------------------
def _glatt(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()  # aus ß wird ss


def _woerter(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+|\d+", _glatt(text))


def _stamm(w: str) -> str:
    """"rechnungen", "screenshots", "alten": ohne die Endung der Mehrzahl."""
    return re.sub(r"(?<=\w{3})(?:en|er|es|e|n|s)$", "", w)


def _gleich(w: str) -> str:
    """Zum Vergleichen mit dem Namen einer Gruppe: "installern" und "installer" sind dasselbe."""
    return _stamm(_stamm(w))


_ARTEN = {  # wie man Dateien nennt -> woran man sie erkennt
    "pdf": (r"pdfs?|pdfdatei(?:en)?", re.compile(r"\.pdf$", re.I)), "screenshot": (r"screenshots?|bildschirmfotos?|bildschirmaufnahmen?", re.compile(r"screen\s?shot|bildschirm(?:foto|aufnahme)", re.I)),
    "bild": (r"bild(?:er|ern)?|fotos?|images?|pictures?|photos?|pics", re.compile(r"\.(?:jpe?g|png|gif|webp|bmp|tiff?|heic|heif|svg)$", re.I)), "video": (r"videos?|filme?n?|movies?", re.compile(r"\.(?:mp4|mkv|mov|avi|webm|wmv|m4v)$", re.I)),
    "ton": (r"musik|music|lieder|songs?|audios?", re.compile(r"\.(?:mp3|wav|flac|m4a|ogg|aac|wma)$", re.I)), "word": (r"word|worddokumente?|worddateien", re.compile(r"\.(?:docx?|odt|rtf)$", re.I)),
    "tabelle": (r"excel|exceldateien|exceltabellen|tabellen?|spreadsheets?", re.compile(r"\.(?:xlsx?|xlsm|ods|csv)$", re.I)), "folien": (r"powerpoints?|präsentation(?:en)?|folien|slides|presentations?", re.compile(r"\.(?:pptx?|odp|key)$", re.I)),
    "archiv": (r"zips?|archive?|zipdateien|archives", re.compile(r"\.(?:zip|rar|7z|tar|gz)$", re.I)), "programm": (r"programme?n?|installer[ns]?|installationsdatei(?:en)?|setups?|exes?|programs?", re.compile(r"\.(?:exe|msi|msix|appinstaller)$", re.I)),
    "text": (r"textdatei(?:en)?|txts?", re.compile(r"\.(?:txt|md)$", re.I)), **{e: (rf"{e}s?", re.compile(rf"\.{e}$", re.I)) for e in ("jpg", "png", "docx", "xlsx", "pptx", "iso", "csv", "msi", "tex", "py", "java", "html", "json")}}
_EINZAHL = frozenset("pdf pdfdatei screenshot bildschirmfoto bildschirmaufnahme bild foto image picture photo video film movie song audio worddokument tabelle spreadsheet präsentation presentation zip archiv programm installer installationsdatei setup exe program textdatei txt".split()) - {"installer"}
_ZAHLEN = frozenset("eins zwei drei vier fünf sechs sieben acht neun zehn two three four five six seven eight nine ten erste ersten erster letzte letzten letzter first last".split())
_EIGENSCHAFT = frozenset("alte alten alter altes neue neuen neuer neues grosse grossen kleine kleinen doppelte doppelten old new big small".split())  # allein sagt so ein Wort nicht, was gemeint ist
_FUELL = frozenset("""der die das den dem des ein eine einen einer mein meine meinen meiner deine alle allen alles beide beiden diese diesen dieser dieses dort da hier drin drinnen dran drauf liegen stehen bleiben bleibt lassen lass lasse behalten behalt behalte bitte auch noch aber
ja mal doch lieber jetzt dann nicht raus heraus weg aus an von vom mit im in namens namen heisst heissen es sie ihn mir ich will möchte brauche brauch datei dateien nachricht nachrichten mail sachen dinge the a an all my both this that those these file files message messages one ones it them
in there here alone out be please too also though of to for named called with name i need want still keep leave stay soll sollen löschen senden schicken abschicken wegwerfen not and und dass wegen anderen""".split())
_NIE = frozenset("mich mir fragen fragt nachfragen nachzufragen zu frage me asking ask worte wort words".split())  # "ohne mich", "ohne zu fragen": Das nimmt nichts heraus

_JA = r"(?:ja+|jawohl|jo|jep|ok|okay|gut|klar|gerne?|passt|genau|yes|yeah|yep|sure|fine|great|go\s+ahead|do\s+it|mach(?:s|\s+(?:das|es|mal))?|los)"
# Was vor dem Ausnehmen stehen darf, ohne dass es etwas anderes heisst. Wort für Wort geprüft: ein Muster darüber brauchte bei einem langen Satz eine halbe Minute
_VORWORT = frozenset("""ja jaa jawohl jo jep ok okay gut klar gern gerne passt genau yes yeah yep sure fine great go ahead do it mach machs das es mal los lösch lösche löschen wirf schmeiss leg tu nimm schick schicke schicken sende send senden delete remove trash throw
zu to alle allen allem alles andere anderen anderes übrige übrigen rest sie die den der dem all everything them of the those other others else away weg in ab papierkorb bin bitte aber but just einfach doch jetzt dann also and und raus dateien files nachrichten messages""".split())
_ZUSAGE = re.compile(rf"\b(?:{_JA}|alles?|allen|all|everything|lösch(?:e|en)?|delete|send|schick(?:e|en)?)\b")
_NEIN_VORN = re.compile(r"^(?:nein|nee|ne|nö|no|nope|halt|stopp?|warte|wait)\b[\s,]*")
_AUSSER = re.compile(r"\b(?:ausser|ausgenommen|bis\s+auf|mit\s+ausnahme\s+(?:von|der|des)|abgesehen\s+von|ohne|(?:aber|nur|bloss|and|but|just)\s+(?:bitte\s+)?(?:nicht|not)|except(?:\s+for)?|apart\s+from|aside\s+from|other\s+than|excluding|without)\b")
_BEHALT = re.compile(r"\b(?:lass(?:e|en)?|behalt(?:e|en)?|keep|leave|spare|skip|nimm(?=.*\b(?:raus|heraus|aus)\b)|take(?=.*\bout\b))\b")
_NUR = re.compile(r"\b(?:nur|bloss|only|just)\b")
_HINTEN = re.compile(r"\b(?:nicht|not|behalten|behalte\s+ich|raus|bleiben|bleibt|stays?)\s*$|\bnicht\s+(?:löschen|senden|schicken|abschicken|wegwerfen)$|\b(?:brauch\w*|will|möchte|need|want)\s+(?:ich|i)\b|\bi\s+(?:still\s+)?(?:need|want)\b|\bich\s+(?:brauch\w*|will)\b")
_VORN_NICHT = re.compile(r"^(?:nicht|not)\s+")
_NACHSATZ = re.compile(r"[\s,]*\b(?:(?:die|das|den|der|sie|es|they|those|it)\s+)?(?:brauche?|will|möchte)\s+ich(?:\s+(?:noch|behalten|selber|selbst))*\b|[\s,]*\bi\s+(?:still\s+)?(?:need|want)(?:\s+(?:it|them|those|that|to\s+keep(?:\s+(?:it|them))?))?(?=\s*$)")


def _zerlege(satz: str) -> tuple[str, str, bool, bool] | None:
    """(Art, was er nennt, ist es klar ein Ja zum Rest?, begann er mit Nein?). None: Der Satz nimmt nichts heraus."""
    t = _glatt(satz or "")
    if not t.strip() or len(t) > 300:
        return None
    klar = "?" not in t
    t = re.sub(r"(?<=\w)['’](?=s\b)", "", t)
    t = " ".join(re.sub(r"[^\w\s,]", " ", re.sub(r"(?<!\d)[.;:!?]+(?=\s|$)|\s[\u2013-]\s", " , ", t).replace(".", " ")).split()).strip(" ,")
    rest = _NEIN_VORN.sub("", t)
    nein = rest != t
    if (m := _AUSSER.search(rest)) is not None:
        art = "ausser"
    elif (m := _BEHALT.search(rest)) is not None and re.sub(r"\bich\b", "", rest[m.end():]).strip(" ,"):
        art = "behalt"
    elif (m := _NUR.search(rest)) is not None and not _HINTEN.search(rest):
        art = "nur"
    elif (m := _VORN_NICHT.match(rest)) is not None:
        art = "vorn"
    elif _HINTEN.search(rest):
        n = next((x.start() for x in re.finditer(r"\w+", rest) if x[0] not in _VORWORT), len(rest))
        ja = re.search(rf"\b{_JA}\b", rest[:n]) is not None
        was = _NACHSATZ.sub(" ", rest[n:] or rest)
        return "hinten", was if was.strip(" ,") else rest, klar and ja and not nein, nein
    else:
        return None
    davor, was = rest[:m.start()].strip(" ,"), _NACHSATZ.sub(" ", rest[m.end():]).strip(" ,")
    worte = set(_woerter(was))
    if not worte or worte <= _NIE | _FUELL and worte & _NIE:
        return None
    if not set(re.findall(r"\w+", davor)) <= _VORWORT:  # davor steht noch etwas anderes: "Warte, das sind viele, lass die PDFs drin"
        klar = False
    if art in ("nur", "vorn") and not _ZUSAGE.search(davor):
        klar = False
    return art, was, klar and not nein, nein


def _inhalt(teil: str) -> list[str] | None:
    """Die Wörter, auf die es ankommt; None, wenn keines übrig bleibt ("die", "auch")."""
    w = [x for x in _woerter(teil) if x not in _FUELL]
    return w or None
