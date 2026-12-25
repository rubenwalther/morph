// Tafel: Formeln, Matrizen, Tabellen, Netze, Skizzen und Graphen, von derselben Hand gezeichnet wie Kreise und Pfeile.
// Was wohin gehört, rechnet dirigent/tafel.py (in Schriftgrössen, geprüft); hier kommt die Tinte. Jede Form bekommt ein Feld x,y bis
// x2,y2 und passt sich darin ein. `still`: der Auftrag ist überholt, sofort fertig machen. Text geht nur als Text hinein, nie als HTML.
// Diese Datei wird vor buehne.js in dasselbe Modul gesetzt und benutzt von dort seite, klemme, fliege, warte, glatt, sanft und ruhig.
const klassisch = () => document.documentElement.dataset.tafel === 'klassisch';  // die Tafel wie bis v8: Handschrift, Kästen von Hand, Strich unter dem Titel
const el = (art, werte, eltern) => { const e = document.createElementNS('http://www.w3.org/2000/svg', art); for (const k in werte) e.setAttribute(k, werte[k]); if (eltern) eltern.append(e); return e; };
function feld(f) { const [x, y] = seite(f.x ?? 0, f.y ?? 0), [x2, y2] = seite(f.x2 ?? 0, f.y2 ?? 0); return { l: Math.min(x, x2), o: Math.min(y, y2), r: Math.max(x, x2), u: Math.max(y, y2) }; }
async function ablauf(dauer, still, bild) {
  const start = performance.now(); let jetzt = start;  // die Zeit des Bildes, nicht die, zu der das Programm dazukam: Sonst liefe es jedes Bild anders schnell
  for (let t = 0; t < 1;) {
    t = dauer > 0 && !ruhig && !zieht && !still() ? klemme((jetzt - start) / dauer, 0, 1) : 1;
    bild(t); if (t < 1) jetzt = await new Promise(requestAnimationFrame);
  }
}
const spitze = document.createElement('div'); spitze.id = 'spitze'; spitze.setAttribute('aria-hidden', 'true'); document.body.append(spitze);
function stift(x, y) {  // wo die Tinte gerade fliesst; ohne Angabe: Stift weg
  if (x === undefined) loslassen();
  spitze.classList.toggle('an', x !== undefined && !ruhig); klein(); if (x !== undefined) spitze.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
}
const fuehre = (x, y, still) => { if (!still()) { stift(x, y); fuehrt(x, y, x + 40, y + 40); } };  // Stift und Figur gehen mit
async function ziehe(g, d, still, dauer, klasse = '') {
  if (g.parentNode === tafel && !g.brett) g.classList.add('frei');  // direkt auf einem Fenster statt auf der Tafel: helle Farbe mit dunklem Rand
  if (still()) return ['k', 's'].map(c => el('path', { d, class: `${c} ${klasse}` }, g));  // gleich fertig: Seine Länge zu messen kostet beim Ziehen an der Ecke am meisten
  const striche = ['k', 's'].map(c => el('path', { d, class: `${c} ${klasse}` }, g)), lang = striche[0].getTotalLength(), fein = dauer !== undefined;
  for (const p of striche) { p.style.strokeDasharray = lang; p.style.strokeDashoffset = lang; }
  if (!ruhig && !still() && !fein) { const a = striche[0].getPointAtLength(0); fuehrt(a.x, a.y, a.x + 40, a.y + 40); await warte(170); }
  await ablauf(fein ? dauer : klemme(lang * .75, 260, 950), still, t => {
    const e = t < .5 ? 2 * t * t : 1 - 2 * (1 - t) ** 2;
    for (const p of striche) p.style.strokeDashoffset = lang * (1 - e);
    if (!still()) { const s = striche[0].getPointAtLength(lang * e); fuehre(s.x, s.y, still); }
  });
  for (const p of striche) p.style.strokeDasharray = p.style.strokeDashoffset = '';  // was gestrichelt ist, bleibt es
  return striche;
}

// -- Schrift ---------------------------------------------------------------------------------------------------------------
function setzeText(t, text) {  // x^2, x_1, A^{-1}: hoch und tief; ein _ mitten in einem Namen (max_runden) bleibt, was es ist
  let zurueck = 0, i = 0; const s = String(text).replace(/\u2010/g, '-'), muster = /\^(?:\{([^}]*)\}|(\S))|(?<=(?:^|[^\p{L}\d_])\p{L})_(?:\{([^}]*)\}|([\p{L}\d]))(?![\p{L}\d])/gu;
  const dazu = (w, lage) => {
    if (!w) return; const e = el('tspan', {}, t); e.textContent = w; if (lage) e.setAttribute('style', 'font-size:.64em');
    const dy = lage - zurueck; if (dy) e.setAttribute('dy', (lage ? dy / .64 : dy) + 'em'); zurueck = lage;
  };
  for (const m of s.matchAll(muster)) { dazu(s.slice(i, m.index), 0); dazu(m[1] ?? m[2] ?? m[3] ?? m[4], m[0][0] === '^' ? -.42 : .2); i = m.index + m[0].length; }
  dazu(s.slice(i), 0);
}
function schrift(g, text, klasse = '') { const t = el('text', { class: klasse, 'font-size': 40 }, g); setzeText(t, text); t.style.clipPath = 'inset(-40% 110% -40% -10%)'; return t; }
const BREITEN = new Map();
function breit(t) {  // Breite in Schriftgrössen, solange die Schrift noch 40 misst. Derselbe Text wird nur einmal gemessen
  const was = `${t.getAttribute('class')}|${t.children.length}|${klassisch()}|${t.textContent}`; let b = document.fonts.status === 'loaded' ? BREITEN.get(was) : undefined;
  if (b === undefined) { b = t.getComputedTextLength() / 40; if (document.fonts.status === 'loaded') { if (BREITEN.size > 3000) BREITEN.clear(); BREITEN.set(was, b); } } return b;
}
function stelleText(t, x, y, gr, anker = 'middle', platz = 0) {  // platz: so breit darf es höchstens werden, sonst wird die Schrift kleiner
  if (platz) gr = Math.min(gr, platz / Math.max(breit(t), .1));
  for (const [k, v] of [['x', x], ['y', y + gr * .34], ['font-size', gr], ['text-anchor', anker]]) t.setAttribute(k, v);
  return gr;
}
function hebeHoch(baum) {  // Steht in einer Formel genau eine Hochzahl, ist sie meist der Gedanke (v², c², (1+p)^n): Sie und was sie hebt, sind mint
  if (klassisch()) return baum; let n = 0; const zaehle = b => { for (const k of b) if (Array.isArray(k)) { if (k[0] === 'hoch') n++; k.slice(1).forEach(q => { if (Array.isArray(q)) zaehle(q); }); } }; zaehle(baum); if (n !== 1) return baum;
  const gehe = b => { const aus = []; for (const k of b) {
    if (!Array.isArray(k)) { aus.push(k); continue; }
    if (k[0] === 'hoch') { const vor = aus.at(-1), z = typeof vor === 'string' ? /^([\s\S]*?)(\p{L})$/u.exec(vor) : null; if (z) { aus.pop(); if (z[1]) aus.push(z[1]); aus.push(['mint', [z[2], k]]); } else aus.push(/\)$/.test(vor) ? ['mint', [k]] : k); continue; }
    aus.push(k.map((q, i) => i && Array.isArray(q) ? gehe(q) : q)); } return aus; };
  return gehe(baum);
}
async function schreibe(t, still, dauer) { return schreibeAlle([t], still, dauer); }
async function schreibeAlle(texte, still, dauer) {  // mehrere Texte einer Zeile in einem Zug, der Stift läuft einmal darüber
  if (still()) { for (const t of texte) t.style.clipPath = 'none'; return; }
  const q = texte.map(t => t.getBBox()), l = Math.min(...q.map(b => b.x)), r = Math.max(...q.map(b => b.x + b.width)), o = Math.min(...q.map(b => b.y)), h = Math.max(...q.map(b => b.y + b.height)) - o;
  await ablauf(dauer, still, p => {
    const x = l + (r - l) * p;
    texte.forEach((t, i) => { const n = q[i].width ? (x - q[i].x) / q[i].width : 1; t.style.clipPath = p >= 1 || n >= 1 ? 'none' : `inset(-40% ${(100 - 110 * Math.max(n, 0)).toFixed(1)}% -40% -10%)`; });
    if (!still()) { const y = o + h * (.55 + .16 * Math.sin(p * (r - l) / 5)); stift(x, y); fuehrt(x, y, x + 40, o + h + 30); }
  });
}
const eile = (n, je, a, b) => klemme(n * je, a, b);
function bild(g, zeichen, x, y, gr, still) {  // Emoji: springt mit einem kleinen Federn hinein
  const t = el('text', { class: 'emoji', 'font-size': gr, 'text-anchor': 'middle', x, y: y + gr * .36 }, g); t.textContent = zeichen;
  if (!ruhig && !still()) { t.style.transformBox = 'fill-box'; t.style.transformOrigin = 'center'; t.animate([{ opacity: 0, transform: 'scale(.5)' }, {}], { duration: 260, easing: 'cubic-bezier(.34,1.4,.64,1)' }); }
}

// -- Bausteine -------------------------------------------------------------------------------------------------------------
const gross = () => klemme(innerHeight / 900, 1, 2.4);  // auf einem grossen Bildschirm darf auch die Schrift grösser werden
const mitteY = (f, b) => f.links && f.gr && f.m ? b.o + f.m[1] * f.gr / devicePixelRatio / 2 : (b.o + b.u) / 2;  // was links oben beginnt, bleibt dort, auch wenn sein Feld grösser ist (eine spätere Fassung braucht mehr Platz)
function masse(f, g, hoechstens = 46) {  // Schriftgrösse und linke obere Ecke, damit f.m (Breite, Höhe in Schriftgrössen) mittig ins Feld passt
  const b = feld(f), gr = klemme(Math.min((b.r - b.l) / f.m[0], (b.u - b.o) / f.m[1]), 7, f.gr ? f.gr / devicePixelRatio : f.frei ? 400 : hoechstens * gross());
  g.stellen = {}; if (f.dehnt && f.gr) return { ...b, gr: f.gr / devicePixelRatio, x: b.l, y: b.o, b: b.r - b.l, h: b.u - b.o };  // sie nimmt sich ihr ganzes Feld, und die Schrift bleibt, wie sie ist (einteilung.DEHNT)
  return { ...b, gr, x: f.links ? b.l : (b.l + b.r) / 2 - f.m[0] * gr / 2, y: f.links ? b.o : (b.o + b.u) / 2 - f.m[1] * gr / 2, b: f.m[0] * gr, h: f.m[1] * gr };
}
async function ueberschrift(g, f, m, still) {
  if (!f.titel) return m.y;
  for (const [i, z] of (f.titelzeilen || [f.text]).entries()) { const leise = !f.haupt && f.ruhig && /^(netz|skizze|modell)$/.test(f.form), t = schrift(g, z, leise ? 'klein' : 'titel'), [zh, mal] = f.haupt ? [1.55, 1.42] : leise ? [1.2, Math.max(.92, Math.min(12 * gross() / m.gr, 1.3))] : [1.3, 1.08]; stelleText(t, m.x, m.y + (f.haupt ? .75 : .62) * m.gr + zh * i * m.gr, m.gr * mal, 'start', m.b); await schreibe(t, still, eile(z.length, 11, 90, 300)); }
  return m.y + f.titel * m.gr;
}
const merke = (g, k, l, o, r, u) => { g.stellen[k] = { l, o, r, u }; };
function rund(l, o, r, u, c = 12) {
  c = Math.min(c, (r - l) / 4, (u - o) / 4);
  return `M${l + c},${o + 1}L${r - c},${o}Q${r},${o} ${r},${o + c}L${r + 1},${u - c}Q${r},${u} ${r - c},${u}L${l + c},${u + 1}Q${l},${u} ${l},${u - c}L${l - 1},${o + c}Q${l},${o} ${l + c + 8},${o - 1}`;
}
async function rahmen(g, l, o, r, u, gr, still, dauer = 170) {  // Kasten mit zartem Grund in seiner Farbe
  const f = el('rect', { class: 'grund', x: l + 1, y: o + 1, width: Math.max(r - l - 2, 1), height: Math.max(u - o - 2, 1), rx: klassisch() ? Math.min(gr * .55, 14) : Math.min(gr * .42, 13) }, g);
  if (!ruhig && !still()) f.animate([{ opacity: 0 }, {}], { duration: 320 });
  const q = Math.min(gr * .42, 13), ecke = (x, y) => `A${q},${q} 0 0 1 ${x},${y}`;
  await ziehe(g, klassisch() ? rund(l, o, r, u, gr * .55) : `M${l + q},${o}H${r - q}${ecke(r, o + q)}V${u - q}${ecke(r - q, u)}H${l + q}${ecke(l, u - q)}V${o + q}${ecke(l + q, o)}Z`, still, dauer);
}
async function knotenflaeche(g, l, o, r, u, gr, still, bunt = false) {  // was zusammengehört, liegt auf einer ruhigen Fläche. Farbig ist sie nur, wenn die Farbe etwas sagt
  if (klassisch()) return rahmen(g, l, o, r, u, gr, still, 130);
  const q = Math.min(gr * .6, 14); el('rect', { class: 'boden', x: l, y: o, width: Math.max(r - l, 1), height: Math.max(u - o, 1), rx: q }, g);
  const f = el('rect', { class: bunt ? 'grund kraeftig' : 'flaeche', x: l, y: o, width: Math.max(r - l, 1), height: Math.max(u - o, 1), rx: q }, g); if (!ruhig && !still()) { f.animate([{ opacity: 0 }, {}], { duration: 260 }); fuehrt(l, o, r, u); await warte(60); }
}
function aufLinie(c, x, y, r, dazu = '') { return el('circle', { class: 'scheibe sitzt ' + dazu, cx: x, cy: y, r }, c); }  // ein Punkt auf der Linie, mit einem Rand in der Farbe der Tafel
async function inhalt(g, k, l, o, r, u, gr, still) {  // Symbol und Zeilen, mittig
  const n = k.zeilen.length, hoch = (k.symbol ? 1.75 : 0) + n * 1.3, mx = (l + r) / 2; let y = (o + u) / 2 - hoch * gr / 2;
  if (k.symbol) { bild(g, k.symbol, mx, y + .85 * gr, gr * (n ? 1.45 : 1.9), still); y += 1.75 * gr; }
  const texte = k.zeilen.map((z, i) => { const t = schrift(g, z); stelleText(t, mx, y + (i + .5) * 1.3 * gr, gr, 'middle', r - l - .7 * gr); return t; });
  for (const t of texte) await schreibe(t, still, eile(t.textContent.length, 8, 60, 170));
}
const spitzeVon = (x, y, w, s) => `M${x - Math.cos(w - .48) * s},${y - Math.sin(w - .48) * s}L${x},${y}L${x - Math.cos(w + .48) * s},${y - Math.sin(w + .48) * s}`;
const TINTEN = ['mint', 'gelb', 'blau', 'rot', 'weiss'];

// -- Formeln: Brüche, Wurzeln, Grenzen, Akzente, Matrizen; der Baum kommt aus dirigent/formel.py -------------------------------------
function messer(g, gr = 40) {  // misst Text in Schriftgrössen, einmal je Text
  const t = el('text', { 'font-size': gr, opacity: 0 }, g), schon = new Map();
  return { breite: s => { if (!schon.has(s)) { t.textContent = s; schon.set(s, t.getComputedTextLength() / gr); } return schon.get(s); }, fertig: () => t.remove() };
}
// Eine Klammer beliebiger Höhe als Strich; r: 1 links, -1 rechts. Gibt [Punkte, Breite].
function klammer(z, x, o, u, r) {
  const m = (o + u) / 2, links = r > 0, w = z === '{' || z === '}' ? .42 : z === '‖' ? .3 : z === '|' ? .16 : .34, a = links ? x + w : x, b = links ? x : x + w, t9 = [...Array(9).keys()].map(i => i / 8);
  const zug = '()'.includes(z) ? [t9.map(t => [a + (b - a) * 4 * t * (1 - t) * .85, o + (u - o) * t])] : '{}'.includes(z) ? [[[a, o], [(a + b) / 2, o + .12], [(a + b) / 2, m - .22], [b, m], [(a + b) / 2, m + .22], [(a + b) / 2, u - .12], [a, u]]]
    : z === '|' ? [[[x + .08, o], [x + .09, u]]] : z === '‖' ? [[[x + .06, o], [x + .07, u]], [[x + .22, o], [x + .23, u]]] : '⟨⟩'.includes(z) ? [[[a, o], [b, m], [a, u]]]
    : '⌊⌋'.includes(z) ? [[[b, o], [b, u], [a, u]]] : '⌈⌉'.includes(z) ? [[[a, o], [b, o], [b, u]]] : [[[a, o], [b, o], [b, u], [a, u]]];
  return [zug, w];
}
function formel(baum, m) {  // -> { w, auf, ab, zug: [{ t, x, y, s } oder { p: Punkte }] } um die Mittellinie, in Schreibreihenfolge
  const aus = { w: 0, auf: .6, ab: .6, zug: [] }, offen = []; let ecke = null;  // Ecke der letzten hohen Klammer: Dort sitzt ein Exponent
  const hoch = (o, u) => { aus.auf = Math.max(aus.auf, o); aus.ab = Math.max(aus.ab, u); };
  const setze = (k, x, y, s) => { for (const q of k.zug) aus.zug.push(q.p ? { p: q.p.map(([a, b]) => [x + a * s, y + b * s]), mint: q.mint } : { ...q, x: x + q.x * s, y: y + q.y * s, s: q.s * s }); hoch(k.auf * s - y, k.ab * s + y); };
  const strich = (...p) => aus.zug.push({ p });
  const text = s => {
    for (const q of s.match(/[()[\]]|[^()[\]]+/g) || []) {
      const w = m.breite(q), p = { t: q, x: aus.w, y: 0, s: 1 };
      if (q === '(' || q === '[') offen.push([aus.zug.length, p]);
      aus.zug.push(p); aus.w += w;
      if ((q === ')' || q === ']') && offen.length) {  // steht ein Bruch dazwischen, wachsen beide Klammern mit
        const [ab, auf] = offen.pop(), innen = aus.zug.slice(ab), o = Math.min(...innen.map(e => e.p ? Math.min(...e.p.map(v => v[1])) : e.y - .55 * e.s)), u = Math.max(...innen.map(e => e.p ? Math.max(...e.p.map(v => v[1])) : e.y + .5 * e.s));
        if (u - o > 1.7) for (const [k, r] of [[auf, 1], [p, -1]]) { k.p = klammer(k.t, k.x + .02, o - .05, u + .05, r)[0][0]; delete k.t; ecke = { o: -o - .3, u: u - .35, w: aus.w }; }
      }
    }
  };
  const folge = b => formel(b, m);
  for (let i = 0; i < baum.length; i++) {
    const k = baum[i];
    if (typeof k === 'string') { text(k); continue; }
    const art = k[0];
    if (art === 'mint') { const a = folge(k[1]); for (const q of a.zug) q.mint = true; setze(a, aus.w, 0, 1); aus.w += a.w; continue; }
    if (art === 'bruch') {
      const a = folge(k[1]), b = folge(k[2]), w = Math.max(a.w, b.w) * .86 + .3, x = aus.w + .1;
      setze(a, x + (w - a.w * .86) / 2, -.12 - a.ab * .86, .86); strich([x, 0], [x + w, klassisch() ? -.02 : 0]); setze(b, x + (w - b.w * .86) / 2, .12 + b.auf * .86, .86); aus.w += w + .2;
    } else if (art === 'wurzel') {
      const a = folge(k[1]), grad = k[2] && k[2].length ? folge(k[2]) : null, vor = grad ? Math.max(grad.w * .5 - .1, 0) : 0, x = aus.w + .08 + vor, o = -a.auf - .1, u = a.ab - .12;
      if (grad) setze(grad, x - vor, Math.min(u - .95, -.35), .5);
      strich([x, u - .55], [x + .16, u - .65], [x + .34, u], [x + .56, o], [x + .72 + a.w, o - .02]); setze(a, x + .62, 0, 1); hoch(-o + .1, 0); aus.w += vor + a.w + .85;
    } else if (art === 'hoch' || art === 'tief') {
      const teile = [k]; if (Array.isArray(baum[i + 1]) && /^(hoch|tief)$/.test(baum[i + 1][0]) && baum[i + 1][0] !== art) teile.push(baum[++i]);
      const eck = ecke && ecke.w === aus.w ? ecke : { o: .3, u: .3 }; let w = 0;
      for (const [a, innen] of teile) { const q = folge(innen); setze(q, aus.w + .02, a === 'hoch' ? -eck.o - q.ab * .3 : eck.u + (q.auf - .6) * .3, .62); w = Math.max(w, q.w * .62); }
      aus.w += w + .06;
    } else if (art === 'akzent') {
      const a = folge(k[2]), x = aus.w + .04, o = -a.auf + (a.auf <= .61 ? /^[a-zαγεηικμνοπρστυχωφψ]$/.test(String(k[2][0])) && !/[bdfhklt]/.test(k[2][0]) ? .22 : 0 : -.06), mx = x + a.w / 2, w = Math.max(a.w, .3);
      setze(a, x, 0, 1);
      const z = k[1], l = mx - w / 2, r = mx + w / 2, b = Math.min(w / 2, .3);
      if (z === 'strich') strich([l, o - .02], [r, o - .04]); else if (z === 'unten') strich([l, a.ab], [r, a.ab - .02]); else if (z === 'durch') strich([l, a.ab - .1], [r, o + .1]);
      else if (z === 'hut') strich([mx - b, o + .06], [mx, o - .14], [mx + b, o + .06]); else if (z === 'pfeil') strich([l, o - .06], [r + .06, o - .07], [r - .1, o - .18], [r + .06, o - .07], [r - .1, o + .04]);
      else if (z === 'tilde') strich([mx - b, o], [mx - b / 2, o - .1], [mx, o - .04], [mx + b / 2, o + .02], [mx + b, o - .08]);
      else if (z === 'punkt' || z === 'punkte') for (const d of z === 'punkt' ? [0] : [-.13, .13]) strich([mx + d - .02, o - .06], [mx + d + .02, o - .06]);
      else if (z === 'klammer_oben') { const u = -a.auf; strich([l, u], [l + .1, u - .12], [mx - .15, u - .12], [mx, u - .28], [mx + .15, u - .12], [r - .1, u - .12], [r, u]); hoch(-u + .3, 0); }
      else if (z === 'klammer') { const u = a.ab; strich([l, u], [l + .1, u + .12], [mx - .15, u + .12], [mx, u + .28], [mx + .15, u + .12], [r - .1, u + .12], [r, u]); hoch(0, u + .3); }
      hoch(-o + .2, 0); aus.w += a.w + .1;
    } else if (art === 'grenzen') {
      const [, b0, o0, u0, s] = k, b = folge(b0), o = o0.length ? folge(o0) : null, u = u0.length ? folge(u0) : null, w = Math.max(b.w * s, (o ? o.w : 0) * .6, (u ? u.w : 0) * .6), mx = aus.w + .06 + w / 2, hB = s > 1 ? [.85, .85] : [b.auf, b.ab];
      setze(b, mx - b.w * s / 2, 0, s); if (s > 1) hoch(...hB); if (u) setze(u, mx - u.w * .3, hB[1] + u.auf * .6 - (s > 1 ? 0 : .02), .6); if (o) setze(o, mx - o.w * .3, -hB[0] - o.ab * .6, .6);
      aus.w += w + .22;
    } else if (art === 'klammer' || art === 'gitter') {
      let innen;
      if (art === 'klammer') innen = folge(k[3]);
      else {  // Zellen: Spalten so breit wie nötig, Zeilen so hoch wie nötig
        const zellen = k[4].map(z => z.map(folge)), n = Math.max(...zellen.map(z => z.length)), rl = k[3] === 'rl', br = [...Array(n).keys()].map(j => Math.max(...zellen.map(z => z[j] ? z[j].w : 0))), hz = zellen.map(z => [Math.max(...z.map(c => c.auf)), Math.max(...z.map(c => c.ab))]), ganz = hz.reduce((s, h) => s + h[0] + h[1] + .22, -.22);
        innen = { w: br.reduce((a, b) => a + b, 0) + (n - 1) * (rl ? .22 : .85), auf: ganz / 2, ab: ganz / 2, zug: [] }; let y = -ganz / 2;
        zellen.forEach((z, zi) => {
          y += hz[zi][0]; let x = 0;
          z.forEach((c, j) => { const dx = k[3] === 'l' ? 0 : rl ? (j % 2 ? 0 : br[j] - c.w) : (br[j] - c.w) / 2; for (const q of c.zug) innen.zug.push(q.p ? { p: q.p.map(([a, b]) => [x + dx + a, y + b]) } : { ...q, x: x + dx + q.x, y: y + q.y }); x += br[j] + (rl ? .22 : .85); });
          y += hz[zi][1] + .22;
        });
      }
      const li = k[1].trim(), re = k[2].trim(), o = -innen.auf - .02, u = innen.ab + .02; aus.w += .06;
      if (li) { const [z, w] = klammer(li, aus.w, o, u, 1); z.forEach(p => strich(...p)); aus.w += w + .12; }
      setze(innen, aus.w, 0, 1); aus.w += innen.w;
      if (re) { const [z, w] = klammer(re, aus.w + .12, o, u, -1); z.forEach(p => strich(...p)); aus.w += w + .18; } else aus.w += .06;
      if (re || li) ecke = { o: -o - .35, u: u - .35, w: aus.w };
    }
  }
  return aus;
}

