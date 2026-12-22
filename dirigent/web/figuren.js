// Der flüssige Körper (morph.js) auf der Bühne: Zustände und Lichtzeichen wie immer, dazu Farbe und Bewegung, wenn sich etwas ändert.
//   Persistent an   er zieht sich zur Linie, fliegt zweimal eine liegende Acht und sammelt sich wieder; danach zieht langsam Farbe durch ihn. Jede neue Runde: nochmals
//   Ordner-Modus an, Kontingent leer, langer Auftrag geschafft   die Linie zeichnet eine Mappe, einen Mond, einen Haken und fliesst zurück
//   Chat verbunden  er teilt sich, zwei Tropfen umkreisen sich und finden sich wieder      Helfer  so viele kleine Tropfen schnüren sich ab
//   In Ruhe und bei langem Denken schlägt er ab und zu einen Purzelbaum      Fable  goldenes Licht      Klick  er drückt kurz
// Ohne WebGL bleibt alles beim gezeichneten Tropfen mit seinem Zubehör (dirigent-blob.js, marken.css).
const morph = document.createElement('dirigent-morph');
let aussehen = {}, vorhin = {}, freut = 0, runde = '', rollUhr = 0;
function faerbe() {
  const hat = k => figur.classList.contains(k);
  morph.farbe = { confirm: 'gelb', error: 'rot', stopped: 'grau' }[zustand] || (hat('ruht') ? 'mond' : hat('persistent') ? 'violett' : aussehen.fable ? 'gold' : 'mint'); morph.licht = blob.getAttribute('zeichen') || '';
  morph.fliesst = hat('persistent') && !hat('ruht') && !['confirm', 'error', 'stopped'].includes(zustand); morph.stufe = +aussehen.stufe || 0; morph.wach();
}
function einmal(schluessel, an, geste) { const war = vorhin[schluessel]; vorhin[schluessel] = an; if (an && !war) morph.geste(geste); }  // nur beim Einschalten
function abUndZu() { clearTimeout(rollUhr); rollUhr = setTimeout(() => { if (zustand === 'idle' && !zeigtAuf && !laeuft && !document.hidden) morph.dreheDich(); abUndZu(); }, 35000 + Math.random() * 40000); }
if (morph.geht) {
  const alt = { ...tu }, dann = (name, f) => { tu[name] = d => { alt[name](d); f(d); faerbe(); }; };
  morph.ruhig = ruhig; figur.append(morph); morph.size = 120; figur.classList.add('fluessig');
  leib = { flow: (vx, vy) => morph.flow(griff ? 0 : vx, griff ? 0 : vy), set level(v) { morph.level = v; }, zeige: (x, y) => { const l = x === undefined ? 0 : Math.hypot(x, y), s = l > 1 ? Math.min(1, 68 / l) : 0; morph.zeige(l ? x * s : 0, l ? y * s : 0); } };
  morph.addEventListener('weg', () => { clearTimeout(rollUhr); loslassen(); figur.classList.remove('fluessig'); morph.remove(); leib = blob; });  // die Grafikkarte ist weg: Der gezeichnete Tropfen übernimmt
  dann('zustand', () => {
    morph.zustand = zustand; if (['listening', 'confirm', 'error', 'stopped'].includes(zustand)) freut = 0;  // es geht schon weiter
    if (freut && zustand === 'idle') { const frisch = performance.now() - freut < 60000; freut = 0; if (frisch) morph.geste('haken'); }
  });
  dann('karte', () => { morph.zustand = zustand; }); dann('karte_weg', () => {}); dann('schirm', () => morph.masse()); dann('tippe', () => morph.druck());
  dann('persistent', d => { const r = (String(d.text || '').match(/\d+/) || [''])[0]; if (d.an && vorhin.persistent && r && r !== runde && runde) morph.geste('unendlich'); runde = r; einmal('persistent', !!d.an, 'unendlich'); });
  dann('chat', d => einmal('chat', !!d.an, 'zwei')); dann('modus', d => { morph.helfer = klemme(+d.schwarm || 0, 0, 4); einmal('ruht', !!d.ruht, 'mond'); einmal('ordner', !!d.ordner, 'mappe'); });
  tu.aussehen = d => { aussehen = d; morph.schlaeft = !!d.schlaeft; faerbe(); };
  tu.geschafft = () => { if (zustand === 'idle') morph.geste('haken'); else freut = performance.now() || 1; };  // meist sagt er erst noch das Ergebnis: dann danach
  faerbe(); morph.vorbereiten(); abUndZu();
} else Object.assign(tu, { aussehen: () => {}, geschafft: () => {} });
