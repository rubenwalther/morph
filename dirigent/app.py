"""Der Dirigent als Windows-App: Symbol in der Taskleiste, Menü statt PowerShell, Protokollfenster.

Die App startet den eigentlichen Dirigenten (`python -m dirigent start`) als Kindprozess ohne Konsolenfenster, reicht
Menübefehle als Textzeilen an seine Standardeingabe weiter (wie im Dirigent-Fenster getippt) und zeigt seine Ausgaben.

  uv run python -m dirigent.app                 App starten
  uv run python -m dirigent.app verknuepfung    Verknüpfung auf dem Desktop und im Startmenü anlegen

Am PC unter Windows gelaufen (Stand 21.12.2026); geschrieben unter Linux. Die reine Logik oben ist ohne Qt testbar.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import tomllib
from pathlib import Path

from . import konfig as konfigmodul
from .texte import TEXTE, T, uebersetze

CREATE_NO_WINDOW = 0x08000000
NAME = "Dirigent"

# -- Menübefehle: genau die Sätze, die die Weiche als feste Befehle versteht ------------------------------------------
MODELLE = {"Opus": "Nimm Opus", "Sonnet": "Nimm Sonnet", "Haiku": "Nimm Haiku"}
WEGE = {"API (Guthaben)": "Schalte auf API", "Abo (Claude Code)": "Schalte auf Abo", "Lokal (Ollama)": "Schalte auf lokal"}
KONTEN = {"Privat": "Zurück aufs private Konto", "Zweitkonto": "Nimm das Zweitkonto"}
ZUHOEREN = {"Immer (jeder Satz ist ein Auftrag)": "Hör immer zu", "Nur auf das Weckwort": "Nur noch auf das Weckwort"}
VIDEO = {"Videomodus an (Figur in OBS sichtbar)": "Videomodus an", "Videomodus aus": "Videomodus aus"}
# Arbeitsbildschirm ([augen] bildschirm): Bilder, Bühne, neue Fenster und Anordnen auf diesem Bildschirm
SCHIRME = {"Wo die Maus ist": "Arbeite auf jedem Bildschirm", "Linker Bildschirm": "Arbeite auf dem linken Bildschirm",
           "Rechter Bildschirm": "Arbeite auf dem rechten Bildschirm", "Hauptbildschirm": "Arbeite auf dem Hauptbildschirm"}
# Zahlwörter-Sperre: Fenster mit Payment, Checkout, Bezahlen ... im Titel sperren oder nicht; Banken und Kartenfelder immer
ZAHLWOERTER = {"Sperre an (Payment, Checkout ... gesperrt)": "Zahlwörter-Sperre an",
               "Sperre aus (Banken und Kartenfelder bleiben gesperrt)": "Zahlwörter-Sperre aus"}
UNTERMENUES = (("Modell", MODELLE), ("Weg", WEGE), ("Konto", KONTEN), ("Zuhören", ZUHOEREN), ("Video", VIDEO),
               ("Bildschirm", SCHIRME), ("Zahlwörter", ZAHLWOERTER))
NOTSTOPP = "stopp"
BEENDEN = "Dirigent beenden"  # so beendet er sich sauber (Claude-Prozesse, Helfer, Bühne), statt hart abgeschossen zu werden
EXIT_SELBST, EXIT_ALLES = 10, 11  # wie dirigent.__main__: "Dirigent beenden" und "Alles beenden"

# -- Zustand aus den Ausgaben des Dirigenten ----------------------------------------------------------------------------
FARBEN = {"ruht": "#3FE3CC", "hoert": "#4DA3FF", "denkt": "#4DA3FF", "karte": "#FFB23F", "fehler": "#FF4B5C",
          "gestoppt": "#FF4B5C", "aus": "#6B7480"}
FEHLER = re.compile(r"Traceback|^\s*Fehler\b|^Fehler:|Error\b|Exception\b|^\s*!\s|^Einstellungen:|nicht bestanden", re.I)


def klasse(zeile: str) -> str:
    """'fehler', 'hinweis' oder 'normal', für die Farbe im Protokollfenster."""
    z = zeile.rstrip()
    if re.match(r"\s*\[(fehler|grenze|abgelehnt|gestoppt)\b", z) or FEHLER.search(z):
        return "fehler"
    if z.lstrip().startswith(("·", ">", "---", "(getippt)")):
        return "hinweis"
    return "normal"


def zustand(zeile: str) -> str | None:
    """Welcher Zustand aus einer Ausgabezeile folgt, oder None, wenn sie nichts ändert."""
    z = zeile.strip()
    if z.startswith("Bereit."):
        return "ruht"
    if z.startswith(">"):
        return "denkt"
    if m := re.match(r"\[(\w+)", z):
        return {"fertig": "ruht", "fest": "ruht", "gestoppt": "gestoppt"}.get(m[1], "fehler")
    if z.startswith("? Karte") or ("art=fragen" in z and "pfoertner" in z):  # eine Karte ist offen
        return "karte"
    if "freigabe_antwort" in z:
        return "denkt"
    if z.startswith("Traceback") or z.startswith("Fehler:"):
        return "fehler"
    return None


# -- Kindprozess und Befehle ----------------------------------------------------------------------------------------------
def beendet_wie(code) -> str | None:
    """Hat sich der Dirigent auf Befehl des Nutzers beendet? 'dirigent' (App bleibt), 'alles' (App geht auch zu) oder None
    (Absturz oder anderes Ende: dann gilt wie bisher der Neustart)."""
    return {EXIT_SELBST: "dirigent", EXIT_ALLES: "alles"}.get(code)


def kind_befehl(debug: bool, python: str = sys.executable) -> list[str]:
    return [python, "-m", "dirigent", "start"] + (["--debug"] if debug else [])


def kind_umgebung(basis: dict | None = None) -> dict:
    """UTF-8 und ungepufferte Ausgabe, damit jede Zeile sofort und mit Umlauten ankommt."""
    env = dict(os.environ if basis is None else basis)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    return env


def finde_uv(name: str = "uv") -> str:
    """uv oder uvw: zuerst im PATH, sonst am Standardort des Installers."""
    pfad = shutil.which(name)
    if pfad:
        return pfad
    return str(Path.home() / ".local" / "bin" / (name + (".exe" if sys.platform == "win32" else "")))


def mit_grafikkarte() -> bool:
    """Sind die NVIDIA-Pakete installiert? Dann muss auch uv sync sie behalten."""
    return importlib.util.find_spec("nvidia") is not None


def installierte_extras() -> list[str]:
    """Welche Extras sind da? uv sync ohne sie würde sie wieder entfernen."""
    extras = ["gpu"] if mit_grafikkarte() else []
    try:
        if importlib.util.find_spec("google.genai") is not None:
            extras.append("gemini")
    except (ImportError, ValueError):
        pass
    return extras


def sync_befehl(uv: str, extras) -> list[str]:
    return [uv, "sync"] + [t for e in extras for t in ("--extra", e)]




# -- Stand im Menü: frisch aus einstellungen.toml (Stimme, Claude und Menü schreiben jede Umstellung dorthin) --------------
WEG_NAMEN = {"api": "API", "abo": "Abo", "lokal": "lokal"}


def stand_lesen(wurzel: Path | None = None) -> dict:
    """einstellungen.toml samt eigener Ergänzung, wie der Dirigent sie beim Start liest; nachsichtig: Was fehlt oder kaputt
    ist, bleibt leer (das Menü soll immer aufgehen)."""
    w = wurzel or konfigmodul.WURZEL
    try:
        roh = tomllib.loads((w / "einstellungen.toml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        roh = {}
    try:
        konfigmodul.ergaenze(roh, konfigmodul.lies_privat(w))
    except konfigmodul.KonfigFehler:
        pass
    return roh


def _teil(werte: dict, name: str) -> dict:
    t = werte.get(name)
    return t if isinstance(t, dict) else {}


def _modellname(modell) -> str:
    """"claude-opus-5-5" -> "opus"; Unbekanntes so, wie es dasteht."""
    m = str(modell or "").lower()
    return next((n.lower() for n in MODELLE if n.lower() in m), m)


def stand_text(werte: dict, laeuft: bool) -> str:
    """Die oberste Zeile des Menüs, etwa "Läuft: Abo, Opus, privates Konto, hört auf Morph"."""
    g, o, b = _teil(werte, "gehirn"), _teil(werte, "ohr"), _teil(werte, "buehne")
    weg = str(g.get("weg") or "api")
    if weg == "lokal":
        modell = str(g.get("lokal_modell") or "Ollama")
    else:
        modell = _modellname(g.get("modell")).capitalize() or "?"
    konto = str(g.get("konto") or "privat")
    konto = "privates Konto" if konto == "privat" else konfigmodul.ZWEITKONTO_NAME if konto == konfigmodul.ZWEITKONTO else konto
    weck = [str(w) for w in (o.get("weckwoerter") or []) if str(w).strip()]
    if o.get("modus") == "immer":
        ohr = "hört immer zu"
    elif o.get("immer_zuhoeren") is False:
        ohr = "nur mit Sprechtaste"
    else:
        ohr = f"hört auf {weck[0].capitalize()}" if weck else "hört auf das Weckwort"
    schirm = konfigmodul.arbeitsschirm(werte)
    schirm = ([] if schirm == "maus" else [f"arbeitet auf Bildschirm {schirm}"] if schirm.isdigit() else
              ["arbeitet auf dem Hauptbildschirm" if schirm == "haupt" else f"arbeitet {schirm}"])
    teile = [WEG_NAMEN.get(weg, weg), modell, konto, ohr] + (["Videomodus an"] if b.get("videomodus") is True else []) \
        + schirm + ([] if konfigmodul.zahlwoerter_sperre(werte) else ["Zahlwörter frei"])
    return ("Läuft: " if laeuft else "Aus, beim Start: ") + ", ".join(teile)


def aktive_eintraege(werte: dict) -> dict[str, str]:
    """Je Untermenü der Eintrag, der zum Stand passt (Häkchen). Die Einträge werden über die Weiche gelesen, genau wie der
    Dirigent den Satz versteht; so stimmt das Häkchen auch, wenn ein Menüsatz einmal geändert wird."""
    from . import weiche
    g, o, b = _teil(werte, "gehirn"), _teil(werte, "ohr"), _teil(werte, "buehne")
    jetzt = {"modell": _modellname(g.get("modell")), "weg": str(g.get("weg") or "api"), "konto": str(g.get("konto") or "privat"),
             "videomodus": "an" if b.get("videomodus") is True else "aus",
             "zahlwoerter": "an" if konfigmodul.zahlwoerter_sperre(werte) else "aus",
             "arbeitsschirm": konfigmodul.arbeitsschirm(werte)}
    aus: dict[str, str] = {}
    for titel, befehle in UNTERMENUES:
        for text, satz in befehle.items():
            bef = weiche.verstehe(satz, lambda n: False)
            if not bef.teile:
                continue
            if bef.art == "ohr":
                passt = (bef.teile[0] == "immer") == (o.get("modus") == "immer")
            else:
                passt = jetzt.get(bef.art) == bef.teile[0]
            if passt:
                aus[titel] = text
                break
    return aus


def stand_anzeige(werte: dict, laeuft: bool) -> str:
    """stand_text in der Sprache aus [ohr] sprache. Die App ist ein eigener Prozess und liest die Sprache bei jedem Öffnen des
    Menüs aus einstellungen.toml; stand_text selbst bleibt deutsch, übersetzt wird Teil für Teil (texte.uebersetze)."""
    text = stand_text(werte, laeuft)
    if konfigmodul.sprache(werte) != "en":
        return text
    for vorn in ("Läuft: ", "Aus, beim Start: "):
        if text.startswith(vorn):
            teile = [uebersetze(t, "en") for t in text[len(vorn):].split(", ")]
            return uebersetze(vorn, "en") + ", ".join(teile)
    return text


def menue_text(text: str, sprache: str) -> str:
    """Ein Menüeintrag in der Sprache der App (die Einträge sind deutsch geschrieben, englisch über texte.py)."""
    return uebersetze(text, sprache) if sprache == "en" else text


def bericht_befehl(python: str = sys.executable, anzahl: int = 3) -> list[str]:
    return [python, "-m", "dirigent", "bericht", str(anzahl)]


# -- Verknüpfung --------------------------------------------------------------------------------------------------------
def verknuepfung_ziel(uvw: str, projekt: Path) -> tuple[str, str]:
    """(Ziel, Argumente) für die .lnk: uvw startet ohne Konsolenfenster."""
    return uvw, f'run --project "{projekt}" python -m dirigent.app'


def ps_text(wert: str) -> str:
    """Für PowerShell in einfachen Anführungszeichen: ' wird ''."""
    return "'" + str(wert).replace("'", "''") + "'"


