// Der flüssige Körper (morph.js) auf der Bühne: Zustände und Lichtzeichen wie immer, dazu Farbe und Bewegung, wenn sich etwas ändert.
//   Persistent an   er zieht sich zur Linie, fliegt zweimal eine liegende Acht und sammelt sich wieder; danach zieht langsam Farbe durch ihn. Jede neue Runde: nochmals
//   Ordner-Modus an, Kontingent leer, langer Auftrag geschafft   die Linie zeichnet eine Mappe, einen Mond, einen Haken und fliesst zurück
//   Chat verbunden  er teilt sich, zwei Tropfen umkreisen sich und finden sich wieder      Helfer  so viele kleine Tropfen schnüren sich ab
//   Denkt er gründlicher als sonst (stufe über 0), wird sein Licht dabei tiefblau, mehr nicht
//   Überlegt er länger, schlägt er ab und zu einen Purzelbaum; in Ruhe, beim Klicken, Zeichnen und Erklären nie      Fable  goldenes Licht      Klick  er drückt kurz
// Ohne WebGL bleibt alles beim gezeichneten Tropfen mit seinem Zubehör (dirigent-blob.js, marken.css).
// Welche Figur er ist ([buehne] skin), wechselt tu.skin im laufenden Betrieb: morph ist immer der Körper, der gerade dasteht. Der andere wird erst gebaut, wenn man ihn will
// Nimmt die Grafikkarte ihm seine Fläche weg (Treiber neu gestartet, PC aufgewacht), übernimmt der gezeichnete Tropfen, bis sie wieder eine hergibt: Dann steht er neu da, mit allem, was er gerade zeigt
const KOERPERBAU = { morph: 'dirigent-morph', aurora: 'dirigent-aurora' }, gilt = {};  // gilt: was der Körper gerade zeigt, für den nächsten
let skin = { wer: 'morph', bewegung: 'bogen', look: 'auto' }, morph = baue('morph');
function baue(wer) { const e = document.createElement(KOERPERBAU[wer]); e.ruhig = ruhig; return e; }
const gib = (was, wert) => { gilt[was] = wert; morph[was] = wert; };
let aussehen = {}, vorhin = {}, freut = 0, runde = '';
function faerbe() {
  const stoff = flug ? morph.toene : ''; if (document.documentElement.dataset.stoff !== stoff) document.documentElement.dataset.stoff = stoff;  // aus welchem Stoff seine Knöpfe sind (bedienung.css)
  const hat = k => figur.classList.contains(k);
  morph.farbe = { confirm: 'gelb', error: 'rot', stopped: 'grau' }[zustand] || (hat('ruht') ? 'mond' : hat('persistent') ? 'violett' : aussehen.fable ? 'gold' : zustand === 'thinking' && +aussehen.stufe > 0 ? 'tief' : 'mint'); morph.licht = blob.getAttribute('zeichen') || '';
  morph.fliesst = hat('persistent') && !hat('ruht') && !['confirm', 'error', 'stopped'].includes(zustand); morph.stufe = +aussehen.stufe || 0; morph.wach();
}
function einmal(schluessel, an, geste) { const war = vorhin[schluessel]; vorhin[schluessel] = an; if (an && !war) morph.geste(geste); }  // nur beim Einschalten
{
  const alt = { ...tu }, dann = (name, f) => { tu[name] = d => { alt[name](d); f(d); faerbe(); }; };
  const fluessig = { flow: (vx, vy) => morph.flow(griff ? 0 : vx, griff ? 0 : vy), set level(v) { morph.level = v; }, zeige: (x, y) => { const l = x === undefined ? 0 : Math.hypot(x, y), s = l > 1 ? Math.min(1, 68 / l) : 0; morph.zeige(l ? x * s : 0, l ? y * s : 0); } };
  const buehne = {
    gr: () => 120 * (figur.classList.contains('klein') ? KLEIN : mass), ort: () => [sanft.x, sanft.y], ziel: () => [ziel.x, ziel.y], weg: () => verschwunden(), geloest: () => { kanteLos(); if (flug && !inBewegung()) { if (anDerMaus()) flug.halte(sanft.x, sanft.y); else flug.vonKante(); } },
    setze: (x, y) => { if (ruht === 'weg' && !inBewegung()) guckt = [x, y]; else { guckt = null; sanft.x = x; sanft.y = y; } setze(); }, kuppe: an => { figur.classList.toggle('kuppe', an); },
    fertig: (vx, vy) => { sanft.vx = vx; sanft.vy = vy; klein(); if (flug) flug.vonKante(); anstossen(); }, neu: () => { figur.classList.toggle('inkante', inBewegung()); if (flug) flug.klassen(); kanteNeu(); },
  };
  const stecke = () => {  // jeder Körper geht auf seine eigene Art in die Kante
    if (skin.wer === 'morph') return new morph.constructor.Versteck(morph, buehne);
    const kante = new AuroraKante(morph, buehne); morph.begleiter = { get zustand() { return kante.zustand; }, schritt: dt => kante.zustand !== 'da' ? kante.schritt(dt) : flug ? flug.schritt(dt) : false }; return kante;
  };
  const VERSUCH_MS = 300, HOECHSTENS_MS = 300000, BEWAEHRT_MS = 60000, stelle = document.createComment('Körper'); let wunsch = 'morph', versuch = 0, seit = 0, uhr = 0, verwaist = false;  // seit: Seither steht dieser Körper da. verwaist: Er ging eben verloren, und der Tropfen wartet noch an seiner Stelle
  const trage = neu => {
    morph = neu; neu.size = 120; stelle.before(neu); figur.classList.add('fluessig'); leib = fluessig; steckt = stecke(); clearTimeout(uhr); seit = performance.now();
    neu.addEventListener('weg', () => {
      loslassen(); if (flug) { flug.ab(); flug = null; } neu.remove(); neu.frei(); figur.classList.remove('fluessig', 'inkante'); leib = blob; steckt = null; if (ruht === 'weg') verschwunden(); else ziel = { x: sanft.x, y: sanft.y };
      verwaist = true; if (performance.now() - seit > BEWAEHRT_MS) versuch = 0; wieder();
    });
  };
  const wieder = () => {  // jedes Mal doppelt so spät: Nimmt die Karte sie immer wieder weg, wird es kein Flackern. Gab es hier noch nie eine Fläche, hört es nach zehn Versuchen auf
    if (versuch > 9 && !seit) return; clearTimeout(uhr); uhr = setTimeout(() => { if (zieheAn(wunsch)) return stil(); if (verwaist) { verwaist = false; if (!ruht) heim(true); } wieder(); }, Math.min(VERSUCH_MS * 2 ** versuch++, HOECHSTENS_MS));
  };
  const zieheAn = wer => {  // false: Die Karte gibt gerade keine Fläche her, es bleibt, wie es ist
    const war = morph; if (war.geht && skin.wer === wer) return true; const neu = baue(wer); if (!neu.geht) return false; loslassen();
    if (war.geht) { if (inBewegung()) steckt.ab(); if (flug) { flug.ab(); flug = null; } if (war.gross) war.gross = 1; war.zeige(); war.flow(0, 0); if (steckt.zustand !== 'da') { const g = guckt; steckt.ab(); guckt = g; } war.remove(); war.frei(); }  // seine Fläche geht gleich zurück: Es gibt immer nur eine für die Figur
    skin.wer = wer; trage(neu); Object.assign(neu, gilt); neu.zustand = zustand; faerbe(); if (!ruhig) neu.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260, easing: 'ease-out' });
    clearTimeout(heimweg); if (wer === 'aurora') flug = new AuroraFlug(neu); passeGroesse(); if (ruht === 'weg') { waehleKante('weg'); verschwunden(); } else if (flug) flug.da(); else { ziel = { x: sanft.x, y: sanft.y }; heim(true); } neu.vorbereiten(); regung(); decke(); return true;
  };
  const stil = () => { if (skin.wer === 'aurora') { morph.look = skin.look; if (flug && Object.hasOwn(BEWEGUNG_AURORA, skin.bewegung)) flug.h.art = skin.bewegung; } faerbe(); };
  // {wer: 'morph' oder 'aurora', bewegung: bogen, tropfen oder strom, look: auto, perle oder aurora}: gilt sofort, eine neue Bewegung ab dem nächsten Flug
  tu.skin = d => { skin = { wer: skin.wer, bewegung: d.bewegung || skin.bewegung, look: d.look || skin.look }; wunsch = Object.hasOwn(KOERPERBAU, d.wer) ? d.wer : 'morph'; if (!zieheAn(wunsch)) wieder(); stil(); };
  dann('zustand', () => {
    if (flug) flug.leib(); else if (morph.geht) morph.zustand = zustand; if (['listening', 'confirm', 'error', 'stopped'].includes(zustand)) freut = 0;  // es geht schon weiter
    if (freut && zustand === 'idle') { const frisch = performance.now() - freut < 60000; freut = 0; if (frisch) morph.geste('haken'); }
  });
  dann('karte', () => { if (flug) flug.leib(); else if (morph.geht) morph.zustand = zustand; }); dann('karte_weg', () => {}); dann('schirm', () => { if (morph.geht) morph.masse(); }); dann('tippe', () => flug ? flug.druck() : morph.druck()); dann('zug', () => { if (flug) flug.druck(); });
  dann('persistent', d => { const r = (String(d.text || '').match(/\d+/) || [''])[0]; if (d.an && vorhin.persistent && r && r !== runde && runde) morph.geste('unendlich'); runde = r; einmal('persistent', !!d.an, 'unendlich'); });
  dann('chat', d => einmal('chat', !!d.an, 'zwei')); dann('modus', d => { gib('helfer', klemme(+d.schwarm || 0, 0, 4)); einmal('ruht', !!d.ruht, 'mond'); einmal('ordner', !!d.ordner, 'mappe'); });
  tu.denkt = d => gib('ueberlegend', !!d.an);
  tu.aussehen = d => { aussehen = d; gib('schlaeft', !!d.schlaeft); faerbe(); };
  tu.geschafft = () => { if (zustand === 'idle') morph.geste('haken'); else freut = performance.now() || 1; };  // meist sagt er erst noch das Ergebnis: dann danach
  figur.append(stelle); if (morph.geht) { trage(morph); faerbe(); morph.vorbereiten(); } else wieder();
}

