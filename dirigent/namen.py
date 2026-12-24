"""Wie er heisst und wie er den Nutzer anspricht. Eine Stelle für alles, was daran hängt: das Weckwort samt Hörfehlern, die Sätze (texte.py), die App
und was Claude über sich weiss (hirn.system_fuer).

- [ohr] name: der gewählte Name. Leer: das erste Wort in [ohr] weckwoerter, wie immer.
- [ohr] name_vorher: Worauf er noch hört, bis der neue Name einmal erkannt wurde. Danach leert er es selbst (gehoert).
- [ohr] name_klingt: Wie die Erkennung den Namen auch schon schrieb ("nowa"), gelernt beim Rufen, nie geraten.
- [nutzer] name und anrede ("sie" oder "du").

Ein Name ist als Weckwort schlecht, wenn er kurz ist (die Erkennung verpasst ihn) oder wie ein Alltagswort klingt (dann weckt ihn jedes Gespräch).
pruefe() sagt es und schlägt Besseres vor; wer trotzdem will, darf. Nur Wörter, mit denen Sätze anfangen ("Ich", "Mach", "Stopp"), gehen nie.
"""
from __future__ import annotations

import dataclasses
import difflib
import functools
import re

NAME_MAX, NUTZER_MAX = 14, 40  # Zeichen
VORSCHLAEGE = ("Nova", "Atlas", "Kepler", "Aurora", "Watson", "Luna", "Oskar", "Melina", "Hektor", "Merlin")  # zwei Silben oder mehr, klingen nach keinem Alltagswort
LAENGER = {"max": "Maxwell", "sam": "Samson", "leo": "Leonardo", "ben": "Benson", "tom": "Tomasso", "ava": "Avalon", "bob": "Bobby", "mia": "Mialena", "karl": "Karlson", "kim": "Kimura", "lia": "Lianna", "ada": "Adalina"}
# Womit Sätze an ihn anfangen: als Name hielte er jeden Satz für einen Ruf (oder ein Stopp für seinen Namen). Dazu alle kleinen Wörter aus sprachwahl.py
NIE = frozenset("""stopp stop halt ja nein jo nee ok okay hey hallo hi hello danke bitte warte moment abbrechen abschicken senden schick weiter zurück fertig yes no thanks please wait cancel send next done
warum wieso wann wer wohin nochmal nochmals schneller langsamer lauter leiser ruhe still wake up""".split())
# Fällt im Zimmer, im Video oder als Name eines Programms. Verglichen wird auch der Klang
ALLTAG = frozenset("""auto haus hund katze mama papa mutter vater bruder schwester baby kind leute mann frau essen wasser kaffee musik video film spiel bild datei ordner fenster browser internet computer rechner handy telefon tastatur maus
bildschirm seite text wort name nummer zeit tag woche monat jahr uhr morgen abend nacht montag dienstag mittwoch donnerstag freitag samstag sonntag schule uni arbeit chef lehrer professor freund freundin alter digga bro krass genau
klar super toll schön gut schlecht richtig falsch lange kurz viel wenig neu alt gross klein immer niemals vielleicht natürlich eigentlich sofort später gleich fast mail nachricht termin kalender liste aufgabe frage antwort
problem fehler idee geld karte konto bank strasse stadt zürich berlin deutschland schweiz google claude siri alexa cortana chatgpt gemini copilot word excel paint chrome edge brave firefox spotify discord slack teams zoom youtube
steam windows office outlook normal standard langweilig irgendwas irgendeiner egal keiner anders boring something anything house car dog cat mother father brother sister child people man woman food water coffee music movie game picture file folder window phone keyboard mouse screen page word number time day week month year
morning evening night monday tuesday wednesday thursday friday saturday sunday school work boss teacher friend dude really maybe actually always never later soon money card account street city right wrong great nice cool""".split())

