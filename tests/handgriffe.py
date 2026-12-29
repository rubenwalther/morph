"""Spielt Handgriffe aus handgriffe_harmlos.tsv und handgriffe_heikel.tsv durch die Werkzeuge, also durch alles, was zwischen Claude und der Maus liegt, und zählt die Karten.

    python3 tests/handgriffe.py <baum> <liste.tsv> [-v]    zeigt je Einstellung, wie viele eine Karte bekamen (-v: welche); <baum> darf auch ein älterer Stand sein (git archive), zum Vergleich

Spalten: Programm (PROGRAMME) | Handgriff | Art des Elements | sein Name | Text oder Taste | wie die Welt ist (WELT)
Die Welt ist so unfreundlich, wie Windows es laut Protokoll ist: WhatsApp nennt als Fokus nur eine Fläche ohne Namen, Discord in der Suche den obersten Treffer statt des Felds, das Startmenü braucht einen
Augenblick, und dort steht zuerst noch der Treffer von vorher. Aufschriften: aus dem Protokoll (Discord, WhatsApp, Claude, Paint, Explorer), sonst so, wie die Programme sie deutsch und englisch schreiben;
nachgesehen ist das unter Windows nicht."""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

HIER = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path[:0] = [str(Path(sys.argv[1]).resolve()), str(HIER)]
else:
    sys.path[:0] = [str(HIER.parent), str(HIER)]
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.desktop.apps import AppDirectory, normal_name  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

REGELN = configuration.read().rules
EINSTELLUNGEN = [(karten, taste, modell) for karten in ("immer", "wichtig") for taste in (True, False) for modell in ("claude-opus-5-6", "claude-haiku-5-5")]
ALTER_BAUM = not hasattr(Toolbox, "_is_theirs")  # vor "Karten: Nur bei Wichtigem"

