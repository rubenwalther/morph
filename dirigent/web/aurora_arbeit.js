// Aurora bei der Arbeit (AuroraArbeit in aurora.js), verbunden mit dem, was Morph wirklich tut. Sie wird dazu, solange er es tut, und nie zu etwas, das nicht geschieht:
//   Lichtlinie  er liest das Fenster vorn ganz. Unten kommt sie erst an, wenn er alles gelesen hat; ging es nicht, bricht sie ab      «taetig» liest (taetig.py)
//   Rahmen      genau diese Stelle zeigt er. Erst schliesst sie sich darum, dann stellt sie sich daneben wie immer                      marken.js
//   mitgehen    er zieht etwas mit der Maus, oder seine Tafel gleitet an einen anderen Ort                                               zug, tafelGleitet
//   Textmarke   er tippt. Sie steht dort, wo Windows den Textcursor nennt; nennt es ihn nicht, rahmt sie das Feld                       «taetig» schreibt
//   Karte       er fragt. Sie öffnet sich zum Rand der Karte und zieht sich danach wieder zusammen. Hört er zu, denkt oder redet er, während sie dasteht, ist sie so lange sie selbst: Ein Rand zeigt das nicht    karte, karte_weg, zustand
// Weiss er schon, was er gleich tut («taetig» gleich, taetig.py), ist sie schon dort und wird dazu: Die Linie liegt oben am Fenster bereit, die Textmarke steht im Text, der Rahmen um die Stelle. Beginnt er dann,
// geht es ohne Pause weiter; kommt es doch nicht dazu, fliegt sie heim (vorab).
// Unterwegs ist dabei nur ihr Körper (an). Für alles andere bleibt sie daheim: Dort liegt ihr Tropfen, dort stehen Satz, Zeile und Knöpfe, und dort hält man sie an. So liegt nie eine Fläche von ihr auf der
// Karte: Ein Ja entsteht nur auf deren Knöpfen, und erst, wenn man sie ganz sieht (bedienung.js). Hier wartet niemand auf sie: Kommt etwas Neues, lässt sie sofort los (lass).
// Zeigt ein Add-on etwas um sie herum (abstand in buehne.js), etwa den Ring eines Reflexes, bleibt ihr Körper so lange daheim: Es erfährt nur, wo sie wohnt, und läge sonst um einen leeren Platz.
// Diese Datei steht nach aurora_buehne.js im selben Modul und benutzt, was in buehne.js steht. Ohne Aurora ist flug leer, und nichts davon läuft.
const TAT_FLAECHE = 3.4e6;  // so viele Bildpunkte darf ihre Leinwand höchstens haben: Darüber (eine Karte über den halben 4K-Schirm) bleibt sie, wie sie ist
const TAT_LAENGSTENS = { linie: 90000, marke: 20000, rahmen: 8000, stab: 60000 };  // so lange nach der letzten Nachricht geht sie auf jeden Fall heim

class AuroraTat extends AuroraArbeit {
  constructor(flug) { super({ morph: flug.m, heim: flug.h }); Object.assign(this, { flug, an: false, fragend: false, heimweg: false, marke: null, um: 0, s: 0, gelesen: false, feld: null, dann: null, ruhte: 0, mass: '', neu: false, redet: false, vorab: '', laufend: null, halten: 0 }); }
  kann() { const f = this.flug, z = f.h.zustand; return !ruhig && !abstand && f.m.geht && f.m.isConnected && !document.hidden && !fort() && !ruht && !inBewegung() && !schlaeft && !zieht && !griff && !deckt && z !== 'hand' && !f.danach && !figur.classList.contains('versteckt'); }
  passtAufs(b, h) { const d = (devicePixelRatio * this.morph.size / 120) ** 2; return (b + 96) * (h + 96) * d < TAT_FLAECHE; }
  kasten(q) {  // [links, oben, rechts, unten] in echten Pixeln, als Feld in Seitenpixeln und nur, was davon auf diesem Bildschirm liegt
    if (!Array.isArray(q) || q.length !== 4 || !q.every(Number.isFinite)) return null; const [l, o] = seite(q[0], q[1]), [r, u] = seite(q[2], q[3]), L = Math.max(l, 0), O = Math.max(o, 0), R = Math.min(r, innerWidth), U = Math.min(u, innerHeight); return R > L && U > O ? { x: L, y: O, w: R - L, h: U - O } : null;
  }

