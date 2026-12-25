// Die Sammelkarte auf der Bühne: Hier wird übersetzt, zwischen den Nachrichten des Hauptprogramms und dem Aussehen (sammelkarte.js). Was auf der Karte steht, kommt fertig aus dirigent/sammelkarte.py (Sammlung.daten).
//   karte      mit sammlung: {id, art, aktion, sprache, gruppen oder eintraege, heraus, gehoert?}. Dieselbe id nochmals heisst: dieselbe Karte, inzwischen mit weniger darauf
//   sammlung   {id, tu}: posten {ids} (er klickte einen Eintrag an; ids: was jetzt mitgeht), los {ids}, weiter {ids}, fertig {anzahl, rueckgaengig, abgebrochen, satz}, zurueck {ids}
// Die Karte entscheidet nichts und nimmt selbst keinen Klick an: Ihre Knöpfe meldet sie über bedienung.js wie jeden anderen, und Klicks von Morph selbst zählen dort nie. Was mitgeht, weiss nur das
// Hauptprogramm. Zeigt die Karte noch etwas anderes, gibt es solange kein Ja.
// Unsichtbar unter ihr liegt die gewöhnliche Karte, gleich gross: So weichen ihr Tropfen, Eingabe, Satz und Kreuz aus wie immer.
let sammelFlaechen = () => [], sammelKlick = () => {}, sammelMelden = () => {};  // sammelMelden setzt bedienung.js
{
  const S = SAMMELKARTE, vor = { karte: tu.karte, karte_weg: tu.karte_weg, sage: tu.sage, maus: tu.maus }, zeile = 'zeile:';
  const STUECK = [240, 90], NEU_MS = 400, PILLE_MS = 6000, MIT_KNOPF_MS = 13000, HAENGT_MS = 90000;  // höchstens so viel eines Knopfs um die Maus; so lange steht ein neuer, bis er gilt; so lange bleibt das Ergebnis stehen, ohne und mit "Rückgängig"
  let id = '', nummer = 0, wartet = false, unterwegs = false, warReif = false, soll = new Set(), satz = '', uhr = 0, abgleichUhr = 0, verlegt = false; const seit = new Map();
  S.selbst = false; S.melde = d => { if (d.art !== 'flaechen') return; if (wartet) beschatte(); sammelMelden(); };
  const steht = () => S.lage().zustand, da = () => steht() !== 'zu', richteAus = () => S.figur(ziel.x, ziel.y, 60 * figurMass()), kasten = e => { const r = e && e.getBoundingClientRect(); return r && r.width ? r : null; };
  const raeumAb = () => { clearTimeout(uhr); clearTimeout(abgleichUhr); id = satz = ''; unterwegs = false; S.weg(); }, inEtwa = ms => { clearTimeout(uhr); uhr = setTimeout(schluss, ms); };
  function schluss() { const r = kasten(document.querySelector('.sk-pille.sk-da')); if (r && maus.x > r.left - 20 && maus.x < r.right + 20 && maus.y > r.top - 20 && maus.y < r.bottom + 20) inEtwa(2000); else raeumAb(); }  // er ist gerade mit der Maus dort
  function beschatte() {
    const r = kasten(document.querySelector('.sk-karte')), p = lage.get(karte); if (!r) return; Object.assign(karte.style, { left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px' }); verlegt = true;
    p.x = p.zx = r.left; p.y = p.zy = r.top; p.b = r.width; p.h = r.height; p.vx = p.vy = 0;
  }
  const legeVorher = legeDaneben; legeDaneben = (k, sofort) => { if (k === karte && wartet) beschatte(); else legeVorher(k, sofort); };
  let bald = 0; const fliegeVorher = fliege; fliege = (x, y, rand) => { fliegeVorher(x, y, rand); if (da() && !bald) bald = requestAnimationFrame(() => { bald = 0; if (da()) richteAus(); }); };
  const hinderVorher = hindernisse; hindernisse = () => hinderVorher().concat(wartet || !da() ? [] : [...document.querySelectorAll('.sk-karte.sk-da,.sk-pille.sk-da')].map(e => e.getBoundingClientRect()));  // sein Satz legt sich nicht auf das Ergebnis

  function zeige(d, s) {
    const alle = (s.eintraege || s.gruppen.flatMap(g => g.eintraege)).map(e => String(e.id)), heraus = (s.heraus || []).map(String), frisch = s.id !== id || !['fragt', 'gehoert'].includes(steht());
    if (frisch) {
      raeumAb(); richteAus(); S.zeige({ id: s.id, art: s.art, aktion: s.aktion, sprache: s.sprache, unter: d.ziel, tasten: { ja: (d.kurz || {}).ja || '', nein: (d.kurz || {}).nein || 'Esc' }, sagen: s.sagen || false, ...(s.gruppen ? { gruppen: s.gruppen } : { eintraege: s.eintraege }) });
      id = s.id; warReif = false; seit.clear();
    }
    soll = new Set(alle.filter(i => !heraus.includes(i))); const drin = new Set(S.lage().ids), neu = heraus.filter(i => drin.has(i));
    if (s.gehoert || neu.length) S.nimmHeraus(neu, s.gehoert || '', { los: !!d.sekunden }); else if (d.sekunden) S.klick('ja');  // Bedenkzeit: "Einen Moment", und "Anhalten" hält sie an
    S.hinweis(d.warum || ''); if (!frisch && !d.sekunden) gleicheAb();
  }
  // Zeigt die Karte dasselbe, was das Hauptprogramm weiss? Wenn nicht, holt sie es nach
  const gleich = () => { const l = S.lage().ids; return l.length === soll.size && l.every(i => soll.has(i)); };
  function gleicheAb() { clearTimeout(abgleichUhr); if (!['fragt', 'gehoert'].includes(steht()) || gleich()) return; const l = new Set(S.lage().ids); for (const i of l) if (!soll.has(i)) S.klick(zeile + i); for (const i of soll) if (!l.has(i)) S.klick(zeile + i); if (!gleich()) abgleichUhr = setTimeout(() => { gleicheAb(); sammelMelden(); }, 120); }

  tu.karte = d => {
    const s = d.sammlung; wartet = !!s; nummer = d.karte || 0;
    if (s) {
      karte.classList.add('sammlung'); vor.karte({ ...d, ziel: '', inhalt: '', hinweis: '' });
      try { zeige(d, s); beschatte(); return; } catch (e) { console.error('Sammelkarte: ' + (e && e.name)); wartet = false; }  // dann steht dasselbe als Text auf der gewöhnlichen
    }
    raeumAb(); ohneSchatten(); vor.karte(d);
  };
  function ohneSchatten() { karte.classList.remove('sammlung'); if (verlegt) { verlegt = false; karte.style.width = karte.style.height = ''; } }
  tu.karte_weg = d => { wartet = false; nummer = 0; vor.karte_weg(d); if (!unterwegs) raeumAb(); };  // sagte er Ja, bleibt sie, bis es getan ist
  tu.sammlung = d => {
    if (!id || d.id !== id) return; const ids = (d.ids || []).map(String);
    if (d.tu === 'posten') { soll = new Set(ids); gleicheAb(); sammelMelden(); }
    else if (d.tu === 'los') { unterwegs = true; inEtwa(HAENGT_MS); S.los(ids); }
    else if (d.tu === 'zurueck') { inEtwa(PILLE_MS); S.rueckgaengig(ids); }
    else if (!unterwegs) return;
    else if (d.tu === 'weiter') { inEtwa(HAENGT_MS); S.fortschritt(ids); }
    else if (d.tu === 'fertig') { satz = d.satz || ''; S.fertig({ anzahl: d.anzahl, rueckgaengig: d.rueckgaengig, abgebrochen: d.abgebrochen }); inEtwa(d.rueckgaengig ? MIT_KNOPF_MS : PILLE_MS); }
  };
  tu.sage = d => { if (satz && d.text === satz && !d.rot && ['laeuft', 'fertig'].includes(steht())) return; vor.sage(d); };  // genau das steht schon neben ihm
  tu.maus = d => { vor.maus(d); if (da()) S.maus(maus.x, maus.y); };

  const stueck = f => { const eng = (a, l, m, h) => l <= h ? [a, a + l] : (v => [v, v + h])(klemme(m - h / 2, a, a + l - h)), [l, r] = eng(f.x, f.b, maus.x, STUECK[0]), [o, u] = eng(f.y, f.h, maus.y, STUECK[1]); return [l, o, r, u]; };
  sammelFlaechen = blind => {
    if (!da()) return []; const l = S.lage(), jetzt = performance.now(), aus = [], nun = new Set(); warReif = warReif || l.reif;
    const nimm = (tue, f) => {  // eine Zeile oder Gruppe zählt nur dort, wo die Maus ist: Alle zusammen wären der Bühne zu viel (bedienung.SUMME)
      if (['posten', 'sammel'].includes(tue.was) && !(warReif && maus.x >= f.x && maus.x < f.x + f.b && maus.y >= f.y && maus.y < f.y + f.h)) return;
      const k = tue.was + (tue.id || ''); nun.add(k); if (!seit.has(k)) seit.set(k, jetzt); aus.push({ tue, k: stueck(f), in: blind ? 9999 : ['zurueck', 'halt'].includes(tue.was) ? Math.max(0, Math.round(NEU_MS - (jetzt - seit.get(k)))) : 0 });
    };
    for (const f of S.flaechen()) {
      if (f.was === 'ja') { if (wartet && nummer && gleich()) nimm({ was: 'ja', karte: nummer }, f); }
      else if (f.was === 'nein' || f.was === 'anhalten' && wartet) nimm({ was: 'nein', karte: nummer }, f);
      else if (f.was === 'anhalten') nimm({ was: 'halt' }, f); else if (f.was === 'rueckgaengig') nimm({ was: 'zurueck' }, f);
      else if (f.was.startsWith(zeile)) nimm({ was: 'posten', id: f.was.slice(zeile.length), karte: nummer }, f); else nimm({ was: 'sammel', id: f.was }, f);
    }
    // Rückte die Karte eben, weil er etwas aufklappte, gilt das Ja einen Augenblick nicht. Ein Klick darauf soll dann nicht im Fenster darunter landen
    if (wartet && warReif) for (const e of document.querySelectorAll('.sk-knoepfe button')) { const r = e.getBoundingClientRect(); nimm({ was: 'sammel', id: 'nichts' }, { x: r.left, y: r.top, b: r.width, h: r.height }); }
    for (const k of seit.keys()) if (!nun.has(k)) seit.delete(k); return aus;
  };
  sammelKlick = tue => { if (!da()) return; if (tue.was === 'sammel') S.klick(tue.id); else if (tue.was === 'zurueck') S.klick('rueckgaengig'); else if (tue.was === 'halt' && !wartet) S.klick('anhalten'); };
}
