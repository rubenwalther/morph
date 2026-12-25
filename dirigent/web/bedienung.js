// Bedienung mit der Maus: was wann erscheint, und wo gerade ein Knopf ist. Wie es aussieht, steht in bedienung.css, die Zeichen in app/symbole.js; was ein Klick bewirkt, nur in dirigent/bedienung.py.
//   Tropfen   Fährt man zu ihm hin, bleibt er stehen, und drei Tropfen lösen sich: Einstellungen, Eintippen, Mikrofon. Solange er arbeitet, ist der oberste "Anhalten".
//   Marke     Am Körper sitzt nur dann ein kleines Zeichen, wenn etwas anders ist als sonst: Mikrofon aus oder fort (dann ist auch sein Licht grau), oder er hört dauernd zu.
//   Weg       Zugleich erscheint an ihm ein kleines Kreuz: Ein Klick, und er geht aus dem Weg wie bei "Geh weg" (schirme.geh). Es hält nichts an, und eine Karte bleibt stehen.
//   Karte     "Senden" und "Nein" samt Kürzel, bei Unwichtigem darunter leiser "Nicht mehr fragen".      Kreuz   an dem, was unter der Maus steht.      Eingabe   die runde Zeile neben ihm.      Ziehen   ihn selbst, und jede Tafel.
// Die Seite nimmt selbst nie einen Klick an. Sie meldet, wo Knöpfe stehen (FLAECHEN:), und bekommt zurück, was mit ihnen geschah ("finger").
// Ein Knopf ist jedes Element mit data-tue='{"was": ...}'. Klassen daran: drauf (Maus darüber), unten (gedrückt). Diese Datei steht als letzte im Modul und benutzt, was davor steht.
{
const HIN_MS = 140, WEG_MS = 450, KREUZ_MS = 120, NAH_PX = 260, NEU_MS = 300;  // so lange bis die Tropfen kommen und wieder gehen; ab da meldet er Knöpfe, und so oft
const REIF = { ja: 600, nichtmehr: 600, nein: 250, figur: 120, hervor: 250 }, REIF_SONST = 180;  // so lange muss ein Knopf still dastehen, bis ein Klick gilt: Vorher galt er wohl dem Fenster darunter
const KOERPER = 37, HOF = 56, RAUS = 94, HALB = 23, GRAD = 35, MARKE = .56;  // bei Grösse 1: sein Körper; ab hier kommen die Tropfen; so weit fliegen sie, so gross sind sie, so weit stehen sie auseinander; die Marke
const HALS = 170;  // die Zeichnung der Hälse reicht nur so weit um ihn: Über den ganzen Bildschirm gelegt, malte sie ihn bei jedem Bild neu
const GROESSTER = 98, ALLE = 58000;  // was die Bühne von einer Fläche und von allen zusammen noch annimmt (bedienung.HOECHSTENS, SUMME), mit etwas Luft: Zu viel, und kein Knopf gälte mehr
const { symbol } = globalThis.APP, BILD = { einstellungen: 'regler', halt: 'stopp', tippen: 'tast', mikro: 'mik' };
const neu = (klasse, eltern, was) => { const e = document.createElement('div'); e.className = klasse; if (was) e.dataset.tue = JSON.stringify({ was }); if (eltern) eltern.append(e); return e; };
const box = neu('', document.body), koerper = neu('koerper', box, 'figur'), hals = el('svg', { id: 'hals', 'aria-hidden': 'true' }, document.body);
const tropfen = ['einstellungen', 'tippen', 'mikro'].map((was, i) => { const e = neu('tropfen', document.body, was); e.dataset.rund = '1'; e.append(symbol(BILD[was])); return { e, p: el('path', {}, hals), i, was, bild: BILD[was], w: 0, t: 0, v: 0, ab: 0 }; }), mikro = tropfen[2];
const satz = neu('wort satz', document.body), kreuz = neu('kreuz', document.body, 'blase'), kreuzwort = neu('wort', document.body);
const griffe = neu('', document.body); griffe.id = 'griffe'; for (const k of ['pille', 'ecke nw', 'ecke no', 'ecke sw', 'ecke so']) neu(k, griffe);
const platte = neu('', document.body), schreibfeld = neu('schreibfeld', platte), platteAb = neu('knopf tippen_ab', platte, 'tippen_ab'); platteAb.append(symbol('pfeil'));
const entscheide = neu('knoepfe', null), kurzHinweis = neu('hk', null), fertigKnopf = neu('knopf fertig', null, 'fertig');
box.id = 'bedienung'; platte.id = 'platte'; kreuz.id = 'kreuz'; kreuz.append(symbol('zu')); koerper.dataset.rund = kreuz.dataset.rund = platteAb.dataset.rund = '1';
for (const e of [box, satz, platte, kreuz, kreuzwort, griffe, ...tropfen.map(q => q.e)]) e.setAttribute('aria-hidden', 'true');
$('kh').before(entscheide); $('kh').before(kurzHinweis);

let offen = false, nahe = false, sperreBis = 0, winkel = null, hinUhr = 0, wegUhr = 0, kreuzUhr = 0, neuUhr = 0, spaeter = null, gemeint = null, gezogen = null, hoert = { wie: 'name', satz: '' }, namen = {}, chipsZu = '', gemeldet = false, morphMaus = null;
const setzeTue = (e, tue) => { const t = JSON.stringify(tue); if (e.dataset.tue !== t) e.dataset.tue = t; }, wasTut = e => JSON.parse(e.dataset.tue).was, hat = (e, k) => e.classList.contains(k);
const rechteck = e => { const r = e.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom }; };
const drin = (r, rand = 0, p = maus) => p.x > r.left - rand && p.x < r.right + rand && p.y > r.top - rand && p.y < r.bottom + rand;
const gesperrt = () => schlaeft || !!zieht || hat(flaeche, 'an') || hat(document.body, 'foto') || hat(document.body, 'nur');
const zettelkarten = () => [...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)')];

