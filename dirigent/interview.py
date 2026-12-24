"""Üben im Gespräch: "Spiel den Interviewer für mein Gespräch bei ...", "Frag mich zu ... ab".

Kein Modus und kein fester Satz. Claude erkennt den Wunsch und ruft `gespraech` auf, einmal je Frage: Das Werkzeug stellt sie, wartet, bis der Nutzer wirklich
ausgeredet hat, und gibt Claude seine Worte zurück. So kennt Claude das ganze Gespräch, hakt nach, und jede andere Bitte dazwischen ("Mach die Musik leiser")
landet bei ihm wie sonst auch. "Danke, das reicht" führt zur Rückmeldung, "Stopp" beendet sofort und ohne ein Wort.

Wann ist eine Antwort zu Ende? Das Ohr schneidet einen Satz schon nach rund einer Sekunde Stille. Wer überlegt, macht längere Pausen; darum sammelt das Gespräch
die Stücke, bis nach dem letzten Wort lange genug Ruhe ist: länger, wenn der Satz offen endet ("und dann ..."), sehr lang nach "Moment, ich überlege", kurz, wenn
er die Sprechtaste loslässt. Redet er weiter, während Claude schon überlegt, geht das vor: Die Frage, die nicht mehr passt, wird nicht gestellt.

Eine Programmieraufgabe (art "aufgabe") ist dasselbe Gespräch, nur löst er sie im Editor oder auf der Seite, die er offen hat: Minutenlang still sein heisst da nicht, dass er weg ist. Claude
bekommt zu jedem Satz von ihm, und sonst alle anderthalb Minuten, ein Bild und sieht, wie weit er ist. "Fertig" gilt der Aufgabe, nicht dem Gespräch.
"""
from __future__ import annotations

import difflib
import queue
import re
import time

from .fuehrung import fuehrwort
from .ohr import OFFEN_AM_ENDE
from .weiche import norm

ARTEN = ("gespraech", "abfragen", "aufgabe")
BLICK_S = 0.03
# So lange still nach seinem letzten Wort, dann bekommt Claude die Antwort. Zu Ende sein muss sie da noch nicht: Bis die nächste Frage kommt, vergehen weitere zwei
# Sekunden (am 23.12. mit Opus 5.6 gemessen: 1.7 bis 2.3 s), und redet er darin weiter, wird sie nicht gestellt. Eine Pause von gut drei Sekunden stört also nie
RUHE = {"gespraech": 1.6, "abfragen": 1.2, "aufgabe": 2.5}  # an einer Aufgabe denkt er laut
RUHE_OFFEN_S = 5.0  # der Satz geht wohl weiter ("weil", "und dann, äh"), oder es kam erst ein halber
RUHE_DENKT_S = 25.0  # er sagte, dass er überlegt
RUHE_TASTE_S = 0.6  # die Sprechtaste losgelassen: Er ist fertig, ausser er drückt gleich nochmals
SCHWEIGT_S = 45.0  # auf eine Frage kam so lange gar nichts
STILL_S = 90.0  # er löst still eine Aufgabe: Dann sieht Claude einmal nach, wie weit er ist
STILL_MAL = 10  # so oft hintereinander, das ist eine Viertelstunde ohne ein Wort: Dann ist er wohl weg
HOECHSTENS_S = 210.0  # länger hält ein Aufruf nicht: Claude Code bricht eine Verbindung ohne Antwort nach fünf Minuten ab
MITSCHRIFT_MAX = 3000  # Zeichen vom Gespräch, die Claude beim nächsten Auftrag noch kennt ("Wie war ich?", "Noch so eine Frage")

_DENKT = re.compile(r"^(?:(?:hm+|ähm?|also|ja also|tja|naja|na ja|nun ja|ok|okay|gut|gute frage|das ist eine gute frage|puh|well|so|good question|that s a good question)\s*)*(?:(?:warte?|moment|sekunde|augenblick)(?: (?:mal|kurz|schnell|rasch|bitte|noch))*|(?:einen?|kleinen) (?:moment|augenblick)(?: bitte)?|"
                    r"(?:lass|lassen sie) mich (?:mal |kurz |schnell |erst |noch |bitte )*(?:überlegen|nachdenken)|(?:(?:da |das )?muss ich|ich muss)(?: da| darüber)? (?:mal |kurz |schnell |erst |noch )*(?:überlegen|nachdenken)|"
                    r"ich (?:überlege?|denke? nach)(?: (?:mal|kurz|schnell|gerade|noch))*|(?:gib|geben sie) mir (?:mal |kurz |bitte |noch )*(?:eine?n?|ne?n?) (?:kurzen? |kleinen? )?(?:sekunde|moment|augenblick|minute)|"
                    r"let me think(?: (?:about (?:that|it)|for a (?:second|moment)))?|give me a (?:second|moment|minute)|(?:one|just a) (?:moment|second)|hold on)?(?: (?:ich überlege|lass mich überlegen|let me think))?$")
