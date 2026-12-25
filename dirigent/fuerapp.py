"""Was das Hauptprogramm der App sagt, damit ihr Fenster stimmt, und was ein Klick dort bewirkt. Das andere Ende ist appfenster.py, die Zeilen dazwischen leitung.py.

- Von selbst (pruefe, aus der Tastenschleife): was er gerade tut (lage), was sich an den Einstellungen geändert hat (stand). Gesendet wird nur eine Änderung.
- Auf Anfrage (nimm): alles auf einmal, eine Einstellung ändern, ein Auftrag, anhalten, eine Stimme hören ...
- Die letzten Aufträge (beginnt, endet) stehen nur hier im Speicher und sind nach dem Ausschalten weg: Das Protokoll enthält absichtlich keine Inhalte, und das bleibt so.
  "Nochmals" schickt nur die Nummer; der Satz kommt von hier und geht denselben Weg wie getippt.
"""
from __future__ import annotations

import collections
import datetime as dt
import threading
import time

from . import einstellungen, leitung, stimmen, texte
from . import konfig as konfigmodul
from .texte import T

ZULETZT_MAX, TEXT_MAX, GRUND_MAX = 30, 120, 160  # so viele Aufträge; so viel von einem Satz; so viel von einem Grund
NACHHALL_S = 8.0  # so lange steht "Angehalten" oder "Das ging nicht" noch da, wenn sonst nichts läuft
STAND_S = 2.0  # so oft sieht er nach, ob mit der Stimme oder von Claude etwas umgestellt wurde
PEGEL_S = 0.08  # der Balken neben dem Mikrofon: höchstens zwölfmal je Sekunde
RUF_S, TASTE_S = 6.0, 15.0  # so lange horcht er auf seinen Namen; so lange wartet er auf die neue Taste
ZUSTAND = {"idle": "ruht", "listening": "hoert", "thinking": "denkt", "speaking": "spricht", "confirm": "karte", "stopped": "gestoppt", "error": "fehler"}


def kurz(text: str, laenge: int) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= laenge else text[:laenge].rsplit(" ", 1)[0].rstrip(" ,.;:") + " …"


