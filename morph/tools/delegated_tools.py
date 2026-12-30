"""Tools whose work is done in modules of their own. Here they are only called."""

from __future__ import annotations

from typing import Any

from ..audio.language_choice import as_in_text
from ..brain import own_manual
from ..common import settings_catalog
from ..common.configuration import SECOND_ACCOUNT
from ..desktop import phone_calls
from ..desktop.sequence import StepSequence, Stuck
from ..overlay.sticky_notes import NoteError
from ..safety.gatekeeper import ALLOWED, check
from ..safety.routine_permission import OPEN_S, PlanError
from .errors import Stopped, WrongInput
from .results import Answer, image_block
from .tool_list import FIXED_SETTINGS, NAMING, SETTING_WAYS


class DelegatedTools:
    """Passes tool calls on to the module that does the work."""

    def _w_folge(self, schritte: list, fuer: list | None = None, fenster: str = "") -> Answer:
        """Several steps at once (sequence.py).

        If it gets stuck, that is no error in the sense of the interface: no image would come with
        an error.
        """
        text, good = StepSequence(self).run(schritte, fuer, fenster)
        if not good:
            self._stuck = (self.brain.reply_number(), self.clock())
        return self._with_magnified(text), True

    def _w_anleitung(self, abschnitte: list) -> Answer:
        text = own_manual.read([str(section).strip() for section in abschnitte])
        if not text:
            raise WrongInput(
                "Diese Überschrift gibt es nicht. Es gibt: " + "; ".join(own_manual.sections())
            )
        return text, False

    def _w_nachlesen(self, frage: str, programm: str = "") -> Answer:
        if self.features.web_lookup is None:
            raise WrongInput("Nachlesen ist ausgeschaltet.")
        return self.features.web_lookup.read(frage, programm), False

    def _w_papier(
        self, quelle: str = "", teil: int = 0, suche: str = "", seite: int = 0, abbildung: str = ""
    ) -> Answer:
        if self.features.papers is None:
            raise WrongInput("Papers lesen ist ausgeschaltet.")
        return self.features.papers.read(quelle, teil, suche, seite, abbildung), False

    def _w_zuschauen(self, tu: str, **angaben: Any) -> Answer:
        """Watch in the background while the user does something else (watching.py).

        Never holds up the task.
        """
        if self.features.watcher is None:
            raise WrongInput("Zuschauen ist in den Einstellungen ausgeschaltet.")
        # a connected chat gets neither earlier pictures nor a task for later
        if self.card_policy.from_chat():
            raise WrongInput(
                "Zuschauen gibt es nur für den Nutzer selbst, nicht für einen verbundenen Chat."
            )
        return self.features.watcher.do(self, tu, **angaben), False

    def _w_anruf(self, was: str, wen: str = "", programm: str = "") -> Answer:
        if was in ("anrufen", "video") and not wen.strip():
            raise WrongInput("wen angeben: der Name, wie der Nutzer ihn sagt")
        try:
            text, good = phone_calls.for_claude(self, was, wen.strip(), programm)
        except Stuck as stuck:
            text, good = f"Nicht getan: {stuck}", False
        if not good:
            self._stuck = (self.brain.reply_number(), self.clock())
        return text, True

    def _w_markierung(self) -> Answer:
        if check("markierung", {}, self.hands.front_target(), self.rules).kind != ALLOWED:
            raise WrongInput("Dieses Fenster ist gesperrt")
        self.hands.wait_until_key_is_up()
        return self.hands.selected_text()[:20000] or "Nichts markiert.", False

    def _w_dokument(self, suche: str = "", teil: int = 0) -> Answer:
        return self.document.read(suche, teil)

    def _w_text_aendern(
        self, zeilen_weg: list | None = None, ersetzen: list | None = None, zurueck: bool = False
    ) -> Answer:
        return (
            self.text_changes.undo()
            if zurueck
            else self.text_changes.change(zeilen_weg or [], ersetzen or [])
        ), True

    def _w_austausch(
        self,
        zusammen: bool | None = None,
        zurueck: int = 0,
        erklaeren: bool | None = None,
        satz: str = "",
    ) -> Answer:
        """Build together, say what and why at every step, and take back the last steps
        (building_together.py).
        """
        if self.features.building_together is None:
            raise WrongInput("Das Werkzeug ist ausgeschaltet.")
        if erklaeren is not None:
            self.features.building_together.explaining = erklaeren
        if satz.strip() and not zurueck:
            self.features.building_together.say(satz)
        if zusammen is not None:
            self.features.building_together.switch(zusammen)
        if zurueck:
            return self.features.building_together.steps.undo(zurueck)
        return (
            "OK. Sie bauen jetzt zusammen: gleich mit dem ersten Schritt beginnen."
            if zusammen
            else "OK",
            False,
        )

    def _w_vorschlag(self, was: str, frage: str) -> Answer:
        """Offer something Morph can do, after the task (offers.py)."""
        return (
            self.features.suggestions.report(was, frage)
            if self.features.suggestions is not None
            else "OK"
        ), False

    def _w_dateien(
        self,
        ort: str = "",
        ordnen: list | None = None,
        umbenennen: list | None = None,
        zurueck: bool = False,
        fertig: bool = False,
        weg: list | None = None,
        still: bool = False,
        schreiben: dict | None = None,
    ) -> Answer:
        try:
            # no new image: what happened is described more exactly in the result
            return self.files.run(ort, ordnen, umbenennen, zurueck, weg, still, schreiben), False
        except Stopped:  # a half tidied desktop can be brought back right afterwards as well
            self.deeds.remember(
                "dateien",
                {
                    "ordnen": ordnen,
                    "umbenennen": umbenennen,
                    "weg": weg,
                    "zurueck": zurueck,
                    "schreiben": schreiben,
                },
                "",
                self._wording(),
            )
            raise

    def _w_vorlesen(self, text: str) -> Answer:
        # if it is on the screen, the reading bar goes along
        follow = self.reading_bar.accompany(text)
        # they want to hear that, also next to a video (voice.py)
        with as_in_text(text), self.speech.meant_as("antwort"):
            self.voice.say(text, **({"show": follow} if follow else {}))
        return "OK", False

    def _w_einstellung(self, was: str, wert: str = "", name: str = "", neu: str = "") -> Answer:
        """Change model, way or account, as with the fixed commands.

        On the API the cost limits apply afterwards, on the subscription they do not. was = befehl:
        every fixed sentence there is, so that the user never has to repeat one.
        """
        if was in SETTING_WAYS:
            if self.features.self_adjusting is None:
                raise WrongInput("Das geht hier nicht")
            try:
                return self.features.self_adjusting.from_claude(
                    was, str(name or ""), str(neu or "")
                ), False
            except ValueError as setting:
                raise WrongInput(str(setting)) from None
        if was == "befehl":
            if self.brain.change_setting is None:
                raise WrongInput("Das geht hier nicht")
            if not (sentence := " ".join(str(name or wert or "").split())[:400]):
                raise WrongInput("befehl braucht in name den festen Satz")
            return self.brain.change_setting(was, sentence), False
        if was == "einzeln":
            if (setting := settings_catalog.find(name)) is None:
                raise WrongInput(
                    f"Eine Einstellung «{str(name)[:60]}» gibt es nicht. Es gibt: "
                    + ", ".join(
                        setting.name[0] for setting in settings_catalog.without_sentence(True)
                    )
                )
            if self.brain.change_setting is None:
                raise WrongInput("Das geht hier nicht")
            try:
                return self.brain.change_setting(
                    was, (setting, settings_catalog.parse_value(setting, neu))
                ), False
            except settings_catalog.InvalidValueError as wrong:
                raise WrongInput(
                    f"{setting.name[0]}: {wrong}"
                    + (
                        " Möglich: " + ", ".join(value.name[0] for value in setting.choices)
                        if setting.choices
                        else ""
                    )
                ) from None
        allowed = {
            "modell": ("opus", "sonnet", "haiku"),
            "weg": ("abo", "api", "lokal"),
            "konto": ("privat", SECOND_ACCOUNT),
            "satz": (*FIXED_SETTINGS, *NAMING),
        }
        if wert not in allowed[was]:
            raise WrongInput(
                f"modell: opus, sonnet oder haiku; weg: abo, api oder lokal; konto: privat oder "
                f"{SECOND_ACCOUNT}; satz: einer der festen Sätze"
            )
        if self.brain.change_setting is None:
            raise WrongInput("Umstellen geht hier nicht")
        if was in ("modell", "weg"):
            # before switching: a switch that only half succeeded turns the countdown off as well
            self.switched_model = True
        if wert in NAMING:
            from ..language.understanding import understand

            if (
                not (name := " ".join(str(name or "").split())[:40])
                or understand(f"{wert} {name}").kind != "name"
            ):
                raise WrongInput(f"«{wert}» braucht in name den Namen, ein bis drei Wörter")
            wert = f"{wert} {name}"
        # the main program shows it to the user (Morph.claude_changes)
        return self.brain.change_setting(was, wert), False

    def _w_noch_aus(self, was: str, will: str = "tun") -> Answer:
        """The user wants something that exists and is still switched off (experiments.py)."""
        if self.features.not_yet_on is None:
            raise WrongInput("Das geht hier nicht")
        try:
            return self.features.not_yet_on.from_claude(was, will), False
        except ValueError as error:
            raise WrongInput(str(error)) from None

    def _w_schwarm(
        self,
        auftrag: str,
        teile: list | tuple = (),
        helfer: int | None = None,
        behalten: bool = False,
    ) -> Answer:
        if helfer is not None and not 1 <= helfer <= 8:
            raise WrongInput("helfer: 1 bis 8")
        if any(not str(part["auftrag"]).strip() for part in teile):
            raise WrongInput("teile: Jeder Teil braucht einen auftrag")
        if not auftrag.strip():
            raise WrongInput("auftrag ist leer")
        if self.brain.run_helpers is None:
            raise WrongInput(
                "Den Schwarm gibt es hier nicht. Mit den Bildschirm-Werkzeugen arbeiten."
            )
        try:
            with self._outside_time():
                text = self.brain.run_helpers(
                    auftrag.strip(),
                    helfer or len(teile) or 4,
                    parts=list(teile),
                    keep_open=behalten,
                )
        finally:
            # the user may use the mouse while the helpers work: that is no takeover
            self.hands.release()
        self.raise_if_interrupted()
        return text, False

    def _w_merkzettel(
        self,
        name: str,
        titel: str | None = None,
        eintraege: list | None = None,
        dazu: list = (),
        haken: list = (),
        offen: list = (),
        streiche: list = (),
        art: str | None = None,
        weg: bool = False,
        zurueck: bool = False,
        fertig: bool = False,
    ) -> Answer:
        if self.features.notes is None:
            raise WrongInput("Merkzettel gibt es hier nicht")
        try:
            if weg:
                self.features.notes.put_away(name)
                return "OK, der Merkzettel ist weg. Mit zurueck: true kommt er wieder.", False
            if zurueck:
                found = self.features.notes.find(name, put_away=True)
                # never just any one
                if (
                    found is None
                    and name.strip().lower() not in ("", "letzter", "zettel", "merkzettel")
                    and self.features.notes.old
                ):
                    put_away = dict.fromkeys(note["name"] for note in self.features.notes.old[::-1])
                    raise WrongInput(
                        f"Weggelegt ist kein '{name[:40]}', nur: {', '.join(put_away)}. "
                        'name "letzter" holt den zuletzt weggelegten.'
                    )
                name = self.features.notes.bring_back(found)
            else:
                self.features.notes.write(name, titel, eintraege, dazu, haken, offen, streiche, art)
        except NoteError as error:
            raise WrongInput(str(error)) from None
        return f"OK. {self.features.notes.text(name)}", False

    def _w_addon(self, tu: str, fertig: bool = False, **mehr: Any) -> Answer:
        if self.features.addons is None:
            raise WrongInput("Die Add-ons sind ausgeschaltet (Einstellungen, Experimente).")
        try:
            text = self.features.addons.do(tu, **mehr)
        except ValueError as error:
            raise WrongInput(str(error)) from error
        self.succeeded = text.startswith("OK")
        return text, False  # no new image: an add-on is never on one

    def _w_ordner(
        self, suche: str = "", datei: str = "", seite: int = 0, tu: str = "", name: str = ""
    ) -> Answer:
        from ..content.documents import FolderError

        if tu:
            if self.brain.use_folder is None:
                raise WrongInput("Ordner laden geht hier nicht")
            text = self.brain.use_folder(tu, " ".join(str(name or "").split()))
            if (
                not (suche.strip() or datei)
                or self.features.folder is None
                or not self.features.folder.is_open
                or tu != "laden"
                or not text.startswith("OK")
            ):
                return text, False
        if self.features.folder is None or not self.features.folder.is_open:
            raise WrongInput(
                "Es ist kein Ordner geladen. Will der Nutzer etwas aus einem wissen, laden Sie "
                "ihn selbst: tu: laden, mit seinem Namen in name."
            )
        self.features.folder.was_looked_up = True
        try:
            if datei:
                text, image = self.features.folder.page(datei, seite or 1)
                return (
                    [{"type": "text", "text": text}, image_block(image)] if image else text
                ), False
            return (
                self.features.folder.search_result(suche)
                if suche.strip()
                else self.features.folder.overview()
            ), False
        except FolderError as error:
            raise WrongInput(str(error)) from None

    def _w_ablauf(
        self,
        name: str,
        titel: str = "",
        wofuer: str = "",
        schritte: list = (),
        angaben: list = (),
        zeige: bool = False,
        regeln: list | None = None,
    ) -> Answer:
        from ..tasks.learned_routines import RoutineError

        if self.features.routines is None:
            raise WrongInput("Abläufe gibt es hier nicht")
        if regeln is not None:
            return self._propose_rules(regeln), False
        if zeige or not schritte:
            routine = self.features.routines.find(name)
            if routine is None:
                raise WrongInput(
                    f"Einen Ablauf '{name[:60]}' gibt es nicht. Gelernt sind: "
                    f"{', '.join(self.features.routines.entries) or 'keine'}"
                )
            self.features.routines.count_run(routine["name"])
            return self.features.routines.instructions(routine), False
        if not self.task.teaches_routine:
            raise WrongInput(
                "Speichern geht nur, wenn der Nutzer es verlangt, in welchen Worten auch immer. "
                'Will er es Ihnen vormachen: `einstellung`, was = befehl, name "Schau zu: <wie er '
                'es nennt>". Sollen Sie sich merken, was eben geschah: '
                'ebenso, name "Merk dir das als Ablauf <wie er es nennt>".'
            )
        # the name comes from the user. If they named none, Claude's name does not overwrite an
        # existing one
        try:
            fixed = isinstance(self.task.teaches_routine, str)
            routine = self.features.routines.store(
                self.task.teaches_routine if fixed else name,
                titel,
                wofuer,
                schritte,
                angaben,
                may_replace=fixed,
                confirm=self._show_routine,
            )
        except RoutineError as error:
            raise WrongInput(str(error)) from None
        self.log.write(
            "ablauf_gelernt", schritte=len(routine["schritte"]), angaben=len(routine["angaben"])
        )
        return (
            f"OK, gelernt: '{routine['name']}' mit {len(routine['schritte'])} Schritten. Die "
            f"Tafel zeigt sie dem Nutzer.",
            False,
        )

    def _w_reflex(self, **angaben: Any) -> Answer:
        from ..reflex.reflexes import ReflexError, ReflexTool

        if self.features.reflexes is None:
            raise WrongInput(
                "Reflexe sind ausgeschaltet. Einschalten kann sie der Nutzer in den Einstellungen "
                "unter Experimente."
            )
        if not self.task.may_use_reflexes():
            raise WrongInput(
                "Reflexe laufen nur in einem Auftrag, der sicher vom Nutzer selbst kommt."
            )
        if angaben["tu"] in ("ueben", "laufen"):
            self._wait_for_mouse()
        try:
            # practising and playing take a while: that does not count towards the time Claude has
            # for a task
            with self._outside_time():
                text = ReflexTool(self, self.features.reflexes).do(**angaben)
            return text, angaben["tu"] in ("ueben", "laufen")
        except ReflexError as error:
            raise WrongInput(str(error)) from None

    def _propose_rules(self, rules: list) -> str:
        """Claude proposes what goes ahead without a card after the yes.

        The user reads it in the words of the program before hearing it; if the board does not work,
        there are no rules. Only before the start: afterwards a text on the screen might want to
        extend them.
        """
        from ..common.texts import T

        if self.task.plan is None:
            raise WrongInput(
                "Regeln gibt es nur, solange ein Ablauf vor dem Start besprochen wird. Jetzt "
                "gilt, was der Nutzer bejaht hat; für alles andere zeigt das Programm eine Karte."
            )
        try:
            sentences = self.task.plan.propose(rules)
        except PlanError as error:
            self.wipe_passing()  # otherwise the rules from before would still be on the board
            raise WrongInput(str(error)) from None
        try:
            self._w_zeichne(
                [
                    {
                        "form": "tafel",
                        "text": T("plan.tafel", name=self.task.plan.routine["titel"])[:60],
                    },
                    {
                        "form": "liste",
                        "art": "punkte",
                        "eintraege": [*sentences, T("plan.tafel_rest")]
                        if sentences
                        else [T("plan.tafel_nichts")],
                    },
                ],
                vorher_wischen=True,
                dauer_s=OPEN_S,
                wo="mitte",
            )
        except Exception as error:  # noqa: BLE001 - whatever failed, nothing holds that the user has not seen
            self.task.plan.rules = None
            self.log.write("plan_zeigen", grund=repr(error)[:200])
            raise WrongInput(
                f"Die Regeln liessen sich dem Nutzer nicht zeigen ({str(error)[:120]}). Neues "
                f"Bild machen, dann nochmals."
            ) from None
        return (
            f"OK, vorgeschlagen, der Nutzer hat noch nicht Ja gesagt. Das Programm sagt nach "
            f"Ihnen selbst: «{self.task.plan.announcement()}» Das nicht wiederholen. Erzählen Sie "
            f"jetzt "
            "als Schlussantwort den Plan in wenigen kurzen Sätzen, ohne eine Frage: Mit einer "
            "Frage gilt er noch nicht, dann kann der Nutzer nicht Ja sagen."
        )

    def _show_routine(self, routine: dict) -> None:
        """Before saving, show the user every step, so that they can object.

        Long ones are shortened, and the title says so. If the board does not work, nothing is
        saved.
        """
        from ..common.texts import T

        count = len(routine["schritte"])
        columns = 1 if count <= 12 else 2 if count <= 24 else 3  # a list holds twelve at most
        per_column = -(-count // columns)
        for width in (100, 70, 40):  # as detailed as is still readable
            lines = [
                ("" if columns == 1 else f"{i}. ") + step
                for i, step in enumerate(routine["schritte"], 1)
            ]
            shortened = any(len(line) > width for line in lines)
            lines = [line if len(line) <= width else line[: width - 1] + "…" for line in lines]
            header = T("ablauf.tafel_kurz" if shortened else "ablauf.tafel", name=routine["titel"])[
                :60
            ]
            lists = [
                {
                    "form": "liste",
                    "art": "zahlen" if columns == 1 else "punkte",
                    "eintraege": lines[i : i + per_column],
                }
                for i in range(0, count, per_column)
            ]
            try:
                self._w_zeichne(
                    [{"form": "tafel", "text": header}, *lists],
                    vorher_wischen=True,
                    dauer_s=max(90, 8 * count),
                    wo="mitte",
                )
                return
            except Exception as error:  # noqa: BLE001 - tried again, shorter; the last one is logged
                reason = error
        self.log.write("ablauf_zeigen", grund=repr(reason)[:200])
        raise WrongInput(
            f"Die Schritte liessen sich dem Nutzer nicht zeigen, darum ist nichts gespeichert "
            f"({str(reason)[:120]}). Neues Bild machen oder kürzer zusammenfassen, dann nochmals."
        )

    def _w_stand(
        self,
        offen: list,
        erledigt: list,
        wartet: list = (),
        annahmen: list = (),
        fertig: bool = False,
        fragen: list = (),
        titel: str = "",
    ) -> Answer:
        # here the user goes the way at their own pace: steps to tick off, an announcement and a
        # round of checks would be in their way
        if self.guide.only_shows and not (
            self.features.long_task is not None and self.features.long_task.is_really_long
        ):
            return "OK. Beim Führen braucht es `stand` nicht, weiter mit `fuehre`.", False
        if self.features.notes is not None:
            # if Morph is working through a note, it gets its ticks now
            self.features.notes.progress(offen, erledigt, wartet, title=titel)
        # a learned routine or a chat: the step can be seen, nobody has to keep at it here
        if self.features.long_task is None or not self.features.long_task.takes_progress:
            self.activity.plan(offen, erledigt, wartet)
            return "OK, einfach weitermachen.", False
        check_first = fertig and self.features.long_task.should_check(offen, erledigt, wartet)
        text = self.features.long_task.report(
            offen, erledigt, wartet, annahmen, fertig and not check_first, fragen, titel
        )
        if not check_first:
            return text, False
        return [
            {
                "type": "text",
                "text": "Notiert, aber noch nicht schliessen: Sehen Sie jetzt am Ergebnis selbst "
                "nach, ob jeder Schritt wirklich stimmt (öffnen, lesen, zählen). Fehlt "
                "etwas, holen "
                "Sie es nach. Danach `stand` mit fertig: true und ein, zwei Sätze, was "
                "herausgekommen ist und was nicht.",
            },
            image_block(self.new_image()),
        ], False
