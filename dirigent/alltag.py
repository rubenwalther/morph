"""Was zwischen den Aufträgen stört: Sätze, die während der Arbeit verloren gingen, ein "ja", das niemand annahm, Fragen nach Morph selbst.

- Spricht der Nutzer, während ein Auftrag läuft, wird der Satz vorgemerkt und danach ausgeführt. Der Nutzer sieht dann vielleicht nicht mehr
  zu, darum gibt es dafür nie einen Countdown, immer die wartende Karte (nur_karte). "Stopp" und die Maus löschen, was vorgemerkt ist.
- Reicht ein Satz nicht, um etwas gleich zu tun, fragt er kurz: "Soll ich?" (Angebot). Ein gewöhnliches "Ja" genügt. Wo es sicher von ihm kommen muss, steht dazu eine Karte mit Ja und Nein zum Anklicken
  (_zeig_knopf): Nie verlangt er einen bestimmten Satz oder die Taste. Ein "ja" ohne Taste gibt einem Auftrag nie deren Rechte.
- Nach einer Rückfrage hört er kurz ohne Weckwort auf die Antwort. Was dort ohne Taste kommt, hat dieselben Rechte wie nach dem Weckwort.

Ein eigener Faden nur zum Nachholen. d: das Hauptprogramm (__main__.Dirigent).
"""
from __future__ import annotations

import re
import threading
import time

from . import tempo
from . import konfig as konfigmodul
from . import anleitung, anruf, bewegung, mauswort, namen, rufwache, sofort, sprachwahl, stimmen, texte
from .gewohnheiten import zuruf
from .hilfe import ANGEBOTE, will_wissen
from .machselber import frag_nicht_mehr, ja_zu_allem, mach_selber, meint_es
from .mund import will_hoeren
from .texte import T
from .verhoert import meinte
from .weiche import ICH_MEINTE, Befehl, ja_ohne_taste, ja_zum_angebot, klares_ja, lieber_nicht, nein_zum_angebot, nicht_senden, norm, nur_echte_taste, nur_gehoert, nur_mit_taste, ohne_weckwort, ohne_weckworte, soll_warten, stellt_um, stopp_gemeint, verstehe, will_nur_halten
from .wichtig import FREI, will_gefragt_werden

VORGEMERKT_MAX = 5
ALT_S = 600  # so lange nach dem Satz führt er ihn noch aus, danach fragt er zuerst
EBEN_S = 3  # nur "Stopp, nimm die andere" läuft so schnell an, dass der Satz noch als eben gesagt gilt; alles Vorgemerkte sonst: nie ein Countdown
ANGEBOT_S = 60
KEINE_FRAGE = ("", -1e9)  # Dirigent._offene_frage
ANLAUF_S = 1.5  # so viel früher darf die Antwort beginnen: Das Ohr rechnet den Anlauf davor mit
KLAR_S = 20  # und so lange ein klares Ja oder Nein auf sein Angebot, wenn er frei hört (klare_antwort)
FRAGE_S = 12  # nach einer Rückfrage: so lange gilt ein Satz ohne Weckwort als Antwort
FRISCH_S = 600  # so lange weiss Claude noch, worum es ging (hirn: Verlauf)
EIGENE = frozenset({"hilfe", "stand", "warum", "langsam", "version", "dank", "still", "lassen", "dran", "stimme", "grund", "hier", "knapp", "eigene", "bleib", "abseits"})
# Während ein Auftrag läuft, sofort: zeigt nur etwas, oder macht es sicherer. Alles andere wird vorgemerkt
SOFORT = EIGENE | {"kosten", "kontingent", "speicher", "wischen", "videomodus", "denken", "aussehen", "groesse", "schlaf"}
SOFORT_AUCH = frozenset({("zettel", "an"), ("zettel", "aus"), ("zettel", "griff"), ("persistent", "aus"), ("ohr", "morph"), ("ohr", "taste"), ("zahlwoerter", "an"), ("karten", "immer"), ("karten", "wichtig"), ("chat", "aus"), ("chat", "stand"),
                         *(("sofort", x) for x in sofort.NEBENHER)})  # sofort.gilt lässt sie nur durch, solange er bloss redet
NUR_JA = frozenset({"ja", "ja ja", "jo", "jep", "ja klar", "ja genau", "yes", "yeah", "yep"})  # mitten in der Arbeit, ohne dass er etwas fragte
WARTET_S = 45  # "Warte mal" auf seine Frage: so lange gilt sie dann noch
BESPRECHUNG = ("zoom", "teams", "webex", "google meet", "meet -")  # dort meint "Mikrofon aus" das der Besprechung


# So klingt eine Frage am Schluss, nicht eine mitten im Auftrag ("Nach Art oder nach Datum?")
_NOCH_ETWAS = re.compile(r"\b(?:sonst|noch (?:etwas|was|mehr)|weiteres|als nächstes|anything|something else|what else|else|next)\b")
_WOHIN = frozenset("nach in ins im auf unter zu zum zur by into to on under per".split())  # so beginnt eine Antwort ("Nach Grösse", "In den Ordner Uni"), kein Auftrag
_ANTWORTET = frozenset("ja nein jo klar genau gut ok okay gern gerne bitte lieber eher also dann nur und oder beides beide beiden alle alles egal mach machen tu es das die der den dem so erste ersten zweite zweiten dritte dritten letzte letzten eins "
                       "zwei drei a b c yes no yeah sure please both all either just only and or do it that this go ahead the first second third last one two three".split())


def _ist_frage(text: str) -> bool:
    return text.rstrip(" \"»”)").endswith("?")