  // -- Hinaus, los und wieder heim --
  tu(schritte) { this.heimweg = false; return super.tu(schritte); }
  raus() {
    if (stab && stab.ihr) stab.weg(); this.um = performance.now(); this.dann = this.marke = this.laufend = null; this.vorab = ''; if (this.an) return !this.fragend && !abstand; if (!this.kann()) return false; const f = this.flug, h = f.h; clearTimeout(f.uhr); wiederGross();
    this.an = true; f.wohnt = stammplatz(); f.fort = f.getippt = f.soll = f.sagt = false; f.punkt = f.weg = f.rest = f.tinte = null; f.m.zeige(); const [x, y] = f.wohnt; ziel = { x, y }; Object.assign(sanft, { x, y, vx: 0, vy: 0 }); klein(); setze(); if (h.zustand === 'daheim') h.setze(x, y); else this.lege(h.x, h.y);
    f.klassen(); legeAlle(); return true;
  }
  lege(x, y) { const k = this.morph.size / (this.flug.gr || 1); this.morph.style.transform = `translate(${((x - sanft.x) * k).toFixed(2)}px,${((y - sanft.y) * k).toFixed(2)}px)`; }
  rund() {  // wieder die Perle, ohne dass aus einem grossen Rahmen erst eine grosse Kugel wird
    const m = this.morph, f = m.f; m.feg = 0; m.form(''); for (const k of ['b', 'h', 'r']) if (f[k].x > 50) { f[k].x = 50; f[k].v = 0; } if (f.hohl.x < 30 && f.hohl.t > 40) f.hohl.steh();
  }
  frei() { if (stab && stab.ihr) stab.weg(); const war = this.an; this.halt(); this.an = this.fragend = this.heimweg = false; this.was = this.mass = ''; this.dann = this.feld = this.marke = this.laufend = null; this.vorab = ''; this.halten = 0; karte.classList.remove('ausihr', 'ihrrand'); if (war) { this.rund(); this.morph.style.transform = ''; } return war; }
  lass() {  // etwas anderes holt sie: Jetzt ist sie wieder ganz dort, wo ihr Körper eben ist
    if (!this.frei()) return; const f = this.flug, h = f.h; f.fort = h.zustand !== 'daheim'; ziel = { x: h.x, y: h.y }; Object.assign(sanft, { x: h.x, y: h.y, vx: 0, vy: 0 }); setze();
  }
  aus() {  // ohne Weg daheim: Sie wird weggeschickt, an der Maus genommen, oder die Bühne zieht um
    if (!this.frei()) return; const h = this.heim, m = this.morph; h.flug = null; h.nest = h.hals = h.vx = h.vy = 0; m.gross = 1; m.flow(0, 0); h.geh('daheim'); h.setze(sanft.x, sanft.y); h.male();
  }
  geh() {
    if (!this.an || this.fragend || this.heimweg) return; if (stab && stab.ihr) stab.weg(); const h = this.heim, m = this.marke; if (m && zeigtAuf === m.id && marken.get(m.id) === m) return this.daneben(m); this.was = this.vorab = ''; this.dann = null;  // führt er den Nutzer, bleibt sie neben der Stelle
    this.tu([{ dauer: .14, los: () => { this.morph.feg = 0; this.morph.form(''); } }, { los: () => { if (h.zustand === 'daheim' || Math.hypot(h.x - sanft.x, h.y - sanft.y) < 2) { h.flug = null; h.nest = h.hals = 0; h.setze(sanft.x, sanft.y); h.geh('daheim'); } else h.zurueck(); }, bis: () => h.zustand === 'daheim' }]); this.heimweg = true;
  }
  fertig() { const r = this.halten - performance.now(); if (r > 0) this.bald(r / 1000); else this.geh(); }  // das ist getan. Kommt gleich das Nächste, wartet sie hier darauf, statt heimzufliegen und wieder herzukommen
  bald(s, dann = null) { this.dann = dann || (() => this.geh()); this.ruhte = -s; this.morph.wach(); }  // so lange bleibt sie noch stehen, dann das
  daheim() { this.frei(); const f = this.flug; f.klassen(); f.mass(); setze(); legeAlle(); f.heim(true); regung(); this.frage(); }  // heim: Liegt dort inzwischen etwas, rückt sie zur Seite
  takt(dt) {  // je Bild. Gibt zurück, ob sich noch etwas bewegt
    const h = this.heim; h.gr = this.flug.gr; h.schritt(dt); this.flug.landet(); this.schritt(dt); if (h.zustand === 'daheim' && !this.schlange && !this.fragend) { this.daheim(); return h.zustand !== 'daheim'; }
    if (this.dann && !this.schlange && (this.ruhte += dt) > 0) { const d = this.dann; this.dann = null; d(); } else if (!this.fragend && !this.dann && this.was && performance.now() - this.um > TAT_LAENGSTENS[this.was]) this.geh();
    return !this.an ? h.zustand !== 'daheim' : !!this.schlange || !!this.dann || ['ab', 'flug', 'rueck', 'rast'].includes(h.zustand) || this.was === 'marke' && Math.hypot(this.mx - h.x, this.my - h.y) > .2;
  }