# Damit stimmt man zu oder beginnt einen Satz: Hiesse er so, wäre "Passt, schick es ab" aus dem Zimmer ein Ruf und vielleicht das Ja zu einer Karte
SATZANFANG = frozenset("""passt stimmt sicher gerne gern jawohl bestimmt unbedingt trotzdem egal leider entschuldigung verstanden einverstanden perfekt prima abgemacht selbstverständlich logisch absolut hoffentlich übrigens ausserdem
deshalb darum jedenfalls sorry sure certainly definitely absolutely exactly perfect agreed alright anyway unfortunately however hopefully""".split())


# -- Klang ----------------------------------------------------------------------------------------------------------------------------------------
_LAUTE = tuple((re.compile(m), e) for m, e in (
    (r"tsch|dsch|dj|^ch(?=[aeiou])", "C"), (r"j", "y"), (r"sch|sh", "S"), (r"ph|v|w", "f"), (r"th|dt", "t"), (r"ck|qu|q", "k"), (r"c(?=[eiy])", "s"), (r"c(?!h)", "k"), (r"x", "ks"), (r"tz|z|ß", "s"),
    (r"e[iy]|a[iy]", "A"), (r"i[eh]|ee|ea|y", "i"), (r"oo|ou|uh", "u"), (r"ä|ae|eh", "e"), (r"ah", "a"), (r"oh", "o"), (r"oe", "ö"), (r"ue", "ü"), (r"(?<=[aeiouöüA])h", ""),
    (r"er$", "a"), (r"b$", "p"), (r"d$", "t"), (r"g$", "k"), (r"(.)\1+", r"\1")))


@functools.lru_cache(maxsize=4096)
def klang(wort: str) -> str:
    """So klingt es ungefähr, auf Deutsch gelesen: "Nowa", "Nofa" und "Nova" werden gleich, "Nora" bleibt verschieden. Feiner als verhoert.laut, denn ein kurzer
    Name hat nur wenige Mitlaute."""
    w = wort.lower()
    for muster, ersatz in _LAUTE:
        w = muster.sub(ersatz, w)
    return w


class Weckwoerter(list):
    """Worauf er gerade hört, das erste ist sein Name. Eine Liste wie bisher; dazu, was nur er selbst weiss."""
    name = ""  # so geschrieben, wie der Nutzer ihn nannte; leer: kein eigener Name
    vorgabe: tuple[str, ...] = ()  # was in [ohr] weckwoerter steht
    varianten: frozenset = frozenset()  # gelernte Hörfehler
    neu = False  # der Name wurde noch nie erkannt


def _teile(wert) -> list[str]:
    return [t for t in (s.strip().lower() for s in str(wert or "").split(",")) if t]


def weckwoerter(werte: dict) -> Weckwoerter:
    """Aus [ohr]: sein Name, und solange der neu ist, auch der alte. Ohne eigenen Namen genau die Liste aus den Einstellungen."""
    ohr = werte.get("ohr") if isinstance(werte.get("ohr"), dict) else {}
    liste = ohr.get("weckwoerter") or []
    vorgabe = tuple(getattr(liste, "vorgabe", ()) or (str(w) for w in liste if str(w).strip()))
    name, vorher = str(ohr.get("name") or "").strip(), _teile(ohr.get("name_vorher"))
    aus = Weckwoerter(dict.fromkeys([name.lower(), *vorher] if name else [*vorgabe, *vorher]))
    aus.name, aus.vorgabe, aus.varianten, aus.neu = name, vorgabe, frozenset(_teile(ohr.get("name_klingt"))) if name else frozenset(), bool(vorher)
    return aus


@functools.lru_cache(maxsize=4096)
def _gleicht(wort: str, name: str) -> bool:
    """Ein Wort, das es im Alltag gibt, gilt nur, wenn es gleich klingt: Sonst weckte "mein" einen, der Melina heisst."""
    return klang(wort) == klang(name) or wort not in _alltag() and difflib.SequenceMatcher(None, wort, name).ratio() >= 0.8


def meint(wort: str, liste) -> bool:
    """Ist dieses Wort (klein, ohne Satzzeichen) eines der Weckwörter oder ein typischer Hörfehler davon?"""
    return wort in getattr(liste, "varianten", ()) or any(_gleicht(wort, str(w)) for w in liste)


