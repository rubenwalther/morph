"""One card and one yes for everything that belongs together: 34 files into the recycle bin, three
messages.

Pure logic without Windows. Here it says what is on the card (Collection.data; what it looks like is
only known to web/sammelkarte/sammelkarte.js and .css) and what a sentence takes off it
(Collection.take_out): "Yes, except the PDFs", "All but the screenshots", "Keep the invoice", "Yes,
but keep the PDFs". A click on an entry takes it off as well, the next one puts it back (click).

- The yes counts for exactly this list. A sentence only ever makes it smaller, and nothing is on it
  that was not there when the card opened.
- If it is clear what the user means, the rest goes ahead at once. Otherwise the program takes off
  what could be meant and asks again with the smaller card; if it finds nothing at all, with the
  same one.

Names of files are data: they are on the card, never in the log. There they are shown as they really
are; the page makes visible what one would not see otherwise (invisible characters, reversed writing
direction).
"""

from __future__ import annotations

import difflib
import itertools
import re
import unicodedata
from dataclasses import dataclass, field, replace
from typing import Any

from ..common.deeds import one_line
from ..common.texts import T, current_language
from .free_hand import do_it_yourself, yes_to_everything

# this many names are in the text (content), shared among all groups; after that only how many there
# are. The page shows all
NAMES_MAX = 24
# what leaves the PC is always shown in full: this much fits on one card
TEXTS_MAX, MESSAGES_MAX = 2400, 12
# this is how a click on an entry reaches the card (controls.py). Nobody can say or type that
CLICK = "\0posten:"
_ids = itertools.count(1)


@dataclass(frozen=True)
class Item:
    name: str  # as shown on the card: file or recipient
    group: str = ""
    size: int = 0
    text: str = ""  # the whole text of a message
    # what the part needs that then does it (files.Deletion)
    payload: Any = field(default=None, compare=False)
    nr: int = field(default=-1, compare=False)  # on this card: how the page recognises it


