"""Wohin er geht, wenn man ihn wegschickt ("Geh weg", "Verpiss dich"), und was er sich davon merkt.

Er schlüpft in eine Kante und ist dann ganz weg: auf dem anderen Bildschirm, wenn der frei ist, sonst hier. Sagt er gleich danach etwas anderes ("nein, auf den anderen", "ganz weg",
"nicht so klein"), gilt das sofort und ab dann immer, wenn die Lage dieselbe ist: beim Video ist es oft etwas anderes als bei der Arbeit. "Vergiss das" setzt es zurück.
Schickt man ihn beim Zuschauen zweimal weg, geht er dort künftig von selbst (schirme.Tafelort.meide_film). Bei der Arbeit nicht: Das ist fast immer, und dann wäre er ganz verschwunden.

Hier steht nur, was gilt. Wie es aussieht, steht in web/buehne.js ("Klein und unauffällig"), wer es auslöst, in schirme.Tafelort.geh.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

LAGEN = ("video", "sonst")  # er schaut ein Video, spielt oder präsentiert; oder er arbeitet
WEISEN = ("anderer", "hier", "klein", "normal")  # ganz weg auf dem anderen Bildschirm, ganz weg hier, klein und blass am Rand, gross wie sonst
OFT_AB = 2  # so oft in derselben Lage weggeschickt, dann steht er dort von Anfang an nicht mehr
GLEICH_S = 120.0  # so lange nach dem Weggehen meint "nein, auf den anderen" genau das
# Nur gleich danach, und nur der ganze Satz: Sonst meint "auf den anderen" ein Fenster oder die Tafel
_VORN = r"^(?:(?:nein|nee|ne|no|doch|lieber|ich\s+mein\w*|sondern|eher|bitte|please|und|jetzt|also|geh|go|dann|then|actually)\s+)*"
AUF_ANDEREN = re.compile(_VORN + r"(?:(?:auf|on|to|onto)\s+)?(?:den|dem|the)\s+(?:anderen|andern|other)(?:\s+(?:bildschirm|monitor|schirm|screen|one|display))?(?:\s+(?:bitte|please|gehen|rüber))?$")
VERGISS = re.compile(r"^(?:(?:nein|ach|ok|okay|bitte|please|no|und|and)\s+)*(?:vergiss|forget)\s+(?:das|es|that|it|this)(?:\s+(?:wieder|bitte|again|please))*$")


class Weggehen:
    """Eine je Hauptprogramm. pfad: wo es steht (nur auf diesem PC); None: gilt nur bis zum Neustart."""

    def __init__(self, pfad: Path | None = None, uhr=time.monotonic):
        self.pfad, self.uhr = pfad, uhr
        self._eben: tuple | None = None  # (Lage, von welchem Bildschirm, wann): Das letzte Weggehen
        self._gelernt = -1e9
        try:
            d = json.loads(pfad.read_text(encoding="utf-8")) if pfad is not None else {}
        except (OSError, ValueError):
            d = {}
        self.gemerkt = {k: v for k, v in d.items() if k in LAGEN and v in WEISEN} if isinstance(d, dict) else {}
        oft = d.get("oft") if isinstance(d, dict) else None
        self.oft: dict[str, int] = {k: v for k, v in oft.items() if k in LAGEN and type(v) is int and v > 0} if isinstance(oft, dict) else {}  # wie oft man ihn in dieser Lage wegschickte

    def wie(self, lage: str) -> str:
        """Was er sich für diese Lage gemerkt hat; "" heisst: wie immer."""
        return self.gemerkt.get(lage, "")

    def ging(self, lage: str, von: tuple) -> None:
        self._eben = (lage, von, self.uhr())

    def zaehle(self, lage: str) -> None:
        self.oft = {**self.oft, lage: min(self.oft.get(lage, 0) + 1, OFT_AB)}
        self._schreibe()

    def meidet(self, lage: str) -> bool:
        return self.oft.get(lage, 0) >= OFT_AB

    def doch_da(self, lage: str) -> None:
        """Er ging von selbst, und man holte ihn zurück: Er soll dort doch stehen."""
        if self.oft.pop(lage, None):
            self._schreibe()

    def eben(self) -> tuple | None:
        """(Lage, Bildschirm), solange man noch vom letzten Weggehen redet."""
        return self._eben[:2] if self._eben is not None and self.uhr() - self._eben[2] < GLEICH_S else None

    def anders(self, weise: str) -> str:
        """Er will es gleich danach anders. Gibt die Lage, für die es ab jetzt gilt; "" heisst: Das war keine Berichtigung."""
        if (eben := self.eben()) is None or weise not in WEISEN:
            return ""
        self.gemerkt, self._gelernt = {**self.gemerkt, eben[0]: weise}, self.uhr()
        if weise == "normal":
            self.oft.pop(eben[0], None)
        self._schreibe()
        return eben[0]

    def vergiss(self) -> bool:
        """Alles wieder wie am Anfang. False: Es war nichts gemerkt."""
        war, self.gemerkt, self.oft, self._eben = bool(self.gemerkt or self.oft), {}, {}, None
        if war:
            self._schreibe()
        return war

    def _schreibe(self) -> None:
        from .konfig import _schreibe_ganz
        if self.pfad is not None:
            try:
                _schreibe_ganz(self.pfad, json.dumps({**self.gemerkt, **({"oft": self.oft} if self.oft else {})}))
            except OSError:  # dann gilt es bis zum Neustart
                pass

    def satz(self, t: str) -> str:
        """Ein kurzer Satz, der nur gleich nach dem Weggehen etwas heisst: "anderen", "vergiss" oder "". t: norm(text)."""
        if self.eben() is None:
            return ""
        if AUF_ANDEREN.match(t):
            return "anderen"
        return "vergiss" if VERGISS.match(t) and self.uhr() - self._gelernt < GLEICH_S else ""


class Stille:
    """Still seit dem Kreuz an ihm: Wer ihn mit dem Kreuz wegschickt, will nichts mehr von ihm hören, und er hört auch nicht mehr zu, ausser auf seinen Namen und die Sprechtaste. Denken
    und arbeiten darf er im Rand weiter; was er sonst gesagt hätte, schreibt er kurz hin. Gerufen ist alles wieder wie vorher. Gesprochenes "Geh weg" lässt ihn reden.

    Das ist der eine Schalter. Ihn fragen der Mund (mund.schweigt), das Ohr (Dirigent._geht_ihn_nichts_an, hoert_alles, _wach_bis) und die Bühne (Dirigent.blase, figur.still). Einen Neustart überlebt er nicht."""
    HAUPTSACHE, FRISCH_S = 200, 1800.0  # so viele Zeichen liest man im Vorbeigehen; so lange weiss er noch, was er schrieb

    def __init__(self, uhr=time.monotonic):
        self.uhr, self.an, self.seit = uhr, False, 0.0
        self.sperre = threading.RLock()  # Klicks kommen aus dem Faden der Bedienung, sein Name aus dem Ohr: Der Reihe nach, sonst stünde am Schluss das Falsche (Dirigent.geh)
        self.text, self._um = "", -1e9  # was er zuletzt nur schrieb, ganz

    def beginne(self) -> None:
        self.an, self.seit = True, self.uhr()

    def ende(self) -> bool:
        """Man hat ihn gerufen. True: Er war still."""
        war, self.an = self.an, False
        return war

    def hauptsache(self, text: str) -> str:
        """Was davon jetzt dasteht: der Anfang in ganzen Sätzen, denn dort steht das Ergebnis. Den Rest sagt er, wenn man fragt ("Was hast du gesagt?")."""
        from .mund import saetze
        from .texte import T
        self.text, self._um = " ".join(text.split()), self.uhr()
        if len(self.text) <= self.HAUPTSACHE:
            return self.text
        teile = saetze(self.text)
        kurz = teile[0] if len(teile[0]) <= self.HAUPTSACHE else teile[0][:self.HAUPTSACHE].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"
        for satz in teile[1:]:
            if len(kurz) + 1 + len(satz) > self.HAUPTSACHE or kurz.endswith("…"):
                break
            kurz += " " + satz
        return f"{kurz} {T('still.rest')}"

    def steht_da(self, text: str) -> bool:
        """Schrieb er das eben schon?"""
        return self.uhr() - self._um < 3.0 and " ".join(text.split()) in self.text

    def nimm(self) -> str:
        """Alles, was er im Rand zuletzt schrieb; danach ist es gesagt."""
        text, self.text = self.text if self.uhr() - self._um < self.FRISCH_S else "", ""
        return text


WAS_GESAGT = re.compile(r"^(?:(?:und|also|ok|okay|ja|hey|sorry|and|so)\s+)*(?:was\s+(?:hast\s+du|haben\s+sie)\s+(?:(?:da|eben|gerade|vorhin|vorher|jetzt|denn|mir|alles)\s+)*(?:gesagt|geschrieben|gemeint|gedacht)|was\s+(?:war|wolltest\s+du|wollten\s+sie)(?:\s+(?:das|los|sagen|eben|vorhin|mir))*|"
                        r"(?:und\s+)?(?:der|den)\s+rest(?:\s+(?:bitte|auch|noch))?|sag(?:\s+(?:mir|mal|bitte))*\s+(?:den\s+rest|alles)|what\s+did\s+you\s+(?:just\s+)?(?:say|write|mean|think)|what\s+was\s+that|(?:tell\s+me\s+)?the\s+rest(?:\s+please)?)$")


def aussen(monitore: list[dict], nr: int) -> list[str]:
    """An welchen Seiten dieses Bildschirms kein anderer anschliesst. Nur dort hält die Maus an, und nur dort findet man ihn wieder. Oben und unten kommen erst dran, wenn links und rechts
    einer steht: Dort liegen Titel, Reiter und das X der Fenster. Wo die Taskleiste liegt ("arbeit" ist die Fläche ohne sie), nur, wenn sonst nichts frei ist."""
    l, o, r, u = monitore[nr]["bereich"]
    al, ao, ar, au = monitore[nr].get("arbeit") or (l, o, r, u)
    andere = [m["bereich"] for i, m in enumerate(monitore) if i != nr]

    def hoch(b): return min(u, b[3]) > max(o, b[1])

    def quer(b): return min(r, b[2]) > max(l, b[0])
    neben = {"links": any(abs(b[2] - l) <= 2 and hoch(b) for b in andere), "rechts": any(abs(b[0] - r) <= 2 and hoch(b) for b in andere),
             "oben": any(abs(b[3] - o) <= 2 and quer(b) for b in andere), "unten": any(abs(b[1] - u) <= 2 and quer(b) for b in andere)}
    leiste = {"links": al > l, "rechts": ar < r, "oben": ao > o, "unten": au < u}
    for wahl in (("links", "rechts"), ("oben", "unten")):
        if da := [s for s in wahl if not neben[s] and not leiste[s]]:
            return da
    return [s for s in neben if not neben[s]]


def ist_frei(monitor: dict, maus: tuple, vorn: tuple | None, fenster) -> bool:
    """Stört er dort niemanden? Nicht, wenn die Maus dort ist, wenn dort gearbeitet wird, oder wenn dort etwas den ganzen Bildschirm füllt (Film, Spiel, Präsentation).
    vorn: (l, o, r, u) des vorderen Fensters; fenster: alle, vorderstes zuerst."""
    l, o, r, u = monitor["bereich"]

    def drin(x, y): return l <= x < r and o <= y < u
    if drin(*maus) or vorn is not None and drin((vorn[0] + vorn[2]) / 2, (vorn[1] + vorn[3]) / 2):
        return False
    mx, my = (l + r) / 2, (o + u) / 2
    oben = next((f for f in fenster if not getattr(f, "klein", False) and f.links <= mx < f.rechts and f.oben <= my < f.unten), None)
    if oben is None or monitor.get("arbeit") and tuple(monitor["arbeit"]) == (l, o, r, u):  # ohne Taskleiste sieht ein grosses Fenster aus wie ein Film: Das allein hält ihn nicht ab
        return True
    return not (oben.links <= l + 1 and oben.oben <= o + 1 and oben.rechts >= r - 1 and oben.unten >= u - 1)
