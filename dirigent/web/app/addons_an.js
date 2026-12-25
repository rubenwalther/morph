// Verbindet den Bereich "Add-ons" (addons.js, addons.css: aus dem Entwurf, unverändert) mit dem Fenster und dem Kern. Welche es gibt, sagt der Kern (addons.fuer_seite): Ein neuer Ordner in
// dirigent/addons/ erscheint von selbst. Die Seite lädt nie Code eines Add-ons, nur sein Bild. "Ansehen" spielt es dort, wo es hingehört: auf dem Bildschirm; das Fenster macht solange Platz (app.py).
(() => {
const A = window.APP, D = window.ADDONS, { h, T, S, sende, knopf, wert, setze } = A; S.addons = null; S.laeuft = '';
const zwei = o => (o && (o[A.sprache()] || o.de)) || '', schick = (id, tat, regler = '', w = 0) => sende({ art: 'tu', was: 'addon', id, tat, regler, wert: w });
D.melde = d => d.art === 'schalter' ? schick(d.id, d.an ? 'an' : 'aus') : d.art === 'regler' ? schick(d.id, 'regler', d.regler, d.wert) : schick(d.id, d.art === 'stopp' ? 'stopp' : 'ansehen');
const alles = () => S.addons || [], fest = () => alles().map(a => ({ ...a, satz: a.geht ? a.satz : { de: T('add.ohne'), en: T('add.ohne') } }));
const an = l => Object.fromEntries(l.map(a => [a.id, !!a.an])), fehler = l => Object.fromEntries(l.map(a => [a.id, !!a.kaputt])), werte = l => Object.fromEntries(l.map(a => [a.id, Object.fromEntries(a.regler.map(r => [r.id, r.wert]))]));
const anders = (neu, alt) => Object.fromEntries(Object.entries(neu).filter(([k, w]) => JSON.stringify(w) !== JSON.stringify(alt?.[k])));  // nur was sich geändert hat: Jede Angabe gilt dort als Antwort auf einen Klick
A.BAUSTEINE.addons = () => {
  const e = h('div', { class: 'addons' }); let wie = '', alt = null;
  const neu = () => {
    const aus = wert('addons.an') === false, l = alles(), form = JSON.stringify([aus, A.sprache(), wert('anrede'), S.addons && fest().map(({ an, kaputt, regler, ...a }) => [a, regler.map(({ wert: _, ...r }) => r)])]);
    if (aus) { if (form !== wie) e.replaceChildren(h('h1', { tabindex: '-1' }, T('r.addons')), h('p', { class: 'matt' }, T('r.addons.s')), h('div', { class: 'karte' }, h('div', { class: 'reihe' }, h('div', { class: 'was' }, h('b', {}, T('add.ganzaus')), h('small', {}, T('add.ganzaus.s'))), knopf(T('add.ein'), () => setze('addons.an', true))))); wie = form; alt = null; return; }
    const jetzt = { an: an(l), werte: werte(l), fehler: fehler(l), laeuft: S.laeuft };
    if (!alt) D.zeige(e, { liste: fest(), sprache: A.sprache(), ...jetzt });
    else {
      const w = Object.fromEntries(Object.entries(jetzt.werte).map(([id, x]) => [id, anders(x, alt.werte[id])]).filter(([, x]) => Object.keys(x).length));
      D.stand({ ...(form !== wie ? { liste: fest(), sprache: A.sprache() } : {}), an: anders(jetzt.an, alt.an), werte: w, fehler: anders(jetzt.fehler, alt.fehler), ...(jetzt.laeuft !== alt.laeuft ? { laeuft: jetzt.laeuft } : {}) });
    }
    wie = form; alt = jetzt;
  };
  return { e, neu };
};
A.addonsSuche = () => alles().map(a => [zwei(a.name), zwei(a.satz)].join(' ')).join(' ');
})();
