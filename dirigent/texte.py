"""Was der Dirigent sagt und zeigt, auf Deutsch und Englisch. Die Sprache kommt aus [ohr] sprache (konfig.sprache).

T("schluessel", wert=...) gibt den Satz in der eingestellten Sprache. Jeder Schlüssel hat beide Sprachen mit denselben
Platzhaltern (tests/test_englisch.py prüft das). Die Protokolldatei bleibt deutsch; Konsole und Protokollfenster der App folgen der Sprache (Schlüssel "kon.", nur über T).

uebersetze(text) übersetzt einen fertigen deutschen Satz aus einem anderen Modul (Schwarm, Pförtner-Gründe, Fehlersätze),
wenn er genau einer Vorlage hier entspricht; sonst bleibt er, wie er ist. So kommen auch Sätze, die nicht über T laufen,
auf Englisch an, ohne dass jedes Modul die Sprache kennen muss.

Grundsatz: T wirft nie. Ein Fehler hier darf keinen festen Befehl an Claude weiterreichen oder einen Auftrag abbrechen.
"""
from __future__ import annotations

import re
import string

_SPRACHE = "de"  # Vorgabe wie bisher; das Hauptprogramm setzt beim Start konfig.sprache(k)
# Platzhalter, deren Wert selbst ein deutscher Text sein kann (ein Betrag, ein Grund, ein Teilsatz)
TEILSAETZE = {"aktion", "was", "grund", "wann", "je", "dauer", "betrag", "geschaetzt", "max", "reicht", "text"}
NUR_T = ("taste.", "kon.")  # nur über T, nie über uebersetze: "Rollen" ist eine Taste und eine Aktion auf der Karte; kon.: Konsole