// Worauf eine Bezugslinie zeigen darf: die Mitte einer Linie, nicht ihre Enden. Von einem winzigen Strich bliebe so nichts übrig, dann zeigt sie auf seine Mitte
const mittleres = (punkte, mitte) => { const l = punkte.filter((_, i) => i >= punkte.length * .15 && i <= punkte.length * .85); return l.length ? l : [mitte]; };
// Wörter einer Skizze, zuletzt und alle zusammen: jedes dorthin, wo keine Linie und kein anderes Wort liegt. Ist es beim Teil zu eng, rückt es
// weg und zeigt mit einer Bezugslinie auf sein Teil, wie in einer technischen Zeichnung.
async function beschrifte(woerter, hin, flaechen, m, oben, gr, still) {
  gr = Math.max(gr * klemme(1.3 - .045 * woerter.length, .72, 1), Math.min(gr, 12 * gross()));
  const trifft = (a, b, luft = 0) => Math.abs(a.x - b.x) < (a.bt + b.bt) / 2 + 3 + luft && Math.abs(a.y - b.y) < (a.h + b.h) / 2 + luft / 2;
  const quert = (a, b, w) => { const n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 6); for (let i = 1; i < n; i++) if (Math.abs(a[0] + (b[0] - a[0]) * i / n - w.x) < w.bt / 2 + 3 && Math.abs(a[1] + (b[1] - a[1]) * i / n - w.y) < w.h / 2) return true; return false; };
  const seite3 = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), kreuzt = (a, b, c, d) => seite3(a, b, c) * seite3(a, b, d) < 0 && seite3(c, d, a) * seite3(c, d, b) < 0;
  for (const w of woerter) {
    w.el = schrift(w.c, w.t.text, 'bunt hof fest'); const bt1 = breit(w.el) * gr, q = w.kasten;
    // Ein Wort gehört in seinen Kasten: lieber kleiner darin als gross daneben (dort hielte man es für das Wort des Nachbarn)
    // Steckt in einem Teil schon etwas (der Kern in der Zelle), gehört sein Name nicht in die Mitte: er meinte sonst das, was dort liegt
    const voll = w.drin && (hin.some((p, i) => (i < w.von || i >= w.bis) && w.drin(p)) || woerter.some(v => v.frei && w.drin(v.orte[0]))); if (voll) { if (!q) w.orte = w.orte.slice(1); w.anker = q ? hin.slice(w.von, w.bis) : w.anker.slice(1); }
    const passt = q ? Math.min(1, w.innen / bt1, .86 * (q.u - q.o) / (1.15 * gr)) : 1; w.mal = q && passt < 1 && passt * gr >= Math.max(12 * gross(), .4 * gr) ? passt : 1;
    const drin = q && (w.mal < 1 || passt === 1), bt = w.bt = bt1 * w.mal, h = w.h = 1.15 * gr * w.mal;
    w.nah = w.frei ? [[0, 0, 0], [0, -1, .5], [0, 1, .5], [.6, 0, 1], [-.6, 0, 1]].map(([dx, dy, p]) => [w.orte[0][0] + dx * bt, w.orte[0][1] + dy * h, p])
      : [...(q ? drin ? [...(voll ? [] : [[...w.mitte, -3]]), ...(q.eckig ? [[q.l + bt / 2 + .4 * gr, q.o + .72 * h, -2], [w.mitte[0], q.o + .72 * h, -1.9], [q.r - bt / 2 - .4 * gr, q.o + .72 * h, -1.8], [q.l + bt / 2 + .4 * gr, q.u - .72 * h, -1.7], [w.mitte[0], q.u - .72 * h, -1.6], [q.l + bt / 2 + .4 * gr, w.mitte[1], -1.5], [q.r - bt / 2 - .4 * gr, w.mitte[1], -1.4]] : [])] : [] : bt < w.innen && !voll ? [[...w.mitte, -3]] : []), ...w.orte.flatMap((q, n) => [[0, -1], [0, 1], [1, 0], [-1, 0], [.8, -.9], [-.8, -.9], [.8, .9], [-.8, .9]].flatMap(([dx, dy]) => [1, 1.7].map(v => [q[0] + dx * (bt / 2 + .5 * gr * v), q[1] + dy * h * .85 * v, n * .6 + v])))];
  }
  const suche = (w, andere, weit) => {
    let best = null; const { bt, h, kasten: q } = w;
    const pruefe = (px, py, preis, faden) => {
      const o = { x: klemme(px, m.l + bt / 2 + 2, m.r - bt / 2 - 2), y: klemme(py, oben + h / 2, m.u - h / 2), bt, h };
      let k = preis + Math.hypot(o.x - px, o.y - py) / gr;
      if (faden) {
        const [zx, zy] = w.anker.reduce((a, b) => Math.hypot(b[0] - o.x, b[1] - o.y) < Math.hypot(a[0] - o.x, a[1] - o.y) ? b : a), dx = zx - o.x, dy = zy - o.y;
        const von = Math.abs(dy) > h / 2 + .25 * gr && Math.abs(dx) < bt / 2 + gr ? [o.x + klemme(dx, -bt * .4, bt * .4), o.y + Math.sign(dy) * (h / 2 + 1)] : [o.x + Math.sign(dx) * (bt / 2 + .22 * gr), o.y], lang = Math.hypot(zx - von[0], zy - von[1]);
        if (lang < .5 * gr || Math.abs(dx) < bt / 2 && Math.abs(dy) < h / 2) return; o.faden = [von, [zx, zy]];
        k += 2 + .28 * lang / gr;
      }
      const schon = best ? best.k : Infinity; let eng = 0; const stoss = v => { k += v; eng += v; };  // k wächst nur: Wer schon schlechter ist, wird nicht zu Ende gerechnet
      for (const a of andere) { if (k >= schon) return; if (trifft(a, o)) stoss(30); else if (Math.abs(a.y - o.y) < .5 * h && trifft(a, o, .7 * gr)) k += 3; }
      for (const a of andere) { if (k >= schon) return; if (a.faden) { if (o.faden && kreuzt(...o.faden, ...a.faden)) stoss(14); if (quert(...a.faden, o)) stoss(14); } if (o.faden && quert(...o.faden, a)) stoss(25); }
      if (k >= schon) return;
      for (const [a, b] of hin) if (Math.abs(a - o.x) < bt / 2 + (q ? 1 : 3) && Math.abs(b - o.y) < h * .52) { stoss(1.6); if (k >= schon) return; }
      if (!w.frei) for (const f of flaechen) if (f !== q && !(q && f.l <= q.l + 2 && f.o <= q.o + 2 && f.r >= q.r - 2 && f.u >= q.u - 2) && o.x + bt / 2 > f.l && o.x - bt / 2 < f.r && o.y + h / 2 > f.o && o.y - h / 2 < f.u) k += 9;
      if (!best || k < best.k) best = { ...o, k, eng };
    };
    for (const [x, y, p] of w.nah) pruefe(x, y, p);
    if (weit && best.eng > 3) for (let y = oben + h / 2; y <= m.u - h / 2 + 1; y += h * .8) for (let i = 0; i <= 16; i++) pruefe(m.l + bt / 2 + 2 + (m.r - m.l - bt - 4) * i / 16, y, 0, true);
    return best;
  };
  const fertig = []; for (const w of woerter) fertig.push(w.ort = suche(w, fertig));
  const bis = performance.now() + 500;  // solange er sucht, steht die ganze Bühne: bei sehr dichten Skizzen lieber etwas enger als länger
  for (let runde = 0; runde < 4 && woerter.some(w => w.ort.eng > 3); runde++)  // die Engsten zuerst: wer ausweicht, macht den anderen Platz
    for (const w of [...woerter].sort((a, b) => b.ort.k - a.ort.k)) if (performance.now() < bis) w.ort = suche(w, woerter.filter(v => v !== w).map(v => v.ort), true);
  for (const w of woerter) {
    const { x, y, faden } = w.ort;
    if (faden) { const [a, b] = faden; await ziehe(w.c, `M${a[0].toFixed(1)},${a[1].toFixed(1)}L${b[0].toFixed(1)},${b[1].toFixed(1)}`, still, 70, 'bezug'); el('circle', { class: 'ziel', cx: b[0], cy: b[1], r: Math.max(3.4, .17 * gr) }, w.c); w.c.append(w.el); }
    stelleText(w.el, x, y, gr * w.mal, 'middle', m.r - m.l); await schreibe(w.el, still, eile(w.t.text.length, 9, 60, 170));
  }
}

// Nennt hervor bei einem Netz Knoten, die ein Weg verbindet, ist das der Weg, auf den es ankommt: ihre Kennungen der Reihe nach, sonst nichts
function hauptweg(f) { const l = f.hervor || [], ids = f.kaesten.map(k => k.id); return !klassisch() && l.length > 1 && l.slice(1).every((id, i) => f.wege.some(w => ids[w.von] === l[i] && ids[w.nach] === id || ids[w.nach] === l[i] && ids[w.von] === id)) ? l : []; }
// Ein Merksatz als gewöhnlicher Text, eine Merkzahl gross mit ihrer Erklärung daneben (einteilung.ruhig)
async function merksatz(g, f, still) {
  const b = feld(f), gr = f.gr ? f.gr / devicePixelRatio : Math.min((b.r - b.l) / f.m[0], (b.u - b.o) / f.m[1]), farbe = f.farbe === 'rot' ? 'bunt' : ''; g.stellen = {};
  if (f.schlicht === 'zahl') {
    const [zahl, ...dazu] = f.zeilen, t = schrift(g, zahl, 'zahl ' + farbe), w = breit(t), luft = dazu.length ? .75 * gr : 0, klein = dazu.map(z => schrift(g, z, 'klein')), wk = Math.max(0, ...klein.map(breit)) * .9 * gr;
    const gz = Math.min(3 * gr, (b.r - b.l - luft - wk) / Math.max(w, .1), (b.u - b.o) / 1.02), my = b.u - gz * .5, fuss = my + gz * .34; stelleText(t, b.l - .03 * gz, my, gz, 'start'); await schreibe(t, still, eile(zahl.length, 40, 120, 320));
    for (const [i, k] of klein.entries()) { stelleText(k, b.l + w * gz + luft, fuss - .306 * gr - (klein.length - 1 - i) * 1.2 * gr, .9 * gr, 'start'); await schreibe(k, still, eile(dazu[i].length, 9, 60, 200)); }
    return;
  }
  const texte = f.zeilen.map(z => schrift(g, z, f.haupt ? 'titel' : farbe)), je = Math.min(gr, 1.03 * (b.r - b.l) / Math.max(...texte.map(breit), .1)), zh = f.m[1] * gr / f.zeilen.length;
  for (const [i, t] of texte.entries()) { stelleText(t, b.l, b.o + (i + .5) * zh, je, 'start'); await schreibe(t, still, eile(f.zeilen[i].length, 9, 80, 280)); }
}

// Eine Tabelle auf einer schmalen Tafel: Aus jeder Zeile wird ein Block, links die Köpfe, rechts die Werte
async function tabelleAlsBlock(g, f, still) {
  const m = masse(f, g), gr = m.gr, q = f.block, rx = m.x + (.25 + q.links) * gr; let y = await ueberschrift(g, f, m, still);
  g.stellen.z1 = []; for (let j = 1; j < q.kopf.length; j++) g.stellen[`s${j + 1}`] = [];
  for (const [i, werte] of q.werte.entries()) {
    const h = q.hoehen[i], oben = y, namen = werte[0].map((z, n) => { const t = schrift(g, z, 'fest'); stelleText(t, m.x, y + (.65 + 1.25 * n) * gr, gr * 1.02, 'start', m.b - .4 * gr); return t; });
    merke(g, `${i + 2},1`, m.x, y, m.x + m.b, y + h[0] * gr); if (namen.length) await schreibeAlle(namen, still, eile(werte[0].join('').length, 8, 80, 200)); y += h[0] * gr;
    for (let j = 1; j < q.kopf.length; j++) {
      const texte = [...q.kopf[j].map((z, n) => { const t = schrift(g, z, 'klein'); stelleText(t, m.x, y + (.61 + 1.1 * n) * gr, gr * .88, 'start', (q.links - .2) * gr); return t; }), ...werte[j].map((z, n) => { const t = schrift(g, z); stelleText(t, rx, y + (.61 + 1.22 * n) * gr, gr, 'start', m.x + m.b - rx); return t; })];
      const s = { l: rx - .3 * gr, o: y, r: m.x + m.b, u: y + h[j] * gr }; g.stellen[`${i + 2},${j + 1}`] = s; g.stellen[`s${j + 1}`].push(s); if (texte.length) await schreibeAlle(texte, still, eile(texte.length, 60, 80, 220)); y += h[j] * gr;
    }
    merke(g, `z${i + 2}`, m.x, oben, m.x + m.b, y); y += .375 * gr; if (i < q.werte.length - 1) el('path', { class: 'haar', d: `M${m.x + .2 * gr},${y}H${m.x + m.b - .2 * gr}` }, g); y += .375 * gr;
  }
}
async function zeitHinunter(g, f, still) {  // ein Zeitstrahl auf einer schmalen Tafel: Er läuft hinunter, der Text steht rechts davon. Auf einer breiten in zwei Spalten
  const m = masse(f, g, 38), gr = m.gr, oben = await ueberschrift(g, f, m, still), n = f.spalten || 1, je = Math.ceil(f.werte.length / n), hoch = w => (2.05 + 1.22 * w.zeilen.length) * gr, breite = (m.b - (n - 1) * 2 * gr) / n;
  const spalten = [...Array(n).keys()].map(i => f.werte.slice(i * je, (i + 1) * je)), mehr = klemme(Math.min(...spalten.map(l => (m.y + m.h - oben - l.reduce((a, w) => a + hoch(w), 0)) / Math.max(l.length - 1, 1))), 0, 1.4 * gr);
  for (const [s, l] of spalten.entries()) {
    const x = m.x + .36 * gr + s * (breite + 2 * gr), platz = breite - 1.5 * gr; let y = oben;
    await ziehe(g, `M${x},${y + .7 * gr}V${y + l.reduce((a, w) => a + hoch(w), 0) + mehr * (l.length - 1) - hoch(l.at(-1)) + (s < n - 1 ? hoch(l.at(-1)) - .5 * gr : .7 * gr)}`, still, 260);
    for (const [i, w] of l.entries()) {
      const c = el('g', { class: 'f-' + (w.farbe || 'mint') }, g), my = y + .7 * gr, texte = []; aufLinie(c, x, my, .33 * gr); fuehre(x, my, still);
      const t = schrift(c, (w.symbol ? w.symbol + ' ' : '') + w.name, 'fest'); stelleText(t, x + 1.1 * gr, my, gr * 1.05, 'start', platz); texte.push(t);
      w.zeilen.forEach((z, k) => { const t = schrift(g, z, 'leiser'); stelleText(t, x + 1.1 * gr, y + (1.35 + (k + .5) * 1.22) * gr, gr * .95, 'start', platz); texte.push(t); });
      merke(g, `z${s * je + i + 1}`, x - .6 * gr, y - .15 * gr, x + breite - .1 * gr, y + hoch(w) - .55 * gr); for (const t of texte) await schreibe(t, still, eile(t.textContent.length, 9, 60, 170)); y += hoch(w) + mehr;
    }
  }
}
// Einzelheiten, die nur auf einer grossen Tafel stehen (einteilung._mit_notizen): klein und matt, neben ihrer Stelle oder darunter
async function notizen(g, f, still) {
  const n = f.notizen, gr = n.gr, k = n.k, c = el('g', { class: 'notizen' }, g), zh = 1.24 * n.s * gr; if (!ruhig && !still()) c.animate([{ opacity: 0 }, {}], { duration: 420 });
  const zeile = (text, x, y, klasse, platz) => { const t = schrift(c, text, klasse); stelleText(t, x, y, n.s * gr, 'start', platz); t.style.clipPath = 'none'; };
  if (n.wo === 'neben') {
    const x = k.r + 1.9 * gr, orte = n.n.map(q => { const s = [g.stellen && g.stellen[q.an]].flat()[0], h = q.zeilen.length * zh; return { q, h, my: s ? (s.o + s.u) / 2 : null, s }; }).sort((a, b) => (a.my ?? 1e9) - (b.my ?? 1e9)); let frei = n.o;
    for (const o of orte) { o.y = Math.max(o.my === null ? frei : o.my - o.h / 2, frei); frei = o.y + o.h + .5 * gr; }
    let zuviel = frei - .5 * gr - n.u; for (const o of [...orte].reverse()) { if (zuviel <= 0) break; o.y -= zuviel; const davor = orte[orte.indexOf(o) - 1]; zuviel = davor ? davor.y + davor.h + .5 * gr - o.y : 0; }
    for (const o of orte) { if (o.my !== null) el('path', { class: 'haar kraeftig', d: `M${k.r + .5 * gr},${o.my}C${k.r + 1.1 * gr},${o.my} ${k.r + 1 * gr},${o.y + o.h / 2} ${k.r + 1.6 * gr},${o.y + o.h / 2}` }, c); o.q.zeilen.forEach((z, i) => zeile(z, x, o.y + (i + .5) * zh, 'klein')); }
    return;
  }
  const je = (n.r - n.l) / n.spalten, st = f.form === 'graph' && n.n.length <= n.spalten && g.stellen ? n.n.map(q => [g.stellen[q.an]].flat()[0]) : []; let y = k.u + .7 * gr;
  if (st.length > 0 && st.every(Boolean)) {  // sie hängen unter ihrem Punkt, dort steht auch sein Wert an der Achse
    const l = n.n.map((q, i) => ({ q, m: (st[i].l + st[i].r) / 2, t: q.zeilen.map((z, j) => schrift(c, z, j < (q.kopf || 0) ? 'fest' : 'klein')) })).sort((a, b) => a.m - b.m); let frei = n.l;
    for (const o of l) { o.b = Math.max(...o.t.map(breit)) * n.s * gr; o.x = Math.max(o.m - o.b / 2, frei); frei = o.x + o.b + 1.2 * n.s * gr; }
    let ende = n.r; for (const o of [...l].reverse()) { o.x = Math.max(Math.min(o.x, ende - o.b), n.l); ende = o.x - 1.2 * n.s * gr; }
    for (const o of l) o.t.forEach((t, j) => { stelleText(t, o.x, y + (j + .5) * zh, n.s * gr, 'start'); t.style.clipPath = 'none'; }); return;
  }
  for (let i = 0; i < n.n.length; i += n.spalten) { const r = n.n.slice(i, i + n.spalten); r.forEach((q, j) => q.zeilen.forEach((z, m) => zeile(z, n.l + j * je + .1 * gr, y + (m + .5) * zh, m < (q.kopf || 0) ? 'fest' : 'klein', je - .8 * gr))); y += Math.max(...r.map(q => q.zeilen.length)) * zh + .6 * gr; }
}
// Wo auf einem Feld die Form steht und wo ihre Einzelheiten, in Seitenpixeln: [Form ohne Einzelheiten, Einzelheiten]
function kern(f) {
  const n = f.notizen; if (!n) return [f, null]; const d = devicePixelRatio, b = feld(f), gr = f.gr ? f.gr / d : Math.min((b.r - b.l) / f.m[0], (b.u - b.o) / f.m[1]);
  if (f.dehnt && f.gr) {  // sie füllt auch mit ihnen ihr ganzes Feld
    const p = (n.platz || 0) * gr, r = n.wo === 'neben' ? b.r - p : b.r, u = n.wo === 'neben' ? b.u : b.u - p;
    return [{ ...f, notizen: null, m: [n.b, n.h], x: Math.min(f.x, f.x2), y: Math.min(f.y, f.y2), x2: r * d + schirm.links, y2: u * d + schirm.oben }, { ...f, notizen: { ...n, gr, k: { ...b, r, u }, ...b } }];
  }
  const l = f.links ? b.l : (b.l + b.r) / 2 - f.m[0] * gr / 2, o = f.links ? b.o : (b.o + b.u) / 2 - f.m[1] * gr / 2;
  const x = n.wo === 'neben' || f.links ? l : l + (f.m[0] - n.b) * gr / 2, y = n.wo === 'neben' && !f.links ? o + (f.m[1] - n.h) * gr / 2 : o, k = { l: x, o: y, r: x + n.b * gr, u: y + n.h * gr }, echt = (v, e) => v * d + e;
  return [{ ...f, notizen: null, m: [n.b, n.h], x: echt(k.l, schirm.links), y: echt(k.o, schirm.oben), x2: echt(k.r, schirm.links), y2: echt(k.u, schirm.oben) }, { ...f, notizen: { ...n, gr, k, l, o, r: l + f.m[0] * gr, u: o + f.m[1] * gr } }];
}
async function maleForm(g, f, still) {  // eine Form in ihr Feld, samt Einzelheiten. g.form: So kann sie auf derselben Tafel anders stehen (Einteilung)
  g.form = f; const [form, mit] = kern(f); await TAFEL[f.form](g, form, still); if (f.hervor && !(f.form === 'netz' && hauptweg(f).length) && f.hervor.length && !f.zoom) await leuchte(g, f.hervor, still);  // von nahem ist es schon hervorgehoben
  if (mit) await notizen(g, mit, still);
}

