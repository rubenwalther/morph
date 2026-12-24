// Ein erfundener Kern, damit man die App ohne Morph ansehen und bedienen kann: app.html#beispiel/start, /einstellungen/stimme, /protokoll, /einrichten (oder beispiel.html).
// Ohne "#beispiel" tut diese Datei nichts. Sie zeigt zugleich, welche Nachricht worauf antwortet. Alle Namen und Daten sind ausgedacht.
(() => {
if (!location.hash.startsWith('#beispiel')) return;
const an = d => window.nachricht(d), nach = (ms, d) => setTimeout(() => typeof d === 'function' ? d() : an(d), ms), frage = new URLSearchParams(location.search), en = frage.get('sprache') === 'en';
let nr = 5, lauf = 0, misst = 0, letzteEsc = 0, werte = {
  name: 'Juno', nutzer: '', anrede: frage.get('anrede') || 'sie', sprache: en ? 'en' : 'de', 'mund.an': true, 'mund.stimme': 'google:Algenib', 'mund.tempo': 1, 'ohr.hoert': 'name', 'ohr.mikrofon': '', 'tasten.sprechen': 'rshift', 'ohr.woerter': 'Kubernetes, Urnersee, Fourier', 'ohr.zweisprachig': true,
  'buehne.aussehen': frage.get('ton') || 'dunkel', 'buehne.schrift': +frage.get('schrift') || 1, 'buehne.figur': 1, 'buehne.zeiger': true, 'buehne.videomodus': false, 'buehne.video_stumm': true, 'buehne.video_untertitel': true, 'freigabe.karten': frage.get('karten') || 'immer', 'freigabe.countdown_s': 3, 'freigabe.countdown_nur_mit_taste': true, 'freigabe.ja_ohne_taste': false, 'freigabe.einstellungen_nur_mit_taste': true, 'pfoertner.zahlwoerter': true,
  'gehirn.weg': 'api', 'gehirn.modell': 'claude-sonnet-5-5', 'gehirn.gruendlichkeit': 'low', 'gehirn.konto': 'privat', 'kosten.je_auftrag': 1, 'kosten.je_tag': 5, 'kosten.je_monat': 40, 'augen.bildschirm': 'maus', 'app.autostart': true, 'dauer.immer': false, 'schwarm.max_helfer': 4, 'verbinden.an': false,
};
const wahl = {
  'mund.stimme': [{ wert: 'google:Algenib', name: en ? 'Calm and deep' : 'Ruhig und tief' }, { wert: 'google:Kore', name: en ? 'Bright and awake' : 'Hell und wach' }, { wert: 'windows:Beispiel', name: 'Windows' }, { wert: 'piper:beispiel', name: en ? 'Matter-of-fact' : 'Sachlich', mb: 114 }],
  'ohr.mikrofon': [{ wert: 'headset', name: 'Headset (USB)' }, { wert: 'kamera', name: en ? 'Webcam microphone' : 'Mikrofon der Kamera' }],
  'gehirn.modell': [{ wert: 'claude-haiku-5-5', name: 'Haiku 5.5' }, { wert: 'claude-sonnet-5-5', name: 'Sonnet 5.5', empfohlen: true }, { wert: 'claude-opus-5-6', name: 'Opus 5.6' }, { wert: 'claude-fable-5-2', name: 'Fable 5.2' }], 'gehirn.weg': [{ wert: 'api' }, { wert: 'abo', fehlt: true }, { wert: 'lokal', fehlt: true }], 'gehirn.konto': [],
};
let zuletzt = en ? [{ nr: 4, text: 'Put the invoice into the folder Receipts', wann: '11:42', wie: 'fertig' }, { nr: 3, text: 'Sent a mail to the property management', wann: '10:15', wie: 'fertig' }, { nr: 2, text: 'Compare flights to Lisbon', mehr: 'You stopped it at the third page.', wann: '09:58', wie: 'angehalten' }, { nr: 1, text: 'Set up the printer', mehr: 'You have to enter the password yourself.', wann: '17:20', wie: 'fehler', tag: 'gestern' }]
  : [{ nr: 4, text: 'Rechnung in den Ordner Belege gelegt', wann: '11:42', wie: 'fertig' }, { nr: 3, text: 'Mail an die Hausverwaltung geschickt', wann: '10:15', wie: 'fertig' }, { nr: 2, text: 'Flüge nach Lissabon vergleichen', mehr: 'Bei der dritten Seite angehalten.', wann: '09:58', wie: 'angehalten' }, { nr: 1, text: 'Drucker einrichten', mehr: 'Das Passwort müssen Sie selbst eingeben.', wann: '17:20', wie: 'fehler', tag: 'gestern' }];
const lage = (zustand, dazu = {}) => an({ art: 'lage', zustand, mikrofon: mik, ...dazu }); let mik = frage.get('mikrofon') || 'name';
const zeit = () => new Date().toTimeString().slice(0, 5), log = (text, klasse) => an({ art: 'protokoll', neu: true, zeilen: [{ zeit: new Date().toTimeString().slice(0, 8), text, klasse }] });
function arbeite(text) {
  clearTimeout(lauf); lage('denkt', { tut: text, schritt: en ? 'First look' : 'Ich sehe mich um' }); log('> ' + text, 'hinweis');
  lauf = nach(1800, () => { lage('denkt', { tut: text, schritt: en ? 'Step two of three' : 'Schritt zwei von drei' }); lauf = nach(2200, () => { zuletzt = [{ nr: nr++, text, wann: zeit(), wie: 'fertig' }, ...zuletzt]; an({ art: 'zuletzt', eintraege: zuletzt }); lage('ruht'); log('[fertig] ' + text); }); });
}
const TUT = {
  auftrag: d => arbeite(d.text), nochmal: d => arbeite((zuletzt.find(z => z.nr === d.nr) || zuletzt[0]).text), einschalten: () => lage('ruht'),
  anhalten: () => { clearTimeout(lauf); lage('gestoppt'); nach(1600, () => lage('ruht')); }, mikrofon: d => { mik = d.auf; lage('ruht'); },
  anhoeren: d => { an({ art: 'stimme_spielt', stimme: d.stimme }); clearTimeout(TUT.u); if (d.stimme) TUT.u = nach(2600, { art: 'stimme_spielt', stimme: '' }); }, stimme_laden: d => { wahl['mund.stimme'].find(s => s.wert === d.stimme).mb = 0; nach(900, { art: 'einstellungen', wahl: { 'mund.stimme': wahl['mund.stimme'] } }); },
  rufprobe: d => { clearTimeout(TUT.r); if (d.an) TUT.r = nach(2200, { art: 'gerufen', gehoert: true }); }, pegel: d => { clearInterval(misst); if (d.an) misst = setInterval(() => an({ art: 'pegel', wert: Math.max(0, .35 + .35 * Math.sin(performance.now() / 210) * Math.sin(performance.now() / 730)) }), 80); else an({ art: 'pegel', wert: 0 }); },
  taste_waehlen: d => { TUT.w = d.an; }, verbinden: d => { wahl['gehirn.weg'].find(w => w.wert === d.weg).fehlt = false; werte['gehirn.weg'] = d.weg; nach(700, { art: 'einstellungen', werte: { 'gehirn.weg': d.weg }, wahl: { 'gehirn.weg': wahl['gehirn.weg'] } }); },
  pruefen: () => log(en ? 'Checking myself' : 'Ich prüfe mich'), bericht: () => an({ art: 'meldung', text: en ? 'Report saved' : 'Bericht gespeichert' }), protokoll_ordner: () => {}, neustart: () => { lage('aus'); nach(1500, () => lage('ruht')); },
};
// Der erste Start: Im Ernst führt ihn das Gespräch (kennenlernen.py), hier spielt G den Teil davon, den man zum Ansehen braucht
const G = {
  alle: () => ['hallo', 'name', 'anrede', 'stimme', 'aussehen', ...(frage.get('schritt') === 'denken' ? ['denken'] : []), 'auftrag', 'anhalten', 'nie'], e: { gang: 0 }, stimme: 1, uhr: 0,
  wahl: s => ({ name: ['Nova', 'Atlas', 'Kepler'].map(n => ({ id: n, name: n })), anrede: en ? [] : ['sie', 'du'].map(v => ({ id: v, gewaehlt: werte.anrede === v })), stimme: wahl['mund.stimme'].slice(0, 3).map((v, i) => ({ id: String(i + 1), name: v.name, art: v.wert.split(':')[0], gewaehlt: G.stimme === i + 1, spielt: G.spielt === i + 1 })), aussehen: ['dunkel', 'hell', 'klassisch'].map(v => ({ id: v, gewaehlt: werte['buehne.aussehen'] === v })),
    denken: ['abo', 'api', 'lokal'].map(v => ({ id: v, gewaehlt: G.weg === v })), auftrag: (en ? ['Open the calculator', 'Draw the solar system for me', 'Write milk and bread on a note'] : ['Öffne den Rechner', 'Zeichne mir das Sonnensystem', 'Schreib Milch und Brot auf einen Merkzettel']).map((name, i) => ({ id: String(i + 1), name })) })[s] || [],
  zeig(neu = {}) { const l = G.alle(); Object.assign(G.e, neu); G.e.gang += 'schritt' in neu || 'phase' in neu ? 1 : 0; const s = G.e.schritt; an({ art: 'einrichten', werte: Object.fromEntries(['name', 'nutzer', 'anrede', 'sprache', 'buehne.aussehen', 'tasten.sprechen'].map(n => [n, werte[n]])), schritte: l, rest: l.length - 1 - l.indexOf(s), erster: s === l[0], hoert: true, ...G.e, wahl: G.wahl(s), wert: s === 'name' ? werte.name : s === 'anrede' ? werte.nutzer : '' }); },
  stelle(s) { clearTimeout(G.uhr); if (!s) { G.e.schritt = ''; return an({ art: 'einrichten', schritt: '' }); } G.zeig({ schritt: s, phase: s === 'anhalten' ? 'zaehlt' : '', stand: 'wartet', satz: '', gehoert: '', wie: '', haltung: s === 'anhalten' ? 'denkt' : 'ruht', taste: false }); },
  gut(neu = {}, ms = 1500) { G.zeig({ stand: 'gut', phase: '', ...neu }); G.uhr = nach(ms, () => G.geh(1)); }, geh(r) { const l = G.alle(); G.stelle(l[Math.max(l.indexOf(G.e.schritt) + r, 0)] || ''); },
  heisse(n) { werte.name = n; G.zeig({ phase: 'rufen', haltung: 'hoert' }); G.uhr = nach(2600, () => G.gut({ haltung: 'ruht' })); },
  tu: { da: () => {}, fort: () => {}, zurueck: () => G.geh(-1), weiter: d => { const s = G.e.schritt; if (s === 'name' && G.e.phase !== 'rufen' && d.feld && d.feld !== werte.name) return G.heisse(d.feld); if (s === 'anrede') werte.nutzer = d.feld; G.geh(1); },
    spaeter: () => G.stelle(''), nochmals: () => G.stelle(G.e.schritt), sprache: () => {}, taste: () => G.zeig({ phase: 'taste' }), abbrechen: () => G.zeig({ phase: '' }), klemmt: () => G.zeig({ stand: 'problem', grund: 'stumm', satz: 'Die Taste sehe ich, aber vom Mikrofon «Rode NT-USB» kommt nur Stille. Ist es stumm geschaltet, oder erlaubt Windows es den Programmen nicht?' }), anhalten: () => G.gut({ wie: 'knopf', haltung: 'gestoppt' }), probe: d => { G.spielt = +d.wert; G.zeig({ haltung: 'spricht' }); clearTimeout(TUT.u); TUT.u = nach(2600, () => { G.spielt = 0; G.zeig({ haltung: 'ruht' }); }); },
    wahl: d => ({ name: () => G.heisse(d.wert), anrede: () => { werte.anrede = d.wert; G.zeig({ phase: 'nur_name' }); }, stimme: () => { G.stimme = +d.wert; G.zeig({ stand: 'gut' }); }, aussehen: () => { werte['buehne.aussehen'] = d.wert; G.zeig({ stand: 'gut' }); }, denken: () => { G.weg = d.wert; G.zeig({ phase: 'prueft' }); nach(900, () => G.gut()); }, auftrag: () => { G.zeig({ phase: 'laeuft', haltung: 'denkt' }); G.uhr = nach(2400, () => G.gut({ haltung: 'ruht' })); } })[G.e.schritt]?.() },
};
const KERN = {
  bereit: () => {
    an({ art: 'fenster', leiste: frage.get('leiste') || 'eigen' }); an({ art: 'einstellungen', ganz: true, werte, wahl, neustart: ['ohr.mikrofon'], schirme: [{ wert: 'links', x: 0, y: 120, b: 1920, h: 1080 }, { wert: 'haupt', x: 1920, y: 0, b: 2560, h: 1440 }] });
    an({ art: 'zuletzt', eintraege: zuletzt }); an({ art: 'kosten', heute: .42, monat: 11.8 }); const z = frage.get('zustand'); lage(z || 'ruht', z === 'denkt' ? { tut: en ? 'Comparing the prices' : 'Ich vergleiche die Preise', schritt: en ? 'Second of three shops' : 'Zweiter von drei Läden' } : z === 'fehler' ? { grund: en ? 'There is no internet connection.' : 'Es gibt gerade kein Internet.' } : {});
    an({ art: 'protokoll', zeilen: [['11:41:52', '> Leg die Rechnung ab', 'hinweis'], ['11:41:53', 'art=auftrag modell=sonnet runde=1'], ['11:41:55', 'klick "Speichern unter" (Knopf), 38 ms'], ['11:41:58', '! Fenster war kurz nicht vorn, zweiter Versuch', 'fehler'], ['11:42:01', '[fertig] 9.1 s, 3 Runden, 0.02 USD']].map(([zeit, text, klasse]) => ({ zeit, text, klasse })) }); const s = frage.get('schritt'); if (s || location.hash.includes('einrichten')) G.stelle(s || 'hallo');
  },
  setze: d => { if (d.id === 'freigabe.ja_ohne_taste' && d.wert && werte['ohr.hoert'] === 'immer') return nach(200, { art: 'abgelehnt', id: d.id, grund: en ? 'Not while it listens to every sentence.' : 'Nicht, solange er auf jeden Satz hört.' }); werte[d.id] = d.wert; if (d.id === 'ohr.hoert') { mik = d.wert; lage('ruht'); } an({ art: 'einstellungen', werte: { [d.id]: d.wert } }); },
  tu: d => d.was !== 'einrichten' ? TUT[d.was]?.(d) : d.gang === G.e.gang || d.tat === 'fort' ? G.tu[d.tat]?.(d) : G.zeig(),
};
window.kern = d => { const f = KERN[d.art]; if (f) setTimeout(() => f(d), 0); };
const stoppe = wie => { if (G.e.phase === 'zaehlt') G.gut({ wie, haltung: 'gestoppt' }); else TUT.anhalten(); };
// Die Sprechtaste: halten, loslassen. Was man "sagt", ist hier immer dasselbe
addEventListener('keydown', e => {
  if (TUT.w && e.code !== 'Escape') { e.preventDefault(); const id = { ShiftRight: 'rshift', ControlRight: 'rctrl', AltRight: 'ralt', Insert: 'insert', Pause: 'pause', ScrollLock: 'scrolllock' }[e.code] || (/^F\d+$/.test(e.code) ? e.code.toLowerCase() : ''); if (id) { TUT.w = false; werte['tasten.sprechen'] = id; an({ art: 'taste', id }); } return; }
  if (e.code === 'ShiftRight' && !e.repeat && G.e.schritt === 'hallo') return G.zeig({ taste: true, stand: 'hoert', haltung: 'hoert' });
  if (e.code === 'ShiftRight' && !e.repeat) { an({ art: 'taste', gedrueckt: true }); lage('hoert'); nach(500, { art: 'gehoert', text: en ? 'Hello, can you hear me?' : werte.anrede === 'du' ? 'Hallo, hörst du mich?' : 'Hallo, hören Sie mich?' }); }
  if (e.code === 'Pause') stoppe('pause'); if (e.code === 'Escape') { if (performance.now() - letzteEsc < 600) stoppe('esc'); letzteEsc = performance.now(); }
});
addEventListener('keyup', e => { if (e.code === 'ShiftRight' && G.e.schritt === 'hallo') return G.gut({ taste: false, haltung: 'ruht', gehoert: en ? 'Hello, can you hear me?' : 'Hallo, hören Sie mich?' }, 2500); if (e.code === 'ShiftRight') { an({ art: 'taste', gedrueckt: false }); an({ art: 'gehoert', text: en ? 'Hello, can you hear me?' : werte.anrede === 'du' ? 'Hallo, hörst du mich?' : 'Hallo, hören Sie mich?', fertig: true }); lage('ruht'); } });
})();