def ruft(teile: list[str], i: int, liste) -> int:
    """Wie viele Wörter ab teile[i] sein Name sind: 0 (keines), 1, oder 2 ("Ke pler": Die Erkennung trennt unbekannte Namen manchmal)."""
    if meint(teile[i], liste):
        return 1
    name = getattr(liste, "name", "").lower()
    return 2 if name and i + 1 < len(teile) and teile[i] + teile[i + 1] == name else 0


# -- Taugt der Name? --------------------------------------------------------------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class Urteil:
    name: str  # wie er geschrieben wird; leer, wenn da keiner war
    grund: str = ""  # leer: taugt. Sonst: leer_, zwei, zeichen, lang, nie, nutzer (geht nicht), kurz, alltag (geht, ist aber keine gute Idee)
    klingt_wie: str = ""  # bei alltag: welches Wort
    besser: tuple[str, ...] = ()

    @property
    def geht(self) -> bool:
        return self.grund in ("", "kurz", "alltag")


def sauber(name) -> str:
    """" nova!" wird "Nova"; eigene Grossbuchstaben ("McCoy") bleiben."""
    w = re.sub(r"\s+", " ", re.sub(r"[^\w\s'’-]|_", " ", str(name or ""))).strip(" '’-")
    return w[:1].upper() + w[1:]


def silben(wort: str) -> int:
    return len(re.findall(r"[aeiouyäöü]+", wort.lower()))


@functools.lru_cache(maxsize=1)
def _nie() -> frozenset:
    from .sprachwahl import _DE, _EN
    return NIE | _DE | _EN


@functools.lru_cache(maxsize=1)
def _alltag() -> frozenset:
    return ALLTAG | SATZANFANG | _nie()


_EIGENSCHAFT = re.compile(r"(?:lich|isch|haft|(?<![wa])ig)$")  # "Langweilig" war wohl kein Name; "Ludwig" und "Craig" sind welche


def _klingt_wie(name: str) -> str:
    if len(name) > 5 and _EIGENSCHAFT.search(name):
        return name
    alle = sorted((w for w in _alltag() if len(w) > 2), key=lambda w: w != name)  # zuerst das Wort selbst
    return next((w for w in alle if klang(w) == klang(name) or difflib.SequenceMatcher(None, w, name).ratio() >= 0.84), "")


def pruefe(name: str, nutzer: str = "", jetzt=()) -> Urteil:
    """Taugt der Name als Weckwort? jetzt: Worauf er schon hört, das wird nicht nochmals vorgeschlagen. nutzer: Heissen beide gleich, wäre jedes Rufen ein Weckwort."""
    n = sauber(name)
    k, grund, wie = n.lower(), "", ""
    if not n:
        grund = "leer_"
    elif " " in n:
        grund = "zwei"
    elif not n.isalpha():
        grund = "zeichen"
    elif len(n) > NAME_MAX:
        grund = "lang"
    elif k in _nie():
        grund = "nie"
    elif nutzer and any(_gleicht(k, t) for t in nutzer.lower().split()):
        grund = "nutzer"
    elif wie := _klingt_wie(k):
        grund = "alltag"
    elif len(k) < 4 or silben(k) < 2 and len(k) < 5:
        grund = "kurz"
    return Urteil(n, grund, wie, besser(n, nutzer, jetzt) if grund else ())


def besser(name: str = "", nutzer: str = "", jetzt=(), anzahl: int = 3) -> tuple[str, ...]:
    """Namen, die taugen: zuerst, was dem gewünschten nahekommt ("Max": Maxwell; "Nova Prime": Nova)."""
    nah = [LAENGER.get(name.lower(), "")] + ([t for t in name.split() if len(t) > 3] if " " in name else [])
    aus: list[str] = []
    for n in [*nah, *VORSCHLAEGE]:
        n = sauber(n)
        if n and n not in aus and n.lower() not in [str(w).lower() for w in jetzt] and not pruefe_nur(n, nutzer):
            aus.append(n)
    return tuple(aus[:anzahl])


def pruefe_nur(n: str, nutzer: str) -> bool:
    """Hat dieser Vorschlag selbst einen Haken?"""
    k = n.lower()
    return " " in n or not n.isalpha() or len(n) > NAME_MAX or k in _nie() or len(k) < 4 or bool(_klingt_wie(k)) or bool(nutzer) and any(_gleicht(k, t) for t in nutzer.lower().split())


