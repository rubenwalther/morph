"""Ein Satz, eine Sprache, eine Stimme.

Grundlage ist die Einstellung ([ohr] sprache, texte.grundsprache). Nur ein deutlich ganzer Satz in der anderen Sprache wechselt, und nur für seinen
Auftrag: Antwort, Stimme, Blase, Tafel, Karte und Rückfrage richten sich alle nach texte.sprache(). Ein deutscher Satz mit englischen Wörtern
("Mach einen Commit im neuen Tab") bleibt deutsch und umgekehrt; bei kurzen Sätzen ("Okay", "Open Spotify") gilt, was bisher galt.

Entschieden wird an den kleinen Wörtern (der, und, nicht / the, and, not): Fachwörter und Namen wandern zwischen den Sprachen, diese nicht. Was in
beiden vorkommt (was, will, an, in, so, also, man, war, hat, die Knöpfe on und off), zählt nirgends. Reine Logik, kein Modell, unter 0.1 ms.
"""
from __future__ import annotations

import re

from . import texte

_DE = frozenset("""ich du er es wir ihr mich mir dich dir uns euch ihm ihn ihnen sie mein meine meinen meinem meiner dein deine deinen deinem deiner sein seine seinen
seinem seiner ihre ihren ihrem ihrer unser unsere unseren der die das den dem des ein eine einen einem einer eines kein keine keinen und oder aber weil dass wenn ob als
wie wo wer wen wem warum wieso wann welche welcher welches welchen nicht nur noch schon auch sehr mehr zu zum zur mit von vom für auf aus bei beim nach über unter hinter
neben zwischen durch gegen ohne bis ist sind bist wird werden wurde waren haben habe hast hatte kann kannst können könntest könnte muss musst müssen soll sollst sollen
sollte darf dürfen möchte bitte jetzt hier dort dann doch ganz gerade immer nie alles etwas nichts diese dieser dieses diesen diesem davon dazu damit dafür heute morgen gestern ja nein danke
mach mache machen öffne zeig zeige schreib schreibe sag sage geh gehe stell stelle nimm gib lies suche schliess schliesse klick klicke erklär erkläre hol leg lösch lösche änder
schau hör spiel spiele wechsle übersetz übersetze heisst weiter weg zurück zuerst danach nun""".split())
_EN = frozenset("""the a and but if then than because that this these those there here what which who when where why how is are be been being do does did done doing have has
had can could would should shall may might must not i you he she it we they me my your his its our their them him us to of for from with at by as into about out up down
please just some any every no yes don't doesn't didn't isn't aren't wasn't can't won't couldn't wouldn't shouldn't it's i'm i'd i'll i've you're you'll that's what's let's there's
open close show tell give make take put write read find search explain create move delete want need like see use help me now again back only very more""".split())
_WORT = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
# Zitiertes und Diktiertes hat seine eigene Sprache: "Schreib in den Chat: please review the code"
_ZITAT = re.compile(r"[\"„“”«»‹›][^\"„“”«»‹›]*[\"„“”«»‹›]|`[^`]*`|https?://\S+")
HOECHSTENS = 1200  # Zeichen: länger muss niemand lesen, um die Sprache zu kennen


def _woerter(text: str) -> list[str]:
    text = _ZITAT.sub(" ", str(text or "")[:HOECHSTENS])
    kopf, punkt, _ = text.partition(":")
    if punkt and len(_WORT.findall(kopf)) >= 2:
        text = kopf
    return _WORT.findall(text.replace("’", "'"))


def _treffer(wort: str) -> str:
    w = wort.lower()
    if w in _DE or (wort == w and re.search("[äöüß]", w)):  # klein geschrieben mit Umlaut: ein deutsches Wort, kein Name
        return "de"
    return "en" if w in _EN else ""


def klar(text: str) -> str | None:
    """"de" oder "en", wenn das deutlich ein ganzer Satz (oder Text) in dieser Sprache ist, sonst None: zu kurz, gemischt oder nur Namen."""
    treffer = [_treffer(w) for w in _woerter(text)]
    n = len(treffer)
    for sp, andere in (("de", "en"), ("en", "de")):
        ja, nein = treffer.count(sp), treffer.count(andere)
        if n < 3 or ja < (3 if n <= 4 else 2) or ja < n * (0.4 if n <= 8 else 0.28):
            continue
        if not nein or (ja >= 5 * nein and andere not in treffer[:2]):
            return sp
    return None