_GENUG = re.compile(r"^(?:(?:ok|okay|gut|super|so|ja|alles klar|vielen|danke?|dankeschön|thanks|thank you|great|alright|yes) )*(?:das (?:reicht|genügt|war s|wars)|(?:es|jetzt) reicht|genug(?: (?:für heute|geübt|gefragt))?|(?:wir )?(?:hören|machen) (?:wir )?(?:hier )?(?:auf|schluss)|schluss(?: für heute)?|"
                    r"ich (?:möchte|will|mag) (?:jetzt )?(?:aufhören|nicht mehr)|(?:beende|beenden wir) das (?:gespräch|interview|abfragen)|that s (?:enough|it|all)|i m done|let s stop(?: here)?|end the interview)"
                    r"(?: (?:für heute|jetzt|danke|schon|so|vielen dank|thanks|thank you|for today|for now))*$")

_FERTIG = re.compile(r"^(?!.*\b(?:reicht|genügt|genug|enough|aufhören|schluss|gespräch|interview|heute|today)\b).*\b(?:das war s|das wars|i m done|that s (?:it|all)|fertig|done)\b")  # an einer Aufgabe heisst es: gelöst

# So redet, wer üben will. Danach geht jeder Satz im Zimmer an Claude, auch ohne Namen und ohne Taste: Damit beginnt er nie von sich aus, etwa weil es auf einer Seite steht
_UEBEN = re.compile(r"\b(?:üb(?:e|en|st|t|ung\w*)|abfrag\w*|\w*interview\w*|\w*gespräch\w*|rollenspiel\w*|\w*prüfung\w*|quiz\w*|vokabel\w*|trainier\w*|simulier\w*|spiel\w*\s+(?:(?:mal|bitte|du|doch|jetzt)\s+)*(?:den|die|eine?n?|mir|mit|wir)|lern\w*|repetier\w*|bewerb\w*|mündlich\w*|telefonat\w*|verhandl\w*|"
                    r"(?:coding|programmier|programming|algorithm\w*|leet\s?code|code)[\s-]*(?:frage|aufgabe|rätsel|übung|question|problem|challenge|task|exercise|puzzle)\w*|"
                    r"practi[cs]\w*|rehears\w*|role\s?play\w*|pretend|mock|exam\w*|vocab\w*|learn\w*|play\s+(?:the|an?)|drill)\b|\b(?:frag\w*|test\w*|hör\w*|prüf\w*)\s+(?:(?:du|mal|bitte)\s+)*mich\b|\bfragen?\b.*\bab\b|\bmir\b.*\bfragen\b|\b(?:ask|test)\s+me\b", re.I)

WEITER = " Weiter mit `gespraech`. War das keine Antwort, sondern eine Bitte oder Frage an Sie, erledigen Sie zuerst die und stellen danach Ihre Frage nochmals."
RUECKMELDUNG = ("Jetzt Ihre Rückmeldung, als Ihr Schlusssatz ohne weiteres Werkzeug, gesprochen und höchstens rund 120 Wörter: zwei Dinge, die gut waren, zwei, die besser gehen, je an seinen eigenen Worten gezeigt, und zu seiner "
                "schwächsten Antwort ein Beispiel, wie sie stärker klingt. Ehrlich, auch wenn es nicht gut war, und nichts erfinden, was er nicht gesagt hat.")
ERGEBNIS_ABFRAGEN = "Jetzt als Ihr Schlusssatz ohne weiteres Werkzeug, gesprochen und kurz: wie viel stimmte, was schon sitzt, und was er nochmals ansehen soll, mit der richtigen Antwort dazu. Ehrlich."
ARBEITET = ("Er arbeitet still, seit {s} Sekunden. Das Bild zeigt, wie weit er ist. Kommt er voran, kein Wort: `gespraech` mit leerem satz und art aufgabe. Steckt er fest oder sieht es fertig aus, eine kurze Frage: nach seinem Gedanken, "
            "der Laufzeit oder einem Randfall.")
