"""Was Claude über das Programmieren eines Reflexes wissen muss: zuerst fertige Muster, dann die Sprache.

Das steht im Schema des Werkzeugs, beim Feld, zu dem es gehört, und nicht in seiner Beschreibung: Claude Code gibt von der Beschreibung eines MCP-Werkzeugs nur die ersten 4096 Zeichen weiter und schneidet den Rest ab
(nachgesehen am 25.12.2026 mit 2.1.357), ohne es irgendwo zu sagen. Was im Schema steht, kommt ganz an. Bis dahin kannte Claude auf diesem Weg weder die Befehle noch ein einziges Muster.
"""
BESCHREIBUNG_MAX = 4096  # so viele Zeichen einer Beschreibung kommen bei Claude Code an

STEUERN = 'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), weg=[(220, 50, 50)])\n'
TREFFEN = 'while True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n        warte_neu(f[0], 0.3)\n    else:\n        warte_neu("feld", 1)\n'
TIPPEN = 'while True:\n    tippe("wort")\n'
TIPPEN_LISTE = 'for w in ["haus", "baum"]:\n    tippe(w, wo="wort")\n'
MERKEN = ('zu, wo, sicher = verdeckt("karten"), {}, []\nwhile zu or sicher:\n    a = sicher.pop() if sicher else zu.pop()\n    n = deck_auf(a)\n    if n in wo:\n        deck_auf(wo[n])\n    elif zu:\n        b = zu.pop()\n        m = deck_auf(b)\n'
          '        if m != n:\n            wo[n] = a\n            if m in wo:\n                sicher.append(b)\n            else:\n                wo[m] = b\n    if not zu and not sicher:\n        zu, wo = verdeckt("karten"), {}\n')
LENKEN = ('nah = stell("nah", 20, 5, 80)\nwhile True:\n    f, gehalten = flecken("feld", (40, 90, 200)), []\n    if f and f[0][0] < 300 - nah:\n        gehalten.append("taste1")\n    if f and f[0][1] > 200 + nah:\n        gehalten.append("taste2")\n'
          '    tasten(gehalten)\n    warte_neu("feld", 0.1)\n')