def lerne(gehoert: str, name: str) -> str:
    """Er bat den Nutzer, ihn zu rufen, und die Erkennung schrieb etwas Ähnliches ("Noah" statt "Nova"): das Wort, auf das er künftig auch hört. "": Es war etwas
    anderes, oder ein Alltagswort, auf das er nie hören darf."""
    worte = [w for w in re.sub(r"[^\w\s]", " ", gehoert.lower()).split() if w not in ("hey", "hallo", "ok", "okay", "hi", "hello")]
    if not worte or worte[0] in _alltag() or len(worte[0]) < 3:
        return ""
    return worte[0] if difflib.SequenceMatcher(None, klang(worte[0]), klang(name)).ratio() >= 0.6 else ""


# -- Was der Nutzer dazu sagt -------------------------------------------------------------------------------------------------------------------------
_AB = r"(?:(?:ab\s+(?:jetzt|sofort|heute)|von\s+jetzt\s+an|jetzt|nun|bitte|einfach|künftig|lieber|doch|wieder|from\s+now\s+on|now|please|just)[\s,]+)*"
_N = r"(?P<n>[^\W\d_][\w'’.-]*(?:\s+[^\W\d_][\w'’.-]*){0,2})"
_TROTZ = r"(?P<trotz>(?:trotzdem|anyway|still)\s+)?"
_IHN = tuple(re.compile(rf"^\s*{_AB}(?:{m})\s*[.!]*\s*$", re.I) for m in (
    rf"(?:ich\s+)?(?:nenne?|taufe?)\s+(?:ich\s+)?dich\s+{_AB}{_TROTZ}{_N}", rf"(?:du\s+heisst|du\s+heißt|heiss|heiß|heisse|heisst\s+du|heißt\s+du)\s+{_AB}{_TROTZ}{_N}",
    rf"dein\s+(?:neuer\s+)?name\s+(?:ist|sei|lautet)\s+{_AB}{_TROTZ}{_N}", rf"(?:ich\s+(?:will|möchte|werde)|darf\s+ich|kann\s+ich)\s+dich\s+{_AB}{_N}\s+nennen", rf"du\s+sollst\s+{_AB}{_N}\s+heissen",
    rf"hör(?:e)?\s+{_AB}auf\s+den\s+namen\s+{_N}", rf"(?:i(?:'ll|\s+will|\s+want\s+to|'d\s+like\s+to)?\s+)?(?:call|name)\s+(?:you|yourself)\s+{_AB}{_TROTZ}{_N}",
    rf"your\s+(?:new\s+)?name\s+is\s+{_AB}{_N}", rf"you(?:'re|\s+are)\s+called\s+{_AB}{_N}"))
_MICH = tuple(re.compile(rf"^\s*{_AB}(?:{m})\s*[.!]*\s*$", re.I) for m in (
    rf"(?:nenne?|nennen\s+sie)\s+mich\s+{_AB}{_N}", rf"sage?\s+{_AB}{_N}\s+zu\s+mir", rf"(?:hallo\s*,?\s+)?ich\s+heisse\s+{_N}", rf"(?:hallo\s*,?\s+)?ich\s+heiße\s+{_N}", rf"mein\s+(?:vor)?name\s+ist\s+{_N}",
    rf"(?:du\s+(?:kannst|darfst)|sie\s+(?:können|dürfen))\s+mich\s+{_AB}{_N}\s+nennen", rf"you\s+(?:can|may)\s+call\s+me\s+{_AB}{_N}",
    rf"call\s+me\s+{_AB}{_N}", rf"(?:hi\s*,?\s+|hello\s*,?\s+)?my\s+(?:first\s+)?name\s+is\s+{_N}"))
