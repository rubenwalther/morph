"""Keine Modi mehr kennen müssen: Der Nutzer sagt, was er will, und hier wird es mit dem verbunden, was Morph schon kann.

Was ein Satz meint, sagt absicht.py. Hier steht, was daraus wird: Unterlagen (unterlagen.py, ordner.py), Abläufe am Sinn (gelernt.py, ablaeufe.py), zeigen oder
tun (fuehrung.py), "Warum hast du das gemacht?" (taten.py), "Was kannst du hier?" (hier.py), weniger reden (gewohnheiten.py), Neustart und Protokoll (app.py).
Das Hauptprogramm, alltag.py und weiche.py haben je nur einen kleinen Einstieg hierher.

Zwei Regeln: Was sofort geht, kostet nie eine Runde mit Claude, und was nicht sicher ist, geht unverändert an ihn. d: das Hauptprogramm (__main__.Dirigent).
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from . import absicht, gelernt, hier, leitung
from . import konfig as konfigmodul
from .gewohnheiten import ist_korrektur
from .tempo import rang
from .texte import T
from .unterlagen import Unterlagen, passt
from .weiche import Befehl, nein_zum_angebot, norm, ohne_weckwort

ARTEN = frozenset({"grund", "hier", "knapp", "eigene", "unterlagen"})
# Was die App für ihn tut, wenn er es sagt statt im Menü oder im Fenster zu klicken (app._gesagt), und was er dazu zeigt; leer: Das sagt er erst, wenn es geklappt hat, oder er startet gleich neu
APP = {"fenster": "eigene.protokoll", "bericht": "eigene.protokoll", "ordner": "eigene.protokoll", "kopieren": "eigene.kopiert", "autostart": "", "verbinden": "eigene.verbinden", "debug": ""}
WARTE_S = 2.5  # so lange wartet eine Frage höchstens darauf, dass die ersten Seiten gelesen sind; danach sucht Claude selbst weiter
KNAPP_AB = 80  # Prozent
_NUR_NAME = re.compile(r"^(?:(?:ja|nein|nimm|ich\s+mein\w*|in|im|zu|zum|zur|für|aus|das|die|den|dem|der|fach|ordner|unterlagen|mein\w*|the|folder|for|on|my|use|i\s+mean)\s+)+", re.I)
_NUMMER = (re.compile(r"\b(?:erste\w*|eins|first|one)\b"), re.compile(r"\b(?:zweite\w*|zwei|second|two|andere\w*|other)\b"), re.compile(r"\b(?:dritte\w*|drei|third|three)\b"))


class Danach(str):
    """Ein Angebot (alltag.Alltag.angebot), auf das mehr folgt als ein Satz. tu(mit_taste): nach dem Ja. hoert(b, text, mit_taste): jede andere Antwort; True heisst
    erledigt. Als Text ist es, was er sonst nochmals ausführte. echte: Das Ja darauf braucht einen Klick oder die wirkliche Taste (weiche.nur_echte_taste). frage: was er dazu fragt, wenn er erst nach dem
    Auftrag dazu kommt (Dirigent._danach_umstellen)."""

    def __new__(cls, satz: str, tu=None, hoert=None, echte: bool = False, frage: str = ""):
        neu = super().__new__(cls, satz)
        neu.tu, neu.hoert, neu.echte, neu.frage = tu, hoert, echte, frage
        return neu


def knapp(stand) -> bool:
    """Ist vom Kontingent des Abos in einem Fenster (fünf Stunden, Woche) mehr als vier Fünftel weg?"""
    if not isinstance(stand, dict):
        return False
    fenster = [stand, *(f for f in (stand.get("unifiedWindows") or {}).values() if isinstance(f, dict))] if isinstance(stand.get("unifiedWindows") or {}, dict) else [stand]
    anteile = [float(f["utilization"]) for f in fenster if isinstance(f.get("utilization"), (int, float))]
    return any((a if a > 2 else a * 100) >= KNAPP_AB for a in anteile)  # Claude Code meldet 0.84 für 84 Prozent


def _oder(namen: list[str]) -> str:
    namen = [f"«{n}»" for n in namen]
    return namen[0] if len(namen) == 1 else T("hier.oder", a=", ".join(namen[:-1]), b=namen[-1])


class OhneModi:
    def __init__(self, d, daten: Path | None = None):
        self.d = d
        self.unterlagen = Unterlagen(daten / "unterlagen.json" if daten else None)
        self.wiederholt = gelernt.Wiederholt(daten / "wiederholt.json" if daten else None)
        self._eben = ""  # für diesen Satz ist der Ordner schon bereit
        self._dazu = False  # handelt der laufende Auftrag vom offenen Ordner?

    # -- was Claude bei jedem Satz über Morph selbst weiss ----------------------------------------------------------------------------------
    def text(self) -> str:
        """Höchstens drei Zeilen, und nur, was von der Vorgabe abweicht: was eingestellt ist oder gerade läuft, das Kontingent, wenn es knapp ist, was er eben getan hat, und welche Reflexe er kann. Alles liegt schon
        bereit, gesammelt wird hier nichts."""
        d = self.d
        try:
            k, werte = d.k, d.k.werte
            an = [was for was, ist in (("hört immer zu", d.immer()), ("hört frei zu, auch ohne Ihren Namen", d.frei_handelt()), ("Persistent-Modus an", konfigmodul.persistent(k)), ("Videomodus an", (werte.get("buehne") or {}).get("videomodus") is True),
                                       ("Stimme aus, er liest nur", not getattr(d.mund, "an", True)), ("er hat Sie klein gemacht" if d.werkzeuge._wie == "klein" else "er hat Sie weggeschickt", d.werkzeuge._klein or d.werkzeuge.weggeschickt()),
                                       (f"Denkstufe {rang(k['gehirn'].get('gruendlichkeit')) + 1} von 5", rang(k["gehirn"].get("gruendlichkeit")) > 0)) if ist]
            an += d.addons.gerade() if getattr(d, "addons", None) is not None else []
            zeile = "Eingestellt: " + ", ".join(an) + "." if an else ""
            if d.weg == "abo" and knapp(getattr(d, "abo_stand", None)):
                from .abo import kontingent_satz
                zeile = f"{zeile} {kontingent_satz(d.abo_stand)}".strip()
        except Exception as e:  # nur zum Wissen: Daran scheitert nie ein Auftrag
            d.protokoll.schreibe("fehler_selbst", grund=repr(e)[:200])
            zeile = ""
        figur = platz = ""
        try:
            figur = d.werkzeuge.figur_text()
            if d.im_film():
                figur = f"{figur} Vorn läuft etwas im Vollbild und mit Ton: nur genau das, wonach er fragt, in wenigen Wörtern, nie alles, was dort eingeblendet ist.".strip()
        except Exception as e:  # ebenso
            d.protokoll.schreibe("fehler_selbst", grund=repr(e)[:200])
        if getattr(d, "addons", None) is not None:
            try:
                platz = d.addons.platz.text()
            except Exception as e:  # ebenso
                d.protokoll.schreibe("fehler_selbst", grund=repr(e)[:200])
        reflexe = getattr(d, "reflexalltag", None)
        wenig = f"So will es der Nutzer: {T('knapp.gewohnheit')}." if konfigmodul.redet(d.k) == "wenig" else ""
        return "\n".join(z for z in (zeile, figur, platz, wenig, d.werkzeuge.taten.eben(), reflexe.text() if reflexe is not None else "") if z)

    # -- der Satz -----------------------------------------------------------------------------------------------------------------
    def deute(self, b: Befehl, text: str) -> Befehl:
        """Vom Hauptprogramm, wenn kein fester Satz passt: Meint er einen gelernten Ablauf, ohne "Ablauf" zu sagen?"""
        if b.art != "frei":
            return b
        if (um := getattr(self.d, "umstellen", None)) is not None and um.meint_zurueck(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text):
            return Befehl("umstellen", text, ("zurueck",))
        if ist_korrektur(text):
            self.wiederholt.war_falsch()
            if (reflexe := getattr(self.d, "reflexalltag", None)) is not None:
                reflexe.war_falsch()
            if (knoepfe := getattr(getattr(self.d, "werkzeuge", None), "gemerkt", None)) is not None:
                knoepfe.war_falsch()  # "Nein, falsch": auch der Knopf, den er dabei gelernt hat
        ablaeufe = getattr(self.d, "ablaeufe", None)
        if ablaeufe is None or not ablaeufe.alle or getattr(self.d, "weg", "") == "lokal":
            return b
        treffer = gelernt.gemeint(ablaeufe.alle.values(), text)
        if len(treffer) == 1:
            return Befehl("ablauf", text, ("machen", treffer[0]["name"], text))
        return Befehl("ablauf", text, ("welcher", "|".join(a["name"] for a in treffer), text)) if treffer else b

    def doch_fuer_claude(self, b: Befehl) -> bool:
        """Weiss er es selbst nicht sicher, antwortet Claude."""
        if b.art == "grund":
            return not self.d.werkzeuge.taten.satz(*b.teile)
        if b.art == "hier":
            return not self._hier()
        return b.art == "unterlagen" and self._meint_bildschirm(b.text)

    def fest(self, b: Befehl) -> bool:
        """Was er selbst beantwortet oder tut. False: Danach ist Claude dran."""
        d = self.d
        if b.art == "unterlagen":
            return self._unterlagen(b)
        if b.art == "grund":
            satz = d.werkzeuge.taten.satz(*b.teile)
            if satz:
                d.antwort(satz)
            return bool(satz)
        if b.art == "hier":
            satz = self._hier()
            if satz:
                d.antwort(satz)
                self._hoere_zu()
            return bool(satz)
        if b.art == "knapp":
            was = b.teile[0]
            d.redet_stellen(**{"an": {"wie_viel": "wenig"}, "aus": {"wie_viel": "normal"}, "nicht_hinein": {"hinein": False}, "hinein": {"hinein": True}}[was])
            d.antwort(T(f"knapp.{was}"))
            return True
        return self._eigene(b.teile[0])

    def _eigene(self, was: str) -> bool:
        """Was bisher nur im Menü der App oder mit der Maus ging."""
        d = self.d
        if was == "einstellungen":
            d.bedienung._einstellungen({})
        elif was == "tippen":
            d.buehne.sende({"art": "tippen"})
        elif not os.environ.get("DIRIGENT_APP_PID", "").isdigit():  # in PowerShell gestartet: Niemand startet ihn wieder, und das Protokoll ist das Fenster selbst
            d.antwort(T("eigene.protokoll_hier" if was == "protokoll" else "eigene.ohne_app"))
        elif was == "protokoll":
            print(leitung.zeile("protokoll", vorn=leitung.ruf()), flush=True)
            d._zeig_nur(T("eigene.protokoll"))
        elif (art := was.partition(":")[0]) in APP:
            leitung.sende("app", {"was": was})
            if APP[art]:
                d._zeig_nur(T(APP[art]))
        else:
            d.beenden(was)
        return True

    def _hoere_zu(self) -> None:
        """Danach hört er kurz ohne Weckwort zu, wie nach jeder Rückfrage (alltag.stimme_fertig)."""
        a, mund = self.d.alltag, self.d.mund
        a._frage_kommt, a._nur_ja, a._gestoert = True, False, False
        if getattr(mund, "stumm", False) or not getattr(mund, "an", True):
            a.stimme_fertig()

    # -- "Was kannst du hier?" ----------------------------------------------------------------------------------------------------------
    def _vorn(self) -> tuple[str, str]:
        try:
            lage = self.d.haende.lage_vorn()
            return str(lage.prozess), str(lage.titel)
        except Exception:  # Windows sagt gerade nichts: dann eben Claude
            return "", ""

    def _hier(self) -> str:
        from .pfoertner import gesperrt
        prozess, titel = self._vorn()
        if not prozess or titel == "Program Manager" or "morph läuft" in titel.lower():
            return ""
        if gesperrt(prozess, titel, self.d.k.regeln):
            return T("hier.gesperrt")
        offen = self.unterlagen.aus_titel(titel)
        return hier.satz(prozess, titel, getattr(self.d, "ablaeufe", None).alle.values() if getattr(self.d, "ablaeufe", None) is not None else (), offen.name if offen else "")

    # -- Unterlagen ----------------------------------------------------------------------------------------------------------------------
    def _meint_bildschirm(self, text: str) -> bool:
        """"Warum ist im Skript ein Fehler?" vor dem Editor meint das Programm dort."""
        if not (absicht._SKRIPT.search(text) or absicht._CODE.search(text)):  # sonst fragt er Windows gar nicht erst
            return False
        return absicht.meint_bildschirm(text, hier.art(*self._vorn())[0] in ("code", "terminal"), bool(getattr(getattr(self.d, "ordner", None), "an_ist", False)))

    def _unterlagen(self, b: Befehl) -> bool:
        """True: Er hat geantwortet oder gefragt. False: Claude antwortet, mit dem Ordner, wenn einer sicher gemeint ist."""
        d, u, o = self.d, self.unterlagen, self.d.ordner
        vor, nach, mein, art = b.teile
        if d.chat.vom_chat:  # ein Chat gibt nie einen Ordner frei
            return False
        if d.weg == "lokal":
            d.antwort(T("ordner.lokal"))
            return True
        name, sicher = vor or nach, absicht.sicher(b.text)
        pfad = u.kennt(name) if name else None
        if pfad is None and o.an_ist and not vor:  # er ist schon dabei: Was nach "Unterlagen zu" steht, ist die Frage
            pfad = o.pfad
        if pfad is None and not sicher:  # "in den Unterlagen vom Zahnarzt": Dafür sucht er nichts und fragt nichts
            return False
        if pfad is None and name:
            kandidaten = self._suche(name)
            if d.stopp.is_set():
                return True
            if kandidaten:
                self._frage_ordner(kandidaten, name, b)
                return True
            if vor:
                o.hinweis = f"Einen Ordner '{name[:60]}' fand das Programm nicht. Steht die Antwort nicht auf dem Bildschirm, fragen Sie ihn kurz, wo er liegt, und laden Sie ihn dann selbst mit `ordner`."
                return False
        if pfad is None:
            prozess, titel = self._vorn()
            pfad = u.aus_titel(titel)
            if pfad is None and hier.art(prozess, titel)[0] in ("pdf", "word", "powerpoint"):  # das Skript liegt offen da
                return False
        bekannt = u.namen()
        if pfad is None and len(bekannt) == 1:
            pfad = u.kennt(bekannt[0])
        if pfad is None:
            self._frage_welche(bekannt, b)
            return True
        if not (o.an_ist and o.pfad == pfad) and not (da := u.erreichbar(pfad)):
            if da is None:
                o.hinweis = f"Der Ordner '{pfad.name}' antwortet gerade nicht, wohl ein getrenntes Netzlaufwerk oder ein Stick. Sagen Sie das in einem Satz."
                return False
            u.verschwunden(pfad)
            return self._unterlagen(b)  # verschoben oder gelöscht: neu suchen, und das erste Ja braucht wieder die Taste
        return self._aus(pfad, vor or (nach if u.kennt(nach) else ""), b)

    def _aus(self, pfad: Path, name: str, b: Befehl) -> bool:
        d, u, o = self.d, self.unterlagen, self.d.ordner
        if not o.an_ist or o.pfad != pfad:
            u.von_selbst, u.auf_zeit = True, False
            d.protokoll.schreibe("unterlagen", neu=True)
            o.an(pfad)
        u.merke(name, pfad)
        o.ruht, o.gefragt, self._dazu = False, True, True
        if b.teile[3] == "lernen":
            u.benutzt()
            d.antwort(T("unterlagen.dabei", name=pfad.name))
            self._hoere_zu()
            return True
        d.blase(T("unterlagen.schaue", name=pfad.name))
        self._eben = b.text
        u.benutzt(b.text)
        o.schlage_nach(self._frage(b.text), WARTE_S, d.werkzeuge.halt)
        return False

    @staticmethod
    def _frage(text: str) -> str:
        """Ohne "Was steht in meinen Unterlagen": Diese Wörter stehen auch in den Dateien."""
        return " ".join(w for w in absicht.STOFF.sub(lambda m: m["nach"] or " ", text).split() if norm(w) not in ("was", "steht", "sagt", "sagen", "erklär", "erkläre", "such", "suche"))

    def bestaetigt(self, name: str, suche) -> list[Path]:
        """Für "Ordner-Modus X": der bestätigte Ordner dieses Namens, wenn er da ist, sonst keiner; ohne einen solchen, was suche() findet."""
        if (pfad := self.unterlagen.kennt(name)) is None:
            return suche()
        if da := self.unterlagen.erreichbar(pfad):
            return [pfad]
        if da is False:
            self.unterlagen.verschwunden(pfad)
        return []

    def _suche(self, name: str) -> list[Path]:
        from .ordner import WURZELN, finde
        d = self.d
        d.blase(T("unterlagen.suche", name=name))
        eigene = (d.k.werte.get("ordner") or {}).get("wurzeln")
        wurzeln = [str(x) for x in eigene] if isinstance(eigene, list) and eigene else [*WURZELN, *(v for v in (os.environ.get("OneDrive"),) if v)]
        return [p for p in finde(name, wurzeln, spanne=0.06) if passt(name, p)][:3]

    def _frage_ordner(self, kandidaten: list[Path], name: str, b: Befehl) -> None:
        """"Meinen Sie den Ordner Numerik?" Einmal je Ordner, denn danach geht sein Inhalt an Claude: Das Ja muss sicher von ihm kommen, oder er klickt. Ein Nein fragt nach dem nächsten."""
        d, p = self.d, kandidaten[0]

        def ja(mit_taste: bool) -> None:
            self.unterlagen.merke(name, p)
            d.protokoll.schreibe("unterlagen", bestaetigt=True)
            d.alltag._gilt(b.text, mit_taste)

        def hoert(b2: Befehl, text: str, mit_taste: bool) -> bool:
            nein = nein_zum_angebot(text)
            if nein is None or d.beschaeftigt():
                return False
            rest = [q for q in kandidaten[1:] if not nein or passt(_NUR_NAME.sub("", norm(nein)), q) or set(norm(nein).split()) & set(norm(q.parent.name).split())]
            if rest:
                self._frage_ordner(rest, name, b)
            elif nein and (anderer := _NUR_NAME.sub("", norm(nein) + " ").strip()):
                d.auftrag(b.text, Befehl("unterlagen", b.text, (anderer, "", "mein", b.teile[3])))
            else:
                d.frag(T("unterlagen.keine"))
            return True
        d.alltag._biete(Danach(b.text, ja, hoert), T("unterlagen.meinen", name=p.name, wo=p.parent.name or str(p.parent)), stufe="immer")

    def _frage_welche(self, namen: list[str], b: Befehl) -> None:
        d = self.d

        def hoert(b2: Befehl, text: str, mit_taste: bool) -> bool:
            t = norm(text)
            name = next((n for n, muster in zip(namen, _NUMMER) if muster.search(t)), "") or _NUR_NAME.sub("", t + " ").strip()
            if d.beschaeftigt() or b2.art != "frei" or not name or len(name.split()) > 4 or nein_zum_angebot(text) is not None:
                return False
            if self.unterlagen.kennt(name) is None and (namen or absicht._LERNT.search(text) or absicht._TUT_ETWAS.search(text)):  # etwas anderes: ein Auftrag wie jeder
                return False
            d.auftrag(b.text, Befehl("unterlagen", b.text, (name, "", "mein", b.teile[3])))
            return True
        d.alltag._biete(Danach(b.text, None, hoert), T("unterlagen.welche_davon", namen=_oder(namen)) if namen else T("unterlagen.welche"), stufe="")
        self._hoere_zu()

    def welcher_ordner(self, dieser: bool = False) -> Path | str:
        """"Lade den ganzen Ordner", ohne Namen: der im Explorer, wenn der vorn liegt, sonst der, der schon offen ist, sonst der im Explorer dahinter, sonst der einzige, den er kennt. dieser: "Lies
        diesen Ordner" meint immer den im Explorer. Kennt Windows den Pfad nicht, der Name; "" heisst: Das weiss er nicht."""
        d, o = self.d, self.d.ordner
        im_explorer = lambda f: f.prozess.lower() == "explorer.exe" and f.titel.strip() and f.titel != "Program Manager"  # noqa: E731
        fenster = next((f for f in d.haende.fenster() if im_explorer(f)), None)
        if not dieser and o.an_ist and not (fenster is not None and self._vorn()[0].lower() == "explorer.exe" and self._vorn()[1] != "Program Manager"):
            return o.pfad
        if fenster is not None:
            pfad = getattr(d.w, "explorer_pfad", lambda hwnd: "")(fenster.hwnd)
            return re.sub(r"\s+(?:und|and)\s+\d+\s+.*$|\s+[-\u2013]\s+(?:Datei-)?(?:Explorer|File Explorer)$", "", pfad or fenster.titel).strip()
        namen = [] if dieser else self.unterlagen.namen(2)
        return (self.unterlagen.kennt(namen[0]) or "") if len(namen) == 1 else ""

    def freigegeben(self, name: str, dieser: bool = False) -> bool:
        """Hat er den Ordner, den er meint, schon einmal mit der Taste bestätigt?"""
        if name:
            return self.unterlagen.kennt(name) is not None
        try:
            wo = str(self.welcher_ordner(dieser))
        except Exception:  # Windows sagt gerade nicht, was offen ist: dann mit Taste
            return False
        return bool(wo) and (self.unterlagen.kennt_ordner(Path(wo)) or not re.search(r"[\\/]", wo) and self.unterlagen.kennt(wo) is not None)

    # -- rund um jeden Auftrag ----------------------------------------------------------------------------------------------------------------
    def vor_auftrag(self, text: str, eigener: bool = True) -> None:
        """Gleich bevor Claude ihn bekommt: nur Muster und Nachschlagen im Speicher, unter einer Millisekunde (mit offenem Ordner einige mehr). eigener False: ein Chat,
        ein Ablauf oder etwas zum Lernen, nicht sein eigener Satz."""
        d, u, o = self.d, self.unterlagen, getattr(self.d, "ordner", None)
        d.werkzeuge.fuehrung.gewollt = absicht.wechsel(text) if eigener and getattr(d, "weg", "") != "lokal" else ""
        if eigener and (ablaeufe := getattr(d, "ablaeufe", None)) is not None and ablaeufe.alle and getattr(d, "weg", "") != "lokal":
            ablaeufe.hinweis = "\n".join(f"Den Ablauf '{titel}' hat das Programm nicht gestartet: Der Satz sagt mehr oder anderes, als er kennt («{fremd}»). Es gilt, was der Nutzer jetzt sagt; "
                                         "nehmen Sie den Ablauf nur, soweit er dazu passt." for titel, fremd in gelernt.aehnlich(ablaeufe.alle.values(), text))
        if (papier := d.werkzeuge.papier) is not None:
            papier.vor_auftrag(text, eigener)
        if o is None:
            return
        if not o.an_ist:
            o.hinweis = o.hinweis or (u.weggelegt_text() if eigener else "")
            return
        eben, self._eben = self._eben, ""
        if eben == text:
            return
        dazu = eigener and not self._meint_bildschirm(text) and u.gehoert_dazu(text, o)
        o.vorab = ""
        if u.los(text, dazu):
            d.protokoll.schreibe("unterlagen", losgelassen=True)
            u.leg_weg(o.name)
            o.aus()
            o.hinweis = u.weggelegt_text() if eigener else ""
            return
        o.ruht = u.von_selbst and not dazu
        # Ganz geht er mit jeder Frage dazu mit. Hat er ihn selbst geladen, auch mit der ersten Frage danach, die in keinem Wort so dasteht ("Was muss ich bis Freitag abgeben?")
        self._dazu = dazu or eigener and not u.von_selbst and absicht.redet_vom_ordner(text)
        o.gefragt = self._dazu or eigener and not u.von_selbst and o.weiter and absicht.fragt_nach_inhalt(text)
        if dazu:
            kurz = absicht.fragt_weiter(text) == "anschluss"
            o.schlage_nach(self._frage(f"{text} {u.frage}" if kurz else text))
            u.benutzt("" if kurz else text)

    def nach_auftrag(self) -> None:
        """Nach jedem Auftrag: Was nur zu ihm gehörte, erfährt der nächste nicht."""
        d, o = self.d, getattr(self.d, "ordner", None)
        d.werkzeuge.fuehrung.gewollt = ""
        d.werkzeuge.selber_vorbei()
        if d.werkzeuge.papier is not None:
            d.werkzeuge.papier.nach_auftrag()
        self._eben = ""
        if getattr(d, "ablaeufe", None) is not None:
            d.ablaeufe.hinweis = ""
        if o is not None:
            if o.nachgesehen:  # er wird noch gebraucht, was auch immer im Satz stand
                self.unterlagen.benutzt()
                o.nachgesehen = False
            o.vorab, o.hinweis = "", ""
            o.ruht = self.unterlagen.von_selbst
            o.weiter, o.gefragt, self._dazu = self._dazu, False, False

    def aufraeumen(self) -> None:
        """Aus der Tastenschleife: Lange nichts mehr dazu gefragt, dann legt die Figur die Mappe weg. Und hat sich eine Einstellung geändert, merkt er sich, wie es davor war."""
        if (um := getattr(self.d, "umstellen", None)) is not None:
            um.pruefe()
        if self.unterlagen.abgelaufen() and not self.d.beschaeftigt():
            self.unterlagen.leg_weg(self.d.ordner.name)
            self.d.ordner.aus()

    def zu_ende(self, e, text: str, gesagt: str, eigener: bool = True) -> None:
        """Ein Auftrag ist fertig. Lief dasselbe schon einmal gut, fragt er ein einziges Mal, ob er es sich merken soll."""
        d, w = self.d, self.d.werkzeuge
        nachgelesen, getan, reflexe = self._ging_erst_nach_dem_lesen(e, eigener), list(w.getan), getattr(d, "reflexalltag", None)
        if reflexe is not None:  # ein Angebot, nicht zwei: Mit Reflexen fragt nur er, beim dritten Mal, ob es ein Reflex oder ein Ablauf werden soll. Nur was er eben erst nachlas, geht vor
            reflexe.zu_ende(e, text, eigener, anbieten=not nachgelesen)
        if e.art != "fertig":
            w.taten.halt = T("grund.stopp") if gesagt == T("angehalten") else gesagt
            return
        if reflexe is not None and not nachgelesen:
            return
        if not eigener or getattr(d, "ablaeufe", None) is None or w.ablauf_gelesen or getattr(d, "_ablauf_laeuft", False) or getattr(d, "weg", "") == "lokal" or w.fuehrung.nur_zeigen:
            return
        if e.text.rstrip(' "»”)').endswith("?") or d.alltag.vorgemerkt or d.alltag.angebot is not None:
            return
        darf = lambda: d.angebote.darf("merken")  # noqa: E731
        if not (self.wiederholt.gelungen(text, getan, darf) or nachgelesen and darf()):
            return
        from .ablaeufe import merkauftrag
        frage = T("nachlesen.merken" if nachgelesen else "merken.frage")

        def ja(mit_taste: bool) -> None:
            if d.beschaeftigt():  # er war mit etwas Neuem schneller: danach
                d.antwort(T("merken.gleich"))
                d._danach = [*d._danach, Danach(frage, ja, frage=frage)]
                return
            d.auftrag(merkauftrag("", getan, text), kurz=T("merken.verlauf"), darf_ablauf=True)
        angebot = Danach(frage, ja)
        d.protokoll.schreibe("merken_angeboten", schritte=len(getan))
        d.angebote.gefragt()
        d.alltag._biete(angebot, frage, stufe="immer", sagt=d._sag_danach)  # Dazulernen geht nur, wenn es sicher von ihm kommt (weiche.nur_mit_taste)

    def _ging_erst_nach_dem_lesen(self, e, eigener: bool) -> bool:
        """Las er in diesem Auftrag nach, und damit ging es (nachlesen.py)? Das lohnt sich schon beim ersten Mal zu behalten."""
        d, w = self.d, self.d.werkzeuge
        if e.art != "fertig" or not eigener or getattr(w, "nachlesen", None) is None or getattr(d, "ablaeufe", None) is None or w.ablauf_gelesen or getattr(d, "_ablauf_laeuft", False) or getattr(d, "weg", "") == "lokal" or w.fuehrung.nur_zeigen:
            return False
        return w.nachlesen.zu_ende(True) and len(w.getan) >= 2

    def welcher(self, namen: list[str], text: str) -> None:
        """Zwei gelernte Abläufe passen gleich gut."""
        d = self.d
        d.plan = None  # ein Plan, der noch auf sein Ja wartet, ist damit vom Tisch
        titel = [d.ablaeufe.alle[n]["titel"] if n in d.ablaeufe.alle else n for n in namen]

        def hoert(b2: Befehl, antwort: str, mit_taste: bool) -> bool:
            if d.beschaeftigt() or len(antwort.split()) > 8:
                return False
            worte = set(gelernt._staemme(antwort))
            zahl = {n: len(worte & set(gelernt._staemme(n))) for n in namen}
            beste = [n for n in namen if zahl[n] == max(zahl.values()) and zahl[n]]
            name = beste[0] if len(beste) == 1 else next((n for n, muster in zip(namen, _NUMMER) if muster.search(norm(antwort))), "") if not beste else ""
            if not name:
                return False
            d._wissen(Befehl("ablauf", text, ("machen", name, text)), text)
            return True
        d.alltag._biete(Danach(text, None, hoert), T("ablauf.welcher", namen=_oder(titel)), stufe="")
        self._hoere_zu()

    # -- mitten im Auftrag ------------------------------------------------------------------------------------------------------------------------
    def wechselt(self, text: str) -> bool:
        """"Nein, mach du das" und "Lass mich das machen, zeig nur", während er arbeitet: Der Auftrag geht weiter, nur andersherum. True: Er ist nicht falsch verstanden
        worden und beginnt nicht von vorn (alltag._waehrend); Claude erfährt den Satz mit dem nächsten Ergebnis."""
        w = self.d.werkzeuge
        wie = absicht.wechsel(text)
        if not wie or getattr(self.d, "weg", "") == "lokal" or w.plan is not None or w.darf_ablauf or (wie == "zeigen") == bool(w.fuehrung.nur_zeigen):
            return False
        self.d.protokoll.schreibe("wechsel", wie=wie)
        w.fuehrung.wechsle(wie, text)
        return True
