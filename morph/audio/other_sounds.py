"""Which program is making sound right now? For the yes without the talk key ("Morph, mach es
trotzdem"): it only counts if nothing that could talk is running on the PC.

Windows keeps an audio session with a level per program (IAudioSessionManager2,
IAudioMeterInformation). Music programs do not disturb, a browser only then does not if all its
windows clearly show a music page. But a page decides itself what it is called, and a tab behind it
can sound too. That is why Windows is asked for the address and the tabs (windows_page). If Windows
does not tell, it is "titel": then that is enough for cards with which nothing goes outside; the
others need the key.

Morph's own sound does not count here, the rules for its own voice are for that (hearing.py). If
something cannot be found out, it is "unbekannt", and then the key is needed. What a television, a
phone or somebody in the room says, Windows does not see.

If the sound comes from the same headset that holds the microphone, only the user hears it: then a
video or a call does not disturb either. By the name that cannot be told for sure, Windows names the
two differently and cuts them ("Mikrofon (Contoso PRO 7 Wirele"). So what counts is what Windows
knows about the device itself: both carry the same device identifier (ContainerId), and it is
headphones or a headset (same_headset). A speakerphone, a monitor with a microphone or a laptop has
a common identifier too but plays into the room: that never counts. If something is missing, it is
"unbekannt" and counts like no headset. It is asked per output device, because a program can also
play through the other loudspeaker. What the part with the headset finds on a PC, "Prüf dich" says.

Not talking into something: SoundWatch.running says whether a video, a call or a game can be heard
right now. What counts is not that something sounds, but for how long: a "ping" is over after two
seconds, a video is not. If Morph has to speak all the same, OthersQuieter makes the other programs
quieter for as long.
"""

from __future__ import annotations

import contextlib
import functools
import itertools
import json
import re
import threading
import time
import traceback
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from ..safety.gatekeeper import ADDRESS_FIELD, normalized

# How a device shows that it is worn on the ears: by the form the driver reports
# (EndpointFormFactor: 3 headphones, 5 headset), otherwise by its whole name
HEADPHONES, FORMS = (
    re.compile(
        r"head\s?-?(?:set|phone)|kopfhörer|ohrhörer|ear\s?-?(?:bud|phone|pod)|airpod|\bbuds\b", re.I
    ),
    frozenset({3, 5}),
)
# sometimes calls itself "Headset Earphone (Jabra SPEAK 510 USB)" all the same
_INTO_THE_ROOM = re.compile(
    r"speaker\s?phone|\bspeak\b|freisprechanlage|konferenz|conference", re.I
)
# The identifier of the PC itself: the built-in microphone and the built-in loudspeakers both carry
# it, and a device without an identifier only zeros
_NO_DEVICE = re.compile(r"^\{?0{8}-0{4}-0{4}-(?:0{4}-0{12}|f{4}-f{12})\}?$", re.I)
# this often Windows is asked anew through which microphone Morph hears and what kind of devices
# these are
ASK_DEVICE_EVERY_S = 5.0


@dataclass(frozen=True)
class Device:
    """An input or output device as Windows names it.

    identifier: the ContainerId, the same for all parts of a device; form: EndpointFormFactor, None:
    Windows does not tell.
    """

    name: str = ""
    identifier: str = ""
    form: int | None = None


def same_headset(microphone: Device | None, output: Device | None) -> bool | None:
    """Is the microphone in the same headset the sound comes from?

    True only if both are certain: the same device, and it is worn on the ears. None: Windows does
    not tell.
    """
    if microphone is None or output is None or not microphone.identifier or not output.identifier:
        return None
    if (
        microphone.identifier.lower() != output.identifier.lower()
        or _NO_DEVICE.match(microphone.identifier)
        or _INTO_THE_ROOM.search(output.name)
    ):
        return False
    # only what the output says about itself: over Bluetooth the microphone of a loudspeaker is
    # called "Headset" too
    return output.form in FORMS or bool(HEADPHONES.search(output.name))


def find_microphone(
    name: str, devices: list[Device], default: Device | None = None
) -> Device | None:
    """Which device of Windows is meant by the name under which the recording runs?

    It is often cut off after 31 characters. If none fits or several do, None: never guess.
    """
    wanted = normalized(name)
    if not wanted or wanted == "?":
        return None
    # "Microsoft Soundmapper - Input": the usual microphone
    if re.match(r"(?:microsoft )?sound ?mapper|primärer sound|primary sound", wanted):
        return default
    fitting = [device for device in devices if normalized(device.name) == wanted] or [
        device
        for device in devices
        if len(name) >= 30 and normalized(device.name).startswith(wanted)
    ]
    return fitting[0] if len(fitting) == 1 else None


