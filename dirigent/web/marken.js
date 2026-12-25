// Marken: Kreis, Rahmen, Pfeil oder Unterstrich an einer Stelle auf dem Bildschirm. Zeigt Morph nacheinander auf mehrere Stellen, gleitet eine einzige
// Marke und verwandelt sich unterwegs, statt dass jedes Mal eine neue aufspringt. Woran sie haftet und wann sie weg muss, entscheidet dirigent/haften.py;
// hier wird nur gezeigt. Dazu die Wellen beim Klicken, die Spur beim Ziehen und die Figur je Modus.
// Diese Datei steht nach buehne.js im selben Modul und benutzt von dort seite, weg, ziehe, nebenZeichnung, blob, figur, tu und ruhig.
const marken = new Map(), PUNKTE = 144;  // Nummer -> Marke. Jede Form ist ein einziger Strich: Darum wird aus jeder jede, Punkt für Punkt
const GLEITEN_S = .5, FOLGEN_S = .2;    // so träge ist die Feder: zur nächsten Stelle ruhig, dem Fenster nach straff

function abtasten(d, form) {
  // Offene Formen laufen hin und auf sich selbst zurück. So ist jede eine Schleife, und ein Rahmen legt sich zum Strich zusammen, statt sich zu verknoten
  const p = el('path', { d }), lang = p.getTotalLength(), aus = new Float64Array(2 * PUNKTE), rund = form === 'kreis' || form === 'rahmen';
  for (let i = 0; i < PUNKTE; i++) { const u = i / (PUNKTE - 1), q = p.getPointAtLength(lang * (rund ? u : 1 - Math.abs(2 * u - 1))); aus[2 * i] = q.x; aus[2 * i + 1] = q.y; }
  return aus;
}
function pfadVon(m) {
  const f = m.form;
  if (f.form !== 'haken') return weg(f, m.nr);
  const [x, y] = seite(f.x, f.y); return `M${x - 13},${y + 1}Q${x - 8},${y + 5} ${x - 4},${y + 11}Q${x + 3},${y - 5} ${x + 16},${y - 13}`;
}
function linienzug(P) { let d = `M${P[0].toFixed(1)},${P[1].toFixed(1)}`; for (let i = 2; i < P.length; i += 2) d += `L${P[i].toFixed(1)},${P[i + 1].toFixed(1)}`; return d; }
function male(m, d) { for (const p of m.g.children) p.setAttribute('d', d); }
function kastenVon(f) {  // in Seitenpixeln
  const [x, y] = seite(f.x, f.y), [x2, y2] = f.x2 === undefined ? [x, y] : seite(f.x2, f.y2), l = Math.min(x, x2), o = Math.min(y, y2), r = Math.max(x, x2), u = Math.max(y, y2);
  return { left: l, top: o, right: r, bottom: u, width: Math.max(r - l, 1), height: Math.max(u - o, 1) };
}

// Eine Marke gehört zu ihrem Fenster. Liegt das auf dem Bildschirm, auf dem die Bühne gerade nicht ist, ist sie so lange nicht zu sehen, auch ihr Schild nicht:
// Das wird sonst an den Rand geklemmt und zeigte hier auf nichts
const woanders = m => { const q = kastenVon(m.form), x = (q.left + q.right) / 2, y = (q.top + q.bottom) / 2; return x < 0 || y < 0 || x > innerWidth || y > innerHeight; };
function hierOderDort(m) { farbe(m); if (m.schild) m.schild.classList.toggle('fremd', woanders(m)); if (m.lupe) for (const e of [m.lupe.e, m.lupe.a]) if (e) e.classList.toggle('fremd', woanders(m)); }

// Für die Platzsuche von Blase und Figur zählt, wo eine Marke hingeht, nicht wo sie gerade fliegt: Sonst läge der Satz am Ende auf dem Ziel
const markenZiele = () => [...marken.values()].filter(m => !m.fort && !woanders(m)).flatMap(m => [kastenVon(m.form), lupeFeld(m), antwortFeld(m)].filter(Boolean)).map(q => ({ left: q.left - 16, top: q.top - 16, right: q.right + 16, bottom: q.bottom + 16, width: q.width + 32, height: q.height + 32 }));

