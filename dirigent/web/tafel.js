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
  const striche = ['k', 's'].map(c => el('path', { d, class: `${c} ${klasse}` }, g)), lang = striche[0].getTotalLength(), fein = dauer !== undefined;
  for (const p of striche) { p.style.strokeDasharray = lang; p.style.strokeDashoffset = lang; }
  if (!ruhig && !still() && !fein) { const a = striche[0].getPointAtLength(0); fuehrt(a.x, a.y, a.x + 40, a.y + 40); await warte(170); }
  await ablauf(fein ? dauer : klemme(lang * .75, 260, 950), still, t => {
    const e = t < .5 ? 2 * t * t : 1 - 2 * (1 - t) ** 2;
    for (const p of striche) p.style.strokeDashoffset = lang * (1 - e);
    if (!still()) { const s = striche[0].getPointAtLength(lang * e); fuehre(s.x, s.y, still); }
  });
  for (const p of striche) p.style.strokeDasharray = 'none';
  return striche;
}

// -- Schrift ---------------------------------------------------------------------------------------------------------------
function setzeText(t, text) {  // x^2, x_1, A^{-1}: hoch und tief; ein _ mitten in einem Namen (max_runden) bleibt, was es ist
  let zurueck = 0, i = 0; const s = String(text), muster = /\^(?:\{([^}]*)\}|(\S))|(?<=(?:^|[^\p{L}\d_])\p{L})_(?:\{([^}]*)\}|([\p{L}\d]))(?![\p{L}\d])/gu;
  const dazu = (w, lage) => {
    if (!w) return; const e = el('tspan', {}, t); e.textContent = w; if (lage) e.setAttribute('style', 'font-size:.64em');
    const dy = lage - zurueck; if (dy) e.setAttribute('dy', (lage ? dy / .64 : dy) + 'em'); zurueck = lage;
  };
  for (const m of s.matchAll(muster)) { dazu(s.slice(i, m.index), 0); dazu(m[1] ?? m[2] ?? m[3] ?? m[4], m[0][0] === '^' ? -.42 : .2); i = m.index + m[0].length; }
  dazu(s.slice(i), 0);
}
function schrift(g, text, klasse = '') { const t = el('text', { class: klasse, 'font-size': 40 }, g); setzeText(t, text); t.style.clipPath = 'inset(-40% 110% -40% -10%)'; return t; }
const breit = t => t.getComputedTextLength() / 40;  // Breite in Schriftgrössen, solange die Schrift noch 40 misst
function stelleText(t, x, y, gr, anker = 'middle', platz = 0) {  // platz: so breit darf es höchstens werden, sonst wird die Schrift kleiner
  if (platz) gr = Math.min(gr, platz / Math.max(breit(t), .1));
  for (const [k, v] of [['x', x], ['y', y + gr * .34], ['font-size', gr], ['text-anchor', anker]]) t.setAttribute(k, v);
  return gr;
}
async function schreibe(t, still, dauer) { return schreibeAlle([t], still, dauer); }
async function schreibeAlle(texte, still, dauer) {  // mehrere Texte einer Zeile in einem Zug, der Stift läuft einmal darüber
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
function masse(f, g, hoechstens = 46) {  // Schriftgrösse und linke obere Ecke, damit f.m (Breite, Höhe in Schriftgrössen) mittig ins Feld passt
  const b = feld(f), gr = klemme(Math.min((b.r - b.l) / f.m[0], (b.u - b.o) / f.m[1]), 7, f.frei ? 400 : hoechstens * gross());
  g.stellen = {};
  return { ...b, gr, x: (b.l + b.r) / 2 - f.m[0] * gr / 2, y: (b.o + b.u) / 2 - f.m[1] * gr / 2, b: f.m[0] * gr, h: f.m[1] * gr };
}
async function ueberschrift(g, f, m, still) {
  if (!f.titel) return m.y;
  const t = schrift(g, f.text, 'titel'); stelleText(t, m.x, m.y + .62 * m.gr, m.gr * 1.08, 'start', m.b); await schreibe(t, still, eile(f.text.length, 11, 90, 300));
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
async function inhalt(g, k, l, o, r, u, gr, still) {  // Symbol und Zeilen, mittig
  const n = k.zeilen.length, hoch = (k.symbol ? 1.75 : 0) + n * 1.3, mx = (l + r) / 2; let y = (o + u) / 2 - hoch * gr / 2;
  if (k.symbol) { bild(g, k.symbol, mx, y + .85 * gr, gr * (n ? 1.45 : 1.9), still); y += 1.75 * gr; }
  const texte = k.zeilen.map((z, i) => { const t = schrift(g, z); stelleText(t, mx, y + (i + .5) * 1.3 * gr, gr, 'middle', r - l - .7 * gr); return t; });
  for (const t of texte) await schreibe(t, still, eile(t.textContent.length, 8, 60, 170));
}
const spitzeVon = (x, y, w, s) => `M${x - Math.cos(w - .48) * s},${y - Math.sin(w - .48) * s}L${x},${y}L${x - Math.cos(w + .48) * s},${y - Math.sin(w + .48) * s}`;
const TINTEN = ['mint', 'gelb', 'blau', 'rot', 'weiss'];

// -- Formeln: Brüche, Wurzeln, Grenzen, Akzente, Matrizen; der Baum kommt aus dirigent/formel.py -------------------------------------
function messer(g) {  // misst Text in Schriftgrössen, einmal je Text
  const t = el('text', { 'font-size': 40, opacity: 0 }, g), schon = new Map();
  return { breite: s => { if (!schon.has(s)) { t.textContent = s; schon.set(s, t.getComputedTextLength() / 40); } return schon.get(s); }, fertig: () => t.remove() };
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
  const setze = (k, x, y, s) => { for (const q of k.zug) aus.zug.push(q.p ? { p: q.p.map(([a, b]) => [x + a * s, y + b * s]) } : { ...q, x: x + q.x * s, y: y + q.y * s, s: q.s * s }); hoch(k.auf * s - y, k.ab * s + y); };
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
    if (art === 'bruch') {
      const a = folge(k[1]), b = folge(k[2]), w = Math.max(a.w, b.w) * .86 + .3, x = aus.w + .1;
      setze(a, x + (w - a.w * .86) / 2, -.12 - a.ab * .86, .86); strich([x, 0], [x + w, -.02]); setze(b, x + (w - b.w * .86) / 2, .12 + b.auf * .86, .86); aus.w += w + .2;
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
    w.el = schrift(w.c, w.t.text, 'bunt hof'); const bt1 = breit(w.el) * gr, q = w.kasten;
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
      for (const a of andere) { if (k >= schon) return; if (trifft(a, o)) stoss(30); }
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

const TAFEL = {
  async tafel(g, f, still) {
    if (!f.text) return;
    const r = feld(f), t = schrift(g, f.text, 'titel'), k = klemme((f.kopf || 72) / devicePixelRatio / 72, .7, 2);
    if (!klassisch()) { stelleText(t, r.l + 26 * k, r.o + 36 * k, 27 * k, 'start', r.r - r.l - 120 * k); await schreibe(t, still, eile(f.text.length, 13, 140, 380)); return; }
    stelleText(t, r.l + 24 * k, r.o + 29 * k, 30 * k, 'start', r.r - r.l - 120 * k); await schreibe(t, still, eile(f.text.length, 13, 140, 380));
    const b = t.getComputedTextLength(); await ziehe(g, `M${r.l + 23 * k},${r.o + 52 * k}Q${r.l + 24 * k + b / 2},${r.o + 48 * k} ${r.l + 30 * k + b},${r.o + 50 * k}`, still, 130, 'strich');
  },
  async formel(g, f, still) {
    const b = feld(f), m = messer(g), k = formel(f.baum, m); m.fertig(); g.stellen = {};
    const gr = klemme(Math.min((b.r - b.l) / k.w, (b.u - b.o) / (k.auf + k.ab)), 8, f.frei ? 400 : 56 * gross()), x = (b.l + b.r) / 2 - k.w * gr / 2, y = (b.o + b.u) / 2 + (k.auf - k.ab) * gr / 2;
    const zeit = eile(k.w, 62, 160, 1100) / Math.max(k.w, 1), punkt = ([a, c]) => [x + a * gr, y + c * gr];
    for (const q of k.zug) {  // in der Reihenfolge, in der man es von Hand schriebe
      if (q.p) { const p = q.p.map(punkt); await ziehe(g, p.length > 6 ? glatt(p) : 'M' + p.map(v => v.map(n => n.toFixed(1)).join(',')).join('L'), still, 70, 'fein'); continue; }
      if (!q.t.trim()) continue;
      const t = schrift(g, '', 'bunt'); t.textContent = q.t; stelleText(t, x + q.x * gr, y + q.y * gr, q.s * gr, 'start'); await schreibe(t, still, Math.max(q.t.length * .5 * q.s * zeit, 18));
    }
  },
  async kasten(g, f, still) {
    const m = masse(f, g, 34); await rahmen(g, m.l, m.o, m.r, m.u, m.gr, still, 220); await inhalt(g, f, m.l, m.o, m.r, m.u, m.gr, still);
  },
  async matrix(g, f, still) {
    const box = feld(f), zahlen = f.zeilen, nz = zahlen.length, ns = zahlen[0].length; g.stellen = {};
    const name = f.text ? schrift(g, f.text, 'bunt') : null, zellen = zahlen.map(z => z.map(w => schrift(g, w)));
    const spalten = [...Array(ns).keys()].map(j => Math.max(.55, ...zellen.map(z => breit(z[j])))), luft = .95, rand = .62, vorn = name ? breit(name) + .4 : 0;
    const weite = vorn + 2 * rand + spalten.reduce((a, b) => a + b, 0) + luft * (ns - 1), hoch = nz * 1.5 + .25;
    const gr = klemme(Math.min((box.r - box.l) / weite, (box.u - box.o) / hoch), 8, f.frei ? 400 : 44 * gross()), mx = (box.l + box.r) / 2, my = (box.o + box.u) / 2;
    const l = mx - weite * gr / 2 + vorn * gr, r = mx + weite * gr / 2, o = my - hoch * gr / 2, u = my + hoch * gr / 2, k = .26 * gr;
    let x = l + rand * gr; const xs = spalten.map(b => { const m = x + b * gr / 2; x += (b + luft) * gr; return m; }), y = i => my + (i - (nz - 1) / 2) * 1.5 * gr;
    const ort = (i1, i2, j1, j2) => [xs[j1] - spalten[j1] * gr / 2 - .28 * gr, y(i1) - .66 * gr, xs[j2] + spalten[j2] * gr / 2 + .28 * gr, y(i2) + .66 * gr];
    for (let i = 0; i < nz; i++) { merke(g, `z${i + 1}`, ...ort(i, i, 0, ns - 1)); for (let j = 0; j < ns; j++) { merke(g, `s${j + 1}`, ...ort(0, nz - 1, j, j)); merke(g, `${i + 1},${j + 1}`, ...ort(i, i, j, j)); } }
    g.stellen.diag = [...Array(Math.min(nz, ns)).keys()].map(i => g.stellen[`${i + 1},${i + 1}`]);
    if (name) { stelleText(name, l - .4 * gr, my, gr, 'end'); await schreibe(name, still, 110); }
    await ziehe(g, `M${l + k},${o}L${l + 1},${o + 1}L${l},${u - 1}L${l + k + 1},${u}`, still, 110);
    for (const [i, z] of zellen.entries()) { z.forEach((t, j) => stelleText(t, xs[j], y(i), gr)); await schreibeAlle(z, still, eile(ns, 48, 80, 190)); }
    await ziehe(g, `M${r - k},${o}L${r - 1},${o + 1}L${r},${u - 1}L${r - k - 1},${u}`, still, 110);
    const n = f.trennung; if (n > 0 && n < ns) { const s = (xs[n - 1] + spalten[n - 1] * gr / 2 + xs[n] - spalten[n] * gr / 2) / 2; await ziehe(g, `M${s},${o + 3}L${s + 1},${u - 3}`, still, 120, 'duenn'); }
  },
  async tabelle(g, f, still) {
    const m = masse(f, g), gr = m.gr, xs = [m.x]; for (const b of f.spalten) xs.push(xs.at(-1) + b * gr);
    let y = await ueberschrift(g, f, m, still); const oben = y;
    for (const [i, zeile] of f.zeilen.entries()) {
      const h = f.hoehen[i] * gr, texte = [];
      zeile.forEach((z, j) => { z.forEach((w, n) => { const t = schrift(g, w, i === 0 ? 'bunt' : ''); stelleText(t, xs[j] + .5 * gr, y + h / 2 + (n - (z.length - 1) / 2) * 1.22 * gr, i === 0 ? gr * 1.02 : gr, 'start', xs[j + 1] - xs[j] - .7 * gr); texte.push(t); }); merke(g, `${i + 1},${j + 1}`, xs[j] + 2, y + 2, xs[j + 1] - 2, y + h - 2); });
      merke(g, `z${i + 1}`, m.x + 2, y + 2, xs.at(-1) - 2, y + h - 2);
      if (texte.length) await schreibeAlle(texte, still, eile(texte.reduce((a, t) => a + t.textContent.length, 0), 6, 130, 380));
      y += h;
      if (i === 0) await ziehe(g, `M${m.x},${y}Q${m.x + m.b / 2},${y - 1.5} ${xs.at(-1)},${y + .5}`, still, 170);
      else if (i < f.zeilen.length - 1) el('path', { class: 'haar', d: `M${m.x + .3 * gr},${y}H${xs.at(-1) - .3 * gr}` }, g);
    }
    for (let j = 0; j < f.spalten.length; j++) merke(g, `s${j + 1}`, xs[j] + 2, oben + 2, xs[j + 1] - 2, y - 2);
  },
  async liste(g, f, still) {
    const m = masse(f, g, 38), gr = m.gr; let y = await ueberschrift(g, f, m, still);
    for (const [i, e] of f.eintraege.entries()) {
      const h = (e.length * 1.3 + .55) * gr, my = y + (.275 + .65) * gr, x = m.x + .75 * gr, z = el('g', { class: 'zeichen' }, g);
      merke(g, `z${i + 1}`, m.x - 2, y + 1, m.x + m.b + 2, y + h - 1);
      if (f.art === 'haken') await ziehe(z, `M${x - .38 * gr},${my + .02 * gr}L${x - .1 * gr},${my + .32 * gr}L${x + .42 * gr},${my - .4 * gr}`, still, 110);
      else if (f.art === 'zahlen') { el('circle', { class: 'scheibe', cx: x, cy: my, r: .62 * gr }, z); const t = schrift(z, String(i + 1), 'dunkel'); stelleText(t, x, my, gr * .86); t.style.clipPath = 'none'; }
      else el('circle', { class: 'scheibe', cx: x, cy: my, r: .17 * gr }, z);
      const texte = e.map((w, n) => { const t = schrift(g, w); stelleText(t, m.x + 1.75 * gr, y + (.275 + .65 + n * 1.3) * gr, gr, 'start', m.b - 1.8 * gr); return t; });
      for (const t of texte) await schreibe(t, still, eile(t.textContent.length, 8, 110, 330));
      y += h;
    }
  },
  async balken(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, werte = f.werte, oben = await ueberschrift(g, f, m, still), l = m.x + (f.namen + .8 + (f.werte.some(w => w.wert < 0) ? f.zahl : 0)) * gr, r = m.x + m.b - f.zahl * gr;
    const hoch = Math.max(...werte.map(w => w.wert), 0), tief = Math.min(...werte.map(w => w.wert), 0), X = v => l + (v - tief) / (hoch - tief || 1) * (r - l), null0 = X(0);
    const zahl = (v, n) => { const [g1, k] = v.toFixed(n).split('.'); return g1.replace(/\B(?=(\d{3})+(?!\d))/g, '’') + (k ? '.' + k : '') + (f.einheit ? (f.einheit === '%' ? '%' : ' ' + f.einheit) : ''); };
    await ziehe(g, `M${null0},${oben + .1 * gr}L${null0 + .6},${m.y + m.h - .1 * gr}`, still, 120, 'duenn');
    for (const [i, w] of werte.entries()) {
      const c = el('g', { class: 'f-' + (w.farbe || (f.farbe || 'mint')) }, g), y = oben + (i * 2.1 + 1.15) * gr, b = X(w.wert), rechts = w.wert >= 0;
      merke(g, `z${i + 1}`, m.x - 2, y - .95 * gr, m.x + m.b + 2, y + .95 * gr);
      const n = schrift(g, (w.symbol ? w.symbol + ' ' : '') + w.name); stelleText(n, m.x + (f.namen + .4) * gr, y, gr, 'end', (f.namen + .3) * gr);
      const s = el('rect', { class: 'balken', y: y - .62 * gr, height: 1.24 * gr, rx: .32 * gr, x: Math.min(null0, b), width: 0 }, c), t = el('text', { class: 'bunt', 'font-size': gr, y: y + .34 * gr, 'text-anchor': rechts ? 'start' : 'end' }, c);
      n.style.clipPath = 'none';
      await ablauf(260, still, p => {
        const e = 1 - (1 - p) ** 3, x = null0 + (b - null0) * e; s.setAttribute('x', Math.min(null0, x)); s.setAttribute('width', Math.max(Math.abs(x - null0), 1));
        t.setAttribute('x', x + (rechts ? .4 : -.4) * gr); t.textContent = p < 1 ? zahl(w.wert * e, w.stellen) : w.zeige; fuehre(x, y, still);
      });
    }
  },
  async anteile(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, oben = await ueberschrift(g, f, m, still), h = m.y + m.h - oben, R = Math.min(4.3 * gr, h / 2 - .2 * gr), cx = m.x + R + .3 * gr, cy = oben + h / 2, summe = f.werte.reduce((a, w) => a + w.wert, 0);
    g.mehr = R * .24;  // so weit ragt der Ring über seine Linie hinaus
    let w0 = -Math.PI / 2; const lx = cx + R + 1.5 * gr, n = f.werte.length;
    for (const [i, w] of f.werte.entries()) {
      const farbe = w.farbe || TINTEN[i % 5], c = el('g', { class: 'f-' + farbe }, g), w1 = w0 + w.wert / summe * Math.PI * 2, ri = R * .74, luecke = n > 1 ? .035 : 0, P = (q, r) => `${(cx + Math.cos(q) * r).toFixed(2)},${(cy + Math.sin(q) * r).toFixed(2)}`;
      const a = w0 + luecke, z = Math.max(w1 - luecke, a + .01), bogen = z - a > Math.PI ? 1 : 0, d = n === 1 ? `M${P(-Math.PI / 2, ri)}A${ri},${ri} 0 1 1 ${P(Math.PI / 2, ri)}A${ri},${ri} 0 1 1 ${P(-Math.PI / 2, ri)}` : `M${P(a, ri)}A${ri},${ri} 0 ${bogen} 1 ${P(z, ri)}`;
      const s = el('path', { class: 'ring', d, 'stroke-width': R * .46, opacity: i >= 5 ? .55 : 1 }, c), lang = s.getTotalLength(), y = cy + (i - (n - 1) / 2) * 1.9 * gr;
      s.style.strokeDasharray = lang; s.style.strokeDashoffset = lang;
      merke(g, `z${i + 1}`, lx - .5 * gr, y - .9 * gr, m.x + m.b + 2, y + .9 * gr);
      await ablauf(klemme(w.wert / summe * 900, 90, 420), still, p => { s.style.strokeDashoffset = lang * (1 - p); const q = s.getPointAtLength(lang * p); fuehre(q.x, q.y, still); });
      el('circle', { class: 'scheibe', cx: lx, cy: y, r: .34 * gr, opacity: i >= 5 ? .55 : 1 }, c);
      const p = w.wert / summe * 100, t = schrift(g, `${w.symbol ? w.symbol + ' ' : ''}${w.name}`), v = schrift(c, (p < 1 ? '<1' : Math.round(p)) + '%', 'bunt');
      const bv = 2.6 * gr; stelleText(t, lx + .8 * gr, y, gr, 'start', m.x + m.b - lx - .9 * gr - bv); stelleText(v, m.x + m.b, y, gr, 'end'); await schreibeAlle([t, v], still, 130);
      w0 = w1;
    }
  },
  async zeitstrahl(g, f, still) {
    const m = masse(f, g, 38), gr = m.gr, oben = await ueberschrift(g, f, m, still), n = f.werte.length, h = m.y + m.h - oben, F = f.feld * gr, y = f.wechsel ? oben + h / 2 : oben + .95 * gr;
    const xs = f.werte.map((_, i) => m.x + F / 2 + i * (n > 1 ? (m.b - F) / (n - 1) : 0));
    await ziehe(g, `M${m.x},${y}L${m.x + m.b},${y - 1}`, still, 320, 'duenn'); await ziehe(g, spitzeVon(m.x + m.b, y - 1, 0, .6 * gr), still, 50, 'duenn');
    for (const [i, w] of f.werte.entries()) {
      const hinauf = f.wechsel && i % 2 === 1, c = el('g', { class: 'f-' + (w.farbe || 'mint') }, g), x = xs[i], vz = hinauf ? -1 : 1;
      const zeilen = [...(w.symbol ? ['*'] : []), 0, ...w.zeilen.map((_, k) => k + 1)], folge = hinauf ? [...zeilen].reverse() : zeilen, hoehe = k => k === '*' ? 1.7 : 1.25;
      el('circle', { class: 'scheibe', cx: x, cy: y, r: .34 * gr }, c); el('circle', { class: 'halo', cx: x, cy: y, r: .62 * gr }, c); fuehre(x, y, still);
      let ab = .95; const texte = [];
      for (const k of folge) {
        const my = y + vz * (ab + hoehe(k) / 2) * gr; ab += hoehe(k);
        if (k === '*') { bild(g, w.symbol, x, my, gr * 1.4, still); continue; }
        const t = schrift(k ? g : c, k ? w.zeilen[k - 1] : w.name, k ? '' : 'bunt'); stelleText(t, x, my, k ? gr * .92 : gr * 1.12, 'middle', F - .5 * gr); texte.push(t);
      }
      merke(g, `z${i + 1}`, x - F / 2 + 2, hinauf ? y - (ab + .1) * gr : y - .7 * gr, x + F / 2 - 2, hinauf ? y + .7 * gr : y + (ab + .1) * gr);
      for (const t of hinauf ? texte.reverse() : texte) await schreibe(t, still, eile(t.textContent.length, 9, 70, 170));
    }
  },
  async netz(g, f, still) {
    const m = masse(f, g, 34), gr = m.gr, oben = await ueberschrift(g, f, m, still), X = v => m.x + v * gr, Y = v => oben + v * gr, da = new Set(), offen = new Set(f.wege), linien = el('g', {}, g);
    for (const [i, k] of f.kaesten.entries()) {
      const c = el('g', { class: 'f-' + (k.farbe || f.farbe || 'mint') }, g), l = X(k.l), o = Y(k.o), r = X(k.l + k.b), u = Y(k.o + k.h); g.stellen[k.id] = { l, o, r, u, rand: true };
      if (f.faeden) { const [x, a, b] = f.faeden[i]; const p = el('path', { class: 'faden', d: `M${X(x)},${Y(a) + 2}V${Y(b)}` }, linien); if (!ruhig && !still()) p.animate([{ opacity: 0 }, {}], { duration: 400 }); }
      await rahmen(c, l, o, r, u, gr, still, 130); await inhalt(c, k, l, o, r, u, gr, still); da.add(i);
      for (const w of offen) if (da.has(w.von) && da.has(w.nach)) {
        offen.delete(w); const [a, b, c1] = [w.a, w.b, w.c].map(([x, y]) => [X(x), Y(y)]), wi = Math.atan2(b[1] - c1[1], b[0] - c1[0]);
        await ziehe(linien, `M${a}Q${c1} ${b}`, still, 120, 'weg-linie'); await ziehe(linien, spitzeVon(...b, wi, .62 * gr), still, 40, 'weg-linie');
        if (w.text) { const t = schrift(g, w.text, 'klein hof'); stelleText(t, X(w.tx), Y(w.ty), gr * .8, 'middle', w.tb * gr); await schreibe(t, still, eile(w.text.length, 8, 60, 140)); }
      }
    }
  },
  async feld(g, f, still) {
    const m = masse(f, g, 40), gr = m.gr, oben = await ueberschrift(g, f, m, still), b = f.zellb * gr, h = 2.1 * gr, n = f.zellen.length;
    await rahmen(g, m.x, oben, m.x + b * n, oben + h, gr, still, 220);
    for (let i = 1; i < n; i++) el('path', { class: 'haar kraeftig', d: `M${m.x + i * b},${oben + 2}V${oben + h - 2}` }, g);
    const texte = f.zellen.map((z, i) => { g.stellen[`z${i + 1}`] = { l: m.x + i * b + 4, o: oben + 4, r: m.x + (i + 1) * b - 4, u: oben + h - 4, rand: true }; const t = schrift(g, z); stelleText(t, m.x + (i + .5) * b, oben + h / 2, gr, 'middle', b - .5 * gr); return t; });
    await schreibeAlle(texte, still, eile(n, 50, 160, 480));
    f.zellen.forEach((_, i) => { const t = schrift(g, String(i), 'klein'); stelleText(t, m.x + (i + .5) * b, oben + h + .55 * gr, gr * .66); t.style.clipPath = 'none'; });
    for (const [i, z] of f.zeiger.entries()) {
      const c = el('g', { class: 'f-' + ['gelb', 'blau', 'rot', 'mint'][i] }, g), x = m.x + (z.index + .5) * b + (f.zeiger.filter((q, k) => k < i && q.index === z.index).length) * .5 * gr, y = oben + h + 1.1 * gr;
      await ziehe(c, `M${x},${y + 1.1 * gr}L${x + .5},${y}`, still, 90); await ziehe(c, spitzeVon(x + .5, y, -Math.PI / 2, .5 * gr), still, 40);
      if (z.text) { const t = schrift(c, z.text, 'bunt'); stelleText(t, klemme(x, m.x + breit(t) * gr / 2, m.x + m.b - breit(t) * gr / 2), y + 1.65 * gr, gr); await schreibe(t, still, 90); }
    }
  },
  async code(g, f, still) {
    const m = masse(f, g, 26), gr = m.gr, zh = 1.45 * gr, farben = [[/^(?:\/\/|#(?!include|define|if|endif)|--).*/, 'matt'], [/^(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')/, 'gelb'], [/^\d[\w.]*/, 'mint'], [/^[A-Za-z_]\w*/, ''], [/^\s+|^./su, '']];
    const worte = new Set('if else elif for while do switch case break continue return def class import from as with in is not and or lambda None True False try except finally raise yield int long short char float double void bool unsigned signed const static struct enum typedef sizeof new delete public private protected final null nullptr true false this self let var function async await export default template typename namespace using include define match fn mut impl pub use select where group order by insert update SELECT FROM WHERE GROUP ORDER BY JOIN ON AS'.split(' '));
    if (klassisch()) await rahmen(g, m.x, m.y, m.x + m.b, m.y + m.h, gr, still, 200); else el('rect', { class: 'flaeche', x: m.x, y: m.y, width: m.b, height: m.h, rx: 13 }, g);
    for (const [i, zeile] of f.zeilen.entries()) {
      const y = m.y + .55 * gr + (i + .5) * zh, nr = schrift(g, String(i + 1), 'code matt'); stelleText(nr, m.x + 1.5 * gr, y, gr * .8, 'end'); nr.style.clipPath = 'none';
      merke(g, `z${i + 1}`, m.x + 4, y - zh / 2 + 1, m.x + m.b - 4, y + zh / 2 - 1);
      if (!zeile.trim()) continue;
      const t = el('text', { class: 'code', 'font-size': 40 }, g); t.style.clipPath = 'inset(-40% 110% -40% -10%)';
      for (let rest = zeile; rest;) { const [r1, art] = farben.map(([r, a]) => [r.exec(rest), a]).find(q => q[0]), s = el('tspan', {}, t); s.textContent = r1[0]; const kl = art || (worte.has(r1[0]) ? 'blau' : ''); if (kl) s.setAttribute('class', 'c-' + kl); rest = rest.slice(r1[0].length); }
      stelleText(t, m.x + 2.3 * gr, y, gr, 'start', m.b - 2.8 * gr); await schreibe(t, still, eile(zeile.trim().length, 7, 60, 260));
    }
  },
  async skizze(g, f, still) {
    const m = masse(f, g, 34), gr = m.gr, oben = await ueberschrift(g, f, m, still), [bx, by, bb, bh] = f.box, rx = f.rand * gr, ry = f.rand * .7 * gr, mal = Math.min((m.b - 2 * rx) / bb, (m.y + m.h - oben - 2 * ry) / bh);
    const x0 = m.x + (m.b - bb * mal) / 2, y0 = oben + (m.y + m.h - oben - bh * mal) / 2, P = ([x, y]) => [x0 + (x - bx) * mal, y0 + (y - by) * mal], S = p => p.map(v => v.toFixed(1)).join(','), hin = [], woerter = [], flaechen = [];
    const linie = (a, b) => { const n = Math.max(2, Math.hypot(b[0] - a[0], b[1] - a[1]) / 9); for (let i = 0; i <= n; i++) hin.push([a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n]); };
    const grund = (c, d) => { const p = el('path', { class: 'grund', d }, c); if (!ruhig && !still()) p.animate([{ opacity: 0 }, {}], { duration: 300 }); };
    for (const t of f.teile) {
      const c = el('g', { class: 'f-' + (t.farbe || f.farbe || 'mint') }, g), p = t.punkte.map(P), a = p[0], b = p.at(-1), r = t.r * mal, von = hin.length; let mitte = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], innen = 0;
      const strich = async (d, dauer) => { for (const s of await ziehe(c, d, still, dauer)) if (t.gestrichelt) { s.classList.add('gestrichelt'); s.style.strokeDasharray = ''; } };
      if (t.art === 'text') { woerter.push({ t, c, frei: true, orte: [a], anker: [a] }); continue; }
      if (t.art === 'punkt') { for (const q of p) { el('circle', { class: 'scheibe', cx: q[0], cy: q[1], r: .24 * gr }, c); hin.push(q); fuehre(...q, still); await ablauf(60, still, () => {}); } mitte = a; }
      if (t.art === 'linie' || t.art === 'pfeil') {
        await strich(p.length > 3 ? glatt(p) : 'M' + p.map(S).join('L'), 170);
        if (p.length > 3) { const w = c.querySelector('path'), l = w.getTotalLength(); for (let d = 0; d <= l; d += 9) { const q = w.getPointAtLength(d); hin.push([q.x, q.y]); } } else p.slice(1).forEach((q, i) => linie(p[i], q));
        if (t.art === 'pfeil') { const v = p.at(-2); await ziehe(c, spitzeVon(...b, Math.atan2(b[1] - v[1], b[0] - v[0]), .62 * gr), still, 50); }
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
    await beschrifte(woerter, hin, flaechen, m, oben, gr, still);
  },
  async matrixprodukt(g, f, still) {
    g.stellen = {};
    // Zeile mal Spalte zum Zusehen: Die Zeile von A und die Spalte von B leuchten, darunter steht die Rechnung, das Ergebnis fliegt an seinen Platz
    const box = feld(f), txt = v => String(+Number(v).toPrecision(6)).replace('-', '−'), M = [f.a, f.b, f.c].map(m => m.map(z => z.map(txt))), marken = el('g', {}, g);
    const T = M.map(m => m.map(z => z.map(w => schrift(g, w)))), luft = .95, rand = .62;
    const sp = T.map(m => m[0].map((_, j) => Math.max(.55, ...m.map(z => breit(z[j]))))), mb = sp.map(s => 2 * rand + s.reduce((a, b) => a + b, 0) + luft * (s.length - 1)), nz = Math.max(f.a.length, f.b.length);
    const kopf = f.text ? klemme((box.u - box.o) * .11, 26, 48) : 0, gr = klemme(Math.min((box.r - box.l) / (mb[0] + mb[1] + mb[2] + 2.6), (box.u - box.o - kopf) / (nz * 1.5 + 2.4)), 9, f.frei ? 400 : 42 * gross());
    let l = (box.l + box.r) / 2 - (mb[0] + mb[1] + mb[2] + 2.6) * gr / 2; const my = box.o + kopf + (box.u - box.o - kopf - 2 * gr) / 2, unten = box.u - .95 * gr;
    if (f.text) { const t = schrift(g, f.text); stelleText(t, box.l + 6, box.o + kopf * .42, kopf * .6, 'start'); await schreibe(t, still, 260); }
    const ort = T.map((m, q) => { const links = l; let x = l + rand * gr; const xs = sp[q].map(b => { const c = x + b * gr / 2; x += (b + luft) * gr; return c; }); l += (mb[q] + 1.3) * gr; return { l: links, r: links + mb[q] * gr, xs, y: i => my + (i - (m.length - 1) / 2) * 1.5 * gr, h: (m.length * 1.5 + .25) * gr }; });
    const klammer = async p => { const k = .26 * gr, o = my - p.h / 2, u = my + p.h / 2; await ziehe(g, `M${p.l + k},${o}L${p.l + 1},${o + 1}L${p.l},${u - 1}L${p.l + k + 1},${u}`, still, 130); await ziehe(g, `M${p.r - k},${o}L${p.r - 1},${o + 1}L${p.r},${u - 1}L${p.r - k - 1},${u}`, still, 130); };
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
    const box = feld(f), m1 = klemme(Math.min((box.r - box.l) / 480, (box.u - box.o) / 330), f.frei ? .5 : 1, 2.4 * gross()), alle = [...f.kurven.flatMap(k => k.stuecke.flat()), ...(f.marken || []).map(m => [m.x, m.y])], spanne = i => { const v = alle.map(p => p[i]), a = Math.min(...v), b = Math.max(...v), d = Math.max(b - a, Math.abs(b) * 1e-6, 1e-6), m = (a + b) / 2; return [m - d * .57, m + d * .57]; };
    const [x0, x1] = spanne(0), [y0, y1] = spanne(1), l = box.l + 16, r = box.r - 16, o = box.o + (f.text ? 34 * m1 : 14), u = box.u - 16;
    const X = x => l + (x - x0) / (x1 - x0) * (r - l), Y = y => u - (y - y0) / (y1 - y0) * (u - o), ax = Y(klemme(0, y0, y1)), ay = X(klemme(0, x0, x1));
    if (f.text) { const t = schrift(g, f.text); stelleText(t, box.l + 18, box.o + 17 * m1, 17 * m1, 'start'); await schreibe(t, still, 220); }
    await ziehe(g, `M${l},${ax}L${r},${ax - 1}L${r - 8},${ax - 6}L${r},${ax - 1}L${r - 8},${ax + 5}`, still, 220, 'duenn');
    await ziehe(g, `M${ay},${u}L${ay + 1},${o}L${ay - 5},${o + 8}L${ay + 1},${o}L${ay + 6},${o + 8}`, still, 200, 'duenn');
    const schritt = d => { const p = 10 ** Math.floor(Math.log10(d / 4)), q = d / 4 / p; return p * (q < 1.5 ? 1 : q < 3.5 ? 2 : q < 7.5 ? 5 : 10); }, zahl = v => String(+v.toPrecision(6));
    const zahlen = el('g', {}, g), breit40 = t => t.getComputedTextLength(); g.stellen = {};
    const vergeben = (f.marken || []).map(m => [X(m.x), Y(m.y), 12, 12]), gn = 15.5 * m1, frei = (x, y, b, h) => !vergeben.some(v => Math.abs(v[0] - x) < (v[2] + b) / 2 + 3 && Math.abs(v[1] - y) < (v[3] + h) / 2);
    if (f.x_name) { const t = schrift(g, f.x_name, 'klein hof'), y = ax + (ax + 2 * gn < box.u ? 1.15 : -1) * gn; stelleText(t, r, y, gn, 'end', (r - l) * .6); await schreibe(t, still, 90); const b = breit40(t); vergeben.push([r - b / 2, y, b, 1.2 * gn]); }
    if (f.y_name) { const t = schrift(g, f.y_name, 'klein hof'), vz = ay < (l + r) / 2 ? 1 : -1, y = o + .2 * gn; stelleText(t, ay + vz * .8 * gn, y, gn, vz > 0 ? 'start' : 'end', (r - l) * .6); await schreibe(t, still, 90); const b = breit40(t); vergeben.push([ay + vz * (.8 * gn + b / 2), y, b, 1.2 * gn]); }
    for (const [a, b, waag] of [[x0, x1, true], [y0, y1, false]]) for (let s = schritt(b - a), i = Math.ceil(a / s), n = 0; i * s <= b && n < 14; i++, n++) {
      const v = i * s; if (!i) continue; const px = waag ? X(v) : ay, py = waag ? ax : Y(v); if (waag ? px > r - 14 : py < o + 14) continue;
      el('path', { class: 's duenn', d: waag ? `M${px},${py - 4}L${px},${py + 4}` : `M${px - 4},${py}L${px + 4},${py}` }, zahlen);
      const gz = 14 * m1, unten = py + 1.2 * gz < box.u - 4, links = px - 2.5 * gz > box.l, bz = zahl(v).length * .5 * gz, zx = waag ? px : px + (links ? -.75 * gz - bz / 2 : .75 * gz + bz / 2), zy = waag ? py + (unten ? 1.2 : -1.2) * gz : py;
      if (!frei(zx, zy, bz, gz)) continue; vergeben.push([zx, zy, bz, gz]); const t = schrift(zahlen, zahl(v), 'klein hof');
      stelleText(t, waag ? px : px + (links ? -.75 : .75) * gz, waag ? py + (unten ? 1.2 : -1.2) * gz : py, gz, waag ? 'middle' : links ? 'end' : 'start'); t.style.clipPath = 'none';
    }
    const linien = f.kurven.map(k => k.stuecke.map(s => s.map(([x, y]) => [X(x), Y(y)]))), alleP = linien.flat(2);
    // Ein Name kommt dorthin, wo keine Linie, keine Achse und kein anderer Name liegt; `orte`: Anker in der Reihenfolge der Vorliebe
    const namensplatz = (orte, b, h) => {
      let best = null, wenig = Infinity;
      for (const [n, [px, py]] of orte.entries()) for (const weit of [1, 1.7]) for (const [dx, dy] of [[-1, -.1], [-1, -1], [1, -1], [1, .9], [-1, .9], [0, -1.3], [0, 1.3]]) {
        const x = klemme(px + dx * (b / 2 + .7 * h * weit), box.l + b / 2 + 8, box.r - b / 2 - 8), y = klemme(py + dy * h * .95 * weit, box.o + (f.text ? 34 * m1 : 8) + h / 2, box.u - h / 2 - 4);
        const kosten = n * .8 + (weit - 1) * 2 + 6 * alleP.filter(([ax, ay]) => Math.abs(ax - x) < b / 2 + 5 && Math.abs(ay - y) < h * .7).length + (Math.abs(y - ax) < h * .8 ? 9 : 0) + (Math.abs(x - ay) < b / 2 + 6 ? 9 : 0)
          + 40 * vergeben.filter(v => Math.abs(v[0] - x) < (v[2] + b) / 2 + 4 && Math.abs(v[1] - y) < (v[3] + h) / 2 + 2).length;
        if (kosten < wenig) { wenig = kosten; best = [x, y]; }
      }
      vergeben.push([...best, b, h]); return best;
    };
    for (const [i, k] of f.kurven.entries()) {
      const c = el('g', { class: 'f-' + (k.farbe || ['mint', 'gelb', 'blau', 'rot'][i % 4]) }), p = linien[i]; g.insertBefore(c, zahlen);
      const punkte = p.flat(), y0f = klemme(ax, o, u);
      if (k.flaeche) for (const s of p) { const q = el('path', { class: 'grund kraeftig', d: `${s.length > 2 ? glatt(s) : `M${s[0]}L${s[1]}`}L${s.at(-1)[0]},${y0f}L${s[0][0]},${y0f}Z` }, c); if (!ruhig && !still()) q.animate([{ opacity: 0 }, { opacity: 0, offset: .5 }, {}], { duration: 1100 }); }
      if (k.linie) for (const s of p) await ziehe(c, s.length > 2 && !k.punkte ? glatt(s) : 'M' + s.join('L'), still, 650 * s.length / punkte.length);
      if (k.punkte) for (const [x, y] of punkte) { el('circle', { class: 'scheibe', cx: x, cy: y, r: (punkte.length > 40 ? 2.6 : 4.6) * m1 }, c); fuehre(x, y, still); await ablauf(klemme(500 / punkte.length, 8, 60), still, () => {}); }
      if (k.text) { const t = schrift(c, k.text, 'bunt hof'), gr = 16 * m1, b = breit(t) * gr, [x, y] = namensplatz([.97, .86, .74, .6, .45, .3, .16, .04].map(q => punkte[Math.round((punkte.length - 1) * q)]), b, 1.2 * gr); stelleText(t, x, y, gr); await schreibe(t, still, 160); }
    }
    for (const m of f.marken || []) {
      const x = X(m.x), y = Y(m.y); el('circle', { class: 'punkt', cx: x, cy: y, r: 4.5 * m1 }, g); if (!still()) fliege(x + 40, y + 40);
      if (m.text) { const t = schrift(g, m.text, 'hof'), gr = 16 * m1, b = breit(t) * gr, [tx, ty] = namensplatz([[x, y]], b, 1.2 * gr); stelleText(t, tx, ty, gr); await schreibe(t, still, 160); }
    }
  },
};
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
function setzeLage(e, T) {
  e.lage = T; if (e.parentNode === tafel) { e.setAttribute('transform', `matrix(${T[0]},0,0,${T[0]},${T[1]},${T[2]})`); return; }
  const x = parseFloat(e.style.left) || 0, y = parseFloat(e.style.top) || 0; e.style.transformOrigin = '0 0'; e.style.transform = `translate(${T[1] + (T[0] - 1) * x}px,${T[2] + (T[0] - 1) * y}px) scale(${T[0]})`;  // ein Schild
}
function setzeBrett(k, l, o, r, u) { Object.assign(k.style, { left: l + 'px', top: o + 'px', width: Math.max(r - l, 1) + 'px', height: Math.max(u - o, 1) + 'px' }); }
async function angelangt(k) {  // angekommen: scharf machen, was gerechnete Bilder sind, und den Satz wieder daruntersetzen
  for (const g of aufBrett(k)) if (g.modell && g.lage && Math.abs(g.lage[0] - 1) > .01) await g.modell.neueGroesse(g.lage);
  schichte(); if (blase.classList.contains('da')) legeDaneben(blase);
}
async function tafelGleitet(k, ziel, wege) {  // ziel: Feld der Tafel danach (null: im Verhältnis); wege: Zeichnung -> u
  const von = ['l', 'o', 'r', 'u'].map(n => +k.dataset[n]), bis = [ziel.l, ziel.o, ziel.r, ziel.u], start = new Map([...wege.keys()].map(e => [e, e.lage || LAGE0])), ende = new Map([...wege].map(([e, u]) => [e, danach3(u, start.get(e))]));
  nachVorn(k); ['l', 'o', 'r', 'u'].forEach((n, i) => { k.dataset[n] = bis[i]; }); k.gleitet = true; tafelBewegt();
  await ablauf(420, () => false, t => {
    const e = 1 - (1 - t) ** 3, mix = (a, b) => a.map((v, i) => v + (b[i] - v) * e); setzeBrett(k, ...mix(von, bis)); for (const [g, T] of ende) setzeLage(g, mix(start.get(g), T));
  });
  k.ab = performance.now(); k.gleitet = false; tafelBewegt(); await angelangt(k);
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