// -- Die Tropfen ---------------------------------------------------------------------------------------------------------------------
const taub = () => ['aus', 'taub', 'weg'].includes(hoert.wie), markiert = () => (taub() || hoert.wie === 'immer') && zustand !== 'listening' && !hat(figur, 'klein') && ruht !== 'weg' && !inBewegung();
// Auch wenn er gerade auf Kontingent wartet, läuft etwas, das man anhalten kann: Dann steht unter ihm, was
let zusatz = false;  // läuft ein Add-on, etwa Fokus? Auch das hält der Stopp-Knopf an
const arbeitet = () => ['thinking', 'speaking', 'confirm'].includes(zustand) || hat(figur, 'steht') || hat($('anlauf'), 'da') || hat($('arbeit'), 'an') || zusatz || typeof schautZu === 'function' && schautZu();
// Die Knöpfe gehören zu Morphs Körper. Bei Aurora gehören sie zu ihrem Platz: Dort gehen sie auf, auch wenn sie gerade unterwegs ist, und sie fliegt frei herum, ohne dass ihr etwas folgt oder sie festhält
const amPlatz = () => !!flug && !(gezogen && gezogen.weit) && !fort() && !ruht && !inBewegung(), unterwegs = () => amPlatz() && flug.fort, anker = () => amPlatz() ? flug.wohnt : [sanft.x, sanft.y];
const tiefer = () => flug ? 0 : 6 * mass, mitte = () => { const [x, y] = anker(); return [x, y + tiefer()]; }, zielVon = q => { const [x, y] = mitte(); return [x + Math.cos(q.w) * RAUS * mass, y + Math.sin(q.w) * RAUS * mass]; };
// Zeigt Aurora mit der Spitze auf eine Stelle, gehört diese Stelle dem Fenster darunter, auch wenn ihre Knöpfe daneben offen sind. Ihr Körper nimmt unterwegs keine Maus an
const FREI = 20, gezeigt = () => !gezogen && !!flug && flug.fort && flug.wie === 'zeig' ? flug.punkt : null, aufDerStelle = (x, y, r) => { const p = gezeigt(); return !!p && Math.hypot(x - p[0], y - p[1]) < r + FREI * zuSehen(); };
const kastenStelle = () => { const p = gezeigt(), r = FREI * zuSehen(); return p && { left: p[0] - r, right: p[0] + r, top: p[1] - r, bottom: p[1] + r }; };
function belege() {  // was auf den Tropfen steht
  for (const [q, was, bild] of [[tropfen[0], ...arbeitet() ? ['halt', 'stopp'] : ['einstellungen', 'regler']], [mikro, 'mikro', taub() ? 'mikaus' : 'mik']]) {
    if (q.was !== was) { q.was = was; setzeTue(q.e, { was }); q.e.classList.toggle('halt', was === 'halt'); } if (q.bild !== bild) { q.bild = bild; q.e.replaceChildren(symbol(bild)); }
  }
  mikro.e.dataset.wie = hoert.wie; mikro.e.classList.toggle('marke', !offen && markiert()); figur.classList.toggle('taub', taub() && zustand === 'idle'); stelleTropfen(); if (offen) sageSatz();
}
// Wohin sie sich lösen: zur Mitte des Bildschirms hin. Ist dort die Karte, ein Satz oder der Rand, dreht sich der Fächer weiter, bis alle drei frei stehen
const kreisIn = (x, y, r, q) => Math.hypot(Math.max(q.left - x, 0, x - q.right), Math.max(q.top - y, 0, y - q.bottom)) < r;
// Über der Taskleiste und mit der Spitze in einer Ecke hat Aurora rundum wenig Platz: Daheim öffnet sie sich nach oben. Läge ein Tropfen auf ihrem Satz, rückt der so lange weiter weg
let satzWich = false; const satzKann = () => !!flug && hat(blase, 'da') && !hat(blase, 'unterschrift');
function satzWeicht() { if (satzKann() && tropfen.some(q => kreisIn(...zielVon(q), HALB * mass + 4, amZiel(blase, 12)))) { satzWich = true; legeDaneben(blase); } }
function faecher() {
  const [x, y] = mitte(), r = HALB * mass + 4, d0 = RAUS * mass, rechts = x > innerWidth / 2, runter = y - tiefer() < innerHeight / 2 ? 1 : -1, daheim = hat(figur, 'daheim') || unterwegs(), fest = [amKarte(), hat(platte, 'da') && rechteck(platte), kastenStelle()].filter(Boolean);
  const weich = [chipsBox, uhrBox, $('aufnahme')].filter(e => hat(e, 'da')).map(rechteck).concat(satzKann() && daheim ? [] : amSatz() || [], zettelkarten().map(rechteck), bretter().map(b => ({ left: b.l, right: b.r, top: b.o, bottom: b.u })));
  let best = null, wenig = 500;  // darüber: Es ist kein Platz, der nicht auf der Karte oder ausserhalb liegt
  for (let grad = 0; grad <= 180; grad += 15) for (const v of grad ? [1, -1] : [1]) {
    const w = [-1, 0, 1].map(n => (daheim ? -90 + n * GRAD + v * grad : rechts ? 180 - n * GRAD - v * runter * grad : n * GRAD + v * runter * grad) * Math.PI / 180); let wert = grad / 100 + (v < 0 ? .01 : 0);
    for (const a of w) { const px = x + Math.cos(a) * d0, py = y + Math.sin(a) * d0; if (px < r || py < r || px > innerWidth - r || py > unten() - r || fest.some(q => kreisIn(px, py, r, q))) wert += 500; wert += 5 * weich.filter(q => kreisIn(px, py, r, q)).length; }
    if (wert < wenig) { wenig = wert; best = w; }
  }
  return best;
}
function stelleTropfen() {
  const marke = markiert(), g = mass, [gx, gy] = mitte(), r = v => v.toFixed(1); let halsDa = false;
  for (const q of tropfen) {
    const mik = q === mikro && marke, da = !schlaeft && (mik || q.t > .03 || offen && ruhig || warm), ruhe = mik ? MARKE : .5, s = klemme(ruhe + (1 - ruhe) * q.t, 0, 1.15) * g, a = q.w, d = 8 + (RAUS * g - 8) * q.t; let x = gx + Math.cos(a) * d, y = gy + Math.sin(a) * d;
    if (mik) { const e = klemme(q.t, 0, 1.2), mx = gx - 30 * g, my = gy - tiefer() + 28 * g; x = mx + (x - mx) * e; y = my + (y - my) * e; }
    if (q.da !== da) { q.da = da; q.e.style.visibility = da ? 'visible' : 'hidden'; } if (da) { q.e.style.transform = `translate(${r(x)}px,${r(y)}px) scale(${s.toFixed(3)})`; const z = mik || q.t > .7 ? 4 : 2; if (q.z !== z) q.e.style.zIndex = q.z = z; }
    const f = da && (q.t > .05 || warm) && q.t < .8 ? 1 - q.t / .8 : 0; if (f) halsDa = true; if (!f) { if (q.hals) { q.hals = false; q.p.setAttribute('d', ''); } continue; }
    q.hals = true;  // der Hals wird dünner und reisst ab
    x += HALS - gx; y += HALS - gy; const cx = HALS + Math.cos(a) * 14 * g, cy = HALS + Math.sin(a) * 14 * g, nx = -Math.sin(a), ny = Math.cos(a), w1 = (14 + 8 * f) * g, w2 = HALB * s * (.55 + .4 * f), m = Math.max(1, 17 * f) * g, ux = (cx + x) / 2 + Math.cos(a) * 8, uy = (cy + y) / 2 + Math.sin(a) * 8;
    q.p.setAttribute('d', `M${r(cx + nx * w1)},${r(cy + ny * w1)}Q${r(ux + nx * m)},${r(uy + ny * m)} ${r(x + nx * w2)},${r(y + ny * w2)}L${r(x - nx * w2)},${r(y - ny * w2)}Q${r(ux - nx * m)},${r(uy - ny * m)} ${r(cx - nx * w1)},${r(cy - ny * w1)}Z`);
  }
  if (halsDa) hals.style.transform = `translate(${r(gx - HALS)}px,${r(gy - HALS)}px)`;
}
// Einmal unter seinem Körper gemalt, bevor man sie braucht: Das allererste Malen hielte die Bühne sonst mitten im Aufgehen an (gemessen: bis zu einer halben Sekunde ohne Grafikkarte)
let warm = false; setTimeout(() => { if (offen || zustand !== 'idle') return; warm = true; stelleTropfen(); setTimeout(() => { warm = false; stelleTropfen(); }, 250); }, 3000);
let federt = false, federZeit = 0;
function feder(jetzt) {  // läuft nur, solange sich etwas bewegt
  const dt = Math.min(Math.max(jetzt - federZeit, 0) / 1000, .032), z = offen ? 1 : 0; federZeit = jetzt; let los = false;
  for (const q of tropfen) {
    if (q.ab > jetzt) { los = true; continue; }
    for (let i = 0; i < 2; i++) { q.v += ((z - q.t) * (z ? 230 : 320) - q.v * (z ? 20 : 34)) * dt / 2; q.t += q.v * dt / 2; }
    if (Math.abs(z - q.t) > .002 || Math.abs(q.v) > .02) los = true; else { q.t = z; q.v = 0; }
  }
  stelleTropfen(); if (los) requestAnimationFrame(feder); else federt = false;
}
function federn() { if (ruhig) { for (const q of tropfen) { q.t = offen ? 1 : 0; q.v = 0; } return stelleTropfen(); } if (!federt) { federt = true; federZeit = performance.now(); requestAnimationFrame(feder); } }
function auf() {
  hinUhr = 0; if (offen || nahe || gesperrt() || griff || gezogen) return; if (laeuft && !amPlatz() && Math.hypot(ziel.x - sanft.x, ziel.y - sanft.y) > 6) { hinUhr = setTimeout(auf, HIN_MS); return; }  // er fliegt noch: gleich nochmals
  const w = faecher(); nahe = true; winkel = null; if (!w) { kreuzSuchen(); drauf(); return melden(); } offen = umgeben = true;  // auch wo die Tropfen keinen Platz haben, lässt er sich wegschicken
  const j = performance.now(); tropfen.forEach((q, i) => { q.w = w[i]; q.ab = ruhig ? 0 : j + [70, 35, 0][i]; });
  figur.classList.add('bedient'); satzWeicht(); belege(); federn(); legePlatte(); kreuzSuchen(); drauf(); melden();
}
function zu() {
  clearTimeout(hinUhr); clearTimeout(wegUhr); hinUhr = wegUhr = 0; if (!offen && !nahe) return; offen = nahe = umgeben = false; kreuzSuchen(); for (const q of tropfen) q.ab = 0;
  figur.classList.remove('bedient'); satz.classList.remove('da'); if (satzWich && satzKann() && !drin(rechteck(blase), 14)) legeDaneben(blase); satzWich = false; belege(); federn(); nachholen(); regung();
  tafelSuchen(); kreuzSuchen(); melden();  // liegt darunter eine Tafel, ist sie jetzt wieder gemeint
}
let gelegt = null; const danebenBisher = legeDaneben; legeDaneben = (k, sofort) => { gelegt = k; danebenBisher(k, sofort); gelegt = null; if (offen) { sageSatz(); legePlatte(); } };
function nachholen() {  // ohne Stelle hiess: an seinen Platz. Wurde er inzwischen geholt, ist das nicht mehr der am Rand
  if (offen || nahe || hat(platte, 'da') || gezogen) return; const ort = spaeter; spaeter = null;
  if (ort && ort.length) fliege(...ort); else if (ort && (ruht || fort())) fliege(); else if (flug) flug.heim(); else if (ort) heim(true);
}
function sageSatz() {  // was der Knopf unter der Maus tut. Das Wort steht neben seinem Tropfen, dort, wo es keinen anderen und nicht die Karte trifft
  const q = offen && tropfen.find(q => hat(q.e, 'drauf')), text = q ? q === mikro ? [hoert.satz, namen.klick].filter(Boolean).join('. ') : namen[q.was] || '' : ''; satz.classList.toggle('da', !!text); if (!text) return;
  if (satz.textContent !== text) satz.textContent = text; const b = satz.offsetWidth, h = satz.offsetHeight, [x, y] = zielVon(q), r = HALB * mass + 10, k = amKarte(), s = amSatz(), links = Math.cos(q.w) < 0, quer = Math.abs(Math.cos(q.w)) > .5, L = [x - r - b, y - h / 2], R = [x + r, y - h / 2], O = [x - b / 2, y - r - h], U = [x - b / 2, y + r];
  const kopf = Math.sin(q.w) < 0 ? [O, U] : [U, O], seiten = links ? [L, R] : [R, L], im = [...tropfen.map(p => { const [px, py] = zielVon(p), a = HALB * mass; return { left: px - a, right: px + a, top: py - a, bottom: py + a }; }), { left: anker()[0] - 44 * mass, right: anker()[0] + 44 * mass, top: anker()[1] - 36 * mass, bottom: anker()[1] + 40 * mass }, ...amWegkreuz(), ...k ? [k, k, k] : [], ...s ? [s] : [], ...kastenStelle() ? [kastenStelle()] : []];
  let ort = null, wenig = Infinity; for (const [l, o] of quer ? [...seiten, ...kopf] : [...kopf, ...seiten]) { const p = [klemme(l, 8, innerWidth - b - 8), klemme(o, 8, innerHeight - h - 8)], w = ueberdeckt(p[0], p[1], b, h, im); if (w < wenig - 1) { wenig = w; ort = p; } }
  if (wenig > 4) return satz.classList.remove('da');  // kein Platz mehr: Das Zeichen auf dem Tropfen sagt es auch
  satz.style.transform = `translate(${Math.round(ort[0])}px,${Math.round(ort[1])}px)`;
}