# -- Bittet er ausdrücklich um eine Sprache? ---------------------------------------------------------------------------------------------------
# "Antworte auf Englisch" und "Erklär mir das auf Englisch" meinen, was er hört. "Schreib die Mail auf Englisch", "Antworte ihr auf Englisch" und "Wie heisst
# das auf Englisch?" meinen einen Text: Geredet wird weiter wie bisher, die Sprache des Texts steht in seinem Auftrag, den Claude wörtlich bekommt.
_SPRACHEN = {"englisch": "en", "englische": "en", "english": "en", "deutsch": "de", "deutsche": "de", "german": "de"}
_AUF = r"(?:auf|in|ins|im)\s+(?:die\s+|das\s+)?(?P<sp>englisch|deutsch|english|german)(?:e|en)?\b"
_FUELL = r"(?:\s+(?:mir|uns|bitte|mal|doch|jetzt|immer|nur|ab|dann|me|us|please|now|only|it|es|das|dazu))*"
_REDE = re.compile(
    rf"\b(?:antworte?|antworten\s+sie|rede?|reden\s+sie|sprich|sprechen\s+sie|sags?|answer|reply|respond|speak|talk|say){_FUELL}\s+{_AUF}"
    rf"|\b(?:erklär\w*|erzähl\w*|beschreib\w*|fass\w*|sage?|explain|describe|summari[sz]e|tell)\b(?P<zwischen>[^.!?:;]{{0,120}}?)\s+{_AUF.replace('?P<sp>', '?P<sp2>')}"
    rf"|\b(?:speak|sprich|rede)\s+(?P<sp3>english|german|englisch|deutsch)\b", re.I)
# Dann ist ein Text für jemanden gemeint, nicht seine Antwort. Eine Mail darf er sich aber auf Englisch erklären lassen
_FUER_ANDERE = re.compile(r"\b(?:ihm|ihr|ihnen|denen|him|her|them|dem\s+chat|the\s+chat|schreib\w*|verfass\w*|formulier\w*|übersetz\w*|write|draft|translate|type|"
                          r"wie\s+(?:sagt|heisst)|was\s+heisst|how\s+do\s+(?:you|i)\s+say|wie\s+man)\b", re.I)
_BRIEF = re.compile(r"\b(?:mail\w*|e-?mails?|nachricht\w*|messages?|brief|letter|kommentar|comment)\b", re.I)


def wunsch(text: str) -> str | None:
    """Die Sprache, in der er die Antwort ausdrücklich hören will, sonst None."""
    ohne = _ZITAT.sub(" ", str(text or "")[:HOECHSTENS])
    for m in _REDE.finditer(ohne):
        davor = re.split(r"[.!?;]", ohne[:m.start()])[-1]
        if not (_FUER_ANDERE.search(davor) or _FUER_ANDERE.search(m[0]) or (m["sp"] and _BRIEF.search(m[0]))):
            return _SPRACHEN[(m["sp"] or m["sp2"] or m["sp3"]).lower()]
    return None


def fuer_satz(text: str, bisher: str) -> str:
    """In welcher Sprache dieser Satz behandelt wird. bisher: was gilt, wenn er es nicht deutlich anders sagt."""
    return wunsch(text) or klar(text) or bisher


def wie_im_text(text: str):
    """Fremder Text zum Vorlesen (Markiertes, die Antwort eines Chats): mit der Stimme seiner Sprache, nicht der des Auftrags."""
    return texte.in_sprache(klar(text) or texte.sprache())


# -- Häufige englische Wörter in deutschen Sätzen: So geschrieben spricht sie eine deutsche Stimme erträglich aus ------------------------------------
# Nur für das Ohr (mund.py), nie für Blase, Tafel oder das Fenster. Gross geschriebene Einträge gelten nur so ("Word" ja, "word" nein).
_KLANG = {
    "claude": "Klohd", "code": "Kohd", "codes": "Kohds", "commit": "Kommitt", "commits": "Kommitts", "committen": "kommitten", "committet": "kommittet", "committe": "kommitte", "push": "Pusch",
    "pushen": "puschen", "pushe": "pusche", "gepusht": "gepuscht", "tab": "Täb", "tabs": "Täbs", "workspace": "Wörkspeis", "workspaces": "Wörkspeises", "github": "Gitthab",
    "git": "Gitt", "youtube": "Juhtjuhb", "spotify": "Spottifei", "chrome": "Krohm", "browser": "Brauser", "chat": "Tschätt", "chats": "Tschätts", "download": "Daunlohd",
    "downloads": "Daunlohds", "upload": "Aplohd", "update": "Apdeht", "updates": "Apdehts", "branch": "Brahntsch", "merge": "Mördsch", "issue": "Ischuh", "issues": "Ischuhs",
    "request": "Rikwest", "requests": "Rikwests", "website": "Webseit", "google": "Guhgel", "gmail": "Dschimehl", "whatsapp": "Wottsäpp", "screenshot": "Skrienschott",
    "screenshots": "Skrienschotts", "review": "Riwjuh", "workflow": "Wörkfloh", "effort": "Effert", "server": "Sörwer", "changes": "Tschehndschis",
    "escape": "Eskehp", "return": "Ritörn", "file": "Feil", "files": "Feils",
    "Word": "Wörd", "Teams": "Tiems", "Zoom": "Suhm", "Slack": "Släck", "Edge": "Edsch", "Fable": "Fehbel", "Windows": "Windohs", "Excel": "Exel",
}
_KLANG_RE = re.compile(r"(?<![\w@./\\])(" + "|".join(sorted((re.escape(w) for w in _KLANG), key=len, reverse=True)) + r")(?![\w@\\]|[./]\w)", re.I)


def klang(text: str, sprache: str) -> str:
    """Der Text, wie ihn die Stimme bekommt."""
    if sprache != "de":
        return text
    return _KLANG_RE.sub(lambda m: _KLANG.get(m[0]) or _KLANG.get(m[0].lower()) or m[0], text)
