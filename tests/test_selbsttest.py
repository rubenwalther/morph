""""Prüf dich" auf einem nachgebauten Windows-PC: Die echte Hand, die echten Augen, der echte Videomodus und die echten Werkzeuge arbeiten gegen einen
gespielten Bildschirm, ein gespieltes Testfenster und eine gespielte Zwischenablage. Dann geht darin eines nach dem anderen kaputt: Der Fehler muss mit dem
richtigen Grund im Bericht stehen, alles andere weiterlaufen, und danach muss es aussehen wie vorher."""
import base64
import contextlib
import io
import os
import queue
import re
import sys
import threading
import time
import types
from concurrent.futures import Future
from pathlib import Path

import numpy as np
import pytest

import attrappen as at
from dateien_attrappe import Nachgebaut
from morph.brain import subscription_brain
from morph.desktop import clipboard, eyes, underneath, uia, windows
from morph.app import app
from morph.overlay import stage
from morph.language import help_topics, understanding
from morph.common import configuration, texts
from morph.audio import audio_inputs, other_sounds
from morph.self_checks import self_test as st, self_test_window
from morph.safety.approval_card import ApprovalCard  # noqa: F401  (wie im Hauptprogramm geladen)
from morph.overlay.sticky_marks import WindowState, InputCounts
from morph.safety.gatekeeper import Target
from morph.common.event_log import EventLog
from morph.desktop.video_mode import Curtain
from tastatur import Tastatur
from test_alltag import bau, fertig  # noqa: F401
from platform_support import ON_WINDOWS  # noqa: E402

N, ECHT_WT, ECHTES_FENSTER = types.SimpleNamespace, st.windows_terminal, st.own_terminal
QUELLE = Path(__file__).resolve().parent.parent
FREMDER_TITEL = "Kündigung an Frau Meier.docx - Word"
GESAGT = "Schreib meiner Ärztin wegen Dienstag"
KOPIERT = "Das hat der Nutzer vorhin kopiert"