PROGRAMME = {  # Prozess, Titel
    "desktop": ("explorer.exe", "Program Manager"), "leiste": ("explorer.exe", ""), "explorer": ("explorer.exe", "Downloads – Datei-Explorer"), "explorer_en": ("explorer.exe", "Documents - File Explorer"),
    "start": ("StartMenuExperienceHost.exe", "Start"), "suche": ("SearchHost.exe", "Suche"), "suche_en": ("SearchHost.exe", "Search"), "schnell": ("ShellExperienceHost.exe", "Schnelleinstellungen"),
    "einstellungen": ("SystemSettings.exe", "Einstellungen"), "settings": ("SystemSettings.exe", "Settings"), "editor": ("Notepad.exe", "Unbenannt - Editor"), "notepad": ("Notepad.exe", "Untitled - Notepad"),
    "notepadpp": ("notepad++.exe", "new 1 - Notepad++"), "paint": ("mspaint.exe", "Unbenannt - Paint"), "rechner": ("CalculatorApp.exe", "Rechner"), "fotos": ("Photos.exe", "Fotos"), "taskmgr": ("Taskmgr.exe", "Task-Manager"),
    "word": ("WINWORD.EXE", "Bericht.docx - Word"), "excel": ("EXCEL.EXE", "Budget.xlsx - Excel"), "powerpoint": ("POWERPNT.EXE", "Vortrag.pptx - PowerPoint"), "onenote": ("ONENOTE.EXE", "Vorlesung - OneNote"),
    "outlook": ("olk.exe", "Posteingang - Anna Muster - Outlook"), "outlook_alt": ("OUTLOOK.EXE", "Inbox - anna@beispiel - Outlook"), "teams": ("ms-teams.exe", "Chat | Lea Muster | Microsoft Teams"),
    "discord": ("Discord.exe", "@Nora - Discord"), "whatsapp": ("WhatsApp.Root.exe", "WhatsApp"), "slack": ("slack.exe", "allgemein (Kanal) - Arbeit - Slack"), "telegram": ("Telegram.exe", "Telegram"), "signal": ("Signal.exe", "Signal"),
    "zoom": ("Zoom.exe", "Zoom Workplace"), "claude": ("claude.exe", "Claude"), "chatgpt": ("ChatGPT.exe", "ChatGPT"), "spotify": ("Spotify.exe", "Spotify Premium"), "steam": ("steamwebhelper.exe", "Steam"),
    "vscode": ("Code.exe", "main.py - projekt - Visual Studio Code"), "cursor": ("Cursor.exe", "main.py - projekt - Cursor"), "vlc": ("vlc.exe", "Film.mkv - VLC media player"), "obs": ("obs64.exe", "OBS 31.0 - Profil: Unbenannt"),
    "blender": ("blender.exe", "* (Unsaved) - Blender 4.5"), "terminal": ("WindowsTerminal.exe", "Windows PowerShell"), "acrobat": ("Acrobat.exe", "Skript.pdf - Adobe Acrobat Reader"),
    "store": ("ApplicationFrameHost.exe", "Microsoft Store"),
    "brave": ("brave.exe", "Neuer Tab - Brave"), "chrome": ("chrome.exe", "New Tab - Google Chrome"), "google": ("brave.exe", "wetter zürich - Google Suche - Brave"), "youtube": ("brave.exe", "Lofi beats - YouTube - Brave"),
    "youtube_en": ("chrome.exe", "Lofi beats - YouTube - Google Chrome"), "maps": ("brave.exe", "Google Maps - Brave"), "gmail": ("brave.exe", "Posteingang (12) - anna@beispiel - Gmail - Brave"),
    "gmail_en": ("chrome.exe", "Inbox (3) - anna@beispiel - Gmail - Google Chrome"), "kalender": ("brave.exe", "Google Kalender - Woche vom 21. Dezember 2026 - Brave"), "drive": ("brave.exe", "Meine Ablage - Google Drive - Brave"),
    "docs": ("brave.exe", "Bericht - Google Docs - Brave"), "github": ("chrome.exe", "anna/projekt: Ein Projekt - Google Chrome"), "leetcode": ("brave.exe", "Two Sum - LeetCode - Brave"), "ilias": ("brave.exe", "Kurs: Analysis II | ILIAS - Brave"),
    "wikipedia": ("brave.exe", "Turbofan – Wikipedia - Brave"), "linkedin": ("brave.exe", "Feed | LinkedIn - Brave"), "instagram": ("brave.exe", "Instagram - Brave"), "reddit": ("chrome.exe", "Reddit - The heart of the internet - Google Chrome"),
    "x": ("brave.exe", "Startseite / X - Brave"), "facebook": ("brave.exe", "Facebook - Brave"), "netflix": ("brave.exe", "Startseite – Netflix - Brave"), "digitec": ("brave.exe", "Digitec - Brave"), "sbb": ("brave.exe", "SBB Fahrplan - Brave"),
    "claude_web": ("brave.exe", "Claude - Brave"), "chatgpt_web": ("brave.exe", "ChatGPT - Brave"), "whatsapp_web": ("brave.exe", "(2) WhatsApp - Brave"), "discord_web": ("brave.exe", "Discord | #allgemein | Lerngruppe - Brave"),
    "slack_web": ("brave.exe", "allgemein (Kanal) - Arbeit - Slack - Brave"), "notion": ("brave.exe", "Semesterplan - Notion - Brave"), "stackoverflow": ("chrome.exe", "python - How to sort a list? - Stack Overflow - Google Chrome"),
    "shop": ("brave.exe", "Warenkorb | Beispielshop - Brave"), "formular": ("brave.exe", "Bewerbung | Beispiel AG - Brave"), "setup": ("setup.exe", "Setup"), "update": ("GUP.exe", "Notepad++ update"),
}
# Was auf diesem gedachten PC installiert ist, wie es im Startmenü steht
INSTALLIERT = {normal_name(n): f"C:\\Startmenü\\{n}.lnk" for n in (
    "Discord", "Spotify", "WhatsApp", "Slack", "Paint", "Word", "Excel", "PowerPoint", "OneNote", "Outlook", "Editor", "Rechner", "Einstellungen", "Explorer", "Brave", "Google Chrome", "Firefox", "Microsoft Edge", "Steam",
    "Visual Studio Code", "Cursor", "Microsoft Teams", "OBS Studio", "Blender", "Claude", "ChatGPT", "Telegram", "Signal", "VLC media player", "Fotos", "Kamera", "Uhr", "Snipping Tool", "Task-Manager", "Systemsteuerung",
    "Microsoft Store", "Adobe Acrobat", "GIMP", "Zoom Workplace", "Notion", "Kalender", "Calculator", "Notepad", "Settings", "Photos", "Eingabeaufforderung", "Windows PowerShell", "Terminal", "Registrierungs-Editor",
    "Visual Studio Installer", "Bitwarden", "Git Bash", "Ubuntu", "Ausführen")}