@dataclass
class Collection:
    """What the card is about.

    kind: papierkorb, verschieben (files outside the user's own folders) or nachrichten. items: what
    goes along; taken_out: what the user took off. Together they are always what was on the card
    when it opened.
    """

    kind: str
    items: tuple[Item, ...]
    taken_out: tuple[Item, ...] = ()
    id: str = ""

    def __post_init__(self) -> None:
        self.id = self.id or f"s{next(_ids)}"
        if any(item.nr < 0 for item in self.items):
            self.items = tuple(replace(item, nr=i) for i, item in enumerate(self.items))

    def numbers(self) -> list[int]:
        return sorted(item.nr for item in self.items)

    def how_many(self, count: int | None = None) -> str:
        count = len(self.items) if count is None else count
        return (
            T("sammel.nachrichten.eine" if self.kind == "nachrichten" else "sammel.papierkorb.eine")
            if count == 1
            else T(
                "dateien.dateien" if self.kind != "nachrichten" else "sammel.nachrichten.viele",
                n=count,
            )
        )

    def action(self) -> str:
        """What the card is called; texts.card_sentence turns it into the question."""
        return T(f"aktion.{self.kind}", name=self.how_many())

    def groups(self) -> list[tuple[str, list[Item]]]:
        out: dict[str, list[Item]] = {}
        for item in self.items:
            out.setdefault(item.group, []).append(item)
        return list(out.items())

    # -- What the page draws ----------------------------------------------------------------------
    def data(self) -> dict:
        """Only data, no looks, in the form that web/sammelkarte/sammelkarte.js expects.

        Everything that was ever on the card is always in it; "heraus" says what no longer goes
        along.
        """
        everything = sorted((*self.items, *self.taken_out), key=lambda item: item.nr)
        data = {
            "id": self.id,
            "sprache": current_language(),
            "heraus": [str(item.nr) for item in self.taken_out],
        }
        if self.kind == "nachrichten":
            return {
                **data,
                "art": "nachrichten",
                "aktion": "senden",
                "eintraege": [
                    {"id": str(item.nr), "name": item.name, "text": item.text}
                    for item in everything
                ],
            }
        groups: dict[str, list[dict]] = {}
        for item in everything:
            groups.setdefault(item.group, []).append(
                {
                    "id": str(item.nr),
                    "name": item.name,
                    "art": _icon(item.name),
                    "groesse": item.size,
                }
            )
        return {
            **data,
            "art": "dateien",
            "aktion": self.kind,
            "gruppen": [
                {"id": f"g{i}", "name": _in_sentence(name) or None, "eintraege": entries}
                for i, (name, entries) in enumerate(groups.items())
            ],
        }

    def example(self) -> str:
        """A sentence with which the user can take something off here, as the card shows it.

        Only one that really works.
        """
        if self.kind == "nachrichten":
            sentences = [T("sammel.ausser", was=item.name) for item in self.items[1:2]]
        else:
            sentences = [
                T("sammel.ausser_pdf"),
                *(
                    T("sammel.ausser", was=_in_sentence(name))
                    for name, _ in reversed(self.groups()[1:])
                    if name
                ),
            ]
        return next(
            (
                sentence
                for sentence in sentences
                if len(sentence) < 60
                and (result := self.take_out(sentence)) is not None
                and result[0] == "los"
                and len(result[1].items) < len(self.items)
            ),
            "",
        )

    def content(self) -> str:
        """The same as text: for everything that can only show text."""
        if self.kind == "nachrichten":
            return "\n\n".join(f"{item.name}: {item.text}" for item in self.items)
        groups = self.groups()
        return "\n\n".join(
            "\n".join(
                [
                    " · ".join(
                        x
                        for x in (
                            name,
                            str(len(items)),
                            size_text(sum(item.size for item in items)),
                        )
                        if x
                    ),
                    *(one_line(item.name, 90) for item in items[:k]),
                    *([T("sammel.weitere", n=len(items) - k)] if len(items) > k else []),
                ]
            )
            for (name, items), k in zip(
                groups, _share_out(NAMES_MAX, [len(items) for _, items in groups]), strict=True
            )
        )

    def sentence(self) -> str:
        """After the yes to several messages, if the user took some off before: the new number.

        The card is closed by then; with files it stays and shows it itself.
        """
        return T("sammel.nachrichten.los", rest=self.how_many(), n=len(self.taken_out))

    # -- What the user takes off ------------------------------------------------------------------
    def click(self, sentence: str) -> bool:
        """Did the user click on an entry (CLICK)? Then it no longer goes along, or goes along
        again.

        It never becomes more than what was on the card from the start.
        """
        if not sentence.startswith(CLICK):
            return False
        number = sentence[len(CLICK) :]
        included, excluded = (
            [item for item in items if str(item.nr) == number]
            for items in (self.items, self.taken_out)
        )
        if included:
            self.items, self.taken_out = (
                tuple(item for item in self.items if item.nr != included[0].nr),
                (*self.taken_out, *included),
            )
        elif excluded:
            self.items, self.taken_out = (
                tuple(sorted((*self.items, *excluded), key=lambda item: item.nr)),
                tuple(item for item in self.taken_out if item.nr != excluded[0].nr),
            )
        return True

    def take_out(self, sentence: str) -> tuple[str, Collection] | None:
        """What a sentence takes off the card.

        ("los", rest): clear, start at once. ("nochmal", rest or the same): not clear, ask again.
        ("nein", the same): the user wants to keep everything. None: the sentence takes nothing off.
        """
        if (result := _parse(sentence)) is None:
            return None
        kind, what, clear, said_no = result
        parts = [
            part
            for part in re.split(r"\s*,\s*|\s+(?:und|and|sowie|oder|or|plus)\s+", what)
            if part.strip()
        ]
        words = [word for word in (_content_words(part) for part in parts) if word is not None]
        if not words:  # "Keep them"; with "Leave it" the card knows by itself
            return (
                ("nein", self)
                if kind == "behalt"
                and re.search(r"\b(?:alles?|allen|sie|all|them|everything)\b", what)
                else None
                if kind in ("behalt", "hinten", "vorn")
                else ("nochmal", self)
            )
        meant: set[int] = set()
        for word in words:
            hits, certain = self._which(word)
            meant |= hits
            clear = clear and certain
        # "No, I don't want that", "Yes to everything, just don't delete": the card answers that as
        # always
        if not meant and (
            said_no
            or kind in ("hinten", "vorn")
            or yes_to_everything(sentence) is not None
            or do_it_yourself(sentence)
        ):
            return None
        leaving = set(range(len(self.items))) - meant if kind == "nur" and meant else meant
        staying = tuple(item for i, item in enumerate(self.items) if i not in leaving)
        # nothing found, or nothing would be left: then something was probably misunderstood
        if not leaving or not staying:
            return ("los", self) if clear and staying and meant else ("nochmal", self)
        return "los" if clear else "nochmal", Collection(
            self.kind,
            staying,
            (*self.taken_out, *(item for i, item in enumerate(self.items) if i in leaving)),
            self.id,
        )

    def _which(self, words: list[str]) -> tuple[set[int], bool]:
        """Which items does "invoice swisscom" or "old screenshots" mean, and is that certain?

        Several hits for a word in the singular are not: then Morph takes them all off and asks.
        """
        whole_group = {
            i
            for i, item in enumerate(self.items)
            if item.group
            and {_comparable(word) for word in words}
            <= {_comparable(word) for word in _words(item.group)}
        }
        # "the old ones" does not say which; "the duplicates" does, if a group is called just that
        if all(word in _ADJECTIVES for word in words):
            whole_group = {
                i
                for i in whole_group
                if all(word in _ADJECTIVES for word in _words(self.items[i].group))
            }
            return whole_group, bool(whole_group)
        if whole_group:
            nouns = [word for word in words if word not in _ADJECTIVES]
            return whole_group.union(*(self._one_word(word)[0] for word in nouns)) if len(
                words
            ) == len(nouns) else whole_group, True
        hit_sets, certain, singular = [], True, False
        for word in words:
            hits, how = self._one_word(word)
            if not hits:
                certain = False
                continue
            hit_sets.append(hits)
            certain, singular = certain and how != "aehnlich", singular or how == "einzahl"
        if not hit_sets:
            return set(), False
        everything = set.intersection(*hit_sets)
        if not everything:
            return set.union(*hit_sets), False
        return everything, certain and not (singular and len(everything) > 1)

    def _one_word(self, word: str) -> tuple[set[int], str]:
        """One word: (items, "mehrzahl", "einzahl" or "aehnlich")."""
        if word in _ADJECTIVES:
            return set(), ""
        if word in _NUMBERS or word.isdigit() and self.kind != "nachrichten" and len(word) < 3:
            return {
                i
                for i, item in enumerate(self.items)
                if word.isdigit()
                and int(word) in {int(digits) for digits in re.findall(r"\d+", item.name)}
            }, "aehnlich"
        kind = (
            next((k for k, (pattern, _) in _KINDS.items() if re.fullmatch(pattern, word)), "")
            if self.kind != "nachrichten"
            else ""
        )
        out = {i for i, item in enumerate(self.items) if kind and _KINDS[kind][1].search(item.name)}
        stem = _stem(word)
        out |= {
            i
            for i, item in enumerate(self.items)
            if _comparable(word) in {_comparable(x) for x in _words(item.group)}
        }
        if kind and out:
            return out | {
                i
                for i, item in enumerate(self.items)
                if len(stem) > 3 and stem in _plain(item.name)
            }, "einzahl" if word in _SINGULAR else "mehrzahl"
        if len(word) >= 3:
            how = "einzahl" if any(word in _plain(item.name) for item in self.items) else "mehrzahl"
            needle = word if how == "einzahl" else stem
            out |= {
                i
                for i, item in enumerate(self.items)
                if len(needle) >= 3
                and (
                    needle in _plain(item.name) if len(needle) > 3 else needle in _words(item.name)
                )
            }
            if out:
                return out, how
        return {
            i
            for i, item in enumerate(self.items)
            if len(word) >= 4
            and any(
                difflib.SequenceMatcher(None, word, x).ratio() >= 0.8 for x in _words(item.name)
            )
        }, "aehnlich"


