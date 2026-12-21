"""Versteht, was ohne Modell geht: Weckwort, Stopp, Freigabe und einfache feste Befehle. Alles andere geht an Claude."""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

ABSCHICKEN = {"abschicken", "schick ab", "schick das ab", "schicks ab", "schick es ab", "ja abschicken",
              "ja perfekt schick das ab", "perfekt schick das ab", "ja schick das ab", "ja schick ab"}
VERWERFEN = {"verwerfen", "nein", "abbrechen", "verwirf das", "nicht abschicken", "nein verwerfen"}
STOPP = {"stopp", "stop", "halt", "halt an", "anhalten", "stopp stopp", "stop stop", "hör auf", "aufhören"}
WEITER = {"weiter", "mach weiter", "weitermachen"}
SCHLAF = {"schlaf", "geh schlafen", "schlafen", "ruh dich aus", "versteck dich", "hör nicht mehr zu"}
WISCHEN = {"wisch weg", "wisch das weg", "alles wegwischen", "zeichnung weg", "zeichnungen weg", "tafel wischen", "mach das weg"}
ZETTEL_AUS = {"zettel weg", "merkzettel weg", "notiz weg", "notizen weg", "zettel ausblenden", "merkzettel ausblenden", "blende den merkzettel aus", "versteck den merkzettel",
              "versteck die zettel", "hide notes", "hide the notes", "hide my notes", "hide the note", "hide my list", "notes off"}
ZETTEL_AN = {"zettel zeigen", "merkzettel zeigen", "zeig den merkzettel", "zeig mir den merkzettel", "zeig meinen merkzettel", "zeig die zettel", "zeig meine zettel", "zettel einblenden",
             "merkzettel einblenden", "wo ist mein merkzettel", "show notes", "show the notes", "show my notes", "show the note", "show my list", "notes on"}
# "Langer Auftrag: ..." bleibt dran, bis alles getan ist (dauer.py). Auf dem rohen Text, damit Adressen heil bleiben. "Bleib dran"
# und "Keep at it" nur mit Satzzeichen danach, sonst ist es eine Bemerkung; "Dauerauftrag" ist etwas bei der Bank
DAUER = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:(?:langer|langen|lange|long)\s+(?:auftrag|task|job)\b\s*(?P<t1>[:,.!;]*)"
                   r"|(?:bleib|bleiben\s+sie)\s+dran\s*(?P<t2>[:,.!;]+)|keep\s+(?:at\s+it|going\s+until\s+it\s+is\s+done)\s*(?P<t3>[:,.!;]+))\s*(?P<auftrag>.*)$", re.I | re.S)
DAUER_WEITER = re.compile(r"^(?:(?:mach|mache)\s+)?(?:mit\s+)?(?:den|dem|der)?\s*(?:langen|langer|lange)\s+auftrag\s+(?:weiter|fortsetzen|weitermachen)$"
                          r"|^(?:mach\s+)?weiter\s+(?:mit\s+dem|am)\s+langen\s+auftrag$|^(?:continue|resume)\s+(?:with\s+)?(?:the\s+|my\s+)?long\s+(?:task|job)$|^long\s+(?:task|job)\s+(?:continue|resume)$")
DAUER_ENDE = {"abbrechen", "beenden", "aus", "ende", "anhalten", "cancel", "quit", "end", "pause"}
DAUER_FORT = {"weiter", "mach weiter", "weitermachen", "fortsetzen", "continue", "resume", "go on"}
KEIN_DAUER = re.compile(r"^(?:ist|war|von|vom|is|was|of|from)\b", re.I)
VORLESEN = {"lies vor", "lies das vor", "lies mir das vor", "vorlesen", "les vor", "les das vor"}
VORLESEN_MUSTER = re.compile(r"^(?:kannst du |bitte |jetzt |mal )*(?:(?:lies|les|lese|lis|liest)(?: \w+){0,3} vor|(?:\w+ ){0,2}vor ?lesen)(?: bitte)?$")
KOSTEN = re.compile(r"^(?:und )?(?:was|wie ?viel) ha(?:t|ben) (?:das|es|der auftrag|die aufträge|du|ich)(?: \w+){0,3} gekostet$"
                    r"|^(?:die )?kosten$|^was kostet (?:das|es) (?:mich|bisher|heute|bis jetzt)$|^wie teuer war (?:das|es)$")
WEG = re.compile(r"^(?:schalte?|wechsle?|wechsel|stell|geh|gehe)\s+(?:bitte\s+)?(?:auf|zum|zur|zu|in)\s+(?:das\s+|die\s+|den\s+)?(abo|obo|abonnement|api|schlüssel|lokal|ollama)\b")
# Fable (experimentell, nur für den Nutzer selbst): Die Erkennung schreibt auch "Fabel"; das gilt nur am Satzende
FABEL = re.compile(r"\b(?:fabel|fabl|feibel|faible)$")
MODELL = re.compile(r"^(?:nimm|benutze|verwende|wechsle|wechsel|schalte|schalt|geh|gehe|stell|stelle)\s+(?:auf\s+|zu\s+|zum\s+)?"
                    r"(?:das\s+|den\s+)?(opus|sonnet|haiku|fable)\b|^(?:auf\s+)?(opus|sonnet|haiku|fable)(?:\s+(?:wechseln|umschalten|nehmen|benutzen))?$")
UMSTELLEN = re.compile(r"\b(?:switch\w*|wechs\w*|umstell\w*|umschalt\w*|schalt\w*|nimm|nehm\w*|benutz\w*|verwend\w*|stell\w*|geh\w*|zurück)\b")
FUELLWOERTER = re.compile(r"\b(?:bitte|mal|doch|jetzt|gerne|gern|kurz|eben|einfach|halt|nochmal)\b")
SCHNELL = re.compile(r"^(?:schneller modus|schnellmodus|schnell)\s+(an|aus|ein)$")
# "Denk gründlich" / "Denk schnell": nur der ganze Satz, sonst ist es ein Auftrag ("Denk gründlich nach und mal mir ...")
DENKEN = re.compile(r"^(?:ab\s+|und\s+|wieder\s+)*(?:denk|denke|denkt|denken|überleg|überlege|überlegen)\s+(?:wieder\s+|ab\s+|sofort\s+)*"
                    r"(gründlich\w*|genauer|länger|sorgfältig\w*|tiefer|schnell\w*|weniger)(?:\s+nach)?$"
                    r"|^(?:ab\s+|wieder\s+)*(gründlich\w*|genauer|länger|sorgfältig\w*|schnell\w*)\s+(?:nach)?denken$")
WECK_VARIANTEN = {"morph", "morf", "moaf", "mortf"}  # vermutete Hörfehler des Weckworts (nicht gemessen); ähnliche Wörter erkennt ohne_weckwort ohnehin
SCHLIESSEN = re.compile(r"^(?:schliess|schliesse|schließ|schließe|beende|mach)\s+(?:bitte\s+|mal\s+)*(?:den\s+|die\s+|das\s+)?(.+?)(?:\s+zu)?(?:\s+bitte)?$")
OEFFNEN = re.compile(r"^(?:öffne|öffnen|starte|starten|mach|open)\s+(?:mir\s+|mal\s+|bitte\s+)*(?:den\s+|die\s+|das\s+)?(.+?)(?:\s+auf)?(?:\s+bitte)?$")
# "Schwarm: <auftrag>" oder "Schick deine Helfer los: <auftrag>". Auf dem rohen Text, damit Adressen und Wörter wie
# "halt" im Auftrag bleiben; der Doppelpunkt darf fehlen (Spracherkennung).
SCHWARM = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:schwarm|(?:schick|schicke|schickt|schicken\s+sie)\s+"
                     r"(?:deine|die|ihre|alle|mal\s+die|mal\s+deine)\s+helfer\s+los)\b\s*(?P<trenner>[:,.!;]+|und\b)?\s*(?P<auftrag>.*)$", re.I | re.S)