_DU = re.compile(rf"^{_AB}(?:du(?:z|tz)e?\s+mich|(?:du\s+(?:kannst|darfst)|sie\s+(?:können|dürfen))\s+(?:mich\s+(?:ruhig\s+|gern\s+)?duzen|(?:ruhig\s+|gern\s+)?du\s+(?:zu\s+mir\s+)?sagen)|sage?\s+{_AB}du(?:\s+zu\s+mir)?|"
                 rf"(?:wir\s+(?:können|sollten|wollen)|lass\s+uns)\s+(?:uns\s+)?(?:duzen|du\s+sagen)|(?:wir\s+sind|lass\s+uns)\s+per\s+du(?:\s+sein)?|per\s+du)[.!]*$", re.I)
_SIE = re.compile(rf"^{_AB}(?:siez\w*\s+mich|(?:du\s+(?:kannst|sollst|darfst))\s+mich\s+{_AB}siezen|sage?\s+{_AB}sie\s+zu\s+mir|(?:wir\s+sind|lass\s+uns)\s+per\s+sie(?:\s+sein)?|per\s+sie)[.!]*$", re.I)
# Dasselbe als Frage: Er will, dass es geschieht, und keine Anleitung dazu
_BITTE = tuple((wen, re.compile(rf"^\s*{m}\s*[.!?]*\s*$", re.I)) for wen, m in (
    ("du", r"(?:(?:kannst|könntest|würdest|magst|willst|darfst)\s+du\s+mich|(?:können|könnten|wollen|sollen)\s+wir\s+uns)\s+(?:(?:bitte|auch|einfach|lieber|ab\s+jetzt|nicht)\s+)*duzen"),
    ("sie", r"(?:kannst|könntest|würdest|magst|willst)\s+du\s+mich\s+(?:(?:bitte|auch|einfach|lieber|wieder|ab\s+jetzt)\s+)*siezen"),
    ("dich", rf"(?:(?:darf|kann|könnte|soll)\s+ich\s+dich|(?:kannst|könntest|willst)\s+du\s+dich)\s+{_AB}{_N}\s+nennen"),
    ("mich", rf"(?:kannst|könntest|würdest)\s+du\s+mich\s+{_AB}{_N}\s+nennen")))
UMBENENNEN = re.compile(r"\b(?:umbenennen|umtaufen|rename|(?:anderer?|anderen|neuen|eigenen|different|another|new)\s+name[ns]?|anders\s+(?:heissen|nennen)|(?:name|namen)\s+(?:\w+\s+)?(?:ändern|wechseln|geben)|ändere?\s+(?:ich\s+)?deinen\s+namen|change\s+your\s+name)\b")  # und sagt nicht, wie
_KOENNTE = re.compile(r"\b(?:nenn|tauf|hei(?:ss|ß)|name|call|du[zt]|siez|per\b|sag|hör)")  # sonst geht es um etwas anderes, und jeder Satz kommt hier vorbei
_HINTEN = re.compile(r"(?:[\s,]+(?:bitte|please|from\s+now\s+on|ab\s+(?:jetzt|sofort)))+\s*[.!]*\s*$", re.I)
_KEIN = frozenset("nicht so mal du sie es das den dem not that this it anders wie einfach nie keine kein auch schon doch noch willkommen".split())  # "Nenn mich nicht so", "Ich heisse dich willkommen"
# Nur wenn er gemeint ist: "Starte das Setup" meint das heruntergeladene Programm, "Zeig mir die Einführung" die im Skript, und "Stell dich vor" sagt man vor Gästen
RICHTE_EIN = re.compile(r"^(?:(?:bitte|please)\s+)?(?:richte?\s+dich\s+(?:(?:neu|nochmals?|noch\s+(?:einmal|mal)|wieder|frisch|komplett|ganz)\s+)*ein|stell\s+dich\s+(?:mir\s+)?(?:nochmals?|neu|noch\s+(?:einmal|mal))\s+vor|"
                        r"(?:starte?|beginne?|zeige?(?:\s+mir)?|mach|öffne|wiederhole?)\s+(?:nochmals?\s+)?deine[n]?\s+(?:einrichtung|einführung|ersten\s+start|setup)(?:\s+(?:neu|nochmals?))?|"
                        r"set\s+yourself\s+up(?:\s+again)?|(?:start|run|repeat|show(?:\s+me)?)\s+your\s+(?:setup|introduction|intro)(?:\s+again)?|introduce\s+yourself\s+again|"
                        r"(?:kannst|könntest|willst|magst)\s+du\s+dich\s+(?:(?:jetzt|bitte|mal)\s+)*(?:nochmals?|neu|noch\s+(?:einmal|mal))\s+(?:bei\s+mir\s+|mir\s+)?(?:vorstellen|einrichten)|"
                        r"(?:(?:können|wollen|sollen)\s+wir|lass\s+uns|machen\s+wir|mache?|starte?|ich\s+(?:will|möchte))\s+(?:(?:jetzt|doch|mal|nun|nochmals?)\s+)*(?:das|unser|mit\s+dem)\s+kennenlernen(?:\s+(?:machen|weitermachen|nachholen|starten|jetzt|nochmals?))*|"
                        r"let\s?s\s+get\s+to\s+know\s+each\s+other)(?:\s+(?:bitte|please))?$")


