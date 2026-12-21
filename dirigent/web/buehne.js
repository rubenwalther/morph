// Bühne: Figur, Sprechblase, Entwurfskarte und Zeichnungen über dem ganzen Bildschirm. Zeigt nur an, handelt nie.
// Alle Befehle kommen in echten Pixeln; hier wird auf Seitenpixel umgerechnet. Text geht nur über textContent hinein.
const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const figur = $('figur'), blob = figur.firstElementChild, blase = $('blase'), karte = $('karte'), tafel = $('tafel');
const ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches;
let schirm = { links: 0, oben: 0 }, sanft = { x: innerWidth - 110, y: innerHeight - 130, vx: 0, vy: 0 };
let ziel = { x: sanft.x, y: sanft.y }, zustand = 'idle', laeuft = false, vorige = 0, maus = { x: -999, y: -999 };
let arbeit = Promise.resolve(), kapitel = 0, heimweg = 0, blasenUhr = 0, schlaeft = false;
const HALTEN_MS = 60000;  // Zeichnungen verblassen nach einer Minute, wenn der Dirigent nichts anderes sagt
function verblassen(e, ms) { setTimeout(() => { e.classList.add('weg'); e.classList.remove('da'); setTimeout(() => e.remove(), 300); }, ms || HALTEN_MS); }
// Flächen, die Blase und Figur nicht verdecken sollen: seine Zeichnungen, ihre Schilder und die Kreise des Nutzers
function hindernisse() {
  return [...tafel.querySelectorAll('g:not(.weg):not(.fremd)'), ...document.querySelectorAll('.schild.da:not(.fremd), #chips.da .chip, #arbeit.an #arbeitsschild, #stoppuhr.da, #prompt.da')]
    .map(e => e.getBoundingClientRect()).filter(r => r.width > 0 && r.height > 0);
}
function ueberdeckt(l, o, b, h, hin) {
  return hin.reduce((s, r) => s + Math.max(0, Math.min(l + b, r.right) - Math.max(l, r.left)) * Math.max(0, Math.min(o + h, r.bottom) - Math.max(o, r.top)), 0);
}

const seite = (x, y) => [(x - schirm.links) / devicePixelRatio, (y - schirm.oben) / devicePixelRatio];
// Die Bühne liegt immer auf dem Bildschirm, auf dem er gerade arbeitet. Zeichnungen gehören zu ihrem Bildschirm: Wechselt die
// Bühne, verschwinden sie, bis sie wieder dort liegt (sonst stünde eine Liste plötzlich auf dem anderen Bildschirm).
const schirmName = () => `${schirm.links},${schirm.oben}`;
function nurHier() {
  for (const e of [...tafel.children, ...document.querySelectorAll('.schild')])
    if (e.dataset.schirm) e.classList.toggle('fremd', e.dataset.schirm !== schirmName());
}
const klemme = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b));
const warte = ms => new Promise(r => setTimeout(r, ms));

