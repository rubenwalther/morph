// Die Sammelkarte: Er sammelt alles und fragt einmal. Jede Datei ist ein kleines Blatt; beim Ja fliegen die Blätter zu ihm, beim Rückgängig kommen sie wieder.
//   Herein   zeige(d)  nimmHeraus(ids, satz)  nimmHinein(ids)  gehoert(text)  los(ids)  fortschritt(ids)  fertig(d)  rueckgaengig(ids)  weg()  figur(x, y, r)
//   Hinaus   SAMMELKARTE.melde = d => ...   { art: 'ja' | 'nein' | 'heraus' | 'hinein' | 'gruppe' | 'rueckgaengig' | 'flaechen', id, ... }
//   Stellen  anteil: so viel vom Bildschirm darf sie in jede Richtung höchstens decken (.5)     schluck = anteil => ...: Ein Blatt ist bei ihm angekommen, für die Figur auf derselben Seite
//   Bühne    flaechen()  klick(was)  maus(x, y)  rolle(x, y, dy)  taste(name): Das Fenster ist für die Maus durchlässig, darum sagt die Karte nur, wo ihre Knöpfe liegen
// Sie zeigt nur an und handelt nie. Nichts gilt als geschehen, bevor der Kern es gemeldet hat: Die Blätter fliegen im Takt von fortschritt(), und was liegen bleibt, steht da.
// Aus dem Entwurf. Für die echte Bühne dazu (bruecke.js): selbst = false (sie hört selbst auf keinen Klick und keine Taste; was gilt, sagt nur der Kern), sagen als { muster, bsp }, hinweis(text), und bei der Grösse steht nicht mehr «werden frei»: Im Papierkorb belegt es den Platz noch
// Alles von aussen kommt nur als Text herein. Zeichen, die man nicht sähe, werden sichtbar (sichtbar()), weil sie den wahren Namen einer Datei verstecken können.
(() => {
'use strict';
const SCHONFRIST_MS = 700, LUFT_MAX = 45, ZEILE = 36, LISTE = 182, LISTE_MIN = 110, FLACH_BIS = 5, KORN_AB = 150, BRUCH_AB = 600, SEITLICH = 14, RAND = 16, BREITE = 436;

// == Texte ==================================================================================================================
// Paare sind Einzahl und Mehrzahl. {n} die Zahl, {r} der Rest
const TEXTE = {
  de: {
    ding: { dateien: ['Datei', 'Dateien'], nachrichten: ['Nachricht', 'Nachrichten'], befehle: ['Befehl', 'Befehle'] },
    frage: { papierkorb: ['Datei in den Papierkorb?', 'Dateien in den Papierkorb?'], verschieben: ['Datei verschieben?', 'Dateien verschieben?'], senden: ['Nachricht senden?', 'Nachrichten senden?'], ausfuehren: ['Befehl im Terminal ausführen?', 'Befehle im Terminal ausführen?'] },
    laeuft: { papierkorb: ['wird weggeräumt', 'werden weggeräumt'], verschieben: ['wird verschoben', 'werden verschoben'], senden: ['wird gesendet', 'werden gesendet'], ausfuehren: ['wird ausgeführt', 'werden ausgeführt'], sonst: ['ist in Arbeit', 'sind in Arbeit'] },
    da: { papierkorb: 'im Papierkorb', verschieben: 'verschoben', senden: 'gesendet', ausfuehren: 'ausgeführt', sonst: 'erledigt' },
    nicht: { papierkorb: ['liess sich nicht löschen', 'liessen sich nicht löschen'], verschieben: ['liess sich nicht verschieben', 'liessen sich nicht verschieben'], senden: ['ging nicht hinaus', 'gingen nicht hinaus'], ausfuehren: ['lief nicht durch', 'liefen nicht durch'], sonst: ['ging nicht', 'gingen nicht'] },
    mindestens: 'mindestens {g}', bleibt: ['{n} bleibt', '{n} bleiben'], bleibtwort: 'bleibt',
    jaalle: 'Ja, alle {n}', jadiese: 'Ja, diese {n}', jaeine: { dateien: 'Ja, die eine', nachrichten: 'Ja, die eine', befehle: 'Ja, den einen' }, ja: 'Ja', nein: 'Nein', nichts: 'Nichts ausgewählt',
    sagen: 'Taste halten und sagen: {a}, {b} oder {c}', zitat: '„{t}“', ausserpdf: 'Ja, ausser die PDFs', ausserdaspdf: 'Ja, ausser das PDF', aussergruppe: 'Ja, ausser {g}', aussernach: 'Ja, ausser die zweite', nurbis: 'Ja, aber nur die ersten drei', ausserdatei: 'Ja, ausser die zweite',
    gleich: 'Geht gleich los. {k} hält an.', moment: 'Einen Moment', anhalten: 'Anhalten', haeltan: 'Wird angehalten',
    heraus: 'Herausnehmen: {t}', hinein: 'Doch mitnehmen: {t}', liste: 'Einträge, Leertaste nimmt einen heraus oder wieder hinein', gruppe: 'Gruppe: {t}',
    weiterdateien: ['noch {n} weiter unten', 'noch {n} weiter unten'], weiternachrichten: 'Weiter unten kommt noch Text', weiterbefehle: 'Weiter unten kommt noch mehr', weitergruppen: 'Weiter unten kommt noch mehr', hoch: 'Zurück nach oben',
    korn: 'Ein Korn steht für bis zu {n} Dateien', verdeckt: ['{n} Name enthält Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.', '{n} Namen enthalten Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.'], verdecktsonst: 'Der Text enthält Zeichen, die man sonst nicht sieht. Sie sind gelb umrandet.', zeichen: 'unsichtbares Zeichen {c}',
    ganz: '{n} {ding} {da}', teil: '{n} {da}, {r} {nicht}', abbruch: ['{n} {da}, {r} bleibt', '{n} {da}, {r} bleiben'], garnicht: '{r} {ding} {nicht}', garabbruch: 'Angehalten, nichts geschehen', undweitere: ['und {n} weitere', 'und {n} weitere'],
    verworfen: 'Verworfen, alles bleibt', rueckgaengig: 'Rückgängig', zurueck: ['{ding} zurückgeholt', '{ding} zurückgeholt'], zurueckteil: '{n} zurückgeholt, {r} nicht',
  },
  en: {
    ding: { dateien: ['file', 'files'], nachrichten: ['message', 'messages'], befehle: ['command', 'commands'] },
    frage: { papierkorb: ['file to the Recycle Bin?', 'files to the Recycle Bin?'], verschieben: ['file to move?', 'files to move?'], senden: ['message to send?', 'messages to send?'], ausfuehren: ['command to run in the terminal?', 'commands to run in the terminal?'] },
    laeuft: { papierkorb: ['is being cleared away', 'are being cleared away'], verschieben: ['is being moved', 'are being moved'], senden: ['is being sent', 'are being sent'], ausfuehren: ['is running', 'are running'], sonst: ['in progress', 'in progress'] },
    da: { papierkorb: 'in the Recycle Bin', verschieben: 'moved', senden: 'sent', ausfuehren: 'run', sonst: 'done' },
    nicht: { papierkorb: ['could not be deleted', 'could not be deleted'], verschieben: ['could not be moved', 'could not be moved'], senden: ['was not sent', 'were not sent'], ausfuehren: ['did not finish', 'did not finish'], sonst: ['did not work', 'did not work'] },
    mindestens: 'at least {g}', bleibt: ['{n} stays', '{n} stay'], bleibtwort: 'stays',
    jaalle: 'Yes, all {n}', jadiese: 'Yes, these {n}', jaeine: { dateien: 'Yes, just the one', nachrichten: 'Yes, just the one', befehle: 'Yes, just the one' }, ja: 'Yes', nein: 'No', nichts: 'Nothing selected',
    sagen: 'Hold the key and say: {a}, {b} or {c}', zitat: '“{t}”', ausserpdf: 'Yes, except the PDFs', ausserdaspdf: 'Yes, except the PDF', aussergruppe: 'Yes, except {g}', aussernach: 'Yes, except the second', nurbis: 'Yes, but only the first three', ausserdatei: 'Yes, except the second',
    gleich: 'About to start. {k} stops it.', moment: 'One moment', anhalten: 'Stop', haeltan: 'Stopping',
    heraus: 'Leave out: {t}', hinein: 'Include again: {t}', liste: 'Entries, space leaves one out or includes it again', gruppe: 'Group: {t}',
    weiterdateien: ['{n} more below', '{n} more below'], weiternachrichten: 'The text continues below', weiterbefehle: 'There is more below', weitergruppen: 'There is more below', hoch: 'Back to the top',
    korn: 'One grain stands for up to {n} files', verdeckt: ['{n} name contains characters you would not normally see. They have a yellow outline.', '{n} names contain characters you would not normally see. They have a yellow outline.'], verdecktsonst: 'The text contains characters you would not normally see. They have a yellow outline.', zeichen: 'invisible character {c}',
    ganz: '{n} {ding} {da}', teil: '{n} {da}, {r} {nicht}', abbruch: ['{n} {da}, {r} stays', '{n} {da}, {r} stay'], garnicht: '{r} {ding} {nicht}', garabbruch: 'Stopped, nothing was done', undweitere: ['and {n} more', 'and {n} more'],
    verworfen: 'Dismissed, everything stays', rueckgaengig: 'Undo', zurueck: ['{ding} brought back', '{ding} brought back'], zurueckteil: '{n} brought back, {r} not',
  },
};
const fuelle = (t, w = {}) => t.replace(/\{(\w+)\}/g, (_, k) => w[k] ?? '');

// == Zeichnungen: eigene, ohne Daten von aussen. Nur darum darf hier Markup stehen ==========================================
const ZEICHEN = {
  zu: '<path d="m5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2"/>', ok: '<circle cx="10" cy="10" r="7.6"/><path d="m6.7 10.3 2.3 2.3 4.4-4.9"/>', fehl: '<circle cx="10" cy="10" r="7.6"/><path d="M10 6v4.6M10 13.7h.01"/>', halt: '<circle cx="10" cy="10" r="7.6"/><path d="M7 10h6"/>',
  mik: '<rect x="7.2" y="2.5" width="5.6" height="9.5" rx="2.8"/><path d="M4.2 9.6a5.8 5.8 0 0 0 11.6 0M10 15.4v2.3"/>', runter: '<path d="m4.8 7.6 5.2 5.2 5.2-5.2"/>', zurueck: '<path d="M4.4 8.2h7.2a4.2 4.2 0 0 1 0 8.4H7.4M7.6 4.8 4.2 8.2l3.4 3.4"/>',
};
const BLATT = {  // Breite, Höhe, Zeichnung
  bild: [28, 21, '<rect class="sk-bl" x=".5" y=".5" width="27" height="20" rx="3"/><path class="sk-st" d="m4.5 16 6-6.5 4.5 4.5 3-2.8 5.5 4.8"/><circle class="sk-st" cx="20.5" cy="6.5" r="1.8"/>'],
  paket: [22, 22, '<rect class="sk-bl" x=".5" y=".5" width="21" height="21" rx="4"/><path class="sk-st" d="M11 5.5V13M7.8 10.2 11 13.3l3.2-3.1M6.5 16.5h9"/>'],
  pdf: [20, 25, '<path class="sk-bl" d="M3.5.5h9l7 7v14a3 3 0 0 1-3 3h-13a3 3 0 0 1-3-3v-18a3 3 0 0 1 3-3z"/><path class="sk-st" d="M12.5.8v6.7h6.7M5 13h10M5 16.5h10M5 20h6"/>'],
  zip: [20, 25, '<rect class="sk-bl" x=".5" y=".5" width="19" height="24" rx="3"/><path class="sk-st" d="M10 3v2M10 7.5v2M10 12v2M8 17h4v3.5H8z"/>'],
  text: [20, 25, '<rect class="sk-bl" x=".5" y=".5" width="19" height="24" rx="3"/><path class="sk-st" d="M5 6.5h10M5 10.5h7M5 14.5h10M5 18.5h5"/>'],
  ordner: [27, 21, '<path class="sk-bl" d="M3.5.5h6.2l2.6 3h11.2a3 3 0 0 1 3 3v11a3 3 0 0 1-3 3h-20a3 3 0 0 1-3-3v-14a3 3 0 0 1 3-3z"/><path class="sk-st" d="M.8 7.6h25.4"/>'],
  sonst: [20, 25, '<path class="sk-bl" d="M3.5.5h9l7 7v14a3 3 0 0 1-3 3h-13a3 3 0 0 1-3-3v-18a3 3 0 0 1 3-3z"/><path class="sk-st" d="M12.5.8v6.7h6.7"/>'],
};
const vorlage = markup => { const t = document.createElement('template'); t.innerHTML = markup; return t.content.firstChild; }, vorrat = new Map();
const hole = (k, markup) => { if (!vorrat.has(k)) vorrat.set(k, vorlage(markup())); return vorrat.get(k).cloneNode(true); };
const symbol = (n, klasse = '') => { const e = hole('i' + n, () => `<svg class="sk-i" viewBox="0 0 20 20" aria-hidden="true">${ZEICHEN[n]}</svg>`); if (klasse) e.classList.add(klasse); return e; };
const blatt = (art, s = 1) => hole(art + s, () => { const [b, h, m] = BLATT[art]; return `<svg class="sk-d" width="${(b * s).toFixed(1)}" height="${(h * s).toFixed(1)}" viewBox="0 0 ${b} ${h}" aria-hidden="true">${m}</svg>`; });
const el = (name, klasse = '', ...kinder) => { const e = document.createElement(name); if (klasse) e.className = klasse; if (name === 'button') { e.type = 'button'; } e.append(...kinder); return e; };

// == Text, der nichts verstecken kann =======================================================================================
// Unsichtbares und Richtungswechsel bekommen einen Rahmen mit ihrer Nummer. Ein Verbinder zwischen zwei Emojis gehört zum Bild und bleibt
const VERDECKT = /[\u0000-\u0008\u000B-\u001F\u007F-\u00A0\u00AD\u034F\u061C\u115F\u1160\u1680\u17B4\u17B5\u180B-\u180F\u2000-\u200F\u2028-\u202F\u205F-\u206F\u2800\u3000\u3164\uFEFF\uFFA0\uFFF0-\uFFFB]|[\u{E0000}-\u{E0FFF}]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/gu;
const BILDCHEN = /\p{Extended_Pictographic}/u, nummer = c => 'U+' + c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
function teile(text, zeilen) {  // [Text | { c: 'U+202E' }]
  const s = String(text ?? '').replace(/\r\n?/g, '\n'), aus = []; let ab = 0; const nimm = (i, laenge, c) => { if (i > ab) aus.push(s.slice(ab, i)); aus.push({ c }); ab = i + laenge; };
  VERDECKT.lastIndex = 0; for (let m; (m = VERDECKT.exec(s));) { if (m[0] === '\u200D' && BILDCHEN.test(s.slice(Math.max(0, m.index - 3), m.index)) && BILDCHEN.test(s.slice(m.index + 1, m.index + 3))) continue; if (m[0] === '\u00A0' && zeilen) continue; nimm(m.index, m[0].length, nummer(m[0])); }
  if (ab < s.length) aus.push(s.slice(ab)); if (zeilen) return aus;
  return aus.flatMap(q => typeof q !== 'string' ? [q] : q.split(/([\n\t]| {3,})/).filter(Boolean).map(x => x === '\n' ? { c: 'U+000A' } : x === '\t' ? { c: 'U+0009' } : /^ {3,}$/.test(x) ? { c: `${x.length}× U+0020` } : x));  // im Namen auch Umbrüche und lange Lücken: "rechnung.pdf            .exe"
}
const setzeText = (e, stuecke) => { e.replaceChildren(...stuecke.map(q => { if (typeof q === 'string') return q; const z = el('span', 'sk-verdeckt', q.c); z.setAttribute('role', 'img'); z.setAttribute('aria-label', fuelle(t.zeichen, { c: q.c })); return z; })); return e; };
const lesbar = text => teile(text).map(q => typeof q === 'string' ? q : `[${q.c}]`).join('');
const trenner = 'Segmenter' in Intl ? new Intl.Segmenter() : null, buchstaben = s => trenner ? Array.from(trenner.segment(s), q => q.segment) : Array.from(s);
function nameElement(text) {  // Zu lange Namen kürzt er in der Mitte: Das Ende mit der Endung ist immer zu sehen
  const e = el('span', 'sk-name'), q = teile(text); if (q.length === 1 && typeof q[0] === 'string') { const b = buchstaben(q[0]), n = b.length > 20 ? 14 : 0; if (n) { e.append(el('span', 'sk-vorn', b.slice(0, -n).join('')), el('span', 'sk-hinten', b.slice(-n).join(''))); return e; } }
  const v = el('span', 'sk-vorn'), h = el('span', 'sk-hinten'), letzte = q.at(-1); if (q.length > 1 && typeof letzte === 'string') { const b = buchstaben(letzte); setzeText(v, [...q.slice(0, -1), b.slice(0, -14).join('')].filter(Boolean)); h.textContent = b.slice(-14).join(''); e.append(v, h); } else e.append(setzeText(v, q)); return e;
}
const kurz = (text, n = 34) => { const b = buchstaben(lesbar(text)); return b.length > n ? b.slice(0, n - 15).join('') + '…' + b.slice(-14).join('') : b.join(''); };

// == Zustand ================================================================================================================
// zu, fragt, gehoert (gleich geht es los), beauftragt (Ja gemeldet, der Kern hat noch nichts gesagt), laeuft, fertig, zurueck
let t = TEXTE.de, sprache = 'de', k = null, zustand = 'zu', lauf = 0, ruhigAb = 0, fig = null, seite = 'links', ortFest = null, tasten = false, vorher = null, flaechenAlt = '', druff = null;
let platz, karte, zahlE, titelE, kleinE, mitte, fuss, pille, luft, mitteMehr, warnE;
const ruhigeBewegung = matchMedia('(prefers-reduced-motion: reduce)'), ruhig = () => ruhigeBewegung.matches || document.hidden, warte = ms => new Promise(r => setTimeout(r, ms)), klemme = (x, a, b) => Math.min(Math.max(x, a), b);
const API = { melde: null, schluck: null, anteil: .5, selbst: true }, melde = d => { try { API.melde?.(d); } catch (e) { console.error(e); } };
const zahlText = n => n.toLocaleString(sprache === 'en' ? 'en-US' : 'de-CH'), mz = (paar, n) => paar[n === 1 ? 0 : 1], massstab = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--s')) || 1;
const groesse = b => { for (const [e, w] of [['GB', 2 ** 30], ['MB', 2 ** 20], ['KB', 1024]]) if (b >= w * .9995) { const x = b / w; return (e === 'GB' || x < 9.95 && e === 'MB' ? x.toFixed(1) : zahlText(Math.round(x))) + ' ' + e; } return zahlText(b) + ' Byte' + (sprache === 'en' && b !== 1 ? 's' : ''); };  // wie im Explorer: 1024
const summe = L => { let b = 0, offen = false; for (const d of L) if (Number.isFinite(d.groesse)) b += d.groesse; else offen = true; return !b && offen ? '' : offen ? fuelle(t.mindestens, { g: groesse(b) }) : groesse(b); };
const drin = () => k.alle.filter(d => !d.raus), wort = (tab, n) => mz(t[tab][k.aktion] || t[tab].sonst, n), daWort = () => t.da[k.aktion] || t.da.sonst;

function baue() {
  if (platz) return; const l = el('div', 'sk-luft'); l.setAttribute('aria-hidden', 'true'); luft = l;
  platz = el('div', 'sk-platz sk-sofort'); karte = el('div', 'sk-karte'); karte.setAttribute('role', 'dialog'); karte.tabIndex = -1; pille = el('div', 'sk-pille'); pille.setAttribute('role', 'status'); platz.append(karte); const p2 = el('div', 'sk-platz sk-sofort'); p2.append(pille); document.body.append(platz, p2, luft);
  if (API.selbst) {
  karte.addEventListener('click', e => { const z = e.target.closest('[data-was]'); if (z) klick(z.dataset.was); }); pille.addEventListener('click', e => { const z = e.target.closest('[data-was]'); if (z) klick(z.dataset.was); });
  document.addEventListener('keydown', e => { if (!e.defaultPrevented && !e.ctrlKey && !e.altKey && !e.metaKey && druck(e.key, e.shiftKey, e.repeat)) e.preventDefault(); });
  for (const z of ['pointerdown', 'pointermove']) document.addEventListener(z, () => { if (tasten) { tasten = false; karte.classList.remove('sk-tasten'); pille.classList.remove('sk-tasten'); } }, { passive: true });
  }
  addEventListener('resize', () => { if (zustand === 'zu') return; ortFest = null; if (zustand === 'fertig') legePille(); else { passe(); lege(); } });
}

// == Zeigen =================================================================================================================
function zeige(d) {
  const art = d.art in TEXTE.de.ding ? d.art : 'dateien', roh = d.gruppen || [{ id: 'alle', name: null, eintraege: d.eintraege || [] }], alle = [], nach = new Map();
  const gruppen = roh.map(g => ({ id: g.id, name: g.name, name1: g.name1, L: g.eintraege.map(e => { if (nach.has(e.id)) throw new TypeError(`Sammelkarte: Die id ${e.id} kommt zweimal vor`); const q = { ...e, i: alle.length, art: Object.hasOwn(BLATT, e.art) ? e.art : 'sonst', raus: false, rausSicht: false, erledigt: false, wegSicht: false }; nach.set(e.id, q); alle.push(q); return q; }) })).filter(g => g.L.length);
  if (!alle.length) throw new TypeError('Sammelkarte: Es gibt nichts zu fragen');  // eine leere Frage wäre ein Ja zu nichts
  baue(); raeume(); lauf++; zustand = 'fragt'; sprache = d.sprache === 'en' ? 'en' : 'de'; t = TEXTE[sprache];
  k = { id: d.id, art, aktion: d.aktion || { nachrichten: 'senden', befehle: 'ausfuehren' }[art] || 'papierkorb', titel: d.titel, unter: d.unter, tasten: { ja: '', nein: 'Esc', ...d.tasten }, sagen: d.sagen, alle, nach, gruppen, mitGruppen: art === 'dateien' && alle.length > FLACH_BIS, auf: null, aktiv: 0, blaetter: [], text: '', gleich: false, schlange: [], spitze: 0, inLuft: 0, pumpt: false, schluss: null, danach: null, raeumt: 0, angehalten: false, gezeigt: alle.length, orte: new Map() };
  k.verdeckt = alle.filter(d2 => { const text = art === 'befehle' ? d2.befehl : art === 'nachrichten' ? [d2.name, d2.text].join('\n') : d2.name; return teile(text, art !== 'dateien').some(q => typeof q !== 'string'); }).length;
  zahlE = el('div', 'sk-zahl'); titelE = el('b'); titelE.id = 'sk-titel'; kleinE = el('small'); karte.setAttribute('aria-labelledby', 'sk-titel'); karte.lang = sprache === 'en' ? 'en' : 'de-CH'; pille.lang = karte.lang;
  mitte = el('div', 'sk-mitte'); mitteMehr = mehrKnopf('mitte'); warnE = el('div', 'sk-warn', symbol('fehl'), el('span', '', art === 'dateien' ? fuelle(mz(t.verdeckt, k.verdeckt), { n: zahlText(k.verdeckt) }) : t.verdecktsonst)); if (k.verdeckt) mitte.append(warnE); fuss = el('div', 'sk-fuss');
  if (k.mitGruppen) mitte.append(...gruppen.map(gruppe)); else { const f = el('div', 'sk-flach'); f.append(...alle.map(art === 'dateien' ? (q => zeile(q)) : art === 'nachrichten' ? nachricht : befehl)); mitte.append(f); } if (k.mitGruppen) { k.legende = el('p', 'sk-legende'); mitte.append(k.legende); }
  mitte.addEventListener('scroll', () => { mehrStand(); flaechenBald(); }, { passive: true });
  karte.className = 'sk-karte'; karte.dataset.art = art; karte.replaceChildren(el('div', 'sk-kopf', zahlE, el('div', '', titelE, kleinE)), mitte, mitteMehr, fuss); pille.classList.remove('sk-da');
  zahlE.textContent = zahlText(alle.length); setzeZustand('fragt'); stand(); ortFest = null; if (k.mitGruppen) { karte.classList.add('sk-misst'); const b = Math.max(...gruppen.map(g => g.b.offsetWidth)); karte.classList.remove('sk-misst'); mitte.style.setProperty('--sk-spalte', klemme(b + 1, 158, 188) + 'px'); } passe(); platz.classList.add('sk-sofort'); lege(); karte.offsetWidth; karte.classList.add('sk-da'); schone();
  if (API.selbst && document.hasFocus()) { vorher = document.activeElement; karte.focus({ preventScroll: true }); }  // sonst nähme sie einem anderen Fenster die Tasten weg
}
function gruppe(g, nr) {
  const b = el('b'), s = el('small'), f = el('span', 'sk-feld'), kopf = el('button', 'sk-g', el('span', '', b, s), f, symbol('runter')); f.setAttribute('aria-hidden', 'true'); kopf.dataset.was = 'gruppe:' + g.id; kopf.setAttribute('aria-expanded', 'false'); Object.assign(g, { kopf, b, s, f, nr }); g.e = el('div', 'sk-gruppe', kopf); return g.e;
}
const xKnopf = d => { const x = el('button', 'sk-x'); x.dataset.was = 'zeile:' + d.id; x.tabIndex = k.art === 'dateien' && k.mitGruppen ? -1 : 0; return x; };
function zeile(d) { const sym = blatt(d.art, .8), z = el('div', 'sk-z', el('span', 'sk-sym', sym), nameElement(d.name), el('em')); z.dataset.was = 'zeile:' + d.id; z.title = lesbar(d.name); z.append(xKnopf(d)); if (!k.mitGruppen) d.zeile = z; d.eigen = { e: sym, L: [d] }; if (!k.mitGruppen) k.blaetter.push(d.eigen); faerbeZeile(z, d); return z; }
function nachricht(d) { const kopf = el('div', '', setzeText(el('b'), teile(d.name)), el('small', '', lesbar(d.kanal || '')), el('small', 'sk-bleibt-wort'), xKnopf(d)); d.zeile = el('div', 'sk-n', kopf, setzeText(el('p'), teile(d.text, true))); faerbeZeile(d.zeile, d); return d.zeile; }
function befehl(d) { const zeichen = teile(d.befehl, true).flatMap(q => typeof q === 'string' ? q.split(/(\n)/).filter(Boolean).map(x => x === '\n' ? { c: '↵' } : x) : [q]), c = el('code'); setzeText(c, zeichen); for (const u of c.querySelectorAll('.sk-verdeckt')) if (u.textContent === '↵') u.after('\n'); d.zeile = el('div', 'sk-c', el('i', '', String(d.i + 1)), c, el('span', 'sk-bleibt-wort'), el('small', '', lesbar(d.erklaerung || '')), xKnopf(d)); faerbeZeile(d.zeile, d); return d.zeile; }
function faerbeZeile(z, d) {
  z.classList.toggle('sk-bleibt', d.rausSicht); const wo = z.querySelector('em'), x = z.querySelector('.sk-x'), w = z.querySelector('.sk-bleibt-wort'); if (wo) wo.textContent = d.rausSicht ? t.bleibtwort : Number.isFinite(d.groesse) ? groesse(d.groesse) : ''; if (w) w.textContent = d.rausSicht ? t.bleibtwort : '';
  if (x) { x.replaceChildren(symbol(d.rausSicht ? 'zurueck' : 'zu')); x.setAttribute('aria-label', fuelle(d.rausSicht ? t.hinein : t.heraus, { t: lesbar(d.name ?? d.befehl) })); x.hidden = !['fragt', 'gehoert'].includes(zustand); }
  if (k?.mitGruppen) z.setAttribute('aria-selected', String(!d.rausSicht)); if (d.eigen && z.contains(d.eigen.e)) faerbeBlatt(d.eigen);
}
function faerbeBlatt(q) { let r = 0, w = 0; for (const d of q.L) { if (d.rausSicht) r++; else if (d.wegSicht) w++; } const n = q.L.length; q.e.classList.toggle('sk-raus', r === n); q.e.classList.toggle('sk-teils', r > 0 && r < n); q.e.classList.toggle('sk-fort', w > 0 && r + w === n); }

// Kopf, Gruppen und Knopf sagen immer dasselbe: was mitgeht und was bleibt
function stand(zahlAuch = false) {
  const L = k.alle.filter(d => !d.rausSicht), n = L.length, b = k.alle.length - n, fragt = ['fragt', 'gehoert', 'beauftragt'].includes(zustand); if (zahlAuch) zaehle(n);
  if (fragt) {
    titelE.textContent = k.titel || (t.frage[k.aktion] ? mz(t.frage[k.aktion], n) : mz(t.ding[k.art], n) + '?'); const g = k.art === 'dateien' ? summe(L) : '', bleibt = b ? fuelle(mz(t.bleibt, b), { n: zahlText(b) }) : '';
    kleinE.textContent = [k.unter && !b ? lesbar(k.unter) : '', g && n ? g : '', bleibt].filter(Boolean).join(', ');
  }
  if (k.mitGruppen) for (const g of k.gruppen) { const da = g.L.filter(d => !d.rausSicht), r = g.L.length - da.length; g.b.textContent = `${zahlText(da.length)} ${lesbar(g.name == null ? mz(t.ding.dateien, da.length) : da.length === 1 && g.name1 || g.name)}`; g.s.textContent = [da.length ? summe(da) : '', r ? fuelle(mz(t.bleibt, r), { n: zahlText(r) }) : ''].filter(Boolean).join(', '); }
  const ja = fuss.querySelector('.sk-ja>span'); if (ja) { const ganz = k.alle.length; ja.textContent = !n ? t.nichts : ganz === 1 ? t.ja : !b ? fuelle(t.jaalle, { n: zahlText(n) }) : n === 1 ? t.jaeine[k.art] : fuelle(t.jadiese, { n: zahlText(n) }); ja.parentNode.setAttribute('aria-disabled', String(!n)); ja.parentNode.querySelector('small')?.toggleAttribute('hidden', !n); }
}
let zahlLauf = 0;
function zaehle(auf, ms = 340) {  // die Zahl läuft, statt zu springen
  const von = k.gezeigt, nr = ++zahlLauf, t0 = performance.now(), ende = () => { if (nr === zahlLauf) { zahlLauf++; k.gezeigt = auf; zahlE.textContent = zahlText(auf); } }; if (ruhig() || von === auf || !ms) return ende();
  (function schritt() { if (nr !== zahlLauf) return; const u = Math.min((performance.now() - t0) / ms, 1); if (u >= 1) return ende(); k.gezeigt = Math.round(von + (auf - von) * (1 - (1 - u) ** 2)); zahlE.textContent = zahlText(k.gezeigt); requestAnimationFrame(schritt); })(); setTimeout(ende, ms + 80);
}

// == Der Fuss ===============================================================================================================
function beispielSatz() {
  if (typeof k.sagen === 'string') return k.sagen; if (k.sagen) return k.sagen.bsp; const n = k.alle.length; if (n < 2) return ''; if (k.art === 'nachrichten') return t.aussernach; if (k.art === 'befehle') return n > 3 ? t.nurbis : t.aussernach;
  const p = k.alle.filter(d => d.art === 'pdf').length; if (p && p < n) return p === 1 ? t.ausserdaspdf : t.ausserpdf; return t.ausserdatei;
}
function zeichneFuss() {
  const an = document.activeElement?.dataset?.was, fokus = fuss.contains(document.activeElement); fuss.replaceChildren(); const knopf = (was, klasse, text, taste) => { const b = el('button', klasse, el('span', '', text)); if (taste) b.append(el('small', '', taste)); b.dataset.was = was; return b; }, zitat = s => el('b', '', fuelle(t.zitat, { t: s }));
  const satz = (muster, w) => { const e = el('div', 'sk-sag'); e.append(...muster.split(/(\{\w\})/).map(q => /^\{\w\}$/.test(q) ? w[q[1]] : q)); return e; }, esc = () => el('b', '', k.tasten.nein || 'Esc'), gesagt = () => el('div', 'sk-gehoert', symbol('mik'), el('span', '', fuelle(t.zitat, { t: lesbar(k.text) })));
  if (zustand === 'gehoert') { const s = satz(t.gleich, { k: esc() }); s.classList.add('sk-immer'); fuss.append(gesagt(), s); }
  else if (zustand === 'fragt') { if (k.text) fuss.append(gesagt()); if (k.hinweis) fuss.append(el('div', 'sk-hinweis', lesbar(k.hinweis))); fuss.append(el('div', 'sk-knoepfe', knopf('ja', 'sk-ja', '', k.tasten.ja), knopf('nein', 'sk-nein', t.nein, k.tasten.nein))); const b = beispielSatz(); if (k.sagen !== false && b && !k.text) fuss.append(satz(k.sagen?.muster || t.sagen, { a: zitat(t.ja), b: zitat(t.nein), c: zitat(b) })); }
  else if (zustand === 'beauftragt' || zustand === 'laeuft') { const b = knopf('anhalten', 'sk-anhalten', k.angehalten ? t.haeltan : t.anhalten, k.angehalten ? '' : k.tasten.nein); if (k.angehalten) b.setAttribute('aria-disabled', 'true'); fuss.append(el('div', 'sk-knoepfe', b)); if (k.text) fuss.prepend(gesagt()); }
  if (fokus) (fuss.querySelector(`[data-was="${CSS.escape(an || '')}"]`) || karte).focus({ preventScroll: true });
}
function setzeZustand(z) { zustand = z; if (!k) return; karte.classList.toggle('sk-ruhig', !['fragt', 'gehoert'].includes(z)); karte.setAttribute('aria-busy', String(['beauftragt', 'laeuft'].includes(z))); zeichneFuss(); if (z !== 'fragt' && z !== 'gehoert') for (const x of karte.querySelectorAll('.sk-x')) x.hidden = true; }

// == Platz: neben ihm, nie über ihm, höchstens der halbe Bildschirm in jede Richtung. Was nicht passt, rollt innen =============
const tief = () => typeof unten === 'function' ? unten() : innerHeight;  // Aurora wohnt über der Taskleiste: Dann liegt auch die Karte neben ihr nicht darauf
const figurOrt = () => fig || { x: innerWidth - 110, y: innerHeight * .6, r: 60 };
function rahmen(wunsch) {  // Seite, grösste Breite und grösste Höhe in Bildpunkten der Seite
  const f = figurOrt(), W = innerWidth, H = innerHeight, l = f.x - f.r - SEITLICH - RAND, r = W - f.x - f.r - SEITLICH - RAND, b = Math.min(wunsch, Math.max(W * API.anteil, Math.min(320, W - 2 * RAND))), h = Math.max(H * API.anteil, Math.min(300, H - 2 * RAND)), lieber = f.x > W / 2 ? 'links' : 'rechts', andere = lieber === 'links' ? 'rechts' : 'links', frei = { links: l, rechts: r };
  for (const s of [lieber, andere]) if (frei[s] >= b) return { s, b, h }; if (frei[lieber] >= Math.min(b, 300)) return { s: lieber, b: frei[lieber], h };
  const o = f.y - f.r - SEITLICH - RAND, u = H - f.y - f.r - SEITLICH - RAND, s = o >= u ? 'oben' : 'unten'; return { s, b: Math.min(b, W - 2 * RAND), h: Math.min(h, Math.max(o, u)) };
}
function passe() {  // so gross wie im Entwurf, wenn es passt, sonst Schritt für Schritt dichter
  if (!k) return; const s = massstab(), r = rahmen(BREITE * s), g = k.auf; seite = r.s; karte.style.zoom = s === 1 ? '' : s; karte.style.width = Math.floor(r.b / s) + 'px'; karte.style.maxHeight = Math.floor(r.h / s) + 'px';
  for (const x of ['links', 'rechts', 'oben', 'unten']) { karte.classList.toggle('sk-' + x, x === seite); pille.classList.toggle('sk-' + x, x === seite); }
  const zuviel = () => mitte.scrollHeight - mitte.clientHeight, ganz = g ? g.L.length * ZEILE + 1 : 0, liste = h => { g.hoch = h; g.liste.style.height = h + 'px'; g.mehr.hidden = ganz <= h; }; mitteMehr.hidden = true;
  karte.classList.toggle('sk-schmal', r.b / s < 380); karte.dataset.eng = 0; if (k.art !== 'dateien' && zuviel() > 1) {  // Text wird zuerst breiter, aber nur, wenn es etwas bringt. Erst dann rollt er
    const w = [BREITE, 540, 620].map(b => { karte.style.width = Math.floor(rahmen(b * s).b / s) + 'px'; return [karte.style.width, Math.max(0, zuviel())]; }), wenig = Math.min(...w.map(q => q[1])); karte.style.width = w.find(q => q[1] <= wenig + 2)[0];
  }
  for (let eng = 0; eng < (g ? 5 : 4); eng++) {
    karte.dataset.eng = eng; if (k.mitGruppen) zeichneFelder(eng); if (g) { liste(Math.min(LISTE, ganz)); if (zuviel() > 1) { const h = Math.max(Math.min(ganz, LISTE_MIN), g.hoch - zuviel() - (g.mehr.hidden ? 32 : 0)); if (h < g.hoch) liste(h); } }
    if (zuviel() <= 1) break;
  }
  if (g) zeichneListe(g); k.orte.clear(); mehrStand();
}
// Unter 600 ist jedes Blatt eine Datei. Darüber steht ein Korn für 2, 5, 10, 20 ... Dateien, und das steht da
const STUFEN = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];
function zeichneFelder(eng) {
  const n = k.alle.length, korn = n > KORN_AB, ziel = [n <= BRUCH_AB ? BRUCH_AB : 500, 300, 200][Math.min(eng, 2)], je = korn ? STUFEN.find(x => n / x <= ziel) || Math.ceil(n / ziel) : 1, art = eng >= 3 ? 'keine' : [korn, je, korn ? eng > 0 : eng].join(); k.legende.hidden = je === 1 || eng >= 3; k.legende.textContent = je > 1 ? fuelle(t.korn, { n: zahlText(je) }) : ''; if (k.felder === art) return; k.felder = art; k.blaetter = [];
  if (art === 'keine') { for (const g of k.gruppen) { g.f.replaceChildren(); for (const d of g.L) d.blatt = null; } return; }
  for (const g of k.gruppen) {
    const aus = []; for (let i = 0; i < g.L.length; i += je) { const L = g.L.slice(i, i + je), e = korn ? el('i', 'sk-d sk-korn sk-k-' + L[0].art) : blatt(L[0].art, eng ? .62 : 1), q = { e, L }; for (const d of L) d.blatt = q; faerbeBlatt(q); k.blaetter.push(q); aus.push(e); }
    g.f.className = 'sk-feld' + (korn ? ' sk-viel' : eng ? ' sk-klein' : '') + (korn && (eng > 0 || g.L.length / je > KORN_AB) ? ' sk-fein' : ''); g.f.replaceChildren(...aus);
  }
}
function lege() {
  if (!k) return; const f = figurOrt(), s = massstab(), b = karte.offsetWidth * s, h = karte.offsetHeight * s; let x, y; if (seite === 'links' || seite === 'rechts') { x = seite === 'links' ? f.x - f.r - SEITLICH - b : f.x + f.r + SEITLICH; y = ortFest ? ortFest.y : f.y - h / 2; } else { x = f.x - b / 2; y = seite === 'oben' ? f.y - f.r - SEITLICH - h : f.y + f.r + SEITLICH; }
  x = Math.round(klemme(x, RAND, Math.max(RAND, innerWidth - b - RAND))); y = Math.round(klemme(y, RAND, Math.max(RAND, tief() - h - RAND))); ortFest = { y }; const neu = `translate(${x}px,${y}px)`;
  if (platz.style.transform !== neu) { platz.style.transform = neu; k.orte.clear(); } requestAnimationFrame(() => platz.classList.remove('sk-sofort')); flaechenBald();
}
function legePille() {
  const f = figurOrt(), s = massstab(), p = pille.parentNode, r = rahmen((pille.querySelector('small') ? 520 : 420) * s); pille.style.zoom = s === 1 ? '' : s; pille.style.maxWidth = Math.floor(r.b / s) + 'px'; const b = pille.offsetWidth * s, h = pille.offsetHeight * s; for (const x of ['links', 'rechts', 'oben', 'unten']) pille.classList.toggle('sk-' + x, x === r.s);
  const x = r.s === 'links' ? f.x - f.r - SEITLICH - b : r.s === 'rechts' ? f.x + f.r + SEITLICH : f.x - b / 2, y = r.s === 'oben' ? f.y - f.r - SEITLICH - h : r.s === 'unten' ? f.y + f.r + SEITLICH : f.y - h / 2; p.style.transform = `translate(${Math.round(klemme(x, RAND, Math.max(RAND, innerWidth - b - RAND)))}px,${Math.round(klemme(y, RAND, Math.max(RAND, tief() - h - RAND)))}px)`; flaechenBald();
}
function figur(x, y, r = 60) {
  if (![x, y, r].every(Number.isFinite)) return; if (fig && Math.abs(fig.x - x) < 1 && Math.abs(fig.y - y) < 1 && fig.r === r) return; fig = { x, y, r }; if (!platz || zustand === 'zu') return; if (zustand === 'fertig') return legePille(); ortFest = null; passe(); lege(); schone();
}
// Ein Ja zählt erst, wenn die Karte da ist und ruhig steht. Rückt der Knopf, beginnt die Frist von vorn: Sonst träfe ein Klick, der etwas anderem galt, plötzlich das Ja
function schone() { ruhigAb = performance.now() + SCHONFRIST_MS; clearTimeout(uhr.reif); uhr.reif = setTimeout(meldeFlaechen, SCHONFRIST_MS + 10); flaechenBald(); }
const reif = () => performance.now() >= ruhigAb;
function umbau(tun) { const ja = fuss.querySelector('.sk-ja'), a = ja?.getBoundingClientRect(); tun(); passe(); lege(); const n = fuss.querySelector('.sk-ja'), c = n?.getBoundingClientRect(); if (!a || !c || Math.abs(a.top - c.top) > 1 || Math.abs(a.left - c.left) > 1) schone(); flaechenBald(); }

// == Rollen: Unter jedem Teil, der nicht ganz passt, steht ein Knopf. So geht es auch ohne Mausrad ===============================
function mehrKnopf(name) { const b = el('button', 'sk-mehr', el('span'), symbol('runter')); b.dataset.was = 'weiter:' + name; b.hidden = true; return b; }
function mehrEiner(b, r, unten) { const rest = r.scrollHeight - r.clientHeight - r.scrollTop, rollt = r.scrollHeight - r.clientHeight > 1; b.hidden = !rollt; if (!rollt) return; const ende = rest <= 1; b.classList.toggle('sk-hoch', ende); b.firstChild.textContent = ende ? t.hoch : unten(); }
function mehrStand() {
  if (!k) return; mehrEiner(mitteMehr, mitte, () => k.art === 'nachrichten' ? t.weiternachrichten : k.art === 'befehle' ? t.weiterbefehle : t.weitergruppen);
  const g = k.auf; if (g) mehrEiner(g.mehr, g.liste, () => { const n = g.L.length - Math.floor((g.liste.scrollTop + g.liste.clientHeight + 4) / ZEILE); return n < 1 ? t.weitergruppen : fuelle(mz(t.weiterdateien, n), { n: zahlText(n) }); });
}
function blaettere(r) { const ende = r.scrollHeight - r.clientHeight - r.scrollTop <= 1; r.scrollTo({ top: ende ? 0 : r.scrollTop + r.clientHeight - (r === mitte ? 40 : ZEILE), behavior: ruhig() ? 'auto' : 'smooth' }); }

// == Eine Gruppe aufklappen. Auch bei 5000 Zeilen stehen nur die sichtbaren im Dokument ==========================================
function faltZu() { const g = k.auf; if (!g) return; g.kopf.setAttribute('aria-expanded', 'false'); g.kopf.removeAttribute('aria-controls'); g.e.classList.remove('sk-auf'); g.liste.remove(); g.mehr.remove(); g.liste = g.mehr = null; k.auf = null; }
function klappe(g, auf = k.auf !== g) {
  if (auf === (k.auf === g)) return; umbau(() => {
    faltZu();
    if (auf) { k.auf = g; k.aktiv = 0; g.von = -1; g.liste = el('div', 'sk-liste', el('div', 'sk-hoehe')); g.liste.id = 'sk-liste'; g.liste.tabIndex = 0; g.liste.setAttribute('role', 'listbox'); g.liste.setAttribute('aria-multiselectable', 'true'); g.liste.setAttribute('aria-label', `${g.b.textContent}. ${t.liste}`); g.liste.firstChild.style.height = g.L.length * ZEILE + 1 + 'px'; g.mehr = mehrKnopf('liste'); g.kopf.setAttribute('aria-expanded', 'true'); g.kopf.setAttribute('aria-controls', 'sk-liste'); g.e.append(g.liste, g.mehr); g.e.classList.add('sk-auf'); g.liste.addEventListener('scroll', () => { zeichneListe(g); mehrStand(); flaechenBald(); }, { passive: true }); }
  });
  if (auf && mitte.scrollHeight - mitte.clientHeight > 1) { const m = mitte.getBoundingClientRect(), q = g.e.getBoundingClientRect(); if (q.bottom > m.bottom) mitte.scrollTop += Math.min(q.bottom - m.bottom, q.top - m.top); mehrStand(); } melde({ art: 'gruppe', id: k.id, gruppe: g.id, offen: auf });
}
function zeichneListe(g, neu = false) {
  if (!g.liste) return; const von = Math.max(0, Math.floor(g.liste.scrollTop / ZEILE) - 3), bis = Math.min(g.L.length, von + Math.ceil(g.hoch / ZEILE) + 7); if (!neu && von === g.von && bis === g.bis) return; g.von = von; g.bis = bis;
  g.liste.firstChild.replaceChildren(...g.L.slice(von, bis).map((d, j) => { const z = zeile(d), i = von + j; z.style.transform = `translateY(${i * ZEILE}px)`; z.id = 'sk-z-' + d.i; z.setAttribute('role', 'option'); z.setAttribute('aria-posinset', i + 1); z.setAttribute('aria-setsize', g.L.length); z.classList.toggle('sk-aktiv', i === k.aktiv); return z; })); const a = g.L[k.aktiv]; if (a && k.aktiv >= von && k.aktiv < bis) g.liste.setAttribute('aria-activedescendant', 'sk-z-' + a.i); else g.liste.removeAttribute('aria-activedescendant');
}
function aktiviere(g, i) { k.aktiv = klemme(i, 0, g.L.length - 1); const o = k.aktiv * ZEILE, r = g.liste; if (o < r.scrollTop) r.scrollTop = o; else if (o + ZEILE > r.scrollTop + r.clientHeight) r.scrollTop = o + ZEILE - r.clientHeight; zeichneListe(g, true); mehrStand(); }

// == Herausnehmen und wieder hineinnehmen ===================================================================================
function zeigeRaus(L) { const B = new Set(); for (const d of L) { d.rausSicht = d.raus; if (d.blatt) B.add(d.blatt); if (d.zeile) faerbeZeile(d.zeile, d); } B.forEach(faerbeBlatt); if (k.auf && L.some(d => d.i >= k.auf.L[0].i && d.i <= k.auf.L.at(-1).i)) zeichneListe(k.auf, true); }
function wechsle(d) { if (!d || !['fragt', 'gehoert'].includes(zustand) || k.raeumt) return; d.raus = !d.raus; zeigeRaus([d]); stand(true); flaechenBald(); melde({ art: d.raus ? 'heraus' : 'hinein', id: k.id, eintrag: d.id }); }
const finde = ids => { const aus = []; for (const i of new Set(ids || [])) { const d = k.nach.get(i); if (d) aus.push(d); } return aus; };
async function nimmHeraus(ids, satz, { los: gleich = true } = {}) {  // "Ja, ausser die PDFs": gültig ist es sofort, zu sehen der Reihe nach
  if (!k || !['fragt', 'gehoert'].includes(zustand)) return; const nr = lauf, L = finde(ids).filter(d => !d.raus); for (const d of L) d.raus = true; k.raeumt++; if (satz) gehoert(satz, { los: gleich }); schone();
  if (satz && !ruhig()) await warte(500); const je = Math.max(1, Math.ceil(L.length / LUFT_MAX)), takt = ruhig() ? 0 : L.length > 60 ? 20 : L.length > 20 ? 40 : 110;
  for (let i = 0; i < L.length; i += ruhig() ? L.length : je) { if (nr !== lauf) return; const teil = L.slice(i, ruhig() ? L.length : i + je), e = blattVon(teil[0]); if (e && !ruhig() && k.inLuft < LUFT_MAX) hinaus(ort(e), teil[0].art); zeigeRaus(teil); stand(); zaehle(k.alle.filter(d => !d.rausSicht).length, 0); schone(); if (takt) await warte(takt); }
  if (nr !== lauf) return; stand(true); if (!ruhig() && L.length) await warte(satz ? 420 : 120); if (nr !== lauf) return; k.raeumt--; flaechenBald(); if (!k.raeumt && k.danach) { const f = k.danach; k.danach = null; f(); }
}
function nimmHinein(ids) { if (!k || !['fragt', 'gehoert'].includes(zustand)) return; const L = finde(ids).filter(d => d.raus); for (const d of L) d.raus = false; zeigeRaus(L); stand(true); flaechenBald(); }
function gehoert(text, { los: gleich = true } = {}) { if (!k || !['fragt', 'gehoert'].includes(zustand)) return; k.text = String(text ?? ''); umbau(() => { setzeZustand(k.text && gleich ? 'gehoert' : 'fragt'); stand(); }); }

function hinweis(text) { if (!k || zustand !== 'fragt' || (k.hinweis || '') === (text || '')) return; k.hinweis = String(text || ''); umbau(() => { zeichneFuss(); stand(); }); }  // etwas, das er jetzt wissen muss, über den Knöpfen: warum sein Ja eben nicht zählte

// == Los: Die Blätter fliegen im Takt dessen, was der Kern meldet ============================================================
function los(ids) {
  if (!k || !['fragt', 'gehoert', 'beauftragt'].includes(zustand)) return; if (k.raeumt) { k.danach = () => los(ids); return; }
  if (ids) { const soll = new Set(finde(ids)); if (!soll.size) return; for (const d of k.alle) d.raus = !soll.has(d); zeigeRaus(k.alle.filter(d => d.raus !== d.rausSicht)); }  // Was wirklich geht, weiss der Kern
  k.L = drin(); if (!k.L.length) return; umbau(() => { faltZu(); k.text = ''; setzeZustand('laeuft'); stand(); titelE.textContent = wort('laeuft', k.L.length); for (const g of k.gruppen) if (g.kopf) g.kopf.setAttribute('aria-disabled', 'true'); });
  zaehle(k.L.length, 0); if (k.schlange.length || k.schluss) pumpe();
}
function fortschritt(ids) {  // nur die neuen oder alle bisherigen, beides geht
  if (!k || !['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(zustand)) return; const neu = finde(ids).filter(d => !d.erledigt); for (const d of neu) d.erledigt = true; if (!neu.length) return; if (zustand !== 'laeuft' && !k.danach) los(); k.schlange.push(...neu); k.spitze = Math.max(k.spitze, k.schlange.length); pumpe();
}
function pumpe() {
  if (zustand !== 'laeuft' || k.pumpt) return; const nr = lauf; k.pumpt = true;
  const schritt = () => {
    if (nr !== lauf) return; if (!k.schlange.length) { k.pumpt = false; k.spitze = 0; if (k.schluss && !k.inLuft) abschluss(); return; }
    const alles = ruhig(), n = alles ? k.schlange.length : Math.max(1, Math.ceil(k.spitze / 46), k.schluss ? Math.ceil(k.schlange.length / 40) : 0), teil = k.schlange.splice(0, n), e = blattVon(teil[0]);
    if (k.mitGruppen || k.art === 'dateien') { const von = e && ort(e); zeigeWeg(teil); if (von && !alles && k.inLuft < LUFT_MAX) hinein(von, teil[0].art); } else for (const d of teil) { d.wegSicht = true; hake(d); }
    zaehle(k.L.filter(d => !d.wegSicht).length, 0); const m = k.L.length; setTimeout(schritt, alles ? 0 : m > 60 ? 30 : m > 10 ? 38 : 130);
  }; schritt();
}
function zeigeWeg(L, weg = true) { const B = new Set(); for (const d of L) { d.wegSicht = weg; if (d.blatt) B.add(d.blatt); if (!k.mitGruppen && d.eigen) B.add(d.eigen); } B.forEach(faerbeBlatt); }
function hake(d) { const z = d.zeile; if (!z || z.querySelector('.sk-ok')) return; if (k.art === 'befehle') z.firstChild.replaceChildren(symbol('ok', 'sk-ok')); else z.querySelector('.sk-x').before(symbol('ok', 'sk-ok')); }
function fertig(d = {}) {  // { anzahl, rueckgaengig, abgebrochen }: Die Zahl kommt vom Kern, der Rest ist, was geplant war und nicht geschah
  if (!k || !['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(zustand)) return; k.schluss = { ...d }; if (zustand !== 'laeuft' && !k.danach) los(); if (zustand === 'laeuft' && !k.pumpt && !k.inLuft) abschluss();
}
async function abschluss() {
  if (zustand !== 'laeuft') return; const nr = lauf, s = k.schluss, n = k.L.length, gemeldet = k.L.filter(d => d.erledigt).length, da = Number.isInteger(s.anzahl) ? klemme(s.anzahl, 0, n) : gemeldet, rest = n - da; zustand = 'fertig'; k.da = da; if (!ruhig() && k.art !== 'dateien') await warte(260); if (nr !== lauf) return;
  karte.classList.remove('sk-da'); zurueckgeben(); await warte(ruhig() ? 0 : 160); if (nr !== lauf) return; const w = { n: zahlText(da), r: zahlText(rest), da: daWort(), ding: mz(t.ding[k.art], da) };
  let text = !rest ? fuelle(t.ganz, w) : s.abgebrochen ? da ? fuelle(mz(t.abbruch, rest), w) : t.garabbruch : da ? fuelle(t.teil, { ...w, nicht: wort('nicht', rest) }) : fuelle(t.garnicht, { ...w, ding: mz(t.ding[k.art], rest), nicht: wort('nicht', rest) }), klein = '';
  if (rest && !s.abgebrochen && gemeldet === da) { const L = k.L.filter(d => !d.erledigt), name = L.slice(0, 2).map(d => kurz(d.name ?? d.befehl)); klein = [name.join(', '), L.length > 2 ? fuelle(mz(t.undweitere, L.length - 2), { n: zahlText(L.length - 2) }) : ''].filter(Boolean).join(' '); }
  zeigePille(rest ? s.abgebrochen ? 'halt' : 'fehl' : 'ok', text, klein, !!s.rueckgaengig && da > 0);
}
function zeigePille(zeichen, text, klein = '', knopf = false) {
  const s = el('span', '', text); if (klein) s.append(el('small', '', klein)); pille.replaceChildren(symbol(zeichen), s); pille.classList.toggle('sk-teil', zeichen !== 'ok'); if (knopf) { const b = el('button', '', symbol('zurueck'), el('span', '', t.rueckgaengig)); b.dataset.was = 'rueckgaengig'; pille.append(b); } legePille(); pille.offsetWidth; pille.parentNode.classList.remove('sk-sofort'); pille.classList.add('sk-da'); flaechenBald();
}
async function rueckgaengig(ids) {  // erst wenn der Kern sagt, dass sie wieder da sind
  if (!k || zustand !== 'fertig' || !k.L) return; const nr = ++lauf, L = ids ? finde(ids).filter(d => k.L.includes(d)) : k.L.filter(d => d.erledigt || d.wegSicht), rest = Math.max(0, (k.da ?? L.length) - L.length); zustand = 'zurueck'; pille.classList.remove('sk-da');
  const satz = n => fuelle(mz(t.zurueck, n), { ding: mz(t.ding[k.art], n) }); if (k.art === 'dateien' && !ruhig() && L.length) {
    fuss.replaceChildren(); titelE.textContent = satz(L.length); kleinE.textContent = ''; k.gezeigt = 0; zahlE.textContent = '0'; karte.classList.add('sk-ruhig'); passe(); lege(); karte.classList.add('sk-da'); await warte(120); if (nr !== lauf) return; const je = Math.max(1, Math.ceil(L.length / 40)), alle = [], start = figurOrt(); let da = 0;
    for (let i = 0; i < L.length; i += je) { if (nr !== lauf) return; const teil = L.slice(i, i + je), e = blattVon(teil[0]), an = () => { if (nr !== lauf) return; zeigeWeg(teil, false); da += teil.length; zaehle(da, 0); }; if (e && k.inLuft < LUFT_MAX) alle.push(fliege([start.x, start.y + 6], ort(e), teil[0].art, { zurueck: true, ms: 480 }).then(an)); else an(); await warte(24); }
    await Promise.all(alle); await warte(900); if (nr !== lauf) return; karte.classList.remove('sk-da'); await warte(160); if (nr !== lauf) return;
  }
  zustand = 'fertig'; zeigePille(rest ? 'fehl' : 'ok', rest ? fuelle(t.zurueckteil, { n: zahlText(L.length), r: zahlText(rest) }) : `${zahlText(L.length)} ${satz(L.length)}`); k.L = null; setTimeout(() => { if (nr === lauf) weg(); }, 3200);
}
async function nein() {
  if (zustand === 'laeuft' || zustand === 'beauftragt') { if (k.angehalten) return; k.angehalten = true; zeichneFuss(); flaechenBald(); melde({ art: 'nein', id: k.id }); return; }  // ob er noch anhalten konnte, sagt der Kern mit fertig({ abgebrochen: true })
  if (zustand !== 'fragt' && zustand !== 'gehoert') return; const nr = ++lauf, id = k.id; zustand = 'fertig'; k.L = null; karte.classList.remove('sk-da'); zurueckgeben(); raeumeLuft(); melde({ art: 'nein', id }); if (nr !== lauf) return; await warte(ruhig() ? 0 : 160); if (nr !== lauf) return; zeigePille('halt', t.verworfen); await warte(1900); if (nr === lauf) weg();
}
const zurueckgeben = () => { if (karte.contains(document.activeElement)) { if (vorher?.isConnected && vorher !== document.body) vorher.focus({ preventScroll: true }); else document.activeElement.blur(); } vorher = null; };
function raeumeLuft() { luft?.replaceChildren(); if (k) k.inLuft = 0; }
function raeume() { raeumeLuft(); if (k) { k.auf = null; } }
function weg() { if (!platz) return; lauf++; zahlLauf++; zurueckgeben(); zustand = 'zu'; karte.classList.remove('sk-da'); pille.classList.remove('sk-da'); raeumeLuft(); flaechenBald(); }

// == Flug: nur Verschieben, Skalieren und Durchsichtigkeit, höchstens 45 zugleich ================================================
const blattVon = d => (d.blatt || (!k.mitGruppen ? d.eigen : null))?.e || (k.mitGruppen ? k.gruppen.find(g => g.L.includes(d))?.kopf : d.zeile);
function ort(e) { let o = k.orte.get(e); if (!o) { const a = e.getBoundingClientRect(), m = mitte.getBoundingClientRect(); o = [a.left + a.width / 2, klemme(a.top + a.height / 2, m.top, m.bottom)]; k.orte.set(e, o); } return o; }
function steigeAuf(art, bilder, ablauf) {
  const e = el('div', 'sk-flug', blatt(art, 1)), q = k; luft.append(e); q.inLuft++; const an = e.animate(bilder, { fill: 'both', ...ablauf }), ms = ablauf.duration;
  return Promise.race([an.finished.catch(() => {}), warte(ms + 400)]).then(() => { if (e.isConnected) { e.remove(); q.inLuft--; } });  // die Uhr daneben, falls das Fenster gerade verdeckt ist und nichts zeichnet
}
function fliege([x0, y0], [x1, y1], art, { ms = 620, zurueck = false } = {}) {  // eine Bogenbahn. Zurück ist dieselbe, nur rückwärts
  const [ax, ay, bx, by] = zurueck ? [x1, y1, x0, y0] : [x0, y0, x1, y1], cx = ax + (bx - ax) * .45, cy = Math.min(ay, by) - 46 - Math.abs(by - ay) * .25, w = (Math.random() - .5) * 120, bilder = Array.from({ length: 9 }, (_, i) => { const u = i / 8, v = 1 - u; return { transform: `translate(${(v * v * ax + 2 * u * v * cx + u * u * bx).toFixed(1)}px,${(v * v * ay + 2 * u * v * cy + u * u * by).toFixed(1)}px) translate(-50%,-50%) rotate(${(w * u).toFixed(1)}deg) scale(${(1 - .74 * u ** 2.2).toFixed(3)})`, opacity: u < .97 ? 1 : 0 }; });
  return steigeAuf(art, bilder, { duration: ms, easing: 'cubic-bezier(.45,.05,.7,.6)', direction: zurueck ? 'reverse' : 'normal' });
}
function hinein(von, art) { const nr = lauf, f = figurOrt(); fliege(von, [f.x, f.y + 6], art).then(() => { if (nr !== lauf) return; try { API.schluck?.(1 - k.gezeigt / k.L.length); } catch (e) { console.error(e); } if (k.schluss && !k.inLuft && !k.pumpt) abschluss(); }); }
function hinaus([x, y], art) { const s = seite === 'rechts' ? 1 : -1; steigeAuf(art, [{ transform: `translate(${x}px,${y}px) translate(-50%,-50%)`, opacity: 1 }, { transform: `translate(${x + s * 26}px,${y - 34}px) translate(-50%,-50%) scale(1.25) rotate(${s * 8}deg)`, opacity: 1, offset: .35 }, { transform: `translate(${x + s * 150}px,${y - 60}px) translate(-50%,-50%) rotate(${s * 24}deg)`, opacity: 0 }], { duration: 760, easing: 'cubic-bezier(.3,.1,.3,1)' }); }

// == Maus und Tastatur ======================================================================================================
function klick(was) {  // dieselbe Stelle für den Browser und für den Kern, der den Klick auf eine gemeldete Fläche gefangen hat
  if (!k || zustand === 'zu') return false; const [name, ...r] = String(was).split(':'), rest = r.join(':');
  if (name === 'ja') { if (zustand !== 'fragt' || !reif() || k.raeumt || !drin().length) return false; const ids = drin().map(d => d.id); setzeZustand('beauftragt'); titelE.textContent = t.moment; flaechenBald(); melde({ art: 'ja', id: k.id, ids }); return true; }
  if (name === 'nein') { if (zustand !== 'fragt' || !reif()) return false; nein(); return true; } if (name === 'anhalten') { nein(); return true; }
  if (name === 'gruppe') { const g = k.gruppen.find(q => String(q.id) === rest); if (!g || !['fragt', 'gehoert'].includes(zustand)) return false; klappe(g); return true; }
  if (name === 'zeile') { const d = k.alle.find(q => String(q.id) === rest); if (!d) return false; if (k.auf) k.aktiv = Math.max(0, k.auf.L.indexOf(d)); wechsle(d); return true; }
  if (name === 'weiter') { blaettere(rest === 'liste' && k.auf ? k.auf.liste : mitte); return true; }
  if (name === 'rueckgaengig') { const b = pille.querySelector('button'); if (zustand !== 'fertig' || !b || b.getAttribute('aria-disabled') === 'true') return false; b.setAttribute('aria-disabled', 'true'); flaechenBald(); melde({ art: 'rueckgaengig', id: k.id }); return true; } return false;
}
const fokusse = () => [...(zustand === 'fertig' ? pille : karte).querySelectorAll('button,[tabindex="0"]')].filter(e => e.tabIndex >= 0 && e.offsetParent && e.getAttribute('aria-disabled') !== 'true');
function druck(taste, um = false, wiederholt = false) {  // wahr, wenn die Karte die Taste gebraucht hat
  if (!k || zustand === 'zu' || zustand === 'zurueck') return false; if (taste === 'Escape' || taste === 'Esc') { if (!['fragt', 'gehoert', 'beauftragt', 'laeuft'].includes(zustand)) return false; nein(); return true; }
  const a = document.activeElement, innen = karte.contains(a) || pille.contains(a), F = fokusse(), g = k.auf, L = g?.liste === a ? g : null; if (!innen && taste !== 'Tab') return false;
  const nimm = e => { if (!e) return false; tasten = true; karte.classList.add('sk-tasten'); pille.classList.add('sk-tasten'); e.focus({ preventScroll: true }); if (mitte.contains(e)) e.scrollIntoView({ block: 'nearest' }); return true; };
  if (taste === 'Tab') { if (!F.length || (!innen && a && a !== document.body)) return false; const i = F.indexOf(a), j = i < 0 ? um ? F.length - 1 : 0 : i + (um ? -1 : 1); return nimm(F[(j + F.length) % F.length]); }
  if (L) { const s = Math.max(1, Math.floor(L.hoch / ZEILE) - 1), z = { ArrowDown: k.aktiv + 1, ArrowUp: k.aktiv - 1, PageDown: k.aktiv + s, PageUp: k.aktiv - s, Home: 0, End: L.L.length - 1 }[taste]; if (z !== undefined) { if (z < 0 && taste === 'ArrowUp') return nimm(L.kopf); nimm(L.liste); aktiviere(L, z); return true; } if ([' ', 'Enter', 'Delete'].includes(taste)) { if (!wiederholt) wechsle(L.L[k.aktiv]); return true; } if (taste === 'ArrowLeft') { nimm(L.kopf); klappe(L, false); return true; } return false; }
  const h = k.mitGruppen ? k.gruppen.find(q => q.kopf === a) : null;
  if (h) { if (taste === 'ArrowRight') { if (k.auf !== h) klappe(h, true); else nimm(h.liste); return true; } if (taste === 'ArrowLeft') { klappe(h, false); return true; } if (taste === 'ArrowDown') return k.auf === h ? nimm(h.liste) : nimm(k.gruppen[h.nr + 1]?.kopf) || true; if (taste === 'ArrowUp') return nimm(k.gruppen[h.nr - 1]?.kopf) || true; }
  if (taste === 'ArrowDown' || taste === 'ArrowUp') { if (a?.classList.contains('sk-x')) { const X = [...mitte.querySelectorAll('.sk-x')]; return nimm(X[X.indexOf(a) + (taste === 'ArrowDown' ? 1 : -1)]) || true; } if (a === karte) { mitte.scrollBy({ top: taste === 'ArrowDown' ? 60 : -60 }); return true; } return false; }
  if (taste === 'Enter' || taste === ' ') { const was = a?.dataset?.was; if (!was) return false; if (!wiederholt) klick(was); return true; } return false;  // eine gehaltene Taste ist kein Ja
}

// Alle Knöpfe, die gerade gelten, in Bildpunkten der Seite (nicht des Bildschirms). Was unter dem Rand einer Liste liegt, ist abgeschnitten
function flaechen() {
  if (!k || zustand === 'zu' || zustand === 'zurueck') return []; const aus = [], nimm = (e, ...r) => { const q = e.getBoundingClientRect(); let l = q.left, o = q.top, re = q.right, u = q.bottom; for (const x of r) { const c = x.getBoundingClientRect(); l = Math.max(l, c.left); re = Math.min(re, c.right); o = Math.max(o, c.top); u = Math.min(u, c.bottom); } if (re - l >= 6 && u - o >= 6) aus.push({ was: e.dataset.was, x: Math.round(l), y: Math.round(o), b: Math.round(re - l), h: Math.round(u - o) }); };
  if (zustand === 'fertig') { const b = pille.querySelector('button'); if (b && pille.classList.contains('sk-da') && b.getAttribute('aria-disabled') !== 'true') nimm(b); return aus; }
  for (const e of fuss.querySelectorAll('[data-was]')) if (e.getAttribute('aria-disabled') !== 'true' && (e.dataset.was === 'anhalten' || reif())) nimm(e); if (!mitteMehr.hidden) nimm(mitteMehr); if (!['fragt', 'gehoert'].includes(zustand)) return aus;
  if (k.auf) { if (!k.auf.mehr.hidden) nimm(k.auf.mehr, mitte); if (!k.raeumt) for (const z of k.auf.liste.querySelectorAll('.sk-z')) nimm(z, k.auf.liste, mitte); } if (k.mitGruppen) for (const g of k.gruppen) nimm(g.kopf, mitte); else if (!k.raeumt) for (const z of mitte.querySelectorAll('.sk-z,:is(.sk-n,.sk-c) .sk-x')) nimm(z, mitte); return aus;
}
const uhr = {};
function meldeFlaechen() { const l = flaechen(), s = JSON.stringify(l); if (s === flaechenAlt) return; flaechenAlt = s; melde({ art: 'flaechen', id: k?.id ?? null, flaechen: l }); }  // nur wenn sich etwas geändert hat
function flaechenBald(ms = 280) { uhr.gleich ||= setTimeout(() => { uhr.gleich = 0; meldeFlaechen(); }, 0); clearTimeout(uhr.danach); uhr.danach = setTimeout(meldeFlaechen, ms); }  // gleich, und nochmals, wenn alles angekommen ist
function maus(x, y) { if (!k) return ''; const f = flaechen().find(q => x >= q.x && x <= q.x + q.b && y >= q.y && y <= q.y + q.h), e = f && [...karte.querySelectorAll('[data-was]'), ...pille.querySelectorAll('[data-was]')].find(q => q.dataset.was === f.was); if (druff !== e) { druff?.classList.remove('sk-drauf'); e?.classList.add('sk-drauf'); druff = e; } return f?.was || ''; }
function rolle(x, y, dy) { if (!k || !karte.classList.contains('sk-da')) return false; for (const r of [k.auf?.liste, mitte]) { if (!r) continue; const q = r.getBoundingClientRect(); if (x < q.left || x > q.right || y < q.top || y > q.bottom || r.scrollHeight - r.clientHeight <= 1) continue; const vor = r.scrollTop; r.scrollTop += dy; if (r.scrollTop !== vor) return true; } return false; }
const lage = () => ({ zustand, id: k?.id ?? null, ids: k ? (k.L || drin()).map(d => d.id) : [], zahl: k?.gezeigt ?? 0, luft: k?.inLuft ?? 0, reif: zustand === 'fragt' && reif() && !k.raeumt, eng: k ? +karte.dataset.eng : 0 });

Object.assign(API, { zeige, nimmHeraus, nimmHinein, gehoert, hinweis, los, fortschritt, fertig, rueckgaengig, weg, figur, flaechen, klick, maus, rolle, taste: (name, { um = false, wiederholt = false } = {}) => druck(name, um, wiederholt), lage, TEXTE }); window.SAMMELKARTE = API;
})();