def ps_verknuepfung(ordner: str, ziel: str, argumente: str, arbeitsordner: str, symbol: str, name: str = NAME) -> str:
    """PowerShell-Befehl, der im Windows-Ordner `ordner` (Desktop, Programs, Startup) eine Verknüpfung anlegt."""
    if ordner not in ("Desktop", "Programs", "Startup"):
        raise ValueError(ordner)
    return ("$p = Join-Path ([Environment]::GetFolderPath(" + ps_text(ordner) + ")) " + ps_text(name + ".lnk") + "; "
            "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p); "
            f"$s.TargetPath = {ps_text(ziel)}; $s.Arguments = {ps_text(argumente)}; "
            f"$s.WorkingDirectory = {ps_text(arbeitsordner)}; $s.IconLocation = {ps_text(symbol + ',0')}; "
            f"$s.Description = {ps_text('Dirigent: PC per Stimme')}; $s.Save(); Write-Output $p")


def ps_autostart_weg(name: str = NAME) -> str:
    """Entfernt nur die eigene Verknüpfung aus dem Autostart-Ordner."""
    return ("$p = Join-Path ([Environment]::GetFolderPath('Startup')) " + ps_text(name + ".lnk") + "; "
            "if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p; Write-Output 'entfernt' } else { Write-Output 'war nicht da' }")


