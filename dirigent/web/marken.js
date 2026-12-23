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
function hierOderDort(m) { farbe(m); if (m.schild) m.schild.classList.toggle('fremd', woanders(m)); }

// Für die Platzsuche von Blase und Figur zählt, wo eine Marke hingeht, nicht wo sie gerade fliegt: Sonst läge der Satz am Ende auf dem Ziel
const markenZiele = () => [...marken.values()].filter(m => !m.fort && !woanders(m)).map(m => { const q = kastenVon(m.form); return { left: q.left - 16, top: q.top - 16, right: q.right + 16, bottom: q.bottom + 16, width: q.width + 32, height: q.height + 32 }; });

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
  const m = { id: f.id, nr: (parseInt(String(f.id).slice(1), 10) || 0) % 997 + 1, g: el('g', {}, tafel), form: f, P: null, V: new Float64Array(2 * PUNKTE), K: new Float64Array(PUNKTE), Z: null, pfad: '', fort: false, leise: false, hand: 0, schild: null, uhr: 0 };
  marken.set(m.id, m); farbe(m); frist(m, dauer); return m;
}
function farbe(m) { m.g.setAttribute('class', `zeiger${m.form.farbe ? ' f-' + m.form.farbe : ''}${m.leise ? ' leise' : ''}${m.fort ? ' fort' : ''}${woanders(m) ? ' fremd' : ''}`); }
function frist(m, dauer) { clearTimeout(m.uhr); m.uhr = setTimeout(() => loese(m), dauer || HALTEN_MS); }  // Sicherheitsnetz, falls das Hauptprogramm weg ist
function loese(m, sofort) {  // weg damit: aus der Liste sofort, vom Bildschirm in gut einer Zehntelsekunde
  clearTimeout(m.uhr); unterwegs.delete(m); m.hand++; if (marken.get(m.id) === m) marken.delete(m.id);
  if (zeigtAuf === m.id) { zeigtAuf = ''; zeigeHin(); }
  schildWeg(m, sofort); m.g.classList.add('weg'); if (sofort) m.g.remove(); else setTimeout(() => m.g.remove(), 200);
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
const daneben2 = m => { if (woanders(m)) return zeigeHin(); const q = kastenVon(m.form); nebenZeichnung([{ getBoundingClientRect: () => q }]); zeigeHin(); };
async function vonHand(m) {  // die erste Marke zeichnet die Figur mit ihrem Stift, wie bisher
  const hand = ++m.hand, still = () => hand !== m.hand; m.pfad = pfadVon(m); m.Z = abtasten(m.pfad, m.form.form); m.P = m.Z.slice();
  await ziehe(m.g, m.pfad, still);
  stift();  // auch wenn er dabei unterbrochen wurde: Sonst bliebe die Figur mit ihrer Spitze dort hängen und flöge nirgends mehr hin
  if (still()) return zeigeHin();
  daneben2(m); schildSetzen(m, 0);
}
function setze1(f, dauer) {
  const von = f.aus && marken.get(f.aus);
  if (!von) return neueMarke(f, dauer);
  let m = von;
  if (von.leise) { m = neueMarke(f, dauer); m.P = von.P.slice(); for (const k of ['k', 's']) el('path', { class: k, d: von.pfad }, m.g); }  // die alte bleibt als Spur stehen, aus ihr löst sich die neue
  else { marken.delete(von.id); m.id = f.id; m.form = f; marken.set(m.id, m); m.hand++; m.fort = false; m.g.style.opacity = ''; for (const p of m.g.children) p.style.strokeDasharray = 'none'; farbe(m); frist(m, dauer); }
  schildSetzen(m, ruhig ? 0 : 260); gleite(m, pfadVon(m), GLEITEN_S); daneben2(m); stift();
  return null;
}
async function setzeMarken(d) {
  for (const id of d.weg || []) { const m = marken.get(id); if (m) loese(m); }
  for (const id of d.leise || []) { const m = marken.get(id); if (m) { m.leise = true; farbe(m); schildWeg(m); } }
  const neu = (d.setze || []).map(f => setze1(f, d.dauer_ms)).filter(Boolean);  // was gleitet, gleitet sofort; Neues zeichnet er der Reihe nach
  for (const m of neu) if (marken.get(m.id) === m) await vonHand(m);
  if (zustand === 'idle') heim();
}
function markenWeg(ids, sofort) {
  for (const m of [...marken.values()]) if (!ids || ids.includes(m.id)) loese(m, sofort);
  if (ids) return;
  zeigtAuf = ''; zeigeHin(); for (const e of document.querySelectorAll('.welle, #tafel .zug')) e.remove();
}
function markenNeu() { for (const m of marken.values()) { if (!m.P || !m.g.children.length) continue; m.hand++; m.pfad = pfadVon(m); m.Z = abtasten(m.pfad, m.form.form); m.P = m.Z.slice(); m.V.fill(0); unterwegs.delete(m); male(m, m.pfad); schildNach(m); hierOderDort(m); } }  // die Bühne liegt auf einem anderen Bildschirm oder ist anders skaliert

// -- Fingerzeig und Bestätigung im geführten Modus ----------------------------------------------------------------------------------------------------
function zeigeHin() {
  const m = zeigtAuf && marken.get(zeigtAuf); figur.classList.toggle('zeigt', !!m);
  if (!m || m.fort || woanders(m)) return leib.zeige();
  const q = kastenVon(m.form); leib.zeige(klemme(ziel.x, q.left, q.right) - ziel.x, klemme(ziel.y, q.top, q.bottom) - ziel.y);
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
  if (m) { m.hand++; m.g.style.opacity = ''; schildWeg(m); m.form = f; farbe(m); for (const s of m.g.children) s.style.strokeDasharray = 'none'; gleite(m, pfadVon(m), GLEITEN_S * .8); }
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
  marke_lage: d => { const m = marken.get(d.id); if (!m || !m.P) return; Object.assign(m.form, { x: d.x, y: d.y, x2: d.x2, y2: d.y2 }); m.hand++; for (const p of m.g.children) p.style.strokeDasharray = 'none'; gleite(m, pfadVon(m), FOLGEN_S); schildNach(m); hierOderDort(m); if (!d.fluechtig) daneben2(m); },
  marke_sicht: d => { const m = marken.get(d.id); if (!m) return; m.fort = !d.an; farbe(m); if (m.schild) m.schild.classList.toggle('fort', m.fort); if (zeigtAuf === m.id) zeigeHin(); },
  marken_weg: d => markenWeg(d.ids, d.sofort),
  fuehrung: d => { zeigtAuf = d.marke || ''; zeigeHin(); if (d.puls) puls(marken.get(zeigtAuf)); if (!zeigtAuf) { blase.classList.remove('da'); if (zustand === 'idle') heim(); } },  // zuerst kommt dies, dann der nächste Satz
  getroffen: d => getroffen(marken.get(d.id)),
  haken: d => haken(d.id),
  tippe: d => { welle(d.x, d.y); if (d.wie === 'doppel') welle(d.x, d.y, 130); },
  zug, modus,
});
