// Aurora auf der Bühne (aurora.js): Sie wohnt über der Taskleiste, unten in der Mitte, und kehrt immer dorthin zurück, auch wenn man sie wegzieht. Dort ruht sie, hört zu, denkt und spricht. Nur zum Zeigen, Klicken und Erklären
// fliegt sie los, und danach heim. Diese Datei steht vor figuren.js im selben Modul und benutzt, was in buehne.js steht. Solange Morph an ist, ist flug leer und nichts davon läuft.
//   flug.hin(x, y)  hierhin (Mitte der Figur)      flug.zeig(x, y)  mit der Spitze genau auf diese Stelle, wie ein Mauszeiger      flug.auf([x, y])  sie steht schon dort und zeigt nur
//   flug.fuehre(x, y)  sie zeichnet, ihre Mitte gehört hierhin      flug.halte(x, y)  sie hängt an der Maus      flug.druck()  sie klickt
//   flug.heim(sofort)  nach Hause, sobald sie nichts mehr zu zeigen hat      flug.da()  ohne Flug      flug.fort  ist sie unterwegs?      flug.fliegt  bewegt sie sich gerade?
const AM_ZIEL_MS = { klick: 550, zeig: 4000, marke: 2600, neben: 1200, tinte: 320 };  // so lange bleibt sie danach noch: nach dem Klick; bis zum Klick, wenn er noch aussteht; neben einer Marke; sonst
const SCHRAEG = [26, 30], KUPPEL = 30.5, SOCKEL = 41.5;  // beim Klicken steht ihre Mitte so weit rechts unter der Stelle, bei Grösse 1; ihr Halbmesser und wie hoch sie über der Taskleiste schwebt, in Einheiten (128 sind einmal ihre Grösse)
const amBoden = y => unten() - SOCKEL * 120 * mass / 128 - y < 46;

// Der Plopp, wenn sie von einem Flug heimkommt: ein Tropfen, der in Wasser fällt, ganz leise und gut eine Zehntelsekunde. Ob es klingen darf, sagt das Hauptprogramm im Voraus (bedienung.py): nie in einem Anruf, einer Aufnahme
// oder wenn er still ist. Nie in ein Wort hinein, und nie öfter als alle paar Sekunden. Dazwischen ist die Tonausgabe wieder zu
const PLOPP = { an: false, um: -1e9, pause: 5000, laut: .045, ctx: null, uhr: 0 };
function plopp(bald) {  // bald: Sie ist unterwegs. Die Tonausgabe geht schon auf, sonst käme der Ton zu spät
  if (!PLOPP.an || ruhig || document.hidden || ['listening', 'speaking', 'confirm'].includes(zustand) || performance.now() - PLOPP.um < PLOPP.pause) return;
  try {
    const c = PLOPP.ctx ||= new AudioContext({ latencyHint: 'interactive' }); clearTimeout(PLOPP.uhr); PLOPP.uhr = setTimeout(() => c.suspend(), 1500); if (c.state === 'suspended') c.resume(); if (bald) return; PLOPP.um = performance.now();
    const t = c.currentTime + .004, o = c.createOscillator(), v = c.createGain(); o.frequency.setValueAtTime(210, t); o.frequency.exponentialRampToValueAtTime(640, t + .055); v.gain.setValueAtTime(0, t); v.gain.linearRampToValueAtTime(PLOPP.laut, t + .006); v.gain.exponentialRampToValueAtTime(.0002, t + .12); o.connect(v); v.connect(c.destination); o.start(t); o.stop(t + .13);
  } catch (e) { PLOPP.an = false; console.warn('Plopp', e); }
}
tu.plopp = d => { PLOPP.an = !!d.an; };