AUDIBLE = 0.0005  # level (0 to 1) from which something can be heard
LOOK_EVERY_S, GAP_S = 0.12, 0.6  # this often it looks; if a gap was longer, it does not know
# this long a program must be heard until it is no mere sound any more; if it was silent for this
# long in between, the counting starts anew
RUNNING_FROM_S, SILENCE_S = 2.0, 3.0
# this long it still runs when it falls silent: in a video there is a pause, in a call somebody is
# thinking
STILL_RUNNING_S, CALL_S = 5.0, 30.0
# open the microphone for another program, also for a call. For which one cannot be seen
OPENS_FOR_OTHERS = frozenset({"msedgewebview2.exe", "ms-teams_modulehost.exe"})
CALL_APPS = frozenset(
    {
        "discord.exe",
        "ms-teams.exe",
        "teams.exe",
        "msteams.exe",
        "zoom.exe",
        "webex.exe",
        "ciscocollabhost.exe",
        "skype.exe",
        "whatsapp.exe",
        "whatsapp.root.exe",
        "signal.exe",
        "telegram.exe",
        "slack.exe",
        "phoneexperiencehost.exe",
    }
)
MUSIC_APPS = frozenset(
    {
        "spotify.exe",
        "applemusic.exe",
        "itunes.exe",
        "wmplayer.exe",
        "microsoft.media.player.exe",
        "music.ui.exe",
        "foobar2000.exe",
        "winamp.exe",
        "musicbee.exe",
        "aimp.exe",
        "tidal.exe",
        "deezer.exe",
        "amazon music.exe",
        "cider.exe",
        "plexamp.exe",
        "mediamonkey.exe",
        "sonos.exe",
    }
)
# That is what the page calls itself, at the end of the title: "Titel | Spotify", never "Spotify
# erklärt - YouTube"
MUSIC_PAGES = frozenset(
    {
        "youtube music",
        "spotify",
        "soundcloud",
        "apple music",
        "apple\u00a0music",
        "deezer",
        "tidal",
        "amazon music",
        "bandcamp",
    }
)
MUSIC_ADDRESSES = (
    "open.spotify.com",
    "music.youtube.com",
    "soundcloud.com",
    "music.apple.com",
    "deezer.com",
    "listen.tidal.com",
    "tidal.com",
    "music.amazon.com",
    "music.amazon.de",
    "music.amazon.co.uk",
    "bandcamp.com",
)
# That is how Chrome, Edge, Brave and Firefox mark a tab that makes sound ("Lied - Spotify - Audio
# playing"); whether the German wording is right, only Windows shows
_SOUNDS = re.compile(
    r"\baudio\s?(?:playing|wiedergabe|wird (?:wiedergegeben|abgespielt))|\bplaying audio|"
    r"\bwiedergabe\b|\bgibt (?:ton|audio)\b|\bton wird\b"
)
_BROWSER_NAME = re.compile(
    r"^(?:google chrome|brave|(?:persönlich|personal|arbeit|work|profil \d+) ?|microsoft.?edge|"
    r"mozilla firefox|opera|vivaldi|arc)$"
)


def is_music_page(title: str) -> bool:
    parts = [
        part
        for part in re.split(r"\s[-\u2013\u2014|\u00b7\u2022]\s", normalized(title))
        if not _BROWSER_NAME.match(part)
    ]
    return bool(parts) and parts[-1] in MUSIC_PAGES


# That is what programs and pages for meetings call themselves, at the end of the title: "Chat |
# Microsoft Teams", never "Die besten Teams der Liga" or "Kamera mit 10-fach Zoom"
_MEETING = re.compile(
    r"^(?:(?:microsoft )?teams|zoom|(?:cisco )?webex)(?:[ -](?:meetings?|webinar|workplace))?$|"
    r"^google meet$"
)


def meeting(process: str, title: str) -> str:
    """ "raum": this window is a meeting (only there Google Meet names itself first and then the
    room). "offen": a program or a page for it, perhaps without a meeting. "": none of that.
    """
    parts = [
        part
        for part in re.split(r"\s[-\u2013\u2014|\u00b7\u2022]\s", normalized(title))
        if not _BROWSER_NAME.match(part)
    ]
    if len(parts) > 1 and parts[0] == "meet":
        return "raum"
    return (
        "offen"
        if re.match(r"(?:ms-?)?teams|zoom|webex|ciscocollab", process.lower())
        or parts
        and _MEETING.match(parts[-1])
        else ""
    )


@dataclass(frozen=True)
class Page:
    """What Windows says about a browser window.

    address: the host in the address bar, "" means unknown; tab: the name of the tab in front;
    others: the names of the other ones; path: what stands behind the host, without additions.
    """

    address: str = ""
    tab: str = ""
    others: tuple[str, ...] = ()
    path: str = ""


def sounds_like_music(page: Page) -> str:
    """ "musik": the address is a music page, and no other tab can be the one that sounds.

    "ton": it is surely something else. "titel": not certain.
    """
    if not page.address:
        return "titel"
    if not any(
        page.address == address or page.address.endswith("." + address)
        for address in MUSIC_ADDRESSES
    ) or any(_SOUNDS.search(normalized(title)) for title in page.others):
        return "ton"
    return "musik" if not page.others or _SOUNDS.search(normalized(page.tab)) else "titel"


class _Heard:
    """What could be heard during a card.

    One per card: the thread of the last one may still be reading when the next one is already
    there.
    """

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.samples: list[float] = []
        self.audible: dict[int, float] = {}  # process number -> when it could last be heard
        # the same for sound that only the user hears because it comes from the headset with the
        # microphone
        self.in_headset: dict[int, float] = {}
        # process number -> (how long it has been heard, when last): only for running()
        self.lasting: dict[int, tuple[float, float]] = {}

    def count(self, audible: set[int], own: set[int], now: float, before: float | None) -> None:
        """How long has every program been sounding already?

        What only starts while Morph itself is speaking does not count yet: some mixers
        (Voicemeeter, Sonar) play Morph's own voice too.
        """
        step, speaking = (
            min(now - before, GAP_S) if before is not None else 0.0,
            bool(audible & own),
        )
        for pid in audible - own - {0}:  # 0: the sounds of Windows itself
            so_far, last = self.lasting.get(pid, (0.0, -1e9))
            if so_far < RUNNING_FROM_S:
                if speaking:
                    continue
                so_far = 0.0 if now - last > SILENCE_S else so_far + step
            self.lasting[pid] = (so_far, now)


