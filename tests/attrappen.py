"""Attrappen für Hände, Augen, Bühne, Mund, Freigabe und den Claude-Dienst."""
from __future__ import annotations

import threading
from types import SimpleNamespace as N

from dirigent.koordinaten import Abbild
from dirigent.pfoertner import Lage


class Haende:
    def __init__(self):
        self.tat, self.fokus, self.unter, self.vorn = [], Lage("notepad.exe", "Editor", "Text", "edit"), {}, Lage("notepad.exe", "Editor")
        self.offen = [N(prozess="notepad.exe", titel="Unbenannt - Editor"), N(prozess="chrome.exe", titel="PostFinance - Google Chrome")]
        self.maus, self.weg, self.el = (5, 5), False, []

    def lage_bei(self, x, y):
        w = self.unter.get((x, y), Lage("notepad.exe", "Editor", "Datei", "menuitem"))
        return w.pop(0) if isinstance(w, list) and len(w) > 1 else w[0] if isinstance(w, list) else w

    def lage_fokus(self): return self.fokus
    def lage_vorn(self): return self.vorn
    def vorn_merken(self): return "vorn"
    def vorn_zurueck(self, h): self.tat.append(("bereit",))
    def uebernommen(self): return self.weg
    def loslassen(self):  # wie windows.Hand: eine Mausbewegung davor gilt nicht mehr als Übernahme
        self.weg = False
        self.tat.append(("bereit",))
    def bereit(self): self.tat.append(("bereit",))
    def blick(self): pass
    def cursor(self): return self.maus
    def bewege(self, x, y): self.tat.append(("bewege", x, y))
    def klick(self, x, y, art, tasten): self.tat.append((art, x, y, tasten))
    def ziehe(self, *a): self.tat.append(("ziehe", *a))
    def rolle(self, *a): self.tat.append(("rolle", *a))
    def tippe(self, text, halt):
        for i in range(0, max(len(text), 1), 40):
            halt()
        self.tat.append(("tippe", text))
    def taste(self, kombi, mal): self.tat.append(("taste", kombi, mal))
    def halte(self, kombi, s, halt=None): self.tat.append(("halte", kombi, s))
    def fenster(self): return self.offen
    def finde_fenster(self, t): return next((f for f in self.offen if t.lower() in (f.titel + f.prozess).lower()), None)
    def platziere(self, f, platz): self.tat.append(("platz", f.titel, platz))
    monitore_liste = [{"bereich": (0, 0, 2560, 1440), "arbeit": (0, 0, 2560, 1392)}]
    def monitore(self): return self.monitore_liste
    def setze_rechteck(self, f, ziel):
        self.tat.append(("rechteck", f.titel, tuple(ziel)))
        return tuple(ziel)
    def oeffne(self, name):
        self.tat.append(("oeffne", name))
        if name != "gibtsnicht":
            self.vorn = Lage(name.lower() + ".exe", name)
        return (name != "gibtsnicht"), f"{name} offen"
    def webseite(self, url): self.tat.append(("webseite", url))
    def elemente(self): return self.el
    def markierung(self): return "markierter Text"
    def bild_rendern(self, svg, breite, hoehe):
        self.tat.append(("rendern", len(svg), breite, hoehe))
        return b"DIB", (int(breite or 800), int(hoehe or 600))
    def bild_ablegen(self, dib): self.tat.append(("ablage", dib))

    def taten(self): return [t for t in self.tat if t[0] != "bereit"]


class Augen:
    def __init__(self, schirme=((0, 0, 2560, 1440),)): self.schirme, self.bilder, self.nr, self.ruhen = schirme, 0, 0, 0
    def anzahl(self): return len(self.schirme)
    def bild(self, nr=None):
        self.nr = self.nr if nr is None else nr
        self.bilder += 1
        return b"\xff\xd8bild", Abbild.von(*self.schirme[self.nr])
    def ausschnitt(self, abbild, bereich): return b"\xff\xd8zoom"
    def ruhe(self, hoechstens=0.6): self.ruhen += 1


class Buehne:
    def __init__(self): self.post = []
    def sende(self, d): self.post.append(d)


class Mund:
    def __init__(self): self.gesagt = []
    def sage(self, t): self.gesagt.append(t)


class Freigabe:
    def __init__(self, antwort=False): self.antwort, self.fragen, self.countdowns, self.ansagen, self.beim_countdown = antwort, [], [], [], None
    def frage(self, *a, leicht=False, stimme=False, unwichtig=False, sammlung=None):
        self.fragen.append(a)
        self.sammlung = sammlung
        self.leicht, self.stimme, self.unwichtig = leicht, stimme, unwichtig
        return self.antwort
    def countdown(self, aktion, ziel, inhalt, uebernommen=lambda: False, sekunden=None, leicht=False, ansage="", stimme=False, unwichtig=False):
        self.countdowns.append((aktion, ziel, inhalt))
        self.ansagen.append(ansage)
        self.sekunden, self.leicht, self.stimme, self.unwichtig = sekunden, leicht, stimme, unwichtig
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
    from dirigent.figur import Figur
    return Figur(buehne.sende, **quellen)