const TAFEL = {
  async tafel(g, f, still) {
    if (!f.text) return;
    if (f.titel) {  // einteilung.py: in welchen Zeilen, wo und wie gross
      const r = feld(f), d = devicePixelRatio, gr = f.titel.gr / d; for (const [i, z] of f.titel.z.entries()) { const t = schrift(g, z, 'titel'); stelleText(t, r.l + f.titel.x / d, r.o + f.titel.y / d + (i + .62) * 1.24 * gr, gr, 'start', f.titel.b / d); await schreibe(t, still, eile(z.length, 13, 90, 300)); if (klassisch() && i === f.titel.z.length - 1) { const b = t.getComputedTextLength(), x = r.l + f.titel.x / d, y = r.o + f.titel.y / d + (i + 1.12) * 1.24 * gr; await ziehe(g, `M${x},${y}Q${x + b / 2},${y - 3} ${x + b},${y - 1}`, still, 130, 'strich'); } }
      return;
    }
    const r = feld(f), t = schrift(g, f.text, 'titel'), k = klemme((f.kopf || 72) / devicePixelRatio / 72, .7, 2);
    if (!klassisch()) { stelleText(t, r.l + 26 * k, r.o + 36 * k, 27 * k, 'start', r.r - r.l - 120 * k); await schreibe(t, still, eile(f.text.length, 13, 140, 380)); return; }
    stelleText(t, r.l + 24 * k, r.o + 29 * k, 30 * k, 'start', r.r - r.l - 120 * k); await schreibe(t, still, eile(f.text.length, 13, 140, 380));
    const b = t.getComputedTextLength(); await ziehe(g, `M${r.l + 23 * k},${r.o + 52 * k}Q${r.l + 24 * k + b / 2},${r.o + 48 * k} ${r.l + 30 * k + b},${r.o + 50 * k}`, still, 130, 'strich');
  },
  async formel(g, f, still) {
    const b = feld(f), baum = hebeHoch(f.baum), setze = gr => { const m = messer(g, gr), k = formel(baum, m); m.fertig(); return k; }, passt = k => klemme(Math.min((b.r - b.l) / k.w, (b.u - b.o) / (k.auf + k.ab)), 8, f.gr ? 1.1 * f.gr / devicePixelRatio : f.frei ? 400 : 56 * gross()); g.stellen = {};
    let k = setze(40), gr = passt(k); if (gr < 34) { k = setze(gr); gr = passt(k); }  // die Schrift hat für kleine Grössen breitere Zeichen
    const x = f.links ? b.l : (b.l + b.r) / 2 - k.w * gr / 2, y = mitteY(f, b) + (k.auf - k.ab) * gr / 2;
    const zeit = eile(k.w, 62, 160, 1100) / Math.max(k.w, 1), punkt = ([a, c]) => [x + a * gr, y + c * gr];
    for (const q of k.zug) {  // in der Reihenfolge, in der man es von Hand schriebe
      if (q.p) { const p = q.p.map(punkt); await ziehe(g, p.length > 6 ? glatt(p) : 'M' + p.map(v => v.map(n => n.toFixed(1)).join(',')).join('L'), still, 70, 'fein'); continue; }
      if (!q.t.trim()) continue;
      const t = schrift(g, '', q.mint ? 't-mint' : 'bunt'); t.textContent = q.t; stelleText(t, x + q.x * gr, y + q.y * gr, q.s * gr, 'start'); await schreibe(t, still, Math.max(q.t.length * .5 * q.s * zeit, 18));
    }
  },
  async kasten(g, f, still) {
    if (f.schlicht) return merksatz(g, f, still);
    const m = masse(f, g, 34); await rahmen(g, m.l, m.o, m.r, m.u, m.gr, still, 220); await inhalt(g, f, m.l, m.o, m.r, m.u, m.gr, still);
  },
  async matrix(g, f, still) {
    const box = feld(f), zahlen = f.zeilen, nz = zahlen.length, ns = zahlen[0].length; g.stellen = {};
    const name = f.text ? schrift(g, f.text, 'bunt') : null, zellen = zahlen.map(z => z.map(w => schrift(g, w)));
    const spalten = [...Array(ns).keys()].map(j => Math.max(.55, ...zellen.map(z => breit(z[j])))), luft = .95, rand = .62, vorn = name ? breit(name) + .4 : 0;
    const weite = vorn + 2 * rand + spalten.reduce((a, b) => a + b, 0) + luft * (ns - 1), hoch = nz * 1.5 + .25;
    const gr = klemme(Math.min((box.r - box.l) / weite, (box.u - box.o) / hoch), 8, f.gr ? 1.1 * f.gr / devicePixelRatio : f.frei ? 400 : 44 * gross()), mx = f.links ? box.l + weite * gr / 2 : (box.l + box.r) / 2, my = mitteY(f, box);
    const l = mx - weite * gr / 2 + vorn * gr, r = mx + weite * gr / 2, o = my - hoch * gr / 2, u = my + hoch * gr / 2, k = .26 * gr;
    let x = l + rand * gr; const xs = spalten.map(b => { const m = x + b * gr / 2; x += (b + luft) * gr; return m; }), y = i => my + (i - (nz - 1) / 2) * 1.5 * gr;
    const ort = (i1, i2, j1, j2) => [xs[j1] - spalten[j1] * gr / 2 - .28 * gr, y(i1) - .66 * gr, xs[j2] + spalten[j2] * gr / 2 + .28 * gr, y(i2) + .66 * gr];
    for (let i = 0; i < nz; i++) { merke(g, `z${i + 1}`, ...ort(i, i, 0, ns - 1)); for (let j = 0; j < ns; j++) { merke(g, `s${j + 1}`, ...ort(0, nz - 1, j, j)); merke(g, `${i + 1},${j + 1}`, ...ort(i, i, j, j)); } }
    g.stellen.diag = [...Array(Math.min(nz, ns)).keys()].map(i => g.stellen[`${i + 1},${i + 1}`]);
    if (name) { stelleText(name, l - .4 * gr, my, gr, 'end'); await schreibe(name, still, 110); }
    await ziehe(g, `M${l + k},${o}L${l + 1},${o + 1}L${l},${u - 1}L${l + k + 1},${u}`, still, 110, 'fein');
    for (const [i, z] of zellen.entries()) { z.forEach((t, j) => stelleText(t, xs[j], y(i), gr)); await schreibeAlle(z, still, eile(ns, 48, 80, 190)); }
    await ziehe(g, `M${r - k},${o}L${r - 1},${o + 1}L${r},${u - 1}L${r - k - 1},${u}`, still, 110, 'fein');
    const n = f.trennung; if (n > 0 && n < ns) { const s = (xs[n - 1] + spalten[n - 1] * gr / 2 + xs[n] - spalten[n] * gr / 2) / 2; await ziehe(g, `M${s},${o + 3}L${s + 1},${u - 3}`, still, 120, 'duenn'); }
  },
  async tabelle(g, f, still) {
    if (f.block) return tabelleAlsBlock(g, f, still);
    const m = masse(f, g), gr = m.gr, mal = Math.max(m.b / (f.spalten.reduce((a, b) => a + b, 0) * gr), .1), xs = [m.x]; for (const b of f.spalten) xs.push(xs.at(-1) + b * gr * mal);
    let y = await ueberschrift(g, f, m, still); const oben = y, sy = Math.max((m.y + m.h - y) / (f.hoehen.reduce((a, b) => a + b, 0) * gr), .1), eigen = !f.zeilen[0][0].join('').trim();  // eigen: Die Spalten sind die Dinge, die Zeilen ihre Eigenschaften
    for (const [i, zeile] of f.zeilen.entries()) {
      const h = f.hoehen[i] * gr * sy, texte = [];
      zeile.forEach((z, j) => { const kopf = i === 0, ding = kopf ? eigen : !eigen && j === 0, leise = kopf ? !eigen : eigen && j === 0; z.forEach((w, n) => { const t = schrift(g, w, ding ? 'fest' : leise ? 'klein' : ''); stelleText(t, xs[j], y + h / 2 + (n - (z.length - 1) / 2) * 1.22 * gr, leise ? gr * .92 : gr, 'start', xs[j + 1] - xs[j] - .35 * gr); texte.push(t); }); merke(g, `${i + 1},${j + 1}`, xs[j] - .35 * gr, y + 2, xs[j + 1] - .5 * gr, y + h - 2); });
      merke(g, `z${i + 1}`, m.x - .35 * gr, y + 2, m.x + m.b + .1 * gr, y + h - 2);
      if (texte.length) await schreibeAlle(texte, still, eile(texte.reduce((a, t) => a + t.textContent.length, 0), 6, 130, 380));
      y += h;
      if (i === 0) await ziehe(g, `M${m.x},${y}H${m.x + m.b}`, still, 170, 'achse');
      else if (i < f.zeilen.length - 1) el('path', { class: 'haar', d: `M${m.x},${y}H${m.x + m.b}` }, g);
    }
    for (let j = 0; j < f.spalten.length; j++) merke(g, `s${j + 1}`, xs[j] - .35 * gr, oben + 2, xs[j + 1] - .5 * gr, y - 2);
  },
  async liste(g, f, still) {
    const m = masse(f, g, 38), gr = m.gr; let y = await ueberschrift(g, f, m, still);
    for (const [i, e] of f.eintraege.entries()) {
      const h = (e.length * 1.3 + .55) * gr, my = y + (.275 + .65) * gr, rein = f.art === 'punkte' ? 1.05 : f.eintraege.length > 9 ? 1.9 : 1.5, x = m.x + (f.art === 'haken' ? .5 : .17) * gr, z = el('g', { class: 'zeichen' }, g);
      merke(g, `z${i + 1}`, m.x - 2, y + 1, m.x + m.b + 2, y + h - 1);
      if (f.art === 'haken') await ziehe(z, `M${x - .38 * gr},${my + .02 * gr}L${x - .1 * gr},${my + .32 * gr}L${x + .42 * gr},${my - .4 * gr}`, still, 110);
      else if (f.art === 'zahlen') { const t = schrift(z, String(i + 1), 'fest t-mint'); stelleText(t, m.x, my, gr, 'start'); t.style.clipPath = 'none'; }
      else el('circle', { class: 'scheibe', cx: x, cy: my, r: .16 * gr }, z);
      const texte = e.map((w, n) => { const t = schrift(g, w); stelleText(t, m.x + rein * gr, y + (.275 + .65 + n * 1.3) * gr, gr, 'start', m.b - rein * gr); return t; });
      for (const t of texte) await schreibe(t, still, eile(t.textContent.length, 8, 110, 330));
      y += h;
    }
  },
  async balken(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, werte = f.werte, oben = await ueberschrift(g, f, m, still), namen = werte.map(w => schrift(g, (w.symbol ? w.symbol + ' ' : '') + w.name)), nb = Math.max(f.namen, ...namen.map(breit)), l = m.x + ((f.oben ? 0 : nb + 1.1) + (f.werte.some(w => w.wert < 0) ? f.zahl : 0)) * gr, je = Math.min((m.y + m.h - oben) / werte.length / gr, f.oben ? 3.9 : 3.2), r = m.x + m.b - f.zahl * gr;
    const hoch = Math.max(...werte.map(w => w.wert), 0), tief = Math.min(...werte.map(w => w.wert), 0), X = v => l + (v - tief) / (hoch - tief || 1) * (r - l), null0 = X(0), bunt = klassisch() || f.farbe || werte.some(w => w.farbe), vorn = (f.hervor || []).length ? f.hervor : [`z${werte.findIndex(w => w.wert === hoch) + 1}`];  // ohne Farben von Claude ist einer mint: der, um den es geht, sonst der grösste
    const zahl = (v, n) => { const [g1, k] = v.toFixed(n).split('.'); return g1.replace(/\B(?=(\d{3})+(?!\d))/g, '’') + (k ? '.' + k : '') + (f.einheit ? (f.einheit === '%' ? '%' : ' ' + f.einheit) : ''); };
    if (tief < 0) await ziehe(g, `M${null0},${oben + .1 * gr}V${m.y + m.h - .1 * gr}`, still, 120, 'achse');
    for (const [i, w] of werte.entries()) {
      const da = bunt || vorn.includes(`z${i + 1}`), c = el('g', { class: 'f-' + (bunt ? w.farbe || f.farbe || 'mint' : da ? 'mint' : 'still') }, g), y = oben + (i * je + (f.oben ? je / 2 + .55 : je / 2)) * gr, b = X(w.wert), rechts = w.wert >= 0;
      merke(g, `z${i + 1}`, m.x - .3 * gr, y - (f.oben ? 1.75 : .85) * gr, m.x + m.b + 2, y + (f.oben ? .75 : .85) * gr);
      const n = namen[i]; if (da && !bunt) n.setAttribute('class', 'fest'); if (f.oben) stelleText(n, m.x, y - 1.15 * gr, gr, 'start', m.b); else stelleText(n, m.x, y, gr, 'start', (nb + .6) * gr);
      const s = el('rect', { class: 'balken', y: y - .3 * gr, height: .6 * gr, rx: .3 * gr, x: Math.min(null0, b), width: 0 }, c), t = el('text', { class: 'fest', 'font-size': gr, y: y + .34 * gr, 'text-anchor': rechts ? 'start' : 'end' }, c);
      n.style.clipPath = 'none';
      await ablauf(260, still, p => {
        const e = 1 - (1 - p) ** 3, x = null0 + (b - null0) * e; const br = Math.max(Math.abs(x - null0), .16 * gr), rund2 = Math.min(.3 * gr, br / 2); s.setAttribute('x', rechts ? null0 : null0 - br); s.setAttribute('width', br); s.setAttribute('rx', rund2); s.setAttribute('ry', rund2);
        t.setAttribute('x', null0 + (rechts ? 1 : -1) * (br + .5 * gr)); t.textContent = (p < 1 ? zahl(w.wert * e, w.stellen) : w.zeige).replace(/^-/, '−'); fuehre(x, y, still);
      });
    }
  },
  async anteile(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, oben = await ueberschrift(g, f, m, still), h = m.y + m.h - oben, n = f.werte.length, summe = f.werte.reduce((a, w) => a + w.wert, 0), platz = (f.namen + 5) * gr;  // platz: Punkt, Name und Zahl
    const je = Math.min(1.9 * gr, f.unten ? 1.75 * gr : h / n), R = Math.min(8 * gr, f.unten ? Math.min((h - n * je - 1.1 * gr) / 2, m.b / 2) : Math.min(h / 2, (m.b - platz - 2 * gr) / 2)) - .1 * gr, cx = m.x + R + .1 * gr, cy = f.unten ? oben + R + .1 * gr : oben + Math.min(h / 2, Math.max(R + .1 * gr, n * je / 2)), dick = .3, ri = R * (1 - dick / 2);
    g.mehr = R * dick / 2;  // so weit ragt der Ring über seine Linie hinaus
    const bunt = klassisch() || f.werte.some(w => w.farbe), ton = i => bunt ? 1 : [1, .62, .4, .26, .18, .13, .1, .08][i] ?? .08, folge = f.werte.map((w, i) => [w.wert, i]).sort((a, b) => b[0] - a[0]).map(q => q[1]), farben = f.werte.map(w => w.farbe);  // ohne Farben von Claude: ein Mint in Stufen, der grösste Teil am kräftigsten
    const vergeben = new Map(), frei = TINTEN.filter(t => !farben.includes(t)); let ohne = 0; const kleid = farben.map(q => { const t = q || (frei.length ? frei : TINTEN)[ohne++ % (frei.length || 5)], n = vergeben.get(t) || 0; vergeben.set(t, n + 1); return [t, [1, .55, .32][n] ?? .2]; });  // was Claude nicht färbt, bekommt eine Farbe, die noch keiner hat; erst wenn alle vergeben sind, kommen sie blasser nochmals
    let w0 = -Math.PI / 2; const lx = f.unten ? m.x + .3 * gr : cx + R + 2.1 * gr, rechts = Math.min(lx - .3 * gr + platz + 1.5 * gr, m.x + m.b), prozent = w => { const p = w.wert / summe * 100; return (p < 1 ? '<1' : Math.round(p)) + '%'; };
    for (const [i, w] of f.werte.entries()) {
      const farbe = bunt ? kleid[i][0] : 'mint', c = el('g', { class: 'f-' + farbe }, g), w1 = w0 + w.wert / summe * Math.PI * 2, luecke = n > 1 ? Math.min(1.6 / ri, .03) : 0, P = (q, r) => `${(cx + Math.cos(q) * r).toFixed(2)},${(cy + Math.sin(q) * r).toFixed(2)}`, hell = bunt ? kleid[i][1] : ton(folge.indexOf(i));
      const a = w0 + luecke, z = Math.max(w1 - luecke, a + .01), bogen = z - a > Math.PI ? 1 : 0, d = n === 1 ? `M${P(-Math.PI / 2, ri)}A${ri},${ri} 0 1 1 ${P(Math.PI / 2, ri)}A${ri},${ri} 0 1 1 ${P(-Math.PI / 2, ri)}` : `M${P(a, ri)}A${ri},${ri} 0 ${bogen} 1 ${P(z, ri)}`;
      const s = el('path', { class: 'ring', d, 'stroke-width': R * dick, opacity: hell }, c), lang = s.getTotalLength(), y = f.unten ? cy + R + 1.1 * gr + (i + .5) * je : cy + (i - (n - 1) / 2) * je;
      s.style.strokeDasharray = lang; s.style.strokeDashoffset = lang;
      merke(g, `z${i + 1}`, lx - .6 * gr, y - .85 * gr, rechts + .3 * gr, y + .85 * gr);
      await ablauf(klemme(w.wert / summe * 900, 90, 420), still, p => { s.style.strokeDashoffset = lang * (1 - p); const q = s.getPointAtLength(lang * p); fuehre(q.x, q.y, still); });
      el('circle', { class: 'scheibe', cx: lx, cy: y, r: .3 * gr, opacity: hell }, c);
      const t = schrift(g, `${w.symbol ? w.symbol + ' ' : ''}${w.name}`), v = schrift(c, prozent(w), 'fest'), bv = 2.6 * gr; stelleText(t, lx + .9 * gr, y, gr, 'start', rechts - lx - 1 * gr - bv); stelleText(v, rechts, y, gr, 'end'); await schreibeAlle([t, v], still, 130);
      w0 = w1;
    }
    if (R > 3.1 * gr && n > 1) {  // in der Mitte steht der grösste Teil: Das ist es, was man behalten soll
      const w = f.werte[folge[0]], t = schrift(g, prozent(w), 'zahl'), gz = Math.min(.5 * R, 1.25 * R / breit(t)), k = R > 4.6 * gr ? schrift(g, w.name, 'klein') : null, kg = Math.min(.92 * gr, k ? .98 * R / breit(k) : gr), mit = k && kg > .76 * gr; if (k && !mit) k.remove();
      stelleText(t, cx, cy - (mit ? .42 * gr : 0), gz); await schreibe(t, still, 140); if (mit) { stelleText(k, cx, cy + .42 * gz + .3 * gr, kg); await schreibe(k, still, 90); }
    }
  },
  async zeitstrahl(g, f, still) {
    if (f.hoch) return zeitHinunter(g, f, still);
    const m = masse(f, g, 38), gr = m.gr, oben = await ueberschrift(g, f, m, still), n = f.werte.length, h = m.y + m.h - oben, F = f.feld * gr, y = f.wechsel ? oben + h / 2 : oben + .6 * gr;
    const vorne = !f.wechsel, xs = f.werte.map((_, i) => vorne ? m.x + .33 * gr + i * (n > 1 ? (m.b - F + .4 * gr) / (n - 1) : 0) : m.x + F / 2 + i * (n > 1 ? (m.b - F) / (n - 1) : 0));  // steht alles darunter, beginnt es bündig unter seinem Punkt
    await ziehe(g, `M${vorne ? xs[0] : m.x},${y}H${m.x + m.b}`, still, 320);
    for (const [i, w] of f.werte.entries()) {
      const hinauf = f.wechsel && i % 2 === 1, c = el('g', { class: 'f-' + (w.farbe || 'mint') }, g), x = xs[i], vz = hinauf ? -1 : 1;
      const zeilen = [...(w.symbol ? ['*'] : []), 0, ...w.zeilen.map((_, k) => k + 1)], folge = hinauf ? [...zeilen].reverse() : zeilen, hoehe = k => k === '*' ? 1.7 : 1.25;
      aufLinie(c, x, y, .33 * gr); fuehre(x, y, still);
      let ab = .95; const texte = [];
      for (const k of folge) {
        const my = y + vz * (ab + hoehe(k) / 2) * gr; ab += hoehe(k);
        if (k === '*') { bild(g, w.symbol, vorne ? x + .4 * gr : x, my, gr * 1.4, still); continue; }
        const t = schrift(k ? g : c, k ? w.zeilen[k - 1] : w.name, k ? 'leiser' : 'fest'); stelleText(t, vorne ? x - .33 * gr : x, my, k ? gr * .95 : gr * 1.05, vorne ? 'start' : 'middle', F - .5 * gr); texte.push(t);
      }
      merke(g, `z${i + 1}`, vorne ? x - .6 * gr : x - F / 2 + 2, hinauf ? y - (ab + .1) * gr : y - .7 * gr, vorne ? x + F - .9 * gr : x + F / 2 - 2, hinauf ? y + .7 * gr : y + (ab + .1) * gr);
      for (const t of hinauf ? texte.reverse() : texte) await schreibe(t, still, eile(t.textContent.length, 9, 70, 170));
    }
  },
  async netz(g, f, still) {
    const m = masse(f, g, 34), gr = m.gr, oben = await ueberschrift(g, f, m, still), da = new Set(), offen = new Set(f.wege), linien = el('g', {}, g), W = f.wege.length ? Math.max(m.b / gr, f.b) : f.b, H = f.wege.length ? Math.max((m.y + m.h - oben) / gr, f.h) : f.h;
    // Hat es mehr Platz, rücken die Knoten auseinander, bis sie an den Rand stossen; ihre Schrift bleibt. Ein Weg geht mit, seine Biegung auch, und endet wieder am Kasten
    const weit = (ganz, neu, nimm) => Math.max(1, Math.min(2.6, ...f.kaesten.map(k => { const [a, b] = nimm(k), v = Math.abs(a + b / 2 - ganz / 2); return v > .05 ? (neu / 2 - b / 2) / v : 99; }))), sx = weit(f.b, W, k => [k.l, k.b]), bank = f.faeden ? Math.max(...f.kaesten.map(k => k.o + k.h)) : 0, sy = f.faeden ? klemme((H - bank) / (f.h - bank), 1, 1.9) : weit(f.h, H, k => [k.o, k.h]);
    const X = v => m.x + (W / 2 + (v - f.b / 2) * sx) * gr, Y = v => oben + (f.faeden ? Math.min(v, bank) + Math.max(v - bank, 0) * sy : H / 2 + (v - f.h / 2) * sy) * gr, P = ([x, y]) => [X(x), Y(y)];
    const punkte = !klassisch() && !f.faeden && f.wege.length > 1 && f.kaesten.every(k => !k.symbol && k.zeilen.length === 1 && k.zeilen[0].length <= 2);  // S, A, B: Punkte auf einer Linie, der Name daneben
    const orte = f.kaesten.map(k => ({ x: X(k.l + k.b / 2), y: Y(k.o + k.h / 2), b: punkte ? .34 * gr : k.b * gr / 2, h: punkte ? .34 * gr : k.h * gr / 2 }));
    const rand = (o, [x, y], luft = punkte ? 0 : .3) => { const dx = x - o.x, dy = y - o.y, t = punkte ? .55 * gr / Math.max(Math.hypot(dx, dy), 1) : Math.min(dx ? (o.b + luft * gr) / Math.abs(dx) : 9e9, dy ? (o.h + luft * gr) / Math.abs(dy) : 9e9); return dx || dy ? [o.x + dx * t, o.y + dy * t] : [x, y]; }, bei = (a, c, b, t) => [0, 1].map(i => (1 - t) ** 2 * a[i] + 2 * t * (1 - t) * c[i] + t * t * b[i]);
    // Welche Wege mint sind: die, auf die es ankommt (hervor nennt ihre Knoten der Reihe nach), sonst alle, ausser es hängt alles mit allem zusammen
    const pfad = hauptweg(f), haupt = w => pfad.some((id, i) => i && ((id === f.kaesten[w.nach].id && pfad[i - 1] === f.kaesten[w.von].id) || (id === f.kaesten[w.von].id && pfad[i - 1] === f.kaesten[w.nach].id))), leise = w => pfad.length ? !haupt(w) : !klassisch() && f.wege.length > f.kaesten.length + 2;
    const belegt = orte.map(q => [q.x - q.b - 4, q.y - q.h - 2, q.x + q.b + 4, q.y + q.h + 2]), mitte = [m.x + W * gr / 2, oben + H * gr / 2], wegPunkte = new Map(f.faeden ? [] : f.wege.map(w => { const c1 = P(w.c), a = rand(orte[w.von], c1), b = rand(orte[w.nach], c1); return [w, Array.from({ length: 101 }, (_, i) => bei(a, c1, b, i / 100))]; })); let belegtHier = null;
    const namensort = i => { const o = orte[i], fort = f.wege.filter(w => w.von === i || w.nach === i).map(w => { const [x, y] = P(w.c); return Math.atan2(y - o.y, x - o.x); }); let best = 0, viel = -1; for (const w of [-Math.PI / 2, Math.PI / 2, Math.PI, 0, -Math.PI * .75, -Math.PI / 4, Math.PI * .75, Math.PI / 4]) { const frei = Math.min(9, ...fort.map(a => Math.abs(Math.atan2(Math.sin(a - w), Math.cos(a - w))))); if (frei > viel + .12) { viel = frei; best = w; } } return [o.x + Math.cos(best) * .95 * gr, o.y + Math.sin(best) * 1.05 * gr]; };
    for (const [i, k] of f.kaesten.entries()) {
      const wichtig = pfad.includes(k.id), c = el('g', { class: 'f-' + (k.farbe || f.farbe || (pfad.length && !wichtig && punkte ? 'neben' : 'mint')) }, g), q = orte[i], l = q.x - q.b, o = q.y - q.h, r = q.x + q.b, u = q.y + q.h; g.stellen[k.id] = { l, o, r, u, rand: true };
      if (f.faeden) { const [x, a, b] = f.faeden[i]; const p = el('path', { class: 'faden', d: `M${X(x)},${Y(a) + 2}V${Y(b)}` }, linien); if (!ruhig && !still()) p.animate([{ opacity: 0 }, {}], { duration: 400 }); }
      if (punkte) { aufLinie(c, q.x, q.y, (wichtig || !pfad.length ? .34 : .26) * gr); fuehre(q.x, q.y, still); const t = schrift(g, k.zeilen[0], 'hof fest'), [x, y] = namensort(i); stelleText(t, x, y, gr); belegt.push([x - .5 * gr, y - .6 * gr, x + .5 * gr, y + .6 * gr]); await schreibe(t, still, 80); }
      else { await knotenflaeche(c, l, o, r, u, gr, still, !!k.farbe || wichtig); await inhalt(c, k, l, o, r, u, gr, still); } da.add(i);
      for (const w of offen) if (da.has(w.von) && da.has(w.nach)) {
        offen.delete(w); const c1 = P(w.c), a = f.faeden ? P(w.a) : rand(orte[w.von], c1), b = f.faeden ? P(w.b) : rand(orte[w.nach], c1), wi = Math.atan2(b[1] - c1[1], b[0] - c1[0]), linie = 'weg-linie' + (leise(w) ? ' leise' : '');
        await ziehe(linien, `M${a}Q${c1} ${b}`, still, 120, linie); await ziehe(linien, spitzeVon(...b, wi, .5 * gr), still, 40, linie);
        if (w.text) {  // so weit neben dem Weg wie dort, wo tafel.netz Platz fand
          const t = schrift(g, w.text, 'klein hof'), wg = gr * .85, tb = Math.min(breit(t) * wg * 1.1, w.tb * gr * 1.06), th = .95 * wg; let best = null, wenig = 9e9;
          for (const p of [.5, .42, .58, .34, .66]) for (const s of [1, -1]) for (const wie of [0, 1]) {  // neben dem Weg: seitlich, wo er steil ist, darüber oder darunter, wo er flach ist
            const [px, py] = bei(a, c1, b, p), n = [b[1] - a[1], a[0] - b[0]], nl = Math.hypot(...n) || 1, nx = n[0] / nl, ny = n[1] / nl, abstand = tb / 2 * Math.abs(nx) + th / 2 * Math.abs(ny) + .45 * wg, d = Math.abs(wie ? ny : nx); if (d < .3) continue;
            const x = px + (wie ? 0 : s * Math.sign(nx) * abstand / d), y = py + (wie ? s * Math.sign(ny) * abstand / d : 0), r = [x - tb / 2, y - th / 2, x + tb / 2, y + th / 2], ueber = q => Math.max(0, Math.min(r[2], q[2]) - Math.max(r[0], q[0])) * Math.max(0, Math.min(r[3], q[3]) - Math.max(r[1], q[1])) / (gr * gr);
            const raus = Math.max(m.x - r[0], r[2] - m.x - W * gr, oben - r[1], r[3] - oben - H * gr, 0) / gr, fremd = [...wegPunkte].reduce((s, [v, l]) => v === w ? s : s + l.filter(([a, c]) => a > r[0] - .5 * gr && a < r[2] + .5 * gr && c > r[1] - .3 * gr && c < r[3] + .3 * gr).length, 0), preis = 8 * belegt.reduce((q, k) => q + ueber(k), 0) + .5 * fremd + 12 * raus + abstand / d / gr * .3 + Math.abs(p - .5) - .012 * Math.hypot(x - mitte[0], y - mitte[1]) / gr + (f.faeden && s * Math.sign(ny) > 0 && wie ? 5 : 0);
            if (preis < wenig) { wenig = preis; best = [x, y]; belegtHier = r; }
          }
          belegt.push(belegtHier); stelleText(t, best[0], best[1], wg, 'middle', w.tb * gr * 1.06); await schreibe(t, still, eile(w.text.length, 8, 60, 140));
        }
      }
    }
  },
  async feld(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, oben = await ueberschrift(g, f, m, still), b = f.zellb * gr, h = 2.1 * gr, n = f.zellen.length, je = f.je || n, reihe3 = (f.zeiger.length ? 5.7 : 3.5) * gr;
    const X = i => m.x + i % je * b, Y = i => oben + Math.floor(i / je) * reihe3;
    for (let r = 0; r < n; r += je) {
      const o = Y(r), k = Math.min(je, n - r); await knotenflaeche(g, m.x, o, m.x + b * k, o + h, gr, still);
      for (let i = 1; i < k; i++) el('path', { class: 'haar kraeftig', d: `M${m.x + i * b},${o + 2}V${o + h - 2}` }, g);
      const texte = f.zellen.slice(r, r + je).map((z, i) => { g.stellen[`z${r + i + 1}`] = { l: m.x + i * b + 4, o: o + 4, r: m.x + (i + 1) * b - 4, u: o + h - 4, rand: true }; const t = schrift(g, z); stelleText(t, m.x + (i + .5) * b, o + h / 2, gr, 'middle', b - .5 * gr); return t; });
      await schreibeAlle(texte, still, eile(k, 50, 160, 480));
    }
    f.zellen.forEach((_, i) => { const t = schrift(g, String(i), 'klein'); stelleText(t, X(i) + .5 * b, Y(i) + h + .55 * gr, gr * .66); t.style.clipPath = 'none'; });
    for (const [i, z] of f.zeiger.entries()) {
      const c = el('g', { class: 'f-' + ['gelb', 'blau', 'rot', 'mint'][i] }, g), x = X(z.index) + .5 * b + (f.zeiger.filter((q, k) => k < i && q.index === z.index).length) * .5 * gr, y = Y(z.index) + h + 1.1 * gr;
      await ziehe(c, `M${x},${y + 1.1 * gr}L${x + .5},${y}`, still, 90); await ziehe(c, spitzeVon(x + .5, y, -Math.PI / 2, .5 * gr), still, 40);
      if (z.text) { const t = schrift(c, z.text, 'bunt'); stelleText(t, klemme(x, m.x + breit(t) * gr / 2, m.x + m.b - breit(t) * gr / 2), y + 1.65 * gr, gr); await schreibe(t, still, 90); }
    }
  },
  async abbildung(g, f, still) {  // ein Ausschnitt aus einem Paper (papier.py): ein helles Blatt, darunter, woher es ist; f.stelle: worauf es ankommt, umrahmt
    const m = masse(f, g, 34), p = .3 * m.gr, u = m.y + m.h - 1.7 * m.gr, blatt = el('g', { class: 'papier' }, g);
    el('rect', { x: m.x, y: m.y, width: m.b, height: u - m.y, rx: Math.min(.4 * m.gr, 12) }, blatt); el('image', { href: f.bild, x: m.x + p, y: m.y + p, width: m.b - 2 * p, height: u - m.y - 2 * p }, blatt);
    if (!ruhig && !still()) { fuehrt(m.x, m.y, m.x + m.b, u); blatt.animate([{ opacity: 0, transform: 'translateY(10px)' }, {}], { duration: 340, easing: 'cubic-bezier(.2,.8,.2,1)' }); await warte(260); }
    const t = schrift(g, f.unter, 'klein'); stelleText(t, m.x + p, u + .85 * m.gr, m.gr * .8, 'start', m.b - 2 * p); await schreibe(t, still, 160);
    if (f.stelle) { const [a, b, c, d] = f.stelle, x = q => m.x + p + q * (m.b - 2 * p), y = q => m.y + p + q * (u - m.y - 2 * p); await ziehe(el('g', { class: 'papier stelle' }, g), rund(x(a) - 4, y(b) - 4, x(c) + 4, y(d) + 4, 9), still, 420, 'strich'); }
  },
  async code(g, f, still) {
    const m = masse(f, g, 26), gr = m.gr, zh = 1.45 * gr, farben = [[/^(?:\/\/|#(?!include|define|if|endif)|--).*/, 'matt'], [/^(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/, 'gelb'], [/^\d[\w.]*/, 'mint'], [/^[A-Za-z_]\w*/, ''], [/^\s+|^./su, '']];
    const worte = new Set('if else elif for while do switch case break continue return def class import from as with in is not and or lambda None True False try except finally raise yield int long short char float double void bool unsigned signed const static struct enum typedef sizeof new delete public private protected final null nullptr true false this self let var function async await export default template typename namespace using include define match fn mut impl pub use select where group order by insert update SELECT FROM WHERE GROUP ORDER BY JOIN ON AS'.split(' '));
    if (klassisch()) await rahmen(g, m.x, m.y, m.x + m.b, m.y + m.h, gr, still, 200); else el('rect', { class: 'flaeche', x: m.x, y: m.y, width: m.b, height: m.h, rx: 13 }, g);
    // Ist eine Zeile zu breit (die Schrift für Code ist nicht auf jedem Rechner gleich breit), werden alle kleiner: Eine einzelne kleinere Zeile stünde nicht mehr unter ihrer Einrückung
    const zeilen = f.zeilen.map(zeile => {
      if (!zeile.trim()) return null; const t = el('text', { class: 'code', 'font-size': 40 }, g); t.style.clipPath = 'inset(-40% 110% -40% -10%)';
      for (let rest = zeile; rest;) { const [r1, art] = farben.map(([r, a]) => [r.exec(rest), a]).find(q => q[0]), s = el('tspan', {}, t); s.textContent = r1[0]; const kl = art || (worte.has(r1[0]) ? 'blau' : ''); if (kl) s.setAttribute('class', 'c-' + kl); rest = rest.slice(r1[0].length); } return t;
    }), cg = Math.min(gr, (m.b - 2.8 * gr) / Math.max(...zeilen.map(t => t ? breit(t) : 0), .1));
    for (const [i, zeile] of f.zeilen.entries()) {
      const y = m.y + .55 * gr + (i + .5) * zh, zahl = f.nummern ? f.nummern[i] : i + 1, nr = schrift(g, zahl ? String(zahl) : '', 'code matt'); stelleText(nr, m.x + 1.5 * gr, y, gr * .8, 'end'); nr.style.clipPath = 'none';
      if (zahl) merke(g, `z${zahl}`, m.x + 4, y - zh / 2 + 1, m.x + m.b - 4, y + zh / 2 - 1); else { const vor = g.stellen[`z${Math.max(...f.nummern.slice(0, i))}`]; if (vor) vor.u = y + zh / 2 - 1; }
      const t = zeilen[i]; if (!t) continue; stelleText(t, m.x + 2.3 * gr, y, cg, 'start'); await schreibe(t, still, eile(zeile.trim().length, 7, 60, 260));
    }
  },
  async skizze(g, f, still) {
    const m = masse(f, g, 34), gr = m.gr, oben = await ueberschrift(g, f, m, still), [bx, by, bb, bh] = f.box, rx = f.rand * gr, ry = f.rand * .7 * gr, mal = Math.min((m.b - 2 * rx) / bb, (m.y + m.h - oben - 2 * ry) / bh);
    const x0 = m.x + (m.b - bb * mal) / 2, y0 = oben + (m.y + m.h - oben - bh * mal) / 2, P = ([x, y]) => [x0 + (x - bx) * mal, y0 + (y - by) * mal], S = p => p.map(v => v.toFixed(1)).join(','), hin = [], woerter = [], flaechen = [], spitzen = [];
    const linie = (a, b) => { const n = Math.max(2, Math.hypot(b[0] - a[0], b[1] - a[1]) / 9); for (let i = 0; i <= n; i++) hin.push([a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]); };
    const grund = (c, d) => { const p = el('path', { class: 'grund', d }, c); if (!ruhig && !still()) p.animate([{ opacity: 0 }, {}], { duration: 300 }); };
    const zeigt = t => /^(pfeil|punkt)$/.test(t.art), ruhigeTeile = !klassisch() && f.teile.some(t => !t.farbe && zeigt(t)) && f.teile.some(t => !zeigt(t) && t.art !== 'text');  // ohne Farben von Claude: mint ist, was zeigt oder wandert, das Übrige ist still gezeichnet
    for (const t of f.teile) {
      const c = el('g', { class: 'f-' + (t.farbe || f.farbe || (ruhigeTeile && !zeigt(t) ? 'umriss' : 'mint')) }, g), p = t.punkte.map(P), a = p[0], b = p.at(-1), r = t.r * mal, von = hin.length; let mitte = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], innen = 0;
      const strich = async (d, dauer) => { for (const s of await ziehe(c, d, still, dauer)) if (t.gestrichelt) { s.classList.add('gestrichelt'); s.style.strokeDasharray = ''; } };
      if (t.art === 'text') { woerter.push({ t, c, frei: true, orte: [a], anker: [a] }); continue; }
      if (t.art === 'punkt') { for (const q of p) { el('circle', { class: 'scheibe', cx: q[0], cy: q[1], r: .24 * gr }, c); hin.push(q); fuehre(...q, still); await ablauf(60, still, () => {}); } mitte = a; }
      if (t.art === 'linie' || t.art === 'pfeil') {
        await strich(p.length > 3 ? glatt(p) : 'M' + p.map(S).join('L'), 170);
        if (p.length > 3) { const w = c.querySelector('path'), l = w.getTotalLength(); for (let d = 0; d <= l; d += 9) { const q = w.getPointAtLength(d); hin.push([q.x, q.y]); } } else p.slice(1).forEach((q, i) => linie(p[i], q));
        if (t.art === 'pfeil') { const v = p.at(-2); const w = Math.atan2(b[1] - v[1], b[0] - v[0]); await ziehe(c, spitzeVon(...b, w, .62 * gr), still, 50); for (const q of [-.48, 0, .48]) for (const z of q ? [.3, .62] : [0, .1, .2]) spitzen.push([b[0] - Math.cos(w + q) * z * gr, b[1] - Math.sin(w + q) * z * gr]); }
        if (p.length > 2) mitte = p[Math.floor(p.length / 2)];
      }
      if (t.art === 'bogen') { const q = p[1], k = [2 * q[0] - (a[0] + b[0]) / 2, 2 * q[1] - (a[1] + b[1]) / 2]; await strich(`M${S(a)}Q${S(k)} ${S(b)}`, 170); for (let i = 0; i <= 14; i++) { const u = i / 14; hin.push([(1 - u) ** 2 * a[0] + 2 * u * (1 - u) * k[0] + u * u * b[0], (1 - u) ** 2 * a[1] + 2 * u * (1 - u) * k[1] + u * u * b[1]]); } mitte = q; }
      if (t.art === 'kreis') { const n = 40, k = []; for (let i = 0; i <= n + 2; i++) { const w = -1.6 + i / n * Math.PI * 2; const ex = Math.cos(w) * r, ey = Math.sin(w) * t.r2 * mal, dw = t.winkel * Math.PI / 180; k.push([a[0] + ex * Math.cos(dw) - ey * Math.sin(dw), a[1] + ex * Math.sin(dw) + ey * Math.cos(dw)]); } if (t.gefuellt) grund(c, glatt(k)); await strich(glatt(k), 220); hin.push(...k); mitte = a; innen = Math.min(r, t.r2 * mal) * 1.5; }
      if (t.art === 'rechteck' || t.art === 'vieleck') {
        const e = t.art === 'vieleck' ? p : [a, [b[0], a[1]], b, [a[0], b[1]]], d = 'M' + e.map(S).join('L') + 'Z'; if (t.gefuellt) grund(c, d); await strich(d, 240); e.forEach((q, i) => linie(q, e[(i + 1) % e.length]));
        mitte = [e.reduce((s, q) => s + q[0], 0) / e.length, e.reduce((s, q) => s + q[1], 0) / e.length]; const xs = e.map(q => q[0]), ys = e.map(q => q[1]); innen = (Math.max(...xs) - Math.min(...xs)) * (t.art === 'vieleck' && e.length === 3 ? .5 : .84); const kasten = { l: Math.min(...xs), o: Math.min(...ys), r: Math.max(...xs), u: Math.max(...ys), eckig: t.art === 'rechteck' }; flaechen.push(kasten);
        if (t.text) woerter.push({ t, c, innen, mitte, kasten, von, bis: hin.length, drin: ([x, y]) => x > kasten.l + 2 && x < kasten.r - 2 && y > kasten.o + 2 && y < kasten.u - 2, anker: [mitte], orte: [mitte, [(Math.min(...xs) + Math.max(...xs)) / 2, Math.min(...ys)], [(Math.min(...xs) + Math.max(...xs)) / 2, Math.max(...ys)], [Math.min(...xs), mitte[1]], [Math.max(...xs), mitte[1]]] }); continue;
      }
      if (t.text) woerter.push({ t, c, innen, mitte, von, bis: hin.length, drin: t.art === 'kreis' && (([x, y]) => { const w = t.winkel * Math.PI / 180, dx = x - a[0], dy = y - a[1]; return Math.hypot((dx * Math.cos(w) + dy * Math.sin(w)) / r, (dy * Math.cos(w) - dx * Math.sin(w)) / (t.r2 * mal)) < .97; }), anker: t.art === 'punkt' ? [a] : t.art === 'kreis' ? [a, ...hin.slice(von)] : mittleres(hin.slice(von), mitte), orte: t.art === 'kreis' ? [a, [a[0], a[1] - r], [a[0], a[1] + r], [a[0] + r, a[1]], [a[0] - r, a[1]]] : [mitte, [mitte[0] * .5 + b[0] * .5, mitte[1] * .5 + b[1] * .5], [mitte[0] * .5 + a[0] * .5, mitte[1] * .5 + a[1] * .5]] });
    }
    hin.push(...spitzen); await beschrifte(woerter, hin, flaechen, m, oben, gr, still);
  },
  async matrixprodukt(g, f, still) {
    g.stellen = {};
    // Zeile mal Spalte zum Zusehen: Die Zeile von A und die Spalte von B leuchten, darunter steht die Rechnung, das Ergebnis fliegt an seinen Platz
    const box = feld(f), txt = v => String(+Number(v).toPrecision(6)).replace('-', '−'), M = [f.a, f.b, f.c].map(m => m.map(z => z.map(txt))), marken = el('g', {}, g);
    const T = M.map(m => m.map(z => z.map(w => schrift(g, w)))), luft = .95, rand = .62;
    const sp = T.map(m => m[0].map((_, j) => Math.max(.55, ...m.map(z => breit(z[j]))))), mb = sp.map(s => 2 * rand + s.reduce((a, b) => a + b, 0) + luft * (s.length - 1)), nz = Math.max(f.a.length, f.b.length);
    const gr = klemme(Math.min((box.r - box.l) / (mb[0] + mb[1] + mb[2] + 2.6), (box.u - box.o) / (nz * 1.5 + 2.4 + (f.text ? .9 : 0))), 9, f.frei ? 400 : 42 * gross()), kopf = f.text ? .9 * gr : 0;
    let l = (box.l + box.r) / 2 - (mb[0] + mb[1] + mb[2] + 2.6) * gr / 2; const my = box.o + kopf + (box.u - box.o - kopf - 2 * gr) / 2, unten = box.u - .95 * gr;
    if (f.text) { const t = schrift(g, f.text, 'klein'); stelleText(t, l, box.o + .33 * gr, .66 * gr, 'start', box.r - l); await schreibe(t, still, 260); }
    const ort = T.map((m, q) => { const links = l; let x = l + rand * gr; const xs = sp[q].map(b => { const c = x + b * gr / 2; x += (b + luft) * gr; return c; }); l += (mb[q] + 1.3) * gr; return { l: links, r: links + mb[q] * gr, xs, y: i => my + (i - (m.length - 1) / 2) * 1.5 * gr, h: (m.length * 1.5 + .25) * gr }; });
    const klammer = async p => { const k = .26 * gr, o = my - p.h / 2, u = my + p.h / 2; await ziehe(g, `M${p.l + k},${o}L${p.l + 1},${o + 1}L${p.l},${u - 1}L${p.l + k + 1},${u}`, still, 130, 'fein'); await ziehe(g, `M${p.r - k},${o}L${p.r - 1},${o + 1}L${p.r},${u - 1}L${p.r - k - 1},${u}`, still, 130, 'fein'); };
    const zeichen = async (z, q) => { const t = schrift(g, z); stelleText(t, ort[q].r + .65 * gr, my, gr); await schreibe(t, still, 70); };
    for (const q of [0, 1]) { for (const [i, z] of T[q].entries()) for (const [j, t] of z.entries()) { stelleText(t, ort[q].xs[j], ort[q].y(i), gr); await schreibe(t, still, 38); } await klammer(ort[q]); await zeichen(q ? '=' : '·', q); }
    await klammer(ort[2]);
    const marke = k => el('rect', { class: 'marke ' + k, rx: .3 * gr, opacity: 0 }, marken), mz = marke(''), ms = marke('blau'), me = marke('mint');
    const lege = (r, v) => { for (const [k, x] of Object.entries(v)) r.setAttribute(k, x); }, zwischen = (a, b, e) => Object.fromEntries(Object.keys(b).map(k => [k, a ? a[k] + (b[k] - a[k]) * e : b[k]]));
    const n = f.c.length * f.c[0].length, dauer = klemme(6400 / n, 420, 1500); let vor = null, nr = 0;
    for (let i = 0; i < f.c.length; i++) for (let j = 0; j < f.c[0].length; j++, nr++) {
      const zeit = dauer * (nr === 0 && n > 2 ? 1.5 : 1), breite = (q, k) => sp[q][k] * gr + .5 * gr;
      const zf = { x: ort[0].l + .34 * gr, y: ort[0].y(i) - .66 * gr, width: ort[0].r - ort[0].l - .68 * gr, height: 1.32 * gr };
      const sf = { x: ort[1].xs[j] - breite(1, j) / 2, y: ort[1].y(0) - .66 * gr, width: breite(1, j), height: ort[1].y(f.b.length - 1) - ort[1].y(0) + 1.32 * gr };
      const ef = { x: ort[2].xs[j] - breite(2, j) / 2, y: ort[2].y(i) - .66 * gr, width: breite(2, j), height: 1.32 * gr };
      for (const r of [mz, ms, me]) r.setAttribute('opacity', 1);
      const alt = vor; vor = [zf, sf, ef];
      await ablauf(alt ? zeit * .2 : 1, still, t => { const e = 1 - (1 - t) ** 3; lege(mz, zwischen(alt && alt[0], zf, e)); lege(ms, zwischen(alt && alt[1], sf, e)); lege(me, zwischen(alt && alt[2], ef, e)); });
      const r = el('text', { 'font-size': 40 }, g), dazu = (s, k = '') => { const q = el('tspan', { class: k }, r); q.textContent = s; };
      f.b.forEach((_, k) => { if (k) dazu(' + '); dazu(M[0][i][k], 't-gelb'); dazu(' · '); dazu(M[1][k][j].startsWith('−') ? `(${M[1][k][j]})` : M[1][k][j], 't-blau'); }); dazu(' = '); dazu(M[2][i][j], 't-mint');
      const rg = Math.min(gr * .82, (box.r - box.l) / breit(r)), rb = breit(r) * rg, bw = breit(T[2][i][j]) * rg, start = [(box.l + box.r) / 2 + rb / 2 - bw / 2, unten];
      stelleText(r, (box.l + box.r) / 2, unten, rg); r.style.clipPath = 'inset(-40% 110% -40% -10%)'; await schreibe(r, still, zeit * .36);
      const t = T[2][i][j]; t.classList.add('t-mint'); t.style.clipPath = 'none';
      await ablauf(zeit * .3, still, p => {  // im Bogen an seinen Platz
        const e = p < .5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2, x = start[0] + (ort[2].xs[j] - start[0]) * e, y = start[1] + (ort[2].y(i) - start[1]) * e - Math.sin(e * Math.PI) * gr * .7;
        stelleText(t, x, y, rg + (gr - rg) * e); if (!still()) fliege(x + 40, y + 40);
      });
      await ablauf(zeit * .14, still, () => {});
      if (nr < n - 1) r.remove();
    }
    for (const r of [mz, ms, me]) { r.style.transition = 'opacity .3s'; r.style.opacity = 0; }
  },
  async graph(g, f, still) {
    const box = feld(f), marken = f.marken || [], [mb, mh] = f.m || [24, 16.5], k = f.gr ? f.gr / devicePixelRatio / 20 : klemme(Math.min((box.r - box.l) / mb, (box.u - box.o) / mh) / 20, f.frei ? .5 : 1, 2.4 * gross()), gl = 16 * k, gz = 14 * k; g.stellen = {};
    if (f.lineal) return lineal(g, f, still, box, k);
    // -- Bereich: Die Kurve füllt ihr Feld. Null gehört dazu, wenn sie nicht weit weg ist
    const alle = [...f.kurven.flatMap(q => q.stuecke.flat()), ...marken.map(m => [m.x, m.y])], lose = f.kurven.some(q => q.punkte && !q.linie), spanne = i => { const v = alle.map(p => p[i]); let a = Math.min(...v), b = Math.max(...v); if (b - a < Math.abs(b) * 1e-6 + 1e-9) { a -= .5; b += .5; } return [a, b]; };
    let [x0, x1] = spanne(0), [y0, y1] = spanne(1); if (y0 > 0 && y0 < .5 * y1) y0 = 0; else if (y1 < 0 && y1 > .5 * y0) y1 = 0; else if (y0) y0 -= .06 * (y1 - y0); if (y1 && y0 < 0) y1 += .04 * (y1 - y0); if (lose) { const d = .03 * (x1 - x0); if (x0) x0 -= d; x1 += d; y1 += .05 * (y1 - y0); }
    const ux = klemme(0, y0, y1), uy = klemme(0, x0, x1), amRand = uy - x0 < .04 * (x1 - x0), amBoden = ux - y0 < .04 * (y1 - y0);
    // -- Welche Werte an die Achsen kommen: die der Marken, sonst ein paar runde
    const zahl = v => { const t = String(+(+v).toPrecision(4)).replace('-', '−'); return /^−?\d{5,}/.test(t) ? t.replace(/\B(?=(\d{3})+(?!\d))/g, '’') : t; }, nennt = (t, v) => (String(t).replace(/(\d)[’'](?=\d{3})/g, '$1').replace(/−/g, '-').match(/-?\d+(?:[.,]\d+)?/g) || []).some(q => Math.abs(+q.replace(',', '.') - v) <= .06 * Math.abs(v) + 1e-9);
    const rund = (a, b, n) => { const d = (b - a) / n, p = 10 ** Math.floor(Math.log10(d)), q = d / p, s = p * (q < 1.5 ? 1 : q < 3.5 ? 2 : q < 7.5 ? 5 : 10), aus = []; for (let i = Math.ceil(a / s - 1e-9); i * s <= b + 1e-9 * s && aus.length < 9; i++) aus.push(+(i * s).toPrecision(12)); return aus; };
    const worte = marken.map(m => { const q = /^\s*(-?[\d.,’]+)\s*[:=]\s*(\S.*)$/.exec(m.text || ''); return q && nennt(q[1], m.x) ? q[2] : m.text || ''; }), dx = x1 - x0;  // "50: 12 m": Die 50 steht schon an der Achse
    let xs = [...new Set(marken.filter((m, i) => !(Math.abs(m.y - ux) < 1e-9 && nennt(worte[i], m.x))).map(m => m.x))].sort((a, b) => a - b); const vieleX = marken.length > 0;
    if (vieleX) { const runde = rund(x0, x1, 4), ist = v => runde.some(q => Math.abs(q - v) < 1e-6 * dx); if (!marken.some(m => m.x > x1 - .14 * dx) && ist(x1)) xs.push(+x1.toPrecision(6)); if (Math.abs(x0) > 1e-9 && !marken.some(m => m.x < x0 + .14 * dx) && !lose && ist(x0)) xs.unshift(+x0.toPrecision(6)); } else xs = rund(x0, x1, klemme((box.r - box.l) / (95 * k), 2, 6)).filter(v => v !== uy || amRand);
    const ys = marken.length ? [...new Set(marken.filter((m, i) => Math.abs(m.y - ux) > 1e-9 && !nennt(worte[i], m.y)).map(m => m.y))].slice(0, 4) : rund(y0, y1, amRand ? klemme((box.u - box.o) / (90 * k), 2, 5) : 2).filter(v => v !== ux);
    // -- Ränder: gerade so viel, wie die Zahlen brauchen
    const lang = (t, gr) => String(t).length * .56 * gr, einheit = f.x_name && f.x_name.length <= 8 && xs.length ? f.x_name : '', unten2 = f.x_name && !einheit, kopf = f.text ? (f.haupt ? 34 : 24) * k : 0, namY = f.y_name ? 21 * k : 0;
    const flach = marken.some(m => m.text && m.y > y1 - .1 * (y1 - y0)) && box.u - box.o < .62 * (box.r - box.l);  // dann steht der Name des höchsten Punkts über ihm
    const l = box.l + (amRand && ys.length ? Math.max(...ys.map(v => lang(zahl(v), gz))) + .7 * gz : 2), o = box.o + kopf + namY + (flach ? 23 : 7) * k, u = box.u - (amBoden ? (unten2 ? 3.1 : 1.85) * gz : 6 * k), letzte = xs.at(-1), nachRechts = letzte === undefined ? 0 : lang(zahl(letzte), gz) / 2 + (einheit ? lang(einheit, gz) + .35 * gz : 0);
    let r = box.r - 7 * k; if (letzte !== undefined) r = Math.min(r, l + Math.max((box.r - l - nachRechts) / Math.max((letzte - x0) / dx, .2), .7 * (r - l)));
    const X = x => l + (x - x0) / dx * (r - l), Y = y => u - (y - y0) / (y1 - y0) * (u - o), ax = Y(ux), ay = X(uy);
    if (f.text) { const t = schrift(g, f.text, f.haupt ? 'titel' : 'klein'), gr = f.haupt ? 24 * k : gz * 1.04; stelleText(t, box.l, box.o + (f.haupt ? 13 : 8) * k, gr, 'start', box.r - box.l); await schreibe(t, still, 220); }
    if (f.y_name) { const t = schrift(g, f.y_name, 'klein'); stelleText(t, amRand ? box.l : klemme(ay - lang(f.y_name, gz) / 2, box.l, box.r), box.o + kopf + 8 * k, gz, 'start', box.r - box.l); await schreibe(t, still, 90); }
    const unter = el('g', {}, g), linie = [], vergeben = [], frei = (x, y, b, h) => !vergeben.some(v => Math.abs(v[0] - x) < (v[2] + b) / 2 + 4 && Math.abs(v[1] - y) < (v[3] + h) / 2);
    await ziehe(unter, `M${ay},${o - 5 * k}V${amBoden ? ax : u}`, still, 180, 'achse'); await ziehe(unter, `M${l},${ax}H${Math.min(r + 12 * k, box.r)}`, still, 200, 'achse');
    if (!marken.length) for (const v of ys) el('path', { class: 'haar', d: `M${l},${Y(v)}H${r}` }, unter);
    // -- Kurven: Die erste ist der Gedanke, sie ist mint. Was daneben zum Vergleich steht, tritt zurück, ausser Claude gab ihm eine Farbe
    const linien = f.kurven.map(q => q.stuecke.map(s => s.map(([x, y]) => [X(x), Y(y)]))), alleP = linien.flat(2), klassen = f.kurven.map((q, i) => q.farbe || (i === 0 ? f.farbe || 'mint' : klassisch() ? ['mint', 'gelb', 'blau', 'rot'][i % 4] : i === 3 ? 'gelb' : 'neben')), warum = el('g', {}, g);
    for (const [i, q] of f.kurven.entries()) {
      const c = el('g', { class: 'f-' + klassen[i] }, g), p = linien[i], punkte = p.flat();
      if (q.flaeche) for (const s of p) { const a = el('path', { class: 'grund kraeftig', d: `${s.length > 2 ? glatt(s) : `M${s[0]}L${s[1]}`}L${s.at(-1)[0]},${ax}L${s[0][0]},${ax}Z` }, c); if (!ruhig && !still()) a.animate([{ opacity: 0 }, { opacity: 0, offset: .5 }, {}], { duration: 1100 }); }
      if (q.linie) for (const s of p) await ziehe(c, s.length > 2 && !q.punkte ? glatt(s) : 'M' + s.join('L'), still, 650 * s.length / punkte.length, i === 2 && klassen[i] === 'neben' ? 'gestrichelt' : '');
      if (q.punkte) for (const [x, y] of punkte) { const e = aufLinie(c, x, y, (punkte.length > 40 ? 2.6 : punkte.length > 8 ? 3.6 : 4.8) * k); if (punkte.length > 8) e.setAttribute('class', 'scheibe'); fuehre(x, y, still); await ablauf(klemme(500 / punkte.length, 8, 60), still, () => {}); }
      linie.push(c);
    }
    // -- Marken: ein Punkt auf der Linie, sein Name daneben, ein feines Lot zur Achse und dort sein Wert
    const punkteAuf = marken.map(m => [X(m.x), Y(m.y)]), zahlen = el('g', {}, g), obenAuf = el('g', {}, g), steigt = ([x, y]) => { const nah = alleP.filter(p => Math.abs(p[0] - x) < .12 * (r - l) && Math.abs(p[1] - y) < .3 * (u - o)); if (nah.length < 2) return 0; const a = nah.reduce((q, p) => p[0] < q[0] ? p : q), b = nah.reduce((q, p) => p[0] > q[0] ? p : q); return Math.sign(a[1] - b[1]); };
    // Alle Namen zusammen, bevor der erste dasteht: Jeder will nah an seinen Punkt oder seine Linie, keiner über eine Linie, und keiner so dicht zu einem anderen, dass man beide für einen hält oder ihn zur falschen Linie zählt
    const dicht = linien.map((p, i) => f.kurven[i].linie ? p.flatMap(q => q.flatMap(([a, c], n) => { const [d, e] = q[n + 1] || [a, c], teile = Math.max(1, Math.ceil(Math.hypot(d - a, e - c) / (8 * k))); return Array.from({ length: teile }, (_, j) => [a + (d - a) * j / teile, c + (e - c) * j / teile]); })) : p.flat()).map(p => Float64Array.from(p.flat()));
    const lote = [...punkteAuf.filter(([, y]) => Math.abs(y - ax) > 8 * k).map(([x, y]) => [x, Math.min(y, ax), x, Math.max(y, ax)]), ...marken.flatMap((m, i) => ys.includes(m.y) && Math.abs(punkteAuf[i][0] - ay) > 8 * k ? [[Math.min(punkteAuf[i][0], ay), punkteAuf[i][1], Math.max(punkteAuf[i][0], ay), punkteAuf[i][1]]] : [])];
    const zahlenOrte = [...xs.map(v => [klemme(X(v), box.l, box.r), ax + (amBoden || ax + 1.5 * gz < box.u ? 1.05 : -.95) * gz, lang(zahl(v), gz) + (v === letzte && einheit ? 2 * lang(einheit, gz) : 0), gz]), ...ys.map(v => [ay - .6 * gz - lang(zahl(v), gz) / 2, Y(v), lang(zahl(v), gz), gz])];
    const namen = [], abstandZu = (o, [x, y]) => Math.hypot(Math.max(Math.abs(x - o.x) - o.b / 2, 0), Math.max(Math.abs(y - o.y) - o.h / 2, 0));
    const linienBei = o => {  // [wie viele Stellen einer Linie unter dem Namen liegen, wie weit es zu jeder Linie ist]: beim Ziehen an der Ecke tausendfach gefragt, darum so schlicht
      let drauf = 0; const weit = dicht.map(p => { let m = 1e12; for (let j = 0; j < p.length; j += 2) { const dx = Math.max(Math.abs(p[j] - o.x) - o.b / 2, 0), dy = Math.max(Math.abs(p[j + 1] - o.y) - o.h / 2, 0), q = dx * dx + dy * dy; if (q < m) m = q; if (dx < 3 && dy < 1) drauf++; } return Math.sqrt(m); }); return [drauf, weit];
    };
    const name = (t, gr, h, orte, lagen, meine, linie3, vorn = 0) => {  // vorn: so viel Platz davor für ein Stück seiner Linie. orte: Anker, lagen: Richtungen, beide in der Reihenfolge der Vorliebe
      const b = breit(t) * gr + vorn, q = { t, gr, b, h, vorn, wahl: [] }; let wenig = Infinity;
      for (const [n, [px, py]] of orte.entries()) for (const weit of [1, 1.6, 2.3, 3.2]) for (const [m, [dx, dy]] of lagen.entries()) {
        const wx = px + dx * (b / 2 + .62 * h * weit), wy = py + dy * h * .95 * weit, o = { x: klemme(wx, box.l + b / 2, Math.max(box.r - b / 2, box.l + b / 2)), y: klemme(wy, box.o + kopf + namY + h / 2, box.u - h / 2), b, h };
        const quert = (l, o2, r2, u2) => r2 > o.x - b / 2 - 2 && l < o.x + b / 2 + 2 && u2 > o.y - h * .45 && o2 < o.y + h * .45;
        let preis = n * .8 + m * .12 + (weit - 1) * 2.5 + Math.hypot(o.x - wx, o.y - wy) / gr * .5 + 5 * lote.filter(l => quert(...l)).length + (Math.abs(o.y - ax) < h * .7 ? 9 : 0) + (amBoden && o.y > ax ? 25 : 0) + (Math.abs(o.x - ay) < b / 2 + 4 ? 9 : 0)
          + 25 * punkteAuf.filter(p => abstandZu(o, p) < 5 * k).length + 40 * zahlenOrte.filter(v => Math.abs(v[0] - o.x) < (v[2] + b) / 2 + 3 && Math.abs(v[1] - o.y) < (v[3] + h) / 2).length;
        if (preis > wenig + 45) continue; const [drauf, wie] = linienBei(o), eigen = meine ? abstandZu(o, meine) : wie[linie3], fremd = Math.min(...meine ? punkteAuf.filter(p => p !== meine).map(p => abstandZu(o, p)) : wie.filter((_, i) => i !== linie3), 1e9), unklar = fremd < eigen * 1.15 + 2 * k;
        preis += 6 * drauf + (!meine && Math.min(eigen, fremd) < 3 * k ? 4 : 0) + 6 * Math.max(0, eigen / h - .9) + (vorn ? 0 : unklar ? 22 : fremd < eigen * 1.8 ? 5 : 0); wenig = Math.min(wenig, preis); q.wahl.push({ ...o, unklar, preis });
      }
      q.wahl = q.wahl.sort((a, b) => a.preis - b.preis).slice(0, 36); namen.push(q); return q;
    };
    const zuNah = (a, c) => { const dx = Math.abs(a.x - c.x) - (a.b + c.b) / 2, dy = Math.abs(a.y - c.y) - (a.h + c.h) / 2; return dx < 3 && dy < 0 ? 40 : dx < 0 && dy < .45 * a.h || dy < -.4 * a.h && dx < 1.1 * a.h ? 8 : 0; };
    const verteile = () => { let gut = null; for (const reihe2 of [namen, [...namen].reverse()]) {  // erst einer nach dem anderen, dann weicht aus, wer besser stehen könnte; einmal von vorn, einmal von hinten
      const ort = new Map(), preis = (q, w) => { let s = w.preis; for (const [v, o] of ort) if (v !== q) s += zuNah(w, o); return s; }, beste = q => q.wahl.reduce((a, w) => { const p = preis(q, w); return p < a.p - 1e-9 ? { p, w } : a; }, { p: Infinity, w: q.wahl[0] }).w;
      for (const q of reihe2) ort.set(q, beste(q)); for (let i = 0, anders = true; i < 6 && anders; i++) { anders = false; for (const q of reihe2) { const w = beste(q); if (w !== ort.get(q)) { ort.set(q, w); anders = true; } } }
      const summe = namen.reduce((s, q) => s + preis(q, ort.get(q)), 0); if (!gut || summe < gut.summe - 1e-9) gut = { summe, ort };
    } for (const [q, o] of gut.ort) q.ort = o; };
    const achsenzahl = async v => {  // unter der Achse, die letzte mit ihrer Einheit
      const t = zahl(v), b = lang(t, gz), x = klemme(X(v), box.l + b / 2, box.r - b / 2), hinab = amBoden || ax + 1.5 * gz < box.u, y = ax + (hinab ? 1.05 : -.95) * gz, mit = v === letzte && einheit && x + b / 2 + .35 * gz + lang(einheit, gz) < box.r + .8 * gz; if (!frei(x, y, b * .9, gz) || (!amRand && Math.abs(x - ay) < b / 2 + 3)) return; vergeben.push([x, y, b, gz]);
      const e = schrift(zahlen, t, 'klein hof'); stelleText(e, x, y, gz); const teile = [e]; if (mit) { const q = schrift(zahlen, einheit, 'klein'), eb = breit(q) * gz, ex = x + e.getComputedTextLength() / 2 + .3 * gz; stelleText(q, ex, y, gz, 'start'); vergeben.push([ex + eb / 2, y, eb, gz]); teile.push(q); } await schreibeAlle(teile, still, 60);
    };
    const markenNamen = marken.map((m, i) => { if (!worte[i]) return null; const s = steigt(punkteAuf[i]); return name(schrift(obenAuf, worte[i], 'hof fest'), gl, 1.15 * gl, [punkteAuf[i]], s > 0 ? [[-.3, -1.15], [-1, -.75], [-1, 0], [1, .8], [1, 0], [0, 1.2], [1, -.8]] : s < 0 ? [[.3, -1.15], [1, -.75], [1, 0], [-1, .8], [-1, 0], [0, 1.2], [-1, -.8]] : [[0, -1.2], [0, 1.2], [-1, -.7], [1, -.7], [1, .8], [-1, .8]], punkteAuf[i]); });
    const texte = f.kurven.map((q, i) => q.text ? schrift(el('g', { class: linie[i].getAttribute('class') }, obenAuf), q.text, 'bunt hof fest') : null), linienName = (t, i, vorn) => { if (!t) return null; const punkte = linien[i].flat(), gr = klassen[i] === 'neben' ? gz * 1.04 : gl; return name(t, gr, 1.2 * gr, [.97, .86, .74, .6, .45, .3, .16, .04].map(z => punkte[Math.round((punkte.length - 1) * z)]), [[-1, -.1], [-1, -1], [1, -1], [1, .9], [-1, .9], [0, -1.3], [0, 1.3]], null, i, vorn); };
    const linienNamen = texte.map((t, i) => linienName(t, i, 0)); if (namen.length) verteile();
    // Steht einer näher bei einer fremden Linie als bei seiner, weil dort alle zusammenlaufen, und seine Farbe verrät ihn nicht: Dann steht ein Stück seiner Linie davor, ganz oder gestrichelt
    for (let runde = 0; runde < 3; runde++) { const unklar = linienNamen.map((q, i) => q && !q.vorn && q.ort.unklar && klassen[i] === 'neben' ? i : -1).filter(i => i >= 0); if (!unklar.length) break; for (const i of unklar) { namen.splice(namen.indexOf(linienNamen[i]), 1); linienNamen[i] = linienName(linienNamen[i].t, i, 31); } verteile(); }
    for (const { ort: o } of namen) vergeben.push([o.x, o.y, o.b, o.h]);
    if (einheit && letzte !== undefined) await achsenzahl(letzte);
    for (const [i, m] of marken.entries()) {
      const [x, y] = punkteAuf[i], nah = linien.map((p, n) => [Math.min(...p.flat().map(([a, b]) => Math.hypot(a - x, b - y))), n]).sort((a, b) => a[0] - b[0])[0], c = el('g', { class: 'f-' + (nah && nah[0] < 14 * k && klassen[nah[1]] !== 'neben' ? klassen[nah[1]] : 'mint') }, obenAuf); merke(g, `m${i + 1}`, x - 9 * k, y - 9 * k, x + 9 * k, y + 9 * k);
      if (Math.abs(y - ax) > 8 * k) await ziehe(unter, `M${x},${y}V${ax}`, still, 60, 'lot'); if (ys.includes(m.y) && Math.abs(x - ay) > 8 * k) await ziehe(unter, `M${x},${y}H${ay}`, still, 60, 'lot');
      aufLinie(c, x, y, 5.5 * k); if (!still()) fliege(x + 40, y + 40); if (xs.includes(m.x)) await achsenzahl(m.x);
      if (markenNamen[i]) { const { t, ort } = markenNamen[i]; obenAuf.append(t); stelleText(t, ort.x, ort.y, gl, 'middle', box.r - box.l); await schreibe(t, still, 160); }
    }
    for (const v of xs) if (!marken.some(m => m.x === v) && v !== letzte || v === letzte && !einheit) await achsenzahl(v);
    for (const v of ys) { const t = zahl(v), b = lang(t, gz), y = Y(v), seiten = [ay - b - .7 * gz > box.l - 2, false], ort = q => q ? ay - .6 * gz - b / 2 : ay + .6 * gz + b / 2, links = seiten.find(q => !punkteAuf.some(p => abstandZu({ x: ort(q), y, b, h: gz }, p) < 7 * k)), x = ort(links); if (links === undefined || !frei(x, y, b, gz)) continue;  // nie auf einem der Punkte
      vergeben.push([x, y, b, gz]); const e = schrift(zahlen, t, 'klein hof'); stelleText(e, links ? ay - .6 * gz : ay + .6 * gz, y, gz, links ? 'end' : 'start'); await schreibe(e, still, 50); }
    if (unten2) { const t = schrift(zahlen, f.x_name, 'klein'), b = lang(f.x_name, gz), y = amBoden ? ax + 2.35 * gz : box.u - .6 * gz; stelleText(t, Math.min(box.r, r + 12 * k), y, gz, 'end', (r - l) * .8); vergeben.push([box.r - b / 2, y, b, gz]); await schreibe(t, still, 90); }
    for (const [i, q] of linienNamen.entries()) if (q) {
      const c = q.t.parentNode; obenAuf.append(c); if (q.vorn) { const d = `M${q.ort.x - q.b / 2},${q.ort.y}h23`; el('path', { class: 'hof', d, fill: 'none' }, c); el('path', { class: 's muster' + (i === 2 ? ' gestrichelt' : ''), d }, c); }
      stelleText(q.t, q.ort.x + q.vorn / 2, q.ort.y, q.gr); await schreibe(q.t, still, 160);
    }
    await quadrate(warum, f, still, { marken, worte, X, Y, l, o, r, u, k, gz, alleP, vergeben, y0 });
  },
};
// Steht eine Linie für einen Weg, der sich nicht zur Kurve aufrichten kann, weil der Platz fehlt: Sie liegt flach, und jede Marke sitzt so weit rechts, wie ihr Wert gross ist
async function lineal(g, f, still, box, k) {
  const gl = 16 * k, gz = 14 * k, farbe = f.kurven[0].farbe || f.farbe || 'mint', marken = f.marken.map((m, i) => ({ ...m, nr: i + 1 })).sort((a, b) => a.y - b.y), v = [...f.kurven[0].stuecke.flat().map(p => p[1]), ...marken.map(m => m.y)], a = Math.min(0, ...v), b = Math.max(...v), kopf = f.text ? (f.haupt ? 34 : 24) * k : 0;
  if (f.text) { const t = schrift(g, f.text, f.haupt ? 'titel' : 'klein'); stelleText(t, box.l, box.o + (f.haupt ? 13 : 8) * k, f.haupt ? 24 * k : gz * 1.04, 'start', box.r - box.l); await schreibe(t, still, 200); }
  const y = Math.min(box.o + kopf + 34 * k + Math.max(box.u - box.o - kopf - 92 * k, 0) * .6, box.u - 1.9 * gz), l = box.l + 1, r = box.r - 8 * k, X = w => l + (w - a) / (b - a || 1) * (r - l), c = el('g', { class: 'f-' + farbe }, g), letzte = marken.at(-1), einheit = f.x_name && f.x_name.length <= 8 ? ' ' + f.x_name : '';
  await ziehe(c, `M${l},${y}H${r}`, still, 420);
  for (const m of marken) {
    const x = X(m.y), rechts = m === letzte && x > box.r - 60 * k, wort = (/^\s*-?[\d.,’]+\s*[:=]\s*(\S.*)$/.exec(m.text) || [0, m.text])[1], w = String(+(+m.x).toPrecision(4)); merke(g, `m${m.nr}`, x - 9 * k, y - 9 * k, x + 9 * k, y + 9 * k); aufLinie(c, x, y, 5.5 * k); fuehre(x, y, still);
    const t = schrift(g, wort, 'fest'), n = schrift(g, w + (m === letzte ? einheit : ''), 'klein'), aussen = (e, gr) => Math.max(x, box.l + breit(e) * gr / 2); stelleText(t, rechts ? box.r : aussen(t, gl), y - 1.3 * gl, gl, rechts ? 'end' : 'middle'); stelleText(n, rechts ? box.r : aussen(n, gz), y + 1.45 * gz, gz, rechts ? 'end' : 'middle'); await schreibeAlle([t, n], still, 140);
  }
}
// Das Warum als kleines zweites Bild: Wächst etwas genau mit dem Quadrat, liegen neben der Kurve die Quadrate. Doppelt so weit rechts, vier Häuschen statt einem. Nur, wenn es wirklich so ist und dort Platz hat
async function quadrate(g, f, still, { marken, worte, X, Y, l, o, r, u, k, gz, alleP, vergeben }) {
  if (klassisch() || marken.length < 2 || !f.kurven[0].linie || f.kurven[0].punkte) return; const p = f.kurven[0].stuecke.flat().filter(q => q[0] > 0), c = p.length ? p.at(-1)[1] / p.at(-1)[0] ** 2 : 0; if (!(c > 0) || f.kurven[0].stuecke.flat().some(q => q[0] < -1e-9) || p.some(q => Math.abs(q[1] - c * q[0] ** 2) > .01 * p.at(-1)[1])) return;
  const m = marken.map((q, i) => ({ ...q, wort: worte[i] })).filter(q => q.x > 0 && Math.abs(q.y - c * q.x ** 2) < .06 * c * q.x ** 2).sort((a, b) => a.x - b.x), mal = m.map(q => q.x / m[0].x); if (m.length < 2 || m.length > 4 || mal.at(-1) > 5 || mal.at(-1) < 1.9 || mal.some(q => Math.abs(q - Math.round(q)) > .02)) return;
  const n = Math.round(mal.at(-1)), wert = /^[≈~]?\s*\d/.test(m[0].wort) ? m[0].wort : String(+(+m[0].y).toPrecision(2)), x0 = Math.max(l, X(0)) + 26 * k, y0 = o + 2 * k, passt = s => { const b = Math.max(n * s, 84 * k) + 10 * k, h = n * s + 1.9 * gz; return y0 + h < u - 20 * k && !alleP.some(([a, z]) => a < x0 + b && z < y0 + h) && !vergeben.some(v => v[0] - v[2] / 2 < x0 + b && v[1] - v[3] / 2 < y0 + h && v[0] + v[2] / 2 > x0 - 4 && v[1] + v[3] / 2 > y0 - 4); };
  const s = [34, 31, 28, 25, 22, 19, 16].map(q => q * k).find(passt); if (!s) return; const farbe = el('g', { class: 'f-' + (f.kurven[0].farbe || f.farbe || 'mint') }, g);
  for (const [i, q] of [...mal].reverse().entries()) { const a = Math.round(q) * s, y = y0 + n * s - a, e = el('rect', { class: 'haeuschen', x: x0, y, width: a, height: a, 'fill-opacity': i === mal.length - 1 ? .5 : [.1, .16, .24][i] }, farbe); if (!ruhig && !still()) e.animate([{ opacity: 0 }, {}], { duration: 360 }); if (i < mal.length - 1) await ziehe(farbe, `M${x0},${y}H${x0 + a}V${y0 + n * s}`, still, 110, 'fein2'); }
  const t = schrift(g, '= ' + wert, 'klein'), ty = y0 + n * s + 1.25 * gz; el('rect', { class: 'haeuschen', x: x0, y: ty - .36 * gz, width: .72 * gz, height: .72 * gz, 'fill-opacity': .5 }, farbe); stelleText(t, x0 + 1.1 * gz, ty, gz, 'start'); await schreibe(t, still, 120);
}
function legeBrett(r, still) {
  // Morph macht seinem Namen Ehre: Die Tafel wächst aus dem Tropfen heraus, schwingt kurz über und steht
  // Umblättern: Liegt dort noch die alte, die eben geht, übernimmt die neue ihren Platz. Wüchse sie auch dann aus dem Tropfen, frässe für einen Augenblick ein dunkles Rechteck die alte
  // Zeichnung auf, und daneben schiene das Fenster darunter durch. Die alte Tinte verblasst auf der neuen Tafel
  const alt = [...document.querySelectorAll('.brett.weg:not(.fremd)')].filter(e => { const d = e.dataset, b = Math.min(r.r, d.r) - Math.max(r.l, d.l), h = Math.min(r.u, d.u) - Math.max(r.o, d.o); return b > 0 && h > 0 && b * h > .5 * Math.min((d.r - d.l) * (d.u - d.o), (r.r - r.l) * (r.u - r.o)); }), v = alt.length ? alt.at(-1).dataset : null;
  const k = document.createElement('div'), von = v ? [+v.l, +v.o, v.r - v.l, v.u - v.o] : [sanft.x - 34, sanft.y - 24, 68, 58], bis = [r.l, r.o, r.r - r.l, r.u - r.o]; k.className = 'brett'; k.ab = performance.now() + 520; tafel.before(k);
  Object.assign(k.dataset, { l: r.l, o: r.o, r: r.r, u: r.u });
  const setzen = e => ['left', 'top', 'width', 'height'].forEach((n, i) => { k.style[n] = Math.max(von[i] + (bis[i] - von[i]) * e, i > 1 ? 1 : -1e4).toFixed(1) + 'px'; });
  setzen(ruhig || still() ? 1 : 0); for (const e of alt) e.remove();
  schichte(); const fertig = ablauf(520, still, t => setzen(t < 1 ? 1 - Math.exp(-7.5 * t) * (Math.cos(8 * t) + .75 * Math.sin(8 * t)) : 1));
  return [k, fertig];
}
async function waechst(k, r, still) {  // ein stehendes Brett wird grösser, wenn das Geänderte darauf mehr Platz braucht
  const von = [+k.dataset.l, +k.dataset.o, +k.dataset.r, +k.dataset.u], bis = [Math.min(von[0], Math.max(r.l - 16, 4)), Math.min(von[1], Math.max(r.o - 16, 4)), Math.max(von[2], Math.min(r.r + 16, innerWidth - 4)), Math.max(von[3], Math.min(r.u + 16, innerHeight - 4))];
  if (k.classList.contains('weg') || bis.every((v, i) => Math.abs(v - von[i]) < 1)) return;
  ['l', 'o', 'r', 'u'].forEach((n, i) => { k.dataset[n] = bis[i]; });
  await ablauf(260, still, t => { const e = 1 - (1 - t) ** 3, [l, o, re, u] = von.map((v, i) => v + (bis[i] - v) * e); Object.assign(k.style, { left: l + 'px', top: o + 'px', width: re - l + 'px', height: u - o + 'px' }); });
}
// -- Eine stehende Tafel bewegen: Auf Zuruf gleitet sie, an der Maus folgt sie (bedienung.js). Was darauf steht, geht mit und wächst mit. Schrift und Linien sind Vektoren und bleiben dabei
// scharf, ein 3D-Modell zeichnet sich in der neuen Grösse neu. lage: wo eine Zeichnung jetzt ist, gemessen an der Stelle, an der sie entstand, [Faktor, dx, dy] in Seitenpixeln ----------
const LAGE0 = [1, 0, 0], danach3 = (u, v) => [u[0] * v[0], u[0] * v[1] + u[1], u[0] * v[2] + u[2]];  // zuerst v, dann u
const aufBrett = k => gezeichnete().filter(e => e.brett === k);
// Wechselt etwas seinen Platz und zöge dabei quer über das, was stehen bleibt, taucht es unterwegs ab: Am alten Platz verblasst es, am neuen ist es wieder ganz da. Sonst läse man für einen Augenblick zwei Dinge übereinander
const taucht = p => p >= 1 ? 1 : 1 - .92 * Math.sin(Math.PI * Math.max(p, 0)) ** .3, WEIT = 48;
const blass = (e, v) => { e.classList.toggle('taucht', v < 1); e.style.opacity = v < 1 ? v.toFixed(3) : ''; };
function setzeLage(e, T) {
  e.lage = T; if (e.parentNode === tafel) { e.setAttribute('transform', `matrix(${T[0]},0,0,${T[0]},${T[1]},${T[2]})`); return; }
  const x = parseFloat(e.style.left) || 0, y = parseFloat(e.style.top) || 0; e.style.transformOrigin = '0 0'; e.style.transform = `translate(${T[1] + (T[0] - 1) * x}px,${T[2] + (T[0] - 1) * y}px) scale(${T[0]})`;  // ein Schild
}
function setzeBrett(k, l, o, r, u) { Object.assign(k.style, { left: l + 'px', top: o + 'px', width: Math.max(r - l, 1) + 'px', height: Math.max(u - o, 1) + 'px' }); }
async function angelangt(k) {  // angekommen: scharf machen, was gerechnete Bilder sind, und den Satz wieder daruntersetzen
  for (const g of aufBrett(k)) if (g.modell && g.lage && Math.abs(g.lage[0] - 1) > .01) {
    const T = g.lage, mit = g.form && g.form.notizen; await g.modell.neueGroesse(T); if (g.form) g.form = inEcht(g.form, T); if (mit) mitNotizen(g, g.form, stehtBei(g.form));
  }
  schichte(); if (blase.classList.contains('da')) legeDaneben(blase);
}
async function tafelGleitet(k, ziel, wege, neu = new Map()) {  // ziel: Feld der Tafel danach (null: im Verhältnis); wege: Zeichnung -> u; neu: Zeichnung -> dieselbe Form in anderer Fassung an ihrem Platz
  for (const [e, f] of neu) await neuGefasst(e, f); k.teilung = null;
  const von = ['l', 'o', 'r', 'u'].map(n => +k.dataset[n]), bis = [ziel.l, ziel.o, ziel.r, ziel.u], start = new Map([...wege.keys()].map(e => [e, e.lage || LAGE0])), ende = new Map([...wege].map(([e, u]) => [e, danach3(u, start.get(e))]));
  if (bis.every((v, i) => Math.abs(v - von[i]) < 1) && [...ende].every(([e, T]) => { const S = start.get(e); return Math.abs(T[0] - S[0]) < .004 && Math.hypot(T[1] - S[1], T[2] - S[2]) < 1; })) return neu.size ? angelangt(k) : undefined;  // alles steht schon, wo es hingehört: Was dazukommt, wartet nicht darauf
  nachVorn(k); ['l', 'o', 'r', 'u'].forEach((n, i) => { k.dataset[n] = bis[i]; }); k.gleitet = true; tafelBewegt();
  // Rückt alles gemeinsam (die Tafel wandert oder wächst), gleitet es sichtbar. Nur wer gegenüber den anderen die Stelle wechselt, taucht ab
  const mit = (von[2] - von[0]) > 0 ? (bis[2] - bis[0]) / (von[2] - von[0]) : 1, quer = new Set(ruhig ? [] : [...ende].filter(([g, T]) => { if (g.parentNode !== tafel) return false; const q = g.getBoundingClientRect(), S = start.get(g), x = (q.left - S[1]) / S[0], y = (q.top - S[2]) / S[0]; return Math.hypot(T[0] * x + T[1] - (bis[0] + (q.left - von[0]) * mit), T[0] * y + T[2] - (bis[1] + (q.top - von[1]) * mit)) > WEIT; }).map(([g]) => g));
  await ablauf(420, () => false, t => {
    const e = 1 - (1 - t) ** 3, mix = (a, b) => a.map((v, i) => v + (b[i] - v) * e); setzeBrett(k, ...mix(von, bis)); for (const [g, T] of ende) { setzeLage(g, mix(start.get(g), T)); if (quer.has(g)) blass(g, taucht(t / .8)); }
  });
  k.ab = performance.now(); k.gleitet = false; k.gefragt = 0; tafelBewegt(); await angelangt(k);
}
// Liegen zwei Tafeln übereinander, gehört die Tinte der unteren unter die obere: Alle Tinte steht in einem einzigen Bild über den Brettern, darum wird sie dort ausgeschnitten
const ausschnitte = el('svg', { width: 0, height: 0, style: 'position:absolute' }, document.body);
function nachVorn(k) { if (tafel.previousElementSibling !== k && bretter().length > 1) { tafel.before(k); schichte(); } }
function schichte() {
  const alle = bretter(); ausschnitte.replaceChildren();
  alle.forEach((b, i) => {
    const drueber = alle.slice(i + 1).filter(c => c.l < b.r && b.l < c.r && c.o < b.u && b.o < c.u);
    aufBrett(b.k).filter(g => g.parentNode === tafel).forEach((g, n) => {
      if (!drueber.length) { if (g.hasAttribute('clip-path')) g.removeAttribute('clip-path'); return; }
      const [s, dx, dy] = g.lage || LAGE0, X = v => (v - dx) / s, Y = v => (v - dy) / s, c = el('clipPath', { id: `aus${i}_${n}` }, ausschnitte), feld4 = (l, o, r, u) => `M${X(l)},${Y(o)}H${X(r)}V${Y(u)}H${X(l)}Z`;
      el('path', { 'clip-rule': 'evenodd', d: feld4(-9e3, -9e3, 2e4, 2e4) + drueber.map(c => feld4(c.l, c.o, c.r, c.u)).join('') }, c); g.setAttribute('clip-path', `url(#aus${i}_${n})`);
    });
  });
}
const bretter = () => [...document.querySelectorAll('.brett:not(.weg):not(.fremd)')].map(k => ({ k, l: +k.dataset.l, o: +k.dataset.o, r: +k.dataset.r, u: +k.dataset.u }));
function platten(formen) {
  // Eine Platte je Gruppe naher Tafel-Formen; was sie berührt (ein Pfeil zwischen zwei Kästen), gehört dazu. Liegt schon eine
  // Tafel darunter, braucht es keine zweite.
  const mit = (r, p) => ({ l: r.l - p, o: r.o - p, r: r.r + p, u: r.u + p }), trifft = (a, b) => a.l < b.r && b.l < a.r && a.o < b.u && b.o < a.u;
  const dazu = (a, b) => ({ l: Math.min(a.l, b.l), o: Math.min(a.o, b.o), r: Math.max(a.r, b.r), u: Math.max(a.u, b.u) }), um = (a, b) => a.l <= b.l && a.o <= b.o && a.r >= b.r && a.u >= b.u;
  const schon = bretter();
  const boeden = formen.filter(f => f.form === 'tafel').map(feld);
  let gruppen = formen.filter(f => TAFEL[f.form] && f.form !== 'tafel').map(f => mit(feld(f), 16)).filter(r => ![...schon, ...boeden].some(b => um(mit(b, 20), r)));
  const andere = formen.filter(f => !TAFEL[f.form] && f.x2 !== undefined).map(f => mit(feld(f), 16));
  for (let neu = true; neu;) {
    neu = false;
    for (let i = 0; i < gruppen.length; i++) {
      for (let j = i + 1; j < gruppen.length; j++) if (trifft(mit(gruppen[i], 40), gruppen[j])) { gruppen[i] = dazu(gruppen[i], gruppen.splice(j--, 1)[0]); neu = true; }
      for (let j = 0; j < andere.length; j++) if (trifft(gruppen[i], andere[j])) { gruppen[i] = dazu(gruppen[i], andere.splice(j--, 1)[0]); neu = true; }
    }
  }
  return [...boeden, ...gruppen].map(r => ({ l: Math.max(r.l, 4), o: Math.max(r.o, 4), r: Math.min(r.r, innerWidth - 4), u: Math.min(r.u, innerHeight - 4) }));
}

// -- Hervorheben und Unterricht ------------------------------------------------------------------------------------------------
async function leuchte(g, liste, still, art = '', nah = false) {  // z2, s1, "2,1", diag oder die id eines Knotens: alles, was sich die Form gemerkt hat
  if (g.modell) return g.modell.hebe(liste, nah);
  for (const h of liste) for (const r of [g.stellen && g.stellen[h]].flat()) {
    if (!r) continue;
    const w = r.rand ? 5 : 0, q = el('rect', { class: `marke ${art}${r.rand ? ' rand' : ''}`, x: r.l - w, y: r.o - w, width: r.r - r.l + 2 * w, height: r.u - r.o + 2 * w, rx: Math.min((r.u - r.o) * .24, 12) + w }); if (r.rand) g.append(q); else g.prepend(q); q.style.transformBox = 'fill-box'; q.style.transformOrigin = 'center';
    if (!ruhig && !still()) q.animate([{ opacity: 0, transform: 'scale(1.08)' }, {}], { duration: 240, easing: 'cubic-bezier(.34,1.3,.64,1)' });
    await ablauf(90, still, () => {});
  }
}
let schrittNr = { n: 0, von: 0 };
function fokus(an) {  // wovon er gerade spricht, ist hell; was schon besprochen ist, tritt zurück
  for (const g of tafel.querySelectorAll(':scope > g.lektion:not(.weg)')) g.classList.toggle('ruht', an && !g.classList.contains('kopf'));
}
function punkteReihe(k) {  // wie weit ist die Erklärung: kleine Punkte oben rechts auf dem Brett
  k = k || document.querySelectorAll('.brett.lektion:not(.weg)')[document.querySelectorAll('.brett.lektion:not(.weg)').length - 1]; if (!k) return;
  let r = k.querySelector('.schritte'); if (!r) { r = document.createElement('div'); r.className = 'schritte'; k.append(r); }
  if (r.children.length !== schrittNr.von) r.replaceChildren(...Array.from({ length: schrittNr.von > 1 ? schrittNr.von : 0 }, () => document.createElement('i')));
  [...r.children].forEach((p, i) => { p.className = i + 1 < schrittNr.n ? 'vorbei' : i + 1 === schrittNr.n ? 'jetzt' : ''; });
}
async function hebe(ziele, k) {
  // Der Lehrer zeigt, wovon er gerade redet: Die Stelle leuchtet, die vorige verblasst
  const l0 = geleert, u0 = lektionGeleert, still = () => k !== kapitel || l0 !== geleert || u0 !== lektionGeleert;
  for (const e of tafel.querySelectorAll('.gehoben')) { e.classList.add('weg'); setTimeout(() => e.remove(), 240); }
  for (const g of tafel.children) if (g.modell && !(ziele || []).some(z => z.zoom && z.name === g.dataset.name)) g.modell.hebe([]);  // von einem Teil zum nächsten fliegt er direkt
  for (const z of ziele || []) {
    if (l0 !== geleert || u0 !== lektionGeleert) return;
    const g = [...tafel.children].findLast(e => e.dataset.name === z.name && !e.classList.contains('weg')); if (!g) continue;
    g.classList.remove('ruht'); const r = g.getBBox(), wo = g.getBoundingClientRect(); if (!still()) fliege(wo.right + 70, (wo.top + wo.bottom) / 2);
    if (z.hervor && z.hervor.length) await leuchte(g, z.hervor, still, 'gehoben', !!z.zoom);
    else {
      const ring = el('g', { class: 'gehoben ring' }, g), d = g.mehr || 0;
      await ziehe(ring, rund(r.x - 7 - d, r.y - 6 - d, r.x + r.width + 7 + d / 3, r.y + r.height + 6 + d, 13), still, 320);
    }
    if (!still()) nebenZeichnung([g]);
  }
  stift();
}

// -- Einteilung: Der Inhalt ordnet sich nach dem Platz. Fassungen und Pläne schickt das Hauptprogramm (einteilung.py), sobald die Maus auf der Tafel ist; hier wird für jedes Bild gerechnet,
// welcher Plan gilt und wo alles steht. Dieselbe Rechnung wie dort, Zeile für Zeile; tests/test_einteilung.py vergleicht die beiden -----------------------------------------------------
const EINTEILUNG = (() => {
  const RX = 28, RO = 26, RU = 26, LX = 34, LY = 24, UT = 12, VOLL = 893, KLEIN = .2, GROSS = 4.6, HALB = 15, MEHR = 480000, BLEIB = 1.06, ANFANG = 1.4, RUHE = 1.05, RUHE_BEI = 274400, MERK = 2, SCHIEF = .04, zw = (v, a, b) => Math.min(Math.max(v, a), b);
  const faktor = (c, p, d) => c === 0 ? Math.min(Math.max(1.1 * Math.min(p, d[1]), .8), d[0]) : Math.min(p, d[c]);
  const deckel = (w, h, gemischt, zuerst) => { let text = RUHE * (Math.min(w * h, zuerst) / RUHE_BEI) ** .175 * Math.max(w * h / zuerst, 1) ** .25; const oben = Math.min(ANFANG * (w * h / zuerst) ** .45, 1.2 + 2.2 * Math.min(h / VOLL, 1), Math.max(1.3, 1.22 * text)); text = Math.min(text, oben); return [1.7, gemischt ? text : Math.min(1.2 * text, oben), gemischt ? Math.min(1.2 * text, oben) : oben, gemischt ? text : Math.min(1.15 * text, oben)]; };
  function messe([kopf, quer, gruppen, v], T, p, d) {
    const q = zw(p, .6, 1.3), lx = LX * q, ly = LY * q; let b = 0, h = 0, tb = 0, th = 0; if (kopf) { const m = faktor(0, p, d); tb = T[0].f[v[0]][0] * m; th = T[0].f[v[0]][1] * m; }
    gruppen.forEach((g, n) => {
      let gb = 0, gh = 0; for (const i of g) { const m = faktor(T[i].c, p, d), ib = T[i].f[v[i]][0] * m, ih = T[i].f[v[i]][1] * m; if (quer) { gb = Math.max(gb, ib); gh += ih; } else { gb += ib; gh = Math.max(gh, ih); } }
      if (quer) { gh += ly * (g.length - 1); if (kopf === 2 && n === 0) { gb = Math.max(gb, tb); gh += th + UT; } b += gb; h = Math.max(h, gh); } else { b = Math.max(b, gb + lx * (g.length - 1)); h += gh; }
    });
    if (quer) b += lx * (gruppen.length - 1); else h += ly * (gruppen.length - 1); return kopf === 1 ? [Math.max(b, tb), h + th + UT] : [b, h];
  }
  function groesse(plan, T, w, h, d) {
    const b = w - 2 * RX; h -= RO + RU; let u = KLEIN, o = Math.min(GROSS, Math.max(...T.slice(1).map(t => d[t.c]))), [x, y] = messe(plan, T, o, d); if (x <= b && y <= h) return o;
    for (let n = 0; n < HALB; n++) { const m = (u + o) / 2; [x, y] = messe(plan, T, m, d); if (x <= b && y <= h) u = m; else o = m; } return u;
  }
  const lesbar = (plan, T, p, d) => Math.min(...plan[2].flat().map(i => faktor(T[i].c, p, d) / T[i].f[plan[3][i]][2]));
  function bester(plaene, T, w, h, d, jetzt = -1) {
    let wahl = -1, punkte = -1, bp = 0; for (const mit of [1, 0]) {
      if (mit && w * h < MEHR * (jetzt >= 0 && plaene[jetzt][5] ? .92 : 1)) continue;
      plaene.forEach((plan, i) => { if (plan[5] !== mit) return; const muss = punkte / plan[4] / (i === jetzt ? BLEIB : 1); if (wahl >= 0) { if (muss >= GROSS) return; const [b, u] = messe(plan, T, muss, d); if (b > w - 2 * RX || u > h - RO - RU) return; } const p = groesse(plan, T, w, h, d), q = lesbar(plan, T, p, d); if (mit && (q < 1 || p < 1)) return; const [x, y] = messe(plan, T, p, d), schief = Math.min(Math.abs(Math.log(Math.max(x, 1) * (h - RO - RU) / Math.max(y, 1) / (w - 2 * RX))), 1.5), s = p * plan[4] * (1 - SCHIEF * schief) * (q < 1 ? q * q : 1) * (i === jetzt ? BLEIB : 1); if (s > punkte + 1e-9) { wahl = i; punkte = s; bp = p; } });
      if (wahl >= 0) break;
    } return [wahl, bp];
  }
  function dehne(t, b, h, ib, ih) {
    if (!t.d) return [ib, ih]; const [dx, dy, eng, weit] = t.d; b = Math.min(Math.max(b, ib), dx * ib); h = Math.min(Math.max(h, ih), dy * ih); if (eng) h = Math.max(Math.min(h, b / eng), ih); return [Math.max(Math.min(b, weit * h), ib), h];
  }
  function spalte(aus, g, T, v, p, d, x, y, b, h, ly, mitte, fuss) {
    const m = g.map(i => faktor(T[i].c, p, d)), bs = g.map((i, n) => T[i].f[v[i]][0] * m[n]), hs = g.map((i, n) => T[i].f[v[i]][1] * m[n]), summe = () => hs.reduce((a, q) => a + q, 0), dehnt = g.map((i, n) => T[i].d ? n : -1).filter(n => n >= 0);
    let rest = h - summe() - ly * (g.length - 1), k = g.length; for (const n of dehnt) [bs[n], hs[n]] = dehne(T[g[n]], b, hs[n] + Math.max(rest, 0) / dehnt.length, bs[n], hs[n]);
    rest = h - summe() - ly * (g.length - 1); while (fuss && k && T[g[k - 1]].r === MERK) k--;
    const luft = k < g.length ? ly : ly + Math.max(Math.min(rest / Math.max(g.length - 1, 1), .6 * ly), 0); if (mitte || g.every(i => T[i].m)) y += Math.max(h - summe() - luft * (g.length - 1), 0) / 2;
    g.forEach((i, n) => { if (n === k) y += Math.max(rest, 0); const l = !(mitte || T[i].m); aus[i] = [l ? x : x + (b - bs[n]) / 2, y, bs[n], hs[n], m[n], l]; y += hs[n] + luft; });
  }
  function setze(plan, T, w, h, p, d) {
    const [kopf, quer, gruppen, v] = plan, q = zw(p, .6, 1.3), ly = LY * q, aus = {}, b = w - 2 * RX, mass = i => { const m = faktor(T[i].c, p, d); return [T[i].f[v[i]][0] * m, T[i].f[v[i]][1] * m, m]; }; let lx = LX * q, y = RO, th = 0;
    if (kopf) { const [tb, t, m] = mass(0); th = t; aus[0] = [RX, RO, tb, th, m, true]; } if (kopf === 1) y += th + UT; const raum = h - y - RU, summe = l => l.reduce((a, q) => a + q, 0);
    if (quer && gruppen.length > 1) {
      let breiten = gruppen.map(g => Math.max(...g.map(i => mass(i)[0]))); if (kopf === 2) breiten[0] = Math.max(breiten[0], aus[0][2]);
      const rest = b - summe(breiten) - lx * (gruppen.length - 1), bilder = gruppen.map(g => g.some(i => T[i].b)), wie = bilder.filter(Boolean).length; let x = RX;
      if (wie) breiten = breiten.map((s, j) => s + (bilder[j] ? rest / wie : 0)); else lx += Math.min(Math.max(rest, 0) / gruppen.length, lx);
      gruppen.forEach((g, n) => { const oben = kopf === 2 && n === 0 ? th + UT : 0; spalte(aus, g, T, v, p, d, x, y + oben, breiten[n], raum - oben, ly, false, n === 0 && wie > 0 && !bilder[0]); x += breiten[n] + lx; }); return aus;
    }
    if (quer || gruppen.every(g => g.length === 1)) { const g = gruppen.flat(); spalte(aus, g, T, v, p, d, RX, y, b, raum, ly, !kopf && !g.some(i => T[i].k), false); return aus; }
    let hoehen = gruppen.map(g => Math.max(...g.map(i => mass(i)[1]))); const breiten = gruppen.map(g => summe(g.map(i => mass(i)[0])) + lx * (g.length - 1)), dehnt = gruppen.map(g => g.some(i => T[i].d)), wie = dehnt.filter(Boolean).length;
    let rest = raum - summe(hoehen) - ly * (gruppen.length - 1); if (wie && rest > 0) { hoehen = hoehen.map((s, j) => s + (dehnt[j] ? Math.min(rest / wie, .8 * s) : 0)); rest = raum - summe(hoehen) - ly * (gruppen.length - 1); }
    const luft = ly + Math.max(Math.min(rest / Math.max(gruppen.length - 1, 1), .6 * ly), 0);
    gruppen.forEach((g, n) => {
      const weit = g.map(i => !!T[i].d), viele = weit.filter(Boolean).length, uebrig = Math.max(b - breiten[n], 0), abstand = g.length > 1 && !viele ? lx + Math.min(uebrig / (g.length + 1), .8 * lx) : lx; let x = RX;
      g.forEach((i, j) => { let [ib, ih, m] = mass(i); if (weit[j]) [ib, ih] = dehne(T[i], ib + uebrig / viele, hoehen[n], ib, ih); aus[i] = [x, T[i].r === MERK || T[i].m ? y + (hoehen[n] - ih) / 2 : y, ib, ih, m, !T[i].m]; x += ib + abstand; }); y += hoehen[n] + luft;
    });
    return aus;
  }
  return { deckel, messe, groesse, lesbar, bester, setze };
})();
// Wie eine Form auf der Tafel steht, ohne ihre Einzelheiten, in Seitenpixeln: [links, oben, Schriftgrösse]
function stehtBei(f) {
  const n = f.notizen, b = feld(f), gr = f.gr ? f.gr / devicePixelRatio : Math.min((b.r - b.l) / f.m[0], (b.u - b.o) / f.m[1]), l = f.links ? b.l : (b.l + b.r) / 2 - f.m[0] * gr / 2, o = f.links ? b.o : (b.o + b.u) / 2 - f.m[1] * gr / 2;
  return !n ? [l, o, gr] : n.wo === 'neben' ? [l, f.links ? o : o + (f.m[1] - n.h) * gr / 2, gr] : [f.links ? l : l + (f.m[0] - n.b) * gr / 2, o, gr];
}
const inEcht = (f, T) => { const d = devicePixelRatio, x = v => T[0] * (v - schirm.links) + T[1] * d + schirm.links, y = v => T[0] * (v - schirm.oben) + T[2] * d + schirm.oben; return { ...f, x: x(f.x), y: y(f.y), x2: x(f.x2), y2: y(f.y2), ...(f.gr ? { gr: f.gr * T[0] } : {}) }; };
const WORTE = 140;  // mehr Wörter fliegen nicht einzeln: Dann blendet das Neue ein
function merkmale(g) {  // wo jedes Wort und jeder Strich jetzt zu sehen ist, auch mitten in der Bewegung: Von dort geht es weiter
  const T = g.lage || LAGE0, worte = [], rest = new Map(), dort = ([x, y, gr]) => [T[0] * x + T[1], T[0] * y + T[2], T[0] * gr];
  if (g.flug) for (const q of g.flug.zuege) for (const w of q.worte) { const [s, , , , x, y] = q.jetzt; worte.push([w.wort, ...dort([s * w.x + x, s * w.y + y, s * w.gr])]); }
  else for (const t of g.querySelectorAll('text:not(.emoji)')) for (const w of woerter(t)) worte.push([w.wort, ...dort([w.x, w.y, w.gr])]);
  const unterwegs = new Map(g.flug ? g.flug.striche.map(q => [q.e, q.jetzt]) : []);
  for (const e of g.querySelectorAll('path,rect,circle')) { if (e.closest('.flug,.gehoben')) continue; const art = e.tagName + '.' + (e.getAttribute('class') || ''), b = e.getBBox(), [sx, , , sy, x, y] = unterwegs.get(e) || [1, 0, 0, 1, 0, 0]; if (!rest.has(art)) rest.set(art, []); rest.get(art).push([T[0] * (sx * b.x + x) + T[1], T[0] * (sy * b.y + y) + T[2], T[0] * sx * b.width, T[0] * sy * b.height]); }
  return { worte, rest };
}
function woerter(t) {  // die Wörter einer Zeile, jedes mit seiner Stelle; mit Hoch- oder Tiefgestelltem oder als Code die ganze Zeile
  const gr = +t.getAttribute('font-size'), y = +t.getAttribute('y'), text = t.textContent, ganz = t.children.length > 1 || t.classList.contains('code'), aus = []; if (!text.trim()) return aus;
  for (const m of ganz ? [{ 0: text, index: 0 }] : text.matchAll(/\S+/g)) { let x; try { x = t.getStartPositionOfChar(m.index).x; } catch { continue; } aus.push({ wort: m[0], von: m.index, x, y, gr, t }); } return aus;
}
// Bewegt wird hier von Hand, Bild für Bild, nicht mit animate(): Chromium gäbe sonst jedem Wort eine eigene Ebene, und bei hundert davon stockt das Bild (gemessen: bis zu 0.7 s)
const FLUG_MS = 360, FLIEGER = new Set();
function stelleFlug(g, p) {
  const F = g.flug, q = 1 - (1 - p) ** 3, r = 1 - q; for (const w of F.bewegt) { if (!w.weg) continue; const [a, b, x, y] = w.weg; w.jetzt = [q + a * r, 0, 0, q + b * r, x * r, y * r]; w.e.setAttribute('transform', `matrix(${w.jetzt.map(v => v.toFixed(4)).join()})`); if (w.quer) w.e.style.opacity = taucht(p / .9).toFixed(3); }
  const da = klemme(p * 1.5 - .3, 0, 1); for (const [e, o] of F.ein) e.setAttribute('opacity', (da * o).toFixed(3));
}
function landet(g) {
  const F = g.flug; FLIEGER.delete(g); g.flug = null; if (!F) return; for (const q of F.bewegt) { q.e.removeAttribute('transform'); if (q.quer) q.e.style.opacity = ''; } for (const [e, o] of F.ein) if (o === 1) e.removeAttribute('opacity'); else e.setAttribute('opacity', o); for (const t of F.versteckt) t.style.opacity = ''; F.schicht.remove();
}
function flugTakt(jetzt) { for (const g of FLIEGER) { const p = klemme((jetzt - g.flug.ab) / FLUG_MS, 0, 1); if (p >= 1 || !g.isConnected) landet(g); else stelleFlug(g, p); } if (FLIEGER.size) requestAnimationFrame(flugTakt); }
function gleiteUm(g, alt) {  // jedes Wort und jeder Strich vom alten Platz an den neuen; was neu ist, blendet ein
  if (ruhig) return; const neu = [...g.querySelectorAll('text:not(.emoji)')].flatMap(woerter), vorrat = new Map(), ein = [], striche = [], worte = [], schicht = el('g', { class: 'flug' }), versteckt = new Set();
  for (const [w, ...wo] of alt.worte) { if (!vorrat.has(w)) vorrat.set(w, []); vorrat.get(w).push(wo); } const blende = e => ein.push([e, +(e.getAttribute('opacity') ?? 1)]);
  if (neu.length <= WORTE) for (const t of new Set(neu.map(w => w.t))) {
    const l = neu.filter(w => w.t === t), hier = [];  // was in einer Zeile beisammen blieb, gleitet am Stück; erst wo sie anders bricht, trennen sich die Wörter
    for (const w of l) {
      const von = (vorrat.get(w.wort) || []).shift(), q = hier.at(-1), s = von ? von[2] / w.gr : 1, weg = von ? [s, s, von[0] - s * w.x, von[1] - s * w.y] : null;
      if (q && !q.weg === !weg && (!weg || Math.abs(q.weg[0] - s) < .01 && Math.abs(q.weg[2] - weg[2]) < .12 * von[2] && Math.abs(q.weg[3] - weg[3]) < .12 * von[2])) q.worte.push(w); else hier.push({ worte: [w], weg, jetzt: [1, 0, 0, 1, 0, 0] });
    }
    if (hier.length === 1) hier[0].e = t; else {
      versteckt.add(t); const farbe = t.closest('[class^=f-]'), c = farbe && farbe !== g ? el('g', { class: farbe.getAttribute('class') }, schicht) : schicht;
      for (const q of hier) { const w = q.worte[0], z = q.worte.at(-1); q.e = el('text', { class: t.getAttribute('class') || '', x: w.x, y: w.y, 'font-size': w.gr }, c); q.e.textContent = t.textContent.slice(w.von, z.von + z.wort.length); }
    }
    for (const q of hier) if (!q.weg) blende(q.e); worte.push(...hier);
  } else for (const t of g.querySelectorAll('text:not(.emoji)')) blende(t);
  const je = new Map(); for (const e of g.querySelectorAll('path,rect,circle')) { if (e.closest('.gehoben')) continue; const art = e.tagName + '.' + (e.getAttribute('class') || ''); if (!je.has(art)) je.set(art, []); je.get(art).push(e); }
  for (const [art, liste] of je) { const war = alt.rest.get(art) || []; liste.forEach((e, i) => {
    const a = war.length === liste.length && war[i], b = e.getBBox(); if (!a || a[2] + a[3] < 1 || b.width + b.height < 1) return blende(e);
    const sx = b.width > 1 && a[2] > 1 ? a[2] / b.width : 1, sy = b.height > 1 && a[3] > 1 ? a[3] / b.height : 1; if (Math.abs(sx - 1) + Math.abs(sy - 1) < .002 && Math.hypot(a[0] - b.x, a[1] - b.y) < .5) return; striche.push({ e, jetzt: [1, 0, 0, 1, 0, 0], weg: [sx, sy, a[0] - sx * b.x, a[1] - sy * b.y] }); }); }
  for (const e of g.querySelectorAll('.emoji')) blende(e);
  for (const q of worte) if (q.weg) { const w = q.worte[0]; q.quer = Math.hypot(q.weg[0] * w.x + q.weg[2] - w.x, q.weg[1] * w.y + q.weg[3] - w.y) > .8 * w.gr; }
  for (const t of versteckt) t.style.opacity = 0; g.append(schicht); g.flug = { zuege: worte, striche, bewegt: [...worte, ...striche].filter(q => q.weg && (Math.abs(q.weg[0] - 1) + Math.abs(q.weg[1] - 1) > .002 || Math.hypot(q.weg[2], q.weg[3]) > .5)), ein, versteckt, schicht, ab: performance.now() }; stelleFlug(g, 0); if (!FLIEGER.size) requestAnimationFrame(flugTakt); FLIEGER.add(g);
}
async function neuGefasst(g, f, weich = true) {  // dieselbe Form in anderer Fassung oder in einem Feld mit anderer Form: neu gesetzt, und alles gleitet dorthin. Zwischen zwei Bildern, man sieht nie eine leere Stelle
  const alt = weich && !ruhig ? merkmale(g) : null; if (g.flug) landet(g); g.replaceChildren(); g.removeAttribute('transform'); if (g.classList.contains('taucht')) blass(g, 1); g.lage = null; g.stellen = {}; await maleForm(g, f, () => true); if (alt && g.isConnected) gleiteUm(g, alt);
}

// -- Dieselbe Tafel in einem anderen Feld: an der Maus (bedienung.js) ---------------------------------------------------------------------------------------------------------------
const formNrn = k => aufBrett(k).filter(e => e.dataset.nr && !e.classList.contains('kopf')).map(e => e.dataset.nr).sort().join();
const teilungVon = k => k.teilung && k.teilung.nrn === formNrn(k) && !k.classList.contains('weg') ? k.teilung : null;
function holeTeilung(k) {  // Fassungen und Pläne dieser Tafel, bevor er sie anfasst. Kommen sie nicht, wird sie wie früher im Ganzen grösser oder kleiner
  if (teilungVon(k) || performance.now() - (k.gefragt || -1e9) < 900) return; const kopf = aufBrett(k).find(e => e.dataset.nr && e.classList.contains('kopf')); if (!kopf) return; k.gefragt = performance.now(); console.log('EINTEILUNG:' + JSON.stringify({ nr: kopf.dataset.nr }));
}
function setzeTeilung(d) {
  const kopf = vonNr([d.nr])[0], k = kopf && kopf.brett; if (!k) return; if (!d.formen) { k.teilung = null; return; }
  d.mass /= devicePixelRatio; d.nrn = d.formen.slice(1).map(q => q.nr).filter(n => n[0] !== '+').sort().join(); d.je = d.formen.map((q, i) => i ? vonNr([q.nr])[0] : kopf); d.je.forEach((e, i) => { if (e) e.fass = d.formen[i].jetzt; }); k.teilung = d;
}
const eng = (t, w, h) => { const d = EINTEILUNG.deckel(w, h, t.gemischt, t.zuerst), [nr, p] = EINTEILUNG.bester(t.plaene, t.teile, w, h, d, t.jetzt); return EINTEILUNG.lesbar(t.plaene[nr], t.teile, p, d); };
function genugPlatz(t, w, h, [w0, h0], [w1, h1]) {  // kleiner, als man lesen kann, wird sie nicht: Zieht er sie schmal, wird sie dafür höher, zieht er sie flach, breiter. w0, h0: wie sie war, als er sie nahm; w1, h1: mehr Bildschirm gibt es dort nicht
  if (!t) return [w, h]; const M = t.mass, soll = t.grenze ?? 1; w /= M; h /= M; if (eng(t, w, h) >= soll) return [w * M, h * M];
  const weg = [.2 + Math.abs(Math.log(w * M / w0)), .2 + Math.abs(Math.log(h * M / h0))]; let best = null, preis = Infinity, wie = 0;  // was er ändert, will er so haben
  [[1, 0], [0, 1], [1, 1]].forEach(([a, b], n) => { let u = 1, o = 5; const bei = s => [a ? w * s : w, b ? h * s : h]; if (eng(t, ...bei(o)) < soll) return; for (let i = 0; i < 9; i++) { const m = (u + o) / 2; if (eng(t, ...bei(m)) >= soll) o = m; else u = m; } const q = bei(o), k = (weg[0] * Math.log(q[0] / w) + weg[1] * Math.log(q[1] / h)) * (t.eng === n ? .7 : 1) + (q[0] * M > w1 || q[1] * M > h1 ? 9 : 0); if (k < preis) { preis = k; best = q; wie = n; } });
  t.eng = wie;
  return best ? [Math.min(best[0] * M, w1), Math.min(best[1] * M, h1)] : [w * M, h * M];
}
const RUHE = .5;  // Sekunden, bis alles an seinem neuen Platz ist
function stelleTeilung(k, [l, o, r, u], fertig = false) {  // alles auf der Tafel an seinen Platz in diesem Feld; true: Etwas gleitet noch. Beim Ziehen wächst die Schrift in kleinen Stufen: Für jede Grösse vermisst Chromium jeden Text neu
  if (!k.teilung) { setzeBrett(k, l, o, r, u); return false; }  // inzwischen steht etwas darauf, das an seiner Stelle bleiben muss: Das Hauptprogramm rückt es nach dem Loslassen zurecht
  const t = k.teilung, M = t.mass, w = (r - l) / M, h = (u - o) / M, d = EINTEILUNG.deckel(w, h, t.gemischt, t.zuerst), [nr, p0] = EINTEILUNG.bester(t.plaene, t.teile, w, h, d, t.jetzt), p = fertig ? p0 : Math.floor(p0 * 60) / 60, plan = t.plaene[nr], ort = EINTEILUNG.setze(plan, t.teile, w, h, p, d), jetzt = performance.now(), anders = nr !== t.jetzt, dpr = devicePixelRatio; let wach = false;
  t.jetzt = nr; t.wahl = [nr, p]; setzeBrett(k, l, o, r, u);
  t.je.forEach((e, i) => {
    if (!e || !e.isConnected || e.classList.contains('weg') || !ort[i]) return; const F = t.formen[i], v = plan[3][i], [x, y, b, hoch, m, links] = ort[i], X = l + x * M, Y = o + y * M, echt = (q, s) => q * dpr + s;
    if (!i) {  // der Titel: in Zeilen, wo der Plan ihn will
      const gr = F.gr * m * M, z = F.f[v].titelzeilen, war = e.form && e.form.titel, ziel = { form: 'tafel', text: F.text, nr: t.nr, x: echt(l, schirm.links), y: echt(o, schirm.oben), x2: echt(r, schirm.links), y2: echt(u, schirm.oben), titel: { z, gr: gr * dpr, x: x * M * dpr, y: y * M * dpr, b: b * M * dpr * 1.12 } };
      if (e.fass !== v || !war) { e.fass = v; neuGefasst(e, ziel); return; } const f0 = seite(e.form.x, e.form.y), s = gr * dpr / war.gr; wach = lege(e, [s, X - s * (f0[0] + war.x / dpr), Y - s * (f0[1] + war.y / dpr)], anders, jetzt, fertig) || wach; return;
    }
    const q = F.f[v].form ? F.f[v] : { ...e.form, notizen: null, ...F.f[v] }, gr = t.teile[i].f[v][0] / q.m[0] * m * M, ziel = { ...q, nr: F.nr, x: echt(X, schirm.links), y: echt(Y, schirm.oben), x2: echt(X + b * M, schirm.links), y2: echt(Y + hoch * M, schirm.oben), gr: gr * dpr, frei: true, links }, grund = n => n >= F.ab ? n - F.ab : n;
    if (t.teile[i].d) {  // ein Graph füllt sein Feld, seine Schrift bleibt: Er entsteht in jeder Grösse neu
      const a = feld(e.form), T = e.lage || LAGE0, passt = Math.abs((a.r - a.l) * T[0] - b * M) < .6 && Math.abs((a.u - a.o) * T[0] - hoch * M) < .6 && Math.abs(e.form.gr * T[0] - ziel.gr) < .2 && !!e.form.notizen === !!q.notizen; e.fass = v;
      if (!passt && (fertig || anders || jetzt - (e.zuletzt || 0) > (e.kostet || 0) * 2.5)) { e.zuletzt = jetzt; neuGefasst(e, ziel, anders).then(() => { e.kostet = performance.now() - jetzt; }); return; }
      const s = Math.min(b * M / (a.r - a.l), hoch * M / (a.u - a.o)); wach = lege(e, [s, X + b * M / 2 - s * (a.l + a.r) / 2, Y + hoch * M / 2 - s * (a.o + a.u) / 2], anders, jetzt, fertig) || wach; if (!passt) wach = true; return;
    }
    if (grund(e.fass) !== grund(v) || (F.form === 'formel' || F.form === 'matrix') && !!e.form.links !== !!links) { e.fass = v; neuGefasst(e, ziel); return; }
    const alt = stehtBei(e.form); if (e.fass !== v) { e.fass = v; mitNotizen(e, q, alt); }  // nur die Einzelheiten kommen dazu oder gehen
    const neu = stehtBei(ziel), s = neu[2] / alt[2]; wach = lege(e, [s, neu[0] - s * alt[0], neu[1] - s * alt[1]], anders, jetzt, fertig) || wach;
  });
  return wach;
}
function mitNotizen(e, q, [l, o, gr]) {  // die Form selbst bleibt, wie sie gezeichnet ist
  for (const c of e.querySelectorAll(':scope > .notizen')) c.remove(); const n = q.notizen, d = devicePixelRatio, b = n ? n.b : q.m[0], h = n ? n.h : q.m[1], links = e.form.links, tl = n && n.wo !== 'neben' && !links ? l - (q.m[0] - n.b) * gr / 2 : l, to = n && n.wo === 'neben' && !links ? o - (q.m[1] - n.h) * gr / 2 : o;
  const f = e.form = { ...e.form, notizen: n || null, m: q.m, gr: gr * d, x: tl * d + schirm.links, y: to * d + schirm.oben, x2: (tl + q.m[0] * gr) * d + schirm.links, y2: (to + q.m[1] * gr) * d + schirm.oben };
  if (n) notizen(e, { ...f, notizen: { ...n, gr, k: { l, o, r: l + b * gr, u: o + h * gr }, l: tl, o: to, r: tl + q.m[0] * gr, u: to + q.m[1] * gr } }, () => false);
}
function lege(e, T, anders, jetzt, fertig) {  // an seinen Platz; wechselte der Plan, gleitet es von dort, wo es eben war
  if (anders && !ruhig) { const war = e.lage || LAGE0; e.rest = { v: war.map((v, i) => v - T[i]), ab: jetzt }; const q = e.getBBox(), mx = q.x + q.width / 2, my = q.y + q.height / 2; e.rest.quer = Math.hypot(e.rest.v[0] * mx + e.rest.v[1], e.rest.v[0] * my + e.rest.v[2]) > WEIT; }
  if (e.rest) { if (e.rest.quer || e.classList.contains('taucht')) blass(e, !e.rest.quer || fertig && ruhig ? 1 : taucht((jetzt - e.rest.ab) / 340)); const s = (jetzt - e.rest.ab) / 1000, f = s >= RUHE || fertig && ruhig ? 0 : (1 + 13 * s) * Math.exp(-13 * s) * (1 - s / RUHE); if (f <= 0) e.rest = null; else T = T.map((v, i) => v + e.rest.v[i] * f); }
  setzeLage(e, T); return !!e.rest;
}
function ziehprobe(d) {  // "Prüf dich": dieselbe Rechnung wie an der Maus, hin und zurück durch alle Einteilungen, solange buehne.py die Bilder zählt
  const b = bretter().findLast(b => teilungVon(b.k)); if (!b) return melde({ art: 'ziehprobe', nr: d.nr, ok: false, grund: 'keine Tafel' }); const ab = performance.now(), dauer = klemme(+d.ms || 2000, 200, 8000), plaene = new Set();
  const takt = () => {
    if (!teilungVon(b.k)) return; const t = (performance.now() - ab) / dauer, w = Math.min(b.r - b.l, 1500), h = b.u - b.o, s = t >= 1 ? 1 : .72 + .28 * Math.cos(t * 4 * Math.PI) + .12 * Math.sin(t * 6 * Math.PI); stelleTeilung(b.k, t >= 1 ? [b.l, b.o, b.r, b.u] : [b.l, b.o, b.l + w * s, b.o + h * (1.5 - .5 * s) * .8]);
    plaene.add(b.k.teilung.jetzt); if (t < 1) requestAnimationFrame(takt); else { vollende(b.k); melde({ art: 'ziehprobe', nr: d.nr, ok: true, plaene: plaene.size }); }
  }; requestAnimationFrame(takt);
}
async function vollende(k) {  // losgelassen: Was noch gleitet, kommt an
  while (k.teilung && k.isConnected && !k.classList.contains('weg') && aufBrett(k).some(e => e.rest)) { await new Promise(requestAnimationFrame); const d = k.dataset; if (stelleTeilung(k, [+d.l, +d.o, +d.r, +d.u]) === false) break; }
}
