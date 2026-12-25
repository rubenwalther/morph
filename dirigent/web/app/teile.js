// Kleine Bausteine für alle Seiten der App. Text geht nur über textContent hinein, nie als Markup: Was vom Kern kommt, kann fremder Text sein.
(() => {
const A = window.APP, { T, symbol } = A;
// h('button', { class: 'k', onclick: f }, 'Text', symbol('mik')): ein Element mit Eigenschaften und Kindern
function h(tag, p, ...kinder) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(p || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') e.className = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v); else if (k === 'stil') for (const [n, w] of Object.entries(v)) e.style.setProperty(n, w); else if (k in e && typeof v !== 'string') e[k] = v; else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kinder.flat().filter(x => x !== undefined && x !== null && x !== false)); return e;
}
const klemme = (v, a, b) => Math.min(Math.max(v, a), b), ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Hinaus geht alles als eine Zeile auf der Konsole, wie bei der Bühne: APP:{"art":...}. Der Kern liest sie in javaScriptConsoleMessage
const sende = d => { console.log('APP:' + JSON.stringify(d)); if (typeof window.kern === 'function') window.kern(d); };

// Was gerade gilt. Nur Nachrichten des Kerns ändern es; eine Einstellung steht sofort auf dem neuen Wert und fällt zurück, wenn der Kern sie ablehnt
const S = { werte: {}, fest: {}, offen: {}, wahl: {}, gesperrt: {}, neustart: [], lage: { zustand: 'laedt' }, zuletzt: [], wuensche: [], kosten: {}, protokoll: [], schirme: [], extra: [], taste: {}, stimme_spielt: '', gehoert: '', einrichten: {}, reflexe: { an: false, liste: [] } };
const wert = id => S.werte[id], name = () => String(wert('name') || '').trim() || 'Morph';
const tastenId = () => String(wert('tasten.sprechen') || 'rshift'), taste = id => { id ||= tastenId(); return A.hatText('taste.' + id) ? T('taste.' + id) : id.toUpperCase(); };
const worte = () => ({ name: name(), taste: taste() });

const knopf = (text, was, p = {}) => h('button', { type: 'button', class: 'k' + (p.art ? ' ' + p.art : ''), onclick: was, 'aria-label': p.label, title: p.titel, disabled: p.zu }, p.zeichen && symbol(p.zeichen), text && h('span', {}, text));
const rund = (zeichen, label, was, art = '') => h('button', { type: 'button', class: 'rund ' + art, 'aria-label': label, title: label, onclick: was }, symbol(zeichen));

// -- Die Figur: dieselbe Flüssigkeit wie auf der Bühne (morph.js), oder Aurora (aurora.js), wenn sie gewählt ist. Es gibt sie in der App nur einmal, sie zieht von Seite zu Seite mit. Ohne Grafikkarte steht der Umriss still da
const ZUSTAND = { ruht: 'idle', hoert: 'listening', denkt: 'thinking', spricht: 'speaking', karte: 'confirm', gestoppt: 'stopped', fehler: 'error', aus: 'idle', laedt: 'idle' }, FARBE = { laedt: 'grau', karte: 'gelb', fehler: 'rot', gestoppt: 'grau', aus: 'grau' };
let leib = null;
function gezeichnet() {
  const u = customElements.get('dirigent-blob')?.umriss?.idle || [], t = document.createElement('template'); let d = `M${u[0]},${u[1]}`; for (let i = 2; i < u.length; i += 6) d += `C${u[i]},${u[i + 1]} ${u[i + 2]},${u[i + 3]} ${u[(i + 4) % u.length]},${u[(i + 5) % u.length]}`;
  t.innerHTML = `<svg viewBox="0 0 128 128" aria-hidden="true"><defs><radialGradient id="glas" cx=".5" cy="1.02" r=".78"><stop stop-color="#3fe3cc"/><stop offset=".42" stop-color="#167d72"/><stop offset=".8" stop-color="#0d191b"/></radialGradient></defs><path d="${d}Z" fill="url(#glas)" stroke="rgba(120,225,208,.45)"/><path d="M42 49q7-7 17-9" fill="none" stroke="#dff" stroke-width="4.5" stroke-linecap="round" opacity=".85"/></svg>`;
  return t.content.firstChild;
}
// Wie gross ihr Platz wirklich ist, sagt app.css (kleines Fenster, schmaler erster Start). Genau so gross wird sie gezeichnet, sonst läge sie auf dem Satz darunter
const folgt = new ResizeObserver(l => { const k = leib?.parentNode, g = l.some(e => e.target === k) && 'zustand' in leib && parseFloat(getComputedStyle(k).width); if (g > 0) leib.size = g; });
const koerper = () => wert('buehne.skin') === 'aurora' && customElements.get('dirigent-aurora') ? 'dirigent-aurora' : 'dirigent-morph', andere = () => !!leib && ('zustand' in leib ? leib.localName !== koerper() : performance.now() >= wieder);
let wieder = Infinity, versuch = 0;  // nahm ihr die Grafikkarte ihre Fläche weg, versucht sie es ab dann wieder, jedes Mal doppelt so spät
function spaeter() { if (versuch > 9) return void (wieder = Infinity); const ms = 300 * 2 ** versuch++; wieder = performance.now() + ms; setTimeout(haltung, ms + 5); }
function baueLeib() { const art = koerper(), m = customElements.get(art) ? document.createElement(art) : null, alt = leib; if (alt?.frei) alt.frei(); if (!m || !m.geht) { if (versuch) spaeter(); return void (leib = gezeichnet()); }
  m.ruhig = ruhig; leib = m; wieder = Infinity; const seit = performance.now(); m.vorbereiten?.(); m.addEventListener('weg', () => { const k = m.parentNode; m.frei(); if (leib !== m) return; leib = gezeichnet(); k?.replaceChildren(leib); if (performance.now() - seit > 60000) versuch = 0; spaeter(); });
}
function figur(px) {
  if (!leib || andere()) baueLeib();
  const k = h('div', { class: 'figur', 'aria-hidden': 'true', stil: { '--gross': px + 'px' } }, leib); if ('zustand' in leib) leib.size = px; folgt.disconnect(); folgt.observe(k); haltung(); return k;
}
// Licht heisst: Er hört. Ist das Mikrofon aus, wird es grau, auf dem Bildschirm genauso (bedienung.js)
function haltung(z = S.haltung || S.lage.zustand) {
  if (!leib) return; if (andere() && leib.parentNode) { const k = leib.parentNode; baueLeib(); k.replaceChildren(leib); if ('zustand' in leib) leib.size = parseFloat(getComputedStyle(k).width) || 120; }  // eben umgestellt, und sie ist gerade zu sehen
  const taub = z === 'ruht' && ['aus', 'fehlt'].includes(S.lage.mikrofon) && !S.haltung; if (!('zustand' in leib)) return void (leib.dataset.farbe = taub ? 'grau' : FARBE[z] || 'mint');
  if ('look' in leib) { leib.look = wert('aurora.look'); leib.dunkel = wert('buehne.aussehen') !== 'hell'; } leib.farbe = taub ? 'grau' : FARBE[z] || 'mint'; leib.licht = z === 'karte' ? 'frage' : ''; leib.zustand = ZUSTAND[z] || 'idle'; leib.wach();
}
const pegel = v => { if (leib && 'zustand' in leib) leib.level = v; document.documentElement.style.setProperty('--pegel', klemme(+v || 0, 0, 1).toFixed(3)); };

// -- Eine kurze Meldung unten: gespeichert, mit Rückgängig, oder warum es nicht ging
let uhr = 0;
function melde(text, tat, wie) {
  const m = document.getElementById('meldung'); clearTimeout(uhr); m.replaceChildren(h('span', {}, text), ...(tat ? [h('button', { type: 'button', onclick: () => { m.classList.remove('da'); tat.f(); } }, tat.text)] : [])); m.classList.toggle('rot', wie === 'rot'); m.classList.add('da');
  const weg = () => { if (m.contains(document.activeElement) || m.matches(':hover')) uhr = setTimeout(weg, 2000); else m.classList.remove('da'); }; uhr = setTimeout(weg, tat || wie === 'rot' ? 6000 : 2200);
}
// Neu zeichnen, ohne dass der Fokus verloren geht: Danach steht er auf dem Element an derselben Stelle
const GREIFBAR = 'input,button,select,[tabindex]';
function mitFokus(raum, f) { const i = [...raum.querySelectorAll(GREIFBAR)].indexOf(document.activeElement); f(); if (i >= 0 && !raum.contains(document.activeElement)) [...raum.querySelectorAll(GREIFBAR)][i]?.focus({ preventScroll: true }); }
// Was gerade auf eine Taste oder einen Ruf wartet, hört damit auf, sobald man weggeht
function brichAb() { if (S.taste.wartet) { S.taste.wartet = false; sende({ art: 'tu', was: 'taste_waehlen', an: false }); } if (S.ruf?.wartet) sende({ art: 'tu', was: 'rufprobe', an: false }); S.ruf = null; }
const zitat = t => A.sprache() === 'en' ? `“${t}”` : `«${t}»`;

// Setzen: sofort zeigen, melden, zurücknehmen können. "werte" ist, was man sieht, "fest", was der Kern zuletzt gesagt hat, "offen", wie viele Antworten noch fehlen.
// Erst wenn die letzte da ist, gilt, was der Kern sagt: Sonst spränge die Anzeige bei zwei schnellen Klicks hin und her, und eine Ablehnung holte den falschen Wert zurück
function bestaetige(id, w) { if (w !== undefined) S.fest[id] = w; S.offen[id] = Math.max((S.offen[id] || 0) - 1, 0); if (!S.offen[id]) { if (id in S.fest) S.werte[id] = S.fest[id]; else delete S.werte[id]; } }
function setze(id, neu, still) {
  const alt = S.werte[id]; if (JSON.stringify(alt) === JSON.stringify(neu)) return; S.offen[id] = (S.offen[id] || 0) + 1; S.werte[id] = neu; A.neu('einstellungen', [id]); sende({ art: 'setze', id, wert: neu });
  if (!still) melde(S.neustart.includes(id) ? T('neustart') : T('gespeichert'), S.neustart.includes(id) ? { text: T('neu_starten'), f: () => sende({ art: 'tu', was: 'neustart' }) } : { text: T('rueckgaengig'), f: () => setze(id, alt, true) });
}
// Ein Klick aufs Mikrofon schaltet es aus, der nächste wieder ein, wie an der Figur. Dauernd zuhören gibt es nur in den Einstellungen: Aus Versehen wäre dann jeder Satz im Zimmer ein Auftrag
const mikWeiter = m => m !== 'aus' ? 'aus' : ['taste', 'immer', 'frei'].includes(wert('ohr.hoert')) ? wert('ohr.hoert') : 'name', mikWort = m => T('f.' + (['name', 'frei', 'taste', 'immer', 'aus', 'fehlt'].includes(m) ? m : 'name'), worte());
const auftrag = text => { const t = String(text || '').trim(); if (t) sende({ art: 'tu', was: 'auftrag', text: t }); return !!t; };

Object.assign(A, { h, klemme, ruhig, sende, S, wert, name, taste, tastenId, worte, knopf, rund, figur, haltung, pegel, melde, setze, bestaetige, mitFokus, brichAb, zitat, mikWeiter, mikWort, auftrag, ANSICHT: {} });
})();
