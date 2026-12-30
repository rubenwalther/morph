"""The same German sentences with "du", for [nutzer] anrede = "du". Only what addresses the user is
in here; everything else comes from texts.py.

A new sentence in texts.py with "Sie", "Ihnen" or "Ihr" needs its counterpart here,
tests/test_namen.py lists which one is missing. The sentences of the console ("kon.") stay in the
form with "Sie": technical things are written there that the user rarely sees.
"""

INFORMAL: dict[str, str] = {
    "denken.zurueck": "Ich denke wieder auf der schnellen Stufe. Gemerkt war noch Stufe {stufe} "
    "von 5, die hat jeden Auftrag gebremst. Ist es dir gründlicher lieber, sag "
    "es mir einfach.",
    "angebot.mich": "Meinst du mich?",
    "soll.chat": "Meinst du «{titel}»?",
    "soll.fertig": "Bist du fertig?",
    "schirm.gibt_nicht": "So einen gibt es hier nicht. Deine Bildschirme stehen {liste}.",
    "schirm.nur_einer": "Du hast nur diesen einen Bildschirm.",
    "gespraech.taste": "Zum Antworten halte die Sprechtaste.",
    "gerade.tut.gespraech": "übt mit dir",
    "anruf.welcher": "Wen meinst du: {namen}?",
    "anruf.aehnlich": "{name} finde ich in {programm} nicht. Meinst du «{wer}»?",
    "anruf.klingelt_noch": "Ich finde keinen Knopf zum Auflegen. Klingelt es noch, leg bitte "
    "selbst auf.",
    "bedien.mikro.aus": "Ich höre nicht mehr mit, nur noch, wenn du {taste} hältst.",
    "ohr.frei": "Ab jetzt redest du einfach. Ich verstehe aus dem Zusammenhang, wann du mich "
    "meinst. Zurück mit: nur noch auf {weck}.",
    "ohr.frei_zeigt": "Ab jetzt redest du einfach. Fühle ich mich gemeint, siehst du einen "
    "kleinen Punkt an mir. Tun werde ich noch nichts, dafür gibt es den "
    "Schalter «Ohne Namen handeln». Mit {weck} geht alles wie bisher.",
    "stand.hoert_frei": "Ich höre frei zu und verstehe aus dem Zusammenhang, wann du mich meinst.",
    "warum.frei": "Du hast meinen Namen nicht gesagt, darum warte ich auf dein Ja: Es könnte auch "
    "der Fernseher gewesen sein.",
    "karten.anruf": "Du bist gerade in einem Gespräch ({programm}), und das Ja galt vielleicht "
    "jemand anderem. Mein Name davor genügt, oder ein Klick.",
    "karte.nur_mit_namen": "Sag bitte meinen Namen dazu, {weck}, oder klick.",
    "ohr.taste": "Ab jetzt höre ich nur noch zu, wenn du {taste} hältst.",
    "bedien.mikro.taste": "Ich höre wieder, sobald du {taste} hältst.",
    "bedien.eingespielt": "Das kam nicht von deiner Tastatur, darum lasse ich es.",
    "zeigdich.hier": "Hier bin ich, in der Mitte des Bildschirms mit der Maus. Siehst du mich "
    "nicht, sag es nochmals.",
    "zeigdich.geht_nicht": "Meine Anzeige startet nicht. Bitte beende die App und öffne sie neu.",
    "vorgemerkt.alt": "Vor einer Weile sagtest du noch: {satz}. Soll ich das jetzt machen?",
    "angebot.meinten": "Meintest du «{satz}»?",
    "stand.weg.abo": "dein Abo",
    "version.neu.0.9.2": "Neu ist: Was zu schnell oder immer gleich ist, übe ich vor deinen "
    "Augen, bis es ohne Nachdenken geht. Steht die Antwort in einer Seite, "
    "zeige ich dir die Stelle. Und ich melde mich, wenn etwas fertig ist. "
    "Das alles sind noch Experimente.",
    "version.fragen": "Mit «Prüf dich» teste ich mich auf diesem PC. Frag ruhig nach.",
    "tempo.karte": "Ich wartete {s} Sekunden auf dein Ja.",
    "tempo.lokal": "Ich denke mit dem lokalen Modell auf deinem PC, das ist langsamer als Claude.",
    "vergleich.nur_abo": "Vergleichen kann ich die Modelle nur über dein Abo, mit Claude Code.",
    "grund.verlangt": "Ich habe {was}, weil du das wolltest: «{satz}».",
    "grund.fuer": "Ich habe {was}, für deinen Auftrag «{satz}». Warum genau so, habe ich nicht "
    "festgehalten.",
    "grund.stopp": "Du sagtest Stopp oder drücktest die Pause-Taste.",
    "hier.satz": "In {programm} zum Beispiel {liste}. Sag einfach eines davon.",
    "hier.mail": "deinen Mails|Fass mir diese Mail zusammen|Entwirf eine kurze Antwort|"
    "Such die letzte Mail von meinem Professor",
    "hier.code": "deinem Code|Erklär mir diese Funktion|Was heisst dieser Fehler|"
    "Kreis ein, wo der Fehler liegt",
    "hier.notiz": "deinen Notizen|Verbessere die Rechtschreibung|Mach aus diesem Text eine Liste|"
    "Erklär mir den markierten Satz",
    "unterlagen.meinen": "Meinst du den Ordner «{name}» in «{wo}»? Dann lese ich ihn und merke "
    "ihn mir.",
    "warum.immer": "Solange ich immer zuhöre, warte ich dabei auf dein Ja, denn auch ein Video "
    "könnte etwas sagen.",
    "warum.countdown": "Senden läuft bei dir schon nach einem kurzen Countdown. Löschen, "
    "Terminals und Programme starten warten immer auf dein Ja.",
    "hilfe.alles": "Ich bediene deinen PC: Programme öffnen, Mails entwerfen, im Browser suchen, "
    "Dateien ordnen, erklären und zeichnen. Sag es einfach in deinen Worten. Ein "
    "paar feste Sätze zeige ich dir.",
    "hilfe.titel": "Das kannst du sagen",
    "hilfe.dauer": "Sag einfach, was am Ende da sein soll. Dass es länger dauert, merke ich "
    "selbst, und ich bleibe dran. «Bleib dran» gilt dem, was gerade läuft oder "
    "eben lief.",
    "hilfe.ordner": "Ich antworte aus deinen Unterlagen, etwa den Folien und PDFs einer "
    "Vorlesung, mit Datei und Seite. Frag einfach, zum Beispiel «Was steht in "
    "meinen Unterlagen zu Eigenwerten», oder sag mir in deinen Worten, welchen "
    "Ordner ich lesen, wechseln oder weglegen soll. Einen neuen frage ich einmal "
    "nach. Geht es um etwas anderes, lege ich die Unterlagen von selbst weg.",
    "hilfe.ablauf": "Du machst mir etwas einmal vor, zum Beispiel wie du eine Rechnung ablegst. "
    "Sag «Schau zu: Rechnung ablegen», tu es wie immer, und sag mir, wenn du "
    "fertig bist. Danach genügt zum Beispiel: Leg die Rechnung ab wie immer.",
    "hilfe.videomodus": "Sag einfach «Ich nehme jetzt auf», dann zeigen Bildschirmaufnahmen die "
    "Figur, und am Schluss «Aufnahme fertig». Dasselbe tun «Videomodus an» "
    "und «Videomodus aus».",
    "hilfe.sprache": "Sag einen ganzen Satz auf Englisch, und ich antworte darauf auf Englisch. "
    "Für immer wechseln: «Auf Englisch umstellen» oder «Auf Deutsch umstellen».",
    "hilfe.raum": "Lass dir etwas in 3D zeigen, zum Beispiel den Aufbau eines Triebwerks. Steht "
    "das Modell, gehen «Dreh es», «Lass es laufen», «Schneid es auf», «Zieh es "
    "auseinander», «Setz es zusammen», «Von oben» und, mit dem Namen eines Teils, "
    "«Zoom auf die Turbine».",
    "hilfe.kopie": "Was ich gezeichnet habe, kopiere ich als Bild: «Kopier die Tafel» oder "
    "«Kopier das Modell». Mit «Füg das Modell hier ein» steht es gleich dort, wo "
    "du gerade schreibst.",
    "hilfe.zettel": "Sag, was ich aufschreiben soll. Abhaken und Streichen geht sofort, etwa mit "
    "Haken bei Milch, und auf Wunsch arbeite ich ihn ab. Dazu gehen «Merkzettel "
    "zeigen», «Merkzettel weg» und «Merkzettel löschen».",
    "hilfe.chat": "Mit einem Chat aus Claude Code weiss ich, was du dort besprochen hast: "
    "«Verbinde dich mit dem Chat», zurück mit «Trenn dich vom Chat». Etwas "
    "ausrichten: «Sag dem Chat, er soll die Tests laufen lassen».",
    "hilfe.pruefdich": "Ich prüfe rund eine Minute lang auf diesem PC, was geht und was nicht, "
    "und schreibe einen Bericht, den du weitergeben kannst: «Prüf dich».",
    "hilfe.karte": "Auf einer Karte klickst du auf Ja oder Nein, oder du sagst es mir, auch, was "
    "anders sein soll.",
    "hilfe.taste": "Eine andere Sprechtaste wählst du in PowerShell im Programmordner: uv run "
    "morph taste.",
    "still.rest": "Den Rest sage ich, wenn du mich rufst.",
    "noch_dran": "Ich arbeite noch am letzten Auftrag, dein Satz ist nicht angekommen.",
    "taste.klemmt": "Die Sprechtaste ist seit 45 Sekunden gedrückt. Was du dabei gesagt hast, "
    "nehme ich nicht als Auftrag, das schützt vor einer klemmenden Taste. Bitte "
    "kürzer sprechen. Bis du sie loslässt, höre ich nur auf {weck}.",
    "mikrofon.warte": "Kein Mikrofon da. Steck eines an, dann geht es von selbst los.",
    "stopp.maus": "Du hast die Maus, ich halte an.",
    "konto.privat": "Ab jetzt mit deinem privaten Konto.",
    "uhr.an": "Stoppuhr an. Sie läuft vom Ende deines Satzes bis zu meiner ersten Aktion.",
    "ordner.mehrere": "Es gibt mehrere: {namen}. Welchen meinst du?",
    "ordner.lokal": "Deine Unterlagen lese ich nur mit Claude, nicht mit dem lokalen Modell.",
    "ablauf.schau": "Ich schaue zu. Mach «{name}» vor, und sag dabei ruhig, was wichtig ist. Bist "
    "du fertig, sag es mir einfach.",
    "ablauf.keine": "Noch keine. Mach mir einfach einmal etwas vor, dann merke ich es mir.",
    "plan.loeschen": "im Ordner «{ziel}» Dateien löschen, die erst nach deinem Ja entstehen, "
    "höchstens {mal}",
    "plan.darf": "Nach deinem Ja geht ohne Karte nur: {liste}. Für alles andere kommt wie immer "
    "die Karte.",
    "plan.getan_karten": "Mit Karte bestätigt hast du {n}.",
    "gewohnheit.keine": "Noch nichts. Sag mir einfach, was ich ab jetzt immer anders machen soll.",
    "gewohnheit.unklar": "Welche meinst du? {liste}",
    "speicher.knapp": "Der Arbeitsspeicher deines PCs wird knapp, noch {frei} GB frei.",
    "speicher.voll": "Der Arbeitsspeicher deines PCs ist fast voll, noch {frei} GB frei.",
    "speicher.warum": "Dein PC hat {ganz} GB Arbeitsspeicher, davon sind noch {frei} frei.",
    "speicher.fragt": "{name} ist noch offen und fragt vermutlich, ob es speichern soll. Bitte "
    "sieh kurz hin.",
    "chat.wartet": "wartet auf dich",
    "chat.f.anders": "Der Bote wollte etwas anderes schicken als gesagt. Bitte sieh im Chat nach.",
    "chat.f.zeit": "Das Senden dauerte zu lange. Ob die Nachricht ankam, siehst du im Chat.",
    "chat.f.alt": "Dafür ist das Claude Code auf diesem PC zu alt. Führ im Terminal claude update "
    "aus.",
    "chat.f.lang": "Dieser Chat ist zu lang für mein Modell. Soll ich mich davon trennen? Oder "
    "kürz ihn dort mit /compact.",
    "chat.karte.erklaerung": "Dieser Chat möchte durch mich sprechen, deine Sätze mit der "
    "Sprechtaste hören und Merkzettel schreiben. Bei Bildschirmfotos und "
    "Aufträgen frage ich jedes Mal.",
    "speicher.helfer": "Für Helfer ist im Arbeitsspeicher gerade kein Platz. Schliess ein paar "
    "Programme oder Browser-Tabs, dann geht es.",
    "speicher.lokal": "Das lokale Modell {modell} hat im Speicher gerade keinen Platz. Schliess "
    "Programme, oder nimm qwen2.5vl:3b.",
    "zettel.an": "Hier ist dein Merkzettel.",
    "zettel.keiner": "Du hast keinen Merkzettel.",
    "lang.woran": "Gerade läuft nichts, woran ich bleiben könnte. Sag mir einfach, was am Ende da "
    "sein soll.",
    "dauer.auf_ja": "Mir fehlt noch deine Freigabe. Ich zeige sie in {min} Minuten nochmals.",
    "dauer.wartet": "{n} Sachen warten noch auf dich, sie stehen auf dem Merkzettel.",
    "dauer.wartet_eins": "Auf dich wartet noch: {was}.",
    "schwarm.nimmt_abo": "Für die API fehlt der Schlüssel, darum arbeiten die Helfer mit deinem "
    "Abo.",
    "schwarm.weg.abo": "Ab jetzt denken die Helfer über dein Abo. Jeder startet Claude Code, das "
    "dauert etwas länger.",
    "schwarm.start_abo": "Der Schwarm startet mit bis zu {n} Helfern über dein Abo, das zählt zum "
    "Kontingent und kostet kein Guthaben. Jeder Helfer startet Claude Code, "
    "das dauert ein paar Sekunden.",
    "schwarm.start_abo_mit": "Der Schwarm startet mit bis zu {n} Helfern mit {name} über dein "
    "Abo, das zählt zum Kontingent und kostet kein Guthaben. Jeder "
    "Helfer startet Claude Code, das dauert ein paar Sekunden.",
    "schwarm.start_api_knapp": "Der Schwarm startet mit bis zu {n} Helfern über die API, das "
    "kostet Guthaben: geschätzt {geschaetzt}, höchstens {max}. Deine "
    "Kostengrenze je {je} lässt jedem Helfer nur {betrag}, das reicht "
    "für {reicht} Runden.",
    "schwarm.start_api_mit_knapp": "Der Schwarm startet mit bis zu {n} Helfern mit {name} über "
    "die API, das kostet Guthaben: geschätzt {geschaetzt}, "
    "höchstens {max}. Deine Kostengrenze je {je} lässt jedem "
    "Helfer nur {betrag}, das reicht für {reicht} Runden.",
    "schwarm.zu_knapp": "Deine Kostengrenze je {je} lässt {n} Helfern mit {name} nicht einmal "
    "eine Runde, es sind noch {betrag} frei. Weniger Helfer, Haiku oder eine "
    "höhere Grenze unter [kosten] in einstellungen.toml.",
    "helfer.grenze": "Helfer {nr} hielt nach {runden} Runden an deiner Kostengrenze je {je} an.",
    "schwarm.agy": "Antigravity kann ich für Helfer noch nicht einsetzen: Ich kann ihm meine "
    "Browser-Werkzeuge nicht nur für eine Sitzung geben und seine eigenen "
    "Werkzeuge nicht sicher abschalten. Nimm API, Abo oder Gemini.",
    "schwarm.abo_fehlt": "Für den Schwarm übers Abo fehlt Claude Code auf diesem PC. Ich bleibe "
    "bei der API, wenn du 'Schwarm über die API' sagst.",
    "chip.wartet": "wartet auf deine Freigabe",
    "karte.hoert_zu": "Ich warte, du sprichst gerade",
    "sammel.nochmal": "Meinst du es so? {rest}.",
    "karte.frage.meinen": "Meinst du die Unterhaltung «{name}»?",
    "karte.countdown_hinweis": "Du musst nichts tun. «Nein», Escape oder Sprechtaste hält an.",
    "hirn.runden": "Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens {max} "
    "Runden haben darf. Sag mir, wie es weitergehen soll.",
    "hirn.runden_lokal": "Ich habe nach {runden} Runden aufgehört, weil ein Auftrag höchstens so "
    "viele Runden haben darf. Sag mir, wie es weitergehen soll.",
    "abo.aktionen": "Ich habe nach {n} Aktionen aufgehört, weil ein Auftrag höchstens so viele "
    "haben darf. Sag mir, wie es weitergehen soll.",
    "abo.zeit": "Ich habe nach {dauer} aufgehört, weil ein Auftrag auf dem Abo nicht länger "
    "dauern darf. Deine Bedenkzeit bei Karten zählt nicht mit.",
    "stimme.probe": "Stimme {nr}. So klinge ich, wenn ich dir etwas erkläre.",
    "stimme.auch": "Laden kann ich auch noch {namen}, {mb} MB, wenn du willst.",
    "stimme.lade_frage": "Ich kann {namen} laden, rund {mb} MB, gratis und danach ganz auf deinem "
    "PC. Soll ich?",
    "hilfe.stimmen": "Andere Stimmen spielt «Lass mich andere Stimmen hören» vor, danach sagst du "
    "einfach, welche; auch eine Frauenstimme geht. Mein Tempo ändern «Sprich "
    "langsamer» und «Sprich schneller».",
    # Morph's name and getting to know each other
    "name.nutzer": "So heisst du selbst, dann wüsste ich nie, wer gemeint ist.",
    "hilfe.name": "Ich höre auf jeden Namen, den du mir gibst: «Nenn dich Nova». Mit «Nenn mich "
    "Alex» und «Sag du zu mir» änderst du, wie ich dich anspreche.",
    "hilfe.einrichtung": "In zwei, drei Minuten gehen wir alles durch: Taste, Name, Stimme, "
    "Aussehen, Anhalten. Du probierst jeden Schritt gleich aus: «Richte dich "
    "neu ein».",
    "kennen.angebot": "Neu: Du kannst mir einen Namen geben und sagen, wie ich dich anspreche. "
    "Zwei Minuten, jeder Schritt zum Ausprobieren. Jetzt gleich?",
    "kennen.spaeter": "Gut, das Kennenlernen machen wir ein andermal. Frag einfach danach.",
    "kennen.hallo.gruss": "Hallo, ich bin {ich}.",
    "kennen.hallo.satz": "Halte {taste}, sag etwas, und lass wieder los.",
    "kennen.hallo.ohne": "Gehört habe ich das auch so. Halte dabei noch einmal {taste}: Das geht "
    "auch, wenn Musik läuft.",
    "kennen.hallo.kein_mikrofon": "Ich finde kein Mikrofon. Steck eines an, das merke ich von "
    "selbst. Bis dahin geht alles mit der Maus.",
    "kennen.hallo.gesperrt": "Windows lässt mich nicht ans Mikrofon. Ich öffne dir gern die "
    "Einstellung: Dort müssen der Mikrofonzugriff und der Zugriff für "
    "Desktop-Apps an sein.",
    "kennen.hallo.keine_taste": "Diese Taste habe ich noch nicht gesehen. Halte {taste} die ganze "
    "Zeit, während du sprichst, oder nimm eine andere.",
    "kennen.hallo.undeutlich": "Ich höre etwas, aber keine Worte. Sprich etwas näher am Mikrofon, "
    "und lass erst am Schluss los.",
    "kennen.taste.halten": "Halte jetzt zwei Sekunden lang die Taste, die dir passt.",
    "kennen.name.satz": "Wie soll ich heissen? Sag einen Namen, oder ich bleibe {ich}.",
    "kennen.name.satz_klick": "Wie soll ich heissen? Klick einen Namen an, oder tippe einen "
    "eigenen.",
    "kennen.name.rufen": "Gut, ich bin {name}. Ruf mich einmal, ohne Taste: «{name}, hörst du "
    "mich?»",
    "kennen.name.da": "Ja, ich höre dich.",
    "kennen.name.gelernt": "Ja, ich höre dich. Geschrieben habe ich «{wort}», das merke ich mir "
    "dazu.",
    "kennen.name.nicht": "Meinen Namen habe ich noch nicht gehört. Ruf nochmals, oder weiter: Auf "
    "{alt} höre ich auch noch.",
    "kennen.anrede.satz": "Sagen wir du oder Sie? Und wie nenne ich dich?",
    "kennen.anrede.name": "Und wie nenne ich dich?",
    "kennen.aussehen.satz": "Was ist angenehmer für deine Augen: dunkel, hell, oder wie von Hand "
    "gezeichnet?",
    "kennen.aussehen.liste": "Ich zeige, was ich meine|Ich zeichne, was du verstehen willst",
    "kennen.denken.satz": "Womit soll ich denken? Mit deinem Claude-Abo, mit Guthaben, oder ganz "
    "auf diesem PC?",
    "kennen.denken.schluessel": "Den Schlüssel fügst du in dem kleinen Fenster ein, das jetzt "
    "aufgeht. Er kommt in den Tresor von Windows.",
    "kennen.auftrag.satz": "Jetzt dein erster Auftrag. Halte {taste} und sag etwa: «{beispiel}».",
    "kennen.auftrag.satz_klick": "Jetzt dein erster Auftrag. Klick einen an.",
    "kennen.auftrag.gut": "So geht es mit allem, einfach in deinen Worten.",
    "kennen.auftrag.bilder": "Für Aufträge gehen Bilder deines Bildschirms an Anthropic.",
    "kennen.auftrag.verbunden": "Verbunden, die erste Antwort ist da. So geht es mit allem, "
    "einfach in deinen Worten.",
    "kennen.denken.abgemeldet": "Claude Code ist da, aber noch nicht angemeldet. Bist du "
    "angemeldet, versuchen wir es nochmals.",
    "kennen.anhalten.satz": "Und so hältst du mich an, während ich zähle: zweimal Escape drücken, "
    "{stopp}, oder «Stopp» sagen.",
    "kennen.anhalten.satz_klick": "Und so hältst du mich an, während ich zähle: zweimal Escape "
    "drücken, oder {stopp}.",
    "kennen.nie.satz": "Bezahlen, Konten anlegen, Passwörter eintippen: Das tue ich nie. Und "
    "bevor etwas an andere geht, siehst du es so wie jetzt. Das hier ist nur "
    "eine Übung: Sag Nein.",
    "kennen.nie.satz_klick": "Bezahlen, Konten anlegen, Passwörter eintippen: Das tue ich nie. "
    "Und bevor etwas an andere geht, siehst du es so wie jetzt. Das hier "
    "ist nur eine Übung: Klick auf Nein.",
    "kennen.fertig": "Das war alles. Ruf {ich}, oder halte {taste}, wann immer du etwas brauchst.",
    "kennen.fertig_taste": "Das war alles. Halte {taste}, wann immer du etwas brauchst.",
    # watching
    "schau.stand_mit": "Ich schaue dir gerade zu.",
    "schau.vielleicht": "Da hat sich etwas getan, aber ob {was}, sehe ich nicht sicher. Schaust "
    "du kurz selbst nach?",
    "schau.unsicher": "Ob {was}, erkenne ich dort nicht sicher. Siehst du kurz selbst hin? Ich "
    "schaue weiter zu.",
    "schau.zeit_immer": "Ich schaue jetzt nicht mehr zu, die Zeit ist um. Soll ich weiter "
    "Bescheid geben, wenn {was}, sag es nochmals.",
    "schau.kaputt": "Ich kann gerade nicht mehr nachsehen, ob {was}. Frag mich später nochmals.",
    # talking to each other
    "austausch.an": "Ich höre mit. Rede einfach hinein.",
    # reflexes in everyday life
    "reflex.anbieten": "Das wolltest du jetzt schon {n} Mal. Soll ich einen Reflex daraus machen? "
    "Dann geht es sofort.",
    "mitlesen.maus": "Du hast die Maus, ich zeige nur noch.",
    "reflex.sag_etwas": "Sag zum Beispiel: «{satz}».",
    "reflex.woran.maus": "Du hast die Maus genommen, ich lasse los.",
    "reflex.anbieten.ablauf": "Das wolltest du jetzt schon {n} Mal. Soll ich mir den Weg merken? "
    "Dann genügt nächstes Mal ein Satz.",
    # commands in the terminal
    "wort.git_push": "Schickt deine Commits hinaus ins Netz.",
    "wort.git_push_force": "Überschreibt den Stand im Netz mit deinem.",
    "wort.git_fetch": "Holt die neusten Änderungen aus dem Netz, deine Dateien bleiben gleich.",
    "wort.git_rebase": "Setzt deine Commits neu auf {was} auf.",
    "wort.git_stash": "Legt deine Änderungen beiseite, die Dateien sind dann wieder wie im letzten "
    "Commit.",
    "tun.git_push": "deine Commits ins Netz schicken",
    "tun.git_push_force": "den Stand im Netz mit deinem überschreiben",
    "tun.git_rebase": "deine Commits neu auf {was} aufsetzen",
    "tun.git_stash": "deine Änderungen beiseitelegen",
    # the figure
    "video.an": "Aufnahmen wie OBS zeigen jetzt die Figur. Solange das so ist, liegt ein feiner "
    "Rand um den Bildschirm, den nur du siehst.",
    "video.stumm": " Ich bin dabei stumm und schreibe nur, ausser du willst, dass ich auch im "
    "Video rede.",
    "video.start": "Der Videomodus ist noch an: Ich bin stumm und schreibe nur, ausser du willst, "
    "dass ich auch im Video rede.",
}