def verstanden(text: str, t: str) -> tuple[str, ...] | None:
    """Ein ganzer Satz über Namen und Anrede: ("dich", Name), ("dich", Name, "trotzdem"), ("mich", Name), ("anrede", "du" oder "sie"); None: etwas anderes.
    text: wie gesagt, ohne Weckwort davor (die Schreibung des Namens zählt); t: norm(text)."""
    if not _KOENNTE.search(t) or not 2 <= len(t.split()) <= 12:
        return None
    if treffer := next(((wen, m) for wen, muster in _BITTE if (m := muster.match(text))), None):
        wen, m = treffer
        if wen in ("du", "sie"):
            return "anrede", wen
        name = m["n"].strip(" .")
        return None if any(w in _KEIN for w in name.lower().split()) else (wen, name)
    if text.rstrip().endswith("?"):
        return None
    text, t = _HINTEN.sub("", text), _HINTEN.sub("", t)
    ohne = " ".join(re.sub(r"\b(?:wieder|ruhig|gerne?|einfach|doch|lieber|jetzt|ab)\b", " ", t).split())  # "Siez mich doch lieber wieder"
    if _DU.match(ohne):
        return "anrede", "du"
    if _SIE.match(ohne):
        return "anrede", "sie"
    for wen, reihe in (("dich", _IHN), ("mich", _MICH)):
        for muster in reihe:
            if m := muster.match(text):
                name = m["n"].strip(" .")
                if any(w in _KEIN for w in name.lower().split()) or (wen == "mich" and name.lower() in ("du", "sie")):
                    return None
                return ("dich", name, "trotzdem") if wen == "dich" and m.groupdict().get("trotz") else (wen, name)
    return None


def beendet(text: str, liste) -> bool:
    """"Nova beenden", "Beende Nova", "Quit Nova": Mit eigenem Namen heisst "Dirigent beenden" so."""
    name = getattr(liste, "name", "").lower()
    return bool(name) and re.fullmatch(rf"(?:hey )?(?:{re.escape(name)} (?:bitte )?(?:beenden|ausschalten|quit|exit)|(?:beende|quit|exit|close|schalte?) {re.escape(name)}(?: aus)?)", " ".join(re.findall(r"\w+", text.lower()))) is not None


# -- Was gerade gilt, für alle, die keine Einstellungen in der Hand haben (texte.T, hirn.system_fuer) -----------------------------------------------------
_PERSONA = {"de": "", "en": ""}


def heisst(werte: dict) -> str:
    """Der gewählte Name, leer ohne eigenen."""
    ohr = werte.get("ohr") if isinstance(werte.get("ohr"), dict) else {}
    return str(ohr.get("name") or "").strip()


def nutzer(werte: dict) -> str:
    teil = werte.get("nutzer") if isinstance(werte.get("nutzer"), dict) else {}
    return " ".join(str(teil.get("name") or "").split())[:NUTZER_MAX]


def duzt(werte: dict) -> bool:
    teil = werte.get("nutzer") if isinstance(werte.get("nutzer"), dict) else {}
    return str(teil.get("anrede") or "").strip().lower() == "du"