// -- Hinführen (dirigent/zeigen.py): Ein Strich auf einer vollen Seite genügt nie. Aus der Marke wächst ein Bild von eben, vergrössert, und legt sich darunter, darüber oder daneben, nie auf die Stelle
// selbst; ein Pfeil führt vom Bild zu ihr, und auf dem Bild steht dieselbe Marke noch einmal. Ohne Bild (eine Überschrift, kein Platz) kommt der Pfeil allein, länger. Alles gehört zur Marke: Es wandert,
// verschwindet und kommt wieder mit ihr. form.hin: wo der Text steht, in echten Pixeln. form.lupe: das Bild, der Ausschnitt x, y, x2, y2, mal, wie viel grösser es ist, ort, wohin es kommt, und striche.
// antwort: ganz kurz, was dort steht. Das liegt als Schild am Rand des Bildes, damit man es auch liest, wenn der Satz schon weiter ist. Aurora macht aus dem Bild ein Glas (aurora_lupe.js)
function lupeFeld(m) {  // in Seitenpixeln, auch schon bevor sie da ist: So fliegt die Figur nur einmal
  const q = m.form.lupe; if (!q) return null;
  const [l, o] = seite(q.ort[0], q.ort[1]), [r, u] = seite(q.ort[2], q.ort[3]), v = m.lupe ? m.lupe.von : m.form.von, p = devicePixelRatio, b = r - l, h = u - o;
  const x = klemme(l + (m.form.x - v[0]) / p, 8, innerWidth - b - 8), y = klemme(o + (m.form.y - v[1]) / p, 8, innerHeight - h - 8);
  return { left: x, top: y, right: x + b, bottom: y + h, width: b, height: h };
}
function antwortFeld(m) {  // das Schild: unter dem Bild, sonst darüber. Ist beides voll, sitzt es auf dem unteren Rand. Auch, bevor es da ist: So stellt sich die Figur gleich daneben
  const text = m.form.lupe && m.form.lupe.antwort, a = m.lupe && m.lupe.a, r = m.lupe ? m.lupe.r : lupeFeld(m); if (!text || !r) return null; const b = a ? a.offsetWidth : Math.min(420, 36 + 7.8 * text.length), h = a ? a.offsetHeight : 36, x = klemme((r.left + r.right) / 2 - b / 2, 8, innerWidth - b - 8), k = m.pfeil || m.form.hin ? kastenVon(m.form) : r, frei = y => y >= 8 && y + h <= unten() - 6 && (y > k.bottom || y + h < k.top - 4), y = [r.bottom + 9, r.top - h - 9].find(frei) ?? r.bottom - h / 2;
  return { left: x, top: y, right: x + b, bottom: y + h, width: b, height: h };
}
const aufSeite = (x, y) => [x * devicePixelRatio + schirm.links, y * devicePixelRatio + schirm.oben], pfadZu = (m, art, a, b) => weg({ form: art, x: a[0], y: a[1], x2: b[0], y2: b[1] }, m.nr);
function hinKasten(m) { const h = m.form.hin, dx = m.form.x - m.pfeil.von[0], dy = m.form.y - m.pfeil.von[1]; return kastenVon({ x: h[0] + dx, y: h[1] + dy, x2: h[2] + dx, y2: h[3] + dy }); }
function strichelAuf(g, warteMs) { if (!ruhig) for (const c of g.children) { const lang = c.getTotalLength(); c.animate([{ strokeDasharray: `${lang} ${lang}`, strokeDashoffset: lang }, { strokeDasharray: `${lang} ${lang}`, strokeDashoffset: 0 }], { duration: 300, delay: warteMs, fill: 'backwards', easing: 'cubic-bezier(.4,0,.3,1)' }); } }
function setzePfade(g, d) { if (g.children.length !== 2 * d.length) { g.replaceChildren(); for (const c of ['k', 's']) for (const w of d) el('path', { class: c, d: w }, g); } else [...g.children].forEach((c, n) => c.setAttribute('d', d[n % d.length])); }
function pfeilOrt(m) {  // zum Text auf der Seite, nie auf ihn: vom Rand des Bildes, sonst aus dem Freien darunter (ganz unten: darüber)
  const P = m.pfeil, k = hinKasten(m), r = m.lupe && m.lupe.r, um = m.form.form === 'kreis' ? 16 : 9; let von, bis;
  if (r) {
    const unten = r.top >= k.bottom, quer = unten || r.bottom <= k.top, X = m.form.lupe && m.form.lupe.rund ? (r.left + r.right) / 2 : klemme((k.left + k.right) / 2, r.left + 26, r.right - 26), Y = klemme((k.top + k.bottom) / 2, r.top + 20, r.bottom - 20), rechts = r.left >= k.right;
    von = quer ? [X, unten ? r.top : r.bottom] : [rechts ? r.left : r.right, Y]; bis = quer ? [klemme(X, k.left, k.right), unten ? k.bottom + um : k.top - 5 - (um > 9 ? 9 : 0)] : [rechts ? k.right + um : k.left - um, klemme(Y, k.top, k.bottom)];
    P.rel = [von[0] - k.left, von[1] - k.top, bis[0] - k.left, bis[1] - k.top];
  } else if (P.rel) { von = [k.left + P.rel[0], k.top + P.rel[1]]; bis = [k.left + P.rel[2], k.top + P.rel[3]]; }  // das Bild ist schon weg, der Pfeil bleibt, wo er war
  else {
    const X = (k.left + k.right) / 2, unten = k.bottom + 130 < innerHeight, rechts = X + 80 < innerWidth ? 1 : -1;
    von = [X + 46 * rechts, unten ? k.bottom + 112 : k.top - 112]; bis = [X, unten ? k.bottom + um + 3 : k.top - um]; P.rel = [von[0] - k.left, von[1] - k.top, bis[0] - k.left, bis[1] - k.top];
  }
  setzePfade(P.g, [pfadZu(m, 'pfeil', aufSeite(...von), aufSeite(...bis))]);
}
function pfeilAn(m, warteMs) { if (!m.form.hin || m.pfeil) return; m.pfeil = { g: el('g', {}, tafel), von: m.form.von, rel: null }; farbe(m); pfeilOrt(m); strichelAuf(m.pfeil.g, warteMs); }
function fuehreHin(m) { if (m.lupe || m.pfeil) return; if (m.form.lupe && String(m.form.lupe.bild).startsWith('data:image/')) lupeAn(m); else { lupeWeg(m); pfeilAn(m, 0); } }
function blattfarbe(bild) {  // die häufigste Farbe auf dem Ausschnitt: der Grund der Seite. Zum Rand hin läuft das Bild in sie aus, statt mitten in einem Buchstaben aufzuhören
  try {
    const c = document.createElement('canvas'), b = c.width = 96, h = c.height = 24, g = c.getContext('2d', { willReadFrequently: true }), wieOft = new Map(); g.imageSmoothingEnabled = false; g.drawImage(bild, 0, 0, b, h); const p = g.getImageData(0, 0, b, h).data;
    for (let i = 0; i < p.length; i += 4) { const k = [p[i] >> 3, p[i + 1] >> 3, p[i + 2] >> 3].join(), q = wieOft.get(k) || [0, 0, 0, 0]; [1, p[i], p[i + 1], p[i + 2]].forEach((v, n) => { q[n] += v; }); wieOft.set(k, q); }
    const [n, ...f] = [...wieOft.values()].reduce((a, q) => q[0] > a[0] ? q : a); return n > .3 * b * h ? `rgb(${f.map(v => Math.round(v / n)).join()})` : '';  // auf einem Foto gibt es keinen Grund: Dort bleibt der Rand hart
  } catch { return ''; }
}
function lupeAn(m) {  // m.alt: die Lupe von der letzten Stelle, die noch offen ist (wandle in aurora_lupe.js): Aus ihr wird diese. Bis dahin gehört sie der Marke, und wer deren Lupe wegnimmt, nimmt auch sie weg
  const alt = m.alt; m.alt = null; const q = m.form.lupe, e = document.createElement('div'), bild = document.createElement('img'); e.className = 'lupe'; bild.alt = ''; bild.src = q.bild; e.append(bild); tafel.before(e);
  m.lupe = { e, g: el('g', {}, tafel), a: null, von: m.form.von, r: null, steht: false };
  if (typeof q.antwort === 'string' && q.antwort) { const a = m.lupe.a = document.createElement('div'); a.className = 'antwort'; a.textContent = q.antwort; e.after(a); } lupeOrt(m); farbe(m);
  const da = () => {
    if (alt) { alt.e.remove(); alt.g.remove(); } if (!m.lupe || m.lupe.e !== e) return; const grund = flug ? '' : blattfarbe(bild); if (grund) { e.style.backgroundColor = grund; e.classList.add('blatt'); } e.classList.add('da'); m.lupe.steht = true; lupeOrt(m); if (flug) glasAn(m, true, alt); if (blase.classList.contains('da')) legeDaneben(blase); if (!m.lupe) return; pfeilAn(m, alt ? 700 : 460); const a = m.lupe.a; if (a) setTimeout(() => a.classList.add('da'), ruhig ? 0 : alt ? 760 : 480); if (ruhig || alt && m.lupe.glas) return;
    const [l, o] = seite(q.x, q.y), [r, u] = seite(q.x2, q.y2), k = m.lupe.r;  // sie wächst aus der Stelle heraus
    e.animate([{ transform: `translate(${(l + r) / 2 - (k.left + k.right) / 2}px,${(o + u) / 2 - (k.top + k.bottom) / 2}px) scale(${1 / q.mal})`, opacity: .2 }, { opacity: 1, offset: .35 }, { transform: 'none' }], { duration: 520, easing: 'cubic-bezier(.3,.7,.2,1)' });
    strichelAuf(m.lupe.g, 460);
  };
  bild.decode().then(da, da);
}
function lupeOrt(m) {
  const q = m.form.lupe, { e, g, von: v } = m.lupe, r = m.lupe.r = lupeFeld(m), p = devicePixelRatio, h = m.form.hin || [m.form.x, m.form.y, m.form.x2, m.form.y2], dx = m.form.x - v[0], dy = m.form.y - v[1], k = kastenVon({ x: h[0] + dx, y: h[1] + dy, x2: h[2] + dx, y2: h[3] + dy });
  lupeRechteck(m); e.classList.toggle('fremd', woanders(m)); const f = antwortFeld(m); if (f) Object.assign(m.lupe.a.style, { left: f.left + 'px', top: f.top + 'px' });
  if (Math.min(r.right, k.right) > Math.max(r.left, k.left) && Math.min(r.bottom, k.bottom) > Math.max(r.top, k.top)) { m.form.lupe = null; return lupeWeg(m); } glasNeu(m);  // das Fenster wanderte an den Rand, und sie läge auf der Stelle
  const zu = (x, y) => aufSeite(r.left + (x - q.x) / p * q.mal, r.top + (y - q.y) / p * q.mal);
  if (m.lupe.steht) setzePfade(g, (q.rund ? [] : q.striche || []).map(t => pfadZu(m, q.strichform || m.form.form, zu(t[0], t[1]), zu(t[2], t[3]))));
}
function hinOrt(m) { if (m.lupe) lupeOrt(m); if (m.pfeil) pfeilOrt(m); }
function weich(teile, sofort) { for (const t of teile) { t.classList.remove('da'); t.classList.add('weg'); if (sofort) t.remove(); else setTimeout(() => t.remove(), 220); } }
function lupeWeg(m, sofort) { const L = [m.lupe, m.alt]; m.lupe = m.alt = null; for (const q of L) if (q) weich([q.e, q.g, q.a].filter(Boolean), sofort); }
function hinWeg(m, sofort) { lupeWeg(m, sofort); const q = m.pfeil; m.pfeil = null; if (q) weich([q.g], sofort); }