# Schlüssel: (Deutsch, Englisch). Platzhalter in geschweiften Klammern, in beiden Sprachen dieselben.
TEXTE: dict[str, tuple[str, str]] = {
    # -- Figur und Sprechblase -------------------------------------------------------------------------------------------
    "bereit": ("Bereit.", "Ready."),
    "blase.bereit": ("Bereit", "Ready"),
    "blase.lade": ("Lade ...", "Loading ..."),
    "blase.gestoppt": ("Gestoppt", "Stopped"),
    "blase.gesperrt": ("Gesperrt", "Blocked"),
    "blase.schlafe": ("Schlafe. Sprechtaste weckt mich.", "Sleeping. The push-to-talk key wakes me."),
    "blase.wieder_da": ("Wieder da.", "I'm back."),
    "blase.zu_lang": ("Zu lang, nicht angenommen", "Too long, not taken"),
    "blase.mikrofon_still": ("Mikrofon still?", "Microphone silent?"),
    "blase.schwarm": ("Schwarm", "Swarm"),
    "blase.videomodus_aus": ("Videomodus aus", "Video mode off"),
    "blase.geschlossen": ("{titel} geschlossen", "{titel} closed"),
    "blase.angeordnet": ("{n} Fenster {art}", "{n} windows {art}"),
    "blase.beenden_wie": ("Zum Beenden: {weck} davor oder mit Sprechtaste.",
                          "To quit: say {weck} first, or hold the push-to-talk key."),
    "blase.noch_dran": ("Ich bin noch dran. 'Stopp' bricht ab.", "Still working. 'Stop' cancels."),
    "buehne.arbeitet_hier": ("Dirigent arbeitet hier", "Working here"),
    "ordnen.nebeneinander": ("nebeneinander", "side by side"),
    "ordnen.untereinander": ("untereinander", "stacked"),
    "ordnen.drittel": ("in Dritteln", "in thirds"),
    "ordnen.raster": ("im Raster", "in a grid"),
    # -- Alltag (alltag.py, hilfe.py): jeder Satz in «» ist ein fester Befehl, der wirklich geht (tests/test_alltag.py) -------
    "blase.zuruf": ("Verstanden: {satz}", "Got it: {satz}"),
    "blase.eile": ("Ich beeile mich.", "I'm hurrying."),
    "eile.ab_jetzt": ("Gut, ich denke eine Weile weniger nach.", "All right, I'll think less for a while."),
    "frage.weiter": ("Weiter?", "Shall I go on?"),
    "blase.vorgemerkt": ("Ich bin noch dran, danach: {satz}", "Still working, then: {satz}"),
    "blase.noch_dran_weck": ("Ich bin noch dran. Mit «{weck}» davor mache ich es danach.", "Still working. Say «{weck}» first and I'll do it afterwards."),
    "vorgemerkt.weg": ("Nicht mehr gemacht: {satz}", "Not done any more: {satz}"),
    "vorgemerkt.alt": ("Vor einer Weile sagten Sie noch: {satz}. Soll ich das jetzt machen?",
                       "A while ago you also said: {satz}. Shall I do it now?"),
    "angebot.taste": ("Halten Sie sie und sagen Sie «ja», dann mache ich es.", "Hold it and say «yes», then I'll do it."),
    "angebot.soll": ("Soll ich das gleich tun?", "Shall I do that now?"),
    "angebot.meinten": ("Meinten Sie «{satz}»?", "Did you mean «{satz}»?"),
    "angebot.umstellen": ("«{satz}»: Soll ich das tun?", "«{satz}»: shall I do that?"),
    "angebot.gut": ("Gut.", "All right."),
    "angebot.mit_namen": ("Meinen Sie mich? Dann bitte «{weck}, ja».", "Do you mean me? Then please say «{weck}, yes»."),
    "angebot.halten": ("Dafür bitte die Sprechtaste halten und «ja» sagen.", "For that, please hold the push-to-talk key and say «yes»."),
    "nur_taste.persistent": ("Den Persistent-Modus schalte ich nur mit gehaltener Sprechtaste ein, getippt oder im Menü, nicht über {weck}.",
                             "I only turn on persistent mode with the push-to-talk key held, typed, or in the menu, not through {weck}."),
    "blase.nichts_verstanden": ("Ich habe nichts verstanden. Bitte nochmals.", "I didn't catch anything. Please say it again."),
    "blase.gern": ("Gern.", "You're welcome."), "blase.still": ("Bin still.", "Quiet."), "blase.okay": ("Okay.", "Okay."),
    "stimme.an": ("Ich spreche wieder.", "I'm speaking again."), "stimme.aus": ("Stimme aus, die Sprechblase zeigt alles. «Stimme an» bringt sie zurück.", "Voice off, the speech bubble shows everything. «Voice on» brings it back."),
    "dran.da": ("Ja, ich bin da.", "Yes, I'm here."), "dran.arbeit": ("Ja, ich arbeite noch daran, seit {s} Sekunden.", "Yes, still working on it, for {s} seconds."),
    "stand.satz": ("Ich denke mit {modell} über {weg}, Denkstufe {stufe} von 5. {hoert}", "I think with {modell} through {weg}, effort level {stufe} of 5. {hoert}"),
    "stand.weg.abo": ("Ihr Abo", "your subscription"), "stand.weg.api": ("die API", "the API"), "stand.weg.lokal": ("das lokale Modell", "the local model"),
    "stand.hoert_immer": ("Ich höre immer zu.", "I listen all the time."), "stand.hoert_weck": ("Ich höre auf {weck} und auf die Sprechtaste.", "I listen for {weck} and the push-to-talk key."),
    "stand.hoert_taste": ("Ich höre nur auf die Sprechtaste.", "I only listen to the push-to-talk key."), "stand.an": ("An sind: {was}.", "Switched on: {was}."),
    "version.satz": ("Ich bin Version {nr}. Neu sind Modelle in 3D, Skizzen, in denen sich nichts mehr überdeckt, und dass ich in meiner eigenen Anleitung nachlese. Fragen Sie ruhig nach.",
                     "I am version {nr}. New are 3D models, sketches where nothing overlaps any more, and that I look things up in my own manual. Feel free to ask."),
    "warum": ("Senden, löschen, anmelden und installieren lässt sich nicht zurücknehmen, darum zeige ich es zuerst.", "Sending, deleting, logging in and installing can't be undone, so I show it first."),
    "warum.immer": ("Solange ich immer zuhöre, warte ich dabei auf Ihr Ja, denn auch ein Video könnte etwas sagen.", "While I listen all the time I wait for your yes, because a video could say something, too."),
    "warum.modell": ("Mit Opus und gehaltener Sprechtaste läuft beim Senden stattdessen ein kurzer Countdown: «Nimm Opus».", "With Opus and the push-to-talk key, sending runs after a short countdown instead: «Use Opus»."),
    "warum.countdown": ("Senden läuft bei Ihnen schon nach einem kurzen Countdown. Löschen, Terminals und Programme starten warten immer auf Ihr Ja.",
                        "Sending already runs after a short countdown. Deleting, terminals and starting programs always wait for your yes."),
    "hilfe.alles": ("Ich bediene Ihren PC: Programme öffnen, Mails entwerfen, im Browser suchen, Dateien ordnen, erklären und zeichnen. Sagen Sie es einfach in Ihren Worten. Ein paar feste Sätze zeige ich Ihnen.",
                    "I run your PC: open programs, draft mails, search the web, sort files, explain and draw. Just say it in your own words. Here are a few fixed phrases."),
    "hilfe.titel": ("Das können Sie sagen", "Things you can say"),
    "hilfe.liste": ("Öffne Spotify|Chrome links und VS Code rechts|Hör immer zu|Persistent-Modus an|Denk mehr nach|Nimm Opus|Ordner-Modus Lineare Algebra|Schau zu: Rechnung ablegen|Merkzettel zeigen|Stopp",
                    "Open Spotify|Chrome left and VS Code right|Always listen|Persistent mode on|Think more|Use Opus|Folder mode Linear Algebra|Watch me: file an invoice|Show my notes|Stop"),
    "hilfe.ohr": ("Ohne Taste zuhören, das geht: «Hör immer zu». Zurück mit «Nur noch auf das Weckwort».", "I can listen without the key: «Always listen». Back with «Only listen for the wake word»."),
    "hilfe.persistent": ("An jedem Auftrag dranbleiben, bis er erledigt ist: «Persistent-Modus an», zurück mit «Persistent-Modus aus».", "Keep at every task until it is done: «Persistent mode on», back with «Persistent mode off»."),
    "hilfe.dauer": ("Für lange Arbeiten: «Langer Auftrag: sortier meine Downloads». Nach einem Halt: «Langer Auftrag weiter».", "For long work: «Long task: sort my downloads». After a pause: «Continue the long task»."),
    "hilfe.ordner": ("Ich lese einen Ordner ganz, etwa die Folien und PDFs einer Vorlesung, und antworte dann nur daraus, mit Datei und Seite. Sagen Sie «Ordner-Modus Lineare Algebra», oder öffnen Sie ihn und sagen Sie «Lies diesen Ordner». Zurück geht es mit «Ordner-Modus aus».",
                     "I read a whole folder, for example the slides and PDFs of a lecture, and then answer only from it, with file and page. Say «Folder mode Linear Algebra», or open it and say «Read this folder». Back with «Folder mode off»."),
    "hilfe.ablauf": ("Sie machen mir etwas einmal vor, zum Beispiel wie Sie eine Rechnung ablegen. Sagen Sie «Schau zu: Rechnung ablegen», tun Sie es wie immer, und sagen Sie am Schluss mit gehaltener Sprechtaste Fertig. Danach genügt «Mach den Ablauf Rechnung ablegen».",
                     "You show me something once, for example how you file an invoice. Say «Watch me: file an invoice», do it as always, and at the end hold the push-to-talk key and say Done. After that, «Run the workflow file an invoice» is enough."),
    "hilfe.gewohnheit": ("Für immer merke ich mir etwas mit «Ab jetzt immer: antworte in einem Satz». Was ich weiss, zeigt «Welche Gewohnheiten hast du».", "I remember something for good with «From now on always answer in one sentence». «Show my habits» lists them."),
    "hilfe.denken": ("Wie gründlich ich denke: «Denk mehr nach», «Denk weniger nach» oder «Effort auf max».", "How hard I think: «Think more», «Think less» or «Set effort to max»."),
    "hilfe.modell": ("Das Modell wechseln: «Nimm Opus», «Nimm Sonnet» oder «Nimm Haiku».", "Switch the model: «Use Opus», «Use Sonnet» or «Use Haiku»."),
    "hilfe.weg": ("Worüber ich denke: «Schalte auf Abo», «Schalte auf API» oder «Schalte auf lokal».", "Where I think: «Use my subscription», «Switch to the API» or «Go local»."),
    "hilfe.konto": ("Das Konto wechseln: «Nimm das Zweitkonto», zurück mit «Zurück aufs private Konto».", "Switch the account: «Use the second account», back with «Switch to my private account»."),
    "hilfe.schnell": ("Schneller antworten, nur mit Opus und doppelt so teuer: «Schnellmodus an».", "Faster answers, Opus only and twice the price: «Fast mode on»."),
    "hilfe.videomodus": ("Damit Bildschirmaufnahmen die Figur zeigen: «Videomodus an», zurück mit «Videomodus aus».", "To show the figure in screen recordings: «Video mode on», back with «Video mode off»."),
    "hilfe.stoppuhr": ("Wie schnell ich bin, zeigt «Stoppuhr an», weg geht sie mit «Stoppuhr aus».", "«Stopwatch on» shows how fast I am, «Stopwatch off» hides it."),
    "hilfe.sprache": ("Die Sprache wechseln: «Auf Englisch umstellen» oder «Auf Deutsch umstellen».", "Change the language: «Switch to German» or «Switch to English»."),
    "hilfe.arbeitsschirm": ("Auf einem bestimmten Bildschirm arbeiten: «Arbeite auf dem linken Bildschirm», zurück mit «Folge der Maus».", "Work on one screen: «Work on the left screen», back with «Follow the mouse»."),
    "hilfe.tafel": ("Die Tafel verschieben: «Tafel unten rechts», «Tafel kleiner» oder «Tafel wo Platz ist».", "Move the board: «Board bottom right», «Make the board smaller» or «Board anywhere»."),
    "hilfe.raum": ("Lassen Sie sich etwas in 3D zeigen, zum Beispiel den Aufbau eines Triebwerks. Steht das Modell, gehen «Dreh es», «Schneid es auf», «Zieh es auseinander», «Setz es zusammen», «Von oben» und, mit dem Namen eines Teils, «Zoom auf die Turbine».",
                   "Ask me to show you something in 3D, for example how a jet engine is built. Once it stands, «Turn it around», «Cut it open», «Take it apart», «Put it back together», «From above» and, with the name of a part, «Zoom in on the turbine» work."),
    "hilfe.zettel": ("Sagen Sie, was ich aufschreiben soll. Dann gehen «Merkzettel zeigen», «Merkzettel weg» und «Merkzettel löschen».", "Tell me what to write down. Then «Show my notes», «Hide my notes» and «Delete my notes» work."),
    "hilfe.zahlwoerter": ("Fenster mit Wörtern wie Payment im Titel sind gesperrt. Frei werden sie mit «Zahlwörter-Sperre aus», Banken und Passwörter bleiben gesperrt.", "Windows with words like Payment in the title are blocked. «Payment-word block off» frees them; banks and passwords stay blocked."),
    "hilfe.schlaf": ("Nicht mehr zuhören: «Schlaf». Die Sprechtaste weckt mich wieder.", "Stop listening: «Go to sleep». The push-to-talk key wakes me again."),
    "hilfe.mikrofon": ("Worüber ich höre, sagt «Welches Mikrofon». Wechseln: «Nimm das neue Mikrofon» oder «Nimm das Standardmikrofon». Gar nicht mehr zuhören: «Schlaf».",
                       "«Which microphone» tells you what I listen through. Switch with «Use the new microphone» or «Use the default microphone». To stop listening: «Go to sleep»."),
    "hilfe.stimme": ("Meine Stimme: «Stimme aus», zurück mit «Stimme an». Nur gerade jetzt: «Sei still».", "My voice: «Voice off», back with «Voice on». Just for now: «Be quiet»."),
    "hilfe.kosten": ("Was es kostet, sagt «Was hat das gekostet», und beim Abo «Wie viel Kontingent habe ich noch».", "«What did that cost» tells you the cost, and with a subscription «How much quota is left»."),
    "hilfe.chat": ("Mit einem Chat aus Claude Code weiss ich, was Sie dort besprochen haben: «Verbinde dich mit dem Chat», zurück mit «Trenn dich vom Chat». Etwas ausrichten: «Sag dem Chat, er soll die Tests laufen lassen».",
                   "With a Claude Code chat I know what you discussed there: «Connect to the chat», back with «Disconnect from the chat». To pass something on: «Tell the chat to run the tests»."),
    "hilfe.speicher": ("Wie viel Platz im Arbeitsspeicher ist, sagt «Wie viel Speicher ist frei».", "«How much memory is free» tells you what is left."),
    "hilfe.schwarm": ("Mehrere Seiten gleichzeitig: «Schwarm: vergleiche die Preise von Monitoren». Umstellen mit «Schwarm mit Sonnet» oder «Schwarm übers Abo», Fenster zu mit «Helfer schliessen».",
                      "Several pages at once: «Swarm: compare the prices of monitors». Change it with «Swarm with Sonnet» or «Swarm via subscription», close the windows with «Close the helpers»."),
    "hilfe.fenster": ("Programme und Fenster: «Öffne Spotify», «Schliess Word», «Chrome links und VS Code rechts» oder «Ordne die Fenster nebeneinander».", "Programs and windows: «Open Spotify», «Close Word», «Chrome left and VS Code right» or «Arrange the windows side by side»."),
    "hilfe.vorlesen": ("Text markieren und «Lies vor» sagen.", "Select text and say «Read this aloud»."),
    "hilfe.wischen": ("Zeichnungen nimmt «Wisch weg» weg.", "«Wipe that away» removes drawings."),
    "hilfe.beenden": ("Anhalten: «Stopp» oder die Pause-Taste. Ganz aus: «Dirigent beenden».", "Halt: «Stop» or the Pause key. Quit: «Morph, quit»."),
    "hilfe.karte": ("Bei einer Karte halten Sie die Sprechtaste und sagen «ja, mach», «nein» oder, was anders sein soll.", "On a card, hold the push-to-talk key and say «send it», «no» or what should be different."),
    "hilfe.taste": ("Eine andere Sprechtaste wählen Sie in PowerShell im Programmordner: uv run dirigent taste.", "Choose another push-to-talk key in PowerShell in the program folder: uv run dirigent hotkey."),
    # -- Gesprochen: Ablauf ----------------------------------------------------------------------------------------------
    "noch_dran": ("Ich arbeite noch am letzten Auftrag, Ihr Satz ist nicht angekommen.",
                  "I'm still working on the last task, your sentence didn't get through."),
    "taste.zu_lang": ("Das waren über 45 Sekunden mit gehaltener Taste. So lange nehme ich nicht als Auftrag, das schützt vor einer "
                      "klemmenden Taste. Bitte in kürzeren Stücken.",
                      "That was over 45 seconds with the key held. I don't take that as a task, it protects against a stuck key. "
                      "Please speak in shorter pieces."),
    "taste.klemmt": ("Die Sprechtaste ist seit 45 Sekunden gedrückt. Was Sie dabei gesagt haben, nehme ich nicht als Auftrag, das "
                     "schützt vor einer klemmenden Taste. Bitte kürzer sprechen. Bis Sie sie loslassen, höre ich nur auf {weck}.",
                     "The push-to-talk key has been down for 45 seconds. I won't take what you said as a task, it protects against "
                     "a stuck key. Please speak shorter. Until you release it, I only listen for {weck}."),
    "taste.noch_vier": ("Noch 5 Sekunden, dann nehme ich es nicht mehr an. Bitte loslassen.",
                        "5 more seconds, then I won't take it. Please let go of the key."),
    "mikrofon.jetzt": ("Ich höre jetzt über {name}.", "I am listening through {name} now."),
    "mikrofon.gefunden": ("Neues Mikrofon: {name}. Mit \"Nimm das neue Mikrofon\" höre ich darüber.", "New microphone: {name}. Say \"use the new microphone\" and I listen through it."),
    "mikrofon.welches": ("Ich höre über {name}.", "I am listening through {name}."),
    "mikrofon.standard": ("Windows nimmt als Standard {name}.", "The Windows default is {name}."),
    "mikrofon.auch": ("Auch da: {namen}.", "Also there: {namen}."),
    "mikrofon.nicht_gefunden": ("Dieses Mikrofon finde ich nicht. Da sind: {namen}.", "I cannot find that microphone. There are: {namen}."),
    "mikrofon.keines": ("Ich laufe gerade ohne Mikrofon.", "I am running without a microphone."),
    "mikrofon.warte": ("Kein Mikrofon da. Stecken Sie eines an, dann geht es von selbst los.", "No microphone. Plug one in and I start by myself."),
    "mikrofon.geht_nicht": ("Das Mikrofon {name} lässt sich gerade nicht öffnen.", "The microphone {name} does not open right now."),
    "mikrofon.neu": ("Das Mikrofon liefert nichts mehr. Ich starte die Aufnahme neu.",
                     "The microphone stopped sending sound. I'm restarting the recording."),
    "angehalten": ("Angehalten.", "Stopped."),
    "stopp.maus": ("Sie haben die Maus, ich halte an.", "You have the mouse, I'm stopping."),
    "maus.brauche": ("Ich brauche kurz die Maus.", "I need the mouse for a moment."),
    "stopp.grund": ("Ich habe angehalten: {grund}.", "I stopped: {grund}."),
    "programmfehler": ("Da ist ein Programmfehler passiert ({name}), ich habe angehalten und höre wieder zu.",
                       "A program error happened ({name}). I stopped and I'm listening again."),
    "beenden": ("Ich beende mich.", "Shutting down."),
    "fenster_gesperrt": ("Dieses Fenster ist gesperrt.", "This window is blocked."),
    "keine_markierung": ("Ich finde keine Markierung.", "I can't find any selected text."),
    "markierung.frage": ("Was ist das?", "What is this?"),
    "erledigt": ("Erledigt.", "Done."),
    "kein_ergebnis": ("Kein Ergebnis.", "No result."),
    # -- Feste Befehle ---------------------------------------------------------------------------------------------------
    "kosten.satz": ("Der letzte Auftrag über die API kostete etwa {cent} Cent, heute zusammen {tag} Dollar.",
                    "The last task over the API cost about {cent} cents, {tag} dollars today in total."),
    "kosten.abo": ("Gerade läuft alles über das Abo, das zählt zum Kontingent.",
                   "Right now everything runs on the subscription, which counts toward its usage limits."),
    "kosten.lokal": ("Gerade läuft alles lokal, das ist gratis.", "Right now everything runs locally, which is free."),
    # Was das Abo noch hergibt (abo.kontingent_satz). Der Stand ist immer der vom letzten Auftrag: Andere Geräte verbrauchen auch, ohne dass er es erfährt
    "kontingent.unbekannt": ("Den Stand kenne ich erst nach dem nächsten Auftrag über das Abo.", "I'll only know that after the next task on the subscription."),
    "kontingent.satz": ("Stand nach dem letzten Auftrag: {teile}.", "As of the last task: {teile}."),
    "kontingent.five_hour": ("{n} Prozent vom 5-Stunden-Fenster verbraucht{neu}", "{n} percent of the 5-hour window used{neu}"),
    "kontingent.seven_day": ("{n} Prozent von der Woche verbraucht{neu}", "{n} percent of the week used{neu}"),
    "kontingent.five_hour.erneuert": ("das 5-Stunden-Fenster ist seither erneuert", "the 5-hour window has renewed since"), "kontingent.seven_day.erneuert": ("die Woche ist seither erneuert", "the week has renewed since"),
    "kontingent.neu": (" (neu ab {wann})", " (renews {wann})"), "kontingent.leer": ("Das Kontingent ist aufgebraucht{neu}.", "Your quota is used up{neu}."),
    "kontingent.ohne_zahl": ("Es ist noch Kontingent da. Wie viel, meldet das Abo gerade nicht.", "There is quota left. The subscription does not say how much right now."),
    "kontingent.uhr": ("{uhr} Uhr", "at {uhr}"), "kontingent.tag": ("{tag} {uhr} Uhr", "on {tag} at {uhr}"),
    "kontingent.tage": ("Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag", "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"),
    "schnell.an": ("Schneller Modus an, das kostet mit Opus doppelt.", "Fast mode on, that costs double with Opus."),
    "schnell.aus": ("Schneller Modus aus.", "Fast mode off."),
    "modell": ("Ab jetzt denke ich mit {name}.", "From now on I think with {name}."),
    "modell.fable": (" Das ist experimentell und kostet doppelt so viel wie Opus.", " That is experimental and costs twice as much as Opus."),
    "denken.gruendlich": ("Ab jetzt denke ich gründlich, das dauert länger.", "From now on I think harder, that takes longer."),
    "denken.schnell": ("Ab jetzt denke ich schnell.", "From now on I think fast."),
    "denken.mittel": ("Ab jetzt denke ich mittel, Stufe zwei von fünf.", "From now on I think at medium, level two of five."),
    "denken.extra": ("Ab jetzt denke ich extra gründlich, Stufe vier von fünf. Das dauert und braucht mehr Kontingent.", "From now on I think extra hard, level four of five. That takes time and more of your quota."),
    "denken.max": ("Ab jetzt denke ich mit voller Kraft. Das dauert lange und braucht viel Kontingent.", "From now on I think at full power. That is slow and uses a lot of your quota."),
    "denken.oben": ("Mehr geht nicht, ich denke schon mit voller Kraft.", "That is the most I can do, I already think at full power."),
    "denken.unten": ("Weniger geht nicht, ich denke schon so schnell wie möglich.", "I already think as fast as I can."),
    "denken.nicht_lokal": (" Das gilt für API und Abo, das lokale Modell kennt es nicht.",
                           " That applies to the API and the subscription, the local model doesn't know it."),
    "konto.zweit": ("Ab jetzt mit dem {name}.", "From now on with the {name}."),
    "konto.privat": ("Ab jetzt mit Ihrem privaten Konto.", "From now on with your private account."),
    "konto.privat_name": ("private Konto", "private account"),
    "konto.schluessel_fehlt": ("Für das {name} fehlt der API-Schlüssel. Die Anleitung steht im Fenster.",
                               "The API key for the {name} is missing. The instructions are in the window."),
    "konto.anmelden": ("Für das {name} muss Claude Code einmal angemeldet werden. Die Anleitung steht im Fenster.",
                       "For the {name}, Claude Code has to be logged in once. The instructions are in the window."),
    "weg.api_fehlt.abo": ("Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim Abo.",
                          "The API key is missing. The instructions are in the window. I'm staying on the subscription."),
    "weg.api_fehlt.lokal": ("Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim lokalen Modell.",
                            "The API key is missing. The instructions are in the window. I'm staying on the local model."),
    "weg.api_fehlt.sonst": ("Für die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ich bleibe beim bisherigen Weg.",
                            "The API key is missing. The instructions are in the window. I'm staying on the current path."),
    "weg.zweit_abmeldet": ("Das {name} ist in Claude Code noch nicht angemeldet. Die Anleitung steht im Fenster.",
                           "The {name} is not logged in to Claude Code yet. The instructions are in the window."),
    "weg.claude_fehlt": ("Für das Abo fehlt Claude Code auf diesem PC. Die Anleitung steht im Fenster. Ich bleibe bei der API.",
                         "Claude Code is missing on this PC for the subscription. The instructions are in the window. "
                         "I'm staying on the API."),
    "weg.abo": ("Ab jetzt über das Abo, das zählt zum Kontingent.",
                "From now on through the subscription, that counts toward its usage limits."),
    "weg.api": ("Ab jetzt über die API mit Guthaben.", "From now on through the API, using credits."),
    "weg.lokal": ("Ab jetzt mit dem lokalen Modell, gratis und langsamer.", "From now on with the local model, free and slower."),
    "ohr.immer": ("Ab jetzt höre ich immer zu, jeder Satz ist ein Auftrag. Der Rand leuchtet magenta. Zurück mit: nur noch auf {weck}.",
                  "From now on I listen all the time, every sentence is a task. The edge glows magenta. "
                  "Back with: only listen for {weck}."),
    "ohr.weckwort": ("Ab jetzt höre ich nur noch auf {weck}.", "From now on I only listen for {weck}."),
    "video.geht_nicht": ("Der Videomodus geht gerade nicht: Die Figur hat nicht geantwortet. Er bleibt aus.",
                         "Video mode doesn't work right now: the figure didn't answer. It stays off."),
    "video.an": ("Videomodus an. Aufnahmen wie OBS zeigen jetzt die Figur; bei jedem Bildschirmfoto für Claude blinzelt sie kurz.",
                 "Video mode on. Recordings like OBS now show the figure; it blinks briefly for every screenshot for Claude."),
    "video.stumm": (" Ab jetzt bin ich stumm, die Sprechblase zeigt alles. Videomodus aus bringt die Stimme zurück.",
                    " From now on I'm muted, the speech bubble shows everything. Video mode off brings my voice back."),
    "video.aus": ("Videomodus aus.", "Video mode off."),
    "video.aus_offen": ("Videomodus aus. Die Figur hat es noch nicht bestätigt, Bilder mache ich bis dahin nur mit ihrer Bestätigung.",
                        "Video mode off. The figure hasn't confirmed it yet; until it does, I only take screenshots with its "
                        "confirmation."),
    "uhr.an": ("Stoppuhr an. Sie läuft vom Ende Ihres Satzes bis zu meiner ersten Aktion.",
               "Stopwatch on. It runs from the end of your sentence to my first action."),
    "uhr.aus": ("Stoppuhr aus.", "Stopwatch off."),
    "uhr.titel": ("Satzende bis erste Aktion", "End of sentence to first action"),
    "uhr.median": ("Median {wert} aus {n} Aufträgen", "Median {wert} of {n} tasks"),
    "schirm.links": ("Ab jetzt arbeite ich auf dem linken Bildschirm.", "From now on I work on the left screen."),
    "schirm.rechts": ("Ab jetzt arbeite ich auf dem rechten Bildschirm.", "From now on I work on the right screen."),
    "schirm.haupt": ("Ab jetzt arbeite ich auf dem Hauptbildschirm.", "From now on I work on the main screen."),
    "schirm.maus": ("Ab jetzt arbeite ich auf dem Bildschirm, auf dem die Maus ist.", "From now on I work on the screen where the mouse is."),
    "anordnen.fertig": ("{links} links, {rechts} rechts.", "{links} on the left, {rechts} on the right."),
    "anordnen.weg": ("{name} finde ich nicht, ich gebe den Auftrag an Claude.", "I can't find {name}, I'm handing the task to Claude."),
    "fest.geschlossen": ("{name} ist zu.", "{name} is closed."),
    "blase.gewischt": ("Weggewischt", "Wiped"),
    "zettel.aus": ("Merkzettel ausgeblendet. «Zettel zeigen» holt ihn zurück, «Zettel löschen» legt ihn weg.", "Notes hidden. «Show notes» brings them back, «delete my notes» removes them."),
    "zettel.weg": ("Der Merkzettel ist weg. «Hol den Zettel zurück» bringt ihn wieder.", "The note is gone. «Bring back my note» restores it."),
    "zettel.weg_alle": ("Alle {n} Merkzettel sind weg. «Hol den Zettel zurück» bringt sie einzeln wieder.", "All {n} notes are gone. «Bring back my note» restores them one by one."),
    "stress.start": ("Stresstest. Frei sind {frei} von {ganz} GB. Das dauert ein paar Minuten und kostet nichts.", "Stress test. {frei} of {ganz} GB are free. This takes a few minutes and costs nothing."),
    "stress.hoeren": ("Sätze erkennen", "Recognizing sentences"), "stress.buehne": ("Tafeln zeichnen", "Drawing boards"), "stress.helfer": ("Helferfenster", "Helper windows"), "stress.lokal": ("Lokales Modell", "Local model"),
    "stress.zeile": ("{name}, {n} Mal: Morph vorher {vorher} GB, nachher {nachher} GB, am wenigsten frei {frei} GB.", "{name}, {n} times: Morph before {vorher} GB, after {nachher} GB, lowest free memory {frei} GB."),
    "stress.vram": ("Grafikkarte frei: {vorher}, dann {nachher} GB.", "GPU free: {vorher}, then {nachher} GB."),
    "stress.knapp": ("Abgebrochen, weil der Speicher knapp wurde.", "Stopped because memory was getting low."),
    "stress.ging_nicht": ("Ging hier nicht: {grund}", "Did not work here: {grund}"),
    "stress.waechst": ("Wächst weiter, zuletzt um {mb} MB: Das kann ein Leck sein.", "Keeps growing, {mb} MB at the end: this may be a leak."),
    "stress.gut": ("Fertig, nichts wächst weiter. Zahlen in stresstest.json im Datenordner.", "Done, nothing keeps growing. Numbers in stresstest.json in the data folder."),
    "stress.schlecht": ("Fertig, etwas war auffällig (siehe oben). Zahlen in stresstest.json im Datenordner.", "Done, something stood out (see above). Numbers in stresstest.json in the data folder."),
    "ordner.an": ("Ordner-Modus: Ich lese «{name}» und antworte ab jetzt nur noch daraus.", "Folder mode: I'm reading «{name}» and will answer only from it."),
    "ordner.gelesen": ("«{name}» ist gelesen: {dateien} Dateien, {seiten} Seiten.", "I've read «{name}»: {dateien} files, {seiten} pages."),
    "ordner.leer": ("In «{name}» finde ich keine Dateien, die ich lesen kann.", "I can't find any files in «{name}» that I can read."),
    "ordner.aus": ("Ordner-Modus ist aus.", "Folder mode is off."), "ordner.war_aus": ("Der Ordner-Modus war nicht an.", "Folder mode was not on."),
    "ordner.stand": ("Der Ordner-Modus ist an, mit «{name}».", "Folder mode is on, with «{name}»."),
    "ordner.welcher": ("Welchen Ordner? Sagen Sie «Ordner-Modus» und den Namen.", "Which folder? Say «folder mode» and its name."),
    "ordner.nicht_gefunden": ("Einen Ordner «{name}» finde ich nicht. Öffnen Sie ihn im Explorer und sagen Sie «Lies diesen Ordner».", "I can't find a folder «{name}». Open it in Explorer and say «read this folder»."),
    "ordner.mehrere": ("Es gibt mehrere: {namen}. Sagen Sie den übergeordneten Ordner dazu.", "There are several: {namen}. Add the name of the parent folder."),
    "ordner.lokal": ("Der Ordner-Modus geht nur mit Claude, nicht mit dem lokalen Modell.", "Folder mode only works with Claude, not with the local model."),
    "ablauf.schau": ("Ich schaue zu. Machen Sie «{name}» vor. Was wichtig ist, sagen Sie mit gehaltener Sprechtaste dazu, und am Schluss ebenso «Fertig».", "I'm watching. Show me «{name}». Hold the push-to-talk key to tell me what matters, and to say «done» at the end."),
    "ablauf.fertig_wie": ("Zum Aufhören die Sprechtaste halten, oder «{weck}, fertig» sagen.", "To finish, hold the push-to-talk key, or say «{weck}, done»."),
    "ablauf.schild": ("Ich schaue zu: {name} · {n} Schritte · «Fertig» oder «Abbrechen»", "Watching: {name} · {n} steps · «Done» or «Cancel»"),
    "ablauf.notiert": ("Notiert.", "Noted."), "ablauf.verstehe": ("Ich gehe es kurz durch.", "Let me go through it."),
    "ablauf.verworfen": ("Verworfen, ich habe nichts gelernt.", "Discarded, I learned nothing."), "ablauf.leer": ("Ich habe nichts gesehen, das ich lernen könnte.", "I didn't see anything I could learn."),
    "ablauf.tafel": ("Gelernt: {name}", "Learned: {name}"), "ablauf.tafel_kurz": ("Gelernt (… = gekürzt): {name}", "Learned (… = shortened): {name}"),
    "ablauf.wie_heisst": ("Wie soll der Ablauf heissen? Sagen Sie «Schau zu» und den Namen.", "What should it be called? Say «watch me» and the name."),
    "ablauf.verlauf": ("(hat den Ablauf «{name}» vorgemacht)", "(showed me the workflow «{name}»)"),
    "ablauf.liste": ("Gelernt habe ich {n}: {namen}.", "I have learned {n}: {namen}."), "ablauf.keine": ("Noch keine. Sagen Sie «Schau zu» und einen Namen, dann machen Sie es mir vor.", "None yet. Say «watch me» and a name, then show me."),
    "ablauf.weg": ("Den Ablauf «{name}» habe ich vergessen. «Hol den Ablauf {name} zurück» bringt ihn wieder.", "I forgot the workflow «{name}». «Bring back the workflow {name}» restores it."),
    "ablauf.zurueck": ("Der Ablauf «{name}» ist wieder da.", "The workflow «{name}» is back."), "ablauf.unbekannt": ("Einen Ablauf «{name}» kenne ich nicht.", "I don't know a workflow «{name}»."),
    "ablauf.nichts_getan": ("Ich habe zuletzt nichts getan, das ich mir merken könnte.", "I haven't done anything lately that I could remember."),
    "ablauf.lokal": ("Abläufe gehen nur mit Claude, nicht mit dem lokalen Modell.", "Workflows only work with Claude, not with the local model."),
    "plan.senden": ("in {programm} an «{ziel}» senden, höchstens {mal} Mal", "send to «{ziel}» in {programm}, {mal} at most"),
    "plan.loeschen": ("im Ordner «{ziel}» Dateien löschen, die erst nach Ihrem Ja entstehen, höchstens {mal}", "delete files in the folder «{ziel}» that are created after your yes, {mal} at most"),
    "plan.darf": ("Nach Ihrem Ja geht ohne Karte nur: {liste}. Für alles andere kommt wie immer die Karte.", "After your yes, only this goes without a card: {liste}. Anything else shows the card as always."),
    "plan.darf_nichts": ("Vor jedem Senden und Löschen kommt wie immer die Karte.", "Before anything is sent or deleted, the card appears as always."),
    "plan.stimmt": ("Passt es, halten Sie die Sprechtaste und sagen «Mach». Sonst sagen Sie, was anders sein soll.", "If that's right, hold the push-to-talk key and say «do it». Otherwise tell me what to change."),
    "plan.tafel": ("Plan: {name}", "Plan: {name}"), "plan.tafel_rest": ("Alles andere: mit Karte", "Anything else: with a card"),
    "plan.tafel_nichts": ("Senden und Löschen: immer mit Karte", "Sending and deleting: always with a card"),
    "plan.taste": ("Dafür brauche ich die Sprechtaste: halten und «Mach» sagen.", "I need the push-to-talk key for that: hold it and say «do it»."),
    "plan.nochmals": ("Das kam, bevor der Plan fertig war. Passt er, sagen Sie bitte nochmals «Mach».", "That came before the plan was ready. If it's right, please say «do it» again."),
    "plan.verworfen": ("Gut, dann lasse ich den Ablauf.", "All right, I'll leave the workflow."),
    "plan.getan": ("Ohne Karte erledigt: {liste}.", "Done without a card: {liste}."), "plan.getan_nichts": ("Ohne Karte habe ich nichts gesendet oder gelöscht.", "I sent or deleted nothing without a card."),
    "plan.getan.senden": ("an «{ziel}» in {programm} gesendet: {n}", "sent to «{ziel}» in {programm}: {n}"), "plan.getan.loeschen": ("aus «{ziel}» gelöscht: {n}", "deleted from «{ziel}»: {n}"),
    "plan.getan_karten": ("Mit Karte bestätigt haben Sie {n}.", "You approved {n} by card."),
    "gewohnheit.dazu": ("Das merke ich mir für immer.", "I'll remember that for good."), "gewohnheit.voll": ("Mehr kann ich mir nicht merken, zuerst etwas vergessen.", "I can't remember more, forget something first."),
    "gewohnheit.liste": ("Das habe ich mir für immer gemerkt: {liste}", "This is what I remember for good: {liste}"), "gewohnheit.keine": ("Noch nichts. Sagen Sie «Ab jetzt immer» und was ich anders machen soll.", "Nothing yet. Say «from now on always» and what I should do."),
    "gewohnheit.weg": ("Vergessen: {was}", "Forgotten: {was}"), "gewohnheit.unklar": ("Welche? Sagen Sie «Vergiss die Gewohnheit» und die Nummer.", "Which one? Say «forget the habit» and its number."),
    "persistent.schild": ("bleibt dran · Anlauf {nr}", "keeps going · round {nr}"),
    "persistent.an": ("Persistent-Modus ist an. Was Sie mit der Sprechtaste sagen oder tippen, mache ich, bis es erledigt ist, ohne Grenze für Zeit und Kosten. Senden und Löschen zeige ich weiterhin zuerst, wo Windows mir den Knopf nennt. Zuhören ohne Taste ist etwas anderes, das heisst «Hör immer zu».",
                      "Persistent mode is on. Whatever you say with push-to-talk or type, I keep at until it is done, with no limit on time or cost. Sending and deleting I still show you first, wherever Windows tells me what a button does. Listening without the key is a different setting: «always listen»."),
    "persistent.aus": ("Persistent-Modus ist aus.", "Persistent mode is off."),
    "persistent.aus_jetzt": ("Für den laufenden Auftrag ist er aus. Ganz aus geht mit gehaltener Sprechtaste, getippt oder im Menü.",
                             "It's off for the running task. To turn it off for good, hold the push-to-talk key, type it or use the menu."),
    "persistent.lokal": ("Mit dem lokalen Modell gilt er nicht.", "It does not apply to the local model."),
    "persistent.start": ("Persistent-Modus ist an: Aufträge laufen ohne Grenze für Zeit und Kosten, bis sie erledigt sind. «Persistent-Modus aus» beendet das.", "Persistent mode is on: tasks run with no limit on time or cost until they are done. «Persistent mode off» ends that."),
    "persistent.kontingent": ("Das Kontingent ist leer. Ich warte und versuche es alle {min} Minuten.", "Your quota is used up. I'm waiting and will try every {min} minutes."),
    "persistent.menue": ("Persistent-Modus", "Persistent mode"), "persistent.menue_an": ("An (bleibt dran, ohne Zeit- und Kostengrenze je Auftrag)", "On (keeps going, no time or cost limit per task)"),
    "persistent.menue_aus": ("Aus", "Off"), "persistent.stand": ("Persistent-Modus an", "Persistent mode on"),
    "speicher.knapp": ("Der Arbeitsspeicher wird knapp, noch {frei} GB frei. Ich gebe her, was ich gerade nicht brauche.", "Memory is getting low, {frei} GB left. I'm letting go of what I don't need right now."),
    "speicher.voll": ("Der Arbeitsspeicher ist fast voll, noch {frei} GB. Bitte schliessen Sie ein paar Programme; Helfer halte ich an.", "Memory is almost full, {frei} GB left. Please close a few programs; I'm stopping helpers."),
    "speicher.ram": ("{frei} von {ganz} GB Arbeitsspeicher sind frei.", "{frei} of {ganz} GB of memory are free."),
    # Verbinden mit einem Claude-Chat (chat.py). chat.f.*: warum es nicht ging
    "chat.an": ("Verbunden mit «{titel}». Ich kenne jetzt den Verlauf und lese ihn bei jeder Frage neu.", "Connected to «{titel}». I know the conversation now and read it again for every question."),
    "chat.aus": ("Vom Chat getrennt.", "Disconnected from the chat."), "chat.war_aus": ("Ich bin mit keinem Chat verbunden.", "I am not connected to any chat."),
    "chat.stand": ("Ich bin mit «{titel}» verbunden.", "I am connected to «{titel}»."),
    "chat.braucht_abo": ("Mit einem Chat verbinden kann ich mich nur über Claude Code. Sagen Sie «Schalte auf Abo».", "I can only connect to a chat through Claude Code. Say «use my subscription»."),
    "chat.kein_claude": ("Dafür brauche ich Claude Code auf diesem PC, und ich finde es nicht.", "I need Claude Code on this PC for that, and I can't find it."),
    "chat.welcher": ("Welcher Chat? {liste}", "Which chat? {liste}"),
    "chat.liste": ("Offen sind: {liste}", "Open right now: {liste}"), "chat.liste_alt": ("Offen ist keiner. Zuletzt waren es: {liste}", "None is open. The latest were: {liste}"),
    "chat.keiner": ("Ich finde auf diesem PC keinen Chat von Claude Code.", "I can't find any Claude Code chat on this PC."),
    "chat.keiner_offen": ("Es läuft gerade kein Chat von Claude Code, dem ich etwas sagen kann.", "No Claude Code chat is running that I could talk to."),
    "chat.unbekannt": ("Einen Chat «{name}» finde ich nicht. Fragen Sie «Welche Chats sind offen?».", "I can't find a chat «{name}». Ask «which chats are open?»."),
    "chat.keiner_gewaehlt": ("Gut, keinen.", "All right, none."),
    "chat.offen": ("ist offen", "is open"), "chat.arbeitet": ("arbeitet gerade", "is working"), "chat.wartet": ("wartet auf Sie", "is waiting for you"),
    "chat.vor_minuten": ("vor {n} Minuten", "{n} minutes ago"), "chat.vor_stunden": ("vor {n} Stunden", "{n} hours ago"), "chat.vor_tagen": ("vor {n} Tagen", "{n} days ago"),
    "chat.was": ("Was soll ich dem Chat sagen? Sagen Sie es im selben Satz.", "What should I tell the chat? Say it in the same sentence."),
    "chat.sende": ("An «{titel}» …", "To «{titel}» …"), "chat.gesendet": ("Gesendet.", "Sent."),
    "chat.antwortet": ("«{titel}» antwortet:", "«{titel}» replies:"), "chat.mehr": ("Der Rest steht im Chat.", "The rest is in the chat."),
    "chat.keine_antwort": ("Der Chat hat noch nicht geantwortet. Seine Antwort steht dann dort.", "The chat has not replied yet. Its reply will be there."),
    "chat.viele": ("Es warten schon mehrere Nachrichten auf Antwort. Bitte einen Moment.", "Several messages are still waiting for a reply. One moment, please."),
    "chat.zu": ("«{titel}» läuft gerade nicht, darum kann ich ihm nichts sagen.", "«{titel}» is not running right now, so I can't tell it anything."),
    "chat.nachricht.sag": ("Vom Nutzer, gesprochen über Morph: {text}", "From the user, spoken through Morph: {text}"),
    "chat.nachricht.frag": ("Frage vom Nutzer, gesprochen über Morph: {text} (Bitte kurz antworten, Morph liest die Antwort vor.)",
                            "Question from the user, spoken through Morph: {text} (Please reply briefly, Morph reads your reply aloud.)"),
    "chat.f.laeuft_nicht": ("Dieser Chat läuft gerade nicht.", "This chat is not running right now."),
    "chat.f.anders": ("Der Bote wollte etwas anderes schicken als gesagt. Bitte sehen Sie im Chat nach.", "The messenger tried to send something else than you said. Please check the chat."),
    "chat.f.abgelehnt": ("Der Chat hat die Nachricht nicht angenommen.", "The chat did not accept the message."),
    "chat.f.nichts": ("Die Nachricht ging nicht hinaus.", "The message was not sent."),
    "chat.f.ausgestiegen": ("Claude Code ist beim Senden ausgestiegen.", "Claude Code quit while sending."),
    "chat.f.zeit": ("Das Senden dauerte zu lange. Ob die Nachricht ankam, sehen Sie im Chat.", "Sending took too long. Check the chat to see whether the message arrived."),
    "chat.f.alt": ("Dafür ist das Claude Code auf diesem PC zu alt. Führen Sie im Terminal claude update aus.", "The Claude Code on this PC is too old for that. Run claude update in a terminal."),
    "chat.f.alt_warum": ("Mit der alten Fassung gälten meine Sicherheitsregeln nicht.", "With the old version my safety rules would not apply."),
    "chat.f.weg": ("Diesen Chat gibt es nicht mehr. Sagen Sie «Trenn dich vom Chat».", "This chat no longer exists. Say «disconnect from the chat»."),
    "chat.f.lang": ("Dieser Chat ist zu lang für mein Modell. Sagen Sie «Trenn dich vom Chat» oder kürzen Sie ihn dort mit /compact.", "This chat is too long for my model. Say «disconnect from the chat» or shorten it there with /compact."),
    "chat.schild_hoert": ("{name} hört zu", "{name} listens"), "chat.an_chat": ("An den Chat.", "To the chat."), "chat.selbst": ("Der Chat hört nicht mehr zu, das mache ich selbst.", "The chat has stopped listening, so I'll do that myself."), "chat.hoert_nicht": ("Der Chat hört gerade nicht zu.", "The chat is not listening right now."),
    "chat.voll": ("Der Chat kommt nicht nach. Bitte einen Moment.", "The chat can't keep up. One moment, please."),
    "chat.karte.verbinden": ("Chat verbinden", "Connect a chat"), "chat.karte.bild": ("Bildschirmfoto an den Chat", "Screenshot to the chat"), "chat.karte.auftrag": ("Auftrag aus dem Chat", "Task from the chat"),
    "chat.karte.erklaerung": ("Dieser Chat möchte durch mich sprechen, Ihre Sätze mit der Sprechtaste hören und Merkzettel schreiben. Bei Bildschirmfotos und Aufträgen frage ich jedes Mal.",
                              "This chat wants to speak through me, hear what you say with push-to-talk and write notes. For screenshots and tasks I ask every time."),
    "speicher.vram": ("Auf der Grafikkarte {frei} von {ganz} GB.", "On the GPU {frei} of {ganz} GB."),
    "speicher.ich": ("Ich brauche {gb} GB.", "I use {gb} GB."),
    "speicher.unbekannt": ("Wie viel Speicher frei ist, kann ich hier nicht messen.", "I can't measure free memory here."),
    "speicher.helfer": ("Für Helfer ist im Arbeitsspeicher gerade kein Platz. Schliessen Sie ein paar Programme oder Browser-Tabs, dann geht es.", "There is no room in memory for helpers right now. Close a few programs or browser tabs, then it works."),
    "speicher.helfer_weg": ("Angehalten, weil der Arbeitsspeicher voll wurde.", "Stopped because memory was running out."),
    "speicher.lokal": ("Das lokale Modell {modell} hat im Speicher gerade keinen Platz. Schliessen Sie Programme, oder nehmen Sie qwen2.5vl:3b.", "The local model {modell} does not fit into memory right now. Close some programs, or use qwen2.5vl:3b."),
    "tafel.steht": ("Die Tafel steht {ort}.", "The board is {ort}."),
    "tafel.naechste": ("Die nächste Tafel kommt {ort}.", "The next board goes {ort}."),
    "tafel.frei": ("Die nächste Tafel kommt dorthin, wo Platz ist.", "The next board goes where there is room."),
    "tafel.mass": ("So gross bleibt die Tafel.", "The board stays that size."),
    "tafel.mass_naechste": ("Die nächste Tafel bekommt diese Grösse.", "The next board gets that size."),
    "tafel.oben_links": ("oben links", "at the top left"), "tafel.oben": ("oben", "at the top"), "tafel.oben_rechts": ("oben rechts", "at the top right"),
    "tafel.links": ("links", "on the left"), "tafel.mitte": ("in der Mitte", "in the middle"), "tafel.rechts": ("rechts", "on the right"),
    "tafel.unten_links": ("unten links", "at the bottom left"), "tafel.unten": ("unten", "at the bottom"), "tafel.unten_rechts": ("unten rechts", "at the bottom right"),
    "zettel.an": ("Hier ist Ihr Merkzettel.", "Here are your notes."),
    "zettel.keiner": ("Sie haben keinen Merkzettel.", "You have no notes."),
    "dauer.los": ("Ich bleibe dran, bis es erledigt ist. Bewegen Sie die Maus, warte ich kurz.", "I'll stay on it until it's done. If you move the mouse, I wait a moment."),
    "dauer.weiter": ("Ich mache dort weiter, wo ich war.", "Picking up where I left off."),
    "dauer.was": ("Was soll ich lange machen? Sagen Sie «Langer Auftrag» und dann, was am Ende da sein soll.", "What should I work on? Say «long task» and then what should be done at the end."),
    "dauer.lokal": ("Lange Aufträge gehen nur mit Claude, nicht mit dem lokalen Modell.", "Long tasks only work with Claude, not with the local model."),
    "dauer.keiner": ("Es gibt keinen angehaltenen langen Auftrag.", "There is no paused long task."),
    "dauer.angehalten": ("Angehalten. Mit «langer Auftrag weiter» mache ich weiter.", "Paused. Say «continue the long task» and I'll go on."),
    "dauer.stelle": ("Ich komme nicht weiter, {n} Durchgänge brachten nichts Neues.", "I'm stuck, {n} rounds brought nothing new."),
    "dauer.zeit": ("Die Zeit für einen langen Auftrag ist um, {n} Minuten.", "Time is up for a long task, {n} minutes."),
    "dauer.kosten": ("Die Kostengrenze für einen langen Auftrag ist erreicht, {n} Dollar.", "The cost limit for a long task is reached, {n} dollars."),
    "dauer.durchgaenge": ("Nach {n} Durchgängen ist Schluss.", "I stop after {n} rounds."),
    "dauer.offen": ("Offen sind noch {n} Schritte.", "{n} steps are still open."),
    "dauer.offen_eins": ("Offen ist noch ein Schritt.", "One step is still open."),
    "dauer.weiter_geht": ("Mit «langer Auftrag weiter» mache ich weiter.", "Say «continue the long task» and I'll go on."),
    "dauer.auf_ja": ("Mir fehlt noch Ihre Freigabe. Ich zeige sie in {min} Minuten nochmals.", "I still need your approval. I'll show it again in {min} minutes."),
    "dauer.wartet": ("{n} Sachen warten noch auf Sie, sie stehen auf dem Merkzettel.", "{n} things are waiting for you, they are on your note."),
    "dauer.wartet_eins": ("Auf Sie wartet noch: {was}.", "Waiting for you: {was}."),
    "video.start": ("Videomodus an: Ich bin stumm, die Sprechblase zeigt alles. Videomodus aus bringt die Stimme zurück.",
                    "Video mode is on: I'm muted, the speech bubble shows everything. Video mode off brings my voice back."),
    "sprache.en": ("Ab jetzt spreche ich Englisch.", "From now on I speak English."),
    "sprache.de": ("Ab jetzt spreche ich Deutsch.", "From now on I speak German."),
    # -- Schwarm (aus dem Hauptprogramm) --------------------------------------------------------------------------------
    "schwarm.was": ("Was sollen die Helfer tun? Zum Beispiel: Schwarm, vergleiche die Preise für einen Monitor bei Digitec und Galaxus.",
                    "What should the helpers do? For example: Swarm, compare the prices of a monitor on two shopping sites."),
    "schwarm.keine_fenster": ("Es sind keine Helferfenster offen.", "No helper windows are open."),
    "schwarm.fenster_zu": ("Die Helferfenster sind zu.", "The helper windows are closed."),
    "schwarm.kein_schluessel": ("Für den Schwarm über die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Ohne Schlüssel geht: "
                                "Schwarm übers Abo.",
                                "The API key for the swarm is missing. The instructions are in the window. Without a key: "
                                "swarm via subscription."),
    "schwarm.weg.claude_fehlt": ("Für den Schwarm übers Abo fehlt Claude Code auf diesem PC. Die Helfer bleiben, wo sie waren.",
                                 "Claude Code is missing on this PC for a swarm via subscription. The helpers stay where they were."),
    "schwarm.weg.api_fehlt": ("Für den Schwarm über die API fehlt der Schlüssel. Die Anleitung steht im Fenster. Die Helfer bleiben, "
                              "wo sie waren.",
                              "The API key for the swarm is missing. The instructions are in the window. The helpers stay where "
                              "they were."),
    "schwarm.weg.gemini_paket": ("Für Gemini fehlt das Paket am PC. Die Anleitung steht im Fenster.",
                                 "The Gemini package is missing on this PC. The instructions are in the window."),
    "schwarm.weg.gemini_schluessel": ("Für Gemini fehlt der Schlüssel. Die Anleitung steht im Fenster.",
                                      "The Gemini key is missing. The instructions are in the window."),
    "schwarm.weg.api": ("Ab jetzt denken die Helfer über die API, das kostet Guthaben.",
                        "From now on the helpers think through the API, that costs credits."),
    "schwarm.weg.abo": ("Ab jetzt denken die Helfer über Ihr Abo. Jeder startet Claude Code, das dauert etwas länger.",
                        "From now on the helpers think through your subscription. Each one starts Claude Code, that takes a bit "
                        "longer."),
    "schwarm.weg.gemini": ("Ab jetzt denken die Helfer mit Gemini, das kostet Gemini-Guthaben.",
                           "From now on the helpers think with Gemini, that costs Gemini credits."),
    "schwarm.modell": ("Ab jetzt denken die Helfer mit {name}.", "From now on the helpers think with {name}."),
    "schwarm.modell_deckel": (" Je Helfer höchstens {betrag}, das reicht für {reicht} Runden.",
                              " At most {betrag} per helper, that's enough for {reicht} rounds."),
    "zahlwoerter.an": ("Zahlwörter-Sperre an. Fenster mit Wörtern wie Payment, Checkout oder Bezahlen im Titel sind wieder gesperrt.",
                       "Payment-word block on. Windows with words like Payment, Checkout or Pay in the title are blocked again."),
    "zahlwoerter.aus": ("Zahlwörter-Sperre aus. Fenster mit Wörtern wie Payment im Titel sind frei; Banken, Zahlungsdienste und Felder "
                        "für Karten, Konten und Passwörter bleiben gesperrt.",
                        "Payment-word block off. Windows with words like Payment in the title are allowed; banks, payment services "
                        "and fields for cards, accounts and passwords stay blocked."),
    "nur_taste.einstellung": ("Das stelle ich nur mit gehaltener Sprechtaste um, getippt oder im Menü, nicht über {weck}.",
                              "I only change that with the push-to-talk key held, typed, or in the menu, not through {weck}."),
    "nur_taste.dauer": ("Einen langen Auftrag starte ich nur mit gehaltener Sprechtaste oder getippt, nicht über {weck}.",
                        "I only start a long task with the push-to-talk key held or typed, not through {weck}."),
    "nur_taste.schliessen": ("Fenster schliesse ich nur mit gehaltener Sprechtaste oder getippt, nicht über {weck}.",
                             "I only close windows with the push-to-talk key held or typed, not through {weck}."),
    "nur_taste.chat": ("Das mit dem Chat geht nur mit gehaltener Sprechtaste oder getippt, nicht über {weck}.",
                       "Connecting to a chat or talking to it only works with push-to-talk or typed, not with {weck}."),
    "nur_taste.beenden": ("Alles beenden geht nur mit gehaltener Sprechtaste, getippt oder im Menü, nicht über {weck}.",
                          "Quitting everything only works with the push-to-talk key held, typed, or in the menu, not through {weck}."),
    "claude.api": ("Achtung, Claude hat auf die bezahlte API umgestellt. Ab dem nächsten Auftrag kostet es Guthaben.",
                   "Heads-up: Claude switched to the paid API. From the next task on it uses credits."),
    "claude.api_kurz": ("Claude hat auf die bezahlte API umgestellt", "Claude switched to the paid API"),
    "claude.umgestellt": ("Claude stellt um: {satz}", "Claude is changing a setting: {satz}"),
    "zahlwoerter.nur_taste": ("Die Zahlwörter-Sperre schalte ich nur mit gehaltener Sprechtaste, getippt oder im Menü aus.",
                              "I only switch off the payment-word block with the push-to-talk key held, typed, or in the menu."),
    # -- Schwarm (schwarm.py, schwarm_cli.py): deutsch geschrieben, übersetzt mit uebersetze -----------------------------
    "betrag.cent": ("{n} Cent", "{n} cents"),
    "betrag.dollar": ("{n} Dollar", "{n} dollars"),
    "betrag.unter": ("unter 1 Cent", "under 1 cent"),
    "runden.alle": ("alle {n}", "all {n}"),
    "runden.etwa": ("etwa {n}", "about {n}"),
    "schwarm.start_abo": ("Der Schwarm startet mit bis zu {n} Helfern über Ihr Abo, das zählt zum Kontingent und kostet kein Guthaben. "
                          "Jeder Helfer startet Claude Code, das dauert ein paar Sekunden.",
                          "The swarm starts with up to {n} helpers through your subscription, that counts toward its usage limits "
                          "and costs no credits. Each helper starts Claude Code, that takes a few seconds."),
    "schwarm.start_abo_mit": ("Der Schwarm startet mit bis zu {n} Helfern mit {name} über Ihr Abo, das zählt zum Kontingent und kostet "
                              "kein Guthaben. Jeder Helfer startet Claude Code, das dauert ein paar Sekunden.",
                              "The swarm starts with up to {n} helpers with {name} through your subscription, that counts toward its "
                              "usage limits and costs no credits. Each helper starts Claude Code, that takes a few seconds."),
    "schwarm.start_gemini": ("Der Schwarm startet mit bis zu {n} Helfern über die Gemini-API, das kostet Guthaben, geschätzt höchstens "
                             "{max}.",
                             "The swarm starts with up to {n} helpers through the Gemini API, that costs credits, an estimated {max} "
                             "at most."),
    "schwarm.start_api": ("Der Schwarm startet mit bis zu {n} Helfern über die API, das kostet Guthaben: geschätzt {geschaetzt}, "
                          "höchstens {max}, je Helfer {betrag} für {reicht} Runden.",
                          "The swarm starts with up to {n} helpers through the API, that costs credits: an estimated {geschaetzt}, "
                          "at most {max}, {betrag} per helper for {reicht} rounds."),
    "schwarm.start_api_mit": ("Der Schwarm startet mit bis zu {n} Helfern mit {name} über die API, das kostet Guthaben: geschätzt "
                              "{geschaetzt}, höchstens {max}, je Helfer {betrag} für {reicht} Runden.",
                              "The swarm starts with up to {n} helpers with {name} through the API, that costs credits: an estimated "
                              "{geschaetzt}, at most {max}, {betrag} per helper for {reicht} rounds."),
    "schwarm.start_api_knapp": ("Der Schwarm startet mit bis zu {n} Helfern über die API, das kostet Guthaben: geschätzt {geschaetzt}, "
                                "höchstens {max}. Ihre Kostengrenze je {je} lässt jedem Helfer nur {betrag}, das reicht für {reicht} "
                                "Runden.",
                                "The swarm starts with up to {n} helpers through the API, that costs credits: an estimated "
                                "{geschaetzt}, at most {max}. Your cost limit per {je} leaves each helper only {betrag}, that's enough "
                                "for {reicht} rounds."),
    "schwarm.start_api_mit_knapp": ("Der Schwarm startet mit bis zu {n} Helfern mit {name} über die API, das kostet Guthaben: geschätzt "
                                    "{geschaetzt}, höchstens {max}. Ihre Kostengrenze je {je} lässt jedem Helfer nur {betrag}, das "
                                    "reicht für {reicht} Runden.",
                                    "The swarm starts with up to {n} helpers with {name} through the API, that costs credits: an "
                                    "estimated {geschaetzt}, at most {max}. Your cost limit per {je} leaves each helper only {betrag}, "
                                    "that's enough for {reicht} rounds."),
    "schwarm.zu_knapp": ("Ihre Kostengrenze je {je} lässt {n} Helfern mit {name} nicht einmal eine Runde, es sind noch {betrag} frei. "
                         "Weniger Helfer, Haiku oder eine höhere Grenze unter [kosten] in einstellungen.toml.",
                         "Your cost limit per {je} doesn't leave {n} helpers with {name} even one round, {betrag} is left. Fewer "
                         "helpers, Haiku, or a higher limit under [kosten] in einstellungen.toml."),
    "helfer.budget": ("Helfer {nr} hat sein Budget von {betrag} nach {runden} Runden aufgebraucht.",
                      "Helper {nr} used up its budget of {betrag} after {runden} rounds."),
    "helfer.grenze": ("Helfer {nr} hielt nach {runden} Runden an Ihrer Kostengrenze je {je} an.",
                      "Helper {nr} stopped after {runden} rounds at your cost limit per {je}."),
    "helfer.runden": ("Helfer {nr} kam in {runden} Runden nicht ans Ziel.", "Helper {nr} didn't finish in {runden} rounds."),
    "helfer.zeit": ("Helfer {nr} kam in der Zeitgrenze nicht ans Ziel.", "Helper {nr} didn't finish within the time limit."),
    "helfer.aktionen": ("Helfer {nr} hielt nach zu vielen Aktionen an.", "Helper {nr} stopped after too many actions."),
    "helfer.text": ("Helfer {nr}: {text}", "Helper {nr}: {text}"),
    "helfer.name": ("Helfer {nr}", "Helper {nr}"),
    "schwarm.nicht_ans_ziel": ("Die Helfer sind nicht ans Ziel gekommen.", "The helpers didn't reach the goal."),
    "schwarm.nicht_ans_ziel_grund": ("Die Helfer sind nicht ans Ziel gekommen: {grund}", "The helpers didn't reach the goal: {grund}"),
    "schwarm.keine_antwort": ("keine Antwort", "no answer"),
    "schwarm.angehalten": ("Schwarm angehalten, die Helferfenster sind zu.", "Swarm stopped, the helper windows are closed."),
    "schwarm.agy": ("Antigravity kann ich für Helfer noch nicht einsetzen: Ich kann ihm meine Browser-Werkzeuge nicht nur für eine "
                    "Sitzung geben und seine eigenen Werkzeuge nicht sicher abschalten. Nehmen Sie API, Abo oder Gemini.",
                    "I can't use Antigravity for helpers yet: I can't give it my browser tools for one session only, and I can't "
                    "safely switch off its own tools. Use the API, the subscription or Gemini."),
    "schwarm.abo_fehlt": ("Für den Schwarm übers Abo fehlt Claude Code auf diesem PC. Ich bleibe bei der API, wenn Sie 'Schwarm über "
                          "die API' sagen.",
                          "Claude Code is missing on this PC for a swarm via subscription. I'll use the API if you say 'swarm over "
                          "the API'."),
    "schwarm.gemini_modell": ("Für den Schwarm mit Gemini fehlt das Modell: in einstellungen.toml unter [schwarm] gemini_modell "
                              "eintragen.",
                              "The model for a swarm with Gemini is missing: set gemini_modell under [schwarm] in einstellungen.toml."),
    "schwarm.gemini_nicht": ("Gemini ist hier nicht eingerichtet.", "Gemini isn't set up here."),
    "schwarm.gemini_paket": ("Für Gemini fehlt das Paket am PC. Einmal: uv sync --extra gemini.",
                             "The Gemini package is missing on this PC. Once: uv sync --extra gemini."),
    "schwarm.gemini_start": ("Gemini lässt sich nicht starten: {grund}. Schlüssel: uv run dirigent schluessel gemini.",
                             "Gemini can't be started: {grund}. Key: uv run dirigent schluessel gemini."),
    "schwarm.gemini_lehnt": ("Das lehnt Gemini ab.", "Gemini declines that."),
    "schwarm.playwright": ("Für den Schwarm fehlt Playwright am PC. Einmal: uv sync, dann uv run playwright install chromium.",
                           "Playwright is missing on this PC for the swarm. Once: uv sync, then uv run playwright install chromium."),
    "schwarm.chromium": ("Chromium fehlt am PC. Einmal: uv run playwright install chromium.",
                         "Chromium is missing on this PC. Once: uv run playwright install chromium."),
    "schwarm.browser": ("Das Browserfenster ging nicht auf: {grund}", "The browser window didn't open: {grund}"),
    "schwarm.api_schluessel": ("Für den Schwarm über die API fehlt der Schlüssel: uv run dirigent schluessel anthropic.",
                               "The API key for the swarm is missing: uv run dirigent schluessel anthropic."),
    "schwarm.zu_lang": ("Die Antwort wurde zu lang, abgebrochen.", "The answer got too long, stopped."),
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
    # -- Freigabe (Karte) ------------------------------------------------------------------------------------------------
    "karte.hinweis": ("Zweimal kurz {taste} tippen: abschicken. Escape: verwerfen. Oder {taste} halten und «abschicken» sagen.",
                      "Tap {taste} twice: send. Escape: discard. Or hold {taste} and say «send»."),
    "karte.bereit": ("Entwurf bereit: {aktion}. Zweimal {taste} tippen schickt ab, Escape verwirft.",
                     "Draft ready: {aktion}. Tap {taste} twice to send, Escape discards."),
    "karte.verworfen": ("Verworfen.", "Discarded."),
    "karte.halten": ("Dafür {taste} halten, oder zweimal kurz tippen.", "For that, hold {taste}, or tap it twice."),
    "karte.nicht_verstanden": ("Nicht verstanden. Zweimal {taste} tippen schickt ab, Escape verwirft.",
                               "I didn't catch that. Tap {taste} twice to send, Escape discards."),
    "karte.fast": ("Zum Abschicken «ja, mach» sagen, oder zweimal {taste} tippen.", "To send it, say «send it», or tap {taste} twice."),
    "karte.ich_warte": ("Ich warte.", "I'll wait."),
    "karte.verfallen": ("Entwurf verfallen.", "Draft expired."),
    "karte.wird_ausgefuehrt": ("wird ausgeführt: {aktion}", "running: {aktion}"),
    "karte.taste_bricht_ab": ("Escape oder Sprechtaste bricht ab", "Escape or push-to-talk cancels"),
    "karte.abgebrochen": ("Abgebrochen.", "Cancelled."),
    "karte.countdown": ("wird ausgeführt in {s} s: {aktion}", "runs in {s} s: {aktion}"),
    "karte.hoert_zu": ("Ich warte, Sie sprechen gerade", "I am waiting, you are speaking"),
    "karte.countdown_hinweis": ("Escape, Sprechtaste, «nein» oder «warte» hält an", "Escape, push-to-talk, «no» or «wait» stops it"),
    "karte.sprechtaste": ("die Sprechtaste", "the push-to-talk key"),
    # Was auf der Karte als Aktion steht (werkzeuge._tor); übersetzt mit uebersetze
    "aktion.klick": ("Klick", "Click"),
    "aktion.tippen": ("Tippen", "Typing"),
    "aktion.taste": ("Taste", "Key"),
    "aktion.maus": ("Maus", "Mouse"),
    "aktion.rollen": ("Rollen", "Scrolling"),
    "aktion.ziehen": ("Ziehen", "Dragging"),
    "aktion.ablegen": ("Ablegen", "Dropping"),
    "aktion.oeffnen": ("Öffnen", "Opening"),
    "aktion.seite": ("Seite öffnen", "Opening a page"),
    "aktion.fenster": ("Fenster", "Window"),
    "aktion.anordnen": ("Anordnen", "Arranging"),
    "aktion.bild": ("Bild einfügen", "Pasting a picture"),
    "aktion.bild_inhalt": ("Bild {b} x {h} Pixel mit Strg+V", "Picture {b} x {h} pixels with Ctrl+V"),
    # Gründe des Pförtners auf der Karte (pfoertner.py); übersetzt mit uebersetze
    "grund.zusatztaste": ("Klick mit Zusatztaste {taste}", "Click with modifier key {taste}"),
    "grund.verschiebt": ("verschiebt Dateien", "moves files"),
    "grund.startet": ("startet {was}", "starts {was}"),
    "grund.chat_klick": ("Klick nach dem Tippen in einem Chat, Windows nennt den Knopf nicht: könnte senden",
                         "Click after typing in a chat, Windows doesn't name the button: it might send"),
    "grund.enter_wo": ("Windows sagt nicht, wo Enter landet", "Windows doesn't say where Enter goes"),
    "grund.enter_feld": ("Enter im Feld '{feld}' sendet vermutlich", "Enter in the field '{feld}' probably sends"),
    "grund.enter_programm": ("Enter in {programm} sendet oder führt aus", "Enter in {programm} sends or runs something"),
    "grund.enter_explorer": ("Enter im Explorer kann ein Programm starten", "Enter in Explorer can start a program"),
    "grund.tab_text": ("Tab im Text wechselt das Feld", "Tab in the text moves to another field"),
    "grund.feld_unbekannt": ("Windows sagt nicht, in welches Feld der Text geht", "Windows doesn't say which field the text goes to"),
    "grund.tab_folge": ("Tab in einer Tastenfolge wechselt das Feld", "Tab in a key sequence moves to another field"),
    "grund.kuerzel": ("Tastenkürzel {kuerzel} ({was})", "Shortcut {kuerzel} ({was})"),
    "grund.loescht": ("löscht Dateien", "deletes files"),
    "grund.alt_f4": ("Alt+F4 auf dem Desktop öffnet Herunterfahren", "Alt+F4 on the desktop opens Shut down"),
    "grund.kuerzel_terminal": ("Tastenkürzel {kuerzel} im Terminal", "Shortcut {kuerzel} in the terminal"),
    "grund.strg_enter": ("Strg+Enter sendet oft", "Ctrl+Enter often sends"),
    "grund.was_liegt": ("Windows sagt nicht, was hier liegt", "Windows doesn't say what is here"),
    "grund.knopf": ("Knopf '{name}' ({wort})", "Button '{name}' ({wort})"),
    "grund.knopf_chat": ("Knopf ohne lesbaren Namen in einem Chat-Programm", "Button without a readable name in a chat program"),
    "grund.lange_adresse": ("lange Adresse, darin könnten Daten stecken", "long address, it might contain data"),
    "grund.adresse_zusaetze": ("{host} mit Zusätzen in der Adresse, darin könnten Daten stecken",
                               "{host} with extras in the address, they might contain data"),
    # -- Ende eines Auftrags (hirn, abo, lokal) -----------------------------------------------------------------------
    "hirn.abgelehnt": ("Das lehnt Claude ab.", "Claude declines that."),
    "hirn.zu_lang": ("Die Antwort wurde zu lang, ich habe abgebrochen.", "The answer got too long, I stopped."),
    "hirn.runden": ("Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens {max} Runden haben darf. Sagen Sie mir, wie "
                    "es weitergehen soll.",
                    "I stopped after {runden} rounds, because a task may have at most {max} rounds. Tell me how to go on."),
    "hirn.runden_lokal": ("Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens so viele Runden haben darf. Sagen Sie "
                          "mir, wie es weitergehen soll.",
                          "I stopped after {runden} rounds, because a task may have at most that many rounds. Tell me how to go on."),
    "hirn.grenze": ("Ich habe {wann}, weil die Kostengrenze je {je} erreicht ist: {ist} von {max} Dollar.",
                    "I {wann}, because the cost limit per {je} is reached: {ist} of {max} dollars."),
    "hirn.grenze_sonst": ("Ich habe {wann}, weil {grund}.", "I {wann}, because {grund}."),
    "hirn.wann_runden": ("nach {runden} Runden aufgehört", "stopped after {runden} rounds"),
    "hirn.wann_nie": ("gar nicht erst angefangen", "didn't even start"),
    "je.auftrag": ("Auftrag", "task"),
    "je.tag": ("Tag", "day"),
    "je.monat": ("Monat", "month"),
    "hirn.kein_schluessel": ("Für die API fehlt der Schlüssel. Einmal: uv run dirigent schluessel anthropic.",
                             "The API key is missing. Once: uv run dirigent schluessel anthropic."),
    "hirn.video": ("Der Videomodus ist aus, weil die Figur sich nicht rechtzeitig für das Bild ausblendete. Bitte nochmals.",
                   "Video mode is off, because the figure didn't hide in time for the screenshot. Please try again."),
    "hirn.schluessel_falsch": ("Der API-Schlüssel wird nicht angenommen. Neu eingeben: Dirigent ausschalten, dann im Menü "
                               "Einrichten oder in PowerShell uv run dirigent einrichten api.",
                               "The API key is not accepted. To enter it again: switch Dirigent off, then use Set up in the tray menu, "
                               "or uv run dirigent setup api in PowerShell."),
    "lokal.aus": ("Ollama läuft nicht. Installieren: winget install Ollama.Ollama, dann: ollama pull {modell}",
                  "Ollama is not running. Install it: winget install Ollama.Ollama, then: ollama pull {modell}"),
    "lokal.modell_fehlt": ("Das Modell fehlt. In PowerShell: ollama pull {modell}", "The model is missing. In PowerShell: ollama pull {modell}"),
    "lokal.fehler": ("Ollama meldet Fehler {code}: {text}", "Ollama reports error {code}: {text}"),
    "lokal.langsam": ("Das lokale Modell {modell} antwortet zu langsam, über {s} Sekunden. Vermutlich passt es nicht ganz in die "
                      "Grafikkarte. Kleiner: ollama pull qwen2.5vl:3b, und in einstellungen.toml lokal_modell auf qwen2.5vl:3b.",
                      "The local model {modell} answers too slowly, over {s} seconds. It probably does not fit into the GPU. Smaller: "
                      "ollama pull qwen2.5vl:3b, and set lokal_modell to qwen2.5vl:3b in einstellungen.toml."),
    "lokal.json": ("Das lokale Modell hat zweimal kein gültiges JSON geliefert.", "The local model returned invalid JSON twice."),
    "hirn.modell_verboten": ("Dieser Schlüssel darf das Modell nicht benutzen.", "This key may not use the model."),
    "hirn.bremst": ("Claude bremst gerade, bitte gleich nochmals.", "Claude is rate limiting right now, please try again in a moment."),
    "hirn.ueberlastet": ("Claude ist gerade überlastet. Sagen Sie gleich «nochmal».", "Claude is overloaded right now. Say «again» in a moment."),
    "hirn.netz": ("Ich erreiche Claude nicht, ist das Internet da?", "I can't reach Claude. Is the internet connection up?"),
    "hirn.kein_guthaben": ("Auf dem Claude-Konto ist kein Guthaben.", "There are no credits on the Claude account."),
    "hirn.abgelehnt_grund": ("Claude hat die Anfrage abgelehnt, der Grund steht im Protokoll.",
                             "Claude rejected the request, the reason is in the log."),
    "hirn.programmfehler": ("Programmfehler: {name}. Details im Protokoll.", "Program error: {name}. Details in the log."),
    "abo.programmfehler": ("Auf dem Abo-Weg ist ein Programmfehler passiert ({name}), ich habe angehalten. Details im Protokoll.",
                           "A program error happened on the subscription path ({name}). I stopped. Details in the log."),
    "abo.fehlt": ("Claude Code ist auf diesem PC nicht installiert.", "Claude Code is not installed on this PC."),
    "abo.start": ("Claude Code liess sich nicht starten ({name}).", "Claude Code could not be started ({name})."),
    "abo.aktionen": ("Ich habe nach {n} Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es "
                     "weitergehen soll.",
                     "I stopped after {n} actions, because a task may have at most that many. Tell me how to go on."),
    "abo.zeit": ("Ich habe nach {dauer} aufgehört, weil ein Auftrag auf dem Abo nicht länger dauern darf. Ihre Bedenkzeit bei Karten "
                 "zählt nicht mit.",
                 "I stopped after {dauer}, because a task on the subscription may not take longer. Your time on draft cards "
                 "doesn't count."),
    "abo.minuten": ("{n} Minuten", "{n} minutes"),
    "abo.sekunden": ("{n} Sekunden", "{n} seconds"),
    "abo.mcp": ("Claude Code hat meine Werkzeuge nicht erreicht, darum habe ich nichts getan. Bitte den Auftrag nochmals geben.",
                "Claude Code didn't reach my tools, so I did nothing. Please give the task again."),
    "abo.zweit_abgemeldet": ("Claude Code ist mit dem {name} nicht angemeldet.", "Claude Code is not logged in with the {name}."),
    "abo.abgemeldet": ("Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen.",
                       "Claude Code is not logged in. Start claude in a terminal and choose /login."),
    "abo.abbruch": ("Claude Code brach ab, ohne fertig zu werden: {grund}", "Claude Code stopped without finishing: {grund}"),
    "abo.ohne_meldung": ("ohne Meldung", "no message"),
    "abo.schritte": ("Ich habe aufgehört, weil Claude Code zu viele Schritte gebraucht hat.",
                     "I stopped, because Claude Code needed too many steps."),
    "abo.kontingent": ("Das Abo-Kontingent ist gerade aufgebraucht. Warten Sie, oder sagen Sie «Schalte auf API», das kostet Guthaben.",
                       "The subscription's usage limit is used up right now. Wait, or say «Switch to the API», which costs credits."),
    "abo.konto_abgemeldet": ("Claude Code ist mit diesem Konto nicht angemeldet: {grund}",
                             "Claude Code is not logged in with this account: {grund}"),
    "abo.meldet": ("Claude Code meldet: {grund}", "Claude Code reports: {grund}"),
    "abo.ohne_text": ("Fehler ohne Text", "error without text"),
    "lokal.json": ("Das lokale Modell hat zweimal kein gültiges JSON geliefert.", "The local model returned invalid JSON twice."),
    "lokal.langsam": ("Das lokale Modell {modell} antwortet zu langsam, über {s} Sekunden. Vermutlich passt es nicht ganz in die "
                      "Grafikkarte. Kleiner: ollama pull qwen2.5vl:3b, und in einstellungen.toml lokal_modell auf qwen2.5vl:3b.",
                      "The local model {modell} answers too slowly, over {s} seconds. It probably doesn't fit into the graphics "
                      "card. Smaller: ollama pull qwen2.5vl:3b, and set lokal_modell to qwen2.5vl:3b in einstellungen.toml."),
    "lokal.modell_fehlt": ("Das Modell fehlt. In PowerShell: ollama pull {modell}", "The model is missing. In PowerShell: ollama pull {modell}"),
    # -- Programme öffnen (apps.py) ---------------------------------------------------------------------------------------
    "apps.nicht_gefunden": ("'{name}' nicht gefunden. Ähnlich: {aehnlich}. Sonst über das Startmenü.",
                            "'{name}' not found. Similar: {aehnlich}. Otherwise use the Start menu."),
    "apps.nichts": ("nichts", "nothing"),
    "apps.oeffnet": ("{name} wird geöffnet", "Opening {name}"),
    # -- Tasten (windows.NAMEN) ------------------------------------------------------------------------------------------
    "taste.rshift": ("rechte Umschalttaste", "right Shift key"),
    "taste.rctrl": ("rechte Strg-Taste", "right Ctrl key"),
    "taste.ralt": ("Alt Gr", "AltGr key"),
    "taste.insert": ("Einfg", "Insert key"),
    "taste.scrolllock": ("Rollen", "Scroll Lock key"),
    "taste.pause": ("Pause", "Pause key"),
    # -- App (Taskleiste, Menü) ------------------------------------------------------------------------------------------
    "app.laeuft": ("Läuft: ", "Running: "),
    "app.aus_beim_start": ("Aus, beim Start: ", "Off, on start: "),
    "app.privates_konto": ("privates Konto", "private account"),
    "app.hoert_immer": ("hört immer zu", "always listening"),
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
    "menue.zahlwoerter_an": ("Sperre an (Payment, Checkout ... gesperrt)", "Block on (Payment, Checkout ... blocked)"),
    "menue.zahlwoerter_aus": ("Sperre aus (Banken und Kartenfelder bleiben gesperrt)", "Block off (banks and card fields stay blocked)"),
    "menue.modell": ("Modell", "Model"),
    "menue.fable": ("Fable (experimentell)", "Fable (experimental)"),
    "menue.weg": ("Weg", "Path"),
    "menue.konto": ("Konto", "Account"),
    "menue.zuhoeren": ("Zuhören", "Listening"),
    "menue.video": ("Video", "Video"),
    "menue.bildschirm": ("Bildschirm", "Screen"),
    "menue.schirm_maus": ("Wo die Maus ist", "Where the mouse is"),
    "menue.schirm_links": ("Linker Bildschirm", "Left screen"),
    "menue.schirm_rechts": ("Rechter Bildschirm", "Right screen"),
    "menue.schirm_haupt": ("Hauptbildschirm", "Main screen"),
    "app.schirm.links": ("arbeitet links", "works on the left screen"),
    "app.schirm.rechts": ("arbeitet rechts", "works on the right screen"),
    "app.schirm.haupt": ("arbeitet auf dem Hauptbildschirm", "works on the main screen"),
    "app.schirm.nummer": ("arbeitet auf Bildschirm {nr}", "works on screen {nr}"),
    "menue.api": ("API (Guthaben)", "API (credits)"),
    "menue.abo": ("Abo (Claude Code)", "Subscription (Claude Code)"),
    "menue.lokal": ("Lokal (Ollama)", "Local (Ollama)"),
    "menue.privat": ("Privat", "Private"),
    "menue.zweitkonto": ("Zweitkonto", "Second account"),
    "menue.immer": ("Immer (jeder Satz ist ein Auftrag)", "Always (every sentence is a task)"),
    "menue.weckwort": ("Nur auf das Weckwort", "Only the wake word"),
    "menue.video_an": ("Videomodus an (Figur in OBS sichtbar)", "Video mode on (figure visible in OBS)"),
    "menue.starten": ("Starten", "Start"),
    "menue.notstopp": ("Anhalten (Notstopp)", "Stop (emergency stop)"),
    "menue.neu_starten": ("Neu starten", "Restart"),
    "menue.ausschalten": ("Ausschalten", "Switch off"),
    "menue.eintippen": ("Eintippen …", "Type a task …"),
    "menue.protokoll": ("Protokoll zeigen", "Show log"),
    "menue.bericht": ("Bericht (letzte 3 Aufträge)", "Report (last 3 tasks)"),
    "menue.debug": ("Debug-Modus", "Debug mode"),
    "menue.holen": ("Neue Fassung holen", "Get new version"),
    "menue.autostart": ("Mit Windows starten", "Start with Windows"),
    "menue.beenden": ("Beenden", "Quit"),
    "app.eintippen_frage": ("Auftrag oder 'abschicken' / 'verwerfen':", "Task, or 'send' / 'discard':"),
    "app.laeuft_nicht": ("Er läuft nicht. Zuerst: Starten.", "It isn't running. First: Start."),
    "app.abgestuerzt": ("Dirigent abgestürzt", "Dirigent crashed"),
    "app.zustand.ruht": ("Dirigent: bereit", "Dirigent: ready"),
    "app.zustand.denkt": ("Dirigent: arbeitet", "Dirigent: working"),
    "app.zustand.karte": ("Dirigent: wartet auf Freigabe", "Dirigent: waiting for approval"),
    "app.zustand.fehler": ("Dirigent: Fehler", "Dirigent: error"),
    "app.zustand.gestoppt": ("Dirigent: angehalten", "Dirigent: stopped"),
    "app.zustand.aus": ("Dirigent: aus", "Dirigent: off"),
    "app.zustand.hoert": ("Dirigent: hört zu", "Dirigent: listening"),
    "menue.einrichten": ("Einrichten …", "Set up …"),
    # -- Sätze anderer Module, die in der Konsole stehen (über uebersetze) ----------------------------------------------
    "ohr.gpu": ("{modell} auf der Grafikkarte", "{modell} on the GPU"),
    "ohr.cpu": ("{modell} auf dem Prozessor", "{modell} on the CPU"),
    "ohr.laedt": ("Lade das Sprachmodell herunter (etwa {gb} GB, nur beim ersten Mal, das kann einige Minuten dauern) ...",
                  "Downloading speech model (about {gb} GB, first time only, this can take several minutes) ..."),
    "ohr.gpu_nicht_bereit": ("Grafikkarte nicht bereit ({grund}), nehme den Prozessor", "GPU not ready ({grund}), using the CPU"),
    "ohr.gpu_geht_nicht": ("Grafikkarte geht nicht ({grund}), nehme den Prozessor", "The GPU does not work ({grund}), using the CPU"),
    "ohr.stille": ("Taste {dauer} s gehalten, aber das Mikrofon lieferte nur Stille (Spitze {spitze}). Ist das Headset an, und dürfen "
                   "Desktop-Apps ans Mikrofon (Windows-Einstellungen, Datenschutz und Sicherheit, Mikrofon)? "
                   "Prüfen: uv run dirigent pruefen mikrofon",
                   "Key held for {dauer} s, but the microphone delivered only silence (peak {spitze}). Is the headset on, and may "
                   "desktop apps use the microphone (Windows settings, Privacy & security, Microphone)? "
                   "Check: uv run dirigent check mic"),
    "mund.windows_stimme": ("Windows-Stimme (Notlösung)", "Windows voice (fallback)"),
    "mund.lade": ("Lade {datei} ...", "Downloading {datei} ..."),
    # -- Konsole: Start, Prüfleiter, Unterbefehle, Bericht, App-Protokoll (nur über T, siehe NUR_T) -----------------------
    # Die Protokolldatei bleibt deutsch; was Nutzer in der Konsole und im Protokollfenster der App lesen, folgt [ohr] sprache.
    "kon.art.fertig": ("fertig", "done"),
    "kon.art.fehler": ("fehler", "error"),
    "kon.art.grenze": ("grenze", "limit"),
    "kon.art.abgelehnt": ("abgelehnt", "refused"),
    "kon.art.gestoppt": ("gestoppt", "stopped"),
    "kon.nur_schluessel": ("Nur {namen}. (google: Stimme, gemini: Schwarm mit Gemini)", "Only {namen}. (google: voice, gemini: swarm with Gemini)"),
    "kon.schluessel_eingeben": ("{name}-Schlüssel einfügen (er wird nicht angezeigt) und Enter: ",
                                "Paste the {name} key (it is not shown) and press Enter: "),
    "kon.kein_schluessel_form": ("Das sieht nicht nach einem Schlüssel aus. Nichts gespeichert.", "That does not look like a key. Nothing was saved."),
    "kon.gespeichert": ("Gespeichert im Windows-Tresor unter 'dirigent/{name}'. Löschen: uv run python -c \"import keyring; "
                        "keyring.delete_password('dirigent','{name}')\"",
                        "Saved in the Windows Credential Manager as 'dirigent/{name}'. To remove it: uv run python -c \"import keyring; "
                        "keyring.delete_password('dirigent','{name}')\""),
    "kon.anleitung": ("Kein Anthropic-API-Schlüssel. Einmal: uv run dirigent schluessel anthropic",
                      "No Anthropic API key. Once: uv run dirigent key anthropic"),
    "kon.start_ohne_schluessel": ("Kein API-Schlüssel. Entweder einmal: uv run dirigent schluessel anthropic\nOder ohne Schlüssel mit "
                                  "Claude Code und Ihrem Abo: in einstellungen.toml unter [gehirn] weg = \"abo\" eintragen (Claude Code "
                                  "installiert und angemeldet).",
                                  "No API key. Either once: uv run dirigent key anthropic\nOr without a key, with Claude Code and your own "
                                  "Claude account: uv run dirigent setup claude-code (sets weg = \"abo\" under [gehirn]; Claude Code installed "
                                  "and logged in)."),
    "kon.ohne_api": ("Ohne API-Schlüssel, Weg {weg}. Die API und der Schwarm über die API brauchen ihn: uv run dirigent schluessel anthropic",
                     "No API key, path {weg}. The API and the swarm over the API need one: uv run dirigent key anthropic"),
    "kon.taste_geht_nicht": ("Sprechtaste '{taste}' geht nicht. Neu wählen: uv run dirigent taste",
                             "Push-to-talk key '{taste}' does not work. Choose another: uv run dirigent hotkey"),
    "kon.konto_schluessel": ("  Für das {name} fehlt der API-Schlüssel: uv run dirigent schluessel {zweit}",
                             "  The API key for the {name} is missing: uv run dirigent key {zweit}"),
    "kon.konto_anmelden": ("  {name} für Claude Code einmal anmelden: $env:CLAUDE_CONFIG_DIR=\"$HOME\\.claude-{zweit}\"; claude  (dann /login)",
                           "  Log in the {name} for Claude Code once: $env:CLAUDE_CONFIG_DIR=\"$HOME\\.claude-{zweit}\"; claude  (then /login)"),
    "kon.claude_fehlt": ("  Claude Code fehlt. Einmal in PowerShell: irm https://claude.ai/install.ps1 | iex, dann claude starten und anmelden.",
                         "  Claude Code is missing. Once in PowerShell: irm https://claude.ai/install.ps1 | iex, then start claude and log in."),
    "kon.schwarm_ohne": ("  (ohne Schlüssel: 'Schwarm übers Abo')", "  (without a key: 'Swarm via subscription')"),
    "kon.schwarm_ergebnis": ("  [schwarm {art}, {n} Helfer, {s} s, {usd} USD]", "  [swarm {art}, {n} helpers, {s} s, {usd} USD]"),
    "kon.gemini_paket": ("  Einmal: {befehl}, dann uv run dirigent schluessel gemini", "  Once: {befehl}, then uv run dirigent key gemini"),
    "kon.gemini_schluessel": ("  Einmal: uv run dirigent schluessel gemini  (Schlüssel aus Google AI Studio)",
                              "  Once: uv run dirigent key gemini  (key from Google AI Studio)"),
    "kon.tabelle_fehlt": ("  In einstellungen.toml fehlt [{tabelle}]; die Wahl gilt bis zum Neustart.",
                          "  einstellungen.toml has no [{tabelle}]; the choice holds until the next start."),
    "kon.fest": ("  [fest] {satz}", "  [command] {satz}"),
    "kon.fest_claude": ("  [fest] {text} Claude übernimmt.", "  [command] {text} Claude takes over."),
    "kon.ergebnis": ("  [{art}, {runden} Runden, {s} s, {rest}] {text}", "  [{art}, {runden} rounds, {s} s, {rest}] {text}"),
    "kon.tokens": ("{k}k Tokens rein, {aus} raus", "{k}k tokens in, {aus} out"),
    "kon.abo_gegenwert": ("Abo{konto}, Gegenwert {usd} USD", "subscription{konto}, equivalent {usd} USD"),
    "kon.lokal_gratis": ("lokal, gratis", "local, free"),
    "kon.fehler_zeile": ("  [fehler] {satz}", "  [error] {satz}"),
    "kon.markierung": ("> {text}  [mit Ihrer Markierung]", "> {text}  [with your marking]"),
    "kon.video_aus": ("  Videomodus aus: Die Bühne hat das Ausblenden vor einem Bildschirmfoto nicht bestätigt ({grund}).",
                      "  Video mode off: the overlay did not confirm hiding itself before a screenshot ({grund})."),
    "kon.beende": ("  [fest] Ich beende mich.", "  [command] Quitting."),
    "kon.beende_alles": ("  [fest] Ich beende mich und die App.", "  [command] Quitting, the tray app too."),
    "kon.fehler": ("Fehler: {fehler}", "Error: {fehler}"),
    "kon.admin": ("Bitte nicht als Administrator starten.", "Please do not run it as administrator."),
    "kon.bereit_tippen": ("Bereit. Aufträge eintippen, leer beendet.", "Ready. Type tasks; an empty line quits."),
    "kon.immer_modus": (" und auf jeden Satz (Modus immer, 'Nur noch auf {weck}' schaltet zurück)",
                        " and to every sentence (mode 'always'; 'Only listen for {weck}' switches back)"),
    "kon.immer_weck": (" und auf '{weck}, ...'", " and to '{weck}, ...'"),
    "kon.mikrofon": ("Mikrofon: {name}", "Microphone: {name}"),
    "kon.bereit": ("Bereit. Erkennung: {wie}{mit}. Stimme: {stimme}. Ich höre auf die Taste {taste}{immer}. Hier eintippen geht auch. "
                   "Strg+C beendet.",
                   "Ready. Recognition: {wie}{mit}. Voice: {stimme}. I listen to the {taste}{immer}. You can also type here. Ctrl+C quits."),
    "kon.mitschreiben": (", schreibt beim Sprechen mit", ", transcribes while you speak"),
    "kon.beendet": ("Beendet.", "Quit."),
    "kon.einstellungen": ("Einstellungen: {fehler}", "Settings: {fehler}"),
    "kon.karte": ("  ? Karte: {aktion}", "  ? Card: {aktion}"),
    "kon.karte_countdown": ("  ? Karte (Countdown {s} s): {aktion}", "  ? Card (countdown {s} s): {aktion}"),
    "kon.erkennung_fehler": ("Erkennung: {fehler}", "Recognition: {fehler}"),
    "kon.stimme_fehler": ("Stimme {weg}: {fehler}", "Voice {weg}: {fehler}"),
    "kon.keine_windows_stimme": ("Stimme: keine Windows-Stimme für '{sprache}' gefunden, spreche mit der Standardstimme",
                                 "Voice: no Windows voice for '{sprache}' found, speaking with the default voice"),
    # Hilfe der Kommandozeile (--help)
    "kon.h.beschreibung": ("Dirigent: den PC per Stimme steuern. Jeder Befehl hat einen deutschen und einen englischen Namen.",
                           "Dirigent: control the PC by voice. Every command has an English and a German name."),
    "kon.h.befehl": ("Befehl", "command"),
    "kon.h.start": ("normal starten", "start normally"),
    "kon.h.tippen": ("ohne Mikrofon: Aufträge im Fenster eintippen", "without a microphone: type tasks in the window"),
    "kon.h.debug": ("jeden Schritt, jede Pförtner-Entscheidung und jede Runde im Fenster zeigen",
                    "show every step, every gatekeeper decision and every round in the window"),
    "kon.h.pruefen": ("Prüfleiter Stufe für Stufe; ohne Stufe die ersten sechs", "check step by step; without a step the first six"),
    "kon.h.stufe": ("Stufe: {stufen}", "step: {stufen}"),
    "kon.h.m_stufe": ("stufe", "step"),
    "kon.h.m_anzahl": ("anzahl", "number"),
    "kon.h.schluessel": ("API-Schlüssel sicher im Windows-Tresor ablegen", "store an API key safely in the Windows Credential Manager"),
    "kon.h.bericht": ("was die letzten Aufträge taten und kosteten", "what the last tasks did and cost"),
    "kon.h.anzahl": ("Zahl der Aufträge oder 'messung' (seit Stoppuhr an)", "number of tasks, or 'measure' (since stopwatch on)"),
    "kon.h.taste": ("Sprechtaste wählen (zwei Sekunden halten)", "choose the push-to-talk key (hold it for two seconds)"),
    "kon.h.einrichten": ("womit er denkt: api (Schlüssel), claude-code (eigenes Claude-Konto) oder local (Ollama)",
                         "how it thinks: api (key), claude-code (your own Claude account) or local (Ollama)"),
    "kon.h.verbinden": ("Claude-Chats dürfen Morph benutzen: zeigt, was eingetragen wird, und fragt vorher", "let Claude chats use Morph: shows what will be written and asks first"),
    "kon.h.verbinden_aus": ("wieder ausschalten", "switch it off again"),
    "kon.h.bruecke": ("startet Claude selbst, nicht von Hand", "started by Claude itself, not by hand"),
    "kon.h.bruecke_datei": ("Datei mit der Adresse des laufenden Morph", "file with the address of the running Morph"),
    "kon.h.deinstallieren": ("Verknüpfungen, Schlüssel und Datenordner entfernen (fragt vorher)",
                             "remove shortcuts, keys and the data folder (asks first)"),
    "kon.h.ja": ("ohne Rückfrage", "without asking"),
    "kon.h.app": ("die App in der Taskleiste starten", "start the tray app"),
    # Prüfleiter
    "kon.p.nur_windows": ("Die Prüfleiter läuft nur unter Windows.", "The check runs only on Windows."),
    "kon.p.system": ("Windows {version}, Python {python}, Administrator: {admin}", "Windows {version}, Python {python}, administrator: {admin}"),
    "kon.p.admin_ja": ("JA, bitte normal starten", "YES, please start it normally"),
    "kon.p.admin_nein": ("nein, gut", "no, good"),
    "kon.p.schirm": ("Bildschirm {i}: {b}x{h} bei ({l},{o}), Bild für Claude {bb}x{bh}", "Screen {i}: {b}x{h} at ({l},{o}), image for Claude {bb}x{bh}"),
    "kon.p.fenster": ("Fenster: {n}, vorn: {titel}", "Windows: {n}, in front: {titel}"),
    "kon.p.taste": ("Taste {taste} gedrückt: {gedrueckt} (erwartet: False)", "Key {taste} pressed: {gedrueckt} (expected: False)"),
    "kon.p.bild": ("Bild {b}x{h}, {kb} KB, {s} s: {pfad}", "Image {b}x{h}, {kb} KB, {s} s: {pfad}"),
    "kon.p.bild_oeffnen": ("Öffnen Sie es: Stimmt der Ausschnitt? Gesperrte Fenster (z.B. ein Passwort-Manager) sollten schwarz sein.",
                           "Open it: is the area right? Blocked windows (for example a password manager) should be black."),
    "kon.p.buehne": ("Jetzt sollte die Figur unten rechts erscheinen, zur Mitte fliegen und einen Kreis zeichnen. Klicken Sie währenddessen "
                     "irgendwohin: Das muss durchgehen.",
                     "Now the figure should appear at the bottom right, fly to the middle and draw a circle. Click anywhere meanwhile: "
                     "the click must go through."),
    "kon.p.buehne_wort": ("Hallo, das ist ein Test.", "Hello, this is a test."),
    "kon.p.buehne_hier": ("Hier", "Here"),
    "kon.p.buehne_bild": ("Bild während der Zeichnung: {pfad}. Darauf sollten Figur und Kreis FEHLEN (Claude sieht sie nicht).",
                          "Image during the drawing: {pfad}. Figure and circle should be MISSING on it (Claude does not see them)."),
    "kon.p.mikro_zu": ("  {name}: lässt sich nicht öffnen ({fehler})", "  {name}: cannot be opened ({fehler})"),
    "kon.p.mikro_sprechen": ("Jetzt fünf Sekunden lang normal sprechen, so wie später mit dem Dirigenten ...",
                             "Now speak normally for five seconds, as you will later with Dirigent ..."),
    "kon.p.mikro_still": ("Kein Mikrofon hat Sprache gehört. Ist das richtige eingesteckt und nicht stumm? Dann nochmals.",
                          "No microphone heard speech. Is the right one plugged in and not muted? Then try again."),
    "kon.p.mikro_eingetragen": ("Am lautesten: {name}. Eingetragen in einstellungen.toml: mikrofon = \"{kurz}\"",
                                "Loudest: {name}. Written to einstellungen.toml: mikrofon = \"{kurz}\""),
    "kon.p.mikro_eintragen": ("Am lautesten: {name}. Bitte in einstellungen.toml unter [ohr] eintragen: mikrofon = \"{kurz}\"",
                              "Loudest: {name}. Please add under [ohr] in einstellungen.toml: mikrofon = \"{kurz}\""),
    "kon.p.geladen": ("Geladen in {s} s: {wie}.", "Loaded in {s} s: {wie}."),
    "kon.p.enter_sagen": ("Enter drücken und sofort sagen: '{satz}' ", "Press Enter and say right away: '{satz}' "),
    "kon.p.aufnahme": ("Aufnahme läuft, 6 Sekunden ...", "Recording, 6 seconds ..."),
    "kon.p.aufnahme_fertig": ("Aufnahme fertig.", "Recording done."),
    "kon.p.erkannt": ("Erkannt in {s} s: {text}", "Recognized in {s} s: {text}"),
    "kon.p.gross_vergleich": ("Zum Vergleich das grosse Modell auf dem Prozessor (beim ersten Mal rund 1.6 GB laden) ...",
                              "For comparison, the large model on the CPU (about 1.6 GB to download the first time) ..."),
    "kon.p.gross_erkannt": ("Gross erkannt in {s} s: {text}", "Large model recognized in {s} s: {text}"),
    "kon.p.gross_zu_langsam": ("Länger als {s} s je Satz ist auf diesem PC zu langsam, das kleine Modell bleibt.",
                               "More than {s} s per sentence is too slow on this PC, the small model stays."),
    "kon.karte_voll": ("Der Speicher der Grafikkarte ist voll. Ich höre ab jetzt mit '{neu}' auf dem Prozessor, langsamer, bis zum nächsten Start.",
                       "The GPU is out of memory. From now on I listen with '{neu}' on the CPU, slower, until the next start."),
    "kon.modell_kleiner": ("Die Spracherkennung brauchte {s} s je Satz, das ist zu lang. Ich lade das kleinere Modell '{neu}' ...",
                           "Speech recognition took {s} s per sentence, that is too long. Loading the smaller model '{neu}' ..."),
    "kon.modell_kleiner_fertig": ("Die Spracherkennung läuft jetzt mit '{neu}' und bleibt so.",
                                  "Speech recognition now uses '{neu}' and will keep it."),
    "kon.p.gross_frage": ("Das grosse Modell ab jetzt nehmen? (j/n) ", "Use the large model from now on? (y/n) "),
    "kon.p.eingetragen": ("Eingetragen. Gilt beim nächsten Start.", "Saved. Applies from the next start."),
    "kon.p.piper_keine": ("Piper: keine Stimme für '{sprache}' eingestellt ([mund] piper = \"{name}\"). Ohne Google-Schlüssel spricht die "
                          "Windows-Stimme.",
                          "Piper: no voice set for '{sprache}' ([mund] piper = \"{name}\"). Without a Google key the Windows voice speaks."),
    "kon.p.piper_fehlt": ("Piper ist nicht installiert (uv sync --extra piper). Ohne Google-Schlüssel spricht dann die Windows-Stimme.",
                          "Piper is not installed (uv sync --extra piper). Without a Google key the Windows voice speaks."),
    "kon.p.piper_kaputt": ("Piper-Stimme liess sich nicht laden ({fehler}). Weiter mit der nächsten Stimme.",
                           "The Piper voice could not be loaded ({fehler}). Going on with the next voice."),
    "kon.p.stimme": ("Stimme: {name}. Hören Sie zu ...", "Voice: {name}. Listen ..."),
    "kon.p.kein_schluessel_noetig": ("Kein API-Schlüssel; mit [gehirn] weg = \"{weg}\" nicht nötig. Für die API und den Schwarm über die "
                                     "API: uv run dirigent schluessel anthropic",
                                     "No API key; not needed with [gehirn] weg = \"{weg}\". For the API and the swarm over the API: "
                                     "uv run dirigent key anthropic"),
    "kon.p.kein_schluessel": ("Kein Schlüssel. uv run dirigent schluessel anthropic (oder ohne Schlüssel: [gehirn] weg = \"abo\" mit Claude "
                              "Code)", "No key. uv run dirigent key anthropic (or without a key: uv run dirigent setup claude-code)"),
    "kon.p.schluessel_gilt": ("Schlüssel gilt. {n} Modelle, {modell} {da}.", "Key works. {n} models, {modell} {da}."),
    "kon.p.dabei": ("dabei", "available"),
    "kon.p.fehlt": ("FEHLT", "MISSING"),
    "kon.p.google": ("Google-Schlüssel für die Stimme: {wert}", "Google key for the voice: {wert}"),
    "kon.p.google_da": ("da", "present"),
    "kon.p.google_keiner": ("keiner, dann spricht die Windows-Stimme", "none, so the Windows voice speaks"),
    "kon.p.uia": ("Fünf Sekunden: Zeiger auf einen Knopf halten (z.B. 'Senden' in Gmail, nicht klicken) ...",
                  "Five seconds: hold the pointer over a button (for example 'Send' in Gmail, do not click) ..."),
    "kon.p.unter_zeiger": ("Unter dem Zeiger: {lage}", "Under the pointer: {lage}"),
    "kon.p.im_fokus": ("Im Fokus: {lage}", "In focus: {lage}"),
    "kon.p.probe": ("{s} s, stop_reason {grund}, Modell {modell}", "{s} s, stop_reason {grund}, model {modell}"),
    "kon.p.werkzeug": ("  Werkzeug {name} (toolset {toolset}): {eingabe}", "  Tool {name} (toolset {toolset}): {eingabe}"),
    "kon.p.ganze_antwort": ("Ganze Antwort: {pfad}. Diese Zeilen zeigen, wie die Werkzeuge wirklich heissen.",
                            "Full answer: {pfad}. These lines show what the tools are really called."),
    "kon.p.rechner_karte": ("Zeigt er eine Karte, tippen Sie hier abschicken oder verwerfen und Enter.",
                            "If it shows a card, type send it or discard here and press Enter."),
    "kon.p.rechner_satz": ("Öffne den Rechner und rechne 12 mal 12. Sag mir das Ergebnis.",
                           "Open the calculator and compute 12 times 12. Tell me the result."),
    "kon.p.gesamtzeit": ("Gesamtzeit {s} s. Ergebnis oben; Protokoll in {pfad}", "Total time {s} s. Result above; log in {pfad}"),
    "kon.p.unbekannt": ("Unbekannte Stufe. Stufen: {stufen}", "Unknown step. Steps: {stufen}"),
    "kon.p.nicht_bestanden": ("Stufe {stufe} nicht bestanden. Hier anhalten und die Ausgabe oben lesen.",
                              "Step {stufe} failed. Stop here and read the output above."),
    "kon.p.durch": ("\nDie ersten Stufen sind durch. Weiter einzeln: {weiter}.", "\nThe first steps passed. Next, one at a time: {weiter}."),
    "kon.p.weiter": ("stimme, uia, probe (etwa 3 Rappen), rechner (etwa 10 bis 30 Rappen)",
                     "voice, uia, probe (about 3 cents), calculator (about 10 to 30 cents)"),
    # Sprechtaste wählen
    "kon.t.nur_windows": ("Geht nur unter Windows.", "Works only on Windows."),
    "kon.t.halten": ("Halten Sie jetzt zwei Sekunden die Taste, die Sprechtaste sein soll. Vorschlag: die rechte Umschalttaste.",
                     "Now hold the key you want as push-to-talk for two seconds. Suggestion: the right Shift key."),
    "kon.t.moeglich": ("Möglich: {namen}", "Possible: {namen}"),
    "kon.t.klemmt": ("Klemmt gerade: {namen}", "Stuck right now: {namen}"),
    "kon.t.ist_jetzt": ("Sprechtaste ist jetzt: {name}. Neu starten mit: uv run dirigent start",
                        "Push-to-talk is now: {name}. Restart with: uv run dirigent start"),
    "kon.t.keine": ("Keine passende Taste erkannt. Nochmals: uv run dirigent taste", "No suitable key detected. Again: uv run dirigent hotkey"),
    # Bericht
    "kon.b.kein_protokoll": ("Noch kein Protokoll.", "No log yet."),
    "kon.b.gebrauch": ("bericht [Zahl] oder bericht messung", "report [number] or report measure"),
    "kon.b.kostenbuch_leer": ("Kostenbuch leer.", "Cost book empty."),
    "kon.b.kosten": ("Kosten heute {heute} USD, diesen Monat {monat} USD (Schätzung des Programms, massgebend ist die Console).",
                     "Cost today {heute} USD, this month {monat} USD (the program's estimate; the Anthropic Console is what counts)."),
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
    "kon.b.zeit": ("Zeit {s} s: {teile}. Am meisten: {meist}.", "Time {s} s: {teile}. Most: {meist}."),
    "kon.b.abo_start": (" Auf dem Abo darin {s} s Start von Claude Code.", " On the subscription, {s} s of that was starting Claude Code."),
    "kon.b.vorgewaermt": (" Claude Code war vorgewärmt.", " Claude Code was pre-warmed."),
    "kon.b.mit_bild": (" Das erste Bild ging mit dem Auftrag.", " The first image went with the request."),
    "kon.b.erstes_werkzeug": (" Erstes Werkzeug: {name}.", " First tool: {name}."),
    "kon.b.vorn": ("Vom Satzende bis zur ersten Aktion {s} s", "From the end of the sentence to the first action {s} s"),
    "kon.b.vorn_antwort": (" (bis zur ersten Antwort von Claude {s} s)", " (to Claude's first answer {s} s)"),
    "kon.m.keine": ("Keine Messung: Im Protokoll fehlt \"Stoppuhr an\". Zuerst sagen: Stoppuhr an.",
                    "No measurement: the log has no \"stopwatch on\". First say: stopwatch on."),
    "kon.m.kopf_zeit": ("Messung seit Stoppuhr an ({zeit})", "Measurement since stopwatch on ({zeit})"),
    "kon.m.kopf": ("Messung seit Stoppuhr an", "Measurement since stopwatch on"),
    "kon.m.noch_keiner": ("{kopf}: noch kein Auftrag.", "{kopf}: no task yet."),
    "kon.m.anzahl": ("{kopf}: {n} Aufträge, {fertig} fertig.", "{kopf}: {n} tasks, {fertig} done."),
    "kon.m.median": ("Vom Satzende bis zur ersten Aktion: Median {median} s ({n} Werte, kürzester {min} s, längster {max} s).",
                     "From the end of the sentence to the first action: median {median} s ({n} values, fastest {min} s, slowest {max} s)."),
    "kon.m.kein_wert": ("Vom Satzende bis zur ersten Aktion: kein Wert (getippte Aufträge haben kein Satzende).",
                        "From the end of the sentence to the first action: no value (typed tasks have no end of sentence)."),
    "kon.m.api": ("Kosten je Auftrag über die API (gebucht): im Schnitt {schnitt} USD, Median {median} USD, zusammen {summe} USD ({n} Aufträge).",
                  "Cost per task over the API (charged): average {schnitt} USD, median {median} USD, total {summe} USD ({n} tasks)."),
    "kon.m.abo": ("Abo: kein Geld, Gegenwert laut Claude Code (was es über die API gekostet hätte): im Schnitt {schnitt} USD, Median "
                  "{median} USD ({n} Aufträge).",
                  "Subscription: no money, equivalent according to Claude Code (what it would have cost over the API): average {schnitt} USD, "
                  "median {median} USD ({n} tasks)."),
    "kon.m.lokal": ("Lokal: {n} Aufträge, gratis.", "Local: {n} tasks, free."),
    "kon.m.zeile": ("  {nr}. {art}, bis zur ersten Aktion {bis}, gesamt {s} s, {weg}, {geld}",
                    "  {nr}. {art}, to the first action {bis}, total {s} s, {weg}, {geld}"),
    "kon.m.gegenwert": ("Gegenwert {usd} USD", "equivalent {usd} USD"),
    "kon.m.gratis": ("gratis", "free"),
    "kon.m.ohne_angabe": ("ohne Angabe", "not reported"),
    "kon.m.ohne_satzende": ("ohne Satzende", "no end of sentence"),
    # Protokollfenster der App
    "kon.app.titel": ("Dirigent: Protokoll", "Dirigent: log"),
    "kon.app.suchen": ("Suchen (Enter: nächster Treffer)", "Search (Enter: next match)"),
    "kon.app.stand_lesen": ("Stand wird gelesen …", "Reading the state …"),
    "kon.app.start_fehler": ("Start scheiterte: {fehler}", "Start failed: {fehler}"),
    "kon.app.beendet": ("--- Dirigent beendet (Code {code})", "--- Dirigent ended (code {code})"),
    "kon.app.auf_befehl": (" auf Ihren Befehl", " on your command"),
    "kon.app.einrichtung": (" (Einrichtung fehlt)", " (setup needed)"),
    "kon.app.senden_fehler": ("Senden scheiterte: {fehler}", "Sending failed: {fehler}"),
    "kon.app.fehler_code": ("Fehler: Code {code}.", "Error: code {code}."),
    "kon.app.autostart_fehler": ("Autostart scheiterte: {fehler}", "Autostart failed: {fehler}"),
    "kon.app.angelegt": ("Angelegt: {pfad}", "Created: {pfad}"),
    "kon.app.symbol": ("Jetzt den Dirigenten über das Symbol auf dem Desktop oder im Startmenü starten.",
                       "Now start Dirigent with the icon on the desktop or in the Start menu."),
    "kon.app.laeuft_schon": ("Er läuft schon. Umstellen im Menü unter Weg, oder zuerst Ausschalten.",
                             "It is already running. Switch in the menu under Path, or switch it off first."),
    "kon.app.grund": (" (Grund steht in der Zeile darüber)", " (see the line above)"),
    "kon.mikrofon_gesperrt": ("Kein Mikrofon: Windows gibt keines frei ({fehler}). Einstellungen, Datenschutz und Sicherheit, Mikrofon: "
                              "\"Mikrofonzugriff\" und \"Desktop-Apps den Zugriff auf Ihr Mikrofon erlauben\" einschalten, das Mikrofon "
                              "anstecken, dann neu starten. Ohne Mikrofon: uv run dirigent start --tippen",
                              "No microphone: Windows does not provide one ({fehler}). Settings, Privacy & security, Microphone: turn on "
                              "\"Microphone access\" and \"Let desktop apps access your microphone\", plug the microphone in, then start again. "
                              "Without a microphone: uv run dirigent start --type"),
    "blase.kein_mikrofon": ("Kein Mikrofon. Windows-Einstellungen, Datenschutz, Mikrofon.",
                            "No microphone. Windows settings, Privacy & security, Microphone."),
    "kon.app.nicht_eingerichtet": ("Noch nicht eingerichtet. Im Menü: Einrichten …", "Not set up yet. In the tray menu: Set up …"),
    # Erster Start und "einrichten" (dirigent/einrichten.py): womit er denkt
    "kon.ein.titel": ("Dirigent einrichten", "Set up Dirigent"),
    "kon.ein.grund_api": ("Kein Anthropic-API-Schlüssel gefunden ([gehirn] weg = \"api\").",
                          "No Anthropic API key found ([gehirn] weg = \"api\")."),
    "kon.ein.grund_zweit": ("Für das {name} fehlt der API-Schlüssel {zweit}. Ihr privater Schlüssel wird nie still dafür benutzt. Hier "
                            "den Schlüssel dieses Kontos eingeben, oder in einstellungen.toml unter [gehirn] konto = \"privat\" eintragen.",
                            "The API key {zweit} for the {name} is missing. Your private key is never used for it silently. Enter the key "
                            "of that account here, or set konto = \"privat\" under [gehirn] in einstellungen.toml."),
    "kon.ein.schluessel_falsch": ("Anthropic nimmt diesen Schlüssel nicht an (falsch oder gelöscht). Nichts gespeichert, bitte nochmals "
                                  "einfügen (einmal Strg+V, er wird nicht angezeigt).",
                                  "Anthropic does not accept this key (wrong or deleted). Nothing was saved, please paste it again (Ctrl+V "
                                  "once, it is not shown)."),
    "kon.ein.api_ungeprueft": (" Ausprobieren ging gerade nicht (kein Internet?).", " It could not be tried right now (no internet?)."),
    "kon.ein.api_neu": ("Es liegt schon ein Schlüssel ({name}) im Tresor. Enter behält ihn, oder einen neuen einfügen (er wird nicht "
                        "angezeigt): ",
                        "There is already a key ({name}) in the Credential Manager. Press Enter to keep it, or paste a new one (it is not "
                        "shown): "),
    "kon.ein.claude_stumm": ("Claude Code ist da, startet aber nicht (claude --version gab einen Fehler). In PowerShell einmal claude "
                             "starten und nachsehen, oder neu installieren: irm https://claude.ai/install.ps1 | iex",
                             "Claude Code is there but does not start (claude --version failed). Run claude once in PowerShell to see why, "
                             "or install it again: irm https://claude.ai/install.ps1 | iex"),
    "kon.ein.ollama_aus": ("Ollama antwortet nicht. Installieren: winget install Ollama.Ollama, starten, dann in PowerShell: ollama pull "
                           "{modell}. Danach nochmals 3 wählen (oder: uv run dirigent einrichten local).",
                           "Ollama does not answer. Install it: winget install Ollama.Ollama, start it, then in PowerShell: ollama pull "
                           "{modell}. Then choose 3 again (or: uv run dirigent setup local)."),
    "kon.ein.ollama_modell": ("Ollama läuft, aber das Modell {modell} fehlt. In PowerShell: ollama pull {modell}. Danach nochmals 3 wählen "
                              "(oder: uv run dirigent einrichten local).",
                              "Ollama is running, but the model {modell} is missing. In PowerShell: ollama pull {modell}. Then choose 3 again "
                              "(or: uv run dirigent setup local)."),
    "kon.ein.grund_abo": ("Claude Code nicht gefunden ([gehirn] weg = \"abo\").", "Claude Code was not found ([gehirn] weg = \"abo\")."),
    "kon.ein.frage": ("Womit soll der Dirigent denken?", "How should Dirigent think?"),
    "kon.ein.1": ("[1] Anthropic-API-Schlüssel (bezahlt je Auftrag, Schlüssel von console.anthropic.com)",
                  "[1] Anthropic API key (pay per use, key from console.anthropic.com)"),
    "kon.ein.2": ("[2] Claude Code mit Ihrem eigenen Claude-Konto (Sie installieren es und melden sich selbst an)",
                  "[2] Claude Code with your own Claude account (you install it and log in yourself)"),
    "kon.ein.3": ("[3] Lokales Modell über Ollama (gratis, viel schwächer)", "[3] Local model via Ollama (free, much weaker)"),
    "kon.ein.q": ("[q] Beenden", "[q] Quit"),
    "kon.ein.eingabe": ("Wahl (1, 2, 3 oder q): ", "Choice (1, 2, 3 or q): "),
    "kon.ein.nochmals": ("Bitte 1, 2, 3 oder q.", "Please type 1, 2, 3 or q."),
    "kon.ein.tresor_fehler": ("Der Windows-Tresor nahm den Schlüssel nicht an ({fehler}). Nichts gespeichert.",
                              "The Windows Credential Manager did not take the key ({fehler}). Nothing was saved."),
    "kon.ein.api_fertig": ("Schlüssel gespeichert (Windows-Tresor, 'dirigent/{name}'). Weg: API.",
                           "Key saved (Windows Credential Manager, 'dirigent/{name}'). Path: API."),
    "kon.ein.api_da": ("Der Schlüssel liegt schon im Windows-Tresor. Weg: API.", "The key is already in the Windows Credential Manager. Path: API."),
    "kon.ein.api_ohne_konsole": ("Kein Schlüssel im Windows-Tresor. In einem PowerShell-Fenster: uv run dirigent schluessel anthropic",
                                 "No key in the Windows Credential Manager. In a PowerShell window: uv run dirigent key anthropic"),
    "kon.ein.claude_fehlt": ("Claude Code ist nicht installiert (das Programm claude wurde nicht gefunden). Einmal in PowerShell: "
                             "irm https://claude.ai/install.ps1 | iex\nDann einmal claude starten und sich anmelden, danach den Dirigenten "
                             "neu starten und 2 wählen (oder: uv run dirigent einrichten claude-code).",
                             "Claude Code is not installed (the program claude was not found). Once in PowerShell: "
                             "irm https://claude.ai/install.ps1 | iex\nThen start claude once and log in, then start Dirigent again and "
                             "choose 2 (or: uv run dirigent setup claude-code)."),
    "kon.ein.abo_fertig": ("Claude Code gefunden. Weg: Claude Code mit Ihrer eigenen Anmeldung ([gehirn] weg = \"abo\"). Falls noch nicht "
                           "geschehen: einmal claude starten und anmelden. Ob diese Nutzung Ihres Abos erlaubt ist, regeln die Bedingungen von "
                           "Anthropic für Claude Code.",
                           "Claude Code found. Path: Claude Code with your own login ([gehirn] weg = \"abo\"). If you have not yet: start "
                           "claude once and log in. Whether using your subscription this way is allowed is decided by Anthropic's terms for "
                           "Claude Code."),
    "kon.ein.lokal_fertig": ("Ollama läuft mit {modell}. Weg: lokal ([gehirn] weg = \"lokal\"). Viel schwächer und langsamer als Claude.",
                             "Ollama is running with {modell}. Path: local ([gehirn] weg = \"lokal\"). Much weaker and slower than Claude."),
    "kon.ein.ohne_konsole": ("Einrichtung fehlt: {grund} Wählen Sie in der App (Menü: Einrichten …) oder in PowerShell im Programmordner: "
                             "uv run dirigent einrichten api (oder claude-code, local).",
                             "Setup needed: {grund} Choose in the tray app (menu: Set up …) or in PowerShell in the program folder: "
                             "uv run dirigent setup api (or claude-code, local)."),
    "kon.ein.abgebrochen": ("Nichts eingerichtet. Später: uv run dirigent einrichten api (oder claude-code, local).",
                            "Nothing was set up. Later: uv run dirigent setup api (or claude-code, local)."),
    # "verbinden": die Brücke bei Claude eintragen
    "kon.v.was": ("Danach können Claude-Chats auf diesem PC durch Morph sprechen, Ihre Sätze mit der Sprechtaste hören, Merkzettel schreiben und um Bildschirmfotos und Aufträge bitten. "
                  "Morph zeigt beim ersten Mal je Chat eine Karte und für jedes Bild und jeden Auftrag eine. Experimentell.",
                  "After this, Claude chats on this PC can speak through Morph, hear what you say with push-to-talk, write notes and ask for screenshots and tasks. "
                  "Morph shows a card the first time for each chat, and one for every screenshot and every task. Experimental."),
    "kon.v.ohne_konsole": ("Das braucht eine Konsole, in der ich fragen kann: uv run dirigent verbinden", "This needs a console where I can ask: uv run dirigent connect"),
    "kon.v.startet_nicht": ("Die Brücke startet nicht, darum trage ich nichts ein. Probieren Sie es selbst: {befehl}", "The bridge does not start, so I'm not writing anything. Try it yourself: {befehl}"),
    "kon.v.kein_code": ("Claude Code finde ich auf diesem PC nicht, dort trage ich nichts ein.", "I can't find Claude Code on this PC, so nothing is added there."),
    "kon.v.code_zeigen": ("1. Claude Code (Terminal, VS Code, Code-Tab der Desktop-App). Dieser Befehl schreibt den Eintrag «morph» in Ihre Claude-Einstellungen, für alle Ihre Projekte:",
                          "1. Claude Code (terminal, VS Code, Code tab of the desktop app). This command writes the entry «morph» to your Claude settings, for all your projects:"),
    "kon.v.code_frage": ("Ausführen? (ja/nein) ", "Run it? (yes/no) "),
    "kon.v.code_fertig": ("Eingetragen. Chats, die schon laufen, sehen Morph erst nach einem Neustart.", "Added. Chats that are already running see Morph only after a restart."),
    "kon.v.code_schon": ("Morph ist bei Claude Code schon eingetragen.", "Morph is already added to Claude Code."),
    "kon.v.code_anders": ("Bei Claude Code gibt es schon einen anderen Eintrag «morph», den lasse ich stehen. Wenn er weg kann: {befehl}, dann nochmals.",
                          "Claude Code already has a different entry «morph», I'm leaving it. If it can go: {befehl}, then run this again."),
    "kon.v.code_fehler": ("Claude Code hat den Eintrag nicht angenommen: {fehler}", "Claude Code did not accept the entry: {fehler}"),
    "kon.v.desktop_zeigen": ("2. Claude-Desktop-App (normaler Chat). In {pfad} kommt das hier dazu, alles andere bleibt, und daneben entsteht eine Sicherungskopie:",
                             "2. Claude desktop app (ordinary chat). This is added to {pfad}, everything else stays, and a backup copy is saved next to it:"),
    "kon.v.desktop_frage": ("Eintragen? (ja/nein) ", "Add it? (yes/no) "),
    "kon.v.desktop_fertig": ("Eingetragen. Sicherungskopie: {kopie}. Beenden Sie die Desktop-App ganz (Symbol in der Taskleiste) und starten Sie sie neu.",
                             "Added. Backup copy: {kopie}. Quit the desktop app completely (taskbar icon) and start it again."),
    "kon.v.desktop_schon": ("In {pfad} steht Morph schon.", "Morph is already in {pfad}."),
    "kon.v.desktop_nicht": ("{pfad} lasse ich, wie sie ist ({fehler}).", "I'm leaving {pfad} as it is ({fehler})."),
    "kon.v.nichts": ("Nichts eingetragen, nichts eingeschaltet.", "Nothing was added, nothing was switched on."),
    "kon.v.fertig": ("Eingeschaltet ([verbinden] an = true). Jetzt Morph neu starten, dann im Chat schreiben: Verbinde dich mit Morph. Ausschalten: uv run dirigent verbinden aus",
                     "Switched on ([verbinden] an = true). Now restart Morph, then write in the chat: Connect to Morph. Switch off: uv run dirigent connect off"),
    "kon.v.aus": ("Ausgeschaltet, gilt ab dem nächsten Start von Morph. Den Eintrag bei Claude Code entfernt: {befehl}. In der Desktop-App: Einstellungen, Entwickler, Konfiguration bearbeiten, «morph» löschen.",
                  "Switched off, from the next start of Morph. To remove the entry from Claude Code: {befehl}. In the desktop app: Settings, Developer, Edit Config, delete «morph»."),
    "kon.v.entfernen": ("Claude kennt Morph noch. Den Eintrag entfernt: claude mcp remove --scope user morph (Desktop-App: «morph» in claude_desktop_config.json löschen).",
                        "Claude still knows Morph. To remove the entry: claude mcp remove --scope user morph (desktop app: delete «morph» in claude_desktop_config.json)."),
    # "deinstallieren": Verknüpfungen, Tresor, Datenordner
    "kon.u.plan": ("Das entfernt: die Verknüpfungen 'Dirigent' (Desktop, Startmenü, Autostart), die Schlüssel des Dirigenten im "
                   "Windows-Tresor ({namen}) und den Datenordner {daten} (Protokoll, Kostenbuch, Einstellungen der App). Der Programmordner "
                   "{ordner} bleibt; den Befehl dafür zeigt es am Ende.",
                   "This removes: the 'Dirigent' shortcuts (desktop, Start menu, autostart), the keys of Dirigent in the Windows Credential "
                   "Manager ({namen}) and the data folder {daten} (log, cost book, tray app settings). The program folder {ordner} stays; "
                   "the command for it is shown at the end."),
    "kon.u.app_zu": ("Zuerst die App ganz beenden (Symbol in der Taskleiste, Beenden), sonst bleiben Dateien im Datenordner offen.",
                     "First quit the tray app completely (taskbar icon, Quit), otherwise files in the data folder stay open."),
    "kon.u.frage": ("Jetzt entfernen? (ja/nein) ", "Remove now? (yes/no) "),
    "kon.u.nichts": ("Nichts entfernt. Ohne Rückfrage: uv run dirigent deinstallieren --ja", "Nothing was removed. Without asking: uv run dirigent uninstall --yes"),
    "kon.u.verknuepfung": ("Verknüpfung {ordner}: {ergebnis}", "Shortcut {ordner}: {ergebnis}"),
    "kon.u.entfernt": ("entfernt", "removed"),
    "kon.u.war_nicht_da": ("war nicht da", "was not there"),
    "kon.u.schluessel": ("Windows-Tresor: entfernt {namen}", "Credential Manager: removed {namen}"),
    "kon.u.keine_schluessel": ("Windows-Tresor: keine Schlüssel des Dirigenten gefunden", "Credential Manager: no keys of Dirigent found"),
    "kon.u.daten": ("Datenordner entfernt: {pfad}", "Data folder removed: {pfad}"),
    "kon.u.daten_fehler": ("Datenordner nicht ganz entfernt ({fehler}): {pfad}", "Data folder not completely removed ({fehler}): {pfad}"),
    "kon.u.zum_schluss": ("Zum Schluss den Programmordner selbst entfernen (dieser Prozess kann seinen eigenen Ordner nicht löschen), in "
                          "einem neuen PowerShell-Fenster:",
                          "Finally remove the program folder yourself (this process cannot delete its own folder), in a new PowerShell window:"),
    "kon.u.geteilt": ("Nur wenn kein anderes Programm sie braucht (Chromium von Playwright, das Whisper-Modell):",
                      "Only if no other program needs them (Chromium from Playwright, the Whisper model):"),
}