  // -- Er weiss, was er gleich tut --
  gleich(d) {  // {an, wie: liest, schreibt, traegt oder meint, feld oder ort}. Ohne Stelle: Gleich kommt noch etwas, also bleibt sie, wo sie ist
    if (!d.an) { if (this.vorab) this.geh(); this.halten = 0; return; } if (this.fragend) return; if (!d.wie) { if (this.an && !this.heimweg) this.halten = performance.now() + 2500; return; }
    if (this.flug.fort && (zeigtAuf || unterricht) && d.wie !== 'meint') return; const war = this.was, bereit = p => { if (!p) return; this.vorab = d.wie; this.laufend = p; p.then(ok => { if (ok && this.vorab) this.bald(d.wie === 'schreibt' ? 14 : 6); }); };
    if (d.wie === 'liest') return this.lies(d.feld, true); if (d.wie === 'schreibt') { if (war !== 'marke') bereit(this.tippt(d.ort, d.feld)); return; }
    if (d.wie === 'traegt') { if (Array.isArray(d.ort) && this.raus()) bereit(this.rahme(this.griffe(seite(d.ort[0], d.ort[1])), 0, 9)); return; }
    const f = this.kasten(d.feld); if (f && f.w <= innerWidth * .8 && f.h <= innerHeight * .7 && this.passtAufs(f.w, f.h) && this.raus()) bereit(this.rahme(f));
  }

