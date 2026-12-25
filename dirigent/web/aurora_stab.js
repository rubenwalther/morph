// Der Lesestab (dirigent/lesestab.py): ein breites Glas über der Zeile, die gerade zählt, aus demselben Glas wie die Lupe (aurora_lupe.js).
//   wie: 'stimme'   er liest vor. Aurora fliegt hin und wird zum Stab, und er gleitet mit der Stimme Zeile für Zeile. satz: wo dieser Satz steht, dauer: so lange ist er zu hören
//   wie: 'maus'     sie gibt ihn her und bleibt selbst daheim, damit sie zuhören, denken und fragen kann. Er liegt auf der Zeile, die der Maus am nächsten ist, und geht mit ihr
// Er liegt nur darüber (pointer-events: none, und er steht in keiner Liste der Klickflächen): Klick, Rad und Markieren gehören dem Fenster darunter. Steht er, rechnet nichts.
const STAB_BREIT = 1100, STAB_HOCH = [52, 118], STAB_KLEIN = 30.5;
let stab = null;
class Feder1 { constructor(x, w, d = 1) { Object.assign(this, { x, t: x, v: 0, w, d }); } geh(h) { if (ruhig) { this.x = this.t; this.v = 0; return; } const n = Math.max(1, Math.ceil(h / .004)), k = h / n; for (let i = 0; i < n; i++) { this.v += (this.w * this.w * (this.t - this.x) - 2 * this.d * this.w * this.v) * k; this.x += this.v * k; } } get still() { return Math.abs(this.t - this.x) < .05 && Math.abs(this.v) < .5; } }
class Stab {
  constructor(wie) {
    Object.assign(this, { wie, bild: null, von: null, zeilen: [], teile: [], ab: 0, dauer: 1, mal: 2, zu: false, offen: false, vorige: 0, laeuft: 0, ihr: false, nr: 0, mass: '' }); this.e = document.createElement('div'); this.e.className = 'stab'; this.e.setAttribute('aria-hidden', 'true'); this.c = document.createElement('canvas'); this.e.append(this.c); tafel.before(this.e);
    this.auf = new Feder1(0, 13, .86); this.x = new Feder1(sanft.x, 30); this.y = new Feder1(sanft.y, 30); this.p = new Feder1(sanft.x, 30); this.f = new Feder1(2, 11.5); this.b = new Feder1(300, 11.5); this.h = new Feder1(40, 11.5);
  }
  nimm(d) {
    if (Number.isFinite(d.mal)) this.mal = d.mal; const zeilen = Array.isArray(d.zeilen) ? d.zeilen.map(glasFeld) : null;
    if (Array.isArray(d.satz)) { this.teile = d.satz.map(glasFeld); this.ab = performance.now() - (d.schon || 0) * 1000; this.dauer = Math.max(d.dauer || 1, .1) * 1000; clearTimeout(this.uhr); this.uhr = setTimeout(() => this.schliesse(), this.dauer + 15000); }  // Sicherheitsnetz: Hört man nichts mehr, bleibt er nicht liegen
    if (typeof d.bild === 'string' && d.bild.startsWith('data:image/') && Array.isArray(d.von)) { const b = new Image(), nr = ++this.nr; b.src = d.bild; b.decode().then(() => { if (this.zu || nr !== this.nr || stab !== this) return; this.bild = b; this.von = glasFeld(d.von); if (zeilen) this.zeilen = zeilen; if (!this.offen) this.oeffne(); this.wach(); }, () => {}); } else if (zeilen) this.zeilen = zeilen;  // Bild und Zeilen gehören zusammen
    this.wach();
  }
  wo() {  // [was in der Mitte steht x, Mitte der Zeile y, ihre linke und rechte Grenze], in Seitenpixeln
    if (this.wie === 'maus') { const z = this.zeilen.reduce((a, q) => { const d = Math.abs(q[1] + q[3] / 2 - maus.y); return d < (a ? a[1] : Math.max(1.5 * q[3], 26)) ? [q, d] : a; }, null); return [maus.x, z ? z[0][1] + z[0][3] / 2 : maus.y, z && z[0]]; }  // liegt keine Zeile in der Nähe, geht er frei mit der Maus
    const T = this.teile; if (!T.length) return null; let w = klemme((performance.now() - this.ab) / this.dauer, 0, 1) * T.reduce((n, q) => n + q[2], 0), i = 0; while (i < T.length - 1 && w > T[i][2]) w -= T[i++][2];
    const t = T[i], ganz = this.zeilen.find(q => Math.abs(q[1] + q[3] / 2 - t[1] - t[3] / 2) < t[3] * .5) || t; return [t[0] + Math.min(w, t[2]), t[1] + t[3] / 2, ganz];
  }
  ziele(hart) {
    const o = this.wo(); if (!o) return; const [x, y, z] = o, f = this.mal, hoch = z ? z[3] : 22, frei = innerWidth - 24, lang = Math.max(...this.zeilen.map(q => q[2]), z ? z[2] : 0), b = this.wie === 'maus' ? Math.min(frei, STAB_BREIT * Math.max(1, mass) * .72) : klemme(lang * f + 66, 200, Math.min(frei, Math.max(STAB_BREIT, innerWidth * .6)));
    this.f.t = f; this.b.t = b; this.h.t = klemme(hoch * f * 1.5, ...STAB_HOCH); const halb = b / 2 + 12;
    if (this.wie === 'maus') { this.x.t = klemme(x, halb, innerWidth - halb); this.p.t = x - (x - this.x.t) / f; }  // was unter der Maus steht, bleibt unter der Maus
    else { const drin = (b / 2 - 30) / f, passt = z[2] * f + 60 <= b, [vl, , vb] = this.von, w = Math.min(b / 2 / f, vb / 2), m = passt ? klemme(klemme(z[0] + z[2] / 2, vl + w, vl + vb - w), z[0] + z[2] - drin, z[0] + drin) : klemme(x, z[0] + drin, z[0] + z[2] - drin); this.p.t = m; this.x.t = klemme(m, halb, innerWidth - halb); }  // passt die Zeile nicht hinein, wandert sie mit der Stimme durchs Glas. Eine kurze steht darin so weit links wie auf der Seite: In ihrer Mitte reichte es über das Bild hinaus, und dort gibt es nichts zu sehen
    this.y.t = klemme(y, this.h.t / 2 + 8, innerHeight - this.h.t / 2 - 8); this.yp = y; for (const q of [this.f, this.b, this.h]) if (hart) q.x = q.t; if (hart) { this.p.x = this.p.t; }
  }
  oeffne() {
    this.offen = true; this.ziele(true); const los = () => { if (stab !== this || this.zu) return; this.auf.t = 1; this.wach(); };
    if (this.wie === 'stimme') { const w = flug.tat.stabt(this.x.t, this.y.t); if (w) { this.ihr = true; this.x.x = this.x.t; this.y.x = this.y.t; w.then(ok => { if (ok) { this.male(); flug.m.style.visibility = 'hidden'; los(); } else if (this.ihr) this.weg(); }); return; } this.x.x = this.x.t; this.y.x = this.y.t; }
    los();
  }
  wach() { if (this.laeuft || !this.offen) return; this.vorige = performance.now(); this.laeuft = requestAnimationFrame(t => this.takt(t)); }
  takt(t) {
    this.laeuft = 0; if (stab !== this) return; const dt = klemme((t - this.vorige) / 1000, .001, .05); this.vorige = t; if (!this.zu) this.ziele(); else if (this.wie === 'maus') { this.x.t = sanft.x; this.y.t = sanft.y; }
    const maus1 = this.wie === 'maus', F = [this.x, this.y, this.p, this.f, this.b, this.h, this.auf]; this.x.w = this.y.w = this.p.w = maus1 ? this.auf.x > .8 && !this.zu ? 46 : 15 : 13; for (const f of F) f.geh(dt); if (this.zu && this.auf.x < .04) return this.ende(); if (this.auf.t || this.auf.x > 0) this.male();
    if (this.zu || !F.every(f => f.still) || !maus1 && this.teile.length && t < this.ab + this.dauer) this.wach();
  }
  male() {
    const a = klemme(this.auf.x, 0, 1.06), u = 120 * mass / 128, k = this.wie === 'maus' ? 9 : STAB_KLEIN, B = [k * u + (this.b.x / 2 - k * u) * a, k * u + (this.h.x / 2 - k * u) * a], b = 2 * Math.ceil(this.b.t / 2 * 1.06 + 4), h = 2 * Math.ceil(Math.max(this.h.t / 2 * 1.06 + 4, k * u)); this.e.style.transform = `translate(${(this.x.x - b / 2).toFixed(2)}px,${(this.y.x - h / 2).toFixed(2)}px)`;
    const p = [this.p.x, (this.yp ?? this.y.x) + this.y.x - this.y.t], g = { b, h, B, rund: 1e4, band: Math.max(B[1] * .3, 6), bild: this.bild, von: this.von, p, mehr: Math.max(this.f.x, 1.05), klar: glasSanft(.1, .8, a) }; g.rund = Math.min(...B); if (glasMal(this.c, g)) { if (this.blatt) { this.blatt.remove(); this.blatt = null; } return; }
    const s = this.blatt ||= this.e.appendChild(Object.assign(document.createElement('div'), { className: 'blatt' })), f = this.f.x; Object.assign(s.style, { left: b / 2 - B[0] + 'px', top: h / 2 - B[1] + 'px', width: 2 * B[0] + 'px', height: 2 * B[1] + 'px', borderRadius: B[1] + 'px', backgroundImage: `url(${this.bild.src})`, backgroundSize: `${this.von[2] * f}px ${this.von[3] * f}px`, backgroundPosition: `${(this.von[0] - p[0]) * f + B[0] - 2}px ${(this.von[1] - p[1]) * f + B[1] - 2}px` });
  }
  schliesse() { if (this.zu) return; this.zu = true; if (!this.offen) return this.ende(); this.auf.t = 0; this.auf.w = 17; this.auf.d = 1; this.wach(); }
  ende() { clearTimeout(this.uhr); if (stab === this) stab = null; cancelAnimationFrame(this.laeuft); this.e.remove(); if (!flug) return; if (this.ihr) { this.ihr = false; if (flug.tat.was === 'stab') { flug.h.setze(this.x.x, this.y.x); flug.tat.geh(); } flug.m.style.visibility = ''; } else if (this.offen && this.wie === 'maus' && !flug.fort && !flug.tat.an) flug.m.stoss(.35); }  // sie nimmt ihn zurück
  weg() { clearTimeout(this.uhr); if (this.ihr && flug) { if (flug.tat.was === 'stab') flug.h.setze(this.x.x, this.y.x); flug.m.style.visibility = ''; } this.ihr = false; if (stab === this) stab = null; cancelAnimationFrame(this.laeuft); this.e.remove(); }  // sofort: Etwas anderes braucht sie, oder die Bühne zieht um
}
tu.stab = d => {
  if (!d.an || !flug) { if (stab) stab.schliesse(); return; } const wie = d.wie === 'maus' ? 'maus' : 'stimme'; if (stab && (stab.wie !== wie || stab.zu)) stab[wie === 'maus' ? 'ende' : 'weg']();  // unter der Maus braucht er sie nicht: Dann fliegt sie heim
  if (!stab) { if (!d.bild || wie === 'stimme' && ruht === 'weg') return; stab = new Stab(wie); } stab.nimm(d);
};
{ const vor = { maus: tu.maus, schirm: tu.schirm }; tu.maus = d => { vor.maus(d); if (stab && stab.wie === 'maus') stab.wach(); }; tu.schirm = d => { const war = schirmName(); vor.schirm(d); if (stab && schirmName() !== war) stab.weg(); }; }