function takt(jetzt) {
  const dt = Math.min((jetzt - vorige) / 1000 || .016, .034); vorige = jetzt;
  for (let i = 0; i < 2; i++) {            // gedämpfte Feder, kurzes Überschwingen
    const h = dt / 2;
    sanft.vx += ((ziel.x - sanft.x) * 190 - sanft.vx * 22) * h; sanft.vy += ((ziel.y - sanft.y) * 190 - sanft.vy * 22) * h;
    sanft.x += sanft.vx * h; sanft.y += sanft.vy * h;
  }
  setze();
  laeuft = Math.hypot(ziel.x - sanft.x, ziel.y - sanft.y) > .3 || Math.hypot(sanft.vx, sanft.vy) > 3;
  if (laeuft) requestAnimationFrame(takt);  // sonst steht alles still und kostet nichts
}
function setze() {
  figur.style.transform = `translate(${sanft.x.toFixed(1)}px,${sanft.y.toFixed(1)}px)`;
  for (const k of [blase, karte]) if (k.classList.contains('da')) legeDaneben(k);
}
function legeDaneben(k) {
  // Rechts, links, oben oder unten neben der Figur: die Stelle, die am wenigsten von den Zeichnungen verdeckt
  const b = k.offsetWidth, h = k.offsetHeight, fig = { left: sanft.x - 62, right: sanft.x + 62, top: sanft.y - 62, bottom: sanft.y + 62 };
  const hin = [...hindernisse(), fig, fig, fig];  // die Figur zählt dreifach: der Text darf nie unter ihr liegen
  const seiten = [[sanft.x + 68, sanft.y - h / 2], [sanft.x - 68 - b, sanft.y - h / 2], [sanft.x - b / 2, sanft.y - 76 - h], [sanft.x - b / 2, sanft.y + 76]]
    .map(([l, o]) => [klemme(l, 16, innerWidth - b - 16), klemme(o, 16, innerHeight - h - 16)]);
  if (sanft.x >= innerWidth / 2) seiten.unshift(seiten.splice(1, 1)[0]);  // auf der rechten Hälfte lieber links
  let beste = seiten[0], wenig = Infinity;
  for (const [l, o] of seiten) { const u = ueberdeckt(l, o, b, h, hin); if (u < wenig - 1) { wenig = u; beste = [l, o]; } }
  k.style.left = beste[0] + 'px'; k.style.top = beste[1] + 'px';
  {  // die Zunge (Blase und Karte) zeigt immer zu Morph: Standard rechts neben der Figur, sonst links, oben oder unten
    const links = beste[0] + b <= sanft.x - 40, oben = !links && beste[1] + h <= sanft.y - 40;
    const unten = !links && !oben && beste[1] >= sanft.y + 40;
    k.classList.toggle('links', links); k.classList.toggle('oben', oben); k.classList.toggle('unten', unten);
  }
}
function nebenZeichnung(elemente) {
  // Nach dem Zeichnen: die Figur geht neben die Zeichnung, nicht darauf
  const r = elemente.map(e => e.getBoundingClientRect()).filter(q => q.width > 0);
  if (!r.length) return;
  const l = Math.min(...r.map(q => q.left)), rr = Math.max(...r.map(q => q.right)), o = Math.min(...r.map(q => q.top)), u = Math.max(...r.map(q => q.bottom));
  const y = (o + u) / 2, x = rr + 100 < innerWidth - 56 ? rr + 100 : l - 100 > 56 ? l - 100 : rr + 100;
  fliege(x, y > innerHeight - 160 ? o - 90 : y);
}
function fliege(x, y) {
  ziel = { x: klemme(x, 56, innerWidth - 56), y: klemme(y, 56, innerHeight - 56) };
  if (ruhig) { sanft = { ...ziel, vx: 0, vy: 0 }; return setze(); }
  if (!laeuft) { laeuft = true; vorige = performance.now(); requestAnimationFrame(takt); }
}
// Neben das Ziel, nicht darauf: man muss sehen, worum es geht.
function daneben(x, y) { fliege(x + (x > innerWidth - 170 ? -90 : 90), y + (y > innerHeight - 170 ? -72 : 72)); }
// Ruheplatz: der Rand in der Nähe der letzten Arbeit, weg von der Maus.
function heim(sofort) {
  clearTimeout(heimweg);
  heimweg = setTimeout(() => {
    if (zustand !== 'idle') return;
    const rand = 100, plaetze = [];
    for (const fx of [rand, innerWidth - rand]) for (const fy of [.3, .55, .8]) plaetze.push([fx, innerHeight * fy]);
    const wert = ([x, y]) => Math.hypot(x - sanft.x, y - sanft.y) + (Math.hypot(x - maus.x, y - maus.y) < 320 ? 5000 : 0);
    fliege(...plaetze.sort((a, b) => wert(a) - wert(b))[0]);
  }, sofort ? 0 : 3500);
}
function stuecke(text) {
  // Lange Texte wie Untertitel: Satz für Satz, höchstens etwa 120 Zeichen je Stück (21.12.: eine riesige Blase wirkte schlecht)
  const saetze = String(text).match(/[^.!?]+[.!?]+["»”)]*\s*|[^.!?]+$/g) || [String(text)], aus = [];
  for (const satz of saetze.map(x => x.trim()).filter(Boolean)) {
    if (aus.length && (aus.at(-1) + ' ' + satz).length <= 120) aus[aus.length - 1] += ' ' + satz; else aus.push(satz);
  }
  return aus;
}
function sage(text, rot) {
  clearTimeout(blasenUhr);
  const teile = text && String(text).length > 140 ? stuecke(text) : [text];
  const zeige = i => {
    const t = teile[i];
    blase.textContent = t || ''; blase.classList.toggle('rot', !!rot); blase.classList.toggle('da', !!t && !karte.classList.contains('da'));
    setze();
    if (!t) return;
    const dauer = teile.length > 1 ? Math.max(2400, t.length * 60) : Math.max(3500, t.length * 85);
    blasenUhr = setTimeout(() => (i + 1 < teile.length ? zeige(i + 1) : blase.classList.remove('da')), dauer);
  };
  zeige(0);
}
function setzeZustand(z) {
  zustand = z; blob.state = z;
  if (z === 'idle') heim(); else clearTimeout(heimweg);
}

// -- Zeichnen: Die Figur hält den Stift -------------------------------------------------------------------------------
function huepfer(z) { let s = z; return () => (s = (s * 16807) % 2147483647) / 2147483647 - .5; }
function weg(f, nr) {
  const r = huepfer(nr * 7919 + 11), [x, y] = seite(f.x ?? 0, f.y ?? 0), [x2, y2] = seite(f.x2 ?? 0, f.y2 ?? 0);
  const l = Math.min(x, x2), o = Math.min(y, y2), b = Math.abs(x2 - x), h = Math.abs(y2 - y);
  if (f.form === 'kreis') {                // wie von Hand: gut eine Umdrehung, leicht verzogen (Der Nutzer mag das Unperfekte, 21.12.)
    const cx = l + b / 2, cy = o + h / 2, rx = b / 2 + 12, ry = h / 2 + 10, p = [];
    for (let i = 0; i <= 44; i++) { const w = -2.2 + i / 44 * 6.75, q = 1 + i / 44 * .05 + r() * .008; p.push([cx + Math.cos(w) * rx * q, cy + Math.sin(w) * ry * q]); }
    return glatt(p);
  }
  if (f.form === 'rahmen') return `M${l - 6},${o - 5}L${l + b + 7},${o - 6}L${l + b + 6},${o + h + 7}L${l - 7},${o + h + 5}L${l - 6},${o - 8}`;
  if (f.form === 'freihand') return glatt(f.punkte.map(p => seite(...p)));
  const bx = (x + x2) / 2 - (y2 - y) * .08, by = (y + y2) / 2 + (x2 - x) * .08;
  if (f.form === 'pfeil') {
    const w = Math.atan2(y2 - by, x2 - bx), s = klemme(Math.hypot(x2 - x, y2 - y) * .22, 14, 26), e = d => `${x2 - Math.cos(w + d) * s},${y2 - Math.sin(w + d) * s}`;
    return `M${x},${y}Q${bx},${by} ${x2},${y2}L${e(.5)}L${x2},${y2}L${e(-.5)}`;
  }
  if (f.form === 'unterstrich') return glatt(Array.from({ length: 9 }, (_, i) => [x + (x2 - x) * i / 8, y + (y2 - y) * i / 8 + 4 + r() * 3]));
  return `M${x},${y}L${x2},${y2}`;
}
function glattZu(p) {  // geschlossener, überall glatter Pfad: Anfang und Ende treffen sich ohne Knick und ohne Überlappung
  const m = (a, b) => `${((a[0] + b[0]) / 2).toFixed(1)},${((a[1] + b[1]) / 2).toFixed(1)}`, n = p.length;
  let d = `M${m(p[n - 1], p[0])}`;
  for (let i = 0; i < n; i++) d += `Q${p[i][0].toFixed(1)},${p[i][1].toFixed(1)} ${m(p[i], p[(i + 1) % n])}`;
  return d + 'Z';
}
function glatt(p) {
  let d = `M${p[0][0].toFixed(1)},${p[0][1].toFixed(1)}`;
  for (let i = 1; i < p.length - 1; i++) d += `Q${p[i][0].toFixed(1)},${p[i][1].toFixed(1)} ${((p[i][0] + p[i + 1][0]) / 2).toFixed(1)},${((p[i][1] + p[i + 1][1]) / 2).toFixed(1)}`;
  return d + `L${p.at(-1)[0].toFixed(1)},${p.at(-1)[1].toFixed(1)}`;
}
async function zeichne(formen, halten, bleibt, k) {
  // k: das Kapitel beim Auftrag. Wischt ein neuer Auftrag vorher (kapitel++), bricht eine flüchtige Zeichnung ab; eine, die
  // stehen bleiben soll, wird sofort fertig gezeichnet, ohne Figur.
  const neu = [], wo = schirmName(), still = () => k !== kapitel; clearTimeout(heimweg);
  const markiere = e => { e.dataset.schirm = wo; if (bleibt) e.classList.add('bleibt'); };
  for (const [nr, f] of formen.entries()) {
    if (still() && !bleibt) return;
    if (f.form !== 'text') {
      const g = document.createElementNS(NS, 'g'), d = weg(f, nr + 1), striche = ['k', 's'].map(c => {
        const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('class', c); g.append(p); return p; });
      const lang = striche[0].getTotalLength();
      for (const p of striche) { p.style.strokeDasharray = lang; p.style.strokeDashoffset = lang; }
      markiere(g); tafel.append(g); verblassen(g, halten); neu.push(g);
      const dauer = ruhig || still() ? 0 : klemme(lang * .75, 260, 950), start = performance.now();
      if (dauer) { const anfang = striche[0].getPointAtLength(0); fliege(anfang.x + 40, anfang.y + 40); await warte(170); }
      for (let t = 0; t < 1;) {
        if (still() && !bleibt) return;
        t = dauer && !still() ? Math.min((performance.now() - start - 170) / dauer, 1) : 1; const e = t < .5 ? 2 * t * t : 1 - 2 * (1 - t) ** 2;
        for (const p of striche) p.style.strokeDashoffset = lang * (1 - e);
        if (!still()) { const s = striche[0].getPointAtLength(lang * e); fliege(s.x + 40, s.y + 40); }
        if (t < 1) await new Promise(requestAnimationFrame);
      }
    }
    if (f.text && (!still() || bleibt)) {
      const s = document.createElement('div'); s.className = 'schild'; s.textContent = f.text; markiere(s); document.body.append(s);
      const [x, y] = seite(f.x, f.y), [x2, y2] = f.x2 === undefined ? [x, y] : seite(f.x2, f.y2);
      const oben = Math.min(y, y2) - s.offsetHeight - 18, tx = f.form === 'pfeil' ? x : Math.min(x, x2), ty = f.form === 'pfeil' ? y + (y < y2 ? -40 : 12) : f.form === 'text' ? y : oben;
      s.style.left = klemme(tx, 8, innerWidth - s.offsetWidth - 8) + 'px'; s.style.top = klemme(ty < 8 ? Math.max(y, y2) + 18 : ty, 8, innerHeight - s.offsetHeight - 8) + 'px';
      s.classList.add('da'); verblassen(s, halten); neu.push(s);
    }
  }
  if (!still()) nebenZeichnung(neu);
  if (zustand === 'idle') heim();
}
function wische(nur) {
  // nur: "dirigent" (seine flüchtigen Zeichnungen; was stehen bleiben soll, bleibt), "nutzer" (Umkreisungen des Nutzers) oder leer (alles)
  if (nur !== 'nutzer') { kapitel++; arbeit = Promise.resolve(); }
  const alt = [...tafel.children, ...document.querySelectorAll('.schild')].filter(e =>
    !nur || ((nur === 'nutzer') === e.classList.contains('nutzer') && !(nur === 'dirigent' && e.classList.contains('bleibt'))));
  for (const e of alt) { e.classList.add('weg'); e.classList.remove('da'); }
  setTimeout(() => alt.forEach(e => e.remove()), 300);
}

// -- Umkreisen: Der Nutzer zeichnet mit der Maus, solange die Sprechtaste gehalten ist -------------------------------------
// Nur im Zeichenmodus fängt die Fläche die Maus (fast unsichtbarer Hintergrund, damit Windows Klicks hierher leitet).
const flaeche = $('flaeche'), NUTZER_HALTEN_MS = 30000;
let strich = null, strichPunkte = [];
function zeichenmodus(an) {
  flaeche.classList.toggle('an', !!an);
  if (!an && strich) strichEnde();
}
function strichPfad(p) { return glatt(p.length > 1 ? p : [p[0], [p[0][0] + 0.5, p[0][1] + 0.5]]); }
flaeche.addEventListener('pointerdown', e => {
  if (!flaeche.classList.contains('an') || e.button !== 0) return;
  e.preventDefault(); flaeche.setPointerCapture(e.pointerId);
  strichPunkte = [[e.clientX, e.clientY]];
  strich = document.createElementNS(NS, 'g'); strich.setAttribute('class', 'nutzer');
  for (const c of ['k', 'r']) { const p = document.createElementNS(NS, 'path'); p.setAttribute('class', c); strich.append(p); }
  tafel.append(strich); strichMalen();
});
flaeche.addEventListener('pointermove', e => {
  if (!strich) return;
  for (const ev of (e.getCoalescedEvents ? e.getCoalescedEvents() : [e])) {
    const [lx, ly] = strichPunkte[strichPunkte.length - 1];
    if (Math.hypot(ev.clientX - lx, ev.clientY - ly) >= 3) strichPunkte.push([ev.clientX, ev.clientY]);
  }
  strichMalen();
});
function strichMalen() { for (const p of strich.children) p.setAttribute('d', strichPfad(strichPunkte)); }
function strichEnde() {
  const g = strich, punkte = strichPunkte.slice(0, 2000).map(([x, y]) => [Math.round(x), Math.round(y)]);
  strich = null; strichPunkte = [];
  setTimeout(() => { g.classList.add('weg'); setTimeout(() => g.remove(), 300); }, NUTZER_HALTEN_MS);
  console.log('UMKREIS:' + JSON.stringify({ punkte, dpr: devicePixelRatio }));  // buehne.py leitet das ans Hauptprogramm
}
flaeche.addEventListener('pointerup', e => { if (strich) strichEnde(); });
// Seit 20.12. 23:58 liest das Hauptprogramm den Mausweg selbst (Maus-Hook) und schickt die Punkte in echten Pixeln.
function nutzerStrich(d) {
  if (!strich) {
    strich = document.createElementNS(NS, 'g'); strich.setAttribute('class', 'nutzer');
    for (const c of ['k', 'r']) { const p = document.createElementNS(NS, 'path'); p.setAttribute('class', c); strich.append(p); }
    tafel.append(strich);
  }
  strichPunkte = (d.punkte || []).map(([x, y]) => seite(x, y));
  if (strichPunkte.length) strichMalen();
  if (d.fertig) {
    const g = strich; strich = null; strichPunkte = [];
    setTimeout(() => { g.classList.add('weg'); setTimeout(() => g.remove(), 300); }, NUTZER_HALTEN_MS);
  }
}
flaeche.addEventListener('pointercancel', e => { if (strich) strichEnde(); });

// -- Rahmen um das Fenster, in dem er gerade handelt (echte Pixel; nur auf dem Bildschirm der Bühne) ---------------------
const arbeitBox = $('arbeit');
let arbeitRahmen = null;
function setzeArbeit(d) {
  arbeitRahmen = d && d.an ? d : null;
  if (d && typeof d.schild === 'string' && d.schild) $('arbeitsschild').textContent = d.schild;  // in der Sprache des Dirigenten
  zeigeArbeit();
}
function zeigeArbeit() {
  const r = arbeitRahmen;
  if (!r) { arbeitBox.classList.remove('an'); return; }
  const [l, o] = seite(r.links, r.oben), [re, u] = seite(r.rechts, r.unten);
  // nur den Teil auf diesem Bildschirm; liegt das Fenster ganz auf dem anderen, kein Rahmen
  const L = Math.max(l, 0), O = Math.max(o, 0), R = Math.min(re, innerWidth), U = Math.min(u, innerHeight);
  if (R - L < 24 || U - O < 24) { arbeitBox.classList.remove('an'); return; }
  Object.assign(arbeitBox.style, { left: L + 'px', top: O + 'px', width: (R - L) + 'px', height: (U - O) + 'px' });
  arbeitBox.classList.toggle('innen', O < 30);  // am oberen Rand: das Schild innen statt darüber
  arbeitBox.classList.add('an');
}

// -- Status-Chips: je Helfer des Schwarms Name und was er gerade tut ---------------------------------------------------
const chipsBox = $('chips'), CHIP_ZUSTAENDE = ['startet', 'arbeitet', 'wartet', 'fertig', 'fehler', 'gestoppt'];
let chipsUhr = 0;
function chips(liste) {
  clearTimeout(chipsUhr);
  liste = Array.isArray(liste) ? liste.slice(0, 8) : [];
  chipsBox.replaceChildren(...liste.map(c => {
    const d = document.createElement('div'), punkt = document.createElement('i'), n = document.createElement('b'), t = document.createElement('span');
    d.className = 'chip ' + (CHIP_ZUSTAENDE.includes(c && c.zustand) ? c.zustand : 'arbeitet');
    n.textContent = String((c && c.name) || ''); t.textContent = String((c && c.text) || '');
    d.append(punkt, n, t); return d;
  }));
  chipsBox.classList.toggle('da', liste.length > 0);
  // Sind alle fertig, angehalten oder gescheitert, verschwinden die Chips von selbst (auch wenn der Dirigent nichts mehr sagt)
  if (liste.length && liste.every(c => ['fertig', 'fehler', 'gestoppt'].includes(c && c.zustand)))
    chipsUhr = setTimeout(() => chipsBox.classList.remove('da'), 12000);
  for (const k of [blase, karte]) if (k.classList.contains('da')) legeDaneben(k);
}

// -- Stoppuhr für ein Video: vom Satzende bis zur ersten Aktion. Die angehaltene Zahl kommt vom Hauptprogramm (dieselbe wie
// bis_aktion_s im Protokoll); hier läuft nur die Anzeige dazwischen.
let promptUhr = 0;
const uhrBox = $('stoppuhr'), uhrZahl = $('uz'), uhrListe = $('ul'), uhrMedian = $('um');
let uhrStart = 0, uhrLauf = false;
const sek = v => Number(v).toFixed(2) + ' s';
const UHR_MAX_S = 120;  // Notbremse: kommt nie ein Halt, steht sie danach still (das Hauptprogramm setzt sie sonst selbst zurück)
function uhrTakt() {
  if (!uhrLauf) return;
  const s = (performance.now() - uhrStart) / 1000;
  if (s > UHR_MAX_S) { uhrLauf = false; uhrBox.classList.remove('laeuft'); uhrBox.classList.add('bereit'); uhrZahl.textContent = sek(0); return; }
  uhrZahl.textContent = sek(s); requestAnimationFrame(uhrTakt);
}
function stoppuhr(d) {
  if (!d.an) { uhrLauf = false; uhrBox.classList.remove('da'); return; }
  const z = ['laeuft', 'halt', 'bereit'].includes(d.zustand) ? d.zustand : 'bereit';
  uhrBox.classList.remove('laeuft', 'halt', 'bereit'); uhrBox.classList.add('da', z);
  if (z === 'laeuft') {
    uhrStart = performance.now() - Math.max(Number(d.seit_ms) || 0, 0);
    if (!uhrLauf) { uhrLauf = true; requestAnimationFrame(uhrTakt); }
  } else {
    uhrLauf = false;
    uhrZahl.textContent = z === 'halt' && Number.isFinite(Number(d.wert)) ? sek(d.wert) : sek(0);
  }
  const liste = Array.isArray(d.liste) ? d.liste.slice(-8) : [];
  uhrListe.replaceChildren(...liste.map(x => {
    const li = document.createElement('li'), t = document.createElement('span'), w = document.createElement('b');
    t.textContent = String((x && x.text) || ''); w.textContent = sek((x && x.s) || 0);
    if (x && x.fertig === false) li.className = 'nein';
    li.append(t, w); return li;
  }));
  if (typeof d.titel === 'string' && d.titel) uhrBox.querySelector('.t').textContent = d.titel;  // Sprache: vom Hauptprogramm
  uhrMedian.textContent = d.median == null ? '' : typeof d.median_text === 'string' ? d.median_text : `Median ${sek(d.median)} (${d.anzahl})`;  // Text in der Sprache: vom Hauptprogramm
}

const tu = {
  schirm: d => { schirm = d; nurHier(); zeigeArbeit(); sanft.x = klemme(sanft.x, 56, innerWidth - 56); sanft.y = klemme(sanft.y, 56, innerHeight - 56); fliege(sanft.x, sanft.y); if (zustand === 'idle') heim(true); },
  // Den Zustand bestimmt das Hauptprogramm (dirigent/figur.py) und schickt jede Änderung; hier wird nichts selbst zurückgesetzt.
  zustand: d => { setzeZustand(d.zustand); if (d.wort !== undefined) sage(d.wort, d.zustand === 'error' || d.zustand === 'stopped'); },
  pegel: d => { blob.level = d.wert; },
  flieg: d => { arbeit = arbeit.then(() => { daneben(...seite(d.x, d.y)); if (d.text) sage(d.text); if (zustand === 'idle') heim(); }); },
  sage: d => sage(d.text, d.rot),
  zeichne: d => { const k = kapitel; arbeit = arbeit.then(() => zeichne(d.formen, d.dauer_ms, !!d.bleibt, k)); },
  wischen: d => wische(d && d.nur),
  umkreisen: d => zeichenmodus(d.an),
  nutzer_strich: nutzerStrich,
  karte: d => {
    $('ka').textContent = d.aktion; $('kz').textContent = d.ziel; $('ki').textContent = d.inhalt; $('kh').textContent = d.hinweis;
    const b = $('kb'); b.style.transition = 'none'; b.style.transform = 'scaleX(0)';
    if (d.sekunden) { b.style.transform = 'scaleX(1)'; b.offsetWidth; b.style.transition = `transform ${d.sekunden}s linear`; b.style.transform = 'scaleX(0)'; }
    blase.classList.remove('da'); karte.classList.add('da'); setzeZustand('confirm'); fliege(innerWidth - 110, innerHeight * .6); setze();
  },
  karte_weg: () => { karte.classList.remove('da'); },  // den Zustand danach schickt das Hauptprogramm
  maus: d => { const [x, y] = seite(d.x, d.y); maus = { x, y }; if (zustand === 'idle' && !laeuft && Math.hypot(x - sanft.x, y - sanft.y) < 92) heim(true); },
  chips: d => chips(d.chips),
  arbeit: setzeArbeit,
  stoppuhr: stoppuhr,
  prompt: d => {  // Untertitel im Video: was der Nutzer gesagt hat, unten in der Mitte
    clearTimeout(promptUhr); const t = String(d.text || '').trim(), box = $('prompt');
    box.textContent = t ? `“${t.replace(/[.!?]+$/, '')}”` : ''; box.classList.toggle('da', !!t);
    if (t) promptUhr = setTimeout(() => box.classList.remove('da'), Math.max(5000, t.length * 90));
  },
  // Modus "immer zuhören": schmaler Magenta-Rand, solange er zuhört; leiser, solange er selbst spricht (dann gilt nur "Stopp")
  rand: d => { const r = $('rand'); r.classList.toggle('an', !!d.an); r.classList.toggle('leise', !!d.leise); },
  schlaf: d => { schlaeft = d.an; document.body.style.visibility = d.an ? 'hidden' : 'visible'; },
};
window.befehl = d => { const f = Object.hasOwn(tu, d.art) && tu[d.art]; if (f) f(d); else console.warn('unbekannt', d.art); };
blob.size = 120; setze(); addEventListener('resize', () => tu.schirm(schirm));
window.bereit = true;