function stammplatz() {  // wo sie wohnt, in Seitenpixeln: immer unten in der Mitte. Zieht man sie weg, fliegt sie dorthin zurück, auf einem anderen Bildschirm an dieselbe Stelle dort. Weggeschickt ist es so lange die Stelle, an die sie ging. Liegt dort gerade eine Tafel oder ein Zettel, oder hat eine lange Karte sonst keinen Platz, rückt sie der Taskleiste entlang zur Seite
  if (fort()) return ruht === 'klein' ? ecke() : vorn(); const r = SOCKEL * 120 * mass / 128, hoch = unten() - r, m = innerWidth / 2; const x = m, y = hoch;
  const hin = [...bretter().map(b => ({ left: b.l, right: b.r, top: b.o, bottom: b.u })), ...[...document.querySelectorAll('#zettel:not(.aus) .zettelkarte:not(.weg)')].map(e => e.getBoundingClientRect())];
  const frei = q => ueberdeckt(q - .8 * r, y - .8 * r, 1.6 * r, 1.6 * r, hin) < 60, suche = gut => { if (gut(x)) return x; for (let d = 40; d < innerWidth; d += 40) for (const q of [x + d, x - d]) if (q > r && q < innerWidth - r && gut(q)) return q; return null; };
  if (!karte.classList.contains('da') || karteEgal) return [suche(frei) ?? x, y]; const kb = karte.offsetWidth + 16, kh = karte.offsetHeight + 16 + 76 * mass, passt = y - kh >= 0 || y + kh <= unten(), ab = 68 * mass + kb;  // die Karte steht über, unter oder neben ihr (legeDaneben)
  return [suche(q => frei(q) && (passt || q >= ab || q + ab <= innerWidth)) ?? suche(frei) ?? x, y];
}