// == Aussehen (0.9.0) ========================================================================================================
// Alles, was nur mit dem Aussehen zu tun hat, steht hier und legt sich um die Funktionen der Bühne, statt sie zu ändern: buehne.js bleibt, wie es ist.

// -- Dunkel, hell oder klassisch (die Tafel wie bis v8, alles andere wie in Dunkel) ---------------------------------------------
// Die Farben der 3D-Modelle: Auf hellem Grund braucht es sattere, sonst wirkt es wie ein Negativ. Die Modelle halten diese Listen fest, darum werden sie an Ort geändert
const TOENE3 = {
  dunkel: { mint: [.373, .851, .776], gelb: [.961, .722, .239], rot: [1, .45, .44], blau: [.45, .66, 1], weiss: [.8, .8, .8] },
  hell: { mint: [.1, .62, .54], gelb: [.95, .62, .1], rot: [.86, .27, .27], blau: [.18, .45, .88], weiss: [.83, .83, .83] },
  klassisch: { mint: [.247, .89, .8], gelb: [1, .7, .23], rot: [1, .36, .42], blau: [.49, .74, 1], weiss: [.87, .9, .93] },
};
function setzeTon(ton) {
  const t = Object.hasOwn(TOENE3, ton) ? ton : 'dunkel'; document.documentElement.dataset.tafel = t; for (const [name, w] of Object.entries(TOENE3[t])) FARBE3[name].splice(0, 3, ...w);
  gib('dunkel', t !== 'hell'); faerbe();  // Aurora ist im Dunkeln kräftiger, auch ihre Knöpfe. Morph bleibt sich gleich
  if (t === 'klassisch') document.fonts?.load('30px "Morph Hand"');
  unterlage(); for (const e of tafel.children) if (e.modell) e.modell.neu();
}

