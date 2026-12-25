// Ein Reflex läuft an, und die Figur ist Aurora: Ein Lichtbogen huscht in gut einer halben Sekunde um sie, kommt hinter ihr hervor und verschwindet hinter ihr. Dasselbe Bild wie im Add-on
// reflex-aurora (angewendet), hier gezeichnet, weil es sofort da sein muss: Bis ein Prozess dafür stünde, wäre der Reflex schon fertig. Ohne Bewegungen ist es ein ganzer Ring, der kurz aufscheint.
const BOGEN_TOENE = { perle: [[.44, .78, 1], [.08, .47, 1]], aurora: [[.62, 1, .94], [.16, .66, 1]] }, BOGEN_STUECKE = 128;
function auroraBogen(g, t, x, y, halb, toene) {  // t: Sekunden seit dem Anfang; halb: halbe Kante ihres Kastens (60). Gibt zurück, ob er noch zu sehen ist
  const D = ruhig ? .9 : .58; if (t >= D) return false; const TAU = 2 * Math.PI, m = halb / 60, R = 31.4 * halb / 64, A = R + 11 * m, b = A * .3, ck = Math.cos(-.24), sk = Math.sin(-.24), T = Math.sqrt(1 - .09), [hell, satt] = BOGEN_TOENE[toene] || BOGEN_TOENE.aurora, sanft3 = (a, z, v) => { const u = klemme((v - a) / (z - a), 0, 1); return u * u * (3 - 2 * u); };
  const u = t / D, lauf = v => { v = klemme(v, 0, 1); return v + (sanft3(0, 1, v) - v) * .4; }, von = -Math.PI / 2 + .5, weit = TAU - 1, w1 = von + weit * lauf(u / .72), w0 = von + weit * lauf((u - .3) / .7), da = ruhig ? sanft3(0, .35, t) * (1 - sanft3(.5, .9, t)) : 1, breit = (ruhig ? 1 : 1.1 + .1 * u) * m;
  const licht = w => { if (ruhig) return [.75, .1]; let q = w; while (q < von - .1) q += TAU; const v = (q - w0) / Math.max(w1 - w0, 1e-3), e = sanft3(-.03, .03, q - w0) * sanft3(-.03, .03, w1 - q), p = klemme(v, 0, 1); return [e * (.3 + .85 * p ** 1.3), .95 * p ** 4]; };
  g.save(); g.translate(x, y - .35 * halb / 64); g.lineCap = 'round';
  for (const vorn of [false, true]) {
    g.save(); if (!vorn) { g.beginPath(); g.rect(-999, -999, 1998, 1998); g.arc(0, 0, R + .5, 0, TAU, true); g.clip('evenodd'); }
    for (let i = vorn ? 0 : BOGEN_STUECKE / 2; i < (vorn ? BOGEN_STUECKE / 2 : BOGEN_STUECKE); i++) {
      const a = i / BOGEN_STUECKE * TAU, z = (i + 1) / BOGEN_STUECKE * TAU, [s, weiss] = licht((a + z) / 2); if (s < .02) continue; const t2 = 1 - .4 * T * (.5 - .5 * Math.sin((a + z) / 2)), c = [0, 1, 2].map(j => { const f = (hell[j] + satt[j]) / 2; return Math.round(255 * (f + (1 - f) * weiss * .7)); });
      g.beginPath(); g.moveTo(A * ck * Math.cos(a) - b * sk * Math.sin(a), A * sk * Math.cos(a) + b * ck * Math.sin(a)); g.lineTo(A * ck * Math.cos(z) - b * sk * Math.sin(z), A * sk * Math.cos(z) + b * ck * Math.sin(z));
      for (const [dick, al] of [[breit * 5, .16 * Math.min(s, 1.4)], [breit * 2 * (.7 + .3 * t2), Math.min(s, 1)]]) { g.lineWidth = dick; g.strokeStyle = `rgba(${c},${klemme(al * da * t2, 0, 1)})`; g.stroke(); }
    }
    g.restore();
  }
  g.restore(); return true;
}