// -- An der Figur --------------------------------------------------------------------------------------------------------------------
function folgeFigur() { const [x, y] = anker(); box.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; if (!federt && (offen || markiert())) stelleTropfen(); if (gemeint && gemeint.figur && hat(kreuz, 'da')) stelleKreuz(); if (gezogen && gezogen.weit && gezogen.platte) stellePlatte(sanft.x + gezogen.platte[0], sanft.y + gezogen.platte[1]); }
// Wartet eine Karte, liegt nichts davon auf ihrem Text: Den will er gerade lesen oder ändern. lage sagt, wohin sie noch gleitet
const amZiel = (e, um) => { if (!hat(e, 'da')) return null; const p = lage.get(e); return { left: p.zx - um, right: p.zx + p.b + um, top: p.zy - um, bottom: p.zy + p.h + um }; }, amKarte = () => amZiel(karte, 8), amSatz = () => amZiel(blase, 0);
// Solange die Maus an ihm ist, ihn hält oder die Eingabe neben ihm offen steht, bleibt er dort: Sonst flöge ihm der Knopf davon. Wohin er wollte, holt er danach nach. Zeichnet er, geht das vor
const fliegeAlt = fliege; fliege = (x, y) => { if ((amPlatz() ? gezogen : offen || nahe || gezogen || hat(platte, 'da')) && !griff) { spaeter = x === undefined ? [] : [x, y]; return; } fliegeAlt(x, y); };
const setzeBisher = setze; setze = () => { setzeBisher(); if ((offen || nahe) && griff && !amPlatz()) zu(); folgeFigur(); };
// Führt Morph die Maus selbst an ihm vorbei, öffnet sich nichts (tippe, zug und zeiger sagen, wohin er sie stellte)
const seineMaus = () => !!morphMaus && Math.hypot(maus.x - morphMaus[0], maus.y - morphMaus[1]) <= 6;
{ const vor = { ...tu }; for (const [n, x, y] of [['tippe', 'x', 'y'], ['zug', 'x2', 'y2'], ['zeiger', 'x', 'y']]) if (vor[n]) tu[n] = d => { if (Number.isFinite(d[x]) && Number.isFinite(d[y])) morphMaus = seite(d[x], d[y]); vor[n](d); }; }

// -- Die Eingabe neben ihm: Auf der Fläche .schreibfeld liegt das echte Feld (bedienung.baue_eingabe) ----------------------------------------
function stellePlatte(x, y) { platte.style.left = Math.round(klemme(x, 12, innerWidth - platte.offsetWidth - 12)) + 'px'; platte.style.top = Math.round(klemme(y, 12, innerHeight - platte.offsetHeight - 12)) + 'px'; }
function legePlatte() {  // zur Mitte des Bildschirms hin neben ihn, sonst auf die andere Seite, über oder unter ihn. Nicht auf die Karte; braucht sie den ganzen Platz, nie auf ihre Knöpfe
  if (hat(platte, 'da') && !platte.dataset.neu) return; delete platte.dataset.neu;
  const [ax, ay] = anker(), g = mass, b = platte.offsetWidth, h = platte.offsetHeight, k = amKarte(), y0 = ay + 6 * g - h / 2, L = [ax - 70 * g - b, y0], R = [ax + 70 * g, y0], m = klemme(ax - b / 2, 12, innerWidth - b - 12), er = { left: ax - 46 * g, right: ax + 46 * g, top: ay - 38 * g, bottom: ay + 40 * g };
  const orte = [...ax > innerWidth / 2 ? [L, R] : [R, L], [m, ay - 62 * g - h], [m, ay + 66 * g], ...k ? [[m, k.bottom], [m, k.top - h], [k.right, y0], [k.left - b, y0], [m, 12]] : []], p = lage.get(karte), tasten = k ? [...entscheide.children].map(rechteck).map(r => ({ left: r.left + p.zx - p.x - 8, right: r.right + p.zx - p.x + 8, top: r.top + p.zy - p.y - 8, bottom: r.bottom + p.zy - p.y + 8 })) : [], flach = b * h, weich = [chipsBox, uhrBox].filter(e => hat(e, 'da')).map(rechteck).concat(amSatz() || [], zettelkarten().map(rechteck));
  let ort = null, wenig = Infinity; for (const [l, o] of orte) { const p = [klemme(l, 12, innerWidth - b - 12), klemme(o, 12, innerHeight - h - 12)], w = 1000 * ueberdeckt(...p, b, h, tasten) + 100 * ueberdeckt(...p, b, h, k ? [k] : []) + 10 * ueberdeckt(...p, b, h, [er]) + ueberdeckt(...p, b, h, weich); if (w < wenig - flach / 50) { wenig = w; ort = p; } }
  stellePlatte(...ort);
}