  // -- Er liest --
  lies(q, vorab = false) {
    if (this.was === 'linie' && this.vorab && !vorab) { this.vorab = ''; this.um = performance.now(); return; } if (vorab && this.was === 'linie') return;  // sie liegt schon oben bereit: Jetzt fährt sie los
    const f = this.kasten(q); if (!f || f.w < 200 || f.h < 140 || !this.passtAufs(f.w, 300) || !this.raus()) return; if (vorab) this.vorab = 'liest'; const h = this.heim, m = this.morph, rand = 12 * Math.max(1, h.u), oben = Math.max(f.y + rand, 34 * h.u), b = Math.min(f.w - 2 * rand, innerWidth - 24), x = f.x + f.w / 2, hoch = Math.min(f.y + f.h - rand, innerHeight - 8) - oben;
    const weiter = this.was === 'linie' && h.zustand === 'dort' && m.werk, von = weiter ? h.y : 0; this.was = 'linie'; this.s = 0; this.gelesen = false; const linie = () => m.form('linie', { b, h: 0, zieht: 'runter' });
    this.tu([...weiter ? [{ dauer: .22, los: () => { m.feg = 0; linie(); }, bild: u => { const w = u * u * (3 - 2 * u); h.setze(x, von + (oben - von) * w); } }] : [{ ...this.flug2(x, oben), ende: linie }, { bis: () => !this.vorab && this.schlange.t > .2 }],  // eine neue Seite: Die Linie fängt wieder oben an
      { los: () => { m.feg = 1; }, bis: () => this.s >= 1, bild: (u, t, dt) => { this.s = Math.min(1, this.s + (this.gelesen ? dt / .7 : dt * .5 * Math.max(0, 1 - this.s / .93))); h.setze(x, oben + hoch * this.s); } },
      { dauer: .16, los: () => { m.feg = 0; } }]).then(ok => { if (ok) this.fertig(); });
  }
  flug2(x, y) { const h = this.heim; return { los: () => { h.wart = -1; h.hin(x, y); if (h.zustand === 'daheim') h.geh('dort'); }, bis: () => h.zustand === 'dort' }; }  // auch, wenn sie schon genau dort ist
  gelesenIst(gut) { if (this.was !== 'linie') return; this.um = performance.now(); if (gut) this.gelesen = true; else this.geh(); }

  // -- Er tippt --
  tippt(ort, feld) {
    const c = this.kasten(Array.isArray(ort) ? [ort[0], ort[1], Math.max(ort[2], ort[0] + 1), ort[3]] : null), m = this.morph;  // manche Programme nennen einen Textcursor ohne Breite
    if (c) {
      const x = c.x + c.w / 2, y = c.y + c.h / 2, hoch = klemme(c.h, 12, 90); if (this.was === 'marke' && this.an) { this.vorab = ''; this.dann = null; this.um = performance.now(); this.mx = x; this.my = y; if (Math.abs(hoch - this.hoch) > 2 && m.werk) m.form('marke', { h: this.hoch = hoch }); return m.wach(); }
      if (!this.raus()) return; this.hoch = hoch; this.was = 'marke'; this.mx = x; this.my = y; return this.tu([{ ...this.flug2(x, y), ende: () => m.form('marke', { h: hoch }) }, { dauer: .2 }]);
    }
    const f = this.kasten(feld); if (f && this.was === 'rahmen' && this.vorab === 'schreibt') { this.vorab = ''; this.dann = null; return; } if (f && this.was !== 'marke' && this.passtAufs(f.w, f.h) && this.raus()) return this.rahme(f, 3, 8);
  }
  getippt() { if (this.was === 'marke' || this.was === 'rahmen') this.bald(.45, () => this.fertig()); }