// -- Bewegung: eine gedämpfte Feder je Punkt. Kommt mitten im Weg ein neues Ziel, läuft sie mit ihrem Schwung dorthin weiter -----------------
const unterwegs = new Set(); let wanderZeit = 0, wandert = 0;
function gleite(m, d, traege) {
  m.pfad = d; m.Z = abtasten(d, m.form.form);
  if (ruhig || m.fort) { unterwegs.delete(m); m.P = m.Z.slice(); m.V.fill(0); return male(m, d); }
  let ax = 0, ay = 0, bx = 0, by = 0; const n = PUNKTE;
  for (let i = 0; i < 2 * n; i += 2) { ax += m.P[i] / n; ay += m.P[i + 1] / n; bx += m.Z[i] / n; by += m.Z[i + 1] / n; }
  const w = Math.hypot(bx - ax, by - ay) || 1, ux = (bx - ax) / w, uy = (by - ay) / w; let R = 1;
  for (let i = 0; i < 2 * n; i += 2) R = Math.max(R, Math.abs((m.P[i] - ax) * ux + (m.P[i + 1] - ay) * uy));
  // Was vorn liegt, geht voraus, der Rest kommt nach: So streckt sie sich im Flug wie die Figur. Dem Fenster nach bleibt sie starr
  const k0 = (2 * Math.PI / traege) ** 2, nach = traege === FOLGEN_S ? 0 : .3 * Math.min(w / 160, 1);
  for (let i = 0; i < n; i++) m.K[i] = k0 * (1 + nach * ((m.P[2 * i] - ax) * ux + (m.P[2 * i + 1] - ay) * uy) / R);
  unterwegs.add(m);
  if (!wandert) { wanderZeit = performance.now(); wandert = requestAnimationFrame(wandere); }
}
function wandere(jetzt) {
  const h = Math.min(Math.max((jetzt - wanderZeit) / 1000, .001), .034) / 3; wanderZeit = jetzt;
  for (const m of unterwegs) {
    const { P, V, Z, K } = m; let rest = 0;
    for (let i = 0; i < PUNKTE; i++) {
      const k = K[i], c = 1.84 * Math.sqrt(k);  // Dämpfung 0.92: kommt an, ohne zu wippen
      for (let j = 2 * i; j < 2 * i + 2; j++) {
        for (let s = 0; s < 3; s++) { V[j] += (k * (Z[j] - P[j]) - c * V[j]) * h; P[j] += V[j] * h; }
        rest = Math.max(rest, Math.abs(Z[j] - P[j]), Math.abs(V[j]) / 14);
      }
    }
    if (rest < .5) { unterwegs.delete(m); P.set(Z); V.fill(0); male(m, m.pfad); } else male(m, linienzug(P));
  }
  wandert = unterwegs.size ? requestAnimationFrame(wandere) : 0;  // steht alles, kostet es nichts
}

