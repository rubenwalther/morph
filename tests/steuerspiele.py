"""Die Spiele aus steuerwelt.py in einem wirklichen Chromium auf einem eigenen Xvfb, dazu Wörter abtippen und Paare aufdecken. Gelesen wird vom Schirm, gedrückt über XTest; ein Foto dauert so lange wie unter Windows.
Was Windows über eine Stelle sagt (Knopf, Text), antwortet hier die Seite selbst.

    python3 tests/steuerspiele.py [Sekunden 30] [vorher|jetzt] [Spiel ...]
"""
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import aufgaben_browser as ab  # noqa: E402
import steuerwelt as st  # noqa: E402
from morph.reflex import reflexes as R  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402

BREITE, HOEHE, FELD = 1000, 860, (40, 90, 900, 600)
SEITE = """<!doctype html><html lang=de><meta charset=utf-8><title>Spiel</title><style>html,body{margin:0;background:#f4f5f8;font:18px Arial;overflow:hidden}#kopf{position:absolute;left:40px;top:18px;font-size:30px;font-weight:700}#stand{position:absolute;left:560px;top:14px;font-size:38px;font-weight:700}
canvas{position:absolute;left:40px;top:90px;display:block}#hilfe{position:absolute;left:40px;top:704px;width:900px;line-height:1.4}#aus{position:absolute;left:300px;top:270px;width:380px;padding:24px;background:#fff;border:3px solid #334;text-align:center;display:none;font-size:24px}
#aus button{font-size:22px;padding:10px 26px;margin-top:14px}#wort{position:absolute;left:40px;top:260px;width:900px;text-align:center;font-size:64px;letter-spacing:2px;display:none}#getippt{position:absolute;left:40px;top:360px;width:900px;text-align:center;font-size:40px;color:#889;display:none}</style>
<div id=kopf></div><div id=stand>0</div><canvas id=c width=900 height=600></canvas><div id=wort></div><div id=getippt></div><div id=hilfe></div><div id=aus></div><script>
const c = document.getElementById('c'), x = c.getContext('2d'), W = 900, H = 600, $ = n => document.getElementById(n), unten = new Set(), FIGUR = '#286ef0', ZIEL = '#fac81e', FELS = '#dc3232', WAND = '#3caa50';
let saat = 1; const z = (a = 1, b) => { saat = (saat * 16807) % 2147483647; const r = saat / 2147483647; return b === undefined ? r * a : a + r * (b - a); };
const stand = window.stand = {}; let spiel = null, aus = false, nr = 0, maus = [450, 300];
const rund = (a, b, r, f) => { x.fillStyle = f; x.beginPath(); x.arc(a, b, r, 0, 7); x.fill(); }, eck = (a, b, w, h, f) => { x.fillStyle = f; x.fillRect(a - w / 2, b - h / 2, w, h); }, hat = (...n) => n.some(k => unten.has(k)), klemm = (v, a, b) => Math.min(Math.max(v, a), b);
const punkt = () => { stand.punkte++; stand.beste = Math.max(stand.beste, stand.punkte); $('stand').textContent = stand.punkte; };
const verloren = () => { aus = stand.aus = true; stand.partien.push([stand.punkte, Math.round(performance.now() - stand.seit) / 1000]); const a = $('aus'); a.innerHTML = 'Verloren mit ' + stand.punkte + ' Punkten' + (spiel.knopf ? '<br><button>' + spiel.knopf + '</button>' : '<br>' + spiel.neutext); a.style.display = 'block'; if (spiel.knopf) a.querySelector('button').onclick = neu; };
const neu = () => { aus = stand.aus = false; stand.punkte = 0; stand.seit = performance.now(); $('stand').textContent = 0; $('aus').style.display = 'none'; spiel.neu(); };
const SPIELE = {
  sammeln: { kopf: 'Münzen sammeln', hilfe: 'Mit den Pfeiltasten lenken. Gelbe Münzen einsammeln, roten Blöcken ausweichen. Leertaste: neues Spiel.', neutext: 'Leertaste für ein neues Spiel', taste: ' ',
    neu() { this.x = W / 2; this.y = H / 2; this.m = [0, 1, 2].map(() => this.frei()); this.r = [0, 1, 2, 3, 4].map(i => [60 + z(120), 50 + i * 110, (z() < .5 ? -1 : 1) * z(110, 210), (z() < .5 ? -1 : 1) * z(80, 190)]); }, frei: () => [z(40, W - 40), z(50, H - 40)],
    schritt(d) { const a = hat('ArrowRight') - hat('ArrowLeft'), b = hat('ArrowDown') - hat('ArrowUp'), n = Math.hypot(a, b) || 1; this.x = klemm(this.x + a / n * 260 * d, 12, W - 12); this.y = klemm(this.y + b / n * 260 * d, 12, H - 12);
      for (const r of this.r) { for (const [i, s] of [[0, W], [1, H]]) { r[i] += r[i + 2] * d; if (r[i] < 14 || r[i] > s - 14) { r[i + 2] *= -1; r[i] = klemm(r[i], 14, s - 14); } } if (Math.abs(r[0] - this.x) < 22 && Math.abs(r[1] - this.y) < 22) return verloren(); }
      this.m.forEach((m, i) => { if (Math.hypot(m[0] - this.x, m[1] - this.y) < 22) { this.m[i] = this.frei(); punkt(); } }); },
    male() { this.m.forEach(m => { rund(...m, 11, '#c89600'); rund(...m, 9, ZIEL); }); this.r.forEach(r => eck(r[0], r[1], 26, 26, FELS)); rund(this.x, this.y, 13, '#fff'); rund(this.x, this.y, 12, FIGUR); rund(this.x - 4, this.y - 3, 2, '#fff'); rund(this.x + 4, this.y - 3, 2, '#fff'); } },
  steigen: { kopf: 'Durch die Lücken', hilfe: 'Leertaste tippen: Der Vogel steigt. Durch die Lücken fliegen, nichts berühren. Nach dem Verlieren beginnt die Leertaste ein neues Spiel.', neutext: 'Leertaste für ein neues Spiel', taste: ' ',
    neu() { this.y = H * .45; this.v = 0; this.los = false; this.tipp = false; this.r = [0, 1, 2, 3, 4].map(i => [W * .75 + i * 290, z(160, H - 160), false]); }, druck(k) { if (k === ' ') this.tipp = true; },
    schritt(d) { if (this.tipp) { this.v = -430; this.los = true; this.tipp = false; } if (!this.los) return; this.v += 1500 * d; this.y += this.v * d; for (const r of this.r) { r[0] -= 190 * d; if (!r[2] && r[0] < 155) { r[2] = true; punkt(); } if (Math.abs(r[0] - 200) < 48 && Math.abs(this.y - r[1]) > 87.5 - 13) return verloren(); }
      if (this.r[0][0] < -60) this.r = [...this.r.slice(1), [this.r[4][0] + 290, z(160, H - 160), false]]; if (this.y < 13 || this.y > H - 13) verloren(); },
    male() { for (const [a, m] of this.r) { eck(a, (m - 87.5) / 2, 70, m - 87.5, WAND); eck(a, (m + 87.5 + H) / 2, 70, H - m - 87.5, WAND); } rund(200, this.y, 14, ZIEL); rund(206, this.y - 4, 2.5, '#222'); } },
  ausweichen: { kopf: 'Steinschlag', hilfe: 'Pfeil links und rechts: dem ausweichen, was von oben fällt. Jeder Stein, der vorbeifällt, gibt einen Punkt.', knopf: 'Nochmal spielen',
    neu() { this.x = W / 2; this.r = []; this.t = 0; this.n = .4; },
    schritt(d) { this.t += d; this.x = klemm(this.x + (hat('ArrowRight') - hat('ArrowLeft')) * 380 * d, 20, W - 20); if (this.t >= this.n) { this.n += Math.max(.26, .55 - .008 * this.t); this.r.push([z() < .6 ? z(20, W - 20) : klemm(this.x + z(-60, 60), 20, W - 20), -20, z(220, 360)]); }
      for (const r of this.r) { r[1] += r[2] * d; if (Math.abs(r[0] - this.x) < 36 && Math.abs(r[1] - H + 40) < 30) return verloren(); } const da = this.r.filter(r => r[1] <= H + 20); for (let i = da.length; i < this.r.length; i++) punkt(); this.r = da; },
    male() { this.r.forEach(r => eck(r[0], r[1], 36, 36, FELS)); eck(this.x, H - 40, 40, 26, FIGUR); } },
  scheiben: { kopf: 'Scheiben treffen', hilfe: 'Klicke die gelben Scheiben an, so viele wie möglich. Jeder Klick daneben zählt als Fehler.',
    neu() { this.d = [0, 1, 2, 3].map(() => this.eine()); }, eine() { const w = z(6.283), v = z(240, 480); return [z(60, W - 60), z(60, H - 60), v * Math.cos(w), v * Math.sin(w)]; },
    schritt(d) { for (const s of this.d) for (const [i, b] of [[0, W], [1, H]]) { s[i] += s[i + 2] * d; if (s[i] < 14 || s[i] > b - 14) { s[i + 2] *= -1; s[i] = klemm(s[i], 14, b - 14); } } },
    klick(a, b) { const i = this.d.findIndex(s => Math.hypot(a - s[0], b - s[1]) <= 14); if (i < 0) return stand.daneben++; this.d[i] = this.eine(); punkt(); }, male() { this.d.forEach(s => rund(s[0], s[1], 14, ZIEL)); } },
  woerter: { kopf: 'Wörter abtippen', hilfe: 'Tippe das Wort, das in der Mitte steht. Ist es fertig, kommt gleich das nächste. Falsche Buchstaben zählen als Fehler.', dom: true,
    LISTE: 'haus baum wolke tisch lampe fenster garten strasse insel wasser feuer sonne regen winter sommer vogel katze hund pferd fisch apfel birne kirsche zucker honig butter mehl schule lehrer buch seite wort satz punkt'.split(' '),
    neu() { this.i = 0; this.naechstes(); }, naechstes() { let w; do w = this.LISTE[Math.floor(z(this.LISTE.length))]; while (w === this.w); this.w = w; this.i = 0; $('wort').textContent = w; $('getippt').textContent = ''; },
    druck(k) { if (k.length > 1) return; if (k !== this.w[this.i]) return stand.daneben++; this.i++; $('getippt').textContent = this.w.slice(0, this.i); if (this.i === this.w.length) { punkt(); const w = this.w; setTimeout(() => this.w === w && this.naechstes(), 120); } } },
  paare: { kopf: 'Paare aufdecken', hilfe: 'Decke immer zwei Karten auf. Sind sie gleich, bleiben sie offen, sonst drehen sie sich nach kurzer Zeit wieder um. Alle Paare finden.', knopf: 'Neu mischen',
    ZEICHEN: '♠♥♦♣★●▲■', neu() { const k = [...this.ZEICHEN, ...this.ZEICHEN]; for (let i = k.length - 1; i > 0; i--) { const j = Math.floor(z(i + 1)); [k[i], k[j]] = [k[j], k[i]]; } this.k = k; this.auf = []; this.weg = new Set(); this.zu = 0; },
    ort: i => [240 + (i % 4) * 140, 90 + Math.floor(i / 4) * 140], schritt() { if (this.auf.length === 2 && performance.now() > this.zu) this.auf = []; },
    klick(a, b) { const i = this.k.findIndex((_, i) => { const [p, q] = this.ort(i); return Math.abs(a - p) < 60 && Math.abs(b - q) < 60; }); if (i < 0 || this.weg.has(i) || this.auf.includes(i) || this.auf.length === 2) return stand.daneben++; stand.zuege++; this.auf.push(i);
      if (this.auf.length === 2) { if (this.k[this.auf[0]] === this.k[this.auf[1]]) { this.auf.forEach(k => this.weg.add(k)); this.auf = []; punkt(); if (this.weg.size === 16) setTimeout(() => { stand.runden++; neu(); }, 900); } else this.zu = performance.now() + 900; } },
    male() { this.k.forEach((s, i) => { const [a, b] = this.ort(i), offen = this.weg.has(i) || this.auf.includes(i); eck(a, b, 120, 120, offen ? '#f4f0e4' : '#50569b'); if (offen) { x.fillStyle = '#1e1e28'; x.font = '70px DejaVu Sans, Arial'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(s, a, b + 4); } }); } },
};
@MEHR@
const taste = e => ({ ' ': ' ' }[e.key] || e.key);
addEventListener('keydown', e => { if (e.key.startsWith('Arrow') || e.key === ' ') e.preventDefault(); if (e.repeat) return; unten.add(e.key); stand.tasten++; if (!spiel) return; if (aus) { if (spiel.taste && e.key === spiel.taste) neu(); return; } spiel.druck?.(taste(e)); });
addEventListener('keyup', e => unten.delete(e.key)); addEventListener('mousemove', e => maus = [e.clientX - 40, e.clientY - 90]);
c.addEventListener('mousedown', e => { stand.klicks++; if (spiel && !aus) spiel.klick?.(e.offsetX, e.offsetY); });
let zuletzt = 0; const bild = t => { const d = Math.min((t - zuletzt) / 1000, .05); zuletzt = t; if (spiel && !spiel.dom) { if (!aus) spiel.schritt?.(d); x.fillStyle = '#181a22'; x.fillRect(0, 0, W, H); spiel.male(); } requestAnimationFrame(bild); }; requestAnimationFrame(bild);
window.beginne = (n, s) => { saat = s * 7919 + 13; for (let i = 0; i < 5; i++) z(); spiel = SPIELE[n]; Object.assign(stand, { spiel: n, punkte: 0, beste: 0, daneben: 0, partien: [], zuege: 0, runden: 0, tasten: 0, klicks: 0 }); $('kopf').textContent = spiel.kopf; $('hilfe').textContent = spiel.hilfe; document.title = spiel.kopf; for (const e of ['wort', 'getippt']) $(e).style.display = spiel.dom ? 'block' : 'none'; c.style.display = spiel.dom ? 'none' : 'block'; neu(); };
window.verliere = () => { if (!aus) verloren(); };
window.dort = (a, b) => { const e = document.elementFromPoint(a, b); if (!e) return ['', '', '']; const knopf = e.tagName === 'BUTTON'; return [knopf ? 'button' : e.tagName === 'CANVAS' ? 'image' : e.children.length || e === document.body ? 'document' : 'text', e.tagName === 'CANVAS' || e.children.length || e === document.body || e.tagName === 'HTML' ? '' : e.textContent.slice(0, 200), document.title]; };
</script>"""
# Das fünfte: erst geschrieben, als am Steuern nichts mehr geändert wurde (25.12.2026). WASD mit Schwung und Auftrieb, ein Verlauf als Hintergrund, Hindernisse in drei Farben, zwei davon auf Wellen, drei Leben mit Blinken, neu nur mit Enter
TAUCHER = """SPIELE.taucher = { kopf: 'Perlentaucher', hilfe: 'Mit W, A, S, D schwimmen. Weisse Perlen sammeln. Quallen (violett), Fische (grün) und Seeigel (schwarz) kosten ein Leben, du hast drei. Enter: neues Spiel.', neutext: 'Enter: nochmal tauchen', taste: 'Enter',
  neu() { this.x = 200; this.y = 300; this.vx = this.vy = 0; this.leben = 3; this.blinkt = 0; this.t = 0; this.p = [0, 1, 2, 3].map(() => this.perle(z(80, 860))); this.q = [0, 1, 2].map(i => [350 + i * 200, z(150, 450), z(6), z(60, 120)]); this.f = [0, 1].map(i => [W + 60 + i * 420, z(60, 540), z(130, 200)]); this.i = [[430, 575], [700, 575]]; },
  perle: a => [a === undefined ? z(60, 860) : a, z(40, 480), z(12, 30)],
  schritt(d) { this.t += d; const a = hat('d', 'D') - hat('a', 'A'), b = hat('s', 'S') - hat('w', 'W'); this.vx += (a * 620 - this.vx * 1.8) * d; this.vy += (b * 620 - 60 - this.vy * 1.8) * d; this.x = klemm(this.x + this.vx * d, 18, W - 18); this.y = klemm(this.y + this.vy * d, 18, H - 18);
    if (this.x <= 18 || this.x >= W - 18) this.vx = 0; if (this.y <= 18 || this.y >= H - 18) this.vy = 0; this.p.forEach((p, i) => { p[1] += p[2] * d; if (p[1] > H + 10) this.p[i] = [z(60, 860), -10, z(12, 30)]; if (Math.hypot(p[0] - this.x, p[1] - this.y) < 27) { this.p[i] = this.perle(); punkt(); } });
    this.f.forEach((f, i) => { f[0] -= f[2] * d; if (f[0] < -60) this.f[i] = [W + 60, z(60, 540), z(130, 200)]; }); this.blinkt = Math.max(this.blinkt - d, 0); if (this.blinkt) return;
    const stoss = this.q.some(q => Math.hypot(q[0] - this.x, this.qy(q) - this.y) < 36) || this.f.some(f => Math.abs(f[0] - this.x) < 44 && Math.abs(f[1] - this.y) < 29) || this.i.some(i => Math.hypot(i[0] - this.x, i[1] - this.y) < 38); if (stoss) { this.leben--; this.blinkt = 1.2; stand.stoesse = (stand.stoesse || 0) + 1; if (!this.leben) verloren(); } },
  qy(q) { return q[1] + Math.sin(this.t * 1.1 + q[2]) * q[3]; },
  male() { const g = x.createLinearGradient(0, 0, 0, H); g.addColorStop(0, '#a8dcea'); g.addColorStop(1, '#3d86a6'); x.fillStyle = g; x.fillRect(0, 0, W, H); eck(W / 2, H - 6, W, 12, '#d9c48f'); for (let i = 0; i < 14; i++) { x.fillStyle = 'rgba(255,255,255,.25)'; x.beginPath(); x.arc((i * 67 + 20) % W, H - ((this.t * 40 + i * 91) % H), 4, 0, 7); x.fill(); }
    this.p.forEach(p => { rund(p[0], p[1], 10, '#fbfbff'); rund(p[0] - 3, p[1] - 3, 3, '#ffe9f2'); }); this.q.forEach(q => { const y = this.qy(q); rund(q[0], y, 19, '#8a3fc0'); for (let i = -2; i < 3; i++) eck(q[0] + i * 7, y + 22, 3, 14, '#8a3fc0'); }); this.f.forEach(f => { x.fillStyle = '#1f9a4a'; x.beginPath(); x.ellipse(f[0], f[1], 26, 12, 0, 0, 7); x.fill(); x.beginPath(); x.moveTo(f[0] + 22, f[1]); x.lineTo(f[0] + 40, f[1] - 13); x.lineTo(f[0] + 40, f[1] + 13); x.fill(); rund(f[0] - 15, f[1] - 3, 2.5, '#fff'); });
    this.i.forEach(i => { rund(i[0], i[1], 18, '#16161c'); x.strokeStyle = '#16161c'; x.lineWidth = 3; for (let k = 0; k < 10; k++) { x.beginPath(); x.moveTo(i[0], i[1]); x.lineTo(i[0] + 26 * Math.cos(k * .628), i[1] + 26 * Math.sin(k * .628)); x.stroke(); } });
    if (!(this.blinkt && Math.floor(this.t * 8) % 2)) { rund(this.x, this.y, 17, '#f07820'); rund(this.x + 6, this.y - 4, 7, '#22303c'); eck(this.x - 17, this.y + 2, 9, 16, '#ffb050'); } for (let i = 0; i < this.leben; i++) rund(24 + i * 26, 24, 8, '#e0304a'); } };"""