def _share_out(room: int, counts: list[int]) -> list[int]:
    """How many names each group shows: one each in turn until there is no room left.

    So every group shows something.
    """
    out = [0] * len(counts)
    while room > 0 and any(shown < wanted for shown, wanted in zip(out, counts, strict=True)):
        for i, wanted in enumerate(counts):
            if out[i] < wanted and room > 0:
                out[i], room = out[i] + 1, room - 1
    return out


def displayable(name: str) -> str:
    """A name as Windows knows it, for the card: in full, also with invisible characters, the page
    shows them.

    Only what could not even be transmitted (half characters) becomes a question mark: otherwise the
    card would not arrive at all.
    """
    return name.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def _in_sentence(group: str) -> str:
    """How a group is called inside a sentence: "Alte Screenshots" becomes "alte Screenshots".

    On the card the number stands in front of it, in the example "ausser" (except).
    """
    first, _, rest = group.partition(" ")
    return f"{first.lower()} {rest}" if rest and first.casefold() in _ADJECTIVES else group


def _icon(name: str) -> str:
    """Which icon the page draws for it."""
    return next(
        (
            icon
            for kind, icon in (
                ("pdf", "pdf"),
                ("bild", "bild"),
                ("archiv", "zip"),
                ("programm", "paket"),
                ("word", "text"),
                ("text", "text"),
            )
            if _KINDS[kind][1].search(name)
        ),
        "sonst",
    )