ANGABEN = {
    "programm": "Zuerst das passende Muster nehmen, felder und Farben aus dem Bild einsetzen, laufen lassen; erst dann verfeinern.\n"
    "1. ETWAS STEUERN (Pfeile, WASD, Leertaste, Maus: sammeln, ausweichen, fliegen, springen) ist eine einzige Zeile, ohne Schleife:\n" + STEUERN +
    "ich, hin, weg: die Farbe (r, g, b) der Figur, der Ziele, der Hindernisse; eine, oder eine Liste von allen Farben, die es gibt; hin und weg dürfen fehlen. hin ist auch ein Ball, den sie zurückspielen soll. Ist etwas auf dem Bild gerade nicht zu sehen, lassen Sie es weg: Das Ergebnis nennt, was sich sonst noch bewegt, mit seiner Farbe. Den Rest misst er selbst: welche Taste die Figur wohin bewegt (auch tippen, um zu steigen), wie schnell alles zieht; er weicht voraus und beginnt nach dem Verlieren "
    "selbst neu. Was die Seite dazu sagt, geben Sie mit: mit=[\"left\", \"right\"] (auch \"space\", \"maus\", \"klick\"), neu=\"space\" oder neu=(x, y), der Knopf für ein neues Spiel. abstand=stell(\"abstand\", 20, 5, 60): so viel Platz lässt er. sekunden=0: nur ein Bild weit, in einer Schleife mit anderem (schiessen).\n"
    "2. ANKLICKEN, was erscheint oder umherzieht:\n" + TREFFEN +
    "Zieht es, hält klick(f[0]) von selbst vor und klickt nicht nach: f[0] unverändert geben, nichts dazurechnen.\n"
    "3. LESEN UND TIPPEN (Wörter, die nacheinander dastehen; wort ist ein feld eng um das Wort):\n" + TIPPEN +
    "Er liest das Wort, tippt es und wartet auf das nächste. tippe(\"wort\", \"space\") drückt danach noch eine Taste. Ist der Text nur gemalt, lesen Sie die Wörter im Bild:\n" + TIPPEN_LISTE +
    "4. MERKEN (Paare aufdecken; karten ist ein raster eng um alle Karten, mit spalten und zeilen):\n" + MERKEN +
    "deck_auf(ort) klickt, wartet, bis offen liegt, was darunter ist, und gibt dessen nummer: Gleiches hat dieselbe. verdeckt(raster): die Zellen, die noch zu sind, je als ort; so hört es erst auf, wenn nichts mehr zu ist. Spielt das Spiel eine Reihenfolge vor, sehen Sie im programm zu (farbe oder nummer je Feld), merken sie in einer Liste und spielen sie nach.\n"
    "5. SELBST ENTSCHEIDEN, welche Tasten unten sind, in jedem Bild neu, nur wenn 1 nicht passt:\n" + LENKEN +
    "Sprache: Python ohne import, class und try.\n"
    "Sehen: flecken(feld, farbe?): die Mitten (x, y) von allem, was sich abhebt, das Auffälligste zuerst, Wirkungsloses zuletzt. farbe(ort): (r, g, b). aehnlich(f1, f2). raster(feld): Zeilen von Nummern, 0 ist Grund, jede Farbe hat ihre. nummer(ort): wie es dort aussieht, als Zahl, Gleiches hat dieselbe. "
    "finde(bild): (x, y) oder None. text(feld): die Wörter, die dort stehen, wo Windows sie als Text kennt (auf Webseiten meistens), rund 0.1 s. groesse(ort): wie gross der Fleck dort ist, in Pixeln. zahl(feld): eine Zahl im Bild, oder None. wechsel(feld): 0 bis 1, wie viel seit dem letzten Handgriff anders ist. zeit(); bildzeit(): wann das Bild entstand, das er sieht.\n"
    "Greifen: klick(ort), doppelklick(ort), ziehe(von, nach), maus(ort) fährt nur hin, dreh(dx, dy) schiebt die Maus, wo ein Spiel sie festhält. tasten([\"w\", \"d\"]) hält genau diese Tasten, tasten([]) lässt alle los; dazwischen gehen Klicks. taste(\"left\", mal) tippt, halte(taste, sekunden). ort: ein feld, (raster, spalte, zeile) oder x, y.\n"
    "Warten: nach einem Handgriff warte_neu(ort, sekunden), bis es dort anders aussieht, nie auf Zeit; sonst greift er doppelt. warte_bis(feld, sekunden): bis es sich ändert und dann steht (ein Menü). warte(sekunden) nur, wo nichts zu sehen ist. Jede Schleife ohne Ende braucht eines davon (steuere, tippe und deck_auf warten selbst).\n"
    "Zahlen, bei denen Sie nur schätzen: abstand = stell(\"abstand\", 120, 40, 300), also Wert, von, bis. Nach jeder Runde spielt Morph selbst kurze Abschnitte mit anderen Werten und schreibt die besten ins programm; ueben ohne programm dreht weiter. Sie ändern den Ansatz, nicht die Zahl.\n"
    "Messen: Er sieht selbst, ob ein Handgriff etwas bewirkt (nicht, ob es das Richtige war), und hält an, wenn nichts geschieht oder die Runde aus ist. punkte(n) nur, wo das Spiel nichts zeigt: ein Mass für Erfolg, nie gezählte Handgriffe oder die Zeit. sitzt(\"Schritt\", ja) je Schritt einer festen Folge. notiz(wert) für Sie. ende(). "
    "blind() am Anfang, wenn die Wirkung im Fenster nicht zu sehen ist (Ton).",
    "felder": "Orte im letzten Bild, je mit name. art stelle: Knopf oder Fläche (Box x, y, x2, y2), bei einem Spiel die ganze Spielfläche. raster: Box mit spalten und zeilen. bild: ein kleines Bild, das er im Fenster wiederfindet. Zeigt das Spiel eine Zahl für den Erfolg (mehr ist besser), dazu ein feld namens stand, Box eng um die Zahl: "
    "Morph liest sie selbst ab, und danach richtet sich, welches programm bleibt.",
    "gut": "Beim Üben: was hier Erfolg heisst, als halber Satz nach «Ich übe darauf, ...»: das, was das Spiel selbst zählt oder zeigt, nicht, was leicht zu messen ist; nennt der Nutzer etwas anderes, sofort seines.",
    "vorhaben": "Ein halber Satz für den Nutzer: was diese Runde anders macht.",
    "start": "Der Knopf im letzten Bild, der eine neue Runde beginnt.",
    "ergebnis": "Was das Spiel nach dem letzten Lauf anzeigte (mehr ist besser; eine Zeit negativ), wenn Morph den stand nicht lesen konnte.",
    "urteil": "Lobt oder tadelt der Nutzer einen Lauf: Es zählt mehr als jede Zahl.",
    "einheit": "Was punkte ist.", "ziel": "Nur, wenn der Nutzer eine Zahl nannte.", "hoechstens_s": "Nur die Notbremse.",
}


def fehlt(warum: str = "programm fehlt") -> str:
    """Kam ein Aufruf ohne programm, oder steht darin keines: was es für die vier häufigsten Aufgaben ist, vollständig."""
    return (warum + ": Das ist der kurze Text in Python, den Morph ausführt, keine Beschreibung. Dazu felder, Orte aus dem letzten Bild. Zum Übernehmen:\nEtwas steuern (Farben der Figur, der Ziele, der Hindernisse):\n" + STEUERN + "Anklicken, was erscheint oder umherzieht:\n" + TREFFEN
            + "Wörter abtippen (wort: feld eng um das Wort):\n" + TIPPEN + "Paare aufdecken (karten: ein raster mit spalten und zeilen):\n" + MERKEN)