# Das sechste, für die Gegenprobe: Das fünfte zeigte beim ersten Mal einen Fehler und taugt danach nicht mehr als unbekanntes. Ein Schläger, ein Ball, bunte Steine auf hellem Grund; was man erreichen soll, bewegt sich, prallt ab und kommt nur auf einer Linie vorbei
BALL = """SPIELE.ball = { kopf: 'Steine abräumen', hilfe: 'Mit den Pfeiltasten links und rechts den Schläger bewegen und den Ball zurückspielen. Jeder Stein gibt einen Punkt. Fällt der Ball durch, ist das Spiel aus.', knopf: 'Noch einmal',
  neu() { this.x = W / 2; this.b = [W / 2 + z(-80, 80), 330, (z() < .5 ? -1 : 1) * z(150, 230), 250]; this.s = []; for (let r = 0; r < 4; r++) for (let c = 0; c < 10; c++) this.s.push([45 + c * 90, 50 + r * 30, r]); },
  schritt(d) { this.x = klemm(this.x + (hat('ArrowRight') - hat('ArrowLeft')) * 520 * d, 60, W - 60); const b = this.b; b[0] += b[2] * d; b[1] += b[3] * d; if (b[0] < 11 || b[0] > W - 11) { b[2] *= -1; b[0] = klemm(b[0], 11, W - 11); } if (b[1] < 11) { b[3] = Math.abs(b[3]); }
    if (b[3] > 0 && Math.abs(b[1] - (H - 44)) < 10 && Math.abs(b[0] - this.x) < 66) { b[3] = -Math.min(Math.abs(b[3]) * 1.03, 420); b[2] = klemm(b[2] + (b[0] - this.x) * 3, -330, 330); stand.schlaege = (stand.schlaege || 0) + 1; } if (b[1] > H + 12) return verloren();
    const i = this.s.findIndex(s => Math.abs(s[0] - b[0]) < 53 && Math.abs(s[1] - b[1]) < 21); if (i >= 0) { this.s.splice(i, 1); b[3] *= -1; punkt(); if (!this.s.length) this.neu(); } },
  male() { x.fillStyle = '#eef1e8'; x.fillRect(0, 0, W, H); this.s.forEach(s => eck(s[0], s[1], 84, 24, ['#d98c3a', '#c9b23a', '#5a9bd8', '#a06cc8'][s[2]])); eck(this.x, H - 34, 120, 16, '#0f8a80'); rund(this.b[0], this.b[1], 11, '#9c1f2e'); } };"""