// -- Schrift an der Figur: was er gerade macht (stand), der Anlauf, der verbundene Chat ---------------------------------------
const schriften = [$('stand'), $('anlauf'), $('chatzeichen')]; let standVorn = 0, raster = null;
function ruecke() {  // sie bleibt auf dem Bildschirm, auch wenn die Figur am Rand sitzt
  for (const e of schriften) if (e.halb) { const r = Math.round(klemme(sanft.x, e.halb + 8, innerWidth - e.halb - 8) - sanft.x); if (r !== e.ruck) { e.ruck = r; e.style.setProperty('--ruck', r + 'px'); } }
}
function beschriftung(e, breite) { e.halb = breite / 2; ruecke(); unterlage(); }
function zeigeStand(text) {  // höchstens 40 Zeichen, zwei Zeilen übereinander blenden sanft ineinander; leer heisst: weg
  const box = $('stand'), ganz = String(text || '').trim(), t = ganz.length > 40 ? ganz.slice(0, 39).trimEnd() + '…' : ganz, alt = box.children[standVorn], neu = box.children[1 - standVorn];
  if (alt.classList.contains('da') ? alt.textContent === t : !t) return;
  alt.classList.remove('da'); figur.classList.toggle('steht', !!t); if (!t) return;
  neu.textContent = t; neu.classList.add('da'); standVorn = 1 - standVorn; beschriftung(box, neu.offsetWidth);
}
// Wie hell ist es unter dieser Schrift? Das Hauptprogramm kann ein grobes Raster schicken (nur Zahlen von 0 bis 255, kein Bild). Ist es überall hell genug
// oder überall dunkel genug, bleibt die Schrift blass, sonst wird sie kräftig. Einen Rand hat sie nie (Farben in buehne.css)
function unterlage() {
  const w = [];
  if (raster) for (const e of schriften) {
    if (!e.halb || !(e.classList.contains('da') || e.querySelector('.da'))) continue;
    const r = e.getBoundingClientRect(), x = sanft.x + (e.ruck || 0), { b, h, werte } = raster, i = v => klemme(Math.floor(v / innerWidth * b), 0, b - 1), j = v => klemme(Math.floor(v / innerHeight * h), 0, h - 1);
    for (let m = j(r.top); m <= j(r.bottom); m++) for (let n = i(x - e.halb); n <= i(x + e.halb); n++) w.push(werte[m * b + n]);
  }
  if (!w.length) { figur.classList.remove('ruhiger-grund'); delete figur.dataset.grund; return; }
  figur.dataset.grund = w.reduce((s, v) => s + v, 0) / w.length > 127 ? 'hell' : 'dunkel'; figur.classList.toggle('ruhiger-grund', Math.min(...w) >= 238 || Math.max(...w) <= 57);  // ab da hat die blasse Schrift mindestens 4,5 zu 1
}
function setzeRaster(d) {
  const b = d.breite | 0, h = d.hoehe | 0, ok = b > 0 && h > 0 && b * h <= 4096 && Array.isArray(d.werte) && d.werte.length === b * h && d.werte.every(v => Number.isFinite(v));
  raster = ok ? { b, h, werte: d.werte } : null; unterlage();
}
const setzeAlt = setze; setze = () => { setzeAlt(); ruecke(); if (!laeuft) unterlage(); };

