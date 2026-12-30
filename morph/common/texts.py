"""What Morph says and shows, in German and English. The basis is [ohr] sprache
(configuration.language); if the user speaks a whole sentence in the other language, that one counts
for this task (language_choice.py). current_language() says what counts right now, and everybody
asks only there: sentences (T), voice (voice.py), the language of the answer for Claude (hirn).
Otherwise what the user hears, reads and gets as an answer would drift apart.

T("key", value=...) gives the sentence in this language. Every key has both languages with the same
placeholders (tests/test_englisch.py checks that). The log file stays German; the console and the
log window of the app follow the setting (keys "kon.", only through T).

translate(text) translates a finished German sentence from another module (swarm, reasons of the
gatekeeper, error sentences) if it matches exactly one template here; otherwise it stays as it is.
That way sentences that do not go through T arrive in English too, without every module having to
know the language.

Principle: T never raises. An error here must not pass a fixed command on to Claude or abort a task.
"""

from __future__ import annotations

import contextlib
import re
import string
import threading
from collections.abc import Callable, Iterator
from typing import Any

from .naming import with_name
from .texts_informal import INFORMAL

# the setting; default as before, the main program sets configuration.language(config) at the start
_SET_LANGUAGE = "de"
# the language of the running task, for all threads (tools, card, voice, helpers)
_TASK_LANGUAGE: str | None = None
# the language of the sentence this thread is handling right now; goes first
_HERE = threading.local()
# placeholders whose value can itself be a German text (an amount, a reason, a clause)
# Morph's own name and whether it addresses the user with "du" (naming.apply)
_OWN_NAME, _SAYS_DU = "", False
# technical and foreign things: there Morph is still called like the program
NOT_BY_NAME = ("kon.", "stress.", "chat.nachricht.")
CLAUSES = {
    "aktion",
    "was",
    "grund",
    "wann",
    "je",
    "dauer",
    "betrag",
    "geschaetzt",
    "max",
    "reicht",
    "text",
    "tag",
}
# only through T, never through translate: "Rollen" is a key and an action on the card; kon.:
# console
ONLY_T = (
    "dateien.satz",
    "reflex.",
    "dateien.hier",
    "einzeln.",
    "taste.",
    "kon.",
    "tat.",
    "gerade.tut.",
    "kennen.",
    "bedien.",
    "schirm.kurz.",
    "karte.wo",
    *(
        f"{key}{kind}"
        for key in ("aktion.", "karte.frage.", "karte.gleich.")
        for kind in ("klick_dort", "enter_in")
    ),
)

# key: (German, English). Placeholders in curly brackets, the same ones in both languages.
TEXTS: dict[str, tuple[str, str]] = {
    # -- figure and speech bubble -----------------------------------------------------------------
    "bereit": ("Bereit.", "Ready."),
    "blase.bereit": ("Bereit", "Ready"),
    "blase.lade": ("Lade ...", "Loading ..."),
    "blase.gestoppt": ("Gestoppt", "Stopped"),
    "blase.gesperrt": ("Gesperrt", "Blocked"),
    "blase.schlafe": (
        "Schlafe. Sprechtaste weckt mich.",
        "Sleeping. The push-to-talk key wakes me.",
    ),
    "blase.wieder_da": ("Wieder da.", "I'm back."),
    "blase.zu_lang": ("Zu lang, nicht angenommen", "Too long, not taken"),
    "blase.mikrofon_still": ("Mikrofon still?", "Microphone silent?"),
    "blase.schwarm": ("Schwarm", "Swarm"),
    "blase.videomodus_aus": ("Videomodus aus", "Video mode off"),
    "blase.geschlossen": ("{titel} geschlossen", "{titel} closed"),
    "blase.angeordnet": ("{n} Fenster {art}", "{n} windows {art}"),
    "buehne.wieder_da": (
        "Meine Anzeige war weg, jetzt bin ich wieder da.",
        "My display was gone, now I'm back.",
    ),
    "buehne.kon": ("[Anzeige] Neu gestartet: {grund}.", "[Display] Restarted: {grund}."),
    "buehne.aus": (
        "Meine Anzeige stürzt immer wieder ab, ich arbeite ohne Figur weiter. «Zeig dich» "
        "versucht es nochmals.",
        "My display keeps crashing, I'll carry on without the figure. «Show yourself» tries again.",
    ),
    "buehne.dreid.schlicht": (
        "3D-Modelle zeichne ich ab jetzt einfacher.",
        "From now on I draw 3D models more simply.",
    ),
    "buehne.dreid.aus": (
        "3D-Modelle zeige ich ab jetzt als Standbild.",
        "From now on I show 3D models as a still picture.",
    ),
    "zeigdich.hier": (
        "Hier bin ich, in der Mitte des Bildschirms mit der Maus. Sehen Sie mich nicht, sagen Sie "
        "es nochmals.",
        "Here I am, in the middle of the screen with the mouse. If you can't see me, say it again.",
    ),
    "zeigdich.neu": (
        "Ich starte meine Anzeige neu. In ein paar Sekunden bin ich wieder da.",
        "I'm restarting my display. I'll be back in a few seconds.",
    ),
    "zeigdich.geht_nicht": (
        "Meine Anzeige startet nicht. Bitte beenden Sie die App und öffnen Sie sie neu.",
        "My display won't start. Please quit the app and open it again.",
    ),
    "blase.noch_dran": ("Ich bin noch dran. 'Stopp' bricht ab.", "Still working. 'Stop' cancels."),
    "buehne.arbeitet_hier": ("Morph arbeitet hier", "Working here"),
    "ordnen.nebeneinander": ("nebeneinander", "side by side"),
    "ordnen.untereinander": ("untereinander", "stacked"),
    "ordnen.drittel": ("in Dritteln", "in thirds"),
    "ordnen.raster": ("im Raster", "in a grid"),
    # Everyday life (everyday.py, help_topics.py): every sentence in «» is a fixed command that
    # really works (tests/test_alltag.py)
    "blase.zuruf": ("Verstanden: {satz}", "Got it: {satz}"),
    "blase.eile": ("Ich beeile mich.", "I'm hurrying."),
    "blase.selber": ("Mache ich selbst.", "I'll do it myself."),
    "blase.zu_allem": (
        "Gut, ich frage nur noch bei dem, was sich nicht zurücknehmen lässt.",
        "Okay, I'll only ask about things that can't be undone.",
    ),
    "blase.zu_allem_unklar": (
        "Gut. Diese Ausnahme kann ich nicht sicher erkennen, darum frage ich weiterhin.",
        "Okay. I can't be sure to spot that exception, so I'll keep asking.",
    ),
    "eile.ab_jetzt": (
        "Gut, ich denke eine Weile weniger nach.",
        "All right, I'll think less for a while.",
    ),
    "frage.weiter": ("Weiter?", "Shall I go on?"),
    "blase.vorgemerkt": ("Ich bin noch dran, danach: {satz}", "Still working, then: {satz}"),
    "blase.noch_dran_weck": (
        "Ich bin noch dran. Mit «{weck}» davor mache ich es danach.",
        "Still working. Say «{weck}» first and I'll do it afterwards.",
    ),
    "vorgemerkt.weg": ("Nicht mehr gemacht: {satz}", "Not done any more: {satz}"),
    "vorgemerkt.alt": (
        "Vor einer Weile sagten Sie noch: {satz}. Soll ich das jetzt machen?",
        "A while ago you also said: {satz}. Shall I do it now?",
    ),
    "angebot.klick": ("Dafür bitte auf «Ja» klicken.", "Please click «Yes» for that."),
    "angebot.klick_genuegt": ("Ein Klick genügt.", "One click is enough."),
    "angebot.ton": ("{programm} redet gerade.", "{programm} is talking right now."),
    "angebot.mich": ("Meinen Sie mich?", "Do you mean me?"),
    "soll.persistent.an": (
        "Soll ich den Persistent-Modus einschalten?",
        "Shall I turn on persistent mode?",
    ),
    "soll.persistent.aus": (
        "Soll ich den Persistent-Modus ganz ausschalten?",
        "Shall I turn persistent mode off for good?",
    ),
    "soll.ohr.immer": (
        "Soll ich ab jetzt immer zuhören, auch ohne meinen Namen?",
        "Shall I always listen from now on, even without my name?",
    ),
    "soll.weg.api": (
        "Soll ich auf die API umstellen? Das kostet Guthaben.",
        "Shall I switch to the API? That costs credits.",
    ),
    "soll.zahlwoerter.aus": (
        "Soll ich Fenster mit Wörtern wie Payment freigeben? Banken und Passwörter bleiben "
        "gesperrt.",
        "Shall I allow windows with words like payment? Banks and passwords stay blocked.",
    ),
    "soll.beenden.alles": (
        "Soll ich alles beenden, auch die App?",
        "Shall I quit everything, including the app?",
    ),
    "soll.nochmal": ("Soll ich es nochmals versuchen?", "Shall I try again?"),
    "soll.chat": ("Meinen Sie «{titel}»?", "Do you mean «{titel}»?"),
    "soll.fertig": ("Sind Sie fertig?", "Are you done?"),
    "soll.verwerfen": ("Soll ich die Aufnahme verwerfen?", "Shall I discard the recording?"),
    "soll.ich_beenden": ("Soll ich mich beenden?", "Shall I shut down?"),
    "angebot.soll": ("Soll ich das gleich tun?", "Shall I do that now?"),
    "angebot.meinten": ("Meinten Sie «{satz}»?", "Did you mean «{satz}»?"),
    "angebot.umstellen": ("«{satz}»: Soll ich das tun?", "«{satz}»: shall I do that?"),
    "angebot.gut": ("Gut.", "All right."),
    "gespraech.taste": (
        "Zum Antworten halten Sie die Sprechtaste.",
        "Hold the push-to-talk key to answer.",
    ),
    "blase.nichts_verstanden": (
        "Ich habe nichts verstanden. Bitte nochmals.",
        "I didn't catch anything. Please say it again.",
    ),
    "blase.gern": ("Gern.", "You're welcome."),
    "blase.still": ("Bin still.", "Quiet."),
    "blase.okay": ("Okay.", "Okay."),
    "stimme.an": ("Ich spreche wieder.", "I'm speaking again."),
    "stimme.aus": (
        "Stimme aus, die Sprechblase zeigt alles. «Stimme an» bringt sie zurück.",
        "Voice off, the speech bubble shows everything. «Voice on» brings it back.",
    ),
    "dran.da": ("Ja, ich bin da.", "Yes, I'm here."),
    "dran.nichts": ("Gerade nichts, ich bin bereit.", "Nothing right now, I'm ready."),
    "dran.arbeit": (
        "Ja, ich arbeite noch daran, seit {s} Sekunden.",
        "Yes, still working on it, for {s} seconds.",
    ),
    "gerade.zeile": ("{nr} von {von}: {was}", "{nr} of {von}: {was}"),  # small under the figure
    "gerade.schritt": (
        "Schritt {nr} von {von}: {was}. Ich bin seit {zeit} dran.",
        "Step {nr} of {von}: {was}. I've been at it for {zeit}.",
    ),
    "gerade.eins": (
        "Gerade: {was}. Ich bin seit {zeit} dran.",
        "Right now: {was}. I've been at it for {zeit}.",
    ),
    "gerade.auftrag": (
        "Ich arbeite an «{auftrag}», seit {zeit}.",
        "I'm working on «{auftrag}», for {zeit}.",
    ),
    "gerade.zuletzt": ("Zuletzt: {tat}.", "Last: {tat}."),
    # what Morph is doing right now, under the figure; what it types is never there
    "dateien.ort.desktop": ("Desktop", "Desktop"),
    "dateien.ort.downloads": ("Downloads", "Downloads"),
    "dateien.ort.dokumente": ("Dokumente", "Documents"),
    "dateien.ort.bilder": ("Bilder", "Pictures"),
    "dateien.ort.musik": ("Musik", "Music"),
    "dateien.ort.videos": ("Videos", "Videos"),
    "dateien.eine": ("eine Datei", "one file"),
    "dateien.dateien": ("{n} Dateien", "{n} files"),
    "dateien.sachen": ("{n} Dateien und Ordner", "{n} files and folders"),
    "dateien.weitere": ("{n} weitere", "{n} more"),
    "dateien.sortiert": (
        "{was} in {n} Ordner sortiert: {liste}",
        "sorted {was} into {n} folders: {liste}",
    ),
    "dateien.gelegt": ("{was} in den Ordner {liste} gelegt", "put {was} into the folder {liste}"),
    "dateien.angelegt": ("den Ordner {liste} angelegt", "created the folder {liste}"),
    "dateien.umbenannt": ("{was} umbenannt", "renamed {was}"),
    "dateien.dazu": (", dazu {was} umbenannt", ", and renamed {was}"),
    "dateien.zurueckholbar": (
        "Das lässt sich alles wieder zurückholen.",
        "All of it can be brought back.",
    ),
    "dateien.liegt_in": ("Liegt jetzt in «{ordner}».", "Now in «{ordner}»."),
    "dateien.nichts": ("Bewegt habe ich nichts.", "I didn't move anything."),
    "dateien.offen.eine": (
        "«{name}» ist gerade offen und blieb liegen.",
        "«{name}» is open right now, so it stayed where it is.",
    ),
    "dateien.offen.viele": (
        "{n} sind gerade offen und blieben liegen.",
        "{n} are open right now, so they stayed where they are.",
    ),
    "dateien.liegt.eine": (
        "«{name}» liess sich nicht bewegen und blieb liegen.",
        "«{name}» could not be moved and stayed where it is.",
    ),
    "dateien.liegt.viele": (
        "{n} liessen sich nicht bewegen und blieben liegen.",
        "{n} could not be moved and stayed where they are.",
    ),
    "dateien.zahl.eine": (
        "Eine heisst jetzt «{name}», weil es den Namen dort schon gab.",
        "One is now called «{name}», because that name was taken.",
    ),
    "dateien.zahl.viele": (
        "{n} haben jetzt eine Zahl im Namen, weil es ihn dort schon gab.",
        "{n} now have a number in their name, because it was taken.",
    ),
    "dateien.zurueck": (
        "Alles liegt wieder am alten Platz, {was}.",
        "Everything is back where it was, {was}.",
    ),
    "dateien.zurueck_teil": ("Wieder am alten Platz: {was}.", "Back where it was: {was}."),
    "dateien.zurueck_nichts": (
        "Zurückzuholen war nichts mehr.",
        "There was nothing left to bring back.",
    ),
    "dateien.fehlt.eine": (
        "Eine war nicht mehr dort, wo ich sie hingelegt hatte.",
        "One was no longer where I had put it.",
    ),
    "dateien.fehlt.viele": (
        "{n} waren nicht mehr dort, wo ich sie hingelegt hatte.",
        "{n} were no longer where I had put them.",
    ),
    "gerade.tut.dateien": ("ordnet Dateien", "sorts files"),
    "tat.dateien": ("Dateien geordnet", "sorted files"),
    "tat.dateien.zurueck": (
        "die Dateien an den alten Platz zurückgelegt",
        "put the files back where they were",
    ),
    "aktion.dateien": ("Dateien ordnen", "Sorting files"),
    "karte.frage.dateien": ("Soll ich die Dateien so ordnen?", "Shall I sort the files like this?"),
    "karte.gleich.dateien": (
        "Ich ordne die Dateien gleich so",
        "About to sort the files like this",
    ),
    "dateien.weg": ("{was} in den Papierkorb gelegt", "moved {was} to the Recycle Bin"),
    "dateien.weg_dazu": ("{davor}, und {korb}", "{davor}, and {korb}"),
    "dateien.nichts_weg": ("Gelöscht habe ich nichts.", "I didn't delete anything."),
    "dateien.korb.eine": (
        "«{name}» passt nicht in den Papierkorb und blieb liegen.",
        "«{name}» doesn't fit into the Recycle Bin, so it stayed.",
    ),
    "dateien.korb.viele": (
        "{n} passen nicht in den Papierkorb und blieben liegen.",
        "{n} don't fit into the Recycle Bin, so they stayed.",
    ),
    "dateien.geaendert.eine": (
        "«{name}» hat sich inzwischen geändert und blieb liegen.",
        "«{name}» changed in the meantime, so it stayed.",
    ),
    "dateien.geaendert.viele": (
        "{n} haben sich inzwischen geändert und blieben liegen.",
        "{n} changed in the meantime, so they stayed.",
    ),
    "dateien.wolke.eine": (
        "«{name}» liegt nur in der Wolke und blieb dort.",
        "«{name}» is only in the cloud and stayed there.",
    ),
    "dateien.wolke.viele": (
        "{n} liegen nur in der Wolke und blieben dort.",
        "{n} are only in the cloud and stayed there.",
    ),
    "dateien.geleert.eine": (
        "Eine ist nicht mehr im Papierkorb.",
        "One is no longer in the Recycle Bin.",
    ),
    "dateien.geleert.viele": (
        "{n} sind nicht mehr im Papierkorb.",
        "{n} are no longer in the Recycle Bin.",
    ),
    "dateien.leer": ("Zu «{name}» fand ich nichts.", "I found nothing for «{name}»."),
    "tat.dateien.weg": ("Dateien in den Papierkorb gelegt", "moved files to the Recycle Bin"),
    # the collection card (collection_card.py): one card and one yes for everything that belongs
    # together
    "aktion.papierkorb": ("{name} in den Papierkorb", "{name} to the Recycle Bin"),
    "karte.frage.papierkorb": ("{name} in den Papierkorb?", "Move {name} to the Recycle Bin?"),
    "karte.gleich.papierkorb": (
        "Gleich {name} in den Papierkorb",
        "About to move {name} to the Recycle Bin",
    ),
    "karte.sage.papierkorb": (
        "Soll ich {name} in den Papierkorb legen?",
        "Shall I move {name} to the Recycle Bin?",
    ),
    "aktion.nachrichten": ("{name} senden", "Sending {name}"),
    "karte.frage.nachrichten": ("{name} senden?", "Send {name}?"),
    "karte.gleich.nachrichten": ("Gleich {name} senden", "About to send {name}"),
    "karte.sage.nachrichten": (
        "Sollen {name} so hinausgehen?",
        "Is it fine to send {name} like this?",
    ),
    "bedien.ja.papierkorb": ("In den Papierkorb", "Move to bin"),
    "bedien.ja.nachrichten": ("Alle senden", "Send all"),
    "sammel.papierkorb.eine": ("1 Datei", "1 file"),
    "sammel.nachrichten.eine": ("1 Nachricht", "1 message"),
    "sammel.nachrichten.viele": ("{n} Nachrichten", "{n} messages"),
    "sammel.weitere": ("und {n} weitere", "and {n} more"),
    "sammel.nachrichten.los": ("{rest}, {n} nicht", "{rest}, {n} left out"),
    "sammel.nochmal": ("Meinen Sie es so? {rest}.", "Is this what you mean? {rest}."),
    "sammel.unklar": (
        "Welche soll ich auslassen? Das finde ich nicht auf der Karte.",
        "Which ones should I leave out? I can't find that on the card.",
    ),
    "sammel.sagen": ("Sagen geht auch: {a}, {b} oder {c}", "Or just say {a}, {b} or {c}"),
    "sammel.sagen_taste": (
        "Geht auch gesprochen ({taste} halten): {a}, {b} oder {c}",
        "Also by voice (hold {taste}): {a}, {b} or {c}",
    ),
    "sammel.ausser_pdf": ("Ja, ausser die PDFs", "Yes, except the PDFs"),
    "sammel.ausser": ("Ja, ausser {was}", "Yes, except {was}"),
    "sammel.zurueck": ("Mach das rückgängig", "Undo that"),
    "sammel.wolke": ("{ort}, auch in der Wolke", "{ort}, also in the cloud"),
    "aktion.dateien_zurueck": ("Dateien zurücklegen", "Putting files back"),
    "karte.frage.dateien_zurueck": (
        "Soll ich die Dateien an den alten Platz zurücklegen?",
        "Shall I put the files back where they were?",
    ),
    "karte.gleich.dateien_zurueck": (
        "Ich lege die Dateien gleich zurück",
        "About to put the files back",
    ),
    "grund.dateien": ("ordnet Dateien", "sorts files"),
    "grund.dateien_teilt": (
        "legt Dateien dorthin, wo andere sie vielleicht sehen",
        "puts files where others may be able to see them",
    ),
    "gerade.tut.oeffne": ("öffnet {ding}", "opens {ding}"),
    "gerade.tut.fenster": ("holt {ding}", "gets {ding}"),
    "gerade.tut.ordne": ("ordnet die Fenster", "arranges the windows"),
    "gerade.tut.klick": ("klickt auf «{ding}»", "clicks «{ding}»"),
    "gerade.tut.klick.ohne": ("klickt", "clicks"),
    "gerade.tut.type": ("tippt", "types"),
    "gerade.tut.scroll": ("scrollt", "scrolls"),
    "gerade.tut.zieht": ("verschiebt etwas", "drags something"),
    "gerade.tut.sieht": ("sieht hin", "looks"),
    "gerade.tut.liest": ("liest nach", "looks it up"),
    "gerade.tut.wartet": ("wartet kurz", "waits a moment"),
    "gerade.tut.zeichne": ("zeichnet", "draws"),
    "gerade.tut.erklaere": ("erklärt", "explains"),
    "gerade.tut.bild": ("fügt ein Bild ein", "pastes a picture"),
    "gerade.tut.merkzettel": ("schreibt auf den Merkzettel", "writes the note"),
    "gerade.tut.befehl": ("führt einen Befehl aus", "runs a command"),
    "gerade.tut.schwarm": ("schickt Helfer los", "sends out helpers"),
    "gerade.tut.gespraech": ("übt mit Ihnen", "practises with you"),
    "gerade.tut.anruf": ("telefoniert", "handles the call"),
    "gerade.tut.gruendlich": ("denkt gründlich nach", "thinks hard"),
    "gerade.handgriff": (
        "Ich bin mitten drin, Handgriff {nr} von {von}: {was}.",
        "I'm in the middle of it, action {nr} of {von}: {was}.",
    ),
    "stand.satz": (
        "Ich denke mit {modell} über {weg}, Denkstufe {stufe} von 5. {hoert}",
        "I think with {modell} through {weg}, effort level {stufe} of 5. {hoert}",
    ),
    "stand.weg.abo": ("Ihr Abo", "your subscription"),
    "stand.weg.api": ("die API", "the API"),
    "stand.weg.lokal": ("das lokale Modell", "the local model"),
    "stand.hoert_immer": ("Ich höre immer zu.", "I listen all the time."),
    "stand.hoert_weck": (
        "Ich höre auf {weck} und auf die Sprechtaste.",
        "I listen for {weck} and the push-to-talk key.",
    ),
    "stand.hoert_frei": (
        "Ich höre frei zu und verstehe aus dem Zusammenhang, wann Sie mich meinen.",
        "I listen freely and understand from the context when you mean me.",
    ),
    "stand.hoert_frei_zeigt": (
        "Ich höre auf {weck} und auf die Sprechtaste. Dazu zeigt ein Punkt, wann ich mich auch "
        "ohne Namen gemeint fühle.",
        "I listen for {weck} and the push-to-talk key. A dot also shows when I think you mean me "
        "without the name.",
    ),
    "stand.hoert_taste": (
        "Ich höre nur auf die Sprechtaste.",
        "I only listen to the push-to-talk key.",
    ),
    "stand.an": ("An sind: {was}.", "Switched on: {was}."),
    "version.satz": ("Ich bin Version {nr}.", "I am version {nr}."),
    "version.fragen": (
        "Mit «Prüf dich» teste ich mich auf diesem PC. Fragen Sie ruhig nach.",
        "«Check yourself» tests me on this PC. Feel free to ask.",
    ),
    "version.neu.0.9.3": (
        "Diesmal sind es Reparaturen: Ich höre schneller hin, meine Tafeln bleiben ruhiger stehen, "
        "und der beste Lauf eines Reflexes geht nicht mehr verloren.",
        "This time it is repairs: I listen faster, my boards stay where they are, and the best run "
        "of a reflex no longer gets lost.",
    ),
    "version.neu.0.9.2": (
        "Neu ist: Was zu schnell oder immer gleich ist, übe ich vor Ihren Augen, bis es ohne "
        "Nachdenken geht. Steht die Antwort in einer Seite, zeige ich Ihnen die Stelle. Und ich "
        "melde mich, wenn etwas fertig ist. Das alles sind noch Experimente.",
        # only for exactly this number (own_manual.version_sentence)
        "What's new: what is too fast or always the same, I practice in front of you until it "
        "works without thinking. If the answer is on a page, I show you the place. And I tell you "
        "when something is done. All of this is still experimental.",
    ),
    "version.neu.sonst": (
        "Was neu ist, steht in meiner Anleitung.",
        "What's new is in my documentation.",
    ),
    # Speed (effort.py): why it takes so long, from Morph's own measurements, never from Claude
    "denken.jetzt": (
        "Gut, dabei denke ich gründlicher, Stufe {stufe} von 5. Danach wieder wie sonst.",
        "All right, I'll think harder about this, level {stufe} of 5. After that as usual.",
    ),
    "sorgfalt.los": (
        "Gern, dafür nehme ich mir einen Moment mehr Zeit.",
        "Sure, I'll take a little more time for that.",
    ),
    "denken.normal": ("Gut, ich denke wieder wie sonst.", "All right, back to my usual thinking."),
    "denken.zurueck": (
        "Ich denke wieder auf der schnellen Stufe. Gemerkt war noch Stufe {stufe} von 5, die hat "
        "jeden Auftrag gebremst. Ist es Ihnen gründlicher lieber, sagen Sie es mir einfach.",
        "I think on the fast level again. Level {stufe} of 5 was still saved, and it slowed down "
        "every task. If you prefer it more thorough, just tell me.",
    ),
    "blase.denkt.lange": (
        "Das ist knifflig, ich überlege noch.",
        "This one is tricky, still thinking.",
    ),
    "blase.denkt.gruendlich": (
        "Ich denke gründlich nach, Stufe {stufe} von 5. «Schneller» kürzt ab.",
        "Thinking hard, level {stufe} of 5. «Faster» cuts it short.",
    ),
    "blase.denkt.zeichnet": (
        "Ich bereite die Zeichnung vor, gleich steht sie da.",
        "Preparing the drawing, it's almost there.",
    ),
    "blase.denkt.ueberlast": (
        "Claude ist gerade überlastet, ich versuche es weiter.",
        "Claude is overloaded right now, I keep trying.",
    ),
    "blase.denkt.start": ("Claude startet noch.", "Claude is still starting."),
    "tempo.laeuft.stufe": (
        "Ich denke gerade auf Stufe {stufe} von 5 nach, seit {s} Sekunden. Soll ich abkürzen?",
        "I'm thinking on level {stufe} of 5, for {s} seconds now. Shall I cut it short?",
    ),
    "tempo.laeuft.zeichnen": (
        "Ich schreibe gerade alle Teile der Zeichnung auf, seit {s} Sekunden. Danach erscheint "
        "sie.",
        "I'm writing down all parts of the drawing, for {s} seconds now. Then it appears.",
    ),
    "tempo.laeuft.schritte": (
        "Das braucht viele Schritte, bisher {n}, und nach jedem schaue ich neu hin.",
        "This takes many steps, {n} so far, and I look again after each one.",
    ),
    "tempo.laeuft.denken": (
        "Claude überlegt noch, seit {s} Sekunden, obwohl ich auf der schnellsten Stufe denke.",
        "Claude is still thinking, for {s} seconds now, although I'm on the fastest level.",
    ),
    "tempo.stufe": (
        "Ich dachte auf Stufe {stufe} von 5, allein bis zum ersten Zeichen {s} Sekunden.",
        "I was thinking on level {stufe} of 5, {s} seconds before the first sign alone.",
    ),
    "tempo.stufe.frage": ("Soll ich wieder normal denken?", "Shall I think normally again?"),
    "tempo.stufe.vorbei": ("Jetzt denke ich wieder wie sonst.", "Now I think as usual again."),
    "tempo.denken": (
        "Claude überlegte {s} Sekunden, obwohl ich auf der schnellsten Stufe denke. Das kommt bei "
        "kniffligen Sätzen vor.",
        "Claude thought for {s} seconds, although I'm on the fastest level. That happens with "
        "tricky tasks.",
    ),
    "tempo.zeichnen": (
        "Das war die Zeichnung: Claude schreibt zuerst alle Teile auf, das brauchte {s} Sekunden.",
        "That was the drawing: Claude first writes down all its parts, which took {s} seconds.",
    ),
    "tempo.start": (
        "Claude Code war noch nicht bereit, das Starten brauchte {s} Sekunden.",
        "Claude Code wasn't ready yet, starting it took {s} seconds.",
    ),
    "tempo.speicher": (
        "Der Arbeitsspeicher ist knapp, darum halte ich Claude Code nicht bereit. Das Starten "
        "brauchte {s} Sekunden; ein paar geschlossene Programme helfen.",
        "Your PC is short on RAM, so I don't keep Claude Code ready. Starting it took {s} "
        "seconds; closing a few programs helps.",
    ),
    "tempo.schritte": (
        "Es waren {n} Schritte, und nach jedem schaut Claude neu hin, zusammen {s} Sekunden.",
        "It took {n} steps, and Claude looks again after each one, {s} seconds in total.",
    ),
    "tempo.karte": ("Ich wartete {s} Sekunden auf Ihr Ja.", "I waited {s} seconds for your yes."),
    "tempo.fenster": (
        "Ich wartete {s} Sekunden, bis Fenster und Seiten so weit waren.",
        "I waited {s} seconds for windows and pages to be ready.",
    ),
    "tempo.erkennung": (
        "Die Spracherkennung brauchte {s} Sekunden, erst dann konnte ich anfangen.",
        "Speech recognition took {s} seconds, only then could I start.",
    ),
    "tempo.ueberlast": (
        "Claude war überlastet und nahm meine Anfrage erst beim {n}. Mal an.",
        "Claude was overloaded and only answered at attempt {n}.",
    ),
    "tempo.normal": (
        "Der letzte Auftrag lief wie üblich, {s} Sekunden bis zur ersten Handlung.",
        "The last task ran as usual, {s} seconds to the first action.",
    ),
    "tempo.mittel": ("Üblich sind bei mir {m} Sekunden.", "Usually it's {m} seconds."),
    "tempo.lokal": (
        "Ich denke mit dem lokalen Modell auf Ihrem PC, das ist langsamer als Claude.",
        "I'm thinking with the local model on your PC, which is slower than Claude.",
    ),
    "tempo.lokal.frage": ("Soll ich aufs Abo wechseln?", "Shall I switch to the subscription?"),
    "tempo.nichts": (
        "Ich habe seit dem Start noch keinen Auftrag gemessen.",
        "I haven't measured a task since I started.",
    ),
    # -- comparing models (model_comparison.py)
    # ----------------------------------------------------------
    "vergleich.los": (
        "Ich messe {n} kurze Aufträge, das dauert rund {min} Minuten und braucht etwas "
        "Kontingent. Ich klicke dabei nichts an. «Stopp» bricht ab.",
        "I'm measuring {n} short tasks, that takes about {min} minutes and some of your quota. I "
        "won't click anything. «Stop» cancels.",
    ),
    "vergleich.stand": ("Vergleich {nr} von {von}", "Comparison {nr} of {von}"),
    "vergleich.nur_abo": (
        "Vergleichen kann ich die Modelle nur über Ihr Abo, mit Claude Code.",
        "I can only compare the models through your subscription, with Claude Code.",
    ),
    "vergleich.keine_werte": (
        "Es kam keine Messung zustande: {grund}",
        "No measurement came about: {grund}",
    ),
    "vergleich.ohne_sieger": (
        "Die Tabelle steht da. In keiner Art lag ein Modell immer richtig, {n} Aufträge sind auch "
        "wenig.",
        "The table is up. No model was always right for any kind of task, and {n} tasks is not "
        "many.",
    ),
    "vergleich.titel": ("Bis zur ersten Handlung", "Until the first action"),
    "vergleich.kopf": (
        "Modell, Stufe|Bedienen|Fragen|Erklären|Zeichnen|richtig|je Auftrag",
        "Model, level|Operate|Ask|Explain|Draw|correct|per task",
    ),
    "vergleich.satz": (
        "Am schnellsten waren {teile}. Es sind nur {n} Aufträge, also ein Anhaltspunkt.",
        "Fastest were {teile}. That is only {n} tasks, so take it as a hint.",
    ),
    "vergleich.teil.bedienen": (
        "beim Bedienen {name} mit {s} Sekunden",
        "{name} for operating with {s} seconds",
    ),
    "vergleich.teil.fragen": ("bei Fragen {name} mit {s}", "{name} for questions with {s}"),
    "vergleich.teil.erklaeren": ("beim Erklären {name} mit {s}", "{name} for explaining with {s}"),
    "vergleich.teil.zeichnen": ("beim Zeichnen {name} mit {s}", "{name} for drawing with {s}"),
    "kon.b.stufe": (
        " {modell}, Stufe {stufe} von 5 ({grund}).",
        " {modell}, level {stufe} of 5 ({grund}).",
    ),
    # -- saying what one wants without knowing a name for it (no_modes.py) ------------------------
    "grund.gedanke": (
        "Ich habe {was}. Mein Grund dafür: «{grund}».",
        "I {was}. My reason: «{grund}».",
    ),
    "grund.verlangt": (
        "Ich habe {was}, weil Sie das wollten: «{satz}».",
        "I {was} because you asked for it: «{satz}».",
    ),
    "grund.fuer": (
        "Ich habe {was}, für Ihren Auftrag «{satz}». Warum genau so, habe ich nicht festgehalten.",
        "I {was}, for your task «{satz}». Why exactly that way, I kept no note of.",
    ),
    "grund.ohne": (
        "Ich habe {was}. Den Grund habe ich nicht festgehalten.",
        "I {was}. I kept no note of the reason.",
    ),
    "grund.selbst": (
        "Ich hatte «{satz}» verstanden und das gleich gemacht.",
        "I understood «{satz}» and did it right away.",
    ),
    "grund.ende": (
        "Ich habe angehalten, und zwar darum: {grund}",
        "I stopped, and this is why: {grund}",
    ),
    "grund.stopp": (
        "Sie sagten Stopp oder drückten die Pause-Taste.",
        "You said stop or pressed the Pause key.",
    ),
    "grund.her": ("Das ist {n} Minuten her.", "That was {n} minutes ago."),
    "grund.und": ("{a} und {b}", "{a} and {b}"),
    "grund.getan": ("Ich habe {liste}.", "I {liste}."),
    "grund.getan_viele": (
        "Das waren {n} Handgriffe. Am Schluss habe ich {liste}.",
        "That was {n} actions. At the end I {liste}.",
    ),
    "grund.auftrag": ("Das war für «{satz}».", "That was for «{satz}»."),
    "tat.oeffne": ("{ding} geöffnet", "opened {ding}"),
    "tat.webseite": ("die Seite {ding} geöffnet", "opened the page {ding}"),
    "tat.doppelklick": ("doppelt auf «{ding}» geklickt", "double-clicked «{ding}»"),
    "tat.rechtsklick": ("mit der rechten Taste auf «{ding}» geklickt", "right-clicked «{ding}»"),
    "tat.doppelklick.ohne": (
        "auf eine Stelle doppelt geklickt, die Windows nicht benennt",
        "double-clicked a spot that Windows has no name for",
    ),
    "tat.rechtsklick.ohne": (
        "mit der rechten Taste auf eine Stelle geklickt, die Windows nicht benennt",
        "right-clicked a spot that Windows has no name for",
    ),
    "tat.klick": ("auf «{ding}» geklickt", "clicked «{ding}»"),
    "tat.klick.ohne": (
        "auf eine Stelle geklickt, die Windows nicht benennt",
        "clicked a spot that Windows has no name for",
    ),
    "tat.tippen": ("in «{ding}» etwas eingetippt", "typed something into «{ding}»"),
    "tat.tippen.ohne": ("etwas eingetippt", "typed something"),
    "tat.text": (
        "im Text etwas gelöscht oder geändert",
        "deleted or changed something in the text",
    ),
    "tat.text.zurueck": ("die Änderung im Text zurückgenommen", "undone the change in the text"),
    "tat.taste": ("{ding} gedrückt", "pressed {ding}"),
    "tat.scroll": ("gescrollt", "scrolled"),
    "tat.gezogen": ("etwas mit der Maus verschoben", "dragged something with the mouse"),
    "tat.bild": ("ein Bild eingefügt", "pasted a picture"),
    "tat.kopiert": ("ein Bild in die Zwischenablage gelegt", "put a picture on the clipboard"),
    "tat.schwarm": ("die Helfer losgeschickt", "sent out the helpers"),
    "tat.ordne": ("die Fenster {wie} angeordnet", "arranged the windows {wie}"),
    "tat.fenster": ("{ding} an einen anderen Platz gelegt", "moved {ding} to another place"),
    "tat.fenster.vorn": ("{ding} nach vorn geholt", "brought {ding} to the front"),
    "tat.fenster.links": ("{ding} nach links gelegt", "put {ding} on the left"),
    "tat.fenster.rechts": ("{ding} nach rechts gelegt", "put {ding} on the right"),
    "tat.fenster.oben": ("{ding} nach oben gelegt", "put {ding} at the top"),
    "tat.fenster.unten": ("{ding} nach unten gelegt", "put {ding} at the bottom"),
    "tat.fenster.maximiert": ("{ding} gross gemacht", "made {ding} full size"),
    "tat.fenster.minimiert": ("{ding} klein gemacht", "minimized {ding}"),
    "hier.satz": (
        "In {programm} zum Beispiel {liste}. Sagen Sie einfach eines davon.",
        "In {programm}, for example {liste}. Just say one of them.",
    ),
    "hier.oder": ("{a} oder {b}", "{a} or {b}"),
    "hier.gelernt": ("{name} wie immer", "{name} as always"),
    "hier.unterlagen": (
        "Was steht dazu in meinen {name}-Unterlagen",
        "What do my {name} documents say about this",
    ),
    "hier.gesperrt": (
        "Dieses Fenster ist für mich gesperrt, da sehe und tue ich nichts.",
        "This window is blocked for me, I see and do nothing there.",
    ),
    # per kind of program: name|sentence|sentence|sentence, each to be said at once
    "hier.word": (
        "Word|Verbessere den markierten Absatz|Mach die Überschriften einheitlich|"
        "Füg hier eine Tabelle mit drei Spalten ein",
        "Word|Improve the selected paragraph|Make the headings consistent|"
        "Insert a table with three columns here",
    ),
    "hier.excel": (
        "Excel|Mach aus diesen Zahlen ein Diagramm|Erklär mir diese Formel|"
        "Rechne die Summe dieser Spalte aus",
        "Excel|Turn these numbers into a chart|Explain this formula|Add up this column",
    ),
    "hier.powerpoint": (
        "PowerPoint|Kürze diese Folie auf drei Stichpunkte|Zeichne ein Bild dazu und füg es ein|"
        "Zeig mir, wo ich die Übergänge ändere",
        "PowerPoint|Cut this slide down to three points|Draw a picture for it and paste it in|"
        "Show me where I change the transitions",
    ),
    "hier.pdf": (
        "diesem PDF|Erklär mir diese Seite|Zeichne mir das an die Tafel|Kreis das Wichtigste ein",
        "this PDF|Explain this page|Draw that on the board|Circle what matters most",
    ),
    "hier.mail": (
        "Ihren Mails|Fass mir diese Mail zusammen|Entwirf eine kurze Antwort|"
        "Such die letzte Mail von meinem Professor",
        "your mail|Summarize this mail|Draft a short reply|Find the last mail from my professor",
    ),
    "hier.chat": (
        "diesem Chat|Fass mir die letzten Nachrichten zusammen|Entwirf eine Antwort|"
        "Übersetz mir die letzte Nachricht",
        "this chat|Summarize the last messages|Draft a reply|Translate the last message for me",
    ),
    "hier.video": (
        "YouTube|Spul eine Minute vor|Mach das Video gross|Such ein Video zu Eigenwerten",
        "YouTube|Skip one minute ahead|Make the video full screen|Find a video about eigenvalues",
    ),
    "hier.browser": (
        "dieser Seite|Fass mir diese Seite zusammen|Kreis das Wichtigste ein|"
        "Vergleich das mit zwei anderen Seiten",
        "this page|Summarize this page|Circle what matters most|Compare this with two other pages",
    ),
    "hier.explorer": (
        "diesem Ordner|Such die neuste Datei|Sortier die Dateien nach Datum|Lies diesen Ordner",
        "this folder|Find the newest file|Sort the files by date|Read this folder",
    ),
    "hier.code": (
        "Ihrem Code|Erklär mir diese Funktion|Was heisst dieser Fehler|"
        "Kreis ein, wo der Fehler liegt",
        "your code|Explain this function|What does this error mean|Circle where the mistake is",
    ),
    "hier.terminal": (
        "dem Terminal|Was heisst dieser Fehler|Erklär mir den letzten Befehl|Lass die Tests laufen",
        "the terminal|What does this error mean|Explain the last command|Run the tests",
    ),
    "hier.musik": (
        "Spotify|Spiel etwas Ruhiges|Nächstes Lied|Welches Lied läuft gerade",
        "Spotify|Play something calm|Next song|Which song is playing",
    ),
    "hier.paint": (
        "Paint|Füg ein Bild von einem Haus ein|Mach das Bild halb so gross|"
        "Zeig mir, wo ich die Farbe ändere",
        "Paint|Paste in a picture of a house|Make the picture half the size|"
        "Show me where I change the color",
    ),
    "hier.einstellungen": (
        "den Einstellungen|Stell die Auflösung um|Schalte den Dunkelmodus ein|"
        "Zeig mir, wo ich den Ton ändere",
        "Settings|Change the resolution|Turn on dark mode|Show me where I change the sound",
    ),
    "hier.notiz": (
        "Ihren Notizen|Verbessere die Rechtschreibung|Mach aus diesem Text eine Liste|"
        "Erklär mir den markierten Satz",
        "your notes|Fix the spelling|Turn this text into a list|Explain the selected sentence",
    ),
    "unterlagen.meinen": (
        "Meinen Sie den Ordner «{name}» in «{wo}»? Dann lese ich ihn und merke ihn mir.",
        "Do you mean the folder «{name}» in «{wo}»? Then I'll read it and remember it.",
    ),
    "unterlagen.schaue": ("Ich schaue in «{name}» nach.", "Looking it up in «{name}»."),
    "unterlagen.suche": ("Ich suche den Ordner «{name}».", "Looking for the folder «{name}»."),
    "unterlagen.dabei": (
        "Ich habe «{name}» zur Hand. Womit fangen wir an?",
        "I have «{name}» at hand. Where do we start?",
    ),
    "unterlagen.welche": (
        "Zu welchem Fach? Der Name des Ordners genügt.",
        "For which subject? The name of the folder is enough.",
    ),
    "unterlagen.welche_davon": ("Welche Unterlagen, {namen}?", "Which documents, {namen}?"),
    "unterlagen.keine": (
        "Dann finde ich ihn nicht. Wo liegt er ungefähr?",
        "Then I can't find it. Where is it, roughly?",
    ),
    "unterlagen.vergessen": (
        "Den Ordner «{name}» habe ich vergessen. Beim nächsten Mal frage ich wieder.",
        "I forgot the folder «{name}». Next time I'll ask again.",
    ),
    "unterlagen.unbekannt": (
        "Einen Ordner «{name}» habe ich mir nicht gemerkt.",
        "I haven't remembered a folder «{name}».",
    ),
    "ablauf.erkannt": ("{name}, {n} Schritte.", "{name}, {n} steps."),
    "ablauf.erkannt_eins": ("{name}, ein Schritt.", "{name}, one step."),
    "ablauf.welcher": ("Welchen Ablauf, {namen}?", "Which workflow, {namen}?"),
    "merken.frage": (
        "Das ging jetzt zweimal so. Soll ich mir den Weg merken? Dann genügt nächstes Mal ein "
        "Satz.",
        "That worked the same way twice now. Shall I remember how? Then one sentence is enough "
        "next time.",
    ),
    "merken.gleich": (
        "Ich bin noch an etwas anderem. Gleich danach frage ich nochmals.",
        "I'm still busy with something else. I'll ask again right after.",
    ),
    "merken.verlauf": ("(soll sich den Weg merken)", "(should remember how it was done)"),
    "knapp.an": ("Gut, ich fasse mich kürzer.", "All right, I'll keep it shorter."),
    "knapp.aus": ("Gut, ich erzähle wieder mehr.", "All right, I'll say more again."),
    "knapp.gewohnheit": (
        "Wenig reden: höchstens ein kurzer Satz, nur das Ergebnis. Nur Erklärungen, die ich "
        "verlange, dürfen länger sein",
        "Talk little: one short sentence at most, only the result. Only explanations I ask for "
        "may be longer",
    ),
    "eigene.neustart": ("Ich starte neu.", "Restarting."),
    "eigene.protokoll": ("Hier ist es.", "Here it is."),
    "eigene.protokoll_hier": (
        "Das Protokoll ist das Fenster, in dem ich laufe.",
        "The log is the window I run in.",
    ),
    "eigene.holen": (
        "Ich hole die neue Fassung und starte dann neu.",
        "Fetching the new version, then restarting.",
    ),
    "eigene.ohne_app": (
        "Das geht nur, wenn ich über die App in der Taskleiste laufe.",
        "That only works when I run through the app in the taskbar.",
    ),
    "warum": (
        "Senden, löschen, anmelden und installieren lässt sich nicht zurücknehmen, darum zeige "
        "ich es zuerst.",
        "Sending, deleting, logging in and installing can't be undone, so I show it first.",
    ),
    "warum.wichtig": (
        "Ich frage nur noch bei dem, was andere betrifft oder sich nicht zurücknehmen lässt: "
        "senden, löschen, installieren.",
        "I only ask about things that affect others or can't be undone: sending, deleting, "
        "installing.",
    ),
    "warum.frei": (
        "Sie haben meinen Namen nicht gesagt, darum warte ich auf Ihr Ja: Es könnte auch der "
        "Fernseher gewesen sein.",
        "You did not say my name, so I wait for your yes: it could have been the TV.",
    ),
    "warum.immer": (
        "Solange ich immer zuhöre, warte ich dabei auf Ihr Ja, denn auch ein Video könnte etwas "
        "sagen.",
        "While I listen all the time I wait for your yes, because a video could say something, "
        "too.",
    ),
    "warum.countdown": (
        "Senden läuft bei Ihnen schon nach einem kurzen Countdown. Löschen, Terminals und "
        "Programme starten warten immer auf Ihr Ja.",
        "Sending already runs after a short countdown. Deleting, terminals and starting programs "
        "always wait for your yes.",
    ),
    "hilfe.alles": (
        "Ich bediene Ihren PC: Programme öffnen, Mails entwerfen, im Browser suchen, Dateien "
        "ordnen, erklären und zeichnen. Sagen Sie es einfach in Ihren Worten. Ein paar feste "
        "Sätze zeige ich Ihnen.",
        "I run your PC: open programs, draft mails, search the web, sort files, explain and draw. "
        "Just say it in your own words. Here are a few fixed phrases.",
    ),
    "hilfe.titel": ("Das können Sie sagen", "Things you can say"),
    "hilfe.liste": (
        "Öffne Spotify|Chrome links und VS Code rechts|Hör immer zu|Persistent-Modus an|"
        "Denk mehr nach|Nimm Opus|Was steht in meinen Unterlagen zu Eigenwerten|"
        "Schau zu: Rechnung ablegen|Merkzettel zeigen|Stopp",
        "Open Spotify|Chrome left and VS Code right|Always listen|Persistent mode on|Think more|"
        "Use Opus|What do my documents say about eigenvalues|Watch me: file an invoice|"
        "Show my notes|Stop",
    ),
    "hilfe.ohr": (
        "Ohne Taste zuhören, das geht: «Hör immer zu» nimmt jeden Satz, bei «Hör frei zu» merke "
        "ich selbst, wann ich gemeint bin. Zurück mit «Nur noch auf das Weckwort».",
        "I can listen without the key: «Always listen» takes every sentence, with «Listen freely» "
        "I notice myself when you mean me. Back with «Only listen for the wake word».",
    ),
    "hilfe.persistent": (
        "Im «Persistent-Modus» bleibe ich an jedem Auftrag dran, bis er fertig ist, auch wenn es "
        "lange dauert und mehr kostet. Bevor etwas gesendet oder gelöscht wird, frage ich dabei "
        "genauso wie sonst.",
        "In «persistent mode» I keep at every task until it's done, even if it takes long and "
        "costs more. Before anything is sent or deleted, I ask you just like I always do.",
    ),
    "hilfe.dauer": (
        "Sagen Sie einfach, was am Ende da sein soll. Dass es länger dauert, merke ich selbst, "
        "und ich bleibe dran. «Bleib dran» gilt dem, was gerade läuft oder eben lief.",
        "Just say what should be done at the end. I notice myself that it takes longer, and I "
        "keep at it. «Keep at it» is about what is running or just ran.",
    ),
    "hilfe.ordner": (
        "Ich antworte aus Ihren Unterlagen, etwa den Folien und PDFs einer Vorlesung, mit Datei "
        "und Seite. Fragen Sie einfach, zum Beispiel «Was steht in meinen Unterlagen zu "
        "Eigenwerten», oder sagen Sie mir in Ihren Worten, welchen Ordner ich lesen, wechseln "
        "oder weglegen soll. Einen neuen frage ich einmal nach. Geht es um etwas anderes, lege "
        "ich die Unterlagen von selbst weg.",
        "I answer from your documents, for example the slides and PDFs of a lecture, with file "
        "and page. Just ask, for example «What do my documents say about eigenvalues», or tell me "
        "in your own words which folder to read, switch to or put away. I check once whether a "
        "new one is the right one. When you move on to something else, I put them away by myself.",
    ),
    "hilfe.ablauf": (
        "Sie machen mir etwas einmal vor, zum Beispiel wie Sie eine Rechnung ablegen. Sagen Sie "
        "«Schau zu: Rechnung ablegen», tun Sie es wie immer, und sagen Sie mir, wenn Sie fertig "
        "sind. Danach genügt zum Beispiel: Leg die Rechnung ab wie immer.",
        "You show me something once, for example how you file an invoice. Say «Watch me: file an "
        "invoice», do it as always, and tell me when you're done. After that you can say, for "
        "example: file the invoice as always.",
    ),
    "hilfe.gewohnheit": (
        "Für immer merke ich mir etwas mit «Ab jetzt immer: antworte in einem Satz». Was ich "
        "weiss, zeigt «Welche Gewohnheiten hast du».",
        "I remember something for good with «From now on always answer in one sentence». «Show my "
        "habits» lists them.",
    ),
    "hilfe.denken": (
        "Wie gründlich ich denke: «Denk mehr nach» oder «Effort auf max» gilt für das, woran wir "
        "gerade sind, «Denk ab jetzt immer gründlich» für alles.",
        "How hard I think: «Think more» or «Set effort to max» applies to what we are working on, "
        "«Always think harder» to everything.",
    ),
    "hilfe.modell": (
        "Das Modell wechseln: «Nimm Opus», «Nimm Sonnet» oder «Nimm Haiku». Welches wofür am "
        "schnellsten ist, misst «Vergleich deine Modelle».",
        "Switch the model: «Use Opus», «Use Sonnet» or «Use Haiku». «Compare your models» "
        "measures which one is fastest for what.",
    ),
    "hilfe.weg": (
        "Worüber ich denke: «Schalte auf Abo», «Schalte auf API» oder «Schalte auf lokal».",
        "Where I think: «Use my subscription», «Switch to the API» or «Go local».",
    ),
    "hilfe.konto": (
        "Das Konto wechseln: «Nimm das Zweitkonto», zurück mit «Zurück aufs private Konto».",
        "Switch the account: «Use the second account», back with «Switch to my private account».",
    ),
    "hilfe.schnell": (
        "Schneller antworten, nur mit Opus und doppelt so teuer: «Schnellmodus an».",
        "Faster answers, Opus only and twice the price: «Fast mode on».",
    ),
    "hilfe.videomodus": (
        "Sagen Sie einfach «Ich nehme jetzt auf», dann zeigen Bildschirmaufnahmen die Figur, und "
        "am Schluss «Aufnahme fertig». Dasselbe tun «Videomodus an» und «Videomodus aus».",
        "Just say «I'm recording now» and screen recordings show the figure, and at the end "
        "«Recording is done». «Video mode on» and «Video mode off» do the same.",
    ),
    "hilfe.stoppuhr": (
        "Wie schnell ich bin, zeigt «Stoppuhr an», weg geht sie mit «Stoppuhr aus».",
        "«Stopwatch on» shows how fast I am, «Stopwatch off» hides it.",
    ),
    "hilfe.sprache": (
        "Sagen Sie einen ganzen Satz auf Englisch, antworte ich darauf auf Englisch. Für immer "
        "wechseln: «Auf Englisch umstellen» oder «Auf Deutsch umstellen».",
        "Say a whole sentence in German and I answer that one in German. To change for good: "
        "«Switch to German» or «Switch to English».",
    ),
    "hilfe.arbeitsschirm": (
        "Auf einem bestimmten Bildschirm arbeiten: «Arbeite auf dem linken Bildschirm», zurück "
        "mit «Folge der Maus».",
        "Work on one screen: «Work on the left screen», back with «Follow the mouse».",
    ),
    "hilfe.tafel": (
        "Die Tafel lässt sich mit der Maus ziehen, an einer Ecke wird sie grösser. Es geht auch "
        "gesagt: «Mach das grösser», «Nutz den ganzen Bildschirm», «Tafel unten rechts», «Tafel "
        "kleiner» oder «Wieder wie vorher».",
        "You can drag the board with the mouse, and a corner makes it bigger. Saying it works "
        "too: «Make it bigger», «Use the whole screen», «Board bottom right», «Make the board "
        "smaller» or «Back to how it was».",
    ),
    "hilfe.raum": (
        "Lassen Sie sich etwas in 3D zeigen, zum Beispiel den Aufbau eines Triebwerks. Steht das "
        "Modell, gehen «Dreh es», «Lass es laufen», «Schneid es auf», «Zieh es auseinander», "
        "«Setz es zusammen», «Von oben» und, mit dem Namen eines Teils, «Zoom auf die Turbine».",
        "Ask me to show you something in 3D, for example how a jet engine is built. Once it "
        "stands, «Turn it around», «Let it run», «Cut it open», «Take it apart», «Put it back "
        "together», «From above» and, with the name of a part, «Zoom in on the turbine» work.",
    ),
    "hilfe.kopie": (
        "Was ich gezeichnet habe, kopiere ich als Bild: «Kopier die Tafel» oder «Kopier das "
        "Modell». Mit «Füg das Modell hier ein» steht es gleich dort, wo Sie gerade schreiben.",
        "I can copy what I drew as a picture: «Copy the board» or «Copy the model». «Paste the "
        "model here» puts it right where you are writing.",
    ),
    "hilfe.zettel": (
        "Sagen Sie, was ich aufschreiben soll. Abhaken und Streichen geht sofort, etwa mit Haken "
        "bei Milch, und auf Wunsch arbeite ich ihn ab. Dazu gehen «Merkzettel zeigen», "
        "«Merkzettel weg» und «Merkzettel löschen».",
        "Tell me what to write down. Checking off and crossing out works at once, for example "
        "check off milk, and I can work through it for you. There is also «Show my notes», «Hide "
        "my notes» and «Delete my notes».",
    ),
    "hilfe.zahlwoerter": (
        "Fenster mit Wörtern wie Payment im Titel sind gesperrt. Frei werden sie mit "
        "«Zahlwörter-Sperre aus», Banken und Passwörter bleiben gesperrt.",
        "Windows with words like Payment in the title are blocked. «Payment-word block off» frees "
        "them; banks and passwords stay blocked.",
    ),
    "hilfe.schlaf": (
        "Nicht mehr zuhören: «Schlaf». Die Sprechtaste weckt mich wieder.",
        "Stop listening: «Go to sleep». The push-to-talk key wakes me again.",
    ),
    "hilfe.mikrofon": (
        "Worüber ich höre, sagt «Welches Mikrofon». Wechseln: «Nimm das neue Mikrofon» oder «Nimm "
        "das Standardmikrofon». Gar nicht mehr zuhören: «Schlaf».",
        "«Which microphone» tells you what I listen through. Switch with «Use the new microphone» "
        "or «Use the default microphone». To stop listening: «Go to sleep».",
    ),
    "hilfe.aussehen": (
        "Mein Aussehen: «Mach die Tafel hell», «Mach die Tafel dunkel» oder «Nimm die klassische "
        "Tafel» mit Handschrift. Auch «Mach dich grösser» und «Grössere Schrift».",
        "My look: «Make the board light», «Make the board dark» or «Use the classic board» with "
        "handwriting. Also «Make yourself bigger» and «Bigger text».",
    ),
    "hilfe.stimme": (
        "Meine Stimme: «Stimme aus», zurück mit «Stimme an». Nur gerade jetzt: «Sei still». Rede "
        "ich zu viel: «Red nicht so viel». Läuft ein Video, schreibe ich nur.",
        "My voice: «Voice off», back with «Voice on». Just for now: «Be quiet». If I talk too "
        "much: «Talk less». While a video is playing, I only write.",
    ),
    "hilfe.kosten": (
        "Was es kostet, sagt «Was hat das gekostet», und beim Abo «Wie viel Kontingent habe ich "
        "noch».",
        "«What did that cost» tells you the cost, and with a subscription «How much quota is "
        "left».",
    ),
    "hilfe.chat": (
        "Mit einem Chat aus Claude Code weiss ich, was Sie dort besprochen haben: «Verbinde dich "
        "mit dem Chat», zurück mit «Trenn dich vom Chat». Etwas ausrichten: «Sag dem Chat, er "
        "soll die Tests laufen lassen».",
        "With a Claude Code chat I know what you discussed there: «Connect to the chat», back "
        "with «Disconnect from the chat». To pass something on: «Tell the chat to run the tests».",
    ),
    "hilfe.speicher": (
        "Wie viel Platz im Arbeitsspeicher ist, sagt «Wie viel Speicher ist frei», und wer ihn "
        "braucht, «Was braucht so viel Speicher».",
        "«How much RAM is free» tells you how much of your PC's memory is left, and «What is "
        "using my RAM» who takes it.",
    ),
    "hilfe.pruefdich": (
        "Ich prüfe rund eine Minute lang auf diesem PC, was geht und was nicht, und schreibe "
        "einen Bericht, den Sie weitergeben können: «Prüf dich».",
        "I check for about a minute what works on this PC and what doesn't, and write a report "
        "you can pass on: «Check yourself».",
    ),
    "hilfe.schwarm": (
        "Mehrere Seiten gleichzeitig: «Schwarm: vergleiche die Preise von Monitoren». Umstellen "
        "mit «Schwarm mit Sonnet» oder «Schwarm übers Abo», Fenster zu mit «Helfer schliessen».",
        "Several pages at once: «Swarm: compare the prices of monitors». Change it with «Swarm "
        "with Sonnet» or «Swarm via subscription», close the windows with «Close the helpers».",
    ),
    "hilfe.fenster": (
        "Programme und Fenster: «Öffne Spotify», «Schliess Word», «Chrome links und VS Code "
        "rechts» oder «Ordne die Fenster nebeneinander».",
        "Programs and windows: «Open Spotify», «Close Word», «Chrome left and VS Code right» or "
        "«Arrange the windows side by side».",
    ),
    "hilfe.sofort": (
        "Das geht sofort, ohne Claude: «Geh zu Chrome», «Scroll runter», «Neuer Tab», «Lauter», "
        "«Musik pausieren», «Nächstes Lied» und «Wie spät ist es».",
        "These work at once, without Claude: «Go to Chrome», «Scroll down», «New tab», «Louder», "
        "«Pause the music», «Next song» and «What time is it».",
    ),
    "hilfe.vorlesen": (
        "Text markieren und «Lies vor» sagen.",
        "Select text and say «Read this aloud».",
    ),
    "hilfe.wischen": ("Zeichnungen nimmt «Wisch weg» weg.", "«Wipe that away» removes drawings."),
    "hilfe.beenden": (
        "Anhalten: «Stopp» oder die Pause-Taste. Neu anfangen: «Starte dich neu». Ganz aus: "
        "«Morph beenden».",
        "Halt: «Stop» or the Pause key. Start over: «Restart yourself». Quit: «Morph, quit».",
    ),
    "hilfe.karte": (
        "Auf einer Karte klicken Sie auf Ja oder Nein, oder Sie sagen es mir, auch, was anders "
        "sein soll.",
        "On a card, click yes or no, or just tell me, also what should be different.",
    ),
    "hilfe.taste": (
        "Eine andere Sprechtaste wählen Sie in PowerShell im Programmordner: uv run morph taste.",
        "Choose another push-to-talk key in PowerShell in the program folder: uv run morph hotkey.",
    ),
    # -- spoken: how a task goes ------------------------------------------------------------------
    "noch_dran": (
        "Ich arbeite noch am letzten Auftrag, Ihr Satz ist nicht angekommen.",
        "I'm still working on the last task, your sentence didn't get through.",
    ),
    "taste.zu_lang": (
        "Das waren über 45 Sekunden mit gehaltener Taste. So lange nehme ich nicht als Auftrag, "
        "das schützt vor einer "
        "klemmenden Taste. Bitte in kürzeren Stücken.",
        "That was over 45 seconds with the key held. I don't take that as a task, it protects "
        "against a stuck key. "
        "Please speak in shorter pieces.",
    ),
    "taste.klemmt": (
        "Die Sprechtaste ist seit 45 Sekunden gedrückt. Was Sie dabei gesagt haben, nehme ich "
        "nicht als Auftrag, das "
        "schützt vor einer klemmenden Taste. Bitte kürzer sprechen. Bis Sie sie loslassen, höre "
        "ich nur auf {weck}.",
        "The push-to-talk key has been down for 45 seconds. I won't take what you said as a task, "
        "it protects against "
        "a stuck key. Please speak shorter. Until you release it, I only listen for {weck}.",
    ),
    "taste.noch_vier": (
        "Noch 5 Sekunden, dann nehme ich es nicht mehr an. Bitte loslassen.",
        "5 more seconds, then I won't take it. Please let go of the key.",
    ),
    "mikrofon.jetzt": ("Ich höre jetzt über {name}.", "I am listening through {name} now."),
    "mikrofon.gefunden": (
        'Neues Mikrofon: {name}. Mit "Nimm das neue Mikrofon" höre ich darüber.',
        'New microphone: {name}. Say "use the new microphone" and I listen through it.',
    ),
    "mikrofon.welches": ("Ich höre über {name}.", "I am listening through {name}."),
    "mikrofon.standard": ("Windows nimmt als Standard {name}.", "The Windows default is {name}."),
    "mikrofon.auch": ("Auch da: {namen}.", "Also there: {namen}."),
    "mikrofon.nicht_gefunden": (
        "Dieses Mikrofon finde ich nicht. Da sind: {namen}.",
        "I cannot find that microphone. There are: {namen}.",
    ),
    "mikrofon.keines": ("Ich laufe gerade ohne Mikrofon.", "I am running without a microphone."),
    "mikrofon.warte": (
        "Kein Mikrofon da. Stecken Sie eines an, dann geht es von selbst los.",
        "No microphone. Plug one in and I start by myself.",
    ),
    "mikrofon.geht_nicht": (
        "Das Mikrofon {name} lässt sich gerade nicht öffnen.",
        "The microphone {name} does not open right now.",
    ),
    "mikrofon.neu": (
        "Das Mikrofon liefert nichts mehr. Ich starte die Aufnahme neu.",
        "The microphone stopped sending sound. I'm restarting the recording.",
    ),
    "angehalten": ("Angehalten.", "Stopped."),
    "stopp.maus": ("Sie haben die Maus, ich halte an.", "You have the mouse, I'm stopping."),
    "maus.noch": ("Gut, ich warte {n} Minuten.", "All right, I'll wait {n} minutes."),
    "maus.weiter": ("Danke, ich mache weiter.", "Thanks, I'll go on."),
    "fort.weiter": ("Mach weiter", "Go on"),
    "maus.brauche": ("Ich brauche kurz die Maus.", "I need the mouse for a moment."),
    "stopp.grund": ("Ich habe angehalten: {grund}.", "I stopped: {grund}."),
    "programmfehler": (
        "Da ist ein Programmfehler passiert ({name}), ich habe angehalten und höre wieder zu.",
        "A program error happened ({name}). I stopped and I'm listening again.",
    ),
    "beenden": ("Ich beende mich.", "Shutting down."),
    "beenden.frage": ("Nur mich, oder alles?", "Just me, or everything?"),
    "beenden.nichts": ("Gut, ich bleibe.", "Okay, I'm staying."),
    "fenster_gesperrt": ("Dieses Fenster ist gesperrt.", "This window is blocked."),
    # -- at once, without Claude (quick_actions.py) ------------------------------------------------
    "sofort.uhr": ("Es ist {uhr} Uhr.", "It's {uhr}."),
    "sofort.tag": (
        "Heute ist {tag}, der {nr}. {monat} {jahr}.",
        "Today is {tag}, {monat} {nr}, {jahr}.",
    ),
    "sofort.monate": (
        "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember",
        "January|February|March|April|May|June|July|August|September|October|November|December",
    ),
    "sofort.runter": ("Runter", "Down"),
    "sofort.rauf": ("Rauf", "Up"),
    "sofort.ganz_runter": ("Ganz nach unten", "To the bottom"),
    "sofort.ganz_rauf": ("Ganz nach oben", "To the top"),
    "sofort.tab.neu": ("Neuer Tab", "New tab"),
    "sofort.tab.naechster": ("Nächster Tab", "Next tab"),
    "sofort.tab.voriger": ("Vorheriger Tab", "Previous tab"),
    "sofort.tab.zurueck": ("Eine Seite zurück", "Back one page"),
    "sofort.tab.laden": ("Seite neu geladen", "Page reloaded"),
    "sofort.lauter": ("Lauter", "Louder"),
    "sofort.leiser": ("Leiser", "Quieter"),
    "sofort.ton_aus": ("Ton aus", "Sound off"),
    "sofort.ton_an": ("Ton an", "Sound on"),
    "sofort.musik.pause": ("Pause", "Paused"),
    "sofort.musik.weiter": ("Weiter", "Playing"),
    "sofort.musik.naechstes": ("Nächstes Lied", "Next song"),
    "sofort.gross": ("Fenster gross", "Window maximized"),
    "sofort.klein": ("Fenster minimiert", "Window minimized"),
    "sofort.vorn": ("{name} ist vorn", "{name} is in front"),
    # calling, hanging up, mute and unmute (phone_calls.py)
    "anruf.klingelt": ("Es klingelt bei {name}", "Ringing {name}"),
    "anruf.gedrueckt": (
        "Ich habe {name} in {programm} angerufen, sehe aber nicht, ob es klingelt.",
        "I called {name} in {programm}, but I can't see whether it is ringing.",
    ),
    "anruf.schon": ("Der Anruf mit {name} läuft schon.", "The call with {name} is already on."),
    "anruf.laeuft": (
        "In {programm} läuft noch ein anderer Anruf. Soll ich trotzdem {name} anrufen?",
        "There is still another call in {programm}. Shall I call {name} anyway?",
    ),
    "anruf.welcher": ("Wen meinen Sie: {namen}?", "Who do you mean: {namen}?"),
    "anruf.aehnlich": (
        "{name} finde ich in {programm} nicht. Meinen Sie «{wer}»?",
        "I can't find {name} in {programm}. Do you mean «{wer}»?",
    ),
    "anruf.leg_auf": ("Leg auf", "Hang up"),
    "anruf.klingelt_noch": (
        "Ich finde keinen Knopf zum Auflegen. Klingelt es noch, legen Sie bitte selbst auf.",
        "I can't find a button to hang up. If it is still ringing, please hang up yourself.",
    ),
    "anruf.niemand": (
        "In {programm} finde ich niemanden namens {name}. Wie heisst die Person dort?",
        "I can't find anyone called {name} in {programm}. What is their name there?",
    ),
    "anruf.aufgelegt": ("Aufgelegt", "Hung up"),
    "anruf.stumm": ("Stumm", "Muted"),
    "anruf.laut": ("Nicht mehr stumm", "Unmuted"),
    "anruf.schon_stumm": ("Schon stumm", "Already muted"),
    "anruf.schon_laut": ("War gar nicht stumm", "Wasn't muted"),
    "anruf.umgeschaltet": (
        "Umgeschaltet. {programm} sagt mir aber nicht, ob das Mikrofon jetzt an ist.",
        "Switched. But {programm} doesn't tell me whether the microphone is on now.",
    ),
    "aktion.anruf": ("Anruf bei «{name}»", "Call to «{name}»"),
    "karte.frage.anruf": ("Soll ich «{name}» anrufen?", "Shall I call «{name}»?"),
    "karte.gleich.anruf": ("Ich rufe gleich «{name}» an", "About to call «{name}»"),
    "grund.rechte_datei": (
        "ändert die Datei, in der steht, was ich darf",
        "changes the file that says what I may do",
    ),
    "grund.mein_ordner": (
        "ändert etwas in meinem eigenen Ordner",
        "changes something in my own folder",
    ),
    "grund.ordner_unklar": (
        "fügt Dateien ein, und Windows nennt den Ordner nicht",
        "pastes files, and Windows doesn't name the folder",
    ),
    "grund.biegt_um": (
        "ändert, was diese Verknüpfung startet",
        "changes what this shortcut starts",
    ),
    "grund.anruf": (
        "Dieser Anruf steht so nicht im Auftrag",
        "This call was not asked for like this",
    ),
    "keine_markierung": ("Ich finde keine Markierung.", "I can't find any selected text."),
    "markierung.frage": ("Was ist das?", "What is this?"),
    "erledigt": ("Erledigt.", "Done."),
    "kein_ergebnis": ("Kein Ergebnis.", "No result."),
    # -- fixed commands ---------------------------------------------------------------------------
    "kosten.satz": (
        "Der letzte Auftrag über die API kostete etwa {cent} Cent, heute zusammen {tag} Dollar.",
        "The last task over the API cost about {cent} cents, {tag} dollars today in total.",
    ),
    "kosten.abo": (
        "Gerade läuft alles über das Abo, das zählt zum Kontingent.",
        "Right now everything runs on the subscription, which counts toward your quota.",
    ),
    "kosten.lokal": (
        "Gerade läuft alles lokal, das ist gratis.",
        "Right now everything runs locally, which is free.",
    ),
    # What is left of the subscription (subscription_brain.quota_sentence). It is always the state
    # after the last task: other devices use it too without Morph learning of it
    "kontingent.unbekannt": (
        "Den Stand kenne ich erst nach dem nächsten Auftrag über das Abo.",
        "I'll only know that after the next task on the subscription.",
    ),
    "kontingent.satz": (
        "Stand nach dem letzten Auftrag: {teile}.",
        "As of the last task: {teile}.",
    ),
    "kontingent.five_hour": (
        "{n} Prozent vom 5-Stunden-Fenster verbraucht{neu}",
        "{n} percent of the 5-hour window used{neu}",
    ),
    "kontingent.seven_day": (
        "{n} Prozent von der Woche verbraucht{neu}",
        "{n} percent of the week used{neu}",
    ),
    "kontingent.five_hour.erneuert": (
        "das 5-Stunden-Fenster ist seither erneuert",
        "the 5-hour window has renewed since",
    ),
    "kontingent.seven_day.erneuert": (
        "die Woche ist seither erneuert",
        "the week has renewed since",
    ),
    "kontingent.neu": (" (neu ab {wann})", " (renews {wann})"),
    "kontingent.leer": ("Das Kontingent ist aufgebraucht{neu}.", "Your quota is used up{neu}."),
    "kontingent.ohne_zahl": (
        "Es ist noch Kontingent da. Wie viel, meldet das Abo gerade nicht.",
        "There is quota left. The subscription does not say how much right now.",
    ),
    "kontingent.uhr": ("{uhr} Uhr", "at {uhr}"),
    "kontingent.tag": ("{tag} {uhr} Uhr", "on {tag} at {uhr}"),
    "kontingent.tage": (
        "Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag",
        "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday",
    ),
    "schnell.an": (
        "Schnellmodus an, das kostet mit Opus doppelt.",
        "Fast mode on, that costs double with Opus.",
    ),
    "schnell.wirkt_nicht": (
        "Gemerkt, aber der Schnellmodus wirkt nur über die API mit Opus 5.5. Sonst hilft «Denk ab "
        "jetzt immer schnell».",
        "Noted, but fast mode only works through the API with Opus 5.5. Otherwise «Always think "
        "fast» helps.",
    ),
    "schnell.aus": ("Schnellmodus aus.", "Fast mode off."),
    "modell": ("Ab jetzt denke ich mit {name}.", "From now on I think with {name}."),
    "modell.neues_opus": (
        "Ich denke jetzt mit Opus 5.6. Auf Wunsch gehe ich auf {davor} zurück.",
        "I now think with Opus 5.6. I can go back to {davor} if you like.",
    ),
    "modell.fable": (
        " Das ist experimentell und kostet doppelt so viel wie Opus.",
        " That is experimental and costs twice as much as Opus.",
    ),
    "denken.gruendlich": (
        "Ab jetzt denke ich gründlich, das dauert länger.",
        "From now on I think harder, that takes longer.",
    ),
    "denken.schnell": ("Ab jetzt denke ich schnell.", "From now on I think fast."),
    "denken.mittel": (
        "Ab jetzt denke ich mittel, Stufe zwei von fünf.",
        "From now on I think at medium, level two of five.",
    ),
    "denken.extra": (
        "Ab jetzt denke ich extra gründlich, Stufe vier von fünf. Das dauert und braucht mehr "
        "Kontingent.",
        "From now on I think extra hard, level four of five. That takes time and more of your "
        "quota.",
    ),
    "denken.max": (
        "Ab jetzt denke ich mit voller Kraft. Das dauert lange und braucht viel Kontingent.",
        "From now on I think at full power. That is slow and uses a lot of your quota.",
    ),
    "denken.oben": (
        "Mehr geht nicht, ich denke schon mit voller Kraft.",
        "That is the most I can do, I already think at full power.",
    ),
    "denken.unten": (
        "Weniger geht nicht, ich denke schon so schnell wie möglich.",
        "I already think as fast as I can.",
    ),
    "denken.nicht_lokal": (
        " Das gilt für API und Abo, das lokale Modell kennt es nicht.",
        " That applies to the API and the subscription, the local model doesn't know it.",
    ),
    "konto.zweit": ("Ab jetzt mit dem {name}.", "From now on with the {name}."),
    "konto.privat": (
        "Ab jetzt mit Ihrem privaten Konto.",
        "From now on with your private account.",
    ),
    "konto.privat_name": ("private Konto", "private account"),
    "konto.schluessel_fehlt": (
        "Für das {name} fehlt der API-Schlüssel. Die Anleitung steht im Fenster.",
        "The API key for the {name} is missing. The instructions are in the window.",
    ),
    "konto.anmelden": (
        "Für das {name} muss Claude Code einmal angemeldet werden. Die Anleitung steht im Fenster.",
        "For the {name}, Claude Code has to be logged in once. The instructions are in the window.",
    ),
    "weg.api_fehlt.abo": (
        "Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim Abo.",
        "The API key is missing. The instructions are in the window. I'm staying on the "
        "subscription.",
    ),
    "weg.api_fehlt.lokal": (
        "Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim lokalen "
        "Modell.",
        "The API key is missing. The instructions are in the window. I'm staying on the local "
        "model.",
    ),
    "weg.api_fehlt.sonst": (
        "Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim "
        "bisherigen Weg.",
        "The API key is missing. The instructions are in the window. I'm staying on the current "
        "path.",
    ),
    "weg.zweit_abmeldet": (
        "Das {name} ist in Claude Code noch nicht angemeldet. Die Anleitung steht im Fenster.",
        "The {name} is not logged in to Claude Code yet. The instructions are in the window.",
    ),
    "weg.claude_fehlt": (
        "Für das Abo fehlt Claude Code auf diesem PC. Die Anleitung steht im Fenster. Ich bleibe "
        "bei der API.",
        "Claude Code is missing on this PC for the subscription. The instructions are in the "
        "window. "
        "I'm staying on the API.",
    ),
    "weg.abo": (
        "Ab jetzt über das Abo, das zählt zum Kontingent.",
        "From now on through the subscription, that counts toward your quota.",
    ),
    "weg.api": (
        "Ab jetzt über die API mit Guthaben.",
        "From now on through the API, using credits.",
    ),
    "weg.lokal": (
        "Ab jetzt mit dem lokalen Modell, gratis und langsamer.",
        "From now on with the local model, free and slower.",
    ),
    "ohr.immer": (
        "Ab jetzt höre ich immer zu, jeder Satz ist ein Auftrag. Der Rand leuchtet magenta. "
        "Zurück mit: nur noch auf {weck}.",
        "From now on I listen all the time, every sentence is a task. The edge glows magenta. "
        "Back with: only listen for {weck}.",
    ),
    "ohr.frei": (
        "Ab jetzt reden Sie einfach. Ich verstehe aus dem Zusammenhang, wann Sie mich meinen. "
        "Zurück mit: nur noch auf {weck}.",
        "From now on just talk. I understand from the context when you mean me. Back with: only "
        "listen for {weck}.",
    ),
    "ohr.frei_zeigt": (
        "Ab jetzt reden Sie einfach. Fühle ich mich gemeint, sehen Sie einen kleinen Punkt an "
        "mir. Tun werde ich noch nichts, dafür gibt es den Schalter «Ohne Namen handeln». Mit "
        "{weck} geht alles wie bisher.",
        "From now on just talk. When I think you mean me, you see a small dot next to me. I won't "
        "act yet; the switch «Act without its name» does that. With {weck} everything works as "
        "before.",
    ),
    "ohr.taste": (
        "Ab jetzt höre ich nur noch zu, wenn Sie {taste} halten.",
        "From now on I only listen while you hold {taste}.",
    ),
    "ohr.weckwort": (
        "Ab jetzt höre ich nur noch auf {weck}.",
        "From now on I only listen for {weck}.",
    ),
    "video.geht_nicht": (
        "Der Videomodus geht gerade nicht: Die Figur hat nicht geantwortet. Er bleibt aus.",
        "Video mode doesn't work right now: the figure didn't answer. It stays off.",
    ),
    "video.an": (
        "Aufnahmen wie OBS zeigen jetzt die Figur. Solange das so ist, liegt ein feiner Rand um "
        "den Bildschirm, den nur Sie sehen.",
        "Recordings like OBS now show the figure. As long as they do, a thin edge runs around the "
        "screen that only you can see.",
    ),
    "video.stumm": (
        " Ich bin dabei stumm und schreibe nur, ausser Sie wollen, dass ich auch im Video rede.",
        " I'm muted meanwhile and only write, unless you want me to talk in the video, too.",
    ),
    "video.aus": (
        "Gut, Aufnahmen zeigen die Figur nicht mehr.",
        "All right, recordings no longer show the figure.",
    ),
    "video.jetzt_an": ("Aufnahmen zeigen jetzt die Figur.", "Recordings now show the figure."),
    "video.jetzt_stumm": (
        "Aufnahmen zeigen jetzt die Figur, und ich bin stumm.",
        "Recordings now show the figure, and I'm silent.",
    ),
    "video.aus_offen": (
        "Videomodus aus. Die Figur hat es noch nicht bestätigt, Bilder mache ich bis dahin nur "
        "mit ihrer Bestätigung.",
        "Video mode off. The figure hasn't confirmed it yet; until it does, I only take "
        "screenshots with its "
        "confirmation.",
    ),
    "uhr.an": (
        "Stoppuhr an. Sie läuft vom Ende Ihres Satzes bis zu meiner ersten Aktion.",
        "Stopwatch on. It runs from the end of your sentence to my first action.",
    ),
    "uhr.aus": ("Stoppuhr aus.", "Stopwatch off."),
    "uhr.titel": ("Satzende bis erste Aktion", "End of sentence to first action"),
    "uhr.median": ("Median {wert} aus {n} Aufträgen", "Median {wert} of {n} tasks"),
    "schirm.links": (
        "Ab jetzt arbeite ich auf dem linken Bildschirm.",
        "From now on I work on the left screen.",
    ),
    "schirm.rechts": (
        "Ab jetzt arbeite ich auf dem rechten Bildschirm.",
        "From now on I work on the right screen.",
    ),
    "schirm.haupt": (
        "Ab jetzt arbeite ich auf dem Hauptbildschirm.",
        "From now on I work on the main screen.",
    ),
    "schirm.maus": (
        "Ab jetzt arbeite ich auf dem Bildschirm, auf dem die Maus ist.",
        "From now on I work on the screen where the mouse is.",
    ),
    # What they are called follows from where they are (window_layouts.screen_names)
    "schirm.jetzt": ("Ab jetzt arbeite ich {wo}.", "From now on I work {wo}."),
    "schirm.wechsel": (
        "Das ist {wo} offen, ich mache dort weiter.",
        "That's open {wo}, so I'll continue there.",
    ),
    "schirm.gibt_nicht": (
        "So einen gibt es hier nicht. Ihre Bildschirme stehen {liste}.",
        "There is no such screen here. Yours are {liste}.",
    ),
    "schirm.nur_einer": (
        "Sie haben nur diesen einen Bildschirm.",
        "You only have this one screen.",
    ),
    "schirm.und": ("und", "and"),
    "schirm.auf.links": ("auf dem linken Bildschirm", "on the left screen"),
    "schirm.auf.rechts": ("auf dem rechten Bildschirm", "on the right screen"),
    "schirm.auf.mitte": ("auf dem mittleren Bildschirm", "on the middle screen"),
    "schirm.auf.oben": ("auf dem oberen Bildschirm", "on the top screen"),
    "schirm.auf.unten": ("auf dem unteren Bildschirm", "on the bottom screen"),
    "schirm.auf.haupt": ("auf dem Hauptbildschirm", "on the main screen"),
    "schirm.auf.links_oben": ("auf dem Bildschirm links oben", "on the top left screen"),
    "schirm.auf.rechts_oben": ("auf dem Bildschirm rechts oben", "on the top right screen"),
    "schirm.auf.mitte_oben": ("auf dem Bildschirm oben in der Mitte", "on the top middle screen"),
    "schirm.auf.links_unten": ("auf dem Bildschirm links unten", "on the bottom left screen"),
    "schirm.auf.rechts_unten": ("auf dem Bildschirm rechts unten", "on the bottom right screen"),
    "schirm.auf.mitte_unten": (
        "auf dem Bildschirm unten in der Mitte",
        "on the bottom middle screen",
    ),
    "schirm.auf.links_mitte": (
        "auf dem Bildschirm links in der Mitte",
        "on the middle left screen",
    ),
    "schirm.auf.rechts_mitte": (
        "auf dem Bildschirm rechts in der Mitte",
        "on the middle right screen",
    ),
    "schirm.auf.mitte_mitte": ("auf dem Bildschirm ganz in der Mitte", "on the center screen"),
    "schirm.auf.nr_links": ("auf dem {nr}. Bildschirm von links", "on screen {nr} from the left"),
    "schirm.auf.nr_oben": ("auf dem {nr}. Bildschirm von oben", "on screen {nr} from the top"),
    "schirm.kurz.links": ("links", "left"),
    "schirm.kurz.rechts": ("rechts", "right"),
    "schirm.kurz.mitte": ("in der Mitte", "middle"),
    "schirm.kurz.oben": ("oben", "top"),
    "schirm.kurz.unten": ("unten", "bottom"),
    "schirm.kurz.links_oben": ("links oben", "top left"),
    "schirm.kurz.rechts_oben": ("rechts oben", "top right"),
    "schirm.kurz.links_unten": ("links unten", "bottom left"),
    "schirm.kurz.rechts_unten": ("rechts unten", "bottom right"),
    "anordnen.fertig": (
        "{links} links, {rechts} rechts.",
        "{links} on the left, {rechts} on the right.",
    ),
    "anordnen.weg": (
        "{name} finde ich nicht, ich gebe den Auftrag an Claude.",
        "I can't find {name}, I'm handing the task to Claude.",
    ),
    "fest.geschlossen": ("{name} ist zu.", "{name} is closed."),
    "blase.gewischt": ("Weggewischt", "Wiped"),
    # -- with the mouse (controls.py): buttons of the card, controls at the figure ---------------
    "bedien.ja": ("Ja", "Yes"),
    "bedien.nein": ("Nein", "No"),
    "bedien.abbrechen": ("Abbrechen", "Cancel"),
    "bedien.fertig": ("Fertig", "Done"),
    "bedien.ja.abschicken": ("Senden", "Send"),
    "bedien.ja.abschicken_an": ("Senden", "Send"),
    "bedien.ja.loeschen": ("Löschen", "Delete"),
    "bedien.ja.terminal": ("Ausführen", "Run"),
    "bedien.ja.starten": ("Starten", "Start"),
    "bedien.ja.oeffnen": ("Öffnen", "Open"),
    "bedien.ja.seite": ("Öffnen", "Open"),
    "bedien.halt": ("Anhalten", "Stop"),
    "bedien.tippen": ("Eintippen", "Type"),
    "bedien.einstellungen": ("Einstellungen", "Settings"),
    "bedien.zu_tafel": ("Tafel weg", "Close board"),
    "bedien.zu_zettel": ("Merkzettel weg", "Close note"),
    "bedien.zu_tippen_zu": ("Schliessen", "Close"),
    "bedien.zu_figur_weg": ("Geh weg", "Go away"),
    "bedien.zu_sonst": ("Weg", "Close"),
    "bedien.klick.name": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.klick.immer": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.klick.frei": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.klick.frei_name": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.klick.taub": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.klick.aus": ("Klick: wieder zuhören", "Click: listen again"),
    "bedien.klick.taste": ("Klick: Mikrofon aus", "Click: microphone off"),
    "bedien.kurz.zweimal": ("zweimal {taste}", "{taste} twice"),
    "bedien.kurz.esc": ("Esc", "Esc"),
    "bedien.aendern": (
        "Etwas ändern? {taste} halten und sagen, was anders sein soll.",
        "Want something changed? Hold {taste} and say what should be different.",
    ),
    "bedien.taste.rshift": ("⇧", "⇧"),
    "bedien.taste.rctrl": ("Strg", "Ctrl"),
    "bedien.taste.ralt": ("Alt Gr", "AltGr"),
    "bedien.taste.insert": ("Einfg", "Ins"),
    "bedien.taste.scrolllock": ("Rollen", "ScrLk"),
    "bedien.taste.pause": ("Pause", "Pause"),
    "bedien.hoert.name": ("Hört auf «{weck}»", "Listens for «{weck}»"),
    "bedien.hoert.immer": ("Hört immer zu", "Always listening"),
    "bedien.hoert.frei": ("Hört frei zu", "Listening freely"),
    "bedien.hoert.frei_name": (
        "Hört gerade nur auf «{weck}»",
        "Only listening for «{weck}» right now",
    ),
    "bedien.hoert.aus": ("Hört nur mit der Sprechtaste", "Push-to-talk only"),
    "bedien.hoert.taste": ("Hört nur mit der Sprechtaste", "Push-to-talk only"),
    "bedien.hoert.taub": ("Das Mikrofon liefert nichts", "No sound from the microphone"),
    "bedien.hoert.weg": ("Ohne Mikrofon", "No microphone"),
    "bedien.platzhalter": ("Was soll ich tun?", "What should I do?"),
    "bedien.mikro.aus": (
        "Ich höre nicht mehr mit, nur noch, wenn Sie {taste} halten.",
        "I stopped listening, except while you hold {taste}.",
    ),
    "bedien.mikro.an": ("Ich höre wieder auf «{weck}».", "I'm listening for «{weck}» again."),
    "bedien.mikro.immer": ("Ich höre wieder zu.", "I'm listening again."),
    "bedien.mikro.taste": (
        "Ich höre wieder, sobald Sie {taste} halten.",
        "I'm listening again whenever you hold {taste}.",
    ),
    "bedien.eingespielt": (
        "Das kam nicht von Ihrer Tastatur, darum lasse ich es.",
        "That did not come from your keyboard, so I'm leaving it.",
    ),
    "bedien.kein_fokus": (
        "Eintippen geht hier gerade nicht, vorn steht wohl ein Fenster mit Administratorrechten. "
        "Sobald ein anderes vorn ist, geht es.",
        "Typing does not work here right now, the window in front probably runs as administrator. "
        "It works again as soon as another one is in front.",
    ),
    "kopie.da": ("Kopiert. Strg+V fügt es ein.", "Copied. Ctrl+V pastes it."),
    "kopie.eingefuegt": ("Eingefügt.", "Pasted."),
    "kopie.schwarz": (
        "Ein Teil ist schwarz, dahinter liegt ein gesperrtes Fenster.",
        "Part of it is black, there is a blocked window behind it.",
    ),
    "kopie.geht_nicht": (
        "Davon liess sich gerade kein Bild machen.",
        "I couldn't take a picture of that just now.",
    ),
    "kopie.hier_nicht": ("Hier konnte ich es nicht einfügen.", "I couldn't paste it here."),
    "zettel.aus": (
        "Merkzettel ausgeblendet. «Merkzettel zeigen» holt ihn zurück, «Merkzettel löschen» legt "
        "ihn weg.",
        "Notes hidden. «Show my notes» brings them back, «Delete my notes» removes them.",
    ),
    "zettel.weg": (
        "Der Merkzettel ist weg. «Hol den Merkzettel zurück» bringt ihn wieder.",
        "The note is gone. «Bring back my note» restores it.",
    ),
    "zettel.weg_alle": (
        "Alle {n} Merkzettel sind weg. «Hol den Merkzettel zurück» bringt sie einzeln wieder.",
        "All {n} notes are gone. «Bring back my note» restores them one by one.",
    ),
    "stress.start": (
        "Stresstest. Frei sind {frei} von {ganz} GB. Das dauert ein paar Minuten und kostet "
        "nichts.",
        "Stress test. {frei} of {ganz} GB are free. This takes a few minutes and costs nothing.",
    ),
    "stress.hoeren": ("Sätze erkennen", "Recognizing sentences"),
    "stress.buehne": ("Tafeln zeichnen", "Drawing boards"),
    "stress.helfer": ("Helferfenster", "Helper windows"),
    "stress.lokal": ("Lokales Modell", "Local model"),
    "stress.zeile": (
        "{name}, {n} Mal: Morph vorher {vorher} GB, nachher {nachher} GB, am wenigsten frei "
        "{frei} GB.",
        "{name}, {n} times: Morph before {vorher} GB, after {nachher} GB, lowest free memory "
        "{frei} GB.",
    ),
    "stress.vram": (
        "Grafikkarte frei: {vorher}, dann {nachher} GB.",
        "GPU free: {vorher}, then {nachher} GB.",
    ),
    "stress.knapp": (
        "Abgebrochen, weil der Speicher knapp wurde.",
        "Stopped because memory was getting low.",
    ),
    "stress.ging_nicht": ("Ging hier nicht: {grund}", "Did not work here: {grund}"),
    "stress.waechst": (
        "Wächst weiter, zuletzt um {mb} MB: Das kann ein Leck sein.",
        "Keeps growing, {mb} MB at the end: this may be a leak.",
    ),
    "stress.gut": (
        "Fertig, nichts wächst weiter. Zahlen in stresstest.json im Datenordner.",
        "Done, nothing keeps growing. Numbers in stresstest.json in the data folder.",
    ),
    "stress.schlecht": (
        "Fertig, etwas war auffällig (siehe oben). Zahlen in stresstest.json im Datenordner.",
        "Done, something stood out (see above). Numbers in stresstest.json in the data folder.",
    ),
    # "Prüf dich" (self_test.py): what Morph says, and the report. kon.s.n: names of the checks, d:
    # measured, f: does not work, a: left out, w: details
    "kon.s.anfang": (
        "Ich prüfe mich jetzt rund eine Minute lang selbst, bitte lassen Sie Maus und Tastatur so "
        "lange in Ruhe.",
        "I'm checking myself now for about a minute, please leave the mouse and keyboard alone "
        "until then.",
    ),
    "kon.s.fenster": (
        "Morph prüft sich selbst. Anhalten: «Stopp» sagen oder die Stopp-Taste drücken ({taste}).",
        "Morph is checking itself. To halt: say «Stop» or press the stop key ({taste}).",
    ),
    "kon.s.schritt": ("Prüfe mich, {i} von {n}: {name}", "Checking myself, {i} of {n}: {name}"),
    "kon.s.spiel": (
        "Gerade läuft ein Spiel im Vollbild. Danach prüfe ich mich gern.",
        "A full-screen game is running. I'll gladly check myself afterwards.",
    ),
    "kon.s.gestoppt": (
        "Gestoppt. Was bis dahin geprüft war, steht in {datei}.",
        "Stopped. What was checked until then is in {datei}.",
    ),
    "kon.s.kaputt": (
        "Der Selbsttest selbst ist abgebrochen ({name}). Der Grund steht im Protokoll.",
        "The self-test itself broke off ({name}). The reason is in the log.",
    ),
    "kon.s.alles_gut": ("Fertig, alles geht.", "Done, everything works."),
    "kon.s.alles_gut_bis": (
        "Fertig, alles Geprüfte geht, {n} Dinge liessen sich hier nicht prüfen.",
        "Done, everything checked works, {n} things could not be checked here.",
    ),
    "kon.s.alles_gut_bis_einer": (
        "Fertig, alles Geprüfte geht, eines liess sich hier nicht prüfen.",
        "Done, everything checked works, one thing could not be checked here.",
    ),
    "kon.s.eines": ("Fertig, eines geht nicht: {was}.", "Done, one thing does not work: {was}."),
    "kon.s.einige": (
        "Fertig, {n} Dinge gehen nicht: {was}.",
        "Done, {n} things do not work: {was}.",
    ),
    "kon.s.und_mehr": ("und weitere", "and more"),
    "kon.s.liegt": (
        "Der Bericht liegt als {datei} im Datenordner.",
        "The report is {datei} in the data folder.",
    ),
    "kon.s.liegt_in": ("Der Bericht liegt hier: {pfad}.", "The report is here: {pfad}."),
    "kon.s.oeffnen": ("Soll ich den Ordner öffnen?", "Shall I open the folder?"),
    "kon.s.befehl_zeigen": ("Zeig deinen Prüfbericht", "Show your check report"),
    "kon.s.offen": ("Der Ordner ist offen: {datei}", "The folder is open: {datei}"),
    "kon.s.keiner": (
        "Es gibt noch keinen Bericht. Soll ich mich prüfen?",
        "There is no report yet. Shall I check myself?",
    ),
    "kon.s.satz": (
        "Guten Tag, ich prüfe gerade meine Ohren.",
        "Good afternoon, I am testing my hearing.",
    ),
    "kon.s.titel": ("Prüfbericht von Morph", "Check report from Morph"),
    "kon.s.abgebrochen": ("angehalten", "stopped"),
    "kon.s.zahl": (
        "Geht: {geht}. Geht nicht: {nicht}. Ausgelassen: {aus}.",
        "Works: {geht}. Does not work: {nicht}. Skipped: {aus}.",
    ),
    "kon.s.kopf.geht": ("GEHT", "WORKS"),
    "kon.s.kopf.geht_nicht": ("GEHT NICHT", "DOES NOT WORK"),
    "kon.s.kopf.ausgelassen": ("AUSGELASSEN", "SKIPPED"),
    "kon.s.kopf.angaben": ("ANGABEN", "DETAILS"),
    "kon.s.stelle": ("Stelle im Code", "Place in the code"),
    "kon.s.privat": (
        "In diesem Bericht stehen keine Fenstertitel, keine gesprochenen Sätze und keine "
        "Schlüssel. Morph schickt ihn niemandem.",
        "This report contains no window titles, no spoken sentences and no keys. Morph sends it "
        "to nobody.",
    ),
    "kon.s.ja": ("ja", "yes"),
    "kon.s.nein": ("nein", "no"),
    "kon.s.immer": ("hört immer zu", "always listening"),
    "kon.s.frei": ("hört frei zu", "listens freely"),
    "kon.s.weckwort": ("Weckwort", "wake word"),
    "kon.s.prozessor": ("auf dem Prozessor", "on the CPU"),
    "kon.s.karte": ("auf der Grafikkarte", "on the GPU"),
    "kon.s.zeichnet": ("zeichnet:", "draws:"),
    "kon.s.fenster_name": ("Testfenster", "test window"),
    "kon.s.buehne_name": ("Bühne des Tests", "test overlay"),
    "kon.s.schirm": (
        "{nr}: {b}x{h} bei ({l},{o}), {prozent} %",
        "{nr}: {b}x{h} at ({l},{o}), {prozent} %",
    ),
    "kon.s.ram": (
        "{ram} GB Arbeitsspeicher, {vram} GB auf der Grafikkarte",
        "{ram} GB of RAM, {vram} GB on the GPU",
    ),
    "kon.s.mikrofon": (
        "{name}; Standard von Windows: {standard}; fest eingestellt: {fest}",
        "{name}; Windows default: {standard}; set by name: {fest}",
    ),
    "kon.s.stimme": ("{name}, zu hören: {an}", "{name}, audible: {an}"),
    "kon.s.einstellungen": (
        "Sprache {sprache}, {modus}, Videomodus: {video}, Persistent-Modus: {persistent}, "
        "Bildschirm: {schirm}, Sprechtaste {taste}, Stopp-Taste {stopp}",
        "language {sprache}, {modus}, video mode: {video}, persistent mode: {persistent}, screen: "
        "{schirm}, push-to-talk key {taste}, stop key {stopp}",
    ),
    "kon.s.n.stimme": ("Stimme", "Voice"),
    "kon.s.n.ordner": ("Datenordner", "Data folder"),
    "kon.s.n.dateien": ("Dateien ordnen", "Sorting files"),
    "kon.s.n.speicher": ("Speicher", "Memory"),
    "kon.s.n.claude": ("Claude", "Claude itself"),
    "kon.s.n.verbraucher": ("Speicher je Programm", "Memory per program"),
    "kon.s.n.schirmnamen": ("Namen der Bildschirme", "Names of the screens"),
    "kon.s.n.app": ("Fenster der App", "App window"),
    "kon.s.n.mikrofon": ("Mikrofon", "Microphone"),
    "kon.s.n.erkennung": ("Spracherkennung", "Speech recognition"),
    "kon.s.n.bild": ("Bildschirmfoto", "Screenshot"),
    "kon.s.n.sperre": ("Gesperrte Fenster", "Blocked windows"),
    "kon.s.n.buehne": ("Figur und Zeichnungen", "Figure and drawings"),
    "kon.s.n.video": ("Videomodus", "Video mode"),
    "kon.s.n.tafel": ("Tafel", "Board"),
    "kon.s.n.modell": ("3D-Modell", "3D model"),
    "kon.s.n.bildablage": ("Bild in der Zwischenablage", "Picture in the clipboard"),
    "kon.s.n.maushand": ("Hand oder Programm", "Hand or program"),
    "kon.s.d.maushand": (
        "setzt ein Programm den Zeiger, hält ihn das nicht an",
        "a program moving the pointer does not stop it",
    ),
    "kon.s.f.maushand": (
        "Setzt ein Programm den Zeiger, hält er es für eine Hand (Art: {was}) und wartet unnötig.",
        "When a program moves the pointer, it takes that for a hand (kind: {was}) and waits for "
        "nothing.",
    ),
    "kon.s.f.maushand_stumm": (
        "Windows sagt nicht, wann zuletzt etwas eingegeben wurde. Er erkennt Ihre Hand dann nur "
        "an der Bewegung der Maus.",
        "Windows does not say when there last was any input. It then recognizes your hand only by "
        "the mouse moving.",
    ),
    "kon.s.n.zittern": ("Maus in Ruhe", "Mouse at rest"),
    "kon.s.n.klick": ("Mausklick", "Mouse click"),
    "kon.s.n.knoepfe": ("Knöpfe mit der Maus", "Buttons for the mouse"),
    "kon.s.n.eingabefeld": ("Eintippen an der Figur", "Typing at the figure"),
    "kon.s.n.felder": ("Felder erkennen", "Recognizing fields"),
    "kon.s.n.tippen": ("Tippen", "Typing"),
    "kon.s.n.einfuegen": ("Text einfügen", "Pasting text"),
    "kon.s.n.ziehen": ("Ziehen mit der Maus", "Dragging"),
    "kon.s.n.stopp": ("Escape und Stopp-Taste", "Escape and stop key"),
    "kon.s.n.aufgeraeumt": ("Danach wie vorher", "Everything back in place"),
    "kon.s.n.ton": ("Wer macht Ton", "Who makes sound"),
    "kon.s.n.zweisprachig": ("Deutsch oder Englisch", "German or English"),
    "kon.s.n.kopie": ("Tafel kopieren", "Copying the board"),
    "kon.s.n.entwurf": ("Steht der Text noch da", "Is the text still there"),
    "kon.s.n.schirme": ("Tafel auf den anderen Bildschirm", "Board to the other screen"),
    "kon.s.n.folge": ("Mehrere Schritte beim Namen", "Several steps by name"),
    "kon.s.n.terminal": ("Befehle im Terminal", "Commands in the terminal"),
    "kon.s.n.konsole": ("Klassische Konsole", "Classic console"),
    "kon.s.a.ein_schirm": (
        "Es ist nur ein Bildschirm angeschlossen.",
        "Only one screen is connected.",
    ),
    "kon.s.d.schirme": (
        "umgezogen in {ms} ms, nie auf beiden zugleich, am alten Ort ist nichts mehr, und "
        "kopieren geht auf beiden",
        "moved in {ms} ms, never on both at once, nothing left behind, and copying works on both",
    ),
    "kon.s.f.schirme_beide": (
        "Die Tafel steht {ms} ms nach dem Umzug auf beiden Bildschirmen zugleich.",
        "The board is on both screens at once, {ms} ms into the move.",
    ),
    "kon.s.f.schirme_nicht": (
        "Die Tafel kommt auf dem anderen Bildschirm nicht an.",
        "The board does not arrive on the other screen.",
    ),
    "kon.s.f.schirme_rest": (
        "Am alten Ort bleibt etwas von der Tafel stehen.",
        "Something of the board is left in the old place.",
    ),
    "kon.s.d.folge": (
        "drei Schritte in {ms} ms, ein Knopf beim Namen gefunden in {suche} ms",
        "three steps in {ms} ms, a button found by name in {suche} ms",
    ),
    "kon.s.f.folge_suche": (
        "Windows sucht nicht selbst nach einem Namen. Mehrere Schritte auf einmal gehen dann nur "
        "langsam.",
        "Windows does not search for a name itself. Several steps at once are then slow.",
    ),
    "kon.s.f.folge_fund": (
        "Der Knopf wird beim Namen nicht am richtigen Ort gefunden ({n} Funde).",
        "The button is not found by name in the right place ({n} hits).",
    ),
    "kon.s.f.folge_haelt": (
        "Die Schritte liefen nicht durch: {grund}",
        "The steps did not run through: {grund}",
    ),
    "kon.s.f.folge_klick": (
        "Der Klick auf den Knopf kam nicht an.",
        "The click on the button did not arrive.",
    ),
    "kon.s.f.folge_feld": (
        "Windows nennt nicht, was im Feld steht. Dann merkt er nicht, wenn getippter Text fehlt.",
        "Windows does not say what the field contains. Missing typed text then goes unnoticed.",
    ),
    "kon.s.f.karte": (
        "Es kam eine Karte, obwohl es hier nichts zu fragen gibt.",
        "A card came up although there is nothing to ask here.",
    ),
    "kon.s.d.terminal": (
        "{n} Befehle in {ms} ms ohne Karte, jeder bis zum Ende abgewartet ({wo}, bereit nach "
        "{auf} ms, Getipptes zu sehen nach höchstens {echo} s)",
        "{n} commands in {ms} ms without a card, each waited for to its end ({wo}, ready after "
        "{auf} ms, typed text visible after at most {echo} s)",
    ),
    "kon.s.wt": ("eigenes Fenster im Windows Terminal", "own window in Windows Terminal"),
    "kon.s.conhost": (
        "eigenes Fenster der klassischen Konsole",
        "own window of the classic console",
    ),
    "kon.s.d.konsole_gleich": (
        "Es ist die, die dieser PC benutzt: eben geprüft.",
        "It is the one this PC uses: just checked.",
    ),
    "kon.s.a.konsole": (
        "Geht hier nicht, stört aber nicht: Befehle laufen auf diesem PC im Windows Terminal. "
        "{grund}",
        "Does not work here, but nothing depends on it: commands on this PC run in Windows "
        "Terminal. {grund}",
    ),
    "kon.s.a.terminal_auf": (
        "Das eigene Fenster im Windows Terminal war nicht zu finden.",
        "The test's own window in Windows Terminal could not be found.",
    ),
    "kon.s.f.terminal_offen": (
        "Das eigene Fenster im Windows Terminal ging nicht zu.",
        "The test's own window in Windows Terminal did not close.",
    ),
    "kon.s.f.terminal_halt": (
        "{grund} Drei Sekunden später steht dort zuletzt «{zeile}», der Fokus liegt auf «{typ}».",
        "{grund} Three seconds later its last line is «{zeile}», the focus is on «{typ}».",
    ),
    "kon.s.f.terminal_wege": (
        "Menü war offen: {menue}. Danach kommt an: ein Zeichen {zeichen}, eine Taste {taste}, "
        "eine Nachricht {nachricht}.",
        "A menu was open: {menue}. After that arrives: a character {zeichen}, a key {taste}, a "
        "message {nachricht}.",
    ),
    "kon.s.f.terminal_auf": (
        "Das eigene Konsolenfenster ging nicht auf.",
        "The test's own console window did not open.",
    ),
    "kon.s.f.terminal_vorn": (
        "Windows holt das eigene Konsolenfenster nicht nach vorn.",
        "Windows does not bring the test's own console window to the front.",
    ),
    "kon.s.f.terminal_lesen": (
        "Die leere Eingabezeile ist nicht zu erkennen (nennt Windows den Text darin: {da}). Dann "
        "kommt zu jedem Befehl eine Karte.",
        "The empty command line cannot be recognized (does Windows give its text: {da}). A card "
        "then comes up for every command.",
    ),
    "kon.s.d.ton": (
        "Windows nennt die Programme, die gerade klingen ({n}), in {ms} ms",
        "Windows names the programs making sound right now ({n}), in {ms} ms",
    ),
    "kon.s.f.ton_taub": (
        "Meine Stimme klingt, aber Windows meldet keinen Ton von mir. Ein Ja ohne Sprechtaste "
        "bemerkte dann auch kein Video.",
        "My voice is playing, but Windows reports no sound from me. A yes without push-to-talk "
        "would not notice a video either.",
    ),
    "kon.s.f.ton_langsam": (
        "Windows braucht {ms} ms, um zu sagen, wer Ton macht. Dann gilt ein Ja nur noch mit der "
        "Sprechtaste.",
        "Windows takes {ms} ms to say who makes sound. A yes then only counts with push-to-talk.",
    ),
    "kon.s.a.ton_aus": (
        "Ein Ja ohne Sprechtaste ist nicht eingeschaltet.",
        "A yes without push-to-talk is not turned on.",
    ),
    "kon.s.d.zweisprachig": (
        "die Sprache des Satzes erkannt, zu {prozent} % sicher, in {ms} ms",
        "recognized the language of the sentence, {prozent} % sure, in {ms} ms",
    ),
    "kon.s.f.zweisprachig": (
        "Die Frage nach der Sprache geht nicht, englische Sätze kommen dann auf Deutsch an. "
        "Meldung: {grund}",
        "Asking for the language does not work, sentences in the other language then arrive "
        "translated. Message: {grund}",
    ),
    "kon.s.f.zweisprachig_falsch": (
        "Ein Satz in der eingestellten Sprache gilt als die andere (Deutsch {de} %, Englisch {en} "
        "%).",
        "A sentence in the language you set counts as the other one (German {de} %, English {en} "
        "%).",
    ),
    "kon.s.a.zweisprachig": (
        "Nach der Sprache fragt er nur auf der Grafikkarte, und nur, wenn es eingeschaltet ist.",
        "It asks for the language only on the GPU, and only when that is turned on.",
    ),
    "kon.s.d.kopie": (
        "Bild mit {b}x{h} Pixeln in {ms} ms, danach in fremden Aufnahmen wieder weg",
        "picture of {b}x{h} pixels in {ms} ms, gone again from other recordings afterwards",
    ),
    "kon.s.f.kopie_grund": (
        "Durch die kopierte Tafel schimmert der Bildschirm, oder ein Teil ist schwarz (Grund: "
        "{farbe}).",
        "The screen shows through the copied board, or part of it is black (ground: {farbe}).",
    ),
    "kon.s.f.kopie_leer": (
        "Auf dem Bild der Tafel steht nichts.",
        "The picture of the board is empty.",
    ),
    "kon.s.f.kopie_bleibt": (
        "Nach dem Kopieren bleibt die Tafel in fremden Aufnahmen zu sehen.",
        "After copying, the board stays visible in other recordings.",
    ),
    "kon.s.d.entwurf": (
        "merkt, ob das Feld leer ist (Feld gemerkt in {ms} ms)",
        "notices whether the field is empty (field remembered in {ms} ms)",
    ),
    "kon.s.n.tabs": ("Welche Seite ist vorn", "Which page is in front"),
    "kon.s.a.tabs": ("Es ist kein Browserfenster zu sehen.", "No browser window is visible."),
    "kon.s.d.tabs": (
        "Dokument erkannt: {seite} ({ms} ms), Adresse erkannt: {rechner} ({ms2} ms)",
        "document recognized: {seite} ({ms} ms), address recognized: {rechner} ({ms2} ms)",
    ),
    "kon.s.f.tabs": (
        "Windows nennt weder das Dokument noch die Adresse der Seite vorn. Dann kommen im Browser "
        "mehr Karten als nötig, auch wegen eines Texts in einem anderen Tab.",
        "Windows names neither the document nor the address of the page in front. More cards than "
        "necessary appear in the browser then, also because of a text in another tab.",
    ),
    "kon.s.f.entwurf_spur": (
        "Was eben getippt wurde, lässt sich im Feld nicht wiederfinden (Feld erkannt: {was}). "
        "Dann kommen nach dem Tippen mehr Karten als nötig.",
        "What was just typed cannot be found again in the field (field recognized: {was}). More "
        "cards than needed then appear after typing.",
    ),
    "kon.s.f.entwurf_weg": (
        "Der Text steht noch da, gilt aber als weg. Ein Klick könnte ihn dann ohne Karte "
        "abschicken.",
        "The text is still there but counts as gone. A click could then send it without a card.",
    ),
    "kon.s.f.entwurf_da": (
        "Das Feld ist leer, aber er meint, der Text stehe noch da. Dann kommen nach dem Tippen "
        "mehr Karten als nötig.",
        "The field is empty, but the text counts as still there. More cards than needed then "
        "appear after typing.",
    ),
    "kon.s.d.stimme": ("{name}, erster Ton nach {s} s", "{name}, first sound after {s} s"),
    "kon.s.d.ordner": ("lässt sich beschreiben, {gb} GB frei", "can be written to, {gb} GB free"),
    "kon.s.d.speicher": (
        "{frei} von {ganz} GB frei, Morph belegt {ich} GB.",
        "{frei} of {ganz} GB free, Morph uses {ich} GB.",
    ),
    "kon.s.d.verbraucher": (
        "{n} Programme gemessen in {ms} ms, das grösste mit {gb} GB, Morph {ich} GB",
        "{n} programs measured in {ms} ms, the largest with {gb} GB, Morph {ich} GB",
    ),
    "kon.s.d.schirmnamen": (
        "Sie stehen {namen}, und jeder ist unter seinem Namen zu finden.",
        "They stand {namen}, and each one can be found by its name.",
    ),
    "kon.s.d.claude": ("Claude Code {fassung} gefunden", "Claude Code {fassung} found"),
    "kon.s.d.claude_kalt": (
        "Claude Code {fassung} gefunden, startet erst mit dem Auftrag",
        "Claude Code {fassung} found, starts only with the task",
    ),
    "kon.s.d.claude_warm": (
        "Claude Code {fassung}, der nächste steht bereit (gestartet in {ms} ms)",
        "Claude Code {fassung}, the next one is ready (started in {ms} ms)",
    ),
    "kon.s.d.ollama": ("Ollama läuft mit {modell}", "Ollama is running with {modell}"),
    "kon.s.d.app": (
        "Es lädt in {ms} ms, und die Seite antwortet.",
        "It loads in {ms} ms, and the page responds.",
    ),
    "kon.s.d.app_da": (
        "Es war schon geladen, und die Seite antwortet.",
        "It was already loaded, and the page responds.",
    ),
    "kon.s.d.mikrofon": (
        "{name} liefert Ton (Lautstärke {laut}, {s} s gehört). Standard von Windows: {standard}",
        "{name} delivers sound (level {laut}, {s} s heard). Windows default: {standard}",
    ),
    "kon.s.d.erkennung": (
        "{ton} s Ton in {s} s erkannt, zu {prozent} % richtig, {wo}",
        "{ton} s of sound recognized in {s} s, {prozent} % right, {wo}",
    ),
    "kon.s.d.bild": ("Bildschirm {nr}: {b}x{h} in {ms} ms", "screen {nr}: {b}x{h} in {ms} ms"),
    "kon.s.d.sperre": ("auf dem Bild schwarz ({ms} ms)", "black in the picture ({ms} ms)"),
    "kon.s.d.buehne": (
        "bereit nach {s} s, fehlt auf dem Bild für Claude und in fremden Aufnahmen",
        "ready after {s} s, missing from Claude's picture and from other recordings",
    ),
    "kon.s.d.video": (
        "in fremden Aufnahmen zu sehen nach {an} ms, wieder weg nach {aus} ms, nie auf dem Bild "
        "für Claude",
        "visible in other recordings after {an} ms, gone again after {aus} ms, never in Claude's "
        "picture",
    ),
    "kon.s.d.tafel": (
        "steht nach {da} ms, weggewischt nach {weg} ms",
        "up after {da} ms, wiped after {weg} ms",
    ),
    "kon.s.d.modell": (
        "Fassung «{fassung}», {bilder} Bilder je Sekunde, gezeichnet von {karte}.",
        "Version «{fassung}», {bilder} frames per second, drawn by {karte}.",
    ),
    "kon.s.d.ohne_bewegung": (
        "Animationen sind in Windows aus, darum dreht es sich nicht.",
        "Animations are turned off in Windows, so it does not turn.",
    ),
    "kon.s.d.bildablage": (
        "gerechnet in {ms} ms, ein anderes Programm liest es richtig",
        "rendered in {ms} ms, another program reads it correctly",
    ),
    "kon.s.d.zittern": (
        "wandert höchstens {px} Pixel, erlaubt sind {schwelle}",
        "drifts {px} pixels at most, {schwelle} are allowed",
    ),
    "kon.s.d.knoepfe": (
        "hört mit ({n} Ereignisse), ein eigener Klick geht durch und gilt nie als Ja",
        "listening ({n} events), its own click passes through and never counts as a yes",
    ),
    "kon.s.d.klick": (
        "Bildschirm {nr} ({prozent} %): {px} Pixel neben der Mitte",
        "screen {nr} ({prozent} %): {px} pixels off center",
    ),
    "kon.s.d.eingabefeld": (
        "nimmt die Tastatur und gibt sie zurück, {px} Pixel neben dem Platz",
        "takes the keyboard and gives it back, {px} pixels off its place",
    ),
    "kon.s.d.felder": (
        "Feld mit Namen nach {ms} ms, Passwortfeld erkannt, {n} Bedienelemente in {liste} ms",
        "field with its name after {ms} ms, password field recognized, {n} controls in {liste} ms",
    ),
    "kon.s.d.tippen": (
        "{n} Zeichen mit Umlauten und Umbrüchen in {ms} ms",
        "{n} characters with umlauts and line breaks in {ms} ms",
    ),
    "kon.s.d.einfuegen": (
        "{n} Zeichen in {ms} ms am Stück eingefügt, die Zwischenablage war danach wie vorher",
        "{n} characters pasted at once in {ms} ms, the clipboard was the same afterwards",
    ),
    "kon.s.d.ziehen": (
        "losgelassen am richtigen Ort; greift jemand zur Maus, bricht er mit Escape ab, bevor er "
        "loslässt",
        "dropped in the right place; if someone grabs the mouse, it presses Escape before letting "
        "go",
    ),
    "kon.s.d.stopp": (
        "Escape kommt an, die Stopp-Taste greift mitten im Ziehen nach {ms} ms",
        "Escape arrives, the stop key takes effect in the middle of a drag after {ms} ms",
    ),
    "kon.s.d.aufgeraeumt": (
        "Testfenster zu, Zwischenablage, Maus und Einstellungen wie vorher",
        "test window closed, clipboard, mouse and settings as before",
    ),
    "kon.s.f.haengt": (
        "Hängt, nach {s} s aufgegeben. Es stand bei: {wo}",
        "Hangs, given up after {s} s. It was at: {wo}",
    ),
    "kon.s.f.fenster_gross": (
        "Das Testfenster nimmt auf Bildschirm {nr} nicht die richtige Grösse an.",
        "The test window does not take the right size on screen {nr}.",
    ),
    "kon.s.f.nicht_vorn": (
        "Windows holt das Testfenster nicht nach vorn.",
        "Windows does not bring the test window to the front.",
    ),
    "kon.s.f.fremd_vorn": (
        "Ein anderes Fenster ist nach vorn gekommen, darum habe ich nichts mehr angefasst.",
        "Another window came to the front, so I touched nothing more.",
    ),
    "kon.s.f.stimme": (
        "{name}: Nach {s} s ist noch kein Ton gekommen.",
        "{name}: no sound after {s} s.",
    ),
    "kon.s.f.dateien_ort": (
        "Windows nennt mir einen Ordner nicht, oder er liegt im Netz: {orte}.",
        "Windows does not tell me where a folder is, or it is on a network: {orte}.",
    ),
    "kon.s.f.dateien_tunnel": (
        "Ein Tunnel aus dem Ordner hinaus (Junction) steht in der Liste.",
        "A tunnel out of the folder (junction) shows up in the list.",
    ),
    "kon.s.f.dateien_ordnen": (
        "Nach dem Ordnen liegt es nicht so, wie es soll: {ist}.",
        "After sorting, things are not where they should be: {ist}.",
    ),
    "kon.s.f.dateien_zurueck": (
        "Nach dem Zurückholen ist es nicht wie vorher: {ist}.",
        "After undoing, it is not as before: {ist}.",
    ),
    "kon.s.n.papierkorb": ("Papierkorb", "Recycle Bin"),
    "kon.s.d.papierkorb": (
        "eine eigene Datei hineingelegt in {hin} ms, zurückgeholt in {zurueck} ms",
        "put a file of its own in within {hin} ms, brought it back in {zurueck} ms",
    ),
    "kon.s.f.papierkorb_hin": (
        "Die eigene Datei liess sich nicht in den Papierkorb legen: {grund}",
        "My own file did not go to the Recycle Bin: {grund}",
    ),
    "kon.s.f.papierkorb_wo": (
        "Die eigene Datei ist weg, liegt aber nicht im Papierkorb.",
        "My own file is gone, but it is not in the Recycle Bin.",
    ),
    "kon.s.f.papierkorb_zurueck": (
        "Die eigene Datei kam nicht wie vorher aus dem Papierkorb zurück: {grund}",
        "My own file did not come back from the Recycle Bin as before: {grund}",
    ),
    "kon.s.d.dateien": (
        "{n} von {von} Ordnern gefunden, geordnet und zurückgeholt in {ms} ms",
        "found {n} of {von} folders, sorted and undone in {ms} ms",
    ),
    "kon.s.d.dateien_wolke": (
        "(der Desktop liegt in OneDrive oder einer anderen Wolke)",
        "(the desktop is in OneDrive or another cloud)",
    ),
    "kon.s.f.ordner": (
        "Was ich in den Datenordner schreibe, kommt nicht gleich wieder heraus.",
        "What I write to the data folder does not come back the same.",
    ),
    "kon.s.f.platte": (
        "Auf der Festplatte sind nur noch {gb} GB frei.",
        "Only {gb} GB are free on the disk.",
    ),
    "kon.s.f.speicher": ("Der Speicher ist knapp: {text}", "The PC is low on RAM: {text}"),
    "kon.s.f.claude": (
        "Claude Code ist auf diesem PC nicht zu finden, Morph soll aber darüber denken.",
        "Claude Code cannot be found on this PC, but Morph is set to think with it.",
    ),
    "kon.s.f.claude_version": (
        "Claude Code startet nicht (Code {code}).",
        "Claude Code does not start (code {code}).",
    ),
    "kon.s.f.vorwaermen": (
        "Claude Code {fassung} lässt sich nicht im Voraus starten, jeder Auftrag beginnt rund 2 s "
        "später. Meldung: {grund}",
        "Claude Code {fassung} cannot be started in advance, every task begins about 2 s later. "
        "Message: {grund}",
    ),
    "kon.s.f.verbraucher_ich": (
        "Windows sagt nicht, wie viel Speicher Morph selbst braucht.",
        "Windows does not say how much memory Morph itself uses.",
    ),
    "kon.s.f.verbraucher_keine": (
        "Windows nennt kein anderes Programm mit seinem Speicher.",
        "Windows names no other program with its memory.",
    ),
    "kon.s.f.schirmnamen": (
        "Sie heissen {namen}, aber nicht jeder ist unter seinem Namen zu finden.",
        "They are called {namen}, but not every one can be found by its name.",
    ),
    "kon.s.f.app_weg": (
        "Das Fenster der App liegt auf keinem Bildschirm.",
        "The app window is not on any screen.",
    ),
    "kon.s.f.app_hinten": (
        "Das Fenster der App geht auf, kommt aber nicht nach vorn.",
        "The app window opens but does not come to the front.",
    ),
    "kon.s.f.app": (
        "Das Fenster geht nicht auf: {grund}. Im Menü des Symbols in der Taskleiste steht dann "
        "alles Nötige.",
        "The window does not open: {grund}. The menu of the icon in the taskbar then has "
        "everything you need.",
    ),
    "kon.s.f.app_still": (
        "Die App in der Taskleiste antwortet nicht. Vielleicht ist sie noch die alte Fassung: "
        "einmal beenden und neu öffnen.",
        "The app in the taskbar does not respond. Maybe it is still the old version: quit it once "
        "and open it again.",
    ),
    "kon.s.f.mikro_keines": ("Windows kennt kein Mikrofon.", "Windows knows no microphone."),
    "kon.s.f.mikro_leer": (
        "{name} liefert gar nichts. Ist das Headset an?",
        "{name} delivers nothing at all. Is the headset on?",
    ),
    "kon.s.f.mikro_null": (
        "{name} liefert nur Stille: stummgeschaltet, oder Windows sperrt es (Einstellungen, "
        "Datenschutz, Mikrofon).",
        "{name} delivers only silence: muted, or blocked by Windows (Settings, Privacy, "
        "Microphone).",
    ),
    "kon.s.f.erkennung": (
        "Ein klar gesprochener Satz kommt nur zu {prozent} % richtig an ({ton} s Ton in {s} s, "
        "{wo}).",
        "A clearly spoken sentence arrives only {prozent} % right ({ton} s of sound in {s} s, "
        "{wo}).",
    ),
    "kon.s.f.bild_gross": (
        "Bildschirm {nr}: Das Bild hat {ist} statt {soll} Pixel.",
        "Screen {nr}: the picture has {ist} instead of {soll} pixels.",
    ),
    "kon.s.f.bild_schirm": (
        "Bildschirm {nr}: Das Foto rechnet mit {b}x{h}, Windows meldet eine andere Fläche. Dann "
        "liegen auch Klicks daneben.",
        "Screen {nr}: the screenshot assumes {b}x{h}, Windows reports a different area. Clicks "
        "would miss too.",
    ),
    "kon.s.f.bild_schwarz": (
        "Bildschirm {nr}: Das Foto ist schwarz.",
        "Screen {nr}: the screenshot is black.",
    ),
    "kon.s.f.sperre_unsichtbar": (
        "Das Testfenster ist auf dem Foto nicht zu sehen.",
        "The test window is not visible in the screenshot.",
    ),
    "kon.s.f.sperre_titel": (
        "Windows meldet den neuen Fenstertitel nicht.",
        "Windows does not report the new window title.",
    ),
    "kon.s.f.sperre_liste": (
        "Ein Titel aus der Sperrliste gilt nicht als gesperrt.",
        "A title from the block list does not count as blocked.",
    ),
    "kon.s.f.sperre": (
        "Ein gesperrtes Fenster ist auf dem Bild für Claude nicht schwarz.",
        "A blocked window is not black in Claude's picture.",
    ),
    "kon.s.f.buehne_laedt": (
        "Die Bühne startet, wird aber in 20 s nicht fertig.",
        "The overlay starts but is not ready within 20 s.",
    ),
    "kon.s.f.buehne_tot": (
        "Die Bühne beendet sich gleich nach dem Start.",
        "The overlay quits right after starting.",
    ),
    "kon.s.f.buehne_in_aufnahme": (
        "Zeichnungen sind in fremden Aufnahmen zu sehen, obwohl der Videomodus aus ist.",
        "Drawings are visible in other recordings although video mode is off.",
    ),
    "kon.s.f.buehne_im_foto": (
        "Zeichnungen sind auf dem Bild für Claude zu sehen.",
        "Drawings are visible in Claude's picture.",
    ),
    "kon.s.f.buehne_fremd": (
        "Morph hält die eigene Bühne für ein fremdes Fenster.",
        "Morph takes its own overlay for another program's window.",
    ),
    "kon.s.f.video_an": (
        "Der Videomodus lässt sich nicht einschalten.",
        "Video mode cannot be turned on.",
    ),
    "kon.s.f.video_leer": (
        "Der Videomodus ist an, aber fremde Aufnahmen zeigen die Zeichnung auch nach 3 s nicht.",
        "Video mode is on, but other recordings do not show the drawing even after 3 s.",
    ),
    "kon.s.f.video_im_foto": (
        "Im Videomodus ist die Zeichnung auch auf dem Bild für Claude zu sehen.",
        "In video mode the drawing is also visible in Claude's picture.",
    ),
    "kon.s.f.video_foto_aus": (
        "Ein Foto hat den Videomodus ausgeschaltet: Die Bühne meldete das Ausblenden nicht "
        "rechtzeitig.",
        "A screenshot turned video mode off: the overlay did not confirm hiding in time.",
    ),
    "kon.s.f.video_danach": (
        "Nach einem Foto bleibt die Zeichnung in fremden Aufnahmen weg.",
        "After a screenshot the drawing stays missing from other recordings.",
    ),
    "kon.s.f.video_aus": (
        "Nach dem Ausschalten ist die Zeichnung in fremden Aufnahmen noch zu sehen.",
        "After turning it off, the drawing is still visible in other recordings.",
    ),
    "kon.s.f.nichts_gezeichnet": ("Die Tafel ist leer geblieben.", "The board stayed empty."),
    "kon.s.f.tafel": (
        "Die Tafel erscheint auch nach {s} s nicht.",
        "The board does not appear even after {s} s.",
    ),
    "kon.s.f.wischen": (
        "Die Tafel ist {s} s nach dem Wischen noch zu sehen.",
        "The board is still visible {s} s after wiping.",
    ),
    "kon.s.f.modell_absturz": (
        "Ein 3D-Modell bringt meine Anzeige zum Stillstand, in jeder Fassung ({grund}).",
        "A 3D model stops my display, in every version ({grund}).",
    ),
    "kon.s.f.modell_schlicht": (
        "Ein 3D-Modell bringt meine Anzeige zum Stillstand ({grund}). Einfacher gezeichnet geht "
        "es, so mache ich es ab jetzt: Es fehlen die Striche, die auf Wellen und in Rohren "
        "mitlaufen, und Aufgeschnittenes steht still.",
        "A 3D model stops my display ({grund}). Drawn more simply it works, so that is what I do "
        "from now on: the marks that move along shafts and pipes are missing, and models that are "
        "cut open stand still.",
    ),
    "kon.s.f.modell_aus": (
        "Ein 3D-Modell bringt meine Anzeige zum Stillstand, auch einfacher gezeichnet ({grund}). "
        "Als Standbild geht es, so mache ich es ab jetzt.",
        "A 3D model stops my display, even when drawn more simply ({grund}). As a still picture "
        "it works, so that is what I do from now on.",
    ),
    "kon.s.dreid.voll": ("ganz", "full"),
    "kon.s.dreid.schlicht": ("einfacher", "simpler"),
    "kon.s.dreid.aus": ("Standbild", "still picture"),
    "kon.s.f.modell_messen": (
        "Die Bühne misst nichts: {grund}",
        "The overlay measures nothing: {grund}",
    ),
    "kon.s.f.modell_weg": (
        "Das Modell steht nicht auf der Tafel.",
        "The model is not on the board.",
    ),
    "kon.s.f.modell_karte": (
        "Das Modell zeichnet nicht die Grafikkarte, sondern: {karte}",
        "The model is not drawn by the GPU but by: {karte}",
    ),
    "kon.s.f.modell_steht": (
        "Das Modell dreht sich nicht ({karte}).",
        "The model does not turn ({karte}).",
    ),
    "kon.s.f.modell_langsam": (
        "Das Modell ruckelt: {bilder} Bilder je Sekunde ({karte}).",
        "The model stutters: {bilder} frames per second ({karte}).",
    ),
    "kon.s.f.bildablage": (
        "Ein anderes Programm liest das Bild nicht richtig: {ist} statt {soll}.",
        "Another program does not read the picture correctly: {ist} instead of {soll}.",
    ),
    "kon.s.f.bildfarbe": (
        "Das Bild kommt mit falschen Farben an.",
        "The picture arrives with wrong colors.",
    ),
    "kon.s.f.zittern": (
        "Die Maus wandert von selbst um {px} Pixel, erlaubt sind {schwelle}. Dann meint Morph, "
        "jemand bewege sie, und wartet.",
        "The mouse drifts by {px} pixels on its own, {schwelle} are allowed. Morph then thinks "
        "someone is moving it, and waits.",
    ),
    "kon.s.f.knoepfe_taub": (
        "Windows lässt Morph die Maus nicht mithören. Die Knöpfe auf der Karte und an der Figur "
        "gehen dann nicht, Taste und Stimme schon.",
        "Windows does not let Morph listen to the mouse. The buttons on the card and at the "
        "figure do not work then, key and voice do.",
    ),
    "kon.s.f.knoepfe_verdeckt": (
        "Windows nennt das Fenster unter der Bühne nicht richtig. Ein Klick von Hand auf einen "
        "Knopf ginge dann ins Programm darunter.",
        "Windows does not name the window below the overlay correctly. A click by hand on a "
        "button would then go to the program below.",
    ),
    "kon.s.f.eingabefeld": (
        "Das Feld zum Eintippen bekommt die Tastatur nicht.",
        "The field for typing does not get the keyboard.",
    ),
    "kon.s.f.eingabefeld_ort": (
        "Das Feld zum Eintippen liegt {px} Pixel neben seinem Platz.",
        "The field for typing is {px} pixels away from its place.",
    ),
    "kon.s.f.eingabefeld_zurueck": (
        "Nach dem Eintippen bekommt das Programm davor die Tastatur nicht zurück.",
        "After typing, the program before does not get the keyboard back.",
    ),
    "kon.s.f.knoepfe_weg": (
        "Ein Klick blieb an einem Knopf hängen, statt im Fenster darunter anzukommen.",
        "A click got stuck on a button instead of reaching the window below.",
    ),
    "kon.s.f.knoepfe_ja": (
        "Ein Klick von Morph selbst zählte wie einer von Hand.",
        "A click made by Morph itself counted like one by hand.",
    ),
    "kon.s.f.knoepfe_buehne": (
        "Die Bühne nahm zwischendurch selbst die Maus an.",
        "The overlay took the mouse itself for a moment.",
    ),
    "kon.s.f.klick_ziel": (
        "Bildschirm {nr}: Das Ziel ist auf dem Foto nicht zu finden.",
        "Screen {nr}: the target cannot be found in the screenshot.",
    ),
    "kon.s.f.klick_weg": (
        "Bildschirm {nr}: Der Klick kam nicht an.",
        "Screen {nr}: the click did not arrive.",
    ),
    "kon.s.f.klick": (
        "Bildschirm {nr} ({prozent} %): Der Klick landet {px} Pixel neben der Mitte.",
        "Screen {nr} ({prozent} %): the click lands {px} pixels off center.",
    ),
    "kon.s.f.fokus": (
        "Windows nennt das Feld mit dem Fokus nicht richtig (Art: {typ}, mit Namen: {name}).",
        "Windows does not name the focused field correctly (kind: {typ}, with a name: {name}).",
    ),
    "kon.s.f.knopf": (
        "Windows nennt den Knopf unter der Maus nicht richtig (Art: {typ}).",
        "Windows does not name the button under the mouse correctly (kind: {typ}).",
    ),
    "kon.s.f.passwort": (
        "Ein Passwortfeld wird nicht erkannt.",
        "A password field is not recognized.",
    ),
    "kon.s.d.symbol": (
        "Alle Knöpfe auf einmal in {ms} ms, zu einem ohne Namen nennt Windows: Art {typ}, Tooltip "
        "{tooltip}, Kennung {kennung}, Schalter {schalter}",
        "all buttons at once in {ms} ms, about one without a name Windows says: type {typ}, "
        "tooltip {tooltip}, identifier {kennung}, switch {schalter}",
    ),
    "kon.s.f.umschau": (
        "Windows gibt nicht alle Knöpfe auf einmal her. Knöpfe ohne Namen findet er dann "
        "schlechter.",
        "Windows does not hand over all buttons at once. Buttons without a name are then harder "
        "to find.",
    ),
    "kon.s.f.symbol": (
        "Der Knopf ohne Namen fehlt in der Liste ({n} gefunden).",
        "The button without a name is missing from the list ({n} found).",
    ),
    "kon.s.f.elemente": (
        "Der Knopf fehlt in der Liste der Bedienelemente ({n} gefunden).",
        "The button is missing from the list of controls ({n} found).",
    ),
    "kon.s.f.text": (
        "Im Feld steht etwas anderes: ab Zeichen {ab}, erwartet war {zeichen} ({ist} statt {soll} "
        "Zeichen).",
        "The field contains something else: from character {ab}, expected {zeichen} ({ist} "
        "instead of {soll} characters).",
    ),
    "kon.s.f.zurueckgelegt": (
        "Nach dem Einfügen kommt der alte Inhalt der Zwischenablage nicht zurück.",
        "After pasting, the old content of the clipboard does not come back.",
    ),
    "kon.s.f.ziehen": (
        "Ziehen und Loslassen kommt im Fenster nicht an.",
        "Dragging and dropping does not arrive in the window.",
    ),
    "kon.s.f.ziehen_weit": (
        "Beim Ziehen kommen {ist} statt {soll} Pixel Weg an.",
        "A drag arrives with {ist} instead of {soll} pixels of travel.",
    ),
    "kon.s.f.ziehen_weiter": (
        "Er zieht weiter, obwohl jemand die Maus bewegt.",
        "It keeps dragging although someone moves the mouse.",
    ),
    "kon.s.f.ziehen_esc": (
        "Escape kommt nicht vor dem Loslassen an (Reihenfolge: {folge}).",
        "Escape does not arrive before letting go (order: {folge}).",
    ),
    "kon.s.f.maustaste": ("Die Maustaste blieb unten.", "The mouse button stayed down."),
    "kon.s.f.esc": ("Escape kommt nicht an.", "Escape does not arrive."),
    "kon.s.f.stopptaste": (
        "Die Stopp-Taste ({taste}) greift nicht innert 1.5 s.",
        "The stop key ({taste}) does not take effect within 1.5 s.",
    ),
    "kon.s.f.ablage_anders": (
        "Die Zwischenablage ist nicht genau wie vorher.",
        "The clipboard is not exactly as before.",
    ),
    "kon.s.f.einstellungen": (
        "Die Einstellungen haben sich während des Tests geändert.",
        "The settings changed during the test.",
    ),
    "kon.s.f.noch_offen": ("Noch offen: {was}", "Still open: {was}"),
    "kon.s.f.bericht": (
        "Der Bericht lässt sich nirgends speichern.",
        "The report cannot be saved anywhere.",
    ),
    "kon.s.a.gestoppt": ("Angehalten, bevor das dran war.", "Stopped before it was its turn."),
    "kon.s.a.zeit": ("Die Zeit war um.", "Time was up."),
    "kon.s.a.maus": (
        "Die Maus oder die Sprechtaste war in Gebrauch.",
        "The mouse or the push-to-talk key was in use.",
    ),
    "kon.s.a.stimme": ("Die Stimme ist gerade aus.", "The voice is off right now."),
    "kon.s.a.app": (
        "Er läuft nicht über die App in der Taskleiste.",
        "It does not run through the app in the taskbar.",
    ),
    "kon.s.a.claude": (
        "Claude Code ist nicht installiert, und eingestellt ist die API.",
        "Claude Code is not installed, and the API is selected.",
    ),
    "kon.s.a.modell": (
        "Das Sprachmodell liegt noch nicht auf diesem PC, und dafür lade ich nichts herunter.",
        "The speech model is not on this PC yet, and I don't download anything for this.",
    ),
    "kon.s.a.ton": (
        "Die Stimme gibt ihren Ton nicht als Daten her: {grund}",
        "The voice does not hand over its sound as data: {grund}",
    ),
    "kon.s.a.verdeckt": (
        "Unter dem Testfenster liegt ein gesperrtes Fenster (mein Protokoll oder ein "
        "Passwort-Programm). Auf dem Bild für Claude ist es absichtlich schwarz, darum lässt sich "
        "das hier nicht prüfen. Bitte schliessen und nochmals.",
        "Under the test window lies a blocked window (my log or a password program). In Claude's "
        "picture it is black on purpose, so this can't be checked here. Please close it and try "
        "again.",
    ),
    "kon.s.a.speicher": (
        "Der Arbeitsspeicher ist zu knapp für eine zweite Bühne.",
        "There is too little RAM for a second overlay.",
    ),
    "kon.s.a.ablage": (
        "In der Zwischenablage liegt etwas, das ich nicht ganz zurücklegen könnte (Dateien, Excel "
        "oder Ähnliches). Das bleibt dort.",
        "The clipboard holds something I could not put back completely (files, Excel or similar). "
        "It stays there.",
    ),
    "kon.s.a.stopptaste": (
        "Escape kommt an. Die Stopp-Taste schaltet auf diesem PC etwas um, darum drücke ich sie "
        "nicht selbst.",
        "Escape arrives. The stop key toggles something on this PC, so I don't press it myself.",
    ),
    "kon.s.a.ohne_fenster": (
        "Ohne das Testfenster geht es nicht, und das ging nicht auf.",
        "This needs the test window, which did not open.",
    ),
    "kon.s.a.ohne_buehne": (
        "Ohne die Bühne geht es nicht, und die wurde nicht bereit.",
        "This needs the overlay, which did not get ready.",
    ),
    "kon.s.a.ohne_augen": ("Ohne Bildschirmfotos geht es nicht.", "This needs screenshots."),
    "kon.s.a.ohne_werkzeuge": ("Ohne die Werkzeuge geht es nicht.", "This needs the tools."),
    "kon.s.a.ohne_schreibzeug": ("Ohne die Werkzeuge geht es nicht.", "This needs the tools."),
    "kon.s.w.fassung": ("Fassung", "Version"),
    "kon.s.w.windows": ("System", "System"),
    "kon.s.w.grafik": ("Grafikkarte", "GPU"),
    "kon.s.w.ram": ("Speicher", "Memory"),
    "kon.s.w.schirme": ("Bildschirme", "Screens"),
    "kon.s.w.mikrofon": ("Mikrofon", "Microphone"),
    "kon.s.w.stimme": ("Stimme", "Voice"),
    "kon.s.w.erkennung": ("Spracherkennung", "Speech recognition"),
    "kon.s.w.denkt": ("Denkt über", "Thinks with"),
    "kon.s.w.einstellungen": ("Einstellungen", "Settings"),
    "ordner.an": (
        "Ich lese «{name}» und antworte ab jetzt nur noch daraus.",
        "I'm reading «{name}» and will answer only from it.",
    ),
    "ordner.gelesen": (
        "«{name}» ist gelesen: {dateien} Dateien, {seiten} Seiten.",
        "I've read «{name}»: {dateien} files, {seiten} pages.",
    ),
    "ordner.ganz": (
        "«{name}» habe ich jetzt ganz im Kopf: {dateien} Dateien, {seiten} Seiten.",
        "I now have all of «{name}» in my head: {dateien} files, {seiten} pages.",
    ),
    "ordner.zu_gross": (
        "«{name}» ist gelesen: {dateien} Dateien, {seiten} Seiten. Alles auf einmal ist zu viel, "
        "ich suche zu jeder Frage die passenden Stellen heraus.",
        "I've read «{name}»: {dateien} files, {seiten} pages. That's too much to take in at once, "
        "so I look up the right passages for each question.",
    ),
    "ordner.leer": (
        "In «{name}» finde ich keine Dateien, die ich lesen kann.",
        "I can't find any files in «{name}» that I can read.",
    ),
    "ordner.aus": ("Gut, die Unterlagen sind weggelegt.", "All right, the documents are put away."),
    "ordner.war_aus": ("Es war kein Ordner offen.", "No folder was open."),
    "ordner.stand": ("Ich antworte gerade aus «{name}».", "I'm answering from «{name}» right now."),
    "ordner.welcher": ("Welchen Ordner?", "Which folder?"),
    "ordner.nicht_gefunden": (
        "Einen Ordner «{name}» finde ich nicht. Wo liegt er ungefähr, oder wie heisst er genau?",
        "I can't find a folder «{name}». Where is it, roughly, or what exactly is it called?",
    ),
    "ordner.mehrere": (
        "Es gibt mehrere: {namen}. Welchen meinen Sie?",
        "There are several: {namen}. Which one do you mean?",
    ),
    "ordner.lokal": (
        "Ihre Unterlagen lese ich nur mit Claude, nicht mit dem lokalen Modell.",
        "I read your documents only with Claude, not with the local model.",
    ),
    "ablauf.schau": (
        "Ich schaue zu. Machen Sie «{name}» vor, und sagen Sie dabei ruhig, was wichtig ist. Sind "
        "Sie fertig, sagen Sie es mir einfach.",
        "I'm watching. Show me «{name}», and feel free to tell me what matters. Just tell me when "
        "you're done.",
    ),
    "ablauf.schild": (
        "Ich schaue zu: {name} · {n} Schritte · «Fertig» oder «Abbrechen»",
        "Watching: {name} · {n} steps · «Done» or «Cancel»",
    ),
    "ablauf.notiert": ("Notiert.", "Noted."),
    "ablauf.verstehe": ("Ich gehe es kurz durch.", "Let me go through it."),
    "ablauf.verworfen": ("Verworfen, ich habe nichts gelernt.", "Discarded, I learned nothing."),
    "ablauf.leer": (
        "Ich habe nichts gesehen, das ich lernen könnte.",
        "I didn't see anything I could learn.",
    ),
    "ablauf.tafel": ("Gelernt: {name}", "Learned: {name}"),
    "ablauf.tafel_kurz": ("Gelernt (… = gekürzt): {name}", "Learned (… = shortened): {name}"),
    "ablauf.wie_heisst": ("Wie soll der Ablauf heissen?", "What should it be called?"),
    "ablauf.verlauf": ("(hat den Ablauf «{name}» vorgemacht)", "(showed me the workflow «{name}»)"),
    "ablauf.liste": ("Gelernt habe ich {n}: {namen}.", "I have learned {n}: {namen}."),
    "ablauf.keine": (
        "Noch keine. Machen Sie mir einfach einmal etwas vor, dann merke ich es mir.",
        "None yet. Just show me something once and I'll remember it.",
    ),
    "ablauf.weg": (
        "Den Ablauf «{name}» habe ich vergessen. «Hol den Ablauf {name} zurück» bringt ihn wieder.",
        "I forgot the workflow «{name}». «Bring back the workflow {name}» restores it.",
    ),
    "ablauf.zurueck": ("Der Ablauf «{name}» ist wieder da.", "The workflow «{name}» is back."),
    "ablauf.unbekannt": (
        "Einen Ablauf «{name}» kenne ich nicht.",
        "I don't know a workflow «{name}».",
    ),
    "ablauf.nichts_getan": (
        "Ich habe zuletzt nichts getan, das ich mir merken könnte.",
        "I haven't done anything lately that I could remember.",
    ),
    "ablauf.lokal": (
        "Abläufe gehen nur mit Claude, nicht mit dem lokalen Modell.",
        "Workflows only work with Claude, not with the local model.",
    ),
    "plan.senden": (
        "in {programm} an «{ziel}» senden, höchstens {mal} Mal",
        "send to «{ziel}» in {programm}, {mal} at most",
    ),
    "plan.loeschen": (
        "im Ordner «{ziel}» Dateien löschen, die erst nach Ihrem Ja entstehen, höchstens {mal}",
        "delete files in the folder «{ziel}» that are created after your yes, {mal} at most",
    ),
    "plan.darf": (
        "Nach Ihrem Ja geht ohne Karte nur: {liste}. Für alles andere kommt wie immer die Karte.",
        "After your yes, only this goes without a card: {liste}. Anything else shows the card as "
        "always.",
    ),
    "plan.darf_nichts": (
        "Vor jedem Senden und Löschen kommt wie immer die Karte.",
        "Before anything is sent or deleted, the card appears as always.",
    ),
    "plan.stimmt": ("Soll ich es so machen?", "Shall I do it that way?"),
    "plan.ask_again": ("Ich frage lieber nochmals.", "Let me ask that once more."),
    "plan.starting": (
        "Gut, ich fange an. Ohne Karte: {liste}.",
        "All right, I'm starting. Without a card: {liste}.",
    ),
    "plan.starting_with_cards": (
        "Gut, ich fange an. Vor jedem Senden und Löschen kommt die Karte.",
        "All right, I'm starting. The card appears before anything is sent or deleted.",
    ),
    "plan.in_call": (
        "Da läuft gerade ein Gespräch ({programm}), darum zählt ein gesprochenes Ja nicht. Ein "
        "Klick genügt.",
        "There's a call going on ({programm}), so a spoken yes doesn't count. One click is enough.",
    ),
    "plan.clear_yes": (
        "Bitte ein klares «Ja», oder mein Name davor.",
        "A clear «Yes», please, or my name in front of it.",
    ),
    "plan.too_early": (
        "Da war ich noch nicht fertig, bitte nochmals.",
        "I hadn't finished yet. Once more, please.",
    ),
    "plan.not_started": (
        "Ich habe noch nicht angefangen. Ein Klick genügt.",
        "I haven't started yet. One click is enough.",
    ),
    "plan.tafel": ("Plan: {name}", "Plan: {name}"),
    "plan.tafel_rest": ("Alles andere: mit Karte", "Anything else: with a card"),
    "plan.tafel_nichts": (
        "Senden und Löschen: immer mit Karte",
        "Sending and deleting: always with a card",
    ),
    "plan.nochmals": (
        "Das kam, bevor der Plan fertig war. Soll ich es so machen?",
        "That came before the plan was ready. Shall I do it that way?",
    ),
    "plan.verworfen": ("Gut, dann lasse ich den Ablauf.", "All right, I'll leave the workflow."),
    "plan.getan": ("Ohne Karte erledigt: {liste}.", "Done without a card: {liste}."),
    "plan.getan_nichts": (
        "Ohne Karte habe ich nichts gesendet oder gelöscht.",
        "I sent or deleted nothing without a card.",
    ),
    "plan.getan.senden": (
        "an «{ziel}» in {programm} gesendet: {n}",
        "sent to «{ziel}» in {programm}: {n}",
    ),
    "plan.getan.loeschen": ("aus «{ziel}» gelöscht: {n}", "deleted from «{ziel}»: {n}"),
    "plan.getan_karten": ("Mit Karte bestätigt haben Sie {n}.", "You approved {n} by card."),
    "gewohnheit.dazu": ("Das merke ich mir für immer.", "I'll remember that for good."),
    "gewohnheit.voll": (
        "Mehr kann ich mir nicht merken, zuerst etwas vergessen.",
        "I can't remember more, forget something first.",
    ),
    "gewohnheit.liste": (
        "Das habe ich mir für immer gemerkt: {liste}",
        "This is what I remember for good: {liste}",
    ),
    "gewohnheit.keine": (
        "Noch nichts. Sagen Sie mir einfach, was ich ab jetzt immer anders machen soll.",
        "Nothing yet. Just tell me what I should always do from now on.",
    ),
    "gewohnheit.weg": ("Vergessen: {was}", "Forgotten: {was}"),
    "gewohnheit.unklar": ("Welche meinen Sie? {liste}", "Which one do you mean? {liste}"),
    "persistent.schild": ("bleibt dran · Durchgang {nr}", "keeps going · pass {nr}"),
    "persistent.an": (
        "Persistent-Modus ist an. Ich bleibe dran, bis es erledigt ist, ohne Grenze für Zeit und "
        "Kosten. Senden und Löschen zeige ich weiterhin zuerst, wo Windows mir den Knopf nennt.",
        "Persistent mode is on. I keep at it until it is done, with no limit on time or cost. "
        "Sending and deleting I still show you first, wherever Windows tells me what a button "
        "does.",
    ),
    "persistent.an_kurz": (
        "Persistent-Modus ist an. Ich bleibe dran, bis es erledigt ist.",
        "Persistent mode is on. I'll keep going until it's done.",
    ),
    "persistent.aus": ("Persistent-Modus ist aus.", "Persistent mode is off."),
    "persistent.aus_jetzt": (
        "Für diesen Auftrag ist er aus, danach gilt er wieder.",
        "It's off for this task, after that it applies again.",
    ),
    "persistent.lokal": (
        "Mit dem lokalen Modell gilt er nicht.",
        "It does not apply to the local model.",
    ),
    "persistent.start": (
        "Persistent-Modus ist an: Aufträge laufen ohne Grenze für Zeit und Kosten, bis sie "
        "erledigt sind. «Persistent-Modus aus» beendet das.",
        "Persistent mode is on: tasks run with no limit on time or cost until they are done. "
        "«Persistent mode off» ends that.",
    ),
    "persistent.kontingent": (
        "Das Kontingent ist leer. Ich warte und versuche es alle {min} Minuten.",
        "Your quota is used up. I'm waiting and will try every {min} minutes.",
    ),
    "persistent.menue": ("Persistent-Modus", "Persistent mode"),
    "persistent.menue_an": (
        "An (bleibt dran, ohne Zeit- und Kostengrenze je Auftrag)",
        "On (keeps going, no time or cost limit per task)",
    ),
    "persistent.menue_aus": ("Aus", "Off"),
    "persistent.stand": ("Persistent-Modus an", "Persistent mode on"),
    # "Memory is almost full" sounded as if Morph itself had no room left, and it did not say why
    "speicher.knapp": (
        "Der Arbeitsspeicher Ihres PCs wird knapp, noch {frei} GB frei.",
        "Your PC is running low on RAM, {frei} GB left.",
    ),
    "speicher.voll": (
        "Der Arbeitsspeicher Ihres PCs ist fast voll, noch {frei} GB frei.",
        "Your PC is almost out of RAM, {frei} GB left.",
    ),
    # main memory is free, but the commit limit of Windows is nearly reached
    "speicher.zusage": (
        "Windows kann nur noch {frei} GB Speicher zusagen, obwohl {ram} GB Arbeitsspeicher frei "
        "sind. Dann können Programme abstürzen.",
        "Windows can only promise {frei} GB more, although {ram} GB of RAM are free. Programs may "
        "crash then.",
    ),
    "speicher.warum_zusage": (
        "Zusammen mit der Auslagerungsdatei kann Windows aber nur noch {frei} GB zusagen.",
        "But together with the page file, Windows can only promise {frei} GB more.",
    ),
    "speicher.wer": ("Am meisten brauchen {liste}.", "The biggest users are {liste}."),
    "speicher.wer_einer": ("Am meisten braucht {liste}.", "The biggest user is {liste}."),
    "speicher.posten": ("{name} ({gb} GB)", "{name} ({gb} GB)"),
    "speicher.selbst": ("ich selbst", "me"),
    "speicher.modell": ("mein lokales Modell", "my local model"),
    "speicher.soll": ("Soll ich {name} schliessen?", "Shall I close {name}?"),
    "speicher.heisst": (
        "Im Arbeitsspeicher liegt alles, was gerade offen ist. Ist er voll, wird der ganze PC "
        "langsam.",
        "RAM holds everything that is open right now. When it is full, the whole PC gets slow.",
    ),
    "speicher.gebe": (
        "Ich gebe her, was ich gerade nicht brauche.",
        "I'm letting go of what I don't need right now.",
    ),
    "speicher.warum": (
        "Ihr PC hat {ganz} GB Arbeitsspeicher, davon sind noch {frei} frei.",
        "Your PC has {ganz} GB of RAM, and {frei} GB of it are free.",
    ),
    "speicher.warum_ich": (
        "Bei mir sind es die Figur, die Spracherkennung und Claude Code.",
        "On my side it's the figure, the speech recognition and Claude Code.",
    ),
    "speicher.warum_nichts": (
        "Ein einzelnes Programm sticht nicht heraus.",
        "No single program stands out.",
    ),
    "speicher.zu": (
        "{name} ist zu, jetzt sind {frei} GB frei.",
        "{name} is closed, {frei} GB are free now.",
    ),
    "speicher.fragt": (
        "{name} ist noch offen und fragt vermutlich, ob es speichern soll. Bitte sehen Sie kurz "
        "hin.",
        "{name} is still open and probably asks whether to save. Please have a look.",
    ),
    "speicher.hinten": (
        "Das Fenster ist zu, aber {name} läuft im Hintergrund weiter. Frei sind {frei} GB.",
        "The window is closed, but {name} keeps running in the background. {frei} GB are free.",
    ),
    "speicher.schon_zu": ("{name} ist schon zu.", "{name} is already closed."),
    "speicher.ram": (
        "{frei} von {ganz} GB Arbeitsspeicher sind frei.",
        "{frei} of your PC's {ganz} GB of RAM are free.",
    ),
    # Connecting with a chat of Claude (chat_connection.py). chat.f.*: why it did not work
    "chat.an": (
        "Verbunden mit «{titel}». Ich kenne jetzt den Verlauf und lese ihn bei jeder Frage neu.",
        "Connected to «{titel}». I know the conversation now and read it again for every question.",
    ),
    "chat.aus": ("Vom Chat getrennt.", "Disconnected from the chat."),
    "chat.war_aus": ("Ich bin mit keinem Chat verbunden.", "I am not connected to any chat."),
    "chat.stand": ("Ich bin mit «{titel}» verbunden.", "I am connected to «{titel}»."),
    "chat.braucht_abo": (
        "Mit einem Chat verbinden kann ich mich nur über Claude Code. Soll ich auf das Abo "
        "umstellen?",
        "I can only connect to a chat through Claude Code. Shall I switch to the subscription?",
    ),
    "chat.kein_claude": (
        "Dafür brauche ich Claude Code auf diesem PC, und ich finde es nicht.",
        "I need Claude Code on this PC for that, and I can't find it.",
    ),
    "chat.welcher": ("Welcher Chat? {liste}", "Which chat? {liste}"),
    "chat.liste": ("Offen sind: {liste}", "Open right now: {liste}"),
    "chat.liste_alt": (
        "Offen ist keiner. Zuletzt waren es: {liste}",
        "None is open. The latest were: {liste}",
    ),
    "chat.keiner": (
        "Ich finde auf diesem PC keinen Chat von Claude Code.",
        "I can't find any Claude Code chat on this PC.",
    ),
    "chat.keiner_offen": (
        "Es läuft gerade kein Chat von Claude Code, dem ich etwas sagen kann.",
        "No Claude Code chat is running that I could talk to.",
    ),
    "chat.unbekannt": (
        "Einen Chat «{name}» finde ich nicht. Soll ich sagen, welche offen sind?",
        "I can't find a chat «{name}». Shall I tell you which ones are open?",
    ),
    "chat.keiner_gewaehlt": ("Gut, keinen.", "All right, none."),
    "chat.offen": ("ist offen", "is open"),
    "chat.arbeitet": ("arbeitet gerade", "is working"),
    "chat.wartet": ("wartet auf Sie", "is waiting for you"),
    "chat.vor_minuten": ("vor {n} Minuten", "{n} minutes ago"),
    "chat.vor_stunden": ("vor {n} Stunden", "{n} hours ago"),
    "chat.vor_tagen": ("vor {n} Tagen", "{n} days ago"),
    "chat.was": ("Was soll ich dem Chat sagen?", "What should I tell the chat?"),
    "chat.sende": ("An «{titel}» …", "To «{titel}» …"),
    "chat.gesendet": ("Gesendet.", "Sent."),
    "chat.antwortet": ("«{titel}» antwortet:", "«{titel}» replies:"),
    "chat.mehr": ("Der Rest steht im Chat.", "The rest is in the chat."),
    "chat.keine_antwort": (
        "Der Chat hat noch nicht geantwortet. Seine Antwort steht dann dort.",
        "The chat has not replied yet. Its reply will be there.",
    ),
    "chat.viele": (
        "Es warten schon mehrere Nachrichten auf Antwort. Bitte einen Moment.",
        "Several messages are still waiting for a reply. One moment, please.",
    ),
    "chat.zu": (
        "«{titel}» läuft gerade nicht, darum kann ich ihm nichts sagen.",
        "«{titel}» is not running right now, so I can't tell it anything.",
    ),
    "chat.nachricht.sag": (
        "Vom Nutzer, gesprochen über Morph: {text}",
        "From the user, spoken through Morph: {text}",
    ),
    "chat.nachricht.frag": (
        "Frage vom Nutzer, gesprochen über Morph: {text} (Bitte kurz antworten, Morph liest die "
        "Antwort vor.)",
        "Question from the user, spoken through Morph: {text} (Please reply briefly, Morph reads "
        "your reply aloud.)",
    ),
    "chat.f.laeuft_nicht": (
        "Dieser Chat läuft gerade nicht.",
        "This chat is not running right now.",
    ),
    "chat.f.anders": (
        "Der Bote wollte etwas anderes schicken als gesagt. Bitte sehen Sie im Chat nach.",
        "The messenger tried to send something else than you said. Please check the chat.",
    ),
    "chat.f.abgelehnt": (
        "Der Chat hat die Nachricht nicht angenommen.",
        "The chat did not accept the message.",
    ),
    "chat.f.nichts": ("Die Nachricht ging nicht hinaus.", "The message was not sent."),
    "chat.f.ausgestiegen": (
        "Claude Code ist beim Senden ausgestiegen.",
        "Claude Code quit while sending.",
    ),
    "chat.f.zeit": (
        "Das Senden dauerte zu lange. Ob die Nachricht ankam, sehen Sie im Chat.",
        "Sending took too long. Check the chat to see whether the message arrived.",
    ),
    "chat.f.alt": (
        "Dafür ist das Claude Code auf diesem PC zu alt. Führen Sie im Terminal claude update aus.",
        "The Claude Code on this PC is too old for that. Run claude update in a terminal.",
    ),
    "chat.f.alt_warum": (
        "Mit der alten Fassung gälten meine Sicherheitsregeln nicht.",
        "With the old version my safety rules would not apply.",
    ),
    "chat.f.weg": (
        "Diesen Chat gibt es nicht mehr. Soll ich mich davon trennen?",
        "This chat no longer exists. Shall I disconnect from it?",
    ),
    "chat.f.lang": (
        "Dieser Chat ist zu lang für mein Modell. Soll ich mich davon trennen? Oder kürzen Sie "
        "ihn dort mit /compact.",
        "This chat is too long for my model. Shall I disconnect from it? Or shorten it there with "
        "/compact.",
    ),
    "chat.schild_hoert": ("{name} hört zu", "{name} listens"),
    "chat.an_chat": ("An den Chat.", "To the chat."),
    "chat.selbst": (
        "Der Chat hört nicht mehr zu, das mache ich selbst.",
        "The chat has stopped listening, so I'll do that myself.",
    ),
    "chat.hoert_nicht": ("Der Chat hört gerade nicht zu.", "The chat is not listening right now."),
    "chat.voll": (
        "Der Chat kommt nicht nach. Bitte einen Moment.",
        "The chat can't keep up. One moment, please.",
    ),
    "chat.karte.verbinden": ("Chat verbinden", "Connect a chat"),
    "chat.karte.bild": ("Bildschirmfoto an den Chat", "Screenshot to the chat"),
    "chat.karte.auftrag": ("Auftrag aus dem Chat", "Task from the chat"),
    "chat.karte.erklaerung": (
        "Dieser Chat möchte durch mich sprechen, Ihre Sätze mit der Sprechtaste hören und "
        "Merkzettel schreiben. Bei Bildschirmfotos und Aufträgen frage ich jedes Mal.",
        "This chat wants to speak through me, hear what you say with push-to-talk and write "
        "notes. For screenshots and tasks I ask every time.",
    ),
    "speicher.vram": (
        "Auf der Grafikkarte {frei} von {ganz} GB.",
        "On the GPU {frei} of {ganz} GB.",
    ),
    "speicher.ich": ("Ich brauche {gb} GB.", "I use {gb} GB."),
    "speicher.unbekannt": (
        "Wie viel Speicher frei ist, kann ich hier nicht messen.",
        "I can't measure the free RAM here.",
    ),
    "speicher.helfer": (
        "Für Helfer ist im Arbeitsspeicher gerade kein Platz. Schliessen Sie ein paar Programme "
        "oder Browser-Tabs, dann geht es.",
        "Your PC has no RAM left for helpers right now. Close a few programs or browser tabs, "
        "then it works.",
    ),
    "speicher.helfer_weg": (
        "Angehalten, weil der Arbeitsspeicher voll wurde.",
        "Stopped because your PC was running out of RAM.",
    ),
    "speicher.lokal": (
        "Das lokale Modell {modell} hat im Speicher gerade keinen Platz. Schliessen Sie "
        "Programme, oder nehmen Sie qwen2.5vl:3b.",
        "The local model {modell} does not fit into your PC's RAM right now. Close some programs, "
        "or use qwen2.5vl:3b.",
    ),
    "tafel.steht": ("Die Tafel steht {ort}.", "The board is {ort}."),
    "tafel.naechste": ("Die nächste Tafel kommt {ort}.", "The next board goes {ort}."),
    "tafel.frei": (
        "Die nächste Tafel kommt wieder an ihren gewohnten Platz.",
        "The next board goes back to its usual place.",
    ),
    "tafel.mass": ("So gross bleibt die Tafel.", "The board stays that size."),
    "tafel.mass_naechste": (
        "Die nächste Tafel bekommt diese Grösse.",
        "The next board gets that size.",
    ),
    "tafel.nicht_groesser": (
        "Grösser geht es auf diesem Bildschirm nicht.",
        "It can't get any bigger on this screen.",
    ),
    "tafel.nicht_kleiner": (
        "Kleiner wäre es nicht mehr lesbar.",
        "Any smaller and it would not be readable.",
    ),
    "tafel.schon_so": ("So steht sie schon.", "It is already like that."),
    "farbe.statt": (
        "«{wort}» hat die Tafel nicht, ich nehme {farbe}.",
        "The board has no «{wort}», I am using {farbe}.",
    ),
    "farbe.rot": ("Rot", "red"),
    "farbe.blau": ("Blau", "blue"),
    "farbe.gelb": ("Gelb", "yellow"),
    "farbe.mint": ("Grün", "green"),
    "farbe.weiss": ("Weiss", "white"),
    "tafel.oben_links": ("oben links", "at the top left"),
    "tafel.oben": ("oben", "at the top"),
    "tafel.oben_rechts": ("oben rechts", "at the top right"),
    "tafel.links": ("links", "on the left"),
    "tafel.mitte": ("in der Mitte", "in the middle"),
    "tafel.rechts": ("rechts", "on the right"),
    "tafel.umgezogen": ("Da ist sie.", "There it is."),
    "tafel.schon_dort": ("Da steht sie schon.", "It is already there."),
    "tafel.keine": ("Es steht gerade keine Tafel da.", "There is no board up right now."),
    "tafel.ein_schirm": ("Diesen Bildschirm finde ich nicht.", "I can't find that screen."),
    "tafel.unten_links": ("unten links", "at the bottom left"),
    "tafel.unten": ("unten", "at the bottom"),
    "tafel.unten_rechts": ("unten rechts", "at the bottom right"),
    "zettel.an": ("Hier ist Ihr Merkzettel.", "Here are your notes."),
    "zettel.meine_schritte": ("Meine Schritte", "My steps"),
    "zettel.keiner": ("Sie haben keinen Merkzettel.", "You have no notes."),
    "zettel.haken": ("Abgehakt: {was}", "Checked off: {was}"),
    "zettel.offen": ("Wieder offen: {was}", "Open again: {was}"),
    "zettel.streiche": (
        "Gestrichen: {was}. «Hol das zurück» bringt es wieder.",
        "Crossed out: {was}. «Bring that back» restores it.",
    ),
    "zettel.zurueck": ("Wieder da: {was}", "Back again: {was}"),
    "zettel.schritte_gleich": (
        "Sobald ich mehrere Schritte habe, stehen sie auf dem Merkzettel.",
        "As soon as I have several steps, they will be on a note.",
    ),
    "zettel.schritte_keine": (
        "Gerade arbeite ich an nichts mit mehreren Schritten.",
        "I'm not working on anything with several steps right now.",
    ),
    "lang.los": (
        "Das dauert etwas, {n} Schritte. Zuerst: {was}.",
        "This will take a while, {n} steps. First: {was}.",
    ),
    "lang.mitten": (
        "Das dauert noch etwas, {k} von {n} sind erledigt. Jetzt: {was}.",
        "This takes a bit longer, {k} of {n} are done. Now: {was}.",
    ),
    "lang.laenger": ("Das dauert länger, ich bleibe dran.", "This takes longer, I'll keep at it."),
    "lang.soll_ich": (
        "Es ist noch nicht alles fertig. Soll ich dranbleiben?",
        "It isn't all done yet. Shall I keep at it?",
    ),
    "lang.weiter_geht": ("Soll ich weitermachen?", "Shall I go on?"),
    "lang.woran": (
        "Gerade läuft nichts, woran ich bleiben könnte. Sagen Sie mir einfach, was am Ende da "
        "sein soll.",
        "There is nothing running that I could keep at. Just tell me what should be done at the "
        "end.",
    ),
    "lang.frage": (
        "Eine Frage nebenbei: {frage} Ich nehme sonst: {vorauswahl}.",
        "A quick question: {frage} Otherwise I'll go with: {vorauswahl}.",
    ),
    "blase.bleib": ("Ich bleibe dran.", "I'll keep at it."),
    "dauer.weiter": ("Ich mache dort weiter, wo ich war.", "Picking up where I left off."),
    "dauer.was": ("Was soll am Ende da sein?", "What should be done at the end?"),
    "dauer.lokal": (
        "Lange Aufträge gehen nur mit Claude, nicht mit dem lokalen Modell.",
        "Long tasks only work with Claude, not with the local model.",
    ),
    "dauer.keiner": (
        "Es gibt keinen angehaltenen langen Auftrag.",
        "There is no paused long task.",
    ),
    "dauer.stelle": (
        "Ich komme nicht weiter, {n} Durchgänge brachten nichts Neues.",
        "I'm stuck, {n} passes brought nothing new.",
    ),
    "dauer.zeit": (
        "Die Zeit für einen langen Auftrag ist um, {n} Minuten.",
        "Time is up for a long task, {n} minutes.",
    ),
    "dauer.kosten": (
        "Die Kostengrenze für einen langen Auftrag ist erreicht, {n} Dollar.",
        "The cost limit for a long task is reached, {n} dollars.",
    ),
    "dauer.durchgaenge": ("Nach {n} Durchgängen ist Schluss.", "I stop after {n} passes."),
    "dauer.offen": ("Offen sind noch {n} Schritte.", "{n} steps are still open."),
    "dauer.offen_eins": ("Offen ist noch ein Schritt.", "One step is still open."),
    "dauer.weiter_geht": ("Soll ich daran weiterarbeiten?", "Shall I keep working on it?"),
    "dauer.auf_ja": (
        "Mir fehlt noch Ihre Freigabe. Ich zeige sie in {min} Minuten nochmals.",
        "I still need your approval. I'll show it again in {min} minutes.",
    ),
    "dauer.getan": ("Es ist alles erledigt, {n} Schritte.", "It's all done, {n} steps."),
    "dauer.getan_alles": ("Es ist alles erledigt.", "It's all done."),
    "dauer.getan_ungeprueft": (
        "Getan ist es, aber am Ergebnis nachgesehen habe ich nicht mehr.",
        "It's done, but I didn't get to check the result.",
    ),
    "dauer.wartet": (
        "{n} Sachen warten noch auf Sie, sie stehen auf dem Merkzettel.",
        "{n} things are waiting for you, they are on your note.",
    ),
    "dauer.wartet_eins": ("Auf Sie wartet noch: {was}.", "Waiting for you: {was}."),
    "video.start": (
        "Der Videomodus ist noch an: Ich bin stumm und schreibe nur, ausser Sie wollen, dass ich "
        "auch im Video rede.",
        "Video mode is still on: I'm muted and only write, unless you want me to talk in the "
        "video, too.",
    ),
    "groesse.figur": ("Jetzt so gross.", "This size now."),
    "groesse.schrift": ("Die Schrift ist jetzt so gross.", "The text is this size now."),
    "groesse.figur.ende": ("Weiter geht es nicht.", "That is as far as I go."),
    "groesse.schrift.ende": ("Weiter geht die Schrift nicht.", "That is as far as the text goes."),
    "aussehen.dunkel": ("Jetzt dunkel.", "Dark now."),
    "aussehen.hell": ("Jetzt hell.", "Light now."),
    "aussehen.klassisch": ("Die klassische Tafel.", "The classic board."),
    "sprache.en": ("Ab jetzt spreche ich Englisch.", "From now on I speak English."),
    "sprache.de": ("Ab jetzt spreche ich Deutsch.", "From now on I speak German."),
    # -- swarm (from the main program) ------------------------------------------------------------
    "schwarm.was": (
        "Was sollen die Helfer tun? Zum Beispiel: Schwarm, vergleiche die Preise für einen "
        "Monitor bei Digitec und Galaxus.",
        "What should the helpers do? For example: Swarm, compare the prices of a monitor on two "
        "shopping sites.",
    ),
    "schwarm.keine_fenster": ("Es sind keine Helferfenster offen.", "No helper windows are open."),
    "schwarm.fenster_zu": ("Die Helferfenster sind zu.", "The helper windows are closed."),
    "schwarm.nimmt_abo": (
        "Für die API fehlt der Schlüssel, darum arbeiten die Helfer mit Ihrem Abo.",
        "There is no API key, so the helpers work on your subscription.",
    ),
    "schwarm.kein_schluessel": (
        "Für den Schwarm über die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ohne "
        "Schlüssel geht: "
        "Schwarm übers Abo.",
        "The API key for the swarm is missing. The instructions are in the window. Without a key: "
        "swarm via subscription.",
    ),
    "schwarm.weg.claude_fehlt": (
        "Für den Schwarm übers Abo fehlt Claude Code auf diesem PC. Die Helfer bleiben, wo sie "
        "waren.",
        "Claude Code is missing on this PC for a swarm via subscription. The helpers stay where "
        "they were.",
    ),
    "schwarm.weg.api_fehlt": (
        "Für den Schwarm über die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Die "
        "Helfer bleiben, "
        "wo sie waren.",
        "The API key for the swarm is missing. The instructions are in the window. The helpers "
        "stay where "
        "they were.",
    ),
    "schwarm.weg.gemini_paket": (
        "Für Gemini fehlt das Paket am PC. Die Anleitung steht im Fenster.",
        "The Gemini package is missing on this PC. The instructions are in the window.",
    ),
    "schwarm.weg.gemini_schluessel": (
        "Für Gemini fehlt der Schlüssel. Die Anleitung steht im Fenster.",
        "The Gemini key is missing. The instructions are in the window.",
    ),
    "schwarm.weg.api": (
        "Ab jetzt denken die Helfer über die API, das kostet Guthaben.",
        "From now on the helpers think through the API, that costs credits.",
    ),
    "schwarm.weg.abo": (
        "Ab jetzt denken die Helfer über Ihr Abo. Jeder startet Claude Code, das dauert etwas "
        "länger.",
        "From now on the helpers think through your subscription. Each one starts Claude Code, "
        "that takes a bit "
        "longer.",
    ),
    "schwarm.weg.gemini": (
        "Ab jetzt denken die Helfer mit Gemini, das kostet Gemini-Guthaben.",
        "From now on the helpers think with Gemini, that costs Gemini credits.",
    ),
    "schwarm.modell": (
        "Ab jetzt denken die Helfer mit {name}.",
        "From now on the helpers think with {name}.",
    ),
    "schwarm.modell_deckel": (
        " Je Helfer höchstens {betrag}, das reicht für {reicht} Runden.",
        " At most {betrag} per helper, that's enough for {reicht} rounds.",
    ),
    "zahlwoerter.an": (
        "Zahlwörter-Sperre an. Fenster mit Wörtern wie Payment, Checkout oder Bezahlen im Titel "
        "sind wieder gesperrt.",
        "Payment-word block on. Windows with words like Payment, Checkout or Pay in the title are "
        "blocked again.",
    ),
    "zahlwoerter.aus": (
        "Zahlwörter-Sperre aus. Fenster mit Wörtern wie Payment im Titel sind frei; Banken, "
        "Zahlungsdienste und Felder "
        "für Karten, Konten und Passwörter bleiben gesperrt.",
        "Payment-word block off. Windows with words like Payment in the title are allowed; banks, "
        "payment services "
        "and fields for cards, accounts and passwords stay blocked.",
    ),
    "claude.api": (
        "Achtung, Claude hat auf die bezahlte API umgestellt. Ab dem nächsten Auftrag kostet es "
        "Guthaben.",
        "Heads-up: Claude switched to the paid API. From the next task on it uses credits.",
    ),
    "claude.api_kurz": (
        "Claude hat auf die bezahlte API umgestellt",
        "Claude switched to the paid API",
    ),
    "claude.umgestellt": ("Claude stellt um: {satz}", "Claude is changing a setting: {satz}"),
    # -- swarm (swarm.py, swarm_cli.py): written in German, translated with translate ---------
    "betrag.cent": ("{n} Cent", "{n} cents"),
    "betrag.dollar": ("{n} Dollar", "{n} dollars"),
    "betrag.unter": ("unter 1 Cent", "under 1 cent"),
    "runden.alle": ("alle {n}", "all {n}"),
    "runden.etwa": ("etwa {n}", "about {n}"),
    "schwarm.weg.schon": ("So denken die Helfer schon.", "That is how the helpers think already."),
    "schwarm.start_kurz": ("{n} Helfer sind unterwegs.", "{n} helpers are on it."),
    "schwarm.start_kurz_einer": ("Ein Helfer ist unterwegs.", "One helper is on it."),
    "schwarm.start_kurz_api": (
        "{n} Helfer sind unterwegs, höchstens {max}.",
        "{n} helpers are on it, {max} at most.",
    ),
    "schwarm.start_kurz_api_einer": (
        "Ein Helfer ist unterwegs, höchstens {max}.",
        "One helper is on it, {max} at most.",
    ),
    "schwarm.kein_platz": (
        "Für {n} reicht der freie Arbeitsspeicher gerade nicht.",
        "There is not enough free memory for {n} right now.",
    ),
    "schwarm.start_abo": (
        "Der Schwarm startet mit bis zu {n} Helfern über Ihr Abo, das zählt zum Kontingent und "
        "kostet kein Guthaben. "
        "Jeder Helfer startet Claude Code, das dauert ein paar Sekunden.",
        "The swarm starts with up to {n} helpers through your subscription, that counts toward "
        "your quota "
        "and costs no credits. Each helper starts Claude Code, that takes a few seconds.",
    ),
    "schwarm.start_abo_mit": (
        "Der Schwarm startet mit bis zu {n} Helfern mit {name} über Ihr Abo, das zählt zum "
        "Kontingent und kostet "
        "kein Guthaben. Jeder Helfer startet Claude Code, das dauert ein paar Sekunden.",
        "The swarm starts with up to {n} helpers with {name} through your subscription, that "
        "counts toward your "
        "quota and costs no credits. Each helper starts Claude Code, that takes a few seconds.",
    ),
    "schwarm.start_gemini": (
        "Der Schwarm startet mit bis zu {n} Helfern über die Gemini-API, das kostet Guthaben, "
        "geschätzt höchstens "
        "{max}.",
        "The swarm starts with up to {n} helpers through the Gemini API, that costs credits, an "
        "estimated {max} "
        "at most.",
    ),
    "schwarm.start_api": (
        "Der Schwarm startet mit bis zu {n} Helfern über die API, das kostet Guthaben: geschätzt "
        "{geschaetzt}, "
        "höchstens {max}, je Helfer {betrag} für {reicht} Runden.",
        "The swarm starts with up to {n} helpers through the API, that costs credits: an "
        "estimated {geschaetzt}, "
        "at most {max}, {betrag} per helper for {reicht} rounds.",
    ),
    "schwarm.start_api_mit": (
        "Der Schwarm startet mit bis zu {n} Helfern mit {name} über die API, das kostet Guthaben: "
        "geschätzt "
        "{geschaetzt}, höchstens {max}, je Helfer {betrag} für {reicht} Runden.",
        "The swarm starts with up to {n} helpers with {name} through the API, that costs credits: "
        "an estimated "
        "{geschaetzt}, at most {max}, {betrag} per helper for {reicht} rounds.",
    ),
    "schwarm.start_api_knapp": (
        "Der Schwarm startet mit bis zu {n} Helfern über die API, das kostet Guthaben: geschätzt "
        "{geschaetzt}, "
        "höchstens {max}. Ihre Kostengrenze je {je} lässt jedem Helfer nur {betrag}, das reicht "
        "für {reicht} "
        "Runden.",
        "The swarm starts with up to {n} helpers through the API, that costs credits: an "
        "estimated "
        "{geschaetzt}, at most {max}. Your cost limit per {je} leaves each helper only {betrag}, "
        "that's enough "
        "for {reicht} rounds.",
    ),
    "schwarm.start_api_mit_knapp": (
        "Der Schwarm startet mit bis zu {n} Helfern mit {name} über die API, das kostet Guthaben: "
        "geschätzt "
        "{geschaetzt}, höchstens {max}. Ihre Kostengrenze je {je} lässt jedem Helfer nur "
        "{betrag}, das "
        "reicht für {reicht} Runden.",
        "The swarm starts with up to {n} helpers with {name} through the API, that costs credits: "
        "an "
        "estimated {geschaetzt}, at most {max}. Your cost limit per {je} leaves each helper only "
        "{betrag}, "
        "that's enough for {reicht} rounds.",
    ),
    "schwarm.zu_knapp": (
        "Ihre Kostengrenze je {je} lässt {n} Helfern mit {name} nicht einmal eine Runde, es sind "
        "noch {betrag} frei. "
        "Weniger Helfer, Haiku oder eine höhere Grenze unter [kosten] in einstellungen.toml.",
        "Your cost limit per {je} doesn't leave {n} helpers with {name} even one round, {betrag} "
        "is left. Fewer "
        "helpers, Haiku, or a higher limit under [kosten] in einstellungen.toml.",
    ),
    "helfer.budget": (
        "Helfer {nr} hat sein Budget von {betrag} nach {runden} Runden aufgebraucht.",
        "Helper {nr} used up its budget of {betrag} after {runden} rounds.",
    ),
    "helfer.grenze": (
        "Helfer {nr} hielt nach {runden} Runden an Ihrer Kostengrenze je {je} an.",
        "Helper {nr} stopped after {runden} rounds at your cost limit per {je}.",
    ),
    "helfer.runden": (
        "Helfer {nr} kam in {runden} Runden nicht ans Ziel.",
        "Helper {nr} didn't finish in {runden} rounds.",
    ),
    "helfer.zeit": (
        "Helfer {nr} kam in der Zeitgrenze nicht ans Ziel.",
        "Helper {nr} didn't finish within the time limit.",
    ),
    "helfer.stelle": ("Helfer {nr} kam nicht mehr weiter.", "Helper {nr} got stuck."),
    "helfer.still": ("Helfer {nr} antwortete nicht mehr.", "Helper {nr} stopped responding."),
    "helfer.aktionen": (
        "Helfer {nr} hielt nach zu vielen Aktionen an.",
        "Helper {nr} stopped after too many actions.",
    ),
    "helfer.text": ("Helfer {nr}: {text}", "Helper {nr}: {text}"),
    "helfer.name": ("Helfer {nr}", "Helper {nr}"),
    "schwarm.nicht_ans_ziel": (
        "Die Helfer sind nicht ans Ziel gekommen.",
        "The helpers didn't reach the goal.",
    ),
    "schwarm.nicht_ans_ziel_grund": (
        "Die Helfer sind nicht ans Ziel gekommen: {grund}",
        "The helpers didn't reach the goal: {grund}",
    ),
    "schwarm.keine_antwort": ("keine Antwort", "no answer"),
    "schwarm.angehalten": (
        "Schwarm angehalten, die Helferfenster sind zu.",
        "Swarm stopped, the helper windows are closed.",
    ),
    "schwarm.agy": (
        "Antigravity kann ich für Helfer noch nicht einsetzen: Ich kann ihm meine "
        "Browser-Werkzeuge nicht nur für eine "
        "Sitzung geben und seine eigenen Werkzeuge nicht sicher abschalten. Nehmen Sie API, Abo "
        "oder Gemini.",
        "I can't use Antigravity for helpers yet: I can't give it my browser tools for one "
        "session only, and I can't "
        "safely switch off its own tools. Use the API, the subscription or Gemini.",
    ),
    "schwarm.abo_fehlt": (
        "Für den Schwarm übers Abo fehlt Claude Code auf diesem PC. Ich bleibe bei der API, wenn "
        "Sie 'Schwarm über "
        "die API' sagen.",
        "Claude Code is missing on this PC for a swarm via subscription. I'll use the API if you "
        "say 'swarm over "
        "the API'.",
    ),
    "schwarm.gemini_modell": (
        "Für den Schwarm mit Gemini fehlt das Modell: in einstellungen.toml unter [schwarm] "
        "gemini_modell "
        "eintragen.",
        "The model for a swarm with Gemini is missing: set gemini_modell under [schwarm] in "
        "einstellungen.toml.",
    ),
    "schwarm.gemini_nicht": ("Gemini ist hier nicht eingerichtet.", "Gemini isn't set up here."),
    "schwarm.gemini_paket": (
        "Für Gemini fehlt das Paket am PC. Einmal: uv sync --extra gemini.",
        "The Gemini package is missing on this PC. Once: uv sync --extra gemini.",
    ),
    "schwarm.gemini_start": (
        "Gemini lässt sich nicht starten: {grund}. Schlüssel: uv run morph schluessel gemini.",
        "Gemini can't be started: {grund}. Key: uv run morph schluessel gemini.",
    ),
    "schwarm.gemini_lehnt": ("Das lehnt Gemini ab.", "Gemini declines that."),
    "schwarm.playwright": (
        "Für den Schwarm fehlt Playwright am PC. Einmal: uv sync, dann uv run playwright install "
        "chromium.",
        "Playwright is missing on this PC for the swarm. Once: uv sync, then uv run playwright "
        "install chromium.",
    ),
    "schwarm.chromium": (
        "Chromium fehlt am PC. Einmal: uv run playwright install chromium.",
        "Chromium is missing on this PC. Once: uv run playwright install chromium.",
    ),
    "schwarm.browser": (
        "Das Browserfenster ging nicht auf: {grund}",
        "The browser window didn't open: {grund}",
    ),
    "schwarm.api_schluessel": (
        "Für den Schwarm über die API fehlt der Schlüssel: uv run morph schluessel anthropic.",
        "The API key for the swarm is missing: uv run morph schluessel anthropic.",
    ),
    "schwarm.zu_lang": (
        "Die Antwort wurde zu lang, abgebrochen.",
        "The answer got too long, stopped.",
    ),
    "chip.denkt": ("denkt nach", "thinking"),
    "chip.wartet": ("wartet auf Ihre Freigabe", "waiting for your approval"),
    "chip.liest": ("liest {was}", "reading {was}"),
    "chip.seite": ("die Seite", "the page"),
    "chip.oeffnet": ("öffnet {host}", "opening {host}"),
    "chip.klickt": ("klickt «{name}»", "clicking «{name}»"),
    "chip.tippt": ("tippt in «{name}»", "typing into «{name}»"),
    "chip.zurueck": ("geht zurück", "going back"),
    "chip.startet": ("startet Claude Code", "starting Claude Code"),
    "aktion.klick_auf": ("Klick auf «{name}»", "Click on «{name}»"),
    "aktion.tippen_in": ("Tippen in «{name}»", "Typing into «{name}»"),
    "aktion.tippen_enter": ("Tippen in «{name}» und Enter", "Typing into «{name}» and Enter"),
    # -- approval (card) --------------------------------------------------------------------------
    "karte.hinweis": (
        "Zweimal kurz {taste} tippen: abschicken. Escape: verwerfen.",
        "Tap {taste} twice: send. Escape: discard.",
    ),
    "karte.bereit": (
        "Entwurf bereit: {aktion}. Zweimal {taste} tippen schickt ab, Escape verwirft.",
        "Draft ready: {aktion}. Tap {taste} twice to send, Escape discards.",
    ),
    "karte.bereit_kurz": (
        "Zweimal {taste} tippen stimmt zu, Escape verwirft.",
        "Tap {taste} twice to approve, Escape discards.",
    ),
    "karte.hinweis_leicht": (
        "{taste} halten und «Ja» sagen, oder zweimal kurz tippen: zustimmen. Escape: verwerfen.",
        "Hold {taste} and say «yes», or tap it twice: approve. Escape: discard.",
    ),
    "karte.hinweis_mit_namen": (
        "Es geht auch «{weck}, abschicken».",
        "«{weck}, send it» works too.",
    ),
    "karte.nur_mit_namen": (
        "Sagen Sie bitte meinen Namen dazu, {weck}, oder klicken Sie.",
        "Please say my name with it, {weck}, or click.",
    ),
    "karte.hinweis_name": (
        "Ohne Taste geht auch «{weck}, mach es trotzdem».",
        "Without the key, «{weck}, do it anyway» works too.",
    ),
    "karte.ton": (
        "Da läuft etwas in {programm}, darum zählt gesprochen nichts. Ein Klick genügt.",
        "Something is playing in {programm}, so a spoken yes doesn't count. One click is enough.",
    ),
    "karte.ton_unklar": (
        "Ich weiss nicht, ob am PC gerade etwas läuft, darum zählt gesprochen nichts. Ein Klick "
        "genügt.",
        "I can't tell whether something is playing on the PC, so a spoken yes doesn't count. One "
        "click is enough.",
    ),
    "karte.zugleich": (
        "Da habe ich selbst geredet, bitte nochmals sagen.",
        "I was talking myself just then, please say it again.",
    ),
    "karte.zu_frueh": (
        "Da stand diese Karte noch nicht, bitte nochmals sagen.",
        "This card wasn't up yet, please say it again.",
    ),
    "karte.angehalten": (
        "Angehalten. «Ja» sagen: weitermachen. «Nein» sagen oder Escape: verwerfen.",
        "Paused. Say «yes»: go on. Say «no» or Escape: discard.",
    ),
    "karte.nicht_verstanden_leicht": (
        "Nicht verstanden. Soll ich?",
        "I didn't catch that. Shall I?",
    ),
    "karte.eigenes_ja": ("Für das hier brauche ich ein eigenes Ja.", "This one needs its own yes."),
    "karte.fast_leicht": (
        "Soll ich? Ich brauche ein klares Wort dazu.",
        "Shall I? I need a clear word on that.",
    ),
    # To be heard instead of the sentence on the card: if the user presses the key before Morph has
    # finished, the last word is at the start of the recording, and "abschicken" or "löschen" would
    # be a yes there
    "karte.sage.abschicken": ("Soll das so hinausgehen?", "Is it fine to send like this?"),
    "karte.sage.loeschen": ("Soll das wirklich weg?", "Shall I really delete this?"),
    "karte.verworfen": ("Verworfen.", "Discarded."),
    "karte.halten": (
        "Dafür genügt ein Klick auf der Karte, oder zweimal kurz {taste} tippen.",
        "One click on the card is enough for that, or tap {taste} twice.",
    ),
    "karte.nicht_verstanden": (
        "Nicht verstanden. Zweimal {taste} tippen schickt ab, Escape verwirft.",
        "I didn't catch that. Tap {taste} twice to send, Escape discards.",
    ),
    "karte.fast": (
        "Zum Abschicken auf der Karte klicken, oder zweimal {taste} tippen.",
        "To send it, click on the card, or tap {taste} twice.",
    ),
    "karte.ich_warte": ("Ich warte.", "I'll wait."),
    "karte.rest": ("Noch {n} Zeichen, hier nicht zu sehen", "{n} more characters not shown here"),
    "karte.verfallen": ("Entwurf verfallen.", "Draft expired."),
    "karte.wird_ausgefuehrt": ("wird ausgeführt: {aktion}", "running: {aktion}"),
    "karte.taste_bricht_ab": (
        "Escape oder Sprechtaste bricht ab",
        "Escape or push-to-talk cancels",
    ),
    "karte.abgebrochen": ("Abgebrochen.", "Cancelled."),
    # The sentence at the top of the card (card_sentence): a question if the card waits, otherwise
    # what happens in a moment
    "karte.frage.klick_auf": ("Soll ich auf «{name}» klicken?", "Shall I click «{name}» for you?"),
    "karte.gleich.klick_auf": ("Ich klicke gleich auf «{name}»", "About to click «{name}»"),
    "karte.frage.klick": ("Soll ich hier klicken?", "Shall I click here?"),
    "karte.gleich.klick": ("Ich klicke gleich hier", "About to click here"),
    "karte.frage.abschicken": ("Soll ich das abschicken?", "Shall I send this?"),
    "karte.gleich.abschicken": ("Ich schicke das gleich ab", "About to send this"),
    "karte.frage.loeschen": ("Soll ich das löschen?", "Shall I delete this?"),
    "karte.gleich.loeschen": ("Ich lösche das gleich", "About to delete this"),
    "karte.frage.terminal": (
        "Soll ich das im Terminal ausführen?",
        "Shall I run this in the terminal?",
    ),
    "karte.gleich.terminal": (
        "Ich führe das gleich im Terminal aus",
        "About to run this in the terminal",
    ),
    "karte.frage.starten": ("Soll ich dieses Programm starten?", "Shall I start this program?"),
    "karte.gleich.starten": ("Ich starte gleich dieses Programm", "About to start this program"),
    "karte.frage.tippen": ("Soll ich das eintippen?", "Shall I type this?"),
    "karte.gleich.tippen": ("Ich tippe das gleich ein", "About to type this"),
    "karte.frage.taste": ("Soll ich diese Taste drücken?", "Shall I press this key?"),
    "karte.gleich.taste": ("Ich drücke gleich diese Taste", "About to press this key"),
    "karte.frage.ziehen": ("Soll ich das verschieben?", "Shall I move this?"),
    "karte.gleich.ziehen": ("Ich verschiebe das gleich", "About to move this"),
    "karte.frage.ablegen": ("Soll ich das hier ablegen?", "Shall I drop it here?"),
    "karte.gleich.ablegen": ("Ich lege das gleich hier ab", "About to drop it here"),
    "karte.frage.oeffnen": ("Soll ich das öffnen?", "Shall I open this?"),
    "karte.gleich.oeffnen": ("Ich öffne das gleich", "About to open this"),
    "karte.frage.seite": ("Soll ich diese Seite öffnen?", "Shall I open this page?"),
    "karte.gleich.seite": ("Ich öffne gleich diese Seite", "About to open this page"),
    "karte.frage.bild": ("Soll ich dieses Bild einfügen?", "Shall I paste this picture?"),
    "karte.gleich.bild": ("Ich füge gleich dieses Bild ein", "About to paste this picture"),
    "karte.gleich": ("Gleich: {aktion}", "Next: {aktion}"),
    # Whom it goes to (recipient.py). In the spoken sentence the name is never at the end: if
    # somebody is called "Mach", that would otherwise be a yes
    "aktion.abschicken_an": ("Abschicken an «{name}»", "Sending to «{name}»"),
    "aktion.meinen": (
        "Abschicken in der Unterhaltung «{name}»",
        "Sending in the conversation «{name}»",
    ),
    "karte.frage.abschicken_an": (
        "Soll ich das an «{name}» schicken?",
        "Shall I send this to «{name}»?",
    ),
    "karte.gleich.abschicken_an": (
        "Ich schicke das gleich an «{name}»",
        "About to send this to «{name}»",
    ),
    "karte.frage.meinen": (
        "Meinen Sie die Unterhaltung «{name}»?",
        "Do you mean the conversation «{name}»?",
    ),
    "karte.gleich.meinen": (
        "Ich schicke das gleich in die Unterhaltung «{name}»",
        "About to send this into the conversation «{name}»",
    ),
    "karte.sage.abschicken_an": (
        "Soll das so an {name} hinausgehen?",
        "Is it fine to send this to {name} like this?",
    ),
    "karte.sage.meinen": (
        "Ist die Unterhaltung {name} gemeint?",
        "Is the conversation {name} the one you want?",
    ),
    "karte.ansage": ("Das geht an {name}.", "This goes to {name}."),
    "karte.ansage_ki": (
        "Das geht in die Unterhaltung {name}.",
        "This goes into the conversation {name}.",
    ),
    "karte.an": ("an «{name}»", "to «{name}»"),
    "karte.passt_auch": ("«{name}» passt auch dazu", "«{name}» fits too"),
    "karte.an_unbekannt": (
        "An wen es geht, nennt Windows hier nicht",
        "Windows doesn't say who this goes to",
    ),
    "karte.an_unbekannt_ki": (
        "In welche Unterhaltung es geht, nennt Windows hier nicht",
        "Windows doesn't say which conversation this goes into",
    ),
    "befehl.loescht": (
        "Das löscht oder überschreibt etwas, beendet etwas oder ändert Windows.",
        "This deletes, overwrites or ends something, or changes Windows.",
    ),
    "befehl.push": ("Das geht hinaus ins Netz.", "This goes out to the internet."),
    "befehl.push_was": ("Hinaus gehen {n} Commits nach {wohin}:", "{n} commits go out to {wohin}:"),
    "befehl.push_nichts": (
        "Hier gibt es nichts, was nicht schon auf {wohin} ist.",
        "There is nothing here that isn't already on {wohin}.",
    ),
    "befehl.push_unklar": (
        "Welche Commits hinausgehen, weiss ich nicht.",
        "I don't know which commits go out.",
    ),
    "befehl.push_dazu": (
        "Dazu kommt, was der Commit in dieser Folge festhält.",
        "Plus what the commit in this list records.",
    ),
    "befehl.hinaus": (
        "Das schickt etwas hinaus ins Netz.",
        "This sends something out to the internet.",
    ),
    "befehl.admin": (
        "Dieses Terminal hat Administratorrechte.",
        "This terminal has administrator rights.",
    ),
    "befehl.geladen": (
        "Das führt etwas aus, das aus dem Netz kommt.",
        "This runs something that comes from the internet.",
    ),
    "befehl.geheim": (
        "Darin steckt vielleicht ein Schlüssel oder ein Passwort.",
        "This may contain a key or a password.",
    ),
    # What a command does, in plain words above it (safety/commands_in_words.py). Never less than
    # what happens
    "wort.unklar": (
        "Was dieser Befehl genau tut, weiss ich nicht sicher.",
        "I don't know for certain what this command does.",
    ),
    "wort.fremd": (
        "Führt {was} aus. Was das genau tut, weiss ich nicht sicher.",
        "Runs {was}. I don't know for certain what that does.",
    ),
    "wort.liest": ("Schaut nur nach und ändert nichts.", "Only looks and changes nothing."),
    "wort.git_liest": (
        "Zeigt etwas über den Stand des Projekts.",
        "Shows something about the state of the project.",
    ),
    "wort.git_add": (
        "Merkt Änderungen für den nächsten Commit vor.",
        "Marks changes for the next commit.",
    ),
    "wort.git_commit": (
        "Hält die vorgemerkten Änderungen als Commit fest: {was}.",
        "Records the marked changes as a commit: {was}.",
    ),
    "wort.git_commit_alle": (
        "Hält alle geänderten Dateien als Commit fest: {was}.",
        "Records all changed files as a commit: {was}.",
    ),
    "wort.git_push": (
        "Schickt Ihre Commits hinaus ins Netz.",
        "Sends your commits out to the internet.",
    ),
    "wort.git_push_force": (
        "Überschreibt den Stand im Netz mit Ihrem.",
        "Overwrites what is on the internet with your state.",
    ),
    "wort.git_pull": (
        "Holt die neusten Änderungen aus dem Netz und baut sie hier ein.",
        "Gets the latest changes from the internet and merges them here.",
    ),
    "wort.git_fetch": (
        "Holt die neusten Änderungen aus dem Netz, Ihre Dateien bleiben gleich.",
        "Gets the latest changes from the internet, your files stay the same.",
    ),
    "wort.git_clone": (
        "Lädt das Projekt {was} aus dem Netz.",
        "Downloads the project {was} from the internet.",
    ),
    "wort.git_neuer_zweig": (
        "Legt den Zweig {was} an und wechselt dorthin.",
        "Creates the branch {was} and switches to it.",
    ),
    "wort.git_wechselt": ("Wechselt zum Zweig {was}.", "Switches to the branch {was}."),
    "wort.git_checkout": (
        "Wechselt zum Stand {was}. Heisst eine Datei so, verwirft es deren Änderungen.",
        "Switches to {was}. If a file has that name, its changes are discarded.",
    ),
    "wort.git_merge": (
        "Baut den Zweig {was} in den jetzigen ein.",
        "Merges the branch {was} into the current one.",
    ),
    "wort.git_rebase": (
        "Setzt Ihre Commits neu auf {was} auf.",
        "Puts your commits on top of {was} again.",
    ),
    "wort.git_zweig_loeschen": ("Löscht den Zweig {was}.", "Deletes the branch {was}."),
    "wort.git_zweig_anlegen": ("Legt den Zweig {was} an.", "Creates the branch {was}."),
    "wort.git_stash": (
        "Legt Ihre Änderungen beiseite, die Dateien sind dann wieder wie im letzten Commit.",
        "Puts your changes aside, the files are then as in the last commit.",
    ),
    "wort.git_stash_pop": (
        "Holt die beiseitegelegten Änderungen zurück.",
        "Brings back the changes that were put aside.",
    ),
    "wort.git_stash_weg": (
        "Wirft die zuletzt beiseitegelegten Änderungen weg.",
        "Throws away the changes put aside last.",
    ),
    "wort.git_stash_alle_weg": (
        "Wirft alle beiseitegelegten Änderungen weg.",
        "Throws away all changes that were put aside.",
    ),
    "wort.git_reset_hart": (
        "Verwirft alle Änderungen, die in keinem Commit stehen.",
        "Discards all changes that are in no commit.",
    ),
    "wort.git_reset_hart_auf": (
        "Setzt das Projekt auf {was} zurück und verwirft alle Änderungen, die in keinem "
        "Commit stehen.",
        "Sets the project back to {was} and discards all changes that are in no commit.",
    ),
    "wort.git_nicht_vorgemerkt": (
        "Nimmt {was} aus dem nächsten Commit heraus, die Datei bleibt.",
        "Takes {was} out of the next commit, the file stays.",
    ),
    "wort.git_restore": ("Verwirft die Änderungen an {was}.", "Discards the changes to {was}."),
    "wort.git_clean": (
        "Löscht endgültig alle Dateien im Projekt, die git nicht kennt.",
        "Permanently deletes all files in the project that git doesn't know.",
    ),
    "wort.git_clean_alles": (
        "Löscht endgültig alle Dateien im Projekt, die git nicht kennt, auch die absichtlich "
        "ausgenommenen.",
        "Permanently deletes all files in the project that git doesn't know, even the ones left "
        "out on purpose.",
    ),
    "wort.git_init": (
        "Macht aus diesem Ordner ein git-Projekt.",
        "Turns this folder into a git project.",
    ),
    "wort.pakete_abgleichen": (
        "Gleicht die Pakete mit dem ab, was dieses Projekt verlangt.",
        "Brings the packages in line with what this project asks for.",
    ),
    "wort.installiert": ("Lädt und installiert {was}.", "Downloads and installs {was}."),
    "wort.installiert_pc": (
        "Lädt und installiert {was} für den ganzen PC.",
        "Downloads and installs {was} for the whole PC.",
    ),
    "wort.installiert_liste": (
        "Lädt und installiert alles, was in {was} steht.",
        "Downloads and installs everything listed in {was}.",
    ),
    "wort.paket_weg": ("Entfernt das Paket {was}.", "Removes the package {was}."),
    "wort.projekt_pakete": (
        "Lädt und installiert die Pakete dieses Projekts.",
        "Downloads and installs the packages of this project.",
    ),
    "wort.projekt_pakete_neu": (
        "Löscht die Pakete dieses Projekts und installiert sie neu.",
        "Deletes the packages of this project and installs them again.",
    ),
    "wort.projekt_startet": (
        "Startet {was}, so wie es im Projekt festgelegt ist.",
        "Starts {was} the way the project defines it.",
    ),
    "wort.projekt_start": (
        "Startet das Projekt, so wie es dort festgelegt ist.",
        "Starts the project the way it is defined there.",
    ),
    "wort.npm_publish": (
        "Veröffentlicht dieses Projekt als Paket, für alle sichtbar.",
        "Publishes this project as a package that everybody can see.",
    ),
    "wort.npx": (
        "Lädt {was} aus dem Netz, falls es fehlt, und startet es.",
        "Downloads {was} from the internet if it is missing, and starts it.",
    ),
    "wort.programm_installiert": (
        "Lädt und installiert das Programm {was}.",
        "Downloads and installs the program {was}.",
    ),
    "wort.programm_weg": ("Deinstalliert das Programm {was}.", "Uninstalls the program {was}."),
    "wort.programm_neu": (
        "Bringt das Programm {was} auf den neusten Stand.",
        "Updates the program {was}.",
    ),
    "wort.programme_neu": ("Bringt alle Programme auf den neusten Stand.", "Updates all programs."),
    "wort.loescht": (
        "Löscht {was}, endgültig, ohne Papierkorb.",
        "Deletes {was} permanently, not to the Recycle Bin.",
    ),
    "wort.loescht_alles": (
        "Löscht {was} mit allem darin, endgültig, ohne Papierkorb.",
        "Deletes {was} with everything in it, permanently, not to the Recycle Bin.",
    ),
    "wort.ordner_neu": ("Legt den Ordner {was} an.", "Creates the folder {was}."),
    "wort.datei_neu": ("Legt die Datei {was} an.", "Creates the file {was}."),
    "wort.kopiert": ("Kopiert {was} nach {wohin}.", "Copies {was} to {wohin}."),
    "wort.verschiebt": ("Verschiebt {was} nach {wohin}.", "Moves {was} to {wohin}."),
    "wort.umbenannt": ("Benennt {was} in {wohin} um.", "Renames {was} to {wohin}."),
    "wort.ordner_wechsel": ("Wechselt in den Ordner {was}.", "Goes to the folder {was}."),
    "wort.oeffnet": ("Öffnet {was}.", "Opens {was}."),
    "wort.vscode": ("Öffnet {was} in VS Code.", "Opens {was} in VS Code."),
    "wort.beendet": (
        "Beendet {was} sofort, Ungespeichertes ist dann weg.",
        "Ends {was} at once, anything unsaved is lost.",
    ),
    "wort.pc_neustart": ("Startet den PC neu.", "Restarts the PC."),
    "wort.pc_aus": ("Schaltet den PC aus.", "Shuts the PC down."),
    "wort.pc_doch_nicht": ("Bricht das geplante Ausschalten ab.", "Cancels the planned shutdown."),
    "wort.skript": (
        "Startet das Programm {was}. Was es tut, steht in der Datei.",
        "Starts the program {was}. What it does is written in the file.",
    ),
    "wort.tests": ("Startet die Tests.", "Runs the tests."),
    "wort.tests_aus": ("Startet die Tests aus {was}.", "Runs the tests in {was}."),
    "wort.code_pruefen": (
        "Prüft den Code und ändert ihn nicht.",
        "Checks the code and doesn't change it.",
    ),
    "wort.code_besser": (
        "Prüft den Code und bessert ihn gleich aus.",
        "Checks the code and mends it right away.",
    ),
    "wort.code_form": (
        "Bringt den Code in eine einheitliche Form.",
        "Puts the code into one consistent format.",
    ),
    "wort.claude": ("Startet Claude Code.", "Starts Claude Code."),
    "wort.ssh": ("Meldet sich bei {was} an.", "Logs in to {was}."),
    "wort.ssh_befehl": (
        "Meldet sich bei {was} an und führt dort aus, was dahinter steht.",
        "Logs in to {was} and runs there what stands behind it.",
    ),
    "wort.uebers_netz": (
        "Kopiert {was} übers Netz nach {wohin}.",
        "Copies {was} over the network to {wohin}.",
    ),
    "wort.holt_seite": ("Ruft {was} aus dem Netz ab.", "Fetches {was} from the internet."),
    "wort.holt_datei": (
        "Lädt {was} aus dem Netz in die Datei {wohin}.",
        "Downloads {was} from the internet into the file {wohin}.",
    ),
    # The same as a question that is said aloud: "Soll ich {tun}?" is no longer than the question
    # that says nothing. No name stands at the end, see karte.sage
    "tun.seite": ("die Seite {was} öffnen", "open the page {was}"),
    "tun.tasten": ("{was} drücken", "press {was}"),
    "tun.terminal_tasten": ("im Terminal {was} drücken", "press {was} in the terminal"),
    "tun.neuer_tab": ("im Terminal einen neuen Tab öffnen", "open a new tab in the terminal"),
    "tun.tab_zu": ("diesen Tab im Terminal schliessen", "close this tab in the terminal"),
    "tun.abbruch": (
        "beenden, was im Terminal gerade läuft",
        "end what is running in the terminal",
    ),
    "karte.sage.tun": ("Soll ich {tun}?", "Shall I {tun} now?"),
    "karte.sage.reihe": (
        "Soll ich {n} Befehle ausführen, darunter {tun}?",
        "Shall I run {n} commands, among them {tun}, now?",
    ),
    "tun.git_add": ("die Änderungen für den Commit vormerken", "mark the changes for the commit"),
    "tun.git_commit": ("die Änderungen als Commit festhalten", "record the changes as a commit"),
    "tun.git_commit_alle": (
        "alle Änderungen als Commit festhalten",
        "record all changes as a commit",
    ),
    "tun.git_push": ("Ihre Commits ins Netz schicken", "send your commits out to the internet"),
    "tun.git_push_force": (
        "den Stand im Netz mit Ihrem überschreiben",
        "overwrite the state on the internet with yours",
    ),
    "tun.git_pull": ("die neusten Änderungen holen", "get the latest changes"),
    "tun.git_fetch": (
        "nach neuen Änderungen im Netz schauen",
        "look for new changes on the internet",
    ),
    "tun.git_clone": ("das Projekt {was} aus dem Netz laden", "download the project {was}"),
    "tun.git_neuer_zweig": (
        "den Zweig {was} anlegen und dorthin wechseln",
        "create the branch {was} and switch to it",
    ),
    "tun.git_wechselt": ("zum Zweig {was} wechseln", "switch to the branch {was}"),
    "tun.git_checkout": ("zum Stand {was} wechseln", "switch to {was}"),
    "tun.git_merge": ("den Zweig {was} einbauen", "merge the branch {was}"),
    "tun.git_rebase": (
        "Ihre Commits neu auf {was} aufsetzen",
        "put your commits on top of {was} again",
    ),
    "tun.git_zweig_loeschen": ("den Zweig {was} löschen", "delete the branch {was}"),
    "tun.git_zweig_anlegen": ("den Zweig {was} anlegen", "create the branch {was}"),
    "tun.git_stash": ("Ihre Änderungen beiseitelegen", "put your changes aside"),
    "tun.git_stash_pop": (
        "die beiseitegelegten Änderungen zurückholen",
        "bring back the changes that were put aside",
    ),
    "tun.git_stash_weg": (
        "die zuletzt beiseitegelegten Änderungen wegwerfen",
        "throw away the changes put aside last",
    ),
    "tun.git_stash_alle_weg": (
        "alle beiseitegelegten Änderungen wegwerfen",
        "throw away all changes that were put aside",
    ),
    "tun.git_reset_hart": (
        "alle Änderungen ohne Commit endgültig entfernen",
        "remove all changes without a commit for good",
    ),
    "tun.git_reset_hart_auf": (
        "das Projekt ganz auf {was} zurücksetzen",
        "set the whole project back to {was}",
    ),
    "tun.git_nicht_vorgemerkt": (
        "{was} aus dem nächsten Commit nehmen",
        "take {was} out of the next commit",
    ),
    "tun.git_restore": ("die Änderungen an {was} zurücknehmen", "take back the changes to {was}"),
    "tun.git_clean": (
        "alle für git unbekannten Dateien löschen",
        "delete all files unknown to git",
    ),
    "tun.git_clean_alles": (
        "alle für git unbekannten Dateien löschen, auch die ausgenommenen",
        "delete all files unknown to git, even the ones left out on purpose",
    ),
    "tun.git_init": ("hier ein git-Projekt anlegen", "make a git project here"),
    "tun.pakete_abgleichen": (
        "die Pakete des Projekts abgleichen",
        "bring the packages of the project in line",
    ),
    "tun.installiert": ("{was} installieren", "install {was}"),
    "tun.installiert_pc": (
        "{was} für den ganzen PC installieren",
        "install {was} for the whole PC",
    ),
    "tun.installiert_liste": ("alles aus {was} installieren", "install everything from {was}"),
    "tun.paket_weg": ("das Paket {was} entfernen", "remove the package {was}"),
    "tun.projekt_pakete": (
        "die Pakete des Projekts installieren",
        "install the packages of the project",
    ),
    "tun.projekt_pakete_neu": (
        "die Pakete des Projekts löschen und neu installieren",
        "delete the packages of the project and install them again",
    ),
    "tun.projekt_startet": ("{was} aus dem Projekt starten", "start {was} from the project"),
    "tun.projekt_start": ("das Projekt starten", "start the project"),
    "tun.npm_publish": (
        "das Projekt für alle sichtbar veröffentlichen",
        "publish the project for everybody",
    ),
    "tun.npx": ("{was} aus dem Netz holen und starten", "get {was} from the internet and start it"),
    "tun.programm_installiert": ("das Programm {was} installieren", "install the program {was}"),
    "tun.programm_weg": ("das Programm {was} deinstallieren", "uninstall the program {was}"),
    "tun.programm_neu": ("das Programm {was} erneuern", "update the program {was}"),
    "tun.programme_neu": ("alle Programme erneuern", "update all programs"),
    "tun.loescht": ("{was} endgültig löschen", "permanently delete {was}"),
    "tun.loescht_alles": (
        "{was} mit allem darin endgültig löschen",
        "permanently delete {was} with everything in it",
    ),
    "tun.ordner_neu": ("den Ordner {was} anlegen", "create the folder {was}"),
    "tun.datei_neu": ("die Datei {was} anlegen", "create the file {was}"),
    "tun.kopiert": ("{was} nach {wohin} kopieren", "copy {was} to {wohin}"),
    "tun.verschiebt": ("{was} nach {wohin} verschieben", "move {was} to {wohin}"),
    "tun.umbenannt": ("{was} in {wohin} umbenennen", "rename {was} to {wohin}"),
    "tun.ordner_wechsel": ("in den Ordner {was} wechseln", "go to the folder {was}"),
    "tun.oeffnet": ("{was} öffnen", "open {was}"),
    "tun.vscode": ("{was} in VS Code öffnen", "open {was} in VS Code"),
    "tun.beendet": ("{was} sofort beenden", "end {was} at once"),
    "tun.pc_neustart": ("den PC neu starten", "restart the PC"),
    "tun.pc_aus": ("den PC ausschalten", "shut the PC down"),
    "tun.pc_doch_nicht": ("das geplante Ausschalten aufheben", "call off the planned shutdown"),
    "tun.skript": ("das Programm {was} starten", "start the program {was}"),
    "tun.tests": ("die Tests starten", "run the tests"),
    "tun.tests_aus": ("die Tests aus {was} starten", "run the tests in {was}"),
    "tun.code_pruefen": ("den Code prüfen", "check the code"),
    "tun.code_besser": ("den Code prüfen und ausbessern", "check and mend the code"),
    "tun.code_form": ("den Code einheitlich formatieren", "format the code"),
    "tun.claude": ("Claude Code starten", "start Claude Code"),
    "tun.ssh": ("mich bei {was} anmelden", "log in to {was}"),
    "tun.ssh_befehl": ("bei {was} einen Befehl ausführen", "run a command on {was}"),
    "tun.uebers_netz": (
        "{was} übers Netz nach {wohin} kopieren",
        "copy {was} over the network to {wohin}",
    ),
    "tun.holt_seite": ("{was} aus dem Netz abrufen", "fetch {was} from the internet"),
    "tun.holt_datei": ("{was} herunterladen", "download {was}"),
    # A click that Windows says nothing about: the card names the spot and the program and says why
    # it asks. Never "abschicken": Morph does not know that here
    "karte.unklar": (
        "Windows nennt den Knopf hier nicht, darum frage ich. Steht im Textfeld noch etwas, "
        "könnte ein Klick es abschicken.",
        "Windows doesn't name the button here, so I'm asking. If there is still something in the "
        "text field, a click could send it.",
    ),
    "karte.gesucht": ("Den Knopf «{name}» finde ich nicht.", "I can't find the button «{name}»."),
    "karte.unklar_text": (
        "Windows nennt den Knopf hier nicht, darum frage ich. Im Textfeld steht noch, was ich "
        "getippt habe:",
        "Windows doesn't name the button here, so I'm asking. The text field still holds what I "
        "typed:",
    ),
    "aktion.klick_dort": ("Klick {name}", "Click {name}"),
    "karte.frage.klick_dort": ("Soll ich {name} klicken?", "Shall I click {name}?"),
    "karte.gleich.klick_dort": ("Ich klicke gleich {name}", "About to click {name}"),
    "aktion.enter_in": ("Enter in {name}", "Enter in {name}"),
    "karte.frage.enter_in": ("Soll ich in {name} Enter drücken?", "Shall I press Enter in {name}?"),
    "karte.gleich.enter_in": (
        "Ich drücke gleich Enter in {name}",
        "About to press Enter in {name}",
    ),
    "karte.wo": ("{wo} in {programm}", "{wo} of {programm}"),
    "karte.wo_mitte": ("mitten in {programm}", "in the middle of {programm}"),
    "karte.wo_unbekannt": ("in {programm}", "in {programm}"),
    "karte.suche_windows": ("der Suche von Windows", "Windows search"),
    "karte.offen": ("offen ist «{name}»", "«{name}» is open"),
    "karte.getippt": ("Getippt habe ich:", "I typed:"),
    "karte.eingefuegt": ("(aus der Zwischenablage eingefügt)", "(pasted from the clipboard)"),
    "karte.hoert_zu": ("Ich warte, Sie sprechen gerade", "I am waiting, you are speaking"),
    "karte.countdown_hinweis": (
        "Sie müssen nichts tun. «Nein», Escape oder Sprechtaste hält an.",
        "You don't have to do anything. «No», Escape or push-to-talk stops it.",
    ),
    "karte.sprechtaste": ("die Sprechtaste", "the push-to-talk key"),
    # "Karten: Nur bei Wichtigem" (card_exemptions.py): the third button, the yes without the key,
    # the setting and what "Prüf dich" says about the headset
    "karte.hinweis_stimme": (
        "Einfach «Ja» oder «Nein» sagen. Oder zweimal kurz {taste} tippen: zustimmen. Escape: "
        "verwerfen.",
        "Just say «yes» or «no». Or tap {taste} twice: approve. Escape: discard.",
    ),
    "bedien.sagen": ("«Ja» oder «Nein» sagen genügt.", "Just say «yes» or «no»."),
    "bedien.nichtmehr": ("Nicht mehr fragen", "Stop asking"),
    "karten.wichtig": (
        "Gut. Karten kommen nur noch bei Wichtigem.",
        "Okay. From now on, cards only for important things.",
    ),
    "karten.immer": (
        "Gut, ich zeige wieder jedes Mal eine Karte.",
        "Okay, I'll show a card every time again.",
    ),
    "karten.erklaert": (
        "Gut, auf den Karten steht wieder in klaren Worten, was passiert.",
        "Okay, cards say in plain words again what will happen.",
    ),
    "karten.knapp": (
        "Gut, die Karten fragen nur noch kurz.",
        "Okay, cards only ask briefly from now on.",
    ),
    "hilfe.karten": (
        "Eine Karte zeigt, was ich gleich tue. Mit «Karten nur bei Wichtigem» kommt sie nur noch "
        "bei dem, was andere betrifft, Geld kostet oder sich nicht zurücknehmen lässt, mit "
        "«Karten immer» wieder jedes Mal.",
        "A card shows what I'm about to do. With «Cards only for important things» it only comes "
        "for what affects others, costs money or can't be undone, and with «Cards every time» it "
        "comes every time again.",
    ),
    "karten.schon": (
        "Das ist schon so: Karten kommen nur bei Wichtigem.",
        "That's already so: cards only come for important things.",
    ),
    "karten.anbieten": (
        "Soll ich Karten ab jetzt nur noch bei Wichtigem zeigen?",
        "Shall I only show cards for important things from now on?",
    ),
    "karten.ton": (
        "Da redet {programm}, darum zählt ein gesprochenes Ja nicht. Ein Klick genügt.",
        "{programm} is talking, so a spoken yes doesn't count. One click is enough.",
    ),
    "karten.musik": (
        "Da läuft {programm}, und das Ja war vielleicht aus dem Lied. Mein Name davor genügt, "
        "oder ein Klick.",
        "{programm} is playing, and that yes may have been the song. My name in front of it is "
        "enough, or a click.",
    ),
    "karten.anruf": (
        "Sie sind gerade in einem Gespräch ({programm}), und das Ja galt vielleicht jemand "
        "anderem. Mein Name davor genügt, oder ein Klick.",
        "You're in a call ({programm}), and that yes may have been for someone else. My name in "
        "front of it is enough, or a click.",
    ),
    "karten.ton_unklar": (
        "Ich weiss nicht, ob am PC gerade etwas läuft, darum zählt ein gesprochenes Ja nicht. Ein "
        "Klick genügt.",
        "I can't tell whether something is playing on the PC, so a spoken yes doesn't count. One "
        "click is enough.",
    ),
    "menue.karten": ("Karten", "Cards"),
    "menue.karten_immer": ("Immer", "Always"),
    "menue.karten_wichtig": ("Nur bei Wichtigem", "Only for important things"),
    "kon.s.n.headset": ("Mikrofon und Ausgabe", "Microphone and output"),
    "kon.s.d.headset_ja": (
        "dasselbe Headset («{mikro}», «{ausgabe}»): Ein Video oder ein Anruf stört nicht, was Sie "
        "mit seinem Namen sagen",
        "the same headset («{mikro}», «{ausgabe}»): a video or a call does not get in the way of "
        "what you say with its name",
    ),
    "kon.s.d.headset_nein": (
        "nicht dasselbe Headset (Mikrofon «{mikro}», Ausgabe «{ausgabe}», {warum}): Redet am PC "
        "etwas, zählt ein Satz nur mit der Sprechtaste wie von Ihnen",
        "not the same headset (microphone «{mikro}», output «{ausgabe}», {warum}): while "
        "something on the PC is talking, a sentence only counts as yours with push-to-talk",
    ),
    "kon.s.d.headset_unbekannt": (
        "Windows sagt es nicht (Mikrofon «{mikro}», Ausgabe «{ausgabe}», {warum}). Dann gilt es "
        "wie kein Headset: Redet am PC etwas, zählt ein Satz nur mit der Sprechtaste wie von Ihnen",
        "Windows does not say (microphone «{mikro}», output «{ausgabe}», {warum}). Then it counts "
        "as no headset: while something on the PC is talking, a sentence only counts as yours "
        "with push-to-talk",
    ),
    "kon.s.headset.anderes": ("verschiedene Geräte", "different devices"),
    "kon.s.headset.kein_kopfhoerer": (
        "dasselbe Gerät, aber kein Kopfhörer",
        "the same device, but not headphones",
    ),
    "kon.s.headset.kein_mikro": (
        "welches Gerät das Mikrofon ist, liess sich nicht zuordnen",
        "could not tell which device the microphone is",
    ),
    "kon.s.headset.keine_kennung": ("die Gerätekennung fehlt", "the device identifier is missing"),
    # What is on the card as the action (toolbox._gate); translated with translate
    "aktion.klick": ("Klick", "Click"),
    "aktion.terminal": ("Im Terminal ausführen", "Running in the terminal"),
    "aktion.tippen": ("Tippen", "Typing"),
    "aktion.taste": ("Taste", "Key"),
    "aktion.abschicken": ("Abschicken", "Sending"),
    "aktion.loeschen": ("Löschen", "Deleting"),
    "aktion.starten": ("Programm starten", "Starting a program"),
    "aktion.maus": ("Maus", "Mouse"),
    "aktion.rollen": ("Rollen", "Scrolling"),
    "aktion.ziehen": ("Ziehen", "Dragging"),
    "aktion.ablegen": ("Ablegen", "Dropping"),
    "aktion.oeffnen": ("Öffnen", "Opening"),
    "aktion.seite": ("Seite öffnen", "Opening a page"),
    "aktion.fenster": ("Fenster", "Window"),
    "aktion.anordnen": ("Anordnen", "Arranging"),
    "aktion.bild": ("Bild einfügen", "Pasting a picture"),
    "aktion.bild_inhalt": (
        "Bild {b} x {h} Pixel mit Strg+V",
        "Picture {b} x {h} pixels with Ctrl+V",
    ),
    "aktion.schirmbild_inhalt": (
        "Ausschnitt vom Bildschirm, {b} x {h} Pixel, mit Strg+V",
        "Part of the screen, {b} x {h} pixels, with Ctrl+V",
    ),
    # Reasons of the gatekeeper on the card (gatekeeper.py); translated with translate
    "grund.zusatztaste": ("Klick mit Zusatztaste {taste}", "Click with modifier key {taste}"),
    "grund.verschiebt": ("verschiebt Dateien", "moves files"),
    "grund.ueberschreibt": ("überschreibt Dateien", "overwrites files"),
    "grund.ausgenommen": ("ausgenommen von «Ja zu allem»", "excluded from «yes to everything»"),
    "grund.startet": ("startet {was}", "starts {was}"),
    "grund.chat_klick": (
        "Windows nennt den Knopf hier nicht, und mein Text in diesem Programm ist noch nicht "
        "abgeschickt",
        "Windows doesn't name the button here, and my text in this program hasn't been sent yet",
    ),
    "grund.enter_wo": (
        "Windows sagt nicht, wo Enter landet",
        "Windows doesn't say where Enter goes",
    ),
    "grund.enter_feld": (
        "Enter im Feld '{feld}' sendet vermutlich",
        "Enter in the field '{feld}' probably sends",
    ),
    "grund.enter_programm": (
        "Enter in {programm} führt aus, was dort steht",
        "Enter in {programm} runs what is there",
    ),
    "grund.enter_chat": (
        "Enter in {programm} schickt vielleicht ab, was im Textfeld steht",
        "Enter in {programm} may send what is in the text field",
    ),
    "grund.enter_leute": (
        "Enter auf einer Seite, auf der andere mitlesen: könnte senden",
        "Enter on a page where others read along: it might send",
    ),
    "grund.start_befehl": (
        "Enter in der Suche von Windows führt das aus: {was}",
        "Enter in Windows search runs this: {was}",
    ),
    "grund.start_unklar": (
        "Enter in der Suche von Windows startet, was dort zuoberst steht, und Windows sagt nicht, "
        "was das ist",
        "Enter in Windows search starts the top result, and Windows doesn't say what that is",
    ),
    "grund.start_fremd": (
        "Enter in der Suche von Windows startet «{name}», und das ist kein Programm, das ich hier "
        "kenne",
        "Enter in Windows search starts «{name}», and that is not a program I know on this PC",
    ),
    "grund.start_ding": (
        "Enter in der Suche von Windows startet «{name}»",
        "Enter in Windows search starts «{name}»",
    ),
    "grund.start_kommt": (
        "Das Startmenü geht vielleicht gerade auf, und dort startete Enter etwas",
        "The Start menu may be opening right now, and Enter would start something there",
    ),
    "grund.terminal": ("öffnet ein Terminal ({name})", "opens a terminal ({name})"),
    "grund.enter_explorer": (
        "Enter im Explorer kann ein Programm starten",
        "Enter in Explorer can start a program",
    ),
    "grund.tab_text": ("Tab im Text wechselt das Feld", "Tab in the text moves to another field"),
    "grund.feld_unbekannt": (
        "Windows sagt nicht, in welches Feld der Text geht",
        "Windows doesn't say which field the text goes to",
    ),
    "grund.tab_folge": (
        "Tab in einer Tastenfolge wechselt das Feld",
        "Tab in a key sequence moves to another field",
    ),
    "grund.kuerzel": ("Tastenkürzel {kuerzel} ({was})", "Shortcut {kuerzel} ({was})"),
    "grund.loescht": ("löscht Dateien", "deletes files"),
    "grund.schirmbild": ("fügt ein Bild vom Bildschirm ein", "pastes a picture of the screen"),
    "grund.alt_f4": (
        "Alt+F4 auf dem Desktop öffnet Herunterfahren",
        "Alt+F4 on the desktop opens Shut down",
    ),
    "grund.kuerzel_terminal": (
        "Tastenkürzel {kuerzel} im Terminal",
        "Shortcut {kuerzel} in the terminal",
    ),
    "grund.strg_enter": ("Strg+Enter sendet oft", "Ctrl+Enter often sends"),
    "grund.was_liegt": ("Windows sagt nicht, was hier liegt", "Windows doesn't say what is here"),
    "grund.knopf": ("Knopf '{name}' ({wort})", "Button '{name}' ({wort})"),
    "grund.knopf_anruf": (
        "Windows nennt den Knopf hier nicht, und oben rechts ruft man in Chats jemanden an",
        "Windows doesn't name the button here, and the top right of a chat is where you call "
        "someone",
    ),
    "grund.knopf_chat": (
        "Windows nennt den Knopf hier nicht, und vielleicht steht im Textfeld noch etwas",
        "Windows doesn't name the button here, and there may still be something in the text field",
    ),
    "grund.gezogen": ("Text ins Terminal gezogen", "text dragged into the terminal"),
    "grund.steuerzeichen": ("Steuerzeichen im Terminal", "control characters in the terminal"),
    "grund.rechtsklick": (
        "Rechtsklick im Terminal fügt die Zwischenablage ein",
        "A right click in the terminal pastes the clipboard",
    ),
    "grund.erweiterung": (
        "installiert eine Erweiterung ({name})",
        "installs an extension ({name})",
    ),
    "grund.adresse_programm": ("{host} lädt ein Programm herunter", "{host} downloads a program"),
    "grund.adresse_ausloeser": (
        "{host}: Diese Adresse löst vielleicht gleich etwas aus",
        "{host}: opening this address might trigger something right away",
    ),
    "grund.lange_adresse": (
        "lange Adresse, darin könnten Daten stecken",
        "long address, it might contain data",
    ),
    "grund.adresse_zusaetze": (
        "{host} mit Zusätzen in der Adresse, darin könnten Daten stecken",
        "{host} with extras in the address, they might contain data",
    ),
    # -- end of a task (hirn, abo, lokal) ---------------------------------------------------------
    "hirn.abgelehnt": ("Das lehnt Claude ab.", "Claude declines that."),
    "hirn.zu_lang": (
        "Die Antwort wurde zu lang, ich habe abgebrochen.",
        "The answer got too long, I stopped.",
    ),
    "hirn.runden": (
        "Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens {max} Runden haben "
        "darf. Sagen Sie mir, wie "
        "es weitergehen soll.",
        "I stopped after {runden} rounds, because a task may have at most {max} rounds. Tell me "
        "how to go on.",
    ),
    "hirn.runden_lokal": (
        "Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens so viele Runden "
        "haben darf. Sagen Sie "
        "mir, wie es weitergehen soll.",
        "I stopped after {runden} rounds, because a task may have at most that many rounds. Tell "
        "me how to go on.",
    ),
    "hirn.grenze": (
        "Ich habe {wann}, weil die Kostengrenze je {je} erreicht ist: {ist} von {max} Dollar.",
        "I {wann}, because the cost limit per {je} is reached: {ist} of {max} dollars.",
    ),
    "hirn.grenze_sonst": ("Ich habe {wann}, weil {grund}.", "I {wann}, because {grund}."),
    "hirn.wann_runden": ("nach {runden} Runden aufgehört", "stopped after {runden} rounds"),
    "hirn.wann_nie": ("gar nicht erst angefangen", "didn't even start"),
    "je.auftrag": ("Auftrag", "task"),
    "je.tag": ("Tag", "day"),
    "je.monat": ("Monat", "month"),
    "hirn.kein_schluessel": (
        "Für die API fehlt der Schlüssel. Einmal: uv run morph schluessel anthropic.",
        "The API key is missing. Once: uv run morph schluessel anthropic.",
    ),
    "hirn.video": (
        "Der Videomodus ist aus, weil die Figur sich nicht rechtzeitig für das Bild ausblendete. "
        "Bitte nochmals.",
        "Video mode is off, because the figure didn't hide in time for the screenshot. Please try "
        "again.",
    ),
    "hirn.schluessel_falsch": (
        "Der API-Schlüssel wird nicht angenommen. Neu eingeben: Morph ausschalten, dann im "
        "Menü "
        "Einrichten oder in PowerShell uv run morph einrichten api.",
        "The API key is not accepted. To enter it again: switch Morph off, then use Set up in "
        "the tray menu, "
        "or uv run morph setup api in PowerShell.",
    ),
    "lokal.aus": (
        "Ollama läuft nicht. Installieren: winget install Ollama.Ollama, dann: ollama pull "
        "{modell}",
        "Ollama is not running. Install it: winget install Ollama.Ollama, then: ollama pull "
        "{modell}",
    ),
    "lokal.modell_fehlt": (
        "Das Modell fehlt. In PowerShell: ollama pull {modell}",
        "The model is missing. In PowerShell: ollama pull {modell}",
    ),
    "lokal.fehler": ("Ollama meldet Fehler {code}: {text}", "Ollama reports error {code}: {text}"),
    "lokal.langsam": (
        "Das lokale Modell {modell} antwortet zu langsam, über {s} Sekunden. Vermutlich passt es "
        "nicht ganz in die "
        "Grafikkarte. Kleiner: ollama pull qwen2.5vl:3b, und in einstellungen.toml lokal_modell "
        "auf qwen2.5vl:3b.",
        "The local model {modell} answers too slowly, over {s} seconds. It probably does not fit "
        "into the GPU. Smaller: "
        "ollama pull qwen2.5vl:3b, and set lokal_modell to qwen2.5vl:3b in einstellungen.toml.",
    ),
    "lokal.json": (
        "Das lokale Modell hat zweimal kein gültiges JSON geliefert.",
        "The local model returned invalid JSON twice.",
    ),
    "hirn.modell_verboten": (
        "Dieser Schlüssel darf das Modell nicht benutzen.",
        "This key may not use the model.",
    ),
    "hirn.bremst": (
        "Claude bremst gerade, bitte gleich nochmals.",
        "Claude is rate limiting right now, please try again in a moment.",
    ),
    "hirn.ueberlastet": ("Claude ist gerade überlastet.", "Claude is overloaded right now."),
    "hirn.netz": (
        "Ich erreiche Claude nicht, ist das Internet da?",
        "I can't reach Claude. Is the internet connection up?",
    ),
    "hirn.kein_guthaben": (
        "Auf dem Claude-Konto ist kein Guthaben.",
        "There are no credits on the Claude account.",
    ),
    "hirn.abgelehnt_grund": (
        "Claude hat die Anfrage abgelehnt, der Grund steht im Protokoll.",
        "Claude rejected the request, the reason is in the log.",
    ),
    "hirn.programmfehler": (
        "Programmfehler: {name}. Details im Protokoll.",
        "Program error: {name}. Details in the log.",
    ),
    "abo.programmfehler": (
        "Auf dem Abo-Weg ist ein Programmfehler passiert ({name}), ich habe angehalten. Details "
        "im Protokoll.",
        "A program error happened on the subscription path ({name}). I stopped. Details in the "
        "log.",
    ),
    "abo.fehlt": (
        "Claude Code ist auf diesem PC nicht installiert.",
        "Claude Code is not installed on this PC.",
    ),
    "abo.start": (
        "Claude Code liess sich nicht starten ({name}).",
        "Claude Code could not be started ({name}).",
    ),
    "abo.aktionen": (
        "Ich habe nach {n} Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. "
        "Sagen Sie mir, wie es "
        "weitergehen soll.",
        "I stopped after {n} actions, because a task may have at most that many. Tell me how to "
        "go on.",
    ),
    "abo.zeit": (
        "Ich habe nach {dauer} aufgehört, weil ein Auftrag auf dem Abo nicht länger dauern darf. "
        "Ihre Bedenkzeit bei Karten "
        "zählt nicht mit.",
        "I stopped after {dauer}, because a task on the subscription may not take longer. Your "
        "time on cards "
        "doesn't count.",
    ),
    "abo.minuten": ("{n} Minuten", "{n} minutes"),
    "abo.sekunden": ("{n} Sekunden", "{n} seconds"),
    "abo.mcp": (
        "Claude Code hat meine Werkzeuge nicht erreicht, darum habe ich nichts getan. Bitte den "
        "Auftrag nochmals geben.",
        "Claude Code didn't reach my tools, so I did nothing. Please give the task again.",
    ),
    "abo.zweit_abgemeldet": (
        "Claude Code ist mit dem {name} nicht angemeldet.",
        "Claude Code is not logged in with the {name}.",
    ),
    "abo.abgemeldet": (
        "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen.",
        "Claude Code is not logged in. Start claude in a terminal and choose /login.",
    ),
    "abo.abbruch": (
        "Claude Code brach ab, ohne fertig zu werden: {grund}",
        "Claude Code stopped without finishing: {grund}",
    ),
    "abo.ohne_meldung": ("ohne Meldung", "no message"),
    "abo.schritte": (
        "Ich habe aufgehört, weil Claude Code zu viele Schritte gebraucht hat.",
        "I stopped, because Claude Code needed too many steps.",
    ),
    "abo.kontingent": (
        "Das Abo-Kontingent ist gerade aufgebraucht.",
        "Your quota is used up right now.",
    ),
    "abo.wieder_ab": ("Ab {wann} geht es wieder.", "It works again {wann}."),
    "abo.zu_lang": (
        "Das ist zu viel Text auf einmal. In Teilen kann es gehen.",
        "That's too much text at once. In smaller parts it may work.",
    ),
    "abo.meldet": ("Claude Code meldet: {grund}", "Claude Code reports: {grund}"),
    "abo.ohne_text": ("Fehler ohne Text", "error without text"),
    # -- opening programs (apps.py) ---------------------------------------------------------------
    "apps.nicht_gefunden": (
        "'{name}' nicht gefunden. Ähnlich: {aehnlich}. Sonst über das Startmenü.",
        "'{name}' not found. Similar: {aehnlich}. Otherwise use the Start menu.",
    ),
    "apps.nichts": ("nichts", "nothing"),
    "apps.oeffnet": ("{name} wird geöffnet", "Opening {name}"),
    # -- keys (windows.KEY_NAMES) -----------------------------------------------------------------
    "taste.rshift": ("rechte Umschalttaste", "right Shift key"),
    "taste.rctrl": ("rechte Strg-Taste", "right Ctrl key"),
    "taste.ralt": ("Alt Gr", "AltGr key"),
    "taste.insert": ("Einfg", "Insert key"),
    "taste.scrolllock": ("Rollen", "Scroll Lock key"),
    "taste.pause": ("Pause", "Pause key"),
    # -- app (taskbar, menu) ----------------------------------------------------------------------
    "app.laeuft": ("Läuft: ", "Running: "),
    "app.aus_beim_start": ("Aus, beim Start: ", "Off, on start: "),
    "app.privates_konto": ("privates Konto", "private account"),
    "app.hoert_immer": ("hört immer zu", "always listening"),
    "app.hoert_frei": ("hört frei zu", "listens freely"),
    "app.nur_taste": ("nur mit Sprechtaste", "push-to-talk only"),
    "app.hoert_auf": ("hört auf {weck}", "listens for {weck}"),
    "app.hoert_weckwort": ("hört auf das Weckwort", "listens for the wake word"),
    "app.videomodus_an": ("Videomodus an", "video mode on"),
    "app.sprache_en": ("Englisch", "English"),
    "app.sprache_de": ("Deutsch", "German"),
    "app.weg.lokal": ("lokal", "local"),
    "app.weg.abo": ("Abo", "Subscription"),
    "app.zahlwoerter_frei": ("Zahlwörter frei", "payment words allowed"),
    "menue.zahlwoerter": ("Zahlwörter", "Payment words"),
    "menue.zahlwoerter_an": (
        "Sperre an (Payment, Checkout ... gesperrt)",
        "Block on (Payment, Checkout ... blocked)",
    ),
    "menue.zahlwoerter_aus": (
        "Sperre aus (Banken und Kartenfelder bleiben gesperrt)",
        "Block off (banks and card fields stay blocked)",
    ),
    "menue.modell": ("Modell", "Model"),
    "menue.fable": ("Fable (experimentell)", "Fable (experimental)"),
    "menue.weg": ("Weg", "Path"),
    "menue.konto": ("Konto", "Account"),
    "menue.zuhoeren": ("Zuhören", "Listening"),
    "menue.video": ("Video", "Video"),
    "menue.aussehen": ("Aussehen", "Look"),
    "menue.dunkel": ("Dunkel", "Dark"),
    "menue.hell": ("Hell", "Light"),
    "menue.klassisch": ("Klassische Tafel", "Classic board"),
    "menue.bildschirm": ("Bildschirm", "Screen"),
    "menue.schirm_maus": ("Wo die Maus ist", "Where the mouse is"),
    "menue.schirm_links": ("Linker Bildschirm", "Left screen"),
    "menue.schirm_rechts": ("Rechter Bildschirm", "Right screen"),
    "menue.schirm_oben": ("Oberer Bildschirm", "Top screen"),
    "menue.schirm_unten": ("Unterer Bildschirm", "Bottom screen"),
    "menue.schirm_mitte": ("Mittlerer Bildschirm", "Middle screen"),
    "menue.schirm_haupt": ("Hauptbildschirm", "Main screen"),
    "app.schirm.links": ("arbeitet links", "works on the left screen"),
    "app.schirm.rechts": ("arbeitet rechts", "works on the right screen"),
    "app.schirm.oben": ("arbeitet oben", "works on the top screen"),
    "app.schirm.unten": ("arbeitet unten", "works on the bottom screen"),
    "app.schirm.mitte": ("arbeitet in der Mitte", "works on the middle screen"),
    "app.schirm.links_oben": ("arbeitet links oben", "works on the top left screen"),
    "app.schirm.rechts_oben": ("arbeitet rechts oben", "works on the top right screen"),
    "app.schirm.links_unten": ("arbeitet links unten", "works on the bottom left screen"),
    "app.schirm.rechts_unten": ("arbeitet rechts unten", "works on the bottom right screen"),
    "app.schirm.haupt": ("arbeitet auf dem Hauptbildschirm", "works on the main screen"),
    "app.schirm.nummer": ("arbeitet auf Bildschirm {nr}", "works on screen {nr}"),
    "menue.api": ("API (Guthaben)", "API (credits)"),
    "menue.abo": ("Abo (Claude Code)", "Subscription (Claude Code)"),
    "menue.lokal": ("Lokal (Ollama)", "Local (Ollama)"),
    "menue.privat": ("Privat", "Private"),
    "menue.zweitkonto": ("Zweitkonto", "Second account"),
    "menue.frei": ("Frei (versteht, wann er gemeint ist)", "Free (understands when you mean it)"),
    "menue.immer": ("Immer (jeder Satz ist ein Auftrag)", "Always (every sentence is a task)"),
    "menue.weckwort": ("Nur auf das Weckwort", "Only the wake word"),
    "menue.video_an": (
        "Videomodus an (Figur in OBS sichtbar)",
        "Video mode on (figure visible in OBS)",
    ),
    "menue.starten": ("Starten", "Start"),
    "menue.oeffnen": ("Fenster öffnen", "Open window"),
    "menue.einstellungen": ("Einstellungen", "Settings"),
    "menue.notstopp": ("Anhalten (Notstopp)", "Stop (emergency stop)"),
    "menue.neu_starten": ("Neu starten", "Restart"),
    "menue.ausschalten": ("Ausschalten", "Switch off"),
    "menue.eintippen": ("Eintippen …", "Type a task …"),
    "menue.protokoll": ("Protokoll zeigen", "Show log"),
    "menue.bericht": ("Bericht (letzte 3 Aufträge)", "Report (last 3 tasks)"),
    "menue.pruefdich": ("Prüf dich (rund eine Minute)", "Check yourself (about a minute)"),
    "menue.debug": ("Debug-Modus", "Debug mode"),
    "menue.holen": ("Neue Fassung holen", "Get new version"),
    "menue.autostart": ("Mit Windows starten", "Start with Windows"),
    "menue.beenden": ("Alles beenden", "Quit everything"),
    "app.eintippen_frage": (
        "Auftrag oder 'ja' / 'nein' zur Karte:",
        "Task, or 'yes' / 'no' to a card:",
    ),
    "app.laeuft_nicht": ("Er läuft nicht. Zuerst: Starten.", "It isn't running. First: Start."),
    "app.abgestuerzt": ("Morph abgestürzt", "Morph crashed"),
    "app.zustand.ruht": ("Morph: bereit", "Morph: ready"),
    "app.zustand.denkt": ("Morph: arbeitet", "Morph: working"),
    "app.zustand.karte": ("Morph: wartet auf Freigabe", "Morph: waiting for approval"),
    "app.zustand.fehler": ("Morph: Fehler", "Morph: error"),
    "app.zustand.gestoppt": ("Morph: angehalten", "Morph: stopped"),
    "app.zustand.aus": ("Morph: aus", "Morph: off"),
    "app.zustand.hoert": ("Morph: hört zu", "Morph: listening"),
    "menue.einrichten": ("Einrichten …", "Set up …"),
    # -- sentences of other modules that are in the console (through translate) -------------------
    "ohr.gpu": ("{modell} auf der Grafikkarte", "{modell} on the GPU"),
    "ohr.cpu": ("{modell} auf dem Prozessor", "{modell} on the CPU"),
    "ohr.laedt": (
        "Lade das Sprachmodell herunter (etwa {gb} GB, nur beim ersten Mal, das kann einige "
        "Minuten dauern) ...",
        "Downloading speech model (about {gb} GB, first time only, this can take several minutes) "
        "...",
    ),
    "ohr.gpu_nicht_bereit": (
        "Grafikkarte nicht bereit ({grund}), nehme den Prozessor",
        "GPU not ready ({grund}), using the CPU",
    ),
    "ohr.ohne_karte": (
        "Bereit. Ich höre aber schlechter als sonst, die Grafikkarte macht nicht mit.",
        "Ready. But I hear less well than usual, the GPU is not available.",
    ),
    "ohr.karte_voll": (
        "Der Speicher der Grafikkarte ist voll. Bis zum nächsten Start höre ich langsamer und "
        "schlechter.",
        "The GPU is out of memory. Until the next start I hear more slowly and less well.",
    ),
    "ohr.gpu_geht_nicht": (
        "Grafikkarte geht nicht ({grund}), nehme den Prozessor",
        "The GPU does not work ({grund}), using the CPU",
    ),
    "ohr.stille": (
        "Taste {dauer} s gehalten, aber das Mikrofon lieferte nur Stille (Spitze {spitze}). Ist "
        "das Headset an, und dürfen "
        "Desktop-Apps ans Mikrofon (Windows-Einstellungen, Datenschutz und Sicherheit, Mikrofon)? "
        "Prüfen: uv run morph pruefen mikrofon",
        "Key held for {dauer} s, but the microphone delivered only silence (peak {spitze}). Is "
        "the headset on, and may "
        "desktop apps use the microphone (Windows settings, Privacy & security, Microphone)? "
        "Check: uv run morph check mic",
    ),
    "mund.windows_stimme": ("Windows-Stimme (Notlösung)", "Windows voice (fallback)"),
    "mund.lade": ("Lade {datei} ...", "Downloading {datei} ..."),
    # -- hearing, choosing and downloading voices (voices.py) -------------------------------------
    "stimme.probe": (
        "Stimme {nr}. So klinge ich, wenn ich Ihnen etwas erkläre.",
        "Voice {nr}. This is how I sound when I explain something to you.",
    ),
    "stimme.zahlen": ("eins|zwei|drei|vier", "one|two|three|four"),
    "stimme.blase": ("Stimme {i} von {n}: {name}", "Voice {i} of {n}: {name}"),
    "stimme.jetzige": ("{name}, wie jetzt", "{name}, as now"),
    "stimme.frage": ("Welche Stimme soll ich nehmen?", "Which voice shall I use?"),
    "stimme.liste": (
        "{liste}. Zum Beispiel «die zweite» oder «bleib bei deiner».",
        "{liste}. For example «the second one» or «keep yours».",
    ),
    "stimme.nur_so_viele": ("Es waren nur {n}.", "There were only {n}."),
    "stimme.auch": (
        "Laden kann ich auch noch {namen}, {mb} MB, wenn Sie wollen.",
        "I can also download {namen}, {mb} MB, if you like.",
    ),
    "stimme.google": (
        "Mit einem Google-Schlüssel klänge ich deutlich besser, der Befehl dafür steht hier.",
        "With a Google key I would sound much better; the command for it is shown here.",
    ),
    "stimme.google_wie": (
        "Deutlich besser klingt Google. Einmal im Terminal: uv run morph schluessel google",
        "Google sounds much better. Once in the terminal: uv run morph key google",
    ),
    "stimme.genommen": (
        "Gut, ab jetzt klinge ich so.",
        "All right, this is how I sound from now on.",
    ),
    "stimme.bleibt": ("Gut, ich bleibe bei dieser Stimme.", "All right, I'll keep this voice."),
    "stimme.schon": ("Das ist sie schon.", "That is the one I'm using."),
    "stimme.unbekannt": (
        "Eine Stimme namens {name} habe ich nicht. «Lass mich andere Stimmen hören» spielt vor, "
        "was da ist.",
        "I don't have a voice called {name}. «Let me hear other voices» plays what is there.",
    ),
    "stimme.welche_jetzt": (
        "Ich spreche mit der Stimme {name}. Andere spielt «Lass mich andere Stimmen hören» vor.",
        "I'm using the voice {name}. «Let me hear other voices» plays you others.",
    ),
    "stimme.gerade_aus": (
        "Meine Stimme ist gerade aus. Soll ich sie einschalten?",
        "My voice is off right now. Shall I turn it on?",
    ),
    "stimme.nur_eine": (
        "In dieser Sprache habe ich hier nur eine Stimme.",
        "I only have one voice here in this language.",
    ),
    "stimme.keine_andere": (
        "Eine andere Stimme habe ich in dieser Sprache nicht.",
        "I don't have another voice in this language.",
    ),
    "stimme.und": (" und ", " and "),
    "stimme.w": (" (Frau)", " (woman)"),
    "stimme.m": (" (Mann)", " (man)"),
    "stimme.lade_frage": (
        "Ich kann {namen} laden, rund {mb} MB, gratis und danach ganz auf Ihrem PC. Soll ich?",
        "I can download {namen}, about {mb} MB, free, and then entirely on your PC. Shall I?",
    ),
    "stimme.lade_satz": ("Lade die Stimme {namen}", "Download the voice {namen}"),
    "stimme.nimm_satz": (" und nimm sie", " and use it"),
    "stimme.laedt": (
        "Ich lade {namen}, rund {mb} MB, und melde mich, wenn es so weit ist.",
        "I'm downloading {namen}, about {mb} MB, and will tell you when it's there.",
    ),
    "stimme.laedt_schon": (
        "Ich lade gerade schon eine Stimme.",
        "I'm already downloading a voice.",
    ),
    "stimme.lade_fehler": (
        "Das Laden hat nicht geklappt: {grund}. Ich bleibe bei meiner Stimme.",
        "The download did not work: {grund}. I'll keep my voice.",
    ),
    "stimme.grund.netz": ("keine Verbindung", "no connection"),
    "stimme.grund.fehlt": ("die Stimme gibt es dort nicht mehr", "the voice is no longer there"),
    "stimme.grund.platz": ("die Festplatte ist voll", "the disk is full"),
    "stimme.piper_fehlt": (
        "Für weitere Stimmen fehlt ein Paket. Einmal im Terminal: uv sync --extra piper",
        "Other voices need one more package. Once in the terminal: uv sync --extra piper",
    ),
    "stimme.langsamer": ("Gut, ich spreche langsamer.", "All right, I'll speak slower."),
    "stimme.schneller": ("Gut, ich spreche schneller.", "All right, I'll speak faster."),
    "stimme.normal": ("Gut, wieder im normalen Tempo.", "All right, back to normal speed."),
    "stimme.grenze": (
        "Weiter geht es nicht, sonst versteht man mich schlecht.",
        "That is as far as it goes, or I'd be hard to understand.",
    ),
    "hilfe.stimmen": (
        "Andere Stimmen spielt «Lass mich andere Stimmen hören» vor, danach sagen Sie einfach, "
        "welche; auch eine Frauenstimme geht. Mein Tempo ändern «Sprich langsamer» und «Sprich "
        "schneller».",
        "«Let me hear other voices» plays you others, then just say which one; a female voice "
        "works too. «Speak slower» and «Speak faster» change my speed.",
    ),
    "menue.stimmen": ("Andere Stimmen anhören", "Hear other voices"),
    # Console: start, checks, subcommands, report, log of the app (only through T, see ONLY_T)
    # The log file stays German; what users read in the console and in the log window of the app
    # follows [ohr] sprache.
    "kon.art.fertig": ("fertig", "done"),
    "kon.art.fehler": ("fehler", "error"),
    "kon.art.grenze": ("grenze", "limit"),
    "kon.art.abgelehnt": ("abgelehnt", "refused"),
    "kon.art.gestoppt": ("gestoppt", "stopped"),
    "kon.nur_schluessel": (
        "Nur {namen}. (google: Stimme, gemini: Schwarm mit Gemini)",
        "Only {namen}. (google: voice, gemini: swarm with Gemini)",
    ),
    "kon.schluessel_eingeben": (
        "{name}-Schlüssel einfügen (er wird nicht angezeigt) und Enter: ",
        "Paste the {name} key (it is not shown) and press Enter: ",
    ),
    "kon.kein_schluessel_form": (
        "Das sieht nicht nach einem Schlüssel aus. Nichts gespeichert.",
        "That does not look like a key. Nothing was saved.",
    ),
    "kon.gespeichert": (
        "Gespeichert im Windows-Tresor unter 'dirigent/{name}'. Löschen: uv run python -c "
        '"import keyring; '
        "keyring.delete_password('dirigent','{name}')\"",
        "Saved in the Windows Credential Manager as 'dirigent/{name}'. To remove it: uv run "
        'python -c "import keyring; '
        "keyring.delete_password('dirigent','{name}')\"",
    ),
    "kon.anleitung": (
        "Kein Anthropic-API-Schlüssel. Einmal: uv run morph schluessel anthropic",
        "No Anthropic API key. Once: uv run morph key anthropic",
    ),
    "kon.start_ohne_schluessel": (
        "Kein API-Schlüssel. Entweder einmal: uv run morph schluessel anthropic\nOder ohne "
        "Schlüssel mit "
        'Claude Code und Ihrem Abo: in einstellungen.toml unter [gehirn] weg = "abo" eintragen '
        "(Claude Code "
        "installiert und angemeldet).",
        "No API key. Either once: uv run morph key anthropic\nOr without a key, with Claude "
        "Code and your own "
        'Claude account: uv run morph setup claude-code (sets weg = "abo" under [gehirn]; '
        "Claude Code installed "
        "and logged in).",
    ),
    "kon.ohne_api": (
        "Ohne API-Schlüssel, Weg {weg}. Die API und der Schwarm über die API brauchen ihn: uv run "
        "morph schluessel anthropic",
        "No API key, path {weg}. The API and the swarm over the API need one: uv run morph key "
        "anthropic",
    ),
    "kon.taste_geht_nicht": (
        "Sprechtaste '{taste}' geht nicht. Neu wählen: uv run morph taste",
        "Push-to-talk key '{taste}' does not work. Choose another: uv run morph hotkey",
    ),
    "kon.konto_schluessel": (
        "  Für das {name} fehlt der API-Schlüssel: uv run morph schluessel {zweit}",
        "  The API key for the {name} is missing: uv run morph key {zweit}",
    ),
    "kon.konto_anmelden": (
        "  {name} für Claude Code einmal anmelden: "
        '$env:CLAUDE_CONFIG_DIR="$HOME\\.claude-{zweit}"; claude  (dann /login)',
        "  Log in the {name} for Claude Code once: "
        '$env:CLAUDE_CONFIG_DIR="$HOME\\.claude-{zweit}"; claude  (then /login)',
    ),
    "kon.claude_fehlt": (
        "  Claude Code fehlt. Einmal in PowerShell: irm https://claude.ai/install.ps1 |"
        " iex, dann claude starten und anmelden.",
        "  Claude Code is missing. Once in PowerShell: irm https://claude.ai/install.ps1 |"
        " iex, then start claude and log in.",
    ),
    "kon.schwarm_ohne": (
        "  (ohne Schlüssel: 'Schwarm übers Abo')",
        "  (without a key: 'Swarm via subscription')",
    ),
    "kon.schwarm_ergebnis": (
        "  [schwarm {art}, {n} Helfer, {s} s, {usd} USD]",
        "  [swarm {art}, {n} helpers, {s} s, {usd} USD]",
    ),
    "kon.gemini_paket": (
        "  Einmal: {befehl}, dann uv run morph schluessel gemini",
        "  Once: {befehl}, then uv run morph key gemini",
    ),
    "kon.gemini_schluessel": (
        "  Einmal: uv run morph schluessel gemini  (Schlüssel aus Google AI Studio)",
        "  Once: uv run morph key gemini  (key from Google AI Studio)",
    ),
    "kon.tabelle_fehlt": (
        "  [{tabelle}] in einstellungen.toml liess sich nicht ändern; die Wahl gilt bis zum "
        "Neustart.",
        "  [{tabelle}] in einstellungen.toml could not be changed; the choice holds until the "
        "next start.",
    ),
    "kon.gesperrt": (
        "  ! {datei} ist gesperrt, ein anderes Programm hält die Datei fest. Darin steht noch der "
        "alte Wert.",
        "  ! {datei} is locked, another program is holding the file. It still contains the old "
        "value.",
    ),
    "kon.fest": ("  [fest] {satz}", "  [command] {satz}"),
    "kon.fest_claude": (
        "  [fest] {text} Claude übernimmt.",
        "  [command] {text} Claude takes over.",
    ),
    "kon.ergebnis": (
        "  [{art}, {runden} Runden, {s} s, {rest}] {text}",
        "  [{art}, {runden} rounds, {s} s, {rest}] {text}",
    ),
    "kon.tokens": ("{k}k Tokens rein, {aus} raus", "{k}k tokens in, {aus} out"),
    "kon.abo_gegenwert": (
        "Abo{konto}, Gegenwert {usd} USD",
        "subscription{konto}, equivalent {usd} USD",
    ),
    "kon.lokal_gratis": ("lokal, gratis", "local, free"),
    "kon.fehler_zeile": ("  [fehler] {satz}", "  [error] {satz}"),
    "kon.markierung": ("> {text}  [mit Ihrer Markierung]", "> {text}  [with your marking]"),
    "kon.video_aus": (
        "  Videomodus aus: Die Bühne hat das Ausblenden vor einem Bildschirmfoto nicht bestätigt "
        "({grund}).",
        "  Video mode off: the overlay did not confirm hiding itself before a screenshot "
        "({grund}).",
    ),
    "kon.beende": ("  [fest] Ich beende mich.", "  [command] Quitting."),
    "kon.beende_alles": (
        "  [fest] Ich beende mich und die App.",
        "  [command] Quitting, the tray app too.",
    ),
    "kon.fehler": ("Fehler: {fehler}", "Error: {fehler}"),
    "kon.laeuft_schon": (
        "Er läuft schon, über die App oder in einem anderen Fenster. Zwei zugleich würden beide "
        "hören und klicken. Zuerst den anderen beenden.",
        "It is already running, through the app or in another window. Two at once would both "
        "listen and click. Quit the other one first.",
    ),
    "kon.kein_sprachmodell": (
        "Das Sprachmodell liess sich nicht herunterladen ({fehler}). Das braucht er einmal, beim "
        "ersten Start. Ist das Internet da? Dann neu starten.",
        "The speech model could not be downloaded ({fehler}). It is needed once, at the first "
        "start. Is the internet working? Then start again.",
    ),
    "kon.laufzeit_fehlt": (
        "Die Spracherkennung ist da, lässt sich aber nicht laden ({fehler}). Meist fehlt Windows "
        "dafür die Visual-C++-Laufzeit von Microsoft: "
        "https://aka.ms/vs/17/release/vc_redist.x64.exe installieren, dann neu starten.",
        "The speech recognition is installed but doesn't load ({fehler}). Usually Windows lacks "
        "the Microsoft Visual C++ runtime for it: install "
        "https://aka.ms/vs/17/release/vc_redist.x64.exe, then start again.",
    ),
    "blase.laufzeit_fehlt": ("Die Visual-C++-Laufzeit fehlt", "The Visual C++ runtime is missing"),
    "kon.paket_fehlt": (
        "Für die Spracherkennung fehlt ein Paket ({name}). Die Installationszeile nochmals "
        "ausführen, dann neu starten.",
        "A package for the speech recognition is missing ({name}). Run the install line again, "
        "then start again.",
    ),
    "blase.paket_fehlt": ("Es fehlt ein Paket", "A package is missing"),
    "blase.kein_sprachmodell": ("Das Sprachmodell fehlt", "The speech model is missing"),
    "kon.platte_voll": (
        "Die Festplatte ist voll, so kann er nicht starten. Bitte etwas Platz schaffen, dann neu "
        "starten.",
        "The disk is full, so it cannot start. Please free some space, then start again.",
    ),
    "kon.admin": (
        "Bitte nicht als Administrator starten.",
        "Please do not run it as administrator.",
    ),
    "kon.bereit_tippen": (
        "Bereit. Aufträge eintippen, leer beendet.",
        "Ready. Type tasks; an empty line quits.",
    ),
    "kon.immer_modus": (
        " und auf jeden Satz (Modus immer, 'Nur noch auf {weck}' schaltet zurück)",
        " and to every sentence (mode 'always'; 'Only listen for {weck}' switches back)",
    ),
    "kon.frei_modus": (
        " und auf jeden Satz, der mir gilt (Modus frei, 'Nur noch auf {weck}' schaltet zurück)",
        " and to every sentence meant for me (mode 'free'; 'Only listen for {weck}' switches back)",
    ),
    "kon.frei_zeigt": (
        " und auf '{weck}, ...'. Modus frei: Ein Punkt zeigt, wann ich mich auch ohne Namen "
        "gemeint fühle",
        " and to '{weck}, ...'. Mode 'free': a dot shows when I think you mean me without the name",
    ),
    "kon.immer_weck": (" und auf '{weck}, ...'", " and to '{weck}, ...'"),
    "kon.mikrofon": ("Mikrofon: {name}", "Microphone: {name}"),
    "kon.bereit": (
        "Bereit. Erkennung: {wie}{mit}. Stimme: {stimme}. Ich höre auf die Taste {taste}{immer}. "
        "Hier eintippen geht auch. "
        "Strg+C beendet.",
        "Ready. Recognition: {wie}{mit}. Voice: {stimme}. I listen to the {taste}{immer}. You can "
        "also type here. Ctrl+C quits.",
    ),
    "kon.mitschreiben": (", schreibt beim Sprechen mit", ", transcribes while you speak"),
    "kon.beendet": ("Beendet.", "Quit."),
    "kon.einstellungen": ("Einstellungen: {fehler}", "Settings: {fehler}"),
    "kon.konfig.zeile": ("{datei}, Zeile {zeile}", "{datei}, line {zeile}"),
    "kon.konfig.fehlt": (
        "Diese Datei fehlt. Die Installationszeile legt sie wieder an.",
        "This file is missing. The install line puts it back.",
    ),
    "kon.konfig.kodierung": (
        "Hier steht ein Zeichen, das sich nicht lesen lässt. Die Datei nochmals speichern, mit "
        "der Codierung UTF-8.",
        "There is a character here that can't be read. Save the file again, with the encoding "
        "UTF-8.",
    ),
    "kon.konfig.doppelt": (
        "Den Abschnitt [{teil}] gibt es schon in Zeile {oben}. Was darunter steht, gehört "
        "dorthin, und diese Zeile muss weg.",
        "The section [{teil}] already exists in line {oben}. Move what is below there, and remove "
        "this line.",
    ),
    "kon.konfig.zweimal": (
        "Dieser Name steht im selben Abschnitt schon weiter oben. Nur eine der beiden Zeilen darf "
        "bleiben.",
        "This name is already further up in the same section. Only one of the two lines can stay.",
    ),
    "kon.konfig.unlesbar": (
        "Diese Zeile lässt sich nicht lesen ({grund}). Text steht in Anführungszeichen, an und "
        "aus heissen true und false.",
        "This line can't be read ({grund}). Text goes in quotation marks, on and off are true and "
        "false.",
    ),
    "kon.konfig.wert_fehlt": (
        "Im Abschnitt [{teil}] fehlt {name}. Dort gehört {art} hin.",
        "{name} is missing in the section [{teil}]. It has to be {art}.",
    ),
    "kon.konfig.wert_falsch": (
        "Bei {name} im Abschnitt [{teil}] gehört {art} hin.",
        "{name} in the section [{teil}] has to be {art}.",
    ),
    "kon.konfig.art.str": ("Text in Anführungszeichen", "text in quotation marks"),
    "kon.konfig.art.bool": ("true oder false", "true or false"),
    "kon.konfig.art.int": ("eine ganze Zahl", "a whole number"),
    "kon.konfig.art.float": ("eine Zahl", "a number"),
    "kon.konfig.art.list": ("eine Liste in eckigen Klammern", "a list in square brackets"),
    "erstprobe.stimme": (
        "Hallo, ich bin {ich}. So klinge ich, wenn ich antworte.",
        "Hello, I'm {ich}. This is how I sound when I answer.",
    ),
    "kon.konfig.gilt": ("Bis das stimmt, gilt {wert}.", "Until that is right, {wert} applies."),
    "kon.konfig.vertippt": (
        "{name} gibt es im Abschnitt [{teil}] nicht. Gemeint ist wohl {gemeint}.",
        "There is no {name} in the section [{teil}]. It probably means {gemeint}.",
    ),
    "kon.konfig.abschnitt": (
        "Diese Überschrift gibt es nicht. Gemeint ist wohl [{gemeint}]. Was darunter steht, gilt "
        "trotzdem, ausser wo er damit mehr dürfte als mit der Vorgabe.",
        "There is no such heading. It probably means [{gemeint}]. What is below it still applies, "
        "except where it would allow more than the default.",
    ),
    "kon.konfig.abschnitt_fehlt": (
        "{name} gehört unter die Überschrift [{gemeint}], und die steht nicht darüber. Es gilt "
        "trotzdem, ausser wo er damit mehr dürfte als mit der Vorgabe.",
        "{name} belongs under the heading [{gemeint}], which is not above it. It still applies, "
        "except where it would allow more than the default.",
    ),
    "kon.konfig.abschnitt_fremd": (
        "Den Abschnitt [{teil}] gibt es nicht. Was darunter steht, gilt nicht.",
        "There is no section [{teil}]. What is below it doesn't apply.",
    ),
    "kon.konfig.abschnitt_weg": (
        "Hier fehlt etwas: {teile}. Bis das wieder da ist, gelten die Vorgaben, und wo es darauf "
        "ankommt, die strengeren.",
        "Something is missing here: {teile}. Until it is back, the defaults apply, and where it "
        "matters the stricter ones.",
    ),
    "kon.konfig.leer": (
        "Hier steht nichts mehr. Überall gelten die Vorgaben.",
        "There is nothing left in here. The defaults apply everywhere.",
    ),
    "kon.konfig.gesagt": (
        "In meinen Einstellungen stimmt Zeile {zeile} nicht. Ich laufe trotzdem. Was dort jetzt "
        "gilt, steht in der App.",
        "Line {zeile} in my settings is wrong. I run anyway. The app shows what applies there now.",
    ),
    "kon.konfig.gesagt_fehlt": (
        "In meinen Einstellungen fehlt etwas. Ich laufe trotzdem. Was dort jetzt gilt, steht in "
        "der App.",
        "Something is missing in my settings. I am running anyway. What applies there now is in "
        "the app.",
    ),
    "kon.konfig.gesagt_mehr": (
        "In meinen Einstellungen stimmen {n} Zeilen nicht, zuerst Zeile {zeile}. Ich laufe "
        "trotzdem. Was dort jetzt gilt, steht in der App.",
        "{n} lines in my settings are wrong, first line {zeile}. I run anyway. The app shows what "
        "applies there now.",
    ),
    "kon.konfig.und_mehr": (
        "Dazu {n} weitere, alle im Protokoll.",
        "And {n} more, all in the log.",
    ),
    "kon.konfig.kosten": (
        "{name} im Abschnitt [{teil}] muss eine Zahl über 0 sein.",
        "{name} in the section [{teil}] has to be a number above 0.",
    ),
    "kon.konfig.listen": (
        "Diese Listen fehlen oder sind leer: {namen}. Ohne sie startet er nicht.",
        "These lists are missing or empty: {namen}. It won't start without them.",
    ),
    "kon.konfig.beschaedigt": (
        "Diese Datei gehört zum Programm und lässt sich nicht lesen ({grund}). Die "
        "Installationszeile holt sie neu.",
        "This file belongs to the program and can't be read ({grund}). The install line fetches "
        "it again.",
    ),
    "kon.karte": ("  ? Karte: {aktion}", "  ? Card: {aktion}"),
    "kon.karte_countdown": (
        "  ? Karte (Countdown {s} s): {aktion}",
        "  ? Card (countdown {s} s): {aktion}",
    ),
    "kon.erkennung_fehler": ("Erkennung: {fehler}", "Recognition: {fehler}"),
    "kon.stimme_fehler": ("Stimme {weg}: {fehler}", "Voice {weg}: {fehler}"),
    "kon.keine_windows_stimme": (
        "Stimme: keine Windows-Stimme für '{sprache}' gefunden, spreche mit der Standardstimme",
        "Voice: no Windows voice for '{sprache}' found, speaking with the default voice",
    ),
    # Help of the command line (--help)
    "kon.h.beschreibung": (
        "Morph: den PC per Stimme steuern. Jeder Befehl hat einen deutschen und einen "
        "englischen Namen.",
        "Morph: control the PC by voice. Every command has an English and a German name.",
    ),
    "kon.h.befehl": ("Befehl", "command"),
    "kon.h.start": ("normal starten", "start normally"),
    "kon.h.tippen": (
        "ohne Mikrofon: Aufträge im Fenster eintippen",
        "without a microphone: type tasks in the window",
    ),
    "kon.h.debug": (
        "jeden Schritt, jede Pförtner-Entscheidung und jede Runde im Fenster zeigen",
        "show every step, every gatekeeper decision and every round in the window",
    ),
    "kon.h.pruefen": (
        "Prüfleiter Stufe für Stufe; ohne Stufe die ersten sechs",
        "check step by step; without a step the first six",
    ),
    "kon.h.stufe": ("Stufe: {stufen}", "step: {stufen}"),
    "kon.h.m_stufe": ("stufe", "step"),
    "kon.h.m_anzahl": ("anzahl", "number"),
    "kon.h.schluessel": (
        "API-Schlüssel sicher im Windows-Tresor ablegen",
        "store an API key safely in the Windows Credential Manager",
    ),
    "kon.h.bericht": (
        "was die letzten Aufträge taten und kosteten",
        "what the last tasks did and cost",
    ),
    "kon.h.anzahl": (
        "Zahl der Aufträge oder 'messung' (seit Stoppuhr an)",
        "number of tasks, or 'measure' (since stopwatch on)",
    ),
    "kon.h.taste": (
        "Sprechtaste wählen (zwei Sekunden halten)",
        "choose the push-to-talk key (hold it for two seconds)",
    ),
    "kon.h.einrichten": (
        "womit er denkt: api (Schlüssel), claude-code (eigenes Claude-Konto) oder local (Ollama)",
        "how it thinks: api (key), claude-code (your own Claude account) or local (Ollama)",
    ),
    "kon.h.verbinden": (
        "Claude-Chats dürfen Morph benutzen: zeigt, was eingetragen wird, und fragt vorher",
        "let Claude chats use Morph: shows what will be written and asks first",
    ),
    "kon.h.verbinden_aus": ("wieder ausschalten", "switch it off again"),
    "kon.h.bruecke": (
        "startet Claude selbst, nicht von Hand",
        "started by Claude itself, not by hand",
    ),
    "kon.h.bruecke_datei": (
        "Datei mit der Adresse des laufenden Morph",
        "file with the address of the running Morph",
    ),
    "kon.h.deinstallieren": (
        "Verknüpfungen, Schlüssel und Datenordner entfernen (fragt vorher)",
        "remove shortcuts, keys and the data folder (asks first)",
    ),
    "kon.h.ja": ("ohne Rückfrage", "without asking"),
    "kon.h.app": ("die App in der Taskleiste starten", "start the tray app"),
    # Checks one after the other
    "kon.p.nur_windows": (
        "Die Prüfleiter läuft nur unter Windows.",
        "The check runs only on Windows.",
    ),
    "kon.p.system": (
        "Windows {version}, Python {python}, Administrator: {admin}",
        "Windows {version}, Python {python}, administrator: {admin}",
    ),
    "kon.p.admin_ja": ("JA, bitte normal starten", "YES, please start it normally"),
    "kon.p.admin_nein": ("nein, gut", "no, good"),
    "kon.p.schirm": (
        "Bildschirm {i}: {b}x{h} bei ({l},{o}), Bild für Claude {bb}x{bh}",
        "Screen {i}: {b}x{h} at ({l},{o}), image for Claude {bb}x{bh}",
    ),
    "kon.p.fenster": ("Fenster: {n}, vorn: {titel}", "Windows: {n}, in front: {titel}"),
    "kon.p.taste": (
        "Taste {taste} gedrückt: {gedrueckt} (erwartet: False)",
        "Key {taste} pressed: {gedrueckt} (expected: False)",
    ),
    "kon.p.bild": ("Bild {b}x{h}, {kb} KB, {s} s: {pfad}", "Image {b}x{h}, {kb} KB, {s} s: {pfad}"),
    "kon.p.bild_oeffnen": (
        "Öffnen Sie es: Stimmt der Ausschnitt? Gesperrte Fenster (z.B. ein Passwort-Manager) "
        "sollten schwarz sein.",
        "Open it: is the area right? Blocked windows (for example a password manager) should be "
        "black.",
    ),
    "kon.p.buehne": (
        "Jetzt sollte die Figur unten rechts erscheinen, zur Mitte fliegen und einen Kreis "
        "zeichnen. Klicken Sie währenddessen "
        "irgendwohin: Das muss durchgehen.",
        "Now the figure should appear at the bottom right, fly to the middle and draw a circle. "
        "Click anywhere meanwhile: "
        "the click must go through.",
    ),
    "kon.p.buehne_wort": ("Hallo, das ist ein Test.", "Hello, this is a test."),
    "kon.p.buehne_hier": ("Hier", "Here"),
    "kon.p.buehne_bild": (
        "Bild während der Zeichnung: {pfad}. Darauf sollten Figur und Kreis FEHLEN (Claude sieht "
        "sie nicht).",
        "Image during the drawing: {pfad}. Figure and circle should be MISSING on it (Claude does "
        "not see them).",
    ),
    "kon.p.mikro_buch": (
        "Wer das Mikrofon benutzt, laut Windows (für «Hör frei zu»; beim Diktieren in ein anderes "
        "Programm muss es hier als offen stehen):",
        "Who uses the microphone, according to Windows (for «Listen freely»; while you dictate "
        "into another program it must show here as open):",
    ),
    "kon.p.mikro_buch_leer": (
        "Windows nennt kein Programm, das das Mikrofon benutzt.",
        "Windows names no program that uses the microphone.",
    ),
    "kon.p.mikro_buch_fehlt": (
        "Wer das Mikrofon benutzt, liess sich nicht nachsehen ({fehler}).",
        "Could not look up who uses the microphone ({fehler}).",
    ),
    "kon.p.mikro_offen": ("offen seit {von}", "open since {von}"),
    "kon.p.mikro_zuletzt": ("zuletzt {von} bis {bis}", "last {von} to {bis}"),
    "kon.p.mikro_zu": (
        "  {name}: lässt sich nicht öffnen ({fehler})",
        "  {name}: cannot be opened ({fehler})",
    ),
    "kon.p.mikro_sprechen": (
        "Jetzt fünf Sekunden lang normal sprechen, so wie später mit Morph ...",
        "Now speak normally for five seconds, as you will later with Morph ...",
    ),
    "kon.p.mikro_still": (
        "Kein Mikrofon hat Sprache gehört. Ist das richtige eingesteckt und nicht stumm? Dann "
        "nochmals.",
        "No microphone heard speech. Is the right one plugged in and not muted? Then try again.",
    ),
    "kon.p.mikro_eingetragen": (
        'Am lautesten: {name}. Eingetragen in einstellungen.toml: mikrofon = "{kurz}"',
        'Loudest: {name}. Written to einstellungen.toml: mikrofon = "{kurz}"',
    ),
    "kon.p.mikro_eintragen": (
        "Am lautesten: {name}. Bitte in einstellungen.toml unter [ohr] eintragen: mikrofon = "
        '"{kurz}"',
        'Loudest: {name}. Please add under [ohr] in einstellungen.toml: mikrofon = "{kurz}"',
    ),
    "kon.p.geladen": ("Geladen in {s} s: {wie}.", "Loaded in {s} s: {wie}."),
    "kon.p.enter_sagen": (
        "Enter drücken und sofort sagen: '{satz}' ",
        "Press Enter and say right away: '{satz}' ",
    ),
    "kon.p.aufnahme": ("Aufnahme läuft, 6 Sekunden ...", "Recording, 6 seconds ..."),
    "kon.p.aufnahme_fertig": ("Aufnahme fertig.", "Recording done."),
    "kon.p.erkannt": ("Erkannt in {s} s: {text}", "Recognized in {s} s: {text}"),
    "kon.p.erkannt_sprache": (
        "Mit der Frage, ob Deutsch oder Englisch: {s} s: {text}",
        "Asking whether it is German or English: {s} s: {text}",
    ),
    "kon.p.gross_vergleich": (
        "Zum Vergleich das grosse Modell auf dem Prozessor (beim ersten Mal rund 1.6 GB laden) ...",
        "For comparison, the large model on the CPU (about 1.6 GB to download the first time) ...",
    ),
    "kon.p.gross_erkannt": (
        "Gross erkannt in {s} s: {text}",
        "Large model recognized in {s} s: {text}",
    ),
    "kon.p.gross_zu_langsam": (
        "Länger als {s} s je Satz ist auf diesem PC zu langsam, das kleine Modell bleibt.",
        "More than {s} s per sentence is too slow on this PC, the small model stays.",
    ),
    "kon.karte_voll": (
        "Der Speicher der Grafikkarte ist voll. Ich höre ab jetzt mit '{neu}' auf dem Prozessor, "
        "langsamer, bis zum nächsten Start.",
        "The GPU is out of memory. From now on I listen with '{neu}' on the CPU, slower, until "
        "the next start.",
    ),
    "kon.modell_kleiner": (
        "Die Spracherkennung brauchte {s} s je Satz, das ist zu lang. Ich lade das kleinere "
        "Modell '{neu}' ...",
        "Speech recognition took {s} s per sentence, that is too long. Loading the smaller model "
        "'{neu}' ...",
    ),
    "kon.modell_kleiner_fertig": (
        "Die Spracherkennung läuft jetzt mit '{neu}' und bleibt so.",
        "Speech recognition now uses '{neu}' and will keep it.",
    ),
    "kon.modell_kleiner_bis_start": (
        "Die Spracherkennung läuft jetzt mit '{neu}', bis zum nächsten Start.",
        "Speech recognition now uses '{neu}', until the next start.",
    ),
    "kon.p.gross_frage": (
        "Das grosse Modell ab jetzt nehmen? (j/n) ",
        "Use the large model from now on? (y/n) ",
    ),
    "kon.p.eingetragen": (
        "Eingetragen. Gilt beim nächsten Start.",
        "Saved. Applies from the next start.",
    ),
    "kon.p.piper_keine": (
        "Piper: keine Stimme für '{sprache}' eingestellt ([mund] piper = \"{name}\"). Ohne "
        "Google-Schlüssel spricht die "
        "Windows-Stimme.",
        "Piper: no voice set for '{sprache}' ([mund] piper = \"{name}\"). Without a Google key "
        "the Windows voice speaks.",
    ),
    "kon.p.piper_fehlt": (
        "Piper ist nicht installiert (uv sync --extra piper). Ohne Google-Schlüssel spricht dann "
        "die Windows-Stimme.",
        "Piper is not installed (uv sync --extra piper). Without a Google key the Windows voice "
        "speaks.",
    ),
    "kon.p.piper_kaputt": (
        "Piper-Stimme liess sich nicht laden ({fehler}). Weiter mit der nächsten Stimme.",
        "The Piper voice could not be loaded ({fehler}). Going on with the next voice.",
    ),
    "kon.p.stimme": ("Stimme: {name}. Hören Sie zu ...", "Voice: {name}. Listen ..."),
    "kon.p.kein_schluessel_noetig": (
        'Kein API-Schlüssel; mit [gehirn] weg = "{weg}" nicht nötig. Für die API und den Schwarm '
        "über die "
        "API: uv run morph schluessel anthropic",
        'No API key; not needed with [gehirn] weg = "{weg}". For the API and the swarm over the '
        "API: "
        "uv run morph key anthropic",
    ),
    "kon.p.kein_schluessel": (
        "Kein Schlüssel. uv run morph schluessel anthropic (oder ohne Schlüssel: [gehirn] weg "
        '= "abo" mit Claude '
        "Code)",
        "No key. uv run morph key anthropic (or without a key: uv run morph setup claude-code)",
    ),
    "kon.p.schluessel_gilt": (
        "Schlüssel gilt. {n} Modelle, {modell} {da}.",
        "Key works. {n} models, {modell} {da}.",
    ),
    "kon.p.dabei": ("dabei", "available"),
    "kon.p.fehlt": ("FEHLT", "MISSING"),
    "kon.p.google": ("Google-Schlüssel für die Stimme: {wert}", "Google key for the voice: {wert}"),
    "kon.p.google_da": ("da", "present"),
    "kon.p.google_keiner": (
        "keiner, dann spricht die Windows-Stimme",
        "none, so the Windows voice speaks",
    ),
    "kon.p.uia": (
        "Fünf Sekunden: Zeiger auf einen Knopf halten (z.B. 'Senden' in Gmail, nicht klicken) ...",
        "Five seconds: hold the pointer over a button (for example 'Send' in Gmail, do not click) "
        "...",
    ),
    "kon.p.unter_zeiger": ("Unter dem Zeiger: {lage}", "Under the pointer: {lage}"),
    "kon.p.im_fokus": ("Im Fokus: {lage}", "In focus: {lage}"),
    "kon.p.probe": (
        "{s} s, stop_reason {grund}, Modell {modell}",
        "{s} s, stop_reason {grund}, model {modell}",
    ),
    "kon.p.werkzeug": (
        "  Werkzeug {name} (toolset {toolset}): {eingabe}",
        "  Tool {name} (toolset {toolset}): {eingabe}",
    ),
    "kon.p.ganze_antwort": (
        "Ganze Antwort: {pfad}. Diese Zeilen zeigen, wie die Werkzeuge wirklich heissen.",
        "Full answer: {pfad}. These lines show what the tools are really called.",
    ),
    "kon.p.rechner_karte": (
        "Zeigt er eine Karte, tippen Sie hier ja oder nein und Enter.",
        "If it shows a card, type yes or no here and press Enter.",
    ),
    "kon.p.rechner_satz": (
        "Öffne den Rechner und rechne 12 mal 12. Sag mir das Ergebnis.",
        "Open the calculator and compute 12 times 12. Tell me the result.",
    ),
    "kon.p.gesamtzeit": (
        "Gesamtzeit {s} s. Ergebnis oben; Protokoll in {pfad}",
        "Total time {s} s. Result above; log in {pfad}",
    ),
    "kon.p.unbekannt": ("Unbekannte Stufe. Stufen: {stufen}", "Unknown step. Steps: {stufen}"),
    "kon.p.nicht_bestanden": (
        "Stufe {stufe} nicht bestanden. Hier anhalten und die Ausgabe oben lesen.",
        "Step {stufe} failed. Stop here and read the output above.",
    ),
    "kon.p.durch": (
        "\nDie ersten Stufen sind durch. Weiter einzeln: {weiter}.",
        "\nThe first steps passed. Next, one at a time: {weiter}.",
    ),
    "kon.p.weiter": (
        "selbst (rund eine Minute, prüft alles ohne Sie), stimme, uia, probe (etwa 3 Rappen), "
        "rechner (etwa 10 bis 30 Rappen)",
        "self (about a minute, checks everything without you), voice, uia, probe (about 3 cents), "
        "calculator (about 10 to 30 cents)",
    ),
    # Choosing the talk key
    "kon.t.nur_windows": ("Geht nur unter Windows.", "Works only on Windows."),
    "kon.t.halten": (
        "Halten Sie jetzt zwei Sekunden die Taste, die Sprechtaste sein soll. Vorschlag: die "
        "rechte Umschalttaste.",
        "Now hold the key you want as push-to-talk for two seconds. Suggestion: the right Shift "
        "key.",
    ),
    "kon.t.moeglich": ("Möglich: {namen}", "Possible: {namen}"),
    "kon.t.klemmt": ("Klemmt gerade: {namen}", "Stuck right now: {namen}"),
    "kon.t.ist_jetzt": (
        "Sprechtaste ist jetzt: {name}. Neu starten mit: uv run morph start",
        "Push-to-talk is now: {name}. Restart with: uv run morph start",
    ),
    "kon.t.keine": (
        "Keine passende Taste erkannt. Nochmals: uv run morph taste",
        "No suitable key detected. Again: uv run morph hotkey",
    ),
    # Report
    "kon.b.kein_protokoll": ("Noch kein Protokoll.", "No log yet."),
    "kon.b.gebrauch": ("bericht [Zahl] oder bericht messung", "report [number] or report measure"),
    "kon.b.kostenbuch_leer": ("Kostenbuch leer.", "Cost book empty."),
    "kon.b.kosten": (
        "Kosten heute {heute} USD, diesen Monat {monat} USD (Schätzung des Programms, massgebend "
        "ist die Console).",
        "Cost today {heute} USD, this month {monat} USD (the program's estimate; the Anthropic "
        "Console is what counts).",
    ),
    "kon.b.r.modell_s": ("Warten auf Claude", "Waiting for Claude"),
    "kon.b.r.aktionen_s": ("Aktionen", "Actions"),
    "kon.b.r.bild_s": ("Bildschirmfotos", "Screenshots"),
    "kon.b.r.ruhe_s": ("Warten auf Ruhe", "Waiting for a still screen"),
    "kon.b.r.warten_s": ("Warten auf Fenster und Seiten", "Waiting for windows and pages"),
    "kon.b.r.karte_s": ("Ihre Karte", "Your card"),
    "kon.b.r.rest_s": ("Rest", "Rest"),
    "kon.b.erste_antwort": (" (bis zur ersten Antwort {s} s)", " (until the first answer {s} s)"),
    "kon.b.tippen": (" (davon Tippen {s} s", " (of which typing {s} s"),
    "kon.b.fokus": (", Feld prüfen {s} s", ", checking the field {s} s"),
    "kon.b.zeit": (
        "Zeit {s} s: {teile}. Am meisten: {meist}.",
        "Time {s} s: {teile}. Most: {meist}.",
    ),
    "kon.b.abo_start": (
        " Auf dem Abo darin {s} s Start von Claude Code.",
        " On the subscription, {s} s of that was starting Claude Code.",
    ),
    "kon.b.vorgewaermt": (" Claude Code war vorgewärmt.", " Claude Code was pre-warmed."),
    "kon.b.mit_bild": (
        " Das erste Bildschirmfoto ging mit dem Auftrag.",
        " The first screenshot went with the task.",
    ),
    "kon.b.voraus": (
        " Claude hatte schon gelesen, bevor Sie ausgeredet hatten.",
        " Claude had read ahead before you finished speaking.",
    ),
    "kon.b.erstes_werkzeug": (" Erstes Werkzeug: {name}.", " First tool: {name}."),
    "kon.b.vorn": (
        "Vom Satzende bis zur ersten Aktion {s} s",
        "From the end of the sentence to the first action {s} s",
    ),
    "kon.b.vorn_antwort": (
        " (bis zur ersten Antwort von Claude {s} s)",
        " (to Claude's first answer {s} s)",
    ),
    "kon.m.keine": (
        'Keine Messung: Im Protokoll fehlt "Stoppuhr an". Zuerst sagen: Stoppuhr an.',
        'No measurement: the log has no "stopwatch on". First say: stopwatch on.',
    ),
    "kon.m.kopf_zeit": (
        "Messung seit Stoppuhr an ({zeit})",
        "Measurement since stopwatch on ({zeit})",
    ),
    "kon.m.kopf": ("Messung seit Stoppuhr an", "Measurement since stopwatch on"),
    "kon.m.noch_keiner": ("{kopf}: noch kein Auftrag.", "{kopf}: no task yet."),
    "kon.m.anzahl": ("{kopf}: {n} Aufträge, {fertig} fertig.", "{kopf}: {n} tasks, {fertig} done."),
    "kon.m.median": (
        "Vom Satzende bis zur ersten Aktion: Median {median} s ({n} Werte, kürzester {min} s, "
        "längster {max} s).",
        "From the end of the sentence to the first action: median {median} s ({n} values, fastest "
        "{min} s, slowest {max} s).",
    ),
    "kon.m.voraus": (
        "Vorausdenken: {genutzt} von {n} Versuchen genutzt. Bis zur ersten Aktion im Median mit "
        "Vorsprung {mit} s, ohne {ohne} s.",
        "Reading ahead: {genutzt} of {n} attempts used. Median to the first action with a head "
        "start {mit} s, without {ohne} s.",
    ),
    "kon.m.kein_wert": (
        "Vom Satzende bis zur ersten Aktion: kein Wert (getippte Aufträge haben kein Satzende).",
        "From the end of the sentence to the first action: no value (typed tasks have no end of "
        "sentence).",
    ),
    "kon.m.api": (
        "Kosten je Auftrag über die API (gebucht): im Schnitt {schnitt} USD, Median {median} USD, "
        "zusammen {summe} USD ({n} Aufträge).",
        "Cost per task over the API (charged): average {schnitt} USD, median {median} USD, total "
        "{summe} USD ({n} tasks).",
    ),
    "kon.m.abo": (
        "Abo: kein Geld, Gegenwert laut Claude Code (was es über die API gekostet hätte): im "
        "Schnitt {schnitt} USD, Median "
        "{median} USD ({n} Aufträge).",
        "Subscription: no money, equivalent according to Claude Code (what it would have cost "
        "over the API): average {schnitt} USD, "
        "median {median} USD ({n} tasks).",
    ),
    "kon.m.lokal": ("Lokal: {n} Aufträge, gratis.", "Local: {n} tasks, free."),
    "kon.m.zeile": (
        "  {nr}. {art}, bis zur ersten Aktion {bis}, gesamt {s} s, {weg}, {geld}",
        "  {nr}. {art}, to the first action {bis}, total {s} s, {weg}, {geld}",
    ),
    "kon.m.gegenwert": ("Gegenwert {usd} USD", "equivalent {usd} USD"),
    "kon.m.gratis": ("gratis", "free"),
    "kon.m.ohne_angabe": ("ohne Angabe", "not reported"),
    "kon.m.ohne_satzende": ("ohne Satzende", "no end of sentence"),
    # The window of the app (app_window.py) and why something does not work in it. Neutral, without
    # "du" or "Sie": "kon." has no second version
    "kon.app.titel": ("Morph: Protokoll", "Morph: log"),
    "kon.app.nein.wert": ("Das geht hier nicht.", "That does not work here."),
    "kon.app.nein.zahl": ("Von {von} bis {bis} geht es.", "Anything from {von} to {bis} works."),
    "kon.app.nein.text": (
        "Das ist zu lang, oder es hat Zeichen, die hier nicht gehen.",
        "That is too long, or it has characters that do not work here.",
    ),
    "kon.app.nein.datei": (
        "Die Datei mit den Einstellungen liess sich nicht schreiben. Vielleicht hält ein anderes "
        "Programm sie gerade fest.",
        "The settings file could not be written. Maybe another program is holding it.",
    ),
    "kon.app.nein.taste": ("Das ist schon die Stopp-Taste.", "That is already the stop key."),
    "kon.app.nein.nochmals": (
        "Nochmals eingeben heisst: trotzdem.",
        "Enter it again to use it anyway.",
    ),
    "kon.app.nein.aus": (
        "Dafür muss er laufen. Zuerst einschalten.",
        "It has to be running for that. Turn it on first.",
    ),
    "kon.app.nein.weg": (
        "Er war gerade weg, darum hat das nicht mehr geklappt.",
        "It was just gone, so this did not work anymore.",
    ),
    "kon.app.nein.unbekannt": (
        "Diese Einstellung gibt es hier nicht.",
        "There is no such setting here.",
    ),
    "kon.app.nein.autostart": ("Windows liess das nicht zu.", "Windows did not allow that."),
    "kon.app.nein.grafikkarte": (
        "Dafür braucht es eine Grafikkarte von NVIDIA.",
        "That needs an NVIDIA GPU.",
    ),
    "kon.app.verworfen": (
        "Das Fenster schickte etwas, das es nicht darf: {was}. Es geschah nichts.",
        "The window sent something it may not send: {was}. Nothing happened.",
    ),
    "kon.app.seite_fehlt": (
        "Fehler: Mein Fenster geht nicht auf ({fehler}). Alles Nötige steht im Menü des Symbols "
        "in der Taskleiste.",
        "Error: My window does not open ({fehler}). Everything you need is in the menu of the "
        "icon in the taskbar.",
    ),
    "kon.app.seite_stumm": ("sie antwortet nicht", "it does not respond"),
    "kon.app.seite_stuerzt": (
        "sie stürzt immer wieder ab, Code {code}",
        "it keeps crashing, code {code}",
    ),
    "kon.app.nein.arbeitet": (
        "Zuerst fertig arbeiten lassen oder anhalten.",
        "Let it finish first, or stop it.",
    ),
    "kon.app.hoerprobe": (
        "So klinge ich, wenn ich etwas erkläre.",
        "This is how I sound when I explain something.",
    ),
    "kon.app.geladen": ("Geladen: {name}", "Downloaded: {name}"),
    "kon.app.pruef_dich": ("Prüf dich", "Check yourself"),
    "kon.app.seite_fehlt_kurz": (
        "Mein Fenster geht nicht auf. Alles Nötige steht hier im Menü.",
        "My window does not open. Everything you need is in this menu.",
    ),
    "kon.app.riss_mit": (
        "Beim letzten Mal bin ich ausgegangen, als mein Fenster aufging. Darum öffne ich es nicht "
        "mehr von selbst. Alles Nötige steht hier im Menü, und ein Klick auf das Symbol versucht "
        "es nochmals.",
        "Last time I went down while my window was opening. So I no longer open it on my own. "
        "Everything you need is in this menu, and a click on the icon tries it again.",
    ),
    "kon.app.riss_mit_kurz": (
        "beim letzten Mal ging die App dabei aus",
        "last time the app went down with it",
    ),
    "kon.app.andere_fassung": (
        "Die App in der Taskleiste passt nicht zur Fassung im Ordner. Bitte einmal «Alles "
        "beenden» und neu öffnen.",
        "The app in the taskbar does not match the version in the folder. Please quit it once and "
        "open it again.",
    ),
    "kon.app.protokoll_kurz": (
        "Das Protokoll, das Neuste zuunterst. Mit «Details» sieht man es und kann es kopieren.",
        "The log, newest at the bottom. «Details» shows it, and you can copy it there.",
    ),
    "kon.app.kopiert": ("Kopiert", "Copied"),
    "kon.app.schirm": ("Bildschirm {nr}", "Screen {nr}"),
    "kon.app.bericht": ("Der Bericht kommt gleich hier.", "The report appears here in a moment."),
    "kon.app.stand_lesen": ("Stand wird gelesen …", "Reading the state …"),
    "kon.app.start_fehler": ("Start scheiterte: {fehler}", "Start failed: {fehler}"),
    "kon.app.beendet": ("--- Morph beendet (Code {code})", "--- Morph ended (code {code})"),
    "kon.app.auf_befehl": (" auf Ihren Befehl", " on your command"),
    "kon.app.einrichtung": (" (Einrichtung fehlt)", " (setup needed)"),
    "kon.app.senden_fehler": ("Senden scheiterte: {fehler}", "Sending failed: {fehler}"),
    "kon.app.fehler_code": ("Fehler: Code {code}.", "Error: code {code}."),
    "kon.app.autostart_fehler": ("Autostart scheiterte: {fehler}", "Autostart failed: {fehler}"),
    "kon.app.angelegt": ("Angelegt: {pfad}", "Created: {pfad}"),
    "kon.app.symbol": (
        "Jetzt Morph über das Symbol auf dem Desktop oder im Startmenü starten.",
        "Now start Morph with the icon on the desktop or in the Start menu.",
    ),
    "app.alt": (
        "Die App in der Taskleiste ist noch die alte Fassung. Bitte einmal «Alles beenden» und neu "
        "öffnen.",
        "The app in the taskbar is still the old version. Please quit it once and open it again.",
    ),
    "kon.app.grund": (" (Grund steht in der Zeile darüber)", " (see the line above)"),
    "kon.mikrofon_gesperrt": (
        "Kein Mikrofon: Windows gibt keines frei ({fehler}). Einstellungen, Datenschutz und "
        "Sicherheit, Mikrofon: "
        '"Mikrofonzugriff" und "Desktop-Apps den Zugriff auf Ihr Mikrofon erlauben" einschalten, '
        "das Mikrofon "
        "anstecken, dann neu starten. Ohne Mikrofon: uv run morph start --tippen",
        "No microphone: Windows does not provide one ({fehler}). Settings, Privacy & security, "
        "Microphone: turn on "
        '"Microphone access" and "Let desktop apps access your microphone", plug the microphone '
        "in, then start again. "
        "Without a microphone: uv run morph start --type",
    ),
    "blase.kein_mikrofon": (
        "Kein Mikrofon. Windows-Einstellungen, Datenschutz, Mikrofon.",
        "No microphone. Windows settings, Privacy & security, Microphone.",
    ),
    "kon.app.nicht_eingerichtet": (
        "Noch nicht eingerichtet. Im Menü: Einrichten …",
        "Not set up yet. In the tray menu: Set up …",
    ),
    # First start and "einrichten" (installation.py): with what Morph thinks
    "kon.ein.titel": ("Morph einrichten", "Set up Morph"),
    "kon.ein.grund_api": (
        "Kein Anthropic-API-Schlüssel gefunden. Zum Denken geht auch ein Claude-Abo oder ein "
        "Modell auf diesem PC.",
        "No Anthropic API key found. A Claude subscription or a model on this PC works, too.",
    ),
    "kon.ein.grund_zweit": (
        "Für das {name} fehlt der API-Schlüssel {zweit}. Ihr privater Schlüssel wird nie still "
        "dafür benutzt. Hier "
        "den Schlüssel dieses Kontos eingeben, oder in einstellungen.toml unter [gehirn] konto = "
        '"privat" eintragen.',
        "The API key {zweit} for the {name} is missing. Your private key is never used for it "
        "silently. Enter the key "
        'of that account here, or set konto = "privat" under [gehirn] in einstellungen.toml.',
    ),
    "kon.ein.schluessel_falsch": (
        "Anthropic nimmt diesen Schlüssel nicht an (falsch oder gelöscht). Nichts gespeichert, "
        "bitte nochmals "
        "einfügen (einmal Strg+V, er wird nicht angezeigt).",
        "Anthropic does not accept this key (wrong or deleted). Nothing was saved, please paste "
        "it again (Ctrl+V "
        "once, it is not shown).",
    ),
    "kon.ein.api_ungeprueft": (
        " Ausprobieren ging gerade nicht (kein Internet?).",
        " It could not be tried right now (no internet?).",
    ),
    "kon.ein.api_neu": (
        "Es liegt schon ein Schlüssel ({name}) im Tresor. Enter behält ihn, oder einen neuen "
        "einfügen (er wird nicht "
        "angezeigt): ",
        "There is already a key ({name}) in the Credential Manager. Press Enter to keep it, or "
        "paste a new one (it is not "
        "shown): ",
    ),
    "kon.ein.claude_stumm": (
        "Claude Code ist da, startet aber nicht (claude --version gab einen Fehler). In "
        "PowerShell einmal claude "
        "starten und nachsehen, oder neu installieren: irm https://claude.ai/install.ps1 | iex",
        "Claude Code is there but does not start (claude --version failed). Run claude once in "
        "PowerShell to see why, "
        "or install it again: irm https://claude.ai/install.ps1 | iex",
    ),
    "kon.ein.ollama_aus": (
        "Ollama antwortet nicht. Installieren: winget install Ollama.Ollama, starten, dann in "
        "PowerShell: ollama pull "
        "{modell}. Danach nochmals 3 wählen (oder: uv run morph einrichten local).",
        "Ollama does not answer. Install it: winget install Ollama.Ollama, start it, then in "
        "PowerShell: ollama pull "
        "{modell}. Then choose 3 again (or: uv run morph setup local).",
    ),
    "kon.ein.ollama_modell": (
        "Ollama läuft, aber das Modell {modell} fehlt. In PowerShell: ollama pull {modell}. "
        "Danach nochmals 3 wählen "
        "(oder: uv run morph einrichten local).",
        "Ollama is running, but the model {modell} is missing. In PowerShell: ollama pull "
        "{modell}. Then choose 3 again "
        "(or: uv run morph setup local).",
    ),
    "kon.ein.grund_abo": (
        "Claude Code nicht gefunden. Dieses Programm braucht es für den Weg mit dem Claude-Abo.",
        "Claude Code was not found. The path with the Claude subscription needs this program.",
    ),
    "kon.ein.frage": ("Womit soll Morph denken?", "How should Morph think?"),
    "kon.ein.bilder": (
        "Bei 1 und 2 gehen Ihre Sätze als Text und Bilder Ihres Bildschirms an Anthropic, nie der "
        "Ton. Bei 3 bleibt beides auf diesem PC.",
        "With 1 and 2, what you say goes to Anthropic as text, together with pictures of your "
        "screen, never the sound. With 3, both stay on this PC.",
    ),
    "kon.ein.1": (
        "[1] Mit Guthaben, das Sie vorher laden: ein API-Schlüssel von Anthropic, bezahlt wird "
        "nur, was gebraucht wird (Schlüssel von console.anthropic.com)",
        "[1] With credits you load first: an API key from Anthropic, you pay only for what is "
        "used (key from console.anthropic.com)",
    ),
    "kon.ein.2": (
        "[2] Mit dem eigenen bezahlten Claude-Abo, über das Programm Claude Code (einmal "
        "installieren und anmelden)",
        "[2] With your own paid Claude subscription, through the program Claude Code (install it "
        "and log in once)",
    ),
    "kon.ein.2_da": (", ist auf diesem PC schon da", ", already on this PC"),
    "kon.ein.3": (
        "[3] Ganz auf diesem PC, mit Ollama: gratis und ohne Konto, aber viel schwächer und "
        "langsamer",
        "[3] Entirely on this PC, with Ollama: free and without an account, but much weaker and "
        "slower",
    ),
    "kon.ein.q": ("[q] Beenden", "[q] Quit"),
    "kon.ein.eingabe": ("Wahl (1, 2, 3 oder q): ", "Choice (1, 2, 3 or q): "),
    "kon.ein.nochmals": ("Bitte 1, 2, 3 oder q.", "Please type 1, 2, 3 or q."),
    "kon.ein.tresor_fehler": (
        "Der Windows-Tresor nahm den Schlüssel nicht an ({fehler}). Nichts gespeichert.",
        "The Windows Credential Manager did not take the key ({fehler}). Nothing was saved.",
    ),
    "kon.ein.api_fertig": (
        "Schlüssel gespeichert (Windows-Tresor, 'dirigent/{name}'). Weg: API.",
        "Key saved (Windows Credential Manager, 'dirigent/{name}'). Path: API.",
    ),
    "kon.ein.api_da": (
        "Der Schlüssel liegt schon im Windows-Tresor. Weg: API.",
        "The key is already in the Windows Credential Manager. Path: API.",
    ),
    "kon.ein.api_ohne_konsole": (
        "Kein Schlüssel im Windows-Tresor. In einem PowerShell-Fenster: uv run morph "
        "schluessel anthropic",
        "No key in the Windows Credential Manager. In a PowerShell window: uv run morph key "
        "anthropic",
    ),
    "kon.ein.claude_fehlt": (
        "Claude Code ist nicht installiert (das Programm claude wurde nicht gefunden). Einmal in "
        "PowerShell: "
        "irm https://claude.ai/install.ps1 | iex\nDann ein neues PowerShell-Fenster öffnen, "
        "claude eintippen, sich anmelden und "
        "mit /exit wieder hinaus. Danach Morph neu starten und 2 wählen (oder: uv run "
        "morph einrichten claude-code).",
        "Claude Code is not installed (the program claude was not found). Once in PowerShell: "
        "irm https://claude.ai/install.ps1 | iex\nThen open a new PowerShell window, type claude, "
        "log in, and leave it with /exit. "
        "After that start Morph again and choose 2 (or: uv run morph setup claude-code).",
    ),
    "kon.ein.abo_fertig": (
        "Claude Code gefunden. Weg: Claude Code mit Ihrer eigenen Anmeldung ([gehirn] weg = "
        '"abo"). Falls noch nicht '
        "geschehen: einmal claude starten und anmelden. Ob diese Nutzung Ihres Abos erlaubt ist, "
        "regeln die Bedingungen von "
        "Anthropic für Claude Code.",
        'Claude Code found. Path: Claude Code with your own login ([gehirn] weg = "abo"). If you '
        "have not yet: start "
        "claude once and log in. Whether using your subscription this way is allowed is decided "
        "by Anthropic's terms for "
        "Claude Code.",
    ),
    "kon.ein.lokal_fertig": (
        'Ollama läuft mit {modell}. Weg: lokal ([gehirn] weg = "lokal"). Viel schwächer und '
        "langsamer als Claude.",
        'Ollama is running with {modell}. Path: local ([gehirn] weg = "lokal"). Much weaker and '
        "slower than Claude.",
    ),
    "kon.ein.ohne_konsole": (
        "Einrichtung fehlt: {grund} Wählen Sie in der App (Menü: Einrichten …) oder in PowerShell "
        "im Programmordner: "
        "uv run morph einrichten api (oder claude-code, local).",
        "Setup needed: {grund} Choose in the tray app (menu: Set up …) or in PowerShell in the "
        "program folder: "
        "uv run morph setup api (or claude-code, local).",
    ),
    "kon.ein.abgebrochen": (
        "Nichts eingerichtet. Später: uv run morph einrichten api (oder claude-code, local).",
        "Nothing was set up. Later: uv run morph setup api (or claude-code, local).",
    ),
    # "verbinden": enter the bridge with Claude
    "kon.v.was": (
        "Danach können Claude-Chats auf diesem PC durch Morph sprechen, Ihre Sätze mit der "
        "Sprechtaste hören, Merkzettel schreiben und um Bildschirmfotos und Aufträge bitten. "
        "Morph zeigt beim ersten Mal je Chat eine Karte und für jedes Bild und jeden Auftrag "
        "eine. Experimentell.",
        "After this, Claude chats on this PC can speak through Morph, hear what you say with "
        "push-to-talk, write notes and ask for screenshots and tasks. "
        "Morph shows a card the first time for each chat, and one for every screenshot and every "
        "task. Experimental.",
    ),
    "kon.v.ohne_konsole": (
        "Das braucht eine Konsole, in der ich fragen kann: uv run morph verbinden",
        "This needs a console where I can ask: uv run morph connect",
    ),
    "kon.v.startet_nicht": (
        "Die Brücke startet nicht, darum trage ich nichts ein. Probieren Sie es selbst: {befehl}",
        "The bridge does not start, so I'm not writing anything. Try it yourself: {befehl}",
    ),
    "kon.v.kein_code": (
        "Claude Code finde ich auf diesem PC nicht, dort trage ich nichts ein.",
        "I can't find Claude Code on this PC, so nothing is added there.",
    ),
    "kon.v.code_zeigen": (
        "1. Claude Code (Terminal, VS Code, Code-Tab der Desktop-App). Dieser Befehl schreibt den "
        "Eintrag «morph» in Ihre Claude-Einstellungen, für alle Ihre Projekte:",
        "1. Claude Code (terminal, VS Code, Code tab of the desktop app). This command writes the "
        "entry «morph» to your Claude settings, for all your projects:",
    ),
    "kon.v.code_frage": ("Ausführen? (ja/nein) ", "Run it? (yes/no) "),
    "kon.v.code_fertig": (
        "Eingetragen. Chats, die schon laufen, sehen Morph erst nach einem Neustart.",
        "Added. Chats that are already running see Morph only after a restart.",
    ),
    "kon.v.code_schon": (
        "Morph ist bei Claude Code schon eingetragen.",
        "Morph is already added to Claude Code.",
    ),
    "kon.v.code_anders": (
        "Bei Claude Code gibt es schon einen anderen Eintrag «morph», den lasse ich stehen. Wenn "
        "er weg kann: {befehl}, dann nochmals.",
        "Claude Code already has a different entry «morph», I'm leaving it. If it can go: "
        "{befehl}, then run this again.",
    ),
    "kon.v.code_fehler": (
        "Claude Code hat den Eintrag nicht angenommen: {fehler}",
        "Claude Code did not accept the entry: {fehler}",
    ),
    "kon.v.desktop_zeigen": (
        "2. Claude-Desktop-App (normaler Chat). In {pfad} kommt das hier dazu, alles andere "
        "bleibt, und daneben entsteht eine Sicherungskopie:",
        "2. Claude desktop app (ordinary chat). This is added to {pfad}, everything else stays, "
        "and a backup copy is saved next to it:",
    ),
    "kon.v.desktop_frage": ("Eintragen? (ja/nein) ", "Add it? (yes/no) "),
    "kon.v.desktop_fertig": (
        "Eingetragen. Sicherungskopie: {kopie}. Beenden Sie die Desktop-App ganz (Symbol in der "
        "Taskleiste) und starten Sie sie neu.",
        "Added. Backup copy: {kopie}. Quit the desktop app completely (taskbar icon) and start it "
        "again.",
    ),
    "kon.v.desktop_schon": ("In {pfad} steht Morph schon.", "Morph is already in {pfad}."),
    "kon.v.desktop_nicht": (
        "{pfad} lasse ich, wie sie ist ({fehler}).",
        "I'm leaving {pfad} as it is ({fehler}).",
    ),
    "kon.v.nichts": (
        "Nichts eingetragen, nichts eingeschaltet.",
        "Nothing was added, nothing was switched on.",
    ),
    "kon.v.fertig": (
        "Eingeschaltet ([verbinden] an = true). Jetzt Morph neu starten, dann im Chat schreiben: "
        "Verbinde dich mit Morph. Ausschalten: uv run morph verbinden aus",
        "Switched on ([verbinden] an = true). Now restart Morph, then write in the chat: Connect "
        "to Morph. Switch off: uv run morph connect off",
    ),
    "kon.v.aus": (
        "Ausgeschaltet, gilt ab dem nächsten Start von Morph. Den Eintrag bei Claude Code "
        "entfernt: {befehl}. In der Desktop-App: Einstellungen, Entwickler, Konfiguration "
        "bearbeiten, «morph» löschen.",
        "Switched off, from the next start of Morph. To remove the entry from Claude Code: "
        "{befehl}. In the desktop app: Settings, Developer, Edit Config, delete «morph».",
    ),
    "kon.v.entfernen": (
        "Claude kennt Morph noch. Den Eintrag entfernt: claude mcp remove --scope user morph "
        "(Desktop-App: «morph» in claude_desktop_config.json löschen).",
        "Claude still knows Morph. To remove the entry: claude mcp remove --scope user morph "
        "(desktop app: delete «morph» in claude_desktop_config.json).",
    ),
    # "deinstallieren": shortcuts, key store, data folder
    "kon.u.plan": (
        "Das entfernt: die Verknüpfungen 'Morph' (Desktop, Startmenü, Autostart), die "
        "Schlüssel von Morph im "
        "Windows-Tresor ({namen}) und den Datenordner {daten} (Protokoll, Kostenbuch, "
        "Einstellungen der App). Der Programmordner "
        "{ordner} bleibt; den Befehl dafür zeigt es am Ende.",
        "This removes: the 'Morph' shortcuts (desktop, Start menu, autostart), the keys of "
        "Morph in the Windows Credential "
        "Manager ({namen}) and the data folder {daten} (log, cost book, tray app settings). The "
        "program folder {ordner} stays; "
        "the command for it is shown at the end.",
    ),
    "kon.u.app_zu": (
        "Zuerst die App ganz beenden (Symbol in der Taskleiste, «Alles beenden»), sonst "
        "bleiben Dateien im Datenordner offen.",
        "First quit the tray app completely (taskbar icon, «Quit everything»), otherwise files "
        "in the data folder stay open.",
    ),
    "kon.u.frage": ("Jetzt entfernen? (ja/nein) ", "Remove now? (yes/no) "),
    "kon.u.nichts": (
        "Nichts entfernt. Ohne Rückfrage: uv run morph deinstallieren --ja",
        "Nothing was removed. Without asking: uv run morph uninstall --yes",
    ),
    "kon.u.verknuepfung": ("Verknüpfung {ordner}: {ergebnis}", "Shortcut {ordner}: {ergebnis}"),
    "kon.u.entfernt": ("entfernt", "removed"),
    "kon.u.war_nicht_da": ("war nicht da", "was not there"),
    "kon.u.schluessel": ("Windows-Tresor: entfernt {namen}", "Credential Manager: removed {namen}"),
    "kon.u.keine_schluessel": (
        "Windows-Tresor: keine Schlüssel von Morph gefunden",
        "Credential Manager: no keys of Morph found",
    ),
    "kon.u.daten": ("Datenordner entfernt: {pfad}", "Data folder removed: {pfad}"),
    "kon.u.daten_fehler": (
        "Datenordner nicht ganz entfernt ({fehler}): {pfad}",
        "Data folder not completely removed ({fehler}): {pfad}",
    ),
    "kon.u.zum_schluss": (
        "Zum Schluss den Programmordner selbst entfernen (dieser Prozess kann seinen eigenen "
        "Ordner nicht löschen), in "
        "einem neuen PowerShell-Fenster:",
        "Finally remove the program folder yourself (this process cannot delete its own folder), "
        "in a new PowerShell window:",
    ),
    "kon.u.geteilt": (
        "Nur wenn kein anderes Programm sie braucht (Chromium von Playwright, das Whisper-Modell):",
        "Only if no other program needs them (Chromium from Playwright, the Whisper model):",
    ),
    # -- Morph's name, the name of the user, "du" or "Sie" (naming.py) ----------------------------
    "name.gewaehlt": (
        "Gut, ich heisse jetzt {name}. Auf {alt} höre ich noch, bis ich {name} einmal verstanden "
        "habe.",
        "All right, I'm {name} now. I still listen for {alt} until I have understood {name} once.",
    ),
    "name.wieder": ("Gut, ich heisse jetzt {name}.", "All right, I'm {name} now."),
    "name.frage": ("Gern. Wie soll ich heissen?", "Sure. What should I be called?"),
    "name.schon": ("So heisse ich schon: {name}.", "That's my name already: {name}."),
    "name.freut": ("Freut mich, {name}.", "Nice to meet you, {name}."),
    "name.leer": ("Da war kein Name dabei.", "There was no name in that."),
    "name.zwei": (
        "Ein einziges Wort bitte, darauf höre ich sicherer.",
        "A single word, please; I catch that more reliably.",
    ),
    "name.zeichen": (
        "Bitte nur Buchstaben, sonst schreibt die Spracherkennung jedes Mal etwas anderes.",
        "Letters only, please; otherwise speech recognition writes something different every time.",
    ),
    "name.lang": ("{name} ist zu lang zum Rufen.", "{name} is too long to call out."),
    "name.nie": (
        "«{name}» geht nicht, damit fangen zu viele Sätze an.",
        "«{name}» won't work, too many sentences start with it.",
    ),
    "name.nutzer": (
        "So heissen Sie selbst, dann wüsste ich nie, wer gemeint ist.",
        "That's your own name, so I would never know who is meant.",
    ),
    "name.kurz": (
        "{name} ist kurz, das überhöre ich leicht.",
        "{name} is short, I would often miss it.",
    ),
    "name.alltag": (
        "«{name}» sagt man oft, dann fühle ich mich ständig gemeint.",
        "People say «{name}» a lot, so I would keep thinking you mean me.",
    ),
    "name.klingt": (
        "{name} klingt wie «{wort}», dann fühle ich mich ständig gemeint.",
        "{name} sounds like «{wort}», so I would keep thinking you mean me.",
    ),
    "name.besser": ("Besser gehen {namen}.", "Better: {namen}."),
    "name.oder": (" oder ", " or "),
    "name.trotzdem": ("Trotzdem {name}?", "{name} anyway?"),
    "name.trotzdem_satz": ("Nenn dich trotzdem {name}", "Call yourself anyway {name}"),
    "anrede.du": ("Gern, dann per Du.", "Gladly. That only changes my German."),
    "anrede.sie": ("Gern, dann per Sie.", "Gladly. That only changes my German."),
    "hilfe.name": (
        "Ich höre auf jeden Namen, den Sie mir geben: «Nenn dich Nova». Mit «Nenn mich Alex» und "
        "«Sag du zu mir» ändern Sie, wie ich Sie anspreche.",
        "I listen for any name you give me: «Call yourself Nova». «Call me Alex» changes what I "
        "call you.",
    ),
    "hilfe.einrichtung": (
        "In zwei, drei Minuten gehen wir alles durch: Taste, Name, Stimme, Aussehen, Anhalten. "
        "Sie probieren jeden Schritt gleich aus: «Richte dich neu ein».",
        "In two or three minutes we go through everything: key, name, voice, look, stopping. You "
        "try every step right away: «Set yourself up again».",
    ),
    # The first start as a conversation (introduction.py): what Morph says, for each step the
    # question first. What the page shows with it is in web/app/texte.js ("s.")
    # and says the same. _klick: as long as Morph cannot hear yet
    "kennen.angebot": (
        "Neu: Sie können mir einen Namen geben und sagen, wie ich Sie anspreche. Zwei Minuten, "
        "jeder Schritt zum Ausprobieren. Jetzt gleich?",
        "New: you can give me a name and tell me what to call you. Two minutes, and you try every "
        "step. Shall we do it now?",
    ),
    "kennen.spaeter": (
        "Gut, das Kennenlernen machen wir ein andermal. Fragen Sie einfach danach.",
        "All right, we'll get to know each other another time. Just ask me about it.",
    ),
    "kennen.ohne_fenster": ("Dann reden wir einfach so weiter.", "Then let's just keep talking."),
    "kennen.hallo.gruss": ("Guten Tag, ich bin {ich}.", "Hello, I'm {ich}."),
    "kennen.hallo.satz": (
        "Halten Sie {taste}, sagen Sie etwas, und lassen Sie wieder los.",
        "Hold {taste}, say something, and let go.",
    ),
    "kennen.hallo.jetzt": ("Jetzt kann ich hören.", "Now I can hear."),
    "kennen.hallo.laedt": (
        "Hören kann ich in ein paar Minuten, beim ersten Mal lade ich dafür etwas herunter. "
        "Klicken und Tippen gehen schon.",
        "I'll be able to hear in a few minutes, the first time I download something for that. "
        "Clicking and typing already work.",
    ),
    "kennen.hallo.gut": (
        "Klar und deutlich. So geht es immer.",
        "Loud and clear. It always works like this.",
    ),
    "kennen.hallo.ohne": (
        "Gehört habe ich das auch so. Halten Sie dabei noch einmal {taste}: Das geht auch, wenn "
        "Musik läuft.",
        "I heard that without it, too. Once more while you hold {taste}: that also works while "
        "music plays.",
    ),
    "kennen.hallo.kein_mikrofon": (
        "Ich finde kein Mikrofon. Stecken Sie eines an, das merke ich von selbst. Bis dahin geht "
        "alles mit der Maus.",
        "I can't find a microphone. Plug one in, I'll notice by myself. Until then, everything "
        "works with the mouse.",
    ),
    "kennen.hallo.gesperrt": (
        "Windows lässt mich nicht ans Mikrofon. Ich öffne Ihnen gern die Einstellung: Dort müssen "
        "der Mikrofonzugriff und der Zugriff für Desktop-Apps an sein.",
        "Windows doesn't let me use the microphone. I can open the setting for you: microphone "
        "access and access for desktop apps have to be on there.",
    ),
    "kennen.hallo.keine_taste": (
        "Diese Taste habe ich noch nicht gesehen. Halten Sie {taste} die ganze Zeit, während Sie "
        "sprechen, oder nehmen Sie eine andere.",
        "I haven't seen that key yet. Hold {taste} the whole time you're talking, or choose "
        "another one.",
    ),
    "kennen.hallo.stumm": (
        "Die Taste sehe ich, aber vom Mikrofon {geraet} kommt nur Stille. Ist es stumm "
        "geschaltet, oder erlaubt Windows es den Programmen nicht?",
        "I see the key, but only silence comes from the microphone {geraet}. Is it muted, or "
        "doesn't Windows allow it for apps?",
    ),
    "kennen.hallo.undeutlich": (
        "Ich höre etwas, aber keine Worte. Sprechen Sie etwas näher am Mikrofon, und lassen Sie "
        "erst am Schluss los.",
        "I hear something, but no words. Talk a little closer to the microphone, and only let go "
        "at the end.",
    ),
    "kennen.taste.halten": (
        "Halten Sie jetzt zwei Sekunden lang die Taste, die Ihnen passt.",
        "Now hold the key you like for two seconds.",
    ),
    "kennen.taste.neu": (
        "Gut, ab jetzt {taste}. Probieren wir es: halten, etwas sagen, loslassen.",
        "All right, {taste} from now on. Let's try: hold it, say something, let go.",
    ),
    "kennen.taste.keine": (
        "Ich habe keine Taste gesehen, die geht. Also weiter wie bisher: {taste}.",
        "I didn't see a key that works. So it's still {taste}.",
    ),
    "kennen.name.satz": (
        "Wie soll ich heissen? Sagen Sie einen Namen, oder ich bleibe {ich}.",
        "What should I be called? Say a name, or I'll stay {ich}.",
    ),
    "kennen.name.satz_klick": (
        "Wie soll ich heissen? Klicken Sie einen Namen an, oder tippen Sie einen eigenen.",
        "What should I be called? Click a name, or type one of your own.",
    ),
    "kennen.name.rufen": (
        "Gut, ich bin {name}. Rufen Sie mich einmal, ohne Taste: «{name}, hörst du mich?»",
        "All right, I'm {name}. Call me once, without the key: «{name}, can you hear me?»",
    ),
    "kennen.name.da": ("Ja, ich höre Sie.", "Yes, I can hear you."),
    "kennen.name.gelernt": (
        "Ja, ich höre Sie. Geschrieben habe ich «{wort}», das merke ich mir dazu.",
        "Yes, I can hear you. I wrote it down as «{wort}», and I'll remember that, too.",
    ),
    "kennen.name.nicht": (
        "Meinen Namen habe ich noch nicht gehört. Rufen Sie nochmals, oder weiter: Auf {alt} höre "
        "ich auch noch.",
        "I haven't heard my name yet. Call again, or go on: I still listen for {alt}, too.",
    ),
    "kennen.name.bleibt": ("Gut, ich bleibe {ich}.", "All right, I'll stay {ich}."),
    "kennen.anrede.satz": (
        "Sagen wir du oder Sie? Und wie nenne ich Sie?",
        "What should I call you? Your first name is enough.",
    ),
    "kennen.anrede.name": ("Und wie nenne ich Sie?", "And what should I call you?"),
    "kennen.anrede.du_sie": (
        "Freut mich, {name}. Sagen wir du oder Sie?",
        "Nice to meet you, {name}.",
    ),
    "kennen.stimme.satz": (
        "So klinge ich. Oder lieber anders?",
        "This is how I sound. Or something else?",
    ),
    "kennen.stimme.so": (
        "So klinge ich jetzt. Passt das?",
        "This is how I sound now. Is that all right?",
    ),
    "kennen.aussehen.satz": (
        "Was ist angenehmer für Ihre Augen: dunkel, hell, oder wie von Hand gezeichnet?",
        "What is easier on your eyes: dark, light, or as if drawn by hand?",
    ),
    "kennen.aussehen.so": (
        "So sieht es jetzt aus. Passt das?",
        "This is what it looks like now. Is that all right?",
    ),
    "kennen.aussehen.tafel": ("Zum Beispiel", "For example"),
    "kennen.aussehen.liste": (
        "Ich zeige, was ich meine|Ich zeichne, was Sie verstehen wollen",
        "I show what I mean|I draw what you want to understand",
    ),
    "kennen.denken.satz": (
        "Womit soll ich denken? Mit Ihrem Claude-Abo, mit Guthaben, oder ganz auf diesem PC?",
        "What should I think with? Your Claude subscription, API credits, or entirely on this PC?",
    ),
    "kennen.denken.schluessel": (
        "Den Schlüssel fügen Sie in dem kleinen Fenster ein, das jetzt aufgeht. Er kommt in den "
        "Tresor von Windows.",
        "Paste the key into the small window that opens now. It goes into the Windows Credential "
        "Manager.",
    ),
    "kennen.denken.fehlt_abo": (
        "Dafür fehlt noch Claude Code. So kommt es her:",
        "For that, Claude Code is still missing. How to get it:",
    ),
    "kennen.denken.fehlt_lokal": (
        "Dafür fehlt hier noch Ollama mit Modell. So geht es:",
        "Ollama and a model are still missing. How to get them:",
    ),
    "kennen.denken.startet_nicht": (
        "Claude Code ist da, startet aber nicht. Läuft es wieder, versuchen wir es nochmals.",
        "Claude Code is here, but it doesn't start. Once it works again, we'll try again.",
    ),
    "kennen.denken.wie_claude_fehlt": (
        "Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nirm "
        "https://claude.ai/install.ps1 | iex\nIn einem neuen: claude, anmelden, /exit. Dann hier "
        "nochmals.",
        "Windows key, type powershell, Enter. In that window:\nirm https://claude.ai/install.ps1 |"
        " iex\nIn a new one: claude, sign in, /exit. Then choose here again.",
    ),
    "kennen.denken.wie_claude_stumm": (
        "Windows-Taste, powershell tippen, Enter. Dort claude eingeben: Es sagt, warum.",
        "Windows key, type powershell, Enter. Type claude there: it says why.",
    ),
    "kennen.denken.wie_ollama_aus": (
        "Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nwinget install "
        "Ollama.Ollama\nOllama starten, dann: ollama pull {modell}",
        "Windows key, type powershell, Enter. In that window:\nwinget install "
        "Ollama.Ollama\nStart Ollama, then: ollama pull {modell}",
    ),
    "kennen.denken.wie_ollama_modell": (
        "Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nollama pull {modell}",
        "Windows key, type powershell, Enter. In that window:\nollama pull {modell}",
    ),
    # "Verbunden" is said only after an answer (introduction.after_task)
    "kennen.denken.gut": (
        "Gefunden. Ob es antwortet, sehen wir beim ersten Auftrag.",
        "Found it. With the first task we'll see whether it answers.",
    ),
    "kennen.denken.abgemeldet": (
        "Claude Code ist da, aber noch nicht angemeldet. Sind Sie angemeldet, versuchen wir es "
        "nochmals.",
        "Claude Code is here, but not signed in yet. Once you have signed in, we'll try again.",
    ),
    "kennen.denken.wie_abgemeldet": (
        "Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nclaude, anmelden, /exit. "
        "Danach hier nochmals das Abo wählen.",
        "Windows key, type powershell, Enter. In that window:\nclaude, sign in, /exit. Then "
        "choose the subscription here again.",
    ),
    "kennen.denken.ohne": (
        "Gut, das holen wir nach. Einfaches geht auch so, etwa Programme öffnen.",
        "All right, we'll do that later. Simple things work anyway, like opening programs.",
    ),
    "kennen.denken.braucht": (
        "Dafür muss ich denken können, und das ist noch nicht eingerichtet.",
        "For that I need to be able to think, and that isn't set up yet.",
    ),
    "kennen.auftrag.satz": (
        "Jetzt Ihr erster Auftrag. Halten Sie {taste} und sagen Sie etwa: «{beispiel}».",
        "Now your first task. Hold {taste} and say, for example: «{beispiel}».",
    ),
    "kennen.auftrag.satz_klick": (
        "Jetzt Ihr erster Auftrag. Klicken Sie einen an.",
        "Now your first task. Click one.",
    ),
    # the first one Morph names itself: it has to need Claude
    "kennen.auftrag.beispiele": (
        "Zeichne mir das Sonnensystem|Öffne den Rechner|"
        "Schreib Milch und Brot auf einen Merkzettel",
        "Draw the solar system for me|Open the calculator|Write milk and bread on a note",
    ),
    # what works without Claude
    "kennen.auftrag.beispiele_ohne": (
        "Öffne den Rechner|Wie viel Uhr ist es?",
        "Open the calculator|What time is it?",
    ),
    "kennen.auftrag.bilder": (
        "Für Aufträge gehen Bilder Ihres Bildschirms an Anthropic.",
        "For tasks, pictures of your screen go to Anthropic.",
    ),
    "kennen.auftrag.verbunden": (
        "Verbunden, die erste Antwort ist da. So geht es mit allem, einfach in Ihren Worten.",
        "Connected, the first answer is here. It works like that with everything, just in your "
        "own words.",
    ),
    "kennen.auftrag.gut": (
        "So geht es mit allem, einfach in Ihren Worten.",
        "It works like that with everything, just in your own words.",
    ),
    "kennen.auftrag.noch_einer": (
        "Das ging ohne Denken. Jetzt etwas, wofür ich denken muss.",
        "That needed no thinking. Now something that does.",
    ),
    "kennen.auftrag.offen": (
        "Gut. Ob ich auch denken kann, zeigt sich beim ersten Auftrag, der es braucht.",
        "Good. Whether I can think as well, we'll see with the first task that needs it.",
    ),
    "kennen.auftrag.einfach": (
        "So geht alles Einfache. Für den Rest fehlt noch, womit ich denke.",
        "Everything simple works like that. For the rest I still need something to think with.",
    ),
    "kennen.auftrag.fehler": (
        "Das ging noch nicht. Versuchen wir etwas anderes?",
        "That didn't work yet. Shall we try something else?",
    ),
    "kennen.anhalten.satz": (
        "Und so halten Sie mich an, während ich zähle: zweimal Escape drücken, {stopp}, oder "
        "«Stopp» sagen.",
        "And this is how you stop me while I count: press Escape twice, {stopp}, or say «Stop».",
    ),
    "kennen.anhalten.satz_klick": (
        "Und so halten Sie mich an, während ich zähle: zweimal Escape drücken, oder {stopp}.",
        "And this is how you stop me while I count: press Escape twice, or {stopp}.",
    ),
    "kennen.anhalten.zahlen": (
        "Eins, zwei, drei, vier.|Fünf, sechs, sieben, acht.|Neun, zehn, elf, zwölf.|"
        "Dreizehn, vierzehn, fünfzehn.|Sechzehn, siebzehn, achtzehn.|Neunzehn, zwanzig.",
        "One, two, three, four.|Five, six, seven, eight.|Nine, ten, eleven, twelve.|"
        "Thirteen, fourteen, fifteen.|Sixteen, seventeen, eighteen.|Nineteen, twenty.",
    ),
    "kennen.anhalten.gut": ("Genau so. Das geht immer.", "Exactly. That always works."),
    "kennen.anhalten.nicht": (
        "Zwanzig, und niemand hielt mich an. Nochmals?",
        "Twenty, and nobody stopped me. Again?",
    ),
    "kennen.nie.satz": (
        "Bezahlen, Konten anlegen, Passwörter eintippen: Das tue ich nie. Und bevor etwas an "
        "andere geht, sehen Sie es so wie jetzt. Das hier ist nur eine Übung: Sagen Sie Nein.",
        "Paying, creating accounts, typing passwords: I never do that. And before anything goes "
        "out to others, you see it like this. This one is only practice: say No.",
    ),
    "kennen.nie.satz_klick": (
        "Bezahlen, Konten anlegen, Passwörter eintippen: Das tue ich nie. Und bevor etwas an "
        "andere geht, sehen Sie es so wie jetzt. Das hier ist nur eine Übung: Klicken Sie auf "
        "Nein.",
        "Paying, creating accounts, typing passwords: I never do that. And before anything goes "
        "out to others, you see it like this. This one is only practice: click No.",
    ),
    "kennen.nie.ziel": ("Nur zur Übung", "Only for practice"),
    "kennen.nie.inhalt": (
        "Hallo, ich komme heute um drei vorbei. Passt das?",
        "Hello, I'll come by at three today. Does that suit you?",
    ),
    "kennen.nie.nein": ("Genau. Nichts ging hinaus.", "Exactly. Nothing was sent."),
    "kennen.nie.ja": (
        "Mit einem Ja ginge es jetzt hinaus. Das war nur eine Übung, geschickt wurde nichts.",
        "With a yes, it would be sent now. This was only practice, so nothing was sent.",
    ),
    "kennen.fertig": (
        "Das war alles. Rufen Sie {ich}, oder halten Sie {taste}, wann immer Sie etwas brauchen.",
        "That's all. Call {ich}, or hold {taste}, whenever you need something.",
    ),
    "kennen.fertig_taste": (
        "Das war alles. Halten Sie {taste}, wann immer Sie etwas brauchen.",
        "That's all. Hold {taste} whenever you need something.",
    ),
    "kennen.wahl.trotzdem": ("Trotzdem {name}", "{name} anyway"),
}
TEXTS.update(
    {  # what there was only in the menu and in the window of the app before
        "kon.app.wechselt": (
            "Es liegt eine neue Fassung da, die App in der Taskleiste wechselt mit.",
            "There is a new version here, and the app in the taskbar switches along.",
        ),
        "eigene.kopiert": (
            "Kopiert, es liegt in der Zwischenablage.",
            "Copied, it is on the clipboard.",
        ),
        "eigene.verbinden": (
            "Das kleine Fenster dafür geht gleich auf.",
            "The small window for that opens in a moment.",
        ),
        "eigene.autostart.an": (
            "Ab jetzt starte ich mit Windows.",
            "From now on I start with Windows.",
        ),
        "eigene.autostart.aus": (
            "Ich starte nicht mehr mit Windows.",
            "I no longer start with Windows.",
        ),
        "eigene.autostart.nein": (
            "Windows liess das nicht zu, geändert ist nichts.",
            "Windows did not allow that, nothing has changed.",
        ),
        "einzeln.sofort": ("{name}: {wert}.", "{name}: {wert}."),
        "einzeln.auftrag": (
            "{name}: {wert}, ab dem nächsten Auftrag.",
            "{name}: {wert}, from the next task on.",
        ),
        "dateien.hier": ("{ort}, {was}", "{ort}, {was}"),
        "dateien.neuer_name": ("Neuer Name", "New name"),
        "aktion.verschieben": ("{name} verschieben", "Moving {name}"),
        "karte.frage.verschieben": ("{name} verschieben?", "Move {name}?"),
        "karte.gleich.verschieben": ("Gleich {name} verschieben", "About to move {name}"),
        "karte.sage.verschieben": (
            "Soll ich {name} so verschieben?",
            "Shall I move {name} like this?",
        ),
        "bedien.ja.verschieben": ("Verschieben", "Move"),
        "schirm.zurueck": (
            "Ich arbeite wieder dort, wo die Maus ist. Dass ich fest auf einem Bildschirm blieb, "
            "kam noch von einem einzelnen Auftrag.",
            "I work where the mouse is again. That I stuck to one screen came from a single task.",
        ),
        "kon.s.n.explorer": ("Ordner im Explorer", "Folder in Explorer"),
        "kon.s.a.explorer": (
            "geht nur unter Windows und nicht im Vollbild",
            "only works on Windows and not in full screen",
        ),
        "kon.s.f.explorer": (
            "Der Ordner ging nicht im Explorer auf, oder Windows nennt das Fenster nicht. Er "
            "arbeitet dann, ohne dass man den Ordner sieht.",
            "The folder did not open in Explorer, or Windows does not name the window. It then "
            "works without showing the folder.",
        ),
        "kon.s.f.explorer_hinten": (
            "Der Ordner ging auf, kam aber nicht nach vorn.",
            "The folder opened but did not come to the front.",
        ),
        "kon.s.f.explorer_zwei": (
            "Beim zweiten Mal nahm er ein anderes Fenster statt desselben.",
            "The second time it used another window instead of the same one.",
        ),
        "kon.s.d.explorer": (
            "ein Fenster, vorn nach {ms} ms, beim zweiten Mal dasselbe",
            "one window, in front after {ms} ms, the same one the second time",
        ),
        "kon.s.n.wechsel": ("App nach einer neuen Fassung", "App after a new version"),
        "kon.s.d.wechsel": (
            "startet losgelöst und wird als beendet erkannt ({ms} ms)",
            "starts on its own and is recognized as ended ({ms} ms)",
        ),
        "kon.s.f.wechsel_start": (
            "Windows lässt kein losgelöstes Programm zu ({grund}). Nach einer neuen Fassung "
            "bleibt die alte App in der Taskleiste, bis man sie neu öffnet.",
            "Windows does not allow a detached program ({grund}). After a new version the old app "
            "stays in the taskbar until you reopen it.",
        ),
        "kon.s.f.wechsel_lebt": (
            "Ob ein Programm noch läuft, erkennt er falsch.",
            "It gets wrong whether a program is still running.",
        ),
        "kon.s.n.zeigen": (
            "Eine Stelle zeigen, Kleines gross",
            "Showing a place, small print enlarged",
        ),
        "kon.s.d.zeigen": (
            "Bild daneben, Stelle bleibt frei; vergrössert in {ms} ms",
            "picture beside it, the place stays free; enlarged in {ms} ms",
        ),
        "kon.s.f.zeigen_gross": (
            "Das vergrösserte Bild ist {ist} Pixel gross statt {soll}.",
            "The enlarged picture is {ist} pixels instead of {soll}.",
        ),
        "kon.s.f.zeigen_bild": (
            "Auf dem vergrösserten Bild ist nicht zu sehen, was an der Stelle steht.",
            "The enlarged picture does not show what is at that place.",
        ),
        "kon.s.f.zeigen_leer": (
            "Das vergrösserte Bild erscheint auch nach 5 s nicht neben der Stelle.",
            "The enlarged picture does not appear beside the place, even after 5 s.",
        ),
        "kon.s.f.zeigen_verdeckt": (
            "Es verdeckt die Stelle, um die es geht.",
            "It covers the very place it is about.",
        ),
        "kon.s.f.zeigen_bleibt": (
            "Das vergrösserte Bild geht nicht mehr weg.",
            "The enlarged picture does not go away.",
        ),
        "kon.s.f.zeigen_marke": (
            "Mit dem Bild geht auch die Marke an der Stelle.",
            "The mark at the place goes away with the picture.",
        ),
        "kon.s.a.zeigen_platz": (
            "Im Testfenster ist zu wenig Platz dafür.",
            "There is too little room for it in the test window.",
        ),
        "kon.s.n.stelle": ("Eine Stelle im Text finden", "Finding a place in a text"),
        "kon.s.d.stelle": (
            "in {ms} ms; Zeile {h} Pixel hoch bei {skala} Prozent",
            "in {ms} ms; line {h} pixels high at {skala} percent",
        ),
        "kon.s.f.stelle": (
            "Windows nennt die Stelle am falschen Ort ({x}, {y} vom Feld aus).",
            "Windows reports the place in the wrong spot ({x}, {y} from the field).",
        ),
        "kon.s.a.stelle": (
            "Im Testfeld nennt Windows die Stelle nicht ({grund}). In Browsern und Word kann es "
            "trotzdem gehen.",
            "Windows does not report the place in the test field ({grund}). It may still work in "
            "browsers and Word.",
        ),
        "kon.s.n.genau": ("Ein Wort im Feld ersetzen", "Replacing one word in a field"),
        "kon.s.d.genau": (
            "genau das gemeinte Wort markiert in {ms} ms",
            "exactly the right word selected in {ms} ms",
        ),
        "kon.s.f.genau_lesen": (
            "Windows nennt den Text im Feld nicht. Kleine Korrekturen gehen dann mit dem ganzen "
            "Text.",
            "Windows does not name the text in the field. Small corrections then replace the "
            "whole text.",
        ),
        "kon.s.f.genau": (
            "Windows markiert nicht genau das gemeinte Wort (4 Zeichen ab dem 15.): {ist}. Kleine "
            "Korrekturen gehen dann mit dem ganzen Text.",
            "Windows does not select exactly the right word (4 characters from the 15th): {ist}. "
            "Small corrections then replace the whole text.",
        ),
        "kon.s.f.genau_nichts": ("gar keines", "none at all"),
        "kon.s.f.genau_statt": ("{n} ab dem {ab}.", "{n} from number {ab}"),
        "einzeln.neustart": (
            "{name}: {wert}, ab dem nächsten Start.",
            "{name}: {wert}, from the next start on.",
        ),
        "einzeln.frage": (
            "Soll ich «{name}» auf {wert} stellen?",
            "Shall I set «{name}» to {wert}?",
        ),
    }
)
TEXTS.update(
    {  # how much Morph talks, and not into a video (voice.py, other_sounds.py)
        "knapp.nicht_hinein": (
            "Gut. Läuft etwas, schreibe ich nur, und nur Antworten auf Fragen spreche ich.",
            "All right. While something is playing I only write, and only answers to questions "
            "are spoken.",
        ),
        "knapp.hinein": (
            "Gut, ich rede auch, wenn etwas läuft.",
            "All right, I'll talk even while something is playing.",
        ),
        "kon.s.n.leiser": ("Nicht hineinreden", "Not talking over things"),
        "kon.s.a.leiser_aus": ("Das ist ausgeschaltet.", "This is switched off."),
        "kon.s.f.leiser_taub": (
            "Windows sagt mir gerade nicht, was zu hören ist ({fehler}). Dann rede ich auch in "
            "ein Video hinein.",
            "Windows doesn't tell me right now what is playing ({fehler}). Then I'll also talk "
            "over a video.",
        ),
        "kon.s.f.leiser_ich": (
            "Ich halte mich selbst für ein Video.",
            "I take my own voice for a video.",
        ),
        "kon.s.f.leiser_zurueck": (
            "Die Lautstärke eines Programms kam nicht zurück: {war} statt {soll} Prozent.",
            "A program's volume did not come back: {war} instead of {soll} percent.",
        ),
        "kon.s.d.leiser": (
            "{was}, Lautstärke von {n} Programmen lesbar{probe}",
            "{was}, volume of {n} programs readable{probe}",
        ),
        "kon.s.leiser.still": ("gerade läuft nichts", "nothing is playing right now"),
        "kon.s.leiser.laeuft": (
            "gerade läuft etwas, dann schreibe ich nur",
            "something is playing right now, so I only write",
        ),
        "kon.s.leiser.probe": (", leiser und wieder laut ging", ", quieter and back worked"),
    }
)
TEXTS.update(
    {  # watching (watching.py) and video mode without blinking (underneath.py)
        "kon.s.n.ohneblinzeln": ("Videomodus ohne Blinzeln", "Video mode without blinking"),
        "kon.s.n.zuschauen": ("Zuschauen", "Watching along"),
        "kon.s.a.ohneblinzeln": ("geht nur unter Windows", "only works on Windows"),
        "kon.s.d.ohneblinzeln": (
            "in einer fremden Aufnahme fehlt die Zeichnung in {blicke} Blicken nie, auf dem Bild "
            "für Claude ist sie nicht, und es stimmt; ein Bild dauert {ms} ms (mit Ausblenden "
            "{alt} ms); {n} von {von} offenen Fenstern geben ihr Bild her",
            "the drawing never went missing in {blicke} looks from another recorder, it is not in "
            "Claude's picture, and the picture is right; one takes {ms} ms ({alt} ms with "
            "hiding); {n} of {von} open windows hand over their picture",
        ),
        "kon.s.f.ohneblinzeln_nichts": (
            "Es kam kein Bild auf dem neuen Weg zustande.",
            "No picture was made the new way.",
        ),
        "kon.s.f.ohneblinzeln_blinzelt": (
            "Die Zeichnung fehlte in der fremden Aufnahme {n} von {von} Mal. Der neue Weg gelang "
            "nicht, oder er wich auf den alten aus ({warum}).",
            "The drawing went missing in the other recording {n} of {von} times. The new way "
            "failed, or it fell back to the old one ({warum}).",
        ),
        "kon.s.f.ohneblinzeln_grau": (
            "Unter der Zeichnung bleibt das Bild für Claude grau: Windows gibt das Fenster "
            "darunter nicht richtig her ({warum}).",
            "Below the drawing Claude's picture stays grey: Windows does not hand over the window "
            "below properly ({warum}).",
        ),
        "kon.s.f.ohneblinzeln_im_foto": (
            "Auf dem Bild für Claude steht dort, wo die Zeichnung ist, nicht der leere Grund: ein "
            "Rest von ihr oder ein falsches Bild.",
            "Where the drawing is, Claude's picture does not show the empty ground: a remnant of "
            "it, or a wrong picture.",
        ),
        "kon.s.f.ohneblinzeln_anders": (
            "Das Bild stimmt nicht mit dem überein, das beim Ausblenden entsteht ({n} Pixel).",
            "The picture does not match the one made by hiding ({n} pixels).",
        ),
        "kon.s.f.zuschauen_sicht": (
            "Er hält ein offenes Fenster ganz vorn für verdeckt oder weg ({was}).",
            "It takes an open window at the very front for covered or gone ({was}).",
        ),
        "kon.s.d.zuschauen": (
            "Text eines Fensters in {lesen} ms, sein Bild in {bild} ms, ein fertiger Download "
            "wird erkannt, ein halber nicht; {tabs} von {von} offenen Browserfenstern sagen, "
            "welcher Tab vorn ist; wer Ton macht, sagt Windows: {ton}",
            "text of a window in {lesen} ms, its picture in {bild} ms, a finished download is "
            "recognized, a partial one is not; {tabs} of {von} open browser windows say which tab "
            "is in front; Windows says who makes sound: {ton}",
        ),
        "kon.s.f.zuschauen_fenster": (
            "Er findet das eigene Fenster nicht oder hält ein geschlossenes für offen.",
            "It does not find its own window, or takes a closed one for open.",
        ),
        "kon.s.f.zuschauen_text": (
            "Windows gibt den Text eines Fensters nicht her: Er merkt dann nur am Bild, wann "
            "etwas fertig ist.",
            "Windows does not hand over a window's text: it can then only tell from the picture "
            "when something is done.",
        ),
        "kon.s.f.zuschauen_bild": (
            "Windows gibt das Bild eines Fensters nicht her, das andere verdecken können.",
            "Windows does not hand over the picture of a window that others may cover.",
        ),
        "kon.s.f.zuschauen_ordner": (
            "Den Ordner Downloads findet er nicht.",
            "It cannot find the Downloads folder.",
        ),
        "kon.s.f.zuschauen_frueh": (
            "Einen halben Download hält er schon für fertig.",
            "It takes a partial download for finished.",
        ),
        "kon.s.f.zuschauen_datei": (
            "Einen fertigen Download erkennt er nicht.",
            "It does not recognize a finished download.",
        ),
        "schau.titel": ("Schaut zu", "Watching"),
        "schau.bis": ("bis {was}", "until {was}"),
        "schau.mit": ("und merkt sich die letzten Bilder", "and keeps the last few pictures"),
        "bedien.schau_zu": ("Beenden", "Stop"),
        "schau.nicht_mehr": ("Schaut nicht mehr zu", "No longer watching"),
        "schau.und": (", und dass ", ", and until "),
        "schau.stand": ("Ich warte daneben darauf, dass {was}.", "I'm also waiting until {was}."),
        "schau.stand_immer": ("Ich melde mich jedes Mal.", "I'll tell you every time."),
        "schau.immer": ("jedes Mal, wenn {was}", "every time {was}"),
        "schau.unsicher": (
            "Ob {was}, erkenne ich dort nicht sicher. Sehen Sie kurz selbst hin? Ich schaue "
            "weiter zu.",
            "I can't tell for sure there whether {was}. Would you take a quick look yourself? "
            "I'll keep watching.",
        ),
        "schau.neu_ist": ("Neu ist dort: {neu}.", "New there: {neu}."),
        "schau.niemand": (
            "Ich kann gerade nicht nachsehen, ob {was}: Claude antwortet mir nicht. Ich versuche "
            "es weiter.",
            "I can't check right now whether {was}: Claude isn't answering me. I'll keep trying.",
        ),
        "schau.blind_leer": (
            "Von dem Fenster bekomme ich gerade weder Bild noch Text, darum sehe ich nicht, ob "
            "{was}. Ich versuche es weiter.",
            "I get neither a picture nor text from that window right now, so I can't see whether "
            "{was}. I'll keep trying.",
        ),
        "schau.zeit_immer": (
            "Ich schaue jetzt nicht mehr zu, die Zeit ist um. Soll ich weiter Bescheid geben, "
            "wenn {was}, sagen Sie es nochmals.",
            "I've stopped watching, the time is up. If you still want to know when {was}, just "
            "tell me again.",
        ),
        "schau.stand_mit": ("Ich schaue Ihnen gerade zu.", "I'm watching along right now."),
        "schau.vielleicht": (
            "Da hat sich etwas getan, aber ob {was}, sehe ich nicht sicher. Schauen Sie kurz "
            "selbst nach?",
            "Something changed, but I can't tell for sure whether {was}. Would you take a look "
            "yourself?",
        ),
        "schau.fenster_weg": (
            "Das Fenster ist zugegangen. Ob {was}, weiss ich darum nicht.",
            "That window was closed, so I don't know whether {was}.",
        ),
        "schau.abgebrochen": (
            "Der Download ist weg, aber eine fertige Datei sehe ich nicht. Vielleicht wurde er "
            "abgebrochen.",
            "The download is gone, but I don't see a finished file. Maybe it was cancelled.",
        ),
        "schau.blind_klein": (
            "Das Fenster ist verkleinert, darum sehe ich gerade nicht, ob {was}. Sobald es wieder "
            "offen ist, schaue ich weiter.",
            "That window is minimized, so I can't see right now whether {was}. Once it's open "
            "again, I'll keep watching.",
        ),
        "schau.blind_tab": (
            "In dem Fenster ist jetzt etwas anderes offen, darum sehe ich gerade nicht, ob {was}. "
            "Sobald die Seite wieder vorn ist, schaue ich weiter.",
            "Something else is open in that window now, so I can't see whether {was}. Once that "
            "page is back, I'll keep watching.",
        ),
        "schau.blind_gesperrt": (
            "Dort ist jetzt etwas offen, das ich nicht ansehe. Ob {was}, sehe ich darum gerade "
            "nicht. Danach schaue ich weiter.",
            "Something is open there now that I don't look at, so I can't see whether {was}. I'll "
            "keep watching afterwards.",
        ),
        "schau.blind_fort": (
            "Das Fenster ist gerade auf keinem Bildschirm zu sehen, darum weiss ich nicht, ob "
            "{was}. Sobald es wieder da ist, schaue ich weiter.",
            "That window isn't on any screen right now, so I don't know whether {was}. Once it's "
            "back, I'll keep watching.",
        ),
        "schau.blind_verdeckt": (
            "Das Fenster liegt ganz unter einem anderen, und darin rührt sich nichts mehr. Ob "
            "{was}, merke ich so vielleicht nicht. Ein sichtbares Stück davon genügt mir.",
            "That window is completely covered, and nothing in it moves any more. I may not "
            "notice whether {was}. If a bit of it stays visible, I will.",
        ),
        "schau.halt": (
            "Ich warte auch nicht mehr darauf, dass {was}.",
            "I've also stopped waiting until {was}.",
        ),
        "schau.halt_klick": ("wartete darauf, dass {was}", "was waiting until {was}"),
        "schau.vorhin": ("Vorhin gemeldet: {satz}", "Reported earlier: {satz}"),
        "schau.halt_mit": ("Ich schaue auch nicht mehr mit.", "I've also stopped watching along."),
        "schau.zeit_blind": (
            "Ich habe lange gewartet, konnte dort aber zuletzt nicht hinsehen. Ob {was}, weiss "
            "ich darum nicht, und ich schaue jetzt nicht mehr zu.",
            "I waited a long time, but couldn't look there lately. So I don't know whether {was}, "
            "and I've stopped watching.",
        ),
        "schau.zeit_um": (
            "Ich habe lange gewartet, bis {was}. Es ist noch nicht so weit, und ich schaue jetzt "
            "nicht mehr zu.",
            "I have waited a long time until {was}. It hasn't happened yet, and I've stopped "
            "watching.",
        ),
        "schau.kaputt": (
            "Ich kann gerade nicht mehr nachsehen, ob {was}. Fragen Sie mich später nochmals.",
            "I can no longer check whether {was}. Ask me again later.",
        ),
    }
)

TEXTS.update(
    {  # web_lookup.py, self_adjusting.py, papers.py
        "nachlesen.sagt": (
            "{was} kenne ich noch nicht gut genug, das lese ich kurz nach.",
            "I don't know {was} well enough yet, let me read up on it.",
        ),
        "nachlesen.sagt.ohne": ("Das lese ich kurz nach.", "Let me read up on that."),
        "gerade.tut.nachlesen": ("liest nach: {ding}", "reads up: {ding}"),
        "gerade.tut.nachlesen.ohne": ("sucht im Internet", "searches the web"),
        "gerade.tut.papier": ("liest «{ding}»", "reads «{ding}»"),
        "gerade.tut.papier.ohne": ("liest das Paper", "reads the paper"),
        "nachlesen.merken": (
            "Das habe ich eben erst nachgelesen, und es ging. Soll ich mir merken, wie das geht?",
            "I just read up on that, and it worked. Shall I remember how it's done?",
        ),
        "papier.abbildung": ("Abbildung {nr}, Seite {seite}", "Figure {nr}, page {seite}"),
        "papier.tabelle": ("Tabelle {nr}, Seite {seite}", "Table {nr}, page {seite}"),
        "papier.algorithmus": ("Algorithmus {nr}, Seite {seite}", "Algorithm {nr}, page {seite}"),
        "papier.listing": ("Listing {nr}, Seite {seite}", "Listing {nr}, page {seite}"),
        "kon.s.n.nachlesen": ("Nachlesen", "Looking things up"),
        "kon.s.n.papier": ("Papers lesen", "Reading papers"),
        "kon.s.a.aus": ("Das Experiment ist ausgeschaltet.", "The experiment is switched off."),
        "kon.s.d.nachlesen": (
            "Der Leser hat nur Suche und Seiten, {ms} ms.",
            "The reader only has search and pages, {ms} ms.",
        ),
        "kon.s.f.nachlesen": (
            "Claude Code nimmt die Optionen zum Nachlesen nicht an: {grund}",
            "Claude Code does not accept the options for looking things up: {grund}",
        ),
        "kon.s.f.nachlesen_mehr": (
            "Der Leser hat nicht genau Suche und Seiten, sondern: {was}",
            "The reader does not have exactly search and pages, but: {was}",
        ),
        "kon.s.d.papier": (
            "Text nach {ms} ms, Abbildung nach {bild} ms.",
            "Text after {ms} ms, figure after {bild} ms.",
        ),
        "kon.s.f.papier": (
            "Das Test-PDF liess sich nicht lesen ({grund}).",
            "The test PDF could not be read ({grund}).",
        ),
        "kon.s.f.papier_text": (
            "Im Text des Test-PDFs fehlt die Beschriftung.",
            "The caption is missing from the text of the test PDF.",
        ),
        "kon.s.f.papier_bild": (
            "Die Abbildung im Test-PDF kam nicht heraus ({grund}).",
            "The figure did not come out of the test PDF ({grund}).",
        ),
        "kon.s.f.papier_schnitt": (
            "Die Abbildung ist falsch ausgeschnitten (Seitenverhältnis {v}).",
            "The figure is cut out wrongly (aspect ratio {v}).",
        ),
        "umstellen.gesetzt": (
            "{name}: jetzt {neu}, vorher {alt}.",
            "{name}: now {neu}, was {alt}.",
        ),
        "umstellen.neustart": (
            "Das gilt ab dem nächsten Start.",
            "That applies from the next start.",
        ),
        "umstellen.eins": ("{name}: wieder {wert}.", "{name}: back to {wert}."),
        "umstellen.gewohnheit": (
            "Die Gewohnheit von eben ist wieder weg.",
            "The habit from just now is gone again.",
        ),
        "umstellen.zurueck": ("Zurückgestellt. {was}", "Changed back. {was}"),
        "umstellen.nichts": (
            "Da gibt es nichts zurückzustellen.",
            "There is nothing to change back.",
        ),
        "umstellen.zurueck_frage": (
            "Soll ich {was} wirklich zurückstellen? Damit darf ich wieder mehr.",
            "Shall I really go back to {was}? That lets me do more again.",
        ),
        "umstellen.zurueck_soll": (
            "Soll ich die letzte Umstellung zurücknehmen?",
            "Shall I take back the last change?",
        ),
        "nochaus.frage": (
            "Das kann ich, es ist noch ausgeschaltet: «{name}». Soll ich es einschalten?",
            "I can do that, it is just still switched off: «{name}». Shall I switch it on?",
        ),
        "nochaus.los": ("Ist an. Ich mache es gleich.", "It's on. I'll do it right away."),
        "nochaus.an": ("Ist eingeschaltet.", "It's switched on."),
        "umstellen.soll": (
            "Soll ich «{name}» von {alt} auf {neu} stellen?",
            "Shall I change «{name}» from {alt} to {neu}?",
        ),
        "umstellen.anschlag": (
            "«{name}» steht schon am Anschlag, auf {wert}.",
            "«{name}» is already at its limit, {wert}.",
        ),
        "umstellen.leer": ("ohne Angabe", "not set"),
    }
)
TEXTS.update(
    {  # boards use the space
        "kon.s.n.platz": ("Tafel an der Ecke ziehen", "Dragging the corner of a board"),
        "kon.s.d.platz": (
            "{bilder} Bilder je Sekunde, während sich alles neu ordnet, das längste {laengstes} "
            "ms.",
            "{bilder} frames per second while everything rearranges, the longest {laengstes} ms.",
        ),
        "kon.s.f.platz_langsam": (
            "Ziehen an der Ecke der Tafel ruckelt: {bilder} Bilder je Sekunde, das längste "
            "{laengstes} ms.",
            "Dragging the corner of a board stutters: {bilder} frames per second, the longest "
            "{laengstes} ms.",
        ),
    }
)


TEXTS.update(
    {  # add-ons (addons.py)
        "addon.kaputt": (
            "{name} ging nicht und ist jetzt ausgeschaltet. Alles andere läuft weiter.",
            "{name} did not work and is now off. Everything else keeps running.",
        ),
        "addon.zeit_um": ("Die {n} Minuten sind um.", "The {n} minutes are up."),
        "addon.zeit_um_eine": ("Die Minute ist um.", "The minute is up."),
        "addon.gerade_nicht": (
            "Gerade wartet eine Karte. Danach geht es.",
            "A card is waiting right now. It works after that.",
        ),
        "kon.s.n.addon": ("Add-ons", "Add-ons"),
        "kon.s.d.addon": (
            "da nach {s} s, weg nach {ms} ms",
            "there after {s} s, gone after {ms} ms",
        ),
        "kon.s.a.addon": ("Die Add-ons sind ausgeschaltet.", "Add-ons are turned off."),
        "kon.s.f.addon_start": (
            "Das Add-on startet nicht: {grund}.",
            "The add-on does not start: {grund}.",
        ),
        "kon.s.f.addon_leer": (
            "Das Add-on läuft, zeigt aber nichts.",
            "The add-on runs but shows nothing.",
        ),
        "kon.s.f.addon_grund": (
            "Schon ohne das Add-on zeigt das Bild für Claude den leeren Grund nicht richtig.",
            "Even without the add-on, Claude's picture does not show the empty ground properly.",
        ),
        "kon.s.f.addon_foto": (
            "Das Add-on ist auf dem Bild für Claude zu sehen.",
            "The add-on shows up on Claude's screenshot.",
        ),
        "kon.s.f.addon_klick": ("Das Add-on nimmt Klicks an.", "The add-on takes clicks."),
        "kon.s.f.addon_bleibt": (
            "Das Add-on geht auf «Stopp» nicht weg.",
            "The add-on does not go away on «Stop».",
        ),
    }
)
TEXTS.update(
    {  # what the user often wants (everyday_reflexes.py), and reading along (reading_along.py)
        "reflex.warum": ("Schritt {nr} von {von} ging nicht", "Step {nr} of {von} did not work"),
        "reflex.wort": ("Reflex", "Reflex"),
        "reflex.sag_etwas": ("Sagen Sie zum Beispiel: «{satz}».", "Say for example: «{satz}»."),
        "reflex.anbieten": (
            "Das wollten Sie jetzt schon {n} Mal. Soll ich einen Reflex daraus machen? Dann geht "
            "es sofort.",
            "That's {n} times now. Shall I turn it into a reflex? Then it happens at once.",
        ),
        "reflex.anbieten.einfach": (
            "Soll ich einen Reflex daraus machen? Dann geht es nächstes Mal sofort.",
            "Shall I turn this into a reflex? Next time it happens at once.",
        ),
        "reflex.anbieten.ablauf": (
            "Das wollten Sie jetzt schon {n} Mal. Soll ich mir den Weg merken? Dann genügt "
            "nächstes Mal ein Satz.",
            "That's {n} times now. Shall I remember how? Then one sentence is enough next time.",
        ),
        "vorschlag.nie": (
            "Gut, das schlage ich nicht mehr vor.",
            "Fine, I won't suggest that again.",
        ),
        "vorschlag.ja": ("Ja, gern, den Vorschlag", "Yes please, the suggestion"),
        "reflex.nie": ("Gut, dafür frage ich nicht mehr.", "Fine, I won't ask about that again."),
        "reflex.verlauf": (
            "Mach dir einen Reflex daraus: «{satz}»",
            "Turn this into a reflex: «{satz}»",
        ),
        "reflex.verlauf.reparieren": ("Reparier den Reflex «{name}»", "Repair the reflex «{name}»"),
        "reflex.gebrochen": (
            "Der Reflex ist gebrochen. Soll ich ihn reparieren, oder mache ich es diesmal so?",
            "The reflex is broken. Shall I repair it, or just do it by hand this time?",
        ),
        "reflex.eben_gebrochen": (
            "Der Reflex ist gebrochen, hier sieht jetzt etwas anders aus. Soll ich ihn reparieren?",
            "The reflex is broken, something looks different here now. Shall I repair it?",
        ),
        "reflex.noch_gebrochen": (
            "Der Reflex dafür ist noch gebrochen. Soll ich ihn jetzt reparieren?",
            "The reflex for this is still broken. Shall I repair it now?",
        ),
        "reflex.behalten": (
            "Gut, ich behalte den besten Versuch: {s} Sekunden.",
            "Fine, I'll keep the best attempt: {s} seconds.",
        ),
        "reflex.behalten.uebt": (
            "Gut. Er sitzt noch nicht ganz, den besten Versuch behalte ich.",
            "Fine. It isn't quite there yet, but I'll keep the best attempt.",
        ),
        "reflex.behalten.nichts": ("Gut, dann lasse ich es.", "Fine, I'll leave it."),
        "kon.s.n.reflexalltag": ("Reflexe im Alltag", "Everyday reflexes"),
        "kon.s.a.reflexalltag": ("ausgeschaltet", "switched off"),
        "kon.s.d.reflexalltag": (
            "Treffer gefunden und getippt in {ms} ms, {n} Dinge genannt in {nennen} ms",
            "hit found and typed in {ms} ms, {n} things named in {nennen} ms",
        ),
        "mitlesen.zeigt": ("Liest mit und zeigt", "Reading along, showing"),
        "mitlesen.selbst": ("Liest mit und zieht selbst", "Reading along, making the moves"),
        "mitlesen.stopp": ("Stopp", "Stop"),
        "mitlesen.aus": ("Gut, ich lese nicht mehr mit.", "Fine, I've stopped reading along."),
        "mitlesen.zeige_nur": ("Gut, ich zeige nur noch.", "Fine, I'll only show it."),
        "mitlesen.mache_selbst": (
            "Gut, ich mache die Züge selbst.",
            "Fine, I'll make the moves myself.",
        ),
        "mitlesen.gesperrt": (
            "Hier klicke ich nicht selbst, ich zeige es nur.",
            "I won't click here myself, I'll only show it.",
        ),
        "mitlesen.maus": (
            "Sie haben die Maus, ich zeige nur noch.",
            "You have the mouse, so I'll only show it.",
        ),
    }
)
# text files in one step (files.write_file), and what the bubble says while Morph writes a long text
TEXTS.update(
    {
        "dateien.neu.desktop": ("«{name}» liegt auf dem Desktop.", "«{name}» is on the desktop."),
        "dateien.neu.ort": ("«{name}» liegt in {ort}.", "«{name}» is in {ort}."),
        "dateien.neu.viele": ("{n} neue Dateien liegen in {ort}.", "{n} new files are in {ort}."),
        "dateien.neu.orte": ("{n} neue Dateien liegen bereit.", "{n} new files are ready."),
        "dateien.neu_weg.eine": (
            "Die neue Datei liegt im Papierkorb.",
            "The new file is in the Recycle Bin.",
        ),
        "dateien.neu_weg.viele": (
            "Die {n} neuen Dateien liegen im Papierkorb.",
            "The {n} new files are in the Recycle Bin.",
        ),
        "kon.s.n.schreiben": ("Datei schreiben", "Writing a file"),
        "kon.s.d.schreiben": (
            "eine Textdatei angelegt und nachgelesen in {ms} ms",
            "created a text file and read it back in {ms} ms",
        ),
        "kon.s.f.schreiben": (
            "Die geschriebene Datei steht nicht so da, wie sie soll: {ist}.",
            "The file it wrote is not as it should be: {ist}.",
        ),
        "kon.s.f.schreiben_kennt": (
            "Er erkennt seine eigene Datei nicht wieder. Eine neue Fassung bekäme dann eine Zahl.",
            "It does not recognize its own file. A new version would get a number.",
        ),
        "grund.dateien_laeuft": (
            "darin läuft etwas, oder es lädt etwas aus dem Netz",
            "something runs in it, or it loads something from the web",
        ),
        "tat.dateien.neu": ("eine Datei geschrieben", "wrote a file"),
        "blase.denkt.schreibt": (
            "Ich schreibe den Text, gleich steht er da.",
            "Writing the text, it's almost there.",
        ),
    }
)


# -- reflexes -------------------------------------------------------------------------------------
TEXTS.update(
    {
        "reflex.uebt": ("Übt: {titel}", "Practicing: {titel}"),
        "reflex.versuch": ("Versuch {nr}", "Attempt {nr}"),
        "reflex.bisher": ("bisher {wert}", "best {wert}"),
        "reflex.ziel_ist": ("Ziel: {was}", "Goal: {was}"),
        "reflex.einheit": ("Punkte", "points"),
        "reflex.treffer_s": ("Treffer je Sekunde", "hits per second"),
        "reflex.je_s": ("Handgriffe je Sekunde", "moves per second"),
        "reflex.punkte": ("Reflex, {n} {einheit}", "Reflex, {n} {einheit}"),
        "reflex.alle": ("Alle {n} Handgriffe sitzen", "All {n} moves are right"),
        "reflex.sitzen": ("{n} von {von} Handgriffen sitzen", "{n} of {von} moves are right"),
        "reflex.durch": ("Hält durch", "Keeps going"),
        "reflex.schluss": ("Schluss nach {s} s", "Over after {s} s"),
        "reflex.verloren": ("Verloren", "Lost"),
        "reflex.verloren_nach": ("Nach {s} s verloren: {was}", "Lost after {s} s: {was}"),
        "reflex.seit": ("Seit {s} s", "For {s} s"),
        "reflex.kann": ("Das kann ich jetzt", "I can do this now"),
        "reflex.kann_s": ("Ab jetzt ohne Nachdenken", "From now on without thinking"),
        "reflex.laeuft": ("Reflex, ohne nachzudenken", "Reflex, without thinking"),
        "reflex.stopp": ("Stopp", "Stop"),
        "reflex.angehalten": ("Angehalten", "Stopped"),
        "reflex.angehalten_s": ("Alles bleibt, wie es gerade ist", "Everything stays as it is"),
        "reflex.schreibe": ("Ich schreibe mir einen Reflex.", "I'm writing myself a reflex."),
        "reflex.je_sekunde": ("je Sekunde", "per second"),
        "reflex.haende_in": ("{n} Handgriffe in {s} s", "{n} moves in {s} s"),
        "reflex.treffer_in": ("{n} Treffer in {s} s", "{n} hits in {s} s"),
        "reflex.zaehlt": ("Reflex, {n} Klicks", "Reflex, {n} clicks"),
        "reflex.zahl": ("{was} in {zeit}", "{was} in {zeit}"),
        "reflex.eine_sekunde": ("einer Sekunde", "one second"),
        "reflex.klick": ("{n} Klick", "{n} click"),
        "reflex.klicks": ("{n} Klicks", "{n} clicks"),
        "reflex.nur": ("Nur {was}.", "Only {was}."),
        "reflex.bis_dahin": ("Bis dahin {was}.", "Up to then, {was}."),
        "reflex.gedreht": (
            "Selbst nachgestellt, das bringt rund {n} Prozent mehr.",
            "Fine-tuned it myself, that's about {n} percent better.",
        ),
        "reflex.erkundet": (
            "Ich probiere kurz aus, was die Tasten hier tun.",
            "Let me quickly try what the keys do here.",
        ),
        "reflex.besser": (
            "Das war besser: {neu} statt {alt} {einheit}.",
            "That was better: {neu} instead of {alt} {einheit}.",
        ),
        "reflex.sekunden": ("Sekunden", "seconds"),
        "reflex.zahl_partien": (
            "{was} je Partie in {n} Partien, am besten {beste}",
            "{was} per game in {n} games, {beste} at best",
        ),
        "reflex.je_partie": ("{was} je Partie", "{was} per game"),
        "reflex.uebt_los": (
            "Ich übe jetzt «{was}» und zähle, was jede Runde bringt.",
            "I'm practicing “{was}” now and counting what each round brings.",
        ),
        "reflex.uebt_vor": (
            "Ich übe jetzt, und mein Plan ist: {was}.",
            "I'm practicing now, and my plan is: {was}.",
        ),
        "reflex.geuebt": (
            "Geübt: von {alt} auf {neu} {einheit}.",
            "Practiced: from {alt} to {neu} {einheit}.",
        ),
        "reflex.geuebt_gleich": (
            "Geübt, aber nicht besser geworden: Es bleibt bei {neu} {einheit}.",
            "Practiced, but no better: it stays at {neu} {einheit}.",
        ),
        "reflex.geuebt_offen": (
            "Geübt: jetzt {neu} statt {alt} {einheit}. Das kann noch Zufall sein.",
            "Practiced: now {neu} instead of {alt} {einheit}. That may still be chance.",
        ),
        "reflex.woerter": ("Wörter", "words"),
        "reflex.uebt_auf": ("Ich übe darauf, {was}.", "I'm practicing {was}."),
        "reflex.woran.gefuellt": (
            "Eine Farbe füllt dort fast das ganze Feld.",
            "One color fills almost the whole field there.",
        ),
        "reflex.woran.nichts": (
            "Ich fand dort nichts zum Treffen.",
            "I found nothing to hit there.",
        ),
        "reflex.woran.umsonst": (
            "{was}, aber dort tat sich nichts.",
            "{was}, but nothing happened there.",
        ),
        "reflex.woran.umsonst.ohne": ("Dort tat sich nichts.", "Nothing happened there."),
        "reflex.woran.begann": ("Er konnte noch nicht anlaufen.", "It couldn't start yet."),
        "reflex.woran.wenig": ("Das genügte noch nicht.", "That wasn't enough yet."),
        "reflex.woran.fenster": (
            "Ein anderes Fenster kam nach vorn.",
            "Another window came to the front.",
        ),
        "reflex.woran.gesperrt": ("Dort darf kein Reflex klicken.", "No reflex may click there."),
        "reflex.woran.anders": (
            "Dort sah es plötzlich anders aus.",
            "It suddenly looked different there.",
        ),
        "reflex.woran.wirkungslos": (
            "Dort tat sich nichts, darum habe ich gleich aufgehört.",
            "Nothing happened there, so I stopped right away.",
        ),
        "reflex.woran.verrutscht": (
            "Das Feld liegt nicht mehr dort, wo ich es kenne.",
            "The field is no longer where I know it.",
        ),
        "reflex.woran.fehler": ("Mein Programm hatte einen Fehler.", "My program had a mistake."),
        "reflex.woran.maus": (
            "Sie haben die Maus genommen, ich lasse los.",
            "You took the mouse, so I let go.",
        ),
        "reflex.dann.umschreiben": ("Ich schreibe ihn um.", "I'll rewrite it."),
        "reflex.dann.nachsehen": ("Ich sehe nach.", "I'll take a look."),
        "reflex.dann.selbst": (
            "Ich mache es selbst, Schritt für Schritt.",
            "I'll do it myself, step by step.",
        ),
        "reflex.dann.warten": ("Danach geht es weiter.", "I'll carry on after that."),
        "reflex.nicht_alle": (
            "{n} von {von} Handgriffen sassen, bei «{was}» klemmte es.",
            "{n} of {von} moves worked; it got stuck at «{was}».",
        ),
        "reflex.halt.fenster": (
            "Ein anderes Fenster kam nach vorn, darum habe ich losgelassen.",
            "Another window came to the front, so I let go.",
        ),
        "reflex.halt.gesperrt": (
            "Hier mache ich nicht ohne Nachdenken weiter, darum habe ich angehalten.",
            "I don't go on without thinking here, so I stopped.",
        ),
        "reflex.halt.anders": (
            "Das sieht anders aus als beim Üben, darum habe ich angehalten. Soll ich es neu üben?",
            "This looks different from when I practiced, so I stopped. Should I practice it again?",
        ),
        "reflex.halt.fehler": (
            "Dabei ging etwas schief, darum habe ich angehalten. Soll ich es nochmals üben?",
            "Something went wrong, so I stopped. Should I practice it again?",
        ),
        "kon.s.n.reflex": ("Reflexe", "Reflexes"),
        "kon.s.a.reflex": ("ausgeschaltet", "switched off"),
        "kon.s.d.reflex": (
            "ein Blick aufs Spielfeld {bild} ms, was an einer Stelle liegt {knopf} ms (Knopf) und "
            "{flaeche} ms (Fläche), je schneller Klick {je} ms, nach Stopp alles los in {los} ms",
            "a look at the board {bild} ms, what lies at a spot {knopf} ms (button) and {flaeche} "
            "ms (surface), {je} ms per quick click, after stop everything released in {los} ms",
        ),
        "kon.s.f.reflex_klicks": (
            "Viele schnelle Klicks in dieselbe Fläche gehen nicht durch ({grund}).",
            "Many quick clicks on the same surface do not get through ({grund}).",
        ),
        "kon.s.f.reflex_knopf": (
            "Beim schnellen Nachsehen nennt Windows den Knopf nicht.",
            "When asked quickly, Windows does not name the button.",
        ),
        "kon.s.f.reflex_farbe": (
            "Er liest die Farbe des Ziels nicht ({grund}).",
            "It does not read the color of the target ({grund}).",
        ),
        "kon.s.f.reflex_taste": (
            "Nach Stopp bleibt eine gehaltene Taste zu lange unten ({ms} ms).",
            "After stop, a held key stays down too long ({ms} ms).",
        ),
        "gerade.tut.reflex": ("übt einen Reflex", "practices a reflex"),
        "reflex.weg": ("«{titel}» ist vergessen.", "«{titel}» is forgotten."),
        "reflex.weiter": (
            "Üb den Reflex «{titel}» weiter, bis er sitzt",
            "Keep practicing the reflex «{titel}» until it works",
        ),
        "reflex.name_da": (
            "Diesen Namen hat schon ein anderer Reflex.",
            "Another reflex already has this name.",
        ),
    }
)


def _de_or_en(language: object) -> str:
    return "en" if str(language or "").lower().startswith("en") else "de"


def set_language(language: str) -> None:
    """The setting: "en" or "de" (everything else like "de").

    Counts at once, also in the middle of a task.
    """
    global _SET_LANGUAGE, _TASK_LANGUAGE
    _SET_LANGUAGE, _TASK_LANGUAGE, _HERE.language = _de_or_en(language), None, None


def set_person(name: str = "", informal: bool = False) -> None:
    """What Morph is called (empty: like the program) and whether it addresses the user with "du" in
    German. Counts at once for every sentence.
    """
    global _OWN_NAME, _SAYS_DU, _EXACT_DU
    _OWN_NAME, _SAYS_DU, _EXACT_DU = str(name or ""), bool(informal), None


def says_du() -> bool:
    """Does Morph address the user with "du"?"""
    return _SAYS_DU


def current_language() -> str:
    """The language that counts right now: that of this sentence, otherwise that of the running
    task, otherwise the setting.
    """
    return getattr(_HERE, "language", None) or _TASK_LANGUAGE or _SET_LANGUAGE


def base_language() -> str:
    """The setting, independent of the running task."""
    return _SET_LANGUAGE


def chosen_language() -> str | None:
    """The language somebody has already decided on (this sentence or the running task); None: only
    the setting.
    """
    return getattr(_HERE, "language", None) or _TASK_LANGUAGE


def for_task(language: str | None) -> None:
    """From now on a task runs in this language; None: it is over, the setting counts again."""
    global _TASK_LANGUAGE
    _TASK_LANGUAGE = _de_or_en(language) if language else None


def task_goes_on_in(language: str) -> None:
    """The running task goes on in this language. If none is running, nothing changes."""
    if _TASK_LANGUAGE is not None:
        for_task(language)


def sentence_language() -> str | None:
    return getattr(_HERE, "language", None)


@contextlib.contextmanager
def in_language(language: str | None) -> Iterator[None]:
    """Everything this thread says and shows inside it, in this language.

    Other threads notice nothing of it.
    """
    before, _HERE.language = (
        getattr(_HERE, "language", None),
        _de_or_en(language) if language else None,
    )
    try:
        yield
    finally:
        _HERE.language = before


def keeping_language(call: Callable) -> Callable:
    """For a new thread: it keeps the language of the sentence that starts it."""
    language = sentence_language()

    def run(*a: Any, **kw: Any) -> Any:
        with in_language(language):
            return call(*a, **kw)

    return run


def T(  # noqa: N802 - the whole program calls it like this
    text_key: str, _language: str | None = None, **values: object
) -> str:
    """The sentence in the language that counts right now (or _language); the console ("kon.") stays
    with the setting. Never raises: an unknown key gives back the key, a missing placeholder the
    template without replacement.
    """
    pair = TEXTS.get(text_key)
    if pair is None:
        return text_key
    template = (
        pair[1]
        if (_language or (_SET_LANGUAGE if text_key.startswith("kon.") else current_language()))
        == "en"
        else INFORMAL.get(text_key, pair[0])
        if _SAYS_DU
        else pair[0]
    )
    if _OWN_NAME and not text_key.startswith(NOT_BY_NAME):
        template = with_name(template, _OWN_NAME)
    if not values:
        return template
    try:
        sentence = template.format(**values)
    except (KeyError, IndexError, ValueError):
        return template
    return (
        _in_singular(sentence) if any(str(value) == "1" for value in values.values()) else sentence
    )


# "seit 1 Sekunden": the templates are in the plural
_SINGULAR = {
    "Sekunden": "Sekunde",
    "Minuten": "Minute",
    "Stunden": "Stunde",
    "Tagen": "Tag",
    "Schritte": "Schritt",
    "Zeichen": "Zeichen",
    "kurze Aufträge": "kurzen Auftrag",
    "Commits": "Commit",
    "seconds": "second",
    "minutes": "minute",
    "hours": "hour",
    "days": "day",
    "steps": "step",
    "commits": "commit",
}
_ONE = re.compile(rf"(?<![\w.,])1 ({'|'.join(_SINGULAR)})\b")
_ONE_WITH_VERB = (
    ("sind noch 1 ", "ist noch 1 "),
    ("Es waren 1 ", "Es war 1 "),
    ("gehen 1 ", "geht 1 "),
    ("1 step are ", "1 step is "),
    ("1 commit go ", "1 commit goes "),
)


def _in_singular(sentence: str) -> str:
    sentence = _ONE.sub(lambda match: f"1 {_SINGULAR[match[1]]}", sentence)
    for many, one in _ONE_WITH_VERB:
        sentence = sentence.replace(many, one)
    return sentence


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}


_PATTERNS: list[tuple[re.Pattern, str]] | None = None


def _patterns() -> list[tuple[re.Pattern, str]]:
    """For each template with placeholders a pattern on the German sentence; longer templates first
    (the more exact ones win).
    """
    global _PATTERNS
    if _PATTERNS is None:
        found = []
        for german, english in sorted(
            (entry for key, entry in TEXTS.items() if not key.startswith(ONLY_T)),
            key=lambda entry: -len(entry[0]),
        ):
            if not placeholders(german):
                continue
            parts, seen = [], set()
            for literal, name, _, _ in string.Formatter().parse(german):
                parts.append(re.escape(literal))
                if name is not None:  # the same placeholder twice: the same text the second time
                    parts.append(f"(?P={name})" if name in seen else f"(?P<{name}>.+?)")
                    seen.add(name)
            found.append((re.compile("".join(parts), re.S), english))
        _PATTERNS = found
    return _PATTERNS


_EXACT: dict[str, str] | None = None
_EXACT_DU: tuple[dict[str, str], list[tuple[re.Pattern, str]]] | None = None


def _informal(text: str) -> str:
    """A sentence with "Sie" from another module (swarm, local model), if it also exists here with
    "du".
    """
    global _EXACT_DU
    if _EXACT_DU is None:
        exact: dict[str, str] = {}
        patterns: list[tuple[re.Pattern, str]] = []
        for key, informal in INFORMAL.items():
            if key.startswith(ONLY_T) or key not in TEXTS:
                continue
            formal = TEXTS[key][0]
            if placeholders(formal):
                seen: set[str] = set()
                expression = ""
                for literal, name, _, _ in string.Formatter().parse(formal):
                    expression += re.escape(literal) + (
                        ""
                        if name is None
                        else f"(?P={name})"
                        if name in seen
                        else f"(?P<{name}>.+?)"
                    )
                    seen.add(name or "")
                patterns.append((re.compile(expression, re.S), informal))
            else:
                exact[formal] = informal
        _EXACT_DU = exact, patterns
    exact, patterns = _EXACT_DU
    if text in exact:
        return exact[text]
    for pattern, informal in patterns:
        if hit := pattern.fullmatch(text):
            return informal.format(**hit.groupdict())
    return text


def translate(text: str, _language: str | None = None, only: tuple[str, ...] | None = None) -> str:
    """A German sentence from another module in the set language.

    In German unchanged. In English: exactly one template from TEXTS (also with placeholders, whose
    values stay) or, if none fits, unchanged. Several sentences in one text are tried one by one.
    only: only templates whose keys start like this (for example ("grund.",)), without splitting
    into sentences. Never for content of the user or of Claude (text to type, drafts): otherwise it
    would not stay as it is.
    """
    if (_language or current_language()) != "en" or not isinstance(text, str) or not text.strip():
        return (
            _informal(text)
            if _SAYS_DU
            and only is None
            and isinstance(text, str)
            and (_language or current_language()) != "en"
            else text
        )
    if only is not None:
        pairs = [
            (german, english) for key, (german, english) in TEXTS.items() if key.startswith(only)
        ]
        for german, english in pairs:
            if text == german:
                return english
        for pattern, english in _patterns():
            match = pattern.fullmatch(text)
            if match and any(english == known for _, known in pairs):
                return translate(text, "en")
        return text
    global _EXACT
    if _EXACT is None:
        _EXACT = dict(
            zip(*(part.split("|") for part in TEXTS["kontingent.tage"]), strict=False)
        ) | {
            german: english
            for key, (german, english) in TEXTS.items()
            if not key.startswith(ONLY_T)
        }
    if text in _EXACT:
        return _EXACT[text]
    for pattern, english in _patterns():
        match = pattern.fullmatch(text)
        if match:
            try:
                values = {
                    key: translate(value, "en") if key in CLAUSES else value
                    for key, value in match.groupdict().items()
                }
                # 1,05 -> 1.05
                return english.format(
                    **{
                        key: re.sub(r"^(\d+),(\d+)$", r"\1.\2", value)
                        for key, value in values.items()
                    }
                )
            except (KeyError, IndexError, ValueError):
                return text
    # several sentences (Claude's answer and sentences of the program)
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", text.strip())
    if len(sentences) > 1:
        return " ".join(translate(part, "en") for part in sentences)
    return text


def card_texts(action: str, content: str, reason: str = "") -> tuple[str, str]:
    """Action and content for the card: the action ("Klick", "Tippen in «Suche»") and the reason of
    the gatekeeper belong to the program and come translated; a content (the text that is typed)
    stays word for word as it is.
    """
    return translate(action, only=("aktion.",)), content or translate(reason, only=("grund.",))


def _with_name(action: str) -> tuple[str, str]:
    """("klick_auf", "Senden") from "Klick auf «Senden»": actions with a name from the screen in
    them. ("", ""): none of these.
    """
    for kind in (
        "klick_auf",
        "klick_dort",
        "enter_in",
        "abschicken_an",
        "meinen",
        "anruf",
        "papierkorb",
        "verschieben",
        "nachrichten",
    ):
        if match := re.fullmatch(
            re.escape(T(f"aktion.{kind}")).replace(re.escape("{name}"), "(?P<name>.+)"),
            action,
            re.S,
        ):
            return kind, match["name"]
    return "", ""


def action_without_name(action: str) -> str:
    """The action without the recipient: what somebody is called does not say what happens here, and
    never counts as a word on the card (approval_card.py).
    """
    return (
        T("aktion.abschicken") if _with_name(action)[0] in ("abschicken_an", "meinen") else action
    )


def card_sentence(action: str, soon: bool = False, spoken: bool = False) -> str:
    """From the action ("Klick auf «Senden»") the sentence at the top of the card: "Soll ich auf
    «Senden» klicken?" or "Ich klicke gleich auf «Senden»". What has no sentence of its own here
    (helpers, chats, Claude's own cards) stays as it is.
    """
    kind, name = _with_name(action)
    if not kind:
        kind = next(
            (
                key.removeprefix("aktion.")
                for key in TEXTS
                if key.startswith("aktion.") and T(key) == action
            ),
            "",
        )
    if spoken and f"karte.sage.{kind}" in TEXTS:
        from ..language.recipient import spoken_name as hearable

        return T(f"karte.sage.{kind}", name=hearable(name)) if name else T(f"karte.sage.{kind}")
    if f"karte.frage.{kind}" in TEXTS:
        return T(
            f"karte.{'gleich' if soon else 'frage'}.{kind}", **({"name": name} if name else {})
        )
    return T("karte.gleich", aktion=action) if soon else action


# talking to each other
TEXTS.update(
    {
        "austausch.an": (
            "Ich höre mit. Reden Sie einfach hinein.",
            "I'm listening. Just talk over me.",
        ),
        "austausch.zurueck": ("Zurück: {was}", "Undone: {was}"),
        "frueh.oeffne": ("Öffne {name}", "Opening {name}"),
        "frueh.fenster": ("Hole {name}", "Getting {name}"),
        "kon.s.n.zurueck": ("Letzten Schritt zurück", "Undo the last step"),
        "kon.s.d.zurueck": (
            "Text zurückgenommen in {ms} ms, das Fenster liegt wieder wie vorher",
            "text taken back in {ms} ms, the window is back where it was",
        ),
        "kon.s.d.zurueck_text": (
            "Text zurückgenommen in {ms} ms; das Fenster stand nicht in der Liste von Windows",
            "text taken back in {ms} ms; the window was not in the Windows list",
        ),
        "kon.s.f.zurueck_fenster": (
            "Das Fenster liegt danach nicht wieder dort, wo es war",
            "The window did not go back to where it was",
        ),
        "kon.s.a.versuch_aus": (
            "Dieses Experiment ist ausgeschaltet",
            "This experiment is switched off",
        ),
        "frueh.zurueck": ("Gut, doch nicht {name}.", "All right, not {name}."),
    }
)

# What the keys on the keyboard are called, instead of "ctrl+b" or "Return" (German, English);
# arrows and letters below
_KEYS = {
    **dict.fromkeys(("ctrl", "control", "strg"), ("Strg", "Ctrl")),
    "shift": ("Umschalt", "Shift"),
    "alt": ("Alt", "Alt"),
    **dict.fromkeys(("super", "win", "windows", "cmd", "meta"), ("Windows", "Windows")),
    **dict.fromkeys(("return", "enter", "kp_enter"), ("Enter", "Enter")),
    **dict.fromkeys(("escape", "esc"), ("Escape", "Escape")),
    "tab": ("Tab", "Tab"),
    "space": ("Leertaste", "Space"),
    "backspace": ("Rücktaste", "Backspace"),
    **dict.fromkeys(("delete", "del", "entf"), ("Entf", "Delete")),
    "insert": ("Einfg", "Insert"),
    "home": ("Pos1", "Home"),
    "end": ("Ende", "End"),
    **dict.fromkeys(("page_down", "pagedown", "next"), ("Bild ab", "Page Down")),
    **dict.fromkeys(("page_up", "pageup", "prior"), ("Bild auf", "Page Up")),
    "up": ("Pfeil hoch", "Up"),
    "down": ("Pfeil runter", "Down"),
    "left": ("Pfeil links", "Left"),
    "right": ("Pfeil rechts", "Right"),
}


def shortcut_name(shortcut: str) -> str:
    """ "ctrl+shift+b" is "Strg+Umschalt+B", the way Morph says it."""
    english = current_language() == "en"
    return " ".join(
        "+".join(
            _KEYS[name.lower()][english]
            if name.lower() in _KEYS
            else name.upper()
            if len(name) == 1 or re.fullmatch(r"[fF]\d{1,2}", name)
            else name
            for name in step.split("+")
            if name
        )
        for step in str(shortcut).split()
    )


_SPELLED = {
    "vs": "VS",
    "onenote": "OneNote",
    "powerpoint": "PowerPoint",
    "whatsapp": "WhatsApp",
    "youtube": "YouTube",
    "onedrive": "OneDrive",
    "github": "GitHub",
    "linkedin": "LinkedIn",
    "chatgpt": "ChatGPT",
    "gimp": "GIMP",
    "obs": "OBS",
    "vlc": "VLC",
}


def program_name(name: str) -> str:
    """What a program is called that was heard in small letters: "vs code" is "VS Code"."""
    return " ".join(
        _SPELLED.get(word.lower()) or word[:1].upper() + word[1:] for word in name.split(" ")
    )


_REAL_NAMES = {
    "whatsapp.root.exe": "WhatsApp",
    "whatsappdesktop.exe": "WhatsApp",
    "ms-teams.exe": "Teams",
    "olk.exe": "Outlook",
    "msedge.exe": "Edge",
    "winword.exe": "Word",
    "powerpnt.exe": "PowerPoint",
    "code.exe": "VS Code",
    "steamwebhelper.exe": "Steam",
    "calculatorapp.exe": "Rechner",
    "mspaint.exe": "Paint",
    "systemsettings.exe": "Windows",
    "obs64.exe": "OBS",
    "chatgpt.exe": "ChatGPT",
    "onenote.exe": "OneNote",
    "vlc.exe": "VLC",
}


def window_name(process: str, title: str = "") -> str:
    """The program by its real name instead of "WhatsApp.Root.exe".

    If it is inside a wrapper of Windows, only the title names it.
    """
    small = process.lower()
    if small in (
        "searchhost.exe",
        "startmenuexperiencehost.exe",
        "shellexperiencehost.exe",
        "searchapp.exe",
    ):
        return T("karte.suche_windows")
    if small in ("applicationframehost.exe", "msedgewebview2.exe", "") and title.strip():
        return re.split(r" [-\u2013\u2014|] ", title.strip())[-1][:40]
    return (
        _REAL_NAMES.get(small)
        or program_name(re.sub(r"\.exe$", "", process, flags=re.I))
        or "Windows"
    )


def key_name(key: str, _language: str | None = None) -> str:
    """Name of the talk key in sentences ("die rechte Umschalttaste" / "the right Shift key");
    unknown keys in capitals ("die F8").
    """
    name = T(f"taste.{key}", _language) if f"taste.{key}" in TEXTS else str(key).upper()
    return ("the " if (_language or current_language()) == "en" else "die ") + name


TEXTS.update(
    {  # video mode with an edge, small and unobtrusive
        "kon.s.f.video_rand": (
            "Der feine Rand um den Bildschirm steht nicht: Windows nimmt seine Fenster nicht aus "
            "der Aufnahme oder lässt keine Klicks hindurch.",
            "The thin edge around the screen is missing: Windows does not keep its windows out of "
            "recordings or does not let clicks through.",
        ),
        "weg.vergessen": ("Gut, vergessen.", "All right, forgotten."),
        "still.rest": (
            "Den Rest sage ich, wenn Sie mich rufen.",
            "Call me and I'll tell you the rest.",
        ),
    }
)