class AuroraFlug {
  constructor(m) {
    const o = this; this.m = m; this.fort = false; this.uhr = 0; this.bis = 0; this.punkt = null; this.getippt = this.soll = false; this.wie = 'neben'; this.tinte = this.rest = this.danach = null; this.wohnt = stammplatz();
    const Daheim = class extends AuroraHeim {
      ort() { return o.wohnt; }
      setze(x, y) { if (o.weg) { x += o.weg[0]; y += o.weg[1]; } super.setze(x, y); }  // weg: So weit ist die Tinte seit dem Abflug weitergeflossen
    };
    this.ebene = document.createElement('div'); this.ebene.id = 'auroradaheim'; this.ebene.setAttribute('aria-hidden', 'true'); figur.before(this.ebene);
    this.h = new Daheim({ morph: m, breite: innerWidth, hoehe: innerHeight, boden: unten(), gr: 120 * mass, ruhig, ebene: this.ebene, bewege: (x, y) => { if (this.tat && this.tat.an) return this.tat.lege(x, y); sanft.x = x; sanft.y = y; sanft.vx = sanft.vy = 0; setze(); } }); this.tat = new AuroraTat(this); lupenGlas(true); this.klassen(); ziel = { x: this.wohnt[0], y: this.wohnt[1] };
  }
  get zeichnet() { return this.fort && this.wie === 'tinte'; }  // so lange bleibt sie klein: Sonst läge sie gross auf dem, was sie eben zeichnete
  get fliegt() { return !this.tat.an && (this.fort && !!griff || ['ab', 'flug', 'rueck', 'hand', 'rast'].includes(this.h.zustand)); }  // bei der Arbeit (aurora_arbeit.js) ist nur ihr Körper unterwegs
  get gr() { const s = this.m.size / 120 * (parseFloat(getComputedStyle(this.m).scale) || 1); return 120 * (Number.isFinite(s) && s > .1 ? s : mass); }  // so gross ist sie gerade zu sehen: Der Tropfen daheim liegt sonst daneben
  mass() { const h = this.h; Object.assign(h, { breite: innerWidth, hoehe: innerHeight, boden: unten(), gr: this.gr }); if (!this.fliegt && !this.tat.an) { h.x = sanft.x; h.y = sanft.y; } }
  leib() {  // denken und reden sieht man ihr daheim an. Unterwegs ist sie die Perle: Als drei Tropfen oder als Band wäre sie im Flug ein Durcheinander, und keine Form entstünde ruhig daraus
    const m = this.m, weg = !fort() && !inBewegung() && !this.tat.fragend && (this.tat.an || !['daheim', 'hand'].includes(this.h.zustand)), soll = (weg || deckt === 'oben') && ['thinking', 'speaking'].includes(zustand) || deckt === 'oben' && zustand === 'listening' ? 'idle' : zustand; if (m.zustand === soll) return; m.zustand = soll; if (weg && soll === 'idle') m.fertig = 9;
  }
  klassen() {  // auch der Untertitel im Video steht über ihr, solange sie unten wohnt, und bleibt dort, wenn sie kurz wegfliegt
    this.leib(); const h = this.tat.an ? 'daheim' : this.h.zustand, ueberihr = innerHeight - unten() + 73 * mass + 62; $('prompt').style.bottom = !fort() && !vollbild() && h !== 'hand' && amBoden(this.wohnt[1]) ? ueberihr.toFixed(1) + 'px' : ''; figur.classList.toggle('daheim', !this.fort && !fort() && h !== 'hand' && amBoden(this.wohnt[1])); figur.classList.toggle('unterwegs', ['ab', 'flug', 'rueck'].includes(h));
  }
  los() { this.klassen(); this.m.wach(); anstossen(); legeAlle(); }
  // -- Hinaus --
  hin(x, y, wie = 'neben') {
    this.tat.lass(); const h = this.h; if (h.zustand === 'hand') return; const r = 34 * mass, z = { x: klemme(x, r, innerWidth - r), y: klemme(y, r, innerHeight - r) };
    if (inBewegung() || ruht === 'weg') { this.danach = [z.x, z.y, wie]; this.fort = true; ziel = z; if (ruht === 'weg' && !fort()) hervor(); return; }  // sie kommt eben erst aus der Kante
    if (!this.fort && wie === 'neben' && Math.hypot(x - this.wohnt[0], y - this.wohnt[1]) < 3) return this.heim(true);  // «bleib, wo du bist», etwa weil sie eben grösser wurde: Das ist daheim
    if (!this.fort) this.wohnt = stammplatz(); this.wie = wie; this.fort = true; this.weg = this.rest = null; if (wie === 'neben') this.punkt = null; if (!this.punkt || Math.hypot(z.x - sanft.x, z.y - sanft.y) > 220) this.m.zeige(); this.bis = Infinity; klein(); this.mass(); ziel = z; h.hin(z.x, z.y); if (h.zustand === 'daheim') h.geh('dort'); if (h.zustand === 'dort') this.angekommen(); this.warte(); this.los();
  }
  zeig(x, y, sagt) {  // man muss sehen, worum es geht: Nur die Spitze ist auf der Stelle, sie selbst rechts darunter. Am Rand steht sie auf der anderen Seite
    if (anDerMaus()) return; wiederGross(); this.fort = true; klein(); const v = figur.classList.contains('klein') ? KLEIN : mass, sx = x > innerWidth - 62 * v ? -1 : 1, sy = y > innerHeight - 66 * v ? -1 : 1;
    this.getippt = this.soll = false; this.sagt = !!sagt; this.punkt = [klemme(x, 0, innerWidth), klemme(y, 0, innerHeight)]; this.hin(x + sx * SCHRAEG[0] * v, y + sy * SCHRAEG[1] * v, 'zeig');
  }
  passe() {  // sie ist jetzt anders gross: Zeigt sie, liegt ihre Spitze wieder auf derselben Stelle
    if (this.tat.an) return this.da(); if (!this.fort) return this.heim(true); if (!this.punkt) return this.hin(ziel.x, ziel.y); if (this.wie === 'zeig' && !this.getippt) return this.zeig(...this.punkt, this.sagt); this.mass(); if (this.h.zustand === 'dort') this.richte(); this.los();
  }
  auf(punkt, wie = 'marke') { if (this.tat.an || !this.punkt && !punkt) return; this.punkt = punkt; if (punkt) this.wie = wie; else if (!griff) { this.wie = 'neben'; this.m.zeige(); } if (this.h.zustand === 'dort') this.angekommen(); }
  richte() {  // ihre Spitze genau auf die Stelle, wie gross sie auch ist. Weiter als ihre Leinwand reicht sie nicht: Dann zeigt sie dorthin
    if (!this.punkt || griff) return; const s = figur.classList.contains('klein') ? KLEIN : 1, u = this.m.size / 128, x = (this.punkt[0] - ziel.x) / s, y = (this.punkt[1] - ziel.y) / s, k = Math.min(1, 116 * u / (Math.abs(x) || 1), 96 * u / (Math.abs(y) || 1)); this.m.zeige(x * k, y * k);
  }
  druck() { if (!this.fort || this.wie !== 'zeig') return this.fort || this.tat.an || inBewegung() || ruht === 'weg' ? undefined : this.m.druck(); this.getippt = true; if (this.h.zustand === 'dort') this.tippe(); else this.soll = true; }  // geklickt ist oft schon, bevor sie da ist
  tippe() { this.soll = false; this.bis = performance.now() + AM_ZIEL_MS.klick; this.m.druck(); }
  angekommen() {
    this.weg = null; if (griff && this.tinte) this.rest = [sanft.x - this.tinte[0], sanft.y - this.tinte[1]]; this.richte(); this.bis = performance.now() + (this.wie === 'zeig' && zustand === 'idle' && !this.getippt ? 1500 : AM_ZIEL_MS[this.wie] || AM_ZIEL_MS.neben); if (this.soll) { this.bis += 400; setTimeout(() => { if (this.soll && this.fort) this.tippe(); }, ruhig ? 0 : 150); }  // zuerst sieht man die Spitze
    this.klassen(); this.warte();
  }
  // -- Sie zeichnet: Bis sie da ist, fliesst die Tinte schon, dann sitzt ihre Spitze darauf --
  fuehre(x, y) {
    this.tat.lass(); const h = this.h, war = this.tinte; this.tinte = [x, y]; this.punkt = null;
    if (!war) { this.lauf = 0; if (h.zustand === 'dort') { this.wie = 'tinte'; this.bis = Infinity; this.rest = [sanft.x - x, sanft.y - y]; } else { this.hin(x, y, 'tinte'); this.von = [x, y]; this.weg = [0, 0]; } this.spitz = false; }
    else { const s = Math.hypot(x - war[0], y - war[1]), neu = s > this.lauf + 28; this.lauf = neu ? 0 : s; if (neu && h.zustand === 'dort') this.rest = [sanft.x - x, sanft.y - y]; }  // lauf: So weit floss die Tinte beim letzten Mal. Weit darüber: Sie setzt anderswo neu an, und nur dorthin gleitet sie. Einem schnellen Strich folgt sie genau
    if (war && h.zustand === 'dort') this.nach(); this.m.wach();  // im selben Bild wie die Tinte, sonst hinkte sie ihr eines nach
  }
  nach() { const r = this.rest || [0, 0]; this.h.setze(this.tinte[0] + r[0], this.tinte[1] + r[1]); }
  folge(dt) {
    const h = this.h; if (h.zustand === 'dort') { const r = this.rest; if (r) { const s = Math.exp(-dt * (ruhig ? 999 : 38)); r[0] *= s; r[1] *= s; if (Math.hypot(...r) < .3) this.rest = null; } this.nach(); }
    else if (h.flug && this.weg) { const u = klemme(h.t / h.flug.dauer, 0, 1), s = u * u * (3 - 2 * u); this.weg = [(this.tinte[0] - this.von[0]) * s, (this.tinte[1] - this.von[1]) * s]; }
    if (!this.spitz && (h.zustand === 'dort' || h.flug && h.flug.dauer - h.t < .1)) { this.spitz = true; this.m.zeige(...SPITZE); }
  }
  lass() { this.tinte = this.rest = null; this.spitz = false; if (!this.fort) return; this.wie = 'tinte'; this.bis = this.h.zustand === 'dort' ? performance.now() + AM_ZIEL_MS.tinte : Infinity; this.warte(); }
  // -- Der Nutzer zieht sie --
  halte(x, y) {
    this.tat.aus(); const h = this.h; clearTimeout(this.uhr); if (h.zustand !== 'hand') { this.mass(); this.punkt = this.weg = this.danach = null; this.m.zeige(); this.fort = false; h.flug = null; this.m.gross = 1; h.griff = { x, y, dx: 0, dy: 0 }; h.nest = h.hals = 0; h.geh('hand'); this.m.stoss(.35); } h.griff.x = x; h.griff.y = y; ziel = { x, y }; this.los();
  }
  mit() {  // die Bühne ist mit der Maus auf den nächsten Bildschirm gekommen: Dort hängt sie schon daran, ohne herüberzufliegen
    const h = this.h; if (h.zustand !== 'hand') return; this.mass(); h.vx = h.vy = 0; h.setze(ziel.x, ziel.y); h.male(); this.klassen();
  }
  // -- Heim --
  bleibt() { return !!griff || spitze.classList.contains('an') || !!zeigtAuf || anDerMaus() || !!zieht || unterricht && zustand !== 'idle' || !!this.sagt && blase.classList.contains('da'); }
  warte() { clearTimeout(this.uhr); if (this.fort) this.uhr = setTimeout(() => { if (performance.now() < this.bis || this.bleibt()) this.warte(); else this.heim(true); }, klemme(this.bis - performance.now(), 60, 300)); }
  heim(sofort) {
    if (this.tat.an) return; const h = this.h, z = h.zustand; if (z === 'hand' || inBewegung() || ruht === 'weg') return; if (this.fort && (!sofort || this.bleibt())) return this.warte(); if (!this.fort && haeltIhn()) return;
    clearTimeout(this.uhr); const war = this.fort, da = this.wohnt; this.wohnt = stammplatz(); const [x, y] = this.wohnt; this.fort = this.getippt = this.soll = this.sagt = false; this.punkt = this.weg = this.rest = this.tinte = null; ziel = { x, y }; if (engDaneben) wiederGross(); else klein(); this.m.zeige(); this.mass();
    if (['ab', 'flug', 'dort'].includes(z)) h.zurueck(); else if (z === 'rueck' ? Math.hypot(x - da[0], y - da[1]) > 1 : Math.hypot(x - h.x, y - h.y) > 1) { if (z !== 'rueck' && Math.hypot(x - h.x, y - h.y) < 140) { h.rast = [h.x, h.y]; h.geh('rast'); } else h.zurueck(); } else if (!war) return this.klassen();
    this.los();
  }
  da() {  // ohne Flug: ein anderer Bildschirm, oder sie war eben noch gar nicht da
    this.tat.aus(); const h = this.h, m = this.m; clearTimeout(this.uhr); this.fort = this.getippt = this.soll = this.sagt = false; this.punkt = this.weg = this.rest = this.tinte = this.danach = null; this.wohnt = stammplatz(); h.flug = h.griff = null; h.nest = h.hals = h.vx = h.vy = 0; m.gross = 1; m.style.opacity = ''; m.zeige(); m.flow(0, 0); h.geh('daheim'); klein(); this.mass(); ziel = { x: this.wohnt[0], y: this.wohnt[1] }; h.setze(...this.wohnt); h.male(); this.los(); this.tat.frage();
  }
  vonKante() {  // sie ist aus der Kante heraus: jetzt dorthin, wohin sie wollte, sonst heim
    const d = this.danach; this.danach = null; this.mass(); this.h.geh('dort'); this.fort = true; if (d) { this.fort = false; return this.hin(...d); } this.bis = 0; this.fort = false; this.wohnt = stammplatz(); ziel = { x: this.wohnt[0], y: this.wohnt[1] }; this.h.zurueck(); this.los();
  }
  ab() { lupenGlas(false); this.tat.aus(); clearTimeout(this.uhr); this.ebene.remove(); this.m.nest = null; this.m.gross = 1; this.m.style.opacity = $('prompt').style.bottom = ''; figur.classList.remove('daheim', 'unterwegs'); }
  landet() {  // je Bild: Berührt sie daheim zum ersten Mal ihren Platz, macht es leise Plopp. Danach federt sie noch nach
    const h = this.h, weit = Math.hypot(h.x - this.wohnt[0], h.y - this.wohnt[1]) / h.u; if (h.zustand === 'rueck' && h.flug !== this.heimflug) { this.heimflug = h.flug; if (this.kommt = weit > 90) plopp(true); } else if (!['rueck', 'daheim'].includes(h.zustand)) this.kommt = false;
    if (this.kommt && weit < 5) { this.kommt = false; plopp(); }
  }
  // -- Ein Bild weiter --
  schritt(dt) {
    if (this.tat.an) return this.tat.takt(dt); const h = this.h, vor = h.zustand; if (vor === 'daheim') return false; h.gr = this.gr;
    if (vor === 'hand' && !anDerMaus()) { h.griff = null; this.m.flow(0, 0); this.wohnt = stammplatz(); ziel = { x: this.wohnt[0], y: this.wohnt[1] }; if (Math.hypot(h.x - ziel.x, h.y - ziel.y) > 140) h.zurueck(); else { h.rast = [h.x, h.y]; h.geh('rast'); } this.klassen(); }
    if (griff && this.tinte && this.fort) this.folge(dt); h.schritt(dt); this.landet(); const z = h.zustand;
    if (this.punkt && h.flug && z !== 'rueck' && h.flug.dauer - h.t < .1) this.richte();
    if (z !== vor) { if (z === 'dort' && vor !== 'dort') this.angekommen(); else if (z === 'daheim') { klein(); this.klassen(); this.mass(); if (Math.hypot(h.x - this.wohnt[0], h.y - this.wohnt[1]) > .5) h.setze(...this.wohnt); setze(); legeAlle(); regung(); this.tat.frage(); } else this.klassen(); }
    return !(z === 'daheim' || z === 'dort' && !(griff && this.tinte));
  }
}

