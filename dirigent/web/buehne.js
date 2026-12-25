// Bühne: Figur, Sprechblase, Entwurfskarte und Zeichnungen über dem ganzen Bildschirm. Zeigt nur an, handelt nie.
// Alle Befehle kommen in echten Pixeln; hier wird auf Seitenpixel umgerechnet. Text geht nur über textContent hinein.
const $ = id => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
const figur = $('figur'), blob = figur.querySelector('dirigent-blob'), blase = $('blase'), karte = $('karte'), tafel = $('tafel');
let leib = blob, griff = null;  // leib: wer die Bewegung bekommt. figuren.js setzt den flüssigen Körper ein, wenn die Grafikkarte mitmacht
const ruhig = matchMedia('(prefers-reduced-motion: reduce)').matches;
let schirm = { links: 0, oben: 0 }, sanft = { x: innerWidth - 110, y: innerHeight - 130, vx: 0, vy: 0 };
// Wie gross er ist (Einstellung [buehne] figur, setzt bedienung.js). Beim Zeichnen und an der Tafel ist er immer gleich klein, dort zählt 1: Seine Spitze zeigt auf den Punkt genau
let mass = 1; const figurMass = () => figur.classList.contains('klein') ? 1 : mass, randMass = () => 56 * Math.max(1, mass);  // randMass: so weit bleibt seine Mitte vom Rand des Bildschirms weg
let umgeben = false;  // sind seine Knöpfe rund um ihn offen (bedienung.js)? Dann rücken Satz und Karte weiter weg
let ziel = { x: sanft.x, y: sanft.y }, zustand = 'idle', laeuft = false, vorige = 0, maus = { x: -999, y: -999 }, roh = null;  // roh: die Maus in echten Pixeln, wie sie kam. Zieht die Bühne um, gilt daraus gleich die neue Stelle
let arbeit = Promise.resolve(), kapitel = 0, heimweg = 0, blasenUhr = 0, schlaeft = false;
// Aurora (aurora_buehne.js) fliegt selbst und hat einen Stammplatz über der Taskleiste. Ohne sie ist flug leer, und die Feder in takt() führt die Figur
let flug = null, anDerMaus = () => false, passeGroesse = () => {};  // anDerMaus: Der Nutzer zieht sie gerade. passeGroesse: ein anderer Körper braucht dieselbe Grösse (beide bedienung.js)
const leisten = new Map(), leiste = () => leisten.get(schirmName()) || {};  // je Bildschirm: wo die Taskleiste beginnt, und ob dort etwas alles füllt (buehne.py, sagt es nur ihr)
const unten = () => { if (!flug) return innerHeight - leistenHoehe(); const y = Number.isFinite(leiste().unten) ? seite(0, leiste().unten)[1] : innerHeight; return y > innerHeight * .5 && y < innerHeight ? y : innerHeight; }, vollbild = () => !!flug && !!leiste().voll;
const HALTEN_MS = 60000;  // Zeichnungen verblassen nach einer Minute, wenn der Dirigent nichts anderes sagt
const uhren = new Map();  // Element -> seine Uhr; beim Wischen gelöscht, sonst hielte die Uhr die Zeichnung bis zu 24 Stunden im Speicher
function verblassen(e, ms) { e.bis = performance.now() + (ms || HALTEN_MS); uhren.set(e, setTimeout(() => { uhren.delete(e); e.classList.add('weg'); e.classList.remove('da'); setTimeout(() => e.remove(), 300); }, ms || HALTEN_MS)); }
// Flächen, die Blase und Figur nicht verdecken sollen: seine Zeichnungen, ihre Schilder und die Kreise des Nutzers
function hindernisse() {
  return [...tafel.querySelectorAll('g:not(.weg):not(.fremd):not(.zeiger)'), ...document.querySelectorAll('.brett:not(.weg):not(.fremd), .schild.da:not(.fremd), #chips.da .chip, #arbeit.an #arbeitsschild, #stoppuhr.da, #prompt.da, #zettel:not(.aus) .zettelkarte:not(.weg)')]
    .map(e => e.getBoundingClientRect()).concat(markenZiele()).filter(r => r.width > 0 && r.height > 0);
}
function ueberdeckt(l, o, b, h, hin) {
  return hin.reduce((s, r) => s + Math.max(0, Math.min(l + b, r.right) - Math.max(l, r.left)) * Math.max(0, Math.min(o + h, r.bottom) - Math.max(o, r.top)), 0);
}

const seite = (x, y) => [(x - schirm.links) / devicePixelRatio, (y - schirm.oben) / devicePixelRatio];
// Die Bühne liegt immer auf dem Bildschirm, auf dem er gerade arbeitet. Zeichnungen gehören zu ihrem Bildschirm: Wechselt die
// Bühne, verschwinden sie, bis sie wieder dort liegt (sonst stünde eine Liste plötzlich auf dem anderen Bildschirm).
// Umzug (buehne.py Umzug): "umzug" blendet alles aus und stellt fertig, was gerade entsteht, noch am alten Ort. Dann bewegt sich das Fenster, "passt"
// meldet, wenn es Grösse und Skalierung des neuen Bildschirms hat, und "schirm" zeigt, was dorthin gehört.
let zieht = null;  // solange sie umzieht: wie gross sie vorher war
const bild2 = () => new Promise(r => { requestAnimationFrame(() => requestAnimationFrame(r)); setTimeout(r, 120); });  // erst wenn gemalt ist, was jetzt gilt
function ziehUm(d) {
  zieht = zieht || [innerWidth, innerHeight]; stift(); document.body.style.opacity = '0';
  Promise.race([Promise.all([arbeit, bild2()]), warte(1200)]).then(() => melde({ art: 'umzug', nr: d.nr, ok: true }));
}
function meldePassend(d) {
  const passt = () => Math.abs(innerWidth * devicePixelRatio - d.breite) < 4 && Math.abs(innerHeight * devicePixelRatio - d.hoehe) < 6, bis = performance.now() + 700;
  const sieh = () => { if (passt() || performance.now() > bis) melde({ art: 'passt', nr: d.nr, ok: passt() }); else setTimeout(sieh, 12); }; sieh();
}
function angekommen() {  // die Figur steht sofort an der Stelle, an der sie auf dem alten Bildschirm stand, statt herüberzufliegen
  if (!zieht) return; const [b, h] = zieht; zieht = null; document.body.style.opacity = '';
  const r = randMass(); sanft = { x: klemme(sanft.x / b * innerWidth, r, innerWidth - r), y: klemme(sanft.y / h * innerHeight, r, innerHeight - r), vx: 0, vy: 0 }; ziel = { x: sanft.x, y: sanft.y }; bahn = []; schweif.setAttribute('d', ''); setze();  // auch sein Schweif bleibt drüben
  for (const k of lage.keys()) if (k.classList.contains('da')) legeDaneben(k, true);
}
const schirmName = () => `${schirm.links},${schirm.oben}`, mausHier = () => { if (roh) { const [x, y] = seite(...roh); maus = { x, y }; } };
function nurHier() {
  for (const e of [...tafel.children, ...document.querySelectorAll('.schild, .brett')])
    if (e.dataset.schirm) e.classList.toggle('fremd', e.dataset.schirm !== schirmName());
}
const klemme = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b));
const warte = ms => new Promise(r => setTimeout(r, ms));

