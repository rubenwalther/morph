"""Zeigen, worum es geht, während er davon redet (Werkzeug `zeige` mit stellen; Schalter [versuche] zeigen, Vorgabe an).

Beantwortet Claude etwas aus einer Stelle auf einer Seite, in einem PDF oder in einem langen Text, sagt er sie mit deren Wortlaut. Das Programm
1. gleitet hin, wenn sie nicht zu sehen ist, so dass man merkt, ob es nach oben oder unten geht: ohne Maus über Windows (uia_zeigen.py). Nennt ein Programm seinen Text nicht, mit dem Mausrad zu dem
   Ausschnitt, den `dokument` dort aufnahm,
2. markiert die Stelle auf der Seite selbst, mit denselben Marken wie `zeichne` (haften.py, web/marken.js), und daraus wächst ein vergrössertes Bild von eben und legt sich daneben, nie auf die Stelle; ein
   Pfeil verbindet beide. Nur eine Überschrift oder Folie kommt ohne Bild aus. Immer steht die Figur daneben und zeigt darauf: Ein Strich auf einer vollen Seite genügt nie. Fragt der Nutzer gleich
   nochmals nach derselben Stelle, war es nicht deutlich genug, und das Bild wird grösser. Am Programm verstellt sich nichts,
3. spricht den Satz dazu, wie eine Erklärung an der Tafel: Man darf hineinreden, und "Stopp" gilt sofort,
4. lässt sie stehen, bis man sie in Ruhe gelesen hat, und solange die Maus darauf ist. Klickt oder rollt der Nutzer, gilt das sofort. Dann geht es mit dem nächsten Satz zur nächsten Stelle.
Am Schluss bleibt die Seite dort: Wer fragt, wo etwas steht, will danach dort sein. Nur wenn Claude es für eine Auskunft nebenbei hält (zurueck), gleitet sie wieder dorthin, wo sie war, ausser der Nutzer
hat inzwischen selbst gerollt oder geklickt.

Nie im Weg: Bei einem Film, Spiel, Vortrag, auf gesperrten Seiten und solange der Nutzer selbst tippt oder rollt, sagt er nur seine Sätze. Ob das Zeigen hilft, entscheidet Claude am Sinn;
hier hängt nichts an Wörtern.

Sicherheit: Es wird nur gelesen, gerollt und gezeichnet, nie geklickt, getippt oder gesendet. Der Wortlaut ist blosser Suchtext. Das Bild der Lupe geht nur an die Bühne, Gesperrtes ist darauf schwarz.
"""
from __future__ import annotations

import queue
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, replace

from .haften import deckung

STELLEN_MAX, SATZ_MAX = 6, 600
HIN_S, ZURUECK_S = 9.0, 6.0  # so lange darf Windows brauchen, um eine Stelle zu finden und hinzugleiten; und um alles zurückzustellen
TUT_S, TUT_WARTE_S = 1.0, 1.2  # tippte oder rollte der Nutzer vor so kurzer Zeit noch, wartet er kurz (es war vielleicht nur die Sprechtaste); geht es weiter, zeigt er nichts
# Höhe einer Zeile in Pixeln bei 100 Prozent Skalierung. Das vergrösserte Bild ist der Normalfall: Eine Zeile Fliesstext (18 Pixel) findet man auf einer vollen Seite nicht, auch wenn sie unterstrichen
# ist (auf 3440 x 1440). Nur was höher ist als KLEIN, eine Überschrift oder eine Folie, sieht man von selbst. Je breiter der Bildschirm, desto kleiner wirkt Text: Darum zählt auch er
KLEIN, KLEIN_BREIT = 26.0, 0.009
ZIEL, ZIEL_BREIT = 34.0, 0.0125  # so hoch wird sie im Bild daneben
MAL_MIN, MAL_MAX = 1.6, 3.0  # weniger zeigte nicht mehr als die Seite selbst, mehr wird unscharf
NOCHMAL_S, NOCHMAL_MAL, NOCHMAL_MAX = 180.0, 1.4, 4.0  # fragt er so bald nach derselben Stelle, wird das Bild jedes Mal so viel grösser, höchstens so gross
DING_BREIT, DING_HOCH = 0.4, 0.25  # etwas ohne Text (ein Bild, ein Bereich), das so viel vom Bildschirm einnimmt, findet man auch so
ZEIGT_S = 12.0  # kreist `zeichne` etwas ein, stehen Bild und Figur so lange daneben
LUPE_BREIT, LUPE_HOCH = 0.72, 0.5  # so viel vom Bildschirm darf das Bild höchstens bedecken
LUFT, RAND = 46, 14  # so weit liegt es neben der Stelle (Platz für den Pfeil) und vom Rand des Bildschirms weg, bei 100 Prozent
ZWISCHEN_S, DANACH_S, DANACH_MAX_S, JE_ZEICHEN_S = 1.5, 4.0, 14.0, 0.06  # nach dem letzten Wort bleibt eine Stelle mindestens noch so lange, bevor die nächste kommt; die letzte so lange; ein langer Wortlaut länger
RUND, RUND_BIS = 200, 2.2  # ein Knopf oder ein Symbol bekommt bei Aurora ein rundes Glas, mindestens so gross; länglicher als so viel zu eins ist es keines
KURZ_MAX = 80  # so lang darf die Antwort auf dem Schild am Rand des Bildes sein
STRICHE_MAX = 3  # so viele Zeilen unterstreicht er einzeln; ein längerer Abschnitt bekommt einen Rahmen
MAUS_MAX_S = 120.0  # liegt die Maus darauf, wartet er höchstens so lange mit der nächsten Stelle
MARKE_S, LANG_S = 45.0, 900.0  # so viel länger als das Bild bleibt die Marke auf der Seite; solange er redet, hat sie kein Ende
SEINS = "Der Nutzer rollt oder klickt selbst, darum bleibt alles, wie er es hat"
_LIEGT: list = []  # Gang._faden_zu
KURZ = 24  # so viele Zeichen (ohne Leerraum) muss der Anfang haben, wenn sich nur er finden lässt

