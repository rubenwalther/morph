// Das App-Fenster: nimmt Nachrichten des Kerns an (window.nachricht), zeigt eine Ansicht, kennt Zurück. Alles Weitere steht in den Dateien der Ansichten
(() => {
const A = window.APP, { h, T, S, symbol, sende, rund } = A, wurzel = document.documentElement, buehne = document.getElementById('ansicht'), kopfzeile = document.getElementById('kopf');
let jetzt = null, wo = '';
const mal = () => A.klemme(+S.werte['buehne.schrift'] || 1, .9, 1.4);
A.breit = () => innerWidth / mal() >= 720;  // bei grosser Schrift ist das Fenster früher zu schmal
function passt() { const b = A.breit(); wurzel.dataset.breite = b ? '' : 'schmal'; wurzel.style.setProperty('--frei', innerHeight / mal() - 46 + 'px'); return b; }  // --frei: so hoch ist die Ansicht, ohne die Kopfzeile
A.sprache = () => S.werte.sprache === 'en' ? 'en' : 'de';
function gewand() {  // Sprache, Anrede und Ton gelten sofort für die ganze App
  A.sprich(A.sprache(), S.werte.anrede); wurzel.lang = A.sprache() === 'en' ? 'en' : 'de-CH'; wurzel.dataset.tafel = S.werte['buehne.aussehen'] === 'hell' ? 'hell' : 'dunkel'; wurzel.style.setProperty('--schrift', mal()); passt(); document.title = A.name();
}
// Wird das Fenster für die nächste Seite grösser oder kleiner (masse, vom Fenster), stünde sie zuerst im alten da: ein Bild lang die schmale Liste, dann zwei Spalten. Bis es so weit ist, sieht man nur den Grund
let soll = null, wartet = 0; const steht = s => !s || Math.abs(s[0] - innerWidth) <= 2 && Math.abs(s[1] - innerHeight) <= 2, da = () => { clearTimeout(wartet); wartet = 0; document.body.classList.remove('gleich'); }, passend = () => { if (wartet && steht(soll?.[wo])) da(); };
function warte(war) { da(); if (steht(soll?.[wo]) || String(soll[war]) === String(soll[wo])) return; document.body.classList.add('gleich'); wartet = setTimeout(da, 200); }  // kommt nichts, geht es nach 0.2 s trotzdem weiter
const VOR = location.hash.startsWith('#beispiel') ? 'beispiel/' : ''; // Die Seite steht in der Adresse, damit ein Neuladen dort weitergeht. Mehr ist es nicht: In einer Vorschau ist das verboten, und daran darf die App nicht hängen bleiben
A.merke = (seite, wohin) => { try { history.replaceState(null, '', '#' + VOR + seite + (wohin ? '/' + wohin : '')); } catch { /* dann eben nicht */ } };
A.kopf = () => {
  A.mitFokus(kopfzeile, () => kopfNeu()); };
const kopfNeu = () => {
  const v = jetzt, hin = v && (v.hoch || v.zurueck) && !v.oben?.(), schmalListe = v?.rahmen?.classList.contains('nurliste');
  kopfzeile.replaceChildren(...[hin && rund('zurueck', T('zurueck'), A.zurueck), v?.titel === 'seite.einstellungen' && h('span', { class: 'ort' }, T(v.titel)), h('span', { class: 'platz', onmousedown: e => { if (e.button === 0 && wurzel.dataset.leiste === 'eigen') sende({ art: 'fenster', was: 'ziehen' }); }, ondblclick: () => { if (wurzel.dataset.leiste === 'eigen') sende({ art: 'fenster', was: 'gross' }); } }), wo === 'start' && rund('regler', T('seite.einstellungen'), () => A.zeige('einstellungen')),
    wurzel.dataset.leiste === 'eigen' && h('div', { class: 'fenster' }, rund('klein', T('fenster.klein'), () => sende({ art: 'fenster', was: 'klein' })), rund('gross', T('fenster.gross'), () => sende({ art: 'fenster', was: 'gross' })), rund('weg', T('fenster.zu'), () => sende({ art: 'fenster', was: 'zu' }), 'schliesst'))].filter(Boolean)); wurzel.dataset.liste = schmalListe ? 'ja' : '';
};
A.zeige = (seite, wohin) => {
  if (!Object.hasOwn(A.ANSICHT, seite)) return; jetzt?.zu?.(); const war = wo; wo = seite; jetzt = A.ANSICHT[seite]; wurzel.dataset.seite = seite; buehne.replaceChildren(); jetzt.bau(buehne, wohin); A.kopf(); A.merke(seite, wohin); if (war) warte(war);
  sende({ art: 'seite', seite, rubrik: wohin || '' }); if (war && seite !== 'einrichten') buehne.querySelector('h1')?.focus({ preventScroll: true });
};
A.zurueck = () => { if (jetzt?.hoch?.()) return A.kopf(); if (jetzt?.zurueck) A.zeige(jetzt.zurueck); };
A.neu = (was, d) => { if (was === 'einstellungen' && (!d || d.some(i => ['buehne.skin', 'aurora.look', 'buehne.aussehen'].includes(i)))) A.haltung(); if (was === 'einstellungen' && (!d || d.some(i => ['sprache', 'anrede', 'buehne.aussehen', 'buehne.schrift', 'name'].includes(i)))) { const alt = A.sprache() + S.werte.anrede !== A.gilt; A.gilt = A.sprache() + S.werte.anrede; gewand(); if (alt && jetzt) return neuBauen(); } jetzt?.neu?.(was, d); };
function neuBauen() { const text = wo === 'start' ? jetzt.feld?.value : ''; const dort = wo === 'start' && document.activeElement === jetzt.feld; A.mitFokus(document.body, () => baueNeu()); if (text && wo === 'start') { jetzt.feld.value = text; if (dort) jetzt.halte(); } }
function baueNeu() { const ort = wo === 'einstellungen' ? jetzt.offen : '', y = document.querySelector('.inhalt')?.scrollTop || 0; if (wo === 'einrichten') { jetzt.umbauen(); return A.kopf(); } jetzt.zu?.(); buehne.replaceChildren(); jetzt.bau(buehne, ort); A.kopf(); const i = document.querySelector('.inhalt'); if (i) i.scrollTop = y; }

// Was hereinkommt, wird einmal geprüft: Eine kaputte Zeile darf nicht die ganze Seite anhalten
const liste = l => Array.isArray(l) ? l.filter(x => x && typeof x === 'object') : [], paare = o => o && typeof o === 'object' && !Array.isArray(o) ? o : {};
const an = {
  ansicht: d => A.zeige(d.seite, d.rubrik),
  einstellungen: d => {
    if (d.ganz) { S.fest = {}; S.werte = {}; S.offen = {}; S.wahl = {}; S.gesperrt = {}; } for (const [id, w] of Object.entries(paare(d.werte))) A.bestaetige(id, w); for (const [id, l] of Object.entries(paare(d.wahl))) S.wahl[id] = liste(l).filter(x => 'wert' in x); Object.assign(S.gesperrt, paare(d.gesperrt));
    if (Array.isArray(d.neustart)) S.neustart = d.neustart; if (d.schirme) S.schirme = liste(d.schirme).filter(s => ['x', 'y', 'b', 'h'].every(k => Number.isFinite(s[k])) && s.b > 0 && s.h > 0).map(s => ({ ...s, wert: String(s.wert) })); if (d.extra) { const l = liste(d.extra).filter(x => x.id && x.name), neu = JSON.stringify(l) !== JSON.stringify(S.extra); S.extra = l; if (!neu) delete d.extra; }
    A.neu('einstellungen', Object.keys(paare(d.werte))); if (d.extra) A.neu('extra');
  },
  abgelehnt: d => { if (d.id) { A.bestaetige(d.id); A.neu('einstellungen', [d.id]); } A.melde(d.grund || T('nicht_moeglich'), null, 'rot'); },
  lage: d => { S.lage = { mikrofon: S.lage.mikrofon, zustand: S.lage.zustand, ...(d.zustand ? {} : S.lage), ...d }; if (d.zustand !== 'hoert' && wo !== 'einrichten') S.gehoert = ''; A.haltung(); A.neu('lage'); },
  zuletzt: d => { S.zuletzt = liste(d.eintraege); A.neu('zuletzt'); },
  wuensche: d => { S.wuensche = liste(d.eintraege).filter(x => typeof x.text === 'string'); A.neu('wuensche'); },
  kosten: d => { S.kosten = { heute: +d.heute || 0, monat: +d.monat || 0 }; A.neu('kosten'); },
  reflexe: d => { S.reflexe = { an: d.an === true, liste: liste(d.liste).filter(r => r.id && r.titel) }; A.neu('reflexe'); },
  pegel: d => A.pegel(d.wert),
  gehoert: d => { S.gehoert = String(d.text || ''); S.fertig = !!d.fertig; A.neu('gehoert'); },
  gerufen: d => { S.ruf = { wartet: false, gehoert: !!d.gehoert }; A.neu('ruf'); },
  taste: d => { S.taste = { ...S.taste, ...d }; if (d.id) { S.fest['tasten.sprechen'] = S.werte['tasten.sprechen'] = String(d.id); S.taste.wartet = false; } A.neu(d.id ? 'einstellungen' : 'taste', d.id ? ['tasten.sprechen'] : undefined); },
  stimme_spielt: d => { S.stimme_spielt = d.stimme || ''; A.neu('stimme'); },
  protokoll: d => { const z = liste(d.zeilen); S.protokoll = (d.neu ? S.protokoll.concat(z) : z).slice(-A.PROTOKOLL_MAX); A.neu('protokoll', d.neu ? z : null); },
  einrichten: d => { S.einrichten = { ...S.einrichten, ...d }; if (wo === 'einrichten') A.neu('einrichten'); else A.zeige('einrichten'); },
  angehalten: d => { S.angehalten = d.wie || 'knopf'; A.neu('angehalten'); },
  addons: d => { S.addons = liste(d.liste).filter(a => typeof a.id === 'string' && Array.isArray(a.regler)); S.laeuft = typeof d.laeuft === 'string' ? d.laeuft : ''; A.neu('addons'); },
  meldung: d => A.melde(d.text, null, d.rot ? 'rot' : ''),
  fenster: d => { if (d.leiste) wurzel.dataset.leiste = d.leiste; wurzel.toggleAttribute('data-gross', !!d.gross); A.kopf(); },
  masse: d => { soll = d.soll ? paare(d.soll) : null; passend(); },  // wie gross das Fenster für jede Seite würde; ohne: Es bleibt, wie es ist
};
window.nachricht = d => { const f = d && Object.hasOwn(an, d.art) && an[d.art]; if (f) f(d); else console.warn('unbekannt', d && d.art); };
A.NACHRICHTEN = Object.keys(an);

addEventListener('keydown', e => {
  if (e.key === 'Escape' && (S.taste.wartet || S.ruf?.wartet)) { A.brichAb(); A.neu('ruf'); return A.neu('taste'); }
  if (e.key === 'Escape' && !e.defaultPrevented) { const f = document.activeElement; if (f?.matches?.('input[type=search]') && f.value) { f.value = ''; f.dispatchEvent(new Event('input')); } else if (wo !== 'einrichten' && wo !== 'start') A.zurueck(); }
  if (e.key === 'f' && (e.ctrlKey || e.metaKey) && ['einstellungen', 'protokoll'].includes(wo)) { e.preventDefault(); (jetzt.suche || jetzt.feld).focus(); }
});
let breit = A.breit(); addEventListener('resize', () => { const b = passt(); passend(); if (b !== breit) { breit = b; if (wo === 'einstellungen') { if (b && jetzt.rahmen.classList.contains('nurliste')) jetzt.geh(jetzt.offen || 'name'); A.kopf(); } } });
for (const [id, w] of Object.entries(window.VON_ANFANG || {})) A.bestaetige(id, w); gewand(); A.gilt = A.sprache() + S.werte.anrede; const [seite, wohin] = (location.hash.slice(1).replace(/^beispiel\/?/, '') || new URLSearchParams(location.search).get('seite') || '').split('/'); A.zeige(Object.hasOwn(A.ANSICHT, seite) ? seite : 'start', wohin); window.bereit = true; sende({ art: 'bereit' });
})();
