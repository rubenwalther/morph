// Nimmt jedes Bild der Bühne auf, je 1/60 s: node film_bilder.mjs <buch.json> <ordner> <package.json neben playwright> [Schalter von Chromium...]. Für test_dunkle_quadrate.py.
// Die Seite bekommt eine eigene Uhr, die mit jedem Bild weitergeht: Sonst zeigte ein langsamer Rechner nur jedes zwanzigste Bild.
import { createRequire } from 'module'; import fs from 'fs'; import path from 'path';
const [, , buch, ordner, paket, ...schalter] = process.argv, d = JSON.parse(fs.readFileSync(buch)), { chromium } = createRequire(paket)('playwright'), JE = 1000 / 60;
const UHR = `<script>(() => { let T = 1000, n = 0; const w = new Map(), r = []; performance.now = () => T; requestAnimationFrame = f => { r.push([++n, f]); return n; }; cancelAnimationFrame = i => { const k = r.findIndex(x => x[0] === i); if (k >= 0) r.splice(k, 1); };
setTimeout = (f, ms = 0, ...a) => { w.set(++n, [T + Math.max(+ms || 0, 1), f, a]); return n; }; clearTimeout = i => w.delete(i);
window.uhr = ms => { const bis = T + ms; for (;;) { const k = [...w].filter(([, x]) => x[0] <= bis).sort((a, b) => a[1][0] - b[1][0])[0]; if (!k) break; w.delete(k[0]); T = Math.max(T, k[1][0]); k[1][1](...k[1][2]); } T = bis; for (const [, f] of r.splice(0)) f(T); }; })()</script>`;
const browser = await chromium.launch({ args: ['--ignore-gpu-blocklist', '--enable-gpu-rasterization', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--enable-begin-frame-control', '--run-all-compositor-stages-before-draw', '--disable-new-content-rendering-timeout', '--disable-threaded-animation', '--disable-threaded-scrolling', '--disable-checker-imaging', ...schalter] });
const bs = await browser.newBrowserCDPSession(), { targetId } = await bs.send('Target.createTarget', { url: 'about:blank', width: d.breite, height: d.hoehe, enableBeginFrameControl: true }), { sessionId } = await bs.send('Target.attachToTarget', { targetId, flatten: false });
let nr = 0, bildnr = 0, zeit = Number(process.hrtime.bigint() / 1000000n) + 2000; const offen = new Map();
bs.on('Target.receivedMessageFromTarget', e => { const m = JSON.parse(e.message); if (e.sessionId !== sessionId || !m.id) return; const [ja, nein] = offen.get(m.id); offen.delete(m.id); m.error ? nein(Error(JSON.stringify(m.error))) : ja(m.result); });
const send = (method, params = {}) => new Promise((ja, nein) => { offen.set(++nr, [ja, nein]); bs.send('Target.sendMessageToTarget', { sessionId, message: JSON.stringify({ id: nr, method, params }) }).catch(nein); });
const wert = async js => { const r = await send('Runtime.evaluate', { expression: js, returnByValue: true }); if (r.exceptionDetails) throw Error(JSON.stringify(r.exceptionDetails).slice(0, 400)); return r.result.value; };
const bild = async foto => {
  zeit += JE; await wert(`window.uhr && uhr(${JE})`); const r = await send('HeadlessExperimental.beginFrame', { frameTimeTicks: zeit, interval: JE, ...(foto ? { screenshot: { format: 'png' } } : {}) });
  if (foto) { if (!r.screenshotData) throw Error('kein Bild'); fs.writeFileSync(path.join(ordner, String(bildnr++).padStart(5, '0') + '.png'), Buffer.from(r.screenshotData, 'base64')); }
};
const befehle = async l => { for (const b of l) await wert(`window.befehl(${JSON.stringify(b)})`); };
await send('Emulation.setDeviceMetricsOverride', { width: d.breite, height: d.hoehe, deviceScaleFactor: 1, mobile: false });
const { frameTree } = await send('Page.getFrameTree');
await send('Page.setDocumentContent', { frameId: frameTree.frame.id, html: d.html.replace('<style>', () => UHR + '<style>#figur,#spitze,#spur{visibility:hidden!important}</style><style>').replace('<body>', '<body style="background:#dfe6ee">') });
for (let i = 0; i < 200 && !await wert('window.bereit === true'); i++) await bild(false);
await befehle(d.vorher); for (let i = 0; i < 40; i++) await bild(false);
for (const [b, bilder] of d.ablauf) { await befehle(b); for (let i = 0; i < bilder; i++) await bild(true); }
await browser.close(); process.exit(0);
