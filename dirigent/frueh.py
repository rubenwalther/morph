"""Schon beim Reden anfangen: "Öffne Spotify und dann ..." beginnt nach dem ersten fertigen Teil, nicht erst nach dem ganzen Satz (Experiment, [versuche] frueh).

In voraus.py steht, warum ein halber Satz sonst nichts bringt: Er ist kaum früher da als der ganze und oft ein anderer. Hier geht es um etwas anderes: den ersten Teil eines längeren Satzes, der
für sich schon fertig ist. Sekunden vergehen, bis der Satz zu Ende ist, und nochmals zwei bis vier, bis Claude den ersten Handgriff tut. So lange steht das Programm schon da.

Damit nie etwas Falsches geschieht:
- Es zählt nur, was weiche.verstehe als ganzen festen Befehl kennt, und davon nur, was man ohne Schaden wieder weglegt: ein Programm oder eine gespeicherte Seite öffnen, ein Fenster holen, blättern. Nie Text,
  Klick, Schliessen, Löschen. Der Pförtner muss es ohne Frage erlauben: Ein Terminal beginnt also nie von hier.
- Zwei verschieden lange Teilstücke müssen denselben ersten Teil ergeben, und im zweiten muss es dahinter weitergehen ("und", "dann", ein Komma). "Öffne Spotify, wenn ..." beginnt nicht.
- Nur mit seinem Namen (auch, wenn er ihn allein davor rief) oder der Taste, nie aus der eigenen Stimme, nie, während er arbeitet, fragt oder zuhört, weil "Hör immer zu" an ist.
- Heisst der fertige Satz anders, oder sagt er "nein" oder "doch nicht" dahinter, nimmt er es zurück: Das Fenster geht in die Taskleiste, und vorn ist wieder, was vorn war. Beendet wird nichts.
Claude erfährt, was schon getan ist, damit er es nicht nochmals tut.

Am 24.12. öffnete es beim Nutzer nie etwas, und im Protokoll stand nichts dazu. Fiel sein Name früh (ohr._weck_erkennen), gab es kein Teilstück mehr bis zur ersten Pause, und wer flüssig redet, macht
keine. Und nach jedem "Stopp" blieb es aus bis zum nächsten Auftrag, weil d.stopp so lange gesetzt bleibt. Darum beginnt die Kette jetzt mit dem Namen selbst, ein Stopp zählt nur, wenn er in diesen
Satz fällt, und jeder Satz, bei dem es sich gelohnt hätte und nichts geschah, steht mit Grund im Protokoll ("frueh_nicht").
"""
from __future__ import annotations

import re
import threading
import time

from .pfoertner import ERLAUBT, Lage, gesperrt, pruefe
from .texte import T, programmname

NOCH_MAL = 6  # so oft lässt er höchstens nochmals mitschreiben: Jedes Stück kostet die Grafikkarte rund eine Viertelsekunde
WARTET_S = 1.0  # läuft der Anfang noch, wenn der Satz da ist: so lange wartet der Auftrag höchstens darauf
KOMMT_S = 6.0  # so lange achtet er nach "doch nicht" noch auf das Fenster, das erst aufgeht
# So beginnt ein Satz, bei dem sich ein zweites Teilstück lohnt. Entscheiden tut weiche.verstehe
_VIELLEICHT = re.compile(r"^(?:kannst|könntest|can|could)\b|^(?:(?:bitte|du|mal|mir|please|jetzt|also)\s+)*(?:öffne?|starte?|mach\w*|geh\w*|hole?|bring\w*|wechs\w*|spring|scroll\w*|blätter\w*|roll\w*|open|launch|go|switch|get|show)\b", re.I)
_FUELL = re.compile(r"^\W*(?:(?:ja|jo|okay|ok|gut|so|alles\s+klar|super|yes|yeah|alright)\b\W*)+(?=\w)", re.I)  # "Morph, okay, öffne ..."
_APP = re.compile(r"\b(?:das\s+Programm|die\s+App|the\s+app)\s+(?=\S)|(?<=\w)[\s-]App\b", re.I)  # "die Spotify App" ist Spotify
_WEITER = re.compile(r"\s*[,;.]?\s+(?:und|dann|danach|anschliessend|and|then)\b\s*(?:(?:dann|danach|then)\b)?|[,;.]\s+", re.I)
_BEDINGT = re.compile(r"^\W*(?:wenn|falls|sobald|sofern|bevor|nachdem|erst|aber|oder|nicht|später|morgen|um|in|if|when|once|unless|before|after|but|or|not|later|tomorrow|at)\b", re.I)
_NEIN = re.compile(r"^(?:\W|\b(?:und|dann|also|ach|äh|ähm|oh|and|then|well)\b)*(?:nein|nee?|nö|doch\s+nicht|lieber\s+nicht|stopp?|halt|vergiss|quatsch|abbrechen|egal|no|nope|never\s+mind|cancel|forget|wait)\b|"
                   r"\b(?:nein|doch\s+nicht|lieber\s+nicht|vergiss\s+(?:es|das)|stopp?|abbrechen|never\s+mind|forget\s+it|cancel)\W*$", re.I)


