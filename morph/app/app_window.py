"""The window of the app: one page (web/app/app.html) for start page, recent tasks, settings, log
and first start. This module translates between the messages of the page (web/app/app.js:
window.nachricht in, console line "APP:{...}" out) and our own link (app_link.py). There is no
other place for that.

- parse_message: what the page may send is listed in ALLOWED and ACTIONS, with type and length of
  every field. Anything else is rejected and logged.
- Mediator: what the page should currently know (settings, status, recent tasks, log), so that it
  may reload at any time, and exactly one answer to every "setze". Without Qt.
- build_window: the window itself. Qt WebEngine is only loaded here, so only when it is needed or
  when Morph is ready. The page loads nothing from the network and opens no address.

If the main program is not running, the page shows what einstellungen.toml says, and changes are
written there: they apply as soon as it starts.
"""

from __future__ import annotations

import collections
import contextlib
import json
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from ..common import settings_catalog
from ..common.configuration import PACKAGE, SECOND_ACCOUNT
from ..common.texts import T
from . import window_colour
from .window_colour import frame_of_this_pc

PAGE_FILE = PACKAGE / "web" / "app" / "app.html"
MESSAGE_PREFIX = "APP:"  # the console line of a message starts with this (web/app/teile.js)
# number of lines kept; how long new lines are collected before they go to the page
MAX_LINES, BATCH_MS = 5000, 120
# how long the page may take to report; how many minutes it stays loaded while the window is closed
LOAD_TIMEOUT_S, IDLE_MIN = 25.0, 10
PAGES = ("start", "zuletzt", "einstellungen", "protokoll", "einrichten", "erstprobe", "reflexe")
# part of the page's URL (web/app/anfang.js, app.js), so that its first frame is right
URL_SETTINGS = {
    "ton": "buehne.aussehen",
    "schrift": "buehne.schrift",
    "sprache": "sprache",
    "anrede": "anrede",
    "name": "name",
}
# otherwise DEFAULT_SIZE, times the font scale
WINDOW_SIZES = {
    "einstellungen": (940, 700),
    "protokoll": (940, 700),
    "reflexe": (940, 700),
    "einrichten": (880, 580),
    "erstprobe": (880, 580),
    "mindestens": (380, 400),
}
DEFAULT_SIZE = (520, 580)

# What the page calls differently. The voice depends on the language (to_core).
PAGE_TO_SETTING = {
    "name": "ohr.name",
    "nutzer": "nutzer.name",
    "anrede": "nutzer.anrede",
    "sprache": "ohr.sprache",
}
SAME_ID = (
    "mund.redet",
    "mund.nicht_hineinreden",
    "mund.tempo",
    settings_catalog.LISTENING,
    "ohr.frei_handeln",
    "ohr.mikrofon",
    "ohr.woerter",
    "ohr.zweisprachig",
    "tasten.sprechen",
    "buehne.aussehen",
    "buehne.schrift",
    "buehne.figur",
    "buehne.skin",
    "aurora.bewegung",
    "aurora.look",
    "aurora.plopp",
    "buehne.klein",
    "buehne.stammplatz",
    "buehne.zeiger",
    "buehne.videomodus",
    "buehne.video_stumm",
    "buehne.video_untertitel",
    "freigabe.karten",
    "freigabe.erklaeren",
    "freigabe.countdown_s",
    "freigabe.countdown_nur_mit_taste",
    "freigabe.ja_ohne_taste",
    "freigabe.einstellungen_nur_mit_taste",
    "pfoertner.zahlwoerter",
    "gehirn.weg",
    "gehirn.modell",
    "gehirn.gruendlichkeit",
    "gehirn.vorausdenken",
    "gehirn.konto",
    "kosten.je_auftrag",
    "kosten.je_tag",
    "kosten.je_monat",
    "augen.bildschirm",
    "dauer.immer",
    "schwarm.max_helfer",
    "verbinden.an",
    "versuche.zuschauen",
    "versuche.ohne_blinzeln",
    "versuche.austausch",
    "versuche.frueh",
    "versuche.zeigen",
    "versuche.datei_schreiben",
    "mund.lautstaerke",
    "buehne.rahmen",
    "hand.klickpause_s",
    "lernen.nachlesen",
    "lernen.papier",
    "lernen.umstellen",
    "buehne.tafel_ordnet",
    "addons.an",
    "versuche.reflexe",
    "versuche.von_selbst",
    "versuche.erklaeren",
    "versuche.vorschlagen",
    "schwarm.an",
    "versuche.anrufe",
    "versuche.ablaeufe",
    "versuche.gespraech",
    "versuche.chat",
)
# AUTOSTART is not a setting but a Windows shortcut
VOICE, AUTOSTART = "mund.stimme", "app.autostart"
# nothing else can be changed in this window
SHOWN_SETTINGS = (*PAGE_TO_SETTING, *SAME_ID, VOICE, AUTOSTART)