// -- Wegziehen: Er steht im Weg, also schiebt man ihn weg. Dort ist danach sein Ruheplatz, auch nach einem Neustart (bedienung.py merkt ihn sich) --------------
function zieheMit() {
  const dx = maus.x - gezogen.mx, dy = maus.y - gezogen.my; if (!gezogen.weit && Math.hypot(dx, dy) < 7) return;
  if (!gezogen.weit) { gezogen.weit = true; zu(); geholt();
    if (hat(platte, 'da')) { const r = rechteck(platte); gezogen.platte = [r.left - sanft.x, r.top - sanft.y]; } }
  if (gezogen.los) return; fliegeAlt(gezogen.x + dx, gezogen.y + dy, 0); hinueber('figur', KANTE_PX);
}
// Über die Kante zum Nachbarn: Die Bühne ist ein einziges Fenster und liegt auf einem Bildschirm. Ist die Maus drüben, holt das Hauptprogramm sie nach (schirme.py, hinueber), und dort liegt, was er hält,
// sofort wieder unter der Maus, an derselben Stelle gepackt. Lässt er los, bevor sie da ist, kommt sie trotzdem, und erst dann ist er abgelegt
const KANTE_PX = 12, KOMMT_MS = 900;  // so weit muss die Maus drüben sein (echte Pixel): Zittert sie auf der Kante, geht die Bühne nicht hin und her. So lange wartet er auf sie
let gebeten = -1e9;
function drueben(rand) { if (!roh || !(schirm.breite > 0)) return false; const [x, y] = roh, l = schirm.links, o = schirm.oben; return Math.max(l - x, o - y, x - l - schirm.breite + 1, y - o - schirm.hoehe + 1) > rand; }
function hinueber(was, rand) { if (!drueben(rand)) return false; const jetzt = performance.now(); if (jetzt - gebeten > KOMMT_MS) { gebeten = jetzt; console.log('HINUEBER:' + JSON.stringify({ was, bei: roh })); } return true; }
function kommtNoch(g, was, fertig) {  // losgelassen, und die Bühne ist noch unterwegs oder kommt gleich
  if (g.los || !(zieht || hinueber(was, 0))) return false; g.los = roh || [0, 0]; g.uhr = setTimeout(fertig, zieht ? 3 * KOMMT_MS : KOMMT_MS); return true;
}
function mitgekommen() {  // die Bühne ist da: Was er hält, liegt unter der Maus, ohne herüberzufliegen
  gebeten = -1e9; if (gezogen && gezogen.weit) {
    const g = gezogen, [x, y] = g.los ? seite(...g.los) : [maus.x, maus.y]; g.x += x - g.mx; g.y += y - g.my; g.mx = x; g.my = y; fliegeAlt(g.x, g.y, 0); sanft = { x: ziel.x, y: ziel.y, vx: 0, vy: 0 }; setze(); if (flug) flug.mit();
    for (const k of lage.keys()) if (hat(k, 'da')) legeDaneben(k, true); if (g.los) lassFigur();
  }
  if (zugGeht()) {  // eine Tafel: Sie gehört jetzt hierher, samt allem darauf, und bleibt so gross, wie sie war, wenn sie Platz hat. Dem Hauptprogramm sagt er es beim Loslassen
    const { k, r } = zug, b = r.r - r.l, h = r.u - r.o; for (const e of [k, ...aufBrett(k)]) { e.dataset.schirm = schirmName(); e.classList.remove('fremd'); }
    zug.mass = Math.min(1, (innerWidth - 24) / b, (innerHeight - 24) / h); zug.drueben = true; zielVomZug(); zug.ist = [...zug.soll]; stelleZug(zug.ist); schichte(); if (zug.los) lassTafel();
  }
}
const zugGeht = () => !!zug && zug.weit && !zug.ecke && !hat(zug.k, 'weg');  // verschiebt er gerade eine Tafel im Ganzen?
function geholt() { clearTimeout(heimweg); if (abseits || ruht) { abseits = false; ruht = ''; figur.classList.remove('abseits', 'versteckt', 'kuppe'); klein(); } }  // aus der Ecke geholt ist er zurückgerufen (bedienung.py _platz)
// Aus der Kante: Er hält die Kuppe und zieht. Löst er sich, hängt er an der Maus wie immer, wenn man ihn zieht. Ein Klick ohne Ziehen ruft ihn (bedienung.py _hervor)
let haelt = null;
function zupfe() {
  if (!haelt) return; if (Math.hypot(maus.x - haelt.x, maus.y - haelt.y) >= 7) haelt.weit = true; if (ruht !== 'weg') { haelt.weit = true; return; }  // er wurde inzwischen gerufen
  if (steckt) steckt.zieh(maus.x, maus.y); else if (haelt.weit) kanteLos();
}
kanteLos = () => { if (!haelt) return hervor(); if (guckt) [sanft.x, sanft.y] = guckt; guckt = null; sanft.vx = sanft.vy = 0; laesstNach(); geholt(); gezogen = { mx: maus.x, my: maus.y, x: sanft.x, y: sanft.y, weit: true }; const r = randMass(); ziel = { x: klemme(sanft.x, r, innerWidth - r), y: klemme(sanft.y, r, innerHeight - r) }; kanteNeu(); anstossen(); melden(); };
function lassFigur() {
  const g = gezogen; if (g.weit && kommtNoch(g, 'figur', () => { if (gezogen === g) lassFigur(); })) return; clearTimeout(g.uhr); gezogen = null; if (!g.weit) return auf(); spaeter = null; if (fort()) return fliege();  // noch beim Ziehen weggeschickt, oder ein Reflex begann: Die Ecke ist nie sein Platz
  fliegeAlt(ziel.x, ziel.y); weggezogen(); if (flug) return void console.log('PLATZ:[0.5,1]');  // Aurora fliegt heim (aurora_buehne.js, stammplatz); das Hauptprogramm erfährt nur, auf welchem Bildschirm
  seinPlatz = [ziel.x / innerWidth, ziel.y / innerHeight]; platzAuf = [schirm.links, schirm.oben]; console.log('PLATZ:' + JSON.stringify(seinPlatz));
  if (g.platte) { sanft.x = ziel.x; sanft.y = ziel.y; sanft.vx = sanft.vy = 0; platte.dataset.neu = '1'; setze(); legePlatte(); }
}

// Eine neue Sprechblase legt sich nicht auf die offenen Tropfen und nicht auf die Eingabe. Der Karte weicht die Eingabe selbst aus: Sie geht vor
const hinderBisher = hindernisse; hindernisse = () => hinderBisher().concat(hat(platte, 'da') && gelegt !== karte ? [platte.getBoundingClientRect()] : [], offen ? tropfen.map(q => { const [x, y] = zielVon(q), r = HALB * mass; return { left: x - r, right: x + r, top: y - r, bottom: y + r, width: 2 * r, height: 2 * r }; }) : [], amWegkreuz());