// -- Setzen, gleiten, verblassen -------------------------------------------------------------------------------------------------------------------
function neueMarke(f, dauer) {
  const m = { id: f.id, nr: (parseInt(String(f.id).slice(1), 10) || 0) % 997 + 1, g: el('g', {}, tafel), form: f, P: null, V: new Float64Array(2 * PUNKTE), K: new Float64Array(PUNKTE), Z: null, pfad: '', fort: false, leise: false, hand: 0, schild: null, lupe: null, alt: null, pfeil: null, uhr: 0 };
  marken.set(m.id, m); farbe(m); frist(m, dauer); return m;
}
function farbe(m) { for (const g of [m.g, m.lupe && m.lupe.g, m.pfeil && m.pfeil.g]) if (g) g.setAttribute('class', `zeiger${m.form.farbe ? ' f-' + m.form.farbe : ''}${m.leise ? ' leise' : ''}${m.fort ? ' fort' : ''}${woanders(m) ? ' fremd' : ''}`); }
function frist(m, dauer) { clearTimeout(m.uhr); m.uhr = setTimeout(() => loese(m), dauer || HALTEN_MS); }  // Sicherheitsnetz, falls das Hauptprogramm weg ist
function loese(m, sofort) {  // weg damit: aus der Liste sofort, vom Bildschirm in gut einer Zehntelsekunde
  clearTimeout(m.uhr); unterwegs.delete(m); m.hand++; if (marken.get(m.id) === m) marken.delete(m.id);
  if (zeigtAuf === m.id) { zeigtAuf = ''; zeigeHin(); }
  if (flug && flug.tat.marke === m) flug.tat.geh(); schildWeg(m, sofort); hinWeg(m, sofort); if (m.form.hin && darfHeim()) heim(); m.g.classList.add('weg'); if (sofort) m.g.remove(); else setTimeout(() => m.g.remove(), 200);
}
function schildWeg(m, sofort) { clearTimeout(m.schildUhr); const s = m.schild; m.schild = null; if (!s) return; s.classList.remove('da'); if (sofort) s.remove(); else setTimeout(() => s.remove(), 220); }
function schildSetzen(m, warteMs) {
  schildWeg(m); if (!m.form.text) return;
  const s = m.schild = document.createElement('div'); s.className = 'schild zeiger'; s.textContent = m.form.text; document.body.append(s); schildOrt(m);
  m.schildUhr = setTimeout(() => { s.classList.add('da'); if (blase.classList.contains('da')) legeDaneben(blase); }, warteMs);  // erst wenn die Marke fast da ist
}
function schildOrt(m) {
  const s = m.schild, f = m.form; if (!s) return; s.classList.toggle('fremd', woanders(m));
  const q = kastenVon(f), [x, y] = seite(f.x, f.y), pfeil = f.form === 'pfeil', oben = q.top - s.offsetHeight - 18, ty = pfeil ? y + (y <= q.top + 1 ? -40 : 12) : f.form === 'unterstrich' ? q.bottom + 14 : oben;  // beim Unterstrich darunter: darüber steht, worum es geht
  s.style.left = klemme(pfeil ? x : q.left, 8, innerWidth - s.offsetWidth - 8) + 'px';
  s.style.top = klemme(ty < 8 ? q.bottom + 18 : ty, 8, innerHeight - s.offsetHeight - 8) + 'px';
}
const schildNach = m => { if (m.schild) schildOrt(m); else if (m.form.text && !m.leise) schildSetzen(m, 0); };  // auch wenn er beim Zeichnen unterbrochen wurde und das Schild noch fehlt
const daneben2 = m => { if (woanders(m)) return zeigeHin(); const s = antwortFeld(m); if (s) for (const [k, d] of [['bottom', 14], ['height', 14]]) s[k] += d;  // ihre Spitze soll das Schild nicht berühren
  const n = m.form.neben, q = kastenVon(n ? { x: n[0], y: n[1], x2: n[2], y2: n[3] } : m.form); nebenZeichnung(Object.assign([q, lupeFeld(m), s].filter(Boolean).map(r => ({ getBoundingClientRect: () => r })), { nur: true })); zeigeHin(m); };