# Das siebte, nachdem auch das sechste Fehler gezeigt hatte: ein Huhn, das in Schritten über sieben Spuren will, Autos in drei Farben, jede Spur anders schnell
STRASSE = """SPIELE.strasse = { kopf: 'Über die Strasse', hilfe: 'Mit den Pfeiltasten hüpft das rosa Huhn je ein Feld weit. Bring es oben zur grünen Fahne, dann beginnt es unten von vorn. Autos sind tödlich.', knopf: 'Noch ein Versuch',
  neu() { this.start(); this.a = []; for (let r = 0; r < 7; r++) { const v = (r % 2 ? -1 : 1) * z(90, 230), n = r % 3 ? 2 : 3; for (let i = 0; i < n; i++) this.a.push([i * (W + 160) / n + z(0, 120), 95 + r * 65, z(70, 130), v, r % 3]); } }, start() { this.x = 450; this.y = 565; this.z = z(100, 800); },
  druck(k) { const w = { ArrowUp: [0, -47], ArrowDown: [0, 47], ArrowLeft: [-47, 0], ArrowRight: [47, 0] }[k]; if (w) { this.x = klemm(this.x + w[0], 25, W - 25); this.y = klemm(this.y + w[1], 25, 565); } },
  schritt(d) { for (const a of this.a) { a[0] += a[3] * d; if (a[0] > W + 90) a[0] = -90; if (a[0] < -90) a[0] = W + 90; if (Math.abs(a[0] - this.x) < a[2] / 2 + 14 && Math.abs(a[1] - this.y) < 20 + 13) return verloren(); } if (Math.hypot(this.x - this.z, this.y - 30) < 42) { punkt(); this.start(); } },
  male() { x.fillStyle = '#6f757c'; x.fillRect(0, 0, W, H); eck(W / 2, 30, W, 60, '#cfd8c0'); eck(W / 2, 566, W, 68, '#cfd8c0'); for (let r = 0; r < 6; r++) for (let i = 0; i < 12; i++) eck(40 + i * 78, 127 + r * 65, 34, 4, '#e8e8e8'); eck(this.z, 30, 34, 34, '#10b060');
    this.a.forEach(a => { eck(a[0], a[1], a[2], 40, ['#2b5fd9', '#e0a020', '#7a3fb0'][a[4]]); eck(a[0] + Math.sign(a[3]) * a[2] * .22, a[1], 14, 28, '#dfeaf2'); }); eck(this.x, this.y, 28, 28, '#ff5fa2'); rund(this.x - 5, this.y - 4, 3, '#222'); rund(this.x + 5, this.y - 4, 3, '#222'); } };"""