// -- Das Kreuz: eines, an dem, was unter der Maus steht -------------------------------------------------------------------------------
const nrnAuf = brett => [...new Set(gezeichnete().filter(e => e.brett === brett && e.dataset.nr).map(e => e.dataset.nr))];
function schliessbar() {  // das Oberste zuerst; aussen: Das Kreuz sitzt neben der Ecke statt darauf
  const z = [], dazu = (r, tue, mehr) => { if (r.right - r.left > 1 && r.bottom - r.top > 1) z.push({ r, tue, ...mehr }); };
  if (platte.classList.contains('da')) dazu(rechteck(platte), { was: 'tippen_zu' }, { innen: 'links' });
  if (chipsBox.classList.contains('da')) dazu(rechteck(chipsBox), { was: 'chips' });
  if (uhrBox.classList.contains('da')) dazu(rechteck(uhrBox), { was: 'stoppuhr' });
  if (pilleDa()) dazu(pilleDa(), { was: 'pille' }, { innen: 'links' });  // nur sie geht, er schaut weiter zu: Das beendet der Knopf auf ihr
  if (blase.classList.contains('da')) dazu(rechteck(blase), { was: 'blase' });
  for (const m of marken.values()) {
    if (m.fort || woanders(m)) continue; const q = kastenVon(m.form), r = { left: q.left - 16, right: q.right + 16, top: q.top - 16, bottom: q.bottom + 16 }; dazu(r, { was: 'marke', id: m.id }, { aussen: true });
    if (m.lupe) dazu(m.lupe.r, { was: 'marke', id: m.id });
    if (m.schild && m.schild.classList.contains('da') && drin(rechteck(m.schild), 4)) dazu(rechteck(m.schild), { was: 'marke', id: m.id });
  }
  for (const k of zettelkarten()) dazu(rechteck(k), { was: 'zettel', name: k.dataset.name }, { innen: true });
  for (const b of bretter().reverse()) if (!b.k.gleitet) { const nrn = nrnAuf(b.k); if (nrn.length) dazu({ left: b.l, right: b.r, top: b.o, bottom: b.u }, { was: 'tafel', nrn }); }
  for (const e of gezeichnete()) if (!e.brett && e.dataset.nr && !e.classList.contains('fremd') && !e.classList.contains('zeiger')) dazu(rechteck(e), { was: 'tafel', nrn: [e.dataset.nr] }, { aussen: true });
  return z;
}
// Sein eigenes Kreuz: gleich neben seinem Körper, auf der Seite ohne Tropfen, wo es nichts anderes verdeckt. Einmal gewählt, bleibt es dort, damit es der Maus nicht davonspringt
const WEG_R = 16, wegOrt = a => { const k = hat(figur, 'klein') && !amPlatz(), v = k ? KLEIN : mass, d = (KOERPER + (flug ? 8 : 0)) * v + WEG_R + 3, [x, y] = anker(); return [x + Math.cos(a) * d, y + (k ? 2 : 4 * mass) + Math.sin(a) * d]; };
function wegStoert(a) {
  const [x, y] = wegOrt(a), r = WEG_R + 2; let n = x < r || y < r || x > innerWidth - r || y > innerHeight - r ? 100 : 0; if (x > innerWidth - 170 && y < 52) n += 40;  // dort liegt das X des Fensters darunter
  if (y > unten() - r) n += 95; if (aufDerStelle(x, y, r)) n += 90;  // bei Aurora: die Symbole in der Taskleiste, und die Stelle, auf die sie zeigt
  if (offen) for (const q of tropfen) { const [px, py] = zielVon(q); if (Math.hypot(px - x, py - y) < HALB * mass + r + 2) n += 60; if (Math.cos(a - q.w) > .72) n += 30; }  // nicht auf einem Tropfen und nicht auf seinem Hals
  for (const q of [amKarte(), gezeigt() ? amZiel(blase, 12) : amSatz(), hat(platte, 'da') && rechteck(platte), !hat(figur, 'bedient') && pilleDa()]) if (q && kreisIn(x, y, r, q)) n += 80; return n;
}
function wegWinkel() {
  if (winkel === null || wegStoert(winkel)) { const s = anker()[0] > innerWidth / 2 ? 0 : 1, orte = [-45, -135, 45, 135, -90, 0, 180, 90, -20, -160, ...flug ? [20, 160, 65, 115, -65, -115] : []].map(g => (s ? 180 - g : g) * Math.PI / 180), wert = orte.map(wegStoert); winkel = orte[wert.indexOf(Math.min(...wert))]; } return winkel;
}
const amWegkreuz = () => { if (!nahe) return []; const [x, y] = wegOrt(wegWinkel()), r = WEG_R + 2; return [{ left: x - r, right: x + r, top: y - r, bottom: y + r, width: 2 * r, height: 2 * r }]; };
function kreuzOrt(z) {  // oben rechts. Ganz oben rechts am Bildschirm liegt das X des Fensters darunter: Dort und am Zettel sitzt es an der anderen Ecke
  if (z.figur) return wegOrt(wegWinkel()); const r = z.r, a = z.aussen ? 15 : -4, y = r.top - a, rechts = r.right + a, links = z.innen ? z.innen === 'links' || r.right > innerWidth / 2 : rechts > innerWidth - 170 && y < 52;
  return [klemme(links ? r.left - a : rechts, 20, innerWidth - 20), klemme(y, 20, innerHeight - 20)];
}
// -- Die Tafel an der Maus: überall auf ihr ziehen verschiebt sie, an einer Ecke ziehen macht sie grösser oder kleiner. Gemeldet wird nie die ganze Tafel, nur ein Stück um die Maus: Bleibt
// die Meldung aus, geht dort jeder Klick wieder durch, und das Kreuz schliesst sie auch, wenn das Hauptprogramm gerade nicht antwortet -----------------------------------------------
const UM = [110, 42], INNEN = 30, AUSSEN = 10, STEHT_MS = 400, DRAUF_MS = 140, BLEIBT = 120;  // Stück um die Maus; so weit reicht eine Ecke; so lange muss die Tafel stehen und die Maus auf ihr sein; so viel bleibt auf dem Schirm
let zug = null, unterMaus = null;  // was er gerade zieht; die Tafel unter der Maus, und an welcher Ecke er ist
const verdeckt = () => [karte, blase, platte, chipsBox, uhrBox].some(e => e.classList.contains('da') && drin(rechteck(e), 4)) || zettelkarten().some(e => drin(rechteck(e)));
function tafelSuchen() {
  if (zug) return; const jetzt = performance.now(), alt = unterMaus, b = gesperrt() || offen || gezogen || verdeckt() ? null : bretter().findLast(b => !b.k.gleitet && drin({ left: b.l, right: b.r, top: b.o, bottom: b.u }, AUSSEN)), an = (v, a, z) => v < a + INNEN ? -1 : v > z - INNEN ? 1 : 0;
  unterMaus = b ? { ...b, ecke: [an(maus.x, b.l, b.r), an(maus.y, b.o, b.u)], seit: alt && alt.k === b.k ? alt.seit : jetzt } : null;
  if (unterMaus && (!unterMaus.ecke[0] || !unterMaus.ecke[1])) unterMaus.ecke = drin({ left: b.l, right: b.r, top: b.o, bottom: b.u }) ? null : undefined;  // neben dem Rand, aber an keiner Ecke: dort ist nichts zu ziehen
  if (unterMaus && unterMaus.ecke === undefined) unterMaus = null;
  griffe.classList.toggle('da', !!unterMaus); if (unterMaus) holeTeilung(unterMaus.k); if (unterMaus) { legeGriffe(b); const [x, y] = unterMaus.ecke || []; griffe.dataset.an = unterMaus.ecke ? (y < 0 ? 'n' : 's') + (x < 0 ? 'w' : 'o') : ''; }
}
function legeGriffe({ l, o, r, u }) { Object.assign(griffe.style, { left: l + 'px', top: o + 'px', width: r - l + 'px', height: u - o + 'px' }); }
function griffFlaeche() {  // höchstens so gross wie ein Knopf, und immer dort, wo die Maus ist
  const tue = { was: 'zieh' }; if (zug) return { tue, k: [maus.x - UM[0], maus.y - UM[1], maus.x + UM[0], maus.y + UM[1]], in: 0 }; if (!unterMaus) return null;
  const { l, o, r, u, ecke, k, seit } = unterMaus, warte3 = Math.round(Math.max(seit + DRAUF_MS, (k.ab || 0) + STEHT_MS) - performance.now()), x = ecke && (ecke[0] < 0 ? l : r), y = ecke && (ecke[1] < 0 ? o : u);
  const q = ecke ? [ecke[0] < 0 ? x - AUSSEN : x - INNEN, ecke[1] < 0 ? y - AUSSEN : y - INNEN, ecke[0] < 0 ? x + INNEN : x + AUSSEN, ecke[1] < 0 ? y + INNEN : y + AUSSEN] : [Math.max(maus.x - UM[0], l), Math.max(maus.y - UM[1], o), Math.min(maus.x + UM[0], r), Math.min(maus.y + UM[1], u)];
  return q[2] > q[0] && q[3] > q[1] ? { tue, k: q, in: Math.max(0, warte3) } : null;
}
function fassAn() {
  if (!unterMaus) return; const { k, l, o, r, u, ecke } = unterMaus; eilig++;  // was darauf gerade entsteht, steht sofort fertig da
  zug = { k, ecke, r: { l, o, r, u }, mx: maus.x, my: maus.y, start: new Map(), ist: [1, l, o], soll: [1, l, o], weit: false, vor: 0 }; gemeint = null; kreuz.classList.remove('da'); nachVorn(k);
}
function zielVomZug() {
  if (zug.setztAb) return; const { ecke, r: { l, o, r, u }, mx, my } = zug, dx = maus.x - mx, dy = maus.y - my, b = r - l, h = u - o; if (!zug.weit && Math.hypot(dx, dy) < 5) return;
  if (!zug.weit && ecke) zug.teilt = !!teilungVon(zug.k); zug.weit = true; if (!ecke) {
    const m = zug.mass || 1, [x, y] = zug.los ? seite(...zug.los) : [maus.x, maus.y]; zug.soll = [m, klemme(x - (mx - l) * m, BLEIBT - b * m, innerWidth - BLEIBT), klemme(y - (my - o) * m, 4, innerHeight - BLEIBT / 2)];
    if (!zug.los) hinueber('tafel', KANTE_PX); return bewegt();
  }
  if (zug.teilt || teilungVon(zug.k)) {  // jede Seite für sich: Was darauf steht, ordnet sich nach dem Platz
    if (zug.soll.length < 4) { const [s, x, y] = zug.ist; zug.teilt = true; zug.ist = [x, y, x + b * s, y + h * s]; const t = zug.k.teilung; if (t) t.grenze = Math.min(1, eng(t, b / t.mass, h / t.mass) * .98); }
    const [x, y] = ecke, p = [Math.max(b + x * dx, 200), Math.max(h + y * dy, 110)], da = [(x < 0 ? r : innerWidth - l) - 4, (y < 0 ? u : innerHeight - o) - 4], [w, q] = genugPlatz(zug.k.teilung, Math.min(p[0], da[0]), Math.min(p[1], da[1]), [b, h], da); zug.soll = [x < 0 ? r - w : l, y < 0 ? u - q : o, x < 0 ? r : l + w, y < 0 ? u : o + q]; return bewegt();
  }
  const [ex, ey] = ecke, frei = [(ex < 0 ? r - 4 : innerWidth - 4 - l) / b, (ey < 0 ? u - 4 : innerHeight - 4 - o) / h];  // die Ecke gegenüber bleibt, wo sie ist, und die Tafel behält ihre Form
  const s = klemme(1 + (ex * dx * b + ey * dy * h) / (b * b + h * h), Math.max(180 / b, 90 / h), Math.max(...[Math.min(...frei), 1])); zug.soll = [s, ex < 0 ? r - b * s : l, ey < 0 ? u - h * s : o]; bewegt();
}
function stelleZug(wo, fertig) {
  if (zug.ecke) holeTeilung(zug.k); if (wo.length === 4) { legeGriffe({ l: wo[0], o: wo[1], r: wo[2], u: wo[3] }); const wach = stelleTeilung(zug.k, wo, fertig); if (bretter().length > 1) { Object.assign(zug.k.dataset, { l: wo[0], o: wo[1], r: wo[2], u: wo[3] }); schichte(); } return wach; }
  const [s, x, y] = wo;
  const { k, r: { l, o, r, u }, start } = zug, w = [s, x - s * l, y - s * o]; setzeBrett(k, x, y, x + (r - l) * s, y + (u - o) * s); legeGriffe({ l: x, o: y, r: x + (r - l) * s, u: y + (u - o) * s });
  for (const e of aufBrett(k)) { if (!start.has(e)) start.set(e, e.lage || LAGE0); setzeLage(e, danach3(w, start.get(e))); }
  if (bretter().length > 1) { Object.assign(k.dataset, { l: x, o: y, r: x + (r - l) * s, u: y + (u - o) * s }); schichte(); }  // schiebt er sie über eine andere, scheint deren Schrift nicht durch
}
function bewegt() { if (zug && !zug.laeuft) { zug.laeuft = true; zug.vor = performance.now(); requestAnimationFrame(zugTakt); } }
function zugTakt(jetzt) {  // die Maus meldet sich alle paar Hundertstel, dazwischen gleitet sie hinterher
  if (!zug) return; if (zug.k.classList.contains('weg')) return lassTafel(false); const n = ruhig ? 1 : 1 - Math.exp(-Math.max(jetzt - zug.vor, 1) / 28); zug.vor = jetzt; zug.ist = zug.ist.map((v, i) => v + (zug.soll[i] - v) * n);
  const wach = stelleZug(zug.ist), rest = zug.ist.map((v, i) => Math.abs(v - zug.soll[i])); if (wach || (rest.length === 4 ? Math.max(...rest) : rest[1] + rest[2] + rest[0] * 1000) > .3) requestAnimationFrame(zugTakt); else { zug.laeuft = false; if (zug.setztAb) lassTafel(); }
}
function lassTafel(melde3 = true, eilt = false) {
  if (!zug) return; const z = zug; clearTimeout(z.uhr);
  if (melde3 && z.drueben && !z.setztAb && zugGeht()) {  // drüben zeichnet das Hauptprogramm sie neu: Dafür muss sie ganz auf dem Bildschirm liegen. Ragt sie hinaus, gleitet sie herein
    const [s, x, y] = z.soll, w = [s, klemme(x, 8, innerWidth - 8 - (z.r.r - z.r.l) * s), klemme(y, 8, innerHeight - 8 - (z.r.u - z.r.o) * s)]; z.setztAb = true; z.soll = w; if (Math.hypot(w[1] - x, w[2] - y) > 1 && !ruhig && !eilt) return bewegt();
  }
  eilig--; if (z.weit && !z.k.classList.contains('weg')) {
    stelleZug(z.soll, true); const [s, x, y] = z.soll, frei = z.soll.length === 4, q = frei ? { l: z.soll[0], o: z.soll[1], r: z.soll[2], u: z.soll[3] } : { l: x, o: y, r: x + (z.r.r - z.r.l) * s, u: y + (z.r.u - z.r.o) * s }; ['l', 'o', 'r', 'u'].forEach(n => { z.k.dataset[n] = q[n]; }); z.k.ab = performance.now() - STEHT_MS;
    const kopf = aufBrett(z.k).find(e => e.dataset.nr && e.classList.contains('kopf')) || aufBrett(z.k).find(e => e.dataset.nr); if (melde3 && kopf) console.log('TAFEL:' + JSON.stringify({ nr: kopf.dataset.nr, k: [q.l, q.o, q.r, q.u], dpr: devicePixelRatio, ...(z.drueben ? { drueben: true } : {}), ...(frei && z.k.teilung ? { plan: z.k.teilung.wahl } : {}) }));
    zug = null; reihe(() => frei ? vollende(z.k).then(() => { z.k.teilung = null; z.k.gefragt = 0; holeTeilung(z.k); return angelangt(z.k); }) : angelangt(z.k));
  }
  zug = unterMaus = null; tafelSuchen(); melden();
}
bewegtTafel = () => { if (zug && zug.weit) zielVomZug(); }; lassLos = () => lassTafel(true, true); tafelBewegt = () => { tafelSuchen(); kreuzSuchen(); melden(); };
function kreuzSuchen() {
  const alt = gemeint, er = nahe && !gezogen && !zug && !griff && !gesperrt(), alle = er ? [{ figur: true, tue: { was: 'figur_weg' } }] : karte.classList.contains('da') && drin(rechteck(karte)) ? [] : schliessbar(), da = kreuz.classList.contains('da'), amAlten = da && drin(rechteck(kreuz), 14);
  const gleich = z => alt && z.tue.was === alt.tue.was && (z.tue.id === alt.tue.id) && z.tue.name === alt.tue.name && (z.tue.was !== 'tafel' || z.tue.nrn.some(n => alt.tue.nrn.includes(n)));
  const z = er ? alle[0] : (amAlten ? alle.find(gleich) : null) || alle.find(q => drin(q.r, 6));  // ist die Maus an ihm, ist er gemeint, was auch darunter liegt: Es gibt immer nur ein Kreuz
  if (!z || offen && !er || gezogen || zug) { clearTimeout(kreuzUhr); kreuzUhr = 0; gemeint = null; if (da) kreuz.classList.remove('da'); return; }
  const wechselt = !gleich(z); gemeint = z;
  if (wechselt) { kreuz.classList.remove('da'); clearTimeout(kreuzUhr); kreuzUhr = setTimeout(() => { if (gemeint) { stelleKreuz(); kreuz.classList.add('da'); melden(); } }, KREUZ_MS); }
  else if (da) stelleKreuz();
}
function stelleKreuz() { const [x, y] = kreuzOrt(gemeint); kreuz.style.left = Math.round(x) + 'px'; kreuz.style.top = Math.round(y) + 'px'; setzeTue(kreuz, gemeint.tue); }
function sageKreuz() {  // das Schildchen: was weggeht. Links vom Kreuz, am linken Rand rechts davon
  const an = kreuz.classList.contains('da') && kreuz.classList.contains('drauf'), was = an && wasTut(kreuz), text = an ? namen['zu_' + was] || namen.zu_sonst || '' : ''; kreuzwort.classList.toggle('da', !!text); if (!text) return;
  if (kreuzwort.textContent !== text) kreuzwort.textContent = text; const x = parseFloat(kreuz.style.left), y = parseFloat(kreuz.style.top), b = kreuzwort.offsetWidth, h = kreuzwort.offsetHeight, l = x - 24 - b;
  kreuzwort.style.transform = `translate(${Math.round(l < 8 ? x + 24 : l)}px,${Math.round(klemme(y - h / 2, 4, innerHeight - h - 4))}px)`;
}
amKreuz = () => kreuz.classList.contains('da') && drin(rechteck(kreuz), 14);