  // -- Genau das hier --
  rahme(f, luft = 7, r = 11) {  // das Versprechen gilt, sobald sie ganz darum liegt
    const m = this.morph, h = this.heim, x = f.x + f.w / 2, y = f.y + f.h / 2, form = () => m.form('rahmen', { b: f.w + 2 * luft, h: f.h + 2 * luft, r }), nah = h.zustand === 'dort' && m.werk; this.was = 'rahmen'; this.feld = f; let a;
    return this.tu(nah ? [{ dauer: .34, los: () => { a = [h.x, h.y]; m.feg = 0; form(); }, bild: u => { const s = 1 - (1 - u) ** 3; h.setze(a[0] + (x - a[0]) * s, a[1] + (y - a[1]) * s); } }] : [this.flug2(x, y), { dauer: .3, los: form, bild: u => { const s = 1 - (1 - u) ** 3; if (!u) a = [h.x, h.y]; h.setze(a[0] + (x - a[0]) * s, a[1] + (y - a[1]) * s); } }]);
  }
  feldVon(m) { const f = m.form, q = f.hin ? kastenVon({ x: f.hin[0], y: f.hin[1], x2: f.hin[2], y2: f.hin[3] }) : ['kreis', 'rahmen'].includes(f.form) ? kastenVon(f) : null; return q && { x: q.left, y: q.top, w: q.width, h: q.height }; }
  meint(m) {  // eine Marke (marken.js). Gibt das Versprechen von rahme, oder null: Dann zeigt sie wie sonst
    if (this.fragend || flug.fort && unterricht || woanders(m)) return null; const f = this.feldVon(m); if (!f || f.w > innerWidth * .8 || f.h > innerHeight * .7 || !this.passtAufs(f.w, f.h)) return null;
    const g = this.vorab === 'meint' && this.laufend && this.feld, da = g && Math.hypot(g.x + g.w / 2 - f.x - f.w / 2, g.y + g.h / 2 - f.y - f.h / 2) < 14 && Math.abs(g.w - f.w) + Math.abs(g.h - f.h) < 40 ? this.laufend : null; if (da) { this.vorab = ''; this.dann = null; this.marke = m; return da; }  // sie liegt schon darum, oder ist auf dem Weg dorthin
    if (!this.raus()) return null; this.marke = m; return this.rahme(f);
  }
  daneben(m) { this.lass(); daneben2(m); }  // und danach zeigt sie mit der Spitze darauf, wie immer
  verrutscht(m) {  // ihr Fenster rollte eben ein Stück
    if (this.was !== 'rahmen' || this.marke !== m || this.schlange || !this.an) return; const f = this.feldVon(m); if (f) this.heim.setze(f.x + f.w / 2, f.y + f.h / 2); this.morph.wach();
  }

  // -- Er liest vor: Sie ist der Lesestab (aurora_stab.js) --
  stabt(x, y) { if (this.fragend || !this.raus()) return null; this.was = 'stab'; return this.tu([this.flug2(x, y)]); }