class Boden(ab.Boden):
    """Liest und drückt auf dem Xvfb. Die Seite gehört einem einzigen Faden (bediene); wer etwas von ihr wissen will, legt ihm die Frage hin und wartet."""

    def __init__(self, seite, foto_s=0.028, uia_s=0.05):
        super().__init__(foto_s)
        self.seite, self.uia_s, self.done, self.post = seite, uia_s, [], queue.Queue()
        self.dx, self.dy = seite.evaluate("() => [window.screenX, window.screenY + window.outerHeight - window.innerHeight]")
        self.x.XAutoRepeatOff(ab.C.c_void_p(self.d))  # auch unter Windows wiederholt eine vom Programm gehaltene Taste nicht
        self.titel_ = seite.title() + " - Google Chrome"
        self.lage = Target("chrome.exe", self.titel_, "", "document")

    def title(self, hwnd): return self.titel_

    def _taste(self, k, unten):
        super()._taste({"enter": "Return", "return": "Return", "space": "space", "left": "Left", "right": "Right", "up": "Up", "down": "Down", "ä": "adiaeresis", "ö": "odiaeresis", "ü": "udiaeresis"}.get(k, k), unten)
        self.done.append((k, unten, time.perf_counter()))

    def move(self, x, y):
        self.t.XTestFakeMotionEvent(self.d, -1, x, y, 0)
        self.x.XFlush(self.d)

    def target_at(self, x, y):
        self.fragen += 1
        antwort = queue.Queue()
        self.post.put(([x - self.dx, y - self.dy], antwort))
        try:
            typ, text, _ = antwort.get(timeout=2)
        except queue.Empty:
            return self.lage
        time.sleep(self.uia_s)
        return Target("chrome.exe", self.titel_, text, typ)

    def bediene(self, tue):
        """Tut das in einem eigenen Faden und beantwortet solange die Fragen an die Seite."""
        aus = {}

        def innen():
            try:
                aus["gut"] = tue()
            except BaseException as e:
                aus["fehler"] = e
        faden = threading.Thread(target=innen, daemon=True)
        faden.start()
        while faden.is_alive():
            try:
                ort, antwort = self.post.get(timeout=0.02)
            except queue.Empty:
                continue
            antwort.put(self.seite.evaluate("([a, b]) => window.dort(a, b)", ort))
        if "fehler" in aus:
            raise aus["fehler"]
        return aus["gut"]


