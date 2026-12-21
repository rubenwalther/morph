"""Was der Dirigent sagt und zeigt, auf Deutsch und Englisch. Die Sprache kommt aus [ohr] sprache (konfig.sprache).

T("schluessel", wert=...) gibt den Satz in der eingestellten Sprache. Jeder Schlüssel hat beide Sprachen mit denselben
Platzhaltern (tests/test_englisch.py prüft das). Konsole und Protokoll bleiben deutsch.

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
NUR_T = ("taste.",)  # nur über T, nie über uebersetze: "Rollen" ist eine Taste und eine Aktion auf der Karte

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
    # -- Gesprochen: Ablauf ----------------------------------------------------------------------------------------------
    "noch_dran": ("Ich arbeite noch am letzten Auftrag, Ihr Satz ist nicht angekommen.",
                  "I'm still working on the last task, your sentence didn't get through."),
    "taste.zu_lang": ("Das waren über 19 Sekunden mit gehaltener Taste. So lange nehme ich nicht als Auftrag, das schützt vor einer "
                      "klemmenden Taste. Bitte in kürzeren Stücken.",
                      "That was over 19 seconds with the key held. I don't take that as a task, it protects against a stuck key. "
                      "Please speak in shorter pieces."),
    "taste.klemmt": ("Die Sprechtaste ist seit 20 Sekunden gedrückt. Was Sie dabei gesagt haben, nehme ich nicht als Auftrag, das "
                     "schützt vor einer klemmenden Taste. Bitte kürzer sprechen. Bis Sie sie loslassen, höre ich nur auf {weck}.",
                     "The push-to-talk key has been down for 20 seconds. I won't take what you said as a task, it protects against "
                     "a stuck key. Please speak shorter. Until you release it, I only listen for {weck}."),
    "taste.noch_vier": ("Noch 4 Sekunden, dann nehme ich es nicht mehr an. Bitte loslassen.",
                        "4 more seconds, then I won't take it. Please let go of the key."),
    "mikrofon.neu": ("Das Mikrofon liefert nichts mehr. Ich starte die Aufnahme neu.",
                     "The microphone stopped sending sound. I'm restarting the recording."),
    "angehalten": ("Angehalten.", "Stopped."),
    "stopp.maus": ("Sie haben die Maus, ich halte an.", "You have the mouse, I'm stopping."),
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
    "schnell.an": ("Schneller Modus an, das kostet mit Opus doppelt.", "Fast mode on, that costs double with Opus."),
    "schnell.aus": ("Schneller Modus aus.", "Fast mode off."),
    "modell": ("Ab jetzt denke ich mit {name}.", "From now on I think with {name}."),
    "denken.gruendlich": ("Ab jetzt denke ich gründlich, das dauert länger.", "From now on I think harder, that takes longer."),
    "denken.schnell": ("Ab jetzt denke ich schnell.", "From now on I think fast."),
    "denken.nicht_lokal": (" Das gilt für API und Abo, das lokale Modell kennt es nicht.",
                           " That applies to the API and the subscription, the local model doesn't know it."),
    "konto.zweit": ("Ab jetzt mit dem {name}.", "From now on with the {name}."),
    "konto.privat": ("Ab jetzt mit Ihrem privaten Konto.", "From now on with your private account."),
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
    "karte.verfallen": ("Entwurf verfallen.", "Draft expired."),
    "karte.wird_ausgefuehrt": ("wird ausgeführt: {aktion}", "running: {aktion}"),
    "karte.taste_bricht_ab": ("Sprechtaste drücken bricht ab", "Press push-to-talk to cancel"),
    "karte.abgebrochen": ("Abgebrochen.", "Cancelled."),
    "karte.countdown": ("wird ausgeführt in {s} s: {aktion}", "runs in {s} s: {aktion}"),
    "karte.countdown_hinweis": ("Escape, Sprechtaste oder «nein» bricht ab", "Escape, push-to-talk or «no» cancels"),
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
    "hirn.schluessel_falsch": ("Der API-Schlüssel wird nicht angenommen.", "The API key is not accepted."),
    "hirn.modell_verboten": ("Dieser Schlüssel darf das Modell nicht benutzen.", "This key may not use the model."),
    "hirn.bremst": ("Claude bremst gerade, bitte gleich nochmals.", "Claude is rate limiting right now, please try again in a moment."),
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
    "abo.kontingent": ("Das Abo-Kontingent ist gerade aufgebraucht. Schalten Sie auf API oder warten Sie.",
                       "The subscription's usage limit is used up right now. Switch to the API or wait."),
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
