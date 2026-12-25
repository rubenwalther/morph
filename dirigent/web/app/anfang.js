// Vor allem anderen, noch vor den Farben: Ton, Schriftgrösse, Sprache, Anrede und Name stehen in der Adresse (appfenster.py, adresse). So stimmt schon das erste Bild.
// Sonst stünde die Seite zuerst dunkel, deutsch und in normaler Schrift da und schlüge einen Augenblick später um. app.js übernimmt, was hier steht
(() => {
const w = document.documentElement, q = new URLSearchParams(location.search), von = window.VON_ANFANG = {};
for (const [kurz, id] of [['ton', 'buehne.aussehen'], ['schrift', 'buehne.schrift'], ['sprache', 'sprache'], ['anrede', 'anrede'], ['name', 'name']]) { const x = q.get(kurz); if (x) von[id] = kurz === 'schrift' ? +x || 1 : x; }
w.dataset.tafel = von['buehne.aussehen'] === 'hell' ? 'hell' : 'dunkel'; if (von.sprache === 'en') w.lang = 'en';
})();