// -- Kurze Antwort: Das Fenster wächst mit den Wörtern ------------------------------------------------------------------------
let blaseNeu = false, blaseVorher = null;  // steht ein neuer Text da? Und wie gross war das Fenster davor?
const worteAlt = worte; worte = text => {
  blaseVorher = blase.classList.contains('da') && !blase.classList.contains('unterschrift') ? { b: blase.offsetWidth, h: blase.offsetHeight } : null; blaseNeu = true; lesenAus(); worteAlt(text);
  const w = [...blase.children], takt = Math.min(48, 950 / Math.max(w.length, 1)); w.forEach((e, i) => { e.style.animationDelay = Math.round(80 + i * takt) + 'ms'; });
};
function passe() {  // so breit wie die längste Zeile: Sonst bliebe neben ausgeglichenen Zeilen viel leere Fläche
  blase.querySelector('.grund')?.remove(); blase.classList.remove('waechst', 'spricht'); blase.style.width = ''; const w = [...blase.children]; if (!w.length) return;
  const st = getComputedStyle(blase), l = Math.min(...w.map(e => e.offsetLeft)), r = Math.max(...w.map(e => e.offsetLeft + e.offsetWidth)); blase.style.width = Math.ceil(r - l + parseFloat(st.paddingLeft) + parseFloat(st.paddingRight) + 1) + 'px';
}
const legeAlt = legeDaneben; legeDaneben = (k, sofort) => {
  if (k !== blase) return legeAlt(k, sofort); const war = k.classList.contains('unterschrift'); if (blaseNeu) passe(); legeAlt(k, sofort);
  const ist = k.classList.contains('unterschrift'); if (war !== ist) { passe(); legeAlt(k, sofort); }  // als Bildunterschrift bricht der Satz anders um
  if (blaseNeu) { blaseNeu = false; if (ist) mitlesen(); else wachse(); }
};
// Der Weg wird einmal gerechnet (eine gedämpfte Feder), danach läuft er ohne Skript. Der Text selbst steht von Anfang an an seinem Platz. Sitzt die Figur rechts
// davon, wächst nur die Höhe: Sonst rutschten die Wörter beim Lesen weg
function wachse() {
  const w = [...blase.children], g = document.createElement('div'), links = blase.classList.contains('links'), vorher = blaseVorher; g.className = 'grund'; blase.append(g); blase.classList.add('waechst'); if (ruhig || !w.length) return;
  const st = getComputedStyle(blase), rechts = parseFloat(st.paddingRight), unten = parseFloat(st.paddingBottom), B = blase.offsetWidth, H = blase.offsetHeight, wo = w.map(e => ({ t: parseFloat(e.style.animationDelay) || 0, r: e.offsetLeft + e.offsetWidth, o: e.offsetTop, u: e.offsetTop + e.offsetHeight }));
  const ende = wo.at(-1).t + 420, bilder = []; let b = 0, h = 0, vb = 0, vh = 0, k = 0, weit = 0;
  for (let t = 0; t <= ende; t += 16) {  // das Fenster ist dem Wort immer ein Stück voraus
    while (k + 1 < wo.length && wo[k + 1].t <= t + 150) k++; if (wo[k].o > wo[0].o) weit = B; else weit = Math.max(weit, wo[k].r + rechts);
    const zb = links || vorher ? B : Math.min(B, weit), zh = Math.min(H, wo[k].u + unten); if (!t) { b = vorher ? vorher.b : zb; h = vorher ? vorher.h : zh; }
    for (let q = 0; q < 4; q++) { vb += ((zb - b) * 260 - vb * 32) * .004; b += vb * .004; vh += ((zh - h) * 260 - vh * 32) * .004; h += vh * .004; }
    bilder.push({ width: b.toFixed(1) + 'px', height: h.toFixed(1) + 'px' });
  }
  bilder.push({ width: B + 'px', height: H + 'px' }); Object.assign(g.style, { [links ? 'left' : 'right']: 'auto', bottom: 'auto', width: B + 'px', height: H + 'px' }); g.animate(bilder, { duration: ende, easing: 'linear' });
}