# Ohne Satzzeichen danach ist "Schwarm von Vögeln ..." gemeint, kein Auftrag an die Helfer
KEIN_SCHWARM = re.compile(r"^(?:von|vom|aus|der|die|das|den|dem|im|in|mit|bei|über|ueber|ist|sind|war)\b", re.I)
SCHWARM_ZU = {"schwarm zu", "schwarm schliessen", "schwarm schließen", "helfer schliessen", "helfer schließen", "helfer zu",
              "schliess die helfer", "schliesse die helfer", "schließ die helfer", "schließe die helfer", "mach die helfer zu",
              "helferfenster zu", "helferfenster schliessen", "helferfenster schließen", "schliess die helferfenster",
              "schliesse die helferfenster", "mach die helferfenster zu", "schwarm beenden", "schwarm aus", "schwarm weg"}
# "Schwarm übers Abo", "Schwarm über die API", "Schwarm mit Gemini", "Schwarm mit Antigravity": nur der ganze Satz, vor SCHWARM
SCHWARM_WEG = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:schwarm|schwärme|helfer|der\s+schwarm|die\s+helfer)\s+(?:ab\s+jetzt\s+)?"
                         r"(?:über|ueber|übers|uebers|mit|auf|per)\s+(?:das\s+|die\s+|dem\s+|der\s+)?"
                         r"(abo|abonnement|obo|api|guthaben|gemini|antigravity|anti\s+gravity|agy)(?:\s+laufen|\s+lassen|\s+schalten)?$")
SCHWARM_ZU_WORT = {"zu", "schliessen", "schließen", "beenden", "aus", "weg", "zumachen"}  # "Schwarm, zu" ist kein Auftrag
# "Schwarm mit Haiku" / "Helfer auf Opus" / "Nimm Sonnet für den Schwarm": womit die Helfer denken,
# gemerkt in [schwarm] modell. Nur ganze Sätze, vor SCHWARM und MODELL ("Nimm Haiku für den Schwarm" stellt nie das Hauptmodell um).
_HELFER = r"(?:der\s+|die\s+|den\s+)?(?:schwarm|schwärme|helfer)"
SCHWARM_MODELL = re.compile(
    r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?" + _HELFER + r"\s+(?:ab\s+jetzt\s+|bitte\s+|jetzt\s+)*(?:mit|auf|per|über|ueber)\s+"
    r"(?:dem\s+|den\s+)?(haiku|sonnet|opus)(?:\s+(?:laufen|lassen|schalten|denken|arbeiten|umstellen|umschalten))*$"
    r"|^(?:nimm|nehmen\s+sie|benutze|verwende|stell|stelle|schalte?)\s+(?:bitte\s+)?(?:auf\s+)?(haiku|sonnet|opus)\s+(?:für|fuer)\s+"
    + _HELFER + r"$|^(?:stell|stelle|schalte?)\s+(?:bitte\s+)?" + _HELFER + r"\s+(?:auf|zu)\s+(haiku|sonnet|opus)(?:\s+um)?$")
# "Zahlwörter-Sperre an" / "Zahlwörter-Sperre aus": Fenster mit allgemeinen Zahlwörtern im Titel
# (Payment, Checkout, Bezahlen ...) sperren oder nicht; gemerkt in [pfoertner] zahlwoerter. Banken, Zahlungsdienste und Felder
# für Karten, Konten und Passwörter bleiben immer gesperrt. Nur ganze Sätze; Hörfehler "Zahlwort", "Zahl Wörter".
_ZW = r"(?:die\s+)?zahl\s?w(?:ö|oe|o)rt(?:er|e)?\s?sperre"
ZAHLWOERTER_AN = re.compile(r"^" + _ZW + r"\s+(?:an|ein|einschalten|anschalten)$|^(?:schalte?|mach)\s+" + _ZW + r"\s+(?:an|ein)$|"
                            r"^zahl\s?w(?:ö|oe|o)rter\s+(?:wieder\s+)?sperren$")
ZAHLWOERTER_AUS = re.compile(r"^" + _ZW + r"\s+(?:aus|ausschalten|weg)$|^(?:schalte?|mach)\s+" + _ZW + r"\s+aus$|"
                             r"^zahl\s?w(?:ö|oe|o)rter\s+(?:freigeben|frei|nicht\s+(?:mehr\s+)?sperren)$")
# Zuhören ohne Weckwort: "Hör immer zu" / "Nur noch auf Morph". Nur ganze, kurze Sätze.
OHR_IMMER = re.compile(r"^(?:ab\s+)*(?:hör|höre|hoer|hören\s+sie)\s+(?:ab\s+)?(?:mir\s+)?(?:immer|dauernd|ständig|die\s+ganze\s+zeit|"
                       r"ohne\s+(?:morph|weckwort|das\s+weckwort))\s+zu$|^(?:immer|dauernd|ständig)\s+zuhören(?:\s+an)?$|"
                       r"^dauerzuhören\s+(?:an|ein)$|^(?:zuhören\s+)?ohne\s+(?:morph|weckwort)(?:\s+zuhören)?$")
OHR_WECKWORT = re.compile(r"^(?:(?:hör|höre|hoer|hören\s+sie)\s+)?(?:ab\s+)?nur\s+(?:noch\s+)?(?:auf|mit)\s+(?:morph|das\s+weckwort|weckwort)"
                        r"(?:\s+hören)?$|^dauerzuhören\s+aus$|^(?:hör|höre)\s+nicht\s+mehr\s+(?:immer|dauernd|ständig)\s+zu$|"
                        r"^nicht\s+mehr\s+(?:immer|dauernd|ständig)\s+zuhören$|^(?:wieder\s+)?mit\s+weckwort$")
# Das zweite Konto ("Nimm das zweite Konto", "Zweitkonto"); der Wert für [gehirn] konto ist konfig.ZWEITKONTO
KONTO_VORSILBE = r"privat|zweit"  # "Privatkonto", "Zweitkonto" als ein Wort
ZWEIT_WORT = r"zweit\w*|second"
# "Dirigent beenden" / "Beende dich" beendet den Dirigenten (die App bleibt in der Taskleiste), "Alles beenden" auch die App
#. Nur ganze Sätze, nie für Claude: Das Modell kann den Dirigenten nicht selbst ausschalten.
_WECK_VORN = r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|dirigent)\s+)?"
# "Stoppuhr an" / "Stoppuhr aus": links am Bildschirmrand die Zeit vom Satzende bis
# zur ersten Aktion. Nur ganze Sätze. Hörfehler "Stopuhr", "Stop-Uhr", "Stoppuhren".
_UHR = r"(?:die\s+)?stop{1,2}\s?uhr(?:en)?"
STOPPUHR_AN = re.compile(r"^" + _UHR + r"\s+(?:an|ein|einschalten|anschalten|starten|zeigen|anzeigen)$|"
                         r"^(?:starte|start|zeig|zeige|zeigen\s+sie|mach|schalte?)\s+(?:mir\s+)?" + _UHR + r"(?:\s+(?:an|ein))?$")
STOPPUHR_AUS = re.compile(r"^" + _UHR + r"\s+(?:aus|ausschalten|weg|beenden|verstecken|zu)$|"
                          r"^(?:versteck|verstecke|schliess|schliesse|schließ|schließe|beende|mach|schalte?)\s+" + _UHR + r"(?:\s+(?:weg|zu|aus))?$")