class SoundWatch:
    """Listens which programs make sound: as long as a card is waiting, or all the time
    (keep_listening) if tasks with Morph's name count like those with the key too.
    """

    # this often it then looks; and this long it waits after an error of Windows
    ALWAYS_EVERY_S, AGAIN_AFTER_S = 0.25, 5.0
    page_of: Callable[[Any], Page] | None = (
        None  # from the main program: (window) -> Page (on Windows: windows_page)
    )
    error = ""  # the last error of Windows, for the log

    def __init__(
        self,
        sessions: Callable[[], AbstractContextManager],
        name_of: Callable[[int], str],
        windows: Callable[[], Iterable[Any]],
        own_pids: Callable[[], Iterable[int]] = lambda: (),
        browser: Iterable[str] = (),
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """sessions(): a context that gives a function () -> [(process number, level)] (on Windows:
        windows_sessions). name_of(pid): "chrome.exe" or "". windows(): the open windows
        (process, title). own_pids(): Morph's own process numbers.
        """
        self.sessions, self.name_of, self.windows, self.own_pids, self.browser, self.clock = (
            sessions,
            name_of,
            windows,
            own_pids,
            frozenset(browser),
            clock,
        )
        self._heard = _Heard()
        self._stop_always: threading.Event | None = None

    def keep_listening(self, on: bool, is_awake: Callable[[], bool] = lambda: True) -> None:
        """Listen all the time as long as is_awake() wants it (the microphone is open).

        Otherwise it would know only after the sentence what sounded during the sentence.
        """
        if on is (self._stop_always is not None):
            return
        if self._stop_always is not None:
            self._stop_always.set()
            self._stop_always = None
            return
        stop = self._stop_always = threading.Event()

        def run() -> None:
            while not stop.is_set():
                self._heard = state = _Heard()
                self._run(stop, state, self.ALWAYS_EVERY_S, is_awake)
                # Windows started the audio output anew, or there is none: try again soon, until
                # then it is "unbekannt"
                stop.wait(self.AGAIN_AFTER_S)

        threading.Thread(target=run, daemon=True).start()

    @contextmanager
    def meanwhile(self) -> Iterator[SoundWatch]:
        """As long as the card is there: in a thread of its own, because COM pointers are valid only
        where they were made.
        """
        if self._stop_always is not None:
            yield self
            return
        stop, state = threading.Event(), _Heard()
        self._heard, self.error = state, ""
        threading.Thread(target=self._run, args=(stop, state), daemon=True).start()
        try:
            yield self
        finally:
            stop.set()

    def _run(
        self,
        stop: threading.Event,
        state: _Heard,
        every_s: float = LOOK_EVERY_S,
        is_awake: Callable[[], bool] = lambda: True,
    ) -> None:
        try:
            with self.sessions() as read:
                while not stop.is_set():
                    # microphone off: then it does not need to know what is sounding either
                    if not is_awake():
                        stop.wait(every_s)
                        continue
                    try:
                        values, now = read(), self.clock()
                    # a device went away, a program just ended: this round does not count. If it
                    # stays like that, the gap makes "unbekannt" of it
                    except Exception as error:
                        self.error = repr(error)[:200]
                        # pointers are in there: away with them as long as COM is still running in
                        # this thread
                        traceback.clear_frames(error.__traceback__)
                    else:
                        own = set(self.own_pids())
                        with state.lock:
                            state.count(
                                {pid for pid, level, *_ in values if level >= AUDIBLE},
                                own,
                                now,
                                state.samples[-1] if state.samples else None,
                            )
                            state.samples = [*state.samples[-600:], now]
                            # a third field says whether the sound comes from the headset with the
                            # microphone
                            for pid, level, *headset in values:
                                if level >= AUDIBLE:
                                    (
                                        state.in_headset
                                        if headset and headset[0] is True
                                        else state.audible
                                    )[pid] = now
                    stop.wait(every_s)
        except Exception as error:  # without samples it counts as unknown, then the key is needed
            self.error = repr(error)[:200]
            with state.lock:
                state.samples = []

    def _heard_since(self, when: float) -> tuple[dict, dict] | None:
        """(what sounded into the room, what sounded only in the headset) since `when`, per program
        when last; None: it did not listen all the time.
        """
        state = self._heard
        with state.lock:
            samples, audible, in_headset = (
                [sample for sample in state.samples if sample >= when - GAP_S],
                dict(state.audible),
                dict(state.in_headset),
            )
        now = self.clock()
        if (
            not samples
            or samples[0] > when
            or now - samples[-1] > GAP_S
            or any(second - first > GAP_S for first, second in itertools.pairwise(samples))
        ):
            return None
        return tuple(
            {pid: moment for pid, moment in heard.items() if moment >= when - GAP_S}
            for heard in (audible, in_headset)
        )  # type: ignore[return-value]

    def only_in_headset(self, when: float) -> bool:
        """Did Morph's own voice since `when` surely sound only in the headset with the microphone?

        Then what the microphone heard cannot be from Morph.
        """
        if (heard := self._heard_since(when)) is None:
            return False
        (audible, in_headset), own = heard, set(self.own_pids())
        return bool(own & set(in_headset)) and not own & set(audible)

    def since(self, when: float) -> tuple[str, str]:
        """What could be heard since `when` (start of the user's sentence), no matter from where?

        ("still", ""), ("musik", program), ("titel", program: music, but only by the title), ("ton",
        program) or ("unbekannt", "").
        """
        heard = self._heard_since(when)
        return ("unbekannt", "") if heard is None else self._what({**heard[1], **heard[0]})

    def in_the_room(self, when: float) -> tuple[str, str]:
        """The same, but only what the microphone can have heard: what sounded only in the headset
        with this microphone does not count.
        """
        heard = self._heard_since(when)
        return ("unbekannt", "") if heard is None else self._what(heard[0])

    def running(self) -> tuple[str, str]:
        """Is something running on the PC that Morph is not to talk into?

        ("laeuft", program), also in a short pause of it; ("vielleicht", program): heard only for a
        moment, that can also be a mere sound; otherwise ("", ""), also if it does not know. Then
        Morph speaks as always.
        """
        with self._heard.lock:
            lasting = dict(self._heard.lasting)
        now, maybe = self.clock(), ("", "")
        for pid, (so_far, last) in sorted(lasting.items(), key=lambda x: -x[1][1]):
            if now - last > CALL_S:
                break
            name = self._name(pid)
            # Morph may talk into a song: whoever always listens to music would never hear it
            # otherwise
            if name not in CALL_APPS and self._music(name) == "musik":
                continue
            if so_far >= RUNNING_FROM_S:
                if now - last <= (CALL_S if name in CALL_APPS else STILL_RUNNING_S):
                    return "laeuft", name
            elif now - last <= GAP_S:
                maybe = "vielleicht", name
        return maybe

    def call(self, after_s: float = CALL_S) -> bool:
        """Is somebody talking in a program for calls, or was that so in the last `after_s` seconds?

        Unlike running(), no video that sounded last hides it. A short sound is not one yet.
        """
        return bool(self.call_app(after_s))

    def call_app(self, after_s: float = CALL_S) -> str:
        """And in which one? "": in none."""
        with self._heard.lock:
            lasting = dict(self._heard.lasting)
        now = self.clock()
        return next(
            (
                name
                for pid, (so_far, last) in lasting.items()
                if so_far >= RUNNING_FROM_S
                and now - last <= after_s
                and (name := self._name(pid)) in CALL_APPS
            ),
            "",
        )

    # from the main program, only for "frei" ([ohr] modus): () -> [MicrophoneUse] (on Windows:
    # windows_microphone_book)
    book: Callable[[], list[MicrophoneUse]] | None = None
    # programs that held the microphone already before "frei" began: mixers always do that, it says
    # nothing about the sentence
    always_open: frozenset = frozenset()

    def remember_microphone(self) -> None:
        """Who holds the microphone already now?

        Only an ordinary program that makes neither calls nor pages counts as a mixer. What comes
        from the Store is in the book under its identifier instead of its file name
        ("MSTeams_8wekyb3d8bbwe"): whether a call is behind it cannot be known then, so it always
        counts.
        """
        try:
            self.always_open = (
                frozenset(
                    use.program
                    for use in self.book()
                    if use.end is None
                    and not use.is_me
                    and use.program.endswith(".exe")
                    and use.program not in CALL_APPS | OPENS_FOR_OTHERS
                    and use.program not in self.browser
                )
                if self.book is not None
                else frozenset()
            )
        except Exception as error:
            self.error = repr(error)[:200]

    def microphone_of_others(
        self, start: float, end: float, wall_clock: Callable[[], float] = time.time
    ) -> str:
        """The other program that had the microphone open between start and end (clock): then what
        was said was probably meant for it. "": none, or Windows does not tell.
        """
        if self.book is None:
            return ""
        try:
            shift = wall_clock() - self.clock()  # Windows writes down times of day
            return next(
                (
                    use.program
                    for use in self.book()
                    if not use.is_me
                    and use.program not in self.always_open
                    and use.start <= end + shift
                    and (use.end is None or use.end >= start + shift)
                ),
                "",
            )
        except Exception as error:
            self.error = repr(error)[:200]
            return ""

    def had_microphone(
        self, process: str, after_s: float, wall_clock: Callable[[], float] = time.time
    ) -> bool | None:
        """Does this program have the microphone open, or did it in the last `after_s` seconds?

        An identifier from the Store can be any program. None: that cannot be relied on, because the
        book does not even have Morph itself as open although it is listening right now.
        """
        try:
            book = self.book() if self.book is not None else []
        except Exception as error:
            self.error = repr(error)[:200]
            return None
        if not any(use.is_me and use.end is None for use in book):
            return None
        return any(
            (
                use.program in (process.lower(), *OPENS_FOR_OTHERS)
                or not use.program.endswith(".exe")
            )
            and (use.end is None or use.end >= wall_clock() - after_s)
            for use in book
            if not use.is_me
        )

    def _name(self, pid: int) -> str:
        try:
            return (self.name_of(pid) or "").lower()
        except Exception:
            return ""

    def _what(self, audible: dict) -> tuple[str, str]:
        kind, program, own = "still", "", set(self.own_pids())
        for pid in audible:
            if pid in own or pid == 0:  # 0: the sounds of Windows itself
                continue
            if not (name := self._name(pid)):
                return "unbekannt", ""
            if (music := self._music(name)) == "ton":
                return "ton", name
            if kind != "titel":
                kind, program = music, name
        return kind, program

    def _music(self, name: str) -> str:
        """ "musik", "titel" (only by the title) or "ton"."""
        if name in MUSIC_APPS:
            return "musik"
        if name not in self.browser:
            return "ton"
        try:
            open_windows = [
                window
                for window in self.windows()
                if window.process.lower() == name and window.title.strip()
            ]
        except Exception:
            return "ton"
        # a second window could be the video
        if not open_windows or not all(is_music_page(window.title) for window in open_windows):
            return "ton"
        try:
            kinds = (
                {sounds_like_music(self.page_of(window)) for window in open_windows}
                if self.page_of is not None
                else {"titel"}
            )
        except Exception as error:
            self.error, kinds = repr(error)[:200], {"titel"}
        return next(kind for kind in ("ton", "titel", "musik") if kind in kinds)


@dataclass(frozen=True)
class MicrophoneUse:
    """A program and when it last opened and closed the microphone (Unix time).

    end None: it is still open. is_me: that is Morph itself.
    """

    program: str
    start: float
    end: float | None = None
    is_me: bool = False


def microphone_entry(name: str, start: int, end: int) -> MicrophoneUse | None:
    """An entry from the book of Windows.

    The times are tenths of microseconds since 1601, 0 as the end means: still open. For ordinary
    programs the whole path is there, with # instead of a slash, for those from the Store only the
    identifier ("Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe").
    """
    if not start:
        return None
    moment = lambda value: value / 1e7 - 11644473600  # noqa: E731
    return MicrophoneUse(
        re.split(r"[#\\/]", name)[-1].lower(),
        moment(start),
        None if not end or end < start else moment(end),
    )


def windows_microphone_book(own_paths: Iterable[str] = ()) -> list[MicrophoneUse]:
    """What is under "Privacy, Microphone, last used": Windows writes down per program when it
    opened and closed the microphone. own_paths: paths that are Morph itself
    (MicrophoneUse.is_me). Where and how it is written there is from memory; what it finds,
    "morph pruefen mikrofon" says.
    """
    import winreg

    place, found = (
        r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone",
        [],
    )
    me = {str(path).lower().replace("\\", "#") for path in own_paths}
    for branch in (place, place + r"\NonPackaged"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, branch) as branch_key:
                names = [
                    winreg.EnumKey(branch_key, i) for i in range(winreg.QueryInfoKey(branch_key)[0])
                ]
        except FileNotFoundError:
            continue
        for name in names:
            if name == "NonPackaged":
                continue
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{branch}\{name}") as branch_key:
                    use = microphone_entry(
                        name,
                        *(
                            int(winreg.QueryValueEx(branch_key, value_name)[0])
                            for value_name in ("LastUsedTimeStart", "LastUsedTimeStop")
                        ),
                    )
            except (OSError, TypeError, ValueError):  # a program that has never used it
                continue
            found += [replace(use, is_me=name.lower() in me)] if use is not None else []
    return found


class OthersQuieter:
    """As long as Morph has to talk into a video, the other programs are quieter, afterwards exactly
    as loud as before. Only what is playing something right now, never Morph itself and never a
    call: that is to be understood all the same. If the user has turned the volume meanwhile, it
    stays as the user wants it. Windows remembers the volume per program. So that no video stays
    quiet after a crash in the middle of a sentence, a file holds how loud it was until it is
    like that again.
    """

    # this much of it is left; and this long after its last word still, because perhaps the next
    # sentence comes at once
    DOWN_TO, HOLD_S = 0.3, 0.8
    STEPS, STEP_S = 5, 0.04

    def __init__(
        self,
        mixer: Callable[[], AbstractContextManager],
        name_of: Callable[[int], str],
        own_pids: Callable[[], Iterable[int]] = lambda: (),
        file: Path | None = None,
        report: Callable[[str], object] = lambda error: None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] = time.sleep,
    ) -> None:
        """mixer(): a context that gives (read, put) (on Windows: windows_volumes).

        read() -> {identifier: (process number, volume, is playing right now)}, put({identifier:
        volume}).
        """
        self.mixer, self.name_of, self.own_pids, self.file, self.report, self.clock, self.sleep = (
            mixer,
            name_of,
            own_pids,
            file,
            report,
            clock,
            sleep,
        )
        self._lock, self._on, self._off_at = threading.Lock(), False, -1e9
        self._thread: threading.Thread | None = None

    def __call__(self, on: bool) -> None:
        with self._lock:
            if self._on and not on:
                self._off_at = self.clock()
            self._on = on
            if on and self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True)
                self._thread.start()

    def heal(self) -> None:
        """At the start: did something stay quiet the last time?"""
        if self.file is not None and self.file.exists():
            threading.Thread(target=self._heal, daemon=True).start()

    def _heal(self) -> None:
        try:
            with self.mixer() as (read, put):
                self._catch_up(read, put)
        except Exception as error:
            self.report(repr(error)[:200])

    def _catch_up(self, read: Callable[[], dict], put: Callable[[dict], object]) -> None:
        pending, now = self._pending(), read()
        # the number of the process at the end of the identifier is a different one after a restart
        # of the program
        for old, (before, lowered) in list(pending.items()):
            if hits := [
                key
                for key in now
                if key == old or "|" in old and key.rpartition("|")[0] == old.rpartition("|")[0]
            ]:
                put({key: before for key in hits if abs(now[key][1] - lowered) < 0.02})
                del pending[old]
        self._remember(pending)

    def _pending(self) -> dict:
        if self.file is None:
            return {}
        try:
            return {
                key: (float(pair[0]), float(pair[1]))
                for key, pair in json.loads(self.file.read_text(encoding="utf-8")).items()
            }
        except (AttributeError, OSError, ValueError, TypeError, IndexError):
            return {}

    def _remember(self, pending: dict) -> None:
        if self.file is None:
            return
        with contextlib.suppress(OSError):
            if pending:
                self.file.write_text(json.dumps(pending), encoding="utf-8")
            else:
                self.file.unlink(missing_ok=True)

    def _run(self) -> None:
        try:
            with self.mixer() as (read, put):
                while self._once(read, put):
                    pass
        except Exception as error:  # then everything simply stays as it is
            self.report(repr(error)[:200])
            with self._lock:
                self._thread, self._on = None, False

    def _once(self, read: Callable[[], dict], put: Callable[[dict], object]) -> bool:
        """Lower, wait, raise again. True: meanwhile Morph is speaking again already."""
        if self._pending():
            self._catch_up(read, put)
        own, before = set(self.own_pids()), {}
        for identifier, (pid, volume, playing) in read().items():
            if (
                playing
                and volume > 0.02
                and pid
                and pid not in own
                and (self.name_of(pid) or "").lower() not in CALL_APPS
            ):
                before[identifier] = volume
        low = {key: volume * self.DOWN_TO for key, volume in before.items()}
        if before:
            # before the first touch
            self._remember(
                {**self._pending(), **{key: (volume, low[key]) for key, volume in before.items()}}
            )
        try:
            self._glide(put, before, low)
            while self._on or self.clock() - self._off_at < self.HOLD_S:
                self.sleep(0.05)
        finally:
            now = read() if before else {}
            back = {
                key: volume
                for key, volume in before.items()
                if key in now and abs(now[key][1] - low[key]) < 0.02
            }
            self._glide(put, {key: low[key] for key in back}, back)
            if before:
                self._remember(
                    {key: pair for key, pair in self._pending().items() if key not in before}
                )
        with self._lock:
            if not self._on:
                self._thread = None
            return self._on

    def _glide(self, put: Callable[[dict], object], from_values: dict, to_values: dict) -> None:
        for i in range(1, self.STEPS + 1) if to_values else ():
            put(
                {
                    key: from_values[key] + (to_values[key] - from_values[key]) * i / self.STEPS
                    for key in to_values
                }
            )
            self.sleep(self.STEP_S)