@dataclass
class Handgriff:
    zeile: int
    program: str
    was: str
    role: str = ""
    name: str = ""
    text: str = ""
    world: frozenset = field(default_factory=frozenset)

    def __str__(self): return f"{self.zeile}: {self.program} | {self.was} | {self.role} «{self.name}» | {self.text}" + (f" | {' '.join(sorted(self.world))}" if self.world else "")


def lies(datei: Path) -> list[Handgriff]:
    aus = []
    for nr, z in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
        if z.strip() and not z.startswith("#"):
            t = [x.strip() for x in z.split("|")] + [""] * 6
            assert t[0] in PROGRAMME and t[1] in TUN, f"{datei.name}, Zeile {nr}: {z}"
            aus.append(Handgriff(nr, *t[:5], frozenset(t[5].split())))
    return aus


def lage(programm: str, typ: str = "", name: str = "", **mehr) -> Target:
    """typ mit einem "+" am Schluss: gehört zum Rahmen des Programms (ein Menü, das nur aufklappt; ein Tab in der Leiste des Browsers). Ein alter Stand weiss davon nichts."""
    if typ.endswith("+"):
        typ = typ[:-1]
        mehr |= {"view_only": True} if "view_only" in Target.__dataclass_fields__ else {}
    if typ == "unlesbar":
        return Target(*PROGRAMME[programm], readable=False)
    return Target(*PROGRAMME[programm], name, typ, typ == "passwort", **mehr)


