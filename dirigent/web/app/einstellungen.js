// Die Einstellungen, geordnet nach dem, was man will. Jede Zeile steht für eine Einstellung und ändert sofort. Es gibt nur solche, die im Alltag etwas ändern:
// Alles Technische bleibt in einstellungen.toml. Was der Kern zusätzlich kennt, kommt über "extra" als einfache Zeile dazu.
(() => {
const A = window.APP, { h, T, S, symbol, sende, knopf, rund, setze, wert, klemme } = A;
const RUBRIKEN = [
  { id: 'name', zeichen: 'name', reihen: [['name', 'rufname'], ['nutzer', 'text'], ['anrede', 'segment', { werte: ['sie', 'du'] }], ['sprache', 'segment', { werte: ['de', 'en'] }]] },
  { id: 'stimme', zeichen: 'ton', reihen: [['mund.redet', 'wahl', { werte: ['normal', 'wenig', 'nichts'] }], ['mund.stimme', 'stimme', { nur: w => w['mund.redet'] !== 'nichts' }], ['mund.tempo', 'schieber', { von: .65, bis: 1.6, schritt: .05, links: 'langsam', rechts: 'schnell', nur: w => w['mund.redet'] !== 'nichts', danach: () => sende({ art: 'tu', was: 'anhoeren', stimme: wert('mund.stimme') }) }], ['mund.lautstaerke', 'zahl', { stufen: [20, 40, 60, 80, 100], text: n => n + ' %', nur: w => w['mund.redet'] !== 'nichts' }]] },
  { id: 'zuhoeren', zeichen: 'mik', reihen: [['ohr.hoert', 'wahl', { werte: ['name', 'frei', 'taste', 'immer'] }], ['ohr.frei_handeln', 'schalter', { nur: w => w['ohr.hoert'] === 'frei' }], ['ohr.mikrofon', 'mikrofon'], ['tasten.sprechen', 'taste'], ['ohr.woerter', 'woerter'], ['ohr.zweisprachig', 'schalter']] },
  { id: 'aussehen', zeichen: 'aussehen', reihen: [['buehne.aussehen', 'aussehen'], ['buehne.schrift', 'segment', { werte: [1, 1.15, 1.3] }], ['buehne.figur', 'segment', { werte: [.8, 1, 1.25, 1.5] }], ['buehne.skin', 'segment', { werte: ['morph', 'aurora'] }], ['aurora.bewegung', 'segment', { werte: ['bogen', 'tropfen', 'strom'], unter: true, nur: w => w['buehne.skin'] === 'aurora' }], ['aurora.look', 'segment', { werte: ['auto', 'perle', 'aurora'], unter: true, nur: w => w['buehne.skin'] === 'aurora' }], ['aurora.plopp', 'schalter', { unter: true, nur: w => w['buehne.skin'] === 'aurora' }], ['buehne.klein', 'schalter'], ['buehne.stammplatz', 'schalter', { nur: w => w['buehne.skin'] !== 'aurora' }], ['buehne.zeiger', 'schalter'], ['buehne.rahmen', 'schalter'], ['hand.klickpause_s', 'zahl', { stufen: [0, .25, .5, 1, 1.5, 2, 3], text: n => n ? T('sek', { n }) : T('sofort') }], ['buehne.videomodus', 'schalter'], ['buehne.video_stumm', 'schalter', { unter: true }], ['buehne.video_untertitel', 'schalter', { unter: true, nur: w => w['buehne.videomodus'] }]] },
  { id: 'darf', zeichen: 'darf', reihen: [['freigabe.karten', 'wahl', { werte: ['immer', 'wichtig'] }], ['wannfragt', 'wannfragt'], ['freigabe.countdown_s', 'zahl', { stufen: [1, 2, 3, 5, 10], text: n => T('sek', { n }) }], ['freigabe.countdown_nur_mit_taste', 'schalter'], ['freigabe.ja_ohne_taste', 'schalter'], ['freigabe.einstellungen_nur_mit_taste', 'schalter'], ['pfoertner.zahlwoerter', 'schalter']] },
  { id: 'addons', zeichen: 'addons', reihen: [['addons', 'addons']] },
  { id: 'denken', zeichen: 'denken', reihen: [['gehirn.weg', 'wahl', { werte: ['abo', 'api', 'lokal'], neben: v => !(S.wahl['gehirn.weg'] || []).find(x => x.wert === v)?.fehlt ? null : knopf(T('einrichten'), () => sende({ art: 'tu', was: 'verbinden', weg: v })) }], ['gehirn.modell', 'modell', { nur: w => w['gehirn.weg'] !== 'lokal' }], ['gehirn.gruendlichkeit', 'stufen', { werte: ['low', 'medium', 'high', 'xhigh', 'max'], nur: w => w['gehirn.weg'] !== 'lokal' }], ['gehirn.vorausdenken', 'schalter', { nur: w => w['gehirn.weg'] === 'abo' }], ['gehirn.konto', 'segment', { werte: ['privat', 'second'], nur: () => (S.wahl['gehirn.konto'] || []).length > 1 }], ['kosten', 'kosten', { nur: w => (w['gehirn.weg'] || 'api') === 'api' }]] },
  { id: 'schirme', zeichen: 'schirm', reihen: [['augen.bildschirm', 'schirm'], ['app.autostart', 'schalter']] },
  { id: 'versuche', zeichen: 'kolben', reihen: [['mund.nicht_hineinreden', 'schalter'], ['dauer.immer', 'schalter'], ['schwarm.max_helfer', 'zahl', { stufen: [1, 2, 3, 4, 5, 6, 7, 8], text: String }], ['verbinden.an', 'schalter'], ['versuche.zuschauen', 'schalter'], ['versuche.zeigen', 'schalter'], ['versuche.ohne_blinzeln', 'schalter'], ['versuche.austausch', 'schalter'], ['versuche.frueh', 'schalter'], ['versuche.datei_schreiben', 'schalter'], ['lernen.nachlesen', 'schalter'], ['lernen.papier', 'schalter'], ['lernen.umstellen', 'schalter'], ['wuensche', 'wuensche', { nur: w => w['lernen.umstellen'] === true }], ['buehne.tafel_ordnet', 'schalter'], ['addons.an', 'schalter'], ['versuche.reflexe', 'schalter'], ['versuche.erklaeren', 'schalter', { nur: w => w['versuche.austausch'] !== false }], ['versuche.von_selbst', 'schalter'], ['versuche.vorschlagen', 'schalter']] },
];
const text = (id, k = '') => A.hatText('e.' + id + k) ? T('e.' + id + k, A.worte()) : '';
// Eine Auswahl wird nur neu gebaut, wenn sich ändert, was zur Wahl steht. Sonst ginge ein Klick verloren, wenn genau dann eine Nachricht kommt
function auswahl(gruppe, stand, baue, jetzt) { const k = JSON.stringify(stand) + A.sprache(); if (gruppe.stand !== k) { gruppe.stand = k; A.mitFokus(gruppe, () => gruppe.replaceChildren(...baue())); } for (const p of gruppe.querySelectorAll('input[type=radio]')) p.checked = p.value === String(jetzt); }
let nr = 0; const kennung = () => 'e' + ++nr;
const kopf = (id, l, s = text(id, '.s')) => h('div', { class: 'was' }, h('b', { id: l }, text(id)), s && h('small', { id: l + 's' }, s));

// -- Die Bausteine: jeder gibt { e: Element, neu(): auf den Stand bringen } zurück ---------------------------------------------
const BAU = {
  schalter(id) { const l = kennung(), c = h('input', { type: 'checkbox', role: 'switch', class: 'schalter', 'aria-labelledby': l, 'aria-describedby': l + 's', onchange: () => setze(id, c.checked) }); return { e: h('label', { class: 'reihe' }, kopf(id, l), c), neu: () => { c.checked = !!wert(id); } }; },
  segment(id, o) { const l = kennung(), k = o.werte.map(v => h('label', {}, h('input', { type: 'radio', name: l, value: String(v), onchange: () => setze(id, v) }), h('span', {}, text(id, '.' + v)))); return { e: h('div', { class: 'reihe' }, kopf(id, l), h('div', { class: 'segment', role: 'radiogroup', 'aria-labelledby': l }, k)), neu: () => k.forEach((x, i) => { x.firstChild.checked = wert(id) === o.werte[i]; const n = (S.wahl[id] || []).find(w => w.wert === o.werte[i])?.name; if (n) x.lastChild.textContent = n; }) }; },  // wie das zweite Konto heisst, sagt der Kern
  wahl(id, o) {
    const l = kennung(), gruppe = h('div', { role: 'radiogroup', 'aria-labelledby': l });
    return { e: h('div', { class: 'block' }, h('h2', { id: l }, text(id)), h('div', { class: 'karte' }, gruppe)), neu: () => {
      auswahl(gruppe, o.werte.map(v => !!o.neben?.(v)), () => o.werte.map(v => h('div', { class: 'reihe' }, h('label', { class: 'fuell' }, h('input', { type: 'radio', class: 'punkt', name: l, value: v, onchange: () => setze(id, v) }), h('span', { class: 'was' }, h('b', {}, text(id, '.' + v)), h('small', {}, text(id, '.' + v + '.s')))), o.neben?.(v))), wert(id));
    } };
  },
  text(id) { const l = kennung(), f = h('input', { type: 'text', class: 'feld', 'aria-labelledby': l, maxlength: '40', autocomplete: 'off', spellcheck: 'false', placeholder: text(id, '.leer'), onchange: () => setze(id, f.value.trim()), onkeydown: e => { if (e.key === 'Enter') f.blur(); } }); return { e: h('div', { class: 'reihe' }, kopf(id, l), f), neu: () => { if (document.activeElement !== f) f.value = wert(id) || ''; } }; },
  // Der Name lässt sich gleich ausprobieren: rufen, und er sagt, ob er es gehört hat
  rufname(id) {
    const r = BAU.text(id), k = knopf(text(id, '.probe'), () => { const an = !S.ruf?.wartet; S.ruf = { wartet: an }; sende({ art: 'tu', was: 'rufprobe', an }); A.neu('ruf'); }, { zeichen: 'mik' }), kl = r.e.querySelector('small'), alt = kl.textContent, leer = r.neu;
    r.e.append(k); r.neu = was => { leer(); const u = S.ruf || {}; if (was === 'ruf') { k.classList.toggle('wartet', !!u.wartet); k.lastChild.textContent = u.wartet ? T('abbrechen') : text(id, '.probe'); kl.textContent = u.wartet ? text(id, '.warte') : u.gehoert === true ? text(id, '.ja') : u.gehoert === false ? text(id, '.nein') : alt; kl.classList.toggle('gut', u.gehoert === true); } }; return r;
  },
  schieber(id, o) {
    const l = kennung(), f = h('input', { type: 'range', class: 'schieber', min: String(o.von), max: String(o.bis), step: String(o.schritt), 'aria-labelledby': l, oninput: () => fuell(), onchange: () => { setze(id, +(+f.value).toFixed(2)); o.danach?.(); } }), fuell = () => f.style.setProperty('--anteil', (f.value - o.von) / (o.bis - o.von));
    return { e: h('div', { class: 'reihe' }, kopf(id, l), h('div', { class: 'zug' }, h('span', { 'aria-hidden': 'true' }, T(o.links)), f, h('span', { 'aria-hidden': 'true' }, T(o.rechts)))), neu: () => { if (document.activeElement !== f || !f.matches(':active')) f.value = String(+wert(id) || 1); fuell(); } };
  },
  // Weniger und Mehr entlang fester Stufen; ein Wert dazwischen (von Hand eingetragen) bleibt stehen, bis man ihn ändert
  zahl(id, o) { const l = kennung(), st = steller(id, o, l); return { e: h('div', { class: 'reihe' }, kopf(id, l), st.e), neu: st.neu }; },
  taste(id) {
    const l = kennung(), k = h('button', { type: 'button', class: 'k', onclick: () => { const an = !S.taste.wartet; S.taste = { ...S.taste, wartet: an }; sende({ art: 'tu', was: 'taste_waehlen', an }); A.neu('taste'); } }), t = h('kbd', {}), r = kopf(id, l);
    return { e: h('div', { class: 'reihe' }, r, t, k), neu: () => { const w = !!S.taste.wartet; t.textContent = A.taste(wert(id)).replace(/^(die|the) /, '').replace(/^./, c => c.toUpperCase()); t.hidden = w; k.textContent = w ? T('abbrechen') : text(id, '.k'); r.lastChild.textContent = w ? text(id, '.warte') : text(id, '.s'); r.classList.toggle('dran', w); } };
  },
  mikrofon(id) {
    const l = kennung(), f = h('select', { class: 'feld', 'aria-labelledby': l, onchange: () => setze(id, f.value) }), balken = h('div', { class: 'pegel', 'aria-hidden': 'true' }, Array.from({ length: 24 }, (_, i) => h('i', { stil: { '--i': i } })));
    return { horcht: true, e: h('div', { class: 'reihe hoch' }, kopf(id, l), h('div', { class: 'stapel' }, h('div', { class: 'auswahl' }, f, symbol('rechts')), balken)), neu: () => {
      const l2 = [{ wert: '', name: text(id, '.windows') }, ...(S.wahl[id] || [])], weg = String(wert(id) || ''); if (!l2.some(x => String(x.wert) === weg)) l2.push({ wert: weg, name: text(id, '.weg').replace('{was}', weg) }); const k = JSON.stringify(l2); if (f.stand !== k) { f.stand = k; f.replaceChildren(...l2.map(x => h('option', { value: x.wert }, x.name))); } f.value = wert(id) || '';
    } };
  },
  woerter(id) {
    const l = kennung(), liste = h('div', { class: 'worte' }), lies = () => String(wert(id) || '').split(',').map(x => x.trim()).filter(Boolean), schreib = a => setze(id, a.join(', '));
    const f = h('input', { type: 'text', class: 'feld', placeholder: text(id, '.neu'), 'aria-label': text(id, '.neu'), maxlength: '40', autocomplete: 'off', spellcheck: 'false' }), form = h('form', { onsubmit: e => { e.preventDefault(); const a = lies(), n = f.value.replace(/,/g, ' ').trim(); f.value = ''; if (n && !a.some(x => x.toLowerCase() === n.toLowerCase())) schreib([...a, n]); f.focus(); } }, f);
    return { e: h('div', { class: 'reihe saeule' }, kopf(id, l), liste), neu: () => { const tippt = document.activeElement === f, k = lies().join(); if (liste.stand === k) return; liste.stand = k; liste.replaceChildren(...lies().map(x => h('span', { class: 'wortchen' }, x, h('button', { type: 'button', 'aria-label': T('entfernen', { was: x }), onclick: () => { schreib(lies().filter(y => y !== x)); f.focus(); } }, symbol('zu')))), form); if (tippt) f.focus(); } };
  },
  stimme(id) {
    const l = kennung(), gruppe = h('div', { role: 'radiogroup', 'aria-labelledby': l });
    return { e: h('div', { class: 'block' }, h('h2', { id: l }, text(id)), h('div', { class: 'karte' }, gruppe)), neu: () => {
      const l2 = S.wahl[id] || [], hoeren = v => S.stimme_spielt === v.wert;
      auswahl(gruppe, l2, () => l2.map(v => { const art = String(v.wert).split(':')[0];
        return h('div', { class: 'reihe' }, h('label', { class: 'fuell' }, h('input', { type: 'radio', class: 'punkt', name: l, value: v.wert, disabled: !!v.mb, onchange: () => setze(id, v.wert) }), h('span', { class: 'was' }, h('b', {}, v.name), h('small', {}, v.satz || (A.hatText('stimme.' + art) ? T('stimme.' + art) : '')))),
          h('div', { class: 'welle', 'aria-hidden': 'true', hidden: true }, [6, 12, 20, 14, 18, 9, 15, 7].map((x, i) => h('i', { stil: { '--h': x + 'px', '--i': i } }))),
          h('button', { type: 'button', class: 'k klein', onclick: () => sende(v.mb ? { art: 'tu', was: 'stimme_laden', stimme: v.wert } : { art: 'tu', was: 'anhoeren', stimme: hoeren(v) ? '' : v.wert }) })); }), wert(id));
      l2.forEach((v, i) => { const z = gruppe.children[i], k = z.querySelector('button.k'), wort = v.mb ? T('laden', { mb: v.mb }) : hoeren(v) ? T('genug') : T('anhoeren'); z.querySelector('.welle').hidden = !hoeren(v); if (k.textContent !== wort) { k.replaceChildren(symbol(hoeren(v) ? 'stopp' : v.mb ? 'plus' : 'spiel'), h('span', {}, wort)); k.setAttribute('aria-label', `${wort}: ${v.name}`); } });
    } };
  },
  aussehen(id) { const w = bilder(v => setze(id, v)); return { e: w.e, neu: () => w.neu(wert(id) || 'dunkel') }; },
  // Kein Schalter, sondern die Antwort auf die Frage "Was tut er, ohne zu fragen?". Die Sekunden folgen der Bedenkzeit darunter
  wannfragt() {
    const kurz = h('b', {}), kopf2 = h('h2', {}), sofort = h('span', {}), ja = h('span', {}), z = (art, zeichen, b, s) => h('li', { class: art }, symbol(zeichen), h('div', {}, b, h('small', {}, s)));
    return { frei: true, e: h('div', { class: 'block' }, kopf2, h('ul', { class: 'wann' }, z('sofort', 'pfeil', h('b', {}, T('w.sofort')), sofort), z('kurz', 'nochmal', kurz, T('w.kurz.s')), z('ja', 'halt', h('b', {}, T('w.ja')), ja), z('nie', 'schloss', h('b', {}, T('w.nie')), T('w.nie.s')))), neu: () => { const nur = wert('freigabe.karten') === 'wichtig' ? '.wichtig' : ''; kopf2.textContent = T('w.kopf' + nur); sofort.textContent = T('w.sofort.s' + nur); ja.textContent = T('w.ja.s' + nur); const c = +wert('freigabe.countdown_s') || 0, s = c && c + (String(wert('gehirn.modell')).includes('haiku') ? 2 : 0); kurz.textContent = wert('gehirn.weg') === 'lokal' ? T('w.kurz.lokal') : s < 2 ? T('w.kurz.' + s) : T('w.kurz', { s }); } };
  },
  modell(id) {
    const l = kennung(), gruppe = h('div', { role: 'radiogroup', 'aria-labelledby': l }), satz = v => { const f = ['haiku', 'sonnet', 'opus-5-6', 'opus', 'fable'].find(f => String(v.wert).includes(f)); return v.satz || (f ? T('m.' + f) : ''); };
    return { e: h('div', { class: 'block' }, h('h2', { id: l }, text(id)), h('div', { class: 'karte' }, gruppe)), neu: () => auswahl(gruppe, S.wahl[id] || [], () => (S.wahl[id] || []).map(v => h('label', { class: 'reihe' }, h('input', { type: 'radio', class: 'punkt', name: l, value: v.wert, onchange: () => setze(id, v.wert) }), h('span', { class: 'was' }, h('b', {}, v.name, v.empfohlen && h('em', {}, T('empfohlen'))), h('small', {}, satz(v))))), wert(id)) };
  },
  stufen(id, o) {
    const l = kennung(), n = o.werte.length - 1, wort = h('output', {}), f = h('input', { type: 'range', class: 'schieber', min: '0', max: String(n), step: '1', 'aria-labelledby': l, oninput: () => zeig(+f.value), onchange: () => setze(id, o.werte[+f.value]) }), zeig = i => { f.style.setProperty('--anteil', i / n); wort.textContent = T('g.' + o.werte[i]); f.setAttribute('aria-valuetext', wort.textContent); };
    return { e: h('div', { class: 'reihe' }, kopf(id, l), h('div', { class: 'zug stufen' }, wort, f)), neu: () => { if (f.matches(':active')) return; const i = Math.max(0, o.werte.indexOf(wert(id))); f.value = String(i); zeig(i); } };
  },
  kosten(id) {
    const geld = (v, k) => `${v % 1 && v < 10 ? v.toFixed(2) : v} $`, reihen = [['kosten.je_tag', [1, 2, 5, 10, 20, 50], 'heute'], ['kosten.je_monat', [10, 20, 40, 80, 150, 300], 'monat'], ['kosten.je_auftrag', [.25, .5, 1, 2, 5], null]].map(([i, stufen, aus]) => { const l = kennung(), st = steller(i, { stufen, text: geld }, l), kl = h('small', { id: l + 's' }), bal = aus && h('div', { class: 'balken', 'aria-hidden': 'true' }, h('i', {}));
      return { e: h('div', { class: 'reihe' }, h('div', { class: 'was' }, h('b', { id: l }, text(i)), aus && kl, bal), st.e), neu: () => { st.neu(); if (!aus) return; const v = +S.kosten[aus] || 0; kl.textContent = T('kosten.von', { a: v.toFixed(2) + ' $' }); bal.firstChild.style.width = klemme(v / (+wert(i) || 1), 0, 1) * 100 + '%'; bal.classList.toggle('voll', v >= (+wert(i) || 1) * .9); } }; });
    return { e: h('div', { class: 'block' }, h('h2', {}, text(id)), h('p', { class: 'matt' }, text(id, '.s')), h('div', { class: 'karte' }, reihen.map(r => r.e))), neu: () => reihen.forEach(r => r.neu()) };
  },
  // Was er noch nicht kann und sich gemerkt hat, weil man es wollte: lesen und wegnehmen, mehr nicht
  wuensche(id) {
    const karte = h('div', { class: 'karte' }); let stand = null;
    return { e: h('div', { class: 'block' }, h('h2', {}, text(id)), h('p', { class: 'matt' }, text(id, '.s')), karte), neu: () => {
      const k = JSON.stringify(S.wuensche) + A.sprache(); if (k === stand) return; stand = k;
      A.mitFokus(karte, () => karte.replaceChildren(...S.wuensche.length ? S.wuensche.map(w => h('div', { class: 'reihe' }, h('div', { class: 'was' }, h('b', {}, w.text), w.mal > 1 && h('small', {}, T('wunsch.mal', { n: w.mal }))), rund('weg', T('wunsch.weg'), () => sende({ art: 'tu', was: 'wunsch_weg', text: w.text }))))
        : [h('div', { class: 'reihe' }, h('div', { class: 'was' }, h('small', {}, text(id, '.leer'))))]));
    } };
  },
  // Die Bildschirme so, wie sie stehen. "maus" heisst: Er folgt der Maus
  schirm(id) {
    const l = kennung(), plan = h('div', { class: 'schirme', role: 'radiogroup', 'aria-labelledby': l });
    return { e: h('div', { class: 'block' }, h('h2', { id: l }, text(id)), plan), neu: () => {
      const sch = S.schirme, jetzt = String(wert(id) || 'maus'), li = Math.min(...sch.map(s => s.x), 0), ob = Math.min(...sch.map(s => s.y), 0), br = Math.max(...sch.map(s => s.x + s.b), 1) - li, ho = Math.max(...sch.map(s => s.y + s.h), 1) - ob, m = Math.min(420 / br, 150 / ho);
      const radio = v => h('input', { type: 'radio', class: 'punkt', name: l, value: v, onchange: () => setze(id, v) }), heisst = s => s.name || (A.hatText('schirm.' + s.wert) ? T('schirm.' + s.wert) : T('schirm.n', { n: s.wert }));
      auswahl(plan, sch, () => [h('div', { class: 'karte' }, h('label', { class: 'reihe' }, radio('maus'), h('span', { class: 'was' }, h('b', {}, text(id, '.maus')), h('small', {}, text(id, '.maus.s'))))), sch.length > 1 ? h('div', { class: 'plan', stil: { width: br * m + 'px', 'aspect-ratio': `${br}/${ho}` } }, sch.map(s => h('label', { class: 'monitor', stil: { left: (s.x - li) / br * 100 + '%', top: (s.y - ob) / ho * 100 + '%', width: `calc(${s.b / br * 100}% - 6px)`, height: `calc(${s.h / ho * 100}% - 6px)` } }, radio(s.wert), h('span', {}, heisst(s))))) : ''], jetzt); plan.classList.toggle('alle', jetzt === 'maus');
    } };
  },
  // Was der Kern kennt und die App nicht: Name und Satz kommen mit
  extra(id, o) {
    const l = kennung(), k = () => h('div', { class: 'was' }, h('b', { id: l }, o.name), o.satz && h('small', { id: l + 's' }, o.satz));
    if (Array.isArray(o.werte)) { const f = h('select', { class: 'feld', 'aria-labelledby': l, onchange: () => setze(id, o.werte[f.selectedIndex].wert) }, o.werte.map(v => h('option', { value: String(v.wert) }, v.name))); return { e: h('div', { class: 'reihe' }, k(), h('div', { class: 'auswahl' }, f, symbol('rechts'))), neu: () => { f.value = String(wert(id)); } }; }
    const c = h('input', { type: 'checkbox', role: 'switch', class: 'schalter', 'aria-labelledby': l, onchange: () => setze(id, c.checked) }); return { e: h('label', { class: 'reihe' }, k(), c), neu: () => { c.checked = !!wert(id); } };
  },
};
function steller(id, o, l) {
  const zahl = h('output', { 'aria-labelledby': l }), geh = r => { const j = +wert(id) || 0, z = r > 0 ? o.stufen.find(x => x > j + 1e-9) : o.stufen.findLast(x => x < j - 1e-9); if (z !== undefined) setze(id, z); }, w = h('button', { type: 'button', 'aria-label': T('weniger'), 'aria-describedby': l, onclick: () => geh(-1) }, symbol('minus')), m = h('button', { type: 'button', 'aria-label': T('mehr'), 'aria-describedby': l, onclick: () => geh(1) }, symbol('plus'));
  return { e: h('div', { class: 'steller' }, w, zahl, m), neu: () => { if (wert(id) === undefined) { zahl.textContent = ''; w.disabled = m.disabled = true; return; } const v = +wert(id) || 0; zahl.textContent = o.text(v); w.disabled = v <= o.stufen[0]; m.disabled = v >= o.stufen.at(-1); } };
}
// Drei kleine Tafeln zum Anklicken, auch für den ersten Start
function bilder(waehlt) {
  const l = kennung(), k = ['dunkel', 'hell', 'klassisch'].map(v => { const t = document.createElement('template'); t.innerHTML = '<svg viewBox="0 0 120 44" aria-hidden="true"><path class="achse" d="M4 42h112"/><path d="M4 40C40 38 70 26 96 4"/></svg>'; return h('label', { class: 'bild ' + v }, h('span', { class: 'grund' }, h('span', { class: 'kleintafel' }, T('tafel'), t.content.firstChild)), h('span', { class: 'fuss' }, h('input', { type: 'radio', class: 'punkt', name: l, value: v, onchange: () => waehlt(v) }), T('e.buehne.aussehen.' + v))); });
  return { e: h('div', { class: 'bilder', role: 'radiogroup', 'aria-label': T('e.buehne.aussehen') }, k), neu: j => k.forEach(x => { const i = x.querySelector('input'); i.checked = i.value === j; }) };
}

// -- Eine Rubrik zeichnen: einfache Zeilen stehen zusammen auf einer Karte, grosse Bausteine für sich ----------------------------
// Was der Kern noch nicht gesagt hat, steht blass und ohne Wert da: Ein falsches "aus" wäre hier schlimmer als gar nichts
let reihen = [], horcht = false;
function zeile(id, art, o = {}) { const r = BAU[art](id, o); r.id = id; r.nur = o.nur; if (o.unter) r.e.classList.add('unter'); return r; }
function stelle(ziel, liste) { let karte = null; for (const r of liste) { if (r.e.classList.contains('reihe')) { if (!karte) ziel.append(karte = h('div', { class: 'karte' })); karte.append(r.e); } else { karte = null; ziel.append(r.e); } } }
function rubrik(id) {
  const r = RUBRIKEN.find(x => x.id === id) || RUBRIKEN[0], extra = S.extra.filter(x => (x.rubrik || 'versuche') === r.id); reihen = [...r.reihen.map(([i, a, o]) => zeile(i, a, o)), ...extra.map(x => zeile(x.id, 'extra', x))];
  if (r.id === 'addons') { const s = h('section', { class: 'rubrik breit', 'aria-label': T('r.addons') }); stelle(s, reihen); return s; }  // bringt Titel und Satz selbst mit
  const s = h('section', { class: 'rubrik', 'aria-labelledby': 'rt' }, h('h1', { id: 'rt', tabindex: '-1' }, T('r.' + r.id)), h('p', { class: 'matt' }, T('r.' + r.id + '.s'))); stelle(s, reihen);
  s.append(h('p', { class: 'sag' }, symbol('mik'), h('span', {}, T('sagen'), ': ', h('q', {}, T('r.' + r.id + '.sag'))))); return s;
}
function stand(was, ids) {
  for (const r of reihen) { try { r.neu(was); } catch (e) { console.warn(r.id, String(e)); } const zu = S.gesperrt[r.id], weg = r.nur ? !r.nur(S.werte) : false; r.e.hidden = weg; const leer = !['kosten', 'wannfragt', 'wuensche', 'addons'].includes(r.id) && !(r.id in S.werte); r.e.classList.toggle('unbekannt', leer); r.e.classList.toggle('gesperrt', !!zu); warum(r, zu); if (zu || leer || r.zu) for (const f of r.e.querySelectorAll('input,button,select')) f.disabled = !!zu || leer; r.zu = !!zu || leer; }
  horche();
}
function horche() { const an = !document.hidden && reihen.some(r => r.horcht && !r.e.hidden); if (an !== horcht) { horcht = an; sende({ art: 'tu', was: 'pegel', an }); } }  // das Mikrofon nur messen, solange man den Balken sieht: Auch das geschlossene Fenster zeigt ihn nicht
document.addEventListener('visibilitychange', horche);
function warum(r, zu) { const ort = r.e.querySelector('.was') || r.e, alt = r.e.querySelector('.warum'); if (alt?.textContent === (zu || '')) return; alt?.remove(); if (zu) ort.append(h('small', { class: 'warum' }, zu)); }  // warum etwas gesperrt ist, steht da und nicht nur unter der Maus
const falte = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
function treffer(q) {  // alle Einstellungen, in deren Name oder Satz jedes Wort vorkommt
  const w = falte(q).split(/\s+/).filter(Boolean), passt = t => w.every(x => falte(t).includes(x)), aus = [];
  for (const r of RUBRIKEN) for (const [id, art, o] of r.reihen) if (art !== 'wannfragt' && (!o?.nur || o.nur(S.werte)) && passt([text(id), text(id, '.s'), T('r.' + r.id), ...(o?.werte || []).map(v => text(id, '.' + v)), art === 'addons' ? A.addonsSuche() : ''].join(' '))) aus.push([r, id]);
  return aus;
}
A.ANSICHT.einstellungen = {
  titel: 'seite.einstellungen', zurueck: 'start',
  bau(w, wohin) {
    this.offen = RUBRIKEN.some(r => r.id === wohin) ? wohin : null; const breit = A.breit(); if (!this.offen && breit) this.offen = 'name';
    this.feld = h('input', { type: 'search', 'aria-label': T('suchen'), placeholder: T('suchen'), autocomplete: 'off', spellcheck: 'false', oninput: () => this.such() });
    this.nav = h('nav', { 'aria-label': T('seite.einstellungen') }, h('div', { class: 'suche' }, symbol('lupe'), this.feld), RUBRIKEN.map(r => h('button', { type: 'button', 'data-r': r.id, onclick: () => this.geh(r.id) }, symbol(r.zeichen), h('span', {}, T('r.' + r.id)))), this.rx = h('button', { type: 'button', class: 'leise', onclick: () => A.zeige('reflexe') }, symbol('stern'), h('span', {}, T('seite.reflexe'))), h('button', { type: 'button', class: 'leise', onclick: () => A.zeige('protokoll') }, symbol('zeilen'), h('span', {}, T('seite.protokoll')))); this.rx.hidden = !S.reflexe.an;
    this.inhalt = h('div', { class: 'inhalt' }); this.rahmen = h('div', { class: 'zwei' }, this.nav, this.inhalt); w.append(this.rahmen); if (this.offen) this.geh(this.offen, true); else this.rahmen.classList.add('nurliste');
  },
  geh(id, still) { A.brichAb(); this.offen = id; this.feld.value = ''; this.rahmen.classList.remove('sucht'); for (const b of this.nav.querySelectorAll('[data-r]')) b.toggleAttribute('aria-current', b.dataset.r === id); this.rahmen.classList.remove('nurliste'); this.inhalt.replaceChildren(rubrik(id)); this.inhalt.scrollTop = 0; stand('alles'); if (!still) { A.merke('einstellungen', id); if (!A.breit()) this.inhalt.querySelector('h1').focus(); } A.kopf(); },
  such() {
    const q = this.feld.value.trim(); if (!q) return this.geh(this.offen || 'name'); const t = treffer(q); A.brichAb(); this.rahmen.classList.add('sucht'); reihen = []; stand('alles'); this.rahmen.classList.remove('nurliste'); for (const b of this.nav.querySelectorAll('[data-r]')) b.removeAttribute('aria-current');
    this.inhalt.replaceChildren(h('section', { class: 'rubrik' }, h('h1', {}, q), t.length ? h('div', { class: 'karte' }, t.map(([r, id]) => h('button', { type: 'button', class: 'reihe', onclick: () => { this.geh(r.id); const z = reihen.find(x => x.id === id)?.e; z?.scrollIntoView({ block: 'center' }); z?.classList.add('gefunden'); z?.querySelector('input,button,select')?.focus({ preventScroll: true }); } }, h('span', { class: 'was' }, h('b', {}, text(id)), h('small', {}, T('r.' + r.id))), symbol('rechts')))) : h('p', { class: 'matt' }, T('nichts'))));
  },
  hoch() { if (this.offen === 'addons' && !this.rahmen.classList.contains('sucht') && !this.rahmen.classList.contains('nurliste') && window.ADDONS.zurueck()) return true; if (this.rahmen.classList.contains('sucht')) { this.feld.value = ''; if (A.breit()) this.geh(this.offen || 'name'); else { this.rahmen.classList.remove('sucht'); this.rahmen.classList.add('nurliste'); this.inhalt.replaceChildren(); } this.feld.focus(); return true; } if (!A.breit() && !this.rahmen.classList.contains('nurliste')) { this.rahmen.classList.add('nurliste'); A.brichAb(); reihen = []; stand('alles'); this.nav.querySelector(`[data-r="${this.offen}"]`)?.focus(); return true; } return false; },  // im schmalen Fenster zuerst zurück zur Liste
  neu(was, ids) { if (was === 'reflexe') { this.rx.hidden = !S.reflexe.an; return; } if (['wahl', 'extra'].includes(was) && !this.feld.value && !this.rahmen.classList.contains('nurliste')) { const y = this.inhalt.scrollTop; if (was === 'extra') { this.inhalt.replaceChildren(rubrik(this.offen)); this.inhalt.scrollTop = y; } } stand(was, ids); },
  zu() { A.brichAb(); reihen = []; stand('alles'); },
};
Object.assign(A, { BAUSTEINE: BAU, bilder, RUBRIKEN });
})();