function tinteDazu(m) { for (const k of ['k', 's']) el('path', { class: k, d: m.pfad }, m.g); m.g.animate([{ opacity: 0 }, { opacity: 0, offset: .35 }, {}], { duration: 420, easing: 'ease-out' }); }
const danach4 = (m, rahmt) => rahmt.then(ok => { if (ok) flug.tat.bald(.6, () => { if (marken.get(m.id) === m && !m.fort && !woanders(m)) flug.tat.daneben(m); else flug.tat.geh(); }); });  // einen Augenblick sieht man, was gemeint ist, dann stellt sie sich daneben
async function vonHand(m) {  // die erste Marke zeichnet die Figur mit ihrem Stift, wie bisher
  const hand = ++m.hand, still = () => hand !== m.hand; m.pfad = pfadVon(m); m.Z = abtasten(m.pfad, m.form.form); m.P = m.Z.slice();
  const rahmt = flug && flug.tat.meint(m);  // Aurora wird selbst zum Rahmen um genau diese Stelle, statt sie zu zeichnen. Die Tinte kommt derweil von allein, denn auf sie wartet man nicht
  if (rahmt) tinteDazu(m); else await ziehe(m.g, m.pfad, still);
  stift();  // auch wenn er dabei unterbrochen wurde: Sonst bliebe die Figur mit ihrer Spitze dort hängen und flöge nirgends mehr hin
  if (still()) return zeigeHin();
  if (rahmt) danach4(m, rahmt); else daneben2(m); schildSetzen(m, 0); if (m.form.hin) setTimeout(() => { if (marken.get(m.id) === m) fuehreHin(m); }, ruhig ? 0 : 280);  // zuerst sieht man die Stelle auf der Seite, dann wächst das Grosse daraus
}
function setze1(f, dauer) {
  f.von = [f.x, f.y]; const von = f.aus && marken.get(f.aus);  // f.von: Dafür gelten form.hin und form.lupe.ort. Rollt das Fenster, bevor beides erscheint, zählt das mit
  if (!von) return neueMarke(f, dauer);
  let m = von, alt = null;
  if (von.leise) { m = neueMarke(f, dauer); m.P = von.P.slice(); for (const k of ['k', 's']) el('path', { class: k, d: von.pfad }, m.g); }  // die alte bleibt als Spur stehen, aus ihr löst sich die neue
  else { marken.delete(von.id); alt = f.lupe ? wandle(m) : null; if (alt) { if (m.lupe.a) weich([m.lupe.a]); m.lupe = null; } hinWeg(m); m.alt = alt; m.id = f.id; m.form = f; marken.set(m.id, m); m.hand++; m.fort = false; m.g.style.opacity = ''; for (const p of m.g.children) p.style.strokeDasharray = 'none'; farbe(m); frist(m, dauer); }
  const rahmt = flug && flug.tat.meint(m); schildSetzen(m, ruhig ? 0 : 260); gleite(m, pfadVon(m), GLEITEN_S); if (rahmt) danach4(m, rahmt); else daneben2(m); stift();
  setTimeout(() => { if (marken.get(m.id) === m && m.form === f) fuehreHin(m); }, ruhig || alt ? 0 : GLEITEN_S * 1000);
  return null;
}
async function setzeMarken(d) {
  for (const id of d.weg || []) { const m = marken.get(id); if (m) loese(m); }
  for (const id of d.leise || []) { const m = marken.get(id); if (m) { m.leise = true; farbe(m); schildWeg(m); hinWeg(m); } }
  const neu = (d.setze || []).map(f => setze1(f, d.dauer_ms)).filter(Boolean);  // was gleitet, gleitet sofort; Neues zeichnet er der Reihe nach
  for (const m of neu) if (marken.get(m.id) === m) await vonHand(m);
  if (darfHeim()) heim();
}
function markenWeg(ids, sofort) {
  for (const m of [...marken.values()]) if (!ids || ids.includes(m.id)) loese(m, sofort);
  if (ids) return;
  zeigtAuf = ''; zeigeHin(); for (const e of document.querySelectorAll('.welle, #tafel .zug')) e.remove();
}
function markenNeu() { for (const m of marken.values()) { hinOrt(m); if (!m.P || !m.g.children.length) continue; m.hand++; m.pfad = pfadVon(m); m.Z = abtasten(m.pfad, m.form.form); m.P = m.Z.slice(); m.V.fill(0); unterwegs.delete(m); male(m, m.pfad); schildNach(m); hierOderDort(m); } }  // die Bühne liegt auf einem anderen Bildschirm oder ist anders skaliert

