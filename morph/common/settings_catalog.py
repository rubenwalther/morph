"""All settings in one place: their names, what they do, their values, what is currently set, how to
change them, when a change takes effect and whether it allows Morph more. Only data and logic, no
user interface.

Derived from this:
- the menu of the app (submenus, app.SUBMENUS),
- what Claude can change on request (fixed_sentences, tool_list.FIXED_SETTINGS),
- what the settings page of the app shows (current_values) and what every click there does (change).
  The names used there are in web/app/texte.js.

Something new in einstellungen.toml? Add it here, or with a reason to NOT_SETTINGS:
tests/test_einstellungen.py lists what is missing. It once happened that there was a new look but
Claude could not switch to it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import configuration as configuration
from . import naming
from .configuration import SECOND_ACCOUNT, SECOND_ACCOUNT_NAME

Bilingual = tuple[str, str]  # (German, English)
# not a line in the file but modus and immer_zuhoeren together (listening_mode)
LISTENING, LISTENING_MODES, ALWAYS_LISTENING = (
    "ohr.hoert",
    ("name", "frei", "taste", "immer"),
    ("immer", "frei"),
)
# when a change takes effect: at once, from the next task, from the next start
AT_ONCE, NEXT_TASK, RESTART = "sofort", "auftrag", "neustart"
GROUPS: dict[str, Bilingual] = {
    "name": ("Name und Anrede", "Names"),
    "stimme": ("Stimme", "Voice"),
    "zuhoeren": ("Zuhören", "Listening"),
    "aussehen": ("Aussehen", "Look"),
    "darf": ("Wie viel er selbst darf", "What it may do on its own"),
    "denken": ("Womit er denkt", "How it thinks"),
    "schirm": ("Bildschirme", "Screens"),
    "kosten": ("Kosten", "Costs"),
    "helfer": ("Helfer im Browser", "Browser helpers"),
    "versuche": ("Experimente", "Experiments"),
}


@dataclass(frozen=True)
class Choice:
    value: object  # as written in einstellungen.toml
    name: Bilingual
    # the fixed sentence that selects it; empty: only with the mouse or in the file
    sentence: Bilingual = ("", "")
    allows_more: bool = False  # allows Morph more than the other values, or costs money


@dataclass(frozen=True)
class Setting:
    id: str  # "ohr.modus" is [ohr] modus
    group: str
    name: Bilingual
    description: Bilingual  # one sentence in plain words about what it does
    default: object
    choices: tuple[Choice, ...] = ()
    # wahl, schalter, text, zahl, taste, stimme, mikrofon, liste (only in the file)
    kind: str = "wahl"
    takes_effect: str = RESTART
    how: Bilingual = ("", "")  # how to say it where the value is free: "Nenn dich Nova"
    limits: tuple = ()  # for numbers: (low, high)
    # for numbers: "hoch" or "tief", the direction in which they allow Morph more or cost more
    raises: str = ""
    menu_title: str = ""  # title in the menu of the app; empty: not there
    # its name in the tool `einstellung`, where Claude does not change it with the sentence
    tool_name: str = ""
    is_advanced: bool = False  # for people who want to know the details: not shown at first glance

    @property
    def table(self) -> str:
        return self.id.partition(".")[0]

    @property
    def key(self) -> str:
        return self.id.partition(".")[2]

    @property
    def grants_rights(self) -> bool:
        """Does at least one of the values give Morph more rights?"""
        return bool(self.raises) or any(choice.allows_more for choice in self.choices)


def _on_off(
    on: Bilingual = ("", ""),
    off: Bilingual = ("", ""),
    allows_more_when: bool | None = None,
    on_name: Bilingual = ("An", "On"),
    off_name: Bilingual = ("Aus", "Off"),
) -> tuple[Choice, Choice]:
    """allows_more_when: the one of the two values that allows more."""
    return Choice(True, on_name, on, allows_more_when is True), Choice(
        False, off_name, off, allows_more_when is False
    )


def _switch(
    id_: str,
    group: str,
    name: Bilingual,
    description: Bilingual,
    default: bool,
    choices: tuple[Choice, ...] | None = None,
    **options: Any,
) -> Setting:
    return Setting(
        id_, group, name, description, default, choices or _on_off(), "schalter", **options
    )


def _number(
    id_: str,
    group: str,
    name: Bilingual,
    description: Bilingual,
    default: Any,
    low: float,
    high: float,
    **options: Any,
) -> Setting:
    options.setdefault("is_advanced", True)
    return Setting(
        id_, group, name, description, default, (), "zahl", limits=(low, high), **options
    )


_ACCOUNT_NAME, _ACCOUNT_SENTENCE = (
    (SECOND_ACCOUNT_NAME, "Second account"),
    ("Nimm das Zweitkonto", "Use the second account"),
)

SETTINGS: tuple[Setting, ...] = (
    # -- name and form of address ------------------------------------------------------------------
    Setting(
        "ohr.name",
        "name",
        ("Sein Name", "Its name"),
        (
            "So heisst er, und darauf hört er. Kurze Namen und Alltagswörter überhört oder "
            "verwechselt er.",
            "What it is called and what it listens for. It misses or mixes up short names and "
            "everyday words.",
        ),
        "",
        kind="text",
        takes_effect=AT_ONCE,
        how=("Nenn dich", "Call yourself"),
    ),
    Setting(
        "nutzer.name",
        "name",
        ("Name für die Anrede", "Your name"),
        ("Mit diesem Namen spricht er den Menschen vor dem PC an.", "The name it uses for you."),
        "",
        kind="text",
        takes_effect=AT_ONCE,
        how=("Nenn mich", "Call me"),
    ),
    Setting(
        "nutzer.anrede",
        "name",
        ("Du oder Sie", "Du or Sie (German)"),
        (
            "Wie er auf Deutsch redet: per Du oder per Sie.",
            "How formal its German is. English stays the same.",
        ),
        "sie",
        (
            Choice("sie", ("Sie", "Sie (formal)"), ("Sag Sie zu mir", "Sag Sie zu mir")),
            Choice("du", ("Du", "Du (informal)"), ("Sag du zu mir", "Sag du zu mir")),
        ),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "ohr.sprache",
        "name",
        ("Sprache", "Language"),
        (
            "In welcher Sprache er hört, spricht und schreibt. Ein ganzer Satz in der anderen "
            "geht trotzdem.",
            "The language it hears, speaks and writes. A whole sentence in the other one still "
            "works.",
        ),
        "de",
        (
            Choice("de", ("Deutsch", "German"), ("Auf Deutsch umstellen", "Switch to German")),
            Choice("en", ("Englisch", "English"), ("Auf Englisch umstellen", "Switch to English")),
        ),
        takes_effect=AT_ONCE,
    ),
    # -- voice -------------------------------------------------------------------------------------
    _switch(
        "mund.an",
        "stimme",
        ("Stimme", "Voice"),
        (
            "Aus: Was er sagen würde, steht nur in der Sprechblase.",
            "Off: what it would say only appears in the speech bubble.",
        ),
        True,
        _on_off(("Stimme an", "Voice on"), ("Stimme aus", "Voice off")),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "mund.redet",
        "stimme",
        ("Wie viel er redet", "How much it talks"),
        (
            "Wenig: nur Antworten, Ergebnisse und was er wissen muss, in einem kurzen Satz. Alles "
            "andere steht an der Figur.",
            "Little: only answers, results and what it needs to know, in one short sentence. The "
            "rest appears next to the figure.",
        ),
        "normal",
        (
            Choice("normal", ("Normal", "Normal"), ("Red wieder normal", "Talk normally again")),
            Choice("wenig", ("Wenig", "Little"), ("Red nicht so viel", "Talk less")),
            # "nichts" is the same as mund.an = false and is written like that in the file
            # (configuration.talkativeness_lines)
            Choice("nichts", ("Gar nicht", "Not at all"), ("Stimme aus", "Voice off")),
        ),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "mund.stimme_de",
        "stimme",
        ("Stimme auf Deutsch", "German voice"),
        (
            "Wie er auf Deutsch klingt. Zum Anhören: «Lass mich andere Stimmen hören».",
            "How it sounds in German. To listen: «Let me hear other voices».",
        ),
        "",
        kind="stimme",
        takes_effect=AT_ONCE,
    ),
    Setting(
        "mund.stimme_en",
        "stimme",
        ("Stimme auf Englisch", "English voice"),
        (
            "Wie er auf Englisch klingt. Zum Anhören: «Lass mich englische Stimmen hören».",
            "How it sounds in English. To listen: «Let me hear other voices».",
        ),
        "",
        kind="stimme",
        takes_effect=AT_ONCE,
    ),
    Setting(
        "mund.tempo",
        "stimme",
        ("Sprechtempo", "Speaking speed"),
        (
            "Wie schnell er spricht: 1.0 ist normal, «Sprich langsamer» und «Sprich schneller» "
            "gehen auch.",
            "How fast it speaks: 1.0 is normal; «Speak slower» and «Speak faster» work, too.",
        ),
        "1.0",
        kind="zahl",
        takes_effect=AT_ONCE,
        limits=(0.65, 1.6),
    ),
    _number(
        "mund.lautstaerke",
        "stimme",
        ("Lautstärke der Stimme", "Volume of the voice"),
        (
            "Wie laut er spricht, in Prozent. Musik und Videos bleiben, wie sie sind.",
            "How loud it speaks, in percent. Music and videos stay as they are.",
        ),
        100,
        10,
        100,
        takes_effect=AT_ONCE,
        is_advanced=False,
    ),
    Setting(
        "mund.stimme",
        "stimme",
        ("Google-Stimme", "Google voice"),
        (
            "Welche Stimme von Google er nimmt, wenn ein Google-Schlüssel da ist.",
            "Which Google voice it uses when there is a Google key.",
        ),
        "de-DE-Chirp3-HD-Algenib",
        kind="text",
        is_advanced=True,
    ),
    _number(
        "mund.zeichen_je_monat",
        "stimme",
        ("Google-Zeichen im Monat", "Google characters per month"),
        (
            "So viel spricht er höchstens mit Google, danach mit einer Stimme auf dem PC.",
            "The most it speaks with Google; after that it uses a voice on the PC.",
        ),
        400000,
        0,
        5000000,
        raises="hoch",
    ),
    Setting(
        "mund.piper",
        "stimme",
        ("Stimme auf dem PC", "Voice on the PC"),
        ("Welche Gratis-Stimme er ohne Google nimmt.", "Which free voice it uses without Google."),
        "de_DE-thorsten-high",
        kind="text",
        is_advanced=True,
    ),
    # -- listening ---------------------------------------------------------------------------------
    Setting(
        "tasten.sprechen",
        "zuhoeren",
        ("Sprechtaste", "Push-to-talk key"),
        (
            "Halten und sprechen. Das geht immer, auch wenn Musik läuft.",
            "Hold it and talk. This always works, even while music plays.",
        ),
        "rshift",
        kind="taste",
        takes_effect=AT_ONCE,
    ),
    Setting(
        "tasten.stopp",
        "zuhoeren",
        ("Stopp-Taste", "Stop key"),
        (
            "Hält sofort alles an. Zweimal Escape geht auch.",
            "Stops everything at once. Escape twice works, too.",
        ),
        "pause",
        kind="taste",
        is_advanced=True,
    ),
    Setting(
        "ohr.modus",
        "zuhoeren",
        ("Zuhören", "Listening"),
        (
            "Ob er nur auf seinen Namen hört, aus dem Zusammenhang versteht, wann er gemeint ist, "
            "oder jeden Satz im Zimmer nimmt.",
            "Whether it listens for its name only, understands from the context when you mean it, "
            "or takes every sentence in the room.",
        ),
        "morph",
        (
            Choice(
                "immer",
                ("Immer (jeder Satz ist ein Auftrag)", "Always (every sentence is a task)"),
                ("Hör immer zu", "Always listen"),
                True,
            ),
            Choice(
                "frei",
                ("Frei (versteht, wann er gemeint ist)", "Free (understands when you mean it)"),
                ("Hör frei zu", "Listen freely"),
                True,
            ),
            Choice(
                "morph",
                ("Nur auf das Weckwort", "Only the wake word"),
                ("Nur noch auf das Weckwort", "Only listen for the wake word"),
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Zuhören",
    ),
    _switch(
        "ohr.frei_handeln",
        "zuhoeren",
        ("Ohne Namen handeln", "Act without its name"),
        (
            "Nur bei «Frei». Aus: Er zeigt nur, wann er sich gemeint fühlt. An: Er tut es auch; "
            "vor Senden, Löschen und Bezahlen wartet immer eine Karte.",
            "Only with «Free». Off: it only shows when it thinks you mean it. On: it also does "
            "it; before sending, deleting and paying a card always waits.",
        ),
        False,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "ohr.immer_zuhoeren",
        "zuhoeren",
        ("Auf seinen Namen hören", "Listen for its name"),
        (
            "Aus: Er hört nur, solange die Sprechtaste gehalten ist.",
            "Off: it only listens while the push-to-talk key is held.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    Setting(
        "ohr.mikrofon",
        "zuhoeren",
        ("Mikrofon", "Microphone"),
        (
            "Leer: das Mikrofon, das Windows gerade nimmt. Wechseln: «Nimm das neue Mikrofon».",
            "Empty: the microphone Windows is using. To switch: «Use the new microphone».",
        ),
        "",
        kind="mikrofon",
        takes_effect=AT_ONCE,
    ),
    Setting(
        "ohr.weckwoerter",
        "zuhoeren",
        ("Weckwörter ohne eigenen Namen", "Wake words without a name of its own"),
        (
            "Worauf er hört, solange er keinen eigenen Namen hat.",
            "What it listens for while it has no name of its own.",
        ),
        ["morph", "dirigent"],
        kind="liste",
        is_advanced=True,
    ),
    Setting(
        "ohr.woerter",
        "zuhoeren",
        ("Namen, die er kennen soll", "Names it should know"),
        (
            "Namen und Fachwörter, mit Komma getrennt, damit er sie richtig schreibt.",
            "Names and technical words, separated by commas, so that it spells them right.",
        ),
        "",
        kind="text",
        takes_effect=AT_ONCE,
        is_advanced=True,
    ),
    Setting(
        "ohr.modell",
        "zuhoeren",
        ("Spracherkennung mit Grafikkarte", "Speech recognition with a graphics card"),
        (
            "Welches Modell die Sprache erkennt, wenn eine Grafikkarte von NVIDIA da ist.",
            "Which model recognizes speech when there is an NVIDIA graphics card.",
        ),
        "large-v3-turbo",
        kind="text",
        is_advanced=True,
    ),
    Setting(
        "ohr.modell_cpu",
        "zuhoeren",
        ("Spracherkennung ohne Grafikkarte", "Speech recognition without a graphics card"),
        ("Klein ist schnell, gross versteht besser.", "Small is fast, large understands better."),
        "small",
        (
            Choice("small", ("Klein und schnell", "Small and fast")),
            Choice("medium", ("Mittel", "Medium")),
            Choice("large-v3-turbo", ("Gross und genau", "Large and accurate")),
        ),
        is_advanced=True,
    ),
    _switch(
        "ohr.mitschreiben",
        "zuhoeren",
        ("Schon beim Sprechen erkennen", "Recognize while you speak"),
        (
            "Er antwortet schneller und hört ein Stopp sofort, braucht aber eine Grafikkarte.",
            "It answers faster and hears a stop at once, but needs a graphics card.",
        ),
        True,
        is_advanced=True,
    ),
    _switch(
        "ohr.zweisprachig",
        "zuhoeren",
        ("Beide Sprachen verstehen", "Understand both languages"),
        (
            "Ein ganzer Satz in der anderen Sprache wird auch so erkannt. Aus, falls er die "
            "Sprachen verwechselt.",
            "A whole sentence in the other language is recognized as such. Off if it mixes them "
            "up.",
        ),
        True,
        is_advanced=True,
        takes_effect=AT_ONCE,
    ),
    # -- look --------------------------------------------------------------------------------------
    Setting(
        "buehne.aussehen",
        "aussehen",
        ("Aussehen", "Look"),
        (
            "Tafel, Karte und Merkzettel dunkel, hell oder wie von Hand gezeichnet.",
            "Board, card and notes: dark, light or as if drawn by hand.",
        ),
        "dunkel",
        (
            Choice("dunkel", ("Dunkel", "Dark"), ("Mach die Tafel dunkel", "Make the board dark")),
            Choice("hell", ("Hell", "Light"), ("Mach die Tafel hell", "Make the board light")),
            Choice(
                "klassisch",
                ("Klassische Tafel", "Classic board"),
                ("Nimm die klassische Tafel", "Use the classic board"),
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Aussehen",
    ),
    Setting(
        "buehne.schrift",
        "aussehen",
        ("Schriftgrösse", "Text size"),
        (
            "Wie gross die Schrift in Karte, Sprechblase, Zettel und App ist. «Grössere Schrift» "
            "geht auch.",
            "How large the text is on card, bubble, notes and app. «Bigger text» works, too.",
        ),
        1.0,
        (
            Choice(1.0, ("Normal", "Normal")),
            Choice(1.15, ("Gross", "Large")),
            Choice(1.3, ("Sehr gross", "Very large")),
        ),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "buehne.figur",
        "aussehen",
        ("Grösse der Figur", "Size of the figure"),
        (
            "Wie gross die Figur mit ihren Knöpfen ist. «Mach dich grösser» geht auch.",
            "How large the figure and its buttons are. «Make yourself bigger» works, too.",
        ),
        1.0,
        (
            Choice(0.8, ("Klein", "Small")),
            Choice(1.0, ("Normal", "Normal")),
            Choice(1.25, ("Gross", "Large")),
            Choice(1.5, ("Riesig", "Huge")),
        ),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "buehne.skin",
        "aussehen",
        ("Figur", "Figure"),
        (
            "Wie die Figur aussieht. Aurora wohnt unten in der Mitte und fliegt nur los, um etwas "
            "zu zeigen. Zieht man sie weg, kehrt sie zurück.",
            "What the figure looks like. Aurora lives at the bottom center above the taskbar and "
            "only takes off to show something. Drag it away, and it returns.",
        ),
        "morph",
        (Choice("morph", ("Morph", "Morph")), Choice("aurora", ("Aurora", "Aurora"))),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "aurora.bewegung",
        "aussehen",
        ("Bewegung von Aurora", "Aurora's movement"),
        (
            "Wie Aurora losfliegt und heimkehrt: im Bogen, als Tropfen oder als Strom.",
            "How Aurora takes off and returns home: in an arc, as a drop or as a stream.",
        ),
        "bogen",
        (
            Choice("bogen", ("Bogen", "Arc")),
            Choice("tropfen", ("Tropfen", "Drop")),
            Choice("strom", ("Strom", "Stream")),
        ),
        takes_effect=AT_ONCE,
    ),
    Setting(
        "aurora.look",
        "aussehen",
        ("Farbe von Aurora", "Aurora's colour"),
        (
            "Automatisch heisst: Perle, wenn es hell ist, Aurora, wenn es dunkel ist.",
            "Automatic means Pearl when it is light and Aurora when it is dark.",
        ),
        "auto",
        (
            Choice("auto", ("Automatisch", "Automatic")),
            Choice("perle", ("Perle", "Pearl")),
            Choice("aurora", ("Aurora", "Aurora")),
        ),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "aurora.plopp",
        "aussehen",
        ("Plopp beim Heimkommen", "Plop on coming home"),
        (
            "Kommt Aurora von einem Flug zurück, macht es ganz leise Plopp. Nie in einem Anruf, "
            "während einer Aufnahme oder wenn die Stimme aus ist.",
            "When Aurora returns from a flight, there is a very quiet plop. Never during a call "
            "or a recording, or while the voice is off.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.klein",
        "aussehen",
        ("Klein, wenn er nichts tut", "Small when idle"),
        (
            "An: Hat er nichts zu tun und nichts zu sagen, macht er sich klein und blass am Rand.",
            "On: when it has nothing to do and nothing to say, it gets small and pale at the edge.",
        ),
        False,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.stammplatz",
        "aussehen",
        ("Stammplatz unten in der Mitte", "Home at the bottom center"),
        (
            "An: Er wohnt über der Taskleiste und kehrt nach jedem Zeigen und Klicken dorthin "
            "zurück. Wo man ihn hinzieht, ist sein neuer Stammplatz.",
            "On: it lives above the taskbar and returns there after pointing and clicking. Drag "
            "it away, and that is its new home.",
        ),
        False,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.zeiger",
        "aussehen",
        ("Haut um den Mauszeiger", "Skin around the pointer"),
        (
            "Man sieht am Zeiger, wann er die Maus führt.",
            "The pointer shows when it is moving the mouse.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.rahmen",
        "aussehen",
        ("Rahmen um das Fenster", "Frame around the window"),
        (
            "Ein feiner Rahmen zeigt, in welchem Fenster er gerade arbeitet.",
            "A thin frame shows which window it is working in.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _number(
        "hand.klickpause_s",
        "aussehen",
        ("Ruhe vor dem Klick", "Pause before a click"),
        (
            "So viele Sekunden zeigt er erst auf die Stelle, bevor er klickt. 0: sofort.",
            "How many seconds it points at the spot before it clicks. 0: at once.",
        ),
        0.0,
        0,
        3,
        takes_effect=AT_ONCE,
        is_advanced=False,
    ),
    _switch(
        "buehne.videomodus",
        "aussehen",
        ("Videomodus", "Video mode"),
        (
            "An: Bildschirmaufnahmen zeigen auch die Figur und die Tafel.",
            "On: screen recordings also show the figure and the board.",
        ),
        False,
        _on_off(
            ("Videomodus an", "Video mode on"),
            ("Videomodus aus", "Video mode off"),
            on_name=(
                "Videomodus an (Figur in OBS sichtbar)",
                "Video mode on (figure visible in OBS)",
            ),
            off_name=("Videomodus aus", "Video mode off"),
        ),
        takes_effect=AT_ONCE,
        menu_title="Video",
    ),
    _switch(
        "buehne.video_stumm",
        "aussehen",
        ("Im Video stumm", "Silent in videos"),
        (
            "An: Im Videomodus schreibt er nur, in der Sprechblase. Aus: Er redet auch dann.",
            "On: in video mode it only writes, in the speech bubble. Off: it talks then, too.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.video_untertitel",
        "aussehen",
        ("Untertitel im Video", "Subtitles in videos"),
        (
            "Im Videomodus steht unten, was gesagt wurde.",
            "In video mode, what was said appears at the bottom.",
        ),
        True,
        is_advanced=True,
        takes_effect=AT_ONCE,
    ),
    # -- how much it may do on its own -------------------------------------------------------------
    Setting(
        "freigabe.karten",
        "darf",
        ("Karten", "Cards"),
        (
            "Wann er vorher fragt: immer, oder nur bei dem, was andere betrifft, Geld kostet oder "
            "sich nicht zurücknehmen lässt.",
            "When it asks first: always, or only for what affects others, costs money or can't be "
            "undone.",
        ),
        "immer",
        (
            Choice("immer", ("Immer", "Always"), ("Karten immer", "Cards every time")),
            Choice(
                "wichtig",
                ("Nur bei Wichtigem", "Only for important things"),
                ("Karten nur bei Wichtigem", "Cards only for important things"),
                True,
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Karten",
    ),
    _switch(
        "freigabe.erklaeren",
        "darf",
        ("Karten erklären", "Explain cards"),
        (
            "An: Eine Karte sagt in klaren Worten, was gleich passiert, auch bei Befehlen im "
            "Terminal. Aus: Die Karte fragt so kurz wie möglich.",
            "On: a card says in plain words what will happen, also for commands in the terminal. "
            "Off: it asks as briefly as possible.",
        ),
        True,
        _on_off(
            ("Karten mit Erklärung", "Cards with explanation"),
            ("Karten ohne Erklärung", "Cards without explanation"),
        ),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "dauer.immer",
        "darf",
        ("Persistent-Modus", "Persistent mode"),
        (
            "An: Er bleibt an jedem Auftrag dran, bis er erledigt ist, ohne Grenze für Zeit und "
            "Kosten.",
            "On: it keeps at every task until it is done, without a limit for time and cost.",
        ),
        False,
        _on_off(
            ("Persistent-Modus an", "Persistent mode on"),
            ("Persistent-Modus aus", "Persistent mode off"),
            True,
            on_name=(
                "An (bleibt dran, ohne Zeit- und Kostengrenze je Auftrag)",
                "On (keeps at it, no time or cost limit per task)",
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Persistent-Modus",
    ),
    _switch(
        "pfoertner.zahlwoerter",
        "darf",
        ("Bezahlseiten sperren", "Block payment pages"),
        (
            "Fenster mit Payment, Checkout oder Bezahlen im Titel fasst er nicht an. Banken und "
            "Kartenfelder bleiben immer gesperrt.",
            "It does not touch windows with Payment or Checkout in the title. Banks and card "
            "fields always stay blocked.",
        ),
        True,
        _on_off(
            ("Zahlwörter-Sperre an", "Enable payment words lock"),
            ("Zahlwörter-Sperre aus", "Allow payment words"),
            False,
            on_name=(
                "Sperre an (Payment, Checkout ... gesperrt)",
                "Block on (Payment, Checkout ... blocked)",
            ),
            off_name=(
                "Sperre aus (Banken und Kartenfelder bleiben gesperrt)",
                "Block off (banks and card fields stay blocked)",
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Zahlwörter",
    ),
    _switch(
        "freigabe.ja_ohne_taste",
        "darf",
        ("Ja sagen ohne Taste", "Say yes without the key"),
        (
            "An: Sein Name und «mach es trotzdem» genügen, solange am PC nichts redet. Nie beim "
            "Löschen und Installieren.",
            "On: its name and «do it anyway» are enough while nothing on the PC is talking. Never "
            "for deleting and installing.",
        ),
        False,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "freigabe.countdown_nur_mit_taste",
        "darf",
        ("Von selbst senden nur mit Taste", "Send by itself only with the key"),
        (
            "Aus: Auch nach einem Ruf mit seinem Namen zählt eine Karte herunter, statt zu warten.",
            "Off: a card also counts down after a call by name instead of waiting.",
        ),
        True,
        _on_off(allows_more_when=False),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "freigabe.einstellungen_nur_mit_taste",
        "darf",
        ("Umstellen nur mit Taste", "Change settings only with the key"),
        (
            "Aus: Umstellen und Fenster schliessen gehen auch mit seinem Namen statt mit der "
            "Sprechtaste.",
            "Off: changing settings and closing windows also works with its name instead of the "
            "key.",
        ),
        True,
        _on_off(allows_more_when=False),
        takes_effect=AT_ONCE,
    ),
    _number(
        "freigabe.countdown_s",
        "darf",
        ("Sekunden zum Abbrechen", "Seconds to cancel"),
        (
            "So lange zählt eine Karte herunter, bevor er handelt.",
            "How long a card counts down before it acts.",
        ),
        3,
        1,
        10,
        raises="tief",
        takes_effect=AT_ONCE,
    ),
    _number(
        "freigabe.bedenkzeit_s",
        "darf",
        ("Bedenkzeit nach dem Ja", "Time to think after a yes"),
        (
            "So lange lässt sich ein Ja noch zurücknehmen, wo man vielleicht nicht zusieht.",
            "How long a yes can be taken back where nobody may be watching.",
        ),
        5,
        0,
        30,
        raises="tief",
        takes_effect=AT_ONCE,
    ),
    _number(
        "freigabe.warten_s",
        "darf",
        ("So lange wartet eine Karte", "How long a card waits"),
        (
            "Danach verfällt sie, und nichts geschieht. In Sekunden.",
            "After that it expires and nothing happens. In seconds.",
        ),
        120,
        10,
        3600,
        takes_effect=AT_ONCE,
    ),
    _number(
        "dauer.minuten",
        "darf",
        ("Langer Auftrag: Minuten", "Long task: minutes"),
        (
            "So lange bleibt er höchstens an einem langen Auftrag.",
            "The longest it keeps at a long task.",
        ),
        60,
        1,
        480,
        raises="hoch",
    ),
    _number(
        "dauer.durchgaenge",
        "darf",
        ("Langer Auftrag: Anläufe", "Long task: attempts"),
        ("So oft setzt er höchstens neu an.", "The most times it starts over."),
        20,
        1,
        100,
        raises="hoch",
    ),
    _number(
        "gehirn.max_runden",
        "darf",
        ("Schritte je Auftrag", "Steps per task"),
        (
            "Nach so vielen Runden mit Claude hört er auf und fragt.",
            "After this many rounds with Claude it stops and asks.",
        ),
        40,
        5,
        200,
        raises="hoch",
        takes_effect=NEXT_TASK,
    ),
    # -- which AI it uses --------------------------------------------------------------------------
    Setting(
        "gehirn.modell",
        "denken",
        ("Modell", "Model"),
        (
            "Welches Claude denkt: Sonnet ist schnell, Opus ist klüger, Haiku ist am billigsten.",
            "Which Claude does the thinking: Sonnet is fast, Opus is smarter, Haiku is the "
            "cheapest.",
        ),
        "claude-sonnet-5-5",
        (
            Choice("claude-opus-5-6", ("Opus 5.6", "Opus 5.6"), ("Nimm Opus 5.6", "Use Opus 5.6")),
            Choice("claude-opus-5-5", ("Opus 5.5", "Opus 5.5"), ("Nimm Opus 5.5", "Use Opus 5.5")),
            Choice("claude-sonnet-5-5", ("Sonnet", "Sonnet"), ("Nimm Sonnet", "Use Sonnet")),
            Choice("claude-haiku-5-5", ("Haiku", "Haiku"), ("Nimm Haiku", "Use Haiku")),
            Choice(
                "claude-fable-5-2",
                ("Fable (experimentell)", "Fable (experimental)"),
                ("Nimm Fable", "Use Fable"),
            ),
        ),
        takes_effect=NEXT_TASK,
        menu_title="Modell",
        tool_name="modell",
    ),
    Setting(
        "gehirn.weg",
        "denken",
        ("Weg", "Path"),
        (
            "Worüber er denkt: mit Guthaben, mit einem Claude-Abo oder ganz auf diesem PC.",
            "How it reaches a model: with credits, with a Claude subscription or entirely on this "
            "PC.",
        ),
        "api",
        (
            Choice(
                "api",
                ("API (Guthaben)", "API (credits)"),
                ("Schalte auf API", "Switch to the API"),
                True,
            ),
            Choice(
                "abo",
                ("Abo (Claude Code)", "Subscription (Claude Code)"),
                ("Schalte auf Abo", "Switch to the subscription"),
            ),
            Choice(
                "lokal",
                ("Lokal (Ollama)", "Local (Ollama)"),
                ("Schalte auf lokal", "Switch to local"),
            ),
        ),
        takes_effect=NEXT_TASK,
        menu_title="Weg",
        tool_name="weg",
    ),
    Setting(
        "gehirn.konto",
        "denken",
        ("Konto", "Account"),
        (
            "Auf welches der beiden Claude-Konten es geht.",
            "Which of the two Claude accounts it uses.",
        ),
        "privat",
        (
            Choice(
                "privat",
                ("Privat", "Private"),
                ("Zurück aufs private Konto", "Use my private account"),
            ),
            Choice(SECOND_ACCOUNT, _ACCOUNT_NAME, _ACCOUNT_SENTENCE),
        ),
        takes_effect=NEXT_TASK,
        menu_title="Konto",
        tool_name="konto",
    ),
    Setting(
        "gehirn.gruendlichkeit",
        "denken",
        ("Gründlichkeit", "Thinking effort"),
        (
            "Wie lange er nachdenkt: Mehr ist genauer, aber langsamer.",
            "How long it thinks: more is more accurate, but slower.",
        ),
        "low",
        tuple(
            Choice(text, name, (f"Effort immer auf {text}", f"Effort always to {text}"))
            for text, name in (
                ("low", ("Schnell", "Fast")),
                ("medium", ("Mittel", "Medium")),
                ("high", ("Gründlich", "Thorough")),
                ("xhigh", ("Sehr gründlich", "Very thorough")),
                ("max", ("So gründlich wie möglich", "As thorough as possible")),
            )
        ),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "gehirn.schnell",
        "denken",
        ("Schnellmodus", "Fast mode"),
        (
            "Schnellere Antworten zum doppelten Preis, nur mit Opus und Guthaben.",
            "Faster answers at twice the price, only with Opus and credits.",
        ),
        False,
        _on_off(("Schnellmodus an", "Fast mode on"), ("Schnellmodus aus", "Fast mode off")),
        takes_effect=NEXT_TASK,
    ),
    Setting(
        "gehirn.lokal_modell",
        "denken",
        ("Modell auf diesem PC", "Model on this PC"),
        (
            "Welches Modell Ollama nimmt, wenn er ganz auf diesem PC denkt.",
            "Which model Ollama uses when it thinks entirely on this PC.",
        ),
        "qwen2.5vl:3b",
        kind="text",
        takes_effect=NEXT_TASK,
        is_advanced=True,
    ),
    _switch(
        "gehirn.vorausdenken",
        "denken",
        ("Schon beim Sprechen mitdenken", "Think along while you speak"),
        (
            "Claude sieht den Bildschirm schon, bevor der Satz fertig ist. Das ist schneller und "
            "braucht etwas mehr Kontingent.",
            "Claude sees the screen before the sentence is finished. That is faster and uses a "
            "little more quota.",
        ),
        True,
        takes_effect=AT_ONCE,
        is_advanced=True,
    ),
    _switch(
        "gehirn.vorwaermen",
        "denken",
        ("Claude bereithalten", "Keep Claude ready"),
        (
            "Startet Claude Code schon im Leerlauf und spart rund zwei Sekunden je Auftrag.",
            "Starts Claude Code while idle and saves about two seconds per task.",
        ),
        True,
        takes_effect=NEXT_TASK,
        is_advanced=True,
    ),
    _switch(
        "gehirn.vorab_bild",
        "denken",
        ("Bild schon beim Sprechen", "Screenshot while you speak"),
        (
            "Macht das erste Bild, während noch gesprochen wird.",
            "Takes the first screenshot while you are still talking.",
        ),
        True,
        takes_effect=AT_ONCE,
        is_advanced=True,
    ),
    _switch(
        "gehirn.mitzeichnen",
        "denken",
        ("Zeichnen beim Schreiben", "Draw while writing"),
        (
            "Zeichnungen erscheinen Stück für Stück statt erst am Schluss.",
            "Drawings appear piece by piece instead of only at the end.",
        ),
        True,
        takes_effect=AT_ONCE,
        is_advanced=True,
    ),
    _switch(
        "gehirn.bild_nach_aktion",
        "denken",
        ("Nach jeder Handlung hinsehen", "Look after every action"),
        (
            "Er schickt nach jeder Handlung gleich ein neues Bild mit.",
            "It sends a new screenshot right after every action.",
        ),
        True,
        is_advanced=True,
    ),
    _number(
        "gehirn.bild_tokens",
        "denken",
        ("Grösse der Bilder", "Size of the screenshots"),
        (
            "Grösser: Er liest Kleines besser, aber jeder Schritt dauert länger und kostet mehr.",
            "Larger: it reads small text better, but every step takes longer and costs more.",
        ),
        1600,
        400,
        4784,
    ),
    _number(
        "gehirn.einfuegen_ab",
        "denken",
        ("Text einfügen ab", "Paste text from"),
        (
            "Ab so vielen Zeichen fügt er Text ein, statt ihn zu tippen. 0: immer tippen.",
            "From this many characters on it pastes text instead of typing it. 0: always type.",
        ),
        20,
        0,
        10000,
    ),
    # -- screens -----------------------------------------------------------------------------------
    Setting(
        "augen.bildschirm",
        "schirm",
        ("Bildschirm", "Screen"),
        ("Auf welchem Bildschirm er arbeitet und zeichnet.", "Which screen it works and draws on."),
        "maus",
        (
            Choice(
                "maus",
                ("Wo die Maus ist", "Where the mouse is"),
                ("Folge der Maus", "Follow the mouse"),
            ),
            Choice(
                "links",
                ("Linker Bildschirm", "Left screen"),
                ("Arbeite auf dem linken Bildschirm", "Work on the left screen"),
            ),
            Choice(
                "rechts",
                ("Rechter Bildschirm", "Right screen"),
                ("Arbeite auf dem rechten Bildschirm", "Work on the right screen"),
            ),
            Choice(
                "oben",
                ("Oberer Bildschirm", "Top screen"),
                ("Arbeite auf dem oberen Bildschirm", "Work on the top screen"),
            ),
            Choice(
                "unten",
                ("Unterer Bildschirm", "Bottom screen"),
                ("Arbeite auf dem unteren Bildschirm", "Work on the bottom screen"),
            ),
            Choice(
                "mitte",
                ("Mittlerer Bildschirm", "Middle screen"),
                ("Arbeite auf dem mittleren Bildschirm", "Work on the middle screen"),
            ),
            Choice(
                "haupt",
                ("Hauptbildschirm", "Main screen"),
                ("Arbeite auf dem Hauptbildschirm", "Work on the main screen"),
            ),
        ),
        takes_effect=AT_ONCE,
        menu_title="Bildschirm",
    ),
    # -- costs -------------------------------------------------------------------------------------
    _number(
        "kosten.je_auftrag",
        "kosten",
        ("Grenze je Auftrag", "Limit per task"),
        (
            "Mehr Guthaben gibt er für einen Auftrag nie aus, in US-Dollar. Das Abo zählt nicht.",
            "It never spends more credits on one task, in US dollars. The subscription does not "
            "count.",
        ),
        1.0,
        0.05,
        100,
        raises="hoch",
        is_advanced=False,
        takes_effect=AT_ONCE,
    ),
    _number(
        "kosten.je_tag",
        "kosten",
        ("Grenze je Tag", "Limit per day"),
        (
            "Mehr Guthaben gibt er an einem Tag nie aus, in US-Dollar.",
            "It never spends more credits in a day, in US dollars.",
        ),
        5.0,
        0.05,
        1000,
        raises="hoch",
        is_advanced=False,
        takes_effect=AT_ONCE,
    ),
    _number(
        "kosten.je_monat",
        "kosten",
        ("Grenze je Monat", "Limit per month"),
        (
            "Mehr Guthaben gibt er in einem Monat nie aus, in US-Dollar.",
            "It never spends more credits in a month, in US dollars.",
        ),
        40.0,
        0.05,
        10000,
        raises="hoch",
        is_advanced=False,
        takes_effect=AT_ONCE,
    ),
    _number(
        "dauer.usd",
        "kosten",
        ("Grenze je langem Auftrag", "Limit per long task"),
        (
            "Mehr Guthaben gibt er für einen langen Auftrag nie aus, in US-Dollar.",
            "It never spends more credits on a long task, in US dollars.",
        ),
        5.0,
        0.05,
        100,
        raises="hoch",
    ),
    # -- helpers in the browser --------------------------------------------------------------------
    Setting(
        "schwarm.weg",
        "helfer",
        ("Helfer: Weg", "Helpers: path"),
        ("Worüber die Helfer im Browser denken.", "How the browser helpers reach a model."),
        "api",
        (
            Choice(
                "api", ("Guthaben", "Credits"), ("Schwarm über die API", "Swarm over the API"), True
            ),
            Choice(
                "abo", ("Abo", "Subscription"), ("Schwarm übers Abo", "Swarm over the subscription")
            ),
            Choice("gemini", ("Gemini", "Gemini"), ("Schwarm mit Gemini", "Swarm with Gemini")),
        ),
        takes_effect=NEXT_TASK,
    ),
    Setting(
        "schwarm.modell",
        "helfer",
        ("Helfer: Modell", "Helpers: model"),
        (
            "Womit die Helfer denken: Haiku ist billig und genügt meistens.",
            "What the helpers think with: Haiku is cheap and mostly enough.",
        ),
        "claude-haiku-5-5",
        (
            Choice(
                "claude-haiku-5-5", ("Haiku", "Haiku"), ("Schwarm mit Haiku", "Swarm with Haiku")
            ),
            Choice(
                "claude-sonnet-5-5",
                ("Sonnet", "Sonnet"),
                ("Schwarm mit Sonnet", "Swarm with Sonnet"),
            ),
            Choice(
                "claude-opus-5-5", ("Opus 5.5", "Opus 5.5"), ("Schwarm mit Opus", "Swarm with Opus")
            ),
        ),
        takes_effect=NEXT_TASK,
    ),
    Setting(
        "schwarm.gruendlichkeit",
        "helfer",
        ("Helfer: Gründlichkeit", "Helpers: effort"),
        ("Wie lange die Helfer nachdenken.", "How long the helpers think."),
        "low",
        (
            Choice("low", ("Schnell", "Fast")),
            Choice("medium", ("Mittel", "Medium")),
            Choice("high", ("Gründlich", "Thorough")),
        ),
        is_advanced=True,
    ),
    _number(
        "schwarm.max_helfer",
        "helfer",
        ("Wie viele Helfer", "How many helpers"),
        (
            "So viele Helfer arbeiten höchstens gleichzeitig, wenn der Arbeitsspeicher reicht.",
            "The most helpers that work at the same time, if there is enough memory.",
        ),
        4,
        1,
        8,
        is_advanced=False,
        takes_effect=NEXT_TASK,
    ),
    Setting(
        "schwarm.je_helfer",
        "helfer",
        ("Grenze je Helfer", "Limit per helper"),
        (
            "Mehr Guthaben gibt ein Helfer nie aus, in US-Dollar. «auto» passt es ans Modell an.",
            "A helper never spends more credits, in US dollars. «auto» fits it to the model.",
        ),
        "auto",
        kind="text",
        is_advanced=True,
        raises="hoch",
    ),
    _switch(
        "schwarm.fenster_behalten",
        "helfer",
        ("Helferfenster behalten", "Keep helper windows"),
        (
            "Aus: Jedes Fenster geht zu, sobald sein Ergebnis da ist. Ausgefüllte Formulare "
            "bleiben immer stehen.",
            "Off: each window closes as soon as its result is in. Filled-in forms always stay.",
        ),
        False,
        takes_effect=NEXT_TASK,
    ),
    _number(
        "schwarm.fenster_offen_min",
        "helfer",
        ("Helferfenster offen lassen", "Keep helper windows open"),
        (
            "So viele Minuten bleiben behaltene Fenster danach noch offen.",
            "How many minutes the windows you keep stay open afterwards.",
        ),
        30,
        0,
        600,
    ),
    _number(
        "schwarm.text_max",
        "helfer",
        ("Text je Seite", "Text per page"),
        (
            "So viele Zeichen einer Seite liest ein Helfer.",
            "How many characters of a page a helper reads.",
        ),
        5000,
        500,
        50000,
    ),
    Setting(
        "schwarm.gemini_modell",
        "helfer",
        ("Gemini-Modell", "Gemini model"),
        (
            "Welches Modell die Helfer mit Gemini nehmen.",
            "Which model the helpers use with Gemini.",
        ),
        "",
        kind="text",
        is_advanced=True,
    ),
    # -- experiments -------------------------------------------------------------------------------
    _switch(
        "mund.nicht_hineinreden",
        "versuche",
        ("Nicht hineinreden", "Don't talk over things"),
        (
            "Läuft ein Video, ein Anruf oder ein Spiel, steht an der Figur, was er sagen würde. "
            "Antworten auf Fragen spricht er, nur kurze im Vollbild nicht.",
            "While a video, a call or a game is playing, what it would say appears next to the "
            "figure. It still speaks answers to questions, except short ones in full screen.",
        ),
        True,
        _on_off(
            ("Red nicht in Videos hinein", "Don't talk over videos"),
            ("Red auch in Videos hinein", "Talk over videos too"),
        ),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "lernen.nachlesen",
        "versuche",
        ("Selbst nachlesen", "Look things up"),
        (
            "Weiss er nicht weiter, liest er kurz im Internet nach und macht dann weiter.",
            "When it gets stuck, it reads up on the web and then carries on.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "lernen.papier",
        "versuche",
        ("Papers erklären", "Explain papers"),
        (
            "Er liest ein ganzes Paper und erklärt es an der Tafel, mit den Abbildungen daraus.",
            "It reads a whole paper and explains it on the board, with the figures from it.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "lernen.umstellen",
        "versuche",
        ("Sich selbst umstellen", "Adjust itself"),
        (
            "Er stellt sich um, wie man es ihm sagt, nimmt es zurück und schreibt auf, was es "
            "noch nicht gibt.",
            "It changes itself the way you tell it to, takes it back, and writes down what does "
            "not exist yet.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "addons.an",
        "versuche",
        ("Add-ons", "Add-ons"),
        (
            "Zusätze für ihn, etwa Fokus oder das schwarze Loch. Welche, steht unter «Add-ons». "
            "Aus: Keiner wird geladen.",
            "Extras such as Focus or the black hole. Pick them under «Add-ons». Off: none of them "
            "is loaded.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "verbinden.an",
        "versuche",
        ("Claude-Chats verbinden", "Connect Claude chats"),
        (
            "Claude-Chats auf diesem PC dürfen durch ihn sprechen und um Bilder und Aufträge "
            "bitten, jedes Mal mit Karte.",
            "Claude chats on this PC may speak through it and ask for screenshots and tasks, with "
            "a card every time.",
        ),
        False,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "schwarm.an",
        "versuche",
        ("Browser-Helfer", "Browser helpers"),
        (
            "Mehrere Helfer lesen gleichzeitig Webseiten, jeder in einem eigenen Fenster. Das "
            "braucht viel mehr Guthaben oder Kontingent.",
            "Several helpers read web pages at the same time, each in a window of its own. That "
            "uses much more credit or quota.",
        ),
        True,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.anrufe",
        "versuche",
        ("Leute anrufen", "Call people"),
        (
            "«Ruf Alex auf Discord an»: Er findet die Person und ruft an, in Discord, WhatsApp, "
            "Teams oder Slack.",
            "«Call Alex on Discord»: it finds the person and calls, in Discord, WhatsApp, Teams "
            "or Slack.",
        ),
        True,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.ablaeufe",
        "versuche",
        ("Abläufe lernen", "Learn workflows"),
        (
            "Man macht ihm etwas einmal vor, danach genügt ein Satz.",
            "Show it something once, and from then on one sentence is enough.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.gespraech",
        "versuche",
        ("Gespräche üben", "Practice conversations"),
        (
            "Er spielt das Gegenüber in einem Vorstellungsgespräch oder einer Prüfung und sagt "
            "danach, was gut war.",
            "It plays the other side of a job interview or an exam and then says what went well.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.chat",
        "versuche",
        ("Mit einem Claude-Chat verbinden", "Connect to a Claude chat"),
        (
            "Er weiss, was in einem Chat von Claude Code besprochen wurde, und richtet dort etwas "
            "aus.",
            "It knows what was discussed in a Claude Code chat and passes messages on to it.",
        ),
        True,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.zuschauen",
        "versuche",
        ("Zuschauen", "Watching along"),
        (
            "Er meldet sich, wenn etwas fertig ist, und schaut auf Wunsch mit. Bilder bleiben im "
            "Arbeitsspeicher.",
            "It tells you when something is done and watches along if you ask. Pictures stay in "
            "memory.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.ohne_blinzeln",
        "versuche",
        ("Videomodus ohne Blinzeln", "Video mode without blinking"),
        (
            "Die Figur bleibt in Aufnahmen stehen, auch wenn er selbst ein Bild macht.",
            "The figure stays in recordings even while it takes its own screenshots.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.austausch",
        "versuche",
        ("Zusammen bauen", "Build together"),
        (
            "Er baut in kleinen Schritten vor den eigenen Augen. Wer hineinredet, ändert den "
            "letzten Schritt oder nimmt ihn zurück.",
            "It builds in small steps you can watch. Talk over it to change the last step or take "
            "it back.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.frueh",
        "versuche",
        ("Schon beim Reden anfangen", "Start while you talk"),
        (
            "«Öffne Spotify und dann ...»: Er öffnet es, während der Satz noch läuft. Nur "
            "Programme, Fenster und Seiten.",
            "«Open Spotify and then ...»: it opens it while the sentence is still going. Only "
            "apps, windows and pages.",
        ),
        True,
        _on_off(allows_more_when=True),
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.von_selbst",
        "versuche",
        ("Mehr von selbst", "Think one step ahead"),
        (
            "«Öffne das Video» heisst dann auch: abspielen und gross machen. Nur, was sich gleich "
            "zurücknehmen lässt.",
            "«Open the video» then also means: play it, full screen. Only what can be undone "
            "right away.",
        ),
        False,
        _on_off(allows_more_when=True),
        takes_effect=NEXT_TASK,
    ),
    _switch(
        "versuche.vorschlagen",
        "versuche",
        ("Von selbst vorschlagen", "Make suggestions"),
        (
            "Passt gerade etwas, das er kann, bietet er es nach dem Auftrag an, höchstens alle "
            "zwanzig Minuten. Ein Nein gilt für immer.",
            "If something it can do fits right now, it offers it after the task, at most every "
            "twenty minutes. A no is for good.",
        ),
        True,
        takes_effect=NEXT_TASK,
    ),
    _switch(
        "versuche.erklaeren",
        "versuche",
        ("Beim Bauen erklären", "Explain while building"),
        (
            "Zu jedem Schritt beim gemeinsamen Bauen ein kurzer Satz, was und warum. Der nächste "
            "wartet, bis er gesagt ist.",
            "When building together, one short sentence for each step: what and why. The next "
            "step waits until it is said.",
        ),
        False,
        takes_effect=NEXT_TASK,
    ),
    _switch(
        "versuche.datei_schreiben",
        "versuche",
        ("Dateien direkt schreiben", "Write files directly"),
        (
            "Eine Liste oder Notiz als Datei legt er in einem Schritt an und öffnet sie, statt "
            "sie in den Editor zu tippen.",
            "It creates a list or note as a file in one step and opens it, instead of typing it "
            "into Notepad.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.zeigen",
        "versuche",
        ("Zeigen, wo es steht", "Show where it says so"),
        (
            "Antwortet er aus einer Seite oder einem PDF, gleitet er zur Stelle, markiert sie und "
            "zeigt sie vergrössert daneben.",
            "When it answers from a page or a PDF, it glides to the passage, marks it and shows "
            "it enlarged beside it.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "buehne.tafel_ordnet",
        "versuche",
        ("Tafeln nutzen den Platz", "Boards use their space"),
        (
            "Schmal steht alles untereinander, breit nebeneinander, und auf einer grossen Tafel "
            "kommen Einzelheiten dazu.",
            "Narrow stacks what is on the board, wide puts it side by side, and a large board "
            "adds details.",
        ),
        True,
        takes_effect=AT_ONCE,
    ),
    _switch(
        "versuche.reflexe",
        "versuche",
        ("Reflexe", "Reflexes"),
        (
            "Was zu schnell ist oder immer gleich, übt er sichtbar, bis es ohne Nachdenken geht: "
            "ein Spiel, dieselben Klicks.",
            "What is too fast or always the same, it practices in plain sight until it works "
            "without thinking: a game, the same clicks.",
        ),
        True,
        _on_off(allows_more_when=True),
        takes_effect=NEXT_TASK,
    ),
    Setting(
        "ordner.wurzeln",
        "versuche",
        ("Wo Unterlagen liegen", "Where documents are"),
        (
            "In diesen Ordnern sucht er nach Unterlagen. Leer: Desktop, Dokumente, Downloads und "
            "OneDrive.",
            "The folders it searches for documents. Empty: Desktop, Documents, Downloads and "
            "OneDrive.",
        ),
        [],
        kind="liste",
        is_advanced=True,
    ),
)
# as in windows.TALK_KEYS
KEYS = (
    "rshift",
    "rctrl",
    "ralt",
    "insert",
    "scrolllock",
    "pause",
    *(f"f{i}" for i in range(1, 25)),
)
# What is in einstellungen.toml but not a setting for the user: key or whole table, with the reason
NOT_SETTINGS: dict[str, str] = {
    "seiten": "eigene Adressen für «öffne ...», keine Einstellung, sondern eine Liste zum Ergänzen",
    "ohr.name_vorher": "merkt er sich selbst, bis der neue Name einmal erkannt wurde",
    "ohr.name_klingt": "lernt er selbst beim Rufen",
    "versuche.schlank": "sagt nur, dass jemand mit einer Fassung anfing, bei der Experimente "
    "zuerst aus sind; ein Schalter für jedes steht daneben",
    "schwarm.gemini_preis_ein": "eine Preisliste, keine Wahl: Damit rechnet er nur",
    "schwarm.gemini_preis_aus": "eine Preisliste, keine Wahl: Damit rechnet er nur",
}
SETTINGS_BY_ID: dict[str, Setting] = {setting.id: setting for setting in SETTINGS}

# What Claude triggers on request although it is not a setting: fixed sentence (German, English)
ACTIONS: dict[str, str] = {
    "Mach dich grösser": "Make yourself bigger",
    "Mach dich kleiner": "Make yourself smaller",
    "Mach dich klein": "Make yourself small",
    "Geh ganz weg": "Go away completely",
    "Nicht so klein": "Not that small",
    "Grössere Schrift": "Bigger text",
    "Kleinere Schrift": "Smaller text",
    "Hör nur auf die Taste": "Only listen to the key",
    "Zeig mir deine Einstellungen": "Show me your settings",
    "Zeig mir dein Protokoll": "Show me your log",
    "Prüf dich": "Check yourself",
    "Zeig dich": "Show yourself",
    "Richte dich neu ein": "Set yourself up again",
    "Zeig mir dein Fenster": "Show me your window",
    "Zeig mir deine letzten Aufträge": "Show me your last tasks",
    "Zeig mir deinen Bericht": "Show me your report",
    "Öffne deinen Protokollordner": "Open your log folder",
    "Kopiere dein Protokoll": "Copy your log",
    "Kopiere deine Fehler": "Copy your errors",
    "Starte immer mit Windows": "Start with Windows",
    "Starte nicht mehr mit Windows": "Start no longer with Windows",
    "Debug-Modus an": "Debug mode on",
    "Debug-Modus aus": "Debug mode off",
    "Starte dich neu": "Restart yourself",
    "Richte deinen API-Schlüssel ein": "Set up your API key",
    "Richte dein Claude-Abo ein": "Set up your Claude subscription",
    "Richte dein Ollama ein": "Set up your Ollama",
    "Geh weg": "Go away",
    "Geh auf den anderen Bildschirm": "Go to the other screen",
    "Komm zurück": "Come back",
    # without "immer" the level only applies to the current work
    **{
        f"Effort auf {text}": f"Effort to {text}"
        for text in ("low", "medium", "high", "xhigh", "max")
    },
}


def undocumented(raw: dict) -> list[str]:
    """What is in an einstellungen.toml but neither described nor excluded here."""
    return [
        f"{table}.{key}"
        for table, section in raw.items()
        if isinstance(section, dict) and table not in NOT_SETTINGS
        for key in section
        if f"{table}.{key}" not in SETTINGS_BY_ID and f"{table}.{key}" not in NOT_SETTINGS
    ]


# -- for the menu of the app and for Claude -------------------------------------------------------
# in this order
_MENU_ORDER = (
    "Modell",
    "Weg",
    "Konto",
    "Zuhören",
    "Video",
    "Aussehen",
    "Bildschirm",
    "Karten",
    "Zahlwörter",
    "Persistent-Modus",
)


def submenus() -> tuple[tuple[str, dict[str, str]], ...]:
    """The submenus of the app: title, then per entry its fixed sentence (both German, app.menu_text
    translates).
    """
    by_title = {
        setting.menu_title: {choice.name[0]: choice.sentence[0] for choice in setting.choices}
        for setting in SETTINGS
        if setting.menu_title
    }
    return tuple((title, by_title[title]) for title in _MENU_ORDER)


def fixed_sentences() -> dict[str, str]:
    """What Claude can change on request, as a fixed sentence (German, English).

    Model, way and account have values of their own in the tool.
    """
    return {
        choice.sentence[0]: choice.sentence[1]
        for setting in SETTINGS
        if not setting.tool_name
        for choice in setting.choices
        if choice.sentence[0]
    } | ACTIONS


def open_sentences() -> dict[str, str]:
    """The same where a value has to be added: "Nenn dich" and a name."""
    return {setting.how[0]: setting.how[1] for setting in SETTINGS if setting.how[0]}


def to_english(sentence: str) -> str:
    """The fixed sentence as an English user reads it."""
    known = fixed_sentences()
    if sentence in known:
        return known[sentence]
    beginning = next(
        (german for german in open_sentences() if sentence.startswith(german + " ")), ""
    )
    return open_sentences()[beginning] + sentence[len(beginning) :] if beginning else sentence


# -- settings without a fixed sentence: Claude changes them by name and value (was = einzeln) -----
def without_sentence(include_advanced: bool = False) -> list[Setting]:
    """include_advanced: also what is only for people who want to know the details."""
    return [
        setting
        for setting in SETTINGS
        if setting.kind != "liste"
        and not setting.how[0]
        and not all(choice.sentence[0] for choice in setting.choices or (Choice("", ("", "")),))
        and (include_advanced or not setting.is_advanced)
    ]


def find(name: str) -> Setting | None:
    """By its name in the window (German or English) or by its id."""
    wanted = " ".join(str(name).split()).casefold()
    return next(
        (
            setting
            for setting in SETTINGS
            if setting.kind != "liste"
            and wanted in (setting.id, setting.name[0].casefold(), setting.name[1].casefold())
        ),
        None,
    )


def parse_value(setting: Setting, text: str) -> Any:
    """ "aus", "Gross", "1,2" or "F8" as a value of this setting. InvalidValueError if it is
    none."""
    cleaned = " ".join(str(text).split())
    lowered = cleaned.casefold()
    if setting.kind == "schalter":
        return validated(
            setting,
            True
            if lowered in ("an", "ein", "on", "ja", "yes", "true")
            else False
            if lowered in ("aus", "off", "nein", "no", "false")
            else cleaned,
        )
    if setting.kind == "wahl":
        return validated(
            setting,
            next(
                (
                    choice.value
                    for choice in setting.choices
                    if lowered
                    in (
                        str(choice.value).casefold(),
                        choice.name[0].casefold(),
                        choice.name[1].casefold(),
                    )
                ),
                cleaned,
            ),
        )
    return validated(setting, lowered.replace(" ", "") if setting.kind == "taste" else cleaned)


def would_allow_more(setting: Setting, new: Any, values: dict) -> bool:
    """Would this value allow Morph more than now, or cost more?

    Then it asks first. The same for the stop key.
    """
    current = current_value(setting, values)
    if setting.raises:
        try:
            return (
                (float(new) > float(current))
                if setting.raises == "hoch"
                else float(new) < float(current)
            )
        except ValueError:  # "auto"
            return True
    return new != current and (
        setting.id == "tasten.stopp"
        or any(choice.allows_more and choice.value == new for choice in setting.choices)
    )


def value_name(setting: Setting, value: Any) -> str:
    from .texts import current_language

    return (
        next(
            (
                choice.name[current_language() == "en"]
                for choice in setting.choices
                if choice.value == value
            ),
            str(value),
        ).lower()
        if setting.choices
        else str(value).upper()
        if setting.kind == "taste"
        else str(value)
    )


# -- for the settings page ------------------------------------------------------------------------
def current_value(setting: Setting, values: dict) -> Any:
    """The current value: from the settings, otherwise the default; for new users some things are
    off at first (configuration.OFF_AT_FIRST). Where configuration has a rule of its own (typos,
    missing values), it applies here too.
    """
    rule = {
        "buehne.figur": lambda all_values: configuration.size_of(all_values, "figur"),
        "buehne.schrift": lambda all_values: configuration.size_of(all_values, "schrift"),
        "buehne.aussehen": configuration.appearance,
        "buehne.skin": lambda all_values: configuration.skin(all_values)["wer"],
        "aurora.bewegung": lambda all_values: configuration.skin(all_values)["bewegung"],
        "aurora.look": lambda all_values: configuration.skin(all_values)["look"],
        "augen.bildschirm": configuration.work_screen,
        "ohr.sprache": configuration.language,
        "pfoertner.zahlwoerter": configuration.blocks_number_words,
        "dauer.immer": configuration.is_persistent,
        "verbinden.an": configuration.connection_on,
        "addons.an": configuration.addons_on,
        "versuche.reflexe": configuration.reflexes_on,
        "freigabe.karten": configuration.card_mode,
        "freigabe.erklaeren": configuration.explains_cards,
        "freigabe.ja_ohne_taste": configuration.yes_without_key,
        "freigabe.countdown_nur_mit_taste": configuration.countdown_needs_key,
        "freigabe.einstellungen_nur_mit_taste": configuration.settings_need_key,
        "nutzer.anrede": lambda all_values: "du" if naming.says_du(all_values) else "sie",
        "buehne.video_stumm": configuration.is_muted_in_video,
        "mund.redet": configuration.talkativeness,
        "mund.nicht_hineinreden": configuration.stays_out_of_videos,
    }.get(setting.id)
    if rule is not None:
        return rule(values)
    section = values.get(setting.table)
    value = section.get(setting.key) if isinstance(section, dict) else None
    if setting.id == "ohr.modus":
        return value if value in ALWAYS_LISTENING else setting.default
    if setting.id == "ohr.weckwoerter":
        words: Any = getattr(value, "default", None) or value or setting.default
        return list(words)
    return factory_default(setting, values) if value is None else value


def factory_default(setting: Setting, values: dict) -> Any:
    """What applies if einstellungen.toml says nothing about it."""
    return (
        configuration.is_switched_on(values, setting.id)
        if setting.id in configuration.OFF_AT_FIRST
        else setting.default
    )


def listening_mode(values: dict) -> str:
    """What it listens to, as one choice: "name" (its name and the key), "frei", "taste" or "immer".

    In the file these are two lines, modus and immer_zuhoeren.
    """
    section = values.get("ohr")
    ear: dict = section if isinstance(section, dict) else {}
    return (
        ear["modus"]
        if ear.get("modus") in ALWAYS_LISTENING
        else "taste"
        if ear.get("immer_zuhoeren") is False
        else "name"
    )


def current_values(values: dict) -> dict[str, object]:
    """The current values by id, for the page of the app.

    Names and looks there are up to the page (web/app/texte.js).
    """
    return {setting.id: current_value(setting, values) for setting in SETTINGS} | {
        LISTENING: listening_mode(values)
    }


def is_screen_here(value: str, screens: list[str] | None) -> bool:
    """Does this screen (value of augen.bildschirm) exist here?

    screens: window_layouts.screen_names, None means unknown: then everything stays available.
    """
    return screens is None or value in ("maus", "haupt", *screens)


class InvalidValueError(ValueError):
    """It is not possible.

    The text is the reason in plain words for the user interface. can_insist: entering the same
    value once more accepts it.
    """

    def __init__(self, reason: str, can_insist: bool = False) -> None:
        super().__init__(reason)
        self.can_insist = can_insist


def validated(setting: Setting, value: Any) -> Any:
    """The value in the form in which it belongs in the file; InvalidValueError if it has no
    business there.
    """
    from .texts import T

    if (
        setting.kind == "liste"
        or setting.kind == "schalter"
        and not isinstance(value, bool)
        or setting.kind == "taste"
        and value not in KEYS
    ):
        raise InvalidValueError(T("kon.app.nein.wert"))
    # also "links oben" with four screens in a square, and a number where no name fits
    if setting.id == "augen.bildschirm" and (
        str(value).isdigit() or value in configuration.SCREEN_CHOICES
    ):
        return str(value)
    if setting.kind == "wahl":
        if (
            match := next(
                (
                    choice.value
                    for choice in setting.choices
                    if choice.value == value and not isinstance(value, bool)
                ),
                None,
            )
        ) is None:
            raise InvalidValueError(T("kon.app.nein.wert"))
        return match
    if setting.kind in ("schalter", "taste"):
        return value
    if setting.kind == "zahl":
        low, high = setting.limits
        try:
            number = float(str(value).replace(",", "."))
        except ValueError:
            number = float("nan")
        if isinstance(value, bool) or not low <= number <= high:  # also NaN
            raise InvalidValueError(T("kon.app.nein.zahl", von=low, bis=high))
        return (
            str(number)
            if isinstance(setting.default, str)
            else int(number)
            if isinstance(setting.default, int)
            else number
        )
    text = " ".join(str(value or "").split())
    if len(text) > 200 or any(number in text for number in '"\\'):
        raise InvalidValueError(T("kon.app.nein.text"))
    return text


def _check_name(values: dict, wake_words: Any, new: str, anyway: bool) -> None:
    from .texts import T

    verdict = naming.check(new, naming.user_name(values), wake_words)
    if new and verdict.reason and not (anyway and verdict.works):
        raise InvalidValueError(
            naming.objection(verdict) + (" " + T("kon.app.nein.nochmals") if verdict.works else ""),
            verdict.works,
        )


def _setting(id_: str) -> Setting:
    if (setting := SETTINGS_BY_ID.get(id_)) is None:
        from .texts import T

        raise InvalidValueError(T("kon.app.nein.wert"))
    return setting


def _write_to_file(setting: Setting, new: Any) -> None:
    from .texts import T

    if not configuration.save_value(
        configuration.ROOT / "einstellungen.toml", setting.table, setting.key, new
    ):
        raise InvalidValueError(T("kon.app.nein.datei"))


def change_file_only(values: dict, id_: str, value: Any, anyway: bool = False) -> None:
    """Morph is not running: the change is only written to the file and takes effect at the next
    start. values: what is in it now.
    """
    if id_ == LISTENING and value in LISTENING_MODES:
        _write_to_file(
            SETTINGS_BY_ID["ohr.modus"],
            value if value in ALWAYS_LISTENING else SETTINGS_BY_ID["ohr.modus"].default,
        )
        if value not in ALWAYS_LISTENING:
            _write_to_file(SETTINGS_BY_ID["ohr.immer_zuhoeren"], value == "name")
        return
    setting = _setting(id_)
    new = validated(setting, value)
    if setting.id == "ohr.name":
        _check_name(values, naming.wake_words(values), new, anyway)
    for name, line_value in (
        configuration.talkativeness_lines(new).items()
        if setting.id == "mund.redet"
        else ((setting.key, new),)
    ):
        _write_to_file(SETTINGS_BY_ID[f"{setting.table}.{name}"], line_value)


def change(morph: Any, id_: str, value: Any, anyway: bool = False) -> str:
    """Changes a setting because the user did so in the user interface, without Morph saying
    anything about it. If there is a fixed sentence for it, it goes the same way as when spoken
    (at once, with everything that depends on it); otherwise it is written to the file. Returns
    when it takes effect: "sofort", "auftrag" or "neustart". Raises InvalidValueError with a
    sentence to show if it is not possible. Also for a problematic name ("Max ist kurz ..."):
    with anyway it is accepted.
    """
    from ..language.understanding import understand
    from .texts import T

    if id_ == LISTENING:
        if value not in LISTENING_MODES:
            raise InvalidValueError(T("kon.app.nein.wert"))
        morph.figure.sleep(False)  # whoever chooses here wants it to listen again
        if value in ALWAYS_LISTENING or morph.always_listens() or morph.listens_freely():
            change(
                morph,
                "ohr.modus",
                value if value in ALWAYS_LISTENING else SETTINGS_BY_ID["ohr.modus"].default,
            )
        # last: whether it now listens without the key depends on it
        return (
            AT_ONCE
            if value in ALWAYS_LISTENING
            else change(morph, "ohr.immer_zuhoeren", value == "name")
        )
    setting = _setting(id_)
    new = validated(setting, value)
    sentence = next(
        (
            choice.sentence[0]
            for choice in setting.choices
            if choice.value == new and choice.sentence[0]
        ),
        "",
    ) or (f"{setting.how[0]} {new}" if setting.how[0] and new else "")
    if setting.id == "ohr.name":
        _check_name(morph.config.values, morph.config["ohr"]["weckwoerter"], new, anyway)
        # empty: back to the default
        naming.rename(morph, new or morph.config["ohr"]["weckwoerter"].default[0])
        return setting.takes_effect
    if setting.id == "dauer.immer" or sentence:
        with morph.quietly() as said:
            if setting.id == "dauer.immer":
                morph.reply(morph.persistent_mode(new))  # the click counts like the key
            elif (command := understand(sentence)).kind in ("frei", "leer"):
                raise InvalidValueError(T("kon.app.nein.text"))
            else:
                morph.run_fixed(command)
        # something is missing for it: Claude Code, a key ... It would have said what
        if setting.choices and current_value(setting, morph.config.values) != new:
            raise InvalidValueError(" ".join(said) or T("kon.app.nein.wert"))
        if setting.id == "gehirn.weg":
            # if it started without a connection (introduction.py), it has one now
            morph.missing_connection = None
        return setting.takes_effect
    if setting.id == "tasten.sprechen":
        from ..app import introduction

        if new == morph.config["tasten"]["stopp"]:
            raise InvalidValueError(T("kon.app.nein.taste"))
        introduction.change_talk_key(morph, new)
        return setting.takes_effect
    if setting.id == "ohr.mikrofon" and getattr(morph, "ear", None) is not None:
        sentence, current = (
            morph.microphone_command("nimm" if new else "standard", new),
            str(morph.config["ohr"]["mikrofon"]).lower(),
        )
        if bool(current) != bool(new) or current not in new.lower() and new.lower() not in current:
            raise InvalidValueError(sentence)
        return setting.takes_effect
    _write_to_file(setting, new)  # first: otherwise the list would show a value that does not apply
    morph.config.values.setdefault(setting.table, {})[setting.key] = new
    morph.log.write(
        "einstellung", art=id_, wert=str(new)[:40] if setting.kind != "text" else "geändert"
    )
    _apply(morph, setting, new)
    return setting.takes_effect


def _apply(morph: Any, setting: Setting, new: Any) -> None:
    """Whatever depends on a value that is not read again on every use."""
    from . import experiments

    # first: which tools exist, and what Claude knows about what is off
    if setting.id in experiments.BY_ID:
        morph.not_yet_on.update(setting.id)
    if setting.table == "nutzer":
        naming.apply(morph.config.values)
    elif setting.table == "mund" and hasattr(morph.voice, "voice_changed"):
        morph.voice.voice_changed()
    elif setting.id == "ohr.immer_zuhoeren" and getattr(morph, "ear", None) is not None:
        (morph.ear.listening.set if morph._ear_should_listen() else morph.ear.listening.clear)()
    elif setting.id == "ohr.zweisprachig":
        morph.set_bilingual()
    elif setting.table == "lernen":  # experiments: while off the tool does not exist at all
        morph.set_up_learning()
    elif setting.id == "hand.klickpause_s":
        morph.tools.options.click_pause_s = new
    elif setting.id == "buehne.rahmen":
        morph.tools.set_frame(new)
    elif setting.id == "buehne.zeiger":
        morph.stage.send({"art": "zeiger", "an": new})
    elif setting.id == "buehne.tafel_ordnet":
        morph.set_up_board_layout()
    elif setting.id in ("buehne.figur", "buehne.schrift", "buehne.klein", "buehne.stammplatz"):
        morph.show_size()
    elif setting.id in ("buehne.skin", "aurora.bewegung", "aurora.look"):
        morph.show_skin()
        # Aurora has a home at the bottom; afterwards Morph lives where it lived before
        morph.show_size()
    elif setting.id == "augen.bildschirm" and not morph.is_busy():
        morph.report_screen()
    elif setting.id == "buehne.video_stumm":
        morph.voice.muted = (
            new and current_value(SETTINGS_BY_ID["buehne.videomodus"], morph.config.values) is True
        )
    elif setting.id == "freigabe.countdown_s":
        morph.approval_card.countdown_s = new
    elif setting.id == "freigabe.bedenkzeit_s":
        morph.approval_card.second_thoughts_s = new
    elif setting.id == "freigabe.warten_s":
        morph.approval_card.wait_s = new
    elif setting.id == "freigabe.ja_ohne_taste":
        morph.set_up_voice_approval()
    elif setting.id in ("kosten.je_auftrag", "kosten.je_tag", "kosten.je_monat"):
        morph.cost_book.limits = tuple(
            morph.config["kosten"][key] for key in ("je_auftrag", "je_tag", "je_monat")
        )
    elif setting.id == "verbinden.an":
        morph.chat.apply_setting()
    elif setting.id in ("versuche.zuschauen", "versuche.ohne_blinzeln"):
        morph.set_up_watching()
    elif setting.id == "versuche.datei_schreiben":
        morph.set_up_writing()
    elif setting.id == "versuche.zeigen":
        morph.set_up_pointing()
    elif setting.id == "versuche.austausch":
        morph.set_up_building_together()
    elif setting.id == "versuche.von_selbst":
        morph.set_up_one_step_further()
    elif setting.id == "versuche.vorschlagen":
        morph.set_up_suggestions()
    elif setting.id == "addons.an":
        morph.set_up_addons()
    elif setting.id == "versuche.reflexe":
        morph.set_up_reflexes()
