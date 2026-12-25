// Der Bereich „Add-ons“ im App-Fenster. Ein einziger Name nach aussen: window.ADDONS.
//   ADDONS.zeige(element, { liste, an, werte, sprache, laeuft, fehler })  baut den Bereich in das Element
//   ADDONS.stand({ ... })   dieselben Angaben, nur was sich geändert hat: an: {id: true}, werte: {id: {regler: Nummer}}, laeuft: id oder '', fehler: {id: true}, liste, sprache
//   ADDONS.melde = d => ... der einzige Rückruf: {art:'schalter', id, an}, {art:'regler', id, regler, wert}, {art:'ansehen', id}, {art:'stopp', id}
//   ADDONS.zurueck()        ist eines offen, geht es zurück zur Liste und sagt true (für den Pfeil im Kopf des Fensters)
// Was in den addon.json steht, ist fremder Text: Er geht nur über textContent hinein. Es gibt hier kein Markup aus Text, keinen Speicher, kein Netz.
(() => {
const TEXTE = {
  de: { titel: 'Add-ons', satz: 'Zusätze für ihn. Was aus ist, wird nicht geladen.', suchen: 'Add-ons suchen', leeren: 'Suche leeren', anzeigen: 'Anzeigen', alle: 'Alle', an: 'An', funktion: 'Funktionen', moment: 'Momente', 'funktion.s': 'Damit kann er mehr.', 'moment.s': 'Nur fürs Auge. Sie ändern nichts.',
    ansehen: 'Ansehen', stopp: 'Stopp', wieder: 'Wieder einschalten', laeuft: 'Läuft gerade auf dem Bildschirm.', stoppsagen: 'Läuft gerade auf dem Bildschirm. „Stopp“ sagen beendet es auch.', kaputt: 'Nach einem Fehler ausgeschaltet', 'kaputt.s': 'Nach einem Fehler ausgeschaltet. Alles andere läuft weiter.',
    'bleibt.aus': 'Das ging nicht. Es bleibt aus.', 'bleibt.an': 'Das ging nicht. Es bleibt an.', 'bleibt.wert': 'Das ging nicht. Es bleibt beim alten Wert.', schalter: 'Eingeschaltet', erstan: 'Einstellen lässt es sich, sobald es an ist.', wann: 'Wann es kommt', oft: 'Wie oft', hoechstens: 'Höchstens {was}',
    leer: 'Es sind noch keine Add-ons da.', nichts: 'Dazu gibt es kein Add-on.', keinesan: 'Es ist keines eingeschaltet.', gefunden: '{n} gefunden', beendet: '{name}: beendet' },
  en: { titel: 'Add-ons', satz: 'Extras for it. What is off is not loaded.', suchen: 'Search add-ons', leeren: 'Clear search', anzeigen: 'Show', alle: 'All', an: 'On', funktion: 'Features', moment: 'Moments', 'funktion.s': 'With these it can do more.', 'moment.s': 'Just for the eye. They change nothing.',
    ansehen: 'Preview', stopp: 'Stop', wieder: 'Turn back on', laeuft: 'Running on the screen now.', stoppsagen: 'Running on the screen now. Saying “Stop” ends it too.', kaputt: 'Turned off after an error', 'kaputt.s': 'Turned off after an error. Everything else keeps running.',
    'bleibt.aus': 'That did not work. It stays off.', 'bleibt.an': 'That did not work. It stays on.', 'bleibt.wert': 'That did not work. The old value stays.', schalter: 'Turned on', erstan: 'You can adjust it once it is on.', wann: 'When it appears', oft: 'How often', hoechstens: '{was} at most',
    leer: 'There are no add-ons yet.', nichts: 'There is no add-on for that.', keinesan: 'None is turned on.', gefunden: '{n} found', beendet: '{name}: ended' },
};
// anlass und hoechstens stehen im Vertrag nur auf Deutsch. Die üblichen Angaben kennt der Bereich auf Englisch, {de, en} geht auch; alles andere bleibt, wie es ist, und ist fürs Vorlesen als Deutsch markiert
const ENGLISCH = { 'auf zuruf': 'when you ask', 'jedes mal': 'every time', 'einmal am tag': 'once a day', 'einmal pro tag': 'once a day', 'einmal in der woche': 'once a week', 'einmal pro woche': 'once a week', 'einmal im monat': 'once a month', 'einmal je reflex': 'once per reflex', 'einmal je ordner': 'once per folder', 'einmal je auftrag': 'once per task', 'einmal': 'once', 'selten': 'rarely' };
const ZEICHEN = { lupe: 'M14.2 8.8a5.4 5.4 0 1 1-10.8 0 5.4 5.4 0 0 1 10.8 0M12.9 12.9l3.9 3.9', zu: 'm5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2', zurueck: 'M16 10H4M8.8 5.2 4 10l4.8 4.8', rechts: 'm7.6 4.8 5.2 5.2-5.2 5.2', '!spiel': 'M6.8 4.6v10.8L15.4 10z', '!stopp': 'M7 5h6a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z' };
const VIELE = 12, SCHMAL = 520, GEDULD = 4000, LANG = 300, SVG = 'http://www.w3.org/2000/svg';  // ab 13 Add-ons gibt es Suche und Auswahl; so lange darf der Kern für eine Antwort brauchen

// -- Kleine Helfer --------------------------------------------------------------------------------------------------------------
function h(tag, p, ...kinder) {
  const e = document.createElement(tag); for (const [k, v] of Object.entries(p || {})) { if (v === undefined || v === null || v === false) continue; if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? '' : v); }
  e.append(...kinder.flat().filter(Boolean)); return e;
}
function linie(klasse, kasten, d, voll) { const s = document.createElementNS(SVG, 'svg'), w = document.createElementNS(SVG, 'path'); s.setAttribute('class', klasse); s.setAttribute('viewBox', kasten); s.setAttribute('aria-hidden', 'true'); w.setAttribute('d', d); if (voll) w.setAttribute('class', 'ao-fuell'); s.append(w); return s; }
const zeichen = n => linie('ao-i', '0 0 20 20', ZEICHEN[n], n[0] === '!');
const setz = (e, t) => { if (e.textContent !== t) e.textContent = t; };
const T = (k, w = {}) => TEXTE[sprache][k].replace(/\{(\w+)\}/g, (_, x) => w[x] ?? '');
// Fremder Text: begrenzt, ohne Steuerzeichen und ohne die Zeichen, die die Leserichtung umdrehen
const rein = t => (typeof t === 'string' || typeof t === 'number' ? String(t) : '').slice(0, LANG).replace(/[\u0000-\u001f\u007f-\u009f\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff]+/g, ' ').trim();
const wort = (w, s = sprache) => rein(w && typeof w === 'object' ? w[s] || w.de || w.en : w), gross = t => t.replace(/^\p{Ll}/u, c => c.toUpperCase());
const falte = t => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''), ding = o => o && typeof o === 'object' && !Array.isArray(o) ? o : {};
function angabe(w, k) {  // anlass und hoechstens in klaren Worten: { t: Text, de: true, wenn er nur auf Deutsch da ist }
  let t = wort(w), de = false; if (!t) return null; if (sprache === 'en' && !(w && typeof w === 'object' && w.en)) { const e = ENGLISCH[t.toLowerCase().replace(/^höchstens /, '')]; if (e) t = e; else de = true; }
  if (k === 'hoechstens' && /^(ein|zwei|drei|once|twice|\d)/i.test(t) && !de) t = T('hoechstens', { was: sprache === 'en' ? t : t.replace(/^(Ein|Zwei|Drei)/, c => c.toLowerCase()) }); return { t: gross(t), de };
}
let kennungen = 0; const kennung = () => 'ao' + ++kennungen;