// -- Fingerzeig und Bestätigung im geführten Modus ----------------------------------------------------------------------------------------------------
function zeigeHin(eben) {  // eben: die Marke, die sie gerade zeichnete. Aurora zeigt auch auf sie, bis sie heimfliegt
  const m = zeigtAuf ? marken.get(zeigtAuf) : flug && eben; figur.classList.toggle('zeigt', !!zeigtAuf && !!m);
  if (!m || m.fort || woanders(m)) return flug ? flug.auf(null) : leib.zeige();
  const q = kastenVon(m.form); if (flug) return flug.auf([klemme(ziel.x, q.left, q.right), klemme(ziel.y, q.top, q.bottom)]); leib.zeige(klemme(ziel.x, q.left, q.right) - ziel.x, klemme(ziel.y, q.top, q.bottom) - ziel.y);
}
function puls(m) {  // einmal kurz atmen: "hier"
  if (ruhig || !m) return;
  m.g.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.07)', offset: .4 }, { transform: 'scale(1)' }], { duration: 620, easing: 'cubic-bezier(.4,0,.3,1)' });
}
function getroffen(m) {  // der Nutzer hat geklickt: Die Marke gibt nach und tritt zurück, bis die nächste Stelle feststeht
  if (!m) return; m.leise = false; m.g.style.opacity = .4; setTimeout(() => { m.g.style.opacity = ''; }, 6000); schildWeg(m);
  if (!ruhig) m.g.animate([{ transform: 'scale(1)' }, { transform: 'scale(.93)', offset: .35 }, { transform: 'scale(1)' }], { duration: 300, easing: 'cubic-bezier(.3,0,.3,1)' });
}
function haken(id) {  // geschafft: Aus der letzten Marke wird ein kleiner Haken, eine Sekunde, dann ist alles weg
  zeigtAuf = ''; zeigeHin(); let m = marken.get(id);
  const mitte = m ? kastenVon(m.form) : { left: ziel.x + 56, right: ziel.x + 56, top: ziel.y - 34, bottom: ziel.y - 34 }, p = devicePixelRatio;
  const f = { form: 'haken', id: id || 'h0', x: klemme(mitte.right + 14, 20, innerWidth - 20) * p + schirm.links, y: klemme(mitte.top - 6, 20, innerHeight - 20) * p + schirm.oben };  // an der Ecke, nicht auf dem Wort
  if (m) { m.hand++; m.g.style.opacity = ''; schildWeg(m); hinWeg(m); m.form = f; farbe(m); for (const s of m.g.children) s.style.strokeDasharray = 'none'; gleite(m, pfadVon(m), GLEITEN_S * .8); }
  else { m = neueMarke(f, 1600); m.pfad = pfadVon(m); m.Z = abtasten(m.pfad, m.form.form); m.P = m.Z.slice(); ziehe(m.g, m.pfad, () => !marken.has(m.id), 240).then(() => { stift(); zeigeHin(); }); }
  frist(m, 1500);
}

