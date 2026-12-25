// Reflexe auf der Bühne (dirigent/reflexe.py): Üben, Können, Laufen. Nur zeigen, nie entscheiden. Alles kommt in einer Nachricht "reflex" mit was:
//   uebt    {titel, nr, form: griffe oder punkte, griffe: [Namen], ziel, hoechstens, davor: [{sekunden, punkte, griffe, kurve}], worte, meidet}   ein Versuch beginnt
//   Zählt das Programm beim Üben nichts (punkte null), zeigt die Karte die Handgriffe (haende) oder Treffer: als Linie, und je Versuch, wie viele es je Sekunde waren (reflexzeichen.py)
//   stand   {sekunden, punkte, haende, griffe: [0 sitzt, sonst wie weit daneben, null noch nicht dran]}   unterwegs, beim Üben und beim Laufen
//   versuch {sekunden, punkte, griffe, kurve}   der Versuch ist vorbei, jetzt mit den genauen Zahlen
//   kann    {titel, worte}   er sitzt: ein Stern, dann still
//   laeuft  {titel, worte, meidet, spaet}, hand {x, y}, ende {wie, gut, worte}, weg.   spaet: Die Pille mit "Stopp" kommt erst nach so vielen Millisekunden, am Anfang steht nur das Sternchen
// Stern und Striche sind immer dort, wo er hingreift, beim Üben wie beim Laufen, und auch, wenn er selbst nicht da ist: Dann kommen sie von der Kante, in der er steckt. Was nicht zu sehen war, meldet "ZEICHEN:"
// Und "sternchen": ein Reflex läuft an. Dasselbe Bild wie im Add-on reflex (dirigent/addons/reflex, sternchen), hier gezeichnet, weil es sofort da sein muss
// Der Entwurf ist design_92, Nummer 3: eine einzige Linie, jeder Punkt ist ein Handgriff. Voll heisst, er sitzt, sonst zeigt der Strich, wie weit daneben. Beim Spiel ist die Linie, wie weit er kam.
{
  const el = (tag, id, eltern, klasse) => { const e = tag === 'svg' || ['path', 'g', 'circle', 'line'].includes(tag) ? document.createElementNS(NS, tag) : document.createElement(tag); if (id) e.id = id; if (klasse) e.setAttribute('class', klasse); eltern?.append(e); return e; };
  const karte2 = el('div', 'rx-uebt', document.body, 'rx weg'), kopf = el('header', '', karte2), links = el('span', '', kopf), titel = el('b', '', links), welcher = el('small', '', links), mass = el('span', 'rx-mass', kopf), bild = el('svg', 'rx-bahnen', karte2), satz = el('p', '', karte2), zeiten = el('div', 'rx-zeiten', karte2);
  bild.setAttribute('viewBox', '0 0 290 84'); karte2.setAttribute('role', 'status');
  const pille2 = el('div', 'rx-pille', document.body, 'rx weg'), wort = el('span', '', pille2), name = el('b', '', wort), stand = el('small', '', wort), stopp = el('div', '', pille2, 'stopp'); pille2.setAttribute('role', 'status'); stopp.dataset.tue = JSON.stringify({ was: 'halt' });
  const faden = el('canvas', 'rx-faden', document.body), g = faden.getContext('2d'); faden.setAttribute('aria-hidden', 'true');
  const B = 290, H = 84, STREIFEN = 5, ALTE = 5; let d = null, versuche = [], jetzt = null, meidet = null, uhr = 0, laeuftGerade = false, uebtGerade = false;
  const lueckentext = (t, w) => String(t || '').replace(/\{(\w+)\}/g, (_, k) => w[k] ?? ''), zahl = v => v === null || v === undefined ? '' : Math.abs(v) >= 100 || Number.isInteger(v) ? String(Math.round(v)) : v.toFixed(1);

  // -- wohin: nie über das Feld, in dem er spielt, solange es daneben Platz gibt. Reicht er nicht, steht die Karte auf dem anderen Bildschirm (dirigent/reflexkarte.py); gibt es keinen, bleibt eine schmale
  // Zeile in der Ecke, in der sich am wenigsten bewegt, und die Karte kommt erst zwischen zwei Runden oder unter der Maus. Zog der Nutzer sie irgendwohin, steht sie dort
  const LUFT2 = 10, M = 12, LEISTE = 52, NACH_RUNDE_MS = 6000, PAUSE_MS = 700;  // Abstand zum Feld und zum Rand; unten liegt die Taskleiste; so lange steht die Karte nach einer Runde, wenn nicht gleich die nächste läuft
  let drueben = false, schmal = false, ecke2 = '', seinOrt = null, offen2 = false, fest = new Map(), klappUhr = 0, darauf2 = false, eng2 = false, zug2 = null, wohinUm = -1e9, warteEcke = 0;
  const setzeOrt = (e, l, o) => { fest.set(e, [l, o]); hin3(e, l, o); };
  // Wartet eine Karte auf ein Ja, geht sie vor: Sie liegt zuoberst (buehne.css), und Übungskarte, Zeile und Pille stehen so lange neben ihr. Findet eine keinen Platz, ist sie so lange nicht da. Danach
  // steht jede wieder dort, wo sie war: will sagt, wohin sie gehört, statt, wohin sie auswich
  const will = new Map(), statt = new Map(), vorKarte = 10;
  const kartenplatz = () => { if (!karte.classList.contains('da')) return null; const p = lage.get(karte); return { left: p.zx - vorKarte, right: p.zx + p.b + vorKarte, top: p.zy - vorKarte, bottom: p.zy + p.h + vorKarte }; };
  const liegtAuf = (l, o, b, h, q) => !!q && l < q.right && l + b > q.left && o < q.bottom && o + h > q.top;
  function hin3(e, l, o) { will.set(e, [l, o]); weiche(e); }
  function weiche(e) {
    const [l, o] = will.get(e), [b, h] = breit(e), k = zug2 && zug2.e === e ? null : kartenplatz(); let ort = [l, o];  // zieht er sie gerade, bleibt sie an der Maus, und die Karte liegt darüber
    if (!liegtAuf(l, o, b, h, k)) statt.delete(e); else {
      const alt = statt.get(e), frage = [k.left, k.top, k.right, k.bottom, b, h, l, o].map(Math.round).join(); if (!alt || alt.frage !== frage) statt.set(e, { frage, ort: alt && alt.ort && !liegtAuf(...alt.ort, b, h, k) && alt.gross === b * h ? alt.ort : ausweg(e, l, o, b, h, k), gross: b * h });
      ort = statt.get(e).ort;
    }
    e.classList.toggle('fort', !ort); if (ort) { const x = Math.round(ort[0]) + 'px', y = Math.round(ort[1]) + 'px'; if (e.style.getPropertyValue('--x') !== x) e.style.setProperty('--x', x); if (e.style.getPropertyValue('--y') !== y) e.style.setProperty('--y', y); }
  }
  function ausweg(e, l, o, b, h, k) {  // so nah wie möglich an ihrem Ort, neben der Karte. Die Übungskarte legt sich auch dafür nicht auf das Feld, in dem er spielt; die Pille mit "Stopp" findet immer einen Platz
    const bis = innerWidth - b - 4, tief = innerHeight - h - 4; if (bis < 4 || tief < 4) return null; const imFeld = liegtAuf(l, o, b, h, meidet), hin = vorherHindernisse().concat(...[karte2, pille2].filter(a => a !== e && zuSehen3(a)).map(a => a.getBoundingClientRect())); if (ruht !== 'weg') hin.push(...Array(3).fill({ left: ziel.x - 52, right: ziel.x + 52, top: ziel.y - 48, bottom: ziel.y + 48 }));
    const xs = [l, k.left - b, k.right, M, innerWidth - b - M], ys = [o, k.top - h, k.bottom, M, innerHeight - h - LEISTE]; for (let i = 0; i <= 12; i++) { xs.push(4 + (bis - 4) * i / 12); ys.push(4 + (tief - 4) * i / 12); }
    let best = null; for (const x of xs) for (const y of ys) {
      if (x < 4 || y < 4 || x > bis || y > tief || liegtAuf(x, y, b, h, k)) continue; const feld = meidet ? ueberdeckt(x, y, b, h, [meidet]) : 0; if (feld > 0 && !imFeld && e === karte2) continue;
      const v = 4 * ueberdeckt(x, y, b, h, hin) + 4 * feld + textUnter(x, y, b, h) + 60 * Math.hypot(x - l, y - o); if (!best || v < best[0]) best = [v, x, y];
    }
    return best && [best[1], best[2]];
  }
  const zuSehen3 = e => !e.classList.contains('weg') && !e.classList.contains('fort');
  reflexWeicht = () => { for (const e of [pille2, karte2]) if (!e.classList.contains('weg') && will.has(e)) weiche(e); };
  { const vor = legeDaneben; legeDaneben = (k, sofort) => { vor(k, sofort); if (k === karte) reflexWeicht(); }; }
  function daneben3(b, h, nah, sieSelbst) {  // linke obere Ecke für ein Feld b x h neben dem Spiel: ohne Zeichnung und Text darunter, nah bei der Figur. null: Dort ist kein Platz
    const f = { l: meidet.left - LUFT2, r: meidet.right + LUFT2, o: meidet.top - LUFT2, u: meidet.bottom + LUFT2 }, bis = innerWidth - b - M, tief = Math.min(innerHeight - LEISTE, unten() - 4) - h, hin = vorherHindernisse(); if (!sieSelbst && ruht !== 'weg') hin.push(...Array(3).fill({ left: ziel.x - 52, right: ziel.x + 52, top: ziel.y - 48, bottom: ziel.y + 48 })); if (karte.classList.contains('da')) { const k = lage.get(karte); hin.push(...Array(3).fill({ left: k.zx - 8, right: k.zx + k.b + 8, top: k.zy - 8, bottom: k.zy + k.h + 8 })); } let best = null;
    const xs = [M, f.l - b, f.r, bis, nah.x - b / 2, nah.x - b - 50, nah.x + 50], ys = [M, f.o - h, f.u, tief, nah.y - h / 2, nah.y - h - 50]; for (let i = 1; i < 10; i++) { xs.push(M + (bis - M) * i / 10); ys.push(M + (tief - M) * i / 10); }
    for (const x of xs) for (const y of ys) {
      if (x < M - .5 || y < M - .5 || x > bis + .5 || y > tief + .5 || x < f.r - .5 && x + b > f.l + .5 && y < f.u - .5 && y + h > f.o + .5) continue;
      const v = 4 * ueberdeckt(x, y, b, h, hin) + textUnter(x, y, b, h) + 60 * Math.hypot(x + b / 2 - nah.x, y + h / 2 - nah.y); if (!best || v < best[0]) best = [v, x, y];
    }
    return best && [best[1], best[2]];
  }
  function inDieEcke(b, h) {  // des Spielfelds, soweit man es sieht
    const [wo, wie] = [(ecke2 || 'lu')[1], (ecke2 || 'lu')[0]], l = Math.max(meidet.left, 0) + M, r = Math.min(meidet.right, innerWidth) - M - b, o = Math.max(meidet.top, 0) + M, u = Math.min(meidet.bottom, innerHeight - 40) - M - h;
    return [klemme(wie === 'r' ? r : l, M, innerWidth - b - M), klemme(wo === 'o' ? o : u, M, innerHeight - h - M)];
  }
  const breit = e => [e.offsetWidth, e.offsetHeight], anSeinemOrt = (b, h) => [klemme(seinOrt.wo[0] * innerWidth - b / 2, 4, innerWidth - b - 4), klemme(seinOrt.wo[1] * innerHeight - h / 2, 4, innerHeight - h - 4)];
  // Die Figur geht dem Spiel selbst aus dem Weg: daneben, zur Not klein; ist nirgends Platz, ist sie so lange nicht da
  function figurWeicht() {
    const ganz = randMass() / 56;  // so gross ist er, wenn er nicht klein ist
    if (!meidet || leihtAus || drueben) return; const im = v => ziel.x + 50 * v > meidet.left && ziel.x - 50 * v < meidet.right && ziel.y + 46 * v > meidet.top && ziel.y - 46 * v < meidet.bottom; if (!reflexVoll && (ruht === 'weg' || !im(ganz))) return;
    if (flug) { if (reflexVoll) return; reflexVoll = true; return stelleLeihe(); }  // Aurora stellt sich nicht daneben: Liegt das Spiel auf ihrem Platz, ist sie so lange nicht da
    for (const v of [ganz, KLEIN]) { const p = daneben3(100 * v, 92 * v, reflexVoll ? { x: innerWidth, y: innerHeight * .8 } : ziel, true); if (!p) continue; if (reflexVoll) { reflexVoll = false; stelleLeihe(); } engDaneben = v === KLEIN; klein(); return fliege(p[0] + 50 * v, p[1] + 46 * v); }
    reflexVoll = true; stelleLeihe();
  }
  function figurZurueck() { if (reflexVoll && !drueben) { reflexVoll = false; stelleLeihe(); } if (engDaneben) { engDaneben = false; klein(); } if (zustand === 'idle') heim(); }
  // Was gerade zu sehen ist: Karte oder Pille, ganz oder als Zeile
  function stelleKarte() {
    fest.clear(); clearTimeout(warteEcke); const e = laeuftGerade ? pille2 : karte2; if (drueben) { zu(karte2); zu(pille2); return; }
    pille2.classList.remove('schmal'); if (e === karte2) zu(pille2);
    schmal = seinOrt ? seinOrt.schmal : !!meidet && !daneben3(...breit(e), ziel);
    if (!seinOrt && meidet && schmal !== eng2) { eng2 = schmal; if (eng2) console.log('REFLEX:' + JSON.stringify({ eng: true })); }
    if (!schmal) { auf(e); return; }
    pille2.classList.add('schmal'); pille2.style.minWidth = ''; if (!laeuftGerade) zeileText(); if (!offen2) zu(karte2);
    if (seinOrt || ecke2 || daneben3(...breit(pille2), ziel)) auf(pille2); else { zu(pille2); warteEcke = setTimeout(() => { ecke2 = ecke2 || 'lu'; auf(pille2); }, 1400); }  // welche Ecke ruhig ist, sagt gleich das Hauptprogramm: Sonst spränge sie gleich wieder
  }
  function zeileText() {  // Runde, Wert, bisher bester, worauf er hinübt
    if (!d || laeuftGerade || !versuche.length) return; const v = versuche.at(-1), b = besteVon(versuche.slice(0, -1)), w = d.worte, z = x => griffArt() ? zahl(+x.sekunden || 0) + ' s' : zahl(ohne() ? jeS(x) : x.punkte || 0);
    name.textContent = `${lueckentext(w.versuch, { nr: d.nr })}: ${z(v)}`; stand.textContent = [b && w.bisher ? lueckentext(w.bisher, { wert: z(b) }) : '', d.ziel_zeile || ''].filter(Boolean).join(', '); if (w.stopp) stopp.textContent = w.stopp; pille2.classList.toggle('nur', !w.stopp);
  }
  function klappe(an) { clearTimeout(klappUhr); if (offen2 === an || an && (laeuftGerade || !jetzt)) return; offen2 = an; if (an) auf(karte2); else if (schmal && !drueben) { zu(karte2); fest.delete(karte2); } }
  // -- an der Maus: Auf der Zeile klappt die Karte auf, und ziehen lässt sich beides. Führt der Reflex die Maus gerade selbst dort vorbei, zählt das nicht
  const auf2 = (e, rand = 0) => { const r = e.getBoundingClientRect(); return zuSehen3(e) && maus.x > r.left - rand && maus.x < r.right + rand && maus.y > r.top - rand && maus.y < r.bottom + rand; };
  reflexMaus = () => {
    if (zug2) { const dx = maus.x - zug2.mx, dy = maus.y - zug2.my; if (zug2.weit || Math.hypot(dx, dy) > 5) { zug2.weit = true; const [b, h] = breit(zug2.e); setzeOrt(zug2.e, klemme(zug2.x + dx, 4, innerWidth - b - 4), klemme(zug2.y + dy, 4, innerHeight - h - 4)); } return; }
    if (!schmal || laeuftGerade || pille2.classList.contains('weg')) return; const seine = wohin && performance.now() - wohinUm < 1200 && Math.hypot(maus.x - wohin[0], maus.y - wohin[1]) < 90, da = !seine && (auf2(pille2) || offen2 && (auf2(karte2, 14) || auf2(pille2, 14)));
    if (da === darauf2) return; darauf2 = da; clearTimeout(klappUhr); klappUhr = setTimeout(() => klappe(da), da ? 220 : 420);
  };
  reflexGriff = () => {  // nur ein Stück um die Maus, wie bei der Tafel
    if (zug2) return { tue: { was: 'reflexzug' }, k: [maus.x - 110, maus.y - 42, maus.x + 110, maus.y + 42], in: 0 }; const e = [pille2, karte2].find(e => auf2(e)); if (!e || !laeuftGerade && !jetzt) return null;
    const r = e.getBoundingClientRect(); return { tue: { was: 'reflexzug' }, k: [Math.max(maus.x - 110, r.left), Math.max(maus.y - 42, r.top), Math.min(maus.x + 110, r.right), Math.min(maus.y + 42, r.bottom)], in: 160 };
  };
  reflexFinger = an => {
    if (an) { const e = [pille2, karte2].find(e => auf2(e)); if (e) { const r = e.getBoundingClientRect(), [x, y] = statt.get(e)?.ort || will.get(e) || [r.left, r.top]; zug2 = { e, x, y, mx: maus.x, my: maus.y, weit: false }; } return; }
    const z = zug2; zug2 = null; if (!z || !z.weit) return z ? weiche(z.e) : undefined; const [b, h] = breit(z.e), [x, y] = fest.get(z.e); seinOrt = { wo: [klemme((x + b / 2) / innerWidth, 0, 1), klemme((y + h / 2) / innerHeight, 0, 1)], schmal: z.e === pille2 && schmal };
    weiche(z.e); console.log('REFLEX:' + JSON.stringify(seinOrt)); if (z.e === karte2) { schmal = false; zu(pille2); } else if (offen2) lege(karte2);
  };
  tu.reflexplatz = n => { seinOrt = Array.isArray(n.wo) && n.wo.length === 2 && n.wo.every(Number.isFinite) ? { wo: n.wo, schmal: !!n.schmal } : null; };
  function anDieZeile(b, h) {  // die Karte klappt neben der Zeile auf: darunter, und steht sie unten, darüber; bündig mit der Seite, an der sie steht
    const [zb, zh] = breit(pille2), [x, y] = statt.get(pille2)?.ort || fest.get(pille2) || inDieEcke(zb, zh), oben = y + zh / 2 < innerHeight / 2; return [klemme(x + zb / 2 > innerWidth / 2 ? x + zb - b : x, 4, innerWidth - b - 4), klemme(oben ? y + zh + 8 : y - 8 - h, 4, innerHeight - h - 4)];
  }
  function lege(e) {
    if (e.classList.contains('weg') || zug2 && zug2.e === e) return; const spielt = !!meidet || laeuftGerade || !!jetzt;
    if (seinOrt && spielt) { const [b, h] = breit(e), [l, o] = anSeinemOrt(b, h); return setzeOrt(e, ...(e === karte2 && schmal ? anDieZeile(b, h) : [l, o])); }
    if (meidet && spielt) {  // einmal gelegt, bleibt sie den ganzen Lauf
      if (fest.has(e)) return weiche(e); const [b, h] = breit(e); return setzeOrt(e, ...(e === karte2 && schmal ? anDieZeile(b, h) : daneben3(b, h, ziel) || inDieEcke(b, h)));
    }
    const b = e.offsetWidth, h = e.offsetHeight, w = 50 * figurMass(), x = ziel.x, y = ziel.y, m = 12, k = lage.get(karte), hin = vorherHindernisse().concat(meidet ? [meidet] : [], karte.classList.contains('da') ? [{ left: k.zx, right: k.zx + k.b, top: k.zy, bottom: k.zy + k.h }] : []);
    const orte = [[x - w - b, y - h * .7], [x + w, y - h * .7], [x - w - b, y - h - 10], [x + w, y - h - 10], [x - b / 2, y - w - h - 8], [x - b / 2, y + w + 8], [m, innerHeight - h - 60], [innerWidth - b - m, m], [m, m]].map(([l, o]) => [klemme(l, m, innerWidth - b - m), klemme(o, m, unten() - h - m)]);  // neben Aurora nicht auf der Taskleiste, über der sie wohnt
    let best = null; orte.forEach(([l, o], i) => { const nah = Math.max(0, Math.min(l + b, x + w - 8) - Math.max(l, x - w + 8)) * Math.max(0, Math.min(o + h, y + w - 8) - Math.max(o, y - w + 8)), v = ueberdeckt(l, o, b, h, hin) + nah * 3 + i * 40; if (!best || v < best[0]) best = [v, l, o]; });
    hin3(e, best[1], best[2]);
  }
  const vorherHindernisse = hindernisse; hindernisse = () => vorherHindernisse().concat(meidet && (laeuftGerade || uebtGerade) ? [meidet] : [], [karte2, pille2].filter(zuSehen3).map(e => e.getBoundingClientRect()));  // sein Satz und seine Karte weichen aus
  const vorherFliege = fliege; let bald = 0; fliege = (x, y, rand) => { vorherFliege(x, y, rand); if (!bald && !meidet) bald = requestAnimationFrame(() => { bald = 0; lege(karte2); lege(pille2); }); };
  const auf = e => { e.classList.remove('weg'); lege(e); }, zu = e => e.classList.add('weg');

  // -- die Linie ------------------------------------------------------------------------------------------------------------------------------------------
  const glatt = q => { let s = `M${q[0].map(v => v.toFixed(1))}`; for (let i = 0; i < q.length - 1; i++) { const [a, c, e, f] = [q[Math.max(i - 1, 0)], q[i], q[i + 1], q[Math.min(i + 2, q.length - 1)]]; s += `C${(c[0] + (e[0] - a[0]) / 6).toFixed(1)} ${(c[1] + (e[1] - a[1]) / 6).toFixed(1)} ${(e[0] - (f[0] - c[0]) / 6).toFixed(1)} ${(e[1] - (f[1] - c[1]) / 6).toFixed(1)} ${e.map(v => v.toFixed(1)).join(' ')}`; } return s; };
  const soll = u => [8 + u * (B - 16), H - 14 - u * (H - 30)], ort = (i, n) => (i + .5) / Math.max(n, 1);
  function bahnGriffe(griffe) {  // durch jeden Handgriff, so weit daneben, wie er war; dazwischen schwingt sie aus
    const n = griffe.length, q = [soll(0)]; griffe.forEach((v, i) => { const [x, y] = soll(ort(i, n)); q.push([x, y + (v || 0) * 30]); if (i < n - 1) { const [mx, my] = soll((ort(i, n) + ort(i + 1, n)) / 2); q.push([mx, my - ((v || 0) + (griffe[i + 1] || 0)) * 9]); } }); q.push(soll(1)); return glatt(q);
  }
  // Zählt das Programm keine Punkte, zählt, was er sicher tat
  const ohne = () => !griffArt() && !versuche.some(v => v.punkte !== null && v.punkte !== undefined), tat = v => v.treffer ?? v.haende ?? 0, menge = v => ohne() ? tat(v) : v.punkte || 0, jeS = v => v.je_s ?? tat(v) / Math.max(v.sekunden, .5);
  const beste = () => Math.max(...versuche.map(menge)), hoch = () => Math.max(beste(), Math.min(d.ziel || 0, beste() * 1.6 || 1e9), 1), ky = p => 72 - Math.max(p, 0) / hoch() * 58, kx = t => 8 + Math.min(t / d.hoechstens, 1) * 274;
  function bahnPunkte(v) { if (ohne()) return 'M' + (v.lauf || [[0, 0], [v.sekunden, tat(v)]]).map(([t, p]) => `${kx(t).toFixed(1)} ${ky(p).toFixed(1)}`).join('L'); let s = 'M8 72', y = 72; for (const [t, p] of v.kurve || []) { const nx = kx(t), ny = ky(p); s += `L${nx.toFixed(1)} ${y.toFixed(1)}L${nx.toFixed(1)} ${ny.toFixed(1)}`; y = ny; } return s; }
  const griffArt = () => d.form === 'griffe', wert = v => griffArt() ? v.sekunden : ohne() ? jeS(v) : v.punkte || 0;
  const guete = x => griffArt() ? [x.griffe.filter(y => y === 0).length, -x.sekunden] : [x.punkte || 0, x.sekunden], besser = (a, b) => a[0] - b[0] || a[1] - b[1];
  const besteVon = l => l.reduce((a, x) => !a || besser(guete(x), guete(a)) > 0 ? x : a, null);
  function male() {
    if (!d) return; const n = versuche.length - 1, v = versuche[n], beste = besteVon(versuche.slice(0, -1)); bild.replaceChildren();
    if (griffArt()) el('path', '', bild, 'soll').setAttribute('d', `M${soll(0)}L${soll(1)}`);
    versuche.forEach((x, i) => { const alt = i < n; if (i < n - ALTE && x !== beste) return; if (griffArt() && !alt && !x.griffe.some(y => y !== null)) return; el('path', '', bild, 'v' + (alt ? ' alt' : '')).setAttribute('d', griffArt() ? bahnGriffe(x.griffe) : bahnPunkte(x)); });
    // (die Linien davor: nur die letzten und die beste, sonst wird es nach zwanzig Versuchen ein Knäuel)
    if (griffArt()) v.griffe.forEach((s, i) => { const [x, y] = soll(ort(i, v.griffe.length)), e = el('g', '', bild, s === 0 ? 'ok' : s === null ? 'offen' : ''), l = el('line', '', e), c = el('circle', '', e); for (const [k, w] of [['x1', x], ['x2', x], ['y1', y], ['y2', y + (s || 0) * 30]]) l.setAttribute(k, w); c.setAttribute('cx', x); c.setAttribute('cy', y); c.setAttribute('r', 4.2); });
    else versuche.forEach((x, i) => { if (i < n - ALTE && x !== beste) return; const [t, p] = ohne() ? [x.sekunden, tat(x)] : x.kurve?.at(-1) || [0, 0], e = el('g', '', bild, x.schluss && d.ziel && x.punkte >= d.ziel ? 'ok' : ''), c = el('circle', '', e); e.style.opacity = i < n ? .55 : 1; c.setAttribute('cx', kx(t)); c.setAttribute('cy', ky(p)); c.setAttribute('r', 4.2); });
    const w = d.worte, sitzen = v.griffe.filter(x => x === 0).length, alle = v.griffe.length;
    mass.textContent = griffArt() ? zahl(+v.sekunden || 0) + ' s' : ohne() ? `${zahl(jeS(v))} ${w.je_sekunde || ''}`.trim() : `${zahl(v.punkte || 0)} ${w.einheit}`.trim(); welcher.textContent = [lueckentext(w.versuch, { nr: d.nr }), d.ziel_zeile].filter(Boolean).join('\n'); if (schmal) zeileText();
    satz.textContent = ohne() && w.haende ? lueckentext(v.treffer !== null && v.treffer !== undefined ? w.treffer : w.haende, { n: tat(v), s: Math.round(v.sekunden) }) : griffArt() ? sitzen === alle ? lueckentext(w.alle, { n: alle }) : lueckentext(w.sitzen, { n: sitzen, von: alle }) : v.schluss ? d.ziel && v.punkte >= d.ziel ? w.durch : lueckentext(w.schluss, { s: Math.round(v.sekunden) }) : lueckentext(w.seit, { s: Math.round(v.sekunden) });
    // Bis 24 Versuche hat jeder seinen Balken. Danach steht einer für mehrere hintereinander, der beste davon, und der letzte immer für den jetzigen: So bleibt es bei zwanzig wie bei zweihundert ruhig
    const je = Math.ceil((versuche.length - 1) / 23) || 1, reihe = je === 1 ? versuche : [...Array.from({ length: Math.ceil(n / je) }, (_, i) => besteVon(versuche.slice(i * je, Math.min((i + 1) * je, n)))), v], letzter = reihe.length - 1;
    const felder = Math.max(STREIFEN, reihe.length), top = Math.max(...versuche.map(wert), griffArt() || ohne() ? .1 : hoch()); while (zeiten.children.length < felder) { const s = el('span', '', zeiten); el('i', '', s); s.append('\u00a0'); } while (zeiten.children.length > felder) zeiten.lastChild.remove();
    const eng = felder > 7; zeiten.classList.toggle('eng', eng);  // viele Versuche: schmale Balken, und Zahlen nur am besten und am jetzigen
    [...zeiten.children].forEach((s, i) => { const x = reihe[i], zeigt = !eng || i === letzter || x === beste && letzter - i >= 48 / (290 / felder); s.className = i === letzter ? 'da' : i < letzter ? 'war' : ''; s.lastChild.textContent = x && zeigt ? griffArt() ? (+x.sekunden).toFixed(1) : zahl(ohne() ? jeS(x) : x.punkte || 0) : '\u00a0'; s.firstChild.style.setProperty('--h', x ? wert(x) / top : 0); });
  }

  // -- das Sternchen: derselbe Stern wie in seinem Glas, zwei lange, zwei kurze Strahlen --------------------------------------------------------------------------------
  function stern(x, y, r, w, a = 1) {
    if (r < 1) return; g.save(); g.translate(x, y); g.rotate(w); g.globalAlpha = a; const form = (L, K, t) => { g.beginPath(); g.moveTo(0, -L); for (const [ex, ey] of [[K, 0], [0, L], [-K, 0], [0, -L]]) { const q = Math.atan2(ey, ex) - Math.PI / 4; g.quadraticCurveTo(Math.cos(q) * t, Math.sin(q) * t, ex, ey); } g.closePath(); };
    form(r * 1.2, r * .92, r * .25); g.fillStyle = '#12806f'; g.fill(); form(r, r * .7, r * .15); g.fillStyle = '#effffb'; g.fill(); g.beginPath(); g.arc(0, 0, r * .15, 0, 7); g.fill(); g.restore();
  }
  // Von hier geht jedes Sternchen aus: vom Glanz auf seinem Körper, und steckt er in der Kante, von dort
  const glanz = () => { if (ruht === 'weg') return [amRand(-6), versteck.y]; const m = figur.classList.contains('klein') ? .62 : figurMass(); return [sanft.x - 17 * m, sanft.y - 13 * m]; };
  let schmutz = null; const wische2 = () => { if (schmutz) { const [l, o, r, u] = schmutz; g.clearRect(l, o, r - l, u - o); schmutz = null; } };
  faden.malt = () => schmutz;  // nur dort steht etwas (schauen.js, gemalt): Sonst zählte die leere Fläche als Bild über den ganzen Bildschirm
  const merke = (x, y, r = 34) => { schmutz = schmutz ? [Math.min(schmutz[0], x - r), Math.min(schmutz[1], y - r), Math.max(schmutz[2], x + r), Math.max(schmutz[3], y + r)] : [x - r, y - r, x + r, y + r]; };  // nur dort wird gewischt, nicht der ganze Bildschirm
  function flaeche2() { const q = Math.min(devicePixelRatio || 1, 2), b = Math.round(innerWidth * q), h = Math.round(innerHeight * q); if (faden.width !== b || faden.height !== h) { faden.width = b; faden.height = h; schmutz = null; } g.setTransform(q, 0, 0, q, 0, 0); }
  // Eine Fläche, zwei Bilder darauf, die sich nicht in die Quere kommen: der Flug dorthin, wo er hingreift, und das Funkeln bei ihm. Jedes ist eine Funktion (Zeit) -> weiter
  let flugBild = null, funke = null, malt = 0;
  const male2 = t => { malt = 0; flaeche2(); wische2(); if (flugBild && !flugBild(t)) flugBild = null; if (funke && !funke(t)) funke = null; if (flugBild || funke) wach2(); }, wach2 = () => { if (!malt) malt = requestAnimationFrame(male2); };
  function aufleuchten() {  // er kann es: Der Stern geht einmal auf und wieder in seinen Glanz zurück
    const von = performance.now(); funke = t => {
      const u = (t - von) / 900; if (u >= 1) return false; const [x, y] = ruht === 'weg' ? [amRand(28), versteck.y - (pille2.classList.contains('weg') ? 0 : 56)] : glanz(), gross = ruhig ? 1 : Math.sin(Math.PI * Math.min(1, Math.max(u, 0)) ** .7);
      stern(x, y, 21 * gross, .35 + (ruhig ? 0 : u * 1.4), ruhig ? Math.min(1, u / .2, (1 - u) / .2) : Math.min(1, gross * 1.6)); merke(x, y, 34); return true;
    }; wach2();
  }
  let wohin = null, s = [0, 0], spur2 = [], heim2 = '', gesehen = { haende: 0, draussen: 0, stern: 0 };
  function sternflug() {  // während er läuft oder übt: Das Sternchen löst sich von seinem Glanz und zieht dorthin, wo er gerade hingreift. Ohne Bewegung in Windows steht es gleich dort
    s = glanz(); spur2 = [s]; wohin = null; heim2 = ''; gesehen = { haende: 0, draussen: 0, stern: 0 }; let w = .3;
    flugBild = () => {
      if (heim2) { if (ruhig) return false; wohin = glanz(); }
      if (wohin) { const k = ruhig ? 1 : .34; s = [s[0] + (wohin[0] - s[0]) * k, s[1] + (wohin[1] - s[1]) * k]; spur2.push(s); if (spur2.length > (ruhig ? 1 : 26)) spur2.shift(); }
      for (let i = 1; i < spur2.length; i++) { const [a, b2] = [spur2[i - 1], spur2[i]], k = (i / spur2.length) ** 1.6 * .95; if (Math.hypot(a[0] - b2[0], a[1] - b2[1]) < .2) continue; g.lineCap = 'round'; g.globalAlpha = k; g.beginPath(); g.moveTo(...a); g.lineTo(...b2); g.lineWidth = 5; g.strokeStyle = 'rgba(10,60,54,.55)'; g.stroke(); g.lineWidth = 2.8; g.strokeStyle = '#5fd9c6'; g.stroke(); g.globalAlpha = 1; }
      for (const p of spur2) merke(...p, 8); if (!ruhig) w += .05; if (wohin) { stern(...s, 23, w); merke(...s); if (!heim2 && s[0] > 0 && s[1] > 0 && s[0] < innerWidth && s[1] < innerHeight) gesehen.stern++; }
      if (heim2 && Math.hypot(s[0] - wohin[0], s[1] - wohin[1]) < 5) { if (heim2 === 'leuchtet') aufleuchten(); return false; } return true;
    }; wach2();
  }
  const still = () => { flugBild = funke = null; flaeche2(); wische2(); };
  // Was in diesem Lauf nicht zu sehen war. Fehlen Stern und Striche im Videomodus, weiss es das Hauptprogramm schon (reflexzeichen.py)
  const zuSehen2 = e => { const r = e.getBoundingClientRect(); return zuSehen3(e) && r.width > 0 && r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; };
  function melde2(was, e, name) {
    const fehlt = [], { haende: n, draussen, stern: da } = gesehen; let grund = ''; if (e && !zuSehen2(e)) { fehlt.push(name); grund = 'kein Platz'; } if (!da && n) { fehlt.push('Stern', 'Striche'); grund = draussen === n ? 'anderer Bildschirm' : 'nicht gezeichnet'; }
    if (schlaeft) { fehlt.splice(0, 9, name, 'Stern', 'Striche'); grund = 'Bühne ausgeblendet'; } if (fehlt.length) console.log('ZEICHEN:' + JSON.stringify({ was, fehlt, grund }));
  }
  // Ein kleines Sternchen springt kurz hinter ihm hervor und ist nach gut einer halben Sekunde wieder weg
  const U = customElements.get('dirigent-blob')?.umriss?.idle || [], umriss = new Path2D(U.length ? `M${U[0] - 64} ${U[1] - 64}` + Array.from({ length: (U.length - 2) / 6 }, (_, i) => 'C' + U.slice(2 + i * 6, 8 + i * 6).map(v => (v - 64).toFixed(2)).join(' ')).join('') : '');
  const sprung = u => { u = klemme(u, 0, 1); return u < .5 ? 4 * u * u * u : 1 - (2 - 2 * u) ** 3 / 2; }, feder2 = (t, dauer, z) => { if (t <= 0) return 0; const w = Math.PI * 2 / dauer / 1.6, wd = w * Math.sqrt(1 - z * z); return 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + z * w / wd * Math.sin(wd * t)); };
  function sternchen() {
    if (ruht === 'weg') return aufleuchten();  // hinter ihm hervor geht nicht: Es glänzt an der Kante
    const von = performance.now(); if (flug) { if (flug.tat.an) return; funke = z => { const x = sanft.x, y = sanft.y, halb = 60 * (figur.classList.contains('klein') ? KLEIN : figurMass()); if (!auroraBogen(g, Math.max(0, (z - von) / 1000), x, y, halb, flug.m.toene)) return false; merke(x, y, halb); return true; }; return wach2(); }  // ist sie eben unterwegs bei der Arbeit, sieht man schon, dass er etwas tut
    funke = z => {
      const t = Math.max(0, (z - von) / 1000), ende = ruhig ? 1.6 : .57; if (t >= ende) return false;
      const s = klemme((figur.classList.contains('klein') ? .62 : figurMass()) * 60 / 64, .6, 1.6), x = sanft.x, y = sanft.y, rechts = x + 38 * s + 30 < innerWidth, hoch = y - 57 * s > 0, w = (hoch ? (rechts ? -.27 : -.73) : rechts ? .12 : .88) * Math.PI, rand = (hoch ? 34.26 : 39.07) * s;  // so weit reicht sein Umriss in dieser Richtung
      const v = ruhig ? 1 : (1 - (1 - klemme(t / .16, 0, 1)) ** 3) * (1 - sprung((t - .4) / .16)), weit = rand + (-7 + (13 * s + 7) * v), sx = x + Math.cos(w) * weit, sy = y + 2 * s + Math.sin(w) * weit, r = 9.5 * s * (ruhig ? 1 : feder2(t + .02, .24, .5) * (1 - .55 * sprung((t - .4) / .16))), blick = ruhig ? Math.min(1, t / .4, (ende - t) / .4) : 1;
      if (!ruhig && t < .24) { g.save(); g.globalAlpha = klemme((.24 - t) / .16, 0, 1) * v; g.lineCap = 'round'; g.lineWidth = 1.8; g.strokeStyle = '#5fd9c6'; g.beginPath(); g.moveTo(x + Math.cos(w) * rand, y + 2 * s + Math.sin(w) * rand); g.lineTo(sx, sy); g.stroke(); g.restore(); }
      if (r > 1) { const k = r * .13, d2 = klemme(r / 11, .45, 1.1); g.save(); g.globalAlpha = blick; g.translate(sx, sy); g.rotate(.35 + (ruhig ? 0 : 1.57 * (1 - (1 - klemme(t / .34, 0, 1)) ** 3))); g.lineJoin = 'round'; g.beginPath(); g.moveTo(0, -r); for (const [ex, ey] of [[r * .7, 0], [0, r], [-r * .7, 0], [0, -r]]) { const q = Math.atan2(ey, ex) - Math.PI / 4; g.quadraticCurveTo(Math.cos(q) * k, Math.sin(q) * k, ex, ey); } g.closePath(); for (const [b, f] of [[5, '#12806f'], [2.9, '#5fd9c6']]) { g.lineWidth = b * d2; g.strokeStyle = f; g.stroke(); } g.fillStyle = '#f2fffc'; g.fill(); g.restore(); }
      g.save(); g.globalCompositeOperation = 'destination-out'; g.translate(x, y); g.scale(s, s); g.fill(umriss); g.lineWidth = 3; g.stroke(umriss); g.restore();  // es kommt hinter ihm hervor, nicht über ihn
      merke(x + Math.cos(w) * 50 * s, y + Math.sin(w) * 50 * s, 40 * s); return true;
    }; wach2();
  }

  function raeume() { clearTimeout(warteEcke); clearTimeout(klappUhr); laeuftGerade = uebtGerade = false; jetzt = meidet = zug2 = null; schmal = eng2 = offen2 = darauf2 = false; fest.clear(); pille2.classList.remove('schmal'); figurZurueck(); }
  const kasten = m => { if (!m) return null; const [l, o] = seite(m[0], m[1]), [r, u] = seite(m[2], m[3]); return { left: l, top: o, right: r, bottom: u, width: r - l, height: u - o }; };
  const spaeter = (ms, f) => { clearTimeout(uhr); uhr = setTimeout(f, ms); };
  const leer2 = n => ({ sekunden: 0, punkte: n.worte.haende ? null : 0, haende: 0, griffe: (n.griffe || []).map(() => null), kurve: [[0, 0]], lauf: [[0, 0]] });
  // Dreht er an einem Wert, zählt jeder Abschnitt desselben Laufs als Versuch: Nach "versuch" geht es ohne neues "uebt" weiter
  function geht_weiter() { if (laeuftGerade || uebtGerade || !jetzt || !jetzt.schluss) return; uebtGerade = true; clearTimeout(klappUhr); if (!darauf2) klappe(false); versuche.push(jetzt = leer2(d)); d = { ...d, nr: d.nr + 1 }; if (!d.ohneFlug) { if (flugBild) heim2 = ''; else sternflug(); } male(); }
  const WAS = {
    uebt: n => { clearTimeout(uhr); still(); laeuftGerade = false; uebtGerade = true; const alt = d && d.titel === n.titel ? versuche : []; d = n; meidet = kasten(n.meidet); clearTimeout(klappUhr); darauf2 = offen2 = false; versuche = [...(n.davor || []).map((v, i) => ({ lauf: alt[i]?.lauf, ...v, schluss: true })), jetzt = leer2(n)]; karte2.className = 'rx weg rx-' + n.form; titel.textContent = lueckentext(n.worte.uebt, { titel: n.titel }); figurWeicht(); male(); stelleKarte(); if (!n.ohneFlug) sternflug(); },
    stand: n => {
      geht_weiter();
      if (laeuftGerade) { const p = n.punkte !== null && n.punkte !== undefined; if (p || n.klicks) stand.textContent = lueckentext(p ? d.worte.punkte : d.worte.zaehlt, { n: zahl(p ? n.punkte : n.klicks) }); return; }
      if (!jetzt || !d) return; jetzt.sekunden = n.sekunden; if (n.haende > jetzt.haende) { jetzt.haende = n.haende; jetzt.lauf.push([n.sekunden, n.haende]); if (jetzt.lauf.length > 400) jetzt.lauf = jetzt.lauf.filter((_, i) => i % 2); } if (n.griffe?.length) jetzt.griffe = n.griffe; if (n.punkte !== null && n.punkte !== undefined) { jetzt.punkte = n.punkte; jetzt.kurve.push([n.sekunden, n.punkte]); if (jetzt.kurve.length > 400) jetzt.kurve = jetzt.kurve.filter((_, i) => i % 2); } male();
    },
    versuch: n => { if (!jetzt) return; geht_weiter(); if (n.nr > 0) d = { ...d, nr: n.nr }; uebtGerade = false; heim2 = 'still'; melde2('uebt', drueben ? null : schmal ? pille2 : karte2, 'Karte'); if (n.haende > 0) { jetzt.haende = n.haende; jetzt.treffer = n.treffer; jetzt.je_s = n.je_s; if (n.treffer > 0) jetzt.lauf = jetzt.lauf.map(([t, k]) => [t, k * n.treffer / n.haende]); jetzt.lauf.push([n.sekunden, tat(jetzt)]); } Object.assign(jetzt, { sekunden: n.sekunden, punkte: n.punkte, griffe: n.griffe?.length ? n.griffe : jetzt.griffe, kurve: n.kurve?.length ? n.kurve : jetzt.kurve, schluss: true }); male(); if (schmal && !drueben) { clearTimeout(klappUhr); klappUhr = setTimeout(() => { klappe(true); klappUhr = setTimeout(() => { if (!darauf2) klappe(false); }, NACH_RUNDE_MS); }, PAUSE_MS); } spaeter(90000, () => { zu(karte2); zu(pille2); figurZurueck(); }); },  // hängt Claude, bleibt sie nicht für immer
    kann: n => { zu(karte2); raeume(); flugBild = null; name.textContent = n.worte.kann; stand.textContent = n.worte.kann_s; pille2.style.minWidth = ''; pille2.classList.add('nur'); auf(pille2); aufleuchten(); requestAnimationFrame(() => { gesehen.haende = 0; melde2('kann', pille2, 'Pille'); }); spaeter(3600, () => zu(pille2)); },
    laeuft: n => { clearTimeout(uhr); d = n; laeuftGerade = true; jetzt = null; meidet = kasten(n.meidet); uebtGerade = false; if (!(n.spaet > 0)) figurWeicht(); if (!n.schon && !n.ohneFlug) sternflug(); if (n.spaet > 0) { zu(karte2); zu(pille2); sternchen(); return spaeter(n.spaet, () => WAS.laeuft({ ...n, spaet: 0, schon: true })); } zu(karte2); name.textContent = n.titel; stand.textContent = n.worte.laeuft; stopp.textContent = n.worte.stopp; pille2.classList.remove('nur'); pille2.style.minWidth = ''; stelleKarte(); if (!schmal) pille2.style.minWidth = pille2.offsetWidth + 'px'; },  // so breit bleibt sie, auch wenn gleich nur noch Zahlen darin stehen
    hand: n => { geht_weiter(); if (!laeuftGerade && !uebtGerade) return; wohin = seite(n.x, n.y); wohinUm = performance.now(); gesehen.haende++; if (wohin[0] < 0 || wohin[1] < 0 || wohin[0] > innerWidth || wohin[1] > innerHeight) gesehen.draussen++; },
    ende: n => { if (!laeuftGerade) return; laeuftGerade = false; const kurz = d.spaet > 0; melde2('laeuft', kurz || drueben ? null : pille2, 'Pille'); if (kurz && ['fertig', 'steht', 'zeit'].includes(n.wie)) { heim2 = 'still'; return clearTimeout(uhr); } const halt = !['fertig', 'steht', 'zeit'].includes(n.wie); if (halt) { still(); name.textContent = n.worte.angehalten; stand.textContent = n.worte.angehalten_s; pille2.style.minWidth = ''; pille2.classList.add('nur'); if (!drueben) auf(pille2); } else heim2 = 'leuchtet'; spaeter(halt ? 2200 : 1400, () => { zu(pille2); raeume(); }); },
    weg: () => { clearTimeout(uhr); still(); zu(karte2); zu(pille2); raeume(); },
    ecke: n => { const neu = ['lu', 'ru', 'lo', 'ro'].includes(n.ecke) ? n.ecke : 'lu', da = !pille2.classList.contains('weg'); if (neu === ecke2 && da) return; ecke2 = neu; if (schmal && !drueben && !seinOrt && (laeuftGerade || jetzt)) { clearTimeout(warteEcke); fest.clear(); auf(pille2); if (offen2) lege(karte2); } },
    drueben: n => {  // Karte, Schild und Figur stehen jetzt auf dem anderen Bildschirm, hier sind nur noch Stern und Striche
      if (drueben === !!n.an) return; drueben = istDrueben = !!n.an; if (drueben) { clearTimeout(warteEcke); zu(karte2); zu(pille2); reflexVoll = true; if (blase.classList.contains('da')) tu.sage({ text: '' }); return stelleLeihe(); }
      reflexVoll = false; stelleLeihe(); if (laeuftGerade || uebtGerade) { figurWeicht(); stelleKarte(); }
    },
  };
  tu.sternchen = sternchen;
  tu.reflex = n => { const f = Object.hasOwn(WAS, n.was) && WAS[n.was]; if (f) f(n); };
  { const vor = tu.sage; tu.sage = d => { if (!drueben) vor(d); else if (!d.text) vor(d); }; }  // sein Satz steht bei ihr
  { const vor = tu.karte_weg; tu.karte_weg = d => { vor(d); reflexWeicht(); if (offen2) { fest.delete(karte2); lege(karte2); } }; }
  for (const art of ['umzug', 'schirm']) { const vor = tu[art]; tu[art] = n => { vor(n); if (art === 'schirm') { fest.clear(); lege(karte2); lege(pille2); } }; }
}
