"""Add-ons: Zusätze für ihn, jeder ein Ordner in dirigent/addons/ (Vertrag und Liste der Anlässe: dirigent/addons/LIESMICH.md).

- lies, alle: ein Ordner als Addon. Was nicht zum Vertrag passt, erscheint nicht und stört nicht.
- Stand: was der Nutzer ein- und ausgeschaltet und eingestellt hat, und wann etwas zuletzt zu sehen war (addons.json im Datenordner). Auch die App liest und schreibt ihn.
- Lauf: ein laufendes Add-on, ein eigener Prozess mit eigener Webansicht (haupt), ohne Netz, durchklickbar. Er kennt nichts von Morph, nur die Nachrichten des Vertrags. Nach einem
  Fehler oder 4 Sekunden Stille endet genau dieser Prozess; die Bühne und alles andere merken nichts davon.
- Addons: die Seite im Hauptprogramm. los (auf Zuruf), anlass (ein Moment, wenn es gerade passt), halt ("Stopp"), pruefe (aus der Tastenschleife).

Aus ([addons] an = false) wird diese Datei nicht einmal geladen, und Claude erfährt nichts davon. Text aus einem Add-on oder vom Bildschirm ist nie ein Auftrag: Ein Add-on kann nur sagen, dass es
bereit ist, lebt, fertig ist oder einen Fehler hat.
"""
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .texte import T, sprache

WURZEL = Path(__file__).resolve().parent / "addons"
WIRT = Path(__file__).resolve().parent / "web" / "addon.html"
MELDET = "ADDON:"  # damit beginnt die Konsolenzeile des Wirts (web/addon.html)
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
ABGELOEST = frozenset({"reflex-gelernt"})  # heisst seit 0.9.2 "reflex". "Neue Fassung holen" löscht nichts: Der alte Ordner bleibt auf dem PC liegen, und in der App stünde eines, das nie kommen kann
JSON_MAX, SEITE_MAX, REGLER_MAX = 64_000, 8_000_000, 3
STILL_S, BEREIT_S, LADEN_S = 4.0, 8.0, 40.0  # so lange darf es schweigen, bis zu "bereit" brauchen, und so lange Windows, bis der Prozess überhaupt steht
WEG_S = 0.6  # nach "halt" ist nach 200 ms nichts mehr zu sehen (haupt); lebt der Prozess so viel später noch, wird er beendet
MOMENT_MAX_S = 20.0  # länger bleibt kein Moment, was auch immer in seiner addon.json steht
GELERNT_WARTET_S, NACH_STOPP_S = 900.0, 4.0  # "Das kann ich jetzt" darf sich verspäten, aber nicht ausfallen: so lange wartet es auf einen guten Augenblick, und so lange ist nach einem "Stopp" keiner
WARTET_S = 25.0  # so lange wartet ein Moment darauf, dass es passt; dann fällt er aus, ohne zu zählen
TIPPT_S, SCHAUT_S, TON_S = 2.5, 1.0, 4.0  # so lange nach der letzten Taste tippt er noch; so lange sieht er zuerst hin, ob einer tippt; so lange nach dem letzten Ton läuft noch ein Video
FENSTER_S, FENSTER_ZIEHT_S = 0.15, 0.03  # so oft sieht er nach, wo das vorderste Fenster liegt; und so oft, solange es gezogen wird, sonst hinkte das Licht in Sprüngen nach
MINUTEN, MINUTEN_MAX, AUSKLANG_S = 30, 240, 3.0
DECKT = {"fokus": "unten", "schwarzes-loch": "oben"}  # diese werden für eine Weile zur Figur: Die Bühne lässt sie zurücktreten oder still darunter ruhen, sonst schaute sie hervor (web/figuren.js, deckt)
NEBEN = {"reflex": [350, 190], "dateien": [310, 220]}  # so viel Platz braucht es neben der Figur (Breite, Höhe)
WARM_S = 150.0  # so lange steht ein Moment höchstens bereit, ohne dass etwas geschieht (waerme)
BLICK_NAMEN, BLICK_MAX_S = 60, 120.0  # so viele Namen bekommt der Ordnerblick; so lange steht er höchstens, auch wenn noch geordnet wird

# Die Anlässe, die Morph kennt: wie sie in addon.json heissen, und wie sie in der App stehen. Ein neuer Ordner mit einem davon läuft ohne eine Zeile Code
ANLAESSE = {
    "auf Zuruf": ("zuruf", ("Auf Ihren Zuruf", "When you ask for it")),
    "Ordner gelesen": ("ordner", ("Wenn er einen Ordner liest", "When it reads a folder")),
    "Auftrag gescheitert, später geschafft": ("naht", ("Wenn er an etwas Grossem scheitert, und wenn es später klappt", "When it fails at something big, and when it works out later")),
    "Lösung gefunden": ("loesung", ("Wenn erst der dritte Weg zum Ziel führt", "When only the third way works")),
    "Reflex": ("reflex", ("Wenn ein Reflex sitzt, läuft, nicht mehr klappt oder repariert ist", "When a reflex is learned, runs, no longer works or is repaired")),
    "Dateien ohne Fenster": ("dateien", ("Wenn er im Hintergrund Dateien ansieht oder ordnet", "When it looks at or sorts files in the background")),
    "langer Auftrag fertig": ("lang", ("Wenn er lange allein gearbeitet hat und fertig ist", "When it has finished a long task on its own")),
    "neue Fassung": ("fassung", ("Wenn er zum ersten Mal in einer neuen Fassung startet", "When it starts in a new version for the first time")),
}
# Dieselben Anlässe in den Worten des Entwurfs: Seine addon.json gelten, wie sie kommen
AUCH = {
    "beim ersten Lesen eines Ordners": "Ordner gelesen",
    "ein langer Auftrag scheitert wirklich, oder derselbe gelingt später ganz": "Auftrag gescheitert, später geschafft",
    "mehrere Wege scheitern, und einer führt doch zum Ziel": "Lösung gefunden",
    "ein Reflex sitzt, läuft, klappt nicht mehr oder ist repariert": "Reflex",
    "ein Reflex wächst, sitzt, läuft, klappt nicht mehr oder ist repariert": "Reflex",
    "wenn er im Hintergrund Dateien sucht, ordnet oder verschiebt": "Dateien ohne Fenster",
}
SOFORT = frozenset({"ordner", "reflex"})  # nur während es geschieht: Danach hätte es keinen Sinn mehr. Alle anderen warten, bis er ruht
MITTEN = frozenset({"reflex"})  # gehört zu dem, was er eben tat: Der Ton des Lieds, das der Reflex eben startete, hält es nicht auf. Vollbild und Spiel schon
VERSCHWIEGEN = frozenset({"dateien", "ordner"})  # bekommt Namen von Dateien oder Ordnern: Was es bei einem Fehler sagt, kommt nicht ins Protokoll
_R, _K = 30.5, 30.5 * 0.5523  # Aurora ist rund und kleiner als Morph (web/aurora.js, umriss): vier Bögen um die Mitte ihres Kastens, 128 Einheiten sind eine Kante
UMRISS_AURORA = [0, -_R, _K, -_R, _R, -_K, _R, 0, _R, _K, _K, _R, 0, _R, -_K, _R, -_R, _K, -_R, 0, -_R, -_K, -_K, -_R, 0, -_R]  # danach richten sich Goldnaht und die Linien der anderen (lage.figur.umriss)
KANN = frozenset({"fenster", "ende", "figur", "schirme", "arbeitsplatz",  # was ein Add-on unter "braucht" verlangen darf; ab hier Felder aus den Daten des Vertrags
                  "was", "kennung", "wege", "fortschritt", "name", "vorher_s", "nachher_s", "versuche", "naht", "ordner", "eintraege", "gesamt", "punkt",
                  "stand", "von", "warum", "warte_s"})
_TAG = 86400.0
HAEUFIG = {"jedes mal": 0.0, "einmal am tag": _TAG, "einmal in der woche": 7 * _TAG, "einmal im monat": 30 * _TAG, "einmal im jahr": 365 * _TAG}
JE_DING = re.compile(r"einmal (?:je|pro) |nur beim ersten mal|einmal ausser")
WIE_OFT = ("wie-oft", "oft")  # ein Regler mit dieser Kennung stellt, wie oft es höchstens kommt; seine Werte heissen wie oben


class AddonFehler(ValueError):
    """Warum ein Ordner kein Add-on ist, fürs Protokoll."""


@dataclass(frozen=True)
class Regler:
    id: str
    name: dict
    werte: tuple[dict, ...]
    standard: int


@dataclass(frozen=True)
class Addon:
    id: str
    ordner: Path
    name: dict
    satz: dict
    art: str  # funktion oder moment
    anlass: str
    hoechstens: str
    dauer_s: float
    braucht: frozenset = frozenset()
    regler: tuple[Regler, ...] = ()
    wofuer: str = ""  # für Claude: wann der Nutzer es meint; ohne gilt der Satz
    worte: dict = field(default_factory=dict)  # anlass und hoechstens auf Deutsch und Englisch, wenn sie so dastehen
    fuer: str = ""  # nur für diese Figur gemacht (konfig.SKINS); "": für jede
    statt: str = ""  # dieses andere tritt dann zurück

    @property
    def grund(self) -> str:
        """Worauf es wartet, als kurzes Wort ("zuruf", "ordner" ...); "" heisst: Diesen Anlass gibt es (noch) nicht."""
        n = _glatt(self.anlass)
        n = next((_glatt(kurz) for lang, kurz in AUCH.items() if _glatt(lang) == n), n)
        return next((kurz for text, (kurz, _) in ANLAESSE.items() if _glatt(text) == n), "") if self.braucht <= KANN else ""

    def stufe(self, regler: str, werte: dict) -> int | None:
        """Wo dieser Regler steht. None: Diesen hat es nicht."""
        return werte.get(regler) if any(r.id == regler for r in self.regler) else None

    def heisst(self, sp: str | None = None) -> str:
        return self.name[(sp or sprache()) if (sp or sprache()) in self.name else "de"]


def _glatt(text: str) -> str:
    return " ".join(str(text).lower().replace("ß", "ss").split()).strip(" .")


def _zwei(d: dict, feld: str, hoechstens: int) -> dict:
    """Ein Text auf Deutsch und Englisch; fehlt Englisch, gilt der deutsche."""
    w = d.get(feld)
    w = {"de": w} if isinstance(w, str) else w
    if not isinstance(w, dict) or not isinstance(w.get("de"), str) or not w["de"].strip():
        raise AddonFehler(f"{feld} fehlt")
    aus = {"de": w["de"], "en": w["en"] if isinstance(w.get("en"), str) and w["en"].strip() else w["de"]}
    if any(len(t) > hoechstens or not all(z.isprintable() for z in t) for t in aus.values()):
        raise AddonFehler(f"{feld} ist zu lang oder enthält Steuerzeichen")
    return aus


