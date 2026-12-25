"""Er bietet von selbst an, was er kann, wenn es gerade passt.

Läuft ein grosser Download an, fragt er danach: "Soll ich Bescheid geben, wenn er fertig ist?" Was passt, erkennt Claude selbst, aus dem Bild und dem Auftrag, der ohnehin läuft; was er kann, steht in seinen
Werkzeugen und in `anleitung`, eine eigene Liste gibt es hier nicht. Er meldet es mit dem Werkzeug `vorschlag`, zusammen mit seinem letzten Handgriff oder Schlusssatz, das kostet keine Runde
(abo.Antwort.schluss, hirn.Hirn.auftrag). Gefragt wird erst nach dem Auftrag, und hier steht, wann nicht:
- höchstens alle zwanzig Minuten, auch über einen Neustart hinweg. Bis dahin erfährt Claude gar nicht, dass er etwas vorschlagen könnte
- nie, während ein Video, ein Anruf oder ein Spiel läuft, jemand redet, eine Karte wartet, sie zusammen bauen, ein Fokus läuft, aufgenommen wird, er mitliest oder weggeschickt ist. Dann fällt der Vorschlag aus und zählt nicht
- nach einem Nein nie wieder dasselbe. Woran man es erkennt, ist das Werkzeug, das er dafür nähme, und ein Wort zum Anlass ("zuschauen:download"): Eine Überschrift der Anleitung traf Claude im Versuch falsch,
  sein Werkzeug kennt er. Erst zwei Nein zum selben Werkzeug gelten für das ganze. "Jetzt nicht" ist kein Nein zur Sache, nur zum Augenblick
Dieselbe Pause und dieselben Gründe gelten für alles, was er sonst von selbst anbietet (Reflexe, "Soll ich mir den Weg merken?"): Sie fragen vorher darf(), auch wenn [versuche] vorschlagen aus ist.

Ein Ja gibt kein neues Recht: Claude bekommt als Auftrag genau die Frage, die der Nutzer gehört hat, und jeder Handgriff geht durch den Pförtner wie immer.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from .konfig import _schreibe_ganz
from .texte import T

ABSTAND_S = 20 * 60.0
FRAGE_MAX = 110  # Zeichen: ein halber Satz
GENAUER = ("addon", "einstellung", "ablauf", "reflex")  # hinter diesen Werkzeugen steckt vieles: Was davon gemeint war, zählt für sich ("addon:fokus"), auch nach mehreren Nein

WERKZEUG = {
    "name": "vorschlag",
    "description": "Bietet dem Nutzer nach diesem Auftrag in einem halben Satz etwas an, das Sie können und das genau zu dem passt, was gerade geschieht. Er kennt das meiste davon nicht und soll es sich nicht merken müssen. "
    "was: das Werkzeug, das Sie dafür nähmen, und dahinter ein allgemeines Wort zum Anlass, nie ein Name oder Inhalt (zuschauen:download); bei addon, einstellung und ablauf stattdessen, welches (addon:fokus). frage: ein Satz mit Fragezeichen, höchstens zwölf Wörter, etwa «Soll ich Bescheid geben, wenn er fertig ist?», ohne zu erklären, "
    "wie man es sagt oder einschaltet. In derselben Antwort vor Ihrem letzten Handgriff oder mit Ihrem Schlusssatz (auch neben einem blossen OK), nie allein, und nie sehen Sie dafür eigens nach. Das Programm fragt ihn "
    "danach, wenn es nicht stört; fragen Sie nicht zusätzlich. Sagt er Ja, bekommen Sie es als Auftrag.",
    "input_schema": {"type": "object", "properties": {"was": {"type": "string"}, "frage": {"type": "string"}}, "required": ["was", "frage"], "additionalProperties": False},
}
BEISPIELE = {"zuschauen": "bei ihm läuft ein langer Download oder Export, den nicht Sie gestartet haben: Bescheid geben, wenn er fertig ist", "papier": "ein Paper ist offen: es erklären"}  # nur, was eingeschaltet ist
TEXT = ("Passt zu dem, was gerade geschieht, etwas, das Sie können und er wohl nicht kennt{etwa}, "
        "dann bieten Sie es mit `vorschlag` an, in einer Antwort, die Sie ohnehin schreiben. Passt nichts eindeutig, lassen Sie es; das ist der Normalfall.")


class Vorschlaege:
    """d: das Hauptprogramm. Auf der Platte stehen nur die Werkzeuge, zu denen er Nein sagte, je mit einem allgemeinen Wort zum Anlass, und wann er zuletzt fragte, nie, worum es ging."""

    def __init__(self, d, daten: Path | None = None, jetzt=time.time):
        self.d, self.jetzt, self.pfad = d, jetzt, daten / "vorschlaege.json" if daten else None
        self._sperre = threading.Lock()
        self.zuletzt, self.nein = 0.0, []
        self._offen: tuple[str, str] | None = None  # (Werkzeug, Frage) aus dem laufenden Auftrag
        self._bejaht = ""  # die Frage, zu der er eben Ja sagte: für genau den nächsten Auftrag
        try:
            roh = json.loads(self.pfad.read_text(encoding="utf-8")) if self.pfad else {}
            self.zuletzt, self.nein = float(roh.get("zuletzt") or 0), [str(x)[:80] for x in roh.get("nein") or ()][:200]
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def _sichere(self) -> None:
        if self.pfad is not None:
            try:
                _schreibe_ganz(self.pfad, json.dumps({"zuletzt": self.zuletzt, "nein": self.nein}, ensure_ascii=False))
            except OSError:
                pass

    @property
    def bejaht(self) -> bool:
        """Ist der laufende Auftrag sein Ja zu einem Vorschlag?"""
        return bool(self._bejaht)

    def _zu_frueh(self) -> bool:
        return 0 <= self.jetzt() - self.zuletzt < ABSTAND_S

    def _abgelehnt(self, was: str) -> bool:
        """Genau das, oder das ganze Werkzeug."""
        return was in self.nein or was.partition(":")[0] in self.nein

    def _merke_nein(self, was: str) -> None:
        werkzeug = was.partition(":")[0]
        with self._sperre:
            self.nein = [*(n for n in self.nein if n != was), was]
            if werkzeug not in GENAUER and sum(n.startswith(f"{werkzeug}:") for n in self.nein) >= 2:  # zwei verschiedene Anlässe: Er will das Werkzeug nicht
                self.nein.append(werkzeug)
            self._sichere()

    # -- für Claude --------------------------------------------------------------------------------------------------------------
    def text(self) -> str:
        """Mit jedem Auftrag (werkzeuge.wissen_text); leer, solange er ohnehin nichts vorschlagen darf."""
        if self._bejaht:
            return f"Er sagt damit Ja zu Ihrem Vorschlag «{self._bejaht}». Tun Sie genau das, mehr hat er nicht verlangt."
        if getattr(self.d, "weg", "") == "lokal":
            return ""
        nie = f"Das will er nicht, weder angeboten noch ungefragt: {', '.join(self.nein)}." if self.nein else ""  # auch in der Pause: Manches Harmlose tut Claude sonst von selbst
        if self._zu_frueh():
            return nie
        from .werkzeuge import EIGENE_NAMEN
        etwa = "; ".join(satz for name, satz in BEISPIELE.items() if name in EIGENE_NAMEN and name not in self.nein)
        return " ".join(x for x in (TEXT.format(etwa=f" ({etwa})" if etwa else ""), nie) if x)

    def melde(self, was: str, frage: str) -> str:
        """Vom Werkzeug. Nie ein Fehler: Sonst gäbe es dafür eine Runde mehr."""
        from .werkzeuge import EIGENE_NAMEN
        werkzeug, _, genauer = re.sub(r"[^\w:]", "", str(was).lower()).partition(":")
        was, frage = f"{werkzeug}:{genauer[:30] or 'sonst'}", " ".join(str(frage).split())
        grund = "kein Werkzeug" if werkzeug not in EIGENE_NAMEN or werkzeug == "vorschlag" else "keine kurze Frage" if not frage.endswith("?") or len(frage) > FRAGE_MAX else "schon abgelehnt" if self._abgelehnt(was) else \
            "zu bald nach dem letzten" if self._zu_frueh() else ""
        if grund:
            self.d.protokoll.schreibe("vorschlag", gilt=False, grund=grund)
        else:
            self._offen = (was, frage)
        return "OK, das Programm fragt ihn nach dem Auftrag, wenn es passt." if not grund else "OK, diesmal nicht."

    # -- nach dem Auftrag ----------------------------------------------------------------------------------------------------------
    def darf(self, was: str, pause: bool = True) -> bool:
        """Darf er jetzt von selbst etwas anbieten? was: für das Protokoll. pause False: Es gehört noch zu dem, was eben geschah, und muss nur nicht stören. Fällt es aus, kommt es beim nächsten passenden Mal."""
        grund = "schon abgelehnt" if self._abgelehnt(was) else "lokales Modell" if getattr(self.d, "weg", "") == "lokal" else "zu bald nach dem letzten" if pause and self._zu_frueh() else self.stoert()
        if grund:
            self.d.protokoll.schreibe("angebot_faellt_aus", was=was, grund=grund)
        return not grund

    def gefragt(self) -> None:
        """Eben hat er etwas angeboten: Die nächste Pause beginnt."""
        self.zuletzt = self.jetzt()
        self._sichere()

    def zu_ende(self, e, eigener: bool = True) -> None:
        from .weiche import ohne_weckworte
        (offen, self._offen), self._bejaht, d = (self._offen, None), "", self.d
        if offen is None:
            return
        grund = "nicht fertig geworden" if e.art != "fertig" or not eigener or d.stopp.is_set() else "er fragte schon etwas" if e.text.rstrip(' "»”)').endswith("?") or d.alltag.angebot is not None or d.alltag.vorgemerkt else self.stoert()
        d.protokoll.schreibe("vorschlag", gilt=not grund, was=offen[0].partition(":")[0], **({"grund": grund} if grund else {}))
        if grund:
            return
        self.gefragt()
        self._frage(offen[0], ohne_weckworte(offen[1], d.k["ohr"]["weckwoerter"]))  # das Mikrofon hört mit

    def stoert(self) -> str:
        """Warum er jetzt nicht fragt; "": Es passt."""
        d, addons = self.d, getattr(self.d, "addons", None)
        horcher, austausch = getattr(getattr(d, "mund", None), "horcher", None), getattr(getattr(d, "werkzeuge", None), "austausch", None)
        for grund, gilt in (("ein Spiel läuft", lambda: getattr(d, "_spiel", False)), ("es wird aufgenommen", lambda: (d.k.werte.get("buehne") or {}).get("videomodus") is True),
                            ("ein Video oder Gespräch läuft", lambda: horcher is not None and horcher.laeuft()[0]), ("jemand redet", lambda: d.redet_er() or d.ohr is not None and d.ohr.redet()),
                            ("eine Karte wartet", lambda: getattr(d.freigabe, "offen", False) or d.chat.karten()), ("ein Plan wartet", lambda: d.plan is not None),
                            ("sie bauen zusammen", lambda: austausch is not None and austausch.an()), ("ein Add-on läuft", lambda: addons is not None and bool(addons.laeufe)),
                            ("er liest mit", lambda: (r := getattr(d, "reflexalltag", None)) is not None and r.liest_mit), ("er ist weggeschickt", lambda: d.werkzeuge.weggeschickt() or d.werkzeuge._klein)):
            try:
                if gilt():
                    return grund
            except Exception:  # lässt es sich nicht feststellen, fragt er nicht: Ein ausgefallener Vorschlag schadet niemandem
                return f"unklar, ob: {grund}"
        return ""

    def _frage(self, was: str, frage: str) -> None:
        from .weiche import erst_spaeter, nein_zum_angebot
        from .ohnemodi import Danach
        d = self.d

        def ja(mit_taste) -> None:
            if d.beschaeftigt():  # er war mit etwas Neuem schneller: danach
                d.antwort(T("merken.gleich"))
                d._danach = [*d._danach, Danach(frage, ja, hoert, frage=frage)]
                return
            self._bejaht = frage
            d.auftrag(T("vorschlag.ja"))

        def hoert(b, antwort: str, mit_taste) -> bool:
            if nein_zum_angebot(antwort) != "" or erst_spaeter(antwort):  # etwas anderes, oder "Nein, mach lieber ...": Das ist ein Auftrag. "Jetzt nicht": Mehr als die Pause braucht es nicht
                return False
            self._merke_nein(was)
            d.antwort(T("vorschlag.nie"))
            return True
        d.alltag._biete(Danach(frage, ja, hoert), frage, stufe="", sagt=d._sag_danach)