def size_text(count: int) -> str:
    return (
        f"{count} B"
        if count < 1000
        else f"{count / 1e3:.0f} KB"
        if count < 1e6
        else f"{count / 1e6:.1f} MB"
        if count < 1e9
        else f"{count / 1e9:.1f} GB"
    )


# -- How the user says it -------------------------------------------------------------------------
def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()  # this also turns the sharp s into ss


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+|\d+", _plain(text))


def _stem(word: str) -> str:
    """Without the ending of the plural: "rechnungen", "screenshots", "alten"."""
    return re.sub(r"(?<=\w{3})(?:en|er|es|e|n|s)$", "", word)


def _comparable(word: str) -> str:
    """For comparing with the name of a group: "installern" and "installer" are the same."""
    return _stem(_stem(word))


_KINDS = {  # what files are called -> how to recognise them
    "pdf": (r"pdfs?|pdfdatei(?:en)?", re.compile(r"\.pdf$", re.I)),
    "screenshot": (
        r"screenshots?|bildschirmfotos?|bildschirmaufnahmen?",
        re.compile(r"screen\s?shot|bildschirm(?:foto|aufnahme)", re.I),
    ),
    "bild": (
        r"bild(?:er|ern)?|fotos?|images?|pictures?|photos?|pics",
        re.compile(r"\.(?:jpe?g|png|gif|webp|bmp|tiff?|heic|heif|svg)$", re.I),
    ),
    "video": (
        r"videos?|filme?n?|movies?",
        re.compile(r"\.(?:mp4|mkv|mov|avi|webm|wmv|m4v)$", re.I),
    ),
    "ton": (
        r"musik|music|lieder|songs?|audios?",
        re.compile(r"\.(?:mp3|wav|flac|m4a|ogg|aac|wma)$", re.I),
    ),
    "word": (r"word|worddokumente?|worddateien", re.compile(r"\.(?:docx?|odt|rtf)$", re.I)),
    "tabelle": (
        r"excel|exceldateien|exceltabellen|tabellen?|spreadsheets?",
        re.compile(r"\.(?:xlsx?|xlsm|ods|csv)$", re.I),
    ),
    "folien": (
        r"powerpoints?|präsentation(?:en)?|folien|slides|presentations?",
        re.compile(r"\.(?:pptx?|odp|key)$", re.I),
    ),
    "archiv": (
        r"zips?|archive?|zipdateien|archives",
        re.compile(r"\.(?:zip|rar|7z|tar|gz)$", re.I),
    ),
    "programm": (
        r"programme?n?|installer[ns]?|installationsdatei(?:en)?|setups?|exes?|programs?",
        re.compile(r"\.(?:exe|msi|msix|appinstaller)$", re.I),
    ),
    "text": (r"textdatei(?:en)?|txts?", re.compile(r"\.(?:txt|md)$", re.I)),
    **{
        entries: (rf"{entries}s?", re.compile(rf"\.{entries}$", re.I))
        for entries in (
            "jpg",
            "png",
            "docx",
            "xlsx",
            "pptx",
            "iso",
            "csv",
            "msi",
            "tex",
            "py",
            "java",
            "html",
            "json",
        )
    },
}
_SINGULAR = frozenset(
    """
        pdf pdfdatei screenshot bildschirmfoto bildschirmaufnahme bild foto image picture photo
        video film movie song audio worddokument tabelle spreadsheet präsentation presentation zip
        archiv programm installer installationsdatei setup exe program textdatei txt
        """.split()
) - {"installer"}
_NUMBERS = frozenset(
    """
        eins zwei drei vier fünf sechs sieben acht neun zehn two three four five six seven eight
        nine ten erste ersten erster letzte letzten letzter first last
        """.split()
)
# on its own such a word does not say what is meant
_ADJECTIVES = frozenset(
    """
        alte alten alter altes neue neuen neuer neues grosse grossen kleine kleinen doppelte
        doppelten old new big small
        """.split()
)
_FILLER = frozenset(
    """
        der die das den dem des ein eine einen einer mein meine meinen meiner deine alle allen alles
        beide beiden diese diesen dieser dieses dort da hier drin drinnen dran drauf liegen stehen
        bleiben bleibt lassen lass lasse behalten behalt behalte bitte auch noch aber ja mal doch
        lieber jetzt dann nicht raus heraus weg aus an von vom mit im in namens namen heisst heissen
        es sie ihn mir ich will möchte brauche brauch datei dateien nachricht nachrichten mail
        sachen dinge the a an all my both this that those these file files message messages one ones
        it them in there here alone out be please too also though of to for named called with name i
        need want still keep leave stay soll sollen löschen senden schicken abschicken wegwerfen not
        and und dass wegen anderen
        """.split()
)
# "without me", "without asking": that takes nothing off
_NEVER = frozenset(
    "mich mir fragen fragt nachfragen nachzufragen zu frage me asking ask worte wort words".split()
)