def lies(ordner: Path) -> Addon:
    """Ein Ordner nach dem Vertrag. AddonFehler, wenn etwas nicht stimmt."""
    ort = ordner / "addon.json"
    try:
        if ort.stat().st_size > JSON_MAX:
            raise AddonFehler("addon.json ist zu gross")
        d = json.loads(ort.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        raise e if isinstance(e, AddonFehler) else AddonFehler(f"addon.json: {type(e).__name__}") from e
    if not isinstance(d, dict) or d.get("vertrag") != 1:
        raise AddonFehler("nicht nach Vertrag 1")
    if not isinstance(id_ := d.get("id"), str) or not ID.fullmatch(id_) or id_ != ordner.name:
        raise AddonFehler("id passt nicht zum Ordner")
    if d.get("art") not in ("funktion", "moment"):
        raise AddonFehler("art ist weder funktion noch moment")
    dauer = d.get("dauer_s", 0)
    if not isinstance(dauer, (int, float)) or isinstance(dauer, bool) or not 0 <= dauer <= 3600:
        raise AddonFehler("dauer_s")
    braucht = d.get("braucht", [])
    if not isinstance(braucht, list) or not all(isinstance(b, str) for b in braucht):
        raise AddonFehler("braucht")
    regler = d.get("regler", [])
    if not isinstance(regler, list) or len(regler) > REGLER_MAX:
        raise AddonFehler(f"mehr als {REGLER_MAX} Regler")
    fertig = []
    for r in regler:
        if not isinstance(r, dict) or not isinstance(r.get("id"), str) or not ID.fullmatch(r["id"]) or r["id"] in [x.id for x in fertig]:
            raise AddonFehler("Regler ohne eigene id")
        werte = r.get("werte")
        if not isinstance(werte, list) or not 2 <= len(werte) <= 6:
            raise AddonFehler(f"Regler {r['id']}: werte")
        standard = r.get("standard", 0)
        if not isinstance(standard, int) or isinstance(standard, bool) or not 0 <= standard < len(werte):
            raise AddonFehler(f"Regler {r['id']}: standard")
        fertig.append(Regler(r["id"], _zwei(r, "name", 40), tuple(_zwei({"w": w}, "w", 40) for w in werte), standard))
    seite = ordner / "index.html"
    try:
        if seite.is_symlink() or not seite.is_file() or not 0 < seite.stat().st_size <= SEITE_MAX:
            raise AddonFehler("index.html fehlt oder ist zu gross")
    except OSError as e:
        raise AddonFehler("index.html") from e
    from .konfig import SKINS
    fuer, statt = d.get("fuer", ""), d.get("statt", "")
    if fuer not in ("", *SKINS) or not isinstance(statt, str) or statt and not (fuer and ID.fullmatch(statt)):
        raise AddonFehler("fuer oder statt")
    worte = {n: _zwei(d, n, 120) for n in ("anlass", "hoechstens") if isinstance(d.get(n), dict)}
    d |= {n: w["de"] for n, w in worte.items()}
    text = lambda n, hoechstens: str(d.get(n) or "")[:hoechstens] if isinstance(d.get(n), str) else ""  # noqa: E731
    return Addon(id_, ordner, _zwei(d, "name", 40), _zwei(d, "satz", 200), d["art"], text("anlass", 120), text("hoechstens", 120) or "jedes Mal", float(dauer), frozenset(braucht), tuple(fertig), " ".join(text("wofuer", 400).split()), worte, fuer, statt)


def alle(wurzel: Path = WURZEL) -> tuple[list[Addon], dict[str, str]]:
    """(die Add-ons, die übrigen Ordner mit dem Grund). Funktionen zuerst, darin nach Namen."""
    gut, schlecht = [], {}
    try:
        ordner = sorted(o for o in wurzel.iterdir() if o.is_dir() and not o.name.startswith((".", "_")) and o.name not in ABGELOEST)
    except OSError:
        return [], {}
    for o in ordner:
        try:
            gut.append(lies(o))
        except AddonFehler as e:
            schlecht[o.name] = str(e)
        except Exception as e:  # noqa: BLE001  ein kaputter Ordner stört die anderen nie
            schlecht[o.name] = type(e).__name__
    return sorted(gut, key=lambda a: (a.art != "funktion", a.name["de"].lower())), schlecht


def passend(liste: list[Addon], wer: str) -> list[Addon]:
    """Welche es bei dieser Figur gibt: Was für eine andere gemacht ist, nicht, und was dafür zurücktritt, auch nicht."""
    weg = {a.statt for a in liste if a.fuer == wer and a.statt}
    return [a for a in liste if a.fuer in ("", wer) and a.id not in weg]


def zahl_darin(text: str) -> float | None:
    """"30 min" ist 30."""
    return float(m[0].replace(",", ".")) if (m := re.search(r"\d+(?:[.,]\d+)?", str(text))) else None


# -- Was der Nutzer eingestellt hat ------------------------------------------------------------------------------------------------------------------
class Stand:
    """addons.json: {"addons": {id: {"an", "werte", "kaputt", "zuletzt", "gesehen"}}, "risse": [...], "fassung": "0.9.2"}. Dort stehen keine Inhalte: Wovon ein Moment handelte, nur als Kennung."""
    GESEHEN_MAX = 400

    def __init__(self, pfad: Path):
        self.pfad, self._sperre = pfad, threading.RLock()

    def _roh(self) -> dict:
        try:
            d = json.loads(self.pfad.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return d if isinstance(d, dict) else {}

    def eines(self, id_: str) -> dict:
        alle_ = self._roh().get("addons")
        e = alle_.get(id_) if isinstance(alle_, dict) else None
        return e if isinstance(e, dict) else {}

    def aendere(self, id_: str = "", **neu) -> bool:
        """id_ leer: etwas, das keinem Add-on gehört."""
        with self._sperre:
            d = self._roh()
            if id_:
                d["addons"] = d["addons"] if isinstance(d.get("addons"), dict) else {}
                ziel = d["addons"][id_] = d["addons"][id_] if isinstance(d["addons"].get(id_), dict) else {}
            else:
                ziel = d
            ziel.update(neu)
            neben = self.pfad.with_name(self.pfad.name + ".neu")
            try:
                neben.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
                os.replace(neben, self.pfad)
            except OSError:
                return False
            return True

    def an(self, a: Addon) -> bool:
        """Ohne Wahl ist jedes an: Aus, was nie jemand sah, ist so gut wie nicht da. Steht es für ein anderes da, gilt ohne eigene Wahl, was der Nutzer dort wollte."""
        wahl, davor = self.eines(a.id).get("an"), self.eines(a.statt) if a.statt else {}
        return (davor.get("an") if wahl is None and not davor.get("kaputt") else wahl) is not False

    def kaputt(self, a: Addon) -> str:
        return str(self.eines(a.id).get("kaputt") or "")

    def werte(self, a: Addon) -> dict[str, int]:
        w = self.eines(a.id).get("werte")
        w = w if isinstance(w, dict) else {}
        return {r.id: w[r.id] if isinstance(w.get(r.id), int) and not isinstance(w.get(r.id), bool) and 0 <= w[r.id] < len(r.werte) else r.standard for r in a.regler}

    def stelle(self, a: Addon, regler: str, wert: int) -> None:
        self.aendere(a.id, werte={**self.werte(a), regler: wert})

    def schalte(self, a: Addon, an: bool) -> None:
        self.aendere(a.id, an=an, kaputt="")

    def wie_oft(self, a: Addon) -> str:
        r = next((r for r in a.regler if r.id in WIE_OFT), None)
        return _glatt(r.werte[self.werte(a)[r.id]]["de"] if r is not None else a.hoechstens)

    def schon_genug(self, a: Addon, ding: str, jetzt: float) -> bool:
        """War es so oft zu sehen, wie es höchstens kommen darf? ding: worum es geht (der Ordner, der Reflex)."""
        oft, e = self.wie_oft(a), self.eines(a.id)
        if JE_DING.search(oft):
            return _kennung(ding) in (e.get("gesehen") or [])
        zuletzt = e.get("zuletzt")
        abstand = 0.0 if oft.startswith("jedes mal") else HAEUFIG.get(oft, _TAG)  # was er nicht versteht, kommt lieber seltener
        return isinstance(zuletzt, (int, float)) and 0 <= jetzt - zuletzt < abstand

    def gezeigt(self, a: Addon, ding: str, jetzt: float) -> None:
        gesehen = [x for x in self.eines(a.id).get("gesehen") or [] if isinstance(x, str) and x != _kennung(ding)]
        self.aendere(a.id, zuletzt=jetzt, gesehen=[*gesehen, _kennung(ding)][-self.GESEHEN_MAX:])


def geuebt(daten: dict) -> bool:
    """Steht hinter diesem Reflex wenigstens ein Versuch, der etwas zählte? Wer nur mitliest, hat nichts geübt."""
    return any(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in daten.get("versuche") or ())


def gemessen(daten: dict) -> bool:
    """Liefen dabei auch alle Handgriffe? Bleibt das Üben an einem stehen, der jedes Mal sein Ja braucht, ist der Reflex brauchbar, aber was danach kommt, lief nie. Ohne stand und von zählt der Kern selbst nach (Reflexe.geschafft)."""
    stand, von = daten.get("stand"), daten.get("von")
    return geuebt(daten) and (stand is None or von is None or stand >= von)


def _kennung(ding: str) -> str:
    return hashlib.sha256(str(ding).lower().encode("utf-8", "replace")).hexdigest()[:12]


def fuer_seite(stand: Stand, wurzel: Path = WURZEL, wer: str = "morph") -> list[dict]:
    """Der Bereich in den Einstellungen (web/app/addons.js, angebunden in addons_an.js). Beide Sprachen gehen mit, die Seite wählt. wer: welche Figur er ist."""
    aus = []
    for a in passend(alle(wurzel)[0], wer):
        w, grund = stand.werte(a), a.grund
        aus.append({"id": a.id, "name": a.name, "satz": a.satz, "art": a.art, "an": bool(grund) and stand.an(a), "kaputt": bool(stand.kaputt(a)), "geht": bool(grund),
                    "anlass": a.worte.get("anlass") or dict(zip(("de", "en"), next((t for k, t in ANLAESSE.values() if k == grund), ("", "")))),
                    "hoechstens": "" if any(r.id in WIE_OFT for r in a.regler) else a.worte.get("hoechstens") or a.hoechstens,  # steht es als Regler da, widerspräche es ihm nur
                    "bild": f"../../addons/{a.id}/vorschau.png" if (a.ordner / "vorschau.png").is_file() else "",
                    "regler": [{"id": r.id, "name": r.name, "werte": list(r.werte), "wert": w[r.id], "standard": r.standard} for r in a.regler]})
    return aus


# -- Ein laufendes Add-on ----------------------------------------------------------------------------------------------------------------------------
class Lauf:
    """Ein Prozess mit genau einem Add-on. Alles, was warten könnte (starten, schreiben, beenden), geschieht in eigenen Fäden: pruefe kommt aus der Schleife mit dem Notstopp.
    zustand: startet, laeuft, fertig, kaputt, zu."""

    def __init__(self, a: Addon, erste: list[dict], befehl: list[str] | None = None, probe: bool = False, uhr=time.monotonic, bei_pid=lambda pid: None):
        self.a, self.probe, self.uhr, self.bei_pid = a, probe, uhr, bei_pid
        self.zustand, self.grund, self.nummern = "startet", "", set()
        self.prozess: subprocess.Popen | None = None
        self.seit, self.bereit_um, self.ende_um = uhr(), None, None  # ende_um: dann ist es um (Fokus: dreissig Minuten)
        self.schluss_um, self.minuten = None, 0.0  # schluss_um: Die Zeit ist um, spätestens dann ist es weg
        self.warm_bis: float | None = None  # steht nur bereit und zeigt noch nichts (Addons.waerme)
        self.gemeldet = self.ausklang = self.deckt = False  # die App weiss, dass es zu sehen ist; es ist schon gebeten, zu Ende zu kommen; es steht an der Stelle der Figur
        self.unten = False  # ein Moment, der jetzt doch unter der Bühne liegt: Dort steht eine Karte
        self.sonst = None  # was stattdessen geschieht, wenn es kaputtgeht, bevor man es sah
        self.war: _Wartend | None = None  # woraus es wurde: Unterbricht ihn gleich am Anfang etwas, kommt es danach nochmals
        self._befehl = befehl or [sys.executable, "-m", "dirigent.addons"]
        self._post: queue.Queue = queue.Queue(maxsize=400)
        self._vorher: list[dict] = []  # was kam, bevor es bereit war
        self._still, self._blick, self._da = 0.0, uhr(), False  # so lange schweigt es schon; _da: Der Wirt steht, es fehlt nur noch das Add-on
        self._halt_um: float | None = None
        self._sperre = threading.Lock()
        self._post.put_nowait({"art": "start", "html": str(a.ordner / "index.html"), "ueber": a.art == "moment", "probe": probe})
        for n in erste:
            self._post.put_nowait(n)
        threading.Thread(target=self._starte, daemon=True, name=f"addon-{a.id}").start()

    @property
    def laeuft(self) -> bool:
        return self.zustand in ("startet", "laeuft")

    def _starte(self) -> None:
        umgebung = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSW|LEITUNG", k, re.I)}  # es braucht nichts davon, also bekommt es nichts davon
        try:
            with self._sperre:
                if not self.laeuft:  # "Stopp", bevor er überhaupt startete
                    return
                self.prozess = p = subprocess.Popen(self._befehl, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=umgebung,
                                                    creationflags=0x08000000 if sys.platform == "win32" else 0)
        except OSError as e:
            self._kaputt(f"startet nicht: {e}", "zu")
            return
        self.nummern.add(p.pid)
        self.bei_pid(p.pid)
        threading.Thread(target=self._schreibe, args=(p,), daemon=True).start()
        for zeile in p.stdout:
            try:
                self._nimm(zeile)
            except Exception:  # noqa: BLE001  eine kaputte Zeile hält das Lesen nicht an
                pass
        if self.laeuft:
            self._kaputt(f"Prozess endete, Code {p.poll()}")
        for leitung in (p.stdin, p.stdout):
            try:
                leitung.close()
            except (OSError, ValueError):
                pass

    def _schreibe(self, p) -> None:
        while (n := self._post.get()) is not None:
            try:
                p.stdin.write(json.dumps(n, ensure_ascii=False) + "\n")
                p.stdin.flush()
            except (OSError, ValueError):
                return

    def sende(self, art: str, **felder) -> None:
        n = {"art": art, **felder}
        with self._sperre:
            if self.bereit_um is None and art != "halt":  # sonst käme "los", bevor es zuhört
                self._vorher = [v for v in self._vorher if v["art"] != art or art == "neu"] + [n]
                return
        try:
            self._post.put_nowait(n)
        except queue.Full:  # es liest nicht mehr: Das fällt gleich als Stille auf
            pass

    def _nimm(self, zeile: str) -> None:
        """Eine Zeile des Prozesses. Mehr als diese Wörter kann ein Add-on nicht sagen, und nur "fehler" bringt einen Text mit: fürs Protokoll, gekürzt."""
        try:
            d = json.loads(zeile)
        except ValueError:
            return
        art = d.get("art") if isinstance(d, dict) else None
        if art == "pid" and isinstance(d.get("pid"), int) and not self._da and len(self.nummern) < 2:  # unter Windows ist prozess.pid nur ein Starter (Buehne.pid). Nur als Erstes: Danach redet das Add-on
            self.nummern.add(d["pid"])
            self.bei_pid(d["pid"])
            return
        if art not in ("wirt", "bereit", "lebt", "fertig", "fehler"):
            return
        self._still, self._da = 0.0, True
        if art == "bereit" and self.bereit_um is None:
            with self._sperre:
                self.bereit_um, vorher, self._vorher = self.uhr(), self._vorher, []
            if self.zustand == "startet":
                self.zustand = "laeuft"
            for n in sorted(vorher, key=lambda n: ("lage", "regler", "los", "probe", "neu").index(n["art"]) if n["art"] in ("lage", "regler", "los", "probe", "neu") else 9):
                self.sende(**n)
        elif art == "fertig" and self.laeuft:
            self.zustand = "fertig"
        elif art == "fehler" and self.laeuft:
            self._kaputt("Fehler, der Text könnte Dateinamen enthalten" if self.a.grund in VERSCHWIEGEN else "Fehler: " + "".join(z for z in str(d.get("text") or "") if z.isprintable())[:160])

    def _kaputt(self, grund: str, zustand: str = "kaputt") -> None:
        if self.laeuft:
            self.zustand, self.grund = zustand, grund

    def pruefe(self) -> None:
        """Lebt es noch? Gezählt wird nur, was diese Schleife selbst erlebt: Schlief der PC, hat das Add-on nicht geschwiegen."""
        jetzt = self.uhr()
        self._still, self._blick = self._still + min(max(jetzt - self._blick, 0.0), 0.5), jetzt
        if not self.laeuft:
            return
        if self.bereit_um is None and not self._da:
            if self._still > LADEN_S:
                self._kaputt("Der Prozess steht nicht", "zu")  # ein überlasteter PC, nicht das Add-on: Es bleibt eingeschaltet
        elif self._still > (STILL_S if self.bereit_um is not None else BEREIT_S):
            self._kaputt("keine Antwort")

    def halt(self) -> None:
        """"Stopp": In 200 ms ist nichts mehr zu sehen, gleich danach ist der Prozess weg, auch wenn es nicht mehr antwortet. Wartet nie."""
        with self._sperre:
            if self._halt_um is not None:
                return
            self._halt_um = self.uhr()
            if self.laeuft:
                self.zustand = "zu"
        self.sende("halt")
        threading.Thread(target=self._weg, daemon=True).start()

    def _weg(self) -> None:
        p = self.prozess
        if p is None:
            return
        try:
            p.wait(WEG_S)
        except subprocess.TimeoutExpired:
            beende(p, self.nummern)
        finally:
            self._post.put(None)


def beende(p, nummern=()) -> None:
    """Hart, für einen Prozess, der nicht mehr hört. Zuerst der wirkliche, solange sein Starter noch wartet und die Nummer sicher ihm gehört (wie Buehne.neu)."""
    for tue in (*(lambda n=n: p.poll() is None and os.kill(n, 9 if sys.platform != "win32" else 15) for n in nummern if n != p.pid), p.kill):
        try:
            tue()
        except OSError:
            pass


# -- Im Hauptprogramm --------------------------------------------------------------------------------------------------------------------------------
@dataclass
class _Wartend:
    a: Addon
    daten: dict
    ding: str
    bis: float
    neu: dict = field(default_factory=dict)
    sonst: object = None  # () -> None: geschieht stattdessen, wenn es nicht dazu kommt
    gemeldet: bool = False  # warum es wartet, steht schon im Protokoll

    @property
    def bleibt(self) -> bool:
        """Dieser Augenblick gehört dem Nutzer: Er kommt, sobald es passt."""
        return self.a.grund == "reflex" and self.daten.get("was") in ("gelernt", "repariert")


class Addons:
    """Eine je Hauptprogramm. d: Dirigent. Gerufen wird aus mehreren Fäden, geordnet durch eine Sperre; was dauert, geschieht nie darin."""

    def __init__(self, d, pfad: Path, wurzel: Path = WURZEL, befehl: list[str] | None = None, uhr=time.monotonic, wanduhr=time.time):
        self.d, self.wurzel, self.uhr, self.wanduhr, self._befehl = d, wurzel, uhr, wanduhr, befehl
        self.stand = Stand(pfad)
        self.laeufe: dict[str, Lauf] = {}
        self._wartet: list[_Wartend] = []
        self._sperre = threading.RLock()
        self._liste, self._liste_um = [], -1e9
        self._figur: tuple[float, float, float] | None = None  # Mitte und Halbmesser in echten Pixeln, solange etwas läuft (Bühne "wo")
        self._tasten, self._tippte, self._fenster, self._fenster_um, self._gezeigt_modus = None, -1e9, None, -1e9, False
        self._blick = -1e9  # wann er zuletzt nachsah, ob es für einen wartenden Moment passt
        self._still_seit: float | None = None  # seit wann er mithört, ob am PC etwas klingt
        self.angehalten = ("", 0.0, -1e9)  # was "Stopp" zuletzt beendete, wie viele Minuten blieben, wann: damit "mach weiter" geht
        self.versuche: list[tuple[str, bool]] = []  # die Wege dieses Auftrags (weg)
        self.warm: Lauf | None = None  # steht bereit und zeigt noch nichts (waerme)
        self._proben: dict[str, int] = {}  # so oft wurde es schon angesehen: Die Reflexe zeigen jedes Mal den nächsten ihrer vier Momente
        self.blick = Blick(self)  # für dateien.py
        for name, grund in alle(wurzel)[1].items():
            d.protokoll.schreibe("addon_ordner", ordner=name[:40], grund=grund)

    # -- welche es gibt -----------------------------------------------------------------------------------------------------------------------------
    def liste(self) -> list[Addon]:
        """Frisch von der Platte, höchstens alle zwei Sekunden: Ein neuer Ordner ist gleich da. Nur, was zu seiner Figur passt."""
        from .konfig import skin
        if self.uhr() - self._liste_um > 2.0:
            self._liste, self._liste_um = alle(self.wurzel)[0], self.uhr()
        return passend(self._liste, skin(self.d.k)["wer"])

    def finde(self, name: str) -> Addon | None:
        n = _glatt(name)
        return next((a for a in self.liste() if n in (a.id, _glatt(a.name["de"]), _glatt(a.name["en"]))), None)

    def an(self, a: Addon) -> bool:
        return bool(a.grund) and self.stand.an(a)

    # -- Anzeigen -----------------------------------------------------------------------------------------------------------------------------------
    def _zeige(self, a: Addon, daten: dict, probe: bool = False, minuten: float = 0.0, auf: list | None = None) -> Lauf:
        """auf: genau dieser Bildschirm (links, oben, Breite, Höhe), sonst der mit der Figur."""
        with self._sperre:
            alt = self.laeufe.get(a.id)
            if minuten and not probe and alt is not None and alt.laeuft and not alt.probe and alt.schluss_um is None and alt.schirme == self._schirme(a, probe, daten):
                alt.minuten, alt.ende_um = minuten, self.uhr() + minuten * 60  # "Mach noch eine halbe Stunde": dieselbe Dunkelheit, eine neue Uhr. Sonst würde es dazwischen eine Sekunde lang hell
                alt.sende("neu", daten=daten)
                self.d.protokoll.schreibe("addon", id=a.id, probe=False, weiter=True)
                return alt
            if (alt := self.laeufe.pop(a.id, None)) is not None:
                alt.halt()
            schirme, warm, self.warm = [list(auf)] if auf else self._schirme(a, probe, daten), self.warm, None
            if warm is not None and not probe and warm.a == a and warm.laeuft and warm.schirme == schirme:
                lauf, warm.warm_bis = warm, None
                if lauf.bereit_um is not None:  # gezählt wird, seit man es sieht
                    lauf.bereit_um = self.uhr()
            else:
                if warm is not None:
                    warm.halt()
                lauf = self._baue(a, schirme, probe)
            lauf.minuten = minuten
            if minuten:
                lauf.ende_um = self.uhr() + minuten * 60
            self.laeufe[a.id] = lauf
        # Ab jetzt sagt die Bühne, wo die Figur ist. Bei einem Moment rückt sein Satz etwas weg von ihm, und steht daneben eine Karte, weicht er auf die andere Seite aus. Läuft eine Uhr, macht er sich nach ein paar Sekunden klein; wer ihn ohnehin ersetzt (DECKT), braucht das nicht
        self.d.buehne.sende({"art": "wo", "an": True, "platz": a.art == "moment", **({"neben": NEBEN[a.grund]} if a.grund in NEBEN and not a.fuer else {}), **({"klein": True} if minuten and a.id not in DECKT else {})})
        lauf.sende("lage", **self._lage())
        lauf.sende("regler", werte=self.stand.werte(a))
        lauf.sende("probe") if probe else lauf.sende("los", daten=daten)
        self.d.protokoll.schreibe("addon", id=a.id, probe=probe)
        return lauf

    def _baue(self, a: Addon, schirme: list, probe: bool = False) -> Lauf:
        lauf = Lauf(a, [{"art": "schirme", "liste": schirme, "buehne": sorted(getattr(self.d.buehne, "pid", ()))}], self._befehl, probe, self.uhr, self._eigener)
        lauf.schirme = schirme
        return lauf

    def waerme(self, grund: str) -> None:
        """Gleich kommt wohl ein Moment (er übt gerade): Der Prozess steht dann schon, sonst käme er ein, zwei Sekunden zu spät. Zu sehen ist nichts. Kommt keiner, geht er nach WARM_S von selbst.
        Wartet nie und wirft nie."""
        try:
            with self._sperre:
                if (w := self.warm) is not None and w.laeuft and w.a.grund == grund:
                    w.warm_bis = self.uhr() + WARM_S
                elif w is None and (a := self._dafuer(grund)) is not None and a.id not in self.laeufe:
                    self.warm = self._baue(a, self._schirme(a, False, {}))
                    self.warm.warm_bis = self.uhr() + WARM_S
                    if not self.laeufe:  # damit er beim ersten Bild schon weiss, wo die Figur ist
                        self.d.buehne.sende({"art": "wo", "an": True, "platz": False})
        except Exception as e:  # noqa: BLE001
            self.d.protokoll.schreibe("fehler_addon", wo="waerme", grund=repr(e)[:200])

    def kuehle(self) -> None:
        """Doch nichts: weg damit."""
        with self._sperre:
            if (w := self.warm) is not None:
                self.warm = None
                w.halt()
                if not self.laeufe:
                    self.d.buehne.sende({"art": "wo", "an": False, "platz": False})

    def _dafuer(self, grund: str) -> Addon | None:
        """Ein eingeschaltetes für diesen Anlass."""
        return next((a for a in self.liste() if a.grund == grund and self.an(a)), None)

    @staticmethod
    def _eigener(pid: int) -> None:
        """Sein Fenster ist keines, das Claude sieht oder ordnet."""
        from . import uia
        uia.EIGENE_PIDS.add(pid)

    @property
    def pids(self) -> set[int]:
        return {n for lauf in (*self.laeufe.values(), self.warm) if lauf is not None for n in tuple(lauf.nummern)}

    def _schirme(self, a: Addon, probe: bool, daten: dict) -> list[list[int]]:
        """Auf welchen Bildschirmen es liegt, in echten Pixeln (links, oben, Breite, Höhe): dort, wo die Figur ist. Mit "schirme" unter "braucht" auf allen, der mit dem Fenster zuerst."""
        hier = getattr(self.d.buehne, "schirm", None) or {}
        hier = [int(hier[k]) for k in ("links", "oben", "breite", "hoehe")] if all(isinstance(hier.get(k), (int, float)) for k in ("links", "oben", "breite", "hoehe")) else None
        if "schirme" not in a.braucht or probe:
            return [hier or self._alle_schirme()[0]]
        schirme, f = self._alle_schirme(), daten.get("fenster")
        mitte = (f["x"] + f["w"] / 2, f["y"] + f["h"] / 2) if f else (hier[0] + 1, hier[1] + 1) if hier else None
        return sorted(schirme, key=lambda s: not (mitte and s[0] <= mitte[0] < s[0] + s[2] and s[1] <= mitte[1] < s[1] + s[3]))

    def _alle_schirme(self) -> list[list[int]]:
        try:
            return [[l, o, r - l, u - o] for l, o, r, u in (m["bereich"] for m in self.d.haende.monitore())] or [[0, 0, 1920, 1080]]
        except Exception:  # noqa: BLE001
            return [[0, 0, 1920, 1080]]

    def _lage(self) -> dict:
        from .konfig import aussehen, skin
        (x, y, r), s = self._figur or (0.0, 0.0, 0.0), skin(self.d.k)
        return {"figur": {"x": x, "y": y, "r": r, **({"umriss": UMRISS_AURORA, **({"look": s["look"]} if s["look"] != "auto" else {})} if s["wer"] == "aurora" else {})}, "sprache": sprache(), "hell": aussehen(self.d.k) == "hell", "ton": self._ton()}

    def _ton(self) -> bool:
        """Darf es klingen? Nicht, wenn die Stimme aus ist, im Videomodus ohne Ton, und nicht, während der Nutzer redet."""
        mund = getattr(self.d, "mund", None)
        return bool(getattr(mund, "zeigt_mit", False)) and not self.d.redet_er()

    def wo(self, x: float, y: float, r: float) -> None:
        """Von der Bühne, solange etwas läuft: Dort ist die Mitte der Figur, in echten Pixeln, und r ist die halbe Kante ihres Kastens (VERTRAG_Addons.md)."""
        if self._figur != (x, y, r):
            self._figur = (x, y, r)
            for lauf in list(self.laeufe.values()):
                lauf.sende("lage", **self._lage())

    # -- Auf Zuruf ----------------------------------------------------------------------------------------------------------------------------------
    def los(self, a: Addon, minuten: float | None = None, daten: dict | None = None) -> str:
        """Ein Satz für Claude: was jetzt läuft."""
        daten, min_ = dict(daten or {}), 0.0
        if "fenster" in a.braucht:
            daten["fenster"] = self._vorn()
            self._fenster, self._fenster_um = daten["fenster"], self.uhr()
        if "ende" in a.braucht:
            regler = next((r for r in a.regler if r.id == "dauer"), None)
            vorgabe = zahl_darin(regler.werte[self.stand.werte(a)["dauer"]]["de"]) if regler is not None else None
            min_ = min(max(float(minuten if minuten else vorgabe or MINUTEN), 0.5), MINUTEN_MAX)
            daten |= {"ende_s": round(min_ * 60), "ganz_s": round(min_ * 60)}
        self._zeige(a, daten, minuten=min_)
        return f"OK, {a.name['de']} läuft" + (f" {min_:g} Minuten lang; das Programm sagt selbst, wenn es um ist." if min_ else ".")

    def ansehen(self, a: Addon, auf: list | None = None) -> str:
        """"Ansehen": einmal mit seinen eigenen erfundenen Daten. "" oder warum gerade nicht."""
        if getattr(self.d.freigabe, "offen", False):
            return T("addon.gerade_nicht")
        lauf, n = self._zeige(a, {}, probe=True, auf=auf), self._proben.get(a.id, 0)
        self._proben[a.id] = n + 1
        if a.grund == "reflex" and not a.fuer and n % 4:
            lauf.sende("probe", mal=n % 4)
        return ""

    def _vorn(self) -> dict | None:
        """Der Rahmen des vordersten Fensters, nicht mehr als das. None auf dem Desktop und im Startmenü."""
        try:
            f = (getattr(self.d.haende, "vorderstes", None) or self.d.haende.arbeitsfenster)()
        except Exception:  # noqa: BLE001
            return None
        return {"x": f[1], "y": f[2], "w": f[3] - f[1], "h": f[4] - f[2]} if f else None

    # -- Momente ------------------------------------------------------------------------------------------------------------------------------------
    def anlass(self, grund: str, daten: dict | None = None, ding: str = "", wartet_s: float = WARTET_S, sonst=None) -> bool:
        """Etwas ist geschehen. Gibt es ein eingeschaltetes Add-on dafür und war es noch nicht zu oft da, kommt es, sobald es passt (pruefe), sonst gar nicht. ding: worum es geht, für "einmal je ...".
        sonst: geschieht stattdessen, wenn es bis dann nie passt oder kaputtgeht. Von überall zu rufen, wartet nie und wirft nie: Ein Anlass darf nie stören, woran er hängt."""
        try:
            with self._sperre:
                dafuer = [a for a in self.liste() if a.grund == grund and self.an(a) and not self.stand.schon_genug(a, ding, self.wanduhr())]
                if not dafuer:
                    return False
                a = min(dafuer, key=lambda a: self.stand.eines(a.id).get("zuletzt") or 0)  # mehrere zum selben Anlass wechseln sich ab
                if not self.laeufe and not self._wartet:  # bis eben sah niemand auf die Tasten
                    self._stoert()
                    self._tippte = self.uhr() - TIPPT_S + (0.0 if grund in SOFORT else SCHAUT_S)
                warten = [w for w in self._wartet if w.a.grund != grund or grund in MITTEN and w.ding != ding]
                self._wartet = [w for i, w in enumerate(warten) if w.bleibt or i >= len(warten) - 3] + [_Wartend(a, dict(daten or {}), ding, self.uhr() + wartet_s, sonst=sonst)]
                if grund not in MITTEN:
                    self._lausche()
            return True
        except Exception as e:  # noqa: BLE001
            self.d.protokoll.schreibe("fehler_addon", wo="anlass", grund=repr(e)[:200])
            return False

    def reflex(self, daten: dict, ding: str = "", sonst=None) -> bool:
        """Einer der Augenblicke eines Reflexes: lernt (nur bei Aurora), gelernt, angewendet, gebrochen, repariert (VERTRAG_Addons.md). True: Das Add-on zeigt ihn, und niemand sonst zeigt dasselbe.
        Beim Anwenden ist es ein kleines Sternchen, bei Aurora ein Lichtbogen um sie, keine Sekunde lang. Bis dafür ein Prozess stünde, wäre der Reflex schon fertig: Darum zeichnet es die Bühne, genau so, wie das Add-on es täte (web/reflexe.js)."""
        if (a := self._dafuer("reflex")) is None:
            return False
        was, werte = daten.get("was"), self.stand.werte(a)
        if was == "lernt":  # nur Auroras Ring wächst mit, und nur kurz
            return bool(a.fuer) and (a.stufe("lernt", werte) == 0 or self.anlass("reflex", daten, ding, wartet_s=3.0))
        if a.fuer and was in ("gelernt", "repariert") and not gemessen(daten):  # ein geschlossener Ring heisst: Sie kann es ganz. Ist nur ein Stück gemessen, wächst er bis dorthin
            return geuebt(daten) and self.reflex({**daten, "was": "lernt"}, ding)
        if was == "angewendet":
            wie = a.stufe("angewendet", werte)
            if wie == 0:
                self.d.buehne.sende({"art": "sternchen"})
            if wie in (0, 2):
                return True
            return self.anlass("reflex", daten, ding, wartet_s=3.0)
        return self.anlass("reflex", daten, ding, sonst=sonst, **({"wartet_s": GELERNT_WARTET_S} if daten.get("was") in ("gelernt", "repariert") else {}))

    @staticmethod
    def _stattdessen(sonst) -> None:
        try:
            if sonst is not None:
                sonst()
        except Exception:  # noqa: BLE001  nur ein Ersatz
            pass

    def neu(self, grund: str, **daten) -> None:
        """Unterwegs hat sich etwas geändert (gelesene Seiten): an das laufende oder noch wartende."""
        for lauf in list(self.laeufe.values()):
            if lauf.a.grund == grund and not lauf.probe:
                lauf.sende("neu", daten=daten)
        for w in list(self._wartet):
            if w.a.grund == grund:
                w.neu.update(daten)

    # -- Passt es gerade? ---------------------------------------------------------------------------------------------------------------------------
    def _stoert(self, fragt: bool = False) -> str:
        """Was einen Moment sofort beendet: Eine Karte wartet, er redet, er tippt. fragt: Er hat eben selbst etwas gefragt und hört auf die Antwort, das allein stört nicht."""
        d = self.d
        if getattr(d.freigabe, "offen", False):
            return "karte"
        if d.figur.zuletzt == "listening" and not fragt or d.redet_er():
            return "redet"
        try:
            n = d.haende.welt.eingaben().tasten
        except Exception:  # noqa: BLE001
            n = None
        if n is not None and self._tasten is not None and n != self._tasten:
            self._tippte = self.uhr()
        self._tasten = n
        return "tippt" if self.uhr() - self._tippte < TIPPT_S else ""

    def _lausche(self) -> None:
        """Klingt am PC gerade ein Video oder ein Anruf? Hört er nicht ohnehin dauernd mit (ton.Horcher), jetzt kurz: Bis es passt, vergeht ohnehin ein Moment."""
        if self._hoert_mit() is not None or self._still_seit is not None and self.uhr() - self._still_seit < WARTET_S:
            return
        self._still_seit = self.uhr()

        def hoere() -> None:
            try:
                if (kurz := self.d.horcher_bauen()) is None:
                    return
                self._ohr = kurz
                with kurz.waehrend():
                    while self._wartet:
                        time.sleep(0.3)
            except Exception as e:  # noqa: BLE001
                self.d.protokoll.schreibe("fehler_addon", wo="ton", grund=repr(e)[:200])
            finally:
                self._ohr = self._still_seit = None
        threading.Thread(target=hoere, daemon=True, name="addon-ton").start()
    _ohr = None
    _ruhe_bis = 0.0  # eben hiess es "Stopp": So lange kommt auch kein "gelernt"

    def _hoert_mit(self):
        """Der Horcher, der die ganze Zeit läuft. None: Es gibt keinen, oder das Mikrofon ist aus, dann hört auch er nicht hin."""
        h, ohr = getattr(self.d.freigabe, "horcher", None), getattr(self.d, "ohr", None)
        return h if h is not None and getattr(h, "_dauernd", None) is not None and ohr is not None and ohr.zuhoeren.is_set() else None

    def _video(self, auch_ton: bool = True) -> str:
        """Schaut er ein Video, spielt er oder ist er in einem Anruf? Lässt es sich nicht feststellen, heisst es ja: Ein ausgefallener Moment schadet nicht, einer im Film schon."""
        d = self.d
        if getattr(d, "_spiel", False):
            return "spiel"
        f = self._vorn()
        if f and any(f["x"] <= l + 1 and f["y"] <= o + 1 and f["x"] + f["w"] >= l + b - 1 and f["y"] + f["h"] >= o + h - 1 for l, o, b, h in self._alle_schirme()):
            return "vollbild"
        if not auch_ton:
            return ""
        h = self._hoert_mit() or self._ohr
        art = h.seit(h.uhr() - TON_S)[0] if h is not None else "unbekannt"
        return "" if art in ("still", "musik", "titel") else art

    def _passt(self, w: _Wartend) -> str:
        """Leer heisst: jetzt."""
        if w.bleibt and self.uhr() < self._ruhe_bis:
            return "gestoppt"
        if self.laeufe and not (w.a.grund in MITTEN and set(self.laeufe) == {w.a.id} and w.daten.get("was") == "gebrochen"):
            return "anderes"
        if (stoert := self._stoert(w.a.grund in MITTEN)):
            return stoert
        d = self.d
        if w.a.grund == "ordner" and (self._ordner.gefunden if self._ordner is not None else w.neu.get("dateien", 0)) < ORDNER_AB:
            return "klein"
        if w.a.grund not in SOFORT and (d.beschaeftigt() or d.figur.zustand() != "idle"):
            return "arbeitet"
        return self._video(w.a.grund not in MITTEN)

    # -- Die Schleife -------------------------------------------------------------------------------------------------------------------------------
    def pruefe(self) -> None:
        """Aus der Tastenschleife, fünfzigmal je Sekunde. Läuft nichts und wartet nichts, sind das zwei Blicke in den Speicher."""
        if not self.laeufe and not self._wartet and self.warm is None:
            return
        try:
            self._pruefe()
        except Exception as e:  # noqa: BLE001  an derselben Schleife hängt der Notstopp
            self._wartet = []
            self.d.protokoll.schreibe("fehler_addon", wo="pruefe", grund=repr(e)[:200])

    def _pruefe(self) -> None:
        jetzt = self.uhr()
        if (w := self.warm) is not None:
            w.pruefe()
            if not w.laeuft or w.warm_bis is not None and jetzt > w.warm_bis:
                self.kuehle()
        self.blick.pruefe()
        if self._ordner is not None and jetzt - self._ordner_um > 0.2:
            self._ordner_um = jetzt
            self.neu("ordner", **self._gelesen(self._ordner))
        for id_, lauf in list(self.laeufe.items()):
            lauf.pruefe()
            if not lauf.deckt and lauf.laeuft and lauf.bereit_um is not None and lauf.a.id in DECKT:
                lauf.deckt = True
                self._decke(DECKT[lauf.a.id])
            if lauf.a.art == "moment" and not lauf.unten and lauf.laeuft and getattr(self.d.buehne, "karte_offen", False):
                lauf.unten = True
                lauf.sende("unter")
            if lauf.zustand == "kaputt":
                self._raus(id_)
                self._ist_kaputt(lauf)
            elif not lauf.laeuft:
                if lauf.grund:
                    self.d.protokoll.schreibe("addon_aus", id=id_, grund=lauf.grund)
                self._raus(id_)
            elif lauf.ende_um is not None and jetzt >= lauf.ende_um:
                lauf.ende_um, lauf.schluss_um = None, jetzt + AUSKLANG_S
                lauf.sende("neu", daten={"ende_s": 0})  # das Licht geht in Ruhe wieder auf, dann meldet es "fertig"
                if lauf.deckt:  # und die Figur kommt darin wieder hervor
                    self._decke("", 0.4, 0.2)
                self._zeit_um(lauf)
            elif lauf.schluss_um is not None and jetzt >= lauf.schluss_um:
                self._raus(id_)
            elif lauf.bereit_um is not None and (hart := self._laenger_nie(lauf)) and jetzt - lauf.bereit_um > hart:
                self._raus(id_)
            elif lauf.a.grund == "ordner" and not lauf.probe and not lauf.ausklang and lauf.bereit_um is not None and jetzt - lauf.bereit_um > MOMENT_MAX_S - 4:
                lauf.ausklang, self._ordner = True, None  # ein grosser Ordner: Es kommt in Ruhe zu Ende und sagt, wie weit er schon ist, statt mitten darin zu verschwinden
                lauf.sende("neu", daten={"fertig": True})
            elif lauf.probe and not lauf.gemeldet and lauf.bereit_um is not None:
                lauf.gemeldet = True
                self._melde_app()
            elif lauf.a.art == "moment" and not lauf.probe and (grund := self._stoert(lauf.a.grund in MITTEN)):
                self.d.protokoll.schreibe("addon_aus", id=id_, grund=grund)
                self._raus(id_)
                if (w := lauf.war) is not None and w.bleibt and (lauf.bereit_um is None or jetzt - lauf.bereit_um < 1.5):  # kaum war es da: Das hat niemand gesehen
                    lauf.war = None
                    self._wartet.insert(0, w)
            elif lauf.probe and getattr(self.d.freigabe, "offen", False):
                self._raus(id_)
            elif "fenster" in lauf.a.braucht and lauf.a.art == "funktion" and not lauf.probe and jetzt - self._fenster_um > (FENSTER_ZIEHT_S if jetzt - self._bewegt_um < 0.6 else FENSTER_S):
                self._fenster_um = jetzt
                if (f := self._vorn()) is not None and f != self._fenster:  # ein Klick auf den Desktop oder das Startmenü macht nichts dunkel
                    self._fenster, self._bewegt_um = f, jetzt
                    lauf.sende("neu", daten={"fenster": f})
        if self._wartet and jetzt - self._blick < 0.1:
            return
        self._blick = jetzt
        for w in list(self._wartet):  # das erste, das jetzt passt: Was noch wartet, hält die anderen nicht auf
            if not (warum := self._passt(w)):
                self._wartet.remove(w)
                self.stand.gezeigt(w.a, w.ding, self.wanduhr())
                lauf = self._zeige(w.a, w.daten)
                lauf.sonst, lauf.war = w.sonst, w
                if w.neu:
                    lauf.sende("neu", daten=w.neu)
                break
            if jetzt > w.bis:
                self._wartet.remove(w)
                self.d.protokoll.schreibe("addon_ausgefallen", id=w.a.id, grund=warum)
                self._stattdessen(w.sonst)
                break
            if w.bleibt and not w.gemeldet:
                w.gemeldet = True
                self.d.protokoll.schreibe("reflex_zeichen", was=w.daten["was"], fehlt=["gelernt"], grund=f"kommt später: {warum}")

    def _laenger_nie(self, lauf: Lauf) -> float:
        """Nach so vielen Sekunden ist auf jeden Fall Schluss; 0: Es bleibt, bis jemand es beendet."""
        if lauf.probe:
            return 30.0
        if lauf.a.art == "moment":  # dauer_s ist nur ein Richtwert, es sagt selbst, wann es fertig ist
            return MOMENT_MAX_S
        return BLICK_MAX_S if lauf.a.grund == "dateien" else lauf.a.dauer_s and lauf.a.dauer_s + 5.0

    def _decke(self, wie: str, s: float = 0.3, ab: float = 0.0) -> None:
        self.d.buehne.sende({"art": "deckt", "wie": wie, "s": s, "ab": ab})

    def _raus(self, id_: str) -> None:
        with self._sperre:
            if (lauf := self.laeufe.pop(id_, None)) is not None:
                lauf.halt()
                if lauf.deckt and not any(x.deckt for x in self.laeufe.values()):
                    self._decke("", 0.15)
            if not self.laeufe:
                self.d.buehne.sende({"art": "wo", "an": False, "platz": False})
        if lauf is not None and lauf.probe:
            self._melde_app()

    def _ist_kaputt(self, lauf: Lauf) -> None:
        """Es wird ausgeschaltet, und die App sagt es. Laut sagt er es nur, wenn der Nutzer es eben wollte: Ein Moment, der ausfällt, ist keinen Satz wert."""
        self.stand.aendere(lauf.a.id, an=False, kaputt=lauf.grund[:200] or "Fehler")
        self.d.protokoll.schreibe("addon_kaputt", id=lauf.a.id, grund=lauf.grund)
        self._melde_app()
        self._stattdessen(lauf.sonst)
        if lauf.a.art == "funktion" or lauf.probe:
            self.d.blase(T("addon.kaputt", name=lauf.a.heisst()))

    def _zeit_um(self, lauf: Lauf) -> None:
        n = max(1, round(lauf.minuten))
        self.d.protokoll.schreibe("addon_um", id=lauf.a.id, minuten=n)
        satz = T("addon.zeit_um_eine") if n == 1 else T("addon.zeit_um", n=n)
        self.d.blase(satz)
        if not self.d.beschaeftigt() and not getattr(self.d.freigabe, "offen", False):
            self.d.mund.sage(satz)

    def halt(self, grund: str = "stopp") -> bool:
        """"Stopp", Escape, die Stopp-Taste, oder er will es nicht mehr: alles sofort weg, auch was erst wartete. True: Es lief etwas. Nur dass ein Reflex jetzt sitzt, sagt er ihm nach einem "Stopp" noch,
        einen Moment später."""
        noch = [w for w in [*(l.war for l in self.laeufe.values() if l.war is not None and (l.bereit_um is None or self.uhr() - l.bereit_um < 1.5)), *self._wartet] if w.bleibt] if grund == "stopp" else []
        if grund == "stopp":
            self._ruhe_bis = self.uhr() + NACH_STOPP_S
        self._wartet, self._ordner = noch, None
        self.kuehle()
        with self._sperre:
            laeufe = list(self.laeufe.values())
            for lauf in laeufe:
                if lauf.ende_um is not None:
                    self.angehalten = (lauf.a.id, max(0.0, (lauf.ende_um - self.uhr()) / 60), self.uhr())
                self._raus(lauf.a.id)
        if laeufe:
            self.d.protokoll.schreibe("addon_halt", grund=grund, ids=[lauf.a.id for lauf in laeufe])
        return bool(laeufe)

    @property
    def zu_sehen(self) -> bool:
        """Läuft etwas, das man anhalten kann? Dann genügt zweimal Escape."""
        return any(lauf.laeuft for lauf in list(self.laeufe.values()))

    def ende(self) -> None:
        self.halt("ende")

    # -- Einschalten, einstellen --------------------------------------------------------------------------------------------------------------------
    def _melde_app(self) -> None:
        if (app := getattr(self.d, "_fuer_app", None)) is not None:
            app.sende("addons", self.fuer_app())  # die Seite liest den Rest von der Platte

    def fuer_app(self) -> dict:
        """Welches gerade vorgeführt wird und auf welchem Bildschirm: Dort macht das Fenster der App solange Platz."""
        lauf = next((x for x in list(self.laeufe.values()) if x.probe and x.gemeldet), None)
        return {"laeuft": lauf.a.id, "schirm": lauf.schirme[0][:2]} if lauf is not None else {"laeuft": ""}

    def schalte(self, a: Addon, an: bool) -> None:
        self.stand.schalte(a, an)
        if not an and a.id in self.laeufe:
            self._raus(a.id)
        self.d.protokoll.schreibe("addon_schalter", id=a.id, an=an)
        self._melde_app()
        schalte_werkzeug(self)

    def stelle(self, a: Addon, regler: str, wert: int) -> None:
        self.stand.stelle(a, regler, wert)
        self.d.protokoll.schreibe("addon_regler", id=a.id, regler=regler, wert=wert)
        if (lauf := self.laeufe.get(a.id)) is not None:
            lauf.sende("regler", werte=self.stand.werte(a))
        self._melde_app()

    def aus_app(self, n: dict) -> None:
        """Ein Klick in den Einstellungen (appfenster.TU "addon")."""
        a, tat = self.finde(str(n.get("id"))), n.get("tat")
        if a is None:
            return
        if tat in ("an", "aus"):
            self.schalte(a, tat == "an")
        elif tat == "stopp":
            self._raus(a.id)
        elif tat == "ansehen":
            if grund := self.ansehen(a):
                self.d.fuer_app.sende("meldung", {"text": grund, "rot": True})
        elif tat == "regler" and (r := next((r for r in a.regler if r.id == n.get("regler")), None)) is not None and 0 <= int(n.get("wert") or 0) < len(r.werte):
            self.stelle(a, r.id, int(n.get("wert") or 0))

    # -- Für Claude ---------------------------------------------------------------------------------------------------------------------------------
    def tu(self, tu: str, id: str = "", minuten: float | None = None, was: str = "", name: str = "", regler: str = "", wert: str = "") -> str:  # noqa: A002  so heisst es im Werkzeug
        """Das Werkzeug `addon`. ValueError mit einem Satz für Claude, wenn etwas nicht stimmt."""
        if tu == "liste":
            return self._uebersicht()
        a = self.finde(id)
        if tu == "halt" and (a is None or a.id not in self.laeufe):
            return "OK, es ist aus." if self.halt("nutzer") else "Es lief gerade keines."
        if a is None:
            raise ValueError(f"So eines gibt es nicht: '{id[:40]}'. Es gibt: " + ", ".join(x.id for x in self.liste()))
        if tu == "halt":
            self._raus(a.id)
            return f"OK, {a.name['de']} ist aus."
        if tu in ("an", "aus"):
            self.schalte(a, tu == "an")
            return f"OK, {a.name['de']} ist {'eingeschaltet' if tu == 'an' else 'ausgeschaltet, auch für später'}."
        if tu == "stellen":
            return self._stelle_fuer_claude(a, regler, wert)
        if tu == "ansehen":
            return self.ansehen(a) or f"OK, {a.name['de']} ist jetzt zu sehen, mit erfundenen Daten."
        if not a.grund:
            raise ValueError(f"{a.name['de']} hat hier noch keinen Anlass. Vorführen geht mit ansehen.")
        if a.grund != "zuruf":
            raise ValueError(f"{a.name['de']} kommt von selbst: {next(t[0] for k, t in ANLAESSE.values() if k == a.grund)}. Zum Vorführen ansehen.")
        if not self.an(a):  # er will es jetzt: Dann ist es auch wieder an
            self.schalte(a, True)
        if "arbeitsplatz" in a.braucht:
            return self.platz.tu(a, was, name)
        return self.los(a, minuten)

    @property
    def platz(self):
        if (p := getattr(self, "_platz", None)) is None:
            from .arbeitsplatz import Arbeitsplatz
            p = self._platz = Arbeitsplatz(self, self.stand.pfad.with_name("arbeitsplatz.json"))
        return p

    def _stelle_fuer_claude(self, a: Addon, regler: str, wert: str) -> str:
        n = _glatt(regler)
        r = next((r for r in a.regler if n in (r.id, _glatt(r.name["de"]), _glatt(r.name["en"]))), a.regler[0] if len(a.regler) == 1 and not n else None)
        alle_ = "; ".join(f"{r.id} ({r.name['de']}): {', '.join(w['de'] for w in r.werte)}" for r in a.regler) or "keine"
        if r is None:
            raise ValueError(f"So einen Regler hat {a.name['de']} nicht. Es gibt: {alle_}")
        jetzt, w = self.stand.werte(a)[r.id], _glatt(wert)
        nr = {"mehr": min(jetzt + 1, len(r.werte) - 1), "weniger": max(jetzt - 1, 0)}.get(w, next((i for i, x in enumerate(r.werte) if w in (_glatt(x["de"]), _glatt(x["en"]))), None))
        if nr is None and (z := zahl_darin(wert)) is not None:  # "25 Minuten": die nächste Stufe
            zahlen = [(abs(zahl_darin(x["de"]) - z), i) for i, x in enumerate(r.werte) if zahl_darin(x["de"]) is not None]
            nr = min(zahlen)[1] if zahlen else None
        if nr is None:
            raise ValueError(f"Diesen Wert gibt es nicht. Es gibt: {alle_}, dazu mehr und weniger.")
        self.stelle(a, r.id, nr)
        return f"OK, {a.name['de']}: {r.name['de']} ist jetzt «{r.werte[nr]['de']}» (vorher «{r.werte[jetzt]['de']}»)."

    def _rest(self, lauf: Lauf) -> str:
        return f"läuft noch {max(1, round((lauf.ende_um - self.uhr()) / 60))} Minuten" if lauf.ende_um else "läuft"

    def fokus(self) -> bool:
        """Will er sich gerade konzentrieren? Dann redet Morph von selbst wenig (mund.wenig). Ist die Zeit um, sagt er das wieder laut."""
        lauf = self.laeufe.get("fokus")
        return lauf is not None and lauf.laeuft and not lauf.probe and lauf.schluss_um is None

    def gerade(self) -> list[str]:
        """Für Claude, mit jedem Auftrag: was der Nutzer sich eingeschaltet hat und noch läuft. Auf Claudes Bildern ist kein Add-on zu sehen."""
        return [f"{lauf.a.name['de']} {self._rest(lauf)} ({lauf.a.satz['de'].rstrip('.')}; in Ihrem Bild sehen Sie das nie)" for lauf in list(self.laeufe.values()) if lauf.laeuft and lauf.a.art == "funktion" and not lauf.probe]

    def _uebersicht(self) -> str:
        zeilen = []
        for a in self.liste():
            w, lauf = self.stand.werte(a), self.laeufe.get(a.id)
            wie = "kaputt, darum aus" if self.stand.kaputt(a) else "an" if self.an(a) else "aus" if a.grund else "noch ohne Anlass"
            rest = f", {self._rest(lauf)}" if lauf is not None else ""
            zeilen.append(f"- {a.id} («{a.name['de']}», {wie}{rest}): {a.satz['de']} " + " ".join(f"{r.id}: {'/'.join(('*' if i == w[r.id] else '') + x['de'] for i, x in enumerate(r.werte))}." for r in a.regler))
        id_, blieb, wann = self.angehalten
        if id_ and blieb > 0.5 and self.uhr() - wann < 1800:
            zeilen.append(f"Zuletzt angehalten: {id_}, es blieben {round(blieb)} Minuten.")
        return "\n".join(zeilen) or "Es gibt keine."

    # -- Woran er Anlässe erkennt -------------------------------------------------------------------------------------------------------------------
    def ordner(self, o) -> None:
        """Er liest einen Ordner (ordner.Ordner), oder ist eben damit fertig. Wie weit er ist, sieht pruefe nach, solange es jemand zeigt."""
        self._ordner = None if o.fertig else o
        if o.fertig:
            self.neu("ordner", **self._gelesen(o), fertig=True)
        elif o.an_ist:
            self.anlass("ordner", {"name": o.name, "fenster": self._sein_fenster(o.name), **self._gelesen(o)}, str(o.pfad))

    def _sein_fenster(self, name: str) -> dict | None:
        """Ist dieser Ordner gerade im Explorer offen? Nur dann lösen sich die Zeilen aus einem Fenster."""
        try:
            f = next((f for f in self.d.haende.fenster() if f.prozess.lower() == "explorer.exe" and not f.klein and name and name.lower() in f.titel.lower()), None)
            return {"x": f.links, "y": f.oben, "w": f.rechts - f.links, "h": f.unten - f.oben} if f is not None else None
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _gelesen(o) -> dict:
        return {"dateien": max(o.gefunden, len(o.dateien)), "gelesen": len(o.dateien) + len(o.nicht), "seiten": len(o.seiten)}
    _ordner, _ordner_um, _bewegt_um = None, 0.0, -1e9

    def nach_dem_start(self) -> None:
        """Läuft er zum ersten Mal in einer neuen Fassung?"""
        from . import __version__
        davor = self.stand._roh().get("fassung")
        if davor != __version__:
            self.stand.aendere(fassung=__version__)
            if isinstance(davor, str):
                self.anlass("fassung", {"von": davor, "nach": __version__}, __version__)

    def neuer_auftrag(self) -> None:
        self.versuche = []

    def weg(self, werkzeug_: str, daten, ging: bool) -> None:
        """Ein Handgriff von Claude, der scheiterte oder ging (werkzeuge._weg_gemerkt). Er heisst, wie man das Ding am Bildschirm sieht; getippter Text wird nie zum Namen."""
        from .taten import einzeilig
        d = daten if isinstance(daten, dict) else {}
        if werkzeug_ == "folge" and isinstance(d.get("schritte"), list):
            d = next((s for s in d["schritte"] if isinstance(s, dict) and isinstance(s.get("was"), str) and s.get("tu") not in ("tippe", "taste", "befehl")), {})
        name = str(d.get({"oeffne": "name", "webseite": "url", "fenster": "titel", "klick_element": "name", "klick": "was", "folge": "was", "key": "text"}.get(werkzeug_, ""), "") or "")
        name = einzeilig(re.sub(r"^https?://(?:www\.)?([^/]+).*$", r"\1", name), 40, klammern=False)
        if name and len(self.versuche) < 200 and (not self.versuche or self.versuche[-1] != (name, ging)):
            self.versuche.append((name, ging))

    def auftrag_ende(self, e, gemeint: str) -> None:
        """Nach jedem Auftrag: War es einer dieser seltenen? e: hirn.Ergebnis. gemeint: worum es ging, auch bei "nochmal"."""
        from .dauer import gibt_auf
        self.blick.zu_ende()
        lange, geschafft = e.sekunden >= LANG_S or e.runden >= LANG_RUNDEN, e.art == "fertig" and not gibt_auf(e.text)
        if e.art == "gestoppt":
            return
        kern = _kernwoerter(gemeint)
        if geschafft and (riss := self._riss(kern)) is not None:
            self.stand.aendere(risse=[r for r in self._risse() if r["nr"] != riss["nr"]])
            self.anlass("naht", {"was": "heilt", "kennung": riss["nr"]}, str(riss["nr"]))
            return
        if lange and len(kern) >= 2 and (e.art == "grenze" or e.art == "fertig" and gibt_auf(e.text) and not e.text.rstrip(" \"»”)").endswith("?")):
            nr = int(hashlib.sha256(" ".join(sorted(kern)).encode()).hexdigest()[:6], 16)
            self.stand.aendere(risse=[*(r for r in self._risse() if r["nr"] != nr), {"nr": nr, "worte": sorted(kern)[:40], "wann": round(self.wanduhr())}][-20:])
            self.anlass("naht", {"was": "riss", "kennung": nr}, str(nr))
            return
        wege = self._wege()
        if geschafft and len(wege) >= 3:
            self.anlass("loesung", {"wege": wege, "fenster": self._vorn()}, gemeint)
        elif geschafft and e.sekunden >= SEHR_LANG_S:
            self.anlass("lang", {"minuten": round(e.sekunden / 60)}, gemeint)

    def _wege(self) -> list[dict]:
        """Die verschiedenen Wege, die scheiterten, und der, der zuletzt ging. Leer, wenn nicht wenigstens zwei scheiterten und danach etwas gelang."""
        letzter = max((i for i, (_, ging) in enumerate(self.versuche) if not ging), default=-1)
        danach = [n for n, ging in self.versuche[letzter + 1:] if ging]
        nicht = list(dict.fromkeys(n for n, ging in self.versuche if not ging and n not in danach))
        return [*({"name": n, "ging": False} for n in nicht[-5:]), {"name": danach[0], "ging": True}] if len(nicht) >= 2 and danach else []

    def _risse(self) -> list[dict]:
        r = self.stand._roh().get("risse")
        return [x for x in r if isinstance(x, dict) and isinstance(x.get("nr"), int) and isinstance(x.get("worte"), list)] if isinstance(r, list) else []

    def _riss(self, kern: set[str]) -> dict | None:
        """Woran er schon einmal scheiterte und was jetzt dasselbe ist: Zwei Drittel der Wörter sind gleich."""
        def gleich(r: dict) -> float:
            alt = set(map(str, r["worte"]))
            return len(kern & alt) / max(1, len(kern | alt))
        r = max(self._risse(), key=gleich, default=None)
        return r if r is not None and gleich(r) >= 0.6 else None


class Blick:
    """Der Ordnerblick, für dateien.py: Er sieht oder ordnet Dateien für den Nutzer, und der Ordner geht nicht im Explorer auf (Vollbild, Video). Dann zeigt er kurz, was er vor sich hat, was er meint und
    wohin es geht. Die Namen gehen nur an diese eine abgeschottete Seite, nie ins Protokoll. Jeder Aufruf kehrt sofort zurück; was schnell hintereinander kommt, geht gebündelt hinaus (pruefe)."""

    def __init__(self, addons: Addons):
        self.a, self._sperre = addons, threading.Lock()
        self.lauf: Lauf | None = None
        self.nummern: dict[str, int] = {}
        self.wo, self._neu, self._um = "", {}, -1e9
        self._traf = False

    def passt(self, wo: str) -> bool:
        return self.lauf is not None and self.lauf.laeuft and self.lauf is self.a.laeufe.get(self.lauf.a.id) and self.wo == wo

    def zeige(self, wo: str, ordner: str, namen: list[tuple[str, str]], zuerst=()) -> bool:
        """namen: (Name, "ordner" oder "datei"), in der Reihenfolge, in der sie dastehen. zuerst: davon sollen möglichst viele unter den sechzig sein, deren Namen mitgehen."""
        h = self.a
        if (a := h._dafuer("dateien")) is None or not namen or any(id_ != a.id for id_ in h.laeufe) or not h.d.darf_blicken():
            return False
        ab = a.stufe("ab", h.stand.werte(a))
        if ab and len(namen) < (zahl_darin(next(r for r in a.regler if r.id == "ab").werte[ab]["de"]) or 0):
            return False
        nummern, zuerst = {n: i for i, (n, _) in enumerate(namen)}, set(zuerst)
        mit = sorted(sorted(range(len(namen)), key=lambda i: namen[i][0] not in zuerst)[:BLICK_NAMEN])
        daten = {"ordner": ordner[:80], "eintraege": [{"nr": i, "name": namen[i][0][:120], "art": namen[i][1]} for i in mit], "gesamt": len(namen), "punkt": None}
        lauf = h._zeige(a, daten)
        with self._sperre:
            self.lauf, self.wo, self.nummern, self._neu, self._traf = lauf, wo, nummern, {}, False
        return True

    def meint(self, namen) -> None:
        with self._sperre:
            if nr := [self.nummern[n] for n in namen if n in self.nummern]:
                self._neu.setdefault("markiert", []).extend(nr)
                self._traf = True

    def bewegt(self, name: str, ziel: str) -> None:
        """Erst, wenn sie wirklich dort liegt: Genau das steht dann da."""
        with self._sperre:
            if name in self.nummern:
                self._neu.setdefault("bewegt", []).append({"nr": self.nummern[name], "ziel": ziel[:80]})
                self._traf = True

    def fertig(self) -> None:
        with self._sperre:
            self._neu["fertig"] = True

    def zu_ende(self) -> None:
        """Der Auftrag ist vorbei. Sah er nur hinein, geht der Blick still wieder weg, denn "nichts Passendes" stimmte nicht."""
        if self.lauf is None:
            return
        if self._traf:
            self.fertig()
        elif self.lauf is self.a.laeufe.get(self.lauf.a.id):
            self.a._raus(self.lauf.a.id)
        self._schicke()
        self.lauf = None

    def pruefe(self) -> None:
        if self._neu and self.a.uhr() - self._um > 0.15:
            self._schicke()

    def _schicke(self) -> None:
        with self._sperre:
            neu, self._neu, self._um = self._neu, {}, self.a.uhr()
        if neu and self.lauf is not None:
            self.lauf.sende("neu", daten=neu)


ORDNER_AB = 12  # weniger Dateien sind nichts Grosses
LANG_S, LANG_RUNDEN, SEHR_LANG_S = 60.0, 10, 600.0  # ab hier ist ein Scheitern mehr als ein kurzer Fehler; ab hier war er lange allein dran
_FUELL = frozenset("bitte einmal nochmal nochmals jetzt dann aber oder auch noch einen einer eine eines dieser diese dieses mein meine meinen dein deine kannst könntest sollst wieder etwas dass wenn ganz mach mache machen "
                   "please again could would this that with from your make".split())


def _kernwoerter(text: str) -> set[str]:
    """Die Wörter, an denen man denselben Auftrag wiedererkennt, nur als Kennungen: Was er sagte, steht nirgends."""
    return {_kennung(w)[:8] for w in re.findall(r"[^\W\d_]{4,}|\d+", str(text).lower()) if w not in _FUELL}


# -- Das Werkzeug für Claude -------------------------------------------------------------------------------------------------------------------------
def werkzeug(addons: Addons | None = None) -> dict:
    """Mit den Add-ons, die er gerade auf Zuruf starten kann: Steht dort, wofür, findet Claude es ohne einen festen Satz."""
    da = addons.liste() if addons is not None else alle()[0]
    zuruf = [a for a in da if a.grund == "zuruf"]
    regler = lambda a: ". Regler: " + "; ".join(f"{r.id}: {', '.join(w['de'] for w in r.werte)}" for r in a.regler) if a.regler else ""  # noqa: E731  damit er dafür nicht zuerst nachsehen muss
    text = "; ".join(f"{a.id} ({a.wofuer or a.satz['de']}{regler(a)})" for a in zuruf)
    s = {"type": "string"}
    return {"name": "addon", "description": "Zusätze des Programms, die der Nutzer in seinen Worten verlangt, nie mit einem festen Satz. los startet: " + text + ". halt beendet, was läuft (ohne id alles). an und aus "
            f"schalten eines dauerhaft, auch die, die von selbst kommen ({', '.join(a.id for a in da if a.grund not in ('zuruf', ''))}). stellen ändert einen Regler, sofort und auch für später (regler, wert: "
            "wie dort oder in liste, oder mehr und weniger). ansehen führt eines vor. liste nennt alle mit Reglern und was gerade läuft. fertig: true, wenn der Auftrag damit erledigt ist.",
            "input_schema": {"type": "object", "additionalProperties": False, "required": ["tu"], "properties": {
                "tu": {"type": "string", "enum": ["los", "halt", "an", "aus", "stellen", "ansehen", "liste"]}, "id": s, "minuten": {"type": "number"},
                "was": {"type": "string", "enum": ["merken", "zurueck", "vergessen"]}, "name": s, "regler": s, "wert": s, "fertig": {"type": "boolean"}}}}


def schalte_werkzeug(addons: Addons | None) -> None:
    """Das Werkzeug `addon` gibt es nur mit [addons] an = true. Ändert die Listen an Ort und Stelle, damit Hirn, Abo-Dienst und Probe dieselben sehen."""
    from . import werkzeuge as w
    for liste in (w.EIGENE, w.WERKZEUGE):
        liste[:] = [x for x in liste if x.get("name") != "addon"]
    w.EIGENE_NAMEN.pop("addon", None)
    if addons is not None:
        neu = werkzeug(addons)
        w.EIGENE.append(neu)
        w.WERKZEUGE.append(neu)
        w.EIGENE_NAMEN["addon"] = neu["input_schema"]


# -- Der eigene Prozess ------------------------------------------------------------------------------------------------------------------------------
def wirt() -> str:
    return WIRT.read_text(encoding="utf-8")


def fuer_wirt(n: dict) -> str:
    """Eine Nachricht an den Wirt, als JavaScript."""
    return f"window.vonMorph({json.dumps(n)})"


class Sieb:
    """Was von einer Seite hinausgeht. In die Konsole kann auch das Add-on selbst schreiben, an seinem Wirt vorbei: Mehr als diese fünf Wörter kommt auch so nicht durch, jedes einmal, und "lebt" höchstens
    fünfmal je Sekunde."""
    WORTE = ("wirt", "bereit", "lebt", "fertig", "fehler")

    def __init__(self, uhr=time.monotonic):
        self.uhr, self._schon, self._lebt = uhr, set(), -1e9

    def __call__(self, text) -> dict | None:
        if not isinstance(text, str) or not text.startswith(MELDET) or len(text) > 2000:
            return None
        try:
            d = json.loads(text[len(MELDET):])
        except (ValueError, RecursionError):
            return None
        art = d.get("art") if isinstance(d, dict) else None
        if not isinstance(art, str) or art not in self.WORTE or art in self._schon or art == "lebt" and self.uhr() - self._lebt < 0.2:
            return None
        if art == "lebt":
            self._lebt = self.uhr()
        else:
            self._schon.add(art)
        return {"art": art, **({"text": str(d.get("text"))[:200]} if art == "fehler" else {})}


def seite_von(pfad: str) -> str:
    """index.html eines Add-ons. Nur aus einem Ordner namens addons, nie irgendeine Datei."""
    p = Path(pfad).resolve()
    if p.name != "index.html" or not (p.parent / "addon.json").is_file():
        raise ValueError("keine Seite eines Add-ons")
    return p.read_text(encoding="utf-8")


# Alles ginge an eine Adresse, an der niemand antwortet: die dritte Sperre nach den Regeln des Wirts und KeinNetz. Und er malt weiter, auch wenn ein anderes Fenster davor liegt
NETZ_ZU = "--proxy-server=http://127.0.0.1:9 --proxy-bypass-list=<-loopback> --disable-background-networking --disable-backgrounding-occluded-windows --disable-renderer-backgrounding --disable-background-timer-throttling"


def unter_die_buehne(stand: dict, lege) -> None:
    """Auf der Bühne steht jetzt eine Karte, und nichts liegt über ihr: Auch ein Moment kommt darunter, wie sonst alles andere, und bleibt es bis zum Schluss."""
    stand["start"]["ueber"] = False
    for bild, flaeche, buehne in stand["liegt"]:
        lege(bild, flaeche, buehne)


def haupt() -> int:
    """Der eigene Prozess: je Bildschirm ein durchsichtiges Fenster, durch das man hindurchklickt, darin der Wirt (web/addon.html), darin abgeschottet das Add-on. Hier wird nur weitergereicht.
    UNTER WINDOWS NOCH NIE GELAUFEN; gebaut wie die Bühne (buehne.haupt)."""
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = NETZ_ZU
    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    class Post(QObject):
        da = Signal(str)
        ende = Signal()

    class KeinNetz(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):  # noqa: N802
            if info.requestUrl().scheme() not in ("data", "blob", "about"):
                info.block(True)

    def melde(d: dict) -> None:
        sys.stdout.write(json.dumps(d) + "\n")
        sys.stdout.flush()

    class Seite(QWebEnginePage):
        sieb = None

        def javaScriptConsoleMessage(self, stufe, text, zeile, quelle):  # noqa: N802
            self.sieb = self.sieb or Sieb()
            if (d := self.sieb(text)) is not None:
                if d["art"] == "bereit" and self is not seiten[0]:  # es zählt der erste Bildschirm; die anderen bekommen dasselbe
                    return
                if d["art"] == "lebt":  # hängt eine von mehreren, gilt das für alle
                    lebt[self] = time.monotonic()
                    if min(lebt.values()) < time.monotonic() - 2.0:
                        return
                melde(d)

        def acceptNavigationRequest(self, ziel, art, ganz):  # noqa: N802
            return ziel.scheme() in ("data", "about")

        def createWindow(self, art):  # noqa: N802
            return None

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    profil, waechter = QWebEngineProfile(app), KeinNetz(app)
    profil.setUrlRequestInterceptor(waechter)
    ansichten, seiten, lebt, stand = [], [], {}, {"start": {}, "liegt": []}
    windows_ = sys.platform == "win32"
    if windows_:
        from . import bedienung
        from . import windows as w
        from .buehne import setze_fest

    def lege(bild, flaeche: list[int], buehne: set[int]) -> None:
        l, o, b, h = flaeche
        if not windows_:
            bild.setGeometry(l, o, b, h - 1)
            return
        hwnd = int(bild.winId())
        # Ein Moment liegt über der Figur, solange dort keine Karte steht, alles andere darunter: Karte, Satz und Figur bleiben hell
        unter = None if stand["start"].get("ueber") else next((f.hwnd for f in w.alle_fenster() if f.titel == "Morph Bühne" and _pid_von(w, f.hwnd) in buehne), None)

        def ist():
            r = w.RECT()
            return (r.left, r.top, r.right - r.left, r.bottom - r.top) if w.user32.GetWindowRect(hwnd, w.C.byref(r)) else None
        w.user32.SetWindowDisplayAffinity(hwnd, 0x11)  # auf keinem Bild für Claude und in keiner Aufnahme
        setze_fest(lambda: w.user32.SetWindowPos(hwnd, w.H(unter or -1), l, o, b, h - 1, 0x0050), ist, (l, o, b, h - 1))

    def baue(n: dict) -> None:
        buehne = {int(p) for p in n.get("buehne") or []}
        try:
            html = seite_von(str(stand["start"].get("html")))
        except (OSError, ValueError) as e:
            melde({"art": "fehler", "text": f"Seite: {type(e).__name__}"})
            return
        for flaeche in (n.get("liste") or [])[:6]:
            bild = QWebEngineView()
            bild.setWindowTitle("Dirigent Add-on")
            bild.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
            for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_TransparentForMouseEvents):
                bild.setAttribute(a)
            seite = Seite(profil, bild)
            seite.setBackgroundColor(QColor(0, 0, 0, 0))
            bild.setPage(seite)
            seite.settings().setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)  # niemand kann hier klicken, und "Reflex gelernt" klingt. Gilt nur für diese Ansicht
            ansichten.append(bild)
            seiten.append(seite)
            seite.renderProcessTerminated.connect(lambda *a: melde({"art": "fehler", "text": "Seite abgestürzt"}))

            def geladen(ok, seite=seite, flaeche=flaeche):
                if ok:
                    seite.runJavaScript(fuer_wirt({"art": "schirm", "links": flaeche[0], "oben": flaeche[1]}))
                    seite.runJavaScript(fuer_wirt({"art": "lade", "html": html}))
            bild.loadFinished.connect(geladen)
            bild.setHtml(wirt())
            bild.show()
            lege(bild, flaeche, buehne)
            stand["liegt"].append((bild, flaeche, buehne))

    def zu() -> None:
        for bild in ansichten:
            bild.hide()
        app.quit()

    def nimm(zeile: str) -> None:
        try:
            n = json.loads(zeile)
        except ValueError:
            return
        if n.get("art") == "start":
            stand["start"] = n
        elif n.get("art") == "schirme":
            baue(n)
        elif n.get("art") == "unter":
            unter_die_buehne(stand, lege)
        elif n.get("art") == "halt":
            for s in seiten:
                s.runJavaScript(fuer_wirt(n))
            QTimer.singleShot(190, zu)  # was auch immer das Add-on tut: Danach ist nichts mehr zu sehen
        else:
            for s in seiten:
                s.runJavaScript(fuer_wirt(n))

    def durchlaessig() -> None:
        """Nähme eines dieser Fenster die Maus an, ginge am PC kein Klick mehr. Lässt es sich nicht beheben, endet der Prozess."""
        for bild in ansichten:
            if bedienung.halte_durchklickbar(w.user32, int(bild.winId())) not in ("", "wieder"):
                melde({"art": "fehler", "text": "nicht durchklickbar"})
                bild.hide()
                os._exit(4)
    if windows_:
        uhr = QTimer()
        uhr.timeout.connect(durchlaessig)
        uhr.start(120)

    post = Post()
    post.da.connect(nimm)
    post.ende.connect(zu)

    def leser() -> None:
        for zeile in sys.stdin:
            post.da.emit(zeile)
        post.ende.emit()
        time.sleep(1.5)
        os._exit(0)  # Qt kann beim Aufräumen hängen
    threading.Thread(target=leser, daemon=True).start()
    wert = app.exec()
    sys.stdout.flush()
    os._exit(wert)


def _pid_von(w, hwnd) -> int:
    pid = w.DWORD(0)
    w.user32.GetWindowThreadProcessId(hwnd, w.C.byref(pid))
    return pid.value


if __name__ == "__main__":
    print(json.dumps({"art": "pid", "pid": os.getpid()}), flush=True)
    sys.exit(haupt())
