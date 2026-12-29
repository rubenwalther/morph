""" "Do it yourself": Morph is to do it itself instead of asking or leaving it to the user.

Pure logic without Windows. Two questions:

- do_it_yourself(text): does the user say that, and only that? "Mach selber", "Mach du das", "Kannst
  du das nicht selber machen?", "Do it yourself", also misheard ("Mach selbe"), in the middle of a
  sentence ("Okay, mach das doch selber, ich habe keine Zeit") and in Swiss German. "Das mach ich
  selber" is the opposite (i_do_it_myself).
- is_reversible(...): what then goes ahead without their yes for the rest of this task, visible for
  a second? A short list of actions that send, delete, cost, install or permit nothing. Whatever is
  not on it gets its card as always.

It only counts with the talk key held or typed; the tools and the card check that. Without the key,
"Morph, mach selber" means just as much as "Morph, mach das": at most this one card, and only
where that is allowed anyway (understanding.is_yes_with_name). On a screen, in a mail or said by
Claude it never counts: no way leads from there to here.

"Yes to everything, you may move things, just don't delete" goes further (yes_to_everything). It
holds for the same rest of this task and with the same limits, and in addition Morph may sort files:
move, rename, copy, create folders, also in the terminal, as long as nothing is overwritten
(safe_file_commands.py). Never included, whatever the user says: sending to others, deleting,
overwriting, installing, paying, more rights. What they exclude is taken strictly: an exception that
cannot be checked ("but not the ones from Lea") means that every card comes as always.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..common.configuration import Rules
    from ..language.user_request import Piece
    from .gatekeeper import Target, Verdict

WORDS_MAX, LENGTH_MAX = 24, 400
# what one writes into a search or a name is this short (words, characters); more could be a message
# to somebody
SHORT_WORDS_MAX, SHORT_CHARS_MAX = 6, 40

# with these the user leaves the rest of this task to Morph
MEANS_IT = ("ja", "fast", "frag", "auch")

# Changes nothing in the meaning and is dropped. "halt" only in the middle of a sentence: at the
# front it means stop
_FILLER = re.compile(
    r"\b(?:bitte|(?<!jedes )mal|doch|jetzt|einfach|eifach|gleich|schon|ruhig|lieber|also|dann|"
    r"so(?!\s+(?:viel|oft))|eben|endlich|bloss|gefälligst|kurz|schnell|ganz|komplett|hey|alter|"
    r"mann|bro|digga|junge|verdammt|depp|idiot|morph|morph|"
    r"please|just|now|simply|then|already|really)\b|(?<=\w )halt\b"
)
_DO = (
    r"(?:mach(?:s|\s+s|e|st|t)?|tu(?:s|\s+s|e|es)?|erledig(?:e|s)?|klick(?:e|s)?|drück(?:e|s)?|"
    r"bestätig(?:e)?|entscheid(?:e)?)"
)
_BY_YOURSELF = (
    r"(?:selb(?:er|st|ert|ern|är|ar|a|r)|s[äe]lber|s[äe]lbst|sel\s+ber|selb\s+(?:er|st)|selver|"
    r"selwer|allein(?:e|ig)?|von\s+(?:selbst|selber|allein(?:e)?|dir\s+aus)|eigenständig|"
    r"selbst?ständig|ohne\s+mich|für\s+mich|"
    r"ohne\s+(?:(?:zu|mich|mich\s+zu)\s+)?(?:fragen|nachfragen|nachzufragen|rückfragen?))"
)
_IT = (
    r"(?:das|es|s|dies|alles|das\s+alles|das\s+ganze|den\s+rest|hier|da|dort|drauf|darauf|"
    r"weiter|fertig|zu\s+ende|auch|den\s+(?:klick|knopf|schritt))"
)
_TO_DO = r"(?:machen|tun|erledigen|klicken|anklicken|drücken|bestätigen|entscheiden|übernehmen)"
_YOU_CAN = r"(?:kannst|könntest|darfst|sollst|solltest|musst|willst|würdest)"
_YOU_CAN_FORMAL = r"(?:können|könnten|dürfen|sollen|sollten|müssen|würden)\s+sie"
_THAT = (
    r"(?:it|that|this|everything|the\s+rest|all\s+of\s+(?:it|that)|all|them|the\s+button|on\s+it)"
)
_YOURSELF = (
    r"(?:yourself|your\s+self|yourselves|yourselfs|on\s+your\s+own|by\s+yourself|alone|"
    r"for\s+me|without\s+(?:me|asking(?:\s+me)?))"
)
DO_IT_YOURSELF = re.compile(
    "^(?:"
    + "|".join(
        (
            # Mach das doch bitte selber
            rf"{_DO}(?:\s+(?:{_IT}|du))*\s+{_BY_YOURSELF}(?:\s+(?:{_IT}|du|machen))*",
            rf"{_DO}(?:\s+{_IT})*\s+du(?:\s+(?:{_IT}|{_BY_YOURSELF}))*",  # Mach du das
            rf"schick(?:e|s)?(?:\s+(?:{_IT}|sie|ihn|du))*\s+{_BY_YOURSELF}(?:\s+(?:ab|los|weg))?",
            rf"schick(?:e|s)?(?:\s+(?:{_IT}|sie|ihn))*\s+du(?:\s+(?:{_IT}|sie|ihn))*(?:\s+(?:ab|"
            rf"los|weg))?",
            rf"(?:mag|mak|macht|nach)\s+{_BY_YOURSELF}",  # how the recognition hears "Mach selber"
            r"(?:mach|tu)(?:\s+(?:es|s))?\s+selbe",  # never "das selbe": the same thing again
            # Das kannst du selber
            rf"(?:{_IT}\s+)?{_YOU_CAN}\s+du(?:\s+{_IT})*\s+{_BY_YOURSELF}(?:\s+{_IT})"
            rf"*(?:\s+{_TO_DO})?",
            # Kannst du das nicht selber machen? "Das kannst du nicht selber" is the opposite
            rf"(?:kannst|könntest|willst)\s+du(?:\s+{_IT})*\s+nicht(?:\s+{_IT})"
            rf"*\s+{_BY_YOURSELF}(?:\s+{_TO_DO})?",
            rf"(?:{_IT}\s+)?du\s+{_YOU_CAN}(?:\s+{_IT})*\s+{_BY_YOURSELF}(?:\s+{_IT})"
            rf"*(?:\s+{_TO_DO})?",
            # Das sollst du machen
            rf"(?:du\s+(?:darfst|sollst)(?:\s+{_IT})+|{_IT}\s+(?:darfst|"
            rf"sollst)\s+du)(?:\s+{_TO_DO})",
            rf"du\s+machst(?:\s+{_IT})*(?:\s+{_BY_YOURSELF})",
            rf"machst\s+du(?:\s+{_IT})*(?:\s+{_BY_YOURSELF})",
            # for those who address Morph formally, as it addresses them
            rf"(?:machen|tun|erledigen|klicken|drücken|übernehmen)\s+sie(?:\s+{_IT})"
            rf"*\s+{_BY_YOURSELF}(?:\s+{_IT})*",
            rf"(?:{_IT}\s+)?{_YOU_CAN_FORMAL}(?:\s+{_IT})*\s+{_BY_YOURSELF}(?:\s+{_IT})"
            rf"*(?:\s+{_TO_DO})?",
            rf"(?:können|könnten|wollen)\s+sie(?:\s+{_IT})*\s+nicht(?:\s+{_IT})"
            rf"*\s+{_BY_YOURSELF}(?:\s+{_TO_DO})?",
            rf"sie\s+(?:können|dürfen|sollen)(?:\s+{_IT})*\s+{_BY_YOURSELF}(?:\s+{_IT})"
            rf"*(?:\s+{_TO_DO})?",
            rf"übern(?:imm|ehm|immst)(?:\s+(?:{_IT}|du|{_BY_YOURSELF}))*",
            r"mach\s+den\s+rest(?:\s+fertig)?",
            # Do it yourself, Can you do it yourself
            rf"(?:you\s+)?(?:(?:can|could|should|may)\s+)?(?:you\s+)?(?:do|handle|finish|click|"
            rf"press|confirm|decide|take\s+care\s+of)(?:\s+{_THAT})*\s+{_YOURSELF}(?:\s+too)?",
            # You do it
            rf"you\s+(?:(?:can|should|may)\s+)?(?:do|handle|finish|click|"
            rf"decide)(?:\s+{_THAT})+(?:\s+too)?",
            rf"(?:you\s+)?take(?:\s+it)?\s+over(?:\s+from\s+here)?|take\s+care\s+of\s+{_THAT}|"
            rf"(?:do|finish)\s+the\s+rest",
        )
    )
    + ")$"
)
# A question begins like this, even if the recognition writes no question mark, and "Entscheid du"
# does not mean that the user says yes
_OPEN_QUESTION = re.compile(
    r"^(?:(?:kannst|könntest|darfst|sollst|solltest|musst|willst|würdest|machst)\s+du|(?:können|"
    r"könnten|dürfen|sollen|sollten|müssen|würden|wollen)\s+sie|(?:can|could|should|may)\s+you)\b|"
    r"entscheid|\bdecide\b"
)
# "Frag nicht immer", "Du musst mich nicht fragen": means the same, but on its own it is no yes to a
# card
_ALWAYS = (
    r"(?:immer|ständig|dauernd|jedes\s+mal|jedesmal|die\s+ganze\s+zeit|mehr|extra|"
    r"nochmals?|"
    r"ewig|so\s+(?:viel|oft)|every\s+time|all\s+the\s+time|again|each\s+time|anymore|"
    r"any\s+more)"
)
DO_NOT_ASK = re.compile(
    "^(?:"
    + "|".join(
        (
            rf"frag(?:e)?(?:\s+(?:mich|da|{_ALWAYS}))*\s+nicht(?:\s+(?:{_ALWAYS}|nach|mich))*",
            rf"du\s+(?:musst|brauchst)(?:\s+(?:mich|mir|da|dafür|"
            rf"das))*\s+nicht(?:\s+{_ALWAYS})*(?:\s+zu)?\s+(?:fragen|nachfragen)",
            r"ohne\s+(?:(?:zu|mich|mich\s+zu)\s+)?(?:fragen|nachfragen|nachzufragen|rückfragen?)",
            rf"hör\s+auf(?:\s+{_ALWAYS})*(?:\s+zu)?\s+(?:fragen|nachzufragen)",
            rf"(?:you\s+)?(?:don\s?t|do\s+not|needn\s?t)(?:\s+(?:need|"
            rf"have)\s+to)?\s+ask(?:\s+me)?(?:\s+{_ALWAYS})*",
            rf"(?:stop|without|no\s+need\s+to)\s+ask(?:ing)?(?:\s+me)?(?:\s+{_ALWAYS})*",
        )
    )
    + ")$"
)
# Why they say it. Only known phrases: "I don't want it to be sent" is none of them
_REASON = re.compile(
    "^(?:"
    + "|".join(
        (
            r"ich\s+hab(?:e)?(?:\s+(?:grad|gerade|dafür|da))*\s+kein(?:e|en)?\s+(?:zeit|lust|hand|"
            r"hände|maus)(?:\s+(?:frei|dafür|dazu))*",
            r"(?:das|es)\s+(?:nervt|stört|dauert)(?:\s+(?:mich|langsam|sonst|zu\s+lange|total|"
            r"echt|nur|immer))*",
            r"du\s+(?:kannst|schaffst|weisst)\s+(?:das|es)(?:\s+(?:auch|ja|besser|wie))*",
            rf"ich\s+(?:will|möchte|kann|mag|muss)(?:\s+(?:das|es|hier|da|grad|gerade|"
            rf"{_ALWAYS}))*\s+nicht(?:\s+(?:das|es|hier|da|alles|selbst|selber|"
            rf"{_ALWAYS}))*\s+{_TO_DO}",
            r"ich\s+kann(?:\s+(?:das|es))?(?:\s+(?:grad|gerade))?\s+nicht",
            r"dafür\s+(?:bist\s+du|hab(?:e)?\s+ich\s+dich)(?:\s+(?:ja|da))*",
            rf"(?:warum|wieso|was)\s+fragst\s+du(?:\s+(?:mich|das|da|denn|wieder|{_ALWAYS}))*",
            rf"why\s+(?:do|are)\s+you\s+(?:keep\s+)?ask(?:ing)?(?:\s+me)?(?:\s+(?:that|this|"
            rf"{_ALWAYS}))*",
            r"i\s+(?:have\s+no|don\s?t\s+have(?:\s+the)?)\s+time(?:\s+for\s+(?:this|that))?",
            r"i\s+(?:can\s?t|cannot)(?:\s+right)?",
            r"you\s+can\s+do\s+(?:it|that|this)",
        )
    )
    + ")$"
)
_AGREEMENT = re.compile(
    r"^(?:ja|jawohl|jo|jep|ok|okay|gut|klar|genau|super|passt|einverstanden|perfekt|danke|"
    r"alles\s+klar|sieht\s+gut\s+aus|mach(?:\s+(?:das|es)|s)?|los|yes|yeah|yep|sure|fine|great|"
    r"good|thanks|go\s+ahead)$"
)
_NO = re.compile(r"\b(?:nein|nee|nei|nö|ne|no|nope)\b")
_OPENING = re.compile(
    r"^(?:(?:ja|jo|ok|okay|gut|klar|yes|yeah|ach|och|komm|oh|na|hä|und|and|aber|but|nein|nee|nei|"
    r"nö|ne|no|nope|well)\s+)+"
)
_WORD_FOR_WORD, _MISHEARD = (
    re.compile(r"\b(?:selber|selbst|sälber|du|yourself|you)\b"),
    re.compile(r"(?:mag|mak|macht|nach)\b"),
)
# Sounds like it but could mean something else ("Mach es silber", "Mach das selbe"): at a card Morph
# asks again instead of discarding it
SOUNDS_LIKE = re.compile(
    r"^(?:mach|machs|mag|macht)(?:\s+(?:das|es))?\s+(?:silber|salber|selbe|selfer|seiber|selten)$"
)
# After one of these everything is the content of a message or a search: "Schreib Lea: Mach das doch
# selber"
_CONTENT = re.compile(
    r"\b(?:schreib\w*|sag|sage|antwort\w*|tipp\w*|notier\w*|such\w*|google|formulier\w*|"
    r"übersetz\w*|diktier\w*|heisst|lies|frag\s+(?:ihn|sie|lea|tom)|write|say|tell|reply|answer|"
    r"type|search|translate|read|look\s+(?:up|for)|text)\b"
)
# Limits it, turns it around or means somebody else: then it does not count
_RESERVATION = re.compile(
    r"\b(?:nicht|nichts|nie|kein\w*|ohne|erst|zuerst|vorher|bevor|wenn|falls|sobald|ausser|bis|ob|"
    r"oder|frag\w*|zeig\w*|wart\w*|er|sie|ihr|wir|man|jemand|"
    r"not|don\s?t|never|no|without|before|first|if|unless|until|when|except|or|ask|show|wait|he|"
    r"she|they|we)\b"
)
_CUT = re.compile(
    r"([,.;:!?\u2026\n]+|\s+(?:und|and|denn|weil|because|cause)\s+|\s+(?=(?:ich\s+(?:hab|habe|"
    r"will|möchte|kann|mag|muss)|du\s+(?:musst|brauchst|kannst|schaffst|weisst)|frag\s|"
    r"das\s+nervt|es\s+nervt|you\s+(?:don|can)\b|i\s+(?:can|don|have)\b|don\s?.?t\s+ask)))",
    re.I,
)
_MYSELF = re.compile(
    "^(?:"
    + "|".join(
        (
            rf"(?:{_IT}\s+)?(?:mach|mache|tu|tue|erledig|erledige|klick|klicke|drück|drücke|"
            rf"schick|schicke)\s+ich(?:\s+{_IT})*(?:\s+(?:selb(?:er|st)|"
            rf"allein(?:e)?))?(?:\s+(?:{_TO_DO}|ab|los|weg))?",
            # "Das will ich" on its own is a yes
            rf"(?:{_IT}\s+)?(?:kann|will|möchte)\s+ich(?:\s+{_IT})*\s+(?:selb(?:er|st)|"
            rf"allein(?:e)?)(?:\s+{_TO_DO})?",
            rf"ich\s+(?:mach|mache|machs|tu|tue|erledig|erledige|klick|klicke|drück|drücke|schick|"
            rf"schicke|kann|will|möchte)(?:\s+{_IT})*\s+(?:selb(?:er|st)|"
            rf"allein(?:e)?)(?:\s+(?:{_TO_DO}|ab|los|weg))?",
            r"ich\s+mach(?:\s+s|s|\s+(?:das|es))",
            rf"lass\s+mich(?:\s+{_IT})*(?:\s+(?:selb(?:er|st)))?(?:\s+{_TO_DO})",
            r"i\s?(?:ll|\s+will|\s+wanna|\s+want\s+to|d\s+rather)\s+(?:do|handle|click)\s+(?:it|"
            r"that|this)(?:\s+(?:myself|my\s+self))?",
            r"i\s+(?:do|did)\s+(?:it|that|this)\s+myself",
            r"let\s+me(?:\s+do)?\s+(?:it|that|this)(?:\s+myself)?",
        )
    )
    + ")$"
)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def _clauses(sentence: str) -> list[tuple[str, bool]]:
    """The clauses without filler words, each with whether a question mark follows; "'" is no
    punctuation mark.
    """
    pieces, out = [*_CUT.split(sentence), ""], []
    for clause, break_ in zip(pieces[::2], pieces[1::2], strict=False):
        if raw := _plain(re.sub(r"[\u2019'`]", " ", clause)):
            out.append((re.sub(r"\s+", " ", _FILLER.sub(" ", raw)).strip(), "?" in break_))
        elif out and "?" in break_:
            out[-1] = (out[-1][0], True)
    return out


# -- "Just do the damn thing, stop asking me" -----------------------------------------------------
# This is how people talk when the cards get too much for them. If somebody literally says "yes, do
# the damn thing, stop asking me", Morph should do it. The whole sentence has to consist of such
# pieces, also without commas, because the recognition often leaves them out: do it, stop asking,
# yes, a reason, a swear word. A single word beyond that ("Mach einfach Paint auf", "Frag Lea, ob
# sie kommt", "H\u00f6r auf zu suchen"), and it is not meant
_SWEARING = (
    r"(?:bitte|mal|doch|jetzt|jetz|endlich|ruhig|eben|schon|gleich|also|so|dann|denn|und|and|aber|"
    r"but|man|mann|mensch|alter|alte|bro|brudi|bruder|digga|digger|diggah|dude|mate|buddy|junge|"
    r"ey|eh|hey|he|oh|ach|och|boah|"
    r"na|komm|kommt|verdammt\w*|verfickt\w*|verflucht\w*|gottverdammt\w*|scheisse|scheiss|fuck\w*|"
    r"fick|damn\w*|goddamn\w*|bloody|hell|please|now|already|then|like|kumpel|herrgott|"
    r"herrgottnochmal|echt|wirklich|really|seriously|"
    r"nochmal|noch\s+mal|zum\s+teufel|um\s+(?:himmels|gottes)\s+willen|for\s+(?:gods?|fucks?|"
    r"christs?)\s+sake|the\s+fuck|you\s+idiot|du\s+(?:idiot|depp|trottel)|idiot|depp|morph|morph|"
    r"heiland|gopf\w*|sack|gottfriedstutz|halt|einfach|eifach|eifacht|ein\s+fach|just|simply)"
)
_STRONG_WORDS = (
    r"(?:(?:verdammte?n?|verfickte?n?|verfluchte?n?|blöde?n?|ganze?n?|dumme?n?|"
    r"fucking|damn|goddamn|bloody|stupid|whole)\s+)*"
)
_STUFF = (
    r"(?:scheiss|scheiß|scheis|schei|scheisse|scheissdreck|mist|kram|dreck|driss|quatsch|"
    r"seich|scheissteil|shit|sheet|crap|damn\s+thing|fucking\s+thing|bloody\s+thing|"
    r"goddamn\s+thing)"
)
_JUST = r"(?:einfach|eifach|eifacht|ein\s+fach|just|simply)"
_THIS = r"(?:es|s|das|dies|den\s+rest|das\s+ganze|it|that|this|the\s+thing|dä|de)"
_DO_WORD = r"(?:mach(?:e|s|st|t)?|mag|mak|tue?s?|tues|due?s?)"
_ARTICLE = r"(?:den|denn|de|dä|der|das|dein|deinen|dini|diesen|dieses|die|the|this|that|your|s)"
_DO_THE_DAMN_THING = (
    rf"(?:{_DO_WORD}\s+(?:{_SWEARING}\s+)*{_ARTICLE}\s+{_STRONG_WORDS}{_STUFF}|"
    rf"do\s+(?:the|this|that)\s+{_STRONG_WORDS}{_STUFF}|get\s+(?:the|this|that|"
    rf"your)?\s*{_STRONG_WORDS}{_STUFF}\s+done|do\s+the\s+{_STRONG_WORDS}thing)"
)
_GO_ON = (
    rf"(?:{_DO_WORD}(?:\s+(?:{_THIS}|{_SWEARING}))*(?:\s+(?:fertig|zu\s+ende))?|"
    rf"nach(?=\s+{_JUST})|machen|zieh(?:s|\s+(?:es|s|das|dä|{_SWEARING}))*\s+durch|leg\s+los|los|"
    rf"gib\s+gas|"
    rf"(?:do|did)\s+(?:it|that|this)|get\s+(?:it|this|that)\s+done|go(?:\s+(?:ahead|for\s+it|"
    rf"on))?|make\s+it\s+happen|"
    rf"du\s+(?:darfst|kannst|sollst|chasch|söllsch|dörfsch)(?:\s+(?:{_THIS}|"
    rf"{_SWEARING}))*\s+(?:machen|tun|mache|mach)|you\s+can\s+(?:{_SWEARING}\s+)*do\s+(?:it|that|"
    rf"this))"
)
_ALL_THE_TIME = (
    r"(?:immer|ständig|dauernd|dauernt|jedes\s+(?:verdammte\s+)?mal|jedesmal|"
    r"jedes\s+einzelne\s+mal|die\s+ganze\s+zeit|ganze\s+zeit|die\s+ganzi\s+ziit|mehr|meh|extra|"
    r"nochmals?|wieder|scho\s+wieder|schon\s+wieder|ewig|so\s+(?:viel|oft|vill)|"
    r"bei\s+(?:allem|jedem\s+(?:scheiss|mist|kram|schritt|klick))|wegen\s+(?:allem|"
    r"jedem\s+(?:scheiss|mist|kram|schritt))|every\s+(?:single\s+|fucking\s+|damn\s+)*time|"
    r"all\s+the\s+(?:fucking\s+)?time|again|each\s+time|anymore|any\s+more|"
    r"about\s+(?:everything|every\s+(?:single\s+)?(?:step|thing|click|little\s+thing))|"
    r"for\s+(?:permission|confirmation|everything)|permission)"
)
_ME = r"(?:mich|mir|mi|me)"
_NOT = r"(?:nicht|nich|nöd|nid|ned|net|nix|nichts|nüt)"
_ASKING = (
    r"(?:nachzufragen|nachzfroge|nachfragen|nachfroge|zfroge|zfrage|z'?froge|rückfragen|"
    r"fragen|frage|frag|fragn|froge|frooge|fröge|tragen|gefrage|gefrag|fragerei|"
    r"nachfragerei|fragenstellen|bestätigen|bestätigungen)"
)
_IN_BETWEEN = (
    rf"(?:{_ME}|{_ALL_THE_TIME}|{_SWEARING}|da|dafür|das|mit|zu|z|zum|dem|den|der|die|"
    rf"dies(?:em|en|er)|dein(?:em|en|er)?|deine|dini|dere|dem\s+ständigen|ganzen|"
    rf"ständigen|ewigen|blöden|dummen|scheiss|nach)"
)
_STOP_ASKING_FORMS = (
    rf"(?:hör|höre|hörst|hört|hörr|hor|höre?n\s+sie|her)\s+(?:{_SWEARING}\s+)*(?:auf|uf|of|"
    rf"ouf)(?:\s+{_IN_BETWEEN})*\s+{_ASKING}(?:\s+(?:zu\s+stellen|"
    rf"{_ALL_THE_TIME}))*(?:\s+ob\s+du\s+(?:das\s+|es\s+)?(?:\w+\s+)?(?:darfst|sollst|kannst))?",
    rf"(?:kannst|könntest|würdest|chasch|wotsch|willst)\s+du?(?:\s+(?:{_SWEARING}|{_ME}|"
    rf"{_ALL_THE_TIME}))*\s+(?:aufhören|ufhöre)(?:\s+{_IN_BETWEEN})"
    rf"*\s+{_ASKING}(?:\s+{_ALL_THE_TIME})*",
    rf"frag(?:e|st)?(?:\s+(?:{_ME}|{_SWEARING}|{_ALL_THE_TIME}|da|"
    rf"dafür))*\s+{_NOT}(?:\s+(?:{_ALL_THE_TIME}|{_ME}|{_SWEARING}|nach))*",
    rf"(?:frög|frög|frog)(?:\s+(?:{_ME}|{_SWEARING}|{_ALL_THE_TIME}))"
    rf"*\s+{_NOT}(?:\s+(?:{_ALL_THE_TIME}|{_SWEARING}|noch|na))*",
    rf"{_NOT}\s+(?:{_ALL_THE_TIME}\s+|{_SWEARING}\s+)*(?:fragen|nachfragen|froge)",
    rf"(?:hör|höre)\s+auf\s+damit\s+mich\s+(?:{_ALL_THE_TIME}\s+)*zu\s+fragen",
    rf"(?:du\s+)?(?:musst|brauchst|muesch|bruuchsch|bruchsch|sollst|"
    rf"söllsch)(?:\s+du)?(?:\s+(?:{_IN_BETWEEN}))*\s+(?:{_NOT}|"
    rf"nie)(?:\s+(?:{_IN_BETWEEN}))*\s+{_ASKING}(?:\s+{_ALL_THE_TIME})*",
    rf"ohne\s+(?:(?:zu|mich|mich\s+zu|ständig|dauernd)\s+)*{_ASKING}",
    rf"(?:keine?|kei|nie|nie\s+wieder|genug|gnueg|schluss|fertig)(?:\s+(?:{_IN_BETWEEN}|"
    rf"weiteren?))*\s+{_ASKING}(?:\s+(?:{_ALL_THE_TIME}|gestellt|stellen))*",
    r"genug\s+gefragt",
    rf"stell(?:e|\s+mir)?(?:\s+{_SWEARING})*\s+(?:keine|kei)\s+(?:weiteren\s+)?(?:fragen|"
    rf"froge)(?:\s+mehr)?",
    rf"lass(?:\s+{_SWEARING})*\s+(?:das|die|dein|deine)(?:\s+(?:ewige|ständige|blöde|"
    rf"dauernde))*\s+(?:fragen|nachfragen|fragerei|gefrage)(?:\s+(?:sein|bleiben))?",
    rf"nerv(?:e)?(?:\s+{_ME})?(?:\s+{_SWEARING})*\s+nicht(?:\s+{_SWEARING})*\s+mit(?:\s+(?:deinen|"
    rf"den|deiner|der|diesen))?\s+{_ASKING}",
    rf"ich\s+(?:will|möchte|mag)(?:\s+{_SWEARING})*\s+nicht(?:\s+(?:{_ALL_THE_TIME}|"
    rf"{_SWEARING}))*\s+gefragt\s+werden",
    rf"(?:(?:can|could|will|would)\s+you\s+|you\s+(?:can|should)\s+)?(?:{_SWEARING}\s+)*(?:stopp?|"
    rf"quit|cut\s+out|enough\s+with|knock\s+off)(?:\s+(?:with|the|all|these|those|your|this|"
    rf"{_SWEARING}|stupid|constant))*\s+(?:asking|askin|ask|ask\s+in|questions?)(?:\s+(?:{_ME}|"
    rf"{_ALL_THE_TIME}|{_SWEARING}|so\s+many|too\s+many|stupid|dumb|questions?|if\s+you\s+(?:can|"
    rf"may|should)))*",
    rf"(?:you\s+)?(?:dont|do\s+not|neednt|never|no\s+need\s+to|donnt|dun)(?:\s+(?:need|have|"
    rf"got)\s+to|\s+gotta|\s+{_SWEARING}|\s+even|\s+keep)*\s+(?:ask|asking)(?:\s+(?:{_ME}|"
    rf"{_ALL_THE_TIME}|{_SWEARING}|first))*",
    rf"without\s+asking(?:\s+(?:{_ME}|{_ALL_THE_TIME}|first))*",
    rf"no\s+(?:more\s+)?(?:{_SWEARING}\s+)*questions(?:\s+(?:asked|anymore|please))?",
)
_STOP_ASKING = "(?:" + "|".join(_STOP_ASKING_FORMS) + ")"
_BECAUSE = (
    rf"(?:ja+|jaja|jawohl|jo|joa|jap|jep|okay|ok|gut|klar|genau|passt(?:\s+schon)?|alles\s+klar|"
    rf"schon\s+gut|von\s+mir\s+aus|meinetwegen|yes|yeah|yep|yup|yo|sure|fine|alright|all\s+right|"
    rf"right|good|cool|"
    rf"(?:das|es|du)\s+(?:nervt|nervst|nervsch|stört|dauert)(?:\s+(?:{_ME}|{_SWEARING}|"
    rf"{_ALL_THE_TIME}|langsam|total|so|gewaltig|brutal|zu\s+lange))*|nerv(?:t|\s+nicht|\s+nöd)?|"
    rf"ich\s+hab(?:e|s|es)?(?:\s+(?:es|das|dir|{_SWEARING}))*(?:\s+ja)?\s+gesagt|"
    rf"(?:es\s+|das\s+)?(?:ist\s+|isch\s+)?(?:mir\s+)?(?:doch\s+)?(?:scheiss\s?)?egal|"
    rf"i\s+(?:really\s+)?(?:dont|do\s+not)\s+(?:care|give\s+a\s+(?:shit|fuck|damn))|whatever|"
    rf"(?:warum|wieso|weshalb)\s+(?:{_SWEARING}\s+)*fragst\s+du(?:\s+(?:{_ME}|{_SWEARING}|"
    rf"{_ALL_THE_TIME}|das|überhaupt))*|"
    rf"why\s+(?:do|are)\s+you\s+(?:{_SWEARING}\s+)*(?:keep\s+)?ask(?:ing)?(?:\s+(?:{_ME}|"
    rf"{_ALL_THE_TIME}|{_SWEARING}|so\s+much))*|ich\s+hab(?:e)?(?:\s+{_SWEARING})*\s+(?:keine?|"
    rf"kei)\s+(?:zeit|bock|lust|nerv(?:en)?)(?:\s+(?:dafür|dazu|mehr|darauf|auf\s+(?:fragen|"
    rf"das)))*|"
    rf"ich\s+vertrau(?:e)?\s+dir|i\s+trust\s+you|you\s?re\s+annoying(?:\s+me)?|"
    rf"this\s+is\s+(?:so\s+)?annoying|its\s+annoying|du\s+weisst\s+(?:doch\s+)?was\s+ich\s+will|"
    rf"you\s+know\s+what\s+i\s+want|i\s+(?:already\s+)?said\s+yes|come\s+on)"
)
_NOTHING_BUT_THAT = re.compile(
    rf"^(?:(?:{_DO_THE_DAMN_THING}|{_STOP_ASKING}|{_BECAUSE}|{_GO_ON}|{_SWEARING}|(?P<nein>nein|"
    rf"nee|nei|nö|no|nope))(?:\s+|$))+$"
)
# One of these has to be in it: "Ja, mach" on its own is an ordinary yes to a card and says nothing
# about the rest
_PLAINLY_SAID, _ONLY_JUST, _ACTS = (
    re.compile(rf"\b(?:{_DO_THE_DAMN_THING}|{_STOP_ASKING}|just\s+go)(?=\s|$)"),
    re.compile(rf"\b{_JUST}(?=\s|$)"),
    re.compile(rf"\b{_GO_ON}(?=\s|$)"),
)
_STARTS_WITH_STOP = re.compile(r"^(?:halt|stopp?\s+(?!ask|with|the|all|quest)|warte)")
# "H\u00f6r auf zu fragen und r\u00e4um den Desktop auf"
_FIRST_THIS = re.compile(
    rf"^((?:(?:{_SWEARING}|{_BECAUSE})[\s,.!]+)*(?:{_STOP_ASKING}|{_DO_THE_DAMN_THING}))\s+(?:und|"
    rf"and|then|dann)\s+",
    re.I,
)
RANT_WORDS_MAX = 24  # words: somebody who is annoyed likes to say it twice, but no whole paragraph


def stop_asking(text: str) -> str:
    r"""Is this "Yes, do the damn thing, stop asking me", "Mach einfach" or "Just do it, stop
    asking"?

    "ja": the whole sentence says that. "fast": the same with a no in it; for the rest of the task
    it is clear, but it is no yes to a card yet. "": no, or in doubt. With something else behind it
    ("R\u00e4um den Desktop auf und h\u00f6r auf zu fragen") it belongs to yes_to_everything.
    """
    plain = _plain(re.sub(r"[\u2019'`\u00b4]", "", text or ""))
    if (
        not plain
        or len(plain.split()) > RANT_WORDS_MAX
        or _STARTS_WITH_STOP.match(plain)
        or "\u00ab" in text
        or "\u201e" in text
        or ":" in text
    ):
        return ""
    if not (
        _PLAINLY_SAID.search(plain) or _ONLY_JUST.search(plain) and _ACTS.search(plain)
    ) or not (match := _NOTHING_BUT_THAT.match(plain)):
        return ""
    # "Mach einfach?": they ask what they should say
    if "?" in text and not re.search(
        r"\b(?:kannst|könntest|würdest|chasch|wotsch|willst|can|could|will|would|warum|wieso|"
        r"weshalb|why)\b",
        plain,
    ):
        return "fast"
    return "fast" if match["nein"] else "ja"


def do_it_yourself(text: str, exact: bool = False) -> str:
    r"""Does the user want Morph to do it itself?

    - "ja": they say only that, with at most a "yes" and the reason. With the key held it counts as
      a yes to the card that is there right now, and for the rest of the task. The same goes for
      "Stop asking" and "Just do it" (stop_asking).
    - "fast": they mean it, but as a question or with a no in front: yes for the rest of the task,
      no yes to a card yet.
    - "frag": only "You don't have to ask" in unusual words, treated the same.
    - "klingt": perhaps only misheard.
    - "auch": they say it and something else ("\u00d6ffne Paint und mach das selber").
    - "": no, or in doubt.

    exact: only "ja" or "", without mishearings and without reasons (for the yes without the talk
    key).
    """
    if not text or len(text) > LENGTH_MAX:
        return ""
    if not exact and (says := stop_asking(text)):
        return says
    uncertain = asks_not_to_ask = sounds_like = gives_reason = at_start = at_end = False
    core: list[str] = []
    foreign: list[str] = []
    clauses = _clauses(text)
    # "Mach, selber.": the recognition puts commas where one takes a breath
    if (
        not exact
        and len(clauses) > 1
        and DO_IT_YOURSELF.match(whole := " ".join(clause for clause, _ in clauses if clause))
    ):
        clauses = [(whole, any(asked for _, asked in clauses))]
    for i, (clause, is_question) in enumerate(clauses):
        short = clause if DO_IT_YOURSELF.match(clause) else _OPENING.sub("", clause + " ").strip()
        uncertain = uncertain or bool(_NO.search(clause[: len(clause) - len(short)]))
        if DO_IT_YOURSELF.match(short):
            uncertain = uncertain or is_question or bool(_OPEN_QUESTION.search(short))
            at_start, at_end = at_start or not core and not foreign, i == len(clauses) - 1
            core.append(short)
        elif _REASON.match(short):  # "Warum fragst du immer?" is no question about the card
            gives_reason = True
        else:
            uncertain = uncertain or is_question
            if DO_NOT_ASK.match(short):
                asks_not_to_ask = True
            elif SOUNDS_LIKE.match(short):
                sounds_like = True
            elif short and not _AGREEMENT.match(short):
                foreign.append(clause)
    if exact:
        return (
            "ja"
            if len(core) == 1
            and not (
                uncertain
                or asks_not_to_ask
                or sounds_like
                or gives_reason
                or foreign
                or "?" in text
            )
            and _WORD_FOR_WORD.search(core[0])
            and not _MISHEARD.match(core[0])
            else ""
        )
    if not foreign and sum(len(clause.split()) for clause, _ in clauses) <= WORDS_MAX:
        if core:
            return "fast" if uncertain or sounds_like else "ja"
        return (
            ("fast" if uncertain else "frag")
            if asks_not_to_ask
            else "klingt"
            if sounds_like
            else ""
        )
    if (
        not (at_start or at_end)
        or "?" in text
        or any(_RESERVATION.search(clause) for clause in foreign)
    ):
        return ""
    # after "Schreib ..." it is content, before "... und schreib Lea" it is not
    if not at_start and any(_CONTENT.search(clause) for clause in foreign):
        return ""
    return "auch"


def means_it(text: str) -> bool:
    """Does it apply to the whole task?

    For the rest it needs no yes in the strict sense, only that they clearly leave it to Morph.
    """
    return do_it_yourself(text) in MEANS_IT


def only_that(text: str) -> bool:
    r"""Is that the whole task, meaning something from before?

    "\u00dcbernimm das" can also mean: accept this suggestion.
    """
    return do_it_yourself(text) in ("ja", "fast", "frag") and not re.match(
        r"\W*(?:übern|take)", text.strip(), re.I
    )


def i_do_it_myself(text: str) -> bool:
    """The user wants to do it: "Das mach ich selber", "Lass mich das machen".

    So a no to what Morph is about to do.
    """
    if not text or len(text) > 120:
        return False
    clauses = [
        short
        for clause, _ in _clauses(text)
        if (short := _OPENING.sub("", clause + " ").strip())
        and not _AGREEMENT.match(short)
        and short not in ("halt", "stopp", "stop", "warte", "wait")
    ]
    return 0 < len(clauses) <= 2 and all(_MYSELF.match(clause) for clause in clauses)


# -- "Yes to everything, just don't delete" -------------------------------------------------------
@dataclass(frozen=True)
class FreeHand:
    """The user's yes for the rest of this task.

    except_for: what they excluded (keys of _KINDS). places: folders they excluded (keys of
    _PLACES). unclear: an exception in its own words that nobody can check. only: they allowed just
    that ("Du darfst alles verschieben"). nothing_else: the sentence says nothing else, there is no
    task in it.
    """

    except_for: frozenset[str] = frozenset()
    places: frozenset[str] = frozenset()
    unclear: tuple[str, ...] = ()
    only: frozenset[str] = frozenset()
    nothing_else: bool = True
    sentence: str = ""

    def covers(self, kinds: Collection[str]) -> bool:
        """Does all of that belong to their yes? Never with an unclear exception."""
        return (
            bool(kinds)
            and not self.unclear
            and not set(kinds) & self.except_for
            and (
                not self.only
                or set(kinds)
                <= self.only | {"ansehen"} | ({"anlegen"} if self.only & TIDYING else set())
            )
        )

    def also(self, newer: FreeHand) -> FreeHand:
        """They say something like this again later: what they once excluded stays excluded."""
        return FreeHand(
            self.except_for | newer.except_for,
            self.places | newer.places,
            tuple(dict.fromkeys((*self.unclear, *newer.unclear))),
            self.only | newer.only if self.only and newer.only else frozenset(),
            newer.nothing_else,
            newer.sentence,
        )


TIDYING = frozenset({"verschieben", "umbenennen", "kopieren", "anlegen"})
# their yes never covers this, said or not
NEVER = frozenset({"loeschen", "ueberschreiben", "senden", "installieren", "bezahlen", "rechte"})
# What an exception is about
_KINDS = {
    k: re.compile(rf"(?<![\w])(?:{match})(?![\w])")
    for k, match in {
        "loeschen": r"\w*lösch\w*|entfern\w*|weg\s?werf\w*|wirf\w*|schmeiss\w*|papierkorb|"
        r"delet\w*|remov\w*|eras\w*|trash\w*|wip(?:e|es|ing)|"
        r"throw\w*\s+(?:\w+\s+)?away|get\s+rid|kaputt\s?mach\w*|zerstör\w*|destroy\w*|"
        r"los(?:e|ing)|verlier\w*",
        "ueberschreiben": r"überschreib\w*|ersetz\w*|overwrit\w*|replac\w*",
        "senden": r"\w*send\w*|\w*schick\w*|post(?:e|en|est|ing)?|teil(?:e|en|st)|shar(?:e|es|"
        r"ing)|mail\w*|e\s?mail\w*|publish\w*|veröffentlich\w*|submit\w*|nachricht\w*|"
        r"messages?|antwort\w*|repl(?:y|ies)|hochlad\w*|upload\w*",
        "installieren": r"\w*install\w*",
        "bezahlen": r"\w*zahl\w*|kauf\w*|bestell\w*|pay\w*|buy\w*|purchas\w*|spend\w*|money|geld",
        "rechte": r"rechte|admin\w*|permissions?|berechtig\w*|erlaub\w*",
        "verschieben": r"verschieb\w*|verschob\w*|mov(?:e|es|ing|ed)",
        "umbenennen": r"umbenenn\w*|umzubenennen|benenn\w*|renam\w*",
        "kopieren": r"kopier\w*|cop(?:y|ies|ied|ying)|duplizier\w*|duplicat\w*",
        "anlegen": r"anleg\w*|angelegt\w*|neue\s+ordner|new\s+folders?",
        "schliessen": r"schliess\w*|schließ\w*|zu\s?mach\w*|beend\w*|clos(?:e|es|ing)|quit\w*|"
        r"shut\w*",
        "starten": r"\w*start\w*|öffn\w*|aufmach\w*|open\w*|launch\w*|ausführ\w*|run(?:s|ning)?|"
        r"execut\w*",
        "terminal": r"terminal|konsole|power\s?shell|shell|cmd|kommandozeile|command\s?line|"
        r"befehle?n?|commands?",
        "bestaetigen": r"commit\w*|bestätig\w*|confirm\w*|ok|okay|einstellung\w*|settings?",
        "anmelden": r"anmeld\w*|einlogg\w*|log\s?in|sign\s?in|logging\s+in",
    }.items()
}
_PLACES = {
    k: re.compile(rf"(?<![\w])(?:{match})(?![\w])", re.I)
    for k, match in {
        "desktop": r"desktop|schreibtisch",
        "downloads": r"downloads?",
        "dokumente": r"dokumente?n?|documents?|docs?",
        "bilder": r"\w*bilder\w*|bild|\w*fotos?|\w*photos?|\w*pictures?|pics|images?|screenshots?",
        "musik": r"musik|music|songs?|lieder",
        "videos": r"\w*videos?|filme?|movies?",
    }.items()
}
_PLACE_EXTENSIONS = {
    "bilder": r"jpe?g|png|gif|heic|webp|bmp|tiff?|raw",
    "musik": r"mp3|wav|flac|m4a|ogg",
    "videos": r"mp4|mov|mkv|avi|webm",
    "dokumente": r"docx?|pdf|odt|txt|xlsx?|pptx?",
}

_EVERYTHING = (
    r"(?:allem|alles|allen(?:\s+(?:fragen|karten|sachen))?|everything|"
    r"all(?:\s+of\s+(?:it|them|that|this))?|anything|every(?:\s+(?:question|"
    r"single\s+thing))?)"
)
_WHATEVER_IS_NEEDED = (
    r"(?:(?:whatever|anything|everything|all)\s+(?:you\s+(?:want|need|like|"
    r"have\s+to|think\s+is\s+(?:right|best|necessary))(?:\s+(?:to|to\s+do))?|"
    r"it\s+takes|(?:is|s)\s+(?:needed|necessary))|(?:was|"
    r"alles\s+was)\s+(?:du\s+(?:willst|brauchst|möchtest|musst|für\s+(?:nötig|"
    r"richtig)\s+hältst)|(?:nötig|notwendig)\s+ist|es\s+braucht))"
)
_FROM_NOW_ON = (
    r"(?:\s+(?:you\s+(?:ask|want|need|do)|from\s+(?:now|here)(?:\s+on)?|for\s+(?:this|"
    r"the\s+rest(?:\s+of\s+(?:it|this))?|this\s+task|now)|was\s+du\s+(?:fragst|willst|"
    r"brauchst|tust|machst)|ab\s+(?:jetzt|hier)|für\s+(?:diesen\s+auftrag|den\s+rest|"
    r"jetzt)|hier|here|dabei))*"
)
_YES_TO_ALL = re.compile(
    "^(?:"
    + "|".join(
        (
            rf"(?:(?:ja|yes|nein|no|okay|ok)\s+)*(?:(?:sag(?:e)?|say|ich\s+sag(?:e)?|i\s+say|"
            rf"i\s?m\s+saying|das\s+heisst|it\s?s\s+an?|you\s+(?:get|"
            rf"have)\s+an?)\s+)?(?:ein\s+)?(?:ja|yes|jo|yeah|ok|okay|yep)\s+(?:zu|bei|für|to|for|"
            rf"on|with|auf)\s+{_EVERYTHING}{_FROM_NOW_ON}",
            rf"(?:sag(?:e)?\s+)?(?:(?:zu|bei)\s+{_EVERYTHING}|immer|überall|always)\s+(?:ja|yes|"
            rf"say\s+yes)(?:\s+sagen)?{_FROM_NOW_ON}",
            rf"(?:always\s+)?say\s+(?:always\s+)?yes(?:\s+to\s+{_EVERYTHING})?{_FROM_NOW_ON}",
            rf"(?:sag|sage)\s+(?:immer|überall)\s+ja{_FROM_NOW_ON}",
            rf"(?:du\s+hast|you\s+(?:have|got|ve\s+got))\s+(?:mein|meine|my)\s+(?:ja|ok|okay|"
            rf"einverständnis|erlaubnis|zustimmung|yes|permission|approval|consent)(?:\s+(?:für|"
            rf"zu|for|to\s+do|on|with)\s+(?:{_EVERYTHING}|{_WHATEVER_IS_NEEDED}|den\s+rest|"
            rf"the\s+rest))?{_FROM_NOW_ON}",
            rf"(?:i|ich)\s+(?:approve|allow|permit|authori[sz]e|erlaube|genehmige|bestätige|"
            rf"agree\s+to|m\s+(?:ok|okay|fine)\s+with|am\s+(?:ok|okay|fine)\s+with|"
            rf"say\s+yes\s+to)(?:\s+(?:dir|you))?\s+(?:{_EVERYTHING}|"
            rf"{_WHATEVER_IS_NEEDED}){_FROM_NOW_ON}",
            rf"(?:ich\s+bin\s+)?(?:mit\s+allem\s+einverstanden|"
            rf"einverstanden\s+mit\s+allem){_FROM_NOW_ON}",
            rf"(?:approve|approved\s+for)\s+(?:everything|all){_FROM_NOW_ON}",
            rf"(?:you\s+(?:can|may|are\s+allowed\s+to)|you\s?re\s+allowed\s+to|"
            rf"feel\s+free\s+to)\s+do\s+(?:{_EVERYTHING}|{_WHATEVER_IS_NEEDED}|"
            rf"whatever){_FROM_NOW_ON}",
            rf"do\s+{_WHATEVER_IS_NEEDED}{_FROM_NOW_ON}",
            rf"go\s+ahead\s+(?:with|and\s+do)\s+(?:{_EVERYTHING}|"
            rf"{_WHATEVER_IS_NEEDED}){_FROM_NOW_ON}",
            rf"du\s+(?:darfst|kannst)\s+(?:hier\s+|dabei\s+)?(?:alles|"
            rf"{_WHATEVER_IS_NEEDED})(?:\s+(?:machen|tun))?{_FROM_NOW_ON}",
            rf"mach(?:e)?\s+(?:alles\s+)?{_WHATEVER_IS_NEEDED}{_FROM_NOW_ON}",
            rf"(?:es\s+ist\s+|dir\s+ist\s+|ist\s+)?alles\s+(?:ist\s+)?(?:erlaubt|genehmigt|"
            rf"freigegeben){_FROM_NOW_ON}",
            rf"(?:everything|all\s+of\s+it|all)\s+(?:is|s)\s+(?:allowed|approved|permitted|ok|"
            rf"okay|fine\s+(?:with|by)\s+me){_FROM_NOW_ON}",
            r"(?:volle|full)\s+(?:erlaubnis|freigabe|permission|freedom)",
        )
    )
    + ")$"
)
# Otherwise "Mach alles" answers "Shall I do A or B?". Only with an exception right behind it ("nur
# nichts l\u00f6schen") does it mean that Morph need not ask about the rest
_DO_EVERYTHING = re.compile(r"(?:mache?|tu|do)\s+(?:alles|everything|whatever|it\s+all)")
# "You can move it", "du darfst es verschieben": what they explicitly allow with it. With
# "everything" it also counts on its own
_YOU_MAY = re.compile(
    r"^(?:(?:and|und|also|auch|ja|yes)\s+)*(?:you\s+(?:can|may|could|are\s+allowed\s+to|"
    r"re\s+allowed\s+to)|feel\s+free\s+to|du\s+(?:darfst|kannst|sollst)|(?:verschieben|umbenennen|"
    r"kopieren|sortieren|ordnen|moving|renaming|copying|sorting)\s+(?:darfst\s+du|is\s+(?:ok|okay|"
    r"fine|allowed)|ist\s+(?:ok|okay|erlaubt)|geht))(?P<rest>\b.*)?$"
)
_MAY_WORDS = frozenset(
    """
        it them this that these those stuff files file folder folders things thing everything
        anything all of whatever you want need like to around and or also too freely as much the my
        from there here into in where es sie das die der den alles alle dateien datei ordner sachen
        dinge ruhig gerne auch und oder was du willst brauchst möchtest meine mein da hier dort hin
        herum rum wie wohin dahin frei beliebig dabei sort organize organise arrange tidy clean up
        order group rearrange sortieren ordnen aufräumen einordnen gruppieren umordnen umsortieren
        darfst is ok okay fine allowed ist erlaubt geht create make mach machen folders new neue
        neuen erstellen
        """.split()
)
_EVERYTHING_OBJECT = re.compile(
    r"\b(?:everything|anything|whatever|all|alles|alle|was\s+du\s+(?:willst|brauchst|möchtest))\b"
)
_NEGATED = re.compile(
    r"\b(?:nicht|nichts|nix|nie|niemals|kein\w*|ohne|ausser|außer|ausgenommen|bis\s+auf|dont|"
    r"do\s+not|doesnt|not|nothing|never|no|without|except|excluding|besides|apart\s+from|"
    r"other\s+than|bevor|vorher|before|zuerst|first|frag\w*|ask\w*|check\s+with|zeig\w*|show|"
    r"warte?|wait|leave|lass|finger\s+weg|hands\s+off|stay\s+away|bleib\s+weg|avoid|careful|"
    r"vorsichtig|vorsicht)\b"
)
# What else may be in an exception without making it mean something else
_ASIDE = frozenset(
    """
        just only but aber nur bloss bloß und and please bitte mir mich me my mein meine meinen
        meinem anything something any files file folders folder things thing stuff etwas irgendetwas
        irgendwas was dateien datei ordner sachen es das die der den dem sie it them that this these
        those the a an ein eine einen dabei davon ja doch mal jetzt einfach halt on in im auf an bei
        beim von vom of from to zu zum zur du you dir solange as long so wenn wann if when whenever
        solltest should willst want wirst will würdest would am in case any of at all überhaupt auf
        keinen fall under no circumstances actually wirklich really either auch or oder nor noch
        weder touch touching anfassen berühren fassen fass anrühren rühr change changing ändern
        ändere verändern mess messing with alles everything alle nicht nichts nix nie niemals kein
        keine keinen keiner keines ohne ausser außer ausgenommen bis dont do not doesnt nothing
        never no without except excluding besides apart other than bevor vorher before zuerst first
        frag frage fragst fragen ask asking check checking leave alone lass lasse in ruhe finger weg
        hands off stay away bleib avoid careful vorsichtig vorsicht tun mach machen machst doing did
        gets is are be ist sind sein werden wird permanently endgültig dauerhaft really einzige only
        thing ausnahme exception with um dass one vor though tho jedoch allerdings
        """.split()
)
_IF_NEEDED = re.compile(
    r"^(?:if|wenn|falls|where|wo)\s+(?:you\s+(?:need|have|want|must)(?:\s+to)?|(?:it\s+(?:is|"
    r"s)\s+)?(?:needed|necessary)|(?:es\s+)?nötig(?:\s+ist)?|du\s+(?:willst|musst|es\s+brauchst|"
    r"brauchst|magst))$"
)
_CONDITIONAL = re.compile(
    r"^(?:if|when|wenn|falls|sobald|sofern|unless|until|once|bis|after|nachdem|only\s+if|"
    r"nur\s+wenn|as\s+soon)\b"
)
_CLAUSE_BREAK = re.compile(
    r"([,.;:!?\u2026\n]+|\s+[-\u2013\u2014]+\s+|\s+(?=(?:but|aber|except|excluding|ausser|außer|"
    r"ausgenommen|bis\s+auf|apart\s+from|other\s+than|besides|(?:just|only)\s+(?:dont|do\s+not|"
    r"not|no|never|nothing|ask)|nur\s+(?:nicht|nichts|nix|kein\w*|bitte\s+nichts?|frag\w*|"
    r"lösch\w*)|"
    r"(?:und\s+|and\s+|aber\s+|but\s+)?(?:hör\w*\s+(?:(?:doch|endlich|jetzt|bitte)\s+)*(?:auf|"
    r"uf)\s+(?:\w+\s+){0,4}frag\w*|frag\w*\s+(?:mich\s+)?(?:da\w*\s+)?nicht|(?:stop|"
    r"quit)\s+asking|no\s+more\s+questions|keine\s+fragen\s+mehr|just\s+do\s+it|mach(?:\s+(?:es|"
    r"das|doch))*\s+einfach\s*(?:$|[.!,;]))|"
    r"dont|do\s+not|never|without|ohne|solange|as\s+long\s+as|if|unless|when|wenn|falls|sobald|"
    r"you\s+(?:can|may|have\s+my)|feel\s+free|du\s+(?:darfst|kannst|hast\s+mein\w*)|and\s+(?:dont|"
    r"yes|just|you)|und\s+(?:nichts|nicht|ja|du|lösch\w*)|yes\s+to|ja\s+zu|"
    r"sag\s+(?:einfach\s+)?ja)\b))",
    re.I,
)
# nothing separates here: "He says yes to everything"
_QUOTES_IT = re.compile(
    r"(?:^|\s)(?:say|says|said|saying|sag|sage|sagt|sagte|sagen|heisst|heißt|means?|not|dont|"
    r"nicht|nie|never|immer|always|to|zu|with|mit|for|für|of|von|the|das|ein|a|an|or|oder|mein|"
    r"my)$"
)
# "aber frag, bevor du etwas l\u00f6schst": the comma separates nothing here
_BUT_ASK = re.compile(
    r"(?:(?:aber|but|nur|just|only|und|and)\s+)*(?:frag\w*|ask)(?:\s+(?:mich|me|nur|only|just))*"
)
_BEFORE_WHAT = re.compile(
    r"(?:(?:aber|but|nur|only|immer|always)\s+)*(?:bevor|before|vor|beim|bei|when|wenn)\b"
)
_DICTATION = re.compile(
    r"\b(?:schreib\w*|sag|sage|antwort\w*|tipp\w*|notier\w*|formulier\w*|übersetz\w*|diktier\w*|"
    r"write|say|tell|reply|answer|type|translate|text|message|post|title|name\s+it|"
    r"nenn\w*)\b(?!\s+(?:mir|me|uns|us)\b)"
)
# "What does stop asking mean", "Play the song ..."
_ABOUT_THE_WORDS = re.compile(
    r"\b(?:was|what|wie|how)\s+(?:heisst|bedeutet|meint|does|is|means|sagt)\b|\b(?:bedeutet|lied|"
    r"song|film|video|buch|zitat|spruch|play|spiel(?:e)?)\b|\b(?:such\w*|search|"
    r"google)\b.*\b(?:nach|for)$"
)
_SEARCHES = re.compile(
    r"(?:\b(?:such\w*|google|search|look|find|lies|read)\b(?:\s+(?:nach|for|up|on\s+google|"
    r"im\s+(?:netz|internet)))*|:)$"
)


def _split_clauses(text: str) -> list[tuple[str, str]]:
    """(clause, what separates it from the next one), without apostrophes: "don't" is "dont"."""
    pieces = [
        *_CLAUSE_BREAK.split(_FIRST_THIS.sub(r"\1, ", re.sub(r"[\u2019'`\u00b4]", "", text))),
        "",
    ]
    out: list[tuple[str, str]] = []
    for raw, break_ in zip(pieces[::2], pieces[1::2], strict=False):
        # "Stop asking" means the same here
        clause = (
            "ja zu allem"
            if stop_asking(raw) == "ja"
            else re.sub(r"\s+", " ", _FILLER.sub(" ", _plain(raw))).strip()
        )
        if clause:
            quoted = (
                out
                and not out[-1][1]
                and _QUOTES_IT.search(out[-1][0])
                and re.match(r"(?:yes|ja)\b", clause)
            )
            if quoted or out and _BUT_ASK.fullmatch(out[-1][0]) and _BEFORE_WHAT.match(clause):
                clause = f"{out.pop()[0]} {clause}"
            out.append((clause, break_.strip()))
        elif out and break_.strip():
            out[-1] = (out[-1][0], out[-1][1] or break_.strip())
    return out


def _what_it_excepts(clause: str) -> tuple[set[str], set[str], bool]:
    r"""(kinds, places, whether all of it was understood) of an exception: "nur nichts
    l\u00f6schen", "but dont touch my desktop".
    """
    kinds, places, rest = (
        {k for k, pattern in _KINDS.items() if pattern.search(clause)},
        {k for k, pattern in _PLACES.items() if pattern.search(clause)},
        clause,
    )
    for pattern in (*_KINDS.values(), *_PLACES.values()):
        rest = pattern.sub(" ", rest)
    return kinds, places, bool(kinds or places) and all(word in _ASIDE for word in rest.split())


def yes_to_everything(text: str) -> FreeHand | None:
    r"""Does the user allow everything, perhaps with exceptions?

    "Yes to everything, you can move it, just don't delete", "Ja zu allem, nur nichts l\u00f6schen",
    also at the start or the end of a task ("Sort my downloads, yes to everything"). None: they do
    not say that, or it is the content of a message, a question, or tied to a condition.
    """
    if not text or len(text) > LENGTH_MAX:
        return None
    # also with a no in front: for the rest of the task it is clear what they want
    if stop_asking(text):
        return FreeHand(sentence=text.strip())
    clauses = _split_clauses(text)
    grants, allowed, foreign, except_for, places, unclear, only, everything = (
        [],
        [],
        [],
        set(),
        set(),
        [],
        set(),
        False,
    )
    for i, (clause, break_) in enumerate(clauses):
        if not (short := _OPENING.sub("", clause + " ").strip()):  # "Yes, yes"
            continue
        if (
            _YES_TO_ALL.match(clause)
            or _YES_TO_ALL.match(short)
            or _DO_EVERYTHING.fullmatch(short)
            and any(
                _NEGATED.search(following) and _what_it_excepts(following)[2]
                for following, _ in clauses[i + 1 : i + 2]
            )
        ):
            if "?" in break_:
                return None
            grants.append(i)
        elif (
            (match := _YOU_MAY.match(clause))
            and not _NEGATED.search(clause)
            and all(
                word in _MAY_WORDS or any(kinds.fullmatch(word) for kinds in _KINDS.values())
                for word in clause[match.start("rest") :].split()
                if match["rest"]
            )
        ):
            if "?" in break_:
                return None
            meant = {k for k, kinds in _KINDS.items() if kinds.search(clause)} | (
                {"verschieben", "umbenennen"}
                if re.search(
                    r"\b(?:sort|organi[sz]e|arrange|tidy|order|group|rearrange|\w*sortieren|"
                    r"\w*ordnen|aufräumen|gruppieren)\b",
                    clause,
                )
                else set()
            )
            allowed.append(i)
            only |= meant & TIDYING
            everything = (
                everything or bool(_EVERYTHING_OBJECT.search(clause)) and bool(meant & TIDYING)
            )
        elif (
            DO_NOT_ASK.match(short)
            or DO_IT_YOURSELF.match(short)
            or _REASON.match(short)
            or _AGREEMENT.match(short)
            or _IF_NEEDED.match(short)
            or _NO.fullmatch(clause)
            or all(
                word in ("thanks", "danke", "thank", "you", "und", "and", "aber", "but")
                for word in clause.split()
            )
        ):
            continue
        elif _CONDITIONAL.match(short) and not re.match(r"(?:nur|only|as\s+long)", short):
            return None  # "Yes to everything, if Tom wants it too"
        elif _NEGATED.search(clause):
            kinds, places_now, clear = _what_it_excepts(clause)
            except_for |= kinds - ({"bestaetigen"} if kinds - {"bestaetigen"} else set())
            places |= places_now
            if not clear:
                unclear.append(clause)
            # before it, it belongs to the task: "Clean up the photos I don't need, yes to
            # everything"
            foreign += [] if clear or grants or allowed else [i]
        else:
            foreign.append(i)
    said = grants or (allowed if everything else [])
    if not said:
        return None
    # "Just do what the mail says"
    if any(
        index - 1 in said
        and re.match(r"(?:was|wie|wo\w*|welche\w*|what|whatever|as|like)\b", clauses[index][0])
        for index in foreign
    ):
        return None
    at_start, at_end = (
        all(index > said[0] for index in foreign),
        all(index < said[-1] for index in foreign),
    )
    if foreign and not (at_start or at_end):
        return None
    before = [index for index in foreign if index < said[0]]
    if (
        before
        and any(_DICTATION.search(clauses[index][0]) for index in before)
        and not (allowed or except_for)
        or any(
            clauses[index][1].startswith(":")
            or _SEARCHES.search(clauses[index][0])
            and index == said[0] - 1
            for index in before
        )
    ):
        return None  # "Write Tom, yes to everything", "Search for: yes to everything"
    if before and _ABOUT_THE_WORDS.search(" ".join(clauses[index][0] for index in before)):
        return None
    return FreeHand(
        frozenset(except_for),
        frozenset(places),
        tuple(unclear),
        frozenset() if grants else frozenset(only),
        not foreign,
        text.strip(),
    )


def gives_more_rights(text: str) -> bool:
    """With the key, would this sentence give more rights than without it ("Do it yourself", "Yes to
    everything")?
    """
    return means_it(text) or yes_to_everything(text) is not None


def hits_place(free_hand: FreeHand, paths: Iterable[object], many: bool = False) -> bool:
    """Is some of it in a folder they excluded, or does it sound like it?

    many: the command hits more than it names. Then one cannot see it, so yes.
    """
    if not free_hand.places:
        return False
    return many or any(
        _PLACES[place].search(re.sub(r"[_\-.]+", " ", str(path)))
        or place in _PLACE_EXTENSIONS
        and re.search(rf"\.(?:{_PLACE_EXTENSIONS[place]})$", str(path), re.I)
        for place in free_hand.places
        for path in paths
    )


# How one can tell from a button that it does what the user excluded
def kinds_in(text: str) -> set[str]:
    plain = _plain(re.sub(r"[\u2019'`]", "", text))
    return {k for k, pattern in _KINDS.items() if pattern.search(plain)}


# After "yes to everything", Claude's own card ("Move files") is dropped if it announces nothing but
# sorting. The gatekeeper still looks at every step after it
_TIDYING_WORD = re.compile(
    r"\b(?:verschieb\w*|umbenenn\w*|umbenannt|(?:ein|um)?sortier\w*|(?:ein|um|an)?ordn(?:e|en|est|"
    r"et)|aufräum\w*|kopier\w*|(?:ordner|unterordner)\s+(?:\w+\s+)?(?:anleg\w*|erstell\w*)|"
    r"mov(?:e|ing)|renam(?:e|ing)|sort(?:ing)?|organi[sz](?:e|ing)|tidy(?:ing)?|cop(?:y|ying)|"
    r"creat(?:e|ing)\s+(?:\w+\s+)?(?:sub)?folders?)\b",
    re.I,
)


def is_tidying_draft(text: str, free_hand: FreeHand) -> bool:
    from .gatekeeper import DELETING, INSTALLING, LEAVES_THE_PC, RECYCLE_BIN, SHARED, find_word

    kinds = kinds_in(text)
    return (
        bool(_TIDYING_WORD.search(text))
        and len(text) <= 600
        and not (
            kinds & NEVER
            or _DELICATE.search(re.sub(r"\bteil(?:e|en|weise)?\b", " ", text))
            or find_word(text, LEAVES_THE_PC | DELETING | INSTALLING)
            or SHARED.search(text)
            or RECYCLE_BIN.search(text)
            or re.search(
                r"weiterleit|forward|nachricht|message|\be?-?mail|einlad|invit|\bcloud\b|\bftp\b|"
                r"https?:|www\.",
                text,
                re.I,
            )
        )
        and free_hand.covers((kinds & TIDYING) or {"verschieben"})
        and not hits_place(free_hand, [text], many=bool(free_hand.places))
    )


# -- What then goes ahead without their yes -------------------------------------------------------
# What a "Yes" or "OK" confirms is in the text of the small window, and Windows does not tell it
# here ("All data will be deleted", "Enable macros"). Only in windows that merely set something, by
# their title, does OK count as reversible; "Yes" and "Confirm" never do
_SETTINGS_TITLE = re.compile(
    r"einstellung|eigenschaft|optionen|settings|preferences|properties|options|gr(?:ö|oe)(?:ss|"
    r"ß)e|resize|schriftart|font|farbe|colou?r|seite\s+einrichten|page\s+setup",
    re.I,
)
# never "Anmelden": that is also the button to enrol in a course for good
_LOGIN_LABELS = frozenset({"login", "log in", "sign in"})
# If the title, the button or its label sounds like money, sending or more rights, it is not
# included
_DELICATE = re.compile(
    r"lösch|entfern|papierkorb|formatier|deinstall|install|setup|delet|remov|recycle|erase|"
    r"discard|verwerf|überschreib|overwrit|ersetz|replace|kauf|bestell|zahl|order|buy|purchas|pay|"
    r"checkout|"
    r"warenkorb|cart|preis|price|abo\b|abonn|subscri|kündig|cancel|rechnung|invoice|gebühr|kosten|"
    r"chf|eur|usd|[€$£]|send|sende|abschick|submit|teil|share|publish|veröffentlich|erlaub|zulass|"
    r"allow|berechtig|"
    r"permission|admin|wiederherstell|restore|makro|macro|registry|registr|anmeld|kontakt|contact|"
    r"formular|bewerb|apply|sign\s?up|neu\s?start|restart|herunterfahr|shut\s?down|passw|kennw|"
    r"konto|account|zurücksetz|reset|überweis|transfer",
    re.I,
)
# In the settings of network and access, OK is not harmless: afterwards all traffic may go through a
# foreign address
_NETWORK = re.compile(
    r"proxy|\bdns|netzwerk|network|internet|\btcp|\bipv?\d|ethernet|wlan|wi-?fi|\bvpn|firewall|"
    r"remote|fernzugriff|freigabe|sicherheit|security|zertifikat|certificate|umgebungsvariab|"
    r"environment|systemeigenschaft|system properties|kontensteuer",
    re.I,
)
# Short and yet a sentence to somebody ("Yes I cancel the contract now"): nobody searches for that
LOOKS_LIKE_SENTENCE = re.compile(
    r"[,;:!?\n]|\.(?:\s|$)|\b(?:ich|mich|mir|mein\w*|wir|uns|unser\w*|du|dich|dir|dein\w*|sie|"
    r"ihnen|ihr\w*|ja|nein|ok|okay|danke|bitte|hallo|hi|lieb\w*|gruss|grüsse|einverstanden|"
    r"i|me|my|we|us|our|you|your|yes|no|thanks|please|hello|dear|agreed?)\b",
    re.I,
)
# "15:30" and "23.12.2026" are no sentence to somebody but what one writes into a calendar
_DATE_OR_TIME = re.compile(r"\d{1,4}(?:[:./-]\d{1,4}){1,2}\.?")
# what is written there goes to others, even if Windows does not name the field
_SOCIAL_SITES = re.compile(
    r"\b(?:instagram|facebook|linkedin|xing|reddit|threads|mastodon|bluesky|tiktok|snapchat|"
    r"twitter|forum)\b|(?:^|\s)/ x\b",
    re.I,
)
# Claude's own card is dropped only for this: muting, playback, the view, closing a window or a
# notice. And never where one of the other words is there too
_HARMLESS = re.compile(
    r"\b(?:stumm\w*|(?:un)?mute|lautstärke|volume|lauter|leiser|pausier\w*|pause|wiedergabe|"
    r"abspielen|play|vollbild\w*|full\s?screen|zoom\w*|vergrösser\w*|verkleiner\w*|minimier\w*|"
    r"maximier\w*|ansicht\w*|"
    r"(?:fenster|meldung|hinweis|dialog|banner|pop-?up|menü|tab|seitenleiste|window|notification|"
    r"menu|sidebar)\w*\s+(?:zu\s+)?(?:schliess\w*|aus\w*blend\w*|zuklapp\w*)|"
    r"(?:close|hide|dismiss)\s+(?:the\s+)?(?:window|notification|dialog|banner|pop-?up|menu|tab|"
    r"sidebar))\b",
    re.I,
)
_BINDING = re.compile(
    r"weiterleit|forward|antwort|repl[yi]|nachricht|message|mail|annehm|annahme|accept|akzept|"
    r"zusag|absag|einlad|invit|anruf|telefon|\bcall|unterschr|unterzeichn|\bsign|freigeb|reserv|"
    r"buch|\bbook|beitret|\bjoin|"
    r"verlass|\bleave|druck|print|\balle|everyone|teilnehm|mitglied|member|user|speicher|\bsav|"
    r"issue|ticket|vertrag|contract",
    re.I,
)


def is_reversible(
    action: str,
    keys: str,
    target: Target,
    verdict: Verdict,
    pieces: Sequence[Piece],
    rules: Rules,
) -> bool:
    """After "do it yourself", may this action go ahead without their yes, visible for a second?

    It is compared only with what Windows names at the target. verdict: of the gatekeeper; what
    always waits (deleting, installing, terminal, starting programs, foreign addresses) and what
    leaves the PC is never included.
    """
    from ..language.user_request import goes_to_people, only_this_word
    from .gatekeeper import ASK, CHAT_APPS, HOST_APPS, INSTALLER, MAIL_APPS, TERMINALS

    process = target.process.lower()
    if (
        verdict.kind != ASK
        or verdict.waits
        or verdict.sends == "ja"
        or not target.readable
        or target.password
        or process in TERMINALS
        or process in CHAT_APPS
        or process in MAIL_APPS
        or process in HOST_APPS
        or INSTALLER.search(process)
    ):
        return False
    if (
        action not in ("left_click", "klick_element")
        or keys
        or _DELICATE.search(f"{target.title} {target.element} {target.visible}")
    ):
        return False
    # a click that Windows does not name after Morph has written there: only where there is surely
    # no message to somebody
    if verdict.sends == "vielleicht":
        return (
            bool(pieces)
            and not (goes_to_people(target, pieces, rules) or _SOCIAL_SITES.search(target.title))
            and not any(
                x.foreign
                or len(x.text) > SHORT_CHARS_MAX
                or len(x.text.split()) > SHORT_WORDS_MAX
                or LOOKS_LIKE_SENTENCE.search(_DATE_OR_TIME.sub(" ", x.text))
                for x in pieces
            )
        )
    if verdict.word == "ok":
        return (
            process not in rules.browser
            and bool(_SETTINGS_TITLE.search(target.title))
            and not _NETWORK.search(target.title)
            and only_this_word(target, verdict.word)
        )
    return verdict.word in _LOGIN_LABELS | {"commit"} and only_this_word(target, verdict.word)


def is_harmless_draft(text: str) -> bool:
    """After "do it yourself", is Claude's own card (`freigabe`) unnecessary?

    Only for the few actions that surely send nothing out and bind nobody. Claude shows it exactly
    where Windows does not name the button and the gatekeeper therefore sees nothing: what passed
    here would run without any card.
    """
    from .gatekeeper import DELETING, INSTALLING, LEAVES_THE_PC, find_word

    return (
        bool(_HARMLESS.search(text))
        and len(text) <= 200
        and not _BINDING.search(text)
        and not _DELICATE.search(text)
        and not find_word(text, LEAVES_THE_PC | DELETING | INSTALLING)
    )