// -- Wo gerade Knöpfe stehen ----------------------------------------------------------------------------------------------------------
const steht = new WeakMap(), sichtbar = e => hat(e, 'tropfen') || getComputedStyle(e).visibility === 'visible' && !e.closest('.weg');
// Ein Tropfen zählt vom ersten Augenblick an dort, wo er hinkommt, und nur, solange die Tropfen offen sind: Die Marke am Körper ist kein Knopf
const knopfOrt = e => { const q = tropfen.find(q => q.e === e); if (e === kuppe && haelt && haelt.weit) return { left: -60, right: -40, top: -60, bottom: -40, width: 20, height: 20 }; if (!q) return e.getBoundingClientRect(); const [x, y] = zielVon(q), r = HALB * mass + 3; return { left: x - r, right: x + r, top: y - r, bottom: y + r, width: offen ? 2 * r : 0, height: 2 * r }; };
// Was man an einer Stelle zuoberst sieht, bekommt dort den Klick, nie etwas, das darunter liegt: in der Reihenfolge der Ebenen aus den .css
const EBENE = { karte: 0, kartengrund: 1, kreuz: 2, reflexknopf: 3, reflex: 4, tropfen: 5, helfer: 6, pille: 7, figur: 8, satz: 9, tafel: 10, kante: 11 };
const ebeneVon = e => entscheide.contains(e) ? EBENE.karte : e === kreuz || platte.contains(e) || e === fertigKnopf ? EBENE.kreuz : e.closest('.rx') ? EBENE.reflexknopf : e.closest('#schau') ? EBENE.pille : e === koerper ? EBENE.figur : e === kuppe ? EBENE.kante : EBENE.tropfen;
// Was zudeckt, das Oberste zuerst: die Karte, das Ergebnis einer Sammelkarte (solange sie fragt, liegt die gewöhnliche gleich gross darunter), die Helfer, sein Satz
const deckende = () => [[karte, EBENE.kartengrund], ...hat(karte, 'sammlung') ? [] : [...document.querySelectorAll('.sk-karte.sk-da,.sk-pille.sk-da')].map(e => [e, EBENE.kartengrund]), [chipsBox, EBENE.helfer], [blase, EBENE.satz]].filter(([e]) => hat(e, 'da') || hat(e, 'sk-da')).map(([e, z]) => ({ e, z, r: rechteck(e) }));
// Karte, Satz und Helfer decken zu, was darunter liegt: Ein Klick darauf löst dort nichts aus, ohne dass man es sähe. Wie von der Tafel gehört ihm nur ein Stück um die Maus, und er bewirkt nichts.
// Er gilt erst, wenn die Fläche einen Moment stand und die Maus auf ihr ist: Ging sie eben erst auf, meinte er noch das Fenster darunter
// Kam die Maus zur Fläche oder die Fläche zur Maus? Satz und Helfer kommen ungefragt. Gehen sie dort auf, wo er gerade arbeitet, gehört ihm weiterhin das Fenster darunter, egal in welchem Takt er klickt, bis er
// die Maus einmal von ihnen weggenommen hat. Wer danach auf sie fährt, sieht sie und meint sie. Die Karte wartet auf ihn und gilt auch dann, wenn sie unter der Maus aufging
const stehtSeit = new Map(), kamZurMaus = new Set(), daraufWar = new Set(), WEG_PX = 24, NIE_MS = 9999; let grund = null, mausVor = maus;
function siehNach() {  // bei jeder Bewegung der Maus, auch wenn es gerade keine Knöpfe gibt: Sonst wüsste niemand, wo sie war, als die Fläche aufging
  const jetzt = performance.now(), alle = deckende(); for (const e of stehtSeit.keys()) if (!alle.some(d => d.e === e)) for (const m of [stehtSeit, kamZurMaus, daraufWar]) m.delete(e);
  for (const { e, z, r } of alle) {
    if (!stehtSeit.has(e)) stehtSeit.set(e, jetzt); if (!drin(r, WEG_PX)) kamZurMaus.delete(e); if (!drin(r)) { daraufWar.delete(e); continue; }
    if (!daraufWar.has(e) && z > EBENE.kartengrund && drin(r, 0, mausVor)) kamZurMaus.add(e); daraufWar.add(e);  // sie liegt jetzt, wo die Maus schon vorher war
  }
  mausVor = maus; return alle;
}
function deckel(alle, knoepfe) {
  const jetzt = performance.now(), oben = alle.find(d => drin(d.r)); if (!oben || gezogen || haelt) { grund = null; return null; } if (!grund || grund.e !== oben.e) grund = { e: oben.e, um: jetzt }; const { e, z, r } = oben;
  // Hindurch geht er nur ins Fenster: Liegt darunter noch etwas von Morph, träfe er unsichtbar, was hinter diesem liegt
  const durch = kamZurMaus.has(e) && !alle.some(d => d !== oben && drin(d.r)) && !bretter().some(b => drin({ left: b.l, right: b.r, top: b.o, bottom: b.u })) && !knoepfe.some(f => f.z > z && drin({ left: f.k[0], top: f.k[1], right: f.k[2], bottom: f.k[3] }));
  return { tue: { was: 'nichts' }, z, k: [Math.max(maus.x - UM[0], r.left), Math.max(maus.y - UM[1], r.top), Math.min(maus.x + UM[0], r.right), Math.min(maus.y + UM[1], r.bottom)], in: durch ? NIE_MS : Math.max(0, Math.round(Math.max(grund.um + DRAUF_MS, stehtSeit.get(e) + STEHT_MS) - jetzt)) };
}
liestEr = () => { const d = siehNach().find(d => d.e === blase); return !!d && drin(d.r) && !kamZurMaus.has(blase); };
function flaechen() {
  const zugedeckt = siehNach(); if (gesperrt()) return []; reflexWeicht(); if (zug && zug.weit && !karte.classList.contains('da')) return [griffFlaeche()]; if (offen) legePlatte(); const jetzt = performance.now(), karteDa = karte.classList.contains('da'), blind = document.body.classList.contains('ohnemaus'), aus = sammelFlaechen(blind).map(f => ({ ...f, z: EBENE.karte }));  // was auf einer Sammelkarte liegt, geht allem anderen vor
  for (const e of document.querySelectorAll('[data-tue]')) {
    if (e === koerper && (ruht === 'weg' || inBewegung())) { steht.delete(e); continue; }  // er ist in der Kante, geht eben hinein oder kommt heraus
    const r = knopfOrt(e), aufKarte = entscheide.contains(e), immer = aufKarte || platte.contains(e) || !!gezogen && e === koerper || !!haelt && e === kuppe;  // zieht er schon, liegt die Kuppe draussen: Das Loslassen ist dann kein Klick mehr
    if (!r.width || !sichtbar(e) && !(haelt && e === kuppe) || aufKarte && (!karteDa || flug && +getComputedStyle(karte).opacity < .98)) { steht.delete(e); continue; }  // Aurora öffnet sich eben erst zur Karte: Bis man die Knöpfe ganz sieht, gilt kein Klick darauf
    if (!immer && Math.hypot(Math.max(r.left - maus.x, 0, maus.x - r.right), Math.max(r.top - maus.y, 0, maus.y - r.bottom)) > NAH_PX) continue;
    let s = steht.get(e); if (!s || Math.hypot(s.x - r.left, s.y - r.top) > 2 || s.tue !== e.dataset.tue) steht.set(e, s = { x: r.left, y: r.top, tue: e.dataset.tue, seit: jetzt });
    const tue = JSON.parse(e.dataset.tue); if (tue.was === 'tippen' || tue.was === 'tippen_ab') { const q = schreibfeld.getBoundingClientRect(); tue.kasten = [q.left, q.top, q.right, q.bottom]; }
    aus.push({ tue, z: ebeneVon(e), k: [r.left, r.top, r.right, r.bottom], in: blind ? NIE_MS : Math.max(0, Math.round((REIF[tue.was] ?? REIF_SONST) - (jetzt - s.seit))), rund: !!e.dataset.rund });
    if (blind) steht.delete(e);  // gemeldet, damit der Fang es wieder versucht, aber unsichtbar: Seine Zeit beginnt erst, wenn man ihn wieder sieht
  }
  const dazu = (f, z) => { if (f) aus.push({ ...f, z }); }; dazu(griffFlaeche(), EBENE.tafel); dazu(reflexGriff(), EBENE.reflex); const d = deckel(zugedeckt, aus); if (d) aus.push(d); aus.sort((a, b) => a.z - b.z);
  let summe = 0; return aus.filter(f => (summe += (f.k[2] - f.k[0]) * (f.k[3] - f.k[1])) <= ALLE).map(({ z, ...f }) => f);  // zusammen zu gross: Dann fehlt das Unterste, statt dass keiner mehr gilt
}
function melden() {  // bei jeder Bewegung und solange etwas da ist immer wieder: Bleibt die Meldung aus, gilt keiner der Knöpfe mehr
  clearTimeout(neuUhr); const f = flaechen(), karteDa = karte.classList.contains('da'); if (f.length || gemeldet) console.log('FLAECHEN:' + JSON.stringify({ f, dpr: devicePixelRatio, immer: karteDa }));
  gemeldet = f.length > 0; if (gemeldet || karteDa || platte.classList.contains('da')) neuUhr = setTimeout(melden, NEU_MS);  // eine Karte wartet vielleicht, ohne dass sich die Maus je bewegt
}
// Gleitet die Karte, stehen ihre Knöpfe nicht mehr, wo sie gemeldet sind: gleich neu, sonst gälte dort, wo eben noch "Ja" stand, weiterhin ein Ja
{ const bisher = stelle; let bei = null; stelle = (k, p) => { bisher(k, p); if (k !== karte || !hat(karte, 'da') || bei && Math.hypot(p.x - bei[0], p.y - bei[1]) <= 2) return; bei = [p.x, p.y]; melden(); }; }
function drauf() {
  let anders = false; const oben = deckende().find(d => drin(d.r)); for (const e of document.querySelectorAll('[data-tue]')) {
    const r = knopfOrt(e), nah = r.width && !gesperrt() && drin(r) && (!oben || ebeneVon(e) < oben.z), an = !!nah && (!e.dataset.rund || Math.hypot(maus.x - (r.left + r.right) / 2, maus.y - (r.top + r.bottom) / 2) <= r.width / 2) && sichtbar(e); if (an !== e.classList.contains('drauf')) { e.classList.toggle('drauf', an); anders = true; }
  }
  if (anders) sageSatz(); sageKreuz();
}
function blick() {
  if (gesperrt()) { if (!(zieht && zugGeht())) lassTafel(true, true); zu(); gemeint = unterMaus = null; kreuz.classList.remove('da'); kreuzwort.classList.remove('da'); griffe.classList.remove('da'); return melden(); }
  reflexMaus(); zupfe(); if (gezogen) zieheMit(); if (zug) { zielVomZug(); if (zug && zug.weit && !karte.classList.contains('da')) { if (kreuz.classList.contains('da')) kreuzSuchen(); return melden(); } }  // solange er zieht, zählt nur das: Nach jedem Knopf zu sehen kostete die Hälfte jedes Bildes
  const [x, y] = mitte(), weg = Math.hypot(maus.x - x, maus.y - y) / mass, an = !griff && !gezogen && ruht !== 'weg' && !inBewegung() && performance.now() > sperreBis && (offen || nahe ? weg < RAUS + HALB + 22 : weg < (ruht ? 36 : HOF) && !aufDerStelle(maus.x, maus.y, 0) && !((hat(figur, 'daheim') || unterwegs()) && maus.y >= unten()) && !seineMaus());  // wer unter ihr zu einem Symbol in der Taskleiste will, meint nicht sie
  if (an) { clearTimeout(wegUhr); wegUhr = 0; if (!offen && !nahe && !hinUhr && !platte.classList.contains('da')) hinUhr = setTimeout(auf, HIN_MS); }
  else { clearTimeout(hinUhr); hinUhr = 0; if ((offen || nahe) && !wegUhr) wegUhr = setTimeout(zu, WEG_MS); }
  tafelSuchen(); kreuzSuchen(); drauf(); melden();
}

