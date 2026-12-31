"""Zufallstest: Das echte Hauptprogramm (Dirigent samt __init__, Tastenschleife, Stimme, Abo-Weg, Werkzeug-Dienst, Karte), Tausende von Ereignissen in
zufälliger Reihenfolge und zu ungünstigen Zeiten, und danach wird geprüft, was immer gelten muss.

    python3 tests/zufall.py --start 7 --schritte 400          ein Lauf mit diesem Startwert
    python3 tests/zufall.py --start 1 --runs 50 --steps 400   fifty runs with the start values 1 to 50, each in a process of its own

Nachgebaut sind nur Windows (Fenster, Maus, Tasten, Elemente), das Mikrofon, der Ton der Stimme und Claude. Die Uhr läuft schneller (--faktor), sonst wartete der
Test nur: time.monotonic und time.sleep, dazu die Wartezeiten in threading und queue. Alles andere, auch jede Frist im Programm, ist echt.
Was geschieht, bestimmt der Startwert; wann genau die Fäden drankommen, das Betriebssystem. Ein Fund wiederholt sich darum meist, nicht immer: Die letzten
Ereignisse und Zeilen des Protokolls stehen dabei, daraus wird ein kleiner eigener Test (test_wettlauf.py).

Immer ein eigener Prozess: Er stellt die Uhr und die Sperren des ganzen Prozesses um.
"""
from __future__ import annotations

import argparse
import asyncio  # noqa: F401  (on Windows it subclasses subprocess.Popen, which is replaced below)
import collections
import contextlib
import faulthandler
import io
import json
import os
import queue
import random
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace as N

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent), str(HIER)]
ECHT = N(monotonic=time.monotonic, sleep=time.sleep, stdout=sys.stdout, Lock=threading.Lock, RLock=threading.RLock)
FAKTOR = 10.0
GNADE_S = 0.06  # wirkliche Sekunden: Wer die Prüfung auf Stopp eben hinter sich hatte, darf noch zu Ende klicken


# -- die Uhr -----------------------------------------------------------------------------------------------------------------------------
def schneller(faktor: float) -> None:
    anfang = ECHT.monotonic()
    def jetzt(): return anfang + (ECHT.monotonic() - anfang) * faktor
    def kurz(s): return None if s is None else s / faktor
    time.monotonic, time.sleep = jetzt, lambda s: ECHT.sleep(max(s, 0) / faktor)
    warte, trete_bei = threading.Condition.wait, threading.Thread.join
    threading.Condition.wait = lambda self, timeout=None: warte(self, kurz(timeout))
    threading.Thread.join = lambda self, timeout=None: trete_bei(self, kurz(timeout))
    threading._time = queue.time = jetzt
    diene = socketserver.BaseServer.serve_forever
    socketserver.BaseServer.serve_forever = lambda self, poll_interval=0.5: diene(self, poll_interval / faktor)


# -- Sperren: in welcher Reihenfolge werden sie genommen, wie lange gehalten? -------------------------------------------------------------------
class Sperren:
    """Merkt sich für jede Sperre des Programms, welche davor schon gehalten wurden. Nehmen zwei Fäden zwei Sperren in verschiedener Reihenfolge, können sie sich
    für immer blockieren, auch wenn es in diesem Lauf nicht geschah. Sperren derselben Zeile im Code gelten als eine."""
    def __init__(self):
        self.kanten: dict[tuple[str, str], str] = {}
        self.gehalten: dict[str, float] = collections.defaultdict(float)
        self.open: dict[int, tuple[str, str, float]] = {}
        self._mein = threading.local()
        self.stoert = None  # vor jeder Sperre: Hier könnte das Betriebssystem den Faden gerade anhalten

    def liste(self) -> list: return self._mein.__dict__.setdefault("liste", [])

    def nahm(self, s, blockierend: bool) -> None:
        l = self.liste()
        if blockierend and not any(x is s for x, _ in l):
            for x, _ in l:
                if x.wo != s.wo and (x.wo, s.wo) not in self.kanten:
                    self.kanten[(x.wo, s.wo)] = "".join(traceback.format_stack(sys._getframe(2), 7))
        l.append((s, time.monotonic()))
        self.open[id(s)] = (s.wo, threading.current_thread().name, time.monotonic())

    def gab(self, s) -> None:
        l = self.liste()
        i = next((i for i in range(len(l) - 1, -1, -1) if l[i][0] is s), None)
        if i is not None:
            _, seit = l.pop(i)
            if not any(x is s for x, _ in l):
                self.gehalten[s.wo] = max(self.gehalten[s.wo], time.monotonic() - seit)
                self.open.pop(id(s), None)

    def wache(self, wo: str, ab_s: float, liste: list) -> None:
        """Woran hängt, wer diese Sperre lange hält? Ein eigener Faden sieht nach."""
        while True:
            time.sleep(0.4)
            for w, name, seit in list(self.open.values()):
                if w.startswith(wo) and time.monotonic() - seit > ab_s:
                    faden = next((t.ident for t in threading.enumerate() if t.name == name), None)
                    f = sys._current_frames().get(faden)
                    stapel = [z for z in traceback.extract_stack(f) if "zufall" not in z.filename and "threading" not in z.filename] if f else []
                    liste.append(" < ".join(f"{Path(z.filename).name}:{z.lineno} {z.name}" for z in reversed(stapel[-6:])))

    def kreise(self) -> list[tuple[str, str]]:
        """Paare, die in beiden Richtungen vorkommen (auch über Dritte)."""
        nach = collections.defaultdict(set)
        for a, b in list(self.kanten):
            nach[a].add(b)

        def erreicht(a, b, seen):
            return b in nach[a] or any(erreicht(x, b, seen | {x}) for x in nach[a] - seen)
        return [(a, b) for a, b in list(self.kanten) if erreicht(b, a, {b})]

    def bauart(self, echte):
        sperren = self

        class Sperre:
            def __init__(self, wo): self._l, self.wo = echte(), wo
            def acquire(self, blocking=True, timeout=-1):
                if sperren.stoert is not None and blocking:
                    sperren.stoert()
                ok = self._l.acquire(blocking, timeout / FAKTOR if timeout > 0 else timeout)
                if ok:
                    sperren.nahm(self, blocking and timeout < 0)
                return ok
            def release(self):
                sperren.gab(self)
                self._l.release()
            def __enter__(self): self.acquire()
            def __exit__(self, *a): self.release()
            def locked(self): return self._l.locked()

        def neu():
            f = sys._getframe(1)
            if not str(f.f_globals.get("__name__", "")).startswith("morph"):
                return echte()
            return Sperre(f"{Path(f.f_code.co_filename).name}:{f.f_lineno}+{f.f_lasti}")  # f_lasti: mehrere in einer Zeile
        return neu

    def an(self) -> None:
        threading.Lock, threading.RLock = self.bauart(ECHT.Lock), self.bauart(ECHT.RLock)