_GLEICH = str.maketrans({**dict.fromkeys("\u201c\u201d\u201e\u201f\u00ab\u00bb\u2033", '"'), **dict.fromkeys("\u2018\u2019\u201a\u201b\u2039\u203a\u2032", "'"), **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-")})


@dataclass(frozen=True)
class Fund:
    """Wo etwas steht, in echten Pixeln."""
    kasten: tuple[int, int, int, int]
    zeile: float  # Höhe einer Zeile; 0 heisst unbekannt
    sicht: tuple[int, int, int, int]  # der Teil des Fensters, in dem Inhalt zu sehen ist
    gerollt: bool = False
    zeilen: tuple = ()  # jede Zeile des Wortlauts für sich, von oben nach unten: Bricht er um, steht er rechts aussen und links aussen, und ein Rahmen um beides umfasste die halbe Seite
    skala: float = 1.0  # Skalierung von Windows dort: 1.5 heisst 150 Prozent


def zusammen(a, b) -> tuple | None:
    """Wo sich zwei Rechtecke überdecken."""
    l, o, r, u = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (l, o, r, u) if r > l and u > o else None


def huelle(kaesten) -> tuple:
    return min(k[0] for k in kaesten), min(k[1] for k in kaesten), max(k[2] for k in kaesten), max(k[3] for k in kaesten)


def zeilen_aus(kaesten) -> tuple:
    """Windows nennt oft mehrere Stücke je Zeile (ein fettes Wort): Was auf gleicher Höhe steht, ist eine Zeile."""
    aus: list[tuple] = []
    for k in sorted(kaesten, key=lambda k: (k[1], k[0])):
        if aus and min(aus[-1][3], k[3]) - max(aus[-1][1], k[1]) > 0.5 * min(aus[-1][3] - aus[-1][1], k[3] - k[1]):
            aus[-1] = huelle((aus[-1], k))
        else:
            aus.append(tuple(k))
    return tuple(aus)


def drin(zeile, sicht) -> bool:
    """Ist diese Zeile zu sehen? Hinauf und hinunter ganz, zur Seite genügt ein Stück."""
    q = zusammen(zeile, sicht)
    return q is not None and q[3] - q[1] >= 0.9 * (zeile[3] - zeile[1])


def _eng(text: str) -> tuple[str, list[int]]:
    """Der Text ohne Leerraum und Unsichtbares, klein, mit einfachen Anführungszeichen und Strichen; dazu, wo jedes Zeichen im Original steht."""
    zeichen, wo = [], []
    for i, z in enumerate(text.translate(_GLEICH)):  # tauscht Zeichen um Zeichen, die Stellen bleiben
        if z.isspace() or ord(z) > 127 and unicodedata.category(z) in ("Cf", "Co", "Cn"):
            continue
        for k in z.casefold():
            zeichen.append(k)
            wo.append(i)
    return "".join(zeichen), wo


def finde_text(text: str, wortlaut: str, hoechstens: int = 40) -> list[tuple[int, int]]:
    """Wo der Wortlaut im Text steht (Anfang, Ende). Umbrüche, Abstände, Gross und Klein und die Art der Anführungszeichen zählen nicht. Steht er nicht ganz da (Claude kürzte mit "..." oder
    schrieb hinten etwas anders ab), genügt ein Anfang, der lang genug ist."""
    ganz, wo = _eng(text)
    teile = [t for t in re.split(r"\u2026|\.{3,}|\[\.*\]", wortlaut) if t.strip()]
    versuche = [_eng(wortlaut)[0], *(_eng(t)[0] for t in teile[:1])]
    worte = wortlaut.split()
    versuche += [_eng(" ".join(worte[:n]))[0] for n in (len(worte) * 2 // 3, len(worte) // 2)]
    for i, w in enumerate(versuche):
        if not w or i and len(w) < KURZ:
            continue
        aus, ab = [], 0
        while len(aus) < hoechstens and (ab := ganz.find(w, ab)) >= 0:
            aus.append((wo[ab], wo[ab + len(w) - 1] + 1))
            ab += len(w)
        if aus:
            return aus
    return []


@dataclass(frozen=True)
class Lupe:
    """Ein vergrössertes Bild neben einer Stelle, alles in echten Pixeln."""
    ausschnitt: tuple[int, int, int, int]
    mal: float
    ort: tuple[int, int, int, int]


def lesezeit(wortlaut: str) -> float:
    """So lange braucht man in Ruhe, nachdem er zu Ende geredet hat."""
    return min(max(2.0 + JE_ZEICHEN_S * len(wortlaut), DANACH_S), DANACH_MAX_S)


def klein_bis(schirm: tuple[int, int, int, int], skala: float) -> float:
    """So hoch darf eine Zeile auf diesem Bildschirm sein und gilt noch als klein."""
    return max(KLEIN * skala, KLEIN_BREIT * schirm[2])


def gross_genug(fund: Fund, schirm: tuple[int, int, int, int]) -> bool:
    k = fund.kasten
    if fund.zeile:
        return fund.zeile > klein_bis(schirm, fund.skala)
    return k[2] - k[0] > DING_BREIT * schirm[2] or k[3] - k[1] > DING_HOCH * schirm[3]


def lupe(fund: Fund, schirm: tuple[int, int, int, int], gross: bool | None = None, nochmal: int = 0, rund: bool = False) -> Lupe | None:
    """None: Der Text ist wirklich gross, oder daneben ist kein Platz. rund: ein quadratischer Ausschnitt, die Mitte ist die Stelle. schirm: wo es liegen darf (links, oben, breite, hoehe). gross: was Claude dazu sagt. nochmal: wie oft er eben schon danach fragte."""
    l, o, b, h = schirm
    if gross is False or not gross and not nochmal and gross_genug(fund, schirm):
        return None
    k, luft, rand = fund.kasten, LUFT * fund.skala, RAND * fund.skala
    zeile = fund.zeile or min(k[3] - k[1], klein_bis(schirm, fund.skala))  # ein Kreis um etwas im Bild: Wie hoch die Schrift darin ist, weiss niemand
    soll = min(min(max(max(ZIEL * fund.skala, ZIEL_BREIT * b) / zeile, MAL_MIN), MAL_MAX) * NOCHMAL_MAL ** nochmal, NOCHMAL_MAX)
    plaetze = {"unten": (LUPE_BREIT * b, o + h - rand - k[3] - luft), "oben": (LUPE_BREIT * b, k[1] - o - rand - luft), "rechts": (l + b - rand - k[2] - luft, LUPE_HOCH * h), "links": (k[0] - l - rand - luft, LUPE_HOCH * h)}
    beste = None
    for wo, (breit, hoch) in plaetze.items():
        breit, hoch = min(breit, LUPE_BREIT * b), min(hoch, LUPE_HOCH * h)
        mal = min(soll, breit / (k[2] - k[0] + zeile), hoch / (k[3] - k[1] + zeile))
        if mal >= MAL_MIN - 0.01 and (beste is None or mal > 1.15 * beste[0]):  # am liebsten darunter: Dort geht der Blick ohnehin hin
            beste = mal, wo, breit, hoch
    if beste is None:
        return None
    mal, wo, breit_max, hoch_max = beste
    # etwas darum herum, damit man sieht, wo man ist: eine Zeile darüber und darunter, und mindestens rund fünfzig Zeichen breit
    breit, hoch = min(max(k[2] - k[0] + 3 * zeile, 26 * zeile), breit_max / mal), min(k[3] - k[1] + 3.4 * zeile, hoch_max / mal)
    if rund:
        breit = hoch = min(max(max(k[2] - k[0], k[3] - k[1]) + 2.2 * zeile, RUND * fund.skala / mal), breit_max / mal, hoch_max / mal)
    grenze = zusammen(fund.sicht, (l, o, l + b, o + h)) or (l, o, l + b, o + h)

    def spanne(mitte: float, lang: float, von: float, bis: float) -> tuple[int, int]:
        lang = min(lang, bis - von)
        a = min(max(mitte - lang / 2, von), bis - lang)
        return round(a), round(a + lang)
    mx, my = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
    (x, x2), (y, y2) = spanne(mx, breit, grenze[0], grenze[2]), spanne(my, hoch, grenze[1], grenze[3])
    if x2 - x <= 8 or y2 - y <= 8:
        return None
    gb, gh = (x2 - x) * mal, (y2 - y) * mal
    if wo in ("unten", "oben"):
        (ol, o_r), oo = spanne((x + x2) / 2, gb, l + rand, l + b - rand), k[3] + luft if wo == "unten" else k[1] - luft - gh
    else:
        (oo, _), ol = spanne(my, gh, o + rand, o + h - rand), k[2] + luft if wo == "rechts" else k[0] - luft - gb
        o_r = ol + gb
    return Lupe((x, y, x2, y2), round(mal, 3), (round(ol), round(oo), round(o_r), round(oo + gh)))


def gesagtes(eingabe) -> str:
    """Der Schlusssatz, wenn mit diesem Aufruf alles gesagt ist: seine Sätze. Gesprochen sind sie schon (satzstrom.gehoert)."""
    if not isinstance(eingabe, dict) or eingabe.get("fertig") is not True or not isinstance(eingabe.get("stellen"), list):
        return ""
    return " ".join(s["satz"].strip()[:SATZ_MAX] for s in eingabe["stellen"] if isinstance(s, dict) and isinstance(s.get("satz"), str) and s["satz"].strip())


class Faden:
    """Ein Faden für einen Aufruf: Was Windows hergibt, gilt nur in dem Faden, in dem es entstand, und ein Programm, das nicht antwortet, hält nur ihn auf."""

    def __init__(self):
        self._post: queue.Queue = queue.Queue()
        self.haengt = False
        threading.Thread(target=self._lauf, daemon=True, name="zeigen").start()

    def _lauf(self) -> None:
        while (auftrag := self._post.get()) is not None:
            tue, kasten, fertig = auftrag
            try:
                kasten.append(tue())
            except Exception as e:
                e.__context__ = None  # was Windows hergab, muss auch hier wieder vergehen, nicht erst mit dem Fehler im anderen Faden
                kasten.append(e.with_traceback(None))
            fertig.set()

    def rufe(self, tue, frist_s: float, halt=lambda: None):
        """Das Ergebnis; wirft, was darin schiefging. halt: ruft er beim Warten, wirft bei einem Stopp."""
        if self.haengt:
            raise OSError("Das Programm antwortet nicht")
        kasten, fertig, ende = [], threading.Event(), time.monotonic() + frist_s
        self._post.put((tue, kasten, fertig))
        while not fertig.wait(0.02):
            halt()
            if time.monotonic() > ende:
                self.haengt = True
                raise OSError("Das Programm antwortet nicht")
        if isinstance(kasten[0], Exception):
            raise kasten[0]
        return kasten[0]

    def zu(self, zuletzt=lambda: None) -> None:
        """zuletzt: läuft noch in ihm, danach ist er zu Ende."""
        self._post.put((zuletzt, [], threading.Event()))
        self._post.put(None)


class Zeigen:
    """w: werkzeuge.Werkzeuge. Ein Aufruf von `zeige` mit stellen."""

    def __init__(self, w):
        self.w = w
        self._gezeigt: list[tuple] = []  # (wann, Fenstertitel, Wörter des Wortlauts, Kasten, wie oft schon)

    def schon_gefragt(self, vorn: tuple, wortlaut: str, kasten: tuple) -> int:
        """Wie oft er in den letzten Minuten schon zu dieser Stelle ging: Fragt der Nutzer gleich nochmals danach, war es nicht deutlich genug. Claude schreibt den Wortlaut dabei selten ganz gleich ab."""
        jetzt, worte = time.monotonic(), frozenset(re.findall(r"\w+", wortlaut.casefold()))
        self._gezeigt = [g for g in self._gezeigt if jetzt - g[0] < NOCHMAL_S]

        def dieselbe(g: tuple) -> bool:
            if g[1] != vorn[1]:
                return False
            return len(worte & g[2]) >= 0.5 * min(len(worte), len(g[2])) if worte and g[2] else deckung(kasten, g[3]) > 0.3
        davor = [g for g in self._gezeigt if dieselbe(g)]
        mal = max((g[4] for g in davor), default=-1) + 1
        self._gezeigt = [g for g in self._gezeigt if g not in davor] + [(jetzt, vorn[1], worte, kasten, mal)]
        return mal

    def tu(self, stellen: list, zurueck: bool = False) -> str:
        from .werkzeuge import FalscheEingabe
        w = self.w
        if not stellen or not any(s.get("satz", "").strip() for s in stellen):
            raise FalscheEingabe("stellen braucht je einen satz: Er wird gesprochen, während die Stelle zu sehen ist.")
        if w.fuehrung.an or w.fuehrung.nur_zeigen:
            raise FalscheEingabe("Im geführten Modus zeigen Sie mit `fuehre`.")
        saetze = [s.get("satz", "").strip()[:SATZ_MAX] for s in stellen]
        w.claude_spricht(" ".join(saetze))
        getattr(w.mund, "vorbereiten", lambda text: None)(saetze[0] or " ".join(saetze))  # der Ton entsteht schon, während er hinscrollt
        gang, warum = self._gang()
        w.dazwischen.clear()
        w.erklaert, w._verweilt = True, None  # wie an der Tafel: Wer hineinredet, hält ihn an, und "Weiter" geht
        fehlt, steht = [], ""
        try:
            with w._fremd():  # so lange redet er, das zählt nicht zur Grenze des Auftrags
                for n, s in enumerate(stellen):
                    w._halt_bei_stopp()
                    w._stand_erklaerung = f" bei: \"{saetze[n]}\"." + (f" Noch nicht gesagt: \"{' '.join(saetze[n + 1:])[:900]}\"" if n + 1 < len(saetze) else "")
                    if n + 1 < len(saetze) and saetze[n + 1]:
                        getattr(w.mund, "vorbereiten", lambda text: None)(saetze[n + 1])
                    da = gang is not None and gang.hin(s)
                    seit = time.monotonic()
                    if not da and any(k in s for k in ("wortlaut", "x", "ausschnitt")):
                        fehlt.append(n + 1)
                    if saetze[n]:
                        w._sprich_und_warte(saetze[n], 0.0)
                        w.schon_gesagt(saetze[n])
                    if da and n + 1 < len(stellen):
                        gang.lass_lesen(max(ZWISCHEN_S, lesezeit(s.get("wortlaut", "")) - (time.monotonic() - seit)))
                    elif da and gang.geht_zurueck(zurueck):
                        gang.lass_lesen(lesezeit(s.get("wortlaut", "")))
            w._stand_erklaerung = ""
        finally:
            w.lektion_ende()
            if gang is not None:
                steht = gang.ende(zurueck, lesezeit(stellen[-1].get("wortlaut", "")))
        if gang is None:
            w.protokoll.schreibe("zeigen", gezeigt=False, grund=warum)
        warum = warum or (gang.warum if gang is not None else "")
        if not fehlt:
            return f"OK, gesagt und gezeigt. {steht}".strip()
        welche = "Gezeigt wurde nichts" if len(fehlt) == len(stellen) else f"Nicht gezeigt: Stelle {', '.join(map(str, fehlt))}"
        return f"OK, alle Sätze sind gesagt. {welche}: {warum or 'Der Wortlaut war dort nicht zu finden'}. Nicht nochmals sagen. {steht}".strip()

    def zu_marke(self, gezeichnet: list[dict]) -> "Gang | None":
        """`zeichne` kreist auf einem Fenster genau eine Stelle ein: Auch das ist ein Zeigen, mit demselben Bild daneben und demselben Pfeil. Ergänzt die Form; None: Es bleibt die blosse Marke."""
        w, f = self.w, gezeichnet[0]
        if len(gezeichnet) != 1 or f["form"] not in ("kreis", "rahmen", "unterstrich") or w._schaut_zu():
            return None
        a, l, o, r, u = w.abbild, min(f["x"], f["x2"]), min(f["y"], f["y2"]), max(f["x"], f["x2"]), max(f["y"], f["y2"])
        if f["form"] == "unterstrich" and u - o < 6:  # der Text steht darüber
            o = u - round(max(KLEIN_BREIT * a.breite, 18))
        if r - l < 4 or u - o < 4:
            return None
        g = Gang.__new__(Gang)
        g.w, g._marken = w, []
        lage = w.haende.lage_vorn()
        g.nochmal = self.schon_gefragt((None, lage.titel, lage.prozess), "", (l, o, r, u))
        mal, warum = g.dazu(Fund((l, o, r, u), 0.0, w.fenster_rahmen() or (a.links, a.oben, a.links + a.breite, a.oben + a.hoehe)), a, gezeichnet)
        w.protokoll.schreibe("zeigen", weg="zeichne", schirm=[a.breite, a.hoehe], kasten=[r - l, u - o], form=f["form"], nochmal=g.nochmal, lupe=mal, **({"ohne_lupe": warum} if warum else {}))
        return g

    def _gang(self) -> tuple["Gang | None", str]:
        """Der Gang durch das vordere Fenster, oder warum er gerade nichts zeigt."""
        from .werkzeuge import FalscheEingabe
        w = self.w
        if w._schaut_zu():
            return None, "Der Nutzer schaut gerade etwas, spielt oder präsentiert"
        tat_vor = getattr(w.haende, "tat_vor", lambda: 1e9)
        if w._seine_zeit() or not w._warte(lambda: tat_vor() >= TUT_S, TUT_WARTE_S, takt=0.05):
            return None, "Der Nutzer benutzt Maus und Tastatur gerade selbst"
        try:
            return Gang(w, w.dokument._vorn()), ""
        except FalscheEingabe as e:  # gesperrt, oder vorn liegt sein eigenes Fenster
            return None, str(e).rstrip(".")


class Gang:
    """Von Stelle zu Stelle in einem Fenster, und alles wieder zurück."""

    def __init__(self, w, kennung: tuple):
        from .werkzeuge import FalscheEingabe, Gestoppt
        self.w, self.vorn = w, kennung
        self.nochmal = 0  # wie oft er eben schon nach dieser Stelle fragte
        self.frei, self.seins, self.warum = True, False, ""  # frei: Der Nutzer hat noch nichts selbst getan, und das Fenster ist noch da; seins: Er rollte oder klickte selbst
        self.zeigte, self.gerollt, self.rad = False, False, None
        self._marken: list[str] = w.marken.gezeigte()  # steht die Stelle von vorhin noch da, geht sie, bevor er rollt, oder gleitet zur neuen
        self._bild = (getattr(w.augen, "nummer", None), w.abbild, w._bild_um, w._neu_hinsehen)  # was Claude zuletzt sah und wann: Dafür gelten seine Koordinaten
        if w.abbild is None:
            w.neues_bild()
        self.faden = self.ansicht = None
        if (neue := getattr(w.haende, "ansicht", None)) is not None:
            self.faden, da = Faden(), False
            try:
                self.ansicht = self.faden.rufe(neue, HIN_S, w._halt_bei_stopp)
                if kennung[2].lower() in w.regeln.browser and self._gesperrt(self.faden.rufe(self.ansicht.adresse, HIN_S, w._halt_bei_stopp)):
                    raise FalscheEingabe("Diese Seite ist gesperrt.")
                da = True
            except (Gestoppt, FalscheEingabe):
                raise
            except Exception as e:  # Windows gibt hier nichts her: Dann zeigt er nur, was Claude mit Koordinaten nennt
                self._melde(e)
            finally:
                if not da:
                    self._faden_zu()
        self._merke_eingaben()

    def _faden_zu(self) -> None:
        """Was Windows hergab, geht in dem Faden, in dem es entstand: Anderswo losgelassen, stürzte vielleicht das ganze Programm ab. Hängt der Faden, bleibt es für immer liegen."""
        if self.faden is None:
            return
        halter, self.ansicht = [self.ansicht], None
        if self.faden.haengt:
            _LIEGT.append(halter)
        self.faden.zu(halter.clear)
        self.faden = None

    def _gesperrt(self, adresse: str) -> bool:
        from .pfoertner import gesperrte_seite_im_text
        return bool(gesperrte_seite_im_text(re.sub(r"^\w+://", "", adresse or "").split("/")[0], self.w.regeln))

    def _melde(self, e: Exception) -> None:
        self.w.protokoll.schreibe("fehler", name="zeigen", grund=repr(e)[:200])

    # -- wer rollt hier? -------------------------------------------------------------------------------------------------------
    def _eingaben(self) -> tuple | None:
        """Wie oft der Nutzer klickte, rollte und blätterte. Dass eine Taste gedrückt wurde, zählt nicht: Das ist meist die Sprech- oder die Stopptaste."""
        welt = getattr(self.w.haende, "welt", None)
        if welt is None:
            return None
        z = welt.eingaben()
        return z.klicks, z.rad, z.blaettern, z.klick_ort

    def _merke_eingaben(self) -> None:
        self._davor = self._eingaben()

    def _er_tat_was(self) -> bool:
        """Klickte er in dieses Fenster, oder rollte er? Ein Rad errät Windows nur (haften.Fensterwelt), auch die Stopptaste sieht so aus: Darum zählt es erst, wenn die Seite wirklich anders steht."""
        jetzt, davor = self._eingaben(), self._davor
        if jetzt is None or davor is None or jetzt[:3] == davor[:3]:
            return False
        if jetzt[0] != davor[0] and self.w.haende.welt.fenster_bei(*jetzt[3]) == self.vorn[0]:  # nicht auf die Bühne (das Kreuz an der Marke), nicht anderswo
            return True
        if jetzt[1:3] != davor[1:3] and not self._unberuehrt():
            return True
        self._davor = jetzt
        return False

    def _weiter(self) -> bool:
        """Beim Gleiten, viele Male je Sekunde: Ein Stopp hält an, und dreht oder klickt der Nutzer selbst, gehört die Seite ihm."""
        jetzt = self._eingaben()
        if jetzt is not None and self._davor is not None and jetzt[:2] != self._davor[:2]:
            self.frei, self.seins, self.warum = False, True, SEINS
        return not self.seins and not self.w.stopp.is_set()

    def lass_lesen(self, sekunden: float) -> None:
        """Er hat zu Ende geredet, die Stelle bleibt noch: so lange, und solange die Maus darauf ist. Redet, klickt oder rollt der Nutzer, ist es sofort vorbei."""
        w, seit = self.w, time.monotonic()
        while (vorbei := time.monotonic() - seit) < MAUS_MAX_S and (vorbei < sekunden or w.marken.unter_maus(self._marken)):
            w._halt_bei_stopp()
            if w.dazwischen.is_set() or w.hoert_zu() or not self._noch_hier() or self._marken and not any(w.marken.form(i) for i in self._marken):
                return
            time.sleep(0.05)

    def _unberuehrt(self) -> bool:
        """Steht der Inhalt noch dort, wo er ihn liess?"""
        try:
            return self.rad.steht() if self.rad is not None else self.ansicht is not None and self.faden.rufe(self.ansicht.steht, ZURUECK_S)
        except Exception as e:  # das Programm antwortet nicht: Im Zweifel war es der Nutzer
            self._melde(e)
            return False

    def _noch_hier(self) -> bool:
        """Darf er hier noch rollen? Einmal nein heisst nein, bis zum Ende dieses Aufrufs."""
        if not self.seins and self._er_tat_was():
            self.frei, self.seins, self.warum = False, True, SEINS
        elif self.frei and not self._vorn():
            self.frei, self.warum = False, "Ein anderes Fenster kam nach vorn"
        return self.frei

    def _vorn(self) -> bool:
        merken = getattr(self.w.haende, "vorn_merken", None)
        return merken is None or merken() == self.vorn[0]

    # -- hin -------------------------------------------------------------------------------------------------------------------
    def hin(self, s: dict) -> bool:
        """Zeigt eine Stelle. False: Sie ist nicht zu sehen, und nichts zeigt auf etwas Falsches."""
        from .werkzeuge import Gestoppt, MausWeg
        w, fund = self.w, None
        if not self._noch_hier():
            self._marken_weg()
            return False
        try:
            wortlaut = str(s.get("wortlaut") or "").strip()[:2000]
            if wortlaut and self.ansicht is not None:
                fund = self.faden.rufe(lambda: self.ansicht.zeige(wortlaut, self._marken_weg, self._weiter), HIN_S, w._halt_bei_stopp)
            if fund is None and all(k in s for k in ("x", "y", "x2", "y2")):
                fund = self._kasten(s)
            if fund is None:
                w.protokoll.schreibe("zeigen", gefunden=False, grund=getattr(self.ansicht, "grund", "") or "keine Stelle genannt", rollbar=len(getattr(self.ansicht, "roller", ())), prozess=self.vorn[2])
                self._marken_weg()
                return False
            self.nochmal = w.zeigen.schon_gefragt(self.vorn, wortlaut, fund.kasten)
            self._zeig(fund, s.get("gross"), " ".join(str(s.get("kurz") or "").split())[:KURZ_MAX])
            w.merke_gezeigt(wortlaut, str(s.get("satz") or ""))
        except Exception as e:  # nur zum Zeigen: Die Antwort hört er trotzdem. Ein Stopp gilt immer, dass er die Maus nahm, nicht
            if isinstance(e, Gestoppt) and not isinstance(e, MausWeg):
                raise
            self._melde(e)
            self._marken_weg()
            return False
        self.zeigte = True
        return True

    def _kasten(self, s: dict) -> Fund | None:
        """Eine Stelle, die Claude mit Koordinaten nennt: im letzten Bild, oder in einem der Ausschnitte, die `dokument` durchgeblättert hat."""
        from .dokument import Durchblick
        w, punkte = self.w, (min(s["x"], s["x2"]), min(s["y"], s["y2"]), max(s["x"], s["x2"]), max(s["y"], s["y2"]))
        if s.get("ausschnitt"):
            self._marken_weg()
            if self.rad is None:
                self.rad = Durchblick.oeffne(w.dokument, self.vorn)
            kasten = self.rad.geh_zu(int(s["ausschnitt"]), punkte) if self.rad is not None else None
            self._merke_eingaben()  # sein eigenes Rad zählt Windows auch als Eingabe
            w._loslassen()  # beim Reden gehört die Maus wieder dem Nutzer
            if kasten is None:
                return None
            return Fund(kasten, 0.0, self.rad.sicht(), True)
        if self.ansicht is not None:  # die Koordinaten gelten für das Bild von vorher: Hat er seither gerollt, geht es zuerst zurück
            self.faden.rufe(self.ansicht.zurueck, ZURUECK_S, w._halt_bei_stopp)
        a = self._bild[1] or w.abbild
        l, o, r, u = (*a.zum_schirm(*punkte[:2]), *a.zum_schirm(*punkte[2:]))
        rahmen = w.fenster_rahmen() or (a.links, a.oben, a.links + a.breite, a.oben + a.hoehe)
        return Fund((l, o, r, u), 0.0, rahmen) if r > l and u > o else None

    def _zeig(self, fund: Fund, gross: bool | None, kurz: str = "") -> None:
        w, k = self.w, fund.kasten
        mitte = (k[0] + k[2]) // 2, (k[1] + k[3]) // 2
        if not w.abbild.drin(*mitte) and hasattr(w.augen, "wechsel_zu") and w.augen.wechsel_zu(*mitte):  # das Fenster liegt auf dem anderen Bildschirm: Die Bühne geht mit
            w.neues_bild()
            w.arbeitet_auf(w.abbild, umgezogen=True)
        a = w.abbild
        if not a.drin(*mitte):
            raise OSError("Die Stelle liegt auf keinem Bildschirm, den er kennt")
        w.taetig.gleich("meint", feld=k)  # Aurora ist schon auf dem Weg, während das Bild daneben entsteht
        if fund.gerollt:
            w.augen.ruhe(0.4)
            if (b := getattr(w.augen, "blick", None)) is not None:
                b.dicht = None  # was wo stand, stimmt nicht mehr, bis er für das Bild daneben neu hinsieht
        w._halt_bei_stopp()
        zeilen = fund.zeilen if 1 <= len(fund.zeilen) <= STRICHE_MAX else ()
        formen = [{"form": "unterstrich", "x": q[0], "y": q[3], "x2": q[2], "y2": q[3]} for q in zeilen] or [{"form": "rahmen" if fund.zeilen else "kreis", "x": k[0], "y": k[1], "x2": k[2], "y2": k[3]}]
        mal, warum = self.dazu(fund, a, formen, gross, kurz)
        ids = w._marken_setzen([{"form": f["form"], **dict(zip(("x", "y"), a.zum_bild(f["x"], f["y"]))), **dict(zip(("x2", "y2"), a.zum_bild(f["x2"], f["y2"])))} for f in formen], formen, LANG_S, False)
        self._marken = ids
        self.hinfuehren(ids)
        self.gerollt = self.gerollt or fund.gerollt
        w.protokoll.schreibe("zeigen", gerollt=fund.gerollt, zeile=round(fund.zeile, 1), skala=round(fund.skala, 2), schirm=[a.breite, a.hoehe], kasten=[k[2] - k[0], k[3] - k[1]], zeilen=len(fund.zeilen), form=formen[0]["form"], gross=gross,
                             nochmal=self.nochmal, lupe=mal, **({"ohne_lupe": warum} if warum else {}), **({"schwarz": q} if mal and (q := getattr(w.augen, "lupe_schwarz", None)) and q["ganz"] > 0.02 else {}), prozess=self.vorn[2])

    def hinfuehren(self, ids: list[str]) -> None:
        """Ein Strich auf einer vollen Seite genügt nie: Die Figur stellt sich daneben und zeigt mit der Spitze darauf, solange er davon redet, und die Marke atmet einmal."""
        self.w.marken.zeigt(ids)
        self.w.buehne.sende({"art": "fuehrung", "marke": ids[-1], "puls": True})

    def dazu(self, fund: Fund, a, formen: list[dict], gross: bool | None = None, kurz: str = "") -> tuple[float, str]:
        """Macht aus Marken ein Hinführen. Auf die letzte zeigt immer ein Pfeil (hin), und wo der Text nicht wirklich gross ist, liegt daneben ein vergrössertes Bild: vom Ganzen, und passt das nicht, von
        seiner längsten Zeile oder deren Anfang. kurz: die Antwort in wenigen Wörtern, sie steht als Schild am Rand des Bildes. Gibt, wie viel grösser, und wenn es keines gibt, warum."""
        w, flaeche = self.w, self._flaeche(a)
        versuche = [(len(formen) - 1, fund.kasten)]
        if fund.zeilen:
            i = max(range(len(fund.zeilen)), key=lambda i: fund.zeilen[i][2] - fund.zeilen[i][0])
            l, o, r, u = fund.zeilen[i]
            versuche += [(min(i, len(formen) - 1), (l, o, r, u)), (min(i, len(formen) - 1), (l, o, min(r, round(l + LUPE_BREIT * flaeche[2] / MAL_MIN - 1.1 * (u - o))), u))]
        n, kasten = versuche[1 if len(formen) > 1 else 0]
        (l, o, r, u), q = fund.kasten, None
        rund = w.taetig.gilt() and not fund.zeilen and formen[0]["form"] == "kreis" and max(r - l, u - o) <= RUND_BIS * min(r - l, u - o)
        warum = "Claude will keines" if gross is False else "der Text ist gross" if not gross and not self.nochmal and gross_genug(fund, flaeche) else "" if hasattr(w.augen, "vergroessert") else "diese Augen können es nicht"
        if not warum:
            moeglich = [(i, k, q) for i, k in versuche if (q := lupe(replace(fund, kasten=k), flaeche, gross, self.nochmal, rund)) is not None]
            n, kasten, q = next((x for x in moeglich if x[2].mal >= 0.8 * max(y[2].mal for y in moeglich)), (n, kasten, None))  # lieber eine Zeile deutlich als alles nur ein wenig grösser
            warum = "" if q is not None else "kein Platz"
        if q is not None:
            try:
                x, y, x2, y2 = q.ausschnitt
                ganz = kasten == fund.kasten and len(formen) == 1 and formen[0]["form"] != "unterstrich"  # ein Rahmen oder Kreis um alles, was auf dem Bild ist; sonst Striche unter den Zeilen darauf
                drauf = [(f["x"], f["y"], f["x2"], f["y2"]) for f in formen] if ganz else [s for z in fund.zeilen or (kasten,) if (s := (max(z[0], x), z[3], min(z[2], x2), z[3]))[2] > s[0] and y < s[3] <= y2]
                formen[n]["lupe"] = {"bild": w.augen.vergroessert(a, q.ausschnitt, q.mal), "x": x, "y": y, "x2": x2, "y2": y2, "mal": q.mal, "ort": list(q.ort), "strichform": formen[n]["form"] if ganz else "unterstrich", "striche": [list(s) for s in drauf],
                                     "felder": [[max(z[0], x), max(z[1], y), min(z[2], x2), min(z[3], y2)] for z in fund.zeilen if min(z[2], x2) > max(z[0], x) and min(z[3], y2) > max(z[1], y)], **({"rund": True} if rund else {}), **({"antwort": kurz} if kurz else {})}
            except Exception as e:  # dann eben nur Pfeil und Figur
                self._melde(e)
                q, warum = None, f"Fehler: {type(e).__name__}"
        formen[n]["hin"] = list(kasten)
        formen.append(formen.pop(n))  # zuletzt gezeichnet: Neben ihr bleibt die Figur stehen
        return (q.mal, "") if q is not None else (0, warum)

    def _flaeche(self, a) -> tuple[int, int, int, int]:
        """Der Bildschirm ohne Taskleiste."""
        try:
            for m in self.w.haende.monitore():
                l, o, r, u = m["arbeit"]
                if a.drin((l + r) // 2, (o + u) // 2):
                    return l, o, r - l, u - o
        except Exception as e:
            self._melde(e)
        return a.links, a.oben, a.breite, a.hoehe

    def _marken_weg(self) -> None:
        """Auch aus dem Faden für Windows, unmittelbar bevor es rollt: Eine Marke zeigt nie auf etwas Falsches."""
        ids, self._marken = set(self._marken), []
        if ids:
            self.w.marken.nimm(ids)
            with self.w._tafel_sperre:
                self.w.zeichnungen = [z for z in self.w.zeichnungen if z[2].get("marke") not in ids]

    # -- zurück -----------------------------------------------------------------------------------------------------------------
    def geht_zurueck(self, zurueck: bool) -> bool:
        """zurueck: So will es Claude. Hat er das Fenster zum Blättern gross gemacht, geht es immer zurück: Das hat Morph verstellt, und kleiner stünde dort ohnehin etwas anderes."""
        return zurueck or self.rad is not None and self.rad.gross

    def ende(self, zurueck: bool, lesen_s: float) -> str:
        """Er hat alles gesagt, oder der Nutzer hielt ihn an: Hier hält nichts mehr an. Gibt für Claude, wo die Seite jetzt steht."""
        w, stopp, satz = self.w, self.w.stopp.is_set(), ""
        try:
            self._noch_hier()
            if self.geht_zurueck(zurueck) or stopp and not self.zeigte:  # hielt er ihn schon unterwegs an, ist er nirgends angekommen
                self._marken_weg()
                if self.rad is not None:
                    self.rad.schliesse(rollen=not self.seins and self._vorn())  # das Fenster wieder so gross wie vorher, auch wenn der Nutzer inzwischen selbst rollte: Gross machte es Morph
                if self.ansicht is not None and not self.seins:  # ohne Maus, darum auch, wenn inzwischen ein anderes Fenster vorn ist
                    self.faden.rufe(self.ansicht.zurueck, ZURUECK_S)
            elif stopp:
                self._marken_weg()
            else:  # der Auftrag ist zu Ende, die Stelle bleibt noch: haften.py räumt sie weg, wenn sie gelesen ist
                w.marken.lass(self._marken, lesen_s, lesen_s + MARKE_S)
                with w._tafel_sperre:
                    w.zeichnungen = [(time.monotonic(), lesen_s + MARKE_S, z[2]) if z[2].get("marke") in self._marken else z for z in w.zeichnungen]
                if self.gerollt:  # vor dem nächsten Klick braucht Claude ein neues Bild
                    satz, w._neu_hinsehen = "Die Seite steht jetzt dort.", True
        except Exception as e:  # die Seite steht dann noch an der letzten Stelle; der Auftrag geht weiter
            self._melde(e)
        finally:
            self._faden_zu()
            nummer, a, um, neu = self._bild
            if a is not None and w.abbild is not a:  # Claudes Koordinaten gelten für das Bild, das er kennt
                w.augen.nummer, w.abbild, w._bild_um, w._neu_hinsehen = nummer, a, um, neu or w._neu_hinsehen
        return satz
