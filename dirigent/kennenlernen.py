"""Der erste Start als Gespräch: Er stellt sich vor und geht mit dem Nutzer in unter drei Minuten durch, was man wissen muss. Jeder Schritt ist etwas zum
Tun, nicht zum Lesen: die Taste halten, ihm einen Namen geben und ihn rufen, Stimmen hören, ihn mitten im Zählen anhalten, an einer Übungskarte Nein sagen.

- Das Gespräch führt. Die Seite (web/app/einrichten.js) zeigt genau den Schritt, in dem es ist, und jeder Klick dort wirkt wie der gesprochene Satz: "Weiter", "Zurück",
  "Überspringen", "Später" und die Antwort selbst. Beide gehen durch dieselben Funktionen hier.
- Sie laufen nie auseinander: Jeder Stand hat eine Nummer (gang), die Seite schickt sie mit jedem Klick zurück, und was zu einem älteren Stand gehört, zählt nicht.
  Geht das Fenster zu, oder lädt die Seite nicht, geht es mit der Stimme allein weiter.
- Ohne Mikrofon sagt er, woran es liegt, und der Rest geht mit der Maus.
- Wer neu ist, bekommt es gleich beim ersten Start, noch während die Spracherkennung lädt. Wer ihn schon benutzt, wird einmal gefragt. Wiederholen: "Richte dich neu ein".
- Fehlt die Verbindung zu Claude, gehört die Frage "Womit soll ich denken?" dazu. Ein Schlüssel wird nie in der Seite eingegeben, dafür öffnet die App einen eigenen Dialog.

Zum Fenster hin gibt es genau zwei Türen: fuer_app() ist alles, was die Seite zeigen muss, aus_app() nimmt alles, was sie zurückgibt. Hier steht nichts über Fenster.

Ein eigener Faden schaut zehnmal je Sekunde hin (_takt): Ist die Taste gedrückt? Schweigt die Stimme, sodass es weitergehen kann? d: das Hauptprogramm.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from pathlib import Path

from . import konfig as konfigmodul
from . import leitung, namen, sprachwahl, stimmen, texte
from .texte import T
from .weiche import ja_zum_angebot, norm, nur_gehoert, ohne_weckwort

SCHRITTE = ("hallo", "name", "anrede", "stimme", "aussehen", "denken", "auftrag", "anhalten", "nie")  # die Seite hat zu jedem ihre Ansicht (einrichten.js SCHRITTE)
ENDE = "-"  # nach dem letzten Schritt
FRUEHER = {"sprechen": "hallo", "halt": "anhalten", "grenzen": "nie", "fertig": "nie"}  # so hiessen sie, als er mittendrin ausgeschaltet wurde
TAKT_S = 0.1
OFFEN_S = 30.0  # so lange hört er nach einer Frage ohne Taste und ohne Namen zu
TASTE_NIE_S = 20.0  # so lange wartet er auf den ersten Druck, dann sagt er, dass er die Taste nicht sieht
KEIN_SATZ_S = 6.0  # losgelassen, und so lange kein Satz: Er hörte etwas, aber keine Worte
WIEDER_S = 8.0  # dieselbe Störung sagt er erst nach so vielen Sekunden nochmals
WAEHLEN_S, HALTEN_S = 15.0, 1.5  # eine andere Taste: so lange sucht er, so lange muss sie gehalten sein
RUFEN_S = 20.0  # so lange wartet er auf seinen neuen Namen
STILL_S = 0.6  # so lange muss es still sein, bevor er von selbst weitergeht
LESEN_JE_S = 16  # ohne Stimme steht der Satz nur da: so viele Zeichen liest man je Sekunde
ZAHL_S = 1.6  # ohne Stimme: so lange steht jede Reihe Zahlen da
FENSTER_WEG_S = 1.5  # so lange muss das Fenster weg sein, bevor er allein weiterredet: Beim Neuladen meldet sich die Seite gleich wieder
ALLEIN_S = 60.0  # das Fenster ist zu, und so lange kommt keine Antwort: Dann wollte er jetzt nicht
ENDE_S = 3.0  # so lange erfährt die Seite noch, dass es vorbei ist
NACHSEHEN_S = 1.0  # so oft sieht er nach, ob der Schlüssel jetzt im Tresor liegt

ANDERS = re.compile(r"^(?:(?:ja|okay|ok|gern|gerne|bitte|yes|sure|lieber|doch|mal|noch)\s+)*(?:(?:die\s+|eine\s+)?ander[es]\w*|lieber\s+anders|(?:eine\s+)?andere(?:\s+stimme)?|(?:lass|lass\s+mich|spiel|zeig)\b.*\b(?:hören|andere\w*|stimmen|vor)|something\s+else|another(?:\s+one|\s+voice)?|other\s+voices?|a\s+different\s+one|different|let\s+me\s+hear.*)"
                    r"(?:\s+(?:bitte|gern|gerne|please))*$|^(?:ja|ja bitte|ja gern|ja gerne|yes|yes please|sure)$")  # auf "Oder lieber anders?"
WEGE = ((re.compile(r"\b(?:api|guthaben|schlüssel|credits?|key)\b"), "api"), (re.compile(r"\b(?:lokal\w*|ollama|(?:diesem|meinem|dem)\s+(?:pc|computer|rechner)|(?:this|my)\s+(?:pc|computer)|local(?:ly)?|offline)\b"), "lokal"),
        (re.compile(r"\b(?:\w*abo|abonnement|claude|subscription)\b"), "abo"))  # auf "Womit soll ich denken?"
WEITER = frozenset("weiter|ok weiter|okay weiter|ja weiter|gut weiter|und weiter|nächster schritt|der nächste schritt|next|next step|continue|go on|passt|passt so|das passt|gut so|so ist gut|ja so|gefällt mir|mir gefällt es|perfekt|perfekt so|like this|that s good|keep going".split("|"))
LOS = frozenset("ja|ja los|los|los geht s|los gehts|ja gern|ja gerne|gern|gerne|okay|ok|ja bitte|ja klar|klar|leg los|auf geht s|yes|yes please|sure|let s go|go|go ahead|ready|start".split("|"))
ZURUECK = frozenset("zurück|geh zurück|einen schritt zurück|ein schritt zurück|noch mal zurück|nochmal zurück|vorheriger schritt|back|go back|one step back|previous step".split("|"))
UEBERSPRINGEN = frozenset("überspringen|überspring das|überspringe das|überspring|das überspringen|überspringen bitte|lass das aus|das lassen wir aus|weglassen|skip|skip it|skip this|skip that".split("|"))
SPAETER = frozenset("später|jetzt nicht|nicht jetzt|ein andermal|abbrechen|brich ab|einrichtung abbrechen|einrichtung beenden|hör auf damit|lass es|lass gut sein|keine zeit|later|not now|maybe later|cancel|cancel setup|stop the setup".split("|"))
NOCHMALS = frozenset("nochmal|nochmals|noch mal|noch einmal|wie bitte|wie|wie jetzt|wie nochmal|hä|was|was meinst du|bitte|wiederhol das|wiederhole das|sag das nochmal|again|once more|repeat|repeat that|pardon|say that again".split("|"))
GANZ_WEG = re.compile(r"^(?:(?:nein|nee|ne|no|nö|ach|danke)\s+)*(?:(?:das\s+)?(?:alles|ganze)\s+(?:überspringen|weglassen|auslassen)|überspringe?\s+(?:alles|das\s+(?:ganze|alles))|skip\s+(?:all|everything|all\s+of\s+it|the\s+(?:setup|intro))|(?:ich\s+(?:hab|habe)\s+)?kein(?:e)?\s+(?:bock|lust|zeit)|"
                      r"(?:ich\s+)?kenne?\s+(?:dich|das)(?:\s+(?:ja|doch|schon|bereits|alles))+|(?:dich|das)\s+kenne?\s+ich(?:\s+(?:ja|doch|schon|bereits|alles))*|(?:das\s+)?brauche?\s+ich\s+nicht|(?:ist\s+)?nicht\s+nötig|später|jetzt\s+nicht|nicht\s+jetzt|ein\s+andermal|(?:maybe\s+)?later|not\s+now|"
                      r"i\s+(?:already\s+)?know\s+you(?:\s+already)?|no\s+need)$")  # in jedem Schritt: das Ganze, nicht nur dieser
NEIN = frozenset("nein|nein danke|nee|ne|no|no thanks|nope|lieber nicht".split("|"))
BLEIB = re.compile(r"^(?:(?:nein|no)\s+)?(?:bleibe?|behalte?|lass|stay|keep|stick)\b.*$|^(?:(?:nein|no|einfach|just)\s+)*(?:so\s+lassen|(?:so\s+)?wie\s+(?:bisher|jetzt|vorher|immer)|as\s+(?:before|it\s+is)|"
                   r"(?:der|den|dem)(?:selben?|\s+(?:gleichen?|alten?|jetzigen?|normalen?))|normal|standard|ist\s+(?:mir\s+)?egal|(?:mir\s+)?egal|der\s+(?:ist\s+gut|passt|gefällt\s+mir)|the\s+(?:same|old)(?:\s+one)?|default|same|whatever|(?:i\s+)?don\s?t\s+care)$")
VORSCHLAG = re.compile(r"^(?:(?:vielleicht|wie\s+wäre\s+es\s+mit|wie\s+wär\s?'?s\s+mit|sagen\s+wir|also|dann|hm+|ja|nein|lieber|doch|nimm|nehmen\s+wir|ich\s+nehme|how\s+about|what\s+about|maybe|let'?s\s+(?:say|go\s+with|take)|then|well|rather)[\s,]+)+", re.I)
TON = {**dict.fromkeys(("hell", "light", "weiss", "white", "heller", "lighter"), "hell"), **dict.fromkeys(("dunkel", "dark", "schwarz", "black", "dunkler", "darker"), "dunkel"),
       **dict.fromkeys(("klassisch", "klassische", "classic", "handschrift", "hand", "kreide", "chalk"), "klassisch")}
_TON_DARF = frozenset("die tafel das den der ist gut good is besser gefällt mir nimm nehme ich ja doch lieber wieder bitte wie von mit mach the board make it take i like better please rather by as if".split())
_ICH_BIN = re.compile(r"^(?:(?:ja|hallo|hi|hello|also|well)[\s,]+)*(?:ich\s+bin\s+(?:der\s+|die\s+)?|i'?\s?a?m\s+|it'?s\s+|sag\s+einfach\s+|einfach\s+|just\s+)?", re.I)
_FORM = re.compile(r"[\s,]*(?:\b(?:und|and|aber|gern|gerne|bitte|lieber|ruhig|sag|sagen\s+wir|wir\s+sind|per|mit|dazu)\b[\s,]*)*\b(?P<f>du|duzen|sie|siezen)\b[\s,.!?]*(?:bitte|gern|gerne|reicht|passt|ist\s+(?:gut|okay|ok))?[\s.!?]*$", re.I)
_HOEFLICH = frozenset("ja gern gerne bitte yes please danke hallo hi hey hello guten tag morgen abend salü grüezi hoi moin freut mich".split())


def nimm_taste(d, taste: str) -> None:
    """Eine andere Sprechtaste, ohne Neustart: Alle, die sie lesen, halten dasselbe Objekt (windows.Sprechtaste)."""
    from . import windows as w
    d.k["tasten"]["sprechen"] = taste
    d.sprechtaste.name = taste
    hand = getattr(d, "hand", None)
    if hasattr(hand, "verboten"):  # diese beiden drückt Claude nie
        hand.sprechen, hand.verboten = taste, {w.ABFRAGE[taste], w.ABFRAGE[d.k["tasten"]["stopp"]]}
    konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "tasten", "sprechen", taste)
    d.protokoll.schreibe("einstellung", art="taste", wert=taste)


def hat_schon_gesprochen(daten: Path) -> bool:
    """Hat auf diesem PC schon einmal jemand mit ihm geredet? Dann kennt er ihn und wird höchstens einmal gefragt."""
    for p in sorted(daten.glob("protokoll-*.jsonl"), reverse=True):
        try:
            with p.open(encoding="utf-8", errors="replace") as f:
                if any('"ereignis": "satz"' in zeile for zeile in f):
                    return True
        except OSError:
            return True  # im Zweifel niemanden überfallen
    return False


class Kennenlernen:
    def __init__(self, d, datei: Path | None = None, melde=None, uhr=time.monotonic, faden: bool = True):
        """melde(bild): bei jeder Änderung; ohne Angabe geht fuer_app() an die App. faden: in den Tests aus, dort ruft der Test takt() selbst."""
        self.d, self.datei, self.uhr, self._mit_faden = d, datei, uhr, faden
        self.melde = melde or (lambda bild: leitung.sende("einrichten", {"laeuft": bool(bild), "nachrichten": self.fuer_app()}))
        self.schritt = ""  # leer: Es läuft nicht
        self.schritte: tuple[str, ...] = SCHRITTE  # die dieses Mal vorkommen
        self.nur = False  # nur eine Frage ("Womit soll ich denken?"), nicht das ganze Kennenlernen
        self.phase = self.text = self.gehoert = self.grund = ""  # grund: warum es hier klemmt ("stumm", "kein_mikrofon" ...)
        self.satz = ""  # was er gerade antwortete, wo die Seite es im Wortlaut zeigen soll (ein Einwand, eine Störung); leer: Ihre eigenen Worte genügen
        self.stand = "wartet"  # wartet, hoert (er nimmt gerade auf), gut, problem
        self.gang = 0  # die Nummer dieses Stands: Ein Klick, der zu einem älteren gehört, zählt nicht
        self.fenster: bool | None = None  # True: Die Seite zeigt den Schritt. False: Der Nutzer hat das Fenster geschlossen oder ist anderswo darin. None: Sie hat sich noch nie gemeldet
        self.vorschlag = ""  # ein Name mit einem Haken, auf sein "Trotzdem" wartend
        self.wie = ""  # womit er ihn eben anhielt: esc, pause, sag, knopf
        self.weg, self.mehr = "", ""  # Womit er denken soll: was gerade eingerichtet wird, und was dazu fehlt
        self._dann = None  # (frühestens, was): geschieht, sobald die Stimme schweigt und nichts läuft
        self._offen_bis = self._seit = self._taste_los = self._weg_seit = self._sah_nach = 0.0
        self._vorbei_um = -1e9
        self._taste = self._alter_druck = self._gesagt = self._befehl = False  # _befehl: Der Satz, der gerade kommt, heisst für sich schon etwas
        self._nachholen, self._zurueck_zu = False, ""  # die Taste kam noch nicht dran, weil die Spracherkennung lud; danach geht es dort weiter
        self._gegruesst, self._davor = False, ""  # _davor: kommt vor den nächsten Satz
        self._stimmen: list | None = None  # die zur Wahl stehen; None: noch nicht nachgesehen
        self._spielt = self._zuletzt_gespielt = 0  # welche davon gerade zu hören ist, von 1 an
        self._gezeichnet = False
        self._vorschlaege: tuple = (None, ())
        self._abgemeldet = self._eben_verbunden = self._bilder_gesagt = False  # sein letzter Auftrag scheiterte an der Anmeldung; oder brachte die allererste Antwort; wohin die Bilder gehen, weiss er
        self._noch_einer = False  # sein erster Auftrag ging ohne Claude, und er bat schon um einen, der es braucht
        self._zahl, self._gehalten, self._fest, self._alt, self._nr = 0, {}, set(), "", 0
        self._sperre, self._zuletzt = threading.RLock(), None

    # -- Anfang und Ende --------------------------------------------------------------------------------------------------------------------------------
    @property
    def laeuft(self) -> bool:
        return bool(self.schritt)

    @property
    def zaehlt(self) -> bool:
        """Zählt er gerade, damit der Nutzer das Anhalten übt?"""
        return self.schritt == "anhalten" and self.phase == "zaehlt"

    def _lies(self) -> dict:
        try:
            return dict(json.loads(self.datei.read_text(encoding="utf-8")))
        except (AttributeError, OSError, ValueError, TypeError):
            return {}

    def _merke(self, **neu) -> None:
        if self.datei is None or self.nur and "verbunden" not in neu:
            return
        try:
            self.datei.write_text(json.dumps({k: v for k, v in (self._lies() | neu).items() if v is not None}), encoding="utf-8")
        except OSError:  # dann bietet er es eben nochmals an
            pass

    def beim_start(self) -> bool:
        """Ganz am Anfang, noch bevor die Spracherkennung geladen ist (beim ersten Mal lädt sie Minuten): Wer neu ist, lernt ihn derweil kennen. Wer ihn kennt, wird nur
        gefragt, womit er denken soll, wenn das fehlt. True: Es läuft."""
        s = self._lies()
        if s.get("fertig") or s.get("spaeter") or s.get("angeboten") or self.datei is None or not s.get("bis") and hat_schon_gesprochen(self.datei.parent):
            return self.frag_denken()
        self.start(s.get("bis", ""))
        return True

    def frag_denken(self, davor: str = "") -> bool:
        """Es braucht Claude, und die Verbindung fehlt: gleich hier danach fragen. False: Sie ist da. davor: warum er fragt."""
        if not getattr(self.d, "ohne_weg", None):
            return False
        with self._sperre:
            self._davor = davor
            if not self.laeuft:
                self.start("denken", nur=True)
            elif self.schritt == "denken":
                if not self.phase:
                    self._frag_nochmals()
            elif "denken" in self.schritte and SCHRITTE.index(self.schritt) > SCHRITTE.index("denken"):  # davor kommt die Frage ohnehin noch: Er sagt nur, warum es nicht geht, und fragt hier weiter
                self._verlasse()
                self.schritt = "denken"
                self._betritt()
        return True

    def nach_bereit(self) -> None:
        """Er ist bereit. Wer ihn schon kennt, wird genau einmal gefragt; im Videomodus erst beim nächsten Start, dort hört er ja nichts."""
        self.bereit()
        if self.laeuft:
            return
        s, d = self._lies(), self.d
        if self.datei is None or s.get("fertig") or s.get("spaeter") or s.get("angeboten") or getattr(d.mund, "stumm", False):
            return
        self._merke(angeboten=self._heute())
        d.protokoll.schreibe("kennenlernen", was="angeboten")
        d.alltag._biete("Set yourself up again" if texte.sprache() == "en" else "Richte dich neu ein", T("kennen.angebot"), stufe="")

    @staticmethod
    def _heute() -> str:
        return dt.date.today().isoformat()

    def start(self, bis: str = "", nur: bool = False) -> None:
        with self._sperre:
            if self.laeuft:
                self._verlasse()
            self._nr += 1
            self._nachholen, self._zurueck_zu, self._gegruesst, self._stimmen, self.nur = False, "", False, None, nur
            self._eben_verbunden = self._bilder_gesagt = self._noch_einer = False
            if self.fenster is False:  # er verlangt es ausdrücklich: Dann geht auch das Fenster wieder auf
                self.fenster = None
            self.schritte = ("denken",) if nur else tuple(s for s in SCHRITTE if s != "denken" or self._ohne_claude())
            self._merke(fertig=None, spaeter=None)
            bis = FRUEHER.get(bis, bis)
            bis = "auftrag" if bis == "denken" and bis not in self.schritte else bis
            self.schritt = bis if bis in self.schritte else self.schritte[0]
            self.d.protokoll.schreibe("kennenlernen", was="start", schritt=self.schritt)
            self._betritt()
            if self._mit_faden:
                threading.Thread(target=self._schleife, args=(self._nr,), daemon=True, name="kennenlernen").start()

    def _ende(self, wie: str) -> None:
        """wie: "fertig" oder "spaeter"."""
        self.d.protokoll.schreibe("kennenlernen", was=wie, schritt=self.schritt)
        self._verlasse()
        self.schritt, self._dann, self._offen_bis, self._weg_seit = "", None, 0.0, 0.0
        self._vorbei_um = self.uhr()
        self.gang += 1
        self._merke(bis=None, **{wie: self._heute()})
        self._zeige()

    # -- was er sagt und zeigt --------------------------------------------------------------------------------------------------------------------------
    def _ich(self) -> str:
        return self.d.weckname()

    def _tastenname(self, welche: str = "sprechen") -> str:
        """"die rechte Umschalttaste", "die Pause-Taste", "the F8 key": so, wie man danach greift."""
        name = texte.tastenname(self.d.k["tasten"][welche])
        return name if re.search(r"taste$|key$", name) else name + (" key" if texte.sprache() == "en" else "-Taste")

    def _sag(self, text: str, frage: bool = True, dann=None, zeig: bool = False) -> None:
        """Sprechen und zeigen. frage: danach hört er eine Weile ohne Taste zu. dann: was geschieht, sobald er ausgeredet hat. zeig: Die Seite zeigt den Satz im Wortlaut."""
        self.satz, self.text, self._davor = text if zeig else "", (text := f"{self._davor} {text}".strip()), ""
        self._zeige()
        self.d.antwort(text)
        self._seit = self.uhr()
        self._offen_bis = self._seit + OFFEN_S if frage else 0.0
        self._dann = (self._seit + (STILL_S if self._hat_stimme() else max(STILL_S, len(text) / LESEN_JE_S)), dann) if dann else None

    def _satz(self, schluessel: str, **worte) -> str:
        """Der Satz dazu; kann er nicht hören, der mit "klicken" statt "sagen"."""
        ohne = f"kennen.{schluessel}_klick"
        return T(ohne if not self._hoert_wohl() and ohne in texte.TEXTE else f"kennen.{schluessel}", **worte)

    def _hat_stimme(self) -> bool:
        m = self.d.mund
        return not getattr(m, "stumm", False) and bool(getattr(m, "an", True))

    def _hoert_wohl(self) -> bool:
        return getattr(self.d, "ohr", None) is not None and self.grund not in ("kein_mikrofon", "gesperrt", "laedt")

    def _phase(self, phase: str) -> None:
        """Hier gibt es jetzt etwas anderes zu tun: Ein Klick von eben gilt nicht mehr."""
        if phase != self.phase:
            self.phase = phase
            self.gang += 1

    def bild(self) -> dict:
        """Der Stand für die Seite, ohne ihre Texte: Die stehen in web/app/texte.js. {}: Es läuft nicht.

        schritt, schritte, rest (wie viele danach noch kommen), erster (davor gibt es nichts), gang (kommt mit jedem Klick zurück), phase (was hier gerade dran ist), stand (wartet, hoert, gut,
        problem), grund (woran es klemmt), satz (was er gerade antwortete, zum Zeigen), gehoert (sein letzter Satz), taste (sie ist gedrückt), hoert (er kann zuhören), haltung (der
        Figur), wahl: [{id, name, gewaehlt, ...}], wert (was im Feld steht), wie (womit er angehalten wurde), mehr (was zum Einrichten noch fehlt, im Wortlaut), wieder (die Taste kommt nachträglich
        dran), bilder (gehen für einen Auftrag Bilder des Bildschirms an Anthropic? "ja", "frueh": schon beim Sprechen, dafür gibt es einen Schalter, oder leer), werte (die Einstellungen, an denen die Worte und Farben der Seite hängen, in ihrer Schreibweise: So wechselt sie im selben Augenblick wie er)."""
        if not self.laeuft:
            return {}
        with texte.in_sprache(texte.grundsprache()):
            return self._bild()

    def _bild(self) -> dict:
        s, gedrueckt, k = self.schritt, self._gedrueckt_jetzt(), self.d.k
        lohnt = [x for x in self.schritte if x == s or x == self._zurueck_zu or self._lohnt(x, nachsehen=False)]
        rest = 0 if self._zurueck_zu == ENDE else len(lohnt) - 1 - lohnt.index(self._zurueck_zu or s)
        return {"schritt": s, "schritte": lohnt, "rest": rest, "erster": lohnt[0] == s, "gang": self.gang, "phase": self.phase, "stand": self.stand, "grund": self.grund,
                "satz": self.satz, "gehoert": self.gehoert, "taste": gedrueckt, "hoert": self._hoert_wohl(), "haltung": self._haltung(gedrueckt), "wahl": self._wahl(), "wert": self._wert(), "wie": self.wie,
                "mehr": self.mehr, "bilder": self._bilder(), "wieder": self._gegruesst and bool(self._zurueck_zu),
                "werte": {"name": self._ich(), "nutzer": namen.nutzer(k.werte), "anrede": "du" if namen.duzt(k.werte) else "sie", "sprache": texte.grundsprache(), "buehne.aussehen": konfigmodul.aussehen(k), "buehne.skin": konfigmodul.skin(k)["wer"], "aurora.look": konfigmodul.skin(k)["look"],
                          "tasten.sprechen": k["tasten"]["sprechen"], "gehirn.vorausdenken": k["gehirn"].get("vorausdenken", True) is not False}}

    def _gedrueckt_jetzt(self) -> bool:
        taste = getattr(self.d, "sprechtaste", None)
        return bool(taste is not None and taste())

    def _haltung(self, gedrueckt: bool) -> str:
        d = self.d
        if self.schritt == "anhalten" and self.stand == "gut":
            return "gestoppt"
        if gedrueckt and self._hoert_wohl():
            return "hoert"
        if d.mund.spricht.is_set():
            return "spricht"
        if d.beschaeftigt() or self.zaehlt or self.phase == "prueft":
            return "denkt"
        return "hoert" if self.phase == "rufen" else "ruht"

    def _wahl(self) -> list[dict]:
        d, s = self.d, self.schritt

        def w(id_, name="", gewaehlt=False, **mehr):
            return {"id": str(id_), "name": name, "gewaehlt": gewaehlt, **mehr}
        if s == "name" and self.phase != "rufen":
            ich = self._ich()
            haken = [w("!" + self.vorschlag, T("kennen.wahl.trotzdem", name=self.vorschlag))] if self.vorschlag else []
            return [w(ich, ich, not self.vorschlag), *(w(n, n) for n in self._namen()), *haken]
        if s == "anrede" and texte.grundsprache() == "de":
            du = namen.duzt(d.k.werte)
            return [w("sie", "", not du), w("du", "", du)]
        if s == "stimme":
            jetzt = self._jetzige_stimme()
            return [w(i, x.heisst(), x.kennung == jetzt, art=x.art, spielt=i == self._spielt) for i, x in enumerate(self._stimmen or (), 1)]
        if s == "aussehen":
            jetzt = konfigmodul.aussehen(d.k)
            return [w(t, "", t == jetzt) for t in konfigmodul.AUSSEHEN]
        if s == "denken":
            return [w(x, "", x == self.weg) for x in ("abo", "api", "lokal")]
        if s == "auftrag":
            return [w(i, x) for i, x in enumerate(self._beispiele(), 1)]
        return []

    def _namen(self) -> tuple[str, ...]:
        """Vorschläge für seinen Namen. Gemerkt: Sie zu prüfen dauert ein Vielfaches des übrigen Bilds, und das entsteht zehnmal je Sekunde."""
        k = self.d.k
        fuer = (self.vorschlag, namen.nutzer(k.werte), tuple(k["ohr"]["weckwoerter"]))
        if self._vorschlaege[0] != fuer:
            self._vorschlaege = fuer, namen.besser(self.vorschlag, fuer[1], k["ohr"]["weckwoerter"])
        return self._vorschlaege[1]

    def _wert(self) -> str:
        return self._ich() if self.schritt == "name" else namen.nutzer(self.d.k.werte) if self.schritt == "anrede" else ""

    def fuer_app(self) -> list[dict]:
        """Alles, was das App-Fenster jetzt zeigen muss, als Nachrichten der Seite (window.nachricht). Jederzeit aufrufbar, gedacht nach jeder Änderung (melde): Es ist immer der ganze Stand, in
        einem Stück. Leer: Hier gibt es nichts zu zeigen, auch wenn der Nutzer das Fenster während des Gesprächs geschlossen hat oder darin anderswo ist: Es soll ihn nicht zurückholen.
        "einrichten" ohne Schritt: Es ist vorbei."""
        with self._sperre:
            if not self.laeuft:
                return [{"art": "einrichten", "schritt": ""}] if self.uhr() - self._vorbei_um < ENDE_S else []
            if self.fenster is False:
                return []
            return [{"art": "einrichten", **self.bild()}]

    def _zeige(self) -> None:
        bild = self.bild()
        if bild != self._zuletzt:
            self._zuletzt = bild
            try:
                self.melde(bild)
            except Exception as e:  # ohne Fenster geht es mit der Stimme weiter
                self.d.protokoll.schreibe("fehler_kennenlernen", grund=repr(e)[:200])

    # -- von Schritt zu Schritt --------------------------------------------------------------------------------------------------------------------------
    def _betritt(self) -> None:
        self.phase = self.gehoert = self.vorschlag = self.satz = self.wie = self.weg = self.mehr = ""
        self.gang += 1
        self.stand, self._gesagt, self._dann = "wartet", False, None
        if self.schritt != self.schritte[0]:
            self._merke(bis=self.schritt)
        getattr(self, f"_an_{self.schritt}")()
        self._zeige()

    def _verlasse(self) -> None:
        d = self.d
        d.mund.still()
        if self.schritt == "stimme" and self._zuletzt_gespielt:
            self._spielt = self._zuletzt_gespielt = 0
            d.mund.stimme_neu()  # was nur zur Probe geladen war, gibt den Speicher frei
        elif self.schritt == "aussehen" and self._gezeichnet:
            self._gezeichnet = False
            d.werkzeuge.wische_alles()
        elif self.schritt == "nie" and self.phase == "karte":
            self.phase = ""  # sie geht gleich zu, und das ist keine Antwort
            d.freigabe_post.put(("nein", True, 0.0))

    def _lohnt(self, schritt: str, nachsehen: bool = True) -> bool:
        """Gibt es hier etwas zu wählen? Mit nur einer Stimme entfällt die Frage danach. nachsehen: Windows danach fragen, das dauert einen Moment."""
        if schritt == "denken":  # verbunden: auch beim Zurückgehen keine Frage mehr
            return self._ohne_claude()
        if schritt != "stimme":
            return True
        if not self._hat_stimme():
            return False
        if self._stimmen is None and nachsehen:
            self._such_stimmen()
        return self._stimmen is None or len(self._stimmen) > 1

    def _such_stimmen(self) -> None:
        sprache = texte.grundsprache()
        da = stimmen.zum_vorspielen(stimmen.vorhanden(self.d.mund, sprache))
        if self._stimmen is None and sprache == texte.grundsprache():
            self._stimmen = da

    def _geh(self, richtung: int) -> None:
        i = self.schritte.index(self.schritt) + richtung
        while 0 <= i < len(self.schritte) and not self._lohnt(self.schritte[i]):
            i += richtung
        ziel = self.schritte[max(i, 0)] if i < len(self.schritte) else ENDE
        if self.schritt == "hallo":
            self._nachholen = richtung > 0 and not self._hoert_wohl()
            ziel, self._zurueck_zu = self._zurueck_zu if self._zurueck_zu and richtung > 0 else ziel, ""
        elif richtung > 0 and self._nachholen and self._hoert_wohl():  # jetzt hört er: zuerst die Taste, dann dort weiter
            ziel, self._zurueck_zu, self._nachholen = "hallo", ziel, False
        if ziel == ENDE:
            self._schluss()
            return
        self._verlasse()
        self.schritt = ziel
        self._betritt()

    def _weiter(self) -> None:
        self._geh(1)

    def _schluss(self) -> None:
        nur, d = self.nur, self.d
        self._ende("fertig")
        if not nur:
            self.text = T("kennen.fertig" if self._hoert_wohl() and d._ohr_soll() else "kennen.fertig_taste", ich=self._ich(), taste=self._tastenname())
            d.antwort(self.text)

    def _gut(self, text: str = "", zeig: bool = False) -> None:
        """Geschafft: kurz sagen und von selbst weitergehen."""
        self.stand = "gut"
        if text:
            self._sag(text, frage=False, dann=self._weiter, zeig=zeig)
        else:
            self._weiter()

    def _frag_nochmals(self) -> None:
        self.stand = "wartet"
        getattr(self, f"_an_{self.schritt}")()

    # -- 1. Die Taste halten und sprechen -----------------------------------------------------------------------------------------------------------------
    def _an_hallo(self) -> None:
        d = self.d
        if getattr(d, "tippen", False):  # ganz ohne Mikrofon gestartet
            self._weiter()
            return
        self._taste = self._alter_druck = bool(d.sprechtaste())  # hält er sie noch von eben? Das Loslassen ist dann kein Versuch
        self._taste_los, self._gesagt = 0.0, False
        self._phase("")
        davor = T("kennen.hallo.gruss", ich=self._ich()) if not self._gegruesst else T("kennen.hallo.jetzt") if self._hoert_wohl() and self._zurueck_zu else ""
        self._davor, self._gegruesst = f"{self._davor} {davor}".strip(), True
        if self.grund in ("kein_mikrofon", "gesperrt"):
            self._klemmt(self.grund)
        elif getattr(d, "ohr", None) is None or self.grund == "laedt":  # der Rest geht derweil mit der Maus; hört er, kommt die Taste dran (bereit, _geh)
            self.grund = "laedt"
            self._sag(T("kennen.hallo.laedt"), frage=False)
        else:
            self.grund = ""
            self._sag(T("kennen.hallo.satz", taste=self._tastenname()))

    def _klemmt(self, grund: str) -> None:
        """Es geht nicht, und er sagt, woran es liegt."""
        self.grund, self.stand, self._gesagt = grund, "problem", True
        geraet = ""
        if grund == "stumm":
            try:
                geraet = f"«{self.d.ohr.geraet()}»"
            except Exception:
                geraet = ""
        self.d.protokoll.schreibe("kennenlernen", was="klemmt", grund=grund)
        self._sag(re.sub(r"\s+(?=[,.])", "", T(f"kennen.hallo.{grund}", taste=self._tastenname(), geraet=geraet)), frage=False, zeig=True)

    def _takt_hallo(self, jetzt: float) -> None:
        d = self.d
        if self.phase == "taste":
            self._suche_taste(jetzt)
            return
        if self.stand == "gut" or not self._hoert_wohl():
            return
        gedrueckt = bool(d.sprechtaste())
        if gedrueckt and not self._taste:
            self.stand, self._taste_los = "hoert", 0.0
        elif self._taste and not gedrueckt:
            self.stand, self._taste_los, self._alter_druck = "wartet", 0.0 if self._alter_druck else jetzt, False
        self._taste = gedrueckt
        erkennt = getattr(d.ohr, "erkennt_taste", None)
        if self._taste_los and jetzt - self._taste_los > KEIN_SATZ_S and not (erkennt is not None and erkennt.is_set()):
            self._taste_los = 0.0
            if self.grund not in ("stumm", "undeutlich") or jetzt - self._seit > WIEDER_S:
                self._klemmt("undeutlich")
        elif not gedrueckt and not self._taste_los and not self._gesagt and jetzt - self._seit > TASTE_NIE_S:
            self._klemmt("keine_taste")

    def _gedrueckt(self, taste: str) -> bool:
        return bool(self.d.w.gedrueckt(taste))

    def _andere_taste(self) -> None:
        from .windows import SPRECHTASTEN
        self._gehalten, self.stand, self.grund = {}, "wartet", self.grund if self.grund in ("kein_mikrofon", "gesperrt", "laedt") else ""
        self._phase("taste")
        self._fest = {n for n in SPRECHTASTEN if self._gedrueckt(n)}  # was schon gedrückt ist, klemmt und zählt nicht
        self._sag(T("kennen.taste.halten"), frage=False)

    def _suche_taste(self, jetzt: float) -> None:
        from .windows import SPRECHTASTEN
        d = self.d
        for n in SPRECHTASTEN:
            if n == d.k["tasten"]["stopp"] or n in self._fest:
                continue
            if not self._gedrueckt(n):
                self._gehalten.pop(n, None)
            elif jetzt - self._gehalten.setdefault(n, jetzt) >= HALTEN_S:
                nimm_taste(d, n)
                self._gesagt, self._taste_los, self.stand = False, 0.0, "wartet"
                self._taste = self._alter_druck = True  # sie ist noch unten
                self._phase("")
                self._sag(T("kennen.taste.neu", taste=self._tastenname()), frage=False)
                return
        if jetzt - self._seit > WAEHLEN_S and not self._gehalten:
            self._phase("")
            self._sag(T("kennen.taste.keine", taste=self._tastenname()), frage=False, zeig=True)

    def _satz_hallo(self, roh: str, t: str, mit_taste: bool) -> bool:
        if not mit_taste and self._gesagt and not getattr(self.d, "_mit_weckwort", False):  # im Zimmer wird geredet
            return False
        self.gehoert, self.grund, self._taste_los = roh, "", 0.0
        if not mit_taste and not self._gesagt:  # er hört auch so, aber die Taste soll er einmal gehalten haben
            self._gesagt = True
            self._sag(T("kennen.hallo.ohne", taste=self._tastenname()), zeig=True)
            return True
        self._gut(T("kennen.hallo.gut"))
        return True

    # -- 2. Sein Name --------------------------------------------------------------------------------------------------------------------------------------
    def _an_name(self) -> None:
        self.vorschlag = ""
        self._phase("")
        self._sag(self._satz("name.satz", ich=self._ich()))
        if self._stimmen is None and self._mit_faden:  # bald braucht er sie, und Windows danach zu fragen dauert: Der Klick auf Weiter soll nicht darauf warten
            threading.Thread(target=self._such_stimmen, daemon=True).start()

    def _satz_name(self, roh: str, t: str, mit_taste: bool) -> bool:
        d = self.d
        if self.phase == "rufen":
            if not d.k["ohr"]["weckwoerter"].neu or (wort := namen.lerne(roh, d.k["ohr"]["weckwoerter"].name)):
                self.gehoert = roh
                if d.k["ohr"]["weckwoerter"].neu:
                    namen.merke_klang(d, wort)
                    self._gut(T("kennen.name.gelernt", wort=wort.capitalize()), zeig=True)
                    return True
                self._gut(T("kennen.name.da"))
                return True
            if not (mit_taste or getattr(d, "_mit_weckwort", False)):  # im Zimmer wird geredet
                return False
            self._sag(T("kennen.name.nicht", alt=self._alt), zeig=True)
            return True
        if self.vorschlag and (t in LOS or ja_zum_angebot(roh) or t.startswith(("trotzdem", "anyway"))):
            self._heisse(self.vorschlag, True)
            return True
        if t in NEIN and self.vorschlag:
            self._frag_nochmals()
            return True
        if BLEIB.match(t) or t in NEIN:
            self._gut(T("kennen.name.bleibt", ich=self._ich()))
            return True
        gesagt = namen.verstanden(roh, t)
        if gesagt and gesagt[0] == "dich":
            self._heisse(gesagt[1], len(gesagt) > 2)
            return True
        kurz = wunschname(roh)
        if gesagt or self._befehl or not kurz:  # "Öffne Word"
            return False
        self.gehoert = roh
        self._heisse(kurz, kurz.lower() == self.vorschlag.lower())
        return True

    def _heisse(self, name: str, trotzdem: bool = False) -> None:
        d = self.d
        u = namen.pruefe(name, namen.nutzer(d.k.werte), d.k["ohr"]["weckwoerter"])
        if u.name.lower() == self._ich().lower():
            self._gut(T("kennen.name.bleibt", ich=self._ich()))
            return
        if u.grund and not (trotzdem and u.geht):
            self.vorschlag, self.stand = u.name if u.geht else "", "problem"
            self._sag(namen.einwand(u) + (" " + T("name.trotzdem", name=u.name) if u.geht else ""), zeig=True)
            return
        self._alt, self.vorschlag = self._ich(), ""
        namen.nenne(d, u.name)
        self.stand = "wartet"
        if not self._hoert_wohl() or not d._ohr_soll():  # ohne Mikrofon oder nur mit Taste: rufen kann man ihn hier nicht
            self._gut(T("name.wieder", name=self._ich()))
            return
        self._gesagt, self.gehoert = False, ""
        self._phase("rufen")
        self._sag(T("kennen.name.rufen", name=self._ich()))

    def _takt_name(self, jetzt: float) -> None:
        if self.phase != "rufen" or self.stand == "gut":
            return
        if not self.d.k["ohr"]["weckwoerter"].neu:  # auch "Nova" allein: Das kommt nie bis _satz_name
            self._gut(T("kennen.name.da"))
        elif not self._gesagt and jetzt - self._seit > RUFEN_S:
            self._gesagt = True
            self._sag(T("kennen.name.nicht", alt=self._alt), zeig=True)

    # -- 3. Du oder Sie, und der Name des Nutzers -----------------------------------------------------------------------------------------------------------
    def _an_anrede(self) -> None:
        self._phase("")
        self._sag(T("kennen.anrede.satz"))

    def _satz_anrede(self, roh: str, t: str, mit_taste: bool) -> bool:
        if t in NEIN:
            self._weiter()
            return True
        name, form = verstehe_anrede(roh)
        if not (name or form) or self._befehl:
            return False
        self.gehoert = roh
        self._spricht_an(name, form)
        return True

    def _spricht_an(self, name: str, form: str, reicht: bool = False) -> None:
        """reicht: Er ist hier fertig (Weiter, Enter), also keine Frage mehr nach dem, was noch fehlt."""
        d, davor = self.d, namen.nutzer(self.d.k.werte)
        if name:
            namen._merke(d, "nutzer", "name", namen.nutzername(name))
        if form:
            namen._merke(d, "nutzer", "anrede", form)
        namen._gilt(d)
        d.protokoll.schreibe("einstellung", art="anrede", wert=form or "nur Name")
        wer = namen.nutzer(d.k.werte)
        freut = T("name.freut", name=wer) if name and wer != davor else ""
        if reicht or texte.grundsprache() != "de":
            self._gut(freut)
        elif form and (wer or self.phase == "du_sie"):
            self._gut(f"{freut} {T(f'anrede.{form}')}".strip())
        elif form:  # erst "du", der Name fehlt noch
            self._phase("nur_name")
            self._sag(f"{T(f'anrede.{form}')} {T('kennen.anrede.name')}")
        elif self.phase == "nur_name":
            self._gut(freut)
        else:
            self._phase("du_sie")
            self._sag(T("kennen.anrede.du_sie", name=wer))

    # -- 4. Stimme: Er klingt schon so, und nur wer will, hört die anderen ------------------------------------------------------------------------------------
    def _jetzige_stimme(self) -> str:
        with texte.in_sprache(texte.grundsprache()):
            kennung = getattr(self.d.mund, "kennung", None)
            jetzt = kennung() if kennung is not None else ""
        da = [s.kennung for s in self._stimmen or ()]
        return jetzt if jetzt in da else da[0] if da and jetzt in ("", "windows:") else jetzt

    def _an_stimme(self) -> None:
        self._phase("")
        if not self._lohnt("stimme"):  # beim Weitermachen nach einem Neustart
            self._weiter()
            return
        self._sag(T("kennen.stimme.satz"))

    def _satz_stimme(self, roh: str, t: str, mit_taste: bool) -> bool:
        reihe = self._stimmen or []
        if self.stand != "gut" and ANDERS.match(t):  # vor BLEIB: "Lass mich die anderen hören"
            self._spiele(range(1, len(reihe) + 1))
            return True
        if BLEIB.match(t) or t in NEIN and self.stand != "gut":
            self._weiter()
            return True
        if self.stand == "gut" and (ja_zum_angebot(roh) or nur_gehoert(roh)):  # "Passt das?" "Ja"
            self._weiter()
            return True
        if ANDERS.match(t) or t in NEIN:
            self._spiele(range(1, len(reihe) + 1))
            return True
        was = stimmen.antwort(t, reihe, [], bool(self._spielt))
        if was is None:
            return False
        self.gehoert = roh
        if was[0] == "bleib":
            self._weiter()
        elif was[0] == "nochmals":
            self._spiele([was[1]] if 1 <= was[1] <= len(reihe) else range(1, len(reihe) + 1))
        elif was[0] == "ja" or was[0] == "nr" and not 1 <= was[1] <= len(reihe):
            self._sag(T("stimme.frage"))
        else:
            self._nimm_stimme((self._zuletzt_gespielt or 1) if was[0] == "diese" else was[1])
        return True

    def _spiele(self, nummern) -> None:
        """Vorspielen, jede in ihrer Stimme. Bei mehreren fragt er danach, welche es sein soll."""
        d, sprache, nummern = self.d, texte.grundsprache(), list(nummern)
        d.mund.still()
        self.stand, self._dann, self.satz = "wartet", None, ""
        zahlen = T("stimme.zahlen").split("|")
        for i in nummern:
            s = self._stimmen[i - 1]

            def zeige(_, i=i, s=s):
                self._spielt = self._zuletzt_gespielt = i
                d.blase(T("stimme.blase", sprache, i=i, n=len(self._stimmen), name=s.heisst()))
            d.mund.sage(T("stimme.probe", nr=zahlen[i - 1]), zeige=zeige, stimme=s.kennung)
        self._seit = self.uhr()
        if len(nummern) > 1:
            def frage(_):
                self._spielt = 0
                d.blase(T("stimme.frage", sprache))
            d.mund.sage(T("stimme.frage"), zeige=frage)
        self._offen_bis = self._seit + OFFEN_S

    def _nimm_stimme(self, nr: int) -> None:
        s, d = self._stimmen[nr - 1], self.d
        d.mund.still()
        self._spielt = 0
        if s.kennung != self._jetzige_stimme():
            stimmen.fuer(d).nimm(s, texte.grundsprache(), sagen=False)
        self.stand = "gut"
        self._sag(T("kennen.stimme.so"))  # mit der neuen Stimme

    def _takt_stimme(self, jetzt: float) -> None:
        if self._spielt and not self.d.mund.spricht.is_set():
            self._spielt = 0

    # -- 5. Aussehen --------------------------------------------------------------------------------------------------------------------------------------
    def _an_aussehen(self) -> None:
        w = self.d.werkzeuge
        if self.fenster is not True and not self._gezeichnet:  # im Fenster sieht er die drei nebeneinander
            try:
                if w.abbild is None:
                    w.neues_bild()
                w._w_zeichne([{"form": "tafel", "text": T("kennen.aussehen.tafel")}, {"form": "liste", "art": "punkte", "eintraege": T("kennen.aussehen.liste").split("|")}], dauer_s=300)
                self._gezeichnet = True
            except Exception as e:  # die Frage geht auch ohne Beispiel
                self.d.protokoll.schreibe("fehler_kennenlernen", grund=repr(e)[:200])
        self._sag(T("kennen.aussehen.satz"))

    def _satz_aussehen(self, roh: str, t: str, mit_taste: bool) -> bool:
        if self.stand == "gut":
            if t in NEIN:
                self._frag_nochmals()
                return True
            if ja_zum_angebot(roh) or nur_gehoert(roh):  # "Passt das?" "Ja"
                self._weiter()
                return True
        worte = t.split()
        ton = [TON[w] for w in worte if w in TON]
        if len(set(ton)) != 1 or not all(w in TON or w in _TON_DARF for w in worte):
            return False
        if self.stand == "gut" and ton[0] == konfigmodul.aussehen(self.d.k):  # "Dunkel ist gut"
            self._weiter()
            return True
        self._ton(ton[0])
        return True

    def _ton(self, ton: str) -> None:
        self.d.aussehen(ton)
        self.stand = "gut"
        self._sag(T("kennen.aussehen.so"))

    # -- 6. Womit er denkt, nur wenn die Verbindung fehlt -----------------------------------------------------------------------------------------------------
    def _ohne_claude(self) -> bool:
        """Fehlt etwas zum Denken, oder kam statt der ersten Antwort, dass Claude Code nicht angemeldet ist?"""
        return bool(getattr(self.d, "ohne_weg", None)) or self._abgemeldet

    def nach_auftrag(self, e) -> None:
        """Vom Hauptprogramm, nach jedem Auftrag. Dass Claude Code da ist, sieht man vorher; ob es antwortet, erst hier. Vorher sagt er nirgends "Verbunden"."""
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            if e.art == "fertig" and e.runden:
                self._abgemeldet = False
                if not self._lies().get("verbunden"):
                    self._merke(verbunden=self._heute())
                    self._eben_verbunden = True
                    self.d.protokoll.schreibe("kennenlernen", was="verbunden", schritt=self.schritt)
            elif e.art == "fehler" and self._einmal_verbinden(e.text):
                self._abgemeldet = True
                self.d.protokoll.schreibe("kennenlernen", was="abgemeldet", schritt=self.schritt)
                if self.laeuft:  # die Frage danach gibt es jetzt, auch wenn sie am Anfang nicht nötig schien
                    self.schritte = tuple(s for s in SCHRITTE if s == "denken" or s in self.schritte)
                else:
                    self.start("denken", nur=True)

    def _einmal_verbinden(self, satz: str) -> bool:
        """Hat Claude hier noch nie geantwortet, und liegt es an der Anmeldung? Dann gehört das zum Einrichten. Wer längst mit ihm arbeitet, dem genügt der Satz, dass er abgemeldet ist."""
        from .einrichten import abgemeldet
        return self.datei is not None and abgemeldet(self.d.k.werte, satz) and not self._lies().get("verbunden")

    def _frag_anmeldung(self) -> None:
        """Vom ersten Auftrag zurück zu dieser Frage."""
        self._verlasse()
        self.schritt = "denken"
        self._betritt()

    def _an_denken(self) -> None:
        self.weg = self.mehr = ""
        self._phase("")
        if self._abgemeldet:
            self.stand, self.mehr = "problem", T("kennen.denken.wie_abgemeldet")
            self._sag(T("kennen.denken.abgemeldet"), zeig=True)
            return
        if not self.d.verbindung_fehlt():  # inzwischen eingerichtet, etwa in den Einstellungen
            self._weiter()
            return
        self._sag(T("kennen.denken.satz"))

    def _satz_denken(self, roh: str, t: str, mit_taste: bool) -> bool:
        if t in NEIN:
            self._ohne_denken()
            return True
        weg = next((w for muster, w in WEGE if muster.search(t)), "")
        if not weg or self._befehl:
            return False
        self.gehoert = roh
        self._verbinde(weg)
        return True

    def _ohne_denken(self) -> None:
        """Übersprungen: Dann geht nur, wofür es Claude nicht braucht."""
        self._davor = "" if self.nur else T("kennen.denken.ohne")
        if self.nur:
            self._ende("fertig")
            self.d.antwort(T("kennen.denken.ohne"))
        else:
            self._weiter()

    def _verbinde(self, weg: str) -> None:
        d = self.d
        self.weg, self.mehr, self.stand = weg, "", "wartet"
        if weg == "api":
            if d.api_bereit():
                self._verbunden()
                return
            self.phase, self.gang = "schluessel", self.gang + 1  # bei jedem Versuch neu: Darauf öffnet die App ihren Dialog (einrichten.js), hier kommt der Schlüssel nie vorbei
            if self.fenster is False:  # ohne Fenster kein Dialog: Es geht dafür wieder auf
                self.fenster = None
                leitung.sende("einstellungen")
            self._sag(T("kennen.denken.schluessel"), frage=False, zeig=True)
            return
        self._phase("prueft")
        self._zeige()
        if self._mit_faden:  # Claude Code und Ollama antworten manchmal erst nach Sekunden
            threading.Thread(target=texte.mitnehmen(self._sieh_nach), args=(weg, self.gang), daemon=True).start()
        else:
            self._sieh_nach(weg, self.gang)

    def _sieh_nach(self, weg: str, gang: int) -> None:
        from . import einrichten
        modell, gemeldet = str(self.d.k["gehirn"].get("lokal_modell") or "qwen2.5vl:3b"), []
        ui = type("Merkt", (), {"sage": staticmethod(gemeldet.append)})
        try:
            geht = einrichten.abo_einrichten(ui) if weg == "abo" else einrichten.lokal_einrichten(ui, modell=modell)
        except Exception as e:  # einstellungen.toml gesperrt
            geht = False
            gemeldet.append(repr(e)[:120])
            self.d.protokoll.schreibe("fehler_kennenlernen", grund=repr(e)[:200])
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            if self.gang != gang or self.schritt != "denken":  # inzwischen ging er weiter
                return
            if geht:
                self._verbunden()
                return
            self._phase("")
            warum = next((g for g in ("claude_fehlt", "claude_stumm", "ollama_aus", "ollama_modell") if T(f"kon.ein.{g}", modell=modell) in gemeldet), "")  # dieselbe Prüfung wie in der Konsole, hier in kurz
            self.stand, self.mehr = "problem", T(f"kennen.denken.wie_{warum}", modell=modell) if warum else " ".join(gemeldet)
            self._sag(T(f"kennen.denken.{'startet_nicht' if warum == 'claude_stumm' else f'fehlt_{weg}'}"), zeig=True)
            self._zeige()

    def _verbunden(self) -> None:
        d, weg = self.d, self.weg
        d.ohne_weg, self._abgemeldet = None, False
        if d.weg != weg:
            d.umschalten(weg)
        else:
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "weg", weg)
            d.vorwaermen()
        self._phase("da")
        self._gut(T("kennen.denken.gut"))

    def _takt_denken(self, jetzt: float) -> None:
        if self.phase == "schluessel" and self.stand != "gut" and jetzt - self._sah_nach >= NACHSEHEN_S:
            self._sah_nach = jetzt
            if self.d.api_bereit():
                self._verbunden()

    # -- 7. Der erste Auftrag geht den gewohnten Weg --------------------------------------------------------------------------------------------------------
    def _beispiele(self) -> list[str]:
        return T("kennen.auftrag.beispiele_ohne" if self._ohne_claude() else "kennen.auftrag.beispiele").split("|")

    def _bilder(self) -> str:
        weg = "" if self._ohne_claude() else getattr(self.d, "weg", "")
        return {"abo": "frueh", "api": "ja"}.get(weg, "")

    def _an_auftrag(self) -> None:
        self._phase("")
        if self._bilder() and not self._bilder_gesagt:  # einmal, bevor der erste Auftrag hinausgeht; der Schalter dazu steht daneben (einrichten.js)
            self._davor, self._bilder_gesagt = f"{self._davor} {T('kennen.auftrag.bilder')}".strip(), True
        self._sag(self._satz("auftrag.satz", taste=self._tastenname(), beispiel=self._beispiele()[0]))

    def _satz_auftrag(self, roh: str, t: str, mit_taste: bool) -> bool:
        self.gehoert, self._offen_bis, self.stand, self.satz = roh, 0.0, "wartet", ""
        self._phase("laeuft")
        self.d.alltag.letzte_art = "fertig"  # was davor schiefging, zählt hier nicht
        self._dann = (self.uhr() + 1.5, self._auftrag_fertig)
        self._zeige()
        return False

    def _auftrag_fertig(self) -> None:
        if self.d.alltag.letzte_art == "fertig":
            neu, self._eben_verbunden = self._eben_verbunden, False
            if self._ohne_claude():  # "So geht es mit allem" sagt er nur, wenn Claude schon einmal geantwortet hat
                self._gut(T("kennen.auftrag.einfach"), zeig=True)
            elif neu or self._lies().get("verbunden"):
                self._gut(T("kennen.auftrag.verbunden" if neu else "kennen.auftrag.gut"))
            elif self._noch_einer:
                self._gut(T("kennen.auftrag.offen"), zeig=True)
            else:  # Programme öffnet er selbst, das beweist nichts: Fehlt die Anmeldung, soll es sich hier zeigen und nicht erst danach
                self._noch_einer = True
                self._phase("")
                self._sag(T("kennen.auftrag.noch_einer"), zeig=True)
            return
        if self._abgemeldet:
            self._frag_anmeldung()
            return
        self._phase("")
        self.stand = "problem"
        self._sag(T("kennen.auftrag.fehler"), zeig=True)

    # -- 8. Anhalten: Er zählt, bis man ihn anhält --------------------------------------------------------------------------------------------------------------
    def _an_anhalten(self) -> None:
        self._zahl, self.stand, self.wie = 0, "wartet", ""
        self._phase("")
        self._sag(self._satz("anhalten.satz", stopp=self._tastenname("stopp")), frage=False, dann=self._zaehle)

    def _zaehle(self) -> None:
        self._phase("zaehlt")
        self._seit = self.uhr() - ZAHL_S
        self._zeige()

    def _takt_anhalten(self, jetzt: float) -> None:
        d = self.d
        if self.phase != "zaehlt" or d.mund.spricht.is_set() or jetzt - self._seit < (0.2 if self._hat_stimme() else ZAHL_S):
            return
        reihen = T("kennen.anhalten.zahlen").split("|")
        if self._zahl < len(reihen):
            self._seit = jetzt
            d._sprich(reihen[self._zahl])
            self._zahl += 1
        else:
            self._phase("nicht")
            self.stand = "problem"
            self._sag(T("kennen.anhalten.nicht"), zeig=True)

    def gestoppt(self, wie: str = "sag") -> None:
        """Vom Notstopp, bei jedem: Hier war er die Übung. In jedem anderen Schritt schweigt er einfach, das Fenster bleibt. wie: esc, pause, sag oder knopf."""
        if not self.laeuft:
            return
        with self._sperre:
            self._dann, self._offen_bis = None, 0.0
            if self.schritt == "anhalten" and self.stand != "gut":
                self._phase("")
                self.stand, self.wie, self.satz = "gut", wie, ""
                self._dann = (self.uhr() + 0.8, lambda: self._gut(T("kennen.anhalten.gut")))
            elif self.schritt == "auftrag" and self.phase == "laeuft":
                self._phase("")  # er darf gleich etwas anderes versuchen
            self._zeige()

    # -- 9. Was er nie tut, und eine Karte zum Üben: dieselbe, die auch im Ernst kommt -----------------------------------------------------------------------------
    def _an_nie(self) -> None:
        self._phase("")
        if not self._echte_karte():
            self._sag(self._satz("nie.satz"), frage=False, dann=self._uebungskarte)

    def _echte_karte(self) -> bool:
        """Steht noch eine da, oder läuft der Auftrag, der gleich eine zeigt? Dann wartet die Übung: "Das hier ist nur eine Übung" gälte sonst ihr, und ein Ja darauf schickte es wirklich ab."""
        if wartet := self.d.beschaeftigt() or self.d.freigabe.offen:
            self._dann = (self.uhr() + STILL_S, self._an_nie)
        return wartet

    def _uebungskarte(self) -> None:
        if self._echte_karte():
            return
        d, nr = self.d, self._nr
        self._phase("karte")
        self._zeige()
        gang = self.gang

        def karte():
            if not d.beschaeftigt():
                d.stopp.clear()  # von der Übung davor: Sonst ginge nach dem Stopp keine Karte mehr auf
            ja = d.freigabe.frage(T("aktion.abschicken"), T("kennen.nie.ziel"), T("kennen.nie.inhalt"), leicht=True)
            with self._sperre:
                if self._nr == nr and self.gang == gang and self.phase == "karte":
                    self._phase("")
                    if ja or d.freigabe.grund != "zeit":  # verfallen: Es ist niemand da, dann gibt es auch nichts zu loben
                        self._gut(T("kennen.nie.ja" if ja else "kennen.nie.nein"), zeig=ja)
                    self._zeige()
        threading.Thread(target=texte.mitnehmen(karte), daemon=True).start()

    # -- was hereinkommt: Sätze --------------------------------------------------------------------------------------------------------------------------------
    def fragt(self, text: str) -> bool:
        """Für "Hör frei zu" (Dirigent._fenster), solange er auf eine Antwort wartet: Gehört dieser Satz ohne Namen gleich hierher? Der Auftrag zum Ausprobieren nicht: Der geht durch dieselbe Entscheidung wie jeder
        andere (gemeint.py) und hat dann keine Rechte."""
        if not self.laeuft or self.d.beschaeftigt():
            return False
        t = norm(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text)
        return self.schritt != "auftrag" or t in WEITER | ZURUECK | UEBERSPRINGEN | SPAETER | NOCHMALS or GANZ_WEG.match(t) is not None

    def nimmt(self, b, text: str, mit_taste: bool, direkt: bool, frei: bool = False) -> bool:
        """Vom Alltag, vor allem anderen: Gilt dieser Satz dem Kennenlernen? False: Er geht seinen gewohnten Weg, und danach fragt er hier weiter. frei: ohne Namen gesagt, und er fühlte sich gemeint (wichtig.FREI): Das
        ist hier höchstens der Auftrag zum Ausprobieren, nie eine Antwort, die etwas umstellt."""
        if frei and self.schritt == "auftrag" and not self.d.beschaeftigt():
            with self._sperre, texte.in_sprache(texte.grundsprache()):
                return self._satz_auftrag(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text, norm(text), False)
        if not self.laeuft or not direkt:
            return False
        with self._sperre, texte.in_sprache(texte.grundsprache()):  # das ganze Gespräch in einer Sprache, auch wenn ein Wort nach der anderen klingt
            d = self.d
            if not self.laeuft or d.beschaeftigt():
                return False
            roh = ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text
            if self.schritt == "name" and self.phase == "rufen":
                roh = text
            t, self._befehl = norm(roh), b.art not in ("frei", "leer", "name")
            hallo = self.schritt == "hallo"
            if hallo and (sp := sprachwahl.klar(roh)) and sp != texte.grundsprache():  # er antwortet auf Englisch: dann alles
                self._sprache(sp)
                return self.nimmt(b, text, mit_taste, direkt)
            if not hallo and t in WEITER:
                self._weiter_gesagt()
            elif GANZ_WEG.match(t) or t in SPAETER or hallo and t in NEIN:
                self._spaeter()
            elif t in ZURUECK:
                self._geh(-1)
            elif t in UEBERSPRINGEN:
                self._weiter_gesagt()
            elif t in NOCHMALS and not (self.schritt == "auftrag" and self.phase):
                self._frag_nochmals()
            elif not getattr(self, f"_satz_{self.schritt}", lambda *a: False)(roh, t, mit_taste):
                if not (mit_taste or getattr(d, "_mit_weckwort", False)):  # im Zimmer wird geredet
                    d.protokoll.schreibe("ignoriert", grund="keine Antwort auf das Kennenlernen")
                    return True
                if self.schritt != "auftrag":  # er will etwas anderes: zuerst das, dann hier weiter
                    self._dann, self._offen_bis = (self.uhr() + 1.5, self._frag_nochmals), 0.0
                return False
            self._zeige()
            return True

    def _weiter_gesagt(self) -> None:
        """"Weiter" oder "Überspringen", gesagt oder geklickt."""
        if self.schritt == "denken" and self.stand != "gut" and self._ohne_claude():
            self._ohne_denken()
        else:
            self._weiter()

    def _spaeter(self) -> None:
        self._ende("spaeter")
        self.d.antwort(T("kennen.denken.ohne" if self.nur else "kennen.spaeter"))

    def _sprache(self, sprache: str) -> None:
        self.d.sprache(sprache)
        self._stimmen = None  # jede Sprache hat ihre eigenen

    # -- was hereinkommt: Klicks -------------------------------------------------------------------------------------------------------------------------------
    def aus_app(self, nachricht: dict) -> bool:
        """Eine Nachricht des App-Fensters: {"art": "tu", "was": "einrichten", "tat", "wert", "feld", "gang"}, siehe klick(), oder {"art": "schritt", "von", "nach"}. False: Sie gehört nicht zum
        ersten Start und geht ihren gewohnten Weg."""
        art, was = nachricht.get("art"), nachricht.get("was")
        if art == "schritt":
            reihe, nach, von = list(SCHRITTE), nachricht.get("nach"), nachricht.get("von")
            if von != self.schritt:  # er ist schon weiter: Die Seite bekommt den Stand nochmals
                self._nochmals_zeigen()
            else:
                self.klick({"tat": "zurueck" if nach in reihe and von in reihe and reihe.index(nach) < reihe.index(von) else "weiter"})
            return True
        if art == "tu" and was == "einrichten":
            self.klick(nachricht)
            return True
        return False

    def _sieht(self, da: bool) -> None:
        """Zeigt das Fenster den Schritt gerade?"""
        if not self.laeuft:
            return
        with self._sperre:
            war, self.fenster = self.fenster, da
            self._weg_seit = 0.0 if da else self._weg_seit or (self.uhr() if war else 0.0)
            if da and not war:
                self._nochmals_zeigen()

    def _nochmals_zeigen(self) -> None:
        with self._sperre:
            self._zuletzt = None
            self._zeige()

    def _ohne_fenster(self) -> None:
        """Das Fenster ging zu: Es geht mit der Stimme allein weiter. Kann er nicht hören, ist hier Schluss."""
        self.d.protokoll.schreibe("kennenlernen", was="ohne_fenster", schritt=self.schritt)
        if self.grund in ("kein_mikrofon", "gesperrt"):
            self._spaeter()
        elif self._hoert_wohl() and not self._dann and self.stand != "gut" and self.phase not in ("laeuft", "zaehlt", "karte", "prueft", "schluessel"):  # sonst ist er mitten in etwas; und lädt es noch, fragt bereit()
            self.d.mund.still()
            self._davor = T("kennen.ohne_fenster")
            self._frag_nochmals()

    def klick(self, was: dict) -> None:
        """Wie der gesprochene Satz. tat: weiter, zurueck, spaeter, nochmals, sprache, taste, abbrechen, klemmt, einstellung, anhalten, nein, neu (von vorn, aus dem Menü), und mit wert: wahl (Name, "du",
        eine Stimme, ein Aussehen, ein Weg zu Claude, ein Beispiel), probe (eine Stimme hören). feld: was im Textfeld steht. gang: zu welchem Stand der Klick gehört.
        Dazu "da" und "fort": Die Seite zeigt den Schritt, oder das Fenster ging zu, oder der Nutzer ist anderswo darin."""
        tat, wert, feld = str(was.get("tat") or ""), str(was.get("wert") or "").strip(), was.get("feld")
        if tat in ("da", "fort"):
            self._sieht(tat == "da")
            return
        if tat == "neu":
            if self.laeuft:  # "Einrichten" im Menü, und er ist schon dabei: das Fenster wieder zeigen
                self._sieht(True)
            else:
                self.start()
            return
        if not self.laeuft or was.get("gang", self.gang) != self.gang:  # ein altes Fenster, oder das Gespräch war schneller als der Klick
            self._nochmals_zeigen()
            return
        self._sieht(True)
        d = self.d
        if tat == "anhalten":  # nie unter der Sperre: Der Notstopp ruft zurück (gestoppt)
            d.stopptaste()
            return
        if tat == "wahl" and self.schritt == "auftrag":  # wie gesagt, also auch die Sperre des Satzes: in einem eigenen Faden, ohne die hier
            if self.phase != "laeuft" and wert.isdigit() and 1 <= int(wert) <= len(b := self._beispiele_jetzt()):
                threading.Thread(target=d.satz, args=(b[int(wert) - 1], True), daemon=True).start()
            return
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            if not self.laeuft or was.get("gang", self.gang) != self.gang:
                return
            if tat == "weiter":
                self._weiter_geklickt(feld)
            elif tat == "zurueck":
                self._geh(-1)
            elif tat == "spaeter":
                self._spaeter()
            elif tat == "nochmals":
                d.mund.still()
                self._frag_nochmals()
            elif tat == "nein" and self.phase == "karte":
                d.freigabe_post.put(("nein", True, 0.0))
            elif tat == "sprache":
                self._sprache("de" if texte.grundsprache() == "en" else "en")
                d.mund.still()
                self._gegruesst = False
                with texte.in_sprache(texte.grundsprache()):
                    self._frag_nochmals()
            elif tat == "taste" and self.schritt == "hallo":
                d.mund.still()
                self._andere_taste()
            elif tat == "abbrechen" and self.phase == "taste":
                d.mund.still()
                self._frag_nochmals()
            elif tat == "klemmt" and self.schritt == "hallo" and self._hoert_wohl():  # "Es tut sich nichts"
                d.mund.still()
                self._klemmt("stumm" if getattr(d.ohr, "taub", lambda: False)() else "keine_taste")
            elif tat == "einstellung":
                oeffne_mikrofon_einstellung(d)
            elif tat == "probe" and self.schritt == "stimme":
                if self._spielt == int(wert or 0):  # "Genug"
                    d.mund.still()
                    self._spielt = 0
                elif wert.isdigit() and 1 <= int(wert) <= len(self._stimmen or ()):
                    self._spiele([int(wert)])
                    self._spielt = int(wert)  # gleich, nicht erst, wenn Ton kommt
            elif tat == "wahl" and wert:
                self._gewaehlt(wert, feld)
            self._zeige()

    def _beispiele_jetzt(self) -> list[str]:
        with texte.in_sprache(texte.grundsprache()):
            return self._beispiele()

    def _weiter_geklickt(self, feld) -> None:
        """Weiter oder Enter: Was neu im Feld steht, gilt zuerst."""
        feld = " ".join(feld.split()) if isinstance(feld, str) else None
        if self.schritt == "name" and feld and self.phase != "rufen" and self.stand != "gut" and feld.lower() != self._ich().lower():
            self.d.mund.still()
            self._heisse(feld, feld.lower() == self.vorschlag.lower())
        elif self.schritt == "anrede" and feld is not None and self.stand != "gut" and feld != namen.nutzer(self.d.k.werte):
            self.d.mund.still()
            if not feld:  # wieder ohne Namen
                namen._merke(self.d, "nutzer", "name", "")
            self._spricht_an(feld, "", reicht=True)
        else:
            self._weiter_gesagt()

    def _gewaehlt(self, wert: str, feld=None) -> None:
        d = self.d
        d.mund.still()
        if self.schritt == "name":
            self._heisse(wert.lstrip("!"), wert.startswith("!"))
        elif self.schritt == "anrede" and wert in ("du", "sie"):
            feld = " ".join(feld.split()) if isinstance(feld, str) else ""
            self._spricht_an(feld if feld != namen.nutzer(d.k.werte) else "", wert)
        elif self.schritt == "stimme" and wert.isdigit() and 1 <= int(wert) <= len(self._stimmen or ()):
            self._nimm_stimme(int(wert))
        elif self.schritt == "aussehen" and wert in konfigmodul.AUSSEHEN:
            self._ton(wert)
        elif self.schritt == "denken" and wert in ("abo", "api", "lokal") and self.stand != "gut":
            self._verbinde(wert)

    # -- was das Mikrofon meldet ------------------------------------------------------------------------------------------------------------------------
    def ohne_mikrofon(self, grund: str) -> bool:
        """Beim Start: keines da ("kein_mikrofon"), oder Windows sperrt es ("gesperrt"). True: Das Kennenlernen läuft und sagt es, er soll weiter darauf warten."""
        if not self.laeuft:
            return False
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            neu, self.grund = self.grund != grund, grund
            if neu and self.schritt == "hallo":
                self._klemmt(grund)
        return True

    def bereit(self) -> None:
        """Das Ohr hört jetzt: Wartete der Schritt darauf, geht er los. Ohne Fenster konnte bisher niemand antworten: dann fragt er nochmals."""
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            wartete, self.grund = self.grund in ("laedt", "kein_mikrofon", "gesperrt"), ""
            if wartete and self.schritt == "hallo":
                self._betritt()
            elif wartete and self.laeuft and self.fenster is False and not self.phase and self.stand != "gut":
                self._frag_nochmals()
            if self.laeuft:
                self._zeige()

    def still(self) -> None:
        """Vom Ohr: Die Taste war gehalten, und das Mikrofon lieferte nur Stille."""
        if self.schritt == "hallo" and self.stand != "gut":
            with self._sperre, texte.in_sprache(texte.grundsprache()):
                self._taste_los = 0.0
                if self.grund != "stumm" or self.uhr() - self._seit > WIEDER_S:
                    self._klemmt("stumm")

    def undeutlich(self) -> bool:
        """Vom Ohr: Mit der Taste kam ein Ton, aber kein Wort. True: Er sagt es hier."""
        if self.schritt != "hallo" or self.stand == "gut":
            return False
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            self._taste_los = 0.0
            if self.grund != "undeutlich" or self.uhr() - self._seit > WIEDER_S:
                self._klemmt("undeutlich")
        return True

    # -- der Faden --------------------------------------------------------------------------------------------------------------------------------------
    def _schleife(self, nr: int) -> None:
        while self.laeuft and self._nr == nr:
            time.sleep(TAKT_S)
            try:
                self.takt()
            except Exception as e:  # ein Fehler in einem Schritt darf ihn nicht festhalten
                self.d.protokoll.schreibe("fehler_kennenlernen", schritt=self.schritt, grund=repr(e)[:200])
                self._dann = None

    def takt(self) -> None:
        with self._sperre, texte.in_sprache(texte.grundsprache()):
            if not self.laeuft:
                return
            d, jetzt = self.d, self.uhr()
            still = not d.mund.spricht.is_set()
            if self._weg_seit and jetzt - self._weg_seit >= FENSTER_WEG_S:
                self._weg_seit = 0.0
                self._ohne_fenster()
            elif self._dann is not None and still and not d.beschaeftigt() and jetzt >= self._dann[0]:
                (_, tu), self._dann = self._dann, None
                tu()
            elif tu := getattr(self, f"_takt_{self.schritt}", None):
                if not still:
                    self._seit = max(self._seit, jetzt) if self.phase != "zaehlt" else self._seit  # die Zeit zum Antworten beginnt erst, wenn er schweigt
                tu(jetzt)
            if not self.laeuft:
                return
            if not still:
                self._seit = max(self._seit, jetzt) if self.phase != "zaehlt" else self._seit
                self._offen_bis = self._offen_bis and max(self._offen_bis, jetzt + OFFEN_S)
            elif self.fenster is False and self._dann is None and not d.beschaeftigt() and self._hoert_wohl() and self.phase not in ("zaehlt", "karte") and jetzt - self._seit > ALLEIN_S:  # er schloss das Fenster und sagt nichts: Dann wollte er jetzt nicht
                self._ende("spaeter")
                return
            if still and jetzt < self._offen_bis and not d.beschaeftigt() and self._hoert_wohl() and d._ohr_soll():
                d._wach_bis = max(getattr(d, "_wach_bis", 0), jetzt + 1.0)  # er hört ohne Taste zu, und die Figur zeigt es
                d.figur.wach(1.0)
            self._zeige()


def wunschname(roh: str) -> str:
    """"Vielleicht Nova", "Nova, bitte" heissen "Nova". Leer, wenn es kein Name sein kann ("Öffne Word", "Keine Ahnung")."""
    kurz = re.sub(r"[\s,]+(?:bitte|please)$", "", VORSCHLAG.sub("", roh).strip(" .!,?"), flags=re.I)
    return kurz if 1 <= len(kurz.split()) <= 2 and not (" " in kurz and norm(kurz).split()[0] in namen._nie()) else ""


def verstehe_anrede(roh: str) -> tuple[str, str]:
    """(Name, "du" oder "sie" oder "") aus der Antwort auf "Und wie heissen Sie?": "Alex", "Ich bin Alex, und du", "Sag du zu mir". Beide leer: etwas anderes."""
    name = form = ""
    for teil in re.split(r"\s*(?:[,.;!]|\bund\b|\band\b)\s*", roh.strip()):
        if not teil:
            continue
        gesagt = namen.verstanden(teil, norm(teil))
        if gesagt and gesagt[0] != "dich":
            name, form = (gesagt[1], form) if gesagt[0] == "mich" else (name, gesagt[1])
            continue
        if m := _FORM.search(teil):
            form, teil = "du" if m["f"].lower().startswith("du") else "sie", teil[:m.start()]
        rest = _ICH_BIN.sub("", teil).strip()
        worte = norm(rest).split()
        if not worte or worte[0] in ("ja", "gern", "gerne", "bitte", "yes", "please", "danke") or all(w in _HOEFLICH for w in worte):  # "Hallo, ich bin Alex"
            continue
        if name or gesagt or len(worte) > 3 or not all(w.isalpha() for w in worte) or len(worte) > 1 and any(w in namen._nie() for w in worte):
            return "", ""
        name = rest
    return name, form


def oeffne_mikrofon_einstellung(d) -> None:
    """Die Seite von Windows, auf der man Programmen das Mikrofon erlaubt. Nur auf einen Klick des Nutzers."""
    import os
    try:
        os.startfile("ms-settings:privacy-microphone")  # noqa: S606, eine feste Adresse
    except (AttributeError, OSError) as e:  # kein Windows, oder die Seite heisst dort anders
        d.protokoll.schreibe("fehler_kennenlernen", grund=repr(e)[:200])
