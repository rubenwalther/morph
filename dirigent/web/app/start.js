// Die Startseite: nur er, ein Satz, ein Feld und das Letzte, was er getan hat. Dazu die Liste dahinter
(() => {
const A = window.APP, { h, T, S, symbol, sende, knopf, rund, figur, worte, zitat } = A;
const ARBEITET = ['denkt', 'spricht'], ZEICHEN = { fertig: 'ok', angehalten: 'halt', fehler: 'fehl' };
// Was in der Mitte steht: [Titel, Satz, Knopf]. Der Knopf ersetzt das Eingabefeld nur, solange er arbeitet
function lage() {
  const l = S.lage, z = l.zustand, w = worte(), mik = l.mikrofon || 'name';
  if (z === 'laedt') return [T('start.laedt'), l.mikrofon ? T('start.laedt.s') : ''];  // bis der Kern etwas sagt, behauptet die Seite nichts
  if (z === 'aus') return [T('start.beendet'), l.grund || T('start.beendet.s'), knopf(T('start.beendet.k'), () => sende({ art: 'tu', was: 'einschalten' }), { art: 'voll' }),
    l.datei ? h('button', { type: 'button', class: 'wort', onclick: () => sende({ art: 'tu', was: 'datei' }) }, T('start.beendet.datei', { datei: l.datei })) : null];
  if (z === 'hoert') return [T('start.hoert'), S.gehoert ? zitat(S.gehoert) : T('start.hoert.s')];
  if (z === 'karte') return [T('start.karte'), l.tut || T('start.karte.s'), knopf(T('anhalten'), halt, { art: 'voll', zeichen: 'stopp' })];
  if (ARBEITET.includes(z)) return [l.tut || T('start.' + z), l.schritt || '', knopf(T('anhalten'), halt, { art: 'voll', zeichen: 'stopp' })];
  if (z === 'gestoppt') return [T('start.gestoppt'), l.schritt || T('start.gestoppt.s')];
  if (z === 'fehler') return [T('start.fehler'), l.grund || ''];
  if (z !== 'ruht') return [T('start.laedt'), ''];
  const m = ['frei', 'taste', 'immer', 'aus', 'fehlt'].includes(mik) ? mik : 'name';
  return [T('start.' + m, w), T('start.' + m + (m === 'frei' && A.wert('ohr.frei_handeln') ? '.tut' : '') + '.s', w), null, m === 'aus' ? h('button', { type: 'button', class: 'wort', onclick: () => sende({ art: 'tu', was: 'mikrofon', auf: ['taste', 'frei'].includes(A.wert('ohr.hoert')) ? A.wert('ohr.hoert') : 'name' }) }, T('start.aus.k')) : m === 'fehlt' ? h('button', { type: 'button', class: 'wort', onclick: () => A.zeige('einstellungen', 'zuhoeren') }, T('start.fehlt.k')) : null];
}
const halt = () => sende({ art: 'tu', was: 'anhalten' });
function mikrofonKnopf() {
  const m = S.lage.mikrofon, zu = m === 'aus' || m === 'fehlt'; return rund(zu ? 'mikaus' : 'mik', A.mikWort(m), () => m === 'fehlt' ? A.zeige('einstellungen', 'zuhoeren') : sende({ art: 'tu', was: 'mikrofon', auf: A.mikWeiter(m) }), zu ? 'zu' : m === 'immer' ? 'dauernd' : '');
}
A.ANSICHT.start = {
  bau(w) {
    const feld = h('input', { type: 'text', 'aria-label': T('start.eingabe.l'), placeholder: T('start.eingabe'), autocomplete: 'off', spellcheck: 'false', onblur: () => setTimeout(() => { if (this.wartet) this.neu('lage'); }, 120) }); this.feld = feld;
    const zeile = h('form', { class: 'pille', onsubmit: e => { e.preventDefault(); if (A.auftrag(feld.value)) feld.value = ''; else feld.focus(); } }, h('span', { class: 'mikplatz' }), feld, h('button', { class: 'rund voll', 'aria-label': T('start.los') }, symbol('pfeil')));
    this.h1 = h('h1', { tabindex: '-1' }); this.satz = h('p'); this.dazu = h('div', { class: 'dazu' }); this.mitte = h('div', { class: 'tat' }); this.zeile = zeile; this.unten = h('div', { class: 'unten' }); const satz = this.satz, h1 = this.h1; new ResizeObserver(() => satz.classList.toggle('kurz', h1.offsetHeight > 50)).observe(h1);
    w.append(h('div', { class: 'mitte' }, figur(210), h('div', { class: 'sagt' }, h('div', { class: 'satz', 'aria-live': 'polite' }, this.h1, this.satz), this.dazu), this.mitte), this.unten); this.neu('alles');
  },
  halte() { this.mitte.replaceChildren(this.zeile); this.art = 'feld'; this.feld.focus({ preventScroll: true }); this.neu('lage'); },  // nach einem Sprachwechsel mitten im Satz geht es dort weiter
  neu(was) {
    if (['alles', 'lage', 'gehoert', 'einstellungen'].includes(was)) {
      const [t, s, k, dazu] = lage(); this.h1.closest('.sagt').classList.toggle('grund', S.lage.zustand === 'aus' && !!S.lage.grund); if (this.h1.textContent !== t) this.h1.textContent = t; if (this.satz.textContent !== s) this.satz.textContent = s; this.dazu.replaceChildren(...dazu ? [dazu] : []);
      // Wer gerade tippt, wird nicht unterbrochen: Das Feld bleibt, bis der Satz weg ist, und Anhalten steht so lange als Wort darüber
      this.wartet = !!k && document.activeElement === this.feld && !!this.feld.value.trim(); if (this.wartet) this.dazu.replaceChildren(h('button', { type: 'button', class: 'wort', onclick: S.lage.zustand === 'aus' ? () => sende({ art: 'tu', was: 'einschalten' }) : halt }, k.textContent));
      const art = k && !this.wartet ? 'k:' + S.lage.zustand + A.sprache() : 'feld'; if (this.art !== art || was === 'alles') { const hatte = this.mitte.contains(document.activeElement); this.art = art; this.mitte.replaceChildren(k && !this.wartet ? k : this.zeile); if (hatte) (art === 'feld' ? this.feld : this.h1).focus({ preventScroll: true }); }
      const m = S.lage.mikrofon + A.sprache(); if (this.mik !== m || was === 'alles') { this.mik = m; A.mitFokus(this.zeile, () => this.zeile.firstChild.replaceChildren(mikrofonKnopf())); }
    }
    if (was === 'alles' || was === 'zuletzt') {
      const e = S.zuletzt[0]; this.unten.replaceChildren(e ? h('button', { type: 'button', class: 'letztes', title: T('zuletzt.alle'), onclick: () => A.zeige('zuletzt') }, h('span', { class: 'wie ' + (e.wie || 'fertig') }, symbol(ZEICHEN[e.wie] || 'ok')), h('span', { class: 'text' }, e.text), h('time', {}, e.wann), symbol('rechts')) : '');
    }
  },
};
A.ANSICHT.zuletzt = {
  titel: 'seite.zuletzt', zurueck: 'start',
  bau(w) { this.liste = h('div', { class: 'spalte' }); w.append(this.liste); this.neu('zuletzt'); },
  neu(was) {
    if (was !== 'zuletzt' && was !== 'alles') return; const stand = JSON.stringify(S.zuletzt); if (was === 'zuletzt' && this.stand === stand && this.liste.children.length) return; this.stand = stand; const aus = [h('h1', { tabindex: '-1' }, T('seite.zuletzt'))]; let tag = null;
    if (!S.zuletzt.length) aus.push(h('p', { class: 'matt' }, T('zuletzt.leer')));
    for (const e of S.zuletzt) {
      const t = e.tag || 'heute'; if (t !== tag) { tag = t; aus.push(h('h2', {}, ['heute', 'gestern', 'frueher'].includes(t) ? T(t) : t), h('ul', { class: 'liste' })); }
      aus.at(-1).append(h('li', {}, h('span', { class: 'wie ' + (e.wie || 'fertig'), role: 'img', 'aria-label': T('wie.' + (ZEICHEN[e.wie] ? e.wie : 'fertig')) }, symbol(ZEICHEN[e.wie] || 'ok')), h('div', { class: 'text' }, h('b', {}, e.text), e.mehr && h('small', {}, e.mehr)), h('time', {}, e.wann), e.nochmal !== false && rund('nochmal', `${T('nochmal')}: ${e.text}`, () => { sende({ art: 'tu', was: 'nochmal', nr: e.nr }); A.zeige('start'); })));
    }
    A.mitFokus(this.liste, () => this.liste.replaceChildren(...aus));
  },
};
})();
