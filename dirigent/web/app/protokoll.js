// Das Protokoll: für Fachleute und für den Fall, dass etwas nicht geht. Neue Zeilen kommen unten dazu; wer hochgescrollt hat, bleibt, wo er ist. Unten lässt sich ein Befehl eintippen,
// auch während er noch lädt. Kopiert wird in der App: Eine Seite von der Festplatte darf nicht an die Zwischenablage
(() => {
const A = window.APP, { h, T, S, symbol, sende, knopf } = A, HOECHSTENS = 1000;
A.ANSICHT.protokoll = {
  titel: 'seite.protokoll', zurueck: 'einstellungen',
  bau(w) {
    const art = v => h('label', {}, h('input', { type: 'radio', name: 'pf', checked: v === 'alles', onchange: () => { this.nur = v === 'fehler'; this.neu('alles'); this.liste.scrollTop = this.liste.scrollHeight; } }), h('span', {}, T('protokoll.' + v)));
    this.nur = false; this.sucht = ''; this.suche = h('input', { type: 'search', 'aria-label': T('suchen'), placeholder: T('suchen'), autocomplete: 'off', spellcheck: 'false', oninput: () => { this.sucht = this.suche.value.trim().toLowerCase(); this.neu('alles'); } });
    this.feld = h('input', { type: 'text', 'aria-label': T('protokoll.eingabe'), placeholder: T('protokoll.eingabe'), autocomplete: 'off', spellcheck: 'false' });
    this.liste = h('ol', { class: 'zeilen', tabindex: '0', 'aria-label': T('seite.protokoll') }); this.unten = h('button', { type: 'button', class: 'k schwebt', hidden: true, onclick: () => { this.liste.scrollTop = this.liste.scrollHeight; } }, T('protokoll.unten'));
    this.liste.addEventListener('scroll', () => { this.unten.hidden = this.amEnde(); });
    w.append(h('div', { class: 'voll' }, h('h1', { tabindex: '-1' }, T('seite.protokoll')), h('p', { class: 'matt' }, T('protokoll.s')), h('div', { class: 'leiste' }, h('div', { class: 'segment', role: 'radiogroup', 'aria-label': T('seite.protokoll') }, art('alles'), art('fehler')), h('label', { class: 'suche' }, symbol('lupe'), this.suche), h('span', { class: 'platz' }), knopf(T('protokoll.kopieren'), () => sende({ art: 'tu', was: 'kopieren', nur: this.nur ? 'fehler' : 'alles' })), knopf(T('protokoll.pruefen'), () => { sende({ art: 'tu', was: 'pruefen' }); A.melde(T('protokoll.pruefen.s')); }), knopf(T('protokoll.bericht'), () => sende({ art: 'tu', was: 'bericht' })), knopf(T('protokoll.ordner'), () => sende({ art: 'tu', was: 'protokoll_ordner' }))), h('div', { class: 'blatt' }, this.liste, this.unten),
      h('form', { class: 'pille', onsubmit: e => { e.preventDefault(); if (A.auftrag(this.feld.value)) this.feld.value = ''; } }, this.feld, h('button', { class: 'rund voll', 'aria-label': T('start.los') }, symbol('pfeil')))));
    this.neu('alles'); this.liste.scrollTop = this.liste.scrollHeight;
  },
  amEnde() { const l = this.liste; return l.scrollHeight - l.scrollTop - l.clientHeight < 40; },
  zeile(z) { return h('li', { class: z.klasse || 'normal' }, h('time', {}, z.zeit || ''), h('span', {}, z.text)); },
  neu(was, frisch) {
    if (was !== 'alles' && was !== 'protokoll') return; const unten = this.amEnde(), passt = z => (!this.nur || z.klasse === 'fehler') && (!this.sucht || String(z.text).toLowerCase().includes(this.sucht));
    if (was === 'protokoll' && frisch) { this.liste.querySelector('.leer')?.remove(); this.liste.append(...frisch.filter(passt).map(this.zeile)); while (this.liste.children.length > HOECHSTENS) this.liste.firstChild.remove(); }
    else this.liste.replaceChildren(...S.protokoll.filter(passt).map(this.zeile));
    if (!this.liste.children.length) this.liste.append(h('li', { class: 'leer' }, T(this.sucht ? 'protokoll.nichts' : this.nur ? 'protokoll.keine_fehler' : 'protokoll.leer')));
    if (unten) this.liste.scrollTop = this.liste.scrollHeight;
  },
};
A.PROTOKOLL_MAX = HOECHSTENS;
})();
