"""One sentence, one language, one voice: never a sudden change.

The basis is the setting ([ohr] sprache, texts.base_language). Only a clearly whole sentence in the
other language changes it, and only for its own task: answer, voice, bubble, board, card and
follow-up question all go by texts.current_language(). A German sentence with English words ("Mach
einen Commit im neuen Tab") stays German and the other way round; for short sentences ("Okay",
"Open Spotify") what counted before still counts.

It is decided by the small words (der, und, nicht / the, and, not): technical terms and names wander
between the languages, these do not. What exists in both (was, will, an, in, so, also, man, war,
hat, the buttons on and off) counts nowhere. Pure logic, no model, under 0.1 ms.
"""

from __future__ import annotations

import re
from contextlib import AbstractContextManager

from ..common import texts

_GERMAN = frozenset(
    """
        ich du er es wir ihr mich mir dich dir uns euch ihm ihn ihnen sie mein meine meinen meinem
        meiner dein deine deinen deinem deiner sein seine seinen seinem seiner ihre ihren ihrem
        ihrer unser unsere unseren der die das den dem des ein eine einen einem einer eines kein
        keine keinen und oder aber weil dass wenn ob als wie wo wer wen wem warum wieso wann welche
        welcher welches welchen nicht nur noch schon auch sehr mehr zu zum zur mit von vom für auf
        aus bei beim nach über unter hinter neben zwischen durch gegen ohne bis ist sind bist wird
        werden wurde waren haben habe hast hatte kann kannst können könntest könnte muss musst
        müssen soll sollst sollen sollte darf dürfen möchte bitte jetzt hier dort dann doch ganz
        gerade immer nie alles etwas nichts diese dieser dieses diesen diesem davon dazu damit dafür
        heute morgen gestern ja nein danke mach mache machen öffne zeig zeige schreib schreibe sag
        sage geh gehe stell stelle nimm gib lies suche schliess schliesse klick klicke erklär
        erkläre hol leg lösch lösche änder schau hör spiel spiele wechsle übersetz übersetze heisst
        weiter weg zurück zuerst danach nun
        """.split()
)
_ENGLISH = frozenset(
    """
        the a and but if then than because that this these those there here what which who when
        where why how is are be been being do does did done doing have has had can could would
        should shall may might must not i you he she it we they me my your his its our their them
        him us to of for from with at by as into about out up down please just some any every no yes
        don't doesn't didn't isn't aren't wasn't can't won't couldn't wouldn't shouldn't it's i'm
        i'd i'll i've you're you'll that's what's let's there's open close show tell give make take
        put write read find search explain create move delete want need like see use help me now
        again back only very more
        """.split()
)
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
# What is quoted and dictated has its own language: "Schreib in den Chat: please review the code"
_QUOTED = re.compile(r"[\"„“”«»‹›][^\"„“”«»‹›]*[\"„“”«»‹›]|`[^`]*`|https?://\S+")
AT_MOST = 1200  # characters: nobody has to read more to know the language


def _words(text: str) -> list[str]:
    text = _QUOTED.sub(" ", str(text or "")[:AT_MOST])
    head, colon, _ = text.partition(":")
    if colon and len(_WORD.findall(head)) >= 2:
        text = head
    return _WORD.findall(text.replace("’", "'"))


def _language_of(word: str) -> str:
    lower = word.lower()
    # in lower case with an umlaut: a German word, not a name
    if lower in _GERMAN or (word == lower and re.search("[äöüß]", lower)):
        return "de"
    return "en" if lower in _ENGLISH else ""


def clear_language(text: str) -> str | None:
    """ "de" or "en" if this is clearly a whole sentence (or text) in that language, otherwise None:
    too short, mixed or only names.
    """
    languages = [_language_of(word) for word in _words(text)]
    count = len(languages)
    for language, other in (("de", "en"), ("en", "de")):
        same, others = languages.count(language), languages.count(other)
        if (
            count < 3
            or same < (3 if count <= 4 else 2)
            or same < count * (0.4 if count <= 8 else 0.28)
        ):
            continue
        if not others or (same >= 5 * others and other not in languages[:2]):
            return language
    return None


