""""Mach selber": Morph soll es selbst tun, statt zu fragen oder es dem Nutzer zu überlassen.

Reine Logik ohne Windows. Zwei Fragen:
- mach_selber(text): Sagt er das, und nur das? "Mach selber", "Mach du das", "Kannst du das nicht selber machen?", "Do it yourself", auch verhört ("Mach selbe"),
  mitten im Satz ("Okay, mach das doch selber, ich habe keine Zeit") und auf Schweizerdeutsch. "Das mach ich selber" ist das Gegenteil (ich_selber).
- umkehrbar(...): Was läuft danach für den Rest dieses Auftrags ohne sein Ja, eine Sekunde sichtbar? Eine kurze Liste von Handgriffen, die nichts hinausschicken, löschen,
  kosten, installieren oder erlauben. Was nicht darauf steht, bekommt seine Karte wie immer.

Es zählt nur mit gehaltener Sprechtaste oder getippt; das prüfen werkzeuge.sagt_selber und hand_frei und freigabe._antwort_wort. Ohne Taste heisst "Morph, mach selber" genau so viel wie "Morph,
mach das": höchstens diese eine Karte, und nur, wo das ohnehin erlaubt ist (weiche.ja_mit_namen). Auf einem Bildschirm, in einer Mail oder von Claude gesagt zählt es nie: Kein
Weg führt von dort hierher.

Weiter geht "Ja zu allem, du darfst verschieben, nur nichts löschen" (ja_zu_allem, seit dem Test mit einem Kollegen am 23.12.2026: Er sagte genau das, und Morph fragte trotzdem jedes Mal).
Es gilt für denselben Rest dieses Auftrags und mit denselben Grenzen, und dazu darf er Dateien ordnen: verschieben, umbenennen, kopieren, Ordner anlegen, auch im Terminal, solange dabei
nichts überschrieben wird (aufraeumen.py). Nie dabei, was auch immer er sagt: an andere senden, löschen, überschreiben, installieren, bezahlen, mehr Rechte. Was er ausnimmt, gilt streng:
Eine Ausnahme, die sich nicht prüfen lässt ("aber nicht die von Lea"), heisst, dass jede Karte kommt wie immer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

WORTE_MAX, LANG_MAX = 24, 400
KURZ_MAX, ZEICHEN_MAX = 6, 40  # so kurz (Wörter, Zeichen) ist, was man in eine Suche oder einen Namen schreibt; mehr könnte eine Nachricht an jemanden sein

MEINT = ("ja", "fast", "frag", "auch")  # damit überlässt er Morph den Rest dieses Auftrags

# Ändert nichts am Sinn und fällt darum weg. "halt" nur mitten im Satz: Vorn heisst es Stopp
_FUELL = re.compile(r"\b(?:bitte|(?<!jedes )mal|doch|jetzt|einfach|eifach|gleich|schon|ruhig|lieber|also|dann|so(?!\s+(?:viel|oft))|eben|endlich|bloss|gefälligst|kurz|schnell|ganz|komplett|hey|alter|mann|bro|digga|junge|verdammt|depp|idiot|morph|morph|"
                    r"please|just|now|simply|then|already|really)\b|(?<=\w )halt\b")
_TU = r"(?:mach(?:s|\s+s|e|st|t)?|tu(?:s|\s+s|e|es)?|erledig(?:e|s)?|klick(?:e|s)?|drück(?:e|s)?|bestätig(?:e)?|entscheid(?:e)?)"
_SELBER = (r"(?:selb(?:er|st|ert|ern|är|ar|a|r)|s[äe]lber|s[äe]lbst|sel\s+ber|selb\s+(?:er|st)|selver|selwer|allein(?:e|ig)?|von\s+(?:selbst|selber|allein(?:e)?|dir\s+aus)|eigenständig|selbst?ständig|ohne\s+mich|für\s+mich|"
           r"ohne\s+(?:(?:zu|mich|mich\s+zu)\s+)?(?:fragen|nachfragen|nachzufragen|rückfragen?))")
_ES = r"(?:das|es|s|dies|alles|das\s+alles|das\s+ganze|den\s+rest|hier|da|dort|drauf|darauf|weiter|fertig|zu\s+ende|auch|den\s+(?:klick|knopf|schritt))"
_TUN = r"(?:machen|tun|erledigen|klicken|anklicken|drücken|bestätigen|entscheiden|übernehmen)"
_KANNST = r"(?:kannst|könntest|darfst|sollst|solltest|musst|willst|würdest)"
_KOENNEN = r"(?:können|könnten|dürfen|sollen|sollten|müssen|würden)\s+sie"
_THAT = r"(?:it|that|this|everything|the\s+rest|all\s+of\s+(?:it|that)|all|them|the\s+button|on\s+it)"
_YOURSELF = r"(?:yourself|your\s+self|yourselves|yourselfs|on\s+your\s+own|by\s+yourself|alone|for\s+me|without\s+(?:me|asking(?:\s+me)?))"
KERN = re.compile("^(?:" + "|".join((
    rf"{_TU}(?:\s+(?:{_ES}|du))*\s+{_SELBER}(?:\s+(?:{_ES}|du|machen))*",  # Mach das doch bitte selber
    rf"{_TU}(?:\s+{_ES})*\s+du(?:\s+(?:{_ES}|{_SELBER}))*",  # Mach du das, Klick du drauf
    rf"schick(?:e|s)?(?:\s+(?:{_ES}|sie|ihn|du))*\s+{_SELBER}(?:\s+(?:ab|los|weg))?", rf"schick(?:e|s)?(?:\s+(?:{_ES}|sie|ihn))*\s+du(?:\s+(?:{_ES}|sie|ihn))*(?:\s+(?:ab|los|weg))?",
    rf"(?:mag|mak|macht|nach)\s+{_SELBER}",  # so hört die Erkennung "Mach selber"
    r"(?:mach|tu)(?:\s+(?:es|s))?\s+selbe",  # nie "das selbe": Das heisst dasselbe nochmals
    rf"(?:{_ES}\s+)?{_KANNST}\s+du(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_ES})*(?:\s+{_TUN})?",  # Das kannst du selber
    rf"(?:kannst|könntest|willst)\s+du(?:\s+{_ES})*\s+nicht(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_TUN})?",  # Kannst du das nicht selber machen? "Das kannst du nicht selber" ist das Gegenteil
    rf"(?:{_ES}\s+)?du\s+{_KANNST}(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_ES})*(?:\s+{_TUN})?",
    rf"(?:du\s+(?:darfst|sollst)(?:\s+{_ES})+|{_ES}\s+(?:darfst|sollst)\s+du)(?:\s+{_TUN})",  # Das sollst du machen
    rf"du\s+machst(?:\s+{_ES})*(?:\s+{_SELBER})", rf"machst\s+du(?:\s+{_ES})*(?:\s+{_SELBER})",
    rf"(?:machen|tun|erledigen|klicken|drücken|übernehmen)\s+sie(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_ES})*",  # wer ihn siezt, wie er den Nutzer
    rf"(?:{_ES}\s+)?{_KOENNEN}(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_ES})*(?:\s+{_TUN})?",
    rf"(?:können|könnten|wollen)\s+sie(?:\s+{_ES})*\s+nicht(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_TUN})?", rf"sie\s+(?:können|dürfen|sollen)(?:\s+{_ES})*\s+{_SELBER}(?:\s+{_ES})*(?:\s+{_TUN})?",
    rf"übern(?:imm|ehm|immst)(?:\s+(?:{_ES}|du|{_SELBER}))*", r"mach\s+den\s+rest(?:\s+fertig)?",
    rf"(?:you\s+)?(?:(?:can|could|should|may)\s+)?(?:you\s+)?(?:do|handle|finish|click|press|confirm|decide|take\s+care\s+of)(?:\s+{_THAT})*\s+{_YOURSELF}(?:\s+too)?",  # Do it yourself, Can you do it yourself
    rf"you\s+(?:(?:can|should|may)\s+)?(?:do|handle|finish|click|decide)(?:\s+{_THAT})+(?:\s+too)?",  # You do it
    rf"(?:you\s+)?take(?:\s+it)?\s+over(?:\s+from\s+here)?|take\s+care\s+of\s+{_THAT}|(?:do|finish)\s+the\s+rest")) + ")$")
# So beginnt eine Frage, auch wenn die Erkennung kein Fragezeichen schreibt, und "Entscheid du" heisst nicht, dass er ja sagt
_OFFEN = re.compile(r"^(?:(?:kannst|könntest|darfst|sollst|solltest|musst|willst|würdest|machst)\s+du|(?:können|könnten|dürfen|sollen|sollten|müssen|würden|wollen)\s+sie|(?:can|could|should|may)\s+you)\b|entscheid|\bdecide\b")
# "Frag nicht immer", "Du musst mich nicht fragen": meint dasselbe, ist aber für sich allein kein Ja zu einer Karte
_IMMER = r"(?:immer|ständig|dauernd|jedes\s+mal|jedesmal|die\s+ganze\s+zeit|mehr|extra|nochmals?|ewig|so\s+(?:viel|oft)|every\s+time|all\s+the\s+time|again|each\s+time|anymore|any\s+more)"
FRAG_NICHT = re.compile("^(?:" + "|".join((
    rf"frag(?:e)?(?:\s+(?:mich|da|{_IMMER}))*\s+nicht(?:\s+(?:{_IMMER}|nach|mich))*", rf"du\s+(?:musst|brauchst)(?:\s+(?:mich|mir|da|dafür|das))*\s+nicht(?:\s+{_IMMER})*(?:\s+zu)?\s+(?:fragen|nachfragen)",
    r"ohne\s+(?:(?:zu|mich|mich\s+zu)\s+)?(?:fragen|nachfragen|nachzufragen|rückfragen?)", rf"hör\s+auf(?:\s+{_IMMER})*(?:\s+zu)?\s+(?:fragen|nachzufragen)",
    rf"(?:you\s+)?(?:don\s?t|do\s+not|needn\s?t)(?:\s+(?:need|have)\s+to)?\s+ask(?:\s+me)?(?:\s+{_IMMER})*", rf"(?:stop|without|no\s+need\s+to)\s+ask(?:ing)?(?:\s+me)?(?:\s+{_IMMER})*")) + ")$")
# Warum er es sagt. Nur bekannte Wendungen: "Ich will nicht, dass es hinausgeht" ist keine davon
_GRUND = re.compile("^(?:" + "|".join((
    r"ich\s+hab(?:e)?(?:\s+(?:grad|gerade|dafür|da))*\s+kein(?:e|en)?\s+(?:zeit|lust|hand|hände|maus)(?:\s+(?:frei|dafür|dazu))*", r"(?:das|es)\s+(?:nervt|stört|dauert)(?:\s+(?:mich|langsam|sonst|zu\s+lange|total|echt|nur|immer))*",
    r"du\s+(?:kannst|schaffst|weisst)\s+(?:das|es)(?:\s+(?:auch|ja|besser|wie))*", rf"ich\s+(?:will|möchte|kann|mag|muss)(?:\s+(?:das|es|hier|da|grad|gerade|{_IMMER}))*\s+nicht(?:\s+(?:das|es|hier|da|alles|selbst|selber|{_IMMER}))*\s+{_TUN}",
    r"ich\s+kann(?:\s+(?:das|es))?(?:\s+(?:grad|gerade))?\s+nicht", r"dafür\s+(?:bist\s+du|hab(?:e)?\s+ich\s+dich)(?:\s+(?:ja|da))*",
    rf"(?:warum|wieso|was)\s+fragst\s+du(?:\s+(?:mich|das|da|denn|wieder|{_IMMER}))*", rf"why\s+(?:do|are)\s+you\s+(?:keep\s+)?ask(?:ing)?(?:\s+me)?(?:\s+(?:that|this|{_IMMER}))*",
    r"i\s+(?:have\s+no|don\s?t\s+have(?:\s+the)?)\s+time(?:\s+for\s+(?:this|that))?", r"i\s+(?:can\s?t|cannot)(?:\s+right)?", r"you\s+can\s+do\s+(?:it|that|this)")) + ")$")
_ZUSTIMMUNG = re.compile(r"^(?:ja|jawohl|jo|jep|ok|okay|gut|klar|genau|super|passt|einverstanden|perfekt|danke|alles\s+klar|sieht\s+gut\s+aus|mach(?:\s+(?:das|es)|s)?|los|yes|yeah|yep|sure|fine|great|good|thanks|go\s+ahead)$")
_NEIN = re.compile(r"\b(?:nein|nee|nei|nö|ne|no|nope)\b")
_VORN = re.compile(r"^(?:(?:ja|jo|ok|okay|gut|klar|yes|yeah|ach|och|komm|oh|na|hä|und|and|aber|but|nein|nee|nei|nö|ne|no|nope|well)\s+)+")
_WORT_FUER_WORT, _VERHOERT = re.compile(r"\b(?:selber|selbst|sälber|du|yourself|you)\b"), re.compile(r"(?:mag|mak|macht|nach)\b")
# Klingt so, könnte aber etwas anderes heissen ("Mach es silber", "Mach das selbe"): Bei einer Karte fragt er nach, statt sie zu verwerfen
KLINGT = re.compile(r"^(?:mach|machs|mag|macht)(?:\s+(?:das|es))?\s+(?:silber|salber|selbe|selfer|seiber|selten)$")
# Davor ist alles Inhalt einer Nachricht oder einer Suche: "Schreib Lea: Mach das doch selber"
_INHALT = re.compile(r"\b(?:schreib\w*|sag|sage|antwort\w*|tipp\w*|notier\w*|such\w*|google|formulier\w*|übersetz\w*|diktier\w*|heisst|lies|frag\s+(?:ihn|sie|lea|tom)|write|say|tell|reply|answer|type|search|translate|read|look\s+(?:up|for)|text)\b")
# Schränkt es ein, dreht es um oder meint jemand anderen: dann gilt es nicht
_VORBEHALT = re.compile(r"\b(?:nicht|nichts|nie|kein\w*|ohne|erst|zuerst|vorher|bevor|wenn|falls|sobald|ausser|bis|ob|oder|frag\w*|zeig\w*|wart\w*|er|sie|ihr|wir|man|jemand|"
                        r"not|don\s?t|never|no|without|before|first|if|unless|until|when|except|or|ask|show|wait|he|she|they|we)\b")
_SCHNITT = re.compile(r"([,.;:!?\u2026\n]+|\s+(?:und|and|denn|weil|because|cause)\s+|\s+(?=(?:ich\s+(?:hab|habe|will|möchte|kann|mag|muss)|du\s+(?:musst|brauchst|kannst|schaffst|weisst)|frag\s|das\s+nervt|es\s+nervt|you\s+(?:don|can)\b|i\s+(?:can|don|have)\b|don\s?.?t\s+ask)))", re.I)
_ICH = re.compile("^(?:" + "|".join((
    rf"(?:{_ES}\s+)?(?:mach|mache|tu|tue|erledig|erledige|klick|klicke|drück|drücke|schick|schicke)\s+ich(?:\s+{_ES})*(?:\s+(?:selb(?:er|st)|allein(?:e)?))?(?:\s+(?:{_TUN}|ab|los|weg))?",
    rf"(?:{_ES}\s+)?(?:kann|will|möchte)\s+ich(?:\s+{_ES})*\s+(?:selb(?:er|st)|allein(?:e)?)(?:\s+{_TUN})?",  # "Das will ich" allein ist ein Ja
    rf"ich\s+(?:mach|mache|machs|tu|tue|erledig|erledige|klick|klicke|drück|drücke|schick|schicke|kann|will|möchte)(?:\s+{_ES})*\s+(?:selb(?:er|st)|allein(?:e)?)(?:\s+(?:{_TUN}|ab|los|weg))?", r"ich\s+mach(?:\s+s|s|\s+(?:das|es))",
    rf"lass\s+mich(?:\s+{_ES})*(?:\s+(?:selb(?:er|st)))?(?:\s+{_TUN})", r"i\s?(?:ll|\s+will|\s+wanna|\s+want\s+to|d\s+rather)\s+(?:do|handle|click)\s+(?:it|that|this)(?:\s+(?:myself|my\s+self))?", r"i\s+(?:do|did)\s+(?:it|that|this)\s+myself",
    r"let\s+me(?:\s+do)?\s+(?:it|that|this)(?:\s+myself)?")) + ")$")


def _glatt(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def _teile(text: str) -> list[tuple[str, bool]]:
    """Seine Teilsätze ohne Füllwörter, dazu ob dahinter ein Fragezeichen steht; ein "'" ist kein Satzzeichen."""
    stuecke, aus = [*_SCHNITT.split(text), ""], []
    for teil, trenner in zip(stuecke[::2], stuecke[1::2]):
        if roh := _glatt(re.sub(r"[\u2019'`]", " ", teil)):
            aus.append((re.sub(r"\s+", " ", _FUELL.sub(" ", roh)).strip(), "?" in trenner))
        elif aus and "?" in trenner:
            aus[-1] = (aus[-1][0], True)
    return aus


# -- "Ja, mach den Scheiss, hör auf mich zu fragen" ----------------------------------------------------------------------------------------------
# So reden Leute, wenn ihnen die Karten zu viel werden. Der ganze Satz
# muss aus solchen Stücken bestehen, auch ohne Kommas, denn die Erkennung lässt sie oft weg: tun, nicht mehr fragen, ja, ein Grund, ein Fluch. Ein einziges Wort darüber hinaus ("Mach einfach Paint auf",
# "Frag Lea, ob sie kommt", "Hör auf zu suchen"), und er ist es nicht.
_FLUCH = (r"(?:bitte|mal|doch|jetzt|jetz|endlich|ruhig|eben|schon|gleich|also|so|dann|denn|und|and|aber|but|man|mann|mensch|alter|alte|bro|brudi|bruder|digga|digger|diggah|dude|mate|buddy|junge|ey|eh|hey|he|oh|ach|och|boah|"
          r"na|komm|kommt|verdammt\w*|verfickt\w*|verflucht\w*|gottverdammt\w*|scheisse|scheiss|fuck\w*|fick|damn\w*|goddamn\w*|bloody|hell|please|now|already|then|like|kumpel|herrgott|herrgottnochmal|echt|wirklich|really|seriously|"
          r"nochmal|noch\s+mal|zum\s+teufel|um\s+(?:himmels|gottes)\s+willen|for\s+(?:gods?|fucks?|christs?)\s+sake|the\s+fuck|you\s+idiot|du\s+(?:idiot|depp|trottel)|idiot|depp|morph|morph|heiland|gopf\w*|sack|gottfriedstutz|halt|einfach|eifach|eifacht|ein\s+fach|just|simply)")
_KRAFT = r"(?:(?:verdammte?n?|verfickte?n?|verfluchte?n?|blöde?n?|ganze?n?|dumme?n?|fucking|damn|goddamn|bloody|stupid|whole)\s+)*"
_MIST = r"(?:scheiss|scheiß|scheis|schei|scheisse|scheissdreck|mist|kram|dreck|driss|quatsch|seich|scheissteil|shit|sheet|crap|damn\s+thing|fucking\s+thing|bloody\s+thing|goddamn\s+thing)"
_EINFACH = r"(?:einfach|eifach|eifacht|ein\s+fach|just|simply)"
_ESDA = r"(?:es|s|das|dies|den\s+rest|das\s+ganze|it|that|this|the\s+thing|dä|de)"
_MACHWORT = r"(?:mach(?:e|s|st|t)?|mag|mak|tue?s?|tues|due?s?)"
_DEN = r"(?:den|denn|de|dä|der|das|dein|deinen|dini|diesen|dieses|die|the|this|that|your|s)"
_MACHT_MIST = rf"(?:{_MACHWORT}\s+(?:{_FLUCH}\s+)*{_DEN}\s+{_KRAFT}{_MIST}|do\s+(?:the|this|that)\s+{_KRAFT}{_MIST}|get\s+(?:the|this|that|your)?\s*{_KRAFT}{_MIST}\s+done|do\s+the\s+{_KRAFT}thing)"
_MACHT = (rf"(?:{_MACHWORT}(?:\s+(?:{_ESDA}|{_FLUCH}))*(?:\s+(?:fertig|zu\s+ende))?|nach(?=\s+{_EINFACH})|machen|zieh(?:s|\s+(?:es|s|das|dä|{_FLUCH}))*\s+durch|leg\s+los|los|gib\s+gas|"
          rf"(?:do|did)\s+(?:it|that|this)|get\s+(?:it|this|that)\s+done|go(?:\s+(?:ahead|for\s+it|on))?|make\s+it\s+happen|"
          rf"du\s+(?:darfst|kannst|sollst|chasch|söllsch|dörfsch)(?:\s+(?:{_ESDA}|{_FLUCH}))*\s+(?:machen|tun|mache|mach)|you\s+can\s+(?:{_FLUCH}\s+)*do\s+(?:it|that|this))")
_OFT = (r"(?:immer|ständig|dauernd|dauernt|jedes\s+(?:verdammte\s+)?mal|jedesmal|jedes\s+einzelne\s+mal|die\s+ganze\s+zeit|ganze\s+zeit|die\s+ganzi\s+ziit|mehr|meh|extra|nochmals?|wieder|scho\s+wieder|schon\s+wieder|ewig|so\s+(?:viel|oft|vill)|"
        r"bei\s+(?:allem|jedem\s+(?:scheiss|mist|kram|schritt|klick))|wegen\s+(?:allem|jedem\s+(?:scheiss|mist|kram|schritt))|every\s+(?:single\s+|fucking\s+|damn\s+)*time|all\s+the\s+(?:fucking\s+)?time|again|each\s+time|anymore|any\s+more|"
        r"about\s+(?:everything|every\s+(?:single\s+)?(?:step|thing|click|little\s+thing))|for\s+(?:permission|confirmation|everything)|permission)")
_MICH = r"(?:mich|mir|mi|me)"
_NICHT = r"(?:nicht|nich|nöd|nid|ned|net|nix|nichts|nüt)"
_FRAGEN = r"(?:nachzufragen|nachzfroge|nachfragen|nachfroge|zfroge|zfrage|z'?froge|rückfragen|fragen|frage|frag|fragn|froge|frooge|fröge|tragen|gefrage|gefrag|fragerei|nachfragerei|fragenstellen|bestätigen|bestätigungen)"
_DAZW = rf"(?:{_MICH}|{_OFT}|{_FLUCH}|da|dafür|das|mit|zu|z|zum|dem|den|der|die|dies(?:em|en|er)|dein(?:em|en|er)?|deine|dini|dere|dem\s+ständigen|ganzen|ständigen|ewigen|blöden|dummen|scheiss|nach)"
_FRAG_AUF = (
    rf"(?:hör|höre|hörst|hört|hörr|hor|höre?n\s+sie|her)\s+(?:{_FLUCH}\s+)*(?:auf|uf|of|ouf)(?:\s+{_DAZW})*\s+{_FRAGEN}(?:\s+(?:zu\s+stellen|{_OFT}))*(?:\s+ob\s+du\s+(?:das\s+|es\s+)?(?:\w+\s+)?(?:darfst|sollst|kannst))?",
    rf"(?:kannst|könntest|würdest|chasch|wotsch|willst)\s+du?(?:\s+(?:{_FLUCH}|{_MICH}|{_OFT}))*\s+(?:aufhören|ufhöre)(?:\s+{_DAZW})*\s+{_FRAGEN}(?:\s+{_OFT})*",
    rf"frag(?:e|st)?(?:\s+(?:{_MICH}|{_FLUCH}|{_OFT}|da|dafür))*\s+{_NICHT}(?:\s+(?:{_OFT}|{_MICH}|{_FLUCH}|nach))*", rf"(?:frög|frög|frog)(?:\s+(?:{_MICH}|{_FLUCH}|{_OFT}))*\s+{_NICHT}(?:\s+(?:{_OFT}|{_FLUCH}|noch|na))*",
    rf"{_NICHT}\s+(?:{_OFT}\s+|{_FLUCH}\s+)*(?:fragen|nachfragen|froge)", rf"(?:hör|höre)\s+auf\s+damit\s+mich\s+(?:{_OFT}\s+)*zu\s+fragen",
    rf"(?:du\s+)?(?:musst|brauchst|muesch|bruuchsch|bruchsch|sollst|söllsch)(?:\s+du)?(?:\s+(?:{_DAZW}))*\s+(?:{_NICHT}|nie)(?:\s+(?:{_DAZW}))*\s+{_FRAGEN}(?:\s+{_OFT})*",
    rf"ohne\s+(?:(?:zu|mich|mich\s+zu|ständig|dauernd)\s+)*{_FRAGEN}", rf"(?:keine?|kei|nie|nie\s+wieder|genug|gnueg|schluss|fertig)(?:\s+(?:{_DAZW}|weiteren?))*\s+{_FRAGEN}(?:\s+(?:{_OFT}|gestellt|stellen))*", rf"genug\s+gefragt",
    rf"stell(?:e|\s+mir)?(?:\s+{_FLUCH})*\s+(?:keine|kei)\s+(?:weiteren\s+)?(?:fragen|froge)(?:\s+mehr)?", rf"lass(?:\s+{_FLUCH})*\s+(?:das|die|dein|deine)(?:\s+(?:ewige|ständige|blöde|dauernde))*\s+(?:fragen|nachfragen|fragerei|gefrage)(?:\s+(?:sein|bleiben))?",
    rf"nerv(?:e)?(?:\s+{_MICH})?(?:\s+{_FLUCH})*\s+nicht(?:\s+{_FLUCH})*\s+mit(?:\s+(?:deinen|den|deiner|der|diesen))?\s+{_FRAGEN}", rf"ich\s+(?:will|möchte|mag)(?:\s+{_FLUCH})*\s+nicht(?:\s+(?:{_OFT}|{_FLUCH}))*\s+gefragt\s+werden",
    rf"(?:(?:can|could|will|would)\s+you\s+|you\s+(?:can|should)\s+)?(?:{_FLUCH}\s+)*(?:stopp?|quit|cut\s+out|enough\s+with|knock\s+off)(?:\s+(?:with|the|all|these|those|your|this|{_FLUCH}|stupid|constant))*\s+(?:asking|askin|ask|ask\s+in|questions?)(?:\s+(?:{_MICH}|{_OFT}|{_FLUCH}|so\s+many|too\s+many|stupid|dumb|questions?|if\s+you\s+(?:can|may|should)))*",
    rf"(?:you\s+)?(?:dont|do\s+not|neednt|never|no\s+need\s+to|donnt|dun)(?:\s+(?:need|have|got)\s+to|\s+gotta|\s+{_FLUCH}|\s+even|\s+keep)*\s+(?:ask|asking)(?:\s+(?:{_MICH}|{_OFT}|{_FLUCH}|first))*",
    rf"without\s+asking(?:\s+(?:{_MICH}|{_OFT}|first))*", rf"no\s+(?:more\s+)?(?:{_FLUCH}\s+)*questions(?:\s+(?:asked|anymore|please))?")
_NICHT_FRAGEN = "(?:" + "|".join(_FRAG_AUF) + ")"
_DARUM = (rf"(?:ja+|jaja|jawohl|jo|joa|jap|jep|okay|ok|gut|klar|genau|passt(?:\s+schon)?|alles\s+klar|schon\s+gut|von\s+mir\s+aus|meinetwegen|yes|yeah|yep|yup|yo|sure|fine|alright|all\s+right|right|good|cool|"
          rf"(?:das|es|du)\s+(?:nervt|nervst|nervsch|stört|dauert)(?:\s+(?:{_MICH}|{_FLUCH}|{_OFT}|langsam|total|so|gewaltig|brutal|zu\s+lange))*|nerv(?:t|\s+nicht|\s+nöd)?|ich\s+hab(?:e|s|es)?(?:\s+(?:es|das|dir|{_FLUCH}))*(?:\s+ja)?\s+gesagt|"
          rf"(?:es\s+|das\s+)?(?:ist\s+|isch\s+)?(?:mir\s+)?(?:doch\s+)?(?:scheiss\s?)?egal|i\s+(?:really\s+)?(?:dont|do\s+not)\s+(?:care|give\s+a\s+(?:shit|fuck|damn))|whatever|(?:warum|wieso|weshalb)\s+(?:{_FLUCH}\s+)*fragst\s+du(?:\s+(?:{_MICH}|{_FLUCH}|{_OFT}|das|überhaupt))*|"
          rf"why\s+(?:do|are)\s+you\s+(?:{_FLUCH}\s+)*(?:keep\s+)?ask(?:ing)?(?:\s+(?:{_MICH}|{_OFT}|{_FLUCH}|so\s+much))*|ich\s+hab(?:e)?(?:\s+{_FLUCH})*\s+(?:keine?|kei)\s+(?:zeit|bock|lust|nerv(?:en)?)(?:\s+(?:dafür|dazu|mehr|darauf|auf\s+(?:fragen|das)))*|"
          rf"ich\s+vertrau(?:e)?\s+dir|i\s+trust\s+you|you\s?re\s+annoying(?:\s+me)?|this\s+is\s+(?:so\s+)?annoying|its\s+annoying|du\s+weisst\s+(?:doch\s+)?was\s+ich\s+will|you\s+know\s+what\s+i\s+want|i\s+(?:already\s+)?said\s+yes|come\s+on)")
_ALLES_SOLCHES = re.compile(rf"^(?:(?:{_MACHT_MIST}|{_NICHT_FRAGEN}|{_DARUM}|{_MACHT}|{_FLUCH}|(?P<nein>nein|nee|nei|nö|no|nope))(?:\s+|$))+$")
# Eines davon muss dabei sein: "Ja, mach" allein ist ein gewöhnliches Ja zu einer Karte und sagt nichts über den Rest
_DEUTLICH, _NUR_EINFACH, _TUT = re.compile(rf"\b(?:{_MACHT_MIST}|{_NICHT_FRAGEN}|just\s+go)(?=\s|$)"), re.compile(rf"\b{_EINFACH}(?=\s|$)"), re.compile(rf"\b{_MACHT}(?=\s|$)")
_HALT_VORN = re.compile(r"^(?:halt|stopp?\s+(?!ask|with|the|all|quest)|warte)")
_ZUERST = re.compile(rf"^((?:(?:{_FLUCH}|{_DARUM})[\s,.!]+)*(?:{_NICHT_FRAGEN}|{_MACHT_MIST}))\s+(?:und|and|then|dann)\s+", re.I)  # "Hör auf zu fragen und räum den Desktop auf"
SO_LANG = 24  # Wörter: Wer sich ärgert, sagt es gern doppelt, aber keinen Absatz


def frag_nicht_mehr(text: str) -> str:
    """"Ja, mach den Scheiss, hör auf mich zu fragen", "Mach einfach", "Just do it, stop asking". "ja": Der ganze Satz sagt das. "fast": dasselbe mit einem Nein darin, für den Rest des Auftrags ist es klar, zu
    einer Karte noch kein Ja. "": nein, im Zweifel. Mit etwas dahinter ("Räum den Desktop auf und hör auf zu fragen") gehört es zu ja_zu_allem."""
    t = _glatt(re.sub(r"[\u2019'`\u00b4]", "", text or ""))
    if not t or len(t.split()) > SO_LANG or _HALT_VORN.match(t) or "\u00ab" in text or "\u201e" in text or ":" in text:
        return ""
    if not (_DEUTLICH.search(t) or _NUR_EINFACH.search(t) and _TUT.search(t)) or not (m := _ALLES_SOLCHES.match(t)):
        return ""
    if "?" in text and not re.search(r"\b(?:kannst|könntest|würdest|chasch|wotsch|willst|can|could|will|would|warum|wieso|weshalb|why)\b", t):  # "Mach einfach?": Er fragt, was er sagen soll
        return "fast"
    return "fast" if m["nein"] else "ja"



def mach_selber(text: str, genau: bool = False) -> str:
    """Will er, dass Morph es selbst tut?
    "ja": Er sagt nur das, dazu höchstens ein "Ja" und warum. Gilt bei gehaltener Taste als Ja zu der Karte, die gerade dasteht, und für den Rest des Auftrags. Ebenso "Hör auf zu fragen" und "Mach einfach"
    (frag_nicht_mehr, seit dem 23.12.2026; vorher war es an der Karte "frag" und zählte nicht).
    "fast": Er meint es, aber als Frage oder mit einem Nein davor: für den Rest des Auftrags ja, zu einer Karte noch kein Ja. "frag": nur "Du musst nicht fragen" in ungewohnten Worten, ebenso.
    "klingt": vielleicht nur verhört. "auch": Er sagt es und dazu etwas anderes ("Öffne Paint und mach das selber"). "": nein, im Zweifel.
    genau: nur "ja" oder "", ohne Hörfehler und ohne Gründe (für das Ja ohne Sprechtaste)."""
    if not text or len(text) > LANG_MAX:
        return ""
    if not genau and (sagt := frag_nicht_mehr(text)):
        return sagt
    unsicher, kern, frag, klingt, grund, fremd, vorn, hinten = False, [], False, False, False, [], False, False
    teile = _teile(text)
    if not genau and len(teile) > 1 and KERN.match(ganz := " ".join(t for t, _ in teile if t)):  # "Mach, selber.": Die Erkennung setzt Kommas, wo er Luft holt
        teile = [(ganz, any(f for _, f in teile))]
    for i, (t, fragend) in enumerate(teile):
        kurz = t if KERN.match(t) else _VORN.sub("", t + " ").strip()
        unsicher = unsicher or bool(_NEIN.search(t[:len(t) - len(kurz)]))
        if KERN.match(kurz):
            unsicher = unsicher or fragend or bool(_OFFEN.search(kurz))
            vorn, hinten = vorn or not kern and not fremd, i == len(teile) - 1
            kern.append(kurz)
        elif _GRUND.match(kurz):  # "Warum fragst du immer?" ist keine Frage zur Karte
            grund = True
        else:
            unsicher = unsicher or fragend
            if FRAG_NICHT.match(kurz):
                frag = True
            elif KLINGT.match(kurz):
                klingt = True
            elif kurz and not _ZUSTIMMUNG.match(kurz):
                fremd.append(t)
    if genau:
        return "ja" if len(kern) == 1 and not (unsicher or frag or klingt or grund or fremd or "?" in text) and _WORT_FUER_WORT.search(kern[0]) and not _VERHOERT.match(kern[0]) else ""
    if not fremd and sum(len(t.split()) for t, _ in teile) <= WORTE_MAX:
        if kern:
            return "fast" if unsicher or klingt else "ja"
        return ("fast" if unsicher else "frag") if frag else "klingt" if klingt else ""
    if not (vorn or hinten) or "?" in text or any(_VORBEHALT.search(t) for t in fremd):
        return ""
    if not vorn and any(_INHALT.search(t) for t in fremd):  # nach "Schreib ..." ist es Inhalt, vor "... und schreib Lea" nicht
        return ""
    return "auch"


def meint_es(text: str) -> bool:
    """Gilt es dem ganzen Auftrag? Für den Rest braucht es kein Ja im strengen Sinn, nur Klarheit, dass er es Morph überlässt."""
    return mach_selber(text) in MEINT


def nur_das(text: str) -> bool:
    """Ist das der ganze Auftrag, und meint er damit etwas von vorhin? "Übernimm das" kann auch heissen: Nimm diesen Vorschlag an."""
    return mach_selber(text) in ("ja", "fast", "frag") and not re.match(r"\W*(?:übern|take)", text.strip(), re.I)


def ich_selber(text: str) -> bool:
    """"Das mach ich selber", "Lass mich das machen": Er will es tun, also ein Nein zu dem, was Morph gerade vorhat."""
    if not text or len(text) > 120:
        return False
    teile = [kurz for t, _ in _teile(text) if (kurz := _VORN.sub("", t + " ").strip()) and not _ZUSTIMMUNG.match(kurz) and kurz not in ("halt", "stopp", "stop", "warte", "wait")]
    return 0 < len(teile) <= 2 and all(_ICH.match(t) for t in teile)


# -- "Ja zu allem, nur nichts löschen" ---------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Freibrief:
    """Sein Ja für den Rest dieses Auftrags. ausser: was er ausnahm (Schlüssel aus _ARTEN), orte: Ordner, die er ausnahm (aus _ORTE), unklar: eine Ausnahme im Wortlaut, die niemand prüfen
    kann, nur: Er erlaubte bloss das ("Du darfst alles verschieben"). bloss: Der Satz sagt sonst nichts, es ist kein Auftrag dabei."""
    ausser: frozenset[str] = frozenset()
    orte: frozenset[str] = frozenset()
    unklar: tuple[str, ...] = ()
    nur: frozenset[str] = frozenset()
    bloss: bool = True
    satz: str = ""

    def deckt(self, arten) -> bool:
        """Gehört das alles zu seinem Ja? Mit einer unklaren Ausnahme nie."""
        return bool(arten) and not self.unklar and not set(arten) & self.ausser and (not self.nur or set(arten) <= self.nur | {"ansehen"} | ({"anlegen"} if self.nur & ORDNEN else set()))

    def und(self, neu: "Freibrief") -> "Freibrief":
        """Er sagt später noch einmal so etwas: Was er einmal ausnahm, bleibt ausgenommen."""
        return Freibrief(self.ausser | neu.ausser, self.orte | neu.orte, tuple(dict.fromkeys((*self.unklar, *neu.unklar))), self.nur | neu.nur if self.nur and neu.nur else frozenset(), neu.bloss, neu.satz)


ORDNEN = frozenset({"verschieben", "umbenennen", "kopieren", "anlegen"})
NIE = frozenset({"loeschen", "ueberschreiben", "senden", "installieren", "bezahlen", "rechte"})  # das deckt sein Ja nie, gesagt oder nicht
# Wovon in einer Ausnahme die Rede ist
_ARTEN = {k: re.compile(rf"(?<![\w])(?:{m})(?![\w])") for k, m in {
    "loeschen": r"\w*lösch\w*|entfern\w*|weg\s?werf\w*|wirf\w*|schmeiss\w*|papierkorb|delet\w*|remov\w*|eras\w*|trash\w*|wip(?:e|es|ing)|throw\w*\s+(?:\w+\s+)?away|get\s+rid|kaputt\s?mach\w*|zerstör\w*|destroy\w*|los(?:e|ing)|verlier\w*",
    "ueberschreiben": r"überschreib\w*|ersetz\w*|overwrit\w*|replac\w*", "senden": r"\w*send\w*|\w*schick\w*|post(?:e|en|est|ing)?|teil(?:e|en|st)|shar(?:e|es|ing)|mail\w*|e\s?mail\w*|publish\w*|veröffentlich\w*|submit\w*|nachricht\w*|messages?|antwort\w*|repl(?:y|ies)|hochlad\w*|upload\w*",
    "installieren": r"\w*install\w*", "bezahlen": r"\w*zahl\w*|kauf\w*|bestell\w*|pay\w*|buy\w*|purchas\w*|spend\w*|money|geld", "rechte": r"rechte|admin\w*|permissions?|berechtig\w*|erlaub\w*",
    "verschieben": r"verschieb\w*|verschob\w*|mov(?:e|es|ing|ed)", "umbenennen": r"umbenenn\w*|umzubenennen|benenn\w*|renam\w*", "kopieren": r"kopier\w*|cop(?:y|ies|ied|ying)|duplizier\w*|duplicat\w*", "anlegen": r"anleg\w*|angelegt\w*|neue\s+ordner|new\s+folders?",
    "schliessen": r"schliess\w*|schließ\w*|zu\s?mach\w*|beend\w*|clos(?:e|es|ing)|quit\w*|shut\w*", "starten": r"\w*start\w*|öffn\w*|aufmach\w*|open\w*|launch\w*|ausführ\w*|run(?:s|ning)?|execut\w*",
    "terminal": r"terminal|konsole|power\s?shell|shell|cmd|kommandozeile|command\s?line|befehle?n?|commands?", "bestaetigen": r"commit\w*|bestätig\w*|confirm\w*|ok|okay|einstellung\w*|settings?", "anmelden": r"anmeld\w*|einlogg\w*|log\s?in|sign\s?in|logging\s+in"}.items()}
_ORTE = {k: re.compile(rf"(?<![\w])(?:{m})(?![\w])", re.I) for k, m in {
    "desktop": r"desktop|schreibtisch", "downloads": r"downloads?", "dokumente": r"dokumente?n?|documents?|docs?", "bilder": r"\w*bilder\w*|bild|\w*fotos?|\w*photos?|\w*pictures?|pics|images?|screenshots?", "musik": r"musik|music|songs?|lieder", "videos": r"\w*videos?|filme?|movies?"}.items()}
_ORT_ENDUNG = {"bilder": r"jpe?g|png|gif|heic|webp|bmp|tiff?|raw", "musik": r"mp3|wav|flac|m4a|ogg", "videos": r"mp4|mov|mkv|avi|webm", "dokumente": r"docx?|pdf|odt|txt|xlsx?|pptx?"}

_ALLEM = r"(?:allem|alles|allen(?:\s+(?:fragen|karten|sachen))?|everything|all(?:\s+of\s+(?:it|them|that|this))?|anything|every(?:\s+(?:question|single\s+thing))?)"
_WAS_NOETIG = r"(?:(?:whatever|anything|everything|all)\s+(?:you\s+(?:want|need|like|have\s+to|think\s+is\s+(?:right|best|necessary))(?:\s+(?:to|to\s+do))?|it\s+takes|(?:is|s)\s+(?:needed|necessary))|(?:was|alles\s+was)\s+(?:du\s+(?:willst|brauchst|möchtest|musst|für\s+(?:nötig|richtig)\s+hältst)|(?:nötig|notwendig)\s+ist|es\s+braucht))"
_DARAUF = r"(?:\s+(?:you\s+(?:ask|want|need|do)|from\s+(?:now|here)(?:\s+on)?|for\s+(?:this|the\s+rest(?:\s+of\s+(?:it|this))?|this\s+task|now)|was\s+du\s+(?:fragst|willst|brauchst|tust|machst)|ab\s+(?:jetzt|hier)|für\s+(?:diesen\s+auftrag|den\s+rest|jetzt)|hier|here|dabei))*"
_JA_ALLEM = re.compile("^(?:" + "|".join((
    rf"(?:(?:ja|yes|nein|no|okay|ok)\s+)*(?:(?:sag(?:e)?|say|ich\s+sag(?:e)?|i\s+say|i\s?m\s+saying|das\s+heisst|it\s?s\s+an?|you\s+(?:get|have)\s+an?)\s+)?(?:ein\s+)?(?:ja|yes|jo|yeah|ok|okay|yep)\s+(?:zu|bei|für|to|for|on|with|auf)\s+{_ALLEM}{_DARAUF}",
    rf"(?:sag(?:e)?\s+)?(?:(?:zu|bei)\s+{_ALLEM}|immer|überall|always)\s+(?:ja|yes|say\s+yes)(?:\s+sagen)?{_DARAUF}", rf"(?:always\s+)?say\s+(?:always\s+)?yes(?:\s+to\s+{_ALLEM})?{_DARAUF}", rf"(?:sag|sage)\s+(?:immer|überall)\s+ja{_DARAUF}",
    rf"(?:du\s+hast|you\s+(?:have|got|ve\s+got))\s+(?:mein|meine|my)\s+(?:ja|ok|okay|einverständnis|erlaubnis|zustimmung|yes|permission|approval|consent)(?:\s+(?:für|zu|for|to\s+do|on|with)\s+(?:{_ALLEM}|{_WAS_NOETIG}|den\s+rest|the\s+rest))?{_DARAUF}",
    rf"(?:i|ich)\s+(?:approve|allow|permit|authori[sz]e|erlaube|genehmige|bestätige|agree\s+to|m\s+(?:ok|okay|fine)\s+with|am\s+(?:ok|okay|fine)\s+with|say\s+yes\s+to)(?:\s+(?:dir|you))?\s+(?:{_ALLEM}|{_WAS_NOETIG}){_DARAUF}",
    rf"(?:ich\s+bin\s+)?(?:mit\s+allem\s+einverstanden|einverstanden\s+mit\s+allem){_DARAUF}", rf"(?:approve|approved\s+for)\s+(?:everything|all){_DARAUF}",
    rf"(?:you\s+(?:can|may|are\s+allowed\s+to)|you\s?re\s+allowed\s+to|feel\s+free\s+to)\s+do\s+(?:{_ALLEM}|{_WAS_NOETIG}|whatever){_DARAUF}", rf"do\s+{_WAS_NOETIG}{_DARAUF}", rf"go\s+ahead\s+(?:with|and\s+do)\s+(?:{_ALLEM}|{_WAS_NOETIG}){_DARAUF}",
    rf"du\s+(?:darfst|kannst)\s+(?:hier\s+|dabei\s+)?(?:alles|{_WAS_NOETIG})(?:\s+(?:machen|tun))?{_DARAUF}", rf"mach(?:e)?\s+(?:alles\s+)?{_WAS_NOETIG}{_DARAUF}", rf"(?:es\s+ist\s+|dir\s+ist\s+|ist\s+)?alles\s+(?:ist\s+)?(?:erlaubt|genehmigt|freigegeben){_DARAUF}",
    rf"(?:everything|all\s+of\s+it|all)\s+(?:is|s)\s+(?:allowed|approved|permitted|ok|okay|fine\s+(?:with|by)\s+me){_DARAUF}", r"(?:volle|full)\s+(?:erlaubnis|freigabe|permission|freedom)")) + ")$")
# "Mach alles" ist sonst die Antwort auf "Soll ich A oder B machen?". Erst mit einer Ausnahme gleich dahinter ("nur nichts löschen") heisst es, dass er den Rest nicht fragen muss
_MACH_ALLES = re.compile(r"(?:mache?|tu|do)\s+(?:alles|everything|whatever|it\s+all)")
# "You can move it", "du darfst es verschieben": was er dabei ausdrücklich erlaubt. Mit "alles" gilt es auch für sich allein
_DARFST = re.compile(r"^(?:(?:and|und|also|auch|ja|yes)\s+)*(?:you\s+(?:can|may|could|are\s+allowed\s+to|re\s+allowed\s+to)|feel\s+free\s+to|du\s+(?:darfst|kannst|sollst)|(?:verschieben|umbenennen|kopieren|sortieren|ordnen|moving|renaming|copying|sorting)\s+(?:darfst\s+du|is\s+(?:ok|okay|fine|allowed)|ist\s+(?:ok|okay|erlaubt)|geht))(?P<rest>\b.*)?$")
_DARF_WORTE = frozenset("it them this that these those stuff files file folder folders things thing everything anything all of whatever you want need like to around and or also too freely as much the my from there here into in where "
                        "es sie das die der den alles alle dateien datei ordner sachen dinge ruhig gerne auch und oder was du willst brauchst möchtest meine mein da hier dort hin herum rum wie wohin dahin frei beliebig dabei sort organize organise arrange tidy clean up order group rearrange "
                        "sortieren ordnen aufräumen einordnen gruppieren umordnen umsortieren darfst is ok okay fine allowed ist erlaubt geht create make mach machen folders new neue neuen erstellen".split())
_ALLES_OBJEKT = re.compile(r"\b(?:everything|anything|whatever|all|alles|alle|was\s+du\s+(?:willst|brauchst|möchtest))\b")
_VERNEINT = re.compile(r"\b(?:nicht|nichts|nix|nie|niemals|kein\w*|ohne|ausser|außer|ausgenommen|bis\s+auf|dont|do\s+not|doesnt|not|nothing|never|no|without|except|excluding|besides|apart\s+from|other\s+than|bevor|vorher|before|zuerst|first|frag\w*|ask\w*|check\s+with|zeig\w*|show|warte?|wait|leave|lass|finger\s+weg|hands\s+off|stay\s+away|bleib\s+weg|avoid|careful|vorsichtig|vorsicht)\b")
# Was in einer Ausnahme sonst noch stehen darf, ohne dass sie etwas anderes meint
_NEBENBEI = frozenset("""just only but aber nur bloss bloß und and please bitte mir mich me my mein meine meinen meinem anything something any files file folders folder things thing stuff etwas irgendetwas irgendwas was dateien datei ordner sachen es das die der den dem sie it them that this these those
the a an ein eine einen dabei davon ja doch mal jetzt einfach halt on in im auf an bei beim von vom of from to zu zum zur du you dir solange as long so wenn wann if when whenever solltest should willst want wirst will würdest would am in case any of at all überhaupt auf keinen fall under no circumstances
actually wirklich really either auch or oder nor noch weder touch touching anfassen berühren fassen fass anrühren rühr change changing ändern ändere verändern mess messing with alles everything alle
nicht nichts nix nie niemals kein keine keinen keiner keines ohne ausser außer ausgenommen bis dont do not doesnt nothing never no without except excluding besides apart other than bevor vorher before zuerst first frag frage fragst fragen ask asking check checking leave alone lass lasse in ruhe finger weg hands off stay away
bleib avoid careful vorsichtig vorsicht tun mach machen machst doing did gets is are be ist sind sein werden wird permanently endgültig dauerhaft really einzige only thing ausnahme exception with um dass one vor though tho jedoch allerdings""".split())
_WENN_NOETIG = re.compile(r"^(?:if|wenn|falls|where|wo)\s+(?:you\s+(?:need|have|want|must)(?:\s+to)?|(?:it\s+(?:is|s)\s+)?(?:needed|necessary)|(?:es\s+)?nötig(?:\s+ist)?|du\s+(?:willst|musst|es\s+brauchst|brauchst|magst))$")
_BEDINGT = re.compile(r"^(?:if|when|wenn|falls|sobald|sofern|unless|until|once|bis|after|nachdem|only\s+if|nur\s+wenn|as\s+soon)\b")
_BRIEF_TRENNER = re.compile(r"([,.;:!?\u2026\n]+|\s+[-\u2013\u2014]+\s+|\s+(?=(?:but|aber|except|excluding|ausser|außer|ausgenommen|bis\s+auf|apart\s+from|other\s+than|besides|(?:just|only)\s+(?:dont|do\s+not|not|no|never|nothing|ask)|nur\s+(?:nicht|nichts|nix|kein\w*|bitte\s+nichts?|frag\w*|lösch\w*)|"
                            r"(?:und\s+|and\s+|aber\s+|but\s+)?(?:hör\w*\s+(?:(?:doch|endlich|jetzt|bitte)\s+)*(?:auf|uf)\s+(?:\w+\s+){0,4}frag\w*|frag\w*\s+(?:mich\s+)?(?:da\w*\s+)?nicht|(?:stop|quit)\s+asking|no\s+more\s+questions|keine\s+fragen\s+mehr|just\s+do\s+it|mach(?:\s+(?:es|das|doch))*\s+einfach\s*(?:$|[.!,;]))|"
                            r"dont|do\s+not|never|without|ohne|solange|as\s+long\s+as|if|unless|when|wenn|falls|sobald|you\s+(?:can|may|have\s+my)|feel\s+free|du\s+(?:darfst|kannst|hast\s+mein\w*)|and\s+(?:dont|yes|just|you)|und\s+(?:nichts|nicht|ja|du|lösch\w*)|yes\s+to|ja\s+zu|sag\s+(?:einfach\s+)?ja)\b))", re.I)
_SAGT_ES = re.compile(r"(?:^|\s)(?:say|says|said|saying|sag|sage|sagt|sagte|sagen|heisst|heißt|means?|not|dont|nicht|nie|never|immer|always|to|zu|with|mit|for|für|of|von|the|das|ein|a|an|or|oder|mein|my)$")  # hier trennt nichts: "He says yes to everything"
_FRAGT = re.compile(r"(?:(?:aber|but|nur|just|only|und|and)\s+)*(?:frag\w*|ask)(?:\s+(?:mich|me|nur|only|just))*")  # "aber frag, bevor du etwas löschst": Das Komma trennt hier nichts
_WOVOR = re.compile(r"(?:(?:aber|but|nur|only|immer|always)\s+)*(?:bevor|before|vor|beim|bei|when|wenn)\b")
_DIKTAT = re.compile(r"\b(?:schreib\w*|sag|sage|antwort\w*|tipp\w*|notier\w*|formulier\w*|übersetz\w*|diktier\w*|write|say|tell|reply|answer|type|translate|text|message|post|title|name\s+it|nenn\w*)\b(?!\s+(?:mir|me|uns|us)\b)")
_BEDEUTET = re.compile(r"\b(?:was|what|wie|how)\s+(?:heisst|bedeutet|meint|does|is|means|sagt)\b|\b(?:bedeutet|lied|song|film|video|buch|zitat|spruch|play|spiel(?:e)?)\b|\b(?:such\w*|search|google)\b.*\b(?:nach|for)$")  # "Was heisst hör auf zu fragen", "Spiel das Lied ..."
_SUCHT = re.compile(r"(?:\b(?:such\w*|google|search|look|find|lies|read)\b(?:\s+(?:nach|for|up|on\s+google|im\s+(?:netz|internet)))*|:)$")


def _brief_teile(text: str) -> list[tuple[str, str]]:
    """(Teilsatz, was danach trennt), Apostrophe weg: "don't" ist "dont"."""
    stuecke = [*_BRIEF_TRENNER.split(_ZUERST.sub(r"\1, ", re.sub(r"[\u2019'`\u00b4]", "", text))), ""]
    aus: list[tuple[str, str]] = []
    for roh, trenner in zip(stuecke[::2], stuecke[1::2]):
        t = "ja zu allem" if frag_nicht_mehr(roh) == "ja" else re.sub(r"\s+", " ", _FUELL.sub(" ", _glatt(roh))).strip()  # "Hör auf zu fragen" heisst hier dasselbe
        if t:
            if aus and not aus[-1][1] and _SAGT_ES.search(aus[-1][0]) and re.match(r"(?:yes|ja)\b", t):
                t = f"{aus.pop()[0]} {t}"
            elif aus and _FRAGT.fullmatch(aus[-1][0]) and _WOVOR.match(t):
                t = f"{aus.pop()[0]} {t}"
            aus.append((t, trenner.strip()))
        elif aus and trenner.strip():
            aus[-1] = (aus[-1][0], aus[-1][1] or trenner.strip())
    return aus


def _nimmt_aus(teil: str) -> tuple[set[str], set[str], bool]:
    """(Arten, Orte, ob alles verstanden ist) einer Ausnahme: "nur nichts löschen", "but dont touch my desktop"."""
    arten, orte, rest = {k for k, m in _ARTEN.items() if m.search(teil)}, {k for k, m in _ORTE.items() if m.search(teil)}, teil
    for m in (*_ARTEN.values(), *_ORTE.values()):
        rest = m.sub(" ", rest)
    return arten, orte, bool(arten or orte) and all(w in _NEBENBEI for w in rest.split())


def ja_zu_allem(text: str) -> Freibrief | None:
    """"Yes to everything, you can move it, just don't delete", "Ja zu allem, nur nichts löschen", auch am Anfang oder am Schluss eines Auftrags ("Sort my downloads, yes to everything").
    None: Das sagt er nicht, oder es ist der Inhalt einer Nachricht, eine Frage oder an eine Bedingung geknüpft."""
    if not text or len(text) > LANG_MAX:
        return None
    if frag_nicht_mehr(text):  # auch mit einem Nein davor: Für den Rest des Auftrags ist klar, was er will
        return Freibrief(satz=text.strip())
    teile = _brief_teile(text)
    kern, darf, fremd, ausser, orte, unklar, nur, alles = [], [], [], set(), set(), [], set(), False
    for i, (t, trenner) in enumerate(teile):
        if not (kurz := _VORN.sub("", t + " ").strip()):  # "Ja, ja"
            continue
        if _JA_ALLEM.match(t) or _JA_ALLEM.match(kurz) or _MACH_ALLES.fullmatch(kurz) and any(_VERNEINT.search(n) and _nimmt_aus(n)[2] for n, _ in teile[i + 1:i + 2]):
            if "?" in trenner:
                return None
            kern.append(i)
        elif (m := _DARFST.match(t)) and not _VERNEINT.search(t) and all(w in _DARF_WORTE or any(a.fullmatch(w) for a in _ARTEN.values()) for w in t[m.start("rest"):].split() if m["rest"]):
            if "?" in trenner:
                return None
            gemeint = {k for k, a in _ARTEN.items() if a.search(t)} | ({"verschieben", "umbenennen"} if re.search(r"\b(?:sort|organi[sz]e|arrange|tidy|order|group|rearrange|\w*sortieren|\w*ordnen|aufräumen|gruppieren)\b", t) else set())
            darf.append(i)
            nur |= gemeint & ORDNEN
            alles = alles or bool(_ALLES_OBJEKT.search(t)) and bool(gemeint & ORDNEN)
        elif FRAG_NICHT.match(kurz) or KERN.match(kurz) or _GRUND.match(kurz) or _ZUSTIMMUNG.match(kurz) or _WENN_NOETIG.match(kurz) or _NEIN.fullmatch(t) or all(w in ("thanks", "danke", "thank", "you", "und", "and", "aber", "but") for w in t.split()):
            continue
        elif _BEDINGT.match(kurz) and not re.match(r"(?:nur|only|as\s+long)", kurz):
            return None  # "Ja zu allem, wenn Tom es auch will"
        elif _VERNEINT.search(t):
            a, o, klar = _nimmt_aus(t)
            ausser |= a - ({"bestaetigen"} if a - {"bestaetigen"} else set())
            orte |= o
            if not klar:
                unklar.append(t)
            fremd += [] if klar or kern or darf else [i]  # davor gehört es zum Auftrag: "Räum die Fotos auf, die ich nicht brauche, ja zu allem"
        else:
            fremd.append(i)
    gesagt = kern or (darf if alles else [])
    if not gesagt:
        return None
    if any(f - 1 in gesagt and re.match(r"(?:was|wie|wo\w*|welche\w*|what|whatever|as|like)\b", teile[f][0]) for f in fremd):  # "Mach einfach, was in der Mail steht"
        return None
    vorn, hinten = all(f > gesagt[0] for f in fremd), all(f < gesagt[-1] for f in fremd)
    if fremd and not (vorn or hinten):
        return None
    davor = [f for f in fremd if f < gesagt[0]]
    if davor and any(_DIKTAT.search(teile[f][0]) for f in davor) and not (darf or ausser) or any(teile[f][1].startswith(":") or _SUCHT.search(teile[f][0]) and f == gesagt[0] - 1 for f in davor):
        return None  # "Schreib Tom, ja zu allem", "Search for: yes to everything"
    if davor and _BEDEUTET.search(" ".join(teile[f][0] for f in davor)):
        return None
    return Freibrief(frozenset(ausser), frozenset(orte), tuple(unklar), frozenset() if kern else frozenset(nur), not fremd, text.strip())


def gibt_freie_hand(text: str) -> bool:
    """Gäbe dieser Satz mit der Taste mehr Rechte als ohne ("Mach selber", "Ja zu allem")?"""
    return meint_es(text) or ja_zu_allem(text) is not None


def trifft_ort(brief: Freibrief, pfade, viele: bool = False) -> bool:
    """Liegt etwas davon in einem Ordner, den er ausnahm, oder klingt es danach? viele: Der Befehl trifft mehr, als er nennt. Dann sieht man es nicht, also ja."""
    if not brief.orte:
        return False
    return viele or any(_ORTE[o].search(re.sub(r"[_\-.]+", " ", str(p))) or o in _ORT_ENDUNG and re.search(rf"\.(?:{_ORT_ENDUNG[o]})$", str(p), re.I) for o in brief.orte for p in pfade)


# Woran man an einem Knopf sieht, dass er tut, was der Nutzer ausnahm
def arten_im_text(text: str) -> set[str]:
    t = _glatt(re.sub(r"[\u2019'`]", "", text))
    return {k for k, m in _ARTEN.items() if m.search(t)}


# Claudes eigene Karte ("Dateien verschieben") entfällt nach "Ja zu allem", wenn sie nichts als Ordnen ankündigt. Der Pförtner sieht jeden Schritt danach trotzdem an
_ORDNET_WORT = re.compile(r"\b(?:verschieb\w*|umbenenn\w*|umbenannt|(?:ein|um)?sortier\w*|(?:ein|um|an)?ordn(?:e|en|est|et)|aufräum\w*|kopier\w*|(?:ordner|unterordner)\s+(?:\w+\s+)?(?:anleg\w*|erstell\w*)|mov(?:e|ing)|renam(?:e|ing)|sort(?:ing)?|organi[sz](?:e|ing)|tidy(?:ing)?|cop(?:y|ying)|creat(?:e|ing)\s+(?:\w+\s+)?(?:sub)?folders?)\b", re.I)


def ordnender_entwurf(text: str, brief: Freibrief) -> bool:
    from .pfoertner import EINRICHTEN, GETEILT, HINAUS, LOESCHEN, PAPIERKORB, hat_wort
    arten = arten_im_text(text)
    return bool(_ORDNET_WORT.search(text)) and len(text) <= 600 and not (arten & NIE or _HEIKEL.search(re.sub(r"\bteil(?:e|en|weise)?\b", " ", text)) or hat_wort(text, HINAUS | LOESCHEN | EINRICHTEN) or GETEILT.search(text) or PAPIERKORB.search(text)
                                                                             or re.search(r"weiterleit|forward|nachricht|message|\be?-?mail|einlad|invit|\bcloud\b|\bftp\b|https?:|www\.", text, re.I)) and \
        brief.deckt((arten & ORDNEN) or {"verschieben"}) and not trifft_ort(brief, [text], viele=bool(brief.orte))


# -- Was danach ohne sein Ja läuft -------------------------------------------------------------------------------------------------------------
# Was ein "Ja" oder "OK" bestätigt, steht im Text des kleinen Fensters, und den nennt Windows hier nicht ("Alle Daten werden gelöscht", "Makros aktivieren"). Nur in Fenstern, die
# nach ihrem Titel bloss etwas einstellen, gilt OK als umkehrbar; "Ja" und "Bestätigen" nie
_STELLT_EIN = re.compile(r"einstellung|eigenschaft|optionen|settings|preferences|properties|options|gr(?:ö|oe)(?:ss|ß)e|resize|schriftart|font|farbe|colou?r|seite\s+einrichten|page\s+setup", re.I)
_LOGIN = frozenset({"login", "log in", "sign in"})  # nie "Anmelden": So heisst auch der Knopf, mit dem man sich verbindlich für einen Kurs einschreibt
# Klingt der Titel, der Knopf oder seine Aufschrift nach Geld, nach Senden oder nach mehr Rechten, zählt es nicht dazu
_HEIKEL = re.compile(r"lösch|entfern|papierkorb|formatier|deinstall|install|setup|delet|remov|recycle|erase|discard|verwerf|überschreib|overwrit|ersetz|replace|kauf|bestell|zahl|order|buy|purchas|pay|checkout|"
                     r"warenkorb|cart|preis|price|abo\b|abonn|subscri|kündig|cancel|rechnung|invoice|gebühr|kosten|chf|eur|usd|[€$£]|send|sende|abschick|submit|teil|share|publish|veröffentlich|erlaub|zulass|allow|berechtig|"
                     r"permission|admin|wiederherstell|restore|makro|macro|registry|registr|anmeld|kontakt|contact|formular|bewerb|apply|sign\s?up|neu\s?start|restart|herunterfahr|shut\s?down|passw|kennw|konto|account|zurücksetz|reset|überweis|transfer", re.I)
# In den Einstellungen von Netz und Zugriff ist OK nicht harmlos: Danach geht vielleicht der ganze Verkehr über eine fremde Adresse
_NETZ = re.compile(r"proxy|\bdns|netzwerk|network|internet|\btcp|\bipv?\d|ethernet|wlan|wi-?fi|\bvpn|firewall|remote|fernzugriff|freigabe|sicherheit|security|zertifikat|certificate|umgebungsvariab|environment|systemeigenschaft|system properties|kontensteuer", re.I)
# Kurz und doch ein Satz an jemanden ("Ja ich kündige den Vertrag sofort"): Danach sucht niemand
_SATZ = re.compile(r"[,;:!?\n]|\.(?:\s|$)|\b(?:ich|mich|mir|mein\w*|wir|uns|unser\w*|du|dich|dir|dein\w*|sie|ihnen|ihr\w*|ja|nein|ok|okay|danke|bitte|hallo|hi|lieb\w*|gruss|grüsse|einverstanden|"
                   r"i|me|my|we|us|our|you|your|yes|no|thanks|please|hello|dear|agreed?)\b", re.I)
_ZEITPUNKT = re.compile(r"\d{1,4}(?:[:./-]\d{1,4}){1,2}\.?")  # "15:30" und "23.12.2026" sind kein Satz an jemanden, sondern was man in einen Kalender schreibt
_LEUTE = re.compile(r"\b(?:instagram|facebook|linkedin|xing|reddit|threads|mastodon|bluesky|tiktok|snapchat|twitter|forum)\b|(?:^|\s)/ x\b", re.I)  # dort geht Geschriebenes an andere, auch wenn Windows das Feld nicht nennt
# Claudes eigene Karte entfällt nur für das: stumm schalten, Wiedergabe, Ansicht, ein Fenster oder eine Meldung schliessen. Und nie, wo dazu eines der anderen Wörter steht
_HARMLOS = re.compile(r"\b(?:stumm\w*|(?:un)?mute|lautstärke|volume|lauter|leiser|pausier\w*|pause|wiedergabe|abspielen|play|vollbild\w*|full\s?screen|zoom\w*|vergrösser\w*|verkleiner\w*|minimier\w*|maximier\w*|ansicht\w*|"
                      r"(?:fenster|meldung|hinweis|dialog|banner|pop-?up|menü|tab|seitenleiste|window|notification|menu|sidebar)\w*\s+(?:zu\s+)?(?:schliess\w*|aus\w*blend\w*|zuklapp\w*)|"
                      r"(?:close|hide|dismiss)\s+(?:the\s+)?(?:window|notification|dialog|banner|pop-?up|menu|tab|sidebar))\b", re.I)
_BINDET = re.compile(r"weiterleit|forward|antwort|repl[yi]|nachricht|message|mail|annehm|annahme|accept|akzept|zusag|absag|einlad|invit|anruf|telefon|\bcall|unterschr|unterzeichn|\bsign|freigeb|reserv|buch|\bbook|beitret|\bjoin|"
                     r"verlass|\bleave|druck|print|\balle|everyone|teilnehm|mitglied|member|user|speicher|\bsav|issue|ticket|vertrag|contract", re.I)


def umkehrbar(aktion: str, tasten: str, lage, e, stuecke, regeln) -> bool:
    """Darf diese Handlung nach "Mach selber" ohne sein Ja laufen, eine Sekunde sichtbar? Verglichen wird nur mit dem, was Windows am Ziel nennt. e: der Entscheid des Pförtners;
    was er immer warten lässt (e.warten: löschen, installieren, Terminal, Programme starten, fremde Adressen) und was hinausgeht, ist nie dabei."""
    from .pfoertner import CHAT_PROGRAMME, FRAGEN, HUELLEN, INSTALLIERT, MAIL, TERMINALS
    from .verlangt import an_menschen, nur_dieses_wort
    p = lage.prozess.lower()
    if e.art != FRAGEN or e.warten or e.sendet == "ja" or not lage.lesbar or lage.passwort or p in TERMINALS or p in CHAT_PROGRAMME or p in MAIL or p in HUELLEN or INSTALLIERT.search(p):
        return False
    if aktion not in ("left_click", "klick_element") or tasten or _HEIKEL.search(f"{lage.titel} {lage.element} {lage.sichtbar}"):
        return False
    if e.sendet == "vielleicht":  # ein Klick, den Windows nicht benennt, nachdem Morph dort geschrieben hat: nur, wo sicher keine Nachricht an jemanden steht
        return bool(stuecke) and not (an_menschen(lage, stuecke, regeln) or _LEUTE.search(lage.titel)) and \
            not any(x.fremd or len(x.text) > ZEICHEN_MAX or len(x.text.split()) > KURZ_MAX or _SATZ.search(_ZEITPUNKT.sub(" ", x.text)) for x in stuecke)
    if e.wort == "ok":
        return p not in regeln.browser and bool(_STELLT_EIN.search(lage.titel)) and not _NETZ.search(lage.titel) and nur_dieses_wort(lage, e.wort)
    return e.wort in _LOGIN | {"commit"} and nur_dieses_wort(lage, e.wort)


def harmloser_entwurf(text: str) -> bool:
    """Braucht es Claudes eigene Karte (`freigabe`) nach "Mach selber" nicht? Nur für die paar Handgriffe, die sicher nichts hinausschicken und nichts binden. Er zeigt sie gerade dort, wo
    Windows den Knopf nicht nennt und der Pförtner darum nichts sieht: Was hier durchginge, liefe ohne jede Karte."""
    from .pfoertner import EINRICHTEN, HINAUS, LOESCHEN, hat_wort
    return bool(_HARMLOS.search(text)) and len(text) <= 200 and not _BINDET.search(text) and not _HEIKEL.search(text) and not hat_wort(text, HINAUS | LOESCHEN | EINRICHTEN)
