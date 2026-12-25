// Räumliche Modelle auf der Tafel: ein paar Grundkörper werden zu einem Triebwerk, einer Zelle oder einem Molekül. Gezeichnet wird wie auf
// einer technischen Zeichnung, mit klaren Kanten und weichem Licht. Aufgeschnitten sieht man das Innere, zerlegt liegt jedes Teil für sich.
// Welche Körper es gibt, prüft dirigent/tafel.py. Eigene Netze und eigene Shader, keine Bibliothek. Nach dem Aufbau schwingt das Modell
// eine Weile hin und her und bleibt dann stehen: Dann rechnet hier nichts mehr. Soll es laufen, sagt dirigent/bewegung.py je Teil, wie es sich
// bewegt; die Netze bleiben dabei, wie sie sind, nur ihre Lage ändert sich. Diese Datei steht nach tafel.js im selben Modul.
const V = {
  dazu: (a, b, s = 1) => [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s], weg: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], mal: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  punkt: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], kreuz: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], lang: a => Math.hypot(...a),
  eins: a => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  quer: a => { const h = Math.abs(a[1]) < .9 ? [0, 1, 0] : [1, 0, 0], x = V.eins(V.kreuz(h, a)); return [x, V.kreuz(a, x)]; },
  drehe: (p, um, w) => { const c = Math.cos(w), s = Math.sin(w), k = V.kreuz(um, p), d = V.punkt(um, p) * (1 - c); return [p[0] * c + k[0] * s + um[0] * d, p[1] * c + k[1] * s + um[1] * d, p[2] * c + k[2] * s + um[2] * d]; },
};
// Eine Lage: erst gedreht (R, Zeilen), dann verschoben (v). null: wie gezeichnet
const EINS3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], hin3 = (L, p) => L ? [V.punkt(L.R[0], p) + L.v[0], V.punkt(L.R[1], p) + L.v[1], V.punkt(L.R[2], p) + L.v[2]] : p;
const dreh3 = ([x, y, z], w) => { const c = Math.cos(w), s = Math.sin(w), d = 1 - c; return [[c + x * x * d, x * y * d - z * s, x * z * d + y * s], [y * x * d + z * s, c + y * y * d, y * z * d - x * s], [z * x * d - y * s, z * y * d + x * s, c + z * z * d]]; };
const um3 = ([p, u], w) => { const R = dreh3(u, w); return { R, v: V.weg(p, [V.punkt(R[0], p), V.punkt(R[1], p), V.punkt(R[2], p)]) }; };
const dann3 = (L, M) => !L ? M : !M ? L : { R: M.R.map(z => [0, 1, 2].map(k => z[0] * L.R[0][k] + z[1] * L.R[1][k] + z[2] * L.R[2][k])), v: hin3(M, L.v) };  // erst L, dann M
class Netz {  // Ecken mit Normalen nach aussen; die Dreiecke richten sich nach ihnen (der Schnitt zählt Vorder- und Rückseiten)
  constructor() { this.p = []; this.n = []; this.i = []; }
  ecke(p, n) { this.p.push(p); this.n.push(n); return this.p.length - 1; }
  dreieck(a, b, c) {
    const [p, q, r] = [this.p[a], this.p[b], this.p[c]], k = V.kreuz(V.weg(q, p), V.weg(r, p)); if (V.lang(k) < 1e-12) return;
    this.i.push(...(V.punkt(k, V.dazu(V.dazu(this.n[a], this.n[b]), this.n[c])) < 0 ? [a, c, b] : [a, b, c]));
  }
  viereck(a, b, c, d) { this.dreieck(a, b, c); this.dreieck(a, c, d); }
  flaeche(punkte, n) { const e = punkte.map(p => this.ecke(p, n)); for (let i = 1; i < e.length - 1; i++) this.dreieck(e[0], e[i], e[i + 1]); }
}
const KOERPER = {
  dreh(m, a, b, profil, rund = 56) {  // Drehkörper: profil ist ein Zug [Weg auf der Achse, Radius], aussen entlang und innen zurück
    const u = V.eins(V.weg(b, a)), [x, y] = V.quer(u), z = profil.filter((q, i) => !i || Math.hypot(q[0] - profil[i - 1][0], q[1] - profil[i - 1][1]) > 1e-9);
    const norm = z.slice(1).map((q, i) => { const dt = q[0] - z[i][0], dr = q[1] - z[i][1], l = Math.hypot(dt, dr); return [-dr / l, dt / l]; }), glatt = (p, q) => q && p[0] * q[0] + p[1] * q[1] > .78, zu = Math.hypot(z[0][0] - z.at(-1)[0], z[0][1] - z.at(-1)[1]) < 1e-9;
    const misch = (p, q) => { if (!glatt(p, q)) return p; const s = [p[0] + q[0], p[1] + q[1]], l = Math.hypot(...s); return [s[0] / l, s[1] / l]; };
    norm.forEach((n, i) => {
      const enden = [[z[i], misch(n, norm[i - 1] || (zu && norm.at(-1)))], [z[i + 1], misch(n, norm[i + 1] || (zu && norm[0]))]];
      const ringe = enden.map(([[t, r], [nt, nr]]) => Array.from({ length: rund + 1 }, (_, j) => { const w = j / rund * Math.PI * 2, rad = V.dazu(V.mal(x, Math.cos(w)), y, Math.sin(w)); return m.ecke(V.dazu(V.dazu(a, u, t), rad, r), V.dazu(V.mal(u, nt), rad, nr)); }));
      for (let j = 0; j < rund; j++) m.viereck(ringe[0][j], ringe[0][j + 1], ringe[1][j + 1], ringe[1][j]);
    });
  },
  quader(m, t) {
    const [a, b] = t.punkte, l = a.map((v, i) => Math.min(v, b[i])), h = a.map((v, i) => Math.max(v, b[i]));
    for (let k = 0; k < 3; k++) for (const s of [0, 1]) { const n = [0, 0, 0], u = (k + 1) % 3, v = (k + 2) % 3; n[k] = s ? 1 : -1; m.flaeche([[0, 0], [1, 0], [1, 1], [0, 1]].map(([p, q]) => { const e = []; e[k] = s ? h[k] : l[k]; e[u] = p ? h[u] : l[u]; e[v] = q ? h[v] : l[v]; return e; }), n); }
  },
  kugel(m, t) {  // mit einem Punkt auf der Achse und r2 (halbe Länge dort) ein Ellipsoid, etwa eine Linse
    const [a, b] = t.punkte, u = b && V.lang(V.weg(b, a)) > 1e-9 ? V.eins(V.weg(b, a)) : [0, 1, 0], r = t.r, h = b && t.r2 || r; KOERPER.dreh(m, V.dazu(a, u, -h), V.dazu(a, u, h), Array.from({ length: 29 }, (_, i) => [h - h * Math.cos(i / 28 * Math.PI), r * Math.sin(i / 28 * Math.PI)]), 48);
  },
  zylinder(m, t) { const [a, b] = t.punkte, l = V.lang(V.weg(b, a)), r2 = t.r2 ?? t.r, i = Math.min(t.innen || 0, t.r * .98), i2 = Math.min(t.innen || 0, r2 * .98); KOERPER.dreh(m, a, b, [[0, i], [0, t.r], [l, r2], [l, i2], ...(i ? [[0, i]] : [])]); },
  drehkoerper(m, t) {  // profil in Anteilen der Achse; innen: überall gleich dicke Wand
    const [a, b] = t.punkte, l = V.lang(V.weg(b, a)), aussen = t.profil.map(([s, r]) => [s * l, r]), d = t.dicke;
    KOERPER.dreh(m, a, b, d ? [...aussen, ...aussen.map(([s, r]) => [s, Math.max(r - d, 0)]).reverse(), aussen[0]] : [[aussen[0][0], 0], ...aussen, [aussen.at(-1)[0], 0]]);
  },
  ring(m, t) { const [a, b = V.dazu(a, [0, 0, 1])] = t.punkte, u = V.eins(V.weg(b, a)), r2 = t.r2 || t.r * .15; KOERPER.dreh(m, V.dazu(a, u, -r2), V.dazu(a, u, r2), Array.from({ length: 21 }, (_, i) => [r2 - r2 * Math.cos(i / 10 * Math.PI), t.r + r2 * Math.sin(i / 10 * Math.PI)]), 64); },
  platte(m, t) {  // ebenes Vieleck mit Dicke
    const p = t.punkte.filter((q, i, l) => V.lang(V.weg(q, l[(i + 1) % l.length])) > 1e-9), n = V.eins(p.reduce((s, q, i) => V.dazu(s, V.kreuz(q, p[(i + 1) % p.length])), [0, 0, 0])), [x, y] = V.quer(n), eben = p.map(q => [V.punkt(q, x), V.punkt(q, y)]), h = t.dicke / 2;
    const fl = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]), dreiecke = [], rest = p.map((_, i) => i);  // Ohren abschneiden
    for (let wache = 0; rest.length > 2 && wache < 400; wache++) {
      const i = rest.findIndex((v, k) => { const a = rest.at(k - 1), b = rest[(k + 1) % rest.length]; return fl(eben[a], eben[v], eben[b]) > 1e-12 && !rest.some(q => q !== a && q !== v && q !== b && fl(eben[a], eben[v], eben[q]) >= 0 && fl(eben[v], eben[b], eben[q]) >= 0 && fl(eben[b], eben[a], eben[q]) >= 0); }), k = i < 0 ? 0 : i;
      dreiecke.push([rest.at(k - 1), rest[k], rest[(k + 1) % rest.length]]); rest.splice(k, 1);
    }
    for (const s of [1, -1]) { const nn = V.mal(n, s), e = p.map(q => m.ecke(V.dazu(q, n, s * h), nn)); for (const d of dreiecke) m.dreieck(...d.map(i => e[i])); }
    p.forEach((q, i) => { const w = p[(i + 1) % p.length]; m.flaeche([V.dazu(q, n, -h), V.dazu(w, n, -h), V.dazu(w, n, h), V.dazu(q, n, h)], V.eins(V.kreuz(V.weg(w, q), n))); });
  },
  schlauch(m, weg, radius, rund = 16) {  // ein Kreis fährt einen Weg entlang, ohne sich zu verdrehen; radius(i) darf sich ändern
    const roh = weg.map((_, i) => V.weg(weg[Math.min(i + 1, weg.length - 1)], weg[Math.max(i - 1, 0)])), ringe = []; let u0 = V.eins(roh.find(r => V.lang(r) > 1e-9) || [1, 0, 0]);
    let l = 0; const s = m.s ??= [];  // so weit ist es von seinem Anfang: Daran wandern die Marken entlang, wenn etwas fliesst
    const richtung = roh.map(r => u0 = V.lang(r) > 1e-9 ? V.eins(r) : u0); let [x, y] = V.quer(richtung[0]);  // geht es genau denselben Weg zurück, gilt die bisherige Richtung
    weg.forEach((p, i) => {
      const u = richtung[i], q = V.dazu(x, u, -V.punkt(x, u)); if (V.lang(q) > .05) { x = V.eins(q); y = V.kreuz(u, x); } else { y = V.eins(V.dazu(y, u, -V.punkt(y, u))); x = V.kreuz(y, u); }  // biegt der Weg genau in x hinein, führt y den Kreis weiter: Sonst bliebe von ihm nur ein Punkt
      l += i ? V.lang(V.weg(p, weg[i - 1])) : 0; ringe.push(Array.from({ length: rund + 1 }, (_, j) => { const w = j / rund * Math.PI * 2, r = V.dazu(V.mal(x, Math.cos(w)), y, Math.sin(w)), e = m.ecke(V.dazu(p, r, radius), r); s[e] = l; return e; })); });
    for (let i = 1; i < ringe.length; i++) for (let j = 0; j < rund; j++) m.viereck(ringe[i - 1][j], ringe[i - 1][j + 1], ringe[i][j + 1], ringe[i][j]);
    for (const [i, r] of [[0, -1], [weg.length - 1, 1]]) { const ab = m.p.length; m.flaeche(ringe[i].slice(0, -1).map(e => m.p[e]), V.mal(richtung[i], r)); for (let e = ab; e < m.p.length; e++) s[e] = i ? l : 0; }
  },
  rohr(m, t) {  // durch alle Punkte, geschwungen
    const p = t.punkte, weg = p.length < 3 ? p : p.slice(1).flatMap((_, i) => { const [a, b, c, d] = [p[i - 1] || p[i], p[i], p[i + 1], p[i + 2] || p[i + 1]]; return Array.from({ length: 12 }, (_, k) => { const s = k / 12; return [0, 1, 2].map(j => .5 * (2 * b[j] + (c[j] - a[j]) * s + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * s * s + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * s ** 3)); }); }).concat([p.at(-1)]);
    KOERPER.schlauch(m, weg, t.r);
  },
  feder(m, t) { const [a, b] = t.punkte, u = V.eins(V.weg(b, a)), l = V.lang(V.weg(b, a)), [x, y] = V.quer(u), n = Math.round(t.anzahl * 20), w0 = (t.winkel || 0) * Math.PI / 180; KOERPER.schlauch(m, Array.from({ length: n + 1 }, (_, i) => { const w = w0 + i / 20 * Math.PI * 2; return V.dazu(V.dazu(V.dazu(a, u, l * i / n), x, t.r * Math.cos(w)), y, t.r * Math.sin(w)); }), t.r2 || t.r * .12, 10); },
  schaufeln(m, t) {  // Kranz aus verwundenen Blättern von r bis r2, so tief wie die Achse lang ist
    const [a, b] = t.punkte, u = V.eins(V.weg(b, a)), l = V.lang(V.weg(b, a)), mitte = V.dazu(a, u, l / 2), [x, y] = V.quer(u), n = t.anzahl, d = Math.min(l * .16, t.r2 * 1.2 / n), dreh = (t.winkel ?? 30) * Math.PI / 180;
    for (let k = 0; k < n; k++) {
      const w = k / n * Math.PI * 2, rad = V.dazu(V.mal(x, Math.cos(w)), y, Math.sin(w)), tan = V.kreuz(u, rad), st = [];
      for (let i = 0; i <= 5; i++) { const s = i / 5, ww = dreh * (.6 + .8 * s), lang = V.dazu(V.mal(u, Math.cos(ww)), tan, Math.sin(ww)), quer = V.kreuz(rad, lang), o = V.dazu(mitte, rad, t.r + (t.r2 - t.r) * s), hb = l / 2 / Math.max(Math.cos(dreh), .5) * (.8 + .2 * Math.sin(s * Math.PI)); st.push({ e: [[-hb, -d / 2], [hb, -d / 2], [hb, d / 2], [-hb, d / 2]].map(([p, q]) => V.dazu(V.dazu(o, lang, p), quer, q)), lang, quer }); }
      for (let i = 0; i < 5; i++) for (let j = 0; j < 4; j++) { const [p, q] = [st[i], st[i + 1]], nn = s => [V.mal(s.quer, -1), s.lang, s.quer, V.mal(s.lang, -1)][j], e = [m.ecke(p.e[j], nn(p)), m.ecke(p.e[(j + 1) % 4], nn(p)), m.ecke(q.e[(j + 1) % 4], nn(q)), m.ecke(q.e[j], nn(q))]; m.viereck(...e); }
      m.flaeche(st[0].e, V.mal(rad, -1)); m.flaeche(st[5].e, rad);
    }
  },
  zahnrad(m, t) {  // r ist der Teilkreis; r2 grösser als r: ein Hohlrad, dessen Zähne nach innen stehen
    const [a, b] = t.punkte, u = V.eins(V.weg(b, a)), [x, y] = V.quer(u), n = t.anzahl, modul = 2 * t.r / n, hohl = t.r2 > t.r, rand = Math.max(t.r2, t.r + 1.2 * modul), w0 = (t.winkel || 0) * Math.PI / 180, zahn = hohl ? -1 : 1, aussen = [], innen = [];
    for (let k = 0; k < n; k++) for (const [s, h] of [[.0, -1.1], [.14, -1.1], [.27, -1.1], [.38, .95], [.62, .95], [.73, -1.1], [.86, -1.1]]) { const w = w0 + (k + s) / n * Math.PI * 2, z = [w, t.r + zahn * h * modul], glatt = [w, hohl ? rand : Math.min(t.innen || 0, t.r - 1.3 * modul)]; aussen.push(hohl ? glatt : z); innen.push(hohl ? z : glatt); }
    const ort = ([w, r], e) => V.dazu(V.dazu(e, x, r * Math.cos(w)), y, r * Math.sin(w));
    aussen.forEach((p, i) => {
      const q = aussen[(i + 1) % aussen.length], pi = innen[i], qi = innen[(i + 1) % innen.length];
      for (const [e, s] of [[a, -1], [b, 1]]) m.flaeche([ort(p, e), ort(q, e), ort(qi, e), ort(pi, e)], V.mal(u, s));
      for (const [v, w, s] of [[p, q, 1], [pi, qi, -1]]) if (v[1] > 1e-9) m.flaeche([ort(v, a), ort(w, a), ort(w, b), ort(v, b)], V.mal(V.eins(V.kreuz(V.weg(ort(w, a), ort(v, a)), u)), s));
    });
  },
  // Eine Fläche über einer Ebene (gelaende.py): Ringe um die Mitte, ihre Höhen in Anteilen des Kastens, -1 heisst, dort gibt es sie nicht. Sie ist so dünn wie eine Schale und ringsum zu:
  // So lässt sie sich auch aufschneiden
  flaeche(m, t) {
    const [a, b] = t.punkte, H = t.hoehen, S = 96, R = (H.length - 1) / S, mx = (a[0] + b[0]) / 2, mz = (a[2] + b[2]) / 2, hx = (b[0] - a[0]) / 2, hz = (b[2] - a[2]) / 2, hub = (b[1] - a[1]) / 1e4, nr = (r, s) => r ? 1 + (r - 1) * S + (s + S) % S : 0;
    const rand = Array.from({ length: S }, (_, s) => { const w = s / S * Math.PI * 2, c = Math.cos(w), d = Math.sin(w), q = (Math.abs(c) ** t.rund + Math.abs(d) ** t.rund) ** (-1 / t.rund) / R; return [q * c * hx, -q * d * hz]; });
    const P = H.map((h, i) => { const r = Math.ceil(i / S), [x, z] = i ? rand[(i - 1) % S] : [0, 0]; return h < 0 ? null : [mx + r * x, a[1] + h * hub, mz + r * z]; });
    const nah = (i, r, s) => r > R ? P[i] : P[nr(r, s)] || P[i], oben = P.map((p, i) => {
      if (!p) return -1; const r = Math.ceil(i / S), s = (i - 1) % S, n = V.kreuz(...(i ? [V.weg(nah(i, r + 1, s), nah(i, r - 1, s)), V.weg(nah(i, r, s + 1), nah(i, r, s - 1))] : [V.weg(nah(0, 1, 0), nah(0, 1, S / 2)), V.weg(nah(0, 1, S / 4), nah(0, 1, 3 * S / 4))]));
      return m.ecke(p, V.lang(n) < 1e-12 ? [0, 1, 0] : V.mal(V.eins(n), n[1] < 0 ? -1 : 1)); });
    const unten = P.map((p, i) => p ? m.ecke([p[0], p[1] - t.dicke, p[2]], V.mal(m.n[oben[i]], -1)) : -1), kanten = new Map();
    for (let r = 0; r < R; r++) for (let s = 0; s < S; s++) {
      const e = r ? [nr(r, s), nr(r, s + 1), nr(r + 1, s + 1), nr(r + 1, s)] : [0, nr(1, s), nr(1, s + 1)]; if (e.some(i => !P[i])) continue;
      for (const l of [oben, unten]) { m.dreieck(l[e[0]], l[e[1]], l[e[2]]); if (e[3] !== undefined) m.dreieck(l[e[0]], l[e[2]], l[e[3]]); }
      e.forEach((i, k) => { const j = e[(k + 1) % e.length], w = i < j ? i + '_' + j : j + '_' + i; if (kanten.has(w)) kanten.delete(w); else kanten.set(w, [i, j, e]); });
    }
    for (const [i, j, e] of kanten.values()) {  // der Rand, auch um ein Loch herum
      const p = P[i], q = P[j], innen = V.mal(e.reduce((s, k) => V.dazu(s, P[k]), [0, 0, 0]), 1 / e.length), n = V.eins([q[2] - p[2], 0, p[0] - q[0]]), tief = [0, -t.dicke, 0];
      m.flaeche([p, q, V.dazu(q, tief), V.dazu(p, tief)], V.punkt(n, V.weg(p, innen)) < 0 ? V.mal(n, -1) : n);
    }
  },
  linie(m, t) { if (t.eben) KOERPER.spur(m, t); else KOERPER.schlauch(m, t.punkte, t.r, 8); },
  spur(m, t, je = 8) {  // ein Weg auf einer Fläche mit einem Punkt an jeder Stelle, die Claude nannte; der Reihe nach, damit er sich zeichnen lässt
    const p = t.punkte, g = 2.2 * t.r, kugel = i => KOERPER.dreh(m, V.dazu(p[i], [0, 1, 0], -.6 * g), V.dazu(p[i], [0, 1, 0], 1.4 * g), Array.from({ length: 9 }, (_, k) => [g * (1 - Math.cos(k / 8 * Math.PI)), g * Math.sin(k / 8 * Math.PI)]), 14);
    KOERPER.schlauch(m, p, t.r * .8, 8); const lang = p.length - 1, rohr = m.i, s = m.s, ringe = lang * 48, viele = lang / je > 40 ? 2 : 1; m.i = []; let ab = 0;
    for (let i = 0; i <= lang; i += je) { m.i.push(...rohr.slice(ab, ab = Math.min(i / je * je * 48, ringe))); if (!(i / je % viele) || i === lang) { const e = m.p.length; kugel(i); for (let k = e; k < m.p.length; k++) s[k] = s[Math.min(i * 9, e - 1)]; } }
    m.i.push(...rohr.slice(ab));
  },
  pfeil(m, t) {
    const p = t.punkte, b = p.at(-1); let n = p.length - 2; if (t.eben) while (n > 0 && V.lang(V.weg(b, p[n])) < t.r * 9) n--;  // auf einer Fläche besteht er aus vielen kurzen Stücken: Die Spitze ist länger als das letzte
    const a = p[n], u = V.eins(V.weg(b, a)), k = Math.min(t.r * 9, V.lang(V.weg(b, a)) * (t.eben ? .95 : .5)); KOERPER.schlauch(m, [...p.slice(0, n + 1), V.dazu(b, u, -k * .9)], t.r, 8); KOERPER.dreh(m, V.dazu(b, u, -k), b, [[0, 0], [0, t.r * 3.4], [k, 0]], 20);
  },
  punkt(m, t) { KOERPER.dreh(m, V.dazu(t.punkte[0], [0, 1, 0], -t.r), V.dazu(t.punkte[0], [0, 1, 0], t.r), Array.from({ length: 13 }, (_, i) => [t.r * (1 - Math.cos(i / 12 * Math.PI)), t.r * Math.sin(i / 12 * Math.PI)]), 24); },
};
function geeicht(teile) {  // sehr grosse und sehr kleine Modelle auf eine Grösse, mit der die Grafikkarte rechnen kann (halbe Genauigkeit endet bei 65504); gezeichnet sieht es gleich aus
  const ecken = teile.flatMap(t => [...t.punkte, ...(t.schritt ? t.punkte.map(p => V.dazu(p, t.schritt, t.mal - 1)) : [])]), dick = Math.max(0, ...teile.flatMap(t => [t.r || 0, t.r2 || 0, ...(t.profil || []).map(p => p[1])]));
  const l = [0, 1, 2].map(k => Math.min(...ecken.map(p => p[k]))), h = [0, 1, 2].map(k => Math.max(...ecken.map(p => p[k]))), halb = V.lang(V.weg(h, l)) / 2 + dick, mitte = V.mal(V.dazu(l, h), .5); if (!(halb > 1000 || halb < 2 && halb > 0)) return teile;
  const s = 50 / halb, ort = p => V.mal(V.weg(p, mitte), s), aus = teile.map(t => ({ ...t, punkte: t.punkte.map(ort), ...(t.um ? { um: t.um.map(ort) } : {}), ...(t.schritt ? { schritt: V.mal(t.schritt, s) } : {}), ...(t.profil ? { profil: t.profil.map(([a, r]) => [a, r * s]) } : {}), ...(t.linien ? { linien: [t.linien[0] * s, (t.linien[1] - mitte[1]) * s] } : {}), ...(t.zapfen ? { zapfen: t.zapfen.map(z => ({ punkte: z.punkte.map(ort), r: z.r * s })) } : {}), ...Object.fromEntries(['r', 'r2', 'innen', 'dicke'].filter(k => t[k]).map(k => [k, t[k] * s])) }));
  return Object.assign(aus, { ort, s });
}
const netze3 = new Map();  // Wächst ein Modell oder wird ein Teil rot, bleiben die übrigen gleich: Ihre Netze liegen noch da, statt dass jedes Mal ein Bild ausfällt
function netz3(t) {
  const { text, farbe, gewollt, glas, ganz, an, seite, von, nach, gruppe, lauf, tempo, ausdruck, selbst, ...form } = t, k = JSON.stringify(form); let m = netze3.get(k); netze3.delete(k);
  if (!m) { m = koerper(t); const l = m.l = [1e9, 1e9, 1e9], h = m.h = [-1e9, -1e9, -1e9]; for (const p of m.p) for (let i = 0; i < 3; i++) { if (p[i] < l[i]) l[i] = p[i]; if (p[i] > h[i]) h[i] = p[i]; } }
  netze3.set(k, m); if (netze3.size > 90) netze3.delete(netze3.keys().next().value); return m;
}
function koerper(t) {  // ein Teil samt Wiederholungen: mal in schritt nebeneinander oder um eine Achse herum
  const m = new Netz(); KOERPER[t.art](m, t); for (const z of t.zapfen || []) KOERPER.zylinder(m, z);  // die Zapfen einer Kurbelwelle gehören zu ihr
  if (m.s) for (let i = 0, l = 0; i < m.p.length; i++) l = m.s[i] ??= l;  // auch die Spitze eines Pfeils hat eine Weglänge: Zu jeder Ecke gehört eine
  const n = t.mal || 1, p0 = m.p, n0 = m.n, i0 = m.i; if (n < 2) return m;
  const aus = new Netz(), um = t.um && V.eins(V.weg(t.um[1], t.um[0]));
  for (let k = 0; k < n; k++) { const w = k / n * Math.PI * 2, ab = aus.p.length; p0.forEach((p, i) => aus.ecke(um ? V.dazu(V.drehe(V.weg(p, t.um[0]), um, w), t.um[0]) : V.dazu(p, t.schritt, k), um ? V.drehe(n0[i], um, w) : n0[i])); for (const i of i0) aus.i.push(ab + i); if (m.s) aus.s = [...aus.s || [], ...m.s]; }
  return aus;
}

