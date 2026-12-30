"""The steps of "check": each one tries a part of Morph on this PC and says how it went."""

from __future__ import annotations

import json
import sys
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..audio import voices
from ..common import configuration
from ..common import texts as textmodul
from ..common.texts import T, current_language, translate
from .api_keys import read_key
from .console import say
from .orchestrator import Morph

if TYPE_CHECKING:
    from ..audio.other_sounds import MicrophoneUse
    from ..common.configuration import Config

STEPS: tuple[str, ...] = (
    "system",
    "bild",
    "buehne",
    "mikrofon",
    "erkennung",
    "schluessel",
    "stimme",
    "uia",
    "probe",
    "rechner",
    "speicher",
    "selbst",
)
# English names of the steps ("check mic"); the German ones still work
STEPS_EN = {
    "system": "system",
    "bild": "screenshot",
    "buehne": "overlay",
    "mikrofon": "mic",
    "erkennung": "recognition",
    "schluessel": "key",
    "stimme": "voice",
    "uia": "uia",
    "probe": "probe",
    "rechner": "calculator",
    "speicher": "memory",
    "selbst": "self",
}
# further names that work as well
STEP_ALIASES = {"microphone": "mikrofon", "all": "alle", "alle": "alle"}


def step_id(name: str) -> str | None:
    """Turn the name of a step, German or English, into its id from STEPS (or "alle"); None if there
    is no such step.
    """
    name_low = str(name or "").strip().lower()
    if name_low in STEPS:
        return name_low
    found = STEP_ALIASES.get(name_low) or next(
        (step for step, english in STEPS_EN.items() if english == name_low), None
    )
    return found if found == "alle" or found in STEPS else None


def step_name(step: str) -> str:
    """The step in the language that is set, for headings and lists."""
    return STEPS_EN.get(step, step) if current_language() == "en" else step


# -- the ladder of checks -------------------------------------------------------------------------


def show_microphone_book(book: Callable[[], list[MicrophoneUse]]) -> None:
    """Show which programs have the microphone open right now and which had it last, by the book of
    Windows.

    See other_sounds.windows_microphone_book: look at it once while dictating into another program,
    once during a call, once at rest. If there is nothing useful in it, only this one rule falls
    away for "listen freely" (free_talk.decide_here), and more sentences go to Claude as a question.
    """

    def clock(moment: float) -> str:
        return time.strftime("%H:%M:%S", time.localtime(moment))

    try:
        entries = sorted(
            (usage for usage in book() if not usage.is_me),
            key=lambda usage: (usage.end is not None, -(usage.end or usage.start)),
        )
    except Exception as error:  # noqa: BLE001
        say(T("kon.p.mikro_buch_fehlt", fehler=type(error).__name__))
        return
    say(T("kon.p.mikro_buch" if entries else "kon.p.mikro_buch_leer"))
    for usage in entries[:8]:
        say(
            f"  {usage.program}: "
            + (
                T("kon.p.mikro_offen", von=clock(usage.start))
                if usage.end is None
                else T("kon.p.mikro_zuletzt", von=clock(usage.start), bis=clock(usage.end))
            )
        )