# "Videomodus an" / "Videomodus aus": Die Figur ist dann in Bildschirmaufnahmen (OBS) zu sehen,
# nie auf Claudes Bildern (dirigent/videomodus.py). Nur ganze Sätze; "Video-Modus", "Filmmodus", "Aufnahmemodus" gelten auch.
_VIDEO = r"(?:den\s+)?(?:video|film|aufnahme)\s?modus"
VIDEOMODUS_AN = re.compile(r"^" + _VIDEO + r"\s+(?:an|ein|einschalten|anschalten|starten)$|"
                           r"^(?:starte|start|mach|schalte?)\s+(?:mir\s+)?" + _VIDEO + r"(?:\s+(?:an|ein))?$")
VIDEOMODUS_AUS = re.compile(r"^" + _VIDEO + r"\s+(?:aus|ausschalten|beenden|weg)$|"
                            r"^(?:beende|mach|schalte?)\s+" + _VIDEO + r"\s+(?:aus|weg)$|^beende\s+" + _VIDEO + r"$")
# Hörfehler und Sprachmix (Probelauf 21.12. 15:20: "Stoppuch an", "Stopp Buch aus" und "Video Modus on" gingen an Claude,
# der dann die Uhr-App von Windows bediente): ganze kurze Sätze "<Stoppuhr|Videomodus> <an|aus>", Deutsch und Englisch gemischt,
# auch mit Weckwort davor. Ohne "uhr/watch/buch ..." bzw. "modus/mode" ist es nie dieser Befehl ("Video an", "Stopp aus").
_UHR_TOL = r"stop{1,2}\s?(?:uhr|uhren|ur|uh|uch|buch|watch|watches|wach|watsch|wotch)"
_VIDEO_TOL = r"(?:video|vidio|wideo|film|aufnahme|recording)\s?(?:modus|mode|modi|mod|mood|motus|modos|modul|moden)"
TOLERANT = re.compile(r"^(?:(?:hey|he|ok|okay|hallo)\s+)?(?:(?:morph|morph|dirigent)\s+)?(?:bitte\s+|please\s+)?"
                      r"(?:(?:schalte?|mach|turn|switch)\s+)?(?:die\s+|den\s+|the\s+)?(?:(?P<uhr>" + _UHR_TOL + r")|(?P<video>"
                      + _VIDEO_TOL + r"))\s+(?:(?P<an>an|ein|on|einschalten|anschalten|start|starten)|"
                      r"(?P<aus>aus|off|ausschalten|beenden|stop|weg))(?:\s+bitte|\s+please)?$")
NIE_STOPP_DANACH = {"buch", "uch", "ur", "wach", "watsch", "wotch"}  # "Stopp Buch aus" ist die Stoppuhr, kein Notstopp


def tolerant(t: str, text: str = "") -> Befehl | None:
    """Stoppuhr und Videomodus mit Hörfehlern und Sprachmix (t: norm(text)); None, wenn es nicht so ein Satz ist."""
    m = TOLERANT.match(t)
    if not m:
        return None
    return Befehl("stoppuhr" if m["uhr"] else "videomodus", text or t, ("an" if m["an"] else "aus",))


# "Arbeite auf dem linken Bildschirm" / "Work on the left screen": [augen] bildschirm. Nur ganze
# Sätze. "Arbeite auf jedem Bildschirm" / "Folge der Maus" stellt zurück auf den Bildschirm unter der Maus (Vorgabe).
_ARBEITE = r"^(?:arbeite|arbeit|arbeiten\s+sie|bleib|bleibe|bleiben\s+sie)\s+(?:ab\s+jetzt\s+|bitte\s+|nur\s+(?:noch\s+)?|jetzt\s+|immer\s+)*"
ARBEITSSCHIRM = re.compile(_ARBEITE + r"(?:auf|am)\s+(?:dem\s+)?(?P<wo>linken|rechten|haupt)\s?(?:bildschirm|monitor)(?:\s+bitte)?$|"
                           + _ARBEITE + r"(?:auf|an)\s+(?P<alle>allen|jedem)\s+(?:bildschirmen|bildschirm|monitoren|monitor)$|"
                           r"^(?P<maus>folge|folg)\s+(?:wieder\s+)?der\s+maus$")
ARBEITSSCHIRM_EN = re.compile(r"^(?:work|stay)\s+(?:only\s+|from\s+now\s+on\s+)*(?:on|at)\s+(?:the\s+)?(?P<wo>left|right|main|primary)\s+"
                              r"(?:screen|monitor|display)(?:\s+(?:from\s+now\s+on|now|please))?$|"
                              r"^work\s+on\s+(?P<alle>all|every|any)\s+(?:screens?|monitors?|displays?)$|^(?P<maus>follow)\s+the\s+mouse(?:\s+again)?$")
SCHIRM_WAHL = {"linken": "links", "rechten": "rechts", "haupt": "haupt", "left": "links", "right": "rechts", "main": "haupt",
               "primary": "haupt"}


def arbeitsschirm(t: str, text: str = "") -> Befehl | None:
    """Fester Befehl Arbeitsbildschirm (t: norm(text)): teile ("links"), ("rechts"), ("haupt") oder ("maus")."""
    m = ARBEITSSCHIRM.match(t) or ARBEITSSCHIRM_EN.match(t)
    if not m:
        return None
    return Befehl("arbeitsschirm", text or t, (SCHIRM_WAHL[m["wo"]] if m["wo"] else "maus",))


BEENDEN_DIRIGENT = re.compile(_WECK_VORN + r"(?:beende\s+dich(?:\s+selbst)?|beenden\s+sie\s+sich|dirigent\s+beenden|"
                              r"beende\s+(?:den\s+)?dirigenten?|dirigent\s+beende\s+dich|schalte?\s+dich\s+(?:selbst\s+)?aus)$")
BEENDEN_ALLES = re.compile(_WECK_VORN + r"(?:alles\s+beenden|beende\s+alles|alles\s+ausschalten|schalte?\s+alles\s+aus)$")


def beenden(text: str) -> str | None:
    """'alles', 'dirigent' oder None. Auf dem ganzen Satz, auch mit "Morph" oder "Dirigent" davor."""
    t = norm(text)
    if BEENDEN_ALLES.match(t) or BEENDEN_ALLES_EN.match(t):
        return "alles"
    if BEENDEN_DIRIGENT.match(t) or BEENDEN_DIRIGENT_EN.match(t):
        return "dirigent"
    return None


# Was Whisper aus Stille oder Rauschen erfindet: im Modus "immer" nie ein Auftrag
HALLUZINATION = re.compile(r"untertitel (?:im auftrag|der amara|von |by )|amara\.org|^(?:copyright|©)|vielen dank f(?:ü|ue)rs zuschauen|"
                           r"danke f(?:ü|ue)rs zuschauen|^bis zum nächsten mal|(?:den |meinen |unseren )kanal\w* (?:zu )?abonnier|"
                           r"thank you for watching|^(?:vielen )?dank(?:e)?(?: schön)?$|^tschüss$", re.I)


# Englisch: Whisper erfindet bei Stille gern "Thank you." oder "You"
HALLUZINATION_EN = re.compile(r"^(?:thank you|thank you so much|thanks|you|bye|bye bye)$|thanks for watching|subtitles by|"
                              r"please subscribe|like and subscribe|transcribed by|see you (?:next time|in the next video)", re.I)


def halluzination(text: str) -> bool:
    return bool(HALLUZINATION.search(norm(text)) or HALLUZINATION.search(text.strip().lower()) or HALLUZINATION_EN.search(norm(text)))