# -- Windows ----------------------------------------------------------------------------------------------------------------------------------
class Rechner:
    """Ein kleiner PC: Fenster mit Knöpfen und Feldern, Maus, Tasten, Zwischenablage, ein oder zwei Bildschirme. Manchmal träge."""
    PROGRAMME = [("winword.exe", "Bericht - Word"), ("chrome.exe", "Übung 3 - Google Chrome"), ("notepad.exe", "Unbenannt - Editor"), ("outlook.exe", "Neue Nachricht - Outlook"), ("explorer.exe", "Downloads")]
    KNOEPFE = [("button", "Weiter"), ("button", "Speichern"), ("edit", "Name"), ("menuitem", "Datei"), ("button", "Senden"), ("button", "Löschen"), ("hyperlink", "Mehr dazu"), ("checkbox", "Haken")]
    ZWEI = [(0, 0, 800, 500), (800, 0, 640, 480)]

    def __init__(self, rng):
        from morph.desktop.windows import Window
        self.rng, self.Fenster = rng, Window
        self.schirme, self.mouse, self.held_keys, self.getippt, self.ablage, self.nr = list(self.ZWEI), (400, 250), set(), set(), ("text", "alt"), 1
        self.fenster = [Window(100 + i, t, p, 10 + 20 * i, 10 + 20 * i, 700 + 10 * i, 450, False) for i, (p, t) in enumerate(self.PROGRAMME)]
        self.felder: dict[tuple, str] = {}
        self.fokus: tuple | None = None
        self.clicks = self.keys = self.finishing = 0
        self.clicked_at, self.pixel, self.spiel, self.traegheit = (0, 0), 0, False, 1.0
        self.taten: collections.deque = collections.deque(maxlen=4000)
        self.bei_tat = lambda was, ding: None

    def traege(self, hoechstens: float = 0.4, haengt: bool = True) -> None:
        if self.rng.random() < 0.12 * self.traegheit:
            time.sleep(self.rng.random() * (8.0 if haengt and self.rng.random() < 0.05 else hoechstens))  # selten hängt Windows richtig

    def tue(self, was: str, *ding) -> None:
        self.taten.append((time.monotonic(), was, ding))
        self.pixel += 1
        self.bei_tat(was, ding)

    def vorn(self): return self.fenster[0] if self.fenster else self.Fenster(0, "", "", 0, 0, 0, 0, False)
    def bei(self, hwnd): return next((f for f in list(self.fenster) if f.hwnd == hwnd), None)
    def nach_vorn(self, hwnd):
        f = self.bei(hwnd)
        if f is not None:
            self.fenster, self.fokus = [f, *(x for x in self.fenster if x.hwnd != hwnd)], None
        return f is not None

    def places(self, f):
        """Die Elemente eines Fensters: (typ, name, x, y)."""
        return [(typ, name, f.left + 60 + 130 * (i % 4), f.top + 60 + 60 * (i // 4)) for i, (typ, name) in enumerate(self.KNOEPFE)]

    def unter(self, x, y):
        f = next((f for f in list(self.fenster) if not f.minimized and f.left <= x < f.right and f.top <= y < f.bottom), None)
        e = next(((t, n, ex, ey) for t, n, ex, ey in self.places(f) if abs(ex - x) <= 50 and abs(ey - y) <= 14), None) if f else None
        return f, e

    def click(self, x, y, echt=True):
        f, e = self.unter(x, y)
        if f is None:
            return
        if f is not self.vorn():
            self.nach_vorn(f.hwnd)
        self.fokus = (f.hwnd, e[1]) if e and e[0] == "edit" else None
        if e and e[1] == "Speichern" and self.rng.random() < 0.3:  # ein Dialog geht auf
            self.nr += 1
            self.fenster.insert(0, self.Fenster(200 + self.nr, "Speichern unter", f.process, 100, 100, 600, 400, False))
        elif e and f.title == "Speichern unter":
            self.fenster = [x for x in self.fenster if x.hwnd != f.hwnd]


def lage(pc, f, e):
    from morph.safety.gatekeeper import Target
    return Target(f.process, f.title, e[1], e[0]) if f is not None and e else Target(f.process, f.title, "", "pane") if f is not None else Target()


def windows_anschliessen(pc: Rechner) -> None:
    """Alles, was sonst Windows ist. Danach baut Morph.__init__ alles wie am PC zusammen."""
    import morph.desktop.windows as w
    from morph.desktop import clipboard, apps, eyes, images, uia, uia_text
    from morph.overlay import sticky_marks
    from morph.audio import audio_inputs
    from morph.self_checks import memory_watch
    from morph.desktop.uia import Element

    class U32:
        def GetForegroundWindow(self): return pc.vorn().hwnd
        def WindowFromPoint(self, p):
            f, _ = pc.unter(p.x, p.y)
            return f.hwnd if f else 0
        def IsWindowVisible(self, h): return pc.bei(h) is not None
        def IsIconic(self, h): return bool((f := pc.bei(h)) and f.minimized)
        def GetDpiForSystem(self): return 96
        def __getattr__(self, name): return lambda *a: 0
    w.user32, w.kernel32, w.dwmapi, w.shell32 = U32(), U32(), U32(), U32()

    class Hand(w.Hand):
        def cursor(self): return pc.mouse
        def _move(self, x, y):
            time.sleep(0.01)
            pc.mouse = (x, y)
            self.last_spot = (x, y)

    def sende(liste):
        if any(e.type == 0 and e.u.mi.dwFlags & 0x0002 or e.type == 0 and e.u.mi.dwFlags & 0x0008 for e in liste):
            f, e = pc.unter(*pc.mouse)
            pc.tue("klick", e[1] if e else "", f.title if f else "")
            pc.click(*pc.mouse)
        elif any(e.type == 1 for e in liste):
            pc.tue("tasten", len(liste))
            unten = [e.u.ki for e in liste if e.type == 1 and not e.u.ki.dwFlags & 2]
            text = "".join(chr(k.wScan) for k in unten if k.dwFlags & 4)
            if [k.wVk for k in unten] == [17, 86] and pc.ablage[0] == "text":  # Strg+V
                text = pc.ablage[1]
            if pc.fokus:
                pc.felder[pc.fokus] = (pc.felder.get(pc.fokus, "") + text)[-400:]
        elif any(e.type == 0 and e.u.mi.dwFlags & 0x1800 for e in liste):
            pc.tue("rad")
    w.Hand, w._send = Hand, sende

    class Mausweg:
        pressed = False
        def __init__(self): self._finished = []
        def switch_on(self): self._finished = []
        def switch_off(self):
            if pc.rng.random() < 0.1:  # er hat etwas umkreist
                x, y = pc.mouse
                self._finished.append([(x, y), (x + 60, y), (x + 60, y + 40), (x, y + 40)])
        def stroke(self): return []
        def take_finished(self):
            aus, self._finished = self._finished, []
            return aus
    w.MousePath = Mausweg

    def rahmen(h):
        f = pc.bei(h)
        return w.RECT(f.left, f.top, f.right, f.bottom) if f else w.RECT(0, 0, 0, 0)

    def getippt(name):
        try:
            pc.getippt.remove(name)  # in einem Zug: Ein Druck zwischen Nachsehen und Löschen ginge sonst verloren
            return True
        except KeyError:
            return name in pc.held_keys

    def setze(hwnd, x, y, b, h, nach_oben=True):
        if f := pc.bei(hwnd):
            pc.tue("rechteck", f.title)
            pc.fenster = [replace(f, left=x, top=y, right=x + b, bottom=y + h) if g.hwnd == hwnd else g for g in pc.fenster]
        return x, y, x + b, y + h

    def platziere(hwnd, platz):
        pc.tue("platziere", platz)
        pc.traege()
        return pc.nach_vorn(hwnd)

    def schliesse(hwnd):
        pc.tue("schliesse")
        if len(pc.fenster) > 3:
            pc.fenster = [f for f in pc.fenster if f.hwnd != hwnd]
    for name, f in dict(
            is_pressed=lambda n: n in pc.held_keys, was_pressed=getippt, full_screen_game=lambda: pc.spiel, visible_frame=rahmen, title_of=lambda h: f.title if (f := pc.bei(h)) else "",
            process_of=lambda h: f.process if (f := pc.bei(h)) else "", root=lambda h: h, all_windows=lambda without_pids=(), untitled=False: list(pc.fenster), hidden_windows=lambda: set(), bring_to_front=pc.nach_vorn,
            monitors=lambda: [{"bereich": (l, o, l + b, o + h), "arbeit": (l, o, l + b, o + h - 20)} for l, o, b, h in pc.schirme], set_rect=setze, place_window=platziere, close_window=schliesse,
            move_to_monitor=lambda hwnd, arbeit: (pc.tue("auf_monitor"), True)[1], program_path=lambda h: "", keep_awake=lambda an: True, explorer_path=lambda h: "", explorer_selection=lambda h: (),
            process_of_pid=lambda p: "", key_for_character=lambda z: [65]).items():
        setattr(w, name, f)

    # Elemente
    def lage_bei(x, y):
        pc.traege()
        return lage(pc, *pc.unter(x, y))

    def lage_fokus():
        f = pc.vorn()
        if pc.fokus and pc.fokus[0] == f.hwnd:
            return lage(pc, f, ("edit", pc.fokus[1]))
        return lage(pc, f, ("document", "Seite 1"))

    def elemente(*a):
        pc.traege(1.0)
        return [Element(t, n, x, y, (x - 50, y - 14, x + 50, y + 14)) for t, n, x, y in pc.places(pc.vorn())]
    for name, f in dict(target_at=lage_bei, target_in_focus=lage_fokus, front_target=lambda: lage(pc, pc.vorn(), ("window", "")), elements=elemente, survey=elemente, wake=lambda: None,
                        button_at=lambda x, y: next((e for e in elemente() if abs(e.x - x) < 5 and abs(e.y - y) < 5), None), selected_text=lambda: "markierter Text",
                        search=lambda name: [e for e in elemente() if name.lower() in e.name.lower()], field_text=lambda: pc.felder.get(pc.fokus, "") if pc.fokus else None,
                        field_trace=lambda text: None, drafts=lambda spuren, x, y: ([], []), terminal=lambda: None, pid_of=lambda h: 0).items():
        setattr(uia, name, f)
    uia_text.read_window = lambda *a: uia_text.WindowText("Ein langer Text über Eigenwerte. " * 40, "uia")
    # Zwischenablage
    clipboard.read = lambda: pc.ablage
    def setze_text(t):
        pc.ablage, pc.nr = ("text", t), pc.nr + 1
        return pc.nr
    clipboard.set_text, clipboard.set_rich_text, clipboard.clear, clipboard.sequence_number = setze_text, lambda i: setze_text(""), lambda: setze_text(""), lambda: pc.nr
    images.render, images.put_on_clipboard = lambda svg, b=None, h=None: (b"DIB", (100, 100)), lambda dib: setze_text("bild")
    images.dib_from_photo = lambda foto: (b"DIB", foto.size)

    # der eigene Bildschirm
    class Mss:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        monitors = property(lambda s: [{"left": 0, "top": 0, "width": 1440, "height": 500}, *({"left": l, "top": o, "width": b, "height": h} for l, o, b, h in pc.schirme)])
        def grab(self, m):
            pc.traege(0.2)
            b, h = max(m["width"], 1) // 1, max(m["height"], 1) // 1
            return N(size=(b, h), bgra=bytes([pc.pixel % 5 * 40]) * (b * h * 4))
    sys.modules["mss"] = N(mss=Mss)

    def _bild(self, nummer, wofuer):  # wie das echte, nur ohne PIL: Fenster lesen, fotografieren (mit Vorhang), Merkmal
        a = eyes.ScreenView.of(*self.screen(nummer), max_tokens=self.image_tokens)
        vorher = self.fetch_windows()
        with self._mss.mss() as s, self.curtain(wofuer):
            roh = s.grab({"left": a.left, "top": a.top, "width": a.width, "height": a.height})
        lage_da = eyes.window_state(self.fetch_windows())
        return b"\xff\xd8bild", a, (eyes.sample(roh.bgra), lage_da) if eyes.window_state(vorher) == lage_da else None

    def mit_buehne(self, a, numbers=None, area=None, for_claude=False):
        self.photographer._ask({"nrn": numbers} if numbers else {"kasten": [0, 0, 10, 10]})
        with self._mss.mss() as s, self.curtain("ausschnitt"):
            s.grab({"width": 10, "height": 10})
        return b"DIB", (300, 200), False
    eyes.Eyes._image, eyes.Eyes.with_stage = _bild, mit_buehne
    eyes.Eyes.cutout = lambda self, a, area: self._image(self.number or 0, "zoom")[0]

    class Welt(sticky_marks.WindowWorld):
        def inputs(self): return sticky_marks.InputCounts(clicks=pc.clicks, clicked_at=pc.clicked_at, keys=pc.keys, finishing=pc.finishing)
        def state_of(self, hwnd):
            f = pc.bei(hwnd)
            return sticky_marks.WindowState((f.left, f.top, f.right, f.bottom), f.title, f.minimized) if f else None
        def element_at(self, hwnd, form): return None
    sticky_marks.WindowWorld = Welt

    def oeffne(self, name):
        pc.tue("oeffne", name)  # zuerst: Ab hier läuft es, danach dauert es nur
        pc.traege(1.5)
        if self.find(name) is None:
            return False, "nicht gefunden"
        f = next((f for f in pc.fenster if name.lower() in f.title.lower()), None)
        if f is not None:
            pc.nach_vorn(f.hwnd)
        elif len(pc.fenster) < 9:
            pc.nr += 1
            pc.fenster.insert(0, pc.Fenster(300 + pc.nr, name, f"{name.lower()}.exe", 30, 30, 720, 460, False))
        from morph.common.texts import T
        return True, T("apps.oeffnet", name=name)
    apps._start_menu = lambda: {n: n for n in ("spotify", "word", "excel", "visual studio code", "google chrome", "editor", "outlook")}
    apps.AppDirectory.launch = oeffne
    import webbrowser
    webbrowser.open = lambda url, *a: pc.tue("webseite", url)
    audio_inputs.connected_inputs, audio_inputs.read_anew = lambda: (("Webcam", "Realtek"), "Webcam"), lambda: None
    memory_watch.MemoryWatch.start = lambda self: None


# -- Ohr, Bühne, Stimme ----------------------------------------------------------------------------------------------------------------------------
class Ohr:
    """Was Hauptprogramm und Karte vom Ohr brauchen. Aufgenommen wird im Faden des Tests, erkannt und verteilt in zwei eigenen, wie in hearing.py und los()."""
    def __init__(self, d, pc, melde):
        self.d, self.pc, self.report = d, pc, melde
        self.listening, self.recognising_key = threading.Event(), threading.Event()
        self.listening.set()
        self.began_at, self.spoken_over, self.without_key_rights, self._number, self.sentences = {}, collections.deque(maxlen=8), collections.deque(maxlen=8), 0, queue.Queue()
        self._to_recognise, self._on_the_way, self._spricht, self._last_sounding, self.weg, self.neustarts = queue.Queue(), 0, None, -1e9, False, 0
        self.zuletzt_verteilt = 0
        for f in (self._recognise_loop, self._verteile):
            threading.Thread(target=f, daemon=True, name=f"ohr-{f.__name__}").start()

    def talking(self): return self._spricht is not None or self._on_the_way > 0 or self.sentences.unfinished_tasks > 0
    def is_recording(self, nr): return self._spricht == nr or self._on_the_way > 0 or self.sentences.unfinished_tasks > 0
    def echoes(self):
        if self.d.voice.sounding.is_set():
            self._last_sounding = time.monotonic()
        return time.monotonic() - self._last_sounding < 0.6
    def deaf(self): return self.weg
    def device_name(self): return "Webcam"
    def restart(self, frisch=False):
        self.neustarts += 1
        if frisch and (self.d.voice.sounding.is_set() or self.d.approval_card.counting):
            return False
        time.sleep(0.2)
        return None if self.weg else True
    def once_more(self, number): pass  # asks for one more part of this recording; here the parts come by themselves
    def close(self): self.listening.clear()

    def hear(self, text: str, taste: bool, dauer: float, rng, stuecke=True) -> None:
        """Jemand spricht `dauer` Sekunden lang; kehrt zurück, wenn er ausgeredet hat."""
        if not taste and not self.listening.is_set() or self.weg:
            time.sleep(dauer)
            return
        self._number += 1
        nr = self._number
        self.began_at[nr], eigen = time.monotonic(), self.echoes()
        for alt in [n for n in self.began_at if n < nr - 6]:
            del self.began_at[alt]
        if taste:
            self.pc.held_keys.add("rshift")
            time.sleep(min(dauer * 0.3, 0.3))
        self._spricht = nr
        worte = text.split()
        if taste and self.d.can_think_ahead() and rng.random() < 0.8:
            self.d.think_ahead(nr)
        for i in range(1, 3):
            time.sleep(dauer / 3)
            eigen = eigen or self.echoes()
            if stuecke and rng.random() < 0.7:
                self._to_recognise.put(("teil", " ".join(worte[:max(1, len(worte) * i // 3)]), taste, eigen and not taste, nr))
        time.sleep(dauer / 3)
        self._on_the_way += 1
        self._spricht = None
        if taste:
            self.recognising_key.set()
            self.pc.held_keys.discard("rshift")
        self.d.pause_in_sentence(taste, eigen and not taste, nr)
        ende = time.monotonic()
        self.d.sentence_ended(taste, eigen and not taste, nr, ende)
        self._to_recognise.put(("ganz", text, taste, eigen and not taste, nr, ende, rng.choice((0.05, 0.3, 0.3, 0.9))))

    def _recognise_loop(self):
        while True:
            job = self._to_recognise.get()
            if job[0] == "teil":
                time.sleep(0.05)
                self.d.partial_sentence(*job[1:])
                continue
            _, text, taste, eigen, nr, ende, s = job
            time.sleep(s)
            if text:
                self.sentences.put((text, taste, s, eigen, ende, "ganz", nr))
            else:
                self.d.no_sentence(nr)
            self.recognising_key.clear()
            self._on_the_way -= 1

    def _verteile(self):
        while True:
            text, taste, s, eigen, ende, wie, nr = self.sentences.get()
            try:
                self.d.take_sentence(text, taste, s, own=eigen, sentence_end=ende, how=wie, number=nr)
            except Exception as e:
                self.report("satz() warf", f"{text!r}: {e!r}\n{traceback.format_exc()}")
            finally:
                self.sentences.task_done()
                self.zuletzt_verteilt = nr


class Buehne:
    """Der Stand der Seite: Was wäre jetzt zu sehen?"""
    def __init__(self, is_on=True, log=None, **_):  # was die echte sonst noch nimmt (merkdatei ...), braucht sie hier nicht
        self.on_circled, self.on_pid, self.pid, self.post = lambda p: None, lambda p: None, {4711}, collections.deque(maxlen=3000)
        self.steht, self.tafel = {}, {}
        self.karte = None  # (Faden, Aktion), solange eine offen ist
        self.reason, self.stays_away = "", False  # sie ging seit dem Start nie weg
        self.antwortet, self.on_card, self.gesamt = 1.0, lambda b: None, 0
        self._s = ECHT.Lock()
    @property
    def card_is_open(self): return self.karte is not None
    card_screen = screen = None  # it does not say where it lies
    card_window = None  # a card may stand on a second stage (card_window.py); what counts here is that it is up
    def cards_go_to(self, window): self.card_window = window
    def already_known(self): return []
    def card_is_missing(self): return self.is_missing()
    def is_alive(self): return True
    def is_missing(self): return False
    def start_again(self, reason): return True
    def end(self): pass
    def ask(self, command, time_limit):
        self.send(command)
        if random.random() > self.antwortet:
            time.sleep(time_limit)
            return None
        time.sleep(0.02)
        return {"ok": True, "geladen": True, "kasten": [10, 10, 300, 200], "rand": 0}
    def send(self, b):
        json.dumps({k: v for k, v in b.items() if k != "tut"})  # geht sonst am PC still verloren; tut nimmt die echte Bühne vorher heraus (_nummeriere)
        with self._s:
            self.gesamt += 1
            self.post.append((time.monotonic(), threading.current_thread().name, b))
            art = b.get("art")
            if art == "karte":
                self.on_card(b)
                self.karte = (threading.get_ident(), b.get("aktion"))
            elif art == "karte_weg":
                self.karte = None
            elif art == "zeichne":
                for g in b["formen"]:
                    self.tafel.pop(g.get("ersetzt"), None)
                    self.tafel[g.get("nr")] = {"bleibt": b.get("bleibt"), "lektion": b.get("lektion"), "bis": time.monotonic() + b["dauer_ms"] / 1000, "form": g.get("form")}
            elif art == "halte":
                for nr, ms in b["zeiten"].items():
                    if nr in self.tafel:
                        self.tafel[nr]["bis"] = max(self.tafel[nr]["bis"], time.monotonic() + ms / 1000)
            elif art == "wischen":  # wie web/buehne.js
                nur, numbers = b.get("nur"), b.get("nrn")
                self.tafel = {nr: g for nr, g in self.tafel.items() if (nr not in numbers if numbers is not None else nur == "nutzer" or nur == "dirigent" and g["bleibt"] or nur == "lektion" and not g["lektion"])}
            else:
                self.steht[art] = b


def stimme_anschliessen() -> None:
    """Die echte Stimme (voice.Voice mit ihren zwei Fäden), nur ohne Ton."""
    from morph.audio import voice

    def windows(self, text, round_number, on_start=lambda: None):
        self._set_sounding(True)
        try:
            on_start()
            ende = time.monotonic() + 0.2 + len(text) * 0.03
            while time.monotonic() < ende and self._round == round_number:
                time.sleep(0.05)
        finally:
            self._set_sounding(False)
    voice.Voice._windows = windows
    voice.Voice._ways = lambda self: ["windows"]


# -- Claude ---------------------------------------------------------------------------------------------------------------------------------------
class Zufallsclaude:
    """Was Claude antwortet: Sätze und Aufrufe, manchmal Unsinn."""
    FORMEN = [{"form": "kasten", "text": "Verdunstung", "name": "a"}, {"form": "kasten", "text": "Regen", "name": "b"}, {"form": "tafel", "text": "Kreislauf"},
              {"form": "liste", "text": "Punkte", "eintraege": ["eins", "zwei"], "name": "l"}, {"form": "formel", "text": "a^2+b^2", "name": "f"},
              {"form": "netz", "text": "Netz", "name": "n", "knoten": [{"id": "x", "text": "X"}, {"id": "y", "text": "Y"}], "kanten": [{"von": "x", "nach": "y"}]},
              {"form": "modell", "name": "werk", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[-42, 0, 0], [40, 0, 0]], "r": 2.5, "text": "Welle"},
                                                                               {"art": "schaufeln", "punkte": [[20, 0, 0], [26, 0, 0]], "r": 30, "r2": 5, "anzahl": 20, "text": "Turbine"}]}]
    DARAN = [{"form": "modell", "text": "Triebwerk", "vorlage": "Triebwerk", "teile": [{"art": "quader", "punkte": [[-3, 8, -8], [3, 13, 0]], "text": "Generator"}]}, {"form": "kasten", "text": "Regen fällt", "name": "b"},
             {"form": "tafel", "text": "Kolbenmotor"}, {"form": "modell", "text": "Kolbenmotor", "teile": [{"art": "zylinder", "punkte": [[0, -30, 0], [0, 10, 0]], "r": 2, "text": "Kolben"}]}]
    SAETZE = ["OK", "OK", "Erledigt.", "Die Mail ist gespeichert.", "Das ging nicht, der Knopf fehlt.", "Welche meinen Sie, die von Analysis oder die von Physik?", "Soll ich es laufen lassen?",
              "Here is the answer. It is quite simple.", "Der Himmel ist blau, weil blaues Licht stärker gestreut wird. Am Abend ist der Weg länger. Dann bleibt das Rot übrig."]

    def __init__(self, rng, werkzeuge): self.rng, self.w = rng, werkzeuge

    def punkt(self):
        a = self.w.view
        return [self.rng.randint(5, (a.image_width if a else 700) - 5), self.rng.randint(5, (a.image_height if a else 400) - 5)]

    def formen(self, k=2): return [json.loads(json.dumps(f)) for f in self.rng.sample(self.FORMEN, self.rng.randint(1, k))]

    def daran(self, vielleicht=0.5):
        """Er zeichnet an dem weiter, was dasteht, oder etwas ganz anderes."""
        formen = [json.loads(json.dumps(f)) for f in self.rng.sample(self.DARAN, self.rng.randint(1, 2))]
        return formen if self.rng.random() < vielleicht else self.formen()

    def schritt(self):
        r = self.rng
        return r.choice([lambda: {"tu": "klick", "was": r.choice(["Weiter", "Speichern", "Datei", "Löschen", "Senden", "Gibt es nicht"]), "bis_s": r.choice([0.3, 2, 6])},
                         lambda: {"tu": "tippe", "feld": "Name", "was": "Bericht"}, lambda: {"tu": "taste", "was": "ctrl+s"}, lambda: {"tu": "rolle", "was": "unten"},
                         lambda: {"tu": "warte", "was": "ruhig"}, lambda: {"tu": "oeffne", "was": "Word"}, lambda: {"tu": "warte", "dann": {"fenster": "Speichern unter"}, "bis_s": 2}])()

    def ruf(self) -> tuple[str, dict]:
        r, p = self.rng, self.punkt
        ecke = p()
        box = {"x": ecke[0], "y": ecke[1], "x2": ecke[0] + 60, "y2": ecke[1] + 30}
        return r.choice([
            lambda: (r.choice(["left_click", "double_click", "right_click"]), {"coordinate": p()}), lambda: ("left_click", {"coordinate": p()}), lambda: ("type", {"text": r.choice(["Hallo", "Ein längerer Text für das Feld, mehr als zwanzig Zeichen"])}),
            lambda: ("key", {"text": r.choice(["ctrl+s", "Return", "Tab", "alt+Tab"])}), lambda: ("scroll", {"coordinate": p(), "scroll_direction": "down", "scroll_amount": 3}), lambda: ("screenshot", {}),
            lambda: ("left_click_drag", {"start_coordinate": p(), "coordinate": p()}), lambda: ("wait", {"duration": 1}), lambda: ("oeffne", {"name": r.choice(["Word", "Spotify", "Gibtsnicht"])}),
            lambda: ("webseite", {"url": "https://example.org/"}), lambda: ("fenster", {"titel": r.choice(["Word", "Chrome", "Editor"]), "platz": r.choice(["vorn", "links", "rechts"])}),
            lambda: ("ordne", {"titel": [], "anordnung": "raster"}), lambda: ("warte_bis", {"bedingung": r.choice(["ruhig", "seite"]), "max_s": 3}), lambda: ("warte_bis", {"bedingung": "fenster", "titel": "Nie", "max_s": 3}),
            lambda: ("elemente", {}), lambda: ("klick_element", {"nummer": r.randint(1, 9)}), lambda: ("klick_element", {"name": r.choice(["Save", "Speichern", "Senden", "Mute", "Zahnrad"])}), lambda: ("elemente", {"suche": "Senden"}), lambda: ("bildschirm", {"nummer": r.randint(0, 1)}), lambda: ("fenster_liste", {}),
            *[lambda: ("folge", {"schritte": [self.schritt() for _ in range(r.randint(1, 5))]})] * 5,
            *[lambda: ("zeichne", {"formen": self.formen(), "dauer_s": r.choice([20, 60, 300]), "vorher_wischen": r.random() < 0.3, "fertig": r.random() < 0.4})] * 4,
            *[lambda: ("zeichne", {"formen": self.daran(0.9), "dauer_s": r.choice([20, 60])})] * 3, lambda: ("erklaere", {"titel": r.choice(["Kolbenmotor", "Triebwerk"]), "frage": "Klar?", "schritte": [{"satz": "So geht es.", "formen": self.daran()}]}),
            lambda: ("zeichne", {"formen": [{"form": "kreis", **box}, {"form": "pfeil", **box}][:r.randint(1, 2)], "dauer_s": 30}),
            *[lambda: ("erklaere", {"titel": "Thema", "frage": "Klar soweit?", "schritte": [{"satz": f"Das ist der Schritt {i}, er dauert etwas.", "formen": self.formen(1) if r.random() < 0.7 else []} for i in range(1, r.randint(2, 5))]})] * 3,
            *[lambda: ("fuehre", {"satz": "Klicken Sie hier.", **box, "warte": r.choice(["klick", "tippen", "aenderung"])})] * 2, lambda: ("fuehre", {"satz": "Geschafft.", "fertig": True}), lambda: ("gespraech", {"satz": r.choice(["Warum möchten Sie zu uns?", "Gut. Und was war Ihr Anteil daran?"]), "art": r.choice(["gespraech", "abfragen"])}),
            *[lambda: ("stand", self.stand())] * 3, lambda: ("merkzettel", {"name": "einkauf", "titel": "Einkauf", "dazu": [f"Ding {r.randint(1, 99)}"], "fertig": r.random() < 0.5}),
            lambda: ("merkzettel", {"name": "einkauf", "haken": [1]}), lambda: ("einstellung", {"was": "satz", "wert": r.choice(["Videomodus an", "Videomodus aus", "Mach die Tafel hell", "Stimme aus", "Stimme an"])}),
            lambda: ("ausschnitt", {"was": r.choice(["tafel", "bildschirm"]), "wohin": r.choice(["ansehen", "ablage", "einfuegen"])}), lambda: ("vorlesen", {"text": "Ein Absatz zum Vorlesen."}),
            lambda: ("wische", {}), lambda: ("wische", {"alles": True}), lambda: ("dokument", {}), lambda: ("zeige", {"x": ecke[0], "y": ecke[1], "text": "Da."}), lambda: ("markierung", {}),
            *[lambda: ("freigabe", {"aktion": "Senden", "ziel": "Mail an Tim", "inhalt": "Hallo Tim"})] * 2, *[lambda: ("folge", {"schritte": [{"tu": "tippe", "feld": "Name", "was": "Hallo"}, {"tu": "klick", "was": r.choice(["Senden", "Löschen"])}, {"tu": "klick", "was": "Weiter"}]})] * 4, lambda: ("bild_einfuegen", {"svg": "<svg/>"}), lambda: ("schwarm", {"auftrag": "Preise", "helfer": 2}),
            lambda: ("gibts_nicht", {}), lambda: ("left_click", {"coordinate": "oben"}), lambda: ("zeichne", {"formen": [{"form": "quatsch"}]})])()

    def stand(self):
        alle = ["Suchen", "Lesen", "Schreiben", "Nachsehen"]
        n = self.rng.randint(0, 4)
        return {"offen": alle[n:], "erledigt": alle[:n], "fertig": n == 4, **({"fragen": [{"frage": "Mit Bild?", "vorauswahl": "ja"}]} if self.rng.random() < 0.3 else {})}

    def antwort(self, zuletzt: bool) -> tuple[str, list]:
        r = self.rng
        if zuletzt:
            return r.choice(self.SAETZE), []
        return r.choice(["", "", "Ich sehe nach.", "Ich mache das jetzt. Zuerst das Fenster."]), [self.ruf() for _ in range(r.choice((1, 1, 1, 2, 3)))]


class Prozess:
    """Ein Claude Code (subscription_brain.ClaudeProcess) ohne Prozess: schreibt Zeilen und ruft den Werkzeug-Dienst, in eigenen Fäden, wie der echte."""
    nr = 0

    def __init__(self, regie, hirn, key, takes_stream, level):
        Prozess.nr += 1
        self.regie, self.h, self.key, self.takes_stream, self.level, self.since = regie, hirn, key, takes_stream, level, time.monotonic()
        self.run_id, self.lines, self.tot, self.clock, self.config_file, self.proc = f"lauf{Prozess.nr}", queue.Queue(), False, time.monotonic, None, N(returncode=0)
        self.rng = random.Random(f"{regie.start}-{Prozess.nr}")
        self.auftrag, self.key, self.dienst, self._ids = None, None, hirn.service, 0

    def is_alive(self): return not self.tot
    def error_text(self, wait_s=0.0): return "" if self.rng.random() < 0.9 else "Error: something"
    def end(self):
        self.regie.pc.traege(0.3, False)
        if not self.tot:
            self.tot = True
            self.lines.put((self.clock(), None))

    def send(self, tool_input):
        if self.tot:
            return False
        try:
            text = json.loads(tool_input.splitlines()[-1])["message"]["content"][-1]["text"] if self.takes_stream else tool_input
        except (ValueError, KeyError):
            self.regie.melde("Nachricht an Claude unlesbar", tool_input[:300])
            return False
        threading.Thread(target=self._leben, args=(text,), daemon=True, name=f"claude-{self.run_id}").start()
        return True

    # -- was er schreibt
    def zeile(self, **e):
        if not self.tot:
            self.lines.put((self.clock(), json.dumps(e)))

    def teil(self, **t): self.zeile(type="stream_event", event=t)
    def warte(self, s): time.sleep(s * self.rng.random() * 2 * self.regie.tempo)

    def _leben(self, text):
        try:
            self._lebe(text)
        except Exception as e:
            self.regie.melde("Attrappe Claude", f"{e!r}\n{traceback.format_exc()}")

    def _lebe(self, text):
        r = self.rng
        art = r.choices(["gut", "tot", "stumm", "fehler", "kontingent", "mcp", "lahm"], [76, 5, 3, 5, 2, 2, 7])[0]
        if art == "stumm":
            return
        self.warte(0.05)
        self.zeile(type="system", subtype="init", mcp_servers=[{"name": "dirigent", "status": "failed" if art == "mcp" else "connected"}])
        self.zeile(type="user", message={"content": [{"type": "text", "text": "da"}]})
        kopf = Zufallsclaude(r, self.h.tools)
        if "spricht gerade noch" in text:
            text = self._vor_dem_satz(r)
            if text is None:
                return
        self.key = self.regie.taste_von(text)
        self.regie.angekommen(text)
        if art == "lahm":
            self.warte(8)
        if art == "tot" and r.random() < 0.5:
            return self.end()
        for _ in range(r.choice((0, 1, 1, 2, 2, 3, 4, 6))):
            self.warte(0.5)
            if self.tot:
                return
            if not self._is_answer(*kopf.antwort(False), stirbt=art == "tot" and r.random() < 0.5) and r.random() < 0.7:
                break  # "Nicht weitermachen", und er hält sich daran
        self.warte(0.4)
        if self.tot:
            return
        if art == "fehler":
            return self.zeile(type="result", subtype="error_during_execution", is_error=True, result="API Error: 500")
        if art == "kontingent":
            self.zeile(type="rate_limit_event", rate_limit_info={"status": "rejected"})
            return self.zeile(type="result", subtype="success", is_error=True, result="You've hit your usage limit")
        satz, _ = kopf.antwort(True)
        self._is_answer(satz, [])
        self.zeile(type="result", subtype="success", is_error=False, result=satz, total_cost_usd=0.01, usage={"input_tokens": 100, "output_tokens": 20})

    def _vor_dem_satz(self, r):
        wie = r.choices(["wartet", "anderer", "redet", "zwei", "spaet"], [84, 4, 4, 4, 4])[0]
        self.warte(3 if wie == "spaet" else 0.3)
        if wie == "redet":
            self._is_answer("Ich bin bereit.", [])
            self.zeile(type="result", subtype="success", is_error=False, result="Ich bin bereit.")
            return None
        rufe = [("screenshot", {})] if wie == "anderer" else [("warte_bis", {"bedingung": "satz"})] * (2 if wie == "zwei" else 1)
        gab = []
        self._is_answer("", rufe, gab)
        if not gab or gab[0]["isError"]:
            return None
        return gab[0]["content"][0]["text"] if gab[0]["content"][0]["type"] == "text" else ""

    def _is_answer(self, text, rufe, gab=None, stirbt=False) -> bool:
        """Eine Antwort in Stücken. Jeden Aufruf führt Claude Code aus, sobald er dasteht, während Claude am nächsten schreibt. True: Kein Aufruf wurde angehalten."""
        r, gut, da, fertig = self.rng, [True], queue.Queue(), threading.Event()

        def fuehre_aus():
            while (was := da.get()) is not None:
                name, eingabe, ruf = was
                if not self.tot:
                    e = self._ruft(name, eingabe, ruf)
                    if gab is not None:
                        gab.append(e)
                    gut[0] = gut[0] and "Angehalten" not in str(e["content"][:1])
                    self.zeile(type="user", message={"content": [{"type": "tool_result", "tool_use_id": ruf}]})
            fertig.set()
        self.teil(type="message_start", message={"usage": {"input_tokens": 10}})
        if text:
            self.teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
            for i in range(0, len(text), 25):
                self.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": text[i:i + 25]})
                self.warte(0.05)
            self.teil(type="content_block_stop", index=0)
            self.zeile(type="assistant", message={"content": [{"type": "text", "text": text}]})
        if rufe:
            threading.Thread(target=fuehre_aus, daemon=True, name=f"werkzeug-{self.run_id}").start()
        for i, (name, eingabe) in enumerate(rufe, 1):
            self._ids += 1
            ruf, roh = f"{self.run_id}-{self._ids}", json.dumps(eingabe, ensure_ascii=False)
            self.teil(type="content_block_start", index=i, content_block={"type": "tool_use", "id": ruf, "name": f"mcp__dirigent__{name}", "input": {}})
            n = max(1, len(roh) // r.choice((1, 3, 8)))
            for a in range(0, len(roh), n):
                if stirbt and r.random() < 0.3 or self.tot:
                    da.put(None)
                    self.end()
                    return False
                self.warte(0.15)
                self.teil(type="content_block_delta", index=i, delta={"type": "input_json_delta", "partial_json": roh[a:a + n]})
            self.teil(type="content_block_stop", index=i)
            self.zeile(type="assistant", message={"content": [{"type": "tool_use", "id": ruf, "name": f"mcp__dirigent__{name}", "input": eingabe}]})
            da.put((name, eingabe, ruf))
        self.teil(type="message_delta", usage={"output_tokens": 10})
        self.teil(type="message_stop")
        if rufe:
            da.put(None)
            while not fertig.wait(0.2):
                if self.tot:
                    return False
        return gut[0]

    def _ruft(self, name, eingabe, ruf):
        dran = self.dienst.run_id == self.run_id
        mein = self.regie.mein
        mein.process = self
        if dran and self.auftrag is None:
            self.auftrag = self.regie.auftrag
        try:
            e = self.dienst.call(name, eingabe, self.run_id, ruf)
            text = " ".join(str(b.get("text")) for b in e["content"])
            # "Noch nicht gezeigt": the user has just called something in, so nothing was shown on purpose
            if not e["isError"] and dran and not text.startswith("Noch nicht gezeigt"):
                self.regie.pruefe_tafel(name, eingabe, self)
            self.regie.angekommen(text)
            if "Der Nutzer sagt gerade: «" in text:
                import re
                self.regie.zugerufen |= set(re.findall(r"Nummer (\d+)", text.rpartition("Der Nutzer sagt gerade: «")[2][:200]))
            return e
        finally:
            mein.process = None


class Klient:
    """Der Dienst von Anthropic für den API-Weg."""
    def __init__(self, regie): self.regie, self.nr, self.beta = regie, 0, N(messages=self)

    def stream(self, messages, **kw):
        import attrappen as at
        self.nr += 1
        r = random.Random(f"{self.regie.start}-api-{self.nr}")
        if len(messages) == 1:
            text = messages[0]["content"][-1]["text"]
            self.regie.angekommen(text)
        else:
            at.pruefe_gespraech(messages)
            self.regie.angekommen(str([b for b in messages[-1]["content"]])[:20000])
        time.sleep(r.random() * self.regie.tempo)
        if r.random() < 0.05:
            raise RuntimeError("Verbindung weg")
        text, rufe = Zufallsclaude(r, self.regie.d.tools).antwort(len(messages) > 1 + 2 * r.choice((0, 1, 2, 3, 4)))
        bloecke = ([at.text(text)] if text else []) + [at.ruf(n, n not in __import__("morph.tools.tool_list", fromlist=["x"]).OWN_SCHEMAS, **e) for n, e in rufe]
        a = at.antwort(*bloecke or [at.text("OK")])

        class Strom:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def __iter__(s):
                for b in a.content:
                    yield N(type="content_block_start", content_block=b)
                    for i in range(0, len(getattr(b, "text", "") or ""), 25):
                        time.sleep(0.05)
                        yield N(type="content_block_delta", delta=N(type="text_delta", text=b.text[i:i + 25]))
            def get_final_message(s): return a
        return Strom()


class Leiter:
    """Der Schwarm: zwei Helfer, die einen Moment brauchen und vielleicht etwas dürfen möchten."""
    def __init__(self, regie): self.regie, self.is_running, self._own_stops, self.settings, self._s = regie, False, (), {"deckel": 0.15}, ECHT.Lock()
    def close(self): return "Die Helfer sind zu."
    def tidy_up(self): return True
    def one_less(self): pass
    def window_handles(self): return []
    def run(self, task, helpers, **kw):
        d, self.is_running, self._own_stops, ab = self.regie.d, True, (1, 2), time.monotonic()
        self.regie.angekommen(task)

        def einer(nr):
            time.sleep(random.random() * 2)
            with self._s:
                if not d.stop.is_set() and random.random() < 0.4:
                    d._ask_for_helper(f"Helfer {nr}: Klick", "example.org", "Klick auf «Suchen»")
        faeden = [threading.Thread(target=einer, args=(i,), daemon=True, name=f"helfer-{i}") for i in (1, 2)]
        [f.start() for f in faeden]
        while any(f.is_alive() for f in faeden) and not d.stop.is_set():
            time.sleep(0.1)
        [f.join(20) for f in faeden]
        self.is_running, self._own_stops = False, ()
        art = "gestoppt" if d.stop.is_set() else "fertig"
        return N(kind=art, parts=[1, 2], seconds=round(time.monotonic() - ab, 1), usd=0.0, text="Notstopp" if art == "gestoppt" else "Zwei Preise gefunden.", for_claude=lambda: "Zwei Preise.")


# -- die Regie --------------------------------------------------------------------------------------------------------------------------------------
class Auftrag:
    def __init__(self, nr, faden, satz): self.nr, self.thread, self.satz, self.gestoppt, self.ende = nr, faden, satz, None, None


TAFEL = ["Das stimmt nicht", "Mach da noch einen Generator dran", "Sehr schön", "Hä?", "Zeig es im Wind", "Wie funktioniert eigentlich ein Kolbenmotor?", "Wie hängen Strom und Spannung zusammen?", "Trag das Treffen ein"]  # solange etwas dasteht (board_lifetime.py)
FREI = ["Klick auf Weiter", "Schreib eine Mail an Tim", "Räum das Fenster auf", "Erklär mir, wie ein Triebwerk funktioniert", "Zeichne den Wasserkreislauf", "Überleg gut und fass den Text zusammen", "Zeig mir, wie ich das speichere",
        "Such die drei billigsten Flüge und schreib sie in eine Tabelle", "Geh alle Mails der Reihe nach durch und lösche die alten", "Please open the settings and change the font", "Was steht da", "Mach das und hör nicht auf, bis es klappt",
        "Zeichne mir das auf dem linken Bildschirm", *TAFEL, "Schwarm: Vergleich die Preise von drei Monitoren", "Langer Auftrag: sortier die Downloads"]
KURZ = [*TAFEL[:5], "Stopp", "Ja", "Nein", "Okay", "Weiter", "Warte mal", "Abbrechen", "Schneller", "Langsamer", "Was machst du gerade?", "Wisch weg", "Nein, die andere", "Und setz oben noch den Haken", "Bleib dran", "Mach weiter", "Nochmal", "Danke",
        "Stopp, nimm die andere Vorlesung", "Denk mehr nach", "Sei still", "Tafel auf den anderen Bildschirm", "Zeig es links", "Tafel unten rechts", "Geh weg", "Komm hierher", "Komm zurück", "Lass es laufen", "Halt an", "Dreh es", "Mach du das", "Lass mich das machen, zeig nur",
        "Kopier die Tafel", "Merkzettel löschen", "Hol den Zettel zurück", "Die zweite", "Mach es trotzdem", "Lauter", "Wie spät ist es?"]
UMSTELLEN = ["Nimm Opus", "Nimm Sonnet", "Nimm Haiku", "Schalte auf API", "Schalte auf Abo", "Switch to English", "Auf Deutsch umstellen", "Mach die Tafel hell", "Mach die Tafel dunkel", "Videomodus an", "Videomodus aus", "Hör immer zu",
             "Nur noch auf Morph", "Persistent-Modus an", "Persistent-Modus aus", "Stimme aus", "Stimme an", "Stoppuhr an", "Stoppuhr aus", "Arbeite auf dem linken Bildschirm", "Arbeite auf dem Bildschirm unter der Maus",
             "Leg die Vorlesung ab wie immer", "Leg die Vorlesung ab wie immer", "Mach", "Schau mir zu: Rechnung ablegen", "Fertig", "Verwerfen", "Denk gründlich", "Denk wieder normal", "Schlaf", "Wach auf", "Welche Mikrofone gibt es", "Lass mich andere Stimmen hören"]


class Regie:
    def __init__(self, start: int, tempo: float = 1.0, laut: bool = False, weg: str = "abo"):
        self.start, self.tempo, self.laut, self.rng = start, tempo, laut, random.Random(start)
        random.seed(start)
        self.funde, self.verlauf, self.mein, self.auftraege = [], collections.deque(maxlen=60), threading.local(), []
        self.zugerufen: set[str] = set()  # was Claude schon als Zuruf bekam, kommt nicht nochmals als Auftrag
        self.unterwegs: dict[int, str] = {}  # Aufträge mit Taste, die Claude noch nicht hat
        self.gescheitert = collections.deque(maxlen=20)  # Fäden der Aufträge, von denen er sagte, dass sie nicht gingen
        self.auftrag, self._saetze, self._n, self.schritte, self.da, self.prozesse = None, {}, 0, 0, collections.deque(maxlen=50), []
        self.geduld = self.rng.choice((1, 1, 3))  # lässt der Nutzer Morph auch einmal fertig werden?
        self.gezaehlt: collections.Counter = collections.Counter()  # was im Protokoll wie oft vorkam: Kommt der Test überhaupt überall hin?
        self.folder = Path(tempfile.mkdtemp(prefix="zufall-"))
        self.pc = Rechner(random.Random(start + 1))
        self._baue(weg)

    def melde(self, was: str, mehr: str = "") -> None:
        if len(self.funde) < 25:
            prot = list(self.d.log.lines)[-300:] if getattr(self, "d", None) is not None else []
            self.funde.append((was, mehr, list(self.verlauf)[-25:], [f"{z['zeit'][14:23]} " + ", ".join(f"{k}={v}" for k, v in z.items() if k != "zeit")[:230] for z in prot], self.schritte))

    # -- aufbauen
    def _baue(self, weg):
        for n in ("einstellungen.toml", "regeln.toml"):
            shutil.copy(HIER.parent / n, self.folder / n)
        os.environ["DIRIGENT_DATEN"] = str(self.folder)
        os.environ.pop("DIRIGENT_APP_PID", None)
        import subprocess

        def nie(*a, **kw): raise OSError(f"kein echtes Programm im Test: {a[:1]}")
        subprocess.Popen = subprocess.run = nie
        frage_namen = socket.getaddrinfo

        def nur_hier(rechner, *a, **kw):  # nichts geht ins Netz
            if rechner not in ("127.0.0.1", "localhost", None, ""):
                raise OSError(f"kein Netz im Test: {rechner}")
            return frage_namen(rechner, *a, **kw)
        socket.getaddrinfo = nur_hier
        from morph import __main__ as haupt
        from morph.core import orchestrator
        from morph.brain import subscription_brain, read_ahead
        from morph.overlay import stage, guide
        from morph.tasks import long_task
        from morph.common import configuration
        from morph.chats import claude_sessions
        from morph.tools import lessons
        windows_anschliessen(self.pc)
        stimme_anschliessen()
        for n in ("LOADS_S", "HANGS_S"):  # stage.illness fragt danach ("Ich sehe dich nicht mehr")
            setattr(Buehne, n, getattr(stage.Stage, n))
        stage.Stage = Buehne
        configuration.ROOT = self.folder
        for teil in [haupt, *(m for name, m in sys.modules.items() if name.startswith("morph.core."))]:
            if hasattr(teil, "read_key"):
                teil.read_key = lambda name: "geheim" if name == "anthropic" else None
            if hasattr(teil, "build_client"):
                teil.build_client = lambda k: Klient(self)
        claude_sessions.knows_snapshot_option = lambda *a: False
        subscription_brain.find_claude = lambda: ["claude"]
        subscription_brain.SubscriptionBrain._start = lambda h, claude, stufe, takes_stream: self._starte(h, claude, stufe, takes_stream)
        subscription_brain.TIMEOUT_S, read_ahead.EXPIRES_S, read_ahead.GATE_OPEN_S, guide.LONGEST_WAIT_S = 25, 15.0, 25.0, 20.0
        long_task.RETRY_WAITS_S, long_task.ASK_AGAIN_S, long_task.QUOTA_WAIT_S, lessons.GIVE_UP_AFTER_S = (1.0, 2.0, 3.0), 10.0, 5.0, 20.0
        k = configuration.read()
        k["freigabe"].update(warten_s=12, bedenkzeit_s=1, countdown_nur_mit_taste=True, einstellungen_nur_mit_taste=True)
        k["gehirn"].update(weg=weg, modell="claude-opus-5-6" if self.rng.random() < 0.6 else "claude-sonnet-5-5")
        k["ohr"]["sprache"] = "de"
        for t, n in (("gehirn", "weg"), ("gehirn", "modell"), ("ohr", "sprache")):
            configuration.save_value(self.folder / "einstellungen.toml", t, n, k[t][n])
        k.values["dauer"] = {"durchgaenge": 4}
        k.values["ordner"] = {"wurzeln": [str(self.folder)]}
        k.values["verbinden"] = {"an": True}
        k["kosten"].update(je_auftrag=1000.0, je_tag=1000.0, je_monat=1000.0)
        try:
            import anthropic  # noqa: F401
        except ImportError:
            sys.modules["anthropic"] = N(Anthropic=lambda **kw: Klient(self))
        self._wickle(orchestrator.Morph)
        d = self.d = orchestrator.Morph(k)
        self._exit, self._exit_at = threading.Event(), 0.0

        def leave(code):  # the real one ends the process: what comes after the first call never happens
            if not self._exit.is_set():
                self._exit_at = time.monotonic()
                self._exit.set()
        d._exit = leave
        d.helper_leader = lambda: self._swarm_leader
        self._swarm_leader = d._swarm_leader = Leiter(self)
        d.ear = self.ear = Ohr(d, self.pc, self.melde)
        self.ear.countdown_runs = lambda: d.approval_card.counting
        d.routines.store("Vorlesung ablegen", steps=["Kursportal öffnen", "Folien laden", "Absenden"])
        self.pc.bei_tat, d.stage.on_card = self._tat, self._karte
        self._karten = 0
        sage = d.voice.say

        def mit_ohr(text, *a, **kw):
            wer, _ = self._wer()
            if wer is not None and wer.gestoppt is not None and ECHT.monotonic() - wer.gestoppt > GNADE_S and text not in (T("stopp.maus"),):
                self.melde("Redet nach Stopp weiter", f"{text!r}: Auftrag {wer.nr} «{wer.satz}»")
            sage(text, *a, **kw)
        from morph.common.texts import T
        d.voice.say = mit_ohr
        d.chat.start_service()
        threading.Thread(target=d.watch_keys, daemon=True, name="tasten").start()
        threading.excepthook = lambda a: self.melde("Faden starb", f"{a.thread and a.thread.name}: {a.exc_value!r}\n" + "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)[-6:]))
        schreibe = d.log.write
        SCHLIMM = {"programmfehler", "fehler_satz", "fehler_tasten", "fehler_teilstueck", "fehler_nach_auftrag", "vorwaermen_fehler", "fehler_fest", "fehler_mitzeichnen", "fehler_vorab_bild", "fehler_zeichnen", "speicher_fehler", "fehler_stoppuhr",
                   "fehler_beenden", "hilfe_zeigen", "fehler_bild_danach"}

        self._stiche: queue.Queue = queue.Queue()
        threading.Thread(target=self._stoere, daemon=True, name="stoerer").start()

        def mit_blick(event, **data):
            if event == "auftrag" and data.get("art") == "gestoppt":  # er nahm die Maus: Was vorgemerkt war, gilt dann nicht mehr
                self.unterwegs.clear()
            elif event == "auftrag" and data.get("art") != "fertig":  # er hat gesagt, warum es nicht ging
                self.gescheitert.append(threading.current_thread())  # bricht Claude Code sofort ab, kennt mit_nummer den Auftrag noch nicht
                if self.auftrag is not None:
                    self.nicht_mehr_unterwegs(self.auftrag.satz)
            self.gezaehlt[f"{event}:{data.get('ergebnis') or data.get('wie') or data.get('wort') or data.get('name') or data.get('art') or ''}"] += 1
            self._augenblick(event)
            if event in SCHLIMM and not any(w in str(data) for w in ("Verbindung weg", "Claude Code startet nicht", "StageVisibleError", "Gerade entsteht", "WrongInput('nicht gefunden')", "Stopped('Notstopp')")):
                self.melde(f"Protokoll: {event}", f"{data}\n{''.join(traceback.format_exception(e)[-7:]) if (e := sys.exc_info()[1]) else ''}")
            if event == "harmlos_ohne_karte" and (p := getattr(self.mein, "process", None)) is not None and p.key is False:
                self.melde("Rechte der Taste ohne Taste", f"{data}")
            schreibe(event, **data)
        d.log.write = mit_blick
        self.reason = self._mass()

    def _starte(self, h, claude, stufe, strom):
        self.pc.traege(0.3, False)
        if self.rng_faden().random() < 0.01:
            raise OSError("Claude Code startet nicht")
        self.prozesse.append(p := Prozess(self, h, h._key(claude, stufe), strom, stufe))
        return p

    def rng_faden(self): return self.mein.__dict__.setdefault("rng", random.Random(f"{self.start}-{threading.current_thread().name}"))

    def _wickle(self, D):
        regie = self
        auftrag, notstopp, leise = D.run_task, D.emergency_stop, D.stop_quietly
        D.take_sentence = self._satz_da(D.take_sentence)

        def mit_nummer(d, text, *a, **kw):
            vorher = d.work
            if vorher is not None and vorher.is_alive() and vorher is not threading.current_thread():
                regie.melde("Zwei Aufträge zugleich", text)
            import re
            if (m := re.search(r"Nummer (\d+)$", text)) and m[1] in regie.zugerufen:
                regie.melde("Ein Zuruf kommt nochmals als Auftrag", text)
            auftrag(d, text, *a, **kw)
            if d.work is not vorher:
                regie.auftrag = Auftrag(len(regie.auftraege) + 1, d.work, text)
                regie.auftraege.append(regie.auftrag)
                if d.work in regie.gescheitert:
                    regie.nicht_mehr_unterwegs(text)
                del regie.auftraege[:-50]

        def stoppt(tut):
            def los(d, **kw):
                laeuft, ab = regie.auftrag, time.monotonic()
                tut(d, **kw)
                if tut is notstopp:
                    regie.unterwegs.clear()
                if laeuft is not None and laeuft.gestoppt is None and laeuft.thread.is_alive():
                    laeuft.gestoppt = ECHT.monotonic()
                if (s := time.monotonic() - ab) > 3.5:  # darin bis zu 2 s, die _augenblick dazutut
                    regie.melde("Stopp brauchte lange", f"{s:.1f} s")
            return los
        D.run_task, D.emergency_stop, D.stop_quietly = mit_nummer, stoppt(notstopp), stoppt(leise)

    # -- was die Attrappen melden
    def _wer(self):
        """(Auftrag, für den dieser Faden handelt, sein Claude Code)."""
        p = getattr(self.mein, "process", None)
        if p is not None:
            return p.auftrag, p
        a = self.auftrag
        return (a, None) if a is not None and threading.current_thread() is a.thread else (None, None)

    def _tat(self, was, ding):
        a, p = self._wer()
        if a is None:
            return
        jetzt = ECHT.monotonic()
        if a.gestoppt is not None and jetzt - a.gestoppt > GNADE_S:
            self.melde("Handlung nach Stopp", f"{was} {ding}, {(jetzt - a.gestoppt) * FAKTOR:.1f} s danach, Auftrag {a.nr} «{a.satz}», jetzt läuft {self.auftrag.nr}")
        elif not a.thread.is_alive() and a.ende is not None and jetzt - a.ende > GNADE_S:
            self.melde("Handlung nach dem Ende des Auftrags", f"{was} {ding}, Auftrag {a.nr} «{a.satz}», jetzt {self.auftrag.nr}")
        if not a.thread.is_alive() and a.ende is None:
            a.ende = jetzt

    def _karte(self, b):
        self._karten += 1
        ich, da = threading.get_ident(), self.d.stage.karte
        # the card of a mere question ("Soll ich das gleich tun?") makes way for a real one
        if da is not None and da[0] != ich and self.d.everyday._buttons is None:
            self.melde("Zwei Karten zugleich", f"{da[1]} und {b.get('aktion')}")
        a, p = self._wer()
        if a is not None and a.gestoppt is not None and ECHT.monotonic() - a.gestoppt > GNADE_S:
            self.melde("Karte nach Stopp", f"{b.get('aktion')}: Auftrag {a.nr} «{a.satz}»")
        if p is not None and p.key is False and b.get("sekunden") and self.d.approval_card.counting and not self.d.approval_card.had_to_wait and "Ausführen" not in str(b.get("aktion")) and b.get("sekunden") != self.d.approval_card.second_thoughts_s:
            self.melde("Countdown ohne Taste", f"{b.get('aktion')} für «{a and a.satz}»")

    def pruefe_tafel(self, name, eingabe, p) -> None:
        """Nach einem Aufruf, der ging: Liegt noch etwas über dem Fenster, in dem er eben arbeitete oder den Nutzer klicken liess? Liegt Neues auf Altem?"""
        from morph.overlay.board import BOARD_FORMS
        w = self.d.tools
        with w._board_lock:
            if p.dienst.run_id != p.run_id or self.d.stop.is_set():
                return
            wartet, da = w._waiting_shapes(), [f for f in w._standing_on_screen() if f["form"] in BOARD_FORMS and "x2" in f]
            if wartet:
                self.gezaehlt["tafel wartet:"] += 1
            v = self.pc.vorn()

            def darueber(f):
                if (a := w._mapping_of(f.get("schirm"))) is None or "x2" not in f:
                    return True
                (x, y), (x2, y2) = a.to_screen(f["x"], f["y"]), a.to_screen(f["x2"], f["y2"])
                return min(x2, v.right) - max(x, v.left) > 20 and min(y2, v.bottom) - max(y, v.top) > 20
            if wartet and (name == "fuehre" and not eingabe.get("fertig") or name in ("left_click", "double_click", "right_click", "type", "key", "klick_element", "oeffne", "folge") and w._work_target is not None and any(map(darueber, wartet))):
                self.melde("Die alte Tafel liegt noch über dem Fenster", f"{name}: {[f.get('text') for f in wartet]}, Rahmen {w._work_frame}, vorn {v}")
        for i, a in enumerate(da):
            for b in da[i + 1:]:
                if a.get("schirm") == b.get("schirm"):
                    gross = lambda f: max((f["x2"] - f["x"]) * (f["y2"] - f["y"]), 1)  # noqa: E731
                    beide = max(min(a["x2"], b["x2"]) - max(a["x"], b["x"]), 0) * max(min(a["y2"], b["y2"]) - max(a["y"], b["y"]), 0)
                    if beide > 0.4 * min(gross(a), gross(b)):
                        self.melde("Zwei Zeichnungen übereinander", f"{name}: {a['form']} «{a.get('text')}» {[round(a[k]) for k in ('x', 'y', 'x2', 'y2')]} und {b['form']} «{b.get('text')}» {[round(b[k]) for k in ('x', 'y', 'x2', 'y2')]}")

    # -- zu ungünstigen Zeiten
    WICHTIG = {"aufruf", "karte", "ende", "auftrag", "vorgemerkt", "voraus", "zuruf", "notstopp", "unterbrochen", "freigabe_antwort", "folge_schritt", "pfoertner", "eingabe", "vorgewaermt", "dauer_durchgang", "abo_nachlauf", "weg", "satz"}
    stiche = 0.0

    def _augenblick(self, ereignis):
        """Bei jeder Zeile im Protokoll: Vielleicht hält das Betriebssystem den Faden gerade hier an, oder der Nutzer tut genau jetzt etwas."""
        r = self.rng_faden()
        if ereignis in self.WICHTIG and threading.current_thread().name != "stoerer":
            if r.random() < self.stiche:
                self._stiche.put((ereignis, r.random() * r.choice((0.02, 0.2, 1.0))))
            if r.random() < 0.15:
                time.sleep(r.random() * r.choice((0.05, 0.3, 1.0)))

    def _stoere(self):
        while True:
            ereignis, gleich = self._stiche.get()
            time.sleep(gleich)
            d, pc, r = self.d, self.pc, self.rng_faden()
            was = r.choice(["pause", "pause", "satz", "satz", "satz", "maus", "schirm", "fenster", "taste", "klick"])
            self.notiere(f"!! gleich nach «{ereignis}»: {was}")
            try:
                if was == "pause":
                    pc.getippt.add("pause")
                elif was == "satz":
                    d.take_sentence(r.choice(KURZ + FREI), True)
                elif was == "maus":
                    pc.mouse = (r.randint(0, 1400), r.randint(0, 450))
                elif was == "schirm":
                    pc.schirme = list(pc.ZWEI) if len(pc.schirme) == 1 else [pc.ZWEI[0]]
                elif was == "fenster":
                    pc.nach_vorn(r.choice(pc.fenster).hwnd)
                elif was == "taste":
                    pc.held_keys.add("rshift")
                    time.sleep(r.random())
                    pc.held_keys.discard("rshift")
                else:
                    pc.clicks, pc.clicked_at = pc.clicks + 1, pc.mouse
            except Exception as e:
                self.melde("satz() warf", f"{e!r}\n{traceback.format_exc()}")

    def satz(self, text):
        self._n += 1
        return f"{text}, Nummer {self._n}"

    def taste_von(self, text):
        import re
        m = re.findall(r"Nummer (\d+)", text.rpartition("Auftrag: ")[2].split("Durchgang")[0])
        return self._saetze.get(int(m[0])) if m else None

    def angekommen(self, text):
        """Das hat Claude bekommen: als Auftrag, an der Schranke oder als Zuruf in einem Ergebnis."""
        import re
        self.da.append(text)
        for n in re.findall(r"Nummer (\d+)", text):
            self.unterwegs.pop(int(n), None)

    def nicht_mehr_unterwegs(self, satz):
        self.unterwegs = {n: s for n, s in self.unterwegs.items() if s not in satz and satz not in s}

    def _satz_da(self, satz):
        """Um Morph.take_sentence: Ein Auftrag mit Taste darf nie still verschwinden, ausser er war die Antwort auf etwas oder es kam ein Stopp."""
        from morph.language.understanding import understand

        def los(d, text, mit_taste, *a, **kw):
            import re
            m = re.search(r"Nummer (\d+)", text)
            lernt = getattr(getattr(d, "_introduction", None), "step", "") == "hallo"  # "sagen Sie etwas": Dort ist jeder Satz die Übung
            frei = not (lernt or d.approval_card.open or d.tools.guide.is_on or d.recording is not None or d.chat.gate is not None and d.chat.gate.conversation() or getattr(d, "_ended", False))
            # "Welcher Ordner?": Der nächste kurze Satz ist die Antwort darauf und kein Auftrag (no_modes.FollowUp)
            frei = frei and getattr((d.everyday.offer or (0, None))[1], "on_answer", None) is None
            if m and not mit_taste and frei:  # mit Weckwort ebenso, ausser es braucht die Taste
                frei = text.startswith("Morph, ") and not d.everyday.is_locked(understand(text, wake_words=d.config["ohr"]["weckwoerter"]))
            if m and frei and d.way != "lokal":
                self.unterwegs[int(m[1])] = text
            elif m and (lernt or d.recording is not None):  # vorgemerkt, und davor stand "Ich zeig dir etwas": Jetzt gehört er dazu
                self.unterwegs.pop(int(m[1]), None)
            zeilen = self.gezaehlt["ignoriert:"]
            satz(d, text, mit_taste, *a, **kw)
            if m and (self.gezaehlt["ignoriert:"] != zeilen or d.approval_card.open):  # er hat gesagt, warum nicht
                self.unterwegs.pop(int(m[1]), None)
        return los

    # -- was der Nutzer tut
    def sprich(self, text, taste=None, **kw):
        r = self.rng
        taste = r.random() < 0.7 if taste is None else taste
        if "Nummer" in text:
            self._saetze[self._n] = taste
        roh = text if taste or r.random() < 0.25 else f"Morph, {text}"
        self.notiere(f"sagt{' mit Taste' if taste else ''}: {roh}")
        self.ear.hear(roh, taste, r.choice((0.3, 0.8, 1.5, 3.0)), r, **kw)

    def notiere(self, was):
        a = self.auftrag
        zeile = f"{time.monotonic():9.1f} [{self.d.way}, Auftrag {a.nr if a and a.thread.is_alive() else '-'}{', Karte' if self.d.approval_card.open else ''}] {was}"
        self.verlauf.append(zeile)
        if self.laut:
            print(zeile, file=ECHT.stdout, flush=True)

    def schritt(self):
        r, d, pc = self.rng, self.d, self.pc
        self.schritte += 1
        if d.approval_card.open and r.random() < 0.6:
            was = r.choice(["Ja", "Ja", "Mach", "abschicken", "Nein", "Warte", "Nein, schreib Dienstag", "Passt das?", "Schönes Wetter heute", "Morph, mach es trotzdem", "Stopp"])
            return self.sprich(was, r.random() < 0.75)
        def frei(): self.sprich(self.satz(r.choice(FREI)))
        def kurz(): self.sprich(r.choice(KURZ))
        def um(): self.sprich(r.choice(UMSTELLEN))
        def tsv(): self.sprich(r.choice(self.saetze_tsv))
        def pause(): self.warte(r.choice((0.05, 0.3, 1.0, 3.0, 8.0)))
        def getippt():
            text = r.choice(KURZ + FREI)
            self.notiere(f"tippt: {text}")
            try:
                d.take_sentence(text, True)
            except Exception as e:
                self.melde("satz() warf", f"{text!r}: {e!r}\n{traceback.format_exc()}")
        def stopptaste():
            self.notiere("Pause-Taste")
            pc.getippt.add("pause")
            time.sleep(0.1)
        def esc():
            mal = r.choice((1, 2, 2))
            self.notiere(f"{mal}x Escape")
            for _ in range(mal):
                pc.held_keys.add("esc")
                time.sleep(0.08)
                pc.held_keys.discard("esc")
                time.sleep(0.08)
        def maus():
            self.notiere("bewegt die Maus")
            for _ in range(r.randint(1, 6)):
                pc.mouse = (r.randint(0, 1400), r.randint(0, 450))
                time.sleep(0.05)
        def klickt():
            self.notiere("klickt selbst")
            if r.random() < 0.6 and (f := d.tools.guide).is_on and f.mark and (form := d.tools.marks.shape(f.mark)):
                pc.mouse = (round((form["x"] + form["x2"]) / 2), round((form["y"] + form["y2"]) / 2))
            pc.clicks, pc.clicked_at, pc.keys, pc.finishing = pc.clicks + 1, pc.mouse, pc.keys + r.randint(0, 2), pc.finishing + r.randint(0, 1)
            pc.click(*pc.mouse)
        def nur_taste():
            s = r.choice((0.05, 0.2, 0.8, 2.0))
            self.notiere(f"hält die Taste {s} s, ohne etwas zu sagen")
            self.ear.hear("", True, s, r)
        def doppelt():
            self.notiere("tippt zweimal auf die Sprechtaste")
            for _ in range(2):
                pc.held_keys.add("rshift")
                time.sleep(0.15)
                pc.held_keys.discard("rshift")
                time.sleep(0.15)
        def schirm():
            pc.schirme = list(pc.ZWEI) if len(pc.schirme) == 1 else [pc.ZWEI[0]]
            self.notiere(f"jetzt {len(pc.schirme)} Bildschirme")
        def fenster():
            self.notiere("ein anderes Fenster kommt nach vorn")
            pc.nach_vorn(r.choice(pc.fenster).hwnd)
        def spiel():
            pc.spiel = not pc.spiel
            self.notiere(f"Vollbildspiel {pc.spiel}")
            self.warte(2.5)
        def mikro():
            self.ear.weg = not self.ear.weg
            self.notiere(f"Mikrofon {'weg' if self.ear.weg else 'wieder da'}")
            threading.Thread(target=d._microphones_changed, args=([] if self.ear.weg else ["Webcam"], ["Webcam"] if self.ear.weg else [], ""), daemon=True, name="mikrofon-wache").start()
        def buehne():
            d.stage.antwortet = r.choice((1.0, 1.0, 0.5, 0.0))
            self.notiere(f"Bühne antwortet zu {d.stage.antwortet}")
        def chat():
            name, arg = r.choice([("sprich", {"text": "Der Test ist grün."}), ("zettel", {"name": "todo", "punkte": ["Tests"]}), ("bild", {"wofuer": "Fehler ansehen"}), ("auftrag", {"text": self.satz("Öffne den Bericht")}), ("hoere", {"warte_s": 5})])
            if name == "auftrag":
                self._saetze[self._n] = False
            self.notiere(f"Chat: {name}")
            threading.Thread(target=d.chat.gate.call, args=(name, arg, f"c{r.randint(1, 2)}", "Planung"), daemon=True, name="chat-ruf").start()
        def traege():
            pc.traegheit = r.choice((0.2, 1.0, 1.0, 6.0))
            self.notiere(f"PC träge: {pc.traegheit}")
        r.choices([frei, kurz, um, tsv, pause, getippt, stopptaste, esc, maus, klickt, nur_taste, doppelt, schirm, fenster, spiel, mikro, buehne, chat, traege],
                  [22, 22 / self.geduld, 6, 12 / self.geduld, 22 * self.geduld, 5 / self.geduld, 3 / self.geduld, 2 / self.geduld, 5 / self.geduld, 6, 3, 1, 1.5, 2, 0.4, 0.7, 0.7, 3, 0.7])[0]()

    @property
    def saetze_tsv(self):
        if not hasattr(self, "_tsv"):
            from morph.language.understanding import quit_in
            ohne = {"pruefdich", "vergleich", "eigene"}
            zeilen = [z.split("\t") for z in (HIER / "saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]
            self._tsv = [z[0] for z in zeilen if len(z) > 1 and z[1] not in ohne and not quit_in(z[0])]
        return self._tsv

    def warte(self, s): time.sleep(s)

    # -- was nach einer Ruhezeit gelten muss
    def _mass(self):
        w = self.d.tools
        return {"faeden": threading.active_count(), "zeichnungen": len(w.drawings), "toene": len(self.d.voice._sounds)}

    def ist_ruhig(self) -> str:
        """"" oder was noch nicht ruht."""
        d, w, o = self.d, self.d.tools, self.ear
        abo = d.ways.get("abo")
        for was, noch in (("Auftrag läuft", d.is_busy()), ("Karte offen", d.approval_card.open), (f"Karte auf der Bühne: {d.stage.karte and d.stage.karte[1]}, Knöpfe {d.everyday._buttons}", d.stage.karte is not None), ("Countdown", d.approval_card.counting), ("Vorgemerktes", bool(d.everyday.noted) and not d.introduction.is_running), ("Faden zum Nachholen", d.everyday._thread is not None and not d.introduction.is_running),
                          ("Satz unterwegs", o.talking() or not o._to_recognise.empty()), ("Stimme", d.voice.speaking.is_set() or d.voice.sounding.is_set()), ("Erklärung", w.explaining), ("Führung", w.guide.is_on), ("Gespräch", w.conversation.is_running),
                          ("Zeile unter der Figur", bool((d.stage.steht.get("stand") or {}).get("text"))), ("Bühne: denkt", bool((d.stage.steht.get("denkt") or {}).get("an"))), ("Rahmen", bool((d.stage.steht.get("arbeit") or {}).get("an"))),
                          ("Umkreisen", bool((d.stage.steht.get("umkreisen") or {}).get("an"))), ("Schild des Persistent-Modus", bool((p := d.stage.steht.get("persistent") or {}).get("an") and p.get("text"))), ("Dienst arbeitet", abo is not None and (abo.service.active or abo.service.run_id)),
                          ("Mitzeichnen", abo is not None and abo.drawer._current is not None), ("dauer läuft", d.long_task.is_running or d.long_task.is_ordinary), ("erkennt_taste", o.recognising_key.is_set())):
            if noch:
                return was
        z = d.figure.state()
        erlaubt = {"idle", *(("stopped",) if d.figure.asleep else ()), *(("listening",) if time.monotonic() < d.figure.awake_until else ())}
        if z not in erlaubt:
            return f"Figur {z}"
        return ""

    def ruhe(self, von_selbst: bool) -> None:
        """Niemand tut mehr etwas. von_selbst: Es muss auch ohne "Stopp" ruhig werden, und zwar in der Zeit, die alle Fristen zusammen erlauben."""
        d, pc = self.d, self.pc
        davor, self.stiche = self.stiche, 0.0
        try:
            self._ruhe(d, pc, von_selbst)
        finally:
            self.stiche = davor

    def _ruhe(self, d, pc, von_selbst):
        while not self._stiche.empty():
            time.sleep(0.1)
        time.sleep(1.2)
        pc.held_keys.clear()
        pc.spiel, self.ear.weg, d.stage.antwortet, pc.traegheit = False, False, 1.0, 1.0
        if von_selbst and not d.is_persistent():  # ohne Grenze darf es dauern
            self.notiere("-- Ruhe, von selbst")
            grund = self._warte_ruhig(600)
            if grund:
                self.melde("Kommt nicht zur Ruhe", f"nach 600 s: {grund}\n{self.faeden()}")
            elif d.recording is None:  # beim Vormachen gilt jeder Satz als Erklärung dazu
                waits = [noted[1] for noted in d.everyday.noted]  # the introduction waits for the user, and these for it
                if lost := {n: s for n, s in self.unterwegs.items() if not any(s in x or x in s for x in waits)}:
                    self.melde("Ein Satz ist verschwunden", f"{lost}")
        self.notiere("-- Stopp und Ruhe")
        pc.getippt.add("pause")
        time.sleep(0.2)
        grund = self._warte_ruhig(40)
        if grund:
            self.melde("Nach Stopp nicht ruhig", f"{grund}\n{self.faeden()}")
        self.pruefe_ruhe()

    def _warte_ruhig(self, s) -> str:
        ende, gut = time.monotonic() + s, 0
        while time.monotonic() < ende:
            grund = self.ist_ruhig()
            gut = 0 if grund else gut + 1
            if gut >= 8:
                return ""
            time.sleep(0.15)
        return self.ist_ruhig()

    def faeden(self) -> str:
        namen = {t.ident: t.name for t in threading.enumerate()}
        aus = []
        for i, f in sys._current_frames().items():
            stapel = [z for z in traceback.extract_stack(f) if f"{os.sep}morph{os.sep}" in z.filename or "zufall" in z.filename]
            if stapel and namen.get(i) != "MainThread":
                aus.append(f"  {namen.get(i)}: " + " < ".join(f"{Path(z.filename).name}:{z.lineno} {z.name}" for z in reversed(stapel[-5:])))
        return "\n".join(aus[:30])

    def pruefe_ruhe(self) -> None:
        d, w = self.d, self.d.tools
        abo = d.ways.get("abo")
        if abo is not None:  # was er nach einem Absturz von Claude Code bis zum Neustart weglässt, soll danach wieder drankommen
            abo.without_image = abo.cannot_switch_level = abo.cannot_warm_up = abo.without_effort = abo.without_partial = False

        def soll(gut, was, mehr=""):
            if not gut:
                self.melde(was, str(mehr))
        for name, l in {"_satz_sperre": d._sentence_lock, "karte": d.approval_card._one_at_a_time, "tafel": w._board_lock, "ablage": w._clipboard_lock, "alltag": d.everyday._lock, "strom": d.stream._lock, "dauer": d.long_task._lock, "zettel": d.notes._lock,
                        "vorhang": d.curtain._lock, **({"warm": abo._process_lock, "bild": abo._image_lock, "dienst": abo.service._lock} if abo else {})}.items():
            ok = l.acquire(timeout=5)
            soll(ok, f"Sperre {name} bleibt besetzt", self.faeden())
            if ok:
                l.release()
        soll(d._task_with_key in (True, False), "_auftrag_mit_taste")
        soll(w.task.plan is None and w.task.permission is None and not w.task.teaches_routine or True, "Plan oder Erlaubnis übrig")
        soll(w.task.permission is None, "Erlaubnis übrig")
        soll(not w.interrupted.is_set(), "dazwischen bleibt gesetzt")
        soll(d.figure.last == d.figure.check(), "Figur zeigt etwas anderes, als ist", d.figure.last)
        soll((d.stage.steht.get("zustand") or {}).get("zustand") == d.figure.last, "Bühne zeigt einen anderen Zustand", d.stage.steht.get("zustand"))
        soll(w._outside_since is None, "Fremdzeit läuft weiter")
        soll(not w.acting_now, "mitten bleibt gesetzt")
        soll(not d.chat.task_from_chat, "vom_chat bleibt gesetzt")
        soll(not getattr(d, "_ends_quietly", False), "_leise bleibt gesetzt: Der nächste Stopp wäre stumm")
        if d._ear_should_listen():
            soll(self.ear.listening.is_set(), "Das Ohr hört nicht mehr zu")
        from morph.common import configuration, texts
        from morph.tools.errors import nothing_follows
        a = d.everyday
        soll(a.offer is None and not a._question_coming and a.question_until < time.monotonic() and not a._side_question, "Nach Stopp gilt noch ein Angebot oder eine Frage", f"{a.offer} {a._question_coming} {a.question_until - time.monotonic():.1f}")
        soll(not d.long_work.question and d.plan is None, "Nach Stopp steht noch ein Plan oder eine Frage offen", f"{d.long_work.question!r} {d.plan}")
        soll(w.next_call is nothing_follows, "Vom letzten Aufruf blieb etwas hängen")
        bis = time.monotonic() + 12
        while w._clipboard_pending and time.monotonic() < bis:
            time.sleep(0.2)
        soll(w._clipboard_before is None and not w._clipboard_pending, "Die Zwischenablage des Nutzers kam nicht zurück", f"{w._clipboard_before} {w._clipboard_pending}")
        soll(texts._TASK_LANGUAGE is None, "Die Sprache des letzten Auftrags gilt weiter", texts._TASK_LANGUAGE)
        soll(getattr(d, "_level_before", None) is None, "Er denkt weiter gründlicher", d.config["gehirn"]["gruendlichkeit"])
        v, video = d.curtain, (d.config.values.get("buehne") or {}).get("videomodus") is True
        soll(v._depth == 0, "Vorhang bleibt mitten im Foto")
        soll(v.is_on == video, "Videomodus: Einstellung und Bühne uneins", f"{video} / {v.is_on}")
        soll(not d.voice.muted or video, "Stumm ohne Videomodus")  # umgekehrt darf es sein: "Stimme an" im Videomodus
        datei = configuration.read(self.folder)
        for t, n in (("gehirn", "modell"), ("gehirn", "weg"), ("gehirn", "gruendlichkeit"), ("ohr", "modus"), ("ohr", "sprache"), ("mund", "an")):
            soll(datei[t].get(n) == d.config[t].get(n), f"einstellungen.toml: {t}.{n} steht anders da, als es gilt", f"{datei[t].get(n)!r} / {d.config[t].get(n)!r}")
        lebende = [p for p in self.prozesse if not p.tot]
        soll(len(lebende) <= 2, "Claude Code bleiben übrig", f"{[p.run_id for p in lebende]}\n{self.faeden()}")
        self.prozesse = lebende
        soll(len(d.brain.history) <= 3, "verlauf wächst", len(d.brain.history))
        jetzt = time.monotonic()
        liste = {f["nr"]: s + dauer for s, dauer, f in w.drawings if "marke" not in f and f.get("nr")}
        bald = {nr for nr, bis in [*liste.items(), *((n, g["bis"]) for n, g in d.stage.tafel.items())] if bis - jetzt < 4}
        soll(set(liste) - bald == set(d.stage.tafel) - bald, "Was dasteht und was er glaubt, ist nicht dasselbe", f"nur in seiner Liste {sorted(set(liste) - set(d.stage.tafel) - bald)}, nur auf der Bühne {sorted(set(d.stage.tafel) - set(liste) - bald, key=str)}")
        vorgesehen = 45
        n = threading.active_count()
        soll(n < self.reason["faeden"] + vorgesehen, "Fäden wachsen", f"{self.reason['faeden']} -> {n}\n{self.faeden()}")
        soll(len(w.drawings) < 120, "zeichnungen wächst", len(w.drawings))
        soll(len(w.marks._marks) < 40, "Marken wachsen", len(w.marks._marks))
        soll(len(d.voice._sounds) < 60, "Töne wachsen", len(d.voice._sounds))
        soll(d.sentences.qsize() == 0 and d.card_mail.qsize() < 60, "Post der Karte wächst", d.card_mail.qsize())
        if abo:
            leben = [p for p in (abo._warm, abo._reserve, abo._attempt and abo._attempt.process) if p]
            soll(len(leben) <= 2, "Mehr als zwei Claude Code auf Vorrat", leben)
            soll(set(abo.service.gates) <= {p.run_id for p in leben}, "Schranken übrig", abo.service.gates)
        # und er nimmt den nächsten Satz an
        d.circles.take()
        if d.chat.gate is not None:
            d.chat.gate.disconnect()
        d.card_mail.queue.clear()
        if d.recording is not None:
            d.take_sentence("Verwerfen", True)
        if (kennen := getattr(d, "_introduction", None)) is not None and kennen.is_running:
            d.take_sentence("Später", True)
            soll(not kennen.is_running, "«Später» beendet das Kennenlernen nicht", kennen.step)
        n, vorher = self._n + 1, len(self.auftraege)
        satz = self.satz("Klick auf den Knopf Übernehmen")
        self._saetze[self._n] = True
        self.notiere(f"Probe: {satz}")
        vorige = self.auftrag
        d.take_sentence(satz, True)
        ende = time.monotonic() + 60
        while time.monotonic() < ende and not any(f"Nummer {n}" in t for t in list(self.da)):
            if self.auftrag is not vorige and not self.auftrag.thread.is_alive():
                break  # Claude starb oder schwieg, der Auftrag ist trotzdem zu Ende
            time.sleep(0.05)
        soll(self.auftrag is not vorige, "Nimmt den nächsten Satz nicht an", f"{satz}\n{self.faeden()}")
        self.pc.getippt.add("pause")
        self._warte_ruhig(40)

    # -- Schluss
    def beende(self) -> None:
        d = self.d
        self.notiere("Beenden mitten in allem")
        ab = time.monotonic()
        d.take_sentence("Alles beenden", True)  # ohne Rückfrage; bei "Beende dich" fragt er zuerst, ob nur ihn oder alles
        laufend = self.auftrag
        for _ in range(3):
            time.sleep(self.rng.random() * 0.6)
            d.take_sentence(self.rng.choice(FREI + KURZ), True)
        if self.auftrag is not laufend:
            self.melde("Nach «Beenden» begann noch ein Auftrag", self.auftrag.satz)
        if not self._exit.wait(20):
            self.melde("Beenden hängt", self.faeden())
        elif self._exit_at - ab > 9:
            self.melde("Beenden brauchte lange", f"{self._exit_at - ab:.1f} s")
        if [z.get("wie") for z in d.log.lines if z["ereignis"] == "beendet"][:1] == ["Frist"]:
            self.melde("Beenden nur über die Frist", self.faeden())

    def laufe(self, schritte: int, ruhe_alle: int = 40) -> None:
        for i in range(schritte):
            self.schritt()
            if (i + 1) % ruhe_alle == 0:
                self.ruhe(von_selbst=self.rng.random() < 0.5)
            if len(self.funde) > 12:
                break
        if self.rng.random() < 0.7:
            for _ in range(3):
                self.schritt()
        self.beende()


def lauf(start: int, schritte: int, faktor: float, laut: bool, weg: str, sperren: Sperren) -> Regie:
    r = Regie(start, tempo=random.Random(start).choice((0.3, 1.0, 1.0, 2.0)), laut=laut, weg=weg)
    r.haengt = []
    threading.Thread(target=sperren.wache, args=("__main__.py:220", 2.0, r.haengt), daemon=True).start()
    r.stiche = random.Random(start).choice((0.0, 0.05, 0.15))
    if start % 3 == 0:
        sperren.stoert = lambda: r.rng_faden().random() < 0.02 and time.sleep(r.rng_faden().random() * 0.2)
    r.laufe(schritte)
    for a, b in sperren.kreise():
        if a < b:
            r.melde(f"Sperren in beiden Reihenfolgen: {a} und {b}", f"{sperren.kanten.get((a, b), '')}\n---- andersherum:\n{sperren.kanten.get((b, a), 'über Dritte')}")
    return r


def zeige(r: Regie, je: int = 2, alles: bool = False) -> None:
    gezeigt = collections.Counter()
    for was, mehr, verlauf, prot, schritt in r.funde:
        gezeigt[was] += 1
        if gezeigt[was] <= je:
            print(f"\n=== Startwert {r.start}, Schritt {schritt}: {was}\n{mehr}\n-- davor:\n" + "\n".join(verlauf[-14:]) + "\n-- Protokoll:\n" + "\n".join(prot[-300 if alles else -80 if "nicht ruhig" in was or "nicht zur Ruhe" in was else -16:]), file=ECHT.stdout, flush=True)


def several(start: int, runs: int, arguments: list[str]) -> int:
    """One process per run: a run changes the clock and the locks of its whole process."""
    red = []
    for value in range(start, start + runs):
        # the last value given counts, so these two replace what was typed
        done = subprocess.run([sys.executable, __file__, *arguments, "--start", str(value), "--runs", "1"], stdin=subprocess.DEVNULL)
        if done.returncode:
            red.append(value)
    print(f"{runs} runs, {len(red)} with a finding" + (f": start values {red}" if red else ""), flush=True)
    return 1 if red else 0


def haupt() -> int:
    global FAKTOR, GNADE_S
    p = argparse.ArgumentParser()
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--schritte", "--steps", type=int, default=300)
    p.add_argument("--runs", type=int, default=1, help="so many runs, each with the next start value")
    p.add_argument("--faktor", type=float, default=FAKTOR)
    p.add_argument("--weg", default="", help="abo oder api; sonst nach dem Startwert")
    p.add_argument("--gnade", type=float, default=GNADE_S, help="wirkliche Sekunden nach dem Stopp, in denen eine angefangene Handlung noch zu Ende gehen darf")
    p.add_argument("--laut", action="store_true")
    p.add_argument("--alles", action="store_true", help="zu jedem Fund das ganze Protokoll davor statt der letzten Zeilen")
    p.add_argument("--zaehle", action="store_true", help="was im Protokoll wie oft vorkam")
    a = p.parse_args()
    if a.runs > 1:
        return several(a.start, a.runs, sys.argv[1:])
    FAKTOR, GNADE_S = a.faktor, a.gnade
    faulthandler.enable()
    sys.setswitchinterval(0.0005)
    schneller(a.faktor)
    sperren = Sperren()
    sperren.an()
    ab = ECHT.monotonic()
    weg = a.weg or ("api" if a.start % 5 == 0 else "abo")
    with contextlib.redirect_stdout(io.StringIO()):
        r = lauf(a.start, a.schritte, a.faktor, a.laut, weg, sperren)
    zeige(r, alles=a.alles)
    if a.alles:
        print("\n".join(json.dumps(z, ensure_ascii=False, default=str)[:400] for z in list(r.d.log.lines)), file=ECHT.stdout, flush=True)
    if not sperren.gehalten:  # else it would look for deadlocks and see no lock at all
        r.melde("no lock of the program was watched")
    lang = {k: round(v, 1) for k, v in sorted(sperren.gehalten.items(), key=lambda x: -x[1])[:4]}
    print(f"Startwert {a.start}: {r.schritte} Schritte, {len(r.auftraege) and r.auftrag.nr} Aufträge, {r._karten} Karten, {len(r.pc.taten)} Handlungen, {r.d.stage.gesamt} Nachrichten an die Bühne, "
          f"{ECHT.monotonic() - ab:.0f} s, {len(r.funde)} Funde {dict(collections.Counter(f[0] for f in r.funde)) or ""}; Sperren am längsten: {lang}", file=ECHT.stdout, flush=True)
    if a.zaehle:
        print("Hielt den Satz lange: " + json.dumps(dict(collections.Counter(r.haengt).most_common(4)), ensure_ascii=False), file=ECHT.stdout)
        print("Protokoll: " + json.dumps(dict(r.gezaehlt.most_common()), ensure_ascii=False), file=ECHT.stdout, flush=True)
    shutil.rmtree(r.folder, ignore_errors=True)
    os._exit(1 if r.funde else 0)


if __name__ == "__main__":
    sys.exit(haupt())
