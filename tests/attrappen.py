"""Attrappen für Hände, Augen, Bühne, Mund, Freigabe und den Claude-Dienst."""
from __future__ import annotations

import threading
from types import SimpleNamespace as N

from morph.desktop.coordinates import ScreenView
from morph.safety.gatekeeper import Target


class Haende:
    def __init__(self):
        self.tat, self.fokus, self.unter, self.vorn = [], Target("notepad.exe", "Editor", "Text", "edit"), {}, Target("notepad.exe", "Editor")
        self.open = [N(process="notepad.exe", title="Unbenannt - Editor"), N(process="chrome.exe", title="PostFinance - Google Chrome")]
        self.mouse, self.weg, self.el = (5, 5), False, []

    def target_at(self, x, y):
        w = self.unter.get((x, y), Target("notepad.exe", "Editor", "Datei", "menuitem"))
        return w.pop(0) if isinstance(w, list) and len(w) > 1 else w[0] if isinstance(w, list) else w

    def target_in_focus(self): return self.fokus
    def front_target(self): return self.vorn
    def front_handle(self): return "vorn"
    def bring_back(self, h): self.tat.append(("bereit",))
    def taken_over(self): return self.weg
    def release(self):  # wie windows.Hand: eine Mausbewegung davor gilt nicht mehr als Übernahme
        self.weg = False
        self.tat.append(("bereit",))
    def wait_until_key_is_up(self): self.tat.append(("bereit",))
    def look(self): pass
    def cursor(self): return self.mouse
    def move(self, x, y): self.tat.append(("bewege", x, y))
    def click(self, x, y, art, tasten): self.tat.append((art, x, y, tasten))
    def drag(self, *a): self.tat.append(("ziehe", *a))
    def scroll(self, *a): self.tat.append(("rolle", *a))
    def type_text(self, text, halt):
        for i in range(0, max(len(text), 1), 40):
            halt()
        self.tat.append(("tippe", text))
    def key(self, kombi, mal): self.tat.append(("taste", kombi, mal))
    def hold(self, kombi, s, halt=None): self.tat.append(("halte", kombi, s))
    def all_windows(self): return self.open
    def find_window(self, t): return next((f for f in self.open if t.lower() in (f.title + f.process).lower()), None)
    def place_window(self, f, platz): self.tat.append(("platz", f.title, platz))
    monitore_liste = [{"bereich": (0, 0, 2560, 1440), "arbeit": (0, 0, 2560, 1392)}]
    def monitors(self): return self.monitore_liste
    def set_rect(self, f, ziel):
        self.tat.append(("rechteck", f.title, tuple(ziel)))
        return tuple(ziel)
    def launch(self, name):
        self.tat.append(("oeffne", name))
        if name != "gibtsnicht":
            self.vorn = Target(name.lower() + ".exe", name)
        return (name != "gibtsnicht"), f"{name} offen"
    def open_page(self, url): self.tat.append(("webseite", url))
    def elements(self): return self.el
    def selected_text(self): return "markierter Text"
    def render_image(self, svg, breite, hoehe):
        self.tat.append(("rendern", len(svg), breite, hoehe))
        return b"DIB", (int(breite or 800), int(hoehe or 600))
    def put_image_on_clipboard(self, dib): self.tat.append(("ablage", dib))

    def taten(self): return [t for t in self.tat if t[0] != "bereit"]


class Augen:
    def __init__(self, schirme=((0, 0, 2560, 1440),)): self.schirme, self.bilder, self.nr, self.ruhen = schirme, 0, 0, 0
    def count(self): return len(self.schirme)
    def image(self, nr=None):
        self.nr = self.nr if nr is None else nr
        self.bilder += 1
        return b"\xff\xd8bild", ScreenView.of(*self.schirme[self.nr])
    def cutout(self, abbild, bereich): return b"\xff\xd8zoom"
    def wait_until_still(self, hoechstens=0.6): self.ruhen += 1


