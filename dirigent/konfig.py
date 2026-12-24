"""Liest einstellungen.toml und regeln.toml. Fehlt etwas oder ist es falsch, startet der Dirigent nicht."""
from __future__ import annotations

import os
import re
import threading
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
# Das zweite Konto ([gehirn] konto): Wert in einstellungen.toml, Schlüssel im Tresor "anthropic_<Wert>", eigener Ordner für
# Claude Code "~/.claude-<Wert>". ZWEITKONTO_NAME steht in Sätzen ("mit dem Zweitkonto", "Für das Zweitkonto ...").
ZWEITKONTO, ZWEITKONTO_NAME = "second", "Zweitkonto"
ZWEITKONTO_NAME_EN = "second account"  # derselbe Name in englischen Sätzen ([ohr] sprache = "en")
PFLICHT = {
    "gehirn": {"modell": str, "gruendlichkeit": str, "schnell": bool, "bild_nach_aktion": bool, "max_runden": int},
    "kosten": {"je_auftrag": float, "je_tag": float, "je_monat": float},
    "tasten": {"sprechen": str, "stopp": str},
    "ohr": {"immer_zuhoeren": bool, "weckwoerter": list, "modell": str, "sprache": str, "mikrofon": str},
    "mund": {"an": bool, "stimme": str, "zeichen_je_monat": int},
    "freigabe": {"warten_s": int, "bedenkzeit_s": int},
}
REGEL_LISTEN = ("gesperrte_prozesse", "gesperrte_titel", "zahlwoerter", "gesperrte_seiten", "nie_druecken", "nie_druecken_teile",
                "erst_fragen", "enter_sendet", "browser", "enter_harmlos", "freie_seiten", "nachrichtenfelder")


class KonfigFehler(Exception):
    pass


@dataclass
class Schalter:
    """Was sich an den Regeln zur Laufzeit umschalten lässt. Ein Objekt für alle, die dieselben Regeln halten (Pförtner,
    Augen, Werkzeuge, Schwarm): Ein Umschalten gilt sofort überall."""
    zahlwoerter: bool = True  # Fenster mit allgemeinen Zahlwörtern im Titel sperren; Vorgabe an (sicher)


@dataclass(frozen=True)
class Regeln:
    gesperrte_prozesse: tuple[str, ...] = ()
    gesperrte_titel: tuple[str, ...] = ()  # immer gesperrt: Banken, Zahlungsdienste, Passwort-Manager, Schlüssel
    zahlwoerter: tuple[str, ...] = ()  # allgemeine Zahlwörter (payment, checkout ...): gesperrt, solange schalter.zahlwoerter
    gesperrte_seiten: tuple[str, ...] = ()
    nie_druecken: tuple[str, ...] = ()
    nie_druecken_teile: tuple[str, ...] = ()
    erst_fragen: tuple[str, ...] = ()
    enter_sendet: tuple[str, ...] = ()
    browser: tuple[str, ...] = ()
    enter_harmlos: tuple[str, ...] = ()
    freie_seiten: tuple[str, ...] = ()
    nachrichtenfelder: tuple[str, ...] = ()
    stumme_programme: tuple[str, ...] = ()  # nennen Windows ihre Knöpfe nicht, und ein falscher Klick richtet dort nichts an; darf fehlen
    schalter: Schalter = field(default_factory=Schalter, compare=False)


@dataclass
class Konfig:
    werte: dict = field(default_factory=dict)
    regeln: Regeln = field(default_factory=Regeln)

    def __getitem__(self, teil: str) -> dict:
        return self.werte[teil]


# Die Fenster von Morph selbst (Konsole, Protokoll): immer gesperrt, auch mit einer älteren regeln.toml, die ein Update nie ersetzt
EIGENE_TITEL = ("morph läuft", "morph: protokoll", "morph: log")