def check(config: Config, step: str) -> int:
    from ..desktop import windows

    if sys.platform != "win32":
        say(T("kon.p.nur_windows"))
        return 2
    windows.use_real_pixels()
    data = configuration.data_folder()
    if step == "system":
        import platform

        import mss

        say(
            T(
                "kon.p.system",
                version=platform.version(),
                python=platform.python_version(),
                admin=T("kon.p.admin_ja") if windows.is_admin() else T("kon.p.admin_nein"),
            )
        )
        with mss.mss() as screens:
            for i, monitor in enumerate(screens.monitors[1:]):
                from ..desktop.coordinates import ScreenView, image_tokens

                view = ScreenView.of(
                    monitor["left"],
                    monitor["top"],
                    monitor["width"],
                    monitor["height"],
                    max_tokens=image_tokens(config["gehirn"].get("bild_tokens", 1600)),
                )
                say(
                    T(
                        "kon.p.schirm",
                        i=i,
                        b=monitor["width"],
                        h=monitor["height"],
                        l=monitor["left"],
                        o=monitor["top"],
                        bb=view.image_width,
                        bh=view.image_height,
                    )
                )
        say(
            T(
                "kon.p.fenster",
                n=len(windows.all_windows()),
                titel=repr(windows.title_of(windows.user32.GetForegroundWindow())),
            )
        )
        say(
            T(
                "kon.p.taste",
                taste=config["tasten"]["sprechen"],
                gedrueckt=windows.is_pressed(config["tasten"]["sprechen"]),
            )
        )
        from ..self_checks.self_test import facts

        for name, value in facts(config):
            say(f"  {name}: {value}")
        return 0
    if step == "bild":
        from ..desktop.coordinates import image_tokens
        from ..desktop.eyes import Eyes

        eyes = Eyes(
            lambda: windows.all_windows(untitled=True),
            config.rules,
            windows.Hand("rctrl", "pause").cursor,
        )
        eyes.image_tokens = image_tokens(config["gehirn"].get("bild_tokens", 1600))
        eyes.follow_pointer()
        started = time.monotonic()
        jpeg, view = eyes.image()
        target = data / "probe_bild.jpg"
        target.write_bytes(jpeg)
        say(
            T(
                "kon.p.bild",
                b=view.image_width,
                h=view.image_height,
                kb=len(jpeg) // 1024,
                s=f"{time.monotonic() - started:.2f}",
                pfad=target,
            )
        )
        say(T("kon.p.bild_oeffnen"))
        from ..self_checks.self_test import Bench, is_black

        if is_black(Bench.pixels(jpeg)):
            say(T("kon.s.f.bild_schwarz", nr=(eyes.number or 0) + 1))
            return 1
        return 0
    if step == "buehne":
        from ..desktop.eyes import Eyes
        from ..overlay.stage import Stage

        stage = Stage()
        eyes = Eyes(
            lambda: windows.all_windows(untitled=True),
            config.rules,
            windows.Hand("rctrl", "pause").cursor,
        )
        eyes.follow_pointer()
        left, top, width, height = eyes.screen()
        stage.send({"art": "schirm", "links": left, "oben": top, "breite": width, "hoehe": height})
        say(T("kon.p.buehne"))
        time.sleep(4)
        stage.send({"art": "zustand", "zustand": "speaking", "wort": T("kon.p.buehne_wort")})
        stage.send(
            {
                "art": "zeichne",
                "formen": [
                    {
                        "form": "kreis",
                        "x": left + width // 2 - 160,
                        "y": top + height // 2 - 60,
                        "x2": left + width // 2 + 160,
                        "y2": top + height // 2 + 60,
                        "text": T("kon.p.buehne_hier"),
                    },
                    {
                        "form": "pfeil",
                        "x": left + 200,
                        "y": top + 200,
                        "x2": left + width // 2 - 170,
                        "y2": top + height // 2,
                    },
                ],
            }
        )
        time.sleep(4)
        jpeg, _ = eyes.image()
        (data / "probe_buehne.jpg").write_bytes(jpeg)
        say(T("kon.p.buehne_bild", pfad=data / "probe_buehne.jpg"))
        time.sleep(3)
        stage.send({"art": "wischen"})
        stage.send({"art": "zustand", "zustand": "idle", "wort": ""})
        time.sleep(1.5)
        stage.end()
        return 0
    if step == "selbst":
        from ..self_checks.self_test import at_the_console

        return at_the_console(Morph(config, typed_only=True))
    if step == "speicher":
        from ..self_checks.stress_test import run

        return run(config, windows, say, data)
    if step == "mikrofon":
        show_microphone_book(Morph._microphone_book)
        import numpy as np
        import sounddevice as sd

        from ..audio.hearing import remember_microphone, short_name

        mme = next((i for i, api in enumerate(sd.query_hostapis()) if api["name"] == "MME"), None)
        devices = [
            (i, info["name"])
            for i, info in enumerate(sd.query_devices())
            if info["max_input_channels"] > 0
            and info["hostapi"] == mme
            and "soundmapper" not in info["name"].lower()
        ]
        levels: dict[int, list[float]] = {i: [] for i, _ in devices}
        streams = []
        for i, name in devices:  # measure all microphones at the same time
            try:
                stream = sd.InputStream(
                    device=i,
                    channels=1,
                    samplerate=16000,
                    dtype="float32",
                    callback=lambda block, *_, i=i: levels[i].append(
                        float(np.sqrt((block**2).mean()))
                    ),
                )
                stream.start()
                streams.append(stream)
            except Exception as error:  # noqa: BLE001
                say(T("kon.p.mikro_zu", name=name, fehler=type(error).__name__))
        time.sleep(0.5)
        say(T("kon.p.mikro_sprechen"))
        for readings in levels.values():
            readings.clear()
        time.sleep(5)
        for stream in streams:
            stream.stop()
            stream.close()
        values = sorted(
            (
                (float(np.percentile(levels[i], 90)) if levels[i] else 0.0, name)
                for i, name in devices
            ),
            reverse=True,
        )
        for loud, name in values:
            say(f"  {loud:.4f}  {name}")
        loud, name = values[0] if values else (0.0, "")
        if loud < 0.006:
            say(T("kon.p.mikro_still"))
            return 1
        short = short_name(name)
        if remember_microphone(configuration.ROOT / "einstellungen.toml", short):
            say(T("kon.p.mikro_eingetragen", name=name, kurz=short))
        else:
            say(T("kon.p.mikro_eintragen", name=name, kurz=short))
        return 0
    if step == "erkennung":
        import sounddevice as sd

        from ..audio.hearing import Ear, load_recogniser, transcribe

        started = time.monotonic()
        model, how = load_recogniser(
            config["ohr"]["modell"],
            lambda sentence: say(translate(sentence)),
            config["ohr"].get("modell_cpu", "small"),
            configuration.language(config),
        )
        device = None
        if config["ohr"]["mikrofon"]:
            device = next(
                (
                    i
                    for i, info in enumerate(sd.query_devices())
                    if info["max_input_channels"] > 0
                    and config["ohr"]["mikrofon"].lower() in info["name"].lower()
                ),
                None,
            )
        say(T("kon.p.geladen", s=f"{time.monotonic() - started:.1f}", wie=translate(how)))
        sentence = (
            "Morph, open the calculator and compute twelve times twelve."
            if configuration.language(config) == "en"
            else "Morph, öffne den Rechner und rechne zwölf mal zwölf."
        )
        input(T("kon.p.enter_sagen", satz=sentence))
        say(T("kon.p.aufnahme"))
        sound = sd.rec(96000, samplerate=16000, channels=1, dtype="float32", device=device)
        sd.wait()
        say(T("kon.p.aufnahme_fertig"))
        started = time.monotonic()
        words = Ear.PROMPT_PER_LANGUAGE[configuration.language(config)]
        text = transcribe(model, sound[:, 0], configuration.language(config), words)
        say(T("kon.p.erkannt", s=f"{time.monotonic() - started:.2f}", text=repr(text)))
        # the same again with the question for the language: it may hardly cost anything
        if "Grafikkarte" in how:
            from ..audio.spoken_language import SpokenLanguage

            with_question = SpokenLanguage(lambda kind, **more: say(f"  {more}"))
            started = time.monotonic()
            text = with_question.transcribe(
                model, sound[:, 0], configuration.language(config), words
            )
            say(T("kon.p.erkannt_sprache", s=f"{time.monotonic() - started:.2f}", text=repr(text)))
        # how: German from hearing.load_recogniser
        if "Prozessor" in how and config["ohr"].get("modell_cpu", "small") != "large-v3-turbo":
            from faster_whisper import WhisperModel

            say(T("kon.p.gross_vergleich"))
            large = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
            started = time.monotonic()
            large_text = transcribe(large, sound[:, 0], configuration.language(config), words)
            large_s = time.monotonic() - started
            say(T("kon.p.gross_erkannt", s=f"{large_s:.2f}", text=repr(large_text)))
            from ..audio.hearing import CPU_TOO_SLOW_S

            # 12 to 20 s per sentence on the laptop: do not even offer it
            if large_s > CPU_TOO_SLOW_S:
                say(T("kon.p.gross_zu_langsam", s=f"{CPU_TOO_SLOW_S:.0f}"))
            elif input(T("kon.p.gross_frage")).strip().lower()[:1] in ("j", "y"):
                configuration.save_value(
                    configuration.ROOT / "einstellungen.toml", "ohr", "modell_cpu", "large-v3-turbo"
                )
                say(T("kon.p.eingetragen"))
        return 0
    if step == "stimme":
        from ..audio.voice import CharacterCounter, Voice, download_piper, piper_speaks

        name = config["mund"].get("piper", "de_DE-thorsten-high")
        language = configuration.language(config)
        voice_model = None
        try:
            # Piper only in its own language (de_DE-... only in German)
            if not name or not piper_speaks(name, language):
                say(T("kon.p.piper_keine", sprache=language, name=name))
            else:
                import piper  # noqa: F401

                voice_model = download_piper(
                    name, data / "piper", lambda sentence: say(translate(sentence))
                )
        except ImportError:
            say(T("kon.p.piper_fehlt"))
        except Exception as error:  # noqa: BLE001
            say(T("kon.p.piper_kaputt", fehler=f"{type(error).__name__}: {str(error)[:120]}"))
        voice = Voice(
            config["mund"]["stimme"],
            read_key("google"),
            CharacterCounter(data / "zeichen.json", config["mund"]["zeichen_je_monat"]),
            piper_model=voice_model,
            language=current_language,
        )
        voices.connect(voice, config)
        samples = {
            "de": "Guten Abend. So klinge ich jetzt. Zwölf mal zwölf ist "
            "hundertvierundvierzig. Der Commit ist auf GitHub, und Claude Code ist im neuen "
            "Tab offen.",
            "en": "Good evening. This is how I sound now. Twelve times twelve is one hundred and "
            "forty-four.",
        }
        # first the one that is set, then the one in which it answers a whole sentence of the other
        # language
        for spoken in sorted(samples, key=lambda spoken: spoken != language):
            with textmodul.in_language(spoken):
                say(T("kon.p.stimme", name=voice.shown_name()))
                voice.say(samples[spoken])
        time.sleep(1)
        while voice.speaking.is_set():
            time.sleep(0.1)
        return 0
    if step == "schluessel":
        import anthropic

        key = read_key("anthropic")
        if not key and config["gehirn"].get("weg", "api") in ("abo", "lokal"):
            say(T("kon.p.kein_schluessel_noetig", weg=config["gehirn"]["weg"]))
            return 0
        if not key:
            say(T("kon.p.kein_schluessel"))
            return 1
        # costs nothing
        models = [model.id for model in anthropic.Anthropic(api_key=key).models.list()]
        say(
            T(
                "kon.p.schluessel_gilt",
                n=len(models),
                modell=config["gehirn"]["modell"],
                da=T("kon.p.dabei") if config["gehirn"]["modell"] in models else T("kon.p.fehlt"),
            )
        )
        say(
            T(
                "kon.p.google",
                wert=T("kon.p.google_da") if read_key("google") else T("kon.p.google_keiner"),
            )
        )
        return 0
    if step == "uia":
        from ..desktop import uia

        say(T("kon.p.uia"))
        time.sleep(5)
        x, y = windows.Hand("rctrl", "pause").cursor()
        say(T("kon.p.unter_zeiger", lage=uia.target_at(x, y)))
        say(T("kon.p.im_fokus", lage=uia.target_in_focus()))
        return 0
    if step == "probe":
        import anthropic

        from ..desktop.eyes import Eyes
        from ..tools.results import image_block
        from ..tools.tool_list import ALL_TOOLS

        eyes = Eyes(
            lambda: windows.all_windows(untitled=True),
            config.rules,
            windows.Hand("rctrl", "pause").cursor,
        )
        eyes.follow_pointer()
        jpeg, _ = eyes.image()
        client = anthropic.Anthropic(api_key=read_key("anthropic"))
        started = time.monotonic()
        response = client.beta.messages.create(
            model=config["gehirn"]["modell"],
            max_tokens=2000,
            tools=ALL_TOOLS,
            output_config={"effort": "low"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        image_block(jpeg),
                        {
                            "type": "text",
                            "text": "Probe für das Programm: Nichts davon wird ausgeführt, die "
                            "Aufrufe werden nur aufgeschrieben. "
                            "Rufe in einer einzigen Antwort jedes Werkzeug zur "
                            "Bildschirmsteuerung genau einmal auf: Bildschirmfoto, "
                            "Zeigerposition, Maus bewegen, Linksklick mit gehaltener "
                            "Umschalttaste, Rechtsklick, Mittelklick, Doppelklick, "
                            "Dreifachklick, Ziehen von links oben zur Mitte, nach unten rollen, "
                            "Text 'test' tippen, Taste Escape, "
                            "Umschalttaste 0.1 Sekunden halten, 0.1 Sekunden warten, Zoom auf die "
                            "linke obere Ecke, Maustaste "
                            "drücken und wieder loslassen.",
                        },
                    ],
                }
            ],
        )
        blocks = [block.model_dump(exclude_none=True) for block in response.content]
        (data / "probe_antwort.json").write_text(
            json.dumps(blocks, indent=1, ensure_ascii=False), encoding="utf-8"
        )
        say(
            T(
                "kon.p.probe",
                s=f"{time.monotonic() - started:.1f}",
                grund=response.stop_reason,
                modell=response.model,
            )
        )
        for block in blocks:
            if block.get("type") == "tool_use":
                say(
                    T(
                        "kon.p.werkzeug",
                        name=repr(block["name"]),
                        toolset=repr(block.get("toolset_name")),
                        eingabe=json.dumps(block.get("input"), ensure_ascii=False),
                    )
                )
        say(T("kon.p.ganze_antwort", pfad=data / "probe_antwort.json"))
        return 0
    if step == "rechner":
        morph = Morph(config, typed_only=True)
        morph.report_screen()
        threading.Thread(target=morph.watch_keys, daemon=True).start()
        threading.Thread(target=morph.read_console, daemon=True).start()
        say(T("kon.p.rechner_karte"))
        started = time.monotonic()
        morph.take_sentence(T("kon.p.rechner_satz"), True)
        while morph.is_busy():
            time.sleep(0.2)
        say(
            T(
                "kon.p.gesamtzeit",
                s=f"{time.monotonic() - started:.1f}",
                pfad=configuration.data_folder(),
            )
        )
        time.sleep(4)
        morph.reflex_card.close()
        if morph.tools.card_window is not None:
            morph.tools.card_window.end()
        morph.stage.end()
        return 0
    say(T("kon.p.unbekannt", stufen=", ".join(step_name(every) for every in STEPS)))
    return 2
