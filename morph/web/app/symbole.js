// All icons of the app, drawn for it: a grid of 20, a stroke of 1.6. They contain neither text nor
// data from outside, which is why markup is allowed here.
(() => {
  const ICONS = {
    mik: '<rect x="7.2" y="2.5" width="5.6" height="9.5" rx="2.8"/><path d="M4.2 9.6a5.8 5.8 0 0 0 11.6 0M10 15.4v2.3"/>',
    mikaus:
      '<path d="M12.8 8.4V5.3a2.8 2.8 0 0 0-5.4-1M7.2 7.4v1.8a2.8 2.8 0 0 0 4.4 2.3M4.2 9.6a5.8 5.8 0 0 0 9.4 4.5M15.8 9.6c0 .8-.2 1.6-.5 2.3M10 15.4v2.3M3.2 3l13.6 14"/>',
    tast: '<rect x="2" y="4.6" width="16" height="10.8" rx="2.6"/><path d="M5.4 8h.01M8.5 8h.01M11.6 8h.01M14.7 8h.01M5.4 11.9h.01M14.7 11.9h.01M8 11.9h4"/>',
    regler:
      '<path d="M2.8 6h6.4M14 6h3.2M2.8 14H6M10.8 14h6.4"/><circle cx="11.6" cy="6" r="2.3"/><circle cx="8.4" cy="14" r="2.3"/>',
    stopp: '<rect x="5" y="5" width="10" height="10" rx="2" fill="currentColor"/>',
    spiel: '<path d="M6.8 4.6v10.8L15.4 10z" fill="currentColor"/>',
    stern: '<path d="m10 2.8 2.2 4.7 5.1.6-3.8 3.5 1 5.1L10 14.2l-4.5 2.5 1-5.1-3.8-3.5 5.1-.6z"/>',
    zeilen: '<path d="M3.4 5h13.2M3.4 10h13.2M3.4 15h7.6"/>',
    zu: '<path d="m5.4 5.4 9.2 9.2M14.6 5.4l-9.2 9.2"/>',
    ok: '<circle cx="10" cy="10" r="7.6"/><path d="m6.7 10.3 2.3 2.3 4.4-4.9"/>',
    fehl: '<circle cx="10" cy="10" r="7.6"/><path d="M10 6v4.6M10 13.7h.01"/>',
    halt: '<circle cx="10" cy="10" r="7.6"/><path d="M7 10h6"/>',
    haken: '<path d="m4.6 10.6 3.6 3.6 7.2-8"/>',
    schloss:
      '<rect x="4.2" y="8.8" width="11.6" height="8" rx="2.2"/><path d="M6.8 8.6V6.4a3.2 3.2 0 0 1 6.4 0v2.2"/>',
    ton: '<path d="M3 7.8v4.4h2.8L9.8 15.6V4.4L5.8 7.8z"/><path d="M12.8 7.4a3.8 3.8 0 0 1 0 5.2M15 5.2a7 7 0 0 1 0 9.6"/>',
    name: '<path d="M3 5.6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v6.6a2 2 0 0 1-2 2H9.2L5.6 17v-2.8H5a2 2 0 0 1-2-2z"/>',
    aussehen:
      '<circle cx="10" cy="10" r="7.4"/><path d="M10 2.6v14.8a7.4 7.4 0 0 0 0-14.8" fill="currentColor"/>',
    darf: '<path d="M10 2.6 16.4 5v4.7c0 3.7-2.6 6.4-6.4 7.7-3.8-1.3-6.4-4-6.4-7.7V5z"/><path d="m7.3 9.8 2 2 3.5-3.8"/>',
    denken:
      '<path d="M7.6 14.6c0-1.7-2.6-2.6-2.6-6a5 5 0 0 1 10 0c0 3.4-2.6 4.3-2.6 6zM8 17.4h4"/>',
    schirm: '<rect x="2.6" y="3.8" width="14.8" height="9.8" rx="2"/><path d="M7 16.8h6"/>',
    addons:
      '<rect x="3" y="3" width="6" height="6" rx="1.8"/><rect x="3" y="11" width="6" height="6" rx="1.8"/><rect x="11" y="11" width="6" height="6" rx="1.8"/><path d="M14 3v6M11 6h6"/>',
    kolben:
      '<path d="M8 2.9h4M8.7 3v4.8l-4.5 7.3a1.3 1.3 0 0 0 1.1 2h9.4a1.3 1.3 0 0 0 1.1-2l-4.5-7.3V3M6.3 12.6h7.4"/>',
    // features that are still off (nochaus.js)
    blitz: '<path d="M11.2 2.6 4.8 11.2h4.4l-.8 6.2 6.8-8.8h-4.6z"/>',
    helfer:
      '<rect x="2.6" y="3.2" width="9.4" height="7.2" rx="1.7"/><path d="M2.6 5.9H12M14.6 6.6h1.1a1.7 1.7 0 0 1 1.7 1.7v6.8a1.7 1.7 0 0 1-1.7 1.7H8.9a1.7 1.7 0 0 1-1.7-1.7v-1.9M9.7 13.7h5.2"/>',
    ablauf:
      '<circle cx="4.6" cy="5" r="2"/><circle cx="15.4" cy="10" r="2"/><circle cx="4.6" cy="15" r="2"/><path d="M6.6 5h3.8a3 3 0 0 1 3 3v.5M13.4 11.5v.5a3 3 0 0 1-3 3H6.6"/>',
    voraus: '<path d="m4.2 5 5 5-5 5M10.8 5l5 5-5 5"/>',
    dran: '<path d="M10 10C8.4 7.7 7 6.6 5.3 6.6a3.4 3.4 0 0 0 0 6.8C7 13.4 8.4 12.3 10 10s3-3.4 4.7-3.4a3.4 3.4 0 0 1 0 6.8C13 13.4 11.6 12.3 10 10"/>',
    frei: '<path d="M3.4 8.4v3.2M6.5 6v8M9.6 3.6v12.8M12.7 6v8"/><circle cx="16.4" cy="10" r="1.3" fill="currentColor"/>',
    frueh: '<circle cx="10" cy="11" r="6.2"/><path d="M10 7.6V11l2.3 1.5M7.8 2.6h4.4"/>',
    gespraech:
      '<path d="M2.6 5.4a1.8 1.8 0 0 1 1.8-1.8h6a1.8 1.8 0 0 1 1.8 1.8v2.8a1.8 1.8 0 0 1-1.8 1.8H6.9l-2.5 2.2V10a1.8 1.8 0 0 1-1.8-1.8z"/><path d="M14.9 7.4a1.8 1.8 0 0 1 2.5 1.7v2.9a1.8 1.8 0 0 1-1.8 1.8V16l-2.5-2.2H9.7A1.8 1.8 0 0 1 8 12.6"/>',
    vorschlag:
      '<path d="M3 5.6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v6.6a2 2 0 0 1-2 2H9.2L5.6 17v-2.8H5a2 2 0 0 1-2-2z"/><path d="M8.3 7.5a1.75 1.75 0 1 1 2.6 1.5c-.6.3-.9.6-.9 1.2M10 12.1h.01"/>',
    papier:
      '<path d="M5.6 2.7h6L15.4 6.5v9.2a1.6 1.6 0 0 1-1.6 1.6H5.6A1.6 1.6 0 0 1 4 15.7V4.3a1.6 1.6 0 0 1 1.6-1.6zM11.5 2.9v3.8h3.8M6.8 13.9l1.9-2.5 1.7 1.5 2.1-2.9"/>',
    buch: '<path d="M10 5.3C8.4 4.2 6.3 3.8 3 3.8v11c3.3 0 5.4.4 7 1.5 1.6-1.1 3.7-1.5 7-1.5v-11c-3.3 0-5.4.4-7 1.5zM10 5.3v11"/>',
    bauen:
      '<rect x="2.9" y="10.9" width="6.5" height="5.7" rx="1.5"/><rect x="10.6" y="10.9" width="6.5" height="5.7" rx="1.5"/><rect x="6.75" y="3.7" width="6.5" height="5.7" rx="1.5"/>',
    tafel:
      '<rect x="2.7" y="3.5" width="14.6" height="13" rx="2.2"/><path d="M8.8 3.6v12.8M11.6 7.4h3M11.6 10.4h3"/>',
    anruf:
      '<path d="M7 3.2 8.6 6.7 7 8.3a9.5 9.5 0 0 0 4.8 4.8l1.6-1.6 3.5 1.6v2.4a1.5 1.5 0 0 1-1.6 1.5A12.4 12.4 0 0 1 3.1 4.8a1.5 1.5 0 0 1 1.5-1.6z"/>',
    kette:
      '<path d="M8.4 11.7a3 3 0 0 0 4.3 0l3.1-3.1a3 3 0 0 0-4.3-4.3l-1.2 1.2M11.6 8.3a3 3 0 0 0-4.3 0l-3.1 3.1a3 3 0 0 0 4.3 4.3l1.2-1.2"/>',
    hinein:
      '<rect x="2.6" y="3.4" width="14.8" height="10.2" rx="2"/><path d="M7 16.8h6M6.4 8.5h6.8M10.7 6l2.5 2.5-2.5 2.5"/>',
    lupe: '<circle cx="8.8" cy="8.8" r="5.4"/><path d="m12.9 12.9 3.9 3.9"/>',
    pfeil: '<path d="M4 10h12M11.2 5.2 16 10l-4.8 4.8"/>',
    zurueck: '<path d="M16 10H4M8.8 5.2 4 10l4.8 4.8"/>',
    rechts: '<path d="m7.6 4.8 5.2 5.2-5.2 5.2"/>',
    minus: '<path d="M4 10h12"/>',
    plus: '<path d="M4 10h12M10 4v12"/>',
    nochmal: '<path d="M16 10a6 6 0 1 1-1.9-4.4M16.2 3v3.3h-3.3"/>',
    klein: '<path d="M5 10h10" stroke-width="1.1"/>',
    gross: '<rect x="5.5" y="5.5" width="9" height="9" rx="1.2" stroke-width="1.1"/>',
    weg: '<path d="m5.5 5.5 9 9M14.5 5.5l-9 9" stroke-width="1.1"/>',
  };
  // Returns a finished element. An icon is only decoration, the name is on the button.
  const symbol = name => {
    const template = document.createElement('template');
    template.innerHTML = `<svg class="i" viewBox="0 0 20 20" aria-hidden="true">${Object.hasOwn(ICONS, name) ? ICONS[name] : ''}</svg>`;
    return template.content.firstChild;
  };
  Object.assign((window.APP ??= {}), { symbol, ZEICHEN: ICONS });
})();