// -- Wie gross er ist und wie gross die Schrift auf Karte, Satz, Zettel und Hinweisen (die auf der Tafel gehört zur Zeichnung und bleibt) --------------
// Beim Zeichnen und an der Tafel ist er immer gleich klein. Gemalt wird er in der Grösse, in der man ihn sieht: Gross gezogen wäre er unscharf
function stelleGroesse(vorher) {  // vorher: wie gross er eben noch zu sehen war; von dort gleitet er in die neue
  const k = figur.classList.contains('klein'), g = k ? 1 : mass; figur.style.setProperty('--g', g); koerper.style.width = koerper.style.height = Math.min(2 * KOERPER * mass, GROESSTER) + 'px'; koerper.style.top = tiefer() + 'px';
  for (const [e, klein2] of [[blob, .6], ...typeof morph === 'object' && morph.isConnected ? [[morph, KLEIN]] : []]) {
    if ((e.mass || 1) !== g) { e.mass = g; e.size = 120 * g; e.style.translate = g === 1 ? '' : `${-60 * (g - 1)}px ${-60 * (g - 1)}px`; if (e.geht) e.male(); }
    const soll = k ? klein2 : 1; if (!ruhig && vorher && Math.abs(vorher / g - soll) > .01) e.animate([{ scale: vorher / g }, { scale: soll }], { duration: 320, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }
  if (griff && (!flug || flug.spitz)) leib.zeige(...SPITZE);  // er zeichnet schon: Seine Spitze rechnet ab seiner Grösse, sie gilt also neu
}
const zuSehen = () => figur.classList.contains('klein') ? KLEIN : mass;
const kleinBisher = klein; klein = () => { const war = zuSehen(); kleinBisher(); if (war === zuSehen()) return; if (mass !== 1) stelleGroesse(war); belege(); };
stelleGroesse();

// -- Nachrichten ----------------------------------------------------------------------------------------------------------------------
const alt = { ...tu }, danach = (name, f) => { const vor = tu[name]; tu[name] = d => { vor(d); f(d); }; };
danach('maus', blick); for (const n of ['stand', 'persistent', 'arbeit', 'unterricht', 'zuschauen']) danach(n, belege);
for (const n of ['schlaf', 'umkreisen', 'foto', 'umzug']) danach(n, () => { stelleTropfen(); kantenMaus(); blick(); });
danach('schirm', () => { mitgekommen(); zu(); platte.dataset.neu = '1'; legePlatte(); blick(); });
danach('karte_weg', () => { belege(); melden(); });
// Hat er das Mikrofon hier ausgeschaltet, schläft er nicht: Er liegt nicht flach da, nur sein Licht ist aus
let letzter = null; const zeigeZustand = d => { letzter = d; alt.zustand(hoert.stumm && d.zustand === 'stopped' ? { ...d, zustand: 'idle' } : d); belege(); }; tu.zustand = zeigeZustand; { const wo = tu.wo; tu.wo = d => { wo?.(d); zusatz = !!d.an; belege(); }; }
if (typeof faerbe === 'function') { const bisher = faerbe; faerbe = () => { bisher(); if (taub() && zustand === 'idle') { morph.farbe = 'grau'; morph.wach(); } }; }  // Licht heisst: Er hört
tu.karte = d => {
  const k = d.knoepfe || {}, kurz = d.kurz || {}; zu(); entscheide.replaceChildren(...['ja', 'nein', 'nichtmehr'].filter(w => k[w]).map(w => {
    const e = neu('knopf ' + w, null), t = document.createElement('span'); t.textContent = k[w]; e.append(t); if (kurz[w]) { const s = document.createElement('small'); s.textContent = kurz[w]; e.append(s); } setzeTue(e, { was: w, karte: d.karte }); return e;
  }));
  betont(kurzHinweis, d.hinweis_kurz, d.tasten); karte.classList.toggle('kurz', !!d.hinweis_kurz); alt.karte(d); belege(); if (platte.classList.contains('da')) { platte.dataset.neu = '1'; legePlatte(); } melden();
};
tu.chips = d => {  // weggeklickt bleibt die Liste weg, bis ein anderer Helfer dabei ist oder einer etwas braucht
  const l = Array.isArray(d.chips) ? d.chips.filter(Boolean) : [], wer = l.map(c => c.name).join('|'); if (chipsZu && (wer !== chipsZu || l.some(c => ['wartet', 'fehler'].includes(c.zustand)))) chipsZu = '';
  alt.chips(d); chipsBox.dataset.wer = wer; if (chipsZu) chipsBox.classList.remove('da');
};
tu.aufnahme = d => { alt.aufnahme(d); if (d.an) { fertigKnopf.textContent = namen.fertig || ''; $('aufnahme').append(fertigKnopf); } melden(); };
tu.lauscht = d => {  // hört er zu? Und die Wörter an den Knöpfen
  const war = !!hoert.stumm; hoert = d; namen = d.worte || {}; fertigKnopf.textContent = namen.fertig || ''; if (war !== !!d.stumm && letzter) zeigeZustand({ zustand: letzter.zustand }); if (typeof faerbe === 'function') faerbe(); belege();
};
tu.bedienung = d => {  // [buehne] figur und schrift: gilt sofort, auch für das, was schon dasteht
  const war = zuSehen(); if (Number.isFinite(d.figur)) mass = klemme(d.figur, .8, 1.5); if (Number.isFinite(d.schrift)) { const s = klemme(d.schrift, 1, 1.3), w = document.documentElement; w.style.setProperty('--s', s); w.classList.toggle('grosseschrift', s !== 1); } immerKlein = !!d.klein; const wohnt = stamm; stamm = !!d.stamm;
  zu(); stelleGroesse(war); platte.dataset.neu = '1'; legePlatte(); belege(); if (!griff) { if (flug && !fort()) flug.passe(); else fliege(ziel.x, ziel.y); } legeAlle(); zettelPlatz(); melden(); regung(); if (stamm !== wohnt && zustand === 'idle') heim(true);
};
tu.platz = d => {  // wohin er ihn beim letzten Mal zog, als Anteil des Bildschirms: Das gibt es auf jedem, auch wenn einer fehlt oder kleiner ist
  const w = Array.isArray(d.wo) && d.wo.length === 2 && d.wo.every(v => Number.isFinite(v) && v >= 0 && v <= 1) ? d.wo : null, anders = w && !(seinPlatz && w.every((v, i) => Math.abs(v - seinPlatz[i]) < .001)); const weg = !w && !!seinPlatz && stamm; seinPlatz = w; platzAuf = w && Array.isArray(d.auf) ? d.auf : null; if ((anders || weg) && zustand === 'idle' && !gezogen) heim(true);  // was er eben selbst hierhin zog, bleibt liegen
};
const alsKasten = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
tu.tippen = () => {  // gesagt statt geklickt: Das Feld geht auf, wo es auch nach dem Klick aufginge
  legePlatte(); console.log('EINTIPPEN:' + JSON.stringify({ f: [{ tue: { was: 'tippen', kasten: alsKasten(schreibfeld) }, k: alsKasten(platteAb) }], dpr: devicePixelRatio }));
};
tu.eingabe = d => { platte.classList.toggle('da', !!d.an); if (d.an) zu(); nachholen(); melden(); };
tu.finger = d => {
  const was = d.tue && d.tue.was; if (d.bei) roh = d.bei; document.body.classList.toggle('ohnemaus', d.wie === 'blind' || d.wie !== 'sieht' && document.body.classList.contains('ohnemaus'));  // über einem Fenster mit mehr Rechten sieht der Fang nichts: dann keine Knöpfe
  for (const e of document.querySelectorAll('.unten[data-tue]')) e.classList.remove('unten');
  if (d.wie === 'unten') { for (const e of document.querySelectorAll('[data-tue]')) if (wasTut(e) === was && (e !== kreuz || kreuz.classList.contains('da'))) e.classList.add('unten'); if (was === 'zieh') fassAn(); if (was === 'reflexzug') reflexFinger(true); if (was === 'hervor' && kuppeDa) { haelt = { x: maus.x, y: maus.y, weit: false }; if (steckt) steckt.pack(maus.x, maus.y); } if (was === 'figur') { const [x, y] = anker(); gezogen = { mx: maus.x, my: maus.y, x, y, weit: false }; } return; }
  if (d.wie === 'blind' || d.wie === 'sieht') return melden();
  if (haelt && (d.wie === 'los' || d.wie === 'klick')) { haelt = null; if (steckt) steckt.los(); kantenMaus(); }
  if (gezogen && (d.wie === 'los' || d.wie === 'klick')) lassFigur();
  if (d.wie === 'los' || d.wie === 'klick') reflexFinger(false);
  if (zug && (d.wie === 'los' || d.wie === 'klick')) { const z = zug; if (!(zugGeht() && kommtNoch(z, 'tafel', () => { if (zug === z) lassTafel(); }))) lassTafel(); } if (d.wie !== 'klick') return;
  sammelKlick(d.tue || {});
  if (was === 'tafel') nimm(d.tue.nrn || []);  // sofort, auch wenn das Hauptprogramm gerade nicht antwortet: Sonst fingen Tafel und Kreuz weiter Klicks ab
  if (was === 'pille') pilleWeg();
  if (was === 'figur_weg') { spaeter = null; sperreBis = performance.now() + 1500; zu(); }  // wohin, sagt gleich das Hauptprogramm. Bis dahin öffnet sich unter der stehenden Maus nichts wieder
  if (was === 'chips') { chipsZu = chipsBox.dataset.wer || ''; chipsBox.classList.remove('da'); legeAlle(); }
  if (!['figur', 'halt', 'mikro', 'zieh', 'reflexzug', 'nichts'].includes(was)) { gemeint = null; kreuz.classList.remove('da'); sageKreuz(); }
  tafelSuchen(); melden();
};
vorrang = () => !haelt && (gesperrt() || !!gezogen || seineMaus() || verdeckt() || bretter().some(b => drin({ left: b.l, right: b.r, top: b.o, bottom: b.u }))); kanteNeu = () => { belege(); melden(); };
anDerMaus = () => !!gezogen && !!gezogen.weit; passeGroesse = stelleGroesse;
haeltIhn = () => !!gezogen || nahe || hat(platte, 'da');
folgeFigur(); belege(); sammelMelden = melden;
}