_MAX_TASK_CHARS, _MAX_TEXT_CHARS = 4000, 200  # maximum length of a task, and of any other text
ALLOWED: dict[str, dict[str, Any]] = {
    "bereit": {},
    "seite": {"seite": PAGES, "rubrik": str},
    "setze": {"id": SHOWN_SETTINGS, "wert": (str, bool, int, float)},
    "schritt": {"von": str, "nach": str},
    "fenster": {"was": ("ziehen", "klein", "gross", "zu")},
}
ACTIONS: dict[str, dict[str, Any]] = {
    "auftrag": {"text": str},
    "anhalten": {},
    "mikrofon": {"auf": (*settings_catalog.LISTENING_MODES, "aus")},
    "nochmal": {"nr": int},
    "einschalten": {},
    "neustart": {},
    "anhoeren": {"stimme": str},
    "stimme_laden": {"stimme": str},
    "pegel": {"an": bool},
    "taste_waehlen": {"an": bool},
    "rufprobe": {"an": bool},
    "stopp_uebung": {"an": bool},
    "verbinden": {"weg": ("abo", "api", "lokal")},
    "pruefen": {},
    "bericht": {},
    "protokoll_ordner": {},
    "datei": {},
    "kopieren": {"nur": ("alles", "fehler")},
    "wunsch_weg": {"text": str},
    "einrichten": {"tat": str, "wert": str, "feld": str, "gang": int},
    "erstprobe": {"tat": str, "wert": str},
    "addon": {
        "id": str,
        "tat": ("an", "aus", "ansehen", "stopp", "regler"),
        "regler": str,
        "wert": int,
    },
    # addon: a click under "Add-ons" (addons.Addons.aus_app); einrichten: any click in the
    # conversation of the first start (introduction.from_app); erstprobe: in the three steps before
    # that (first_try.FirstTry.klick)
    "reflex": {
        "tat": ("ausprobieren", "vergessen", "zurueck", "umbenennen", "ueben", "reparieren"),
        "id": str,
        "neu": str,
    },
}
# handled by the app itself, even when Morph is not running
HANDLED_BY_APP = frozenset(
    {"einschalten", "neustart", "verbinden", "bericht", "protokoll_ordner", "datei", "kopieren"}
)
# ignored while Morph is working if a program injected the input: it may be Morph clicking
NOT_WHILE_BUSY = frozenset({"setze", "tu", "schritt"})


def _fits(value: Any, form: Any) -> bool:
    if isinstance(form, tuple) and isinstance(form[0], type):
        return any(_fits(value, choice) for choice in form)
    if isinstance(form, tuple):
        return isinstance(value, str) and value in form
    if form is str:
        return isinstance(value, str) and len(value) <= _MAX_TEXT_CHARS
    return (
        isinstance(value, form)
        and (form is bool or not isinstance(value, bool))
        and (form is not float or abs(value) < 1e9)
        and (form is not int or abs(value) < 1e9)
    )


def parse_message(line: Any) -> tuple[dict | None, str]:
    """(message, "") from a console line of the page, (None, what it was) if the page may not send
    it, and (None, "") if it is not a message.
    """
    if not isinstance(line, str) or not line.startswith(MESSAGE_PREFIX):
        return None, ""
    try:
        raw = json.loads(line[len(MESSAGE_PREFIX) :])
    except ValueError:
        return None, "?"
    if not isinstance(raw, dict) or not isinstance(kind := raw.get("art"), str):
        return None, "?"
    fields: dict[str, Any] | None = ALLOWED.get(kind)
    name = kind
    if kind == "tu":
        what = raw.get("was")
        fields = ACTIONS.get(what) if isinstance(what, str) else None
        name = f"tu {what}"
    if fields is None:
        return None, "".join(char for char in name if char.isprintable())[:40]
    message: dict = {"art": kind} | ({"was": raw["was"]} if kind == "tu" else {})
    for field, form in fields.items():
        value = raw.get(field, "" if field in ("rubrik", "nach", "von", "neu") else None)
        if field == "text" and isinstance(value, str):
            value = value[:_MAX_TASK_CHARS]
        elif not _fits(value, form):
            return None, f"{name} ({field})"[:60]
        message[field] = value
    return message, ""


def to_core(page_id: str, value: Any, language: str) -> tuple[str, object]:
    """From the page to us: (id in settings_catalog.py, value)."""
    if page_id == VOICE:
        return f"mund.stimme_{language}", value
    if page_id == "gehirn.konto" and value == "second":
        return page_id, SECOND_ACCOUNT
    return PAGE_TO_SETTING.get(page_id, page_id), value


# from us to the page: "stimme" is the voice actually used in the current language
_SETTING_TO_PAGE = {value: key for key, value in PAGE_TO_SETTING.items()} | {
    "stimme": VOICE,
    **{i: i for i in SAME_ID},
}


def to_page(values: dict, call_name: str = "") -> dict:
    """From us to the page: only what it shows, in its own notation.

    call_name: its name as long as it has none of its own.
    """
    shown = {}
    for setting_id, value in values.items():
        if (page_id := _SETTING_TO_PAGE.get(setting_id)) is None:
            continue
        if page_id == "name":
            value = value or call_name
        elif page_id == "mund.tempo":
            try:
                value = float(str(value).replace(",", "."))
            except ValueError:
                value = 1.0
        elif page_id == "gehirn.konto":
            value = "second" if value == SECOND_ACCOUNT else "privat"
        shown[page_id] = value
    return shown


def account_choices(entries: Iterable) -> list:
    return [
        {**entry, "wert": "second" if entry.get("wert") == SECOND_ACCOUNT else entry.get("wert")}
        for entry in entries
        if isinstance(entry, dict)
    ]


def addon_entries(values: dict) -> list[dict]:
    """The entries under "Add-ons", read from disk every time: a new folder shows up the next time
    the page opens. If add-ons are off, nothing is loaded.
    """
    from ..common.configuration import addons_on, data_folder, skin

    if not addons_on(values):
        return []
    from ..addon_host import addons

    return addons.for_page(addons.State(data_folder() / "addons.json"), figure=skin(values)["wer"])


def may_load(path: Path, web_folder: Path) -> bool:
    """What the page may load from disk: everything under web/, and of an add-on only its picture,
    never its code.
    """
    resolved, addon_folder = path.resolve(), web_folder.parent / "addons"
    return (
        resolved.is_relative_to(web_folder)
        or resolved.name == "vorschau.png"
        and resolved.parent.parent == addon_folder
    )