class FuerApp:
    def __init__(self, d, sende=leitung.sende, uhr=time.monotonic):
        self.d, self.sende, self.uhr = d, sende, uhr
        self.an = leitung.app_da()  # in einer Konsole liest niemand mit
        self._sperre = threading.RLock()
        self._gezeigt: dict[str, object] = {}  # was die App zuletzt bekam, je Art
        self._gestolpert = False
        self._gefragt, self._naechster_stand = False, 0.0  # hat ihr Fenster schon einmal nach allem gefragt?
        self._eintraege: collections.deque = collections.deque(maxlen=ZULETZT_MAX)
        self._nr, self._laeuft, self._ende = 0, None, None  # _ende: (bis wann, "gestoppt" oder "fehler", Grund)
        self._pegel_an, self._pegel_um = False, 0.0
        self._taste = self._rufe = self._ruf = 0  # Nummer der letzten Wahl einer Taste, der letzten Probe und der Probe, die gerade läuft (0: keine)
        self._hoert_vor = False
        self._antwort, self._geantwortet = {}, threading.Event()  # auf probe()

    def _zeige(self, art: str, daten: dict) -> None:
        """Nur, wenn es sich geändert hat."""
        with self._sperre:
            if self._gezeigt.get(art) != daten:
                self._gezeigt[art] = daten
                self.sende(art, daten)

    # -- was er gerade tut --------------------------------------------------------------------------------------------------------------------------------
    def pruefe(self) -> None:
        """Aus der Tastenschleife, fünfzigmal je Sekunde: ein paar Werte lesen, meist nichts senden. Gesendet wird, ohne zu warten (leitung.sende)."""
        if not self.an:
            return
        try:
            self._zeige("lage", self.lage())
            if self._gefragt and self.uhr() > self._naechster_stand:
                self._naechster_stand = self.uhr() + STAND_S
                self.stand()
                self.wuensche()
        except Exception as e:  # noqa: BLE001  an derselben Schleife hängt der Notstopp: Eine Anzeige hält sie nie auf
            if not self._gestolpert:
                self._gestolpert = True
                self.d.protokoll.schreibe("fehler_app", teil="lage", grund=repr(e)[:200])

    def lage(self) -> dict:
        """zustand, mikrofon, dazu im Auftrag seine Worte (tut) und der Schritt, an dem er ist, oder der Grund eines Fehlers. arbeitet: Ein Auftrag läuft, oder eine Karte ist offen, auch
        wenn die Figur gerade etwas anderes zeigt (sie hört zu, solange der Nutzer die Taste hält)."""
        d = self.d
        z, arbeitet = ZUSTAND.get(d.figur.zuletzt or "idle", "ruht"), d.beschaeftigt()
        if z == "gestoppt" and self.uhr() >= d.figur.halt_bis:  # er schläft nur: Das sagt schon das Mikrofon
            z = "ruht"
        if d.figur.laedt and not arbeitet:
            z = "laedt"
        aus = {"zustand": z, "mikrofon": self.mikrofon()} | ({"arbeitet": True} if arbeitet or getattr(d.freigabe, "offen", False) else {})
        if z in ("denkt", "spricht") and self._laeuft is not None:
            gerade = d.werkzeuge.gerade
            return aus | {"tut": self._laeuft["text"], "schritt": gerade.zeile()}
        ende = self._ende
        if z in ("ruht", "gestoppt", "fehler") and ende is not None and self.uhr() < ende[0] and not arbeitet:
            return aus | {"zustand": ende[1], "grund": ende[2], "schritt": ende[2]}
        return aus

    def mikrofon(self) -> str:
        """name, frei, taste, immer, aus oder fehlt."""
        d, o = self.d, getattr(self.d, "ohr", None)
        if o is None and not d.figur.laedt or o is not None and getattr(o, "taub", lambda: False)():
            return "fehlt"
        return "aus" if d.figur.schlaeft else einstellungen.hoert(d.k.werte)

    def mikrofon_auf(self, auf: str) -> None:
        """Ein Klick auf das Mikrofon: "aus" gilt bis zum nächsten Klick oder Start, alles andere ist die Einstellung "Worauf er hört"."""
        d = self.d
        if auf == "aus":
            d.bedienung.mikro_aus()
        else:
            einstellungen.setze(d, einstellungen.HOERT, auf)

    # -- die letzten Aufträge -----------------------------------------------------------------------------------------------------------------------------
    def beginnt(self, text: str, nochmal: bool = True) -> dict:
        """Ein Auftrag läuft an. text: die Worte des Nutzers. nochmal: Lässt er sich genau so wiederholen? Nicht, was auf etwas zeigte, nicht von ihm kam oder mit der Taste
        mehr dürfte als beim ersten Mal."""
        from .weiche import ohne_weckwort
        text = " ".join((ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text).split()).strip(" ,")
        with self._sperre:
            self._nr += 1
            self._laeuft = e = {"nr": self._nr, "ganz": text, "text": kurz(text[:1].upper() + text[1:], TEXT_MAX), "um": dt.datetime.now(), "wie": "fertig", "mehr": "", "nochmal": nochmal and bool(text)}
            self._ende = None
        return e

    def ergebnis(self, art: str, grund: str) -> None:
        """Vom Ende eines Auftrags (__main__._ende_zeigen): "fertig", "gestoppt" oder etwas, das nicht ging."""
        e = getattr(threading.current_thread(), "eintrag", None)  # der Auftrag dieses Fadens: Ein alter, der noch ausläuft, meint nie den neuen
        if e is not None and art != "fertig":
            e["wie"], e["mehr"] = "angehalten" if art == "gestoppt" else "fehler", kurz(grund, GRUND_MAX)
            if art == "gestoppt" and e["mehr"].rstrip(".") == T("angehalten").rstrip("."):
                e["mehr"] = ""  # das Zeichen daneben sagt es schon

    def endet(self, e: dict, gestoppt: bool = False) -> None:
        with self._sperre:
            if gestoppt and e["wie"] == "fertig":
                e["wie"] = "angehalten"
            e["um"] = dt.datetime.now()
            if e["text"]:
                self._eintraege.appendleft(e)
            if self._laeuft is e:
                self._laeuft = None
            if e["wie"] != "fertig":
                self._ende = (self.uhr() + NACHHALL_S, "gestoppt" if e["wie"] == "angehalten" else "fehler", e["mehr"])
            if self.an:
                self._zeige("zuletzt", self.zuletzt())
                self._zeige("kosten", self.kosten())

    def zuletzt(self) -> dict:
        heute = dt.date.today()
        tag = lambda um: {0: "heute", 1: "gestern"}.get((heute - um.date()).days, "frueher")  # noqa: E731
        return {"eintraege": [{n: e[n] for n in ("nr", "text", "wie", "mehr", "nochmal")} | {"wann": f"{e['um']:%H:%M}", "tag": tag(e["um"])} for e in list(self._eintraege)]}

    def kosten(self) -> dict:
        b = self.d.kostenbuch
        return {"heute": round(b.tag(), 4), "monat": round(b.monat(), 4)}

    def wuensche(self) -> None:
        """Die Wunschliste (umstellen.py), leer, solange das Experiment aus ist."""
        um = getattr(self.d, "umstellen", None)
        self._zeige("wuensche", {"eintraege": um.fuer_app() if um is not None else []})

    def _tu_wunsch_weg(self, n: dict) -> None:
        if (um := getattr(self.d, "umstellen", None)) is not None:
            um.wuensche.weg(str(n.get("text") or ""))
            self.wuensche()

    # -- die Einstellungen ----------------------------------------------------------------------------------------------------------------------------------
    def werte(self) -> dict:
        """Was gerade gilt, mit unseren Kennungen. stimme: womit er in dieser Sprache wirklich spricht, auch wenn dazu nichts gewählt ist."""
        try:
            stimme = self.d.mund.kennung()
        except Exception:  # noqa: BLE001  ohne sie steht die Stimme eben blass da
            stimme = None
        return einstellungen.jetzt(self.d.k.werte) | ({"stimme": stimme} if stimme else {})

    def stand(self, ganz: bool = False) -> None:
        with self._sperre:
            davor, jetzt = {} if ganz else self._gezeigt.get("werte") or {}, self.werte()
            if neu := {n: w for n, w in jetzt.items() if n not in davor or davor[n] != w}:
                self._gezeigt["werte"] = jetzt
                self.sende("stand", {"werte": neu})

    def alles(self) -> None:
        """Das Fenster ging auf: zuerst, was sofort da ist, dann, wozu er Windows fragen muss (Stimmen, Mikrofone, Claude Code)."""
        self._gefragt = True
        self.stand(ganz=True)
        with self._sperre:
            for art in ("lage", "zuletzt", "kosten"):
                self._gezeigt.pop(art, None)
            self._zeige("lage", self.lage())
            self._zeige("zuletzt", self.zuletzt())
            self._zeige("kosten", self.kosten())
            self._gezeigt.pop("wuensche", None)
            self.wuensche()
        self.reflexe()
        self.sende("stand", {"wahl": self.wahl(), "schirme": self.schirme(), "gesperrt": self.gesperrt(), "neustart": [e.id for e in einstellungen.EINSTELLUNGEN if e.gilt == einstellungen.NEUSTART]})

    # -- Reflexe: die Sammlung (reflexe.py) -----------------------------------------------------------------------------------------------------------------------
    def reflexe(self) -> None:
        """Was er ohne Nachdenken kann, nach jeder Änderung; an False: ausgeschaltet."""
        r, alltag = getattr(self.d, "reflexe", None), getattr(self.d, "reflexalltag", None)
        if self.an:
            self._zeige("reflexe", {"an": r is not None, "liste": alltag.fuer_app() if alltag is not None else r.fuer_app() if r is not None else []})

    def _tu_reflex(self, n: dict) -> None:
        """Ausprobieren und weiter üben gehen denselben Weg wie gesagt, vergessen und umbenennen sofort."""
        d, r, id_ = self.d, getattr(self.d, "reflexe", None), str(n.get("id") or "")
        if (alltag := getattr(d, "reflexalltag", None)) is not None and alltag.aus_app(str(n.get("tat")), id_, str(n.get("neu") or "")):  # einer aus dem Alltag (reflexalltag.py)
            return
        if r is None or n.get("tat") != "zurueck" and r.finde(id_) is None:
            return
        tat = n.get("tat")
        if tat == "vergessen":
            r.vergiss(id_)
        elif tat == "zurueck":
            r.hol_zurueck(id_)
        elif tat == "umbenennen":
            from .reflexe import ReflexFehler
            try:
                r.nenne_um(id_, str(n.get("neu") or ""))
            except ReflexFehler:
                self.sende("meldung", {"text": T("reflex.name_da"), "rot": True})
                self._gezeigt.pop("reflexe", None)  # die Seite zeigt sonst weiter den neuen
                self.reflexe()
        elif d.beschaeftigt():
            self.sende("meldung", {"text": T("kon.app.nein.arbeitet"), "rot": True})
        elif tat == "ausprobieren":
            from .weiche import Befehl
            d._mit_taste_jetzt = True  # ein Klick des Nutzers
            d.auftrag(r.finde(id_)["titel"], Befehl("reflex", r.finde(id_)["titel"], (id_,)))
        elif tat == "ueben":
            d.satz(T("reflex.weiter", titel=r.finde(id_)["titel"]), True)  # wie getippt: Claude übt mit ihm weiter

    def _teil(self, name: str, tut, sonst):
        """Fällt eine Frage an Windows aus, fehlt nur diese Auswahl."""
        try:
            return tut()
        except Exception as e:  # noqa: BLE001
            self.d.protokoll.schreibe("fehler_app", teil=name, grund=repr(e)[:200])
            return sonst

    def wahl(self) -> dict:
        return {n: self._teil(n, tut, []) for n, tut in (("stimme", self._stimmen), ("ohr.mikrofon", self._mikrofone), ("gehirn.modell", self._modelle), ("gehirn.weg", self._wege), ("gehirn.konto", self._konten))}

    def _stimmen(self) -> list[dict]:
        sprache = texte.grundsprache()
        da = stimmen.vorhanden(self.d.mund, sprache)
        neu = stimmen.ladbar(sprache, da) if stimmen.piper_geht() else []
        return [{"wert": s.kennung, "name": s.heisst()} for s in da[:10]] + [{"wert": s.kennung, "name": s.heisst(), "mb": s.mb} for s in neu]

    def _mikrofone(self) -> list[dict]:
        from . import mikrofon
        fest = str(self.d.k["ohr"].get("mikrofon") or "")
        aus = []
        for name in (n for n in (mikrofon.da() or ((), ""))[0] if n):
            meint = bool(fest) and fest.lower() in name.lower() and all(x["wert"] != fest for x in aus)
            aus.append({"wert": fest if meint else name, "name": name})
        return aus

    @staticmethod
    def _modelle() -> list[dict]:
        def name(m: str) -> str:  # "claude-opus-5-6" ist Opus 5.6
            teile = m.split("-")
            return f"{teile[1].capitalize()} {'.'.join(teile[2:])}"
        e = einstellungen.NACH_ID["gehirn.modell"]
        reihe = ("haiku", "sonnet", "opus-5-5", "opus-5-6", "fable")
        return [{"wert": w.wert, "name": name(w.wert), "empfohlen": w.wert == e.vorgabe} for w in sorted(e.werte, key=lambda w: next((i for i, r in enumerate(reihe) if r in w.wert), 9))]

    def _wege(self) -> list[dict]:
        from .abo import finde_claude
        from .einrichten import ollama_stand
        d = self.d
        fehlt = {"abo": lambda: not finde_claude(), "api": lambda: not d.api_bereit(), "lokal": lambda: bool(ollama_stand(str(d.k["gehirn"].get("lokal_modell") or "")))}
        return [{"wert": w, "fehlt": d.weg != w and bool(self._teil(w, f, True))} for w, f in fehlt.items()]

    def _konten(self) -> list[dict]:
        from pathlib import Path
        zweit = konfigmodul.ZWEITKONTO
        da = self.d.k["gehirn"].get("konto") == zweit or (Path.home() / f".claude-{zweit}").exists()
        if not da:
            from .einrichten import tresor_holen
            da = bool(self._teil("konto", lambda: tresor_holen(f"anthropic_{zweit}"), None))
        return [{"wert": w.wert, "name": w.name[texte.grundsprache() == "en"]} for w in einstellungen.NACH_ID["gehirn.konto"].werte] if da else []

    def schirme(self) -> list[dict]:
        """Wie die Bildschirme stehen, und wie jeder in [augen] bildschirm heisst: so, wie er steht (ordnen.schirm_namen), und eine Nummer, wo es keinen Namen gibt."""
        def tut():
            from .ordnen import schirm_namen
            a = self.d.augen
            alle, fest = a.alle(), a.fester_schirm()
            namen_ = schirm_namen([{"bereich": (x, y, x + b, y + h)} for x, y, b, h in (s[:4] for s in alle)])

            def heisst(i: int) -> str:
                return namen_[i] if namen_[i] in konfigmodul.SCHIRM_WAHL else "haupt" if tuple(alle[i][:2]) == (0, 0) else str(i)
            aus = [{"wert": (w := heisst(i)), "x": s[0], "y": s[1], "b": s[2], "h": s[3], **({"name": T("kon.app.schirm", nr=i + 1)} if w.isdigit() else {})} for i, s in enumerate(alle)]
            if fest is not None and 0 <= fest < len(aus):  # der gewählte heisst so, wie er gewählt wurde ("haupt"): Sonst wäre keiner angekreuzt
                aus[fest]["wert"] = konfigmodul.arbeitsschirm(self.d.k)
            return aus
        return self._teil("schirme", tut, [])

    def gesperrt(self) -> dict:
        o = getattr(self.d, "ohr", None)
        return {"ohr.zweisprachig": T("kon.app.nein.grafikkarte") if o is not None and getattr(o, "auf_cpu", False) else ""}

    def _setze(self, daten: dict) -> None:
        """Genau eine Antwort je Änderung, mit dem Wert, der danach wirklich gilt."""
        d, id_ = self.d, str(daten.get("id"))
        try:
            gilt = einstellungen.setze(d, id_, daten.get("wert"), daten.get("trotzdem") is True)
            self.sende("gesetzt", {"id": id_, "gilt": gilt, "wert": self.werte().get("stimme" if id_.startswith("mund.stimme_") else id_)})
        except einstellungen.FalscherWert as e:
            self.sende("gesetzt", {"id": id_, "fehler": str(e), **({"nochmals": True} if e.nochmals else {})})
        except Exception as e:  # noqa: BLE001  sonst wartete die Seite für immer
            d.protokoll.schreibe("fehler_app", teil="setze", was=id_, grund=repr(e)[:200])
            self.sende("gesetzt", {"id": id_, "fehler": T("programmfehler", name=type(e).__name__)})
        if id_ == "ohr.sprache":  # andere Sprache, andere Stimmen
            self._im_faden(self.alles)
        else:
            self.stand()

    # -- was hereinkommt ------------------------------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _im_faden(tut, *a) -> None:
        threading.Thread(target=tut, args=a, daemon=True).start()

    def nimm(self, art: str, daten: dict) -> None:
        """Eine Nachricht der App: stand, setze, probe, umschlag, oder was die Seite schickt (schritt, tu). Der erste Start nimmt sich zuerst, was zu ihm gehört."""
        if art == "stand":
            self._im_faden(self.alles)
        elif art == "setze":
            self._setze(daten)
        elif art == "sag":  # was die App für ihn tat, weil er es sagte (app._gesagt)
            if (satz := str(daten.get("satz"))).startswith("eigene."):
                self.d.antwort(T(satz))
        elif art == "probe":
            self._antwort = daten
            self._geantwortet.set()
        elif art == "umschlag":  # was dem Fenster geschah, während er es zog (fensterfarbe.Umschlaege): ein Kennwort und Zahlen, sonst nichts
            if (was := daten.get("was")) in ("gezogen", "skala", "neu"):
                self.d.protokoll.schreibe("app_fenster", was=was, **{n: daten[n] for n in ("ms", "groesse", "skala", "schirm", "von", "nach") if isinstance(daten.get(n), int)},
                                          **({"wechsel": w} if isinstance(w := daten.get("wechsel"), list) and all(isinstance(x, list) and all(isinstance(z, int) for z in x) for x in w) else {}))
        elif art in ("schritt", "tu"):
            aus_app = getattr(self.d.kennenlernen, "aus_app", None)
            if aus_app is not None and aus_app({"art": art, **daten}) or art != "tu":
                return
            if (tut := getattr(self, f"_tu_{daten.get('was')}", None)) is not None:
                tut(daten)

    def einrichten(self, bild: dict) -> None:
        """Vom ersten Start, bei jeder Änderung: was die Seite zeigen soll (kennenlernen.fuer_app). bild leer: Er ist vorbei."""
        fuer_app = getattr(self.d.kennenlernen, "fuer_app", None)
        self.sende("einrichten", {"laeuft": bool(bild), "nachrichten": list(fuer_app() or []) if fuer_app is not None else []})

    def _tu_auftrag(self, n: dict) -> None:
        if text := str(n.get("text") or "").strip():
            self.d.satz(text[:4000], True)  # wie getippt

    def _tu_nochmal(self, n: dict) -> None:
        e = next((e for e in self._eintraege if e["nr"] == n.get("nr") and e["nochmal"]), None)
        if e is not None:
            self.d.protokoll.schreibe("app_nochmal")
            self.d.satz(e["ganz"], True)

    def _tu_addon(self, n: dict) -> None:
        """Ein Klick unter "Add-ons" (addons.py)."""
        if (a := getattr(self.d, "addons", None)) is None:
            self.sende("meldung", {"text": T("kon.s.a.addon"), "rot": True})
        else:
            a.aus_app(n)
        self.sende("addons", a.fuer_app() if a is not None else {})

    def _tu_anhalten(self, n: dict) -> None:
        self._im_faden(self.d.stopptaste)

    def _tu_mikrofon(self, n: dict) -> None:
        self.mikrofon_auf(str(n.get("auf")))
        self.stand()

    def _tu_pruefen(self, n: dict) -> None:
        self.d.satz(T("kon.app.pruef_dich"), True)

    def _tu_pegel(self, n: dict) -> None:
        self._pegel_an = n.get("an") is True
        if (o := getattr(self.d, "ohr", None)) is not None:
            o.misst = self.pegel if self._pegel_an else None

    def pegel(self, laut: float) -> None:
        """Vom Ohr, bei jedem Stück Ton, solange die App den Balken zeigt."""
        jetzt = self.uhr()
        if self._pegel_an and jetzt - self._pegel_um >= PEGEL_S:
            self._pegel_um = jetzt
            self.sende("pegel", {"wert": round(min(laut * 12, 1.0), 2)})

    # -- eine Stimme hören oder laden --
    def _tu_anhoeren(self, n: dict) -> None:
        d, stimme = self.d, str(n.get("stimme") or "")
        d.mund.still()
        if not stimme:
            self.sende("stimme_spielt", {"stimme": ""})
        elif d.beschaeftigt():
            self.sende("meldung", {"text": T("kon.app.nein.arbeitet"), "rot": True})
        elif d.mund.stumm or not d.mund.an:
            self.sende("meldung", {"text": T("stimme.gerade_aus"), "rot": True})
        else:
            self._im_faden(self._spiele, stimme)

    def _spiele(self, stimme: str) -> None:
        d = self.d
        self.sende("stimme_spielt", {"stimme": stimme})
        try:
            with texte.in_sprache(texte.grundsprache()):
                d.mund.sage(T("kon.app.hoerprobe"), zeige=lambda _: None, stimme=stimme)
            bis = self.uhr() + 30
            while d.mund.spricht.is_set() and self.uhr() < bis:
                time.sleep(0.05)
        finally:
            self.sende("stimme_spielt", {"stimme": ""})

    def _tu_stimme_laden(self, n: dict) -> None:
        wahl, s = stimmen.fuer(self.d), next((s for reihe in stimmen.KATALOG.values() for s in reihe if s.kennung == n.get("stimme")), None)
        if s is None or not stimmen.piper_geht():
            self.sende("meldung", {"text": T("stimme.piper_fehlt"), "rot": True})
        elif wahl._laedt:
            self.sende("meldung", {"text": T("stimme.laedt_schon")})
        else:
            wahl._laedt = True
            self.sende("meldung", {"text": T("stimme.laedt", namen=s.heisst(), mb=s.mb)})
            self._im_faden(self._lade, wahl, s)

    def _lade(self, wahl, s) -> None:
        from . import mund
        try:
            mund.piper_holen(s.was, self.d.mund.piper_modell.parent, lambda zeile: print(texte.uebersetze(zeile), flush=True))
            self.d.protokoll.schreibe("stimme_geladen", namen=[s.was])
            self.sende("meldung", {"text": T("kon.app.geladen", name=s.heisst())})
        except Exception as e:  # noqa: BLE001
            self.d.protokoll.schreibe("fehler_stimme", grund=repr(e)[:200])
            grund = "fehlt" if getattr(e, "code", None) == 404 else "platz" if getattr(e, "errno", None) == 28 else "netz"
            self.sende("meldung", {"text": T("stimme.lade_fehler", grund=T(f"stimme.grund.{grund}")), "rot": True})
        finally:
            wahl._laedt = False
        self.sende("stand", {"wahl": self.wahl()})

    # -- eine andere Sprechtaste --
    def _tu_taste_waehlen(self, n: dict) -> None:
        self._taste += 1
        if n.get("an") is True:
            self._im_faden(self._suche_taste, self._taste)

    def _suche_taste(self, nr: int) -> None:
        """Die nächste Taste, die er drückt und wieder loslässt: Erst danach gilt sie, sonst nähme er schon das Loslassen für einen Satz auf."""
        from .windows import SPRECHTASTEN
        d, bis = self.d, self.uhr() + TASTE_S
        frei = [t for t in SPRECHTASTEN if t != d.k["tasten"]["stopp"]]
        fest, gewaehlt = {t for t in frei if d.w.gedrueckt(t)}, ""  # was schon unten ist, klemmt oder gehört zum Klick
        while self._taste == nr and self.uhr() < bis:
            unten = {t for t in frei if d.w.gedrueckt(t)}
            fest &= unten
            if gewaehlt and gewaehlt not in unten:
                einstellungen.setze(d, "tasten.sprechen", gewaehlt)
                break
            gewaehlt = gewaehlt or next(iter(unten - fest), "")
            time.sleep(0.02)
        if self._taste == nr:
            self.sende("taste", {"id": d.k["tasten"]["sprechen"]})  # auch, wenn keine kam: Dann bleibt es die alte
            self.stand()

    # -- ihn rufen, ohne dass er etwas tut --
    def _tu_rufprobe(self, n: dict) -> None:
        self._ruf_zu()
        if n.get("an") is not True:
            return
        o = getattr(self.d, "ohr", None)
        if o is None or self.mikrofon() == "fehlt":
            self.sende("gerufen", {"gehoert": False})
            return
        self._rufe += 1
        nr = self._ruf = self._rufe
        self._hoert_vor = o.zuhoeren.is_set()
        o.zuhoeren.set()  # auch wenn er sonst nur auf die Taste hört: Der Klick eben war die Bitte darum
        uhr = threading.Timer(RUF_S, lambda: self._ruf == nr and self._gerufen(False))
        uhr.daemon = True
        uhr.start()

    def _ruf_zu(self) -> None:
        if self._ruf:
            self._ruf = 0
            if not self._hoert_vor and getattr(self.d, "ohr", None) is not None:
                self.d.ohr.zuhoeren.clear()

    def _gerufen(self, gehoert: bool) -> None:
        self._ruf_zu()
        self.sende("gerufen", {"gehoert": gehoert})

    def ruft(self, text: str) -> bool:
        """Vom Hauptprogramm, bei jedem Satz ohne Taste: War das der Ruf, auf den die Probe wartet? Dann ist es kein Auftrag."""
        if not self._ruf:
            return False
        from . import namen
        from .weiche import ohne_weckwort
        liste = self.d.k["ohr"]["weckwoerter"]
        if ohne_weckwort(text, liste) is None:
            if not (getattr(liste, "neu", False) and (wort := namen.lerne(text, liste.name))):
                return True  # im Zimmer wird geredet: kein Auftrag, und die Probe läuft weiter
            namen.merke_klang(self.d, wort)
        namen.gehoert(self.d, text)
        self._gerufen(True)
        return True

    # -- für "Prüf dich" --
    def probe(self, hoechstens_s: float) -> dict:
        """Geht das Fenster der App auf? {"ok", "ms", "grund"}; leer: Sie antwortet nicht."""
        self._antwort = {}
        self._geantwortet.clear()
        self.sende("probe", {})
        self._geantwortet.wait(hoechstens_s)
        return self._antwort
