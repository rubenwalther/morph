// Die Seite der Bühne mit gestellter Uhr (tests/test_uebergaenge_seite.py): weiter(ms) lässt genau so viel Zeit vergehen, mit allen Uhren, Bildern und Bewegungen darin. So dauert nichts wirklich, und es kommt jedes Mal dasselbe heraus
(() => { let T = 1000, id = 0; const timer = new Map(), raf = new Map(), echt = window.setTimeout.bind(window);
performance.now = () => T;
window.setTimeout = (f, ms = 0, ...a) => { timer.set(++id, { t: T + Math.max(+ms || 0, 0), f, a }); return id; };
window.setInterval = (f, ms = 0, ...a) => { timer.set(++id, { t: T + ms, f, a, je: Math.max(ms, 1) }); return id; };
window.clearTimeout = window.clearInterval = n => { timer.delete(n); };
window.requestAnimationFrame = f => { raf.set(++id, f); return id; }; window.cancelAnimationFrame = n => { raf.delete(n); };
window.weiter = async (ms, je = 16) => { const bis = T + ms; while (T < bis - .01) { const dt = Math.min(je, bis - T); T += dt;
  for (const [n, x] of [...timer].filter(([, x]) => x.t <= T).sort((a, b) => a[1].t - b[1].t)) { if (!timer.has(n)) continue; if (x.je) x.t += x.je; else timer.delete(n); try { x.f(...x.a); } catch (e) { console.error(String(e && e.stack || e)); } }
  await new Promise(r => echt(r, 0)); const l = [...raf]; for (const [n, f] of l) { if (!raf.has(n)) continue; raf.delete(n); try { f(T); } catch (e) { console.error(String(e && e.stack || e)); } }
  for (const a of document.getAnimations()) { if (a.playState === 'running') a.pause(); if (a.playState !== 'paused') continue; const e = a.effect.getComputedTiming(), z = (+a.currentTime || 0) + dt; if (Number.isFinite(e.endTime) && z >= e.endTime) a.finish(); else a.currentTime = z; }
  await new Promise(r => echt(r, 0)); } return T; }; })();