// -- Kleine Bewegungen, wenn Morph selbst handelt ---------------------------------------------------------------------------------------------------------
function welle(x, y, verzug = 0) {
  const [px, py] = seite(x, y); if (px < 0 || py < 0 || px > innerWidth || py > innerHeight) return;  // auf dem anderen Bildschirm
  const w = document.createElement('i'); w.className = 'welle'; w.style.left = px + 'px'; w.style.top = py + 'px'; document.body.append(w);
  if (ruhig) { w.style.scale = '.5'; setTimeout(() => w.remove(), 260); return; }
  w.animate([{ transform: 'scale(.2)', opacity: 1 }, { opacity: .85, offset: .45 }, { transform: 'scale(1)', opacity: 0 }], { duration: 560, delay: verzug, easing: 'cubic-bezier(.16,.7,.3,1)', fill: 'both' }).onfinish = () => w.remove();
}
function zug(d) {
  if (ruhig) return welle(d.x2, d.y2);
  const [x, y] = seite(d.x, d.y), [x2, y2] = seite(d.x2, d.y2), lang = Math.hypot(x2 - x, y2 - y) || 1;
  for (const k of ['zug rand', 'zug']) {
    const p = el('path', { class: k, d: `M${x},${y}L${x2},${y2}`, 'stroke-dasharray': `${lang} ${lang + 20}` }, tafel);
    p.animate([{ strokeDashoffset: lang + 10, opacity: 1 }, { strokeDashoffset: 0, opacity: 1, offset: .42 }, { strokeDashoffset: -lang - 10, opacity: 0 }], { duration: 620, easing: 'cubic-bezier(.4,0,.3,1)', fill: 'both' }).onfinish = () => p.remove();
  }
  welle(d.x2, d.y2, 250);
}

