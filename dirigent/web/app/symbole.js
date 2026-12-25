// Alle Zeichen der App: ein Raster von 20, ein Strich von 1.6, eigene Zeichnungen. Kein Text und keine Daten von aussen, darum darf hier Markup stehen.
(() => {
const Z = {
  mik: '<rect x="7.2" y="2.5" width="5.6" height="9.5" rx="2.8"/><path d="M4.2 9.6a5.8 5.8 0 0 0 11.6 0M10 15.4v2.3"/>',
  mikaus: '<path d="M12.8 8.4V5.3a2.8 2.8 0 0 0-5.4-1M7.2 7.4v1.8a2.8 2.8 0 0 0 4.4 2.3M4.2 9.6a5.8 5.8 0 0 0 9.4 4.5M15.8 9.6c0 .8-.2 1.6-.5 2.3M10 15.4v2.3M3.2 3l13.6 14"/>',
  tast: '<rect x="2" y="4.6" width="16" height="10.8" rx="2.6"/><path d="M5.4 8h.01M8.5 8h.01M11.6 8h.01M14.7 8h.01M5.4 11.9h.01M14.7 11.9h.01M8 11.9h4"/>',
  regler: '<path d="M2.8 6h6.4M14 6h3.2M2.8 14H6M10.8 14h6.4"/><circle cx="11.6" cy="6" r="2.3"/><circle cx="8.4" cy="14" r="2.3"/>',
  stopp: '<rect x="5" y="5" width="10" height="10" rx="2" fill="currentColor"/>',
  spiel: '<path d="M6.8 4.6v10.8L15.4 10z" fill="currentColor"/>',
  stern: '<path d="m10 2.8 2.2 4.7 5.1.6-3.8 3.5 1 5.1L10 14.2l-4.5 2.5 1-5.1-3.8-3.5 5.1-.6z"/>',
  zeilen: '<path d="M3.4 5h13.2M3.4 10h13.2M3.4 15h7.6"/>',
  zu: '<path d="m5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2"/>',
  ok: '<circle cx="10" cy="10" r="7.6"/><path d="m6.7 10.3 2.3 2.3 4.4-4.9"/>',
  fehl: '<circle cx="10" cy="10" r="7.6"/><path d="M10 6v4.6M10 13.7h.01"/>',
  halt: '<circle cx="10" cy="10" r="7.6"/><path d="M7 10h6"/>',
  haken: '<path d="m4.6 10.6 3.6 3.6 7.2-8"/>',
  schloss: '<rect x="4.2" y="8.8" width="11.6" height="8" rx="2.2"/><path d="M6.8 8.6V6.4a3.2 3.2 0 0 1 6.4 0v2.2"/>',
  ton: '<path d="M3 7.8v4.4h2.8L9.8 15.6V4.4L5.8 7.8z"/><path d="M12.8 7.4a3.8 3.8 0 0 1 0 5.2M15 5.2a7 7 0 0 1 0 9.6"/>',
  name: '<path d="M3 5.6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v6.6a2 2 0 0 1-2 2H9.2L5.6 17v-2.8H5a2 2 0 0 1-2-2z"/>',
  aussehen: '<circle cx="10" cy="10" r="7.4"/><path d="M10 2.6v14.8a7.4 7.4 0 0 0 0-14.8" fill="currentColor"/>',
  darf: '<path d="M10 2.6 16.4 5v4.7c0 3.7-2.6 6.4-6.4 7.7-3.8-1.3-6.4-4-6.4-7.7V5z"/><path d="m7.3 9.8 2 2 3.5-3.8"/>',
  denken: '<path d="M7.6 14.6c0-1.7-2.6-2.6-2.6-6a5 5 0 0 1 10 0c0 3.4-2.6 4.3-2.6 6zM8 17.4h4"/>',
  schirm: '<rect x="2.6" y="3.8" width="14.8" height="9.8" rx="2"/><path d="M7 16.8h6"/>',
  addons: '<rect x="3" y="3" width="6" height="6" rx="1.8"/><rect x="3" y="11" width="6" height="6" rx="1.8"/><rect x="11" y="11" width="6" height="6" rx="1.8"/><path d="M14 3v6M11 6h6"/>',
  kolben: '<path d="M8 2.9h4M8.7 3v4.8l-4.5 7.3a1.3 1.3 0 0 0 1.1 2h9.4a1.3 1.3 0 0 0 1.1-2l-4.5-7.3V3M6.3 12.6h7.4"/>',
  lupe: '<circle cx="8.8" cy="8.8" r="5.4"/><path d="m12.9 12.9 3.9 3.9"/>',
  pfeil: '<path d="M4 10h12M11.2 5.2 16 10l-4.8 4.8"/>',
  zurueck: '<path d="M16 10H4M8.8 5.2 4 10l4.8 4.8"/>',
  rechts: '<path d="m7.6 4.8 5.2 5.2-5.2 5.2"/>',
  minus: '<path d="M4 10h12"/>', plus: '<path d="M4 10h12M10 4v12"/>',
  nochmal: '<path d="M16 10a6 6 0 1 1-1.9-4.4M16.2 3v3.3h-3.3"/>',
  klein: '<path d="M5 10h10" stroke-width="1.1"/>', gross: '<rect x="5.5" y="5.5" width="9" height="9" rx="1.2" stroke-width="1.1"/>', weg: '<path d="m5.5 5.5 9 9M14.5 5.5l-9 9" stroke-width="1.1"/>',
};
// Als fertiges Element: ein Zeichen ist immer nur Zierde, der Name steht am Knopf
const symbol = name => { const t = document.createElement('template'); t.innerHTML = `<svg class="i" viewBox="0 0 20 20" aria-hidden="true">${Object.hasOwn(Z, name) ? Z[name] : ''}</svg>`; return t.content.firstChild; };
Object.assign(window.APP ??= {}, { symbol, ZEICHEN: Z });
})();