_YES = (
    r"(?:ja+|jawohl|jo|jep|ok|okay|gut|klar|gerne?|passt|genau|yes|yeah|yep|sure|fine|great|"
    r"go\s+ahead|do\s+it|mach(?:s|\s+(?:das|es|mal))?|los)"
)
# What may stand before the exception without changing the meaning. Checked word by word: a pattern
# for it needed half a minute with a long sentence
_BEFOREHAND = frozenset(
    """
        ja jaa jawohl jo jep ok okay gut klar gern gerne passt genau yes yeah yep sure fine great go
        ahead do it mach machs das es mal los lösch lösche löschen wirf schmeiss leg tu nimm schick
        schicke schicken sende send senden delete remove trash throw zu to alle allen allem alles
        andere anderen anderes übrige übrigen rest sie die den der dem all everything them of the
        those other others else away weg in ab papierkorb bin bitte aber but just einfach doch jetzt
        dann also and und raus dateien files nachrichten messages
        """.split()
)
_AGREES = re.compile(
    rf"\b(?:{_YES}|alles?|allen|all|everything|lösch(?:e|en)?|delete|send|schick(?:e|en)?)\b"
)
_STARTS_WITH_NO = re.compile(r"^(?:nein|nee|ne|nö|no|nope|halt|stopp?|warte|wait)\b[\s,]*")
_EXCEPT = re.compile(
    r"\b(?:ausser|ausgenommen|bis\s+auf|mit\s+ausnahme\s+(?:von|der|des)|abgesehen\s+von|ohne|"
    r"(?:aber|nur|bloss|and|but|just)\s+(?:bitte\s+)?(?:nicht|not)|except(?:\s+for)?|apart\s+from|"
    r"aside\s+from|other\s+than|excluding|without)\b"
)
_KEEP = re.compile(
    r"\b(?:lass(?:e|en)?|behalt(?:e|en)?|keep|leave|spare|skip|nimm(?=.*\b(?:raus|heraus|aus)\b)|"
    r"take(?=.*\bout\b))\b"
)
_ONLY = re.compile(r"\b(?:nur|bloss|only|just)\b")
_NOT_AT_END = re.compile(
    r"\b(?:nicht|not|behalten|behalte\s+ich|raus|bleiben|bleibt|stays?)\s*$|\bnicht\s+(?:löschen|"
    r"senden|schicken|abschicken|wegwerfen)$|\b(?:brauch\w*|will|möchte|need|want)\s+(?:ich|i)\b|"
    r"\bi\s+(?:still\s+)?(?:need|want)\b|\bich\s+(?:brauch\w*|will)\b"
)
_NOT_AT_START = re.compile(r"^(?:nicht|not)\s+")
_AFTERTHOUGHT = re.compile(
    r"[\s,]*\b(?:(?:die|das|den|der|sie|es|they|those|it)\s+)?(?:brauche?|will|"
    r"möchte)\s+ich(?:\s+(?:noch|behalten|selber|selbst))*\b|[\s,]*\bi\s+(?:still\s+)?(?:need|"
    r"want)(?:\s+(?:it|them|those|that|to\s+keep(?:\s+(?:it|them))?))?(?=\s*$)"
)