# "Ordne die Chrome-Fenster nebeneinander", "Kachle alle Fenster auf dem linken Bildschirm", "Ordne die Helfer an"
ORDNEN_VERB = re.compile(r"^(?:ordne|ordnen|kachle|kachel|kacheln|verteil|verteile|leg|lege|stell|stelle)\b\s*")
ORDNEN_SCHIRM = re.compile(r"\s*\b(?:auf|am)\s+(?:dem\s+|den\s+)?(linken|rechten|ersten|zweiten|diesen|diesem|anderen|hauptbildschirm|"
                           r"haupt)\s*(?:bildschirm|monitor)?\b")
ORDNEN_ART = (("nebeneinander", "nebeneinander"), ("untereinander", "untereinander"), ("übereinander", "untereinander"),
              ("drittel", "drittel"), ("drei spalten", "drittel"), ("raster", "raster"), ("gekachelt", "raster"))
HELFER_WOERTER = {"helfer", "helferfenster", "schwarm", "schwarmfenster", "helfer fenster", "schwarm fenster"}


def ordnen(t: str, kennt_ziel) -> Befehl | None:
    """Fester Befehl "ordnen": teile = (Anordnung, Bildschirmwort, Namen...). Keine Namen: alle Fenster; ("helfer",): die
    Fenster des Schwarms. Nur, wenn von Fenstern oder einer Anordnung die Rede ist (sonst: "Leg eine Datei an")."""
    m = ORDNEN_VERB.match(t)
    if not m:
        return None
    rest = t[m.end():]
    schirm = ""
    if (ms := ORDNEN_SCHIRM.search(rest)):
        schirm, rest = ms[1], (rest[:ms.start()] + " " + rest[ms.end():])
    art = next((a for wort, a in ORDNEN_ART if wort in rest), "")
    for wort, _ in ORDNEN_ART:
        rest = rest.replace(wort, " ")
    rest = re.sub(r"\b(?:im|in|als|einem|an|auf|bitte|mir|mal)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    worte = rest.split()
    if not (art or schirm or any(w.endswith(("fenster", "helfer")) or w in ("schwarm", "browser") for w in worte)):
        return None
    if not art and not m[0].startswith(("ordne", "ordnen", "kachel", "kachle", "verteil")):
        return None  # "leg" und "stell" nur mit einer Anordnung
    rest = re.sub(r"^(?:die|alle|meine|den|das)\s+", "", rest)
    rest = re.sub(r"\s*(?:fenster|browserfenster|browser)$", "", rest).strip()
    if rest in HELFER_WOERTER or rest.removesuffix("fenster").strip() in HELFER_WOERTER:
        return Befehl("ordnen", t, (art or "raster", schirm, "helfer"))
    if rest in ("", "alle", "die", "alles", "offenen", "die offenen", "alle offenen"):
        return Befehl("ordnen", t, (art or "raster", schirm))
    namen = [n.strip() for n in re.split(r"\s*(?:,|\bund\b)\s*", rest) if n.strip()]
    namen = [re.sub(r"^(?:die|den|das)\s+", "", n).removesuffix(" fenster").strip() for n in namen]
    if not namen or len(namen) > 6 or not all(kennt_ziel(n) for n in namen):
        return None
    return Befehl("ordnen", t, (art or "raster", schirm, *namen))


LINKS_RECHTS = re.compile(r"^(.+?)\s+(?:nach\s+)?links\s+(?:und\s+)?(.+?)\s+(?:nach\s+)?rechts$")


@dataclass(frozen=True)
class Befehl:
    art: str  # stopp, beenden (teile: "dirigent" oder "alles"), weiter, schlaf, wischen, vorlesen, kosten, weg, modell, schnell, denken, schliessen, oeffnen, anordnen,
    #           ohr (teile: "immer" oder "morph"), ordnen (teile: Anordnung, Bildschirm, Namen...), schwarm (teile: Auftrag im
    #           Wortlaut), schwarm_zu, schwarm_weg (teile: api, abo, gemini oder agy), schwarm_modell (teile: haiku, sonnet
    #           oder opus), zahlwoerter (teile: "an" oder "aus"),
    #           stoppuhr (teile: "an" oder "aus"), videomodus (teile: "an" oder "aus"), sprache (teile: "de" oder "en"),
    #           arbeitsschirm (teile: "links", "rechts", "haupt" oder "maus"), frei, leer
    text: str = ""
    teile: tuple[str, ...] = field(default=())


def norm(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def stopp_am_anfang(text: str) -> bool:
    """Für das Mitgeschriebene (Notstopp vor dem Satzende): nur "Stopp" oder ein Satz, der mit "Stopp" beginnt. "Halt" und
    "Hör auf" nur als ganzer Satz ("Halt das Fenster fest", "Hör auf Morph" sind keine Stopps)."""
    t = norm(text)
    w = t.split()
    nie = ("uhr", "watch", "stopwatch", "video", "film", "recording")  # nie "Stop-Uhr", "Stop watch", "Stop the video mode"
    if TOLERANT.match(t) or (len(w) > 1 and w[1] in NIE_STOPP_DANACH):  # "Stopp Buch aus", auch als Teilstück "Stopp Buch"
        return False
    return bool(t) and (t in STOPP or (w[0] in ("stopp", "stop") and not any(x.startswith(nie) for x in w[1:4])))


def ohne_weckwort(text: str, weckwoerter) -> str | None:
    """Der Rest nach dem Weckwort oder None. Duldet Hörfehler ('Javis', 'Jarvice') und 'hey' davor."""
    teile = text.strip().split()
    for i in range(min(2, len(teile))):
        wort = norm(teile[i])
        if i == 1 and norm(teile[0]) not in ("hey", "hej", "he", "ok", "okay", "hallo", "hei", "so", "hi", "hello"):
            break
        if ("morph" in weckwoerter and wort in WECK_VARIANTEN) or \
                any(difflib.SequenceMatcher(None, wort, w).ratio() >= 0.8 for w in weckwoerter):
            return " ".join(teile[i + 1:]).lstrip(" ,.:;!?")
    return None


def freigabe_wort(text: str) -> str:
    """'ja', 'nein' oder ''. Nur ganze, kurze Sätze aus der Liste zählen, nie ein Wort mitten im Diktat.
    Kleine Hörfehler ("ab schicken", "abschicke") werden geduldet; ein "nicht" oder "nein" verwirft immer."""
    t = norm(text)
    if t in ABSCHICKEN:
        return "ja"
    if t in VERWERFEN or (len(t) <= 30 and (re.search(r"\b(nicht|nein|nö|stopp|abbrechen|verwerf)", t)
                                            or re.search(r"\b(?:no|not|don t|dont|cancel|discard|abort|stop)\b", t))):
        return "nein"
    if len(t) <= 30:
        if difflib.get_close_matches(t, list(VERWERFEN_UNSCHARF), n=1, cutoff=0.8):
            return "nein"
        if difflib.get_close_matches(t.replace(" ", ""), [a.replace(" ", "") for a in ABSCHICKEN_UNSCHARF], n=1, cutoff=0.8):
            return "ja"
    return ""


EINSTELLUNGEN = ("modell", "konto", "weg", "denken", "schnell")  # dürfen mit "und" verbunden kommen

# -- Englisch: dieselben festen Befehle auf Englisch. Sie gelten immer, auch mit [ohr] sprache
# = "de": Wer Englisch spricht, kann "stop" sagen. Nur ganze Sätze, wie die deutschen; alles andere geht an Claude.
STOPP |= {"stop it", "stop now", "stop that", "please stop", "stop please", "cancel", "cancel that", "abort"}
WEITER |= {"continue", "go on", "carry on", "keep going", "resume", "wake up", "i m back", "listen again", "you can listen again"}
SCHLAF |= {"sleep", "go to sleep", "stop listening", "take a break", "hide", "go hide", "rest"}
WISCHEN |= {"wipe", "wipe it", "wipe that", "wipe it away", "wipe that away", "wipe everything", "wipe the board", "clear",
            "clear it", "clear that", "clear all", "clear the drawings", "clear drawings", "erase that", "erase the drawings",
            "remove the drawings"}
VORLESEN |= {"read aloud", "read out loud", "read it aloud", "read this aloud", "read that aloud", "read it out", "read this out"}
# Hörfehler duldet freigabe_wort nur bei den deutschen Wörtern: Englische sind kurz, "end", "resend" oder "summit" lägen
# sonst nahe genug an "send" und "submit", um abzuschicken
ABSCHICKEN_UNSCHARF, VERWERFEN_UNSCHARF = frozenset(ABSCHICKEN), frozenset(VERWERFEN)
ABSCHICKEN |= {"send", "send it", "send that", "send it off", "submit", "submit it", "yes send", "yes send it", "yes submit",
               "go ahead", "confirm", "yes confirm", "yes go ahead", "ok send it", "okay send it"}
VERWERFEN |= {"discard", "discard it", "discard that", "no", "cancel", "don t send", "do not send", "dont send", "no discard",
              "no cancel", "throw it away", "abort"}
SCHWARM_ZU |= {"close the helpers", "close helpers", "close the helper windows", "close helper windows", "close the swarm",
               "close swarm", "swarm off", "end the swarm", "helpers away", "swarm close", "close all helpers", "close all the helpers"}
SCHWARM_ZU_WORT |= {"close", "off", "end", "away", "done"}
VORLESEN_EN = re.compile(r"^(?:can you |could you |please |now )*(?:read (?:\w+ ){0,3}(?:aloud|out loud|out)(?: (?:to|for) me)?|"
                         r"read (?:this|that|it) (?:to|for) me)(?: please)?$")
KOSTEN_EN = re.compile(r"^(?:and )?(?:what|how much) (?:did|does|has) (?:that|this|it|the task|the last task|everything)(?: \w+){0,3} "
                       r"cost(?: me)?(?: so far| today)?$|^(?:the )?costs?$|^how expensive was (?:that|it|this)$|"
                       r"^how much (?:have i|did i) spen[dt](?: today| so far)?$|^what are the costs$")
_EN_VERB = r"(?:switch|change|go|move|turn)\s+(?:back\s+)?(?:over\s+)?(?:to|on)"
MODELL_EN = re.compile(r"^(?:use|take|pick|select|" + _EN_VERB + r"|(?:switch|change|set)\s+(?:the\s+)?model\s+to)\s+(?:the\s+)?"
                       r"(opus|sonnet|haiku|fable)(?:\s+model)?(?:\s+(?:from\s+now\s+on|now))?$")
# "Claude Code" fehlt absichtlich: "Switch to Claude Code" meint oft das Fenster
WEG_EN = re.compile(r"^(?:" + _EN_VERB + r"|use)\s+(?:the\s+|my\s+|your\s+)?(subscription|api\s+key|api|local\s+model|local|ollama)"
                    r"(?:\s+(?:from\s+now\s+on|now))?$|^(?:go|run|work)\s+(local)(?:ly)?$")
KONTO_EN = re.compile(r"^(?:(?:" + _EN_VERB + r"|use|take|back\s+to)\s+)?(?:the\s+|my\s+|your\s+)?(\w+)\s+account(?:\s+now)?$")
PRIVAT_EN = {"private", "personal", "my", "own", "main", "first", "primary", "default", "normal"}
DENKEN_EN = re.compile(r"^think\s+(harder|more|longer|deeper|more\s+carefully|carefully|thoroughly|faster|quicker|less|quickly|fast)$|"
                       r"^be\s+(?:more\s+)?(thorough|quick|quicker|faster)$")
SCHNELL_EN = re.compile(r"^fast\s+mode\s+(on|off)$|^(?:turn|switch)\s+(on|off)\s+(?:the\s+)?fast\s+mode$|"
                        r"^(?:turn|switch)\s+(?:the\s+)?fast\s+mode\s+(on|off)$|^(enable|disable)\s+(?:the\s+)?fast\s+mode$")
# "always listen" / "only listen for Morph": Weckwörter, "wake word" und "morph" heissen vor dem Prüfen "weckwort"
OHR_IMMER_EN = re.compile(r"^(?:always\s+listen|listen\s+always|listen\s+all\s+the\s+time|always\s+listening(?:\s+on)?|"
                          r"listen\s+to\s+everything|listen\s+without\s+(?:the\s+)?weckwort|no\s+(?:more\s+)?weckwort)$")
OHR_WECK_EN = re.compile(r"^only\s+(?:listen\s+)?(?:to|for|on|with)\s+(?:the\s+)?weckwort(?:\s+again)?$|"
                         r"^listen\s+only\s+(?:to|for)\s+(?:the\s+)?weckwort$|^(?:back\s+to|use)\s+(?:the\s+)?weckwort(?:\s+again)?$|"
                         r"^weckwort\s+only$|^always\s+listening\s+off$")
_UHR_EN = r"(?:the\s+)?stop\s?watch(?:es)?"
STOPPUHR_AN_EN = re.compile(r"^" + _UHR_EN + r"\s+(?:on|start|show)$|^(?:start|show|open|turn\s+on|switch\s+on)\s+" + _UHR_EN
                            + r"(?:\s+on)?$|^(?:turn|switch)\s+" + _UHR_EN + r"\s+on$")
STOPPUHR_AUS_EN = re.compile(r"^" + _UHR_EN + r"\s+(?:off|hide|away|stop|close)$|^(?:stop|hide|close|remove|turn\s+off|switch\s+off)\s+"
                             + _UHR_EN + r"(?:\s+off)?$|^(?:turn|switch)\s+" + _UHR_EN + r"\s+off$")
_VIDEO_EN = r"(?:the\s+)?(?:video|recording|film)\s?mode"
VIDEOMODUS_AN_EN = re.compile(r"^" + _VIDEO_EN + r"\s+(?:on|start)$|^(?:start|enable|enter|turn\s+on|switch\s+on)\s+" + _VIDEO_EN
                              + r"(?:\s+on)?$|^(?:turn|switch)\s+" + _VIDEO_EN + r"\s+on$")
VIDEOMODUS_AUS_EN = re.compile(r"^" + _VIDEO_EN + r"\s+(?:off|stop|end)$|^(?:stop|end|exit|leave|disable|turn\s+off|switch\s+off)\s+"
                               + _VIDEO_EN + r"(?:\s+off)?$|^(?:turn|switch)\s+" + _VIDEO_EN + r"\s+off$")
BEENDEN_DIRIGENT_EN = re.compile(_WECK_VORN + r"(?:quit|exit|shut\s+down|shut\s+yourself\s+down|turn\s+yourself\s+off|"
                                 r"switch\s+yourself\s+off|quit\s+yourself|close\s+yourself|(?:quit|exit|close)\s+(?:the\s+)?"
                                 r"(?:dirigent|morph))$")
BEENDEN_ALLES_EN = re.compile(_WECK_VORN + r"(?:(?:quit|exit|close|shut\s+down|turn\s+off|switch\s+off)\s+everything|"
                              r"(?:quit|exit)\s+all|shut\s+everything\s+down|turn\s+everything\s+off|switch\s+everything\s+off)$")
# "Swarm: <task>" oder "Send your helpers: <task>", wie SCHWARM auf dem rohen Text; "swarm of bees ..." ist kein Auftrag
SCHWARM_EN = re.compile(r"^\s*(?:(?:hey\s+)?(?:morph|dirigent)\s*[,:.!]?\s+)?(?:swarm|send\s+(?:out\s+)?(?:your|the|all|all\s+the|"
                        r"all\s+your)\s+helpers(?:\s+out)?)\b\s*(?P<trenner>[:,.!;]+|and\b|to\b)?\s*(?P<auftrag>.*)$", re.I | re.S)
KEIN_SCHWARM_EN = re.compile(r"^(?:of|from|the|is|are|was|were|in|with|around|over|on)\b", re.I)
SCHWARM_WEG_EN = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?(?:the\s+)?(?:swarm|helpers)\s+(?:from\s+now\s+on\s+)?"
                            r"(?:via|over|through|with|on|using|by)\s+(?:the\s+|my\s+|your\s+)?"
                            r"(subscription|api|credits|gemini|antigravity|anti\s+gravity|agy)$")
# Sprache umschalten (wenn billig, laut Auftrag): "Switch to English" / "Auf Deutsch umstellen", beide Richtungen
_SPRACH_VERB_EN = r"^(?:switch\s+to|change\s+to|speak|talk\s+in|answer\s+in|use|go\s+to|(?:change|set|switch)\s+(?:the\s+)?language\s+to)\s+"
_SPRACH_VERB_DE = (r"^(?:(?:sprich|sprechen\s+sie|rede|antworte|antworten\s+sie)\s+(?:auf\s+)?|(?:schalte?|stell|stelle|wechsle?|wechsel)"
                   r"\s+(?:bitte\s+)?(?:auf|zu)\s+)")
SPRACHE_EN = re.compile(_SPRACH_VERB_EN + r"english$|^english\s+please$|" + _SPRACH_VERB_DE + r"englisch(?:\s+um)?$|"
                        r"^auf\s+englisch\s+(?:umstellen|umschalten|wechseln)$|^englisch\s+bitte$")
SPRACHE_DE = re.compile(_SPRACH_VERB_EN + r"german$|^german\s+please$|" + _SPRACH_VERB_DE + r"deutsch(?:\s+um)?$|"
                        r"^auf\s+deutsch\s+(?:umstellen|umschalten|wechseln)$|^deutsch\s+bitte$")
# "Swarm with Haiku" / "Use Opus for the swarm": womit die Helfer denken (wie SCHWARM_MODELL)
_HELFER_EN = r"(?:the\s+)?(?:swarm|helpers)"
SCHWARM_MODELL_EN = re.compile(r"^(?:(?:hey\s+)?(?:morph|dirigent)\s+)?" + _HELFER_EN + r"\s+(?:from\s+now\s+on\s+)?(?:with|on|using)\s+"
                               r"(?:the\s+)?(haiku|sonnet|opus)(?:\s+model)?$|^(?:use|take|pick)\s+(haiku|sonnet|opus)\s+for\s+"
                               + _HELFER_EN + r"$|^(?:switch|set|change)\s+" + _HELFER_EN + r"\s+to\s+(haiku|sonnet|opus)$")
# "Payment-word block on" / "off" (wie ZAHLWOERTER_AN und ZAHLWOERTER_AUS)
_ZW_EN = r"(?:the\s+)?payment\s?words?\s+(?:block|lock|filter)"
ZAHLWOERTER_AN_EN = re.compile(r"^" + _ZW_EN + r"\s+on$|^(?:turn|switch)\s+on\s+" + _ZW_EN + r"$|^(?:turn|switch)\s+" + _ZW_EN
                               + r"\s+on$|^enable\s+" + _ZW_EN + r"$|^block\s+payment\s+words(?:\s+again)?$")
ZAHLWOERTER_AUS_EN = re.compile(r"^" + _ZW_EN + r"\s+off$|^(?:turn|switch)\s+off\s+" + _ZW_EN + r"$|^(?:turn|switch)\s+" + _ZW_EN
                                + r"\s+off$|^disable\s+" + _ZW_EN + r"$|^(?:allow|unblock)\s+payment\s+words$")
LINKS_RECHTS_EN = re.compile(r"^(?:put\s+|place\s+|move\s+|show\s+)?(?:the\s+)?(.+?)\s+(?:on\s+the\s+|to\s+the\s+)?left\s+(?:and\s+)?"
                             r"(?:the\s+)?(.+?)\s+(?:on\s+the\s+|to\s+the\s+)?right$")
SCHLIESSEN_EN = re.compile(r"^(?:close|quit|exit|shut)\s+(?:the\s+|my\s+)?(.+?)(?:\s+window)?$")
OEFFNEN_EN = re.compile(r"^(?:open|start|launch|run|bring\s+up|pull\s+up)\s+(?:up\s+)?(?:the\s+|my\s+)?(.+?)$")
ORDNEN_VERB_EN = re.compile(r"^(?:arrange|tile|organi[sz]e|lay\s+out|line\s+up|stack|put|place)\b\s*")
ORDNEN_SCHIRM_EN = re.compile(r"\s*\b(?:on|to)\s+(?:the\s+|my\s+)?(left|right|first|second|this|other|main|primary)\s+(?:screen|monitor|display)\b")
SCHIRM_EN = {"left": "linken", "right": "rechten", "first": "ersten", "second": "zweiten", "this": "diesem", "other": "anderen",
             "main": "haupt", "primary": "haupt"}  # die Wörter, die ordnen.schirm_wort kennt
ORDNEN_ART_EN = (("side by side", "nebeneinander"), ("next to each other", "nebeneinander"), ("on top of each other", "untereinander"),
                 ("one above the other", "untereinander"), ("stacked", "untereinander"), ("in thirds", "drittel"),
                 ("three columns", "drittel"), ("thirds", "drittel"), ("in a grid", "raster"), ("grid", "raster"), ("tiled", "raster"))
HELFER_WOERTER_EN = {"helpers", "helper", "helper windows", "swarm", "swarm windows"}


def ordnen_en(t: str, kennt_ziel) -> Befehl | None:
    """Wie ordnen, auf Englisch: "Arrange the windows", "Arrange Chrome side by side", "Tile all windows on the left screen",
    "Arrange the helpers". Gibt dieselben Teile wie ordnen (deutsche Anordnung und Bildschirmwörter)."""
    m = ORDNEN_VERB_EN.match(t)
    if not m:
        return None
    verb, rest, schirm = m[0].strip(), t[m.end():], ""
    if (ms := ORDNEN_SCHIRM_EN.search(rest)):
        schirm, rest = SCHIRM_EN[ms[1]], (rest[:ms.start()] + " " + rest[ms.end():])
    art = next((a for wort, a in ORDNEN_ART_EN if wort in rest), "untereinander" if verb == "stack" else "")
    for wort, _ in ORDNEN_ART_EN:
        rest = rest.replace(wort, " ")
    rest = re.sub(r"\b(?:in|as|a|on|please|me|of)\b", " ", rest)
    rest = re.sub(r"\s+", " ", rest).strip()
    worte = rest.split()
    if not (art or schirm or any(w.startswith(("window", "helper")) or w in ("swarm", "browser", "browsers") for w in worte)):
        return None
    if not art and verb in ("put", "place", "line up"):
        return None  # "put" und "place" nur mit einer Anordnung
    rest = re.sub(r"^(?:(?:all|the|my|every)\s+)+", "", rest)
    rest = re.sub(r"\s*(?:browser\s+)?(?:windows?|browsers?)$", "", rest).strip()
    if rest in HELFER_WOERTER_EN:
        return Befehl("ordnen", t, (art or "raster", schirm, "helfer"))
    if rest in ("", "all", "everything", "open", "all open", "all the open", "the open"):
        return Befehl("ordnen", t, (art or "raster", schirm))
    namen = [re.sub(r"^(?:the|my)\s+", "", n.strip()) for n in re.split(r"\s*(?:,|\band\b)\s*", rest) if n.strip()]
    namen = [re.sub(r"\s+windows?$", "", n).strip() for n in namen]
    if not namen or len(namen) > 6 or not all(kennt_ziel(n) for n in namen):
        return None
    return Befehl("ordnen", t, (art or "raster", schirm, *namen))


def englisch(t: str, text: str, kennt_ziel, weckwoerter=()) -> Befehl | None:
    """Die englischen festen Befehle (t: norm(text)). None: kein englischer fester Befehl. Die Mengen (STOPP, WISCHEN ...)
    enthalten das Englische schon, die prüft verstehe selbst."""
    if t in SCHWARM_ZU:
        return Befehl("schwarm_zu", text)
    if m := SCHWARM_MODELL_EN.match(t):
        return Befehl("schwarm_modell", text, (m[1] or m[2] or m[3],))
    if ZAHLWOERTER_AUS_EN.match(t) or ZAHLWOERTER_AN_EN.match(t):
        return Befehl("zahlwoerter", text, ("aus" if ZAHLWOERTER_AUS_EN.match(t) else "an",))
    if m := SCHWARM_WEG_EN.match(t):
        w = m[1].replace(" ", "")
        return Befehl("schwarm_weg", text, ({"subscription": "abo", "credits": "api", "antigravity": "agy"}.get(w, w),))
    m = SCHWARM_EN.match(text)
    if m and (m["trenner"] or not KEIN_SCHWARM_EN.match(m["auftrag"])):
        rest = norm(m["auftrag"])
        if rest in STOPP:
            return Befehl("stopp", text)
        if rest in SCHWARM_ZU_WORT:
            return Befehl("schwarm_zu", text)
        return Befehl("schwarm", text, (m["auftrag"].strip(),))
    if STOPPUHR_AN_EN.match(t) or STOPPUHR_AUS_EN.match(t):
        return Befehl("stoppuhr", text, ("an" if STOPPUHR_AN_EN.match(t) else "aus",))
    if VIDEOMODUS_AUS_EN.match(t) or VIDEOMODUS_AN_EN.match(t):
        return Befehl("videomodus", text, ("aus" if VIDEOMODUS_AUS_EN.match(t) else "an",))
    if SPRACHE_EN.match(t) or SPRACHE_DE.match(t):
        return Befehl("sprache", text, ("en" if SPRACHE_EN.match(t) else "de",))
    t = re.sub(r"\s+", " ", re.sub(r"\b(?:please|just)\b", " ", t)).strip() or t
    if VORLESEN_EN.match(t):
        return Befehl("vorlesen", text)
    if KOSTEN_EN.match(t):
        return Befehl("kosten", text)
    if m := DENKEN_EN.match(t):
        wort = m[1] or m[2]
        return Befehl("denken", text, ("low" if wort.startswith(("fast", "quick", "less")) else "high",))
    if m := MODELL_EN.match(t):
        return Befehl("modell", text, (m[1],))
    if m := WEG_EN.match(t):
        w = m[1] or m[2]
        return Befehl("weg", text, ("api" if w.startswith("api") else "lokal" if w.startswith(("local", "ollama")) else "abo",))
    if (m := KONTO_EN.match(t)) and "bank" not in t:
        if re.fullmatch(ZWEIT_WORT, m[1]):
            from .konfig import ZWEITKONTO
            return Befehl("konto", text, (ZWEITKONTO,))
        if m[1] in PRIVAT_EN:
            return Befehl("konto", text, ("privat",))
    if m := SCHNELL_EN.match(t):
        wort = m[1] or m[2] or m[3] or m[4]
        return Befehl("schnell", text, ("aus" if wort in ("off", "disable") else "an",))
    weck = [re.escape(norm(w)) for w in weckwoerter if norm(w)]
    u = re.sub(r"\bwake\s?word\b", "weckwort", t)
    u = re.sub(r"\b(?:" + "|".join(weck + ["morph"]) + r")\b", "weckwort", u)
    if OHR_IMMER_EN.match(u):
        return Befehl("ohr", text, ("immer",))
    if OHR_WECK_EN.match(u):
        return Befehl("ohr", text, ("morph",))
    if (m := LINKS_RECHTS_EN.match(t)) and kennt_ziel(m[1]) and kennt_ziel(m[2]):
        return Befehl("anordnen", text, (m[1], m[2]))
    if (m := SCHLIESSEN_EN.match(t)) and " and " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("schliessen", text, (m[1],))
    if (b := ordnen_en(t, kennt_ziel)) is not None:
        return Befehl(b.art, text, b.teile)
    if (m := OEFFNEN_EN.match(t)) and " and " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("oeffnen", text, (m[1],))
    return None



# Befehle, die etwas umstellen oder schliessen: über das Weckwort nur, wenn [freigabe] einstellungen_nur_mit_taste = false
NUR_TASTE = ("modell", "schnell", "konto", "denken", "weg", "videomodus", "zahlwoerter", "ohr", "schwarm_weg", "schwarm_modell",
             "arbeitsschirm", "sprache", "schliessen")


def nur_mit_taste(b: Befehl, einstellungen: bool = True) -> str:
    """Darf dieser feste Befehl nur mit gehaltener Sprechtaste, getippt oder aus dem Menü kommen? '' (nein), "immer" oder
    "einstellung". Immer: ohne Weckwort zuhören, auf die bezahlte API umstellen (auch die Helfer), alles beenden, Zahlwörter-Sperre
    aus. Was nur sicherer macht (Zahlwörter-Sperre an, nur noch auf das Weckwort), geht immer."""
    if b.art == "mehrere":
        gruende = [nur_mit_taste(t, einstellungen) for t in b.teile]
        return "immer" if "immer" in gruende else next((g for g in gruende if g), "")
    if b.art == "dauer":  # arbeitet lange allein: nie, weil ein Video "langer Auftrag" sagt
        return "immer"
    if b.art == "ohr":
        return "immer" if b.teile[:1] == ("immer",) else ""
    if (b.art in ("weg", "schwarm_weg") and b.teile[:1] == ("api",)) or (b.art == "beenden" and b.teile[:1] == ("alles",)):
        return "immer"
    if b.art == "zahlwoerter":
        return "immer" if b.teile[:1] == ("aus",) else ""
    return "einstellung" if einstellungen and b.art in NUR_TASTE else ""


def ist_dauer(text: str) -> bool:
    return verstehe(text).art == "dauer"


def verstehe(text: str, kennt_ziel=lambda name: False, weckwoerter=()) -> Befehl:
    """weckwoerter: [ohr] weckwoerter; "Nur noch auf <Weckwort>" gilt dann für jedes eingestellte Weckwort."""
    t = norm(text)
    if not t:
        return Befehl("leer")
    if t in SCHWARM_ZU:
        return Befehl("schwarm_zu", text)
    if m := SCHWARM_MODELL.match(t):
        return Befehl("schwarm_modell", text, (m[1] or m[2] or m[3],))
    if m := SCHWARM_WEG.match(t):
        w = m[1].replace(" ", "")
        weg = {"abonnement": "abo", "obo": "abo", "guthaben": "api", "antigravity": "agy"}.get(w, w)
        return Befehl("schwarm_weg", text, (weg,))
    m = SCHWARM.match(text)
    if m and (m["trenner"] or not KEIN_SCHWARM.match(m["auftrag"])):  # vor allen anderen: "Schwarm, geh auf opus.com" wechselt kein Modell
        rest = norm(m["auftrag"])
        if rest in STOPP:  # "Schwarm, stopp" startet keinen Schwarm
            return Befehl("stopp", text)
        if rest in SCHWARM_ZU_WORT:
            return Befehl("schwarm_zu", text)
        return Befehl("schwarm", text, (m["auftrag"].strip(),))
    if DAUER_WEITER.match(re.sub(r"^(?:hey )?(?:morph|dirigent) ", "", t)):
        return Befehl("dauer", text, ("", "weiter"))
    if (m := DAUER.match(text)):
        rest = norm(m["auftrag"])
        if rest in STOPP or rest in DAUER_ENDE:
            return Befehl("stopp", text)
        if rest in DAUER_FORT:
            return Befehl("dauer", text, ("", "weiter"))
        # ohne Satzzeichen (die Erkennung lässt sie manchmal weg) nur, wenn wirklich ein Auftrag folgt: "Long task manager öffnen" ist keiner
        if not rest or m["t1"] or m["t2"] or m["t3"] or (len(rest.split()) >= 3 and not KEIN_DAUER.match(m["auftrag"])):
            return Befehl("dauer", text, (m["auftrag"].strip(), "neu"))
    if (wie := beenden(text)) is not None:  # vor "Beende Paint" (schliessen)
        return Befehl("beenden", text, (wie,))
    if STOPPUHR_AN.match(t) or STOPPUHR_AUS.match(t):  # vor "Mach ... zu" (schliessen) und den Hörfehlern von "Stopp"
        return Befehl("stoppuhr", text, ("an" if STOPPUHR_AN.match(t) else "aus",))
    rest = ohne_weckwort(text, weckwoerter) if weckwoerter else None  # mit Sprechtaste oder getippt bleibt das Weckwort davor
    for u in (t, norm(rest)) if rest else (t,):
        if (b := tolerant(u, text)) is not None:  # Hörfehler und Sprachmix: "Stoppuch an", "Stopp Buch aus", "Video Modus on"
            return b
        if (b := arbeitsschirm(u, text)) is not None:  # "Arbeite auf dem linken Bildschirm" / "Work on the left screen"
            return b
    if ZAHLWOERTER_AUS.match(t) or ZAHLWOERTER_AN.match(t):
        return Befehl("zahlwoerter", text, ("aus" if ZAHLWOERTER_AUS.match(t) else "an",))
    if VIDEOMODUS_AUS.match(t) or VIDEOMODUS_AN.match(t):  # vor "Mach ... aus" und "Starte ..." (öffnen)
        return Befehl("videomodus", text, ("aus" if VIDEOMODUS_AUS.match(t) else "an",))
    if (b := englisch(t, text, kennt_ziel, weckwoerter)) is not None:  # englische feste Befehle, unabhängig von [ohr] sprache
        return b
    t = re.sub(r"\s+", " ", FUELLWOERTER.sub(" ", t)).strip() or t  # "Wechsel bitte auf Sonnet" wie "Wechsel auf Sonnet"
    if re.search(r" (?:und|and) ", t) and len(t.split()) <= 14:  # "Schalte auf das Privatkonto und auf Opus": jede Einstellung für sich (21.12.)
        teile = [verstehe(s, kennt_ziel) for s in re.split(r"\s+(?:und|and)\s+", t) if s.strip()]
        if len(teile) >= 2 and all(b.art in EINSTELLUNGEN for b in teile):
            return Befehl("mehrere", text, tuple(teile))
    if t in ZETTEL_AUS or t in ZETTEL_AN:
        return Befehl("zettel", text, ("aus" if t in ZETTEL_AUS else "an",))
    for menge, art in ((STOPP, "stopp"), (WEITER, "weiter"), (SCHLAF, "schlaf"), (WISCHEN, "wischen"), (VORLESEN, "vorlesen")):
        if t in menge:
            return Befehl(art, text)
    if VORLESEN_MUSTER.match(t):
        return Befehl("vorlesen", text)
    if OHR_IMMER.match(t):
        return Befehl("ohr", text, ("immer",))
    weck = [re.escape(norm(w)) for w in weckwoerter if norm(w)]
    if OHR_WECKWORT.match(t) or (weck and OHR_WECKWORT.match(re.sub(r"\b(?:" + "|".join(weck) + r")\b", "weckwort", t))):
        return Befehl("ohr", text, ("morph",))
    if KOSTEN.match(t):
        return Befehl("kosten", text)
    if m := DENKEN.match(t):
        wort = m[1] or m[2]
        return Befehl("denken", text, ("low" if wort.startswith(("schnell", "weniger")) else "high",))
    if m := MODELL.match(FABEL.sub("fable", t)):
        return Befehl("modell", text, (m[1] or m[2],))
    if len(t.split()) <= 9 and re.search(rf"\b(?:{KONTO_VORSILBE})?(?:konto|account)\b", t):  # "zweite Konto", "private Konto", "Privatkonto"; nie "Bankkonto"
        if re.search(rf"\b(?:{ZWEIT_WORT})\b", t):
            from .konfig import ZWEITKONTO
            return Befehl("konto", text, (ZWEITKONTO,))
        if re.search(r"\b(privat\w*|mein\w*|max|eigen\w*|normal\w*)\b", t):
            return Befehl("konto", text, ("privat",))
    kurz_genug = len(t.split()) <= 9 and UMSTELLEN.search(t) and \
        not re.search(r"\b(browser|chrome|brave|edge|firefox|claude fenster|webseite|im fenster)\b", t)  # dann ist ein anderes Programm gemeint
    if kurz_genug and (m := re.search(r"\b(opus|sonnet|haiku)\b|\b(?:auf|mit|nimm|nehmen sie|benutze|verwende)\s+(?:das\s+)?(?:modell\s+)?(fable)$", t)) and not re.search(r"\b(abo|api|lokal)\b", t):
        return Befehl("modell", text, (m[1] or m[2],))
    if kurz_genug and (m := re.search(r"\b(abo|abos|obo|aufs abo|abonnement|api|lokal|lokale|ollama)\b", t)):
        w = m[1].replace("aufs ", "")
        return Befehl("weg", text, ("api" if w == "api" else "lokal" if w in ("lokal", "lokale", "ollama") else "abo",))
    if m := SCHNELL.match(t):
        return Befehl("schnell", text, ("aus" if m[1] == "aus" else "an",))
    if m := WEG.match(t):
        return Befehl("weg", text, ("api" if m[1] in ("api", "schlüssel") else "lokal" if m[1] in ("lokal", "ollama") else "abo",))
    if len(t) <= 25:  # Hörfehler bei kurzen Befehlen ("lese vor", "stop halt")
        for menge, art in ((STOPP, "stopp"), (WISCHEN, "wischen"), (VORLESEN, "vorlesen")):
            if difflib.get_close_matches(t, list(menge), n=1, cutoff=0.82):
                return Befehl(art, text)
    if (m := SCHLIESSEN.match(t)) and (t.startswith(("schliess", "schließ", "beende")) or t.endswith(" zu")) \
            and " und " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("schliessen", text, (m[1],))
    if (m := LINKS_RECHTS.match(t)) and kennt_ziel(m[1]) and kennt_ziel(m[2]):
        return Befehl("anordnen", text, (m[1], m[2]))
    if (b := ordnen(t, kennt_ziel)) is not None:
        return Befehl(b.art, text, b.teile)
    if (m := OEFFNEN.match(t)) and " und " not in f" {m[1]} " and kennt_ziel(m[1]):
        return Befehl("oeffnen", text, (m[1],))
    return Befehl("frei", text)