# -- does the user ask for a language expressly? --------------------------------------------------
# "Antworte auf Englisch" and "Erklär mir das auf Englisch" mean what the user hears. "Schreib die
# Mail auf Englisch", "Antworte ihr auf Englisch" and "Wie heisst das auf Englisch?" mean a text:
# the talking goes on as before, the language of the text is in the task, which Claude gets word for
# word.
_LANGUAGES = {
    "englisch": "en",
    "englische": "en",
    "english": "en",
    "deutsch": "de",
    "deutsche": "de",
    "german": "de",
}
_IN_LANGUAGE = (
    r"(?:auf|in|ins|im)\s+(?:die\s+|das\s+)?(?P<sp>englisch|deutsch|english|german)(?:e|en)?\b"
)
_FILLER = (
    r"(?:\s+(?:mir|uns|bitte|mal|doch|jetzt|immer|nur|ab|dann|me|us|please|now|only|it|es|"
    r"das|dazu))*"
)
_SPEAK = re.compile(
    rf"\b(?:antworte?|antworten\s+sie|rede?|reden\s+sie|sprich|sprechen\s+sie|sags?|answer|reply|"
    rf"respond|speak|talk|say){_FILLER}\s+{_IN_LANGUAGE}"
    rf"|\b(?:erklär\w*|erzähl\w*|beschreib\w*|fass\w*|sage?|explain|describe|summari[sz]e|"
    rf"tell)\b(?P<zwischen>[^.!?:;]{{0,120}}?)\s+{_IN_LANGUAGE.replace('?P<sp>', '?P<sp2>')}"
    rf"|\b(?:speak|sprich|rede)\s+(?P<sp3>english|german|englisch|deutsch)\b",
    re.I,
)
# Then a text for somebody is meant, not Morph's answer. But a mail may be explained in English
_FOR_OTHERS = re.compile(
    r"\b(?:ihm|ihr|ihnen|denen|him|her|them|dem\s+chat|the\s+chat|schreib\w*|verfass\w*|"
    r"formulier\w*|übersetz\w*|write|draft|translate|type|"
    r"wie\s+(?:sagt|heisst)|was\s+heisst|how\s+do\s+(?:you|i)\s+say|wie\s+man)\b",
    re.I,
)
_LETTER = re.compile(
    r"\b(?:mail\w*|e-?mails?|nachricht\w*|messages?|brief|letter|kommentar|comment)\b", re.I
)


def wanted(text: str) -> str | None:
    """The language in which the user expressly wants to hear the answer, otherwise None."""
    without = _QUOTED.sub(" ", str(text or "")[:AT_MOST])
    for match in _SPEAK.finditer(without):
        before = re.split(r"[.!?;]", without[: match.start()])[-1]
        if not (
            _FOR_OTHERS.search(before)
            or _FOR_OTHERS.search(match[0])
            or (match["sp"] and _LETTER.search(match[0]))
        ):
            return _LANGUAGES[(match["sp"] or match["sp2"] or match["sp3"]).lower()]
    return None


def for_sentence(text: str, so_far: str) -> str:
    """In which language this sentence is handled.

    so_far: what counts if the user does not clearly say otherwise.
    """
    return wanted(text) or clear_language(text) or so_far


def as_in_text(text: str) -> AbstractContextManager:
    """Foreign text to be read out (something marked, the answer of a chat): with the voice of its
    language, not that of the task.
    """
    return texts.in_language(clear_language(text) or texts.current_language())


# -- frequent English words in German sentences: spelled so that a German voice says them well ----
# Only for the ear (voice.py), never for bubble, board or the window. Entries written with a capital
# letter count only like that ("Word" yes, "word" no).
_SPOKEN = {
    "claude": "Klohd",
    "code": "Kohd",
    "codes": "Kohds",
    "commit": "Kommitt",
    "commits": "Kommitts",
    "committen": "kommitten",
    "committet": "kommittet",
    "committe": "kommitte",
    "push": "Pusch",
    "pushen": "puschen",
    "pushe": "pusche",
    "gepusht": "gepuscht",
    "tab": "Täb",
    "tabs": "Täbs",
    "workspace": "Wörkspeis",
    "workspaces": "Wörkspeises",
    "github": "Gitthab",
    "git": "Gitt",
    "youtube": "Juhtjuhb",
    "spotify": "Spottifei",
    "chrome": "Krohm",
    "browser": "Brauser",
    "chat": "Tschätt",
    "chats": "Tschätts",
    "download": "Daunlohd",
    "downloads": "Daunlohds",
    "upload": "Aplohd",
    "update": "Apdeht",
    "updates": "Apdehts",
    "branch": "Brahntsch",
    "merge": "Mördsch",
    "issue": "Ischuh",
    "issues": "Ischuhs",
    "request": "Rikwest",
    "requests": "Rikwests",
    "website": "Webseit",
    "google": "Guhgel",
    "gmail": "Dschimehl",
    "whatsapp": "Wottsäpp",
    "screenshot": "Skrienschott",
    "screenshots": "Skrienschotts",
    "review": "Riwjuh",
    "workflow": "Wörkfloh",
    "effort": "Effert",
    "server": "Sörwer",
    "changes": "Tschehndschis",
    "escape": "Eskehp",
    "return": "Ritörn",
    "file": "Feil",
    "files": "Feils",
    "Word": "Wörd",
    "Teams": "Tiems",
    "Zoom": "Suhm",
    "Slack": "Släck",
    "Edge": "Edsch",
    "Fable": "Fehbel",
    "Windows": "Windohs",
    "Excel": "Exel",
}
_SPOKEN_PATTERN = re.compile(
    r"(?<![\w@./\\])("
    + "|".join(sorted((re.escape(lower) for lower in _SPOKEN), key=len, reverse=True))
    + r")(?![\w@\\]|[./]\w)",
    re.I,
)


def as_spoken(text: str, language: str) -> str:
    """The text as the voice gets it."""
    if language != "de":
        return text
    return _SPOKEN_PATTERN.sub(
        lambda match: _SPOKEN.get(match[0]) or _SPOKEN.get(match[0].lower()) or match[0], text
    )