// -- Satz unter der Tafel zum Mitlesen ----------------------------------------------------------------------------------------
// Das Hauptprogramm meldet nur, wann ein Satz zu hören ist. Wann welches Wort dran ist, kommt aus seiner Länge. Wie lange der letzte Satz wirklich dauerte,
// verrät das nächste Zeichen (ein neuer Satz oder das Ende des Sprechens): Danach richtet sich das Tempo
let jeZeichen = 62, lesen = { ab: 0, lang: 0 }, leseUhren = [];
function lesenAus() {
  leseUhren.forEach(clearTimeout); leseUhren = []; if (lesen.ab && lesen.lang > 15) jeZeichen = klemme(.5 * jeZeichen + .5 * (performance.now() - lesen.ab) / lesen.lang, 40, 100); lesen = { ab: 0, lang: 0 };
}
const allesHell = () => { for (const e of blase.querySelectorAll('span')) e.classList.add('gesagt'); };
function mitlesen() {
  if (ruhig) return; blase.classList.add('spricht');
  if (zustand === 'speaking') leseLos(); else leseUhren.push(setTimeout(allesHell, 500));  // stumm, oder die Stimme ist aus: gleich ganz lesbar
}
function leseLos() {
  leseUhren.forEach(clearTimeout); lesen = { ab: performance.now(), lang: blase.textContent.length }; let t = 0;
  leseUhren = [...blase.querySelectorAll('span')].map(e => { const an = t; t += e.textContent.length * jeZeichen; return setTimeout(() => e.classList.add('gesagt'), an); });
}
const zustandAlt = setzeZustand; setzeZustand = z => {
  const sprach = zustand === 'speaking'; zustandAlt(z);
  if (sprach && z !== 'speaking') { lesenAus(); allesHell(); } else if (z === 'speaking' && !lesen.ab && blase.classList.contains('spricht')) leseLos();
};