  // -- Sie nimmt es mit --
  griffe(von) { return { x: von[0] - 27, y: von[1] - 19, w: 54, h: 38 }; }
  traegt(von, nach) {  // er zieht etwas mit der Maus. Wie gross es ist, sagt Windows nicht: Der Rahmen liegt um die Stelle, an der er es hält
    const f = this.griffe(von), da = this.vorab === 'traegt' && this.laufend; if (da) { this.vorab = ''; this.dann = null; } else if (!this.raus()) return; (da || this.rahme(f, 0, 9)).then(ok => ok && this.an && (this.was = 'rahmen', super.traegt(f, { x: nach[0], y: nach[1] }, () => {}).then(gut => { if (gut) this.bald(.12, () => this.fertig()); })));
  }
  nimm(k, wohin) {  // seine Tafel gleitet, und niemand wartet: Sie holt sie unterwegs ein und setzt sie mit ab
    const q = ['l', 'o', 'r', 'u'].map(n => +k.dataset[n]), weit = Math.max(Math.abs(wohin.l - q[0]), Math.abs(wohin.o - q[1])); if (this.fragend || weit < 40 || eilig || performance.now() - this.holt < 100 || unterricht && this.flug.fort || !this.passtAufs(wohin.r - wohin.l, wohin.u - wohin.o) || !this.raus()) return;
    const h = this.heim, m = this.morph; let a, mass = ''; const dort = () => { const r = k.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, b: r.width, h: r.height }; }, um = d => { const n = [d.b, d.h].map(Math.round).join(); if (n !== mass) { mass = n; m.form('rahmen', { b: d.b + 10, h: d.h + 10, r: 24 }); } };
    this.was = 'rahmen'; this.holt = performance.now(); this.tu([{ dauer: .42, los: () => { a = [h.x, h.y]; h.flug = null; h.nest = 1; h.hals = 0; m.gross = 1; m.flow(0, 0); h.geh('dort'); m.f.denk.x *= .3; um(dort()); }, bild: u => { const d = dort(), w = Math.min(1, u / .7), s = w * w * (3 - 2 * w); h.setze(a[0] + (d.x - a[0]) * s, a[1] + (d.y - a[1]) * s); um(d); } },  // dachte sie eben, wird sie rasch zum Rahmen: Die Tafel gleitet nur kurz
      { dauer: .42, los: () => m.stoss(.5), bild: () => { const d = dort(); um(d); h.setze(d.x, d.y); } }]).then(ok => { if (ok) this.bald(.05); });
  }

  // -- Er fragt: Sie ist der Rand der Karte --
  ort() { const q = getComputedStyle(karte).translate.split(' ').map(parseFloat); return { x: karte.offsetLeft + (q[0] || 0) + karte.offsetWidth / 2, y: karte.offsetTop + (q[1] || 0) + karte.offsetHeight / 2, b: karte.offsetWidth, h: karte.offsetHeight }; }
  rand(k) { const n = [k.b, k.h].join(); if (n !== this.mass) { const f = this.morph.f; this.mass = n; this.morph.form('karte', { b: k.b + 2.2, h: k.h + 2.2, r: 18.5 }); for (const q of ['b', 'h', 'r']) { f[q].w = 24; f[q].d = .9; } } }  // knapp ausserhalb: Die Karte selbst liegt über ihr
  istKarte() { return karte.classList.contains('da') && !karte.classList.contains('zaehlt') && !karteEgal && !abstand && !this.redet && !['listening', 'thinking', 'speaking'].includes(zustand); }  // läuft eine Uhr ab, fragt er nichts, und deren Rand gehört der Uhr. redet: Er sagt die Frage gleich noch
  frage() {  // sobald sie daheim ist. Der Inhalt blendet ein, ohne auf sie zu warten (.ausihr in figuren.css): Fiele ihre Zeichnung aus, stünde die Karte trotzdem da. neu: Die Karte kam eben erst
    const neu = this.neu, soll = this.istKarte(); this.neu = false; if (this.fragend) return soll ? undefined : this.antwort(); if (!soll) return; const h = this.heim, m = this.morph, fern = this.an && h.zustand !== 'daheim'; if (!fern && (this.an || h.zustand !== 'daheim' || !this.kann())) return this.an ? this.geh() : undefined; const k = this.ort(); if (!this.passtAufs(k.b, k.h)) return fern ? this.geh() : undefined; if (!this.raus() && !fern) return;
    this.fragend = true; this.heimweg = false; this.mass = ''; this.was = 'karte'; if (neu && !fern) karte.classList.add('ausihr'); const [x, y] = [h.x, h.y]; h.geh('dort'); h.wart = -1; h.nest = +fern; if (fern) { h.flug = null; h.hals = m.feg = 0; m.gross = 1; m.flow(0, 0); }  // ist sie noch unterwegs, geht sie von dort zur Karte, ohne Umweg über daheim. Die Karte steht derweil schon da
    this.tu([{ dauer: .42, los: () => this.rand(k), bild: u => { const s = 1 - (1 - u) ** 3.2, z = this.ort(); h.nest = Math.max(h.nest, sanft2(.12, .5, u)); h.hals = fern ? 0 : 1 - sanft2(.1, .5, u); h.setze(x + (z.x - x) * s, y + (z.y - y) * s); this.rand(z); }, ende: () => { h.nest = 1; h.hals = 0; } }]).then(() => { if (!this.fragend) return; karte.classList.add('ihrrand'); kanteNeu(); });
  }
  folgt() { if (!this.fragend || this.schlange) return; const k = this.ort(); this.rand(k); this.heim.setze(k.x, k.y); this.morph.wach(); }  // die Karte rückt, oder ihr Text ist jetzt länger
  antwort() {  // sie ist beantwortet oder weg, oder er tut eben etwas anderes: Dann steht sie wieder darunter
    if (!this.fragend) return; const h = this.heim, m = this.morph, a = [h.x, h.y], [x, y] = h.ort(); this.fragend = false; this.was = ''; karte.classList.remove('ausihr', 'ihrrand');
    this.tu([{ dauer: .4, los: () => m.form(''), bild: u => { const s = u < .5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2; h.nest = 1 - sanft2(.55, .95, u); h.hals = sanft2(.4, .8, u); h.setze(a[0] + (x - a[0]) * s, a[1] + (y - a[1]) * s); }, ende: () => { h.nest = h.hals = 0; h.setze(x, y); h.geh('daheim'); h.male(); m.stoss(.6); } }]);
  }
}
const sanft2 = (a, b, x) => { const u = klemme((x - a) / (b - a), 0, 1); return u * u * (3 - 2 * u); };