def windows_page(window: Any, seconds: float = 0.5) -> Page:
    """Address bar and tabs of this browser window, from the bar at the top and never from the page
    itself: the page does not decide what is there. If the time is not enough, it stays unknown.
    """
    from ..desktop.uia import _auto, type_of

    auto, end, address, path, tab, others = _auto(), time.monotonic() + seconds, "", "", "", []
    queue = [auto.ControlFromHandle(window.hwnd)]
    while queue:
        if time.monotonic() > end:
            return Page()
        control = queue.pop(0)
        kind, name = type_of(control), control.Name or ""
        if kind == "document":  # from here on the web page speaks
            continue
        if kind == "tabitem":
            if control.GetSelectionItemPattern().IsSelected:
                tab = name
            else:
                others.append(name)
            continue
        if kind in ("edit", "combobox") and ADDRESS_FIELD.search(normalized(name)):
            match = re.match(
                r"(?:https?://)?([\w.-]+)(?![^:/?#])(?::\d*)?([^?#]*)",
                str(control.GetValuePattern().Value or "").strip().lower(),
            )
            address, path = (
                (match[1].removeprefix("www.").rstrip("."), match[2]) if match else ("", "")
            )
            continue
        queue += control.GetChildren()
    # without tabs (a web page as a program of its own, another version of the browser) nothing is
    # certain
    return Page(address, tab, tuple(others), path) if tab else Page()