def erster_teil(text: str) -> tuple[str, str] | None:
    """("Öffne Spotify", "dann such mir Jazz"): der erste Teil und was dahinter kommt. None: Es geht (noch) nicht weiter, oder er hängt an einer Bedingung."""
    m = _WEITER.search(text)
    if m is None or not text[:m.start()].strip() or _BEDINGT.match(rest := text[m.end():]) or _NEIN.search(rest):
        return None
    return text[:m.start()].strip(), rest


class Frueh:
    """d: das Hauptprogramm (__main__.Dirigent). teil() kommt aus dem Erkenner-Faden und kehrt sofort zurück."""

    def __init__(self, d):
        self.d = d
        self._nr = self._zuletzt = None  # die Aufnahme; ihr erster Teil, wie ihn das letzte Teilstück ergab: (Art, Teile)
        self._mal = 0
        self._sperre = threading.Lock()
        self.getan: tuple | None = None  # (Aufnahme, (Art, Teile), Name, zurück)
        self._faden: threading.Thread | None = None
        self._warum = ""  # warum er in dieser Aufnahme (noch) nichts begann
        self._stopps = 0  # wie oft er davor schon anhielt
        self._text = ""
        self._schon = None  # was davon für den Satz gilt, der gerade ausgeführt wird

    # -- während er spricht ------------------------------------------------------------------------------------------------------
    def teil(self, rest: str | None, mit_taste: bool, eigen: bool, nr) -> bool:
        """rest: das bisher Gehörte ohne seinen Namen ("": nur der Name); None: Er wurde nicht angesprochen. True: Gleich nochmals mitschreiben, es fehlt noch etwas."""
        if rest is None or eigen:
            return False
        if nr != self._nr:
            self._nr, self._zuletzt, self._mal, self._warum, self._stopps = nr, None, 0, "", getattr(self.d, "_stopps", 0)
        if self.getan is not None and self.getan[0] == nr:
            return False
        rest = _FUELL.sub("", rest).strip()
        if len(rest.split()) > 1 and not _VIELLEICHT.match(rest):  # beim ersten Wort hörte er vielleicht mitten darin auf
            return False
        if nein := self._darf_nicht(nr):
            self._warum = nein
            return False
        self._mal += 1
        teile = erster_teil(rest)
        was = self._harmlos(teile[0] if teile else rest) if teile or _WEITER.search(rest) is None else None  # noch ohne "und": schon einmal gehört, mehr nicht
        gleich, self._zuletzt = teile is not None and was is not None and was == self._zuletzt, was
        if not gleich:
            self._warum = "der Anfang ist nichts Harmloses" if teile and was is None else "erst einmal gehört"
            return self._mal <= NOCH_MAL
        self._warum = ""
        self._beginne(was, nr)
        return False

    def _angehalten(self, nr) -> bool:
        """Kam ein Stopp, seit dieser Satz begann? Einer von davor hält nur an, was damals lief (d.stopp bleibt bis zum nächsten Auftrag gesetzt)."""
        d = self.d
        return nr == self._nr and getattr(d, "_stopps", 0) != self._stopps or getattr(d, "_stopp_um", -1e9) > d.begann(nr)

    def _darf_nicht(self, nr) -> str:
        """Warum er jetzt nichts von selbst beginnt; "": Er darf."""
        d = self.d
        for grund, gilt in (("er arbeitet gerade", d.beschaeftigt), ("angehalten", lambda: self._angehalten(nr)), ("Hör immer zu ist an", d.immer), ("er schläft", lambda: d.figur.schlaeft),
                            ("eine Karte wartet", lambda: getattr(d.freigabe, "offen", False) or d.chat.karten()), ("ein Plan wartet", lambda: d.plan is not None),
                            ("er nimmt einen Ablauf auf", lambda: getattr(d, "aufnahme", None) is not None), ("etwas ist umkreist", d.umkreise.hat),
                            ("er wartet auf eine Antwort", d.alltag.erwartet_antwort), ("beendet", lambda: getattr(d, "_beendet", False))):
            if gilt():
                return grund
        return ""

    def _harmlos(self, teil: str) -> tuple | None:
        """(Art, Teile), wenn dieser Teil allein ein fester Befehl ist, den man wieder zurücknehmen kann."""
        from .weiche import verstehe
        d = self.d
        teil = _APP.sub("", _FUELL.sub("", teil)).strip(" .!,…")
        b = verstehe(teil, lambda n: d.apps.finde(n) is not None or d.haende.finde_fenster(n) is not None, d.k["ohr"]["weckwoerter"])
        return (b.art, b.teile) if b.art == "oeffnen" or b.art == "sofort" and b.teile[0] in ("zu", "rollen") else None

    def _beginne(self, was: tuple, nr) -> None:
        with self._sperre:
            if self.getan is not None and self.getan[0] == nr:
                return
            self.getan = (nr, was, "", None)
            self._faden = threading.Thread(target=self._tu, args=(was, nr), daemon=True)
            self._faden.start()

    def _tu(self, was: tuple, nr) -> None:
        d, (art, teile) = self.d, was
        ab = time.monotonic()
        try:
            if self._angehalten(nr):
                name, zurueck, self._warum = "", None, "angehalten"
            elif art == "sofort" and teile[0] == "rollen":
                name, zurueck = "", self._rolle(teile)
            else:
                name = programmname(teile[-1])
                zurueck = self._oeffne(teile[-1])
        except Exception as e:  # nur ein Vorsprung: Der ganze Satz kommt gleich
            d.protokoll.schreibe("fehler_frueh", grund=repr(e)[:200])
            zurueck, self._warum = None, "Fehler"
        with self._sperre:
            if self.getan is not None and self.getan[0] == nr:
                self.getan = (nr, was, name, zurueck) if zurueck is not None else None
        if zurueck is not None:
            d.protokoll.schreibe("frueh", art=art, nach_s=round(ab - getattr(d.ohr, "begonnen", {}).get(nr, ab), 2), stuecke=self._mal, dauer_s=round(time.monotonic() - ab, 2))

    def _oeffne(self, name: str):
        """Startet das Programm oder holt sein Fenster und wartet nicht darauf. Gibt, wie es zurückgeht; None: nichts getan."""
        d, w, h = self.d, self.d.werkzeuge, self.d.haende
        if w.fester_schirm(h.monitore()) is not None:  # neue Fenster gehören auf den gewählten Bildschirm: Das kann nur der gewöhnliche Weg
            self._warum = "fester Arbeitsbildschirm"
            return None
        ziel, alt, vorn, namen = w._oeffne_ziel(name), h.fenster(), getattr(h, "vorn_merken", lambda: None)(), w._namen_von(name)
        offen = next((f for f in alt if w._passt(f, namen) and f.titel.strip()), None) if not ziel else None
        if offen is not None and gesperrt(offen.prozess, offen.titel, d.k.regeln):
            self._warum = "gesperrt"
            return None
        if pruefe("oeffne", {"name": name, **({"url": ziel} if ziel else {}), "ziel": w._oeffne_programm(name)}, Lage(titel=name), d.k.regeln).art != ERLAUBT:
            self._warum = "braucht eine Karte"
            return None
        if offen is not None:
            if getattr(offen, "hwnd", None) == vorn:
                self._warum = "ist schon vorn"
                return None
            h.platziere(offen, "vorn")
        elif d.apps.finde(name) is None or not d.apps.oeffne(name)[0]:
            self._warum = "liess sich nicht öffnen"
            return None
        d._zeig_nur(T("frueh.fenster" if offen is not None else "frueh.oeffne", name=programmname(name)))
        war_klein, hwnds = offen is not None and getattr(offen, "klein", False), {getattr(f, "hwnd", None) for f in alt}

        def zurueck() -> None:
            ende = time.monotonic() + (KOMMT_S if offen is None and not ziel else 0.0)
            while True:
                da = [f for f in h.fenster() if w._passt(f, namen) and (getattr(f, "hwnd", None) not in hwnds or war_klein) and not getattr(f, "klein", False)] if not ziel else []
                for f in da:
                    h.platziere(f, "minimiert")
                if da or time.monotonic() >= ende or d.beschaeftigt():
                    break
                time.sleep(0.2)
            f = next((f for f in h.fenster() if getattr(f, "hwnd", None) == vorn), None)
            if f is not None and not d.beschaeftigt():
                h.vorn_zurueck(vorn)
        return zurueck

    def _rolle(self, teile: tuple):
        from . import sofort
        from .weiche import Befehl
        if self.d.stopp.is_set():  # von davor: Solange rührt sofort.tu nichts an
            self._warum = "angehalten"
            return None
        if not sofort.tu(self.d, Befehl("sofort", "", teile)):
            return None
        gegen = ("rollen", "rauf" if teile[1] == "runter" else "runter", *teile[2:])
        return lambda: sofort.tu(self.d, Befehl("sofort", "", gegen))

    # -- der Satz ist da ------------------------------------------------------------------------------------------------------------
    def satz(self, text: str, nr) -> None:
        """Vom Hauptprogramm, vor allem anderen: Bleibt, was er schon begann? text: der ganze Satz ohne seinen Namen; "" heisst, es wurde keiner."""
        self._text, self._schon = "", None
        if nr is None:
            return
        if self.getan is None or self.getan[0] != nr:
            self._warum_nicht(text, nr)
            return
        if self._faden is not None:
            self._faden.join(WARTET_S)
        with self._sperre:
            getan, self.getan = self.getan, None
        if getan is None or getan[3] is None:
            self._warum_nicht(text, nr)
            return
        text = _FUELL.sub("", text)
        m = _WEITER.search(text)
        gilt = bool(text) and self._harmlos(text[:m.start()] if m else text) == getan[1] and not (m and _NEIN.search(text[m.end():]))
        self.d.protokoll.schreibe("frueh_gilt", gilt=gilt)
        if gilt:
            self._schon = getan[1]
            self._text = f"Schon getan, noch während er sprach: {'geblättert' if getan[1][1][0] == 'rollen' else getan[2] + ' geöffnet oder nach vorn geholt'}. Tun Sie das nicht nochmals, machen Sie mit dem Rest weiter."
            return
        if getan[2]:
            self.d._zeig_nur(T("frueh.zurueck", name=getan[2]))
        threading.Thread(target=self._zurueck, args=(getan[3],), daemon=True).start()

    def _warum_nicht(self, text: str, nr) -> None:
        """Eine Zeile fürs Protokoll, wenn es sich bei diesem Satz gelohnt hätte. Ohne ein Wort davon."""
        teile = erster_teil(_FUELL.sub("", text)) if text else None
        if teile is None or not _VIELLEICHT.match(teile[0]) or self._harmlos(teile[0]) is None:
            return
        war = nr == self._nr
        grund = self._warum if war and self._warum else self._darf_nicht(nr) or ("schreibt nicht mit" if getattr(self.d.ohr, "mitschreiben", None) is False else "während er sprach kam kein Stück davon")
        self.d.protokoll.schreibe("frueh_nicht", grund=grund, stuecke=self._mal if war else 0)

    def _zurueck(self, zurueck) -> None:
        try:
            zurueck()
        except Exception as e:
            self.d.protokoll.schreibe("fehler_frueh", grund=repr(e)[:200])

    def schon(self, name: str) -> bool:
        """Ist dieser feste Befehl ("Öffne YouTube und Stimme aus") damit schon getan? Eine Seite ginge sonst zweimal auf."""
        return self._schon is not None and self._schon[0] == "oeffnen" and self._schon[1] == (name,)

    def text(self) -> str:
        """Für Claude, mit genau diesem Auftrag (werkzeuge.wissen_text)."""
        return self._text