AN_DER_AUFGABE = (" Das Bild zeigt, was er bisher hat. Denkt er nur laut: `gespraech` mit leerem satz und art aufgabe. Sonst gehen Sie kurz darauf ein und fragen nach Gedanke, Laufzeit oder Randfall; steckt er fest, ein kleiner Hinweis, nie die "
                  "Lösung. Ist sie gelöst und besprochen, die nächste Frage (art gespraech) oder Ihre Rückmeldung.")
JETZT_AUFGABE = " Gehört Programmieren zu dieser Stelle, kommt jetzt die Programmieraufgabe (art aufgabe)."  # sonst hakte Claude lieber noch einmal nach, und sie kam nie
AUFGABE_NACH = 3  # nach so vielen Antworten
ZUR_AUFGABE = " Zur Programmieraufgabe dazu: ob seine Lösung stimmt, soweit Sie sie sahen, ihre Laufzeit und welcher Randfall fehlt; jetzt dürfen Sie sagen, wie es besser ginge."
GENUG = "Der Nutzer möchte aufhören: «{text}». {rueck}"
NICHTS = ("Seit {s} Sekunden sagt er nichts. Er überlegt wohl noch oder kommt nicht weiter: Helfen Sie mit einem kleinen Hinweis oder einer einfacheren Frage, mit `gespraech`.",
          "Wieder keine Antwort, er ist wohl weg. Nicht nochmals fragen. Sagen Sie in einem Satz, dass es weitergeht, wann immer er mag.")
DAZU = "Bevor Ihre Frage kam, redete er noch weiter, sie wurde nicht gestellt. Er sagte noch: «{text}».{weiter}"
REDET_NOCH = "Er antwortet noch und hat nur Luft geholt. Bis hierher: «{text}». Rufen Sie `gespraech` mit leerem satz auf, dann hören Sie den Rest."


def will_aufhoeren(text: str) -> bool:
    """"Danke, das reicht", allein oder gleich hinter einer Antwort. Dahinter nur, wenn es nicht noch zu ihr gehören kann ("Das war's.")."""
    t = norm(re.sub(r"[’']", " ", text))
    *davor, letzter = re.split(r"(?<=[.!?])\s+", text.strip())
    return bool(_GENUG.match(t)) or fuehrwort(text) == "schluss" or bool(davor and re.search(r"\b(?:danke|thanks|thank you|aufhören|beenden|end)\b", letzter, re.I)) and will_aufhoeren(letzter)


def will_ueben(text: str) -> bool:
    """"Spiel den Interviewer", "Frag mich ab", "Ich habe morgen ein Vorstellungsgespräch"."""
    return bool(_UEBEN.search(text))


def denkt_nach(text: str) -> bool:
    """"Moment, ich überlege", "Gute Frage": noch keine Antwort."""
    return bool(_DENKT.match(norm(re.sub(r"[’']", " ", text))))


def ohne_eigenes(text: str, gesagt: str) -> str:
    """Antwortet er gleich in die letzten Worte der Frage hinein, steht über Lautsprecher deren Ende vorn in seinem Satz ("... bei uns? Ja, also ich ..."): weg damit."""
    teile, frage = text.split(), norm(gesagt).split()
    for n in range(min(len(teile) - 1, len(frage)), 1, -1):
        if difflib.SequenceMatcher(None, norm(" ".join(teile[:n])), " ".join(frage[-n:]), False).ratio() > 0.8:
            return " ".join(teile[n:])
    return "" if len(teile) > 1 and norm(text) in norm(gesagt) else text


class Angehalten(Exception):
    """Notstopp während des Gesprächs."""