def setze(sprache: str) -> None:
    """Die Sprache für alles, was dieser Prozess sagt und zeigt: "en" oder "de" (alles andere wie "de")."""
    global _SPRACHE
    _SPRACHE = "en" if str(sprache or "").lower().startswith("en") else "de"


def sprache() -> str:
    return _SPRACHE


def T(schluessel: str, _sprache: str | None = None, **werte) -> str:
    """Der Satz in der eingestellten Sprache (oder _sprache). Wirft nie: ein unbekannter Schlüssel gibt den Schlüssel zurück,
    ein fehlender Platzhalter die Vorlage ohne Ersetzung."""
    paar = TEXTE.get(schluessel)
    if paar is None:
        return schluessel
    vorlage = paar[1] if (_sprache or _SPRACHE) == "en" else paar[0]
    if not werte:
        return vorlage
    try:
        return vorlage.format(**werte)
    except (KeyError, IndexError, ValueError):
        return vorlage


def platzhalter(vorlage: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(vorlage) if name is not None}


_MUSTER: list[tuple[re.Pattern, str]] | None = None


def _muster() -> list[tuple[re.Pattern, str]]:
    """Je Vorlage mit Platzhaltern ein Muster auf den deutschen Satz; längere Vorlagen zuerst (genauere gewinnen)."""
    global _MUSTER
    if _MUSTER is None:
        aus = []
        for de, en in sorted((p for k, p in TEXTE.items() if not k.startswith(NUR_T)), key=lambda p: -len(p[0])):
            if not platzhalter(de):
                continue
            teile, gesehen = [], set()
            for literal, name, _, _ in string.Formatter().parse(de):
                teile.append(re.escape(literal))
                if name is not None:  # derselbe Platzhalter zweimal: beim zweiten Mal derselbe Text
                    teile.append(f"(?P={name})" if name in gesehen else f"(?P<{name}>.+?)")
                    gesehen.add(name)
            aus.append((re.compile("".join(teile), re.S), en))
        _MUSTER = aus
    return _MUSTER