class Schirm:
    def __init__(self, nr=95, mehr=""):
        self.xvfb = subprocess.Popen(["Xvfb", f":{nr}", "-screen", "0", f"{BREITE}x{HOEHE}x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ["DISPLAY"] = f":{nr}"
        time.sleep(1)
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright()
        self.seite = self.pw.__enter__().chromium.launch(headless=False, args=["--window-position=0,0", f"--window-size={BREITE},{HOEHE}", "--force-device-scale-factor=1", "--app=about:blank"]).new_page(viewport=None, no_viewport=True)
        self.seite.set_content(SEITE.replace("@MEHR@", TAUCHER + BALL + STRASSE + mehr))
        time.sleep(1)

    def zu(self):
        try:
            self.pw.__exit__(None, None, None)
        finally:
            self.xvfb.terminate()
            self.xvfb.wait()

    def felder(self, *mehr) -> list[dict]:
        dx, dy = self.seite.evaluate("() => [window.screenX, window.screenY + window.outerHeight - window.innerHeight]")
        x, y, b, h = FELD
        return [{"name": "feld", "art": "stelle", "x": x + dx, "y": y + dy, "x2": x + b + dx, "y2": y + h + dy}, *({**m, **{k: m[k] + (dx if k[0] == "x" else dy) for k in ("x", "y", "x2", "y2")}} for m in mehr)]


STAND = {"name": "stand", "art": "stelle", "x": 556, "y": 16, "x2": 640, "y2": 54}
WORT = {"name": "wort", "art": "stelle", "x": 40, "y": 260, "x2": 940, "y2": 334}
KARTEN = {"name": "karten", "art": "raster", "x": 210, "y": 110, "x2": 770, "y2": 670, "spalten": 4, "zeilen": 4}


def lauf(schirm: Schirm, name: str, programm: str, sekunden=30.0, saat=1, foto_s=0.028, mehr=(), gelenk=None):
    from morph.reflex.reflex_language import Program
    schirm.seite.evaluate("([n, s]) => window.beginne(n, s)", [name, saat])
    time.sleep(0.4)
    b = Boden(schirm.seite, foto_s)
    felder = R.Reflexes(None, lambda: b).fields_from(schirm.felder(*mehr), b.window(7), ScreenView(0, 0, BREITE, HOEHE, BREITE, HOEHE))
    einer = R.Run(b, b.window(7), felder, Program(programm, R.ABILITIES, felder), b.rules, lambda: False, sekunden, learns=True)
    einer.steering_data = gelenk
    bogen = b.bediene(einer.execute)
    time.sleep(0.2)
    st_ = schirm.seite.evaluate("() => window.stand")
    return bogen, st_, einer


def zeile(name, bogen, st_) -> str:
    je = [p for p, _ in st_["partien"]] + ([] if st_["aus"] else [st_["punkte"]])
    return f"{name:10} Punkte je Partie {je[:14]} beste {st_['beste']} daneben {st_['daneben']} | {bogen.seconds:.0f} s {bogen.ending} {bogen.text[:80]} | gezählt {bogen.points}, {bogen.hands} Griffe, {bogen.effective} wirkten, {bogen.misses} nicht, {bogen.images / max(bogen.seconds, .1):.0f} Bilder/s"


def haupt(sekunden, arten, namen, saaten=(1, 2, 3)):
    s = Schirm()
    try:
        for name in namen:
            for wie, programme in arten:
                for saat in saaten:
                    bogen, st_, einer = lauf(s, name, programme[name], sekunden, saat, mehr=(STAND,))
                    print(f"{wie:7}" + zeile(name, bogen, st_), "|", bogen.learned_about[:200], flush=True)
    finally:
        s.zu()


if __name__ == "__main__":
    a = sys.argv[1:]
    sek = float(a.pop(0)) if a else 30.0
    arten = [("vorher", st.VORHER), ("jetzt", st.JETZT)]
    if a and a[0] in ("vorher", "jetzt"):
        nur = a.pop(0)
        arten = [x for x in arten if x[0] == nur]
    st.JETZT["taucher"] = 'steuere("feld", ich=(240, 120, 32), hin=(251, 251, 255), weg=[(138, 63, 192), (31, 154, 74), (22, 22, 28)], neu="Return")'
    st.JETZT["ball"] = 'steuere("feld", ich=(15, 138, 128), hin=(156, 31, 46), mit=["left", "right"])'
    st.JETZT["strasse"] = 'steuere("feld", ich=(255, 95, 162), hin=(16, 176, 96), weg=[(43, 95, 217), (224, 160, 32), (122, 63, 176)])'
    haupt(sek, arten, a or list(st.SPIELE))