def lies_regeln(pfad: Path) -> Regeln:
    roh = tomllib.loads(pfad.read_text(encoding="utf-8"))
    fehlt = [n for n in REGEL_LISTEN if not isinstance(roh.get(n), list) or not roh[n]]
    if fehlt:  # eine leere Sperrliste ist nie Absicht
        raise KonfigFehler(f"regeln.toml: fehlt oder leer: {', '.join(fehlt)}")
    roh["gesperrte_titel"] += [t for t in EIGENE_TITEL if t not in roh["gesperrte_titel"]]
    stumm = roh.get("stumme_programme")
    return Regeln(**{n: tuple(str(x).lower() for x in roh[n]) for n in REGEL_LISTEN}, stumme_programme=tuple(str(x).lower() for x in stumm) if isinstance(stumm, list) else ())


PRIVAT = Path("dirigent") / "einstellungen.privat.toml"  # unter WURZEL; eigene Ergänzung, nie in git (.gitignore)


def ergaenze(roh: dict, privat: dict) -> dict:
    """Füllt roh (einstellungen.toml) aus privat auf, nur was fehlt, je Tabelle und Schlüssel: Was in einstellungen.toml
    steht, gewinnt immer, auch eine ganze Tabelle mit weniger Schlüsseln. Ändert roh an Ort und Stelle und gibt es zurück."""
    for teil, werte in privat.items():
        if teil not in roh:
            roh[teil] = dict(werte) if isinstance(werte, dict) else werte
        elif isinstance(roh[teil], dict) and isinstance(werte, dict):
            for name, wert in werte.items():
                roh[teil].setdefault(name, wert)
    return roh


def lies_privat(wurzel: Path = WURZEL) -> dict:
    """dirigent/einstellungen.privat.toml: eine eigene Ergänzung, die einstellungen.toml nicht überschreibt, sondern nur
    auffüllt. Fehlt sie: {}. Ist sie kaputt: KonfigFehler."""
    p = wurzel / PRIVAT
    if not p.is_file():
        return {}
    try:
        return tomllib.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise KonfigFehler(f"{PRIVAT.as_posix()}: nicht lesbar ({e})") from e


