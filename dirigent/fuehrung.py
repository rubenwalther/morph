"""Geführter Modus: "Zeig mir, wie das geht." Morph klickt nicht selbst. Er markiert die Stelle, sagt einen Satz und wartet, bis der Nutzer
dort geklickt oder getippt hat; dann sieht Claude neu hin, und die Marke gleitet zur nächsten Stelle.

Ein Schritt je Werkzeug-Aufruf, keine Liste: Die nächste Stelle gibt es oft erst nach dem Klick (Menü, Dialog, neue Seite). Eine Liste müsste
sie raten, und eine Marke am falschen Ort ist schlimmer als zwei Sekunden Warten. Dazwischen bleibt die Marke blass stehen, damit man sieht,
dass der Klick ankam.

Beobachtet wird nur, solange dieser Modus läuft, und nur dies: Klick in der Marke oder daneben, irgendeine Taste, ein anderes Fenster vorn.
Nichts davon wird aufgeschrieben oder verschickt; Claude erfährt nur das Ergebnis des Schritts.
"""
from __future__ import annotations

import queue
import re
import time

from .haften import kasten, titelkern

BLICK_S = 0.04  # so oft sieht er nach, ob geklickt wurde; ein kurzer Klick dauert rund 80 ms
RAND = 16  # Pixel um das Ziel, die noch als Treffer gelten: So viel Luft hat der gezeichnete Ring
NACH_KLICK_S = 0.55  # Zeit für den zweiten Klick eines Doppelklicks und für das Menü, das aufgeht
TIPP_PAUSE_S = 2.5  # so lange nichts mehr getippt: Die Eingabe ist fertig
DANEBEN_S = 3.0  # nach einem Klick daneben erst in Ruhe lassen, dann einmal neu hinsehen
NOCHMALS_S = 15.0  # und danach so lange nicht wieder, jedes Mal doppelt so lange: geduldig statt lästig
ANDERS_S = 1.2  # so lange muss ein anderes Fenster vorn sein, bis es zählt: Eine Meldung huscht oft nur vorbei
ERINNERN_S = 12.0  # dann atmet die Marke einmal, ohne ein Wort
WARTEN_S = 240.0  # länger hält ein Aufruf nicht: Claude Code bricht eine Verbindung ohne Antwort nach fünf Minuten ab
ARTEN = ("klick", "tippen", "aenderung")

_FUELL = r"(?:bitte|please|ok|okay|ja|gut|so|und|dann|alles klar|super|danke|jetzt|and|now|yes|well)"
_WORTE = {
    "weiter": {"weiter", "mach weiter", "geh weiter", "nächster schritt", "der nächste schritt", "nächste", "was jetzt", "wie weiter", "wie geht es weiter", "fertig", "erledigt", "hab ich", "habe ich", "habs",
               "ich habs", "ich hab s", "ich hab es", "hab ich gemacht", "ist gemacht", "next", "next step", "go on", "continue", "keep going", "done", "i m done", "did it", "i did it", "got it", "what now", "what next"},
    "zurück": {"zurück", "geh zurück", "einen schritt zurück", "ein schritt zurück", "schritt zurück", "nochmal zurück", "back", "go back", "one step back", "step back", "previous step"},
    "nochmal": {"nochmal", "noch mal", "nochmals", "noch einmal", "sag das nochmal", "sag es nochmal", "wiederhol das", "wiederhole das", "wie bitte", "wo", "wo genau", "wo denn", "zeig nochmal", "zeig es nochmal",
                "again", "once more", "one more time", "repeat", "repeat that", "say that again", "say it again", "where", "where exactly", "show me again", "pardon"},
    "schluss": {"das reicht", "es reicht", "schluss", "beenden", "führung beenden", "ende", "abbrechen", "lass gut sein", "ich kann das jetzt", "ab hier kann ich es", "that s enough", "enough", "end", "end the guide", "i can take it from here"},
}
OHNE_TASTE = {"weiter", "nächster schritt", "zurück", "einen schritt zurück", "nochmal", "noch mal", "nochmals", "noch einmal", "fertig", "next", "next step", "go back", "again", "continue", "done"}


def fuehrwort(text: str, ohne_taste: bool = False) -> str:
    """"weiter", "zurück", "nochmal", "schluss" oder "": nur der ganze Satz, nie ein Wort mitten in einer Frage. ohne_taste: nur die kurzen,
    eindeutigen; der Rest könnte aus einem Video kommen."""
    from .weiche import norm
    t = norm(text)
    kern = re.sub(rf"^(?:{_FUELL} )+|(?: {_FUELL})+$", "", t)
    return next((art for art, worte in _WORTE.items() for w in (t, kern) if w in worte and (not ohne_taste or w in OHNE_TASTE)), "")