// -- Karte zur Freigabe -------------------------------------------------------------------------------------------------------
// Der Hinweis als kleine Tabelle: Aus «Escape: verwerfen.» wird links «Verwerfen», rechts «Escape». Was anders gebaut ist, bleibt ein ganzer Satz
function alsTabelle(box) {
  const saetze = [[]], spalte = (klasse, ...teile) => { const s = document.createElement('span'); s.className = klasse; s.append(...teile); return s; }; let erst = ' erst';
  for (const n of [...box.childNodes]) if (n.nodeType === 3) n.data.split(/(?<=\.)\s+/).forEach((t, i) => { if (i) saetze.push([]); if (t) saetze.at(-1).push(document.createTextNode(t)); }); else saetze.at(-1).push(n);
  box.replaceChildren(...saetze.filter(s => s.length).map(s => {
    const ende = s.at(-1), m = ende.nodeType === 3 && /^(.*): ([^:]+?)\.$/s.exec(ende.data); if (!m) return spalte('', spalte('ganz', ...s));
    ende.data = m[1]; const z = spalte('', spalte('was', m[2]), spalte('wie' + erst, ...s)); erst = ''; return z;
  }));
}
// Ein langer Entwurf macht die Karte breiter und bekommt Spalten: Die Tasten unten müssen immer zu sehen sein. Reicht auch das nicht, steht da, wie viele Zeichen fehlen
const KARTE_HOECHSTENS = 20000;  // mehr Zeichen passen auch in drei Spalten nicht, und noch längere auszumessen hielte die Bühne an
function passeKarte(inhalt, wort) {
  const text = String(inhalt), viel = text.length > KARTE_HOECHSTENS, stufen = ['breit', 'zwei', 'drei'], passt = () => karte.offsetHeight <= innerHeight - 32;
  karte.classList.remove(...stufen, 'gekappt'); $('ki').textContent = text.slice(0, KARTE_HOECHSTENS);
  if (viel) karte.classList.add('drei'); else for (const s of stufen) { if (passt()) return; karte.classList.remove(...stufen); karte.classList.add(s); }
  if (!viel && passt()) return; let a = 0, z = Math.min(text.length, KARTE_HOECHSTENS); karte.classList.add('gekappt'); $('kr').textContent = '…';
  while (a < z) { const m = Math.ceil((a + z) / 2); $('ki').textContent = text.slice(0, m) + '…'; if (passt()) a = m; else z = m - 1; }
  $('ki').textContent = text.slice(0, a) + '…'; const n = String(text.length - a).replace(/\B(?=(\d{3})+$)/g, '’'); $('kr').textContent = wort ? String(wort).replace('{n}', n) : `… +${n}`;
}

// -- Helfer: ein Rahmen um das Fenster, in dem jeder arbeitet, wie bei Morph selbst ------------------------------------------------
// fenster: links, oben, rechts, unten in echten Pixeln, freiwillig. Ohne bleibt es bei der Karte oben
let helferListe = [], helferUhr = 0; const helferRahmen = new Map();
function zeigeHelfer() {
  const da = new Set();
  for (const c of helferListe) {
    const [l, o] = seite(c.fenster[0], c.fenster[1]), [r, u] = seite(c.fenster[2], c.fenster[3]), L = Math.max(l, 0), O = Math.max(o, 0), R = Math.min(r, innerWidth), U = Math.min(u, innerHeight), name = String(c.name || ''); let wer = name; while (da.has(wer)) wer += ' ';  // zwei gleiche Namen: trotzdem zwei Rahmen
    if (R - L < 80 || U - O < 48) continue;  // auf dem anderen Bildschirm
    let e = helferRahmen.get(wer); da.add(wer);
    if (!e) { e = document.createElement('div'); const s = document.createElement('span'); s.append(document.createElement('b'), ''); e.append(s); helferRahmen.set(wer, e); document.body.append(e); }
    e.className = 'helferrahmen ' + (CHIP_ZUSTAENDE.includes(c.zustand) ? c.zustand : 'arbeitet'); Object.assign(e.style, { left: L + 'px', top: O + 'px', width: R - L + 'px', height: U - O + 'px' });
    e.firstChild.firstChild.textContent = name; e.firstChild.lastChild.data = String(c.text || '');
  }
  for (const [name, e] of helferRahmen) if (!da.has(name)) { e.remove(); helferRahmen.delete(name); }
}
const hinderAlt = hindernisse; hindernisse = () => hinderAlt().concat([...helferRahmen.values()].map(e => e.firstChild.getBoundingClientRect()));

