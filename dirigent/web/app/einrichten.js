// Der erste Start. Das Gespräch führt (kennenlernen.py), diese Seite zeigt genau den Schritt, in dem es ist, und entscheidet nichts selbst. Alles, was sie zeigt, steht in der
// Nachricht "einrichten" (kennenlernen.bild): schritt, stand, phase, wahl ... Jeder Klick geht als { art: 'tu', was: 'einrichten', tat, wert, feld, gang } hinaus und wirkt dort wie der gesprochene Satz.
// "gang" ist die Nummer des Stands und kommt mit jedem Klick zurück: War die Stimme schneller, zählt er nicht, und die Seite bekommt den neuen Stand
(() => {
const A = window.APP, { h, T, S, symbol, sende, knopf, figur, taste } = A;
const LEER = { schritt: '', schritte: [], rest: 0, erster: true, phase: '', stand: 'wartet', grund: '', satz: '', gehoert: '', taste: false, hoert: true, haltung: 'ruht', wahl: [], wert: '', wie: '', mehr: '', bilder: '', wieder: false };
const lies = () => { const e = { ...LEER, ...S.einrichten }; if (!Array.isArray(e.wahl)) e.wahl = []; return e; };
const klick = (tat, wert = '') => { const f = A.ANSICHT.einrichten.s?.f; sende({ art: 'tu', was: 'einrichten', tat, wert, feld: f && !f.closest('[hidden]') ? f.value : '', gang: S.einrichten.gang || 0 }); };
const kl = (text, was) => h('button', { type: 'button', class: 'wort', onclick: was }, text), je = (platz, stand, ...k) => { const n = JSON.stringify(stand) + A.gilt; if (platz.stand !== n) { platz.stand = n; A.mitFokus(platz, () => platz.replaceChildren(...k.flat().flatMap(x => typeof x === 'function' ? x() : x).filter(Boolean))); } };
const rufname = e => e.wert || A.name(), haken = z => h('span', { class: 'kreis' }, symbol(z || 'haken'));

// Ein Stück der Tastatur, damit man die Taste findet: für die rechte Umschalttaste gezeichnet, für jede andere steht nur ihr Name da
function tastatur() {
  const k = (t, b, an) => h('kbd', { class: an ? 'hier' : '', stil: { '--b': b + 'px' } }, t); if (A.tastenId() !== 'rshift') return h('div', { class: 'tastatur' }, h('div', {}, k(taste().replace(/^(die|the) /, '').replace(/^./, c => c.toUpperCase()), 210, true)));
  const [oben, unten] = A.sprache() === 'en' ? ['L;\'', ',./'] : ['LÖÄ', ',.-'], reihe = z => [...z].map(t => k(t, 46));
  return h('div', { class: 'tastatur', role: 'img', 'aria-label': taste() }, h('div', {}, ...reihe(oben), k(T('s.hallo.enter'), 94)), h('div', {}, ...reihe(unten), k(T('s.hallo.umschalt'), 150, true)));
}
let misst = false; const messe = an => { if (an !== misst) { misst = an; sende({ art: 'tu', was: 'pegel', an }); } };

const STUMM = ['stumm', 'undeutlich'];  // die Taste geht, nur kommt kein Wort an: Dann gehört der Platz dem Mikrofon

// Je Schritt: titel(e), zeile(e) darunter (sagt er etwas dazu, steht das dort), bau() -> Elemente, neu(e), vor(e): geht es hier mit "Weiter" vorwärts, oder ist noch etwas zu tun?
const SCHRITTE = {
  hallo: {
    titel: e => e.stand === 'gut' ? T('s.hallo.da') : e.phase === 'taste' ? T('s.hallo.waehle') : !e.hoert ? T('s.hallo.taub') : e.taste ? T('s.hallo.hoert') : STUMM.includes(e.grund) ? T('s.hallo.stumm') : T(e.wieder ? 's.hallo.jetzt' : 's.hallo'),
    zeile: e => e.stand === 'gut' ? T('s.hallo.da.s') : e.grund === 'laedt' ? T('s.hallo.laedt') : '', vor: e => e.stand === 'gut' || !e.hoert,
    bau() { this.tast = h('div'); this.wort = h('p', { class: 'gehoert', 'aria-live': 'polite' }); this.mik = null; this.hilfe = h('div', { class: 'stapel' }); this.dazu = h('div', { class: 'nebenbei' }); return [this.tast, this.wort, this.hilfe, this.dazu]; },
    neu(e, was) {
      const waehlt = e.phase === 'taste', gut = e.stand === 'gut', stumm = STUMM.includes(e.grund) && !gut && !waehlt, gesperrt = e.grund === 'gesperrt';
      je(this.tast, [A.tastenId(), waehlt, stumm], waehlt || stumm ? null : tastatur); this.tast.firstChild?.classList.toggle('gedrueckt', !!e.taste); this.wort.textContent = e.gehoert ? A.zitat(e.gehoert) : ''; this.wort.hidden = !e.gehoert || !gut;
      je(this.hilfe, [stumm, e.grund === 'stumm' || gesperrt, e.grund === 'keine_taste' && !gut && !waehlt], () => { this.mik = stumm ? A.BAUSTEINE.mikrofon('ohr.mikrofon') : null; return this.mik?.e; }, (e.grund === 'stumm' || gesperrt) && !gut && knopf(T('s.hallo.einstellung'), () => klick('einstellung')), e.grund === 'keine_taste' && !gut && !waehlt && knopf(T('s.hallo.taste'), () => klick('taste')));
      A.ANSICHT.einrichten.raum.dataset.eng = stumm || gut || !e.hoert ? 'ja' : ''; this.mik?.neu(was); messe(stumm); this.hilfe.hidden = !this.hilfe.children.length;
      je(this.dazu, [waehlt, gut, e.hoert, e.grund], waehlt ? kl(T('abbrechen'), () => klick('abbrechen')) : gut ? null : [e.hoert && e.grund !== 'keine_taste' && kl(T('s.hallo.taste'), () => klick('taste')), e.hoert && !e.grund && kl(T('s.hallo.mik'), () => klick('klemmt')), kl(T('s.hallo.sprache'), () => klick('sprache'))]);
    },
    zu() { messe(false); },
  },
  name: {
    titel: e => e.stand === 'gut' ? T('s.name.ja', { name: rufname(e) }) : e.phase === 'rufen' ? T('s.name.rufen') : T('s.name'), zeile: e => e.stand === 'gut' || e.phase === 'rufen' ? '' : T(e.hoert ? 's.name.s' : 's.name.s.klick'), vor: () => true,
    bau() {
      this.wort = h('p', { class: 'gehoert' }); this.f = h('input', { type: 'text', class: 'gross', 'aria-label': T('s.name'), maxlength: '24', autocomplete: 'off', spellcheck: 'false', value: lies().wert, oninput: () => { this.tippt = true; } }); this.kennt = lies().wert; this.tippt = false;
      this.form = h('form', { onsubmit: ev => { ev.preventDefault(); weiter(); } }, this.f); this.k = h('div', { class: 'vorschlaege' }); return [this.wort, this.form, this.k];
    },
    neu(e) {
      const frei = e.phase !== 'rufen' && e.stand !== 'gut'; this.form.hidden = this.k.hidden = !frei; this.wort.hidden = frei || !e.gehoert && e.phase !== 'rufen'; this.wort.textContent = e.phase === 'rufen' && e.stand !== 'gut' ? A.zitat(T('s.name.ruf', { name: rufname(e) })) : e.gehoert ? A.zitat(e.gehoert) : '';
      if (e.wert !== this.kennt) { this.kennt = e.wert; if (!this.tippt || !frei) { this.f.value = e.wert; this.tippt = false; } }  // nie in ein angefangenes Wort hinein
      je(this.k, e.wahl, () => e.wahl.filter(w => w.id !== e.wert).map(w => knopf(w.name, () => { this.tippt = false; klick('wahl', w.id); })));
    },
    fokus() { this.f.focus({ preventScroll: true }); this.f.select(); },
  },
  anrede: {
    titel: e => e.stand === 'gut' && e.wert ? T('s.anrede.da', { nutzer: e.wert }) : T('s.anrede'), zeile: () => '', vor: () => true,
    bau() {
      const e = lies(), f = this.f = h('input', { type: 'text', class: 'feld', 'aria-labelledby': 'en', maxlength: '40', autocomplete: 'off', spellcheck: 'false', placeholder: T('s.anrede.leer'), value: e.wert, oninput: () => { this.tippt = true; } }); this.kennt = e.wert; this.tippt = false;
      this.g = e.wahl.map(w => h('label', { class: 'gross' }, h('input', { type: 'radio', class: 'punkt', name: 'ea', value: w.id, onchange: () => klick('wahl', w.id) }), h('span', {}, T('s.anrede.' + w.id)))); this.l = h('label', { id: 'en', class: 'matt' }, T('s.anrede.nutzer'));
      return [this.g.length ? h('div', { class: 'gewaehlt', role: 'radiogroup', 'aria-label': T('e.anrede') }, this.g) : null, this.l, h('form', { onsubmit: ev => { ev.preventDefault(); weiter(); } }, f)].filter(Boolean);
    },
    neu(e) { for (const x of this.g) x.firstChild.checked = !!e.wahl.find(w => w.id === x.firstChild.value)?.gewaehlt; if (e.wert !== this.kennt) { this.kennt = e.wert; if (!this.tippt || e.stand === 'gut') { this.f.value = e.wert; this.tippt = false; } } if (e.phase === 'nur_name' && this.phase !== 'nur_name') this.f.focus({ preventScroll: true }); this.phase = e.phase; },
  },
  stimme: {
    titel: e => T(e.stand === 'gut' ? 's.stimme.so' : 's.stimme'), zeile: () => '', vor: () => true,
    bau() { this.k = h('div', { class: 'karte', role: 'radiogroup', 'aria-label': T('e.mund.stimme') }); this.ohne = h('input', { type: 'checkbox', role: 'switch', class: 'schalter', onchange: () => A.setze('mund.redet', this.ohne.checked ? 'nichts' : 'normal', true) }); this.leise = h('label', { class: 'leiser' }, this.ohne, h('span', {}, T('s.stimme.ohne'))); return [this.k, this.leise]; },
    neu(e) {
      je(this.k, e.wahl.map(w => [w.id, w.name, w.art]), () => e.wahl.map(w => h('div', { class: 'reihe' }, h('label', { class: 'fuell' }, h('input', { type: 'radio', class: 'punkt', name: 'es', value: w.id, onchange: () => klick('wahl', w.id) }), h('span', { class: 'was' }, h('b', {}, w.name), h('small', {}, A.hatText('stimme.' + w.art) ? T('stimme.' + w.art) : ''))),
        h('div', { class: 'welle', 'aria-hidden': 'true', hidden: true }, [6, 12, 20, 14, 18, 9, 15, 7].map((x, i) => h('i', { stil: { '--h': x + 'px', '--i': i } }))), h('button', { type: 'button', class: 'k klein', onclick: () => klick('probe', w.id) }))));
      e.wahl.forEach((w, i) => { const z = this.k.children[i], b = z.querySelector('button'), wort = T(w.spielt ? 'genug' : 'anhoeren'); z.querySelector('input').checked = !!w.gewaehlt; z.querySelector('.welle').hidden = !w.spielt; if (b.textContent !== wort) { b.replaceChildren(symbol(w.spielt ? 'stopp' : 'spiel'), h('span', {}, wort)); b.setAttribute('aria-label', `${wort}: ${w.name}`); } });
      this.leise.hidden = A.wert('mund.redet') === undefined; this.ohne.checked = A.wert('mund.redet') === 'nichts';
    },
  },
  aussehen: {
    titel: () => T('s.aussehen'), zeile: () => '', vor: () => true,
    bau() { this.b = A.bilder(v => klick('wahl', v)); this.g = A.BAUSTEINE.segment('buehne.schrift', { werte: [1, 1.15, 1.3] }); this.g.e.querySelector('small')?.remove(); return [this.b.e, this.g.e]; },
    neu(e) { this.b.neu(e.wahl.find(w => w.gewaehlt)?.id || 'dunkel'); this.g.neu(); this.g.e.hidden = A.wert('buehne.schrift') === undefined; },
  },
  denken: {
    titel: e => T(e.stand === 'gut' ? 's.denken.da' : 's.denken'), zeile: () => T('s.denken.s'), vor: e => e.stand === 'gut',
    bau() { this.k = h('div', { class: 'stapel' }); this.mehr = h('p', { class: 'mehr' }); return [this.mehr, this.k]; },
    neu(e) {
      je(this.k, [e.wahl, e.stand, e.phase], () => e.wahl.map(w => { const dran = w.gewaehlt && e.phase, da = w.gewaehlt && e.stand === 'gut'; return h('button', { type: 'button', class: 'wahl' + (w.gewaehlt ? ' an' : ''), disabled: e.phase === 'prueft' || e.stand === 'gut' && !da, onclick: () => klick('wahl', w.id) }, h('span', { class: 'was' }, h('b', {}, T('e.gehirn.weg.' + w.id)), h('small', {}, da ? T('s.denken.da') : dran ? T('s.denken.' + e.phase) : T(`e.gehirn.weg.${w.id}.s`))), symbol(da ? 'ok' : 'rechts')); }));
      this.mehr.textContent = e.mehr; this.mehr.hidden = !e.mehr;
    },
  },
  auftrag: {
    titel: e => e.stand === 'gut' ? T('s.auftrag.da') : e.phase === 'laeuft' ? S.lage.tut || T('s.auftrag.tut') : T('s.auftrag'), zeile: e => e.stand === 'gut' ? T('s.auftrag.da.s') : e.phase === 'laeuft' ? S.lage.schritt || '' : T(e.hoert ? 's.auftrag.s' : 's.auftrag.s.klick'), vor: e => e.stand === 'gut',
    bau() { this.k = h('div', { class: 'stapel' }); this.halt = knopf(T('anhalten'), () => klick('anhalten'), { zeichen: 'stopp' }); this.voraus = h('input', { type: 'checkbox', role: 'switch', class: 'schalter', onchange: () => A.setze('gehirn.vorausdenken', this.voraus.checked, true) }); this.frueh = h('label', { class: 'leiser' }, this.voraus, h('span', {}, T('s.auftrag.frueh'))); this.bilder = h('div', { class: 'stapel' }, h('p', { class: 'nachsatz' }, T('s.auftrag.bilder')), this.frueh); return [this.k, this.halt, this.bilder]; },
    // Wohin die Bilder gehen, steht hier vor dem ersten Auftrag. Den Schalter gibt es nur, wo eines schon beim Sprechen hinausgeht
    neu(e) { this.bilder.hidden = !e.bilder || e.stand === 'gut'; this.frueh.hidden = e.bilder !== 'frueh' || A.wert('gehirn.vorausdenken') === undefined; this.voraus.checked = A.wert('gehirn.vorausdenken') !== false; this.halt.hidden = e.phase !== 'laeuft'; je(this.k, e.wahl.map(w => w.name), () => e.wahl.map(w => h('button', { type: 'button', class: 'wahl', onclick: () => klick('wahl', w.id) }, h('span', { class: 'was' }, h('q', {}, w.name)), symbol('pfeil')))); for (const b of this.k.children) b.disabled = e.phase === 'laeuft' || e.stand === 'gut'; },
  },
  anhalten: {
    titel: e => T(e.stand === 'gut' ? 's.anhalten.da' : e.phase === 'nicht' ? 's.anhalten.nicht' : 's.anhalten'), zeile: e => T(e.stand === 'gut' ? 's.anhalten.da.s' : 's.anhalten.s'), vor: e => e.stand === 'gut',
    bau() { this.wie = Object.fromEntries(['esc', 'pause', 'sag'].map(k => [k, h('li', {}, haken(), h('div', {}, T('stopp.' + k)))])); this.k = h('div', { class: 'nebenbei' }); return [h('ul', { class: 'haken' }, Object.values(this.wie)), this.k]; },
    neu(e) { for (const [k, x] of Object.entries(this.wie)) x.classList.toggle('an', e.stand === 'gut' && e.wie === k); this.wie.sag.hidden = !e.hoert; je(this.k, [e.phase], e.phase === 'zaehlt' ? knopf(T('anhalten'), () => klick('anhalten'), { zeichen: 'stopp' }) : e.phase === 'nicht' ? knopf(T('nochmal'), () => klick('nochmals')) : null); },
  },
  nie: {
    titel: () => T('s.nie'), zeile: () => '', vor: () => true, bau() { this.s = h('p', { class: 'nachsatz', 'aria-live': 'polite' }); return [h('ul', { class: 'nie' }, [1, 2, 3].map(i => h('li', {}, symbol('schloss'), T('s.nie.' + i)))), this.s]; },
    neu(e) { const t = e.stand === 'gut' ? e.satz || T('s.nie.nein') : T(e.phase === 'karte' ? e.hoert ? 's.nie.karte' : 's.nie.karte.klick' : 's.nie.s'); if (this.s.textContent !== t) this.s.textContent = t; }, stumm: true,
  },
};

const einmal = f => ev => { if (!(ev?.detail > 1)) f(); };  // ein nervöser Doppelklick auf Weiter überspringt nicht den nächsten Schritt
const weiter = () => klick('weiter');
// Name, Anrede, Sprache, Aussehen und Taste kommen mit dem Stand: So wechselt die ganze Seite im selben Augenblick wie das Gespräch
let gleicht = false; function gleiche(e) { const neu = Object.entries(e.werte || {}).filter(([id, w]) => S.werte[id] !== w); if (gleicht || !neu.length) return; for (const [id, w] of neu) A.bestaetige(id, w); gleicht = true; try { A.neu('einstellungen', neu.map(x => x[0])); } finally { gleicht = false; } }
let gefragt = 0; const frag = e => { if (e.phase === 'schluessel' && gefragt !== e.gang) { gefragt = e.gang; sende({ art: 'tu', was: 'verbinden', weg: 'api' }); } };  // Der Schlüssel wird nie hier eingegeben: Dafür öffnet die App ihren Dialog
A.ANSICHT.einrichten = {
  titel: 'seite.einrichten', eigen: true,
  bau(w) {
    this.h1 = h('h1', { tabindex: '-1', 'aria-live': 'polite' }); this.zeile = h('p', { class: 'zeile', 'aria-live': 'polite' }); this.platz = h('div', { class: 'probe' }); this.zeit = h('span', {}); this.spaeter = h('button', { type: 'button', class: 'leise', onclick: einmal(() => klick('spaeter')) }); this.spring = h('button', { type: 'button', class: 'leise', onclick: einmal(weiter) }); this.weiter = knopf(' ', einmal(weiter), { art: 'voll' });
    this.s = null; this.gezeigt = ''; w.append(this.raum = h('div', { class: 'gespraech' }, h('div', { class: 'links' }, this.h1, this.zeile, this.platz), figur(440), h('footer', {}, this.zeit, this.spaeter, h('span', { class: 'platz' }), this.spring, this.weiter)));
    if (SCHRITTE[lies().schritt]) this.neu('einrichten'); else { this.leer(); setTimeout(() => { if (this.raum.isConnected && !SCHRITTE[lies().schritt]) A.zeige('start'); }, S.einrichten.schritt === '' ? 0 : 2500); }  // es läuft kein Gespräch (mehr), oder der Stand kommt gleich
  },
  leer() { this.h1.textContent = T('start.laedt'); for (const x of [this.zeile, this.spaeter, this.spring, this.weiter]) x.hidden = true; },
  stelle(s) { this.s?.zu?.(); this.gezeigt = s; this.s = SCHRITTE[s]; this.s.phase = ''; this.raum.dataset.schritt = s; this.platz.className = 'probe s-' + s; this.platz.replaceChildren(...this.s.bau()); },
  // Andere Sprache oder Anrede: derselbe Schritt mit neuen Worten; was gerade im Feld steht, bleibt
  umbauen() { if (!this.s) return; const f = this.s.f, t = f?.value, tippt = this.s.tippt, dort = f && document.activeElement === f; this.stelle(this.gezeigt); if (this.s.f && tippt) { this.s.f.value = t; this.s.tippt = true; } if (dort) this.s.f?.focus({ preventScroll: true }); this.neu('alles'); },
  hoch() { klick('zurueck'); return true; }, oben: () => lies().erster !== false,
  neu(was) {
    const e = lies(); if (S.einrichten.schritt === '') return A.zeige('start'); if (!SCHRITTE[e.schritt]) return; if (was === 'einrichten') gleiche(e);
    const anders = e.schritt !== this.gezeigt, erst = !this.gezeigt; if (anders) this.stelle(e.schritt); this.s.neu(e, was);
    const t = this.s.titel(e), z = this.s.stumm ? '' : e.satz || this.s.zeile(e), vor = this.s.vor(e), nur = e.schritte?.length === 1; if (this.h1.textContent !== t) this.h1.textContent = t; if (this.zeile.textContent !== z) this.zeile.textContent = z; this.zeile.hidden = !z; this.zeile.classList.toggle('sagt', !!e.satz && e.stand !== 'gut');
    this.zeit.textContent = nur ? '' : T('zeit.' + (e.erster && !e.wieder ? 3 : e.rest > 3 ? 2 : e.rest > 0 ? 1 : 0)); this.spaeter.textContent = T('s.spaeter'); this.spaeter.hidden = !e.rest && !nur || nur && vor; this.spring.textContent = T('ueberspringen'); this.spring.hidden = vor || nur; this.weiter.hidden = !vor; this.weiter.lastChild.textContent = T(e.rest ? 'weiter' : 'fertig');
    S.haltung = e.haltung; A.haltung(S.haltung); if (anders) { A.kopf(); if (this.s.fokus) this.s.fokus(); else this.h1.focus({ preventScroll: true }); } frag(e); if (erst) klick('da');
  },
  zu() { klick('fort'); this.s?.zu?.(); this.s = null; this.gezeigt = ''; S.haltung = ''; A.haltung(); },
};
// Ging das Fenster zu, geht das Gespräch mit der Stimme allein weiter. Geht es wieder auf, stimmt der Stand von vorhin nicht mehr: Der Kern schickt darauf den neuen
document.addEventListener('visibilitychange', () => { const v = A.ANSICHT.einrichten; if (v.s && v.raum.isConnected) klick(document.hidden ? 'fort' : 'da'); });
})();
