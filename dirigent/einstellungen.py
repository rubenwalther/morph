"""Alle Einstellungen an einer Stelle: wie sie heissen, was sie tun, welche Werte es gibt, was gerade gilt, wie man sie ändert, ab wann es gilt und ob
es ihm mehr erlaubt. Reine Daten und Logik, keine Oberfläche.

Daraus entstehen:
- das Menü der App (menue, app.UNTERMENUES),
- was Claude auf Wunsch selbst umstellt (saetze, werkzeuge.UMSTELLEN),
- was die Einstellungsseite der App zeigt (jetzt) und was jeder Klick darauf tut (setze). Wie es dort heisst, steht in web/app/texte.js.

Neu in einstellungen.toml? Dann hierher, oder mit Grund nach AUSGENOMMEN: tests/test_einstellungen.py zählt auf, was fehlt. So ist es am 23.12. passiert,
dass es ein neues Aussehen gab, Claude es aber nicht umstellen konnte.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import konfig as konfigmodul
from . import namen
from .konfig import ZWEITKONTO, ZWEITKONTO_NAME

ZWEI = tuple[str, str]  # (Deutsch, Englisch)
HOERT, HOERT_WERTE, MITHOEREN = "ohr.hoert", ("name", "frei", "taste", "immer"), ("immer", "frei")  # keine Zeile in der Datei, sondern modus und immer_zuhoeren zusammen (hoert)
SOFORT, AUFTRAG, NEUSTART = "sofort", "auftrag", "neustart"  # ab wann eine Änderung gilt: gleich, ab dem nächsten Auftrag, ab dem nächsten Start
GRUPPEN: dict[str, ZWEI] = {
    "name": ("Name und Anrede", "Names"), "stimme": ("Stimme", "Voice"), "zuhoeren": ("Zuhören", "Listening"), "aussehen": ("Aussehen", "Look"), "darf": ("Wie viel er selbst darf", "What it may do on its own"),
    "denken": ("Womit er denkt", "How it thinks"), "schirm": ("Bildschirme", "Screens"), "kosten": ("Kosten", "Costs"), "helfer": ("Helfer im Browser", "Browser helpers"), "versuche": ("Experimente", "Experiments")}


@dataclass(frozen=True)
class Wert:
    wert: object  # so steht er in einstellungen.toml
    name: ZWEI
    satz: ZWEI = ("", "")  # der feste Satz, der ihn einstellt; leer: nur mit der Maus oder in der Datei
    mehr: bool = False  # erlaubt ihm mehr als die anderen Werte, oder kostet Geld


@dataclass(frozen=True)
class Einstellung:
    id: str  # "ohr.modus" ist [ohr] modus
    gruppe: str
    name: ZWEI
    was: ZWEI  # ein Satz in einfachen Worten, was sie tut
    vorgabe: object
    werte: tuple[Wert, ...] = ()
    art: str = "wahl"  # wahl, schalter, text, zahl, taste, stimme, mikrofon, liste (nur in der Datei)
    gilt: str = NEUSTART
    wie: ZWEI = ("", "")  # wie man sie sagt, wo der Wert frei ist: "Nenn dich Nova"
    grenzen: tuple = ()  # bei Zahlen: (von, bis)
    mehr: str = ""  # bei Zahlen: "hoch" oder "tief", in welche Richtung sie ihm mehr erlaubt oder mehr kostet
    menue: str = ""  # Titel im Menü der App; leer: dort nicht
    werkzeug: str = ""  # so heisst sie im Werkzeug `einstellung`, wo Claude sie nicht über den Satz umstellt
    fein: bool = False  # für Leute, die es genau wissen wollen: nicht auf den ersten Blick zeigen

    @property
    def tabelle(self) -> str:
        return self.id.partition(".")[0]

    @property
    def schluessel(self) -> str:
        return self.id.partition(".")[2]

    @property
    def rechte(self) -> bool:
        """Gibt mindestens einer der Werte ihm mehr Rechte?"""
        return bool(self.mehr) or any(w.mehr for w in self.werte)


def _an_aus(an: ZWEI = ("", ""), aus: ZWEI = ("", ""), mehr: bool | None = None, an_name: ZWEI = ("An", "On"), aus_name: ZWEI = ("Aus", "Off")) -> tuple[Wert, Wert]:
    """mehr: bei welchem der beiden Werte er mehr darf."""
    return Wert(True, an_name, an, mehr is True), Wert(False, aus_name, aus, mehr is False)


def _schalter(id_: str, gruppe: str, name: ZWEI, was: ZWEI, vorgabe: bool, werte=None, **kw) -> Einstellung:
    return Einstellung(id_, gruppe, name, was, vorgabe, werte or _an_aus(), "schalter", **kw)


def _zahl(id_: str, gruppe: str, name: ZWEI, was: ZWEI, vorgabe, von, bis, **kw) -> Einstellung:
    return Einstellung(id_, gruppe, name, was, vorgabe, (), "zahl", grenzen=(von, bis), **{"fein": True} | kw)


_KONTO_NAME, _KONTO_SATZ = (ZWEITKONTO_NAME, "Second account"), ("Nimm das Zweitkonto", "Use the second account")

EINSTELLUNGEN: tuple[Einstellung, ...] = (
    # -- Name und Anrede --
    Einstellung("ohr.name", "name", ("Sein Name", "Its name"), ("So heisst er, und darauf hört er. Kurze Namen und Alltagswörter überhört oder verwechselt er.", "What it is called and what it listens for. It misses or mixes up short names and everyday words."), "", art="text",
                gilt=SOFORT, wie=("Nenn dich", "Call yourself")),
    Einstellung("nutzer.name", "name", ("Name für die Anrede", "Your name"), ("Mit diesem Namen spricht er den Menschen vor dem PC an.", "The name it uses for you."), "", art="text", gilt=SOFORT, wie=("Nenn mich", "Call me")),
    Einstellung("nutzer.anrede", "name", ("Du oder Sie", "Du or Sie (German)"), ("Wie er auf Deutsch redet: per Du oder per Sie.", "How formal its German is. English stays the same."), "sie", (
        Wert("sie", ("Sie", "Sie (formal)"), ("Sag Sie zu mir", "Sag Sie zu mir")), Wert("du", ("Du", "Du (informal)"), ("Sag du zu mir", "Sag du zu mir"))), gilt=SOFORT),
    Einstellung("ohr.sprache", "name", ("Sprache", "Language"), ("In welcher Sprache er hört, spricht und schreibt. Ein ganzer Satz in der anderen geht trotzdem.", "The language it hears, speaks and writes. A whole sentence in the other one still works."), "de", (
        Wert("de", ("Deutsch", "German"), ("Auf Deutsch umstellen", "Switch to German")), Wert("en", ("Englisch", "English"), ("Auf Englisch umstellen", "Switch to English"))), gilt=SOFORT),
    # -- Stimme --
    _schalter("mund.an", "stimme", ("Stimme", "Voice"), ("Aus: Was er sagen würde, steht nur in der Sprechblase.", "Off: what it would say only appears in the speech bubble."), True,
              _an_aus(("Stimme an", "Voice on"), ("Stimme aus", "Voice off")), gilt=SOFORT),
    Einstellung("mund.redet", "stimme", ("Wie viel er redet", "How much it talks"), ("Wenig: nur Antworten, Ergebnisse und was er wissen muss, in einem kurzen Satz. Alles andere steht an der Figur.", "Little: only answers, results and what it needs to know, in one short sentence. The rest appears next to the figure."), "normal", (
        Wert("normal", ("Normal", "Normal"), ("Red wieder normal", "Talk normally again")), Wert("wenig", ("Wenig", "Little"), ("Red nicht so viel", "Talk less")),
        Wert("nichts", ("Gar nicht", "Not at all"), ("Stimme aus", "Voice off"))), gilt=SOFORT),  # "nichts" ist dasselbe wie mund.an = false und steht auch so in der Datei (konfig.redet_zeilen)
    Einstellung("mund.stimme_de", "stimme", ("Stimme auf Deutsch", "German voice"), ("Wie er auf Deutsch klingt. Zum Anhören: «Lass mich andere Stimmen hören».", "How it sounds in German. To listen: «Let me hear other voices»."), "", art="stimme", gilt=SOFORT),
    Einstellung("mund.stimme_en", "stimme", ("Stimme auf Englisch", "English voice"), ("Wie er auf Englisch klingt. Zum Anhören: «Lass mich englische Stimmen hören».", "How it sounds in English. To listen: «Let me hear other voices»."), "", art="stimme", gilt=SOFORT),
    Einstellung("mund.tempo", "stimme", ("Sprechtempo", "Speaking speed"), ("Wie schnell er spricht: 1.0 ist normal, «Sprich langsamer» und «Sprich schneller» gehen auch.", "How fast it speaks: 1.0 is normal; «Speak slower» and «Speak faster» work, too."), "1.0", art="zahl", gilt=SOFORT, grenzen=(0.65, 1.6)),
    _zahl("mund.lautstaerke", "stimme", ("Lautstärke der Stimme", "Volume of the voice"), ("Wie laut er spricht, in Prozent. Musik und Videos bleiben, wie sie sind.", "How loud it speaks, in percent. Music and videos stay as they are."), 100, 10, 100, gilt=SOFORT, fein=False),
    Einstellung("mund.stimme", "stimme", ("Google-Stimme", "Google voice"), ("Welche Stimme von Google er nimmt, wenn ein Google-Schlüssel da ist.", "Which Google voice it uses when there is a Google key."), "de-DE-Chirp3-HD-Algenib", art="text", fein=True),
    _zahl("mund.zeichen_je_monat", "stimme", ("Google-Zeichen im Monat", "Google characters per month"), ("So viel spricht er höchstens mit Google, danach mit einer Stimme auf dem PC.", "The most it speaks with Google; after that it uses a voice on the PC."), 400000, 0, 5000000, mehr="hoch"),
    Einstellung("mund.piper", "stimme", ("Stimme auf dem PC", "Voice on the PC"), ("Welche Gratis-Stimme er ohne Google nimmt.", "Which free voice it uses without Google."), "de_DE-thorsten-high", art="text", fein=True),
    # -- Zuhören --
    Einstellung("tasten.sprechen", "zuhoeren", ("Sprechtaste", "Push-to-talk key"), ("Halten und sprechen. Das geht immer, auch wenn Musik läuft.", "Hold it and talk. This always works, even while music plays."), "rshift", art="taste", gilt=SOFORT),
    Einstellung("tasten.stopp", "zuhoeren", ("Stopp-Taste", "Stop key"), ("Hält sofort alles an. Zweimal Escape geht auch.", "Stops everything at once. Escape twice works, too."), "pause", art="taste", fein=True),
    Einstellung("ohr.modus", "zuhoeren", ("Zuhören", "Listening"), ("Ob er nur auf seinen Namen hört, aus dem Zusammenhang versteht, wann er gemeint ist, oder jeden Satz im Zimmer nimmt.", "Whether it listens for its name only, understands from the context when you mean it, or takes every sentence in the room."), "morph", (
        Wert("immer", ("Immer (jeder Satz ist ein Auftrag)", "Always (every sentence is a task)"), ("Hör immer zu", "Always listen"), True),
        Wert("frei", ("Frei (versteht, wann er gemeint ist)", "Free (understands when you mean it)"), ("Hör frei zu", "Listen freely"), True),
        Wert("morph", ("Nur auf das Weckwort", "Only the wake word"), ("Nur noch auf das Weckwort", "Only listen for the wake word"))), gilt=SOFORT, menue="Zuhören"),
    _schalter("ohr.frei_handeln", "zuhoeren", ("Ohne Namen handeln", "Act without its name"), ("Nur bei «Frei». Aus: Er zeigt nur, wann er sich gemeint fühlt. An: Er tut es auch; vor Senden, Löschen und Bezahlen wartet immer eine Karte.",
              "Only with «Free». Off: it only shows when it thinks you mean it. On: it also does it; before sending, deleting and paying a card always waits."), False, _an_aus(mehr=True), gilt=SOFORT),
    _schalter("ohr.immer_zuhoeren", "zuhoeren", ("Auf seinen Namen hören", "Listen for its name"), ("Aus: Er hört nur, solange die Sprechtaste gehalten ist.", "Off: it only listens while the push-to-talk key is held."), True, gilt=SOFORT),
    Einstellung("ohr.mikrofon", "zuhoeren", ("Mikrofon", "Microphone"), ("Leer: das Mikrofon, das Windows gerade nimmt. Wechseln: «Nimm das neue Mikrofon».", "Empty: the microphone Windows is using. To switch: «Use the new microphone»."), "", art="mikrofon", gilt=SOFORT),
    Einstellung("ohr.weckwoerter", "zuhoeren", ("Weckwörter ohne eigenen Namen", "Wake words without a name of its own"), ("Worauf er hört, solange er keinen eigenen Namen hat.", "What it listens for while it has no name of its own."), ["morph", "dirigent"], art="liste", fein=True),
    Einstellung("ohr.woerter", "zuhoeren", ("Namen, die er kennen soll", "Names it should know"), ("Namen und Fachwörter, mit Komma getrennt, damit er sie richtig schreibt.", "Names and technical words, separated by commas, so that it spells them right."), "", art="text", gilt=SOFORT, fein=True),
    Einstellung("ohr.modell", "zuhoeren", ("Spracherkennung mit Grafikkarte", "Speech recognition with a graphics card"), ("Welches Modell die Sprache erkennt, wenn eine Grafikkarte von NVIDIA da ist.", "Which model recognizes speech when there is an NVIDIA graphics card."), "large-v3-turbo", art="text", fein=True),
    Einstellung("ohr.modell_cpu", "zuhoeren", ("Spracherkennung ohne Grafikkarte", "Speech recognition without a graphics card"), ("Klein ist schnell, gross versteht besser.", "Small is fast, large understands better."), "small", (
        Wert("small", ("Klein und schnell", "Small and fast")), Wert("medium", ("Mittel", "Medium")), Wert("large-v3-turbo", ("Gross und genau", "Large and accurate"))), fein=True),
    _schalter("ohr.mitschreiben", "zuhoeren", ("Schon beim Sprechen erkennen", "Recognize while you speak"), ("Er antwortet schneller und hört ein Stopp sofort, braucht aber eine Grafikkarte.", "It answers faster and hears a stop at once, but needs a graphics card."), True, fein=True),
    _schalter("ohr.zweisprachig", "zuhoeren", ("Beide Sprachen verstehen", "Understand both languages"), ("Ein ganzer Satz in der anderen Sprache wird auch so erkannt. Aus, falls er die Sprachen verwechselt.", "A whole sentence in the other language is recognized as such. Off if it mixes them up."), True, fein=True, gilt=SOFORT),
    # -- Aussehen --
    Einstellung("buehne.aussehen", "aussehen", ("Aussehen", "Look"), ("Tafel, Karte und Merkzettel dunkel, hell oder wie von Hand gezeichnet.", "Board, card and notes: dark, light or as if drawn by hand."), "dunkel", (
        Wert("dunkel", ("Dunkel", "Dark"), ("Mach die Tafel dunkel", "Make the board dark")), Wert("hell", ("Hell", "Light"), ("Mach die Tafel hell", "Make the board light")),
        Wert("klassisch", ("Klassische Tafel", "Classic board"), ("Nimm die klassische Tafel", "Use the classic board"))), gilt=SOFORT, menue="Aussehen"),
    Einstellung("buehne.schrift", "aussehen", ("Schriftgrösse", "Text size"), ("Wie gross die Schrift in Karte, Sprechblase, Zettel und App ist. «Grössere Schrift» geht auch.", "How large the text is on card, bubble, notes and app. «Bigger text» works, too."), 1.0, (
        Wert(1.0, ("Normal", "Normal")), Wert(1.15, ("Gross", "Large")), Wert(1.3, ("Sehr gross", "Very large"))), gilt=SOFORT),
    Einstellung("buehne.figur", "aussehen", ("Grösse der Figur", "Size of the figure"), ("Wie gross die Figur mit ihren Knöpfen ist. «Mach dich grösser» geht auch.", "How large the figure and its buttons are. «Make yourself bigger» works, too."), 1.0, (
        Wert(0.8, ("Klein", "Small")), Wert(1.0, ("Normal", "Normal")), Wert(1.25, ("Gross", "Large")), Wert(1.5, ("Riesig", "Huge"))), gilt=SOFORT),
    Einstellung("buehne.skin", "aussehen", ("Figur", "Figure"), ("Wie die Figur aussieht. Aurora wohnt unten in der Mitte und fliegt nur los, um etwas zu zeigen. Zieht man sie weg, kehrt sie zurück.", "What the figure looks like. Aurora lives at the bottom center above the taskbar and only takes off to show something. Drag it away, and it returns."), "morph", (
        Wert("morph", ("Morph", "Morph")), Wert("aurora", ("Aurora", "Aurora"))), gilt=SOFORT),
    Einstellung("aurora.bewegung", "aussehen", ("Bewegung von Aurora", "Aurora's movement"), ("Wie Aurora losfliegt und heimkehrt: im Bogen, als Tropfen oder als Strom.", "How Aurora takes off and returns home: in an arc, as a drop or as a stream."), "bogen", (
        Wert("bogen", ("Bogen", "Arc")), Wert("tropfen", ("Tropfen", "Drop")), Wert("strom", ("Strom", "Stream"))), gilt=SOFORT),
    Einstellung("aurora.look", "aussehen", ("Farbe von Aurora", "Aurora's colour"), ("Automatisch heisst: Perle, wenn es hell ist, Aurora, wenn es dunkel ist.", "Automatic means Pearl when it is light and Aurora when it is dark."), "auto", (
        Wert("auto", ("Automatisch", "Automatic")), Wert("perle", ("Perle", "Pearl")), Wert("aurora", ("Aurora", "Aurora"))), gilt=SOFORT),
    _schalter("aurora.plopp", "aussehen", ("Plopp beim Heimkommen", "Plop on coming home"), ("Kommt Aurora von einem Flug zurück, macht es ganz leise Plopp. Nie in einem Anruf, während einer Aufnahme oder wenn die Stimme aus ist.",
              "When Aurora returns from a flight, there is a very quiet plop. Never during a call or a recording, or while the voice is off."), True, gilt=SOFORT),
    _schalter("buehne.klein", "aussehen", ("Klein, wenn er nichts tut", "Small when idle"), ("An: Hat er nichts zu tun und nichts zu sagen, macht er sich klein und blass am Rand.", "On: when it has nothing to do and nothing to say, it gets small and pale at the edge."), False, gilt=SOFORT),
    _schalter("buehne.stammplatz", "aussehen", ("Stammplatz unten in der Mitte", "Home at the bottom center"),
              ("An: Er wohnt über der Taskleiste und kehrt nach jedem Zeigen und Klicken dorthin zurück. Wo man ihn hinzieht, ist sein neuer Stammplatz.",
               "On: it lives above the taskbar and returns there after pointing and clicking. Drag it away, and that is its new home."), False, gilt=SOFORT),
    _schalter("buehne.zeiger", "aussehen", ("Haut um den Mauszeiger", "Skin around the pointer"), ("Man sieht am Zeiger, wann er die Maus führt.", "The pointer shows when it is moving the mouse."), True, gilt=SOFORT),
    _schalter("buehne.rahmen", "aussehen", ("Rahmen um das Fenster", "Frame around the window"), ("Ein feiner Rahmen zeigt, in welchem Fenster er gerade arbeitet.", "A thin frame shows which window it is working in."), True, gilt=SOFORT),
    _zahl("hand.klickpause_s", "aussehen", ("Ruhe vor dem Klick", "Pause before a click"), ("So viele Sekunden zeigt er erst auf die Stelle, bevor er klickt. 0: sofort.", "How many seconds it points at the spot before it clicks. 0: at once."), 0.0, 0, 3, gilt=SOFORT, fein=False),
    _schalter("buehne.videomodus", "aussehen", ("Videomodus", "Video mode"), ("An: Bildschirmaufnahmen zeigen auch die Figur und die Tafel.", "On: screen recordings also show the figure and the board."), False,
              _an_aus(("Videomodus an", "Video mode on"), ("Videomodus aus", "Video mode off"), an_name=("Videomodus an (Figur in OBS sichtbar)", "Video mode on (figure visible in OBS)"), aus_name=("Videomodus aus", "Video mode off")), gilt=SOFORT, menue="Video"),
    _schalter("buehne.video_stumm", "aussehen", ("Im Video stumm", "Silent in videos"), ("An: Im Videomodus schreibt er nur, in der Sprechblase. Aus: Er redet auch dann.", "On: in video mode it only writes, in the speech bubble. Off: it talks then, too."), True, gilt=SOFORT),
    _schalter("buehne.video_untertitel", "aussehen", ("Untertitel im Video", "Subtitles in videos"), ("Im Videomodus steht unten, was gesagt wurde.", "In video mode, what was said appears at the bottom."), True, fein=True, gilt=SOFORT),
    # -- Wie viel er selbst darf --
    Einstellung("freigabe.karten", "darf", ("Karten", "Cards"), ("Wann er vorher fragt: immer, oder nur bei dem, was andere betrifft, Geld kostet oder sich nicht zurücknehmen lässt.", "When it asks first: always, or only for what affects others, costs money or can't be undone."), "immer", (
        Wert("immer", ("Immer", "Always"), ("Karten immer", "Cards every time")), Wert("wichtig", ("Nur bei Wichtigem", "Only for important things"), ("Karten nur bei Wichtigem", "Cards only for important things"), True)), gilt=SOFORT, menue="Karten"),
    _schalter("dauer.immer", "darf", ("Persistent-Modus", "Persistent mode"), ("An: Er bleibt an jedem Auftrag dran, bis er erledigt ist, ohne Grenze für Zeit und Kosten.", "On: it keeps at every task until it is done, without a limit for time and cost."), False,
              _an_aus(("Persistent-Modus an", "Persistent mode on"), ("Persistent-Modus aus", "Persistent mode off"), True, an_name=("An (bleibt dran, ohne Zeit- und Kostengrenze je Auftrag)", "On (keeps at it, no time or cost limit per task)")), gilt=SOFORT, menue="Persistent-Modus"),
    _schalter("pfoertner.zahlwoerter", "darf", ("Bezahlseiten sperren", "Block payment pages"), ("Fenster mit Payment, Checkout oder Bezahlen im Titel fasst er nicht an. Banken und Kartenfelder bleiben immer gesperrt.", "It does not touch windows with Payment or Checkout in the title. Banks and card fields always stay blocked."), True,
              _an_aus(("Zahlwörter-Sperre an", "Enable payment words lock"), ("Zahlwörter-Sperre aus", "Allow payment words"), False, an_name=("Sperre an (Payment, Checkout ... gesperrt)", "Block on (Payment, Checkout ... blocked)"),
                      aus_name=("Sperre aus (Banken und Kartenfelder bleiben gesperrt)", "Block off (banks and card fields stay blocked)")), gilt=SOFORT, menue="Zahlwörter"),
    _schalter("freigabe.ja_ohne_taste", "darf", ("Ja sagen ohne Taste", "Say yes without the key"), ("An: Sein Name und «mach es trotzdem» genügen, solange am PC nichts redet. Nie beim Löschen und Installieren.", "On: its name and «do it anyway» are enough while nothing on the PC is talking. Never for deleting and installing."), False, _an_aus(mehr=True), gilt=SOFORT),
    _schalter("freigabe.countdown_nur_mit_taste", "darf", ("Von selbst senden nur mit Taste", "Send by itself only with the key"), ("Aus: Auch nach einem Ruf mit seinem Namen zählt eine Karte herunter, statt zu warten.", "Off: a card also counts down after a call by name instead of waiting."), True, _an_aus(mehr=False), gilt=SOFORT),
    _schalter("freigabe.einstellungen_nur_mit_taste", "darf", ("Umstellen nur mit Taste", "Change settings only with the key"), ("Aus: Umstellen und Fenster schliessen gehen auch mit seinem Namen statt mit der Sprechtaste.", "Off: changing settings and closing windows also works with its name instead of the key."), True, _an_aus(mehr=False), gilt=SOFORT),
    _zahl("freigabe.countdown_s", "darf", ("Sekunden zum Abbrechen", "Seconds to cancel"), ("So lange zählt eine Karte herunter, bevor er handelt.", "How long a card counts down before it acts."), 3, 1, 10, mehr="tief", gilt=SOFORT),
    _zahl("freigabe.bedenkzeit_s", "darf", ("Bedenkzeit nach dem Ja", "Time to think after a yes"), ("So lange lässt sich ein Ja noch zurücknehmen, wo man vielleicht nicht zusieht.", "How long a yes can be taken back where nobody may be watching."), 5, 0, 30, mehr="tief", gilt=SOFORT),
    _zahl("freigabe.warten_s", "darf", ("So lange wartet eine Karte", "How long a card waits"), ("Danach verfällt sie, und nichts geschieht. In Sekunden.", "After that it expires and nothing happens. In seconds."), 120, 10, 3600, gilt=SOFORT),
    _zahl("dauer.minuten", "darf", ("Langer Auftrag: Minuten", "Long task: minutes"), ("So lange bleibt er höchstens an einem langen Auftrag.", "The longest it keeps at a long task."), 60, 1, 480, mehr="hoch"),
    _zahl("dauer.durchgaenge", "darf", ("Langer Auftrag: Anläufe", "Long task: attempts"), ("So oft setzt er höchstens neu an.", "The most times it starts over."), 20, 1, 100, mehr="hoch"),
    _zahl("gehirn.max_runden", "darf", ("Schritte je Auftrag", "Steps per task"), ("Nach so vielen Runden mit Claude hört er auf und fragt.", "After this many rounds with Claude it stops and asks."), 40, 5, 200, mehr="hoch", gilt=AUFTRAG),
    # -- Womit er denkt --
    Einstellung("gehirn.modell", "denken", ("Modell", "Model"), ("Welches Claude denkt: Sonnet ist schnell, Opus ist klüger, Haiku ist am billigsten.", "Which Claude does the thinking: Sonnet is fast, Opus is smarter, Haiku is the cheapest."), "claude-sonnet-5-5", (
        Wert("claude-opus-5-6", ("Opus 5.6", "Opus 5.6"), ("Nimm Opus 5.6", "Use Opus 5.6")), Wert("claude-opus-5-5", ("Opus 5.5", "Opus 5.5"), ("Nimm Opus 5.5", "Use Opus 5.5")), Wert("claude-sonnet-5-5", ("Sonnet", "Sonnet"), ("Nimm Sonnet", "Use Sonnet")),
        Wert("claude-haiku-5-5", ("Haiku", "Haiku"), ("Nimm Haiku", "Use Haiku")), Wert("claude-fable-5-2", ("Fable (experimentell)", "Fable (experimental)"), ("Nimm Fable", "Use Fable"))), gilt=AUFTRAG, menue="Modell", werkzeug="modell"),
    Einstellung("gehirn.weg", "denken", ("Weg", "Path"), ("Worüber er denkt: mit Guthaben, mit einem Claude-Abo oder ganz auf diesem PC.", "How it reaches a model: with credits, with a Claude subscription or entirely on this PC."), "api", (
        Wert("api", ("API (Guthaben)", "API (credits)"), ("Schalte auf API", "Switch to the API"), True), Wert("abo", ("Abo (Claude Code)", "Subscription (Claude Code)"), ("Schalte auf Abo", "Switch to the subscription")),
        Wert("lokal", ("Lokal (Ollama)", "Local (Ollama)"), ("Schalte auf lokal", "Switch to local"))), gilt=AUFTRAG, menue="Weg", werkzeug="weg"),
    Einstellung("gehirn.konto", "denken", ("Konto", "Account"), ("Auf welches der beiden Claude-Konten es geht.", "Which of the two Claude accounts it uses."), "privat", (
        Wert("privat", ("Privat", "Private"), ("Zurück aufs private Konto", "Use my private account")), Wert(ZWEITKONTO, _KONTO_NAME, _KONTO_SATZ)), gilt=AUFTRAG, menue="Konto", werkzeug="konto"),
    Einstellung("gehirn.gruendlichkeit", "denken", ("Gründlichkeit", "Thinking effort"), ("Wie lange er nachdenkt: Mehr ist genauer, aber langsamer.", "How long it thinks: more is more accurate, but slower."), "low", tuple(
        Wert(s, n, (f"Effort immer auf {s}", f"Effort always to {s}")) for s, n in (("low", ("Schnell", "Fast")), ("medium", ("Mittel", "Medium")), ("high", ("Gründlich", "Thorough")), ("xhigh", ("Sehr gründlich", "Very thorough")), ("max", ("So gründlich wie möglich", "As thorough as possible")))), gilt=SOFORT),
    _schalter("gehirn.schnell", "denken", ("Schnellmodus", "Fast mode"), ("Schnellere Antworten zum doppelten Preis, nur mit Opus und Guthaben.", "Faster answers at twice the price, only with Opus and credits."), False, _an_aus(("Schnellmodus an", "Fast mode on"), ("Schnellmodus aus", "Fast mode off")), gilt=AUFTRAG),
    Einstellung("gehirn.lokal_modell", "denken", ("Modell auf diesem PC", "Model on this PC"), ("Welches Modell Ollama nimmt, wenn er ganz auf diesem PC denkt.", "Which model Ollama uses when it thinks entirely on this PC."), "qwen2.5vl:3b", art="text", gilt=AUFTRAG, fein=True),
    _schalter("gehirn.vorausdenken", "denken", ("Schon beim Sprechen mitdenken", "Think along while you speak"), ("Claude sieht den Bildschirm schon, bevor der Satz fertig ist. Das ist schneller und braucht etwas mehr Kontingent.", "Claude sees the screen before the sentence is finished. That is faster and uses a little more quota."), True, gilt=SOFORT, fein=True),
    _schalter("gehirn.vorwaermen", "denken", ("Claude bereithalten", "Keep Claude ready"), ("Startet Claude Code schon im Leerlauf und spart rund zwei Sekunden je Auftrag.", "Starts Claude Code while idle and saves about two seconds per task."), True, gilt=AUFTRAG, fein=True),
    _schalter("gehirn.vorab_bild", "denken", ("Bild schon beim Sprechen", "Screenshot while you speak"), ("Macht das erste Bild, während noch gesprochen wird.", "Takes the first screenshot while you are still talking."), True, gilt=SOFORT, fein=True),
    _schalter("gehirn.mitzeichnen", "denken", ("Zeichnen beim Schreiben", "Draw while writing"), ("Zeichnungen erscheinen Stück für Stück statt erst am Schluss.", "Drawings appear piece by piece instead of only at the end."), True, gilt=SOFORT, fein=True),
    _schalter("gehirn.bild_nach_aktion", "denken", ("Nach jeder Handlung hinsehen", "Look after every action"), ("Er schickt nach jeder Handlung gleich ein neues Bild mit.", "It sends a new screenshot right after every action."), True, fein=True),
    _zahl("gehirn.bild_tokens", "denken", ("Grösse der Bilder", "Size of the screenshots"), ("Grösser: Er liest Kleines besser, aber jeder Schritt dauert länger und kostet mehr.", "Larger: it reads small text better, but every step takes longer and costs more."), 1600, 400, 4784),
    _zahl("gehirn.einfuegen_ab", "denken", ("Text einfügen ab", "Paste text from"), ("Ab so vielen Zeichen fügt er Text ein, statt ihn zu tippen. 0: immer tippen.", "From this many characters on it pastes text instead of typing it. 0: always type."), 20, 0, 10000),
    # -- Bildschirme --
    Einstellung("augen.bildschirm", "schirm", ("Bildschirm", "Screen"), ("Auf welchem Bildschirm er arbeitet und zeichnet.", "Which screen it works and draws on."), "maus", (
        Wert("maus", ("Wo die Maus ist", "Where the mouse is"), ("Folge der Maus", "Follow the mouse")), Wert("links", ("Linker Bildschirm", "Left screen"), ("Arbeite auf dem linken Bildschirm", "Work on the left screen")),
        Wert("rechts", ("Rechter Bildschirm", "Right screen"), ("Arbeite auf dem rechten Bildschirm", "Work on the right screen")),
        Wert("oben", ("Oberer Bildschirm", "Top screen"), ("Arbeite auf dem oberen Bildschirm", "Work on the top screen")), Wert("unten", ("Unterer Bildschirm", "Bottom screen"), ("Arbeite auf dem unteren Bildschirm", "Work on the bottom screen")),
        Wert("mitte", ("Mittlerer Bildschirm", "Middle screen"), ("Arbeite auf dem mittleren Bildschirm", "Work on the middle screen")), Wert("haupt", ("Hauptbildschirm", "Main screen"), ("Arbeite auf dem Hauptbildschirm", "Work on the main screen"))), gilt=SOFORT, menue="Bildschirm"),
    # -- Kosten --
    _zahl("kosten.je_auftrag", "kosten", ("Grenze je Auftrag", "Limit per task"), ("Mehr Guthaben gibt er für einen Auftrag nie aus, in US-Dollar. Das Abo zählt nicht.", "It never spends more credits on one task, in US dollars. The subscription does not count."), 1.0, 0.05, 100, mehr="hoch", fein=False, gilt=SOFORT),
    _zahl("kosten.je_tag", "kosten", ("Grenze je Tag", "Limit per day"), ("Mehr Guthaben gibt er an einem Tag nie aus, in US-Dollar.", "It never spends more credits in a day, in US dollars."), 5.0, 0.05, 1000, mehr="hoch", fein=False, gilt=SOFORT),
    _zahl("kosten.je_monat", "kosten", ("Grenze je Monat", "Limit per month"), ("Mehr Guthaben gibt er in einem Monat nie aus, in US-Dollar.", "It never spends more credits in a month, in US dollars."), 40.0, 0.05, 10000, mehr="hoch", fein=False, gilt=SOFORT),
    _zahl("dauer.usd", "kosten", ("Grenze je langem Auftrag", "Limit per long task"), ("Mehr Guthaben gibt er für einen langen Auftrag nie aus, in US-Dollar.", "It never spends more credits on a long task, in US dollars."), 5.0, 0.05, 100, mehr="hoch"),
    # -- Helfer im Browser --
    Einstellung("schwarm.weg", "helfer", ("Helfer: Weg", "Helpers: path"), ("Worüber die Helfer im Browser denken.", "How the browser helpers reach a model."), "api", (
        Wert("api", ("Guthaben", "Credits"), ("Schwarm über die API", "Swarm over the API"), True), Wert("abo", ("Abo", "Subscription"), ("Schwarm übers Abo", "Swarm over the subscription")), Wert("gemini", ("Gemini", "Gemini"), ("Schwarm mit Gemini", "Swarm with Gemini"))), gilt=AUFTRAG),
    Einstellung("schwarm.modell", "helfer", ("Helfer: Modell", "Helpers: model"), ("Womit die Helfer denken: Haiku ist billig und genügt meistens.", "What the helpers think with: Haiku is cheap and mostly enough."), "claude-haiku-5-5", (
        Wert("claude-haiku-5-5", ("Haiku", "Haiku"), ("Schwarm mit Haiku", "Swarm with Haiku")), Wert("claude-sonnet-5-5", ("Sonnet", "Sonnet"), ("Schwarm mit Sonnet", "Swarm with Sonnet")), Wert("claude-opus-5-5", ("Opus 5.5", "Opus 5.5"), ("Schwarm mit Opus", "Swarm with Opus"))), gilt=AUFTRAG),
    Einstellung("schwarm.gruendlichkeit", "helfer", ("Helfer: Gründlichkeit", "Helpers: effort"), ("Wie lange die Helfer nachdenken.", "How long the helpers think."), "low", (
        Wert("low", ("Schnell", "Fast")), Wert("medium", ("Mittel", "Medium")), Wert("high", ("Gründlich", "Thorough"))), fein=True),
    _zahl("schwarm.max_helfer", "helfer", ("Wie viele Helfer", "How many helpers"), ("So viele Helfer arbeiten höchstens gleichzeitig, wenn der Arbeitsspeicher reicht.", "The most helpers that work at the same time, if there is enough memory."), 4, 1, 8, fein=False, gilt=AUFTRAG),
    Einstellung("schwarm.je_helfer", "helfer", ("Grenze je Helfer", "Limit per helper"), ("Mehr Guthaben gibt ein Helfer nie aus, in US-Dollar. «auto» passt es ans Modell an.", "A helper never spends more credits, in US dollars. «auto» fits it to the model."), "auto", art="text", fein=True, mehr="hoch"),
    _schalter("schwarm.fenster_behalten", "helfer", ("Helferfenster behalten", "Keep helper windows"), ("Aus: Jedes Fenster geht zu, sobald sein Ergebnis da ist. Ausgefüllte Formulare bleiben immer stehen.", "Off: each window closes as soon as its result is in. Filled-in forms always stay."), False, gilt=AUFTRAG),
    _zahl("schwarm.fenster_offen_min", "helfer", ("Helferfenster offen lassen", "Keep helper windows open"), ("So viele Minuten bleiben behaltene Fenster danach noch offen.", "How many minutes the windows you keep stay open afterwards."), 30, 0, 600),
    _zahl("schwarm.text_max", "helfer", ("Text je Seite", "Text per page"), ("So viele Zeichen einer Seite liest ein Helfer.", "How many characters of a page a helper reads."), 5000, 500, 50000),
    Einstellung("schwarm.gemini_modell", "helfer", ("Gemini-Modell", "Gemini model"), ("Welches Modell die Helfer mit Gemini nehmen.", "Which model the helpers use with Gemini."), "", art="text", fein=True),
    # -- Experimente --
    _schalter("mund.nicht_hineinreden", "versuche", ("Nicht hineinreden", "Don't talk over things"), ("Läuft ein Video, ein Anruf oder ein Spiel, steht an der Figur, was er sagen würde. Antworten auf Fragen spricht er, nur kurze im Vollbild nicht.",
              "While a video, a call or a game is playing, what it would say appears next to the figure. It still speaks answers to questions, except short ones in full screen."), True,
              _an_aus(("Red nicht in Videos hinein", "Don't talk over videos"), ("Red auch in Videos hinein", "Talk over videos too")), gilt=SOFORT),
    _schalter("lernen.nachlesen", "versuche", ("Selbst nachlesen", "Look things up"), ("Weiss er nicht weiter, liest er kurz im Internet nach und macht dann weiter.", "When it gets stuck, it reads up on the web and then carries on."), True, gilt=SOFORT),
    _schalter("lernen.papier", "versuche", ("Papers erklären", "Explain papers"), ("Er liest ein ganzes Paper und erklärt es an der Tafel, mit den Abbildungen daraus.", "It reads a whole paper and explains it on the board, with the figures from it."), True, gilt=SOFORT),
    _schalter("lernen.umstellen", "versuche", ("Sich selbst umstellen", "Adjust itself"), ("Er stellt sich um, wie man es ihm sagt, nimmt es zurück und schreibt auf, was es noch nicht gibt.", "It changes itself the way you tell it to, takes it back, and writes down what does not exist yet."), True, gilt=SOFORT),
    _schalter("addons.an", "versuche", ("Add-ons", "Add-ons"), ("Zusätze für ihn, etwa Fokus oder das schwarze Loch. Welche, steht unter «Add-ons». Aus: Keiner wird geladen.", "Extras such as Focus or the black hole. Pick them under «Add-ons». Off: none of them is loaded."), True, gilt=SOFORT),
    _schalter("verbinden.an", "versuche", ("Claude-Chats verbinden", "Connect Claude chats"), ("Claude-Chats auf diesem PC dürfen durch ihn sprechen und um Bilder und Aufträge bitten, jedes Mal mit Karte.", "Claude chats on this PC may speak through it and ask for screenshots and tasks, with a card every time."), False, _an_aus(mehr=True), gilt=SOFORT),
    _schalter("versuche.zuschauen", "versuche", ("Zuschauen", "Watching along"), ("Er meldet sich, wenn etwas fertig ist, und schaut auf Wunsch mit. Bilder bleiben im Arbeitsspeicher.", "It tells you when something is done and watches along if you ask. Pictures stay in memory."), True, gilt=SOFORT),
    _schalter("versuche.ohne_blinzeln", "versuche", ("Videomodus ohne Blinzeln", "Video mode without blinking"), ("Die Figur bleibt in Aufnahmen stehen, auch wenn er selbst ein Bild macht.", "The figure stays in recordings even while it takes its own screenshots."), True, gilt=SOFORT),
    _schalter("versuche.austausch", "versuche", ("Zusammen bauen", "Build together"), ("Er baut in kleinen Schritten vor den eigenen Augen. Wer hineinredet, ändert den letzten Schritt oder nimmt ihn zurück.", "It builds in small steps you can watch. Talk over it to change the last step or take it back."), True, gilt=SOFORT),
    _schalter("versuche.frueh", "versuche", ("Schon beim Reden anfangen", "Start while you talk"), ("«Öffne Spotify und dann ...»: Er öffnet es, während der Satz noch läuft. Nur Programme, Fenster und Seiten.", "«Open Spotify and then ...»: it opens it while the sentence is still going. Only apps, windows and pages."), True, gilt=SOFORT),
    _schalter("versuche.von_selbst", "versuche", ("Mehr von selbst", "Think one step ahead"), ("«Öffne das Video» heisst dann auch: abspielen und gross machen. Nur, was sich gleich zurücknehmen lässt.",
              "«Open the video» then also means: play it, full screen. Only what can be undone right away."), False, gilt=AUFTRAG),
    _schalter("versuche.vorschlagen", "versuche", ("Von selbst vorschlagen", "Make suggestions"), ("Passt gerade etwas, das er kann, bietet er es nach dem Auftrag an, höchstens alle zwanzig Minuten. Ein Nein gilt für immer.",
              "If something it can do fits right now, it offers it after the task, at most every twenty minutes. A no is for good."), True, gilt=AUFTRAG),
    _schalter("versuche.erklaeren", "versuche", ("Beim Bauen erklären", "Explain while building"), ("Zu jedem Schritt beim gemeinsamen Bauen ein kurzer Satz, was und warum. Der nächste wartet, bis er gesagt ist.",
              "When building together, one short sentence for each step: what and why. The next step waits until it is said."), False, gilt=AUFTRAG),
    _schalter("versuche.datei_schreiben", "versuche", ("Dateien direkt schreiben", "Write files directly"), ("Eine Liste oder Notiz als Datei legt er in einem Schritt an und öffnet sie, statt sie in den Editor zu tippen.", "It creates a list or note as a file in one step and opens it, instead of typing it into Notepad."), True, gilt=SOFORT),
    _schalter("versuche.zeigen", "versuche", ("Zeigen, wo es steht", "Show where it says so"), ("Antwortet er aus einer Seite oder einem PDF, gleitet er zur Stelle, markiert sie und zeigt sie vergrössert daneben.",
              "When it answers from a page or a PDF, it glides to the passage, marks it and shows it enlarged beside it."), True, gilt=SOFORT),
    _schalter("buehne.tafel_ordnet", "versuche", ("Tafeln nutzen den Platz", "Boards use their space"), ("Schmal steht alles untereinander, breit nebeneinander, und auf einer grossen Tafel kommen Einzelheiten dazu.",
              "Narrow stacks what is on the board, wide puts it side by side, and a large board adds details."), True, gilt=SOFORT),
    _schalter("versuche.reflexe", "versuche", ("Reflexe", "Reflexes"), ("Was zu schnell ist oder immer gleich, übt er sichtbar, bis es ohne Nachdenken geht: ein Spiel, dieselben Klicks.", "What is too fast or always the same, it practices in plain sight until it works without thinking: a game, the same clicks."), True, gilt=AUFTRAG),
    Einstellung("ordner.wurzeln", "versuche", ("Wo Unterlagen liegen", "Where documents are"), ("In diesen Ordnern sucht er nach Unterlagen. Leer: Desktop, Dokumente, Downloads und OneDrive.", "The folders it searches for documents. Empty: Desktop, Documents, Downloads and OneDrive."), [], art="liste", fein=True),
)
TASTEN = ("rshift", "rctrl", "ralt", "insert", "scrolllock", "pause", *(f"f{i}" for i in range(1, 25)))  # wie windows.SPRECHTASTEN
# Was in einstellungen.toml steht und keine Einstellung für den Nutzer ist: Schlüssel oder ganze Tabelle, mit Grund
AUSGENOMMEN: dict[str, str] = {
    "seiten": "eigene Adressen für «öffne ...», keine Einstellung, sondern eine Liste zum Ergänzen",
    "ohr.name_vorher": "merkt er sich selbst, bis der neue Name einmal erkannt wurde",
    "ohr.name_klingt": "lernt er selbst beim Rufen",
    "schwarm.gemini_preis_ein": "eine Preisliste, keine Wahl: Damit rechnet er nur",
    "schwarm.gemini_preis_aus": "eine Preisliste, keine Wahl: Damit rechnet er nur",
}
NACH_ID: dict[str, Einstellung] = {e.id: e for e in EINSTELLUNGEN}

# Was Claude auf Wunsch auslöst, ohne dass es eine Einstellung wäre: fester Satz (deutsch, englisch)
HANDLUNGEN: dict[str, str] = {"Mach dich grösser": "Make yourself bigger", "Mach dich kleiner": "Make yourself smaller", "Mach dich klein": "Make yourself small", "Geh ganz weg": "Go away completely", "Nicht so klein": "Not that small", "Grössere Schrift": "Bigger text", "Kleinere Schrift": "Smaller text",
                              "Hör nur auf die Taste": "Only listen to the key", "Zeig mir deine Einstellungen": "Show me your settings", "Zeig mir dein Protokoll": "Show me your log",
                                "Prüf dich": "Check yourself", "Zeig dich": "Show yourself", "Richte dich neu ein": "Set yourself up again",
                                "Zeig mir dein Fenster": "Show me your window", "Zeig mir deine letzten Aufträge": "Show me your last tasks", "Zeig mir deinen Bericht": "Show me your report", "Öffne deinen Protokollordner": "Open your log folder",
                                "Kopiere dein Protokoll": "Copy your log", "Kopiere deine Fehler": "Copy your errors", "Starte immer mit Windows": "Start with Windows", "Starte nicht mehr mit Windows": "Start no longer with Windows",
                                "Debug-Modus an": "Debug mode on", "Debug-Modus aus": "Debug mode off", "Starte dich neu": "Restart yourself",
                                "Richte deinen API-Schlüssel ein": "Set up your API key", "Richte dein Claude-Abo ein": "Set up your Claude subscription", "Richte dein Ollama ein": "Set up your Ollama",
                                "Geh weg": "Go away", "Geh auf den anderen Bildschirm": "Go to the other screen", "Komm zurück": "Come back",
                                **{f"Effort auf {s}": f"Effort to {s}" for s in ("low", "medium", "high", "xhigh", "max")}}  # ohne "immer" gilt die Stufe nur für das, woran er gerade ist


def fehlend(roh: dict) -> list[str]:
    """Was in einer einstellungen.toml steht und hier weder beschrieben noch ausgenommen ist."""
    return [f"{t}.{s}" for t, teil in roh.items() if isinstance(teil, dict) and t not in AUSGENOMMEN for s in teil if f"{t}.{s}" not in NACH_ID and f"{t}.{s}" not in AUSGENOMMEN]


# -- Für das Menü der App und für Claude ------------------------------------------------------------------------------------------------------------------
_MENUE = ("Modell", "Weg", "Konto", "Zuhören", "Video", "Aussehen", "Bildschirm", "Karten", "Zahlwörter", "Persistent-Modus")  # in dieser Reihenfolge


def menue() -> tuple[tuple[str, dict[str, str]], ...]:
    """Die Untermenüs der App: Titel, dann je Eintrag der feste Satz dafür (beides deutsch, app.menue_text übersetzt)."""
    nach = {e.menue: {w.name[0]: w.satz[0] for w in e.werte} for e in EINSTELLUNGEN if e.menue}
    return tuple((titel, nach[titel]) for titel in _MENUE)


def saetze() -> dict[str, str]:
    """Was Claude auf Wunsch selbst umstellt, als fester Satz (deutsch, englisch). Modell, Weg und Konto haben im Werkzeug eigene Werte."""
    return {w.satz[0]: w.satz[1] for e in EINSTELLUNGEN if not e.werkzeug for w in e.werte if w.satz[0]} | HANDLUNGEN


def frei() -> dict[str, str]:
    """Dasselbe, wo noch ein Wert dazugehört: "Nenn dich" und ein Name."""
    return {e.wie[0]: e.wie[1] for e in EINSTELLUNGEN if e.wie[0]}


def auf_englisch(satz: str) -> str:
    """Der feste Satz, wie ihn ein englischer Nutzer liest."""
    alle = saetze()
    if satz in alle:
        return alle[satz]
    anfang = next((de for de in frei() if satz.startswith(de + " ")), "")
    return frei()[anfang] + satz[len(anfang):] if anfang else satz


# -- Was im Fenster steht und keinen festen Satz hat: Claude stellt es mit Name und Wert um (werkzeuge `einstellung`, was = einzeln) --------------------------------
def ohne_satz(alle: bool = False) -> list[Einstellung]:
    """alle: auch, was nur für Leute ist, die es genau wissen wollen."""
    return [e for e in EINSTELLUNGEN if e.art != "liste" and not e.wie[0] and not all(w.satz[0] for w in e.werte or (Wert("", ("", "")),)) and (alle or not e.fein)]


def finde(name: str) -> Einstellung | None:
    """Beim Namen, wie er im Fenster steht (deutsch oder englisch), oder bei der Kennung."""
    n = " ".join(str(name).split()).casefold()
    return next((e for e in EINSTELLUNGEN if e.art != "liste" and n in (e.id, e.name[0].casefold(), e.name[1].casefold())), None)


def wert_aus(e: Einstellung, text: str):
    """"aus", "Gross", "1,2" oder "F8" als Wert dieser Einstellung. FalscherWert, wenn es keiner ist."""
    t = " ".join(str(text).split())
    n = t.casefold()
    if e.art == "schalter":
        return geprueft(e, True if n in ("an", "ein", "on", "ja", "yes", "true") else False if n in ("aus", "off", "nein", "no", "false") else t)
    if e.art == "wahl":
        return geprueft(e, next((w.wert for w in e.werte if n in (str(w.wert).casefold(), w.name[0].casefold(), w.name[1].casefold())), t))
    return geprueft(e, n.replace(" ", "") if e.art == "taste" else t)


def gibt_mehr(e: Einstellung, neu, werte: dict) -> bool:
    """Dürfte er mit diesem Wert mehr als jetzt, oder kostete es mehr? Dann fragt er zuerst. Ebenso bei der Stopp-Taste."""
    jetzt_ = gilt_jetzt(e, werte)
    if e.mehr:
        try:
            return (float(neu) > float(jetzt_)) if e.mehr == "hoch" else float(neu) < float(jetzt_)
        except ValueError:  # "auto"
            return True
    return neu != jetzt_ and (e.id == "tasten.stopp" or any(w.mehr and w.wert == neu for w in e.werte))


def wert_name(e: Einstellung, wert) -> str:
    from .texte import sprache
    return next((w.name[sprache() == "en"] for w in e.werte if w.wert == wert), str(wert)).lower() if e.werte else str(wert).upper() if e.art == "taste" else str(wert)


# -- Für die Einstellungsseite ----------------------------------------------------------------------------------------------------------------------------
def gilt_jetzt(e: Einstellung, werte: dict):
    """Der Wert, der gerade gilt: aus den Einstellungen, sonst die Vorgabe. Wo konfig eine eigene Regel hat (Tippfehler, Fehlendes), gilt sie auch hier."""
    regel = {"buehne.figur": lambda w: konfigmodul.groesse(w, "figur"), "buehne.schrift": lambda w: konfigmodul.groesse(w, "schrift"), "buehne.aussehen": konfigmodul.aussehen, "buehne.skin": lambda w: konfigmodul.skin(w)["wer"], "aurora.bewegung": lambda w: konfigmodul.skin(w)["bewegung"], "aurora.look": lambda w: konfigmodul.skin(w)["look"], "augen.bildschirm": konfigmodul.arbeitsschirm, "ohr.sprache": konfigmodul.sprache, "pfoertner.zahlwoerter": konfigmodul.zahlwoerter_sperre, "dauer.immer": konfigmodul.persistent,
             "verbinden.an": konfigmodul.verbinden_an, "addons.an": konfigmodul.addons_an, "versuche.reflexe": konfigmodul.reflexe_an, "freigabe.karten": konfigmodul.karten, "freigabe.ja_ohne_taste": konfigmodul.ja_ohne_taste, "freigabe.countdown_nur_mit_taste": konfigmodul.countdown_nur_mit_taste,
             "freigabe.einstellungen_nur_mit_taste": konfigmodul.einstellungen_nur_mit_taste, "nutzer.anrede": lambda w: "du" if namen.duzt(w) else "sie", "buehne.video_stumm": konfigmodul.video_stumm,
             "mund.redet": konfigmodul.redet, "mund.nicht_hineinreden": konfigmodul.nicht_hineinreden}.get(e.id)
    if regel is not None:
        return regel(werte)
    teil = werte.get(e.tabelle)
    wert = teil.get(e.schluessel) if isinstance(teil, dict) else None
    if e.id == "ohr.modus":
        return wert if wert in MITHOEREN else e.vorgabe
    if e.id == "ohr.weckwoerter":
        return list(getattr(wert, "vorgabe", None) or wert or e.vorgabe)
    return e.vorgabe if wert is None else wert


def hoert(werte: dict) -> str:
    """Worauf er hört, als eine Wahl: "name" (sein Name und die Taste), "frei", "taste" oder "immer". In der Datei sind es zwei Zeilen, modus und immer_zuhoeren."""
    ohr = werte.get("ohr") if isinstance(werte.get("ohr"), dict) else {}
    return ohr["modus"] if ohr.get("modus") in MITHOEREN else "taste" if ohr.get("immer_zuhoeren") is False else "name"


def jetzt(werte: dict) -> dict[str, object]:
    """Was gerade gilt, je Kennung, für die Seite der App. Wie es dort heisst und aussieht, weiss die Seite (web/app/texte.js)."""
    return {e.id: gilt_jetzt(e, werte) for e in EINSTELLUNGEN} | {HOERT: hoert(werte)}


def hier_wahr(wert: str, schirme: list[str] | None) -> bool:
    """Gibt es diesen Bildschirm (Wert von augen.bildschirm) hier? schirme: ordnen.schirm_namen, None heisst unbekannt: dann bleibt alles zur Wahl."""
    return schirme is None or wert in ("maus", "haupt", *schirme)


class FalscherWert(ValueError):
    """Es geht nicht. Der Text ist der Grund, in einfachen Worten für die Oberfläche. nochmals: Gibt er denselben Wert nochmals ein, gilt er trotzdem."""
    def __init__(self, grund: str, nochmals: bool = False):
        super().__init__(grund)
        self.nochmals = nochmals


def geprueft(e: Einstellung, wert):
    """Der Wert in der Form, in der er in die Datei gehört; FalscherWert, wenn er dort nichts verloren hat."""
    from .texte import T
    if e.art == "liste" or e.art == "schalter" and not isinstance(wert, bool) or e.art == "taste" and wert not in TASTEN:
        raise FalscherWert(T("kon.app.nein.wert"))
    if e.id == "augen.bildschirm" and (str(wert).isdigit() or wert in konfigmodul.SCHIRM_WAHL):  # auch "links oben" bei vieren im Viereck, und eine Nummer, wo kein Name passt
        return str(wert)
    if e.art == "wahl":
        if (treffer := next((w.wert for w in e.werte if w.wert == wert and not isinstance(wert, bool)), None)) is None:
            raise FalscherWert(T("kon.app.nein.wert"))
        return treffer
    if e.art in ("schalter", "taste"):
        return wert
    if e.art == "zahl":
        von, bis = e.grenzen
        try:
            z = float(str(wert).replace(",", "."))
        except ValueError:
            z = float("nan")
        if isinstance(wert, bool) or not von <= z <= bis:  # auch NaN
            raise FalscherWert(T("kon.app.nein.zahl", von=von, bis=bis))
        return str(z) if isinstance(e.vorgabe, str) else int(z) if isinstance(e.vorgabe, int) else z
    text = " ".join(str(wert or "").split())
    if len(text) > 200 or any(z in text for z in '"\\'):
        raise FalscherWert(T("kon.app.nein.text"))
    return text


def _name_taugt(werte: dict, liste, neu: str, trotzdem: bool) -> None:
    from .texte import T
    u = namen.pruefe(neu, namen.nutzer(werte), liste)
    if neu and u.grund and not (trotzdem and u.geht):
        raise FalscherWert(namen.einwand(u) + (" " + T("kon.app.nein.nochmals") if u.geht else ""), u.geht)


def _einstellung(id_: str) -> Einstellung:
    if (e := NACH_ID.get(id_)) is None:
        from .texte import T
        raise FalscherWert(T("kon.app.nein.wert"))
    return e


def _in_die_datei(e: Einstellung, neu) -> None:
    from .texte import T
    if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", e.tabelle, e.schluessel, neu):
        raise FalscherWert(T("kon.app.nein.datei"))


def nur_datei(werte: dict, id_: str, wert, trotzdem: bool = False) -> None:
    """Er läuft gerade nicht: Die Änderung steht nur in der Datei und gilt, sobald er startet. werte: was jetzt darin steht."""
    if id_ == HOERT and wert in HOERT_WERTE:
        _in_die_datei(NACH_ID["ohr.modus"], wert if wert in MITHOEREN else NACH_ID["ohr.modus"].vorgabe)
        if wert not in MITHOEREN:
            _in_die_datei(NACH_ID["ohr.immer_zuhoeren"], wert == "name")
        return
    e = _einstellung(id_)
    neu = geprueft(e, wert)
    if e.id == "ohr.name":
        _name_taugt(werte, namen.weckwoerter(werte), neu, trotzdem)
    for name, w in konfigmodul.redet_zeilen(neu).items() if e.id == "mund.redet" else ((e.schluessel, neu),):
        _in_die_datei(NACH_ID[f"{e.tabelle}.{name}"], w)


def setze(d, id_: str, wert, trotzdem: bool = False) -> str:
    """Eine Einstellung ändern, weil der Nutzer es in der Oberfläche getan hat, ohne dass er dazu etwas sagt. Gibt es dafür einen festen Satz, geht es denselben Weg wie
    gesprochen (sofort, mit allem, was daran hängt); sonst steht es in der Datei. d: das Hauptprogramm. Gibt zurück, ab wann es gilt: "sofort", "auftrag" oder "neustart".
    FalscherWert mit einem Satz zum Zeigen, wenn es nicht geht. Auch bei einem Namen mit einem Haken ("Max ist kurz ..."): Mit trotzdem gilt er."""
    from .texte import T
    from .weiche import verstehe
    if id_ == HOERT:
        if wert not in HOERT_WERTE:
            raise FalscherWert(T("kon.app.nein.wert"))
        d.figur.schlafen(False)  # wer hier wählt, will, dass er wieder zuhört
        if wert in MITHOEREN or d.immer() or d.frei():
            setze(d, "ohr.modus", wert if wert in MITHOEREN else NACH_ID["ohr.modus"].vorgabe)
        return SOFORT if wert in MITHOEREN else setze(d, "ohr.immer_zuhoeren", wert == "name")  # zuletzt: danach richtet sich, ob er jetzt ohne Taste hört
    e = _einstellung(id_)
    neu = geprueft(e, wert)
    satz = next((w.satz[0] for w in e.werte if w.wert == neu and w.satz[0]), "") or (f"{e.wie[0]} {neu}" if e.wie[0] and neu else "")
    if e.id == "ohr.name":
        _name_taugt(d.k.werte, d.k["ohr"]["weckwoerter"], neu, trotzdem)
        namen.nenne(d, neu or d.k["ohr"]["weckwoerter"].vorgabe[0])  # leer: wieder die Vorgabe
        return e.gilt
    if e.id == "dauer.immer" or satz:
        with d.leise() as gesagt:
            if e.id == "dauer.immer":
                d.antwort(d.persistent_modus(neu))  # der Klick gilt wie die Taste
            elif (b := verstehe(satz)).art in ("frei", "leer"):
                raise FalscherWert(T("kon.app.nein.text"))
            else:
                d.fest(b)
        if e.werte and gilt_jetzt(e, d.k.werte) != neu:  # es fehlt etwas dazu: Claude Code, ein Schlüssel ... Was, hätte er gesagt
            raise FalscherWert(" ".join(gesagt) or T("kon.app.nein.wert"))
        if e.id == "gehirn.weg":
            d.ohne_weg = None  # startete er ohne Verbindung (kennenlernen.py), hat er jetzt eine
        return e.gilt
    if e.id == "tasten.sprechen":
        from . import kennenlernen
        if neu == d.k["tasten"]["stopp"]:
            raise FalscherWert(T("kon.app.nein.taste"))
        kennenlernen.nimm_taste(d, neu)
        return e.gilt
    if e.id == "ohr.mikrofon" and getattr(d, "ohr", None) is not None:
        satz, jetzt_ = d.mikrofon_befehl("nimm" if neu else "standard", neu), str(d.k["ohr"]["mikrofon"]).lower()
        if bool(jetzt_) != bool(neu) or jetzt_ not in neu.lower() and neu.lower() not in jetzt_:
            raise FalscherWert(satz)
        return e.gilt
    _in_die_datei(e, neu)  # zuerst: Die Liste zeigt sonst einen Wert, der nicht gilt
    d.k.werte.setdefault(e.tabelle, {})[e.schluessel] = neu
    d.protokoll.schreibe("einstellung", art=id_, wert=str(neu)[:40] if e.art != "text" else "geändert")
    _gilt_gleich(d, e, neu)
    return e.gilt


def _gilt_gleich(d, e: Einstellung, neu) -> None:
    """Was an einem Wert hängt, den er nicht bei jedem Gebrauch neu liest."""
    if e.tabelle == "nutzer":
        namen.anwenden(d.k.werte)
    elif e.tabelle == "mund" and hasattr(d.mund, "stimme_neu"):
        d.mund.stimme_neu()
    elif e.id == "ohr.immer_zuhoeren" and getattr(d, "ohr", None) is not None:
        (d.ohr.zuhoeren.set if d._ohr_soll() else d.ohr.zuhoeren.clear)()
    elif e.id == "ohr.zweisprachig":
        d.zweisprachig_stellen()
    elif e.tabelle == "lernen":  # Experimente: ausgeschaltet gibt es das Werkzeug gar nicht
        d.lernen_stellen()
    elif e.id == "hand.klickpause_s":
        d.werkzeuge.klickpause_s = neu
    elif e.id == "buehne.rahmen":
        d.werkzeuge.rahmen_stellen(neu)
    elif e.id == "buehne.zeiger":
        d.buehne.sende({"art": "zeiger", "an": neu})
    elif e.id == "buehne.tafel_ordnet":
        d.tafel_ordnet_stellen()
    elif e.id in ("buehne.figur", "buehne.schrift", "buehne.klein", "buehne.stammplatz"):
        d.groesse_zeigen()
    elif e.id in ("buehne.skin", "aurora.bewegung", "aurora.look"):
        d.skin_zeigen()
        d.groesse_zeigen()  # Aurora hat einen Stammplatz, Morph wohnt danach wieder, wo er davor wohnte
    elif e.id == "augen.bildschirm" and not d.beschaeftigt():
        d.schirm_melden()
    elif e.id == "buehne.video_stumm":
        d.mund.stumm = neu and gilt_jetzt(NACH_ID["buehne.videomodus"], d.k.werte) is True
    elif e.id in ("freigabe.countdown_s", "freigabe.bedenkzeit_s", "freigabe.warten_s"):
        setattr(d.freigabe, e.schluessel, neu)
    elif e.id == "freigabe.ja_ohne_taste":
        d.ja_ohne_taste_stellen()
    elif e.id in ("kosten.je_auftrag", "kosten.je_tag", "kosten.je_monat"):
        d.kostenbuch.grenzen = tuple(d.k["kosten"][n] for n in ("je_auftrag", "je_tag", "je_monat"))
    elif e.id == "verbinden.an":
        d.chat.neu_stellen()
    elif e.id in ("versuche.zuschauen", "versuche.ohne_blinzeln"):
        d.schauen_stellen()
    elif e.id == "versuche.datei_schreiben":
        d.schreiben_stellen()
    elif e.id == "versuche.zeigen":
        d.zeigen_stellen()
    elif e.id == "versuche.austausch":
        d.austausch_stellen()
    elif e.id == "versuche.von_selbst":
        d.von_selbst_stellen()
    elif e.id == "versuche.vorschlagen":
        d.vorschlaege_stellen()
    elif e.id == "addons.an":
        d.addons_stellen()
    elif e.id == "versuche.reflexe":
        d.reflexe_stellen()