// -- Nachrichten: die bekannten mit dem neuen Aussehen, dazu drei neue ---------------------------------------------------------
{
  const alt = { ...tu }; let letzte = null;
  tu.karte = d => {
    const offen = karte.classList.contains('da'), rand = $('kl'), kurz = typeof d.inhalt === 'string' ? d.inhalt.slice(0, KARTE_HOECHSTENS) : d.inhalt; letzte = d; alt.karte({ ...d, inhalt: kurz }); alsTabelle($('kh')); passeKarte(d.inhalt ?? '', d.rest); legeDaneben(karte, !offen); if (flug) flug.heim(true);  // Aurora bleibt daheim. Hat die Karte weder über noch neben ihr Platz, rückt sie zur Seite
    rand.getAnimations().forEach(a => a.cancel()); karte.classList.toggle('zaehlt', !!d.sekunden);
    if (d.sekunden && !ruhig) rand.animate([{ strokeDashoffset: 0 }, { strokeDashoffset: 100 }], { duration: d.sekunden * 1000, fill: 'forwards' });  // der gelbe Rand läuft ab wie eine Uhr
  };
  tu.chips = d => {
    alt.chips(d); clearTimeout(helferUhr); const l = Array.isArray(d.chips) ? d.chips.slice(0, 8).filter(Boolean) : [];
    helferListe = l.filter(c => Array.isArray(c.fenster) && c.fenster.length === 4 && c.fenster.every(Number.isFinite)); zeigeHelfer();
    if (l.length && l.every(c => ['fertig', 'fehler', 'gestoppt'].includes(c.zustand))) helferUhr = setTimeout(() => { helferListe = []; zeigeHelfer(); }, 12000);  // so lange steht auch die Karte oben noch
  };
  tu.schirm = d => { if (d.links !== schirm.links || d.oben !== schirm.oben) raster = null; alt.schirm(d); zeigeHelfer();
    if (letzte && karte.classList.contains('da')) { passeKarte(letzte.inhalt ?? '', letzte.rest); legeDaneben(karte, true); if (flug) flug.heim(true); }  // der neue Bildschirm kann kleiner sein: Die Tasten müssen zu sehen bleiben
  };
  for (const [n, e] of [['persistent', $('anlauf')], ['chat', $('chatzeichen')]]) tu[n] = d => { alt[n](d); beschriftung(e, e.offsetWidth); };
  Object.assign(tu, { stand: d => zeigeStand(d.text), helligkeit: setzeRaster, tafel: d => setzeTon(d.ton) });
}
for (const w of [400, 500, 600]) document.fonts?.load(`${w} 16px "Morph Sans"`);  // gleich zu Beginn: Der erste Text wird sonst noch mit der Ersatzschrift ausgemessen
setzeTon(document.documentElement.dataset.tafel);

// == Ein Add-on wird für eine Weile zu ihm (dirigent/addons.py, DECKT) ==========================================================
// "unten" (Fokus): Dort, wo er steht, liegt unter der Bühne eine Finsternis, und ihr Lichtring ist die Uhr. Solange er ruht, tritt er dahinter zurück; ruft man ihn, redet er oder fragt er etwas, kommt er
// davor. "oben" (schwarzes Loch): Es liegt über ihm und deckt genau die ruhende Figur, also ruht er darunter. s: so lange dauert der Übergang, ab: so viel später beginnt er
let deckt = '';
function decke() {
  figur.classList.toggle('finster', deckt === 'unten' && ['idle', 'stopped'].includes(zustand));
  const soll = deckt === 'oben' && ['listening', 'thinking', 'speaking'].includes(zustand) ? 'idle' : zustand; if (blob.state !== soll) blob.state = soll; if (flug) flug.leib(); else if (morph.isConnected && morph.zustand !== soll) morph.zustand = soll;
}
for (const n of ['zustand', 'karte']) { const vor = tu[n]; tu[n] = d => { vor(d); decke(); }; }
tu.deckt = d => { deckt = d.wie || ''; figur.style.setProperty('--deckt', `${d.s ?? .3}s linear ${d.ab ?? 0}s`); decke(); };
