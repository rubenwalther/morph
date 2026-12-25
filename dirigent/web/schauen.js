// Zuschauen (dirigent/zuschauen.py) und "Wo malt die Bühne gerade?" (dirigent/darunter.py, Videomodus ohne Blinzeln). Aussehen aus dem Entwurf 9.2, Rand "Sternchen":
// Er setzt sich auf die obere Kante dessen, was er anschaut. Ein Sternchen läuft einmal darum herum, danach bleibt nur Licht an seiner Kante. Entdeckt er, worauf er gewartet hat,
// umrandet es die Stelle. Die Pille sagt, worauf er schaut, und geht nach ein paar Sekunden von selbst: Ein Klick auf "Beenden" oder auf den Tropfen "Anhalten" an ihm beendet es.
{
const box = document.createElement('div'), kante = document.createElement('div'), pille = document.createElement('div'), bild = document.createElementNS(NS, 'svg');
box.id = 'schau'; kante.className = 'kante'; pille.className = 'pille'; bild.id = 'schaurand'; for (const e of [box, bild]) e.setAttribute('aria-hidden', 'true');
const svg = (art, werte) => { const e = document.createElementNS(NS, art); for (const [k, v] of Object.entries(werte)) e.setAttribute(k, v); bild.append(e); return e; };
// data-ring: so weit neben der Linie malt noch etwas (der Stern, der auf ihr läuft), für "decke"
const linieDunkel = svg('path', { class: 'dunkel', pathLength: 1, 'data-ring': 28 }), linieHell = svg('path', { class: 'hell', pathLength: 1, 'data-ring': 28 }), stern = svg('g', { class: 'stern' });
// derselbe Stern wie im Entwurf: zwei lange, zwei kurze Strahlen, spitz auslaufend
const strahlen = (L, K, d) => { let s = `M0,${-L}`; for (const [ex, ey] of [[K, 0], [0, L], [-K, 0], [0, -L]]) { const q = Math.atan2(ey, ex) - Math.PI / 4; s += `Q${(Math.cos(q) * d).toFixed(2)},${(Math.sin(q) * d).toFixed(2)} ${ex},${ey}`; } return s + 'Z'; };
for (const [d, k] of [[strahlen(26, 20, 5.5), 'saum'], [strahlen(22, 15.4, 3.3), 'licht']]) { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('class', k); stern.append(p); }
const zeile = document.createElement('span'), was = document.createElement('b'), wozu = document.createElement('small'), knopf = document.createElement('div');
zeile.append(was, wozu); knopf.className = 'knopf'; knopf.dataset.tue = JSON.stringify({ was: 'schau_zu' }); pille.append(zeile, knopf); box.append(kante, pille); document.body.append(box, bild);

const PILLE_MS = 7000, FUND_MS = 5200, sm = x => { x = klemme(x, 0, 1); return x * x * (3 - 2 * x); };
let schaut = null, sitz = null, lauf = 0, pillenUhr = 0, sitzt = false, frei = false;  // sitzt: er sitzt dort oder fliegt eben hin; frei: Der Nutzer hat ihn von dort weggezogen
const rahmenVon = d => { const [l, o] = seite(d.kasten[0], d.kasten[1]), [r, u] = seite(d.kasten[2], d.kasten[3]); return { l: Math.max(l, 0), o: Math.max(o, 0), r: Math.min(r, innerWidth), u: Math.min(u, innerHeight) }; };
// Wo er sitzt. Reicht das Fenster bis ganz oben, hängt er klein am oberen Rand, links von den Knöpfen des Fensters. Füllt es den ganzen Bildschirm (Film, Spiel), rückt er klein in die Ecke
function sitzPlatz() {
  if (flug) return null;  // Aurora bleibt daheim: Das Licht liegt dann unter ihr, der Stern läuft trotzdem einmal um das Fenster
  const q = rahmenVon(schaut), g = Math.max(1, mass), eng = q.o < 64 * g || schaut.voll;
  if (q.r - q.l < 60 || q.u - q.o < 40) return null;
  if (schaut.voll) return { x: innerWidth - 40, y: 40, eng, q };
  return eng ? { x: Math.max(q.r - 196, q.l + 40), y: q.o + 25, eng, q } : { x: Math.max(q.r - 104 * g, q.l + 44 * g), y: q.o - 27 * g, eng, q };  // sein Boden liegt genau auf der Kante
}
function setzDich(sofort) {
  const hatte = !!sitz; sitz = schaut && schaut.kasten && !frei ? sitzPlatz() : null; if (!sitz) steh();
  legeKante(); if (sitz) { if (sofort || zustand === 'idle') setz(); } else if (hatte && zustand === 'idle') heim(true);  // das Fenster ist weg oder verdeckt: Er bleibt nicht in der Luft hängen
}
// Klein und blass ist er nur, solange er wirklich dort sitzt. Geht er zeichnen, zur Karte oder an die Tafel, ist er dort wie immer, und die Pille bleibt nicht an ihm hängen
function setz() {
  if (abseits) return;  // weggeschickt: Nur das Licht an der Fensterkante sagt noch, dass er zuschaut
  if (!sitz || platzBelegt()) { steh(); return heimBisher(); } clearTimeout(heimweg); sitzt = true; regung(); amSitz = sitz.eng; klein(); figur.classList.toggle('blass', !!schaut.voll); fliege(sitz.x, sitz.y);
}
sitztDort = () => sitzt;
function steh() { if (schaut) pilleWeg(); if (!sitzt && !amSitz) return; sitzt = amSitz = false; klein(); figur.classList.remove('blass'); regung(); }
pilleWeg = () => { clearTimeout(pillenUhr); pille.classList.remove('da'); };
const platzBelegt = () => { const g = figurMass(); return ueberdeckt(sitz.x - 40 * g, sitz.y - 34 * g, 80 * g, 60 * g, [...bretter().map(b => ({ left: b.l, right: b.r, top: b.o, bottom: b.u })), ...[...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)')].map(e => e.getBoundingClientRect())]) > 0; };  // dort steht gerade eine Tafel
weggezogen = () => { if (!schaut || sitz && Math.hypot(ziel.x - sitz.x, ziel.y - sitz.y) < 70) return; frei = true; sitz = null; steh(); legeKante(); };  // bis er etwas Neues anschaut, bleibt er, wo man ihn hinstellt
// Liegt das Fenster gerade unter einem anderen, ist minimiert oder auf dem anderen Bildschirm: Dann leuchtet die Kante unter ihm selbst, wo immer er ist
function legeKante() {
  kante.classList.toggle('da', !!schaut && !schaut.voll); if (!schaut) return;
  if (!sitz) { Object.assign(kante.style, { left: sanft.x - 56 + 'px', top: sanft.y + 29 * figurMass() + 'px', width: '112px' }); return kante.style.setProperty('--m', '50%'); }
  const { l, o, r } = sitz.q, a = l + 8, b = r - 8, m = klemme((sitz.x - a) / Math.max(b - a, 1), .02, .98) * 100;
  Object.assign(kante.style, { left: a + 'px', top: Math.max(o, 2) + 'px', width: Math.max(b - a, 0) + 'px' }); kante.style.setProperty('--m', m.toFixed(1) + '%');
}
function pillenOrt(m) {  // neben ihm, wenn er bei m ist
  const b = pille.offsetWidth, h = pille.offsetHeight, g = Math.max(figurMass(), 1), links = m.x - 64 * g - b, left = Math.round(links < 8 ? m.x + 64 * g : links), top = Math.round(klemme(m.y - 5 - h / 2, 8, innerHeight - h - 8)); return { left, top, right: left + b, bottom: top + h, width: b, height: h };
}
pilleDa = () => pille.classList.contains('da') ? pillenOrt(ziel) : null;
function legePille() { if (!pille.classList.contains('da')) return; const q = pillenOrt(sanft); pille.style.transform = `translate(${q.left}px,${q.top}px)`; }
function zeigePille(d, ms) {
  was.textContent = String(d.satz || ''); wozu.textContent = String(d.was || ''); wozu.hidden = !d.was; knopf.textContent = String(d.knopf || ''); knopf.hidden = !d.knopf;
  pille.classList.toggle('da', !!d.satz && !karte.classList.contains('da')); legePille(); clearTimeout(pillenUhr); if (d.satz) pillenUhr = setTimeout(() => pille.classList.remove('da'), ms); legeAlle();  // steht sein Satz schon da, macht er Platz
}
// Einmal rundherum. ganz: Die Linie bleibt einen Moment stehen (er hat etwas entdeckt), sonst geht sie gleich wieder
let ganzer = false;  // umrandet er gerade etwas Entdecktes?
function umlauf(q, rund, s, ganz) {
  const nr = ++lauf; ganzer = ganz; const start = klemme(ganz ? (q.l + q.r) / 2 : sitz ? sitz.x : (q.l + q.r) / 2, q.l + 24, q.r - 24), r = Math.min(rund, (q.r - q.l) / 2, (q.u - q.o) / 2);
  const d = `M${start},${q.o}H${q.r - r}A${r},${r} 0 0 1 ${q.r},${q.o + r}V${q.u - r}A${r},${r} 0 0 1 ${q.r - r},${q.u}H${q.l + r}A${r},${r} 0 0 1 ${q.l},${q.u - r}V${q.o + r}A${r},${r} 0 0 1 ${q.l + r},${q.o}Z`;
  linieDunkel.setAttribute('d', d); linieHell.setAttribute('d', d); const lang = linieHell.getTotalLength(), weg = () => { bild.classList.remove('da'); linieDunkel.setAttribute('d', ''); linieHell.setAttribute('d', ''); };
  bild.classList.add('da'); const matt = a => { linieDunkel.style.opacity = a; linieHell.style.opacity = a; }, bis = v => { for (const l of [linieDunkel, linieHell]) l.style.strokeDashoffset = 1 - v; }; matt(1);
  if (ruhig) { bis(1); stern.style.opacity = 0; if (!ganz) return weg(); setTimeout(() => nr === lauf && weg(), FUND_MS - 1200); return; }
  const t0 = performance.now();
  (function los(t) {
    if (nr !== lauf) return; const u = Math.max((t - t0) / 1000, 0), w = sm(u / s), p = linieHell.getPointAtLength(lang * w), stand = ganz ? 3.2 : .12; bis(w);
    stern.style.opacity = u < s + .16 ? 1 : 0; stern.setAttribute('transform', `translate(${p.x.toFixed(1)},${p.y.toFixed(1)}) rotate(${((.35 + u * 1.8) * 57.3).toFixed(1)}) scale(${(1 - sm((u - s) / .16)).toFixed(3)})`);
    matt(1 - sm((u - s - stand) / .55)); if (u < s + stand + .6) requestAnimationFrame(los); else weg();
  })(t0);
}
// Er kommt nach jeder Handlung auf seinen Platz zurück, nicht an den Rand des Bildschirms
const heimBisher = heim; heim = sofort => { heimBisher(sofort); if (sitz && !abseits) { clearTimeout(heimweg); heimweg = setTimeout(() => { if (zustand === 'idle' && !zeigtAuf && sitz) setz(); }, sofort ? 0 : 1200); } };
const setzeVorher = setze; setze = () => { if (griff && (sitzt || pille.classList.contains('da'))) steh(); setzeVorher(); legePille(); if (schaut && !sitz) legeKante(); };
const fliegeVorher = fliege; fliege = (x, y, rand) => { if (sitz && sitzt && (x !== sitz.x || y !== sitz.y)) steh(); fliegeVorher(x, y, rand); };  // irgendwohin sonst: Er sitzt nicht mehr
const hinderVorher = hindernisse; hindernisse = () => hinderVorher().concat(pilleDa() || []);  // sein Satz liegt neben ihr, nie darunter
schautZu = () => !!schaut;
// {an, kasten (echte Pixel, das Fenster), voll, satz, was, knopf, neu}: neu heisst, er hat eben begonnen oder schaut jetzt woandershin; sonst rückt er nur mit dem Fenster mit
tu.zuschauen = d => {
  if (!d.an) { const war = schaut; schaut = sitz = null; frei = false; lauf++; bild.classList.remove('da'); linieHell.setAttribute('d', ''); linieDunkel.setAttribute('d', ''); setzDich(); if (d.satz) zeigePille(d, d.was ? 5000 : 2200); else pille.classList.remove('da'); if (war && zustand === 'idle') heim(true); return; }
  const neu = !!d.neu || !schaut, davor = schaut && schaut.kasten; if (!schaut || d.satz) frei = false; schaut = d;
  if (!neu && !ganzer && JSON.stringify(davor) !== JSON.stringify(d.kasten)) { lauf++; bild.classList.remove('da'); }  // das Fenster wandert: Das Sternchen liefe sonst dort weiter, wo es war
  setzDich(neu); if (!neu) return;
  if (sitzt || !sitz && !frei && !ruht) zeigePille(d, PILLE_MS); if ((sitz || flug && d.kasten) && !d.voll) umlauf(sitz ? sitz.q : rahmenVon(d), 14, .95, false);
};
// {kasten oder nichts, satz, was}: Worauf er gewartet hat, ist da
tu.entdeckt = d => {
  if (Array.isArray(d.kasten) && d.kasten.length === 4) { const q = rahmenVon(d); if (q.r - q.l > 20 && q.u - q.o > 12) umlauf({ l: q.l - 9, o: q.o - 9, r: q.r + 9, u: q.u + 9 }, 11, .5, true); }
  if (d.satz) zeigePille(d, FUND_MS); if (tu.geschafft) tu.geschafft();
};
{ const alt = tu.schirm; tu.schirm = d => { alt(d); if (schaut) setzDich(true); }; }

// -- Wo malt die Bühne gerade? ----------------------------------------------------------------------------------------------------------
// Für ein Foto MIT ihr: Genau diese Stellen ersetzt das Programm durch das Fenster darunter. Darum keine Liste von Namen, sondern alles, was da ist und etwas malt: Kommt später etwas
// Neues auf die Bühne, zählt es von selbst mit. Lieber etwas zu gross als zu klein. Was nur aus einem Rand besteht (Arbeitsrahmen, Rand beim Zuhören), zählt als vier Streifen
const zahl = v => parseFloat(v) || 0, farblos = c => { const a = c === 'transparent' ? 0 : /^rgba\(.*,\s*([\d.e-]+)\)$/.exec(c)?.[1] ?? /\/\s*([\d.e-]+)\)$/.exec(c)?.[1]; return a !== undefined && +a <= .015; };  // die Fläche zum Umkreisen hat 0.8 Prozent Schwarz: Das sieht niemand, auch Claude nicht
function reichweite(schatten) {  // wie weit ein Schatten nach aussen und nach innen reicht
  const a = [0, 0, 0, 0]; let innen = 0; if (!schatten || schatten === 'none') return { a, innen };
  for (const t of schatten.split(/,(?![^(]*\))/)) { const [x = 0, y = 0, w = 0, s = 0] = (t.replace(/[a-z-]+\([^)]*\)/g, '').match(/-?[\d.]+px/g) || []).map(zahl), v = w + s; if (/inset/.test(t)) innen = Math.max(innen, v + Math.max(Math.abs(x), Math.abs(y))); else [v - x, v - y, v + x, v + y].forEach((q, i) => { a[i] = Math.max(a[i], q); }); }
  return { a, innen };
}
function gemalt() {
  const orte = new Map(), dpr = devicePixelRatio, dazu = (n, l, o, r, u) => {
    l = Math.max(l, 0); o = Math.max(o, 0); r = Math.min(r, innerWidth); u = Math.min(u, innerHeight); if (!(r - l > .2 && u - o > .2)) return;
    const k = [Math.floor(l * dpr), Math.floor(o * dpr), Math.ceil(r * dpr), Math.ceil(u * dpr)], a = orte.get(n); orte.set(n, a ? [Math.min(a[0], k[0]), Math.min(a[1], k[1]), Math.max(a[2], k[2]), Math.max(a[3], k[3])] : k);
  };
  const ring = (n, r, d, um) => { const [l, o, re, u] = [r.left - um, r.top - um, r.right + um, r.bottom + um]; dazu(n + '|o', l, o, re, r.top + d); dazu(n + '|u', l, r.bottom - d, re, u); dazu(n + '|l', l, o, r.left + d, u); dazu(n + '|r', r.right - d, o, re, u); };
  const gross = r => r.width > innerWidth * .7 && r.height > innerHeight * .7;
  function geh(e, n) {
    if (e.nodeType !== 1 || ['SCRIPT', 'STYLE', 'LINK', 'DEFS', 'defs', 'linearGradient', 'title'].includes(e.nodeName)) return; const s = getComputedStyle(e); if (s.display === 'none' || +s.opacity === 0) return;
    if (typeof e.malt === 'function') { const k = e.malt(); if (k) dazu(n, ...k); return; }  // eine Fläche über allem, die selbst weiss, wo gerade etwas auf ihr steht
    const r = e.getBoundingClientRect(), zuSehen = s.visibility === 'visible', unscharf = /blur\(([\d.]+)px/.exec(s.filter), um = 2 + (unscharf ? 3 * zahl(unscharf[1]) : 0) + (e.getAnimations && e.getAnimations().length ? 14 : 0);  // was sich gerade bewegt, steht beim nächsten Bild schon ein Stück weiter
    if (e.namespaceURI === NS && e.nodeName !== 'svg') {  // eine Form: ihr Kasten kennt die Strichstärke nicht
      if (e.nodeName === 'g' && !e.querySelector('[data-ring]')) { if (r.width || r.height) dazu(n, r.left - 14, r.top - 14, r.right + 14, r.bottom + 14); return; }
      if (e.nodeName === 'g') return [...e.children].forEach((k, i) => geh(k, `${n}.${i}`));
      if (zuSehen && (r.width || r.height)) e.dataset.ring ? ring(n, r, zahl(e.dataset.ring), zahl(e.dataset.ring)) : dazu(n, r.left - 14, r.top - 14, r.right + 14, r.bottom + 14); return;
    }
    const flaechig = r.width > 0 && r.height > 0, kinder = [...e.children, ...e.shadowRoot ? e.shadowRoot.children : []];
    const davor = ['::before', '::after'].some(p => { const q = getComputedStyle(e, p); return q.content !== 'none' && q.content !== 'normal' && q.display !== 'none'; });
    if (zuSehen && !flaechig && davor) dazu(n, r.left - 40, r.top - 40, r.right + 40, r.bottom + 40);  // selbst ohne Fläche, und trotzdem malt es: Wie weit, sagt niemand
    if (zuSehen && flaechig && e.nodeName !== 'svg') {
      const { a, innen } = reichweite(s.boxShadow), rand = Math.max(...['Top', 'Right', 'Bottom', 'Left'].map(w => s[`border${w}Style`] === 'none' || farblos(s[`border${w}Color`]) ? 0 : zahl(s[`border${w}Width`])));
      const schrift = [...e.childNodes].some(k => k.nodeType === 3 && k.nodeValue.trim());
      const voll = !farblos(s.backgroundColor) || s.backgroundImage !== 'none' || schrift || davor || ['CANVAS', 'IMG', 'VIDEO', 'INPUT'].includes(e.nodeName) || !!e.shadowRoot;
      if (voll) dazu(n, r.left - a[0] - um, r.top - a[1] - um, r.right + a[2] + um, r.bottom + a[3] + um); else if (rand || innen || a.some(v => v > 0)) ring(n, r, rand + innen + 2, Math.max(...a) + um);
    }
    const eigene = e.parentNode === document.body && gross(r) || e.id === 'zettel' || !flaechig && e.id !== 'figur';  // ein leerer Behälter über allem: Seine Kinder zählen einzeln, sonst zählt ein Ding als eines
    kinder.forEach((k, i) => geh(k, eigene ? `${n}/${k.id || k.dataset && (k.dataset.nr || k.dataset.name) || i}` : k.nodeName === 'DIRIGENT-AURORA' ? n + '|leib' : n));  // bei der Arbeit ist ihr Körper anderswo als ihr Platz: Zusammen wäre es der halbe Bildschirm
  }
  if (getComputedStyle(document.body).display !== 'none' && +getComputedStyle(document.body).opacity !== 0) [...document.body.children].forEach((e, i) => geh(e, e.id || `k${i}`));
  return [...orte].map(([n, k]) => [n, ...k]);
}
// ruhig: jetzt, und nochmals, wenn auch gemalt ist, was sich eben noch änderte. Was in diesem Augenblick wegging, steht sonst noch auf dem Bildschirm und fehlt in der Antwort
tu.decke = d => {
  const davor = gemalt(), sage2 = liste => melde({ art: 'decke', nr: d.nr, ok: true, decke: liste.slice(0, 600), ruhig: !!d.ruhig }); if (!d.ruhig) return sage2(davor);
  let fertig = false; const dann = () => { if (fertig) return; fertig = true; const jetzt = gemalt(), alt = new Map(davor.map(([n, ...k]) => [n, k])), aus = jetzt.map(([n, l, o, r, u]) => { const a = alt.get(n); alt.delete(n); return a ? [n, Math.min(l, a[0]), Math.min(o, a[1]), Math.max(r, a[2]), Math.max(u, a[3])] : [n, l, o, r, u]; }); sage2([...aus, ...[...alt].map(([n, k]) => ['-' + n, ...k])]); };
  requestAnimationFrame(() => requestAnimationFrame(dann)); setTimeout(dann, 120);
};
}