// -- Figur je Modus ---------------------------------------------------------------------------------------------------------------------------------------------
const helferBox = $('helfer'); let fragt = '';
function zeichen(z) {  // Licht im Glas: ein Fragezeichen, solange er auf ein Ja wartet, ein Mond, wenn das Kontingent leer ist
  fragt = z; const an = fragt || (figur.classList.contains('ruht') ? 'mond' : '');
  if (an) blob.setAttribute('zeichen', an); else blob.removeAttribute('zeichen');
}
function modus(d) {
  figur.classList.toggle('ordner', !!d.ordner); figur.classList.toggle('ruht', !!d.ruht); zeichen(fragt);
  const n = klemme(+d.schwarm || 0, 0, 4); figur.classList.toggle('schwarm', n > 0);
  if (n > helferBox.children.length) helferBox.append(...Array.from({ length: n - helferBox.children.length }, () => document.createElement('i')));
  [...helferBox.children].forEach((e, i) => { if (i < n) e.classList.remove('weg'); else e.classList.add('weg'); });
}

Object.assign(tu, {
  marken: d => { setzeMarken(d).catch(e => console.warn('Marke', e)); },
  marke_lage: d => { const m = marken.get(d.id); if (!m || !m.P) return; Object.assign(m.form, { x: d.x, y: d.y, x2: d.x2, y2: d.y2 }); if (m.lupe || m.pfeil) hinOrt(m); else if (m.form.hin) fuehreHin(m); m.hand++; for (const p of m.g.children) p.style.strokeDasharray = 'none'; gleite(m, pfadVon(m), FOLGEN_S); schildNach(m); hierOderDort(m); if (flug && flug.tat.an && flug.tat.marke === m) flug.tat.verrutscht(m); else if (!d.fluechtig) daneben2(m); },
  marke_sicht: d => { const m = marken.get(d.id); if (!m) return; m.fort = !d.an; farbe(m); for (const e of [m.schild, m.lupe && m.lupe.e, m.lupe && m.lupe.a]) if (e) e.classList.toggle('fort', m.fort); if (zeigtAuf === m.id) zeigeHin(); },
  marken_weg: d => markenWeg(d.ids, d.sofort),
  lupe_weg: d => { const m = marken.get(d.id); if (!m) return; m.form.lupe = null; lupeWeg(m); if (zeigtAuf === m.id) { zeigtAuf = ''; zeigeHin(); } if (darfHeim()) heim(); },  // Marke und Pfeil auf der Seite bleiben noch, die Figur geht heim
  fuehrung: d => { zeigtAuf = d.marke || ''; zeigeHin(); if (d.puls) puls(marken.get(zeigtAuf)); if (!zeigtAuf) { blase.classList.remove('da'); if (darfHeim()) heim(); } },  // zuerst kommt dies, dann der nächste Satz
  getroffen: d => getroffen(marken.get(d.id)),
  haken: d => haken(d.id),
  tippe: d => { welle(d.x, d.y); if (d.wie === 'doppel') welle(d.x, d.y, 130); },
  zug, modus,
});