class Mediator:
    """Between the page and the main program.

    Only calls what is passed in: send_to_core(kind, data) -> bool: a message to the main program,
    False if it is not running. run_here(what, message): what the app does itself (HANDLED_BY_APP,
    "autostart", "klein", "gross", "zu"). read_file() -> dict: the contents of einstellungen.toml.
    later(ms, action): runs it after that time. call_name() -> str. add_line(text, kind): a line in
    the log.
    """

    def __init__(
        self,
        send_to_core: Callable[[str, dict], bool],
        run_here: Callable[[str, dict], object],
        read_file: Callable[[], dict],
        later: Callable[[int, Callable[[], object]], object],
        call_name: Callable[[], str] = lambda: "",
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.send_to_core, self.run_here, self.read_file, self.later, self.call_name, self.clock = (
            send_to_core,
            run_here,
            read_file,
            later,
            call_name,
            clock,
        )
        # from the window: takes a message for the page (a dict)
        self.js: Callable[[dict], object] | None = None
        # from the window: gives every layer the background of this tone (window_colour.py)
        self.colour: Callable[[str], object] = lambda tone: None
        # from the window: the size it would have for each page, {page: [width, height]}; None: it
        # stays as it is
        self.target_sizes: Callable[[], dict | None] = lambda: None
        self.is_ready = False  # has the page reported? Before that every message would be lost
        self.lines: collections.deque = collections.deque(maxlen=MAX_LINES)
        self._new: list[dict] = []
        self.status: dict = {"zustand": "laedt"}
        self.is_busy = False  # is a task running or a card open?
        self.values: dict = {}  # what the page knows about the settings, in its own notation
        self.extras: dict = {}  # wahl, gesperrt, neustart, schirme
        self.last: dict = {"eintraege": []}
        self.costs: dict = {}
        self.wishes: dict = {"eintraege": []}
        self.reflexes: dict = {"an": False, "liste": []}
        # per id: the number of answers still owed to the page
        self.open: collections.Counter = collections.Counter()
        self.autostart: bool | None = None
        self.setup_messages: list[dict] = []
        # the three steps of the first start while they are running (first_try.FirstTry.page_state)
        self.first_try: dict = {}
        self.is_setting_up = False
        self._confirm_again: tuple[str, object] = ("", None)
        self.running_addon = ""  # the add-on currently being previewed
        # where the page is; where it should go once it has loaded
        self.page, self.section = "start", ""
        self._target: tuple[str, str] | None = None
        self._rejected = 0

    # -- to the page ------------------------------------------------------------------------------
    def send_to_page(self, art: str, **fields: Any) -> None:
        if (tone := (fields.get("werte") or {}).get("buehne.aussehen")) is not None:
            self.colour(window_colour.tone_of(tone))
        elif art == "abgelehnt" and fields.get("id") == "buehne.aussehen":
            self.colour(self.tone)
        if self.is_ready and self.js is not None:
            self.js({"art": art, **fields})

    @property
    def language(self) -> str:
        return "en" if self.values.get("sprache") == "en" else "de"

    def current_value(self, id_: str) -> Any:
        """The current value of an id of the page; if the page does not know it yet, what the file
        says.
        """
        if id_ not in self.values:
            return to_page(settings_catalog.current_values(self.read_file()), self.call_name()).get(
                id_
            )
        return self.values[id_]

    @property
    def tone(self) -> str:
        return window_colour.tone_of(self.current_value("buehne.aussehen"))

    def first_page(self) -> tuple[str, str]:
        """The page it starts on if it loads now."""
        return (
            (first_start, "")
            if (first_start := self.first_start_page)
            else self._target or ("start", "")
        )

    @property
    def first_start_page(self) -> str:
        """The page currently showing the first start; empty: none."""
        return "erstprobe" if self.first_try else "einrichten" if self.is_setting_up else ""

    def address(self) -> str:
        """The query of the page's URL: tone, font size, language, form of address, name, and the
        page to start on. Otherwise it would first appear dark, German and on the start page.
        Everything is in the query and nothing in the hash: if only the hash changed, the browser
        would not reload.
        """
        everything = (
            to_page(settings_catalog.current_values(self.read_file()), self.call_name())
            | self.values
        )
        return urlencode(
            {short: everything[id_] for short, id_ in URL_SETTINGS.items() if everything.get(id_)}
            | {"seite": "/".join(filter(None, self.first_page()))}
        )

    def show(self, page: str, section: str = "") -> None:
        """Goes to that page, now or once it has loaded."""
        self._target = None if self.is_ready else (page, section)
        self.send_to_page("ansicht", seite=page, rubrik=section)

    def _send_everything(self) -> None:
        """The page has just loaded: send everything there is. What is missing follows shortly."""
        self.is_ready, self._new = True, []
        self.open.clear()
        # until the core answers, the file counts: language and look are right at once
        if not self.send_to_core("stand", {}) or not self.values:
            self.values.update(
                to_page(settings_catalog.current_values(self.read_file()), self.call_name())
            )
        self.send_to_page("fenster", leiste="system")
        self.send_to_page("masse", soll=self.target_sizes())
        self.refresh_addons()
        self.send_to_page("einstellungen", ganz=True, werte=self.values, **self.extras)
        self.send_to_page("zuletzt", **self.last)
        self.send_to_page("kosten", **self.costs)
        self.send_to_page("wuensche", **self.wishes)
        self.send_to_page("reflexe", **self.reflexes)
        self.send_to_page("protokoll", zeilen=list(self.lines))
        self.send_to_page("lage", **self.status)
        if self.first_try:
            self.send_to_page("erstprobe", **self.first_try)
        elif self.is_setting_up:
            for message in self.setup_messages:
                self._forward(message)
        elif self._target is not None:
            target, self._target = self._target, None
            if target != (self.page, self.section):  # usually it already started there (address)
                self.show(*target)

    def add_line(self, text: str, kind: str = "normal") -> None:
        """Adds a line to the log.

        New lines go to the page in batches: the self-test writes eighty at once.
        """
        entry = {"zeit": time.strftime("%H:%M:%S"), "text": text.rstrip("\r\n"), "klasse": kind}
        self.lines.append(entry)
        if self.is_ready:
            self._new.append(entry)
            if len(self._new) == 1:
                self.later(BATCH_MS, self._flush_lines)

    def _flush_lines(self) -> None:
        new, self._new = self._new, []
        if new:
            self.send_to_page("protokoll", neu=True, zeilen=new)

    def log_text(self, only_errors: bool = False, limit: int | None = None) -> str:
        entries = [
            entries for entries in self.lines if not only_errors or entries["klasse"] == "fehler"
        ]
        return "\n".join(
            f"{entry['zeit']}  {entry['text']}"
            for entry in (entries[-limit:] if limit else entries)
        )

    def _update_values(self, values: dict) -> None:
        """Only what has changed and has no pending answer; otherwise the page would take it for the
        answer to its last click.
        """
        changed = {
            setting_id: value
            for setting_id, value in to_page(values, self.call_name()).items()
            if setting_id not in self.values or self.values[setting_id] != value
        }
        self.values.update(changed)
        if visible := {
            setting_id: value for setting_id, value in changed.items() if not self.open[setting_id]
        }:
            self.send_to_page("einstellungen", werte=visible)

    def load_from_file(self) -> None:
        """Not running: the file counts."""
        self._update_values(settings_catalog.current_values(self.read_file()))

    def _answer(self, id_: str, value: Any = None, reason: str = "") -> None:
        """Exactly one answer per change."""
        if not self.open[id_]:
            return
        self.open[id_] -= 1
        if reason:
            self.send_to_page("abgelehnt", id=id_, grund=reason)
        else:
            self.values[id_] = value
            self.send_to_page("einstellungen", werte={id_: value})
            if id_ in ("addons.an", "buehne.skin"):  # some only exist for one figure
                self.refresh_addons()

    def refresh_addons(self) -> None:
        try:
            entries = addon_entries(self.read_file())
        except Exception as error:  # noqa: BLE001  a broken folder must not stop the window
            entries = []
            self.add_line(f"  ! Add-ons: {type(error).__name__}", "fehler")
        self.send_to_page("addons", liste=entries, laeuft=self.running_addon)

    def _on_addon_preview(self, data: dict) -> None:
        """An add-on preview started or ended: the window makes room for it and comes back by itself
        (app.py).
        """
        previous, self.running_addon = self.running_addon, str(data.get("laeuft") or "")[:40]
        if previous != self.running_addon:
            screen = data.get("schirm")
            self.run_here(
                "vorfuehrung",
                {
                    "id": self.running_addon,
                    "schirm": screen if isinstance(screen, list) and len(screen) == 2 else None,
                },
            )

    def _on_addon_click(self, message: dict) -> None:
        """A click under "Add-ons".

        If Morph is not running, the change is only written to the file; "Preview" needs it running.
        """
        if self.send_to_core("tu", {key: value for key, value in message.items() if key != "art"}):
            return
        from ..addon_host import addons
        from ..common.configuration import data_folder

        addon_state, addon = (
            addons.State(data_folder() / "addons.json"),
            next((addon for addon in addons.read_all()[0] if addon.id == message["id"]), None),
        )
        if addon is None or message["tat"] in ("ansehen", "stopp"):
            self.send_to_page("meldung", text=T("kon.app.nein.aus"), rot=True)
        elif message["tat"] in ("an", "aus"):
            addon_state.switch(addon, message["tat"] == "an")
        elif any(
            slider.id == message["regler"] and 0 <= message["wert"] < len(slider.values)
            for slider in addon.sliders
        ):
            addon_state.set_step(addon, message["regler"], message["wert"])
        self.refresh_addons()

    def report_autostart(self, is_on: bool | None, reason: str = "") -> None:
        """From the app: does it start with Windows?

        Also the answer to the switch. None: Windows does not say.
        """
        if is_on is not None:
            self.autostart = self.values[AUTOSTART] = is_on
        if self.open[AUTOSTART]:
            self._answer(
                AUTOSTART,
                is_on,
                reason if reason or is_on is not None else T("kon.app.nein.autostart"),
            )
        elif is_on is not None:
            self.send_to_page("einstellungen", werte={AUTOSTART: is_on})

    # -- from the main program --------------------------------------------------------------------
    def from_core(self, kind: str, data: dict) -> bool:
        """Handles a message of the link. True: the window should open for it."""
        if kind == "stand":
            for name in ("schirme", "gesperrt", "neustart", "wahl"):
                if name in data:
                    self.extras[name] = self._translate_ids(name, data[name])
            if extras := {
                name: self.extras[name]
                for name in ("schirme", "gesperrt", "neustart", "wahl")
                if name in data
            }:
                self.send_to_page("einstellungen", **extras)
            self._update_values(data.get("werte") or {})
        elif kind == "gesetzt":
            self._on_setting_saved(data)
        elif kind == "lage":
            self.status = {
                name: str(data[name])
                for name in ("zustand", "mikrofon", "tut", "schritt", "grund", "hinweis", "datei")
                if data.get(name)
            }
            self.is_busy = data.get("arbeitet") is True or self.status.get("zustand") in (
                "denkt",
                "karte",
                "spricht",
            )
            self.send_to_page("lage", **self.status)
        elif kind == "zuletzt":
            self.last = {"eintraege": list(data.get("eintraege") or [])}
            self.send_to_page("zuletzt", **self.last)
        elif kind == "wuensche":  # what it cannot do yet (self_adjusting.Wishes)
            self.wishes = {"eintraege": list(data.get("eintraege") or [])}
            self.send_to_page("wuensche", **self.wishes)
        elif kind == "kosten":
            self.costs = {name: data.get(name, 0) for name in ("heute", "monat")}
            self.send_to_page("kosten", **self.costs)
        elif kind == "reflexe":
            self.reflexes = {
                "an": data.get("an") is True,
                "liste": [entry for entry in data.get("liste") or [] if isinstance(entry, dict)],
            }
            self.send_to_page("reflexe", **self.reflexes)
        elif kind in ("pegel", "taste", "gerufen", "stimme_spielt", "meldung"):
            self.send_to_page(
                kind,
                **{
                    name: value
                    for name, value in data.items()
                    if name in ("wert", "id", "gedrueckt", "gehoert", "stimme", "text", "rot")
                },
            )
        elif kind == "addons":
            self._on_addon_preview(data)
            self.refresh_addons()
        elif kind == "einrichten":
            return self._on_first_start(data)
        elif kind == "erstprobe":
            was_running, self.first_try = bool(self.first_try), data if data.get("schritt") else {}
            self.send_to_page("erstprobe", **data)
            return bool(self.first_try) and not was_running
        return False

    @staticmethod
    def _translate_ids(what: str, content: Any) -> Any:
        """wahl, gesperrt and neustart use our ids, the page uses its own."""
        if what == "neustart":
            return [
                _SETTING_TO_PAGE[setting_id]
                for setting_id in content
                if setting_id in _SETTING_TO_PAGE
            ]
        if what in ("wahl", "gesperrt"):
            return {
                _SETTING_TO_PAGE[setting_id]: account_choices(value)
                if setting_id == "gehirn.konto" and what == "wahl"
                else value
                for setting_id, value in content.items()
                if setting_id in _SETTING_TO_PAGE
            }
        return content

    def _on_setting_saved(self, data: dict) -> None:
        id_ = str(data.get("id"))
        page_id = VOICE if id_.startswith("mund.stimme_") else _SETTING_TO_PAGE.get(id_, id_)
        if data.get("fehler"):
            if data.get("nochmals"):  # the same name once more means: anyway
                self._confirm_again = (page_id, self._last_change)
            self._answer(page_id, reason=str(data["fehler"]))
        else:
            written_id = "stimme" if page_id == VOICE else id_
            self._answer(
                page_id, to_page({written_id: data.get("wert")}, self.call_name()).get(page_id)
            )

    _last_change = None

    def _on_first_start(self, data: dict) -> bool:
        was_running, self.is_setting_up = self.is_setting_up, data.get("laeuft") is True
        self.setup_messages = [
            message for message in data.get("nachrichten") or [] if isinstance(message, dict)
        ]
        for message in self.setup_messages:
            self._forward(message)
        # "Later", said by voice
        if was_running and not self.is_setting_up and self.page == "einrichten":
            self.show("start")
        return self.is_setting_up and not was_running

    def _forward(self, message: dict) -> None:
        """What the first start wants to show is already in the notation of the page
        (introduction.page_messages).
        """
        if message.get("art") in (
            "einrichten",
            "gehoert",
            "gerufen",
            "angehalten",
            "stimme_spielt",
            "taste",
            "lage",
            "meldung",
        ):
            self.send_to_page(
                message["art"], **{key: value for key, value in message.items() if key != "art"}
            )

    def core_started(self) -> None:
        self.status, self.is_busy = {"zustand": "laedt"}, False
        self.send_to_page("lage", **self.status)
        if self.is_ready:
            self.send_to_core("stand", {})

    def core_stopped(self, reason: str = "", condition: str = "aus", file: str = "") -> None:
        """Morph is off, on purpose or not.

        Everything still pending gets its answer now, and the recent tasks are gone. condition
        "fehler": it is running but does not understand us. file: it does not start because this
        file cannot be read; a button next to the message opens it.
        """
        self.status, self.is_busy = (
            {"zustand": condition}
            | ({"grund": reason} if reason else {})
            | ({"datei": file} if file else {}),
            False,
        )
        self.last, self.extras, self.is_setting_up, self.setup_messages, self.first_try = (
            {"eintraege": []},
            {},
            False,
            [],
            {},
        )
        for id_ in [
            setting_id
            for setting_id, count in self.open.items()
            if count and setting_id != AUTOSTART
        ]:
            while self.open[id_]:
                self._answer(id_, reason=T("kon.app.nein.weg"))
        self.values.pop(VOICE, None)
        self.load_from_file()
        self.send_to_page("zuletzt", **self.last)
        self.send_to_page("lage", **self.status)

    # -- from the page ----------------------------------------------------------------------------
    def from_page(self, line: Any, is_foreign: bool = False) -> None:
        """Handles a console line.

        is_foreign: the last key or click in this window came from a program, not from the user.
        """
        message, rejected = parse_message(line)
        if rejected:
            self._rejected += 1
            if self._rejected <= 20:
                self.add_line("  ! " + T("kon.app.verworfen", was=rejected), "fehler")
            self._answer_rejected(line)
        if message is None:
            return
        kind = message["art"]
        if (
            is_foreign
            and kind in NOT_WHILE_BUSY
            and message.get("was") != "anhalten"
            and self.is_busy
        ):
            if kind == "setze":
                self.open[message["id"]] += 1
                self._answer(message["id"], reason=T("bedien.eingespielt"))
            else:
                self.send_to_page("meldung", text=T("bedien.eingespielt"), rot=True)
        elif kind == "bereit":
            self._send_everything()
        elif kind == "seite":
            self.page, self.section = message["seite"], message["rubrik"]
            self.run_here("seite", message)
            if message["seite"] == "einstellungen" and not message["rubrik"]:
                self.send_to_core("stand", {})  # voices and microphones come and go
            if message["seite"] == "einstellungen":
                self.refresh_addons()
        elif kind == "fenster":
            self.run_here(message["was"], message)
        elif kind == "setze":
            self._change_setting(message["id"], message["wert"])
        elif kind == "tu" and message["was"] == "addon":
            self._on_addon_click(message)
        elif kind == "tu" and message["was"] in HANDLED_BY_APP:
            self.run_here(message["was"], message)
        elif not self.send_to_core(
            kind, {key: value for key, value in message.items() if key != "art"}
        ) and not (kind == "tu" and message.get("an") is False):
            self.send_to_page("meldung", text=T("kon.app.nein.aus"), rot=True)

    def _answer_rejected(self, line: Any) -> None:
        """A rejected "setze" gets its answer too, otherwise the page would lose count."""
        try:
            raw = json.loads(line[len(MESSAGE_PREFIX) :])
        except ValueError:
            return
        if isinstance(raw, dict) and raw.get("art") == "setze" and isinstance(raw.get("id"), str):
            self.send_to_page(
                "abgelehnt",
                id=raw["id"][:_MAX_TEXT_CHARS],
                grund=T(
                    "kon.app.nein.unbekannt"
                    if raw["id"] not in SHOWN_SETTINGS
                    else "kon.app.nein.wert"
                ),
            )

    def _change_setting(self, id_: str, value: Any) -> None:
        self.open[id_] += 1
        # the page has already switched: window and frame follow at once
        if id_ == "buehne.aussehen":
            self.colour(window_colour.tone_of(value))
        if id_ == AUTOSTART:
            if isinstance(value, bool):
                self.run_here("autostart", {"an": value})  # answered through report_autostart
            else:
                self._answer(id_, reason=T("kon.app.nein.wert"))
            return
        setting_id, core_value = to_core(id_, value, self.language)
        anyway, self._confirm_again, self._last_change = (
            self._confirm_again == (id_, value),
            ("", None),
            value,
        )
        if self.send_to_core(
            "setze",
            {"id": setting_id, "wert": core_value, **({"trotzdem": True} if anyway else {})},
        ):
            return
        try:
            settings_catalog.change_file_only(self.read_file(), setting_id, core_value, anyway)
        except settings_catalog.InvalidValueError as error:
            self._confirm_again = (id_, value) if error.can_insist else ("", None)
            self._answer(id_, reason=str(error))
            return
        current = to_page(
            settings_catalog.current_values(self.read_file())
            | ({"stimme": core_value} if id_ == VOICE else {}),
            self.call_name(),
        )
        self._answer(id_, current.get(id_, value))


def window_size(page: str, font_scale: float, available: tuple[int, int]) -> tuple[int, int]:
    """The size of the window for this page: larger with a large font, never larger than the screen
    (available: free width and height).
    """
    width, height = WINDOW_SIZES.get(page, DEFAULT_SIZE)
    return min(round(width * font_scale), available[0] - 40), min(
        round(height * font_scale), available[1] - 60
    )


# -- The window (only with PySide6) ---------------------------------------------------------------
def build_window(
    mediator: Mediator,
    title: Callable[[], str],
    icon: Any = None,
    on_failure: Callable[[str], object] = lambda reason: None,
    on_close: Callable[[], object] = lambda: None,
) -> Any:
    """title() -> str: called every time because the name can change.

    on_failure(reason): the page does not load or crashed twice. on_close(): the user closed the
    window.
    """
    from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer, QUrl
    from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPalette
    from PySide6.QtWebEngineCore import (
        QWebEnginePage,
        QWebEngineProfile,
        QWebEngineSettings,
        QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    web_folder = PAGE_FILE.parent.parent  # web/: app.html also uses ../buehne.css and the font

    class LocalOnly(QWebEngineUrlRequestInterceptor):
        """Nothing goes to the network, whatever the page contains."""

        def interceptRequest(self, info: Any) -> None:  # noqa: N802 (Qt name)
            url = info.requestUrl()
            if url.scheme() != "data" and not (
                url.isLocalFile() and may_load(Path(url.toLocalFile()), web_folder)
            ):
                info.block(True)

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, level: Any, text: str, line: Any, source: str) -> None:  # noqa: N802
            mediator.from_page(text, window.foreign)
            if mediator.is_ready:
                window.clock.stop()

        def acceptNavigationRequest(  # noqa: N802
            self, url: Any, navigation_type: Any, is_main_frame: bool
        ) -> bool:  # noqa: N802
            return url.isLocalFile() and Path(url.toLocalFile()) == PAGE_FILE

        def createWindow(self, window_type: Any) -> None:  # noqa: N802
            return None

    class AppWindow(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.foreign, self._crashed_at, self._has_failed = False, -1e9, False
            self.is_quitting = False  # the app is quitting: Qt closes the window now, not the user
            # the size the user dragged it to, per default size: start and recent tasks share one,
            # so do settings and log
            self._user_sizes: dict[tuple[int, int], tuple[int, int]] = {}
            self._hwnd = 0
            # was it ever visible? Before that it has no position, Windows picks one
            self._was_shown = False
            # _resize_later: the page changed while the window was maximized or docked, so it gets
            # its size afterwards
            self._shown_page, self._target_size, self._resize_later = "", (0, 0), False
            self.setWindowTitle(title())
            if icon is not None:
                self.setWindowIcon(icon)
            self.frame = frame_of_this_pc()
            self.drag_changes = window_colour.DragChanges(
                lambda attribute, numbers: mediator.send_to_core(
                    "umschlag", {"was": attribute, **numbers}
                ),
                self._screen_origin,
            )
            # A profile without a name writes nothing to disk: no cookies, no history
            # it has to outlive the page, otherwise Qt complains on exit
            self.profile = QWebEngineProfile(QCoreApplication.instance())
            self.request_filter = LocalOnly(self)
            self.profile.setUrlRequestInterceptor(self.request_filter)
            self.web_view = QWebEngineView(self)
            self.web_view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.page = Page(self.profile, self.web_view)
            self.colour(mediator.tone)
            self.web_view.setPage(self.page)
            for name, is_on in (
                ("LocalContentCanAccessRemoteUrls", False),
                ("JavascriptCanOpenWindows", False),
                ("PluginsEnabled", False),
                ("PdfViewerEnabled", False),
            ):
                if (attribute := getattr(QWebEngineSettings.WebAttribute, name, None)) is not None:
                    self.page.settings().setAttribute(attribute, is_on)
            self.page.renderProcessTerminated.connect(self._on_crash)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self.web_view)
            mediator.js = lambda message: self.page.runJavaScript(
                f"window.nachricht({json.dumps(message)})"
            )
            mediator.colour, mediator.target_sizes = self.colour, self.target_sizes
            self.clock = QTimer(self, singleShot=True, interval=round(LOAD_TIMEOUT_S * 1000))
            self.clock.timeout.connect(self._fail_if_silent)
            # closed for a long time: the page frees its memory (about 150 MB) and reloads next time
            self.idle_timer = QTimer(self, singleShot=True, interval=IDLE_MIN * 60_000)
            self.idle_timer.timeout.connect(self._unload)
            self._load()

        def colour(self, tone: str) -> None:
            """All layers at once (window_colour.py).

            The palette is only inherited by parts of this window, never by the dialogs in front of
            it; Qt also derives the frame from it.
            """
            self.tone, palette = tone, QPalette(self.palette())
            palette.setColor(QPalette.ColorRole.Window, QColor(window_colour.BACKGROUND[tone]))
            palette.setColor(QPalette.ColorRole.WindowText, QColor(window_colour.INK[tone]))
            self.setPalette(palette)
            # also the clear colour of its canvas
            self.page.setBackgroundColor(QColor(window_colour.BACKGROUND[tone]))
            if self.isVisible():
                self._paint_frame()

        def _paint_frame(self) -> None:
            """What belongs to Windows.

            Before the window is first shown, after every change of tone, and when Windows itself
            turns light or dark, because Qt then repaints the frame.
            """
            if self.frame is not None:
                with contextlib.suppress(OSError, AttributeError):
                    self.frame.paint(int(self.winId()), self.tone)

        def _screen_origin(self) -> tuple[int, int]:
            area = self.screen().availableGeometry()
            return area.x(), area.y()

        def _unload(self) -> None:
            if not self.isVisible() and mediator.is_ready:
                mediator.is_ready = False
                self.page.setLifecycleState(QWebEnginePage.LifecycleState.Discarded)

        def wake(self) -> None:
            """Reloads the page if it was unloaded; otherwise does nothing."""
            if not mediator.is_ready and not self.clock.isActive():
                self.page.setLifecycleState(QWebEnginePage.LifecycleState.Active)
                self._load()

        def _load(self) -> None:
            mediator.is_ready = False
            self.clock.start()
            target = QUrl.fromLocalFile(str(PAGE_FILE))
            target.setQuery(mediator.address())
            self.colour(mediator.tone)
            self.web_view.load(target)
            # also after unloading and after a crash: otherwise it would first appear in the size of
            # the page on which it was closed
            self.fit_to_page(mediator.first_page()[0])

        def _fail_if_silent(self) -> None:
            if not mediator.is_ready:
                self._fail(T("kon.app.seite_stumm"))

        def _fail(self, reason: str) -> None:
            if not self._has_failed:
                self._has_failed, mediator.is_ready, mediator.js = True, False, None
                self.hide()
                on_failure(reason)

        def _on_crash(self, how: object, code: int) -> None:
            """Reloads by itself once. If it crashes again soon, it does not work here."""
            mediator.is_ready = False
            if time.monotonic() - self._crashed_at < 60:
                self._fail(T("kon.app.seite_stuerzt", code=code))
                return
            self._crashed_at = time.monotonic()
            QTimer.singleShot(300, self._load)

        def _is_fixed(self) -> bool:
            """Is it maximized or docked? Then it keeps its size, whatever the page."""
            return (
                self.isMaximized()
                or self.frame is not None
                and (self.isVisible() or self._was_shown)
                and self.frame.is_docked(int(self.winId()))
            )

        def _available(self) -> tuple[float, tuple[int, int]]:
            free = self.screen().availableGeometry()
            return float(mediator.current_value("buehne.schrift") or 1), (
                free.width(),
                free.height(),
            )

        def target_sizes(self) -> dict | None:
            """For the page: if the window grows or shrinks for the next page, that page is only
            shown once the size is right.
            """
            return (
                None
                if self._is_fixed()
                else {
                    page: list(
                        self._user_sizes.get(WINDOW_SIZES.get(page, DEFAULT_SIZE))
                        or window_size(page, *self._available())
                    )
                    for page in PAGES
                }
            )

        def fit_to_page(self, page: str) -> None:
            """Start page small, settings wide. If the user made it larger, it stays that way."""
            is_fixed, free, previous = (
                self._is_fixed(),
                self.screen().availableGeometry(),
                self._target_size,
            )
            # Qt rounds by one pixel on a screen with a different scaling
            if (
                self._shown_page
                and not is_fixed
                and not self._resize_later
                and max(abs(self.width() - previous[0]), abs(self.height() - previous[1])) > 2
            ):
                self._user_sizes[WINDOW_SIZES.get(self._shown_page, DEFAULT_SIZE)] = (
                    self.width(),
                    self.height(),
                )
            self._shown_page, (font_scale, available) = page, self._available()
            # any smaller and things would overlap
            self.setMinimumSize(*window_size("mindestens", font_scale, available))
            width, height = self._target_size = self._user_sizes.get(
                WINDOW_SIZES.get(page, DEFAULT_SIZE)
            ) or window_size(page, font_scale, available)
            self._resize_later = is_fixed and (self._resize_later or self._target_size != previous)
            if is_fixed:
                pass
            # grow down and to the right but never beyond the edge. In one go, otherwise it would
            # stick out for one frame
            elif self.isVisible() or self._was_shown and self.is_reachable():
                inner = self.geometry()
                self.setGeometry(
                    max(free.x(), min(self.x(), free.x() + free.width() - width - 8))
                    + inner.x()
                    - self.x(),
                    max(free.y(), min(self.y(), free.y() + free.height() - height - 40))
                    + inner.y()
                    - self.y(),
                    width,
                    height,
                )
            else:
                self.resize(width, height)
            mediator.send_to_page("masse", soll=self.target_sizes())

        def _resize_now(self) -> None:
            """No longer maximized: now it gets the size of the page it is on by now.

            Never while the user is dragging it.
            """
            if (
                self._resize_later
                and not self.drag_changes.is_dragged
                and not self.isMinimized()
                and not self._is_fixed()
            ):
                self.fit_to_page(self._shown_page)
            else:
                mediator.send_to_page("masse", soll=self.target_sizes())

        def changeEvent(self, event: Any) -> None:  # noqa: N802
            super().changeEvent(event)
            if event.type() == QEvent.Type.WindowStateChange:
                QTimer.singleShot(0, self._resize_now)

        def is_reachable(self) -> bool:
            """Is the title bar on a screen that exists?"""
            x, y, width = self.x(), self.y(), self.width()
            return any(
                min(x + width, area.x() + area.width()) - max(x, area.x()) >= 80
                and area.y() - 10 <= y <= area.y() + area.height() - 30
                for area in (screen.availableGeometry() for screen in QGuiApplication.screens())
            )

        def _move_onto_screen(self) -> None:
            """If its screen was unplugged while it was closed, it moves to the one with the mouse.

            Windows moves an open one itself.
            """
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if self.isMaximized() or self.is_reachable() or screen is None:
                return
            area = screen.availableGeometry()
            self.move(
                area.x() + max(0, (area.width() - self.width()) // 2),
                area.y() + max(0, (area.height() - self.height()) // 2),
            )

        def present(self, quietly: bool = False) -> None:
            """quietly: without taking the keyboard from the program in front."""
            self.idle_timer.stop()
            self.wake()
            if not self.isVisible():
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, quietly)
                self._move_onto_screen()
            if self.isMinimized():  # showNormal would also forget that it was maximized
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            if not self.isVisible():  # frame and background are right before it becomes visible
                self._paint_frame()
            self.show()
            self._was_shown = True
            self.drag_changes.opened_with(round(self.devicePixelRatioF() * 100))
            if quietly:
                return
            self.raise_()
            self.activateWindow()
            # a click on the figure came from another process: otherwise Windows would leave the
            # window behind the others
            if sys.platform == "win32":
                from ..desktop.windows import bring_to_front

                with contextlib.suppress(OSError):
                    bring_to_front(int(self.winId()))

        def nativeEvent(self, event_type: Any, message: Any) -> tuple[bool, int]:  # noqa: N802
            if sys.platform == "win32":
                try:
                    from ..desktop import windows as w
                    from ..overlay.controls import is_fed_in

                    native = w.MSG.from_address(int(message))
                    # WM_KEYDOWN, WM_CHAR, left mouse button
                    if native.message in (0x0100, 0x0102, 0x0201, 0x0202):
                        self.foreign = is_fed_in(w.user32)
                    elif self._on_window_message(
                        native.message, native.wParam, native.lParam, native.hwnd
                    ):
                        return True, 1
                except (TypeError, ValueError, AttributeError, OSError):
                    pass
            return False, 0

        def _on_window_message(self, message: int, wparam: int, lparam: int, hwnd: int) -> bool:
            """What happens to the window. True: handled, Qt should not process it as well."""
            # Qt recreated it: its frame knows nothing yet, and the user sees a new window
            if hwnd and hwnd != self._hwnd:
                if self._hwnd:
                    self.drag_changes.report("neu", {})
                self._hwnd = hwnd
                QTimer.singleShot(0, self._paint_frame)
            if message == window_colour.WM_ERASE:
                return self.frame is not None and self.frame.fill(hwnd, wparam, self.tone)
            if message in (window_colour.WM_SETTING, window_colour.WM_THEME):
                QTimer.singleShot(0, self._paint_frame)
            self.drag_changes.take(message, wparam, lparam)
            if message == window_colour.WM_DRAG_ENDS:
                QTimer.singleShot(0, self._resize_now)
            return False

        def closeEvent(self, event: Any) -> None:  # noqa: N802
            if self.is_quitting:  # if it refused now, the app would stay open without its icon
                event.accept()
                return
            event.ignore()  # only hidden: next time it is there at once
            self.hide()
            self.idle_timer.start()
            on_close()

    window = AppWindow()
    return window