def _parse(sentence: str) -> tuple[str, str, bool, bool] | None:
    """(kind, what the user names, is it clearly a yes to the rest?, did they begin with no?).

    None: the sentence takes nothing off.
    """
    text = _plain(sentence or "")
    if not text.strip() or len(text) > 300:
        return None
    clear = "?" not in text
    text = re.sub(r"(?<=\w)['’](?=s\b)", "", text)
    text = " ".join(
        re.sub(
            r"[^\w\s,]",
            " ",
            re.sub(r"(?<!\d)[.;:!?]+(?=\s|$)|\s[\u2013-]\s", " , ", text).replace(".", " "),
        ).split()
    ).strip(" ,")
    rest = _STARTS_WITH_NO.sub("", text)
    said_no = rest != text
    if (match := _EXCEPT.search(rest)) is not None:
        kind = "ausser"
    elif (match := _KEEP.search(rest)) is not None and re.sub(
        r"\bich\b", "", rest[match.end() :]
    ).strip(" ,"):
        kind = "behalt"
    elif (match := _ONLY.search(rest)) is not None and not _NOT_AT_END.search(rest):
        kind = "nur"
    elif (match := _NOT_AT_START.match(rest)) is not None:
        kind = "vorn"
    elif _NOT_AT_END.search(rest):
        start = next(
            (x.start() for x in re.finditer(r"\w+", rest) if x[0] not in _BEFOREHAND), len(rest)
        )
        agreed = re.search(rf"\b{_YES}\b", rest[:start]) is not None
        what = _AFTERTHOUGHT.sub(" ", rest[start:] or rest)
        return (
            "hinten",
            what if what.strip(" ,") else rest,
            clear and agreed and not said_no,
            said_no,
        )
    else:
        return None
    before, what = (
        rest[: match.start()].strip(" ,"),
        _AFTERTHOUGHT.sub(" ", rest[match.end() :]).strip(" ,"),
    )
    words = set(_words(what))
    if not words or words <= _NEVER | _FILLER and words & _NEVER:
        return None
    # something else stands before it: "Wait, that's a lot, keep the PDFs"
    if not set(re.findall(r"\w+", before)) <= _BEFOREHAND:
        clear = False
    if kind in ("nur", "vorn") and not _AGREES.search(before):
        clear = False
    return kind, what, clear and not said_no, said_no


def _content_words(part: str) -> list[str] | None:
    """The words that matter; None if none is left ("the", "also")."""
    content = [x for x in _words(part) if x not in _FILLER]
    return content or None