// Was sie nur sagt, solange es geschieht (dirigent/taetig.py): {was: 'liest', an, feld, gut}, {was: 'schreibt', an, ort oder feld}, {was: 'gleich', an, wie, ort oder feld}. zug mit traegt: Er zieht ein Ding, keinen Strich und keine Markierung
Object.assign(tu, {
  taetig: d => {
    if (!flug) return; const t = flug.tat; if (d.was === 'liest') { if (d.an) t.lies(d.feld); else t.gelesenIst(!!d.gut); } else if (d.was === 'schreibt') { if (d.an) t.tippt(d.ort, d.feld); else t.getippt(); } else if (d.was === 'traegt' && !d.an && t.was === 'rahmen') t.geh(); else if (d.was === 'gleich') t.gleich(d);
  },
});
{
  const vor = { zug: tu.zug, arbeit: tu.arbeit, karte: tu.karte, karte_weg: tu.karte_weg, wo: tu.wo }, zustandVor = setzeZustand, kanteVor = waehleKante, stelleVor = stelle, gleitetVor = tafelGleitet;
  tu.zug = d => { vor.zug(d); if (flug && d.traegt) flug.tat.traegt(seite(d.x, d.y), seite(d.x2, d.y2)); };
  tu.arbeit = d => { vor.arbeit(d); if (flug && !d.an && ['linie', 'marke'].includes(flug.tat.was)) flug.tat.geh(); };  // der Auftrag ist zu Ende
  const bald = () => { if (flug) queueMicrotask(() => { if (flug) flug.tat.frage(); }); };  // erst wenn auch figuren.js und bedienung.js fertig sind: Dann steht fest, wie gross die Karte ist
  tu.karte = d => { const neu = !karte.classList.contains('da'); vor.karte(d); if (flug) Object.assign(flug.tat, { neu, redet: !!d.spricht }); bald(); };
  tu.wo = d => { vor.wo(d); if (flug && abstand) flug.tat.geh(); bald(); };  // was auch immer sie gerade ist: heim. Geht das Add-on, und die Karte steht noch da, ist sie wieder deren Rand
  tu.karte_weg = d => { if (flug) flug.tat.antwort(); vor.karte_weg(d); };
  setzeZustand = z => { zustandVor(z); if (!flug) return; flug.leib(); flug.tat.redet = false; if (['listening', 'confirm', 'error', 'stopped'].includes(z)) flug.tat.geh(); bald(); };  // jetzt geht das vor. Ist sie die Karte, sagt frage, ob sie es bleibt
  waehleKante = w => { if (flug) flug.tat.aus(); kanteVor(w); };  // sie geht weg
  stelle = (k, p) => { stelleVor(k, p); if (k === karte && flug) flug.tat.folgt(); };
  tafelGleitet = (k, wohin, ...mehr) => { if (flug) flug.tat.nimm(k, wohin); return gleitetVor(k, wohin, ...mehr); };
}