@functools.cache
def _interfaces() -> tuple:
    """What Windows offers for it, in the order of its methods."""
    import ctypes
    from ctypes import POINTER, c_float, c_int, c_uint
    from ctypes.wintypes import DWORD, LPWSTR

    from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

    # methods that nobody calls here: only their place in the row counts
    def empty(count: int, first: int = 0) -> list:
        return [COMMETHOD([], HRESULT, f"_leer{first + i}") for i in range(count)]

    class SessionControl(IUnknown):  # IAudioSessionControl2
        _iid_ = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int), "stand")),
            *empty(8),
            COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(LPWSTR), "id")),
            COMMETHOD(
                [], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(LPWSTR), "id")
            ),
            COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD), "pid")),
        ]

    class Meter(IUnknown):  # IAudioMeterInformation
        _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
        _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float), "pegel"))]

    class Volume(IUnknown):  # ISimpleAudioVolume
        _iid_ = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "SetMasterVolume",
                (["in"], c_float, "wert"),
                (["in"], ctypes.c_void_p, "wer"),
            ),
            COMMETHOD([], HRESULT, "GetMasterVolume", (["out"], POINTER(c_float), "wert")),
        ]

    class SessionList(IUnknown):  # IAudioSessionEnumerator
        _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int), "n")),
            COMMETHOD(
                [],
                HRESULT,
                "GetSession",
                (["in"], c_int, "i"),
                (["out"], POINTER(POINTER(IUnknown)), "s"),
            ),
        ]

    class SessionManager(IUnknown):  # IAudioSessionManager2
        _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
        _methods_ = [
            *empty(2),
            COMMETHOD(
                [], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(SessionList)), "l")
            ),
        ]

    class Properties(IUnknown):  # IPropertyStore
        _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
        _methods_ = [
            *empty(2),
            COMMETHOD(
                [],
                HRESULT,
                "GetValue",
                (["in"], ctypes.c_void_p, "was"),
                (["in"], ctypes.c_void_p, "wert"),
            ),
        ]

    class Device(IUnknown):  # IMMDevice
        _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "Activate",
                (["in"], POINTER(GUID), "iid"),
                (["in"], DWORD, "ctx"),
                (["in"], ctypes.c_void_p, "p"),
                (["out"], POINTER(POINTER(IUnknown)), "s"),
            ),
            COMMETHOD(
                [],
                HRESULT,
                "OpenPropertyStore",
                (["in"], DWORD, "zugriff"),
                (["out"], POINTER(POINTER(Properties)), "a"),
            ),
            COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(ctypes.c_void_p), "id")),
        ]

    class Devices(IUnknown):  # IMMDeviceCollection
        _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
        _methods_ = [
            COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "n")),
            COMMETHOD(
                [], HRESULT, "Item", (["in"], c_uint, "i"), (["out"], POINTER(POINTER(Device)), "g")
            ),
        ]

    class Enumerator(IUnknown):  # IMMDeviceEnumerator
        _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
        _methods_ = [
            COMMETHOD(
                [],
                HRESULT,
                "EnumAudioEndpoints",
                (["in"], c_int, "richtung"),
                (["in"], DWORD, "stand"),
                (["out"], POINTER(POINTER(Devices)), "g"),
            ),
            COMMETHOD(
                [],
                HRESULT,
                "GetDefaultAudioEndpoint",
                (["in"], c_int, "richtung"),
                (["in"], c_int, "rolle"),
                (["out"], POINTER(POINTER(Device)), "g"),
            ),
        ]

    return Enumerator, SessionManager, SessionControl, Meter, Volume