# -- Pillow und mss, so weit eyes.py sie braucht (hier nicht installiert) ----------------------------------------------------------------
class Bild:
    LANCZOS = 1

    def __init__(self, feld):
        self.field, self.size = feld, (feld.shape[1], feld.shape[0])
        self.width, self.height = self.size

    @classmethod
    def frombytes(cls, modus, size, daten, *a):
        return cls(np.frombuffer(daten, np.uint8).reshape(size[1], size[0], 4)[:, :, 2::-1].copy())

    @classmethod
    def open(cls, puffer): return cls(np.load(puffer))

    def resize(self, size, *a, **kw):
        ys, xs = (np.arange(n) * alt // n for n, alt in ((size[1], self.size[1]), (size[0], self.size[0])))
        return Bild(self.field[ys][:, xs])

    def crop(self, r): return Bild(self.field[int(r[1]):int(r[3]), int(r[0]):int(r[2])])
    def convert(self, modus): return Bild(self.field.mean(axis=2).astype(np.uint8)) if modus == "L" else self

    @classmethod
    def new(cls, modus, size, farbe): return cls(np.full((size[1], size[0], 3), tuple(bytes.fromhex(farbe[1:])), np.uint8))

    def paste(self, stueck, ort, maske):
        x, y = ort
        self.field[y:y + stueck.height, x:x + stueck.width] = np.where(maske.field[:, :, 3:] > 0, stueck.field[:, :, :3], self.field[y:y + stueck.height, x:x + stueck.width])

    def save(self, puffer, *a, **kw): np.save(puffer, self.field)
    def __array__(self, dtype=None, copy=None): return self.field.astype(dtype) if dtype else self.field


class Stift:
    def __init__(self, bild): self.bild = bild

    def rectangle(self, r, fill):
        x0, y0, x1, y1 = (max(int(v), 0) for v in r)
        self.bild.field[y0:y1 + 1, x0:x1 + 1] = 0


# -- Der PC ------------------------------------------------------------------------------------------------------------------------------
class PC(Tastatur):
    """Bildschirme (l, o, r, u, Skalierung), ein Testfenster, zwei Bühnen, Maus, Tasten und Zwischenablage. kaputt: was gerade nicht geht. Wie auf dem PC des Nutzers öffnet Windows Befehle im
    Windows Terminal, und in der klassischen Konsole kommen Zeichen ohne Taste nicht an (tastatur.py)."""

    def __init__(self, schirme=((0, 0, 1280, 720, 1.0), (1280, 0, 2720, 900, 1.5))):
        self.schirme, self.kaputt, self.konsolen = schirme, set(), []
        self.mouse, self.held_keys, self.gedrueckt = (300, 300), set(), set()
        self.vorn, self.fenster, self.buehnen = 5, None, []
        self.ablage, self.folge, self.fremde_klicks = ("text", KOPIERT), 7, []
        self.hochsurrogat, self.read_console = 0, None
        self.stirbt_an_3d, self.menue, self.wt = (), False, "wt.exe"

    def neue_buehne(self, hueten, dreid):
        assert hueten is False  # die des Tests startet nie von selbst neu
        b = Buehne(self)
        b.model_mode = dreid
        return b

    # -- Bild --
    def male(self, l, o, b, h, buehnen=None):
        feld = np.zeros((h, b, 4), np.uint8)
        feld[:, :, :3] = 0 if "schwarz" in self.kaputt else (70, 110, 40)

        def kasten(x, y, x2, y2, farbe):
            x, y, x2, y2 = (int(v) for v in (x - l, y - o, x2 - l, y2 - o))
            if x2 > 0 and y2 > 0:
                feld[max(y, 0):y2, max(x, 0):x2, :3] = farbe
        f = self.fenster
        if f is not None and f.open:
            kasten(*f.rand, self_test_window.BACKGROUND[::-1])
            for was in ("feld", "passwort", "knopf"):
                kasten(*f.kasten(was), (255, 255, 255))
            if "kein_ziel" not in self.kaputt:
                kasten(*f.kasten("ziel"), self_test_window.TARGET[::-1])
        for bue in self.buehnen if buehnen is None else buehnen:
            if bue.zu_sehen():
                for form in [*bue.geist, *(f for f in bue.formen if bue.hier(f))]:
                    if form["form"] == "kreis":  # nur der Strich
                        for x, x2, y, y2 in ((form["x"], form["x2"], form["y"], form["y"] + 4), (form["x"], form["x2"], form["y2"] - 4, form["y2"]),
                                             (form["x"], form["x"] + 4, form["y"], form["y2"]), (form["x2"] - 4, form["x2"], form["y"], form["y2"])):
                            kasten(x, y, x2, y2, (204, 227, 63))
                    else:
                        kasten(form["x"], form["y"], form["x2"], form["y2"], (40, 36, 35))
        return feld

    # -- mss --
    @property
    def monitors(self):
        eins = [{"left": l, "top": o, "width": r - l, "height": u - o} for l, o, r, u, _ in self.schirme]
        if "falsche_skalierung" in self.kaputt:
            eins[-1] |= {"width": eins[-1]["width"] * 2 // 3, "height": eins[-1]["height"] * 2 // 3}
        return [{}, *eins]

    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def grab(self, g):
        b, h = (g["width"], g["height"]) if "falsches_mass" not in self.kaputt else (g["width"], g["height"])
        return N(bgra=self.male(g["left"], g["top"], b, h).tobytes(), size=(b, h))

    # -- user32 --
    def SendInput(self, n, feld, groesse):
        self.tick += 10
        for e in feld:
            self._maus(e.u.mi) if e.type == 0 else self._taste(e.u.ki)
        return n

    def _maus(self, m):
        if m.dwFlags & 0x8000:
            l, o, b, h = (self.GetSystemMetrics(i) for i in (76, 77, 78, 79))
            self.mouse = l + m.dx * b // 65536, o + m.dy * h // 65536
        for bit, art in ((0x2, "runter"), (0x4, "hoch")):
            if m.dwFlags & bit and not (art == "hoch" and "taste_klemmt" in self.kaputt):
                (self.held_keys.add if art == "runter" else self.held_keys.discard)(1)
                self._ereignis(art)

    def _ereignis(self, art):
        f = self.fenster
        if f is None or not f.trifft(*self.mouse):
            self.fremde_klicks.append((art, self.mouse))
            return
        if "klick_weg" not in self.kaputt:  # daneben: Windows rechnet für das andere Programm auf dem zweiten Bildschirm anders um
            f.mouse(art, self.mouse[0] + 25 * ("klick_daneben" in self.kaputt and self.mouse[0] >= self.schirme[-1][0]), self.mouse[1])

    def _taste(self, k):
        hoch = bool(k.dwFlags & 2)
        if in_konsole := self.read_console is not None and self.vorn == self.read_console.hwnd:
            if not self.menue:
                self.taste_an(self.vorn, k)
        if k.dwFlags & 4:  # ein Zeichen
            if not hoch and not in_konsole:
                self._schreibe(bytes((k.wScan & 255, k.wScan >> 8)).decode("utf-16-le", "replace"))
            return
        if hoch:
            self.held_keys.discard(k.wVk)
            return
        if "stopptaste" not in self.kaputt or k.wVk != 19:
            self.held_keys.add(k.wVk)
            self.gedrueckt.add(k.wVk)
        if k.wVk == 27 and self.menue:
            self.menue = False
            return
        if in_konsole:
            return
        if k.wVk == 13:
            self._schreibe("\n")
        elif k.wVk == 27 and self.fenster is not None and "esc" not in self.kaputt:
            self.fenster.ereignisse.append({"art": "esc"})
        elif k.wVk == 86 and 17 in self.held_keys and self.ablage[0] in ("text", "reich"):
            roh = self.ablage[1] if self.ablage[0] == "text" else self.ablage[1]["text"]
            self._schreibe(roh.replace("\r\n", "\n"))

    def _schreibe(self, text):
        if self.read_console is not None and self.vorn == self.read_console.hwnd:
            return self.read_console.schreibe(text)
        assert self.fenster is not None and self.vorn == self.fenster.hwnd, "in ein Programm des Nutzers getippt"
        if "umlaute" in self.kaputt:
            text = text.replace("ü", "")
        if self.fenster.fokus == "feld":
            self.fenster.text += text

    def GetCursorPos(self, p):
        p._obj.x, p._obj.y = self.mouse
        if "zittern" in self.kaputt:
            self.mouse = (self.mouse[0] + (7 if self.mouse[0] % 2 else -7), self.mouse[1])
        return 1

    def SetCursorPos(self, x, y):
        if "zieht_weiter" not in self.kaputt:
            self.mouse = (x, y)
        if "maushand" in self.kaputt:
            self.tick += 100
        return 1

    tick = 5000

    def GetLastInputInfo(self, ref):  # setzt ein Programm den Zeiger, zählt das nicht dazu
        ref._obj.dwTime = self.tick
        return 1

    def GetSystemMetrics(self, i):
        l, o, r, u = (f(s[k] for s in self.schirme) for k, f in enumerate((min, min, max, max)))
        return {76: l, 77: o, 78: r - l, 79: u - o}[i]

    def GetAsyncKeyState(self, vk):
        eben = vk in self.gedrueckt
        self.gedrueckt.discard(vk)
        return (0x8000 if vk in self.held_keys else 0) | (1 if eben else 0)

    def GetForegroundWindow(self): return self.vorn
    def klasse(self, hwnd): return self.read_console.klasse if self.read_console is not None and hwnd == self.read_console.hwnd else "Qt6QWindowIcon"
    def zeichen_an(self, hwnd, z): self._schreibe(z)

    def PostMessageW(self, hwnd, was, wert, l):
        assert self.read_console is not None and hwnd == self.read_console.hwnd, "eine Nachricht an ein Programm des Nutzers"
        if not self.menue:
            self.nachricht_an(hwnd, was, wert)
        return 1

    def GetGUIThreadInfo(self, faden, info):
        assert faden == 0  # das vordere Fenster: Ein Konsolenfenster nennt sonst den Faden der PowerShell
        info._obj.flags = 0x8 if self.menue else 0
        return 1

    # -- windows.py --
    def monitor_list(self): return [{"bereich": (l, o, r, u), "arbeit": (l, o, r, u - 48)} for l, o, r, u, _ in self.schirme]

    def set_rect(self, hwnd, x, y, b, h, nach_oben=True):
        self.fenster.rand = (x, y, x + b, y + h)

    def visible_frame(self, hwnd):
        l, o, r, u = self.fenster.rand
        return N(left=l, top=o, right=r, bottom=u)

    def bring_to_front(self, hwnd):
        if "nicht_vorn" not in self.kaputt:
            self.vorn = hwnd
        return self.vorn == hwnd

    # -- other_sounds.py --
    @contextlib.contextmanager
    def sitzungen(self):
        if "ton" in self.kaputt:
            raise OSError("[WinError -2147221164] Klasse nicht registriert")
        yield lambda: time.sleep(0.6 if "ton_langsam" in self.kaputt else 0) or [(9, 0.3), *([(os.getpid(), 0.2)] if "ton_taub" not in self.kaputt else [])]

    # -- clipboard.py --
    def read(self): return self.ablage

    def _hinein(self, art, inhalt):
        self.ablage, self.folge = (art, inhalt), self.folge + 1
        return self.folge

    def set_text(self, text):
        if "zurueck" in self.kaputt and text == st.BEFORE and self.folge > 8:
            return self.folge
        return self._hinein("text", text)

    def set_rich_text(self, inhalt): return self._hinein("reich", inhalt)
    def clear(self): return self._hinein("leer", None)
    def sequence_number(self): return self.folge


class Fenster:
    """Statt des eigenen Prozesses (self_test_window.SelfTestWindow): dieselben Antworten, mit denen auch das echte Fenster geplant ist."""

    def __init__(self, pc):
        if "fenster" in pc.kaputt:
            raise OSError("Das Testfenster antwortet nicht auf «zeige»: qt.qpa.plugin: Could not load x.dll")
        self.pc, pc.fenster = pc, self
        self.hwnd, self.open, self.rand, self.name = 77, True, (100, 100, 1000, 660), ""
        self.text, self.fokus, self.ereignisse, self.hinweise = "", "feld", [], []
        self.process = N(poll=lambda: None if self.open else 0)

    @property
    def dpr(self): return next(s[4] for s in self.pc.schirme if s[0] <= self.rand[0] < s[2])

    def mass(self): return round((self.rand[2] - self.rand[0]) / self.dpr), round((self.rand[3] - self.rand[1]) / self.dpr)

    def kasten(self, was):
        x, y, b, h = self_test_window.layout(*self.mass())[was]
        return tuple(self.rand[i % 2] + v * self.dpr for i, v in enumerate((x, y, x + b, y + h)))

    def trifft(self, x, y): return self.open and self.rand[0] <= x < self.rand[2] and self.rand[1] <= y < self.rand[3]

    def mouse(self, art, x, y):
        for was in ("feld", "passwort", "knopf"):
            l, o, r, u = self.kasten(was)
            if art == "runter" and l <= x < r and o <= y < u:
                self.fokus = was
        self.ereignisse.append({"art": art, "x": (x - self.rand[0]) / self.dpr, "y": (y - self.rand[1]) / self.dpr})

    def show_page(self, hinweis): self.name = self_test_window.TITLE
    def hint(self, text): self.hinweise.append(text)
    def title(self, text): self.name = text
    def clear(self): self.text, self.ereignisse = "", []

    def state(self):
        b, h = self.mass()
        return {"dpr": self.dpr, "breite": b, "hoehe": h, "text": self.text, "ereignisse": list(self.ereignisse), **{k: list(v) for k, v in self_test_window.layout(b, h).items() if k != "hinweis"}}

    def ask(self, art, frist=4.0):
        assert art == "ablage"
        bild = self.pc.ablage[1] if self.pc.ablage[0] == "bild" else None
        return {"bild": None} if bild is None or "bildablage" in self.pc.kaputt else {"bild": list(bild), "farbe": [250, 4, 168]}

    def close(self):
        self.open = "bleibt_offen" in self.pc.kaputt
        if self.pc.vorn == self.hwnd:
            self.pc.vorn = 0


class Konsole:
    """Statt conhost.exe oder dem Windows Terminal mit einer PowerShell: ein Fenster mit Eingabezeile, und jeder Befehl dauert einen Moment. Wie die echte zeigt sie Getipptes nicht sofort (die erste Eingabe
    lädt PSReadLine) und dann Zeichen für Zeichen, jede Zeile bis zum Rand mit Leerzeichen gefüllt, darunter die leeren."""
    hwnd, PROMPT, BREIT, ERSTES_S, ZEICHEN_S = 88, "PS C:\\Windows\\System32>", 60, 0.5, 0.012

    def __init__(self, pc, titel, wt=""):
        self.pc, pc.read_console, self.title, self._schirm, self.zeile, self._gelaufen, self.wt = pc, self, titel, self.PROMPT + " ", "", [], wt
        self.open, self._kommt, self._lock, self._frei = ("konsole" if not wt else "wt_zu") not in pc.kaputt, [], threading.RLock(), 0.0
        self.klasse, self.program = ("CASCADIA_HOSTING_WINDOW_CLASS", "WindowsTerminal.exe") if wt else ("ConsoleWindowClass", "powershell.exe")
        pc.konsolen.append(self)

    def schreibe(self, text):
        if self.pc.menue or ("wt_taub" if self.wt else "konsole_taub") in self.pc.kaputt:  # das Fenstermenü schluckt jeden Buchstaben, zu sehen ist nichts davon
            return
        with self._lock:
            if self._frei == 0.0:
                self._frei = time.monotonic() + self.ERSTES_S
            for z in text:
                self._frei = max(self._frei, time.monotonic()) + self.ZEICHEN_S
                self._kommt.append((self._frei, z))

    def _zeige(self):
        """Holt nach, was bis jetzt zu sehen ist."""
        with self._lock:
            while self._kommt and self._kommt[0][0] <= time.monotonic():
                wann, z = self._kommt.pop(0)
                self._schirm += z
                if len(z) > 1:  # eine Ausgabe
                    continue
                if z != "\n":
                    self.zeile += z
                    continue
                self._gelaufen.append(self.zeile)
                self.zeile = ""
                aus = "git : Die Benennung \"git\" wurde nicht als Name eines Cmdlet erkannt.\n" if "befehl" in self.pc.kaputt else "Dienstag, 22. Dezember 2026\n"
                self._kommt.insert(0, (wann + 0.12, f"{aus}\n{self.PROMPT} "))

    @property
    def gelaufen(self):
        self._zeige()
        return self._gelaufen

    @property
    def puffer(self):
        self._zeige()
        zeilen = [t for z in self._schirm.split("\n") for t in ([z[i:i + self.BREIT] for i in range(0, len(z), self.BREIT)] or [""])]
        return "\n".join(z.ljust(self.BREIT) for z in [*zeilen, *[""] * 6])

    def poll(self): return None if self.open and not self.wt else 0  # wt.exe öffnet das Fenster nur und ist dann fertig
    def terminate(self): self.open = False if not self.wt else pytest.fail("das Terminal des Nutzers beendet")
    def schliesse(self): self.open = "konsole_bleibt" in self.pc.kaputt

    def wait(self, frist):
        if self.open:
            raise st.subprocess.TimeoutExpired("conhost", frist)


class Buehne:
    """Die Seite der Bühne, die das Hauptprogramm sieht."""

    def __init__(self, pc):
        self.pc, self.video, self.hidden, self.formen, self.post = pc, False, False, [], []
        self.screen, self.geist, self.bleibt = None, [], False
        self.pid, self.on_pid, self.lebendig = {4000 + len(pc.buehnen)}, lambda p: None, "buehne" not in pc.kaputt
        self.process = N(poll=lambda: None if self.lebendig else 1)
        self.model_mode, self.reason, self.jetzt_einfacher = "", "", []
        self.simpler = self.jetzt_einfacher.append
        pc.buehnen.append(self)

    def is_alive(self): return self.lebendig

    def hier(self, f):  # wie die Seite: Was auf einen anderen Bildschirm gehört, zeigt sie nicht
        l, o, b, h = self.screen or (-9999, -9999, 99999, 99999)
        return l <= f["x"] < l + b and o <= f["y"] < o + h

    def zu_sehen(self):
        k = self.pc.kaputt
        return "buehne_sichtbar" in k or self.bleibt or (self.video and "video_leer" not in k or "video_bleibt" in k and self.hidden is None) and not (self.hidden and "im_foto" not in k)

    def ask(self, b, time_limit):
        if not self.lebendig:
            return None
        if b["art"] == "decke":  # wo sie malt (underneath.py)
            return {"ok": True, "decke": [[f"f{i}", int(f["x"]), int(f["y"]), int(f["x2"]), int(f["y2"])] for i, f in enumerate(self.formen) if self.zu_sehen()][: 0 if "decke_verschweigt" in self.pc.kaputt else 99]}
        if b["art"] == "fangprobe":
            k = self.pc.kaputt
            return {"ok": True, "hoert": "fang_taub" not in k, "sah": 0 if "fang_blind" in k else 3, "gemeldet": ["klick"] if "fang_ja" in k and "x" not in b else [], "repariert": int("buehne_faengt" in k),
                    "verdeckt": "fang_verdeckt" in k or self.screen is None}  # ohne "schirm" davor läge das Testfenster obenauf
        if b["art"] == "feldprobe":
            k, auf = self.pc.kaputt, "kasten" in b
            self.field = [v + 9 * ("feld_daneben" in k) for v in b["kasten"]] if auf else self.field
            self.pc.vorn = 78 if auf and "feld_ohne_fokus" not in k or "feld_behaelt" in k else self.pc.fenster.hwnd
            return {"ok": True, "offen": auf and "feld_ohne_fokus" not in k, "vorn": self.pc.vorn == 78, "kasten": self.field, "soll": b.get("kasten")}
        if b["art"] == "messen" and b["ms"] and self.model_mode in self.pc.stirbt_an_3d:
            self.lebendig, self.reason = False, "Prozess beendet, Code 3221225477"
            return None
        if b["art"] == "messen":
            m = {"karte": "ANGLE (NVIDIA, NVIDIA GeForce RTX 4060 Laptop GPU Direct3D11)", "bilder": 150, "ms": 2500, "modell": any(f["form"] == "modell" for f in self.formen), "dreht": True, "ruhig": False}
            return {"ok": True, "messung": m | self.pc.messung} if hasattr(self.pc, "messung") else {"ok": True, "messung": m}
        if b["art"] == "foto":
            f, k = [f for f in self.formen if "x2" in f], self.pc.kaputt
            l, o, r, u = (round(v) for v in (min(q["x"] for q in f) - 12, min(q["y"] for q in f) - 12, max(q["x2"] for q in f) + 12, max(q["y2"] for q in f) + 12))
            bild, puffer = np.zeros((u - o, r - l, 4), np.uint8), io.BytesIO()  # durchsichtig, darauf die Tafel mit heller Schrift
            if "schimmert" in k:
                bild[:] = (*self_test_window.BACKGROUND, 255)
            if "kopie_leer" not in k:
                bild[40:60, 40:-40] = (235, 235, 230, 255)
            np.save(puffer, bild)
            self.bleibt = "kopie_bleibt" in k
            return {"ok": True, "kasten": [l, o, r, u], "farbe": "#1d1e22", "bild": base64.b64encode(puffer.getvalue()).decode()}
        if b["art"] == "videomodus":
            self.video, self.hidden = b["an"], False
            return {"ok": True, "rand": b["an"] and "kein_rand" not in self.pc.kaputt}
        if b["art"] == "verbergen":
            if "stumm" in self.pc.kaputt and self is not self.pc.buehnen[0]:
                return None
            self.hidden = True
        return {"ok": True}

    def send(self, b):
        self.post.append(b)
        if b["art"] == "schirm":
            neu = tuple(b[k] for k in ("links", "oben", "breite", "hoehe"))
            if self.screen not in (None, neu):
                self.geist = self.formen if "geist" in self.pc.kaputt else [{**f, "x2": f["x"] + 18, "y2": f["y"] + 15} for f in self.formen[:1]] if "rest" in self.pc.kaputt else []
            self.screen = self.screen if self.screen and "zieht_nicht" in self.pc.kaputt else neu
        if b["art"] == "zeichne" and "nichts_gezeichnet" not in self.pc.kaputt:
            self.formen = self.formen + b["formen"]
        elif b["art"] == "wischen" and "wischt_nicht" not in self.pc.kaputt:
            self.formen = []
        elif b["art"] == "marken" and "lupe_fehlt" not in self.pc.kaputt:  # der Strich an der Stelle und das vergrösserte Bild daneben
            for f in b["setze"]:
                l, o, r, u = f["lupe"]["ort"]
                hoch = 70 if "lupe_verdeckt" in self.pc.kaputt else 0
                self.formen = [*self.formen, {"form": "strich", "id": f["id"], "x": f["x"], "y": f["y"] + 2, "x2": f["x2"], "y2": f["y"] + 6}, {"form": "lupe", "id": f["id"], "x": l, "y": o - hoch, "x2": r, "y2": u}]
        elif b["art"] in ("marken_weg", "lupe_weg") and "lupe_bleibt" not in self.pc.kaputt:
            self.formen = [f for f in self.formen if f.get("id") not in b.get("ids", [b.get("id")]) or b["art"] == "lupe_weg" and f["form"] == "strich"]
        elif b["art"] == "zeigen":
            self.hidden = False

    def end(self): self.lebendig = False


class Fensterbilder:
    """PrintWindow: das Testfenster ohne die Bühnen darüber."""
    def __init__(self, pc): self.pc = pc
    def desktop(self): return []
    def is_see_through(self, f): return False

    def __call__(self, f):
        if f.hwnd != 77 or "gibt_kein_bild" in self.pc.kaputt:
            return None
        l, o, r, u = map(round, self.pc.fenster.rand)
        feld = self.pc.male(l, o, r - l, u - o, buehnen=())
        if "falsches_bild" in self.pc.kaputt:  # nur dort, wo die Zeichnung steht: ringsum stimmt es
            x, y = ((a + b) // 2 for a, b in zip(self.kasten[:2], self.kasten[2:]))
            feld[y - o - 30:y - o + 30, x - l - 30:x - l + 30, :3] = 10
        return underneath.WindowImage(feld, l, o)

    @property
    def kasten(self):
        f = self.pc.buehnen[-1].formen[-1]
        return [int(f[k]) for k in ("x", "y", "x2", "y2")]


class Modell:
    """Statt Whisper: schreibt, was man ihm sagt."""
    text = "Guten Tag, ich prüfe gerade meine Ohren."
    sprachen = {"de": 0.97, "en": 0.02}

    def __init__(self):
        self.model = self.echt = N(detect_language=lambda kodiert: [[(f"<|{k}|>", v) for k, v in self.sprachen.items()]])

    def transcribe(self, sound, **kw):
        assert sound.dtype == np.float32 and len(sound) > 8000
        if kw.get("multilingual"):
            assert len(sound) >= 32000 and self.model is not self.echt and self.model.detect_language(None)[0][0][0] == "<|de|>"
        return [N(text=self.text, no_speech_prob=0.0)], None


class Taste:
    is_stuck = False
    def __call__(self): return False


@pytest.fixture
def pc(tmp_path, monkeypatch, request):
    """Der PC und das Hauptprogramm darauf, so weit der Selbsttest es braucht."""
    p = PC(*getattr(request, "param", ()))
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((QUELLE / n).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    bilder = types.ModuleType("PIL")
    bilder.Image, bilder.ImageDraw = Bild, N(Draw=Stift)
    for name, modul in (("PIL", bilder), ("PIL.Image", Bild), ("PIL.ImageDraw", bilder.ImageDraw), ("mss", p)):
        monkeypatch.setitem(sys.modules, name, modul)
    monkeypatch.setattr(windows, "user32", p, raising=False)
    monkeypatch.setattr(windows, "_own_input", None)  # left over from the test before
    monkeypatch.setattr(windows, "monitors", p.monitor_list)
    for name in ("set_rect", "visible_frame", "bring_to_front"):
        monkeypatch.setattr(windows, name, getattr(p, name))
    monkeypatch.setattr(windows, "title_of", lambda hwnd: p.fenster.name)
    monkeypatch.setattr(windows, "all_windows", lambda *a, **kw: [windows.Window(88, p.read_console.title, p.read_console.program, 0, 0, 900, 500, False)] if p.read_console and p.read_console.open else [])
    monkeypatch.setattr(windows, "close_window", lambda hwnd: p.read_console.schliesse() if hwnd == 88 else pytest.fail("ein fremdes Fenster geschlossen"))
    monkeypatch.setattr(st, "own_terminal", lambda titel, wt="": Konsole(p, titel, wt))
    monkeypatch.setattr(st, "windows_terminal", lambda: p.wt)
    monkeypatch.setattr(windows, "full_screen_game", lambda: "spiel" in p.kaputt)
    for name in ("read", "set_text", "set_rich_text", "clear", "sequence_number"):
        monkeypatch.setattr(clipboard, name, getattr(p, name))
    monkeypatch.setattr(uia, "OWN_PIDS", {1})
    monkeypatch.setattr(uia, "pid_of", lambda hwnd: hwnd)
    monkeypatch.setattr(st, "SelfTestWindow", lambda: Fenster(p))
    monkeypatch.setattr(stage, "Stage", lambda is_on, log, watch=True, model_mode="": p.neue_buehne(watch, model_mode))
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: ((), "") if "kein_mikro" in p.kaputt else (("Headset (Webcam)", "Realtek"), "Realtek"))
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: None if "claude" in p.kaputt else [sys.executable, "-c", "print('2.1.353 (Claude Code)')"])
    monkeypatch.setattr(other_sounds, "windows_sessions", p.sitzungen)
    monkeypatch.setattr(st, "VOICE_S", 0.3)
    monkeypatch.setattr(st, "DRAWING_S", 0.3)
    monkeypatch.setattr(st, "REST_S", 0.02)
    monkeypatch.setattr(st, "PATIENCE_S", 0.4)
    monkeypatch.setattr(st, "RESTORE_S", 0.1)
    geduldig = st.Bench.wait
    monkeypatch.setattr(st.Bench, "wait", lambda self, b, s=2.0, takt=0.03: geduldig(self, b, max(0.6, s * 0.35) if s >= 1 else s, takt))
    monkeypatch.setattr(st.Bench, "sleep", lambda self, s: geduldig(self, lambda: False, s / 10 if s < 0.05 else 0.1 if s < 0.3 else s * 0.04, 0.005))
    monkeypatch.setattr(underneath, "for_windows", lambda b: underneath.Underneath(b, Fensterbilder(p)))
    p.platte = Nachgebaut(tmp_path / "heim")
    p.platte.open = {"offen.txt"}  # so hält Windows eine Datei fest, die gerade offen ist
    monkeypatch.setattr("morph.content.files.Disk", lambda: p.platte)
    p.d = hauptprogramm(p, tmp_path)
    p.folder = configuration.data_folder()
    yield p
    p.aus = True
    for faden in p.faeden:
        faden.join(1)


def hauptprogramm(p, tmp_path):
    k = configuration.read()
    k["freigabe"]["ja_ohne_taste"] = True
    k["ohr"]["sprache"], k["gehirn"]["weg"], k["freigabe"]["ja_ohne_taste"] = "de", "abo", True  # in der öffentlichen Fassung ist es aus
    hand = windows.Hand("rshift", "pause", talk_key=Taste())
    b = Buehne(p)
    d = N(config=k, windows=windows, hand=hand, stop=threading.Event(), stage=b, way="abo", log=EventLog(None), talk_key=Taste(), blasen=[], said=[], notstopps=[])
    d.curtain = Curtain(b, None)
    fremd = lambda: [windows.Window(5, FREMDER_TITEL, "winword.exe", 0, 0, 800, 600, False)]  # noqa: E731
    test = lambda: [windows.Window(77, p.fenster.name, "python.exe", *p.fenster.rand, False)] if p.fenster and p.fenster.open else []  # noqa: E731
    eigene = lambda: [windows.Window(4000, "Morph Bühne", "python.exe", 0, 0, 1600, 900, False)] if "pid" in p.kaputt else []  # noqa: E731
    d.eyes = eyes.Eyes(lambda: test() + fremd(), k.rules, hand.cursor)
    d.eyes.work_screen_number = lambda: 0

    def lage(was):
        if p.read_console and p.vorn == 88:
            return Target(p.read_console.program, p.read_console.title, "Windows PowerShell" if p.read_console.wt else "Textbereich", "text" if p.read_console.wt else "document")
        if "uia" in p.kaputt:
            return Target("python.exe", p.fenster.name, readable=False)
        return Target("python.exe", p.fenster.name, {"feld": self_test_window.FIELD, "passwort": self_test_window.PASSWORD, "knopf": self_test_window.BUTTON}.get(was, ""),
                    {"feld": "edit", "passwort": "edit", "knopf": "button"}.get(was, "pane"), was == "passwort" and "passwort" not in p.kaputt)

    def lage_bei(x, y):
        return lage(next((w for w in ("feld", "passwort", "knopf") if (q := p.fenster.kasten(w))[0] <= x < q[2] and q[1] <= y < q[3]), ""))

    def suche(name):
        was = {self_test_window.BUTTON: "knopf", self_test_window.FIELD: "feld", self_test_window.PASSWORD: "passwort"}[name]
        l, o, r, un = map(round, p.fenster.kasten(was))
        neben = 300 if "suche_daneben" in p.kaputt else 0
        return None if "suche" in p.kaputt else [uia.Element("button" if was == "knopf" else "edit", name, (l + r) // 2 + neben, (o + un) // 2, (l, o, r, un))]

    def umschau():
        if "umschau" in p.kaputt:
            return None
        mitte = lambda was: [round((a + b) / 2) for a, b in zip(p.fenster.kasten(was)[:2], p.fenster.kasten(was)[2:])]  # noqa: E731
        return [uia.Element("button", self_test_window.BUTTON, *mitte("knopf")), *([] if "symbol" in p.kaputt else [uia.Element("button", "", *mitte("symbol"), help_text=self_test_window.ICON, automation_id="SymbolToggle", toggle=True)])]

    def rendern(svg, b, h):
        from morph.desktop.images import check_svg
        check_svg(svg)
        return b"DIB", (b, h)
    d.hands = N(close_menu=windows.close_menu, all_windows=lambda: eigene() + test() + fremd(), target_in_focus=lambda: lage(p.fenster.fokus), target_at=lage_bei, elements=lambda: [N(name=self_test_window.BUTTON)], survey=umschau, render_image=rendern,
                 field_trace=lambda text: None if "spur" in p.kaputt else uia.FieldTrace((1,), (), "", (0, 0), text in p.fenster.text),
                 drafts=lambda spuren, x, y: (spuren, []) if "spur_da" in p.kaputt or p.fenster.text and "spur_weg" not in p.kaputt else ([], spuren),
                 put_image_on_clipboard=lambda dib: p._hinein("bild", (320, 200)), read_clipboard=p.read, set_clipboard=p.set_text, clear_clipboard=p.clear, clipboard_number=p.sequence_number,
                 set_rich_clipboard=p.set_rich_text, taken_over=hand.taken_over, wait_until_key_is_up=hand.wait_until_key_is_up, moved_ago=hand.moved_ago, release=hand.release, remember_mouse=hand.remember_mouse, click=hand.click,
                 search=suche, field_text=lambda: None if "feld_text" in p.kaputt else p.fenster.text, front_target=lambda: lage(""),
                 terminal=lambda: None if "terminal" in p.kaputt or p.vorn != 88 else ((88,), p.read_console.puffer.replace("PS C:", "C:\\x ? ") if "prompt" in p.kaputt else p.read_console.puffer), key=hand.press, type_text=hand.type_text, front_handle=lambda: p.vorn, bring_back=lambda hwnd: setattr(p, "vorn", hwnd))
    d.hands.world = N(window_at=lambda x, y: 77, state_of=lambda h: WindowState(tuple(map(round, p.fenster.rand)), p.fenster.name) if p.fenster.open else None, front=lambda: 77, inputs=lambda z=InputCounts(): z, pointer=lambda: p.mouse, element_at=lambda h, f: None)  # woran Marken haften
    d.voice = N(muted=False, is_on=True, sounding=threading.Event(), speaking=threading.Event(), shown_name=lambda: "Piper de_DE-thorsten-high",
               _sounds={}, _language=texts.current_language, take_prepared=lambda sentence: d.voice._sounds.pop((texts.current_language(), sentence), None), _make_sound=lambda sentence: (np.zeros(22050, np.int16), 22050))

    def vorbereiten(satz):
        d.voice._sounds[texts.current_language(), satz] = f = Future()
        f.set_result(d.voice._make_sound(satz))
    d.voice.prepare, d.report_screen = vorbereiten, lambda: d.blasen.append("schirm")
    schlange = queue.Queue(maxsize=400)
    d.ear = N(_sound=schlange, rate=16000, device_name=lambda: "Headset (Webcam)", recogniser=Modell(), on_cpu=False, prompt=lambda sp: "")

    def mikro():
        while not hasattr(p, "aus"):
            if "mikro_tot" not in p.kaputt and not schlange.full():
                schlange.put_nowait(np.zeros(480, np.float32) if "mikro_null" in p.kaputt else np.full(480, 0.01, np.float32))
            with contextlib.suppress(queue.Empty):
                schlange.get_nowait()
            time.sleep(0.005)
    p.faeden = [threading.Thread(target=mikro, daemon=True)]
    d.ways = {"abo": N(cannot_warm_up=False, warm_up=lambda: True, is_warm=True, _warm=None)}
    d.tools, d.everyday, d.offers = N(said=[GESAGT]), N(), []
    d.everyday._offer = lambda sentence, question: d.offers.append((sentence, question))

    def antwort(sentence):
        d.said.append(sentence)
        if "stimme" not in p.kaputt:
            d.voice.sounding.set()
    d.reply, d.bubble, d._only_show = antwort, d.blasen.append, d.blasen.append
    d.emergency_stop = lambda: (d.notstopps.append(1), d.stop.set())
    from morph.core.orchestrator import Morph
    d.stop_key = types.MethodType(Morph.stop_key, d)  # die echte: Dazwischen lag sie dem Test einmal im Weg, und die Probe hielt alles an

    def _tasten():  # wie Morph._watch_keys: Die Probe hört nur auf diese Schleife
        vorher = False
        while not hasattr(p, "aus"):
            time.sleep(0.004)
            hand.look()
            stopp = windows.was_pressed("pause")
            if stopp and not vorher:  # nur beim Drücken: Bei viel Last blieb die Taste sonst lange genug unten für einen zweiten, echten Stopp
                d.stop_key()
            vorher = stopp
    p.faeden.append(threading.Thread(target=_tasten, daemon=True))
    for faden in p.faeden:
        faden.start()
    return d


def nur(monkeypatch, *namen):
    monkeypatch.setattr(st, "CHECKS", [p for p in st.CHECKS if p.name in namen])


def laufe(p, *namen):
    """Nur diese Prüfungen, und danach der Abbau: {Name: Ergebnis}."""
    u = st.Bench(p.d)
    p.d.voice.sounding.set() if "stimme" not in p.kaputt else p.d.voice.sounding.clear()
    ergebnisse = st.Run(u, [q for q in st.CHECKS if q.name in namen] if namen else None).start()
    ergebnisse.append(u.tear_down())
    return {e.name: e for e in ergebnisse}


def wie_vorher(p):
    assert not list(p.platte.wo["downloads"].iterdir())  # sein Testordner ist wieder weg
    assert p.ablage == ("text", KOPIERT) and p.vorn == 5 and p.held_keys == set() and p.fremde_klicks == []
    assert max(abs(a - b) for a, b in zip(p.mouse, (300, 300))) <= 1 and not p.fenster.open
    assert p.buehnen[0].formen == [] and p.buehnen[0].post == [] and not any(b.lebendig for b in p.buehnen[1:]) and uia.OWN_PIDS == {1}


# -- Alles heil ----------------------------------------------------------------------------------------------------------------------------
# Was der nachgebaute PC kann. Eine neue Prüfung gehört hierher, sobald er auch das kann; bis dahin prüft nur test_jede_pruefung ihren Namen
NACHGEBAUT = ("stimme", "ton", "ordner", "dateien", "schreiben", "papierkorb", "speicher", "verbraucher", "schirmnamen", "claude", "mikrofon", "erkennung", "zweisprachig", "bild", "sperre", "buehne", "video", "ohneblinzeln", "tafel", "platz", "zeigen", "kopie", "schirme", "modell",
              "bildablage", "zittern", "klick", "felder", "tippen", "einfuegen", "entwurf", "folge", "terminal", "konsole", "ziehen", "maushand", "stopp")


def test_auf_einem_heilen_pc_geht_alles_und_nichts_bleibt_zurueck(pc, monkeypatch):
    nur(monkeypatch, *NACHGEBAUT)
    vorher = (configuration.ROOT / "einstellungen.toml").read_bytes()
    zeilen = []
    assert st.check_yourself(pc.d, say=zeilen.append) is True
    e = {x.name: x for x in pc.d.self_test_results}
    assert set(e) == {*NACHGEBAUT, "aufgeraeumt"}
    assert {n: x.text for n, x in e.items() if x.state != st.WORKS} == {}
    wie_vorher(pc)
    assert (configuration.ROOT / "einstellungen.toml").read_bytes() == vorher and pc.d.notstopps == []
    text = (pc.folder / st.REPORT).read_text(encoding="utf-8")
    assert "Geht nicht: 0." in text and "Videomodus [video]" in text and "screen" not in text and "kon.s." not in text
    assert {p.name for p in pc.folder.iterdir()} == {st.REPORT}  # sonst bleibt nichts liegen
    assert pc.d.said == [texts.T("kon.s.anfang")] and "eine Minute" in pc.d.said[0]
    (befehl, frage), = pc.d.offers  # "Ja" genügt, dann geht der Ordner auf
    assert frage.startswith("Fertig, alles geht.") and st.REPORT in frage and understanding.understand(befehl).parts == ("zeigen",)
    assert any("Prüfe mich" in h for h in pc.fenster.hinweise) and any("geht nicht" not in z.lower() for z in zeilen)


    # und nichts Privates darin
    for geheim in (FREMDER_TITEL, "Meier", GESAGT, "Ärztin", KOPIERT, Modell.text, "winword", str(Path.home())):
        assert geheim not in text, geheim


@pytest.mark.parametrize("pc", [(((0, 0, 3440, 1440, 1.0), (-1680, 0, 0, 1050, 1.0)),)], indirect=True)
def test_breiter_bildschirm_und_ein_zweiter_links_davon(pc, monkeypatch):
    """Links vom Hauptbildschirm sind die Koordinaten negativ."""
    nur(monkeypatch, *NACHGEBAUT)
    st.check_yourself(pc.d, say=lambda z: None)
    assert {x.name: x.text for x in pc.d.self_test_results if x.state != st.WORKS} == {}
    wie_vorher(pc)


def test_die_echte_buehne_und_die_tafel_des_nutzers_bleiben_unberuehrt(pc):
    laufe(pc, "buehne", "video", "tafel", "modell")
    assert pc.buehnen[0].post == [] and len(pc.buehnen) == 2 and pc.buehnen[0].video is False


def test_das_eigene_protokoll_unter_dem_testfenster_ist_kein_fehler(pc):
    """Am 23.12. unter Windows: Sein Protokollfenster lag darunter, auf dem Bild für Claude ist es schwarz, und der Test hielt das für eine Zeichnung."""
    from morph.desktop import windows
    echt = pc.d.eyes.fetch_windows
    def liegt(*r): return lambda: [*echt(), windows.Window(99, texts.T("kon.app.titel"), "pythonw.exe", *r, False)]
    laufe(pc, "bild")
    l, o, r, u = st.empty_area(pc.fenster.width, pc.fenster.height) if hasattr(pc.fenster, "width") else (450, 100, 1000, 480)
    pc.d.eyes.fetch_windows = liegt((l + r) // 2 - 60, 0, 1280, 720)
    e = laufe(pc, "sperre", "buehne", "video", "tafel", "kopie")
    assert {n: x.text for n, x in e.items() if x.state != st.WORKS and n != "kopie"} == {} and e["kopie"].state != st.FAILS  # die Tafel kann ganz im Schwarzen stehen
    pc.d.eyes.fetch_windows = liegt(0, 0, 1280, 720)
    e = laufe(pc, "buehne", "video")
    assert {x.state for n, x in e.items() if n != "aufgeraeumt"} == {st.SKIPPED} and "Protokoll" in e["buehne"].text


def test_liegt_sein_protokollfenster_unter_dem_ziel_ist_der_klick_nicht_kaputt(pc):
    """Das Ziel sucht er im Bild für Claude. Ist es dort schwarz oder halb schwarz, sagt das nichts über die Maus."""
    from morph.desktop import windows
    echt = pc.d.eyes.fetch_windows
    l, o, r, u = (round(v) for v in (1280 - 210, 720 - 48 - 190, 1280 - 162, 720 - 48 - 142))
    for kasten in ((l - 40, o - 40, r + 40, u + 40), (l + 30, 0, 1280, 720)):  # ganz darunter, halb darunter
        pc.d.eyes.fetch_windows = lambda kasten=kasten: [*echt(), windows.Window(99, texts.T("kon.app.titel"), "pythonw.exe", *kasten, False)]
        e = laufe(pc, "klick")["klick"]
        assert e.state == st.SKIPPED and "Protokoll" in e.text and pc.fremde_klicks == []


def test_haengt_die_konsole_steht_im_bericht_was_dort_zu_sehen_ist(pc, monkeypatch):
    """Am 23.12. sagte der Bericht nur "nichts davon zu sehen". Woran es lag, liess sich daraus nicht erkennen."""
    from morph.desktop import sequence
    monkeypatch.setattr(sequence, "ECHO_S", 0.5)
    monkeypatch.setattr(Konsole, "ERSTES_S", 60)
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and "nichts davon zu sehen" in e.text and "zuletzt «PS C:\\Windows\\System32>»" in e.text and "«text»" in e.text and pc.read_console.gelaufen == []


def test_bringt_3d_die_buehne_um_versucht_er_es_einfacher(pc):
    pc.stirbt_an_3d = ("",)
    e = laufe(pc, "modell")["modell"]
    assert e.state == st.FAILS and "(ganz: Prozess beendet, Code 3221225477)" in e.text and "Einfacher gezeichnet geht es" in e.text
    assert [b.model_mode for b in pc.buehnen] == ["", "", "schlicht"] and pc.buehnen[0].jetzt_einfacher == ["schlicht"]
    pc.buehnen[1:], pc.stirbt_an_3d, pc.buehnen[0].jetzt_einfacher[:] = [], ("", "schlicht"), []
    e = laufe(pc, "modell")["modell"]
    assert e.state == st.FAILS and "Als Standbild geht es" in e.text and "; einfacher: Prozess" in e.text and pc.buehnen[0].jetzt_einfacher == ["aus"]
    pc.buehnen[1:], pc.stirbt_an_3d, pc.buehnen[0].jetzt_einfacher[:] = [], ("", "schlicht", "aus"), []
    e = laufe(pc, "modell")["modell"]
    assert "in jeder Fassung" in e.text and "; Standbild: Prozess" in e.text and not pc.buehnen[0].jetzt_einfacher
    zeilen = [z for z in pc.d.log.lines if z["ereignis"] == "selbsttest_3d"]
    assert [(z["fassung"], z["geht"]) for z in zeilen] == [("voll", False), ("schlicht", True), ("voll", False), ("schlicht", False), ("aus", True), ("voll", False), ("schlicht", False), ("aus", False)]


def test_geht_3d_wieder_ganz_zeichnet_er_es_wieder_ganz(pc):
    """Nach einem Absturz zeichnet er einfacher und merkt es sich. "Prüf dich" versucht es auf einer eigenen Bühne von vorn und nimmt die Vorsicht zurück."""
    pc.buehnen[0].model_mode = "schlicht"
    e = laufe(pc, "modell")["modell"]
    assert e.state == st.WORKS and "Fassung «ganz»" in e.text and pc.buehnen[-1].model_mode == "" and pc.buehnen[0].jetzt_einfacher == [""]


# -- Eines nach dem anderen geht kaputt -------------------------------------------------------------------------------------------------------
def modell(**kw): return lambda p: setattr(p, "messung", kw)
def hirn(**kw): return lambda p: vars(p.d.ways["abo"]).update(kw)


FAELLE = [
    ("stimme", "stimme", "noch kein Ton"),
    ("mikro_null", "mikrofon", "liefert nur Stille"), ("mikro_tot", "mikrofon", "liefert gar nichts"), ("kein_mikro", "mikrofon", "kennt kein Mikrofon"),
    ("claude", "claude", "nicht zu finden"),
    ("schwarz", "bild", "Bildschirm 1: Das Foto ist schwarz"), ("falsche_skalierung", "bild", "Bildschirm 2: Das Foto rechnet mit"),
    ("buehne_sichtbar", "buehne", "obwohl der Videomodus aus ist"), ("pid", "buehne", "für ein fremdes Fenster"),
    ("video_leer", "video", "zeigen die Zeichnung auch nach 3 s nicht"), ("im_foto", "video", "auch auf dem Bild für Claude"), ("stumm", "video", "StageVisibleError"),
    ("nichts_gezeichnet", "tafel", "erscheint auch nach"), ("wischt_nicht", "tafel", "noch zu sehen"),
    ("bildablage", "bildablage", "liest das Bild nicht richtig"),
    ("zittern", "zittern", "wandert von selbst um"),
    ("maushand", "maushand", "hält er es für eine Hand"),
    ("kein_ziel", "klick", "nicht zu finden"), ("klick_weg", "klick", "kam nicht an"), ("klick_daneben", "klick", "Pixel neben der Mitte"),
    ("umschau", "felder", "nicht alle Knöpfe auf einmal"), ("symbol", "felder", "Knopf ohne Namen fehlt"),
    ("uia", "felder", "nennt das Feld mit dem Fokus nicht richtig"), ("passwort", "felder", "Passwortfeld wird nicht erkannt"),
    ("umlaute", "tippen", "erwartet war 'ü'"), ("umlaute", "einfuegen", "erwartet war 'ü'"), ("zurueck", "einfuegen", "kommt der alte Inhalt der Zwischenablage nicht zurück"),
    ("esc", "ziehen", "Escape kommt nicht vor dem Loslassen"), ("zieht_weiter", "ziehen", "zieht weiter"), ("taste_klemmt", "ziehen", "kommt im Fenster nicht an"),
    ("esc", "stopp", "Escape kommt nicht an"), ("stopptaste", "stopp", "greift nicht innert"),
    ("nicht_vorn", "tippen", "nicht nach vorn"),
    ("geist", "schirme", "auf beiden Bildschirmen zugleich"), ("rest", "schirme", "bleibt etwas von der Tafel"), ("zieht_nicht", "schirme", "kommt auf dem anderen Bildschirm nicht an"),
    ("suche", "folge", "sucht nicht selbst"), ("suche_daneben", "folge", "nicht am richtigen Ort"), ("feld_text", "folge", "nennt nicht, was im Feld steht"),
    ("terminal", "terminal", "nennt Windows den Text darin: nein"), ("prompt", "terminal", "nennt Windows den Text darin: ja"),
    ("befehl", "terminal", "Der Befehl meldet einen Fehler"),
    ("ton", "ton", "Klasse nicht registriert"), ("ton_taub", "ton", "keinen Ton von mir"), ("ton_langsam", "ton", "nur noch mit der Sprechtaste"),
    ("lupe_fehlt", "zeigen", "erscheint auch nach 5 s nicht"), ("lupe_verdeckt", "zeigen", "verdeckt die Stelle"), ("lupe_bleibt", "zeigen", "geht nicht mehr weg"), ("kein_ziel", "zeigen", "nicht zu sehen, was an der Stelle steht"),
    ("schimmert", "kopie", "schimmert der Bildschirm"), ("kopie_leer", "kopie", "steht nichts"), ("kopie_bleibt", "kopie", "bleibt die Tafel in fremden Aufnahmen"),
    ("spur", "entwurf", "Feld erkannt: nein"), ("spur_weg", "entwurf", "gilt aber als weg"), ("spur_da", "entwurf", "der Text stehe noch da"),
]


@pytest.mark.parametrize("was, wo, grund", FAELLE, ids=[f"{a}-{b}" for a, b, _ in FAELLE])
def test_jeder_fehler_steht_mit_grund_und_stelle_im_bericht(pc, was, wo, grund):
    pc.kaputt.add(was)
    e = laufe(pc, wo)
    assert e[wo].state == st.FAILS and grund in e[wo].text, e[wo]
    assert re.search(r"\w+\.py:\d+ \w+", e[wo].place), e[wo].place
    text = st.report(list(e.values()), [], st.Cleaner(), __import__("datetime").datetime.now(), 1.0)
    assert text.index("GEHT NICHT") < text.index(grund[:20]) and e[wo].place.split(" ")[0] in text
    assert not pc.fremde_klicks and pc.d.notstopps == []
    if was not in ("taste_klemmt", "zurueck"):
        assert pc.held_keys <= {1} - {1} and pc.ablage == ("text", KOPIERT)


@pytest.mark.parametrize("wie, wo, grund", [
    (modell(karte="ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device))"), "modell", "zeichnet nicht die Grafikkarte"), (modell(karte=""), "modell", "zeichnet nicht die Grafikkarte"),
    (modell(bilder=20), "modell", "ruckelt: 8 Bilder je Sekunde"), (modell(dreht=False), "modell", "dreht sich nicht"), (modell(modell=False), "modell", "steht nicht auf der Tafel"),
    (hirn(is_warm=False, _warm=N(error_text=lambda s: "error: unknown option '--input-format'")), "claude", "unknown option"), (hirn(warm_up=lambda: False), "claude", "nicht im Voraus starten")])
def test_was_gemessen_wird_zaehlt(pc, wie, wo, grund):
    wie(pc)
    e = laufe(pc, wo)
    assert e[wo].state == st.FAILS and grund in e[wo].text


@pytest.mark.parametrize("kaputt, grund", [("gibt_kein_bild", "wich auf den alten aus (gibt kein Bild)"), ("decke_verschweigt", "ein Rest von ihr oder ein falsches Bild"), ("falsches_bild", "ein Rest von ihr oder ein falsches Bild")])
def test_ohne_blinzeln_merkt_er_selbst_wenn_es_nicht_stimmt(pc, kaputt, grund):
    """Er misst, was nur Windows zeigt: Blinzelt es, sieht Claude die eigene Zeichnung, oder ist das Bild von darunter ein anderes?"""
    pc.kaputt.add(kaputt)
    e = laufe(pc, "ohneblinzeln", "video")
    assert e["ohneblinzeln"].state == st.FAILS and grund in e["ohneblinzeln"].text and e["video"].state == st.WORKS, e["ohneblinzeln"]


@pytest.mark.parametrize("pc", [(((0, 0, 1280, 720, 1.0),),), (((0, 0, 3440, 1440, 1.0),),)], indirect=True, ids=["klein", "breit"])
def test_ohne_blinzeln_haelt_er_die_eigene_buehne_nicht_fuer_ein_fremdes_fenster(pc, monkeypatch):
    """24.12.2026, zweimal: ohneblinzeln schlug an, im Alltag blieb nichts grau. Die Bühne des Tests stand in der Liste der fremden Fenster, und hinter dem Testfenster lagen noch zwei Browser: Wo beide
    zugleich darunter liegen, ist der Grund überall gleich, und das beweist underneath.py nichts."""
    echt = pc.d.eyes.fetch_windows
    _, _, r, u, _ = pc.schirme[0]

    def liste():
        test, *rest = echt()
        eigene = [windows.Window(4000 + i, "Morph Bühne", "python.exe", 0, 0, r, u, False) for i, _ in enumerate(pc.buehnen) if i]
        return [*eigene, test, windows.Window(90, "Seite eins - Brave", "brave.exe", 0, 0, r // 2 + 200, u - 48, False), windows.Window(91, "Seite zwei - Brave", "brave.exe", 200, 100, r - 200, u - 200, False), *rest]
    pc.d.eyes.fetch_windows = liste
    fenster = Fensterbilder.__call__

    def bild(self, f):
        if f.hwnd <= 4000:
            return fenster(self, f)
        return underneath.WindowImage(np.where((roh := pc.male(0, 0, r, u, buehnen=pc.buehnen[1:])) != pc.male(0, 0, r, u, buehnen=()), roh, 0).astype(np.uint8), 0, 0)  # was sie selbst malt, sonst nichts
    monkeypatch.setattr(Fensterbilder, "__call__", bild)
    monkeypatch.setattr(Fensterbilder, "is_see_through", lambda self, f: f.hwnd > 4000)
    e = laufe(pc, "ohneblinzeln")
    assert {n: x.text for n, x in e.items() if x.state != st.WORKS} == {}


class Addon:
    """Ein Add-on, wie der Selbsttest es sieht: Es liegt über dem Bildschirm und ist von Aufnahmen ausgenommen. Beim Ansehen geht das Fenster der App in die Taskleiste (app.py, _macht_platz)."""

    def __init__(self, pc, app=None, sichtbar=False):
        self.pc, self.app, self.visible, self.runs, self.auf = pc, app, sichtbar, {}, None
        self.find = lambda name: N(id=name)

    def preview(self, addon, only_screen=None):
        self.auf, self.runs["fokus"], self.app = only_screen or [0, 0, 1280, 720], N(state="laeuft", reason="", pids={555}), None
        if self.visible:
            male = self.pc.male
            self.pc.male = lambda *a, **kw: male(*a, **kw) // 4

    def halt(self, reason): self.runs.clear()

    def fenster(self): return [windows.Window(555, "Dirigent Add-on", "python.exe", self.auf[0], self.auf[1], self.auf[0] + self.auf[2], self.auf[1] + self.auf[3], False)] if self.runs else []


@pytest.mark.parametrize("sichtbar", [False, True])
def test_das_fenster_der_app_unter_dem_testfenster_ist_nicht_das_addon(pc, monkeypatch, sichtbar):
    """24.12.2026: Das Fenster der App ist auf jedem Bild für Claude schwarz und macht beim Ansehen Platz. Das ganze Bild wurde heller, und der Test hielt das für das Add-on. Ist es wirklich darauf zu sehen, merkt er es weiterhin."""
    a = pc.d.addons = Addon(pc, windows.Window(99, texts.T("kon.app.titel"), "pythonw.exe", 620, 0, 1280, 720, False), sichtbar)
    echt = pc.d.eyes.fetch_windows
    pc.d.eyes.fetch_windows = lambda: [*echt(), *([a.app] if a.app else [])]
    monkeypatch.setattr(windows, "all_windows", lambda *x, **kw: a.fenster())
    monkeypatch.setattr(windows, "root", lambda hwnd: hwnd)
    pc.WindowFromPoint, pc.IsWindowVisible = lambda p: 77, lambda hwnd: bool(a.runs)
    e = laufe(pc, "addon")["addon"]
    assert (e.state, "auf dem Bild für Claude zu sehen" in e.text) == ((st.FAILS, True) if sichtbar else (st.WORKS, False)), e


def test_was_schlecht_war_steht_mit_grund_auch_im_protokoll(pc, monkeypatch):
    """Vom 24.12.2026 blieb nur das Protokoll, und darin standen bloss zwei Namen."""
    nur(monkeypatch, "ton", "ordner")
    pc.kaputt.add("ton")
    st.check_yourself(pc.d, say=lambda z: None)
    z = [z for z in pc.d.log.lines if z["ereignis"] == "selbsttest"][-1]
    assert z["schlecht"] == ["ton"] and z["warum"] == {"ton": "OSError"} and re.fullmatch(r"\w+\.py:\d+ \w+(?: > \w+\.py:\d+ \w+)*", z["wo"]["ton"])
    assert "Klasse nicht registriert" not in str(z) and FREMDER_TITEL not in str(z)  # was Windows dazu schrieb, steht im Bericht


@pytest.mark.parametrize("sprache", ["de", "en"])
@pytest.mark.parametrize("schluessel, werte, wort", [
    ("kon.s.f.klick", {"nr": 2, "prozent": 150, "px": 14.5}, "klick nr=2 prozent=150 px=14.5"), ("kon.s.f.klick_weg", {"nr": 1}, "klick_weg nr=1"), ("kon.s.f.karte", {}, "karte"),
    ("kon.s.f.mikro_leer", {"name": "Headset von Geheim"}, "mikro_leer"), ("kon.s.f.text", {"ab": 1, "soll": 40, "ist": 12, "zeichen": "'Geheim'"}, "text ab=1 ist=12 soll=40"),
    ("kon.s.f.terminal_halt", {"grund": "Der Befehl Geheim lief nicht.", "zeile": "4711", "typ": "Geheim"}, "terminal_halt"), ("kon.s.f.fokus", {"typ": "Geheim", "name": "7"}, "fokus"),
    ("kon.s.f.haengt", {"s": 1, "wo": "self_test.py:1 _click"}, "haengt s=1"), ("kon.ein.ollama_aus", {"modell": "Geheim"}, "ollama_aus")])
def test_ins_protokoll_kommt_welcher_satz_es_war_und_nie_was_darin_steht(monkeypatch, sprache, schluessel, werte, wort):
    """Ein Kennwort und gemessene Zahlen genügen, um zu wissen, woran es lag."""
    assert schluessel in texts.TEXTS
    satz = texts.T(schluessel, sprache, **werte)
    assert st.keyword_for(satz) == wort and st.keyword_for(f"{satz} Geheim: danach kam noch etwas.") == wort
    monkeypatch.setattr(texts, "_SAYS_DU", True)
    assert st.keyword_for(texts.T(schluessel, sprache, **werte)) == wort


def test_ein_unbekannter_satz_ist_nie_im_protokoll():
    assert st.keyword_for("Geheim") == st.keyword_for("") == "unbekannt" and st.keyword_for("PermissionError: [WinError 5] Geheim") == "PermissionError"


def test_steht_der_feine_rand_im_videomodus_nicht_sagt_er_es(pc):
    pc.kaputt.add("kein_rand")
    e = laufe(pc, "video")["video"]
    assert e.state == st.FAILS and "Rand um den Bildschirm" in e.text


def test_ein_gesperrtes_fenster_das_nicht_schwarz_wird(pc, monkeypatch):
    monkeypatch.setattr(eyes, "black_areas", lambda *a: [])
    e = laufe(pc, "sperre")
    assert e["sperre"].state == st.FAILS and "nicht schwarz" in e["sperre"].text and pc.fenster.name == self_test_window.TITLE


def test_schlechte_erkennung_nennt_nur_die_zahl(pc):
    pc.d.ear.recogniser.text = "Vielen Dank fürs Zuschauen"
    e = laufe(pc, "erkennung")
    assert e["erkennung"].state == st.FAILS and "% richtig" in e["erkennung"].text and "Zuschauen" not in e["erkennung"].text


@pytest.mark.parametrize("kaputt, grund", [("fang_taub", "nicht mithören"), ("fang_blind", "nicht mithören"), ("fang_ja", "zählte wie einer von Hand"), ("buehne_faengt", "selbst die Maus an"), ("klick_weg", "blieb an einem Knopf hängen"),
                                           ("fang_verdeckt", "nennt das Fenster unter der Bühne nicht richtig")])
def test_die_knoepfe_mit_der_maus(pc, kaputt, grund):
    assert laufe(pc, "knoepfe")["knoepfe"].state == st.WORKS
    pc.kaputt.add(kaputt)
    e = laufe(pc, "knoepfe")["knoepfe"]
    assert e.state == st.FAILS and grund in e.text


@pytest.mark.parametrize("kaputt, grund", [("feld_ohne_fokus", "bekommt die Tastatur nicht"), ("feld_daneben", "9 Pixel neben"), ("feld_behaelt", "nicht zurück")])
def test_das_eingabefeld(pc, kaputt, grund):
    assert laufe(pc, "eingabefeld")["eingabefeld"].state == st.WORKS and pc.vorn == 5
    pc.kaputt.add(kaputt)
    e = laufe(pc, "eingabefeld")["eingabefeld"]
    assert e.state == st.FAILS and grund in e.text


def test_ein_umschalter_ohne_namen_heisst_bei_qt_kontrollkaestchen(pc):
    """self_test_window.py macht den Knopf ohne Namen setCheckable: Qt nennt ihn dann CheckBox (QAccessibleButton::role), Windows also Kontrollkästchen."""
    alt = pc.d.hands.survey
    for typ in ("button", "checkbox"):
        pc.d.hands.survey = lambda typ=typ: [uia.replace(e, role=typ) if e.automation_id == "SymbolToggle" else e for e in alt()]
        e = laufe(pc, "felder")["felder"]
        assert e.state == st.WORKS and f"Art {typ}" in e.text


def test_die_frage_nach_der_sprache_wird_mit_dem_echten_modell_geprueft(pc):
    e = laufe(pc, "zweisprachig")["zweisprachig"]
    modell = pc.d.ear.recogniser
    assert e.state == st.WORKS and "97 % sicher" in e.text and modell.model is modell.echt  # das Ohr hört derweil mit demselben Modell weiter
    modell.sprachen = {"en": 0.95, "de": 0.03}
    Modell.transcribe, echt = (lambda self, sound, **kw: ([N(text="", no_speech_prob=0.0)], kw.get("multilingual") and self.model.detect_language(None))), Modell.transcribe
    try:
        assert "gilt als die andere (Deutsch 3 %, Englisch 95 %)" in laufe(pc, "zweisprachig")["zweisprachig"].text
        modell.echt.detect_language = lambda kodiert: 1 / 0
        e = laufe(pc, "zweisprachig")["zweisprachig"]
        assert e.state == st.FAILS and "Meldung: ZeroDivisionError" in e.text
    finally:
        Modell.transcribe = echt
    pc.d.ear.on_cpu = True
    assert laufe(pc, "zweisprachig")["zweisprachig"].state == st.SKIPPED


def test_ton_wird_nur_geprueft_wo_ein_ja_ohne_taste_gilt(pc):
    pc.d.config["freigabe"]["ja_ohne_taste"] = False
    assert laufe(pc, "ton")["ton"].state == st.SKIPPED
    pc.d.config["freigabe"]["ja_ohne_taste"] = True
    pc.kaputt.add("ton_taub")
    u = st.Bench(pc.d)
    pc.d.voice.sounding.clear()  # es klingt nichts: Dann ist auch nichts zu hören, und das ist kein Fehler
    e, = st.Run(u, [q for q in st.CHECKS if q.name == "ton"]).start()
    assert e.state == st.WORKS and "(1)" in e.text


def test_mit_einem_bildschirm_bleibt_die_pruefung_fuer_zwei_aus(pc):
    pc.schirme = pc.schirme[:1]
    assert laufe(pc, "schirme")["schirme"].state == st.SKIPPED


def test_nach_dem_umzug_steht_alles_wieder_am_alten_ort(pc):
    e = laufe(pc, "schirme", "modell", "klick")
    assert {n: x.text for n, x in e.items() if x.state != st.WORKS} == {}
    test = pc.buehnen[1]
    assert test.screen[:2] == (0, 0) and pc.fenster.rand[2] <= 1280 or pc.fenster.rand[0] == 1280  # das Modell danach steht wieder auf dem Bildschirm, auf dem er arbeitet


def test_im_terminal_laufen_nur_die_zwei_befehle_und_es_ist_danach_zu(pc):
    """Beide Fenster: das, was dieser PC benutzt, und die klassische Konsole."""
    e = laufe(pc, "terminal", "konsole")
    assert e["terminal"].state == e["konsole"].state == e["aufgeraeumt"].state == st.WORKS, (e["terminal"].text, e["konsole"].text)
    assert [k.klasse for k in pc.konsolen] == ["CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"] and "Windows Terminal" in e["terminal"].text and "klassischen Konsole" in e["konsole"].text
    assert all(k.gelaufen[0] == "Get-Date" and len(k.gelaufen) == 2 and not k.open for k in pc.konsolen)
    pc.kaputt.add("konsole_bleibt")  # hört es nicht auf das X, wird es beendet, das Windows Terminal nie: Darin sind vielleicht auch Fenster des Nutzers
    assert laufe(pc, "konsole")["aufgeraeumt"].state == st.WORKS and not pc.read_console.open
    pc.konsolen[0].open = False
    e = laufe(pc, "terminal")
    assert e["terminal"].state == st.WORKS and "ging nicht zu" in e["aufgeraeumt"].text and pc.read_console.open


def test_ohne_windows_terminal_prueft_er_die_klassische_konsole_einmal(pc):
    pc.wt = ""
    e = laufe(pc, "terminal", "konsole")
    assert e["terminal"].state == e["konsole"].state == st.WORKS and [k.klasse for k in pc.konsolen] == ["ConsoleWindowClass"] and "eben geprüft" in e["konsole"].text


def test_rot_ist_nur_was_dieser_pc_wirklich_benutzt(pc):
    """Am 23.12. stand "Befehle im Terminal" zweimal rot da, wegen einer Konsole, in die auf dem PC des Nutzers niemand tippt."""
    pc.kaputt.add("konsole_taub")
    e = laufe(pc, "terminal", "konsole")
    assert e["terminal"].state == st.WORKS and e["konsole"].state == st.SKIPPED and "stört aber nicht" in e["konsole"].text and "eine Taste nein" in e["konsole"].text
    pc.kaputt = {"wt_taub"}
    e = laufe(pc, "terminal", "konsole")
    assert e["terminal"].state == st.FAILS and "ein Zeichen nein" in e["terminal"].text and e["konsole"].state == st.WORKS
    pc.kaputt = {"wt_zu"}  # ging sein Fenster nicht auf, ist nichts geprüft, aber auch nichts kaputt
    assert laufe(pc, "terminal")["terminal"].state == st.SKIPPED
    pc.wt, pc.kaputt = "", {"konsole"}
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and "ging nicht auf" in e.text


def test_kaeme_ein_zeichen_ohne_taste_an_stuende_es_im_bericht(pc, monkeypatch):
    """So sah es am 23.12. aus, "ein Zeichen nein, eine Taste ja": Daran erkannte man die Ursache."""
    from morph.desktop import sequence
    pc.wt = ""
    monkeypatch.setattr(sequence, "ECHO_S", 0.5)
    monkeypatch.setattr(windows, "is_classic_console", lambda hwnd: False)  # wie vorher: Er tippt wie überall
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and "ein Zeichen nein, eine Taste ja" in e.text


def test_beide_fenster_gehen_als_eigenes_auf_und_nie_als_tab(monkeypatch):
    rufe = []
    monkeypatch.setattr(st.subprocess, "Popen", lambda a, **kw: rufe.append(a))
    ECHTES_FENSTER("Morph Selbsttest Terminal", r"C:\Apps\wt.exe")
    ECHTES_FENSTER("Morph Selbsttest Terminal")
    assert rufe[0][:7] == [r"C:\Apps\wt.exe", "-w", "new", "new-tab", "--title", "Morph Selbsttest Terminal", "--suppressApplicationTitle"] and rufe[0][7].endswith("powershell.exe") and ";" not in " ".join(rufe[0])  # ";" trennt für wt zwei Befehle
    assert rufe[1][0].endswith("conhost.exe") and "WindowTitle = 'Morph Selbsttest Terminal'" in rufe[1][-1]


def test_welches_terminal_windows_nimmt(monkeypatch, tmp_path):
    wahl = {}

    class Reg(types.ModuleType):
        HKEY_CURRENT_USER = 1

        @staticmethod
        @contextlib.contextmanager
        def OpenKey(wo, was):
            assert was == r"Console\%%Startup"
            if not wahl:
                raise FileNotFoundError(2, "nicht da")
            yield wahl

        @staticmethod
        def QueryValueEx(k, name): return k[name], 1
    monkeypatch.setitem(sys.modules, "winreg", Reg("winreg"))
    monkeypatch.setattr(sys, "platform", "win32")
    build = [26300]
    monkeypatch.setattr(sys, "getwindowsversion", lambda: N(build=build[0]), raising=False)
    monkeypatch.setattr(st.shutil, "which", lambda n: None)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert ECHT_WT() == ""  # kein Windows Terminal da
    wt = tmp_path / "Microsoft" / "WindowsApps" / "wt.exe"
    wt.parent.mkdir(parents=True)
    wt.touch()
    assert ECHT_WT() == str(wt)
    build[0] = 19045  # Windows 10 nimmt von sich aus die alte
    assert ECHT_WT() == ""
    wahl["DelegationTerminal"] = "{E12CFF52-A866-4C77-9A90-F570A7AA2C6B}"
    assert ECHT_WT() == str(wt)
    wahl["DelegationTerminal"], build[0] = st.CLASSIC.lower(), 26300
    assert ECHT_WT() == ""


def test_ein_unsichtbares_fenstermenue_schluckt_den_befehl_nicht(pc, monkeypatch):
    """Am 23.12. unter Windows: Das Fenster kam nur mit einem Druck auf Alt nach vorn, und in der alten Konsole öffnet Alt das Fenstermenü. «Get-Date» ging darin verloren."""
    echt = pc.bring_to_front

    def mit_alt(hwnd):
        pc.menue = pc.menue or pc.read_console is not None and hwnd == pc.read_console.hwnd
        return echt(hwnd)
    monkeypatch.setattr(windows, "bring_to_front", mit_alt)
    for e in laufe(pc, "terminal", "konsole").values():
        assert e.state == st.WORKS, e.text


def test_kommt_im_terminal_nichts_an_steht_da_welcher_weg_geht(pc):
    pc.kaputt.add("wt_taub")
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and "Menü war offen: nein" in e.text and "ein Zeichen nein, eine Taste nein" in e.text


def test_kommt_ein_anderes_fenster_nach_vorn_tippt_er_den_befehl_nicht(pc):
    echt, lies = pc._schreibe, pc.d.hands.terminal

    def terminal():
        da = lies()
        if len(pc.read_console.gelaufen) == 1:
            pc.vorn = 5  # nach dem ersten Befehl holt der Nutzer Word nach vorn
        return da
    pc.d.hands.terminal = terminal
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and pc.read_console.gelaufen == ["Get-Date"] and echt and pc.fremde_klicks == []


def test_eine_karte_im_test_ist_ein_befund(pc, monkeypatch):
    from morph.safety import terminal_commands
    monkeypatch.setattr(terminal_commands, "only_reads", lambda *a: False)
    e = laufe(pc, "terminal")["terminal"]
    assert e.state == st.FAILS and "Es kam eine Karte" in e.text and pc.read_console.gelaufen == []


@pytest.mark.parametrize("wie", ["hell", "dunkel"])
def test_die_buehne_des_tests_sieht_aus_wie_die_des_nutzers(pc, wie):
    """Sonst gälte die Kopie auf hellem Grund als durchsichtig, weil die eigene Bühne dunkel blieb."""
    pc.d.config.values["buehne"]["aussehen"] = wie
    laufe(pc, "buehne")
    assert {"art": "tafel", "ton": wie} in pc.buehnen[1].post


def test_stopp_mitten_im_kopieren_ist_kein_fehler(pc, monkeypatch):
    """Die Werkzeuge halten mit ihrer eigenen Ausnahme an: Auch das heisst "angehalten" und nicht "geht nicht"."""
    from morph.tools.toolbox import Toolbox
    echt = Toolbox._with_stage

    def mit_buehne(self, *a):
        pc.d.stop.set()
        return echt(self, *a)
    monkeypatch.setattr(Toolbox, "_with_stage", mit_buehne)
    e = laufe(pc, "kopie")["kopie"]
    assert e.state == st.SKIPPED and "Angehalten" in e.text


def test_kurzes_wird_mit_der_feinen_uhr_gemessen(monkeypatch):
    """time.monotonic steht unter Windows (Python 3.12) bis zu 15.6 ms still."""
    monkeypatch.setattr(st, "time", N(monotonic=lambda: 0.0, perf_counter=lambda: 7.005))
    assert st.ms(7.0) == 5
    quelle = (QUELLE / "morph" / "self_checks" / "self_test.py").read_text(encoding="utf-8")
    ab, bis = quelle.index('@check("ton"'), quelle.index("# -- facts about the PC")
    assert "time.monotonic()" not in quelle[ab:bis]


def test_das_ohr_hoert_die_eigene_stimme_und_nicht_die_von_windows(pc, monkeypatch):
    """Mit dem echten Mund: Er legt seine Töne nach Sprache und Satz ab. Suchte der Test nur nach dem Satz, prüfte er still die Windows-Stimme."""
    from morph.audio.voice import Voice
    m = Voice("", None, N(has_room_for=lambda n: False), language=texts.current_language)
    m._make_sound = lambda sentence: (np.zeros(22050, np.int16), 22050)
    monkeypatch.setattr(st, "windows_sound", lambda *a: pytest.fail("Windows-Stimme statt der eigenen"))
    pc.d.voice = m
    e = laufe(pc, "erkennung")
    assert e["erkennung"].state == st.WORKS and m._sounds == {}


@pytest.mark.parametrize("kaputt, teil", [("gross", "nicht in den Papierkorb legen"), ("endgueltig", "liegt aber nicht im Papierkorb"), ("zurueck", "kam nicht wie vorher")])
def test_papierkorb_geht_nicht_dann_steht_der_grund_da(pc, kaputt, teil, monkeypatch):
    platte = pc.platte
    if kaputt == "gross":
        platte.zu_gross = {"probe.txt"}
    elif kaputt == "endgueltig":  # genau das darf Windows nie tun
        monkeypatch.setattr(platte, "recycle", lambda pfad: os.remove(pfad) or "")
    else:
        monkeypatch.setattr(platte, "rename", lambda von, nach: (_ for _ in ()).throw(PermissionError(13, "zu")))
    e = laufe(pc, "papierkorb")["papierkorb"]
    assert e.state == st.FAILS and teil in e.text and not list(pc.platte.wo["downloads"].iterdir())


@pytest.mark.parametrize("kaputt, teil", [("ort", "Windows nennt mir einen Ordner nicht, oder er liegt im Netz: Downloads."), pytest.param("offen", "Nach dem Ordnen liegt es nicht so, wie es soll: ", marks=pytest.mark.skipif(ON_WINDOWS, reason="the real Windows does not move an open file")), ("zahl", "Nach dem Ordnen liegt es nicht so")])
def test_dateien_ordnen_geht_nicht_dann_steht_der_grund_da_und_nichts_bleibt_liegen(pc, kaputt, teil):
    if kaputt == "ort":
        pc.platte.netz = {str(pc.platte.wo["downloads"])}
    elif kaputt == "offen":  # Windows gäbe auch eine offene Datei her
        pc.platte.open = set()
    else:  # Verschieben überschriebe, was schon da ist
        pc.platte.exists, pc.platte.rename = lambda p: False, os.replace
    e = laufe(pc, "dateien")["dateien"]
    assert e.state == st.FAILS and teil in e.text and not list(pc.platte.wo["downloads"].iterdir())


def test_datenordner_ohne_schreibrecht(pc, monkeypatch):
    echt = Path.write_text

    def nein(self, *a, **kw):
        if self.parent == pc.folder:
            raise PermissionError(13, "Permission denied", str(self))
        return echt(self, *a, **kw)
    monkeypatch.setattr(Path, "write_text", nein)
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(pc.folder.parent))
    nur(monkeypatch, "ordner", "speicher")
    st.check_yourself(pc.d, say=lambda z: None)  # gerade dann braucht er den Bericht
    text = (pc.folder.parent / st.REPORT).read_text(encoding="utf-8")
    assert "Datenordner [ordner]" in text.split("GEHT\n")[0] and "PermissionError" in text and str(pc.folder.parent / st.REPORT) in pc.d.offers[0][1]


# -- Abstürze, Hänger, Folgen ------------------------------------------------------------------------------------------------------------------
def eigene(name, tut, **kw): return st.Check(name, tut, **kw)


def test_absturz_und_haenger_halten_die_naechste_nicht_auf(pc):
    fertig_ = threading.Event()

    def haengt(u):
        fertig_.wait(20)
        u.check_stop()  # wacht er spät auf, fasst er nichts mehr an
        pc.fremde_klicks.append("zu spät")

    def stuerzt(u): return {}["fehlt"]
    u = st.Bench(pc.d)
    t = time.monotonic()
    a, b, c = st.Run(u, [eigene("bild", stuerzt), eigene("tafel", haengt, limit=0.3), eigene("klick", lambda u: "gut")]).start()
    assert time.monotonic() - t < 3
    assert a.state == b.state == st.FAILS and "KeyError" in a.text and "Hängt" in b.text and (c.state, c.text) == (st.WORKS, "gut")
    fertig_.set()
    time.sleep(0.1)
    assert pc.fremde_klicks == [] and "Hängt" in b.text and b.state == st.FAILS


def test_die_stelle_ist_die_im_eigenen_code(pc, monkeypatch):
    pc.kaputt.add("kaputte_maus")
    monkeypatch.setattr(windows.Hand, "_move", lambda self, x, y: windows.parse_keys("quatsch"))
    e = laufe(pc, "klick")["klick"]
    assert "Taste 'quatsch' unbekannt" in e.text and re.search(r"self_test\.py:\d+ _click > windows\.py:\d+ move > windows\.py:\d+ parse_keys$", e.place), e.place


def test_bei_knappem_speicher_keine_zweite_buehne(pc, monkeypatch):
    from morph.self_checks import memory_watch
    monkeypatch.setattr(memory_watch, "measure", lambda: memory_watch.Measured(0.9, 16, 8))
    e = laufe(pc, "buehne", "video", "sperre", "speicher")
    assert e["buehne"].state == e["video"].state == st.SKIPPED and len(pc.buehnen) == 1 and e["sperre"].state == st.WORKS
    assert e["speicher"].state == st.FAILS and "knapp" in e["speicher"].text


def test_wer_wie_viel_speicher_braucht_und_wie_die_bildschirme_heissen(pc, monkeypatch):
    from morph.desktop import window_layouts
    from morph.self_checks import memory_watch
    from morph.self_checks.memory_watch import ITSELF, MODEL, Consumer
    monkeypatch.setattr(memory_watch, "consumers", lambda: [Consumer("geheimes projekt", 3.2), Consumer("", 1.1, ITSELF), Consumer("ollama", 5.0, MODEL)])
    e = laufe(pc, "verbraucher", "schirmnamen")
    assert e["verbraucher"].state == st.WORKS and "1 Programme" in e["verbraucher"].text and "3.2 GB" in e["verbraucher"].text and "geheim" not in e["verbraucher"].text.lower()
    assert e["schirmnamen"].state == st.WORKS and "links und rechts" in e["schirmnamen"].text
    monkeypatch.setattr(memory_watch, "consumers", lambda: [Consumer("", 1.1, ITSELF), Consumer("chrome", 0.0)])  # so sähe es aus, wenn Windows keinen anderen Prozess öffnen lässt
    monkeypatch.setattr(window_layouts, "by_name", lambda m, wort, bei=None: 0)
    e = laufe(pc, "verbraucher", "schirmnamen")
    assert e["verbraucher"].state == e["schirmnamen"].state == st.FAILS
    pc.schirme = pc.schirme[:1]
    assert laufe(pc, "schirmnamen")["schirmnamen"].state == st.SKIPPED


@pytest.mark.parametrize("was, folgen", [("fenster", {"sperre", "buehne", "video", "tafel", "modell", "klick", "tippen"}), ("buehne", {"video", "tafel", "modell"})])
def test_faellt_etwas_grosses_aus_wartet_nicht_jede_pruefung_nochmals_darauf(pc, was, folgen, monkeypatch):
    pc.kaputt.add(was)
    echt = st.Bench.wait
    monkeypatch.setattr(st.Bench, "wait", lambda self, b, s=2.0, takt=0.03: echt(self, b, 0.3 if s > 10 else s, takt))
    e = laufe(pc, "ordner", "mikrofon", was, *folgen)
    schlecht = {n for n, x in e.items() if x.state == st.FAILS}
    assert len(schlecht) == 1 and all(e[n].state == st.SKIPPED and "Ohne" in e[n].text for n in folgen - schlecht)
    assert e["ordner"].state == e["mikrofon"].state == st.WORKS


def test_die_zeit_ist_begrenzt(pc):
    u = st.Bench(pc.d)
    e = st.Run(u, [eigene("bild", lambda u: time.sleep(0.2)), eigene("tafel", lambda u: "")], total_s=0.1).start()
    assert [x.state for x in e] == [st.WORKS, st.SKIPPED] and "Zeit" in e[1].text


# -- Der Nutzer geht vor -------------------------------------------------------------------------------------------------------------------------
def test_stopp_bricht_ab_und_raeumt_auf(pc, monkeypatch):
    nur(monkeypatch, *(namen := ["bild", "einfuegen", "ziehen", "stopp"]))

    def blase(satz):
        if "Text einfügen" in satz:  # mitten drin: Die Zwischenablage ist gerade geliehen
            threading.Timer(0.3, pc.d.stop.set).start()
    pc.d.bubble = blase
    monkeypatch.setattr(st, "ANNOUNCEMENT_S", 0.0)
    monkeypatch.setattr(st, "RESTORE_S", 5.0)
    st.check_yourself(pc.d, say=lambda z: None)
    e = {x.name: x for x in pc.d.self_test_results}
    assert e["stopp"].state == e["ziehen"].state == st.SKIPPED and "Angehalten" in e["ziehen"].text and e["bild"].state == st.WORKS and len(e) == len(namen) + 1
    assert pc.ablage == ("text", KOPIERT) and not pc.fenster.open and pc.held_keys == set() and pc.d.offers == [] and len(pc.d.said) == 1
    assert "angehalten" in (pc.folder / st.REPORT).read_text(encoding="utf-8")


def test_greift_der_nutzer_zur_maus_wartet_er_und_gibt_beim_zweiten_mal_auf(pc):
    mal = []

    def tut(u):
        mal.append(1)
        pc.mouse, pc.tick = (pc.mouse[0] + 200, pc.mouse[1]), pc.tick + 50  # Windows sah eine Eingabe: Es war eine Hand
        u.hand.move(50, 50)
    u = st.Bench(pc.d)
    a, b = st.Run(u, [eigene("klick", tut, by_hand=True), eigene("tippen", lambda u: "nie", by_hand=True)]).start()
    assert len(mal) == 2 and a.state == b.state == st.SKIPPED and "in Gebrauch" in a.text
    maus = pc.mouse
    u.tear_down()
    assert pc.mouse == maus  # und sie bleibt, wo er sie hat


def test_einmal_an_der_maus_ist_kein_abbruch(pc):
    mal = []

    def tut(u):
        mal.append(1)
        if len(mal) == 1:
            pc.mouse, pc.tick = (pc.mouse[0] + 200, pc.mouse[1]), pc.tick + 50
        u.hand.move(200, 200)
        return "ging"
    e, = st.Run(st.Bench(pc.d), [eigene("klick", tut, by_hand=True)]).start()
    assert (e.state, e.text, len(mal)) == (st.WORKS, "ging", 2)


def test_springt_ein_anderes_fenster_nach_vorn_tippt_er_nicht_weiter(pc):
    echt = pc._schreibe

    def schreibe(text):
        echt(text)
        if len(pc.fenster.text) == 30:
            pc.vorn = 5
    pc._schreibe = schreibe
    e = laufe(pc, "tippen")["tippen"]
    assert e.state == st.FAILS and ("anderes Fenster" in e.text or "Assertion" in e.text) and "Meier" not in e.text


def test_was_der_nutzer_inzwischen_kopiert_bleibt(pc):
    def tut(u):
        u.borrow_clipboard()
        u.my_number = u.clipboard.set_text("eigenes Bild oder Text")
        pc._hinein("text", "eben vom Nutzer kopiert")
    st.Run(st.Bench(pc.d), [eigene("einfuegen", tut)]).start()
    assert pc.ablage == ("text", "eben vom Nutzer kopiert")


def test_spiel_im_vollbild_wird_nicht_gestoert(pc):
    pc.kaputt.add("spiel")
    st.check_yourself(pc.d)
    assert "Spiel" in pc.d.said[0] and pc.fenster is None and not (pc.folder / st.REPORT).exists()


# -- Zwischenablage: genau zurück oder gar nicht anfassen ---------------------------------------------------------------------------------------------
class Speicher:
    """kernel32 und user32 für Bilder: Griffe sind Schlüssel in einem Wörterbuch."""

    def __init__(self, formate): self.f = formate  # {(nr, name): bytes oder None}
    def __enter__(self): return self, self, self
    def __exit__(self, *a): return False
    def GetClipboardData(self, nr): return nr if next(v for (n, _), v in self.f.items() if n == nr) else 0
    def GlobalSize(self, g): return len(self.GlobalLock(g))
    def GlobalLock(self, g): return next(v for (n, _), v in self.f.items() if n == g)
    def GlobalUnlock(self, g): pass
    def string_at(self, ort, n): return ort[:n]


@pytest.mark.parametrize("formate, soll", [
    ({(2, ""): None, (8, ""): b"D" * 90, (17, ""): None, (0xC123, "PNG"): b"png"}, {"dib": b"D" * 90, "dazu": {"PNG": b"png"}}),
    ({(15, ""): b"Dateien"}, None), ({(8, ""): b"D", (3, ""): b"Metadatei"}, None), ({(8, ""): b"D", (0xC200, "Embedded Object"): None}, None), ({(0xC123, "PNG"): b"png"}, None)])
def test_ein_kopiertes_bild_ganz_oder_gar_nicht(monkeypatch, formate, soll):
    monkeypatch.setattr(clipboard, "_opened", lambda: Speicher(formate))
    monkeypatch.setattr(clipboard, "_formats", lambda C, u32: list(formate))
    assert st._save_image(clipboard) == soll


def test_kopierte_dateien_bleiben_unberuehrt(pc, monkeypatch):
    pc.ablage = ("anderes", None)
    monkeypatch.setattr(st, "_save_image", lambda a: None)
    e = laufe(pc, "einfuegen", "bildablage")
    assert pc.ablage == ("anderes", None) and pc.folge == 7
    assert e["einfuegen"].state == e["bildablage"].state == st.SKIPPED and "bleibt dort" in e["einfuegen"].text


def test_ein_bild_kommt_nach_dem_test_zurueck(pc, monkeypatch):
    pc.ablage, bild = ("anderes", None), {"dib": b"D" * 90, "dazu": {"PNG": b"png"}}
    monkeypatch.setattr(st, "_save_image", lambda a: dict(bild, dib=bild["dib"] + b"\0\0") if pc.ablage == ("anderes", None) and pc.folge > 7 else bild)  # Windows rundet auf
    zurueck = []
    monkeypatch.setattr(clipboard, "set_content", lambda nr, roh, private, extras: (zurueck.append((nr, roh, private, extras)), pc._hinein("anderes", None)))
    e = laufe(pc, "einfuegen")
    assert e["einfuegen"].state == e["aufgeraeumt"].state == st.WORKS and zurueck == [(8, bild["dib"], True, bild["dazu"])]


def test_kommt_etwas_nicht_zurueck_sagt_es_der_bericht(pc, monkeypatch):
    monkeypatch.setattr(st, "restore_clipboard", lambda *a: (_ for _ in ()).throw(OSError("Die Zwischenablage ist gerade besetzt.")))
    pc.kaputt.add("bleibt_offen")
    e = laufe(pc, "einfuegen")
    assert e["einfuegen"].state == st.WORKS and e["aufgeraeumt"].state == st.FAILS
    assert "gerade besetzt" in e["aufgeraeumt"].text and "Testfenster" in e["aufgeraeumt"].text


# -- Der Bericht ----------------------------------------------------------------------------------------------------------------------------------
def test_saeuberer_nimmt_alles_private_heraus():
    s = st.Cleaner([FREMDER_TITEL, GESAGT, "Word", self_test_window.TITLE], {"USERNAME": "Mia", "COMPUTERNAME": "MIA-LAPTOP"})
    # zusammengesetzt, damit hier nichts wie ein echter Schlüssel oder Pfad aussieht
    laufwerk, zuhause, mail, schluessel, lang = "C:" + "\\Us" + "ers", "/ho" + "me", "mia" + "@example.com", "sk-" + "ant-api03-abcDEF", "abcd1234" * 4
    t = s(rf"OSError: {laufwerk}\Mia\AppData\x.py und {laufwerk}\\mia Muster\\y, {zuhause}/mia/z, {FREMDER_TITEL.upper()}, {mail}, {schluessel}, AIzaSyA1234567890x, "
          rf"Bearer abc.def, https://x.ch/?t=1, Mias Headset, MIA-LAPTOP, {GESAGT}, Word und Miami, {lang}, Morph Selbsttest")
    for weg in ("Mia\\", "mia\\", "Muster", "/mia", "example", "sk-ant", "AIza", "abc.def", "x.ch", "Mias", "LAPTOP", "Meier", "MEIER", "Ärztin", "abcd1234"):
        assert weg not in t, (weg, t)
    assert "Word und Miami" in t and "Morph Selbsttest" in t and "~\\AppData" in t


def test_ein_fehler_mit_privatem_inhalt_kommt_gesaeubert_an(pc, monkeypatch):
    home = "C:" + "\\Us" + "ers\\Mia"  # not the real one: a test run on Windows lives in a folder below it
    def tut(u): raise RuntimeError(f"Fenster '{FREMDER_TITEL}' in {home}/x, Schlüssel {'sk-' + 'ant-api03-geheim'}")
    monkeypatch.setattr(st, "CHECKS", [eigene("bild", tut)])
    st.check_yourself(pc.d, say=lambda z: None)
    text = (pc.folder / st.REPORT).read_text(encoding="utf-8")
    assert "RuntimeError: Fenster '[...]' in ~/x, Schlüssel [Schlüssel]" in text


def test_der_letzte_bericht_bleibt_daneben(tmp_path):
    assert st.write("eins", tmp_path) == tmp_path / st.REPORT
    st.write("zwei", tmp_path)
    st.write("drei", tmp_path)
    assert (tmp_path / st.REPORT).read_text() == "drei" and (tmp_path / st.PREVIOUS).read_text() == "zwei" and len(list(tmp_path.iterdir())) == 2


@pytest.mark.parametrize("nicht, aus, teile", [(0, 0, ["alles geht"]), (0, 1, ["eines liess sich hier nicht prüfen"]), (0, 3, ["3 Dinge liessen"]), (1, 0, ["eines geht nicht: Stimme"]),
                                               (2, 5, ["2 Dinge gehen nicht: Stimme, Wer macht Ton"]), (6, 0, ["6 Dinge", "und weitere"])])
def test_am_schluss_ein_zwei_saetze_und_wo_die_datei_liegt(nicht, aus, teile):
    namen = [p.name for p in st.CHECKS]
    e = [st.Result(n, st.FAILS) for n in namen[:nicht]] + [st.Result(n, st.SKIPPED) for n in namen[nicht:nicht + aus]] + [st.Result("video", st.WORKS)]
    satz = st.closing_sentence(e, Path("/x/Dirigent") / st.REPORT)
    assert all(t in satz for t in teile) and satz.endswith(f"{st.REPORT} im Datenordner.") and satz.count(". ") == 1


def test_angaben_fehlt_eine_steht_der_fehler_da(pc, monkeypatch):
    monkeypatch.setattr(st, "graphics_cards", lambda: "NVIDIA GeForce RTX 4060")
    monkeypatch.setattr(st, "scaling", lambda l, o: "150" if l else "100")
    w = dict(st.facts(pc.d.config, pc.d, {"claude": "2.1.353", "mikrofon": "Headset (Webcam)", "mikrofon_standard": "Realtek", "zeichnet": "ANGLE (NVIDIA)"}))
    assert w["Bildschirme"] == "1: 1280x720 bei (0,0), 100 %; 2: 1440x900 bei (1280,0), 150 %" and "ANGLE" in w["Grafikkarte"] and "2.1.353" in w["Denkt über"]
    assert w["Mikrofon"].startswith("Headset (Webcam); Standard von Windows: Realtek") and re.search(r"Code [0-9a-f]{8}$", w["Fassung"])
    monkeypatch.setattr(st, "graphics_cards", lambda: 1 / 0)
    assert "ZeroDivisionError" in dict(st.facts(pc.d.config, pc.d))["Grafikkarte"]
    assert len(st.facts(pc.d.config)) == len(w)  # auch ohne Hauptprogramm (Konsole, Stufe system)


def test_code_kennung_ist_auf_beiden_pcs_dieselbe(tmp_path):
    for name, umbruch in (("a", b"\n"), ("b", b"\r\n")):
        (tmp_path / name / "web").mkdir(parents=True)
        (tmp_path / name / "x.py").write_bytes(b"eins" + umbruch + b"zwei")
        (tmp_path / name / "web" / "y.js").write_bytes(b"drei" + umbruch)
    a = st.code_id(tmp_path / "a")
    assert a == st.code_id(tmp_path / "b")
    (tmp_path / "b" / "web" / "y.js").write_bytes(b"vier")
    assert a != st.code_id(tmp_path / "b")


# -- Texte, Befehle, Menü ------------------------------------------------------------------------------------------------------------------------------
def test_jede_pruefung_und_jeder_satz_hat_einen_text():
    quelle = (QUELLE / "morph" / "self_checks" / "self_test.py").read_text(encoding="utf-8")
    code = quelle.split('"""', 2)[2]
    schluessel = {k for k in re.findall(r"""["'](kon\.s\.[a-z_.]+)["']""", code)} | {f"kon.s.n.{p.name}" for p in st.CHECKS} | {"kon.s.n.aufgeraeumt"}
    schluessel |= {f"kon.s.a.ohne_{w}" for w in re.findall(r'_once\(\s*"(\w+)"', code)}
    assert len(schluessel) > 120 and not {k for k in schluessel if k not in texts.TEXTS}
    alle = {k for k in texts.TEXTS if k.startswith("kon.s.")}
    assert not {k for k in alle if k not in schluessel and not re.match(r"kon\.s\.(kopf|w|\w+_name)", k)}  # nichts Verwaistes
    assert len({p.name for p in st.CHECKS}) == len(st.CHECKS)
    assert not [name for name, _ in st.facts(configuration.read()) if name.startswith("kon.")]


@pytest.mark.parametrize("satz, teil", [("Prüf dich", "los"), ("Check yourself", "los"), (app.SELF_TEST, "los"), ("Zeig deinen Prüfbericht", "zeigen"), ("Show your check report", "zeigen")])
def test_der_satz_geht_in_beiden_sprachen_und_im_menue(satz, teil):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("pruefdich", (teil,)) and understanding.only_with_key(b) == ("einstellung" if teil == "los" else "") and understanding.only_with_key(b, False) == ""


def test_im_menue_der_app_und_in_der_hilfe():
    quelle = Path(app.__file__).read_text(encoding="utf-8")
    assert 'add_entry(menu, "Prüf dich (rund eine Minute)", lambda: self.send_command(SELF_TEST))' in quelle
    assert app.menu_text("Prüf dich (rund eine Minute)", "en") == "Check yourself (about a minute)"
    assert help_topics.OFFERED_COMMANDS["pruefdich"][0] == app.SELF_TEST


def test_vom_satz_bis_zum_selbsttest_ohne_claude(bau, monkeypatch):  # noqa: F811
    rufe = []
    monkeypatch.setattr(st, "check_yourself", lambda d, was, say: rufe.append((was, d.is_busy())) or True)
    d = bau()
    d.take_sentence("Prüf dich", True)
    fertig(d)
    assert rufe == [("los", True)] and d.claude.auftraege == []  # als Auftrag: "Stopp" und zweimal Escape gelten
    d.take_sentence("Morph, prüf dich", False)  # über das Weckwort fragt er zuerst, das kann auch ein Video sagen
    fertig(d)
    assert len(rufe) == 1 and "prüf dich»: Soll ich das tun?" in d.voice.said[-1]
    d.take_sentence("Ja", True)
    fertig(d)
    assert len(rufe) == 2


def test_stuerzt_der_selbsttest_selbst_ab_geht_nichts_an_claude(pc, monkeypatch):
    monkeypatch.setattr(st, "Bench", lambda d: 1 / 0)
    assert st.check_yourself(pc.d) is True and "ZeroDivisionError" in pc.d.said[-1]


def test_an_der_konsole_sagt_der_rueckgabewert_ob_alles_geht(pc, monkeypatch):
    nur(monkeypatch, "ordner", "bild")
    d, enden = pc.d, []
    d.watch_keys, d.is_busy, d.stage = lambda: None, lambda: False, N(end=lambda: enden.append("buehne"))
    d.ways["abo"].close = lambda: enden.append("abo")
    d.run_task = lambda text, b: (b.kind, st.check_yourself(d, *b.parts, say=lambda z: None))
    assert st.at_the_console(d) == 0 and enden == ["abo", "buehne"]
    assert d.offers == [] and "alles geht" in d.said[-1]  # dort gibt es keine Rückfrage
    pc.kaputt.add("schwarz")
    assert st.at_the_console(d) == 1


def test_zeig_deinen_pruefbericht(pc, monkeypatch):
    angeboten = []
    pc.d.everyday = N(_offer=lambda *a: angeboten.append(a))
    st.check_yourself(pc.d, "zeigen")
    assert angeboten == [("Prüf dich", "Es gibt noch keinen Bericht. Soll ich mich prüfen?")]
    (pc.folder / st.REPORT).write_text("x")
    offen = []
    monkeypatch.setattr(st, "sys", N(platform="win32"))
    monkeypatch.setattr(st.subprocess, "Popen", offen.append)
    st.check_yourself(pc.d, "zeigen")
    assert offen == [f'explorer /select,"{pc.folder / st.REPORT}"'] and st.REPORT in pc.d.blasen[-1]


# -- Testfenster und Bühne: die Seite mit Qt --------------------------------------------------------------------------------------------------------------
class QtDing:
    """Nimmt jeden Aufruf an, wie ein Fenster von Qt; was die Tests wissen wollen, steht unten."""
    def __init__(self, *a): self.masse = (900, 560)
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **kw: None
    def width(self): return self.masse[0]
    def height(self): return self.masse[1]
    def winId(self): return 4711
    def devicePixelRatioF(self): return 1.25


def qt(monkeypatch):
    """Gerade so viel PySide6, dass haupt() von Testfenster und Bühne einmal ganz durchläuft: Fehler im Namen fielen sonst erst unter Windows auf."""
    class Signal:
        def __init__(self, *arten): self.an = []
        def connect(self, f): self.an.append(f)
        def emit(self, *a): [f(*a) for f in self.an]

    class QObject(QtDing):
        def __init__(self, *a):
            super().__init__(*a)
            for name, wert in vars(type(self)).items():
                if isinstance(wert, Signal):
                    setattr(self, name, Signal())

    class Anwendung(QtDing):
        bild = None
        def __init__(self, *a): self.filter, self.zu, Anwendung.jetzt = [], threading.Event(), self
        def installEventFilter(self, f): self.filter.append(f)
        def quit(self): self.zu.set()
        def exec(self): return 0 if self.zu.wait(10) else 1
        @staticmethod
        def clipboard(): return N(image=lambda: Anwendung.bild)

    class QPlainTextEdit(QtDing):
        def toPlainText(self): return "Grüezi"

    class Uhr(QtDing):
        def __init__(self): self.timeout = Signal()
        @staticmethod
        def singleShot(ms, f): f() if ms < 60_000 else None

    class Seite(QtDing):
        renderProcessTerminated = Signal()  # noqa: N815 (Qt-Name)

        def runJavaScript(self, js, *mehr):
            if len(mehr) == 1:
                raise TypeError("diese Fassung will die Welt")
            if mehr:
                mehr[1]('{"bilder": 3, "karte": "RTX"}')

    class Ansicht(QtDing):
        def __init__(self): self.loadFinished = Signal()
        def setPage(self, s): self._seite = s
        def page(self): return self._seite
        def setHtml(self, html): self.loadFinished.emit(True)
        def focusProxy(self): return None

    class Aufzaehlung(type):
        def __getattr__(cls, name): return cls if name[0].isupper() else 0
        def __or__(cls, andere): return cls

    class Alles(metaclass=Aufzaehlung): pass
    ereignis = N(Type=N(MouseButtonPress=2, MouseButtonRelease=3, MouseButtonDblClick=4, KeyPress=6))
    module = {"QtCore": {"QEvent": ereignis, "QObject": QObject, "Qt": N(WindowType=Alles, Key=N(Key_Escape=27), **{n: Alles for n in ("FramelessWindowHint", "WindowStaysOnTopHint", "Tool", "WindowTransparentForInput",
                         "WindowDoesNotAcceptFocus", "NoDropShadowWindowHint", "WA_TranslucentBackground", "WA_ShowWithoutActivating", "WA_TransparentForMouseEvents")}), "QTimer": Uhr, "Signal": Signal, "QBuffer": QtDing, "QRect": QtDing},
              "QtGui": {"QColor": QtDing, "QPainter": QtDing, "QCursor": N(pos=lambda: N(x=lambda: 1, y=lambda: 2))}, "QtWebEngineCore": {"QWebEnginePage": Seite}, "QtWebEngineWidgets": {"QWebEngineView": Ansicht},
              "QtWidgets": {"QApplication": Anwendung, "QLabel": QtDing, "QLineEdit": type("L", (QtDing,), {"EchoMode": Alles}), "QPlainTextEdit": QPlainTextEdit, "QPushButton": QtDing, "QWidget": QtDing}}
    for name, inhalt in module.items():
        modul = types.ModuleType(f"PySide6.{name}")
        vars(modul).update(inhalt)
        monkeypatch.setitem(sys.modules, f"PySide6.{name}", modul)
    monkeypatch.setitem(sys.modules, "PySide6", types.ModuleType("PySide6"))
    return Anwendung


def spiele(monkeypatch, modul, *zeilen, dazwischen=lambda: None):
    """haupt() mit diesen Zeilen auf der Eingabe; gibt, was es antwortet."""
    class Eingabe:
        def reconfigure(self, **kw): pass
        def __iter__(self):
            for z in zeilen:
                yield __import__("json").dumps(z) + "\n"
                if z.get("art") == "leere":
                    dazwischen()

    class Ausgabe(io.StringIO):
        def reconfigure(self, **kw): pass
    aus = Ausgabe()
    monkeypatch.setattr(modul, "sys", N(platform="linux", argv=["x"], stdin=Eingabe(), stdout=aus, stderr=io.StringIO()))
    monkeypatch.setattr("signal.signal", lambda *a: None)
    assert modul.main() == 0
    return {d["nr"]: d for d in map(__import__("json").loads, aus.getvalue().splitlines())}


def test_das_echte_testfenster_laeuft_einmal_ganz_durch(monkeypatch):
    anwendung = qt(monkeypatch)
    anwendung.bild = N(isNull=lambda: False, width=lambda: 320, height=lambda: 200, pixelColor=lambda x, y: N(red=lambda: 255, green=lambda: 0, blue=lambda: 170))

    def klicke():
        merker, = anwendung.jetzt.filter
        for art, fenster in ((2, True), (2, False), (6, True), (3, True), (99, True)):  # einmal je Ereignis, nur beim Fenster selbst
            assert merker.eventFilter(N(isWindowType=lambda f=fenster: f), N(type=lambda a=art: a, position=lambda: N(x=lambda: 12.5, y=lambda: 7), key=lambda: 27)) is False
    a = spiele(monkeypatch, self_test_window, {"art": "zeige", "nr": 1, "titel": "T", "hinweis": "H"}, {"art": "hinweis", "text": "x"}, {"art": "titel", "nr": 2, "titel": "U"}, {"art": "leere", "nr": 3},
               {"art": "stand", "nr": 4}, {"art": "ablage", "nr": 5}, dazwischen=klicke)
    assert not [d for d in a.values() if "fehler" in d], a
    assert a[1]["hwnd"] == 4711 and a[1]["pid"] and a[4]["text"] == "Grüezi" and a[4]["dpr"] == 1.25 and a[4]["ziel"] == [690, 370, 48, 48]
    assert a[4]["ereignisse"] == [{"art": "runter", "x": 12.5, "y": 7}, {"art": "esc"}, {"art": "hoch", "x": 12.5, "y": 7}]
    assert a[5]["bild"] == [320, 200] and a[5]["farbe"] == [255, 0, 170]


def test_die_echte_buehne_misst_und_meldet_ihre_nummer(monkeypatch, capsys):
    stage.report_number()
    erste = stage.read_answer_line(capsys.readouterr().out)
    assert erste["nr"] == 0 and erste["pid"] == __import__("os").getpid()
    assert "    report_number()\n    sys.exit(main())" in Path(stage.__file__).read_text(encoding="utf-8")
    qt(monkeypatch)
    a = spiele(monkeypatch, stage, {"art": "messen", "nr": 1, "ms": 500}, {"art": "sage", "text": "x"})
    assert a[1] == {"art": "antwort", "nr": 1, "ok": True, "messung": {"bilder": 3, "karte": "RTX"}}


def test_testfenster_antwortet_immer():
    f = N(show_page=lambda t, h: 42, state=lambda: {"dpr": 1.5}, clipboard_image=lambda: 1 / 0, set_title=lambda t: None, set_hint=lambda t: None, clear=lambda: None)
    assert self_test_window.operate(f, '{"art": "zeige", "nr": 1}')["hwnd"] == 42 and self_test_window.operate(f, '{"art": "stand", "nr": 2}') == {"dpr": 1.5, "nr": 2}
    assert "ZeroDivisionError" in self_test_window.operate(f, '{"art": "ablage", "nr": 3}')["fehler"] and "unbekannt" in self_test_window.operate(f, '{"art": "x", "nr": 4}')["fehler"]
    assert self_test_window.operate(f, "kaputt") is None and self_test_window.operate(f, "[]") is None and self_test_window.operate(f, '{"art": "leere"}') is None


KIND = """
import json, sys
sys.path.insert(0, {wurzel!r})
from types import SimpleNamespace as N
from morph.self_checks import self_test_window as t
f = N(show_page=lambda a, b: 7, state=lambda: dict(text="Äö €"), clipboard_image=lambda: 1 / 0, clear=lambda: sys.exit("Qt ist weg"), set_title=print, set_hint=print)
for zeile in sys.stdin:
    if (a := t.operate(f, zeile)) is not None:
        print(json.dumps(a), flush=True)
"""


def test_testfenster_ueber_einen_echten_prozess():
    f = self_test_window.SelfTestWindow([sys.executable, "-c", KIND.format(wurzel=str(QUELLE))])
    try:
        f.show_page("Hallo")
        assert f.hwnd == 7 and f.pid and f.state()["text"] == "Äö €"
        with pytest.raises(OSError, match="ZeroDivisionError"):
            f.ask("ablage")
        with pytest.raises(OSError, match="Qt ist weg|antwortet nicht"):
            f.clear()
    finally:
        f.close()
    assert f.process.poll() is not None


def test_plan_hat_platz_auf_kleinen_und_grossen_schirmen():
    for b, h in ((1024, 560), (1280, 640), (1920, 1032), (3440, 1392)):
        p, (l, o, r, u) = self_test_window.layout(b, h), self_test_window.empty_area(b, h)
        alle = [v for k, v in p.items() if k != "hinweis"]
        assert all(x >= 0 and y >= 0 and x + bb <= b and y + hh <= h for x, y, bb, hh in alle)
        assert l > p["feld"][0] + p["feld"][2] and r < p["ziel"][0] and r - l >= 330 and u - o >= 150  # Ziehen und Kreis haben Platz


def test_buehne_meldet_ihre_wirkliche_prozessnummer():
    b = object.__new__(stage.Stage)
    b.log, b._answers, b._answer_came, b._pid, b.on_circled, gemeldet = None, {}, threading.Condition(), 0, None, []
    b.on_pid, b._closing = gemeldet.append, True
    b.process = N(pid=11, stdout=['{"art": "antwort", "nr": 0, "pid": 22}\n', '{"art": "antwort", "nr": 3, "ok": true}\n'])
    assert b.pid == {11}
    b._read_lines(b.process)
    assert b.pid == {11, 22} and gemeldet == [22] and b._answers == {3: {"art": "antwort", "nr": 3, "ok": True}}


def test_zittern_faellt_auf_und_eine_bewegte_maus_nicht(pc, monkeypatch):
    """Wandert die Maus von selbst, darf das nicht als "in Gebrauch" untergehen; bewegt der Nutzer sie, ist es kein Zittern."""
    assert not next(p for p in st.CHECKS if p.name == "zittern").by_hand
    orte = iter(range(0, 100_000, 30))
    monkeypatch.setattr(pc, "GetCursorPos", lambda p: (setattr(p._obj, "x", next(orte)), setattr(p._obj, "y", 5), 1)[-1])
    e = laufe(pc, "zittern")
    assert e["zittern"].state == st.SKIPPED