// -- Was gilt. „fest“ hat der Kern gesagt, „wert“ sieht man, „offen“ zählt die Antworten, die noch fehlen. Schlüssel: 'fokus' für den Schalter, 'fokus/staerke' für einen Regler -----------
let sprache = 'de', liste = [], fest = {}, wert = {}, offen = {}, uhren = {}, laeuft = '', fehler = {}, wartet = '', hinweis = {};
const ist = id => wert[id] === true, eines = id => liste.find(a => a.id === id), stufe = (a, r) => { const w = wert[a.id + '/' + r.id]; return Number.isInteger(w) && w >= 0 && w < r.werte.length ? w : r.standard; };
const uhr = (k, f, ms) => { clearTimeout(uhren[k]); uhren[k] = f && setTimeout(f, ms); }, melde = d => { if (typeof aussen.melde === 'function') aussen.melde(d); };
function lies(l) {  // nur, was dem Vertrag entspricht; ein kaputter Eintrag darf die anderen nicht mitreissen
  const da = new Set(); return (Array.isArray(l) ? l : []).filter(a => a && typeof a === 'object' && typeof a.id === 'string' && /^[a-z0-9-]{1,64}$/.test(a.id) && !da.has(a.id) && da.add(a.id)).map(a => ({ id: a.id, name: a.name, satz: a.satz, art: a.art === 'moment' ? 'moment' : 'funktion', anlass: a.anlass, hoechstens: a.hoechstens, bild: typeof a.bild === 'string' && (/^data:image\//.test(a.bild) || !/^\s*(\w[\w+.-]*:|\/\/)/.test(a.bild) || a.bild.startsWith('file:')) ? a.bild : '',
    regler: (Array.isArray(a.regler) ? a.regler : []).filter(r => r && typeof r.id === 'string' && Array.isArray(r.werte) && r.werte.length > 1).slice(0, 3).map(r => ({ id: r.id, name: r.name, werte: r.werte, standard: Number.isInteger(r.standard) && r.werte[r.standard] !== undefined ? r.standard : 0 })) }));
}
// Ein Klick gilt sofort und wird gemeldet. Sagt der Kern etwas anderes oder innert vier Sekunden nichts, geht es zurück, mit einem Satz dazu
function wuensche(k, neu, d) { if (wert[k] === neu) return; wert[k] = neu; offen[k] = (offen[k] || 0) + 1; sage(d.id, ''); uhr(k, () => { offen[k] = 0; lege(k, fest[k]); male(d.id); }, GEDULD); male(d.id); melde(d); }
function lege(k, w) { const war = wert[k], id = k.split('/')[0]; wert[k] = w; if (uhren[k] && !!war !== !!w && k === id) sage(id, w ? 'bleibt.an' : 'bleibt.aus'); else if (uhren[k] && k !== id && war !== w) sage(id, 'bleibt.wert'); uhr(k); }
function bestaetige(k, w) { fest[k] = w; offen[k] = Math.max((offen[k] || 0) - 1, 0); if (!offen[k]) { if (wert[k] === w || !uhren[k]) { if (wert[k] !== w) sage(k.split('/')[0], ''); wert[k] = w; uhr(k); } else lege(k, w); } }
function sage(id, k) { hinweis[id] = k; uhr('!' + id, k && (() => { hinweis[id] = ''; male(id); }), 6000); if (k) sprich(T(k)); }

function nimm(d) {  // was von aussen kommt, einmal geprüft; gibt zurück, was neu gemalt werden muss
  d = ding(d); let neu = false; const ids = new Set();
  if (d.sprache !== undefined) { const s = d.sprache === 'en' ? 'en' : 'de'; neu ||= s !== sprache; sprache = s; } if (d.liste !== undefined) { liste = lies(d.liste); neu = true; }
  for (const [id, w] of Object.entries(ding(d.werte))) for (const [r, n] of Object.entries(ding(w))) { bestaetige(id + '/' + r, +n); ids.add(id); }
  for (const [id, w] of Object.entries(ding(d.fehler))) { fehler[id] = !!w; ids.add(id); if (w) { if (!(id in ding(d.an))) bestaetige(id, false); if (laeuft === id && d.laeuft === undefined) laeuft = ''; } }  // nach einem Fehler ist es laut Vertrag entfernt und aus
  for (const [id, w] of Object.entries(ding(d.an))) { bestaetige(id, !!w); if (w && !ding(d.fehler)[id]) fehler[id] = false; ids.add(id); }
  if (d.laeuft !== undefined) { const alt = laeuft; laeuft = typeof d.laeuft === 'string' ? d.laeuft : ''; for (const id of [alt, laeuft, wartet]) if (id) ids.add(id); wartet = ''; uhr('!wartet'); if (alt !== laeuft) { const a = eines(laeuft || alt); if (a) sprich(laeuft ? wort(a.name) + ': ' + T('laeuft') : T('beendet', { name: wort(a.name) })); } }
  for (const id of Object.keys(ding(d.fehler))) if (fehler[id]) { if (wartet === id) wartet = ''; ids.add(id); } return { neu, ids };
}

// -- Bausteine -----------------------------------------------------------------------------------------------------------------
let wurzel = null, seite = null, ohr = null, wache = null, mass = null, teile = new Map(), einzeln = null, zeiger = null, suche = '', filter = 'alle', platz = 0;
const sprich = t => { if (ohr) { ohr.textContent = ''; setTimeout(() => { if (ohr) ohr.textContent = t; }, 60); } };
const male = id => { teile.get(id)?.neu(); if (einzeln?.id === id) einzeln.neu(); };
const rollt = () => { for (let e = wurzel?.parentElement; e; e = e.parentElement) if (/auto|scroll/.test(getComputedStyle(e).overflowY)) return e; return null; };
function bild(a) {  // geladen wird erst, wenn die Kachel ins Fenster kommt. Fehlt das Bild, steht dort der Umriss der Figur
  const k = h('span', { class: 'ao-bild', 'aria-hidden': 'true' }, linie('ao-leerbild', '0 0 64 48', 'M8 38C8 20 17 8 32 8s24 12 24 30c0 3-2 4-5 4H13c-3 0-5-1-5-4M20 22c2-4 5-6 9-7')); if (!a.bild) k.classList.add('ao-fehlt');
  else k.laden = () => { const i = h('img', { alt: '', decoding: 'async', draggable: 'false', onload: () => k.classList.add('ao-da'), onerror: () => { i.remove(); k.classList.add('ao-fehlt'); } }); i.src = a.bild; k.append(i); }; return k;
}
function schalter(a, label) { const c = h('input', { type: 'checkbox', role: 'switch', class: 'ao-schalter', 'aria-labelledby': label, onchange: () => wuensche(a.id, c.checked, { art: 'schalter', id: a.id, an: c.checked }) }); return c; }
// Ein Knopf für drei Lagen: ansehen, stopp, wieder einschalten. Er bleibt an seinem Ort und behält den Fokus; wechselt er gerade, zählt ein Klick kurz nicht, sonst träfe er das Falsche
function tat(a) {
  const text = h('span', {}), k = h('button', { type: 'button', class: 'ao-tat', onclick: () => {
    if (performance.now() - seit < 350 || k.hasAttribute('aria-disabled')) return; if (lage === 'stopp') return melde({ art: 'stopp', id: a.id }); if (lage === 'wieder') return wuensche(a.id, true, { art: 'schalter', id: a.id, an: true });
    const alt = wartet; wartet = a.id; if (alt) male(alt); uhr('!wartet', () => { wartet = ''; male(a.id); }, GEDULD); male(a.id); melde({ art: 'ansehen', id: a.id }); } }); let lage = '', seit = -1e4;
  const neu = () => { const n = laeuft === a.id ? 'stopp' : fehler[a.id] && !ist(a.id) ? 'wieder' : 'ansehen'; if (n !== lage) { if (lage) seit = performance.now(); lage = n; k.classList.toggle('ao-ohne', n === 'wieder'); setz(text, T(n)); k.replaceChildren(...[n !== 'wieder' && zeichen(n === 'stopp' ? '!stopp' : '!spiel'), text].filter(Boolean)); k.setAttribute('aria-label', `${T(n)}: ${wort(a.name) || a.id}`); } k.toggleAttribute('aria-disabled', false); if (n === 'ansehen' && wartet === a.id) k.setAttribute('aria-disabled', 'true'); }; return { e: k, neu };
}
const zustand = (a, lang) => laeuft === a.id ? [T(lang ? 'stoppsagen' : 'laeuft'), 'ao-laeuft'] : fehler[a.id] && !ist(a.id) ? [T('kaputt.s'), 'ao-gesagt'] : hinweis[a.id] ? [T(hinweis[a.id]), 'ao-gesagt'] : null;
function kachel(a) {
  const nr = kennung(), name = h('button', { type: 'button', class: 'ao-name', id: nr, 'aria-describedby': nr + 's', dir: 'auto', onclick: () => oeffne(a.id) }), satz = h('p', { class: 'ao-satz', id: nr + 's', dir: 'auto' }), c = schalter(a, nr), k = tat(a), e = h('li', { class: 'ao-kachel' }, bild(a), h('div', { class: 'ao-text' }, h('h3', {}, name), satz), k.e, c); setz(name, wort(a.name) || a.id);
  const neu = () => { const z = zustand(a); c.checked = ist(a.id); setz(satz, z ? z[0] : wort(a.satz)); satz.className = 'ao-satz' + (z ? ' ' + z[1] : ''); k.neu(); }; neu(); return { e, name, neu };
}
function reglerreihe(a, r) {  // kurze Werte nebeneinander wie überall in der App, lange als Auswahl zum Aufklappen
  const l = kennung(), werte = r.werte.map(w => wort(w)), b = h('b', { id: l }); setz(b, wort(r.name) || r.id); const setze = i => wuensche(a.id + '/' + r.id, i, { art: 'regler', id: a.id, regler: r.id, wert: i }); let f, neu;
  if (werte.length > 4 || werte.join('').length > 30) { const s = h('select', { 'aria-labelledby': l, onchange: () => setze(s.selectedIndex) }, werte.map((w, i) => { const o = h('option', { value: i }); setz(o, w); return o; })); f = h('div', { class: 'ao-auswahl' }, s, zeichen('rechts')); neu = () => { s.selectedIndex = stufe(a, r); }; }
  else { const k = werte.map((w, i) => { const s = h('span', {}); setz(s, w); return h('label', {}, h('input', { type: 'radio', name: l, value: i, onchange: () => setze(i) }), s); }); f = h('div', { class: 'ao-segment', role: 'radiogroup', 'aria-labelledby': l }, k); neu = () => k.forEach((x, i) => { x.firstChild.checked = i === stufe(a, r); }); }
  return { e: h('div', { class: 'ao-reihe' }, h('div', { class: 'ao-was' }, b), f), neu };
}

// -- Die Liste -----------------------------------------------------------------------------------------------------------------
const viele = () => liste.length > VIELE, passt = (a, w) => { const t = falte([wort(a.name), wort(a.satz), wort(a.name, sprache === 'de' ? 'en' : 'de'), a.id].join(' ')); return w.every(x => t.includes(x)); };
function gruppen() {  // wer wo steht, wird nur neu bestimmt, wenn man sucht, auswählt oder herkommt: Beim Schalten springt nichts weg
  const w = falte(suche).split(/\s+/).filter(Boolean); let l = viele() ? liste.filter(a => passt(a, w) && (filter === 'alle' || (filter === 'an' ? ist(a.id) : a.art === filter))) : liste;
  if (viele()) { const s = new Intl.Collator(sprache === 'en' ? 'en' : 'de-CH'); l = [...l].sort((a, b) => s.compare(wort(a.name), wort(b.name))); } const krank = viele() ? l.filter(a => fehler[a.id] && !ist(a.id)) : [], rest = l.filter(a => !krank.includes(a));
  return [['kaputt', krank], ['funktion', rest.filter(a => a.art === 'funktion')], ['moment', rest.filter(a => a.art === 'moment')]].filter(g => g[1].length);
}
function fuelle(raum) {
  for (const [, t] of teile) wache?.unobserve(t.e.querySelector('.ao-bild')); teile = new Map(); const g = gruppen(), n = g.reduce((s, x) => s + x[1].length, 0);
  if (!n) { const p = h('p', {}); setz(p, T(!liste.length ? 'leer' : !suche.trim() && filter === 'an' ? 'keinesan' : 'nichts')); raum.replaceChildren(h('div', { class: 'ao-nichts' }, p, suche.trim() && h('button', { type: 'button', class: 'ao-wort', onclick: () => { suche = seite.feld.value = ''; seite.sucht(); seite.feld.focus(); } }, T('leeren')))); return 0; }
  raum.replaceChildren(...g.map(([art, l]) => { const nr = kennung(); return h('section', { class: 'ao-gruppe', 'aria-labelledby': nr }, h('h2', { id: nr }, T(art)), art !== 'kaputt' && h('p', {}, T(art + '.s')), h('ul', { class: 'ao-liste', role: 'list' }, l.map(a => { const t = kachel(a); teile.set(a.id, t); return t.e; }))); }));
  for (const [, t] of teile) { const b = t.e.querySelector('.ao-bild'); if (b.laden) wache.observe(b); } return n;
}
function baueListe() {
  const raum = h('div', {}), kopf = [h('h1', { tabindex: '-1' }, T('titel')), h('p', { class: 'ao-unter' }, T('satz'))]; seite = h('div', { onkeydown: pfeile }, kopf); seite.sucht = () => { const n = fuelle(raum); seite.weg && (seite.weg.hidden = !suche); if (suche.trim()) sprich(T('gefunden', { n })); };
  if (viele()) {
    const l = kennung(), feld = seite.feld = h('input', { type: 'search', 'aria-label': T('suchen'), placeholder: T('suchen'), autocomplete: 'off', spellcheck: 'false', maxlength: '80', oninput: () => { suche = feld.value; seite.sucht(); hoch(); }, onkeydown: e => { if (e.key === 'Enter' || e.key === 'ArrowDown') { const t = teile.values().next().value; if (t) { e.preventDefault(); e.stopPropagation(); t.name.focus(); } } } }); feld.value = suche;
    const hoch = () => { const r = rollt(); if (r && r.scrollTop > seite.werk.offsetTop) r.scrollTop = seite.werk.offsetTop; };
    seite.weg = h('button', { type: 'button', 'aria-label': T('leeren'), hidden: !suche, onclick: () => { suche = feld.value = ''; seite.sucht(); feld.focus(); } }, zeichen('zu'));
    seite.append(seite.werk = h('div', { class: 'ao-werkzeug' }, h('div', { class: 'ao-suche' }, zeichen('lupe'), feld, seite.weg), h('div', { class: 'ao-segment', role: 'radiogroup', 'aria-label': T('anzeigen') }, ['alle', 'an', 'funktion', 'moment'].map(f => { const i = h('input', { type: 'radio', name: l, value: f, onchange: () => { filter = f; seite.sucht(); hoch(); } }); i.checked = f === filter; return h('label', {}, i, h('span', {}, T(f))); }))));
  } else { suche = ''; filter = 'alle'; }
  seite.append(raum); fuelle(raum); return seite;
}
function pfeile(e) {  // mit den Pfeiltasten von Kachel zu Kachel, auf dasselbe Ding: von Schalter zu Schalter, von „Ansehen“ zu „Ansehen“
  const r = { ArrowDown: [0, 1], ArrowUp: [0, -1], ArrowRight: [1, 0], ArrowLeft: [-1, 0] }[e.key], k = e.target.closest?.('.ao-kachel'); if (!r || !k || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return; const welches = ['ao-name', 'ao-tat', 'ao-schalter'].find(c => e.target.classList.contains(c)); if (!welches) return;
  const m = k.getBoundingClientRect(), x = m.left + m.width / 2, y = m.top + m.height / 2; let best = null, weit = Infinity; for (const [, t] of teile) if (t.e !== k) { const q = t.e.getBoundingClientRect(), dx = q.left + q.width / 2 - x, dy = q.top + q.height / 2 - y, vor = dx * r[0] + dy * r[1], quer = Math.abs(dx * r[1]) + Math.abs(dy * r[0]); if (vor > 8 && (r[1] || quer < 8) && vor + quer * 2 < weit) { weit = vor + quer * 2; best = t.e; } }
  e.preventDefault(); if (best) { best.querySelector('.' + welches).focus({ preventScroll: true }); const wo = rollt(), oben = (seite.werk?.offsetHeight || 0) + 12; if (wo) { const a = best.getBoundingClientRect(), b = wo.getBoundingClientRect(); if (a.top < b.top + oben) wo.scrollTop -= b.top + oben - a.top; else if (a.bottom > b.bottom - 12) wo.scrollTop += a.bottom - b.bottom + 12; } }
}

// -- Eines offen ---------------------------------------------------------------------------------------------------------------
function baueEines(a) {
  const l = kennung(), name = h('h1', { tabindex: '-1', dir: 'auto' }), satz = h('p', { class: 'ao-unter', dir: 'auto' }), lage = h('p', { class: 'ao-lage', hidden: true }), k = tat(a), c = schalter(a, l), b = bild(a), kl = h('small', { id: l + 's' }, T('erstan')), reihen = a.regler.map(r => reglerreihe(a, r)); setz(name, wort(a.name) || a.id); setz(satz, wort(a.satz)); c.setAttribute('aria-describedby', l + 's');
  const wann = [['wann', angabe(a.anlass)], ['oft', angabe(a.hoechstens, 'hoechstens')]].filter(x => x[1]).map(([t, w]) => { const d = h('dd', { lang: w.de && 'de-CH', dir: 'auto' }); setz(d, w.t); return h('div', {}, h('dt', {}, T(t)), d); });
  const e = h('div', { class: 'ao-einzeln' }, h('button', { type: 'button', class: 'ao-zurueck', onclick: () => zurueck() }, zeichen('zurueck'), T('titel')), h('div', { class: 'ao-kopf' }, b, h('div', {}, name, satz, k.e)), lage, h('div', { class: 'ao-karte' }, h('label', { class: 'ao-reihe' }, h('span', { class: 'ao-was' }, h('b', { id: l }, T('schalter')), kl), c), reihen.map(r => r.e)), wann.length && h('dl', { class: 'ao-wann' }, wann));
  const neu = () => { const z = zustand(a, true), an = ist(a.id); c.checked = an; k.neu(); lage.hidden = !z; setz(lage, z ? z[0] : ''); lage.className = 'ao-lage' + (z ? ' ' + z[1] : ''); kl.hidden = an || !reihen.length; for (const r of reihen) { r.e.hidden = !an; r.neu(); } }; neu(); if (b.laden) b.laden(); return { id: a.id, e, name, neu };
}
function oeffne(id) { const a = eines(id); if (!a) return; if (!einzeln) platz = rollt()?.scrollTop || 0; einzeln?.e.remove(); einzeln = baueEines(a); seite.hidden = true; wurzel.classList.add('ao-offen'); wurzel.append(einzeln.e); const r = rollt(); if (r) r.scrollTop = 0; einzeln.name.focus({ preventScroll: true }); }
function zurueck() { if (!einzeln) return false; const id = einzeln.id; einzeln.e.remove(); einzeln = null; seite.hidden = false; wurzel.classList.remove('ao-offen'); form(); const r = rollt(); if (r) r.scrollTop = platz; (teile.get(id)?.name || seite.querySelector('h1')).focus({ preventScroll: true }); return true; }
function form() { const b = wurzel?.parentElement?.clientWidth ? wurzel.clientWidth : 0; if (b) wurzel.classList.toggle('ao-zeilen', viele() || b < SCHMAL); }  // Zeilen, wenn es viele sind oder eng ist
function baue() {  // alles neu: beim ersten Mal, bei anderer Sprache oder anderer Liste. Was offen war, bleibt offen, und der Fokus bleibt auf demselben Ding
  const id = einzeln?.id, war = document.activeElement, dort = wurzel.contains(war), greif = 'button,input,select,h1', stelle = dort ? [...wurzel.querySelectorAll(greif)].indexOf(war) : -1, wo = rollt(), y = wo?.scrollTop || 0; seite?.remove(); einzeln?.e.remove(); einzeln = null; wurzel.classList.remove('ao-offen'); wurzel.lang = sprache === 'en' ? 'en' : 'de-CH';
  wache?.disconnect(); wache = new IntersectionObserver(l => { for (const x of l) if (x.isIntersecting) { wache.unobserve(x.target); x.target.laden?.(); } }, { root: wo, rootMargin: '80px 0px' }); wurzel.classList.toggle('ao-zeilen', viele()); wurzel.prepend(baueListe()); form(); if (id && eines(id)) { const p = platz; oeffne(id); platz = p; } if (wo) wo.scrollTop = y; if (dort) [...wurzel.querySelectorAll(greif)][stelle]?.focus({ preventScroll: true });
}

// -- Nach aussen ---------------------------------------------------------------------------------------------------------------
const aussen = window.ADDONS = {
  melde: null,
  zeige(element, d) {
    for (const u of Object.values(uhren)) clearTimeout(u); fest = {}; wert = {}; offen = {}; uhren = {}; fehler = {}; hinweis = {}; laeuft = wartet = suche = ''; filter = 'alle'; liste = []; seite = einzeln = null; platz = 0; mass?.disconnect();
    ohr = h('div', { class: 'ao-nurohr', role: 'status' }); wurzel = h('div', { class: 'ao', onkeydown: taste }, ohr); element.replaceChildren(wurzel); nimm(d); ohr.textContent = ''; baue(); mass = new ResizeObserver(form); mass.observe(element);
  },
  stand(d) { const { neu, ids } = nimm(d); if (!wurzel) return; if (neu) baue(); else for (const id of ids) male(id); },
  zurueck: () => !!wurzel?.isConnected && zurueck(),
};
let gestoppt = '';
function taste(e) {  // Escape: zuerst die Vorführung beenden, dann die Suche leeren, dann zurück zur Liste. Sonst gehört die Taste dem Fenster
  if (e.key !== 'Escape' || e.defaultPrevented) return; if (laeuft && gestoppt !== laeuft) { gestoppt = laeuft; setTimeout(() => { gestoppt = ''; }, 2000); melde({ art: 'stopp', id: laeuft }); } else if (e.target === seite.feld && suche) { suche = seite.feld.value = ''; seite.sucht(); } else if (!zurueck()) return; e.preventDefault(); e.stopPropagation();
}
})();