class Alltag:
    def __init__(self, d):
        self.d = d
        self.vorgemerkt: list[tuple[float, str, bool, bool, bool]] = []  # (wann, Satz, mit Taste, erst nach einem Stopp gesagt, bejaht)
        self.angebot: tuple[float, str, str, str] | None = None  # (wann, was er dann tut, der Satz, wie er ihn gehört hat, nur_mit_taste() davon)
        self.frage_bis = 0.0
        self.nachgeholt = False  # der laufende Auftrag war vorgemerkt: nie ein Countdown
        self.letzte_art, self.seit = "fertig", time.monotonic()
        self._frage_kommt = self._holt_nach = self._nur_ja = False  # _nur_ja: Er wartet auf ein Ja oder Nein, sonst auf nichts
        self._gestoert = False  # seit dieser Frage fiel schon ein anderer Satz: Im Zimmer wird geredet, oder ein Video läuft
        self._woertlich = ("", -1e9)  # dieser Satz war kein verhörter Befehl, sagt er ihn gleich nochmals
        self.bejaht = False  # der Satz, der gerade nochmals durchkommt, bekam ein gesprochenes Ja: Er darf umstellen, hat aber nie die Rechte der Taste
        self.direkt = False
        self.spielt_nach = False  # ein Satz, der schon ihm galt, kommt nochmals durch: nie an einen Claude-Chat, der gerade zuhört
        self._stopps_davor: int | None = None  # solange etwas Vorgemerktes anläuft: der Stand der Notstopps davor
        self._faden: threading.Thread | None = None
        self._dazu: list[str] = []  # was er während des laufenden Auftrags sagte und Claude noch nicht weiss
        self._eile = False  # "Schneller!", und Claude weiss es noch nicht
        self._gruendlich = False  # "Denk mehr nach" mitten im Auftrag, und Claude weiss es noch nicht
        self._bleib = False  # "Bleib dran", und Claude weiss es noch nicht
        self._selber = False  # "Mach selber" mitten im Auftrag, und Claude weiss es noch nicht
        self._brief = None  # ebenso "Ja zu allem, nur nichts löschen" (machselber.Freibrief)
        self._frage_dazu = ""  # wie er das Angebot in Worten fragte
        self._knopf: tuple | None = None  # die Frage, zu der gerade Ja und Nein zum Anklicken dastehen: (was er dann tut, bis wann, gehört sie zum Angebot?, der Auftrag, an dessen Ende er fragt)
        self._nebenbei = False  # er stellte eben eine Frage, während er weiterarbeitet (nebenbei): Der nächste Satz ist wohl die Antwort
        self._sperre, self._ersatz = threading.Lock(), threading.Lock()  # _ersatz: nur wo das Hauptprogramm keine eigene hat (Tests)

    @property
    def _austausch(self):
        """Zusammen bauen (austausch.py); None, wenn das Experiment aus ist."""
        return getattr(getattr(self.d, "werkzeuge", None), "austausch", None)

    # -- ein Satz ------------------------------------------------------------------------------------------------------
    def nimmt(self, b: Befehl, text: str, mit_taste: bool, direkt: bool) -> bool:
        """Vom Hauptprogramm, vor allem anderen: True, wenn der Satz hier erledigt ist. mit_taste ist wichtig.WIE, wenn er ohne Taste gesagt wurde und doch so zählt (Dirigent.wie_taste), und wichtig.FREI, wenn auch sein Name nicht fiel (gemeint.py)."""
        try:
            return self._nimmt(b, text, mit_taste, direkt)
        finally:
            self.knopf_pruefen()

    def _nimmt(self, b: Befehl, text: str, mit_taste: bool, direkt: bool) -> bool:
        if (kennen := getattr(self.d, "_kennenlernen", None)) is not None and kennen.nimmt(b, text, mit_taste is True, direkt, mit_taste is FREI):  # die Antwort auf "Wie soll ich heissen?"
            return True
        if mit_taste is not FREI and stimmen.fuer(self.d).nimmt(text, mit_taste):  # "Die zweite", nachdem er andere Stimmen vorgespielt hat
            return True
        if (mit_taste or direkt or getattr(self.d, "_mit_weckwort", False)) and hasattr(w := getattr(self.d, "werkzeuge", None), "weg_satz") and not self.d.beschaeftigt() and (wohin := w.weg_satz(norm(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text))):  # gleich nach "Geh weg": "Nein, auf den anderen"
            self.d.geh(wohin)
            return True
        self.direkt = direkt  # für eine Antwort, die weder Ja noch Nein ist (Danach.hoert)
        if direkt and self.d._speicher_gefragt(text):  # "Warum?" nach "Der Arbeitsspeicher Ihres PCs ist fast voll"
            return True
        d, offen, gefragt = self.d, self.erwartet_antwort(), self.d.begann() < self.frage_bis  # es zählt, wann er zu antworten begann
        wartet = offen or gefragt or self._frage_kommt  # auch, solange seine Frage noch zu hören ist
        angebot, self.angebot, bis, self.frage_bis, self._frage_kommt = self.angebot, None, self.frage_bis, 0.0, False
        nur_ja, self._nur_ja, gestoert, self._gestoert = self._nur_ja and gefragt, False, self._gestoert, False
        antwort, self._nebenbei = self._nebenbei and gefragt, False
        namentlich = mit_taste or getattr(d, "_mit_weckwort", False)  # sicher ihm gesagt; sonst hört er nur mit, weil er eben etwas fragte
        if b.art in ("stopp", "tafel", "raum", "farbe") or d.kopiert_nebenbei(b):
            return False
        if angebot is not None and time.monotonic() - angebot[0] < ANGEBOT_S and (hoert := getattr(angebot[1], "hoert", None)) and hoert(b, text, mit_taste):  # eine Antwort, die weder Ja noch Nein ist (ohnemodi.Danach)
            d._offene_frage = KEINE_FRAGE
            return True
        if angebot is not None and angebot[1] == "weiter" and d.werkzeuge.erklaert and re.fullmatch(r"(?:\w+ ){0,3}(?:weiter|go on|continue)(?: \w+){0,2}", norm(text)):  # "Ja, mach weiter" auf "Weiter?"
            d.werkzeuge.geh_weiter()
            return True
        if self._ja_zu(angebot, text):
            klar = namentlich or ja_ohne_taste(text, gestoert)
            if klar and (mit_taste is True or mit_taste and not self._echte_taste(angebot[1]) or direkt and angebot[3] != "immer" or mit_taste is FREI and angebot[3] == ""):  # direkt: Im Modus "immer" gilt sonst auch später noch jedes "Ja" aus dem Zimmer
                self._woertlich = ("", -1e9)  # er war doch gemeint: Beim nächsten Mal gilt er wieder als verhört
                self._gilt(angebot[1], mit_taste, not mit_taste and angebot[3] == "einstellung")
                return True
            self.angebot = angebot
            if klar:  # ein deutliches Ja, das hier nicht genügt: Der Knopf dazu steht da
                d.antwort(T("angebot.klick"))
                self._zeig_knopf(angebot[1], self._frage_dazu)
                return True
            if nur_ja:
                self._wartet_weiter(angebot, bis, gestoert)
            if direkt:
                self._zeig_knopf(angebot[1], f"{T('angebot.mich')} {self._frage_dazu}".strip())
            d.protokoll.schreibe("ignoriert", grund="kein deutliches Ja, ohne Taste und Weckwort")
            return True
        if self._nein_zu(angebot, text, nur_ja and not gestoert and not namentlich, mit_taste, direkt, gestoert and not namentlich):
            return True
        if nur_ja and not namentlich and not (d.immer() or mit_taste is FREI):
            if angebot is not None and angebot[2] and norm(text) == norm(angebot[2]):  # er sagt seinen Satz nochmals: Er meinte ihn wörtlich
                self._gilt(angebot[2], False)
                return True
            if b.art in ("lassen", "still"):  # nur die Frage ist vom Tisch, nicht was sonst noch läuft
                return self._eigen(b)
            if b.art != "schlaf" or gestoert:
                self._wartet_weiter(angebot, bis, True)  # Gespräch im Zimmer: Er wartet weiter auf sein Ja
                if angebot is not None and not gestoert and self._knopf is None:  # oder doch eine Antwort, nur nicht so, wie er sie kennt: Einmal steht sie zum Anklicken da, still, statt dass der Satz spurlos verschwindet
                    self._zeig_knopf(angebot[1], f"{T('angebot.mich')} {self._frage_dazu}".strip())
                d.protokoll.schreibe("ignoriert", grund="weder Ja noch Nein auf seine Frage")
                return True
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"])
        if rest == "" and mit_taste and not wartet and not self.beantwortet(text) and d.beim_namen(text):
            return True
        rest = rest or text
        if direkt and (reflexe := getattr(d, "reflexalltag", None)) is not None and reflexe.hoert(rest):  # "Sei mal fertig", während er übt
            return True
        if direkt and b.art in ("frei", "weiter") and d.beschaeftigt() and self._maus_wort(rest):  # "Ich brauche sie noch fünf Minuten", "Jetzt darfst du"
            return True
        if b.art == "frei" and direkt and soll_warten(rest):
            return self._warte_mal(angebot, nur_ja, gestoert, wartet)
        if b.art == "frei" and not wartet and (nur_gehoert(rest) and not self._fragte_claude() or d.beschaeftigt() and direkt and (ja_zum_angebot(rest) and not mach_selber(rest) if self._erklaert() else norm(rest) in NUR_JA)):  # "Okay", "Aha": kein Auftrag. Vorher ging dafür die Tafel weg, und Claude suchte, was zu tun sei
            if direkt and d.beschaeftigt():
                d.werkzeuge.geh_weiter()  # in einer Erklärung geht es weiter
            if direkt and not d.redet_nur():  # sonst steht in der Blase, was er gerade sagt
                d.blase(T("blase.okay"))
            d.protokoll.schreibe("ignoriert", grund="nur zur Kenntnis genommen")
            return True
        if d.beschaeftigt():
            return self._waehrend(b, text, mit_taste, direkt, antwort)
        self._dazu, self._eile, self._gruendlich, self._bleib, self._selber, self._brief = [], False, False, False, False, None
        if b.art == "frei" and namentlich and time.monotonic() - self.seit < 180 and zuruf(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text) == "eile":  # gleich nach einem Auftrag, der ihm zu lange dauerte
            d.beeil_dich()
            if (reflexe := getattr(d, "reflexalltag", None)) is not None and reflexe.schneller(rest):  # vielleicht wird ein Reflex daraus
                return True
            d.antwort(T("eile.ab_jetzt"))
            return True
        weiter = b.art == "warum" and mit_taste and frag_nicht_mehr(rest) and self._blieb_etwas()  # "Hör auf zu fragen", und eben blieb etwas liegen: Er meint das, keine Auskunft, warum er fragt
        self.nachgeholt, self.letzte_art, self.seit = self._holt_nach, "fertig", time.monotonic()
        if weiter:
            d.auftrag(rest)
            return True
        if b.art == "warum" and frag_nicht_mehr(rest) and namentlich and not d.nur_wichtiges() and not gefragt:
            self._biete("Karten nur bei Wichtigem", T("karten.anbieten"), stufe="immer")
            return True
        if b.art == "weiter":
            return self._weiter(text, mit_taste)
        if b.art == "frei" and direkt and not (offen or gefragt) and self._verhoert(text, mit_taste):
            return True
        if (direkt or offen or b.art not in EIGENE) and self._doch_fuer_claude(b, text):  # "Doch nicht" aus einem Video macht nichts rückgängig
            d.auftrag(text)
            return True
        if b.art == "bleib":
            return self._bleib_dran(b, mit_taste, namentlich or gefragt)
        if b.art in EIGENE and not (direkt or offen or mit_taste is FREI):  # im Modus "immer" sagt auch ein Video "Danke" oder "Vergiss es"
            d.protokoll.schreibe("ignoriert", grund=f"{b.art}, nicht an ihn gerichtet")
            return True
        if b.art == "karten" and direkt and self._schon_nur_wichtiges(b):  # er ist genervt: nicht auch noch nach der Taste verlangen
            d.antwort(T("karten.schon"))
            return True
        if self.zu(b, mit_taste):
            return self._ohne_taste(b, text, not gefragt and mit_taste is not FREI)  # wartet Claude auf eine Antwort, gehört das nächste "Ja" ihr
        if b.art in EIGENE:
            return self._eigen(b)
        return False

    def _erklaert(self) -> bool:
        """Ist er gerade mitten in einer Erklärung an der Tafel?"""
        return bool(getattr(getattr(self.d, "werkzeuge", None), "erklaert", False))

    def _fragte_claude(self) -> bool:
        """Endete seine letzte Antwort mit einer Frage? Dann ist auch "Okay" oder "Gut" noch eine Antwort darauf."""
        verlauf = getattr(getattr(self.d, "hirn", None), "verlauf", None)
        return bool(verlauf) and time.monotonic() - verlauf[-1][0] < FRISCH_S and _ist_frage(str(verlauf[-1][2]))

    def klare_antwort(self, text: str, von: float) -> bool:
        """Für gemeint.py: Ist das klar die Antwort auf seine offene Frage, also ein Ja oder Nein zu seinem Angebot oder die Wahl, nach der er fragte? von: wann der Satz begann, nie vor der Frage. Liest nur."""
        a = self.angebot
        if a is not None and a[0] - ANLAUF_S <= von < a[0] + KLAR_S and (self._ja_zu(a, text) or nein_zum_angebot(text) is not None):
            return True
        return self.frage_bis - FRAGE_S - ANLAUF_S <= von < self.frage_bis and self.antwortet_nur(text)

    def beantwortet(self, text: str) -> bool:
        """"Ja", "Die zweite": Ist dieser kurze Satz wohl die Antwort auf Claudes letzte Frage? Dann bleibt, was er dazu gezeichnet hat."""
        return self._fragte_claude() and len(text.split()) <= 5

    def antwortet_nur(self, text: str) -> bool:
        """Ist das nur die Antwort auf seine Frage mitten im Auftrag ("Nach Art oder nach Datum?", "Nach Datum"), also noch derselbe Auftrag? Daran hängt, ob ein "Ja zu allem" weiter gilt.
        Nie nach "Soll ich sonst noch etwas tun?" und nie bei etwas Neuem ("Benenn die Fotos um"). Im Zweifel nein: Dann kommt einfach wieder seine Karte."""
        if not self.beantwortet(text):
            return False
        frage = norm(re.split(r"(?<=[.!?:])\s|\n", str(self.d.hirn.verlauf[-1][2]).strip())[-1])
        worte = norm(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text).split()
        return not _NOCH_ETWAS.search(frage) and bool(worte) and (worte[0] in _WOHIN or all(w in _ANTWORTET or w.isdigit() or w in frage.split() for w in worte))

    def _warte_mal(self, angebot, nur_ja: bool, gestoert: bool, offen: bool) -> bool:
        """"Warte mal": Auf seine Frage hin wartet er länger, mitten in einer Erklärung bleibt er stehen, bis es mit "Weiter" weitergeht, und arbeitet er, hält er an."""
        d, w = self.d, self.d.werkzeuge
        if d.beschaeftigt() and self._erklaert():
            w.verweile()
            w.dazwischen.clear()
        elif d.beschaeftigt():  # beendet wird nur mit einem klaren Stopp: Er rührt nichts mehr an, bis der Nutzer etwas sagt, und dann geht derselbe Auftrag weiter
            w.maus_seine(1e9, ganz=True)
            d.blase(T("karte.ich_warte"))
        elif offen:
            if angebot is not None:
                angebot = (time.monotonic(), *angebot[1:])
            self._wartet_weiter(angebot, time.monotonic() + WARTET_S, gestoert)
            self._nur_ja = nur_ja
            d.blase(T("karte.ich_warte"))
        else:
            d.blase(T("blase.okay"))
        return True

    def _maus_wort(self, satz: str) -> bool:
        """Sagt er nur, wer Maus und Tastatur jetzt hat? Alles, was mehr sagt, hört Claude, und der hat dafür das Werkzeug `maus`."""
        w = self.d.werkzeuge
        if not hasattr(w, "maus_thema") or (was := mauswort.deute(satz, w.maus_thema())) is None:
            return False
        if was[0] == "noch":
            w.maus_seine(was[1])
            self.d.blase(T("maus.noch", n=round(was[1] / 60)) if was[1] >= 90 else T("karte.ich_warte"))
        elif not w.maus_frei():
            return False
        else:
            self.d.blase(T("maus.weiter"))
        return True

    def _kann_zurufen(self) -> bool:
        """Kommt ein Satz mitten im Auftrag bei Claude an (zurufe)? Nicht, solange er noch nichts getan hat: Da ist nichts zu verlieren, und neu begonnen ist es schneller. Nicht beim lokalen Modell, beim Lernen und Planen und in einem Ablauf mit Ja; und die Helfer sucht er mit dem alten Satz sonst noch Minuten weiter."""
        d, w = self.d, self.d.werkzeuge
        return bool(getattr(w, "erstes_werkzeug", "")) and not (d.stopp.is_set() or d.weg == "lokal" or w.plan is not None or w.darf_ablauf or w.erlaubnis is not None or getattr(d.chat, "vom_chat", False) or getattr(w, "_jetzt", "") == "schwarm")

    def _wartet_weiter(self, angebot, bis: float, gestoert: bool) -> None:
        self.angebot, self._nur_ja, self._gestoert, self.frage_bis, self.d._wach_bis = angebot, True, gestoert, bis, bis
        self.d.figur.wach(max(bis - time.monotonic(), 0.0))  # man sieht, dass er weiter zuhört

    def _nein_zu(self, angebot, text: str, auch_ohne_nein: bool, mit_taste: bool, direkt: bool, nur_nein: bool) -> bool:
        """"Nein", "Nein, ich meinte Seite 14" und, gleich nach der Frage, auch "Ich meinte Seite 14". True: erledigt. nur_nein: Es wird im Zimmer
        geredet, dann macht er aus "Nein, ich meinte ..." keinen Auftrag."""
        d = self.d
        if angebot is None or time.monotonic() - angebot[0] >= ANGEBOT_S:
            return False
        nein = nein_zum_angebot(text)
        if nein is None and not angebot[2] and lieber_nicht(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text):
            nein = ""
        if nein is None and auch_ohne_nein and (m := ICH_MEINTE.match(text)):
            nein = m[1].strip()
        if nein is None or nein and nur_nein:
            return False
        if not (mit_taste or direkt or mit_taste is FREI):  # Modus "immer", die Frage ist länger her: ein Satz wie jeder andere, und ein blosses "Nein" beendet nur das Angebot
            return not nein
        d._offene_frage = KEINE_FRAGE
        if not (nein or angebot[2]):
            d.antwort(T("angebot.gut"))
            return True
        if not nein:  # er meinte seinen Satz wörtlich: nicht nochmals fragen
            self._woertlich = (norm(angebot[2]), time.monotonic())
        self._gilt(nein or angebot[2], mit_taste)  # der gewöhnliche Weg: Läuft inzwischen etwas, wird er vorgemerkt
        return True

    def gesperrt(self, b: Befehl) -> bool:
        """Braucht dieser Befehl die Taste? Umstellen darf er auch, was eben ein gesprochenes Ja bekam."""
        stufe = self._stufe(b)
        return bool(stufe) and not (self.bejaht and stufe == "einstellung")

    def zu(self, b: Befehl, mit_taste) -> bool:
        """Bleibt dieser Befehl zu, so wie er eben gesagt wurde? Zählt sein Satz nur wie einer mit Taste (WIE), geht alles ausser dem, was die wirkliche braucht."""
        if mit_taste is FREI and b.art != "ordner":  # ohne seinen Namen stellt er nichts um und schliesst nichts, auch wo sonst sein Name genügt oder es nur sicherer macht: Es kann der Fernseher sein
            return bool(nur_mit_taste(b)) or stellt_um(b)
        return mit_taste is not True and (nur_echte_taste(b) if mit_taste else self.gesperrt(b))

    def _schon_nur_wichtiges(self, b: Befehl) -> bool:
        return b.teile[:1] == ("wichtig",) and self.d.nur_wichtiges()

    def _echte_taste(self, satz) -> bool:
        """Braucht das, was er angeboten hat, für das Ja die wirkliche Taste oder einen Klick?"""
        return bool(satz.echte) if hasattr(satz, "echte") else nur_echte_taste(verstehe(satz, weckwoerter=self.d.k["ohr"]["weckwoerter"]))

    def _blieb_etwas(self) -> bool:
        """Blieb eben etwas ohne sein Ja liegen, oder hielt sein letzter Auftrag an?"""
        blieb = getattr(self.d.werkzeuge, "liegt", None)
        return blieb is not None and blieb() or self.letzte_art == "gestoppt" and time.monotonic() - self.seit < 180

    def _nochmals(self, text: str, mit_taste: bool, bejaht: bool = False) -> None:
        self.spielt_nach, self.bejaht = True, bejaht
        try:
            self.d._satz(text, mit_taste)
        finally:
            self.spielt_nach = self.bejaht = self.d._satz_frei = False

    def _verhoert(self, text: str, mit_taste: bool) -> bool:
        """"Voice of" klingt wie "Voice off": harmlos und eindeutig gleich tun, sonst nachfragen. Sagt er denselben Satz gleich nochmals, meint
        er ihn wörtlich, und Claude bekommt ihn. Nur "Tafel kleiner" und "Denk mehr nach" sagt man auch zweimal, weil man es zweimal will."""
        d, rest = self.d, ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text
        davor, wann = self._woertlich
        treffer = None if norm(rest) == davor and time.monotonic() - wann < ANGEBOT_S else meinte(rest)
        self._woertlich = ("", -1e9)
        if treffer is None:
            return False
        satz, sofort = treffer
        if not (sofort and mit_taste and verstehe(satz).art in ("tafel", "denken")):
            self._woertlich = (norm(rest), time.monotonic())
        d.protokoll.schreibe("verhoert", befehl=satz, sofort=sofort and mit_taste)
        if sofort and mit_taste:
            self._nochmals(satz, True)
        else:
            self._biete(satz, T("angebot.meinten", satz=satz), rest)
        return True

    @staticmethod
    def _ja_zu(angebot, text: str) -> bool:
        return angebot is not None and time.monotonic() - angebot[0] < ANGEBOT_S and (ja_zum_angebot(text) or klares_ja(text))

    def meint_angebot(self, text: str) -> bool:
        """Ein "ja" oder "nein" zu dem, was er gerade angeboten hat, und die Antwort auf seine Rückfrage gehören ihm, auch wenn ein Claude-Chat zuhört."""
        offen = self.angebot is not None and time.monotonic() - self.angebot[0] < ANGEBOT_S
        return self.spielt_nach or time.monotonic() < self.frage_bis or offen and (ja_zum_angebot(text) or nein_zum_angebot(text) is not None)

    def _doch_fuer_claude(self, b: Befehl, text: str) -> bool:
        """"Zeig meine Notizen" ohne Merkzettel meint wohl OneNote, "Mikrofon aus" in einer Zoom-Vorlesung das von Zoom, "Egal" nach "Analysis oder
        Physik?" ist eine Antwort."""
        if self.d.ohnemodi.doch_fuer_claude(b):
            return True
        if b.art == "lassen" and lieber_nicht(text):  # "Doch nicht", und es läuft nichts: Es gilt dem, was er eben getan hat
            return True
        if b.art == "lassen" and "egal" in text.lower():
            verlauf = getattr(getattr(self.d, "hirn", None), "verlauf", None)
            return bool(verlauf) and time.monotonic() - verlauf[-1][0] < 120 and _ist_frage(verlauf[-1][2])
        if b.art == "langsam" and not re.search(r"\b(?:du|dir|you|morph|morph)\b", text, re.I):  # "Warum dauert das so lange?", und er hat länger nichts getan: Gemeint ist etwas am Bildschirm
            z = tempo.letzter(self.d.protokoll.zeilen)[0]
            return z is None or tempo.alter_s(z) > 300
        if b.art == "dran" and re.search(r"\b(?:lange?|longer)\b", text, re.I):  # "Dauert das noch lange?", und er tut gerade nichts: ein Download, eine Installation
            return True
        if b.art == "zettel" and b.teile[0] == "an" and "notiz" in text.lower():
            return not getattr(getattr(self.d, "zettel", None), "zettel", True)
        return b.art == "schlaf" and re.search(r"mi[ck]ro", text, re.I) is not None and any(self.d.haende.finde_fenster(n) for n in BESPRECHUNG)

    def _weiter(self, text: str, mit_taste: bool) -> bool:
        """"Mach weiter" weckt ihn, wenn er schläft; sonst geht es mit dem letzten Auftrag weiter, statt nur "Wieder da" zu sagen, auch später noch, solange von einem unterbrochenen etwas da ist (fortsetzen.py)."""
        d = self.d
        verlauf = getattr(getattr(d, "hirn", None), "verlauf", None)
        if d.figur.schlaeft or (not verlauf or time.monotonic() - verlauf[-1][0] > FRISCH_S) and not d.werkzeuge.fort.offen():
            return False
        if d.lang.blieb_liegen():  # er wurde nicht fertig: dort weiter, mit seinem Plan
            return self._bleib_dran(Befehl("bleib", text), mit_taste, mit_taste or getattr(d, "_mit_weckwort", False))
        d.auftrag(text)
        return True

    def _bleib_dran(self, b: Befehl, mit_taste: bool, gemeint: bool) -> bool:
        """"Bleib dran, bis alles fertig ist", und gerade läuft nichts: Der letzte Auftrag geht weiter, wo er aufhörte. Ohne Taste mit Weckwort, und jede Karte wartet
        dann. Gibt es keinen, ist es mit der Taste ein Auftrag wie jeder andere ("Bleib dran, bis du die Rechnung hast")."""
        d = self.d
        if not gemeint:  # "Bleiben Sie dran" sagt auch jeder Fernsehsender
            d.protokoll.schreibe("ignoriert", grund="Bleib dran, nicht an ihn gerichtet")
            return True
        if d.lang.letzter() is None or d.weg == "lokal":
            if b.teile and mit_taste:
                d.auftrag(b.text)
                return True
            d.antwort(T("dauer.lokal" if d.weg == "lokal" else "lang.woran"))
            return True
        d.auftrag(b.text, b)
        return True

    def _ohne_taste(self, b: Befehl, text: str, anbieten: bool = True) -> bool:
        """Umstellen und Schliessen nie über das Weckwort allein (das kann auch ein Video sagen): Er fragt kurz, und ein Ja oder ein Klick genügt. Nie an Claude weiterreichen, der würde es sonst selbst versuchen.
        anbieten False: Claude wartet auf eine Antwort, und das nächste "Ja" gehört ihr. Dann zählt für das hier nur der Klick."""
        d, stufe = self.d, self._stufe(b)
        d.protokoll.schreibe("ignoriert", grund=f"{b.art} ohne Taste")
        frage = self.soll(b, text)
        grund, programm = getattr(d, "_nicht_wie_taste", ("", ""))
        if grund in ("ton", "titel") and programm and stufe == "immer" and not nur_echte_taste(b):  # sonst genügt ihm sein Name: Diesmal liegt es an dem, was am PC läuft
            frage = f"{T('angebot.ton', programm=programm.removesuffix('.exe').capitalize())} {frage}"
        if anbieten:
            self._biete(text, frage, stufe=stufe)
        else:
            d.antwort(frage)
            self._zeig_knopf(text, frage, allein=True)
        return True

    def soll(self, b: Befehl, text: str, hoechstens: int = 120) -> str:
        """Die Frage zu einem festen Befehl, der noch sein Ja braucht: eine eigene, wo es eine gibt (soll.*), sonst sein Satz. hoechstens: Kommt der Satz von Claude, muss er ganz dastehen."""
        eigene = f"soll.{b.art}.{b.teile[0] if b.teile and isinstance(b.teile[0], str) else ''}"
        return T(eigene) if eigene in texte.TEXTE else T("angebot.umstellen", satz=(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text)[:hoechstens])

    # -- Ja und Nein zum Anklicken ------------------------------------------------------------------------------------------
    def _ja_genuegt(self, satz) -> bool:
        """Gilt auf diese Frage auch ein gesprochenes Ja, wenn es sicher von ihm kommt (Dirigent.wie_taste)?"""
        d = self.d
        return d.nur_wichtiges() and not d.mitgehoert() and not d._satz_frei and not d.chat.karten() and not self._echte_taste(satz)

    def _zeig_knopf(self, satz, frage: str, allein: bool = False, bis: float | None = None) -> None:
        """Eine Karte mit der Frage und mit Ja und Nein. Sie hält nichts auf: Sagt er etwas anderes, beginnt ein Auftrag oder kommt eine wirkliche Karte, ist sie weg. Ein Klick darauf gilt wie die Taste, denn
        Morphs eigene Klicks zählen dort nie (bedienung.py). allein: Sie gehört nicht zum Angebot, ein "Ja" gälte also etwas anderem."""
        d, f = self.d, self.d.freigabe
        eine = getattr(f, "_eine", None) or self._ersatz
        if not eine.acquire(blocking=False):  # eine wirkliche Karte steht schon da und geht vor
            return
        try:
            self._knopf = dies = (satz, time.monotonic() + ANGEBOT_S if bis is None else bis, not allein, getattr(d, "arbeit", None))
            redet = getattr(d.mund, "spricht", None)
            d.buehne.sende({"art": "karte", "rest": "", "aktion": frage or str(satz), "ziel": "", "inhalt": "", "hinweis": T("bedien.sagen") if self._ja_genuegt(satz) and not allein else T("angebot.klick_genuegt"), "tasten": [],
                            "fest": False, **({"spricht": True} if redet is not None and redet.is_set() else {}), "tut": texte.mitnehmen(lambda was: self._geklickt(dies, was))})  # spricht: Er sagt sie gleich noch. So lange bleibt Aurora unter der Karte (web/aurora_arbeit.js)
        finally:
            eine.release()

    def knopf_weg(self) -> None:
        if self._knopf is None:
            return
        self._knopf, d = None, self.d
        eine = getattr(d.freigabe, "_eine", None) or self._ersatz
        if eine.acquire(blocking=False):  # sonst steht schon eine wirkliche Karte an ihrer Stelle, und die bleibt
            try:
                d.buehne.sende({"art": "karte_weg"})
            finally:
                eine.release()
            d.figur.nochmals()

    def knopf_pruefen(self) -> None:
        """Nach jedem Satz und aus der Tastenschleife: Ist die Frage vom Tisch, geht auch ihre Karte. Fragt er am Ende eines Auftrags, läuft dessen Faden noch einen Augenblick: Der zählt nicht als neuer."""
        if (k := self._knopf) is not None and (time.monotonic() > k[1] or self.d.beschaeftigt() and self.d.arbeit is not k[3] or k[2] and (self.angebot is None or self.angebot[1] is not k[0])):
            self.knopf_weg()

    def _geklickt(self, dies: tuple, was: str) -> None:
        """Er klickte auf der Karte zu einer Frage auf Ja oder Nein."""
        d = self.d
        with getattr(d, "_satz_sperre", None) or self._ersatz:
            if self._knopf is not dies:  # zweimal geklickt, oder er sagte im selben Augenblick etwas
                return
            self.knopf_weg()
            d._satzende_jetzt = d._satz_nr = None
            if gilt := self.angebot is not None and self.angebot[1] is dies[0]:
                self._frage_kommt, self.frage_bis = False, 0.0
            d.protokoll.schreibe("angebot_klick", was=was)
            if was == "ja":
                self.angebot = None if gilt else self.angebot
                self._gilt(dies[0], True)
            elif gilt or getattr(dies[0], "hoert", None) is not None:
                d._satz(T("bedien.nein"), True)  # der gewöhnliche Weg: Vielleicht fragt er nach dem nächsten Ordner, oder ein Plan ist damit vom Tisch

    def _stufe(self, b: Befehl) -> str:
        if b.art == "ordner" and b.teile[:1] == ("an",) and self.d.ohnemodi.freigegeben(b.teile[1], b.teile[2:] != ("ganz",)):  # diesen Ordner hat er schon einmal mit der Taste freigegeben
            return ""
        return nur_mit_taste(b, konfigmodul.einstellungen_nur_mit_taste(self.d.k))

    def _biete(self, satz: str, frage: str, gehoert: str = "", stufe: str | None = None, sagt=None) -> None:
        """Fragt, ob er `satz` tun soll, und hört danach kurz zu: Ein gesprochenes "Ja, genau" genügt, ohne Taste und ohne Weckwort. Was ihm mehr erlaubt als bisher (stufe "immer"), steht dazu auf einer Karte
        zum Anklicken, und das gesprochene Ja zählt nur, wo es sicher von ihm kommt; sonst geht dafür auch kein Ohr auf."""
        stufe = self._stufe(verstehe(satz, weckwoerter=self.d.k["ohr"]["weckwoerter"])) if stufe is None else stufe
        self.angebot, self.d._sprache_zuletzt = (time.monotonic(), satz, gehoert, stufe), texte.sprache()  # sein "Ja" darauf bleibt in dieser Sprache
        (sagt or self.d.antwort)(frage)
        self.d._offene_frage = (frage, time.monotonic())  # antwortet er anders als mit Ja oder Nein ("Erst nachher", "Welche denn?"), weiss Claude, worauf (werkzeuge.eben)
        self._frage_dazu = frage
        if stufe == "immer":
            self._zeig_knopf(satz, frage)
        self._frage_kommt = self._nur_ja = stufe != "immer" or self._ja_genuegt(satz)
        self._gestoert = False
        if getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def _gilt(self, satz: str, mit_taste: bool, bejaht: bool = False) -> None:
        """Den Satz ausführen, als hätte er ihn eben gesagt: ohne Taste mit Weckwort davor, dann gelten auch dessen Grenzen. Wird daraus ein Auftrag an
        Claude ("Schliess Word", und Word ist nicht offen), wartet jede Karte auf ihr eigenes Ja, statt herunterzuzählen."""
        self.d._offene_frage = KEINE_FRAGE  # beantwortet
        if (tu := getattr(satz, "tu", None)) is not None:
            tu(mit_taste)
            return
        self._nochmals(satz if mit_taste or mit_taste is FREI else f"{self.d.weckname()}, {satz}", mit_taste, bejaht)  # nie so, als hätte er seinen Namen gesagt

    # -- während ein Auftrag läuft -------------------------------------------------------------------------------------
    def _waehrend(self, b: Befehl, text: str, mit_taste: bool, direkt: bool, antwort: bool = False) -> bool:
        """antwort: Er hat eben etwas gefragt, während er weiterarbeitet. "Egal" und "Nein, lieber Business" halten dann nichts an, sie sind die Antwort."""
        d = self.d
        if b.art == "leer":
            return True
        if mit_taste is FREI:  # Claude erfährt es mit dem nächsten Ergebnis und weiss, dass sein Name nicht fiel (zurufe)
            return self._dazu_sagen(text, mit_taste)
        if not direkt and (a := self._austausch) is not None and a.hoert(text, False):  # sie bauen zusammen, und am PC redet niemand
            return True
        if not direkt:  # Modus "immer": vielleicht ein Video. Nur die Blase, und sie sagt, wie es doch geht
            d.protokoll.schreibe("ignoriert", grund="Auftrag läuft noch")
            rufwache.zeige(d, T("blase.noch_dran_weck", weck=d.weckname()))
            return True
        if antwort and b.art in ("frei", "lassen", "zettel"):
            return self._dazu_sagen(text, mit_taste)
        if (mit_taste or getattr(d, "_mit_weckwort", False)) and frag_nicht_mehr(satz := ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text):  # vor allen festen Befehlen: "Zieh es durch" hiesse sonst dranbleiben
            if d.stopp.is_set():  # "Stop asking": Schon "Stop" hielt ihn an, gemeint war das Gegenteil. Gleich danach geht es weiter
                return self.vormerken(text, mit_taste)
            if self._selbst_zu_ende(satz, mit_taste):
                return True
        if b.art == "bleib":
            if not (mit_taste or getattr(d, "_mit_weckwort", False)):
                return self._waehrend(b, text, False, False)
            self._bleib = True
            d.lang.bleib()
            d.werkzeuge.dazwischen.clear()
            rufwache.zeige(d, T("blase.bleib"))
            return True
        if b.art == "lassen":  # "Abbrechen", "Vergiss es": der laufende Auftrag ist gemeint, nicht, was daneben läuft
            d.notstopp(nur_auftrag=True)
            return True
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text
        if b.art == "warum" and (mit_taste or getattr(d, "_mit_weckwort", False)) and self._selbst_zu_ende(rest, mit_taste):  # "Hör auf zu fragen": Er tut es, statt zu erklären, warum er fragt
            return True
        if b.art == "karten" and self._schon_nur_wichtiges(b) and (mit_taste or getattr(d, "_mit_weckwort", False)):  # "Keine Karten mehr", und so ist es schon: Er meint die in diesem Auftrag
            if not self._selbst_zu_ende("Hör auf zu fragen", mit_taste):
                d.antwort(T("karten.schon"))
            return True
        if (b.art in SOFORT or (b.art, *b.teile[:1]) in SOFORT_AUCH) and not self.zu(b, mit_taste) and not d.ohnemodi.doch_fuer_claude(b) and not (b.art == "schlaf" and self._doch_fuer_claude(b, text)):
            d.werkzeuge.dazwischen.clear()  # kurz beantwortet, die Erklärung geht weiter
            if b.art == "videomodus":
                d.videomodus_jetzt(b.teile[0] == "an")
                return True
            if b.art == "chat":
                d.chat.befehl(b)
                return True
            if b.art == "denken":
                return self._denken_mittendrin(b)
            if (b.art in ("wischen", "still") or b.art == "abseits" and b.teile[0] in ("weg", "ganz")) and self._erklaert():  # er will die Erklärung nicht mehr: Sonst redete er beim nächsten Schritt einfach weiter
                d.leise_halt()
            return self._eigen(b) if b.art in EIGENE else d.fest(b)
        if b.art == "weiter":  # er ist ja dran
            if not d.werkzeuge.geh_weiter() and not self._erklaert():  # mitten in einer Erklärung unterbrochen: Sie geht mit diesem Satz weiter
                rufwache.zeige(d, T("blase.noch_dran"))
            else:
                rufwache.von(d).folgt()
            return True
        if b.art == "frei" and self._erklaert() and (tempo_wort := bewegung.satz_dazu(rest)) and tempo_wort[0] == "bloss":  # "Nicht so schnell": Er redet gerade, also gilt es der Stimme. Läuft das Modell, kam der Satz nicht bis hierher
            d.werkzeuge.dazwischen.clear()
            stimmen.fuer(d).tempo(tempo_wort[2])
            return True
        wie = ""
        if b.art == "frei" and (mit_taste or getattr(d, "_mit_weckwort", False)):  # ihm gesagt, nicht nur im Zimmer
            if not d.ohnemodi.wechselt(rest):
                if self._selbst_zu_ende(rest, mit_taste):
                    return True
                wie = zuruf(rest)
            elif not mit_taste:  # jetzt, nicht erst mit dem nächsten Ergebnis: Beim nächsten `fuehre` klickt das Programm gleich selbst (fuehrung.uebernimm)
                self._ohne_rechte()
        if wie == "eile":  # gilt diesem Auftrag, nicht einem danach
            self._eile = True
            d.beeil_dich()
            d.werkzeuge.dazwischen.clear()
            rufwache.zeige(d, T("blase.eile"))
            return True
        if (a := self._austausch) is not None and b.art == "frei" and not (d.redet_nur() or d.unterbrach()) and a.hoert_namen(rest, wie == "anders", bool(mit_taste)):  # "Nein, grösser", und er baut gerade: Er ändert das Letzte und macht weiter, statt von vorn zu beginnen
            return True
        redet = d.redet_nur() or d.unterbrach()
        berichtigt = wie == "anders" and not redet and self._kann_zurufen()  # "Nein, ich meinte die andere": Er hält ein, hört das zuerst und macht mit allem weiter, was schon da ist, statt von vorn
        if korrektur := wie == "anders" and not berichtigt:
            d.notstopp(nur_auftrag=True)
        if redet:  # er erklärt nur: Dieser Satz geht vor, und ohne "Das mache ich danach"
            d.leise_halt()
        if not self.vormerken(text, mit_taste, self.bejaht, vorn=redet or bool(korrektur)):
            return False
        if redet or korrektur:  # kommt gleich dran, nicht erst danach
            return True
        if dazu := b.art == "frei" and (mit_taste or getattr(d, "_mit_weckwort", False)):  # vielleicht gilt es dem, woran er gerade arbeitet: Claude erfährt es sofort
            with self._sperre:
                self._dazu.append(text)
            if berichtigt:
                d.werkzeuge.berichtigt()
            if getattr(d.werkzeuge, "_wartet_ganz", False):  # "Warte mal", und jetzt sagt er, was er will
                d.werkzeuge.maus_frei()
        rufwache.zeige(d, T("blase.zuruf" if dazu else "blase.vorgemerkt", satz=rest[:80]))  # nur zeigen: Eine Ansage störte jedes Mal
        return True

    def _selbst_zu_ende(self, satz: str, mit_taste: bool) -> bool:
        """"Mach selber", "Nein, mach du das", während er arbeitet: Er macht weiter, statt anzuhalten und von vorn zu beginnen. Der Satz sagt nichts Neues, also verliert der Auftrag
        dadurch auch ohne Taste nichts. Mit der Taste läuft für den Rest, was umkehrbar ist, ohne sein Ja (werkzeuge.hand_frei)."""
        d, w = self.d, self.d.werkzeuge
        brief = ja_zu_allem(satz)
        if brief is not None and not mit_taste and frag_nicht_mehr(satz):  # ohne Taste hört Claude nur, dass er es selbst tun soll: Mehr Rechte gibt es dafür nicht
            brief = None
        if brief is not None and not (mit_taste and brief.bloss):  # ohne Taste, oder dazu ein neuer Auftrag: wie jeder andere Satz
            return False
        if brief is None and mach_selber(satz) not in ("ja", "fast", "frag") or d.redet_nur() or d.unterbrach() or d.weg == "lokal" or w.plan is not None or w.darf_ablauf or w.erlaubnis is not None or getattr(d.chat, "vom_chat", False):
            return False
        if mit_taste:
            w.hand_frei(True, *([brief] if brief is not None else []))
        self._selber, self._brief, self._selber_taste = self._selber or brief is None, brief or self._brief, mit_taste
        w.dazwischen.clear()
        rufwache.zeige(d, T("blase.selber") if brief is None else T("blase.zu_allem_unklar") if brief.unklar else T("blase.zu_allem"))
        return True

    _selber_taste = False

    def selbst_statt_zeigen(self) -> bool:
        """"Mach du das", während Claude noch überlegte, und jetzt will er zeigen: Er tut es selbst. Kam der Satz ohne Taste, erbt der Auftrag ihre Rechte nicht, wie mitten in einer Führung."""
        if not self._selber:
            return False
        if not self._selber_taste:
            self._ohne_rechte()
        return True

    def _denken_mittendrin(self, b: Befehl) -> bool:
        """"Denk mehr nach", während er arbeitet: Claude Code stellt die Stufe mitten im Auftrag nicht um (abo.py), also erfährt Claude es in Worten,
        und für alles, was daran anschliesst, gilt die Stufe wirklich. Weniger heisst: abkürzen."""
        d, jetzt = self.d, self.d.denkwahl().stufe
        d.fest(b)
        neu = d.denktiefe.gilt() or d.k["gehirn"]["gruendlichkeit"]
        if tempo.rang(neu) < tempo.rang(jetzt):
            self._eile = True
            d.beeil_dich()
        self._gruendlich = tempo.rang(neu) > tempo.rang(jetzt)
        return True

    def _dazu_sagen(self, text: str, mit_taste: bool) -> bool:
        """Die Antwort auf eine Frage nebenbei: Claude bekommt sie mit dem nächsten Ergebnis eines Werkzeugs."""
        if not self.vormerken(text, mit_taste):
            return False
        with self._sperre:
            self._dazu.append(text)
        rufwache.zeige(self.d, T("blase.zuruf", satz=(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text)[:80]))
        return True

    def nebenbei(self, frage: str) -> None:
        """Eine Frage, die nichts aufhält: Er stellt sie, hört kurz ohne Weckwort zu und arbeitet währenddessen weiter. Ohne Antwort gilt seine Vorauswahl."""
        self.angebot = None  # ein "Ja" gilt jetzt dieser Frage
        self._nebenbei = self._frage_kommt = True
        self._nur_ja = self._gestoert = False
        if frage:
            self.d._sprich(frage)
        if not frage or getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def zurufe(self) -> list[str]:
        """Für Claude, mit dem nächsten Ergebnis eines Werkzeugs: was der Nutzer während dieses Auftrags dazu sagte. Was hier mitgeht, kommt danach nicht
        nochmals. Lief kein Werkzeug mehr, bleibt es vorgemerkt und ist gleich danach dran."""
        d, w = self.d, self.d.werkzeuge
        a = self._austausch
        if not (self._dazu or a is not None and a.offen or self._eile or self._gruendlich or self._bleib or self._selber or self._brief) or d.stopp.is_set() or d.weg == "lokal" or w.plan is not None or w.darf_ablauf or w.erlaubnis is not None or getattr(d.chat, "vom_chat", False):
            return []
        with self._sperre:
            dazu, self._dazu, eile, self._eile, gruendlich, self._gruendlich, bleib, self._bleib = self._dazu, [], self._eile, False, self._gruendlich, False, self._bleib, False
            selber, self._selber, brief, self._brief = self._selber, False, self._brief, None
            mit = [v for v in self.vorgemerkt if v[1] in dazu and not v[3]]
            self.vorgemerkt = [v for v in self.vorgemerkt if v not in mit]
        rufe = a.nimm() if a is not None else []  # beim Bauen hineingerufen (austausch.py)
        if mit and not all(v[2] for v in mit) or not all(r.taste for r in rufe):
            self._ohne_rechte(any(v[2] is FREI for v in mit))  # ohne Taste gesagt, vielleicht von einem Video: Karten warten auf sein Ja, statt herunterzuzählen
        else:
            for satz in (ohne_weckwort(v[1], d.k["ohr"]["weckwoerter"]) or v[1] for v in mit):
                if will_gefragt_werden(satz):  # "Frag mich aber, bevor du ...": ab jetzt wieder jede Karte
                    w._frag_mich = True
                if (dazu_brief := ja_zu_allem(satz)) is not None:
                    w.hand_frei(True, dazu_brief)
                    brief = dazu_brief if brief is None else brief.und(dazu_brief)
                elif meint_es(satz):
                    w.hand_frei(True)
        for v in mit:
            w.fort.dazu(ohne_weckwort(v[1], d.k["ohr"]["weckwoerter"]) or v[1])
        w.hoere(*(v[1] for v in mit if v[2] is not FREI), *(r.satz for r in rufe if r.name), dazu=True)  # was er ohne seinen Namen hineinrief, gilt nie als verlangt oder diktiert
        if mit or eile or bleib or selber or brief:
            d.protokoll.schreibe("zuruf", saetze=len(mit), eile=eile, **({"bleib": True} if bleib else {}), **({"selber": True} if selber else {}))
        weck, hinein = d.k["ohr"]["weckwoerter"], a.zeilen(rufe) if rufe else []
        fragt = {v[1] for v in mit if will_hoeren(ohne_weckwort(v[1], weck) or v[1])}
        if fragt and (strom := getattr(d, "strom", None)) is not None:
            strom.gefragt()
        hinein += [f"Der Nutzer redet hinein: «{v[1]}». Ihren Namen sagte er nicht. Passt es zu diesem Auftrag, ändern Sie sofort, was Sie tun, ohne zu fragen. Passt es nicht, war es nicht für Sie: Machen Sie weiter wie geplant, "
                   "ohne ein Wort darüber. Etwas Neues beginnen, öffnen, senden oder löschen Sie deswegen nie." for v in mit if v[2] is FREI]
        return hinein + [f"Der Nutzer sagt gerade: «{ohne_weckwort(v[1], weck) or v[1]}». Gilt es diesem Auftrag, ändern Sie sofort, was Sie tun. Ist es etwas Neues, erledigen Sie es gleich danach. Nicht nachfragen, ob es gilt." + (
                    " Fragt er etwas, antworten Sie gleich in einem Satz, noch vor dem nächsten Handgriff: Den hört er sofort. Fragt er, wie weit Sie sind: was erledigt ist und was noch fehlt." if v[1] in fragt else "") + (" " + tempo.sorgfalt_text() if tempo.will_sorgfalt(v[1]) else "")
                for v in mit if v[2] is not FREI] + (["Der Nutzer will, dass es schneller geht: ab jetzt der kürzeste Weg, ohne langes Nachdenken und ohne Zwischensätze."] if eile else
                               [f"Der Nutzer will, dass Sie für diesen Auftrag gründlicher nachdenken. {tempo.sorgfalt_text()}"] if gruendlich else []) + (
                    ["Der Nutzer will, dass Sie an diesem Auftrag dranbleiben, bis alles getan ist: Melden Sie mit `stand`, was noch offen ist. Klappt ein Weg nicht, nehmen Sie einen anderen. Mehr erlaubt ist "
                     "deswegen nichts."] if bleib else []) + (
                    ["Der Nutzer sagt: Machen Sie es selbst. Bringen Sie diesen Auftrag ohne Rückfrage zu Ende und bitten Sie ihn um keinen Klick. Was hinausgeht oder löscht, zeigt ihm das Programm von selbst."]
                    if selber else []) + ([w.brief_text(brief)] if brief is not None else [])

    def _ohne_rechte(self, frei: bool = False) -> None:
        """Der laufende Auftrag verliert die Rechte der Taste. Der Persistent-Modus geht deswegen nicht aus. frei: Hineingeredet wurde ohne seinen Namen, dann verliert er auch die, die sein Name gibt (Dirigent.mitgehoert)."""
        d = self.d
        d._bleibt_dran = d._bleibt_dran or d._grenzenlos()
        d._auftrag_mit_taste = False
        d._auftrag_frei = d._auftrag_frei or frei
        d.werkzeuge.hand_frei(False)

    def zuruf_wartet(self) -> bool:
        """Sagte er eben etwas zum laufenden Auftrag, das Claude noch nicht weiss? Dann hält eine Folge vor dem nächsten Schritt an (folge.py)."""
        a = self._austausch
        return bool(self._dazu) or a is not None and a.wartet()

    def frage_weiter(self) -> None:
        """Die Erklärung wartet, weil er etwas ausprobierte, und nun ist es still: einmal leise fragen, und auf "Ja" oder "Weiter" hören."""
        self.angebot = (time.monotonic(), "weiter", "", "")
        self._frage_kommt, self._nur_ja, self._gestoert = True, False, False
        self.d._sprich(T("frage.weiter"))
        if getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def vormerken(self, text: str, mit_taste: bool, bejaht: bool = False, erst_fragen: bool = False, vorn: bool = False) -> bool:
        """bejaht: Dieser Satz bekam eben ein gesprochenes Ja. Nie aus self.bejaht gelesen, denn auch Helfer und Chats rufen das aus eigenen Fäden.
        erst_fragen: Es ist nicht sicher, dass er Morph galt; wie nach langer Zeit fragt er zuerst. vorn: Dafür hielt er eben an, also vor allem anderen."""
        if len(self.vorgemerkt) >= VORGEMERKT_MAX and not vorn:
            return False
        self.d.protokoll.schreibe("vorgemerkt", taste="frei" if mit_taste is FREI else mit_taste, laenge=len(text))
        with self._sperre:  # der Faden endet nur unter derselben Sperre: So bleibt nie ein Satz liegen
            if self.d.zurueckgenommen():  # die Stopptaste, während dieser Satz verteilt wurde: gestoppt() räumt vielleicht gerade auf, dann käme er danach in die Liste
                return True
            self.vorgemerkt.insert(0 if vorn else len(self.vorgemerkt), (-1e9 if erst_fragen else time.monotonic(), text, mit_taste, self.d.stopp.is_set(), bejaht))
            if self._faden is None:
                self._faden = threading.Thread(target=self._nachholen, daemon=True)
                self._faden.start()
        return True

    def stopp_und(self, text: str, mit_taste: bool, eigen: bool) -> bool:
        """"Stopp, nimm die andere Vorlesung": sofort anhalten, wie bei "Stopp" allein, und danach den ganzen Satz als neuen Auftrag."""
        d = self.d
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"])
        satz = rest if rest is not None else text
        nicht_ab = nicht_senden(satz) and not eigen and d.beschaeftigt() and not d.freigabe.offen  # an einer Karte ist es die Antwort darauf
        if not (stopp_gemeint(satz) or nicht_ab) or eigen and d.seine_worte():
            return False
        nur, frueh = nicht_ab or will_nur_halten(satz), getattr(d, "_frueh_stopp", (None,))[0]
        schon = frueh is not None and frueh == getattr(d, "_satz_nr", None)  # das Mitgeschriebene dieses Satzes hielt ihn an, und inzwischen ist er vielleicht schon fertig damit
        arbeitet = d.beschaeftigt() or d.freigabe.offen or d.mund.spricht.is_set() or anruf.eben(getattr(d, "werkzeuge", None))  # auch, wenn es nur noch klingelt
        if not (schon or arbeitet or nur and self._etwas_laeuft()):
            return False
        if not schon and not (arbeitet and d.stopp.is_set()):
            d.notstopp()
        if (mit_taste or rest is not None) and len(norm(satz).split()) >= 3 and not nur:
            self.vormerken(satz, mit_taste)
        return True

    def _etwas_laeuft(self) -> bool:
        """Er tut nichts, und doch gibt es etwas anzuhalten: das Modell an der Tafel, oder das Zählen beim Kennenlernen, wenn die Stimme aus ist."""
        kennen, w = getattr(self.d, "_kennenlernen", None), getattr(self.d, "werkzeuge", None)
        reflexe = getattr(self.d, "reflexalltag", None)
        if (z := getattr(self.d, "zuschauer", None)) is not None and z.an:  # er schaut daneben zu (zuschauen.py)
            return True
        return kennen is not None and kennen.zaehlt or w is not None and bewegung.regt_sich(w) or reflexe is not None and reflexe.liest_mit

    def gestoppt(self) -> None:
        """Notstopp: Der Nutzer will Ruhe, also auch nichts mehr danach, und kein Satz aus dem Zimmer gilt mehr als Antwort."""
        with self._sperre:
            self.vorgemerkt, self._dazu, self._eile, self._gruendlich, self._bleib, self._selber, self._brief = [], [], False, False, False, False, None
        if (a := self._austausch) is not None:
            a.gestoppt()
        self.nichts_offen()

    def nichts_offen(self) -> None:
        """Kein Angebot und keine Rückfrage wartet mehr auf ein "Ja", und ohne seinen Namen gilt kein Satz mehr."""
        self.angebot, self._frage_kommt, self._nebenbei, self.frage_bis = None, False, False, 0.0
        self.d._wach_bis = 0

    def ueberholt(self) -> bool:
        """Kam ein Notstopp, während etwas Vorgemerktes gerade anlief? Dann beginnt es nicht mehr (auftrag löscht den Stopp sonst)."""
        return self._stopps_davor is not None and self._stopps_davor != getattr(self.d, "_stopps", 0)

    def _nachholen(self) -> None:
        """Wartet, bis der laufende Auftrag zu Ende ist, dann eins nach dem anderen."""
        d = self.d
        while True:
            with self._sperre:
                if not self.vorgemerkt:
                    self._faden = None
                    return
            arbeit = getattr(d, "arbeit", None)
            if arbeit is not None and arbeit.is_alive():
                arbeit.join()
                continue
            with getattr(d, "_satz_sperre", None) or self._ersatz:
                if d.beschaeftigt():  # der Nutzer war schneller: danach
                    continue
                if not (getattr(getattr(d, "freigabe", None), "offen", False) or getattr(d, "_legt_gleich_auf", False)):  # zuerst legt er den Anruf auf, den der Stopp meinte (anruf.nach_stopp)
                    self._naechster()
                    continue
            time.sleep(0.05)  # die Karte eines Chats ist offen: Was vorher gesagt war, ist nie eine Antwort darauf

    def _naechster(self) -> None:
        d, self._stopps_davor = self.d, getattr(self.d, "_stopps", 0)
        try:
            with self._sperre:  # ein Helfer oder ein Chat merkt vielleicht genau jetzt etwas vor: Das darf hier nicht verloren gehen
                if not self.vorgemerkt:  # Notstopp in genau diesem Augenblick: nichts mehr da
                    return
                wann, text, mit_taste, danach, bejaht = self.vorgemerkt.pop(0)
                alt = time.monotonic() - wann > ALT_S and not (self.letzte_art == "gestoppt" and not danach)
                if alt and wann > 0:  # wirklich lange her, dann auch alles danach
                    self.vorgemerkt = []
            if text == T("fort.weiter") and d.werkzeuge.fort.rest is None:  # nach einem verhörten "Stopp" (__main__._doch_kein_stopp), und inzwischen ist es fertig
                return
            if self.letzte_art == "gestoppt" and not danach:  # dann nichts von selbst weiter
                d.protokoll.schreibe("ignoriert", grund="vorgemerkt, dann angehalten", laenge=len(text))
                d.blase(T("vorgemerkt.weg", satz=text[:80]))
            elif alt:  # er ist vielleicht gar nicht mehr da: Hier genügt kein "Ja" aus dem Zimmer
                self._biete(text, T("vorgemerkt.alt", satz=ohne_weckworte(text[:120], d.k["ohr"]["weckwoerter"])), stufe="immer")  # das Mikrofon hört mit
            else:
                self._ausfuehren(text, mit_taste, time.monotonic() - wann > EBEN_S, bejaht)
        except Exception as e:  # nie den Faden still sterben lassen
            d.protokoll.schreibe("fehler_satz", grund=repr(e)[:300])
        finally:
            if self.ueberholt():
                d.stopp.set()  # der Notstopp kam, als der Auftrag schon anlief
                self.angebot, self._frage_kommt, self.frage_bis = None, False, 0.0  # auch was er dabei noch fragte
                d.mund.still()
            self._stopps_davor = None

    def _ausfuehren(self, text: str, mit_taste: bool, lange_her: bool, bejaht: bool = False) -> None:
        """Wie eben gesagt, aber ohne so zu tun, als wäre der Nutzer gerade da (_zuletzt_da)."""
        d, da = self.d, getattr(self.d, "_zuletzt_da", -1e9)
        if mit_taste is FREI and not d.frei_gilt():  # inzwischen still, im Anruf oder anders eingestellt
            d.protokoll.schreibe("ignoriert", grund="frei gesagt, gilt nicht mehr")
            return
        d._satzende_jetzt = d._satz_nr = None
        self._holt_nach = lange_her
        sprache = sprachwahl.fuer_satz(text, getattr(d, "_sprache_zuletzt", None) or texte.grundsprache())  # "Und die zweite" gehört noch zu dem, was eben lief
        try:
            with texte.in_sprache(sprache):
                self._nochmals(text if mit_taste or mit_taste is FREI else f"{d.weckname()}, {text}", mit_taste, bejaht)
        finally:
            self._holt_nach, d._zuletzt_da = False, da

    # -- Rückfragen ----------------------------------------------------------------------------------------------------
    def ende(self, art: str, text: str) -> None:
        """Vor dem Schlusssatz eines Auftrags. Endet er mit einer Frage, hört er danach kurz auf die Antwort."""
        self.letzte_art = art
        self._frage_kommt, self._nur_ja = art == "fertig" and _ist_frage(text), False
        if (a := self._austausch) is not None:
            if rest := a.zu_ende(art != "fertig", self._frage_kommt):  # er sagte es zum letzten Schritt, und Claude war schon fertig
                self.vormerken(rest, False, vorn=True)
            elif a.nachher:  # sie bauen zusammen: Er hört noch kurz zu, auch ohne seinen Namen
                self._frage_kommt = True
        if self._frage_kommt and (getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True)):
            self.stimme_fertig()

    def stimme_fertig(self) -> None:
        """Die Stimme schweigt: erst jetzt beginnt die Zeit für die Antwort, sonst hörte er sich selbst zu."""
        d = self.d
        if not self._frage_kommt or d.mund.spricht.is_set():
            return
        self._frage_kommt, self.frage_bis = False, time.monotonic() + FRAGE_S
        if getattr(d, "ohr", None) is not None and d._ohr_soll():
            d._wach_ab, d._wach_bis = self._fragte_ab() - ANLAUF_S, self.frage_bis
            d.figur.wach(FRAGE_S)

    def _fragte_ab(self) -> float:
        """Wann er zu fragen begann: beim letzten Satz, oder dem davor, wenn auch der eine Frage war. Ist die Stimme aus, steht die Frage erst jetzt da."""
        ab, erster = time.monotonic(), True
        for x in reversed(tuple(getattr(self.d.mund, "gesagt", ()))):
            if not isinstance(x, tuple) or not isinstance(x[0], float) or not (erster or str(x[1]).rstrip().endswith("?")):
                break
            ab, erster = x[0], False
        return ab

    def erwartet_antwort(self) -> bool:
        """Dann zählt im Modus "immer" auch ein einzelnes Wort ("Ja", "Analysis")."""
        return time.monotonic() < self.frage_bis or (self.angebot is not None and time.monotonic() - self.angebot[0] < ANGEBOT_S)

    def nutzer_dran(self) -> bool:
        """Spricht der Nutzer gerade, oder wartet Morph auf sein Wort? Dann darf keine Karte eines Chats dazwischenkommen: Sein "Ja, mach" gälte ihr."""
        d = self.d
        erkennt = getattr(getattr(d, "ohr", None), "erkennt_taste", None)
        taste = getattr(d, "sprechtaste", None)
        return self.erwartet_antwort() or self._frage_kommt or bool(callable(taste) and taste()) or bool(erkennt is not None and erkennt.is_set())

    # -- was er selbst beantwortet ---------------------------------------------------------------------------------------
    def _eigen(self, b: Befehl) -> bool:
        d = self.d
        if b.art in ("grund", "hier", "knapp", "eigene"):
            return d.ohnemodi.fest(b)
        if b.art == "abseits":
            d.geh(b.teile[0])
        elif b.art in ("dank", "still", "lassen"):
            if b.art == "still":
                d.mund.still()
            d.blase(T({"dank": "blase.gern", "still": "blase.still", "lassen": "blase.okay"}[b.art]))
            print(T("kon.fest", satz=b.art), flush=True)
        elif b.art == "hilfe" and b.teile[0] == "name" and namen.UMBENENNEN.search(norm(b.text)):  # "Kann ich dich umbenennen?"
            self._frag_name()
        elif b.art == "hilfe":
            self._hilfe(*b.teile, bloss=will_wissen(norm(ohne_weckwort(b.text, d.k["ohr"]["weckwoerter"]) or b.text)))
        elif b.art == "langsam":
            satz, tut = self.langsam()
            self._biete(tut, satz) if tut else d.antwort(satz)
        elif b.art == "stimme" and b.teile[0] not in ("an", "aus"):
            return stimmen.fuer(d).befehl(b)
        elif b.art == "stimme":
            d.antwort(self.stimme(b.teile[0] == "an"))
        elif b.art == "dran":
            d.antwort(T("bedien.mikro.aus", taste=d.freigabe.tastenname) if d.figur.schlaeft and re.search(r"\b(?:hörst|hear)\b", norm(b.text)) else (d.werkzeuge.gerade.satz() or T("dran.arbeit", s=round(time.monotonic() - self.seit))) if d.beschaeftigt() else
                      T("dran.da") if re.search(r"\b(?:hörst|hear|there|wach|bist\s+du\s+(?:noch\s+)?(?:da|dran))\b", norm(b.text)) else (z.satz() if (z := getattr(d, "zuschauer", None)) is not None else "") or T("dran.nichts"))
        elif b.art == "warum" and not (d.nur_wichtiges() or d.mitgehoert() or frag_nicht_mehr(b.text) or mach_selber(b.text) == "frag"):  # und gleich, was es seltener macht
            self._biete("Karten nur bei Wichtigem", f"{self.warum(b.text)} {T('karten.anbieten')}", stufe="immer")
        else:
            d.antwort(self.stand() if b.art == "stand" else anleitung.version_satz() if b.art == "version" else self.warum(b.text))
        return True

    def _frag_name(self) -> None:
        """Er fragt, wie er heissen soll, und die Antwort ist der Name. Ohne Taste nur einer ohne Haken: Es könnte auch ein Wort aus dem Zimmer sein."""
        from .kennenlernen import BLEIB, wunschname
        from .ohnemodi import Danach
        d = self.d

        def antwort(b: Befehl, text: str, mit_taste: bool) -> bool:
            roh = ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text
            if b.art == "frei" and BLEIB.match(norm(roh)):
                d.antwort(T("kennen.name.bleibt", ich=d.weckname()))
                return True
            name = wunschname(roh) if b.art == "frei" and nein_zum_angebot(roh) is None and not lieber_nicht(roh) and not ja_zum_angebot(roh) else ""
            return bool(name) and (mit_taste or not namen.pruefe(name, namen.nutzer(d.k.werte)).grund) and namen.fest(d, Befehl("name", text, ("dich", name)))
        self._biete(Danach("", lambda mit_taste: self._frag_name(), antwort), T("name.frage"), stufe="")

    def _hilfe(self, thema: str, wie: str, bloss: bool = False) -> None:
        """bloss: Er will nur wissen, was es ist."""
        d = self.d
        if not thema:
            if not d.beschaeftigt():
                self._liste_zeigen()
            d.antwort(T("hilfe.alles"))
            return
        befehl = ANGEBOTE.get(thema, ("", ""))[wie == "aus"]
        if befehl and not bloss:
            self._biete(befehl, f"{T(f'hilfe.{thema}')} {T('angebot.soll')}")
        else:
            d.antwort(T(f"hilfe.{thema}"))

    def _liste_zeigen(self) -> None:
        w = self.d.werkzeuge
        try:
            if w.abbild is None:
                w.neues_bild()
            w._w_zeichne([{"form": "tafel", "text": T("hilfe.titel")}, {"form": "liste", "art": "punkte", "eintraege": T("hilfe.liste").split("|")}], dauer_s=120)
        except Exception as e:  # nur zum Zeigen, gesagt wird es trotzdem
            self.d.protokoll.schreibe("hilfe_zeigen", grund=repr(e)[:200])

    def stand(self) -> str:
        """"Welches Modell nutzt du?", "Hörst du immer zu?": was gerade gilt."""
        d, g = self.d, self.d.k["gehirn"]
        name = "Opus 5." + m[1] if (m := re.search(r"opus-5-([56])", g["modell"])) else next((n for n in ("opus", "sonnet", "haiku", "fable") if n in g["modell"]), g["modell"]).capitalize()
        hoert = T("stand.hoert_immer") if d.immer() else T("stand.hoert_frei" if d.frei_handelt() else "stand.hoert_frei_zeigt", weck=d.weckname()) if d.frei() else T("stand.hoert_weck", weck=d.weckname()) if d.k["ohr"]["immer_zuhoeren"] else T("stand.hoert_taste")
        satz = T("stand.satz", modell=name if d.weg != "lokal" else str(g.get("lokal_modell", "Ollama")), weg=T(f"stand.weg.{d.weg}"),
                 stufe=tempo.rang(d.denktiefe.gilt() or g["gruendlichkeit"]) + 1, hoert=hoert)
        ordner = getattr(d, "ordner", None)
        an = [n for n, ist in ((T("persistent.menue"), konfigmodul.persistent(d.k)), (T("app.videomodus_an").rsplit(" ", 1)[0], (d.k.werte.get("buehne") or {}).get("videomodus") is True),
                               (getattr(ordner, "name", ""), ordner is not None and ordner.an_ist)) if ist]
        return satz + (" " + T("stand.an", was=", ".join(an)) if an else "")

    def langsam(self) -> tuple[str, str]:
        """"Warum bist du so langsam?": (der wahre Grund aus den eigenen Messungen, was er auf ein "Ja" tut oder "")."""
        d, wahl = self.d, self.d.denkwahl()
        stand = getattr(d, "abo_stand", None)
        if d.weg == "abo" and isinstance(stand, dict) and stand.get("status") == "rejected":
            from .abo import kontingent_satz
            return kontingent_satz(stand), ""
        if d.weg == "lokal":
            from .abo import finde_claude
            return (f"{T('tempo.lokal')} {T('tempo.lokal.frage')}", "Schalte auf Abo") if finde_claude() else (T("tempo.lokal"), "")
        if d.beschaeftigt():
            s, phase = max(round(time.monotonic() - self.seit), 1), str(getattr(getattr(d, "hirn", None), "phase", "") or "")
            if phase == "ueberlast":
                return T("blase.denkt.ueberlast"), ""
            if tempo.rang(wahl.stufe) > 0:
                return T("tempo.laeuft.stufe", stufe=tempo.rang(wahl.stufe) + 1, s=s), "Schneller"
            if phase.partition(":")[2] in tempo.ZEICHNEND:
                return T("tempo.laeuft.zeichnen", s=s), ""
            n = len(d.werkzeuge.getan)
            return T("tempo.laeuft.schritte", n=n) if n >= 4 else T("tempo.laeuft.denken", s=s), ""
        z, satz, ueblich = tempo.letzter(d.protokoll.zeilen)
        if z is None:
            return T("tempo.nichts"), ""
        knapp = getattr(getattr(getattr(d, "speicher", None), "letzte", None), "ram", "gut") != "gut"
        name, werte = tempo.woran(z, satz, knapp)
        text = T(f"tempo.{name}", **werte)
        if name == "stufe":
            jetzt = d.denktiefe.gilt() or d.k["gehirn"]["gruendlichkeit"]
            return (f"{text} {T('tempo.stufe.frage')}", "Denk wieder normal") if tempo.rang(jetzt) > 0 else (f"{text} {T('tempo.stufe.vorbei')}", "")
        return text + (" " + T("tempo.mittel", m=f"{ueblich:.0f}") if ueblich and name != "normal" else ""), ""

    def warum(self, satz: str = "") -> str:
        """"Warum fragst du immer?": der Grund, und was es seltener macht. "Hör auf zu fragen" fragt nichts: Da genügt, was bleibt."""
        d, genug = self.d, bool(frag_nicht_mehr(satz)) or mach_selber(satz) == "frag"
        if d.nur_wichtiges() and not d.mitgehoert():
            return T("karten.wichtig" if genug else "warum.wichtig")
        if genug:
            return T("warum")
        mehr = "warum.immer" if d.immer() else "warum.frei" if d.mitgehoert() else "warum.countdown" if "opus" in d.k["gehirn"]["modell"] and d.weg != "lokal" else ""
        return f"{T('warum')} {T(mehr) if mehr else ''}".strip()

    def stimme(self, an: bool) -> str:
        """"Stimme aus" / "Stimme an", gemerkt in [mund] an. Aus: Was er sagen würde, zeigt die Sprechblase."""
        d = self.d
        d.k["mund"]["an"] = d.mund.an = an
        if an and d.mund.stumm:  # nur der Videomodus macht ihn stumm: Er soll also auch im Video reden, und nicht nur bis zum nächsten Mal
            d.mund.stumm = d._stumm_danach = False
            d.k.werte.setdefault("buehne", {})["video_stumm"] = False
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "buehne", "video_stumm", False)
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "mund", "an", an)
        d.protokoll.schreibe("einstellung", art="stimme", wert=an)
        return T("stimme.an" if an else "stimme.aus")