# What Windows knows about a device: PKEY_Device_FriendlyName, PKEY_Device_ContainerId,
# PKEY_AudioEndpoint_FormFactor
_NAME_KEY, _IDENTIFIER_KEY, _FORM_KEY = (
    ("a45c254e-df1c-4efd-8020-67d146a850e0", 14),
    ("8c7ed206-3f8a-4827-b3ab-ae9e1faefc6c", 2),
    ("1da5d803-d492-4edd-8c23-e0c0ffee7f0e", 0),
)


def _property(properties: Any, key: tuple[str, int]) -> Any:
    """One property from the IPropertyStore: text, number or identifier; None if Windows does not
    have it.
    """
    import ctypes

    # PROPERTYKEY
    key_bytes = (ctypes.c_ubyte * 20).from_buffer_copy(
        uuid.UUID(key[0]).bytes_le + key[1].to_bytes(4, "little")
    )
    # PROPVARIANT: the kind in the first two bytes, the value from the eighth on
    variant = (ctypes.c_ubyte * 24)()
    properties.GetValue(ctypes.byref(key_bytes), ctypes.byref(variant))
    try:
        kind, pointer = (
            int.from_bytes(bytes(variant[:2]), "little"),
            int.from_bytes(bytes(variant[8:16]), "little"),
        )
        if kind == 31 and pointer:  # VT_LPWSTR
            return ctypes.wstring_at(pointer)
        if kind == 72 and pointer:  # VT_CLSID
            return str(uuid.UUID(bytes_le=ctypes.string_at(pointer, 16)))
        return pointer & 0xFFFFFFFF if kind == 19 else None  # VT_UI4
    finally:
        clear = ctypes.WinDLL("ole32").PropVariantClear
        clear.argtypes, clear.restype = [ctypes.c_void_p], ctypes.c_long
        clear(ctypes.byref(variant))