def rufname(werte: dict) -> str:
    """Wie man ihn ruft, für Sätze: sein Name, sonst das erste Weckwort."""
    liste = weckwoerter(werte)
    return liste.name or (liste[0].capitalize() if liste else "")


def anwenden(werte: dict) -> None:
    """Beim Start und nach jeder Änderung: Die Sätze (texte.T) und die Anweisung an Claude (persona) kennen Namen und Anrede."""
    from . import texte
    ich, wer, du = heisst(werte), nutzer(werte), duzt(werte)
    texte.setze_person(ich, du)
    teile = []
    if ich:
        teile.append(f"Sie heissen {ich}: So nennt Sie der Nutzer, auch wo unten ein anderer Name steht. Fragt er, wer Sie sind, nennen Sie diesen.")
    if wer:
        teile.append(f"Der Nutzer heisst {wer}. Sprechen Sie ihn nur selten so an.")
    _PERSONA["en"] = " ".join(teile)
    if du:
        teile.append("Duzen Sie ihn: Was er auf Deutsch von Ihnen hört und liest, steht in der Du-Form, auch wo unten die Sie-Form verlangt ist.")
    _PERSONA["de"] = " ".join(teile)


def persona(sprache: str) -> str:
    """Was Claude über Namen und Anrede wissen muss, für den Anfang der Anweisung; leer, solange nichts gewählt ist."""
    return _PERSONA["en" if sprache == "en" else "de"]


_FRUEHER = re.compile(r"\bdes Dirigent(?:en)\b|\b(?:[Dd]er |[Dd]en |[Dd]em )?(?:Dirigent(?:en)?|Morph|Morph)\b(?![-/\\.]\w)")


@functools.lru_cache(maxsize=2048)
def eingesetzt(vorlage: str, name: str) -> str:
    """Ein Satz des Programms mit seinem gewählten Namen: "Morph arbeitet hier" wird "Nova arbeitet hier", "des Dirigenten" wird "von Nova"."""
    return _FRUEHER.sub(lambda m: f"von {name}" if m[0].startswith("des ") else name, vorlage)


# -- Umstellen ----------------------------------------------------------------------------------------------------------------------------------------
def _merke(d, tabelle: str, schluessel: str, wert: str) -> None:
    from . import konfig
    d.k.werte.setdefault(tabelle, {})[schluessel] = wert
    konfig.merke(konfig.WURZEL / "einstellungen.toml", tabelle, schluessel, wert)


def _gilt(d, neu_denken: bool = True) -> None:
    """Ab jetzt überall: Weckwort, Sätze, und die Anweisung an Claude. Ein vorgewärmter Claude Code hat noch die alte und wird neu gestartet."""
    d.k["ohr"]["weckwoerter"] = weckwoerter(d.k.werte)
    anwenden(d.k.werte)
    if neu_denken:
        abo = getattr(d, "wege", {}).get("abo")
        if abo is not None:
            abo.anweisung_schreiben()
            abo.verwerfen()
        d.vorwaermen()


def nenne(d, name: str) -> None:
    """Er heisst jetzt so. Auf den alten Namen hört er weiter, bis er den neuen einmal erkannt hat: Sonst wäre er vielleicht gar nicht mehr zu rufen."""
    ohr = d.k["ohr"]
    jetzt = weckwoerter(d.k.werte)
    n = sauber(name)
    if n.lower() == (jetzt[0] if jetzt else ""):
        return
    zurueck = n.lower() in [w.lower() for w in jetzt.vorgabe]  # "Heiss wieder Morph": die Vorgabe, ohne eigenen Namen
    vorher = [w for w in jetzt if w != n.lower() and not (zurueck and w in jetzt.vorgabe)]
    d.protokoll.schreibe("einstellung", art="name", wert="vorgabe" if zurueck else "eigener")  # nie der Name selbst
    _merke(d, "ohr", "name", "" if zurueck else n)
    _merke(d, "ohr", "name_vorher", ", ".join(vorher))
    _merke(d, "ohr", "name_klingt", "")
    ohr["name"] = "" if zurueck else n
    _gilt(d)