class Gespraech:
    """sende: an die Bühne, mund: die Stimme, stopp: der Notstopp."""

    def __init__(self, sende, mund, stopp, protokoll=None, uhr=time.monotonic, schlafe=time.sleep):
        self.sende, self.mund, self.stopp, self.protokoll, self.uhr, self.schlafe = sende, mund, stopp, protokoll, uhr, schlafe
        self.redet = lambda: False  # vom Hauptprogramm: Spricht er gerade, oder wird sein Satz noch erkannt?
        self.ohr_offen = lambda: True  # vom Hauptprogramm: Hört das Ohr ohne Taste zu? Sonst sagt er, dass es dafür die Taste braucht
        self.hinweis_taste = lambda: ""
        self._neu()

    def _neu(self) -> None:
        self.an = self.wartet = False  # an: Ein Gespräch läuft. wartet: Die Frage ist gestellt, er ist dran
        self.verlauf: list[tuple[str, str]] = []  # (was Morph sagte, was er antwortete)
        self._post: queue.Queue = queue.Queue()  # (Satzende, Satz, mit Taste, sicher an ihn)
        self._satz, self._art, self._stumm, self._nochmal = "", ARTEN[0], 0, False
        self._still, self._aufgabe = 0, False  # wie oft er hintereinander still an einer Aufgabe sass; ob es eine gab

    def neuer_auftrag(self) -> None:
        self._neu()

    def ende(self) -> None:
        self.an = self.wartet = False

    def mitschrift(self) -> str:
        """Was davon im Verlauf bleibt, damit Claude auch danach noch weiss, worum es ging."""
        text = "\n".join(f"Sie: {f} Er: {a}" for f, a in self.verlauf)
        return "" if not text else "Aus dem Gespräch:\n" + (text if len(text) <= MITSCHRIFT_MAX else "…" + text[-MITSCHRIFT_MAX:])

    # -- vom Ohr ----------------------------------------------------------------------------------------------------------------------------
    def hoert(self, text: str, mit_taste: bool, direkt: bool = True, wann: float | None = None, nah: bool = False) -> None:
        """Ein Satz des Nutzers, während das Gespräch läuft. direkt: mit Taste oder mit Morphs Namen. nah: Er begann gleich nach oder in Morphs letzten Worten."""
        text = (ohne_eigenes(text, self._satz) if nah else text).strip()
        if self.wartet and self._satz and fuehrwort(text) == "nochmal":
            self._nochmal = True
        elif text:
            self._post.put((self.uhr() if wann is None else wann, text, mit_taste, direkt))

    def ungehoert(self) -> list[tuple[str, bool]]:
        """Was er Morph noch sagte, als das Gespräch schon zu Ende ging: Das ist ein Auftrag wie jeder andere."""
        aus = []
        while not self._post.empty():
            _, text, taste, direkt = self._post.get_nowait()
            if direkt and not will_aufhoeren(text):
                aus.append((text, taste))
        return aus

    # -- eine Frage -------------------------------------------------------------------------------------------------------------------------
    def frage(self, satz: str, art: str = "gespraech") -> str:
        """Stellt die Frage und wartet auf die ganze Antwort. Gibt, was Claude wissen muss."""
        satz, erste, self.an, self._art = " ".join(satz.split()), not self.verlauf and not self.an, True, art
        self._aufgabe = self._aufgabe or art == "aufgabe"
        if satz:
            vorher = self._satz
            if erste or not (text := self._rest(art)):
                self._satz = satz
                gesagt = self._sprich(satz if not erste or self.ohr_offen() else f"{satz} {self.hinweis_taste()}".strip())
                text = "" if gesagt else self._rest(art)
            if text:  # er war noch gar nicht fertig
                self._satz = vorher
                self._merke("", text)
                return self._ergebnis(text, "", DAZU)
        beginn, self.wartet = self.uhr(), True
        try:
            text, wie = self._antwort(beginn, art)
        finally:
            self.wartet = False
        self._merke(satz, text)
        if self.protokoll is not None:  # nie, was er sagte
            self.protokoll.schreibe("gespraech", nr=len(self.verlauf), woerter=len(text.split()), sekunden=round(self.uhr() - beginn, 1), wie=wie or "antwort")
        return self._ergebnis(text, wie)

    def _rest(self, art: str) -> str:
        """Was er noch sagte, seit seine Antwort zu Ende schien."""
        return self._antwort(self.uhr(), art, nur_rest=True)[0] if self.redet() or not self._post.empty() else ""

    def _merke(self, satz: str, text: str) -> None:
        if not satz and self.verlauf:
            f, a = self.verlauf[-1]
            self.verlauf[-1] = (f, f"{a} {text}".strip())
        else:
            self.verlauf.append((satz, text))

    def _ergebnis(self, text: str, wie: str, vorlage: str = "Der Nutzer antwortet: «{text}».{weiter}") -> str:
        if not text and self._art == "aufgabe" and self._still + 1 < STILL_MAL:
            self._still += 1
            return ARBEITET.format(s=round(STILL_S))
        if not text:
            self._stumm = 2 if self._art == "aufgabe" else self._stumm + 1
            if self._stumm > 1:
                self.ende()
            return NICHTS[min(self._stumm, 2) - 1].format(s=round(SCHWEIGT_S))
        self._stumm = self._still = 0
        if self._schluss(text):
            self.ende()
            return GENUG.format(text=text, rueck=ERGEBNIS_ABFRAGEN if self._art == "abfragen" else RUECKMELDUNG + (ZUR_AUFGABE if self._aufgabe else ""))
        jetzt = JETZT_AUFGABE if self._art == "gespraech" and not self._aufgabe and len(self.verlauf) == AUFGABE_NACH else ""
        return REDET_NOCH.format(text=text) if wie == "redet noch" else vorlage.format(text=text, weiter=AN_DER_AUFGABE if self._art == "aufgabe" else WEITER + jetzt)

    def _schluss(self, text: str) -> bool:
        """Will er aufhören? An einer Aufgabe heisst "Fertig" oder "I'm done", dass er sie gelöst hat."""
        return will_aufhoeren(text) and not (self._art == "aufgabe" and _FERTIG.search(norm(re.sub(r"[’']", " ", text))))

    def _sprich(self, satz: str) -> bool:
        """False: Er redete noch weiter, bevor ein Wort davon zu hören war, die Frage passt nicht mehr."""
        zeige = lambda _="": self.sende({"art": "sage", "text": satz, "haelt": True})  # noqa: E731  bleibt stehen, solange er antwortet
        m = self.mund
        laut = getattr(m, "an", True) and not getattr(m, "stumm", False)
        if laut and getattr(m, "zeigt_mit", False):
            m.sage(satz, zeige=zeige)
        else:
            zeige()
            if laut:
                m.sage(satz)
        spricht, toent, begonnen = getattr(m, "spricht", None), getattr(m, "toent", None), False
        while laut and spricht is not None and spricht.is_set():  # drückt er die Taste oder ruft er ihn, schweigt die Stimme von selbst (Dirigent.verstummen)
            self._halt()
            begonnen = begonnen or toent is not None and toent.is_set()
            if getattr(m, "wartet", False) and not self._post.empty():  # sie wartete noch, weil er redete
                m.still()
                return begonnen
            self.schlafe(BLICK_S)
        return True

    def _halt(self) -> None:
        if self.stopp.is_set():
            self.ende()
            raise Angehalten

    def _antwort(self, beginn: float, art: str, nur_rest: bool = False) -> tuple[str, str]:
        """(seine ganze Antwort, wie es endete: "", "nichts" oder "redet noch"). nur_rest: Er sagte vorhin schon etwas, vielleicht kommt nichts mehr."""
        teile = []
        while True:
            self._halt()
            if self._nochmal:
                self._nochmal = False
                self._sprich(self._satz)
                beginn = self.uhr()
            try:
                teile.append(self._post.get_nowait())
                continue
            except queue.Empty:
                pass
            jetzt, redet = self.uhr(), self.redet()
            if jetzt - beginn > HOECHSTENS_S:
                return (self._text(teile), "redet noch") if teile else ("", "nichts")
            if not redet:
                if teile and jetzt - teile[-1][0] > self._ruhe(teile, art):
                    return self._text(teile), ""
                if not teile and (nur_rest or jetzt - beginn > (STILL_S if art == "aufgabe" else SCHWEIGT_S)):
                    return "", "nichts"
            self.schlafe(BLICK_S)

    @staticmethod
    def _text(teile: list) -> str:
        return " ".join(t for _, t, *_ in teile)

    def _ruhe(self, teile: list, art: str) -> float:
        """So lange muss es nach seinem letzten Wort still sein, damit die Antwort zu Ende ist."""
        _, letzter, taste, _ = teile[-1]
        if self._schluss(letzter) or taste and not denkt_nach(letzter):
            return RUHE_TASTE_S
        if denkt_nach(letzter):
            return RUHE_DENKT_S
        w = norm(letzter).split()
        if w and w[-1] in OFFEN_AM_ENDE or letzter.rstrip().endswith((",", "-", "–", "…", "...", ":")):
            return RUHE_OFFEN_S
        return RUHE.get(art, RUHE["gespraech"])
