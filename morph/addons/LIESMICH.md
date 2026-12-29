# Add-ons

Jeder Ordner hier ist ein Add-on. Ein neuer erscheint von selbst in den Einstellungen, ohne eine Zeile Code, wenn sein Anlass unten steht. Ein kaputter erscheint nicht und stört nicht; warum, steht im Protokoll (`addon_ordner`).

## Ein Ordner
`<id>/addon.json`, `<id>/index.html` (alles darin, nichts aus dem Netz), `<id>/vorschau.png` (640 mal 400). `id` ist der Name des Ordners: Kleinbuchstaben, Ziffern, Bindestrich.

```json
{"id": "beispiel", "vertrag": 1, "version": "1.0",
 "name": {"de": "Beispiel", "en": "Example"},
 "satz": {"de": "Was man davon hat, in einem Satz.", "en": "What it is good for, in one sentence."},
 "wofuer": "wenn er ... will",
 "art": "moment", "anlass": "langer Auftrag fertig", "hoechstens": "einmal am Tag", "dauer_s": 4,
 "braucht": ["figur"],
 "regler": [{"id": "staerke", "name": {"de": "Stärke", "en": "Strength"}, "werte": [{"de": "leise", "en": "subtle"}, {"de": "kräftig", "en": "strong"}], "standard": 0}]}
```

- `art`: Eine `funktion` liegt unter der Figur und bleibt, bis sie fertig ist oder jemand sie beendet. Ein `moment` liegt über der Figur, kommt nur, wenn niemand redet, tippt, ein Video schaut oder eine Karte wartet, und bleibt höchstens 20 Sekunden. `dauer_s` ist dabei nur ein Richtwert, es zählt, wann es `fertig` meldet.
- `anlass` und `hoechstens`: ein Text, oder `{"de": ..., "en": ...}`; Morph liest den deutschen, die App zeigt beide.
- `hoechstens`: jedes Mal, einmal am Tag, einmal in der Woche, einmal im Monat, einmal im Jahr, oder "einmal je ..." (jeder Ordner einmal). Ein Regler mit der id `wie-oft` oder `oft`, dessen Werte genau so heissen, stellt es um.
- `braucht`: `figur`, `fenster` (das vorderste), `ende` (eine Dauer; ein Regler `dauer` gibt die Vorgabe), `schirme` (je Bildschirm ein Fenster), `arbeitsplatz`, oder Felder aus den Daten unten. Etwas anderes kennt Morph noch nicht: Dann ist es zu sehen, lässt sich aber nicht einschalten.
- `fuer` und `statt`, freiwillig: nur für diese Figur gemacht (`aurora` oder `morph`), und welches andere Add-on dann zurücktritt. Ohne eigene Wahl gilt der Schalter von jenem. So gibt es die Reflexe je Figur einmal.
- `wofuer`, freiwillig und nur bei "auf Zuruf": wann der Nutzer es meint. Das liest Claude.

## Die Anlässe
| `anlass` | wann | `los.daten` | `neu.daten` |
|---|---|---|---|
| auf Zuruf | der Nutzer will es, in seinen Worten | `fenster`, `ende_s`, `ganz_s`, je nach `braucht` | `fenster`, `ende_s` |
| Ordner gelesen | er liest einen Ordner | `fenster`, `name`, `dateien`, `gelesen` | `gelesen`, `dateien`, `seiten`, `fertig` |
| Auftrag gescheitert, später geschafft | ein langer Auftrag ging nicht; derselbe ging später doch | `was`: `riss` oder `heilt`, `kennung` | |
| Lösung gefunden | wenigstens zwei Wege scheiterten, dann ging einer | `wege: [{name, ging}]`, `fenster` | |
| Reflex | ein Reflex sitzt, läuft an, klappt nicht mehr oder ist repariert. Kommt sofort, auch mitten im Auftrag; während er übt, steht der Prozess schon bereit | `was` (`gelernt`, `angewendet`, `gebrochen`, `repariert`), `name`, `kennung`, `vorher_s`, `nachher_s`, `versuche: [0 bis 1]`, `naht`, freiwillig `stelle` (0 bis 1), `stand` und `von` (so viele Handgriffe sitzen, von so vielen), `warum`. Nur bei Aurora auch `was: lernt`, und `gelernt` und `repariert` nur, wenn alle Handgriffe gemessen sind (`stand` gleich `von`); sonst kommt auch dann `lernt`, mit dem Stück, das wirklich lief | |
| Dateien ohne Fenster | er sieht oder ordnet Dateien für den Nutzer, und der Ordner geht nicht im Explorer auf | `ordner`, `eintraege: [{nr, name, art}]` (höchstens 60, Treffer zuerst), `gesamt`, `punkt` (oder `null`: neben der Figur) | `markiert: [nr]`, `bewegt: [{nr, ziel}]`, `fertig` |
| langer Auftrag fertig | er war zehn Minuten oder länger allein dran | `minuten` | |
| neue Fassung | der erste Start in einer neuen Fassung | `von`, `nach` | |

Diese kurzen Namen gelten, und dazu die Sätze, die der Entwurf dafür schreibt (`addons.AUCH`).
`fenster` kann immer `null` sein. Rahmen und Punkte sind schon in den Pixeln des eigenen Fensters. `figur` ist die Mitte ihres Kastens und seine halbe Kante. Ist sie nicht Morph, kommt `figur.umriss` dazu, und `figur.look`, wenn der Nutzer ihre Farbe fest gewählt hat: Bögen um diese Mitte, 128 Einheiten sind eine Kante (wie `FIG.umriss` in den mitgelieferten Add-ons). Die Nachrichten stehen im Vertrag; `lage.ton: false` heisst: ganz still.
Beim Anwenden eines Reflexes mit dem Regler "Sternchen" zeichnet die Bühne das Sternchen selbst (`web/reflexe.js`), bei Aurora den Lichtbogen (`web/aurora_bogen.js`), denn der Reflex ist oft fertig, bevor hier ein Prozess stünde.

## Was es nicht kann
Es läuft in einem eigenen Prozess, in einem abgeschotteten Rahmen, ohne Netz und ohne Speicher. Es kann nur sagen: bereit, lebt, fertig, fehler. Schweigt es 4 Sekunden, wird es beendet und ausgeschaltet.

## Ausprobieren
`index.html` im Browser öffnen: Ohne Morph spielt es sich nach einer Sekunde selbst vor. In Morph: Einstellungen, Add-ons, Ansehen.
Die mitgelieferten kommen aus dem Entwurf, so wie sie hier liegen. Geändert ist `addon.json`: `wofuer`, `schirme`, `arbeitsplatz` und der Regler `wie-oft` sind von uns. Und in den Seiten zwei Stellen: `ordnerblick` (`fold === Infinity`), denn solange noch nichts gemeint war, blieb die Liste leer; `goldnaht` (`lager.um`), die nur noch dreissig Mal je Sekunde rechnet. Bringt er eine neue Fassung, genügt es, `index.html` und `vorschau.png` zu tauschen und danach `tests/test_addons_seite.py` laufen zu lassen.

Fokus und das schwarze Loch werden für eine Weile zur Figur (`addons.DECKT`): Bei Fokus tritt sie zurück, solange sie ruht, sonst stünde sie vor der Finsternis; unter dem schwarzen Loch ruht sie, sonst schaute sie hervor.