def gehoert(d, text: str) -> None:
    """Vom Hauptprogramm, bei jedem Satz: Fiel der neue Name? Dann hat ihn die Erkennung einmal geschafft, und der alte geht nicht mehr."""
    liste = d.k["ohr"]["weckwoerter"]
    if not getattr(liste, "neu", False):
        return
    from .weiche import norm
    teile = norm(text).split()
    if teile[:1] and teile[0] in ("hey", "hallo", "ok", "okay", "hi", "hello"):
        teile = teile[1:]
    allein = Weckwoerter(liste[:1])
    allein.name, allein.varianten = liste.name, liste.varianten
    if not teile or not ruft(teile, 0, allein):
        return
    _merke(d, "ohr", "name_vorher", "")
    d.protokoll.schreibe("name_erkannt")
    _gilt(d, neu_denken=False)


def merke_klang(d, wort: str) -> None:
    """Auf diese Schreibung hört er künftig auch (lerne)."""
    schon = _teile(d.k["ohr"].get("name_klingt"))
    if wort and wort not in schon:
        _merke(d, "ohr", "name_klingt", ", ".join([*schon, wort][-6:]))
        _gilt(d, neu_denken=False)


def einwand(u: Urteil) -> str:
    """Warum der Name keine gute Idee ist, und was besser ginge, in einem Satz zum Hören."""
    from .texte import T
    grund = "klingt" if u.grund == "alltag" and u.klingt_wie != u.name.lower() else u.grund.rstrip("_")
    return T(f"name.{grund}", name=u.name, wort=u.klingt_wie) + (" " + T("name.besser", namen=T("name.oder").join(u.besser[:2])) if u.besser else "")


VON_VORN = re.compile(r"\b(?:ein)?richte?\w*\s+dich|\beinricht|\beinführ|\bvorstell|\bstell\w*\s+dich|kennen\s?\w*lern|\bset\s?(?:yourself\s+)?up\b|introduc|get\s+to\s+know", re.I)  # so redet er selbst davon, dass er ihn einrichten soll


def genannt(name: str, saetze) -> bool:
    """Sagte der Nutzer diesen Namen selbst, Wort für Wort oder gleich klingend ("Nowa" für Nova)? Sonst hat ihn vielleicht eine Seite Claude eingeredet."""
    seine = [w for s in saetze for w in re.findall(r"\w+", str(s).lower())]
    worte = re.findall(r"\w+", name.lower())
    return bool(worte) and all(any(w == s or klang(w) == klang(s) for s in seine) for w in worte)


def nutzername(name: str) -> str:
    """Wie man ihn schreibt: "alex" wird "Alex", "McCoy" bleibt."""
    return " ".join(w[:1].upper() + w[1:] for w in " ".join(name.split())[:NUTZER_MAX].split(" "))


def fest(d, b) -> bool:
    """Die festen Sätze: "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir"."""
    from .texte import T
    was, wert, *trotz = b.teile
    if was == "anrede":
        _merke(d, "nutzer", "anrede", wert)
        d.protokoll.schreibe("einstellung", art="anrede", wert=wert)
        _gilt(d)
        d.antwort(T(f"anrede.{wert}"))
    elif was == "mich":
        name = nutzername(wert)
        _merke(d, "nutzer", "name", name)
        d.protokoll.schreibe("einstellung", art="nutzername", laenge=len(name))
        _gilt(d)
        d.antwort(T("name.freut", name=name))
    else:
        u = pruefe(wert, nutzer(d.k.werte), d.k["ohr"]["weckwoerter"])
        if u.name.lower() in [str(w).lower() for w in weckwoerter(d.k.werte)[:1]]:
            d.antwort(T("name.schon", name=u.name))
        elif not u.geht:
            d.antwort(einwand(u))
        elif u.grund and not trotz:
            d.alltag._biete(T("name.trotzdem_satz", name=u.name), f"{einwand(u)} {T('name.trotzdem', name=u.name)}")
        else:
            alt = d.weckname()
            nenne(d, u.name)
            d.antwort(T("name.gewaehlt", name=u.name, alt=alt) if d.k["ohr"]["weckwoerter"].neu else T("name.wieder", name=u.name))
    return True