class Buehne:
    card_is_open, card_screen = False, None  # what the real stage says as long as no card is up
    def __init__(self): self.post = []
    def send(self, d): self.post.append(d)
    def is_missing(self): return False
    def card_is_missing(self): return self.is_missing()


class Mund:
    def __init__(self): self.said = []
    def say(self, t): self.said.append(t)
    def words_since(self, when): return [str(s[1]) if isinstance(s, tuple) else str(s) for s in self.said]
    def quiet_since(self): return time.monotonic()  # only just


class Freigabe:
    def __init__(self, antwort=False): self.antwort, self.fragen, self.countdowns, self.ansagen, self.beim_countdown = antwort, [], [], [], None
    def ask(self, *a, easy=False, voice_counts=False, unimportant=False, collection=None, question="", in_words=0):
        self.fragen.append(a)
        self.question, self.in_words = question, in_words
        self.collection = collection
        self.easy, self.voice_counts, self.unimportant = easy, voice_counts, unimportant
        return self.antwort
    def countdown(self, aktion, ziel, inhalt, taken_over=lambda: False, seconds=None, easy=False, announcement="", voice_counts=False, unimportant=False, in_words=0):
        self.countdowns.append((aktion, ziel, inhalt))
        self.ansagen.append(announcement)
        self.seconds, self.easy, self.voice_counts, self.unimportant = seconds, easy, voice_counts, unimportant
        if self.beim_countdown:  # z.B. Der Nutzer nimmt die Maus oder das Ziel wechselt
            self.beim_countdown()
        return self.antwort


_nr = iter(range(1, 10**6))


def ruf(werkzeug, kasten=False, /, **eingabe):
    b = N(type="tool_use", id=f"tu_{next(_nr)}", name=werkzeug, input=eingabe)
    if kasten:
        b.toolset_name = "computer"
    return b


def text(t): return N(type="text", text=t)


def antwort(*bloecke, grund=None):
    grund = grund or ("tool_use" if any(b.type == "tool_use" for b in bloecke) else "end_turn")
    return N(content=list(bloecke), stop_reason=grund, model="claude-opus-5-5",
             usage=N(input_tokens=3000, output_tokens=100, cache_read_input_tokens=0, cache_creation_input_tokens=0, speed="fast"))


class Klient:
    """Spielt vorbereitete Antworten ab und prüft jede Anfrage auf die Regeln des Dienstes."""
    def __init__(self, *antworten):
        self.antworten, self.anfragen, self.vorige = list(antworten), [], None
        self.beta = N(messages=self)

    def stream(self, **kw):
        naechste = self.antworten.pop(0)
        if isinstance(naechste, Exception):
            raise naechste
        pruefe_gespraech(kw["messages"])
        if self.vorige:
            assert repr(kw["messages"][:len(self.vorige)]) == self.vorige_text, "Verlauf wurde nachträglich geändert"
        self.vorige, self.vorige_text = list(kw["messages"]), repr(kw["messages"])
        self.anfragen.append(kw | {"messages": list(kw["messages"])})

        class Strom:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def __iter__(s): return iter([1, 2])
            def get_final_message(s): return naechste
        return Strom()


def pruefe_gespraech(nachrichten):
    for i, n in enumerate(nachrichten):
        assert n["role"] == ("user" if i % 2 == 0 else "assistant")
        if n["role"] == "assistant":
            rufe = [b for b in n["content"] if b.type == "tool_use"]
            antworten = nachrichten[i + 1]["content"]
            assert [b.id for b in rufe] == [a["tool_use_id"] for a in antworten], "genau ein Ergebnis je Aufruf"
            for b, a in zip(rufe, antworten):
                assert (getattr(b, "toolset_name", None) == "computer") == (a.get("toolset_name") == "computer"), "toolset_name fehlt"


def stoppknopf(): return threading.Event()


def figur(buehne, **quellen):
    from morph.overlay.figure import Figure
    return Figure(buehne.send, **quellen)
