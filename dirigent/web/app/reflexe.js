// Die Sammlung: was er ohne Nachdenken kann. Jeder Reflex hat seine eigene Linie, jeder Punkt ist ein Handgriff (Entwurf design_92, Nummer 3). Was hier steht, kommt vom Kern (reflexe.Reflexe.fuer_app)
(() => {
const A = window.APP, { h, T, S, symbol, sende, knopf, rund, ruhig } = A, NS = 'http://www.w3.org/2000/svg', B = 176, H = 62;
const zahl = v => { const n = +v || 0; return Number.isInteger(n) || Math.abs(n) >= 100 ? String(Math.round(n)) : n.toFixed(1); }, dauer = s => s < 60 ? T('rx.sek', { n: Math.round(s) }) : T('rx.min', { n: (s / 60).toFixed(1) });
const ort = ([x, y]) => [8 + A.klemme(+x || 0, 0, 1) * (B - 16), 8 + A.klemme(+y || 0, 0, 1) * (H - 16)];
// Der Weg der Hand schwingt, eine Kurve aus Punkten steigt in Stufen
function weg(p, stufen) {
  let s = `M${p[0].map(v => v.toFixed(1))}`; for (let i = 0; i < p.length - 1; i++) {
    if (stufen) { s += `L${p[i + 1][0].toFixed(1)} ${p[i][1].toFixed(1)}L${p[i + 1].map(v => v.toFixed(1)).join(' ')}`; continue; }
    const [a, c, e, g] = [p[Math.max(i - 1, 0)], p[i], p[i + 1], p[Math.min(i + 2, p.length - 1)]]; s += `C${(c[0] + (e[0] - a[0]) / 6).toFixed(1)} ${(c[1] + (e[1] - a[1]) / 6).toFixed(1)} ${(e[0] - (g[0] - c[0]) / 6).toFixed(1)} ${(e[1] - (g[1] - c[1]) / 6).toFixed(1)} ${e.map(v => v.toFixed(1)).join(' ')}`;
  } return s;
}
const svg = (tag, eigen) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(eigen)) e.setAttribute(k, v); return e; };
function linie(r) {
  const p = (r.linie?.length > 1 ? r.linie : [[0, .5, 1], [1, .5, 1]]), q = p.map(ort), bild = svg('svg', { class: 'bahn', viewBox: `0 0 ${B} ${H}`, 'aria-hidden': 'true' }); bild.append(svg('path', { d: weg(q, r.punkte), pathLength: 100 }), ...q.map(([x, y], i) => svg('circle', { cx: x.toFixed(1), cy: y.toFixed(1), r: 4, class: p[i][2] ? '' : 'offen' }))); return bild;
}
const teile = r => { const [n, sitzen] = r.griffe || [0, 0], e = r.einheit || T('rx.punkte');
  if (r.zustand === 'gebrochen') return [h('small', {}, h('u', {}, T('rx.gebrochen'))), h('small', {}, T(r.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: r.gelaufen }))];
  if (r.zeigt) return [h('small', {}, T('rx.zeigt')), h('small', {}, T(r.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: r.gelaufen }))];
  if (!r.kann) return [h('small', {}, T('rx.uebt', { n: r.versuche })), n ? h('small', {}, T('rx.sitzen', { n: sitzen, von: n })) : r.punkte && h('small', {}, `${zahl(r.jetzt)} ${e}`)];
  if (r.punkte) return [h('small', {}, h('u', {}, `${zahl(r.jetzt)} ${e}`), r.zuerst !== r.jetzt && ' ' + T('rx.statt', { was: zahl(r.zuerst) })), h('small', {}, T(r.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: r.gelaufen }))];
  const spart = r.gelaufen * ((+r.zuerst || 0) - (+r.jetzt || 0)); return [h('small', {}, h('u', {}, `${(+r.jetzt || 0).toFixed(1)} s`), r.zuerst > r.jetzt + .05 && ' ' + T('rx.statt', { was: `${(+r.zuerst).toFixed(1)} s` })), h('small', {}, T(r.gelaufen === 1 ? 'rx.mal1' : 'rx.mal', { n: r.gelaufen }), spart >= 5 && ', ' + T('rx.gespart', { was: dauer(spart) }))]; };
const tu = (tat, r, neu) => sende({ art: 'tu', was: 'reflex', tat, id: r.id, ...(neu === undefined ? {} : { neu }) });
function zieh(k, r) {  // ein Punkt läuft die Linie entlang: So sieht man, was gleich geschieht
  if (ruhig) return; const p = k.querySelector('path'), v = k.querySelector('svg.bahn'), punkt = k.querySelector('.punkt'), l = p.getTotalLength(), s = v.clientWidth / B, y0 = v.offsetTop + (v.clientHeight - H * s) / 2;
  punkt.animate(Array.from({ length: 30 }, (_, i) => { const q = p.getPointAtLength(l * i / 29); return { transform: `translate(${v.offsetLeft + q.x * s - 4.5}px,${y0 + q.y * s - 4.5}px) scale(1.3)`, opacity: 1 }; }), { duration: 700, easing: 'cubic-bezier(.3,0,.2,1)' });
}
function karte(r) {
  const name = h('input', { type: 'text', class: 'rxname', value: r.titel, maxlength: '60', 'aria-label': T('rx.name'), title: T('rx.name'), autocomplete: 'off', spellcheck: 'false', onkeydown: e => { if (e.key === 'Enter') name.blur(); if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); name.value = r.titel; name.blur(); } },
    onchange: () => { const neu = name.value.trim(); if (!neu) name.value = r.titel; else if (neu !== r.titel) tu('umbenennen', r, neu); } });
  const k = h('div', { class: 'rxkarte' + (r.zustand === 'gebrochen' ? ' bruch' : r.kann ? '' : ' uebt'), role: 'group', 'aria-label': r.titel, 'data-id': r.id }, linie(r), name, ...teile(r), h('div', { class: 'rxtat' }, r.zustand === 'gebrochen' ? knopf(T('rx.reparieren'), () => tu('reparieren', r)) : knopf(T(r.kann ? 'rx.probieren' : 'rx.weiter'), () => { if (r.kann) zieh(k, r); tu(r.kann ? 'ausprobieren' : 'ueben', r); }), knopf(T('rx.vergessen'), () => { tu('vergessen', r); A.melde(T('rx.weg', { was: r.titel }), { text: T('rueckgaengig'), f: () => tu('zurueck', r) }); }, { art: 'matt' })), h('i', { class: 'punkt' })); return k;
}
A.ANSICHT.reflexe = {
  titel: 'seite.reflexe', zurueck: 'einstellungen',
  bau(w) { this.stand = ''; this.liste = h('div', { class: 'rxliste' }); this.leer = h('p', { class: 'matt', hidden: true }); w.append(h('div', { class: 'voll rxseite' }, h('h1', { tabindex: '-1' }, T('seite.reflexe')), h('p', { class: 'matt' }, T('rx.s')), this.leer, this.liste)); this.neu('reflexe'); },
  neu(was) {
    if (was !== 'reflexe' && was !== 'alles') return; const l = S.reflexe.liste, stand = JSON.stringify(l) + A.sprache(); if (stand === this.stand || this.liste.contains(document.activeElement) && document.activeElement.matches('input')) return; this.stand = stand;
    this.leer.hidden = l.length > 0; this.leer.textContent = T(S.reflexe.an ? 'rx.leer' : 'rx.aus'); A.mitFokus(this.liste, () => this.liste.replaceChildren(...l.map(karte)));
  },
};
})();