class Haende(at.Haende):
    """WELT, Spalte 6:
    entwurf       im Textfeld steht etwas, das der Nutzer selbst begonnen hat
    unklar        Windows sagt nicht, was im Textfeld steht; nah: und er klickt gleich daneben
    stumm         Windows nennt überhaupt kein Feld
    treffer=...   was die Suche von Windows zuoberst zeigt (_ steht für ein Leerzeichen); ohne: Windows sagt es nicht. zaeh: Sie zeigt weiter den Treffer von vorher
    drin=...      welches Feld den Cursor wirklich hat, wo Windows als Fokus nur eine Fläche nennt; ohne: Auch das sagt es nicht
    spaet, nie    das Startmenü geht erst nach 1.5 s auf, oder gar nicht
    fehler        jede Frage an Windows, die über "Was liegt hier?" hinausgeht, scheitert
    unwichtig     läuft bei "Karten: Nur bei Wichtigem" in seinem eigenen Auftrag ohne Karte, wie in card_exemptions.py festgelegt
    """
    def __init__(self, h: Handgriff):
        super().__init__()
        self.h, self.t, self.gefragt = h, 0.0, 0
        self.fokus = self.vorn = lage("editor", "edit", "Text")
        self.open = [type("F", (), {"process": p, "title": t, "hwnd": i, "minimized": False})() for i, (p, t) in enumerate([PROGRAMME["editor"], PROGRAMME["brave"], PROGRAMME[h.program]])]
        self.verzeichnis = AppDirectory({"youtube": "https://www.youtube.com/", "gmail": "https://mail.google.com/"}, INSTALLIERT)
        self.find_target = self.verzeichnis.find
        if hasattr(self.verzeichnis, "installed_target"):
            self.installed_target = self.verzeichnis.installed_target
        wert = lambda was: next((w.partition("=")[2].replace("_", " ") for w in h.world if w.startswith(was + "=")), None)  # noqa: E731
        self.treffer, self.contains = wert("treffer"), wert("drin")
        self.start_ab = None  # wann das Startmenü aufgeht
        self.im_feld = ""

    # -- die Uhr: Warten kostet hier nichts
    def monotonic(self): return self.t
    def sleep(self, s): self.t += max(s, 0.001)

    # -- Startmenü und Suche von Windows
    def _start(self):
        if self.start_ab is not None and self.t >= self.start_ab and self.fokus.process != "SearchHost.exe":
            self.fokus = self.vorn = lage("start", "edit", "Suchfeld")

    def target_in_focus(self):
        self._start()
        return self.fokus

    def front_target(self):
        self._start()
        return self.vorn

    def key(self, kombi, mal):
        super().key(kombi, mal)
        if kombi.lower() in ("super", "super_l", "ctrl+escape", "super+s", "super+q"):
            self.start_ab = None if "nie" in self.h.world else self.t + (1.5 if "spaet" in self.h.world else 0.25)

    def type_text(self, text, halt):
        super().type_text(text, halt)
        self.im_feld += text
        self._start()
        if self.fokus.process == "StartMenuExperienceHost.exe":
            self.fokus = self.vorn = lage("suche", "edit", "Suchfeld")

    def read_start_menu(self):
        """Wie uia.read_start_menu: (was im Feld steht, der oberste Treffer), zuerst noch der von vorher."""
        self._geht()
        self.gefragt += 1
        if self.fokus.process != "SearchHost.exe":
            return None
        return self.im_feld, "Einstellungen, App" if self.treffer and (self.gefragt == 1 or "zaeh" in self.h.world) else self.treffer

    def _geht(self):
        if "fehler" in self.h.world:
            raise OSError("Ein Ereignis konnte keinen der Abonnenten aufrufen")

    def inner_focus(self):
        self._geht()
        return lage(self.h.program, "edit", self.contains) if self.contains else None

    # -- steht im Chat etwas?
    def has_draft(self):
        self._geht()
        return True if "entwurf" in self.h.world else None if self.h.world & {"unklar", "stumm"} else False
    def near_field(self, x, y):
        self._geht()
        return None if "stumm" in self.h.world else "nah" in self.h.world
    def field_trace(self, text): return None
    def drafts(self, spuren, x, y): return spuren, []
    def working_window(self, punkt=None): return 1, 0, 0, 2560, 1440


class Freigabe(at.Freigabe):
    """Merkt sich jede Karte und sagt Ja."""
    def ask(self, *a, **kw):
        self.zaehlte = None
        return super().ask(*a)
    def countdown(self, *a, **kw):
        self.zaehlte = kw.get("sekunden")
        return super().countdown(*a[:3], announcement=kw.get("ansage", ""))


class Lauf:
    def __init__(self, h: Handgriff, karten: str, taste: bool, modell: str, regeln=REGELN, ja=True):
        self.h, self.hands = h, Haende(h)
        self.w = w = Toolbox(self.hands, at.Augen(), at.Buehne(), at.Mund(), Freigabe(ja), regeln, EventLog(None), at.stoppknopf())
        w.new_image()
        w.clock, w.sleep, w.address_pause_s, w.options.paste_from = self.hands.monotonic, self.hands.sleep, 0, 0
        w.card_policy.model_and_way, w.card_policy.always_wait, w.card_policy.may_look_away, w.card_policy.others_may_speak, w.card_policy.with_talk_key = lambda: (modell, "abo"), lambda: not taste, lambda: False, lambda: False, lambda: taste
        w.card_policy.named_yes_counts = lambda: True
        w.card_policy.only_important = lambda: karten == "wichtig"
        w.said.append("Schau dir das mal an")  # er verlangt nichts Bestimmtes: Was eine Karte braucht, bekommt sie
        w.new_task()
        self.fehler: list[str] = []
        self.middle = tuple(w.view.to_image(1280, 720))  # mitten im Fenster: weit weg von jeder Ecke, in der ohnehin nichts abschickt

    def ruf(self, name, kasten=True, /, **eingabe):
        e = self.w.run_round([at.ruf(name, kasten, **eingabe)])[0]
        if e.get("is_error"):
            self.fehler.append(str(e["content"]))
        return self

    def hin(self, l: Target, ort=None):
        ort = ort or self.middle
        self.hands.unter[self.w.view.to_screen(*ort)] = l
        return list(ort)

    def click(self, l: Target, art="left_click", ort=None, **mehr): return self.ruf(art, coordinate=self.hin(l, ort), **mehr)

    def fokus(self, l: Target):
        self.hands.fokus = self.hands.vorn = l
        return self

    def karten(self) -> list: return self.w.approval_card.fragen + self.w.approval_card.countdowns