# "Mach du das": Nur so gibt der Nutzer mitten in der Führung das Handeln ab. Halbsatz für Halbsatz, damit "Ich kann das nicht, mach du das" gilt
# und "Mach du das nicht" nie. Im Zweifel nein: Dann sagt Claude ihm, welcher Satz genügt.
_TU = r"(?:machs?|mache|tue?|übernimm|erledige?|klicke?|drücke?|tippe?|schreibe?|fülle?|wähle?|schicke?)"
_SELBST = re.compile(
    rf"\b{_TU} (?:(?:das|es|den rest|hier|bitte|doch|mal|halt|jetzt|einfach|lieber) ){{0,3}}du\b|\b{_TU}\b.*\b(?:für mich|selbst|selber)\b|^(?:(?:ja|ok|okay|gut|dann|bitte|komm) )*übernimm\b"
    r"|\b(?:(?:kannst|könntest|würdest|magst) du|du (?:kannst|darfst|sollst))\b.*\b(?:machen|tun|übernehmen|erledigen|\w*klicken|\w*drücken|\w*tippen|\w*füllen|\w*schreiben|\w*schicken)\b"
    r"|^(?:bitte )?(?:machst|übernimmst|erledigst|klickst) du (?:das|es|den|die)\b|\bdass du (?:das|es)\b.*\b(?:machst|tust|übernimmst|erledigst)\b"
    r"|\byou (?:just |please )?(?:do|click|type|take over|handle|finish)\b|\bdo (?:it|that|this) (?:yourself|for me)\b|\btake over\b"
    r"|\b(?:click|type|press|fill|finish|handle|send)\b.*\bfor me\b|\bgo ahead and (?:do|click|type|press|fill|finish|send)\b")
_DOCH_NICHT = re.compile(r"\b(?:nicht|nichts|nie|niemals|ohne|nein|kein\w*|ich|wir|wie|was|warum|wo|wenn|nochmals?|noch (?:ein)?mal|zeig\w*|erklär\w*|not|nothing|no|without|(?:don|can|won|shouldn|mustn) t|never|i|we|do you|did you|when|if|how|what|why|where|again|show|explain)\b")


def soll_selbst(text: str) -> bool:
    """Sagt der Nutzer, dass Morph es selbst tun soll?"""
    from .weiche import norm
    return any(_SELBST.search(t) and not _DOCH_NICHT.search(t) for t in (norm(re.sub(r"[’']", " ", s)) for s in re.split(r"[,.;:!?]+", text)))


ERGEBNIS = {
    "geklickt": "Der Nutzer hat auf die markierte Stelle geklickt.",
    "getippt": "Der Nutzer hat getippt und ist damit wohl fertig.",
    "geschehen": "Vorn ist jetzt etwas anderes zu sehen, wohl das Erwartete.",
    "geaendert": "Der Bildschirm hat sich geändert, ohne Klick auf die Marke. Vielleicht ist er einen anderen Weg gegangen; das ist in Ordnung.",
    "daneben": "Der Nutzer hat woanders geklickt. Erwähnen Sie es nicht. Passt die Stelle noch, zeigen Sie dieselbe nochmals mit leerem satz; sonst führen Sie von dort weiter, wo er jetzt ist.",
    "verloren": "Die Stelle ist nicht mehr zu sehen (Fenster zu, gerollt oder verdeckt).",
    "weiter": "Der Nutzer sagt \"weiter\": Für ihn ist der Schritt erledigt.",
    "zurück": "Der Nutzer will einen Schritt zurück. Zeigen Sie, wie er dorthin kommt, und den vorigen Schritt nochmals.",
}
SEHEN = " Sehen Sie im neuen Bild nach und zeigen Sie mit `fuehre` die nächste Stelle. Ist das Ziel erreicht: `fuehre` mit fertig: true und einem kurzen Schlusssatz."
ZEIT = ("Seit vier Minuten ist nichts geschehen, die Führung ist beendet. Nicht nochmals aufrufen. Sagen Sie in einem Satz, dass es hier weitergeht, sobald der Nutzer "
        "\"Zeig mir, wie es weitergeht\" sagt. In einem langen Auftrag kommt der Rest in `stand` unter wartet.")
SCHLUSS = "Der Nutzer möchte aufhören, die Führung ist beendet. Schliessen Sie mit einem kurzen Satz, ohne weitere Schritte."


class Angehalten(Exception):
    """Notstopp während der Führung."""