_GENAU: dict[str, str] | None = None


def uebersetze(text: str, _sprache: str | None = None, nur: tuple[str, ...] | None = None) -> str:
    """Ein deutscher Satz aus einem anderen Modul in der eingestellten Sprache. Auf Deutsch unverändert. Auf Englisch: genau
    eine Vorlage aus TEXTE (auch mit Platzhaltern, deren Werte bleiben) oder, wenn keine passt, unverändert. Mehrere Sätze
    in einem Text werden einzeln versucht. nur: nur Vorlagen mit diesen Schlüsselanfängen (etwa ("grund.",)), ohne Teilen in
    Sätze. Nie für Inhalt des Nutzers oder von Claude (Text zum Tippen, Entwürfe): der bliebe sonst nicht, wie er ist."""
    if (_sprache or _SPRACHE) != "en" or not isinstance(text, str) or not text.strip():
        return text
    if nur is not None:
        paare = [(de, en) for k, (de, en) in TEXTE.items() if k.startswith(nur)]
        for de, en in paare:
            if text == de:
                return en
        for muster, en in _muster():
            m = muster.fullmatch(text)
            if m and any(en == e for _, e in paare):
                return uebersetze(text, "en")
        return text
    global _GENAU
    if _GENAU is None:
        _GENAU = {de: en for k, (de, en) in TEXTE.items() if not k.startswith(NUR_T)}
    if text in _GENAU:
        return _GENAU[text]
    for muster, en in _muster():
        m = muster.fullmatch(text)
        if m:
            try:
                werte = {k: uebersetze(v, "en") if k in TEILSAETZE else v for k, v in m.groupdict().items()}
                return en.format(**{k: re.sub(r"^(\d+),(\d+)$", r"\1.\2", v) for k, v in werte.items()})  # 1,05 -> 1.05
            except (KeyError, IndexError, ValueError):
                return text
    saetze = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", text.strip())  # mehrere Sätze (Claudes Antwort und Sätze des Programms)
    if len(saetze) > 1:
        return " ".join(uebersetze(t, "en") for t in saetze)
    return text


def karte(aktion: str, inhalt: str, grund: str = "") -> tuple[str, str]:
    """Aktion und Inhalt für die Karte: Die Aktion ("Klick", "Tippen in «Suche»") und der Grund des Pförtners gehören dem
    Programm und kommen übersetzt; ein Inhalt (der Text, der getippt wird) bleibt Wort für Wort, wie er ist."""
    return uebersetze(aktion, nur=("aktion.",)), inhalt or uebersetze(grund, nur=("grund.",))


def tastenname(taste: str, _sprache: str | None = None) -> str:
    """Name der Sprechtaste in Sätzen ("die rechte Umschalttaste" / "the right Shift key"); unbekannte Tasten gross ("die F8")."""
    name = T(f"taste.{taste}", _sprache) if f"taste.{taste}" in TEXTE else str(taste).upper()
    return ("the " if (_sprache or _SPRACHE) == "en" else "die ") + name