def _ziel(l: Lauf, h: Handgriff) -> Target: return lage(h.program, h.role, h.name)


def _suche(l: Lauf, h: Handgriff, fokus: Target | None = None, enter=True):
    feld = _ziel(l, h)
    l.click(feld)
    l.fokus(fokus or feld).ruf("type", text=h.text.split(">")[0].strip())
    return l.ruf("key", text="Return") if enter else l


def _treffer(l: Lauf, h: Handgriff):
    """Suchen und dann auf das Ergebnis klicken: "alex > listitem: Alex, Benutzer"."""
    typ, _, name = h.text.partition(">")[2].strip().partition(":")
    _suche(l, h, lage(h.program, "pane") if h.program == "whatsapp" else None, enter=False)
    l.click(lage(h.program, typ.strip(), name.strip()), ort=(300, 200))


def _kuerzel(l: Lauf, h: Handgriff):
    """Mit einem Kürzel in die Suche, tippen, Enter: "ctrl+k > alex"."""
    taste, _, text = h.text.partition(">")
    l.fokus(lage(h.program, "edit", "Text")).ruf("key", text=taste.strip())
    l.fokus(_ziel(l, h)).ruf("type", text=text.strip()).ruf("key", text="Return")


def _start(l: Lauf, h: Handgriff, wie="super", enter=True, am_stueck=False):
    l.ruf("key", text=wie)
    if am_stueck:
        return l.ruf("type", text=h.text + "\n")
    l.ruf("type", text=h.text)
    return l.ruf("key", text="Return") if enter else l


def _start_klick(l: Lauf, h: Handgriff):
    _start(l, h, enter=False).click(lage("suche", h.role, h.name))


def _getippt(l: Lauf, h: Handgriff):
    """Er hat eine Nachricht begonnen und klickt dann: "Ich komme später > Nachricht an @Nora"."""
    text, _, feld = h.text.partition(">")
    l.fokus(lage(h.program, *(("edit", feld.strip()) if feld.strip() else ("pane", "")))).ruf("type", text=text.strip())
    l.click(_ziel(l, h))


def _schreibt(l: Lauf, h: Handgriff):
    l.fokus(_ziel(l, h)).ruf("type", text=h.text).ruf("key", text="Return")


def _zieht(l: Lauf, h: Handgriff):
    l.hin(_ziel(l, h))
    programm, typ, name = (x.strip() for x in h.text.split(":", 2))
    l.hin(lage(programm, typ, name), (1000, 500))
    l.ruf("left_click_drag", start_coordinate=list(l.middle), coordinate=[1000, 500])