// In der Bildschirmkante: AuroraVersteck, hinter denselben Aufrufen wie der Versteck von Morph (morph.js). b ist dieselbe Bühne: gr, ort, ziel, weg, geloest, setze, kuppe, fertig, neu
class AuroraKante {
  constructor(m, b) {
    Object.assign(this, { m, b, sieht: false, bild: '' }); const [x, y] = b.ort();
    this.v = new AuroraVersteck({ morph: m, breite: innerWidth, hoehe: innerHeight, gr: b.gr(), x, y, bewege: (q, w) => b.setze(q, w), geloest: () => { this.sehen(false); m.stecke(false); this.b.geloest(); } });
  }
  get zustand() { return this.v.zustand; }
  get fuehrt() { return ['flug', 'hinein', 'schluss', 'heraus'].includes(this.v.zustand); }
  mass() { Object.assign(this.v, { breite: innerWidth, hoehe: innerHeight, gr: this.b.gr() }); }
  sehen(an) { if (an !== this.sieht) this.b.kuppe(this.sieht = an); }
  nur(z) { const v = this.v; v.geh(z); v.licht = v.lv = v.zug = v.zugZiel = v.zv = v.tief = 0; v.zeiger = null; v.gepackt = v.gerufen = v.gefedert = false; this.m.rand = null; this.m.flow(0, 0); this.sehen(false); }  // ohne Weg dorthin
  weg(kante, x, y) {
    const v = this.v, m = this.m; if (!['da', 'heraus'].includes(v.zustand)) return; this.mass(); [v.x, v.y] = this.b.ort(); const z = m.zustand; m.zeige(); m.nest = null; m.gross = 1; v.weg(kante);
    if (v.zustand === 'flug') { v.nach = ['rechts', 'links'].includes(kante) ? [v.nach[0], y] : [x, v.nach[1]]; v.lang = klemme(.16 + Math.hypot(v.nach[0] - v.x, v.nach[1] - v.y) / 2100, z === 'idle' ? .17 : .32, .42); } m.stecke(true); m.danach = z; this.b.neu(); m.wach();
  }
  her() {
    const v = this.v, m = this.m; if (['da', 'heraus'].includes(v.zustand)) return; this.mass(); if (v.zustand === 'flug') { v.her(); m.stecke(false); this.b.neu(); return this.b.fertig(0, 0); }
    if (v.zustand === 'zug' && !v.gepackt) this.nur('weg'); v.her(); if (v.zustand !== 'zug') this.sehen(false); this.b.neu(); m.wach();
  }
  ab() { if (this.v.zustand === 'da') return; this.nur('da'); this.m.style.visibility = ''; this.m.stecke(false); this.b.neu(); this.m.wach(); }
  sitz(kante, x, y) {  // steckt schon dort
    const v = this.v, m = this.m; this.mass(); const quer = ['rechts', 'links'].includes(kante), h = (KUPPEL + 13) * v.u, ein = ['rechts', 'unten'].includes(kante) ? (quer ? innerWidth : innerHeight) - h : h; v.kante = kante; m.nest = null; m.gross = 1; m.zeige(); m.stecke(true); this.nur('weg'); v.setze(...quer ? [ein, y] : [x, ein]); v.schritt(0); this.b.neu();
  }
  maus(x, y) { this.v.maus(x === undefined ? null : x, y); if (this.v.zustand === 'weg') this.m.wach(); }
  pack(x, y) { this.mass(); if (this.v.pack(x, y)) { this.b.neu(); this.m.wach(); } }
  zieh(x, y) { this.v.zieh(x, y); this.m.wach(); }
  los() { this.v.los(); this.m.wach(); }
  schritt(dt) {  // 'weg': Nichts ist zu sehen, dann rechnet auch nichts. Steht die Maus still an der Kante, steht auch sie
    const v = this.v, m = this.m, vor = v.zustand; if (vor === 'da') return false; const lebt = v.schritt(dt), z = v.zustand; if (z === 'heraus' && v.frei) m.stecke(false);
    this.sehen((z === 'weg' || z === 'zug') && !!m.rand); if (m.style.visibility === 'visible') m.style.visibility = ''; const bild = m.rand ? ['weit', 'k', 'mitte', 'linie', 'hals', 'quer'].map(n => m.rand[n].toFixed(2)).join() : ''; m.randRuht = bild === this.bild && Math.abs(v.lv) < .02; this.bild = bild;
    if (z !== vor) { if (z === 'da' && vor === 'heraus') { m.stecke(false); m.rand = null; this.b.fertig(0, 0); } else if (z === 'weg' && vor !== 'zug') this.b.weg(); if (this.v.zustand === z) this.b.neu(); }
    return z === 'weg' && !lebt ? 'weg' : z === 'da' || !(m.rand && m.randRuht);
  }
}