// Zwei Durchgänge: Der erste legt für jeden Bildpunkt Farbe, Richtung, Tiefe und Teilnummer ab, der zweite macht daraus Licht und Kanten.
const KOPF3 = `#version 300 es
precision highp float;`, LAGE3 = `
uniform mat3 uR; uniform vec3 uM, uC, uO, uK; uniform float uS, uTeil, uRang;`, KEIL3 = `
uniform vec3 uD, uZ; uniform int uSchnitt;
vec2 spanne(float q, float d, float q0) { return abs(d) < 1e-6 ? (q > q0 ? vec2(-1e9, 1e9) : vec2(1., -1.)) : d < 0. ? vec2(-1e9, (q0 - q) / d) : vec2((q0 - q) / d, 1e9); }
vec3 keil(vec3 p) { vec2 z = spanne(p.z, uD.z, uZ.z); if (uSchnitt == 1) return vec3(z, 0.); vec2 y = spanne(p.y, uD.y, uZ.y); return vec3(max(z.x, y.x), min(z.y, y.y), y.y < z.y ? 1. : 0.); }`;
// Was die Grafikkarte tun soll: "" wie gewohnt; "schlicht" Wort für Wort die Shader und Aufrufe von v8, die unter Windows liefen (ohne mitlaufende Marken, Aufgeschnittenes steht still);
// "aus" gar nichts, dann steht ein Standbild da. Setzt buehne.py nach einem Absturz
const DREID = '{{DREID}}', SCHLICHT = DREID === 'schlicht';
const MARKE3 = `float marke() {  // was sonst niemand sähe: ein Strich auf der glatten Welle, der sich mitdreht, und Marken, die durchs Rohr wandern, vorne scharf und nach hinten verblassend
  if (uMarke.x < .5) return 0.; if (uMarke.x > 3.5) return 1.; if (uMarke.x > 2.5) { float h = (vQ.y - uMarke.z) / uMarke.y, k = max(fwidth(h), 1e-5); return (1. - smoothstep(k * .7, k * 1.7, abs(fract(h + .5) - .5))) * step(k, .3); }  // Höhenlinien, überall gleich fein
  vec3 r = vQ - uSp; r -= dot(r, uSu) * uSu; float q = dot(r, cross(uSu, uSx)), s = vS / uMarke.y, k = uMarke.x > 1.5 ? fwidth(s) : fwidth(q), f = fract(s - uMarke.z);
  if (uMarke.x > 1.5) return smoothstep(.35, 1. - k, f) * (1. - smoothstep(1. - k, 1., f));
  return dot(r, uSx) <= 0. ? 0. : 1. - smoothstep(uMarke.y - k, uMarke.y + k, abs(q));
}`;
const HELL3 = `  // auf hellem Grund: helle Flächen, dunkle Kanten, und was zurücktritt, wird hell statt dunkel
    innen = mix(c * .62, mix(c, vec3(1.), .52), smoothstep(.02, .85, hell)) + glanz * .25; schraffe = mix(c, vec3(1.), .34 + .4 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.)); farbe = mix(mix(innen, schraffe, deckel), c * .42, kante);
`;
// Der zweite Durchgang. voll: mit den Marken und für beide Gründe; sonst wie in v8, für hellen Grund (hell) eine eigene Fassung
const LICHT3 = (voll, hell) => [`${KOPF3}
in vec2 aQ; void main() { gl_Position = vec4(aQ, 0., 1.); }`, `${KOPF3}
uniform sampler2D uA, uB, uVorn; uniform float uFein, uTief, uGlas${voll ? ', uHell' : ''}; out vec4 aus;
void main() {
  ivec2 o = ivec2(gl_FragCoord.xy), gr = textureSize(uB, 0) - 1; vec4 g = texelFetch(uB, o, 0), vorn = g; ivec2 wo = o; float kante = 0.;
  int e = int(uFein);
  for (int i = 0; i < 8; i++) {
    ivec2 d = ivec2(i == 0 || i == 4 || i == 5 ? -e : i == 1 || i == 6 || i == 7 ? e : 0, i == 2 || i == 4 || i == 6 ? -e : i == 3 || i == 5 || i == 7 ? e : 0); if (i > 3) d = d * 7 / 10;
    ivec2 q = clamp(o + d, ivec2(0), gr); vec4 h = texelFetch(uB, q, 0), k = texelFetch(uB, clamp(o - d, ivec2(0), gr), 0);
    if (abs(h.w - g.w) > .2) kante = 1.;
    else if (g.w > 0.) {
      vec3 n = vec3(g.xy, sqrt(max(0., 1. - dot(g.xy, g.xy)))), m = vec3(h.xy, sqrt(max(0., 1. - dot(h.xy, h.xy)))); kante = max(kante, smoothstep(.12, .4, 1. - dot(n, m)) * .7);
      if (abs(k.w - g.w) < .2) kante = max(kante, smoothstep(.5, 1.2, abs(h.z + k.z - 2. * g.z) * uTief));
    }
    if (h.w > 0. && (vorn.w <= 0. || h.z > vorn.z + .02 / uTief && abs(h.w - g.w) > .2)) { vorn = h; wo = q; }
  }
  if (vorn.w <= 0.) discard;
  if (uGlas > 0.) { vec4 v = texelFetch(uVorn, wo, 0); if (v.w > 0. && v.z > vorn.z) discard; }
  vec4 f = texelFetch(uA, wo, 0); vec3 n = vec3(g.xy, sqrt(max(0., 1. - dot(g.xy, g.xy)))), c = f.rgb; float an = step(.001, g.w), deckel = step(.25, fract(g.w)) * an;${voll ? ' float marke = an * (1. - deckel) * fract(g.w) / .1875 * .85, hebt = step(kante, marke); kante = max(kante, marke);' : ''}
  float hell = pow(dot(n, normalize(vec3(-.45, .7, .6))) * .5 + .5, 1.7), rand = pow(1. - n.z, 2.5), glanz = pow(max(dot(n, normalize(vec3(-.3, .5, 1.1))), 0.), 60.);
  vec3 innen = c * (.13 + .55 * hell + .16 * rand) + glanz * .22, schraffe = c * (.34 + .2 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.));
  ${voll ? 'float bunt = smoothstep(.04, .25, max(c.r, max(c.g, c.b)) - min(c.r, min(c.g, c.b)));  // Graues hat leise Kanten; eine Höhenlinie ist überall heller als die Fläche daneben, auch wo Licht auf sie fällt; was eine Farbe trägt, hat helle\n  ' : ''}vec3 farbe = mix(mix(innen, schraffe, deckel), ${voll ? 'mix(mix(c * .74 + .03, max(c * .74 + .03, innen + .22), hebt), c * 1.02 + .05, bunt)' : 'c * 1.02 + .05'}, kante); float deckt = uGlas > 0. ? max(an * (.10 + .5 * rand + glanz * .4), kante * .8) : max(an, kante);
${voll ? `  if (uHell > .5) {${HELL3}    farbe = mix(farbe, mix(mix(vec3(mix(.66, .985, smoothstep(.02, .85, hell))), vec3(.8 + .08 * smoothstep(.2, .5, abs(fract((gl_FragCoord.x + gl_FragCoord.y) / (uFein * 9.)) - .5) * 2.)), deckel), vec3(.5), kante), 1. - bunt); farbe = mix(farbe, c * mix(.54, .8, step(.17, fract(vorn.w)) * step(fract(vorn.w), .2)), kante * bunt);  // Graues bleibt auch hier leise, und was flach gezeichnet ist (ein Weg, ein Punkt), so hell wie die Striche der Tafel
  }
` : hell ? `${HELL3.slice(HELL3.indexOf('\n') + 1)}` : ''}  farbe = mix(${voll ? 'uHell > .5 ? farbe * .22 + .765 : farbe * .26 + .024' : hell ? 'farbe * .22 + .765' : 'farbe * .26 + vec3(.02, .022, .026)'}, farbe, f.a); aus = vec4(farbe, 1.) * deckt * (uGlas > 0. ? mix(.4, 1., f.a) : 1.);
}`];
const SHADER3 = {
  koerper: [`${KOPF3}${LAGE3}
uniform mat3 uB; uniform vec3 uV; in vec3 aP, aN; in float aS; out vec3 vP, vN, vQ; out float vT, vS;
void main() { vec3 q = uB * aP + uV, v = uR * ((q - uC) * uS + uC + uO - uM); vP = q; vN = uR * (uB * aN); vT = v.z; vQ = aP; vS = aS; gl_Position = vec4(v * uK * vec3(1., 1., -1.), 1.); }`, `${KOPF3}${KEIL3}
uniform vec4 uFarbe, uMarke; uniform vec3 uSp, uSu, uSx; uniform float uTeil; uniform int uZaehlt; in vec3 vP, vN, vQ; in float vT, vS; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
${MARKE3}
void main() {
  float m = marke();  // vor jedem discard: Danach wäre fwidth nicht mehr bestimmt
  if (uSchnitt > 0 && vP.z > uZ.z && (uSchnitt == 1 || vP.y > uZ.y)) discard;
  if (uZaehlt == 1) { vec3 k = keil(vP); if (k.x >= k.y || k.y > 0.) discard; }
  a = uFarbe; b = vec4(normalize(vN).xy, vT, uTeil + m * uMarke.w * .1875);
}`],
  deckel: [`${KOPF3}
in vec2 aQ; out vec2 vQ; void main() { vQ = aQ; gl_Position = vec4(aQ, 0., 1.); }`, `${KOPF3}${LAGE3}${KEIL3}
uniform vec4 uFarbe; in vec2 vQ; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
void main() {
  vec3 m = (transpose(uR) * vec3(vQ / uK.xy, 0.) + uM - uO - uC) / uS + uC, k = keil(m); if (k.x >= k.y) discard;
  float t = (uR * ((m + k.y * uD - uC) * uS + uC + uO - uM)).z; gl_FragDepth = -t * uK.z * .5 + .5 - uRang * 2e-6;
  a = uFarbe; b = vec4((uR * (k.z > .5 ? vec3(0., 1., 0.) : vec3(0., 0., 1.))).xy, t, uTeil + .5);
}`],
  licht: LICHT3(!SCHLICHT, false),
};
if (SCHLICHT) SHADER3.koerper = [`${KOPF3}${LAGE3}
in vec3 aP, aN; out vec3 vP, vN; out float vT;
void main() { vec3 v = uR * ((aP - uC) * uS + uC + uO - uM); vP = aP; vN = uR * aN; vT = v.z; gl_Position = vec4(v * uK * vec3(1., 1., -1.), 1.); }`, `${KOPF3}${KEIL3}
uniform vec4 uFarbe; uniform float uTeil; uniform int uZaehlt; in vec3 vP, vN; in float vT; layout(location = 0) out vec4 a; layout(location = 1) out vec4 b;
void main() {
  if (uSchnitt > 0 && vP.z > uZ.z && (uSchnitt == 1 || vP.y > uZ.y)) discard;
  if (uZaehlt == 1) { vec3 k = keil(vP); if (k.x >= k.y || k.y > 0.) discard; }
  a = uFarbe; b = vec4(normalize(vN).xy, vT, uTeil);
}`];
// Eine einzige Grafikfläche für alle Modelle: Der Browser gibt sonst irgendwann die der Figur auf. maler3 ist undefined, solange die Karte gerade keine hergibt, und nur dann null, wenn sie keine Modelle zeichnen kann.
// "Gerade nicht" gilt nie für immer: Er fragt wieder, jedes Mal doppelt so spät, und sofort, wenn die Figur ihre zurückhat (buehne.js, grafik). Nahm die Karte sie dreimal
// weg, ohne dass sie je eine Minute hielt, ist vielleicht das Modell selbst schuld: Dann wartet er fast zwei Minuten und länger, auch wenn die Figur schon wieder da ist
const NOCHMAL_MS = 400, HOECHSTENS3_MS = 300000, BEWAEHRT3_MS = 60000, GEDULD3 = 3, LANGE3 = 8; let maler3, seit3 = 0, versuch3 = 0, verlust3 = 0, frueh3 = 0, wecker3 = 0;  // GEDULD3: So oft gefragt, und die Modelle zeigen ihr Standbild
const wecke3 = ms => { clearTimeout(wecker3); wecker3 = setTimeout(() => { frueh3 = 0; for (const e of tafel.children) if (e.modell) e.modell.wach(); }, ms); };
const spaeter3 = () => { const ms = Math.min(NOCHMAL_MS * 2 ** versuch3++, HOECHSTENS3_MS); frueh3 = performance.now() + ms; wecke3(ms); maler3 = undefined; return null; };
const verlor3 = () => { if (performance.now() - seit3 > BEWAEHRT3_MS) versuch3 = verlust3 = 0; if (++verlust3 > 2) versuch3 = Math.max(versuch3, LANGE3); return spaeter3(); };
function maler() {
  if (maler3 !== undefined) return maler3; if (DREID === 'aus') return maler3 = null; if (performance.now() < frueh3) return null;
  const c = document.createElement('canvas'), gl = c.getContext('webgl2', { antialias: false, alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true, powerPreference: 'low-power' });
  if (!gl || gl.isContextLost()) return spaeter3(); seit3 = performance.now(); if (!gl.getExtension('EXT_color_buffer_float')) return maler3 = null;
  const bau = ([v, f]) => {
    const p = gl.createProgram(); for (const [art, text] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const s = gl.createShader(art); gl.shaderSource(s, text); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); }
    gl.bindAttribLocation(p, 0, 'aP'); gl.bindAttribLocation(p, 1, 'aN'); if (v.includes('aS')) gl.bindAttribLocation(p, 2, 'aS'); if (v.includes('aQ')) gl.bindAttribLocation(p, 0, 'aQ'); gl.linkProgram(p);
    return { p, u: new Proxy({}, { get: (o, k) => o[k] ??= gl.getUniformLocation(p, k) }) };
  };
  try { maler3 = { c, gl, bau, ...Object.fromEntries(Object.entries(SHADER3).map(([k, s]) => [k, bau(s)])), b: 0, h: 0 }; } catch (e) { if (gl.isContextLost()) return verlor3(); console.warn('Modell ohne Grafikkarte: ' + e); return maler3 = null; }
  const q = gl.createBuffer(); maler3.quad = gl.createVertexArray(); gl.bindVertexArray(maler3.quad); gl.bindBuffer(gl.ARRAY_BUFFER, q); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  globalThis.grafik?.da('modell', c, gl); if (versuch3) wecke3(0);  // sie zeichnet wieder: für alle, die an der Tafel stehen
  c.addEventListener('webglcontextlost', () => { if (maler3 && maler3.c === c) verlor3(); });
  return maler3;
}
function flaeche3(M, b, h) {  // zwei Lagen: Festes und Gläsernes. Sie wächst nur: Stehen zwei Modelle da, bauten sie sonst bei jedem Bild neu
  if (M.b >= b && M.h >= h) return; const { gl } = M; b = Math.max(b, M.b); h = Math.max(h, M.h); M.c.width = M.b = b; M.c.height = M.h = h;
  for (const l of M.lagen || []) { gl.deleteTexture(l.a); gl.deleteTexture(l.b); gl.deleteRenderbuffer(l.t); gl.deleteFramebuffer(l.f); }
  M.lagen = [0, 1].map(() => {
    const f = gl.createFramebuffer(), tex = (art, n) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, art, b, h); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST]]) gl.texParameteri(gl.TEXTURE_2D, k, v); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + n, gl.TEXTURE_2D, t, 0); return t; };
    gl.bindFramebuffer(gl.FRAMEBUFFER, f); const a = tex(gl.RGBA8, 0), bb = tex(gl.RGBA16F, 1), t = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, t); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH24_STENCIL8, b, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.RENDERBUFFER, t);
    gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]); return { f, a, b: bb, t };
  });
}
// Ist ein Modell von der Tafel weg, gibt es seinen Speicher sofort zurück, mit dem letzten gehen auch die grossen Bildflächen
const wache3 = new MutationObserver(l => {
  for (const m of l) for (const e of m.removedNodes) if (e.modell) e.modell.frei();
  if (maler3 && maler3.b > 1 && ![...tafel.children].some(e => e.modell)) { maler3.b = maler3.h = 0; flaeche3(maler3, 1, 1); netze3.clear(); }
});
const FARBE3 = { mint: [.247, .89, .8], gelb: [1, .7, .23], rot: [1, .36, .42], blau: [.49, .74, 1], weiss: [.87, .9, .93], grau: [.62, .635, .65], grund: [.52, .53, .545] }, STRICH3 = new Set(['linie', 'pfeil', 'punkt']);
// Ein Modell ist grau, und eine Farbe sagt, worum es geht: gelb, wenn es sie gibt, sonst die erste. Was sonst noch gefärbt ist, trägt seine Farbe nur als Ton, ausser der Nutzer verlangte sie für dieses Teil (gewollt). Wege und Stellen auf einer Fläche sind mint
const akzent3 = f => f.akzent || (f.teile.some(t => t.farbe === 'gelb') ? 'gelb' : (f.teile.find(t => t.farbe && t.farbe !== 'weiss') || {}).farbe);
const farbe3 = (t, f) => { if (globalThis.document?.documentElement.dataset.tafel === 'klassisch') return FARBE3[t.farbe || f.farbe || 'mint']; const c = t.farbe || f.farbe || (STRICH3.has(t.art) && (t.eben || t.art === 'punkt') ? 'mint' : ''); return !c ? FARBE3[t.art === 'flaeche' ? 'grund' : 'grau'] : t.farbe && !t.gewollt && t.farbe !== akzent3(f) && !STRICH3.has(t.art) ? FARBE3[c].map((v, k) => v * .42 + FARBE3.grau[k] * .58) : FARBE3[c]; };
const mass3 = (o, b, h) => Math.min(b / 2 / o.halb[0], h / 2 / o.halb[1]) * .975;  // so gross passt es in b mal h
const matrix3 = (dreh, neig) => { const [c, s, d, e] = [Math.cos(dreh), Math.sin(dreh), Math.cos(neig), Math.sin(neig)]; return [[c, 0, s], [e * s, d, -e * c], [-d * s, e, d * c]]; };  // Zeilen: rechts, oben, zum Betrachter
class Modell {
  constructor(f) {
    this.f = f; this.schnitt = f.schnitt === 'halb' ? 1 : f.schnitt === 'viertel' ? 2 : 0;
    const mass = geeicht(f.teile); this.echt = mass === f.teile; this.mass = mass; this.phase = {}; this.weite = 1; this.seite = [0, 0, 0]; this.anteil = 0;  // anteil: wie deutlich man die Marken sieht
    this.teile = this.alle = f.teile.map((t, i) => {
      const m = netz3(mass[i]), l = [...m.l], h = [...m.h];
      return { t, m, l, h, nr: i + 1, mitte: V.mal(V.dazu(l, h), .5), weit: V.lang(V.weg(h, l)), farbe: farbe3(t, f), linien: mass[i].linien, spur: !!t.eben && STRICH3.has(t.art) && t.art !== 'punkt', flach: t.art === 'punkt' || !!t.eben && STRICH3.has(t.art), versatz: [0, 0, 0], da: 1, hell: 1, soll: 1, ganz: !this.schnitt || t.ganz || STRICH3.has(t.art) };
    });
    const echt = this.teile.some(t => !t.ganz) ? this.teile.filter(t => !t.ganz) : this.teile, eck = (l, k, g) => Math[g](...l.map(t => t[g === 'min' ? 'l' : 'h'][k]));
    const raum = t => [0, 1, 2].reduce((s, k) => s * (t.h[k] - t.l[k] + 1e-6), 1); [...this.teile].sort((a, b) => raum(b) - raum(a) || a.nr - b.nr).forEach((t, i) => { t.rang = i + 1; });  // wo Schnittflächen ineinanderliegen, gehört die kleinere nach vorn, egal in welcher Reihenfolge Claude die Teile nennt
    this.achse = [0, 1, 2].map(k => (eck(echt, k, 'min') + eck(echt, k, 'max')) / 2);  // hier liegt der Schnitt
    if (f.zerlegt) {  // Die Teile reihen sich entlang der längsten Achse auf. Wird das zu lang, liegen die Hüllen in einer eigenen Reihe über dem, was in ihnen steckt; Pfeile zeigten nur noch ins Leere
      const fest = this.teile.filter(t => !STRICH3.has(t.t.art)); if (fest.length) this.teile = fest;
      const lang = [0, 1, 2].map(k => eck(this.teile, k, 'max') - eck(this.teile, k, 'min')), k = lang.indexOf(Math.max(...lang)), luft = lang[k] * .07, hoch = k === 1 ? 0 : 1, [q, r] = [0, 1, 2].filter(i => i !== k), summe = this.teile.reduce((s, t) => s + t.h[k] - t.l[k] + luft, 0);
      const huelle = t => this.teile.some(v => v !== t && v.l[k] < t.h[k] && v.h[k] > t.l[k] && [q, r].every(i => v.l[i] > t.l[i] + 1e-6 && v.h[i] < t.h[i] - 1e-6));
      let reihen = [this.teile]; if (summe > lang[k] * 1.7) reihen = [this.teile.filter(huelle), this.teile.filter(t => !huelle(t))].filter(l => l.length);
      const dick = reihen.map(l => [Math.min(...l.map(t => t.l[hoch])), Math.max(...l.map(t => t.h[hoch]))]);
      for (const [n, l] of reihen.entries()) {
        const breite = l.reduce((s, t) => s + t.h[k] - t.l[k] + luft, -luft); let ort = this.achse[k] - breite / 2;
        for (const t of [...l].sort((a, b) => a.mitte[k] - b.mitte[k] || a.weit - b.weit)) { t.versatz[k] = ort - t.l[k]; ort += t.h[k] - t.l[k] + luft; if (reihen.length > 1 && !n) t.versatz[hoch] = dick[1][1] - dick[0][0] + luft * 1.5; }
      }
    }
    const l = [0, 1, 2].map(k => Math.min(...this.teile.map(t => t.l[k] + t.versatz[k]))), h = [0, 1, 2].map(k => Math.max(...this.teile.map(t => t.h[k] + t.versatz[k])));
    this.zu = [0, 1, 2].map(k => (eck(this.teile, k, 'min') + eck(this.teile, k, 'max')) / 2);  // die Mitte, wenn es zusammengesetzt ist
    this.mitte = this.wo = V.mal(V.dazu(l, h), .5); this.lupe = 1; this.dreh = f.blick[0] * Math.PI / 180; this.neig = f.blick[1] * Math.PI / 180; this.radius = V.lang(V.weg(h, l)) / 2 || 1;
    const masse3 = lagen => { let x = 1e-6, y = 1e-6; for (const w of lagen) { const R = matrix3(this.dreh + w, this.neig); for (const t of this.teile) for (let i = 0, weiter = 1 + 2 * Math.floor(t.m.p.length / 700); i < t.m.p.length; i += weiter) { const p = V.weg(V.dazu(t.m.p[i], t.versatz), this.mitte); x = Math.max(x, Math.abs(V.punkt(R[0], p))); y = Math.max(y, Math.abs(V.punkt(R[1], p))); } } return [x, y]; };
    this.umfang = () => {
    this.halb = masse3([-SCHWUNG, 0, SCHWUNG]);  // so gross, dass es auch beim Schwingen hineinpasst; am Anfang steht es schräger und darum etwas weiter weg
    const a = masse3([-ANFANG, -ANFANG / 2]); this.fern = Math.min(1, this.halb[0] / a[0], this.halb[1] / a[1]); }; this.umfang();
    this.mittig = () => {  // so weit nach oben oder unten, dass es in der Mitte seines Feldes steht, bei jeder Drehung um die Senkrechte
      const c = Math.cos(this.neig); if (c < .25) return this.umfang(); let l = 1e9, h = -1e9; for (const w of [-SCHWUNG, 0, SCHWUNG]) { const R = matrix3(this.dreh + w, this.neig)[1]; for (const t of this.teile) for (let i = 0, weiter = 1 + 2 * Math.floor(t.m.p.length / 700); i < t.m.p.length; i += weiter) { const v = V.punkt(R, V.weg(V.dazu(t.m.p[i], t.versatz), this.mitte)); l = Math.min(l, v); h = Math.max(h, v); } }
      const hoch = [0, (l + h) / 2 / c, 0]; this.mitte = this.wo = V.dazu(this.mitte, hoch); this.zu = V.dazu(this.zu, hoch); this.umfang(); };
    this.rundumMass = () => { const a = masse3(Array.from({ length: 12 }, (_, i) => i / 6 * Math.PI)); return Math.min(1, this.halb[0] / a[0], this.halb[1] / a[1]); }; this.reihe = [...this.teile].sort((a, b) => b.weit - a.weit);
  }
  // -- Es läuft: Der Plan (bewegung.py) sagt je Teil, worum es sich dreht, wie weit es hin und her fährt, und wem es folgt. phase: wie weit jeder Zug schon ist
  plane(plan) {
    const ort = this.mass.ort || (p => p), s = this.mass.s || 1, achse = a => [ort(a[0]), a[1]]; this.plan = plan && plan.length === this.alle.length && plan.some(p => p) && !(SCHLICHT && this.schnitt) ? plan : null; this.grenzen = {}; this.bildnr = (this.bildnr || 0) + 1;
    this.alle.forEach((t, i) => {
      const p = this.plan && this.plan[i], m = this.mass[i]; if (!p) { t.p = null; return; }
      t.p = { ...p, ...Object.fromEntries(['um', 'bahn', 'strich'].filter(k => p[k]).map(k => [k, achse(p[k])])), ...(p.hin ? { hin: V.mal(p.hin, s) } : {}), ...(p.schub ? { schub: [p.schub[0], p.schub[1], ort(p.schub[2]), ort(p.schub[3])] } : {}), ...(p.stab ? { stab: [p.stab[0], ort(p.stab[1]), p.stab[2], ort(p.stab[3])] } : {}) };
      if (p.je) t.p.je = Array.from({ length: m.mal || 1 }, (_, k) => { if (!m.um) return [V.dazu(t.p.um[0], m.schritt, k), t.p.um[1]]; const L = um3([m.um[0], V.eins(V.weg(m.um[1], m.um[0]))], k / m.mal * Math.PI * 2); return [hin3(L, t.p.um[0]), hin3({ R: L.R, v: [0, 0, 0] }, t.p.um[1])]; });
      if (p.fliesst) { const a = m.punkte[0], u = V.eins(V.weg(m.punkte.at(-1), a)); t.m.s ??= t.m.p.map(q => V.punkt(V.weg(q, a), u)); t.lang = t.m.s.reduce((x, v) => Math.max(x, v), 0) || 1; t.takt = klemme(9 * (m.r || t.weit * .1), this.radius * .1, Math.max(t.lang / 1.3, this.radius * .02)); }
      if (p.strich) t.breit = Math.max(m.r || 0, m.r2 || 0, ...(m.profil || []).map(q => q[1])) * .045;
    });
    return !!this.plan;
  }
  lage(t, k = 0) {
    const p = t.p; if (!p || this.ruhe) return null; if (!p.je && t.frisch === this.bildnr) return t.lage;
    const w = this.phase[p.zug] || 0; let L = null;
    if (p.um) { L = um3(p.je ? p.je[k] : p.um, p.schwingt ? p.schwingt * Math.sin(p.w * w + (p.ab || 0)) : p.w * w + (p.rest || 0)); if (p.bahn) L = dann3(L, um3(p.bahn, p.wb * w)); }
    else if (p.hin) L = { R: EINS3, v: V.mal(p.hin, Math.sin(p.w * w + p.ab) - Math.sin(p.ab)) };
    else if (p.schub) {  // der Kolben: so weit, dass sein Pleuel immer gleich lang bleibt
      const [d, j, a, b] = p.schub, q = V.weg(b, hin3(this.lage(this.alle[j]), a)), lang = V.lang(V.weg(b, a)), m = V.punkt(q, d); L = { R: EINS3, v: V.mal(d, Math.sign(V.punkt(V.weg(b, a), d)) * Math.sqrt(Math.max(0, m * m - V.punkt(q, q) + lang * lang)) - m) };
    } else if (p.stab) {  // der Pleuel: ein Ende geht mit der Kurbel, das andere mit dem Kolben
      const [j, a, i, b] = p.stab, von = hin3(this.lage(this.alle[j]), a), u = V.eins(V.weg(b, a)), v = V.eins(V.weg(hin3(this.lage(this.alle[i]), b), von)), n = V.kreuz(u, v), l = V.lang(n), R = l < 1e-9 ? EINS3 : dreh3(V.mal(n, 1 / l), Math.atan2(l, V.punkt(u, v)));
      L = { R, v: V.weg(von, [V.punkt(R[0], a), V.punkt(R[1], a), V.punkt(R[2], a)]) };
    }
    if (p.mit !== undefined) L = dann3(L, this.lage(this.alle[p.mit])); if (!p.je) { t.frisch = this.bildnr; t.lage = L; } return L;
  }
  bewege(phase) { this.phase = phase; this.bildnr = (this.bildnr || 0) + 1; }
  hoechstens(zug) {  // so weit darf es je Bild höchstens weitergehen: Bei einer halben Zahnteilung und mehr sähe es aus, als liefe es rückwärts
    return this.grenzen[zug] ??= Math.min(.5, ...this.alle.filter(t => t.p && t.p.zug === zug).map(t => t.p.fliesst ? .42 * t.takt / (this.radius * .15 * Math.abs(t.p.fliesst)) : t.p.um ? .42 * Math.PI * 2 / ((t.p.z || 1) * Math.max(Math.abs(t.p.w) * (t.p.schwingt || 1), Math.abs(t.p.wb || 0), 1e-3)) : .5));
  }
  platz() {  // Braucht es beim Laufen mehr Platz (Flügel, die herumkommen, Planeten auf ihrer Bahn)? Wie viel kleiner, und wohin die Mitte rückt
    const R = matrix3(this.dreh, this.neig), da = this.phase, l = [1e9, 1e9], h = [-1e9, -1e9], mit = q => { const p = V.weg(q, this.mitte); for (const k of [0, 1]) { const v = V.punkt(R[k], p); l[k] = Math.min(l[k], v); h[k] = Math.max(h[k], v); } };
    const langsam = t => Math.min(...[t.p.w, t.p.wb].filter(w => w).map(Math.abs), t.p.mit !== undefined ? langsam(this.alle[t.p.mit]) : t.p.schub ? langsam(this.alle[t.p.schub[1]]) : t.p.stab ? langsam(this.alle[t.p.stab[0]]) : 1e9);
    for (const t of this.teile) {
      const faehrt = t.p && !t.p.fliesst, weit = Math.max(1, Math.floor(t.m.p.length / 120)), voll = faehrt ? Math.PI * 2 / langsam(t) : 0, n = faehrt && t.p.je ? t.p.je.length : 1;
      for (let j = 0; j < (faehrt ? 12 : 1); j++) { if (faehrt) this.bewege({ [t.p.zug]: voll * j / 12 }); for (let i = 0; i < t.m.p.length; i += weit) mit(V.dazu(faehrt ? hin3(this.lage(t, Math.floor(i / t.m.p.length * n)), t.m.p[i]) : t.m.p[i], t.versatz)); }
    }
    this.bewege(da); const g = [0, 1].map(k => Math.max(h[k], -l[k]) / this.halb[k]); if (Math.max(...g) < 1.01) return [1, [0, 0, 0]];
    const m = [0, 1].map(k => (l[k] + h[k]) / 2), eng = Math.max(...[0, 1].map(k => (h[k] - l[k]) / 2 / this.halb[k])) * 1.03; return [Math.min(1, 1 / eng), V.dazu(V.mal(R[0], m[0]), R[1], m[1])];
  }
  neben(t) { const v = V.mal(t.versatz, this.offen ?? 1); return t.rutsch ? V.dazu(v, t.rutsch) : v; }  // so weit neben seinem Platz: zerlegt, oder beim Umbau noch unterwegs
  ziel(t) { if (!t.p || !t.p.folgt && !t.p.zeigt) return t.ort; const v = V.mal(t.versatz, this.offen ?? 1), L = this.lage(t); return t.t.mal > 1 || t.t.art !== 'kugel' && t.t.art !== 'ring' ? V.dazu(hin3(L, V.weg(t.ort, v)), v) : V.dazu(t.ort, V.weg(hin3(L, t.mitte), t.mitte)); }  // wohin sein Name zeigt: An einem Rad bleibt der Punkt stehen, mit dem Kolben fährt er mit
  puffer(M) {  // Netze zur Grafikkarte, je Grafikfläche einmal
    if (this.bei === M) return; this.bei = M; const { gl } = M;
    for (const t of this.teile) { t.vao = gl.createVertexArray(); gl.bindVertexArray(t.vao); t.puffer = []; t.weg3 = null; const roh = t.m.roh ??= [new Float32Array(t.m.p.flat()), new Float32Array(t.m.n.flat()), new Uint32Array(t.m.i)]; for (const i of [0, 1]) { const b = gl.createBuffer(); t.puffer.push(b); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, roh[i], gl.STATIC_DRAW); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 0, 0); } const e = gl.createBuffer(); t.puffer.push(e); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, e); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, roh[2], gl.STATIC_DRAW); if (!SCHLICHT) this.messe(gl, t); }
  }
  messe(gl, t) {  // die Weglänge: Nur was fliesst, braucht sie, einen Puffer hat das Attribut aber immer. Ohne ihn riss das erste Modell unter Windows die ganze Bühne mit (23.12.)
    if (!t.weg3) { t.puffer.push(t.weg3 = gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, t.weg3); gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 1, gl.FLOAT, false, 0, 0); } else gl.bindBuffer(gl.ARRAY_BUFFER, t.weg3);
    t.gemessen = !!t.m.s; gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(t.m.s || t.m.p.length), gl.STATIC_DRAW);
  }
  frei() { const M = this.bei; if (!M || M !== maler3) return; for (const t of this.teile) { M.gl.deleteVertexArray(t.vao); t.puffer.forEach(b => M.gl.deleteBuffer(b)); } this.bei = null; }
  male(M, b, h, dreh, durch = this.durch) {  // durch: Teile, die gerade durchsichtig sind, weil sie vor dem Vergrösserten liegen
    const glasig = t => !(this.fest && this.fest.has(t)) && (!!t.t.glas || !!durch && durch.has(t));
  // zeichnet in die gemeinsame Fläche; mal: Bildpunkte je Einheit. heil: Ein Rohr, in dem es fliesst, schneidet er nicht auf, sonst läge die Schnittfläche vor den Marken
    const { gl } = M; flaeche3(M, b, h); this.puffer(M);
    const R = this.R = matrix3(dreh, this.neig), mal = this.mal = mass3(this, b, h) * (this.nah ?? 1) * this.lupe * this.blick()[0], K = [2 * mal / b, 2 * mal / h, 1 / (2.4 * this.radius)], spalten = [0, 1, 2].flatMap(s => R.map(z => z[s])), glas = this.reihe.some(glasig);
    const wo = this.blick()[1], heil = t => t.ganz || !!t.p && !!t.p.fliesst, setze = (P, t) => { gl.useProgram(P.p); gl.uniformMatrix3fv(P.u.uR, false, spalten); gl.uniform3fv(P.u.uM, wo); gl.uniform3fv(P.u.uK, K); gl.uniform3fv(P.u.uD, V.mal(R[2], -1)); gl.uniform3fv(P.u.uZ, this.achse); gl.uniform1i(P.u.uSchnitt, heil(t) ? 0 : this.schnitt); gl.uniform3fv(P.u.uC, t.mitte); gl.uniform3fv(P.u.uO, this.neben(t)); gl.uniform1f(P.u.uS, t.spur ? 1 : Math.max(t.da, 1e-3)); gl.uniform4f(P.u.uFarbe, ...t.farbe, t.hell); gl.uniform1f(P.u.uTeil, t.nr); gl.uniform1f(P.u.uRang, t.rang); };
    const u = M.koerper.u, laeuft = !!this.plan && !this.ruhe; let liegt; const lege = (L, t) => {
      if (SCHLICHT) {  // die Shader von v8 kennen keine eigene Lage: Sie steckt in Drehung und Versatz (gleiche Rechnung, nur vorher)
        if (!L) return; const S = t.spur ? 1 : Math.max(t.da, 1e-3), o = V.dazu(V.dazu(V.mal(V.weg(L.v, t.mitte), S), t.mitte), V.weg(this.neben(t), wo)), N = R.map(z => [0, 1, 2].map(k => z[0] * L.R[0][k] + z[1] * L.R[1][k] + z[2] * L.R[2][k]));
        gl.uniformMatrix3fv(u.uR, false, [0, 1, 2].flatMap(s => N.map(z => z[s]))); gl.uniform3fv(u.uC, [0, 0, 0]); gl.uniform3fv(u.uM, [0, 0, 0]); gl.uniform3fv(u.uO, [0, 1, 2].map(k => L.R[0][k] * o[0] + L.R[1][k] * o[1] + L.R[2][k] * o[2])); return;
      }
      if (L === liegt) return; liegt = L; gl.uniformMatrix3fv(u.uB, false, L ? [L.R[0][0], L.R[1][0], L.R[2][0], L.R[0][1], L.R[1][1], L.R[2][1], L.R[0][2], L.R[1][2], L.R[2][2]] : [1, 0, 0, 0, 1, 0, 0, 0, 1]); gl.uniform3fv(u.uV, L ? L.v : [0, 0, 0]); };
    const strich = ([p, r]) => { gl.uniform3fv(u.uSp, p); gl.uniform3fv(u.uSu, r); gl.uniform3fv(u.uSx, V.quer(r)[0]); };
    const netz = t => { const n = laeuft && t.p && t.p.je ? t.p.je.length : 1, i = t.m.i.length / n; for (let k = 0; k < n; k++) { if (n > 1 && t.p.strich && !SCHLICHT) strich(t.p.je[k]); lege(laeuft ? this.lage(t, k) : null, t); gl.drawElements(gl.TRIANGLES, t.spur && t.da < 1 ? Math.floor(i / 3 * t.da) * 3 : i, gl.UNSIGNED_INT, k * i * 4); } };  // mehrere Räder: jedes um seine eigene Achse
    const marken = t => {
      if (SCHLICHT) return;
      if (t.linien) { gl.uniform4f(u.uMarke, 3, t.linien[0], t.linien[1], .5); return; } if (t.flach && !(laeuft && t.p && t.p.fliesst)) { gl.uniform4f(u.uMarke, 4, 1, 0, 1); return; } const p = laeuft && this.anteil > .01 ? t.p : null; if (!p || !p.strich && !p.fliesst) { gl.uniform4f(u.uMarke, 0, 1, 0, 0); return; }
      if (p.fliesst) { if (!t.gemessen) this.messe(gl, t); gl.uniform4f(u.uMarke, 2, t.takt * Math.sign(p.fliesst), (this.phase[p.zug] || 0) * Math.abs(p.fliesst) * this.radius * .15 / t.takt % 1, this.anteil); return; }
      gl.uniform4f(u.uMarke, 1, Math.max(t.breit, .9 * this.fein / mal), 0, this.anteil); strich(p.strich);
    };
    gl.viewport(0, 0, b, h); gl.disable(gl.BLEND);
    for (const [n, lage] of M.lagen.entries()) {
      if (n && !glas) break; gl.bindFramebuffer(gl.FRAMEBUFFER, lage.f); gl.depthMask(true); gl.colorMask(true, true, true, true); gl.stencilMask(255); gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]); gl.clearBufferfv(gl.COLOR, 1, [0, 0, 0, 0]); gl.clearBufferfi(gl.DEPTH_STENCIL, 0, 1, 0); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
      for (const t of this.reihe) {
        if (glasig(t) !== !!n || t.da < .01) continue;
        setze(M.koerper, t); gl.uniform1i(M.koerper.u.uZaehlt, 0); gl.bindVertexArray(t.vao); marken(t); gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); netz(t); gl.disable(gl.CULL_FACE);
        if (heil(t)) continue;  // Schnittfläche: Wo hinter dem Schnitt mehr Rück- als Vorderseiten liegen, steckt der Schnitt im Körper
        gl.uniform1i(M.koerper.u.uZaehlt, 1); gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.colorMask(false, false, false, false); gl.enable(gl.STENCIL_TEST); gl.stencilFunc(gl.ALWAYS, 0, 255); gl.stencilOpSeparate(gl.BACK, gl.KEEP, gl.KEEP, gl.INCR_WRAP); gl.stencilOpSeparate(gl.FRONT, gl.KEEP, gl.KEEP, gl.DECR_WRAP); netz(t);
        setze(M.deckel, t); gl.bindVertexArray(M.quad); gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.colorMask(true, true, true, true); gl.stencilFunc(gl.NOTEQUAL, 0, 255); gl.stencilOp(gl.KEEP, gl.ZERO, gl.ZERO); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disable(gl.STENCIL_TEST);
      }
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.disable(gl.DEPTH_TEST); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); const hell = document.documentElement.dataset.tafel === 'hell', S = SCHLICHT && hell ? M.lichthell ??= M.bau(LICHT3(false, true)) : M.licht; gl.useProgram(S.p); gl.bindVertexArray(M.quad); gl.uniform1f(S.u.uFein, Math.max(1, Math.round(this.fein))); gl.uniform1f(S.u.uTief, mal / this.fein / 3); if (!SCHLICHT) gl.uniform1f(S.u.uHell, hell ? 1 : 0);
    for (const [n, lage] of M.lagen.entries()) { if (n && !glas) break; [lage.a, lage.b, M.lagen[0].b].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }); ['uA', 'uB', 'uVorn'].forEach((u, i) => gl.uniform1i(S.u[u], i)); gl.uniform1f(S.u.uGlas, n); gl.drawArrays(gl.TRIANGLES, 0, 3); }
  }
  leicht() { return this.teile.reduce((s, t) => s + t.m.i.length, 0) < 200000; }  // auch ohne Grafikkarte schnell genug gerechnet
  drehHin(M) { amStueck3(this.drehungen3(M)); }
  *drehungen3(M) {  // Claude sagt meist nicht, von wo man schaut: ein paar Lagen ansehen und die nehmen, in der am wenigsten Teile verdeckt sind
    const zuerst = this.dreh; let best = Infinity, lage = zuerst;
    for (const d of [0, -.22, .22, -.42, .42, .9]) { this.dreh = zuerst + d; yield* this.stellen3(M); const n = this.teile.filter(t => t.verdeckt).length + Math.abs(d) * .4; if (n < best) { best = n; lage = this.dreh; } if (n <= Math.abs(d) * .4 && !d) break; }
    this.dreh = lage; yield* this.stellen3(M);
  }
  stellen(M) { amStueck3(this.stellen3(M)); }
  *stellen3(M) {  // (M null: gerechnet statt gezeichnet) Wohin zeigt der Name eines Teils? Auf einen Punkt, den man wirklich sieht, möglichst in der Mitte seines sichtbaren Stücks und nicht knapp neben einem anderen Teil
    const b = M ? 260 : 200, h = klemme(Math.round(b * this.halb[1] / this.halb[0]), 40, 400), gl = M && M.gl; this.fein = 1; let roh = null; if (M) { this.ruhe = true; this.male(M, b, h, this.dreh); this.ruhe = false; } else { const r = yield* this.rastern(b, h, this.dreh); this.R = r.R; this.mal = r.mal; roh = r.lagen; } const glas = this.reihe.some(t => t.t.glas || this.durch && this.durch.has(t)), lagen = [], n = this.alle.length + 1;
    for (const l of glas ? [0, 1] : [0]) {
      let d = roh && roh[l]; if (M) { d = new Float32Array(b * h * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, M.lagen[l].f); gl.readBuffer(gl.COLOR_ATTACHMENT1); gl.readPixels(0, 0, b, h, gl.RGBA, gl.FLOAT, d); }
      const nrn = new Int16Array(b * h), tief = new Int16Array(b * h), davor = lagen[0]; for (let i = 0; i < nrn.length; i++) nrn[i] = Math.floor(d[i * 4 + 3]);  // tief: So weit ist es von diesem Bildpunkt bis zum Rand des Teils
      for (let y = 1; y < h - 1; y++) for (let x = 1; x < b - 1; x++) { const i = y * b + x, v = nrn[i]; if (v) tief[i] = 1 + Math.min(nrn[i - 1] === v ? tief[i - 1] : 0, nrn[i - b] === v ? tief[i - b] : 0); }
      for (let y = h - 2; y > 0; y--) for (let x = b - 2; x > 0; x--) { const i = y * b + x, v = nrn[i]; if (v) tief[i] = Math.min(tief[i], 1 + Math.min(nrn[i + 1] === v ? tief[i + 1] : 0, nrn[i + b] === v ? tief[i + b] : 0)); }
      lagen.push({ d, nrn, tief, frei: i => !davor || !davor.nrn[i] }); yield;  // frei: Durch das Glas hindurch sieht man hier nichts anderes
    }
    if (M) gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    // Je Teil gezählt: alle seine Bildpunkte (0) und die dicken, die nicht am Rand liegen (1); wie viele, wo im Mittel, wie viele davon frei und wie tief es höchstens ist
    const Z = () => [new Float64Array(n), new Float64Array(n)], zahl = Z(), sx = Z(), sy = Z(), leer = Z(), weit = Z(), weitleer = Z(), jeder = f => { for (const l of lagen) for (let y = 1; y < h - 1; y++) for (let x = 1; x < b - 1; x++) { const i = y * b + x, v = l.nrn[i]; if (v) f(l, i, v, x, y, l.tief[i]); } };
    jeder((l, i, v, x, y, t) => { const frei = l.frei(i); for (let k = 0; k < (t > 1 ? 2 : 1); k++) { zahl[k][v]++; sx[k][v] += x; sy[k][v] += y; if (t > weit[k][v]) weit[k][v] = t; if (frei) { leer[k][v]++; if (t > weitleer[k][v]) weitleer[k][v] = t; } } });
    yield; const suche = [], flaechen = this.teile.filter(t => t.t.art === 'flaeche');
    for (const t of this.teile) {  // Ein Zeiger ist oft nur zwei Bildpunkte breit: Dann zählen alle
      const v = t.nr, k = zahl[1][v] > 5 || zahl[0][v] < 12 ? 1 : 0, viele = zahl[k][v]; t.verdeckt = viele < 6;
      if (!viele || t.verdeckt && t.t.art === 'ring') {  // eine dünne Umlaufbahn: irgendwo auf ihr, nie in ihre leere Mitte
        const hin = V.dazu(this.R[2], this.R[0], (t.nr % 3 - 1) * .9); t.ort = V.dazu(t.t.art === 'ring' ? t.m.p.reduce((a, q) => V.punkt(q, hin) > V.punkt(a, hin) ? q : a) : t.mitte, t.versatz); t.verdeckt &&= t.t.art !== 'ring'; continue;
      }
      const nurLeer = leer[k][v] > 20, w = (nurLeer ? weitleer : weit)[k][v]; suche[v] = { t, dick: k, nurLeer, innen: t.t.glas ? w : .7 * Math.min(12, w), mx: sx[k][v] / viele, my: sy[k][v] / viele, best: Infinity, i: -1, l: null, rand: flaechen.length > 1 && t.t.art === 'flaeche' ? [[0, 1], [-1, 0], [1, 0], [0, -1]].map(r => ({ r, best: -Infinity, i: -1 })) : null };  // auf Glas mitten auf die grösste leere Stelle: Sonst zeigte er auf das, was darin steckt
    }
    jeder((l, i, v, x, y, t) => {
      const s = suche[v]; if (!s || s.dick && t < 2) return; if (s.rand && t > 2) for (const e of s.rand) { const q = x * e.r[0] + y * e.r[1]; if (q > e.best) { e.best = q; e.i = i; } }
      if (t < s.innen || s.nurLeer && !l.frei(i)) return; const q = Math.hypot(x - s.mx, y - s.my); if (q < s.best) { s.best = q; s.i = i; s.l = l; }
    });
    const orte = i => [i % b, Math.floor(i / b)], schon = [];
    for (const s of suche) if (s && s.l) {
      if (s.rand) { const frei = e => Math.min(b, ...schon.map(q => Math.hypot(...V.weg([...orte(e.i), 0], [...q, 0])))), e = s.rand.filter(e => e.i >= 0).reduce((a, e) => !a || frei(e) > 1.3 * frei(a) ? e : a, null); if (e) { s.i = e.i; schon.push(orte(e.i)); } }  // Stehen mehrere Flächen da, zeigt der Name auf ihren Rand, jeder auf eine andere Seite: So sieht man, welche welche ist
      const [x, y] = orte(s.i), v = [(x + .5 - b / 2) / this.mal, (y + .5 - h / 2) / this.mal, s.l.d[s.i * 4 + 2]]; s.t.ort = [0, 1, 2].map(k => this.R[0][k] * v[0] + this.R[1][k] * v[1] + this.R[2][k] * v[2] + this.wo[k]);
    }
  }
  spitze(t) { return t.spur ? t.m.p[Math.floor(t.t.punkte.length / 2) * 9] : t.t.art === 'flaeche' ? V.weg(t.ort, t.versatz) : [t.mitte[0], t.h[1], t.mitte[2]]; }  // darüber steht sein Name: Ein Weg heisst in seiner Mitte
  nahe(M, nrn, dreh = this.dreh) {  // Von nahem: Was gehört dazu, wie weit heran, und was liegt davor? Ändert noch nichts am Bild
    const kasten = t => [t.l, t.h].map(e => V.dazu(e, t.versatz)), ziel = this.teile.filter(t => nrn.includes(t.nr)); if (!ziel.length) return null;
    const [l, h] = ['min', 'max'].map((g, i) => [0, 1, 2].map(k => Math[g](...ziel.map(t => kasten(t)[i][k])))), rand = V.lang(V.weg(h, l)) * .06;
    const drin = t => { const [a, b] = kasten(t); return [0, 1, 2].reduce((s, k) => s * Math.max(0, Math.min(b[k], h[k] + rand) - Math.max(a[k], l[k] - rand) + 1e-6) / (b[k] - a[k] + 1e-6), 1) > .5; };
    const dabei = new Set(this.teile.filter(t => ziel.includes(t) || drin(t)));
    // Worin steckt es? Düsen ohne ihre Brennkammer schwebten im Leeren: Das kleinste Teil darum herum bleibt sichtbar, wenn es nicht viel grösser ist
    const raum = (a, b) => [0, 1, 2].reduce((s, k) => s * Math.max(b[k] - a[k], 0), 1), eigen = raum(l, h), wirt = this.teile.filter(t => { if (dabei.has(t) || !t.t.text || t.t.art === 'flaeche') return false; const [a, b] = kasten(t); return eigen > raum(a, b) * .15 && raum(a.map((v, k) => Math.max(v, l[k])), b.map((v, k) => Math.min(v, h[k]))) > eigen * .3; }).sort((a, b) => raum(...kasten(a)) - raum(...kasten(b)))[0];
    // Eine Stelle auf einer Fläche: Man will sie im Gelände sehen, nicht nur den Punkt. Die Fläche bleibt, auch was auf ihr liegt, und das Bild zeigt gut ein Viertel von ihr
    const grund = ziel.some(t => t.t.art === 'flaeche') ? [] : this.teile.filter(t => t.t.art === 'flaeche'); for (const t of grund) dabei.add(t);
    const wo = V.mal(V.dazu(l, h), .5), R = matrix3(dreh, this.neig), halb = grund.length ? this.halb.map(v => v * .27) : [1e-6, 1e-6];
    for (const t of ziel) for (let i = 0; i < t.m.p.length; i += 3) { const p = V.weg(V.dazu(t.m.p[i], t.versatz), wo); for (const k of [0, 1]) halb[k] = Math.max(halb[k], Math.abs(V.punkt(R[k], p))); }
    const lupe = klemme(Math.min(this.halb[0] / halb[0], this.halb[1] / halb[1]) * .72, 1, 7), durch = new Set(), jetzt = [this.wo, this.lupe, this.durch, this.fein, this.nah], zuvor = this.teile.map(t => [t.ort, t.verdeckt]);
    // Wer verdeckt es? Nur das Ziel zeichnen, dann alles, und vergleichen; was davor liegt, wird Glas, und dahinter wird nochmals nachgesehen
    const b = 200, hh = klemme(Math.round(b * this.halb[1] / this.halb[0]), 40, 320), da = this.teile.map(t => t.da), { gl } = M, lies = () => { this.ruhe = true; this.male(M, b, hh, dreh, durch); this.ruhe = false; const d = new Float32Array(b * hh * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, M.lagen[0].f); gl.readBuffer(gl.COLOR_ATTACHMENT1); gl.readPixels(0, 0, b, hh, gl.RGBA, gl.FLOAT, d); gl.bindFramebuffer(gl.FRAMEBUFFER, null); return Array.from({ length: b * hh }, (_, i) => Math.floor(d[i * 4 + 3])); };
    this.wo = wo; this.lupe = lupe; this.nah = 1; this.fein = 1;
    this.fest = dabei;  // auch ein gläsernes Ziel (eine Linse) hat hier eine Fläche: Sonst fände sich nie, was davor liegt
    for (const t of this.teile) t.da = dabei.has(t) ? 1 : 0; const frei = lies().map((n, i) => n ? i : -1).filter(i => i >= 0); this.teile.forEach(t => { t.da = 1; });
    for (let runde = 0; runde < 5 && frei.length; runde++) {
      const vor = new Map(), bild = lies(); for (const i of frei) { const n = bild[i]; if (n) vor.set(n, (vor.get(n) || 0) + 1); }
      const neu = this.teile.filter(t => !dabei.has(t) && !durch.has(t) && !t.t.glas && (vor.get(t.nr) || 0) > frei.length * .04); if (!neu.length) break; for (const t of neu) durch.add(t);
    }
    this.fest = null; this.durch = durch; this.stellen(M); const orte = this.teile.map(t => [t.ort, t.verdeckt]);
    this.teile.forEach((t, i) => { t.da = da[i]; [t.ort, t.verdeckt] = zuvor[i]; }); [this.wo, this.lupe, this.durch, this.fein, this.nah] = jetzt;
    const nah = t => { const p = V.weg(V.dazu(this.spitze(t), t.versatz), wo); return [0, 1].every(k => Math.abs(V.punkt(R[k], p)) * lupe < this.halb[k] * .95); };  // Namen von dem, was neben dem Bild liegt, stünden ohne ihr Teil am Rand
    return { wo, lupe, durch, wirt: grund.length ? undefined : wirt, orte, dabei: grund.length ? new Set(this.teile) : dabei, ...(grund.length ? { sicht: this.teile.map(t => grund.includes(t) || ziel.includes(t) || nah(t) ? 1 : 0) } : {}) };
  }
  blick() { const w = this.ruhe ? 0 : this.fern3 ?? 1; return [1 + (this.weite - 1) * w, w ? V.dazu(this.wo, this.seite, w) : this.wo]; }  // Massstab und Mitte beim Laufen; von nahem (fern3 0) gilt, was die Lupe sagt
  bild(ort, dreh) { const R = matrix3(dreh, this.neig), p = V.weg(ort, this.blick()[1]); return [V.punkt(R[0], p), -V.punkt(R[1], p)]; }
  // -- Ohne Grafikkarte: dieselben zwei Durchgänge, gerechnet. Ein Standbild; bewegt würde es zu langsam. Der Faden gehört der ganzen Bühne: Beide halten nach jedem kleinen Stück an (yield)
  *rastern(b, h, dreh, durch = this.durch) {  // je Bildpunkt Richtung, Tiefe und Teil (wie uB), Festes und Gläsernes getrennt, die Zeilen von unten nach oben
    const R = matrix3(dreh, this.neig), mal = mass3(this, b, h) * (this.nah ?? 1) * this.lupe, lagen = [0, 1].map(() => new Float32Array(b * h * 4)), S = this.schnitt, von = new Int32Array(h).fill(b), bis = new Int32Array(h).fill(-1);
    for (const t of this.teile) {
      const { p: P, n: N, i: I } = t.m, n = P.length, q = new Float32Array(n * 5), v = V.weg(t.versatz, this.wo), schneidet = !t.ganz && S > 0, deckel = S === 1 ? [0, 0, 1] : [0, 1, 0];
      for (let i = 0; i < n; i++) { const e = P[i], m = N[i], x = e[0] + v[0], y = e[1] + v[1], z = e[2] + v[2]; q[i * 5] = b / 2 + (R[0][0] * x + R[0][1] * y + R[0][2] * z) * mal; q[i * 5 + 1] = h / 2 + (R[1][0] * x + R[1][1] * y + R[1][2] * z) * mal; q[i * 5 + 2] = R[2][0] * x + R[2][1] * y + R[2][2] * z; q[i * 5 + 3] = R[0][0] * m[0] + R[0][1] * m[1] + R[0][2] * m[2]; q[i * 5 + 4] = R[1][0] * m[0] + R[1][1] * m[1] + R[1][2] * m[2]; }
      const k = { P, I, q, D: lagen[t.t.glas || durch && durch.has(t) ? 1 : 0], b, h, von, bis, nr: t.nr, flach: t.flach, linien: t.linien, schneidet, S, A: this.achse, deckel: [V.punkt(R[0], deckel), V.punkt(R[1], deckel)] };
      yield; for (let j = 0; j < I.length; j += 240) { dreiecke3(k, j, Math.min(j + 240, I.length)); yield; }
    }
    return { lagen, R, mal, von, bis };
  }
  *belichte(k, b, h, e, stark = 1) {  // der zweite Durchgang: Licht und Kanten wie im Shader (LICHT3). e: So viele Bildpunkte ist eine Kante breit; stark: wie deutlich
    const { lagen, mal, von, bis } = yield* this.rastern(b, h, this.dreh), bild = k.createImageData(b, h), glas = this.teile.some(t => t.t.glas), nz = lagen.map(() => new Float32Array(b * h));
    const c = { lagen: glas ? lagen : [lagen[0]], b, h, e, stark, nz, aus: bild.data, tief: mal / e / 3, von, bis, hell3: document.documentElement.dataset.tafel === 'hell', farben: [null, ...this.alle.map(t => [...t.farbe, glatt3(.04, .25, Math.max(...t.farbe) - Math.min(...t.farbe)), t.hell])] };
    for (let y = 0; y < h; y += 32) { senkrecht3(c, y, Math.min(y + 32, h)); yield; } for (let y = 0; y < h; y += 8) { licht3(c, y, Math.min(y + 8, h)); yield; }
    const fertig = document.createElement('canvas'); fertig.width = b; fertig.height = h; fertig.getContext('2d').putImageData(bild, 0, 0); return fertig;
  }
  notbild(k, bz, hz) {  // zuerst grob, dann fein: in doppelter Grösse gerechnet und verkleinert. Beides in kleinen Stücken, bis dahin läuft alles andere auf der Bühne weiter
    const nr = this.auftrag3 = (this.auftrag3 || 0) + 1; return inStuecken3(this.standbild3(k, bz, hz), () => this.auftrag3 === nr && k.canvas?.isConnected !== false);
  }
  *standbild3(k, bz, hz) {
    const g = Math.min(2, Math.sqrt(9e5 / (bz * hz)));  // grob ist ein Strich breit wie vier: Dann ist er leiser
    for (const s of [Math.min(g / 2, Math.sqrt(4e4 / (bz * hz))), g]) { const c = yield* this.belichte(k, Math.max(2, Math.round(bz * s)), Math.max(2, Math.round(hz * s)), Math.max(1, Math.round((this.fein || 1) * bz * s / this.breit3 || 1)), s < g ? .45 : 1); k.clearRect(0, 0, bz, hz); k.imageSmoothingQuality = 'high'; k.drawImage(c, 0, 0, bz, hz); }
  }
}
const glatt3 = (a, c, x) => { const s = klemme((x - a) / (c - a), 0, 1); return s * s * (3 - 2 * s); };
const amStueck3 = g => { for (;;) { const r = g.next(); if (r.done) return r.value; } };
const arbeitet3 = new Set(), STUECK_MS = 9;  // was gerade noch in Stücken gerechnet wird: Ein Foto wartet darauf (buehne.js, fertig)
function inStuecken3(g, gilt) {  // so viel auf einmal, dass kein Bild ausfällt. false: Es gilt nicht mehr, inzwischen ist ein anderes bestellt
  const p = new Promise((ende, schief) => {
    const weiter = () => { try { if (!gilt()) return ende(false); const bis = performance.now() + STUECK_MS; let r; do r = g.next(); while (!r.done && performance.now() < bis); if (r.done) ende(true); else setTimeout(weiter, 0); } catch (e) { schief(e); } }; weiter();
  }).finally(() => arbeitet3.delete(p));
  arbeitet3.add(p); p.catch(e => console.warn('Zeichnung ohne Grafikkarte: ' + e)); return p;
}
function* vorbau3(teile) { for (const t of geeicht(teile)) { netz3(t); yield; } }  // die Netze eines Modells, eines nach dem anderen
function dreiecke3(k, ab, bis) {  // ein Dreieck nach dem anderen, je Zeile nur von Rand zu Rand
  const { P, I, q, D, b, h, linien, schneidet, S, A } = k;
  for (let j = ab; j < bis; j += 3) {
    const e = I[j], f = I[j + 1], g = I[j + 2], x0 = q[e * 5], y0 = q[e * 5 + 1], x1 = q[f * 5] - x0, y1 = q[f * 5 + 1] - y0, x2 = q[g * 5] - x0, y2 = q[g * 5 + 1] - y0, d = x1 * y2 - x2 * y1; if (!(Math.abs(d) > 1e-9) || d < 0 && !schneidet) continue;
    const xa = Math.max(0, Math.ceil(x0 + Math.min(0, x1, x2) - .5)), xb = Math.min(b - 1, Math.floor(x0 + Math.max(0, x1, x2) - .5)), ya = Math.max(0, Math.ceil(y0 + Math.min(0, y1, y2) - .5)), yb = Math.min(h - 1, Math.floor(y0 + Math.max(0, y1, y2) - .5)); if (xa > xb || ya > yb) continue;
    const E = P[e], F = P[f], G = P[g], h0 = linien ? (E[1] - linien[1]) / linien[0] : 0, h1 = linien ? (F[1] - E[1]) / linien[0] : 0, h2 = linien ? (G[1] - E[1]) / linien[0] : 0, steil = linien ? Math.max(1e-5, (Math.abs(h1 * y2 - h2 * y1) + Math.abs(h2 * x1 - h1 * x2)) / Math.abs(d)) : 1;  // Höhenlinien
    const z0 = q[e * 5 + 2], z1 = q[f * 5 + 2] - z0, z2 = q[g * 5 + 2] - z0, nx0 = q[e * 5 + 3], nx1 = q[f * 5 + 3] - nx0, nx2 = q[g * 5 + 3] - nx0, ny0 = q[e * 5 + 4], ny1 = q[f * 5 + 4] - ny0, ny2 = q[g * 5 + 4] - ny0, du = y2 / d, dw = -y1 / d, px = xa + .5 - x0;
    for (let y = ya; y <= yb; y++) {
      const py = y + .5 - y0, u0 = (px * y2 - x2 * py) / d, w0 = (x1 * py - px * y1) / d; let l = 0, r = xb - xa;
      if (du > 0) l = Math.max(l, -u0 / du); else if (du < 0) r = Math.min(r, -u0 / du); else if (u0 < 0) continue; if (dw > 0) l = Math.max(l, -w0 / dw); else if (dw < 0) r = Math.min(r, -w0 / dw); else if (w0 < 0) continue;
      const v0 = 1 - u0 - w0, dv = -du - dw; if (dv > 0) l = Math.max(l, -v0 / dv); else if (dv < 0) r = Math.min(r, -v0 / dv); else if (v0 < 0) continue;
      l = Math.ceil(l - 1e-6); r = Math.floor(r + 1e-6); if (l > r) continue; if (xa + l < k.von[y]) k.von[y] = xa + l; if (xa + r > k.bis[y]) k.bis[y] = xa + r;
      for (let i = l, o = (y * b + xa + l) * 4; i <= r; i++, o += 4) {
        const u = u0 + i * du, w = w0 + i * dw, z = z0 + z1 * u + z2 * w; if (D[o + 3] > 0 && D[o + 2] >= z) continue;
        if (schneidet && E[2] + (F[2] - E[2]) * u + (G[2] - E[2]) * w > A[2] && (S === 1 || E[1] + (F[1] - E[1]) * u + (G[1] - E[1]) * w > A[1])) continue;
        let nr = k.nr; if (d < 0) { D[o] = k.deckel[0]; D[o + 1] = k.deckel[1]; nr += .5; }  // von innen gesehen: So sieht ein Körper aus, der dort aufgeschnitten ist
        else {
          let nx = nx0 + nx1 * u + nx2 * w, ny = ny0 + ny1 * u + ny2 * w; const l2 = nx * nx + ny * ny; if (l2 > 1) { const l = 1 / Math.sqrt(l2); nx *= l; ny *= l; } D[o] = nx; D[o + 1] = ny;
          if (k.flach) nr += .1875; else if (linien && steil < .3) { const s = h0 + h1 * u + h2 * w, ab = 1.7 - Math.abs(s - Math.round(s)) / steil; if (ab > 0) nr += .09375 * Math.min(ab, 1); }
        }
        D[o + 2] = z; D[o + 3] = nr;
      }
    }
  }
}
function senkrecht3(c, ab, bis) { for (const [n, D] of c.lagen.entries()) { const Z = c.nz[n]; for (let i = ab * c.b; i < bis * c.b; i++) if (D[i * 4 + 3] > 0) { const x = D[i * 4], y = D[i * 4 + 1], v = 1 - x * x - y * y; Z[i] = v > 0 ? Math.sqrt(v) : 0; } } }
const LICHT_L3 = V.eins([-.45, .7, .6]), LICHT_G3 = V.eins([-.3, .5, 1.1]), RINGSUM3 = [[-1, 0], [0, -1], [-.7, -.7], [-.7, .7], [1, 0], [0, 1], [.7, .7], [.7, -.7]];  // die zweite Hälfte liegt der ersten gegenüber
function licht3(c, ab, bis) {
  const { b, h, e, aus, tief, farben, hell3 } = c, L = LICHT_L3, G = LICHT_G3, dx = RINGSUM3.map(q => Math.round(q[0] * e)), dy = RINGSUM3.map(q => Math.round(q[1] * e)), nah = new Int32Array(8);
  for (const [n, D] of c.lagen.entries()) for (let y = ab; y < bis; y++) {
    const Z = c.nz[n]; let xa = b, xb = -1; for (let q = Math.max(0, y - e); q <= Math.min(h - 1, y + e); q++) { if (c.von[q] < xa) xa = c.von[q]; if (c.bis[q] > xb) xb = c.bis[q]; }  // daneben steht nichts
    for (let x = Math.max(0, xa - e); x <= Math.min(b - 1, xb + e); x++) {
      const p = y * b + x, i = p * 4, w = D[i + 3], nx = D[i], ny = D[i + 1], nz = w > 0 ? Z[p] : 1; let kante = 0, vorn = w, vz = D[i + 2];
      for (let s = 0; s < 8; s++) {
        const j = nah[s] = klemme(y + dy[s], 0, h - 1) * b + klemme(x + dx[s], 0, b - 1), w2 = D[j * 4 + 3], weg = Math.abs(w2 - w);
        if (weg > .2) kante = 1; else if (w > 0 && kante < .7) { const v = 1 - nx * D[j * 4] - ny * D[j * 4 + 1] - nz * Z[j]; if (v > .12) kante = Math.max(kante, glatt3(.12, .4, v) * .7); }
        if (w2 > 0 && (vorn <= 0 || weg > .2 && D[j * 4 + 2] > vz + .02 / tief)) { vorn = w2; vz = D[j * 4 + 2]; }
      }
      if (vorn <= 0 || n && c.lagen[0][i + 3] > 0 && c.lagen[0][i + 2] > vz) continue;
      if (w > 0 && kante < 1) for (let s = 0; s < 4; s++) { const j = nah[s] * 4, j2 = nah[s + 4] * 4; if (Math.abs(D[j + 3] - w) < .2 && Math.abs(D[j2 + 3] - w) < .2) { const v = Math.abs(D[j + 2] + D[j2 + 2] - 2 * D[i + 2]) * tief; if (v > .5) kante = Math.max(kante, glatt3(.5, 1.2, v)); } }
      const nr = Math.floor(vorn), f3 = farben[nr], bunt = f3[3], matt = f3[4], an = w > 0 ? 1 : 0, innen3 = w - Math.floor(w), deckel = an && innen3 >= .25, marke = an && !deckel ? innen3 / .1875 * .85 : 0, hebt = marke >= kante; kante = Math.max(kante, marke) * c.stark;
      const licht = (nx * L[0] + ny * L[1] + nz * L[2]) * .5 + .5, hell = licht ** 1.7, rand = (1 - nz) ** 2.5, gl = nx * G[0] + ny * G[1] + nz * G[2], glanz = gl > .8 ? gl ** 60 : 0, streif = deckel ? glatt3(.2, .5, Math.abs(((x + y) / (e * 9)) % 1 - .5) * 2) : 0, da = n ? Math.max(an * (.1 + .5 * rand + glanz * .4), kante * .8) : Math.max(an, kante), o = ((h - 1 - y) * b + x) * 4, unter = n ? aus[o + 3] / 255 : 0, ganz = da + unter * (1 - da), s = hell3 ? glatt3(.02, .85, hell) : 0, flach = hell3 && vorn - nr > .17 && vorn - nr < .2 ? .8 : .54;
      for (let q = 0; q < 3; q++) {
        const f = f3[q]; let v; if (hell3) { v = deckel ? f + (1 - f) * (.34 + .4 * streif) : f * .62 + (f * .38 + (1 - f) * .52) * s + glanz * .25; v += (f * flach - v) * kante; let gr = deckel ? .8 + .08 * streif : .66 + .325 * s; gr += (.5 - gr) * kante; v = gr + (v - gr) * bunt; v = (v * .22 + .765) + (v * .78 - .765) * matt; }
        else { v = deckel ? f * (.34 + .2 * streif) : f * (.13 + .55 * hell + .16 * rand) + glanz * .22; const gr = hebt ? Math.max(f * .74 + .03, v + .22) : f * .74 + .03, kf = gr + (f * 1.02 + .05 - gr) * bunt; v += (kf - v) * kante; v = (v * .26 + .024) + (v * .74 - .024) * matt; }
        aus[o + q] = Math.round(255 * klemme((v * da + aus[o + q] / 255 * unter * (1 - da)) / Math.max(ganz, 1e-6), 0, 1));
      }
      aus[o + 3] = Math.round(255 * ganz);
    }
  }
}
const nah3 = f => f.zoom ? [f.zoom, ...(f.mit || [])] : [];  // was von nahem zu sehen ist: ein Teil, oder alle, aus denen es besteht
const kenn3 = t => JSON.stringify({ ...t, lauf: undefined, tempo: undefined });  // dasselbe Teil, auch wenn Claude erst jetzt sagt, wie es sich bewegt
const LAUF_MS = 60000, LAUF_W = Math.PI / 3, ZU_LANGSAM = .045;  // so lange läuft es, so schnell dreht es sich (eine Runde in 6 s), und ab so viel Zeit je Bild rechnet es gröber
const weich3 = u => u * u * (3 - 2 * u), SCHWUNG = .3, SCHWUNG_S = 9, ANFANG = .9, RUNDE_MS = 6500;  // so weit und so lange schwingt es hin und her
// Die Zeit dieses Bildes, für alles in ihm dieselbe. performance.now() sagt, wann das Programm dazu kam, einmal eine, einmal vier Millisekunden später: Bei 144 Hz lief es damit jedes Bild anders schnell
const uhr3 = () => { const jetzt = performance.now(), bild = Number(document.timeline?.currentTime); return bild > jetzt - 100 && bild < jetzt + 50 ? bild : jetzt; };
const wer3 = (t, i) => t.t.text ? 'n' + t.t.text + t.t.art : 'z' + i + t.t.art;  // wer ist wer, vor und nach einem Umbau
let zuletzt3 = null;  // wie das letzte Modell stand, als es von der Tafel ging
TAFEL.karteDa = () => { if (maler3 === undefined && versuch3 && verlust3 < 3) wecke3(0); };  // die Figur hat ihre Fläche zurück
Object.assign(TAFEL, { async modell(g, f, still, vorher) {  // vorher: Dasselbe Modell steht schon und wird nur anders gezeigt
  if (!vorher && f.steht) { const alt = [...tafel.children].findLast(e => e !== g && e.modell && e.modell.stand().titel === f.steht); vorher = alt ? alt.modell.stand() : zuletzt3 && zuletzt3.titel === f.steht ? zuletzt3 : undefined; }
  const m = masse(f, g, 34), oben = await ueberschrift(g, f, m, vorher ? () => true : still); if (!g.isConnected) return;  // inzwischen einzeln weggenommen oder verblasst
  const M = maler(); if (!M) { await inStuecken3(vorbau3(f.teile), () => g.isConnected); if (!g.isConnected) return; }
  const o = new Modell(f), sofort = still(); let gesucht = vorher && vorher.gesucht || 0;
  if (f.blick_frei && (M || o.leicht()) && !(vorher && vorher.frei && f.teile.length < 1.6 * gesucht)) { if (M) o.drehHin(M); else if (!await inStuecken3(o.drehungen3(null), () => g.isConnected)) return; gesucht = f.teile.length; } else { if (f.blick_frei && vorher) o.dreh = vorher.basis; if (M) o.stellen(M); else if (!await inStuecken3(o.stellen3(null), () => g.isConnected)) return; } o.mittig();  // wächst es, schaut man weiter von derselben Seite
  let basis = o.dreh;
  // Was aus feineren Teilen besteht (gruppe), trägt von weitem einen gemeinsamen Namen und erst von nahem den jedes Teils: Sonst stünden zu viele Wörter da
  const gruppe3 = t => { const n = (t.t.gruppe || [])[0]; return n && n.includes(', ') && o.teile.some(v => v.t.text && v.t.gruppe && v.t.gruppe[0] === n) ? '' : n; };  // "Stundenzeiger, Minutenzeiger, Sekundenzeiger" auf einem Schild zeigte nur auf einen davon: Dann behält jedes Teil sein eigenes
  const ganze = new Map(); if (!f.zerlegt) for (const t of o.teile) { const n = gruppe3(t); if (n && !(ganze.get(n)?.weit >= t.weit)) ganze.set(n, t); }
  // Auf einer Fläche steht der Name wie ein Fähnchen über seiner Stelle und geht beim Drehen mit; die Fläche selbst heisst klein unter dem Bild, oder an ihrem Rand, wenn es mehrere sind. Sonst stehen die Namen links und rechts
  const land3 = f.teile.some(t => t.art === 'flaeche') && !f.zerlegt && f.teile.filter(t => t.text && t.art !== 'flaeche').length < 10;
  const eine3 = f.teile.filter(t => t.art === 'flaeche').length < 2;
  const namen = [...o.teile.filter(t => t.t.text && !(t.t.art === 'flaeche' && f.titel && t.t.text === f.text)).map(t => ({ t, text: t.t.text, nur: gruppe3(t) && !f.zerlegt ? 'nah' : '' })), ...[...ganze].map(([text, t]) => ({ t, text, nur: 'fern' }))].map(n => ({ ...n, fahne: land3 && !(eine3 && n.t.t.art === 'flaeche'), unter: land3 && eine3 && n.t.t.art === 'flaeche', auf: 0 })), wieViele = namen.filter(n => n.nur !== 'nah').length;
  const gr = klemme(m.gr * (wieViele > 12 ? .72 : wieViele > 7 ? .85 : 1), 12 * gross(), Math.max(m.gr, 12 * gross())), war3n = n => vorher && vorher.namen ? vorher.namen[n.nur + n.text] : undefined;
  for (const n of namen) {  // ein langer Name steht in zwei Zeilen, statt klein zu werden
    n.c = el('g', { class: 'f-' + (n.t.t.farbe || f.farbe || (n.fahne ? 'weiss' : 'grau3')) }, g); const klasse = n.unter ? 'klein hof' : 'bunt hof name3'; n.el = schrift(n.c, n.text, klasse); n.b = breit(n.el) * gr; n.zeilen = [n.el];
    const mitte = [...n.text.matchAll(/[ -]/g)].map(q => q.index + 1).sort((p, q) => Math.abs(p - n.text.length / 2) - Math.abs(q - n.text.length / 2))[0]; if (!n.unter && mitte && n.b > Math.max(m.b * .24, 7 * gr)) { n.el.remove(); n.el = el('g', {}, n.c); n.zeilen = [n.text.slice(0, mitte), n.text.slice(mitte)].map(z => schrift(n.el, z.trim(), klasse)); n.b = Math.max(...n.zeilen.map(breit)) * gr; }
    n.worte = n.zeilen.length > 1 ? [n.text.slice(0, mitte), n.text.slice(mitte)] : [n.text]; n.hoch = n.zeilen.length * 1.15 * gr; n.stelle = (x, y, anker, platz) => n.zeilen.forEach((z, i) => stelleText(z, x, y + (i - (n.zeilen.length - 1) / 2) * 1.15 * gr, gr, anker, platz)); n.zeige = () => { for (const z of n.zeilen) z.style.clipPath = 'none'; }; n.el.style.opacity = 0;
  }
  const seitlich = namen.filter(n => !n.fahne && !n.unter), zuerst3 = Math.max(0, ...seitlich.map(n => n.b)), spalte = seitlich.length ? Math.min(zuerst3 + 1.4 * gr, m.b * .3) : 0, links = seitlich.length > 2 ? spalte : 0, hoch3 = m.y + m.h - oben, fuss3 = namen.some(n => n.unter) ? 1.3 * gr : 0, achse3 = land3 && f.achsen ? 1.5 * gr : 0;
  // Ein breiter Körper bekommt die Namen oben und unten in einer Reihe: Dann hat er die ganze Breite. Einmal so, bleibt es so, solange es geht
  const hoeher = [...seitlich].sort((a, d) => o.bild(a.t.ort, o.dreh)[1] - o.bild(d.t.ort, o.dreh)[1]), lang3 = l => l.reduce((s, n) => s + n.b + 1.5 * gr, 0), eng3 = m.b * .97, teilung = seitlich.length < 4 && lang3(hoeher) < eng3 ? hoeher.length : [...hoeher.keys()].filter(i => i && lang3(hoeher.slice(0, i)) < eng3 && lang3(hoeher.slice(i)) < eng3).sort((a, d) => Math.abs(a - hoeher.length / 2) - Math.abs(d - hoeher.length / 2))[0];
  const reihe3 = teilung === undefined ? 0 : mass3(o, m.b, hoch3 - (teilung < hoeher.length ? 3.8 : 1.9) * gr) / mass3(o, Math.max(m.b - links - spalte, 40), hoch3), quer3 = !land3 && !ganze.size && seitlich.length > 0 && seitlich.every(n => n.zeilen.length < 2) && reihe3 > (vorher ? vorher.quer ? 1 : 1.35 : 1.1) * (seitlich.length < 3 ? .8 : 1);  // zwei Namen stünden sonst beide rechts, und der Strich zum linken Teil liefe über alles
  if (quer3) hoeher.forEach((n, i) => { n.fahne = true; n.reihe = i < teilung ? 0 : 1; });
  const fahnen = namen.filter(n => n.fahne), kopf3 = fahnen.length ? 1.9 * gr : 0, unten3 = quer3 ? teilung < hoeher.length ? 1.9 * gr : 0 : fuss3 + achse3, y0 = oben + kopf3, hh = Math.max(hoch3 - kopf3 - unten3, 40);
  const weit3 = Math.max(quer3 ? m.b : m.b - links - spalte - 2 * achse3, 40), bb = seitlich.length && !quer3 ? Math.min(weit3, 2 * o.halb[0] * mass3(o, weit3, hh) / .975 + 1.6 * gr) : weit3, mal = mass3(o, bb, hh);  // die Namen stehen neben dem Bild und nicht am Rand der Tafel
  const x0 = m.x + (quer3 ? 0 : links + achse3) + (weit3 - bb) / 2, mx = x0 + bb / 2, my = y0 + hh / 2;
  const halter = el('foreignObject', { x: x0, y: y0, width: bb, height: hh }, g), c = document.createElement('canvas'), dichte = Math.min(devicePixelRatio || 1, 2), k = c.getContext('2d'); g.prepend(halter);
  c.width = Math.round(bb * dichte); c.height = Math.round(hh * dichte); Object.assign(c.style, { width: bb + 'px', height: hh + 'px', display: 'block' }); halter.append(c); c.addEventListener('contextrestored', () => { if (g.modell) g.modell.neu(); });  // auch dieses Bild liegt auf der Karte: Stirbt ihr Prozess, ist es leer, bis man es nochmals malt
  const ueber = Math.min(2, 2400 / Math.max(c.width, c.height)), b = Math.round(c.width * ueber), h = Math.round(c.height * ueber);
  const fein = Math.max(1, dichte * ueber * .8); o.fein = fein; o.breit3 = b; if (!M) { const a = vorher && vorher.bild; if (a) { const s = Math.min(c.width / a.width, c.height / a.height); k.drawImage(a, (c.width - a.width * s) / 2, (c.height - a.height * s) / 2, a.width * s, a.height * s); } o.notbild(k, c.width, c.height); }  // bis das neue da ist, steht das bisherige
  const standbild = async () => {  // von einer anderen Seite: Dann zeigen auch die Namen woanders hin
    const nr = o.auftrag3 = (o.auftrag3 || 0) + 1; if (!await inStuecken3(o.stellen3(null), () => o.auftrag3 === nr && starr && g.isConnected)) return; o.fein = fein; o.notbild(k, c.width, c.height); zeig(o.dreh);
  };
  // Namen links und rechts, in der Reihenfolge ihrer Teile: So kreuzen sich die Bezugslinien nicht
  const ort = t => { const [x, y] = o.bild(t.ort, o.dreh); return [mx + x * mal, my + y * mal]; }, passen = Math.max(1, Math.floor(hh / (1.3 * gr)));
  const seite3 = n => vorher && vorher.namen && Math.abs(o.dreh - vorher.basis) < .3 ? vorher.namen[n.nur + n.text]?.s : undefined;  // wer schon einen Namen hat, behält ihn auf seiner Seite
  const teilen = (schar, mx) => {  // links oder rechts? mx: die Mitte dessen, was dann zu sehen ist
    const seiten = [[], []]; for (const n of [...schar].sort((a, d) => (seite3(a) === undefined) - (seite3(d) === undefined) || Math.abs(ort(d.t)[0] - mx) - Math.abs(ort(a.t)[0] - mx))) { const war = links < gr ? undefined : seite3(n), s = links < gr ? 1 : war ?? (ort(n.t)[0] >= mx ? 1 : 0); seiten[links >= gr && (seiten[s].length >= passen || war === undefined && seiten[s].length > seiten[1 - s].length + 2) ? 1 - s : s].push(n); } return [...seiten.entries()];
  };
  const untereinander = (l, wo, setze) => {  // jeder Name auf der Höhe seines Teils, und wo sie zusammenstiessen, dicht untereinander
    const platz = l.map(n => n.hoch + .3 * gr), voll = platz.reduce((s, v) => s + v, 0), eng = Math.min(1, (hh + .4 * gr) / Math.max(voll, 1)), ys = []; let y = y0 - .2 * gr;
    l.forEach((n, i) => { ys[i] = Math.max(y + platz[i] * eng / 2, wo(n)); y = ys[i] + platz[i] * eng / 2; }); y = y0 + hh + .2 * gr; for (let i = l.length - 1; i >= 0; i--) { ys[i] = Math.min(ys[i], y - platz[i] * eng / 2); y = ys[i] - platz[i] * eng / 2; setze(l[i], ys[i]); }
  };
  const nahe = [...ganze.keys()].map(k => seitlich.filter(n => n.nur === 'nah' && n.t.t.gruppe[0] === k)).filter(l => l.length);
  for (const [s, l] of quer3 ? [] : [...teilen(seitlich.filter(n => n.nur !== 'nah'), mx), ...nahe.flatMap(l => teilen(l, l.reduce((s, n) => s + ort(n.t)[0], 0) / l.length))]) {
    l.sort((a, d) => ort(a.t)[1] - ort(d.t)[1]); untereinander(l, n => ort(n.t)[1], (n, y) => { n.y = y; });
    for (const n of l) { n.s = s; n.y0 = n.y; n.x = n.x0 = s ? x0 + bb + .55 * gr : x0 - .55 * gr; n.stelle(n.x, n.y, s ? 'start' : 'end', spalte - .8 * gr); n.faden = ['k', 's'].map(q => el('path', { class: q + ' bezug' }, n.c)); n.punkt = el('circle', { class: 'ziel', r: Math.max(3.4, .17 * gr) }, n.c); n.c.append(n.el); }
  }
  // Die Fähnchen: auf einer Fläche jedes über seiner Stelle, und wo zwei zusammenstiessen, das hintere höher; an einem breiten Körper in einer Reihe oben oder unten. Sie gleiten, sonst sprängen sie beim Drehen
  let tiefe = 0;  // wie nah er an einem Teil ist: 0 ganz zu sehen, 1 von nahem
  const hisse = (dreh, gross, dt) => {
    const da = (tiefe > .5 ? [] : achsen3).map(a => { const { tx, ty } = achsort3(a, dreh, gross); return { x: tx, y: ty, b: a.b, h: 1.2 * gr }; }), q = dt === undefined ? 1 : 1 - Math.exp(-9 * dt); let regt = false;
    for (const n of fahnen) { const [x, y] = o.bild(n.reihe === undefined ? V.dazu(hin3(o.lage(n.t), o.spitze(n.t)), o.neben(n.t)) : o.ziel(n.t), dreh); n.px = mx + x * gross; n.py = my + y * gross; }
    for (const r of [0, 1]) {
      const l = fahnen.filter(n => n.reihe === r && (n.t.sicht ?? 1) > .01).sort((a, d) => a.px - d.px); let x = m.x - .75 * gr; for (const n of l) { n.x2 = Math.max(x + n.b / 2 + .75 * gr, n.px); x = n.x2 + n.b / 2 + .75 * gr; }
      x = m.x + m.b + .75 * gr; for (const n of [...l].reverse()) { n.x2 = Math.min(n.x2, x - n.b / 2 - .75 * gr); x = n.x2 - n.b / 2 - .75 * gr; n.y = r ? m.y + m.h - .7 * gr : oben + .7 * gr; const v = (n.x ??= n.x2); n.x = v + (n.x2 - v) * q; regt ||= Math.abs(n.x2 - n.x) > .4; }
    }
    for (const n of fahnen.filter(n => n.reihe === undefined).sort((a, d) => d.py - a.py)) {
      const hb = n.b / 2, trifft = (x, y) => da.find(d => Math.abs(d.x - x) < (d.b + n.b) / 2 + .5 * gr && Math.abs(d.y - y) < (d.h + n.hoch) / 2 + .1 * gr); const lot = klemme(n.px, m.x + hb, m.x + m.b - hb); let x = lot, y = n.py - 1.4 * gr - n.hoch / 2;
      for (let r = 0; r < fahnen.length; r++) { const stoss = trifft(x, y); if (!stoss) break; y = stoss.y - (stoss.h + n.hoch) / 2 - .15 * gr; }
      if (y < oben + n.hoch / 2) { y = oben + n.hoch / 2; const stoss = trifft(x, y); if (stoss) x = klemme(stoss.x + (n.px < stoss.x ? -1 : 1) * ((stoss.b + n.b) / 2 + .5 * gr), m.x + hb, m.x + m.b - hb); }  // oben ist kein Platz mehr: daneben
      if ((n.t.sicht ?? 1) > .01) da.push({ x, y, b: n.b, h: n.hoch }); const soll = n.py - y; n.hub ??= soll; n.hub += (soll - n.hub) * q; n.seit ??= x - lot; n.seit += (x - lot - n.seit) * q; regt ||= Math.abs(soll - n.hub) + Math.abs(x - lot - n.seit) > .4; n.x = lot + n.seit; n.y = n.py - n.hub;
    }
    return regt;
  };
  // Was die beiden Richtungen der Ebene bedeuten: ein kurzer Pfeil am Rand, dorthin, wo es mehr wird
  const grund3 = achse3 && o.teile.find(t => t.t.art === 'flaeche'), achsen3 = !grund3 ? [] : f.achsen.map((text, i) => {
    if (!text) return null; const [a, b] = [grund3.l, grund3.h], S = 96, H = grund3.t.hoehen, h = H[H.length - S + i * S / 4], M = V.mal(V.dazu(a, b), .5), r = i ? [0, 0, a[2] - M[2]] : [b[0] - M[0], 0, 0], y = grund3.m.p.reduce((s, p) => { const d = V.lang(V.weg([p[0], 0, p[2]], [M[0] + r[0], 0, M[2] + r[2]])); return d < s[0] ? [d, p[1]] : s; }, [1e9, 0])[1], c = el('g', { class: 'f-neben' }, g);
    const p = [M[0], y, M[2]], t = schrift(c, text, 'klein hof'), g3 = Math.max(gr * .86, 12 * gross()), b3 = breit(t) * g3; t.style.clipPath = 'none'; stelleText(t, 0, 0, g3, 'middle'); return { p: V.dazu(p, r, 1.03), q: V.dazu(p, r, 1.16), t, c, b: b3, s: el('path', { class: 's duenn' }, c) };
  }).filter(a => a);
  const achsort3 = (a, dreh, gross) => { const [x, y, x2, y2] = [a.p, a.q].flatMap(p => { const [x, y] = o.bild(p, dreh); return [mx + x * gross, my + y * gross]; }), w = Math.atan2(y2 - y, x2 - x), hin = x2 + Math.cos(w) * (a.b / 2 + .4 * gr), tx = klemme(hin, m.x + a.b / 2, m.x + m.b - a.b / 2), eng = Math.min(Math.abs(hin - tx) / gr, 1) * (Math.sin(w) < 0 ? -.8 : .8) * gr; return { x, y, x2, y2, w, tx, ty: klemme(y2 + Math.sin(w) * .9 * gr + eng, oben + .5 * gr, m.y + m.h - .5 * gr) }; };  // am Rand der Tafel steht es unter der Spitze statt daneben
  const richte = (dreh, gross) => { for (const a of achsen3) { a.c.style.opacity = 1 - tiefe; const { x, y, x2, y2, w, tx, ty } = achsort3(a, dreh, gross); a.s.setAttribute('d', `M${x.toFixed(1)},${y.toFixed(1)}L${x2.toFixed(1)},${y2.toFixed(1)}` + spitzeVon(x2, y2, w, .42 * gr)); a.t.style.translate = `${tx.toFixed(1)}px ${ty.toFixed(1)}px`; } };
  for (const n of fahnen) { n.faden = ['k', 's'].map(q => el('path', { class: q + ' bezug fahne' }, n.c)); n.punkt = el('circle', n.reihe === undefined ? { r: 0 } : { class: 'ziel', r: Math.max(3.4, .17 * gr) }, n.c); n.c.append(n.el); }
  if (fahnen.length) { hisse(o.dreh, mal); for (const n of fahnen) { n.x0 = n.x; n.y0 = n.y; n.stelle(n.x, n.y, 'middle'); } }
  for (const n of namen) if (n.unter) { n.x = n.x0 = mx; n.y = n.y0 = Math.min(m.y + m.h - .6 * gr, my + o.halb[1] * mal + achse3 + .8 * gr); n.faden = []; n.punkt = el('circle', { r: 0 }, n.c); stelleText(n.el, n.x, n.y, Math.max(gr * .86, 12 * gross()), 'middle', m.b); }
  // Es läuft: L.zuege sagt je Zug, wie weit und wie schnell er ist. Nach einem Umbau (rot, aufgeschnitten, ein Teil mehr) geht es dort weiter, wo es war
  const alt3 = f.lauf && !vorher && sofort ? [...tafel.children].findLast(e => e !== g && e.modell && e.modell.stand().titel === f.text)?.modell.stand() || (zuletzt3 && zuletzt3.titel === f.text ? zuletzt3 : null) : vorher;  // sofort: Die Tafel zieht nur um
  const L = alt3 && alt3.lauf || { zuege: {}, zu: 0, bis: 0, tempo: 1 }; let grob = 1, lahm = 0, zaehe = 0;
  const uebergib = () => {  // Ein neuer Plan, oft mit anderen Verhältnissen (ein schnelleres Rad kam dazu): Jedes Teil dreht dort weiter, wo es steht
    const alt = L.wer || {}, zuege = { ...L.zuege }, neu = {}, da = [], stand = [], rund = Math.PI * 2; L.wer = {};
    o.alle.forEach((t, i) => { const k = wer3(t, i), p = t.p, v = alt[k]; L.wer[k] = 0; if (!p || !p.um || p.bahn) return; L.wer[k] = p; if (v === 0 && !p.schwingt) stand.push(p); if (v && zuege[v.zug] && !v.schwingt === !p.schwingt) da.push([t, p, v, zuege[v.zug]]); });
    for (const [, p, v, z] of da) if (!p.schwingt && !neu[p.zug] && Math.abs(p.w) > 1e-6) { const q = v.w / p.w, grenze = Math.max(Math.abs(z.v), z.soll, 1); neu[p.zug] = { ...z, w: z.w * q, v: klemme(z.v * q, -grenze, grenze) }; }  // das erste gibt den Ton an
    Object.assign(L.zuege, neu); const jetzt = zuege3(); for (const nr of Object.keys(L.zuege)) if (!jetzt.includes(+nr)) delete L.zuege[nr];
    const hin = (p, weit) => { const teilung = rund / (p.z || 1); p.rest = weit - Math.round(weit / teilung) * teilung; };
    for (const p of stand) if (L.zuege[p.zug]) hin(p, -p.w * L.zuege[p.zug].w);  // stand bisher still
    for (const [t, p, v, z] of da) {  // was jetzt anders greift als vorher, gleitet hinüber (treibe), höchstens um eine halbe Zahnteilung
      const w = (L.zuege[p.zug] || z).w; if (p.schwingt) { p.ab = v.w * z.w + (v.ab || 0) - p.w * w; continue; }
      hin(p, v.w * z.w + (v.rest || 0) - p.w * w);
    }
  };
  const zuege3 = () => [...new Set((o.plan || []).filter(p => p).map(p => p.zug))];
  if (f.lauf) { o.plane(f.lauf.plan); const alle = Object.values(L.zuege), vor = alle.length && alle.every(z => z.soll) ? alle[0] : { w: 0, v: 0, soll: 0 }; if (o.plan) uebergib(); for (const nr of zuege3()) L.zuege[nr] ||= { ...vor };  // läuft alles, läuft auch mit, was gerade dazukam
    if (alt3) [o.weite, o.seite] = alt3.platz; o.raum = o.plan ? o.platz() : [1, [0, 0, 0]]; o.bewege(Object.fromEntries(Object.entries(L.zuege).map(([z, q]) => [z, q.w]))); }
  const rege = () => !!o.plan && (o.anteil > .004 || Object.values(L.zuege).some(z => z.v || z.soll));
  const treibe = jetzt => {  // einen Schritt weiter, sanft anlaufend und auslaufend; ruft jedes Bild auf, auch das eines Umbaus
    if (!o.plan) return; const dt = klemme((jetzt - L.zu) / 1000, 0, .1), nach = k => 1 - Math.exp(-k * dt); L.zu = jetzt; if (ruhig || document.body.classList.contains('foto')) return;  // fürs Foto hält es still
    if (dt) L.takt = L.takt ? L.takt + (Math.min(dt, .05) - L.takt) * .06 : Math.min(dt, .05);  // so lange dauert ein Bild, geglättet: Daran misst sich die Grenze, sonst liefe es an ihr in jedem Bild anders schnell
    const an = jetzt < L.bis, phase = {}; let laeuft3 = false;
    for (const [nr, z] of Object.entries(L.zuege)) { const soll = an ? z.soll : 0; if (!an) z.soll = 0; z.v += (soll - z.v) * nach(soll ? 1.8 : z.halt ? 8 : 1.4); if (Math.abs(soll - z.v) < .01) z.v = soll; z.w += Math.sign(z.v) * Math.min(Math.abs(z.v) * LAUF_W, o.hoechstens(nr) / (L.takt || 1 / 60)) * dt; phase[nr] = z.w; laeuft3 ||= soll > 0; }
    o.anteil += ((laeuft3 ? 1 : 0) - o.anteil) * nach(4); if (!laeuft3 && o.anteil < .01) o.anteil = 0; for (const t of o.alle) if (t.p && t.p.rest) t.p.rest = Math.abs(t.p.rest) < 1e-4 ? 0 : t.p.rest * (1 - nach(5)); const q = nach(2.5); o.weite += (o.raum[0] - o.weite) * q; o.seite = V.dazu(V.mal(o.seite, 1 - q), o.raum[1], q); o.bewege(phase);
  };
  let wehen = false, wehte = 0;  // rückt gerade noch ein Fähnchen? wann das letzte Bild war
  let starr = !M, gewollt = null;  // ohne Grafikkarte steht das Bild, dann stehen auch die Namen. gewollt: was laufen soll, sobald es wieder geht
  const zeig = dreh => {
    if (!g.isConnected) return;  // von der Tafel weg: nichts mehr auf die Grafikkarte legen, sonst bliebe es dort liegen
    o.fern3 = 1 - tiefe; treibe(uhr3()); const A = starr ? null : maler();  // ging die Grafikfläche verloren, baut dieses Bild eine neue
    if (A) {
      const [d0, d1] = [o.durchVon, o.durch].map(d => d || new Set()), w = d0.size === d1.size && [...d0].every(t => d1.has(t)) ? 1 : o.glas ?? 1, [bb, hb] = [b, h].map(v => Math.round(v * grob)), lege = (durch, deckt, art) => { o.fein = Math.max(1, fein * grob); o.male(A, bb, hb, dreh, durch); if (A.gl.isContextLost()) return; if (art === 'copy') k.clearRect(0, 0, c.width, c.height); k.globalAlpha = deckt; k.globalCompositeOperation = art === 'copy' ? 'source-over' : art; k.imageSmoothingQuality = 'high'; k.drawImage(A.c, 0, A.h - hb, bb, hb, 0, 0, c.width, c.height); k.globalAlpha = 1; k.globalCompositeOperation = 'source-over'; };
      if (w >= 1) lege(o.durch, 1, 'copy'); else { lege(d0, 1 - w, 'copy'); if (w > 0) lege(o.durch, w, 'lighter'); }  // Hüllen vor dem Teil werden weich zu Glas
    }
    else if (starr || maler3 === null || versuch3 > GEDULD3) { if (!starr) { starr = true; ohneLupe(); standbild(); } dreh = o.dreh; }  // sonst startet die Karte eben neu: Das alte Bild bleibt so lange stehen
    o.jetzt = dreh; const gross = mal * (o.nah ?? 1) * o.lupe * o.blick()[0], jetzt = uhr3(); wehen = fahnen.length > 0 && hisse(dreh, gross, ruhig || !wehte ? undefined : klemme((jetzt - wehte) / 1000, 0, .1)); wehte = jetzt; richte(dreh, gross);
    for (const n of namen) {
      if (n.fahne) { const hb = Math.max(n.b / 2 - .3 * gr, 0), auf = n.auf * (n.nur === 'nah' ? tiefe : n.nur ? 1 - tiefe : 1) * (n.t.sicht ?? 1) * klemme(n.t.da * 1.4 - .4, 0, 1), d = `M${klemme(n.px, n.x - hb, n.x + hb).toFixed(1)},${(n.y + (n.reihe ? -1 : 1) * (n.hoch / 2 + .08 * gr)).toFixed(1)}L${n.px.toFixed(1)},${(n.py - (n.reihe === undefined ? 1 : 0)).toFixed(1)}`; for (const q of n.faden) { q.setAttribute('d', d); q.style.opacity = auf * (n.t.hell * .6 + .2) * (n.t.verdeckt ? .5 : .9); } n.punkt.setAttribute('cx', n.px); n.punkt.setAttribute('cy', n.py); n.punkt.style.opacity = auf * n.t.hell; n.el.style.translate = `${(n.x - n.x0).toFixed(2)}px ${(n.y - n.y0).toFixed(2)}px`; n.el.style.opacity = auf * (.25 + .75 * n.t.hell); continue; }
      if (n.unter) { n.el.style.opacity = n.auf * (.25 + .75 * n.t.hell); continue; }
      const [x, y] = o.bild(o.ziel(n.t), dreh), zx = mx + x * gross, zy = my + y * gross, ax = n.x + (n.s ? -1 : 1) * .25 * gr, bx = n.x + (n.s ? -1 : 1) * .9 * gr, d = `M${ax.toFixed(1)},${n.y.toFixed(1)}L${bx.toFixed(1)},${n.y.toFixed(1)}L${zx.toFixed(1)},${zy.toFixed(1)}`;
      const auf = n.auf * (n.nur === 'nah' ? tiefe : n.nur ? 1 - tiefe : 1) * (n.t.sicht ?? 1) * klemme(n.t.da * 1.4 - .4, 0, 1); for (const q of n.faden) { q.setAttribute('d', d); q.style.opacity = auf * (n.t.hell * .6 + .2) * (n.t.verdeckt ? .5 : 1); } n.punkt.setAttribute('cx', zx); n.punkt.setAttribute('cy', zy); n.punkt.style.opacity = auf * n.t.hell; n.el.style.opacity = auf * (.25 + .75 * n.t.hell);
    }
  };
  // Einmal ganz herum: Sagt er unterwegs nochmals "Dreh es", kommt eine Runde dazu, und es dreht im selben Schwung weiter
  let runde = null, bogen = 0, schwung = 0, rest3 = 0, war3 = null, eile3 = 0;  // eile3: wie schnell es sich gerade dreht, Bogenmass je Millisekunde
  const herum = jetzt => { const { ab, lang, von, bis, v } = runde, u = klemme((jetzt - ab) / lang, 0, 1); return [von + (bis - von) * weich3(u) + v * lang * u * (1 - u) ** 2, u, ((bis - von) * 6 * u * (1 - u) + v * lang * (1 - u) * (1 - 3 * u)) / lang]; };
  let laeuft = 0, zaeh = 0, tot = false, ab = uhr3(), bis = ab + (sofort ? 0 : f.dreht === false ? 0 : 28000), vor = 0, gebaut = sofort || ruhig || !!vorher;
  const waechst = jetzt => {  // was neu dazukommt, wächst an seinen Platz, noch während alles andere Platz macht: Bis zum nächsten Teil ist es fertig
    if (!wachs) return false; let fertig = true;
    dazu3.forEach((t, i) => { const q = klemme((jetzt - wachs - i * 180) / 520, 0, 1); t.da = q >= 1 ? 1 : 1 - Math.exp(-6.5 * q) * Math.cos(9 * q); fertig &&= q >= 1; }); if (fertig) wachs = 0; return !fertig;
  };
  const schwinge = ms => { rest3 = schwung; ab = uhr3(); bis = ab + ms; };  // von neuem hin und her, aus der Lage heraus, in der es gerade ist
  const takt = jetzt => {
    laeuft = 0; if (tot) return; if (!g.isConnected) { o.frei(); return; } const dt = klemme((jetzt - vor) / 1000, 0, .1), nach = k => 1 - Math.exp(-k * dt); vor = jetzt; let unruhig = false; if (dt <= .07) zaeh = Math.max(0, zaeh - .2); else if (++zaeh >= 12) { zaeh = 0; bis = Math.min(bis, jetzt + 3000); }  // zu langsam für eine weiche Bewegung: dann lieber ruhig stehen
    for (const t of o.teile) { const d = t.soll - t.hell; if (Math.abs(d) > .004) { t.hell += d * nach(7); unruhig = true; } else t.hell = t.soll; }
    if (waechst(jetzt)) unruhig = true;
    if (rege()) {  // zu langsam: erst gröber rechnen, und hilft das nicht, läuft es bald aus
      unruhig = true; if (dt <= ZU_LANGSAM) lahm = Math.max(0, lahm - .2); else if (++lahm > 8) { lahm = 0; if (grob > .6) grob *= .75; else if (++zaehe > 2) L.bis = Math.min(L.bis, jetzt + 3000); }
    } else if (grob < 1) { grob = 1; unruhig = true; }  // im Stehen wieder ganz scharf
    if (flug) { const p = klemme((jetzt - flug.ab) / flug.lang, 0, 1); fliegt(p); if (p >= 1) { flug.fertig(); flug = null; } else unruhig = true; }
    const rest = klemme((bis - jetzt) / 3000, 0, 1), an = klemme((jetzt - ab) / 1500, 0, 1), huelle = ruhig ? 0 : weich3(rest) * weich3(an); schwung = SCHWUNG * Math.sin((jetzt - ab) / 1000 / SCHWUNG_S * Math.PI * 2) * huelle + rest3 * (1 - weich3(an));
    let [dreht, r] = runde ? herum(jetzt) : [0, 1]; if (r >= 1) { runde = null; dreht = 0; }
    bogen += ((r < .82 ? 1 : 0) - bogen) * nach(3.4); if (r >= 1 && bogen < .004) bogen = 0; else unruhig = true;  // dabei etwas weiter weg und die Namen blasser
    if (o.rundum) { o.nah = 1 - (1 - o.rundum) * bogen; if (!bogen) o.rundum = 0; } for (const n of namen) if (gebaut) n.auf = n.fahne || n.unter ? 1 : 1 - .9 * bogen;  // ein Fähnchen geht mit, die anderen zeigten daneben
    const w3 = o.dreh + schwung + dreht; eile3 = war3 ? (w3 - war3[0]) / Math.max(jetzt - war3[1], 1) : 0; war3 = [w3, jetzt]; zeig(w3); unruhig ||= wehen;
    if (!gebaut || r < 1 || rest > 0 && !ruhig && !starr || unruhig) laeuft = requestAnimationFrame(takt);
  };
  // Die Lupe: Er fliegt zu einem Teil hin, der Rest tritt zurück, und was davor liegt, wird durchsichtig. nrn leer: wieder ganz zu sehen
  let flug = null, wachs = 0; const ganz = o.teile.map(t => [t.ort, t.verdeckt]), rahmen3 = w => { const r = 'transparent, #000 ' + (7 * w).toFixed(2) + '%, #000 ' + (100 - 7 * w).toFixed(2) + '%, transparent'; Object.assign(c.style, w > .01 ? { maskImage: `linear-gradient(90deg, ${r}), linear-gradient(${r})`, maskComposite: 'intersect' } : { maskImage: '', maskComposite: '' }); };
  const ohneLupe = () => {  // die Grafikkarte ist weg: Das Standbild zeigt immer das Ganze, dann müssen auch die Namen dorthin zeigen
    flug = runde = null; tiefe = f.zoom = 0; o.durchVon = o.durch = new Set(); o.wo = o.mitte; o.lupe = o.nah = 1; rahmen3(0); for (const t of o.teile) { t.sicht = t.hell = t.soll = 1; t.verdeckt = false; } for (const n of namen) { n.y = n.y0; n.el.style.translate = ''; }
  };
  const fliegt = p => {
    const w = weich3(p), { von, nach } = flug; o.lupe = von.lupe * (nach.lupe / von.lupe) ** w; const s = Math.abs(nach.lupe / von.lupe - 1) < .02 ? 1 - w : (1 / o.lupe - 1 / nach.lupe) / (1 / von.lupe - 1 / nach.lupe);  // so läuft das Teil gerade auf die Mitte zu
    o.wo = V.dazu(nach.wo, V.mal(V.weg(von.wo, nach.wo), s)); o.glas = w; tiefe = von.tiefe + (nach.tiefe - von.tiefe) * w; rahmen3(tiefe);
    o.teile.forEach((t, i) => { t.ort = V.dazu(V.mal(von.orte[i][0], 1 - w), V.mal(nach.orte[i][0], w)); t.verdeckt = (w < .5 ? von : nach).orte[i][1]; t.sicht = von.sicht[i] + (nach.sicht[i] - von.sicht[i]) * w; });
    namen.forEach((n, i) => { n.y = von.y[i] + (nach.y[i] - von.y[i]) * w; n.el.style.translate = `0 ${(n.y - n.y0).toFixed(2)}px`; });
  };
  const lupe = (nrn, gleich) => {
    if (!g.isConnected) return false;
    const M = !starr && maler(), n = nrn.length && M ? o.nahe(M, nrn) : null; if (!n && !tiefe && !flug || !M) return !!n;
    const von = { wo: o.wo, lupe: o.lupe, tiefe, orte: o.teile.map(t => [t.ort, t.verdeckt]), sicht: o.teile.map(t => t.sicht ?? 1), y: namen.map(n => n.y) };
    const nach = n ? { ...n, tiefe: 1, sicht: n.sicht || o.teile.map(t => n.dabei.has(t) || t === n.wirt ? 1 : 0) } : { wo: o.mitte, lupe: 1, durch: new Set(), tiefe: 0, orte: ganz, sicht: o.teile.map(() => 1) };
    nach.y = namen.map(n => n.y0);
    if (n) for (const s of [0, 1]) {  // die Namen, die bleiben, rücken neben ihre Teile, in deren Reihenfolge: So kreuzen sich die Linien nicht
      const R = matrix3(o.dreh, o.neig), hoch = q => klemme(my - V.punkt(R[1], V.weg(nach.orte[o.teile.indexOf(q.t)][0], n.wo)) * mal * n.lupe, y0 + .6 * gr, y0 + hh - .6 * gr), da = seitlich.filter(q => q.s === s && q.nur !== 'fern' && nach.sicht[o.teile.indexOf(q.t)]).sort((a, b) => hoch(a) - hoch(b));
      untereinander(da, hoch, (q, y) => { q.y1 = nach.y[namen.indexOf(q)] = y; });
    }
    o.durchVon = o.durch; o.durch = nach.durch; for (const t of o.teile) t.soll = !n || n.dabei.has(t) ? 1 : t === n.wirt ? .75 : .22;
    flug = { von, nach, ab: uhr3(), lang: 1100, fertig: () => { o.durchVon = o.durch; } };
    if (gleich || ruhig) { fliegt(1); flug.fertig(); flug = null; for (const t of o.teile) t.hell = t.soll; zeig(o.dreh); } else los();
    return true;
  };
  const viertel = () => { basis = o.dreh += Math.PI / 2; standbild(); };  // "Dreh es" ohne Grafikkarte: jedes Mal ein Viertel weiter
  const los = () => { if (!laeuft) { vor = uhr3(); war3 = null; eile3 = 0; laeuft = requestAnimationFrame(takt); } };
  const steh = () => {  // "Stopp": Es dreht nicht fertig, es läuft in einer halben Sekunde aus und bleibt, wo es dann ist. Danach ist das seine Lage
    if (starr || ruhig || !laeuft || !runde && !(bis > uhr3())) return; const lang = 500, weit = eile3 * lang / 2;
    basis = o.dreh = (o.jetzt ?? o.dreh) + weit; schwung = rest3 = bis = 0; runde = { ab: uhr3(), lang, von: -weit, bis: 0, v: eile3 };
  };
  const lebe = () => {  // Die Karte zeichnet wieder: Aus dem Standbild wird, so wie es dasteht, ein Modell, und was man derweil von ihm wollte, kommt jetzt
    const M = starr && gebaut && !tot && maler(); if (!M) return; starr = false; o.auftrag3 = (o.auftrag3 || 0) + 1; o.stellen(M); schwung = 0; if (bis > uhr3()) schwinge(bis - uhr3());
    if (f.zoom) lupe(nah3(f)); if (gewollt && uhr3() - gewollt[1] < LAUF_MS) laufe(gewollt[0]); gewollt = null; los();
  };
  wache3.observe(tafel, { childList: true });
  const stand = () => ({ titel: f.text, dreh: o.jetzt ?? o.dreh, neig: o.neig, zerlegt: f.zerlegt, mal: mal * o.lupe * (o.nah ?? 1), wo: o.wo, echt: o.echt, teile: new Set(f.teile.map(kenn3)), nah: nah3(f), lauf: L, platz: [o.weite, o.seite], gesucht, frei: f.blick_frei, basis, bildmitte: [mx, my],
    namen: Object.fromEntries(namen.map(n => [n.nur + n.text, { x: n.x, y: n.y, s: n.s, auf: n.auf, hub: n.hub, reihe: n.reihe }])), quer: quer3, orte: Object.fromEntries(o.alle.map((t, i) => [wer3(t, i), { ort: t.ort, mitte: V.dazu(t.mitte, t.rutsch || [0, 0, 0]), weit: t.weit * t.da }])) });
  const laufe = d => {  // {an, plan, tempo, nur}: nur diese Züge; an false hält an
    if (!d) return; if (starr) { if (d.an === false && !d.nur) bis = 0; gewollt = [d, uhr3()]; return; } if (d.an === false && !d.nur) steh(); const ruht = !rege(); if (d.plan) { f.lauf = { plan: d.plan }; o.plane(d.plan); if (o.plan) uebergib(); o.raum = o.plan ? o.platz() : [1, [0, 0, 0]]; } if (!o.plan) return; const jetzt = uhr3(), da = zuege3(), nur = d.nur ? new Set(d.nur) : null;
    for (const nr of Object.keys(L.zuege)) if (!da.includes(+nr)) delete L.zuege[nr];
    for (const nr of da) { const z = L.zuege[nr] ||= { w: 0, v: 0, soll: 0 }; if (d.an === false) { if (!nur || nur.has(nr)) { z.soll = 0; z.halt = true; } } else if (d.weiter ? z.soll > 0 : !nur || nur.has(nr)) { z.soll = d.tempo || 1; z.halt = false; } else if (z.soll) z.soll = d.tempo || 1; }
    if (d.an !== false) { L.bis = jetzt + LAUF_MS; if (ruht) L.zu = jetzt; zaehe = lahm = 0; }
    if (ruhig) { const an = d.an !== false; for (const nr of da) if (an && L.zuege[nr].soll) L.zuege[nr].w += Math.min(.4, o.hoechstens(nr) * 5); o.anteil = an ? 1 : 0; [o.weite, o.seite] = o.raum; o.bewege(Object.fromEntries(da.map(nr => [nr, L.zuege[nr].w]))); zeig(o.jetzt ?? o.dreh); return; }  // ohne Bewegung: ein Stück weiter, und die Marken zeigen, wohin es geht
    los();
  };
  g.modell = {
    frei: () => { zuletzt3 = stand(); o.frei(); }, stand,
    neu: () => { if (starr) o.notbild(k, c.width, c.height); else if (!laeuft) zeig(o.jetzt ?? o.dreh); },  // hell oder dunkel hat gewechselt: dasselbe Bild in den anderen Farben
    wach: () => { if (starr) lebe(); else if (!laeuft) zeig(o.jetzt ?? o.dreh); },  // was stillsteht, liegt auf derselben Karte und zeichnete sich nach einem Verlust sonst nie mehr
    zoom: nrn => { f.zoom = nrn[0] || 0; f.mit = nrn.slice(1); lupe(nrn); },
    drehe: tempo => { if (starr) return viertel();
      const jetzt = uhr3(), schon = runde && herum(jetzt), lang = RUNDE_MS / (tempo || f.tempo || 1); if (tempo) { f.tempo = tempo; if (schon && schon[1] < 1 && !ruhig) { runde = { ...runde, ab: jetzt - schon[1] * lang, v: runde.v * runde.lang / lang, lang }; return; } }  // mitten in der Runde: von dort im neuen Tempo weiter
      if (ruhig) { basis = o.dreh += Math.PI / 2; zeig(o.dreh); return; }  // ohne Bewegung: eine Vierteldrehung weiter
      if (tiefe && f.zoom && maler()) { o.durch = new Set(o.durch); for (const w of [1, 2, 3, 4, 5]) for (const t of o.nahe(maler(), nah3(f), o.dreh + w * Math.PI / 3)?.durch || []) o.durch.add(t); o.durchVon = o.durch; }  // von nahem: Was auf der Runde davor käme, ist durchsichtig
      o.rundum = tiefe ? .8 : Math.max(.3, o.rundumMass()); const bisher = schon && schon[1] < 1 ? runde.bis - schon[0] : 0; runde = { ab: jetzt, lang: lang * (1 + bisher / Math.PI / 2), von: bisher ? schon[0] : 0, bis: (bisher ? runde.bis : 0) + Math.PI * 2, v: bisher ? schon[2] : 0 }; los(); },
    neueGroesse: async T => {  // Die Tafel wurde grösser oder kleiner: in dieser Grösse neu gerechnet, sonst wäre das Bild unscharf. Lage, Drehung und Lauf gehen weiter
      if (!g.isConnected) return; tot = true; cancelAnimationFrame(laeuft); laeuft = 0; const v = { ...stand(), bild: starr && c }, P = (x, y) => [T[0] * x + T[1], T[0] * y + T[2]], echt = (k, i) => { const e = i ? schirm.oben : schirm.links; return T[0] * (f[k] - e) + T[1 + i] * devicePixelRatio + e; };
      v.mal *= T[0]; v.bildmitte = P(...v.bildmitte); for (const n of Object.values(v.namen)) [n.x, n.y] = P(n.x, n.y);
      o.frei(); g.replaceChildren(); g.removeAttribute('transform'); g.lage = null; await TAFEL.modell(g, { ...f, x: echt('x', 0), y: echt('y', 1), x2: echt('x2', 0), y2: echt('y2', 1), frei: 1 }, () => false, v);
    }, laufe, aendere: async d => {
      const { lauf, ...rest } = d; if (lauf && !Object.keys(rest).length) return laufe(lauf); if (lauf) d = { ...rest, lauf: { plan: lauf.plan } };  // was gerade läuft, läuft nach dem Umbau weiter
      const k0 = kapitel, l0 = geleert, u0 = lektionGeleert; still = () => k0 !== kapitel || l0 !== geleert || u0 !== lektionGeleert;  // ein Zuruf ist neu: auch nach Stopp oder Umzug bewegt sich der Umbau
      tot = true; cancelAnimationFrame(laeuft); laeuft = 0; const w0 = o.jetzt ?? o.dreh, blass = (p, ab) => { for (const n of namen) n.auf = Math.min(n.auf, Math.max(0, 1 - ab * p)); };  // ab hier bewegt nur noch der Umbau: Zwei zugleich zittern
      if (d.zerlegt && tiefe && !starr && !ruhig && lupe([])) { await ablauf(900, still, p => { if (flug) fliegt(p); zeig(w0); }); flug = null; o.durchVon = o.durch; f.zoom = 0; }  // erst zurück zum Ganzen, dann auseinander
      if (f.zerlegt && d.zerlegt === false && !starr && !ruhig) { const von = o.wo, zu = tiefe ? von : o.zu; await ablauf(600, still, p => { const w = weich3(p); o.offen = 1 - w; o.wo = V.dazu(von, V.weg(zu, von), w); blass(p, 4); zeig(w0); }); }  // der Blick geht mit, sonst rutschte es dabei unten aus der Tafel
      else if ((d.blick && String(d.blick) !== String(f.blick) || d.zerlegt && !f.zerlegt) && !starr && !ruhig) await ablauf(160, still, p => { blass(p, 1); zeig(w0); });  // die Namen treten zurück, bevor es sich dreht, und kommen danach wieder
      if (!g.isConnected) return;
      o.frei(); g.replaceChildren(); await TAFEL.modell(g, { ...f, ...d }, still, { ...stand(), bild: starr && c }); if (lauf && lauf.an) g.modell.laufe(lauf);  // von dort weiter, wo es gerade steht, auch mitten in der Runde
    }, hebe: (liste, nah) => {  // das Genannte bleibt hell, der Rest tritt zurück, und es dreht sich noch einmal ein Stück
    const w = liste.map(x => String(x).toLowerCase()), treffer = t => [t.t.text || '', ...(t.t.gruppe || []), 'z' + t.nr].some(x => w.includes(x.toLowerCase())), eins = o.teile.some(treffer), nrn = nah ? o.teile.filter(treffer).map(t => t.nr) : [];
    f.zoom = nrn[0] || 0; f.mit = nrn.slice(1); if (lupe(nrn) && nrn.length) { schwinge(14000); return; }
    for (const t of o.teile) t.soll = !eins || treffer(t) || t.t.art === 'flaeche' && !o.teile.some(v => v.t.art === 'flaeche' && treffer(v)) ? 1 : .22; if (ruhig) for (const t of o.teile) t.hell = t.soll; else if (eins && bis < uhr3()) schwinge(12000); los();
  } };
  // Rückte das Programm ein Teil nur zurecht, wächst es nicht nochmals: Es gleitet an seinen neuen Platz
  const vertraut = vorher && vorher.orte && o.echt && vorher.echt && !f.zerlegt && !vorher.zerlegt, war = t => vertraut ? vorher.orte[wer3(t, t.nr - 1)] : null;
  const neue = vorher && vorher.teile ? o.teile.filter(t => { if (vorher.teile.has(kenn3(t.t))) return false; const w = war(t); if (!w || Math.abs(w.weit / t.weit - 1) > .35 || V.lang(V.weg(w.mitte, t.mitte)) > .5 * o.radius) return true; t.rutscht = V.weg(w.mitte, t.mitte); return false; }) : [], dazu3 = neue.length < o.teile.length ? neue : [];
  if (dazu3.length && M && !ruhig && !sofort) { for (const t of dazu3) t.da = 0; }
  const nahDran = !!vorher && vorher.nah.length > 0;
  if (nahDran && M && !sofort) lupe(vorher.nah[0] === f.zoom ? nah3(f) : vorher.nah.filter(n => o.teile.some(t => t.nr === n)), true);  // er war nahe dran und bleibt es beim Umbau
  if (vorher) for (const n of namen) n.zeige();
  if (vorher && M && !ruhig) {  // aus der alten Lage in die neue, und auseinander, falls es das jetzt soll
    const ziel = [o.dreh, o.neig], auf = f.zerlegt && !vorher.zerlegt, um = ziel[0] - vorher.dreh, von = ziel[0] - Math.atan2(Math.sin(um), Math.cos(um)); o.offen = auf ? 0 : 1;
    // zerlegt oder mit einem neuen Teil braucht es mehr Platz: Es gleitet in die neue Grösse, statt hineinzuspringen
    const gleitet = o.echt && vorher.echt && !f.zoom && !nahDran, l0 = gleitet ? vorher.mal / mal : 1, rueck = gleitet ? V.weg(vorher.wo, o.mitte) : [0, 0, 0];
    const dx = gleitet && vorher.bildmitte ? [vorher.bildmitte[0] - mx, vorher.bildmitte[1] - my] : [0, 0], neben = Math.hypot(...dx) < .5 * bb ? dx : [0, 0];  // ein längerer Name verschiebt auch die Mitte des Bildes
    const quer3 = w => { const R = matrix3(o.dreh, o.neig), m = mal * o.lupe * o.blick()[0]; return V.dazu(V.mal(R[0], -neben[0] * (1 - w) / m), R[1], neben[1] * (1 - w) / m); };
    // Wer schon einen Namen hat, behält ihn: Er rückt an seine neue Stelle, statt bei jedem neuen Teil zu verschwinden und wieder aufzutauchen
    const blieb = new Map(), wege = new Map(), rueckt = o.teile.filter(t => !dazu3.includes(t) && war(t)).map(t => [t, war(t).weit / t.weit]).filter(([t, gross]) => t.rutscht || Math.abs(gross - 1) > .01); if (gleitet && vorher.namen) for (const n of namen) { const a = vorher.namen[n.nur + n.text]; if (a && n.reihe === a.reihe && !n.unter === (a.s !== undefined || a.hub !== undefined || a.reihe !== undefined) && a.auf > .5) { if (n.fahne && a.s === undefined) { n.steht = true; n.auf = 1; if (a.hub !== undefined) n.hub = a.hub; } else if (a.s === n.s && !n.fahne) blieb.set(n, a); } }
    if (gleitet && vertraut && !vorher.nah.length) for (const t of o.teile) { const w = war(t); if (w && w.ort && t.ort) wege.set(t, [w.ort, t.ort]); }
    const rutsch = w => {
      for (const n of namen) if (n.steht) n.auf = 1;  // Fähnchen suchen sich ihren Platz selbst
      for (const [n, a] of blieb) { n.x = n.x0 + (a.x - n.x0) * (1 - w); n.y = n.y0 + (a.y - n.y0) * (1 - w); n.el.style.translate = w < 1 ? `${(n.x - n.x0).toFixed(2)}px ${(n.y - n.y0).toFixed(2)}px` : ''; n.auf = a.auf + (1 - a.auf) * w; }
      for (const [t, [a, b]] of wege) t.ort = w < 1 ? V.dazu(V.mal(a, 1 - w), b, w) : b; for (const [t, gross] of rueckt) { if (t.rutscht) t.rutsch = w < 1 ? V.mal(t.rutscht, 1 - w) : null; t.da = 1 + (gross - 1) * (1 - w); }
    }, bewegt = blieb.size < namen.length || [...blieb].some(([n, a]) => Math.hypot(a.x - n.x0, a.y - n.y0) > 1) || rueckt.length;
    if (dazu3.length && !dazu3[0].da) wachs = uhr3() + 250;
    if (auf || bewegt || Math.abs(l0 - 1) > .005 || V.lang(rueck) * mal > 1 || Math.abs(ziel[0] - von) + Math.abs(ziel[1] - vorher.neig) > .01) await ablauf(1000, still, p => { const w = weich3(p); o.dreh = von + (ziel[0] - von) * w; o.neig = vorher.neig + (ziel[1] - vorher.neig) * w; if (auf) o.offen = w; o.lupe = l0 ** (1 - w); o.wo = V.dazu(o.mitte, rueck, 1 - w); if (neben[0] || neben[1]) o.wo = V.dazu(o.wo, quer3(w)); for (const n of namen) if (!blieb.has(n)) n.auf = klemme(p * 3 - 2, 0, 1); rutsch(w); waechst(uhr3()); zeig(o.dreh); }); o.offen = o.lupe = 1; o.wo = o.mitte; [o.dreh, o.neig] = ziel; ab = uhr3();  // das Hin und Her beginnt erst jetzt: Sonst spränge es hier dorthin, wo es schon wäre
  }
  const los3 = () => { if (f.lauf && f.lauf.an && !(alt3 && alt3.lauf)) laufe(f.lauf); if (f.lauf) f.lauf = { plan: f.lauf.plan }; if (rege()) los(); };
  if (gebaut) { for (const n of namen) { n.auf = 1; n.zeige(); } if (f.zoom || nahDran) lupe(nah3(f), sofort); if (dazu3.length && !dazu3[0].da && !wachs) wachs = uhr3() + (flug ? 900 : 0); if (wachs) los(); zeig(o.dreh); los3(); lebe(); if (sofort) return; }
  else {  // Teil um Teil an seinen Platz, das Modell dreht sich dabei in die richtige Lage
    const n = o.teile.length, je = klemme(3200 / n, 90, 420), lang = je * n + 420, start = uhr3(), feder = t => 1 - Math.exp(-6.5 * t) * Math.cos(9 * t); if (f.zerlegt) o.offen = 0;
    for (const t of o.teile) t.da = 0;
    await ablauf(lang, still, p => {
      const z = p >= 1 ? 1e9 : Math.max(uhr3() - start, 0); o.teile.forEach((t, i) => { const q = klemme((z - i * je) / 520, 0, 1); t.da = q >= 1 ? 1 : q <= 0 ? 0 : feder(q); });
      const w = p >= 1 ? 1 : weich3(p); o.dazu = -ANFANG * (1 - w); o.nah = o.fern + (1 - o.fern) * w; zeig(o.dreh + o.dazu); const t = o.teile[Math.min(n - 1, Math.floor(z / je))], [x, y] = o.bild(V.dazu(t.mitte, t.versatz, o.offen ?? 1), o.dreh + o.dazu); if (p < 1) fuehre(mx + x * mal * o.nah, my + y * mal * o.nah, still);
    });
    if (f.zerlegt) await ablauf(900, still, p => { o.offen = weich3(p); zeig(o.dreh); });
    o.offen = 1; o.dazu = 0; for (const n of namen) { if (n.nur === 'nah') { n.auf = 1; n.zeige(); continue; } await ablauf(110, still, p => { n.auf = p; zeig(o.dreh); }); for (const [i, z] of n.zeilen.entries()) await schreibe(z, still, eile(n.worte[i].length, 8, 50, 140)); n.auf = 1; }
    gebaut = true; ab = uhr3(); if (bis > 0) bis = ab + (f.dreht === false ? 0 : 28000); if (f.zoom) lupe(nah3(f)); los3(); lebe();
  }
  los();
} });
