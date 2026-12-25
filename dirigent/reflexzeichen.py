"""Was man von einem Reflex sieht, liegt immer dort, wo er hingreift.

Alle Nachrichten "reflex" gehen hier durch, bevor die Bühne sie bekommt (reflexe.Reflexe.sende, reflexalltag, mitlesen):
- Beginnt einer, liegt die Bühne auf dem Bildschirm mit seinem Fenster. Es gibt nur dieses eine Fenster für alles, was Morph zeigt: Lag es auf dem anderen Bildschirm, war hier nichts zu sehen.
  Schickte man die Figur dorthin, bleibt sie trotzdem weg (schirme.zeichen_bei): Nur die Zeichen kommen, von der Kante aus.
- Zählt das Programm beim Üben nichts, zeigt die Karte, was es sicher gibt: Handgriffe oder Treffer, und wie viele je Sekunde.
- Fehlt trotzdem etwas, steht im Protokoll, was und warum (reflex_zeichen). Was die Seite selbst nicht zeigen konnte, meldet sie (web/reflexe.js, buehne.ZEICHEN).

Hier wird nur gezeigt. Wie geübt und gelaufen wird, steht in reflexe.py; das Aussehen kommt unverändert aus dem Entwurf (design_92, Nummer 3).
"""
from __future__ import annotations

import json

from .texte import T

BEGINNT, ENDET = frozenset({"laeuft", "uebt", "kann"}), {"ende": 2.5, "kann": 4.0, "weg": 0.3}  # ENDET: So lange steht danach noch etwas da, erst dann geht die Bühne zurück
TEILE, GRUENDE = frozenset({"Stern", "Striche", "Pille", "Karte"}), frozenset({"anderer Bildschirm", "kein Handgriff gemeldet", "nicht gezeichnet", "kein Platz", "Bühne ausgeblendet"})


def lies(text: str) -> dict | None:
    """Was die Seite nicht zeigen konnte: {"was", "fehlt", "grund"}, nur bekannte Wörter; None bei allem anderen."""
    try:
        d = json.loads(text)
        aus = {"was": d["was"], "fehlt": [t for t in d["fehlt"] if t in TEILE], "grund": d["grund"]}
    except (ValueError, TypeError, KeyError):
        return None
    return aus if aus["was"] in ("laeuft", "uebt", "kann") and aus["fehlt"] and aus["grund"] in GRUENDE else None


class Reflexzeichen:
    """d: das Hauptprogramm."""

    def __init__(self, d):
        self.d = d

    def sende(self, b: dict) -> None:
        was = b.get("was")
        try:
            if was in BEGINNT:
                self.d.werkzeuge.zeichen_bei(b.get("meidet"))
                self._fehlt(was)
            b = self._gezaehlt(self._beschriftet(b))
        except Exception as e:  # noqa: BLE001  Zeigen hält nie einen Reflex auf
            self.d.protokoll.schreibe("fehler", name="reflexzeichen", grund=repr(e)[:200])
        karte = getattr(self.d, "reflexkarte", None)  # wo Karte und Schild stehen, damit sie das Spiel nicht verdecken (reflexkarte.py)
        (karte or self.d.buehne).sende(b)
        if was in ENDET:
            self.d.werkzeuge.zeichen_zu_ende(ENDET[was])

    def _fehlt(self, was: str) -> None:
        """Was schon vorher feststeht."""
        d, alles = self.d, ["Pille", "Stern", "Striche"] if was != "uebt" else ["Karte", "Stern", "Striche"]
        grund, fehlt = "", alles
        if (fehlt_sie := getattr(d.buehne, "fehlt", None)) is not None and fehlt_sie():
            grund = "keine Bühne"
        elif getattr(d, "_spiel", False):
            grund = "Vollbildspiel"
        elif getattr(getattr(d, "vorhang", None), "an", False) and was != "kann":
            grund, fehlt = "Videomodus", ["Stern", "Striche"]  # sie wären in der Aufnahme, und er sähe sie selbst im Feld, das er liest
        if grund:
            d.protokoll.schreibe("reflex_zeichen", was=was, fehlt=fehlt, grund=grund)

    @staticmethod
    def _beschriftet(b: dict) -> dict:
        """Was auf der schmalen Zeile und der Karte noch steht: der bisher beste, Stopp, und worauf er hinübt (darauf, etwa "grösser werden"). Fehlt es, steht nichts da."""
        if b.get("was") != "uebt":
            return b
        darauf = " ".join(str(b.get("darauf") or "").split())[:60]
        return {**b, "worte": {**(b.get("worte") or {}), "bisher": T("reflex.bisher"), "stopp": T("reflex.stopp")}, **({"ziel_zeile": T("reflex.ziel_ist", was=darauf)} if darauf else {})}

    def _gezaehlt(self, b: dict) -> dict:
        """Zu jedem Versuch, was er wirklich tat: Zählt sein Programm selbst nichts, wäre die Karte sonst leer."""
        kern = getattr(self.d, "reflexe", None)
        versuche = (getattr(kern, "uebt", None) or {}).get("versuche") or []
        if b.get("was") == "uebt" and b.get("form") == "punkte":
            davor = [{**x, **self._zahl(v)} for x, v in zip(b.get("davor") or (), versuche)] if len(versuche) == len(b.get("davor") or ()) else b.get("davor")
            return {**b, "davor": davor, "worte": {**(b.get("worte") or {}), "je_sekunde": T("reflex.je_sekunde"), "haende": T("reflex.haende_in"), "treffer": T("reflex.treffer_in")}}
        if b.get("was") == "versuch" and versuche and len(versuche) == b.get("nr"):
            return {**b, **self._zahl(versuche[-1])}
        return b

    @staticmethod
    def _zahl(v) -> dict:
        aus = {"haende": getattr(v, "haende", 0), "treffer": getattr(v, "gewirkt", None)}
        # Rechnete das Üben die Punkte selbst aus dem, was wirkte, sind es keine Punkte des Programms: Die Karte zeigt diese Zahl als "je Sekunde", in jeder Runde gleich
        return aus | {"punkte": None, "je_s": v.punkte} if getattr(v, "abgeleitet", False) else aus