def lies_nachsichtig(wurzel: Path | None = None) -> dict:
    """einstellungen.toml samt eigener Ergänzung als rohe Werte, ohne Prüfung; was fehlt oder kaputt ist, bleibt leer. Für die
    Sprache vor jedem Befehl (auch --help) und für das Menü der App, die auch mit kaputten Einstellungen aufgehen sollen."""
    w = wurzel or WURZEL
    try:
        roh = tomllib.loads((w / "einstellungen.toml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        roh = {}
    try:
        ergaenze(roh, lies_privat(w))
    except KonfigFehler:
        pass
    return roh


def lies(wurzel: Path = WURZEL) -> Konfig:
    roh = tomllib.loads((wurzel / "einstellungen.toml").read_text(encoding="utf-8"))
    ergaenze(roh, lies_privat(wurzel))
    for teil, felder in PFLICHT.items():
        for name, typ in felder.items():
            wert = roh.get(teil, {}).get(name)
            if typ is float and isinstance(wert, int) and not isinstance(wert, bool):
                wert = roh[teil][name] = float(wert)
            if not isinstance(wert, typ) or (typ is int and isinstance(wert, bool)):
                raise KonfigFehler(f"einstellungen.toml: [{teil}] {name} fehlt oder ist kein {typ.__name__}")
    for name, wert in roh["kosten"].items():
        if wert <= 0:
            raise KonfigFehler(f"einstellungen.toml: [kosten] {name} muss grösser als 0 sein")
    roh.setdefault("seiten", {})
    from . import namen
    roh["ohr"]["weckwoerter"] = namen.weckwoerter(roh)  # sein eigener Name geht vor; eine Liste wie bisher
    return Konfig(roh, lies_regeln(wurzel / "regeln.toml"))


_MERKEN = threading.Lock()  # lesen, ändern und schreiben gehören zusammen: Umgestellt wird aus mehreren Fäden
_ALTER_WERT = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"'#\[{][^\s#]*)"""  # auch von Hand anders geschrieben: tempo = 1.2, modell='...'


def merke(datei: Path, tabelle: str, schluessel: str, wert) -> bool:
    """Ändert einen Wert (Text, Zahl, an oder aus) in einer Tabelle von einstellungen.toml, Kommentare bleiben. Fehlt die Zeile oder die ganze Tabelle
    (ältere Datei, die ein Update nie ersetzt), wird sie angelegt. False: Die Datei liesse sich danach nicht mehr lesen, oder ein anderes Programm hält sie ganz fest. Dann
    bleibt sie, wie sie war, und die Umstellung selbst läuft zu Ende, statt auf halbem Weg abzubrechen."""
    roh = ("true" if wert else "false") if isinstance(wert, bool) else repr(wert) if isinstance(wert, (int, float)) else '"' + re.sub(r'["\\\n]', "", str(wert)) + '"'
    try:
        return _merke(datei, tabelle, schluessel, roh)
    except PermissionError:
        from .texte import T
        print(T("kon.gesperrt", datei=datei.name), flush=True)
        return False


def _merke(datei: Path, tabelle: str, schluessel: str, roh: str) -> bool:
    with _MERKEN:
        s = datei.read_text(encoding="utf-8")
        kopf = re.search(rf"(?m)^[ \t]*\[[ \t]*{re.escape(tabelle)}[ \t]*\][ \t]*(?:#.*)?$", s)  # auch mit Kommentar dahinter ("[schwarm]   # ...")
        if not kopf:
            neu = s.rstrip("\n") + f"\n\n[{tabelle}]\n{schluessel} = {roh}\n"
        else:
            ende = re.search(r"(?m)^(?:\[|[ \t]+\[[ \t]*[A-Za-z_])", s[kopf.end():])  # eingerückt nur mit Namen: Sonst ist es ein Teil einer Liste
            bis = kopf.end() + (ende.start() if ende else len(s) - kopf.end())
            teil, n = re.subn(rf"(?m)^[ \t]*{re.escape(schluessel)}[ \t]*=[ \t]*{_ALTER_WERT}", f"{schluessel} = {roh}", s[kopf.end():bis], count=1)
            if not n:  # Zeile fehlt (ältere einstellungen.toml): direkt unter der Tabelle anlegen
                teil = f"\n{schluessel} = {roh}" + s[kopf.end():bis]
            neu = s[:kopf.end()] + teil + s[bis:]
        try:
            tomllib.loads(neu)
        except tomllib.TOMLDecodeError:
            return False
        _schreibe_ganz(datei, neu)
    return True


def _schreibe_ganz(datei: Path, text: str) -> None:
    """Zuerst daneben, dann tauschen: Bei voller Platte oder einem Absturz mittendrin bleibt die alte Datei ganz, sonst startete er nie wieder."""
    neben = datei.with_name(datei.name + ".neu")
    try:
        neben.write_text(text, encoding="utf-8")
    except OSError:
        neben.unlink(missing_ok=True)
        raise
    try:
        os.replace(neben, datei)
    except PermissionError:  # Windows: Ein anderes Programm hält sie gerade offen. Schreiben geht dann meist trotzdem
        try:
            datei.write_text(text, encoding="utf-8")
        except PermissionError:
            neben.unlink(missing_ok=True)
            raise
        neben.unlink(missing_ok=True)


SPRACHEN = ("de", "en")  # Deutsch und Englisch, beide ganz: Erkennung, Ansagen, Bühne, Menü, Anweisung an Claude


def sprache(k) -> str:
    """[ohr] sprache als Sprache des Dirigenten: "de" oder "en". Dieselbe Zeile sagt der Spracherkennung, was sie hört.
    Was mit "en" beginnt ("en", "en-US", "english"), ist Englisch; alles andere, auch ein Fehlen, Deutsch (wie bisher)."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    ohr = werte.get("ohr")
    wert = str((ohr if isinstance(ohr, dict) else {}).get("sprache") or "").strip().lower()
    return "en" if wert.startswith("en") else "de"


def zweitkonto_name(sprache_: str = "de") -> str:
    """Der Name des zweiten Kontos in Sätzen, je Sprache."""
    return ZWEITKONTO_NAME_EN if sprache_ == "en" else ZWEITKONTO_NAME


def video_stumm(k) -> bool:
    """[buehne] video_stumm: Im Videomodus spricht er nicht, die Sprechblase zeigt den Text: Im Video soll man die Stimme nicht
    hören. Vorgabe true; nur ein ausdrückliches false lässt ihn im Video sprechen."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("buehne")
    return not (isinstance(teil, dict) and teil.get("video_stumm") is False)


def video_untertitel(k) -> bool:
    """[buehne] video_untertitel: Im Videomodus zeigt die Bühne unten, was der Nutzer gesagt hat (viele sehen Videos ohne Ton).
    Vorgabe true; nur ein ausdrückliches false schaltet es ab."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("buehne")
    return isinstance(teil, dict) and teil.get("videomodus") is True and teil.get("video_untertitel") is not False


AUSSEHEN = ("dunkel", "hell", "klassisch")


def aussehen(k) -> str:
    """[buehne] aussehen: "dunkel" (Vorgabe), "hell" oder "klassisch" (die Tafel mit Handschrift wie bis v8). Unbekanntes gilt als "dunkel"."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("buehne")
    wert = str(teil.get("aussehen") or "").strip().lower() if isinstance(teil, dict) else ""
    return wert if wert in AUSSEHEN else "dunkel"


FIGUREN, SCHRIFTEN = (0.8, 1.0, 1.25, 1.5), (1.0, 1.15, 1.3)  # klein, normal, gross, riesig; normal, gross, sehr gross


def groesse(k, was: str) -> float:
    """[buehne] figur und schrift: wie gross die Figur und die Schrift sind, 1.0 ist normal. Etwas dazwischen gilt als die nächste Stufe, Unbekanntes als normal."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("buehne")
    stufen, wert = {"figur": FIGUREN, "schrift": SCHRIFTEN}[was], teil.get(was) if isinstance(teil, dict) else None
    try:
        zahl = float(str(wert).replace(",", ".")) if not isinstance(wert, bool) else 1.0
    except ValueError:
        return 1.0
    return min(stufen, key=lambda s: abs(s - zahl)) if zahl == zahl else 1.0


SCHIRM_WAHL = ("maus", "haupt", "links", "rechts", "oben", "unten", "mitte", "links oben", "rechts oben", "links unten", "rechts unten")


def arbeitsschirm(k) -> str:
    """[augen] bildschirm: auf welchem Bildschirm er arbeitet (Bilder, Bühne, neue Fenster, Anordnen). "maus" (Vorgabe, wie
    bisher: der Bildschirm unter der Maus), "haupt", "links", "rechts", "oben", "unten" oder eine Nummer (Reihenfolge von Windows, ab 0; als
    Zahl oder Text, konfig.merke schreibt "1"). Unbekanntes gilt als "maus". Wie sie heissen, sagt ihre Lage (ordnen.schirm_namen)."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("augen")
    wert = teil.get("bildschirm") if isinstance(teil, dict) else None
    if isinstance(wert, int) and not isinstance(wert, bool):
        return str(wert) if wert >= 0 else "maus"
    wert = str(wert or "").strip().lower()
    return wert if wert in SCHIRM_WAHL or wert.isdigit() else "maus"


def countdown_nur_mit_taste(k) -> bool:
    """[freigabe] countdown_nur_mit_taste: Den Countdown (Opus, Helfer des Schwarms) gibt es nur für Aufträge mit gehaltener
    Sprechtaste oder getippt; über das Weckwort gilt die wartende Karte, denn das Weckwort kann auch ein Video sagen.
    Vorgabe true; nur ein ausdrückliches false schaltet es ab, jeder andere Wert (auch ein Tippfehler) lässt es an."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("freigabe")
    return not (isinstance(teil, dict) and teil.get("countdown_nur_mit_taste") is False)


def einstellungen_nur_mit_taste(k) -> bool:
    """[freigabe] einstellungen_nur_mit_taste: Befehle, die etwas umstellen (Modell, Weg, Konto, Videomodus, Zahlwörter-Sperre aus,
    Sprache, Bildschirm ...) oder Fenster schliessen, gelten nur mit gehaltener Sprechtaste, getippt oder aus dem Menü der App, nie
    über das Weckwort: Das kann auch ein Video sagen. Vorgabe true; nur ein ausdrückliches false schaltet es ab. "Hör immer
    zu", Umstellen auf die API und "Alles beenden" brauchen die Taste immer, auch mit false (weiche.nur_mit_taste)."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("freigabe")
    return not (isinstance(teil, dict) and teil.get("einstellungen_nur_mit_taste") is False)


def ja_ohne_taste(k) -> bool:
    """[freigabe] ja_ohne_taste: "Morph, mach es trotzdem" gibt eine wartende Karte auch ohne Sprechtaste frei, solange am PC nichts läuft, was reden könnte (ton.py). Nie für
    Löschen, Terminals, Installieren und Programmstarts, nie für Karten von Chats, Helfern und Vorgemerktem. Nur ein ausdrückliches true: Jemand im Zimmer könnte es auch sagen."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("freigabe")
    return isinstance(teil, dict) and teil.get("ja_ohne_taste") is True


def karten(k) -> str:
    """[freigabe] karten: "immer" (Vorgabe) oder "wichtig". Bei "wichtig" läuft ohne Karte, was sich zurücknehmen lässt und niemand anderen betrifft (wichtig.py), solange der Auftrag sicher vom Nutzer
    kommt. Nur das genaue Wort schaltet es ein, jeder andere Wert (auch ein Tippfehler) lässt es bei "immer"."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("freigabe")
    return "wichtig" if isinstance(teil, dict) and str(teil.get("karten") or "").strip().lower() == "wichtig" else "immer"


def persistent(k) -> bool:
    """[dauer] immer: der Persistent-Modus. Jeder Auftrag läuft, bis er erledigt ist, ohne Grenze je Auftrag. Nur ein ausdrückliches true."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("dauer")
    return isinstance(teil, dict) and teil.get("immer") is True


def verbinden_an(k) -> bool:
    """[verbinden] an: Claude-Chats auf diesem PC dürfen Morph über die Brücke erreichen (bruecke.py). Nur ein ausdrückliches true: Sonst horcht nichts."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("verbinden")
    return isinstance(teil, dict) and teil.get("an") is True


def zahlwoerter_sperre(k) -> bool:
    """[pfoertner] zahlwoerter: Fenster mit allgemeinen Zahlwörtern im Titel (payment, checkout, bezahlen ...) sperren.
    Vorgabe true; nur ein ausdrückliches false schaltet es ab, jeder andere Wert (auch ein Tippfehler) lässt es an. Banken,
    Zahlungsdienste, Passwort-, Karten- und Kontofelder bleiben immer gesperrt (regeln.toml, pfoertner.py)."""
    werte = k.werte if isinstance(k, Konfig) else (k or {})
    teil = werte.get("pfoertner")
    return not (isinstance(teil, dict) and teil.get("zahlwoerter") is False)




def datenordner() -> Path:
    """Protokoll und Kostenbuch; nie im Programmordner."""
    basis = os.environ.get("DIRIGENT_DATEN") or os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local/share")
    pfad = Path(basis) / "Dirigent"
    pfad.mkdir(parents=True, exist_ok=True)
    return pfad