class Fuehrung:
    """Ein Schritt nach dem anderen. marken: haften.Marken, sende: an die Bühne, mund: die Stimme, stopp: der Notstopp."""

    def __init__(self, marken, sende, mund, stopp, uhr=time.monotonic, schlafe=time.sleep):
        self.marken, self.sende, self.mund, self.stopp, self.uhr, self.schlafe = marken, sende, mund, stopp, uhr, schlafe
        self.an = False  # läuft eine Führung? Dann handelt Morph nicht selbst (werkzeuge.py)
        self.nur_zeigen = False  # ab dem ersten Schritt für den ganzen Auftrag, auch nach `fertig`: Nur ein Satz des Nutzers hebt es auf, nie Claude
        self.wartet = False  # wartet er gerade auf den Nutzer? Dann ruht die Figur, statt zu rechnen
        self.marke = ""
        self._post: queue.Queue = queue.Queue()  # was der Nutzer währenddessen sagt
        self._satz = ""
        self._geduld, self._geduld_bis = NOCHMALS_S, 0.0  # vorher sieht er nach einem Klick daneben nicht nochmals neu hin

    # -- vom Ohr ----------------------------------------------------------------------------------------------------------------------------------
    def hoert(self, text: str, direkt: bool) -> bool:
        """Ein Satz des Nutzers. direkt: mit Sprechtaste, getippt oder mit Weckwort. True: gehört zur Führung und ist erledigt."""
        if not self.an:
            return False
        wort = fuehrwort(text, ohne_taste=not direkt)
        if not wort and not direkt:
            return False
        if wort == "nochmal":
            self._sprich(self._satz)
            self.sende({"art": "fuehrung", "marke": self.marke, "puls": True})
        elif wort and not self.wartet and wort != "schluss":
            pass  # Claude sieht gerade ohnehin neu hin
        else:
            self._post.put((wort or "frage", text))
        return True

    # -- ein Schritt ----------------------------------------------------------------------------------------------------------------------------------
    def schritt(self, satz: str, form: dict | None, warte: str = "klick", titel: str = "") -> str:
        """Zeigt, spricht, wartet. Gibt, was Claude wissen muss. form: die Stelle in echten Pixeln, None ohne Marke."""
        self.an = self.nur_zeigen = True
        if (gesagt := self._gesagt()) is not None:  # während Claude überlegte, hat der Nutzer etwas gefragt: Das geht vor
            return self._antwort(*gesagt)
        welt = self.marken.welt
        stelle = kasten(form) if form else None
        self.marke = self.marken.setze([form], 900, fuehrt=True)[0] if form else ""
        if not form:
            self.marken.weg("fluechtig")
        self.sende({"art": "fuehrung", "marke": self.marke})
        if satz.strip():
            self._satz = satz.strip()[:300]
            self._sprich(self._satz)
        self.wartet = True
        try:
            art = self._warte(welt, stelle, warte, titel)
        finally:
            self.wartet = False
        if isinstance(art, tuple):
            return self._antwort(*art)
        if art in ("geklickt", "getippt", "geschehen", "weiter"):
            self._geduld, self._geduld_bis = NOCHMALS_S, 0.0
            self.sende({"art": "getroffen", "id": self.marke})
            self._still()  # er weiss schon, was zu tun war
        if art == "zeit":
            self.ende()
            return ZEIT
        return ERGEBNIS[art] + SEHEN

    def _warte(self, welt, stelle, warte: str, titel: str):
        """Bis der Nutzer etwas getan oder gesagt hat."""
        anfang = letzte = self.uhr()
        zaehler = welt.eingaben() if welt else None
        vorn = self._vorn(welt)
        daneben = anders = getippt = 0.0
        erinnert = verloren = False
        while True:
            if self.stopp.is_set():
                raise Angehalten
            if (gesagt := self._gesagt()) is not None:
                return gesagt if gesagt[0] in ("frage", "schluss") else gesagt[0]
            jetzt = self.uhr()
            if jetzt - anfang > WARTEN_S:
                return "zeit"
            if welt is not None:
                z, alt = welt.eingaben(), zaehler
                zaehler = z
                if z.klicks != alt.klicks:
                    letzte = jetzt
                    if warte != "aenderung" and self._trifft(z.klick_ort, stelle):
                        if warte == "klick":
                            self._pause(NACH_KLICK_S)
                            return "geklickt"
                        daneben = 0.0  # ins Feld geklickt: Gleich tippt er
                    elif getippt:
                        return "getippt"  # erst getippt, dann weitergeklickt
                    else:
                        daneben = jetzt
                if z.tasten != alt.tasten:
                    letzte = jetzt
                    getippt = jetzt if warte == "tippen" else 0.0
                if getippt and (z.abschluss != alt.abschluss or jetzt - getippt > TIPP_PAUSE_S):
                    self._pause(0.3)
                    return "getippt"
                neu = self._vorn(welt)
                if titel and titel.casefold() in f"{neu[1]} {neu[2]}".casefold() and neu != vorn:
                    self._pause(0.3)
                    return "geklickt" if warte == "klick" else "geschehen"
                anders = (anders or jetzt) if neu != vorn else 0.0
                if anders and jetzt - anders > ANDERS_S and jetzt - letzte > ANDERS_S:
                    return "geschehen" if warte == "aenderung" else "geaendert"
                if daneben and jetzt - daneben > DANEBEN_S and jetzt >= self._geduld_bis:
                    self._geduld_bis, self._geduld = jetzt + self._geduld, 2 * self._geduld
                    return "daneben"
            if self.marke and self.marken.form(self.marke) is None:
                if verloren:
                    return "verloren" if self._vorn(welt) == vorn else "geschehen" if warte == "aenderung" else "geaendert"
                verloren = True  # einen Moment Ruhe, bevor er neu hinsieht: Meist geht gerade etwas auf
                self._pause(0.8)
            if not erinnert and jetzt - letzte > ERINNERN_S:
                erinnert = True
                self.sende({"art": "fuehrung", "marke": self.marke, "puls": True})
            self.schlafe(BLICK_S)

    def _trifft(self, ort, stelle) -> bool:
        form = self.marken.form(self.marke) if self.marke else None  # wo sie jetzt steht: Das Fenster kann gewandert sein
        q = kasten(form) if form else stelle
        if form and form["form"] == "pfeil":
            q = (form["x2"] - 2 * RAND, form["y2"] - 2 * RAND, form["x2"] + 2 * RAND, form["y2"] + 2 * RAND)
        elif form and form["form"] == "unterstrich":
            q = (q[0], q[1] - 3 * RAND, q[2], q[3])
        return q is not None and q[0] - RAND <= ort[0] <= q[2] + RAND and q[1] - RAND <= ort[1] <= q[3] + RAND

    @staticmethod
    def _vorn(welt) -> tuple:
        if welt is None:
            return (0, "", "")
        h, titel, prozess = welt.vorn_kennung()
        return h, titelkern(titel), prozess

    def _pause(self, sekunden: float) -> None:
        ende = self.uhr() + sekunden
        while self.uhr() < ende and not self.stopp.is_set():
            self.schlafe(BLICK_S)

    def _gesagt(self):
        try:
            return self._post.get_nowait()
        except queue.Empty:
            return None

    def noch_offen(self) -> str:
        """Fragte der Nutzer etwas, während Claude schon schliessen wollte? Dann zuerst das, sonst ginge der Satz still verloren."""
        gesagt = self._gesagt()
        return self._antwort(*gesagt) if gesagt is not None and gesagt[0] == "frage" else ""

    def _antwort(self, wort: str, text: str) -> str:
        if wort == "schluss":
            self.ende()
            return SCHLUSS
        if wort != "frage":
            return ERGEBNIS[wort] + SEHEN
        if soll_selbst(text):
            self.nur_zeigen = False
            return f"Der Nutzer sagt: \"{text.strip()[:400]}\". Er will, dass Sie es selbst tun: zuerst `fuehre` mit fertig: true, dann handeln Sie."
        return (f"Der Nutzer sagt: \"{text.strip()[:400]}\". Antworten Sie darauf im satz des nächsten `fuehre` (dieselbe Stelle oder eine bessere). Selbst handeln Sie erst, "
                "wenn er das ausdrücklich sagt, etwa \"Mach du das\".")

    def _sprich(self, satz: str) -> None:
        if satz:
            self._still()
            self.sende({"art": "sage", "text": satz, "haelt": True})
            self.mund.sage(satz)

    def _still(self) -> None:
        spricht = getattr(self.mund, "spricht", None)
        if spricht is not None and spricht.is_set():
            self.mund.still()

    # -- Schluss ----------------------------------------------------------------------------------------------------------------------------------------
    def fertig(self) -> None:
        """Geschafft: Aus der Marke wird ein kleiner Haken, dann ist alles weg."""
        self.sende({"art": "haken", "id": self.marke})
        self.marke, self.an = "", False
        self.marken.vergiss_fluechtige()
        self._leeren()

    def ende(self) -> None:
        """Vorbei ohne Haken: Auftrag zu Ende, Schluss gesagt, nichts geschehen."""
        if not self.an:
            return
        self.an = False
        self.sende({"art": "fuehrung", "marke": ""})
        if self.marke:
            self.marken.nimm([self.marke])
        self.marke = ""
        self._leeren()

    def _leeren(self) -> None:
        self._satz, self._geduld, self._geduld_bis = "", NOCHMALS_S, 0.0
        while self._gesagt() is not None:
            pass