def ps_autostart_da(name: str = NAME) -> str:
    return "Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Startup')) " + ps_text(name + ".lnk") + ")"


def powershell(skript: str, zeitgrenze: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", skript], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=zeitgrenze,
                          creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)


# -- Einstellungen der App ------------------------------------------------------------------------------------------------
def app_einstellungen(datei: Path) -> dict:
    try:
        d = json.loads(datei.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def app_merken(datei: Path, **werte) -> None:
    d = app_einstellungen(datei) | werte
    neu = datei.with_suffix(".neu")
    neu.write_text(json.dumps(d, indent=1), encoding="utf-8")
    neu.replace(datei)


# ========================================================================================================================
# Ab hier Qt (nur unter Windows mit PySide6)
# ========================================================================================================================
def male_symbol(groesse: int, farbe: str | None = None):
    """Der Morph-Tropfen: Grafit mit Mintlicht, Glanzkante oben links, dazu ein farbiger Punkt für den Zustand."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient

    bild = QImage(groesse, groesse, QImage.Format.Format_ARGB32_Premultiplied)
    bild.fill(Qt.GlobalColor.transparent)
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = groesse / 64.0  # gezeichnet auf 64 Einheiten
    tropfen = QPainterPath()
    tropfen.moveTo(32 * s, 6 * s)
    tropfen.cubicTo(44 * s, 6 * s, 57 * s, 22 * s, 57 * s, 37 * s)
    tropfen.cubicTo(57 * s, 51 * s, 46 * s, 59 * s, 32 * s, 59 * s)
    tropfen.cubicTo(18 * s, 59 * s, 7 * s, 51 * s, 7 * s, 37 * s)
    tropfen.cubicTo(7 * s, 22 * s, 20 * s, 6 * s, 32 * s, 6 * s)
    koerper = QRadialGradient(QPointF(24 * s, 22 * s), 40 * s)
    koerper.setColorAt(0, QColor("#232A34"))
    koerper.setColorAt(1, QColor("#0D1015"))
    p.fillPath(tropfen, QBrush(koerper))
    licht = QRadialGradient(QPointF(32 * s, 46 * s), 18 * s)  # das Mintlicht im Inneren
    licht.setColorAt(0, QColor(63, 227, 204, 230))
    licht.setColorAt(0.55, QColor(63, 227, 204, 90))
    licht.setColorAt(1, QColor(63, 227, 204, 0))
    p.save()
    p.setClipPath(tropfen)
    p.fillRect(QRectF(0, 0, groesse, groesse), QBrush(licht))
    p.restore()
    p.setPen(QPen(QColor(143, 216, 255, 150), max(1.0, 1.6 * s)))  # feiner Rand, damit er auf Weiss sichtbar bleibt
    p.drawPath(tropfen)
    glanz = QPainterPath()  # Glanzkante oben links
    glanz.moveTo(17 * s, 27 * s)
    glanz.cubicTo(19 * s, 17 * s, 26 * s, 11 * s, 33 * s, 10 * s)
    p.setPen(QPen(QColor(255, 255, 255, 210), max(1.2, 2.4 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(glanz)
    if farbe:
        r = max(3.5, 9 * s)
        mitte = QPointF(groesse - r - max(0.5, s), groesse - r - max(0.5, s))
        p.setPen(QPen(QColor("#0D1015"), max(1.0, 1.8 * s)))
        p.setBrush(QColor(farbe))
        p.drawEllipse(mitte, r, r)
    p.end()
    return bild


def symbol(farbe: str | None = None):
    from PySide6.QtGui import QIcon, QPixmap
    icon = QIcon()
    for g in (16, 20, 24, 32, 40, 48, 64, 256):
        icon.addPixmap(QPixmap.fromImage(male_symbol(g, farbe)))
    return icon


def ico_schreiben(ziel: Path) -> Path:
    """Symbol als .ico mit mehreren Grössen, für die Verknüpfung."""
    from PIL import Image
    png = ziel.with_suffix(".png")
    male_symbol(256).save(str(png))
    Image.open(png).save(ziel, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ziel


def verknuepfungen_anlegen(autostart: bool = False) -> list[str]:
    """Desktop und Startmenü, auf Wunsch Autostart. Gibt die angelegten Pfade zurück."""
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ico = ico_schreiben(konfigmodul.datenordner() / "dirigent.ico")
    ziel, argumente = verknuepfung_ziel(finde_uv("uvw"), konfigmodul.WURZEL)
    pfade = []
    for ordner in ("Desktop", "Programs") + (("Startup",) if autostart else ()):
        r = powershell(ps_verknuepfung(ordner, ziel, argumente, str(konfigmodul.WURZEL), str(ico)))
        if r.returncode != 0:
            raise OSError(f"Verknüpfung in {ordner} scheiterte: {r.stderr.strip()[:300]}")
        pfade.append(r.stdout.strip())
    return pfade


def haupt(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["verknuepfung"]:
        for pfad in verknuepfungen_anlegen("--autostart" in argv):
            print(f"Angelegt: {pfad}")
        print("Jetzt den Dirigenten über das Symbol auf dem Desktop oder im Startmenü starten.")
        return 0

    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QShortcut, QTextCharFormat, QTextCursor
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import (QApplication, QInputDialog, QLineEdit, QMenu, QPlainTextEdit, QSystemTrayIcon,
                                   QVBoxLayout, QWidget)

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(NAME)

    # Nur eine App zur Zeit: eine zweite bittet die erste, ihr Protokoll zu zeigen, und endet
    probe = QLocalSocket()
    probe.connectToServer("dirigent-app")
    if probe.waitForConnected(300):
        probe.write(b"zeigen")
        probe.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer("dirigent-app")
    einzig = QLocalServer()
    einzig.listen("dirigent-app")

    daten = konfigmodul.datenordner()
    app_datei = daten / "app.json"

    class Post(QObject):
        zeile = Signal(str)
        ende = Signal(object)  # (Prozess, Code): nur das Ende des aktuellen Prozesses zählt
        aufruf = Signal(object)  # aus Hintergrundfäden etwas im Qt-Faden ausführen

    class Fenster(QWidget):
        """Protokoll: alles, was der Dirigent schreibt. Fehler rot, Strg+F sucht."""

        def __init__(self):
            super().__init__()
            self.setWindowTitle("Dirigent: Protokoll")
            self.setWindowIcon(symbol())
            self.resize(920, 560)
            self.setStyleSheet("QWidget{background:#11161d;color:#e6edf5} QLineEdit{border:1px solid #33404f;padding:4px;"
                               "border-radius:6px} QPlainTextEdit{border:none}")
            self.suche = QLineEdit(placeholderText="Suchen (Enter: nächster Treffer)")
            self.suche.hide()
            self.text = QPlainTextEdit(readOnly=True)
            self.text.setMaximumBlockCount(5000)
            schrift = QFont("Cascadia Mono")
            schrift.setStyleHint(QFont.StyleHint.Monospace)
            if not schrift.exactMatch():
                schrift = QFont("Consolas")
            schrift.setPointSize(10)
            self.text.setFont(schrift)
            lage = QVBoxLayout(self)
            lage.setContentsMargins(8, 8, 8, 8)
            lage.addWidget(self.suche)
            lage.addWidget(self.text)
            QShortcut(QKeySequence(QKeySequence.StandardKey.Find), self, activated=self._suchen_zeigen)
            self.suche.returnPressed.connect(self._weiter_suchen)

        def _suchen_zeigen(self):
            self.suche.show()
            self.suche.setFocus()
            self.suche.selectAll()

        def _weiter_suchen(self):
            wort = self.suche.text()
            if wort and not self.text.find(wort):
                self.text.moveCursor(QTextCursor.MoveOperation.Start)  # von vorn
                self.text.find(wort)

        def schreibe(self, zeile: str, art: str | None = None):
            art = art or klasse(zeile)
            format_ = QTextCharFormat()
            format_.setForeground(QColor({"fehler": "#ff6b78", "hinweis": "#9fb0c2"}.get(art, "#e6edf5")))
            balken = self.text.verticalScrollBar()
            unten = balken.value() >= balken.maximum() - 4  # nur mitrollen, wenn der Nutzer nicht gerade zurückliest
            cursor = QTextCursor(self.text.document())
            cursor.movePosition(QTextCursor.MoveOperation.End)
            if not self.text.document().isEmpty():
                cursor.insertBlock()
            cursor.insertText(zeile.rstrip("\r\n"), format_)  # reiner Text: Einrückungen bleiben, nichts wird als HTML gelesen
            if unten:
                balken.setValue(balken.maximum())

        def zeigen(self):
            self.show()
            self.raise_()
            self.activateWindow()

    class Steuerung(QObject):
        def __init__(self):
            super().__init__()
            self.post = Post()
            self.post.zeile.connect(self._zeile)
            self.post.ende.connect(self._ende)
            self.post.aufruf.connect(lambda f: f())
            self.fenster = Fenster()
            self.kind: subprocess.Popen | None = None
            self.neustarts = 0
            self.letzter_fehler = ""
            self.debug = bool(app_einstellungen(app_datei).get("debug"))
            self.tray = QSystemTrayIcon(symbol(FARBEN["aus"]))
            self.tray.setToolTip("Dirigent")
            self.tray.activated.connect(self._geklickt)
            self.menue = self._menue()
            self.tray.setContextMenu(self.menue)
            self.tray.show()
            einzig.newConnection.connect(lambda: (einzig.nextPendingConnection(), self.fenster.zeigen()))

        # -- Menü ----------------------------------------------------------------------------------------------------
        def _menue(self) -> QMenu:
            m = QMenu()

            self._beschriftet: list = []  # (Eintrag oder Untermenü, deutscher Text): neu beschriftet, wenn die Sprache wechselt
            self._sprache = ""

            def eintrag(menue, text, wenn):
                a = QAction(text, menue)
                a.triggered.connect(wenn)
                menue.addAction(a)
                self._beschriftet.append((a, text))
                return a
            self.a_stand = QAction("Stand wird gelesen …", m)  # nicht klickbar; frisch bei jedem Öffnen (_menue_auffrischen)
            self.a_stand.setEnabled(False)
            m.addAction(self.a_stand)
            m.addSeparator()
            self.a_start = eintrag(m, "Starten", self.starten)
            eintrag(m, "Anhalten (Notstopp)", lambda: self.senden(NOTSTOPP))
            eintrag(m, "Neu starten", self.neu_starten)
            self.a_aus = eintrag(m, "Ausschalten", self.ausschalten)
            m.addSeparator()
            eintrag(m, "Eintippen …", self.eintippen)
            eintrag(m, "Protokoll zeigen", self.fenster.zeigen)
            eintrag(m, "Bericht (letzte 3 Aufträge)", self.bericht)
            self.a_debug = eintrag(m, "Debug-Modus", self.debug_umschalten)
            self.a_debug.setCheckable(True)
            self.a_debug.setChecked(self.debug)
            m.addSeparator()
            self.a_unter: dict[str, dict[str, QAction]] = {}
            for titel, befehle in UNTERMENUES:
                unter = m.addMenu(titel)
                self._beschriftet.append((unter, titel))
                self.a_unter[titel] = {}
                for text, satz in befehle.items():
                    a = eintrag(unter, text, lambda _=False, s=satz: self.senden(s))
                    a.setCheckable(True)  # Häkchen beim aktiven Eintrag, gesetzt in _menue_auffrischen
                    self.a_unter[titel][text] = a
            m.addSeparator()
            self.a_autostart = eintrag(m, "Mit Windows starten", self.autostart_umschalten)
            self.a_autostart.setCheckable(True)
            m.aboutToShow.connect(self._menue_auffrischen)
            m.addSeparator()
            eintrag(m, "Beenden", self.beenden)
            self._beschriften(konfigmodul.sprache(stand_lesen()))
            return m

        def _beschriften(self, sprache: str):
            """Alle Einträge in der Sprache aus [ohr] sprache."""
            if sprache == self._sprache:
                return
            self._sprache = sprache
            for ding, text in self._beschriftet:
                (ding.setTitle if isinstance(ding, QMenu) else ding.setText)(menue_text(text, sprache))

        def _menue_auffrischen(self):
            laeuft = self.kind is not None and self.kind.poll() is None
            self.a_start.setEnabled(not laeuft)
            self.a_aus.setEnabled(laeuft)
            # Stand und Häkchen frisch aus einstellungen.toml: auch nach Umstellen per Stimme oder durch Claude richtig
            werte = stand_lesen()
            self._beschriften(konfigmodul.sprache(werte))
            self.a_stand.setText(stand_anzeige(werte, laeuft))
            aktiv = aktive_eintraege(werte)
            for titel, eintraege in self.a_unter.items():
                for text, a in eintraege.items():
                    a.setChecked(aktiv.get(titel) == text)

        def _geklickt(self, grund):
            if grund in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
                self.fenster.zeigen()

        # -- Kindprozess ---------------------------------------------------------------------------------------------
        def starten(self):
            if self.kind is not None and self.kind.poll() is None:
                return
            befehl = kind_befehl(self.debug)
            self.fenster.schreibe(f"--- Start: {' '.join(befehl[1:])}", "hinweis")
            try:
                umgebung = kind_umgebung() | {"DIRIGENT_APP_PID": str(os.getpid())}  # dort darf Claude nie klicken
                self.kind = subprocess.Popen(befehl, cwd=str(konfigmodul.WURZEL), env=umgebung, stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                             errors="replace", bufsize=1,
                                             creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
            except OSError as e:
                self._zustand("fehler")
                self.fenster.schreibe(f"Start scheiterte: {e}", "fehler")
                return
            self.kind.gewollt_aus = False
            self._zustand("denkt")
            threading.Thread(target=self._lesen, args=(self.kind,), daemon=True).start()

        def _lesen(self, kind):
            for zeile in kind.stdout:
                self.post.zeile.emit(zeile)
            self.post.ende.emit((kind, kind.wait()))

        def _zeile(self, zeile: str):
            self.fenster.schreibe(zeile)
            if klasse(zeile) == "fehler" and zeile.strip():
                self.letzter_fehler = zeile.strip()[:200]
            if (z := zustand(zeile)) is not None:
                self._zustand(z)
            if zeile.startswith("Bereit."):
                self.neustarts = 0

        def _ende(self, daten):
            kind, code = daten
            wie = beendet_wie(code)
            gewollt = getattr(kind, "gewollt_aus", False) or wie is not None
            self.fenster.schreibe(f"--- Dirigent beendet (Code {code})" + (" auf Ihren Befehl" if wie else ""),
                                  "hinweis" if gewollt else "fehler")
            if kind is not self.kind:
                return  # ein älterer Prozess; inzwischen läuft schon der neue
            self.kind = None
            if wie == "alles":  # "Alles beenden": auch die App geht zu
                self.beenden()
                return
            if gewollt:  # nie ein Neustart wie nach einem Absturz
                self._zustand("aus")
                return
            self._zustand("fehler")
            self.tray.showMessage(T("app.abgestuerzt", getattr(self, "_sprache", None) or None), self.letzter_fehler or f"Code {code}",
                                  QSystemTrayIcon.MessageIcon.Critical, 8000)
            if self.neustarts < 1:  # einmal von selbst neu starten, dann den Nutzer entscheiden lassen
                self.neustarts += 1
                QTimer.singleShot(2000, self.starten)

        def _zustand(self, z: str):
            self.tray.setIcon(symbol(FARBEN.get(z)))
            schluessel = f"app.zustand.{z}"
            self.tray.setToolTip(T(schluessel, getattr(self, "_sprache", None) or None) if schluessel in TEXTE else "Dirigent")

        def senden(self, zeile: str):
            if self.kind is None or self.kind.poll() is not None:
                self.tray.showMessage("Dirigent", T("app.laeuft_nicht", getattr(self, "_sprache", None) or None),
                                      QSystemTrayIcon.MessageIcon.Warning, 4000)
                return
            try:
                self.kind.stdin.write(zeile.strip() + "\n")
                self.kind.stdin.flush()
                self.fenster.schreibe(f"(getippt) {zeile.strip()}", "hinweis")
            except OSError as e:
                self.fenster.schreibe(f"Senden scheiterte: {e}", "fehler")

        def eintippen(self):
            text, ok = QInputDialog.getText(None, "Dirigent", T("app.eintippen_frage", getattr(self, "_sprache", None) or None))
            if ok and text.strip():
                self.senden(text)

        def ausschalten(self, warten: bool = True):
            if self.kind is None:
                return
            kind = self.kind
            kind.gewollt_aus = True
            try:  # zuerst bitten: so schliesst er Claude-Prozesse, Helfer und Bühne selbst (terminate räumt nichts auf)
                kind.stdin.write(BEENDEN + "\n")
                kind.stdin.flush()
                kind.wait(timeout=6 if warten else 0.5)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
            if kind.poll() is not None:
                return
            try:
                kind.stdin.close()  # die Bühne beendet sich selbst, wenn ihr Eingang zugeht
            except OSError:
                pass
            kind.terminate()
            if warten:
                try:
                    kind.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    kind.kill()

        def neu_starten(self):
            self.ausschalten()
            QTimer.singleShot(500, self.starten)

        def debug_umschalten(self):
            self.debug = self.a_debug.isChecked()
            app_merken(app_datei, debug=self.debug)
            if self.kind is not None:
                self.neu_starten()

        # -- Nebenaufgaben in Fäden, Ausgabe ins Protokoll -----------------------------------------------------------
        def _im_hintergrund(self, befehle: list[list[str]], danach=None):
            def lauf():
                for b in befehle:
                    self.post.zeile.emit(f"--- {' '.join(Path(b[0]).name if i == 0 else x for i, x in enumerate(b))}")
                    try:
                        r = subprocess.run(b, cwd=str(konfigmodul.WURZEL), env=kind_umgebung(), stdin=subprocess.DEVNULL,
                                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                                           creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
                    except (OSError, subprocess.TimeoutExpired) as e:
                        self.post.zeile.emit(f"Fehler: {e}")
                        return
                    for z in (r.stdout + r.stderr).splitlines():
                        self.post.zeile.emit(z)
                    if r.returncode != 0:
                        self.post.zeile.emit(f"Fehler: Code {r.returncode}.")
                        return
                if danach:
                    self.post.aufruf.emit(danach)  # QTimer aus einem fremden Faden würde nie feuern
            threading.Thread(target=lauf, daemon=True).start()

        def bericht(self):
            self.fenster.zeigen()
            self._im_hintergrund([bericht_befehl()])


        def autostart_umschalten(self):
            try:
                if self.a_autostart.isChecked():
                    ziel, argumente = verknuepfung_ziel(finde_uv("uvw"), konfigmodul.WURZEL)
                    ico = ico_schreiben(daten / "dirigent.ico")
                    r = powershell(ps_verknuepfung("Startup", ziel, argumente, str(konfigmodul.WURZEL), str(ico)))
                else:
                    r = powershell(ps_autostart_weg())
                self.fenster.schreibe(f"Autostart: {(r.stdout or r.stderr).strip()}", "hinweis" if r.returncode == 0 else "fehler")
            except (OSError, subprocess.SubprocessError) as e:
                self.fenster.schreibe(f"Autostart scheiterte: {e}", "fehler")

        def beenden(self):
            if self.kind is not None:
                self.ausschalten()
            self.tray.hide()
            app.quit()

    steuerung = Steuerung()
    try:  # Häkchen "Mit Windows starten" nach dem echten Zustand
        steuerung.a_autostart.setChecked(powershell(ps_autostart_da(), 10).stdout.strip().lower() == "true")
    except (OSError, subprocess.SubprocessError):
        pass
    steuerung.starten()
    steuerung.fenster.zeigen()  # beim Start gleich das Protokoll zeigen, damit der Nutzer sieht, was passiert
    return app.exec()


if __name__ == "__main__":
    sys.exit(haupt())