function takt(jetzt) {
  const dt = Math.min((jetzt - vorige) / 1000 || .016, .034); vorige = jetzt;
  if (flug) { /* sie bewegt sich in ihrem eigenen Takt */ }
  else if (griff) {                        // er zeichnet: Seine Spitze bleibt auf der Tinte, nur der Weg zum nächsten Strich ist weich
    const s = Math.exp(-dt * 38); griff.dx *= s; griff.dy *= s; sanft = { x: griff.x + griff.dx, y: griff.y + griff.dy, vx: 0, vy: 0 };
  } else if (!inBewegung()) for (let i = 0; i < 2; i++) {     // gedämpfte Feder, kurzes Überschwingen. Geht er in die Kante oder kommt er heraus, führt ihn morph.js (Versteck)
    const h = dt / 2;
    sanft.vx += ((ziel.x - sanft.x) * 190 - sanft.vx * 22) * h; sanft.vy += ((ziel.y - sanft.y) * 190 - sanft.vy * 22) * h;
    sanft.x += sanft.vx * h; sanft.y += sanft.vy * h;
  }
  laeuft = flug ? flug.fliegt || inBewegung() : griff ? Math.hypot(griff.dx, griff.dy) > .3 : !inBewegung() && (Math.hypot(ziel.x - sanft.x, ziel.y - sanft.y) > .3 || Math.hypot(sanft.vx, sanft.vy) > 3);
  if (!flug && !laeuft && !griff && !inBewegung()) { sanft.x = ziel.x; sanft.y = ziel.y; sanft.vx = sanft.vy = 0; if (ruht === 'weg' && !istWeg()) verschwunden(); }
  if (!flug && !inBewegung()) leib.flow(sanft.vx, sanft.vy);  // der Tropfen zieht sich im Flug in die Länge und schwappt beim Landen
  const folgt = folge(dt);
  setze(); zeichneSpur(jetzt);
  laeuft = laeuft || folgt;
  if (laeuft) requestAnimationFrame(takt);  // sonst steht alles still und kostet nichts
}
// Lichtspur im schnellen Flug: ein schmaler werdender Schweif aus den letzten 95 ms
const spur = document.createElementNS(NS, 'svg'), schweif = document.createElementNS(NS, 'path'); spur.id = 'spur'; spur.setAttribute('aria-hidden', 'true'); document.body.append(spur);
const verlauf = document.createElementNS(NS, 'linearGradient'); verlauf.id = 'sv'; verlauf.setAttribute('gradientUnits', 'userSpaceOnUse');
for (const [o, d] of [[0, 0], [1, .2]]) { const s = document.createElementNS(NS, 'stop'); s.setAttribute('offset', o); s.setAttribute('stop-color', 'currentColor'); s.setAttribute('stop-opacity', d); verlauf.append(s); }
schweif.setAttribute('fill', 'url(#sv)'); spur.append(verlauf, schweif);
let bahn = [];
function zeichneSpur(jetzt) {
  if (Math.hypot(sanft.vx, sanft.vy) > 700) bahn.push([sanft.x, sanft.y + 6, jetzt]);
  if (!bahn.length) return;
  bahn = laeuft ? bahn.filter(p => jetzt - p[2] < 95) : [];
  if (bahn.length < 3) return schweif.setAttribute('d', '');
  spur.setAttribute('class', zustand === 'confirm' ? 'gelb' : zustand === 'error' ? 'rot' : '');
  const hin = [], her = [], n = bahn.length;
  for (let i = 0; i < n; i++) {
    const a = bahn[Math.max(i - 1, 0)], b = bahn[Math.min(i + 1, n - 1)], w = Math.atan2(b[1] - a[1], b[0] - a[0]) + Math.PI / 2, d = 15 * (i / (n - 1)) ** 1.3;
    hin.push([bahn[i][0] + Math.cos(w) * d, bahn[i][1] + Math.sin(w) * d]); her.unshift([bahn[i][0] - Math.cos(w) * d, bahn[i][1] - Math.sin(w) * d]);
  }
  for (const [k, v] of [['x1', bahn[0][0]], ['y1', bahn[0][1]], ['x2', bahn[n - 1][0]], ['y2', bahn[n - 1][1]]]) verlauf.setAttribute(k, v.toFixed(1));
  schweif.setAttribute('d', glattZu([...hin, ...her]));
}
function setze() {
  const [x, y] = guckt || [sanft.x, sanft.y]; figur.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`; if (woUhr || !laeuft) meldeWo();
}
// Add-ons (dirigent/addons.py) laufen in einem eigenen Fenster und wissen nichts von dieser Seite. Solange eines läuft, sagt sie, wo sein Körper ist, sonst nur, wo er zur Ruhe kam: So weiss Claude, was er verdeckt (schirme.figur_text). abstand: Um ihn herum geschieht gerade etwas, sein Satz rückt weg
// Steckt er in der Kante, kommt ein Moment (abstand) dort hervor, ohne ihn. r ist die halbe Kante seines Kastens (120 Punkte), so steht es im Vertrag. neben: So viel Platz braucht ein Add-on neben ihm, auf der Seite mit mehr Platz; Blase und Karte weichen dorthin aus, wo nichts ist
let woUhr = 0, woNach = 0, woZuletzt = '', woUm = 0, abstand = false, neben = null;
const nebenKasten = () => { if (!neben) return []; const g = figurMass(), [b, h] = neben, l = ziel.x > innerWidth / 2 ? ziel.x - 36 * g - b : ziel.x + 36 * g, o = klemme(ziel.y - h / 2, 0, Math.max(0, innerHeight - h)); return [{ left: l, right: l + b, top: o, bottom: o + h, width: b, height: h }]; };
function meldeWo() {
  const g = figur.classList.contains('klein') ? .62 : mass, [x, y] = abstand && ruht === 'weg' ? [amRand(54), versteck.y] : [sanft.x, sanft.y], n = JSON.stringify({ x: +x.toFixed(1), y: +y.toFixed(1), r: +(60 * g).toFixed(1), dpr: devicePixelRatio }), hier = schirmName() + n, jetzt = performance.now();
  if (hier === woZuletzt) return;  // dieselbe Stelle auf einem anderen Bildschirm ist ein anderer Ort
  if (jetzt - woUm < 30) { if (!woUhr && !woNach) woNach = setTimeout(() => { woNach = 0; if (!laeuft) meldeWo(); }, 40); return; }  // eben erst gemeldet: gleich nochmals, sonst erführe niemand, wo sie zur Ruhe kam
  woZuletzt = hier; woUm = jetzt; console.log('WO:' + n);
}
// Blase und Karte hängen wie an einem Gummiband an der Figur: Der Platz wird für das Ende des Flugs gesucht, dorthin gleiten sie.
// Früher suchte jedes Bild neu, und die Blase sprang mitten im Flug auf die andere Seite.
let unterricht = false, frischesBrett = null;  // die Tafel des laufenden Auftrags: Der Satz dazu steht darunter
function setzeUnterricht(an) { unterricht = !!an; klein(); if (blase.classList.contains('da')) legeDaneben(blase); }
let engDaneben = false;  // neben Tafel oder Lupe ist nirgends sonst Platz, ohne dass sie Text verdeckt: Dort macht sie sich klein
let amSitz = false, schautZu = () => false, weggezogen = () => {};  // sitzt er beim Zuschauen am oberen Rand, wo kaum Platz ist? Schaut er überhaupt zu? Und der Nutzer hat ihn eben von dort weggezogen (schauen.js)
function klein() { if (!inBewegung()) figur.classList.toggle('klein', ruht === 'klein' || ruht !== 'weg' && (unterricht && (!flug || flug.fort) || amSitz || engDaneben || spitze.classList.contains('an') || !!flug && flug.zeichnet)); }  // in der Kante ist er so gross wie sonst; solange er hineingeht oder herauskommt, bleibt er, wie er ist
// -- Klein und unauffällig, oder ganz weg ---------------------------------------------------------------------------------------------
// ruht: '' er steht da wie immer; 'klein' klein, blass und still am Rand; 'weg' in der Kante aufgegangen, nichts ist mehr zu sehen. Weggeschickt (abseits, dirigent/schirme.py) bleibt er es, bis man
// ihn ruft, auch während er arbeitet. Von selbst klein wird er, wenn es so eingestellt ist (immerKlein) oder ein Add-on Ruhe will (leise, etwa Fokus). Hat er etwas zu sagen, kommt er dort hervor, sagt es und
// geht wieder. Steht die Maus genau dort an der Kante, wo er steckt, wölbt er sich ein Stück heraus (die Kuppe). Ein Klick darauf ruft ihn, und mit der Maus lässt er sich herausziehen (bedienung.js). Die
// Bewegung steht in morph.js (Versteck). Der gezeichnete Tropfen, und wer Bewegungen ausgeschaltet hat, bekommt ein schlichtes Aus- und Einblenden
// versteck: die Stelle an der Kante, x und y in Seitenpixeln; links und amRand gelten auch, wenn er oben oder unten steckt
let verliehen = false, davor = null;  // Die Bühne liegt bei einem Reflex auf diesem Bildschirm, er selbst ist woanders (dirigent/schirme.py, zeichen_bei): Er kommt nicht mit, nur die Zeichen. davor: wie er dort stand oder steckte
let istDrueben = false;  // Die Figur steht bei der Übungskarte auf dem anderen Bildschirm (reflexe.js): Was er tut und sagt, zeigt sie dort. Hier kommt sie so lange nicht hervor, sonst gäbe es zwei
let abseits = false, wieWeg = 'klein', kanten = {}, immerKlein = false, leise = false, leiseAb = 0, ruht = '', versteck = { kante: 'rechts', links: false, x: 0, y: 0 }, uebergehe = '', karteEgal = false, ruheUhr = 0, kuppeUhr = 0, kuppeDa = false, blende = null, blendeUhr = 0, blendetAus = false;  // karteEgal: Er ging weg, während sie dastand. Sie bleibt, wo sie ist, und holt ihn nicht wieder hervor
let sitztDort = () => false, haeltIhn = () => false, liestEr = () => false, pilleWeg = () => {}, pilleDa = () => null;  // sitzt er beim Zuschauen auf einem Fenster (schauen.js)? Hält ihn der Nutzer, oder schreibt er neben ihm (bedienung.js)? Ist er mit der Maus auf seinen Satz gefahren (bedienung.js)? pilleDa: das Rechteck der Pille beim Zuschauen, solange sie zu sehen ist
let steckt = null, guckt = null;  // steckt: der flüssige Körper in der Kante (figuren.js setzt ihn ein). guckt: dort ist die Figur gemalt, solange er weg ist; sanft liegt dann draussen
let vorrang = () => false, kanteNeu = () => {}, kanteLos = () => {};  // alle bedienung.js. Liegt unter der Maus etwas, das vorgeht: Karte, Satz, Tafel, Zettel? Er geht hinein oder kommt heraus. Er hat sich gelöst und hängt an der Maus
const inBewegung = () => blendetAus || !!steckt && steckt.fuehrt, schlicht = () => ruhig || !steckt || verliehen;  // schlicht: nur aus- und einblenden. Auch auf einem Bildschirm, in dessen Kante er gar nicht steckt
const kuppe = document.createElement('div'); kuppe.id = 'kuppe'; kuppe.setAttribute('aria-hidden', 'true'); kuppe.dataset.tue = JSON.stringify({ was: 'hervor' }); document.body.append(kuppe);  // unsichtbar: nur die Stelle, die einen Klick nimmt
const NAH_AN_KANTE = 3, FERN = 34, LAENGS = 62, WOELBT_MS = 90;  // Seitenpixel: Erst ganz an der Kante wölbt er sich, denn eine Bildlaufleiste liegt weiter innen; danach bleibt er so lange, wie sie in der Nähe ist. So lange muss sie dort sein: Vorbeigefahren geschieht nichts
const TIEF = 24, HALB_BREIT = 38;  // so gross ist die Kuppe an der Kante bei Grösse 1, mit etwas Luft: Nur hier nimmt sie Klicks (fassbar). Weiter daneben gehört jeder dem Fenster darunter
const fort = () => abseits || verliehen, sollRuhen = () => verliehen ? 'weg' : abseits ? wieWeg : vollbild() ? 'weg' : immerKlein || leise ? 'klein' : '';
const lehrt = () => fort() && unterricht;  // an der Tafel steht sein Satz unter ihr: Dafür muss er nicht jedes Mal hervorkommen
const bleibtWach = () => !istDrueben && (zustand !== uebergehe && ['listening', 'error', ...lehrt() ? [] : ['speaking'], ...karteEgal ? [] : ['confirm']].includes(zustand) || blase.classList.contains('da') && !(lehrt() && blase.classList.contains('unterschrift')) || karte.classList.contains('da') && !karteEgal || umgeben || haeltIhn() || !fort() && (zustand === 'thinking' && !vollbild() || unterricht && !vollbild() || !!griff || sitztDort() || !!flug && (flug.fort || flug.tat.an)));
function regung() {  // nach jeder Änderung: Soll er hervorkommen, oder darf er wieder zurück?
  clearTimeout(ruheUhr); const w = sollRuhen(); if (!w || bleibtWach()) { if (ruht) hervor(); return; }
  if (ruht !== w) ruheUhr = setTimeout(() => zurueck(w), fort() ? 900 : vollbild() ? 350 : Math.max(2600, leise ? leiseAb - performance.now() : 0));
}
function waehleKante(w) {
  if (w === 'weg' && !fort() && vollbild()) { const [x] = stammplatz(); versteck = { kante: 'unten', links: x < innerWidth / 2, x: klemme(x, 60, innerWidth - 60), y: innerHeight }; return stelleKuppe(); }  // ein Film füllt den Bildschirm: Sie geht dort hinunter, wo sie wohnt
  // die nächste, an der die Maus anhält: Zwischen zwei Bildschirmen führe sie nur hindurch, und man fände ihn nie. Nach oben oder unten geht er nur, wenn links und rechts ein Bildschirm anschliesst
  const frei = (kanten[schirmName()] || []).filter(k => w === 'weg' || RAENDER.has(k)), da = frei.length ? frei : [...RAENDER], weit = { links: sanft.x, rechts: innerWidth - sanft.x, oben: sanft.y, unten: innerHeight - sanft.y }, kante = da.reduce((a, b) => weit[b] < weit[a] ? b : a);
  versteck = RAENDER.has(kante) ? { kante, links: kante === 'links', x: kante === 'links' ? 0 : innerWidth, y: klemme(sanft.y, 130, innerHeight - 150) } : { kante, links: sanft.x < innerWidth / 2, x: klemme(sanft.x, 170, innerWidth - 170), y: kante === 'oben' ? 0 : innerHeight };
  stelleKuppe();
}
function stelleKuppe() {
  const quer = RAENDER.has(versteck.kante), t = TIEF * Math.max(1, mass), h = Math.min(HALB_BREIT * Math.max(1, mass), 48), [l, o] = quer ? [versteck.links ? 0 : innerWidth - t, versteck.y - h] : [versteck.x - h, versteck.y ? innerHeight - t : 0]; Object.assign(kuppe.style, { left: l + 'px', top: o + 'px', width: (quer ? t : 2 * h) + 'px', height: (quer ? 2 * h : t) + 'px' });
}
const RAENDER = new Set(['links', 'rechts']), amRand = weit => RAENDER.has(versteck.kante) ? versteck.links ? weit : innerWidth - weit : versteck.x;
const draussen = d => RAENDER.has(versteck.kante) ? [amRand(-d), versteck.y] : [versteck.x, versteck.y ? innerHeight + d : -d];
const ecke = () => ruht === 'weg' ? draussen(90) : fort() ? [amRand(34), innerHeight - 78] : flug ? stammplatz() : leise ? [amRand(60), versteck.y] : heimOrt() || [amRand(34), versteck.y];  // -78: über der Taskleiste
const vorn = () => flug && !fort() ? stammplatz() : [klemme(amRand(112 * Math.max(1, mass)), 112, innerWidth - 112), klemme(versteck.y, 130 * mass, innerHeight - 150 * mass)];  // dort schaut er heraus
function zurueck(w) {
  loslassen(); clearTimeout(heimweg); if (ruht === 'weg' && w === 'weg') { if (istWeg()) { waehleKante(w); verschwunden(); } return; }  // dort ist er schon, oder gleich
  const war = ruht, v = vorn(); waehleKante(w); ruht = w; if (war === 'weg') auftauchen(v); figur.classList.toggle('abseits', w === 'klein' || war === 'klein'); if (w !== 'weg') klein(); else if (!deckt) verschwinde(); else if (flug) verschwunden(); fliege();
}
function hervor() {
  const war = ruht, v = vorn(); ruht = ''; karteEgal = false; figur.classList.remove('abseits'); ziel = { x: v[0], y: v[1] };
  if (war === 'weg') auftauchen(v); klein(); if (flug) { if (inBewegung()) return; if (war === 'weg') flug.da(); return flug.heim(true); } fliege(...v); if (zustand === 'idle' && !fort()) heim();
}
function verschwinde() {  // steht ein Add-on an seiner Stelle (deckt), gleitet er mit ihm hinaus: Die Bewegung sähe niemand
  if (!schlicht()) return steckt.weg(versteck.kante, versteck.x, versteck.y);
  blendetAus = true; blende = figur.animate([{ opacity: figur.classList.contains('abseits') ? .55 : 1 }, { opacity: 0 }], { duration: 250, easing: 'ease-out', fill: 'forwards' }); blendeUhr = setTimeout(verschwunden, 260);
}
const istWeg = () => figur.classList.contains('versteckt');
function haltBlende() { blendetAus = false; clearTimeout(blendeUhr); if (blende) blende.cancel(); blende = null; }
function verschwunden() {  // ab jetzt ist nichts mehr von ihm da. Seine Mitte liegt draussen, wie weit er auch hineinging
  haltBlende(); const [x, y] = ecke(); sanft = { x, y, vx: 0, vy: 0 }; ziel = { x, y }; bahn = []; schweif.setAttribute('d', ''); laesstNach(); figur.classList.add('versteckt'); figur.classList.remove('abseits', 'kuppe');
  if (steckt) steckt.sitz(versteck.kante, versteck.x, versteck.y); else guckt = null; klein(); setze(); kanteNeu();
}
function auftauchen(wohin) {  // wohin: von dort, wo er steckt; ohne: gleich wieder wie sonst
  const war = istWeg(); haltBlende(); laesstNach(); figur.classList.remove('versteckt', 'kuppe'); guckt = null;
  if (wohin && !schlicht() && !deckt) return steckt.her(...wohin); if (steckt) steckt.ab();
  if (war && wohin && !deckt) { sanft = { x: wohin[0], y: wohin[1], vx: 0, vy: 0 }; setze(); if (!ruhig) blende = figur.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: 'ease-out' }); } kanteNeu();
}
function wieDavor(v) {
  versteck = v.versteck; stelleKuppe(); ruht = v.ruht; if (ruht === 'weg') return verschwunden();
  auftauchen(); sanft = { x: v.x, y: v.y, vx: 0, vy: 0 }; ziel = { x: v.x, y: v.y }; figur.classList.toggle('abseits', ruht === 'klein'); klein(); setze(); if (flug) return flug.da(); if (zustand === 'idle') heim();
}
// -- Die Kuppe: nur dort, wo er steckt, und nur, solange die Maus dort ist --
function laesstNach() { clearTimeout(kuppeUhr); kuppeUhr = 0; kuppeDa = false; kuppe.classList.remove('da'); }
function anKante(x, y) { const k = versteck.kante; return RAENDER.has(k) ? [versteck.links ? x : innerWidth - 1 - x, y - versteck.y] : [k === 'oben' ? y : innerHeight - 1 - y, x - versteck.x]; }  // wie weit von seiner Kante, und wie weit an ihr entlang von seiner Stelle
function kantenMaus() {
  const [weit, laengs] = anKante(maus.x, maus.y), nah = ruht === 'weg' && istWeg() && !verliehen && !(vollbild() && !fort()) && !strich && weit > -2 && weit <= (kuppeDa ? FERN : NAH_AN_KANTE) && Math.abs(laengs) < LAENGS && !vorrang();
  if (!nah) { if (kuppeDa || kuppeUhr) { laesstNach(); if (steckt) steckt.maus(); else if (guckt) { guckt = null; figur.classList.remove('kuppe'); setze(); } } return; }
  if (kuppeDa) return steckt ? steckt.maus(maus.x, maus.y) : undefined; if (!kuppeUhr) kuppeUhr = setTimeout(woelbe, WOELBT_MS);
}
function woelbe() {
  kuppeUhr = 0; if (ruht !== 'weg') return; kuppeDa = true; kuppe.classList.add('da'); if (steckt) steckt.maus(maus.x, maus.y);
  else { guckt = draussen(20 * mass); figur.classList.add('kuppe'); setze(); if (!ruhig) figur.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: 'ease-out' }); }  // der gezeichnete Tropfen schaut einfach ein Stück heraus
  kanteNeu();
}
const lage = new Map([blase, karte].map(k => [k, { x: 0, y: 0, vx: 0, vy: 0, zx: 0, zy: 0, b: 0, h: 0, seite: -1 }]));
function folge(dt) {
  let unterwegs = false;
  for (const [k, p] of lage) {
    if (!k.classList.contains('da')) continue;
    for (let i = 0; i < 2; i++) {
      const h = dt / 2;
      p.vx += ((p.zx - p.x) * 170 - p.vx * 24) * h; p.vy += ((p.zy - p.y) * 170 - p.vy * 24) * h;
      p.x += p.vx * h; p.y += p.vy * h;
    }
    if (Math.hypot(p.zx - p.x, p.zy - p.y) > .3 || Math.hypot(p.vx, p.vy) > 3) unterwegs = true;
    else { p.x = p.zx; p.y = p.zy; p.vx = p.vy = 0; }
    if (!k.classList.contains('unterschrift')) stelle(k, p);
  }
  return unterwegs;
}
function stelle(k, p) {
  k.style.left = p.x.toFixed(1) + 'px'; k.style.top = p.y.toFixed(1) + 'px';
  // die Zunge (Blase und Karte) zeigt immer zu Morph: Standard rechts neben der Figur, sonst links, oben oder unten
  const links = p.x + p.b <= sanft.x - 40, oben = !links && p.y + p.h <= sanft.y - 40, unten = !links && !oben && p.y >= sanft.y + 40;
  k.classList.toggle('links', links); k.classList.toggle('oben', oben); k.classList.toggle('unten', unten);
}
function legeDaneben(k, sofort) {
  let brett = k !== blase ? null : bretter().findLast(b => (unterricht && b.k.classList.contains('lektion')) || b.k === frischesBrett);
  k.classList.toggle('unterschrift', !!brett);
  if (brett && !unterricht && brett.u + 24 + k.offsetHeight > innerHeight && brett.o < 24 + k.offsetHeight) { brett = null; k.classList.remove('unterschrift'); }  // weder unten noch oben Platz: neben die Figur
  k.classList.toggle('frage', !!brett && /\?["»”]?\s*$/.test(k.textContent));
  if (brett) {  // unter die Tafel, sonst darüber; stehen zwei übereinander, unter oder über beide: Der Satz verdeckt keine. Sie fliegt nicht mit
    const p = lage.get(k), b = p.b = k.offsetWidth, h = p.h = k.offsetHeight, x = klemme((brett.l + brett.r) / 2 - b / 2, 12, innerWidth - b - 12), alle = bretter(), rand = alle.map(q => ({ left: q.l, right: q.r, top: q.o, bottom: q.u })).concat(nebenan || flug ? [{ left: ziel.x - 40, right: ziel.x + 40, top: ziel.y - 36, bottom: ziel.y + 36 }] : []);
    const orte = [brett.u + 14, brett.o - 14 - h, Math.max(...alle.map(q => q.u)) + 14, Math.min(...alle.map(q => q.o)) - 14 - h].map(y => klemme(y, 10, innerHeight - h - 10)), wert = orte.map(y => ueberdeckt(x, y, b, h, rand));
    p.x = p.zx = x; p.y = p.zy = orte[wert.indexOf(Math.min(...wert))]; p.vx = p.vy = 0; p.seite = -1;
    k.classList.remove('links', 'oben', 'unten'); k.style.left = p.x + 'px'; k.style.top = p.y + 'px'; return;
  }
  // Rechts, links, oben oder unten neben der Figur: die Stelle, die am wenigsten von den Zeichnungen verdeckt
  const p = lage.get(k), b = p.b = k.offsetWidth, h = p.h = k.offsetHeight, hin = [...hindernisse(), ...nebenKasten()], g = figurMass(), ab = umgeben || abstand ? 118 * g + 14 : 68 * g, daheim = figur.classList.contains('daheim'), hoch = Math.max(umgeben || abstand ? (daheim ? 122 : 88) * g + 14 : 76 * g, neben ? neben[1] / 2 + 32 : 0);
  const platz = (m, seite) => {
    const fig = { left: m.x - 62 * g, right: m.x + 62 * g, top: m.y - 62 * g, bottom: m.y + 62 * g };
    const alle = [...hin, fig, fig, fig];  // die Figur zählt dreifach: der Text darf nie unter ihr liegen
    const seiten = [[m.x + ab, m.y - h / 2], [m.x - ab - b, m.y - h / 2], [m.x - b / 2, m.y - hoch - h], [m.x - b / 2, m.y + hoch]]
      .map(([l, o]) => [klemme(l, 16, innerWidth - b - 16), klemme(o, 16, (daheim ? unten() : innerHeight) - h - 16)]);
    const wert = seiten.map(([l, o]) => ueberdeckt(l, o, b, h, alle)), folge = daheim ? [2, 1, 0, 3] : m.x >= innerWidth / 2 ? [1, 0, 2, 3] : [0, 1, 2, 3];  // rechts lieber links
    let i = folge[0]; for (const n of folge) if (wert[n] < wert[i] - 1) i = n;
    if (seite >= 0 && wert[seite] < wert[i] + 1500) i = seite;  // auf der Seite bleiben, solange dort kaum etwas verdeckt wird
    return [i, seiten[i]];
  };
  if (sofort) { const [i, [x, y]] = platz(sanft, -1); p.seite = i; p.x = x; p.y = y; p.vx = p.vy = 0; }  // erscheint dort, wo die Figur gerade ist
  const [i, [zx, zy]] = platz(ziel, p.seite);
  if (!sofort && i + p.seite === 1 && !ruhig) p.vy += 1000;  // wechselt sie die Seite, taucht sie unter der Figur durch, statt den Text zu verdecken
  p.seite = i; p.zx = zx; p.zy = zy;
  if (ruhig) { p.x = zx; p.y = zy; p.vx = p.vy = 0; }
  stelle(k, p); anstossen();
}
function kartenOrt() {  // fragt er etwas, steht er rechts, etwas unter der Mitte. Läge er oder die Karte dort auf dem Merkzettel oder auf den Helfern: links neben dem Zettel, darunter, auf der anderen Seite oder in der Mitte
  const m = Math.max(1, mass), x = innerWidth - 112 * m, y = innerHeight * .6, kasten = q => [...document.querySelectorAll(q)].map(e => e.getBoundingClientRect()), zettel = kasten('#zettel:not(.aus) .zettelkarte:not(.weg)'), alle = [...zettel, ...kasten('#chips.da .chip')], b = karte.offsetWidth, h = karte.offsetHeight;
  const karteAuf = ([x, y], hin) => ueberdeckt(klemme(x > innerWidth / 2 ? x - 68 * m - b : x + 68 * m, 16, innerWidth - b - 16), klemme(y - h / 2, 16, innerHeight - h - 16), b, h, hin);
  const wert = q => { const l = q[0] - 46 * m, o = q[1] - 40 * m, r = l + 92 * m, u = o + 84 * m; return 9 * ueberdeckt(l, o, r - l, u - o, alle) + karteAuf(q, [...alle, ...Array(9).fill({ left: l, top: o, right: r, bottom: u })]); };
  const daneben = klemme(Math.min(...zettel.map(r => r.left)) - 60 * m, 112 * m, x), ort = [[x, y], [daneben, y], [x, innerHeight * .8], [112 * m, y], [innerWidth / 2 + b / 2 + 68 * m, y]].reduce((a, q) => wert(q) < wert(a) - 1 ? q : a);
  zettelbrett.classList.toggle('unter', karteAuf(ort, zettel) >= 1);  // ist sie dafür zu breit, tritt der Zettel zurück, solange sie fragt
  return ort;
}
function legeAlle() { for (const k of lage.keys()) if (k.classList.contains('da') && !(k === karte && karteEgal)) legeDaneben(k); }
function anstossen() { if (!laeuft && !ruhig) { laeuft = true; vorige = performance.now(); requestAnimationFrame(takt); } }
function nebenZeichnung(elemente) {
  // Nach dem Zeichnen: die Figur geht neben die Zeichnung, nicht darauf; steht sie auf einer Tafel, neben die ganze Tafel
  const teile = elemente.map(e => e.getBoundingClientRect()).filter(q => q.width > 0);
  const r = teile.map(q => bretter().map(b => ({ left: b.l, top: b.o, right: b.r, bottom: b.u })).find(b => b.left <= q.left + 8 && b.right >= q.right - 8 && b.top <= q.top + 8 && b.bottom >= q.bottom - 8) || q);
  if (!r.length) return;
  const l = Math.min(...r.map(q => q.left)), rr = Math.max(...r.map(q => q.right)), o = Math.min(...r.map(q => q.top)), u = Math.max(...r.map(q => q.bottom)), mx = (l + rr) / 2, my = (o + u) / 2, g = Math.max(1, figurMass()), a = 86 * g, h = 80 * g, e = 70 * g;
  if (flug && !zeigtAuf && !(unterricht && zustand !== 'idle') && !elemente.nur) return flug.heim();  // fertig gezeichnet: Sie wohnt nicht neben der Tafel
  if (hierSteht()) return nebenOhneText({ left: l, right: rr, top: o, bottom: u });
  fliege(...freierPlatz([[rr + a, my], [l - a, my], [rr + a, u - 40], [l - a, u - 40], [mx, u + h], [mx, o - h], [innerWidth - e, innerHeight - 90 * g], [e, innerHeight - 90 * g], [innerWidth - e, h], [e, h]]));
}
// Was unter der Bühne steht (dirigent/tafelwahl.py, dieselbe Karte, nach der die Tafel ihren Platz bekommt): je Feld 0 bis 9, vom leeren Grund bis zum Text im vorderen Fenster. Neben Tafel, Lupe und
// Pfeil sucht sich die Figur danach die freie Seite. Kommt eine neue Karte, fliegt sie deswegen nicht: Erst wenn sie ohnehin wohin geht, sieht sie nach.
let darunter = null, nebenan = null;  // nebenan: neben welchem Rechteck sie zuletzt wo stand
const hierSteht = () => darunter && darunter.links === schirm.links && darunter.oben === schirm.oben;
function textUnter(l, o, b, h) {  // so viel Text (in Seitenpixeln, gewichtet) läge unter diesem Feld
  if (!hierSteht()) return 0;
  const zb = darunter.feld[0] / devicePixelRatio, zh = darunter.feld[1] / devicePixelRatio, n = darunter.spalten, zeilen = darunter.voll.length / n; let s = 0;
  for (let j = Math.max(Math.floor(o / zh), 0); j < Math.min(Math.ceil((o + h) / zh), zeilen); j++) for (let i = Math.max(Math.floor(l / zb), 0); i < Math.min(Math.ceil((l + b) / zb), n); i++)
    s += +darunter.voll[j * n + i] / 9 * (Math.min(l + b, (i + 1) * zb) - Math.max(l, i * zb)) * (Math.min(o + h, (j + 1) * zh) - Math.max(o, j * zh));
  return s;
}
function nebenOhneText(k) {  // aussen, darüber, darunter: die erste Stelle, an der sie weder eine Zeichnung noch Text verdeckt; gibt es keine, klein, und dort, wo am wenigsten steht
  const hin = hindernisse(); if (blase.classList.contains('da') && blase.classList.contains('unterschrift')) hin.push(blase.getBoundingClientRect());
  const mitte = (von, bis, m) => { const aus = [m]; for (let d = 40; m - d > von || m + d < bis; d += 40) aus.push(...[m + d, m - d].filter(q => q > von && q < bis)); return aus; };
  const orte = (v, weiter) => { const a = 86 * v + weiter, h = 80 * v + weiter, y = mitte(k.top + 30, k.bottom - 30, (k.top + k.bottom) / 2), x = mitte(k.left + 30, k.right - 30, (k.left + k.right) / 2); return [...y.map(q => [k.right + a, q]), ...y.map(q => [k.left - a, q]), ...x.map(q => [q, k.top - h]), ...x.slice().reverse().map(q => [q, k.bottom + h])]; };
  const preis = ([x, y], v) => { const m = [x - 46 * v, y - 40 * v, 92 * v, 84 * v]; return [ueberdeckt(...m, hin), textUnter(...m), m[2] * m[3]]; }, gut = p => p[0] < 1 && p[1] < .04 * p[2];
  const selbe = nebenan && ['left', 'right', 'top', 'bottom'].every(s => Math.abs(nebenan.k[s] - k[s]) < 6);
  if (selbe && preis(nebenan.ort, nebenan.v)[0] < 1) return dorthin(nebenan.ort, nebenan.v, k);  // sie steht schon daneben und verdeckt keine Zeichnung: Sie bleibt, was auch immer sich darunter ändert
  const schon = unterricht || amSitz; let best = null, wenig = Infinity;
  for (const [v, weiter] of [...schon ? [] : [[mass, 0]], [KLEIN, 0], [KLEIN, 40], [KLEIN, 80], [KLEIN, 120], [KLEIN, 160]]) {  // zuletzt ein Stück weiter weg, etwa in die Lücke zwischen zwei Fenstern
    const r = v === KLEIN ? 34 : randMass(), alle = orte(v, weiter).map(([x, y]) => [klemme(x, r, innerWidth - r), klemme(y, r, innerHeight - r)]), frei = alle.find(q => gut(preis(q, v)));
    if (frei) return dorthin(frei, v, k);
    if (v === KLEIN && !weiter) for (const q of alle) { const p = preis(q, v), z = 6 * p[0] + p[1]; if (z < wenig - 1) { wenig = z; best = q; } }
  }
  dorthin(best, KLEIN, k);
}
function dorthin(ort, v, k) { nebenan = { k, ort, v }; if (engDaneben !== (v === KLEIN)) { engDaneben = v === KLEIN; klein(); } fliege(...ort); }
function wiederGross() { nebenan = null; if (engDaneben) { engDaneben = false; klein(); } }
function freierPlatz(plaetze, karte2) {  // karte2: auch nicht auf Text (nur, was eben noch galt). der erste Platz, an dem die Figur nichts verdeckt; sonst der, an dem sie am wenigsten verdeckt
  const hin = hindernisse(), r = randMass(), g = figurMass(); let best = plaetze[0], wenig = Infinity;
  for (const [x, y] of plaetze) {
    const px = klemme(x, r, innerWidth - r), py = klemme(y, r, innerHeight - r), m = [px - 46 * g, py - 40 * g, 92 * g, 84 * g], z = ueberdeckt(...m, hin) * (karte2 ? 6 : 1) + (karte2 ? textUnter(...m) : 0);
    if (z < wenig - 1) { wenig = z; best = [px, py]; }
  }
  return best;
}
let zuletztGelegt = 0, zeigtAuf = '';  // zeigtAuf: Nummer der Marke, auf die die Figur gerade mit ihrer Spitze zeigt (marken.js)
function fliege(x, y, rand) {  // rand: so nah darf er diesmal an den Rand, an der Maus bis ganz an die Kante
  if (ruht === 'weg' && !deckt) { [x, y] = ecke(); ziel = { x, y }; return legeAlle(); }  // wie er dorthin kommt, steht oben
  if (flug && !anDerMaus() && (ruht || fort())) return flug.heim(true);
  if (ruht) [x, y] = ecke(); else if (fort()) [x, y] = vorn();
  const r = rand ?? (ruht === 'weg' ? -90 : ruht ? 30 : amSitz ? 24 : engDaneben ? 34 : randMass()), neu = { x: klemme(x, r, innerWidth - r), y: klemme(y, r, innerHeight - r) };
  const dx = neu.x - sanft.x, dy = neu.y - sanft.y, weit = Math.hypot(dx, dy), sprung = Math.hypot(neu.x - ziel.x, neu.y - ziel.y);
  if (flug) return anDerMaus() ? flug.halte(neu.x, neu.y) : flug.hin(x, y);  // wie nah sie an den Rand darf, weiss sie selbst: Ohne Taskleiste wohnt sie näher als er
  ziel = neu;
  if (ruhig) { sanft = { ...ziel, vx: 0, vy: 0 }; if (ruht === 'weg') verschwunden(); setze(); return legeAlle(); }
  if (weit > 220 && sprung > 220) {  // weite Wege im leichten Bogen, nach oben gewölbt; beim Zeichnen folgt er dem Stift ohne Bogen
    const s = (dx >= 0 ? 1 : -1) * 2.2; sanft.vx += dy * s; sanft.vy -= dx * s;
  }
  // Beim Zeichnen kommt jedes Bild ein neues Ziel: Der Platz der Blase muss dafür nicht jedes Mal neu gesucht werden
  const jetzt = performance.now();
  if (sprung > 40 || jetzt - zuletztGelegt > 120) { zuletztGelegt = jetzt; legeAlle(); }
  anstossen();
}
// Neben das Ziel, nicht darauf: man muss sehen, worum es geht.
const SPITZE = [-50, 44], KLEIN = .62;  // beim Zeichnen: so weit reicht seine Spitze ab der Mitte (Seitenpixel bei voller Grösse), und so klein ist er dabei (figuren.css)
function fuehrt(x, y, nx, ny) {  // die Tinte fliesst bei x, y. Der alte Tropfen schwebt daneben (nx, ny), der flüssige hat die Spitze darauf
  if (leib === blob || ruhig || fort() || inBewegung()) return fliege(nx, ny);
  const zx = x - SPITZE[0] * KLEIN, zy = y - SPITZE[1] * KLEIN; if (flug) { griff = { x: zx, y: zy, dx: 0, dy: 0 }; ziel = { x: zx, y: zy }; return flug.fuehre(zx, zy); } if (!griff) leib.zeige(...SPITZE);
  if (!griff || Math.hypot(zx - griff.x, zy - griff.y) > 28) griff = { dx: sanft.x - zx, dy: sanft.y - zy };
  griff.x = zx; griff.y = zy; ziel = { x: zx, y: zy }; sanft.x = zx + griff.dx; sanft.y = zy + griff.dy; setze(); anstossen();
}
function loslassen() { if (griff) { griff = null; leib.zeige(); if (flug) flug.lass(); } }
function daneben(x, y, sagt) { if (flug && !fort()) return flug.zeig(x, y, sagt); wiederGross(); fliege(x + (x > innerWidth - 170 ? -90 : 90), y + (y > innerHeight - 170 ? -72 : 72)); }
// Ruheplatz: der Rand in der Nähe der letzten Arbeit, weg von der Maus. Hat der Nutzer sie selbst wohin gezogen (bedienung.js), dann dort.
let seinPlatz = null, platzAuf = null, stamm = false;  // setzt bedienung.js. seinPlatz: als Anteil des Bildschirms; platzAuf: der, auf dem er ihn wählte (Ecke), null: jeder. stamm: ein fester Platz unten in der Mitte, über der Taskleiste, bis er ihn wegzieht
const leistenHoehe = () => stamm ? schirm.leiste === undefined ? 48 : schirm.leiste / devicePixelRatio : 0;  // so hoch ist die Taskleiste: Wohnt er gleich darüber, bleiben auch seine Knöpfe über ihr
const heimOrt = () => seinPlatz ? [seinPlatz[0] * innerWidth, seinPlatz[1] * innerHeight] : stamm ? [innerWidth / 2, innerHeight - leistenHoehe() - randMass()] : null;
// Steht er hier, wo der Nutzer ihn haben will? Dann bleibt er, was auch immer unter ihm liegt. Auf einem anderen Bildschirm ist sein Platz nur der erste Versuch
const gewaehlt = () => seinPlatz ? !platzAuf || platzAuf.join() === schirmName() : stamm;
// Mit Stammplatz fliegt er nur los, um etwas zu zeigen, zu klicken oder zu zeichnen, und kehrt gleich danach heim, auch wenn er noch denkt oder spricht. Sonst erst, wenn er fertig ist
const darfHeim = () => zustand === 'idle' || stamm && ['listening', 'thinking', 'speaking'].includes(zustand), zeigtHin = () => !!griff || spitze.classList.contains('an') || marken.size > 0, zeigtNoch = () => unterricht || zeigtHin();
// Hier ruhte er zuletzt, nachdem er sah, wo Text steht (Bildschirm samt Grösse, Ort). Weiss er später nichts Neueres, ist das die beste Stelle: Eine beliebige am Rand läge vielleicht wieder darauf
let ruheOrt = null; const hierSo = () => [schirmName(), innerWidth, innerHeight].join(), merkeRuhe = () => { ruheOrt = { wo: hierSo(), x: ziel.x, y: ziel.y }; };
function heim(sofort) {
  clearTimeout(heimweg); if (flug) return flug.heim(sofort);
  heimweg = setTimeout(() => {
    if (!darfHeim() || zeigtAuf) return;  // im geführten Modus bleibt sie neben ihrer Marke
    if (zustand !== 'idle' && zeigtNoch()) return heim();
    wiederGross(); if (fort() || ruht) return fliege();
    const rand = 112 * Math.max(1, mass), plaetze = [];  // dort haben auch seine Knöpfe rundum Platz
    const text = !gewaehlt() && performance.now() - (darunter ? darunter.seit : 0) < 60000;  // was dort eben noch stand, soll sie nicht verdecken: Dann kommen mehr Stellen am Rand in Frage
    for (const fx of [rand, innerWidth - rand]) for (const fy of text ? [.3, .55, .8, .2, .4, .5, .6, .7, .12, .88] : [.3, .55, .8]) plaetze.push([fx, innerHeight * fy]);
    const wert = ([x, y]) => { const weg = Math.hypot(x - sanft.x, y - sanft.y); return weg + (weg > 8 && Math.hypot(x - maus.x, y - maus.y) < 320 ? 5000 : 0); };  // liegt sie schon dort, bleibt sie auch neben der Maus: Dann will er etwas von ihr
    const weiss = text && hierSteht(), ruhe = !gewaehlt() && ruheOrt && ruheOrt.wo === hierSo() ? [ruheOrt.x, ruheOrt.y] : null; if (ruhe) plaetze.push(ruhe);
    plaetze.sort((a, b) => wert(a) - wert(b)); const daheim = ruhe && !weiss && wert(ruhe) < 5000 ? ruhe : heimOrt(); if (daheim) plaetze.unshift(daheim);
    fliege(...freierPlatz(plaetze, text)); if (weiss) merkeRuhe();
  }, sofort ? 0 : 3500);
}
function macheFrei() {  // Unter der ruhenden Figur liegt jetzt etwas anderes (tafelwahl.py, figur_frei): Verdeckt sie Text, geht sie an die nächste freie Stelle, zuerst am Rand. Wo der Nutzer sie hinstellte, bleibt sie
  if (zustand !== 'idle' || laeuft || zieht || ruht || fort() || zeigtAuf || amSitz || zeigtHin() || haeltIhn() || gewaehlt() || !hierSteht()) return;
  const g = figurMass(), rand = 112 * Math.max(1, mass), hin = hindernisse(), feld = (x, y) => [x - 46 * g, y - 40 * g, 92 * g, 84 * g], preis = (x, y) => (textUnter(...feld(x, y)) + 6 * ueberdeckt(...feld(x, y), hin)) / (92 * g * 84 * g), jetzt = preis(sanft.x, sanft.y); if (jetzt < .06) return merkeRuhe();
  const nah = (a, b) => Math.hypot(a[0] - sanft.x, a[1] - sanft.y) - Math.hypot(b[0] - sanft.x, b[1] - sanft.y), geht = ([x, y]) => Math.hypot(x - maus.x, y - maus.y) > 200, am = [], innen = [];
  for (let y = rand; y <= innerHeight - rand; y += 40) { for (const x of [rand, innerWidth - rand]) am.push([x, y]); for (let x = rand + 80; x < innerWidth - rand; x += 80) innen.push([x, y]); }
  const alle = [...am.filter(geht).sort(nah), ...innen.filter(geht).sort(nah)], frei = alle.find(p => preis(...p) < .04) || am.filter(geht).reduce((a, b) => preis(...b) < preis(...a) - .02 ? b : a, [sanft.x, sanft.y]);
  if (preis(...frei) < .7 * jetzt) fliege(...frei); merkeRuhe();
}
function stuecke(text, hoechstens = 120) {
  // Lange Texte wie Untertitel: Satz für Satz, höchstens etwa 120 Zeichen je Stück (21.12.: eine riesige Blase wirkte schlecht)
  const saetze = String(text).split(/(?<=[.!?]["»”)]*)\s+/), aus = [];  // der Punkt in "2.5 GB" oder "a.txt" beendet keinen Satz
  for (const satz of saetze.map(x => x.trim()).filter(Boolean)) {
    if (aus.length && (aus.at(-1) + ' ' + satz).length <= hoechstens) aus[aus.length - 1] += ' ' + satz; else aus.push(satz);
  }
  return aus;
}
function worte(text) {
  const teile = String(text).match(/\S+\s*/g) || [], takt = Math.min(34, 620 / Math.max(teile.length, 1));
  blase.replaceChildren(...teile.map((w, i) => { const s = document.createElement('span'); s.textContent = w; s.style.animationDelay = Math.round(i * takt) + 'ms'; return s; }));
}
// Was er nicht spricht, sondern nur schreibt, weil gerade ein Video läuft oder er still sein soll (dirigent/mund.py): grösser, und so lange, dass man es auch neben dem Video bemerkt und zu Ende
// liest. Kommt der nächste Satz derselben Antwort dazu, wächst der Text weiter, statt neu zu beginnen. Steht eine Karte da, kommt er danach. Fährt man auf ihn, bleibt er stehen; geht er
// dort auf, wo die Maus schon ist, geht er nach seiner Zeit wieder: Dann arbeitet der Nutzer darunter vielleicht weiter.
let liest = null, wartetNoch = null;  // {teile, i, seit}: welches Stück gerade dasteht und seit wann
const lesezeit = (t, erstes) => (erstes ? 2200 : 700) + Math.max(2300, t.length * 65);  // hinsehen, dann lesen
function lies(text, rot) {
  if (karte.classList.contains('da')) { wartetNoch = { text, rot }; return; }
  clearTimeout(blasenUhr);
  const teile = stuecke(text, 180), i = liest ? liest.i : 0, weiter = !!liest && i < teile.length && teile.slice(0, i).every((t, n) => t === liest.teile[n]) && teile[i].startsWith(liest.teile[i]);
  liest = weiter ? { ...liest, teile } : { teile, i: 0, seit: performance.now() };
  const zeige = () => {
    const t = teile[liest.i], offen = blase.classList.contains('da'), davor = blase.textContent.trim(), schon = offen && davor && t.startsWith(davor) ? davor.split(/\s+/).length : 0;
    if (!schon || t !== davor || !blase.classList.contains('lesen')) {
      blase.classList.add('lesen'); worte(t);
      [...blase.children].forEach((w, n) => { if (n < schon) w.style.animation = 'none'; else w.style.animationDelay = parseFloat(w.style.animationDelay) * (1 - schon / blase.children.length) + 'ms'; });  // was schon dastand, bleibt einfach stehen
    }
    blase.classList.toggle('rot', !!rot); blase.classList.add('da'); legeDaneben(blase, !offen);
    const danach = () => { if (liestEr()) { blasenUhr = setTimeout(danach, 400); return; } if (liest.i + 1 < teile.length) { liest = { teile, i: liest.i + 1, seit: performance.now() }; zeige(); } else { liest = null; blase.classList.remove('da'); } };
    blasenUhr = setTimeout(danach, Math.max(1800, lesezeit(t, !liest.i) - (performance.now() - liest.seit)));
  };
  zeige();
}
function sage(text, rot, haelt) {  // haelt: bleibt stehen, bis etwas Neues kommt (geführter Modus: Der Nutzer liest, während er sucht)
  clearTimeout(blasenUhr); liest = null; if (text) { wartetNoch = null; blase.classList.remove('lesen'); }
  const teile = text && String(text).length > 140 ? stuecke(text) : [text];
  const zeige = i => {
    const t = teile[i];
    const offen = blase.classList.contains('da'), anders = blase.textContent !== (t || '');
    if (anders || !offen) worte(t || ''); blase.classList.toggle('rot', !!rot); blase.classList.toggle('da', !!t && !karte.classList.contains('da'));
    if (blase.classList.contains('da')) legeDaneben(blase, !offen);
    if (!t) return;
    const dauer = haelt && i + 1 === teile.length ? 900000 : unterricht && i + 1 === teile.length ? 60000 : teile.length > 1 ? Math.max(2400, t.length * 60) : Math.max(3500, t.length * 85);
    const danach = () => { if (liestEr()) blasenUhr = setTimeout(danach, 400); else if (i + 1 < teile.length) zeige(i + 1); else blase.classList.remove('da'); };  // liegt die Maus darauf, liest er noch: Weder geht der Satz, noch kommt das nächste Stück
    blasenUhr = setTimeout(danach, dauer);
  };
  zeige(0);
}
function betont(box, text, worte) {
  // Hinweis der Karte: Tastennamen hervorgehoben. Auch hier geht Text nur als Text hinein, nie als HTML
  const w = (Array.isArray(worte) ? worte : []).map(String).filter(Boolean); let rest = String(text || '');
  box.replaceChildren();
  while (rest) {
    const i = Math.min(...w.map(x => rest.indexOf(x)).filter(n => n >= 0));
    if (!Number.isFinite(i)) { box.append(rest); break; }
    const x = w.find(y => rest.startsWith(y, i)), b = document.createElement('b');
    if (i) box.append(rest.slice(0, i));
    b.textContent = x; box.append(b); rest = rest.slice(i + x.length);
  }
}
function setzeZustand(z) {
  zustand = z; uebergehe = ''; blob.state = z; if (z === 'listening') frischesBrett = null;
  if (darfHeim()) heim(); else clearTimeout(heimweg); regung();
}

// -- Zeichnen: Die Figur hält den Stift -------------------------------------------------------------------------------
function huepfer(z) { let s = z; return () => (s = (s * 16807) % 2147483647) / 2147483647 - .5; }
function weg(f, nr) {
  const r = huepfer(nr * 7919 + 11), [x, y] = seite(f.x ?? 0, f.y ?? 0), [x2, y2] = seite(f.x2 ?? 0, f.y2 ?? 0);
  const l = Math.min(x, x2), o = Math.min(y, y2), b = Math.abs(x2 - x), h = Math.abs(y2 - y);
  if (f.form === 'kreis') {                // wie von Hand: gut eine Umdrehung, leicht verzogen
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
// Jede Zeichnung hat eine Nummer (werkzeuge.py): So geht oder ändert sich eine einzelne, und der Rest bleibt stehen, auch was gerade erst entsteht
const gestrichen = new Set(), gezeichnete = () => [...tafel.children, ...document.querySelectorAll('.schild')].filter(e => !e.classList.contains('weg')), vonNr = nrn => gezeichnete().filter(e => nrn.includes(e.dataset.nr));
function raeume(alt) {
  for (const e of alt) { clearTimeout(uhren.get(e)); uhren.delete(e); e.classList.add('weg'); e.classList.remove('da'); }
  setTimeout(() => alt.forEach(e => e.remove()), 300); if (alt.some(e => e.classList.contains('brett'))) schichte();
}
function nimm(nrn) { for (const n of nrn) gestrichen.add(n); const alt = vonNr(nrn); raeume(alt); leereBretter(alt.map(e => e.brett)); }
function leereBretter(liste) { const da = gezeichnete(); raeume([...new Set(liste)].filter(b => b && !b.classList.contains('weg') && !da.some(e => e.brett === b))); }  // ein Brett ohne Tinte darauf geht mit
function halte(e, ms) {  // mindestens noch so lange; nie kürzer, und was gar nicht verblasst, bleibt so
  if (!e || !uhren.has(e)) return; if (e.bis < performance.now() + ms) { clearTimeout(uhren.get(e)); verblassen(e, ms); } if (e.brett) halte(e.brett, ms);
}
function grundVon(f) {  // auf welchem Brett eine Zeichnung steht
  const p = f.punkte && f.form === 'freihand' ? f.punkte : [[f.x, f.y], [f.x2 ?? f.x, f.y2 ?? f.y]], mitte = k => (Math.min(...p.map(q => q[k])) + Math.max(...p.map(q => q[k]))) / 2, [x, y] = seite(mitte(0), mitte(1)), b = bretter().findLast(b => b.l <= x && x <= b.r && b.o <= y && y <= b.u); return b && b.k; }
// eilig: Eine Tafel wird bewegt, was gerade entsteht, steht sofort fertig da. lassLos, tafelBewegt (bedienung.js): Die Maus lässt sie los, und ihre Griffe kommen erst wieder, wenn sie steht
let eilig = 0, lassLos = () => {}, tafelBewegt = () => {}, bewegtTafel = () => {};
async function verlege(d) {  // Die Tafel d.nr kommt ins Feld d.k, jede Zeichnung nach ihrem Weg d.je (brett.py). Alles in echten Pixeln
  const geht = vonNr(d.geht || []); for (const e of geht) e.classList.add('geht'); if (geht.length && !ruhig) await warte(130);  // was gleich ersetzt wird, ist zuerst fort: Sonst glitte das Übrige darüber
  const seitlich = u => [u[0], (u[0] * schirm.links + u[1] - schirm.links) / devicePixelRatio, (u[0] * schirm.oben + u[2] - schirm.oben) / devicePixelRatio], kopf = d.nr ? vonNr([d.nr])[0] : null, da = vonNr(Object.keys({ ...d.je, ...d.neu }));
  const k = kopf ? kopf.brett : da.find(e => e.brett)?.brett; if (!k || k.classList.contains('weg')) return;
  const [l, o] = seite(d.k[0], d.k[1]), [r, u] = seite(d.k[2], d.k[3]), wege = new Map(da.filter(e => (d.je || {})[e.dataset.nr]).map(e => [e, seitlich(d.je[e.dataset.nr])])); if (kopf && d.titel) wege.set(kopf, seitlich(d.titel));
  const frei = [...new Set(da.map(e => e.brett))].filter(b => b && b !== k && !b.classList.contains('weg'));  // einzelne Formen ohne gemeinsame Tafel: Jede hat ihr eigenes Brett
  const teil = b => new Map([...wege].filter(([e]) => e.brett === b)), hat = b => { const w = [...teil(b).values()][0] || LAGE0, q = ['l', 'o', 'r', 'u'].map((n, i) => w[0] * +b.dataset[n] + w[1 + i % 2]); return { l: q[0], o: q[1], r: q[2], u: q[3] }; };
  const neu = new Map(vonNr(Object.keys(d.neu || {})).map(e => [e, d.neu[e.dataset.nr]]));  // was sich dabei anders setzt (brett._neu_geordnet)
  await Promise.all([tafelGleitet(k, frei.length ? hat(k) : { l, o, r, u }, teil(k), neu), ...frei.map(b => tafelGleitet(b, hat(b), teil(b)))]);
}
async function zeichne(formen, halten, bleibt, k, lektion, l0 = geleert, u0 = lektionGeleert, sofort = false) {  // l0, u0: Stand beim Auftrag, nicht erst wenn die Reihe daran ist
  // k: das Kapitel beim Auftrag. Wischt ein neuer Auftrag vorher (kapitel++), bricht eine flüchtige Zeichnung ab; eine, die
  // stehen bleiben soll, wird sofort fertig gezeichnet, ohne Figur.
  // Ein neuer Auftrag macht Stehenbleibendes sofort fertig; "wisch weg" bricht es ab, sonst käme es nach dem Wischen zurück
  const neu = [], wo = schirmName(), vorbei = () => l0 !== geleert || (lektion && u0 !== lektionGeleert), ueberholt = () => k !== kapitel || vorbei(), still = () => sofort || zieht || eilig || ueberholt(), aus = () => vorbei() || (!sofort && ueberholt() && !bleibt); clearTimeout(heimweg);
  const markiere = e => { e.dataset.schirm = wo; e.classList.toggle('fremd', wo !== schirmName()); e.gruppe = neu; if (bleibt) e.classList.add('bleibt'); if (lektion) { e.classList.add('lektion'); if (e.classList.contains('brett')) punkteReihe(e); } };
  if (aus()) return;
  formen = formen.filter(f => !gestrichen.has(f.nr)); const vorgaenger = new Map(formen.filter(f => f.ersetzt).map(f => [f, vonNr([f.ersetzt])]).filter(([, l]) => l.length));
  for (const [f, l] of vorgaenger) { const b = l.find(e => e.brett); if (b && TAFEL[f.form] && f.form !== 'tafel') await waechst(b.brett, feld(f), still); }  // braucht das Geänderte mehr Platz, wächst sein Brett mit, statt dass ein zweites kommt
  for (const r of platten(formen.filter(f => f.form !== 'tafel' || !vorgaenger.has(f)))) {  // Matrizen und Formeln liegen auf einer matten Platte, sonst sind sie über einer Webseite nicht lesbar
    const [k, fertig] = legeBrett(r, still); markiere(k); verblassen(k, halten); neu.push(k); if (!lektion) frischesBrett = k;
    if (!ruhig && !still()) await warte(230); else await fertig;
  }
  for (const [nr, f] of formen.entries()) {
    if (aus()) return;
    if (gestrichen.has(f.nr)) continue;  // inzwischen einzeln weggenommen
    // Geändertes wechselt weich an seiner Stelle, ohne dass alles nochmals geschrieben wird: Was gleich blieb, steht dabei still. Modell und Produkt haben ihren eigenen Aufbau
    const alt = vorgaenger.get(f) || [], tausch = alt.length > 0 && f.form !== 'modell' && f.form !== 'matrixprodukt';
    if (alt.length && !tausch) raeume(alt);
    if (f.form !== 'text') {
      const g = el('g', { class: f.farbe ? 'f-' + f.farbe : '' }), hier = () => tausch || still() || g.classList.contains('weg'), vor = alt.findLast(e => e.parentNode === tafel);
      markiere(g); if (vor) vor.after(g); else tafel.append(g); verblassen(g, halten); neu.push(g); if (f.name) g.dataset.name = f.name; if (f.nr) g.dataset.nr = f.nr; if (f.form === 'tafel') g.classList.add('kopf');
      if ((g.brett = grundVon(f))) { halte(g.brett, halten); if (!unterricht) frischesBrett = g.brett; }  // der Grund bleibt so lange wie das Letzte, was darauf kommt, und der Satz steht unter ihm
      if (tausch) g.classList.add('kommt');
      if (TAFEL[f.form]) await maleForm(g, f, hier);
      else await ziehe(g, weg(f, nr + 1), hier, formen.some(q => TAFEL[q.form]) ? 260 : undefined);  // auf der Tafel zügig von Form zu Form
      if (tausch && alt.some(e => e.form && e.form.form !== f.form && !e.classList.contains('geht')) && !ruhig && !still()) { raeume(alt.splice(0)); await warte(130); }  // etwas ganz anderes: Zuerst geht das Alte, sonst läse man beides übereinander
      if (tausch) { g.getBoundingClientRect(); g.classList.remove('kommt'); }
    }
    if (tausch) { raeume(alt); if (!ruhig && !still()) await warte(260); }
    if (aus()) return;
    if (gestrichen.has(f.nr)) continue;
    if (f.text && !TAFEL[f.form]) {
      const s = document.createElement('div'); s.className = 'schild'; s.textContent = f.text; markiere(s); if (f.nr) s.dataset.nr = f.nr; s.brett = grundVon(f); document.body.append(s);
      const [x, y] = seite(f.x, f.y), [x2, y2] = f.x2 === undefined ? [x, y] : seite(f.x2, f.y2);
      const oben = Math.min(y, y2) - s.offsetHeight - 18, tx = f.form === 'pfeil' ? x : Math.min(x, x2), ty = f.form === 'pfeil' ? y + (y < y2 ? -40 : 12) : f.form === 'text' ? y : oben;
      s.style.left = klemme(tx, 8, innerWidth - s.offsetWidth - 8) + 'px'; s.style.top = klemme(ty < 8 ? Math.max(y, y2) + 18 : ty, 8, innerHeight - s.offsetHeight - 8) + 'px';
      s.classList.add('da'); verblassen(s, halten); neu.push(s);
    }
  }
  stift(); schichte(); if (formen.some(f => gestrichen.has(f.nr))) leereBretter(neu.filter(e => e.classList.contains('brett')));
  if (sofort && blase.classList.contains('da')) legeDaneben(blase, true);
  if (sofort || !still()) nebenZeichnung(neu);
  if (darfHeim()) heim();
}
let geleert = 0, lektionGeleert = 0;
function wische(nur) {
  if (!nur || nur === 'alle') geleert++; else if (nur === 'lektion') lektionGeleert++;
  // nur: "alle" (alles ausser Umkreisungen des Nutzers, etwa wenn die Tafel umzieht), "dirigent" (seine flüchtigen Zeichnungen; was stehen bleiben soll, bleibt), "nutzer" (Umkreisungen des Nutzers) oder leer (alles)
  if (nur !== 'nutzer') { kapitel++; arbeit = Promise.resolve(); stift(); }
  if (!nur) markenWeg();  // Marken gehen sonst nur, wenn haften.py es sagt: Eine soll zur nächsten Stelle gleiten können
  const alt = [...tafel.children, ...document.querySelectorAll('.schild, .brett')].filter(e => !e.classList.contains('zeiger')).filter(e =>
    !nur || (nur === 'alle' && !e.classList.contains('nutzer')) || (nur === 'lektion' && e.classList.contains('lektion')) || (nur !== 'lektion' && nur !== 'alle' && ((nur === 'nutzer') === e.classList.contains('nutzer') && !(nur === 'dirigent' && e.classList.contains('bleibt')))));
  raeume(alt);
}

// -- Umkreisen: Der Nutzer zeichnet mit der Maus, solange die Sprechtaste gehalten ist -------------------------------------
// Die Fläche zeigt nur, dass es gilt. Die Maus liest das Hauptprogramm (windows.Mausweg); die Bühne selbst nimmt nie eine an.
const flaeche = $('flaeche'), NUTZER_HALTEN_MS = 30000;
let strich = null, strichPunkte = [];
function zeichenmodus(an) {
  flaeche.classList.toggle('an', !!an);
  if (!an && strich) strichEnde();
}
function strichPfad(p) { return glatt(p.length > 1 ? p : [p[0], [p[0][0] + 0.5, p[0][1] + 0.5]]); }
function strichMalen() { for (const p of strich.children) p.setAttribute('d', strichPfad(strichPunkte)); }
function strichEnde() {
  const g = strich, punkte = strichPunkte.slice(0, 2000).map(([x, y]) => [Math.round(x), Math.round(y)]);
  strich = null; strichPunkte = [];
  setTimeout(() => { g.classList.add('weg'); setTimeout(() => g.remove(), 300); }, NUTZER_HALTEN_MS);
  console.log('UMKREIS:' + JSON.stringify({ punkte, dpr: devicePixelRatio }));  // buehne.py leitet das ans Hauptprogramm
}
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
  chipsBox.style.setProperty('--spalten', liste.length <= 4 ? liste.length || 1 : Math.ceil(liste.length / 2)); chipsBox.classList.toggle('da', liste.length > 0);
  // Sind alle fertig, angehalten oder gescheitert, verschwinden die Chips von selbst (auch wenn der Dirigent nichts mehr sagt)
  if (liste.length && liste.every(c => ['fertig', 'fehler', 'gestoppt'].includes(c && c.zustand)))
    chipsUhr = setTimeout(() => chipsBox.classList.remove('da'), 12000);
  legeAlle();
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

// -- Ein Foto MIT Bühne (dirigent/videomodus.py mit_buehne, Werkzeug ausschnitt): nur was gezeichnet ist, ohne Figur, Blase und Karte ---------------------
// nrn: genau diese Zeichnungen, auf deckendem Grund: Sonst schimmert der Bildschirm durch die Tafel. An der hellen Linie um den Grund erkennt das
// Hauptprogramm (augen.py), dass er wirklich auf dem Foto ist; sie wird weggeschnitten. kasten: in echten Pixeln ab der Ecke der Bühne.
const melde = d => console.log('ANTWORT:' + JSON.stringify(d)), FOTO_LUFT = 12, FOTO_LINIE = 3;
let fotoGrund = [];  // der Grund ganz unten, die Linie ganz oben
function foto(d) {
  for (const e of fotoGrund) e.remove(); fotoGrund = [];
  const an = !!d.an, nur = an && Array.isArray(d.nrn), aus = { art: 'foto', nr: d.nr, ok: true }, dpr = devicePixelRatio;
  if (nur) {
    const da = schlaeft ? [] : vonNr(d.nrn), alles = b => gezeichnete().every(e => e.brett !== b || d.nrn.includes(e.dataset.nr));  // steht sonst nichts auf dem Brett, kommt es ganz mit
    const r = [...new Set(da.map(e => e.brett && alles(e.brett) ? e.brett : e))].map(e => e.getBoundingClientRect()).filter(q => q.width > 0 && q.height > 0);
    if (!r.length) return melde({ ...aus, ok: false, grund: 'nichts da' });
    const k = [Math.min(...r.map(q => q.left)) - FOTO_LUFT, Math.min(...r.map(q => q.top)) - FOTO_LUFT, Math.max(...r.map(q => q.right)) + FOTO_LUFT, Math.max(...r.map(q => q.bottom)) + FOTO_LUFT]
      .map((v, i) => Math.round(klemme(v, 0, i % 2 ? innerHeight : innerWidth) * dpr));
    if (k[2] - k[0] < 30 || k[3] - k[1] < 30) return melde({ ...aus, ok: false, grund: 'nichts da' });
    fotoGrund = ['fotogrund', 'fotolinie'].map(name => {
      const e = document.createElement('div'); e.className = name;
      Object.assign(e.style, { left: k[0] / dpr + 'px', top: k[1] / dpr + 'px', width: (k[2] - k[0]) / dpr + 'px', height: (k[3] - k[1]) / dpr + 'px', borderWidth: FOTO_LINIE + 'px' }); return e;
    });
    document.body.prepend(fotoGrund[0]); document.body.append(fotoGrund[1]); aus.kasten = k; aus.rand = Math.ceil(FOTO_LINIE * dpr) + 2;
  }
  document.body.classList.toggle('foto', an); document.body.classList.toggle('nur', nur);
  if (an) requestAnimationFrame(() => requestAnimationFrame(() => melde(aus)));  // erst wenn es gemalt ist
}

// Eine kaputte Form hält die nächsten nicht auf. Und wartet danach nichts mehr, ist der Stift weg: Brach das Zeichnen mittendrin ab, hing er sonst mit seiner Spitze dort, bis jemand wischte
const reihe = f => {
  const p = arbeit = arbeit.then(f).catch(e => console.warn('Zeichnung', e)).then(() => { if (arbeit !== p || !(griff || spitze.classList.contains('an'))) return; stift(); if (darfHeim()) heim(); });
};
let lagSo = '';  // Bildschirm und Grösse beim letzten "schirm"
// Hört er frei zu (dirigent/gemeint.py), zeigt ein kleiner Punkt an ihm, dass er sich vielleicht (ring) oder sicher (voll) gemeint fühlt. Ein eigenes Element, unabhängig vom Aussehen der Figur, ohne Bewegung
const merkpunkt = figur.appendChild(document.createElement('i')); merkpunkt.id = 'merkt'; merkpunkt.setAttribute('aria-hidden', 'true'); let merktUhr = 0;
function merkt(d) { clearTimeout(merktUhr); merkpunkt.className = ['ring', 'voll'].includes(d.wie) ? d.wie : ''; if (merkpunkt.className) merktUhr = setTimeout(() => { merkpunkt.className = ''; }, klemme(+d.s || 4, 1, 10) * 1000); }
const tu = {
  umzug: ziehUm, passt: meldePassend, sichtbar: d => { bild2().then(() => melde({ art: 'sichtbar', nr: d.nr, ok: true })); },  // hier gemalt: Jetzt darf man das Fenster sehen (buehne.py verhuelle)
  schirm: d => { const r = randMass(), wo = [d.links, d.oben, innerWidth, innerHeight].join(); if (inBewegung()) { if (!zieht && wo === lagSo) return; if (ruht !== 'weg') steckt.ab(); } lagSo = wo; schirm = d; nurHier(); angekommen(); mausHier(); markenNeu(); zeigeArbeit(); sanft.x = klemme(sanft.x, r, innerWidth - r); sanft.y = klemme(sanft.y, r, innerHeight - r); if (ruht) { waehleKante(ruht); const [x, y] = ecke(); Object.assign(sanft, { x, y, vx: 0, vy: 0 }); if (ruht === 'weg') verschwunden(); } if (flug) { if (ruht !== 'weg' && !anDerMaus()) flug.da(); return regung(); } fliege(sanft.x, sanft.y); if (zustand === 'idle') heim(true); },
  leiste: d => { const war = unten(); leisten.set(`${d.links},${d.oben}`, d); if (!flug) return; if (unten() !== war && ruht !== 'weg') flug.heim(); regung(); },  // wo die Taskleiste beginnt, und ob vorn etwas den ganzen Bildschirm füllt
  // Den Zustand bestimmt das Hauptprogramm (dirigent/figur.py) und schickt jede Änderung; hier wird nichts selbst zurückgesetzt.
  zustand: d => { setzeZustand(d.zustand); if (d.wort !== undefined) sage(d.wort, d.zustand === 'error' || d.zustand === 'stopped'); },
  pegel: d => { leib.level = d.wert; },
  flieg: d => reihe(() => { daneben(...seite(d.x, d.y), !!d.text); if (d.text) sage(d.text); if (darfHeim()) heim(); }),
  sage: d => d.lesen ? lies(String(d.text || ''), d.rot) : sage(d.text, d.rot, d.haelt),
  zeichne: d => { const k = kapitel, l = geleert, u = lektionGeleert; reihe(() => zeichne(d.formen, d.dauer_ms, !!d.bleibt, k, !!d.lektion, l, u, !!d.sofort)); },
  anhalten: () => { kapitel++; stift(); },  // Notstopp: was schon unterwegs ist, steht sofort fertig da
  inhalt: d => { darunter = d.spalten > 0 && typeof d.voll === 'string' ? { ...d, seit: performance.now() } : null; if (d.frei) macheFrei(); },  // was unter der Bühne steht: Bewegt wird deswegen nichts, ausser er sah eigens dafür nach (frei)
  unterricht: d => { schrittNr = { n: 0, von: 0 }; fokus(false); setzeUnterricht(d.an); },
  schritt: d => { schrittNr = { n: +d.n || 0, von: Math.min(+d.von || 0, 12) }; reihe(() => { punkteReihe(); fokus(!!d.fokus); }); },
  hebe: d => { const k = kapitel; reihe(() => hebe(d.ziele, k)); },
  raum: d => reihe(async () => { const da = [...tafel.children].filter(e => e.modell && !e.classList.contains('weg')), g = da.findLast(e => !e.classList.contains('fremd')) || da.at(-1); if (!g) return; if (d.dauer_ms) for (const e of g.classList.contains('lektion') ? document.querySelectorAll('.lektion') : g.gruppe) if (uhren.has(e)) { clearTimeout(uhren.get(e)); verblassen(e, d.dauer_ms); }
    if (d.drehe) await g.modell.drehe(d.tempo); else if (d.zoom) g.modell.zoom(d.zoom); else if (d.aendern) { await g.modell.aendere(d.aendern); if (d.hervor) g.modell.hebe(d.hervor); } }),  // das Modell auf der Tafel drehen, aufschneiden, zerlegen
  wischen: d => d && Array.isArray(d.nrn) ? nimm(d.nrn) : wische(d && d.nur),  // nrn: nur diese, alles andere bleibt und wird fertig
  verlege: d => { lassLos(); if (d.eile) eilig++; reihe(async () => { if (d.eile) eilig--; await verlege(d); }); },  // die stehende Tafel gleitet an einen anderen Ort oder in eine andere Grösse, samt allem darauf
  ziehprobe: d => ziehprobe(d),
  einteilung: d => { setzeTeilung(d); bewegtTafel(); },  // wie sich eine Tafel in jeder Grösse ordnet (einteilung.py): kommt, sobald die Maus auf ihr ist
  halte: d => { for (const e of vonNr(Object.keys(d.zeiten || {}))) halte(e, d.zeiten[e.dataset.nr]); },  // an der Tafel wird weitergearbeitet: Sie verblasst als Ganzes
  zettel: d => zeigeZettel(d),
  persistent: d => { figur.classList.toggle('persistent', !!d.an); const a = $('anlauf'); a.textContent = d.text || ''; a.classList.toggle('da', !!d.an && !!d.text); },  // andere Farbe und kreisende Funken: Hier wird ohne Grenze gearbeitet
  merkt: d => merkt(d),
  chat: d => { const a = $('chatzeichen'); a.classList.toggle('da', !!d.an); if (d.an) a.textContent = d.text || ''; },  // verbunden mit einem Claude-Chat oder einer hört zu
  aufnahme: d => { const a = $('aufnahme'); a.classList.toggle('da', !!d.an); if (d.an) a.textContent = d.text || ''; },  // solange der Nutzer etwas vormacht: gross und nicht zu übersehen
  fertig: d => reihe(async () => { await Promise.all(arbeitet3); melde({ art: 'fertig', nr: d.nr, ok: true }); }),  // was bis hierher zu zeichnen war, steht, auch ein 3D-Modell ohne Grafikkarte in fein (modell.js)
  foto: d => foto(d),
  umkreisen: d => zeichenmodus(d.an),
  nutzer_strich: nutzerStrich,
  karte: d => {
    karteEgal = false; $('ka').textContent = d.aktion; $('kz').textContent = d.ziel; $('ki').textContent = d.inhalt; $('ki').classList.toggle('fest', !!d.fest); betont($('kh'), d.hinweis, d.tasten);
    const b = $('kb'); b.style.transition = 'none'; b.style.transform = 'scaleX(0)';
    if (d.sekunden) { b.style.transform = 'scaleX(1)'; b.offsetWidth; b.style.transition = `transform ${d.sekunden}s linear`; b.style.transform = 'scaleX(0)'; }
    const offen = karte.classList.contains('da'); blase.classList.remove('da'); karte.classList.add('da'); setzeZustand('confirm'); zeichen(d.sekunden ? '' : 'frage');  // beim Countdown braucht es kein Ja
    if (flug) flug.heim(true); legeDaneben(karte, !offen); if (!flug) queueMicrotask(() => { if (karte.classList.contains('da') && !flug) fliege(...kartenOrt()); });  // erst wenn der Text eingepasst ist (figuren.js): Vorher ist sie so breit wie die letzte
  },
  karte_weg: () => { karte.classList.remove('da'); zettelbrett.classList.remove('unter'); zeichen(''); if (flug) flug.heim(); if (wartetNoch) { const w = wartetNoch; wartetNoch = null; lies(w.text, w.rot); } },  // den Zustand danach schickt das Hauptprogramm
  maus: d => { roh = [d.x, d.y]; mausHier(); },  // kommt die Maus zur Figur, bleibt sie: Dann will er etwas von ihr (bedienung.js)
  chips: d => chips(d.chips),
  arbeit: setzeArbeit,
  stoppuhr: stoppuhr,
  prompt: d => {  // Untertitel im Video: was der Nutzer gesagt hat, unten in der Mitte; nur der Schlusspunkt fällt weg, ? und ! bleiben
    clearTimeout(promptUhr); const t = String(d.text || '').trim(), box = $('prompt');
    box.textContent = t ? `“${t.replace(/\.+$/, '')}”` : ''; box.classList.toggle('da', !!t); box.style.width = '';
    if (t) { const r = document.createRange(); r.selectNodeContents(box); const z = [...r.getClientRects()]; if (z.length > 1) box.style.width = Math.ceil(Math.max(...z.map(q => q.right)) - Math.min(...z.map(q => q.left))) + 1 + 'px'; }  // bricht er um, ist der Kasten so breit wie seine längste Zeile
    if (t) promptUhr = setTimeout(() => box.classList.remove('da'), Math.max(5000, t.length * 90));
  },
  // Modus "immer zuhören": schmaler Magenta-Rand, solange er zuhört; leiser, solange er selbst spricht (dann gilt nur "Stopp")
  rand: d => { const r = $('rand'); r.classList.toggle('an', !!d.an); r.classList.toggle('leise', !!d.leise); },
  abseits: d => {  // {an, wie: 'weg' oder 'klein', kanten: je Bildschirm ("links,oben"), wo die Maus anhält (weggehen.aussen)}: sofort, auch wenn er dem Satz dazu eben noch zuhört
    abseits = !!d.an; if (!abseits) { if (ruht && !sollRuhen()) hervor(); regung(); return heim(true); }
    wieWeg = d.wie === 'weg' ? 'weg' : 'klein'; kanten = Array.isArray(d.kanten) ? { [schirmName()]: d.kanten } : d.kanten || {}; uebergehe = zustand; karteEgal = karte.classList.contains('da'); clearTimeout(ruheUhr); blase.classList.remove('da'); zurueck(sollRuhen());
  },
  leihe: d => { leihtAus = !!d.an; stelleLeihe(); },
  schlaf: d => { schlaeft = d.an; document.body.style.visibility = d.an ? 'hidden' : 'visible'; },
};
// Er ist nicht da, aber seine Zeichen kommen: Die Bühne liegt nur geliehen auf diesem Bildschirm, oder ein Reflex braucht ihn ganz (reflexe.js)
let leihtAus = false, reflexVoll = false;
function stelleLeihe() {  // ohne Weg: Die Bühne zieht in diesem Augenblick um. Kommt sie zurück, steht oder steckt er genau dort wie davor
    const an = leihtAus || reflexVoll; if (verliehen === an) return; uebergehe = zustand; clearTimeout(ruheUhr); clearTimeout(heimweg); loslassen(); const hier = () => [schirmName(), innerWidth, innerHeight].join();
    if (an) { davor = { hier: hier(), soll: sollRuhen(), ruht, versteck, x: ziel.x, y: ziel.y }; verliehen = true; ruht = 'weg'; waehleKante('weg'); blase.classList.remove('da'); return verschwunden(); }
    const v = davor; verliehen = false; davor = null; if (v && v.hier === hier() && v.soll === sollRuhen()) { wieDavor(v); return regung(); }
    const w = sollRuhen(); if (!w) { if (ruht) hervor(); return regung(); } blase.classList.remove('da'); zurueck(w);  // er wurde derweil gerufen, oder es ist ein anderer Bildschirm
}
let reflexGriff = () => null, reflexFinger = () => {}, reflexMaus = () => {}, reflexWeicht = () => {};  // Karte und Zeile eines Reflexes an der Maus (reflexe.js): wo man sie packt, was der Finger tut, wo die Maus ist; und sie machen der Karte zur Freigabe Platz
// -- Merkzettel: bleiben stehen, bis der Nutzer sie nicht mehr will. Kommt immer als ganzer Stand; bewegt wird nur, was sich ändert ---
const zettelbrett = document.createElement('div'); zettelbrett.id = 'zettel'; document.body.append(zettelbrett);
function zeigeZettel(d) {
  const alle = Array.isArray(d.zettel) ? d.zettel : [], da = () => [...zettelbrett.children].filter(k => !k.classList.contains('weg'));
  zettelbrett.classList.toggle('aus', !d.an); zettelbrett.classList.toggle('voll', alle.reduce((n, z) => n + z.eintraege.length + 2, 0) > 22);
  for (const k of da()) if (!alle.some(z => z.name === k.dataset.name)) { k.classList.add('weg'); setTimeout(() => k.remove(), 280); }
  for (const z of alle) {
    let k = da().find(e => e.dataset.name === z.name); const neuer = !k;
    if (neuer) {
      k = document.createElement('div'); k.className = 'zettelkarte'; k.dataset.name = z.name;
      const kopf = document.createElement('div'), liste = document.createElement('ol'); kopf.className = 'kopf'; kopf.append(document.createElement('b'), document.createElement('span')); k.append(kopf, liste);
      zettelbrett.append(k);
    }
    const [titel, zahl] = k.firstChild.children, liste = k.lastChild, fertig = z.eintraege.filter(e => e.ok).length, vorrat = new Map([...liste.children].map(e => [e.dataset.schluessel, e])), wieOft = new Map();
    titel.textContent = z.titel; zahl.textContent = z.art === 'haken' && z.eintraege.length ? `${fertig}/${z.eintraege.length}` : ''; liste.className = z.art;
    liste.replaceChildren(...z.eintraege.map((e, i) => {
      const nr = (wieOft.get(e.text) || 0) + 1, schluessel = `${nr}:${e.text}`; wieOft.set(e.text, nr);
      let p = vorrat.get(schluessel);
      if (!p) {
        p = document.createElement('li'); p.dataset.schluessel = schluessel; const punkt = document.createElement('i'), t = document.createElement('span'); t.textContent = e.text; p.append(punkt, t);
        if (!ruhig) t.animate([{ clipPath: 'inset(-20% 100% -20% 0)' }, { clipPath: 'inset(-20% -5% -20% 0)' }], { duration: Math.min(220 + e.text.length * 9, 700), delay: neuer ? 160 + i * 70 : 0, fill: 'backwards', easing: 'cubic-bezier(.4,0,.3,1)' });
      }
      p.classList.toggle('ok', !!e.ok); p.classList.toggle('dran', !!e.dran); p.firstChild.textContent = z.art === 'zahlen' ? String(i + 1) : ''; return p;
    }));
  }
  zettelFrisch = performance.now() + 2500; zettelbrett.classList.remove('durch'); zettelPlatz();
  nichtAufZettel();
}
function nichtAufZettel() {  // sie sitzt nie auf dem Zettel
  const g = figurMass(); if (!zettelbrett.classList.contains('aus') && zustand === 'idle' && ueberdeckt(sanft.x - 46 * g, sanft.y - 40 * g, 92 * g, 84 * g, [...zettelbrett.querySelectorAll('.zettelkarte:not(.weg)')].map(k => k.getBoundingClientRect())) > 0) heim(true);
}
// Passt nicht alles auf den Schirm: erst kleiner, dann Erledigtes einklappen (die Zahl oben zählt es weiter)
function zettelEng() {
  zettelbrett.classList.remove('eng', 'kurz', 'zu');
  for (const stufe of ['eng', 'kurz', 'zu']) if (zettelbrett.scrollHeight > zettelbrett.clientHeight + 2) zettelbrett.classList.add(stufe);
}
// Er steht nie auf der Tafel: Kommt sie auf seine Seite, geht er auf die andere. Ist auch dort eine, endet er über ihr. Von selbst geht er nicht zurück, das wäre nur Unruhe
function zettelPlatz() {
  const leer = zettelbrett.classList.contains('aus') || !zettelbrett.children.length; zettelbrett.style.maxHeight = ''; const unterHelfer = chipsBox.classList.contains('da') && (innerWidth + chipsBox.offsetWidth) / 2 + 12 > innerWidth - 16 - zettelbrett.offsetWidth ? chipsBox.offsetHeight + 12 : 0;  // auf einem schmalen Bildschirm reicht die Karte der Helfer bis zu ihm: Dann hängt er darunter
  zettelbrett.style.top = unterHelfer ? 16 + unterHelfer + 'px' : ''; if (unterHelfer) zettelbrett.style.maxHeight = innerHeight - 16 - unterHelfer - 64 + 'px';
  if (leer) return zettelbrett.classList.remove('links');
  zettelEng();
  const b = zettelbrett.offsetWidth, h = zettelbrett.offsetHeight, tafeln = bretter().map(q => ({ left: q.l - 10, right: q.r + 10, top: q.o - 10, bottom: q.u + 10 }));
  const kante = links => links ? 16 : innerWidth - 16 - b, wert = links => ueberdeckt(kante(links), 16, b, h, tafeln); let links = zettelbrett.classList.contains('links');
  if (wert(!links) < wert(links) * .5) {
    links = !links; zettelbrett.classList.toggle('links', links);
    if (!ruhig) zettelbrett.animate([{ opacity: 0, transform: `translateX(${links ? -20 : 20}px)` }, { opacity: 1, transform: 'none' }], { duration: 260, easing: 'cubic-bezier(.2,.8,.2,1)' });
  }
  const unten = Math.min(...tafeln.filter(q => q.left < kante(links) + b && q.right > kante(links)).map(q => q.top));
  if (unten < 16 + unterHelfer + h && unten - unterHelfer >= 140) { zettelbrett.style.maxHeight = unten - 16 - unterHelfer + 'px'; zettelEng(); }
}
new MutationObserver(l => { if (l.some(m => [...m.addedNodes].some(e => e.className === 'brett'))) zettelPlatz(); }).observe(document.body, { childList: true });
new MutationObserver(zettelPlatz).observe(document.body, { subtree: true, attributes: true, attributeFilter: ['data-u'] });  // eine Tafel wächst
new MutationObserver(() => { zettelPlatz(); setTimeout(nichtAufZettel, 300); }).observe(chipsBox, { childList: true, attributes: true, attributeFilter: ['class'] });
// Geht die Maus unter ihn, seine oder Morphs, tritt er zurück: Was dort liegt, wird gerade gebraucht. Eben Geändertes bleibt kurz ganz zu sehen
let zettelFrisch = 0, zettelUhr = 0, amKreuz = () => false;  // ist die Maus gerade an seinem Kreuz (bedienung.js)? Dann ist er gemeint, nicht was darunter liegt
function zettelMaus() {
  const q = zettelbrett.getBoundingClientRect(), drauf = maus.x > q.left - 8 && maus.x < q.right + 8 && maus.y > q.top - 8 && maus.y < q.bottom + 8;
  clearTimeout(zettelUhr);
  if (drauf && !strich && !amKreuz()) { if (performance.now() > zettelFrisch) zettelbrett.classList.add('durch'); }
  else zettelUhr = setTimeout(() => zettelbrett.classList.remove('durch'), 350);
}
{ const alt = tu.maus; tu.maus = d => { alt(d); zettelMaus(); kantenMaus(); }; }
new MutationObserver(regung).observe(blase, { attributes: true, attributeFilter: ['class'] }); new MutationObserver(regung).observe(karte, { attributes: true, attributeFilter: ['class'] });
tu.wo = d => { clearInterval(woUhr); woUhr = d.an ? setInterval(meldeWo, 200) : 0; woZuletzt = ''; if (d.an) meldeWo(); if (abstand !== !!d.platz || String(neben || '') !== String(d.neben || '')) { abstand = !!d.platz; neben = d.neben || null; legeAlle(); } const war = leise; leise = !!d.an && !!d.klein; if (leise && !war) leiseAb = performance.now() + 7500; if (war !== leise) regung(); };  // klein: Er soll dabei nicht im Blick sein. Zuerst liest man noch, wie lange es geht
tu.zettel_wo = d => { const q = zettelbrett.getBoundingClientRect(); melde({ art: 'zettel_wo', nr: d.nr, ok: true, kasten: [q.left, q.top, q.right, q.bottom].map(v => Math.round(v * devicePixelRatio)) }); };  // dorthin zeichnet er dann nicht
window.befehl = d => { const f = Object.hasOwn(tu, d.art) && tu[d.art]; if (f) f(d); else console.warn('unbekannt', d.art); };
blob.size = 120; setze(); addEventListener('resize', () => { if (!zieht) tu.schirm(schirm); });
// Spur für "Es sieht aus, als frässen dunkle Quadrate das Bild auf": Chromium meldet von selbst, wenn ein Bild zu lange dauerte, und die Grafikkarte, wenn sie eine Fläche verlor. Läuft
// alles, geschieht hier nichts. buehne.py holt es alle drei Sekunden ab (PULS). Eine fehlende Kachel sieht die Seite nicht, nur diese zwei Vorboten
window.ausfall = { bilder: 0, ms: 0, weg: 0 };
// Jede Fläche auf der Grafikkarte (figur, modell, lupe) meldet sich hier an und ab. Nimmt die Karte eine weg, steht im Protokoll welche, wie viele noch leben, und wann sie wieder da ist; dazu einmal der Name der Karte
window.grafik = (() => {
  const lebt = new Set(), fort = new Set(), sag = d => console.log('GRAFIK:' + JSON.stringify({ ...d, lebend: lebt.size })); let karte = '';
  return {
    da(wer, c, gl) {
      lebt.add(c); c.addEventListener('webglcontextlost', () => { if (!lebt.delete(c)) return; ausfall.weg++; fort.add(wer); sag({ was: 'kontext_weg', flaeche: wer }); }); const wieder = fort.delete(wer); if (wieder) sag({ was: 'kontext_da', flaeche: wer }); if (wer !== 'modell') TAFEL.karteDa(); if (karte && !wieder) return;
      const e = gl.getExtension('WEBGL_debug_renderer_info'), k = String(gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || ''); if (k && k !== karte) { karte = k; sag({ was: 'grafikkarte', karte: k }); }  // nach einem Neustart des Treibers kann eine andere zeichnen, zur Not der Prozessor
    },
    frei(c) { lebt.delete(c); },  // gewollt: kein Verlust
  };
})();
try { new PerformanceObserver(l => { if (tafel.childElementCount) for (const e of l.getEntries()) if (e.duration >= 100) { ausfall.bilder++; ausfall.ms = Math.max(ausfall.ms, Math.round(e.duration)); } }).observe({ type: 'long-animation-frame' }); } catch { }
window.bereit = true;