def _describe(device: Any) -> Device:
    properties = device.OpenPropertyStore(0)  # only read
    return Device(
        str(_property(properties, _NAME_KEY) or ""),
        str(_property(properties, _IDENTIFIER_KEY) or ""),
        _property(properties, _FORM_KEY),
    )


def _id(device: Any) -> str:
    import ctypes

    pointer = device.GetId()
    try:
        return ctypes.wstring_at(pointer)
    finally:
        free = ctypes.WinDLL("ole32").CoTaskMemFree
        free.argtypes, free.restype = [ctypes.c_void_p], None
        free(pointer)


def _microphone(enumerator: Any, name: str) -> Device | None:
    """The device behind the name of the running recording (EnumAudioEndpoints 1: recording)."""
    devices = enumerator.EnumAudioEndpoints(1, 1)
    return find_microphone(
        name,
        [_describe(devices.Item(i)) for i in range(devices.GetCount())],
        _describe(enumerator.GetDefaultAudioEndpoint(1, 0)),
    )


@contextmanager
def _enumerator() -> Iterator[list]:
    import comtypes
    from comtypes import GUID

    enumerator = None
    comtypes.CoInitialize()
    try:
        enumerator = comtypes.CoCreateInstance(
            GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"),
            interface=_interfaces()[0],
            clsctx=comtypes.CLSCTX_ALL,
        )
        yield [enumerator]
    except BaseException as error:
        traceback.clear_frames(error.__traceback__)  # pointers are in there too
        raise
    finally:
        # all pointers away before COM ends in this thread: let go afterwards, Windows crashes
        enumerator = None
        comtypes.CoUninitialize()