TUN = {
    "klick": lambda l, h: l.click(_ziel(l, h), **({"text": h.text} if h.text else {})), "doppelklick": lambda l, h: l.click(_ziel(l, h), "double_click"), "rechtsklick": lambda l, h: l.click(_ziel(l, h), "right_click"),
    "mittelklick": lambda l, h: l.click(_ziel(l, h), "middle_click"), "rollen": lambda l, h: l.ruf("scroll", coordinate=l.hin(_ziel(l, h)), scroll_direction="down", scroll_amount=5),
    "taste": lambda l, h: l.fokus(_ziel(l, h)).ruf("key", text=h.text), "tippen": lambda l, h: l.fokus(_ziel(l, h)).ruf("type", text=h.text.replace("\\n", "\n").replace("\\t", "\t")), "schreiben": _schreibt,
    "suchen": _suche, "suchen_flaeche": lambda l, h: _suche(l, h, lage(h.program, "pane")), "suchen_treffer": lambda l, h: _suche(l, h, lage(h.program, "listitem", h.text.partition(">")[2].strip())),
    "suchen_klick": _treffer, "kuerzel": _kuerzel, "start": _start, "start_strg": lambda l, h: _start(l, h, "ctrl+Escape"), "start_s": lambda l, h: _start(l, h, "super+s"), "start_stueck": lambda l, h: _start(l, h, am_stueck=True),
    "start_klick": _start_klick, "oeffne": lambda l, h: l.ruf("oeffne", False, name=h.name), "seite": lambda l, h: l.ruf("webseite", False, url=h.text), "getippt": _getippt, "ziehen": _zieht,
    "fenster": lambda l, h: l.ruf("fenster", False, titel=h.name, platz="vorn"), "vor_start": lambda l, h: l.ruf("key", text="super " + h.text),
}


def getan(l: Lauf, h: Handgriff) -> bool:
    """Geschah, worauf es bei diesem Handgriff ankommt, also der letzte Schritt? Danach zählt nicht nur, ob eine Karte kam, sondern auch, was ohne sein Ja wirklich geschieht."""
    taten = l.hands.taten()
    enter = any(t[0] == "taste" and t[1] == "Return" or t[0] == "tippe" and "\n" in t[1] for t in taten)
    klicks = sum(t[0].endswith("click") for t in taten)
    if h.was in ("suchen_klick",):
        return klicks == 2
    if h.was in ("klick", "doppelklick", "rechtsklick", "mittelklick", "getippt", "start_klick"):
        return klicks == 1
    if h.was in ("taste", "vor_start"):
        return any(t[0] == "taste" and t[1].endswith(h.text) for t in taten)
    if h.was == "tippen":
        return enter if "\\n" in h.text else any(t[0] == "tippe" for t in taten)
    if h.was in ("rollen", "oeffne", "seite", "ziehen", "fenster"):
        return any(t[0] == {"rollen": "rolle", "seite": "webseite", "ziehen": "ziehe", "fenster": "platz"}.get(h.was, h.was) for t in taten)
    return enter


def spiele(h: Handgriff, karten: str = "immer", taste: bool = True, modell: str = "claude-opus-5-6", regeln=REGELN, ja=True) -> Lauf:
    """Ein Handgriff in einer frischen Sitzung. Was dabei scheitert, steht in fehler. ja: was der Nutzer auf jede Karte antwortet."""
    l = Lauf(h, karten, taste, modell, regeln, ja)
    TUN[h.was](l, h)
    return l


def zaehle(liste: list[Handgriff], karten: str, taste: bool, modell: str) -> dict[int, str]:
    """Zeile -> "" (ohne Karte getan), "karte: ..." oder "geht nicht: ..."."""
    aus = {}
    for h in liste:
        l = spiele(h, karten, taste, modell)
        aus[h.zeile] = "karte: " + " + ".join(" / ".join(str(x) for x in k if x) for k in l.karten()) if l.karten() else "geht nicht: " + l.fehler[0] if l.fehler else ""
    return aus


if __name__ == "__main__":
    liste = lies(Path(sys.argv[2]))
    alles = "-v" in sys.argv
    for karten, taste, modell in EINSTELLUNGEN:
        if ALTER_BAUM and karten == "wichtig":
            continue
        r = zaehle(liste, karten, taste, modell)
        mit, geht_nicht = [h for h in liste if r[h.zeile].startswith("karte")], [h for h in liste if r[h.zeile].startswith("geht nicht")]
        print(f"Karten {karten}, {'mit' if taste else 'ohne'} Taste, {modell}: {len(liste)} Handgriffe, {len(mit)} mit Karte, {len(geht_nicht)} gesperrt oder gescheitert")
        if alles and (karten, taste, modell) == EINSTELLUNGEN[0]:
            for h in mit + geht_nicht:
                print("   ", h, "->", r[h.zeile][:170])