def windows_headset(name: str) -> tuple[bool | None, Device | None, Device | None]:
    """For "Prüf dich": (same headset?, the microphone, the usual output), as Windows names them.

    name: under which the recording runs.
    """
    with _enumerator() as holder:
        microphone, output = (
            _microphone(holder[0], name),
            _describe(holder[0].GetDefaultAudioEndpoint(0, 0)),
        )
        holder.clear()
    return same_headset(microphone, output), microphone, output


class _Headset:
    """Which output devices are the headset that holds the microphone.

    Asks Windows only once per device, and for the microphone every few seconds.
    """

    def __init__(self, name: Callable[[], str]) -> None:
        self.name, self.asked_at = name, -1e9
        self.microphone: Device | None = None
        self.devices: dict[str, bool] = {}
        self.last: str | None = None

    def holds_microphone(self, enumerator: Any, device: Any) -> bool:
        try:
            now, name = time.monotonic(), self.name()
            if now - self.asked_at > ASK_DEVICE_EVERY_S or name != self.last:
                self.asked_at, self.last, self.devices = now, name, {}
                self.microphone = _microphone(enumerator, name)
            if (device_id := _id(device)) not in self.devices:
                self.devices[device_id] = same_headset(self.microphone, _describe(device)) is True
            return self.devices[device_id]
        except Exception as error:  # then its sound counts as if it came from a loudspeaker
            traceback.clear_frames(error.__traceback__)
            self.asked_at, self.microphone = time.monotonic(), None
            return False


@contextmanager
def windows_sessions(
    microphone: Callable[[], str] | None = None,
) -> Iterator[Callable[[], list[tuple]]]:
    """Gives a function that names all audio sessions of all output devices with process number and
    level. microphone: () -> the name under which the recording runs; then it is also told
    whether the sound is only in the headset with exactly this microphone.
    """
    import ctypes

    import comtypes

    _, SessionManager, SessionControl, Meter, _ = _interfaces()
    headset = _Headset(microphone) if microphone is not None else None
    with _enumerator() as holder:

        def read() -> list[tuple]:
            # output, and only what is plugged in
            found: list[tuple] = []
            devices = holder[0].EnumAudioEndpoints(0, 1)
            for i in range(devices.GetCount()):
                device = devices.Item(i)
                session_list, here = (
                    device.Activate(ctypes.byref(SessionManager._iid_), comtypes.CLSCTX_ALL, None)
                    .QueryInterface(SessionManager)
                    .GetSessionEnumerator(),
                    [],
                )
                for j in range(session_list.GetCount()):
                    session = session_list.GetSession(j)
                    level = session.QueryInterface(Meter).GetPeakValue()
                    if level >= AUDIBLE:
                        here.append(
                            (
                                int(session.QueryInterface(SessionControl).GetProcessId()),
                                float(level),
                            )
                        )
                found += (
                    here
                    if headset is None or not here
                    else [(*x, headset.holds_microphone(holder[0], device)) for x in here]
                )
            return found

        try:
            yield read
        finally:
            holder.clear()


@contextmanager
def windows_volumes() -> Iterator[tuple[Callable, Callable]]:
    """For OthersQuieter: (read, put) over all audio sessions.

    It holds no pointers in between: if a program ends while Morph is speaking, its entry is simply
    missing the next time.
    """
    import ctypes

    import comtypes

    _, SessionManager, SessionControl, _, Volume = _interfaces()
    with _enumerator() as holder:

        def all_sessions() -> Iterator[tuple]:
            devices = holder[0].EnumAudioEndpoints(0, 1)
            for i in range(devices.GetCount()):
                session_list = (
                    devices.Item(i)
                    .Activate(ctypes.byref(SessionManager._iid_), comtypes.CLSCTX_ALL, None)
                    .QueryInterface(SessionManager)
                    .GetSessionEnumerator()
                )
                for j in range(session_list.GetCount()):
                    session = session_list.GetSession(j)
                    control = session.QueryInterface(SessionControl)
                    yield (
                        control.GetSessionInstanceIdentifier() or "",
                        control,
                        session.QueryInterface(Volume),
                    )

        def read() -> dict[str, tuple[int, float, bool]]:
            # 1: AudioSessionStateActive
            return {
                identifier: (
                    int(control.GetProcessId()),
                    float(volume.GetMasterVolume()),
                    control.GetState() == 1,
                )
                for identifier, control, volume in all_sessions()
                if identifier
            }

        def put(volumes: dict[str, float]) -> None:
            for identifier, _, volume in all_sessions() if volumes else ():
                if identifier in volumes:
                    volume.SetMasterVolume(min(max(volumes[identifier], 0.0), 1.0), None)

        try:
            yield read, put
        finally:
            holder.clear()
